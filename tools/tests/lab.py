"""Independent offline review, ML, editable policy and drag acceptance."""
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

kit, native, output = [Path(p).resolve() for p in sys.argv[1:]]
output.mkdir(exist_ok=False, parents=True)
examples = kit / "examples"
exe = kit / ("coast.exe" if os.name == "nt" else "coast")


def execute(*cmd, code=0):
    p = subprocess.run([str(x) for x in cmd], capture_output=True, cwd=output, timeout=240)
    assert p.returncode == code, (cmd[0], p.returncode, p.stdout[:200], p.stderr[:200])
    return p.stdout


def script(name, *args, code=0):
    return json.loads(execute(os.environ.get("ESHKOL_TEST_PYTHON", sys.executable), "-B", kit / name, *args, code=code))


def same(ref, actual):
    if type(ref) is dict:
        assert set(ref) == set(actual)
        for k, v in ref.items():
            same(v, actual[k])
    elif type(ref) is list:
        assert len(ref) == len(actual)
        for a, b in zip(ref, actual):
            same(a, b)
    elif type(ref) in (int, float):
        assert math.isclose(ref, actual, abs_tol=1e-9, rel_tol=1e-9), (ref, actual)
    else:
        assert ref == actual, (ref, actual)


def check(name, candidate, *limits, code=0):
    return script("review_change.py", examples / "baseline.csv", candidate, "--native", native, "--x", "x",
                  "--y", "loss", "--y", "output_0", "--y", "output_1", "--y", "gradient_0",
                  *limits, "--out", output / name, code=code)


small = ("--atol", "0.000001")
check("clean", examples / "baseline.csv", *small)
r = check("changed", examples / "defect.csv", *small, code=1)
assert r["channels"]["gradient_0"]["first"] == 2
check("again", examples / "defect.csv", "--rule", output / "changed/policy.esk", code=1)
check("changed", examples / "baseline.csv", *small, code=2)
bad = output / "bad.csv"
bad.write_text((examples / "baseline.csv").read_text().replace("-0.750000,", "-0.751000,"))
check("bad-report", bad, *small, code=2)
assert not (output / "bad-report").exists()
report = json.loads((output / "changed/review.json").read_bytes())
assert report["status"] == "review"
ml = script("ml_review.py", "--before", examples / "reference", "--after", examples / "changed",
            "--native", native, "--out", output / "ml", code=1)
assert ml["metrics"]["loss"]["status"] == ml["metrics"]["outputs"]["status"] == "pass"
assert ml["metrics"]["gradients"]["offending_coordinates"] == [{"coordinate": "0.250000", "index": 2}]
print("PASS plain CSV, saved rule, invalid grid, overwrite refusal and three paired ML tables", flush=True)
execute("eshkol-run", "-o", exe, kit / "coast.esk")
for idx, channel in enumerate(report["metrics"].values(), 1):
    result = json.loads(execute("eshkol-run", "-r", output / "changed" / f"check-{idx:02d}.esk",
                                code=int(channel["comparison"]["status"] == "review")))
    same(result, channel["comparison"])
print("PASS all exported Eshkol checks replay", flush=True)


def run(browser, width):
    p = browser.new_page(viewport={"width": width, "height": 990}, service_workers="block")
    p.set_default_timeout(80000)
    p.context.set_offline(True)
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)[:200]))
    def el(key):
        return p.locator("#" + key)
    def open_page(path):
        p.goto(path.as_uri(), timeout=175000)
        expect(el("engine")).to_contain_text("offline", timeout=85000)
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    def download(key, filename):
        with p.expect_download(timeout=175000) as transfer:
            el(key).click()
        dest = output / f"{width}-{filename}"
        transfer.value.save_as(dest)
        return dest

    open_page(kit / "Review.html")
    expect(el("status")).to_contain_text("Review 1")
    same(report, p.evaluate("active"))
    el("control").click()
    expect(el("status")).to_contain_text("pass")
    open_page(output / "ml/review.html")
    expect(el("runTitle")).to_have_text("gradients.gradient_0")
    open_page(output / "changed/review.html")
    expect(el("caption")).to_contain_text("0.25")
    original = download("snapshot", "copy.html")
    open_page(original)
    expect(el("status")).to_contain_text("Review 1")
    el("policy").fill("(define atol 10000)\n(define rtol 0)")
    expect(el("actions")).to_be_hidden()
    el("run").click()
    expect(el("status")).to_contain_text("pass")
    edited = download("rule", "edited.esk")
    check(f"recheck-{width}", examples / "defect.csv", "--rule", edited)
    el("reset").click()
    expect(el("status")).to_contain_text("Review 1")
    el("policy").fill("(define atol 10000)\n(define rtol -1)")
    el("run").click()
    expect(el("error")).to_be_visible()
    expect(el("actions")).to_be_hidden()
    el("defect").click()
    el("own").click()
    el("xName").fill("time")
    el("names").fill("speed")
    el("before").fill("time,speed\n0,1\n0,3\n1,4\n1,8")
    el("after").fill("time,speed\n0,2\n0,2\n1,5\n1,7")
    el("compare").click()
    expect(el("status")).to_contain_text("pass")
    assert p.evaluate("active.metrics.speed.counts") == [2, 2]
    el("after").fill("time,speed\n0,1\n1,7")
    el("compare").click()
    expect(el("error")).to_contain_text("Repeat")
    print("PASS offline report, edited policy and median replay", width, flush=True)

    open_page(kit / "Coast.html")
    expect(el("call")).to_have_text("Estimated decay rate")
    for key in ("coast", "line", "push"):
        el(key).click()
        expect(el("result")).to_be_visible()
        path = output / f"{width}-{key}.csv"
        path.write_text(el("samples").input_value()+"\n", encoding="utf-8")
        reference = script("coast.py", path, "--holdout", "3")
        same(reference, p.evaluate("result"))
        if key == "line":
            assert reference["status"] == "abstain" and reference["rate_s_inv"] is None
        else:
            assert reference["rate_s_inv"] == 0.125
        if key == "push":
            assert reference["drag_mae_m"] > reference["line_mae_m"]
    el("samples").fill("0,0\n1,1\n2,2\n2,3\n4,4")
    el("field").fill("1")
    el("run").click()
    expect(el("error")).to_contain_text("increasing")
    expect(el("result")).to_be_hidden()
    assert not errors, errors
    p.close()
    print("PASS Coast native and browser parity", width, flush=True)


with sync_playwright() as w:
    b = w.chromium.launch(channel=None if os.getenv("ESHKOL_CHROMIUM") else "chrome",
                          headless=True, timeout=180000)
    for width in (1280, 390):
        run(b, width)
    b.close()
