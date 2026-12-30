#!/usr/bin/env python3
"""
arrtool.py - one fail-closed tool for Radarr/Sonarr custom-format tiers, profile policies, file scoring and sweeps.

Mechanics live here; policy lives in data files:
  data/tiers.json         tiers, group lists, regexes, scores, variants   (server-agnostic, shareable)
  config/instances.json   your instances, ladders, per-library switches, decision toggles
  config/overlay.json     your per-title variant lists (Keep / Efficient ...), optional
  config/rank-moves.json  your release-group rank moves, laid on top of data/tiers.json at load, optional

Every command prints which file, version and data it is running. Nothing silently falls back: a missing or invalid
data/config file, an unknown instance or a failed invariant stops the run with a message.

Commands (they only read unless you add --apply)
  doctor                       self-check: files, versions, reachability, invariants
  plan [--only N ...]          compute desired state, diff against live, check invariants, write a plan file
  verify                       live parser tests + live invariants + "plan is empty"; unlocks the sweep
  drift                        compare live with desired + invariants; exit 1 on drift (for a daily job)
  audit                        drift, mis-scored files, queue risks, import-path check -> report file
  queue-review                 queued downloads that are not real upgrades (add --apply to remove them)
  rename-plan                  naming-format diff + the titles whose files score wrongly (rename order)
  groups-report [--days N]     grabbed release groups no tier/alias/LQ list knows; exit 1 if one is new since last run
  explain --title T [--json]   what each library's own parser scores a release name, next to what Optimizearr expects
  what-if --move GROUP=TIER [--library NAME]
                               how files and recent grabs would score if a group moved tier (offline: reads the
                               snapshot the last audit / groups-report saved; changes nothing). --library: a move
                               for that library only
Write commands (all dry-run unless --apply; every write is journaled; protected instances can never be written)
  apply PLANFILE               backup, apply the plan, read back, re-check invariants, require an empty re-plan
  rename-apply --set-format [--all-instances] | --pilot TITLE | --affected [--limit N --understood]
               | --every-title --only N ... [--limit N]
                               (--set-format: "primary"/"rename" instances unless --only / --all-instances;
                               a protected instance with "rename": true accepts ONLY naming + rename writes)
  repair-names [--apply]       fallback: give mis-scored files a scene name the parser scores correctly
  label-files small|high-bitrate|no-group|title-piece [--apply]
                               a legacy group label for old files, one kind a run (Standard titles for the first two):
                               small: LEGACY264 files under lo_gbh GB/h, and x264 the arr scores Large x264 by size but
                               under it -> LEGACY264LO; high-bitrate: x264 at/above hq_gbh GB/h, at any size ->
                               LEGACY264HQ, scored like a Large x264 file; no-group: files with no release group ->
                               LEGACY264 / LEGACY265; title-piece: episodes whose "group" is a piece of their title.
                               (relabel-lo, relabel-hq, label-imports and label-fragments still work)
  repair-imports [--days N] [--apply]  imports that lost their group: set it from the history, rename (the sweep does
                               this itself for new imports every batch)
  repair-quality [--apply] [--undo JOURNAL]  files held as Remux-1080p/2160p that are encodes (Radarr trusted the
                               MKV's embedded title): set the quality (Bluray/WEB-<res>) alone, rename those files
  fix-resolution-label [--file LIB:FILE:QUALITY:WxH ...] [--page] [--apply --understood] [--undo JOURNAL]
                               files labeled 2160p whose video is smaller: the label alone becomes the same source
                               at the measured resolution (the page's Set to 1080p… on To fix → 4K HDR)
  relabel-replace [--reason first-track|no-language|small] [--file LIB:FILE:LABEL:REASON ...] [--page]
                  [--apply --understood] [--undo JOURNAL]
                               legacy-labeled files a new copy would fix (first audio track not a wanted language,
                               no wanted language, a LEGACY265 file far smaller than its band) -> LEGACYREPLACE,
                               scored low, so the upgrade search replaces them
  relabel-groups [--apply]     group_relabel (e.g. "E" -> "Wrath"); refused where it would change any score
  relabel-files --library L --stored S --found F [--page] [--apply --understood] [--max N]
                               the page's Relabel…: files stored as S but named …-F (a known group) get F
  sweep [--apply]              guarded upgrade searches over four lanes (x264, low x265, cutoff unmet, missing)
                               and three fix lanes, off until given searches a day (language, hdr, badfile)
  overlay-pin [--apply]        resolve overlay titles to tvdbIds and write them into overlay.json
  backup | restore DIR [--apply --understood] | undo-labels JOURNAL [--apply]
  plex-snapshot                record every Plex movie's/episode's date added (it only reads; nightly in the container)
  plex-addedat [--days N] [--include-renames] [--apply] | --undo JOURNAL [--apply]
                               upgraded (with --include-renames, also renamed) titles get their original Plex date
                               added back, locked (dry run first)
  leaving-soon [--apply] | --undo JOURNAL [--apply]
                               titles the leaving_soon rules pick go into a Plex collection for a grace period; after
                               it, plan offers to unmonitor them (never deletes; dry run without --apply)

Suggestions only (they only read, nothing is changed)
  watch-audit [--show N]       from Tautulli watch history: big unwatched titles for Efficient (GB reclaimable),
                               rewatched titles for Keep, transcoded 4K titles with no 1080p copy

Standard library only (Python 3.14 or newer). Run: python3 arrtool.py doctor
"""
import sys

