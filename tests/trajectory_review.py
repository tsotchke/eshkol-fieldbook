"""Replay the two or more whole report batches in the offline browser."""
from pathlib import Path
import json,sys
from playwright.sync_api import sync_playwright, expect

app=Path(sys.argv[1]).resolve()
folder=Path(sys.argv[2]).resolve()
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True,timeout=180000)
    page=browser.new_page(viewport={'width':1280,'height':1000},service_workers='block')
    page.set_default_timeout(90000)
    def el(k):return page.locator('#'+k)
    page.context.set_offline(True)
    page.goto(app.as_uri()+'#compare',timeout=150000)
    expect(el('compareMode')).to_be_enabled(timeout=90000)
    page.locator('#reviewBox > summary').click()
    count=0
    for file in sorted(folder.glob('windows-*.fieldbook.json')):
        saved=json.loads(file.read_text(encoding='utf8'))
        expected=json.loads(file.with_name(file.name.replace('fieldbook','report')).read_bytes())
        el('revFile').set_input_files(str(file))
        expect(el('revTitle')).to_have_value(saved['title'],timeout=120000)
        expect(el('revCount')).to_have_text('3 / 24 revisions')
        el('revReport').click()
        expect(el('saved')).to_be_visible()
        actual=json.loads(el('saved').input_value())
        assert actual==expected
        el('dismiss').click()
        count+=len(saved['baseline']['values'])
        print('PASS',saved['title'],[x['comparison']['outside'] for x in actual['revisions']],flush=True)
    assert count==json.loads((folder/'counts.json').read_text())['windows']
    browser.close()
