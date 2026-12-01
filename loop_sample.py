"""Profile already timed ordinary callers and their translated control in the same job."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import time
from benchmark import BENCH, SOURCE, HEAP, FIXTURE, Trial, prepare, sample, hashfile
from caller_probe import capture

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--runtime",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
a=p.parse_args()
assert platform.system()=="Darwin" and platform.machine()=="arm64"
assert hashfile(BENCH)==SOURCE and hashfile(HEAP)==FIXTURE
a.out.mkdir()
data=dict(host=platform.uname()._asdict(),revision=os.environ["GITHUB_SHA"],cases={},rounds=[],profiles={})
trials={}
try:
    for role in ("safe","x64"):
        t=trials[role]=Trial(a.runtime,a.out,role)
        prepare(t,role)
        w=capture(t,role=="x64",words=("bubble","cswap","fill-arr","bubble-bench"))
        data["cases"][role]=dict(info=t.info,callers=w)
        t.call(": lp-repeat 0 DO fill-arr bubble LOOP ;")
        if role=="safe":
            data["cases"][role]["bounds"]=t.numbers("RP@ U. SP@ U. HEAP-LIMIT U. arr U. HEAD' arr U.")
    for rnd in range(-1,7):
        for role in (("safe","x64") if rnd%2==0 else ("x64","safe")):
            ms=sample(trials[role],"bubble",{"bubble":[1,5000]})
            data["rounds"].append(dict(role=role,round=rnd,ms=ms))
    for role,t in trials.items():
        # Profiling is a separate workload after both unmodified seven-round timings.
        out=a.out/(role+"-sample.txt")
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut=ex.submit(t.call,"320 lp-repeat")
            time.sleep(0.25)
            profile=subprocess.run(["/usr/bin/sample",str(t.session.pid),"2","1","-file",str(out)],capture_output=True,text=True,timeout=12)
            fut.result(timeout=50)
        assert t.numbers("fk-sorted . DEPTH . FDEPTH .")==[-1,0,0]
        text=out.read_text(errors="replace") if out.exists() else ""
        # Preserve the actual sample, allowing unsupported runner sampling to be diagnosed.
        pc=re.compile(r"\[(0x[0-9a-fA-F]+)\]")
        in_range={}
        for name,word in data["cases"][role]["callers"].items():
            in_range[name]=[line.strip() for line in text.splitlines() if any(word["xt"]<=int(v,16)<word["end"] for v in pc.findall(line))]
        data["profiles"][role]=dict(returncode=profile.returncode,diagnostic=profile.stderr,bytes=len(text),
                                    sha256=hashlib.sha256(text.encode()).hexdigest(),matches=in_range)
    for t in trials.values():
        t.session.bye(10)
        assert t.session.status==0
    data["status"]="PASS"
finally:
    for t in trials.values():t.session.close()
    (a.out/"summary.json").write_text(json.dumps(data,indent=2)+"\n")
