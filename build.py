#!/usr/bin/env python3
"""Build the offline page and local package. No downloads or compiler source edits."""
import argparse
import base64
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VM_REVISION = '44441fc123d1ad4249f29c615405ec7862439f01'


def contents(name):
    return (ROOT/name).read_text(encoding='utf-8')


def render(mode, eshkol):
    def vm_asset(name):
        if mode != 'wasm':
            return b''
        return subprocess.check_output(['git', '-C', str(eshkol), 'show',
                                        VM_REVISION+':site/static/eshkol-vm.'+name])
    def quoted(text):
        return json.dumps(text).replace('</', '<\\/')
    def pack(raw):
        return base64.b64encode(raw).decode('ascii')
    template = contents('ui/index.html')
    template = template.replace('@@REPEAT_PANEL@@',contents('ui/repeats.html'))
    template = template.replace('@@REPEAT_STYLE@@',contents('ui/repeats.css'))
    template = template.replace('@@REVIEW_PANEL@@',contents('ui/review.html'))
    template = template.replace('@@REVIEW_STYLE@@',contents('ui/review.css'))
    points = [[float(n) for n in line.split(',')] for line in
              contents('examples/pontius.csv').splitlines()]
    app = contents('ui/app.js.in')+'\n'+contents('ui/compare.js.in')
    app = app.replace('@@REVIEW_JS@@',contents('ui/review.js.in'))
    app = app.replace('@@REPEAT_JS@@', contents('ui/repeats.js.in'))
    app = app.replace('@@PROJECT_UI@@', contents('ui/project.js.in'))
    for key, value in {
        'REVIEW_EXAMPLE':quoted(json.loads(contents('examples/flow.review.json'))),
        'TIMINGS':quoted([contents(f'benchmarks/run{i}.csv') for i in (1,2)]),
        'STARTER':quoted(json.loads(contents('examples/starter.fieldbook.json'))),
        'COMPARE':quoted(contents('src/compare.esk')),
        'REFERENCE':quoted(contents('examples/baseline.csv').strip()),
        'REVISION':quoted(contents('examples/revision.csv').strip()),
        'PROGRAM':quoted(contents('src/model.esk')), 'CONTEXT':quoted(mode),
        'SAMPLE':quoted(points), 'WASM':pack(vm_asset('wasm')),
        'PACK':pack(subprocess.check_output(['git','-C',str(eshkol),'show',
            VM_REVISION+':site/static/eshkol-vm-modules.js']) if mode=='wasm' else b'')
    }.items():
        assert app.count('@@'+key+'@@') == 1
        app=app.replace('@@'+key+'@@',value)
    return (template.replace('@@NOTICE@@',contents('LICENSE').replace('-->', '-- >'))
            .replace('@@APP@@',app)
            .replace('@@ENGINE@@',vm_asset('js').decode().replace('</script','<\\/script')))


def desktop(out, eshkol, engine, test):
    app = out/'Fieldbook.app'
    mac = app/'Contents/MacOS'
    resources = app/'Contents/Resources'
    for d in [mac, resources]:
        d.mkdir(exist_ok=True, parents=True)
    shutil.copy2(engine,mac/'fieldbook-engine')
    shutil.copy2(engine.with_name('fieldbook-compare'),mac/'fieldbook-compare')
    shutil.copy2(ROOT/'LICENSE', resources)
    (resources/'index.html').write_text(render('mac',eshkol),encoding='utf-8')
    (app/'Contents/Info.plist').write_bytes(plistlib.dumps({
        'CFBundleName':'Fieldbook','CFBundleDisplayName':'Eshkol Fieldbook',
        'CFBundleExecutable':'Fieldbook', 'CFBundleIdentifier':'org.eshkol.fieldbook',
        'CFBundlePackageType':'APPL','CFBundleShortVersionString':'0.3.0',
        'CFBundleVersion':'1','LSMinimumSystemVersion':'13.0',
        'NSHighResolutionCapable':True, 'NSPrincipalClass':'NSApplication'}))
    subprocess.run(['swiftc','-O','-swift-version','5',str(ROOT/'mac/main.swift'),
                    '-o',str(mac/'Fieldbook')],cwd=out,check=True)
    # Intel linkers can emit unsigned helpers. Sign each nested executable first.
    for item in (mac/'fieldbook-engine', mac/'fieldbook-compare', app):
        subprocess.run(['codesign','--force','--sign','-',str(item)],check=True,cwd=out)
    subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True,cwd=out)
    if test:
        subprocess.run([str(mac/'Fieldbook'),'--self-test'],cwd=out,timeout=150,check=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True,help='Separate directory for build outputs')
    p.add_argument('--eshkol',type=Path,default=ROOT.parent/'eshkol')
    p.add_argument('--compiler',default='eshkol-run')
    p.add_argument('--mac',action='store_true',help='Build the macOS application')
    p.add_argument('--self-test',action='store_true',help='Run the macOS WebKit test')
    p.add_argument('--native-only',action='store_true')
    p.add_argument('--web-only',action='store_true')
    args=p.parse_args()
    if args.native_only and args.web_only or args.web_only and args.mac:
        p.error('Choose compatible targets')
    if args.mac and sys.platform!='darwin' or args.self_test and not args.mac:
        p.error('macOS and --mac are required for the app self-test')
    out=args.out.resolve()
    if out==ROOT:
        p.error('Use a separate directory for build outputs')
    out.mkdir(parents=True,exist_ok=True)
    (out/'tmp').mkdir(exist_ok=True)
    os.environ.update(TMPDIR=str(out/'tmp'),TEMP=str(out/'tmp'),TMP=str(out/'tmp'),
                      CLANG_MODULE_CACHE_PATH=str(out/'module-cache'),
                      SWIFT_MODULECACHE_PATH=str(out/'swift-cache'))
    if not args.native_only:
        (out/'Fieldbook.html').write_text(render('wasm',args.eshkol),encoding='utf-8',newline='\n')
    if args.web_only:
        return
    dest=out/'native'
    dest.mkdir(exist_ok=True)
    engine=dest/('fieldbook-engine.exe' if os.name=='nt' else 'fieldbook-engine')
    # A package is a distribution artifact. The build host's CPU is not a minimum requirement.
    env = dict(os.environ, ESHKOL_TARGET_CPU='generic', ESHKOL_TARGET_FEATURES='')
    src=out/'fieldbook-engine.esk'
    src.write_text(contents('src/input.esk')+'\n'+contents('src/model.esk'),encoding='utf-8')
    subprocess.run([args.compiler,'-o',str(engine),str(src)],cwd=out,check=True,env=env)
    comparison=dest/('fieldbook-compare.exe' if os.name=='nt' else 'fieldbook-compare')
    cmp_src=out/'fieldbook-compare.esk'
    cmp_src.write_text(contents('src/compare-input.esk')+'\n'+contents('src/compare.esk'),encoding='utf-8')
    subprocess.run([args.compiler,'-o',str(comparison),str(cmp_src)],cwd=out,check=True,env=env)
    (dest/'local.html').write_text(render('local',args.eshkol),encoding='utf-8')
    for name in ['fieldbook.py','comparison.py','projects.py','series.py','stream_check.py','review.py','LICENSE']:
        shutil.copy2(ROOT/name,dest)
    shutil.copytree(ROOT/'examples',dest/'examples',dirs_exist_ok=True)
    if args.mac:
        desktop(out,args.eshkol,engine,args.self_test)
    print('Fieldbook build at',out)


if __name__=='__main__':
    main()
