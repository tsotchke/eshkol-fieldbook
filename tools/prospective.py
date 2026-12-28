"""Freeze and score future forecast plans; a local timestamp is not proof of public timing."""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import forecast


PLAN_SCHEMA = "eshkol.prospective-plan/1"
RESULT_SCHEMA = "eshkol.prospective-result/1"


class InputError(ValueError):
    pass


def _keys(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise InputError(f"{name} has unexpected or missing keys")


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise InputError(f"{name} must be numeric")
    if not math.isfinite(float(value)):
        raise InputError(f"{name} must be finite")


def _close(actual, expected, path=""):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            return False
        return all(_close(actual[key], value, f"{path}.{key}") for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            _close(a, e, f"{path}[{i}]") for i, (a, e) in enumerate(zip(actual, expected)))
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and math.isclose(
            float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9)
    return actual == expected


def _read_json(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise InputError("JSON exceeds 64 KiB")
        def unique(pairs):
            if len(dict(pairs)) != len(pairs):
                raise InputError("duplicate field")
            return dict(pairs)
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                          parse_constant=lambda value: (_ for _ in ()).throw(InputError("non-finite number")))
    except InputError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid JSON: {exc}") from exc


def _jsonable(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value


def freeze(project_path, plan_path):
    project = forecast._load(project_path)
    predictions = forecast.replay(project)
    if project["rounds"][-1]["observation"] is not None:
        raise InputError("project must end with an unobserved round")
    plan = {"schema": PLAN_SCHEMA, "created_utc": datetime.now(timezone.utc).isoformat(),
            "project": _jsonable(project), "predictions": _jsonable(predictions)}
    payload=(json.dumps(plan,separators=(",",":"),allow_nan=False,ensure_ascii=False)+"\n").encode("utf-8")
    if len(payload)>65536:
        raise InputError("plan exceeds 64 KiB")
    try:
        with Path(plan_path).open("xb") as stream:
            stream.write(payload)
    except FileExistsError as exc:
        raise InputError("refusing to overwrite plan") from exc
    return plan


def _offers(plan):
    project = plan["project"]
    final = project["rounds"][-1]
    if final["observation"] is not None:
        raise InputError("plan must end with an unobserved round")
    choices = plan["predictions"]["rounds"][-1].get("choices")
    if not isinstance(choices, list) or not choices:
        raise InputError("plan has no forecast offers")
    times = []
    for choice in choices:
        if not isinstance(choice, list) or len(choice) < 4:
            raise InputError("invalid stored forecast choice")
        _finite(choice[0], "offer time")
        times.append(Decimal(str(choice[0])))
    return final, choices, times


def _observations(path, times):
    try:
        if Path(path).stat().st_size>65536:
            raise InputError("CSV exceeds 64 KiB")
        with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise InputError(f"invalid observations CSV: {exc}") from exc
    if not rows or rows[0] != ["time_s", "position_m"]:
        raise InputError("CSV header must be time_s,position_m")
    if len(rows) - 1 != len(times):
        raise InputError("CSV must contain exactly all offered times")
    observations = []
    for index, row in enumerate(rows[1:]):
        if len(row) != 2:
            raise InputError("CSV rows must contain exactly two fields")
        if any(not re.fullmatch(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})",v.strip()) for v in row):
            raise InputError("use plain decimals with at most six fractional digits")
        time, value = (Decimal(v.strip()) for v in row)
        if time != times[index]:
            raise InputError("CSV times must exactly match offered times in order")
        observations.append((float(time), float(value)))
    return observations


def score(plan_path, observations_path):
    plan = _read_json(plan_path)
    _keys(plan, ("schema", "created_utc", "project", "predictions"), "plan")
    if plan["schema"] != PLAN_SCHEMA or not isinstance(plan["created_utc"], str):
        raise InputError("invalid prospective plan")
    when = datetime.fromisoformat(plan["created_utc"].replace("Z","+00:00"))
    if when.tzinfo is None or when.utcoffset()!=timezone.utc.utcoffset(when):
        raise InputError("plan must carry a UTC time")
    project = plan["project"]
    fresh = forecast.replay(project)
    if not _close(fresh, plan["predictions"]):
        raise InputError("stored predictions differ from fresh native results")
    final, choices, times = _offers(plan)
    if times != [Decimal(str(pair[0])) for pair in final["offers"]]:
        raise InputError("saved times differ from offered times")
    observations = _observations(observations_path, times)
    persistence = project["history"][-1][1]
    fit_history = [forecast._pair(row, "history row") for row in project["history"]]
    for round_doc in project["rounds"][:-1]:
        observation = round_doc["observation"]
        if observation is not None:
            persistence = observation["value_m"]
            offers = round_doc["offers"]
            fit_history.append(forecast._pair([offers[observation["index"]][0], observation["value_m"]],
                                              "observation"))
    _finite(persistence, "persistence")
    rows = []
    final_offers = [forecast._pair(row, "offer") for row in final["offers"]]
    for index, ((time, actual), choice) in enumerate(zip(observations, choices)):
        scored = forecast._run(fit_history, final_offers, forecast._number(final["tolerance_m"], "tolerance_m"),
                               index, forecast._number(actual, "observation"))
        if not _close(scored["choices"],choices):
            raise InputError("measurement changed predictions")
        native_score = scored.get("score")
        if not isinstance(native_score, dict):
            raise InputError("native forecast did not return a score")
        predicted = {"velocity": float(choice[2]), "acceleration": float(choice[3]), "last": float(persistence)}
        errors = {"velocity": float(native_score["linear_error_m"]),
                  "acceleration": float(native_score["accelerated_error_m"]),
                  "last": abs(predicted["last"] - actual)}
        rows.append({"target_time_s": time, "observed_m": actual, "predicted_m": predicted,
                     "absolute_error_m": errors, "within_limit": native_score["within_limit"]})
    means = {key: sum(row["absolute_error_m"][key] for row in rows) / len(rows)
             for key in ("velocity", "acceleration", "last")}
    return {"schema": RESULT_SCHEMA, "rows": rows, "mean_absolute_error_m": means}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) == 3 and args[0] == "freeze":
            freeze(args[1], args[2])
        elif len(args) == 3 and args[0] == "score":
            print(json.dumps(score(args[1], args[2]), separators=(",", ":"), allow_nan=False))
        else:
            raise InputError("usage: prospective.py freeze <project.json> <plan.json> | score <plan.json> <observations.csv>")
        return 0
    except (InputError, OSError, ValueError, RuntimeError, OverflowError) as exc:
        print(json.dumps({"schema": RESULT_SCHEMA, "status": "invalid", "error": str(exc)}, separators=(",", ":")))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
