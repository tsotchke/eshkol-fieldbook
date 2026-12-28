"""Build self-contained review and coasting applications from pinned Eshkol assets."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess

from build import VM_REVISION, ROOT, read


def between(source, first, end):
    start = source.index(first)
    return source[start:source.index(end, start)]


def quote(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=True).replace("<", r"\u003c")


def build(out, eshkol, review_only=False):
    out.mkdir(parents=True, exist_ok=True)

    def asset(suffix):
        return subprocess.check_output(["git", "-C", str(eshkol), "show",
                                        VM_REVISION + ":site/static/eshkol-vm" + suffix])

    vm = asset(".js").decode().replace("</script", "<\\/script")
    common = read("ui/lab-runtime.js")
    for marker, suffix in [("WASM", ".wasm"), ("MODULES", "-modules.js")]:
        common = common.replace("@@" + marker + "@@", base64.b64encode(asset(suffix)).decode())
    kernel = read("../src/compare.esk")
    comparison = read("../ui/compare.js.in")
    fixed = between(comparison, "function micro(", "function readTable(")
    fixed += between(comparison, "function sourceFor(", "function state(")
    reduce = between(read("../ui/repeats.js.in"), "function parseRaw(", "function rawNote(")
    examples = {name: read("examples/review/" + name + ".csv") for name in ("baseline", "defect", "control")}
    js = read("ui/change.js").replace("@@CASES@@", quote(examples))
    js = js.replace("@@FIXED@@", fixed).replace("@@REDUCE@@", reduce)

    def page(title, html, source, logic):
        markup = read("ui/" + html + ".html").replace("@@STYLE@@", read("ui/lab.css"))
        markup = markup.replace("@@LICENSE@@", read("../LICENSE").replace("-->", "-- >"))
        markup = markup.replace("@@LOGIC@@", logic)
        markup = markup.replace("@@COMMON@@", common.replace("@@KERNEL@@", quote(source)))
        if any(
            "@@" + k + "@@" in markup for k in ["COMMON", "KERNEL", "STYLE", "LOGIC", "CASES", "REDUCE", "FIXED"]):
            raise ValueError("unfilled template marker")
        (out / title).write_text(markup.replace("@@VM@@", vm), encoding="utf-8", newline="\n")
        print("Built", title, flush=True)

    page("Review.html", "change", kernel, js)
    (out / "compare.esk").write_text(kernel, encoding="utf-8", newline="\n")
    for name in ("review_change.py", "ml_review.py"):
        shutil.copyfile(ROOT / name, out / name)
    shutil.copyfile(ROOT.parent / "LICENSE", out / "LICENSE")
    shutil.copytree(ROOT / "examples/review", out / "examples", dirs_exist_ok=True)
    if not review_only:
        drag = "\n".join(read("src/" + file + ".esk") for file in ("motion-setup", "trajectory", "drag"))
        page("Coast.html", "coast", drag, read("ui/coast.js"))
        prelude = read("src/native.in").replace("@NAME@", "drag").replace("@PARAMETERS@", "(define holdout (take-number))")
        (out / "coast.esk").write_text(prelude + "\n" + drag, encoding="utf-8", newline="\n")
        shutil.copyfile(ROOT / "coast.py", out / "coast.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--eshkol", required=True, type=Path)
    parser.add_argument("--review-only", action="store_true")
    args = parser.parse_args()
    build(args.out.resolve(), args.eshkol.resolve(), args.review_only)
