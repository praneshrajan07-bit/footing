"""Try to break the program on the State's real record, and print what happened.

Four questions, each answered by a trial anyone can repeat:

1. Was the law read correctly? Sworn payrolls equal the wages this program read, to the cent,
   far more often than they equal a false law in which every wage is 37 cents higher. The false
   law has as many wages, so it has as many chances to match by luck.
2. Does it see underpayment? Lines that equal the law are cut by a known part, and judged.
3. Does it accuse the innocent? Lines that equal the law are filed again with the mistakes that
   real filers make, and judged. Every "short" here is a false accusation.
4. Would a simple rule do? The rule most people would write first, and the best simple rule there
   is, are run on the same lines.

The planted lines are made from real ones and judged exactly as real ones are. The random
choices are fixed by a seed, so two runs give the same numbers.
"""
from __future__ import annotations

import copy
import json
import random
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

from . import jobs, record
from .build import WEEK, _in_the_record, judge, load_law
from .check import FULL_WEEK, Law, add_up, check

SEED = 2026
SAMPLE = 3000
FALSE_CENTS = 37
CUTS = (6, 12, 22, 33, 43)  # percent; not the 5% steps in which apprentices are paid


def false_law(law: Law, cents: int = FALSE_CENTS) -> Law:
    """The same schedule with every wage moved, so that a match with it can only be luck."""
    data = copy.deepcopy(law.data)
    for entries in data["counties"].values():
        for e in entries:
            for w in e["wages"]:
                w["rate"] = round(w["rate"] + cents / 100, 4)
    return Law(data)


def verdict(r: dict, line, known, law: Law) -> str:
    """How build.py would judge this line if the firm had filed it, on a construction job the State knows."""
    v = check(line, law)
    job = dict(article=8, counties=list(line.counties), homes=line.homes)
    return _in_the_record(r, line, v, known, law, job).kind if v.kind in ("ask", "short") else v.kind


def share(n: int, of: int) -> str:
    return f"{100 * n / of:.1f}%" if of else "none"


def prove(root: Path, say=print) -> dict:
    began, found = time.time(), {}
    law, counties = load_law(root / "law")
    day = record.latest(root / "data" / "raw")
    judged, _, known = judge(record.read(day), law, counties, jobs.load(root / "law"))
    lines = [(r, r["line"], v) for r, v, _ in judged]
    rng = random.Random(SEED)

    # 1. the law
    some = rng.sample([(r, line) for r, line, v in lines if v.kind != "unknown"], 60_000)
    wrong = false_law(law)
    true_hits = sum(check(line, law).kind == "right" for _, line in some)
    luck = sum(check(line, wrong).kind == "right" for _, line in some)
    found["law"] = dict(lines=len(some), equal=true_hits, equal_to_false_law=luck)
    say(f"1. Was the law read correctly?\n"
        f"   Of {len(some):,} real lines, {share(true_hits, len(some))} equal a wage this program read from the law, to the cent.\n"
        f"   With every wage moved by {FALSE_CENTS} cents, {share(luck, len(some))} do. That is what luck gives.\n")

    exact = [(r, line, v) for r, line, v in lines
             if v.kind == "right" and not line.apprentice and 8 <= line.straight_hours <= FULL_WEEK]

    # 2. underpayment
    say("2. Does it see underpayment? (lines that equal the law, cut by a known part)")
    found["cuts"] = {}
    for cut in CUTS:
        kinds = Counter()
        for r, line, _ in rng.sample(exact, SAMPLE):
            part = 1 - cut / 100
            low = replace(line, straight_rate=round(line.straight_rate * part, 2), overtime_rate=round(line.overtime_rate * part, 2),
                          week_pay=round(line.week_pay * part, 2))
            kinds[verdict(r, low, known, law)] += 1
        found["cuts"][cut] = dict(kinds)
        missed = kinds["right"] + kinds["clear"]
        say(f"   paid {cut:>2}% too little: {share(kinds['short'], SAMPLE):>6} called short, {share(kinds['ask'], SAMPLE):>6} asked about, "
            f"{share(missed, SAMPLE):>6} missed, {share(kinds['unknown'], SAMPLE):>6} not judged")

    # 3. innocent mistakes
    say("\n3. Does it accuse the innocent? (the same lines, filed with an honest mistake)")
    everywhere = sorted({line.counties for _, line, _ in lines if line.counties})
    found["mistakes"] = {}
    for name, spoil in MISTAKES.items():
        kinds, tried = Counter(), 0
        for r, line, v in rng.sample(exact, len(exact)):
            made = spoil(line, v, law, rng, everywhere)
            if made is None:
                continue
            tried += 1
            before = known._crew(r, line, line.week_ending - WEEK)
            merged = made.straight_hours > FULL_WEEK and known.crew[before] > 0
            known.crew[before] -= merged  # two weeks on one line: this worker is missing from the week before
            kinds[verdict(r, replace(made, week_pay=0.0), known, law)] += 1
            known.crew[before] += merged
            if tried == SAMPLE:
                break
        found["mistakes"][name] = dict(tried=tried, **kinds)
        say(f"   {name:<46} {tried:>5,} lines: {kinds['short']:>3} called short ({share(kinds['short'], tried)}), {kinds['ask']:>5,} asked about")

    # 4. simple rules
    fair = [(line, v) for _, line, v in lines if v.kind != "unknown"]
    say(f"\n4. Would a simple rule do? ({len(fair):,} lines that can be judged)")
    found["simple_rules"] = dict(lines=len(fair))
    for name, rule in (("first", first_rule), ("best", best_rule)):
        accused = Counter(v.kind for line, v in fair if rule(line, law))
        found["simple_rules"][name] = dict(accused=sum(accused.values()), by_kind=dict(accused))
        say(f"   {rule.__doc__.splitlines()[0]}\n"
            f"      accuses {sum(accused.values()):,} lines. {accused['right']:,} of them equal the law to the cent, "
            f"and {accused['ask']:,} show an innocent reason in their own numbers.")
    say(f"   This program calls {sum(v.kind == 'short' for _, v in fair):,} of them short.")
    say(f"\nDone in {time.time() - began:.0f} seconds.")
    return found


