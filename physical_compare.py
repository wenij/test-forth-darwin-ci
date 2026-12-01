"""Interleave default Forth and native store-cost measurements on one macOS arm64 runner."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from statistics import median

import benchmark
import model_rules
from caller_probe import capture, pinned

WORDS = ("bubble","sieve-heap","fannkuch-heap")
FORTH = ("safe-a","safe-b","fixed-safe","rosetta")
MODELS = tuple(f"model-{rule}-{form}" for form in ("same","nop","compact")
               for rule in model_rules.RULES if not (rule=="full" and form=="compact"))
FIXED = {
    "bubble": (0x1000020e000,"1f17408ac746c7251277ce80503fa83c531e8edc9ca07e5d0ea7e0b13f82de45"),
    "do-sieve": (0x10000302000,"709dac216da359814cb5fa741d06198d29a7c7f0a784fa0e549cce0b9701fa24"),
}
IMAGES = {"safe":"10a82abdad3c26bdf50c6f05ae8db3a7dd5f12b9f15ef91ebf663106d5e26560",
          "x64":"b301cfc1745748f3b4697712064ce5813586e7afc98143712e8c8f883de903cb"}
SERVERS = {"safe":"ad280241f367073ba08501b631b03afbb6cccc6602ea343ee048715716a5e692",
           "x64":"4bd31ed354bdc99a8be9486b36928a6e2fd3f9e088aa1ba1a0bd90ca7da4c161"}


def command(model, request, log):
    model.stdin.write(request+"\n")
    model.stdin.flush()
    line=model.stdout.readline()
    log.write(json.dumps({"request":request,"response":line.rstrip()})+"\n")
    log.flush()
    if not line:
        raise RuntimeError("native model ended during "+request)
    return json.loads(line)


def statistics(rows):
    output={}
    for work in WORDS:
        series={name:[r["ns"] for r in rows if r["round"]>=0 and r["role"]==name and r["work"]==work]
                for name in (*FORTH,*MODELS,"model-aa")}
        series={name:seq for name,seq in series.items() if seq}
        table=output[work]={}
        for name,seq in series.items():
            assert len(seq)==7
            mid=median(seq)
            paired={ref:dict(wins=sum(x<y for x,y in zip(seq,other)),ties=sum(x==y for x,y in zip(seq,other)))
                    for ref,other in series.items() if ref in ("safe-a","fixed-safe","rosetta","model-full-same","model-full-nop")}
            table[name]=dict(ns=seq,median_ns=mid,mad_ns=median(abs(x-mid) for x in seq),paired=paired)
    return output


def same_image_control(runtime, output):
    trials={}
    result={"cases":{},"samples":[]}
    try:
        for name in ("aa-left","aa-right"):
            directory=output/name
            directory.mkdir()
            t=trials[name]=benchmark.Trial(runtime,directory,"safe")
            benchmark.prepare(t,"safe")
            words=capture(t,False,words=("bubble","cswap","do-sieve"))
            assert (t.info["server"],t.info["image"])==(SERVERS["safe"],IMAGES["safe"])
            result["cases"][name]=dict(runtime=t.info,words=words)
        assert result["cases"]["aa-left"]["words"]==result["cases"]["aa-right"]["words"]
        for rnd in range(-1,7):
            names=list(trials)
            if rnd%2: names.reverse()
            for name in names:
                for work in WORDS:
                    ms=benchmark.sample(trials[name],work,{"bubble":[1,5000]})
                    result["samples"].append(dict(round=rnd,role=name,work=work,ns=ms*1000000))
        for t in trials.values():
            t.session.bye(15)
            assert t.session.status==0
    finally:
        for t in trials.values(): t.session.close()
    return result


def run(a):
    assert platform.system()=="Darwin" and platform.machine()=="arm64"
    assert subprocess.check_output(["/usr/bin/arch","-x86_64","/usr/sbin/sysctl","-n","sysctl.proc_translated"],text=True).strip()=="1"
    assert benchmark.hashfile(benchmark.BENCH)==benchmark.SOURCE and benchmark.hashfile(benchmark.HEAP)==benchmark.FIXTURE
    a.out.mkdir()
    report=dict(status="RUNNING", run=os.environ.get("GITHUB_RUN_ID"), commit=os.environ.get("GITHUB_SHA"),
                host=platform.uname()._asdict(),program=benchmark.SOURCE,fixture=benchmark.FIXTURE,
                runtime={},samples=[],model_study=model_rules.STUDY,model_rules=model_rules.RULES)
    path=a.out/"summary.json"
    sessions={}
    model=None
    try:
        report["aa"]=same_image_control(a.runtime,a.out)
        path.write_text(json.dumps(report,indent=2)+"\n")
        for name in FORTH:
            role="x64" if name=="rosetta" else "safe"
            directory=a.out/name
            directory.mkdir()
            trial=sessions[name]=benchmark.Trial(a.runtime,directory,role)
            benchmark.prepare(trial,role,pinned if name=="fixed-safe" else benchmark.include)
            code=capture(trial,role=="x64",words=("bubble","cswap","do-sieve"))
            addresses=trial.numbers("arr . flags . fa . fpan . fcounts . DEPTH . FDEPTH .")
            assert len(addresses)==7 and addresses[-2:]==[0,0]
            assert (trial.info["server"],trial.info["image"])==(SERVERS[role],IMAGES[role])
            report["runtime"][name]=dict(info=trial.info,words=code,addresses=addresses)
        ref=report["runtime"]["safe-a"]
        assert ref["words"]==report["runtime"]["safe-b"]["words"]
        assert ref["addresses"]==report["runtime"]["safe-b"]["addresses"]
        for key in ("program","heap","sieve_heap"):
            assert all(ref["info"][key]==report["runtime"][role]["info"][key] for role in ("safe-b","rosetta"))
        for word,(xt,digest) in FIXED.items():
            got=report["runtime"]["fixed-safe"]["words"][word]
            assert (got["xt"],got["sha256"])==(xt,digest)
        path.write_text(json.dumps(report,indent=2)+"\n")
        output=a.out/"model"
        tool=Path(__file__).with_name("physical_model.py")
        subprocess.run([sys.executable,str(tool),"build","--receipt",str(path),"--out",str(output)],check=True)
        subprocess.run([sys.executable,str(tool),"verify","--out",str(output)],check=True)
        report["verified"]=json.loads((output/"verified.json").read_bytes())
        report["model_build"]={name:benchmark.hashfile(output/name)
                               for name in ("physical-model","physical-core","physical.S","table.h")}
        report["source_files"]={name:benchmark.hashfile(Path(__file__).with_name(name))
                                for name in ("physical_compare.py","physical_model.py","model_oracle.py",
                                             "events.json","resident.py","model_driver.c","model_rules.py")}
        report["compiler"]=subprocess.check_output(["cc","--version"],text=True).splitlines()[0]
        model=subprocess.Popen([str(output/"physical-model")],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        expect=2166136261
        for i in range(1,5001):
            expect=((expect^i)*16777619)&0xffffffff
        order=[FORTH[0],*MODELS[:3],FORTH[1],*MODELS[3:6],FORTH[2],*MODELS[6:9],FORTH[3],*MODELS[9:],"model-aa"]
        same={}
        with (a.out/"model-commands.jsonl").open("x") as log:
            report["model_ready"]=command(model,"READY",log)
            ready=report["model_ready"]["models"]
            assert len({(row["word"],row["config"]) for row in ready})==18
            for body in ready:
                machine=bytes.fromhex(body["code"])
                assert len(machine)==body["bytes"] and hashlib.sha256(machine).hexdigest()==body["body_sha256"]
            for rnd in range(-1,7):
                start=(rnd*3)%len(order)
                roles=order[start:]+order[:start]
                if rnd%2: roles.reverse()
                for role in roles:
                    if role in sessions:
                        t=sessions[role]
                        for work in WORDS:
                            ms=benchmark.sample(t,work,{"bubble":[1,5000]})
                            report["samples"].append(dict(round=rnd,role=role,work=work,ns=ms*1000000))
                    else:
                        rule,form=("full","same") if role=="model-aa" else role.split("-")[1:]
                        for work,short in (("bubble","bubble"),("sieve-heap","sieve")):
                            result=command(model,f"TIME {rule} {form} {short}",log)
                            assert result["ns"]>0 and result["hash"]==(expect if short=="bubble" else benchmark.FLAG_HASH)
                            assert result["entry"] and result["loop_entry"] and len(result["body_sha256"])==64
                            if form=="same":
                                binding=(result["entry"],result["loop_entry"],result["body_sha256"])
                                assert same.setdefault(short,binding)==binding
                            report["samples"].append(dict(round=rnd,role=role,work=work,ns=result["ns"],model=result))
                path.write_text(json.dumps(report,indent=2)+"\n")
        model.stdin.write("QUIT\n")
        model.stdin.flush()
        assert model.wait(timeout=15)==0
        for trial in sessions.values():
            assert trial.numbers("DEPTH . FDEPTH .")==[0,0]
            trial.session.bye(15)
            assert trial.session.status==0
        report["statistics"]=statistics(report["samples"])
        report["status"]="PASS"
    finally:
        if model is not None and model.poll() is None:
            model.terminate()
            model.wait(timeout=15)
        for t in sessions.values(): t.session.close()
        path.write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime",type=lambda x:Path(x).resolve(),required=True)
    p.add_argument("--out",type=lambda x:Path(x).resolve(),required=True)
    run(p.parse_args())
