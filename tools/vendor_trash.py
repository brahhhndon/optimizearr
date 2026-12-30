#!/usr/bin/env python3
"""Refresh data/trash-formats.json, the vendored copy of TRaSH Guides' non-tier custom formats, from a local checkout.

    git clone https://github.com/TRaSH-Guides/Guides.git ../Guides     # once; then `git pull` and read the diff
    python3 tools/vendor_trash.py ../Guides                              # writes data/trash-formats.json
    python3 tools/vendor_trash.py ../Guides --check                      # exit 1 when the copy differs

Nothing here, and nothing in arrtool.py or service.py, fetches these lists at run time: they change only by a
reviewed commit of the regenerated file (AGENTS.md, "Data leaving the machine"). The checkout must be clean (no edits
under docs/json) so the commit written into the file names exactly what was copied.

What is copied (docs/json/<app>/, Radarr and Sonarr):
  - cf-groups whose name starts with one of GROUP_PREFIXES (HDR formats, audio, streaming services, language), and
    every custom format those groups name (cf/*.json), unchanged except for the keys in DROP_KEYS;
  - conflicts.json (all of it: a set naming a format not copied still guards a hand-written one of that name);
  - quality-size/*.json (the size presets).
Release-group tiers are not copied here: data/tiers.json holds this tool's own ladder.
TRaSH Guides is MIT licensed (LICENSES/TRaSH-Guides-MIT.txt, NOTICE).
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "trash-formats.json")
APPS = ("radarr", "sonarr")
GROUP_PREFIXES = (("[HDR Formats]", "HDR"), ("[Audio]", "Audio"), ("[Streaming Services]", "Streaming"),
                  ("[Optional] Language Profiles", "Language"))
DROP_KEYS = {"$schema", "trash_regex", "trash_scores"}
ID_RX = re.compile(r"^[0-9a-f]{32}\Z")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _git(path, *args):
    return subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True, timeout=60,
                          check=True).stdout.strip()


def build(src, commit, date):
    """-> the vendored document from a Guides checkout at `src` (pure apart from reading files)"""
    out = {"_what": "TRaSH Guides' non-tier custom formats (HDR, audio, streaming services, language), their cf-groups, "
                    "conflicts.json and quality-size presets, copied by tools/vendor_trash.py. Shown on the Templates "
                    "page and staged into a library's custom_formats or quality_sizes; never fetched at run time. "
                    "Regenerate with the tool, don't edit by hand.",
           "source": {"repo": "https://github.com/TRaSH-Guides/Guides", "path": "docs/json", "commit": commit,
                      "date": date, "license": "MIT (LICENSES/TRaSH-Guides-MIT.txt)"}}
    for app in APPS:
        base = os.path.join(src, "docs", "json", app)
        cfs = {}
        for fn in sorted(os.listdir(os.path.join(base, "cf"))):
            if fn.endswith(".json"):
                d = _load(os.path.join(base, "cf", fn))
                if ID_RX.match(str(d.get("trash_id") or "")):
                    cfs[d["trash_id"]] = d
        groups, picked = [], {}
        for fn in sorted(os.listdir(os.path.join(base, "cf-groups"))):
            if not fn.endswith(".json"):
                continue
            g = _load(os.path.join(base, "cf-groups", fn))
            cat = next((c for p, c in GROUP_PREFIXES if str(g.get("name") or "").startswith(p)), None)
            if not cat:
                continue
            members = []
            for m in g.get("custom_formats") or []:
                tid = str(m.get("trash_id") or "")
                if tid not in cfs:
                    sys.exit(f"{app}/cf-groups/{fn}: names {tid} ({m.get('name')}), which cf/ doesn't have")
                members.append({"id": tid, "required": m.get("required") is True,
                                "default": m.get("default") in (True, "true")})
                picked.setdefault(tid, cat)
            groups.append({"id": g["trash_id"], "file": fn[:-5], "name": g["name"], "category": cat,
                           "about": str(g.get("trash_description") or ""),
                           "default": g.get("default") in (True, "true"), "formats": members})
        formats = {}
        for tid, cat in sorted(picked.items()):
            d = cfs[tid]
            score = (d.get("trash_scores") or {}).get("default")
            formats[tid] = dict({k: v for k, v in d.items() if k not in DROP_KEYS and k != "trash_id"},
                                category=cat, score=score if isinstance(score, int) else None)
        conflicts = []
        for s in _load(os.path.join(base, "conflicts.json")).get("custom_formats") or []:
            conflicts.append([{"id": k, "name": str((v or {}).get("name") or "")} for k, v in sorted(s.items())])
        sizes = []
        for fn in sorted(os.listdir(os.path.join(base, "quality-size"))):
            if fn.endswith(".json"):
                d = _load(os.path.join(base, "quality-size", fn))
                sizes.append({"id": d.get("trash_id"), "name": fn[:-5], "type": d.get("type"),
                              "qualities": [{k: q.get(k) for k in ("quality", "min", "preferred", "max")}
                                            for q in d.get("qualities") or []]})
        out[app] = {"formats": formats, "groups": groups, "conflicts": conflicts, "sizes": sizes}
    return out


def checkout_commit(src):
    """(commit, date) of a TRaSH Guides checkout; stops when it is none, or has changes under docs/json"""
    if not os.path.isdir(os.path.join(src, "docs", "json", "radarr")):
        sys.exit(f"{src} is not a TRaSH Guides checkout (no docs/json/radarr)")
    try:
        if _git(src, "status", "--porcelain", "--", "docs/json"):
            sys.exit("the checkout has changes under docs/json: vendor a clean, reviewed commit")
        return _git(src, "rev-parse", "HEAD"), _git(src, "log", "-1", "--format=%cs")
    except (OSError, subprocess.SubprocessError) as e:
        sys.exit(f"can't read the checkout's commit with git: {e}")


def dumps(doc):
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("checkout", help="a local clone of TRaSH-Guides/Guides, at the commit you reviewed")
    ap.add_argument("--check", action="store_true", help="compare only: exit 1 when data/trash-formats.json differs")
    a = ap.parse_args(argv)
    src = os.path.abspath(a.checkout)
    commit, date = checkout_commit(src)
    text = dumps(build(src, commit, date))
    if a.check:
        try:
            with open(OUT, encoding="utf-8") as fh:
                same = fh.read() == text
        except OSError:
            same = False
        print("data/trash-formats.json matches" if same else "data/trash-formats.json differs from the checkout")
        return 0 if same else 1
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote data/trash-formats.json from {commit[:12]} ({date})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
