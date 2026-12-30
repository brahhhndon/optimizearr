"""README screenshots: the real status page (service.py) on 127.0.0.1 with made-up sample data.

Nothing here talks to an arr, Plex or any other server. A demo config and made-up report files go into a temp folder,
the few live lookups (title pages, Wanted, Now playing, the safety checks) are answered from memory, and the page code
renders them exactly as it would on a real install. The titles are well-known movies and shows; every number, file,
indexer and release group pairing is invented.

    python3 docs/screenshots/make.py                          # serve on http://127.0.0.1:8799 until Ctrl-C
    python3 docs/screenshots/make.py 8800                     # another port
    python3 docs/screenshots/make.py --shoot docs/screenshots # write the PNGs with headless Chrome, then exit
    python3 docs/screenshots/make.py --broken                 # the same demo, with things failing (for review shots)
    python3 docs/screenshots/make.py --empty                  # the same demo, nothing to fix (review shots)
    python3 docs/screenshots/make.py --unraid --big           # a real-sized Unraid install, just applied (review)
    python3 docs/screenshots/make.py --unraid --big --state staged   # the same, mid-review on Changes
    python3 docs/screenshots/make.py --unraid --big --out-of-step    # every library out of step, long error lists
    python3 docs/screenshots/make.py --seasons                # the same demo, with lists that repeat one season
"""
import argparse, collections, csv, datetime, gzip, http.server, json, os, random, shutil, subprocess, sys, tempfile, threading
import base64, hashlib, re, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

# $CHROME, else a Chrome or Chromium on the PATH, else the macOS app
CHROME = (os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
          or shutil.which("chromium-browser") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
NOW = datetime.datetime.now().replace(second=0, microsecond=0)
UI = {"radarr": "http://192.168.1.10:7878", "radarr-4k": "http://192.168.1.10:7879", "sonarr": "http://192.168.1.10:8989",
      "sonarr-4k": "http://192.168.1.10:8990", "sonarr-anime": "http://192.168.1.10:8991"}
APP = {n: ("radarr" if n.startswith("radarr") else "sonarr") for n in UI}
GB = 1e9
rnd = random.Random(7)


def at(days=0, hours=0, minutes=0):
    """a local time `days` ago (negative: ahead), as the reports write it"""
    return (NOW - datetime.timedelta(days=days, hours=hours, minutes=minutes)).isoformat(timespec="seconds")


def utc(days=0, hours=0, minutes=0):
    t = datetime.datetime.utcnow() - datetime.timedelta(days=days, hours=hours, minutes=minutes)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def ts(days=0):
    return int(time.time() - days * 86400)


def wj(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(data, fh, indent=1)


# ------------------------------------------------------------------------------------------------ the catalog
# (arr id, title, year, tmdb id, runtime minutes)
MOVIES = [(1, "Heat", 1995, 949, 170), (2, "The Matrix", 1999, 603, 136), (3, "Inception", 2010, 27205, 148),
          (4, "Interstellar", 2014, 157336, 169), (5, "Blade Runner 2049", 2017, 335984, 164),
          (6, "Mad Max: Fury Road", 2015, 76341, 120), (7, "The Dark Knight", 2008, 155, 152),
          (8, "Arrival", 2016, 329865, 116), (9, "Dune", 2021, 438631, 155), (10, "Parasite", 2019, 496243, 132),
          (11, "Whiplash", 2014, 244786, 106), (12, "Gladiator", 2000, 98, 155), (13, "Jurassic Park", 1993, 329, 127),
          (14, "Alien", 1979, 348, 117), (15, "The Prestige", 2006, 1124, 130), (16, "Sicario", 2015, 273481, 121),
          (17, "Drive", 2011, 64690, 100), (18, "Oppenheimer", 2023, 872585, 180),
          (19, "Top Gun: Maverick", 2022, 361743, 131), (20, "Knives Out", 2019, 546554, 130),
          (21, "The Social Network", 2010, 37799, 120), (22, "Zodiac", 2007, 1949, 157),
          (23, "No Country for Old Men", 2007, 6977, 122), (24, "Gravity", 2013, 49047, 91),
          (25, "Edge of Tomorrow", 2014, 137113, 113), (26, "Ex Machina", 2014, 264660, 108),
          (27, "Prisoners", 2013, 146233, 153), (28, "John Wick", 2014, 245891, 101),
          (29, "Spirited Away", 2001, 129, 125), (30, "The Grand Budapest Hotel", 2014, 120467, 99)]
MOVIE = {m[0]: m for m in MOVIES}
# review 7 (17): titles the libraries hold no file of, so Wanted's Missing lists them and no other page shows a file
# for them (made-up titles, as the demo's groups are): radarr's 2 missing films, sonarr's new show (8 of its 9 missing
# episodes; Severance S01E07 is the 9th)
MISSING_MOVIES = {31: (31, "Northlight", 2025, 990031, 118), 32: (32, "The Quiet Harbor", 2024, 990032, 104)}
MISSING_SHOWS = {113: (113, "The Lantern Keepers", 2025, 990113, 1, 8, 50)}
# (arr id, title, year, tvdb id, seasons, episodes a season, runtime)
SERIES = [(101, "Breaking Bad", 2008, 81189, 5, 13, 47), (102, "The Expanse", 2015, 280619, 6, 10, 44),
          (103, "Severance", 2022, 371980, 2, 10, 50), (104, "The Bear", 2022, 403245, 3, 9, 30),
          (105, "Better Call Saul", 2015, 273181, 6, 10, 47), (106, "Chernobyl", 2019, 360893, 1, 5, 62),
          (107, "Dark", 2017, 334824, 3, 9, 55), (108, "Fargo", 2014, 269613, 5, 10, 52),
          (109, "Andor", 2022, 393189, 2, 12, 46), (110, "The Last of Us", 2023, 392256, 2, 8, 55),
          (111, "Ted Lasso", 2020, 383203, 3, 11, 38), (112, "Slow Horses", 2022, 389963, 4, 6, 50)]
ANIME = [(201, "Frieren: Beyond Journey's End", 2023, 424536, 1, 28, 24), (202, "Cowboy Bebop", 1998, 76885, 1, 26, 24),
         (203, "Fullmetal Alchemist: Brotherhood", 2009, 85249, 1, 64, 24), (204, "Spy x Family", 2022, 405920, 2, 12, 24)]
SHOW = {s[0]: s for s in SERIES + ANIME}
SEVERANCE_EPS = ["Good News About Hell", "Half Loop", "In Perpetuity", "The You You Are", "The Grim Barbarity of "
                 "Optics and Design", "Hide and Seek", "Defiant Jazz", "What's for Dinner?", "The We We Are",
                 "Hello, Ms. Cobel", "Goodbye, Mrs. Selvig", "Who Is Alive?", "Do You Remember?", "Woe's Hollow",
                 "Trojan's Horse", "Attila", "Sweet Vitriol", "The After Hours", "Chikhai Bardo", "Cold Harbor"]


TIER_OF = {"Prof": "x265 Prof", "SEV": "x265 SEV", "QxR": "x265 QxR", "TAoE": "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)",
           "Tigole": "x265 Tier 6 (Tigole, DarQ, LSt, HONE)", "FLUX": "x264 Tier 1", "CtrlHD": "x264 Tier 1",
           "NTb": "x264 Tier 1",
           # the labels Optimizearr gives a file itself (the big demo's legacy imports): each earns its own format
           "LEGACY264": "Legacy import x264", "LEGACY265": "Legacy import x265",
           "LEGACY264HQ": "Legacy import x264 (high bitrate)", "LEGACY264LO": "Legacy import x264 (low bitrate)"}
# what those formats score (data/tiers.json's legacy264, legacy265, legacy264hq, legacy264lo)
LEGACY_SCORE = {"LEGACY264": 1990, "LEGACY265": 5600, "LEGACY264HQ": 2450, "LEGACY264LO": 1050}


POSTERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo-posters")


def poster_slug(title):
    """'Blade Runner 2049' -> 'blade-runner-2049': the title's file under demo-posters/"""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def fill_posters(sd):
    """the poster cache (state/posters/<lib>/<id>.jpg) as the posters job leaves it, so every page shows posters
    through the page's own /img/ route. The pictures are original art drawn for the demo by
    tools/make_demo_posters.py: no studio or TMDB poster, and nothing fetched"""
    n = 0
    for lib, item, title in sorted({(r["lib"], r["item"], r["title"]) for r in ALL_FILES}):
        src, dst = os.path.join(POSTERS, poster_slug(title) + ".jpg"), T.poster_path(sd, lib, item)
        if dst and os.path.isfile(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            n += 1
    return n


def tier_format(name):
    return TIER_OF.get(os.path.splitext(name)[0].rsplit("-", 1)[-1], "x264 Tier 3")


# ------------------------------------------------------------------------------------------------ scores
# A file's or a release's score is worked out the way arrtool scores one offline (ladder_file_scores, the Organize
# page's counts): the library's own formats as arrtool builds them, matched against the name, its group, its size and
# its height, so a demo score carries the 1.0.9 bonuses (x264 kept, Bluray, streaming, size bands, the LEGACY labels),
# not just the bare rank. Only a Managed library's: a read-only library's scores are the arr's own (the demo keeps the
# numbers it wrote for those).
SCORE_MODEL = []       # the demo's arrtool Model (build() sets it before any report is written)
SCORE_CACHE = {}       # (model id, library) -> (Builder, built formats, their lists, app, memo, shas)


SCORE_TAIL = re.compile(r"(?:19|20)\d\d\.|S\d\d(?:E\d\d)?\.")   # where a demo name's title ends

# one process builds the demo many times (the test suite: each test or test module its own), and every build matches
# the same names against the same formats. EVAL_MEMO keeps each match for the exact same inputs: the formats' own
# text (their sha), the name, the file name and every condition value. A changed format, tier or name is another key.
# The formats are matched prepared (T.prepare_cfs, as arrtool's Estimate matches thousands of files: cf_matches's
# answer exactly). A patched matcher (a test's spy) is never answered from the memo: it gets the plain format list
EVAL_MEMO = {}
_MATCHERS = ("evaluate", "cf_matches", "spec_matches", "_spec_ok", "_parse_ctx", "release_title", "sval")
_REAL_MATCHERS = tuple(getattr(T, n, None) for n in _MATCHERS)


def _cfs_sha(cfs):
    return hashlib.sha256(json.dumps(cfs, sort_keys=True, default=repr).encode()).hexdigest()


def _evaluate(cfs, prepared, sha, title, app, fname, kw):
    """T.evaluate(cfs, title, app, filename=fname, **kw), kept in EVAL_MEMO by its exact inputs"""
    if tuple(getattr(T, n, None) for n in _MATCHERS) != _REAL_MATCHERS:
        return T.evaluate(cfs, title, app, filename=fname, **kw)
    key = (sha, title, app, fname, tuple(sorted(kw.items())))
    hit = EVAL_MEMO.get(key)
    if hit is None:
        hit = EVAL_MEMO[key] = frozenset(T.evaluate(prepared, title, app, filename=fname, **kw))
    return set(hit)


def _scorer(lib):
    m = SCORE_MODEL[0] if SCORE_MODEL else None
    if m is None or (m.inst(lib) or {}).get("mode") != "tiered":
        return None
    key = (id(m), lib)
    if key not in SCORE_CACHE:
        b = T.Builder(m, lib)
        R = b.build()
        cfs = list(R["cfs"].values())
        sized = [c for c in cfs if any(sp.get("implementation") == "SizeSpecification"
                                       for sp in c.get("specifications") or [])]
        plain = [c for c in cfs if c not in sized]
        SCORE_CACHE[key] = (b, R, plain, sized, (m.inst(lib) or {}).get("app"), {},
                            (_cfs_sha(plain), _cfs_sha(sized)), (T.prepare_cfs(plain), T.prepare_cfs(sized)))
    return SCORE_CACHE[key]


def demo_scores(lib, items, profile="1080p", release=False):
    """[score or None] for items [(name, size in bytes, height)] in library lib: a file on disk (its name with its
    extension; release=False, as the arr scores a stored file) or a grabbed release (its title; release=True, as the
    arr scores a grab: no file-only format). None for each when lib is not Managed or the model isn't built yet"""
    sc = _scorer(lib)
    if sc is None:
        return [None] * len(items)
    b, R, plain, sized, app, memo, (plain_sha, sized_sha), (plain_prep, sized_prep) = sc
    out = []
    for name, size, height in items:
        base = os.path.basename(str(name))
        title = os.path.splitext(base)[0] if re.search(r"\.(?:mkv|mp4|avi|m2ts|ts)\Z", base, re.I) else base
        grp = re.search(r"-([A-Za-z0-9]+)\Z", title)
        kw = dict(group=grp.group(1) if grp else "", size_gib=(size or 0) / 1024 ** 3, release_type=1,
                  resolution=height or 1080)
        fname = None if release else base
        # the formats with no size condition match the same for every name that differs only in its (made-up) title,
        # so they are matched once per name shape (12,000 files: seconds, not tens); the size formats for each file
        m = SCORE_TAIL.search(base)
        k = (release, height, base[m.start():] if m else base)
        if k not in memo:
            memo[k] = _evaluate(plain, plain_prep, plain_sha, title, app, fname, kw)
        names = memo[k] | _evaluate(sized, sized_prep, sized_sha, title, app, fname, kw)
        out.append(T._whatif_score(b, R, names, profile))
    return out


def demo_score(lib, name, size, fallback, height=1080, release=False):
    """one name's score (demo_scores), else fallback"""
    v = demo_scores(lib, [(name, size, height)], release=release)[0]
    return fallback if v is None else v


def rescore_files(rows):
    """each file row's "score" as arrtool scores the file (demo_scores), library by library"""
    by = collections.defaultdict(list)
    for r in rows:
        by[r["lib"]].append(r)
    for lib, rs in by.items():
        # review 8 (6): a row with a "score_as" name is scored by that name (the arr reads the file as another
        # format: Mis-scored's Gladiator scores as x264 Tier 1, so Storage shows that score, not the x265 one)
        new = demo_scores(lib, [(r.get("score_as") or os.path.basename(r["path"]), r["size"],
                                 2160 if str(r.get("res", "")).startswith("3840") else 1080) for r in rs])
        for r, v in zip(rs, new):
            r.pop("score_as", None)
            if v is not None:
                r["score"] = v



def dotted(title):
    return "".join(c if c.isalnum() else "." for c in title).replace("..", ".").strip(".")


# ------------------------------------------------------------------------------------------------ the demo config
def demo_config(tmp):
    with open(os.path.join(ROOT, "tests", "fixtures", "instances.test.json")) as fh:
        cfg = json.load(fh)
    inst = cfg["instances"]
    anime = dict(inst["sonarr-kids"], url="http://sonarr-anime:8989", api_key_env="SONARR_ANIME_API_KEY")
    cfg["instances"] = {"radarr": inst["radarr"], "radarr-4k": inst["radarr-4k"], "sonarr": inst["sonarr"],
                        "sonarr-4k": inst["sonarr-4k"], "sonarr-anime": anime}
    for n, v in cfg["instances"].items():
        v["url"] = UI[n]
    cfg["state_dir"] = os.path.join(tmp, "state")
    cfg["connection"] = {"method": "static", "host": "192.168.1.10"}
    cfg["notify"] = {"ntfy_url": None}
    cfg.setdefault("import_check", {})["library_language"] = {"radarr": "German", "sonarr": "French"}
    # the demo owner followed Setup's order: the x264 step is done before the upgrade search is on, so the Status
    # hero shows no "search is on before the x264 step" warning
    cfg["decisions"]["require_x264_text"]["enabled"] = True
    jobs = cfg["service"]["jobs"]
    jobs["sweep"] = {"enabled": True}
    for j in ("storage-audit", "leaving-soon", "plex-check", "watch-audit", "posters"):
        jobs[j] = {"enabled": True, **({"at": "05:10"} if j != "leaving-soon" else {"at": "06:00"})}
    cfg["plex"] = {"url": "http://192.168.1.10:32400", "token_env": "PLEX_TOKEN", "path_map": {"/media": "/data/media"},
                   "sections": ["Movies", "TV Shows"]}
    # Tautulli reads every Plex user's plays, so Leaving Soon opens on its titles, not on the "Without Tautulli" note
    cfg["tautulli"] = {"url": "http://192.168.1.10:8181", "api_key_env": "TAUTULLI_API_KEY"}
    # the demo's queue rows name both download clients: set them up, so the Queue page doesn't say there is none
    cfg["qbit"] = {"url": "http://192.168.1.10:8080", "api_key_env": "QBIT_API_KEY"}
    cfg["sab"] = {"url": "http://192.168.1.10:8085", "api_key_env": "SAB_API_KEY"}
    cfg["instances"]["sonarr"]["quality_profiles"] = {"1080p": {
        "qualities": [{"name": "WEB 1080p", "qualities": ["WEBDL-1080p", "WEBRip-1080p"]}, "Bluray-1080p"],
        "cutoff": "WEB 1080p", "upgrade_allowed": True}}
    cfg["instances"]["sonarr"]["delay_profiles"] = [{"tags": [], "preferred_protocol": "usenet", "usenet_delay": 0,
                                                     "torrent_delay": 60, "bypass_if_highest_quality": True}]
    # radarr takes Keep this copy too, so Leaving Soon's rows show Keep this copy, not Hold out (this run only)
    # review 6 (F1-9): and Efficient, the copy it has (Profiles lists it, Ranks gives it its column)
    cfg["instances"]["radarr"].setdefault("features", {})["variants"] = ["Keep", "Lossless", "Efficient"]
    cfg["instances"]["radarr"]["quality_profiles"] = {"1080p": {"cutoff": "Bluray-1080p", "upgrade_allowed": True}}
    cfg["instances"]["radarr"]["delay_profiles"] = [{"tags": [], "preferred_protocol": "usenet", "usenet_delay": 0,
                                                     "torrent_delay": 120, "bypass_if_highest_quality": True}]
    # the managed libraries score their 1080p profile, as a set-up server does (no "nothing scored" pills)
    for n in ("radarr", "sonarr", "sonarr-anime"):
        cfg["instances"][n]["score_profiles"] = ["1080p"]
    cfg["leaving_soon"] = {"enabled": True, "collection": "Leaving Soon", "grace_days": 14, "warn_days": 3,
                           "unmonitor": True, "libraries": {
                               "radarr": {"section": "Movies", "watched_more_than_days": 730,
                                          "never_played_added_more_than_days": 365, "min_age_days": 180,
                                          "exclude_played_within_days": 90, "tag_schedules": {"kids-temp": 30},
                                          "max_per_run": 20},
                               "sonarr": {"section": "TV Shows", "watched_more_than_days": 730,
                                          "never_played_added_more_than_days": 365, "min_age_days": 365,
                                          "exclude_played_within_days": 120, "per_season": True,
                                          "keep_latest_episodes": 2, "max_per_run": 10}}}
    return cfg


# ------------------------------------------------------------------------------------------------ files on disk
# review 7 (17): radarr files whose story another page tells, as that page tells it: (file name, codec, quality, the
# score the arr gives it, GB). Gladiator is Mis-scored's x265 file whose name lacks x265 (it scores as x264); Edge of
# Tomorrow is the back-and-forth title, its copy now the x264 CtrlHD import of 6 days ago (Upgrades)
FILE_STORY = {12: ("Gladiator.2000.Extended.1080p.BluRay.10bit-TAoE.mkv", "x265", "Bluray-1080p", 1800, 6.9),
              25: ("Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD.mkv", "x264", "Bluray-1080p", 1800, 13.2)}
# review 8 (6): the name a story file is scored by, where the arr reads it as another format: Gladiator's x265 file
# scores as x264 Tier 1 (Mis-scored says so), so Storage shows an x264 Tier 1 score for it, as for the other x264 files
FILE_SCORED_AS = {12: "Gladiator.2000.Extended.1080p.BluRay.x264-CtrlHD.mkv"}


def movie_files():
    """radarr and radarr-4k: one file a movie, as storage-audit lists them"""
    groups = [("Prof", "x265", "Bluray-1080p", 5200, 0.045), ("SEV", "x265", "Bluray-1080p", 4700, 0.05),
              ("QxR", "x265", "Bluray-1080p", 3700, 0.06), ("TAoE", "x265", "Bluray-1080p", 3200, 0.055),
              ("Tigole", "x265", "Bluray-1080p", 2700, 0.05), ("FLUX", "x264", "WEBDL-1080p", 1800, 0.06),
              ("NTb", "x264", "WEBDL-1080p", 1800, 0.055), ("CtrlHD", "x264", "Bluray-1080p", 1800, 0.11)]
    rows = []
    for i, (mid, title, year, tmdb, rt) in enumerate(MOVIES):
        g, codec, q, score, gbm = groups[(i * 5) % len(groups)] if mid not in (7, 12, 22, 23) else \
            groups[5 + (mid % 3)]
        size = int(rt * gbm * GB * (0.9 + 0.2 * rnd.random()))
        src = "BluRay" if q.startswith("Bluray") else "WEB-DL"
        name = f"{dotted(title)}.{year}.1080p.{src}.{'DDP5.1.' if src == 'WEB-DL' else ''}{codec}-{g}.mkv"
        score_as = None
        if mid in FILE_STORY:
            # review 7 (17): the file the other pages tell of (Mis-scored's Gladiator, Upgrades' Edge of Tomorrow)
            name, codec, q, score, size = FILE_STORY[mid]
            size, src = int(size * GB), "BluRay" if q.startswith("Bluray") else "WEB-DL"
            score_as = FILE_SCORED_AS.get(mid)
        rows.append({"lib": "radarr", "app": "radarr", "item": mid, "file": 1000 + mid, "title": title, "year": year,
                     "season": None, "tmdb": tmdb, "tvdb": None, "size": size, "hours": round(rt / 60, 3),
                     "codec": codec, "video": "HEVC" if codec == "x265" else "AVC", "res": "1920x800",
                     "hdr": "", "audio": "EAC3 5.1" if src == "WEB-DL" else "DTS 5.1", "score": score, "quality": q,
                     "path": f"/data/media/movies/{title.replace(':', '')} ({year})/{name}",
                     **({"score_as": score_as} if score_as else {})})
    for mid in (1, 3, 4, 5, 7, 9, 13, 18, 19, 25):
        _, title, year, tmdb, rt = MOVIE[mid]
        remux = mid in (5, 9, 18)
        size = int(rt * (0.42 if remux else 0.21) * GB * (0.9 + 0.2 * rnd.random()))
        name = (f"{dotted(title)}.{year}.2160p.{'UHD.BluRay.REMUX.DV.HDR.HEVC.TrueHD.Atmos.7.1-FraMeSToR' if remux else 'UHD.BluRay.DV.HDR.x265.TrueHD.7.1-W4NK3R'}.mkv")
        rows.append({"lib": "radarr-4k", "app": "radarr", "item": 500 + mid, "file": 5000 + mid, "title": title,
                     "year": year, "season": None, "tmdb": tmdb, "tvdb": None, "size": size,
                     "hours": round(rt / 60, 3), "codec": "x265", "video": "HEVC", "res": "3840x1600",
                     "hdr": "DV HDR10", "audio": "TrueHD Atmos 7.1", "score": 3150 if remux else 2400,
                     "quality": "Remux-2160p" if remux else "Bluray-2160p",
                     "path": f"/data/media/movies-4k/{title.replace(':', '')} ({year})/{name}"})
    return rows


def episode_files():
    rows = []
    groups = {"sonarr": [("Prof", "x265", 5200, 0.012), ("SEV", "x265", 4700, 0.014), ("QxR", "x265", 3700, 0.016),
                         ("NTb", "x264", 1800, 0.028), ("FLUX", "x264", 1800, 0.03)],
              "sonarr-anime": [("Prof", "x265", 5200, 0.010), ("SEV", "x265", 4700, 0.011)]}
    for lib, shows in (("sonarr", SERIES), ("sonarr-anime", ANIME)):
        for k, (sid, title, year, tvdb, seasons, eps, rt) in enumerate(shows):
            for sn in range(1, seasons + 1):
                g, codec, score, gbm = groups[lib][(k + sn) % len(groups[lib])]
                for ep in range(1, eps + 1):
                    if sid == 103:                    # season 1 and most of season 2 upgraded; the rest still WEB x264
                        g, codec, score, gbm = groups[lib][0 if sn == 1 else 1 if ep <= 7 else 4]
                    size = int(rt * gbm * GB * (0.85 + 0.3 * rnd.random()))
                    src = "BluRay" if codec == "x265" else "WEB-DL"
                    name = f"{dotted(title)}.S{sn:02d}E{ep:02d}.1080p.{src}.{codec}-{g}.mkv"
                    rows.append({"lib": lib, "app": "sonarr", "item": sid, "file": sid * 1000 + sn * 100 + ep,
                                 "title": title, "year": year, "season": sn, "tmdb": None, "tvdb": tvdb,
                                 "size": size, "hours": round(rt / 60, 3), "codec": codec,
                                 "video": "HEVC" if codec == "x265" else "AVC", "res": "1920x1080", "hdr": "",
                                 "audio": "EAC3 5.1" if src == "WEB-DL" else "AAC 5.1", "score": score,
                                 "quality": "Bluray-1080p" if src == "BluRay" else "WEBDL-1080p",
                                 "path": f"/data/media/{'anime' if lib == 'sonarr-anime' else 'tv'}/{title} "
                                         f"({year})/Season {sn:02d}/{name}"})
    for sid in (103, 109, 110):                                 # three shows also in 4K
        _, title, year, tvdb, seasons, eps, rt = SHOW[sid]
        for sn in range(1, seasons + 1):
            for ep in range(1, eps + 1):
                if sid == 103 and sn == 2 and ep > 8:
                    continue
                name = f"{dotted(title)}.S{sn:02d}E{ep:02d}.2160p.ATVP.WEB-DL.DV.HDR.DDP5.1.Atmos.H.265-FLUX.mkv" \
                    if sid != 110 else f"{dotted(title)}.S{sn:02d}E{ep:02d}.2160p.MAX.WEB-DL.DV.HDR.DDP5.1.H.265-NTb.mkv"
                rows.append({"lib": "sonarr-4k", "app": "sonarr", "item": 600 + sid, "file": 600000 + sid * 100 + sn * 20 + ep,
                             "title": title, "year": year, "season": sn, "tmdb": None, "tvdb": tvdb,
                             "size": int(rt * 0.11 * GB * (0.85 + 0.3 * rnd.random())), "hours": round(rt / 60, 3),
                             "codec": "x265", "video": "HEVC", "res": "3840x2160", "hdr": "DV HDR10",
                             "audio": "EAC3 Atmos 5.1", "score": 2100, "quality": "WEBDL-2160p",
                             "path": f"/data/media/tv-4k/{title} ({year})/Season {sn:02d}/{name}"})
    return rows


# ------------------------------------------------------------------------------------------------ the reports
def write_history(sd, files):
    """state/history/*.jsonl: one audit line per library per night for 60 nights (the Trends page, x265 share)"""
    by = {}
    for r in files:
        by.setdefault(r["lib"], []).append(r)
    free = {"radarr": 7.9e12, "radarr-4k": 7.9e12, "sonarr": 7.9e12, "sonarr-4k": 7.9e12, "sonarr-anime": 7.9e12}
    start_x265 = {"radarr": 0.48, "radarr-4k": 1.0, "sonarr": 0.52, "sonarr-4k": 1.0, "sonarr-anime": 0.8}
    lines = []
    for d in range(60, -1, -1):
        day = NOW - datetime.timedelta(days=d)
        stamp = day.replace(hour=4, minute=7).isoformat(timespec="seconds")
        for n, rows in by.items():
            tot = len(rows)
            now_x265 = sum(1 for r in rows if r["codec"] == "x265") / tot
            sx = start_x265.get(n, 0.6)
            share = now_x265 - (now_x265 - sx) * d / 60 * (1 if now_x265 >= sx else 0)
            x265 = int(round(tot * share))
            mis = {"radarr": 1, "sonarr": 2}.get(n, 0)        # the last point matches write_audit
            cut = {"radarr": 7, "sonarr": 46, "sonarr-anime": 3}.get(n, 0)
            lines.append({"at": stamp, "instance": n, "app": APP[n], "files": tot,
                          "bytes": int(sum(r["size"] for r in rows)),
                          "codec": {"x265": x265, "x264": tot - x265}, "tier": {},
                          "misscored": mis + (d // 6 if mis else 0), "monitored": tot,
                          "cutoff_unmet": cut + (d * (2 if n == "sonarr" else 1) // 3 if cut else 0),
                          "missing": {"radarr": 2, "sonarr": 9}.get(n, 0),
                          "free_bytes": int(free.get(n, 7.9e12) + d * 2.6e10 + (d * 7919 % 13) * 1e9),
                          "data_sha": "demo"})
    os.makedirs(os.path.join(sd, "history"), exist_ok=True)
    for ln in lines:
        with open(os.path.join(sd, "history", ln["at"][:7] + ".jsonl"), "a") as fh:
            fh.write(json.dumps(ln) + "\n")


def write_audit_snapshot(sd, files):
    """snapshot-files.json.gz: the last audit's file list, as the audit writes it (Find and What if read it)"""
    inst = {}
    for f in files:
        name = os.path.basename(f["path"])
        grp = re.search(r"-([A-Za-z0-9]+)\.mkv\Z", name)
        inst.setdefault(f["lib"], {"app": f["app"], "files": []})["files"].append(
            {"item": f["item"], "title": f["title"], "year": f.get("year"), "season": f.get("season"),
             "tvdbId": f.get("tvdb"), "tmdbId": f.get("tmdb"), "name": name, "scene": True,
             "group": grp.group(1) if grp else "", "size": f["size"], "hours": f.get("hours"), "res": 2160 if "2160p" in name else 1080,
             "codec": f["codec"], "monitored": True, "profile": "1080p"})
    with gzip.open(os.path.join(sd, "snapshot-files.json.gz"), "wb") as fh:
        fh.write(json.dumps({"at": at(0, 10), "instances": inst}).encode("utf-8"))


def write_audit(sd):
    with open(os.path.join(sd, f"audit-{NOW - datetime.timedelta(hours=10):%Y%m%d}-040712.md"), "w") as fh:
        fh.write("# arrtool audit\n\n## radarr (radarr 5.28.0)\n- drift: 0 difference(s) from desired\n"
                 "- mis-scored x265 files: 1 in 1 titles (1 in monitored titles)\n\n"
                 "## radarr-4k (radarr 5.28.0) PROTECTED\n\n"
                 "## sonarr (sonarr 4.0.16)\n- drift: 0 difference(s) from desired\n"
                 "- mis-scored x265 files: 2 in 2 titles (2 in monitored titles)\n\n"
                 "## sonarr-4k (sonarr 4.0.16)\n- mis-scored x265 files: 0 in 0 titles (0 in monitored titles)\n\n"
                 "## sonarr-anime (sonarr 4.0.16)\n- mis-scored x265 files: 0 in 0 titles (0 in monitored titles)\n")


def write_mismatches(sd):
    rows = [{"cause": "name_lacks_group", "title": "Breaking Bad", "season": 3, "item": 101, "group": "SEV",
             "tier": "x265 SEV", "name": "Breaking Bad - S03E04 - Green Light [Bluray-1080p][x265].mkv",
             "x264_formats": [], "monitored": True},
            {"cause": "no_release_name", "title": "Fargo", "season": 2, "item": 108, "group": "QxR",
             "tier": "x265 QxR", "name": "Fargo.S02.1080p.BluRay.x265-QxR", "x264_formats": [], "monitored": True},
            {"cause": "scores_as_x264", "title": "Gladiator", "season": None, "item": 12, "group": "TAoE",
             "tier": "x265 Tier 5", "name": "Gladiator.2000.Extended.1080p.BluRay.10bit-TAoE", "x264_formats":
             ["x264 Tier 1"], "monitored": True}]
    wj(os.path.join(sd, "mismatches.json"), {"at": at(0, 10), "instances": {
        "radarr": {"app": "radarr", "counts": {"scores_as_x264": 1}, "reencode_suspects": 0,
                   "rows": [rows[2]], "reencode": []},
        "sonarr": {"app": "sonarr", "counts": {"name_lacks_group": 1, "no_release_name": 1}, "reencode_suspects": 0,
                   "rows": rows[:2], "reencode": []},
        "sonarr-anime": {"app": "sonarr", "counts": {}, "reencode_suspects": 0, "rows": [],
                         "reencode": []}}})


def write_monitor_review(sd):
    """the audit's monitor review (1.1.1): To fix → Unmonitored but upgradable and At your quality and still
    monitored, in the shape arrtool's monitor_review writes"""
    def low(item, title, year, score, group, tier, hand, auto, season=None, **kw):
        return dict({"item": item, "title": title, "year": year, "season": season, "profile": "1080p",
                     "until": 5600, "score": score, "files": kw.pop("files", 1), "group": group, "tier": tier,
                     "share": 1.0, "hand": hand, "auto": auto, "unknown": 0}, **kw)

    def done(item, title, year, season=None, **kw):
        return dict({"item": item, "title": title, "year": year, "season": season, "profile": "1080p",
                     "until": 5600, "score": 5600, "files": kw.pop("files", 1), "quality": "Bluray-1080p",
                     "cutoff_quality": "Bluray-1080p"}, **kw)
    wj(os.path.join(sd, T.MONITOR_REVIEW_FILE), {"at": at(0, 10), "instances": {
        "radarr": {"app": "radarr", "protected": False, "gap": 500, "low_count": 2, "done_count": 1,
                   "low": [low(22, "Zodiac", 2007, 650, "MeGusta", "megusta", 0, 1),
                           low(17, "Drive", 2011, 3700, "QxR", "qxr", 2, 0)],
                   "done": [done(8, "Arrival", 2016)], "left_out": {"low_handpicked_compact": 1},
                   "history_capped": False},
        "sonarr": {"app": "sonarr", "protected": False, "gap": 500, "low_count": 1, "done_count": 2,
                   "low": [low(106, "Chernobyl", 2019, 3700, "QxR", "qxr", 0, 0, season=1, files=5,
                               series_on=False, season_on=True, also_on=[])],
                   "done": [done(101, "Breaking Bad", 2008, whole=True, seasons=5, files=62),
                            done(104, "The Bear", 2022, season=1, files=8, status="continuing")],
                   "left_out": {}, "history_capped": False}}})


def write_efficient_refuse(sd):
    """the audit's Efficient check (1.1.1): To fix → Efficient would refuse its own file and the title pages' amber
    line, in the shape arrtool's efficient_refusals writes"""
    def row(item, title, year, tmdb, variant, listed, fmt, eff, std, file):
        return {"item": item, "title": title, "year": year, "tmdbId": tmdb, "profile": "1080p" + (
            T.SEP + variant if variant != "Standard" else ""), "variant": variant, "listed": listed,
            "monitored": True, "files": 1, "file": file, "formats": [fmt], "now": eff if variant == "Efficient"
            else std, "efficient": eff, "standard": std, "seasons": None}
    wj(os.path.join(sd, T.EFFICIENT_REFUSE_FILE), {"at": at(0, 10), "instances": {
        "radarr": {"app": "radarr", "refused": {"AI upscale": [-2000, -10000],
                                                "Dual audio (extra language)": [-3000, -10000]},
                   "count": 2, "in_efficient": 2, "rows": [
                       row(22, "Zodiac", 2007, 1949, "Efficient", None, "AI upscale", -7800, 600,
                           "Zodiac (2007) {tmdb-1949} [Bluray-1080p][AAC 2.0][x265]-Edge2020.mkv"),
                       row(17, "Drive", 2011, 64690, "Standard", "Efficient", "Dual audio (extra language)", -6300,
                           3700, "Drive (2011) {tmdb-64690} [Bluray-1080p][AC3 5.1][x265]-QxR.mkv")]}}})


def write_sweep_preview(sd):
    """the upgrade search's last plan (1.1.1): To fix → Held by the upgrade search's guards and the title pages' held
    rows, in the shape arrtool's write_sweep_preview writes"""
    W = T.SWEEP_GUARD_WORDS

    def held(inst, app, item, title, year, season, holds, names, n=None):
        return {"instance": inst, "app": app, "id": item, "title": title, "year": year, "season": season,
                "lane": "cf_score", "gain": 1200, "score": 650, "reason": "scores 650, its profile reaches 5,200",
                "skip": "held: " + holds[0][1], "cls": holds[0][0], "guard": holds[0][0], "why": holds[0][1],
                "holds": holds, "files_fp": f"{item:016x}"[-16:], "files_n": n or len(names), "files_names": names}
    cpt = ("100% of its files are one compact group (megusta) on '1080p': that looks intentional "
           "(sweep.respect_compact_collections)")
    rows = [
        held("sonarr", "sonarr", 104, "The Bear", 2022, 2, [["compact", cpt]],
             [f"The Bear - S02E{e:02d} - Episode {e} WEBDL-1080p x265 MeGusta.mkv" for e in range(1, 6)],
             n=10),
        held("radarr", "radarr", 17, "Drive", 2011, "",
             [["handpicked", "its file was picked by hand (Interactive Search); the upgrade search never replaces a "
                             "hand-picked file (sweep.respect_handpicked)"], ["compact", cpt]],
             ["Drive (2011) Bluray-1080p x265 MeGusta.mkv"]),
        held("sonarr", "sonarr", 101, "Breaking Bad", 2008, 3,
             [["drift", "its file scored 3,760 when it was grabbed and scores 650 now: the scores moved, not the "
                        "file. Check it before the upgrade search replaces it (sweep.respect_score_drift)"]],
             ["Breaking Bad - S03E01 - No Mas Bluray-1080p x265 Tigole.mkv"], n=13),
        held("radarr", "radarr", 8, "Arrival", 2016, "",
             [["blocked", "its file carries 'Bad Dual Groups' (-10,000): a block format, maybe a false match; check "
                          "it before the upgrade search replaces it (sweep.respect_blocked)"]],
             ["Arrival (2016) Bluray-1080p x265 Group.mkv"]),
    ]
    wj(os.path.join(sd, T.SWEEP_PREVIEW_FILE), {
        "schema": 1, "at": at(0, 4), "preview": False, "eligible": 22,
        "lanes": {"x264": {"waiting": 12, "total": 17}, "cf_score": {"waiting": 7, "total": 11},
                  "missing": {"waiting": 3, "total": 4}},
        "held": {"compact": 1, "handpicked": 1, "drift": 1, "blocked": 1}, "skipped": {},
        "guards": {g: W[g] for g in T.SWEEP_GUARD_ORDER}, "first": [
            {"instance": "radarr", "app": "radarr", "id": 22, "title": "Zodiac", "year": 2007, "season": "",
             "lane": "cf_score", "gain": 4550, "score": 650, "reason": "scores 650, its profile reaches 5,200"},
            {"instance": "sonarr", "app": "sonarr", "id": 107, "title": "Dark", "year": 2017, "season": 1,
             "lane": "x264", "gain": 0, "score": 900, "reason": "x264 files, 6.1 GB an hour"}], "rows": rows, "rows_cut": 0})


def write_config_review(sd):
    """the config review's live facts (1.1.1): To fix → Your config against this version, in the shape doctor and the
    Config check write (arrtool review_live_facts); the page works the findings out from the demo's own config"""
    wj(os.path.join(sd, T.CONFIG_REVIEW_FILE), {"at": at(0, 2), "version": T.VERSION, "findings": [], "live": {
        "instances": {"radarr": {"app": "radarr", "profiles": [
            {"name": "1080p", "titles": 180, "scored": True}, {"name": "HD-720p", "titles": 40, "scored": False}]}},
        "found": {"prowlarr": ["Radarr's indexers (synced from Prowlarr)"]}}})


def write_import_check(sd):
    wj(os.path.join(sd, "import-check.json"), {"at": at(0, 3), "days": 2, "instances": {
        "radarr": {"checked": 14, "no_mediainfo": 0, "rows": [
            {"title": "Drive", "year": 2011, "season": None, "item_id": 17, "file_id": 1017,
             "file": "Drive.2011.1080p.BluRay.DDP5.1.x264-NTb.mkv",
             "problems": ["run time 0:41 of 1:40: the file stops early (a broken or cut download)"]}]},
        "sonarr": {"checked": 37, "no_mediainfo": 0, "rows": [
            {"title": "Dark", "season": 2, "item_id": 107, "file_id": 107205,
             "file": "Dark.S02E05.1080p.BluRay.x265-SEV.mkv", "problems": ["no video track"]},
            {"title": "Better Call Saul", "season": 3, "item_id": 105, "file_id": 105304,
             "file": "Better.Call.Saul.S03E04.1080p.WEB-DL.DDP5.1.H.264-NTb.mkv",
             "problems": ["first audio track is Spanish; the original language is English"]}]}}})


def write_language_list(sd):
    """Not in your language: German for the movies, French for the series"""
    def row(item, title, year, days, audio, season=None, files=1, lacks=1, unknown=0):
        return {"title": title, "year": year, "season": season, "item_id": item, "files": files, "lacks": lacks,
                "unknown": unknown, "added": at(days, 4), "audio": audio}
    wj(os.path.join(sd, "language-list.json"), {"at": at(0, 3), "instances": {
        "radarr": {"app": "radarr", "language": "German", "has": 21, "lacks": 2, "unknown": 1, "files": 24, "titles": 2,
                   "rows": [row(17, "Drive", 2011, 1, ["eng"]), row(11, MOVIE[11][1], MOVIE[11][2], 6, ["eng/spa"])]},
        "sonarr": {"app": "sonarr", "language": "French", "has": 30, "lacks": 7, "unknown": 0, "files": 37, "titles": 1,
                   "rows": [row(107, "Dark", 2017, 3, ["ger/eng"], 2, 8, 7)]}}})


# the 4K HDR check: files labeled 2160p whose video is smaller (To fix → 4K HDR: Set to 1080p…), one in the
# rename-only radarr-4k (no button there: its row says why) and a Dolby Vision file without a fallback
DEMO_HDR = {"radarr": [(11, "1920x800"), (26, "1920x1080"), (29, "1280x692")], "radarr-4k": [(13, "1920x1040")]}


def demo_hdr_row(lib, mid, video):
    _, title, year, _t, _r = MOVIE[mid]
    item, fid = (500 + mid, 5000 + mid) if lib == "radarr-4k" else (mid, 1000 + mid)
    return {"title": title, "year": year, "season": None, "range": "", "group": "GRP", "item_id": item,
            "file_id": fid, "quality": "Bluray-2160p", "quality_id": 19, "video": video,
            "file": f"{dotted(title)}.{year}.2160p.BluRay.x264-GRP.mkv",
            "problems": [f"labeled 2160p but the video is {video}: not a 4K file (under 3000 wide and under 1700 high)"]}


def write_hdr(sd):
    insts = {lib: {"app": "radarr", "ranges": {"HDR10": 4} if lib == "radarr-4k" else {},
                   "rows": [demo_hdr_row(lib, m, v) for m, v in rows]} for lib, rows in DEMO_HDR.items()}
    insts["radarr-4k"]["rows"].append({"title": "Dune", "year": 2021, "season": None, "range": "DV", "group": "GRP",
                                       "item_id": 509, "file_id": 5009, "file": "Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv",
                                       "problems": [T.HDR_FLAGS["DV"]]})
    wj(os.path.join(sd, "hdr-audit.json"), {"at": at(0, 6), "instances": insts})


# the big demo's encodes held as Remux (big_mismatches), by (library, file id): Fix the label…'s dry run reads them
DEMO_REMUX = {}


def _int_or(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def demo_repair_quality(args, rest):
    """repair-quality --page (To fix → Fix the label…): each --file=LIB:ID:QUALITY of the demo's Remux rows, its
    label now → the one it would get; with --apply, each one set (nothing is sent)"""
    rows, refused = [], []
    for x in rest:
        if not x.startswith("--file="):
            continue
        lib, _, tail = x[len("--file="):].partition(":")
        fid, _, to = tail.partition(":")
        r = DEMO_REMUX.get((lib, _int_or(fid)))
        if not r:
            refused.append({"library": lib, "file": _int_or(fid), "title": f"file {fid}",
                            "why": "not found as the audit saw it (demo)"})
            continue
        rows.append({"library": lib, "file": _int_or(fid), "item": r.get("item"), "title": r.get("title"),
                     "name": r.get("name"), "quality": r.get("quality") or "Remux-1080p", "to": to or r.get("to"),
                     "why": r.get("why")})
    apply = "--apply" in rest
    if apply:
        rows = [dict(r, result="set") for r in rows]
    summary = [f"{len(rows)} file(s) held as Remux can be set to what they are"]
    if apply:
        summary.append(f"{len(rows)} set (demo: nothing was sent)")
    return _json_done(args, {"ok": True, "rows": rows, "refused": refused, "more": 0, "summary": summary,
                             "journal": f"quality-{NOW:%Y%m%d-%H%M%S}.jsonl" if apply else None})


def demo_res_label(args, rest):
    """fix-resolution-label's page run: each --file of the demo's 4K HDR rows, its label now → the measured size"""
    if "--undo" in rest[:-1]:
        return demo_res_label_undo(args, rest)
    rows = []
    for x in rest:
        m = T.RESLABEL_FILE_RX.match(x[len("--file="):]) if x.startswith("--file=") else None
        if not m:
            continue
        lib, fid, video = m.group(1), int(m.group(2)), m.group(4)
        mid = fid - (5000 if lib == "radarr-4k" else 1000)
        _, title, year, _t, _r = MOVIE[mid]
        rows.append({"library": lib, "file": fid, "item": mid, "title": f"{title} ({year})",
                     "name": f"{title} ({year}) [Bluray-2160p][x264]-GRP.mkv", "from": "Bluray-2160p",
                     "to": f"Bluray-{T.measured_res({'resolution': video})}p", "video": video})
    apply = "--apply" in rest
    if apply:
        rows = [dict(r, result="set") for r in rows]
    summary = [f"{len(rows)} file(s) labeled 2160p whose video is smaller can be set"]
    if apply:
        summary.append(f"{len(rows)} set (demo: nothing was sent)")
    return _json_done(args, {"ok": True, "rows": rows, "refused": [], "more": 0, "summary": summary,
                             "journal": f"res-label-{NOW:%Y%m%d-%H%M%S}.jsonl" if apply else None})


def demo_res_label_undo(args, rest):
    """its Undo this run… (1.0.5): each label the journal set goes back, as arrtool's undo_page answers"""
    rows, seen = [], set()
    try:
        with open(rest[rest.index("--undo") + 1], encoding="utf-8") as fh:
            got = [json.loads(x) for x in fh if x.strip()]
    except (OSError, ValueError):
        got = []
    for r in reversed(got):
        if not isinstance(r, dict) or r.get("phase") not in ("ok", "unknown") or (r.get("instance"), r.get("file")) in seen:
            continue
        seen.add((r.get("instance"), r.get("file")))
        rows.append({"title": str(r.get("title") or "?"), "change": f"quality label ({r.get('instance')})",
                     "from": str((((r.get("body") or {}).get("quality") or {}).get("quality") or {}).get("name") or ""),
                     "to": str(((r.get("old") or {}).get("quality") or {}).get("name") or "")})
    apply = "--apply" in rest
    return _json_done(args, {"ok": True, "apply": apply, "busy": False, "rows": rows, "more": 0,
                             "summary": [f"{len(rows)} file(s) " + ("put back (demo: nothing was sent)" if apply else
                                                                  "would be put back (dry run; add --apply)")]})


def demo_replace_label(args, rest):
    """relabel-replace's page run: each --file of the demo's Audio language and Files far smaller than usual rows gets
    LEGACYREPLACE (the title and file from the import check's or group-audit's report). DEMO_REPLABEL_NEEDS_PLAN=1: the format isn't in radarr yet (no rows)"""
    if "--undo" in rest[:-1]:
        return _json_done(args, {"ok": True, "apply": "--apply" in rest, "busy": False, "rows": [], "more": 0,
                                 "summary": ["0 file(s) would be put back (demo)"]})
    ic = {}
    for rep_, key in (("import-check.json", "rows"), ("group-audit.json", "size_outliers")):
        try:
            with open(os.path.join(DEMO[0].state_dir, rep_), encoding="utf-8") as fh:
                for n, v in (json.load(fh).get("instances") or {}).items():
                    for r in v.get(key) or []:
                        ic[(n, r.get("file_id"))] = r
        except (OSError, ValueError, IndexError):
            pass
    rows = []
    for x in rest:
        m = T.REPLABEL_FILE_RX.match(x[len("--file="):]) if x.startswith("--file=") else None
        if not m:
            continue
        lib, fid, grp, why = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        r = ic.get((lib, fid)) or {}
        prob = next((p for p in r.get("problems") or [] if "audio" in p), "") if why != "small" else \
            f"{r.get('gbh')} GB/h; LEGACY265 files at {r.get('res')}p are usually {r.get('median')} GB/h ({r.get('n')} files)"
        rows.append({"library": lib, "file": fid, "item": r.get("item_id"),
                     "title": f"{r.get('title') or '?'}" + (f" ({r['year']})" if r.get("year") else ""),
                     "name": str(r.get("file") or ""), "from": grp, "to": "LEGACYREPLACE", "reason": why,
                     "problem": prob, "held": [] if rows else [["handpicked", "its file was picked by hand; the upgrade "
                                                               "search never replaces a hand-picked file"]]})
    plan = ["radarr"] if os.environ.get("DEMO_REPLABEL_NEEDS_PLAN") else []
    if plan:
        rows = []
    apply = "--apply" in rest
    if apply:
        rows = [dict(r, result="set") for r in rows]
    summary = [f"{len(rows)} legacy-labeled file(s) can get LEGACYREPLACE"]
    if apply:
        summary.append(f"{len(rows)} relabeled (demo: nothing was sent)")
    return _json_done(args, {"ok": True, "rows": rows, "refused": [], "more": 0, "needs_plan": plan,
                             "format": "Legacy import (replace)", "label": "LEGACYREPLACE", "summary": summary,
                             "journal": f"replace-label-{NOW:%Y%m%d-%H%M%S}.jsonl" if apply else None})


def demo_legacy_groups(sd):
    """DEMO_LEGACY_GROUPS=1 (1.3.0): legacy-groups' report, for To fix's two lists. Off by default: the check only looks when pressed"""
    def row(k, mid, to, after, kind, **kw):
        _, title, year, _t, _r = MOVIE[mid]
        return dict({"file": 1000 + mid, "item": mid, "title": title, "year": year, "size": int((4.2 + k) * GB), "from": "LEGACY265",
                     "name": f"{title} ({year}) [Bluray-1080p][x265]-LEGACY265.mkv", "to": to, "clue": ("grab", "scene", "import")[k % 3],
                     "known": True, "score": 5600, "after": after, "until": 4100, "list": kind}, **kw)
    ids = sorted(MOVIE)[:7]
    rows = [row(k, m, "QxR", 5700, "safe") for k, m in enumerate(ids[:3])] + \
        [row(3, ids[3], "Tigole", None, "unknown", why="Radarr gave no score")] + \
        [row(k, m, "Vialle", 2900 if k > 4 else 4300, "lower") for k, m in enumerate(ids[4:])]
    seen = dict({str(r["file"]): ["m", "sure"] for r in rows}, **{str(90000 + k): ["m", "none"] for k in range(12)})
    wj(os.path.join(sd, "legacy-groups.json"), {"at": at(0, 3), "instances": {"radarr": {
        "app": "radarr", "at": at(0, 3), "files": 40, "todo": 21, "not_read": 0, "done": False, "stopped": "time", "rows": rows,
        "seen": seen}}})


def demo_legacy_relabel(args, rest):
    """legacy-relabel's page run (Give the real group…), from that report"""
    ids = next((x[len("--files="):].split(",") for x in rest if x.startswith("--files=")), [])
    apply = "--apply" in rest
    try:
        with open(os.path.join(DEMO[0].state_dir, "legacy-groups.json"), encoding="utf-8") as fh:
            got = [r for r in json.load(fh)["instances"]["radarr"]["rows"] if str(r["file"]) in ids]
    except (OSError, ValueError, KeyError, IndexError):
        got = []
    rows = [dict({k: r[k] for k in ("file", "title", "name", "from", "to", "clue", "size", "score", "after")},
                 new=r["name"].replace(r["from"], r["to"]), result="done" if apply else "") for r in got]
    return _json_done(args, {"ok": True, "library": "radarr", "list": "safe", "rows": rows, "refused": [], "more": 0, "first": None,
                             "summary": [f"{len(rows)} file(s) " + ("changed (demo: nothing was sent)" if apply else "can get their real group")],
                             "journal": f"legacy-group-{NOW:%Y%m%d-%H%M%S}.jsonl" if apply else None})


def write_groups(sd):
    if os.environ.get("DEMO_LEGACY_GROUPS"):
        demo_legacy_groups(sd)
    wj(os.path.join(sd, "groups-report.json"), {"at": at(0, 9), "days": 30, "new": ["PixelForge", "QuietStorm"],
                                                "groups": [
        {"group": "PixelForge", "new": True, "known": ["TRaSH: web-tier-02"], "suggest": None, "grabs": 6,
         "instances": ["radarr", "sonarr"], "example": "Prisoners.2013.1080p.BluRay.x265.10bit-PixelForge"},
        {"group": "QuietStorm", "new": True, "known": ["TRaSH: LQ"], "suggest": None, "grabs": 3, "instances": ["sonarr"],
         "example": "Slow.Horses.S04E02.1080p.ATVP.WEB-DL.DDP5.1.H.264-QuietStorm"},
        {"group": "NovaEnc", "new": False, "known": [], "suggest": None, "grabs": 2, "instances": ["sonarr-anime"],
         "example": "Spy.x.Family.S02E07.1080p.WEB.x265-NovaEnc"}]})
    wj(os.path.join(sd, "known-groups.json"), {"at": at(1, 2), "groups": {
        "novaenc": [{"list": "Quality Tier 3"}], "brightfield": [{"list": "Quality Tier 1"}],
        "pixelforge": [{"list": "Quality Tier 2"}]}})


# a rank's group and source, for the release a demo upgrade replaced (old_release)
OLD_OF = {"x264 Tier 1": ("FLUX", "WEB-DL.DDP5.1", "x264"), "x264 Tier 2": ("DON", "BluRay", "x264"),
          "x265 QxR": ("QxR", "BluRay", "x265"), "x265 SEV": ("SEV", "BluRay", "x265"),
          "x265 Prof": ("Prof", "BluRay", "x265"), "x265 Tier 6": ("Tigole", "BluRay", "x265")}


def old_release(rel, old_tier):
    """the release a demo upgrade replaced: rel's title and resolution with old_tier's group, source and codec"""
    g, src, codec = OLD_OF.get(old_tier, ("FLUX", "WEB-DL.DDP5.1", "x264"))
    m = re.match(r"(.*?\.(?:\d{4}|S\d\d(?:E\d\d)?)(?:\.IMAX)?\.\d{3,4}p)\.", rel)
    return f"{m.group(1) if m else rel.rsplit('.', 1)[0]}.{src}.{codec}-{g}"


def found_demo(**kinds):
    """an upgrade report's stored counts of what the searches brought: {kind: (better, other, lost, nothing, coming, unknown)}"""
    return {"days": 90, "since": utc(12), "kinds": {
        k: dict(zip(("better", "other", "lost", "nothing", "coming", "unknown"), v), x265=v[0] if k == "x264" else 0)
        for k, v in kinds.items()}}


def write_upgrades(sd):
    def up(title, rel, days, tier, old_tier, score, old_score, size, old_size, codec="x265", old_codec="x264",
           change="up", lib="radarr"):
        # review 7 (17): a film's new copy is the file the library holds now (Storage, Organize and the title page
        # list that one), so its release, rank, codec and size are that file's
        # (a series' season or episode: its files, a season pack named for the season)
        m_ = re.fullmatch(r"(.+) S(\d\d)(?:E(\d\d))?", title)
        fs = [r for r in ALL_FILES if r["lib"] == lib == "radarr" and f"{r['title']} ({r['year']})" == title] or \
            ([r for r in ALL_FILES if r["lib"] == lib and m_ and r["title"] == m_.group(1)
              and r["season"] == int(m_.group(2))
              and (not m_.group(3) or f"E{m_.group(3)}." in os.path.basename(r["path"]))] if lib != "radarr" else [])
        if fs:
            f = fs[0]
            rel, size = os.path.basename(f["path"])[:-4], sum(r["size"] for r in fs) / GB
            if m_ and not m_.group(3):
                rel = re.sub(r"(\.S\d\d)E\d\d\.", r"\1.", rel)
            tier, codec = tier_format(os.path.basename(f["path"])), f["codec"]
            tier, score = re.sub(r" \(.*\)\Z", "", tier), f["score"]
        # the scores the arr's history holds for the two imports, worked out as arrtool scores a release
        score = demo_score(lib, rel, size * GB, score, release=True)
        if old_tier and old_size:
            # the replaced one was a file on disk: scored with its file name, as arrtool's upgrade ledger does
            old_score = demo_score(lib, old_release(rel, old_tier) + ".mkv", old_size * GB, old_score)
        return {"title": title, "date": at(days, rnd.randint(0, 9)), "release": rel, "change": change, "tier": tier,
                "old_tier": old_tier, "score": score, "old_score": old_score, "size": int(size * GB),
                "old_size": int(old_size * GB) if old_size else None, "codec": codec, "old_codec": old_codec}
    radarr_recent = [
        up("Arrival (2016)", "Arrival.2016.1080p.BluRay.x265-Prof", 0.1, "x265 Prof", "x264 Tier 1", 5200, 1800,
           5.4, 11.8),
        up("Mad Max: Fury Road (2015)", "Mad.Max.Fury.Road.2015.1080p.BluRay.x265-SEV", 1.3, "x265 SEV", "x265 QxR",
           4700, 3700, 5.8, 7.4, old_codec="x265"),
        up("Whiplash (2014)", "Whiplash.2014.1080p.BluRay.x265-Prof", 1.2, "x265 Prof", "x264 Tier 1", 5200, 1800,
           4.1, 9.7),
        up("Sicario (2015)", "Sicario.2015.1080p.BluRay.x265-QxR", 2.3, "x265 QxR", "x264 Tier 1", 3700, 1800, 6.9,
           12.4),
        up("Dune (2021)", "Dune.2021.1080p.BluRay.x265-Prof", 3.6, "x265 Prof", "x265 Tier 6", 5200,
           2700, 6.3, 7.0, old_codec="x265"),
        # Heat's old x264 copy is the leftover file Storage finds in its folder
        up("Heat (1995)", "Heat.1995.1080p.BluRay.x265-Prof", 5.1, "x265 Prof", "x264 Tier 1",
           5200, 1800, 7.4, 18.2),
        up("Edge of Tomorrow (2014)", "Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD", 6.0, "x264 Tier 1",
           "x265 QxR", 1800, 3700, 13.2, 6.1, codec="x264", old_codec="x265", change="down"),
        up("The Grand Budapest Hotel (2014)", "The.Grand.Budapest.Hotel.2014.1080p.BluRay.x265-Prof", 8.0,
           "x265 Prof", None, 5200, None, 3.8, None, old_codec="", change="new"),
    ]
    sonarr_recent = [
        up("Ted Lasso S03E11", "Ted.Lasso.S03E11.1080p.WEB-DL.x264-NTb", 0.2, "x264 Tier 1", None,
           1800, None, 2.9, None, codec="x264", old_codec="", change="new", lib="sonarr"),
        up("The Bear S03", "The.Bear.S03.1080p.BluRay.x265-SEV", 0.9, "x265 SEV", "x264 Tier 1", 4700, 1800, 11.6,
           24.5, lib="sonarr"),
        up("Better Call Saul S01", "Better.Call.Saul.S01.1080p.BluRay.x265-Prof", 2.8, "x265 Prof", "x264 Tier 1", 5200,
           1800, 5.6, 13.2, lib="sonarr"),
        up("The Expanse S04", "The.Expanse.S04.1080p.BluRay.x265-Prof", 4.4, "x265 Prof", "x265 QxR", 5200, 3700, 5.3,
           7.0, old_codec="x265", lib="sonarr"),
    ]
    anime_recent = [
        up("Cowboy Bebop S01", "Cowboy.Bebop.S01.1080p.BluRay.x265-Prof", 1.7, "x265 Prof",
           "x264 Tier 1", 5200, 1800, 6.2, 15.0, lib="sonarr-anime"),
    ]

    def space(s7, s30, n7, n30, grew=0):
        return {"7": {"sized": n7, "saved": int(s7 * GB), "grew": 0, "grew_bytes": 0},
                "30": {"sized": n30, "saved": int(s30 * GB), "grew": grew, "grew_bytes": int(grew * 7.1 * GB)}}
    # the looping title's three imports, each scored as the arr scored the release (a QxR encode, two CtrlHD ones)
    eot = [demo_score("radarr", n, sz * GB, fb, release=True) for n, sz, fb in (
        ("Edge.of.Tomorrow.2014.1080p.WEB-DL.DDP5.1.x264-NTb", 9.8, 1800),
        ("Edge.of.Tomorrow.2014.1080p.BluRay.x265-QxR", 6.1, 3700),
        ("Edge.of.Tomorrow.2014.Live.Die.Repeat.1080p.BluRay.x264-CtrlHD", 13.4, 1800),
        ("Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD", 13.2, 1800))]
    eot[3] = eot[2]           # the third import scored what the second did: arrtool calls that "same"
    loop = {"key": 25, "item": 25, "title": "Edge of Tomorrow", "year": 2014,
            # the flags arrtool's upgrade report writes for this chain (arrtool.upgrade_ledger): its words, no scores
            "flags": ["imported 3 times in 30 days", "score went down", "x265 replaced by x264"],
            "chain": [{"date": at(21), "tier": "x265 QxR", "score": eot[1], "change": "up", "old_tier": "x264 Tier 1",
                       "old_score": eot[0], "old": "Edge.of.Tomorrow.2014.1080p.WEB-DL.DDP5.1.x264-NTb",
                       "release": "Edge.of.Tomorrow.2014.1080p.BluRay.x265-QxR"},
                      {"date": at(13), "tier": "x264 Tier 1", "score": eot[2], "change": "down",
                       "old_tier": "x265 QxR", "old_score": eot[1],
                       "old": "Edge.of.Tomorrow.2014.1080p.BluRay.x265-QxR",
                       "release": "Edge.of.Tomorrow.2014.Live.Die.Repeat.1080p.BluRay.x264-CtrlHD"},
                      {"date": at(6), "tier": "x264 Tier 1", "score": eot[3], "change": "same",
                       "old_tier": "x264 Tier 1", "old_score": eot[2],
                       "old": "Edge.of.Tomorrow.2014.Live.Die.Repeat.1080p.BluRay.x264-CtrlHD",
                       "release": "Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD"}]}
    wj(os.path.join(sd, "upgrades.json"), {"at": at(0, 2), "days": 30, "instances": {
        # what the searches brought: radarr's few known results are too early for a rate, sonarr has one
        "radarr": {"app": "radarr", "results": found_demo(x264=(1, 0, 0, 3, 1, 0), missing=(0, 0, 0, 1, 0, 0)),
                   "x265_swaps": {"days": 30, "files": 7, "old_bytes": 84 * GB, "new_bytes": 52 * GB}, "imports": 41, "counts": {"up": 29, "down": 1, "same": 3, "new": 8},
                   "score_gain": 61850, "space": space(27.4, 118.6, 6, 29, grew=1),
                   "sweep": {"searches": 412, "upgrades": 22, "new": 3, "saved": int(96.2 * GB)},
                   "moves": [["x264 Tier 1 → x265 Prof", 9], ["x264 Tier 1 → x265 SEV", 7],
                             ["x264 Tier 2 → x265 Prof", 5], ["x265 QxR → x265 SEV", 4], ["x265 QxR → x264 Tier 1", 1]],
                   "recent": radarr_recent, "flagged": [loop], "rows": []},
        "sonarr": {"app": "sonarr", "results": found_demo(x264=(14, 3, 5, 181, 2, 4), cf_score=(2, 1, 0, 26, 0, 1)),
                   "x265_swaps": {"days": 30, "files": 96, "old_bytes": 214 * GB, "new_bytes": 131 * GB},
                   "imports": 188, "counts": {"up": 131, "down": 0, "same": 12, "new": 45},
                   "score_gain": 402300, "space": space(51.9, 214.3, 31, 131),
                   "sweep": {"searches": 356, "upgrades": 97, "new": 0, "saved": int(171.5 * GB)},
                   "moves": [["x264 Tier 1 → x265 Prof", 58], ["x264 Tier 2 → x265 SEV", 41],
                             ["x265 QxR → x265 Prof", 32]], "recent": sonarr_recent, "flagged": [], "rows": []},
        "sonarr-anime": {"app": "sonarr", "imports": 28, "counts": {"up": 28, "down": 0, "same": 0, "new": 0},
                         "score_gain": 105000, "space": space(0, 17.9, 0, 28),
                         "moves": [["x264 Tier 2 → x265 Prof", 28]], "recent": anime_recent, "flagged": [],
                         "rows": []}}})


def write_queue(sd):
    rows = [
        {"instance": "radarr", "downloadId": "4C2E9A71B0D35F68E1A2", "title": "Arrival", "movieId": 8, "queue_id": 329,
         "release": "Arrival.2016.1080p.BluRay.x265-SEV", "category": "needs_you", "force_import": True,
         # review 8 (6): the download's own size (the hardlink check lists the same file at 6.1 GB), not the 5.4 GB
         # Upgrades' imported Arrival saved
         "detail": "Sample (the file is 6.1 GB)",
         "protocol": "torrent", "status": "completed"},
        {"instance": "radarr", "downloadId": "SABnzbd_nzo_k2v9q1", "title": "Prisoners", "movieId": 27, "queue_id": 311,
         "release": "Prisoners.2013.1080p.BluRay.x265.10bit-PixelForge", "category": "needs_you",
         "detail": "Found matching movie via grab history, but release was matched to movie by ID. Manual import "
                   "required.", "protocol": "usenet", "status": "completed"},
        {"instance": "sonarr", "downloadId": "8E1C0F9A44D2B6E7C3A5", "title": "Slow Horses", "seriesId": 112,
         "queue_id": 412, "release": "Slow.Horses.S04.1080p.ATVP.WEB-DL.DDP5.1.H.264-FLUX",
         "category": "needs_you", "detail": "Episode file already imported: S04E01, S04E02. 4 more need a decision.",
         "protocol": "torrent", "status": "completed"},
        {"instance": "sonarr", "downloadId": "1F7B2D90AC55E4C1D3B8", "title": "The Expanse", "seriesId": 102,
         "queue_id": 418, "release": "The.Expanse.S03.1080p.BluRay.x265-SEV", "category": "stalled",
         "detail": "stalled for 9 h, 2 of 3 strikes", "protocol": "torrent", "status": "downloading",
         "waiting": "strike 2/3, 9/6 h", "qb": {"state": "stalledDL", "num_seeds": 0, "availability": 0.82, "progress": 0.41},
         "ends": {"client": True, "block": True, "search": True},
         "strikes": 2, "strikes_need": 3, "hours_need": 6, "first_seen": utc(0, 9),
         "strike_log": [[(NOW - datetime.timedelta(hours=9)).timestamp(), "stalled", 1],
                        [(NOW - datetime.timedelta(minutes=12)).timestamp(), "stalled", 2]]},
        {"instance": "radarr", "downloadId": "SABnzbd_nzo_77mfa2", "title": "Zodiac", "movieId": 22, "queue_id": 320,
         "release": "Zodiac.2007.Directors.Cut.1080p.BluRay.x265-Prof", "category": "unpacking",
         "detail": "SABnzbd: unpacking (repairing 3 blocks)", "protocol": "usenet", "status": "downloading",
         "waiting": "waiting to unpack (1 h of 24 h)"},
        {"instance": "sonarr-anime", "downloadId": "SABnzbd_nzo_c41de8", "title": "Spy x Family", "seriesId": 204,
         "queue_id": 77, "release": "Spy.x.Family.S02.1080p.BluRay.x265-Prof", "category": "unpacking",
         "detail": "SABnzbd: verifying", "protocol": "usenet", "status": "downloading",
         "waiting": "waiting to unpack (12 min of 24 h)"},
        {"instance": "radarr", "downloadId": "C0FFEE12AB34CD56EF78", "title": "Alien", "movieId": 14, "queue_id": 318,
         "release": "Alien.1979.Directors.Cut.1080p.BluRay.x264-UnknownUploader", "category": "fake",
         "detail": "far too small to be real: 212 MB for a 1080p movie", "protocol": "torrent",
         "status": "downloading", "act": True, "strikes": 3, "strikes_need": 3, "hours_need": 1,
         "first_seen": utc(0, 3), "strike_log": [[(NOW - datetime.timedelta(hours=h)).timestamp(), "fake", n]
                                                 for h, n in ((3, 1), (1.5, 2), (0.2, 3))]},
        # 1.1.8: the longest states a row has (the layout check sees them): slow ones and a torrent in error
        {"instance": "radarr", "downloadId": "A5D0C3B2E1F498765432", "title": "Blade Runner 2049", "movieId": 5,
         "queue_id": 331, "release": "Blade.Runner.2049.2017.1080p.BluRay.x265-SEV", "category": "slow",
         "detail": "12 KB/s over 61 min (under your 50 KB/s)", "protocol": "torrent", "status": "downloading",
         "waiting": "measuring speed again", "strikes": 4, "strikes_need": 3, "hours_need": 6,
         "first_seen": utc(0, 7), "strike_log": [[(NOW - datetime.timedelta(hours=5 - n)).timestamp(), "slow", n]
                                                 for n in (1, 2, 3, 4)]},
        {"instance": "radarr", "downloadId": "B6E1D4C3F2A509876543", "title": "Sicario", "movieId": 16, "queue_id": 332,
         "release": "Sicario.2015.1080p.BluRay.x265-SEV", "category": "slow",
         "detail": "9 KB/s over 61 min (under your 50 KB/s)", "protocol": "torrent", "status": "downloading",
         "held": "96% done (left to finish)", "strikes": 3, "strikes_need": 3, "hours_need": 6, "first_seen": utc(0, 7),
         "strike_log": [[(NOW - datetime.timedelta(hours=4 - n)).timestamp(), "slow", n] for n in (1, 2, 3)]},
        {"instance": "radarr", "downloadId": "C7F2E5D4A3B610987654", "title": "Whiplash", "movieId": 11, "queue_id": 333,
         "release": "Whiplash.2014.1080p.BluRay.x265-SEV", "category": "client_error",
         "detail": "qBittorrent stopped it with an error", "protocol": "torrent", "status": "warning",
         "qb": {"state": "error", "num_seeds": 0, "availability": 1.0}, "strikes": 0, "strikes_need": 0},
    ]
    delayed = [{"instance": "sonarr", "title": "Severance", "seriesId": 103, "queue_id": 421,
                "release": "Severance.S02E08.1080p.BluRay.x265-SEV", "protocol": "usenet",
                "status": "delay", "downloadId": "delay-421"}]
    # 1.0.9: one grab loop another tool marked failed, and that tool's connection in Sonarr (Apps → Recommendations)
    loops = [{"instance": "sonarr", "key": "112:9001", "title": "Slow Horses", "grabs": 4, "imported": 0,
              "failed": 4, "app_name": "Sonarr",
              "why": [["marked failed through Sonarr's API by another tool or by hand (blocklisted, searched again)", 4]],
              # 1.1.3 (APPS-5): when the last one happened
              "last": {"marked failed through Sonarr's API by another tool or by hand (blocklisted, searched again)":
                       utc(2, 5)},
              "said": [], "hint": T.GRAB_LOOP_OTHER_TOOL.replace("{App}", "Sonarr"),
              "releases": ["Slow.Horses.S04E02.1080p.WEB.h264-ETHEL", "Slow.Horses.S04E02.1080p.WEB.x265-MeGusta"]}]
    wj(os.path.join(sd, T.ARR_SETTINGS_DIR, "sonarr.json"), {"version": "4.0.11", "at": ts(0), "host": {},
                                                             "errors": {}, "sections": {"notifications": {
                                                                 "3": {"name": "Cleanuparr", "implementation": "Webhook",
                                                                       "fields": {"url": "http://cleanuparr:11011"}}}}})
    # 1.3.0: the rest of the Queue's one list: what goes fine, what is queued, and what only the client still has
    def fine(i, title, item, release, left, qb, **kw):
        return dict({"instance": "radarr", "title": title, "movieId": item, "release": release, "protocol": "torrent", "queue_id": i,
                     "size": 9.4e9, "left": left, "timeleft": "01:12:00", "status": "downloading", "downloadId": f"{i:020X}",
                     "added": utc(0, 5), "qb": dict(qb, private=False)}, **kw)
    normal = [fine(341, "Heat", 21, "Heat.1995.1080p.BluRay.x265-TAoE", 3.1e9, {"state": "downloading", "num_seeds": 14, "progress": 0.67}),
              fine(342, "Moon", 24, "Moon.2009.1080p.BluRay.x265-SEV", 9.3e9, {"state": "downloading", "num_seeds": 6, "progress": 0.01},
                   added=utc(0, 0, 20))]
    idle = [fine(343, "Gravity", 25, "Gravity.2013.1080p.BluRay.x265-SEV", 9.4e9, {"state": "queuedDL", "num_seeds": 3, "progress": 0}, status="queued",
                 timeleft="")]
    off = {"at": utc(2, 4), "by": "queue-clean", "left": True, "why": "nothing is downloaded yet, and no other torrent here shows that the folder is "
           "mapped right", "category": "stalled", "instance": "radarr", "blocked": False, "searched": False}
    left = [{"hash": "d" * 40, "name": "Sunshine.2007.1080p.BluRay.x265-SEV", "category": "radarr", "state": "stalledDL", "progress": 0,
             "client": "qBittorrent", "took_off": off},
            {"hash": "e" * 40, "name": "Contact.1997.1080p.BluRay.x265-SEV", "category": "radarr", "state": "stalledDL", "progress": 0.35,
             "client": "qBittorrent", "took_off": dict(off, why="Prowlarr not readable")}]
    wj(os.path.join(sd, "queue-clean.json"), {"at": at(0, 0, 12), "applied": False, "rows": rows, "delayed": delayed,
                                             "normal": normal, "idle": idle, "qb_only": left,
                                             "grab_loops": loops, "settings": {"grab_loop_days": 7, "categories": {
                                                 k: True for k in T.QUEUE_CATEGORIES}},
                                             "qbit": {"configured": True, "ok": True, "connection_status": "connected"}})


def write_storage(sd, files):
    path = os.path.join(sd, T.STORAGE_FILES)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"at": at(1, 3), "files": files}, fh)
    dup = {"app": "radarr", "id": 245891, "title": "John Wick", "year": 2014, "copies": [
        {"instance": "radarr", "item": 28, "file": 1028, "gb": 6.2,
         "path": "/data/media/movies/John Wick (2014)/John.Wick.2014.1080p.BluRay.x265-SEV.mkv"},
        {"instance": "radarr-4k", "item": 528, "file": 5028, "gb": 6.0,
         "path": "/data/media/movies-4k/John Wick (2014)/John.Wick.2014.1080p.BluRay.x265-QxR.mkv"}]}
    # each copy's size is the file list's, so the row ("radarr (6.2 GB)") and Delete this copy…'s "Frees" agree
    for c in dup["copies"]:
        f = next((r for r in files if isinstance(r, dict) and r.get("lib") == c["instance"]
                  and r.get("item") == c["item"] and r.get("file") == c["file"]), None)
        if f and isinstance(f.get("size"), (int, float)):
            c["gb"] = round(f["size"] / GB, 1)
        c["name"] = os.path.basename(c["path"])
    wj(os.path.join(sd, "storage-audit.json"), {"at": at(1, 3), "duplicates": [dup], "fs": {
        # what the arrs' Recycle Bins hold, said beside the space saved (Status, Upgrades, Space hogs, the week)
        "recycle_bins": {n: {"path": f"/data/recycle/{n}", "gb": g, "files": c, "oldest_days": 6}
                         for n, g, c in (("radarr", 212.4, 31), ("sonarr", 96.7, 74))},
        "untracked": [{"path": "/data/media/movies/Heat (1995)/Heat.1995.1080p.BluRay.x264-old.mkv",
                       "gb": 14.2, "instance": "radarr", "why": "second",
                       "kept": "Heat.1995.1080p.BluRay.x265-SEV.mkv",
                       "kept_files": ["/data/media/movies/Heat (1995)/Heat.1995.1080p.BluRay.x265-SEV.mkv"]},
                      {"path": "/data/media/movies/Night Harbor (1998)/Night.Harbor.1998.576p.DVDRip.mkv",
                       "gb": 2.1, "instance": "radarr", "why": "no-title"}],
        "not_linked": [{"path": "/data/media/tv/Dark (2017)/Season 03/Dark.S03E0%d.1080p.BluRay.x265-SEV.mkv" % e,
                        "gb": 0.9, "instance": "sonarr", "why_code": "mounts",
                        "why": T.HARDLINK_WHY["mounts"].format(dropped="/downloads", imported="/tv")}
                       for e in range(1, 5)] + [
            {"path": "/data/media/movies/Sicario (2015)/Sicario.2015.1080p.BluRay.DDP5.1.x265-SEV.mkv", "gb": 7.4,
             "instance": "radarr", "why_code": "copy_mode", "why": T.HARDLINK_WHY["copy_mode"]},
            {"path": "/data/media/movies/Arrival (2016)/Arrival.2016.1080p.BluRay.x265-SEV.mkv", "gb": 6.1,
             "instance": "radarr", "why_code": "usenet", "why": T.HARDLINK_WHY["usenet"]},
            {"path": "/data/media/tv/Severance (2022)/Season 01/Severance.S01E03.1080p.WEB.x265-Prof.mkv", "gb": 1.2,
             "instance": "sonarr", "why_code": "rewritten", "why": T.HARDLINK_WHY["rewritten"]}]}})


def write_fleet(sd):
    def matrix(n, **kw):
        # review 6 (F1-1): a scored 1080p profile has the min score an earlier Apply set (-1,000); a 4K one (Read
        # only) keeps Radarr/Sonarr's 0
        base = {"profile": "1080p", "cutoff": "Bluray-1080p", "upgrades": True, "min_score": -1000, "until_score": 5600,
                "min_upgrade": 100, "naming_codec": True, "naming_group": True, "downloadPropersAndRepacks": "doNotPrefer",
                "recycleBin set": True, "recycleBinCleanupDays": 3, "rssSyncInterval": 15,
                "minimumFreeSpaceWhenImporting": 10000, "copyUsingHardlinks": True, "roots": 1, "tags": 2}
        base.update(kw)
        return base

    def inst(n, ver, findings=(), health=(), **m):
        return {"app": APP[n], "version": ver, "ui": UI[n], "health": list(health), "findings": list(findings),
                "protected": n == "radarr-4k", "matrix": matrix(n, **m), "profiles": profiles(n)}
    insts = {
        "radarr": inst("radarr", "5.28.0.10274", [T.finding("info", "unused-tag", "tag 'old-import' is used by nothing",
                                                             "Delete it: Settings → Tags")]),
        "radarr-4k": inst("radarr-4k", "5.28.0.10274", profile="2160p", cutoff="Remux-2160p", until_score=10000,
                          min_score=0),
        "sonarr": inst("sonarr", "4.0.16.2944", cutoff="WEB 1080p"),
        "sonarr-4k": inst("sonarr-4k", "4.0.16.2944", profile="2160p", cutoff="WEB 2160p", until_score=10000,
                          min_score=0),
        "sonarr-anime": inst("sonarr-anime", "4.0.16.2944", [T.finding(
            "warn", "propers", "Propers and Repacks is 'Prefer and Upgrade' while a Repack/Proper format carries a "
                               "score: a proper can replace a better-ranked encode",
            "Settings → Media Management → Propers and Repacks: Do not Prefer")],
            downloadPropersAndRepacks="preferAndUpgrade", cutoff="WEB 1080p"),
    }
    ix = [("UsenetPrime", True, 0, 2410, 96), ("NZBVault", True, 0, 1980, 71), ("Orbit NZB", True, 14, 1630, 22),
          ("TorrentHub", True, 3, 2870, 38), ("OpenTracker", False, 0, 0, 0)]
    wj(os.path.join(sd, "fleet.json"), {
        "at": at(0, 1, 20), "instances": insts, "unreachable": [], "drift": [],
        "prowlarr": {"name": "prowlarr", "version": "2.1.5.5216", "ui": "http://192.168.1.10:9696", "health": [],
                     "findings": [], "indexer_health": {"days": 7, "rows": [
                         {"name": a, "id": k + 1, "enable": b, "priority": 25, "failed_queries": c, "queries": d,
                          "rss_queries": d // 3, "grabs": e, "flags": ["SLOW"] if a == "Orbit NZB" else [],
                          "avg_ms": {"UsenetPrime": 610, "NZBVault": 980, "Orbit NZB": 5230, "TorrentHub": 1740}.get(a),
                          "protocol": "torrent" if "Tracker" in a or "Torrent" in a else "usenet"}
                         for k, (a, b, c, d, e) in enumerate(ix)]},
                     "sync": [{"arr": "radarr", "state": "ok"},
                              {"arr": "sonarr", "state": "drift", "missing": ["NZBVault"], "extra": ["OldTracker"],
                               "local": ["Own NZB"], "priority": [{"name": "TorrentHub", "prowlarr": 25, "arr": 30}]},
                              {"arr": "sonarr-anime", "state": "no app"}, {"arr": "radarr-4k", "state": "ambiguous"}]},
        "download_clients": [
            {"kind": "sab", "client": "SABnzbd", "version": "4.5.3", "ok": True, "connection": "downloading", "queue": 3,
             "downloading": 1, "stalled": 0, "post_processing": 2, "free_gb": 1844.2},
            {"kind": "qbit", "client": "qBittorrent", "version": "5.1.2", "ok": True, "connection": "connected", "queue": 9,
             "downloading": 2, "stalled": 1, "post_processing": 0, "free_gb": 1844.2}],
        "coverage": [{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 0, "only_4k_titles": [], "only_hd": 20,
                      "only_hd_titles": ["Alien (1979)", "Arrival (2016)", "Drive (2011)"]}]})


DEMO_SCORED = 44             # formats scored in a profile an earlier Apply scored (the Apps check's "scored")


def scored_copies(q):
    """r6 checks: the profiles an earlier Apply scored (a library's 1080p and the copies it made of it) carry their
    format scores in the Apps check's read, as they do in the plan: Settings → Libraries then doesn't warn that a
    copy has no scores yet"""
    for p in q:
        if p["name"].startswith("1080p"):
            p["scored"] = DEMO_SCORED


def profiles(n):
    if APP[n] == "radarr":
        uhd = n.endswith("4k")
        q = [{"id": 1, "name": "2160p" if uhd else "1080p", "cutoff": "Remux-2160p" if uhd else "Bluray-1080p",
              "upgrades": True, "allowed": [["Remux-2160p", None], ["Bluray-2160p", None],
                                            ["WEB 2160p", ["WEBDL-2160p", "WEBRip-2160p"]]] if uhd else
              [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
              "min_score": 0 if uhd else -1000, "until_score": 10000 if uhd else 5600, "min_upgrade": 100,
              "language": "Original"}]
        if not uhd:
            # 1.0.8: one group of 720p and 1080p, so Profiles shows its "One rank for several resolutions" warning
            # review 6 (F1-1): its cutoff the next Apply sets (4,800 → 2,200, Organize's "after Apply" line);
            # once applied (the applied and big demos), the 2,200 Apply set
            applied = VARIANT.get("big") or VARIANT.get("state") == "applied"
            q.append(dict(q[0], id=2, name="1080p · Efficient", until_score=2200 if applied else 4800,
                          allowed=[["Bluray-1080p", None], ["WEB", ["WEBDL-1080p", "WEBRip-1080p", "WEBDL-720p"]]]))
        if n == "radarr":
            # review 6 (F1-9): the copies its config asks for (features.variants: Keep, Lossless), as an earlier
            # Apply made them (the language Any, a Keep copy's upgrades off), so Ranks' columns are profiles here
            q[1:1] = [dict(q[0], id=3, name="1080p · Keep", upgrades=False, language="Any"),
                      dict(q[0], id=4, name="1080p · Lossless", language="Any")]
            scored_copies(q)
        return {"quality": q, "delay": [{"id": 1, "order": 1, "tags": [], "preferred_protocol": "usenet",
                                         "usenet_delay": 0, "torrent_delay": 60, "enable_usenet": True,
                                         "enable_torrent": True, "bypass_if_highest_quality": True}],
                "release": []}
    uhd = n.endswith("4k")
    q = [{"id": 1, "name": "2160p" if uhd else "1080p", "cutoff": "WEB 2160p" if uhd else "WEB 1080p",
          "upgrades": True, "allowed": [["WEB 2160p", ["WEBDL-2160p", "WEBRip-2160p"]]] if uhd else
          [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
          "min_score": 0 if uhd else -1000, "until_score": 10000 if uhd else 5600, "min_upgrade": 100,
          "language": "Original"}]
    if n == "sonarr":
        # review 6 (F1-9): the copies its config asks for (features.variants: Keep, Efficient), as an earlier Apply
        # made them (a Keep copy's upgrades off, an Efficient copy's cutoff its own), the ones the plan's lines name
        q += [dict(q[0], id=2, name="1080p · Keep", upgrades=False),
              dict(q[0], id=3, name="1080p · Efficient", until_score=2200)]
        scored_copies(q)
    return {"quality": q,
            "delay": [{"id": 1, "order": 1, "tags": [], "preferred_protocol": "usenet", "usenet_delay": 0,
                       "torrent_delay": 120, "enable_usenet": True, "enable_torrent": True,
                       "bypass_if_highest_quality": True}],
            "release": [{"id": 3, "name": "No upscales", "enabled": True, "required": [],
                         "ignored": ["/\\bupscaled?\\b/i"], "tags": []}]}


def write_plex_check(sd):
    """plex-check's report, from the run the Jobs table shows (4 h ago, in step): Media servers reads the same run"""
    wj(os.path.join(sd, "plex-check.json"), {
        "at": at(0, 4), "counts": {"not_in_plex": 0, "unmatched": 0},
        "sections": [{"key": "1", "title": "Movies", "type": "movie", "roots": ["/data/media/movies"]},
                     {"key": "2", "title": "TV Shows", "type": "show", "roots": ["/data/media/tv"]},
                     {"key": "3", "title": "Home Videos", "type": "movie", "roots": ["/data/media/home"]}],
        "instances": {"radarr": {"files": 30, "missing": 0, "in_plex_roots": True, "roots": ["/data/media/movies"]},
                      "sonarr": {"files": 411, "missing": 0, "in_plex_roots": True, "roots": ["/data/media/tv"]}}})


def write_keep_fixed(sd):
    """Settings → Rules → Keep it fixed: the keep-fixed job's dry run (every switch off, as a new install has them)"""
    def row(sw, lib, i, name, b, a, state="would", why=""):
        return {"switch": sw, "library": lib, "id": i, "name": name, "before": b, "after": a, "state": state, "why": why}
    sw = {
        "reject_blocklisted": [row("reject_blocklisted", "radarr", 3, "TorrentHub (Prowlarr)", False, True),
                               row("reject_blocklisted", "sonarr", 5, "TorrentHub (Prowlarr)", False, True)],
        "prefer_torrent": [row("prefer_torrent", "radarr-4k", 1, "delay profile 1", "usenet", "torrent", "left",
                               "this library has a Usenet download client: preferring Usenet is a choice, left alone")],
        "indexer_priorities": [row("indexer_priorities", "Prowlarr", 3, "TorrentHub", 25, 20),
                               row("indexer_priorities", "Prowlarr", 4, "Orbit NZB", 20, 25)],
        "fake_4k_labels": [row("fake_4k_labels", "radarr-4k", 41, "Inception (2010): Inception.2010.2160p.WEB-DL.mkv",
                               "WEBDL-2160p", "WEBDL-1080p"),
                           row("fake_4k_labels", "radarr-4k", 57, "Arrival (2016): Arrival.2016.2160p.WEB-DL.mkv",
                               "WEBDL-2160p", "WEBDL-1080p")],
        "audio_language": []}
    states = ("would", "set", "left", "old", "over", "wait", "error")
    wj(os.path.join(sd, "keep-fixed-report.json"), {"at": at(0, 4)[:19], "apply": False, "switches": {
        k: {"on": False, "rows": v, "note": "", "stood_down": [],
            "counts": {s_: sum(1 for r in v if r["state"] == s_) for s_ in states}} for k, v in sw.items()}})


def write_scorecard(sd):
    ix = [("UsenetPrime", 214, 92, 0.6, 3.1, 71, {}, 10, None),
          ("NZBVault", 167, 88, 0.8, 4.4, 66, {"failed": 3}, 15, None),
          ("TorrentHub", 121, 74, 2.9, 19.5, 58, {"stalled": 9, "fake": 2}, 25, 20),
          ("Orbit NZB", 58, 61, 1.4, 7.8, 49, {"failed": 11}, 20, 30)]
    wj(os.path.join(sd, "scorecard.json"), {
        "at": at(0, 5)[:19], "days": 30, "grabs": sum(x[1] for x in ix),
        "indexers": [{"indexer": a, "grabs": b, "success": c, "median_h": d, "p90_h": e, "x265": f, "removed_by": g,
                      "priority": h, "suggest": i if i is not None else h,
                      **({"stalls": {"seeders": {"radarr": 1, "sonarr": 1}, "grabs": b, "removed": g["stalled"], "now": 2}}
                         if g.get("stalled") else {})} for a, b, c, d, e, f, g, h, i in ix],
        "stalls_from": {"at": at(0, 5)[:19], "removes": True, "client": "", "unread": []},
        "post_age": {"finished": 214, "worse_from": 1825, "rows": [
            {"from": 0, "grabs": 131, "failed": 3}, {"from": 365, "grabs": 52, "failed": 2},
            {"from": 1825, "grabs": 24, "failed": 7}, {"from": 3650, "grabs": 7, "failed": 3}]},
        "indexer_health": {"days": 7, "slow_ms": 4000, "fail_share": 0.25, "rows": [
            {"id": 1, "name": "UsenetPrime", "avg_ms": 610, "queries": 2410, "rss_queries": 803, "grabs": 96, "fail_share": 0.0,
             "flags": [], "enable": True},
            {"id": 2, "name": "NZBVault", "avg_ms": 980, "queries": 1980, "rss_queries": 660, "grabs": 71, "fail_share": 0.0,
             "flags": [], "enable": True},
            {"id": 3, "name": "TorrentHub", "avg_ms": 1740, "queries": 2870, "rss_queries": 956, "grabs": 38, "fail_share": 0.01,
             "flags": [], "enable": True, "cloudflare": [{"state": "cached", "host": "torrenthub.example", "left": "41 min"}]},
            {"id": 4, "name": "Orbit NZB", "avg_ms": 5230, "queries": 1630, "rss_queries": 543, "grabs": 22, "fail_share": 0.09,
             "flags": ["SLOW"], "enable": True},
            {"id": 5, "name": "OpenTracker", "avg_ms": None, "queries": 0, "rss_queries": 0, "grabs": 0, "fail_share": None,
             "flags": [], "enable": False}]},
        "lq_candidates": [{"group": "UnknownUploader", "why": "4 of 5 grabs removed as fake", "instances": ["radarr"]}],
        "groups": [{"group": g, "grabs": n, "success": ok, "median_h": h, "x265": x, "removed_by": rb}
                   for g, n, ok, h, x, rb in (("Prof", 96, 97, 0.7, 100, {}), ("SEV", 81, 95, 0.9, 100, {}),
                                              ("FLUX", 64, 91, 0.3, 0, {}), ("QxR", 39, 90, 1.8, 100, {"stalled": 2}),
                                              ("NTb", 33, 88, 0.4, 0, {}),
                                              ("UnknownUploader", 5, 20, 0.2, 0, {"fake": 4}))]})


def write_leaving_soon(sd):
    # the rule and the reason as arrtool's ls_judge writes them
    def row(mid, days_in, rule, reason, due=False):
        m = MOVIE[mid]
        entered = ts(days_in)
        return {"title": m[1], "year": m[2], "entered": entered, "deadline": entered + 14 * 86400, "reason": reason,
                "rule": rule, "due": due, "key": f"tmdb:{m[3]}", "id": mid}

    def srow(sid, days_in, rule, reason):
        s = SHOW[sid]
        entered = ts(days_in)
        return {"title": s[1], "year": s[2], "entered": entered, "deadline": entered + 14 * 86400, "reason": reason,
                "rule": rule, "due": False, "key": f"tvdb:{s[3]}", "id": sid}
    wm, npd = "watched_more_than_days", "never_played_added_more_than_days"
    budapest = row(30, 4, wm, "last played 812 d ago (rule: over 730 d)")
    wj(os.path.join(sd, T.LEAVING_SOON_REPORT), {"at": at(0, 8), "mode": "apply", "libraries": [
        {"instance": "radarr", "section": "Movies", "server": "plex", "in": [
            row(24, 12, wm, "last played 1102 d ago (rule: over 730 d)"),
            row(13, 9, npd, "not played in 365 d of history, added 790 d ago (rule: over 365 d)"),
            row(20, 7, "tag_schedules: kids-temp", "tagged kids-temp, added 212 d ago (tag schedule: over 30 d)"),
            budapest],
         "added": [budapest],
         "removed": [{"title": "Gladiator", "year": 2000, "why": "played 2 days ago"}], "waiting": [],
         "skipped": {"in Keep": 6, "played within 90 days": 11, "added under 180 days ago": 4}},
        {"instance": "sonarr", "section": "TV Shows", "server": "plex", "in": [
            srow(111, 6, "per season: never_played_added_more_than_days, watched_more_than_days",
                 "S1 not played, added 1460 d ago; S2 last played 790 d ago (rule: over 730 d / never played "
                 "over 365 d); the newest 2 episodes kept (S3)")], "added": [], "removed": [],
         "waiting": [], "skipped": {"played within 120 days": 8, "added under 365 days ago": 2}}]})
    jd = os.path.join(sd, "journals")
    os.makedirs(jd, exist_ok=True)
    with open(os.path.join(jd, f"leaving-soon-{NOW - datetime.timedelta(hours=8):%Y%m%d-%H%M%S}.jsonl"), "w") as fh:
        fh.write(json.dumps({"at": at(0, 8), "instance": "plex", "method": "PUT", "path": "/library/collections",
                             "phase": "ok", "what": "add The Grand Budapest Hotel to Leaving Soon"}) + "\n")


def demo_search_run_name():
    """the demo's upgrade search run journal: today 02:00 (a fixed name, so the layout check can open its confirm:
    /undo/search-run?journal=sweep-<today>-020000.jsonl)"""
    return f"sweep-{NOW:%Y%m%d}-020000.jsonl"


def write_search_run(sd):
    """an upgrade search run of two films, as its journal holds it: each search an attempt row then its ok row"""
    jd = os.path.join(sd, "journals")
    os.makedirs(jd, exist_ok=True)
    t0 = NOW.replace(hour=2, minute=0)
    with open(os.path.join(jd, demo_search_run_name()), "w") as fh:
        for i, m in enumerate(MOVIES[8:10]):
            when = (t0 + datetime.timedelta(minutes=3 * i)).isoformat(timespec="seconds")
            for phase in ("attempt", "ok"):
                fh.write(json.dumps({"at": when, "instance": "radarr", "method": "POST", "path": "/command",
                                     "body": {"name": "MoviesSearch", "movieIds": [m[0]]} if phase == "attempt"
                                     else None, "phase": phase, "target": f"radarr:{m[0]}:"}) + "\n")


def demo_search_undo(args, rest):
    """undo-search-run's dry run for the demo's run: one torrent that leaves with its files, one Usenet download that
    only leaves the queue, one already imported and one grabbed from RSS"""
    if "--apply" in rest:
        ids = (_opt(rest, "only-ids") or "").split(",")
        return _json_done(args, {"ok": True, "removed": [i for i in ids if i], "skipped": [], "errors": [],
                                 "journal": None})
    return _json_done(args, {"ok": True, "preview": {
        "journal": _opt(rest, "journal"), "searched": 2, "more": 0, "max": 25, "remove": [
            {"id": "radarr|demo1|files", "instance": "radarr", "title": "Dune",
             "release": "Dune.2021.1080p.BluRay.x265.10bit.AAC5.1-DEMO", "protocol": "torrent", "client": "qBittorrent",
             "from_client": True, "files": "the torrent and its downloaded files leave the download client"},
            {"id": "radarr|sabnzbd_nzo_demo2|queue", "instance": "radarr", "title": "Parasite",
             "release": "Parasite.2019.1080p.BluRay.DDP5.1.x265.10bit-DEMO", "protocol": "usenet",
             "client": "SABnzbd", "from_client": False,
             "files": "only Radarr/Sonarr's queue forgets it: the Usenet download and its files stay in the download "
                      "client"}],
        "imported": [{"instance": "radarr", "release": "Dune.2021.2160p.WEB-DL.DDP5.1.HDR.x265-DEMO", "why": ""}],
        "untied": [{"instance": "radarr", "release": "Parasite.2019.720p.WEB-DL.x265-DEMO",
                    "why": "grabbed from RSS, not from the run's search"}],
        "gone": [], "protected": [], "unread": []}})


def write_quality_run(sd, n=12):
    """a quality repair run three hours ago: n file writes, each an attempt row then its ok row, as the Activity log
    reads a real run (one folded line with its count; the run and its Undo at the top). Review 7 (17): n of radarr's
    own Bluray files, each a different film (the library holds 30, so the run can't change more files than that)"""
    t0 = NOW - datetime.timedelta(hours=3)
    jd = os.path.join(sd, "journals")
    os.makedirs(jd, exist_ok=True)
    path, key = T.QUALITY_EDITOR["radarr"]
    old = {"quality": {"id": 3, "name": "Remux-1080p"}, "revision": {"version": 1}}
    new = {"quality": {"id": 7, "name": "Bluray-1080p"}, "revision": {"version": 1}}
    with open(os.path.join(jd, f"quality-{t0:%Y%m%d-%H%M%S}.jsonl"), "w") as fh:
        mine = [r for r in ALL_FILES if r["lib"] == "radarr" and r["quality"] == "Bluray-1080p"][:n] or \
            [{"file": 1000 + m[0], "item": m[0], "title": m[1]} for m in MOVIES[:n]]
        for i, r in enumerate(mine):
            when = (t0 + datetime.timedelta(seconds=2 * i)).isoformat(timespec="seconds")
            body = {key: [r["file"]], "quality": new}
            for phase in ("attempt", "ok"):
                fh.write(json.dumps({"at": when, "instance": "radarr", "method": "PUT", "path": path, "body": body,
                                     "old": {"quality": old}, "phase": phase, "file": r["file"], "item": r["item"],
                                     "title": r["title"]}) + "\n")


def write_sweep(sd, files):
    """sweep-targets.csv and sweep-state.json (Status: progress meter, searches today) and sweep-history.jsonl"""
    targets = []
    for r in files:
        if r["codec"] == "x264" and (r["app"] == "radarr" or r["season"] and r["file"] % 100 == 1):
            targets.append({"instance": r["lib"], "app": r["app"], "id": r["item"], "title": r["title"],
                            "season": r["season"] or "", "gbh": "", "lane": "x264", "gain": "", "reason": "x264",
                            "skip": ""})
    extra = [{"instance": "sonarr", "app": "sonarr", "id": 900 + i, "title": f"t{i}", "season": 1, "gbh": "",
              "lane": "cf_score", "gain": "", "reason": "below cutoff", "skip": ""} for i in range(120)]
    targets += extra
    with open(os.path.join(sd, "sweep-targets.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["instance", "app", "id", "title", "season", "gbh", "lane", "gain", "reason",
                                           "skip", "cls"], restval="")
        w.writeheader()
        w.writerows(targets)
    state = {}
    for i, r in enumerate(targets):
        if i % 10 < 6:
            state[f"{r['instance']}:{r['id']}:{r['season']}"] = time.time() - (i % 29) * 86400 - 3600 * (i % 7)
    for i in range(23):
        state[f"sonarr:{950 + i}:1"] = time.time() - i * 3000
    wj(os.path.join(sd, "sweep-state.json"), state)
    hist = []
    for d in range(30):
        for k in range(rnd.randint(14, 30)):
            lib = rnd.choice(["radarr", "sonarr", "sonarr", "sonarr-anime"])
            pick = rnd.choice(MOVIES) if APP[lib] == "radarr" else rnd.choice(SERIES if lib == "sonarr" else ANIME)
            hist.append({"at": utc(d, k % 20, k * 2), "instance": lib, "app": APP[lib], "id": pick[0], "season": "",
                         "title": pick[1], "lane": "x264", "result": "grabbed" if rnd.random() < 0.18 else "searched"})
        if d in (4, 11, 19):        # the one check a static connection runs
            hist.append({"at": utc(d, 2), "wait": "31 downloads in the queues (limit 25)", "guard": "queue"})
    with open(os.path.join(sd, "sweep-history.jsonl"), "w") as fh:
        for h in sorted(hist, key=lambda h: h["at"]):
            fh.write(json.dumps(h) + "\n")
    write_search_results(sd, hist)


def write_search_results(sd, hist):
    """search-results.jsonl: how the searches ended, as many of each kind as the upgrade report counted, so the lists
    behind What the searches brought hold what the numbers say"""
    pick, rows = random.Random(124), []
    for lib, r in (T.read_json_quiet(os.path.join(sd, "upgrades.json")) or {}).get("instances", {}).items():
        want = [(lane, w) for lane, v in ((r.get("results") or {}).get("kinds") or {}).items()
                for w in T.RESULT_WORDS for _ in range(v[w])]
        pick.shuffle(want)
        mine = sorted((h for h in hist if h.get("instance") == lib and h.get("result")), key=lambda h: h["at"], reverse=True)
        for h, (lane, w) in zip(mine, want):
            x = {"at": h["at"], "instance": lib, "app": h["app"], "id": h["id"], "season": h["season"], "title": h["title"],
                 "lane": lane, "result": w}
            new = round(pick.uniform(1.8, 4.6), 2)
            if w in ("better", "other", "lost", "coming"):
                x["release"] = f"{dotted(h['title'])}.1080p.BluRay.x265-SEV"
            if w in ("better", "other"):
                x.update(files=1, gb=new)
                if lane != "missing":
                    x["gb_was"] = round(new * pick.uniform(1.4, 2.8), 2)
            if w == "lost" and pick.random() < 0.5:
                x["failed"] = 1
            if w == "unknown":
                x["why"] = "the library wasn't reached"
            rows.append(x)
    with open(os.path.join(sd, T.RESULTS_FILE), "w") as fh:
        fh.writelines(json.dumps(x) + "\n" for x in sorted(rows, key=lambda x: x["at"]))


JOB_RESULTS = {      # name: (hours ago, rc, seconds, summary)
    "verify": (10.5, 0, 74, "VERIFY PASSED"), "drift": (1.5, 0, 41, "no drift"),
    "fleet": (1.3, 0, 63, "FLEET: 5 libraries, 0 health errors, 1 warning"),
    "audit": (10, 0, 412, "AUDIT: 3 mis-scored files in 3 titles"),
    "groups-report": (9.5, 1, 22, "GROUPS REPORT: 2 new group(s): PixelForge, QuietStorm"),
    "queue-clean": (0.2, 0, 19, "QUEUE CLEAN: 6 flagged, 1 would be removed (reporting only)"),
    "upgrade-report": (2, 1, 35, "UPGRADE REPORT: 257 imports, 188 up, 1 down, 1 looping"),
    "import-check": (3, 0, 58, "IMPORT CHECK: 2 file(s) to look at"),
    "trash-watch": (30, 0, 12, "TRASH WATCH: matches"), "dict-watch": (30, 0, 9, "no differences"),
    "search-report": (5, 0, 14, "SEARCH REPORT: 768 searches, 119 grabs"),
    "hdr-audit": (26, 0, 88, "HDR AUDIT: no problems"), "group-audit": (26, 0, 140, "GROUP AUDIT: no problems"),
    "scorecard": (5, 0, 31, "SCORECARD: 560 grabs, 4 indexers"), "plex-check": (4, 0, 47, "PLEX CHECK: clean"),
    "storage-audit": (27, 1, 655, "STORAGE AUDIT: 1 duplicate, 2 untracked files"),
    "leaving-soon": (8, 0, 21, "LEAVING SOON: 5 in the collection, 1 added"),
    "plex-snapshot": (6, 0, 30, "done"), "watch-audit": (28, 0, 44, "WATCH AUDIT: no ideas"),
    "posters": (14, 0, 25, "done"),
    # 1.0.9's new checks, run already: the README's Status shows the install, not an update notice
    "usenet-audit": (7, 0, 6, "USENET AUDIT: 0 finding(s)"),
    "arr-settings": (12, 0, 9, "ARR SETTINGS: 0 change(s) since the last run"),
}


def write_service_state(svc):
    sd = svc.state_dir
    JOB_RESULTS.update({n: v[:3] + (report_summaries(sd).get(n, v[3]),) for n, v in JOB_RESULTS.items()})
    for n, (h, rc, sec, summ) in JOB_RESULTS.items():
        svc.jobs[n] = {"last": at(0, h), "rc": rc, "duration": sec, "summary": summ, "fails": 0}
    svc.next = {n: S.next_run(svc.job_spec(n), NOW, S.parse_iso(svc.jobs[n].get("last"))) for n in S.JOB_ORDER}
    wj(os.path.join(sd, "verified.json"), {"at": at(0, 10.5)})
    wj(os.path.join(sd, T.SPACE_PAUSE_STATE), {"paused": {
        "e" * 40: {"at": at(0, 1), "name": "The.Bear.S03.1080p.WEB.x265-SuccessfulCrab", "sent": True}},
        "last": {"at": at(0, 0, 10), "message": "holding 1 torrent: 72 GB free, starts them above 100 GB"}})
    wj(os.path.join(sd, T.SIGNALS_STATE), {"seen": {}, "last": {"at": at(0, 2), "applied": False, "rows": [
        {"hash": "f" * 40, "name": "Severance.S01.1080p.WEB.x265-Prof", "signal": "nohl", "tag": "noHL",
         "why": "no file of it has a link outside the torrent folders (no library hardlink)", "ready": True,
         "has": False, "count": 1},
        {"hash": "9" * 40, "name": "Old.Movie.1999.1080p.BluRay.x264-GRP", "signal": "dead", "tag": "dead",
         "why": "no seeders and no full copy among peers (stalledDL)", "ready": False, "has": False, "count": 2}]}})
    sw = svc.sweep
    sw.update(state="running", reason="", started=NOW - datetime.timedelta(hours=5))
    for i, (lib, t, res) in enumerate([("sonarr", "Better Call Saul 4", "grabbed Better.Call.Saul.S04.1080p.BluRay.x265-SEV"),
                                       ("radarr", "Knives Out", "searched"),
                                       ("sonarr", "Fargo 3", "nothing at the minimum rank"),
                                       ("radarr", "The Social Network", "grabbed The.Social.Network.2010.1080p.BluRay.x265-Prof"),
                                       ("sonarr-anime", "Cowboy Bebop 1", "searched")]):
        sw["searches"].append(f"{NOW - datetime.timedelta(minutes=15 * (5 - i)):%m-%d %H:%M} {res} [x264]: {lib} {t}")
    svc.save()


def guards():
    """the safety checks as the demo's static connection gives them: cache, mover and parity can't run here, the
    queue check does (what /search and Setup both say)"""
    why = ("static connection: this safety check can't run here (a free-space floor works with any connection: "
           "sweep.disk_guards in the config)")
    return [{"guard": g, "state": "n/a", "detail": why} for g in T.HOST_GUARDS] + \
        [{"guard": "queue", "state": "ok", "detail": "14 downloads in the queues (limit 25)"}]


SNOOZED_UNKNOWN = ("sonarr", 950)       # a series id the demo's arr doesn't have: its title page says not found
SNOOZED = [(101, 4), (102, 3), (105, 2), (107, 1), (108, 4), (SNOOZED_UNKNOWN[1], 1)]   # (series id, season)


def write_search_report(sd):
    """search-report.json, as the search-report job writes it: lanes today, snoozed titles, the give-up list"""
    t = time.time()
    # real series (the audit snapshot names them) and one id the last audit doesn't list (SNOOZED_UNKNOWN): the
    # page's wording for a title it can't name
    snoozed = [{"key": f"sonarr:{sid}:{sn}", "lane": "cf_score", "streak": 3 + i % 3, "next": t + (2 + i) * 86400,
                "near": [], "manual": False} for i, (sid, sn) in enumerate(SNOOZED)]
    # review 7 (17): not Edge of Tomorrow (Upgrades' back-and-forth title, with a story of its own)
    give = [{"key": "radarr:23:", "lane": "x264", "streak": 7, "next": t + 5 * 86400,
             "near": [["x264 below the lowest rank this profile takes", 9]], "manual": False}]
    wj(os.path.join(sd, "search-report.json"), {
        "at": at(0, 5), "lanes": {"x264": {"per_day": 20, "today": 14}, "cf_score": {"per_day": 10, "today": 8},
                                  "missing": {"per_day": 5, "today": 3}, "language": {"per_day": 2, "today": 1},
                                  "hdr": {"per_day": 0, "today": 0}, "badfile": {"per_day": 0, "today": 0}},
        "snoozed": snoozed, "give_up": give,
        "near_miss_reasons": [["below the lowest rank this profile takes", 31], ["too large for the profile", 6]], "budget": None,
        "fix_lanes": demo_fix_lanes()})


def demo_fix_lanes():
    """the search report's fix lanes (arrtool.fix_lane_report's shape): the language lane on (2 a day), the 4K HDR
    and broken-file lanes off, with what each would search and the files a search can't fix"""
    off = T.LANE_OFF_WORDS.format
    lang = {"per_day": 2, "targets": 2, "cant_n": 1, "rows": [
        {"instance": "radarr", "id": 10, "season": "", "title": "Parasite", "year": 2019, "episodes": 0,
         "reason": "its name carries Not original language (-10000): a right-language release scores 10000 more",
         "skip": ""},
        {"instance": "sonarr", "id": 103, "season": 2, "title": "Severance", "year": 2022, "episodes": 3,
         "reason": "its name carries Dual audio (extra language) (-3000): a right-language release scores 3000 more "
                   "(3 episode(s))", "skip": "searched in the last 30 days"}],
        "cant": [{"instance": "radarr", "id": 29, "season": "", "title": "Spirited Away", "year": 2001,
                  "file": "Spirited Away (2001) {tmdb-129} [Bluray-1080p x265 AAC 2.0]-Group.mkv", "file_id": 2029,
                  "reason": T.FIX_CANT["language"] + " (audio is fre; wanted Japanese or English)"}]}
    hdr = {"per_day": 0, "targets": 1, "cant_n": 0, "cant": [], "rows": [
        {"instance": "radarr", "id": 9, "season": "", "title": "Dune", "year": 2021, "episodes": 0,
         "reason": "Dolby Vision with no HDR10 fallback: wrong colors on players without DV; its profile scores a "
                   "clean HDR release +1600, this file's HDR formats -9000", "skip": off(lane="hdr")}]}
    bad = {"per_day": 0, "targets": 0, "cant_n": 1, "rows": [], "cant": [
        {"instance": "radarr", "id": 17, "season": "", "title": "Drive", "year": 2011,
         "file": "Drive (2011) {tmdb-64690} [WEBDL-1080p x265 EAC3 5.1]-Group.mkv", "file_id": 2017,
         "reason": T.FIX_CANT["badfile"] + " (no audio track)"}]}
    return {"language": lang, "hdr": hdr, "badfile": bad}


def report_summaries(sd):
    """the summary line each job's last run printed, worked out from the report files the demo wrote: Status, Tasks
    and the report pages then tell the same story"""
    rd = lambda n: T.read_json_quiet(os.path.join(sd, n))   # noqa: E731
    out = {}
    mm = rd("mismatches.json")["instances"]
    rows = [r for v in mm.values() for r in v["rows"]]
    out["audit"] = f"AUDIT: {len(rows)} mis-scored files in {len({(r['title'], r['season']) for r in rows})} titles"
    ic = rd("import-check.json")["instances"]
    out["import-check"] = f"IMPORT CHECK: {sum(len(v['rows']) for v in ic.values())} file(s) to look at"
    q = rd("queue-clean.json")
    out["queue-clean"] = (f"QUEUE CLEAN: {len(q['rows'])} flagged, {sum(1 for r in q['rows'] if r.get('act'))} would be "
                          "removed (reporting only)")
    g = rd("groups-report.json")
    out["groups-report"] = f"GROUPS REPORT: {len(g['new'])} new group(s): {', '.join(g['new'])}"
    up = rd("upgrades.json")["instances"].values()
    out["upgrade-report"] = (f"UPGRADE REPORT: {sum(v['imports'] for v in up)} imports, "
                             f"{sum(v['counts']['up'] for v in up)} up, {sum(v['counts']['down'] for v in up)} down, "
                             f"{sum(len(v['flagged']) for v in up)} looping")
    sr = rd("search-report.json")
    out["search-report"] = f"SEARCH REPORT: {len(sr['snoozed'])} snoozed, {len(sr['give_up'])} to give up on"
    sc = rd("scorecard.json")
    out["scorecard"] = f"SCORECARD: {sc['grabs']} grabs, {len(sc['indexers'])} indexers"
    ls = rd(T.LEAVING_SOON_REPORT)["libraries"]
    out["leaving-soon"] = (f"LEAVING SOON: {sum(len(x['in']) for x in ls)} in the collection, "
                           f"{sum(len(x['added']) for x in ls)} added")
    st = rd("storage-audit.json")
    out["storage-audit"] = (f"STORAGE AUDIT: {len(st['duplicates'])} duplicate, {len(st['fs']['untracked'])} untracked "
                            "folder")
    return out


# ------------------------------------------------------------------------------------------------ live lookups
def title_info(lib, item, why=False):
    res = _title_info(lib, item)
    if VARIANT["big"]:
        res = big_title_patch(res)
    if why:
        res["why_not"] = why_not_for(res)
    return res


def why_not_for(res, season=None):
    """the demo's read-only Why not answer for one title (the shape arrtool why-not --json gives), from the title's
    own files: an x264 file is an x264-lane target, a missing episode a missing-lane one, and an x265 file at the
    best tier its profile reaches is no target (arrtool's own note says why)"""
    best = 5200                                         # x265 Prof: the best rank the demo's 1080p profiles score
    series = res["app"] == "sonarr"
    files = [f for f in res.get("files") or [] if season is None or f.get("season") == season]
    eps = [e for e in res.get("episodes") or [] if season is None or e["season"] == season]
    targets, notes = [], []

    def target(lane, sn, reason, **kw):
        t = {"lane": lane, "season": sn if series else "", "reason": reason, "skip": "searched in the last 30 days",
             "queued": False, "streak": 3, "last_search": utc(2),
             # how each search ended (state/search-results.jsonl); the oldest is from before that was kept
             "history": [{"at": utc(75), "result": "searched", "release": None},
                         {"at": utc(40), "result": "searched", "release": None, "ended": {
                             "result": "lost", "failed": 1, "release": f"{dotted(res['title'])}.1080p.BluRay.x265-SEV"}},
                         {"at": utc(2), "result": "searched", "release": None, "ended": {"result": "nothing"}}],
             "near_miss": None,
             "plan": {"at": utc(0, 1), "position": 41, "eligible": 300}, "lane_today": 4, "lane_per_day": 20}
        t.update(kw)
        targets.append(t)
    for sn in sorted({f.get("season") for f in files}, key=lambda x: x or 0):
        fs = [f for f in files if f.get("season") == sn]
        where = f"season {sn}: " if series else ""
        if any(f.get("codec") == "x264" for f in fs):
            target("x264", sn, T.LANE_WHY["x264"], min_tier="t2")
            continue
        low = min((f.get("score") or 0) for f in fs)
        if low >= best:
            notes.append(f"{where}no x264 episodes; its lowest episode scores {low:,}, at or above the best tier its "
                         f"profile reaches ({best:,})" if series else
                         f"its file scores {low:,}, at or above the best tier its profile reaches ({best:,}): nothing to "
                         "upgrade to")
        else:
            target("cf_score", sn, f"lowest episode scores {low}, its profile reaches {best}" if series else
                   f"scores {low}, its profile reaches {best}", min_tier="t2")
    for sn in sorted({e["season"] for e in eps if not e["has_file"] and e["air"] <= NOW.date().isoformat()}):
        n = sum(1 for e in eps if e["season"] == sn and not e["has_file"] and e["air"] <= NOW.date().isoformat())
        target("missing", sn, f"{T.LANE_WHY['missing']} ({n} episode(s))", skip="", streak=0, last_search=None,
               history=[])
    if not files and not series:
        target("missing", "", T.LANE_WHY["missing"], skip="", streak=0, last_search=None, history=[])
    one = {"instance": res["instance"], "app": res["app"], "id": res["id"], "title": res["title"], "year": res["year"],
           "monitored": True, "mode": res.get("mode") or "tiered", "profile": res.get("profile"), "policy": "x265",
           "file": (files or [{}])[0].get("name") or "no file", "profile_best": best, "notes": notes,
           "targets": targets}
    one["verdict"] = T._why_verdict(one)
    return {"query": res["title"], "season": season, "errors": [], "unreachable": [], "titles": [one]}


def _title_info(lib, item):
    item = int(item)
    if lib == "sonarr" and item in SEASON_SHOWS:
        return season_show_info(item)
    if (lib, item) == SNOOZED_UNKNOWN or (VARIANT["big"] and lib in BIG_NEW and (lib, item) not in BIG_INDEX):
        # what title-info stops with for an id the arr doesn't have (answered from memory)
        raise RuntimeError(f"STOP: {lib}: no title with id {item} (HTTP 404 Not Found)")
    meta = BIG_INDEX.get((lib, item))
    sf = [r for r in ALL_FILES if r["lib"] == lib and r["item"] == item]
    if APP.get(lib) == "radarr":
        mid = item if lib == "radarr" else item - 500
        _, title, year, tmdb, rt = (0, meta["title"], meta["year"], meta["id"], meta["rt"]) if meta else \
            MOVIE.get(mid) or MISSING_MOVIES.get(mid) or MOVIE[1]
        files = []
        for r in sf:
            name = os.path.basename(r["path"])
            files.append({"id": r["file"], "name": name, "relative": name, "path": r["path"], "scene": name[:-4],
                          "season": None, "size": r["size"], "quality": r["quality"], "resolution": r["res"],
                          "codec": r["codec"], "video": r["video"], "hdr": r["hdr"], "audio": r["audio"],
                          "audio_langs": ["English"], "subs": ["English", "Spanish"],
                          "group": name.rsplit("-", 1)[-1][:-4], "score": r["score"],
                          "formats": [tier_format(name), "Audio surround"] if lib == "radarr" else
                          ["2160p", "DV HDR10", "TrueHD Atmos"]})
        hist = [{"date": at(0, 2, 40), "event": "downloadFolderImported", "release": files[0]["scene"] if files else "",
                 "quality": files[0]["quality"] if files else "", "score": files[0]["score"] if files else None},
                {"date": at(0, 3, 5), "event": "grabbed", "source": "Rss", "indexer": "Indexer A", "release": files[0]["scene"] if files else "",
                 "quality": files[0]["quality"] if files else "", "score": files[0]["score"] if files else None},
                {"date": at(13), "event": "downloadFolderImported",
                 "release": f"{dotted(title)}.{year}.1080p.BluRay.x264-CtrlHD", "quality": "Bluray-1080p",
                 # the x264 copy the file on disk replaced, scored as the arr scored that release
                 "score": demo_score(lib, f"{dotted(title)}.{year}.1080p.BluRay.x264-CtrlHD", rt * 0.11 * GB, 1800,
                                     release=True)}]
        return {"instance": lib, "app": "radarr", "id": item, "title": title, "year": year, "monitored": True,
                "status": "released", "path": os.path.dirname(sf[0]["path"]) if sf else "", "size": sum(r["size"] for r in sf),
                "slug": dotted(title).lower(), "tmdbId": tmdb, "tvdbId": None, "imdbId": None,
                "profile": "1080p" if lib == "radarr" else "2160p", "variant": "Standard", "cutoff": "Bluray-1080p", "cutoff_score": 5600,
                "upgrades": True, "mode": lib_mode(lib, "tiered" if lib == "radarr" else "protect"),
                "protected": lib_mode(lib, "protect" if lib == "radarr-4k" else "tiered") == "protect",
                "seasons": [], "files": files, "files_total": len(files), "history": hist}
    sid = item if lib != "sonarr-4k" else item - 600
    _, title, year, tvdb, seasons, eps, rt = (0, meta["title"], meta["year"], meta["id"], meta["seasons"], meta["eps"],
                                              meta["rt"]) if meta else SHOW.get(sid) or MISSING_SHOWS.get(sid) or SHOW[103]
    files, episodes = [], []
    by_ep = {}
    for r in sf:
        sn_, eps_ = S.file_episodes(os.path.basename(r["path"]))
        by_ep[(sn_, eps_[0])] = r
    for sn in range(1, seasons + 1):
        for ep in range(1, eps + 1):
            r = by_ep.get((sn, ep))
            name = SEVERANCE_EPS[(sn - 1) * 10 + ep - 1] if sid == 103 and (sn - 1) * 10 + ep - 1 < len(SEVERANCE_EPS) \
                else f"Episode {ep}"
            # the big demo's seasons a year apart, and an episode with a file never airs after today
            gap = 1 if VARIANT["big"] else 3
            air = (datetime.date(year, 2, 18)
                   + datetime.timedelta(days=7 * (ep - 1) + 365 * (sn - 1) * gap)).isoformat()
            if sid == 103 and sn == 2:
                air = (datetime.date(2025, 1, 17) + datetime.timedelta(days=7 * (ep - 1))).isoformat()
            has = r is not None and not (sid == 103 and sn == 1 and ep == 7)
            if VARIANT["big"] and has:
                air = min(air, NOW.date().isoformat())
            episodes.append({"id": sid * 1000 + sn * 100 + ep, "season": sn, "episode": ep, "title": name, "air": air,
                             "monitored": True, "has_file": has,
                             "cutoff_unmet": has and r["codec"] == "x264"})
            if has:
                nm = os.path.basename(r["path"])
                files.append({"id": r["file"], "name": nm, "relative": f"Season {sn:02d}/{nm}", "path": r["path"],
                              "scene": nm[:-4], "season": sn, "size": r["size"], "quality": r["quality"],
                              "resolution": r["res"], "codec": r["codec"], "video": r["video"], "hdr": r["hdr"],
                              "audio": r["audio"], "audio_langs": ["English"], "subs": ["English"],
                              "group": nm.rsplit("-", 1)[-1][:-4], "score": r["score"],
                              "formats": [tier_format(nm)]})
    season_rows = [{"season": sn, "monitored": True, "files": sum(1 for f in files if f["season"] == sn),
                    "episodes": eps, "size": sum(f["size"] for f in files if f["season"] == sn)}
                   for sn in range(1, seasons + 1)]
    # the releases' scores as the arr scored them (an episode, then last week's season pack)
    sev = demo_score(lib, f"{dotted(title)}.S02E07.1080p.BluRay.x265-SEV", rt * 0.014 * GB, 4700, release=True)
    pack = demo_score(lib, f"{dotted(title)}.S01.1080p.BluRay.x265-Prof", rt * 0.012 * GB * eps, 5200, release=True)
    hist = [{"date": at(0, 5), "event": "downloadFolderImported",
             "release": f"{dotted(title)}.S02E07.1080p.BluRay.x265-SEV", "quality": "Bluray-1080p",
             "score": sev},
            {"date": at(0, 5, 20), "event": "grabbed", "release": f"{dotted(title)}.S02E07.1080p.BluRay.x265-SEV",
             "source": "InteractiveSearch", "indexer": "Indexer B",
             "quality": "Bluray-1080p", "score": sev},
            {"date": at(9), "event": "downloadFolderImported", "release": f"{dotted(title)}.S01.1080p.BluRay.x265-Prof",
             "quality": "Bluray-1080p", "score": pack}]
    return {"instance": lib, "app": "sonarr", "id": item, "title": title, "year": year, "monitored": True,
            "status": "continuing", "path": f"/data/media/tv/{title} ({year})", "size": sum(f["size"] for f in files),
            "slug": dotted(title).lower(), "tmdbId": None, "tvdbId": tvdb, "imdbId": None, "profile": "1080p",
            "variant": "Standard", "cutoff": "WEB 1080p", "cutoff_score": 5600, "upgrades": True,
            "mode": lib_mode(lib, "tiered"),
            "protected": lib_mode(lib, "tiered") == "protect",
            "seasons": season_rows, "episodes": episodes, "files": files, "files_total": len(files), "history": hist}


def wanted(lib, page_n=1, sort="newest", fresh=False):
    if VARIANT["big"] and lib in ("radarr", "sonarr"):
        return big_wanted_answer(lib, page_n, sort)
    app = APP.get(lib, "radarr")
    cal = ([{"item": 112, "title": "Slow Horses", "season": 5, "episode": e, "ep_id": 112500 + e,
             "ep_title": f"Episode {e}", "date": at(-(7 * (e - 3) + 2))} for e in (3, 4)]
           if app == "sonarr" else [{"item": 18, "title": "Oppenheimer", "year": 2023, "date": at(-4)[:10],
                                     "kind": "digital"}])
    # the counts Trends' last point holds (write_history's cut and missing), so the two pages agree
    n_miss, n_cut = {"radarr": 2, "sonarr": 9}.get(lib, 0), {"radarr": 7, "sonarr": 46, "sonarr-anime": 3}.get(lib, 0)
    if app == "radarr":
        # review 7 (17): every missing title the count says (2), none of them a film the library has a file of
        miss = [{"item": m[0], "title": m[1], "year": m[2], "monitored": True, "has_file": False,
                 "date": f"{m[2]}-0{k + 3}-14", "kind": "digital"} for k, m in enumerate(MISSING_MOVIES.values())]
        cut = [{"item": 7, "title": "The Dark Knight", "year": 2008, "date": "2008-12-09", "have": "WEBDL-720p",
                "want": "Bluray-1080p"}]
    else:
        # a series library lists episodes (arrtool's own row): Severance S01E07, the episode its title page shows
        # without a file, and the library's first x264 episode for the cutoff
        miss = [T._wanted_row("sonarr", {"id": 103107, "seriesId": 103, "seasonNumber": 1, "episodeNumber": 7,
                                         "title": SEVERANCE_EPS[6], "monitored": True, "hasFile": False,
                                         "airDateUtc": "2022-04-01T02:00:00Z",
                                         "series": {"title": "Severance", "year": 2022}})]
        # review 7 (17): and the rest of the 9 the count says: a new show none of whose episodes is here yet
        _, nt, ny, _tv, _sn, n_eps, _rt = MISSING_SHOWS[113]
        miss += [T._wanted_row("sonarr", {"id": 113100 + e, "seriesId": 113, "seasonNumber": 1, "episodeNumber": e,
                                          "title": f"Episode {e}", "monitored": True, "hasFile": False,
                                          "airDateUtc": (datetime.date(ny, 3, 6) + datetime.timedelta(days=7 * (e - 1))
                                                         ).isoformat() + "T02:00:00Z",
                                          "series": {"title": nt, "year": ny}}) for e in range(1, n_eps + 1)]
        miss = miss if lib == "sonarr" else []
        cut = []
        mine = [r for r in ALL_FILES if r["lib"] == lib]
        r = next((r for r in mine if r["codec"] == "x264"), mine[0] if mine else None)
        if r:
            sn, eps = S.file_episodes(os.path.basename(r["path"]))
            sid = r["item"] if lib != "sonarr-4k" else r["item"] - 600
            _, title, year, _tvdb, _sn, _eps, _rt = SHOW.get(sid, SHOW[103])
            ep, sn = (eps[0] if eps else 1), sn or 1
            # the air date _title_info gives that episode
            air = datetime.date(year, 2, 18) + datetime.timedelta(days=7 * (ep - 1) + 365 * (sn - 1) * 3)
            cut = [T._wanted_row("sonarr", {"id": r["item"] * 1000 + sn * 100 + ep, "seriesId": r["item"],
                                            "seasonNumber": sn, "episodeNumber": ep, "title": f"Episode {ep}",
                                            "monitored": True, "hasFile": True,
                                            "airDateUtc": f"{air.isoformat()}T02:00:00Z",
                                            "series": {"title": title, "year": year}})]
            cut[0].update(have="HDTV-720p", want="Bluray-1080p")
    return {"instance": lib, "app": app, "page": page_n, "page_size": 50, "at": at(0, 0, 3), "errors": [],
            "missing": {"total": n_miss, "rows": miss if n_miss else []},
            "cutoff": {"total": n_cut, "rows": cut if n_cut else []},
            "calendar": cal, "collections": []}


def wanted_whole(lib, which):
    """the find box's list: every row the demo has of it"""
    d = wanted(lib)
    return {"instance": lib, "app": d["app"], "list": which, "at": d["at"], "total": len(d[which]["rows"]), "cut": False,
            "rows": d[which]["rows"]}


def now_playing(wait=False):
    return {"plex": True, "servers": [{"server": "Plex", "error": None}], "users": 2, "sessions": [
        {"title": "Severance", "kind": "episode", "season": 2, "episode": 7, "server": "Plex"},
        {"title": "Dune", "kind": "movie", "year": 2021, "server": "Plex"}]}


# ------------------------------------------------------------------------------------------------ build it
ALL_FILES = []


SIM_MEMO = {}       # (variant, state, plan file name) -> the day-one estimate --big made once in this process


def estimate(svc):
    """svc.compute_simulate(), as the plan job runs it. At --big's 12,000 files that takes about ten seconds, so a
    big build makes it once per process and later builds (the tests build several) reuse it; the default demo
    always computes its own (it takes a moment)"""
    if not VARIANT["big"]:
        return svc.compute_simulate()
    key = (VARIANT["unraid"], VARIANT["state"], os.path.basename((svc.plan_result or {}).get("file") or ""))
    if key not in SIM_MEMO:
        SIM_MEMO[key] = svc.compute_simulate()
        return SIM_MEMO[key]
    k = svc._simulate_key()
    svc.simulate_cache = (k, SIM_MEMO[key])
    wj(os.path.join(svc.state_dir, svc.SIMULATE_FILE), {"key": k, "estimate": SIM_MEMO[key]})
    return SIM_MEMO[key]


DEMO_PLAN_SCORE = re.compile(r"score '(.+)': (-?\d+) -> (-?\d+)\Z")


def demo_ladder_map(model, ops):
    """the setup wizard's formats-and-ladder map (/wizard?map=1) for one library's demo plan ops, made by arrtool's
    own ladder_map from the library the ops imply: the ladder applied before (each format under its old name where
    the plan renames it), the owner's own scored formats (foreign_scored) and the score changes the plan makes. A
    plan without it reads as made by an older version ("made before this page could read it")"""
    n = ops["instance"]
    R = T.Builder(model, n).build()
    renames = {u["old_name"]: (u.get("body") or {}).get("name") for u in ops["cf_update"]
               if u.get("old_name") and (u.get("body") or {}).get("name") not in (None, u["old_name"])}
    names = [old for old in renames] + [c for c in R["cfs"] if c not in renames.values()]
    names += [f["name"] for f in ops.get("foreign_scored") or [] if f.get("name") not in names]
    ids = {nm: i for i, nm in enumerate(names, 1)}
    cfs = [{"id": ids[nm], "name": nm} for nm in names]
    profs = list(dict.fromkeys([p for f in ops.get("foreign_scored") or [] for p, _ in f.get("profiles") or []]
                               + [u.get("name") for u in ops["profile_update"]])) or ["1080p"]
    moved = {}                                  # (profile, format) -> (now, after) from the plan's score lines
    for u in ops["profile_update"]:
        for ch in u.get("changes") or []:
            m = DEMO_PLAN_SCORE.match(str(ch))
            if m:
                moved[(u.get("name"), m.group(1))] = (int(m.group(2)), int(m.group(3)))
    scored, after_sc = [], {}
    for p in profs:
        own = {f["name"]: s for f in ops.get("foreign_scored") or [] for q, s in f.get("profiles") or [] if q == p}
        items, after = [], {}
        for nm in names:
            target = renames.get(nm, nm)
            now = own.get(nm, R["scores"].get(target, 0) or 0)
            now, aft = moved.get((p, target), (now, now))
            items.append({"name": nm, "score": now})
            after[target] = aft
        scored.append({"id": len(scored) + 1, "name": p, "formatItems": items})
        after_sc[p] = after
    by_name = {c["name"]: c["id"] for c in cfs}
    plan_ops = dict(ops, cf_update=[dict(u, id=by_name.get(u.get("old_name"))) for u in ops["cf_update"]],
                    cf_delete=[dict(c, id=by_name.get(c.get("name"))) for c in ops["cf_delete"]])
    return T.ladder_map(plan_ops, R, cfs, scored, after_sc, renames, {"keep": [], "off": [], "shape": []}, set(),
                        set(R["cfs"]) | set(R.get("managed_extra") or ()), set())


def demo_settings_ops(svc, plan):
    """review 4 (A1): the profile settings Profiles lists as differing (the Apps check's read against the config) go
    into the staged plan too, as `arrtool plan` puts them there: a quality profile's in its profile_update, a delay or
    release profile's as its own op. So Changes' Profiles and Other columns and the Profiles page count one set of
    changes, each in its own unit"""
    libs = svc.profiles_page().get("libraries") or []
    for n, (what, label, field, now, after) in S.profile_diffs(libs):
        v = plan["instances"].get(n)
        if not v:
            continue
        ops, line = v["ops"], f"{field}: {now} -> {after}"
        if what == "Quality profile":
            pu = next((u for u in ops["profile_update"] if u.get("name") == label), None)
            if pu is None:
                pu = {"name": label, "changes": []}
                ops["profile_update"].append(pu)
            pu["changes"].append(line)
            continue
        key = "delay_profiles" if what == "Delay profile" else "release_profiles"
        ent = next((d for d in ops.setdefault(key, []) if d.get("label", d.get("name")) == label), None)
        if ent is None:
            ent = ({"id": 1, "label": label, "body": {}, "changes": []} if key == "delay_profiles" else
                   {"id": 1, "name": label, "body": {}, "changes": []})
            ops[key].append(ent)
        ent["changes"].append(line)


def stage_changes(svc):
    """two staged edits and a plan for them, as the Changes page shows mid-review"""
    svc.stage({"kind": "move", "group": "PixelForge", "tier": "t2"})
    keys = sorted(svc.change_choices()["libraries"]["sonarr"])
    key = next((k for k in keys if "compact" in k), keys[0])
    svc.stage({"kind": "score", "instance": "sonarr", "key": key, "value": "800"})
    edits = svc.pending_edits()
    snap = os.path.join(svc.state_dir, "planned", f"{NOW:%Y%m%d-%H%M%S}")
    os.makedirs(snap, exist_ok=True)
    files = {}
    for n, src in svc.pending_files().items():
        shutil.copyfile(src, os.path.join(snap, n))
        files[n] = os.path.join(snap, n)

    def ops(n, app, mode, **kw):
        o = {"instance": n, "app": app, "mode": mode, "cf_create": [], "cf_update": [], "cf_delete": [],
             "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None, "mm_update": None,
             "moves": [], "notes": []}
        o.update(kw)
        return o
    upd = [{"old_name": "x264 Tier 2", "body": {"name": "x264 Tier 2"}, "why": "the group PixelForge joins it"}]
    # review 6 (F1-9): the scored profiles each library has (Profiles lists them): radarr's 1080p and its Keep,
    # Lossless and Efficient copies; sonarr's 1080p and its Keep and Efficient copies
    three = [["1080p", 0], ["1080p · Keep", 0], ["1080p · Lossless", 0], ["1080p · Efficient", 0]]
    son = [["1080p", 0], ["1080p · Keep", 0], ["1080p · Efficient", 0]]

    def sc(v, ps=None):
        return [[p, v] for p, _ in (ps or three)]

    def fs(name, profiles, kind, conds):
        return {"name": name, "profiles": profiles, "kept": False, "zeroed": False, "kind": kind, "conds": conds}
    # the six kinds a first-time owner meets: a container penalty, a remux bonus and block, a show-scoped group,
    # a resolution bonus, and an unscoped group ranking (the one Stop scoring is for)
    plan = {"instances": {
        "radarr": {"ops": ops("radarr", "radarr", "tiered", cf_update=upd + [
            {"old_name": "x265 Sev", "body": {"name": "x265 SEV"}},
            {"old_name": "x265 Tier 7 WEB (Driftline)", "body": {"name": "x265 Tier 7 WEB (DriftLine)"}}],
            # 1.1.10: whose formats these are: two of the owner's do the job of one of ours, so they go to 0 beside it
            whose={"ours": 58, "yours": 6, "again": [], "kept": [], "scored_4k": [], "untouched": [], "own": [],
                   "give": [], "taken": [],
                   "zero": [{"name": "WEB Tier 01", "ours": "x264 Tier 1", "scores": sc(1700)},
                            {"name": "LQ", "ours": "LQ groups (block)", "scores": sc(-10000)}],
                   "renamed": [["x265 Sev", "x265 SEV"],
                               ["x265 Tier 7 WEB (Driftline)", "x265 Tier 7 WEB (DriftLine)"]]},
            foreign_scored=[
                fs("MP4", sc(-500, three[:2]), "other", ["container mp4"]),
                fs("Legacy remux HD-1080p", sc(2150, three[:1]), "other",
                   ["quality modifier REMUX (required)", "resolution 1080p (required)"]),
                fs("Remux (block new)", sc(-2000, three[:1]), "other", ["quality modifier REMUX"]),
                fs("HD Bluray Tier 01", sc(1700), "groups", ["release group Lumenfall", "release group Northlight",
                                                             "release group Quietbay", "release group Tidewater"])])},
        "sonarr": {"ops": ops("sonarr", "sonarr", "tiered", cf_update=upd, profile_update=[
            {"name": p, "changes": ["score 'x265 Tier 8 compact (Edge2020, Vyndros)': 600 -> 800"]}
            for p, _ in son],
            foreign_scored=[
                fs("PMTP - Islanders", sc(2800, son), "scoped",
                   ["title matches Islanders (required)", "title matches PMTP (required)"]),
                fs("x265 (Harbor) - Islanders", sc(2000, son), "scoped",
                   ["title matches Islanders (required)", "codec x265 (required)", "release group Harbor (required)"]),
                fs("1080", sc(300, three[:1]), "other", ["resolution 1080p"])])},
        "sonarr-anime": {"ops": ops("sonarr-anime", "sonarr", "tiered", cf_update=upd)}}, "scored_deletes": [],
        # 1.1.1 A1: the main demo's plan demotes nothing (Apply stays one press); tests/test_demotions.py and
        # tests/test_apply_page.py show the FILES DEMOTED block and its red confirm
        "demotions": {"needed": False, "checked": True, "total": 0, "digest": "demo", "unchecked": [],
                      "instances": {}}}
    # made from the staged files, as `arrtool plan` records it: Changes then calls the plan current
    model = T.Model(data_path=S.IMAGE_TIERS, config_path=files.get("instances.json") or svc.config_path,
                    overlay_path=svc.overlay_path, moves_path=files.get("rank-moves.json") or svc.moves_path)
    insts = model.c["instances"]
    # the group move reaches every Managed library (--big has more than the three above); Read only ones get none
    for n, c in insts.items():
        if c.get("mode") == "tiered" and n not in plan["instances"]:
            plan["instances"][n] = {"ops": ops(n, c.get("app") or APP.get(n, "radarr"), "tiered",
                                               cf_update=[dict(u) for u in upd])}
    demo_settings_ops(svc, plan)
    for v in plan["instances"].values():
        v["ops"]["ladder_map"] = demo_ladder_map(model, v["ops"])
    plan["desired_hash"] = T.desired_hash(model)
    pf = os.path.join(svc.state_dir, "plans", f"plan-{NOW:%Y%m%d-%H%M%S}.json")
    wj(pf, plan)
    # the summary and the log are counted from the plan itself, so the log, the folds and the counts agree
    counts = {n: T.count_ops(v["ops"]) for n, v in plan["instances"].items()}
    total, touched = sum(counts.values()), sum(1 for k in counts.values() if k)
    changes = f"{total} change(s) planned across {touched} instance(s); 0 format delete(s)"
    svc.plan_result = {"at": at(0, 0, 4), "rc": 0, "file": pf, "pending": True, "edits": edits,
                       "config": files.get("instances.json") or svc.config_path,
                       "data": S.IMAGE_TIERS, "overlay": svc.overlay_path,
                       "moves": files.get("rank-moves.json") or svc.moves_path,
                       "promote": sorted(files), "confirm_deletes": False,
                       "summary": f"PLAN: {total} change(s) planned", "changes": changes}
    words = T.MODE_PAGE_WORDS
    read = ", ".join(n + ("" if c.get("mode") == "tiered" else f" ({words.get(c.get('mode'), c.get('mode'))})")
                     for n, c in insts.items())
    log = ["plan against the staged files (rank-moves.json, instances.json)", f"read {read}"]
    log += [T.describe(v["ops"]) for n, v in plan["instances"].items() if counts[n]]
    log += ["\nFORMAT DELETES: none", changes, f"plan file: {pf}"]
    with open(os.path.join(svc.state_dir, "logs", "plan.log"), "w") as fh:
        fh.write("\n".join(log) + "\n")
    estimate(svc)               # as the plan job does after a good plan: Changes only reads the estimate


def write_plan(svc, config, data, overlay, edits, moves=None):
    """Run plan in the demo: a plan file for the staged edits, as `arrtool plan` writes one (with the desired_hash of
    the files it was made from, so Changes calls it current), and its log -> (plan file, the lines plan prints)"""
    def ops(n, app, **kw):
        o = {"instance": n, "app": app, "mode": "tiered", "cf_create": [], "cf_update": [], "cf_delete": [],
             "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None, "mm_update": None,
             "moves": [], "notes": []}
        o.update(kw)
        return o
    model = T.Model(data_path=data, config_path=config, overlay_path=overlay, moves_path=moves)
    tiered = [n for n, c in model.c["instances"].items() if c.get("mode") == "tiered"]
    upd = [{"old_name": f"x264 {str(e.get('tier')).upper()}", "body": {"name": f"x264 {str(e.get('tier')).upper()}"},
            "why": f"the group {e.get('group')} joins it"} for e in edits if e.get("kind") == "move"]
    prof = {}
    for e in edits:
        if e.get("kind") == "score":
            prof.setdefault(e.get("instance"), []).append(
                {"name": "1080p", "changes": [f"score '{e.get('key')}' -> {e.get('value')}"]})
    plan = {"made": svc.clock().isoformat(), "tool": model.tool_info(), "desired_hash": T.desired_hash(model),
            "instances": {n: {"ops": ops(n, model.c["instances"][n]["app"], cf_update=list(upd),
                                         profile_update=prof.get(n, []))} for n in tiered}, "scored_deletes": [],
            "demotions": {"needed": False, "checked": True, "total": 0, "digest": "demo", "unchecked": [],
                          "instances": {}}}
    for v in plan["instances"].values():
        v["ops"]["ladder_map"] = demo_ladder_map(model, v["ops"])
    pf = os.path.join(svc.state_dir, "plans", f"plan-{svc.clock():%Y%m%d-%H%M%S}.json")
    wj(pf, plan)
    n = sum(len(v["ops"]["cf_update"]) + len(v["ops"]["profile_update"]) for v in plan["instances"].values())
    touched = sum(1 for v in plan["instances"].values() if v["ops"]["cf_update"] or v["ops"]["profile_update"])
    lines = ["plan against " + ("the staged files" if edits else "the live config") + " (demo: answered from memory)",
             "read " + ", ".join(model.c["instances"])]
    for k, v in plan["instances"].items():
        o = v["ops"]
        if o["cf_update"] or o["profile_update"]:
            lines += [f"===== {k} ({o['app']}, Managed)"]
            lines += [f"  UPDATE CF   '{u['old_name']}'  ({u['why']})" for u in o["cf_update"]]
            lines += [f"  PROFILE     '{u['name']}': {u['changes'][0]}" for u in o["profile_update"]]
    lines += ["FORMAT DELETES: none", f"plan file: {pf}",
              f"{n} change(s) planned across {touched} instance(s); 0 format delete(s)", f"PLAN: {n} change(s) planned"]
    return pf, lines


# ------------------------------------------------------------------------------------------------ hermetic
# Every place the page would start arrtool (the scheduler's runner, the buttons' act_runner, the lookups'
# explain_runner, the key test, Now playing, the regex sandbox) or open a connection (notifications, the release
# check) is answered here, from memory. The demo starts no process and opens no socket but its own server's.
DEMO = []          # the demo's Service, for the answers below
DEMO_TITLES = []   # (library, item, title) of the made-up titles, for Why not


def _cmd(args):
    """an arrtool argv -> (subcommand, its own arguments, {config, data, overlay}): the interpreter, arrtool.py and
    the file flags taken off"""
    a = list(args)
    if a and a[0] == sys.executable:
        a = a[1:]
    if a and str(a[0]).endswith("arrtool.py"):
        a = a[1:]
    flags = {}
    while len(a) >= 2 and a[0] in ("--config", "--data", "--overlay", "--rank-moves", "--secrets"):
        flags[a[0][2:]] = a[1]
        a = a[2:]
    return (a[0] if a else ""), a[1:], flags


def _opt(rest, name):
    return next((x.split("=", 1)[1] for x in rest if x.startswith(f"--{name}=")), None)


def _done(args, out, rc=0):
    return subprocess.CompletedProcess(args, rc, out + "\n", "")


def _json_done(args, d):
    return _done(args, "demo: answered from memory\n" + json.dumps(d))


class DemoProc:
    """the upgrade search's process as the page sees one: running, never a real child"""

    class _P:
        returncode = None
        pid = 0

        def terminate(self):
            self.returncode = -15

        kill = terminate

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

    def __init__(self):
        self.p = self._P()

    def poll(self):
        return self.p.returncode

    def snapshot(self):
        return []


class DemoRunner:
    """the scheduler's arrtool runs (plan, apply and its verify, a page restore or rename, Run now), from memory. A
    job's summary is the one the demo's reports agree with (JOB_RESULTS)."""

    def __init__(self, svc):
        self.svc = svc

    def run(self, name, args, log, should_abort=lambda: False):
        cmd, rest, fl = _cmd(args)
        log.write(f"\n===== {self.svc.clock():%Y-%m-%d %H:%M:%S} arrtool {cmd} (demo: answered from memory)\n")
        if cmd == "plan":
            _, lines = write_plan(self.svc, fl.get("config") or self.svc.config_path, fl.get("data") or S.IMAGE_TIERS,
                                  fl.get("overlay") or self.svc.overlay_path, self.svc.pending_edits(),
                                  fl.get("rank-moves"))
        elif cmd == "apply":
            lines = ["every change sent and read back (demo: nothing was sent)", "APPLY: done"]
        elif cmd == "verify":
            lines = ["VERIFY PASSED"]
        elif cmd == "restore":
            lines = ["  radarr: restored and checked (demo: nothing was sent)", "RESTORE: done"]
        elif cmd == "rename-plan":
            write_rename_plan(self.svc.state_dir, self.svc.cfg)
            lines = [f"rename plan: {os.path.join(self.svc.state_dir, 'rename-plan.json')}  (3 titles, monitored "
                     "first)", "RENAME PLAN: 3 titles"]
        elif cmd == "rename-apply":
            if "--set-format" in rest:
                write_rename_format(self.svc.state_dir)
            lines = ["renamed (demo: nothing was sent)", "RENAME: done"]
        else:
            lines = [JOB_RESULTS.get(name, (0, 0, 1, f"{cmd}: done (demo: answered from memory)"))[3]]
        log.write("\n".join(lines) + "\n")
        return 0, lines

    def spawn(self, args, log, on_line):
        log.write(f"\n===== {self.svc.clock():%Y-%m-%d %H:%M:%S} upgrade search (demo: no process)\n")
        return DemoProc()


def write_rename_format(sd):
    """rename-format.json as `arrtool rename-apply --set-format --apply` keeps it: each library's naming hash (the
    plan's own) and the format it replaced"""
    rp = T.read_json_quiet(os.path.join(sd, "rename-plan.json")) or {}
    wj(os.path.join(sd, T.RENAME_FORMAT), {
        n: {"hash": (rp.get("hash") or {}).get(n), "at": at(0),
            "old": {k: v[0] for k, v in d.items() if isinstance(v, list) and isinstance(v[0], str)}}
        for n, d in (rp.get("naming") or {}).items() if d})


def write_rename_plan(sd, cfg=None):
    """rename-plan.json as `arrtool rename-plan` writes it: the naming formats that lack codec and group, and the
    mis-scored titles (mismatches.json's three), monitored first; the libraries it covered (each one's naming hash)
    and the ones it left out, with why"""
    old_m = "{Movie CleanTitle} {(Release Year)} {Quality Full}"
    new_m = ("{Movie CleanTitle} {(Release Year)} {edition-{Edition Tags}} {[Custom Formats]}{[Quality Full]}"
             "{[MediaInfo 3D]}{[MediaInfo VideoDynamicRangeType]}{[Mediainfo AudioCodec}{ Mediainfo AudioChannels]}"
             "{[Mediainfo VideoCodec]}{-Release Group}")
    old_e = "{Series Title} - S{season:00}E{episode:00} - {Episode Title} {Quality Full}"
    new_e = ("{Series TitleYear} - S{season:00}E{episode:00} - {Episode CleanTitle} {[Custom Formats]}"
             "{[Quality Full]}{[MediaInfo VideoDynamicRangeType]}{[Mediainfo AudioCodec}{ Mediainfo AudioChannels]}"
             "{[MediaInfo VideoCodec]}{-Release Group}")
    wj(os.path.join(sd, "rename-plan.json"), {
        "made": at(0), "folders": {},
        "naming": {"radarr": {"standardMovieFormat": [old_m, new_m]},
                   "sonarr": {"standardEpisodeFormat": [old_e, new_e]}},
        "affected": [], "libraries": ["radarr", "sonarr"],
        "hash": {"radarr": hashlib.sha256(new_m.encode()).hexdigest()[:16],
                 "sonarr": hashlib.sha256(new_e.encode()).hexdigest()[:16]},
        "skipped": {n: "read_only" if c.get("mode") == "protect" and not c.get("rename") else "not_primary"
                    for n, c in sorted(((cfg or {}).get("instances") or {}).items())
                    if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr") and n not in ("radarr", "sonarr")},
        "order": [{"instance": "sonarr", "id": 101, "title": "Breaking Bad", "monitored": True},
                  {"instance": "sonarr", "id": 108, "title": "Fargo", "monitored": True},
                  {"instance": "radarr", "id": 12, "title": "Gladiator", "monitored": True}]})


# the title each queue row's download is for (import-as says it in its plan)
DOWNLOAD_TITLES = {"4C2E9A71B0D35F68E1A2": "Arrival (2016)", "SABnzbd_nzo_k2v9q1": "Prisoners (2013)"}


def demo_rename_rows(inst, item, season=None):
    """the arr's rename preview for one title (a season of a series), from the title's own files: each file's name
    now, and the name the naming format gives it (title, year, quality, codec, group). Gladiator's one file when
    the title can't be looked up"""
    try:
        res = title_info(inst, int(item))
    except (TypeError, ValueError, RuntimeError, KeyError):
        res = None
    # Gladiator is the Mis-scored row's x265 file whose name lacks x265 (its name as Mis-scored files shows it): its
    # rename gives it [x265] (R15)
    if not res or not res.get("files") or (inst == "radarr" and str(item) == "12"):
        return [{"file": (res or {}).get("files", [{}])[0].get("id", 1012) if (res or {}).get("files") else 1012, "old": "Gladiator.2000.Extended.1080p.BluRay.10bit-TAoE.mkv",
                 "new": "Gladiator (2000) {edition-Extended} [Bluray-1080p][10bit][x265]-TAoE.mkv"}]
    eps = {}
    for e in res.get("episodes") or []:
        eps.setdefault((e["season"], e["episode"]), e["title"])
    rows = []
    for f in res["files"]:
        if season not in (None, "") and str(f.get("season")) != str(season):
            continue
        name = f["name"]
        ext = name.rsplit(".", 1)[-1] if "." in name else "mkv"
        tags = f"[{f.get('quality') or 'Bluray-1080p'}][{f.get('codec') or 'x265'}]-{f.get('group') or 'NOGRP'}"
        if res["app"] == "radarr":
            new = f"{res['title']} ({res['year']}) {tags}.{ext}"
        else:
            sn, epn = S.file_episodes(name)
            ep = epn[0] if epn else 1
            sn = sn if sn is not None else f.get("season") or 1
            new = (f"Season {int(sn):02d}/{res['title']} ({res['year']}) - S{int(sn):02d}E{int(ep):02d} - "
                   f"{eps.get((sn, ep), f'Episode {ep}')} {tags}.{ext}")
        if new.rsplit("/", 1)[-1] != name:
            rows.append({"file": f["id"], "old": f.get("relative") or name, "new": new})
    return rows[:T.SAFE_RENAME_MAX]


def demo_preview(do, rest):
    """act --preview for one button: the shape arrtool prints, with made-up rows"""
    inst = _opt(rest, "instance") or "radarr"
    if do == "rename":
        return {"files": demo_rename_rows(inst, _opt(rest, "item"), _opt(rest, "season"))}
    if do == "force-import":
        return {"target": "Arrival (2016)", "files": [{"file": "Arrival.2016.1080p.BluRay.x265-SEV.mkv",
                                                       "quality": "Bluray-1080p", "size": int(5.4 * GB),
                                                       "blocked": "Sample"}], "left_out": []}
    if do == "unblock":
        return {"release": "Alien.1979.Directors.Cut.1080p.BluRay.x264-UnknownUploader", "date": at(3),
                "message": "removed as fake by queue-clean", "indexer": "TorrentHub", "protocol": "torrent"}
    if do in ("plex-fix-date", "ms-fix-date"):
        return {"title": _opt(rest, "title") or "Arrival", "section": "Movies", "instance": inst,
                "old": at(0, 3)[:10], "upgraded": at(0, 3)[:10], "new": at(400)[:10], "source": "first import"}
    if do == "add-title":
        return {"app": APP.get(inst, "radarr"), "profiles": ["1080p"],
                "matches": [{"key": "tmdb:949", "title": "Heat", "year": 1995, "in_library": False,
                             "overview": "A made-up overview (the demo asks no arr)."}]}
    if do in T.CLIENT_ACTIONS:
        return {"quarantine": None, "rows": [{"name": "Prisoners.2013.1080p.BluRay.x265.10bit-PixelForge", "ok": True,
                                              "size": int(6.1 * GB), "why": "seeded 31 days, ratio 2.4", "links": 1}]}
    if do == "queue-remove":
        # arrtool's dry run of one Remove…: every third download is a cross-seed, so its confirm says it stays
        kept = int(_opt(rest, "queue") or 0) % 3 == 0
        return {"protocol": "torrent", "release": _opt(rest, "title") or "Heat", "client": "qBittorrent",
                "keep": "cross-seeded: Heat.1995.1080p.BluRay.x265-PixelForge uses the same files" if kept else None,
                "from_client": not kept, "blocklist": "--blocklist" in rest and not kept, "not_blocklisted":
                "not blocklisted (Radarr/Sonarr's Remove Failed would delete it from the client)"
                if kept and "--blocklist" in rest else None}
    if do == "prowlarr-sync":
        # arrtool's own preview: Sync tests nothing, so it lists no indexers
        return {"title": "Sync Prowlarr's indexers to its apps now?", "rows": [],
                "note": "Prowlarr runs its own Sync App Indexers task (as Settings → Apps → Sync App Indexers): every "
                        "app gets the indexers its tags and categories say. No setting here changes."}
    if do == "indexer-delete":
        # arrtool's preview for the row's own indexer (its Prowlarr id is its place in BIG_INDEXERS)
        try:
            ix = BIG_INDEXERS[int(_opt(rest, "target") or 0) - 1]
        except (ValueError, IndexError):
            ix = (BIG_NODEF[0], "usenet", False)
        nm, impl = ix[0], "Newznab" if ix[1] == "usenet" else "Torznab"
        return {"title": f"Delete {nm} from Prowlarr?", "danger": True,
                "rows": [{"name": nm, "setting": "indexer", "after": "deleted",
                          "before": f"{impl}, {'enabled' if ix[2] else 'disabled'}, no definition"}],
                "note": "Prowlarr deletes this indexer and its settings."}
    if do in T.FIX_RUN_ACTIONS:
        return {"title": "Test every enabled indexer in Prowlarr now?",
                "rows": [{"name": "TorrentHub", "setting": "test", "before": "", "after": "tested now"},
                         {"name": "Orbit NZB", "setting": "test", "before": "", "after": "tested now"}]}
    if do in T.FIX_FIELD_ACTIONS:
        # the real preview's shape (arrtool's act --preview): the setting in the arr's words, now -> after
        _app, field, value, _ok, words = T.FIX_FIELD_ACTIONS[do]
        before = {"mm-propers": "preferAndUpgrade", "mm-episode-title": "always", "delay-protocol": "usenet",
                  "indexer-disable": True, "indexer-priority": 25, "indexer-reject-blocklisted": False,
                  "prowlarr-app-reject": False}.get(do)
        back = _opt(rest, "value")
        if back:
            # an Undo (or Prefer Usenet): the value the form names, as arrtool reads it, from the fix's own value
            back = {"true": True, "false": False}.get(back, int(back) if back.isdigit() else back)
            before, value = ("torrent" if back == "usenet" else "usenet") if do == "delay-protocol" else value, back
        # Reject Blocklisted Torrent Hashes is a torrent indexer's setting: a torrent indexer, never a Usenet one
        name = ("Media management" if do.startswith("mm-") else "delay profile 1" if do == "delay-protocol" else
                "TorrentHub" if do == "indexer-reject-blocklisted" else
                f"{inst} (Settings → Apps)" if do == "prowlarr-app-reject" else "Orbit NZB")
        where = "Prowlarr" if do in T.FIX_PROWLARR_ACTIONS + ("prowlarr-app-reject",) else inst
        return {"title": f"Change {words} in {where}?", "field": field,
                "rows": [{"id": 1, "name": name, "setting": words, "before": before, "after": value}],
                "note": "Only this setting changes; everything else stays as the app has it."}
    return {"title": do.replace("-", " ").capitalize(), "note": "Made-up rows: this is the demo.",
            "rows": [{"name": "Orbit NZB", "setting": do.split("-")[-1], "before": 20, "after": 30}]}


def demo_act(args, timeout=None, stdin=None):
    """the buttons' arrtool runs (act, import-as, restore, queue-clean, ls-delete, undo...): previews and results"""
    cmd, rest, _ = _cmd(args)
    if cmd == "act":
        do = _opt(rest, "do") or ""
        if "--preview" in rest:
            return _json_done(args, {"ok": True, "preview": demo_preview(do, rest)})
        if do in ("releases", "episode-releases"):
            return _json_done(args, {"ok": True, "releases": [], "message": "no releases: the demo asks no indexer"})
        return _json_done(args, {"ok": True, "message": f"{do}: done (demo: nothing was sent)"})
    if cmd == "import-as":
        what = DOWNLOAD_TITLES.get(_opt(rest, "download"), "Prisoners (2013)")
        name = what.replace(" (", ".").replace(")", "")
        return _done(args, "imported 1 file (demo: nothing was sent)" if "--apply" in rest else
                     f"  IMPORT {name}.1080p.BluRay.x265-SEV.mkv (5.4 GB, Bluray-1080p) -> {what}\n"
                     f"  REPLACES {name}.720p.WEB-DL.x264-OLD.mkv (3.1 GB, WEBDL-720p)\n"
                     "  The library has this file now, and Radarr/Sonarr deletes it first.\n  RECYCLE BIN /data/recycle\n\n"
                     f"1 file(s) would be imported as {what}. Check the title, then add --apply.\n"
                     "KEY 0123456789abcdef (1 in, 1 replaced)")
    if cmd == "mover-pause":
        # its dry run (the turn-on confirm's "What it would do now"), as arrtool prints it
        return _done(args, "mover-pause: off; mover idle; schedule daily at 03:40, next "
                           f"{(NOW + datetime.timedelta(days=1)):%a} 03:40; 0 torrents held\n"
                           "would stop 3 seeding torrents on the cache before the mover at 03:40\n"
                           "  Dune.Part.Two.2024.2160p.UHD.BluRay.x265-DEMO\n"
                           "  Severance.S02E04.1080p.ATVP.WEB-DL.DDP5.1.H.264-DEMO\n"
                           "  The.Bear.S03.1080p.DSNP.WEB-DL.DDP5.1.H.264-DEMO")
    if cmd == "fix-resolution-label":
        return demo_res_label(args, rest)
    if cmd == "repair-quality" and "--page" in rest and "--undo" not in rest:
        return demo_repair_quality(args, rest)
    if cmd == "legacy-relabel":
        return demo_legacy_relabel(args, rest)
    if cmd == "relabel-replace":
        return demo_replace_label(args, rest)
    if cmd == "undo-search-run":
        return demo_search_undo(args, rest)
    if cmd == "restore":
        inst = rest[rest.index("--only") + 1] if "--only" in rest[:-1] else "radarr"
        return _done(args, f"\n===== {inst}: 2 custom-format change(s) to restore; profiles, size floors, naming, "
                           f"settings, delay/release profiles\n  {T.RESTORE_LIST_HEAD}\n"
                           "    - custom format 'x265 Tier 2': removes group NEWGRP\n"
                           "    - custom format 'Large x264': made again\n"
                           "    - quality profile 'HD-1080p': Minimum custom format score: 100 -> 0\n"
                           "    - quality profile 'HD-1080p': score of 'x265 Tier 2': 4200 -> 3900\n"
                           "    - naming: Rename movies: off -> on\n"
                           "  12 titles go back to the profile they had then\n\n"
                           "dry run (add --apply). Variant profiles created after the backup are left in place, "
                           "unused. (demo: answered from memory)")
    return _json_done(args, {"ok": True, "rows": [], "more": 0, "safety_stop": [], "summary": ["nothing to do (demo)"],
                             "preview": {"rows": []}, "message": f"{cmd}: nothing to do (demo: nothing was sent)"})


def _demo_norm(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text).lower()).split())


def _demo_holds(release, lib):
    """does the demo library hold the title a release name is for (its name, year left out, starts the release)?"""
    rel = _demo_norm(release) + " "
    return any(lb == lib and rel.startswith(_demo_norm(re.sub(r"\s*\(\d{4}\)\s*$", "", t)) + " ")
               for lb, _i, t in DEMO_TITLES)


def _demo_your_file(app, live):
    """1.2.5: the real explain_file over a made-up file: an x264 one of the same quality, under the profile's goal"""
    q = {"quality": {"id": 7, "name": "Bluray-1080p"}, "revision": {"version": 1, "real": 0}}
    prof = {"id": 1, "upgradeAllowed": True, "cutoff": 7, "minFormatScore": 0, "cutoffFormatScore": 5200, "minUpgradeFormatScore": 1,
            "items": [{"quality": q["quality"], "allowed": True}]}

    class Cli:
        def get(self, path):
            return [prof] if path == "/qualityprofile" else ep if path.startswith("/episode?") else [
                {"id": 70, "quality": q, "customFormatScore": 1895}]
    ep = [{"id": 5, "seriesId": 1, "episodeFileId": 70}]
    who = {"movie": {"id": 1, "qualityProfileId": 1, "hasFile": True}} if app == "radarr" else {
        "series": {"id": 1, "qualityProfileId": 1}, "episodes": ep}
    return T.explain_file(Cli(), app, dict(who, customFormatScore=live["score"], **{
        "parsedMovieInfo" if app == "radarr" else "parsedEpisodeInfo": {"quality": q}}))


def demo_explain(args):
    """the read-only lookups: explain (this tool's own formats, worked out here), why-not, title-info, wanted..."""
    cmd, rest, _ = _cmd(args)
    if cmd == "explain":
        titles = [x.split("=", 1)[1] for x in rest if x.startswith("--title=")]
        only = rest[rest.index("--only") + 1:rest.index("--only") + 2] if "--only" in rest else None
        res = T.bench_titles(DEMO[0].load_model(), titles, only)
        app = rest[rest.index("--app") + 1] if "--app" in rest[:-1] else None
        for one in res:                 # --app: only that app's libraries, as arrtool's own lib_skipped does
            one["instances"] = [r for r in one["instances"] if not app or r.get("app") == app]
        if "--offline" not in rest:
            # asked the arr: the real explain's shape, with the demo arr agreeing with this tool's own formats. --big:
            # the arr scores a name only for a title it holds (1.F52), and that library comes first (5.F11)
            for one in res:
                for r in one["instances"]:
                    e = r["expected"]
                    held = _demo_holds(one["title"], r["instance"]) if VARIANT["big"] else True
                    r.update(parsed_group=one["title"].rsplit("-", 1)[-1] if "-" in one["title"] else "",
                             live={"formats": list(e["formats"]), "score": e["score"] if held else 0,
                                   "matched_title": held}, mismatch=[])
                    if held and len(res) == 1:
                        r["file"] = _demo_your_file(r["app"], r["live"])
                    if e.get("tier") == "(no rank)":
                        e["tier"] = ""
                one["instances"].sort(key=lambda r: not r["live"]["matched_title"])
        return _done(args, json.dumps(res[0] if len(res) == 1 else {"results": res, "fixtures": []}))
    if cmd == "why-not":
        t = (_opt(rest, "title") or "").lower()
        hit = next(((lib, item) for lib, item, tt in DEMO_TITLES if tt.lower() == t), ("radarr", 5))
        sn = _opt(rest, "season") or (rest[rest.index("--season") + 1] if "--season" in rest[:-1] else None)
        return _done(args, json.dumps(why_not_for(_title_info(*hit), int(sn) if sn and sn.isdigit() else None)))
    if cmd == "title-info":
        return _done(args, json.dumps(title_info(_opt(rest, "instance"), _opt(rest, "item"), "--why-not" in rest)))
    if cmd == "wanted":
        return _done(args, json.dumps(wanted(_opt(rest, "instance"), int(_opt(rest, "page") or 1))))
    if cmd == "leaving-soon":
        return _done(args, "it stays out of Leaving Soon: played 12 days ago (demo: answered from memory)")
    if cmd == "profile-usage":
        # the setup wizard's profiles step: each library's profiles and how many titles use each, worked out by
        # arrtool's own profile_usage_rows from the demo's profiles and titles (5.7)
        names = [x for x in (_opt(rest, "names") or (rest[rest.index("--names") + 1] if "--names" in rest else ""))
                 .split(",") if x]
        libs = {}
        for n in names:
            if n not in APP:
                libs[n] = {"app": None, "profiles": [], "error": "not found: not in the config with an address and "
                                                                  "key, and not found by discovery"}
                continue
            items = [{"id": i, "qualityProfileId": 1} for (lb, i) in {(r["lib"], r["item"]) for r in ALL_FILES}
                     if lb == n]
            profs = [{"id": p["id"], "name": p["name"], "formatItems": [
                {"name": f, "score": sc} for f, sc in (("x265 Prof", 5200), ("x265 SEV", 4700), ("x264 Tier 1", 1800))]}
                for p in profiles(n)["quality"]]
            libs[n] = {"app": APP[n], "profiles": T.profile_usage_rows(profs, items), "error": None}
        return _done(args, json.dumps({"at": at(0), "libraries": libs}))
    if cmd == "discover" and VARIANT["big"]:
        # Settings → Libraries → Find libraries (3.F30): every library already added, one Radarr not added yet, and
        # the apps that are never libraries (the Lidarr, the Prowlarr, the archived Readarr copy), each listed apart
        rows = [{"name": n, "app": APP.get(n), "version": BIG_VERSIONS.get(APP.get(n)), "address": u, "answering": True,
                 "error": None, "configured": True, "archived": False, "duplicate_of": None, "same_address": [],
                 "holyarrs": False} for n, u in sorted(UI.items()) if n in APP]
        rows += [{"name": "radarr-concerts", "app": "radarr", "version": BIG_VERSIONS["radarr"],
                  "address": "http://192.168.1.10:7890", "answering": True, "error": None, "configured": False,
                  "archived": False, "duplicate_of": None, "same_address": [], "holyarrs": False},
                 {"name": "lidarr", "app": "lidarr", "version": BIG_VERSIONS["lidarr"],
                  "address": "http://192.168.1.10:8686", "answering": True, "error": None, "configured": False,
                  "archived": False, "duplicate_of": None, "same_address": [], "holyarrs": False},
                 {"name": "prowlarr", "app": "prowlarr", "version": BIG_VERSIONS["prowlarr"],
                  "address": "http://192.168.1.10:9696", "answering": True, "error": None, "configured": False,
                  "archived": False, "duplicate_of": None, "same_address": [], "holyarrs": False},
                 {"name": BIG_ARCHIVE, "app": "readarr", "version": None, "address": "http://192.168.1.10:8787",
                  "answering": False, "error": "connection refused", "configured": False, "archived": True,
                  "duplicate_of": None, "same_address": [], "holyarrs": False}]
        return _done(args, json.dumps({"at": at(0), "found": rows}))
    if cmd == "detect-apps" and VARIANT["big"]:
        return _done(args, json.dumps(dict(BIG_DETECT, at=at(0))))
    return _done(args, json.dumps({"ok": True, "found": [], "apps": [], "instances": {}, "errors": [], "at": at(0)}))


# Settings → Integrations → Look for apps (1.F24): a Bazarr that answered, and an Emby folder left over that doesn't
# answer (stopped): one app found, one silent folder listed apart. V17: and the other apps it lists (helpers): a Byparr
# that answered (so the Cloudflare cache card offers to sit in front of it) and a Recyclarr folder (it would fight)
BIG_DETECT = {"available": True, "apps": [
    {"block": "bazarr", "title": "Bazarr", "address": "http://bazarr:6767", "version": "1.4.5",
     "found": [{"address": "http://bazarr:6767", "version": "1.4.5"}], "folders": ["bazarr"],
     "found_by": [], "configured": False},
    {"block": "emby", "title": "Emby", "address": None, "version": None, "folders": ["emby"],
     "found_by": [], "configured": False}],
    "helpers": [{"key": "solver", "name": "Byparr", "found": [{"address": "http://byparr:8191"}],
                 "folders": ["byparr"]},
                {"key": "recyclarr", "name": "Recyclarr", "found": [], "folders": ["recyclarr"]}]}


def demo_key_test(args):
    _, rest, _ = _cmd(args)
    return _done(args, f"OK {rest[-1] if rest else 'the key'}: answered from memory (the demo sends nothing)")


def demo_np(args):
    return _done(args, json.dumps(now_playing()))


def demo_regex(rx, titles, timeout=None):
    r = re.compile(rx)
    return [[m.start(), m.end()] if m else None for m in (r.search(t) for t in titles)]


def demo_test_notify(index):
    """7.F10: a note, not a red error: the demo only says that nothing was sent"""
    ts = (DEMO[0].cfg.get("notify") or {}).get("targets") or []
    if not (isinstance(index, int) and 0 <= index < len(ts) and isinstance(ts[index], dict)):
        raise ValueError("no such notification target")
    kind = str(ts[index].get("type") or "ntfy").lower()
    return (f"Demo: no test was sent to the {S.NOTIFY_TYPE_WORDS.get(kind, kind)} target. Nothing leaves this "
            "machine from the demo; on a real install the test arrives within a few seconds.")


def demo_update_check(now):
    DEMO[0].update_info = {"at": S.iso(now), "error": "the demo asks GitHub nothing"}
    DEMO[0]._update_running = False


def demo_import(args, data):
    """Settings → Import's arrtool run, in this process: the same read-only parse, no child process"""
    cmd, rest, fl = _cmd(args)
    ns = argparse.Namespace(**{k: _opt([f"{a}={b}" for a, b in zip(rest, rest[1:])], k.replace("_", "-"))
                               for k in ("radarr_library", "sonarr_library", "movies_section", "tv_section")})
    try:
        res = T.import_run(T.Model(config_path=fl.get("config") or DEMO[0].config_path), rest[1], data, None, ns)
    except T.Abort as e:
        return subprocess.CompletedProcess(args, 2, "", f"STOP: {e}\n")
    return subprocess.CompletedProcess(args, 0, json.dumps(res.as_json()) + "\n", "")


# a made-up Decluttarr config.yaml: what the Import tab shows after Read the file (its keys are dropped unread)
DEMO_IMPORT = b"""general:
  timer: 10
  test_run: true
  ignored_download_clients: [emulerr]
  protected_tag: Keep
  private_tracker_handling: obsolete_tag
job_defaults:
  max_strikes: 3
jobs:
  remove_stalled:
    min_days_stalled: 2
  remove_slow:
    min_speed: 100
    max_strikes: 5
  remove_failed_imports:
    message_patterns: ["Not a Custom Format upgrade*"]
  remove_metadata_missing: {}
  search_unmet_cutoff:
    min_days_between_searches: 7
instances:
  sonarr:
    - base_url: http://sonarr.example.invalid:8989
      api_key: demo-not-a-key
download_clients:
  qbittorrent:
    - base_url: http://qbit.example.invalid:8080
      username: demo
      password: demo-not-a-password
"""


def hermetic(svc):
    """swap every runner and opener of the service for the answers above"""
    DEMO[:] = [svc]
    DEMO_TITLES[:] = sorted({(r["lib"], r["item"], r["title"]) for r in ALL_FILES})
    svc.runner = DemoRunner(svc)
    svc.act_runner = demo_act
    svc.explain_runner = demo_explain
    svc.key_runner = demo_key_test
    svc.np_runner = demo_np
    svc.regex_runner = demo_regex
    svc._run_import = demo_import
    # notifications and the release check: on the service itself, so nothing outside the demo changes
    svc._post_target = lambda *a, **k: None
    svc.test_notify = demo_test_notify
    svc.update_check = demo_update_check


def demo_worker(svc, stop):
    """the scheduler's queue only (Run plan, Apply, a page restore or rename, Run now), not its timetable: the
    jobs' made-up results stay until a button runs one"""
    while not stop.is_set():
        with svc.lock:
            job = svc.queue.pop(0) if svc.queue else None
            manual = job in svc.manual
            svc.manual.discard(job)
            if job:
                svc.running = job
        try:
            if job == "plan":
                svc.run_plan()
            elif job == "apply":
                svc.run_apply()
            elif job == "page-write":
                svc.run_page_write()
            elif job:
                svc.run_job(job, manual=manual)
        except Exception as e:                      # noqa: BLE001  the demo keeps serving
            print(f"demo worker: {job}: {e}", file=sys.stderr, flush=True)
            svc.running = None
        stop.wait(0.2)

# ------------------------------------------------------------------------------------------------ the broken demo
BROKEN_FLASH_ID = "deadbeef0bad"          # the flash Status opens with in the broken demo (a 12-hex flash id)
BROKEN_DOWN = {"radarr-4k": "<urlopen error [Errno 111] Connection refused>",
               "sonarr-4k": "HTTP 401 Unauthorized",
               "sonarr-anime": "GET /api/v3/system/status: HTTP 500 Internal Server Error"}
BROKEN_ARR_STOP = "STOP: not found / not reachable: radarr-4k (connection refused)"   # the down library's own line
BROKEN_VERIFY_SUMMARY = ("VERIFY FAILED - the sweep is locked. Why: radarr: live differs from desired (1 change(s)); "
                         "run plan + apply first (and 3 more)")
# two libraries out of step with the plan (Apply not pressed yet) and two test releases that scored wrong: Broken now
# lists them one library a line (1.0.10)
BROKEN_VERIFY_LINES = ["  FAIL radarr: live differs from desired (1 change(s)); run plan + apply first",
                       "  FAIL sonarr: live differs from desired (3 change(s)); run plan + apply first",
                       "  FAIL radarr: Heat.1995.1080p.BluRay.x265-Prof scored 0, expected 4860",
                       "  FAIL sonarr: Severance.S01E01.1080p.WEB.x265-SEV scored 0, expected 4860",
                       BROKEN_VERIFY_SUMMARY]
# 1.0.5: Plex refuses its token, so Media servers shows a failed Plex check and Leaving Soon a failed sync, each with
# its fix (the token's row on Settings → Keys) and Check again
BROKEN_PLEX_ERROR = "GET /library/sections: HTTP 401 Unauthorized"
BROKEN_PLEX_CHECK = f"STOP: Plex could not be read: {BROKEN_PLEX_ERROR}"
BROKEN_LS = f"LEAVING SOON: stopped, nothing changed: {BROKEN_PLEX_ERROR}"
BROKEN_TRACEBACK = ["Traceback (most recent call last):",
                    "  File \"/app/arrtool.py\", line 24188, in cmd_scorecard",
                    "    rows = [grab_row(h) for h in history]",
                    "  File \"/app/arrtool.py\", line 24101, in grab_row",
                    "    return {\"indexer\": h[\"data\"][\"indexerId\"]}",
                    "KeyError: 'indexerId'"]


def make_broken(svc):
    """`--broken`: the demo's made-up state with things failing, so a review can see the error pages without a real
    server breaking. One library down (connection refused), one with a refused key, one answering HTTP 500; a failed
    job (a traceback), one that timed out and two stopped by the down library; Plex refusing its token (a failed Plex
    check on Media servers, a failed sync on Leaving Soon); open problems (config check failed, queue-clean safety stop, state not
    writable); the upgrade search held by the failed check; a failed Apply; a failed delivery; and a flash on load
    (Status opens with it). The same stand-ins as the rest of the demo: nothing is sent, nothing is started."""
    sd = svc.state_dir
    fp = os.path.join(sd, "fleet.json")
    fl = T.read_json_quiet(fp)
    for n in BROKEN_DOWN:
        fl["instances"].pop(n, None)
    fl["unreachable"] = list(BROKEN_DOWN)
    fl["connect_errors"] = dict(BROKEN_DOWN)
    fl["unreachable_ui"] = {n: UI[n] for n in BROKEN_DOWN}     # where the app check tried each (arrtool's fleet)
    wj(fp, fl)
    fleet_sum = "FLEET: 0 danger, 1 warning(s), 0 health error(s) on 2 library(ies); 3 not reachable"
    stop = "SAFETY STOP (nothing removed there): radarr: 14 downloads would go (limit 5)"
    state = "Errno 30: Read-only file system"
    jobs = {
        "verify": (0.5, 1, 61, BROKEN_VERIFY_SUMMARY, 2),
        "fleet": (0.3, 1, 70, fleet_sum, 1),
        "scorecard": (5, 1, 6, "KeyError: 'indexerId'", 3),
        "trash-watch": (6, 124, 1800, "TIMED OUT: trash-watch ran past its 30-minute limit and was stopped", 1),
        "queue-clean": (0.2, 1, 19, stop, 0),
        # arrtool's commonest failure: a job stopped because a library it reads is down (Status groups the two)
        "drift": (1.5, 2, 3, BROKEN_ARR_STOP, 1),
        "hdr-audit": (2.5, 2, 4, BROKEN_ARR_STOP, 1),
    }
    # Plex refused its token: the weekly check and the Leaving Soon sync both stopped (1.0.5), where this demo has
    # them on (the big demo keeps Leaving Soon off)
    plex_on = bool(svc.cfg.get("plex")) and (svc.jobs.get("plex-check") or {}).get("last")
    ls_on = plex_on and (svc.cfg.get("leaving_soon") or {}).get("enabled") is True and \
        os.path.exists(os.path.join(sd, T.LEAVING_SOON_REPORT))
    if plex_on:
        jobs["plex-check"] = (4, 2, 2, BROKEN_PLEX_CHECK, 2)
    if ls_on:
        jobs["leaving-soon"] = (8, 1, 3, BROKEN_LS, 2)
    for n, (h, rc, sec, summ, fails) in jobs.items():
        kind = "failed" if fails else "findings"
        svc.jobs[n] = {"last": at(0, h), "rc": rc, "duration": sec, "summary": summ, "fails": fails,
                       "runs": [{"at": at(0, h + 24 * i), "rc": rc if i == 0 else 0, "kind": kind if i == 0 else "ok"}
                                for i in (2, 1, 0)]}
    log = svc.log
    log("verify").write("\n".join(["===== verify (demo: made-up failure)"] + BROKEN_VERIFY_LINES) + "\n")
    log("scorecard").write("\n".join(["===== scorecard (demo: made-up failure)"] + BROKEN_TRACEBACK) + "\n")
    log("trash-watch").write(f"===== trash-watch (demo: made-up failure)\n{jobs['trash-watch'][3]}\n")
    log("queue-clean").write(f"===== queue-clean (demo: made-up failure)\n{stop}\n")
    for n in ("drift", "hdr-audit"):
        log(n).write(f"===== {n} (demo: made-up failure)\n{BROKEN_ARR_STOP}\n")
    for n in ("plex-check", "leaving-soon"):
        if n in jobs:
            log(n).write(f"===== {n} (demo: made-up failure)\n{jobs[n][3]}\n")
    # the failed check wrote no report: the one shown is the last good run's, a week before
    pp = os.path.join(sd, "plex-check.json")
    if plex_on and T.read_json_quiet(pp):
        wj(pp, dict(T.read_json_quiet(pp), at=at(7, 4)))
    # the failed sync's report, as arrtool's write_ls_report leaves it: the error and no libraries (nothing changed)
    lp = os.path.join(sd, T.LEAVING_SOON_REPORT)
    if ls_on:
        wj(lp, dict(T.read_json_quiet(lp) or {}, at=at(0, 8), mode="apply", libraries=[], journal=None,
                    error=f"stopped, nothing changed: {BROKEN_PLEX_ERROR}"))
    # it wrote nothing, so no journal of its own: the newest one is the last good sync's, a day before
    jd = os.path.join(sd, "journals")
    for f in (os.listdir(jd) if ls_on and os.path.isdir(jd) else []):
        if f.startswith("leaving-soon-") and f.endswith(f"{NOW - datetime.timedelta(hours=8):%Y%m%d-%H%M%S}.jsonl"):
            os.replace(os.path.join(jd, f), os.path.join(
                jd, f"leaving-soon-{NOW - datetime.timedelta(hours=32):%Y%m%d-%H%M%S}.jsonl"))
    log("fleet").write("===== fleet (demo: made-up failure)\n" + "\n".join(
        f"  not reachable: {n} ({e})" for n, e in BROKEN_DOWN.items()) + f"\n{fleet_sum}\n")
    log("service").write(f"{NOW:%m-%d %H:%M} cannot write {os.path.join(sd, 'service.json')} ({state})\n")
    why = S.verify_reason(BROKEN_VERIFY_LINES, BROKEN_VERIFY_SUMMARY)
    probs = {
        "verify failed": f"Config check failed: {why}. The upgrade search waits until it passes.",
        "fleet problems": fleet_sum,
        "queue clean safety stop": S.queue_stop_words(stop),       # the service words its alert so
        "state not writable": (f"The service can't write {os.path.join(sd, 'service.json')} ({state}). Free space on "
                               "the disk that holds /config, or fix its permissions (PUID/PGID)."),
        "job failed: scorecard": f"scorecard exited with code 1: {jobs['scorecard'][3]}",
        "job failed: trash-watch": f"trash-watch exited with code 124: {jobs['trash-watch'][3]}",
        "apply from the page failed": "Apply failed: radarr: PUT /customformat/12: HTTP 500 Internal Server Error",
    }
    if plex_on:
        probs["job failed: plex-check"] = f"plex-check exited with code 2: {BROKEN_PLEX_CHECK}"
    if ls_on:
        probs["job failed: leaving-soon"] = f"leaving-soon exited with code 1: {BROKEN_LS}"
    svc.problems.clear()
    for i, (k, m) in enumerate(probs.items()):
        svc.problems[k] = {"since": at(0, 1 + i), "reminders": 0, "msg": m[:400], "sent_to": []}
    # the upgrade search is held by the failed check, the way tick() holds it
    svc._block(f"verify failed ({BROKEN_VERIFY_SUMMARY})")
    svc.sweep.update(state="error", reason=svc.sweep["blocked"], proc=None)
    # a failed Apply from the page
    svc.apply_result = {"at": at(0, 3), "plan": (svc.plan_result or {}).get("at"), "by": "admin", "rc": 1,
                        "verify_rc": None, "promoted": [],
                        "summary": "APPLY FAILED: radarr: PUT /customformat/12: HTTP 500 Internal Server Error"}
    # the delivery log: a push that never arrived
    for target, key, level, result in (("ntfy", "verify failed", "high", "HTTP 200"),
                                       ("discord", "fleet problems", "high", "HTTP 404"),
                                       ("ntfy", "job failed: trash-watch", "low", "timed out"),
                                       ("webhook", "queue clean safety stop", "high",
                                        "<urlopen error [Errno 111] Connection refused>")):
        svc.note_delivery(target, key, level, result)
    # a flash on load, by the page's normal flash path (its id is fixed, so a shot can name it)
    svc.flash[BROKEN_FLASH_ID] = S.flash_text(
        "Check apps again didn't finish: radarr-4k refused the connection, sonarr-4k refused its key, sonarr-anime "
        "answered HTTP 500.", "apps")
    svc.broken_demo = True
    svc.save()


# ------------------------------------------------------------------------------------------------ --out-of-step
# A realistic server on a bad morning (with --big): every Managed library out of step with the plan (an older plan
# applied, then Radarr and Sonarr edited by hand and by another tool), the two read-only movie libraries down, and a
# job stopped by one library's long exact error. Status' Broken now, Tasks' failed rows and To fix's Problems then
# carry lists that name many libraries, as the layout check's "realistic" demo measures them.
OOS_RADARR = ("radarr", "radarr-anime", "radarr-classics", "radarr-kids")          # Managed: out of step
OOS_RADARR_DOWN = {"radarr-4k": "<urlopen error [Errno 113] No route to host>",       # read-only, not read
                   "radarr-docs": "HTTP 401 Unauthorized"}
OOS_SONARR = ("sonarr", "sonarr-anime", "sonarr-daily-news-and-talk", "sonarr-docs")              # Managed: out of step
OOS_CHANGES = {"radarr": 48, "radarr-anime": 17, "radarr-classics": 29, "radarr-kids": 12, "sonarr": 61,
               "sonarr-anime": 9, "sonarr-daily-news-and-talk": 23, "sonarr-docs": 14}
OOS_WRITERS = {"radarr": ["x265 Prof", "x265 SEV", "x264 Tier 1", "LQ (release title)", "Large x264 (other group)"],
               "sonarr": ["x265 Prof", "x265 QxR", "x264 Tier 2"]}
# the job one library's exact error stopped: the arr's own answer, as long as the arr sends it
OOS_ERROR = ("STOP: sonarr-daily-news-and-talk: GET /api/v3/episodefile?seriesId=3007: HTTP 500 Internal Server Error: "
             '{"message":"database disk image is malformed","description":"System.Data.SQLite.SQLiteException '
             "(0x800007EF): database disk image is malformed\\n   at System.Data.SQLite.SQLite3.Reset(SQLiteStatement "
             "stmt)\\n   at System.Data.SQLite.SQLite3.Step(SQLiteStatement stmt)\\n   at "
             'NzbDrone.Core.Datastore.BasicRepository`1.Query(SqlBuilder builder)"}')


def out_of_step_lines():
    """{job: (exit code, printed lines)} as arrtool prints them for this state: verify (cmd_verify's FAIL, note and
    VERIFY FAILED lines), drift (cmd_drift's DRIFT: list with two writer suspects) and import-check's STOP"""
    lib_order = OOS_RADARR + OOS_SONARR
    fails = [f"{n}: live differs from desired ({OOS_CHANGES[n]} change(s)); run plan + apply first" for n in lib_order]
    notes = [f"{n} (Read only) was not read: {T.connect_error_words(e)}" for n, e in OOS_RADARR_DOWN.items()]
    verify = ([f"===== {n} (test title: demo)" for n in lib_order] + ["", f"0 parser checks, {len(fails)} failures, "
                                                                        "0 inconclusive"]
              + ["  FAIL  " + f for f in fails] + ["  note  " + x for x in notes]
              + [f"VERIFY FAILED - the sweep is locked. Why: {fails[0]} (and {len(fails) - 1} more)"])
    drift = [f"{n}: {OOS_CHANGES[n]} difference(s) from desired state" for n in lib_order]
    for n, keys in OOS_WRITERS.items():
        drift.append(T.writer_suspect_line(n, "radarr" if n.startswith("radarr") else "sonarr", keys, 4))
    drift_lines = [f"  note: {n} (Read only) not read: {T.connect_error_words(e)}" for n, e in OOS_RADARR_DOWN.items()]
    drift_lines += ["DRIFT:"] + ["  " + x for x in drift]
    return {"verify": (1, verify), "drift": (1, drift_lines), "import-check": (1, [OOS_ERROR])}


class OutOfStepRunner:
    """the three runs, answered from out_of_step_lines() (the demo's other runs as DemoRunner answers them)"""

    def __init__(self, svc, base):
        self.svc, self.base, self.answers = svc, base, out_of_step_lines()

    def run(self, name, args, log, should_abort=lambda: False):
        if name not in self.answers:
            return self.base.run(name, args, log, should_abort)
        rc, lines = self.answers[name]
        log.write(f"\n===== {self.svc.clock():%Y-%m-%d %H:%M:%S} arrtool {name} (demo: answered from memory)\n")
        log.write("\n".join(lines) + "\n")
        return rc, lines

    def spawn(self, *a, **k):
        return self.base.spawn(*a, **k)


def make_out_of_step(svc):
    """`--out-of-step` (with --big): the three jobs run through the service's own run_job, so their results, run dots,
    alerts and open problems are exactly what the scheduler leaves (verify failed, drift found, a failed job); the
    upgrade search held by the failed check. Nothing is sent: the runs are answered from memory"""
    base, clock = svc.runner, svc.clock
    svc.runner = OutOfStepRunner(svc, base)
    try:
        # import-check failed last night too: a second failure in a row opens its problem (alert_level)
        for name, minutes in (("import-check", 24 * 60 + 50), ("import-check", 50), ("drift", 30), ("verify", 10)):
            t = NOW - datetime.timedelta(minutes=minutes)
            svc.clock = lambda t=t: t
            svc.run_job(name)
    finally:
        svc.runner, svc.clock = base, clock
    svc.sweep.update(state="error", reason=svc.sweep.get("blocked"), proc=None)
    svc.save()
    long_flagged(svc.state_dir)
    make_seasons(svc)


# ---------------------------------------------------------------------------------------------------- --seasons
# made-up shows for the lists and pages that show a season as one (1.1.5): a ten-season show with mixed files (its
# title page's map), one with 11 stalled downloads (Queue) and one with 15 episodes replaced with worse (Upgrades).
# id -> (title, year, tvdb, {season: one letter an episode}): p at its target, q x265 below it, x x264, m missing,
# u not aired yet
SEASON_SHOWS = {
    190: ("The Tidewater Bureau", 2015, 990190, {
        1: "x" * 13, 2: "p" * 22, 3: "ppppxxppppppppppxppppp", 4: "p" * 24, 5: "q" * 24, 6: "p" * 23,
        7: "ppppppppppmmpppppppppp", 8: "p" * 22, 9: "p" * 14 + "x" * 6, 10: "pppppppppxxmuuuuuu"}),
    191: ("Kettle and Crane", 2019, 990191, {1: "p" * 10, 2: "m" * 11}),
    192: ("Mornings at Dunmore", 2012, 990192, {10: "p" * 14, 11: "x" * 15 + "ppp"})}
SEASON_STALLED, SEASON_WORSE = (191, 2, 11), (192, 11, 15)          # (show, season, episodes)
SEASON_FILES = {"p": ("x265", "Prof", 5200, 0.9), "q": ("x265", "QxR", 3700, 0.86), "x": ("x264", "NTb", 1800, 2.1)}


def season_file(title, sn, ep, k):
    """one made-up episode file: (name, codec, group, score, size in bytes)"""
    codec, g, score, gb = SEASON_FILES[k]
    name = f"{dotted(title)}.S{sn:02d}E{ep:02d}.1080p.{'BluRay' if codec == 'x265' else 'WEB-DL'}.{codec}-{g}.mkv"
    size = int(gb * GB * (0.9 + (ep * 7 % 10) / 50))
    return name, codec, g, demo_score("sonarr", name, size, score), size


def season_show_info(sid):
    """one of SEASON_SHOWS as title-info answers it, each episode with its file's id and score; its profile upgrades
    until its best rank's score"""
    title, year, tvdb, shape = SEASON_SHOWS[sid]
    episodes, files, rows = [], [], []
    for sn, eps in sorted(shape.items()):
        for ep, k in enumerate(eps, 1):
            eid = sid * 10000 + sn * 100 + ep
            aired = NOW - datetime.timedelta(days=365 * (max(shape) - sn) + 7 * (len(eps.rstrip("u")) - ep) + 2)
            e = {"id": eid, "season": sn, "episode": ep, "title": f"Episode {ep}",
                 "air": aired.strftime("%Y-%m-%dT%H:%M:%SZ"), "monitored": True, "has_file": k in SEASON_FILES,
                 "cutoff_unmet": False, "score": None, "file": None}
            if k in SEASON_FILES:
                name, codec, g, score, size = season_file(title, sn, ep, k)
                e.update(score=score, file=eid + 5000000)
                files.append({"id": eid + 5000000, "name": name, "relative": f"Season {sn:02d}/{name}",
                              "path": f"/data/media/tv/{title} ({year})/Season {sn:02d}/{name}", "scene": name[:-4],
                              "season": sn, "size": size,
                              "quality": "Bluray-1080p" if codec == "x265" else "WEBDL-1080p",
                              "resolution": "1920x1080", "codec": codec, "video": "HEVC" if codec == "x265" else "AVC",
                              "hdr": "", "audio": "EAC3 5.1", "audio_langs": ["English"], "subs": ["English"],
                              "group": g, "score": score, "formats": [tier_format(name)]})
            episodes.append(e)
        rows.append({"season": sn, "monitored": True, "files": sum(1 for k in eps if k in SEASON_FILES),
                     "episodes": len(eps), "size": sum(f["size"] for f in files if f["season"] == sn)})
    best = min((f["score"] for f in files if f["group"] == "Prof"), default=None)
    return {"instance": "sonarr", "app": "sonarr", "id": sid, "title": title, "year": year, "monitored": True,
            "status": "continuing" if "u" in shape[max(shape)] else "ended", "path": f"/data/media/tv/{title} ({year})",
            "size": sum(f["size"] for f in files), "slug": dotted(title).lower(), "tmdbId": None, "tvdbId": tvdb,
            "imdbId": None, "profile": "1080p", "variant": "Standard", "cutoff": "WEB 1080p", "cutoff_score": best,
            "upgrades": True, "mode": lib_mode("sonarr", "tiered"), "protected": False, "seasons": rows,
            "episodes": episodes, "files": files, "files_total": len(files), "history": []}


def make_seasons(svc):
    """`--seasons`: SEASON_STALLED's downloads on the queue's report and SEASON_WORSE's episodes on the upgrade
    report, as arrtool writes both, and the two jobs' summaries to match"""
    sd = svc.state_dir
    # Queue: one season's downloads, stalled since different hours; the last three have the strikes already
    sid, sn, n = SEASON_STALLED
    title = SEASON_SHOWS[sid][0]
    p = os.path.join(sd, "queue-clean.json")
    q = T.read_json_quiet(p) or {}
    now = datetime.datetime.fromisoformat(q["at"])
    for ep in range(1, n + 1):
        hours, strikes = 1.4 + ep * 0.4, 2 + ep // 3
        q["rows"].append({
            "instance": "sonarr", "downloadId": hashlib.sha1(f"{title}{ep}".encode()).hexdigest()[:20].upper(),
            "title": title, "seriesId": sid, "queue_id": 900 + ep,
            "release": f"{dotted(title)}.S{sn:02d}E{ep:02d}.1080p.WEB-DL.DDP5.1.x265-MeGusta", "category": "stalled",
            "detail": "The download is stalled with no connections", "protocol": "torrent", "status": "downloading",
            "client": "qBittorrent", "indexer": "Harborline", "size": int(0.6 * GB),
            "waiting": f"strike {strikes}/3, {int(hours)}/6 h", "strikes": strikes, "strikes_need": 3, "hours_need": 6,
            "first_seen": utc(0, hours + 0.2), "keep_in_client": "Prowlarr's indexer list wasn't read, so a hardlinked "
            "cross-seed can't be ruled out",
            "qb": {"state": "stalledDL", "num_seeds": 0, "availability": 0.31},
            "strike_log": [[(now - datetime.timedelta(hours=hours * (strikes - k) / strikes)).timestamp(), "stalled", k]
                           for k in range(1, strikes + 1)]})
    wj(p, q)
    # Upgrades: an x265 file each replaced by an x264 one over the last days
    sid, sn, n = SEASON_WORSE
    title, year = SEASON_SHOWS[sid][:2]
    p = os.path.join(sd, "upgrades.json")
    rep = T.read_json_quiet(p) or {}
    lib = rep["instances"]["sonarr"]
    flagged = []
    for ep in range(1, n + 1):
        name, _codec, _g, _s, size = season_file(title, sn, ep, "x")
        rel, old = name[:-4], season_file(title, sn, ep, "q")
        flagged.append({
            "key": sid * 10000 + sn * 100 + ep, "item": sid, "season": sn, "year": year, "imports": 1,
            "title": f"{title} S{sn:02d}E{ep:02d}", "flags": ["score went down", "x265 replaced by x264"],
            "chain": [{"date": at(3 + ep % 4, ep % 9), "release": rel, "tier": "x264 Tier 1", "change": "down",
                       "score": demo_score("sonarr", rel, size, 1800, release=True), "size": size, "by": "arr",
                       "old": old[0], "old_tier": "x265 QxR", "old_score": old[3], "old_size": old[4]}]})
    lib["flagged"] = list(lib.get("flagged") or []) + flagged
    lib["imports"] = lib.get("imports", 0) + n
    lib["counts"]["down"] = lib["counts"].get("down", 0) + n
    wj(p, rep)
    for job, words in (("queue-clean", f"QUEUE CLEAN: {len(q['rows'])} flagged, "
                                       f"{sum(1 for r in q['rows'] if r.get('act'))} would be removed (reporting only)"),
                       ("upgrade-report", f"UPGRADE REPORT: {sum(len(v.get('flagged') or []) for v in rep['instances'].values())}"
                                          " title(s) looping or downgraded, 0 new")):
        if isinstance(svc.jobs.get(job), dict):
            svc.jobs[job]["summary"] = words
    svc.save()


LONG_FLAGGED = 130      # past power-virt.mjs's VIRT_FROM (120): Upgrades' list is windowed, Show every row shown


def long_flagged(sd):
    """(1.1.1) the realistic demo's Upgrades lists LONG_FLAGGED more looping titles (radarr-kids), so the layout
    check sees a long list as the page script draws it: its filter, row count and Show every row over the window
    (1.1.1's owner had 74 and the toolbar sat over the first row). One downgrade each, as the big demo's 15"""
    p = os.path.join(sd, "upgrades.json")
    rep = T.read_json_quiet(p) or {}
    lib = (rep.get("instances") or {}).get("radarr-kids")
    if not isinstance(lib, dict):
        return
    titles = _big_titles("radarr-kids")
    out = []
    for j in range(LONG_FLAGGED):
        r = titles[j % len(titles)]
        key = r["item"] if j < len(titles) else 900000 + j       # never two rows with one key
        t0 = NOW - datetime.timedelta(days=25 - j % 20, hours=j % 24)
        up_ = {"date": t0.isoformat(timespec="seconds"), "release": f"{dotted(r['title'])}.{r['year']}.1080p.BluRay"
               ".x265-QxR", "score": 3700, "tier": "x265 QxR", "change": "up", "old": "", "old_score": 1800,
               "old_tier": "x264 Tier 1", "by": "arr"}
        dn = {"date": (t0 + datetime.timedelta(days=4)).isoformat(timespec="seconds"),
              "release": f"{dotted(r['title'])}.{r['year']}.1080p.BluRay.x264-CtrlHD", "score": 1800,
              "tier": "x264 Tier 1", "change": "down", "old": up_["release"], "old_score": 3700,
              "old_tier": "x265 QxR", "by": "arr"}
        out.append({"instance": "radarr-kids", "key": key, "title": r["title"] + ("" if j < len(titles) else f" {j}"),
                    "flags": ["score went down", "x265 replaced by x264"], "imports": 2, "item": key,
                    "year": r["year"], "season": None, "chain": [up_, dn]})
    lib["flagged"] = list(lib.get("flagged") or []) + out
    wj(p, rep)


BASE_JOB_RESULTS = dict(JOB_RESULTS)
# ------------------------------------------------------------------------------------------------ --unraid and --big
# Two flags for review screenshots and the page tests: a server like the ones real owners run, not the tidy
# five-library README demo. --unraid: the local connection (Unraid's way: each app found in a made-up appdata folder),
# the cache, mover and parity checks answered from memory, the container's clock on UTC. --big: twelve libraries (four
# read-only, two 4K pairs), a Lidarr, an archived copy, current arr versions with their Allowed Hosts warning, and
# the optional features as a new owner has them (Leaving Soon and quarantine off, no notification target). --state
# applied (the --big default): just applied, nothing staged, some results from an older version; staged: the
# README's mid-review Changes. Nothing here changes the default demo: every new piece is behind a flag.
VARIANT = {"unraid": False, "big": False, "state": "staged", "jellyfin": False}
BASE_UI = dict(UI)                     # the default five (build() puts these back before each build)
# name: (app, mode, port) for the libraries --big adds; radarr-4k and sonarr-4k turn read-only there too
# (sonarr-daily-news-and-talk: a name as long as people's own, so the layout check sees what one does to a column)
BIG_NEW = {"radarr-docs": ("radarr", "protect", 7880), "radarr-kids": ("radarr", "tiered", 7881),
           "radarr-anime": ("radarr", "tiered", 7882), "radarr-classics": ("radarr", "tiered", 7883),
           "sonarr-kids": ("sonarr", "protect", 8992), "sonarr-docs": ("sonarr", "tiered", 8993),
           "sonarr-daily-news-and-talk": ("sonarr", "tiered", 8994)}
BIG_READ_ONLY = ("radarr-4k", "radarr-docs", "sonarr-4k", "sonarr-kids")
BIG_MODES = {}                          # library -> mode, for title_info (filled by big_config)
BIG_INDEX = {}                          # (library, id) -> the generated title (title, year, id, rt, seasons, eps)
BIG_ARCHIVE = "_archive-20260101_readarr"
# versions that pass arrtool.version_gate (Radarr 6, Sonarr 4: both under TESTED_MAJOR) and are new enough to raise
# the Allowed Hosts health warning real installs show
BIG_VERSIONS = {"radarr": "6.0.4.10291", "sonarr": "4.0.17.2952", "lidarr": "2.13.3.4711", "readarr": "0.4.18.2805",
                "prowlarr": "2.1.5.5216"}
ALLOWED_HOSTS = {"source": "AllowedHostsCheck", "type": "warning",
                 "message": "Allowed Hosts is empty: requests by host name may be refused after an update",
                 "wikiUrl": "https://wiki.servarr.com/"}
# made-up words for the generated titles (two words and a year): never a real library's names
WORDS_A = ["Silent", "Crimson", "Hollow", "Northern", "Glass", "Iron", "Paper", "Velvet", "Distant", "Broken",
           "Golden", "Quiet", "Burning", "Frozen", "Hidden", "Lonely", "Painted", "Restless", "Salt", "Scarlet",
           "Silver", "Sudden", "Twin", "Wild", "Amber", "Electric", "Falling", "Pale", "Rising", "Copper"]
WORDS_B = ["Harbor", "Orchard", "Signal", "Meridian", "Lantern", "Garden", "Valley", "Engine", "Archive", "Island",
           "Kingdom", "River", "Station", "Frontier", "Mirror", "Circuit", "Tide", "Compass", "Canyon", "Atlas",
           "Ember", "Horizon", "Letter", "Machine", "Passage", "Summit", "Theory", "Voyage", "Lighthouse", "Quarry"]
# library -> (generated titles, first id, episodes a title for Sonarr (seasons, episodes a season))
BIG_SIZES = {"radarr": (1370, 3000, None), "radarr-docs": (300, 3000, None), "radarr-kids": (350, 3000, None),
             "radarr-anime": (200, 3000, None), "radarr-classics": (300, 3000, None),
             "sonarr": (190, 3000, (3, 9)), "sonarr-kids": (60, 3000, (2, 8)), "sonarr-docs": (40, 3000, (1, 10)),
             "sonarr-daily-news-and-talk": (12, 3000, (1, 25)), "sonarr-anime": (30, 3000, (1, 24))}
BIG_4K_SHARED = 793                     # radarr titles that also have a 4K copy (radarr-4k), and sonarr-4k's share
BIG_4K_SHARED_TV = 60


def reset_variant(unraid=False, big=False, state=None, jellyfin=False):
    """the module's shared tables back to the default demo, then the flags: a test can build the default demo after
    a big one in the same process and get the same pages. jellyfin (only with big): a connected Jellyfin too"""
    global NOW
    VARIANT.update(unraid=bool(unraid), big=bool(big), state=state or ("applied" if big else "staged"),
                   jellyfin=bool(jellyfin and big))
    UI.clear()
    UI.update(BASE_UI)
    if big:
        UI.update({n: f"http://192.168.1.10:{port}" for n, (_a, _m, port) in BIG_NEW.items()})
    APP.clear()
    APP.update({n: ("radarr" if n.startswith("radarr") else "sonarr") for n in UI})
    JOB_RESULTS.clear()
    JOB_RESULTS.update(BASE_JOB_RESULTS)
    BIG_MODES.clear()
    BIG_INDEX.clear()
    BIG_REENCODED.clear()
    rnd.seed(7)                         # the default demo's numbers, the same on every build
    NOW = datetime.datetime.now().replace(second=0, microsecond=0)


def lib_mode(lib, default):
    """a library's mode as the demo's title lookups give it: the big config's, else the default demo's"""
    return BIG_MODES.get(lib, default) if VARIANT["big"] else default


def big_name(i, salt=0):
    """the i-th generated title: two made-up words and a year"""
    k = i * 7 + salt * 13
    a, b = WORDS_A[k % len(WORDS_A)], WORDS_B[(k // len(WORDS_A) + i) % len(WORDS_B)]
    n = i // (len(WORDS_A) * len(WORDS_B) // 3)
    return (f"The {a} {b}" + (f" {n + 1}" if n else "")), 1962 + (k * 31 + i) % 63


def big_config(cfg, tmp):
    """--big: the twelve libraries, the Lidarr and the archived copy, the optional features as a new owner has them"""
    inst = cfg["instances"]
    base_r, base_s = dict(inst["radarr"]), dict(inst["sonarr"])
    for n, (app, mode, port) in BIG_NEW.items():
        src = base_r if app == "radarr" else base_s
        c = {k: v for k, v in src.items() if k not in ("quality_profiles", "delay_profiles", "features", "primary")}
        c.update(app=app, mode=mode, url=UI[n], api_key_env=n.upper().replace("-", "_") + "_API_KEY")
        if mode != "protect":
            c["score_profiles"] = ["1080p"]
        else:
            c.pop("score_profiles", None)
        if n == "radarr-classics":
            # its big x264 files are labeled LEGACY264HQ (big_files), a label only hq_label gives a format and a score
            c["features"] = {"hq_label": True}
        inst[n] = c
    for n in ("radarr-4k", "sonarr-4k"):
        inst[n] = {k: v for k, v in inst[n].items() if k not in ("features", "naming", "group_relabel",
                                                                  "_group_relabel_why", "score_profiles")}
        inst[n].update(mode="protect", uhd=True)
        inst[n].pop("rename", None)
    for n in ("radarr", "sonarr"):
        inst[n]["primary"] = True
    # the Lidarr and the old Readarr copy are not libraries in the config (only Radarr and Sonarr are): the app
    # check finds them in the appdata folder and reports them (big_fleet)
    BIG_MODES.update({n: c.get("mode") for n, c in inst.items()})
    # a new owner's switches: Leaving Soon written but off, no notification target, Plex connected with no library
    # picked, no queue_clean block (its defaults), qBittorrent set up with its buttons off
    cfg["leaving_soon"]["enabled"] = False
    cfg["notify"] = {"ntfy_url": None}
    cfg["plex"]["sections"] = []
    cfg.pop("queue_clean", None)
    cfg.pop("quarantine", None)
    # Folders filled in on Settings after the integrity scan last ran (it still says to set them: big_tasks)
    cfg["storage"] = {"path_map": {"/data/media": "/media"}}
    # V17: mover pause's cache map filled in (Settings → Rules → Torrent jobs), one folder this container sees and
    # one it doesn't (each line's check), the switch itself still off
    cache = os.path.join(tmp, "cache", "torrents")
    os.makedirs(cache, exist_ok=True)
    cfg["qbit_writes"] = {"mover_pause": {"enabled": False, "cache_map": {"/data/torrents": cache,
                                                                          "/data/cross-seed": "/mnt/cache/cross-seed"}}}
    jobs = cfg["service"]["jobs"]
    jobs["leaving-soon"] = {"enabled": False, "at": "06:00"}
    jobs["hygiene-audit"] = {"enabled": True, "at": "07:45", "weekday": "sun"}
    if VARIANT["jellyfin"]:
        # --jellyfin: a Jellyfin connected beside Plex (its key saved on Settings), the date snapshot on and the
        # date fix off, as a new owner turns them on (big_media writes what their runs left)
        cfg["jellyfin"] = {"url": "http://jellyfin:8096", "api_key_env": "JELLYFIN_API_KEY",
                           "sections": {"Movies": ["radarr"], "Shows": ["sonarr"]}}
        jobs["media-snapshot"] = {"enabled": True, "at": "01:40"}
        jobs["media-addedat"] = {"enabled": False, "every_hours": 1}
    return cfg


def unraid_config(cfg, tmp):
    """--unraid: the local connection over a made-up appdata folder (each arr's config.xml with a port and a made-up
    key), the server's address, the cache pool and parity file named, the mover's pid file left empty"""
    appdata = os.path.join(tmp, "appdata")
    ports = {n: int(u.rsplit(":", 1)[1]) for n, u in UI.items()}
    ports.update({"prowlarr": 9696})
    if VARIANT["big"]:
        ports.update({"lidarr": 8686, BIG_ARCHIVE: 8787})
    for n, port in ports.items():
        d = os.path.join(appdata, *n.split("_", 1)) if n.startswith("_archive") else os.path.join(appdata, n)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "config.xml"), "w") as fh:
            fh.write(f"<Config><Port>{port}</Port><UrlBase></UrlBase><ApiKey>demo-not-a-key-{len(n)}</ApiKey>"
                     "</Config>\n")
    for other in ("plex", "qbittorrent", "sabnzbd", "tautulli"):           # names only: nothing inside is read
        os.makedirs(os.path.join(appdata, other), exist_ok=True)
    cfg["connection"] = {"method": "local", "appdata": appdata, "host": "192.168.1.10", "cache_pool": "/mnt/cache",
                         "mdstat": "/host/proc/mdstat"}
    for c in cfg["instances"].values():           # local: each address and key comes from the app's own config.xml
        c.pop("url", None)
        c.pop("api_key_env", None)
    return cfg


def unraid_guards():
    """the safety checks as an Unraid server with the mover's pid file not mounted answers them: cache and parity
    read, the mover can't be checked (so the upgrade search waits), the queue fine. The mover's line is arrtool's own
    (local_guards with no mover_pid; with nothing set it reads no path), so the demo shows whatever arrtool says"""
    mover = next(g for g in T.local_guards({}, {}) if g["guard"] == "mover")
    return [{"guard": "cache", "state": "ok", "detail": f"cache is 41% full, {S.int_text(1123)} GB free", "free_bytes": int(1123 * GB)},
            mover,
            {"guard": "parity", "state": "ok", "detail": "idle"},
            {"guard": "queue", "state": "ok", "detail": "14 downloads in the queues (limit 25)"}]


BIG_REENCODED = []           # (library, id) of the LEGACY264 files re-encoded to HEVC under their old name (big_files)


def big_files():
    """the generated libraries' files, as storage-audit lists them: about 3,000 movie files and 9,000 episode files,
    radarr and sonarr sharing hundreds of titles with their 4K copies. Seeded on its own, so the default demo's
    numbers stay the same"""
    br = random.Random(11)
    rows = []
    for lib, (count, first, tv) in BIG_SIZES.items():
        app = APP[lib]
        salt = sorted(BIG_SIZES).index(lib)
        for i in range(count):
            title, year = big_name(i, salt)
            item = first + i
            ext = 900000 + salt * 10000 + i
            x265 = br.random() < (0.9 if lib in BIG_READ_ONLY else 0.62)
            g = ("Prof", "SEV", "QxR", "TAoE")[i % 4] if x265 else ("FLUX", "NTb", "CtrlHD")[i % 3]
            # 8.3: files Optimizearr labeled itself (no release group when the naming fix ran; a big x264 file)
            if lib in ("radarr", "sonarr", "radarr-classics") and i % 19 == 7:
                g = "LEGACY265" if x265 else ("LEGACY264HQ" if lib == "radarr-classics" else "LEGACY264")
            codec = "x265" if x265 else "x264"
            if app == "radarr":
                rt = 85 + (i * 17) % 80
                BIG_INDEX[(lib, item)] = {"title": title, "year": year, "id": ext, "rt": rt}
                size = int(rt * (0.05 if x265 else 0.1) * GB * (0.8 + 0.4 * br.random()))
                name = f"{dotted(title)}.{year}.1080p.BluRay.{codec}-{g}.mkv"
                if lib == "radarr" and g == "LEGACY264" and len(BIG_REENCODED) < 2:
                    # re-encoded to HEVC in place after label-imports labeled it: the name (and its score) still
                    # say x264, the video is x265 (the audit's re-encode suspects: big_mismatches)
                    codec = "x265"
                    BIG_REENCODED.append((lib, item))
                rows.append(_big_row(lib, app, item, item * 10, title, year, None, ext, size, rt, codec, g, name,
                                     f"/data/media/{lib}/{title} ({year})/{name}"))
                if lib == "radarr" and i < BIG_4K_SHARED:
                    k4 = item + 50000
                    BIG_INDEX[("radarr-4k", k4)] = dict(BIG_INDEX[(lib, item)])
                    nm = f"{dotted(title)}.{year}.2160p.UHD.BluRay.DV.HDR.x265-W4NK3R.mkv"
                    rows.append(_big_row("radarr-4k", app, k4, k4 * 10, title, year, None, ext,
                                         int(rt * 0.21 * GB * (0.9 + 0.2 * br.random())), rt, "x265", "W4NK3R", nm,
                                         f"/data/media/movies-4k/{title} ({year})/{nm}", res="3840x2160", score=2400,
                                         quality="Bluray-2160p"))
                continue
            seasons, eps = tv
            rt = 24 if lib in ("sonarr-anime", "sonarr-kids") else 45
            BIG_INDEX[(lib, item)] = {"title": title, "year": year, "id": ext, "rt": rt, "seasons": seasons,
                                      "eps": eps}
            for sn in range(1, seasons + 1):
                for ep in range(1, eps + 1):
                    nm = f"{dotted(title)}.S{sn:02d}E{ep:02d}.1080p.WEB-DL.{codec}-{g}.mkv"
                    rows.append(_big_row(lib, app, item, item * 1000 + sn * 100 + ep, title, year, sn, ext,
                                         int(rt * (0.012 if x265 else 0.028) * GB * (0.85 + 0.3 * br.random())), rt,
                                         codec, g, nm, f"/data/media/{lib}/{title} ({year})/Season {sn:02d}/{nm}"))
            if lib == "sonarr" and i < BIG_4K_SHARED_TV:
                k4 = item + 50000
                BIG_INDEX[("sonarr-4k", k4)] = dict(BIG_INDEX[(lib, item)])
                for sn in range(1, seasons + 1):
                    for ep in range(1, eps + 1):
                        nm = f"{dotted(title)}.S{sn:02d}E{ep:02d}.2160p.WEB-DL.DV.HDR.H.265-FLUX.mkv"
                        rows.append(_big_row("sonarr-4k", app, k4, k4 * 1000 + sn * 100 + ep, title, year, sn, ext,
                                             int(rt * 0.11 * GB * (0.85 + 0.3 * br.random())), rt, "x265", "FLUX", nm,
                                             f"/data/media/tv-4k/{title} ({year})/Season {sn:02d}/{nm}",
                                             res="3840x2160", score=2100, quality="WEBDL-2160p"))
    return rows


def _big_row(lib, app, item, file_id, title, year, season, ext, size, rt, codec, group, name, path, res="1920x1080",
             score=None, quality=None):
    return {"lib": lib, "app": app, "item": item, "file": file_id, "title": title, "year": year, "season": season,
            "tmdb": ext if app == "radarr" else None, "tvdb": ext if app == "sonarr" else None, "size": size,
            "hours": round(rt / 60, 3), "codec": codec, "video": "HEVC" if codec == "x265" else "AVC", "res": res,
            "hdr": "DV HDR10" if res.startswith("3840") else "", "audio": "EAC3 5.1",
            "score": score if score is not None else LEGACY_SCORE[group] if group in LEGACY_SCORE else
            ({"Prof": 5200, "SEV": 4700, "QxR": 3700}.get(group, 2700) if codec == "x265" else 1800),
            "quality": quality or ("Bluray-1080p" if app == "radarr" else "WEBDL-1080p"), "path": path}


# ---- the big variant, one function per area of the page. P01 fills the fleet, the jobs, the plan and Apply state
# and the safety checks; the other areas are hooks a later change fills with the states real libraries have.
def big_fleet(svc, sd):
    """Apps: every library at a current version with the Allowed Hosts warning, the Lidarr (read only), the
    archived copy (an old Readarr whose key no longer works), the 4K pairs' coverage"""
    def matrix(n):
        uhd = n.endswith("4k")
        return {"profile": "2160p" if uhd else "1080p", "cutoff": "Remux-2160p" if uhd else "Bluray-1080p",
                "upgrades": True, "min_score": 0 if uhd else -1000, "until_score": 10000 if uhd else 5600, "min_upgrade": 100,
                "naming_codec": True, "naming_group": True, "downloadPropersAndRepacks": "doNotPrefer",
                "recycleBin set": True, "recycleBinCleanupDays": 7, "rssSyncInterval": 15,
                "minimumFreeSpaceWhenImporting": 10000, "copyUsingHardlinks": True, "roots": 1, "tags": 1}
    insts = {}
    for n in UI:
        insts[n] = {"app": APP[n], "version": BIG_VERSIONS[APP[n]], "ui": UI[n], "health": [dict(ALLOWED_HOSTS)],
                    "findings": [], "protected": n in BIG_READ_ONLY, "matrix": matrix(n), "profiles": profiles(n)}
    insts["lidarr"] = {"app": "lidarr", "version": BIG_VERSIONS["lidarr"], "ui": "http://192.168.1.10:8686",
                       "health": [dict(ALLOWED_HOSTS)], "findings": [], "read_only": True,
                       "settings": {"naming": {"standardTrackFormat": "{Album Title}/{track:00} {Track Title}"},
                                    "mediamanagement": {"copyUsingHardlinks": True, "recycleBin": ""}}}
    insts[BIG_ARCHIVE] = {"app": "readarr", "read_only": True, "health": [], "findings": [
        {"sev": "warn", "check": "unreachable", "msg": "not read: GET /system/status: HTTP 401 Unauthorized"}]}
    fl = T.read_json_quiet(os.path.join(sd, "fleet.json")) or {}
    pr = dict(fl.get("prowlarr") or {}, version=BIG_VERSIONS["prowlarr"], health=[dict(ALLOWED_HOSTS)])
    pr["sync"] = [{"arr": n, "state": "ok"} for n in UI if n not in BIG_READ_ONLY] + \
        [{"arr": n, "state": "no app"} for n in BIG_READ_ONLY]
    shared = sum(1 for k in BIG_INDEX if k[0] == "radarr-4k")
    hd_only = sum(1 for k in BIG_INDEX if k[0] == "radarr") + len(MOVIES) - shared
    wj(os.path.join(sd, "fleet.json"), dict(
        fl, at=at(0, 1, 20), instances=insts, unreachable=[BIG_ARCHIVE],
        connect_errors={BIG_ARCHIVE: "HTTP 401 Unauthorized"}, drift=[], prowlarr=pr,
        coverage=[{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 0, "only_4k_titles": [], "only_hd": hd_only,
                   "only_hd_titles": ["Alien (1979)", "Arrival (2016)", "Drive (2011)"]},
                  {"uhd": "sonarr-4k", "hd": "sonarr", "only_4k": 0, "only_4k_titles": [],
                   "only_hd": sum(1 for k in BIG_INDEX if k[0] == "sonarr") - BIG_4K_SHARED_TV,
                   "only_hd_titles": ["Breaking Bad (2008)", "Fargo (2014)"]}]))
    big_fleet_findings(sd)


def big_fleet_findings(sd):
    """Apps: what a real fleet check finds besides Prowlarr. Eleven warnings over the libraries (with the archived
    copy's one: twelve), one of them ending in a "(reason)" clause; folder names with commas in them; the naming
    setting split two, two and one between the HD Radarr libraries (no majority), one side over 150 characters long;
    the download clients with stalled torrents and downloads in post-processing; a 4K library with ten titles that have no 1080p copy. 8.3 for 2.x"""
    fl = T.read_json_quiet(os.path.join(sd, "fleet.json")) or {}
    insts = fl.get("instances") or {}
    ix_off = [x[0] for x in BIG_INDEXERS if x[1] == "torrent" and x[2]]
    for n in ("radarr", "radarr-kids", "radarr-anime", "radarr-classics", "sonarr", "sonarr-docs"):
        insts[n]["findings"].append(T.finding(
            "warn", "indexer-blocklist", f"Reject Blocklisted Torrent Hashes is off on {len(ix_off)} indexers: "
            f"{', '.join(ix_off)} (a removed release can come straight back under another name)",
            T.reject_blocklisted_fix(True, False), names=ix_off,
            ref={"prowlarr": "all", "indexers": [k + 1 for k, x in enumerate(BIG_INDEXERS) if x[1] == "torrent" and x[2]][:20]}))
    # V17: a Read only library's profile whose cutoff score its formats can never reach: Apps offers the one-setting
    # fix (Set it to what the formats reach…), as arrtool's fleet check words it
    insts["radarr-docs"]["findings"].append(T.finding(
        "warn", "cutoff-score", "profile 'HD-1080p': upgrade until score 9000 is above the 6200 its formats can reach "
        "together, so it never stops upgrading", "Lower Upgrade Until Custom Format Score: Settings → Profiles",
        ref={"profile": 4, "cutoff": 9000, "max": 6200}))
    q_ = ((insts["radarr-docs"].get("profiles") or {}).get("quality") or [])
    if q_ and not any(x.get("id") == 4 for x in q_):            # the profile it names is on the Profiles page too
        insts["radarr-docs"]["profiles"]["quality"] = q_ + [dict(q_[0], id=4, name="HD-1080p", until_score=9000)]
    for n, free in (("radarr", 61), ("sonarr", 61), ("sonarr-daily-news-and-talk", 61)):
        insts[n]["findings"].append(T.finding(
            "warn", "root-free", f"root folder /data/media/{n}/ has {free} GB free: below 100 GB Radarr/Sonarr soon refuses "
            f"imports (minimum free space when importing is {T.mb_words(10000)})",
            "Free space on the array, or lower Minimum Free Space: Settings → Media Management"))
    for a, b in (("radarr-kids", "radarr-anime"), ("radarr-anime", "radarr-kids")):
        insts[a]["findings"].append(T.finding("warn", "recycle-shared", f"recycle bin /data/recycle/movies is shared "
                                                                        f"with {b}", "Give each app its own folder: Settings → Media "
                                                                        "Management → Recycling Bin"))
    folders = ["Crimson, Harbor (2004)", "Salt, Iron and Glass (1998)", "Quiet Valley (2011)",
               "Twin, Paper Lantern (1987)", "Velvet Signal (2019)"]
    insts["radarr"]["findings"].append(T.finding(
        "info", "unmapped-folders", f"{len(folders)} folders in the root folders that no title owns: "
        + ", ".join(folders), "Library Import, or move them out (never deleted by this tool)", names=folders))
    long_fmt = ("{Movie CleanTitle} {(Release Year)} {edition-{Edition Tags}} {[Custom Formats]}{[Quality Full]}"
                "{[MediaInfo VideoDynamicRangeType]}{[HDR]}{-Release Group}")      # over 150 characters
    short_fmt = "{Movie Title} ({Release Year}) {Quality Full}"
    # the HD Radarr libraries split two against two, with a fifth on its own: no majority (the 4K one is compared
    # only with 4K libraries, as the settings matrix does)
    for i, n in enumerate(sorted(x for x in insts if APP.get(x) == "radarr" and not x.endswith("4k"))):
        insts[n]["settings"] = {"standardMovieFormat": "{Movie Title} {Quality Full}" if i == 4 else
                                long_fmt if i % 2 else short_fmt, "copyUsingHardlinks": True, "rssSyncInterval": 15}
    insts["radarr-4k"]["settings"] = {"standardMovieFormat": long_fmt, "copyUsingHardlinks": True,
                                      "rssSyncInterval": 15}
    for n in insts:
        insts[n]["findings"].sort(key=lambda x: T.SEV_ORDER.get(x["sev"], 3))
    fl["drift"] = T.sibling_drift(insts)
    # 1.1.3 (APPS-1): what the Apps check says about qBittorrent's own settings
    fl["qbit"] = {"version": "v5.1.2", "connection_status": "connected", "findings": T.qbit_lint(
        {"excluded_file_names_enabled": True, "auto_tmm_enabled": True}, {}, {"up_limit": 20 * 1024}, {})}
    fl["download_clients"] = [
        {"kind": "qbit", "client": "qBittorrent", "version": "v5.1.2", "ok": True, "connection": "connected",
         "queue": 37, "downloading": 9, "stalled": 4, "free_gb": 1123.0},
        # SABnzbd (its block set on Settings after the Usenet check last ran: big_tasks) with three downloads still
        # unpacking: the row's stalled / post-processing count
        {"kind": "sab", "client": "SABnzbd", "ok": True, "version": "4.5.2", "connection": "downloading",
         "queue": 6, "downloading": 4, "post_processing": 3, "free_gb": 1123.0}]
    gone = [big_name(BIG_SIZES["radarr"][0] + i, 1) for i in range(10)]
    # P25 (3.F37): the 4K-only examples are titles of radarr-4k (their 1080p copy gone), with their ids there, so
    # each links its title page as the 1080p side's do
    gone_ids = {}
    for i, (t, y) in enumerate(gone):
        k4 = BIG_SIZES["radarr"][1] + BIG_SIZES["radarr"][0] + i + 50000
        BIG_INDEX[("radarr-4k", k4)] = {"title": t, "year": y, "id": 980000 + i, "rt": 120}
        gone_ids[f"{t} ({y})"] = k4
    t4 = sorted(gone_ids)
    fl["coverage"] = [dict(c, only_4k=10, only_4k_titles=t4, only_4k_ids=[gone_ids[t] for t in t4])
                      if c.get("uhd") == "radarr-4k" else c for c in fl.get("coverage") or []]
    # P25 (3.F37): the 1080p-only examples are real titles of the 1080p library (no 4K copy), with their ids, as
    # arrtool's coverage() writes them: each links its title page, "and N more" after them
    for c in fl["coverage"]:
        hd, uhd = c.get("hd"), c.get("uhd")
        has4k = {(BIG_INDEX[k]["title"], BIG_INDEX[k]["year"]) for k in BIG_INDEX if k[0] == uhd}
        ex = sorted((f"{v['title']} ({v['year']})", k[1]) for k, v in BIG_INDEX.items()
                    if k[0] == hd and (v["title"], v["year"]) not in has4k)[:30]
        if ex:
            c["only_hd_titles"], c["only_hd_ids"] = [t for t, _ in ex], [i for _, i in ex]
        # 1.0.9 item 8: how each example's other side was looked up, and one title whose 1080p copy sits under
        # another entry (Radarr matched its folder to another movie), as arrtool's coverage() writes them
        idw = "TVDb" if str(uhd).startswith("sonarr") else "TMDb"
        c["matched_by"] = idw
        for side in ("4k", "hd"):
            c[f"only_{side}_lookup"] = [f"{idw} {70000 + i}: none; IMDb: none; folder: none; title and year: none"
                                        for i, _ in enumerate(c.get(f"only_{side}_titles") or [])]
        if uhd == "radarr-4k":
            c["elsewhere"] = 1
            c["elsewhere_titles"] = [{"uhd_title": "Night Harbor (2004)", "uhd_id": None, "uhd_key": 81234,
                                      "hd_title": "Night Harbor: The Making Of (2004)", "hd_id": None, "hd_key": 91234,
                                      "how": "TMDb 81234: none; IMDb: none; folder: Night Harbor: The Making Of "
                                             "(2004), TMDb 91234"}]
    wj(os.path.join(sd, "fleet.json"), fl)


# ---- P02 (8.3): the states real libraries have. Every report below has the shape arrtool writes it in (the shapes
# are built with arrtool's own functions where it has one: prowlarr_report, indexer_health, sibling_drift,
# scorecard_table, ...). Each block names the review issues it serves. The numbers agree on purpose, except where a
# comment says they differ on purpose (a report from before the Apply, a scorecard 19 hours old).
class _MemClient:
    """an app's GET answers from memory, for arrtool's report builders (prowlarr_report, indexer_health): nothing is
    sent anywhere"""

    def __init__(self, answers, base=""):
        self.answers, self.base = answers, base

    def get(self, path):
        return self.answers.get(str(path).split("?", 1)[0], [])


def _with_clock(t, fn, *a, **k):
    """run an arrtool writer as if it were `t` (its journals stamp now())"""
    old = T.now
    T.now = lambda: t
    try:
        return fn(*a, **k)
    finally:
        T.now = old


# Prowlarr's thirteen indexers (made-up names): (name, protocol, enable, priority, queries, rss, failed, grabs,
# avg ms, tags). Five are off: two of them have lost their definition, one is the indexer failing for 219 hours that
# the page turned off (Activity holds that write), two the owner turned off long ago. 8.3: 2.x, 3.x
BIG_INDEXERS = [
    ("UsenetPrime", "usenet", True, 10, 9120, 3040, 12, 410, 640, ["hd"]),
    ("NZBVault", "usenet", True, 15, 8410, 2800, 30, 352, 990, ["hd"]),
    ("Orbit NZB", "usenet", True, 20, 7230, 2410, 2650, 96, 5210, ["hd"]),
    ("TorrentHub", "torrent", True, 25, 9800, 3260, 80, 214, 1730, ["hd"]),
    ("Pinewood NZB", "usenet", True, 25, 6020, 2010, 20, 141, 880, ["hd"]),
    ("Lumen Torrents", "torrent", True, 30, 5810, 1940, 61, 88, 2410, ["hd"]),
    ("Copperfield NZB", "usenet", True, 30, 4400, 1470, 15, 0, 1210, ["hd"]),
    ("Meridian Torrents", "torrent", True, 35, 3920, 1310, 44, 37, 2980, ["hd"]),
    ("Harborline", "torrent", False, 25, 2210, 740, 2950, 3, 8400, []),
    ("DriftNZB", "usenet", False, 40, 0, 0, 0, 0, None, []),
    ("SignalBay", "torrent", False, 40, 0, 0, 0, 0, None, []),
    ("OpenTracker", "torrent", False, 50, 0, 0, 0, 0, None, []),
    ("Quarry Tracker", "torrent", False, 50, 0, 0, 0, 0, None, []),
]
BIG_NODEF = ("DriftNZB", "SignalBay")
BIG_FAILING = "Harborline"                 # failing for 219 h when the Apps check ran; the page then turned it off
BIG_FAILING_H = 219


def _big_prowlarr_answers(when_ts):
    """Prowlarr's GET answers as the Apps check read them, `when_ts` its run time"""
    ixs = [{"id": i + 1, "name": n, "protocol": p, "enable": on, "priority": pr, "tags": [1] if tags else [],
            "privacy": "public" if p == "torrent" else "private",
            "fields": [{"name": "baseUrl", "value": f"https://{n.lower().replace(' ', '')}.example"}]}
           for i, (n, p, on, pr, q, rss, fail, gr, ms, tags) in enumerate(BIG_INDEXERS)]
    stats = {"indexers": [{"indexerId": i + 1, "numberOfQueries": q, "numberOfRssQueries": rss,
                           "numberOfFailedQueries": fail, "numberOfFailedRssQueries": 0, "numberOfGrabs": gr,
                           "numberOfAuthQueries": 0, "averageResponseTime": ms,
                           "numberOfFailedGrabs": gr // 6 if p == "torrent" else 0}
                          for i, (n, p, on, pr, q, rss, fail, gr, ms, tags) in enumerate(BIG_INDEXERS)]}
    k = next(i + 1 for i, x in enumerate(BIG_INDEXERS) if x[0] == BIG_FAILING)
    iso_ = lambda s: datetime.datetime.utcfromtimestamp(s).strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731
    status = [{"indexerId": k, "initialFailure": iso_(when_ts - BIG_FAILING_H * 3600 - 600),
               "mostRecentFailure": iso_(when_ts - 900),
               # Prowlarr's backoff ran out between the Apps check and now: the page reads a time in the past
               "disabledTill": iso_(when_ts + 40 * 60)}]
    health = [dict(ALLOWED_HOSTS),
              {"source": "IndexerNoDefinitionCheck", "type": "error",
               "message": f"Indexers have no definition and will not work: {', '.join(BIG_NODEF)}. Please remove "
                          "and (or) re-add to Prowlarr", "wikiUrl": "https://wiki.servarr.com/"}]
    apps = [{"id": i + 1, "name": n, "implementation": APP[n].capitalize(), "syncLevel": "fullSync",
             "tags": [1] if n in ("radarr-4k", "sonarr-4k") else [],
             # one app has Prowlarr's own Reject Blocklisted on already; the others' is off
             "fields": [{"name": "baseUrl", "value": UI[n]},
                        {"name": T.PROWLARR_APP_REJECT_FIELD, "value": n == "sonarr-docs"}]}
            for i, n in enumerate(n for n in UI if n not in ("radarr-docs", "sonarr-kids"))]
    return {"/health": health, "/indexer": ixs, "/applications": apps, "/tag": [{"id": 1, "label": "hd"}],
            "/indexerstatus": status, "/indexerstats": stats}


def big_prowlarr(svc, sd):
    """Apps and Indexers: Prowlarr's thirteen indexers (five off, two with no definition named by one health error,
    one failing for 219 hours that the page already turned off), the same indexer-tags finding eight times, and a
    scorecard 19 hours old that disagrees with the Apps check. 8.3 for 2.x, 3.x, 4.x (Apps, Indexers)"""
    fl = T.read_json_quiet(os.path.join(sd, "fleet.json")) or {}
    when = S.parse_iso(fl.get("at")) or NOW
    when_ts = time.mktime(when.timetuple())
    ans = _big_prowlarr_answers(when_ts)
    pcli = _MemClient(ans, "http://192.168.1.10:9696")
    arrs = {n: (_MemClient({"/indexer": [{"id": i + 1, "name": f"{x[0]} (Prowlarr)", "priority": x[3]}
                                         for i, x in enumerate(BIG_INDEXERS) if x[2]]}), APP[n], UI[n])
            for n in UI if n not in BIG_READ_ONLY}
    findings, summ = T.prowlarr_report(pcli, arrs, 6, when_ts)
    ih = T.indexer_health(pcli, 30, 3000, 0.2, None, when_ts)
    findings = sorted(findings + T.indexer_health_findings(ih), key=lambda x: T.SEV_ORDER.get(x["sev"], 3))
    pr = dict(summ, name="prowlarr", version=BIG_VERSIONS["prowlarr"], findings=findings, indexer_health=ih)
    pr["sync"] = [dict(r, state="no app") if r["arr"] in BIG_READ_ONLY else r for r in pr["sync"]] + \
        [{"arr": n, "app": APP[n], "state": "no app", "missing": [], "extra": [], "local": [], "priority": []}
         for n in BIG_READ_ONLY]
    fl["prowlarr"] = pr
    T.prowlarr_reject_refs(fl.get("instances") or {}, pr["sync"])
    wj(os.path.join(sd, "fleet.json"), fl)
    big_scorecard(svc, sd)


def big_reports(svc, sd):
    """Indexers and Queue: the three weekly read-only reports (1.0.5), each run last Sunday. RSS load: two libraries
    grabbed nothing in 30 days (one already has RSS off); the blocklist by reason, with entries from an indexer no
    longer set up and two good releases blocked only for being stalled or slow; removals queue cleaning may regret (two of nine
    scored higher than what came in later) and hours from grab to removal per indexer"""
    libs = sorted(n for n, c in (svc.cfg.get("instances") or {}).items()
                  if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr") and n not in BIG_READ_ONLY)
    br = random.Random(31)
    t = NOW - datetime.timedelta(days=2, hours=3)
    load = {}
    for i, n in enumerate(libs):
        app = svc.cfg["instances"][n]["app"]
        iv = 0 if i == 3 else 15 if app == "radarr" else 30
        rss = 4 if app == "radarr" else 5
        grabs = 0 if i in (2, 3) else br.randint(12, 140)
        load[n] = {"app": app, "monitored": br.randint(80, 1900), "rss_interval": iv, "rss_indexers": rss,
                   "rss_calls_per_day": round(1440 / iv * rss) if iv else 0, "grabs_30d": grabs,
                   "idle": bool(grabs == 0 and iv)}
    wj(os.path.join(sd, "load-report.json"), {"at": t.isoformat(timespec="seconds"), "instances": load})
    idle = sum(1 for v in load.values() if v["idle"])
    _job(svc, "load-report", 51, 0, f"LOAD REPORT: {sum(v['rss_calls_per_day'] for v in load.values())} RSS "
                                    f"calls/day; {idle} idle librar{'y' if idle == 1 else 'ies'}", 22)
    bl = {}
    for i, n in enumerate(libs[:3]):
        app = svc.cfg["instances"][n]["app"]
        reasons = [["queue-clean: stalled", 14 - 3 * i], ["queue-clean: fake", 6 - i],
                   ["Manually marked as failed", 9 + i], ["queue-clean: not_upgrade", 3], ["queue-clean: malware", 1]]
        stalled = [] if i else [
            {"release": "Arrival.2016.1080p.BluRay.DDP5.1.x265-SEV", "tier": "Tier 1", "date": utc(9), "id": 4121,
             "item": 8, "title": "Arrival", "protocol": "torrent", "message": "stalled for 26 h"},
            {"release": "Heat.1995.1080p.BluRay.DTS.x265-TAoE", "tier": "Tier 2", "date": utc(13), "id": 4087,
             "item": 1, "title": "Heat", "protocol": "torrent", "message": "stalled for 31 h"}]
        bl[n] = {"count": sum(k for _, k in reasons), "by_reason": reasons,
                 "by_indexer": [["TorrentHub", 19 - i], ["Lumen Torrents", 8], ["Orbit NZB", 6], ["OldTracker", 4]],
                 "indexer_gone": {"OldTracker": 4} if i == 0 else {}, "stalled_good_tier": stalled}
    wj(os.path.join(sd, "blocklist-report.json"), {"at": t.isoformat(timespec="seconds"), "instances": bl})
    _job(svc, "blocklist-report", 50.9, 0, f"BLOCKLIST REPORT: {sum(v['count'] for v in bl.values())} entries on "
                                          f"{len(bl)} libraries; 2 good-tier stalled or slow", 9)
    rows = {libs[0]: [], libs[1]: []}
    plan = [(libs[0], "Arrival", "Arrival.2016.1080p.BluRay.DDP5.1.x265-SEV", "stalled", "TorrentHub", 1850,
             "Arrival.2016.1080p.WEB-DL.DDP5.1.H.264-NTb", 650),
            (libs[0], "Heat", "Heat.1995.1080p.BluRay.DTS.x265-TAoE", "stalled", "Lumen Torrents", 1700,
             "Heat.1995.1080p.BluRay.x264-NTG", 900),
            (libs[0], "Dune", "Dune.2021.1080p.WEB.H264-FAKE.exe", "malware", "Orbit NZB", -10000,
             "Dune.2021.1080p.BluRay.x265-QxR", 2100),
            (libs[1], "Severance S02E03", "Severance.S02E03.1080p.WEB.x265-FAKE", "fake", "Orbit NZB", 400,
             "Severance.S02E03.1080p.ATVP.WEB-DL.DDP5.1.x265-Prof", 1900)]
    for k, (n, title, rel, cat, ix, sc, fin, fsc) in enumerate(plan):
        rows[n].append({"at": at(12 + k), "instance": n, "title": title, "release": rel, "category": cat,
                        "detail": "", "indexer": ix, "score": sc, "tier": None, "added": utc(12 + k, 6),
                        "protocol": "torrent", "final": fin, "final_score": fsc, "regret": sc > fsc})
    for k in range(5):
        rows[libs[1]].append({"at": at(20 + k), "instance": libs[1], "title": f"Some Show S01E0{k + 1}",
                              "release": f"Some.Show.S01E0{k + 1}.1080p.WEB.x264-FAKE", "category": "fake",
                              "detail": "", "indexer": "Orbit NZB", "score": 100, "tier": None,
                              "added": utc(20 + k, 1), "protocol": "usenet",
                              "final": f"Some.Show.S01E0{k + 1}.1080p.WEB.x265-Prof", "final_score": 1900,
                              "regret": False})
    reg = {n: {"rows": r, "regrets": sum(1 for x in r if x["regret"]),
               "hours_to_removal_median": {"TorrentHub": 26.4, "Lumen Torrents": 31.0, "Orbit NZB": 0.6}
               if n == libs[0] else {"Orbit NZB": 0.4}} for n, r in rows.items()}
    n_rem = sum(len(r) for r in rows.values())
    n_reg = sum(v["regrets"] for v in reg.values())
    wj(os.path.join(sd, "removal-regret.json"), {"at": t.isoformat(timespec="seconds"), "removals": n_rem,
                                                 "instances": reg})
    _job(svc, "removal-regret", 50.8, 0, f"REMOVAL REGRET: {n_reg} of {n_rem} removal(s) scored above what came in "
                                        "later", 14)


def big_scorecard(svc, sd):
    """the scorecard as its run 19 hours ago left it: it disagrees with the newer Apps check (other query counts, a
    "slow" and a "backed off" flag with a time already past), an enabled indexer whose grabs import 28% of the time
    (Orbit NZB) and that Prowlarr still tries before better ones, so five get a suggested priority (the others have too
    few finished grabs), release groups with no result yet and
    groups that are only a piece of a name. 8.3 for 4.x (Indexers)"""
    br = random.Random(23)
    t0 = NOW - datetime.timedelta(hours=19)
    rows = []
    # (indexer, grabs, imported share, failed share) -> one row per grab, as score_grabs makes them
    plan = [("UsenetPrime", 214, 0.94, 0.03), ("NZBVault", 167, 0.9, 0.05), ("TorrentHub", 121, 0.78, 0.04),
            ("Orbit NZB", 58, 0.35, 0.62), ("Pinewood NZB", 77, 0.88, 0.06), ("Lumen Torrents", 41, 0.7, 0.1),
            ("Harborline", 14, 0.5, 0.36), ("DriftNZB", 9, 0.67, 0.22)]
    # groups as grabs carry them (never one of Optimizearr's own LEGACY labels: those are given to files after import)
    groups = ["Prof", "SEV", "QxR", "TAoE", "FLUX", "NTb", "CtrlHD", "NTG", "DDP5", "H", "x265", "AAC2"]
    for ix, n, ok, bad in plan:
        for k in range(n):
            g = groups[(k * 7 + len(ix)) % len(groups)]
            r = br.random()
            res = "imported" if r < ok else "failed" if r < ok + bad else "pending"
            row = {"instance": "radarr" if k % 3 else "sonarr", "app": "radarr" if k % 3 else "sonarr",
                   "at": (t0 - datetime.timedelta(hours=k * 3)).isoformat(timespec="seconds"),
                   "title": f"Some.Title.{k}.1080p.BluRay.x265-{g}", "indexer": ix, "group": g,
                   "codec": "x265" if g in ("Prof", "SEV", "QxR", "TAoE", "x265") else "x264", "result": res}
            if res == "imported":
                row["hours"] = round(0.2 + br.random() * 6, 2)
            rows.append(row)
    # groups seen only in grabs that haven't finished: a row with no result
    for g in ("NovaEnc", "Vyndros"):
        rows.append({"instance": "sonarr", "app": "sonarr", "at": at(0, 20), "title": f"Some.Show.S01E01.1080p.WEB."
                     f"x265-{g}", "indexer": "UsenetPrime", "group": g, "codec": "x265", "result": "pending"})
    # one group's grabs spread over cut-off pieces of its name (release titles the scorecard couldn't parse whole):
    # the page leaves the pieces out and says so. P15 (1.F33)
    for k, g in enumerate(("N", "Nor", "Nort", "Northlight", "Northlight")):
        rows.append({"instance": "radarr", "app": "radarr", "at": at(1, k), "title": f"Some.Film.{k}.1080p.BluRay."
                     f"x265-{g}", "indexer": "NZBVault", "group": g, "codec": "x265", "result": "imported",
                     "hours": 1.5})
    ix = T.scorecard_table(rows, "indexer")
    grp = T.scorecard_table(rows, "group")
    # Prowlarr's numbers as the scorecard read them then (not the Apps check's, run since)
    old = {x[0]: x for x in BIG_INDEXERS}
    for r in ix:
        o = old.get(r["indexer"])
        r["priority"] = o[3] if o else None
        r["prowlarr"] = {"queries": int(o[4] * 0.97), "grabs": o[7], "failed_queries": o[6], "avg_ms": o[8]} \
            if o else None
    pri = T.suggest_priorities(ix)
    for r in ix:
        r["suggest"] = pri.get(r["indexer"])
    flags = {"Orbit NZB": ["SLOW", "FAILING"], "Harborline": ["DISABLED", "FAILING"]}
    ih = {"days": 30, "slow_ms": 3000, "fail_share": 0.2, "cloudflare_unmatched": [], "rows": [
        {"name": n, "id": i + 1, "enable": on or n == BIG_FAILING, "privacy": None, "protocol": p, "priority": pr,
         "avg_ms": ms, "queries": int(q * 0.97), "rss_queries": rss, "auth_queries": 0, "grabs": gr,
         "failed_queries": int(fail * 0.97), "failed_grabs": gr // 6 if p == "torrent" else 0,
         "fail_share": round(int(fail * 0.97) / (int(q * 0.97) + rss), 3) if q else None,
         "flags": flags.get(n, []), "cloudflare": [],
         **({"disabled_till": (datetime.datetime.utcnow() - datetime.timedelta(hours=2)).strftime(
             "%Y-%m-%dT%H:%M:%SZ")} if n == BIG_FAILING else {})}
        for i, (n, p, on, pr, q, rss, fail, gr, ms, tags) in enumerate(BIG_INDEXERS)]}
    wj(os.path.join(sd, "scorecard.json"), {"at": t0.isoformat(timespec="seconds"), "days": 30, "grabs": len(rows),
                                            "indexers": ix, "groups": grp[:300], "lq_candidates": [],
                                            "indexer_health": ih})
    flagged = sum(1 for r in ih["rows"] if r["flags"])
    _job(svc, "scorecard", 19, 0, f"SCORECARD: {len(ix)} indexer(s), {len(grp)} group(s), 0 LQ candidate(s), "
                                  f"{flagged} flagged Prowlarr indexer(s)", 44)


def _job(svc, name, hours, rc, summary, dur=30, runs=None, log_runs=None, log_lines=None):
    """a job's last result as the scheduler stores it (service.run_job): its run dots worked out the same way, and
    its log with one ===== line a run. runs: hours ago of earlier runs (oldest first, each with this rc and summary);
    log_runs: how many of the newest runs the log still holds (an older log was rotated away); log_lines: the last
    run's printed lines"""
    t = NOW - datetime.timedelta(hours=hours)
    j = {"last": t.isoformat(timespec="seconds"), "rc": rc, "duration": dur, "summary": summary, "fails": 0}
    kind = "setup" if S.needs_setup(j) else "findings" if rc or S.report_findings(name, summary) else "ok"
    starts = [NOW - datetime.timedelta(hours=h) for h in (runs or [])] + [t]
    j["runs"] = [{"at": s.isoformat(timespec="seconds"), "rc": rc, "kind": kind} for s in starts][-S.JOB_RUNS_KEPT:]
    if name == "verify":
        j["passed"] = j["last"] if rc == 0 else None
    svc.jobs[name] = j
    keep = starts[-(log_runs or len(starts)):]
    with open(os.path.join(svc.state_dir, "logs", f"{name}.log"), "w") as fh:
        for s in keep:
            fh.write(f"\n===== {s:%Y-%m-%d %H:%M:%S} arrtool {name} (demo: answered from memory)\n")
            fh.write("\n".join(stamped(log_lines if (log_lines and s == t) else [summary], s)) + "\n")
    return j


def big_tasks(svc, sd):
    """Tasks and Status: results that mislead today when read alone. The Apps check found warnings and a health error
    but exit 0 (nothing new); the upgrade report found loops but exit 0; drift found differences before the last
    Apply; the Plex snapshot read no library; the Usenet check and the integrity scan need setting up (the scan's
    Folders are set now, after it ran); the scorecard flagged indexers with no To fix row; the config check's log is
    long; one job keeps seven run dots while its log holds two runs. Leaving Soon is off (no result of its own).
    8.3 for 1.x (Tasks, Status)"""
    for p in (os.path.join(sd, T.LEAVING_SOON_REPORT),):
        if os.path.exists(p):
            os.remove(p)
    shutil.rmtree(os.path.join(sd, "journals"), ignore_errors=True)
    svc.jobs["leaving-soon"] = {}                 # never ran: the job is off
    fl = T.read_json_quiet(os.path.join(sd, "fleet.json")) or {}
    cnt = collections.Counter()
    for v in (fl.get("instances") or {}).values():
        cnt.update(f["sev"] for f in v.get("findings") or [])
        cnt["health_error"] += sum(1 for h in v.get("health") or [] if h.get("type") == "error")
    pr = fl.get("prowlarr") or {}
    cnt.update(f["sev"] for f in pr.get("findings") or [])
    cnt["health_error"] += sum(1 for h in pr.get("health") or [] if h.get("type") == "error")
    _job(svc, "fleet", 1.3, 0, f"FLEET: {cnt['danger']} danger, {cnt['warn']} warning(s), {cnt['health_error']} "
                               f"health error(s) on {len(fl.get('instances') or {})} instance(s), 0 new", 71)
    # (the upgrade report's loops: big_agree, once big_upgrades wrote its report)
    # drift ran before the Apply (50 minutes ago): its differences were what the Apply then sent
    _job(svc, "drift", 3, 1, "DRIFT: radarr: 48 difference(s) from desired state", 39,
         log_lines=["DRIFT:", "  radarr: 48 difference(s) from desired state"])
    _job(svc, "plex-snapshot", 6, 0, "PLEX SNAPSHOT: 0 item(s) in 0 section(s)", 4)
    # the Usenet check ran before its sab block was set on Settings (Apps reads SABnzbd now): it still says to set it
    sab = ('usenet-audit needs a sab block: {"url": "http://sabnzbd:8080", "api_key_env": "SAB_API_KEY"} '
           '(SABnzbd > Config > General > API Key), or an nzbget block: {"url": "http://nzbget:6789", '
           '"user_env": "NZBGET_USER", "pass_env": "NZBGET_PASSWORD"}. Optional: path_map to check complete/ '
           'folders, only reads.')
    _job(svc, "usenet-audit", 7, 0, S.summary_of([sab]), 2, log_lines=[sab])
    # the scan ran before Folders (storage.path_map) was filled in on Settings: it still says to set it
    integ = "INTEGRITY SCAN: needs storage.path_map (Radarr and Sonarr's paths as this machine sees them); nothing scanned"
    _job(svc, "integrity-scan", 30, 2, integ, 1)
    wj(os.path.join(sd, "integrity-scan.json"), {"at": at(0, 30), "ffprobe": True, "skipped": "no storage.path_map",
                                                 "failures": []})
    # the config check: its newest run printed more than 400 lines, one ===== part per library (not a run of its
    # own), and its count line says "0 failures" (not an error)
    vlines = [x for n in sorted(UI) for x in [f"===== {n} (test title: demo)"]
              + [f"  [ok  ] {n}: test release {k}" for k in range(36)]]
    vlines += ["", f"{36 * len(UI)} parser checks, 0 failures, 0 inconclusive", "VERIFY PASSED"]
    # each printed line stamped with its time, as the service's pump writes it (only the run's own ===== line isn't)
    t_v = NOW - datetime.timedelta(hours=50 / 60)
    vlines = [f"{t_v + datetime.timedelta(seconds=i // 10):%H:%M:%S} {x}" for i, x in enumerate(vlines)]
    _job(svc, "verify", 50 / 60, 0, "VERIFY PASSED", 88, runs=[24 + 50 / 60, 48 + 50 / 60], log_lines=vlines)
    # the service's own log: an alert and the line that says it cleared (nothing is wrong now), written ahead of the
    # lines the service stamped "now", so the log reads in time order
    t_alert, t_ok = NOW - datetime.timedelta(hours=5), NOW - datetime.timedelta(hours=3)
    slog = os.path.join(svc.state_dir, "logs", "service.log")
    try:
        with open(slog, encoding="utf-8") as fh:
            later = fh.read()
    except OSError:
        later = ""
    with open(slog, "w", encoding="utf-8") as fh:
        fh.write(f"{t_alert:%m-%d %H:%M} ALERT apply from the page failed: radarr: HTTP 500\n"
                 f"{t_ok:%m-%d %H:%M} RESOLVED apply from the page failed: resolved after 2 h\n"
                 f"{t_ok:%m-%d %H:%M} config reloaded\n" + later)
    # (the audit's seven run dots and its rotated log: big_agree, once its report is written)
    svc.next = {k: S.next_run(svc.job_spec(k), NOW, S.parse_iso((svc.jobs.get(k) or {}).get("last")))
                for k in S.JOB_ORDER}


def _big_titles(lib, codec=None, n=None, skip=0):
    """the generated titles of one library (first file of each), optionally of one codec: [(file row)]"""
    seen, out = set(), []
    for r in ALL_FILES:
        if r["lib"] != lib or (lib, r["item"]) not in BIG_INDEX or r["item"] in seen:
            continue
        if codec and r["codec"] != codec:
            continue
        seen.add(r["item"])
        out.append(r)
    return out[skip:skip + n] if n is not None else out[skip:]


def _big_eps(lib, item, season=None):
    return [r for r in ALL_FILES if r["lib"] == lib and r["item"] == item and (season is None or r["season"] == season)]


def big_fix(svc, sd):
    """To fix at the scale real libraries have: hundreds of broken-file rows (one short season, low bitrates, one
    unreadable file), audio-language rows of both kinds, 349 mis-scored files from an audit made before the Apply,
    two encodes held as Remux, 18 looping titles (15 a single downgrade), new groups that are only tokens, 18
    suggested ranks, 25 requests, Dubbed and Subtitles rows over several seasons, encodes far smaller than their group,
    169 Keep ideas, and files labeled LEGACY264 / LEGACY265 / LEGACY264HQ (the legacy import tag). 8.3 for 9.x, 7.x,
    4.x (To fix, Mismatches, Ranks)"""
    big_mismatches(svc, sd)
    big_rename_plan(svc, sd)
    big_import_check(sd)
    big_groups(sd)
    big_requests(sd)
    big_subs(sd)
    big_group_audit(sd)
    big_watch(sd)


def big_mismatches(svc, sd):
    """the audit 10 hours ago (before the Apply): 349 mis-scored x265 files from the ranked groups, names that
    already carry codec and group (the formats the Apply sent score them right; the audit hasn't run since): radarr
    121, sonarr 226 (206 with no stored release name, as season packs leave them), sonarr-anime 2; two encodes
    radarr holds as Remux-1080p (their reasons from arrtool's own remux_row); and two re-encode suspects labeled
    LEGACY264 (label-imports labeled the x264 file, then it was re-encoded to HEVC in place, keeping its name).
    Each row is about its file as the title page shows it (the file's own group and name), and the title pages with
    special states (BIG_TITLE_*) are left out, so the audit and those pages never disagree. A file Optimizearr
    labeled LEGACY26x is never a mis-scored row: arrtool's audit counts only groups with an x265 rank"""
    special = {BIG_TITLE_UNREACHABLE, BIG_TITLE_ANNOUNCED, BIG_TITLE_HISTORY, BIG_TITLE_AT_CUTOFF}

    def ranked(r):
        return (r["lib"], r["item"]) not in special and r["path"].rsplit("-", 1)[-1][:-4] in TIER_OF and \
            TIER_OF[r["path"].rsplit("-", 1)[-1][:-4]].startswith("x265")

    def row(cause, r, name=None):
        g = r["path"].rsplit("-", 1)[-1][:-4]
        return {"cause": cause, "title": r["title"], "season": r["season"], "item": r["item"], "group": g,
                "tier": TIER_OF[g], "name": name or os.path.basename(r["path"])[:-4], "x264_formats": [],
                "score": 0, "monitored": True}
    rad_titles = [r for r in _big_titles("radarr", "x265") if ranked(r)]
    rad = [row("no_tier_match", r) for r in rad_titles[:121]]
    son_files = [r for r in ALL_FILES if r["lib"] == "sonarr" and r["codec"] == "x265" and r["item"] >= 3000
                 and ranked(r)]
    son = [row("no_release_name", r, name=f"{dotted(r['title'])}.S{r['season']:02d}.1080p.BluRay.x265-"
                                         f"{r['path'].rsplit('-', 1)[-1][:-4]}") for r in son_files[:206]]
    son += [row("no_tier_match", r) for r in son_files[206:226]]
    ani_files = [r for r in ALL_FILES if r["lib"] == "sonarr-anime" and r["item"] >= 3000 and ranked(r)][:2]
    ani = [row("name_lacks_group", r, name=f"{r['title']} - S{r['season']:02d}E{k + 1:02d} [Bluray-1080p][x265].mkv")
           for k, r in enumerate(ani_files)]
    # two encodes held as Remux-1080p, judged by arrtool's own remux_row: one by its codec (no release name kept),
    # one by its release name (the codec not read); each names its own group and release
    model = svc.load_model()
    remux = []
    for k, r in enumerate(rad_titles[130:132]):
        base = os.path.basename(r["path"])
        f = {"id": r["file"], "relativePath": base, "releaseGroup": r["path"].rsplit("-", 1)[-1][:-4],
             "quality": {"quality": {"name": "Remux-1080p", "source": "bluray", "modifier": "remux",
                                     "resolution": 1080}},
             "mediaInfo": {"videoCodec": "x265" if k == 0 else ""}}
        if k:
            f["sceneName"] = base[:-4]
        x = T.remux_row(model, "radarr", "radarr", f"{r['title']} ({r['year']})", r["item"], f)
        remux.append({k_: x.get(k_) for k_ in ("title", "item", "file", "season", "name", "quality", "to", "why")})
        DEMO_REMUX[("radarr", _int_or(x.get("file")))] = remux[-1]
    # re-encode suspects: HEVC on disk under a name that says x264 (mismatch_report's own test)
    reenc = [{"title": r["title"], "item": r["item"], "season": None, "group": "LEGACY264",
              "name": os.path.basename(r["path"])} for r in ALL_FILES if (r["lib"], r["item"]) in BIG_REENCODED]

    def block(app, rows, rem=(), re_=()):
        return {"app": app, "counts": dict(collections.Counter(r["cause"] for r in rows)),
                "reencode_suspects": len(re_), "rows": rows[:500], "reencode": list(re_),
                "remux_mislabeled": len(rem), "remux": list(rem)}
    inst = {"radarr": block("radarr", rad, remux, reenc), "sonarr": block("sonarr", son),
            "sonarr-anime": block("sonarr", ani)}
    # as arrtool's audit writes it: every library it checked (each one not read only), the clean ones empty
    for n, c in sorted((svc.cfg.get("instances") or {}).items()):
        if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr") and c.get("mode") != "protect":
            inst.setdefault(n, block(c["app"], []))
    wj(os.path.join(sd, "mismatches.json"), {"at": at(0, 10), "instances": inst})


def big_rename_plan(svc, sd):
    """the Naming fix's preview, made just after the audit: radarr's and sonarr's naming formats lack the codec and
    the group, the read-only and other libraries left out (each with why), and five titles to rename from the
    mis-scored list"""
    write_rename_plan(sd, svc.cfg)
    rp = T.read_json_quiet(os.path.join(sd, "rename-plan.json"))
    mm = T.read_json_quiet(os.path.join(sd, "mismatches.json"))["instances"]
    order = []
    for n, k in (("sonarr", 2), ("radarr", 3)):
        seen = set()
        for x in mm[n]["rows"]:
            if x["item"] not in seen and len(seen) < k:
                seen.add(x["item"])
                order.append({"instance": n, "id": x["item"], "title": x["title"], "monitored": True})
    rp.update(made=at(0, 9), order=order)
    wj(os.path.join(sd, "rename-plan.json"), rp)


def big_import_check(sd):
    """import-check: 460-odd rows. One sonarr season of 9 episodes all "runs 25 min, expected about 120" (the series'
    runtime is wrong in its metadata), more of the same across other series, 50 files with a low bitrate (some of
    them LEGACY264 / LEGACY264HQ), one unreadable file, and 24 audio-language rows: 12 where English is in the file
    but not first, 12 with no track in a wanted language (three-letter codes, one with a long list), one of them a
    title the Subtitles check lists as Dubbed"""
    inst = collections.defaultdict(lambda: {"checked": 0, "no_mediainfo": 0, "rows": []})

    def add(lib, r, probs, name=None, group=None):
        inst[lib]["rows"].append(dict({"title": r["title"], "year": r["year"], "season": r["season"],
                                       "file": name or os.path.basename(r["path"]), "item_id": r["item"],
                                       "file_id": r["file"], "problems": probs}, **({"group": group} if group else {})))
    short = "runs 25 min, expected about 120 (cut short, or a sample)"
    shows = _big_titles("sonarr")
    for r in _big_eps("sonarr", shows[4]["item"], 2):            # the whole short season: one show, S02, 9 episodes
        add("sonarr", r, [short])
    k = 0
    for s in shows[5:]:
        for r in _big_eps("sonarr", s["item"]):
            if k >= 380:
                break
            add("sonarr", r, [f"runs {18 + k % 9} min, expected about {45 if k % 3 else 60} (cut short, or a sample)"])
            k += 1
    for i, r in enumerate(_big_titles("radarr-kids", "x264", 50)):
        g = ("LEGACY264", "LEGACY264", "LEGACY264HQ", "FLUX", "NTb")[i % 5]
        nm = os.path.basename(r["path"]).rsplit("-", 1)[0] + f"-{g}.mkv"
        add("radarr-kids", r, [f"{0.35 + (i % 9) / 20:.2f} Mbit/s overall: small for 1080p, maybe too small: play a "
                               "minute of it"], name=nm)
    r = _big_titles("radarr-classics", "x265", 1)[0]
    add("radarr-classics", r, ["no runtime: the file may be unreadable"],
        name=os.path.basename(r["path"]).rsplit("-", 1)[0] + "-LEGACY265.mkv")
    # 1.0.6: the stored group too; the legacy-labeled ones get To fix's Let the upgrade search replace… (relabel-replace)
    for i, r in enumerate(_big_titles("radarr", "x264", 12, skip=40)):
        add("radarr", r, [f"first audio track is {('spa', 'ita', 'fre', 'ger')[i % 4]} "
                          f"({('spa', 'ita', 'fre', 'ger')[i % 4]}/eng); players start with it"],
            group=("LEGACY264", "LEGACY265", "LEGACY264HQ", "FLUX")[i % 4])
    langs = ["ita", "ger", "rus", "pol", "hun", "cze"]
    for i, r in enumerate(_big_titles("radarr", "x264", 11, skip=60)):
        add("radarr", r, [f"audio is {langs[i % 6]}; wanted English"], group=("LEGACY264", "FLUX")[i % 2])
    # the long list, and the title the Subtitles check also lists as Dubbed (big_subs)
    r = _big_titles("radarr", "x264", 1, skip=80)[0]
    add("radarr", r, ["audio is fre/ger/ita/spa/por/rus/pol/cze/hun/tur/swe/dan; wanted English"])
    BIG_DUBBED[:] = [r]
    for n, v in inst.items():
        v["checked"] = sum(1 for f in ALL_FILES if f["lib"] == n)
    wj(os.path.join(sd, "import-check.json"), {"at": at(0, 3), "days": 2, "instances": {
        n: dict(v, app=APP[n]) for n, v in sorted(inst.items())}})


BIG_DUBBED = []          # the radarr title import-check and the Subtitles check both list (big_import_check)


def big_groups(sd):
    """new release groups, some only tokens a name split leaves (a codec, a language, an audio tag), and 18 suggested
    ranks from Dictionarry's lists, 17 of them never grabbed here, some two or three letters long"""
    new = ["PixelForge", "QuietStorm", "x265", "HEVC", "GERMAN", "DDP5", "AAC2", "Lumenfall"]
    rows = [{"group": g, "new": True, "known": ["Dictionarry: Quality Tier 2"] if g == "Lumenfall" else [],
             "suggest": None, "grabs": 2 + i, "instances": ["radarr", "sonarr"][: 1 + i % 2],
             "example": f"Some.Title.2023.1080p.WEB-DL.{g}.x265-{g}" if g in ("x265", "HEVC") else
             f"Some.Title.2023.1080p.WEB-DL.DDP5.1.H.264-{g}"} for i, g in enumerate(new)]
    # 1.0.8 (item 8): a rank estimated from the grabs themselves: strong (picked in the list) and thin (not picked)
    rows[1]["estimate"] = {"tier": "t2", "strong": True, "grabs": 3, "basis": "3 grabs: x264 WEB-DL, about 2.6 GB/h",
                           "why": "an x264 encode sized like your x264 Tier 1-2 groups", "label": "x264 Tier 2"}
    rows[0]["estimate"] = {"tier": "t3", "strong": False, "grabs": 2, "basis": "2 grabs: x264 WEB-DL, about 1.4 GB/h",
                           "why": "a small x264 encode, sized like your x264 Tier 3 groups", "label": "x264 Tier 3"}
    # V17: one new group whose grab is named as an AI dub: New release groups preselects LQ, blocked for it
    rows.append({"group": "Synthvox", "new": True, "known": [], "suggest": None, "grabs": 1, "instances": ["radarr"],
                 "example": "Some.Title.2023.1080p.WEB-DL.MULTi.Ai.DDP5.1.H.264-Synthvox",
                 "ai_dub": "Some.Title.2023.1080p.WEB-DL.MULTi.Ai.DDP5.1.H.264-Synthvox"})
    new = new + ["Synthvox"]
    wj(os.path.join(sd, "groups-report.json"), {"at": at(0, 9), "days": 30, "new": new, "groups": rows})
    # known-groups.json as dict-watch writes it: {group (lower case): [{"source": "Dictionarry", "list": format}]}
    kg = {g.lower(): [{"source": "Dictionarry", "list": t}] for g, t in (
        ("Kx", "Quality Tier 3"), ("Mo", "Quality Tier 3"), ("ZQ", "Quality Tier 2"), ("Rho", "Quality Tier 3"),
        ("Ardent", "Quality Tier 1"), ("Basalt", "Quality Tier 2"), ("Cinder", "Quality Tier 3"),
        ("Dovetail", "Quality Tier 2"), ("Eventide", "Quality Tier 1"), ("Fathom", "Quality Tier 3"),
        ("Gossamer", "Quality Tier 2"), ("Halcyon", "Quality Tier 3"), ("Inkwell", "Quality Tier 2"),
        ("Juniper", "Quality Tier 1"), ("Kestrel", "Quality Tier 3"), ("Larkspur", "Quality Tier 2"),
        ("Mistral", "Quality Tier 3"), ("Nimbus", "Quality Tier 2"))}
    wj(os.path.join(sd, "known-groups.json"), {"at": at(1, 2), "groups": kg})


def big_requests(sd):
    """25 open requests: 24 for films not out yet, one waiting for approval"""
    rows = []
    for i in range(24):
        t, y = big_name(5000 + i, 3)
        rows.append({"id": 700 + i, "type": "movie", "title": t, "year": str(2027 + i % 2), "is4k": False,
                     "requested_by": "", "created": at(10 + i)[:10], "status": "approved",
                     "media_status": "processing", "seasons": [], "instances": ["radarr"],
                     "blocker": "radarr: not a sweep target: not released yet as Radarr counts it (minimum "
                                "availability: released)", "detail": []})
    t, y = big_name(5030, 3)
    rows.append({"id": 724, "type": "tv", "title": t, "year": str(y), "is4k": False, "requested_by": "",
                 "created": at(2)[:10], "status": "pending", "media_status": "unknown", "seasons": [1, 2],
                 "instances": [], "blocker": "waiting for approval in Seerr", "detail": []})
    wj(os.path.join(sd, "requests-audit.json"), {"at": at(0, 7), "days": 60, "requests": rows})


def big_subs(sd):
    """the Subtitles check: Dubbed rows over several seasons, foreign originals with no English subtitle over several
    seasons, a Specials (season 0) row, and the radarr title import-check also lists"""
    shows = _big_titles("sonarr", skip=30)

    def srow(r, seasons, audio, orig, dub, files):
        # 1.0.8: each row names its files (file id, stored group, season; capped), so the real-group low score's
        # button shows (made-up group names)
        ents = [{"file_id": int(r["item"]) * 100 + k, "group": "DemoGrp" if dub else "DemoSubGrp",
                 "season": seasons[k % len(seasons)] if seasons else None} for k in range(min(files, 3))]
        return {"title": r["title"], "year": r["year"], "id": r["item"], "audio": audio, "files": files,
                "seasons": seasons, "subs": "none", "original": orig, "dub": dub, "slug": dotted(r["title"]).lower(),
                "file_rows": ents, "files_more": max(0, files - len(ents)), "side_unchecked": 0}
    son = [srow(shows[0], [1, 2, 3], "ita", "English", True, 27), srow(shows[1], [1, 2], "ger", "English", True, 18),
           srow(shows[2], [1, 2, 3], "kor", "Korean", False, 27), srow(shows[3], [0, 1], "jpn", "Japanese", False, 10)]
    rad = [dict(srow(BIG_DUBBED[0], [], "fre", "English", True, 1), seasons=[])] if BIG_DUBBED else []
    inst = {"sonarr": {"app": "sonarr", "languages": ["English"], "bazarr": None, "checked": 1710, "need": 82,
                       "embedded": 0, "sidecar": 0, "missing": son, "note": None},
            "radarr": {"app": "radarr", "languages": ["English"], "bazarr": None, "checked": 1370, "need": 1,
                       "embedded": 0, "sidecar": 0, "missing": rad, "note": None}}
    wj(os.path.join(sd, "sub-audit.json"), {"at": at(0, 11), "instances": inst, "bazarr": {}, "profile_drift": []})


def big_group_audit(sd):
    """five encodes far smaller than their group's usual size, all from one season of one show"""
    s = _big_titles("sonarr", "x265", skip=12)[0]
    rows = [{"title": s["title"], "season": 2, "group": s["path"].rsplit("-", 1)[-1][:-4].lower(), "res": 1080,
             "codec": "x265", "gbh": round(0.21 + k * 0.02, 2), "median": 0.74, "n": 211, "norm": "show", "of": "live action",
             "file": os.path.basename(r["path"]), "item_id": r["item"], "file_id": r["file"]}
            for k, r in enumerate(_big_eps("sonarr", s["item"], 2)[:5])]
    # and two starved LEGACY265 movies (1.0.6: Let the upgrade search replace it…)
    leg = [{"title": r["title"], "year": r.get("year"), "group": "legacy265", "group_name": "LEGACY265", "res": 1080,
            "codec": "x265", "gbh": round(0.31 + k * 0.05, 2), "median": 1.9, "n": 64, "norm": "group", "of": "live action",
            "file": os.path.basename(r["path"]).rsplit("-", 1)[0] + "-LEGACY265.mkv", "item_id": r["item"],
            "file_id": r["file"]} for k, r in enumerate(_big_titles("radarr", "x265", n=2, skip=40))]
    wj(os.path.join(sd, "group-audit.json"), {"at": at(1, 2), "instances": {
        "sonarr": {"app": "sonarr", "files": sum(1 for f in ALL_FILES if f["lib"] == "sonarr"), "empty_group": 0,
                   "rows": [], "size_outliers": rows},
        "radarr": {"app": "radarr", "files": sum(1 for f in ALL_FILES if f["lib"] == "radarr"), "empty_group": 0,
                   "rows": [], "size_outliers": leg}}})


def big_watch(sd):
    """watch history's ideas: 169 titles played often enough to Keep, all in libraries with no Keep profile turned on
    (145 in radarr-classics, 24 in radarr-kids): To fix folds them into one line per library"""
    rows = []
    picks = _big_titles("radarr-classics", n=145, skip=100) + _big_titles("radarr-kids", n=24, skip=200)
    for i, r in enumerate(picks):
        rows.append({"kind": "keep", "instance": r["lib"], "app": "radarr", "id": r["item"], "title": r["title"],
                     "year": r["year"], "tmdbId": r["tmdb"], "tvdbId": None, "gb": round(r["size"] / GB, 2),
                     "gb_reclaimable": 0.0, "last_watched": at(3 + i % 40)[:10], "plays": 4 + i % 7,
                     "transcodes": 0, "profile": "1080p"})
    wj(os.path.join(sd, "watch-audit.json"), {
        "at": at(0, 13), "window_days": 365, "settings": {}, "totals": {"efficient": 0, "keep": len(rows), "transcoded_4k": 0, "rules": 0,
                                     "gb_reclaimable": 0.0}, "skipped": [], "rows": rows,
        "uhd_unplayed": big_uhd_unplayed()})


def big_uhd_unplayed():
    """Free up space's 4K copies: every ninth movie kept in radarr and in radarr-4k"""
    hd = {f["tmdb"]: f for f in ALL_FILES if f["lib"] == "radarr"}
    both = [f for f in ALL_FILES if f["lib"] == "radarr-4k" and f["tmdb"] in hd]
    return {"window_days": 730, "since": at(700)[:10], "why": "", "kept": {"played": len(both) - len(both[::9])}, "not_read": [],
            "titles": sorted(({"app": "radarr", "lib": f["lib"], "item": f["item"], "hd": "radarr", "title": f["title"],
                               "hd_item": hd[f["tmdb"]]["item"], "year": f["year"], "last": None,
                               "files": [[f["file"], f["size"]]]} for f in both[::9]), key=lambda t: -t["files"][0][1])}


def big_wanted(svc, sd):
    """Wanted: answered by wanted() from big_wanted_answer (radarr: three films dated 2028 among the missing ones and
    the collection gaps, capped at 100 with a 25-film collection; sonarr: 436 missing episodes, one show's eight
    across the first page's end, a series with 2 of its 6 episodes aired). 8.3 for 11.x (Wanted)"""


# the Wanted totals each big-demo library answers: radarr's 37 missing films and sonarr's 436 missing episodes
# (big_wanted_answer), sonarr-anime's 3 cutoff unmet (wanted()); every other library none
BIG_WANTED_MISSING = {"radarr": 37, "sonarr": 436}
BIG_WANTED_CUTOFF = {"sonarr-anime": 3}
BIG_WANTED_FOLD = 8           # one show's missing episodes that straddle the end of the first page


def big_wanted_answer(lib, page_n=1, sort="newest"):
    """the big demo's Wanted for radarr and sonarr, built from arr records by arrtool's own row and gap functions"""
    app = APP[lib]
    size = T.WANTED_PAGE
    if app == "radarr":
        recs = []
        for i, (t, y) in enumerate([big_name(6000 + k, 4) for k in range(BIG_WANTED_MISSING["radarr"])]):
            dated = i < 3
            recs.append({"id": 8000 + i, "title": t, "year": 2028 if dated else y, "monitored": True,
                         "hasFile": False, "digitalRelease": f"2028-0{i + 3}-14T00:00:00Z" if dated else
                         f"{y + 1}-05-02T00:00:00Z"})
        movies = [{"id": k, "tmdbId": v["id"]} for (n, k), v in BIG_INDEX.items() if n == "radarr"]
        cols = []
        for c in range(130):
            mine = movies[c % len(movies)]
            gap = 25 if c == 0 else 1 + c % 4
            cols.append({"title": f"The {WORDS_A[c % 30]} Collection {c + 1}", "monitored": False,
                         "movies": [{"tmdbId": mine["tmdbId"], "title": "", "year": 2001}] +
                                   [{"tmdbId": 7000000 + c * 100 + k, "title": big_name(7000 + c * 30 + k, 5)[0],
                                     "year": 1990 + k} for k in range(gap)]})
        mem = _MemClient({"/collection": cols, "/movie": movies})
        rows = [T._wanted_row("radarr", r) for r in recs]
        miss = {"total": len(rows), "rows": rows[(page_n - 1) * size:page_n * size]}
        cal = [T._wanted_row("radarr", {"id": 8100, "title": big_name(6100, 4)[0], "year": 2026, "monitored": True,
                                        "hasFile": False, "digitalRelease": at(-5)[:10] + "T00:00:00Z"})]
        return {"instance": lib, "app": app, "page": page_n, "page_size": size, "at": at(0, 0, 3), "sort": sort,
                "errors": [], "missing": miss, "cutoff": {"total": 0, "rows": []}, "calendar": cal,
                "collections": T.collection_gaps(mem), "collections_total": len(T.collection_gaps(mem, every=True))}
    shows = [k for (n, k) in BIG_INDEX if n == "sonarr"]
    recs = []
    for i in range(BIG_WANTED_MISSING["sonarr"]):
        # newest first; the eight of one show sit at 46-53, across the first page's end
        sid = shows[7] if 45 <= i < 45 + BIG_WANTED_FOLD else shows[(i // 6) % len(shows)]
        sid = shows[8] if sid == shows[7] and not 45 <= i < 45 + BIG_WANTED_FOLD else sid
        meta = BIG_INDEX[("sonarr", sid)]
        fold = 45 <= i < 45 + BIG_WANTED_FOLD
        num = BIG_WANTED_FOLD - (i - 45) if fold else 6 - i % 6          # newest first: the highest number
        recs.append({"id": 900000 + i, "seriesId": sid, "seasonNumber": 4, "episodeNumber": num,
                     "title": f"Episode {num}", "monitored": True, "hasFile": False,
                     "airDateUtc": (NOW - datetime.timedelta(days=2 + i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "series": {"title": meta["title"], "year": meta["year"]}})
    rows = [T._wanted_row("sonarr", r) for r in recs]
    two_of_six = BIG_INDEX[("sonarr", shows[9])]
    cal = [T._wanted_row("sonarr", {"id": 950000 + e, "seriesId": shows[9], "seasonNumber": 1, "episodeNumber": e,
                                    "title": f"Episode {e}", "monitored": True, "hasFile": False,
                                    "airDateUtc": (NOW + datetime.timedelta(days=7 * (e - 2))).strftime(
                                        "%Y-%m-%dT%H:%M:%SZ"),
                                    "series": {"title": two_of_six["title"], "year": two_of_six["year"]}})
           for e in range(3, 5)]
    return {"instance": lib, "app": app, "page": page_n, "page_size": size, "at": at(0, 0, 3), "sort": sort,
            "errors": [], "missing": {"total": len(rows), "rows": rows[(page_n - 1) * size:page_n * size]},
            "cutoff": {"total": 0, "rows": []}, "calendar": cal, "collections": None}


# title pages with the states real titles have (8.3 for 11.x): (library, id) -> what big_title_patch changes
BIG_TITLE_UNREACHABLE = ("radarr", 3000)      # its profile's target is above the best score its ranks give
BIG_TITLE_ANNOUNCED = ("radarr", 2990)        # announced, no file yet
BIG_TITLE_HISTORY = ("radarr", 3002)          # Renamed and Deleted in its history; twelve subtitle languages
BIG_TITLE_AT_CUTOFF = ("sonarr", 3000)        # every episode at its target, the newest scoring 0
BIG_TITLE_UNAIRED = ("sonarr", 3009)          # a new season: 2 of its 6 episodes aired (Wanted's calendar has 3, 4)


def big_title(svc, sd):
    """title pages: the announced film is a title of the library with no file (big_title_patch does the rest)"""
    BIG_INDEX[BIG_TITLE_ANNOUNCED] = {"title": "The Quiet Meridian", "year": 2027, "id": 990001, "rt": 0}


def big_title_patch(res):
    """a title page's answer for the big demo's special titles (title_info calls it)"""
    key = (res.get("instance"), res.get("id"))
    if key == BIG_TITLE_UNREACHABLE and res.get("files"):
        # a rising chain of three imports, the newest the file on disk (its group and score)
        f = res["files"][0]
        base = f["scene"].rsplit("-", 1)[0]
        res["cutoff_score"] = 9000
        res["profile_best"], res["profile_top"] = 5200, 5700       # the most its profile can give a release
        res["history"] = [
            {"date": at(2), "event": "downloadFolderImported", "release": f["scene"], "quality": f["quality"],
             "score": f["score"]},
            {"date": at(11), "event": "downloadFolderImported", "release": f"{base}-QxR", "quality": "Bluray-1080p",
             "score": demo_score(key[0], f"{base}-QxR", f["size"] * 1.2, 3700, release=True)},
            {"date": at(23), "event": "downloadFolderImported", "release": base.replace("x265", "x264") + "-FLUX",
             "quality": "WEBDL-1080p",
             "score": demo_score(key[0], base.replace("x265", "x264") + "-FLUX", f["size"] * 2, 1800, release=True)}]
    elif key == BIG_TITLE_ANNOUNCED:
        res.update(status="announced", files=[], files_total=0, size=0, path="", history=[], available=False,
                   release={"cinemas": "2027-03-12T00:00:00Z", "digital": "2027-05-04T00:00:00Z"})
    elif key == BIG_TITLE_HISTORY and res.get("files"):
        # newest first, as the arr lists it: grabbed, then on import the older file (the earlier import's release)
        # deleted as an upgrade a minute before the new one landed, then the new file renamed
        f = res["files"][0]
        f["subs"] = ["eng", "spa", "fre", "ger", "ita", "por", "dut", "swe", "dan", "nor", "fin", "pol"]
        hist = res.get("history") or []
        imp = next((h for h in hist if h.get("event") == "downloadFolderImported"), None)
        older = next((h for h in hist[1:] if h.get("event") == "downloadFolderImported"), None)
        t_imp = datetime.datetime.fromisoformat(imp["date"]) if imp else NOW - datetime.timedelta(hours=3)
        out = [{"date": (t_imp + datetime.timedelta(minutes=10)).isoformat(timespec="seconds"),
                "event": "movieFileRenamed", "release": f["name"], "quality": f["quality"]}]
        for h in hist:
            out.append(h)
            if h is imp and older:
                out.append({"date": (t_imp - datetime.timedelta(minutes=1)).isoformat(timespec="seconds"),
                            "event": "movieFileDeleted", "release": older["release"], "quality": older["quality"],
                            "reason": "Upgrade"})
        res["history"] = out
    elif key == BIG_TITLE_UNAIRED:
        sn = max([x["season"] for x in res.get("seasons") or []] or [0]) + 1
        eps = []
        for e in range(1, 7):
            air = (NOW + datetime.timedelta(days=7 * (e - 2))).strftime("%Y-%m-%dT%H:%M:%SZ")
            eps.append({"id": 3009000 + sn * 100 + e, "season": sn, "episode": e, "title": f"Episode {e}",
                        "air": air, "monitored": True, "has_file": e <= 2, "cutoff_unmet": False})
        res["episodes"] = (res.get("episodes") or []) + eps
        res["seasons"] = (res.get("seasons") or []) + [{"season": sn, "monitored": True, "files": 2, "episodes": 6,
                                                         "size": None}]
    elif key == BIG_TITLE_AT_CUTOFF:
        for e in res.get("episodes") or []:
            e["cutoff_unmet"] = False
        if res.get("files"):
            newest = max(res["files"], key=lambda f: (f.get("season") or 0, f["name"]))
            newest["score"] = 0
        # the profile's upgrade-until score, and each episode's file score as title-info gives it (episode -> file)
        res["cutoff_score"] = 2200
        by = [(S.file_episodes(f["name"]), f) for f in res.get("files") or []]
        for e in res.get("episodes") or []:
            f = next((x for k, x in by if k and k[0] == e["season"] and e["episode"] in k[1]), None)
            if e.get("has_file") and f:
                e["score"] = f["score"]
    return res


def big_upgrades(svc, sd):
    """Upgrades: 3,147 imports in 30 days, 2,888 of them upgrades saving 7,162.2 GB, a kept sample of 216 (the
    newest UPGRADE_RECENT_KEEP a library), 18 looping titles (15 of them one downgrade, 3 of those among the newest
    imports) whose 39 imports the radarr counts hold, and the upgrade search's share through the
    x264 and cf_score lanes. Built with arrtool's own space_saved and sweep_yield. 8.3 for 17.x, 16.x"""
    br = random.Random(31)
    plan = {"radarr": 1330, "sonarr": 1112, "radarr-kids": 400, "sonarr-docs": 250, "radarr-anime": 16}
    tiers = [("x265 Prof", 5200, "Prof"), ("x265 SEV", 4700, "SEV"), ("x265 QxR", 3700, "QxR")]
    olds = [("x264 Tier 1", 1800, "FLUX"), ("x264 Tier 1", 1800, "NTb"), ("x265 Tier 6", 2700, "DarQ")]
    hist, rows_by = [], {}
    k = 0
    for lib, n in plan.items():
        titles = _big_titles(lib)
        rows = []
        for i in range(n):
            r = titles[i % len(titles)]
            k += 1
            change = "new" if k % 13 == 0 and k != 13 else "up"         # 238 added, 2,870 upgrades (2,888 with the looping titles' 18)
            # some of the 238 replaced a file after all: a same-score swap (a repack, some of them larger) and one
            # whose old score isn't on record (the upgrade total and the space saved stay as they are; a downgrade
            # would be a looping title, and those are the 18 below)
            if change == "new":
                change = "same" if k % 7 == 0 or k % 11 == 0 else "?" if k % 17 == 0 else "new"
            t, sc, g = tiers[i % 3]
            ot, osc, og = olds[i % 3]
            if change == "up" and k % 50 == 0:
                ot, osc = "(no rank)", 0                                # an upgrade over a file that matched no rank
            date = NOW - datetime.timedelta(days=br.random() * 29.5)
            sz = int(r["size"] * (0.55 + br.random() * 0.2))
            sea = "" if APP[lib] == "radarr" else 1 + i % 3
            name = f"{dotted(r['title'])}.{r['year']}.1080p.BluRay.x265-{g}"
            row = {"instance": lib, "key": r["item"], "title": r["title"] + (f" S{sea:02d}" if sea else ""),
                   "date": date.isoformat(timespec="seconds"), "release": name, "codec": "x265",
                   "item": r["item"], "season": sea, "size": sz, "score": sc, "tier": t, "change": change}
            if change == "?":
                row.update(old=name.replace("x265-" + g, "x265-" + og), old_codec="x265",
                           old_size=int(sz * 1.2))
            elif change != "new":
                row.update(old=name.replace("x265-" + g, ("x264-" if og != "DarQ" else "x265-") + og),
                           old_codec="x264" if og != "DarQ" else "x265", old_score=osc if change == "up" else sc,
                           old_tier=ot if change == "up" else t,
                           old_size=int(sz * (1.6 + br.random())) if change == "up"
                           else int(sz * (0.8 if k % 7 == 0 else 1.05)))       # a larger repack grew its file
            else:
                row["old_codec"] = ""
            rows.append(row)
            if i % 3 == 0:          # the upgrade search searched it a day before
                hist.append({"at": (date - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "instance": lib, "app": APP[lib], "id": r["item"], "season": sea, "title": r["title"],
                             "lane": "x264" if i % 2 else "cf_score", "result": "grabbed"})
        rows_by[lib] = rows
    # the 18 looping titles: 15 one downgrade (x265 replaced by x264), 3 imported three times in a row
    flagged = {}
    for j, r in enumerate(_big_titles("radarr", "x265", 18, skip=300)):
        t0 = NOW - datetime.timedelta(days=20 - j % 9)
        up_ = {"date": t0.isoformat(timespec="seconds"), "release": f"{dotted(r['title'])}.{r['year']}.1080p.BluRay"
               ".x265-QxR", "score": 3700, "tier": "x265 QxR", "change": "up", "old": "", "old_score": 1800,
               "old_tier": "x264 Tier 1", "by": "arr"}
        # three of the downgrades are among the newest imports, so the Downgrades filter lists them
        dn_at = NOW - datetime.timedelta(hours=3 * (j + 1)) if j < 3 else t0 + datetime.timedelta(days=6)
        dn = {"date": dn_at.isoformat(timespec="seconds"),
              "release": f"{dotted(r['title'])}.{r['year']}.1080p.BluRay.x264-CtrlHD", "score": 1800,
              "tier": "x264 Tier 1", "change": "down", "old": up_["release"], "old_score": 3700,
              "old_tier": "x265 QxR", "by": "arr"}
        if j < 15:
            chain, flags = [up_, dn], ["score went down", "x265 replaced by x264"]
        else:
            same = dict(dn, change="same", date=(t0 + datetime.timedelta(days=12)).isoformat(timespec="seconds"),
                        old=dn["release"], old_score=1800, old_tier="x264 Tier 1")
            if j == 17:             # the arr kept no record of the file the third import replaced: its score is "?"
                same = {x: v for x, v in same.items() if x not in ("old_score", "old_tier")}
                same["change"] = "?"
            chain, flags = [up_, dn, same], ["imported 3 times in 30 days", "score went down", "x265 replaced by x264"]
        flagged.setdefault("radarr", []).append({"instance": "radarr", "key": r["item"], "title": r["title"],
                                                 "flags": flags, "imports": len(chain), "item": r["item"],
                                                 "year": r["year"], "season": None, "chain": chain})
    # the looping titles' scores as the arr scored each import (an x265 QxR, then x264 CtrlHD), at their file's size
    for it in flagged.get("radarr", []):
        size = next((r["size"] for r in ALL_FILES if r["lib"] == "radarr" and r["item"] == it["item"]), 8 * GB)
        rel = {c["release"]: demo_score("radarr", c["release"], size * (2.2 if ".x264-" in c["release"] else 1),
                                        c["score"], release=True) for c in it["chain"]}
        for c in it["chain"]:
            c["score"] = rel[c["release"]]
            if c.get("old_tier") == "x264 Tier 1" and not c.get("old"):
                c["old_score"] = demo_score("radarr", f"{dotted(it['title'])}.{it['year']}.1080p.WEB-DL.x264-FLUX.mkv",
                                            size * 2.2, c["old_score"])
            elif c.get("old") in rel and "old_score" in c:
                c["old_score"] = rel[c["old"]]
    # 7,162.2 GB saved in 30 days, to the byte: every upgrade's saving scaled by the same factor (each one still
    # shrank its file), the rounding left on one row
    ups = [r for rs in rows_by.values() for r in rs if r.get("old_size")]
    total = sum(r["old_size"] - r["size"] for r in ups)
    for r in ups:
        r["old_size"] = r["size"] + int((r["old_size"] - r["size"]) * 7162.2e9 / total)
    ups[0]["old_size"] += int(7162.2e9) - sum(r["old_size"] - r["size"] for r in ups)
    # each import's score as the arr scored its release, and the replaced file's as arrtool's upgrade ledger scores
    # a file on disk (its name and size); a same-score swap keeps its old score equal (arrtool's "same")
    for lib, rows in rows_by.items():
        new = demo_scores(lib, [(r["release"], r["size"], 1080) for r in rows], release=True)
        olds = [r for r in rows if r["change"] == "up" and r.get("old") and r.get("old_tier") != "(no rank)"]
        old = demo_scores(lib, [(r["old"] + ".mkv", r.get("old_size") or r["size"], 1080) for r in olds])
        for r, v in zip(rows, new):
            if v is not None:
                r["score"] = v
                if r["change"] == "same":
                    r["old_score"] = v
        for r, v in zip(olds, old):
            if v is not None:
                r["old_score"] = v
    # the looping titles' imports are imports too, as arrtool counts them (no sizes: the space saved stays as above)
    for it in flagged.get("radarr", []):
        for c in it["chain"]:
            down = c["release"].endswith("x264-CtrlHD")
            rows_by["radarr"].append(dict(
                {x: v for x, v in c.items() if x not in ("old", "by")}, instance="radarr", key=it["key"],
                title=it["title"], item=it["item"], season=None, codec="x264" if down else "x265",
                old_codec="x264" if ".x264-" in (c.get("old") or "") or c.get("old_tier") == "x264 Tier 1"
                else "x265" if c.get("old") else ""))
    out = {"at": at(0, 2), "days": 30, "instances": {}}
    for lib, rows in rows_by.items():
        cnt = collections.Counter(r["change"] for r in rows)
        moves = collections.Counter(f"{r['old_tier']} -> {r['tier']}" for r in rows if r.get("old_tier"))
        yld = T.sweep_yield(rows, [h for h in hist if h["instance"] == lib], 3)
        out["instances"][lib] = {
            "app": APP[lib], "imports": len(rows), "counts": dict(cnt),
            "score_gain": sum(r["score"] - r["old_score"] for r in rows if "old_score" in r),
            "space": T.space_saved(rows, [7, 30]),
            "sweep": dict({k_: v for k_, v in yld.items() if k_ != "earned"}, yield_days=3),
            "results": found_demo(x264=(14, 3, 5, 181, 2, 4), missing=(2, 0, 0, 9, 0, 0)) if lib == "radarr" else
            found_demo(x264=(1, 0, 0, 4, 1, 0)), "x265_swaps": T.x265_swaps(rows, 30),
            "bonus_only": 0, "bonus_examples": [], "repack_other_group": 0, "repack_examples": [],
            "moves": [list(x) for x in moves.most_common(15)], "flagged": flagged.get(lib, []),
            "recent": sorted(rows, key=lambda r: r["date"], reverse=True)[:T.UPGRADE_RECENT_KEEP], "rows": []}
    out["new_flags"] = 0
    wj(os.path.join(sd, "upgrades.json"), out)
    BIG_SWEEP_HIST[:] = hist


BIG_SWEEP_HIST = []        # the upgrade search's searches big_upgrades counted (big_search writes them)


def big_search(svc, sd):
    """Upgrade search: its history in the x264 and cf_score lanes (the searches the upgrade report counts), nights it
    waited for quiet hours, the caps table, and Prowlarr's budget rows (two indexers with a daily limit, one near
    it). 8.3 for 16.x"""
    hist = list(BIG_SWEEP_HIST)
    for d in range(1, 30, 3):
        hist.append({"at": utc(d, 3), "wait": "quiet hours (01:00-07:00)", "guard": S.guard_of("quiet hours")})
    with open(os.path.join(sd, "sweep-history.jsonl"), "w") as fh:
        for h in sorted(hist, key=lambda h: h["at"]):
            fh.write(json.dumps(h) + "\n")
    write_search_results(sd, hist)
    ans = _big_prowlarr_answers(time.time())
    for ix in ans["/indexer"]:
        if ix["name"] in ("UsenetPrime", "NZBVault"):
            ix["fields"] += [{"name": "baseSettings.queryLimit", "value": 1000 if ix["name"] == "NZBVault" else 2500},
                             {"name": "baseSettings.limitsUnit", "value": 0},
                             {"name": "baseSettings.grabLimit", "value": 100}]
    # one day's counts (the report's are thirty days'); NZBVault near its daily limit, short of the 80% stop
    day = []
    for st in ans["/indexerstats"]["indexers"]:
        st = {k_: (v // 30 if isinstance(v, int) and k_ != "indexerId" else v) for k_, v in st.items()}
        if BIG_INDEXERS[st["indexerId"] - 1][0] == "NZBVault":
            st.update(numberOfQueries=690, numberOfRssQueries=30)
        day.append(st)
    ans = dict(ans, **{"/indexerstats": {"indexers": day}})
    budget = T.prowlarr_budget(_MemClient(ans), 0.8)
    rep = T.read_json_quiet(os.path.join(sd, "search-report.json")) or {}
    model = svc.load_model()
    state = T.read_json_quiet(os.path.join(sd, "sweep-state.json")) or {}
    rep.update(at=at(0, 5), budget=budget, caps=T.sweep_caps(model, state, {}, time.time()),
               lanes={"x264": {"per_day": 20, "today": 14}, "cf_score": {"per_day": 10, "today": 8},
                      "cutoff": {"per_day": 0, "today": 0}, "missing": {"per_day": 0, "today": 0},
                      "language": {"per_day": 2, "today": 1}, "hdr": {"per_day": 0, "today": 0},
                      "badfile": {"per_day": 0, "today": 0}})
    wj(os.path.join(sd, "search-report.json"), rep)


def big_storage(svc, sd):
    """Storage: 866 titles with a 4K copy (expected) and two real duplicates (the same film in radarr and
    radarr-classics, one of them 1.8 GB), space by codec per library (x264 in the managed and the read-only
    libraries), from arrtool's own storage_duplicates and storage_space. The disk table's cache pool comes from the
    --unraid safety checks. 8.3 for 21.x"""
    for k, (r, gb) in enumerate(zip(_big_titles("radarr", "x264", 2, skip=500), (1.8, 9.4))):
        d = dict(r, lib="radarr-classics", item=4900 + k, file=49000 + k, size=int(gb * GB),
                 path=r["path"].replace("/radarr/", "/radarr-classics/"))
        ALL_FILES.append(d)
        BIG_INDEX[("radarr-classics", d["item"])] = dict(BIG_INDEX[("radarr", r["item"])])
    per = {}
    for r in ALL_FILES:
        p = per.setdefault(r["lib"], {"app": r["app"], "items": {}, "files": [], "profiles": {1: "1080p"}})
        key = "tmdbId" if r["app"] == "radarr" else "tvdbId"
        it = p["items"].setdefault(r["item"], {"id": r["item"], key: r["tmdb"] or r["tvdb"], "title": r["title"],
                                               "year": r["year"], "path": os.path.dirname(r["path"]),
                                               "qualityProfileId": 1})
        p["files"].append((it, {"id": r["file"], "size": r["size"], "mediaInfo": {"videoCodec": r["codec"]}}))
    for p in per.values():
        p["items"] = list(p["items"].values())
    model = svc.load_model()
    dups, copies = T.storage_duplicates(per, model)
    space = {n: T.storage_space(d["app"], d["files"], d["profiles"], d["items"]) for n, d in per.items()}
    st = T.read_json_quiet(os.path.join(sd, "storage-audit.json")) or {}
    st.update(at=at(1, 3), duplicates=dups, copies_4k=copies, space=space)
    wj(os.path.join(sd, "storage-audit.json"), st)
    with gzip.open(os.path.join(sd, T.STORAGE_FILES), "wt", encoding="utf-8") as fh:
        json.dump({"at": at(1, 3), "files": ALL_FILES}, fh)


def big_plex(svc, sd):
    """Plex with no library picked (big_config): the snapshot's last run said so in arrtool's own line (it saved
    nothing), and the weekly check found no Plex library covering any library's folders, so it compared none"""
    nosec = ("plex.sections lists no library: tick the Plex libraries it may change on Plex's card (Settings → "
             "Integrations), or list them under plex.sections in the config file; nothing was read or saved")
    _job(svc, "plex-snapshot", 6, 0, S.summary_of([nosec]), 4, log_lines=[nosec])
    # the check's own headline for a run that compared nothing (arrtool.NOTHING_COMPARED): no green OK on Tasks
    none = "PLEX CHECK: " + T.NOTHING_COMPARED.format(s="Plex")
    _job(svc, "plex-check", 4, 0, S.summary_of([none]), 47, log_lines=[none])
    # Plex's libraries as Plex sees its folders (/mnt/plex/…, no Folders mapping them): the card lists them, none fed
    wj(os.path.join(sd, "plex-check.json"), {
        "at": at(0, 4), "sections": [{"key": str(k + 1), "title": t, "type": ty, "roots": [f"/mnt/plex/{d}"]}
                                     for k, (t, ty, d) in enumerate((("Movies", "movie", "movies"),
                                                                     ("TV Shows", "show", "tv"),
                                                                     ("Anime", "show", "anime"),
                                                                     ("Home Videos", "movie", "home")))],
        "counts": {"missing": 0, "stale": 0, "duplicates": 0, "unmatched": 0, "watched_lost": 0},
        "instances": {n: {"files": 120 + 37 * i, "missing": 0, "in_plex_roots": False, "roots": [f"/data/media/{n}"]}
                      for i, n in enumerate(sorted((svc.cfg or {}).get("instances") or {}))},
        "missing": [], "stale": [], "duplicates": [], "unmatched": [], "watched_lost": []})


def big_media(svc, sd):
    """Media servers: Plex connected with no library picked (big_config); its snapshot read no section
    (big_tasks). With --jellyfin, a connected Jellyfin: last night's snapshot, a dry run of the date fix with three
    titles it would put back, and the weekly check (two movies not in Jellyfin), in arrtool's own shapes"""
    if not VARIANT["jellyfin"]:
        return
    f = T.ms_files("jellyfin")
    movies = {str(3000 + k): {"added": ts(400 + k)} for k in range(28)}
    shows = {str(5000 + k): {"added": ts(500 + k)} for k in range(190)}
    wj(os.path.join(sd, f["snapshot"]), {"at": at(0, 9), "sections": {
        "1": {"title": "Movies", "type": "movie", "seen": 28, "items": movies},
        "2": {"title": "Shows", "type": "show", "seen": 190, "items": shows}}})
    wj(os.path.join(sd, f["state"]), {"last_ok": None, "undone": {}})
    rows = []
    for k, mid in enumerate((3, 8, 15)):
        m = MOVIE[mid]
        rows.append({"section": "Movies", "instance": "radarr", "title": f"{m[1]} ({m[2]})", "rk": str(3000 + mid),
                     "section_key": "1", "upgraded": ts(1 + k), "old": ts(1 + k), "new": ts(600 + 40 * k),
                     "source": "snapshot", "result": "would put back"})
    wj(os.path.join(sd, f["report"]), {"at": at(0, 2), "mode": "dry run", "days": 2.0, "only": None, "error": None,
                                       "include_renames": False,
                                       "sections": [{"key": "1", "title": "Movies", "type": "movie",
                                                     "instances": ["radarr"]},
                                                    {"key": "2", "title": "Shows", "type": "show",
                                                     "instances": ["sonarr"]}],
                                       "rows": rows, "skipped": {"no snapshot date": 1}, "journal": None})
    missing = [{"title": f"{MOVIE[mid][1]}", "year": MOVIE[mid][2], "path": f"/movies/{MOVIE[mid][1]}"}
               for mid in (21, 27)]
    rep = {"at": at(1, 3), "sections": [], "instances": {
        "radarr": {"files": 30, "missing": 2, "in_plex_roots": True},
        "sonarr": {"files": 411, "missing": 0, "in_plex_roots": True}},
        "missing": missing, "stale": [], "duplicates": [], "unmatched": [], "watched_lost": [], "label": "Jellyfin",
        "shared_ids": [], "watch_read": True}
    rep["counts"] = {k: len(rep[k]) for k in ("missing", "stale", "duplicates", "unmatched", "watched_lost",
                                              "shared_ids")}
    wj(os.path.join(sd, T.MS_CHECK_REPORT), {"at": at(1, 3), "servers": {"jellyfin": rep}})
    # the Jobs fold and Tasks tell the same story: the snapshot ran last night (Movies 28 items, Shows 190), the
    # weekly check yesterday (its findings exit 1, as arrtool's), in arrtool's own summary lines. The date fix stays
    # off and never ran on the schedule: its dry run above was typed by hand
    seen = 28 + 190
    _job(svc, "media-snapshot", 9, 0, S.summary_of([f"JELLYFIN SNAPSHOT: {seen} item(s) in 2 library(ies)",
                                                    "MEDIA SNAPSHOT: done"]), 12,
         log_lines=["  Movies                         movie 28 item(s) now, 28 remembered",
                    "  Shows                          show  190 item(s) now, 190 remembered",
                    f"JELLYFIN SNAPSHOT: {seen} item(s) in 2 library(ies)", "MEDIA SNAPSHOT: done"])
    found = ", ".join(f"jellyfin {k.replace('_', ' ')} {v}" for k, v in rep["counts"].items() if v)
    _job(svc, "media-check", 27, 1, S.summary_of([f"MEDIA CHECK: {found}"]), 20,
         log_lines=[f"MEDIA CHECK: {found}"])
    for k in ("media-snapshot", "media-check"):
        svc.next[k] = S.next_run(svc.job_spec(k), NOW, S.parse_iso(svc.jobs[k]["last"]))


def big_settings(svc, sd):
    """Settings: Folders (storage.path_map) filled in after the integrity scan last ran (big_config, big_tasks).
    Keys: each saved key's last test (2.7): most passed 2 h ago, Tautulli's failed (a wrong key), SABnzbd's never ran;
    a key nothing names any more (saved for a library taken out)"""
    tests = {}
    for r in svc.key_rows():
        if r["state"] != "saved" or r.get("kind") == "notify":
            continue
        if r.get("kind") == "sab":
            continue                                              # saved, not tested yet
        if r.get("kind") == "tautulli":
            tests[r["env"]] = {"at": at(0, 3), "ok": False, "words": (
                "Tautulli API key failed the test: Tautulli refused the key. Copy it again from Tautulli (Settings → "
                "Web Interface → API Key) and save it here. (Tautulli refused the key)")}
        else:
            tests[r["env"]] = {"at": at(0, 2), "ok": True, "words": f"{r['labels'][0]} works: it answered."}
    wj(os.path.join(sd, S.KEY_TESTS), tests)
    # Config backups (6.10): two saves from Settings, the newer with the line this version keeps about it, the older
    # from before it did; the newer copy has the audit an hour later and no batch size, so its Diff has a "not set"
    cb = os.path.join(sd, "config-backups")
    os.makedirs(cb, exist_ok=True)
    older, newer = (f"instances-{t:%Y%m%d-%H%M%S}.json" for t in (NOW - datetime.timedelta(days=6, hours=3),
                                                                   NOW - datetime.timedelta(hours=5)))
    with open(svc.config_path, encoding="utf-8") as fh:
        live_cfg = json.load(fh)
    old_cfg = json.loads(json.dumps(live_cfg))
    old_cfg.setdefault("service", {}).setdefault("jobs", {}).setdefault("audit", {})["at"] = "05:30"
    if isinstance(old_cfg.get("sweep"), dict):
        old_cfg["sweep"].pop("batch", None)
    for name, c in ((older, live_cfg), (newer, old_cfg)):
        with open(os.path.join(cb, name), "w") as fh:
            json.dump(c, fh, indent=2)
    wj(os.path.join(sd, S.CONFIG_SUMMARIES), {newer: "Before a save: Schedule, Upgrade search, 2 changes"})
    with svc.secrets_lock:
        d = svc._store()
        d.setdefault("keys", {})["TAUTULLI_OLD_API_KEY"] = {"value": "demo-placeholder-not-a-real-key",
                                                          "urls": ["http://tautulli-old:8181"], "saved": at(60)}
        svc._save_store(d)


def applied_before(sd):
    """review 7 (17): the README demo's ladder was applied before (its config check passed, the formats map says "A
    plan was applied before", the map's formats are the ladder's), so Activity lists that Apply and Backups the backup
    taken before it: 12 days ago, the ladder into radarr and sonarr"""
    t = NOW - datetime.timedelta(days=12, hours=3)
    d = os.path.join(sd, f"pre-apply-{t:%Y%m%d-%H%M%S}")
    os.makedirs(d, exist_ok=True)
    for n in ("radarr", "sonarr"):
        wj(os.path.join(d, f"{n}.json"), {
            "instance": n, "app": APP[n], "version": "5.26.2.10099" if n == "radarr" else "4.0.11",
            "customformat": [], "qualityprofile": [{"id": 1, "name": "1080p", "upgradeAllowed": False,
                                                    "formatItems": []}],
            "qualitydefinition": [], "config/naming": {}, "config/mediamanagement": {}, "delayprofile": [], "tag": [],
            "profile_map": {}})
    with open(os.path.join(d, "apply.log"), "w") as fh:
        fh.write("--- applying radarr (64 changes)\n--- applying sonarr (61 changes)\n")
    with open(os.path.join(d, "journal.jsonl"), "w") as fh:
        for n in ("radarr", "sonarr"):
            fh.write(json.dumps({"at": t.isoformat(timespec="seconds"), "instance": n, "method": "PUT",
                                 "path": "/qualityprofile/1", "phase": "ok",
                                 "what": "1080p: Upgrades Allowed off -> on"}) + "\n")


def big_changes(svc, sd):
    """Changes, state "applied": nothing staged, a plan with nothing to change made after an Apply 50 minutes ago
    that passed its config check, the apply log holding two runs (an older one that failed its checks, then the good
    one), and a backup taken before each Apply. State "staged" keeps the README's mid-review Changes"""
    if VARIANT["state"] != "applied":
        stage_changes(svc)
        return
    tiered = [n for n, c in svc.cfg["instances"].items() if c.get("mode") not in ("protect",)
              and c.get("app") in ("radarr", "sonarr")]
    t_old, t_ok, t_plan = NOW - datetime.timedelta(days=1, hours=2), NOW - datetime.timedelta(minutes=50), \
        NOW - datetime.timedelta(minutes=45)
    # 8.3 for the backups' compare: between the two backups the first library's format was renamed only in its
    # capital letters and 45 of its profile's scores moved; the last library is in the older backup only
    fmt_names = [f"Format {k + 1:02d}" for k in range(45)]
    for t in (t_old, t_ok):
        d = os.path.join(sd, f"pre-apply-{t:%Y%m%d-%H%M%S}")
        os.makedirs(d, exist_ok=True)
        for n in tiered:
            if t is t_ok and n == tiered[-1]:
                continue
            first = n == tiered[0]
            wj(os.path.join(d, f"{n}.json"), {
                "instance": n, "app": APP[n], "version": BIG_VERSIONS[APP[n]],
                "customformat": [{"id": 1, "name": "x265 SEV" if t is t_ok else "x265 sev", "specifications": []}]
                if first else [],
                "qualityprofile": [{"id": 1, "name": "1080p", "upgradeAllowed": t is t_ok, "formatItems": [
                    {"name": f, "score": (k + 1) * (100 if t is t_ok else 50)} for k, f in enumerate(fmt_names)]
                    if first else []}],
                "qualitydefinition": [], "config/naming": {}, "config/mediamanagement": {}, "delayprofile": [],
                "tag": [], "profile_map": {}})
        with open(os.path.join(d, "journal.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": t.isoformat(timespec="seconds"), "instance": tiered[0], "method": "PUT",
                                 "path": "/qualityprofile/1", "phase": "ok",
                                 "what": "1080p: Upgrades Allowed off -> on"}) + "\n")

    # the plan made after the Apply changes nothing, but says what a real plan says on such a night: its note lines
    # (two overlay titles gone from radarr, so OUTBOUND MOVES SUPPRESSED, in arrtool's own words) and six formats
    # this tool didn't build that still carry a score, none of them decided yet (Changes asks about each)
    gone = [f"{t} ({y})" for t, y in (big_name(8800, 2), big_name(8801, 2))]

    def ops(n):
        o = {"instance": n, "app": APP[n], "mode": "tiered", "cf_create": [], "cf_update": [], "cf_delete": [],
             "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None,
             "mm_update": None, "moves": [], "notes": [], "foreign_scored": []}
        if n == tiered[0]:
            o["notes"] = [f"{len(gone)} overlay titles not found live (deleted or renamed): {', '.join(repr(g) for g in gone)}",
                          "OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title "
                          "leaves Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan."]

            def fs(name, score, kind, conds):
                return {"name": name, "profiles": [["1080p", score]], "kept": False, "zeroed": False, "kind": kind,
                        "conds": conds}
            o["foreign_scored"] = [
                fs("BR-DISK", -10000, "other", ["release title matches BR-DISK"]),
                fs("LQ titles (block)", -10000, "other", ["release title matches a low-quality word"]),
                fs("x265 (HD)", -10000, "other", ["codec x265 (required)", "resolution 1080p"]),
                fs("Repack or proper", 5, "other", ["release title matches REPACK or PROPER"]),
                fs("HD Bluray Tier 02", 1650, "groups", ["release group Basalt", "release group Dovetail",
                                                         "release group Gossamer"]),
                fs("Streaming service (top)", 60, "other", ["release title matches a streaming service"])]
        return o
    model = svc.load_model()
    plan = {"made": t_plan.isoformat(timespec="seconds"), "tool": model.tool_info(),
            "desired_hash": T.desired_hash(model), "instances": {n: {"ops": ops(n)} for n in tiered},
            "scored_deletes": [],
            "demotions": {"needed": False, "checked": True, "total": 0, "digest": "demo", "unchecked": [],
                          "instances": {}}}
    for v in plan["instances"].values():
        v["ops"]["ladder_map"] = demo_ladder_map(model, v["ops"])
    pf = os.path.join(sd, "plans", f"plan-{t_plan:%Y%m%d-%H%M%S}.json")
    wj(pf, plan)
    svc.plan_result = {"at": t_plan.isoformat(timespec="seconds"), "rc": 0, "file": pf, "pending": False, "edits": [],
                       "config": svc.config_path, "data": S.IMAGE_TIERS, "overlay": svc.overlay_path,
                       "moves": svc.moves_path, "promote": [], "confirm_deletes": False,
                       "summary": "PLAN: 0 change(s) planned",
                       "changes": f"0 change(s) planned across {len(tiered)} instance(s); 0 format delete(s)"}
    with open(os.path.join(sd, "logs", "plan.log"), "w") as fh:
        fh.write("plan against the live config (demo: answered from memory)\nread " + ", ".join(svc.cfg["instances"])
                 + "\n" + "\n".join(T.describe(v["ops"]) for v in plan["instances"].values())
                 + "\n\nFORMAT DELETES: none\n0 change(s) planned across "
                 f"{len(tiered)} instance(s); 0 format delete(s)\nplan file: {pf}\n")
    applied_plan = (t_ok - datetime.timedelta(minutes=5)).isoformat(timespec="seconds")
    svc.apply_result = {"at": t_ok.isoformat(timespec="seconds"), "plan": applied_plan, "by": "admin", "rc": 0,
                        "verify_rc": 0, "promoted": [], "summary": "APPLY: done", "verify_summary": "VERIFY PASSED"}
    old_dir, ok_dir = (os.path.join(sd, f"pre-apply-{t:%Y%m%d-%H%M%S}") for t in (t_old, t_ok))
    with open(os.path.join(sd, "logs", "apply.log"), "w") as fh:
        fh.write(f"\n===== {t_old:%Y-%m-%d %H:%M:%S} arrtool apply (demo: answered from memory)\n"
                 f"backup written to {old_dir}\n  UPDATE PROFILE '1080p' in {tiered[0]}: sent and read back\n"
                 f"  FAIL {tiered[1]}: score 'x265 SEV' reads 0, expected 4700\nPOST-APPLY CHECKS FAILED\n"
                 f"restore with: python3 arrtool.py restore {old_dir} --apply --understood\n"
                 f"\n===== {t_ok:%Y-%m-%d %H:%M:%S} arrtool apply (demo: answered from memory)\n"
                 f"backup written to {ok_dir}\n  UPDATE PROFILE '1080p' in {tiered[0]}: sent and read back\n"
                 "every change sent and read back (demo: nothing was sent)\nAPPLY: done\n"
                 f"\n===== {t_ok:%Y-%m-%d %H:%M:%S} arrtool verify (demo: answered from memory)\nVERIFY PASSED\n")
    wj(os.path.join(sd, "verified.json"), {"at": t_ok.isoformat(timespec="seconds")})
    svc.jobs["verify"] = dict(svc.jobs.get("verify") or {}, last=t_ok.isoformat(timespec="seconds"), rc=0,
                              summary="VERIFY PASSED", passed=t_ok.isoformat(timespec="seconds"))
    estimate(svc)


BIG_AUDIT_H = 10            # the audit job's last run, hours ago (its report file, its Trends lines, its summary)


def big_activity(svc, sd):
    """Activity and Trends: the page's own Prowlarr write (Harborline turned off 40 minutes ago, after the Apps
    check), five days of library history, and a weekly report for this week only. 8.3 for 13.x"""
    t = NOW - datetime.timedelta(minutes=40)
    k = next(i + 1 for i, x in enumerate(BIG_INDEXERS) if x[0] == BIG_FAILING)
    jp = os.path.join(sd, "journals", f"actions-{t:%Y%m%d}.jsonl")
    fix = {"do": "indexer-disable", "instance": "", "target": k, "name": BIG_FAILING, "field": "enable",
           "before": True, "after": False}
    j = _with_clock(t, T._FixJournal, jp, f"Prowlarr: {BIG_FAILING}: Enabled on → off", fix)
    for phase in ("attempt", "ok"):
        _with_clock(t, j.write, "prowlarr", "PUT", f"/indexer/{k}", None, phase=phase)
    # Trends: the audit's nightly lines for the last five days only (a new install), each at that night's audit run
    # (the audit job's runs: BIG_AUDIT_H hours ago, then a day apart), so no line is ever later than now
    shutil.rmtree(os.path.join(sd, "history"), ignore_errors=True)
    by = collections.defaultdict(list)
    for r in ALL_FILES:
        by[r["lib"]].append(r)
    mis = {"radarr": 121, "sonarr": 226, "sonarr-anime": 2}
    os.makedirs(os.path.join(sd, "history"), exist_ok=True)
    for d in range(4, -1, -1):
        stamp = NOW - datetime.timedelta(days=d, hours=BIG_AUDIT_H)
        with open(os.path.join(sd, "history", f"{stamp:%Y-%m}.jsonl"), "a") as fh:
            for n, rows in sorted(by.items()):
                x265 = sum(1 for r in rows if r["codec"] == "x265")
                fh.write(json.dumps({"at": stamp.isoformat(timespec="seconds"), "instance": n, "app": APP[n],
                                     "files": len(rows), "bytes": int(sum(r["size"] for r in rows)),
                                     "codec": {"x265": x265 - d * 3, "x264": len(rows) - x265 + d * 3}, "tier": {},
                                     "misscored": mis.get(n, 0), "monitored": len(rows),
                                     # the totals Wanted answers (big_wanted_answer, wanted()), so Trends' Cutoff
                                     # unmet and Wanted say one number
                                     "cutoff_unmet": BIG_WANTED_CUTOFF.get(n, 0),
                                     "missing": BIG_WANTED_MISSING.get(n, 0),
                                     "free_bytes": int(4.1e12 + d * 3.1e10), "data_sha": "demo"})
                         + "\n")
    shutil.rmtree(os.path.join(sd, "reports"), ignore_errors=True)
    try:
        svc.weekly_report(NOW)
    except Exception:                                   # noqa: BLE001  a demo extra: never stops the build
        pass


def big_agree(svc, sd):
    """the jobs' summaries worked out from the big reports, so Tasks, Status and the report pages tell one story"""
    rd = lambda n: T.read_json_quiet(os.path.join(sd, n)) or {}   # noqa: E731
    mm = rd("mismatches.json").get("instances") or {}
    rows = [r for v in mm.values() for r in v["rows"]]
    tl = {(r["title"], r["season"]) for r in rows}
    st = rd("storage-audit.json")
    fs_ = st.get("fs") or {"untracked": [], "not_linked": []}
    loops = sum(len(v.get("flagged") or []) for v in (rd("upgrades.json").get("instances") or {}).values())
    sums = {"audit": f"AUDIT: {len(rows)} mis-scored file(s) in {len(tl)} title(s)",
            "import-check": f"IMPORT CHECK: {sum(len(v['rows']) for v in rd('import-check.json')['instances'].values())}"
                            " suspect file(s)",
            "groups-report": f"GROUPS REPORT: {len(rd('groups-report.json')['new'])} new group(s): "
                             + ", ".join(rd("groups-report.json")["new"]),
            "requests-audit": f"REQUESTS AUDIT: {len(rd('requests-audit.json')['requests'])} open request(s) from "
                              "the last 60 days. It only reads.",
            "sub-audit": "SUB AUDIT: " + str(sum(x["files"] for v in rd("sub-audit.json")["instances"].values()
                                                 for x in v["missing"]))
                         + " file(s) with no subtitle in a wanted language; 0 Bazarr finding(s). It only reads.",
            "watch-audit": f"WATCH AUDIT: 0 Efficient (0 GB reclaimable), {rd('watch-audit.json')['totals']['keep']} "
                           "Keep, 0 transcoded 4K suggestion(s). Suggestions only: no file, profile or list was "
                           "changed.",
            "group-audit": "GROUP AUDIT: 0 file(s) with a known group Radarr/Sonarr didn't store",
            "storage-audit": f"STORAGE AUDIT: {len(st['duplicates'])} duplicate(s), {len(st['copies_4k'])} 4K copies, "
                             f"{len(fs_['untracked'])} untracked file(s) "
                             f"({sum(x['gb'] for x in fs_['untracked']):.1f} GB), {len(fs_['not_linked'])} not "
                             f"hardlinked ({sum(x['gb'] for x in fs_['not_linked']):.1f} GB on disk twice). "
                             "It only reads: nothing was deleted, moved or renamed.",
            "upgrade-report": f"UPGRADE REPORT: {loops} title(s) looping or downgraded, 0 new"}
    hours = {"audit": BIG_AUDIT_H, "import-check": 3, "groups-report": 9, "requests-audit": 7, "sub-audit": 11,
             "watch-audit": 13, "group-audit": 26, "storage-audit": 27, "upgrade-report": 2}
    rcs = {"audit": 0, "import-check": 0, "groups-report": 1, "requests-audit": 0, "sub-audit": 0, "watch-audit": 1,
           "group-audit": 0, "storage-audit": 1, "upgrade-report": 0}
    # the audit's own report file, as the Status page and Trends read it (before Apply: radarr's 48 differences)
    for f in os.listdir(sd):
        if re.match(r"^audit-\d{8}-\d{6}\.md\Z", f):
            os.remove(os.path.join(sd, f))
    md = ["# arrtool audit", ""]
    for lib in sorted(set(BIG_SIZES) | {"radarr-4k", "sonarr-4k"}):
        md.append(f"## {lib} ({APP[lib]} {BIG_VERSIONS[APP[lib]]})" + (" PROTECTED" if lib in BIG_READ_ONLY else ""))
        if lib not in BIG_READ_ONLY:
            r_ = (mm.get(lib) or {}).get("rows") or []
            t_ = {(r["title"], r["season"]) for r in r_}
            md += [f"- drift: {48 if lib == 'radarr' else 0} difference(s) from desired",
                   f"- mis-scored x265 files: {len(r_)} in {len(t_)} titles "
                   f"({sum(1 for r in r_ if r.get('monitored'))} in monitored titles)"]
        md.append("")
    # named from the audit job's own last run (arrtool names it audit-<run time>.md)
    with open(os.path.join(sd, f"audit-{NOW - datetime.timedelta(hours=BIG_AUDIT_H):%Y%m%d-%H%M%S}.md"), "w") as fh:
        fh.write("\n".join(md))
    for name, summ in sums.items():
        runs = [24 * d + hours[name] for d in range(6, 0, -1)] if name == "audit" else None
        _job(svc, name, hours[name], rcs[name], summ, (svc.jobs.get(name) or {}).get("duration") or 40, runs=runs,
             log_runs=2 if name == "audit" else None)


def make_old_results(svc):
    """results as 1.0.1 stored them, after an update: hygiene-audit's last run (exit 1 with its findings headline,
    counted as 3 failures in a row by the old rule) and the problem that rule raised; its next run is 6 days away"""
    sd = svc.state_dir
    tags = {"radarr": ["old-import", "4k-later", "kids-temp-2024", "watched-dad", "trakt-list-old", "requested-old"],
            "sonarr": ["anime-old", "hold", "ended-keep", "trakt-old", "tmp"]}
    wj(os.path.join(sd, T.HYGIENE_REPORT), {
        "at": at(1, 2), "watch_data": True, "low_watched": T.HYGIENE_LOW_WATCHED, "min_titles": T.HYGIENE_LIST_MIN,
        "pairs": [], "pair_notes": [],
        "instances": {n: {"app": APP[n], "unused_tags": [{"id": i + 1, "label": t} for i, t in enumerate(ts_)],
                          "lists": [], "notes": [], "seasons": []} for n, ts_ in tags.items()}})
    summ = f"HYGIENE AUDIT: {sum(len(v) for v in tags.values())} findings"
    svc.jobs["hygiene-audit"] = {"last": at(1, 2), "rc": 1, "duration": 38, "summary": summ, "fails": 3}
    svc.problems["job failed: hygiene-audit"] = {"since": at(15), "reminders": 2, "sent_to": [],
                                                 "msg": f"hygiene-audit exited with code 1: {summ}"}
    svc.next["hygiene-audit"] = NOW + datetime.timedelta(days=6)
    # the update itself: recorded a day ago; every other job has run since (this version's stamp), hygiene-audit not
    svc.ver_changed_at = at(0, 20)
    for n, j in svc.jobs.items():
        if isinstance(j, dict) and j.get("rc") is not None and n != "hygiene-audit":
            j.setdefault("ver", T.VERSION)
            j.setdefault("rev", S.RESULTS_REV)


def make_big(svc):
    """--big: every area's state, in page order"""
    sd = svc.state_dir
    for fn in (big_fleet, big_prowlarr, big_tasks, big_reports, big_fix, big_wanted, big_title, big_upgrades, big_search,
               big_storage, big_media, big_plex, big_settings, big_changes, big_activity):
        fn(svc, sd)
    big_agree(svc, sd)
    make_old_results(svc)
    # V17: Look for apps already pressed (its answer kept for the whole demo, not 5 minutes), so Integrations shows
    # the apps and helpers it found and the Cloudflare cache card offers to sit in front of the Byparr it found
    svc.detect_cache = (time.monotonic() + 10 ** 9, dict(BIG_DETECT, at=at(0)))
    # V17: Prowlarr's FlareSolverr proxy sending past the Cloudflare cache, as arrtool's prowlarr_proxy_findings
    # words it: Indexers and Apps show Point Prowlarr's proxy here… (after big_prowlarr wrote its report)
    fl = T.read_json_quiet(os.path.join(sd, "fleet.json")) or {}
    if isinstance(fl.get("prowlarr"), dict):
        fl["prowlarr"].setdefault("findings", []).append(T.finding(
            "info", "prowlarr-proxy", "Prowlarr's proxy FlareSolverr sends to http://byparr:8191, "
            "not to this container's Cloudflare cache", "Point its Host at the cache: Prowlarr → Settings → Indexers → "
            "the proxy", ref={"proxy": 1}))
        wj(os.path.join(sd, "fleet.json"), fl)
    # V17: the last passing config check vouched for other settings than the ones on disk now (a Settings save since):
    # Tasks shows its amber "settings changed since" line with Check config again
    ver = T.read_json_quiet(os.path.join(sd, "verified.json")) or {}
    wj(os.path.join(sd, "verified.json"), dict(ver, desired_hash="0" * 64))
    # and the torrent check's folder detection: a second qBittorrent's Folders it could fill in
    wj(os.path.join(sd, T.FOLDER_DETECT_REPORT), {"at": at(0, 3), "clients": {
        "qbit": {"proposal": {"/downloads": "/data/torrents"}}}})
    svc.save()


def many_config(cfg):
    """--many: two Bazarrs (one for the movie libraries, one for TV) on Settings → Integrations, for reviews of the
    several-servers cards (a made-up address each)"""
    arrs = sorted(n for n, i in cfg["instances"].items() if i.get("app") in ("radarr", "sonarr"))
    cfg["bazarr"] = [{"name": "bazarr", "url": "http://192.168.1.10:6767", "api_key_env": "BAZARR_API_KEY",
                      "instances": [n for n in arrs if cfg["instances"][n]["app"] == "radarr"]},
                     {"name": "bazarr2", "url": "http://192.168.1.10:6768", "api_key_env": "BAZARR2_API_KEY",
                      "instances": [n for n in arrs if cfg["instances"][n]["app"] == "sonarr"], "min_score": 80}]
    # and two qBittorrents: the second (a private-tracker one) with its own folders and its buttons off
    q1 = dict(cfg.get("qbit") or {"url": "http://192.168.1.10:8080", "api_key_env": "QBIT_API_KEY"}, name="qbit")
    cfg["qbit"] = [q1, {"name": "qbit2", "url": "http://192.168.1.10:8081", "user_env": "QBIT2_USER",
                        "pass_env": "QBIT2_PASSWORD", "path_map": {"/data": "/mnt/user/data/private"}}]


def many_queue(sd):
    """--many: the Queue's stalled torrent says which qBittorrent it is in"""
    p = os.path.join(sd, "queue-clean.json")
    with open(p, encoding="utf-8") as fh:
        q = json.load(fh)
    for r in q.get("rows") or []:
        if isinstance(r.get("qb"), dict):
            r["qb"]["client"] = "qBittorrent (qbit2)"
    wj(p, q)


def build(tmp, broken=False, unraid=False, big=False, state=None, jellyfin=False, many=False, out_of_step=False,
          empty=False, seasons=False):
    """the demo's Service over made-up files in tmp. unraid, big, state: the --unraid, --big and --state variants
    (state "applied" or "staged"; default "applied" with big, else "staged", the README's). With no flags the demo
    is the README's, unchanged"""
    if state not in (None, "applied", "staged"):
        raise ValueError("state: applied or staged")
    reset_variant(unraid, big, state, jellyfin)
    if unraid:
        # the container's clock, as an Unraid template leaves it (TZ unset: UTC); the test harness puts it back
        os.environ["TZ"] = "UTC"
        time.tzset()
        reset_variant(unraid, big, state, jellyfin)  # NOW again, on the UTC clock
    cfg = demo_config(tmp)
    if big:
        big_config(cfg, tmp)
    if unraid:
        unraid_config(cfg, tmp)
    if many:
        many_config(cfg)
    cpath = os.path.join(tmp, "instances.json")
    wj(cpath, cfg)
    wj(os.path.join(tmp, "overlay.json"), {"schema": 1, "instances": {}})
    os.environ.pop(S.TOKEN_ENV, None)
    svc = S.Service(cpath, runner=None, clock=lambda: NOW, notifier=lambda *a: None)
    sd = svc.state_dir
    ALL_FILES[:] = movie_files() + episode_files() + (big_files() if big else [])
    SCORE_MODEL[:] = [svc.load_model()]
    SCORE_CACHE.clear()
    rescore_files(ALL_FILES)
    hermetic(svc)                                # before anything can run: every arrtool run answered from memory
    write_history(sd, ALL_FILES)
    write_audit(sd)
    write_audit_snapshot(sd, ALL_FILES)
    write_mismatches(sd)
    write_monitor_review(sd)
    write_efficient_refuse(sd)
    write_config_review(sd)
    write_sweep_preview(sd)
    write_import_check(sd)
    write_language_list(sd)
    write_hdr(sd)
    write_groups(sd)
    write_upgrades(sd)
    write_queue(sd)
    if many:
        many_queue(sd)
    write_storage(sd, ALL_FILES)
    write_fleet(sd)
    write_scorecard(sd)
    write_keep_fixed(sd)
    write_plex_check(sd)
    write_leaving_soon(sd)
    write_quality_run(sd)
    write_search_run(sd)
    write_sweep(sd, ALL_FILES)
    write_search_report(sd)
    fill_posters(sd)
    write_service_state(svc)
    model_info = svc.load_model().tool_info()
    svc._guards = lambda: (unraid_guards() if unraid else guards(), model_info)
    svc.password_set = lambda: True               # a page password exists, and we are logged in (DemoHandler._role)
    svc.title_info = title_info
    svc.wanted = wanted
    svc.wanted_whole = wanted_whole
    svc.now_playing = now_playing
    S.NOW_PLAYING_FN = now_playing
    for s_ in T.secret_slots(svc.cfg):
        svc.save_key(s_["env"], "demo-placeholder-not-a-real-key")
    for src in ("radarr", "sonarr"):
        svc.create_webhook(src)
    with svc.secrets_lock:                        # saved weeks ago, and the webhooks have been busy since
        d = svc._store()
        for k in d.get("keys", {}).values():
            k["saved"] = at(41)
        for h in d.get("webhooks", {}).values():
            h["created"] = at(38)
        svc._save_store(d)
    svc.webhook_stats.update({"radarr": {"count": 214, "last": at(0, 2, 41), "event": "Download"},
                              "sonarr": {"count": 1387, "last": at(0, 0, 52), "event": "Download"}})
    if unraid:
        # the mover can't be checked (its pid file isn't mounted), so the upgrade search waits, as tick() leaves it
        why = next(g["detail"] for g in unraid_guards() if g["guard"] == "mover")
        svc.sweep.update(state="waiting", reason=f"mover: {why}", wait_guard=S.guard_of(f"mover: {why}"),
                         wait_since=NOW - datetime.timedelta(hours=3))
    if big:
        make_big(svc)
    elif VARIANT["state"] == "applied":
        big_changes(svc, sd)
        # review 6 (F1-8): the Apply put the README's staged move in use (PixelForge into x264 Tier 2), as a real
        # Apply copies the staged rank moves into the config
        wj(svc.moves_path, {"schema": 1, "moves": {"PixelForge": {"to": "t2", "shipped": []}}})
    else:
        stage_changes(svc)
        applied_before(sd)
    svc.import_preview("decluttarr", DEMO_IMPORT, {})
    SCRUB[:] = ([(os.path.join(tmp, "appdata"), "/host/appdata")] if unraid else []) + [
        (tmp, "/config"), (ROOT, "/app"), (sys.executable, "python3")]
    svc.demo_scrub = list(SCRUB)                  # this demo's own (two demos served at once keep theirs)
    if broken:
        make_broken(svc)
    if out_of_step:
        if not big:
            raise ValueError("out_of_step needs big (its libraries are the big demo's)")
        make_out_of_step(svc)
    if seasons and not out_of_step:              # --out-of-step has them already
        make_seasons(svc)
    if empty:
        make_empty(svc)
    fill_job_logs(svc)
    return svc


def make_empty(svc):
    """`--empty` (review shots): the demo with nothing to fix: To fix and Status's problems list nothing, the queue
    holds nothing that needs a look. Everything else (libraries, jobs, reports) is the demo's own, so the pages show
    their all-clear states, not a fresh install"""
    svc._fix_items_build = lambda: []
    qp = os.path.join(svc.state_dir, "queue-clean.json")
    q = T.read_json_quiet(qp) or {}
    q.update(rows=[], delayed=[], grab_loops=[])
    wj(qp, q)
    # review 7 (17): nothing to look at anywhere either: Apps' warnings and flagged indexers, and the jobs whose last
    # run found something (their findings are To fix's rows, which list nothing here), so Status's Apps and Tasks
    # tiles agree with "Nothing is broken"
    fp = os.path.join(svc.state_dir, "fleet.json")
    fl = T.read_json_quiet(fp)
    if isinstance(fl, dict):
        for r in (fl.get("instances") or {}).values():
            if isinstance(r, dict):
                r.update(health=[], findings=[f for f in r.get("findings") or [] if f.get("sev") == "info"])
                if r.get("matrix", {}).get("downloadPropersAndRepacks"):
                    r["matrix"]["downloadPropersAndRepacks"] = "doNotPrefer"
        for r in ((fl.get("prowlarr") or {}).get("indexer_health") or {}).get("rows") or []:
            r.update(flags=[], disabled_till=None)
        fl["unreachable"] = []
        wj(fp, fl)
    for n, j in list(svc.jobs.items()):
        if isinstance(j, dict) and j.get("rc") is not None and S.job_pill(n, j)[0] in ("findings", "old"):
            j.update(rc=0, summary="nothing to look at", fails=0)


def stamped(lines, at):
    """a run's printed lines as the service's pump writes them: each with its time (one that has it already stays)"""
    return [x if S.LOG_STAMP_RX.match(x) else f"{at:%H:%M:%S} {x}" for t in lines for x in str(t).split("\n")]


def fill_job_logs(svc):
    """every job Tasks says ran has a log (its last run's summary), as the service's own runs leave one: the Logs list
    and a job's log link never say "nothing yet" for a job that ran (round 26)"""
    d = os.path.join(svc.state_dir, "logs")
    os.makedirs(d, exist_ok=True)
    for n, j in list(svc.jobs.items()):
        if not isinstance(j, dict) or not j.get("last"):
            continue
        f = os.path.join(d, f"{n}.log")
        if os.path.exists(f) and os.path.getsize(f):
            continue
        t = S.parse_iso(j["last"]) or NOW
        with open(f, "w") as fh:
            fh.write(f"\n===== {t:%Y-%m-%d %H:%M:%S} arrtool {n} (demo: answered from memory)\n"
                     + "\n".join(stamped([j.get("summary") or "done"], t)) + "\n")
        ts = time.mktime(t.timetuple())
        os.utime(f, (ts, ts))                     # Logs' "Last written" is the run's time, as Tasks says it


SCRUB = []        # (this machine's temp and repo folders, what a container would show)


# folds a page's shots show open with no ?__open= (review 5, B8): Mis-scored files' "No stored release name" cause
# (class mmcause), so its lead can be reviewed in the review shots' desk-mismatches.png
DEMO_OPEN_DEFAULT = {"/mismatches": ("mmcause",)}


def demo_open(body, path):
    """?__open=<class> (a README shot only): the page's <details class=<class>> folds drawn open, as a click would
    leave them (the page has no script to open one, and the real page ignores the parameter); DEMO_OPEN_DEFAULT's
    folds too"""
    u = urllib.parse.urlparse(str(path or ""))
    q = urllib.parse.parse_qs(u.query)
    for cls in q.get("__open", []) + list(DEMO_OPEN_DEFAULT.get(u.path, ())):
        if re.fullmatch(r"[\w-]{1,40}", cls):
            body = body.replace(f"<details class={cls}>", f"<details class={cls} open>")
    return body


class DemoHandler(S.Handler):
    def _role(self):                     # the owner's login, so every button shows
        return "admin"

    def send_header(self, k, v):
        if k == "Content-Security-Policy":
            # the icons are inlined as data: URLs in the demo (inline_icons), so a shot never waits for them
            v = v.replace("img-src 'self'", "img-src 'self' data:")
        return super().send_header(k, v)

    def do_GET(self):
        if self.path == "/" and getattr(self.service, "broken_demo", False):
            self.path = f"/?error={BROKEN_FLASH_ID}"        # --broken: Status opens with its flash
        if self.path.startswith("/__theme"):         # the review scripts' theme switch: /__theme?t=light
            t = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("t", [""])[0]
            if t in S.UI_THEMES:
                set_theme(self.service, t)
            self.send_response(204)
            self.end_headers()
            return None
        return super().do_GET()

    def _send(self, code, body, *a, **kw):
        ctype = a[0] if a else kw.get("ctype", "")
        if isinstance(body, bytes) and str(ctype).startswith("text/css"):
            body = inline_icons(body.decode()).encode()
        elif isinstance(body, str):
            for old, new in getattr(self.service, "demo_scrub", SCRUB):
                body = body.replace(old, new)
            body = inline_icons(body)
            body = demo_open(body, self.path)
        return super()._send(code, body, *a, **kw)


def inline_icons(text):
    """every url(/ui/<icon>.svg) as a data: URL. The icons are CSS masks, fetched late (after the load event), and
    headless Chrome sometimes took the shot before they came, dropping icons at random; inlined, they are part of
    the page and the stylesheet (demo only: the real page is unchanged)"""
    def one(m):
        svg = S.ui_icon_svg(m.group(1))
        return f"url(data:image/svg+xml;base64,{base64.b64encode(svg).decode()})" if svg else m.group(0)
    return re.sub(r"url\(/ui/([\w-]+)\.svg\)", one, text)


def serve(svc, port):
    # the listen queue of the real page server (PageServer): with the default 5, a busy machine drops page scripts
    server = type("DemoServer", (http.server.ThreadingHTTPServer,), {"request_queue_size": 64})
    return server(("127.0.0.1", port), type("Bound", (DemoHandler,), {"service": svc}))


# the Ladder row the README's drag shot holds: the page script gives it its grip
LADDER_DRAG = "table[data-oa=ladder] tr#lr-sartre .lgrip"

# (file, path, window height, theme, width, steps...): every shot is taken over the DevTools protocol (Chrome driven
# as tools/layout_check.py drives it) with the page script on: the page loads, each step runs (drive()), then the
# window is captured. A width under PHONE_MAX is emulated as a phone
SHOTS = [("status.png", "/", 1160, "dark", 1440),
         ("status-light.png", "/", 1160, "light", 1440),
         # a phone: the page itself at 390 px with mobile emulation (overlay scroll bars), no frame (review 4, A5)
         ("mobile.png", "/fix", 800, "dark", 390),
         # the README tour's six: 1100 wide at 2x, so a half-width cell on GitHub stays readable
         # 1280 wide (review 3, C20): at 1100 the Prisoners row's More dropped under its two buttons
         ("fix.png", "/fix", 895, "dark", 1280),
         ("queue.png", "/queue", 1175, "dark", 1100),
         ("upgrades.png", "/upgrades", 1150, "dark", 1100),
         ("title-series.png", "/title?lib=sonarr&id=103", 1000, "dark", 1200),
         # one library, by GB per hour (the README's caption): its rows have their Stage: Efficient buttons, so the
         # table's button column isn't an empty strip beside the first screen's rows
         ("storage.png", "/storage?show=holdouts&lib=sonarr&sort=gbh&dir=desc", 1180, "dark", 1440),
         # 1280 wide (review 5, B7): at 1100 a title and its Why wrapped to two and three lines
         ("leaving-soon.png", "/leaving-soon", 925, "dark", 1280),
         # the rules fold shown open (demo_open: the page itself has no way to open it without a click), scrolled
         # to the rules (a shot with steps is taken over DevTools, below)
         ("leaving-soon-rules.png", "/leaving-soon?__open=lsrules", 820, "dark", 1440, ("at", "#rules")),
         ("title-movie.png", "/title?lib=radarr&id=5", 1150, "dark", 1440),
         ("title-movie-light.png", "/title?lib=radarr&id=5", 1150, "light", 1440),
         ("tiers.png", "/ladder?tab=groups&groups=1", 1390, "dark", 1440),
         ("tiers-suggested.png", "/ladder?tab=groups&sug=all", 780, "dark", 1440, ("at", "#suggested-ranks")),
         ("storage-copies.png", "/storage?view=copies&show4k=1", 1130, "dark", 1440),
         ("fix-storage.png", "/fix?tab=storage", 1455, "dark", 1440),
         ("apps.png", "/apps", 1110, "dark", 1440),
         ("indexers.png", "/indexers", 1275, "dark", 1440),
         ("changes.png", "/changes", 1420, "dark", 1440),
         ("profiles.png", "/profiles", 1180, "dark", 1440),
         ("settings.png", "/settings?tab=keys", 960, "dark", 1440),
         ("settings-import.png", "/settings?tab=import", 1515, "dark", 1440),
         ("templates-formats.png", "/templates?show=formats&cat=HDR", 1270, "dark", 1440),
         ("trends.png", "/trends", 1270, "dark", 1440),
         # 1.1.2: the Ladder (every rank and the cutoff lines on one table); 1.0.9: Apps' Recommendations card
         ("ladder.png", "/ladder", 1150, "dark", 1440),
         ("apps-recommendations.png", "/apps", 830, "dark", 1440, ("at", "#recommendations")),
         # 1.1.0's page script at work: the Jump to box with what it found for a typed word, a Ladder row held
         # mid-drag with the cutoff lines' live note, and Trends' chart with the pointer on a day
         ("jump-to.png", "/", 620, "dark", 1100, ("type", "header.top form.find input[name=q]", "in"),
          ("wait", 1.0), ("key", "header.top form.find input[name=q]", "ArrowDown", 2)),
         # each from its card's top edge (review 3, C20): the live line over the Ladder's table, and the Per library card the chart is
         # in (from the chart itself the shot began with half a line of that card's words under the head)
         ("ladder-drag.png", "/ladder?row=sartre", 900, "dark", 1100, ("at", "p.lstatus"),
          ("drag", LADDER_DRAG, -0.4)),
         ("trends-chart.png", "/trends", 760, "dark", 1100, ("at", "section:has(> section.tchart)"),
          ("hover", "svg.tcsvg", 0.62))]


# shots only cut from, never kept: rendered into a temp folder (same fields as SHOTS). The Upgrades page tall enough
# to reach Latest imports' first row; the README tour's upgrades.png stays the size it is
SOURCES = [("upgrades-tall.png", "/upgrades", 1600, "dark", 1100)]


# (file, the shot it is cut from, (x, y, width, height) in that shot's pixels): the README hero, the Upgrades page
# from the Replaced with worse card through Latest imports' Arrival row, without the sidebar, so the first screen
# shows the point
CROPS = [("upgrades-hero.png", "upgrades-tall.png", (418, 1168, 1782, 1322))]


def crop(svc, port, outdir, only=None):
    """cut each CROPS picture from its shot; with --only naming the crop but not its shot, the shot is rendered into
    a temp folder, so the shot already in outdir stays as it is"""
    for name, src, (x, y, w, h) in CROPS:
        if only and name not in only:
            continue
        srcdir = outdir
        hidden = src in [x[0] for x in SOURCES]
        if hidden or (only and src not in only):
            srcdir = tempfile.mkdtemp(prefix="optimizearr-crop-")
            shoot(svc, port, srcdir, [src], shots=SOURCES if hidden else None)
        out = os.path.abspath(os.path.join(outdir, name))
        subprocess.run(["sips", "--cropOffset", str(y), str(x), "-c", str(h), str(w),
                        os.path.join(srcdir, src), "--out", out], check=True, capture_output=True)
        if srcdir != outdir:
            shutil.rmtree(srcdir, ignore_errors=True)
        print(f"{name}: {os.path.getsize(out) // 1024} KB", flush=True)


def steady(sizes, tol=0.01):
    """two renders of one page are the same picture when their PNG sizes differ by at most tol (a dropped icon or a
    missing row changes the size; the same page renders to the same bytes, give or take)"""
    a, b = sizes[-2:]
    return abs(a - b) <= tol * max(a, b, 1)


# what a driven shot waits for after load, besides the page script (layout_check's settle): the bundled font and
# every picture on the page
READY_JS = ("Promise.all([document.fonts.ready].concat(Array.from(document.images, i => i.decode().catch(() => 0))))"
            ".then(() => true)")


def _center(chrome, sel):
    """the middle of the first element sel finds, in the window's pixels (scrolled into view only when it is not)"""
    r = chrome.evaluate(f"(() => {{ const e = document.querySelector({json.dumps(sel)}); if (!e) return null; "
                        "e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); "
                        "return [r.left, r.top, r.width, r.height]; })()")
    if not r:
        raise RuntimeError(f"no element {sel!r} on the page")
    return r


def _mouse(chrome, kind, x, y, buttons=0):
    chrome.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left" if kind != "mouseMoved"
                                             or buttons else "none", "buttons": buttons, "clickCount": 1
                                             if kind != "mouseMoved" else 0, "pointerType": "mouse"}, session=True)


def drive(chrome, steps):
    """a driven shot's steps, in order, as a person would do them (nothing is pressed that sends anything):
    ("at", sel)              scroll the element to the top of the window, as a link to it would
    ("type", sel, text)      focus a text box and type text
    ("key", sel, key, n)     press a key n times in the element (ArrowDown, ArrowUp)
    ("drag", sel, rows)      press the mouse on the element and move it that many of its row's heights down (up: negative),
                             without letting go
    ("hover", sel, fx)       rest the pointer on the element, fx of its width from its left edge
    ("wait", seconds)"""
    for st in steps:
        kind, args = st[0], st[1:]
        if kind == "at":
            # then down from under the sticky header and page head, so nothing the shot is of sits beneath them
            ok = chrome.evaluate(f"(() => {{ const e = document.querySelector({json.dumps(args[0])}); "
                                 "if (!e) return false; e.scrollIntoView({block: 'start'}); "
                                 "const top = Math.max(0, ...Array.from(document.querySelectorAll('header.top, "
                                 "main>.toolbar'), x => getComputedStyle(x).position === 'sticky' ? "
                                 "x.getBoundingClientRect().bottom : 0)); "
                                 "const gap = e.getBoundingClientRect().top - top - 12; "
                                 "if (gap < 0) window.scrollBy(0, gap); return true; })()")
            if not ok:
                raise RuntimeError(f"no element {args[0]!r} on the page")
        elif kind == "type":
            if not chrome.evaluate(f"(() => {{ const e = document.querySelector({json.dumps(args[0])}); "
                                   "if (e) e.focus(); return document.activeElement === e; })()"):
                raise RuntimeError(f"cannot focus {args[0]!r}")
            for ch in args[1]:
                chrome.call("Input.insertText", {"text": ch}, session=True)
        elif kind == "key":
            sel, key, n = args
            chrome.evaluate(f"document.querySelector({json.dumps(sel)})?.focus()")
            for _ in range(n):
                for t in ("rawKeyDown", "keyUp"):
                    chrome.call("Input.dispatchKeyEvent", {"type": t, "key": key, "code": key,
                                                           "windowsVirtualKeyCode": {"ArrowDown": 40, "ArrowUp": 38}
                                                           .get(key, 0)}, session=True)
        elif kind == "drag":
            x, y, w, h = _center(chrome, args[0])
            x, y = x + w / 2, y + h / 2
            row = chrome.evaluate(f"document.querySelector({json.dumps(args[0])}).closest('tr')"
                                  ".getBoundingClientRect().height") or 40
            _mouse(chrome, "mouseMoved", x, y)
            _mouse(chrome, "mousePressed", x, y, 1)
            to = y + args[1] * row
            for k in range(1, 9):
                _mouse(chrome, "mouseMoved", x, y + (to - y) * k / 8, 1)
                time.sleep(0.03)
        elif kind == "hover":
            x, y, w, h = _center(chrome, args[0])
            _mouse(chrome, "mouseMoved", x + w * args[1], y + h / 2)
        elif kind == "wait":
            time.sleep(args[0])
        else:
            raise ValueError(f"unknown step {kind!r}")
    time.sleep(0.3)                     # the page's own answer to the last step (a list drawn, a note written)


# a shot narrower than this is a phone: the page's phone layout starts at 760 px (ui/css: max-width:760px)
PHONE_MAX = 761


def shoot_driven(port, out, path, h, w, steps, tries=3):
    """one shot with the page script on (steps: none, or drive()'s), over DevTools (tools/layout_check.py's Chrome: a private profile, every
    host but 127.0.0.1 resolving to nothing, the main frame's scrollbars hidden). Captured until two captures in a
    row agree (at most tries) -> the PNG sizes"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import layout_check as L
    chrome = L.Chrome(CHROME)
    try:
        # a phone width is emulated as a phone (tools/layout_check.py's 390 px pass does the same): its scroll bars
        # overlay the page, so it lays out at the full 390 px
        chrome.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "mobile": w < PHONE_MAX,
                                                           "deviceScaleFactor": 2 if w <= 1200 else 1}, session=True)
        chrome.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion",
                                                                 "value": "reduce"}]}, session=True)
        # a headless window never has the focus: without this a focused box loses it (and its list) at once
        chrome.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, session=True)
        # loaded again once when the page script didn't start (a busy machine: seen once in a run of 30 shots)
        for again in (True, False):
            status, err = chrome.load(f"http://127.0.0.1:{port}{path}")
            if err or status != 200:
                raise RuntimeError(f"{path}: {err or status}")
            st = chrome.settle(20)
            if not st.get("script") or st.get("js"):
                break
            if not again:
                raise RuntimeError(f"{path}: the page script did not start")
        # the page keeps a scroll bar's room (html{scrollbar-gutter:stable}), which a window without scroll bars
        # (--hide-scrollbars) still leaves as an empty 15 px strip on the right: given back for the picture (demo only)
        chrome.evaluate("document.documentElement.style.scrollbarGutter = 'auto'")
        chrome.evaluate(READY_JS)
        drive(chrome, steps)
        sizes, data = [], b""
        # the window's own part of the page, as a clip: a plain capture (with the emulated scale and reduced motion)
        # sends the page a made-up pointer move at half the coordinates, which ended a hover or moved a drag
        # before the picture was taken
        sx, sy = chrome.evaluate("[window.scrollX, window.scrollY]") or (0, 0)
        clip = {"x": sx, "y": sy, "width": w, "height": h, "scale": 1}
        for _ in range(tries):
            data = base64.b64decode(chrome.call("Page.captureScreenshot", {"format": "png", "clip": clip},
                                                session=True)["data"])
            sizes.append(len(data))
            if len(sizes) >= 2 and steady(sizes):
                break
            time.sleep(0.4)
        with open(out, "wb") as fh:
            fh.write(data)
        return sizes
    finally:
        chrome.close()


def set_theme(svc, theme):
    """a shot's theme as a saved Settings choice (review 3, A5): the header's theme word reads the running settings
    (svc.svc) and Settings → General's Theme field the config the page holds (svc.cfg), so both are set; setting
    only the first made a light shot's header say "Theme: Light (Settings)" over a Theme field saying Dark. In memory
    only: the config file is left as it is (a changed file would read as an edit since the config check)"""
    svc.svc["ui_theme"] = theme
    sv = svc.cfg.get("service") if isinstance(svc.cfg.get("service"), dict) else None
    if sv is None:
        sv = svc.cfg["service"] = {}
    if theme == "dark":
        sv.pop("ui_theme", None)            # the default, not written (as a Settings save leaves it)
    else:
        sv["ui_theme"] = theme


def shoot(svc, port, outdir, only=None, tries=3, shots=None):
    """each shot is rendered until two renders in a row agree (at most tries), keeping the largest: a render that
    lost icons or rows is smaller. A page that never settles is named, so it is checked by eye before a commit."""
    os.makedirs(outdir, exist_ok=True)
    unsteady = []
    for name, path, h, theme, w, *steps in shots or SHOTS:
        if only and name not in only:
            continue
        set_theme(svc, theme)
        out = os.path.abspath(os.path.join(outdir, name))
        # every shot is taken over DevTools, with the page script on and started: Chrome's own --screenshot could
        # catch a page before its script ran (the header box's old words) and left a scroll bar's gutter on a long
        # page (the header 15 px short, the sidebar's names wrapped). The phone shot too (review 4, A5): it was a
        # 390 px iframe, whose page kept a 15 px scroll bar strip and laid out at about 375 px
        sizes = shoot_driven(port, out, path, h, w, steps, tries)
        if not steady(sizes):
            unsteady.append(f"{name} ({', '.join(str(x) for x in sizes)} bytes)")
        if os.path.getsize(out) > 600 * 1024:            # README weight: a palette-free re-encode keeps text sharp
            subprocess.run(["sips", "-s", "format", "png", "-s", "formatOptions", "low", out], capture_output=True)
        print(f"{name}: {os.path.getsize(out) // 1024} KB", flush=True)
    set_theme(svc, "dark")
    if unsteady:
        print("check these by eye: their renders differed (a dropped icon or row?): " + "; ".join(unsteady),
              file=sys.stderr, flush=True)
    return unsteady


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", nargs="?", type=int, default=8799)
    ap.add_argument("--shoot", metavar="OUTDIR")
    ap.add_argument("--only", nargs="*", help="with --shoot: just these file names (a crop's name cuts just that crop)")
    ap.add_argument("--broken", action="store_true",
                    help="the demo with things failing: libraries down, failed jobs, open problems (not for the README)")
    ap.add_argument("--unraid", action="store_true",
                    help="the local connection (Unraid): apps found in a made-up appdata folder, the cache, mover and "
                         "parity checks, the clock on UTC (for review shots)")
    ap.add_argument("--big", action="store_true",
                    help="twelve libraries (four Read only, two 4K pairs), a Lidarr, an archived copy, current arr "
                         "versions, optional features off, results from an older version (for review shots)")
    ap.add_argument("--state", choices=("applied", "staged"),
                    help="applied: just applied, nothing staged (the --big default); staged: mid-review Changes "
                         "(the default without --big)")
    ap.add_argument("--jellyfin", action="store_true",
                    help="with --big: a connected Jellyfin beside Plex (its snapshot, a dry run, the weekly check)")
    ap.add_argument("--out-of-step", action="store_true",
                    help="with --big: every Managed library out of step with the plan, two Read only ones down and "
                         "a job stopped by a long exact error (Status, Tasks and To fix with long per-library lists)")
    ap.add_argument("--empty", action="store_true",
                    help="nothing to fix: To fix, Status's problems and the queue's flagged downloads empty (for the "
                         "review shots' all-clear states)")
    ap.add_argument("--many", action="store_true",
                    help="two Bazarrs and two qBittorrents, for reviews of Settings → Integrations' several-servers "
                         "cards and the Queue naming the qBittorrent")
    ap.add_argument("--seasons", action="store_true",
                    help="lists that repeat one season (11 stalled downloads, 15 episodes replaced with worse) and "
                         "title pages of long shows with mixed files, for reviews of Queue, Upgrades and a show's page")
    a = ap.parse_args()
    if a.jellyfin and not a.big:
        ap.error("--jellyfin needs --big (the Jellyfin demo is part of the big one)")
    if a.out_of_step and not a.big:
        ap.error("--out-of-step needs --big (its libraries are the big demo's)")
    tmp = tempfile.mkdtemp(prefix="optimizearr-demo-")
    try:
        svc = build(tmp, broken=a.broken, unraid=a.unraid, big=a.big, state=a.state, jellyfin=a.jellyfin,
                    many=a.many, out_of_step=a.out_of_step, empty=a.empty, seasons=a.seasons)
        srv = serve(svc, a.port)
        stop = threading.Event()
        threading.Thread(target=demo_worker, args=(svc, stop), daemon=True, name="demo-worker").start()
        if a.shoot:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            shoot(svc, a.port, a.shoot, a.only)
            crop(svc, a.port, a.shoot, a.only)
            srv.shutdown()
            return
        print(f"serving on http://127.0.0.1:{a.port}", flush=True)
        srv.serve_forever()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
