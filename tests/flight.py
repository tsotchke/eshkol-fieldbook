"""Exercise the published article locally or via HTTPS, then go offline."""
from pathlib import Path
import sys,os,hashlib
from playwright.sync_api import sync_playwright,expect
local=Path(sys.argv[1]).resolve()
url=sys.argv[2] if len(sys.argv)>2 else local.as_uri()
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True,timeout=180000)
    for width in (1280,390):
        page=browser.new_page(viewport={'width':width,'height':950},service_workers='block')
        page.set_default_timeout(90000)
        page.on('pageerror',lambda e:print('Page error',str(e)[:130],flush=True))
        response=page.goto(url,timeout=120000)
        page.context.set_offline(True)
        if url.startswith('https://'):assert response.body()==local.read_bytes()
        el=lambda n:page.locator('#'+n)
        cards=page.locator('#flightModels button')
        expect(cards).to_have_count(3,timeout=90000)
        expect(el('flightWhich')).to_have_text('Constant acceleration')
        assert page.locator('#flightModels b').all_text_contents()==['62 / 115','46 / 115','12 / 115']
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        expect(el('cmpCount')).to_have_text('3 of 60')
        if width==1280:page.screenshot(path=local.parent/'article.png')
        el('flightBatch').select_option('1')
        expect(el('cmpCount')).to_have_text('9 of 55')
        cards.nth(0).click()
        expect(el('cmpCount')).to_have_text('28 of 55')
        el('flightLimit').fill('1')
        expect(cards).to_have_count(0)
        el('flightApply').click()
        expect(cards).to_have_count(3,timeout=90000)
        assert page.locator('#flightModels b').all_text_contents()==['0 / 115']*3
        el('flightLimit').fill('-1');el('flightApply').click()
        expect(cards).to_have_count(0)
        expect(el('flightMessage')).to_contain_text('nonnegative')
        print('PASS',width,url,'all 115 windows, 3 models, 2 thresholds and negative control',flush=True)
        page.close()
    browser.close()
