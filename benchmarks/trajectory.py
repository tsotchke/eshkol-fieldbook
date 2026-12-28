"""Evaluate frozen-window forecasts on one measured EuRoC trajectory.

Supply V2_02_medium.csv from OpenVINS, a native suite directory and an empty
output directory. No network access is needed once the trace is present.
"""
import argparse,bisect,csv,hashlib,json,math,statistics,sys
from decimal import Decimal
from pathlib import Path
BLOB="8d8c7add4be4a2e551c3e7d8d7d80564e107c805"
STEP=100_000_000
def load(path):
    data=path.read_bytes()
    if hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=BLOB:
        raise ValueError('The CSV does not match the published Git object.')
    rows=csv.reader(data.decode('utf-8-sig').splitlines())
    h=next(rows)
    if h[1].strip()!='p_RS_R_x [m]':raise ValueError('Expected x position in metres.')
    times,positions=[],[]
    for row in rows:
        if not row:continue
        t=int(row[0])
        if times and times[-1]>=t:raise ValueError('Unordered timestamp')
        times.append(t)
        positions.append(float(Decimal(row[1])))
    return times,positions,hashlib.sha256(data).hexdigest()

def measure(path,native,dest):
    sys.path.insert(0,str(native.resolve()))
    import runner
    if Path(runner.__file__).parent!=native.resolve():raise RuntimeError('Wrong native suite')
    times,values,digest=load(path)
    dest.mkdir(parents=True,exist_ok=True)
    reports=[];skipped=[]
    # Non-overlapping one-second windows. First observation on/after each 100 ms tick.
    for i,start in enumerate(range(times[0],times[-1]-9*STEP+1,10*STEP)):
        ticks=[start+j*STEP for j in range(10)]
        indexes=[bisect.bisect_left(times,t) for t in ticks]
        if any(times[k]-t>15_000_000 for t,k in zip(ticks,indexes)):
            skipped.append(i)
            continue
        trace=[(round((times[k]-start)/1e9,6),values[k]) for k in indexes]
        result=runner.motion(trace,holdout=2)
        truth=trace[-2:]
        scores=[result['linear_mae_m'],result['accelerated_mae_m'],
                statistics.mean(abs(y-trace[7][1]) for _,y in truth)]
        if not all(math.isfinite(v) and v>=0 for v in scores):raise ValueError('Nonfinite model result')
        reports.append([i,*scores])
        if len(reports)==1:
            with (dest/'first-window.csv').open('w',newline='') as f:
                writer=csv.writer(f)
                writer.writerow(['time_s','position_m'])
                writer.writerows([(f'{x:.6f}',f'{y:.6f}') for x,y in trace])
            (dest/'first-result.json').write_text(json.dumps(result,indent=2))
    if not reports:raise ValueError('No valid windows')
    with (dest/'errors.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['window','velocity_mae_m','acceleration_mae_m','persistence_mae_m']);w.writerows(reports)
    names=['velocity','acceleration','persistence']
    summary=dict(sha256=digest,source_rows=len(times),windows=len(reports),skipped=skipped,holdout_points=2*len(reports),
                 mean_mae_m={n:statistics.mean(r[j+1] for r in reports) for j,n in enumerate(names)},
                 median_mae_m={n:statistics.median(r[j+1] for r in reports) for j,n in enumerate(names)},
                 lowest_error={n:sum(r[j+1]<min(v for k,v in enumerate(r[1:]) if k!=j) for r in reports) for j,n in enumerate(names)})
    summary['ties']=len(reports)-sum(summary['lowest_error'].values())
    (dest/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['dataset','native','out']:parser.add_argument(name,type=Path)
    args=parser.parse_args()
    measure(args.dataset,args.native,args.out)
