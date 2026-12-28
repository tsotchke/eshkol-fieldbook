import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    native = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'tests'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as td:
        d = Path(td)
        rule = d / 'rule.json'
        rule.write_text(json.dumps({'schema':'fieldbook.baseline/1','atol':'0','rtol':'0',
                                    'reference':[['2','10'],['3','20'],['4','30']]}))
        journal = d / 'journal.jsonl'
        def call(*args):
            return subprocess.run([sys.executable,'-B',str(native/'stream_check.py'),*map(str,args)], text=True, capture_output=True)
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

        journal=d/'repeated.jsonl'
        (d/'cycles.csv').write_text(''.join(f'{x},{y}\n' for _ in range(25) for x,y in ((2,10),(3,20),(4,30))))
        r = call(rule,d/'cycles.csv','--journal',journal,'--repeat')
        assert r.returncode == 0 and json.loads(r.stdout)['cycles'] == 25, r.stdout+r.stderr
        r = call(rule,'--status','--journal',journal,'--repeat')
        assert r.returncode == 0 and json.loads(r.stdout)['received'] == 75
        (d/'partial.csv').write_text('2,11\n')
        r = call(rule,d/'partial.csv','--journal',journal,'--repeat')
        assert r.returncode == 3 and json.loads(r.stdout)['partial'] == 1
        before = journal.read_bytes()
        (d/'malformed.csv').write_text('3\n')
        r = call(rule,d/'malformed.csv','--journal',journal,'--repeat')
        assert r.returncode == 2 and journal.read_bytes() == before
        (d/'rest.csv').write_text('3,20\n4,30\n')
        r = call(rule,d/'rest.csv','--journal',journal,'--repeat')
        assert r.returncode == 1 and json.loads(r.stdout)['cycles'] == 26
        big = d/'big.csv'
        big.write_text(''.join(f'{x},{y}\n' for _ in range(3000) for x,y in ((2,10),(3,20),(4,30))))
        big_journal = d/'big.jsonl'
        r = call(rule,big,'--journal',big_journal,'--repeat')
        assert r.returncode == 0 and big_journal.stat().st_size > 65536 and json.loads(r.stdout)['cycles'] == 3000
        r = call(rule,'--status','--journal',d/'empty.jsonl','--repeat')
        assert r.returncode == 3 and json.loads(r.stdout)['status'] == 'pending'
        journal.write_bytes(journal.read_bytes()[:-2] + b'xx')
        r = call(rule,'--status','--journal',journal,'--repeat')
        assert r.returncode == 2
        lock = d/'lock.jsonl'; lock.write_bytes(b'')
        script = ("import sys;sys.path.insert(0,sys.argv[2]);from stream_check import _JournalLock;\n"
                  "with _JournalLock(__import__('pathlib').Path(sys.argv[1])):\n"
                  "    print('locked',flush=True);sys.stdin.readline()")
        with subprocess.Popen([sys.executable,'-B','-c',script,str(lock),str(native)],
                              text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as holder:
            try:
                assert holder.stdout.readline().strip()=='locked'
                r=call(rule,'--status','--journal',lock,'--repeat')
                assert r.returncode==2 and 'busy' in json.loads(r.stdout)['error']
            finally:
                holder.stdin.close()
                holder.wait(timeout=30)
        r=call(rule,'--status','--journal',lock,'--repeat')
        assert r.returncode==3
        assert call(rule,'--status','--journal',big_journal).returncode==2
        other=d/'other.json'
        other.write_text(rule.read_text().replace('"10"', '"11"'))
        assert call(other,'--status','--journal',big_journal,'--repeat').returncode==2
    print('stream_check tests: PASS')


if __name__ == '__main__':
    main()
