"""Python bridge for the Eshkol motion and linkage kernels."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path


_NUMBER = re.compile(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})\Z")
_DIR = Path(__file__).resolve().parent


class InputError(ValueError):
    pass


def _number(value, name):
    if isinstance(value, bool):
        raise InputError(f"{name} must be a decimal")
    text = value if isinstance(value, str) else str(value)
    if isinstance(value, float) and math.isfinite(value) and float(f"{value:.6f}")==value:
        text = f"{value:.6f}"
    if not _NUMBER.fullmatch(text):
        raise InputError(f"invalid {name}")
    result = float(text)
    if not math.isfinite(result):
        raise InputError(f"invalid {name}")
    return result


def _wire(value):
    return format(value, ".6f").rstrip("0").rstrip(".")


def _integer(value, name):
    if isinstance(value, bool) or not re.fullmatch(r"[+-]?[0-9]{1,6}", value if isinstance(value, str) else str(value)):
        raise InputError(f"{name} must be an integer")
    number = _number(value, name)
    return int(number)


def _rows(rows, fields, maximum):
    if isinstance(rows, (str, bytes)):
        raise InputError("rows must be a sequence")
    try:
        rows = list(rows)
    except TypeError as exc:
        raise InputError("rows must be a sequence") from exc
    if not 1 <= len(rows) <= maximum:
        raise InputError(f"expected 1..{maximum} rows")
    output = []
    for row in rows:
        if isinstance(row, (str, bytes)):
            raise InputError("each row must contain two values")
        try:
            if len(row) != 2:
                raise InputError("each row must contain two values")
            output.append((_number(row[0], fields[0]), _number(row[1], fields[1])))
        except TypeError as exc:
            raise InputError("each row must contain two values") from exc
    return output


def _run(name, values):
    executable = _DIR / name
    if os.name == "nt":
        executable = executable.with_suffix(".exe")
    if not executable.is_file():
        raise RuntimeError(f"kernel not found: {executable.name}")
    payload = "\n".join(values) + "\n"
    try:
        completed = subprocess.run(
            [str(executable)], input=payload, text=True, capture_output=True,
            timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"kernel execution failed: {exc}") from exc
    if completed.returncode != 0:
        raise RuntimeError(f"kernel exited with code {completed.returncode}")
    try:
        result = json.loads(completed.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise RuntimeError("kernel returned invalid JSON") from exc
    if (not isinstance(result, dict) or result.get("schema") != "eshkol."+name+"/1"
            or result.get("status") != "ok" or not isinstance(result.get("rows"), list)
            or len(result["rows"]) != int(values[0])):
        raise RuntimeError("incomplete or mismatched Eshkol result")
    return result


def motion(rows, holdout=2):
    points = _rows(rows, ("time_s", "position_m"), 60)
    if not 5 <= len(points) <= 60:
        raise InputError("motion requires 5..60 rows")
    if not 1 <= _integer(holdout, "holdout") <= len(points) - 4:
        raise InputError("holdout must be between 1 and N-4")
    for (left, _), (right, _) in zip(points, points[1:]):
        if not right > left:
            raise InputError("time_s must be strictly increasing")
    return _run("motion", [str(len(points)), str(int(holdout))] +
                [item for point in points for item in (_wire(point[0]), _wire(point[1]))])


def linkage(rows, a, b, tolerance=0):
    points = _rows(rows, ("x_mm", "y_mm"), 60)
    a_value, b_value = _number(a, "a"), _number(b, "b")
    tolerance_value = _number(tolerance, "tolerance")
    if not 1 <= len(points) <= 60:
        raise InputError("linkage requires 1..60 rows")
    if not 1 <= a_value <= 10000 or not 1 <= b_value <= 10000:
        raise InputError("a and b must be in 1..10000 mm")
    if tolerance_value < 0 or tolerance_value >= min(a_value, b_value):
        raise InputError("tolerance must be nonnegative and less than min(a,b)")
    return _run("linkage", [str(len(points)), _wire(a_value),
                             _wire(b_value), _wire(tolerance_value)] +
                [item for point in points for item in (_wire(point[0]), _wire(point[1]))])


def _csv(path, header):
    if Path(path).stat().st_size > 16384:
        raise InputError("CSV must be at most 16 KiB")
    with open(path, newline="", encoding="utf-8-sig") as stream:
        records = [[cell.strip() for cell in line.split(",")] for line in stream.read().strip().splitlines()]
    if records and records[0] == header:
        records = records[1:]
    if not records:
        raise InputError("CSV contains no rows")
    return records


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    motion_parser = sub.add_parser("motion")
    motion_parser.add_argument("csv")
    motion_parser.add_argument("--holdout", default="2")
    linkage_parser = sub.add_parser("linkage")
    linkage_parser.add_argument("csv")
    linkage_parser.add_argument("--a", required=True)
    linkage_parser.add_argument("--b", required=True)
    linkage_parser.add_argument("--tolerance", default="0")
    args = parser.parse_args(argv)
    try:
        if args.command == "motion":
            result = motion(_csv(args.csv, ["time_s", "position_m"]), args.holdout)
        else:
            result = linkage(_csv(args.csv, ["x_mm", "y_mm"]), args.a, args.b, args.tolerance)
    except (InputError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"schema": "eshkol.motion/1" if args.command == "motion" else "eshkol.linkage/1", "status": "invalid", "error": str(exc)}, separators=(",", ":")))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
