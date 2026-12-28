"""Verify the offline download and the geometry of the actual DXF file."""
from pathlib import Path
import sys,json,subprocess,os,math,collections
from playwright.sync_api import sync_playwright,expect
build=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)

def check_dxf(path):
    text=path.read_text().splitlines()
    assert text[-2:]==['0','EOF'] and len(text)%2==0
    entries=list(zip(text[::2],text[1::2]))
    assert ('9','$INSUNITS') in entries and ('70','4') in entries
    objects=[]
    for code,value in entries:
        if code=='0':
            objects.append({'type':value})
        else:
            objects[-1][code]=value
    for layer,length,y in [('A',100,0),('B',70,26)]:
        entities=[e for e in objects if e.get('8')==layer]
        assert collections.Counter(e['type'] for e in entities)=={'CIRCLE':2,'ARC':2,'LINE':2}
        holes={(int(e['10']),int(e['20']),float(e['40'])) for e in entities if e['type']=='CIRCLE'}
        assert holes=={(0,y,2.5),(length,y,2.5)}
        ends=collections.Counter()
        for e in entities:
            x,h=float(e['10']),float(e['20'])
            if e['type']=='LINE':
                ends[(x,h)]+=1
                ends[(float(e['11']),float(e['21']))]+=1
            if e['type']=='ARC':
                assert float(e['40'])==8
                for a in [e['50'],e['51']]:
                    theta=math.radians(float(a))
                    ends[(round(x+8*math.cos(theta),7),round(h+8*math.sin(theta),7))]+=1
        assert len(ends)==4 and set(ends.values())=={2},ends
    print('PASS DXF units, outlines close and all four hole centres and radii match',flush=True)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel=None if os.getenv('ESHKOL_CHROMIUM') else 'chrome',headless=True,timeout=180000)
    for model in ('linkage','motion'):
        page=browser.new_page(accept_downloads=True,service_workers='block')
        page.set_default_timeout(90000)
        page.goto((build/(model+'.html')).as_uri(),timeout=120000)
        page.context.set_offline(True)
        expect(page.locator('#json')).to_be_enabled(timeout=120000)
        for button in (['cad','source','csv','json'] if model=='linkage' else ['source','csv','json']):
            with page.expect_download(timeout=200000) as saved:page.locator('#'+button).click()
            f=out/saved.value.suggested_filename
            saved.value.save_as(f)
            assert saved.value.failure() is None
            if button=='cad':check_dxf(f)
            if button=='csv':
                assert len(f.read_text().splitlines())==len(page.evaluate('result.rows'))+1
        obj=json.loads((out/(model+'.json')).read_bytes())
        assert obj==page.evaluate('result')
        page.close()
        print('PASS',model,'offline downloads',flush=True)
    browser.close()
