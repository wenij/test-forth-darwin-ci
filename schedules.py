"""Interleave measured compiler instruction choices and Rosetta on one macOS machine."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
from benchmark import BENCH, HEAP, SOURCE, FIXTURE, Trial, hashfile, prepare, sample
from caller_probe import capture
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--runtime",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
a=p.parse_args()
assert platform.system()=="Darwin" and platform.machine()=="arm64"
assert hashfile(BENCH)==SOURCE and hashfile(HEAP)==FIXTURE
variants=Path(__file__).with_name("variants")
m=json.loads((variants/"manifest.json").read_bytes())
a.out.mkdir()
module=Path("common/a64/lib/kernel-compiler.frt")
original=a.runtime/module
assert hashfile(original)==m["original"]
names=["aa","ordinary","x64",*m["cases"]]
sessions={}
report=dict(host=platform.uname()._asdict(),commit=os.environ["GITHUB_SHA"],run=os.environ["GITHUB_RUN_ID"],cases={},rounds=[])
try:
    for name in names:
        folder=a.out/name
        folder.mkdir()
        runtime=a.runtime
        if name in m["cases"]:
            runtime=folder/"runtime"
            override=runtime/module
            override.parent.mkdir(parents=True)
            (runtime/"bin").symlink_to(a.runtime/"bin",target_is_directory=True)
            for source in (a.runtime/"common").rglob("*"):
                if source.is_file() and source!=original:
                    target=runtime/source.relative_to(a.runtime)
                    target.parent.mkdir(exist_ok=True,parents=True)
                    target.symlink_to(source)
            diff=variants/(name+".patch")
            assert hashfile(diff)==m["cases"][name]["patch"]
            subprocess.run(["patch","-s","-o",str(override),str(original),str(diff)],check=True)
            assert hashfile(override)==m["cases"][name]["module"]
        role="x64" if name=="x64" else "safe"
        t=sessions[name]=Trial(runtime,folder,role)
        prepare(t,role)
        words=capture(t,role=="x64",words=("bubble","cswap","do-sieve"))
        report["cases"][name]=dict(identity=t.info,words=words,scope=m["cases"].get(name,{}).get("scope","control"))
    assert report["cases"]["aa"]["words"]==report["cases"]["ordinary"]["words"]
    for name in m["cases"]:
        word = "do-sieve" if m["cases"][name]["work"] == "sieve-heap" else "bubble"
        assert report["cases"][name]["words"][word]["sha256"] != report["cases"]["ordinary"]["words"][word]["sha256"], name
    for rnd in range(-1, 7):
        for work in (("bubble","sieve-heap") if rnd%2 else ("sieve-heap","bubble")):
            relevant = [name for name in names if name not in m["cases"] or m["cases"][name]["work"] == work]
            step = rnd % len(relevant)
            order = relevant[step:] + relevant[:step]
            for name in (order[::-1] if rnd % 2 else order):
                t = sessions[name]
                ms = sample(t, work, {"bubble":[1,5000]})
                report["rounds"].append(dict(round=rnd, name=name, work=work, ms=ms))
    for t in sessions.values():
        t.session.bye(10)
        assert t.session.status==0
    report["status"]="PASS"
finally:
    for t in sessions.values():t.session.close()
    (a.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
