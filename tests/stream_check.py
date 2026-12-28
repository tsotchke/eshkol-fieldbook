import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    native = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'tests'
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as td:
        d = Path(td)
        rule = d / 'rule.json'
        # Reference is 2, 3, 4 in comparison's millionths wire format.
        rule.write_text(json.dumps({"schema": "fieldbook.baseline/1", "atol": "0", "rtol": "0",
                                    "reference": [["2", "10"], ["3", "20"], ["4", "30"]]}))
        journal = d / 'journal.jsonl'

        def call(*args):
            return subprocess.run([sys.executable, '-B', str(native / 'stream_check.py'), *map(str, args)],
                                  text=True, capture_output=True)

        (d / 'one.csv').write_text('2,10\n')
        r = call(rule, d / 'one.csv', '--journal', journal)
        assert r.returncode == 3 and json.loads(r.stdout)['received'] == 1, r.stdout + r.stderr
        (d / 'two.csv').write_text('3,20\n4,31\n')
        r = call(rule, d / 'two.csv', '--journal', journal)
        assert r.returncode == 1 and json.loads(r.stdout)['status'] == 'review', r.stdout + r.stderr
        r = call(rule, '--status', '--journal', journal)
        assert r.returncode == 1
        (d / 'bad.csv').write_text('4,31\n')
        r = call(rule, d / 'bad.csv', '--journal', journal)
        assert r.returncode == 2
        journal.write_text(journal.read_text().replace('"20"', '"21"', 1))
        r = call(rule, '--status', '--journal', journal)
        assert r.returncode == 2 and json.loads(r.stdout)['status'] == 'invalid'
    print('stream_check tests: PASS')


if __name__ == '__main__':
    main()
