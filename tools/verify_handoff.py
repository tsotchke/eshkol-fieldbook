"""Check an exported Forecast study with a separate native suite. Python 3.10+."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
from pathlib import Path
import subprocess
import sys


class Disagreement(Exception):
    """The two accounts of a measurement or calculation disagree."""


def read(folder: Path, name: str) -> str:
    path = folder / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected a regular file named {name}")
    with path.open("rb") as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise ValueError(f"{name} exceeds 64 KiB")
    return data.decode("utf-8-sig")


def decode(data):
    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError("duplicate JSON key")
        return d

    def reject(_):
        raise ValueError("nonfinite number")

    return json.loads(data, object_pairs_hook=unique, parse_constant=reject)


def compare(reported, expected, key="scores"):
    if isinstance(expected, dict):
        if not isinstance(reported, dict) or set(reported) != set(expected):
            raise Disagreement(f"{key} fields differ")
        for field in expected:
            compare(reported[field], expected[field], f"{key}.{field}")
    elif isinstance(expected, list):
        if not isinstance(reported, list) or len(reported) != len(expected):
            raise Disagreement(f"{key} length differs")
        for i, (actual, reference) in enumerate(zip(reported, expected)):
            compare(actual, reference, f"{key}[{i}]")
    elif type(expected) in (int, float):
        if type(reported) not in (int, float) or not math.isfinite(reported):
            raise Disagreement(f"{key} must be a finite number")
        # Time and observation values are inputs. Only round calculated outputs.
        if key.endswith((".target_time_s", ".observed_m")):
            equal = reported == expected
        else:
            equal = math.isclose(reported, expected, rel_tol=1e-9, abs_tol=1e-9)
        if not equal:
            raise Disagreement(f"{key} differs")
    elif type(reported) is not type(expected) or reported != expected:
        raise Disagreement(f"{key} differs")


def check(native: Path, folder: Path) -> dict:
    native, folder = native.resolve(), folder.resolve()
    if native == folder:
        raise ValueError("keep received files separate from your own native installation")
    names = ("plan.json", "observations.csv", "trace.csv", "scores.json")
    files = {name: read(folder, name) for name in names}

    def run(script, *args):
        # Use the receiver's installed callers. No program in the data folder is run.
        app = native / script
        if not app.is_file():
            raise ValueError(f"the installed suite lacks {script}")
        proc = subprocess.run(
            [sys.executable, "-B", str(app), *map(str, args)], cwd=native,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        if proc.returncode:
            raise ValueError(f"{script} exited {proc.returncode}. Check the inputs and native installation.")
        return decode(proc.stdout)

    plan = decode(files["plan.json"])
    advertised = decode(files["scores.json"])
    scored = run("prospective.py", "score", folder / "plan.json", folder / "observations.csv")
    compare(advertised, scored)
    project, rows = plan["project"], scored["rows"]
    trace = list(project["history"])
    for previous in project["rounds"][:-1]:
        obs = previous["observation"]
        trace.append([previous["offers"][int(obs["index"])][0], obs["value_m"]])
    train = len(trace)
    trace.extend([row["target_time_s"], row["observed_m"]] for row in rows)
    if len(trace) > 60:
        raise ValueError("Motion supports at most 60 readings including the held-out rows")
    table = list(csv.reader(io.StringIO(files["trace.csv"]), strict=True))
    if not table or table[0] != ["time_s", "position_m"]:
        raise ValueError("trace.csv needs the header time_s,position_m")
    if len(table) != 1 + len(trace):
        raise Disagreement("trace.csv row count differs")
    for number, (pair, text) in enumerate(zip(trace, table[1:]), 2):
        if len(text) != 2 or [float(v) for v in text] != pair:
            raise Disagreement(f"trace.csv line {number} differs")

    motion = run("runner.py", "motion", folder / "trace.csv", "--holdout", len(rows))
    if (motion["train"], motion["holdout"], len(motion["rows"])) != (train, len(rows), len(trace)):
        raise Disagreement("Motion used a different split")
    for i, row in enumerate(motion["rows"]):
        if row[:2] != trace[i]:
            raise Disagreement(f"Motion input {i} differs")
    for i, row in enumerate(rows):
        for col, key in [(2, "velocity"), (3, "acceleration")]:
            compare(motion["rows"][train + i][col], row["predicted_m"][key],
                    f"prediction[{i}].{key}")
    means = scored["mean_absolute_error_m"]
    compare(motion["linear_mae_m"], means["velocity"], "linear mean error")
    compare(motion["accelerated_mae_m"], means["acceleration"], "quadratic mean error")
    if any(read(folder, name) != data for name, data in files.items()):
        raise Disagreement("files changed during replay")
    return {"status": "reproduced", "training_rows": train,
            "scored_rows": len(rows), "mean_absolute_error_m": means}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="your own extracted native suite")
    parser.add_argument("folder", type=Path, help="directory with the four exported data files")
    args = parser.parse_args()
    try:
        result = check(args.native, args.folder)
    except Disagreement as exc:
        result, code = {"status": "disagreement", "reason": str(exc)}, 1
    except (ValueError, OverflowError, RecursionError, KeyError, IndexError, TypeError,
            csv.Error, OSError, subprocess.TimeoutExpired) as exc:
        result, code = {"status": "invalid", "reason": str(exc)}, 2
    else:
        code = 0
    print(json.dumps(result, allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
