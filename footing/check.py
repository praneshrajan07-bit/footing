"""Judge one payroll line against the law, giving the contractor the benefit of every doubt.

A line says: this worker, in this week, on this project, worked so many hours at the ordinary
rate and so many at the overtime rate. The public record does not say which group within a
trade the worker belongs to, or how much of a rate is benefits paid in cash. So the question
asked here is not "is this right?" but one that can be answered:

    Is everything this line pays less than the least that anyone in this trade may be paid
    here for these hours?

The least is the lowest wage the State lists for the whole trade in that county, for the first
40 hours of a week, and time and a half of it for every other hour. All the money on the line
counts towards it, whatever it is called. When even the sum is too small, no other class within
the trade and no benefit plan can make it lawful. Only a different form could: an apprentice's
title, another trade, another place. Such a line is "short", and `owed` is what is missing.

Many more lines pay enough in total but break a rule on their face: a rate below every listed
wage, overtime without its half on top, more than 40 hours at the ordinary rate. And many short
ones have an innocent reading that their own numbers support. Those are questions to put to the
firm, not findings. Such a line is "ask", and `why` says which question:

    title        the rate is an apprentice's, but the form says journeyworker
    county       the rate is exactly the wage listed for this trade in a county the job is not in
    residential  the rate is exactly the wage listed for residential work
    trade        the rate is exactly the wage listed for another trade in the same county
    benefits     the overtime rate is time and a half of a wage, without the cash benefits
    overtime     the overtime rate does not show the half on top, though the total is enough
    forty        more than 40 hours at the ordinary rate, though the total is enough
    rate         a rate below every listed wage, though the total is enough
    week         the form's total pay for the week is enough, though its rates are not
    slip         a number seems to stand in the wrong box, or to be one digit off
    box          no more than 40 hours in all, so the "overtime" may be ordinary time
    holiday      the hours above 40 may be a paid holiday in that week

The other verdicts: "right" (equal to the law to the cent), "clear" (nothing below the law on
its face) and "unknown" (the public record or this program cannot decide, and why).
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property, lru_cache
from math import floor

CENT = 0.011  # filings round half-cents either way
STATE_MINIMUM_WAGE = 16.00  # upstate, 2026: nobody's base wage can be lower
LOWEST_PLAUSIBLE_RATE, HIGHEST_PLAUSIBLE_RATE = 10.0, 300.0  # outside these, a typing slip
FULL_WEEK = 40
MOST_HOURS_IN_A_WEEK = 112  # sixteen hours a day, seven days
TOO_LITTLE_TO_RAISE = 1.00  # a week's difference under a dollar is rounding, not a claim
JUST_ABOVE = 1.005  # an apprentice paid up to half a percent more than a printed step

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
    found = [law for portal, law in FAMILIES if re.match(portal, trade)][:1]
    found += [law for words, law in SHARED_WORK if re.search(words, trade)] if found else []
    return "|".join(f"(?:{p})" for p in found) or None


def family(trade: str) -> str:
    """The trade itself, without its specialty: 'Laborer - Flagman' is 'Laborer'."""
    return trade.split(" - ")[0]


@dataclass(slots=True)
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
    homes: bool = False  # the State lists residential work for this project, so those wages count too


@dataclass(slots=True)
class Verdict:
    kind: str  # right | clear | ask | short | unknown
    why: str = ""
    owed: float = 0.0  # short: the least that is missing if the form means what it says
    total: dict | None = None  # short: the sum, with every number a reader needs to repeat it
    doubts: list[dict] = field(default_factory=list)  # ask: the rules it breaks on its face
    law: dict | None = None  # the entry relied on: county, trade title, label, rate, page
    lowest: dict | None = None  # the lowest wage of the trade there, which sets the least


class Law:
    def __init__(self, data: dict):
        self.data = data
        self.starts = date.fromisoformat(data["in_force_from"])
        self.ends = date.fromisoformat(data["in_force_to"])
        # The days on which any wage changes. Between two of them the law stands still.
        self._changes = sorted({w["from"] for es in data["counties"].values() for e in es for w in e["wages"]})
        self._pattern: dict = {}
        self._entries: dict = {}
        self._place: dict = {}
        self._listed: dict | None = None
        self._benefits: dict = {}
        self._lowest: dict = {}

    def in_force(self, week_ending: date) -> bool:
        """True when the whole seven-day week lies inside this edition of the schedule."""
        return self.starts <= week_ending - timedelta(days=6) and week_ending <= self.ends

    def pattern(self, trade: str) -> str | None:
        if trade not in self._pattern:
            self._pattern[trade] = law_titles(trade)
        return self._pattern[trade]

    def place(self, trade: str, counties: tuple[str, ...], week_ending: date, homes: bool = False) -> "Place":
        """All the State lists for this family of trades where the work was done, in that week."""
        pattern = self.pattern(trade)
        only_homes = "Residential" in trade  # small dwellings have wages of their own, on pages of their own
        where = (pattern, only_homes, homes, tuple(sorted(counties)))
        if where not in self._entries:
            found = []
            for c in where[3]:
                here = [e for e in self.data["counties"].get(c, [])
                        if ("Residential" in e["title"]) == only_homes or (homes and "Residential" in e["title"])]
                mine = [e for e in here if pattern and re.match(pattern, e["title"])]
                others = {t for e in mine for t in e["refers_to"]}
                found += [(c, e) for e in here if e in mine or any(e["title"].startswith(t) for t in others)]
            # The days on which one of these wages changes. Between two of them the law stands still.
            self._entries[where] = found, sorted({w["from"] for _, e in found for w in e["wages"]})
        found, changes = self._entries[where]
        on = max((d for d in changes if d <= week_ending.isoformat()), default="")
        if (where, on) not in self._place:
            self._place[where, on] = Place(found, on)
        return self._place[where, on]

    def lowest(self, trade: str, county: str, week_ending: date) -> tuple | None:
        """The trade title and amount of the lowest wage in one county, without all the rest."""
        pattern, on = self.pattern(trade), week_ending.isoformat()
        key = (pattern, "Residential" in trade, county, max((d for d in self._changes if d <= on), default=on))
        if key not in self._lowest:
            wages = [(w["rate"], e["title"]) for e in self.data["counties"].get(county, [])
                     if pattern and ("Residential" in e["title"]) == key[1] and re.match(pattern, e["title"])
                     for w in e["wages"] if w["from"] <= key[3]]
            self._lowest[key] = min(wages)[::-1] if wages else None
        return self._lowest[key]

    def benefits(self, counties: tuple[str, ...]) -> set[int]:
        """Every hourly benefit listed for any trade there, in cents."""
        if counties not in self._benefits:
            self._benefits[counties] = {round(100 * b["rate"]) for c in counties for e in self.data["counties"].get(c, []) for b in e["benefits"]}
        return self._benefits[counties]

    def _amounts(self) -> dict:
        """Every wage in the State's schedule by its amount in cents."""
        if self._listed is None:
            self._listed = defaultdict(list)
            for county, entries in self.data["counties"].items():
                for e in entries:
                    source = dict(county=county, title=e["title"], entry=e["page"], page=e["apprentice_page"])
                    for extra in [0.0] + e["add_ons"]:
                        for w in e["wages"]:
                            self._listed[round(100 * (w["rate"] + extra))].append(
                                dict(source, page=w["page"], label=w["label"], rate=round(w["rate"] + extra, 2), since=w["from"],
                                     learner=False, outside=e["outside_premium"] + extra))
                        for d in e["apprentice_dollars"]:
                            self._listed[round(100 * (d + extra))].append(
                                dict(source, label="", rate=round(d + extra, 2), since="", learner=True, outside=extra))
        return self._listed

    def elsewhere(self, line: Line) -> tuple[str, dict] | None:
        """Another entry of the schedule whose wage is exactly this rate, and what it would mean."""
        pattern, on, cents = self.pattern(line.trade), line.week_ending.isoformat(), round(100 * line.straight_rate)
        found = {}
        for near in (cents, cents - 1, cents + 1):
            for w in self._amounts().get(near, ()):
                if w["since"] > on:
                    continue
                if line.overtime_hours and line.overtime_rate < 1.5 * w["rate"] - 0.5 * w["outside"] - 0.10:
                    continue
                same_trade, here = re.match(pattern, w["title"]), w["county"] in line.counties
                home = ("Residential" in w["title"]) != ("Residential" in line.trade)  # the other schedule
                if w["learner"]:
                    if same_trade and not home and not here:
                        found.setdefault("title", dict(
                            w, label=f"a step of the State's apprentice scale for this trade in {w['county']} County"))
                elif same_trade and home and here and "Residential" in w["title"] and not line.homes:
                    found.setdefault("residential", w)
                elif same_trade and not home and not here:
                    found.setdefault("county", w)
                elif not same_trade and not home and here and near == cents:
                    found.setdefault("trade", w)
        return next(((why, found[why]) for why in ("county", "residential", "trade", "title") if why in found), None)


