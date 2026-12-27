"""The Data page's ZIPs (dashboard/event_zips.py): what is in them, when they are made again, and what --check notices."""
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("event_zips", Path(__file__).resolve().parent.parent / "dashboard" / "event_zips.py")
ez = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ez)


class EventZips(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "field.json").write_text("{}")
        self.when = {"2026a_qm1": "2026-12-01", "2026a_qm2": "2026-12-01", "2026b_qm1": "2026-12-01"}
        self.export()

    def export(self):
        for mid, at in self.when.items():
            (self.data / mid).mkdir(exist_ok=True)
            (self.data / mid / "meta.json").write_text(json.dumps({"id": mid, "exported_at": at}))
            (self.data / mid / "frames.json").write_text(json.dumps({"id": mid, "at": at}))
        rows = [{"id": m, "event_key": m.split("_")[0], "exported_at": at} for m, at in self.when.items()]
        (self.data / "index.json").write_text(json.dumps({"matches": rows}))

    def run_it(self, *args):
        return ez.main(["--data", str(self.data), *args])

    def listing(self):
        return json.loads((self.data / "downloads" / "index.json").read_text())["events"]

    def test_contents(self):
        self.run_it()
        with zipfile.ZipFile(self.data / "downloads" / "2026a.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["2026a/2026a_qm1/frames.json", "2026a/2026a_qm1/meta.json", "2026a/2026a_qm2/frames.json",
                                                    "2026a/2026a_qm2/meta.json", "2026a/README.txt", "2026a/field.json"])
            self.assertEqual(z.read("2026a/2026a_qm1/frames.json"), (self.data / "2026a_qm1" / "frames.json").read_bytes())
        self.assertEqual(self.listing()["2026a"]["matches"], 2)
        self.assertEqual(self.run_it("--check"), 0)

    def test_only_a_changed_event_is_made_again(self):
        self.run_it()
        before = self.listing()
        self.when["2026a_qm2"] = "2026-12-05"
        self.export()
        self.assertEqual(self.run_it("--check"), 1)
        self.run_it()
        after = self.listing()
        self.assertNotEqual(before["2026a"]["version"], after["2026a"]["version"])
        self.assertEqual(before["2026b"], after["2026b"])
        self.assertEqual(after["2026a"]["newest"], "2026-12-05")
        self.assertEqual(self.run_it("--check"), 0)

    def test_check_notices_a_changed_file_under_the_same_export_time(self):
        self.run_it()
        (self.data / "2026b_qm1" / "frames.json").write_text("{}")
        self.assertEqual(self.run_it("--check"), 1)

    def test_another_field_json_makes_every_zip_again(self):
        self.run_it()
        (self.data / "field.json").write_text('{"width": 8}')
        self.assertEqual(self.run_it("--check"), 1)
        self.run_it()
        self.assertEqual(self.run_it("--check"), 0)
        with zipfile.ZipFile(self.data / "downloads" / "2026b.zip") as z:
            self.assertEqual(z.read("2026b/field.json"), b'{"width": 8}')

    def test_an_index_out_of_step_with_the_folders_stops_it(self):
        (self.data / "2026a_qm1" / "meta.json").write_text(json.dumps({"exported_at": "2027-01-01"}))
        with self.assertRaises(SystemExit):
            self.run_it()
        self.assertFalse((self.data / "downloads" / "2026a.zip").exists())


if __name__ == "__main__":
    unittest.main()
