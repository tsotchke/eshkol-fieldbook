import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    native = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'tests'
    spec = importlib.util.spec_from_file_location('measured', native / 'measured.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    assert mod.measured([(0, 0, 0, 0)], 1, 0)['status'] == 'pass'
    assert mod.measured([(0, 0, 2, 0)], 1, 0)['status'] == 'review'
    assert mod.measured([(0, 0, 1, 0)], 1, 0.1)['status'] == 'inconclusive'
    assert mod.measured([(0, 0, 1, 0)], 1, 0)['rows'][0][4] == 1
    for bad in [([], 1), ([(0, 0, 0)], 1), ([(0, 0, 0, 0)], -1), ([(1_000_000, 0, 0, 0)], 1)]:
        try: mod.measured(*bad)
        except mod.InputError: pass
        else: raise AssertionError('invalid input accepted')
    output.mkdir(parents=True,exist_ok=True)
    assert mod.measured([(0,0,3,4)],5,0)['status']=='pass'
    assert mod.measured([(0,0,3,4)],4,1)['status']=='inconclusive'
    assert mod.measured([(0,0,3,4)],6,1)['status']=='pass'
    assert mod.measured([(0,0,3,4)],3.999999,1)['status']=='review'
    assert mod.measured([(-1,0,-1,0)]*60,0)['status']=='pass'
    example=mod.measured([(0,0,0,0),(0,0,1,0),(0,0,2,0)],1,0.1)
    assert [r[-1] for r in example["rows"]]==["pass","inconclusive","review"]
    assert example["worst"]==2 and example["uncertain"]==example["misses"]==1
    with tempfile.TemporaryDirectory(dir=output) as td:
        csv = Path(td) / 'trace.csv'
        csv.write_text('target_x_mm,target_y_mm,actual_x_mm,actual_y_mm\n0,0,0,0\n')
        proc = subprocess.run([sys.executable, '-B', str(native / 'measured.py'), str(csv), '--limit', '1'],
                              text=True, capture_output=True)
        assert proc.returncode == 0 and json.loads(proc.stdout)['status'] == 'pass', proc.stdout + proc.stderr
        for y,expected in [('0',0),('1',3),('2',1)]:
            csv.write_text('0,0,0,'+y+'\n')
            proc=subprocess.run([sys.executable,'-B',str(native/'measured.py'),str(csv),'--limit','1',
                                 '--uncertainty','0.1'],text=True,capture_output=True,timeout=90)
            assert proc.returncode==expected,(proc.stdout,proc.stderr)
        csv.write_text('0,0,0\n')
        proc = subprocess.run([sys.executable, '-B', str(native / 'measured.py'), str(csv), '--limit', '1'],
                              text=True, capture_output=True)
        assert proc.returncode == 2 and json.loads(proc.stdout)['status'] == 'invalid'
    print('measured tests: PASS')


if __name__ == '__main__':
    main()
