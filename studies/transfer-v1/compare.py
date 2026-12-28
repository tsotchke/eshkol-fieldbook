"""Compare two predeclared policies on V1 flight traces. No network required."""
from __future__ import annotations

import argparse
from bisect import bisect_left
import csv
import hashlib
import io
import json
from pathlib import Path
from statistics import mean
import sys

REVISION = "efe488deb049f7915556e552df3519fe7105f0a0"
FILES = {
    "V1_01_easy.csv": "98c4a0211931b84368793fad489175bb7b7f1505",
    "V1_02_medium.csv": "f64928d4c932921d3977d22895f5948573b7a656",
    "V1_03_difficult.csv": "519199fef621ecef2ba8066c0bc35ef61d331b53",
}


def load(path, expected):
    raw = path.read_bytes()
    if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != expected:
        raise ValueError(f"incorrect input {path.name}")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    if next(rows)[1].strip() != "p_RS_R_x [m]":
        raise ValueError("expected x position in metres")
    series = [(int(row[0]), float(row[1])) for row in rows if row]
    if not all(a[0] < b[0] for a, b in zip(series, series[1:])):
        raise ValueError("clock mismatch")
    return series


def run(native, source):
    sys.path.insert(0, str(native.resolve()))
    import runner
    if Path(runner.__file__).parent.resolve() != native.resolve():
        raise ValueError("use the extracted native suite")
    rows, missing = [], []
    for name, digest in FILES.items():
        readings = load(source / name, digest)
        times = [t for t, y in readings]
        seconds = (times[-1] - times[0]) // 1_000_000_000
        if seconds < 12:
            raise ValueError("need 12 non-overlapping full seconds")
        for k in range(12):
            second = (k * (seconds - 1)) // 11
            origin = times[0] + second * 1_000_000_000
            ticks = [origin + j * 100_000_000 for j in range(10)]
            ids = [bisect_left(times, t) for t in ticks]
            if any(times[i] - t > 15_000_000 for i, t in zip(ids, ticks)):
                missing.append([name, second])
                continue
            data = [(round((times[i] - origin)/1e9, 6), round(readings[i][1], 6)) for i in ids]
            # Both policies can inspect only the first eight readings.
            history = data[:8]
            validation = runner.motion(history, holdout=2)
            use_line = validation["linear_mae_m"] < validation["accelerated_mae_m"]
            # Return predictions before supplying any held-out positions.
            hidden = [(t, 0) for t, _ in data[8:]]
            forecast = runner.motion(history + hidden, holdout=2)["rows"][8:]
            truth = [v for t, v in data[8:]]
            line = mean(abs(r[2]-y) for r,y in zip(forecast,truth))
            curve = mean(abs(r[3]-y) for r,y in zip(forecast,truth))
            revised = line if use_line else curve
            rows.append({"file": name, "second": second, "readings_per_method": 8,
                         "choice": "linear" if use_line else "quadratic",
                         "original_mae_m": curve, "revised_mae_m": revised,
                         "linear_mae_m": line})
    if not rows:
        raise ValueError("no complete windows")

    def report(items):
        a = [r["original_mae_m"] for r in items]
        b = [r["revised_mae_m"] for r in items]
        return {"windows": len(items), "original_mean_m": mean(a), "revised_mean_m": mean(b),
                "original_over_5cm": sum(x > .05 for x in a), "revised_over_5cm": sum(x > .05 for x in b),
                "improved": sum(x > y for x, y in zip(a,b)), "worse": sum(x < y for x, y in zip(a,b)),
                "tied": sum(x == y for x,y in zip(a,b))}
    return {"schema": "fieldbook.transfer/1", "overall": report(rows),
            "per_file": {f: report([r for r in rows if r["file"] == f]) for f in FILES
                         if any(r["file"] == f for r in rows)},
            "missing": missing, "windows": rows}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native", type=Path)
    cli.add_argument("source", type=Path)
    args = cli.parse_args()
    print(json.dumps(run(args.native, args.source), indent=2, allow_nan=False))
