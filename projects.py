"""Projects contain decimal measurements and thresholds only. Recompute on open."""
import json
import re

import comparison

SCHEMA = 'fieldbook.project/1'
RESULT = 'fieldbook.project-result/1'
SIZE = 32768
DECIMAL = re.compile(r'[+-]?(?:[0-9]{1,9}(?:\.[0-9]{1,9})?|\.[0-9]{1,9})')


def fields(obj, names):
    if not isinstance(obj, dict) or obj.keys() != set(names.split()):
        raise ValueError(f'Expected exactly these fields: {names}')


def number(value):
    if (type(value) is not str or not DECIMAL.fullmatch(value)
            or abs(float(value)) >= 1_000_000_000):
        raise ValueError('Invalid calibration decimal string.')
    return value


def parse(raw):
    if len(raw) > SIZE:
        raise ValueError('Project exceeds 32768 bytes.')
    doc = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=comparison.strict_object)
    fields(doc, 'schema title calibration comparison')
    if doc['schema'] != SCHEMA:
        raise ValueError('Unsupported project version.')
    title = doc['title']
    if (type(title) is not str or not 1 <= len(title) <= 80 or not title.strip()
            or re.search(r'[\x00-\x1f\x7f-\x9f\ud800-\udfff]', title)):
        raise ValueError('Expected a title of 1–80 characters without control characters.')
    cal = doc['calibration']
    fields(cal, 'points index max_mae')
    pts = cal['points']
    if (not isinstance(pts, list) or not 5 <= len(pts) <= 60
            or any(type(row) is not list or len(row) != 2 for row in pts)):
        raise ValueError('Expected 5–60 calibration pairs.')
    for x, y in pts:
        number(x)
        number(y)
    if type(cal['index']) is not int or not 1 <= cal['index'] < len(pts) - 1:
        raise ValueError('Expected an interior calibration index.')
    if float(number(cal['max_mae'])) < 0:
        raise ValueError('Maximum error must be nonnegative.')
    cmp = doc['comparison']
    fields(cmp, 'reference candidate atol rtol')
    ref = comparison.pairs(cmp['reference'])
    new = comparison.pairs(cmp['candidate'])
    atol = comparison.parse(cmp['atol'])
    rtol = comparison.parse(cmp['rtol'])
    if not 0 <= rtol <= comparison.SCALE or atol < 0:
        raise ValueError('Expected nonnegative absolute tolerance and relative tolerance from 0 to 1.')
    if [x for x, _ in ref] != [x for x, _ in new]:
        raise ValueError('Align both comparison grids before running the project.')
    return title, cal, (ref, new, atol, rtol)


def replay(path, evaluate):
    with path.open('rb') as stream:
        title, cal, diff = parse(stream.read(SIZE + 1))
    trial, _ = evaluate(cal['index'], cal['max_mae'], cal['points'])
    changes = comparison.compare(*diff)
    verdicts = [trial.get('status'), changes.get('status')]
    if any(v not in ('pass','review') for v in verdicts):
        raise ValueError('A component has no verdict.')
    status = 'review' if 'review' in verdicts else 'pass'
    return dict(schema=RESULT, title=title, status=status,
                calibration=trial, comparison=changes)
