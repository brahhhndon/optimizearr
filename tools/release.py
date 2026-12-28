#!/usr/bin/env python3
"""The steps a release needs done to its files. Standard library, no network; it never imports arrtool (a copy whose
number is wrong refuses to start, and setting it is this script's job).

  python3 tools/release.py --rules changed|same
                                     say, once a release, whether a check's rules changed (what it finds or how it words
                                     a row): "changed" makes every report from before the update run again after it.
                                     Goes with the steps below; they stop until it is answered
  python3 tools/release.py --apply needed|none
                                     say, with the first run of a release, whether the owner must read the plan and press
                                     Apply after the update; writes that line under the opening paragraph
  python3 tools/release.py           do them: set PARTS_SHA256 in arrtool.py to the sha of arrtool_parts/, and move the
                                     notes in changes/ into CHANGELOG.md, under a new heading for VERSION
  python3 tools/release.py --again   the same when CHANGELOG.md has VERSION's section already (a late fix before the
                                     release is out): the notes join that section
  python3 tools/release.py --parts   only PARTS_SHA256 (CI, right before it builds an image; or a copy without .git)
  python3 tools/release.py --check   change nothing; exit 1 and say what is missing when a step wasn't done
  python3 tools/release.py --check --if-new-since REV
                                     the same, but only when VERSION differs from REV's (CI, on every run). A REV git
                                     can't read counts as a new version: the check then runs

An installed copy (the image, a downloaded release) has no .git, and arrtool.py refuses to start there unless
PARTS_SHA256 names its parts. In a git checkout nobody sets it between releases (arrtool.py, _load_parts).

A note is changes/<topic>.md, written with the change it tells about (changes/README.md has the format)."""
import argparse
import ast
import datetime
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_RX = re.compile(r'^VERSION = "(\d+\.\d+\.\d+)"$', re.M)
PARTS_RX = re.compile(r'^PARTS_SHA256 = "([^"\n]*)"$', re.M)
# results from before RESULTS_CHANGED_IN are "from before the update"; RESULTS_ASKED_IN: the last release that was asked
RULES_FILE = os.path.join("service_parts", "07_help_tasks.py")
CHANGED_RX = re.compile(r'^RESULTS_CHANGED_IN = "(\d+\.\d+\.\d+)"$', re.M)
ASKED_RX = re.compile(r'^RESULTS_ASKED_IN = "(\d+\.\d+\.\d+)"$', re.M)
RULES_ASK = ("did a check's rules change in {} (what a check finds, or how it words a row)? Say so: run again with --rules "
             "changed or --rules same")
# what a new version's section says of plan and Apply, one of these lines under its opening paragraph
APPLY_LINES = {"needed": "After the update: read the plan, then press Apply. Until you do, the upgrade search waits, and "
                         "Radarr and Sonarr score as before.",
               "none": "After the update: nothing to apply. No score, format or profile changed."}
APPLY_ASK = ("must the owner press Apply after updating to {} (does a score, a format or a profile change)? Say so: run "
             "again with --apply needed or --apply none")
INTRO = "_intro.md"                        # the release's opening paragraph
LAST = "For contributors"                  # the group that closes a section
MAX_NOTE, MAX_INTRO = 300, 600             # characters in one entry and in the intro: an owner reads all of them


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


def one(rx, text, what, where="arrtool.py"):
    """the one match of rx in text -> its match object"""
    found = list(rx.finditer(text))
    if len(found) != 1:
        raise Stop(f"{where} should have one {what} line, and has {len(found)}")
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


def rules_answered(root):
    """whether this version's release said if its checks' rules changed"""
    asked = one(ASKED_RX, read(os.path.join(root, RULES_FILE)), 'RESULTS_ASKED_IN = "X.Y.Z"', RULES_FILE).group(1)
    return asked == version(read(os.path.join(root, "arrtool.py")))


