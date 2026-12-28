"""Recheck timestamp order, original inputs, quality flags and all forecast errors."""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

BASE=Path(__file__).resolve().parent
COMMIT="83441351b5fb8c6e2b97a26cd16b90478072d49f"
PIN={"input.json":"b51fe3b873e256010dfc5bd537038e72e92c1eb9e3ed37b9ce1cef1860ba5358","plan.json":"f9f5de8f6a59601a9f238449f4052f3199461d07d2381ab0693416ae7d628522","registration.json":"25d9a343d1a926e4baf97cb0e80c42a7a2a765a23dab1129b6455a97014f3971"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((BASE/name).read_bytes())


def replay(native):
    for key,digest in PIN.items():
        check(hashlib.sha256((BASE/key).read_bytes()).hexdigest()==digest, f"frozen input changed: {key}")
    reg,plan,raw=read("registration.json"),read("plan.json"),read("input.json")
    check(raw["metadata"]["id"]==reg["station"]=="9414290","wrong station")
    check(hashlib.sha256((BASE/"input.json").read_bytes()).hexdigest()==reg["input_sha256"],"unmatched input")
    utc=dt.timezone.utc
    def stamp(s):
        return dt.datetime.strptime(s,"%Y-%m-%d %H:%M").replace(tzinfo=utc)
    origin=stamp(raw["data"][0]["t"])
    history=plan["project"]["history"]
    check(history==[[(stamp(r["t"])-origin).total_seconds(),float(r["v"])] for r in raw["data"]],"training series changed")
    check(len(history)==12 and history[-1][1]==reg["last_reading_m"],"incorrect persistence baseline")
    check(reg["created_utc"]==plan["created_utc"],"mismatched timing")
    public=dt.datetime.fromisoformat((BASE/"visible-utc.txt").read_text().strip().replace("Z","+00:00"))
    control=plan["predictions"]["rounds"][0]
    check(control["pick"]==-1,"unexpected recommendation")
    flags=[]
    rows=["time_s,position_m"]
    for t,p in zip(reg["targets_utc"],control["choices"],strict=True):
        time=stamp(t)
        check(dt.datetime.fromisoformat(plan["created_utc"])<=public<time,"prediction timing")
        record=read(time.strftime("%H%M")+".json")
        actual=record["observation"]
        check(record["metadata"]["id"]==reg["station"] and actual["t"]==t,"incorrect target")
        check(time<dt.datetime.fromisoformat(record["fetched_utc"]),"incorrect retrieval order")
        elapsed=int((time-origin).total_seconds())
        check(elapsed==p[0] and math.isfinite(float(actual["v"])),"observation not aligned")
        bits=actual["f"].split(",")
        check(len(bits)==4 and bits[0].isdigit() and all(b in ("0","1") for b in bits[1:]),"unknown flags")
        # This station supplied preliminary levels. The first field is outlier
        # count O. The rule originally mislabeled it I but explicitly tests F/R/L only.
        check(actual["q"]=="p","unexpected quality flag layout")
        flags.append({"time_utc":t,"observed_m":float(actual["v"]),"quality":actual["q"],
                      "flags":actual["f"],"sigma_m":float(actual["s"]),"eligible":bits[1:]==["0"]*3})
        rows.append(f"{elapsed},{actual['v']}")
    check((BASE/"observations.csv").read_text().splitlines()==rows,"observations changed")
    check(len(flags)==2,"incomplete observations")
    primary=all(row["eligible"] for row in flags)
    score=json.loads(subprocess.check_output([sys.executable,"-B",str(native/"prospective.py"),
                     "score",str(BASE/"plan.json"),str(BASE/"observations.csv")],timeout=110))
    for i,(r,c) in enumerate(zip(score["rows"],control["choices"],strict=True)):
        for name,pred in zip(("velocity","acceleration","last"),(c[2],c[3],history[-1][1])):
            check(math.isclose(abs(pred-flags[i]["observed_m"]),r["absolute_error_m"][name],abs_tol=1e-10),"incorrect score")
    return {"commit":COMMIT,"status":"complete" if primary else "incomplete","observations":flags,
            "recommendation":"no separation at the declared error limit",
            "primary":score if primary else None,"diagnostic":None if primary else score}


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1]).resolve()),indent=2,allow_nan=False))
