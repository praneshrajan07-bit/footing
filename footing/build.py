"""Judge every line of the State's record and write the answers people look up.

check.py judges a line by itself. Before anything is said about it, the State's own record of the
project must have been read (jobs.py): it decides which wage law applies and in which counties the
job is. The form's ZIP code only adds a county. A contract for services falls under another law,
and a project the State does not know, or whose page has not been read, is not judged.

The rest of the payroll record knows more, and it is used here only in the firm's favour. First,
to doubt this program before it doubts a firm:

* An entry of the law is used against a firm only if at least one OTHER firm's payroll matches
  that very entry to the cent. Then two sources agree on what it says: this program's reading
  of the page, and a contractor who swore to it.
* If three or more firms file the very same rate and it looks too low, the likeliest mistake is
  in this program's reading of the law. Those lines become "unknown". (Round amounts such as
  $25.00 are counted only among firms under the same listed wage, because others pick those too.)
* If a third or more of the firms filing a specialty in a county look short, the program is
  more likely wrong about that specialty than all of them are. Those lines become "unknown".

Then, to find innocent readings that one line alone cannot show:

* The rate is what this firm, or another firm under the same listed wages, files for apprentices.
* The rate is exactly 80% (or another common step) of what the firm pays, or paid before this
  edition of the law, to its journeyworkers in the same trade.
* The same pay, to the cent, is also filed for that week and project at a lawful rate: the form was
  corrected, or the person's hours were put on two lines.
"""
from __future__ import annotations

import gc
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from . import jobs, record
from .check import CENT, COMMON_STEPS, Law, Line, Verdict, check, explains, family, is_round

KINDS = ("right", "clear", "ask", "short", "unknown")
FLAGGED = ("ask", "short")
SAME_RATE_FIRMS = 3
DOUBTFUL_SHARE = 1 / 3
NEAR_THE_LAW = 0.9  # last year's journeyworker wage lies this close to this year's, or is none


def load_law(folder: Path) -> tuple[Law, dict]:
    newest = sorted(folder.glob("ny-20*.json"))[-1]
    law = Law(json.loads(newest.read_text(encoding="utf-8")))
    counties = json.loads((folder / "ny-zip-county.json").read_text(encoding="utf-8"))["zip"]
    return law, {z: tuple(c) for z, c in counties.items()}


def to_line(r: dict, counties: dict, project: dict | None = None) -> Line:
    """The State's record of the project says where the job is. The form's ZIP code may add a county,
    which can only lower the least that counts."""
    where = tuple(dict.fromkeys((*(project or {}).get("counties", ()), *counties.get(r["zip"], ()))))
    return Line(r["trade"], where, record.week_of(r), r["st_hours"], r["ot_hours"], r["st_rate"], r["ot_rate"],
                r["apprentice"], r["week_pay"], homes=bool(project and project["homes"]))


