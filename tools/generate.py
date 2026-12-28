#!/usr/bin/env python3
"""Generate TRaSH-style custom-format JSON plus Recyclarr and Configarr snippets from data/tiers.json.

    python3 tools/generate.py                       # uses config/instances.example.json
    python3 tools/generate.py --config config/instances.json --out dist

Output (dist/):
  docs/json/radarr/cf/<slug>.json, docs/json/sonarr/cf/<slug>.json    TRaSH guide layout
  configarr/radarr.yml, configarr/sonarr.yml     customFormatDefinitions + score assignment
  recyclarr/radarr.yml, recyclarr/sonarr.yml     score assignment by trash_id (needs dist/docs/json/<app>/cf as a local format folder)
  scores.md                                      every format and its score in each score set
  NOTICE.md                                      the TRaSH attribution, for anyone who copies these files on their own
  packs/<pack>/docs/json/<app>/cf/<slug>.json    the opt-in preset packs (data/tiers.json "packs", drafts)
  profilarr/pcd.json, profilarr/ops/0.optimizearr.sql   a Profilarr v2 database (PCD): formats, regexes, profiles

trash_id is md5("arr-tiers:<app>:<format name>") (a fixed seed, so IDs never change), so it stays the same across runs and releases.
A pack format's id also names its pack (md5("arr-tiers:<app>:pack:<pack>:<format name>")): a pack's "Repack/Proper" or
"Remux Tier 01" is not the main set's format of that name, nor another pack's, so no two different formats share an id.
trash_scores holds named score sets: "default" plus one per profile variant (Lossless, Efficient, ...).
Regexes longer than --max-regex characters are split into several conditions where that keeps the meaning
(OR-able positive conditions, or required negated ones) so tools with length limits (HolyArrs and similar) accept them."""
import argparse, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import arrtool as T  # noqa: E402


def trash_id(app, name, pack=None):
    key = f"arr-tiers:{app}:{name}" if pack is None else f"arr-tiers:{app}:pack:{pack}:{name}"
    return hashlib.md5(key.encode()).hexdigest()


def pack_of(path):
    """the pack a format JSON's path is in (<out>/packs/<pack>/docs/json/<app>/cf/<slug>.json), or None"""
    parts = os.path.normpath(path).split(os.sep)
    ok = len(parts) >= 7 and parts[-7] == "packs" and parts[-5:-3] == ["docs", "json"] and parts[-2] == "cf"
    return parts[-6] if ok else None


def slug(name):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", name.lower())).strip("-")


def _class_end(pattern, i):
    """index just past the character class that opens at pattern[i] == "[". A "]" right after "[" or "[^" is a
    literal in Python and .NET ("[]a|b]" is one class), so it doesn't close the class."""
    j = i + 1
    if pattern[j:j + 1] == "^":
        j += 1
    if pattern[j:j + 1] == "]":
        j += 1
    while j < len(pattern):
        if pattern[j] == "\\":
            j += 2
            continue
        if pattern[j] == "]":
            return j + 1
        j += 1
    return len(pattern)


def top_level_split(pattern):
    """'pre(?:a|b|c)post' -> (pre, opener, [a, b, c], post) when exactly one top-level group holds a top-level |.
    A group followed by a quantifier ('(?:a|b)+') is not split: '(?:a)+' or '(?:b)+' isn't the same as '(?:a|b)+'."""
    depth, start, groups, i, esc = 0, None, [], 0, False
    while i < len(pattern):
        ch = pattern[i]
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == "[":
            i = _class_end(pattern, i)
            continue
        elif ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                groups.append((start, i))
        elif ch == "|" and depth == 0:
            return None                      # top-level alternation: not a single group
        i += 1
    for s, e in groups:
        if pattern[e + 1:e + 2] in ("+", "*", "?", "{"):
            continue                          # quantified group: its alternatives can't become separate patterns
        inner = pattern[s + 1:e]
        opener = "("
        if inner.startswith("?:"):
            opener, inner = "(?:", inner[2:]
        elif inner.startswith("?"):
            continue                          # look-around or flags group: leave alone
        alts = split_alts(inner)
        if len(alts) > 1:
            return pattern[:s], opener, alts, pattern[e + 1:]
    return None


