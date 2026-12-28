"""Score both fixed forecast horizons independently. No downloads or refitting."""
from __future__ import annotations
import copy, hashlib, json, math, sys
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
FROZEN='65f581fbac68224e68fc6e525f1e666199acc95a'

def read(path):
    return json.loads(path.read_bytes())

def check(condition,message):
    if not condition:
        raise ValueError(message)

def close(a,b):
    if isinstance(b,dict):
        return isinstance(a,dict) and set(a)==set(b) and all(close(a[k],b[k]) for k in b)
    if isinstance(b,list):
        return isinstance(a,list) and len(a)==len(b) and all(close(x,y) for x,y in zip(a,b))
    if type(b) is bool:return a is b
    if isinstance(b,(float,int)):
        return type(a) in (float,int) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
    return a==b

def run(native,receipt_dir):
    sys.path.insert(0,str(native.resolve()))
    import forecast
    check(Path(forecast.__file__).parent==native.resolve(),'Pass the native suite directory')
    for name in ['registration.json','before.json','predictions.json']:
        expected=PINNED[name]
        check(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==expected,
              f'Frozen input changed: {name} at {FROZEN}')
    reg=read(HERE/'registration.json')
    before=read(HERE/'before.json')
    expected=read(HERE/'predictions.json')
    plan=forecast.replay(before)
    check(close(plan,expected),'Local forecast differs from the recorded predictions')
    options=expected['rounds'][0]['choices']
    check(len(reg['targets_utc'])==len(options)==2,'Expected two frozen predictions')
    origin=datetime.strptime('2026-12-28 02:54','%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
    issued=datetime.fromisoformat(reg['created_utc'])
    tests=[]
    for i,time in enumerate(reg['targets_utc']):
        target=datetime.strptime(time,'%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
        check(issued<target and (target-origin).total_seconds()==options[i][0], 'Target mismatch')
        receipt=read(receipt_dir/(target.strftime('%H%M')+'.json'))
        obs=receipt['observation']
        check(datetime.fromisoformat(receipt['fetched_utc'])>=target and obs['t']==time,'Unexpected reading time')
        check('station=8518750&datum=MLLW&time_zone=gmt&units=metric' in receipt['source'],'Different station or units')
        actual=float(obs['v'])
        check(math.isfinite(actual) and obs['q'] in ('p','v'),'Unusable measurement')
        # Never feed the first new observation into the second forecast.
        doc=copy.deepcopy(before)
        doc['rounds'][0]['observation']={'index':i,'value_m':actual}
        scored=forecast.replay(doc)['rounds'][0]
        check(close(scored['choices'],options),'Predictions changed after scoring')
        values={'velocity':options[i][2],'acceleration':options[i][3],'last':reg['persistence_m']}
        errors={k:abs(v-actual) for k,v in values.items()}
        check(close(scored['score']['linear_error_m'],errors['velocity']) and
              close(scored['score']['accelerated_error_m'],errors['acceleration']),'Scoring mismatch')
        flags=obs['f'].split(',')
        check(len(flags)==4,'Unexpected flags, check the source format')
        tests.append(dict(target_utc=time,observed_m=actual,quality=obs['q'],flags=obs['f'],
                          flagged=any(v!='0' for v in flags[1:]),predicted_m=values,
                          absolute_error_m=errors,within_limit=scored['score']['within_limit']))
    return dict(schema='eshkol.prospective-result/1',commit=FROZEN,rows=tests,
                mean_absolute_error_m={k:sum(t['absolute_error_m'][k] for t in tests)/len(tests)
                                       for k in ['velocity','acceleration','last']})
PINNED={
    "before.json": "412021361f7871455a77f817a751229083be5a9246d43ab6c700150dd6db740b",
    "predictions.json": "f07cfff4a61b0385a26ba107a01d5370e7100124b41399a585aa55d8ae7b3960",
    "registration.json": "45fc4dc83f5189793653bddbf0ae208c0df6ba8eeab1a15b0f38f1944a728647"
}
if __name__=='__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: score.py NATIVE_SUITE_DIR [OBSERVATION_DIR]')
    print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else HERE),indent=2))
