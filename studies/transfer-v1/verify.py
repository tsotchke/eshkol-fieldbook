"""Independent normal-equation replay of every held-out forecast."""
from fractions import Fraction as F
from pathlib import Path
import csv
import json
import math
import sys
from bisect import bisect_left


def error(rows, degree):
    training = rows[:-2]
    n = degree + 1
    # Fit polynomials in raw elapsed seconds. The deployed model uses a
    # centered orthogonal basis instead. No numeric library is required.
    matrix = [[sum(t ** (i + j) for t, y in training) for j in range(n)] +
              [sum(y * t ** i for t, y in training)] for i in range(n)]
    for j in range(n):
        pivot = matrix[j][j]
        matrix[j] = [v / pivot for v in matrix[j]]
        for i in range(n):
            if i != j:
                matrix[i] = [a - matrix[i][j] * b for a, b in zip(matrix[i], matrix[j])]
    return sum(abs(y - sum(matrix[i][-1] * t ** i for i in range(n))) for t, y in rows[-2:]) / 2


def verify(source, result):
    if len(result["windows"]) != 36 or result["missing"]:
        raise ValueError("expected all 36 windows for the pinned files")
    outcomes = []
    for name in result["per_file"]:
        with (source / name).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            next(rows)
            pairs = [(int(r[0]), r[1]) for r in rows if r]
        times = [t for t, y in pairs]
        stop = (times[-1] - times[0]) // 1_000_000_000 - 1
        entries = [item for item in result["windows"] if item["file"] == name]
        if [item["second"] for item in entries] != [stop*i//11 for i in range(12)]:
            raise ValueError("unexpected time windows")
        for item in entries:
            start = times[0] + item["second"] * 1_000_000_000
            sample = []
            for i in range(10):
                tick = start + i * 100_000_000
                clock, value = pairs[bisect_left(times, tick)]
                if clock - tick > 15_000_000:
                    raise ValueError("gap over 15 ms")
                sample.append((F(round(F(clock - start, 1000)), 1000000),
                               F(round(F(value) * 1000000), 1000000)))
            line = error(sample, 1)
            curve = error(sample, 2)
            choose_line = error(sample[:8], 1) < error(sample[:8], 2)
            selected = line if choose_line else curve
            if item["choice"] != ("linear" if choose_line else "quadratic"):
                raise ValueError(f"policy mismatch for {name} at {item['second']}")
            for key, value in [("original_mae_m", curve), ("revised_mae_m", selected), ("linear_mae_m", line)]:
                if not math.isclose(item[key], float(value), abs_tol=1e-10, rel_tol=1e-10):
                    raise ValueError(f"unexpected {key} for {name} at {item['second']}")
            outcomes.append((curve, selected))
    for index, field in enumerate(["original", "revised"]):
        errors = [pair[index] for pair in outcomes]
        actual = result["overall"]
        if (not math.isclose(float(sum(errors)/len(errors)), actual[field+"_mean_m"], abs_tol=1e-10)
                or sum(x > F(1, 20) for x in errors) != actual[field+"_over_5cm"]):
            raise ValueError("summary mismatch")
    delta = [b-a for a,b in outcomes]
    print("PASS",len(delta),"policies and errors. Largest improvement at row",delta.index(min(delta))+1)
    print("Exploratory change in mean without that row (mm)",float(1000*(sum(delta)-min(delta))/(len(delta)-1)))


if __name__ == "__main__":
    verify(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_bytes()))
