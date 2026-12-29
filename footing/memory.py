"""What changed in the State's record between two copies.

The State overwrites its record every day. A payroll line that is edited or withdrawn after a
question is asked leaves no trace there. It does here.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import record


def check_seal(folder: Path) -> bool:
    """True if every page of a day's copy still has the fingerprint it was sealed with."""
    seal = json.loads((folder / "seal.json").read_text(encoding="utf-8"))
    body = {k: v for k, v in seal.items() if k != "fingerprint"}
    if hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != seal["fingerprint"]:
        return False
    now = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.csv.gz"))}
    return now == seal["pages"]


def _filings(folder: Path) -> dict:
    """Each firm's payroll for one week on one project, as a bag of lines."""
    out: dict = defaultdict(Counter)
    for r in record.read(folder):
        out[(r["firm"], r["project"], r["week"])][
            (r["trade"], r["apprentice"], r["st_hours"], r["ot_hours"], r["st_rate"], r["ot_rate"], r["week_pay"])] += 1
    return out


def compare(before: Path, after: Path) -> dict:
    old, new = _filings(before), _filings(after)
    changed = []
    for key in sorted(old.keys() & new.keys()):
        if old[key] != new[key]:
            changed.append(dict(firm=key[0], project=key[1], week=key[2],
                                was=sorted(map(list, (old[key] - new[key]).elements()), key=str),
                                now=sorted(map(list, (new[key] - old[key]).elements()), key=str)))
    return dict(before=before.name, after=after.name, filings=len(new),
                added=len(new.keys() - old.keys()),
                withdrawn=[list(k) for k in sorted(old.keys() - new.keys())], changed=changed)


def report(root: Path, built: Path) -> None:
    days = [d for d in sorted(root.iterdir()) if (d / "seal.json").exists()] if root.exists() else []
    for d in days:
        print(f"{d.name}: {'unaltered since it was copied' if check_seal(d) else 'ALTERED since it was copied'}")
    if len(days) < 2:
        print("One copy so far. The State publishes a new record every day: run `fetch` again tomorrow.")
        return
    found = compare(days[-2], days[-1])
    (built / "changes.json").write_text(json.dumps(found), encoding="utf-8")
    print(f"Between {found['before']} and {found['after']}: {found['added']:,} weekly filings added, "
          f"{len(found['changed']):,} edited, {len(found['withdrawn']):,} withdrawn.")
    for c in found["changed"][:10]:
        print(f"  edited: {c['firm']}, project {c['project']}, week ending {c['week']}")
