"""Focused native tests for the inverse stock caller and kernel."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CALLER = ROOT / "stock.py"


def invoke(out: Path, rows, lengths, error="0", name="targets.csv"):
    csv_path = out / name
    with csv_path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["x_mm", "y_mm"])
        writer.writerows(rows)
    completed = subprocess.run(
        [sys.executable, str(CALLER), str(csv_path), "--lengths", lengths,
         "--error", str(error), "--work", str(out / "work")],
        text=True, capture_output=True, check=False,
    )
    return completed.returncode, json.loads(completed.stdout)


def enumerate_expected(rows, lengths, error):
    feasible = []
    all_pairs = []
    for i, a in enumerate(lengths):
        for b in lengths[i:]:
            margins = []
            for x, y in rows:
                radius = (x * x + y * y) ** 0.5
                margins.append(min(radius - abs(a - b), a + b - radius) - 2 * error)
            margin = min(margins)
            pair = (a, b, margin, margins.index(margin))
            all_pairs.append(pair)
            if margin >= 0:
                feasible.append(pair)
    chosen = min(feasible, key=lambda p: (p[0] + p[1], -p[2], p[0], p[1])) if feasible else max(
        all_pairs, key=lambda p: (p[2], -p[0], -p[1]))
    return chosen, len(feasible), len(all_pairs)


def main(out_arg):
    out = Path(out_arg)
    out.mkdir(parents=True, exist_ok=True)
    rows = [(100.0, 0.0), (120.0, 0.0), (0.0, 140.0)]
    expected, count, pairs = enumerate_expected(rows, [60, 80, 100], 1)
    code, result = invoke(out, rows, "60,80,100", 1)
    assert code == 0 and result["status"] == "feasible"
    assert (result["a_mm"], result["b_mm"], result["limiting_index"]) == (expected[0], expected[1], expected[3])
    assert result["margin_mm"] == expected[2] and result["feasible_count"] == count and result["pair_count"] == pairs

    code, tangent = invoke(out, [(140, 0)], "60,80", 0, "tangent.csv")
    assert code == 0 and tangent["status"] == "feasible" and tangent["margin_mm"] == 0
    code, infeasible = invoke(out, [(160, 0)], "60,80", 1, "infeasible.csv")
    assert code == 1 and infeasible["status"] == "infeasible" and infeasible["margin_mm"] == -2
    assert infeasible["feasible_count"] == 0 and infeasible["pair_count"] == 3

    bad = subprocess.run([sys.executable, str(CALLER), str(out / "tangent.csv"), "--lengths", "80,60"],
                         text=True, capture_output=True, check=False)
    assert bad.returncode == 2 and json.loads(bad.stdout)["status"] == "invalid"
    export = out / "exported.esk"
    done = subprocess.run([sys.executable, str(CALLER), str(out / "tangent.csv"), "--lengths", "60,80",
                           "--export", str(export)], text=True, capture_output=True, check=False)
    assert done.returncode == 0 and export.is_file()
    rerun = subprocess.run(["eshkol-run", "-r", str(export.resolve())], cwd=out, check=True, capture_output=True)
    assert json.loads(rerun.stdout) == tangent
    assert invoke(out, [(5,0)], "1,2", 1, "large-uncertainty.csv")[0] == 2
    assert invoke(out, [(5,0)], "1,2.0000001", 0, "imprecise.csv")[0] == 2
    print("PASS stock native caller, enumeration, tangency, infeasibility, validation, export")


if __name__ == "__main__":
    main(sys.argv[1])