class Place:
    """The wages of one trade where a job is, in one week. The parts few lines need are worked out on demand."""

    def __init__(self, entries: list[tuple[str, dict]], on: str):
        self._entries, self._on, self.wages = entries, on, []
        self.most_cash = max((b["rate"] for _, e in entries for b in e["benefits"]), default=0.0)
        for county, e in entries:
            cash = {b["rate"] for b in e["benefits"]}
            cash = sorted({0.0, *cash, *e["add_ons"], *(c + a for c in cash for a in e["add_ons"])})
            self.wages += [dict(county=county, title=e["title"], entry=e["page"], page=w["page"], label=w["label"],
                                rate=w["rate"], cash=cash, outside=e["outside_premium"]) for w in e["wages"] if w["from"] <= on]
        # A page this program could not read may list a lower wage than any it did read.
        self.all_read = all(e["wages"] or e["refers_to"] for _, e in entries)
        if self.wages:
            percents = {p for _, e in entries for p in e["apprentice_percents"]}
            self.lowest = min(self.wages, key=lambda w: w["rate"])
            self.lowest_overtime = min(1.5 * w["rate"] - 0.5 * w["outside"] for w in self.wages)
            self.premium_base = min(w["rate"] - w["outside"] for w in self.wages)
            self.learner_floor = max(STATE_MINIMUM_WAGE, min(
                [w["rate"] * p / 100 for w in self.wages for p in percents or [100 * STATE_MINIMUM_WAGE / w["rate"]]]
                + [d for _, e in entries for d in e["apprentice_dollars"] if d >= STATE_MINIMUM_WAGE]))

    @cached_property
    def printed(self) -> set[int]:
        return {round(100 * a) for _, e in self._entries for a in e["printed"]}

    @cached_property
    def _exact(self) -> dict:
        found = defaultdict(list)
        for w in self.wages:
            for cash in w["cash"]:
                # A "base wage" is printed to work out overtime. By itself it is not what is owed.
                if cash or "base wage" not in w["label"].lower():
                    found[round(100 * (w["rate"] + cash))].append((w, cash))
        return found

    @cached_property
    def _bare_overtime(self) -> dict:
        return {round(100 * (w["rate"] * times - w["outside"] * (times - 1))): dict(w, times=times)
                for w in self.wages for times in (2.0, 1.5)}

    @cached_property
    def _steps(self) -> list[dict]:
        """Every apprentice wage the pages print, in dollars or as a share."""
        found = []
        for county, e in self._entries:
            source = dict(county=county, title=e["title"], entry=e["page"], page=e["apprentice_page"])
            found += [dict(source, rate=d) for d in e["apprentice_dollars"]]
            found += [dict(source, rate=round(w["rate"] * p / 100, 2))
                      for w in e["wages"] if w["from"] <= self._on for p in e["apprentice_percents"]]
        return [s for s in found if s["rate"] >= STATE_MINIMUM_WAGE]

    @cached_property
    def _learner(self) -> dict:
        """Apprentice wages by their amount in cents, also in the usual steps where a page prints none."""
        found = []
        percents = {p for _, e in self._entries for p in e["apprentice_percents"]}
        for county, e in self._entries:
            source = dict(county=county, title=e["title"], entry=e["page"], page=e["apprentice_page"])
            extras = sorted({0.0, *(b["rate"] for b in e["benefits"]), *e["add_ons"], *e["apprentice_dollars"]})
            scale = [(d, "a step of the State's apprentice scale for this trade") for d in e["apprentice_dollars"]]
            scale += [(round(w["rate"] * p / 100, 2), f"{p:g}% of the listed wage of ${w['rate']:.2f}, an apprentice's share")
                      for w in e["wages"] if w["from"] <= self._on for p in sorted({*percents, *COMMON_STEPS})]
            scale = [(rate, how) for rate, how in scale if rate >= STATE_MINIMUM_WAGE]
            found += [dict(source, label=how, rate=rate, cash=extras, outside=0.0) for rate, how in scale]
            found += [dict(source, label=f"{how}, with the ${a:.2f} added for every hour", rate=round(rate + a, 2), cash=extras, outside=a)
                      for rate, how in scale for a in e["add_ons"]]
        return {round(100 * w["rate"]): w for w in reversed(found)}

    def overtime_without_benefits(self, line: Line) -> dict | None:
        """The wage whose overtime this rate is, if the cash benefits were left out of it."""
        cents = round(100 * line.overtime_rate)
        for near in (cents, cents - 1, cents + 1):
            w = self._bare_overtime.get(near)
            if w and w["rate"] + CENT < line.straight_rate <= w["rate"] + self.most_cash + CENT:
                return w
        return None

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

    def just_above_a_step(self, st: float) -> dict | None:
        """The apprentice wage this rate is a few cents higher than."""
        step = max((s for s in self._steps if s["rate"] <= st <= s["rate"] * JUST_ABOVE),
                   key=lambda s: s["rate"], default=None)
        return step and dict(step, outside=0.0, label=f"just above ${step['rate']:.2f}, "
                             "a step of the State's apprentice scale for this trade")


