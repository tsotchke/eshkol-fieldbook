"""Python bridge for the Eshkol measured path-error kernel."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
from pathlib import Path

_DIR = Path(__file__).resolve().parent
_NUMBER = re.compile(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})\Z")
SCHEMA = "eshkol.measured/1"
STATUSES = {"pass", "review", "inconclusive", "invalid"}
ROW_STATUSES = {"pass", "review", "inconclusive"}


class InputError(ValueError):
    pass


def _number(value, name, nonnegative=False):
    if isinstance(value, bool):
        raise InputError(f"invalid {name}")
    text = value if isinstance(value, str) else str(value)
    if isinstance(value, float) and math.isfinite(value) and float(f"{value:.6f}") == value:
        text = f"{value:.6f}"
    if not _NUMBER.fullmatch(text):
        raise InputError(f"invalid {name}")
    number = float(text)
    if not math.isfinite(number) or abs(number) >= 1_000_000 or (nonnegative and number < 0):
        raise InputError(f"invalid {name}")
    return number


def _wire(value):
    return format(value, ".6f").rstrip("0").rstrip(".") or "0"


def _rows(rows):
    if isinstance(rows, (str, bytes)):
        raise InputError("rows must be a sequence")
    try:
        rows = list(rows)
    except TypeError as exc:
        raise InputError("rows must be a sequence") from exc
    if not 1 <= len(rows) <= 60:
        raise InputError("expected 1..60 rows")
    result = []
    for row in rows:
        if isinstance(row, (str, bytes)) or not isinstance(row,(list,tuple)) or len(row) != 4:
            raise InputError("each row must contain target-x,target-y,actual-x,actual-y")
        result.append(tuple(_number(v, "coordinate") for v in row))
    return result


def _run(values):
    executable = _DIR / "measured"
    if os.name == "nt":
        executable = executable.with_suffix(".exe")
    if not executable.is_file():
        raise RuntimeError(f"kernel not found: {executable.name}")
    try:
        completed = subprocess.run([str(executable)], input="\n".join(values) + "\n",
                                   text=True, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"kernel execution failed: {exc}") from exc
    try:
        result = json.loads(completed.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise RuntimeError("kernel returned invalid JSON") from exc
    if (not isinstance(result, dict) or result.get("schema") != SCHEMA
            or result.get("status") not in STATUSES or not isinstance(result.get("rows"), list)
            or len(result["rows"]) != int(values[0])):
        raise RuntimeError("incomplete or mismatched Eshkol result")
    if result["status"] == "invalid":
        raise InputError("kernel rejected the input")
    if completed.returncode != 0:
        raise RuntimeError("kernel exited with an unexpected code")
    if (not isinstance(result.get("worst"), int) or not isinstance(result.get("misses"), int)
            or not isinstance(result.get("uncertain"), int) or result["worst"] < 0
            or result["worst"] >= int(values[0]) or result["misses"] < 0 or result["uncertain"] < 0):
        raise RuntimeError("malformed summary fields")
    for index, row in enumerate(result["rows"]):
        if not isinstance(row, list) or len(row) != 8 or row[7] not in ROW_STATUSES:
            raise RuntimeError("malformed measurement row")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in row[:7]):
            raise RuntimeError("malformed measurement values")
        if row[:4] != [float(v) for v in values[3+index*4:7+index*4]]:
            raise RuntimeError("mismatched target or measurement")
        if not 0 <= row[5] <= row[4] <= row[6]:
            raise RuntimeError("inconsistent error interval")
    if result.get("limit_mm")!=float(values[1]) or result.get("uncertainty_mm")!=float(values[2]):
        raise RuntimeError("inconsistent acceptance limits")
    statuses = [row[7] for row in result["rows"]]
    expected = "review" if "review" in statuses else "inconclusive" if "inconclusive" in statuses else "pass"
    if (result["status"] != expected or result["misses"] != statuses.count("review")
            or result["uncertain"] != statuses.count("inconclusive")
            or result["rows"][result["worst"]][4] != max(row[4] for row in result["rows"])):
        raise RuntimeError("inconsistent measured-path summary")
    return result


def measured(rows, limit, uncertainty=0):
    points = _rows(rows)
    limit_value = _number(limit, "limit", nonnegative=True)
    uncertainty_value = _number(uncertainty, "uncertainty", nonnegative=True)
    wire = [str(len(points)), _wire(limit_value), _wire(uncertainty_value)]
    wire.extend(_wire(v) for row in points for v in row)
    return _run(wire)


def _csv(path):
    if Path(path).stat().st_size > 32768:
        raise InputError("CSV must be at most 32 KiB")
    with open(path, newline="", encoding="utf-8-sig") as stream:
        text = stream.read()
    if '"' in text or "\0" in text:
        raise InputError("CSV must be simple unquoted text")
    records = [[cell.strip() for cell in line.split(",")] for line in text.splitlines()]
    header = ["target_x_mm", "target_y_mm", "actual_x_mm", "actual_y_mm"]
    if records and records[0] == header:
        records = records[1:]
    if not records:
        raise InputError("CSV contains no rows")
    if any(len(row) != 4 for row in records):
        raise InputError("CSV rows must contain exactly four values")
    return records


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("trace")
    parser.add_argument("--limit", required=True)
    parser.add_argument("--uncertainty", default="0")
    args = parser.parse_args(argv)
    try:
        result = measured(_csv(args.trace), args.limit, args.uncertainty)
    except (InputError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"schema": SCHEMA, "status": "invalid", "error": str(exc)}, separators=(",", ":")))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    if result["status"] == "review":
        return 1
    if result["status"] == "inconclusive":
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
