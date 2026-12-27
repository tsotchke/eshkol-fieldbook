"""Inspect binaries, archive the build, then execute the restored package."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile


def cpu(path):
    with path.open("rb") as f:
        h = f.read(64)
        if h.startswith(b"\x7fELF\x02\x01"):
            return "linux-" + {62:"x64",183:"arm64"}[struct.unpack_from("<H",h,18)[0]]
        if h[:4] == b"\xcf\xfa\xed\xfe":
            return "macos-" + {0x01000007:"x64",0x0100000c:"arm64"}[struct.unpack_from("<I",h,4)[0]]
        if h[:2] == b"MZ":
            f.seek(struct.unpack_from("<I",h,60)[0])
            if f.read(4) == b"PE\x00\x00":
                return "windows-" + {0x8664:"x64",0xaa64:"arm64"}[struct.unpack("<H",f.read(2))[0]]
    raise ValueError(f"Unrecognized executable format for {path}")


def verify(root,target):
    for name in ("fieldbook-engine","fieldbook-compare"):
        exe = root/(name+(".exe" if os.name=="nt" else ""))
        actual = cpu(exe)
        if actual != target:
            raise RuntimeError(f"{name} expected {target}, got {actual}")
        print(name,actual)


def package(build,target):
    system = {"darwin":"macos","win32":"windows","linux":"linux"}[sys.platform]
    arch = {"aarch64":"arm64","arm64":"arm64","amd64":"x64","x86_64":"x64"}[platform.machine().lower()]
    if target != system+"-"+arch:
        raise RuntimeError(f"Unexpected runner for {target}: {system} {arch}")
    native=build/"native"
    verify(native,target)
    dist=build/"artifacts"
    dist.mkdir(exist_ok=True)
    restore=Path(tempfile.mkdtemp(dir=build,prefix="restore-"))
    name="Fieldbook-"+target
    fmt="zip" if system=="windows" else "gztar"
    archive=shutil.make_archive(str(dist/name),fmt,build,"native")
    shutil.unpack_archive(archive,restore)
    for p in native.rglob("*"):
        if p.is_file() and p.read_bytes()!=(restore/p.relative_to(build)).read_bytes():
            raise RuntimeError(f"Archive mismatch for {p.name}")
    verify(restore/"native",target)
    for sample,status,code in [("baseline","pass",0),("revision","review",1)]:
        proc=subprocess.run([sys.executable,"-B","fieldbook.py","replay",
            str(build/"ui-tests/baseline.fieldbook.json"),"examples/"+sample+".csv"],
            cwd=restore/"native",timeout=45,capture_output=True,text=True)
        result=json.loads(proc.stdout)
        if proc.returncode!=code or result.get("status")!=status:
            raise RuntimeError(f"Restored CLI {sample} failed: {proc.stderr[:500]}")
        if code==1 and result!=json.loads((build/"ui-tests/comparison.json").read_text()):
            raise RuntimeError("Restored CLI disagrees with browser download")
    for key,status,expected in [("project.fieldbook.json","review",1),
                                ("wasm1280-updated.fieldbook.json","pass",0)]:
        proc=subprocess.run([sys.executable,"-B","fieldbook.py","run",str(build/"ui-tests"/key)],
                            cwd=restore/"native",timeout=60,capture_output=True,text=True)
        result=json.loads(proc.stdout)
        if proc.returncode!=expected or result.get("status")!=status:
            raise RuntimeError(f"Project replay failed for {key}: {proc.stderr[:300]}")
        if expected and result!=json.loads((build/"ui-tests/project-result.json").read_text()):
            raise RuntimeError("Restored native project differs from the offline browser report")
    print("PASS restored project replay (pass + review) and browser report parity")
    if system=="macos":
        app=build/"Fieldbook.app"
        path=dist/(name+"-app.zip")
        subprocess.run(["ditto","-c","-k","--keepParent",app,path],check=True)
        subprocess.run(["ditto","-x","-k",path,restore],check=True)
        restored=restore/app.name
        subprocess.run(["codesign","--verify","--deep","--strict",restored],check=True)
        verify(restored/"Contents/MacOS",target)
        shell=restored/"Contents/MacOS/Fieldbook"
        if cpu(shell)!=target:
            raise RuntimeError("Unexpected app architecture")
        subprocess.run([shell,"--self-test"],timeout=150,check=True)
    with zipfile.ZipFile(dist/"Fieldbook-browser.zip","w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for p in (build/"Fieldbook.html",native/"LICENSE"):
            entry = zipfile.ZipInfo(p.name,(2026,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry,p.read_bytes().replace(b"\r\n",b"\n"),compress_type=zipfile.ZIP_DEFLATED,compresslevel=7)
    with zipfile.ZipFile(dist/"Fieldbook-browser.zip") as z:
        if z.testzip() or z.read("Fieldbook.html")!=(build/"Fieldbook.html").read_bytes():
            raise RuntimeError("Offline bundle mismatch")
    (dist/"SHA256SUMS").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n"
        for p in sorted(dist.iterdir()) if p.name!="SHA256SUMS"),encoding="ascii", newline="\n")
    if b"\r" in (dist/"SHA256SUMS").read_bytes():
        raise RuntimeError("Checksums must be LF-only on all platforms")
    print(f"PASS {target} packaged and replayed")


if __name__=="__main__":
    package(Path(sys.argv[1]).resolve(),sys.argv[2])