def check(line: Line, law: Law, weeks: int = 1) -> Verdict:
    """The verdict on one line. `weeks` is how many weeks it may cover (build.py knows)."""
    if not law.in_force(line.week_ending):
        return Verdict("unknown", "this edition of the wage schedule does not cover that week")
    if not line.trade:
        return Verdict("unknown", "the filing names no trade")
    if not line.counties:
        return Verdict("unknown", "neither the form nor the State's record says in which county the job is")
    if not LOWEST_PLAUSIBLE_RATE <= line.straight_rate <= HIGHEST_PLAUSIBLE_RATE:
        return Verdict("unknown", "the hourly rate is missing or cannot be an hourly rate")
    if line.straight_hours + line.overtime_hours > MOST_HOURS_IN_A_WEEK:
        return Verdict("unknown", "the hours cannot be one person's week")
    if line.overtime_hours > 0 and line.overtime_rate <= 0:
        return Verdict("unknown", "overtime hours are filed without an overtime rate")
    place = law.place(line.trade, line.counties, line.week_ending, line.homes)
    if not place.wages:
        return Verdict("unknown", "the schedule loaded here has no wages for that trade")
    if not place.all_read:
        return Verdict("unknown", "a page of the schedule for that trade could not be read")

    if line.apprentice:
        wage, overtime, premium_base = place.learner_floor, 1.5 * place.learner_floor, place.learner_floor
        lowest = dict(place.lowest, rate=wage, label="the lowest apprentice's wage")
    else:
        wage, overtime, premium_base = place.lowest["rate"], place.lowest_overtime, place.premium_base
        lowest = place.lowest
    doubts = _doubts(line, wage, premium_base, weeks)
    if sum(d["owed"] for d in doubts) < TOO_LITTLE_TO_RAISE:
        match = None if line.apprentice else place.exactly(line)
        return Verdict("right", law=match) if match else Verdict("clear", law=lowest)
    found, low_rate, other = dict(doubts=doubts, lowest=lowest), doubts[0]["rule"] == "BASE", None

    slip = _slip(line, place, law.benefits(line.counties))
    if slip:
        return Verdict("ask", "slip", law=dict(lowest, label=slip), **found)
    total = add_up(line, wage, overtime, weeks)
    if not line.apprentice:
        learner = place.learner(line.straight_rate, line.overtime_rate if line.overtime_hours else 0)
        if learner and explains(line, learner, total, weeks):
            return Verdict("ask", "title", law=learner, **found)
        if low_rate:
            if round(100 * line.straight_rate) in place.printed:
                return Verdict("unknown", "the State prints this amount for the trade, and this program cannot tell what for")
            other = law.elsewhere(line)
            other = other if other and _lawful_at(line, other[1], weeks) else None
            if other and not is_round(line.straight_rate):
                return Verdict("ask", other[0], law=other[1], **found)
            learner = place.just_above_a_step(line.straight_rate)
            if learner and explains(line, learner, total, weeks):
                return Verdict("ask", "title", law=learner, **found)

    if total["missing"] < TOO_LITTLE_TO_RAISE:
        bare = None if line.apprentice else place.overtime_without_benefits(line)
        if doubts[0]["rule"] == "PREMIUM" and bare:
            return Verdict("ask", "benefits", law=bare, **found)
        return Verdict("ask", {"BASE": "rate", "PREMIUM": "overtime", "FORTY": "forty"}[doubts[0]["rule"]], law=lowest, **found)
    why = _innocent(line, wage, overtime, total, weeks)
    if why:
        return Verdict("ask", why, law=lowest, total=total, **found)
    if [d["rule"] for d in doubts] == ["FORTY"] and not line.apprentice and line.overtime_hours and place.exactly(line):
        return Verdict("ask", "forty", law=lowest, **found)  # both rates are right to the cent; the hours may be in the wrong box
    if not line.apprentice and low_rate and other:  # a round amount: likelier a coincidence, so it comes last
        return Verdict("ask", other[0], law=other[1], **found)
    if line.week_pay > total["paid"]:  # the form's own total is higher than its rates add up to: count that
        total.update(counted=line.week_pay, missing=at_least(total["least"] - line.week_pay))
    return Verdict("short", owed=total["missing"], law=lowest, total=total, **found)


