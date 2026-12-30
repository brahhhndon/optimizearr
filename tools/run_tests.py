#!/usr/bin/env python3
"""Run the test suite in several processes side by side (dev-only, standard library).

    python3 tools/run_tests.py                       # the whole suite in one process
    python3 tools/run_tests.py --jobs 3              # 3 side by side: only when nothing else heavy runs on the machine
    python3 tools/run_tests.py --jobs 3 --job 2 --of 4   # CI: the second of 4 machines, 3 processes on each

Side by side has to be asked for: one process can take 1 GB, and a limit on how many test runs a shared machine starts counts this
whole command as one.

The modules are split by tools/test_shards.py into one lane for each process, so every module runs in exactly one lane. A
lane is `PYTHONPATH=tests python3 -m unittest -v <its modules>` from the repository root, with a log of its own; the logs are
printed one after another at the end (only those of failed lanes without --job). With --job the last line has each module's
seconds, for tests/shard_times.json (tools/test_shards.py --times-from). Exit 1 when a lane failed or ran no test."""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

import test_shards

ROOT = test_shards.ROOT
RAN_RX = re.compile(r"(?m)^Ran (\d+) tests? in ")
TIME_RX = re.compile(r"(?m)^(\d+\.\d+)s\s+\w+ \((test\w*)\..*\n")       # a line of unittest's --durations list
TAIL = 60                                  # lines of a lane that was still running when the run was stopped


def lanes(jobs, job=1, of=1):
    """the lanes this machine runs, by number: job's share of the jobs * of lanes -> [(number, [module])]. Every fourth
    one for 4 machines, so the machines get the same work when the split isn't quite even"""
    if jobs < 1 or not 1 <= job <= of:
        raise test_shards.ShardError("--jobs must be at least 1, and --job 1 to --of")
    names = test_shards.modules()
    split, _ = test_shards.assign(names, test_shards.load_times(), jobs * of)
    problems = test_shards.check(names, split)
    if problems:
        raise test_shards.ShardError("; ".join(problems))
    return [(n, split[n - 1]) for n in range(job, jobs * of + 1, of)]


def machine():
    """the cores and the memory of this machine, in words"""
    try:
        gb = "%.0f GB" % (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3)
    except (ValueError, OSError):
        gb = "unknown"
    return "%s cores, %s memory" % (os.cpu_count(), gb)


def memory_mb(usage):
    """the most memory one process of a lane held, in MB (kilobytes on Linux, bytes on a Mac)"""
    return usage.ru_maxrss // (1024 ** 2 if sys.platform == "darwin" else 1024)


def module_seconds(log):
    """{module: the seconds its tests took}, from unittest's --durations list (setUp and tearDown are in it, setUpClass isn't)"""
    out = {}
    for secs, name in TIME_RX.findall(log):
        out[name] = out.get(name, 0) + float(secs)
    return out


def passed(code, log):
    """whether a lane passed: it ended well and says that it ran tests"""
    ran = RAN_RX.findall(log)
    return code == 0 and bool(ran) and int(ran[-1]) > 0


def run(todo, folder, show_all):
    """run these lanes side by side -> True when all passed"""
    started, live, ok = time.monotonic(), {}, True

    def path(n):
        return os.path.join(folder, "lane-%d.log" % n)

    def text(n):
        with open(path(n), encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def stop(signum, _frame):
        raise KeyboardInterrupt(signum)

    more = ["--durations", "0"] if show_all else []
    old = signal.signal(signal.SIGTERM, stop)
    done = []
    try:
        for n, mods in todo:
            with open(path(n), "wb") as fh:
                p = subprocess.Popen([sys.executable, "-m", "unittest", "-v", *more, *mods], cwd=ROOT, stdout=fh, stderr=fh,
                                     stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONPATH="tests"))
            live[p.pid] = (n, p)
            print("lane %d: %d modules" % (n, len(mods)), flush=True)
        while live:
            pid, status, usage = os.wait4(-1, 0)
            if pid not in live:
                continue
            n, p = live.pop(pid)
            p.returncode = os.waitstatus_to_exitcode(status)       # wait4 took it, for the memory it used
            good = passed(p.returncode, text(n))
            ok = ok and good
            done.append((n, good))
            print("lane %d: %s after %.0f s, at most %d MB in one process" % (
                n, "passed" if good else "FAILED", time.monotonic() - started, memory_mb(usage)), flush=True)
    except KeyboardInterrupt:
        for n, p in live.values():
            p.terminate()
            p.wait()
            print("---- lane %d was still running. Its last lines:" % n)
            print("\n".join(text(n).splitlines()[-TAIL:]), flush=True)
        ok = False
    finally:
        signal.signal(signal.SIGTERM, old)
    for n, good in sorted(done):
        if show_all or not good:
            print("---- lane %d, %s" % (n, "passed" if good else "FAILED"))
            print(TIME_RX.sub("", text(n)), flush=True)
    for n, good in sorted(done):
        if not good:
            print("lane %d failed: %s" % (n, ", ".join(re.findall(r"(?m)^(?:FAIL|ERROR): (.+)$", text(n))) or "see its log"))
    if show_all:
        secs = {}
        for n, _good in done:
            secs.update(module_seconds(text(n)))
        print(test_shards.TIMES_LINE + json.dumps({k: round(v, 1) for k, v in sorted(secs.items())}), flush=True)
    return ok and len(done) == len(todo)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--jobs", type=int, default=1, help="processes side by side on this machine (1; one can take 1 GB)")
    ap.add_argument("--job", type=int, help="with --of: this machine's number")
    ap.add_argument("--of", type=int, help="with --job: the number of machines that share the suite")
    a = ap.parse_args(argv)
    if (a.job is None) != (a.of is None):
        ap.error("--job and --of go together")
    try:
        todo = lanes(a.jobs, a.job or 1, a.of or 1)
    except test_shards.ShardError as e:
        print("run_tests: %s" % e, file=sys.stderr)
        return 2
    print("%s, %d processes, OPTIMIZEARR_STATE_DB=%s" % (machine(), len(todo), os.environ.get("OPTIMIZEARR_STATE_DB", "")),
          flush=True)
    with tempfile.TemporaryDirectory(prefix="optimizearr-tests-") as folder:
        ok = run(todo, folder, a.job is not None)
    print("all passed" if ok else "NOT all passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
