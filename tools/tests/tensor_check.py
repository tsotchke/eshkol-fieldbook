"""Offline smoke tests for the portable tensor kit. No PyTorch is needed."""
import copy
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

KIT, OUT = [Path(arg).resolve() for arg in sys.argv[1:]]
OUT.mkdir(exist_ok=False, parents=True)
EX = KIT / "examples"
EXE = OUT / ("tensor-check.exe" if os.name == "nt" else "tensor-check")
POLICY = EX / "policy.json"
REF = EX / "reference.json"


def command(*args, status=0):
    run = subprocess.run(args, capture_output=True, cwd=OUT, timeout=240)
    assert run.returncode == status, (run.returncode, run.stdout[:200], run.stderr[:200])
    return run.stdout


def load(path):
    return json.loads(path.read_bytes())


def write(name, obj):
    path = OUT / name
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(obj, allow_nan=False))
    return path


def check(left, right, policy, status=0, html=None):
    args = ["--engine", str(EXE)]
    args += ["--exact"] if policy is None else ["--policy", policy]
    if html:
        args += ["--html", str(html)]
    raw = command(os.environ.get("ESHKOL_TEST_PYTHON", sys.executable), "-B", KIT / "tensor_check.py", left, right,
                  *args, status=status)
    doc = json.loads(raw)
    assert doc["status"] == ("pass", "review", "invalid")[status]
    return doc


def unit():
    command("eshkol-run", "-o", EXE, KIT / "tensor-check.esk")
    native = check(REF, EX / "detached.json", POLICY, 1, OUT / "report.html")
    assert [t["outside"] for t in native["tensors"]] == [0, 0, 5, 5]
    assert native["tensors"][2]["worst"] == 4 and native["tensors"][3]["worst"] == 3
    assert native["tensors"][3]["rows"][0]["index"] == [0]
    model = OUT / ("pontius.exe" if os.name == "nt" else "pontius")
    command("eshkol-run", "-o", model, KIT / "pontius.esk")
    for result in (command(model), command("eshkol-run", "-r", KIT / "pontius.esk")):
        data = json.loads(result)
        assert data["schema"] == "eshkol.pontius-derivatives/1" and len(data["rows"]) == 5
        for t, col in zip(load(REF)["tensors"], (1,0,2,3)):
            assert all(abs(row[col]-expected)<1e-11 for row,expected in zip(data["rows"],t["values"]))
    print("PASS compiled and JIT Eshkol differentiation vs PyTorch", flush=True)
    identical = check(REF, REF, POLICY)
    assert all(not t["outside"] for t in identical["tensors"])
    precision = check(REF, EX / "float32.json", POLICY)
    assert all(t["candidate_dtype"] == "float32" for t in precision["tensors"])
    assert any(0 < r["delta"] < 1e-10 for r in precision["tensors"][0]["rows"])
    unchanged = (OUT / "report.html").read_bytes()
    check(REF, REF, POLICY, 2, OUT / "report.html")
    assert (OUT / "report.html").read_bytes() == unchanged

    for i, edit in enumerate([
        lambda d: d["cases"].reverse(),
        lambda d: d["cases"].__setitem__(1, d["cases"][0]),
        lambda d: d["tensors"][0].update(shape=[5, 1]),
        lambda d: d["tensors"][1].update(values=[True]*5),
        lambda d: d["tensors"][1].update(shape=[5, 1]),
        lambda d: d["tensors"][2].update(name=d["tensors"][1]["name"]),
        lambda d: d["tensors"][1].update(values=[1e-101]*5),
        lambda d: d.update(extra=True),
    ]):
        bad = load(REF)
        edit(bad)
        check(REF, write(f"bad-{i}.json", bad), POLICY, 2)
    # Plain integer tokens must never be rounded to equality by a JSON reader.
    data = load(REF)
    data["tensors"][1]["values"][0] = 2**53 - 2
    first = write("safe-a.json", data)
    data["tensors"][1]["values"][0] += 1
    second = write("safe-b.json", data)
    exact = check(first, second, None, 1)
    assert exact["tensors"][1]["rows"][0]["delta"] == 1
    assert all(v == {"atol": 0, "rtol": 0} for v in exact["limits"].values())
    for i, n in enumerate((2**53, 2**53+1, -2**53-1)):
        data["tensors"][1]["values"][0] = n
        bad = write(f"integer-{i}.json", data)
        assert "integer" in check(first, bad, POLICY, 2)["error"]
    assert "integer" in check(OUT / "integer-0.json", OUT / "integer-1.json", None, 2)["error"]
    limits = load(POLICY)
    limits["limits"]["loss"]["atol"] = 2**53+1
    check(REF, REF, write("integer-limit.json", limits), 2)
    data["tensors"][1]["values"][0] = 1e20
    data["label"] = "ID 9007199254740993"
    large = write("large-float.json", data)
    check(large, large, None)
    check(first, second, write("null.json", None), 2)
    print("PASS exact comparison, rejected integer collisions and retained large floats", flush=True)
    limits = load(POLICY)
    del limits["limits"]["loss"]
    check(REF, REF, write("missing-policy.json", limits), 2)
    duplicate = OUT / "duplicate-key.json"
    duplicate.write_text('{"label":"overwritten",' + REF.read_text()[1:], encoding="utf-8")
    check(REF, duplicate, POLICY, 2)
    print("PASS detached, control, tiny drift, identity, invalid metadata and fresh report path", flush=True)

    randomizer = random.Random(873)
    base = load(REF)
    base["label"] = "reference </script> & $1"
    base["tensors"][-1].update(shape=[5, 4, 5], values=[randomizer.uniform(-1, 1) for _ in range(100)])
    values = base["tensors"][-1]["values"]
    values[0:5] = [1e-9, 0, -1e-12, 0.5, -2.0]
    cand = copy.deepcopy(base)
    cand["tensors"][-1]["values"][:5] = [0, 1.1e-9, 1e-12, -0.5, 2.0]
    cand["tensors"][-1]["values"][73] += 9.5
    cand["tensors"].reverse()
    limits = load(POLICY)
    limits["limits"]["loss_slope"] = {"atol": 1e-9, "rtol": 0}
    mixed = check(write("left.json", base), write("right.json", cand), write("policy.json", limits),
                  1, OUT / "mixed.html")
    tensor = mixed["tensors"][-1]
    assert (tensor["outside"],tensor["sign_changes"],tensor["lost_to_zero"]) == (4, 4, 1)
    assert [i for i, row in enumerate(tensor["rows"]) if row["flipped"]] == [2, 3, 4, 73]
    assert tensor["first"] == 1 and tensor["worst"] == 73
    assert tensor["rows"][73]["index"] == [3, 2, 3]
    for row in tensor["rows"]:
        assert row["delta"] == abs(row["after"] - row["before"])
        assert row["outside"] == (row["delta"] > 1e-9)
    assert not tensor["rows"][0]["outside"]
    p = load(OUT / "policy.json")
    p["limits"]["loss_slope"] = {"atol": 0, "rtol": 1}
    relative = check(OUT / "left.json", OUT / "right.json", write("relative.json", p), 1)
    assert relative["tensors"][-1]["rows"][1]["outside"]
    assert relative["tensors"][-1]["rows"][0]["allowed"] == 1e-9
    print("PASS reordered tensors, full 3D index, two blocks, signed changes and boundary controls", flush=True)
    return native, precision, mixed

