import os
import subprocess
import sys
import unittest
from pathlib import Path


if len(sys.argv) != 3:
    raise SystemExit("usage: network.py NATIVE_DIR OUTPUT_DIR")
NATIVE = Path(sys.argv.pop(1)).resolve()
OUTPUT = Path(sys.argv.pop(1)).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
TMP = OUTPUT / "tmp"
TMP.mkdir(parents=True, exist_ok=True)
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(NATIVE))
import series


class NetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(TMP),
                   XDG_CACHE_HOME=str(TMP / "cache"), TORCH_HOME=str(TMP / "torch"))
        completed = subprocess.run([
            sys.executable, "-B",
            str(ROOT / "benchmarks" / "network.py"), str(OUTPUT)],
            capture_output=True, text=True, env=env)
        if completed.returncode:
            raise RuntimeError(completed.stderr)

    def test_tables_compare_and_gradient_defect_is_detected(self):
        files = {name: OUTPUT / name for name in (
            "float64_loss.csv", "float32_loss.csv", "float64_outputs.csv",
            "float32_outputs.csv", "float64_gradients.csv", "float32_gradients.csv",
            "float64_gradients_defect.csv")}
        self.assertTrue(all(path.is_file() for path in files.values()))
        # Six-place export quantization plus float32 roundoff: 2e-6 is fixture-only.
        for stem, ys in (("loss", ["loss"]), ("outputs", ["output_0", "output_1"]),
                         ("gradients", ["gradient_0"])):
            doc = series.compare_files(files[f"float64_{stem}.csv"],
                                       files[f"float32_{stem}.csv"], "x", ys,
                                       atol="0.000002", rtol="0")
            self.assertEqual(doc["status"], "pass")
        defect = series.compare_files(files["float64_gradients.csv"],
                                      files["float64_gradients_defect.csv"],
                                      "x", ["gradient_0"], atol="0", rtol="0")
        self.assertEqual(defect["status"], "review")
        self.assertEqual(defect["metrics"]["gradient_0"]["comparison"]["outside"], 1)
        self.assertEqual(defect["metrics"]["gradient_0"]["comparison"]["first"], 2)


if __name__ == "__main__":
    unittest.main()
