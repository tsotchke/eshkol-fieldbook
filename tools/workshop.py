"""Portable Eshkol model editions, prediction planning and paired validation."""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SCHEMA = "eshkol.workshop/1"
SYMBOLS = {"+": "add", "-": "sub", "*": "mul", "/": "div",
           "sqrt": "sqrt", "abs": "abs", "exp": "exp", "sin": "sin",
           "cos": "cos", "log": "log"}
NUM = re.compile(r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(value):
    require(type(value) in (float, int) and abs(value) < 1000000 and round(value, 6) == value,
            "use finite values below one million in magnitude with at most six decimal places")
    return format(value, ".6f")


def parse(text):
    """Translate a small arithmetic grammar to the guarded Eshkol helpers."""
    require(isinstance(text, str) and 0 < len(text) <= 320 and text.isascii(),
            "use 1 to 320 ASCII characters per formula")
    tokens = re.findall(r"[()]|[^\s()]+", text)
    i = 0

    def take():
        nonlocal i
        require(i < len(tokens), "incomplete equation")
        i += 1
        return tokens[i - 1]

    def expression(depth):
        require(depth <= 12, "equation nesting exceeds 12")
        t = take()
        if t == "x":
            return t
        if NUM.fullmatch(t):
            return scalar(float(t))
        require(t == "(", "expected x, a number or a supported operation")
        op = take()
        require(op in SYMBOLS, "unknown arithmetic operation")
        args = [expression(depth + 1) for _ in range(2 if op in ("+", "-", "*", "/") else 1)]
        require(take() == ")", "wrong number of arguments or missing parenthesis")
        return "(w-" + SYMBOLS[op] + " " + " ".join(args) + ")"

    result = expression(0)
    require(i == len(tokens), "only one equation is allowed")
    return result


def keys(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names.split()), "missing or extra project fields")


def label(text, n):
    require(isinstance(text, str) and 0 < len(text.strip()) and len(text) <= n
            and all(ch.isprintable() for ch in text), "invalid label or instructions")


def pairs(data, maximum):
    require(isinstance(data, list) and len(data) <= maximum, f"use at most {maximum} rows")
    for row in data:
        require(isinstance(row, list) and len(row) == 2, "expected two columns")
        for v in row:
            scalar(v)


def validate(project):
    keys(project, "schema title x_unit y_unit rows editions")
    require(project["schema"] == SCHEMA, "unknown project schema")
    label(project["title"], 250)
    for key in ("x_unit", "y_unit"):
        label(project[key], 24)
    pairs(project["rows"], 60)
    editions = project["editions"]
    require(isinstance(editions, list) and 1 <= len(editions) <= 8, "use 1 to 8 editions")
    previous = 0
    for item in editions:
        keys(item, "a b reason limit offers start")
        parse(item["a"])
        parse(item["b"])
        label(item["reason"], 240)
        scalar(item["limit"])
        require(item["limit"] >= 0, "the error limit must be nonnegative")
        pairs(item["offers"], 12)
        require(item["offers"] and all(c > 0 for _, c in item["offers"])
                and len(set(x for x, _ in item["offers"])) == len(item["offers"]),
                "offer distinct coordinates and positive costs")
        require(type(item["start"]) is int and previous <= item["start"] <= len(project["rows"]),
                "invalid edition boundary")
        previous = item["start"]
    return project


def loads(text):
    def unique(items):
        require(len(dict(items)) == len(items), "duplicate JSON field")
        return dict(items)

    require(len(text.encode("utf8")) <= 65536, "study exceeds 64 KiB")
    return validate(json.loads(text, object_pairs_hook=unique))


def load(path):
    with Path(path).open("rb") as f:
        raw = f.read(65537)
    require(len(raw) <= 65536, "study exceeds 64 KiB")
    return loads(raw.decode("utf-8-sig"))


def record(project, readings):
    """Return an extended copy. Preserve every prior edition and observation."""
    result = copy.deepcopy(validate(project))
    result["rows"].extend([list(r) for r in readings])
    return validate(result)


def amend(project, *, a, b, limit, offers, reason):
    result = copy.deepcopy(validate(project))
    result["editions"].append(dict(a=a, b=b, limit=limit, offers=[list(v) for v in offers],
                                   reason=reason, start=len(result["rows"])))
    return validate(result)