def answer_rules(root, changed):
    """write the answer: RESULTS_ASKED_IN is this version, and RESULTS_CHANGED_IN too when the rules changed"""
    path, ver = os.path.join(root, RULES_FILE), version(read(os.path.join(root, "arrtool.py")))
    text = read(path)
    for rx, name in ((ASKED_RX, "RESULTS_ASKED_IN"),) + (((CHANGED_RX, "RESULTS_CHANGED_IN"),) if changed else ()):
        m = one(rx, text, f'{name} = "X.Y.Z"', RULES_FILE)
        text = text[:m.start(1)] + ver + text[m.end(1):]
    write(path, text)


def blocks(text, where, limit=None):
    """a note's (or a section's) entries -> [(group, [entry])], the group "" for entries under no **Group** line.
    Anything but a group line, a "- " entry and its indented lines is refused, and so is an entry over the limit"""
    out, group, entry = [], None, None
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\*\*([^*]+)\*\*\Z", line)
        if m:
            group, entry = (m.group(1), []), None
            out.append(group)
        elif line.startswith("- ") and line[2:].strip():
            if group is None:
                group = ("", [])
                out.append(group)
            group[1].append(line)
            entry = True
        elif line.startswith("  ") and line.strip() and entry:
            group[1][-1] += "\n" + line
        elif line.strip():
            raise Stop(f"{where}, line {n}: only **Group** lines, entries that start with \"- \" and their lines "
                       "indented by two spaces")
        else:
            entry = None
    for name, entries in out:
        if not entries:
            raise Stop(f"{where}: nothing under **{name}**")
        for x in entries:
            size = len(re.sub(r"\s+", " ", x[2:]))
            if limit and size > limit:
                raise Stop(f"{where}: an entry of {size} characters (at most {limit}): {x[2:60]}...")
    return out


def notes(root):
    """changes/*.md but its README -> (the intro or "", [(group, [entry])] in file name order, [their paths])"""
    folder = os.path.join(root, "changes")
    names = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else ())
                   if f.endswith(".md") and f != "README.md")
    intro, out = "", []
    for f in names:
        text = read(os.path.join(folder, f)).replace("\r\n", "\n")
        if not text.strip():
            raise Stop(f"changes/{f} is empty")
        if f != INTRO:
            out += blocks(text, "changes/" + f, MAX_NOTE)
            continue
        intro = text.strip()
        if len(intro) > MAX_INTRO or re.search(r"(?m)^(#|- |\*\*)|\n\n", intro):
            raise Stop(f"changes/{f}: one plain paragraph of at most {MAX_INTRO} characters")
    return intro, out, [os.path.join(folder, f) for f in names]


def merged(groups):
    """one group a name: no name first, then as they came, LAST at the end"""
    out = {"": []}
    for name, entries in groups:
        out.setdefault(name, []).extend(entries)
    out[LAST] = out.pop(LAST, [])
    return [(k, v) for k, v in out.items() if v]


