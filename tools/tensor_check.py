"""Compare small, matched model snapshots with the native Eshkol kernel."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from typing import Any

HERE = Path(__file__).resolve().parent
START = '<script id="pair" type="application/json">'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(s, limit=80):
    require(isinstance(s, str) and 0 < len(s) <= limit and s == s.strip()
            and s.isascii() and s.isprintable(), "expected a short, trimmed printable ASCII name")
    return s


def numeric(n):
    # Beyond this range, adjacent integer literals may become the same double.
    require(type(n) is not int or abs(n) <= 9007199254740991,
            "integer outside the exact range -9007199254740991 to 9007199254740991")
    require(type(n) in (float, int) and (n == 0 or 1e-100 <= abs(n) <= 1e100),
            "expected a finite number, zero or magnitude 1e-100 through 1e100")
    return float(n)


def fields(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names.split()), "unexpected or missing fields")


def decode(path):
    def unique(items):
        require(len(items) == len(dict(items)), "duplicate field")
        return dict(items)

    def number(raw):
        x = float(raw)
        require(x != 0 or Decimal(raw).is_zero(), "number underflows binary64")
        return numeric(x)

    with Path(path).open("rb") as stream:
        raw = stream.read(1048577)
    require(len(raw) <= 1048576, "file exceeds 1 MiB")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique, parse_float=number,
                      parse_constant=lambda _: require(False, "non-finite number"))


def validate(doc):
    fields(doc, "schema label cases tensors")
    require(doc["schema"] == "eshkol.tensor-run/1", "expected eshkol.tensor-run/1")
    text(doc["label"], 100)
    cases, tensors = doc["cases"], doc["tensors"]
    require(isinstance(cases, list) and 1 <= len(cases) <= 64, "use 1 to 64 cases")
    require(len({text(name) for name in cases}) == len(cases), "duplicate case ID")
    require(isinstance(tensors, list) and 3 <= len(tensors) <= 16, "use 3 to 16 tensors")
    index, kinds, count = {}, set(), 0
    for t in tensors:
        fields(t, "name kind dtype shape values")
        name, kind = text(t["name"]), text(t["kind"])
        text(t["dtype"], 32)
        require(name not in index, "duplicate tensor name")
        require(kind in {"loss", "output", "gradient"} and (name == "loss") == (kind == "loss"),
                "use one tensor named loss, plus named outputs and gradients")
        shape = t["shape"]
        require(isinstance(shape, list) and 1 <= len(shape) <= 5 and shape[0] == len(cases)
                and all(type(n) in (int, float) and 1 <= n <= 4096 and int(n) == n for n in shape),
                f"{name}: expected a batch-first shape of rank 1 to 5")
        require(kind != "loss" or len(shape) == 1, "provide one loss per case")
        values = t["values"]
        require(isinstance(values, list) and len(values) == math.prod(shape), f"{name}: wrong element count")
        count += len(values)
        require(count <= 4096, "limit each snapshot to 4096 elements")
        for value in values:
            numeric(value)
        index[name] = t
        kinds.add(kind)
    require(len(kinds) == 3, "loss, output and gradient tensors are all required")
    return index


def exact_policy(reference):
    names = validate(reference)
    return {"schema": "eshkol.tensor-limits/1",
            "limits": {name: {"atol": 0, "rtol": 0} for name in names}}


def align(before, after, policy):
    a, b = validate(before), validate(after)
    require(before["cases"] == after["cases"], "case IDs and order must match exactly")
    require(set(a) == set(b), "tensor names differ")
    fields(policy, "schema limits")
    limits = policy["limits"]
    require(policy["schema"] == "eshkol.tensor-limits/1" and isinstance(limits, dict)
            and set(limits) == set(a), "supply a limit for each named tensor and no extras")
    for name, left in a.items():
        right = b[name]
        require(left["kind"] == right["kind"] and left["shape"] == right["shape"],
                f"{name}: shape or kind changed")
        fields(limits[name], "atol rtol")
        require(numeric(limits[name]["atol"]) >= 0 and 0 <= numeric(limits[name]["rtol"]) <= 1,
                f"{name}: use a nonnegative absolute limit and a relative fraction from 0 to 1")
    return a, b


def compile_engine(work):
    if work is not None:
        Path(work).mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(dir=work, prefix="tensor-check-")).resolve()
    source = temp / "tensor-check.esk"
    source.write_bytes((HERE / "src/tensor_input.esk").read_bytes() + b"\n" +
                       (HERE / "src/tensor_compare.esk").read_bytes())
    exe = temp / ("tensor-check.exe" if os.name == "nt" else "tensor-check")
    compiler = shutil.which("eshkol-run")
    require(compiler, "install eshkol-run or supply a trusted --engine path")
    build = subprocess.run([str(Path(compiler).resolve()), "-o", str(exe), str(source)],
                           capture_output=True, cwd=temp, timeout=240)
    require(build.returncode == 0 and exe.is_file(), f"native compilation failed, inspect {source}")
    return exe


def locate(shape, offset):
    indices = []
    for n in reversed(shape):
        offset, component = divmod(offset, int(n))
        indices.append(component)
    return indices[::-1]


def block(engine, a, b, limits):
    wire = [str(len(a)), str(float(limits["atol"])), str(float(limits["rtol"]))]
    wire.extend(str(float(x)) for pair in zip(a, b, strict=True) for x in pair)
    proc = subprocess.run([str(engine)], input=("\n".join(wire) + "\n").encode("ascii"),
                          capture_output=True, timeout=60)
    require(proc.returncode == 0, "native comparison failed")
    result = json.loads(proc.stdout)
    require(result["schema"] == "eshkol.tensor-block/1" and len(result.get("rows", [])) == len(a),
            "incomplete Eshkol response")
    for (left, right), row in zip(zip(a, b), result["rows"]):
        change, allowed, outside, flipped, lost = row
        require(math.isfinite(change) and math.isfinite(allowed) and min(change, allowed) >= 0
                and all(type(x) is int and x in (0, 1) for x in row[2:]), "unexpected kernel row")
        require(outside == int(change > allowed) and flipped == int(left * right < 0)
                and lost == int(left != 0 and right == 0), "inconsistent engine flags")
    return result["rows"]

def review(before, after, policy, *, engine=None, work=None) -> dict[str, Any]:
    a, b = align(before, after, policy)
    exe = Path(engine).resolve() if engine else compile_engine(work)
    result = []
    for name, left in a.items():
        right = b[name]
        limits = policy["limits"][name]
        baseline, candidate = left["values"], right["values"]
        rows = []
        for start in range(0, len(baseline), 64):
            chunk = block(exe, baseline[start:start+64], candidate[start:start+64], limits)
            for i, (delta, allowed, outside, flipped, lost) in enumerate(chunk, start):
                pos = locate(left["shape"], i)
                rows.append({"case": before["cases"][pos[0]], "index": pos,
                             "before": baseline[i], "after": candidate[i], "delta": delta,
                             "allowed": allowed, "outside": bool(outside),
                             "flipped": bool(flipped), "lost": bool(lost)})
        failed = [i for i, row in enumerate(rows) if row["outside"]]
        worst = max(failed, key=lambda i: rows[i]["delta"] - rows[i]["allowed"]) if failed else None
        result.append({"name": name, "kind": left["kind"], "shape": left["shape"],
                       "reference_dtype": left["dtype"], "candidate_dtype": right["dtype"],
                       "status": "review" if failed else "pass", "outside": len(failed),
                       "first": failed[0] if failed else None, "worst": worst,
                       "sign_changes": sum(r["flipped"] for r in rows),
                       "lost_to_zero": sum(r["lost"] for r in rows), "rows": rows})
    return {"schema": "eshkol.tensor-check/1", "status": "review" if any(t["outside"] for t in result) else "pass",
            "before": before["label"], "after": after["label"], "cases": before["cases"],
            "limits": policy["limits"], "tensors": result}


def write_report(path, page, before, after, policy, report):
    html = Path(page).read_text(encoding="utf-8")
    require(html.count(START) == 1, "expected Tensor.html from the offline kit")
    top, tail = html.split(START)
    _, end, rest = tail.partition("</script>")
    require(end, "incomplete report template")
    payload = json.dumps({"before": before, "after": after, "policy": policy, "expected": report},
                         allow_nan=False, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        f.write(top + START + payload + end + rest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("candidate", type=Path)
    limits = p.add_mutually_exclusive_group(required=True)
    limits.add_argument("--policy", type=Path, help="use the specified per-tensor limits")
    limits.add_argument("--exact", action="store_true", help="use zero absolute and relative tolerance")
    p.add_argument("--engine", type=Path, help="existing native tensor-check executable")
    p.add_argument("--work", type=Path, help="build directory for automatic compilation")
    p.add_argument("--html", type=Path, help="new offline report file with both runs")
    p.add_argument("--page", type=Path, default=HERE / "Tensor.html")
    args = p.parse_args()
    try:
        before, after = decode(args.reference), decode(args.candidate)
        policy = exact_policy(before) if args.exact else decode(args.policy)
        report = review(before, after, policy, engine=args.engine, work=args.work)
        if args.html:
            write_report(args.html, args.page, before, after, policy, report)
        print(json.dumps(report, allow_nan=False, separators=(",", ":")))
        return 1 if report["status"] == "review" else 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError, RecursionError,
            subprocess.SubprocessError) as exc:
        print(json.dumps({"schema": "eshkol.tensor-check/1", "status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
