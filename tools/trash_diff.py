#!/usr/bin/env python3
"""What changed in TRaSH Guides since the commit this repository copied from: read before each round of score changes.

    git clone https://github.com/TRaSH-Guides/Guides.git ../Guides   # once; then `git pull`
    python3 tools/trash_diff.py ../Guides                              # shows the difference, writes nothing
    python3 tools/trash_diff.py ../Guides --check                      # exit 1 when something is neither taken in nor kept

It never fetches and never writes data/tiers.json: that file is laid out by hand, so it prints the lines to look at.
  Scores  the 4K and anime packs (data/tiers.json "packs"), app by app: a condition, trash_id or TRaSH score that differs.
  Lists   data/trash-formats.json (Templates) and data/trash-ids.json (Import), as their own tools would write them.
  Groups  release groups in TRaSH's tier and LQ files that none of our 1080p lists has: for a person to judge.
  Kept    tests/trash-kept.json: pack formats that differ on purpose, each with the reason. "theirs" is TRaSH's side as it
          was judged, so a later change of TRaSH's shows again. An entry that no longer differs is an error.
TRaSH Guides is MIT licensed (LICENSES/TRaSH-Guides-MIT.txt, NOTICE)."""
import argparse
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import arrtool as T  # noqa: E402
import vendor_trash as V  # noqa: E402
import vendor_trash_ids as I  # noqa: E402

KEPT = os.path.join(ROOT, "tests", "trash-kept.json")
GROUP_FILES = re.compile(r"(?:^|-)(?:tier-\d\d|scene|lq|bad-dual-groups|no-rlsgroup)\.json\Z")
NAME_RX = re.compile(r"\^\(([\w.&+-]+)\)\$\Z")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def condition(s):
    """one condition of a format as text, the same for TRaSH's file ({"value": …}) and the arr's body ([{"name", "value"}])"""
    f = s.get("fields") or {}
    f = f if isinstance(f, dict) else {x["name"]: x.get("value") for x in f}
    if s["implementation"] == "LanguageSpecification":
        f = dict(f, exceptLanguage=bool(f.get("exceptLanguage")))
    marks = ("not " if s.get("negate") else "") + ("required " if s.get("required") else "")
    return f"{marks}{s['implementation'].replace('Specification', '')} {json.dumps(f, sort_keys=True, ensure_ascii=False)}"


def side(d):
    """what is compared of one TRaSH file"""
    return {"trash_id": d.get("trash_id"), "conditions": sorted(condition(s) for s in d.get("specifications") or [])}


def fingerprint(d):
    return hashlib.sha256(json.dumps([side(d), d.get("trash_scores")], sort_keys=True).encode()).hexdigest()[:12]


def pack_rows(guides, data):
    """[(pack, app, format, [what differs], the fingerprint of TRaSH's file)] of every pack format that isn't as TRaSH has it"""
    out = []
    for pack in [k for k in data["packs"] if not k.startswith("_")]:
        for app in V.APPS:
            built = {n: specs for n, specs, _ in T.pack_formats(data, pack, app)}
            for e in data["packs"][pack]["formats"]:
                if not e.get("trash") or e["name"] not in built:
                    continue
                path = e["trash"]["file"].format(app=app)
                try:
                    d = _load(os.path.join(guides, path))
                except FileNotFoundError:
                    out.append((pack, app, e["name"], [f"TRaSH has no {path} any more"], "gone"))
                    continue
                pick = (lambda v: v.get(app) if isinstance(v, dict) else v)
                ours, theirs = sorted(condition(s) for s in built[e["name"]]), side(d)
                diff = [f"- {x}" for x in ours if x not in theirs["conditions"]] + \
                    [f"+ {x}" for x in theirs["conditions"] if x not in ours]
                if pick(e["trash"].get("trash_id")) != theirs["trash_id"]:
                    diff.append(f"trash_id {pick(e['trash'].get('trash_id'))} is {theirs['trash_id']} now")
                sets = d.get("trash_scores") or {}
                was = pick(e["trash"].get("score")) or 0        # no score in TRaSH's file is a score of 0
                now = (sets.get("anime-" + app, sets.get("default")) if pack == "anime" else sets.get("default")) or 0
                if was != now:
                    diff.append(f"TRaSH's score {was} is {now} now (ours: {pick(e.get('score_by_app') or e.get('score'))})")
                if diff:
                    out.append((pack, app, e["name"], diff, fingerprint(d)))
    return out


