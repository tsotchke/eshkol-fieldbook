import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT
OUT = ROOT / 'workshop'


def run(*args):
    return subprocess.run([sys.executable, '-B', str(NATIVE / 'series.py'), *map(str, args)],
                          text=True, capture_output=True)


def main():
    global NATIVE, OUT
    if len(sys.argv) > 1:
        NATIVE = Path(sys.argv[1])
    if len(sys.argv) > 2:
        OUT = Path(sys.argv[2])
    a = run(ROOT / 'benchmarks' / 'run1.csv', ROOT / 'benchmarks' / 'run2.csv',
            '--x', 'elements', '--y', 'write_us', '--y', 'parse_us', '--rtol', '0.05')
    assert a.returncode == 1, a.stderr + a.stdout
    doc = json.loads(a.stdout)
    assert doc['schema'] == 'fieldbook.series/1'
    assert doc['status'] == 'review'
    assert doc['metrics']['write_us']['counts'] == [15, 15, 15]
    assert doc['metrics']['parse_us']['comparison']['status'] == 'pass'
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        p = Path(td)
        (p / 'a.csv').write_text('x,iteration,y\n1,a,1\n1,b,3\n2,a,2\n2,b,4\n')
        (p / 'b.csv').write_text('iteration,y,x\na,1,1\nb,5,1\na,2,2\nb,4,2\n')
        b = run(p / 'a.csv', p / 'b.csv', '--x', 'x', '--y', 'y')
        assert b.returncode == 1, b.stdout
        assert json.loads(b.stdout)['metrics']['y']['comparison']['outside'] == 1
        (p / 'bad.csv').write_text('x,y\n1,1.0000005\n2,1\n')
        c = run(p / 'bad.csv', p / 'bad.csv', '--x', 'x', '--y', 'y')
        assert c.returncode == 2 and json.loads(c.stdout)['status'] == 'invalid'
        (p / 'dup.csv').write_text('x,x,y\n1,1,2\n2,2,3\n')
        d = run(p / 'dup.csv', p / 'dup.csv', '--x', 'x', '--y', 'y')
        assert d.returncode == 2
        (p / 'ids.csv').write_text('x,iteration,y\n1,a,1\n1,b,3\n2,a,2\n2,b,4\n')
        (p / 'ids2.csv').write_text('x,iteration,y\n1,a,1\n1,c,3\n2,a,2\n2,b,4\n')
        e = run(p / 'ids.csv', p / 'ids2.csv', '--x', 'x', '--y', 'y')
        assert e.returncode == 2
    print('series tests: PASS')


if __name__ == '__main__':
    main()
