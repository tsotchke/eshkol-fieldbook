"""Exercise the shipped five-column benchmark, custom imports and recovery offline."""
import json,os,subprocess,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
cases=[root/'benchmarks'/f'run{i}.csv' for i in (1,2)]
p=subprocess.run([sys.executable,'-B',str(out/'native/series.py'),*map(str,cases),
                  '--x','elements','--y','write_us','--y','parse_us','--rtol','0.05'],
                 timeout=90,capture_output=True)
assert p.returncode==1,(p.stdout[:240],p.stderr[:180])
expected=json.loads(p.stdout)['metrics']
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,channel=None if os.getenv('ESHKOL_CHROMIUM') else 'chrome',timeout=180000)
    for width in (1280,390):
        page=browser.new_page(viewport={'width':width,'height':900})
        page.context.set_offline(True)
        page.set_default_timeout(60000)
        page.on('pageerror',lambda e:print(str(e)[:160]))
        page.goto((out/'Fieldbook.html').as_uri(),timeout=120000)
        el=lambda k:page.locator('#'+k)
        click=lambda k:el(k).click()
        expect(el('compareMode')).to_be_enabled(timeout=80000)
        click('compareMode')
        page.locator('#rawBox > summary').click()
        click('rawReset')
        expect(el('rawOutcome')).to_contain_text('8.15%')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        for n,key in enumerate(['rawA','rawB']):el(key).set_input_files(str(cases[n]))
        expect(el('rawRun')).to_be_enabled()
        expect(el('cmpRtol')).to_have_value('')
        el('cmpRtol').fill('0.05');el('cmpAtol').fill('0')
        for name in ['write_us','parse_us']:
            el('rawY').select_option(name)
            click('rawRun')
            expect(el('cmpStatus')).to_have_attribute('data-verdict',expected[name]['comparison']['status'])
            click('cmpJson')
            assert json.loads(el('saved').input_value())==expected[name]['comparison']
            click('dismiss')
            click('candidateCSV')
            assert [s.split(',') for s in el('saved').input_value().splitlines()]==expected[name]['after']
            click('dismiss')
        el('rawB').set_input_files(dict(name='bad.csv',mimeType='text/csv',buffer=b'x,x\n0,1\n1,2'))
        expect(el('rawInfo')).to_have_attribute('data-error','yes')
        assert el('rawRun').is_disabled() and el('cmpOutput').is_hidden()
        print('PASS',width,'Eshkol real repeated write and parse results equal, duplicate column rejected',flush=True)
        page.close()
    browser.close()