def tiers_changed(root):
    """whether data/tiers.json differs from the last version's tag; Stop when git can't say"""
    def git(*a):
        return subprocess.run(["git", "-C", root, *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    name = tag.stdout.decode("utf-8", "replace").strip()
    rc = git("diff", "--quiet", name, "--", "data/tiers.json").returncode if tag.returncode == 0 and name else -1
    if rc not in (0, 1):
        raise Stop("git can't compare data/tiers.json with the last version's tag, so --apply none can't be checked: run "
                   "git fetch --tags first")
    return rc == 1


def section(head, intro, groups, line=""):
    """one version's part of CHANGELOG.md, with the blank line that ends it"""
    out = [head] + [x for x in (intro, line) if x]
    for name, entries in groups:
        out += ([f"**{name}**"] if name else []) + ["\n".join(entries)]
    return "\n\n".join(out) + "\n\n"


def join_notes(root, again=False, today=None, apply=None):
    """-> (CHANGELOG.md's new text or None when there is nothing to join, [the notes' paths])"""
    ver = version(read(os.path.join(root, "arrtool.py")))
    log = read(os.path.join(root, "CHANGELOG.md"))
    intro, groups, paths = notes(root)
    old = re.search(rf"(?ms)^## Version {re.escape(ver)}\b(?!\.).*?(?=^## |\Z)", log)
    if not paths:
        if not old:
            raise Stop(f"CHANGELOG.md has no section for {ver}, and changes/ holds no note to make one from")
        return None, []
    if old and not again:
        raise Stop(f"CHANGELOG.md has a section for {ver} already. A new release: bump VERSION first. A late fix for "
                   "this one, before it is out: run again with --again")
    if not old:
        if apply is None:
            raise Stop(APPLY_ASK.format(ver))
        if apply == "none" and tiers_changed(root):
            raise Stop("data/tiers.json changed since the last version, so its scores or groups did: --apply needed")
        first = re.search(r"(?m)^## Version ", log)
        at = first.start() if first else len(log)
        head = f"## Version {ver} ({(today or datetime.date.today()).isoformat()})"
        return log[:at] + section(head, intro, merged(groups), APPLY_LINES[apply]) + log[at:], paths
    head, _, body = old.group(0).partition("\n")
    m = re.match(r"\s*((?!- |\*\*)[^\n]+(?:\n[^\n]+)*)", body)
    was = m.group(1) if m else ""
    body = body[m.end():] if m else body
    line = next((x for x in APPLY_LINES.values() if was == x or body.strip().startswith(x)), "")
    if was == line:                      # no opening paragraph: the first one is the line
        was = ""
    elif line:
        body = body.strip()[len(line):]
    if apply and APPLY_LINES[apply] != line:
        raise Stop(f"CHANGELOG.md's section for {ver} says something else of plan and Apply: change that line by hand")
    have = blocks(body, f"CHANGELOG.md's section for {ver}")
    if section(head, was, have, line).rstrip() != old.group(0).rstrip():
        raise Stop(f"CHANGELOG.md's section for {ver} was changed by hand: add the notes to it by hand too")
    return log[:old.start()] + section(head, intro or was, merged(have + groups), line) + log[old.end():], paths


def missing(root):
    """the release steps root's files lack -> [sentence]"""
    out = []
    text = read(os.path.join(root, "arrtool.py"))
    if one(PARTS_RX, text, 'PARTS_SHA256 = "..."').group(1) != parts_sha(root):
        out.append("PARTS_SHA256 in arrtool.py isn't the sha of arrtool_parts/: a copy without .git (a downloaded "
                   "release) would refuse to start")
    ver = version(text)
    if not re.search(rf"(?m)^## Version {re.escape(ver)} \(\d{{4}}-\d\d-\d\d\)$",
                     read(os.path.join(root, "CHANGELOG.md"))):
        out.append(f"CHANGELOG.md has no section for {ver}")
    if not rules_answered(root):
        out.append(RULES_ASK.format(ver))
    left = [os.path.basename(x) for x in notes(root)[2]]
    if left:
        out.append("notes in changes/ aren't in CHANGELOG.md yet: " + ", ".join(left))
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
    g.add_argument("--again", action="store_true", help="add the notes to VERSION's section, which exists already")
    ap.add_argument("--if-new-since", metavar="REV", help="with --check: only when VERSION differs from REV's")
    ap.add_argument("--rules", choices=("changed", "same"), help="whether a check's rules changed in this version")
    ap.add_argument("--apply", choices=tuple(APPLY_LINES), help="whether the owner must press Apply after the update")
    a = ap.parse_args(argv)
    if a.rules and (a.parts or a.check):
        ap.error("--rules goes with the release's steps, not with --parts or --check")
    if a.apply and (a.parts or a.check):
        ap.error("--apply goes with the release's steps, not with --parts or --check")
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
        if not a.parts and not a.rules and not rules_answered(root):
            raise Stop(RULES_ASK.format(version(read(os.path.join(root, "arrtool.py")))))
        text, paths = (None, []) if a.parts else join_notes(root, a.again, apply=a.apply)     # stops before anything is changed
        if a.rules:
            answer_rules(root, a.rules == "changed")
            print(f"the checks' rules: {a.rules}")
        print("PARTS_SHA256 " + ("set" if set_parts(root) else "was right already"))
        if text is not None:
            write(os.path.join(root, "CHANGELOG.md"), text)
            for x in paths:
                os.remove(x)
            print(f"{len(paths)} note(s) moved into CHANGELOG.md")
        return 0
    except (Stop, OSError, SyntaxError, ValueError) as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
