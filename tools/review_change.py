"""Generate an offline numerical review and rerunnable Eshkol checks from two CSVs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
START = '<script id="review-data" type="application/json">'
COMMENT = """;; Allowed change = atol + rtol * abs(baseline).
;; atol is in millionths of the reading unit. rtol is in parts per million.
;; For example, 20000 and 10000 mean 0.02 plus 1 percent.
"""


def decimal(n):
    return f"{n // 1000000}.{n % 1000000:06d}".rstrip("0").rstrip(".")


def thresholds(path):
    with path.open("rb") as handle:
        raw = handle.read(4097)
    if len(raw) > 4096:
        raise ValueError("policy exceeds 4096 bytes")
    code = re.sub(r";[^\r\n]*", "", raw.decode("utf-8-sig"))
    pattern = r"\s*\(\s*define\s+atol\s+([0-9]{1,15})\s*\)\s*\(\s*define\s+rtol\s+([0-9]{1,7})\s*\)\s*"
    match = re.fullmatch(pattern, code)
    if not match or int(match[2]) > 1000000:
        raise ValueError("use just two integer definitions, atol followed by rtol (0 to 1000000)")
    return decimal(int(match[1])), decimal(int(match[2]))


def compare(native, before, after, x, channels, atol, rtol):
    if not 1 <= len(channels) <= 16:
        raise ValueError("choose 1 to 16 channels")
    script = native.resolve() / "series.py"
    if not script.is_file():
        raise ValueError("point --native at your extracted native suite containing series.py")
    args = [sys.executable, "-B", str(script), str(before.resolve()), str(after.resolve()),
            "--x", x, "--atol", atol, "--rtol", rtol]
    for name in channels:
        args.extend(["--y", name])
    p = subprocess.run(args, capture_output=True, cwd=script.parent, timeout=240)
    if p.returncode not in (0, 1, 2) or not p.stdout:
        raise ValueError("native suite unavailable or failed")
    result = json.loads(p.stdout)
    if p.returncode == 2:
        raise ValueError(result.get("error", "invalid comparison"))
    if (result.get("schema") != "fieldbook.series/1" or result.get("status") != ("pass", "review")[p.returncode]
            or set(result.get("metrics", {})) != set(channels)):
        raise ValueError("unrecognized series response")
    return result


def policy(comparison):
    return COMMENT + f"(define atol {comparison['atol']})\n(define rtol {comparison['rtol']})\n"


def program(comparison, kernel):
    columns = ("x-ref", "y-ref", "x-new", "y-new")
    vectors = []
    for name, index in zip(columns, (0, 1, 0, 2)):
        values = [row[index] for row in comparison["rows"]]
        if not all(type(v) is int and abs(v) < 10**15 for v in values):
            raise ValueError("invalid fixed-point measurement")
        vectors.append(f"(define {name} (vector {' '.join(map(str, values))}))")
    return policy(comparison) + "(define enforce? #t)\n" + "\n".join(vectors) + "\n" + kernel


def write_review(report, out, page=None):
    """Assemble all files before creating the new directory. Never replace a run."""
    page = page or HERE / "Review.html"
    if not page.is_file():
        raise ValueError("use the offline review kit, or supply --page /path/to/Review.html")
    html = page.read_text(encoding="utf-8")
    if html.count(START) != 1:
        raise ValueError("expected the Review.html template")
    kernel_file = HERE / "compare.esk"
    if not kernel_file.is_file():
        kernel_file = HERE.parent / "src" / "compare.esk"
    kernel = kernel_file.read_text(encoding="utf-8")
    doc = json.dumps(report, allow_nan=False, separators=(",", ":"), ensure_ascii=True)
    before, rest = html.split(START)
    _, end, after = rest.partition("</script>")
    if not end:
        raise ValueError("incomplete report template")
    rendered = before + START + doc.replace("<", r"\u003c") + end + after
    metrics = report["metrics"]
    outputs = {"review.html": rendered, "review.json": doc + "\n",
               "policy.esk": policy(next(iter(metrics.values()))["comparison"])}
    for i, channel in enumerate(metrics.values(), 1):
        outputs[f"check-{i:02}.esk"] = program(channel["comparison"], kernel)
    out.mkdir()
    for name, content in outputs.items():
        with (out / name).open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--x", required=True)
    parser.add_argument("--y", action="append", required=True)
    parser.add_argument("--atol")
    parser.add_argument("--rtol")
    parser.add_argument("--rule", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--page", type=Path)
    args = parser.parse_args()
    try:
        if args.rule and (args.atol is not None or args.rtol is not None):
            raise ValueError("use --rule or explicit tolerances")
        a, r = thresholds(args.rule) if args.rule else (
            "0" if args.atol is None else args.atol, "0" if args.rtol is None else args.rtol)
        result = compare(args.native, args.before, args.after, args.x, args.y, a, r)
        write_review(result, args.out, args.page)
        summary = {name: {k: v["comparison"][k] for k in ("outside", "status", "first", "worst")}
                   for name, v in result["metrics"].items()}
        print(json.dumps(dict(status=result["status"], report=str(args.out / "review.html"), channels=summary)))
        return int(result["status"] == "review")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
