"""Author an experiment offline, move it and replay it on two hosts."""
import json, math, os, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
build = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True,parents=True)

def same(a,b):
    if isinstance(b,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):same(x,y)
    elif isinstance(b,dict):
        assert set(a)==set(b),(a,b)
        for k in b:same(a[k],b[k])
    elif isinstance(b,(int,float)):
        assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8),(a,b)
    else:assert a==b,(a,b)

def page_for(browser, file, width):
    page=browser.new_page(viewport={'width':width,'height':950},service_workers='block')
    page.on('pageerror',lambda e:print('Page error',str(e)[:150],flush=True))
    page.context.set_offline(True)
    page.set_default_timeout(60000)
    page.goto(file.as_uri(),timeout=160000)
    page.wait_for_function("document.getElementById('engine').textContent.indexOf('Starting')<0",timeout=90000)
    assert 'offline' in page.locator('#engine').inner_text(),page.locator('#error').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    return page

def replay(file):
    p=subprocess.run([sys.executable,'-B',str(build/'native/forecast.py'),str(file)],capture_output=True,timeout=100)
    assert p.returncode==0,(p.stdout[:180],p.stderr[:180])
    return json.loads(p.stdout)['rounds']

def run(browser):
    page=page_for(browser,build/'forecast.html',1280)
    box=lambda k:page.locator('#'+k)
    click=lambda k:box(k).click()
    def save(key,name):
        with page.expect_download(timeout=180000) as obj:click(key)
        path=out/name
        obj.value.save_as(path)
        return path
    assert page.evaluate('entries[0].data.pick')==0
    assert page.evaluate('entries[0].data.score') is None
    page.screenshot(path=out/'forecast.png',full_page=True)
    print('PASS first forecast prefers the earlier, cheaper offer',flush=True)
    box('gallery').select_option('1');click('reset')
    assert page.evaluate('entries[0].data.pick')==-1
    box('gallery').select_option('2');click('reset')
    assert page.evaluate('entries[0].data.score.within_limit')=='neither'
    assert page.evaluate('entries[1].trace.length')==5
    print('PASS abstention and explicit counterexample',flush=True)
    click('new')
    question='What if the reading is 16? <test> & $1'
    box('question').fill(question)
    box('history').fill('0,0\n1,1\n2,4\n3,9')
    box('offers').fill('4,1\n5,10')
    box('tolerance').fill('0.1')
    click('plan')
    assert box('history').get_attribute('readonly') is not None
    before=save('project','before.json')
    lesson=save('lesson','lesson.html')
    first=replay(before)
    same(first,page.evaluate('entries.map(r=>r.data)'))
    page.close()
    page=page_for(browser,lesson,390)
    assert box('question').input_value()==question
    assert box('record').is_enabled()
    assert page.evaluate('current.rounds[0].observation') is None
    box('observed').fill('16');click('record')
    assert page.evaluate('entries[0].data.score.within_limit')=='acceleration'
    assert box('record').is_disabled()
    click('next');box('offers').fill('5,1\n6,2');click('plan')
    assert page.evaluate('entries.length')==2
    box('observed').fill('100');click('record')
    after=save('project','after.json')
    compiled=replay(after)
    same(compiled,page.evaluate('entries.map(r=>r.data)'))
    same(first[0]['choices'],compiled[0]['choices'])
    assert compiled[1]['score']['within_limit']=='neither'
    assert json.loads(before.read_bytes())['rounds'][0]['observation'] is None
    print('PASS actual saved HTML lesson at 390 px, two native round trips and unchanged earlier prediction',flush=True)
    doc=page.evaluate('current')
    for bad in [dict(doc,result='pass'),dict(doc,rounds=[dict(doc['rounds'][0],observation=None),doc['rounds'][1]])]:
        box('file').set_input_files(dict(name='bad.json',mimeType='application/json',buffer=json.dumps(bad).encode()))
        expect(box('error')).to_be_visible()
        assert page.evaluate('current')==doc
    box('file').set_input_files(str(before))
    expect(box('record')).to_be_enabled()
    assert page.evaluate('entries.length')==1
    print('PASS invalid input rejected without partial update and original file reopened',flush=True)
    page.close()

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel=None if os.getenv('ESHKOL_CHROMIUM') else 'chrome',headless=True,timeout=180000)
    run(browser)
    browser.close()
