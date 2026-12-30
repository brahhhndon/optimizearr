"""1.3.0 (C8-5): random setups, planned, applied, checked, changed by hand, applied again and restored, on made-up
Radarrs and Sonarrs in memory. Each round is built from its seed alone, so a failing one can be run again. After every
step these must hold:

- an Apply does what its plan lists and nothing else, and the next plan is empty;
- a plan that went stale (someone changed the app after it was made) is refused with nothing sent;
- a Read only library gets no write;
- every write is in the journal, also of a run cut off half way, and a cut run doesn't say it went well;
- drift and verify find nothing right after an Apply;
- a Restore puts back what was there before that Apply (also after a cut one), its dry run sends nothing, and a
  Restore of the backup a Restore took undoes it.

The suite runs SEEDS (each method a share of them). Before a release, a longer run by hand, from the repo's folder:

    python3 tests/test_random_apply_restore.py 9000 300        # first seed, how many
    python3 tests/test_random_apply_restore.py 9017 1 -v       # one round again, with what it did

Offline; made-up names only."""
import collections
import contextlib
import copy
import datetime
import glob
import io
import json
import os
import pickle
import random
import shutil
import sys
import tempfile
import time
import traceback
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

SEEDS = range(7000, 7048)                  # about a second of work each
SHARES = 4                                 # the test methods SEEDS are dealt over

with open(I.CONFIG) as _fh:
    CONF = json.load(_fh)
_BASE = T.Model(config_path=I.CONFIG)
_BUILT = {app: T.Builder(_BASE, app).build() for app in ("radarr", "sonarr")}
OLD_NAMES = sorted({a for d in _BUILT.values() for v in d["adopt"].values() for a in v})
OURS = {app: sorted(d["cfs"]) for app, d in _BUILT.items()}
GUIDE = {app: sorted(T.guide_names(_BASE, app)) for app in _BUILT}
QUALITIES = [(1, "SDTV", 480), (4, "HDTV-720p", 720), (5, "WEBDL-720p", 720), (6, "Bluray-720p", 720),
             (9, "HDTV-1080p", 1080), (3, "WEBDL-1080p", 1080), (15, "WEBRip-1080p", 1080), (7, "Bluray-1080p", 1080),
             (30, "Remux-1080p", 1080), (22, "BR-DISK", 1080), (18, "WEBDL-2160p", 2160), (19, "Bluray-2160p", 2160),
             (31, "Remux-2160p", 2160)]
Q_ID = {n: i for i, n, _ in QUALITIES}
Q_RES = {n: r for _, n, r in QUALITIES}
FEATURES = ("language_blocks", "lo_label", "codec_rules", "size_floor", "profile_language_any", "hq_label",
            "season_pack_bonus", "edition_traps", "language_guards")
ADDON_FEATURES = ("language_guards", "language_blocks", "edition_traps")
# what the owner may do by hand in an app; do_edit says which of them a plan has to notice
EDITS = ("score", "score_ours", "rename_ours", "rename_theirs", "edit_ours", "delete_ours", "delete_theirs", "new_format",
         "flag", "copy_profile", "delete_profile", "cutoff", "threshold", "upgrades", "language", "quality", "size",
         "media_management", "delay", "naming", "unmonitor", "move", "new_title", "delete_title")


# ---------------------------------------------------------------- a random case: plain data, from its seed alone
def some(r, p):
    return r.random() < p


def random_format(r, name):
    return {"name": name, "ren": some(r, .25), "specs": [
        {"kind": r.choice(["group", "title", "size", "lang", "source"]), "name": f"{r.choice(['a', 'B b', 'c-1'])}{k}",
         "neg": some(r, .2), "req": some(r, .3),
         "v": r.choice(["^(Harbor)$", r"\b(IMAX)\b", "(?i)x265", r"^(\[Foo\])$", "(Bar)", "", "a|b"])}
        for k in range(r.randint(1, 3))]}


def random_profile(r, name, formats, uhd=False):
    pool = [n for n in Q_RES if (Q_RES[n] == 2160) == uhd or some(r, .15)]
    r.shuffle(pool)
    allowed = [n for n in pool if some(r, .7)] or pool[:1]
    group = [n for n in allowed if Q_RES[n] == 1080 and n != "BR-DISK"][:3] if some(r, .4) else []
    return {"name": name, "up": some(r, .7), "allowed": allowed, "off": [n for n in pool if n not in allowed],
            "group": group if len(group) > 1 else [], "cut": r.randint(0, 5), "min": r.choice([0, 0, 0, -10, 50]),
            "until": r.choice([0, 100, 10000]), "step": r.choice([1, 1, 100, 0]), "lang": r.choice([None, -1, -2, 1, 1]),
            "scores": {f["name"]: r.choice([5, 40, 1700, -10000, -5]) for f in formats if some(r, .5)}}


def random_sizes(r):
    out = []
    for _, name, _res in QUALITIES:
        low, high, want = r.choice([0, 0, 2, 4, 15, 25, 50.8]), r.choice([None, None, 100, 400, 12, 8]), r.choice([None, None, 95])
        if high is not None and high < low:
            high = None
        if want is not None and (want < low or (high is not None and want > high)):
            want = None
        out.append([name, low, want, high])
    return out


