"""Judge every line of the State's record and write the answers people look up.

Three protections live here, because they need the whole record and not one line:

* A page of the law is used against a firm only if at least one OTHER firm's payroll matches
  that page to the cent. Then two sources agree on what the page says: this program's reading
  of it, and a contractor who swore to it.
* If three or more firms file the very same rate and it looks too low, the likeliest mistake is
  in this program's reading of the law. Those lines become "unknown". (Round amounts such as
  $25.00 are counted county by county, because unrelated firms do pick those by themselves.)
* If a third or more of the firms filing a specialty in a county look short, the program is
  more likely wrong about that specialty than all of them are. Those lines become "unknown".

And one more reading needs the firm's own payroll: a rate that is exactly 80% of what the firm
pays its journeyworkers in the same trade is an apprentice's, whatever the title says.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from . import record
from .check import COMMON_STEPS, Law, Line, check, family

KINDS = ("right", "clear", "title", "form", "short", "unknown")
FLAGGED = ("title", "form", "short")
SAME_RATE_FIRMS = 3
DOUBTFUL_SHARE = 1 / 3


def load_law(folder: Path) -> tuple[Law, dict]:
    newest = sorted(folder.glob("ny-20*.json"))[-1]
    law = Law(json.loads(newest.read_text(encoding="utf-8")))
    counties = json.loads((folder / "ny-zip-county.json").read_text(encoding="utf-8"))["zip"]
    return law, {z: tuple(c) for z, c in counties.items()}


def to_line(r: dict, counties: dict) -> Line:
    return Line(r["trade"], counties.get(r["zip"], ()), record.week_of(r), r["st_hours"], r["ot_hours"],
                r["st_rate"], r["ot_rate"], r["apprentice"], r["week_pay"])


def judge(rows, law: Law, counties: dict):
    """Verdict for every line. Returns [(row, verdict)] and what the record says about the law."""
    judged, too_early = [], 0
    earlier_rates = defaultdict(set)  # what each firm paid before this edition of the law
    matches = defaultdict(set)  # page of the law -> firms whose pay equals it to the cent
    same_rate = defaultdict(set)
    own_rates = defaultdict(set)  # what each firm pays journeyworkers, lawfully, in each trade
    starts = law.starts.isoformat()
    for r in rows:
        if r["week"] < starts:
            too_early += 1
            earlier_rates[(r["firm"], family(r["trade"] or ""))].add(round(r["st_rate"], 2))
            continue
        line = to_line(r, counties)
        v = check(line, law)
        if v.kind == "right":
            matches[(v.law["county"], v.law["title"], v.law["page"])].add(r["firm"])
        elif v.kind == "short":
            same_rate[_rate_key(line, v)].add(r["firm"])
        if v.kind in ("right", "clear") and not line.apprentice:
            own_rates[(r["firm"], family(r["trade"]))].add(line.straight_rate)
        judged.append((r, line, v))

    filing, looking_short = defaultdict(set), defaultdict(set)
    for r, line, v in judged:
        filing[(line.trade, line.counties)].add(r["firm"])
        if v.kind == "short" and v.findings[0]["rule"] == "BASE":
            looking_short[(line.trade, line.counties)].add(r["firm"])
    doubtful = {k for k, firms in looking_short.items()
                if len(firms) >= 2 and len(firms) >= DOUBTFUL_SHARE * len(filing[k])}

    pages = defaultdict(set)  # (county, trade family) -> firms confirming any page of it
    for (county, title, _), firms in matches.items():
        pages[(county, title)] |= firms
    out = []
    for r, line, v in judged:
        if v.kind in FLAGGED:
            confirmed = pages[(v.law["county"], v.law["title"])] - {r["firm"]}
            v.law["confirmed_by"] = len(confirmed)
            if not confirmed:
                v = _withdraw(v, "no other firm's payroll confirms this program's reading of that page")
            elif v.kind == "short" and len(same_rate[_rate_key(line, v)]) >= SAME_RATE_FIRMS:
                v = _withdraw(v, "several firms file exactly this rate, so this program may have missed a wage")
            elif v.kind == "short" and v.findings[0]["rule"] == "BASE" and (line.trade, line.counties) in doubtful:
                v = _withdraw(v, "a third or more of the firms filing this specialty here look short, so this program may be wrong about it")
            elif v.kind == "short" and not line.apprentice:
                step = _own_step(line, own_rates[(r["firm"], family(r["trade"]))])
                if step:
                    v = type(v)("title", "own scale", findings=v.findings,
                                law=dict(v.law, label=step, rate=line.straight_rate))
        since = v.kind == "short" and any(f["rule"] == "BASE" for f in v.findings) and (
            round(r["st_rate"], 2) in earlier_rates[(r["firm"], family(r["trade"]))])
        out.append((r, v, since))
    return out, too_early


def _own_step(line: Line, journey_rates: set) -> str | None:
    """'80% of the $54.23 this firm pays its journeyworkers', if that is what the rate is."""
    if line.overtime_hours and line.overtime_rate < 1.5 * line.straight_rate - 0.02:
        return None
    for rate in sorted(journey_rates):
        for step in COMMON_STEPS:
            if abs(line.straight_rate - rate * step / 100) < 0.011:
                return f"{step}% of the ${rate:.2f} this firm pays its journeyworkers"
    return None


def _rate_key(line: Line, v) -> tuple:
    rule = v.findings[0]["rule"]
    if rule == "FORTY":
        return ("forty", id(v))
    amount = line.straight_rate if rule == "BASE" else line.overtime_rate - line.straight_rate
    amount = round(amount, 2)
    round_sum = abs(amount * 2 - round(amount * 2)) < 0.001
    return rule, family(line.trade), amount, line.counties if round_sum else "anywhere"


def _withdraw(v, why: str):
    return type(v)("unknown", why)


def slug(name: str) -> str:
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return f"{plain}-{hashlib.sha256(name.lower().encode()).hexdigest()[:6]}"


def item(r: dict, v, since: bool, workers: int) -> dict:
    return dict(
        kind=v.kind, firm=r["firm"], project=r["project"], project_name=r["project_name"], week=r["week"],
        trade=r["trade"], apprentice=r["apprentice"], workers=workers,
        st_hours=r["st_hours"], ot_hours=r["ot_hours"], st_rate=r["st_rate"], ot_rate=r["ot_rate"],
        week_pay=r["week_pay"], owed=round(v.owed, 2), owed_least=round(v.owed_whatever_the_title, 2),
        findings=[{k: (round(x, 4) if isinstance(x, float) else x) for k, x in f.items()} for f in v.findings],
        law={k: v.law[k] for k in ("county", "title", "label", "rate", "page", "confirmed_by")},
        same_as_before=since, source=record.line_url(r),
    )


def write(judged, too_early: int, law: Law, seal: dict, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "firm").mkdir(parents=True)
    (out / "project").mkdir()

    firms, projects = defaultdict(lambda: _tally()), defaultdict(lambda: _tally())
    total, reasons = Counter(), Counter()
    groups: dict[tuple, list] = {}
    for r, v, since in judged:
        total[v.kind] += 1
        if v.kind == "unknown":
            reasons[v.why] += 1
        key = record.project_key(r["project"])
        _add(firms[r["firm"]], r, v, key)
        if key:
            _add(projects[key], r, v, r["firm"])
        if v.kind in FLAGGED:
            same = (r["firm"], r["project"], r["week"], r["trade"], r["st_rate"], r["ot_rate"],
                    r["st_hours"], r["ot_hours"], r["week_pay"], v.kind)
            groups.setdefault(same, [r, v, since, 0])[3] += 1

    by_firm, by_project = defaultdict(list), defaultdict(list)
    for r, v, since, workers in groups.values():
        i = item(r, v, since, workers)
        by_firm[r["firm"]].append(i)
        key = record.project_key(r["project"])
        if key:
            by_project[key].append(i)

    def order(items):
        return sorted(items, key=lambda i: (FLAGGED[::-1].index(i["kind"]), -i["owed"], i["week"]))

    names, jobs = [], []
    for name, t in sorted(firms.items(), key=lambda kv: kv[0].lower()):
        body = dict(firm=name, **_public(t), projects=_children(t, projects, None), items=order(by_firm[name]))
        _dump(out / "firm" / f"{slug(name)}.json", body)
        names.append([name, slug(name), t["lines"], t["kinds"]["short"], t["kinds"]["title"] + t["kinds"]["form"]])
    for key, t in sorted(projects.items()):
        body = dict(project=key, name=t["name"], agency=t["agency"], **_public(t),
                    firms=_children(t, firms, by_project[key]), items=order(by_project[key]))
        _dump(out / "project" / f"{key}.json", body)
        jobs.append([key, t["name"][:90], len(t["inside"]), t["lines"], t["kinds"]["short"]])
    _dump(out / "firms.json", names)
    _dump(out / "projects.json", jobs)

    shorts = [(r, v) for r, v, _ in judged if v.kind == "short"]
    rules = Counter(f["rule"] for _, v in shorts for f in v.findings)
    stats = dict(
        published=seal["published"], fingerprint=seal["fingerprint"], judged_on=date.today().isoformat(),
        law=dict(published=law.data["published"], source=law.data["source"], sha256=law.data["source_sha256"],
                 pages=law.data["source_pages"], from_=law.data["in_force_from"], to=law.data["in_force_to"]),
        lines_in_record=len(judged) + too_early, lines_before_law=too_early, lines_judged=len(judged),
        firms=len(firms), projects=len(projects), kinds={k: total[k] for k in KINDS},
        firms_short=sum(1 for t in firms.values() if t["kinds"]["short"]),
        firms_to_fix=sum(1 for t in firms.values() if t["kinds"]["title"] + t["kinds"]["form"]),
        owed=round(sum(v.owed for _, v in shorts), 2),
        owed_least=round(sum(v.owed_whatever_the_title for _, v in shorts), 2),
        lines_owed_least=sum(1 for _, v in shorts if v.owed_whatever_the_title > 0.005),
        rules=dict(rules), unknown=dict(reasons.most_common()),
        same_as_before=sum(1 for _, v, s in judged if s),
    )
    _dump(out / "stats.json", stats)
    return stats


def _tally() -> dict:
    return dict(lines=0, kinds=Counter(), owed=0.0, owed_least=0.0, name="", agency="",
                first="9999", last="", inside=defaultdict(lambda: [0, 0, 0, 0.0, 0.0, ""]))


def _add(t: dict, r: dict, v, inside: str) -> None:
    t["lines"] += 1
    t["kinds"][v.kind] += 1
    t["owed"] += v.owed
    t["owed_least"] += v.owed_whatever_the_title
    t["first"], t["last"] = min(t["first"], r["week"]), max(t["last"], r["week"])
    t["name"] = t["name"] or r["project_name"]
    t["agency"] = t["agency"] or r["agency"]
    if inside:
        c = t["inside"][inside]
        c[0] += 1
        c[1] += v.kind == "short"
        c[2] += v.kind in ("title", "form")
        c[3] += v.owed
        c[4] += v.owed_whatever_the_title
        c[5] = c[5] or r["project_name"]


def _public(t: dict) -> dict:
    return dict(lines=t["lines"], kinds={k: t["kinds"][k] for k in KINDS}, owed=round(t["owed"], 2),
                owed_least=round(t["owed_least"], 2), first=t["first"], last=t["last"])


def _children(t: dict, _all, _items) -> list:
    rows = [dict(key=k, id=slug(k), lines=c[0], short=c[1], fix=c[2], owed=round(c[3], 2),
                 owed_least=round(c[4], 2), name=c[5]) for k, c in t["inside"].items()]
    return sorted(rows, key=lambda x: (-x["owed"], -x["fix"], x["key"]))


def _dump(path: Path, body) -> None:
    path.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def build(root: Path = Path("."), day: Path | None = None, say=print) -> dict:
    began = time.time()
    day = day or record.latest(root / "data" / "raw")
    if not day:
        sys.exit("There is no copy of the State's record yet. Run:  python -m footing fetch")
    law, counties = load_law(root / "law")
    judged, too_early = judge(record.read(day), law, counties)
    seal = json.loads((day / "seal.json").read_text())
    stats = write(judged, too_early, law, seal, root / "data" / "build")
    say(f"Judged {stats['lines_judged']:,} lines in {time.time() - began:.0f} seconds.")
    return stats
