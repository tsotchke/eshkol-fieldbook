"""Replay a Fieldbook baseline against a sequence of reviewed revisions."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import comparison


SCHEMA = "fieldbook.review/1"
RESULT_SCHEMA = "fieldbook.review-result/1"
MAX_BYTES = 128 * 1024
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class InputError(ValueError):
    pass


def _strict(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate field")
        result[key] = value
    return result


def _load_document(path):
    try:
        with Path(path).open('rb') as stream:
            raw = stream.read(MAX_BYTES+1)
        if len(raw) > MAX_BYTES:
            raise InputError("JSON exceeds 128 KiB")
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_strict)
    except InputError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid JSON: {exc}") from exc


def _text(value, name, limit):
    if not isinstance(value, str) or not value.strip() or value.strip()!=value or not value.isprintable() or len(value) > limit:
        raise InputError(f"{name} must be nonempty printable text of at most {limit} characters")
    return value


def _day(value, name, previous):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise InputError(f"{name} must be YYYY-MM-DD")
    try:
        current = date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"{name} is not a real date") from exc
    if not 1900 <= current.year <= 9999 or (previous is not None and current < previous):
        raise InputError(f"{name} must be nondecreasing and in 1900..9999")
    return current


def _values(value, name):
    if not isinstance(value, list):
        raise InputError(f"{name} must be an array")
    for row in value:
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(cell, str) for cell in row):
            raise InputError(f"{name} must contain decimal-string pairs")
    try:
        return comparison.pairs(value)
    except (TypeError, ValueError) as exc:
        raise InputError(f"invalid {name}: {exc}") from exc


def _tolerance(value, name):
    if not isinstance(value, str):
        raise InputError(f"{name} must be a decimal string")
    try:
        return comparison.parse(value)
    except ValueError as exc:
        raise InputError(f"invalid {name}: {exc}") from exc


def _keys(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise InputError(f"{name} has unexpected or missing keys")


def replay(doc):
    if len(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf-8'))>MAX_BYTES:
        raise InputError("JSON exceeds 128 KiB")
    _keys(doc, ("schema", "title", "x_unit", "y_unit", "baseline", "revisions"), "review")
    if doc["schema"] != SCHEMA:
        raise InputError("schema must be fieldbook.review/1")
    _text(doc["title"], "title", 100)
    _text(doc["x_unit"], "x_unit", 32)
    _text(doc["y_unit"], "y_unit", 32)
    baseline = doc["baseline"]
    _keys(baseline, ("name", "date", "values"), "baseline")
    _text(baseline["name"], "baseline name", 60)
    previous_day = _day(baseline["date"], "baseline date", None)
    reference = _values(baseline["values"], "baseline values")
    revisions = doc["revisions"]
    if not isinstance(revisions, list) or not 1 <= len(revisions) <= 24:
        raise InputError("revisions must contain 1..24 entries")
    names = {baseline["name"]}
    parsed = []
    for index, revision in enumerate(revisions):
        _keys(revision, ("name", "date", "values", "atol", "rtol", "reason"), f"revision {index}")
        name = _text(revision["name"], "revision name", 60)
        if name in names:
            raise InputError("revision names must be unique")
        names.add(name)
        previous_day = _day(revision["date"], "revision date", previous_day)
        values = _values(revision["values"], "revision values")
        atol = _tolerance(revision["atol"], "atol")
        rtol = _tolerance(revision["rtol"], "rtol")
        if atol < 0 or not 0 <= rtol <= comparison.SCALE:
            raise InputError("Use nonnegative limits with relative fraction at most 1.")
        if [x for x,_ in values]!=[x for x,_ in reference]:
            raise InputError("Match every baseline x value.")
        _text(revision["reason"], "reason", 240)
        parsed.append((name, values, atol, rtol))

    output = []
    previous = None
    for revision, (name, values, atol, rtol) in zip(revisions, parsed, strict=True):
        try:
            current = comparison.compare(reference, values, atol, rtol)
            previous_rule = (comparison.compare(reference, values, previous[2], previous[3])["status"]
                             if previous is not None else None)
            previous_data = (comparison.compare(reference, previous[1], atol, rtol)["status"]
                             if previous is not None else None)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            raise InputError(str(exc)) from exc
        output.append({"name": name, "date": revision["date"],
                       "comparison": current, "previous_rule": previous_rule,
                       "previous_data": previous_data})
        previous = (name, values, atol, rtol)
    return {"schema": RESULT_SCHEMA, "status": output[-1]["comparison"]["status"], "revisions": output}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: review.py file.json", file=sys.stderr)
        return 2
    try:
        result = replay(_load_document(args[0]))
    except (InputError, OSError, ValueError) as exc:
        print(json.dumps({"schema": RESULT_SCHEMA, "status": "invalid", "error": str(exc)}, separators=(",", ":")))
        return 2
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    return 1 if result["status"] == "review" else 0


if __name__ == "__main__":
    raise SystemExit(main())
