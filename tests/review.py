import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


if len(sys.argv) != 3:
    raise SystemExit("usage: review.py NATIVE_DIR OUTPUT_DIR")
NATIVE = Path(sys.argv.pop(1)).resolve()
OUTPUT = Path(sys.argv.pop(1)).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(NATIVE))
SPEC = importlib.util.spec_from_file_location("review", NATIVE / "review.py")
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class ReviewTests(unittest.TestCase):
    def document(self):
        return {"schema": "fieldbook.review/1", "title": "fit", "x_unit": "s", "y_unit": "m",
                "baseline": {"name": "base", "date": "2026-01-01",
                             "values": [["0", "0"], ["1", "1"], ["2", "4"]]},
                "revisions": [
                    {"name": "r1", "date": "2026-01-02",
                     "values": [["0", "0"], ["1", "1.05"], ["2", "4"]],
                     "atol": "0.1", "rtol": "0", "reason": "changed tolerance"},
                    {"name": "r2", "date": "2026-01-03",
                     "values": [["0", "0"], ["1", "1.2"], ["2", "4"]],
                     "atol": "0.1", "rtol": "0", "reason": "changed data"},
                ]}

    def test_replay_counterfactuals_and_cli(self):
        result = review.replay(self.document())
        self.assertEqual(result["schema"], "fieldbook.review-result/1")
        self.assertEqual(result["status"], "review")
        rows = result["revisions"]
        self.assertEqual(rows[0]["previous_rule"], None)
        self.assertEqual(rows[0]["previous_data"], None)
        self.assertEqual(rows[1]["comparison"]["status"], "review")
        self.assertEqual(rows[1]["previous_rule"], "review")
        self.assertEqual(rows[1]["previous_data"], "pass")

        path = OUTPUT / "review.json"
        path.write_text(json.dumps(self.document()), encoding="utf-8")
        completed = subprocess.run([sys.executable, "-B", str(NATIVE / "review.py"), str(path)],
                                   capture_output=True, text=True,
                                   timeout=90)
        self.assertEqual(completed.returncode, 1, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["status"], "review")

    def test_changing_only_tolerance_and_malformed_inputs(self):
        doc = self.document()
        doc["revisions"] = [dict(doc["revisions"][0], name="r1", date="2026-01-02"),
                            dict(doc["revisions"][0], name="r2", date="2026-01-03", atol="0.01")]
        result = review.replay(doc)
        self.assertEqual(result["revisions"][0]["comparison"]["status"], "pass")
        self.assertEqual(result["revisions"][1]["comparison"]["status"], "review")
        bad = self.document()
        bad["revisions"][0]["unknown"] = 1
        with self.assertRaises(review.InputError):
            review.replay(bad)
        bad = self.document()
        bad["baseline"]["values"][0][0] = "0.0000001"
        with self.assertRaises(review.InputError):
            review.replay(bad)
        bad = self.document()
        bad["revisions"][1]["name"] = "base"
        with self.assertRaises(review.InputError):
            review.replay(bad)


    def test_both_changes_and_invalid_history(self):
        doc = self.document()
        current = doc["revisions"][1]
        current.update(atol="0.25", reason="New run and new limit")
        current["values"][1][1]="1.15"
        result = review.replay(doc)["revisions"][-1]
        self.assertEqual(result["previous_rule"],"review")
        self.assertEqual(result["previous_data"],"pass")
        self.assertEqual(result["comparison"]["status"],"pass")
        for field, value in [("date","2026-02-30"), ("date","1990-01-01"),
                             ("rtol","1.1"), ("atol","-1"), ("name"," space"),
                             ("values",[["0","0"],["1","1"],["3","2"]])]:
            bad=self.document()
            bad["revisions"][1][field]=value
            with self.assertRaises(review.InputError):review.replay(bad)
        path=OUTPUT / "duplicate.json"
        path.write_text('{"title":"other",'+json.dumps(doc)[1:])
        proc=subprocess.run([sys.executable,"-B",str(NATIVE / "review.py"),str(path)],
                            text=True,capture_output=True,timeout=90)
        self.assertEqual(proc.returncode,2)
        self.assertNotIn("revisions",json.loads(proc.stdout))


if __name__ == "__main__":
    unittest.main()
