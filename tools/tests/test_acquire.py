#!/usr/bin/env python3
"""Smoke and failure tests for tools/acquire.py (run with an output directory)."""
from __future__ import annotations

import csv
import os
import json
import time
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACQUIRE = ROOT / "tools" / "acquire.py"


def run(out: Path, payload: str, *extra: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(ACQUIRE), "--out", str(out), "--count", "4", *extra], input=payload, text=True, capture_output=True, env=env)


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="acquire-test-"))
    base.mkdir(parents=True, exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base, prefix="capture-"))
    good = d / "good.csv"
    result = run(good, "1000,2\n1000.001,3\n1000.002,4\n1000.003,5\n", "--time-unit", "ms", "--position-unit", "cm")
    assert result.returncode == 0, result.stderr
    with good.open(newline="") as handle:
        assert list(csv.reader(handle)) == [["time_s", "position_m"], ["0", "0.02"], ["0.000001", "0.03"], ["0.000002", "0.04"], ["0.000003", "0.05"]]

    collision = run(d / "collision.csv", "1,1\n1.0000004,2\n1.000002,3\n1.000003,4\n")
    assert collision.returncode != 0 and not (d / "collision.csv").exists()
    bad = run(d / "bad.csv", "1,1\nnope\n2,3\n3,4\n")
    assert bad.returncode != 0 and "expected exactly" in bad.stderr

    first = d / "first.csv"
    (d / "short.txt").write_text("10,1\n11,2\n", encoding="utf-8")
    first_result = subprocess.run([sys.executable, str(ACQUIRE), "--out", str(first), "--count", "4", "--input", str(d / "short.txt")], capture_output=True, text=True)
    assert first_result.returncode != 0 and (d / "first.csv.partial.jsonl").exists()
    (d / "rest.txt").write_text("12,3\n13,4\n", encoding="utf-8")
    resumed = subprocess.run([sys.executable, str(ACQUIRE), "--out", str(d / "resumed.csv"), "--count", "4", "--input", str(d / "rest.txt"), "--resume", str(d / "first.csv.partial.jsonl")], capture_output=True, text=True)
    assert resumed.returncode == 0, resumed.stderr
    assert (d / "resumed.csv").read_text(encoding="utf-8").splitlines()[-1] == "3,4"
    assert len((d / "first.csv.partial.jsonl").read_text().splitlines()) == 3
    bad_resume = run(d / "refuse.csv", "", "--resume", str(d / "first.csv.partial.jsonl"), "--time-unit", "ms")
    assert bad_resume.returncode == 2 and not (d / "refuse.csv").exists()
    assert run(d / "back.csv","1,1\n3,2\n2,3\n4,4\n").returncode == 2
    assert run(good,"0,1\n1,2\n2,3\n3,4\n").returncode == 2
    clock=1700000000000000000
    epoch="".join(f"{clock+i*1000000000},{i*i*1000}\n" for i in range(4))
    monitor=run(d/"observed.csv",epoch,"--time-unit","ns","--position-unit","mm",
                "--study",str(ACQUIRE.parent/"library/monitor.json"),"--work",str(d/"work"))
    assert monitor.returncode==0,monitor.stderr
    assert json.loads(monitor.stdout.splitlines()[-1])["comparison"][-1]==1
    assert (d/"observed.csv").read_bytes()==b"time_s,position_m\n0,0\n1,1\n2,4\n3,9\n"
    print("PASS pipe, epoch units, edition monitoring, collision, malformed input and immutable resume")
    if os.name=="posix":
        import pty,termios
        master,slave=pty.openpty()
        try:
            port=os.ttyname(slave)
            path=d/"serial.csv"
            proc=subprocess.Popen([sys.executable,"-B",str(ACQUIRE),"--serial",port,"--timeout","8",
                                   "--count","4","--out",str(path),"--time-unit","ns","--position-unit","mm"],
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            deadline=time.monotonic()+20
            while termios.tcgetattr(slave)[3] & termios.ICANON:
                if time.monotonic()>deadline or proc.poll() is not None:
                    raise AssertionError(proc.communicate(timeout=15)[1][:200])
                time.sleep(.02)
            time.sleep(.1)
            os.write(master,epoch.encode("ascii"))
            stdout,stderr=proc.communicate(timeout=25)
            assert proc.returncode==0,stderr
            assert path.read_bytes()==(d/"observed.csv").read_bytes()
            print("PASS actual pseudoterminal input with pyserial")
        finally:
            os.close(master)
            os.close(slave)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