def add_up(line: Line, wage: float, overtime: float, weeks: int = 1) -> dict:
    """What the line pays, and the least it may pay if these are the lowest lawful rates."""
    late = max(0.0, line.straight_hours - FULL_WEEK * weeks)
    ordinary = line.straight_hours - late
    late += line.overtime_hours
    paid = line.straight_hours * line.straight_rate + line.overtime_hours * line.overtime_rate
    least = ordinary * wage + late * overtime
    return dict(ordinary=ordinary, late=late, wage=wage, overtime=overtime, paid=paid, least=least, counted=paid,
                missing=at_least(least - paid))


def is_round(rate: float) -> bool:
    """$25.00 and $27.50 are amounts that unrelated firms pick by themselves. $26.79 is not."""
    return abs(rate * 2 - round(rate * 2)) < 0.001


def at_least(amount: float) -> float:
    """Round down to the cent. An amount called "at least" may never be a fraction too high."""
    return floor(amount * 100 + 1e-6) / 100


def explains(line: Line, learner: dict, total: dict, weeks: int) -> bool:
    """Would an apprentice's title explain most of what is missing? What would still be, goes in `still`."""
    still = add_up(line, learner["rate"], 1.5 * learner["rate"] - 0.5 * learner["outside"], weeks)["missing"]
    learner["still"] = still if still >= TOO_LITTLE_TO_RAISE else 0.0
    return still < max(TOO_LITTLE_TO_RAISE, total["missing"] / 2)