def split_alts(s):
    out, depth, cur, esc, i = [], 0, "", False, 0
    while i < len(s):
        ch = s[i]
        i += 1
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == "[":
            j = _class_end(s, i - 1)
            cur += s[i - 1:j]
            i = j
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "|" and depth == 0:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    out.append(cur)
    return out


def split_regex(pattern, limit):
    if len(pattern) <= limit:
        return [pattern]
    parts = top_level_split(pattern)
    if not parts:
        return [pattern]
    pre, opener, alts, post = parts
    room = limit - len(pre) - len(opener) - 1 - len(post)
    chunks, cur = [], []
    for a in alts:
        if cur and len("|".join(cur + [a])) > room:
            chunks.append(cur)
            cur = []
        cur.append(a)
    chunks.append(cur)
    return [f"{pre}{opener}{'|'.join(c)}){post}" for c in chunks]


def to_trash_spec(s, limit, warn, siblings=()):
    v = T.sval(s)
    base = {"name": s["name"], "implementation": s["implementation"], "negate": s["negate"], "required": s["required"]}
    fields = {f["name"]: f["value"] for f in s.get("fields", [])}
    if not isinstance(v, str) or len(v) <= limit:
        return [dict(base, fields=fields)]
    # same implementation = one OR group: a required positive condition alone in its group behaves like a
    # non-required one, so its pieces can be OR-ed as non-required conditions
    alone = not any(o is not s and o["implementation"] == s["implementation"] for o in siblings)
    as_or = (not s["required"] or alone) and not s["negate"]
    splittable = as_or or (s["required"] and s["negate"])
    pieces = split_regex(v, limit) if splittable else [v]
    if len(pieces) == 1:
        warn.append(f"{s['name']}: {len(v)}-character regex could not be split safely")
        return [dict(base, fields=fields)]
    long = [len(p) for p in pieces if len(p) > limit]
    if long:
        warn.append(f"{s['name']}: split, but {len(long)} piece(s) are still over {limit} characters ({max(long)})")
    if as_or:
        base["required"] = False
    return [dict(base, name=f"{s['name']} ({i}/{len(pieces)})", fields=dict(fields, value=p))
            for i, p in enumerate(pieces, start=1)]


def yaml_str(v):
    """a YAML scalar for v: plain when that reads back as the same string, else JSON-quoted (valid YAML)"""
    v = str(v)
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", v) and re.search(r"[A-Za-z]", v) and \
            v.lower() not in ("true", "false", "yes", "no", "on", "off", "y", "n", "null") and \
            not re.fullmatch(r"[0-9._+-]*[eE][0-9._+-]*|0[xXoObB][0-9A-Fa-f_]+", v):
        return v
    return json.dumps(v)


MARK = "Generated by tools/generate.py"
# No JSON comments exist, so the note goes in the YAML and SQL files, pcd.json's description, NOTICE.md and scores.md.
ROLLOUT_NOTE = [
    "No rollout gate outside Optimizearr: inside it, the file-only formats (Large x264 for files you own, x264 kept and",
    "the File on disk marker) go in over two plan/apply rounds, each checked first, and plan lists every file a change",
    "would score lower (FILES DEMOTED) before anything is applied. Importing this does all of it in one step with no",
    "such list, so files you own can score differently at once (some lower: a listed x264 repack file that names an",
    "edition, since 1.1.1) and can start upgrades. So every profile here comes with upgrades OFF, the one gate these",
    "formats can carry. Check the new scores first (the file list in Radarr/Sonarr, or a test profile), then turn",
    "upgrades on yourself, never on the Keep profile. Or use Optimizearr's plan to roll it out in two rounds.",
]
ROLLOUT_ONE_LINE = " ".join(ROLLOUT_NOTE)


