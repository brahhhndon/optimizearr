#!/usr/bin/env python3
"""Write data/trash-ids.json from a local checkout of the TRaSH Guides repository: what `arrtool.py import --from
recyclarr|configarr` needs to read a Recyclarr or Configarr file without fetching anything at run time (AGENTS.md:
lists change by a reviewed commit only).

    git clone --depth 1 https://github.com/TRaSH-Guides/Guides /some/where/guides
    python3 tools/vendor_trash_ids.py /some/where/guides        # rewrite data/trash-ids.json, then review the diff

It keeps, per app: each custom format's trash_id and name; each quality profile's trash_id, name and its qualities,
cutoff, upgrades and language as a quality_profiles value (arrtool.template_value, the Templates page's own
converter); and each quality-size preset (min / preferred / max per quality). Nothing else: no scores, no regexes.
TRaSH Guides is MIT licensed (LICENSES/TRaSH-Guides-MIT.txt, NOTICE)."""
import collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import arrtool as T  # noqa: E402

OUT = os.path.join(ROOT, "data", "trash-ids.json")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _commit(guides):
    """the checkout's commit, read from .git without running git"""
    g = os.path.join(guides, ".git")
    try:
        head = open(os.path.join(g, "HEAD")).read().strip()
        if head.startswith("ref: "):
            ref = head[5:]
            p = os.path.join(g, ref)
            if os.path.exists(p):
                return open(p).read().strip()
            for line in open(os.path.join(g, "packed-refs")):
                if line.strip().endswith(ref):
                    return line.split()[0]
        return head
    except OSError:
        return "unknown"


def build(guides):
    base = os.path.join(guides, "docs", "json")
    out = collections.OrderedDict([
        ("_about", "Vendored from TRaSH Guides (MIT, LICENSES/TRaSH-Guides-MIT.txt) by tools/vendor_trash_ids.py for "
                   "arrtool.py import: custom-format names, quality-profile templates and quality-size presets by "
                   "trash_id. Changed only by a reviewed commit; never fetched at run time."),
        ("source_commit", _commit(guides)), ("cf", {}), ("profiles", {}), ("sizes", {})])
    for app in ("radarr", "sonarr"):
        cf = collections.OrderedDict()
        for fn in sorted(os.listdir(os.path.join(base, app, "cf"))):
            if fn.endswith(".json"):
                d = _load(os.path.join(base, app, "cf", fn))
                if isinstance(d, dict) and d.get("trash_id") and d.get("name"):
                    cf[d["trash_id"]] = d["name"]
        out["cf"][app] = collections.OrderedDict(sorted(cf.items()))
        qp = collections.OrderedDict()
        for fn in sorted(os.listdir(os.path.join(base, app, "quality-profiles"))):
            if not fn.endswith(".json"):
                continue
            d = _load(os.path.join(base, app, "quality-profiles", fn))
            if not isinstance(d, dict) or not d.get("trash_id") or not isinstance(d.get("items"), list):
                continue
            entries = []
            for it in d["items"]:
                if isinstance(it, dict) and it.get("allowed") is True:
                    mem = it.get("items")
                    entries.append((it.get("name"), [str(m) for m in mem] if isinstance(mem, list) and mem else None))
            val, why = T.template_value(entries, d.get("cutoff"), d.get("upgradeAllowed"), d.get("language"), app)
            qp[d["trash_id"]] = collections.OrderedDict([("name", d.get("name") or fn[:-5]), ("value", val),
                                                         ("why", why)])
        out["profiles"][app] = qp
        sz = collections.OrderedDict()
        for fn in sorted(os.listdir(os.path.join(base, app, "quality-size"))):
            if fn.endswith(".json"):
                d = _load(os.path.join(base, app, "quality-size", fn))
                if isinstance(d, dict) and d.get("type") and isinstance(d.get("qualities"), list):
                    sz[d["type"]] = collections.OrderedDict(
                        (q["quality"], [q.get("min"), q.get("preferred"), q.get("max")])
                        for q in d["qualities"] if isinstance(q, dict) and q.get("quality"))
        out["sizes"][app] = sz
    return out


def main(argv):
    if len(argv) != 1 or not os.path.isdir(os.path.join(argv[0], "docs", "json")):
        print(__doc__)
        return 2
    data = build(argv[0])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)}: " + ", ".join(
        f"{app} {len(data['cf'][app])} formats, {len(data['profiles'][app])} profiles, {len(data['sizes'][app])} "
        f"size presets" for app in ("radarr", "sonarr")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