def random_library(r, app, mode):
    names = [n for n in ("Mine", "mine", "IMAX", "Anime dub", "x265 qxr", "Café", "1080p", "NF", " Spaced ") if some(r, .3)]
    names += r.sample(GUIDE[app], r.randint(0, 3))
    if some(r, .3):
        names += r.sample(OLD_NAMES, r.randint(1, 2))
    if some(r, .04):
        names += r.sample(OURS[app], r.randint(1, 2))
    formats = [random_format(r, n) for n in dict.fromkeys(names)]
    profiles = ["1080p"] + [n for n in ("HD - 720p/1080p", "Any", "SD", "Second") if some(r, .3)]
    if some(r, .25):
        profiles.append("1080p" + T.SEP + r.choice(["Keep", "Lossless", "Efficient"]))
    profiles = [random_profile(r, n, formats) for n in profiles]
    if some(r, .3):
        profiles.append(random_profile(r, r.choice(["Ultra-HD", "UHD"]), formats, uhd=True))
    lib = {"app": app, "mode": mode, "formats": formats, "profiles": profiles, "sizes": random_sizes(r),
           "start": "old" if mode == "tiered" and some(r, .25) else "own",
           "version": ("5.0.0" if some(r, .3) else "4.0.20") if app == "sonarr" else "6.4.4",
           "mm": r.choice(["preferAndUpgrade", "doNotPrefer", "doNotUpgrade"]), "tags": ["slow", "Kids"][:r.randint(0, 2)],
           "delays": r.randint(0, 1), "releases": r.randint(0, 2) if app == "sonarr" else 0,
           "items": [{"profile": r.randint(0, 5), "mon": some(r, .8), "codec": r.choice(["x264", "x265"]),
                      "audio": r.choice(["DTS-HD MA", "AC3"]), "gb": r.choice([1, 4, 9, 14, 40]), "file": some(r, .7)}
                     for _ in range(r.randint(1, 5))]}
    lib["cfg"] = random_config(r, lib) if mode != "protect" else {}
    return lib


def random_features(r, mode):
    out = {k: some(r, .75) for k in FEATURES if some(r, .5)}
    if some(r, .65):
        out["variants"] = r.sample(["Keep", "Efficient", "Lossless"], r.randint(1, 2))
    if some(r, .6):
        out["file_marker"] = some(r, .3)
    return {k: v for k, v in out.items() if k in ADDON_FEATURES} if mode == "addon" else out


def random_config(r, lib):
    app = lib["app"]
    cfg = {"features": random_features(r, lib["mode"])}
    if lib["mode"] == "tiered":
        names = [f["name"] for f in lib["formats"]]
        r.shuffle(names)
        scored = [p["name"] for p in lib["profiles"] if T.SEP not in p["name"] and p["name"] not in ("Ultra-HD", "UHD")]
        cfg["ladder"] = "tv" if app == "sonarr" else "standard"
        cfg["score_profiles"] = r.sample(scored, r.randint(1, min(2, len(scored))))
        for key, p in (("keep_formats", .3), ("zero_formats", .3), ("delete_cfs", .2)):
            if names and some(r, p):
                cfg[key] = [names.pop()]                 # one format, one rule
        if some(r, .2):
            cfg["large264"] = False
        if some(r, .2):
            cfg["merge_qualities"] = some(r, .5)
        if some(r, .25):
            rules = [{"upgrade_allowed": True}, {"upgrade_allowed": False}]
            if app == "radarr" and not cfg["features"].get("profile_language_any"):
                rules += [{"language": "original"}, {"language": "any"}]
            cfg["quality_profiles"] = {r.choice(cfg["score_profiles"]): r.choice(rules)}
        if some(r, .25):
            cfg["quality_sizes"] = {r.choice(["WEBDL-1080p", "Bluray-1080p", "SDTV"]): r.choice([
                {"min": 5}, {"min": 3, "preferred": None, "max": None}, {"min": 0, "preferred": 60, "max": 90}])}
    if some(r, .2):
        cfg["delay_profiles"] = [{"tags": [], "torrent_delay": r.choice([0, 60])}]
        if "slow" in lib["tags"]:
            cfg["delay_profiles"].append({"tags": ["slow"], "usenet_delay": 30})
    if app == "sonarr" and some(r, .2):
        cfg["release_profiles"] = [{"name": r.choice(["rel0", "new one"]), "ignored": ["cam"], "indexer": r.choice(["Idx", None])}]
    return cfg


def random_edit(r):
    return [r.choice(EDITS + ("move", "new_title", "delete_title")), r.randint(0, 999), r.randint(0, 999)]


def random_config_edit(r, libs):
    """the owner changes one library's config: -> [library, mode, its new config]"""
    name = r.choice([n for n, v in libs.items() if v["mode"] != "protect"])
    lib = libs[name]
    what = r.choice(["features", "mode", "keep", "sizes", "all"])
    if what == "mode":
        return [name, "addon", random_config(r, dict(lib, mode="addon"))]
    if what == "all" or lib["mode"] == "addon":
        return [name, lib["mode"], random_config(r, lib)]
    cfg = copy.deepcopy(lib["cfg"])
    if what == "features":
        cfg["features"] = random_features(r, lib["mode"])
    elif what == "keep":
        cfg["keep_formats"] = [f["name"] for f in lib["formats"]][:2] or ["Mine"]
        cfg.pop("zero_formats", None)
        cfg.pop("delete_cfs", None)
    else:
        cfg["quality_sizes"] = {"Bluray-1080p": {"min": 6}}
    return [name, lib["mode"], cfg]


