"""Footing: check New York's public payrolls against the State's own wage schedule.

    python -m footing fetch             copy today's public record (about two minutes, 30 MB)
    python -m footing build             judge every line in it (under a minute)
    python -m footing jobs              read the State's page for projects not read before (two a second)
    python -m footing open              look up a contractor or a project in your browser
    python -m footing project 2025...   the same answer in the terminal
    python -m footing firm "Name"
    python -m footing prove             try to break it: a false law, planted cuts, honest mistakes
    python -m footing memory            what changed in the record between the last two copies
    python -m footing law schedule.pdf  read a new edition of the wage schedule
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILT = ROOT / "data" / "build"


def _need_build() -> dict:
    if not (BUILT / "stats.json").exists():
        sys.exit("Nothing has been judged yet. Run:  python -m footing fetch   and then:  python -m footing build")
    return json.loads((BUILT / "stats.json").read_text(encoding="utf-8"))


def _tell(body: dict, title: str) -> None:
    k = body["kinds"]
    print(f"{title}\n{body['lines']:,} payroll lines, weeks ending {body['first']} to {body['last']}\n")
    print(f"  {k['right']:>7,}  equal to the law, to the cent")
    print(f"  {k['clear']:>7,}  nothing below the law on their face")
    print(f"  {k['ask']:>7,}  to ask about: lawful if the form is wrong in the way it seems to be")
    print(f"  {k['short']:>7,}  below the law as filed: at least ${body['owed']:,.2f}")
    print(f"  {k['unknown']:>7,}  cannot be judged from the public record")
    for i in body["items"][:12]:
        amount = f"at least ${i['owed']:,.2f} short" if i["kind"] == "short" else f"ask about the {i['why']}"
        print(f"\n  {i['firm']}, week ending {i['week']}, {i['trade']}\n"
              f"    {i['st_hours']:g} h at ${i['st_rate']:.2f}, {i['ot_hours']:g} h overtime at ${i['ot_rate']:.2f}: {amount}"
              f"\n    State schedule page {i['law']['page']}: {i['law']['title']}, ${i['law']['rate']:.2f}")
    if len(body["items"]) > 12:
        print(f"\n  ... and {len(body['items']) - 12} more. See them all with:  python -m footing open")


def main(args: list[str]) -> None:
    command, rest = (args[0], args[1:]) if args else ("", [])
    sys.stdout.reconfigure(encoding="utf-8")
    if command == "fetch":
        from .record import fetch
        print(f"Saved in {fetch(ROOT / 'data' / 'raw')}")
    elif command == "build":
        from .build import build
        s = build(ROOT)
        print(f"Equal to the law to the cent: {s['kinds']['right']:,}. Below the law as filed: "
              f"{s['kinds']['short']:,} lines at {s['firms_short']:,} firms, at least ${s['owed']:,.0f}.")
    elif command == "jobs":
        from .jobs import fetch
        _need_build()
        fetch(set(json.loads((BUILT / "unread.json").read_text(encoding="utf-8"))), ROOT / "law")
        print("Now run:  python -m footing build")
    elif command == "open":
        from .serve import serve
        _need_build()
        if rest and not rest[0].isdigit():
            sys.exit("The number after 'open' is a port, for example:  python -m footing open 8790")
        serve(ROOT, port=int(rest[0]) if rest else 8787)
    elif command == "project" and rest:
        from .build import answer
        _need_build()
        body = answer(BUILT, "project", rest[0][:10])
        if not body:
            sys.exit(f"No payroll has been filed under project number {rest[0]} in the weeks checked.")
        _tell(body, f"Project {body['project']}  {body['name']}  ({len(body['firms'])} firms)")
    elif command == "firm" and rest:
        from .build import answer
        _need_build()
        wanted = " ".join(rest).lower()
        found = [n for n in json.loads((BUILT / "firms.json").read_text(encoding="utf-8")) if wanted in n[0].lower()]
        if not found:
            sys.exit(f"No firm with '{' '.join(rest)}' in its name has filed payroll in the weeks checked.")
        if len(found) > 1 and wanted not in (n[0].lower() for n in found):
            sys.exit("Several firms match:\n  " + "\n  ".join(n[0] for n in found[:20]))
        name = next((n for n in found if n[0].lower() == wanted), found[0])
        _tell(answer(BUILT, "firm", name[1]), name[0])
    elif command == "prove":
        from .prove import main as prove
        _need_build()
        prove(ROOT)
    elif command == "memory":
        from .memory import report
        report(ROOT / "data" / "raw", BUILT)
    elif command == "law" and rest:
        from .law import build as read_law
        law = read_law(Path(rest[0]), Path("law.new.json"))
        target = ROOT / "law" / f"ny-{law['in_force_from'][:7]}.json"
        Path("law.new.json").replace(target)
        print(f"Read {sum(len(e) for e in law['counties'].values()):,} trade entries into {target}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
