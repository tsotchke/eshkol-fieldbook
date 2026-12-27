"""Check the actual offline UI and the local native browser frontend."""
import os
import argparse, json, re, subprocess, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def exercise(browser, url, out, name, width, native, *, document=None):
    errors = []
    page = browser.new_page(viewport={"width":width,"height":900}, service_workers="block")
    page.set_default_timeout(30000)
    page.on('pageerror',lambda e:errors.append(str(e)))
    requests = []
    def route(r):
        requests.append((r.request.method, r.request.url))
        if r.request.url == url and (native or (document is not None and
                r.request.resource_type == 'document' and len(requests) == 1)):
            r.continue_()
        else:
            r.abort()
    page.route(re.compile('^https?://'), route)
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
        (out/filename).write_bytes(value.encode('utf-8'))
        assert elem('download').get_attribute('href').startswith('data:text/plain;')
        click('dismiss')
        return value
    print('Loading',name,flush=True)
    try:
        response = page.goto(url, timeout=120000)
        if document is not None:
            assert response and response.status == 200 and response.body() == document, url
            page.context.set_offline(True)
        loaded()
        if document is not None:
            # Count successful calls with the actual checked-out Eshkol code.
            # The hook observes the VM boundary and never supplies a result.
            kernels = [(Path(__file__).resolve().parents[1]/'src'/k).read_text(encoding='utf-8')
                       for k in ('model.esk','compare.esk')]
            page.evaluate('''kernels => {
                const call = vm.ccall.bind(vm);
                window.kernelCalls = [0,0];
                vm.ccall = (...args) => {
                    const result = call(...args);
                    if (args[0] === 'repl_eval') {
                        const i = kernels.findIndex(text => args[3][0].endsWith(text));
                        if (i === -1) throw Error('Unexpected program sent to Eshkol');
                        window.kernelCalls[i]++;
                    }
                    return result;
                };
            }''',kernels)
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
        # Check the separate comparison workflow without losing experiment state.
        click('compareMode')
        def verdict(v):
            expect(elem('cmpStatus')).to_have_attribute('data-verdict',v,timeout=30000)
        verdict('review')
        assert text('cmpCount')=='3 of 11'
        assert text('cmpD')=='-0.11' and text('cmpT')=='0.065'
        click('cmpFirst')
        assert 'x = 2' in text('cmpPoint')
        click('cmpWorst')
        assert 'x = 5' in text('cmpPoint')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=str(out/(name+'-compare.png')),full_page=True)
        rule=export('cmpSave',name+'-rule.json')
        assert list(json.loads(rule))==['schema','atol','rtol','reference']
        report=json.loads(export('cmpJson',name+'-compare.json'))
        assert report['first']==2 and report['worst']==5 and report['outside']==3
        export('cmpEsk',name+'-compare.esk')
        elem('cmpAtol').fill('0.11')
        assert elem('cmpData').is_hidden() and elem('cmpOutput').is_hidden()
        click('cmpRun');verdict('pass')
        export('cmpEsk',name+'-equal.esk')
        elem('cmpRule').set_input_files(str(out/(name+'-rule.json')))
        expect(elem('cmpNew')).to_have_value('')
        assert elem('cmpAtol').input_value()=='0.02'
        elem('loadNew').set_input_files(str(Path(__file__).resolve().parents[1]/'examples/revision.csv'))
        expect(elem('cmpNew')).to_have_value(re.compile('1,1.22'))
        click('cmpRun');verdict('review')
        assert json.loads(export('cmpJson',name+'-replayed.json'))==report
        elem('cmpRule').set_input_files({'name':'invalid.json','mimeType':'application/json',
                                        'buffer':rule.replace('{','{"atol":"4",',1).encode()})
        verdict('invalid')
        assert elem('cmpOutput').is_hidden()
        elem('cmpRef').fill('0,0\n1,0');elem('cmpNew').fill('0,0\n2,0')
        click('cmpRun');verdict('invalid')
        assert 'Grid mismatch' in text('cmpMessage')
        elem('cmpNew').fill('0,0\n1,0.000001')
        elem('cmpAtol').fill('0');elem('cmpRtol').fill('1')
        click('cmpRun');verdict('review')
        assert text('cmpD')=='0.000001' and text('cmpT')=='0'
        elem('cmpAtol').fill('.000001')
        click('cmpRun');verdict('pass')
        elem('cmpRef').fill('0,-2\n1,999999999.999999')
        elem('cmpNew').fill('0,-2.2\n1,899999999.999999')
        elem('cmpAtol').fill('0');elem('cmpRtol').fill('0.1')
        click('cmpRun');verdict('review')
        assert '1 of 2' in text('cmpCount')
        assert text('cmpT')=='99999999.999999'
        elem('cmpRef').fill('\n'.join(f'{k},{k}' for k in range(60)))
        elem('cmpNew').fill('\n'.join(f'{k},{k}' for k in range(60)))
        click('cmpRun');verdict('pass')
        assert text('cmpCount')=='0 of 60'
        click('cmpExample');verdict('review')
        click('measureMode')
        assert '96.2%' in text('headline') and elem('check').is_visible()
        click('projectMode')
        assert elem('projectSave').is_disabled()
        click('projectExample')
        def project_verdict(value):
            expect(elem('projectStatus')).to_have_attribute('data-grade',value,timeout=30000)
        project_verdict('review')
        assert text('calState')=='Pass' and text('revState')=='Review'
        assert '3 of 11' in text('revMetric')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        for card in page.locator('.projectSteps section').all():
            assert card.evaluate("""el=>{
                const area=el.getBoundingClientRect(),label=el.querySelector('.kicker').getBoundingClientRect(),
                      grade=el.querySelector('b').getBoundingClientRect()
                return label.left-area.left>=12 && area.right-grade.right>=12 &&
                     (grade.left-label.right>=8 || grade.top-label.bottom>=8)
            }"""), 'Section labels and verdicts must not touch'
        assert elem('projectName').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        page.screenshot(path=str(out/(name+'-project.png')),full_page=True)
        saved=export('projectSave',name+'-project.fieldbook.json')
        doc=json.loads(saved)
        assert doc==json.loads((Path(__file__).resolve().parents[1]/'examples/starter.fieldbook.json').read_text())
        report=json.loads(export('projectReport',name+'-project-result.json'))
        assert report['status']=='review' and report['comparison']==json.loads((out/(name+'-compare.json')).read_text())
        assert report['calibration']['status']=='pass'
        click('editComparison')
        elem('cmpAtol').fill('0.11')
        click('cmpRun');verdict('pass')
        click('projectMode')
        assert elem('projectSave').is_disabled()
        click('projectRun');project_verdict('pass')
        elem('projectName').fill('A second pass: bench 2')
        updated=json.loads(export('projectSave',name+'-updated.fieldbook.json'))
        assert updated['comparison']['atol']=='0.11'
        assert updated['title']=='A second pass: bench 2'
        assert updated['calibration']['index']==9
        for malformed in (saved.replace('{','{"title":"duplicate",',1),
                          json.dumps(dict(doc, status='pass')),
                          json.dumps(dict(doc,calibration=dict(doc['calibration'],index=True))),
                          json.dumps(dict(doc,comparison=dict(doc['comparison'],rtol=0.01))),
                          json.dumps(dict(doc,comparison=dict(doc['comparison'],candidate=[['0','0'],['3','1']])))):
            elem('projectFile').set_input_files({'name':'bad.json','mimeType':'application/json',
                                                'buffer':malformed.encode()})
            project_verdict('invalid')
            assert elem('projectSave').is_disabled() and elem('projectReport').is_disabled()
        # A rejected import must leave the prior pair of workspaces intact.
        click('projectRun');project_verdict('pass')
        assert json.loads(export('projectSave',name+'-still-valid.json'))==updated
        elem('projectFile').set_input_files(str(out/(name+'-project.fieldbook.json')))
        project_verdict('review')
        assert json.loads(export('projectReport',name+'-reopened.json'))==report
        click('editExperiment')
        elem('limit').fill('0.0001')
        click('projectMode');click('projectRun');project_verdict('review')
        assert text('calState')=='Review' and text('revState')=='Review'
        print('PASS',name,'two-part project, edits, failed import atomicity and replay',flush=True)
        if document is not None:
            calls = page.evaluate('window.kernelCalls')
            assert min(calls) >= 2, calls
            assert requests == [('GET',url)], requests
            print('PASS',name,'Eshkol VM calls for model and comparison',calls,'one document request')
        assert not errors,errors
        print('PASS',name,flush=True)
    except Exception:
        print('FAIL',name,errors,text('status')[:150],text('rule')[:120],text('cmpStatus'),text('cmpMessage')[:200],flush=True)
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
        browser=pw.chromium.launch(channel=None if os.environ.get('FIELDBOOK_CHROMIUM') else 'chrome',headless=True,timeout=180000,args=['--disable-background-networking'])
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
        for suffix in ['-pass.esk','-review.esk','-custom.esk','.json','-compare.esk','-rule.json','-equal.esk','-compare.json','-replayed.json','-project.fieldbook.json','-project-result.json','-updated.fieldbook.json','-reopened.json']:
            assert len({(out/(k+suffix)).read_bytes() for k in ('wasm1280','wasm390','native')})==1
        print('Exports agree across all layouts and hosts.')


if __name__=='__main__':
    main()