def random_case(seed):
    r = random.Random(seed)
    mode = ["tiered"] * 4 + ["addon"]
    libs = {"radarr": random_library(r, "radarr", r.choice(mode))}
    if some(r, .4):
        libs["sonarr"] = random_library(r, "sonarr", r.choice(mode))
    if some(r, .1):
        libs["radarr-two"] = random_library(r, "radarr", "tiered")
    libs["guarded"] = random_library(r, r.choice(["radarr", "sonarr"]), "protect")
    return {"seed": seed, "libs": libs,
            "decisions": {k: some(r, .5) for k in ("delete_unmanaged_formats", "size_floor_exact") if some(r, .5)},
            "stale": random_edit(r) if some(r, .5) else None,
            "edits": [[random_edit(r) for _ in range(r.randint(1, 3))] for _ in range(r.randint(0, 2))],
            "config": random_config_edit(r, libs) if some(r, .4) else None,
            # an app that fails once, at the Nth write: before it did it, or after (done, and no answer)
            "cut": [r.choice([1, 2, 5, 20, 45, 60, 70, 80]) + r.randint(0, 6), r.choice(["before", "after"]),
                    r.choice(["restore", "again"])] if some(r, .35) else None,
            "restore_cut": [r.randint(1, 90), r.choice(["before", "after"])] if some(r, .3) else None}


# ---------------------------------------------------------------- the case as apps in memory
def make_format(f):
    specs = []
    for x in f["specs"]:
        impl, value = {"group": ("ReleaseGroupSpecification", x["v"] or "z"), "title": ("ReleaseTitleSpecification", x["v"] or "z"),
                       "size": ("SizeSpecification", None), "lang": ("LanguageSpecification", 1),
                       "source": ("SourceSpecification", 7)}[x["kind"]]
        fields = [{"name": "value", "value": value}]
        if x["kind"] == "size":
            fields = [{"name": "min", "value": 1}, {"name": "max", "value": 9}]
        if x["kind"] == "lang":
            fields.append({"name": "exceptLanguage", "value": False})
        specs.append({"name": x["name"], "implementation": impl, "negate": x["neg"], "required": x["req"], "fields": fields})
    return {"name": f["name"], "includeCustomFormatWhenRenaming": f["ren"], "specifications": specs}


def item_id(x):
    return x["id"] if x.get("id") else x["quality"]["id"]


def make_profile(i, p, formats):
    def leaf(n, on):
        return {"quality": {"id": Q_ID[n], "name": n, "resolution": Q_RES[n]}, "items": [], "allowed": on}
    items = [leaf(n, False) for n in p["off"]] + [leaf(n, True) for n in p["allowed"] if n not in p["group"]]
    if p["group"]:
        items.append({"id": 1000, "name": "My group", "allowed": True, "items": [leaf(n, True) for n in p["group"]]})
    on = [x for x in items if x["allowed"]]
    out = {"id": i, "name": p["name"], "upgradeAllowed": p["up"], "cutoff": item_id(on[p["cut"] % len(on)]), "items": items,
           "minFormatScore": p["min"], "cutoffFormatScore": p["until"], "minUpgradeFormatScore": p["step"],
           "futureField": {"x": i},                      # a field this tool has never heard of
           "formatItems": [{"format": f["id"], "name": f["name"], "score": p["scores"].get(f["name"], 0)} for f in formats]}
    if p["lang"] is not None:
        out["language"] = {"id": p["lang"], "name": {-1: "Any", -2: "Original", 1: "English"}[p["lang"]]}
    return out


def make_app(lib, model, name):
    app = lib["app"]
    if lib["start"] == "old":                            # a library an older version of this tool set up
        formats, profiles, _ = I.old_state(model, name, app)
        have = {f["name"] for f in formats}
        for f in lib["formats"]:
            if f["name"] not in have:
                formats.append(dict(make_format(f), id=len(formats) + 1))
        for p in profiles:
            was = {x["name"]: x["score"] for x in p["formatItems"]}
            p["formatItems"] = [{"format": f["id"], "name": f["name"], "score": was.get(
                f["name"], lib["profiles"][0]["scores"].get(f["name"], 0))} for f in formats]
        have = {p["name"] for p in profiles}
        profiles += [make_profile(10 + i, p, formats) for i, p in enumerate(lib["profiles"]) if p["name"] not in have]
    else:
        formats = [dict(make_format(f), id=i) for i, f in enumerate(lib["formats"], 1)]
        profiles = [make_profile(i, p, formats) for i, p in enumerate(lib["profiles"], 1)]
    sizes = [{"id": i, "quality": {"id": Q_ID[n], "name": n}, "title": n, "minSize": low, "preferredSize": want, "maxSize": high}
             for i, (n, low, want, high) in enumerate(lib["sizes"], 1)]
    items, files = [], []
    for i, x in enumerate(lib["items"], 1):
        items.append({"id": i, "title": ("Quiet Harbor", "Silver Lake", "Paper Lantern", "Cedar Falls", "Night Ferry")[i % 5],
                      "year": 2000 + i, "qualityProfileId": profiles[x["profile"] % len(profiles)]["id"],
                      "monitored": x["mon"], "runtime": 100})
        if app == "sonarr":
            items[-1]["seasons"] = [{"seasonNumber": 1, "monitored": True}]
        if x["file"]:
            files.append({"id": 100 + i, "size": x["gb"] * 1e9, "releaseGroup": "Harbor", "relativePath": f"f{i}.mkv",
                          "mediaInfo": I.mi(x["codec"], x["audio"]),
                          **({"movieId": i} if app == "radarr" else {"seriesId": i, "seasonNumber": 1})})
    m = T.MemArr(app, formats, profiles, sizes, {"id": 1, "downloadPropersAndRepacks": lib["mm"], "other": 3}, items, files,
                 {"id": 1, "renameMovies": True, "fmt": "x"}, version=lib["version"])
    m.tag = [{"id": i, "label": t} for i, t in enumerate(lib["tags"], 1)]
    m.delayprofile = [{"id": 1, "order": 2147483647, "tags": [], "enableUsenet": True, "enableTorrent": True,
                       "preferredProtocol": "usenet", "usenetDelay": 0, "torrentDelay": 0, "bypassIfHighestQuality": True,
                       "bypassIfAboveCustomFormatScore": False, "minimumCustomFormatScore": 0}]
    if lib["delays"] and "Kids" in lib["tags"]:
        m.delayprofile.append(dict(m.delayprofile[0], id=2, order=1, tags=[2], usenetDelay=5))
    m.releaseprofile = [{"id": i + 1, "name": f"rel{i}", "enabled": True, "required": ["x"], "ignored": [],
                         "indexerId": 1 if lib["version"].startswith("5") else 0, "tags": []} for i in range(lib["releases"])]
    m.indexer = m.indexers = [{"id": 1, "name": "Idx"}]
    m._id = 1000 + len(name)
    return m