def generated(path, app=None):
    """True when path is a file this script wrote (so it may be replaced or removed). A format JSON is ours when its
    trash_id is this script's id for its own name; the other files carry the generator's marker near the top."""
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read() if app else fh.read(4096)
    except (OSError, UnicodeDecodeError):
        return False
    if app:
        try:
            doc = json.loads(head)
        except ValueError:
            return False
        return isinstance(doc, dict) and isinstance(doc.get("name"), str) and \
            doc.get("trash_id") == trash_id(app, doc["name"], pack_of(path))
    return MARK in head or head.startswith("# Recyclarr snippet for ")


def prepare_out(out, planned):
    """--out may be a folder with other files in it (a guide repo, a home folder): never remove it. Refuse to
    overwrite a file this script didn't write; remove only stale format JSONs this script wrote earlier."""
    for path, app in planned.items():
        if os.path.lexists(path) and not (os.path.isfile(path) and not os.path.islink(path) and generated(path, app)):
            T.die(f"{path} exists and was not written by tools/generate.py; not overwriting it (pick another --out)")
    cfdirs = [(app, os.path.join(out, "docs", "json", app, "cf")) for app in ("radarr", "sonarr")]
    packs = os.path.join(out, "packs")
    if os.path.isdir(packs) and not os.path.islink(packs):
        cfdirs += [(app, os.path.join(packs, pk, "docs", "json", app, "cf"))
                   for pk in sorted(os.listdir(packs)) for app in ("radarr", "sonarr")]
    for app, cfdir in cfdirs:
        if not os.path.isdir(cfdir):
            continue
        for f in sorted(os.listdir(cfdir)):
            path = os.path.join(cfdir, f)
            if path not in planned and f.endswith(".json") and os.path.isfile(path) and \
                    not os.path.islink(path) and generated(path, app):
                os.remove(path)


def build_sets(model, inst):
    b = T.Builder(model, inst)
    R = b.build()
    sets = {"default": dict(R["scores"])}
    R["set_thresholds"] = {"default": dict(R["thresholds"])}      # each score set's own (Efficient: cutoff 2200)
    R["set_fields"] = {"default": {}}                               # and its profile fields (Keep: upgrades off)
    for v in R["variants"]:
        sc, thr, flds = b.variant_scores(R, v)
        sets[v.lower()] = dict(R["scores"], **sc)
        R["set_thresholds"][v.lower()] = dict(R["thresholds"], **thr)
        R["set_fields"][v.lower()] = dict(flds or {})
    return R, sets


def pack_outputs(model, out):
    """[(path, app, (pack, name, specs, score))] for every opt-in pack format (data/tiers.json "packs")"""
    res = []
    for pk, p in (model.d.get("packs") or {}).items():
        if pk.startswith("_"):
            continue
        for app in p.get("apps", []):
            seen = {}
            for name, specs, score in T.pack_formats(model.d, pk, app):
                sl = slug(name)
                if sl in seen:
                    T.die(f"pack {pk} {app}: formats '{seen[sl]}' and '{name}' would both be written to {sl}.json")
                seen[sl] = name
                res.append((os.path.join(out, "packs", pk, "docs", "json", app, "cf", sl + ".json"), app,
                            (pk, name, specs, score)))
    return res


# what an importer may reject: Radarr/Sonarr keep every condition, but tools that read this JSON have been seen to
# choke near 250 conditions in one format and on a single regex over about 1000 characters. Today's dist has none.
MAX_CONDITIONS = 240
MAX_REGEX_HARD = 1000