def list_rows(guides):
    """the shipped copies that differ from what their tools would write now, the commit aside"""
    new = V.build(guides, "", "")
    old = _load(V.OUT)
    ids, had = json.loads(json.dumps(I.build(guides, ""))), _load(I.OUT)
    out = []
    for name, tool, a, b in (("data/trash-formats.json", "vendor_trash.py", old, new),
                             ("data/trash-ids.json", "vendor_trash_ids.py", had, ids)):
        parts = [f"{k}/{x}" for k in b if k != "source" and isinstance(b[k], dict) for x in b[k]
                 if (a.get(k) or {}).get(x) != b[k][x]]
        if parts:
            out.append(f"{name}: {', '.join(parts)} (python3 tools/{tool} writes it)")
    return out


def group_rows(guides, data):
    """[(app, file, group)] of the groups TRaSH ranks or calls low quality that none of our 1080p lists names"""
    known = {g for k, v in data["x264_groups"].items() if not k.startswith("_") for g in v}
    known |= {g for t in data["x265_tiers"].values() for g in t["names"]}
    known |= {g for k in ("lq_groups", "lq_soft", "no_group_names") for g in data[k]}
    aliases = [re.compile(r"(?:" + v + r")\Z", re.I) for v in data["group_aliases"].values()]
    low = {g.lower() for g in known}
    out = []
    for app in V.APPS:
        base = os.path.join(guides, "docs", "json", app, "cf")
        for fn in sorted(os.listdir(base)):
            if not GROUP_FILES.search(fn) or fn.startswith(("anime-", "french-", "german-")):
                continue
            for s in _load(os.path.join(base, fn)).get("specifications") or []:
                m = NAME_RX.match(str((s.get("fields") or {}).get("value") or ""))
                if s.get("implementation") != "ReleaseGroupSpecification" or s.get("negate") or not m:
                    continue
                g = m.group(1)
                if g.lower() not in low and not any(rx.match(g) for rx in aliases):
                    out.append((app, fn, g))
    return out


def pins(data):
    """{file: the TRaSH commit it says it was copied from}"""
    out = {"data/trash-formats.json": _load(V.OUT)["source"]["commit"], "data/trash-ids.json": _load(I.OUT)["source_commit"]}
    for k, p in data["packs"].items():
        if not k.startswith("_"):
            m = re.match(r"TRaSH-Guides/Guides@([0-9a-f]{7,40}):", p["source"])
            out[f"data/tiers.json packs.{k}"] = m.group(1) if m else ""
    return out


def report(guides, data, kept, commit=""):
    """-> (the lines to print, how many things are neither taken in nor kept on purpose)"""
    L, bad = [], 0
    have = pins(data)
    L.append(f"Checkout: {commit[:12] or 'unknown'}. Copied from: " + ", ".join(sorted({v[:7] for v in have.values()})))
    if len({v[:7] for v in have.values()}) > 1:
        bad += 1
        L += ["  the copies name different commits: " + ", ".join(f"{k} {v[:7]}" for k, v in have.items())]
    listed = {(k["pack"], app, k["format"]): (sha, k["why"]) for k in kept["formats"] for app, sha in k["theirs"].items()}
    L += ["", "Scores (- ours, + TRaSH's)"]
    rows, seen, on_purpose = pack_rows(guides, data), set(), []
    for pack, app, name, diff, sha in rows:
        k = listed.get((pack, app, name))
        if k:
            seen.add((pack, app, name))
        if k and k[0] == sha:
            on_purpose.append(f"  {pack}, {app}, {name}: {k[1]}")
            continue
        bad += 1
        more = f": kept on purpose, but TRaSH's side changed since ({k[1]}); theirs is {sha} now" if k else f" (theirs: {sha})"
        L.append(f"  {pack}, {app}, {name}{more}")
        L += ["    " + x for x in diff]
    for k in sorted(set(listed) - seen):
        bad += 1
        L.append(f"  {', '.join(k)}: listed in tests/trash-kept.json, but it doesn't differ any more: take the entry out")
    L += ["", "Lists"]
    more = list_rows(guides)
    bad += len(more)
    L += ["  " + x for x in more]
    L += ["", "Groups none of our 1080p lists has (yours to judge, never taken in by itself)"]
    L += [f"  {app} {fn}: {g}" for app, fn, g in group_rows(guides, data)]
    L += ["", "Kept on purpose"] + on_purpose
    L += ["", f"{bad} to take in or to keep on purpose" if bad else "Nothing to take in"]
    return L, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("checkout", help="a local clone of TRaSH-Guides/Guides")
    ap.add_argument("--check", action="store_true", help="exit 1 when something is neither taken in nor kept on purpose")
    a = ap.parse_args(argv)
    src = os.path.abspath(a.checkout)
    commit, _date = V.checkout_commit(src)
    lines, bad = report(src, _load(os.path.join(ROOT, "data", "tiers.json")), _load(KEPT), commit)
    print("\n".join(lines))
    return 1 if a.check and bad else 0


if __name__ == "__main__":
    sys.exit(main())
