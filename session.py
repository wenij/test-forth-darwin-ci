"""PTY transport derived from the iForth Darwin benchmark harness."""

import errno
import fcntl
import os
import pty
import re
import select
import signal
import struct
import termios
import time

ESCAPE = re.compile(rb'\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[=>])')
ERRORS = re.compile(rb'(?:FORTH|KERNEL)-ERROR=|A64-(?:ERROR|FATAL|TRAP):|Thrown out of|Hardware exception|'
                    rb'caught SIG|Stack unbalanced|(?m:^\s*Error[ \t]+-?\d+)')
NUMBER = re.compile(rb'(?<![A-Za-z0-9])-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?')
MARK = b'BX-DONE'
ECHO_END = b'.( DONE) CR'


class Session:
    def __init__(self, argv, env, cwd, prompt, log):
        self.log, self.prompt = log, prompt
        self.t0 = time.perf_counter_ns()
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.chdir(cwd)
                os.execvpe(str(argv[0]), [str(a) for a in argv], env)
            finally:
                os._exit(127)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        self.pid, self.fd, self.raw, self.answered, self.eof, self.status = pid, fd, bytearray(), 0, False, None

    def pump(self, wait):
        if self.eof:
            time.sleep(wait)
            return
        ready, _, _ = select.select([self.fd], [], [], wait)
        if not ready:
            return
        try:
            chunk = os.read(self.fd, 65536)
        except OSError as exc:
            if exc.errno != errno.EIO:
                raise
            chunk = b''
        if not chunk:
            self.eof = True
            return
        self.raw.extend(chunk)
        queries = self.raw.count(b'\x1b[6n')
        for _ in range(queries - self.answered):
            os.write(self.fd, b'\x1b[24;80R')
        self.answered = queries

    def wait_for(self, pattern, start, timeout):
        end = time.monotonic() + timeout
        while True:
            i = self.raw.find(pattern, start)
            if i >= 0:
                return i
            if self.eof:
                raise RuntimeError('EOF before ' + repr(pattern) + ': ' + repr(ESCAPE.sub(b'', bytes(self.raw[-3000:]))[-1200:]))
            if time.monotonic() > end:
                raise RuntimeError('timeout before ' + repr(pattern) + ': ' + repr(ESCAPE.sub(b'', bytes(self.raw[-3000:]))[-1200:]))
            self.pump(0.02)

    def startup(self, timeout=60):
        i = self.wait_for(self.prompt, 0, timeout)
        return (time.perf_counter_ns() - self.t0) / 1e9, i

    def call(self, line, timeout):
        """Send LINE plus a marker; return (seconds, output after the echoed line, escapes removed)."""
        start = len(self.raw)
        t = time.perf_counter_ns()
        os.write(self.fd, (line + ' CR .( BX-) .( DONE) CR\n').encode())
        i = self.wait_for(MARK, start, timeout)
        elapsed = (time.perf_counter_ns() - t) / 1e9
        segment = ESCAPE.sub(b'', bytes(self.raw[start:i]))
        k = segment.rfind(ECHO_END)
        body = segment[k + len(ECHO_END):] if k >= 0 else segment
        if ERRORS.search(body):
            raise RuntimeError('error after ' + repr(line) + ': ' + repr(body[-1200:]))
        return elapsed, body

    def bye(self, timeout=60):
        t = time.perf_counter_ns()
        os.write(self.fd, b'BYE\n')
        end = time.monotonic() + timeout
        while not self.eof and time.monotonic() < end:
            self.pump(0.02)
        while time.monotonic() < end:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.status = os.waitstatus_to_exitcode(status)
                break
            time.sleep(0.01)
        else:
            self.kill()
            raise RuntimeError('no exit after BYE')
        return (time.perf_counter_ns() - t) / 1e9

    def kill(self):
        if self.status is None:
            try:
                os.kill(self.pid, signal.SIGKILL)
                _, status = os.waitpid(self.pid, 0)
                self.status = os.waitstatus_to_exitcode(status)
            except ProcessLookupError:
                pass

    def close(self):
        self.kill()
        try:
            os.close(self.fd)
        except OSError:
            pass
        self.log.write_bytes(bytes(self.raw))