# before anything else loads, so an older Python gets one sentence instead of a traceback. This file, service.py,
# arrtool_main.py and statedb.py must stay readable by an older Python (no newer syntax), or it never gets this far
MIN_PYTHON = (3, 14)


def old_python(ver):
    """the sentence for a Python older than MIN_PYTHON, "" for one that is new enough"""
    if tuple(ver[:2]) >= MIN_PYTHON:
        return ""
    return "Optimizearr can't start: it needs Python %d.%d or newer, and this is Python %d.%d.%d" % (
        MIN_PYTHON + tuple(ver[:3]))


if old_python(sys.version_info):
    if __name__ == "__main__":
        print("STOP: " + old_python(sys.version_info), file=sys.stderr)
        sys.exit(3)
    raise ImportError(old_python(sys.version_info))

import argparse, collections, contextlib, copy, csv, datetime, errno, functools, glob, gzip, hashlib, html, io, json, math, os, re, shlex, sqlite3, \
    socket, ssl, stat, subprocess, tarfile, threading, time, unicodedata, zlib
import concurrent.futures
import http.client, urllib.error, urllib.parse, urllib.request
import signal

import statedb  # noqa: E402  the state database (1.1.0): journals, Trends, snapshots, Find; files stay the record

VERSION = "1.2.12"
TOOL_PATH = os.path.abspath(__file__)
TOOL_DIR = os.path.dirname(TOOL_PATH)
SEP = " · "


class Abort(Exception):
    pass


def die(msg):
    raise Abort(msg)


def now():
    return datetime.datetime.now()


# ---------------------------------------------------------------- the rest of arrtool: one file an area (1.1.0)
# arrtool is one module kept in several files: arrtool.py runs each file in arrtool_parts/, in PARTS order, into its
# own namespace, as if the code still stood here. So `arrtool.X`, mock.patch("arrtool.X") and every function's
# globals are what they were (as modules of their own, the parts would look names up in themselves, and a patch of
# arrtool.X would miss their calls). A part's compiled .pyc is used as an imported module's is; the image compiles
# them at build time. gates.py holds the write gates (the arr client, Report only, the journal), the version gate and
# protect mode's refusals. PARTS_SHA256 is the sha of the release's parts, set by tools/release.py when a release is
# made: an installed copy refuses to run parts that don't match it (_load_parts). A git checkout, where parts change
# between releases, works its number out at start instead. Either way PARTS_SHA is the sha of the parts that run, and
# tool_sha256() (tool_info, a plan's fingerprint, the page's "Optimizearr was updated") changes whenever one does.
PARTS = ("model", "formats", "gates", "connect", "owners", "planning", "execution", "commands", "file_fixes", "reports", "sweep",
         "own_score", "page_reads", "queue_clean", "qbit", "torrent_clients", "language_list", "torrent_reports", "plex",
         "leaving_soon", "watches", "safe_commands", "indexer_retest", "early_fakes", "legacy_groups", "side_apps", "storage", "space", "hygiene_media", "keys", "importers",
         "extras", "monitor_review", "config_review", "setup_preview", "cli")
