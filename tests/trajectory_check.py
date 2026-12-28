"""Independent least-squares check for every scored EuRoC window."""
from pathlib import Path
import csv,sys,numpy as np
data=Path(sys.argv[1]); dest=Path(sys.argv[2])
with data.open() as stream:
    r=csv.reader(stream);next(r)
    raw=[(int(row[0]),float(row[1])) for row in r if row]
ticks=np.arange(0,raw[-1][0]-raw[0][0]+1,100_000_000,dtype=np.int64)
times=np.array([q[0]-raw[0][0] for q in raw],dtype=np.int64)
pos=np.array([q[1] for q in raw])
checks=[]
for j in range(len(ticks)//10):
    block=ticks[j*10:j*10+10]; idx=np.searchsorted(times,block)
    if np.any(times[idx]-block>15_000_000):continue
    ts=np.round((times[idx]-block[0])/1e9,6)
    y=pos[idx]
    errors=[]
    for degree in (1,2):
        design=np.vander(ts,degree+1,increasing=True)
        coeff=np.linalg.lstsq(design[:8],y[:8],rcond=None)[0]
        errors.append(float(np.abs(y[8:]-design[8:]@coeff).mean()))
    checks.append([j,*errors,float(np.abs(y[8:]-y[7]).mean())])
native=np.loadtxt(dest/'errors.csv',skiprows=1,delimiter=',',ndmin=2)
assert len(native)==len(checks)==115
err=np.max(np.abs(np.array(checks)-native))
assert err<1e-10,err
print('PASS',len(checks),'windows and three errors per window, maximum difference in m',err)
