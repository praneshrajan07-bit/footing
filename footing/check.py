"""Judge one payroll line against the law, giving the contractor the benefit of every doubt.

A line says: this worker, in this week, on this project, worked so many hours at straight
time and so many at overtime, at these two hourly rates. The public record does not say which
group within a trade the worker belongs to, or how much of the rate is benefits paid in cash.
So the question asked here is not "is this right?" but the one that can be answered:

    Is there ANY lawful way to read this line?

Three facts of New York law make the answer "no" for some lines, whatever is unknown:

  BASE      A worker's hourly rate may not be below the lowest wage the State lists for the
            trade in that county. Benefits are owed on top and cannot stand in for wages.
  PREMIUM   Every overtime code in the schedule is time and a half or more. Benefits paid in
            cash carry no premium, and a few trades exclude part of the wage. So the overtime
            rate must exceed the straight-time rate by at least half of the lowest wage that
            carries the premium.
  FORTY     More than eight hours a day or five days a week is overtime. So no week can hold
            more than 40 hours at straight time.

Other readings can still clear a line that breaks one of these rules, and they are common:

  title     The rate equals a registered apprentice's wage to the cent, but the filing says
            journeyworker. Most likely the title on the form is wrong, not the pay.
  form      The numbers on the form do not add up to the law, but the pay may be right: the
            week's total pay covers the lawful minimum for these hours, or the overtime rate is
            time and a half of a listed wage with the cash benefits left out.

So the verdict is one of: "right" (equal to the law to the cent), "clear" (nothing on its face
is below the law), "title", "form", "short" (no lawful reading; `owed` is the least that is
missing) and "unknown" (the public record or this program cannot decide, and why).
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

CENT = 0.011  # filings round half-cents either way
STATE_MINIMUM_WAGE = 16.00  # upstate, 2026: nobody's base wage can be lower
HIGHEST_PLAUSIBLE_RATE = 300.0

# The portal's trade names on the left, the schedule's on the right. Each family is wide on
# purpose: a filer who picked a neighbouring label is judged by the lowest wage of them all.
FAMILIES = [
    (r"^Laborer", r"^Laborer"),
    (r"^Survey Crew", r"^Operating Engineer - Survey"),
    (r"^Operating Engineer", r"^Operating Engineer(?! - Survey)"),
    (r"^Lineman Electrician", r"^(Lineman Electrician|Electrician|Broadband)"),
    (r"^Electrician", r"^(Electrician|Lineman Electrician - Teledata|Broadband)"),
    (r"^Broadband", r"^(Broadband|Lineman Electrician - Teledata)"),
    (r"^(Carpenter|Millwright)", r"^(Carpenter|Millwright)"),
    (r"^Teamster", r"^Teamster"),
    (r"^Sheetmetal", r"^Sheetmetal"),
    (r"^(Plumber|Steamfitter|Sprinkler Fitter)", r"^(Plumber|Steamfitter|Sprinkler Fitter)"),
    (r"^Roofer", r"^Roofer"),
    (r"^Ironworker", r"^Iron ?[Ww]orker"),
    (r"^Painter", r"^Painter"),
    (r"^Glazier", r"^Glazier"),
    (r"^(Mason|Plasterer)", r"^(Mason|Plasterer)"),
    (r"^(Insulator|Asbestos Worker)", r"^(Insulator|Asbestos Worker|Laborer)"),
    (r"^Elevator Constructor", r"^Elevator Constructor"),
    (r"^Boiler ?Maker", r"^Boilermaker"),
]


# Work that more than one trade does. A specialty is also judged by the other trade's wages.
SHARED_WORK = [
    (r"Line Strip|Thermoplastic|Linerman", r"^(Laborer|Painter)"),
    (r"Asbestos|Hazardous|Lead|Toxic|Anticontamination", r"^(Laborer|Insulator|Asbestos Worker)"),
    (r"Taper", r"^(Painter|Carpenter)"),
]
# Apprentice scales nearly always climb in these steps, also where the page prints none.
COMMON_STEPS = (40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95)


def law_titles(trade: str) -> str | None:
    """A pattern for every trade in the schedule whose wages may lawfully apply to this work."""
    if "Residential" in trade:
        return None  # the residential schedule is a separate document
    found = [law for portal, law in FAMILIES if re.match(portal, trade)][:1]
    found += [law for words, law in SHARED_WORK if re.search(words, trade)] if found else []
    return "|".join(f"(?:{p})" for p in found) or None


def family(trade: str) -> str:
    """The trade itself, without its specialty: 'Laborer - Flagman' is 'Laborer'."""
    return trade.split(" - ")[0]


@dataclass
class Line:
    trade: str | None
    counties: tuple[str, ...]
    week_ending: date
    straight_hours: float
    overtime_hours: float
    straight_rate: float
    overtime_rate: float
    apprentice: bool = False
    week_pay: float = 0.0  # as filed; may be take-home pay or cover other jobs, so it can only clear


@dataclass
class Verdict:
    kind: str  # right | clear | title | form | short | unknown
    why: str = ""
    owed: float = 0.0  # the least that is missing if the form means what it says
    owed_whatever_the_title: float = 0.0  # the least that is missing even for the newest apprentice
    findings: list[dict] = field(default_factory=list)
    law: dict | None = None  # the wage relied on: county, trade title, group, rate, page


class Law:
    def __init__(self, data: dict):
        self.data = data
        self.starts = date.fromisoformat(data["in_force_from"])
        self.ends = date.fromisoformat(data["in_force_to"])
        # The days on which any wage changes. Between two of them the law stands still.
        self._changes = sorted({w["from"] for es in data["counties"].values() for e in es for w in e["wages"]})
        self._pattern: dict = {}
        self._place: dict = {}

    def in_force(self, week_ending: date) -> bool:
        """True when the whole seven-day week lies inside this edition of the schedule."""
        return self.starts <= week_ending - timedelta(days=6) and week_ending <= self.ends

    def place(self, trade: str, counties: tuple[str, ...], week_ending: date) -> "Place":
        """All the State lists for this family of trades where the work was done, in that week."""
        if trade not in self._pattern:
            self._pattern[trade] = law_titles(trade)
        pattern = self._pattern[trade]
        on = week_ending.isoformat()
        on = max((d for d in self._changes if d <= on), default=on)
        key = (pattern, counties, on)
        if key not in self._place:
            self._place[key] = Place(
                [(c, e) for c in counties for e in self.data["counties"].get(c, [])
                 if pattern and "Residential" not in e["title"] and re.match(pattern, e["title"])], on)
        return self._place[key]


class Place:
    def __init__(self, entries: list[tuple[str, dict]], on: str):
        self.wages, self.learners = [], []
        percents = sorted({p for _, e in entries for p in e["apprentice_percents"]})
        for county, e in entries:
            source = dict(county=county, title=e["title"], page=e["page"])
            cash = sorted({b["rate"] for b in e["benefits"]})
            now = [w for w in e["wages"] if w["from"] <= on]
            for w in now:
                self.wages.append(dict(source, label=w["label"], rate=w["rate"], cash=cash,
                                       outside=e["outside_premium"]))
            scale = [(d, "a step of the apprentice scale") for d in e["apprentice_dollars"]]
            scale += [(round(w["rate"] * p / 100, 2), f"{p:g}% of ${w['rate']:.2f}")
                      for w in now for p in sorted({*percents, *COMMON_STEPS})]
            extras = sorted(set(cash) | set(e["apprentice_dollars"]))
            self.learners += [dict(source, label=how, rate=rate, cash=extras)
                              for rate, how in scale if rate >= STATE_MINIMUM_WAGE]
        # A page this program could not read may list a lower wage than any it did read.
        self.all_read = all(e["wages"] for _, e in entries)
        if self.wages:
            self.lowest = min(self.wages, key=lambda w: w["rate"])
            self.premium_base = min(w["rate"] - w["outside"] for w in self.wages)
            self.learner_floor = max(STATE_MINIMUM_WAGE, min(
                [w["rate"] * p / 100 for w in self.wages for p in percents or [100 * STATE_MINIMUM_WAGE / w["rate"]]]
                + [d for _, e in entries for d in e["apprentice_dollars"] if d >= STATE_MINIMUM_WAGE]))
        self._exact = defaultdict(list)
        for w in self.wages:
            for cash in [0.0] + w["cash"]:
                self._exact[round(100 * (w["rate"] + cash))].append((w, cash))
        self._learner = {round(100 * w["rate"]): w for w in reversed(self.learners)}
        self._bare_overtime = {round(100 * (w["rate"] * times - w["outside"] * (times - 1))): dict(w, times=times)
                               for w in self.wages for times in (2.0, 1.5)}

    def overtime_without_benefits(self, ot: float) -> dict | None:
        """The listed wage whose overtime this rate equals, if no cash benefits are added to it."""
        cents = round(100 * ot)
        return next((self._bare_overtime[c] for c in (cents, cents - 1, cents + 1)
                     if c in self._bare_overtime), None)

    def exactly(self, line: Line) -> dict | None:
        """The listed wage this line equals to the cent, alone or with its benefits in cash."""
        cents = round(100 * line.straight_rate)
        for near in (cents, cents - 1, cents + 1):
            for w, cash in self._exact.get(near, ()):
                if line.overtime_hours == 0:
                    return dict(w, cash_benefits=cash)
                for times in (1.5, 2.0):
                    due = w["rate"] * times - w["outside"] * (times - 1) + cash
                    if abs(line.overtime_rate - due) < 2 * CENT:
                        return dict(w, cash_benefits=cash, times=times)
        return None

    def learner(self, st: float, ot: float) -> dict | None:
        """The apprentice wage this pay equals, alone or with benefits in cash."""
        def near(rate):
            cents = round(100 * rate)
            return next((self._learner[c] for c in (cents, cents - 1, cents + 1)
                         if c in self._learner), None)
        w = near(st)
        if w:
            return dict(w, cash_benefits=0.0)
        if ot > st:
            base = 2 * (ot - st)  # the wage that this overtime premium implies
            w = near(base)
            if w and any(abs(st - base - c) < 0.031 for c in w["cash"]):
                return dict(w, cash_benefits=round(st - w["rate"], 2))
        return None


def check(line: Line, law: Law) -> Verdict:
    if not law.in_force(line.week_ending):
        return Verdict("unknown", "this edition of the wage schedule does not cover that week")
    if not line.trade:
        return Verdict("unknown", "the filing names no trade")
    if not line.counties:
        return Verdict("unknown", "the project's ZIP code is not in New York")
    if not 0 < line.straight_rate <= HIGHEST_PLAUSIBLE_RATE:
        return Verdict("unknown", "the hourly rate is missing or cannot be an hourly rate")
    if line.overtime_hours > 0 and line.overtime_rate <= 0:
        return Verdict("unknown", "overtime hours are filed without an overtime rate")
    place = law.place(line.trade, line.counties, line.week_ending)
    if not place.wages:
        return Verdict("unknown", "the schedule loaded here has no wages for that trade")
    if not place.all_read:
        return Verdict("unknown", "a page of the schedule for that trade could not be read")

    if line.apprentice:
        base = premium_base = place.learner_floor
    else:
        base, premium_base = place.lowest["rate"], place.premium_base
    findings = _below(line, base, premium_base)
    if not findings:
        match = None if line.apprentice else place.exactly(line)
        return Verdict("right", law=match) if match else Verdict("clear", law=place.lowest)

    if not line.apprentice:
        learner = place.learner(line.straight_rate, line.overtime_rate if line.overtime_hours else 0)
        if learner and not _below(line, learner["rate"], learner["rate"] - learner.get("outside", 0)):
            return Verdict("title", findings=findings, law=learner)
    if line.week_pay >= _least_lawful_pay(line, base, premium_base) - 0.5:
        return Verdict("form", "week", findings=findings, law=place.lowest)
    if [f["rule"] for f in findings] == ["PREMIUM"] and not line.apprentice:
        bare = place.overtime_without_benefits(line.overtime_rate)
        if bare and line.straight_rate > bare["rate"] + CENT:
            return Verdict("form", "benefits", findings=findings, law=bare)
    owed = sum(f["owed"] for f in findings)
    kindest = _below(line, STATE_MINIMUM_WAGE, STATE_MINIMUM_WAGE)
    return Verdict("short", owed=owed, findings=findings, law=place.lowest,
                   owed_whatever_the_title=min(owed, sum(f["owed"] for f in kindest)))


def _below(line: Line, base: float, premium_base: float) -> list[dict]:
    """The rules this line breaks if the worker's lawful base wage is only `base`."""
    st, ot, out = line.straight_rate, line.overtime_rate, []
    under = st < base - CENT
    if under and line.straight_hours > 0:
        out.append(dict(rule="BASE", hours=line.straight_hours, paid=st, least=base,
                        owed=(base - st) * line.straight_hours))
    if line.overtime_hours > 0:
        least = max(st, base) + 0.5 * premium_base
        if ot < least - CENT:
            out.append(dict(rule="PREMIUM", hours=line.overtime_hours, paid=ot, least=least,
                            owed=(least - ot) * line.overtime_hours))
    if line.straight_hours > 40 + CENT:
        extra = line.straight_hours - 40
        out.append(dict(rule="FORTY", hours=extra, paid=st, least=max(st, base) + 0.5 * premium_base,
                        owed=extra * 0.5 * premium_base))
    return out


def _least_lawful_pay(line: Line, base: float, premium_base: float) -> float:
    st, half = max(line.straight_rate, base), 0.5 * premium_base
    late = max(0.0, line.straight_hours - 40)
    return st * line.straight_hours + (st + half) * line.overtime_hours + half * late
