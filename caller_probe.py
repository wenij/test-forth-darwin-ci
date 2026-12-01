"""Capture real caller bytes and compare natural and pinned safe execution."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess

from benchmark import (BENCH, FIXTURE, FIXTURES, HEAP, SOURCE, Trial, hashfile,
                       include, prepare, sample)

WORDS = ("cswap", "bubble", "do-sieve", "advance", "energy", "nbody-bench")
WORK = ("bubble", "sieve-heap", "nbody")
REFERENCE = Path(__file__).with_name("store_model.json")


def pinned(trial, src, name, enabled):
    assert not enabled
    start = {"program.fs": 0x100000, "heap.fs": 0x1a0000, "flags.fs": 0x200000}[name]
    lines = []
    offset = start
    for row in src.splitlines():
        if row.startswith(": ") or not lines:
            # These checks also prevent a short arena or a larger definition
            # from causing an overlap in the diagnostic session.
            lines.append(f"CODE-ORIGIN {offset} + DUP CP @ U< THROW DUP CODE-LIMIT U>= THROW CP !")
            offset += 8192
        lines.append(row)
    if name == "program.fs":
        lines.insert(0, "NAME-ORIGIN $90000 + DUP NP @ U< THROW DUP NAME-LIMIT U>= THROW NP !")
    return include(trial, "\n".join(lines)+"\n", name, False)


def capture(t, translated, words=WORDS):
    t.call(": cp-octets SWAP ?DO I C@ U. LOOP ;")
    if translated:
        # The upper bound is the next CFA across all live word lists,
        # following dfwforth's include/see-all.frt.
        t.call("0 VALUE cp-xt 0 VALUE cp-hi")
        t.call(": cp-consider HEAD> @ DUP cp-xt U> IF DUP cp-hi U< IF TO cp-hi ELSE DROP THEN ELSE DROP THEN ;")
        t.call(": cp-scan @ BEGIN ?DUP WHILE DUP cp-consider HEAD>LINK @ REPEAT ;")
        t.call(": cp-end TO cp-xt HERE TO cp-hi W-LINK @ BEGIN ?DUP WHILE DUP cp-scan CELL+ @ REPEAT cp-hi ;")

    def octets(lo, hi):
        values = bytearray()
        for pc in range(lo, hi, 192):
            values.extend(t.numbers(f"{pc} {min(pc+192,hi)} cp-octets"))
        assert len(values) == hi-lo
        return bytes(values)

    found = {}
    for word in words:
        if translated:
            xt, header, limit = t.numbers(f"' {word} . HEAD' {word} HEAD> @ DUP . cp-end .")
            assert 0 < limit-header <= 65536
            if xt != header:
                stub = octets(header,header+35)
                assert all(stub[k]==0x68 for k in (10,15,20,25)) and stub[30]==0xe9
                assert int.from_bytes(stub[21:25],"little") == xt
                end = header
            else:
                end = limit
        else:
            xt, header, end = t.numbers(f"' {word} . HEAD' {word} DUP 8 + @ . 40 + @ .")
            assert xt == header and (xt|end)&3 == 0
        assert 0 < end-xt <= 65536, (word,xt,end)
        data = octets(xt,end)
        found[word] = dict(xt=xt, header=header, end=end, sha256=hashlib.sha256(data).hexdigest(), code=data.hex())
    assert t.numbers("DEPTH . FDEPTH .") == [0,0]
    return found


def signed(value, bits):
    sign = 1 << (bits-1)
    return (value ^ sign) - sign


def loop_shape(data):
    """Normalize PC-relative addresses while keeping each internal edge."""
    ops = [int.from_bytes(data[i:i+4],"little") for i in range(0,len(data),4)]
    tails = [i for i in range(len(ops)-14)
             if ops[i:i+4] == [0x910004e7,0xb1000508,0xa9002347,0x540000c6]]
    if len(tails) != 1:
        return None
    tail, = tails
    back = ops[tail+8]
    if back >> 26 != 5:
        return None
    first = tail+8+signed(back & 0x3ffffff,26)
    if not 0 < first < tail:
        return None
    stop = tail+14
    rows = []
    for i in range(first, stop):
        op = ops[i]
        if op & 0x9f000000 == 0x10000000:
            rows.append(["adr",op & 31])
            continue
        if op >> 26 in (5,37):
            target = i+signed(op & 0x3ffffff,26)
            op &= 0xfc000000
        elif op & 0xff000010 == 0x54000000 or op & 0x7e000000 == 0x34000000:
            target = i+signed((op>>5)&0x7ffff,19)
            op &= ~0xffffe0
        else:
            rows.append(op)
            continue
        rows.append([op,target-first if first <= target < stop else "external"])
    return hashlib.sha256(json.dumps(rows,separators=(",",":")).encode()).hexdigest()


def run(args, trial_factory=Trial, *, include_x64=True):
    assert hashfile(BENCH)==SOURCE and hashfile(HEAP)==FIXTURE
    args.out.mkdir()
    reference = json.loads((FIXTURES/"reference.json").read_text())
    reference["bubble"] = [1,5000]
    model = json.loads(REFERENCE.read_text())
    assert hashfile(Path(__file__).with_name("store_replay.c")) == model["replay"]
    report = dict(status="RUNNING", host=platform.uname()._asdict(), model=model, runtime={}, samples=[])
    trials = {}
    try:
        for layout in ("natural","fixed"):
            directory = args.out/layout
            directory.mkdir()
            for role in (("stock","safe","x64") if layout=="natural" and include_x64 else ("stock","safe")):
                t = trial_factory(args.runtime,directory,role)
                key = layout+"-"+role
                trials[key] = t
                prepare(t,role,load=pinned if layout=="fixed" else include)
                words = capture(t,role=="x64")
                data = t.numbers("arr . flags . bx . by . bz . bvx . bvy . bvz . bm .")
                headers = t.numbers("HEAD' arr . HEAD' flags .")
                report["runtime"][key] = dict(**t.info,words=words,data=data,headers=headers)
        left,right = (report["runtime"]["fixed-"+k] for k in ("stock","safe"))
        assert all(left["words"][w]["xt"] == right["words"][w]["xt"] for w in WORDS)
        report["equal_fixed_data_addresses"] = left["data"] == right["data"]
        report["equal_fixed_headers"] = left["headers"] == right["headers"]
        report["equal_fixed_bytes"] = {w: left["words"][w]["code"]==right["words"][w]["code"] for w in WORDS}
        report["matched_store_model"] = {}
        for name in ("bubble","do-sieve"):
            data = bytes.fromhex(report["runtime"]["natural-safe"]["words"][name]["code"])
            report["matched_store_model"][name] = loop_shape(data)==model["loops"][name]
        report["replay_sha256"] = hashfile(args.replay)
        replays = {"replay": args.replay}
        study = getattr(args, "store_study", None)
        if study is not None:
            model = json.loads(REFERENCE.with_name("store_sensitivity.json").read_text())
            assert hashfile(REFERENCE.with_name("store_sensitivity.c")) == model["source"]
            candidate = report["runtime"]["natural-safe"]
            assert candidate["image"] == model["image"]
            for name, shape in model["loops"].items():
                assert loop_shape(bytes.fromhex(candidate["words"][name]["code"])) == shape
            binaries = {}
            for level in model["levels"]:
                exe = study / ("stores-" + level)
                replays["stores-" + level] = exe
                binaries[level] = hashfile(exe)
            report["store_study"] = dict(model=model, binaries=binaries)
        keys = list(trials)+list(replays)
        for n in range(-1,7):
            order = keys[n%len(keys):]+keys[:n%len(keys)]
            if n%2: order.reverse()
            for key in order:
                for word in WORK:
                    if key in replays:
                        if word == "nbody":
                            continue
                        elapsed = int(subprocess.check_output([replays[key],word],text=True))/1_000_000
                    else:
                        elapsed = sample(trials[key],word,reference)
                    assert elapsed>0
                    report["samples"].append(dict(round=n,case=key,word=word,ms=elapsed))
        for t in trials.values():
            t.session.bye(10)
            assert t.session.status==0
        assert len(report["samples"]) == (len(trials)*len(WORK) + len(replays)*2)*8
        report["status"]="PASS"
        print("PASS", len(report["samples"]), "workload measurements", flush=True)
    finally:
        for t in trials.values():
            t.session.close()
        (args.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","out","replay"):
        p.add_argument("--"+name,type=lambda v:Path(v).resolve(),required=True)
    p.add_argument("--store-study", type=Path)
    run(p.parse_args())
