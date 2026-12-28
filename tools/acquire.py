"""Record an ordered, finite position stream without sending device commands."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import subprocess
import os
from pathlib import Path
import re
import sys
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

CLOCK = {"s": 0, "ms": 3, "us": 6, "ns": 9}
LENGTH = {"m": 0, "cm": 2, "mm": 3, "um": 6}
QUANTUM = Decimal("0.000001")
NUMBER = re.compile(r"[+-]?(?:[0-9]{1,24}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})")
SCHEMA = "eshkol.capture/1"


def source(args):
    if args.serial:
        try:
            import serial
        except ImportError as exc:
            raise ValueError("install pyserial to use --serial") from exc
        return serial.Serial(port=args.serial, baudrate=args.baudrate, timeout=args.timeout)
    if args.input and args.input != "-":
        return open(args.input, "rb")
    return nullcontext(sys.stdin.buffer)


def line(handle, serial_mode):
    raw = handle.readline(4097)
    if not raw:
        raise ValueError("serial read timed out" if serial_mode else "input ended before --count records")
    if len(raw) > 4096:
        raise ValueError("line exceeds 4096 bytes")
    if serial_mode and not raw.endswith(b"\n"):
        raise ValueError("incomplete serial line, capture interrupted")
    fields = [v.strip() for v in raw.decode("utf-8").split(",")]
    if len(fields) != 2 or not all(NUMBER.fullmatch(v) for v in fields):
        raise ValueError("expected exactly two comma-separated decimal numbers")
    return fields


def fmt(value):
    return format(value, "f").rstrip("0").rstrip(".") if value else "0"


def convert(pair, origin, args, previous):
    if not isinstance(pair, list) or len(pair) != 2 or not all(
            type(v) is str and NUMBER.fullmatch(v) for v in pair):
        raise ValueError("invalid journal reading")
    with localcontext() as ctx:
        ctx.prec = 48
        x = (Decimal(pair[0]) - Decimal(origin)).scaleb(-CLOCK[args.time_unit])
        y = Decimal(pair[1]).scaleb(-LENGTH[args.position_unit])
        t = x.quantize(QUANTUM, rounding=ROUND_HALF_EVEN)
        m = y.quantize(QUANTUM, rounding=ROUND_HALF_EVEN)
        if max(abs(t), abs(m)) >= 1000000:
            raise ValueError("converted reading exceeds the allowed range")
        if previous is not None and t <= previous:
            raise ValueError("time went backwards or collided after rounding to microseconds")
        return t, m, (x != t or y != m)


def previous_rows(path, header):
    if not path:
        return []
    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or not raw.endswith(b"\n"):
        raise ValueError("oversized or incomplete journal")
    parts = raw.decode("utf-8").splitlines()
    if not parts or parts[0] != json.dumps(header, sort_keys=True):
        raise ValueError("journal count, units or schema changed")
    if len(parts) > header["count"] + 1:
        raise ValueError("too many readings in journal")
    data = []
    for i, record in enumerate(parts[1:]):
        pair = json.loads(record)
        if not isinstance(pair, list) or len(pair) != 3 or type(pair[0]) is not int or pair[0] != i:
            raise ValueError("invalid journal row order")
        data.append(pair[1:])
    return data


def persist(handle, row):
    handle.write(json.dumps(row, sort_keys=True) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def acquire(args):
    if not 4 <= args.count <= 60:
        raise ValueError("--count must be between 4 and 60")
    if not (0 < args.timeout <= 300 and 0 < args.baudrate <= 4000000):
        raise ValueError("invalid timeout or baud rate")
    destination = args.out
    if destination.exists():
        raise ValueError("output already exists")
    header = dict(schema=SCHEMA, count=args.count, time_unit=args.time_unit, position_unit=args.position_unit)
    saved = previous_rows(args.resume, header)
    if args.study:
        if __package__:
            from . import workshop
        else:
            import workshop
        model = workshop.load(args.study)
        if model["x_unit"] != "s" or model["y_unit"] != "m" or model["rows"]:
            raise ValueError("--study needs empty starting data with x in s and y in m")
    readings = []
    origin = None
    rounding = 0

    def accept(pair):
        nonlocal origin, rounding
        if origin is None:
            if len(pair) != 2 or not isinstance(pair[0], str) or not NUMBER.fullmatch(pair[0]):
                raise ValueError("bad initial time")
            origin = pair[0]
        t, y, rounded = convert(pair, origin, args, readings[-1][0] if readings else None)
        readings.append((t, y))
        rounding += int(rounded)

    for pair in saved:
        accept(pair)
    destination.parent.mkdir(exist_ok=True, parents=True)
    journal = Path(str(destination) + ".partial.jsonl")
    # A resumed capture uses a fresh file. The earlier journal is read only.
    with journal.open("x", encoding="ascii", newline="\n") as history:
        persist(history, header)
        for i, pair in enumerate(saved):
            persist(history, [i] + pair)
        if len(readings) < args.count:
            with source(args) as device:
                while len(readings) < args.count:
                    pair = line(device, bool(args.serial))
                    accept(pair)
                    persist(history, [len(readings) - 1] + pair)
                    t, y = readings[-1]
                    event = dict(index=len(readings)-1, time_s=float(t), position_m=float(y))
                    if args.study:
                        study = workshop.record(model, [(float(x), float(z)) for x, z in readings])
                        result = workshop.replay(study, work=args.work)
                        event["comparison"] = result["editions"][-1]["rows"][-1]
                    if args.events or args.study:
                        print(json.dumps(event, allow_nan=False), flush=True)
    with destination.open("x", encoding="ascii", newline="\n") as output:
        output.write("time_s,position_m\n")
        for t, y in readings:
            output.write(fmt(t) + "," + fmt(y) + "\n")
        output.flush()
        os.fsync(output.fileno())
    print(json.dumps(dict(status="ok", records=len(readings), resumed=len(saved), origin=origin,
                          rounded_rows=rounding, out=str(destination), journal=str(journal))), file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", required=True, type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--input", help="headerless file or - for stdin")
    mode.add_argument("--serial", help="a user-selected serial port")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--time-unit", choices=CLOCK, default="s")
    parser.add_argument("--position-unit", choices=LENGTH, default="m")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--events", action="store_true")
    parser.add_argument("--study", type=Path, help="compare each reading with an empty Workshop study")
    parser.add_argument("--work", type=Path)
    try:
        acquire(parser.parse_args())
        return 0
    except (OSError, ValueError, ImportError, RuntimeError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
