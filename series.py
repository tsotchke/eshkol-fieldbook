"""Compare medians from two small, headered repeated-measurement CSV files."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import comparison

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20_000
SCHEMA = "fieldbook.series/1"


def _number(value: str) -> int:
    value = value.strip()
    if not value or not re.fullmatch(r"[+-]?(?:[0-9]{1,9}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})", value):
        raise ValueError("numeric fields must be finite decimal values with at most six fractional digits")
    return comparison.parse(value)


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    try:
        with Path(path).open("rb") as f:
            raw=f.read(MAX_BYTES+1)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    if len(raw) > MAX_BYTES:
        raise ValueError("CSV exceeds 2 MiB")
    if b'"' in raw or b"\x00" in raw:
        raise ValueError("CSV must be simple unquoted text")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8") from exc
    lines = text.splitlines()
    if not lines or len(lines) < 3:
        raise ValueError("CSV needs a header and at least two data rows")
    names = [x.strip() for x in lines[0].split(",")]
    if not (2 <= len(names) <= 64) or any(not x or len(x) > 100 for x in names) or len(set(names)) != len(names):
        raise ValueError("CSV header needs 2–64 distinct nonempty column names")
    if len(lines) - 1 > MAX_ROWS:
        raise ValueError("CSV exceeds 20,000 data rows")
    rows: list[dict[str, str]] = []
    for line_no, line in enumerate(lines[1:], 2):
        cells = [x.strip() for x in line.split(",")]
        if len(cells) != len(names):
            raise ValueError(f"wrong field count on line {line_no}")
        rows.append(dict(zip(names, cells)))
    return names, rows


def median_rows(names: list[str], rows: list[dict[str, str]], x: str, y: str) -> list[dict[str, object]]:
    if x == y or x not in names or y not in names:
        raise ValueError("x and y must name different CSV columns")
    groups: dict[int, dict[str, object]] = {}
    id_enabled = "iteration" in names and "iteration" not in (x, y)
    for line_no, row in enumerate(rows, 2):
        try:
            xv, yv = _number(row[x]), _number(row[y])
        except ValueError as exc:
            raise ValueError(f"line {line_no}: {exc}") from exc
        group = groups.setdefault(xv, {"values": [], "ids": set()})
        values = group["values"]
        assert isinstance(values, list)
        if id_enabled:
            ident = row["iteration"]
            ids = group["ids"]
            assert isinstance(ids, set)
            if not ident or ident in ids:
                raise ValueError(f"empty or duplicate iteration on line {line_no}")
            ids.add(ident)
        values.append(yv)
    if not 2 <= len(groups) <= 60:
        raise ValueError("x must contain 2–60 distinct groups")
    result = []
    for xv in sorted(groups):
        values = sorted(groups[xv]["values"])
        n = len(values)
        total = values[(n - 1) // 2] + values[n // 2]
        if total % 2:
            raise ValueError("median would require rounding; change units first")
        result.append({"x": xv, "median": total // 2, "count": n,
                       "ids": groups[xv]["ids"]})
    return result


def _table(rows: list[dict[str, object]]) -> list[list[str]]:
    return [[comparison.format_num(int(r["x"])), comparison.format_num(int(r["median"]))] for r in rows]


def compare_files(before: Path, after: Path, x: str, ys: list[str], atol: str = "0", rtol: str = "0") -> dict:
    names_a, raw_a = read_csv(before)
    names_b, raw_b = read_csv(after)
    if len(names_a) != len(names_b) or set(names_a) != set(names_b):
        raise ValueError("CSV headers must contain the same column names")
    if not ys:
        raise ValueError("at least one --y column is required")
    if len(set(ys)) != len(ys):
        raise ValueError("--y columns must be distinct")
    a = {y: median_rows(names_a, raw_a, x, y) for y in ys}
    b = {y: median_rows(names_b, raw_b, x, y) for y in ys}
    a_x = [r["x"] for r in a[ys[0]]]
    b_x = [r["x"] for r in b[ys[0]]]
    if a_x != b_x:
        raise ValueError("both runs need the same groups")
    for y in ys:
        if [r["x"] for r in a[y]] != a_x:
            raise ValueError("both runs need the same groups")
        for ra, rb in zip(a[y], b[y]):
            if ra["count"] != rb["count"]:
                raise ValueError(f"different repeat counts at x={comparison.format_num(int(ra['x']))}")
            if ra["ids"] and ra["ids"] != rb["ids"]:
                raise ValueError(f"different iteration IDs at x={comparison.format_num(int(ra['x']))}")
    aa, rr = comparison.parse(atol), comparison.parse(rtol)
    metrics = {}
    for y in ys:
        doc = comparison.compare([(r["x"], r["median"]) for r in a[y]],
                                 [(r["x"], r["median"]) for r in b[y]], aa, rr)
        metrics[y] = {"comparison": doc, "counts": [r["count"] for r in a[y]],
                      "before": _table(a[y]), "after": _table(b[y])}
    status = "review" if any(v["comparison"]["status"] == "review" for v in metrics.values()) else "pass"
    return {"schema": SCHEMA, "status": status, "x": x, "metrics": metrics}


# Small, stable names for callers embedding the adapter.
load_csv = read_csv
aggregate = median_rows
compare = compare_files


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--x", required=True)
    p.add_argument("--y", action="append", required=True)
    p.add_argument("--rtol", default="0")
    p.add_argument("--atol", default="0")
    args = p.parse_args(argv)
    try:
        doc = compare_files(args.before, args.after, args.x, args.y, args.atol, args.rtol)
        print(json.dumps(doc, allow_nan=False))
        return int(doc["status"] == "review")
    except (ValueError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"schema": SCHEMA, "status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
