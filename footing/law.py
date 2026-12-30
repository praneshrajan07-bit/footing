"""Turn New York's published wage schedule into a table a program can check against.

The State publishes the law as one PDF of about 2,640 pages: for each county, for each
trade, the lowest lawful hourly wage, the benefits owed on top, and the overtime codes.

Every reading mistake here must fall on the side of the contractor. Two rules make that so:

* A wage floor is the LOWEST wage found for the trade in the county. If this reader picks up
  a wage that does not belong, the floor can only drop, and a real shortfall is missed.
  It cannot make a lawful payment look unlawful.
* Text that cannot be read as a wage is left out, and a trade with no readable wage has no
  floor, so payments in it are "can't tell".
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCE_URL = "https://apps.labor.ny.gov/wpp/viewPrevailingWageSchedule.do?typeid=1"

# No construction wage in the schedule is below the State minimum wage. Smaller amounts in a
# wage block are premiums and future increases ("Additional $ 2.90"), not wages.
LOWEST_POSSIBLE_WAGE = 16.00
HIGHEST_PLAUSIBLE_WAGE = 200.00

_MONEY = re.compile(r"(?<![\d.])\$?\s*(\d{1,3}\.\d{2,3})(?!\d)(\s*[*%])?")
_PERCENT = re.compile(r"(?<![\d.])(\d{2}(?:\.\d+)?)\s*%")
_DATE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_FURNITURE = re.compile(
    r"^\s*(Prevailing Wage Rates for \d\d/|Last Published on|Page \d+\s*$|Published by the New York)"
)
_COUNTY = re.compile(r"^\s*(\S.*?) County General Construction\s*$")
# "DISTRICT 1" and the date of the last change sometimes slip to another line of the page.
_JOB = re.compile(r"^\s*JOB DESCRIPTION\s+(\S.*?)(?:\s+DISTRICT\s+(\d+))?(?:\s+\d\d/\d\d/\d{4})*\s*$")
# Some classes are listed as a share of another: "Helper  70% of Mechanic Wage Rate".
_SHARE = re.compile(r"(?<![\d.])(\d{2}(?:\.\d+)?)\s*%\s*of\b", re.I)
_OT_CODES = re.compile(r"See\s*\(([^)]*)\)\s*on\s*OVERTIME PAGE", re.I)

_DEDUCT = re.compile(r"deduct|subtract", re.I)
# "$ 34.30 plus 1.30*": paid for every hour on top of the wage, and never multiplied for overtime.
_ADD_ON = re.compile(r"(?:\bplus|\+)\s*\$?\s*(\d{1,2}\.\d{2})(?![\d%])", re.I)


# "This Category & Classifications are now located within Operating Engineers ... & Laborers ..."
_MOVED = re.compile(r"now located within(.{0,200})", re.I | re.S)


class _Printed(str):
    """A line of text that remembers its page, so that every wage can be shown where it stands."""

    page = 0

    @classmethod
    def on(cls, page: int, text: str) -> "_Printed":
        line = cls(text)
        line.page = page
        return line


_CORNER = re.compile(r"^Last Published on .*\s{2,}(\S+(?: \S+)*) County\s*$", re.M)


def _outside_premium(body: list[str]) -> float:
    """The largest amount the entry says to deduct from the wage before working out overtime."""
    amounts = [0.0]
    for i, line in enumerate(body):
        if _DEDUCT.search(line):
            for near in body[i: i + 4]:
                amounts += [float(m.group(1)) for m in _MONEY.finditer(near) if float(m.group(1)) <= 15]
    return max(amounts)


# Headings that end the part of an entry in which journeyworker wages are listed.
_AFTER_WAGES = ("SUPPLEMENTAL BENEFITS", "OVERTIME PAY", "HOLIDAY", "REGISTERED APPRENTICES")


def iso(mdy: re.Match) -> str:
    month, day, year = mdy.groups()
    return f"{year}-{month}-{day}"


def _amounts(lines: list[str], default_date: str, lowest: float) -> list[dict]:
    """Every dollar amount in a block, with its label and the date its column takes effect."""
    columns: list[tuple[int, str]] = []
    label_above = ""
    out = []
    for line in lines:
        dates = list(_DATE.finditer(line))
        money = [m for m in _MONEY.finditer(line)]
        if dates and not money:
            columns = [((d.start() + d.end()) // 2, iso(d)) for d in dates]
            continue
        if not money:
            if line.strip():
                label_above = line.strip()
            continue
        label = line[: money[0].start()].strip(" $:") or label_above
        for m in money:
            value = float(m.group(1))
            if m.group(2) and "%" in m.group(2):
                continue
            if not lowest <= value <= HIGHEST_PLAUSIBLE_WAGE:
                continue
            before = line[max(0, m.start() - 14): m.start()].lower()
            if re.search(r"(plus|add|\+|additional)\s*\$?\s*$", before):
                continue
            middle = (m.start() + m.end()) // 2
            date = min(columns, key=lambda c: abs(c[0] - middle))[1] if columns else default_date
            out.append({"rate": value, "from": date, "label": re.sub(r"\s+", " ", label)[:90], "page": line.page})
    return out


_SCALE_LABEL = re.compile(
    r"^\(?\d(st|nd|rd|th)\b(?!\s*(shift|class))|\bterms?\b|\d+\s*-\s*\d+\s*hrs|apprentice", re.I
)


def _entry(title: str, district: str, page: int, body: list[str], default_date: str) -> dict:
    title = re.sub(r"\s+", " ", _DATE.sub("", title)).strip()
    section, top, wages, benefits, apprentices = "head", [], [], [], []
    for line in body:
        head = line.strip()
        upper = head.upper()
        if section == "apprentices":
            pass  # the last part of an entry; its own "WAGES per hour" heading is not a new part
        elif re.match(r"WAGES\b", head):
            section = "wages"
        elif upper.startswith("SUPPLEMENTAL BENEFITS") and section in ("head", "wages"):
            section = "benefits"
        elif any(upper.startswith(h) for h in _AFTER_WAGES[1:]):
            section = "rest" if section != "head" else section
            if upper.startswith("REGISTERED APPRENTICES"):
                section = "apprentices"
        if section == "head":
            top.append(line)
        elif section == "wages":
            wages.append(line)
        elif section == "benefits":
            benefits.append(line)
        elif section == "apprentices":
            apprentices.append(line)
    text = "\n".join(body)
    learning = "\n".join(apprentices)
    codes = _OT_CODES.search(text)
    listed = _amounts(wages, default_date, LOWEST_POSSIBLE_WAGE)
    # On some pages a wage has slipped above the heading. One too many can only lower the least.
    listed += _amounts(top, default_date, LOWEST_POSSIBLE_WAGE)
    scale = [w for w in listed if _SCALE_LABEL.search(w["label"])]
    listed = [w for w in listed if w not in scale]
    if listed:
        lowest = min(listed, key=lambda w: w["rate"])
        for line in wages:
            for share in _SHARE.findall(line):
                rate = round(lowest["rate"] * float(share) / 100, 2)
                # "an additional 15% of the base wage" is a shift premium, not a class of worker
                if float(share) >= 40 and rate >= LOWEST_POSSIBLE_WAGE:
                    listed.append({"rate": rate, "from": lowest["from"], "page": line.page,
                                   "label": re.sub(r"\s+", " ", line).strip()[:90]})
    # A class listed only under a future date has most likely lost its column. Count it now.
    for label in {w["label"] for w in listed}:
        same = [w for w in listed if w["label"] == label]
        if min(w["from"] for w in same) > default_date:
            min(same, key=lambda w: w["from"])["from"] = default_date
    steps = _amounts(apprentices, default_date, 5.0) + scale
    moved = _MOVED.search(text) if not listed else None
    return {
        "title": title,
        "district": int(district) if district else None,
        "page": page,
        "part_of_county": "PARTIAL COUNTIES" in text,
        "wages": listed,
        # An entry that only points to other trades. Their wages count for it.
        "refers_to": [trade for trade in ("Laborer", "Operating Engineer") if moved and trade in moved.group(1)],
        "benefits": _amounts(benefits, default_date, 0.01),
        "apprentice_dollars": sorted({a["rate"] for a in steps}),
        "apprentice_page": steps[0]["page"] if steps else apprentices[0].page if apprentices else page,
        "apprentice_percents": sorted({float(p) for p in _PERCENT.findall(learning)
                                       if 25 <= float(p) <= 99}),
        # Every amount on the page, understood or not. None of them is ever used against a firm.
        "printed": sorted({float(m.group(1)) for line in body for m in _MONEY.finditer(line)
                           if 10 <= float(m.group(1)) <= HIGHEST_PLAUSIBLE_WAGE}),
        "outside_premium": _outside_premium(body),
        "add_ons": sorted({float(a) for a in _ADD_ON.findall("\n".join(top + wages + apprentices)) if float(a) < 15}),
        "overtime_codes": re.findall(r"[A-Z]{1,2}\d?", codes.group(1)) if codes else [],
    }


def read_schedule(text: str) -> dict:
    """Parse the text of the whole schedule (from `pdftotext -layout`)."""
    span = re.search(r"Prevailing Wage Rates for (\d\d/\d\d/\d{4}) - (\d\d/\d\d/\d{4})", text)
    published = re.search(r"Last Published on (\w+ \d\d \d{4})", text)
    if not span or not published:
        raise ValueError("This is not a New York prevailing wage schedule.")
    starts, ends = (iso(_DATE.search(s)) for s in span.groups())

    counties: dict[str, list[dict]] = {}
    county, job, body = None, None, []

    def close():
        if county and job:
            counties[county].append(_entry(job[0], job[1], job[2], body, starts))

    for page_number, page in enumerate(text.split("\f"), start=1):
        # The residential pages at the end have no county headings, only the name in the corner.
        corner = _CORNER.search(page)
        if corner and corner.group(1) in counties and corner.group(1) != county:
            close()
            county, job, body = corner.group(1), None, []
        for line in page.split("\n"):
            if _FURNITURE.match(line):
                continue
            found = _COUNTY.match(line)
            if found:
                close()
                county, job, body = found.group(1).strip(), None, []
                counties.setdefault(county, [])
                continue
            found = _JOB.match(line)
            if found:
                close()
                job, body = (found.group(1), found.group(2), page_number), []
                continue
            if re.match(r"^\s*Overtime Codes\s*$", line):  # the notes after the last county
                close()
                job, body = None, []
            if job:
                body.append(_Printed.on(page_number, line))
    close()
    return {
        "state": "NY",
        "article": 8,
        "in_force_from": starts,
        "in_force_to": ends,
        "published": published.group(1),
        "source": SOURCE_URL,
        "counties": counties,
    }


def build(pdf: Path, out: Path) -> dict:
    text = subprocess.run(
        ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=True
    ).stdout.decode("utf-8", "replace")
    law = read_schedule(text)
    law["source_sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
    law["source_pages"] = text.count("\f")
    law["source_bytes"] = pdf.stat().st_size
    out.write_text(json.dumps(law, separators=(",", ":")), encoding="utf-8")
    return law


if __name__ == "__main__":
    law = build(Path(sys.argv[1]), Path(sys.argv[2]))
    entries = [e for es in law["counties"].values() for e in es]
    print(
        f"{len(law['counties'])} counties, {len(entries)} trade entries, "
        f"{sum(len(e['wages']) for e in entries)} wages, "
        f"{sum(1 for e in entries if not e['wages'])} entries without a readable wage"
    )
