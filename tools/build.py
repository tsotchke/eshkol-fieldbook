"""Build either or both native applications and the offline WebAssembly pages."""
import argparse, base64, json, os, shutil, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VM_REVISION='44441fc123d1ad4249f29c615405ec7862439f01'
PARAMS={'motion':['holdout'],'linkage':['la','lb','err']}

def read(path):
    return (ROOT/path).read_text(encoding='utf8')

def model_source(model):
    parts=[]
    if model in ('motion','forecast'):
        parts.extend([read('src/'+model+'-setup.esk'),read('src/trajectory.esk')])
    return ''.join(parts)+read('src/'+model+'.esk')

def build_native(out,compiler):
    dest=out/'native'
    dest.mkdir(exist_ok=True)
    for caller in ('runner.py','agent_server.py','forecast.py','measured.py','prospective.py'):
        shutil.copy2(ROOT/caller,dest)
    for model,fields in list(PARAMS.items())+[('forecast',[]),('measured',[])]:
        prelude=read('src/native.in').replace('@NAME@',model).replace(
            '@PARAMETERS@','\n'.join(f'(define {key} (take-number))' for key in fields))
        if model in ('forecast','measured'):
            prelude=read('src/'+model+'-native.esk')
        source=out/(model+'.esk')
        source.write_text(prelude+'\n'+model_source(model),encoding='utf8')
        path=dest/(model+('.exe' if os.name=='nt' else ''))
        subprocess.run([compiler,'-o',str(path),str(source)],cwd=out,check=True,
                       env=dict(os.environ,ESHKOL_TARGET_CPU='generic',ESHKOL_TARGET_FEATURES=''))
        print('Built',path,flush=True)

def build_web(out,eshkol):
    def asset(name):
        return subprocess.check_output(['git','-C',str(eshkol),'show',
                                         VM_REVISION+':site/static/eshkol-vm'+name])
    base=read('ui/app.html')
    publication=read('ui/forecast.html')
    for key,data in [('VM',asset('.js').decode().replace('</script','<\\/script')),
                     ('WASM',base64.b64encode(asset('.wasm')).decode()),
                     ('MODULES',base64.b64encode(asset('-modules.js')).decode()),
                     ('LICENSE',read('../LICENSE').replace('-->','-- >'))]:
        base=base.replace('@@'+key+'@@',data)
        publication=publication.replace('@@'+key+'@@',data)
    for model,fields in PARAMS.items():
        spec=dict(name=model, fields=fields, source=model_source(model),
                  example=read('examples/'+model+'.csv'))
        ui=base
        if model=='linkage':
            spec.update(measured=model_source('measured'), measuredExample=read('examples/measured.csv'))
        extras={
            'CHECK_STYLE':read('ui/measured.css')+'\n',
            'CHECK_PANEL':read('ui/measured.html')+'\n',
            'CHECK_SCRIPT':read('ui/measured.js')+'\n',
            'CHECK_CLEAR':'\n  if(window.invalidateMeasurement)window.invalidateMeasurement();'
        }
        for key,val in extras.items():
            marker='@@'+key+'@@'
            if ui.count(marker)!=1:
                raise ValueError('Missing template marker '+marker)
            ui=ui.replace(marker,val if model=='linkage' else '')
        result=ui.replace('@@SPEC@@',json.dumps(spec).replace('<','\\u003c'))
        result=result.replace('@@TITLE@@',model.title())
        (out/(model+'.html')).write_text(result,encoding='utf-8',newline='\n')
        print('Built',model+'.html',flush=True)

    examples=json.loads(read('examples/experiments.json'))
    def quote(data):
        return json.dumps(data,allow_nan=False).replace('<','\\u003c')
    # Package the actual saved predictions. Never replace them with a later fit.
    folder=ROOT.parent/'studies'/'battery-20261228'
    def load_study(name):
        return json.loads((folder/name).read_text(encoding='utf8'))
    plan={'schema':'eshkol.prospective-plan/1',
          'created_utc':load_study('registration.json')['created_utc'],
          'project':load_study('before.json'),'predictions':load_study('predictions.json')}
    study={'schema':'eshkol.forecast-lesson/1','plan':plan,
           'readings':(folder/'observations.csv').read_text(encoding='utf8')}
    for ext in ('css','html','js'):
        publication=publication.replace('@@BATCH_'+ext.upper()+'@@',read('ui/prospective.'+ext))
        publication=publication.replace('@@INSTRUMENT_'+ext.upper()+'@@',read('ui/instrument.'+ext))
    publication=publication.replace('@@STUDY@@',quote(study))
    publication=publication.replace('@@KERNEL@@',quote(model_source('forecast')))
    publication=publication.replace('@@EXAMPLES@@',quote(examples))
    publication=publication.replace('@@INITIAL@@',quote(examples[0]))
    (out/'forecast.html').write_text(publication,encoding='utf-8',newline='\n')
    print('Built forecast.html')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--eshkol',type=Path,default=ROOT.parent.parent/'eshkol')
    p.add_argument('--compiler',default='eshkol-run')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--web-only',action='store_true')
    g.add_argument('--native-only',action='store_true')
    args=p.parse_args()
    out=args.out.resolve()
    if out==ROOT: p.error('Choose a separate output directory')
    out.mkdir(exist_ok=True,parents=True)
    shutil.copy2(ROOT.parent/'LICENSE',out)
    shutil.copytree(ROOT/'examples',out/'examples',dirs_exist_ok=True)
    if not args.web_only:build_native(out,args.compiler)
    if not args.native_only:build_web(out,args.eshkol.resolve())
if __name__=='__main__':main()