def _lawful_at(line: Line, law: dict, weeks: int) -> bool:
    """Would the line be lawful if this entry of the schedule were the right one?"""
    overtime = 1.5 * law["rate"] - 0.5 * law["outside"]
    return add_up(line, law["rate"], overtime, weeks)["missing"] < TOO_LITTLE_TO_RAISE


def _slip(line: Line, place: Place, benefits: set[int]) -> str | None:
    """Words for a typing mistake that the line's own numbers give away.

    Blind examiners found these. The commonest is the State's hourly benefit in the overtime box."""
    st, ot, late = line.straight_rate, line.overtime_rate, line.overtime_hours > 0
    if late and abs(ot - line.overtime_hours) < 0.005:
        return f"The overtime rate is filed as ${ot:.2f}, the same number as the overtime hours. It looks typed twice."
    if late and ot < 1.5 * st - CENT and round(100 * ot) in benefits and not is_round(ot):
        return f"The overtime rate of ${ot:.2f} is exactly an hourly benefit the State lists there. It looks typed in the wrong box."
    if st < place.lowest["rate"] - CENT and round(100 * st) in benefits and not is_round(st):
        return f"The rate of ${st:.2f} is exactly an hourly benefit the State lists there. It looks typed in the wrong box."
    if late and ot < 0.9 * st and not place.overtime_without_benefits(line):
        return f"The overtime rate of ${ot:.2f} is lower than the ordinary rate of ${st:.2f}. Nobody pays that way, so one of the two looks mistyped."
    if line.straight_hours and st < STATE_MINIMUM_WAGE:
        return f"The rate of ${st:.2f} is below the State's minimum wage for any work at all. It looks mistyped."
    if line.apprentice or not ot:
        return None
    for w in place.wages:
        due = 1.5 * w["rate"] - 0.5 * w["outside"]
        if late and abs(st - w["rate"]) < CENT and _one_digit_off(ot, due):
            return f"The overtime rate of ${ot:.2f} is one digit away from ${due:.2f}, which would be right for the listed wage of ${w['rate']:.2f}."
        if line.straight_hours and abs(ot - due) < 2 * CENT and _one_digit_off(st, w["rate"]):
            return f"The rate of ${st:.2f} is one digit away from the listed wage of ${w['rate']:.2f}, and the overtime rate fits that wage."
    if st < place.lowest["rate"] - CENT and ot >= place.lowest_overtime - 2 * CENT and ot > 1.65 * st:
        return f"The overtime rate of ${ot:.2f} on the same form would be lawful, and the ordinary rate of ${st:.2f} does not fit it. One of the two looks mistyped."
    return None


