"""Run EXP-025/026 matmul in natural and pinned layouts in one Darwin job."""
import argparse
import json
from pathlib import Path
import re
from statistics import median

from benchmark import BENCH, FIXTURES, SOURCE, Trial, hashfile, include, verify

WORDS = ("MN", "mA", "mB", "mC", "rv", "cv", "m!", "m@", "init-mats", "matmul", "matmul-bench")


def pinned(text):
    # Allocate from the existing code arena. The original array sizes,
    # data allocator and colon bodies stay exactly as in bench-body.fs.
    out, found = [], []
    for row in text.replace("VARIABLE rv  VARIABLE cv", "VARIABLE rv\nVARIABLE cv").splitlines():
        m = re.match(r"^(?:200 CONSTANT|CREATE|VARIABLE|:)\s+(\S+)", row)
        if m and m[1] in WORDS:
            i = WORDS.index(m[1])
            found.append(m[1])
            out.append(f"CODE-ORIGIN \u0024{0x100000+i*0x1000:x} + CP !")
        out.append(row)
    assert tuple(found) == WORDS
    return "\n".join(out) + "\n"


def capture(t):
    t.call(": probe-dump ( lo hi -- ) SWAP ?DO I L@ U. 4 +LOOP ;")
    origin, limit = t.numbers("IMAGE-ORIGIN . CP @ .")
    entries = {}
    targets = {}
    for name in WORDS:
        start, end = t.numbers(f"HEAD' {name} DUP 8 + @ . 40 + @ .")
        values = []
        for addr in range(start, end, 512):
            values.extend(t.numbers(f"{addr} {min(end,addr+512)} probe-dump"))
        assert len(values)*4 == end-start
        branches = {}
        for i, op in enumerate(values):
            # B/BL target in the executable kernel or a dynamic definition.
            if op >> 26 not in (0b000101, 0b100101):
                continue
            disp = op & 0x3ffffff
            dst = start + 4*i + 4*(disp-0x4000000 if disp & 0x2000000 else disp)
            if not origin <= dst <= limit-32:
                continue
            branches[hex(start+i*4)] = hex(dst)
            if hex(dst) not in targets:
                targets[hex(dst)] = t.numbers(f"{dst} {dst+32} probe-dump")
        entries[name] = dict(xt=start, end=end, words=values, direct_branches=branches)
    return dict(entries=entries, target_prefixes=targets,
                data=t.numbers("mA . mB . mC . rv . cv ."), origin=origin)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","out"):
        p.add_argument("--"+name,type=lambda v:Path(v).resolve(),required=True)
    args=p.parse_args()
    args.out.mkdir()
    assert hashfile(BENCH) == SOURCE
    expected=json.loads((FIXTURES/"reference.json").read_text())["matmul"]
    jobs={}
    report=dict(cases={},samples=[],status="RUNNING")
    try:
        for layout in ("natural","fixed"):
            sub=args.out/layout
            sub.mkdir()
            for label in ("stock","safe"):
                t=Trial(args.runtime,sub,label)
                key=layout+"-"+label
                jobs[key]=t
                t.session.startup()
                assert t.numbers("OPTIMIZE @ .")==[1]
                # Match the historical CI setup before the INCLUDE.
                t.call("-1 OPTIMIZE !")
                program=BENCH.read_text() if layout=="natural" else pinned(BENCH.read_text())
                digest=include(t,program,"program.fs",False)
                t.call(": fk-time TIMER-RESET EXECUTE MS? . ;")
                report["cases"][key]=dict(**t.info,program=digest,**capture(t))
        a,b=(report["cases"]["fixed-"+k] for k in ("stock","safe"))
        assert all(a["entries"][w]["xt"]==b["entries"][w]["xt"] for w in WORDS)
        for rnd in range(-1,7):
            keys=list(jobs)
            shift=rnd%4
            for key in keys[shift:]+keys[:shift]:
                ms=verify(jobs[key],"matmul",expected)
                report["samples"].append(dict(round=rnd,case=key,ms=ms))
        for t in jobs.values():
            t.session.bye(10)
            assert t.session.status==0
        for key in jobs:
            vals=[x["ms"] for x in report["samples"] if x["case"]==key and x["round"]>=0]
            report["cases"][key].update(median=median(vals),mad=median(abs(x-median(vals)) for x in vals))
        report["status"]="PASS"
    finally:
        for t in jobs.values():
            t.session.close()
        (args.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