# ---------------------------------------------------------------- the owner changes an app by hand
def do_edit(m, edit, ours):
    """-> True when it changed something a plan made before it has to notice"""
    kind, a, b = edit

    def pick(rows):
        return rows[a % len(rows)] if rows else None
    profile = pick(m.profiles)
    theirs = kind.endswith("theirs")
    fmt = pick([f for f in m.cfs if (f["name"] in ours) != theirs])
    if kind in ("score", "score_ours"):
        rows = [f for f in profile["formatItems"] if (f["name"] in ours) == (kind == "score_ours")]
        if not rows:
            return False
        rows[b % len(rows)]["score"] += 7
    elif kind in ("rename_ours", "rename_theirs", "edit_ours", "flag", "delete_ours", "delete_theirs"):
        if not fmt:
            return False
        if kind.startswith("rename"):
            new = fmt["name"].swapcase() if b % 2 else fmt["name"] + " mine"
            if any(f["name"] == new for f in m.cfs):
                return False
            fmt["name"] = new
        elif kind.startswith("delete"):
            m.cfs.remove(fmt)
        elif kind == "flag":
            fmt["includeCustomFormatWhenRenaming"] = not fmt.get("includeCustomFormatWhenRenaming")
        else:
            fmt["specifications"] = fmt["specifications"] + [T.spec("ZZZ", "ReleaseGroupSpecification", "^(ZZZ)$")]
        m._sync_formats()
    elif kind == "new_format":
        if any(f["name"] == "Handmade" for f in m.cfs):
            return False
        m.cfs.append(dict(make_format({"name": "Handmade", "ren": bool(b % 2), "specs": [
            {"kind": "group", "name": "h", "neg": False, "req": False, "v": "^(H)$"}]}), id=m.nid()))
        m._sync_formats()
        next(f for f in profile["formatItems"] if f["name"] == "Handmade")["score"] = 33
    elif kind == "copy_profile":
        if any(p["name"] == "Copy" for p in m.profiles):
            return False
        m.profiles.append(dict(copy.deepcopy(profile), id=m.nid(), name="Copy"))
    elif kind == "delete_profile":
        used = {i["qualityProfileId"] for i in m.items}
        gone = pick([p for p in m.profiles if p["id"] not in used and T.SEP in p["name"]])
        if not gone:
            return False
        m.profiles.remove(gone)
    elif kind == "cutoff":
        on = [x for x in profile["items"] if x["allowed"]]
        new = item_id(on[b % len(on)])
        if new == profile["cutoff"]:
            return False
        profile["cutoff"] = new
    elif kind == "threshold":
        profile[("minFormatScore", "cutoffFormatScore", "minUpgradeFormatScore")[b % 3]] += 3
    elif kind == "upgrades":
        profile["upgradeAllowed"] = not profile["upgradeAllowed"]
    elif kind == "language":
        if "language" not in profile:
            return False
        profile["language"] = {"id": 2, "name": "French"} if profile["language"]["id"] != 2 else {"id": 1, "name": "English"}
    elif kind == "quality":
        off = [x for x in profile["items"] if not x["allowed"]]
        if not off:
            return False
        off[b % len(off)]["allowed"] = True
    elif kind == "size":
        if m.v5:                                         # Sonarr 5 keeps the sizes in the profile
            rows = list(T.leaf_items(profile))
            rows[b % len(rows)]["minSize"] = 1
        else:
            m.qdefs[a % len(m.qdefs)]["minSize"] = 1.5
    elif kind == "media_management":
        was = m.mm["downloadPropersAndRepacks"]
        m.mm["downloadPropersAndRepacks"] = "doNotPrefer" if was != "doNotPrefer" else "doNotUpgrade"
    elif kind == "delay":
        m.delayprofile[0]["torrentDelay"] += 11
    else:                                                # titles and naming: no plan is stale because of these
        edit_titles(m, kind, pick(m.items), profile, b)
        return False
    return True


