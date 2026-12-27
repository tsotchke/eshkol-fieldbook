"""Full-row native/WASM comparison and a real browser download, entirely offline."""
import os
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from playwright.sync_api import sync_playwright, expect

def test(out):
    out = out.resolve()
    sys.path.insert(0,str(out/'native'))
    import fieldbook
    examples = out/'native/examples'
    tests = [
        (examples/'pontius.csv').read_text(),
        (examples/'example.csv').read_text(),
        '-2,-1\n-1,-2\n-0.25,-2.75\n1,-4\n2,-5',
        '0.01,0.002\n0.05,0.001\n0.512,0.005\n2.75,0.01\n3.3,0.08\n5.0,0.092',
        '\n'.join(f'{i},{i*i}' for i in range(60))
    ]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel=None if os.environ.get('FIELDBOOK_CHROMIUM') else 'chrome',headless=True,timeout=180000,
                                   args=['--disable-background-networking'])
        page=browser.new_page(accept_downloads=True,service_workers='block')
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file://','data:')) else r.abort())
        page.set_default_timeout(45000)
        page.goto((out/'Fieldbook.html').as_uri())
        count=0
        for case in tests:
            page.locator('#input').click()
            page.locator('#pairs').fill(case)
            page.locator('#apply').click()
            expect(page.locator('#status')).to_contain_text('ready',timeout=30000)
            table=[r.split(',') for r in case.strip().splitlines()]
            native,rc=fieldbook.check(1,None,table)
            if rc:raise AssertionError('missing native numerical result')
            got=page.evaluate('() => ({rows:rows.slice(1),best})')
            assert got['best']==native['recommended']
            assert len(got['rows'])==len(table)-2
            for expected,actual in zip(native['rows'],got['rows'],strict=True):
                for a,b in zip(expected,actual,strict=True):
                    assert math.isclose(a,b,rel_tol=1e-11,abs_tol=1e-13),(a,b)
                count+=1
            print('PASS',len(table),'rows, recommended index',got['best'],flush=True)
        page.locator('#reset').click()
        page.locator('#hint').click()
        page.locator('#take').click()
        page.locator('#limit').fill('0.0001')
        page.locator('#makeCheck').click()
        with page.expect_download(timeout=60000) as event:
            page.locator('#download').click()
        path=out/'ui-tests'/'actual-download.esk'
        event.value.save_as(path)
        assert path.read_bytes()==(out/'ui-tests'/'native-review.esk').read_bytes()
        page.locator('#dismiss').click()
        page.locator('#compareMode').click()
        expect(page.locator('#cmpStatus')).to_have_attribute('data-verdict','review')
        for btn,exported,prev in [('cmpSave','baseline.fieldbook.json','native-rule.json'),
                                  ('cmpEsk','comparison.esk','native-compare.esk'),
                                  ('cmpJson','comparison.json','native-compare.json')]:
            page.locator('#'+btn).click()
            with page.expect_download(timeout=60000) as event:
                page.locator('#download').click()
            assert event.value.suggested_filename==exported
            path=out/'ui-tests'/exported
            event.value.save_as(path)
            assert path.read_bytes()==(out/'ui-tests'/prev).read_bytes()
            page.locator('#dismiss').click()
        print('PASS baseline, comparison program and JSON downloads')
        expect(page.locator('#exportBox')).to_be_hidden()
        page.locator('#projectMode').click()
        page.locator('#projectExample').click()
        expect(page.locator('#projectStatus')).to_have_attribute('data-grade','review',timeout=30000)
        for btn,name,source in [('projectSave','project.fieldbook.json','native-project.fieldbook.json'),
                                ('projectReport','project-result.json','native-project-result.json')]:
            page.locator('#'+btn).click()
            with page.expect_download(timeout=60000) as event:
                page.locator('#download').click()
            assert event.value.suggested_filename==name
            dest=out/'ui-tests'/name
            event.value.save_as(dest)
            assert dest.read_bytes()==(out/'ui-tests'/source).read_bytes()
            page.locator('#dismiss').click()
        print('PASS downloaded project and report match local app')
        browser.close()
    print('PASS',count,'fits,',count*5,'fields and downloaded file equality',flush=True)

if __name__=='__main__':
    if not __debug__:raise SystemExit('Tests require assertions')
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path)
    test(p.parse_args().build)
