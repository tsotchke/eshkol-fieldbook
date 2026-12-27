"""Fieldbook acceptance checks. Write temporary test payloads under --out."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def command(args, expected, env=None):
    r = subprocess.run(args, capture_output=True, text=True, env=env, cwd=work, timeout=45)
    if r.returncode != expected:
        raise AssertionError((args, r.returncode, expected, r.stdout[:250], r.stderr[-350:]))
    decoded = json.loads(r.stdout)
    assert decoded['schema'] == 'fieldbook/1'
    return decoded


def reference(data, index):
    xs, ys = zip(*data)
    span = ys[-1] - ys[0]
    t = [(x - xs[0]) / (xs[-1] - xs[0]) for x in xs]
    gain = [span * z * (1 - z) for z in t]
    residual = [y - (ys[0] + span*z) for y,z in zip(ys,t)]
    b = residual[index]/gain[index]
    def error(param):
        return sum(abs(residual[j] - param*gain[j])
                   for j in range(1, len(t)-1) if j!=index)/(len(t)-3)
    return xs[index],gain[index],b,error(0),error(b)


def test_cli():
    for file,n,choice in [('pontius.csv',20,9),('example.csv',6,2)]:
        table = ROOT/'examples'/file
        vals = [tuple(map(float, row.split(','))) for row in table.read_text().splitlines()]
        measured = command(cli+[table,'--index',str(choice),'--all'],0)
        assert measured['status']=='measured' and measured['max_mae'] is None
        assert measured['recommended']==choice and len(measured['rows'])==n-2
        for i, row in enumerate(measured['rows'],1):
            for observed, oracle in zip(row,reference(vals,i),strict=True):
                assert math.isclose(observed,oracle,rel_tol=1e-11,abs_tol=1e-13)
    csv = work/'fixture.csv'
    csv.write_text('-2,-1\n-1,-2\n-0.25,-2.75\n1,-4\n2,-5\n')
    test=cli+[csv,'--index','2','--max-mae','0']
    equal=command(test,0)
    assert equal['fitted_mae']==0 and equal['status']=='pass'
    sample=cli+[ROOT/'examples/pontius.csv','--index','9','--max-mae']
    assert command(sample+['0.0002'],0)['status']=='pass'
    assert command(sample+['0.0001'],1)['status']=='review'
    for value in ['NaN','-0.05','inf','0.1234567891']:
        assert command(sample+[value],2)['status']=='invalid'
    for text in ['','0,0\n1,1','a,b\n1,2\n2,3\n3,4\n4,5','0,0\n1,1\n1,1\n2,2\n3,3',
                 '0,0\n1,1\n3,3\n2,2\n4,4','0,0\n1,1\n2,2\n3,3\n4,0',
                 '0,0\n1,1\n2,NaN\n3,3\n4,4','0,0\n1,1\n2,,3\n3,3\n4,4',
                 '\n'.join(f'{i},{i}' for i in range(61))]:
        csv.write_text(text)
        assert command(test,2)['status']=='invalid'
    for i in ['0','-1','19','100']:
        assert command(cli+[ROOT/'examples/pontius.csv','--index',i],2)['status']=='invalid'
    csv.write_text('\n'.join(f'{i},{i*i}' for i in range(60)))
    assert len(command(cli+[csv,'--index','58','--all'],0)['rows'])==58
    print('PASS: two reference tables, 22 interior fits, 60-row limit, zero threshold, pass/review, 17 invalid cases')


def test_exports(args):
    for label, expected in [('pass',0), ('review',1), ('custom',0)]:
        src=build/'ui-tests'/('wasm1280-'+label+'.esk')
        native=command([args.compiler,'-r',src],expected)
        table=ROOT/'examples'/('example.csv' if label=='custom' else 'pontius.csv')
        call=cli+[table,'--index','2' if label=='custom' else '9']
        if label!='custom':
            call+=['--max-mae','0.0002' if expected==0 else '0.0001']
        assert native==command(call,expected)
        engines=['JIT','native']
        if args.vm:
            env=dict(os.environ,ESHKOL_VM_NO_DISASM='1')
            if args.lib: env['ESHKOL_PATH']=str(args.lib.resolve())
            assert command([args.vm.resolve(),src],expected,env)==native
            engines.append('standalone')
        if label=='review':
            assert native==json.loads((build/'ui-tests/wasm1280.json').read_text())
            engines.append('browser JSON')
        print('PASS:',label,'exit',expected,', '.join(engines))


def test_comparison_exports(args):
    ui=build/'ui-tests'
    def verify(cmd,expected):
        proc=subprocess.run(cmd,env=env if cmd[0]==vm else None,cwd=work,
                            text=True,capture_output=True,timeout=50)
        assert proc.returncode==expected,(cmd,proc.returncode,proc.stdout[:150],proc.stderr[-240:])
        data=json.loads(proc.stdout)
        assert data['schema']=='fieldbook.compare/1'
        assert data['status']==('review' if expected else 'pass')
        return data

    vm=args.vm.resolve() if args.vm else None
    env=dict(os.environ,ESHKOL_VM_NO_DISASM='1')
    if args.lib:env['ESHKOL_PATH']=str(args.lib.resolve())
    report=json.loads((ui/'wasm1280-compare.json').read_text())
    call=cli[:2]
    examples=build/'native'/'examples'
    baseline=ui/'wasm1280-rule.json'
    replay=verify(call+['replay',baseline,examples/'revision.csv'],1)
    assert replay==report
    verify(call+['replay',baseline,examples/'baseline.csv'],0)
    for label,expected in [('compare',1),('equal',0)]:
        snapshot=ui/('wasm1280-'+label+'.esk')
        obj=work/('snapshot-'+label+('.exe' if os.name=='nt' else ''))
        # Windows LLVM links on hosted runners can take over 100 seconds.
        subprocess.run([args.compiler,'-o',str(obj),str(snapshot)],cwd=work,
                       check=True,timeout=300 if os.name=='nt' else 60)
        doc=verify([args.compiler,'-r',snapshot],expected)
        assert doc==verify([str(obj)],expected)
        if vm:assert doc==verify([vm,snapshot],expected)
        if expected:assert doc==report
        else:
            assert doc==verify(call+['compare',examples/'baseline.csv',examples/'revision.csv',
                                     '--atol','0.11','--rtol','0.01'],0)
        print('PASS: comparison snapshot',label,'exit',expected,'JIT, AOT, CLI',
              'standalone' if vm else '(standalone not requested)')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Tests require Python assertions enabled')
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--compiler',default='eshkol-run')
    p.add_argument('--vm',type=Path)
    p.add_argument('--lib',type=Path)
    p.add_argument('--phase',choices=['cli','exports','all'],default='all')
    args=p.parse_args()
    build=args.out.resolve()
    work=build/'test-work'
    work.mkdir(exist_ok=True)
    cli=[sys.executable,str(build/'native/fieldbook.py'),'check']
    if args.phase!='exports':test_cli()
    if args.phase!='cli':
        test_exports(args)
        test_comparison_exports(args)
