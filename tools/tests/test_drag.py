"""Native drag-kernel checks; pass an output directory as the first argument."""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def output_root():
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_drag.py OUT_DIR")
    where = Path(sys.argv.pop()).resolve()
    where.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="drag-", dir=where))


OUT = None


class DragTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if OUT is None:
            raise RuntimeError("supply an output directory to test_drag.py")
        source = OUT / "drag.esk"
        prelude = (ROOT / "src/native.in").read_text().replace("@NAME@", "drag")
        prelude = prelude.replace("@PARAMETERS@", "(define holdout (take-number))")
        source.write_text(prelude + (ROOT / "src/motion-setup.esk").read_text() +
                          (ROOT / "src/trajectory.esk").read_text() +
                          (ROOT / "src/drag.esk").read_text())
        subprocess.run(["eshkol-run", "-o", str(OUT / ("drag.exe" if os.name == "nt" else "drag")), str(source)],
                       check=True, cwd=OUT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def run_case(self, ys, holdout=3, xs=None):
        xs = list(range(len(ys))) if xs is None else xs
        payload = [str(len(xs)), str(holdout)]
        for x, y in zip(xs, ys):
            payload.extend((repr(float(x)), repr(float(y))))
        p = subprocess.run([str(OUT / ("drag.exe" if os.name == "nt" else "drag"))], input="\n".join(payload) + "\n",
                           text=True, capture_output=True, check=True, cwd=OUT)
        return json.loads(p.stdout)

    def test_known_grid_trajectory(self):
        # Training spans 0..8 seconds, so k*duration=1 is k=1/8.
        ys = [2.0 + 7.0 * (1.0 - math.exp(-i / 8.0)) for i in range(12)]
        result = self.run_case(ys, 3)
        self.assertEqual(result["schema"], "eshkol.drag/1")
        self.assertEqual(result["status"], "ok")
        self.assertAlmostEqual(result["rate_s_inv"], 1.0 / 8.0, delta=1e-12)
        self.assertLess(result["training_drag_mae_m"], 1e-10)

    def test_flat_abstains(self):
        result = self.run_case([4.0] * 10, 2)
        self.assertEqual(result["status"], "abstain")
        self.assertIsNone(result["rate_s_inv"])

    def test_linear_prefers_abstention(self):
        result = self.run_case([1.5 * i - 2.0 for i in range(10)], 2)
        self.assertEqual(result["status"], "abstain")
        self.assertLess(result["training_line_mae_m"], 1e-10)

    def test_holdout_perturbation_does_not_change_fit(self):
        base = [1.0 + 4.0 * (1.0 - math.exp(-i / 5.0)) for i in range(10)]
        changed = base[:]
        changed[-1] += 1000.0
        a, b = self.run_case(base, 3), self.run_case(changed, 3)
        for key in ("training_drag_mae_m", "rate_s_inv"):
            self.assertAlmostEqual(a[key], b[key], delta=1e-12)
        self.assertNotEqual(a["drag_mae_m"], b["drag_mae_m"])

    def test_independent_rows_and_grid_errors(self):
        ys = [3.0 + 5.0 * (1.0 - math.exp(-i / 4.0)) for i in range(9)]
        result = self.run_case(ys, 2)
        self.assertEqual(len(result["rows"]), 9)
        self.assertEqual(len(result["grid"]), 7)
        self.assertTrue(all(math.isfinite(v) for row in result["rows"] for v in row))
        mae = sum(abs(row[1] - row[3]) for row in result["rows"][-2:]) / 2
        self.assertAlmostEqual(mae, result["drag_mae_m"], delta=1e-12)


if __name__ == "__main__":
    OUT = output_root()
    unittest.main()
