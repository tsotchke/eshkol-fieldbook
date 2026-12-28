"""Run the released Gradient check on the local runner. Only the native kit is fetched."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

RELEASE = "https://github.com/tsotchke/eshkol-fieldbook/releases/download/gradient-check-v0.1.1/"
SHA256 = {
    "linux-arm64": "e85885c5c4efcdac29568203af95aed7c73ddd73c0fa739ed8304b66bcc8c1cb",
    "linux-x64": "6b4c4469a4291f5996197af3296d81969ce3a3dc45136e0a02999e7abe642c42",
    "macos-arm64": "21d9f9848af0b709220b5b9098d6150f89ce0ee72bbf6423e5501e969c89db99",
    "macos-x64": "4aae3fc9e125a4cd0d1da494ad32192d0a2471590a493184c5a919d46f4e2d67",
    "windows-arm64": "5f0a43d2bb06035c983c14e1b0fda09ccd766cf5509f546e9e637a552a7152a6",
    "windows-x64": "34b643e3a21af8aae38b1b1b51f14d37ebff17c6ba2de1ef98036a3fa023c8fe"
}


def install(work):
    system = {"Darwin": "macos", "Windows": "windows", "Linux": "linux"}.get(platform.system())
    cpu = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64",
           "aarch64": "arm64"}.get(platform.machine().lower())
    target = f"{system}-{cpu}"
    if target not in SHA256:
        raise ValueError("Use a supported x64 or ARM64 runner.")
    windows = system == "windows"
    engine = "tensor-check.exe" if windows else "tensor-check"
    archive = "Gradient-check-" + target + (".zip" if windows else ".tar.gz")
    local = work / archive
    print(f"Checking the published {target} kit", flush=True)
    with urlopen(RELEASE + archive, timeout=90) as response:
        data = response.read(32 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != SHA256[target]:
        raise ValueError("Downloaded kit failed the pinned SHA-256 check.")
    local.write_bytes(data)
    files = [engine, "tensor_check.py", "Tensor.html"]
    if target == "linux-x64":
        files += ["bin/tensor-check", "lib/libblas.so.3", "lib/BLAS-LICENSE"]
    with (zipfile.ZipFile(local) if windows else tarfile.open(local, "r:gz")) as package:
        for name in files:
            dest = work / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(package.read(name) if windows else package.extractfile(name).read())
            if dest.name == "tensor-check":
                dest.chmod(0o755)
    return work / engine


def output(status, outside=None):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        print("status=" + status, file=f)
        if outside is not None:
            print(f"outside={outside}", file=f)


def main():
    if sys.version_info < (3, 10):
        raise ValueError("Set up Python 3.10 or newer before this step.")
    policy = os.environ.get("CHECK_POLICY", "")
    mode = os.environ.get("CHECK_EXACT", "false").lower()
    if mode not in ("true", "false") or bool(policy) == (mode == "true"):
        raise ValueError("Supply one policy file or choose exact mode.")
    args = []
    for key in ["CHECK_REFERENCE", "CHECK_CANDIDATE"] + (["CHECK_POLICY"] if policy else []):
        if not os.environ.get(key) or not Path(os.environ[key]).is_file():
            raise ValueError(f"Missing {key[6:].lower()} file.")
        if key == "CHECK_POLICY":
            args.append("--policy")
        args.append(str(Path(os.environ[key]).resolve()))
    if not policy:
        args.append("--exact")
    work = Path(tempfile.mkdtemp(dir=os.environ["RUNNER_TEMP"], prefix="gradient-check-")).resolve()
    engine = install(work)
    args.extend(["--engine", str(engine)])
    run = subprocess.run([sys.executable, "-I", str(work / "tensor_check.py"), *args],
                         cwd=work, capture_output=True, timeout=240)
    result = json.loads(run.stdout)
    if run.returncode not in (0, 1) or result.get("status") != ("pass", "review")[run.returncode]:
        # Keep potentially private case IDs and tensor names out of CI logs.
        raise ValueError("Invalid snapshot or limits. Run the same comparison locally for details.")
    outside = sum(t["outside"] for t in result["tensors"])
    total = sum(len(t["rows"]) for t in result["tensors"])
    print(f"{result['status']}. {outside} of {total} values outside limits.")
    output(result["status"], outside)
    return run.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, tarfile.TarError, zipfile.BadZipFile,
            subprocess.SubprocessError) as exc:
        output("invalid")
        print(str(exc) if type(exc) is ValueError else f"Check failed ({type(exc).__name__}).",
              file=sys.stderr)
        sys.exit(2)
