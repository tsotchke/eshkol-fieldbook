"""Append-only, resumable checks against a saved Fieldbook baseline."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import comparison

SCHEMA = "fieldbook.stream/1"
MAX_CSV = 2 * 1024 * 1024
DECIMAL = re.compile(r"[+-]?(?:[0-9]{1,9}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})")


def _num(value: str) -> int:
    value = value.strip()
    if not DECIMAL.fullmatch(value):
        raise ValueError("values must be finite decimal strings with at most six fractional digits")
    return comparison.parse(value)


def _rule_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_rows(path: Path) -> list[tuple[int, int]]:
    with path.open("rb") as f:
        data = f.read(MAX_CSV+1)
    if len(data) > MAX_CSV:
        raise ValueError("readings file exceeds 2 MiB")
    if b'"' in data or b"\0" in data:
        raise ValueError("readings must be simple unquoted CSV")
    text = data.decode("utf-8-sig")
    rows = []
    for line_no, line in enumerate(text.splitlines(), 1):
        cells = [v.strip() for v in line.split(",")]
        if len(cells) != 2:
            raise ValueError(f"line {line_no} must contain x,y")
        rows.append((_num(cells[0]), _num(cells[1])))
    if not rows:
        raise ValueError("readings file is empty")
    return rows


def _canonical(obj: dict) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def _journal(path: Path, expected: list[tuple[int, int]], rule_hash: str) -> tuple[list[tuple[int, int]], bytes]:
    if not path.exists():
        return [], b""
    data = path.read_bytes()
    if not data:
        return [], b""
    rows: list[tuple[int, int]] = []
    prev = ""
    for no, raw in enumerate(data.splitlines(keepends=True), 1):
        if not raw.endswith(b"\n"):
            raise ValueError("incomplete journal line")
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid journal line {no}") from exc
        if not isinstance(obj, dict) or raw != _canonical(obj) or set(obj) != {"schema", "rule", "seq", "prev", "rows", "digest"}:
            raise ValueError("tampered journal fields")
        if obj["schema"] != SCHEMA or obj["rule"] != rule_hash or obj["seq"] != no - 1 or obj["prev"] != prev:
            raise ValueError("tampered or wrong-rule journal")
        unsigned = {k: obj[k] for k in ("schema", "rule", "seq", "prev", "rows")}
        if obj["digest"] != hashlib.sha256(_canonical(unsigned)).hexdigest():
            raise ValueError("tampered journal digest")
        batch = obj["rows"]
        if not isinstance(batch, list) or not batch:
            raise ValueError("journal batch is empty")
        for pair in batch:
            if not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(v, str) for v in pair):
                raise ValueError("invalid journal row")
            rows.append((_num(pair[0]), _num(pair[1])))
        if len(rows) > len(expected) or [x for x, _ in rows] != [x for x, _ in expected[:len(rows)]]:
            raise ValueError("journal contains duplicate, out-of-order, or unexpected readings")
        prev = hashlib.sha256(raw).hexdigest()
    return rows, data


class _JournalLock:
    """Use a separate file so Windows can read the journal while holding a lock."""
    def __init__(self, path: Path):
        self.path=path.with_name(path.name+".lock")

    def __enter__(self):
        self.handle=self.path.open("a+b")
        try:
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError, ImportError) as exc:
            self.handle.close()
            raise ValueError("journal is busy or locking is unavailable") from exc
        return self

    def __exit__(self,*_):
        self.handle.close()


def run(rule: Path, readings: Path | None, journal: Path) -> tuple[dict, int]:
    if journal.resolve() in {rule.resolve(),readings.resolve() if readings else None}:
        raise ValueError("journal must be a different file")
    if rule.stat().st_size>8192:
        raise ValueError("baseline exceeds 8192 bytes")
    rh = _rule_hash(rule)
    ref, atol, rtol = comparison.load_baseline(rule)
    if rh!=_rule_hash(rule):
        raise ValueError("baseline changed")
    journal.parent.mkdir(parents=True, exist_ok=True)
    with _JournalLock(journal):
        if journal.exists() and journal.stat().st_size > 65536:
            raise ValueError("journal exceeds 64 KiB")
        before = journal.read_bytes() if journal.exists() else b""
        done, original = _journal(journal, ref, rh)
        if before != original:
            raise ValueError("journal changed during validation")
        if readings is not None:
            new = _read_rows(readings)
            if len(done) + len(new) > len(ref) or [x for x, _ in new] != [x for x, _ in ref[len(done):len(done) + len(new)]]:
                raise ValueError("readings must continue the baseline x sequence exactly")
            obj = {"schema": SCHEMA, "rule": rh, "seq": len(original.splitlines()),
                   "prev": hashlib.sha256(original.splitlines(keepends=True)[-1]).hexdigest() if original else "",
                   "rows": [[comparison.format_num(x), comparison.format_num(y)] for x, y in new]}
            obj["digest"] = hashlib.sha256(_canonical(obj)).hexdigest()
            payload = _canonical(obj)
            with journal.open("ab") as stream:
                stream.write(payload)
                stream.flush(); os.fsync(stream.fileno())
            done.extend(new)
        if len(done) < len(ref):
            return {"schema": SCHEMA, "status": "pending", "received": len(done), "total": len(ref)}, 3
        doc = comparison.compare(ref, done, atol, rtol)
        doc = {"schema": SCHEMA, "status": doc["status"], "received": len(done), "total": len(ref), "comparison": doc}
        return doc, int(doc["status"] == "review")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rule", type=Path)
    p.add_argument("readings", type=Path, nargs="?")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--status", action="store_true")
    args = p.parse_args(argv)
    try:
        if not args.status and args.readings is None:
            raise ValueError("provide a readings file or --status")
        if args.status and args.readings is not None:
            raise ValueError("--status does not take a readings filename")
        doc, code = run(args.rule, None if args.status else args.readings, args.journal)
        print(json.dumps(doc, allow_nan=False))
        return code
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps({"schema": SCHEMA, "status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
