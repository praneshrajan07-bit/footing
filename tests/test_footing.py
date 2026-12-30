"""Run with:  python -m unittest          (about ten seconds, no installs, no network)"""
import gzip
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from footing import jobs, memory, record, serve
from footing.build import answer, judge, load_law, shard, slug, write
from footing.check import Law, Line, at_least, check
from footing.law import read_schedule

ROOT = Path(__file__).resolve().parent.parent
LAW, COUNTIES = load_law(ROOT / "law")


def line(trade="Laborer - Building", county="Rockland", st=0.0, ot=0.0, rate=0.0, ot_rate=None, week="2026-09-19", **more):
    where = tuple(county.split("+")) if county else ()
    return Line(trade, where, date.fromisoformat(week), st, ot, rate, 1.5 * rate if ot_rate is None else ot_rate, **more)


class TheLaw(unittest.TestCase):
    def test_reads_the_states_pages(self):
        """Six pages of the State's own schedule, against the figures a person sees on them."""
        text = (ROOT / "tests" / "westchester-pages.txt").read_text(encoding="utf-8")
        self.pages = text.split("\f")
        law = read_schedule(text)
        self.assertEqual((law["in_force_from"], law["in_force_to"], law["published"]), ("2026-07-01", "2027-06-30", "Dec 01 2026"))
        entries = {(e["title"], e["page"]): e for e in law["counties"]["Westchester"]}
        service, sheetmetal = entries["Plumber - HVAC / Service", 3], entries["Sheetmetal Worker", 5]
        self.assertEqual([w["rate"] for w in service["wages"]], [45.43])
        self.assertEqual([w["rate"] for w in sheetmetal["wages"]], [53.48])
        for step in (20.56, 24.42, 30.35, 37.33, 40.63):
            self.assertIn(step, service["apprentice_dollars"])
        plumber = entries["Plumber", 2]  # it begins on one page; a wage is cited where it is printed
        self.assertTrue(all(f"{w['rate']:.2f}" in self.pages[w["page"] - 1] for e in entries.values() for w in e["wages"]), plumber)

    def test_every_county_is_there(self):
        self.assertEqual(len(LAW.data["counties"]), 62)
        self.assertEqual({c for cs in COUNTIES.values() for c in cs} - set(LAW.data["counties"]), set())
        for county, entries in LAW.data["counties"].items():  # the residential pages have no county headings
            self.assertTrue(any("Residential" in e["title"] for e in entries), county)

    def test_an_entry_that_points_elsewhere_silences_nothing(self):
        """Nassau, page 1139, lists no wage of its own and points to operators and laborers. It once
        left every operating engineer on Long Island unjudged."""
        place = LAW.place("Operating Engineer - Building", ("Nassau",), date(2026, 9, 19))
        self.assertTrue(place.all_read)
        self.assertTrue(any(w["title"].startswith("Laborer") for w in place.wages))

    def test_what_is_left_out_before_overtime(self):
        """Dutchess, page 504: "Subtract $4.50 to calculate overtime premium". Reading only "deduct" accused a lawful firm."""
        self.assertTrue(any(e["outside_premium"] == 4.5 for e in LAW.data["counties"]["Dutchess"] if e["title"].startswith("Laborer")))

    def test_least_wage_is_never_above_the_one_read_by_hand(self):
        """People who had not seen this program read the State's pages for these real cases. A least
        wage above theirs could accuse the innocent; one below can only miss something."""
        cases = json.loads((ROOT / "tests" / "read-by-hand.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 30)
        listed = 0
        for c in cases:
            place = LAW.place(c["trade"], tuple(c["counties"]), date.fromisoformat(c["week"]))
            with self.subTest(**c):
                self.assertLessEqual(place.lowest["rate"], c["lowest"] + 0.001)
            listed += any(abs(w["rate"] - c["lowest"]) < 0.001 for w in place.wages)
        self.assertGreaterEqual(listed / len(cases), 0.9)  # and nearly always the program read the same wage


class OneLine(unittest.TestCase):
    """Rockland, page 1695: the lowest building laborer's wage is $48.19."""

    def verdict(self, **k):
        v = check(line(**k), LAW)
        return v.kind if v.kind in ("right", "clear", "short", "unknown") else f"ask {v.why}"

    def test_lawful_lines(self):
        self.assertEqual(self.verdict(st=40, rate=48.19), "right")
        self.assertEqual(self.verdict(st=40, ot=5, rate=48.19), "right")
        self.assertEqual(self.verdict(st=40, ot=5, rate=60.00), "clear")

    def test_a_wage_printed_only_for_overtime_is_not_called_right(self):
        """Nassau, page 1125: laborers are owed $45.35. The page also prints a "Base Wage" of $42.55,
        for working out overtime. An examiner caught this program calling $42.55 equal to the law."""
        self.assertEqual(self.verdict(county="Nassau", st=21, rate=45.35), "right")
        self.assertEqual(self.verdict(county="Nassau", st=21, rate=42.55), "clear")

    def test_short_lines_and_their_sums(self):
        v = check(line(st=2, ot=10, rate=45.32, ot_rate=67.98), LAW)
        self.assertEqual(v.kind, "short")
        self.assertEqual(v.owed, 48.79)  # 2 x 48.19 + 10 x 72.285 - (2 x 45.32 + 10 x 67.98), rounded down
        self.assertEqual(v.law["page"], 1696)  # where the wage is printed; the entry begins on 1695
        v = check(line(st=48, rate=43.21), LAW)  # the hours above 40 may be a second week: only the rate counts
        self.assertEqual((v.kind, v.owed), ("short", 239.04))

    def test_enough_in_total_is_a_question_not_a_finding(self):
        self.assertEqual(self.verdict(st=48, rate=90.00), "ask forty")
        self.assertEqual(self.verdict(st=40, ot=8, rate=80.00, ot_rate=80.00), "ask overtime")
        self.assertEqual(self.verdict(st=40, ot=8, rate=round(48.19 + 38.35, 2), ot_rate=72.29), "ask benefits")

    def test_innocent_readings(self):
        self.assertEqual(self.verdict(st=40, rate=40.05), "ask title")  # a printed apprentice wage, page 1697
        self.assertEqual(self.verdict(st=40, rate=30.65), "ask title")  # and a little more than another
        self.assertEqual(self.verdict(county="Onondaga", st=40, rate=35.33), "ask county")  # Erie's wage, page 548
        self.assertEqual(self.verdict(county="Onondaga", st=40, rate=24.40), "ask residential")
        self.assertEqual(self.verdict(trade="Operating Engineer - Excavation", county="Lewis", st=20, rate=36.38), "ask trade")
        # an apprentice's step in another trade there: a "roofer" at the first-year sheet metal wage (page 1067)
        self.assertEqual(self.verdict(trade="Roofer - Building", county="Monroe", st=40, ot=8, rate=20.74), "ask title")
        # New York City's laborers: $46.05, and $3.50 of it is left out before overtime is worked out (page 1175)
        self.assertEqual(self.verdict(county="Orange", st=24, ot=8, rate=46.05, ot_rate=67.33), "ask county")
        # Saratoga's painters: 90% of $34.30, and $1.30 added for every hour (page 1750)
        self.assertEqual(self.verdict(trade="Painter - Brush/Roller/Spray", county="Saratoga", st=38, rate=32.17), "ask title")
        self.assertEqual(self.verdict(trade="Laborer - Line Striping", county="Suffolk", st=16, ot=16, rate=37.27, ot_rate=16.0), "ask slip")
        # the State's hourly benefit in the overtime box, and a digit mistyped (both found by blind examiners)
        self.assertEqual(self.verdict(trade="Operating Engineer - Heavy & Highway", county="Erie", st=40, ot=11.5, rate=52.89, ot_rate=37.36), "ask slip")
        self.assertEqual(self.verdict(trade="Carpenter - Building", county="St. Lawrence", st=16, rate=31.17, ot_rate=55.76), "ask slip")
        self.assertEqual(self.verdict(trade="Laborer - Building", county="Dutchess", st=2, rate=30.0, ot_rate=90.41), "ask slip")
        self.assertEqual(self.verdict(trade="Laborer - Building", county="Albany+Schenectady", ot=4, rate=90.33, ot_rate=11.79), "ask slip")
        self.assertEqual(self.verdict(trade="Ironworker - Ornamental", county="Queens", st=54, ot=4, rate=48.65, ot_rate=72.98), "ask forty")
        self.assertEqual(self.verdict(trade="Laborer - Heavy & Highway", county="Ulster", st=2, rate=37.0, week_pay=175.34), "ask week")
        self.assertEqual(self.verdict(st=40, rate=43.21, week_pay=2100.0), "ask week")
        self.assertEqual(self.verdict(st=7, rate=43.21, week_pay=2100.0), "ask week")  # the State asks for this project's pay only
        self.assertEqual(self.verdict(st=40, rate=11.57), "ask slip")  # below the minimum wage for any work
        self.assertEqual(self.verdict(st=8, ot=16, rate=49.0, ot_rate=49.0), "ask box")
        self.assertEqual(self.verdict(st=80, rate=48.19), "ask forty")

    def test_an_apprentice_is_judged_by_the_apprentice_scale(self):
        self.assertEqual(self.verdict(st=40, rate=31.45, apprentice=True), "clear")
        self.assertEqual(self.verdict(st=40, rate=14.00, apprentice=True), "ask slip")
        v = check(line(st=40, rate=43.21, week_pay=1800.0), LAW)  # the form's own total is higher: count that
        self.assertEqual((v.kind, v.owed), ("short", 127.6))
        v = check(line(st=40, ot=8, rate=40.05, ot_rate=55.0), LAW)  # an apprentice's rate, and too little on overtime
        self.assertEqual((v.kind, v.why, v.law["still"]), ("ask", "title", 40.6))

    def test_what_it_cannot_judge(self):
        for why, k in {
            "before this edition": dict(week="2026-07-02"), "no county": dict(county=""), "no trade": dict(trade=None),
            "no such wages there": dict(trade="Boiler Maker - Residential"), "a slip": dict(rate=4.5), "a slip above": dict(rate=4819.0),
            "too many hours": dict(st=120), "overtime without a rate": dict(ot=4, ot_rate=0.0),
        }.items():
            with self.subTest(why):
                self.assertEqual(self.verdict(**{**dict(st=40, rate=20.0), **k}), "unknown")

    def test_small_dwellings_have_wages_of_their_own(self):
        self.assertEqual(self.verdict(trade="Laborer - Residential", county="Onondaga", st=40, rate=24.40), "right")

    def test_a_pennys_difference_is_no_claim(self):
        self.assertEqual(self.verdict(st=40, rate=48.18), "right")
        self.assertEqual(at_least(35.8775), 35.87)
        self.assertEqual(at_least(12.00), 12.00)


class TheWholeRecord(unittest.TestCase):
    """Protections that need more than one line. Small records of made-up firms."""

    def rows(self, *specs):
        out = []
        for firm, project, week, rate, more in specs:
            r = dict(firm=firm, project=project, project_name="", agency="", trade="Laborer - Building", week=week, st_hours=40.0,
                     ot_hours=0.0, st_rate=rate, ot_rate=round(1.5 * rate, 2), week_pay=0.0, apprentice=False, zip="10901")
            out.append({**r, **more})
        return out

    def kinds(self, *specs):
        judged, _, self.known = judge(self.rows(*specs), LAW, COUNTIES, self.JOBS)
        return [f"{v.kind} {v.why}".strip() for _, v, _ in judged]

    BUILDING = dict(article=8, counties=["Rockland"], homes=False)
    JOBS = {"2026000001": BUILDING, "2026000002": BUILDING, "2026000009": dict(article=9, counties=["Rockland"], homes=False),
            "2026000007": dict(article=8, counties=["Rockland", "Chautauqua"], homes=False), "2026000006": dict(article=0, counties=[], homes=False)}

    def test_nothing_is_said_before_the_state_has_been_asked(self):
        """A reviewer found lawful firms accused under the wrong law and in the wrong county."""
        def low(project):
            return ("Low", project, "2026-09-19", 43.21, {})
        self.assertEqual(self.kinds(low("2026000001"), *self.HONEST)[0], "short")
        self.assertIn("another wage law", self.kinds(low("2026000009"), *self.HONEST)[0])
        self.assertEqual(self.kinds(low("2026000007"), *self.HONEST)[0], "clear")  # lawful in the other county
        self.assertIn("no project under the number", self.kinds(low("2026000006"), *self.HONEST)[0])
        self.assertIn("no project under the number", self.kinds(low("0000000000"), *self.HONEST)[0])
        self.assertIn("has not been read", self.kinds(low("2026000005"), *self.HONEST)[0])
        self.assertEqual(self.known.unread, {"2026000005"})

    HONEST = [(f"Honest {n}", "2026000001", "2026-09-19", 48.19, {}) for n in range(9)]

    def test_a_page_needs_another_firms_payroll_to_confirm_it(self):
        low = ("Low", "2026000001", "2026-09-19", 43.21, {})
        self.assertEqual(self.kinds(low, *self.HONEST)[0], "short")
        self.assertTrue(self.kinds(low)[0].startswith("unknown no other firm"))
        self.assertTrue(self.kinds(low, ("Low", "2026000002", "2026-09-19", 48.19, {}))[0].startswith("unknown no other firm"))

    def test_three_firms_at_one_rate_cast_doubt_on_the_program(self):
        low = [(f"Low {n}", "2026000001", "2026-09-19", 43.21, {}) for n in range(3)]
        self.assertTrue(all(k.startswith("unknown several firms") for k in self.kinds(*low, *self.HONEST)[:3]))

    def test_a_third_of_the_firms_cast_doubt_on_the_program(self):
        low = [(f"Low {n}", "2026000001", "2026-09-19", r, {}) for n, r in enumerate((40.27, 40.38, 40.47, 40.53, 40.72))]
        self.assertTrue(all(k.startswith("unknown a third") for k in self.kinds(*low, *self.HONEST)[:5]))

    def test_apprentices_known_from_other_lines(self):
        low = ("Low", "2026000001", "2026-09-19", 36.33, {})
        as_filed_before = ("Low", "2026000001", "2026-05-02", 36.33, dict(apprentice=True))
        self.assertEqual(self.kinds(low, *self.HONEST)[0], "short")
        self.assertEqual(self.kinds(low, as_filed_before, *self.HONEST)[0], "ask title")
        own_scale = ("Low", "2026000001", "2026-05-02", 51.90, {})  # 70% of it is 36.33
        self.assertEqual(self.kinds(low, own_scale, *self.HONEST)[0], "ask title")

    def test_a_corrected_form_is_not_held_against_the_firm(self):
        low = ("Low", "2026000001-1", "2026-09-19", 43.21, dict(week_pay=1500.0))
        self.assertEqual(self.kinds(low, *self.HONEST)[0], "short")
        self.assertEqual(self.kinds(low, ("Low", "2026000001-2", "2026-09-19", 48.19, dict(week_pay=1500.0)), *self.HONEST)[0], "ask corrected")
        self.assertEqual(self.kinds(low, ("Low", "2026000001", "2026-09-19", 48.19, dict(week_pay=1500.0, st_hours=24.0)), *self.HONEST)[0], "ask corrected")

    def test_round_rates_cast_doubt_too_where_the_same_wage_is_listed(self):
        low = [(f"Low {n}", "2026000001", "2026-09-19", 47.5, {}) for n in range(3)]
        self.assertTrue(all(k.startswith("unknown several firms") for k in self.kinds(*low, *self.HONEST)[:3]))

    def test_a_payroll_filed_twice_is_counted_once(self):
        low = ("Low", "2026000001", "2026-09-19", 43.21, dict(week_pay=1200.5))
        again = ("Low", "2026000001-4", "2026-09-19", 43.21, dict(week_pay=1200.5, st_hours=39.5))  # another contract number
        judged, early, _ = judge(self.rows(low, again, *self.HONEST), LAW, COUNTIES, self.JOBS)
        with tempfile.TemporaryDirectory() as t:
            stats = write(judged, early, LAW, dict(published="2026-12-01T00:00:00", fingerprint="0" * 64), Path(t))
            firm = answer(Path(t), "firm", slug("Low"))
        self.assertEqual((stats["kinds"]["short"], stats["owed"]), (2, 199.2))  # 40 x (48.19 - 43.21), once
        self.assertEqual((firm["owed"], firm["items"][0]["times"], len(firm["items"])), (199.2, 2, 1))
        elsewhere = ("Low", "2026000002", "2026-09-19", 43.21, dict(week_pay=1200.5))  # the same week on a second job
        judged, early, _ = judge(self.rows(low, elsewhere, *self.HONEST), LAW, COUNTIES, self.JOBS)
        with tempfile.TemporaryDirectory() as t:
            stats = write(judged, early, LAW, dict(published="2026-12-01T00:00:00", fingerprint="0" * 64), Path(t))
            self.assertEqual((stats["owed"], answer(Path(t), "project", "2026000002")["owed"]), (199.2, 199.2))


class TheRecord(unittest.TestCase):
    def test_reads_the_states_project_page(self):
        page = """<td>Acceptance Status :</td><td>Accepted Article {}</td> <b>Checked Occupation(s)</b><td>{}</td>
                  <b>Applicable Counties</b><td>Essex , Saratoga , St. Lawrence</td><div>Department of Labor</div>"""
        self.assertEqual(jobs.read_page(page.format(8, "Construction (Building) , Residential")),
                         dict(article=8, counties=["Essex", "Saratoga", "St. Lawrence"], homes=True))
        self.assertEqual(jobs.read_page(page.format(9, "Trash and Refuse Removal"))["article"], 9)
        self.assertIsNone(jobs.read_page("<p>No project was found.</p>"))

    def test_project_numbers(self):
        self.assertEqual(record.project_key("2025008043-12"), "2025008043")
        for not_a_number in ("0000000000", "1234567891", "20250080431", "PRC"):
            self.assertEqual(record.project_key(not_a_number), "")

    def test_the_link_to_the_state_keeps_quotes_harmless(self):
        url = record.line_url(dict(firm="O'Brien & Sons", project="2025008043", week="2026-09-19", st_rate=45.32, st_hours=40.0, ot_hours=0.0))
        self.assertIn("O%27%27Brien%20%26%20Sons", url)

    def test_seal_and_memory(self):
        """An edit made between two copies shows; so does a copy that was changed afterwards."""
        head = record.FIELDS + "\n"
        row = "Acme,Bridge,2026000001,Laborer - Building,{week}T00:00:00.000,40,0,{rate},0,0,Journeyman,Nyack,10901,Town\n"
        with tempfile.TemporaryDirectory() as t:
            days = []
            for name, rows in {"2026-12-01": [("2026-09-19", 43.21), ("2026-09-26", 43.21)],
                               "2026-12-02": [("2026-09-19", 48.19), ("2026-10-03", 48.19)]}.items():
                folder = Path(t) / name
                folder.mkdir()
                (folder / "000.csv.gz").write_bytes(gzip.compress((head + "".join(row.format(week=w, rate=r) for w, r in rows)).encode()))
                record.seal(folder, name, len(rows))
                days.append(folder)
            found = memory.compare(*days)
            self.assertEqual((found["added"], len(found["changed"]), len(found["withdrawn"])), (1, 1, 1))
            self.assertEqual((found["changed"][0]["was"][0][4], found["changed"][0]["now"][0][4]), (43.21, 48.19))
            self.assertTrue(all(memory.check_seal(d) for d in days))
            (days[0] / "000.csv.gz").write_bytes(gzip.compress((head + row.format(week="2026-09-19", rate=48.19)).encode()))
            self.assertFalse(memory.check_seal(days[0]))


class ThePage(unittest.TestCase):
    def test_the_page_and_the_program_look_in_the_same_drawer(self):
        self.assertEqual({k: shard(k) for k in ("2025013367", "a-b-c-123456", "\u00fcn\u00efcode-9f")},
                         {"2025013367": "41", "a-b-c-123456": "4d", "\u00fcn\u00efcode-9f": "95"})
        if shutil.which("node"):
            source = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
            function = source[source.index("function group(key)"):source.index("async function find(")]
            out = subprocess.run(["node", "-e", function + "console.log(group('2025013367'), group('a-b-c-123456'))"], capture_output=True, text=True)
            self.assertEqual(out.stdout.split(), ["41", "4d"])

    def test_the_server_gives_only_the_page_and_the_answers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(serve.Page, root=ROOT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urllib.request.urlopen(base + "/") as reply:
                self.assertIn("default-src 'self'", reply.headers["Content-Security-Policy"])
                self.assertIn(b"Footing", reply.read())
            for path in ("/data/../../law/ny-2026-07.json", "/data/%2e%2e/%2e%2e/README.md", "/../footing/check.py", "/data/C:/Windows/win.ini"):
                with self.subTest(path), self.assertRaises(urllib.error.HTTPError) as refused:
                    urllib.request.urlopen(base + path)
                self.assertEqual(refused.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()


@unittest.skipUnless((ROOT / "data" / "build" / "stats.json").exists(), "nothing has been built yet")
class TheAnswers(unittest.TestCase):
    """Every published answer, checked against itself."""

    @classmethod
    def setUpClass(cls):
        cls.built = ROOT / "data" / "build"
        cls.stats = json.loads((cls.built / "stats.json").read_text(encoding="utf-8"))
        cls.firms = {}
        for p in (cls.built / "firm").glob("*.json"):
            cls.firms.update(json.loads(p.read_text(encoding="utf-8")))

    def test_every_sum_can_be_repeated_from_the_numbers_shown(self):
        lines = 0
        for f in self.firms.values():
            for i in f["items"]:
                if i["kind"] != "short":
                    continue
                t = i["total"]
                paid = i["st_hours"] * i["st_rate"] + i["ot_hours"] * i["ot_rate"]
                least = t["ordinary"] * t["wage"] + t["late"] * t["overtime"]
                self.assertAlmostEqual(paid, t["paid"], places=3)
                self.assertGreaterEqual(t["counted"], t["paid"] - 0.001)
                self.assertAlmostEqual(least, t["least"], places=2)
                self.assertTrue(-0.001 <= least - t["counted"] - i["owed"] < 0.0101, i)
                self.assertAlmostEqual(t["ordinary"] + t["late"], i["st_hours"] + i["ot_hours"], places=6)
                self.assertGreaterEqual(i["law"]["confirmed_by"], 1)
                self.assertEqual(t["wage"], i["law"]["rate"])
                lines += i["times"]
        self.assertEqual(lines, self.stats["kinds"]["short"])

    def test_the_parts_add_up_to_the_whole(self):
        self.assertEqual(sum(self.stats["kinds"].values()), self.stats["lines_judged"])
        self.assertEqual(sum(f["lines"] for f in self.firms.values()), self.stats["lines_judged"])
        self.assertAlmostEqual(sum(f["owed"] for f in self.firms.values()), self.stats["owed"], places=1)

    def test_every_name_in_the_search_box_has_an_answer(self):
        for name, key, *_ in json.loads((self.built / "firms.json").read_text(encoding="utf-8")):
            self.assertIn(key, self.firms, name)
        first = json.loads((self.built / "projects.json").read_text(encoding="utf-8"))[0][0]
        self.assertEqual(answer(self.built, "project", first)["project"], first)


if __name__ == "__main__":
    unittest.main()
