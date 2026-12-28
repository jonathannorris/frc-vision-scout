"""hosting/site_counts.py: counting a small export, and --write changing nothing outside its markers. No site data is read.
Run: python3 -m unittest tests/test_site_counts.py (standard library), or with the others: python -m pytest tests"""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("site_counts", Path(__file__).resolve().parent.parent / "hosting/site_counts.py")
SC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SC)


def put(p: Path, text) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")


def robot_cert(**seconds):
    return {"class_state": {"b": "C", "h": "P", "f": "U"}, "matcher_decision": True, "robots": {"R1": {"by_class_s": seconds}}}


def build(tmp_path: Path) -> Path:
    """A docs tree and an export with two events: 2026aaa (graded, one freeze) and 2026bbb (older, one absent robot)."""
    d = tmp_path / "data/dashboard"
    put(d / "index.json", {"generated_at": "2026-12-22T17:00:00+00:00", "teams": {"1": [], "2": []}, "matches": [
        {"id": "2026aaa_qm1", "event_key": "2026aaa"}, {"id": "2026bbb_qm1", "event_key": "2026bbb"}]})
    put(d / "tba/2026aaa.json", {"matches": [1]})
    put(d / "tba/2026bbb.json", {"matches": [1, 2, 3]})
    side = {"red": {"needs_check": False}, "blue": {"needs_check": True}}
    put(d / "2026aaa_qm1/meta.json", {"fps": 10, "identity_check": side, "robots": {"R1": {}},
                                      "identity_certainty": robot_cert(b=60, h=30, f=10),
                                      "tables": {"robot_launches": [{"slot": "R1", "source": "alliance_view"}]}, "alliance_views": {"used": {"red": True}},
                                      "broadcast_stalls": {"cuts": [[105, 110]]}})
    #   frames 100-139: 20 seen (5 of them cut), then 10 estimated (one second: still shown), 5 seen, 5 estimated
    put(d / "2026aaa_qm1/frames.json", {"tracks_f0": 100, "tracks": {"R1": {"status": "d" * 20 + "c" * 10 + "d" * 5 + "c" * 5}}})
    put(d / "2026bbb_qm1/meta.json", {"fps": 10, "identity_check": side, "tables": {"robot_launches": [{"source": "none"}]}, "robots": {
        "R1": {}, "R2": {"absent": True, "absent_basis": "checked_list", "absent_note": "Checked by a Claude agent"}}})
    #   an alliance view (v) breaks the run of estimated frames; 11 in a row are not seen
    put(d / "2026bbb_qm1/frames.json", {"tracks_f0": 0, "tracks": {
        "R1": {"status": "c" * 22, "pos_state": "c" * 10 + "v" + "c" * 11}, "R2": {"status": "-" * 22}}})
    put(tmp_path / "docs/site_versions.json", {"rows": [
        {"name": "Alpha", "region": "Ontario", "events": ["2026aaa"], "detector": "v4", "scoring": "two-way"},
        {"name": "Beta", "region": "Houston", "events": ["2026bbb"], "detector": "houston", "scoring": "old"}]})
    put(tmp_path / "README.md", "before\n<!-- site-counts:headline (x) -->\nold\n<!-- /site-counts:headline -->\n<!-- site-counts:events (x) -->\nold\n<!-- /site-counts:events -->\nafter 1,967\n")
    put(tmp_path / "docs/architecture/index.html",
        "const FACTS = [\n  /* site-counts:facts (x) */\n  /* /site-counts:facts */\n];\nconst STATUS = [\n"
        "  /* site-counts:status (x) */\n  old\n  /* /site-counts:status */\n  { kept: 1 }\n];\n")
    return tmp_path


class SiteCounts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = build(Path(tmp.name))
        self.readme, self.page = self.repo / "README.md", self.repo / "docs/architecture/index.html"

    def count(self):
        return SC.count(self.repo / "data/dashboard", seen=True)

    def write(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            SC.write(*self.count(), self.repo)
        return out.getvalue()

    def texts(self):
        return self.readme.read_text(encoding="utf-8"), self.page.read_text(encoding="utf-8")

    def test_a_graded_event_without_a_second_of_named_time(self):
        p = self.repo / "data/dashboard/2026aaa_qm1/meta.json"
        put(p, {**json.loads(p.read_text()), "identity_certainty": robot_cert()})
        self.assertIn("Beta", self.write() + self.texts()[0])

    def test_not_seen_uses_the_sites_rule(self):
        _, n = self.count()
        self.assertEqual((n["2026aaa"]["lost_s"], n["2026aaa"]["track_s"]), (0, 3.5))
        self.assertEqual((n["2026bbb"]["lost_s"], n["2026bbb"]["track_s"]), (1.1, 2.2))

    def test_write_changes_only_its_markers_and_is_stable(self):
        self.write()
        readme, page = self.texts()
        self.assertTrue(readme.startswith("before\n<!-- site-counts:headline (x) -->\nSo far: **2 matches, 2 teams and 2 events** (22 Dec 2026).\n"
                                          "<!-- /site-counts:headline -->\n<!-- site-counts:events (x) -->\n"))
        self.assertTrue(readme.endswith("<!-- /site-counts:events -->\nafter 1,967\n"))
        self.assertNotIn("\nold\n", readme)
        self.assertIn("| Alpha | 1 of 1 | Version 4 | two-way | 1 | 1 | 1 | 60 / 30 / 10% | 0.0% |", readme)
        self.assertIn("| Beta | 1 of 3 |", readme)
        self.assertIn("| Houston weights | old | none | none | none | not graded | 50.0% |", readme)
        self.assertIn("2 of 4 official matches (2 in Houston)", readme)
        self.assertIn("Made with detector version 4: Alpha; the weights for Houston's screen layout: Beta. Read with", page)
        self.assertIn("  { kept: 1 }\n];\n", page)
        self.assertNotIn("  old\n", page)
        self.assertEqual(self.write().count("unchanged"), 4)
        self.assertEqual(self.texts(), (readme, page))

    def test_which_shortens_long_lists(self):
        every = ["A", "B", "C", "D", "E"]
        self.assertEqual(SC.which(every, every), "every event")
        self.assertEqual(SC.which(every[1:], every), "every event but A")
        self.assertEqual(SC.which(["A", "B"], every), "A and B")
        self.assertEqual(SC.which([], every), "none yet")

    def stops(self):
        before = self.texts()
        with self.assertRaisesRegex(SystemExit, "Nothing written"):
            self.write()
        self.assertEqual(self.texts(), before)

    def test_an_event_without_a_row_stops_it(self):
        p = self.repo / "docs/site_versions.json"
        put(p, {"rows": json.loads(p.read_text())["rows"][:1]})
        self.stops()

    def test_a_missing_marker_stops_it(self):
        put(self.page, self.page.read_text().replace("/site-counts:status", "gone"))
        self.stops()


if __name__ == "__main__":
    unittest.main()
