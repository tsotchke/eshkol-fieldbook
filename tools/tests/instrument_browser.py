"""Offline sensor import, held-out scoring, settings reuse and data receipt checks."""
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(sys.argv[1]).resolve()
dest = Path(sys.argv[2]).resolve()
dest.mkdir(parents=True, exist_ok=True)
out = Path(tempfile.mkdtemp(prefix="instruments-", dir=dest))
stamp = 1736173412345678901
times = [stamp + i * 100000123 for i in range(12)]
raw = out / "three-channels.csv"
raw.write_bytes(('\ufeff"t, clock";spare;"distance [mm]";note\r\n' + ''.join(
    f'{t};;{i*i*10};"channel ""private"""\r\n' for i, t in enumerate(times))).encode("utf-8"))


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, service_workers="block")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(60000)
    page.context.set_offline(True)
    page.goto((BUILD / "forecast.html").as_uri() + "#instrument", timeout=160000)

    def field(key):
        return page.locator("#" + key)

    def get(key, suffix):
        with page.expect_download(timeout=180000) as item:
            field(key).click()
        file = out / f"{width}-{suffix}"
        item.value.save_as(file)
        return file

    expect(field("engine")).to_contain_text("offline", timeout=90000)
    assert field("instrument").evaluate("e => e.open")
    field("logFile").set_input_files(raw)
    expect(field("logStatus")).to_contain_text("12 rows")
    field("clockField").select_option("t, clock")
    field("clockUnit").select_option("ns")
    field("firstRow").fill("2")
    field("rowCount").fill("8")
    field("reserved").fill("3")
    expect(field("lengthUnit")).to_have_value("mm")
    expect(field("tracePreview")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    settings = get("saveMapping", "settings.json")
    assert "private" not in settings.read_text(encoding="utf-8")
    field("nextRows").click()
    expect(field("firstRow")).to_have_value("5")
    field("mappingFile").set_input_files(settings)
    expect(field("firstRow")).to_have_value("2")
    converted = get("normalized", "motion.csv")
    cli = subprocess.run([sys.executable, "-B", str(ROOT / "instrument.py"), str(raw),
                          "--settings", str(settings)], check=True, capture_output=True, timeout=90)
    assert cli.stdout == converted.read_bytes()
    assert json.loads(cli.stderr)["time_origin"] == str(times[1])
    field("backtest").click()
    expect(field("testBanner")).to_be_visible()
    expect(field("batchRows").locator("tr")).to_have_count(3)
    archive = get("packet", "case.zip")
    case = out / f"case-{width}"
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == ["observations.csv", "plan.json", "scores.json", "trace.csv"]
        assert z.testzip() is None and z.read("trace.csv") == cli.stdout
        assert not any(b"private" in z.read(k) or raw.name.encode() in z.read(k) for k in z.namelist())
        z.extractall(case)
    checked = json.loads(subprocess.check_output([
        sys.executable, "-B", str(ROOT / "verify_handoff.py"), str(BUILD / "native"), str(case)
    ], timeout=240))
    assert checked["training_rows"] == 5 and checked["scored_rows"] == 3
    field("returnToLog").click()
    field("startWithLog").click()
    expect(field("history")).to_have_value("\n".join(cli.stdout.decode().splitlines()[1:]))
    expect(field("offers")).to_have_value("")
    expect(field("batchResult")).to_be_hidden()
    field("file").set_input_files(archive)
    expect(field("packetCheck")).to_be_visible()
    expect(field("testBanner")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    field("observations").fill("time_s,position_m")
    expect(field("packetCheck")).to_be_hidden()
    print("PASS", width, "mapped recording, settings, native verification and data ZIP", flush=True)

    # The reference ZIP is compressed. The browser's own ZIP stores the data directly.
    example = out / f"harbor-{width}.zip"
    fixture = ROOT.parent / "studies" / "battery-20261228" / "handoff"
    with zipfile.ZipFile(example, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for source in sorted(fixture.iterdir()):
            if source.is_file() and source.suffix in {".json", ".csv"}:
                z.writestr(source.name, source.read_text(encoding="utf-8"))
    field("file").set_input_files(example)
    expect(field("packetCheck")).to_be_visible()
    expect(field("studyNote")).to_be_visible()
    expect(field("testBanner")).to_be_hidden()
    for filename, phrase in [("trace.csv", "full trace"), ("scores.json", "reported scores")]:
        modified = out / f"changed-{width}-{filename}.zip"
        with zipfile.ZipFile(example) as original, zipfile.ZipFile(modified, "x") as z:
            for name in original.namelist():
                data = original.read(name)
                if name == filename:
                    if name == "trace.csv":
                        data = data.replace(b"360,1.428", b"360,1.38")
                    else:
                        report = json.loads(data)
                        report["rows"][0]["absolute_error_m"]["last"] = 0
                        data = json.dumps(report).encode()
                z.writestr(name, data)
        field("file").set_input_files(modified)
        expect(field("error")).to_be_visible()
        expect(field("error")).to_contain_text(phrase)
        expect(field("studyNote")).to_be_visible()
    incomplete = out / f"truncated-{width}.zip"
    incomplete.write_bytes(archive.read_bytes()[:-13])
    field("file").set_input_files(incomplete)
    expect(field("error")).to_contain_text("intact")
    field("instrument").locator("summary").click()
    collision = out / f"collision-{width}.csv"
    collision.write_bytes(b"t_ns,y_mm\n0,0\n100,1\n2000,2\n3000,3\n4000,4\n")
    field("logFile").set_input_files(collision)
    expect(field("importError")).to_contain_text("row 2")
    expect(field("backtest")).to_be_disabled()
    field("sampleLog").click()
    field("backtest").click()
    expect(field("testBanner")).to_be_visible()
    expect(field("batchRows").locator("tr")).to_have_count(2)
    assert not errors, errors
    page.close()
    print("PASS", width, "compressed example, crossed files, truncation and timestamp collision", flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=None if os.getenv("ESHKOL_CHROMIUM") else "chrome",
                                 timeout=180000, headless=True)
    for width in (1280, 390):
        check(browser, width)
    browser.close()
