"""Offline acceptance checks for the prospective freeze-and-score browser flow."""
import json
import math
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


if len(sys.argv) != 3:
    raise SystemExit("usage: prospective_browser.py TOOLS_BUILD OUTPUT_DIR")
build = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)


def same(actual, expected):
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected), (actual, expected)
        for key in expected:
            same(actual[key], expected[key])
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), (actual, expected)
        for a, e in zip(actual, expected):
            same(a, e)
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        assert math.isclose(float(actual), float(expected), rel_tol=1e-8, abs_tol=1e-9), (actual, expected)
    else:
        assert actual == expected, (actual, expected)


def page_for(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 950}, service_workers="block")
    page.context.set_offline(True)
    page.set_default_timeout(60000)
    page.goto((build / "forecast.html").as_uri(), timeout=160000)
    page.wait_for_function("document.getElementById('engine').textContent.indexOf('Starting')<0", timeout=90000)
    assert "offline" in page.locator("#engine").inner_text().lower(), page.locator("#error").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    return page


def download(page, button, name):
    with page.expect_download(timeout=180000) as item:
        page.locator("#" + button).click()
    path = out / name
    item.value.save_as(path)
    return path


def run(browser, width):
    page = page_for(browser, width)
    el = lambda key: page.locator("#" + key)
    page.screenshot(path=out / f"prospective-{width}.png", full_page=True)

    # The generic cart must produce a native-format frozen plan and a matching blank sheet.
    plan_path = download(page, "freeze", f"cart-plan-{width}.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["schema"] == "eshkol.prospective-plan/1"
    assert plan["predictions"]["schema"] == "eshkol.replay/1"
    choices = plan["predictions"]["rounds"][-1]["choices"]
    project_path = out / f"cart-project-{width}.json"
    project_path.write_text(json.dumps(plan["project"]), encoding="utf-8")
    native_plan = out / f"native-plan-{width}.json"
    frozen = subprocess.run(
        [sys.executable, "-B", str(build / "native" / "prospective.py"), "freeze", str(project_path), str(native_plan)],
        capture_output=True, text=True, timeout=100,
    )
    assert frozen.returncode == 0, frozen.stderr[:300]
    native_doc = json.loads(native_plan.read_text(encoding="utf-8"))
    assert native_doc["schema"] == plan["schema"]
    same(native_doc["project"], plan["project"])
    same(native_doc["predictions"], plan["predictions"])
    sheet_path = download(page, "sheet", f"cart-observations-{width}.csv")
    lines = sheet_path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "time_s,position_m"
    assert len(lines) == len(choices) + 1 and all(line.endswith(",") for line in lines[1:])
    assert [line.split(",")[0] for line in lines[1:]] == [str(row[0]) for row in choices]
    print("PASS", width, "cart freeze and blank sheet", flush=True)

    # Native -> browser score, then browser -> native score report, at desktop and mobile.
    readings = "time_s,position_m\n" + "\n".join(f"{row[0]},16" for row in choices) + "\n"
    readings_path = out / f"cart-readings-{width}.csv"
    readings_path.write_text(readings, encoding="utf-8")
    # Open the native-produced plan in the browser, then score it from browser CSV.
    el("file").set_input_files(str(native_plan))
    expect(el("when")).to_contain_text(native_doc["created_utc"])
    expect(el("error")).not_to_be_visible()
    el("readings").set_input_files(str(readings_path))
    expect(el("observations")).to_have_value(readings)
    el("scoreAll").click()
    expect(el("error")).not_to_be_visible()
    report_path = download(page, "scoreReport", f"cart-result-{width}.json")
    result = json.loads(report_path.read_text(encoding="utf-8"))
    assert result["schema"] == "eshkol.prospective-result/1"
    assert len(result["rows"]) == len(choices)
    expect(el("batchResult")).to_be_visible()
    native_score = subprocess.run(
        [sys.executable, "-B", str(build / "native" / "prospective.py"), "score", str(native_plan), str(readings_path)],
        capture_output=True, text=True, timeout=100,
    )
    assert native_score.returncode == 0, native_score.stderr[:300]
    same(result, json.loads(native_score.stdout))
    browser_check = subprocess.run(
        [sys.executable, "-B", str(build / "native" / "prospective.py"), "score", str(plan_path), str(readings_path)],
        capture_output=True, text=True, timeout=100,
    )
    assert browser_check.returncode == 0, browser_check.stdout[:300]
    same(result, json.loads(browser_check.stdout))
    print("PASS", width, "native/browser score handoff", flush=True)

    # Wrong order, missing row, and altered prediction are all rejected without a partial result.
    for label, content in {
        "wrong-order": "time_s,position_m\n" + "\n".join(f"{row[0]},16" for row in reversed(choices)) + "\n",
        "missing-row": "time_s,position_m\n" + "\n".join(f"{row[0]},16" for row in choices[:-1]) + "\n",
    }.items():
        bad = out / f"{label}-{width}.csv"
        bad.write_text(content, encoding="utf-8")
        el("readings").set_input_files(str(bad))
        expect(el("observations")).to_have_value(content)
        el("scoreAll").click()
        expect(el("error")).to_be_visible()
        expect(el("batchResult")).to_be_hidden()
        expect(el("scoreReport")).to_be_disabled()
    tampered = json.loads(plan_path.read_text(encoding="utf-8"))
    tampered["predictions"]["rounds"][-1]["choices"][0][2] += 0.0001
    tampered_path = out / f"tampered-{width}.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
    el("file").set_input_files(str(tampered_path))
    expect(el("error")).to_contain_text("saved predictions")
    expect(el("when")).to_contain_text(native_doc["created_utc"])
    print("PASS", width, "wrong order, missing row, tampered prediction rejected", flush=True)

    # Replay a real, previously registered forecast with no network.
    el("tryStudy").click()
    expect(el("studyNote")).to_be_visible()
    expect(el("batchRows").locator("tr")).to_have_count(2)
    expect(el("ledger")).to_contain_text("2 readings")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    battery = Path(__file__).resolve().parents[2] / "studies" / "battery-20261228"
    reference = json.loads((battery / "results.json").read_text(encoding="utf-8"))
    report = json.loads(download(page, "scoreReport", f"harbor-{width}.json").read_text(encoding="utf-8"))
    for actual, observed in zip(report["rows"], reference["rows"]):
        for key in ("observed_m", "absolute_error_m", "predicted_m"):
            same(actual[key], observed[key])
    trace = download(page, "traceCSV", f"trace-{width}.csv")
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 15
    motion = json.loads(subprocess.check_output([
        sys.executable, "-B", str(build / "native" / "runner.py"),
        "motion", str(trace), "--holdout", "2"], timeout=100))
    assert motion["train"] == 12 and motion["holdout"] == 2
    for key, other in (("velocity", "linear_mae_m"), ("acceleration", "accelerated_mae_m")):
        same(motion[other], report["mean_absolute_error_m"][key])
    print("PASS", width, "Motion reran both models on the exported trace", flush=True)
    replay = download(page, "sendReplay", f"replay-{width}.html")
    el("observations").fill("time_s,position_m\n5040,2\n5400,3")
    expect(el("studyNote")).to_be_hidden()
    expect(el("batchResult")).to_be_hidden()
    el("scoreAll").click()
    expect(el("studyNote")).to_be_hidden()
    expect(el("batchResult")).to_be_visible()
    page.goto(replay.as_uri(), timeout=160000)
    expect(el("studyNote")).to_be_visible(timeout=60000)
    expect(el("batchResult")).to_be_visible()
    refreshed = download(page, "scoreReport", f"replayed-{width}.json")
    same(json.loads(refreshed.read_text(encoding="utf-8")), report)
    print("PASS", width, "harbor study, edited readings and offline replay", flush=True)

    # A new project must clear the old score and observations.
    el("new").click()
    expect(el("scoreReport")).to_be_disabled()
    assert el("observations").input_value() == ""
    print("PASS", width, "new project clears prior result", flush=True)
    # Make a project directly from a short instrument export. Record one extra
    # observation, then check that it becomes the last-reading baseline.
    history = out / f"history-{width}.csv"
    history.write_bytes(b'\xef\xbb\xbftime_s,position_m\r\n0,0\r\n1,1\r\n2,4\r\n3,9\r\n')
    el("historyFile").set_input_files(str(history))
    expect(el("history")).to_have_value("0,0\n1,1\n2,4\n3,9")
    el("question").fill("Where will it be? </script> & $1")
    el("tolerance").fill("0.1")
    el("offers").fill("4,1\n5,10")
    el("plan").click()
    el("observed").fill("16")
    el("record").click()
    el("next").click()
    el("offers").fill("5,1\n6,1")
    el("plan").click()
    final_plan = download(page, "freeze", f"second-round-{width}.json")
    el("observations").fill("time_s,position_m\n5,25\n6,37")
    el("scoreAll").click()
    expect(el("batchResult")).to_be_visible()
    final_csv = download(page, "filled", f"filled-{width}.csv")
    final_report = download(page, "scoreReport", f"second-score-{width}.json")
    expected = subprocess.check_output([
        sys.executable, "-B", str(build / "native" / "prospective.py"),
        "score", str(final_plan), str(final_csv)], timeout=100)
    actual = json.loads(final_report.read_text(encoding="utf-8"))
    same(actual, json.loads(expected))
    assert all(row["predicted_m"]["last"] == 16 for row in actual["rows"])
    restored = download(page, "sendReplay", f"edited-{width}.html")
    page.goto(restored.as_uri(), timeout=160000)
    expect(el("batchResult")).to_be_visible(timeout=60000)
    expect(el("question")).to_have_value("Where will it be? </script> & $1")
    print("PASS", width, "import, multi-round baseline and edited lesson", flush=True)
    page.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=None if os.getenv("ESHKOL_CHROMIUM") else "chrome", headless=True, timeout=180000)
    for width in (1280, 390):
        run(browser, width)
    browser.close()