def size_warnings(app, name, specs, warn):
    """warn about a format with more than MAX_CONDITIONS conditions or a regex over MAX_REGEX_HARD characters"""
    if len(specs) > MAX_CONDITIONS:
        warn.append(f"{app} {name}: {len(specs)} conditions (over {MAX_CONDITIONS}); an importer may reject it")
    for s in specs:
        f = s.get("fields")
        v = f.get("value") if isinstance(f, dict) else None
        if isinstance(v, str) and len(v) > MAX_REGEX_HARD:
            warn.append(f"{app} {name}: condition {s.get('name')!r} is a {len(v)}-character regex (over "
                        f"{MAX_REGEX_HARD}); an importer may reject it")


def write_packs(model, pack_docs, limit, warn):
    """write the pack format JSONs; -> scores.md lines"""
    md, by_pack = [], {}
    for path, app, (pk, name, specs, score) in pack_docs:
        out = []
        for s in specs:
            out += to_trash_spec(s, limit, warn, specs)
        size_warnings(app, name, out, warn)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump({"trash_id": trash_id(app, name, pk), "trash_scores": {"default": score}, "name": name,
                       "includeCustomFormatWhenRenaming": False, "specifications": out}, fh, indent=2)
            fh.write("\n")
        by_pack.setdefault(pk, {}).setdefault(name, {})[app] = score
    for pk, rows in by_pack.items():
        p = model.d["packs"][pk]
        md += [f"## Pack: {pk} ({p.get('status', 'draft')}, opt-in)", "", p.get("label", ""), "",
               "| Format | radarr | sonarr |", "|---|---:|---:|"]
        md += [f"| {n} | {sc.get('radarr', '-')} | {sc.get('sonarr', '-')} |" for n, sc in rows.items()]
        md.append("")
    return md


# Profilarr v2 database (PCD): a git repo with pcd.json and ops/*.sql replayed over Dictionarry's schema
PCD_SCHEMA = ("https://github.com/Dictionarry-Hub/schema", "1.1.0")
PCD_OPS = os.path.join("ops", "0.optimizearr.sql")
PCD_SOURCE = {"radarr": {5: "dvd", 6: "television", 7: "web_dl", 8: "webrip", 9: "bluray"},
              "sonarr": {1: "television", 3: "web_dl", 4: "webrip", 5: "dvd", 6: "bluray", 7: "bluray_raw"}}
PCD_MODIFIER = {4: "brdisk", 5: "remux"}
PCD_RELEASE_TYPE = {3: "season_pack"}
PCD_LANGUAGE = {-2: "Original", -1: "Any", 1: "English"}
GIB = 1024 ** 3


def sql(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def insert(table, cols, rows):
    return [f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(sql(v) for v in r)});" for r in rows]


def pcd_meaning(app, specs):
    """what one app's conditions say in Profilarr's terms: regex conditions by pattern, the rest translated"""
    out = []
    for s in specs:
        if s["implementation"] in ("ReleaseTitleSpecification", "ReleaseGroupSpecification"):
            what = T.sval(s)
        else:
            c = pcd_condition(app, s, [])
            what = None if c is None else (c[0], c[3])
        out.append((s["name"], s["implementation"], bool(s["negate"]), bool(s["required"]), what))
    return out


def pcd_condition(app, s, warn):
    """(type, table, extra columns, extra values) for one arr spec, or None (with a warning) when the schema has no
    way to say it. Regex specs are handled by the caller (they need a regular_expressions row)."""
    impl, v = s["implementation"], T.sval(s)
    if impl == "ResolutionSpecification" and isinstance(v, int) and v > 0:
        return "resolution", "condition_resolutions", ("resolution",), (f"{v}p",)
    if impl == "SourceSpecification" and v in PCD_SOURCE[app]:
        return "source", "condition_sources", ("source",), (PCD_SOURCE[app][v],)
    if impl == "QualityModifierSpecification" and v in PCD_MODIFIER:
        return "quality_modifier", "condition_quality_modifiers", ("quality_modifier",), (PCD_MODIFIER[v],)
    if impl == "ReleaseTypeSpecification" and v in PCD_RELEASE_TYPE:
        return "release_type", "condition_release_types", ("release_type",), (PCD_RELEASE_TYPE[v],)
    if impl == "LanguageSpecification" and v in PCD_LANGUAGE:
        return "language", "condition_languages", ("language_name", "except_language"), \
            (PCD_LANGUAGE[v], bool(T.fval(s, "exceptLanguage")))
    if impl == "SizeSpecification":
        lo, hi = T.fval(s, "min"), T.fval(s, "max")
        b = (int(round(float(lo) * GIB)) if lo else None, None if hi is None else int(round(float(hi) * GIB)))
        return "size", "condition_sizes", ("min_bytes", "max_bytes"), b
    warn.append(f"profilarr: {app} condition '{s['name']}' ({impl} {v!r}) has no Profilarr equivalent; left out")
    return None