def best_rule(line, law: Law) -> bool:
    """The best simple rule: the line pays less than the lowest wage listed for the trade there."""
    place = law.place(line.trade, line.counties, line.week_ending, line.homes)
    wage, overtime = (place.learner_floor, 1.5 * place.learner_floor) if line.apprentice else (place.lowest["rate"], place.lowest_overtime)
    return add_up(line, wage, overtime)["missing"] >= 1


def first_rule(line, law: Law) -> bool:
    """The first rule most people write: below the first wage listed, or overtime below time and a half of the rate."""
    place = law.place(line.trade, line.counties, line.week_ending, line.homes)
    exact_name = [w for w in place.wages if w["title"].split(" - ")[0] == line.trade.split(" - ")[0]] or place.wages
    first = min(exact_name, key=lambda w: w["page"])["rate"] * (0.4 if line.apprentice else 1)
    return line.straight_rate < first - 0.011 or (
        line.overtime_hours > 0 and line.overtime_rate < 1.5 * line.straight_rate - 0.02)


# ---- honest mistakes, each made the way filers make it ----

def _apprentice_as_journeyworker(line, v, law, rng, _):
    entry = next(e for e in law.data["counties"][v.law["county"]] if (e["title"], e["page"]) == (v.law["title"], v.law["entry"]))
    scale = [d for d in entry["apprentice_dollars"] if 16 <= d < v.law["rate"]] or [
        round(v.law["rate"] * p / 100, 2) for p in entry["apprentice_percents"] if v.law["rate"] * p >= 1600]
    if not scale:
        return None
    rate = rng.choice(scale)
    return replace(line, straight_rate=rate, overtime_rate=round(1.5 * rate, 2))


def _wrong_county(line, v, law, rng, everywhere):
    return replace(line, counties=(v.law["county"], *rng.choice([c for c in everywhere if v.law["county"] not in c])))


def _benefits_left_out_of_overtime(line, v, law, rng, _):
    cash = [b for b in v.law.get("cash", []) if b > 2]
    if not cash:
        return None
    wage = v.law["rate"]
    return replace(line, straight_rate=round(wage + rng.choice(cash), 2), overtime_rate=round(1.5 * wage - 0.5 * v.law["outside"], 2),
                   overtime_hours=line.overtime_hours or rng.choice([2.0, 4.0, 8.0]))


def _two_weeks_on_one_line(line, v, law, rng, _):
    return replace(line, straight_hours=2 * line.straight_hours) if line.straight_hours > 24 else None


def _ordinary_hours_in_the_overtime_box(line, v, law, rng, _):
    return replace(line, straight_hours=0.0, overtime_hours=line.straight_hours, overtime_rate=line.straight_rate)


MISTAKES = {
    "an apprentice filed as a journeyworker": _apprentice_as_journeyworker,
    "the job's address in the wrong county": _wrong_county,
    "cash benefits left out of the overtime rate": _benefits_left_out_of_overtime,
    "two weeks on one line": _two_weeks_on_one_line,
    "ordinary hours typed in the overtime box": _ordinary_hours_in_the_overtime_box,
}


def main(root: Path) -> None:
    found = prove(root)
    (root / "data" / "build").mkdir(parents=True, exist_ok=True)
    (root / "data" / "build" / "proof.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
