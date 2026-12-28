"""Validated caller and replay CLI for the prospective forecast ledger."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path


class InputError(ValueError):
    pass


_HERE = Path(__file__).resolve().parent


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, float)):
        raise InputError(f"{name} must be a finite number")
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    if not value.is_finite():
        raise InputError(f"{name} must be a finite number")
    if value.copy_abs() >= Decimal("1000000"):
        raise InputError(f"{name} must have absolute value below 1000000")
    if not value:
        return Decimal(0)
    exponent = value.as_tuple().exponent
    if exponent < -6 and (exponent < -1024 or
            any(value.as_tuple().digits[exponent+6:])):
        raise InputError(f"{name} has at most six fractional places")
    return value


def _wire(value):
    return format(value, ".6f").rstrip("0").rstrip(".") or "0"


def _integer(value, name, low, high):
    value = _number(value, name)
    if value != value.to_integral_value() or not low <= value <= high:
        raise InputError(f"{name} must be an integer from {low} to {high}")
    return int(value)


def _pair(value, name):
    if not isinstance(value, list) or len(value) != 2:
        raise InputError(f"{name} must contain two numbers")
    return (_number(value[0], f"{name}[0]"), _number(value[1], f"{name}[1]"))


def _keys(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise InputError(f"{name} has unexpected or missing keys")


def _run(history, offers, tolerance, chosen, observed):
    executable = _HERE / "forecast"
    if os.name == "nt":
        executable = executable.with_suffix(".exe")
    if not executable.is_file():
        raise RuntimeError(f"kernel not found: {executable.name}")
    values = [str(len(history)), str(len(offers)), _wire(tolerance), str(chosen), _wire(observed)]
    values += [_wire(x) for row in history for x in row]
    values += [_wire(x) for row in offers for x in row]
    try:
        completed = subprocess.run([str(executable)], input="\n".join(values) + "\n",
                                   text=True, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"kernel execution failed: {exc}") from exc
    if completed.returncode != 0:
        raise RuntimeError(f"kernel exited with code {completed.returncode}")
    try:
        result = json.loads(completed.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise RuntimeError("kernel returned invalid JSON") from exc
    if (not isinstance(result, dict) or result.get("schema") != "eshkol.forecast/1"
            or result.get("status") != "ok" or not isinstance(result.get("choices"), list)):
        raise RuntimeError("incomplete or mismatched Eshkol result")
    return result


def _validate(document):
    _keys(document, ("schema", "question", "history", "rounds"), "project")
    if document["schema"] != "eshkol.experiment/1" or not isinstance(document["question"], str):
        raise InputError("schema must be eshkol.experiment/1 and question must be text")
    if not document["question"].strip() or len(document["question"])>600:
        raise InputError("question must have 1 to 600 characters")
    history_raw = document["history"]
    if not isinstance(history_raw, list) or not 4 <= len(history_raw) <= 60:
        raise InputError("history must contain 4..60 rows")
    history = [_pair(row, "history row") for row in history_raw]
    for left, right in zip(history, history[1:]):
        if not right[0] > left[0]:
            raise InputError("history times must be strictly increasing")
    rounds_raw = document["rounds"]
    if not isinstance(rounds_raw, list) or not 1 <= len(rounds_raw) <= 12:
        raise InputError("rounds must contain 1..12 rounds")
    rounds = []
    for round_no, raw in enumerate(rounds_raw):
        _keys(raw, ("offers", "tolerance_m", "observation"), f"round {round_no}")
        if len(history)>60:
            raise InputError("at most 60 observations may enter each fit")
        previous_time = history[-1][0]
        offers_raw = raw["offers"]
        if not isinstance(offers_raw, list) or not 1 <= len(offers_raw) <= 12:
            raise InputError("offers must contain 1..12 rows")
        offers = []
        for offer_no, offer in enumerate(offers_raw):
            time, cost = _pair(offer, "offer")
            if cost <= 0:
                raise InputError("offer costs must be positive")
            if not time > previous_time:
                raise InputError("offer times must be strictly increasing after history")
            previous_time = time
            offers.append((time, cost))
        tolerance = _number(raw["tolerance_m"], "tolerance_m")
        if tolerance < 0:
            raise InputError("tolerance_m must be nonnegative")
        observation = raw["observation"]
        if observation is None:
            if round_no != len(rounds_raw) - 1:
                raise InputError("only the last round may omit observation")
        else:
            _keys(observation, ("index", "value_m"), "observation")
            index = _integer(observation["index"], "observation index", 0, len(offers) - 1)
            observed = _number(observation["value_m"], "observation value")
            observation = (index, observed)
            history.append((offers[index][0], observed))
        rounds.append((offers, tolerance, observation))
    return history_raw, rounds


def replay(document):
    _, rounds = _validate(document)
    history = [_pair(row, "history row") for row in document["history"]]
    decoded = []
    for offers, tolerance, observation in rounds:
        if observation is None:
            chosen, observed = -1, Decimal(0)
        else:
            chosen, observed = observation
        result = _run(history, offers, tolerance, chosen, observed)
        decoded.append(result)
        if observation is not None:
            history.append((offers[chosen][0], observed))
    return {"schema": "eshkol.replay/1", "rounds": decoded}


def _load(path):
    try:
        def unique(pairs):
            if len(dict(pairs)) != len(pairs):
                raise InputError("duplicate field")
            return dict(pairs)
        with Path(path).open("rb") as src:
            raw=src.read(65537)
        if len(raw)>65536:
            raise InputError("project exceeds 64 KiB")
        return json.loads(raw.decode("utf-8-sig"),parse_float=Decimal,
                          parse_int=Decimal,object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid project: {exc}") from exc


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: forecast.py project.json", file=sys.stderr)
        return 2
    try:
        result = replay(_load(argv[0]))
    except (InputError, RuntimeError, OSError, ValueError) as exc:
        print(json.dumps({"schema": "eshkol.replay/1", "status": "invalid", "error": str(exc)},
                         separators=(",", ":")))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