def profilarr_ops(built, profile, data_version, warn):
    """pcd.json and the one op file for built ({app: (R, score sets)}). A format with the same conditions in both
    apps is written once with arr_type 'all'; otherwise each app's conditions carry their own arr_type. One quality
    profile per score set holds the scores and thresholds; its qualities are left for you to pick in Profilarr."""
    lines = [f"-- {MARK} from data/tiers.json (data version {data_version}); do not edit.",
             f"-- Replays over {PCD_SCHEMA[0]} {PCD_SCHEMA[1]}."] + ["-- " + n for n in ROLLOUT_NOTE] + [""]
    regex_by_pattern, regex_names, cf_rows, cond_lines, cfs = {}, set(), [], [], {}
    for app, (R, _) in built.items():
        for name, cf in R["cfs"].items():
            cfs.setdefault(name, {})[app] = cf["specifications"]
    for name in sorted(cfs):
        per = cfs[name]
        # one 'all' copy only when both apps' conditions say the same thing once translated: a raw value can mean
        # different things per app (SourceSpecification 6 is Radarr's television but Sonarr's bluray)
        same = len(per) == 2 and json.dumps(per["radarr"], sort_keys=True) == json.dumps(per["sonarr"], sort_keys=True) \
            and pcd_meaning("radarr", per["radarr"]) == pcd_meaning("sonarr", per["sonarr"])
        groups = [("all", per["radarr"], "radarr")] if same else [(app, specs, app) for app, specs in per.items()]
        cf_rows.append((name, f"Optimizearr format ({', '.join(sorted(per))})"))
        used = set()
        for arr_type, specs, app in groups:
            for s in specs:
                cname = s["name"]
                if cname in used:
                    cname = f"{s['name']} ({app})"
                n = 2
                while cname in used:
                    cname, n = f"{s['name']} ({app} {n})", n + 1
                impl = s["implementation"]
                if impl in ("ReleaseTitleSpecification", "ReleaseGroupSpecification"):
                    pat = T.sval(s)
                    rx = regex_by_pattern.get(pat)
                    if rx is None:
                        rx, n = s["name"], 2
                        while rx in regex_names:
                            rx, n = f"{s['name']} ({n})", n + 1
                        regex_by_pattern[pat] = rx
                        regex_names.add(rx)
                    ctype = "release_title" if impl == "ReleaseTitleSpecification" else "release_group"
                    extra = insert("condition_patterns", ("custom_format_name", "condition_name",
                                                          "regular_expression_name"), [(name, cname, rx)])
                else:
                    c = pcd_condition(app, s, warn)
                    if c is None:
                        continue
                    ctype, table, cols, vals = c
                    extra = insert(table, ("custom_format_name", "condition_name") + cols, [(name, cname) + vals])
                used.add(cname)
                cond_lines += insert("custom_format_conditions", ("custom_format_name", "name", "type", "arr_type",
                                                                  "negate", "required"),
                                     [(name, cname, ctype, arr_type, bool(s["negate"]), bool(s["required"]))]) + extra
    lines += insert("regular_expressions", ("name", "pattern", "description"),
                    [(rx, pat, "") for pat, rx in sorted(regex_by_pattern.items(), key=lambda kv: kv[1])])
    lines += insert("custom_formats", ("name", "description"), cf_rows) + cond_lines
    profiles = {}
    for app, (R, sets) in built.items():
        for set_name, scores in sets.items():
            pname = profile if set_name == "default" else f"{profile} ({set_name})"
            thr = R.get("set_thresholds", {}).get(set_name, R["thresholds"])
            up = (R.get("set_fields", {}).get(set_name) or {}).get("upgradeAllowed", True) is not False
            p = profiles.setdefault(pname, {"thr": thr, "up": up, "scores": {}, "app": app})
            if p["thr"]["cutoffFormatScore"] != thr["cutoffFormatScore"]:
                # one Profilarr profile serves both apps: the lower line, which lets no more files be replaced in
                # either; the description names the other
                p["until"] = dict(p.get("until") or {p["app"]: p["thr"]["cutoffFormatScore"]},
                                  **{app: thr["cutoffFormatScore"]})
                low = min(p["until"].values())
                p["thr"], thr = dict(p["thr"], cutoffFormatScore=low), dict(thr, cutoffFormatScore=low)
            if p["thr"] != thr or p["up"] != up:
                warn.append(f"profilarr: {pname} thresholds differ between apps; {app}'s were not used")
            for cf, sc in scores.items():
                if cf in cfs and sc:
                    p["scores"][(cf, app)] = sc
    for pname in sorted(profiles):
        p = profiles[pname]
        # a Keep profile is the default scores with upgrades off: without upgrades_allowed it was a copy of the
        # default profile under another name
        lines += insert("quality_profiles", ("name", "description", "upgrades_allowed", "minimum_custom_format_score",
                                             "upgrade_until_score", "upgrade_score_increment"),
                        # 1.1.1 (backlog 27): every profile ships with upgrades off (the rollout gate this format
                        # can carry); the description says when to turn them on (never on Keep)
                        [(pname, "Optimizearr scores; pick this profile's qualities in Profilarr. Upgrades are off "
                          "on import: check the new scores first, then turn them on" +
                          ("" if p["up"] else " (Keep: leave them off)") + "." + "".join(
                              f" In {a.capitalize()}, set the upgrade until score to {v}."
                              for a, v in sorted((p.get("until") or {}).items())
                              if p["up"] and v != p["thr"]["cutoffFormatScore"]), 0,
                          p["thr"]["minFormatScore"], p["thr"]["cutoffFormatScore"],
                          max(1, p["thr"]["minUpgradeFormatScore"]))])
        lines += insert("quality_profile_custom_formats", ("quality_profile_name", "custom_format_name", "arr_type",
                                                           "score"),
                        [(pname, cf, app, sc) for (cf, app), sc in sorted(p["scores"].items())])
    pcd = {"name": "optimizearr", "version": T.VERSION,
           "description": f"Optimizearr custom formats and scores. {MARK}; do not edit. {ROLLOUT_ONE_LINE}",
           "arr_types": sorted(built), "dependencies": {PCD_SCHEMA[0]: PCD_SCHEMA[1]},
           "authors": [{"name": "Optimizearr"}], "license": "MIT",
           "repository": "https://github.com/brahhhndon/optimizearr", "profilarr": {"minimum_version": "2.0.0"}}
    return pcd, "\n".join(lines) + "\n"


