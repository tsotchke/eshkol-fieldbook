"""Check the actual offline UI and the local native browser frontend."""
import argparse, json, re, subprocess, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def exercise(browser, url, out, name, width, native):
    errors = []
    page = browser.new_page(viewport={"width":width,"height":900}, service_workers="block")
    page.set_default_timeout(30000)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile('^https?://'), lambda r: r.continue_() if native and
               r.request.url == url else r.abort())
    elem = lambda q:page.locator('#'+q)
    text = lambda q:elem(q).text_content()
    click = lambda q:elem(q).click()
    def loaded():
        expect(elem('input')).to_be_enabled(timeout=30000)
        assert 'ready' in text('status'),(text('status'),errors)
    def export(btn, filename):
        click(btn)
        elem('saved').wait_for(state='visible')
        value=elem('saved').input_value()
        (out/filename).write_text(value)
        assert elem('download').get_attribute('href').startswith('data:text/plain;')
        click('dismiss')
        return value
    print('Loading',name,flush=True)
    try:
        page.goto(url)
        loaded()
        assert ('Native' if native else 'WASM') in text('status')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        click('hint');click('take')
        assert '1,500,000' in text('at') and '96.2%' in text('headline')
        elem('limit').fill('-1')
        assert elem('makeCheck').is_disabled() and elem('json').is_disabled()
        elem('limit').fill('0.0002')
        assert 'Pass' in text('verdict')
        page.screenshot(path=str(out/(name+'.png')),full_page=True)
        export('makeCheck',name+'-pass.esk')
        elem('limit').fill('0.0001')
        assert 'Review' in text('verdict')
        export('makeCheck',name+'-review.esk')
        d=json.loads(export('json',name+'.json'))
        assert d['status']=='review' and d['index']==9 and d['recommended']==9 and d['holdout']==17
        assert abs(d['fitted_mae']-0.00016780632954940648)<1e-14
        click('input')
        elem('pairs').fill('0,0\n1,1\n1,2\n3,3\n4,4')
        click('apply');assert 'strictly' in text('issue')
        elem('loader').set_input_files(str(Path(__file__).resolve().parents[1]/'examples/example.csv'))
        expect(elem('pairs')).to_have_value(re.compile('1[.]45'))
        click('apply');loaded();click('hint');click('take')
        assert '22.2%' in text('headline') and '3 tests' in text('testCount')
        export('save',name+'-custom.esk')
        click('input');elem('pairs').fill('-2,-1\n-1,-2\n-0.25,-2.75\n1,-4\n2,-5')
        click('apply');loaded();click('hint');click('take')
        assert text('headline')=='No change' and 'x = -0.25' in text('at')
        click('reset');loaded()
        assert 'NIST' in text('dataset') and elem('check').is_hidden()
        assert elem('limit').input_value()=='' and elem('slider').input_value()=='4'
        click('hint');click('take')
        assert '96.2%' in text('headline')
        assert not errors,errors
        print('PASS',name,flush=True)
    except Exception:
        print('FAIL',name,errors,text('status')[:150],text('rule')[:120],flush=True)
        raise
    finally:
        page.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path)
    p.add_argument('--mode',choices=('all','native','web'),default='all')
    opts=p.parse_args(); build=opts.build.resolve()
    sys.path.insert(0,str(build/'native'))
    out=build/'ui-tests';out.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,timeout=180000,args=['--disable-background-networking'])
        if opts.mode!='web':
            import fieldbook
            with fieldbook.make_server() as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    exercise(browser,'http://'+server.hostport+server.route,out,'native',1280,True)
                finally:
                    server.shutdown()
        if opts.mode!='native':
            for width in (1280,390):
                exercise(browser,(build/'Fieldbook.html').as_uri(),out,'wasm'+str(width),width,False)
        browser.close()
    if opts.mode=='all':
        for suffix in ['-pass.esk','-review.esk','-custom.esk','.json']:
            assert len({(out/(k+suffix)).read_bytes() for k in ('wasm1280','wasm390','native')})==1
        print('Exports agree across all layouts and hosts.')


if __name__=='__main__':
    main()
