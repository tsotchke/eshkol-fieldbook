"""Use the browser to write and reopen a review, then verify all counterfactuals via the CLI."""
import json,os,sys,subprocess
from pathlib import Path
from playwright.sync_api import expect,sync_playwright

build=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)

def check(browser,width):
    page=browser.new_page(viewport={"width":width,"height":1000},service_workers="block")
    page.set_default_timeout(60000)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.context.set_offline(True)
    def el(k):return page.locator('#'+k)
    def click(k):el(k).click()
    def export(k):
        click(k)
        expect(el('saved')).to_be_visible()
        value=el('saved').input_value()
        click('dismiss')
        expect(el('saved')).to_be_hidden()
        return value
    def upload(text):
        el('revFile').set_input_files({'name':'sample.json','mimeType':'application/json','buffer':text.encode()})
    try:
        page.goto((build/'Fieldbook.html').as_uri(),timeout=150000)
        expect(el('compareMode')).to_be_enabled(timeout=120000)
        assert page.evaluate('new Set([...document.querySelectorAll("[id]")].map(e=>e.id)).size === document.querySelectorAll("[id]").length')
        click('compareMode')
        page.locator('#reviewBox > summary').click()
        click('revExample')
        expect(el('revCount')).to_have_text('3 / 24 revisions')
        expect(el('revWhy')).to_contain_text('Only the readings changed')
        expect(el('revOldRule')).to_contain_text('Review')
        expect(el('revOldData')).to_contain_text('Pass')
        el('revSelect').select_option('1')
        expect(el('revWhy')).to_contain_text('Only the limits changed')
        expect(el('revOldRule')).to_contain_text('Review')
        expect(el('revOldData')).to_contain_text('Pass')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=out/('review-'+str(width)+'.png'))
        el('revSelect').select_option('2')
        el('cmpNew').fill('500,4.02\n1000,7.95\n1500,12.01')
        el('revName').fill('Repeat B')
        el('revJustification').fill('Repeat after settling, same requirements')
        click('revAdd')
        expect(el('revStatus')).to_have_attribute('data-error','true')
        click('cmpRun')
        expect(el('cmpStatus')).to_have_attribute('data-verdict','pass')
        click('revAdd')
        expect(el('revCount')).to_have_text('4 / 24 revisions')
        saved=export('revSave')
        result=json.loads(export('revReport'))
        assert result['status']=='pass'
        assert result['revisions'][3]['previous_data']=='review'
        assert result['revisions'][3]['previous_rule']=='pass'
        assert json.loads(saved)['y_unit']=='L/min'
        path=out/('history-'+str(width)+'.json')
        path.write_text(saved,encoding='utf8')
        cli=subprocess.run([sys.executable,'-B',str(build/'native/review.py'),str(path)],capture_output=True,timeout=150)
        assert cli.returncode==0 and json.loads(cli.stdout)==result,(cli.stdout[:120],cli.stderr[:90])
        for bad in (saved.replace('{','{"title":"bad",',1),saved.replace("2026-12-01","2026-02-30"),saved.replace('["500"','["550"',1)):
            upload(bad)
            expect(el('revStatus')).to_have_attribute('data-error','true')
            expect(el('revOpen')).to_be_enabled()
            assert export('revSave')==saved
        click('revClear')
        expect(el('revPast')).to_be_hidden()
        upload(saved)
        expect(el('revCount')).to_have_text('4 / 24 revisions')
        assert json.loads(export('revReport'))==result
        el('cmpRef').fill('500,4\n1000,8.01\n1500,12'); click('cmpRun')
        el('revName').fill('X');el('revJustification').fill('Reject changed reference')
        click('revAdd')
        expect(el('revStatus')).to_contain_text('baseline changed')
        assert not errors,errors
        print('PASS',width,'replay, changed limits, changed data, stale and corrupt input, native parity',flush=True)
    except Exception:
        print('diagnostic',errors[:3],el('revStatus').text_content()[:160] if el('revStatus').count() else 'missing review panel',flush=True)
        raise
    finally:
        page.close()

with sync_playwright() as pw:
    b=pw.chromium.launch(channel=None if os.getenv('FIELDBOOK_CHROMIUM') else 'chrome',headless=True,timeout=180000)
    for w in (1280,390):check(b,w)
    b.close()
