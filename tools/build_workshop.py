"""Build offline Workshop and Stock pages from the same model sources as the SDK."""
import argparse
import base64
import json
import shutil
import subprocess
from pathlib import Path

from build import ROOT, VM_REVISION, read
from build_lab import between, quote
import workshop


def build(out, eshkol):
    out.mkdir(exist_ok=True, parents=True)

    def asset(suffix):
        return subprocess.check_output(["git", "-C", str(eshkol), "show",
                                        VM_REVISION + ":site/static/eshkol-vm" + suffix])

    vm = asset(".js").decode().replace("</script", "<\\/script")
    runtime = read("ui/lab-runtime.js")
    for key, suffix in (("WASM", ".wasm"), ("MODULES", "-modules.js")):
        runtime = runtime.replace("@@" + key + "@@", base64.b64encode(asset(suffix)).decode())
    library = {p.stem: workshop.load(p) for p in sorted((ROOT / "library").glob("*.json"))}
    for title in ["Workshop", "Stock"]:
        name = title.lower()
        page = read("ui/" + name + ".html")
        script = read("ui/" + name + ".js")
        if name == "workshop":
            script = script.replace("@@LIBRARY@@", quote(library))
        if name == "stock":
            dxf = between(read("ui/app.html"), "function profiles(", "el('source').onclick")
            script = script.replace("@@DXF@@", dxf)
        kernel = read("src/" + name + ".esk")
        page = page.replace("@@STYLE@@", read("ui/lab.css"))
        page = page.replace("@@LICENSE@@", read("../LICENSE").replace("-->", "-- >"))
        page = page.replace("@@LOGIC@@", script)
        page = page.replace("@@COMMON@@", runtime.replace("@@KERNEL@@", quote(kernel)))
        (out / (title + ".html")).write_text(page.replace("@@VM@@", vm), encoding="utf-8", newline="\n")
        print("Built", title, flush=True)
    for name in ("workshop.py", "acquire.py", "stock.py", "instrument.py", "discovery.py", "workshop_agent.py"):
        shutil.copyfile(ROOT / name, out / name)
    for name in ("stock.esk", "workshop.esk"):
        (out / "src").mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "src" / name, out / "src" / name)
    (out / "library").mkdir(exist_ok=True)
    for name in library:
        shutil.copyfile(ROOT / "library" / (name + ".json"), out / "library" / (name + ".json"))
    for n in ("__init__.py", "pyproject.toml"):
        shutil.copyfile(ROOT / "workshop_package" / n, out / n)
    shutil.copyfile(ROOT.parent / "LICENSE", out / "LICENSE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--eshkol", type=Path, required=True)
    args = parser.parse_args()
    build(args.out.resolve(), args.eshkol.resolve())
