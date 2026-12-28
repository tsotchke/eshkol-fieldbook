import json
import subprocess
import sys
import unittest
from pathlib import Path


if len(sys.argv) != 3:
    raise SystemExit("usage: test_prospective.py NATIVE_DIR OUTPUT_DIR")
NATIVE = Path(sys.argv.pop(1)).resolve()
OUTPUT = Path(sys.argv.pop(1)).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)


class ProspectiveTests(unittest.TestCase):
    def project(self):
        return {"schema": "eshkol.experiment/1", "question": "future position?",
                "history": [[0, 0], [1, 1], [2, 4], [3, 9]],
                "rounds": [
                    {"offers": [[4, 1]], "tolerance_m": 0.1,
                     "observation": {"index": 0, "value_m": 16}},
                    {"offers": [[5, 1], [6, 2]], "tolerance_m": 0.1,
                     "observation": None}]}

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-B", str(NATIVE / "prospective.py"), *map(str, args)],
                              capture_output=True, text=True,
                              env={"PYTHONDONTWRITEBYTECODE": "1"})

    def test_freeze_score_and_exact_validation(self):
        project_path = OUTPUT / "project.json"
        plan_path = OUTPUT / "plan.json"
        project_path.write_text(json.dumps(self.project()), encoding="utf-8")
        frozen = self.invoke("freeze", project_path, plan_path)
        self.assertEqual(frozen.returncode, 0, frozen.stderr)
        plan = json.loads(plan_path.read_text())
        self.assertEqual(plan["schema"], "eshkol.prospective-plan/1")
        self.assertEqual(plan["predictions"]["schema"], "eshkol.replay/1")
        choices = plan["predictions"]["rounds"][-1]["choices"]
        csv_path = OUTPUT / "observations.csv"
        csv_path.write_text("time_s,position_m\n" + "\n".join(
            f"{choice[0]},16" for choice in choices) + "\n", encoding="utf-8")
        scored = self.invoke("score", plan_path, csv_path)
        self.assertEqual(scored.returncode, 0, scored.stderr)
        result = json.loads(scored.stdout)
        self.assertEqual(result["schema"], "eshkol.prospective-result/1")
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["mean_absolute_error_m"]["last"], 0)
        self.assertAlmostEqual(result["mean_absolute_error_m"]["velocity"], 4)
        self.assertAlmostEqual(result["mean_absolute_error_m"]["acceleration"], 14.5)
        malformed=OUTPUT/"rounded.csv"
        malformed.write_text("time_s,position_m\n5,16.000000000000000001\n6,16\n")
        self.assertEqual(self.invoke("score",plan_path,malformed).returncode,2)

        bad = OUTPUT / "bad.csv"
        bad.write_text("time_s,position_m\n5.000001,16\n6,16\n", encoding="utf-8")
        self.assertEqual(self.invoke("score", plan_path, bad).returncode, 2)
        extra = OUTPUT / "extra.csv"
        extra.write_text("time_s,position_m\n5,16\n6,16\n7,16\n", encoding="utf-8")
        self.assertEqual(self.invoke("score", plan_path, extra).returncode, 2)
        self.assertEqual(self.invoke("freeze", project_path, plan_path).returncode, 2)

    def test_stale_prediction_and_observed_final_round_rejected(self):
        project_path = OUTPUT / "project2.json"
        plan_path = OUTPUT / "plan2.json"
        project_path.write_text(json.dumps(self.project()), encoding="utf-8")
        self.assertEqual(self.invoke("freeze", project_path, plan_path).returncode, 0)
        plan = json.loads(plan_path.read_text())
        plan["predictions"]["rounds"][-1]["choices"][0][2] += 0.0001
        stale = OUTPUT / "stale.json"
        stale.write_text(json.dumps(plan), encoding="utf-8")
        csv_path = OUTPUT / "observations2.csv"
        csv_path.write_text("time_s,position_m\n5,16\n6,16\n", encoding="utf-8")
        self.assertEqual(self.invoke("score", stale, csv_path).returncode, 2)


if __name__ == "__main__":
    unittest.main()