class Known:
    """What the whole record says about each firm, and about the law."""

    def __init__(self):
        self.confirmed = defaultdict(set)  # entry of the law -> firms whose pay equals it to the cent
        self.rates_before = defaultdict(set)  # (firm, trade) -> rates before this edition of the law
        self.journey_before = defaultdict(set)  # the same, journeyworkers only
        self.journey_now = defaultdict(set)  # lawful rates of journeyworkers since
        self.learners = defaultdict(lambda: defaultdict(set))  # (trade, rate) -> firm -> counties
        self.lawful = set()  # weeks of work filed at a lawful rate, by pay
        self.unread = set()  # projects with something to say about them, not yet read at the State

    def as_filed(self, r: dict, line: Line, before_law: bool) -> None:
        who, rate = (r["firm"], family(r["trade"] or "")), round(r["st_rate"], 2)
        if r["apprentice"]:
            self.learners[(who[1], rate)][r["firm"]].update(line.counties)
        if before_law:
            self.rates_before[who].add(rate)
            if not r["apprentice"]:
                self.journey_before[who].add(rate)

    def as_judged(self, r: dict, line: Line, v: Verdict) -> None:
        if v.kind in ("right", "clear") and r["week_pay"]:
            self.lawful.add(_same_work(r))
        if v.kind == "right":
            self.confirmed[_entry(v.law)].add(r["firm"])
        if v.kind in ("right", "clear") and not line.apprentice:
            self.journey_now[(r["firm"], family(r["trade"]))].add(line.straight_rate)

    def apprentice_rate(self, r: dict, line: Line, v: Verdict, law: Law) -> str | None:
        """Words for why this rate is an apprentice's, if the record says so."""
        who, rate = (r["firm"], family(r["trade"])), round(line.straight_rate, 2)
        firms = self.learners.get((who[1], rate), {})
        if r["firm"] in firms:
            return "what this firm files for its own apprentices on other lines"
        def same_wages(county: str) -> bool:  # one agreement often covers many counties
            return law.lowest(line.trade, county, line.week_ending) == (v.lowest["title"], v.lowest["rate"])

        others = [f for f, where in firms.items() if where & set(line.counties) or any(map(same_wages, where))]
        if others and not is_round(rate):
            return f"what {len(others)} other firm{'s file' if len(others) > 1 else ' files'} for apprentices in this trade under the same listed wages"
        near = {x for x in self.journey_before[who] if x >= NEAR_THE_LAW * v.lowest["rate"]}
        for rates, when in ((self.journey_now[who], "pays its journeyworkers"),
                            (near, f"paid its journeyworkers before {law.starts:%B %Y}")):
            for full in sorted(rates):
                for step in COMMON_STEPS:
                    if abs(rate - full * step / 100) < CENT:
                        return f"{step}% of the ${full:.2f} this firm {when}, an apprentice's share"
        return None


SERVICES = "the contract is for services, which fall under another wage law (Article 9) with wages of its own"
NO_SUCH_PROJECT = "the State has no project under the number on the form"
NOT_READ = "the State's record of this project has not been read yet"


def judge(rows, law: Law, counties: dict, projects: dict):
    """Verdict for every line in force. Returns [(row, verdict, same rate as before)], how many
    lines are older than this edition of the law, and what the record says as a whole."""
    gc.disable()  # millions of small objects and no loops among them: looking for loops took most of the time
    known, judged, too_early = Known(), [], 0
    starts = law.starts.isoformat()
    for r in rows:
        project = projects.get(record.project_key(r["project"]))
        line = to_line(r, counties, project)
        known.as_filed(r, line, before_law=r["week"] < starts)
        if r["week"] < starts:
            too_early += 1
            continue
        r["counties"], r["line"] = line.counties, line
        v = Verdict("unknown", SERVICES) if project and project["article"] == 9 else check(line, law)
        if not line.counties and not project and record.project_key(r["project"]):
            known.unread.add(record.project_key(r["project"]))  # the State knows where the job is
        known.as_judged(r, line, v)
        judged.append((r, line, v))

    judged = [(r, line, _in_the_record(r, line, v, known, law, projects.get(record.project_key(r["project"])))
               if v.kind in FLAGGED else v) for r, line, v in judged]
    same_rate, looks_short, filing = defaultdict(set), defaultdict(set), defaultdict(set)
    for r, line, v in judged:
        filing[(line.trade, line.counties)].add(r["firm"])
        if v.kind == "short":
            same_rate[_rate_key(line, v)].add(r["firm"])
            looks_short[(line.trade, line.counties)].add(r["firm"])
    out = []
    for r, line, v in judged:
        if v.kind == "short":
            here = (line.trade, line.counties)
            if len(same_rate[_rate_key(line, v)]) >= SAME_RATE_FIRMS:
                v = Verdict("unknown", "several firms file exactly this rate, so this program may have missed a wage")
            elif 2 <= len(looks_short[here]) >= DOUBTFUL_SHARE * len(filing[here]):
                v = Verdict("unknown", "a third or more of the firms filing this specialty here look short, so this program may be wrong about it")
        kept = v.kind == "short" and line.straight_rate < v.lowest["rate"] - CENT and (
            round(r["st_rate"], 2) in known.rates_before[(r["firm"], family(r["trade"]))])
        out.append((r, v, kept))
    return out, too_early, known


