"""A native runner can accidentally specialize both engines to its own CPU."""
import json
from pathlib import Path
import subprocess
import sys


def run(engine, input_lines, expected, status):
    exe=Path(sys.argv[1]).resolve()/"native"/engine
    data="\n".join(map(str,input_lines))+"\n"
    proc=subprocess.run(["qemu-x86_64","-cpu","Nehalem",str(exe)],
                        input=data,text=True,capture_output=True,timeout=90)
    if proc.returncode!=expected:
        raise RuntimeError(f"{engine} failed on Nehalem: {proc.returncode} {proc.stderr[:400]}")
    result=json.loads(proc.stdout)
    if result["status"]!=status:
        raise RuntimeError(f"Unexpected verdict {result}")
    print(engine,"PASS",status)
    return result


a=run("fieldbook-engine",[6,2,1,0,0,1,1.45,2,2.8,3,3.4,4,4.2,5,5],0,"pass")
b=run("fieldbook-compare",[2,0,100000,0,100000000,0,110000000,1000000,-2000000,1000000,-2200001],1,"review")
if abs(a['fitted_mae']-0.2722222222222221)>1e-12 or b['outside']!=1:
    raise RuntimeError("Wrong result on baseline CPU")
