"""Read the State's own record of a project: which wage law it falls under, and in which counties.

The payroll form gives a ZIP code, which may be the contractor's office. And it does not say that
a mowing or cleaning contract falls under Article 9, which has wages of its own, instead of
Article 8 for construction. A reviewer found lawful firms accused for both reasons. So nothing is
said about a line until the State's own page for its project has been read:

    https://apps.labor.ny.gov/wpp/doFindProject.do?method=doIt&prcNumber=2025013367

Only projects with something to say about them are read, a few at a time, and each only once.
The result is kept in law/ny-projects.json, which is part of the repository.
"""
from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .record import _get

PAGE = "https://apps.labor.ny.gov/wpp/doFindProject.do?method=doIt&prcNumber="
AT_ONCE, PAUSE = 4, 0.4  # about two pages a second: this is a small public server


def read_page(text: str) -> dict | None:
    """What the State's project page says, or None if there is no such project."""
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", "", text, flags=re.S)
    lines = [re.sub(r"\s+", " ", x).strip() for x in html.unescape(re.sub(r"<[^>]+>", "\n", text)).split("\n")]
    text = "\n".join(x for x in lines if x)
    article = re.search(r"Accepted Article (\d+)", text)
    if not article:
        return None

    def between(start: str, end: str) -> str:
        found = re.search(rf"{start}\n(.*?)\n{end}", text, re.S)
        return found.group(1).replace("\n", " ").strip() if found else ""

    work = between(r"Checked Occupation\(s\)", "Applicable Counties")
    return {
        "article": int(article.group(1)),
        "counties": [c.strip() for c in between("Applicable Counties", "Department of Labor").split(",") if c.strip()],
        "homes": "Residential" in work,  # the wages for small dwellings apply too
    }


def load(folder: Path) -> dict:
    path = folder / "ny-projects.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fetch(wanted: set[str], folder: Path, say=print) -> dict:
    """Read the State's page for each project not read before. Safe to stop and start again."""
    known = load(folder)
    missing = sorted(wanted - set(known))
    say(f"{len(missing):,} projects to read at the State, {len(wanted) - len(missing):,} read before.")

    def one(prc: str):
        page = _get(PAGE + prc).decode("utf-8", "replace")
        time.sleep(PAUSE)
        return prc, read_page(page) or {"article": 0, "counties": [], "homes": False}

    def save():
        text = ",\n".join(f"{json.dumps(k)}:{json.dumps(known[k], separators=(',', ':'))}" for k in sorted(known))
        (folder / "ny-projects.json").write_text("{\n" + text + "\n}\n", encoding="utf-8", newline="\n")

    with ThreadPoolExecutor(AT_ONCE) as pool:
        for n, (prc, found) in enumerate(pool.map(one, missing), start=1):
            known[prc] = found
            if n % 200 == 0:
                save()
                say(f"  {n:,} of {len(missing):,}")
    save()
    return known