def _in_the_record(r: dict, line: Line, v: Verdict, known: Known, law: Law, project: dict | None) -> Verdict:
    """Look at a flagged line again, with what the State and the rest of the record know."""
    if not project:
        key = record.project_key(r["project"])
        if key:
            known.unread.add(key)
        return Verdict("unknown", NOT_READ if key else NO_SUCH_PROJECT)
    if project["article"] != 8:
        return Verdict("unknown", NO_SUCH_PROJECT)
    if v.kind == "short" and r["week_pay"] and _same_work(r) in known.lawful:
        v = Verdict("ask", "corrected", doubts=v.doubts, law=v.lowest, lowest=v.lowest)
    if v.kind == "short" and not line.apprentice and line.straight_rate < v.lowest["rate"] - CENT:
        label = known.apprentice_rate(r, line, v, law)
        as_learner = dict(v.law, label=label, rate=line.straight_rate, outside=0.0)
        if label and explains(line, as_learner, v.total):
            v = Verdict("ask", "title", doubts=v.doubts, lowest=v.lowest, law=as_learner)
    for entry in (v.law, v.lowest):
        others = known.confirmed[_entry(entry)] - {r["firm"]}
        entry["confirmed_by"] = len(others)
        if not others:
            return Verdict("unknown", "no other firm's payroll confirms this program's reading of that page")
    return v


def _same_work(r: dict) -> tuple:
    return r["firm"], record.project_key(r["project"]) or r["project"], r["week"], r["week_pay"]


def _entry(law: dict) -> tuple:
    return law["county"], law["title"], law["entry"]


def _rate_key(line: Line, v: Verdict) -> tuple:
    """Lines that would all be wrong together if this program had misread one wage."""
    low = line.straight_rate < v.lowest["rate"] - CENT and line.straight_hours > 0
    if not low and not line.overtime_hours:
        return ("hours", id(v))
    rate = round(line.straight_rate if low else line.overtime_rate, 2)
    return low, family(line.trade), rate, (v.lowest["title"], v.lowest["rate"]) if is_round(rate) else "anywhere"


def shard(key: str) -> str:
    """Answers are kept in 256 groups, so a web host sees which group was read, not which firm.
    The page computes the same number (FNV-1a)."""
    h = 2166136261
    for byte in key.encode():
        h = ((h ^ byte) * 16777619) & 0xFFFFFFFF
    return f"{(h ^ (h >> 16)) & 0xFF:02x}"


def slug(name: str) -> str:
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return f"{plain}-{hashlib.sha256(name.lower().encode()).hexdigest()[:6]}"


def item(r: dict, v: Verdict, kept: bool, times: int) -> dict:
    def tidy(d: dict) -> dict:
        return {k: (round(x, 4) if isinstance(x, float) else x) for k, x in d.items()}

    def entry(d: dict) -> dict:
        return {k: d[k] for k in ("county", "title", "label", "rate", "page", "confirmed_by")}

    return dict(
        kind=v.kind, why=v.why, firm=r["firm"], project=r["project"], project_name=r["project_name"], week=r["week"],
        trade=r["trade"], apprentice=r["apprentice"], counties=list(r["counties"]), times=times,
        st_hours=r["st_hours"], ot_hours=r["ot_hours"], st_rate=r["st_rate"], ot_rate=r["ot_rate"],
        week_pay=r["week_pay"], owed=round(v.owed, 2),
        if_not=round(sum(d["owed"] for d in v.doubts), 2),  # ask: missing if no innocent reading is true
        total=tidy(v.total) if v.total else None, law=entry(v.law), lowest=entry(v.lowest), still=v.law.get("still", 0),
        kept_old_rate=kept, source=record.line_url(r),
    )


