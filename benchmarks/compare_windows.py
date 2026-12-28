"""Turn every window's three errors into portable review histories.

The zero reference is the target error. No source trajectory is included.
"""
import argparse,csv,json,subprocess,sys
from decimal import Decimal,ROUND_HALF_EVEN
from datetime import date
from pathlib import Path

def convert(source,native,dest,limit,day):
    if not Decimal(limit).is_finite() or Decimal(limit)<0:
        raise ValueError('Supply a nonnegative absolute error limit in metres')
    date.fromisoformat(day)
    with source.open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    if len(rows)<2:raise ValueError('At least two windows are needed')
    x=[int(r['window']) for r in rows]
    if any(t<0 for t in x) or any(b<=a for a,b in zip(x,x[1:])):
        raise ValueError('Window numbers must be increasing nonnegative integers')
    dest.mkdir(exist_ok=True,parents=True)
    metrics=['persistence','velocity','acceleration']
    titles=['Last reading','Constant velocity','Constant acceleration']
    counts=dict.fromkeys(metrics,0)
    start=0
    while start<len(rows):
        n=min(60,len(rows)-start)
        if len(rows)-start==61:n=59
        batch=rows[start:start+n]
        ref=[[r['window'],'0'] for r in batch]
        doc={'schema':'fieldbook.review/1','title':f'Motion errors · windows {ref[0][0]} to {ref[-1][0]}',
             'x_unit':'window','y_unit':'m','baseline':{'date':day,'name':'Zero absolute error','values':ref},
             'revisions':[]}
        for i,metric in enumerate(metrics):
            values=[]
            for row in batch:
                value=Decimal(row[metric+'_mae_m'])
                if not value.is_finite() or value<0:raise ValueError('Invalid absolute error')
                y=str(value.quantize(Decimal('0.000001'),rounding=ROUND_HALF_EVEN))
                values.append([row['window'],y])
            doc['revisions'].append({'date':day,'name':titles[i],'values':values,'atol':limit,'rtol':'0',
                'reason':'Same withheld samples and illustrative error limit. Compare mean absolute errors rounded to one micrometre.'})
        file=dest/f'windows-{start:04d}.fieldbook.json'
        file.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        p=subprocess.run([sys.executable,'-B',str(native/'review.py'),str(file)],capture_output=True,timeout=180)
        if p.returncode not in (0,1):raise RuntimeError((p.stdout[:160],p.stderr[:160]))
        result=json.loads(p.stdout)
        for metric,inputs,r in zip(metrics,doc['revisions'],result['revisions'],strict=True):
            expected=sum(Decimal(v)>Decimal(limit) for _,v in inputs['values'])
            assert r['comparison']['outside']==expected
            counts[metric]+=expected
        (dest/f'windows-{start:04d}.report.json').write_bytes(p.stdout)
        start+=n
    summary={'windows':len(rows),'illustrative_limit_m':limit,'outside':counts}
    (dest/'counts.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('errors','native','out'):p.add_argument(arg,type=Path)
    p.add_argument('--limit-m',required=True)
    p.add_argument('--review-date',required=True)
    args=p.parse_args()
    convert(args.errors,args.native,args.out,args.limit_m,args.review_date)
