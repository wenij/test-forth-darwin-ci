"""Run focused shutdown, image loading and library checks on a native A64 server."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import struct
import subprocess
import time


SMOKE = """: review-square DUP * ;
CR 7 review-square . DEPTH . FDEPTH . CR
CR .( REVIEW-SMOKE-DONE) CR
BYE
"""
WORKER = """VARIABLE review-started
VARIABLE review-task
: review-lock 41 1 2 421 SYSCALL THROW DROP ;
: review-work DROP 1 review-started ! review-lock 0 ;
' review-work 1 CALLBACK review-callback
review-lock
review-callback 0 review-task 3 272 SYSCALL THROW DROP
: review-wait 500 0 DO review-started @ IF UNLOOP EXIT THEN 1 MS LOOP -256 THROW ;
review-wait
100 MS
CR .( REVIEW-WORKER-READY) CR
BYE
"""
NUMERIC = """INCLUDE a64/lib/numeric.frt
NUMERIC-ON
NUMERIC: review-add + ;
CR 18 24 review-add . DEPTH . FDEPTH . CR
CR .( REVIEW-NUMERIC-DONE) CR
BYE
"""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "server", "image", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--old-server", type=Path, help="Optional control for the blocked-worker case")
    args = parser.parse_args()
    os_name = platform.system()
    if os_name not in ("Darwin", "Linux") or platform.machine() not in ("aarch64", "arm64"):
        parser.error("run on a native Darwin or Linux ARM64 host")
    source, server, image, out = map(Path.resolve, (args.root, args.server, args.image, args.out))
    old_server = args.old_server.resolve() if args.old_server else None
    out.mkdir()
    runtime = out / "runtime"
    runtime.mkdir()
    (runtime / "config64").mkdir()
    for folder in ("a64", "include"):
        (runtime / folder).symlink_to(source / folder, target_is_directory=True)
    default_image = runtime / "iflinux" / ("darwin-arm64" if os_name == "Darwin" else "linux-arm64") / "iforth.img"
    default_image.parent.mkdir(parents=True)
    default_image.symlink_to(image)
    env = dict(os.environ, IFORTH=str(runtime), IFORTH_A64_CLI="1", LC_ALL="C", TERM="dumb")
    for name in ("IFORTHBIN64", "IFORTH_OPTIONS", "IFORTH_VERBOSE"):
        env.pop(name, None)
    report = {"status": "FAIL", "host": platform.platform(), "server": digest(server),
              "old_server": digest(old_server) if old_server else None, "image": digest(image), "cases": {}}

    def run(name, argv, code="", timeout=10):
        (out / (name + ".frt")).write_text(code)
        start = time.monotonic()
        try:
            process = subprocess.run(argv, input=code.encode(), capture_output=True,
                                     env=env, cwd=runtime, timeout=timeout)
            stdout, stderr, rc = process.stdout, process.stderr, process.returncode
        except subprocess.TimeoutExpired as exc:
            stdout, stderr, rc = exc.stdout or b"", exc.stderr or b"", None
        elapsed = time.monotonic() - start
        (out / (name + ".raw")).write_bytes(stdout)
        (out / (name + ".err")).write_bytes(stderr)
        report["cases"][name] = {"argv": list(map(str, argv)), "status": rc, "seconds": elapsed}
        return stdout.replace(b"\r", b""), stderr, rc, elapsed

    try:
        raw, err, rc, _ = run("default-image", [server], SMOKE)
        assert rc == 0 and re.search(rb"(?m)^49 +0 +0 *$", raw) and b"REVIEW-SMOKE-DONE" in raw, (raw, err)
        raw, err, rc, _ = run("numeric-library", [server, "-i", image], NUMERIC)
        assert rc == 0 and re.search(rb"(?m)^42 +0 +0 *$", raw) and b"REVIEW-NUMERIC-DONE" in raw, (raw, err)

        # A canonical runtime header declaring too little RAM for its fixed globals.
        short = out / "short-runtime.img"
        prefix = bytearray(image.read_bytes()[:0x80000])
        struct.pack_into("<Q", prefix, 16, len(prefix))
        struct.pack_into("<Q", prefix, 80, len(prefix))
        short.write_bytes(prefix)
        raw, err, rc, _ = run("short-runtime", [server, "-i", short])
        assert rc == 1 and b"A64-ERROR: runtime RAM ends below the heap lock" in err, (raw, err)

        raw, err, rc, elapsed = run("blocked-worker-bye", [server, "-i", image], WORKER, timeout=7)
        assert rc == 0 and b"REVIEW-WORKER-READY" in raw and 1.5 < elapsed < 7, (raw, err, elapsed)
        if old_server:
            raw, err, rc, _ = run("baseline-blocked-worker", [old_server, "-i", image], WORKER, timeout=5)
            assert rc is None and b"REVIEW-WORKER-READY" in raw, (raw, err)
        report["status"] = "PASS"
    finally:
        (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report["status"])


if __name__ == "__main__":
    main()