def write(judged, too_early: int, law: Law, seal: dict, out: Path) -> dict:
    # The files have fixed names, so each build writes over the last one and removes nothing.
    (out / "firm").mkdir(parents=True, exist_ok=True)
    (out / "project").mkdir(exist_ok=True)

    firms, projects = defaultdict(lambda: _tally()), defaultdict(lambda: _tally())
    total, reasons = Counter(), Counter()
    groups: dict[tuple, list] = {}
    for r, v, kept in judged:
        total[v.kind] += 1
        if v.kind == "unknown":
            reasons[v.why] += 1
        key = record.project_key(r["project"])
        _add(firms[r["firm"]], r, v, key)
        if key:
            _add(projects[key], r, v, r["firm"])
        if v.kind in FLAGGED:
            # The same pay for the same week on one project is one person's, even when it is filed twice, with
            # other hours, or under several contract numbers. "At least" counts it once, at its largest.
            pay = r["week_pay"] or (r["st_hours"], r["ot_hours"], r["project"])
            same = r["firm"], key or r["project"], r["week"], r["trade"], r["st_rate"], r["ot_rate"], pay, v.kind, v.why
            group = groups.setdefault(same, [r, v, kept, 0])
            group[3] += 1
            if (v.owed, _at_stake(v)) > (group[1].owed, _at_stake(group[1])):
                group[:3] = r, v, kept
    weeks: dict[tuple, float] = {}  # a person's week, wherever it was filed: a firm's total counts it once
    for r, v, _, _ in groups.values():
        key = record.project_key(r["project"])
        person = r["firm"], r["week"], r["trade"], r["st_rate"], r["ot_rate"], r["week_pay"] or (r["st_hours"], r["ot_hours"], r["project"])
        more = max(0.0, v.owed - weeks.get(person, 0.0))
        weeks[person] = weeks.get(person, 0.0) + more
        firms[r["firm"]]["owed"] += more
        if key:
            firms[r["firm"]]["inside"][key][3] += v.owed
            projects[key]["owed"] += v.owed
            projects[key]["inside"][r["firm"]][3] += v.owed

    by_firm, by_project = defaultdict(list), defaultdict(list)
    for r, v, kept, times in groups.values():
        i = item(r, v, kept, times)
        by_firm[r["firm"]].append(i)
        key = record.project_key(r["project"])
        if key:
            by_project[key].append(i)

    def order(items):
        return sorted(items, key=lambda i: (i["kind"] != "short", -i["owed"], -i["if_not"], i["week"]))

    names, jobs = [], []
    groups_of = {"firm": defaultdict(dict), "project": defaultdict(dict)}
    for name, t in sorted(firms.items(), key=lambda kv: kv[0].lower()):
        body = dict(firm=name, **_public(t), projects=_children(t), items=order(by_firm[name]))
        groups_of["firm"][shard(slug(name))][slug(name)] = body
        names.append([name, slug(name), t["lines"], t["kinds"]["short"], t["kinds"]["ask"]])
    for key, t in sorted(projects.items()):
        body = dict(project=key, name=t["name"], agency=t["agency"], **_public(t),
                    firms=_children(t), items=order(by_project[key]))
        groups_of["project"][shard(key)][key] = body
        jobs.append([key, t["name"][:90], len(t["inside"]), t["lines"], t["kinds"]["short"]])
    for kind, parts in groups_of.items():
        for part in (f"{n:02x}" for n in range(256)):
            _dump(out / kind / f"{part}.json", parts.get(part, {}))
    _dump(out / "firms.json", names)
    _dump(out / "projects.json", jobs)

    shorts = [(r, v, kept) for r, v, kept, _ in groups.values() if v.kind == "short"]
    asked = Counter(v.why for _, v, _ in judged if v.kind == "ask")
    stats = dict(
        published=seal["published"], fingerprint=seal["fingerprint"], judged_on=date.today().isoformat(),
        law=dict(published=law.data["published"], source=law.data["source"], sha256=law.data["source_sha256"],
                 pages=law.data["source_pages"], from_=law.data["in_force_from"], to=law.data["in_force_to"]),
        lines_in_record=len(judged) + too_early, lines_before_law=too_early, lines_judged=len(judged),
        firms=len(firms), projects=len(projects), kinds={k: total[k] for k in KINDS},
        firms_short=sum(1 for t in firms.values() if t["kinds"]["short"]),
        firms_ask=sum(1 for t in firms.values() if t["kinds"]["ask"]),
        owed=round(sum(weeks.values()), 2),
        asked=dict(asked.most_common()), unknown=dict(reasons.most_common()),
        kept_old_rate=dict(lines=sum(1 for *_, k in judged if k), firms=len({r["firm"] for r, _, k in judged if k}),
                           owed=round(sum(v.owed for _, v, k in shorts if k), 2)),
    )
    _dump(out / "stats.json", stats)
    return stats


