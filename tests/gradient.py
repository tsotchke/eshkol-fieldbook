"""Check Eshkol JIT and AOT derivatives independently and compare exported series."""
import csv, json, os, subprocess, sys
from pathlib import Path
dest=Path(sys.argv[2]).resolve()
dest.mkdir(exist_ok=True,parents=True)
native=Path(sys.argv[1]).resolve()
example=Path(__file__).resolve().parents[1]/'benchmarks'/'gradient.esk'
exe=dest/('probe.exe' if os.name=='nt' else 'probe')
def run(*cmd,code=0):
    p=subprocess.run(cmd,cwd=dest,capture_output=True,timeout=180,text=True)
    assert p.returncode==code,(cmd,p.stderr[-240:],p.stdout[:200])
    return p.stdout
run('eshkol-run','-o',str(exe),str(example))
outputs=[run('eshkol-run','-r',str(example)),run(str(exe))]
for index,raw in enumerate(outputs):
    lines=raw.strip().splitlines()
    assert lines[0]==lines[5]=='input,loss,gradient' and len(lines)==10,lines[:6]
    for pos,sign in [(0,1),(5,-1)]:
        data=lines[pos:pos+5]
        expected=[[x,0.25*x*x,sign*x*x] for x in range(1,5)]
        assert [list(map(float,row)) for row in csv.reader(data[1:])]==expected
        (dest/f'{index}-{sign}.csv').write_text('\n'.join(data)+'\n',encoding='ascii')
def compare(left,right,code):
    return json.loads(run(sys.executable,'-B',str(native/'series.py'),left,right,
                          '--x','input','--y','loss','--y','gradient',code=code))
assert compare('0-1.csv','1-1.csv',0)['status']=='pass'
result=compare('0-1.csv','1--1.csv',1)
assert result['metrics']['loss']['comparison']['outside']==0
assert result['metrics']['gradient']['comparison']['outside']==4
print('PASS JIT and AOT agree. Reversing weight sign preserves all four losses and changes all four gradients.')
