"""Convert a delimited instrument export to the CSV used by Motion and Forecast."""
from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
NUM_RE = re.compile(r"[+-]?(?:[0-9]{1,24}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})")
UNITS = {"s": 0, "ms": 3, "us": 6, "ns": 9}
POS_UNITS = {"m": 0, "cm": 2, "mm": 3, "um": 6}
SEPS = {"comma": ",", "tab": "\t", "semicolon": ";"}
QUANTUM = Decimal("0.000001")


class InputError(ValueError):
    pass


def read_file(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit or b"\0" in raw:
        raise InputError(f"expected a nonempty file up to {limit} bytes without NULs")
    return raw.decode("utf-8-sig")


def _parse_line(line, sep, number):
    """Require one record per physical line and reject stray quotes."""
    out, i = [], 0
    while True:
        if line.startswith('"', i):
            i += 1
            parts = []
            while True:
                end = line.find('"', i)
                if end < 0:
                    raise InputError(f"unterminated quote on line {number}")
                parts.append(line[i:end])
                i = end + 1
                if not line.startswith('"', i):
                    break
                parts.append('"')
                i += 1
            if i < len(line) and line[i] != sep:
                raise InputError(f"malformed quoted field on line {number}")
            value = "".join(parts)
        else:
            end = line.find(sep, i)
            end = len(line) if end < 0 else end
            value = line[i:end]
            if '"' in value:
                raise InputError(f"quote in unquoted field on line {number}")
            i = end
        out.append(value.strip())
        if len(out) > 64:
            raise InputError("use at most 64 columns")
        if i == len(line):
            return out
        i += 1


def _number(value, name, row):
    if not NUM_RE.fullmatch(value):
        raise InputError(f"invalid decimal for {name} in data row {row}")
    return Decimal(value)


def _wire(value):
    return format(value, "f").rstrip("0").rstrip(".") if value else "0"


def convert(path, time_name, position_name, time_unit, position_unit,
            separator="comma", start=1, count=10):
    if time_unit not in UNITS or position_unit not in POS_UNITS or separator not in SEPS:
        raise InputError("invalid unit or separator")
    if type(count) is not int or type(start) is not int or not 4 <= count <= 60 or start < 1:
        raise InputError("start at row 1 or later and use 4 to 60 readings")
    text = read_file(path, MAX_BYTES).replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n")
    if not 1 <= text.count("\n") <= 50000:
        raise InputError("use a header and at most 50,000 data rows")
    lines = iter(text.split("\n"))
    sep = SEPS[separator]
    header = _parse_line(next(lines), sep, 1)
    if len(header) < 2 or any(not h or len(h) > 100 for h in header) or len(set(header)) != len(header):
        raise InputError("use distinct nonempty column names of up to 100 characters")
    if time_name == position_name or time_name not in header or position_name not in header:
        raise InputError("choose two different columns present in this file")
    ti, pi = header.index(time_name), header.index(position_name)
    output = ["time_s,position_m"]
    rounded_times = rounded_positions = 0
    previous = None
    with localcontext() as ctx:
        # Preserve a signed 24-digit clock and its 12 fractional places until
        # after subtracting the selected origin, including any carry.
        ctx.prec = 48
        for row, line in enumerate(lines, 1):
            fields = _parse_line(line, sep, row + 1)
            if len(fields) != len(header):
                raise InputError(f"wrong number of columns on line {row + 1}")
            if not start <= row < start + count:
                continue
            clock = _number(fields[ti], "time", row)
            length = _number(fields[pi], "position", row)
            if row == start:
                zero, origin = clock, fields[ti]
            seconds = (clock - zero).scaleb(-UNITS[time_unit])
            metres = length.scaleb(-POS_UNITS[position_unit])
            t = seconds.quantize(QUANTUM, rounding=ROUND_HALF_EVEN)
            y = metres.quantize(QUANTUM, rounding=ROUND_HALF_EVEN)
            if max(abs(t), abs(y)) >= 1000000:
                raise InputError(f"converted value out of range in data row {row}")
            if previous is not None and t <= previous:
                raise InputError(f"time must increase after rounding in data row {row}")
            rounded_times += t != seconds
            rounded_positions += y != metres
            output.append(f"{_wire(t)},{_wire(y)}")
            previous = t
    if len(output) != count + 1:
        raise InputError("selected rows out of range")
    return "\n".join(output) + "\n", {
        "start": start, "count": count, "time_origin": origin,
        "rounded_times": rounded_times, "rounded_positions": rounded_positions,
    }


def read_settings(path):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise InputError("duplicate settings key")
        return dict(pairs)

    v = json.loads(read_file(path, 4096), object_pairs_hook=unique)
    keys = "schema separator time position time_unit position_unit start count reserved tolerance_m"
    if not isinstance(v, dict) or set(v) != set(keys.split()) or v["schema"] != "eshkol.instrument-map/1":
        raise InputError("expected eshkol.instrument-map/1")
    for key in ("separator", "time", "position", "time_unit", "position_unit"):
        if not isinstance(v[key], str):
            raise InputError(f"invalid {key}")
    tol, n = v["tolerance_m"], v["reserved"]
    if (type(tol) not in (int, float) or not 0 <= tol < 1000000 or round(tol, 6) != tol
            or type(n) is not int or type(v["count"]) is not int or not 1 <= n <= min(12, v["count"] - 4)):
        raise InputError("invalid tolerance or holdout")
    return v


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("file")
    parser.add_argument("--settings", help="settings JSON saved by the browser")
    parser.add_argument("--time")
    parser.add_argument("--position")
    parser.add_argument("--time-unit", choices=UNITS)
    parser.add_argument("--position-unit", choices=POS_UNITS)
    parser.add_argument("--separator", choices=SEPS)
    parser.add_argument("--start", type=int)
    parser.add_argument("--count", type=int)
    try:
        args = vars(parser.parse_args(argv))
        path, settings = args.pop("file"), args.pop("settings")
        if settings is not None:
            if any(value is not None for value in args.values()):
                raise InputError("use either --settings or explicit column and unit options")
            args = read_settings(settings)
        elif any(args[k] is None for k in ("time", "position", "time_unit", "position_unit", "count")):
            raise InputError("supply --time, --position, --time-unit, --position-unit and --count")
        out, meta = convert(path, args["time"], args["position"], args["time_unit"], args["position_unit"],
                            "comma" if args["separator"] is None else args["separator"], 1 if args["start"] is None else args["start"], args["count"])
        if settings:
            meta.update(reserved=args["reserved"], tolerance_m=args["tolerance_m"])
    except (OSError, ValueError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(out.encode("ascii"))
    print(json.dumps(meta), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