def browser_test(browser, width, native, precision, mixed):
    page = browser.new_page(viewport={"width": width, "height": 960}, service_workers="block")
    page.context.set_offline(True)
    page.set_default_timeout(70000)
    problems = []
    page.on("pageerror", lambda exc: problems.append(str(exc)[:100]))

    def el(name):
        return page.locator("#" + name)

    def visit(file, outcome):
        page.goto(file.resolve().as_uri(), timeout=160000)
        expect(el("engine")).to_contain_text("offline", timeout=110000)
        expect(el("headline")).to_contain_text(outcome, timeout=50000)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def grab(key, name):
        with page.expect_download(timeout=160000) as pending:
            el(key).click()
        path = OUT / f"{width}-{name}"
        pending.value.save_as(path)
        return path

    visit(KIT / "Tensor.html", "Review 2")
    assert page.evaluate("active") == native
    el("recompute").click()
    expect(el("headline")).to_contain_text("All 4")
    assert page.evaluate("active.after") == "Eshkol AD"
    assert max(page.evaluate("active.tensors.flatMap(t=>t.rows.map(r=>r.delta))")) < 1e-11
    el("precision").click()
    expect(el("headline")).to_contain_text("All 4")
    assert page.evaluate("active") == precision
    el("detached").click()
    expect(el("detached")).to_have_attribute("aria-pressed", "true")
    expect(el("precision")).to_have_attribute("aria-pressed", "false")
    el("atol").fill("0.1")
    expect(el("picks").locator("button").first).to_be_disabled()
    el("discard").click()
    assert page.evaluate("active") == native
    el("picks").locator("button").first.click()
    expect(el("name")).to_have_text("loss")
    el("picks").locator("button").nth(2).click()
    el("atol").fill("0.1")
    expect(el("exports")).to_be_hidden()
    el("rerun").click()
    expect(el("headline")).to_contain_text("Review 1")
    assert page.evaluate("active.tensors.map(t=>t.outside)") == [0,0,0,5]
    saved = grab("savePolicy", "edited.json")
    recheck = check(REF, EX / "detached.json", saved, 1)
    assert page.evaluate("active") == recheck
    el("undo").click()
    assert page.evaluate("active") == native
    el("rtol").fill("1e-999")
    el("rerun").click()
    expect(el("error")).to_be_visible()
    expect(el("exports")).to_be_hidden()
    el("undo").click()

    visit(OUT / "report.html", "Review 2")
    assert page.evaluate("active") == native
    visit(OUT / "mixed.html", "Review 1")
    assert page.evaluate("active") == mixed
    el("largest").click()
    assert page.evaluate("document.activeElement.dataset.index") == "73"
    el("firstMiss").click()
    assert page.evaluate("document.activeElement.dataset.index") == "1"
    el("next").click()
    expect(el("window")).to_contain_text("65")
    el("only").check()
    expect(el("elements").locator("tr")).to_have_count(1)
    expect(el("elements")).to_contain_text("[3, 2, 3]")
    export = grab("saveCode", "block.esk")
    rows = json.loads(command("eshkol-run", "-r", export))["rows"]
    assert len(rows) == 36 and sum(row[2] for row in rows) == 1
    assert rows[9][2] == 1
    el("own").click()
    for field, filename in [("leftFile","left.json"),("rightFile","right.json"),("limitsFile","policy.json")]:
        el(field).set_input_files(OUT / filename)
    el("load").click()
    expect(el("headline")).to_contain_text("Review 1", timeout=30000)
    assert page.evaluate("active") == mixed
    report = grab("saveReport", "offline.html")
    visit(report, "Review 1")
    assert page.evaluate("active") == mixed
    el("own").click()
    el("leftFile").set_input_files(REF)
    el("rightFile").set_input_files(OUT / "bad-0.json")
    el("limitsFile").set_input_files(POLICY)
    el("load").click()
    expect(el("error")).to_contain_text("order")
    expect(el("exports")).to_be_hidden()
    el("rightFile").set_input_files(OUT / "duplicate-key.json")
    el("load").click()
    expect(el("error")).to_contain_text("Duplicate")
    el("leftFile").set_input_files(OUT / "integer-0.json")
    el("rightFile").set_input_files(OUT / "integer-1.json")
    el("load").click()
    expect(el("error")).to_contain_text("Integer")
    expect(el("exports")).to_be_hidden()
    assert page.evaluate("active") is None
    el("leftFile").set_input_files(OUT / "safe-a.json")
    el("rightFile").set_input_files(OUT / "safe-b.json")
    for bad in ("integer-limit.json", "null.json"):
        el("limitsFile").set_input_files(OUT / bad)
        el("load").click()
        expect(el("error")).to_be_visible()
        assert page.evaluate("active") is None
    el("clearLimits").click()
    expect(el("load")).to_have_text("Compare exactly")
    el("load").click()
    expect(el("headline")).to_contain_text("Review 1")
    expect(el("explanation")).to_contain_text("Exact comparison")
    assert page.evaluate("active") == check(OUT / "safe-a.json", OUT / "safe-b.json", None, 1)
    cells = el("elements").locator("tr").first.locator("td")
    assert cells.nth(2).inner_text() != cells.nth(3).inner_text()
    for field in ("leftFile", "rightFile"):
        el(field).set_input_files(OUT / "large-float.json")
    el("load").click()
    expect(el("headline")).to_contain_text("All 4")
    el("atol").fill("1e20")
    el("rerun").click()
    expect(el("headline")).to_contain_text("All 4")
    big = grab("savePolicy", "large-limits.json")
    source = OUT / "large-float.json"
    result = check(source, source, big)
    assert result == page.evaluate("active")
    visit(grab("saveReport", "large-replay.html"), "All 4")
    assert page.evaluate("active") == result
    assert not problems, problems
    page.close()
    print("PASS", width, "VM equals native, saved policy, paged indices, exported program, offline replay", flush=True)


if __name__ == "__main__":
    scores = unit()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=None if os.getenv("ESHKOL_CHROMIUM") else "chrome",
                                    headless=True, timeout=180000)
        for size in (1280,390):
            browser_test(browser, size, *scores)
        browser.close()
