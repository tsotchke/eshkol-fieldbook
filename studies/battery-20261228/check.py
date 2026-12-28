"""Verify fixed forecasts in an offline lesson or the exact deployed page."""
import json,sys,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from score import HERE, read, close
source=Path(sys.argv[1]).resolve()
url=sys.argv[2] if len(sys.argv)>2 else source.as_uri()
expected=read(HERE/'predictions.json')['rounds'][0]
result=read(HERE/'results.json')
with sync_playwright() as client:
    b=client.chromium.launch(channel=None if os.environ.get('ESHKOL_CHROMIUM') else 'chrome',headless=True,timeout=180000)
    for width in [1280,390]:
        p=b.new_page(viewport={'width':width,'height':960},service_workers='block')
        p.set_default_timeout(80000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        res=p.goto(url,timeout=160000)
        if url.startswith('https://'):assert res.status==200 and res.body()==source.read_bytes()
        p.context.set_offline(True)
        def el(k):return p.locator('#'+k)
        p.wait_for_function('document.getElementById("engine").textContent.indexOf("Starting")<0',timeout=80000)
        assert 'offline' in el('engine').inner_text(),(el('error').inner_text(),errors)
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert el('frozenRows').inner_text().count('Hidden')==2
        assert close(p.evaluate('entries[0].data'),expected)
        el('unblind').click()
        means=result['mean_absolute_error_m']
        for value in means.values():
            expect(el('overall')).to_contain_text(f"{value*100:.2f} cm")
        for i,test in enumerate(result['rows']):
            p.locator('#frozenRows button').nth(i).click()
            r=p.evaluate('entries[0].data')
            assert close(r['choices'],expected['choices'])
            assert close(r['score']['linear_error_m'],test['absolute_error_m']['velocity'])
            assert close(r['score']['accelerated_error_m'],test['absolute_error_m']['acceleration'])
            assert r['score']['within_limit']==test['within_limit']
        p.screenshot(path=source.parent/f'water-{width}.png')
        el('blind').click()
        assert close(p.evaluate('entries[0].data'),expected)
        assert el('frozenRows').inner_text().count('Hidden')==2 and not errors
        print('PASS',width,'predictions, reveal, both scores, mean errors and return to original document',flush=True)
        p.close()
    b.close()
