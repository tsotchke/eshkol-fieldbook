"""Package the verified browser pages and native engines without copying build caches."""
from pathlib import Path
import argparse,hashlib,json,os,platform,shutil,subprocess,sys,tarfile,tempfile,zipfile

ROOT=Path(__file__).resolve().parent

def package(field,tools,dest):
    system={'win32':'windows','darwin':'macos','linux':'linux'}[sys.platform]
    arch={'arm64':'arm64','aarch64':'arm64','amd64':'x64','x86_64':'x64'}[platform.machine().lower()]
    name='Eshkol-'+system+'-'+arch
    suffix='.exe' if system=='windows' else ''
    dest.mkdir(exist_ok=True,parents=True)
    samples={'examples/'+p.name:p for p in (tools/'examples').iterdir() if p.suffix in ('.csv','.json')}
    samples.update({'benchmarks/'+p.name:p for p in (ROOT/'benchmarks').iterdir() if p.suffix in ('.csv','.esk')})
    samples.update({'LICENSE':ROOT/'LICENSE','SUITE.md':ROOT/'SUITE.md'})
    pages={**samples,'index.html':ROOT/'tools/ui/index.html','Fieldbook.html':field/'Fieldbook.html',
           **{k+'.html':tools/(k+'.html') for k in ('motion','linkage','forecast')}}
    native=dict(samples)
    for build,engines,modules in [
        (field,['fieldbook-engine','fieldbook-compare'],['fieldbook.py','projects.py','comparison.py','series.py','stream_check.py','local.html']),
        (tools,['motion','linkage','forecast'],['runner.py','forecast.py','agent_server.py'])]:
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
        print('PASS restored',path.name,len(files),'files',flush=True)
        archives.append(path)
    (dest/'SHA256SUMS').write_bytes(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in archives).encode())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('field','models','out'):p.add_argument(arg,type=Path)
    a=p.parse_args()
    package(a.field.resolve(),a.models.resolve(),a.out.resolve())
