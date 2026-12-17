"""Supervise a single trusted process without relying on worker-reported counters."""
import os
import subprocess
import sys
import tempfile
import time

from ..lab import child_environment


def windows_usage(proc):
    import ctypes as c
    from ctypes import wintypes as w

    class Memory(c.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD),
                    ("peak", c.c_size_t), ("remaining", c.c_size_t * 7)]

    handle = w.HANDLE(int(proc._handle))
    counters = Memory()
    counters.size = c.sizeof(counters)
    kernel = c.WinDLL("kernel32")
    peak = cpu = None
    if kernel.K32GetProcessMemoryInfo(handle, c.byref(counters), counters.size):
        peak = counters.peak or None
    times = [c.c_uint64() for _ in range(4)]
    if kernel.GetProcessTimes(handle, *(c.byref(t) for t in times)):
        cpu = (times[2].value + times[3].value) / 10_000_000
    return cpu, peak


def wait_sample(proc, seconds):
    """Collect POSIX rusage when reaping, before Popen.poll can consume it."""
    if os.name == "nt":
        try:
            proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            pass
        return windows_usage(proc)
    until = time.monotonic() + seconds
    while True:
        pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
        if pid:
            proc.returncode = os.waitstatus_to_exitcode(status)
            scale = 1 if sys.platform == "darwin" else 1024
            return usage.ru_utime + usage.ru_stime, usage.ru_maxrss * scale or None
        remaining = until - time.monotonic()
        if remaining <= 0:
            return None, None
        time.sleep(min(.01, remaining))


def supervise(command, data, timeout, renew, cwd=None):
    start = time.monotonic()
    deadline = start + timeout
    peak = cpu = None
    failure = None
    with tempfile.TemporaryFile() as source, tempfile.TemporaryFile() as output:
        source.write(data)
        source.seek(0)
        with subprocess.Popen(command, stdin=source, stdout=output, stderr=subprocess.DEVNULL,
                              env=child_environment(), cwd=cwd) as proc:
            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        failure = "timeout"
                    elif not renew():
                        failure = "interrupted"
                    if failure or time.monotonic() >= deadline:
                        failure = failure or "timeout"
                        if os.name == "nt":
                            proc.kill()
                        else:
                            # Popen.kill polls before signalling and could reap the child.
                            import signal
                            os.kill(proc.pid, signal.SIGKILL)
                    seconds = 1 if failure else max(0, min(1, deadline - time.monotonic()))
                    measured, rss = wait_sample(proc, seconds)
                    if measured is not None:
                        cpu = measured
                    if rss is not None:
                        peak = max(peak or 0, rss)
                    if proc.returncode is not None:
                        break
            finally:
                if proc.returncode is None:
                    proc.kill()
                    proc.wait()
            elapsed = time.monotonic() - start
            if elapsed >= timeout and not failure:
                failure = "timeout"
            if proc.returncode and not failure:
                failure = "infrastructure"
            output.seek(0)
            usage = dict(cpu_seconds=cpu, peak_rss_bytes=peak, wall_seconds=elapsed,
                         source="Win32" if os.name == "nt" else "wait4",
                         exit_code=proc.returncode)
            return output.read(4*1024*1024+1), failure, usage
