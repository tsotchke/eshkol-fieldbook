"""Check a newly extracted kit, the SDK, in-memory MCP requests and both browser tools."""
from pathlib import Path
import copy
import json
import math
import os
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

kit = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True)
sys.path.insert(0, str(kit))
import workshop as sdk
import discovery

def execute(*command, stdin="", code=0):
    proc = subprocess.run(command, input=stdin, text=True, capture_output=True, cwd=out,
                          timeout=190, env=dict(os.environ, PYTHONUTF8="1", ESHKOL_WORK_DIR=str(out / "agent")))
    assert proc.returncode == code, (command[:3], proc.returncode, proc.stdout[:120], proc.stderr[:200])
    return proc.stdout


def replay(project):
    return sdk.replay(project, work=out / "src")


def equal(expected, actual):
    if type(expected) is dict:
        assert sorted(expected) == sorted(actual)
        for k in expected:
            equal(expected[k], actual[k])
    elif type(expected) is list:
        assert len(expected) == len(actual)
        for a,b in zip(expected,actual):
            equal(a,b)
    elif type(expected) in (float,int):
        assert math.isclose(expected,actual,rel_tol=1e-9,abs_tol=1e-9),(expected,actual)
    else:
        assert expected == actual


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("invalid input passed")


def exercise():
    projects={file.stem:sdk.load(file) for file in (kit/"library").glob("*.json")}
    reference={key:replay(v) for key,v in projects.items()}
    assert len(reference) >= 6
    first=reference["cart"]["editions"][0]
    assert first["pick"]==1 and first["later"]==[0,None,None,0,0]
    assert reference["revise"]["editions"][-1]["later"]==[2,4.5,0,2,0]
    assert reference["revise"]["editions"][0]["later"]==[2,4.5,4.5,2,2]
    base=projects["cart"]
    for value in ["(define x 2)", "(+ x)", "(* x 4) x", "(* x (log))", '(display "no")', "(+ 3 NaN)"]:
        reject(lambda:sdk.parse(value))
    reject(lambda:sdk.loads('{"schema":1,"schema":2}'))
    invalid=copy.deepcopy(base)
    invalid["editions"][0]["a"]="(/ x 0)"
    reject(lambda:replay(invalid))
    clone=copy.deepcopy(base)
    clone["editions"][0]["a"]="(+ (sin x) (cos x))"
    clone["editions"][0]["b"]="(+ (sqrt (abs x)) (log (+ 1 x)))"
    alternate=replay(clone)
    assert alternate["editions"][0]["rows"][0][2]==1
    for budget,hidden,status in [(0,[],"budget"),(1,[],"measure"),(1,[[2,4]],"only_b"),
                                  (1,[[2,2]],"only_a"),(1,[[2,3]],"revise")]:
        result=discovery.discover(base,budget,available=hidden,work=out/"experiments")
        assert result["status"]==status and len(result["steps"])==len(hidden)
        if hidden:
            assert result["remaining"]==0 and result["steps"][0]["predicted_b"]==4
    assert len(base["rows"])==2
    req=[{"jsonrpc":"2.0","id":1,"method":"tools/list"}]
    for i,(name,args) in enumerate([("plan",{"study":base,"budget":1}),
                                    ("score",{"study":invalid}),("append",{"study":base,"rows":[[2,4]]})],2):
        req.append({"jsonrpc":"2.0","id":i,"method":"tools/call","params":{"name":name,"arguments":args}})
    replies=[json.loads(s)["result"] for s in execute(sys.executable,"-B",str(kit/"workshop_agent.py"),
              stdin="".join(json.dumps(item)+"\n" for item in req)).splitlines()]
    assert len(replies[0]["tools"])==3 and replies[1]["structuredContent"]["next"]["x"]==2
    assert replies[2]["isError"] and replies[3]["structuredContent"]["study"]["rows"][-1]==[2,4]
    print("PASS native library, six arithmetic operators, refusal, cost, blind selection and MCP", flush=True)
    return projects,reference


