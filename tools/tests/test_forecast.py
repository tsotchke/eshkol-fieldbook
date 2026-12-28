import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


if len(sys.argv) != 2:
    raise SystemExit("usage: test_forecast.py NATIVE_DIR")
NATIVE = Path(sys.argv.pop(1)).resolve()
SPEC = importlib.util.spec_from_file_location("forecast", NATIVE / "forecast.py")
forecast = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(forecast)


class ForecastTests(unittest.TestCase):
    def project(self):
        return {"schema": "eshkol.experiment/1", "question": "next reading?",
                "history": [[0, 0], [1, 1], [2, 4], [3, 9]],
                "rounds": [
                    {"offers": [[4, 1], [5, 10]], "tolerance_m": 0.1,
                     "observation": {"index": 0, "value_m": 16}},
                    {"offers": [[5, 1]], "tolerance_m": 0,
                     "observation": None},
                ]}

    def test_real_subprocess_replay_and_cli(self):
        result = forecast.replay(self.project())
        self.assertEqual(result["schema"], "eshkol.replay/1")
        self.assertEqual([row["schema"] for row in result["rounds"]],
                         ["eshkol.forecast/1", "eshkol.forecast/1"])
        with tempfile.TemporaryDirectory() as dirname:
            path=Path(dirname)/"project.json"
            path.write_text(json.dumps(self.project()),encoding="utf-8")
            cmd=[sys.executable,"-B",str(NATIVE/"forecast.py"),str(path)]
            completed=subprocess.run(cmd,text=True,capture_output=True,timeout=90)
            path.write_text('{"question":"duplicate",'+json.dumps(self.project())[1:],encoding="utf-8")
            self.assertEqual(subprocess.run(cmd,capture_output=True,timeout=30).returncode,2)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["schema"], "eshkol.replay/1")

    def test_rejects_non_numeric_and_bad_ledger(self):
        bad = self.project()
        bad["history"][0][0] = "0"
        with self.assertRaises(forecast.InputError):
            forecast.replay(bad)
        bad = self.project()
        bad["rounds"][0]["offers"][0][1] = 0
        with self.assertRaises(forecast.InputError):
            forecast.replay(bad)
        bad = self.project()
        bad["rounds"][0]["offers"][0][0] = 4.0000001
        with self.assertRaises(forecast.InputError):
            forecast.replay(bad)
        bad = self.project()
        bad["rounds"][0]["extra"] = 1
        with self.assertRaises(forecast.InputError):
            forecast.replay(bad)


if __name__ == "__main__":
    unittest.main()
