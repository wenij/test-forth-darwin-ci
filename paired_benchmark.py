"""Run the iForth EXP-025 workloads using just the Darwin runtime bundle."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import time

from session import NUMBER, Session

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BENCH = FIXTURES / "bench-body.fs"
HEAP = FIXTURES / "fannkuch-heap.frt"
SOURCE = "8aa82b01380470e636bebbd496c2ec9836029df93c4b7e4c0443538978a5cc63"
FIXTURE = "b8fc70820318b0e58fef8bdf335ddd2c6817259381bdbc82f2c744f7a7fe8271"
SHORT = ("fib", "bubble", "fp", "matmul", "nbody", "spectral", "fannkuch-heap", "sieve-heap")
# A single delay on a shared runner can last as long as a whole sample of these
# workloads (each under one second under Rosetta). Every round runs them REPEAT
# times, cycling through the round's role order each time, and keeps the
# shortest time of each role; all runs are recorded.
REPEATED = ("fib", "bubble", "fannkuch-heap", "sieve-heap")
REPEAT = 3
SHAPE = [*range(1, 11), 1, 8, 4, 10, 2, 6, 3, 5, 7, 9, *([0] * 12)]
FLAG_HASH = 2058782908


def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()


class Trial:
    def __init__(self, runtime, out, label):
        self.view = out / label
        self.view.mkdir()
        (self.view / "config64").mkdir()
        for module in sorted((runtime / "common").rglob("*")):
            if module.is_file():
                relative = module.relative_to(runtime / "common")
                target = self.view / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                override = runtime / "stock" / relative
                source = override if label == "stock" and override.is_file() else module
                target.symlink_to(source)

        translated = label == "x64"
        server = runtime / "bin" / ("iforth-x64" if translated else "iforth-a64")
        stock_server = runtime / "bin" / "iforth-a64-stock"
        if label == "stock" and stock_server.is_file():
            server = stock_server
        image_name = {"stock": "stock-a64.img", "safe": "candidate-a64.img",
                      "numeric": "candidate-a64.img", "x64": "darwin-x64.img"}[label]
        image = runtime / "bin" / image_name
        env = dict(os.environ, IFORTH=str(self.view), IFORTHBIN64=str(image),
                   LANG="POSIX", TERM="xterm-256color")
        for key in ("LC_ALL", "LC_CTYPE", "LC_MESSAGES", "IFORTH_OPTIONS", "IFORTH_VERBOSE"):
            env.pop(key, None)
        if translated:
            env.pop("IFORTH_A64_CLI", None)
            argv = ["/usr/bin/arch", "-x86_64", server, "INCLUDE", "iforth.prf"]
        else:
            env["IFORTH_A64_CLI"] = "1"
            argv = [server, "-i", image]
        self.session = Session(argv, env, self.view, b"FORTH>", out / (label + ".raw"))
        self.info = dict(server=hashfile(server), image=hashfile(image))

    def call(self, cmd):
        return self.session.call(cmd, 60)[1]

    def numbers(self, cmd):
        return [int(x) for x in NUMBER.findall(self.call(cmd))]


def verify(trial, word, expected):
    cmd = f"17 SET-PRECISION ' {word}-bench fk-time"
    values = [Decimal(x.decode()) for x in NUMBER.findall(trial.call(cmd))]
    ms = int(values.pop())
    target = [Decimal(str(v)) for v in expected]
    tol = {"nbody": Decimal("2e-12"), "spectral": Decimal("5e-9")}.get(word, 0)
    assert len(values) == len(target) and all(abs(x-y) <= tol for x, y in zip(values, target))
    if word == "bubble":
        assert trial.numbers("fk-sorted .") == [-1]
    assert trial.numbers("DEPTH . FDEPTH .") == [0, 0]
    return ms


def annotate(source):
    # Add ownership declarations at allocation sites. All colon bodies remain original.
    arrays={'CREATE flags sz ALLOT':'flags sz','sz ALLOCATE THROW CONSTANT flags':'flags sz',
            'CREATE arr nel CELLS ALLOT':'arr nel CELLS','CREATE fa      FNUM ALLOT':'fa FNUM',
            'CREATE fpan    FNUM ALLOT':'fpan FNUM','CREATE fcounts FNUM ALLOT':'fcounts FNUM',
            'FNUM ALLOCATE THROW CONSTANT fa':'fa FNUM','FNUM ALLOCATE THROW CONSTANT fpan':'fpan FNUM',
            'FNUM ALLOCATE THROW CONSTANT fcounts':'fcounts FNUM'}
    lines=[]
    for row in source.splitlines():
        lines.append(row)
        for declaration,pair in arrays.items():
            if row==declaration or row.startswith(declaration+' '):
                lines.append(pair+' NUMERIC-BUFFER')
                break
    return 'NUMERIC{\n'+'\n'.join(lines)+'\n}NUMERIC\n'


def include(t,src,name,enabled):
    path=t.view/name
    path.write_text(annotate(src) if enabled else src)
    t.call('INCLUDE '+name)
    return hashfile(path)


def prepare(t, label, load=include):
    start=time.monotonic()
    t.session.startup()
    t.info['startup_seconds']=time.monotonic()-start
    start=time.monotonic()
    candidate=label=='numeric'
    if label!='x64':
        t.info['startup_optimize'],=t.numbers('OPTIMIZE @ .')
        assert t.info['startup_optimize'] == 1
    if candidate:
        t.call('INCLUDE a64/lib/numeric.frt')
    bench = BENCH.read_text()
    t.info['program'] = load(t, bench, 'program.fs', candidate)
    t.call(': fk-time TIMER-RESET EXECUTE MS? . ;')
    t.call(': fk-sorted -1 nel 0 DO arr I CELLS + @ I 1+ = AND LOOP ;')
    t.call(': fk-bytes 10 0 DO DUP I + C@ . LOOP DROP ;')
    t.call(': fk-state fa fk-bytes fpan fk-bytes fcounts fk-bytes DEPTH . FDEPTH . ;')
    t.info['initial_counts0'],=t.numbers('fcounts C@ .')
    t.call(': flags-hash 2166136261 8190 0 DO OVER I + C@ XOR 16777619 * $FFFFFFFF AND LOOP NIP U. ;')
    t.call(': original-flags flags flags-hash ;')
    t.call(': original-address flags ;')
    t.info['heap']=load(t,HEAP.read_text(),'heap.fs',candidate)
    t.call('fa 10 ERASE fpan 10 ERASE fcounts 10 ERASE')
    t.call(': heap-state fa fk-bytes fpan fk-bytes fcounts fk-bytes DEPTH . FDEPTH . ;')
    sieve=bench.split('\n: fib (')[0]
    assert sieve.count('CREATE flags sz ALLOT')==1
    sieve=sieve.replace('CREATE flags sz ALLOT','sz ALLOCATE THROW CONSTANT flags').replace(': sieve-bench ',': sieve-heap-bench ')
    t.info['sieve_heap']=load(t,sieve,'flags.fs',candidate)
    t.call(': heap-flags flags flags-hash ;')
    if candidate:
        t.call('NUMERIC-ON')
    t.info['prepare_seconds']=time.monotonic()-start
    assert t.numbers('DEPTH . FDEPTH .')==[0,0]


def sample(t, word, expected):
    if word=='fannkuch-heap':
        ans,ms=t.numbers("' fannkuch-heap-bench fk-time")
        assert ans==38 and t.numbers('heap-state')==SHAPE
    elif word=='sieve-heap':
        ans,ms=t.numbers("' sieve-heap-bench fk-time")
        assert ans==1839 and t.numbers('heap-flags DEPTH . FDEPTH .')==[FLAG_HASH,0,0]
    else:
        ms=verify(t, word, expected[word])
        if word=='fannkuch':
            shape=SHAPE.copy()
            shape[20]=t.info['initial_counts0']
            assert t.numbers('fk-state')==shape
        if word=='sieve':
            assert t.numbers('original-flags')==[FLAG_HASH]
    assert ms>0
    return ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capture-callers", action="store_true")
    args = parser.parse_args()
    args.runtime = args.runtime.resolve()
    args.out = args.out.resolve()
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("run the benchmark on an arm64 macOS host")
    args.out.mkdir()
    reference = FIXTURES / "reference.json"
    assert hashfile(HEAP) == FIXTURE and hashfile(BENCH) == SOURCE
    expected = dict(sieve=[1839], fib=[9227465], bubble=[1, 5000], fp=[20000000],
                    fannkuch=[38], **json.loads(reference.read_text()))
    report = dict(status="RUNNING", host=platform.uname()._asdict(), fixture=FIXTURE,
                  source=SOURCE, reference=hashfile(reference),
                  repeat=dict(words=list(REPEATED), count=REPEAT, statistic="min"), samples=[], cases={})
    sessions = {}
    labels = ["stock", "safe", "numeric", "x64"]
    try:
        for label in labels:
            trial = sessions[label] = Trial(args.runtime, args.out, label)
            prepare(trial, label)
            report["cases"][label] = trial.info
        for round_no in range(-1, 7):
            # Always run the two ordinary implementations next to each other.
            # Counterbalance both the order within that pair and its position.
            for index, word in enumerate((*SHORT, "sieve", "fannkuch")):
                pair = ["safe","x64"] if (round_no+index)%2 else ["x64","safe"]
                other = ["stock","numeric"] if (round_no+index)%4<2 else ["numeric","stock"]
                order = pair+other if (round_no+index)%4 in (0,3) else other+pair
                order = [label for label in order if label != "x64" or word in SHORT]
                runs = {label: [] for label in order}
                for _ in range(REPEAT if word in REPEATED else 1):
                    for label in order:
                        trial = sessions[label]
                        before = trial.numbers("NUMERIC-COUNTS 2@ . .") if label == "numeric" else None
                        start_ns = time.monotonic_ns()
                        elapsed = sample(trial, word, expected)
                        run = dict(ms=elapsed, start_ns=start_ns, end_ns=time.monotonic_ns())
                        if before is not None:
                            after = trial.numbers("NUMERIC-COUNTS 2@ . .")
                            run["paths"] = [right - left for left, right in zip(before, after)]
                            if word in ("fib", "bubble", "fannkuch-heap", "sieve-heap", "sieve", "fannkuch"):
                                assert run["paths"][0] >= 1 and run["paths"][1] == 0, (word, label, run)
                        runs[label].append(run)
                for label in order:
                    best = min(runs[label], key=lambda run: run["ms"])
                    row = dict(round=round_no, case=label, word=word, **best)
                    if len(runs[label]) > 1:
                        row["runs"] = runs[label]
                    report["samples"].append(row)
        flags = bytearray([1]) * 8190
        for i in range(len(flags)):
            if flags[i]:
                step = 2 * i + 3
                flags[step::step] = bytes(len(flags[step::step]))
        assert sum(flags) == 1839
        for label, trial in sessions.items():
            trial.call(": flag-slice 0 DO DUP I + C@ . LOOP DROP ;")
            for base in (("flags",) if label == "x64" else ("original-address", "flags")):
                for offset in range(0, len(flags), 512):
                    chunk = flags[offset:offset + 512]
                    assert trial.numbers(f"{base} {offset} + {len(chunk)} flag-slice") == list(chunk)
            if args.capture_callers and label in ("stock", "safe", "x64"):
                from caller_probe import capture
                trial.info["callers"] = capture(trial, label == "x64", ("bubble", "cswap", "do-sieve", "flips", "matmul", "advance"))
            trial.session.bye(10)
            assert trial.session.status == 0
        report["status"] = "PASS"
    except Exception as exc:
        report.update(status="FAIL", error=repr(exc))
        raise
    finally:
        for trial in sessions.values():
            trial.session.close()
        (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
