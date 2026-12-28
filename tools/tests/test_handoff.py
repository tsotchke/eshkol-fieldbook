"""Exercise an independent recipient using the installed native tools."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

tool = Path(__file__).resolve().parents[1] / "verify_handoff.py"
study = tool.parents[1] / "studies" / "battery-20261228"
native, out = map(lambda p: Path(p).resolve(), sys.argv[1:])
out.mkdir(parents=True, exist_ok=False)
sample = study / "handoff"


def run(name, expected=0, *, reason=""):
    result = subprocess.run([sys.executable, "-B", str(tool), str(native), str(name)],
                            capture_output=True, timeout=240)
    assert result.returncode == expected, (result.returncode, result.stdout[:260], result.stderr[:120])
    payload = json.loads(result.stdout)
    assert payload["status"] == ["reproduced", "disagreement", "invalid"][expected]
    assert reason in payload.get("reason", "")
    print("PASS", Path(name).name, expected, reason, flush=True)
    return payload


def make_case(name):
    path = out / name
    shutil.copytree(sample, path)
    return path


def edit(path, change):
    doc = json.loads(path.read_bytes())
    change(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


plan = json.loads((sample / "plan.json").read_bytes())
for key, original in [("predictions", "predictions.json"), ("project", "before.json")]:
    assert plan[key] == json.loads((study / original).read_bytes())
assert plan["created_utc"] == json.loads((study / "registration.json").read_bytes())["created_utc"]
assert (sample / "observations.csv").read_text() == (study / "observations.csv").read_text()
p = run(sample)
assert (p["training_rows"], p["scored_rows"]) == (12, 2)

bad = make_case("changed-score")
edit(bad / "scores.json", lambda doc: doc["rows"][1]["absolute_error_m"].update(last=0.0))
run(bad, 1, reason="rows[1].absolute_error_m.last")
bad = make_case("same-mean-wrong-row")
def swap(doc):
    doc["rows"].reverse()
edit(bad / "scores.json", swap)
run(bad, 1, reason="target_time_s")
bad = make_case("crossed-trace")
trace = bad / "trace.csv"
trace.write_text(trace.read_text().replace("360,1.428", "360,1.42"), encoding="utf-8")
run(bad, 1, reason="line 3")
bad = make_case("changed-plan")
edit(bad / "plan.json", lambda doc: doc["predictions"]["rounds"][0]["choices"][0].__setitem__(2, 1.234))
run(bad, 2, reason="prospective.py")
bad = make_case("duplicate")
(bad / "scores.json").write_text('{"rows":[], "rows":[]}', encoding="utf-8")
run(bad, 2, reason="duplicate")
bad = make_case("unexpected-program")
(bad / "runner.py").write_text("raise RuntimeError('data is not the installed suite')", encoding="utf-8")
(bad / "forecast.py").write_text("raise RuntimeError('unexpected import')", encoding="utf-8")
run(bad)
run(out, 2, reason="plan.json")
print("PASS recipient checks")
