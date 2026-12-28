"""Independent numerical checks on the compiled Eshkol programs and Python API."""
import importlib.util, json, math, subprocess, sys
from pathlib import Path
folder=Path(sys.argv[1]).resolve()
api=folder/'native/runner.py'
spec=importlib.util.spec_from_file_location('native_runner',api)
runner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
def near(x,y,tol=1e-8):
    assert math.isclose(x,y,abs_tol=tol,rel_tol=tol),(x,y)

def main():
    trace=[(10+t,round(1+2*t-4.9*t*t,6)) for t in (0,.2,.3,.65,1,1.2,1.6,2)]
    fit=runner.motion(trace,2)
    for name,v in [('y0_m',1),('v0_m_s',2),('a_m_s2',-9.8),('accelerated_mae_m',0)]:near(fit[name],v)
    changed=runner.motion(trace[:-1]+[(12,-99)],2)
    for name in ('y0_m','v0_m_s','a_m_s2'):near(changed[name],fit[name])
    assert changed['accelerated_mae_m']>20
    flat=runner.motion([(i,8) for i in range(60)],3)
    near(flat['linear_mae_m'],0)
    near(flat['a_m_s2'],0)
    print('PASS irregular timestamps, acceleration, withheld perturbation and 60-point flat trace')
    points=[(0,0),(30,0),(32,0),(90,120),(-90,-120),(168,0),(170,0),(180,0)]
    arm=runner.linkage(points,100,70,1)
    assert (arm['misses'],arm['at_risk'],arm['worst'])==(2,4,0)
    for x,y,r,nominal,margin,ex,ey in arm['rows']:
        near(r,math.hypot(x,y))
        near(nominal,min(r-30,170-r))
        near(margin,min(min(r-abs(a-b),a+b-r) for a in (99,101) for b in (69,71)))
        if nominal<0:assert ex is None and ey is None
        else:
            near(math.hypot(ex,ey),100)
            near(math.hypot(x-ex,y-ey),70)
    fold=runner.linkage([(0,0)],10,10)
    assert fold['misses']==0 and fold['rows'][0][-2:]==[10,0]
    empty=runner.linkage([(0,6)],5,5,4)
    assert empty['inner_mm']>empty['outer_mm'] and empty['at_risk']==1
    print('PASS tangencies, mirrored targets, origin, four tolerance corners and empty envelope')
    for model,flags in [('motion',['--holdout','2']),('linkage',['--a','100','--b','70','--tolerance','1'])]:
        p=subprocess.run([sys.executable,'-B',str(api),model,str(folder/'examples'/(model+'.csv')),*flags],timeout=60,capture_output=True)
        assert p.returncode==0,(p.stdout,p.stderr)
        obj=json.loads(p.stdout)
        assert obj['schema']=='eshkol.'+model+'/1'
        print('PASS',model,'native CLI',len(obj['rows']),'rows')
if __name__=='__main__':main()
