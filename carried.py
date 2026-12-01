"""Interleave measured compiler instruction choices and Rosetta on one macOS machine."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
from benchmark import BENCH, HEAP, SOURCE, FIXTURE, Trial, hashfile, prepare, sample
from caller_probe import capture, pinned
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
    order_names=["x64", *(layout+"_"+name for layout in ("fixed","natural") for name in names if name!="x64")]
    for key in order_names:
        layout,_,name=key.partition("_")
        if key=="x64":name="x64"
        folder=a.out/key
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
        t=sessions[key]=Trial(runtime,folder,role)
        if layout=="fixed":prepare(t,role,pinned)
        else:prepare(t,role)
        words=capture(t,role=="x64",words=("bubble","cswap"))
        report["cases"][key]=dict(identity=t.info,words=words,scope=m["cases"].get(name,{}).get("scope","control"))
    for layout in ("fixed","natural"):
        cases=report["cases"]
        assert cases[layout+"_aa"]["words"]==cases[layout+"_ordinary"]["words"]
        for prefix in ("base","post"):
            ws=[cases[layout+"_"+prefix+"-"+form]["words"]["bubble"] for form in ("matched","left","both")]
            assert len({w["end"]-w["xt"] for w in ws})==1
            if layout=="fixed":
                assert len({w["xt"] for w in ws})==1
                import struct
                blobs=[bytes.fromhex(w["code"]) for w in ws]
                diffs=[[i for i in range(0,len(blobs[0]),4) if blobs[0][i:i+4]!=b[i:i+4]] for b in blobs]
                # Exactly the two predictors, with identical frame, branches and cold repairs.
                assert [len(x) for x in diffs]==[0,3,6],diffs
                report.setdefault("fixed_differences",{})[prefix]=diffs
    for rnd in range(-1,7):
        step=rnd%len(order_names)
        order=order_names[step:]+order_names[:step]
        if rnd%2:order=order[::-1]
        for name in order:
            t=sessions[name]
            ms=sample(t,"bubble",{"bubble":[1,5000]})
            report["rounds"].append(dict(round=rnd,name=name,ms=ms))
    for t in sessions.values():
        t.session.bye(10)
        assert t.session.status==0
    report["status"]="PASS"
finally:
    for t in sessions.values():t.session.close()
    (a.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
