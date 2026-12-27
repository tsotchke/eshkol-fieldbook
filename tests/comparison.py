"""Acceptance tests for native comparisons, JSON rules and deterministic verdicts."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys

def run(rc,*args):
    p=subprocess.run([sys.executable, str(native/'fieldbook.py'), *map(str,args)],
                     capture_output=True,text=True,cwd=work,timeout=45)
    assert p.returncode==rc,(args,p.returncode,p.stdout[:120],p.stderr[:100])
    d=json.loads(p.stdout)
    assert d['schema']=='fieldbook.compare/1'
    assert d['status']=={0:'pass',1:'review',2:'invalid'}[rc],(d,rc)
    return d

def pair(a,b):
    x.write_text(a);y.write_text(b)

def acceptance():
    base=native/'examples/baseline.csv'
    rev=native/'examples/revision.csv'
    limits=['--atol','0.02','--rtol','0.01']
    rule=work/'rule.json'
    d=run(1,'compare',base,rev,*limits,'--save-check',rule)
    assert (d['first'],d['worst'],d['outside'])==(2,5,3)
    assert d['rows'][8][3:]==[40000,40000]
    assert run(1,'replay',rule,rev)==d
    run(0,'replay',rule,base)
    run(2,'compare',base,base,*limits,'--save-check',rule)
    assert run(1,'replay',rule,rev)==d
    run(0,'compare',base,rev,'--atol','0.11')
    print('PASS: sample comparison, saved data only, replay, existing file protected')
    pair('-1,100\n0,-2','-1,110\n0,-2.200001')
    d=run(1,'compare',x,y,'--rtol','.1')
    assert d['rows']==[[-1000000,100000000,110000000,10000000,10000000],
                       [0,-2000000,-2200001,-200001,200000]]
    assert d['first']==1
    pair('0,0\n1,0','0,0\n1,0.000001')
    run(1,'compare',x,y,'--rtol','1')
    run(0,'compare',x,y,'--atol','0.000001')
    pair('0,1\n1,1','0,1.1\n1,1.1')
    run(0,'compare',x,y,'--atol','0.1')
    pair('0,10\n1,10','0,11.1\n1,11.1')
    assert run(1,'compare',x,y,'--rtol','0.1')['worst']==0
    pair('0,999999999.999999\n1,-999999999.999999',
         '0,899999999.999999\n1,999999999.999999')
    d=run(1,'compare',x,y,'--rtol','0.1')
    assert d['rows'][0][4]==99999999999999 and d['worst']==1
    print('PASS: negative, zero, flat, equality, tie, extreme and micro-unit cases')
    pair('0,0\n1,1','0,0\n1,1')
    for flag,bad in [('--rtol','-0.1'),('--rtol','1.01'),('--atol','NaN'),
                     ('--atol','-1'),('--atol','0.1234567'),('--rtol','1e-4')]:
        run(2,'compare',x,y,flag,bad)
    for invalid in ['','0,0','0,0\n0,1','1,1\n0,0','0,0\n2,1','0,0\n1,1\n2,3',
                    '0,0\n1,','0,0\n1,1,2','0,0\n1,NaN','0,0\n1,1e3',
                    '0,0\n1,Infinity','0,0\n1,0.0000001','0,0\n1,1000000000',
                    '0,0\n0.0000001,1','0,0\n1,1'+' '*8192,
                    '\n'.join(f'{i},{i}' for i in range(61))]:
        y.write_text(invalid)
        run(2,'compare',x,y)
    valid=json.loads(rule.read_text())
    bad=work/'invalid.json'
    for invalid in ['{}','{','[]',json.dumps(d),json.dumps(dict(valid,rtol=0.1)),
                    json.dumps(dict(valid,script='(display 5)')),json.dumps(dict(valid,atol='NaN')),
                    json.dumps(dict(valid,reference=[[0,1],[1,2]])),
                    '{"rtol":"0",'+rule.read_text()[1:]]:
        bad.write_text(invalid)
        run(2,'replay',bad,base)
    print('PASS: 31 invalid table, tolerance and baseline cases')
    import comparison as c
    rng=random.Random(105)
    for n in (2,3,4,10,24,43,60):
        ref=[(i,rng.randint(-10**14,10**14)) for i in range(n)]
        a,r=371,96321
        allowed=[a+abs(v)*r//10**6 for i,v in ref]
        new=[(i,v+(-1)**i*(allowed[i]+i%2)) for i,v in ref]
        result=c.compare(ref,new,a,r)
        assert result['outside']==n//2 and result['first']==result['worst']==1
    print('PASS: 146 generated boundary comparisons through 60 rows')

if __name__=='__main__':
    if not __debug__:raise SystemExit('Tests require assertions')
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path)
    build=p.parse_args().build.resolve()
    native=build/'native'
    sys.path.insert(0,str(native))
    import tempfile
    work=Path(tempfile.mkdtemp(dir=build,prefix='compare-'))
    x,y=work/'a.csv',work/'b.csv'
    acceptance()
