"""Replay a previously verified native Linux archive in a clean CPU-only container."""
import argparse
from pathlib import Path
import shlex
import subprocess

SCRIPT = r'''
set -eu
cd /work
tar -xzf -
cd native
cat /etc/os-release | grep '^PRETTY_NAME='
uname -m
ldd ./fieldbook-engine
ldd ./fieldbook-compare
# Use only the packaged files. No checkout, compiler, or local server.
printf '6\n2\n1\n0\n0\n1\n1.45\n2\n2.8\n3\n3.4\n4\n4.2\n5\n5\n' | ./fieldbook-engine > fit
grep -q '"status":"pass"' fit
printf '2\n0\n100000\n0\n100000000\n0\n110000000\n1000000\n-2000000\n1000000\n-2200001\n' | ./fieldbook-compare > delta && rc=0 || rc=$?
test "$rc" = 1
grep -q '"status":"review"' delta
grep -q '"outside":1' delta
if command -v python3 >/dev/null; then
    python3 -B fieldbook.py compare examples/baseline.csv examples/revision.csv --atol 0.02 --rtol 0.01 --save-check rule.json > revised && rc=0 || rc=$?
    test "$rc" = 1
    python3 -B fieldbook.py replay rule.json examples/baseline.csv > original
    python3 -B -c 'import json; a=json.load(open("revised")); b=json.load(open("original")); assert (a["first"], a["worst"], a["outside"], b["status"])==(2,5,3,"pass")'
    echo "PASS packaged Python CLI and JSON replay"
else
    echo "Python 3 absent. Only the two native engines ran."
fi
echo "PASS native calibration and comparison"
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("image",help="Linux image with tar, gzip, glibc, libstdc++, OpenSSL 3")
    p.add_argument("--arch",choices=["x64","arm64"],required=True)
    p.add_argument("--mesh",nargs=2,metavar=("MESH_CLI","NODE"))
    p.add_argument("--cached",action="store_true")
    args = p.parse_args()
    if args.image.startswith("-"):
        p.error("expected an image name")
    cpu = {"x64":"amd64","arm64":"arm64"}[args.arch]
    machine = {"x64":"x86_64","arm64":"aarch64"}[args.arch]
    cmd = ["docker","run","--rm","--network","none","--read-only",
           "--cpus","1","--memory","256m","--pids-limit","48",
           "--platform","linux/"+cpu,"--pull","never" if args.cached else "missing",
           "--tmpfs","/work:exec,nosuid,nodev,size=96m","-i",args.image,"sh","-ec",
           'test "$(uname -m)" = '+machine+'\n'+SCRIPT]
    if args.mesh:
        mesh, host=args.mesh
        cmd = [mesh, "exec", host, shlex.join(cmd)]
    with args.archive.open("rb") as stream:
        subprocess.run(cmd, stdin=stream, timeout=240, check=True)


if __name__=="__main__":
    main()
