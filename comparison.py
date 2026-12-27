"""Value-only input and replay contracts for the Fieldbook comparison kernel."""
from pathlib import Path
import json
import os
import re
import subprocess

HERE = Path(__file__).resolve().parent
ENGINE = HERE / ('fieldbook-compare.exe' if os.name == 'nt' else 'fieldbook-compare')
SCHEMA = 'fieldbook.compare/1'
BASELINE = 'fieldbook.baseline/1'
SCALE = 1_000_000
MAX_SIZE = 8192
TOKEN = re.compile(r'([+-]?)(?:([0-9]{1,9})(?:\.([0-9]{1,6}))?|\.([0-9]{1,6}))')


def parse(text):
    m = TOKEN.fullmatch(text) if isinstance(text, str) else None
    if not m:
        raise ValueError('Use decimal strings with at most nine integer and six fractional digits.')
    sign, whole, fraction, leading = m.groups()
    n = int(whole or 0)*SCALE + int((fraction or leading or '').ljust(6, '0'))
    return -n if sign == '-' else n


def format_num(n):
    whole, frac = divmod(abs(n), SCALE)
    return ('-' if n < 0 else '') + f'{whole}.{frac:06d}'.rstrip('0').rstrip('.')


def text_file(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE:
        raise ValueError('File exceeds 8192 bytes.')
    return data.decode('utf-8-sig')


def pairs(rows):
    if not isinstance(rows, list) or not 2 <= len(rows) <= 60:
        raise ValueError('Expected 2 to 60 x,y rows.')
    result = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError(f'Row {i} must contain x,y.')
        x, y = map(parse, row)
        if result and x <= result[-1][0]:
            raise ValueError(f'Row {i} needs a strictly increasing x.')
        result.append((x, y))
    return result


def table(path):
    text = text_file(path).strip()
    return pairs([[cell.strip() for cell in row.split(',')] for row in text.splitlines()])


def baseline(ref, a, r):
    return dict(schema=BASELINE, atol=format_num(a), rtol=format_num(r),
                reference=[[format_num(x),format_num(y)] for x,y in ref])


def strict_object(fields):
    if len(fields) != len(dict(fields)):
        raise ValueError('Duplicate field in baseline.')
    return dict(fields)


def load_baseline(path):
    doc = json.loads(text_file(path), object_pairs_hook=strict_object)
    if (not isinstance(doc, dict) or doc.get('schema') != BASELINE
            or set(doc) != {'schema','atol','rtol','reference'}):
        raise ValueError('Expected a fieldbook.baseline/1 document with exactly four fields.')
    return pairs(doc['reference']), parse(doc['atol']), parse(doc['rtol'])


def compare(ref, new, a, r):
    if not (0 <= a < 1_000_000_000*SCALE and 0 <= r <= SCALE):
        raise ValueError('Absolute tolerance must be nonnegative and relative tolerance between 0 and 1.')
    if len(ref) != len(new):
        raise ValueError('Different row counts. Align both grids before comparing.')
    wire = [str(len(ref)),str(a),str(r)]
    for i, ((x,y),(xx,yy)) in enumerate(zip(ref,new,strict=True),1):
        if x != xx:
            raise ValueError(f'Grid mismatch on row {i} ({format_num(x)} vs {format_num(xx)}).')
        wire.extend(map(str,(x,y,xx,yy)))
    return invoke('\n'.join(wire)+'\n')


def invoke(wire):
    result = subprocess.run([str(ENGINE)], input=wire, text=True, capture_output=True,
                            cwd=HERE, timeout=20)
    doc = json.loads(result.stdout)
    if not isinstance(doc,dict) or doc.get('schema')!=SCHEMA or doc.get('scale')!=SCALE:
        raise ValueError('No valid comparison. Check numeric bounds and grids.')
    raw = list(map(int,wire.splitlines()))
    n,a,r = raw[:3]
    rows = doc.get('rows')
    if (not isinstance(rows,list) or len(rows)!=n or a!=doc.get('atol') or r!=doc.get('rtol')):
        raise ValueError('Incomplete comparison result.')
    # Verify every field independently with Python's arbitrary-precision integers.
    outside = []
    for i,row in enumerate(rows):
        x,y,xx,yy = raw[3+4*i:7+4*i]
        allowance = a + abs(y)*r//SCALE
        if (x!=xx or row!=[x,y,yy,yy-y,allowance] or any(type(v) is not int for v in row)):
            raise ValueError(f'Inconsistent comparison on row {i+1}.')
        if abs(yy-y)>allowance:
            outside.append(i)
    first = outside[0] if outside else -1
    worst = max(outside, key=lambda i:abs(rows[i][3])-rows[i][4], default=-1)
    if (doc.get('first')!=first or doc.get('worst')!=worst or doc.get('outside')!=len(outside)
            or doc.get('status')!=('review' if outside else 'pass')
            or result.returncode!=int(bool(outside))):
        raise ValueError('Inconsistent comparison verdict.')
    return doc


def wire_request(body):
    fields = body.decode('ascii').splitlines()
    if len(fields)<11 or len(fields)>243 or any(not re.fullmatch(r'-?[0-9]{1,15}',v) for v in fields):
        raise ValueError('Expected scaled integers.')
    n, a, r, *values = map(int,fields)
    if not 2<=n<=60 or len(values)!=4*n:
        raise ValueError('Expected 2–60 paired rows.')
    def unpack(offset):
        return pairs([[format_num(values[i]),format_num(values[i+1])]
                      for i in range(offset,len(values),4)])
    return compare(unpack(0),unpack(2),a,r)


def commands(sub):
    cmp = sub.add_parser('compare', help='Compare two aligned tables and optionally save a baseline.')
    cmp.add_argument('reference', type=Path)
    cmp.add_argument('candidate', type=Path)
    cmp.add_argument('--atol', default='0')
    cmp.add_argument('--rtol', default='0')
    cmp.add_argument('--save-check', type=Path, help='New .json file. Existing files are never replaced.')
    replay = sub.add_parser('replay', help='Apply a saved baseline and its limits to a new table.')
    replay.add_argument('baseline', type=Path)
    replay.add_argument('candidate', type=Path)


def main(args):
    try:
        if args.cmd == 'compare':
            ref,a,r = table(args.reference),parse(args.atol),parse(args.rtol)
        else:
            ref,a,r = load_baseline(args.baseline)
        doc = compare(ref,table(args.candidate),a,r)
        output = getattr(args,'save_check',None)
        if output is not None:
            with output.open('x',encoding='utf-8',newline='\n') as f:
                json.dump(baseline(ref,a,r), f,indent=2)
                f.write('\n')
        print(json.dumps(doc,allow_nan=False))
        return int(doc['status']=='review')
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(schema=SCHEMA,status='invalid',error=str(exc))))
        return 2
