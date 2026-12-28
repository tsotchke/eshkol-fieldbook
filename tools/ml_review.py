"""Paired ML benchmark review, delegated to the native Fieldbook series scorer.

The Python layer validates that the six tables are aligned, then asks the
published native ``series.py`` to make every numeric decision.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SCHEMA = "fieldbook.ml_review/1"
FILES = (("loss", "loss"), ("outputs", "outputs"), ("gradients", "gradients"))


def _read(path: Path) -> tuple[list[str], list[dict[str, str]], list[str]]:
    try:
        if path.stat().st_size > 2*1024*1024:
            raise ValueError(f"{path.name}: exceeds 2 MiB")
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ValueError(f"cannot read {path.name}: {exc}") from exc
    if len(rows) > 61:
        raise ValueError("use at most 60 paired samples")
    if len(rows) < 3:
        raise ValueError(f"{path.name}: CSV needs a header and at least two rows")
    header = [cell.strip() for cell in rows[0]]
    if len(header) < 2 or len(set(header)) != len(header) or any(not x for x in header):
        raise ValueError(f"{path.name}: invalid or duplicate header")
    if "x" not in header:
        raise ValueError(f"{path.name}: missing x column")
    out: list[dict[str, str]] = []
    coords: list[str] = []
    seen: set[Decimal] = set()
    for line_no, cells in enumerate(rows[1:], 2):
        if len(cells) != len(header):
            raise ValueError(f"{path.name}: wrong field count on line {line_no}")
        row = {key: value.strip() for key, value in zip(header, cells)}
        nums: list[Decimal] = []
        for key in header:
            try:
                number = Decimal(row[key])
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(f"{path.name}: non-numeric {key} on line {line_no}") from exc
            if not number.is_finite():
                raise ValueError(f"{path.name}: non-finite {key} on line {line_no}")
            nums.append(number)
        x = nums[header.index("x")]
        if x in seen:
            raise ValueError(f"{path.name}: duplicate coordinate {row['x']!r}")
        seen.add(x)
        coords.append(row["x"])
        out.append(row)
    return header, out, coords


def _offending(metric: dict[str, Any], coordinates: list[str]) -> list[dict[str, Any]]:
    # The native rows are sorted by x, even when the paired source files are not.
    by_x = {Decimal(x): x for x in coordinates}
    comparison = metric["comparison"]
    rows = comparison["rows"]
    if len(rows) != len(coordinates) or comparison["scale"] != 1000000:
        raise ValueError("native sample count or scale mismatch")
    result = []
    for i, (x, _, _, delta, limit) in enumerate(rows):
        key = Decimal(x) / 1000000
        if key not in by_x:
            raise ValueError("native coordinate mismatch")
        if abs(delta) > limit:
            result.append({"index": i, "coordinate": by_x[key]})
    if len(result) != comparison["outside"]:
        raise ValueError("native violation count mismatch")
    return result


def review(native: Path | str, before: Path | str, after: Path | str,
           atol: str = "0.000001", rtol: str = "0") -> dict[str, Any]:
    """Review two prefixes (for example ``float64`` and ``float32``).

    Use absolute prefixes or paths relative to the current directory. The returned document is JSON-serializable and preserves each
    native series report for HTML/table renderers.
    """
    root = Path(native).resolve()
    before, after = Path(before), Path(after)
    def path(prefix: Path, suffix: str) -> Path:
        return prefix.resolve().with_name(prefix.name + "_" + suffix + ".csv")

    try:
        series = root / "series.py"
        if not series.is_file():
            raise ValueError("native installation is missing series.py")
        tables: dict[str, tuple[Path, Path, list[str], list[str]]] = {}
        common: list[Decimal] | None = None
        coordinates: list[str] | None = None
        for kind, suffix in FILES:
            pa, pb = path(before, suffix), path(after, suffix)
            ha, ra, ca = _read(pa)
            hb, rb, cb = _read(pb)
            if ha != hb:
                raise ValueError(f"{kind}: before/after headers differ")
            da = [Decimal(row["x"]) for row in ra]
            db = [Decimal(row["x"]) for row in rb]
            if da != db:
                raise ValueError(f"{kind}: before/after coordinates differ")
            if common is None:
                common, coordinates = da, ca
            elif da != common:
                raise ValueError(f"{kind}: coordinates differ from the other tables")
            tables[kind] = (pa, pb, ha, ca)
        assert coordinates is not None
        reports: dict[str, Any] = {}
        for kind, (pa, pb, header, _) in tables.items():
            ys = [name for name in header if name != "x"]
            proc = subprocess.run(
                [sys.executable, "-B", str(series), str(pa), str(pb), "--x", "x",
                 *sum((["--y", y] for y in ys), []), "--atol", str(atol), "--rtol", str(rtol)],
                cwd=root, capture_output=True, text=True, timeout=120)
            try:
                report = json.loads(proc.stdout)
            except (json.JSONDecodeError, TypeError) as exc:
                raise ValueError(f"native series returned invalid JSON for {kind}") from exc
            if (proc.returncode not in (0, 1) or not isinstance(report, dict)
                    or report.get("status") != ("pass", "review")[proc.returncode]
                    or report.get("schema") != "fieldbook.series/1"
                    or set(report.get("metrics", {})) != set(ys)):
                if not isinstance(report, dict):
                    raise ValueError(f"invalid {kind} result")
                raise ValueError(report.get("error", f"native series rejected {kind}"))
            offending: list[dict[str, Any]] = []
            for metric in report.get("metrics", {}).values():
                for item in _offending(metric, coordinates):
                    if item not in offending:
                        offending.append(item)
            report["offending_coordinates"] = offending
            reports[kind] = report
        status = "review" if any(report.get("status") == "review" for report in reports.values()) else "pass"
        return {"schema": SCHEMA, "status": status, "before": str(before), "after": str(after),
                "atol": str(atol), "rtol": str(rtol), "coordinates": coordinates,
                "metrics": reports}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        return {"schema": SCHEMA, "status": "invalid", "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--atol", default="0.000001")
    parser.add_argument("--rtol", default="0")
    parser.add_argument("--out", type=Path, help="new directory for offline report and Eshkol checks")
    parser.add_argument("--page", type=Path, help="Review.html from the kit")
    args = parser.parse_args(argv)
    doc = review(args.native, args.before, args.after, args.atol, args.rtol)
    if args.out and doc["status"] != "invalid":
        try:
            from review_change import write_review
            channels = {f"{kind}.{key}": metric for kind, bundle in doc["metrics"].items()
                        for key, metric in bundle["metrics"].items()}
            if not 1 <= len(channels) <= 16:
                raise ValueError("the offline report supports at most 16 channels")
            write_review({"schema": "fieldbook.series/1", "status": doc["status"],
                          "x": "x", "metrics": channels}, args.out, args.page)
        except (OSError, ValueError, ImportError, KeyError, TypeError) as exc:
            doc = {"schema": SCHEMA, "status": "invalid", "error": str(exc)}
    print(json.dumps(doc, allow_nan=False, sort_keys=True))
    return {"pass": 0, "review": 1, "invalid": 2}[doc["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