def _at_stake(v: Verdict) -> float:
    return sum(d["owed"] for d in v.doubts)


def _tally() -> dict:
    return dict(lines=0, kinds=Counter(), unsure=Counter(), owed=0.0, name="", agency="",
                first="9999", last="", inside=defaultdict(lambda: [0, 0, 0, 0.0, "", "", 0]))


def _add(t: dict, r: dict, v: Verdict, inside: str) -> None:
    t["lines"] += 1
    t["kinds"][v.kind] += 1
    if v.kind == "unknown":
        t["unsure"][v.why] += 1
    t["first"], t["last"] = min(t["first"], r["week"]), max(t["last"], r["week"])
    t["name"] = t["name"] or r["project_name"]
    t["agency"] = t["agency"] or r["agency"]
    if inside:
        c = t["inside"][inside]
        c[0] += 1
        c[1] += v.kind == "short"
        c[2] += v.kind == "ask"
        c[4] = c[4] or r["project_name"]
        c[5] = max(c[5], r["week"])
        c[6] += v.kind != "unknown"


def _public(t: dict) -> dict:
    return dict(lines=t["lines"], kinds={k: t["kinds"][k] for k in KINDS},
                unsure=dict(t["unsure"].most_common()), owed=round(t["owed"], 2),
                first=t["first"], last=t["last"])


def _children(t: dict) -> list:
    rows = [dict(key=k, id=slug(k), lines=c[0], short=c[1], ask=c[2], owed=round(c[3], 2),
                 name=c[4], last=c[5], judged=c[6]) for k, c in t["inside"].items()]
    return sorted(rows, key=lambda x: (-x["owed"], -x["ask"], x["key"]))


def answer(built: Path, kind: str, key: str) -> dict | None:
    path = built / kind / f"{shard(key)}.json"
    return json.loads(path.read_text(encoding="utf-8")).get(key) if path.exists() else None


def _dump(path: Path, body) -> None:
    path.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def build(root: Path = Path("."), day: Path | None = None, say=print) -> dict:
    began = time.time()
    day = day or record.latest(root / "data" / "raw")
    if not day:
        sys.exit("There is no copy of the State's record yet. Run:  python -m footing fetch")
    law, counties = load_law(root / "law")
    judged, too_early, known = judge(record.read(day), law, counties, jobs.load(root / "law"))
    seal = json.loads((day / "seal.json").read_text())
    stats = write(judged, too_early, law, seal, root / "data" / "build")
    _dump(root / "data" / "build" / "unread.json", sorted(known.unread))
    if known.unread:
        say(f"{len(known.unread):,} more projects have something to say about them, but nothing is said until the State's page for "
            "each has been read. Run:  python -m footing jobs   and then build again.")
    say(f"Judged {stats['lines_judged']:,} lines in {time.time() - began:.0f} seconds.")
    return stats