DIST_NOTICE = """<!-- Generated by tools/generate.py; do not edit. -->
# Attribution for these files

Everything in `dist/` is generated by `tools/generate.py` from `data/tiers.json`. Several release-group lists and
regular expressions in it are adapted from [TRaSH Guides](https://github.com/TRaSH-Guides/Guides) custom formats,
MIT License, Copyright (c) 2021 TRaSH. If you copy these files (or snippets of them) on their own, keep this notice
and the license text in [LICENSES/TRaSH-Guides-MIT.txt](../LICENSES/TRaSH-Guides-MIT.txt) with them. The rest of
the project's attribution is in [NOTICE](../NOTICE).

## Read before you import: upgrades come off

""" + ROLLOUT_ONE_LINE + """
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "instances.example.json"))
    ap.add_argument("--overlay", default=os.path.join(ROOT, "config", "overlay.example.json"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--radarr", default=None, help="instance whose policy to export (default: first primary radarr)")
    ap.add_argument("--sonarr", default=None, help="instance whose policy to export (default: first primary sonarr)")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--max-regex", type=int, default=900)
    ap.add_argument("--profile", default="1080p", help="profile name used in the Recyclarr/Configarr snippets")
    a = ap.parse_args(argv)
    model = T.Model(a.data, a.config, a.overlay, moves_path=False)    # the shipped ranks, never a local rank-moves.json
    pick = {}
    for app in ("radarr", "sonarr"):
        want = getattr(a, app)
        if want:
            pick[app] = want
            continue
        cands = [n for n, c in model.c["instances"].items() if c["app"] == app and c["mode"] == "tiered"]
        prim = [n for n in cands if model.c["instances"][n].get("primary")]
        if not (prim or cands):
            T.die(f"no tiered {app} instance in the config")
        pick[app] = (prim or cands)[0]
    built = {app: build_sets(model, inst) for app, inst in pick.items()}
    planned = {os.path.join(a.out, "scores.md"): None, os.path.join(a.out, "NOTICE.md"): None}
    for app, (R, _) in built.items():
        cfdir = os.path.join(a.out, "docs", "json", app, "cf")
        by_slug = {}
        for name in R["cfs"]:
            sl = slug(name)
            if not sl or sl in by_slug:
                T.die(f"{app}: formats '{by_slug.get(sl)}' and '{name}' would both be written to {sl or '(empty)'}.json")
            by_slug[sl] = name
            planned[os.path.join(cfdir, sl + ".json")] = app
        for tool in ("configarr", "recyclarr"):
            planned[os.path.join(a.out, tool, f"{app}.yml")] = None
    for f in ("pcd.json", PCD_OPS):
        planned[os.path.join(a.out, "profilarr", f)] = None
    pack_docs = pack_outputs(model, a.out)
    planned.update({path: app for path, app, _ in pack_docs})
    prepare_out(a.out, planned)
    warn, md = [], ["# Generated scores", "", f"Data version {model.d.get('version')}. Generated by tools/generate.py; do not edit.", "", "> " + ROLLOUT_ONE_LINE, ""]
    for app, inst in pick.items():
        R, sets = built[app]
        cfdir = os.path.join(a.out, "docs", "json", app, "cf")
        os.makedirs(cfdir, exist_ok=True)
        defs, assign = [], []
        md += [f"## {app}", "", "| Format | " + " | ".join(sets) + " |", "|---|" + "---:|" * len(sets)]
        for name, cf in R["cfs"].items():
            specs = []
            for s in cf["specifications"]:
                specs += to_trash_spec(s, a.max_regex, warn, cf["specifications"])
            size_warnings(app, name, specs, warn)
            tid = trash_id(app, name)
            doc = {"trash_id": tid, "trash_scores": {k: v.get(name, 0) for k, v in sets.items()}, "name": name,
                   "includeCustomFormatWhenRenaming": False, "specifications": specs}
            with open(os.path.join(cfdir, slug(name) + ".json"), "w") as fh:
                json.dump(doc, fh, indent=2)
                fh.write("\n")
            defs.append(doc)
            assign.append((tid, name, sets["default"].get(name, 0)))
            md.append(f"| {name} | " + " | ".join(str(v.get(name, 0)) for v in sets.values()) + " |")
        md.append("")
        thr = R["thresholds"]
        # Configarr: definitions inline, so no custom guide repo is needed
        cy = [f"# Configarr snippet for {app}: merge into your config.yml under {app}.<instance>.",
              "# Generated by tools/generate.py from data/tiers.json."] + ["# " + n for n in ROLLOUT_NOTE] + [
              "customFormatDefinitions:"]
        for d in defs:
            cy.append("  - " + json.dumps(d))
        cy += ["custom_formats:", "  - trash_ids:"] + [f"      - {t}  # {n}" for t, n, _ in assign]
        cy += ["    assign_scores_to:", f"      - name: {yaml_str(a.profile)}"]
        cy += ["quality_profiles:", f"  - name: {yaml_str(a.profile)}", f"    min_format_score: {thr['minFormatScore']}",
               "    upgrade:", "      allowed: false  # the rollout gate: turn on after checking the scores (note above)",
               f"      until_score: {thr['cutoffFormatScore']}",
               f"      min_format_score: {thr['minUpgradeFormatScore']}"]
        os.makedirs(os.path.join(a.out, "configarr"), exist_ok=True)
        with open(os.path.join(a.out, "configarr", f"{app}.yml"), "w") as fh:
            fh.write("\n".join(cy) + "\n")
        # Recyclarr: score assignment by trash_id; the definitions come from a local copy of dist/docs/json/<app>/cf
        ry = [f"# Recyclarr snippet for {app}. Recyclarr reads the formats' definitions from a folder: copy this repo's",
              f"# dist/docs/json/{app}/cf to Recyclarr's machine and add these lines to its settings.yml (docs/FAQ.md):",
              "#   resource_providers:", f"#     - name: optimizearr-{app}", "#       type: custom-formats",
              f"#       service: {app}", f"#       path: /config/optimizearr/{app}/cf", "# Then merge this under",
              f"# {app}.<instance>. Scores are written explicitly, so no score set name is needed."] + \
             ["# " + n for n in ROLLOUT_NOTE] + ["custom_formats:"]
        for t, n, sc in assign:
            ry += [f"  - trash_ids: [{t}]  # {n}", "    assign_scores_to:", f"      - name: {yaml_str(a.profile)}",
                   f"        score: {sc}"]
        # min_upgrade_format_score: without it the arr keeps its default step of 1, and every tie-breaker alone
        # (+10 audio, +40 edition, +60 service) would trigger a re-download
        ry += ["quality_profiles:", f"  - name: {yaml_str(a.profile)}", f"    min_format_score: {thr['minFormatScore']}",
               f"    min_upgrade_format_score: {thr['minUpgradeFormatScore']}",
               "    upgrade:", "      allowed: false  # the rollout gate: turn on after checking the scores (note above)",
               f"      until_score: {thr['cutoffFormatScore']}"]
        os.makedirs(os.path.join(a.out, "recyclarr"), exist_ok=True)
        with open(os.path.join(a.out, "recyclarr", f"{app}.yml"), "w") as fh:
            fh.write("\n".join(ry) + "\n")
        print(f"{app}: {len(defs)} formats from instance '{inst}', score sets {list(sets)}")
    md += write_packs(model, pack_docs, a.max_regex, warn)
    pcd, ops = profilarr_ops(built, a.profile, model.d.get("version"), warn)
    os.makedirs(os.path.join(a.out, "profilarr", "ops"), exist_ok=True)
    with open(os.path.join(a.out, "profilarr", "pcd.json"), "w") as fh:
        json.dump(pcd, fh, indent=2)
        fh.write("\n")
    with open(os.path.join(a.out, "profilarr", PCD_OPS), "w") as fh:
        fh.write(ops)
    with open(os.path.join(a.out, "scores.md"), "w") as fh:
        fh.write("\n".join(md) + "\n")
    with open(os.path.join(a.out, "NOTICE.md"), "w") as fh:
        fh.write(DIST_NOTICE)
    for w in warn:
        print("  warning:", w)
    print(f"written to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
