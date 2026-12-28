"""Run a compiled Eshkol coasting model on a position trace."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NUMBER = re.compile(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})")


def coast(trace, holdout, engine):
    with Path(trace).open("rb") as data:
        raw = data.read(16385)
    if len(raw) > 16384:
        raise ValueError("CSV exceeds 16 KiB")
    rows = [[s.strip() for s in line.split(",")] for line in raw.decode("utf-8-sig").strip().splitlines()]
    if rows and rows[0] == ["time_s", "position_m"]:
        rows = rows[1:]
    if not (5 <= len(rows) <= 60 and 1 <= holdout <= len(rows) - 4):
        raise ValueError("use 5 to 60 rows and leave at least four for fitting")
    wire = [str(len(rows)), str(holdout)]
    for i, row in enumerate(rows):
        if len(row) != 2 or not all(NUMBER.fullmatch(item) for item in row):
            raise ValueError(f"use two plain decimals in data row {i+1}")
        if i and float(rows[i-1][0]) >= float(row[0]):
            raise ValueError("times must increase")
        wire.extend(f"{float(item):.6f}" for item in row)
    proc = subprocess.run([str(Path(engine).resolve())], input="\n".join(wire)+"\n",
                          capture_output=True, text=True, timeout=60)
    if proc.returncode:
        raise ValueError("Eshkol could not fit this trace")
    result = json.loads(proc.stdout)
    if (result["schema"] != "eshkol.drag/1" or result["status"] not in ("ok", "abstain")
            or (result["train"], result["holdout"]) != (len(rows)-holdout, holdout)
            or len(result["rows"]) != len(rows) or len(result["grid"]) != 7):
        raise ValueError("incomplete Eshkol result")
    for pair, received in zip(rows, result["rows"]):
        if (len(received) != 4 or not all(math.isfinite(x) for x in received)
                or received[:2] != list(map(float, pair))):
            raise ValueError("incorrect coordinates in model output")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--holdout", type=int, default=3)
    parser.add_argument("--engine", type=Path, default=HERE / ("coast.exe" if os.name == "nt" else "coast"))
    args = parser.parse_args()
    try:
        print(json.dumps(coast(args.trace, args.holdout, args.engine), allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}))
        sys.exit(2)
