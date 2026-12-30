"""Fetch and read the State's public record of certified payrolls.

New York publishes every payroll filed for public work, without workers' names, at
https://data.ny.gov/d/w2zp-sf2x (Labor Law 220-j). The State replaces the whole record every
day and keeps no public history: a line that is edited or withdrawn leaves no trace there.
So each day's copy is kept in its own folder, with a fingerprint that shows it is unaltered.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

DATASET = "w2zp-sf2x"
API = f"https://data.ny.gov/resource/{DATASET}"
FIELDS = (
    "account,project_name,prc_number,work_category,week_ending_date,st_total_hours,"
    "ot_total_hours,st_hourly_rate,ot_hourly_rate,wages,job_title,project_city,project_zipcode,"
    "department_of_jurisdiction"
)
PAID = "st_hourly_rate>0 and (st_total_hours>0 or ot_total_hours>0)"  # 4 in 10 lines are blank weeks
PAGE = 50_000


def _get(url: str, timeout: int = 100) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "footing", "Accept-Encoding": "gzip"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                body = reply.read()
                return gzip.decompress(body) if reply.headers.get("Content-Encoding") == "gzip" else body
        except OSError:
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    raise AssertionError("unreachable")


def fetch(root: Path, say=print) -> Path:
    """Copy today's record into its own folder. Safe to repeat: finished pages are kept."""
    published = _published()
    folder = root / published.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    count = int(json.loads(_get(f"{API}.json?" + urllib.parse.urlencode(
        {"$select": "count(*) as n", "$where": PAID})))[0]["n"])
    pages = -(-count // PAGE)
    say(f"The State published this record on {published:%d %B %Y}. {count:,} paid lines, {pages} pages.")

    def page(i: int) -> None:
        target = folder / f"{i:03d}.csv.gz"
        if target.exists():
            return
        query = {"$select": FIELDS, "$where": PAID, "$order": ":id", "$limit": PAGE, "$offset": i * PAGE}
        text = _get(f"{API}.csv?" + urllib.parse.urlencode(query))
        partial = target.with_suffix(".part")
        partial.write_bytes(gzip.compress(text, mtime=0))
        partial.replace(target)
        say(f"  page {i + 1} of {pages}")

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(page, range(pages)))
    if _published() != published:  # half of one day and half of the next would look like edits
        raise SystemExit("The State published a new record while this one was being copied. Run fetch again.")
    _new_law(root.parent.parent / "law", say)
    seal(folder, published.isoformat(), count)
    return folder


def _new_law(folder: Path, say) -> None:
    """The State reissues its wage schedule, sometimes monthly. Say so when it is not the one on file."""
    newest = json.loads(sorted(folder.glob("ny-20*.json"))[-1].read_text(encoding="utf-8"))
    request = urllib.request.Request(newest["source"], method="HEAD", headers={"User-Agent": "footing"})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            size = int(reply.headers.get("Content-Length") or 0)
    except (OSError, ValueError):
        size = 0
    if size != newest["source_bytes"]:
        say("The State's wage schedule may have changed since the one on file" + (f" ({size:,} bytes, not {newest['source_bytes']:,})" if size else "") +
            f".\nSave {newest['source']} as schedule.pdf and run:  python -m footing law schedule.pdf")


def _published() -> datetime:
    about = json.loads(_get(f"https://data.ny.gov/api/views/{DATASET}.json"))
    return datetime.fromtimestamp(about["rowsUpdatedAt"], timezone.utc)


def seal(folder: Path, published: str, count: int) -> dict:
    """Write the fingerprint of a day's copy, chained to the day before it."""
    pages = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.csv.gz"))}
    before = [d for d in sorted(folder.parent.iterdir()) if d.name < folder.name and (d / "seal.json").exists()]
    previous = json.loads((before[-1] / "seal.json").read_text())["fingerprint"] if before else None
    body = {"published": published, "lines": count, "pages": pages, "previous": previous}
    body["fingerprint"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    (folder / "seal.json").write_text(json.dumps(body, indent=1), encoding="utf-8")
    return body


def latest(root: Path) -> Path | None:
    days = [d for d in sorted(root.iterdir()) if (d / "seal.json").exists()] if root.exists() else []
    return days[-1] if days else None


def _number(text: str) -> float:
    try:
        return round(float(text), 4)
    except ValueError:
        return 0.0


def read(folder: Path):
    """Yield every line of a day's copy as a plain dictionary."""
    for path in sorted(folder.glob("*.csv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                yield dict(
                    firm=" ".join(r["account"].split()),
                    project=r["prc_number"].strip(),
                    project_name=" ".join((r.get("project_name") or "").split()),
                    trade=r["work_category"] or None,
                    week=r["week_ending_date"][:10],
                    st_hours=_number(r["st_total_hours"]),
                    ot_hours=_number(r["ot_total_hours"]),
                    st_rate=_number(r["st_hourly_rate"]),
                    ot_rate=_number(r["ot_hourly_rate"]),
                    week_pay=_number(r["wages"]),
                    apprentice=r["job_title"] == "Apprentice",
                    zip=(r["project_zipcode"] or "")[:5],
                    agency=" ".join((r["department_of_jurisdiction"] or "").split()),
                )


def project_key(prc: str) -> str:
    """'2025008043-12' and '2025008043' are the same project; contracts on it carry a suffix.

    A real number is the year and six digits. Some filers type 0000000000 or 1234567891, and
    putting those together would show strangers as if they worked on one job.
    """
    found = re.match(r"20[0-3]\d{7}(?!\d)", prc)
    return found.group(0) if found else ""


def line_url(line: dict) -> str:
    """This line on the State's own site, as a table anyone can read."""
    def quoted(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"
    query = ("SELECT work_category,job_title,st_total_hours,st_hourly_rate,ot_total_hours,ot_hourly_rate,wages,"
             "week_ending_date,account,prc_number "
             f"WHERE account={quoted(line['firm'])} AND prc_number={quoted(line['project'])} "
             f"AND week_ending_date='{line['week']}T00:00:00'::floating_timestamp AND st_hourly_rate={line['st_rate']:g} "
             f"AND st_total_hours={line['st_hours']:g} AND ot_total_hours={line['ot_hours']:g}")
    return f"https://data.ny.gov/d/{DATASET}/explore/query/{urllib.parse.quote(query, safe='')}/page/filter"


def week_of(line: dict) -> date:
    return date.fromisoformat(line["week"])
