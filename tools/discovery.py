"""Cost-limited experiment replay for a finite table of hidden readings."""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

if __package__:
    from . import workshop
else:
    import workshop


def discover(study, budget, *, available=(), work=None):
    """Return a new study. Reveal a value only when its chosen probe is affordable."""
    workshop.validate(study)
    workshop.scalar(budget)
    workshop.require(budget >= 0, "budget must be nonnegative")
    remaining = Decimal(str(budget))
    history = []
    values = dict(available)
    workshop.require(len(values) == len(available), "a probe can have only one available reading")
    for x, y in values.items():
        workshop.scalar(x)
        workshop.scalar(y)
    while True:
        last = workshop.replay(study, work=work)["editions"][-1]
        a_ok = not any(r[6] & 1 for r in last["rows"])
        b_ok = not any(r[6] & 2 for r in last["rows"])
        selected = None
        if not (a_ok and b_ok):
            status = "only_a" if a_ok else "only_b" if b_ok else "revise"
            break
        if len(study["rows"]) == 60:
            status = "full"
            break
        positive = [r for r in last["choices"] if r[4] > 0]
        if not positive:
            status = "unresolved"
            break
        feasible = [r for r in positive if Decimal(str(r[1])) <= remaining]
        if not feasible:
            status = "budget"
            break
        x, cost, a, b, score = max(feasible, key=lambda r: r[4])
        selected = dict(x=x, cost=cost, predicted_a=a, predicted_b=b, score=score)
        if x not in values:
            status = "measure"
            break
        observed = values[x]
        remaining -= Decimal(str(cost))
        study = workshop.record(study, [(x, observed)])
        history.append({**selected, "observed": observed})
    return {"schema": "eshkol.discovery/1", "status": status, "next": selected,
            "remaining": float(remaining), "steps": history, "study": study}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--available", type=Path, help="retrospective x,y replay table")
    parser.add_argument("--save", type=Path, help="save the resulting data-only project")
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    try:
        data = workshop.load(args.study)
        if args.available:
            with args.available.open("rb") as stream:
                header = stream.readline(4097).decode("utf-8-sig").strip()
            if header == "time_s,position_m":
                workshop.require((data["x_unit"], data["y_unit"]) == ("s", "m"), "unit mismatch")
        available = workshop.read_csv(args.available) if args.available else []
        result = discover(data, args.budget, available=available, work=args.work)
        if args.save:
            workshop.write(args.save, json.dumps(result["study"], indent=2) + "\n")
        print(json.dumps(result, allow_nan=False))
    except (ValueError, OSError, RuntimeError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
