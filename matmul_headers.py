"""Separate historical matmul caller and dictionary-header placement on one runner."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import platform

from benchmark import BENCH, FIXTURES, SOURCE, Trial, hashfile, include, verify
from caller_probe import capture as capture_bytes
from matmul_probe import WORDS, capture

CONFIGS = {"raw026":"safe", "raw025":"stock", "code025":"stock", "both025":"stock", "code026":"safe", "rosetta":"x64"}
IMAGES = {"stock":"8b62fe5828338653b995fed1e30158c3dde922f61e68f4903b35318855caa488",
          "safe":"09b3bbf8bf3cb5a340e3634224935a14cb223da0064c44c81eaeb626208f4c12",
          "x64":"b301cfc1745748f3b4697712064ce5813586e7afc98143712e8c8f883de903cb"}
MARK = "200 CONSTANT MN"


def instrument(source, target, names):
    assert source.splitlines().count(MARK) == 1
    rows = [f": mm-header-{i} ;" for i in range(names)]
    rows.append(f"{target} DUP CP @ U< THROW DUP CODE-LIMIT U>= THROW CP !")
    return source.replace("\n" + MARK + "\n", "\n" + "\n".join(rows + [MARK]) + "\n")


def arm(t, source, target=None, names=0):
    t.session.startup()
    assert t.numbers("OPTIMIZE @ .") == [1]
    t.call("-1 OPTIMIZE !")
    content = source if target is None else instrument(source, target, names)
    program = include(t, content, "program.fs", False)
    t.call(": fk-time TIMER-RESET EXECUTE MS? . ;")
    header = {w: t.numbers("HEAD' " + w + " .")[0] for w in WORDS}
    return dict(**t.info, program=program, nt=header, **capture(t))


def confirm(cases):
    a = cases["raw025"]
    b = cases["raw026"]
    c = cases["code025"]
    d = cases["both025"]
    e = cases["code026"]
    for case in (b,c,d,e):
        assert case["data"] == a["data"]
    assert e["entries"] == b["entries"] and e["nt"] == b["nt"]
    assert a["nt"] == c["nt"] and d["nt"] == b["nt"]
    for name in WORDS:
        assert b["nt"][name] - a["nt"][name] == 384
        for case in (c,d,e):
            assert case["entries"][name]["xt"] == b["entries"][name]["xt"]
            assert case["entries"][name]["end"] == b["entries"][name]["end"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime", "out"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    assert (platform.system(), platform.machine()) == ("Darwin", "arm64")
    assert hashfile(args.runtime.parent / "darwin-runtime.tar.gz") == "7d653cd8cac5406db7af1d06a34c551e2f8ab10bd01b33657bf0429aa0b7f747"
    assert hashfile(BENCH) == SOURCE
    args.out.mkdir()
    expected = json.loads((FIXTURES/"reference.json").read_bytes())["matmul"]
    report = dict(status="RUNNING", host=platform.uname()._asdict(), cases={}, samples=[])
    cases = report["cases"]
    sessions = {}
    try:
        with ExitStack() as stack:
            for key,label in CONFIGS.items():
                folder = args.out/key
                folder.mkdir()
                t = sessions[key] = Trial(args.runtime, folder, label)
                stack.callback(t.session.close)
                assert t.info["image"] == IMAGES[label]
                if label == "x64":
                    t.session.startup()
                    program = include(t, BENCH.read_text(), "program.fs", False)
                    t.call(": fk-time TIMER-RESET EXECUTE MS? . ;")
                    cases[key] = dict(**t.info, program=program, words=capture_bytes(t, True, ("matmul", "matmul-bench")))
                else:
                    target = None if key.startswith("raw") else cases["raw026"]["entries"]["MN"]["xt"]
                    cases[key] = arm(t, BENCH.read_text(), target, 3 if key == "both025" else 0)
            confirm(cases)
            for rnd in range(-1, 7):
                keys = list(CONFIGS)
                start = rnd % len(keys)
                order = keys[start:] + keys[:start]
                if rnd % 2:
                    order.reverse()
                for key in order:
                    ms = verify(sessions[key], "matmul", expected)
                    report["samples"].append(dict(round=rnd, case=key, ms=ms))
            for t in sessions.values():
                t.session.bye(10)
                assert t.session.status == 0
            report["status"] = "PASS"
    finally:
        (args.out/"summary.json").write_text(json.dumps(report, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
