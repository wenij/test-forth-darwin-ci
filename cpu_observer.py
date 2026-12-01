from ctypes import CDLL, c_int, c_uint64
from pathlib import Path
import os
import time

meter = CDLL(str(Path(__file__).resolve().with_name("cpu.dylib"))).cpu_ns
meter.argtypes = [c_int]
meter.restype = c_uint64

def calibrate():
    pid = os.getpid()
    before = meter(pid)
    start = time.process_time_ns()
    while time.process_time_ns()-start < 100_000_000:
        pass
    delta = time.process_time_ns()-start
    elapsed = meter(pid)-before
    assert 0.95*delta <= elapsed <= 1.05*delta, (delta,elapsed)
    return dict(process_time_ns=delta,observer_ns=elapsed)