def edit_titles(m, kind, item, profile, b):
    if kind == "naming":
        m.naming["fmt"] += "y"
    elif kind == "unmonitor":
        item["monitored"] = False
    elif kind == "move":
        item["qualityProfileId"] = m.profiles[b % len(m.profiles)]["id"]
    elif kind == "new_title":
        new = {"id": m.nid(), "title": "New Arrival", "year": 2024, "qualityProfileId": profile["id"], "monitored": True, "runtime": 90}
        if m.app == "sonarr":
            new["seasons"] = []
        m.items.append(new)
        if m.app == "radarr" and b % 2:
            m.files.append({"id": m.nid(), "movieId": new["id"], "size": 14e9, "releaseGroup": "Harbor", "relativePath": "n.mkv",
                            "mediaInfo": I.mi("x264", "DTS-HD MA")})
    elif kind == "delete_title" and len(m.items) > 1:
        m.items.remove(item)
        m.files = [f for f in m.files if item["id"] not in (f.get("movieId"), f.get("seriesId"))]


# ---------------------------------------------------------------- what an app holds, as flat rows to lay side by side
def state(m):
    """{(what, name, field): value}: everything the tool could touch, by name (ids change over a Restore)"""
    profile = {p["id"]: p["name"] for p in m.profiles}
    out = {("format", f["name"], ""): {k: v for k, v in f.items() if k != "id"} for f in m.cfs}
    for p in m.profiles:
        for k, v in p.items():
            if k == "formatItems":
                out.update({("score", p["name"], f["name"]): f["score"] for f in v})
            elif k != "id":
                out["profile", p["name"], k] = v
    out.update({("size", q["title"], ""): [q["minSize"], q["preferredSize"], q["maxSize"]] for q in m.qdefs})
    out["media management", "", ""], out["naming", "", ""] = m.mm, m.naming
    for i in m.items:
        out["title", i["id"], "profile"] = profile.get(i["qualityProfileId"], "?")
        out["title", i["id"], "monitored"] = i["monitored"]
    for what in ("delayprofile", "releaseprofile"):
        out.update({(what, x["id"], ""): {k: v for k, v in x.items() if k != "id"} for x in getattr(m, what)})
    return copy.deepcopy(out)


NOTHING = "-"


def differences(was, now):
    """[(key, before, after)]; a score that isn't there is 0"""
    out = []
    for k in sorted(set(was) | set(now), key=str):
        a, b = was.get(k, NOTHING), now.get(k, NOTHING)
        if a != b and not (k[0] == "score" and (0 if a == NOTHING else a) == (0 if b == NOTHING else b)):
            out.append((k, a, b))
    return out


def shown(rows, n=4):
    return "; ".join(f"{k}: {str(a)[:200]} -> {str(b)[:200]}" for k, a, b in rows[:n])


class Wrong(AssertionError):
    """one of the rules at the top of this file didn't hold"""


