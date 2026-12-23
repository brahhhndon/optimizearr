#!/usr/bin/env python3
"""The steps a release needs done to its files. Standard library, no network; it never imports arrtool (a copy whose
number is wrong refuses to start, and setting it is this script's job).

  python3 tools/release.py           do them: set PARTS_SHA256 in arrtool.py to the sha of arrtool_parts/
  python3 tools/release.py --parts   only PARTS_SHA256 (CI, right before it builds an image; or a copy without .git)
  python3 tools/release.py --check   change nothing; exit 1 and say what is missing when a step wasn't done
  python3 tools/release.py --check --if-new-since REV
                                     the same, but only when VERSION differs from REV's (CI, on every run). A REV git
                                     can't read counts as a new version: the check then runs

An installed copy (the image, a downloaded release) has no .git, and arrtool.py refuses to start there unless
PARTS_SHA256 names its parts. In a git checkout nobody sets it between releases (arrtool.py, _load_parts)."""
import argparse
import ast
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_RX = re.compile(r'^VERSION = "(\d+\.\d+\.\d+)"$', re.M)
PARTS_RX = re.compile(r'^PARTS_SHA256 = "([^"\n]*)"$', re.M)


class Stop(Exception):
    """what is wrong, in one sentence"""


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, text):
    """the whole file or none of it: written beside it, then renamed over it"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.chmod(tmp, os.stat(path).st_mode & 0o777)
    os.replace(tmp, path)


def one(rx, text, what):
    """the one match of rx in text -> its match object"""
    found = list(rx.finditer(text))
    if len(found) != 1:
        raise Stop(f"arrtool.py should have one {what} line, and has {len(found)}")
    return found[0]


def version(text):
    return one(VERSION_RX, text, 'VERSION = "X.Y.Z"').group(1)


def parts_sha(root):
    """the sha of root's parts, worked out as arrtool.parts_sha256 does (PARTS order, CRLF read as LF)"""
    for node in ast.parse(read(os.path.join(root, "arrtool.py"))).body:
        if isinstance(node, ast.Assign) and [getattr(t, "id", "") for t in node.targets] == ["PARTS"]:
            names = ast.literal_eval(node.value)
            break
    else:
        raise Stop("arrtool.py has no PARTS list")
    h = hashlib.sha256()
    for name in names:
        with open(os.path.join(root, "arrtool_parts", name + ".py"), "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def set_parts(root):
    """PARTS_SHA256 = the parts' sha, in root's arrtool.py -> True when the line changed"""
    path = os.path.join(root, "arrtool.py")
    text, sha = read(path), parts_sha(root)
    m = one(PARTS_RX, text, 'PARTS_SHA256 = "..."')
    if m.group(1) == sha:
        return False
    write(path, text[:m.start(1)] + sha + text[m.end(1):])
    return True


def missing(root):
    """the release steps root's files lack -> [sentence]"""
    out = []
    text = read(os.path.join(root, "arrtool.py"))
    version(text)
    if one(PARTS_RX, text, 'PARTS_SHA256 = "..."').group(1) != parts_sha(root):
        out.append("PARTS_SHA256 in arrtool.py isn't the sha of arrtool_parts/: a copy without .git (a downloaded "
                   "release) would refuse to start")
    return out


def same_version_as(root, rev):
    """whether arrtool.py's VERSION at rev is the one here. Anything git can't answer is "no" """
    try:
        r = subprocess.run(["git", "-C", root, "show", f"{rev}:arrtool.py"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=60)
        old = VERSION_RX.findall(r.stdout.decode("utf-8", "replace")) if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        old = []
    return old == [version(read(os.path.join(root, "arrtool.py")))]


def main(argv=None, root=ROOT):
    ap = argparse.ArgumentParser(description="the steps a release needs done to its files")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--parts", action="store_true", help="only set PARTS_SHA256")
    g.add_argument("--check", action="store_true", help="change nothing; exit 1 when a step is missing")
    ap.add_argument("--if-new-since", metavar="REV", help="with --check: only when VERSION differs from REV's")
    a = ap.parse_args(argv)
    if a.if_new_since is not None and not a.check:
        ap.error("--if-new-since goes with --check")
    try:
        if a.check:
            if a.if_new_since is not None and same_version_as(root, a.if_new_since):
                print(f"no new version since {a.if_new_since}: nothing to check")
                return 0
            bad = missing(root)
            for x in bad:
                print("not ready to release: " + x, file=sys.stderr)
            if bad:
                print("run: python3 tools/release.py, then commit what it changed", file=sys.stderr)
                return 1
            print("ready to release")
            return 0
        print("PARTS_SHA256 " + ("set" if set_parts(root) else "was right already"))
        return 0
    except (Stop, OSError, SyntaxError, ValueError) as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