PARTS_DIR = os.path.join(TOOL_DIR, "arrtool_parts")
PART_FILES = tuple(os.path.join(PARTS_DIR, p + ".py") for p in PARTS)
PARTS_SHA256 = "7a82486a9393c49145d27579dedaba87a666c999e4e0ce4f4072618de50ab765"


def parts_sha256():
    """the sha of the parts' text, in PARTS order (what PARTS_SHA256 must be). CRLF is read as LF first: a clone that
    checked the parts out with Windows line ends holds the same code (Python reads both the same), so it must not be
    refused as a mismatched copy (.gitattributes keeps them LF too)"""
    h = hashlib.sha256()
    for path in PART_FILES:
        with open(path, "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


PARTS_MISMATCH = ("Optimizearr can't start: the files in arrtool_parts/ don't match this arrtool.py (a part was changed "
                  "or copied without the rest). Install the whole release again (every file, the same version).\n"
                  "Developers: a git checkout needs no number. For a copy without .git, python3 tools/release.py "
                  "--parts sets PARTS_SHA256 = \"{sha}\" in arrtool.py.")


def git_checkout(root):
    """whether root itself is the top of a git checkout: its .git is a folder with HEAD, objects and refs, or (a
    worktree) a file that names a git folder with a HEAD. A parent folder's .git doesn't count (an install kept inside
    someone's own repository is still an install), and anything unreadable or half there is no"""
    g = os.path.join(root, ".git")
    try:
        if os.path.isdir(g):
            return os.path.isfile(os.path.join(g, "HEAD")) and all(
                os.path.isdir(os.path.join(g, d)) for d in ("objects", "refs"))
        with open(g, encoding="utf-8") as fh:
            line = fh.read(4096).strip()
        if not line.startswith("gitdir: ") or "\n" in line:
            return False
        return os.path.isfile(os.path.join(root, line[len("gitdir: "):], "HEAD"))
    except (OSError, ValueError):
        return False


def cant_start_lines(msg):
    """the lines a program that can't start prints to stderr, the owner's sentence LAST, as "STOP: …": the page's
    job summary is the last "STOP:" line, so the owner reads "Install the whole release again", not the developer's
    hint above it. arrtool_main.py prints the same way (it can't call this: arrtool didn't import)"""
    lines = [x for x in str(msg).splitlines() if x.strip()] or ["Optimizearr can't start"]
    return lines[1:] + ["STOP: " + lines[0]]


def _load_parts():
    """fail closed: outside a git checkout, a part that isn't the one PARTS_SHA256 names never runs. -> the sha of the
    parts that run (PARTS_SHA), which tool_sha256 puts in the plan's fingerprint and the verify stamp. The text is read
    to hash it; the code still comes from a part's .pyc when it is current"""
    import importlib.machinery
    sha = parts_sha256()
    if sha != PARTS_SHA256 and not git_checkout(TOOL_DIR):
        msg = PARTS_MISMATCH.format(sha=sha)
        if __name__ == "__main__":
            for line in cant_start_lines(msg):
                print(line, file=sys.stderr)
            sys.exit(3)
        raise ImportError(msg)
    for path in PART_FILES:
        name = "arrtool_parts." + os.path.basename(path)[:-3]
        exec(importlib.machinery.SourceFileLoader(name, path).get_code(name), globals())
    return sha


PARTS_SHA = _load_parts()


def tool_sha256():
    """the fingerprint of the code that runs: arrtool.py's own sha when PARTS_SHA256 in it names the parts that run
    (every installed copy, and a checkout of a release: the same number on both), else that sha and theirs together"""
    sha = sha256_file(TOOL_PATH)
    return sha if PARTS_SHA == PARTS_SHA256 else hashlib.sha256((sha + PARTS_SHA).encode()).hexdigest()


def run_script():
    """arrtool as a program: `python3 arrtool.py ...`, and arrtool_main.py (the service's launcher, which imports this
    module so its compiled .pyc is used instead of compiling all of it again on every start)"""
    signal.signal(signal.SIGTERM, _on_sigterm)      # the process only: a test calling main() keeps its own handler
    for s in (sys.stdout, sys.stderr):              # 1.1.6 (C5-1): a file name that isn't UTF-8 never stops a report
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="backslashreplace")
    try:
        sys.exit(main())
    except Exception:              # rc 1 means "found something" for several commands; a crash must not look like that
        import traceback
        print(redact(traceback.format_exc()), file=sys.stderr)
        print("\nCRASHED: see the traceback above", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    run_script()
