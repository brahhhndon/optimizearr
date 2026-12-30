#!/usr/bin/env python3
"""Split the test modules into N shards for CI, balanced by tests/shard_times.json (dev-only, standard library).

The module list comes from the files: every tests/test*.py, the same files `python3 -m unittest discover -s tests`
finds (discover doesn't enter tests/live or the other folders: none is a package). The timing file only weighs them;
a module it doesn't know gets the median time, and one it knows that is gone is ignored. So a new test file always
runs, in exactly one shard.

    python3 tools/test_shards.py --of 4 --shard 2     # shard 2's modules, one per line
    python3 tools/test_shards.py --of 4 --check       # every module in exactly one shard (CI's final test job)
    python3 tools/test_shards.py --of 4 --estimate    # each shard's estimated seconds

A shard runs as `PYTHONPATH=tests python3 -m unittest -v <its modules>`: the module names discover uses, from the
repository root, as discover runs them.

    python3 tools/test_shards.py --times-from run.log # new timings, from the log of a GitHub run

Refresh the timings after a big change in the suite, from a run that passed on GitHub, where the shards run: save its log
(`gh run view <id> --log > run.log`) and give it to --times-from. Each test job ends with the seconds of its modules, and a
module both legs ran gets the longer time. A module timed on its own counts what a shard builds only once, the big demo
for one."""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
TIMES = os.path.join(TESTS, "shard_times.json")
TIMES_LINE = "seconds per module: "             # tools/run_tests.py's line in a job's log


class ShardError(Exception):
    pass


def modules(tests_dir=TESTS):
    """every test module discover runs, by its file: test*.py at the top of tests/. A package under tests/ (a folder
    with an __init__.py) would be discovered too, so it stops the split instead of being skipped"""
    names = []
    for entry in sorted(os.listdir(tests_dir)):
        path = os.path.join(tests_dir, entry)
        if os.path.isdir(path):
            if os.path.isfile(os.path.join(path, "__init__.py")):
                raise ShardError("tests/%s is a package: discover would run its tests, and the shards don't" % entry)
            continue
        if entry.startswith("test") and entry.endswith(".py") and entry[:-3].isidentifier():
            names.append(entry[:-3])
    if not names:
        raise ShardError("no test modules in %s" % tests_dir)
    return names


def load_times(path=TIMES):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ShardError("%s: expected an object of module -> seconds" % path)
    out = {}
    for name, secs in data.items():
        if not isinstance(secs, (int, float)) or isinstance(secs, bool) or secs < 0:
            raise ShardError("%s: %s has no time in seconds" % (path, name))
        out[name] = float(secs)
    return out


def times_from(log, names):
    """{module: seconds} from the text of a GitHub run's log, the longest of a module's times; a module that is gone is left out"""
    out = {}
    for line in log.splitlines():
        _, found, said = line.partition(TIMES_LINE)
        if not found:
            continue
        try:
            got = json.loads(said)
        except ValueError:
            raise ShardError("a line with the seconds of the modules can't be read")
        for name, secs in got.items():
            if name in names:
                out[name] = max(out.get(name, 0), secs)
    if not out:
        raise ShardError("no seconds of any module in this log")
    return out


def median(values):
    vals = sorted(values)
    if not vals:
        return 1.0
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def write_times(times, path=None):
    with open(path or TIMES, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(times, indent=1, sort_keys=True) + "\n")


def weights(names, times):
    """each module's seconds; a module the timing file doesn't know (a new one) gets the median"""
    known = [times[n] for n in names if n in times]
    fill = median(known)
    return {n: times.get(n, fill) for n in names}


def assign(names, times, count):
    """longest first, each to the shard with the least so far (ties: the lower shard). The same files and timings
    always give the same split, so every shard job, and the check, compute the same one"""
    if count < 1:
        raise ShardError("the shard count must be at least 1")
    w = weights(names, times)
    shards = [[] for _ in range(count)]
    totals = [0.0] * count
    for name in sorted(names, key=lambda n: (-w[n], n)):
        i = min(range(count), key=lambda k: (totals[k], k))
        shards[i].append(name)
        totals[i] += w[name]
    return [sorted(s) for s in shards], totals


def check(names, shards):
    """every module in exactly one shard, and no shard empty; returns the problems (none: an empty list)"""
    problems = []
    seen = {}
    for i, shard in enumerate(shards, 1):
        if not shard:
            problems.append("shard %d has no modules" % i)
        for name in shard:
            if name in seen:
                problems.append("%s is in shard %d and shard %d" % (name, seen[name], i))
            seen.setdefault(name, i)
    for name in names:
        if name not in seen:
            problems.append("%s is in no shard" % name)
    for name in seen:
        if name not in names:
            problems.append("%s is in a shard but has no file" % name)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--of", type=int, help="the number of shards")
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--shard", type=int, help="print this shard's modules (1 to --of)")
    what.add_argument("--check", action="store_true", help="fail unless every module is in exactly one shard")
    what.add_argument("--estimate", action="store_true", help="print each shard's estimated seconds")
    what.add_argument("--times-from", metavar="LOG", help="write tests/shard_times.json from the log of a GitHub run")
    args = ap.parse_args(argv)
    if args.times_from:
        try:
            with open(args.times_from, encoding="utf-8", errors="replace") as fh:
                names = modules()
                got = times_from(fh.read(), names)
        except (OSError, ShardError) as e:
            print("test_shards: %s" % e, file=sys.stderr)
            return 2
        # a module the run didn't have keeps the time it has
        write_times(dict({k: v for k, v in load_times().items() if k in names}, **got))
        print("%d modules timed" % len(got))
        return 0
    if args.of is None:
        ap.error("--of is needed")
    try:
        names = modules()
        times = load_times()
        shards, totals = assign(names, times, args.of)
    except ShardError as e:
        print("test_shards: %s" % e, file=sys.stderr)
        return 2
    if args.shard is not None:
        if not 1 <= args.shard <= args.of:
            print("test_shards: --shard must be 1 to %d" % args.of, file=sys.stderr)
            return 2
        print("\n".join(shards[args.shard - 1]))
        return 0
    new = [n for n in names if n not in times]
    if args.estimate or args.check:
        for i, (shard, total) in enumerate(zip(shards, totals), 1):
            print("shard %d: %3d modules, about %4.0f s" % (i, len(shard), total))
        if new:
            print("not in tests/shard_times.json (weighed at the median): %s" % ", ".join(new))
    if args.check:
        problems = check(names, shards)
        for p in problems:
            print("test_shards: %s" % p, file=sys.stderr)
        if problems:
            return 1
        print("every one of the %d test modules is in exactly one of %d shards" % (len(names), args.of))
    return 0


if __name__ == "__main__":
    sys.exit(main())