def web(browser,width,projects,reference):
    ctx=browser.new_context(viewport={"width":width,"height":925},service_workers="block")
    p=ctx.new_page()
    p.set_default_timeout(90000)
    failures=[]
    p.on("pageerror",lambda e: failures.append(str(e)[:190]))
    ctx.set_offline(True)

    def el(id):
        return p.locator("#"+id)

    def go(path):
        p.goto(path.as_uri(),timeout=150000)
        expect(el("engine")).to_contain_text("offline",timeout=90000)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def grab(id,name):
        with p.expect_download(timeout=180000) as download:
            el(id).click()
        dest=out/f"{width}-{name}"
        download.value.save_as(dest)
        return dest

    go(kit/"Workshop.html")
    for name in projects:
        el("library").select_option(name)
        el("openExample").click()
        expect(el("titleText")).to_have_text(projects[name]["title"])
        equal(reference[name],p.evaluate("results"))
    el("library").select_option("cart")
    el("openExample").click()
    el("budget").fill("0.5")
    expect(el("recommend")).to_contain_text("budget")
    el("budget").fill("1")
    expect(el("addX")).to_have_value("2")
    el("addY").fill("3")
    el("record").click()
    expect(el("recommend")).to_contain_text("missed")
    el("formulaA").fill("(* x x)")
    el("formulaB").fill("(/ (* x (+ x 1)) 2)")
    el("why").fill("Try triangular numbers </script> & $1")
    el("apply").click()
    expect(el("identity")).to_contain_text("Edition 2")
    for x,y in [("3","6"),("4","10")]:
        el("addX").fill(x)
        el("addY").fill(y)
        el("record").click()
    assert p.evaluate("results.editions[1].later")==[2,4.5,0,2,0]
    el("edition").select_option("0")
    expect(el("inspected")).to_contain_text("Edition 1")
    lesson=grab("lesson","replay.html")
    data=grab("project","study.json")
    copy=sdk.load(data)
    expected=replay(copy)
    equal(expected,p.evaluate("results"))
    equal(expected["editions"][0],json.loads(execute("eshkol-run","-r",str(grab("program","prior.esk")))))
    go(lesson)
    expect(el("revision")).to_contain_text("</script> & $1")
    equal(expected,p.evaluate("results"))
    el("formulaA").fill("(+ x)")
    el("why").fill("Invalid")
    el("apply").click()
    expect(el("error")).to_be_visible()
    assert p.evaluate("current.editions.length")==2
    el("revert").click()
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print("PASS",width,"native/VM agreement, amend, blind follow-up, offline lesson, exported earlier source",flush=True)

    # Emulate only the browser transport. Native serial uses a separate OS PTY test.
    el("library").select_option("monitor")
    el("openExample").click()
    el("stream").locator("summary").click()
    p.evaluate("""() => {
      const chunks=['0,0\\n1,','1\\r\\n2,4\\n','3,9\\n'];
      window.closedDevice=false;
      const fake={open:async()=>{},close:async()=>{window.closedDevice=true},
        readable:new ReadableStream({start(c){for(const part of chunks)c.enqueue(new TextEncoder().encode(part));c.close()}})};
      Object.defineProperty(navigator,'serial',{value:{requestPort:async()=>fake},configurable:true});
    }""")
    el("connect").click()
    expect(el("portStatus")).to_contain_text("Stopped with 4")
    p.wait_for_function("window.closedDevice===true")
    assert p.evaluate("current.rows")==[[0,0],[1,1],[2,4],[3,9]]
    assert p.evaluate("results.editions[0].rows[3][6]")==1
    expect(el("record")).to_be_enabled()
    print("PASS",width,"browser transport simulation with split decimal records and proper close",flush=True)
    go(kit/"Stock.html")
    expect(el("verdict")).to_contain_text("Shortest")
    baseline=p.evaluate("result")
    targets=grab("targets","targets.csv")
    native=json.loads(execute(sys.executable,"-B",str(kit/"stock.py"),str(targets),
                              "--lengths",el("lengths").input_value(),"--error","1","--work",str(out/"stock")))
    equal(native,baseline)
    outline=grab("dxf","links.dxf")
    assert outline.read_text().count("CIRCLE")==4
    el("short").click()
    expect(el("dxf")).to_be_disabled()
    assert p.evaluate("result.status")=="infeasible"
    el("lengths").fill("60,80")
    el("points").fill("140,0")
    el("bound").fill("0")
    el("run").click()
    assert p.evaluate("result.margin_mm")==0
    el("lengths").fill("50,50")
    el("run").click()
    expect(el("result")).to_be_hidden()
    expect(el("error")).to_be_visible()
    assert not failures,failures
    print("PASS",width,"native vs VM stock enumeration, outlines, tangency and infeasibility",flush=True)
    ctx.close()


if __name__=="__main__":
    studies, scores=exercise()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel=None if os.environ.get("ESHKOL_CHROMIUM") else "chrome",headless=True,timeout=175000)
        for w in [1280,390]:
            web(browser,w,studies,scores)
        browser.close()
