"""Exercise the same calibrated endpoint samples through all three execution paths."""
import csv,json,math,os,subprocess,sys
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
folder=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True,parents=True)
url=sys.argv[3] if len(sys.argv)>3 else (folder/'linkage.html').as_uri()

def same(a,b):
    if isinstance(b,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):same(x,y)
    elif isinstance(b,dict):
        assert set(a)==set(b),(a,b)
        for k in b:same(a[k],b[k])
    elif isinstance(b,(int,float)):assert math.isclose(a,b,abs_tol=1e-9,rel_tol=1e-8),(a,b)
    else:assert a==b,(a,b)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel=None if os.getenv('ESHKOL_CHROMIUM') else 'chrome',headless=True,timeout=180000)
    m=folder/'examples/measured.csv'
    native=subprocess.run([sys.executable,'-B',str(folder/'native/measured.py'),str(m),'--limit','1','--uncertainty','0.1'],capture_output=True,timeout=100)
    assert native.returncode==1,(native.stderr[:125],native.stdout[:150])
    report=json.loads(native.stdout)
    for width in [1280,390]:
        page=browser.new_page(viewport={'width':width,'height':990},service_workers='block')
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)[:160]))
        page.set_default_timeout(90000)
        res=page.goto(url,timeout=180000)
        if url.startswith('https://'):assert res.body()==(folder/'linkage.html').read_bytes()
        page.context.set_offline(True)
        el=lambda k:page.locator('#'+k)
        click=lambda k:el(k).click()
        def download(button):
            with page.expect_download(timeout=200000) as d:click(button)
            path=out/d.value.suggested_filename
            d.value.save_as(path)
            return path
        expect(el('engine')).to_contain_text('offline')
        page.locator('#observations > summary').click()
        click('measurementExample')
        print(width,el('measureState').text_content(),errors,flush=True)
        expect(el('measureState')).to_have_attribute('data-result','review')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        same(page.evaluate('measurement'),report)
        assert report['misses']==1 and report['uncertain']==1 and report['worst']==4
        for x,y,a,b,dist,lo,hi,state in report['rows']:
            assert math.isclose(math.hypot(a-x,b-y),dist,abs_tol=1e-10)
            assert math.isclose(lo,max(0,dist-.1),abs_tol=1e-10) and math.isclose(hi,dist+.1,abs_tol=1e-10)
        el('observations').scroll_into_view_if_needed()
        page.screenshot(path=out/f'measurements-{width}.png')
        if width==1280 and not url.startswith('https://'):
            sheet=list(csv.reader(download('template').read_text().splitlines()))
            assert len(sheet)==8 and all(row[2:]==['',''] for row in sheet[1:])
            same(json.loads(download('measureJSON').read_bytes()),report)
            result_csv=list(csv.reader(download('measureCSV').read_text().splitlines()))
            assert len(result_csv)==8 and result_csv[5][-1]=='review'
            src=download('measureSource')
            p=subprocess.run(['eshkol-run','-r',str(src)],cwd=out,capture_output=True,timeout=150)
            assert p.returncode==0,p.stderr[:120]
            same(json.loads(p.stdout),report)
            print('PASS actual template, results CSV, JSON and Eshkol source replay',flush=True)
        el('measureLimit').fill('1.3')
        assert el('measurementReport').is_hidden()
        click('measureRun');expect(el('measureState')).to_have_attribute('data-result','inconclusive')
        el('measureLimit').fill('1.4')
        click('measureRun');expect(el('measureState')).to_have_attribute('data-result','pass')
        el('measureRows').fill(m.read_text().replace('45,30,','46,30,',1))
        click('measureRun');expect(el('measureState')).to_contain_text('mismatch')
        assert el('measurementReport').is_hidden()
        el('measurementFile').set_input_files(str(m))
        expect(el('measureState')).to_contain_text('Loaded')
        click('measureRun');expect(el('measureState')).to_have_attribute('data-result','pass')
        el('lb').fill('71');assert el('measurementReport').is_hidden()
        click('run');assert page.evaluate('result.at_risk')==0
        assert not errors,errors
        print('PASS',width,'uncertainty boundaries, mismatched grid, file load, design edit',flush=True)
        page.close()
    browser.close()
