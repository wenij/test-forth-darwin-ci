"""Check ordinary dictionary bindings, mode fallback and a freshly saved system on one host."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path

from benchmark import FIXTURE, HEAP, SHAPE, Trial, hashfile

SOURCE = """\
CREATE cv-area 9 ALLOT
19 CONSTANT cv-bound
' cv-bound CONSTANT cv-first
: cv-test cv-area 5 + C@ cv-bound < ;
: cv-gt C@ 1 > ;
: cv-eq C@ 2 = ;
VARIABLE cv-written
: cv-event 483 cv-written ! -77 THROW ;
: cv-recover ['] cv-event CATCH ;
203 CONSTANT cv-bound
: cv-new cv-area 5 + C@ cv-bound < ;
: cv-table cv-area 5 + DUP cv-gt . cv-eq . cv-test . cv-new . cv-first EXECUTE . ;
"""


@contextmanager
def session(runtime, out, label):
    out.mkdir()
    t = Trial(runtime, out, label)
    try:
        t.session.startup()
        yield t
        t.session.bye(15)
        assert t.session.status == 0
    finally:
        t.session.close()


def expect(trial, rows, command, expected):
    values = trial.numbers(command)
    assert values == expected, (command, values, expected)
    rows.append(dict(command=command, values=values))


def exercise(t, rows):
    for value in (0, 1, 2, 18, 19, 202, 203, 255):
        expect(t, rows, f"{value} cv-area 5 + C! cv-table DEPTH . FDEPTH .",
               [-int(value > 1), -int(value == 2), -int(value < 19), -int(value < 203), 19, 0, 0])
    expect(t, rows, "cv-recover . cv-written @ . 20 22 + . DEPTH . FDEPTH .", [-77, 483, 42, 0, 0])


def code(t, word):
    start, end = t.numbers(f"HEAD' {word} DUP 8 + @ . 40 + @ .")
    ops = t.numbers(f"{end} {start} cv-dump")
    assert 0 < end - start == len(ops) * 4
    return dict(start=start, end=end, instructions=ops)


def native_dump(t):
    t.call(": cv-dump ?DO I L@ U. 4 +LOOP ;")
    return {w: code(t, w) for w in ("cv-test", "cv-gt", "cv-eq", "cv-new")}


def heap(t, rows):
    (t.view / "heap.frt").write_bytes(HEAP.read_bytes())
    assert hashfile(t.view / "heap.frt") == FIXTURE
    t.call("INCLUDE heap.frt")
    t.call("fa 10 ERASE fpan 10 ERASE fcounts 10 ERASE")
    expect(t, rows, "fannkuch .", [38])
    t.call(": cv-bytes 10 0 DO DUP I + C@ . LOOP DROP ;")
    expect(t, rows, "fa cv-bytes fpan cv-bytes fcounts cv-bytes DEPTH . FDEPTH .", SHAPE)


def run(runtime, out):
    out.mkdir()
    result = dict(status="RUNNING", cases={})
    save = out / "cv.img"
    try:
        for name in ("safe", "x64", "fallback"):
            label = "x64" if name == "x64" else "safe"
            with session(runtime, out / name, label) as t:
                rows = []
                case = result["cases"][name] = dict(runtime=t.info, checks=rows)
                if name != "x64":
                    expect(t, rows, "OPTIMIZE @ .", [1])
                if name == "fallback":
                    t.call("0 OPTIMIZE !")
                    expect(t, rows, "OPTIMIZE @ .", [0])
                path = t.view / "bindings.frt"
                path.write_text(SOURCE)
                case["source"] = hashfile(path)
                t.call("INCLUDE bindings.frt")
                exercise(t, rows)
                if name != "x64":
                    case["code"] = native_dump(t)
                if name == "safe":
                    t.call("VARIABLE cv-colds 0 cv-colds ! : cv-cold 1 cv-colds +! ; ' cv-cold AtCold")
                    expect(t, rows, "cv-colds @ .", [0])
                    t.call("SAVE-SYSTEM " + str(save))
                    assert save.is_file()
                heap(t, rows)

        assert len({c["source"] for c in result["cases"].values()}) == 1
        a, b = (result["cases"][k]["code"] for k in ("safe","fallback"))
        assert any(a[w]["instructions"] != b[w]["instructions"] for w in a)
        view = out / "saved-runtime"
        view.mkdir()
        (view / "common").symlink_to(runtime / "common")
        (view / "bin").mkdir()
        (view / "bin/iforth-a64").symlink_to(runtime / "bin/iforth-a64")
        (view / "bin/candidate-a64.img").symlink_to(save)
        with session(view, out / "cold", "safe") as t:
            rows = []
            case = result["cases"]["cold"] = dict(runtime=t.info, checks=rows)
            expect(t, rows, "cv-colds @ . OPTIMIZE @ . DEPTH . FDEPTH .", [1, 1, 0, 0])
            exercise(t, rows)
            case["code"] = {w: code(t, w) for w in a}
            assert case["code"] == a and t.info["image"] == hashfile(save)
            heap(t, rows)
        result["status"] = "PASS"
    finally:
        (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.runtime.resolve(), args.out.resolve())
