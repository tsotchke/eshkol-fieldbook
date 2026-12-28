"""Package the verified browser pages and native engines without copying build caches."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,sys,tarfile,tempfile,zipfile
from importlib.util import spec_from_file_location, module_from_spec

ROOT=Path(__file__).resolve().parent

def target(field,tools):
    # Reuse the binary reader that also checks the shipping Fieldbook CLI.
    spec = spec_from_file_location("fieldbook_package",ROOT/"tests"/"package.py")
    inspector = module_from_spec(spec)
    spec.loader.exec_module(inspector)
    targets = set()
    for folder, names in ((field, ("fieldbook-engine","fieldbook-compare")),
                          (tools, ("motion","linkage","forecast","measured"))):
        for name in names:
            paths = [folder/"native"/(name+ext) for ext in ("",".exe")]
            files = [p for p in paths if p.is_file()]
            if len(files)!=1:
                raise ValueError(f"Expected one executable for {name}")
            targets.add(inspector.cpu(files[0]))
    if len(targets)!=1:
        raise ValueError(f"Cannot combine targets {sorted(targets)}")
    return targets.pop()


def package(field,tools,dest):
    selected=target(field,tools)
    system=selected.split("-")[0]
    name="Eshkol-"+selected
    suffix='.exe' if system=='windows' else ''
    dest.mkdir(exist_ok=True,parents=True)
    samples={'examples/'+p.name:p for p in (tools/'examples').iterdir() if p.suffix in ('.csv','.json')}
    samples.update({'benchmarks/'+p.name:p for p in (ROOT/'benchmarks').iterdir() if p.suffix in ('.csv','.esk')})
    samples.update({'LICENSE':ROOT/'LICENSE','SUITE.md':ROOT/'SUITE.md'})
    samples['examples/flow.review.json']=ROOT/'examples/flow.review.json'
    pages={**samples,'index.html':ROOT/'tools/ui/index.html','Fieldbook.html':field/'Fieldbook.html',
           **{k+'.html':tools/(k+'.html') for k in ('motion','linkage','forecast')}}
    native=dict(samples)
    for build,engines,modules in [
        (field,['fieldbook-engine','fieldbook-compare'],['fieldbook.py','projects.py','comparison.py','series.py','stream_check.py','review.py','local.html']),
        (tools,['motion','linkage','forecast','measured'],['runner.py','forecast.py','agent_server.py','measured.py','prospective.py'])]:
        for filename in modules+[k+suffix for k in engines]:
            native[filename]=build/'native'/filename
    for csv in (field/'native/examples').glob('*'):
        if csv.is_file():native['examples/'+csv.name]=csv
    for lib in (field/'native/lib').glob('*'):
        if lib.is_file(): native['lib/'+lib.name]=lib
    archives=[]
    for browser,files in [(True,pages),(False,native)]:
        path=dest/('Eshkol-offline.zip' if browser else name+('.zip' if system=='windows' else '.tar.gz'))
        if path.suffix=='.zip':
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                for key,f in sorted(files.items()):
                    entry=zipfile.ZipInfo(key,(2026,1,1,0,0,0))
                    z.writestr(entry,f.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
        else:
            with tarfile.open(path,'w:gz') as t:
                for key,f in sorted(files.items()):t.add(f,arcname=key,recursive=False)
        restored=Path(tempfile.mkdtemp(dir=dest.parent,prefix='verify-'))
        shutil.unpack_archive(path,restored)
        for key,f in files.items():
            if (restored/key).read_bytes()!=f.read_bytes():raise RuntimeError(key)
        if not browser:
            def call(*args,rc=0):
                q=subprocess.run([sys.executable,'-B',*args],cwd=restored,capture_output=True,timeout=90)
                if q.returncode!=rc:raise RuntimeError((args,q.stdout[:200],q.stderr[:200]))
                return json.loads(q.stdout)
            a=call('runner.py','motion','examples/motion.csv')
            b=call('runner.py','linkage','examples/linkage.csv','--a','100','--b','71','--tolerance','1')
            c=call('series.py','benchmarks/run1.csv','benchmarks/run2.csv','--x','elements','--y','write_us','--y','parse_us','--rtol','0.05',rc=1)
            d=call('forecast.py','examples/cart.json')
            assert a['train']==9 and b['at_risk']==0 and c['metrics']['parse_us']['comparison']['status']=='pass'
            assert d['rounds'][0]['pick']==0
            measured_report=call('measured.py','examples/measured.csv','--limit','1','--uncertainty','0.1',rc=1)
            assert measured_report['misses']==1 and measured_report['uncertain']==1
            history=call('review.py','examples/flow.review.json',rc=1)
            assert [r['comparison']['status'] for r in history['revisions']]==['review','pass','review']
            assert history['revisions'][1]['previous_rule']=='review'
        print('PASS restored',path.name,len(files),'files',flush=True)
        archives.append(path)
    (dest/'SHA256SUMS').write_bytes(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in archives).encode())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('field','models','out'):p.add_argument(arg,type=Path)
    a=p.parse_args()
    package(a.field.resolve(),a.models.resolve(),a.out.resolve())
