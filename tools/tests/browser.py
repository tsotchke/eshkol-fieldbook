"""Run both tools offline, compare native and browser reports, exercise edits."""
import json,math,sys,os,subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

build=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
dest.mkdir(exist_ok=True,parents=True)
def compare(actual,expected):
    if isinstance(actual,list):
        assert len(actual)==len(expected)
        for a,b in zip(actual,expected):compare(a,b)
    elif isinstance(actual,dict):
        assert actual.keys()==expected.keys()
        for k in actual:compare(actual[k],expected[k])
    elif isinstance(actual,(int,float)):
        assert math.isclose(actual,expected,rel_tol=1e-8,abs_tol=1e-9),(actual,expected)
    else:assert actual==expected,(actual,expected)

def test(page,model,width):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)[:220]))
    page.set_default_timeout(60000)
    p=lambda k:page.locator('#'+k)
    page.goto((build/(model+'.html')).as_uri(),timeout=120000)
    page.context.set_offline(True)
    page.wait_for_function("document.getElementById('engine').textContent!=='Starting Eshkol…'||document.getElementById('error').textContent",timeout=60000)
    print(model,width,p('state').inner_text(),p('error').text_content()[:140],errors,flush=True)
    assert not errors and p('json').is_enabled()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    report=page.evaluate("result")
    (dest/f'{model}-{width}.json').write_text(json.dumps(report,indent=2))
    assert p('code').text_content().endswith((Path(__file__).resolve().parents[1]/'src'/(model+'.esk')).read_text())
    (dest/f'{model}-{width}.esk').write_text(p('code').text_content())
    page.screenshot(path=dest/f'{model}-{width}.png',full_page=True)
    if model=='motion':
        assert abs(report['a_m_s2']+9.8)<0.15 and report['linear_mae_m']>report['accelerated_mae_m']
        p('data').fill('0,0\n1,1\n2,4\n3,9\n4,16\n5,25')
        assert p('json').is_disabled()
        p('run').click()
        assert abs(page.evaluate('result.a_m_s2')-2)<1e-9
        p('data').fill('0,0\n1,1\n1,5\n3,9\n4,16\n5,25')
        p('run').click()
        assert p('json').is_disabled() and 'increasing' in p('error').inner_text()
    else:
        assert report['at_risk']==1 and report['misses']==0
        assert page.evaluate("profiles(100,70)").count('CIRCLE')==4
        p('err').fill('0');p('run').click()
        assert page.evaluate('result.at_risk')==0
        if width==1280:
            before=p('data').input_value()
            point=page.evaluate("""() => {const p=new DOMPoint(320+45*scale,180-30*scale).matrixTransform(el('chart').getScreenCTM());return [p.x,p.y]}""")
            page.mouse.move(*point);page.mouse.down();page.mouse.move(point[0]+21,point[1]-16,steps=2);page.mouse.up()
            assert p('data').input_value()!=before and p('json').is_enabled()
        p('data').fill('0,0\n180,0\n30,0\n90,-120')
        p('run').click()
        assert page.evaluate('result.misses')==2 and page.evaluate('result.rows[0][5]') is None
        p('err').fill('70');p('run').click()
        assert p('cad').is_disabled() and p('error').is_visible()
    p('reset').click()
    p('file').set_input_files(str(build/'examples'/(model+'.csv')))
    expect(p('credit')).to_have_text('Custom inputs',timeout=60000)
    expect(p('json')).to_be_enabled()
    compare(page.evaluate('result'),report)
    assert not errors,errors
    if width==1280:
        args=['--holdout','2'] if model=='motion' else ['--a','100','--b','70','--tolerance','1']
        cmd=[sys.executable,'-B',str(build/'native/runner.py'),model,str(build/'examples'/(model+'.csv'))]+args
        reference=json.loads(subprocess.check_output(cmd,timeout=90))
        compare(report,reference)
    print('PASS',model,width,'file import, edits, validation, report and Eshkol source',flush=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,channel=None if os.environ.get('ESHKOL_CHROMIUM') else 'chrome',timeout=180000)
    for width in [1280,390]:
        for model in ['motion','linkage']:
            page=browser.new_page(viewport={'width':width,'height':1000},service_workers='block')
            page.route('**/*',lambda r:r.abort() if r.request.url.startswith(('http://','https://')) else r.continue_())
            test(page,model,width)
            page.close()
    browser.close()
