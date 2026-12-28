"""Select the shortest robust pair of stock pivot lengths via Eshkol."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MAX_COORD = 1_000_000.0


class InputError(ValueError):
    pass


def number(value: str, name: str) -> float:
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})", value.strip()):
        raise InputError(f"use up to six decimal places for {name}")
    try:
        result = float(value.strip())
    except (AttributeError, ValueError) as exc:
        raise InputError(f"invalid {name}") from exc
    if not math.isfinite(result):
        raise InputError(f"invalid {name}")
    return result


def wire(value: float) -> str:
    return format(value, ".6f")


def read_targets(path: Path) -> list[tuple[float, float]]:
    if path.stat().st_size > 16384:
        raise InputError("CSV must be at most 16 KiB")
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.reader(stream))
    if rows and [cell.strip().lower() for cell in rows[0]] in ((["x_mm", "y_mm"]), (["x", "y"])):
        rows = rows[1:]
    if not 1 <= len(rows) <= 60:
        raise InputError("expected 1..60 target rows")
    result = []
    for row in rows:
        if len(row) != 2:
            raise InputError("each target row must contain x and y")
        x, y = number(row[0], "x_mm"), number(row[1], "y_mm")
        if abs(x) >= MAX_COORD or abs(y) >= MAX_COORD:
            raise InputError("target coordinates must be below 1000000 mm")
        result.append((x, y))
    return result


def parse_lengths(text: str) -> list[float]:
    parts = text.split(",")
    if not 1 <= len(parts) <= 24 or any(not p.strip() for p in parts):
        raise InputError("lengths must contain 1..24 values")
    values = [number(part, "length") for part in parts]
    if any(v < 1 or v > 10000 for v in values):
        raise InputError("lengths must be in 1..10000 mm")
    if any(not right > left for left, right in zip(values, values[1:])):
        raise InputError("lengths must be sorted and unique")
    return values


def source_for(targets: list[tuple[float, float]], lengths: list[float], error: float) -> str:
    if not lengths or not (0 <= error < min(lengths)):
        raise InputError("tolerance must be smaller than the shortest pivot length")
    xs = " ".join(wire(x) for x, _ in targets)
    ys = " ".join(wire(y) for _, y in targets)
    ls = " ".join(wire(v) for v in lengths)
    return (f"(define xs (vector {xs}))\n(define ys (vector {ys}))\n"
            f"(define lengths (vector {ls}))\n(define err {wire(error)})\n" +
            (Path(__file__).resolve().parent / "src" / "stock.esk").read_text(encoding="utf-8"))


def run(targets: list[tuple[float, float]], lengths: list[float], error: float,
        work: Path | None = None) -> dict:
    if error < 0 or error >= 10000:
        raise InputError("error must be in 0..10000 mm")
    text = source_for(targets, lengths, error)
    if work is not None:
        work.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(dir=work, prefix="stock-")).resolve()
    source = directory / "stock-input.esk"
    source.write_text(text, encoding="utf-8")
    executable = shutil.which("eshkol-run")
    if not executable:
        raise InputError("install eshkol-run to run the native model")
    completed = subprocess.run([str(Path(executable).resolve()), "-r", str(source)], cwd=directory,
                               stdin=subprocess.DEVNULL, text=True, capture_output=True,
                               timeout=180, check=True)
    doc = json.loads(completed.stdout)
    if (doc.get("schema") != "eshkol.stock/1" or doc.get("status") not in ("feasible", "infeasible")
            or doc["pair_count"] != len(lengths) * (len(lengths)+1) // 2
            or doc["a_mm"] not in lengths or doc["b_mm"] not in lengths
            or not (0 <= doc["limiting_index"] < len(targets))
            or not math.isfinite(doc["margin_mm"])):
        raise ValueError("invalid Eshkol response")
    return doc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("targets")
    parser.add_argument("--lengths", required=True)
    parser.add_argument("--error", default="0")
    parser.add_argument("--export", type=Path)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args(argv)
    try:
        targets = read_targets(Path(args.targets))
        lengths = parse_lengths(args.lengths)
        error = number(args.error, "error")
        if error < 0 or error >= 10000:
            raise InputError("error must be in 0..10000 mm")
        result = run(targets, lengths, error, args.work)
        if args.export:
            with args.export.open("x", encoding="utf-8") as out:
                out.write(source_for(targets, lengths, error))
        print(json.dumps(result, allow_nan=False))
        return 0 if result["status"] == "feasible" else 1
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, csv.Error) as exc:
        print(json.dumps({"schema": "eshkol.stock/1", "status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
