"""Assemble a portable offline page and the matching Eshkol model sources."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from build import ROOT, VM_REVISION, read


def build(out, eshkol):
    out.mkdir(parents=True, exist_ok=False)
    assets = "site/static/eshkol-vm"
    def asset(suffix):
        return subprocess.check_output(["git", "-C", str(eshkol), "show", f"{VM_REVISION}:{assets}{suffix}"])

    examples = ROOT / "examples/tensor"
    fixture = {name: json.loads((examples / (name + ".json")).read_bytes())
               for name in ("reference", "float32", "detached", "policy")}
    examples_source = read("../benchmarks/tensor_derivatives.esk")
    kernel = read("src/tensor_compare.esk")
    common = read("ui/lab-runtime.js")
    for name, suffix in (("WASM", ".wasm"), ("MODULES", "-modules.js")):
        common = common.replace("@@" + name + "@@", base64.b64encode(asset(suffix)).decode())
    page = read("ui/tensor.html").replace("@@STYLE@@", read("ui/lab.css"))
    page = page.replace("@@LOGIC@@", read("ui/tensor.js"))
    page = page.replace("@@LICENSE@@", read("../LICENSE").replace("-->", "-- >"))
    page = page.replace("@@COMMON@@", common.replace("@@KERNEL@@", json.dumps(kernel)))
    page = page.replace("@@SNAPSHOTS@@", json.dumps(fixture, allow_nan=False).replace("<", r"\u003c"))
    page = page.replace("@@DERIVATIVES@@", json.dumps(examples_source).replace("<", r"\u003c"))
    page = page.replace("@@VM@@", asset(".js").decode().replace("</script", "<\\/script"))
    (out / "Tensor.html").write_text(page, encoding="utf-8", newline="\n")
    source = read("src/tensor_input.esk") + "\n" + kernel
    (out / "tensor-check.esk").write_text(source, encoding="utf-8", newline="\n")
    for name in ("tensor_check.py", "tensor_export.py"):
        shutil.copyfile(ROOT / name, out / name)
    (out / "src").mkdir()
    for name in ("tensor_input.esk", "tensor_compare.esk"):
        shutil.copyfile(ROOT / "src" / name, out / "src" / name)
    shutil.copytree(examples, out / "examples")
    shutil.copyfile(ROOT.parent / "benchmarks/tensor_derivatives.esk", out / "pontius.esk")
    shutil.copyfile(ROOT.parent / "LICENSE", out / "LICENSE")
    print("Built", out.name, hashlib.sha256((out / "Tensor.html").read_bytes()).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--eshkol", type=Path, required=True)
    args = cli.parse_args()
    build(args.out.resolve(), args.eshkol.resolve())
