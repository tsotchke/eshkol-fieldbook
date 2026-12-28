import json,subprocess,sys,math
from pathlib import Path
root=Path(sys.argv[1]).resolve()
web=Path(sys.argv[2]).resolve()
def equal(a,b):
    if isinstance(b,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):equal(x,y)
    elif isinstance(b,dict):
        assert a.keys()==b.keys()
        for k in b:equal(a[k],b[k])
    elif isinstance(b,(int,float)):assert math.isclose(a,b,abs_tol=1e-9,rel_tol=1e-8),(a,b)
    else:assert a==b
for model in ['motion','linkage']:
    p=subprocess.run(['eshkol-run','-r',str(web/f'{model}-1280.esk')],cwd=web,timeout=180,capture_output=True)
    assert p.returncode==0,p.stderr[-220:]
    obj=json.loads(p.stdout)
    equal(obj,json.loads((web/f'{model}-1280.json').read_bytes()))
    print('PASS Eshkol export replay',model,flush=True)
script=root/'native/runner.py'
obj=json.loads(subprocess.check_output([sys.executable,'-B',str(script),'linkage',str(root/'examples/linkage.csv'),'--a','100','--b','71','--tolerance','1'],timeout=70))
assert obj['misses']==obj['at_risk']==0
print('PASS 71 mm adjustment',obj['rows'][obj['worst']][4],flush=True)