class Round:
    """one case, start to end; run() raises Wrong"""
    def __init__(self, case):
        self.case, self.did, self.log, self.hours = case, collections.Counter(), [], 0
        self.sent, self.cut_at, self.was_cut = 0, None, False         # shaky(): writes so far, where the next cut is
        self.cut_left, self.restore_cut_left = case["cut"], case["restore_cut"]

    def wrong(self, rule, detail):
        raise Wrong(f"seed {self.case['seed']}, {rule}: {str(detail)[:1800]}")

    # ------------------------------------------------ the tool's side
    def load(self):
        cfg = {k: copy.deepcopy(v) for k, v in CONF.items() if k != "instances"}
        cfg["decisions"] = dict(cfg.get("decisions") or {}, **{
            k: {"enabled": v} if k == "size_floor_exact" else v for k, v in self.case["decisions"].items()})
        cfg["instances"] = {n: dict({"app": lib["app"], "mode": lib["mode"], "url": f"http://{n}",
                                     "api_key_env": n.upper().replace("-", "_") + "_K"}, **lib["cfg"])
                            for n, lib in self.case["libs"].items()}
        path, overlay = os.path.join(self.tmp, "instances.json"), os.path.join(self.tmp, "overlay.json")
        I.wjson(path, cfg)
        I.wjson(overlay, {"schema": 1, "instances": {}})
        self.model = T.Model(config_path=path, overlay_path=overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")

    def cmd(self, fn, **args):
        """a command, an hour after the one before -> (its exit code, or "abort"; what it printed)"""
        self.hours += 1
        real, ahead, out = T.now, datetime.timedelta(hours=self.hours), io.StringIO()
        with mock.patch.object(T, "now", lambda: real() + ahead), contextlib.redirect_stdout(out):
            try:
                code = fn(self.model, types.SimpleNamespace(**{"only": None, **args}))
            except T.Abort as e:
                code = "abort"
                out.write(f"ABORT {e}")
        self.log.append(f"{fn.__name__} {args or ''} -> {code}")
        return code, out.getvalue()

    def connect(self, model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
        model.unreachable = []
        return {n: (I.Guarded(m, model, n, undo, queue_clean) if model.protected(n) else I.gated(m, n), m.app,
                    self.case["libs"][n]["version"]) for n, m in self.apps.items() if not only or n in only}

    def shaky(self, m):
        """the app fails once, at the write self.cut_at names"""
        for verb in ("post", "put", "delete"):
            def write(path, *body, _send=getattr(m, verb), _verb=verb.upper()):
                self.sent += 1
                hit = self.cut_at and self.sent == self.cut_at[0]
                when = self.cut_at[1] if hit else ""
                if hit:
                    self.cut_at, self.was_cut = None, True
                if when == "before":
                    raise RuntimeError(f"{_verb} {path}: HTTP 500 made to fail")
                got = _send(path, *body)
                if when == "after":
                    raise RuntimeError(f"{_verb} {path}: HTTP 504 made to fail")
                return got
            setattr(m, verb, write)
        return m

    def cut_next(self, cut):
        self.was_cut, self.cut_at = False, [self.sent + cut[0], cut[1]] if cut else None

    def ours(self, name):
        doc = T.read_json_quiet(os.path.join(self.model.state_dir, T.OWNERS_FILE)) or {}
        return set(((doc.get("libraries") or {}).get(name) or {}).get("formats") or {})

    def backups(self, label="pre-apply"):
        return sorted(glob.glob(os.path.join(self.model.state_dir, label + "-*")), key=lambda d: d[-15:])

    def states(self):
        return {n: state(m) for n, m in self.apps.items()}

    def writes(self):
        return {n: len(m.writes) for n, m in self.apps.items()}

    # ------------------------------------------------ the rules
    def check_journal(self, folder, before, what, cut=False):
        """every write sent is in the run's journal, as an attempt and as done (of a cut run: as an attempt)"""
        path, rows = os.path.join(folder, "journal.jsonl"), []
        if os.path.exists(path):
            with open(path) as fh:
                rows = [json.loads(line) for line in fh]
        for n, m in self.apps.items():
            sent = [tuple(w) for w in m.writes[before[n]:]]
            for phase in ("attempt",) if cut else ("attempt", "ok"):
                got = [(r["method"], r["path"]) for r in rows if r["instance"] == n and r["phase"] == phase]
                missing = collections.Counter(sent) - collections.Counter(got)
                if missing or (not cut and got != sent):
                    self.wrong("a write isn't in the journal", f"{what}, {n}, {phase}: sent {len(sent)}, journaled {len(got)}: {missing}")

    def check_read_only(self, what):
        for n, lib in self.case["libs"].items():
            if lib["mode"] == "protect":
                rows = differences(self.start[n], state(self.apps[n]))
                if self.apps[n].writes or rows:
                    self.wrong("a Read only library was written to", f"{what}, {n}: {self.apps[n].writes[:3]} {shown(rows)}")

    def check_only_planned(self, was, plan, what):
        """what the plan doesn't list is as it was"""
        for n, inst in plan["instances"].items():
            ops, theirs = inst["ops"], self.theirs[n]
            listed = set() if "unproven" in ops else \
                {u["old_name"] for u in ops["cf_update"]} | {f["name"] for f in ops["cf_delete"]}
            asked = set(self.case["libs"][n]["cfg"].get("delete_cfs") or [])
            foreign = (listed & theirs) - asked
            if foreign and not self.case["decisions"].get("delete_unmanaged_formats"):
                self.wrong("a format of the owner's is in the plan", f"{what}, {n}: {sorted(foreign)}")
            lines = {u["name"]: "\n".join(u["changes"]) for u in ops.get("profile_update") or []}
            sized = {u["name"] for k in ("size_update", "qsize_profile_update") for u in ops.get(k) or []}
            other = {p["name"] for k in ("profile_create", "profile_delete") for p in ops.get(k) or []}
            moved = {mv["id"] for mv in ops.get("moves") or []}
            rows = [(k, a, b) for k, a, b in differences(was[n], state(self.apps[n]))
                    if not self.planned(k, a, b, ops, listed, theirs, lines, sized | other, moved)]
            if rows:
                self.wrong("an Apply changed something its plan doesn't list", f"{what}, {n}: {shown(rows)}")

    @staticmethod
    def planned(key, a, b, ops, listed, theirs, lines, profiles, moved):
        what, name, field = key
        if what == "format":
            return name in listed or a == NOTHING
        if what == "score":
            if field in listed or name in profiles or (name in lines and (field not in theirs or f"{field}: " in lines[name])):
                return True
            return a in (0, NOTHING) and name not in lines and field not in theirs       # a format made: its score somewhere
        if what == "profile":
            return name in profiles or (name in lines and field != "futureField")
        if what == "title":
            return field == "profile" and name in moved
        return bool({"size": ops.get("qdef_update") or ops.get("qsize_update") or ops.get("size_update"),
                     "media management": ops.get("mm_update"), "delayprofile": ops.get("delay_profiles"),
                     "releaseprofile": ops.get("release_profiles")}.get(what))

    # ------------------------------------------------ the steps
    def plan(self, what):
        """-> (the plan's path, the plan), or None when there is nothing to plan: done, or refused with its reason"""
        before = self.writes()
        code, out = self.cmd(T.cmd_plan)
        if self.writes() != before:
            self.wrong("a plan wrote to an app", what)
        if code == "abort" or (code != 0 and "no quality profile carries format scores" in out):
            self.did["plans refused"] += 1             # a config this setup can't have: refused, with the reason
            return None
        if code != 0:
            self.wrong("a plan breaks the tool's own rules", f"{what}: {out[-1500:]}")
        path = out.split("plan file: ")[1].split()[0]
        with open(path) as fh:
            plan = json.load(fh)
        if "nothing to apply" not in out:
            return path, plan
        if any(i["ops"].get("unproven") for i in plan["instances"].values()):
            self.did["held: a format may be the owner's"] += 1
            return None
        self.settled = True
        return None

    def apply(self, path):
        return self.cmd(T.cmd_apply, planfile=path, confirm_deletes=True, confirm_demotions=True)

    def settle(self, what, stale=None):
        """plan and Apply until there is nothing left to do -> True when it got there"""
        self.settled = False
        for turn in range(7):
            got = self.plan(what)
            if not got:
                return self.settled
            path, plan = got
            if stale and turn == 0 and self.stale_plan(path, plan, stale):
                continue
            was, before = self.states(), self.writes()
            cut = self.cut_left if what == "setup" else None
            self.cut_next(cut)
            code, out = self.apply(path)
            self.cut_at = None
            self.did["applies"] += 1
            self.check_read_only(what)
            folder = self.backups()[-1] if self.backups() else ""
            if self.was_cut:
                self.cut_left = None
                self.did["applies cut off"] += 1
                if code == 0 and "no clear answer" not in out and "kept profile" not in out:
                    self.wrong("a cut Apply said it went well", out[-600:])
                self.check_journal(folder, before, what, cut=True)
                if cut[2] == "restore":
                    self.restore(folder, was, "the Restore of a cut Apply")
                continue
            if code != 0:
                self.wrong("an Apply was refused or failed its own check", f"{what}: {out[-1500:]}")
            self.check_journal(folder, before, what)
            self.check_only_planned(was, plan, what)
        self.wrong("there is always one more change to apply", what)
        return False

    def stale_plan(self, path, plan, edit):
        """someone changes an app after the plan -> True when the plan had to be refused, and was"""
        name = sorted(plan["instances"])[edit[1] % len(plan["instances"])]
        if plan["instances"][name]["ops"].get("unproven") or not do_edit(self.apps[name], edit, self.ours(name)):
            return False
        before = self.writes()
        code, out = self.apply(path)
        self.did["stale plans refused"] += 1
        if code == 0 or self.writes() != before:
            self.wrong("a stale plan was applied", f"{edit[0]} in {name}: {out[-400:]}")
        return True

    def check_after(self, what):
        for fn in (T.cmd_drift, T.cmd_verify):
            code, out = self.cmd(fn)
            if code != 0:
                self.wrong(f"{fn.__name__} finds something right after an Apply", f"{what}: {out[-900:]}")
        self.check_read_only(what)

    def restore(self, folder, want, what):
        before = self.writes()
        self.cmd(T.cmd_restore, dir=folder, apply=False, understood=False)
        if self.writes() != before:
            self.wrong("a Restore's dry run wrote to an app", what)
        if self.restore_cut_left:                        # the first one is cut off; the one after it must finish the work
            self.cut_next(self.restore_cut_left)
            code, out = self.cmd(T.cmd_restore, dir=folder, apply=True, understood=True)
            self.cut_at = None
            if self.was_cut:
                self.restore_cut_left = None
                self.did["restores cut off"] += 1
                if code == 0 and "no clear answer" not in out and "could not restore" not in out:
                    self.wrong("a cut Restore said it went well", f"{what}: {out[-600:]}")
        before = self.writes()
        code, out = self.cmd(T.cmd_restore, dir=folder, apply=True, understood=True)
        self.did["restores"] += 1
        self.check_read_only(what)
        if code != 0:
            self.wrong("a Restore failed", f"{what}: {out[-900:]}")
        self.check_journal(self.backups("pre-restore")[-1], before, what)
        for n in want:
            if os.path.exists(os.path.join(folder, n + ".json")):
                rows = [x for x in differences(want[n], state(self.apps[n])) if not self.stays(x, want[n])]
                if rows:
                    self.wrong("a Restore left something different", f"{what}, {n}: {shown(rows)}")

    @staticmethod
    def stays(row, want):
        """what a Restore says it leaves: a profile, delay or release profile made since, titles that came or went and
        whether a title is monitored"""
        (what, name, field), a, b = row
        if what in ("profile", "score") and a == NOTHING:
            return ("profile", name, "minFormatScore") not in want
        if what == "title":
            return field == "monitored" or NOTHING in (a, b)
        return what in ("delayprofile", "releaseprofile") and a == NOTHING

    def step(self, what, marks):
        """settle, and note the state before it when it took a backup"""
        had, was = len(self.backups()), self.states()
        if self.settle(what):
            self.did["settled"] += 1
            self.check_after(what)
        if len(self.backups()) > had:
            marks.append((self.backups()[had], was))

    def steps(self):
        try:
            self.load()
        except T.Abort:
            self.did["configs refused"] += 1
            return
        libs = self.case["libs"]
        self.apps = {n: self.shaky(make_app(lib, self.model, n)) for n, lib in libs.items()}
        self.start = self.states()
        self.theirs = {n: {f["name"] for f in lib["formats"]} - set(OLD_NAMES) - set(OURS[lib["app"]]) for n, lib in libs.items()}
        marks = []                                       # (a backup, what the apps held when it was taken)
        if self.case["stale"]:
            self.settle_stale()
        else:
            self.step("setup", marks)
        for i, edits in enumerate(self.case["edits"], 1):
            open_ = [n for n, lib in libs.items() if lib["mode"] != "protect"]
            for e in edits:
                name = open_[e[2] % len(open_)]
                self.did["edits by hand"] += do_edit(self.apps[name], e, self.ours(name))
            self.step(f"after the edits by hand, {i}", marks)
        if self.case["config"]:
            name, mode, cfg = self.case["config"]
            self.case = dict(self.case, libs=dict(libs, **{name: dict(libs[name], mode=mode, cfg=cfg)}))
            try:
                self.load()
            except T.Abort:
                self.did["configs refused"] += 1
                return
            self.step("after a change to the config", marks)
        for i, (folder, was) in enumerate(reversed(marks)):
            before, had = self.states(), len(self.backups("pre-restore"))
            self.restore(folder, was, "a Restore")
            if i == 0:                                   # undo the Restore, then do it once more
                self.restore(self.backups("pre-restore")[had], before, "a Restore undone")
                self.restore(folder, was, "a Restore done again")
        if marks and self.settle("after the Restores"):
            self.check_after("after the Restores")

    def settle_stale(self):
        """the first plans of a case where someone changes an app in between: what the apps held is not known to the round"""
        if self.settle("setup", self.case["stale"]):
            self.did["settled"] += 1
            self.check_after("setup")

    def run(self):
        self.tmp = tempfile.mkdtemp()
        try:
            with mock.patch.object(T, "connect", self.connect):
                self.steps()
        except Wrong:
            raise
        except Exception:                                # noqa: BLE001  a crash is a failed round, with its seed
            self.wrong("a crash", traceback.format_exc()[-1700:])
        finally:
            shutil.rmtree(self.tmp, True)
        return self


# ---------------------------------------------------------------- faster rounds, the same results
def fast_copy(o, memo=None):
    try:
        return pickle.loads(pickle.dumps(o, 5))
    except Exception:                                    # noqa: BLE001  something pickle can't hold
        return copy.deepcopy(o)


@contextlib.contextmanager
def faster():
    """no waits, no rank notes (words only), plain copies through pickle, and a library's formats and names worked out
    once for the same model and config"""
    build, built, names = T.Builder.build, {}, T.Builder.utr_named

    def build_once(self):
        key = (id(self.m), id(self.d), self.name, json.dumps(self.cfg, sort_keys=True, default=str))
        if key not in built:
            if len(built) > 60:
                built.clear()
            built[key] = (self.m, self.d, pickle.dumps(build(self), 5))       # the objects are kept, so no id is used twice
        return pickle.loads(built[key][2])

    def names_once(self):
        if "_test_names" not in self.__dict__:
            self._test_names = names(self)
        return self._test_names
    with mock.patch.object(T, "_settle_sleep", lambda s: None), mock.patch.object(T, "rank_note_lines", lambda *a, **k: []), \
            mock.patch.object(T, "copy", types.SimpleNamespace(deepcopy=fast_copy, copy=copy.copy)), \
            mock.patch.object(T.Builder, "build", build_once), mock.patch.object(T.Builder, "utr_named", names_once):
        yield


def rounds(seeds):
    """-> (what they did, [the message of each round that went wrong])"""
    did, bad = collections.Counter(), []
    with faster():
        for seed in seeds:
            one = Round(random_case(seed))
            try:
                one.run()
            except Wrong as e:
                bad.append(str(e))
            did.update(one.did)
    return did, bad


class RandomRounds(unittest.TestCase):
    """each share must also have done the work: a change that makes every plan refused can't pass"""
    def share(self, i):
        did, bad = rounds(SEEDS[i::SHARES])
        self.assertEqual(bad, [])
        for what in ("applies", "restores", "settled", "edits by hand", "stale plans refused", "applies cut off"):
            self.assertGreater(did[what], 0, f"no round had: {what} ({dict(did)})")

    def test_first_share(self):
        self.share(0)

    def test_second_share(self):
        self.share(1)

    def test_third_share(self):
        self.share(2)

    def test_fourth_share(self):
        self.share(3)


class SeesAFault(unittest.TestCase):
    """the rounds find a fault put in on purpose, each with a seed that is known to meet it (another change to the random
    cases may need another seed: look for one with rounds([seed]))"""
    def finds(self, rule, seeds, **patches):
        with contextlib.ExitStack() as st:
            for name, new in patches.items():
                st.enter_context(mock.patch.object(T, name, new))
            _did, bad = rounds(seeds)
        self.assertTrue([b for b in bad if rule in b], bad)

    def test_a_restore_that_skips_delay_and_release_profiles(self):
        self.finds("a Restore failed", [7011], restore_extra_profiles=lambda *a, **k: None)

    def test_an_apply_that_never_sees_a_stale_plan(self):
        self.finds("a stale plan was applied", [7001], fingerprint=lambda live: "same", stable_hash=lambda o: "same")

    def test_deletes_that_are_not_journaled(self):
        real = T.Journal.write

        def write(self, inst, method, path, body, old=None, **more):
            if method != "DELETE":
                real(self, inst, method, path, body, old, **more)
        with mock.patch.object(T.Journal, "write", write):
            self.finds("a write isn't in the journal", [7000])

    def test_every_format_taken_for_ours(self):
        real = T.format_owners

        def all_ours(model, name, r, live):
            out = real(model, name, r, live)
            out["rows"].update({f["id"]: {"origin": "made", "was": None, "at": None, "proof": "x", "name": f["name"], "id": f["id"]}
                                for f in live["cfs"]})
            return out
        self.finds("a format of the owner's is in the plan", [7016], format_owners=all_ours)


def main(argv):
    first, count = int(argv[0]), int(argv[1]) if len(argv) > 1 else 1
    t0, did, bad = time.time(), collections.Counter(), []
    with faster():
        for seed in range(first, first + count):
            one = Round(random_case(seed))
            try:
                one.run()
            except Wrong as e:
                bad.append(str(e))
                print(f"\n{e}", flush=True)
            did.update(one.did)
            if "-v" in argv:
                print("\n".join(one.log))
    print(f"\nseeds {first} to {first + count - 1}: {len(bad)} of {count} rounds went wrong, {time.time() - t0:.0f} s")
    for what, n in did.most_common():
        print(f"{n:7} {what}")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        sys.exit(main(sys.argv[1:]))
    unittest.main()
