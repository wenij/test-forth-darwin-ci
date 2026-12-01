"""Time ordinary heap INCLUDE on both architectures in the same macOS job."""
import argparse
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import platform
from statistics import median

from benchmark import FIXTURE, HEAP, SHAPE, Trial, hashfile
from caller_probe import capture


LEGACY_IMAGES = {
    "026": ("previous", "safe", "09b3bbf8bf3cb5a340e3634224935a14cb223da0064c44c81eaeb626208f4c12"),
    "v11": ("runtime", "stock", "afae27a5bfe4155dcc4d5300e8084ebfb919341229b7735e7a062223eba7e01d"),
    "v12": ("runtime", "safe", "6a08eb84db490c4301b517bafb9e200c1706555b6d7133fd948e82bc577937a7"),
    "x64": ("runtime", "x64", "b301cfc1745748f3b4697712064ce5813586e7afc98143712e8c8f883de903cb"),
}
RUNTIMES = {
    "runtime-v12": ("d34ee032fb47408ea3c475efefbe23647f540429f07c426b39f670beed234b4d",
                    "v12", LEGACY_IMAGES),
    "runtime-v14": ("4c9156c7068089264b6871ce8f0d483c267b3af69a8a6387b34c4356c7188da4", "v14", {
        "026": LEGACY_IMAGES["026"],
        "v13": ("runtime", "stock", "10a82abdad3c26bdf50c6f05ae8db3a7dd5f12b9f15ef91ebf663106d5e26560"),
        "v14": ("runtime", "safe", "6b276199bd1f094be258ed18da9154c744736d8d5c9c5ea7108093178006130a"),
        "x64": LEGACY_IMAGES["x64"],
    }),
}
SERVERS = {
    "arm64": "ad280241f367073ba08501b631b03afbb6cccc6602ea343ee048715716a5e692",
    "x64": "4bd31ed354bdc99a8be9486b36928a6e2fd3f9e088aa1ba1a0bd90ca7da4c161",
}


@contextmanager
def process(args, folder, image):
    folder.mkdir(parents=True)
    bundle, label, expected = args.images[image]
    t = Trial(getattr(args, bundle), folder, label)
    try:
        assert t.info["image"] == expected
        assert t.info["server"] == SERVERS["x64" if label == "x64" else "arm64"]
        (t.view / "heap.frt").write_bytes(HEAP.read_bytes())
        assert hashfile(t.view / "heap.frt") == FIXTURE
        t.info["startup_s"], _ = t.session.startup()
        if label != "x64":
            assert t.numbers("OPTIMIZE @ .") == [1]
        configure_clock(t, label == "x64")
        t.call("2VARIABLE ci-stamp : ci-octets 10 0 DO DUP I + C@ . LOOP DROP ;")
        assert t.numbers("DEPTH . FDEPTH .") == [0, 0]
        t.info["cp"], = t.numbers("CP @ .")
        yield t
        t.session.bye(10)
        assert t.session.status == 0
    finally:
        t.session.close()


def configure_clock(t, translated):
    # Both images expose server service 20, CLOCK_MONOTONIC in nanoseconds.
    # A64 exports UTIME; the stock x64 dictionary exposes its DF result.
    definition = "0 20 SYSCALL DROP DF@ 1E-3 F* F>D" if translated else "UTIME"
    t.call(": ci-now " + definition + " ;")
    first, second = t.numbers("ci-now D. ci-now D.")
    assert 0 < first <= second


def measure(t, count, get_code):
    times = []
    result = dict(runtime=t.info.copy(), include_us=times)
    for i in range(count):
        t.call("MARKER ci-unwind")
        us, value, ds, fs = t.numbers("ci-now ci-stamp 2! INCLUDE heap.frt ci-now ci-stamp 2@ D- D. FNUM . DEPTH . FDEPTH .")
        assert us > 0 and (value, ds, fs) == (10, 0, 0)
        times.append(us)
        if i == count - 1:
            t.call("fa 10 ERASE fpan 10 ERASE fcounts 10 ERASE")
            ans, ms = t.numbers("TIMER-RESET fannkuch . MS? .")
            assert ans == 38 and ms > 0
            state = t.numbers("fa ci-octets fpan ci-octets fcounts ci-octets DEPTH . FDEPTH .")
            assert state == SHAPE
            result.update(answer=ans, run_ms=ms, state=state)
            if get_code:
                result["code"] = capture(t, t.info["server"] == SERVERS["x64"],
                                         ("flip", "flips", "fannkuch"))
        assert t.numbers("ci-unwind CP @ . DEPTH . FDEPTH .") == [t.info["cp"], 0, 0]
    result["median_us"] = median(times)
    return result


def group(args, data, phase, labels):
    with ExitStack() as stack:
        resident = {}
        for label, image in labels:
            resident[label] = stack.enter_context(process(args, args.out / phase / "resident" / label, image))
        for rnd in range(-1, 7):
            shift = rnd % len(labels)
            order = labels[shift:] + labels[:shift]
            if len(labels) > 2 and (rnd // len(labels)) % 2:
                order = order[::-1]
            for label, image in order:
                for mode in (("fresh", "resident") if rnd % 2 else ("resident", "fresh")):
                    if mode == "fresh":
                        folder = args.out / phase / mode / str(rnd) / label
                        with process(args, folder, image) as t:
                            row = measure(t, 1, phase == "compare" and rnd == -1)
                    else:
                        row = measure(resident[label], 3, False)
                    data["rows"].append(dict(phase=phase, round=rnd, case=label, mode=mode, **row))
                    save(args, data)


def save(args, data):
    (args.out / "summary.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "runtime", "previous"):
        parser.add_argument("--" + name, required=True, type=lambda s: Path(s).resolve())
    parser.add_argument("--tag", choices=RUNTIMES, default="runtime-v12")
    args = parser.parse_args()
    archive, candidate, args.images = RUNTIMES[args.tag]
    assert hashfile(args.runtime.parent / "darwin-runtime.tar.gz") == archive
    assert platform.system() == "Darwin" and platform.machine() == "arm64"
    assert hashfile(HEAP) == FIXTURE
    args.out.mkdir()
    data = dict(status="RUNNING", host=platform.uname()._asdict(), fixture=FIXTURE, rows=[])
    save(args, data)
    group(args, data, "aa", [("left", candidate), ("right", candidate)])
    group(args, data, "compare", [(label, label) for label in args.images])
    assert len(data["rows"]) == 96
    data["status"] = "PASS"
    save(args, data)


if __name__ == "__main__":
    main()