def program(project, edition=-1):
    validate(project)
    item = project["editions"][edition]
    rows = project["rows"]
    offers = item["offers"]
    template = HERE / "workshop.esk"
    if not template.exists():
        template = HERE / "src/workshop.esk"

    def vector(name, values):
        body = " ".join(scalar(v) for v in values)
        return f"(define {name} (vector {body or '0.0'}))"

    formulas = "\n".join(f"(define (model-{k} x) {parse(item[k])})" for k in ("a", "b"))
    return "\n".join([
        vector("coords", [x for x, _ in rows + offers]),
        vector("actual", [y for _, y in rows]),
        vector("prices", [p for _, p in offers]),
        f"(define recorded {len(rows)})",
        f"(define allowance {scalar(item['limit'])})",
        f"(define held-start {project['editions'][-1]['start']})",
        template.read_text(encoding="utf8").replace(";; @EQUATIONS@", formulas),
    ])

def replay(project, *, work=None, executable="eshkol-run"):
    """Run every edition against exactly the same later readings."""
    validate(project)
    if work is not None:
        Path(work).mkdir(exist_ok=True, parents=True)
    directory = Path(tempfile.mkdtemp(dir=work, prefix="workshop-")).resolve()
    runner = shutil.which(str(executable))
    require(runner, "install eshkol-run or pass the path to the executable")
    runner = str(Path(runner).resolve())
    outputs = []
    for i, ed in enumerate(project["editions"]):
        f = directory / f"edition-{i+1}.esk"
        f.write_text(program(project, i), encoding="utf-8")
        try:
            done = subprocess.run([runner, "-r", str(f)], stdin=subprocess.DEVNULL,
                                  capture_output=True, cwd=directory, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"edition {i+1} timed out after 180 seconds. Source retained at {f}") from exc
        require(done.returncode == 0, "Eshkol runtime error on edition " + str(i+1))
        reply = json.loads(done.stdout)
        require(reply.get("schema") == "eshkol.workshop-score/1" and reply.get("status") == "ok",
                f"edition {i+1}: undefined or out-of-range result, check all readings and offers")
        require(len(reply["rows"]) == len(project["rows"])
                and len(reply["choices"]) == len(ed["offers"]), "incomplete engine result")
        for source, dest in [(project["rows"], reply["rows"]), (ed["offers"], reply["choices"])]:
            require(all(a == r[:2] and all(math.isfinite(v) for v in r) for a, r in zip(source, dest)),
                    "engine row mismatch")
        outputs.append(reply)
    return {"schema": "eshkol.workshop-results/1", "start": project["editions"][-1]["start"],
            "editions": outputs}


def read_csv(path, units=None):
    with Path(path).open("rb") as f:
        raw = f.read(65537)
    require(len(raw) <= 65536, "data exceeds 64 KiB")
    rows = list(csv.reader(raw.decode("utf-8-sig").splitlines(), strict=True))
    require(len(rows) >= 2 and rows[0] in (["x", "y"], ["time_s", "position_m"]),
            "use x,y or time_s,position_m and at least one row")
    if rows[0] == ["time_s", "position_m"] and units is not None:
        require(tuple(units) == ("s", "m"), "time_s,position_m requires s and m")
    require(all(len(pair) == 2 and all(NUM.fullmatch(v.strip()) for v in pair) for pair in rows[1:]),
            "expected plain decimal pairs")
    return [[float(v) for v in pair] for pair in rows[1:]]


def publish(project, target, template=HERE / "Workshop.html"):
    """Make a self-contained lesson using the installed Workshop template."""
    html = Path(template).read_text(encoding="utf-8")
    tag = '<script id="incoming" type="application/json">'
    require(html.count(tag) == 1, "expected a Workshop page")
    prefix, rest = html.split(tag)
    _, end, tail = rest.partition("</script>")
    require(end, "incomplete template")
    data = json.dumps(validate(project), ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    write(target, prefix + tag + data + end + tail)


def write(path, text):
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv=None):
    app = argparse.ArgumentParser(description=__doc__)
    app.add_argument("study", type=Path)
    app.add_argument("--work", type=Path, help="where to keep generated source")
    app.add_argument("--append", type=Path, help="CSV of new readings")
    app.add_argument("--save", type=Path, help="fresh JSON destination for extended study")
    app.add_argument("--source", type=Path, help="save latest executable .esk")
    app.add_argument("--lesson", type=Path, help="save an offline HTML lesson")
    app.add_argument("--template", type=Path, default=HERE / "Workshop.html")
    args = app.parse_args(argv)
    try:
        project = load(args.study)
        if args.append:
            require(args.save, "--append requires a fresh --save destination")
            project = record(project, read_csv(args.append, (project["x_unit"], project["y_unit"])))
        result = replay(project, work=args.work)
        if args.source:
            write(args.source, program(project))
        if args.lesson:
            publish(project, args.lesson, template=args.template)
        if args.save:
            write(args.save, json.dumps(project, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(result, allow_nan=False))
        return 0
    except (ValueError, OSError, RuntimeError, csv.Error, RecursionError, subprocess.SubprocessError, KeyError,
            AttributeError, TypeError, OverflowError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