def _one_digit_off(a: float, b: float) -> bool:
    a, b = f"{a:.2f}", f"{b:.2f}"
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1 and abs(float(a) - float(b)) > 0.05


def _innocent(line: Line, wage: float, overtime: float, total: dict, weeks: int) -> str | None:
    """An innocent reading of a line whose sum is too small, if its own numbers support one."""
    # The State tells filers that this total is for this project only, so at its word the pay is enough.
    if line.week_pay >= total["least"] - 0.5:
        return "week"
    if (line.overtime_hours > 0 and line.straight_hours + line.overtime_hours <= FULL_WEEK * weeks + CENT
            and line.overtime_rate >= wage - CENT and (line.straight_rate >= wage - CENT or not line.straight_hours)):
        return "box"
    days_off = holidays(line.week_ending)
    if days_off and FULL_WEEK < line.straight_hours <= FULL_WEEK + 8 * days_off:
        paid_day_off = Line(line.trade, line.counties, line.week_ending, FULL_WEEK, line.overtime_hours,
                            line.straight_rate, line.overtime_rate)
        if add_up(paid_day_off, wage, overtime)["missing"] < TOO_LITTLE_TO_RAISE:
            return "holiday"
    return None


@lru_cache(maxsize=None)
def holidays(week_ending: date) -> int:
    """How many of the days off that construction agreements commonly name fall in this week."""
    def nth(month, weekday, n):  # the n-th such weekday of the month; -1 is the last
        first = date(day.year, month, 1)
        found = [first + timedelta(d) for d in range(31)
                 if (first + timedelta(d)).month == month and (first + timedelta(d)).weekday() == weekday]
        return found[n - 1] if n > 0 else found[n]
    count = 0
    for back in range(7):
        day = week_ending - timedelta(days=back)
        thanksgiving = nth(11, 3, 4)
        named = {date(day.year, 1, 1), nth(1, 0, 3), nth(2, 0, 3), nth(5, 0, -1), date(day.year, 6, 19), date(day.year, 7, 4),
                 nth(9, 0, 1), nth(10, 0, 2), nth(11, 0, 1) + timedelta(1), date(day.year, 11, 11),
                 thanksgiving, thanksgiving + timedelta(1), date(day.year, 12, 24), date(day.year, 12, 25), date(day.year, 12, 31)}
        count += day in named
    return count


def _doubts(line: Line, base: float, premium_base: float, weeks: int = 1) -> list[dict]:
    """The rules this line breaks on its face if the worker's lawful base wage is only `base`.

    BASE     the ordinary rate is below it. Benefits come on top and cannot stand in for wages.
    PREMIUM  every overtime code in the schedule is time and a half or more. Benefits paid in
             cash carry no premium, and a few trades exclude part of the wage. So the overtime
             rate should exceed the ordinary rate by at least half of the wage that counts.
    FORTY    more than eight hours a day or five days a week is overtime, so no week can hold
             more than 40 hours at the ordinary rate.
    """
    st, ot, out = line.straight_rate, line.overtime_rate, []
    start, half = max(st, base), 0.5 * premium_base
    if st < base - CENT and line.straight_hours > 0:
        out.append(dict(rule="BASE", hours=line.straight_hours, paid=st, least=base,
                        owed=at_least((base - st) * line.straight_hours)))
    if line.overtime_hours > 0 and ot < start + half - CENT:
        out.append(dict(rule="PREMIUM", hours=line.overtime_hours, paid=ot, least=start + half,
                        owed=at_least((start + half - ot) * line.overtime_hours)))
    if line.straight_hours > FULL_WEEK * weeks + CENT:
        extra = line.straight_hours - FULL_WEEK * weeks
        out.append(dict(rule="FORTY", hours=extra, paid=st, least=start + half, owed=at_least(extra * half)))
    return out
