"""README screenshots: the real status page (service.py) on 127.0.0.1 with made-up sample data.

Nothing here talks to an arr, Plex or any other server. A demo config and made-up report files go into a temp folder,
the few live lookups (title pages, Wanted, Now playing, the safety checks) are answered from memory, and the page code
renders them exactly as it would on a real install. The titles are well-known movies and shows; every number, file,
indexer and release group pairing is invented.

    python3 docs/screenshots/make.py                          # serve on http://127.0.0.1:8799 until Ctrl-C
    python3 docs/screenshots/make.py 8800                     # another port
    python3 docs/screenshots/make.py --shoot docs/screenshots # write the PNGs with headless Chrome, then exit
    python3 docs/screenshots/make.py --broken                 # the same demo, with things failing (for review shots)
"""
import argparse, csv, datetime, gzip, http.server, json, os, random, shutil, subprocess, sys, tempfile, threading
import base64, html, re, time, urllib.parse, urllib.request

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


# ------------------------------------------------------------------------------------------------ the catalogue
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
           "NTb": "x264 Tier 2"}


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
    cfg["instances"]["radarr"].setdefault("features", {})["variants"] = ["Keep", "Lossless"]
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
def movie_files():
    """radarr and radarr-4k: one file a movie, as storage-audit lists them"""
    groups = [("Prof", "x265", "Bluray-1080p", 5200, 0.045), ("SEV", "x265", "Bluray-1080p", 4700, 0.05),
              ("QxR", "x265", "Bluray-1080p", 3700, 0.06), ("TAoE", "x265", "Bluray-1080p", 3200, 0.055),
              ("Tigole", "x265", "Bluray-1080p", 2700, 0.05), ("FLUX", "x264", "WEBDL-1080p", 1800, 0.06),
              ("NTb", "x264", "WEBDL-1080p", 1450, 0.055), ("CtrlHD", "x264", "Bluray-1080p", 1800, 0.11)]
    rows = []
    for i, (mid, title, year, tmdb, rt) in enumerate(MOVIES):
        g, codec, q, score, gbm = groups[(i * 5) % len(groups)] if mid not in (7, 12, 22, 23) else \
            groups[5 + (mid % 3)]
        size = int(rt * gbm * GB * (0.9 + 0.2 * rnd.random()))
        src = "BluRay" if q.startswith("Bluray") else "WEB-DL"
        name = f"{dotted(title)}.{year}.1080p.{src}.{'DDP5.1.' if src == 'WEB-DL' else ''}{codec}-{g}.mkv"
        rows.append({"lib": "radarr", "app": "radarr", "item": mid, "file": 1000 + mid, "title": title, "year": year,
                     "season": None, "tmdb": tmdb, "tvdb": None, "size": size, "hours": round(rt / 60, 3),
                     "codec": codec, "video": "HEVC" if codec == "x265" else "AVC", "res": "1920x800",
                     "hdr": "", "audio": "EAC3 5.1" if src == "WEB-DL" else "DTS 5.1", "score": score, "quality": q,
                     "path": f"/data/media/movies/{title.replace(':', '')} ({year})/{name}"})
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
                         ("NTb", "x264", 1450, 0.028), ("FLUX", "x264", 1800, 0.03)],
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
            share = now_x265 - (now_x265 - start_x265[n]) * d / 60 * (1 if now_x265 >= start_x265[n] else 0)
            x265 = int(round(tot * share))
            mis = {"radarr": 1, "sonarr": 2}.get(n, 0)        # the last point matches write_audit
            cut = {"radarr": 7, "sonarr": 46, "sonarr-anime": 3}.get(n, 0)
            lines.append({"at": stamp, "instance": n, "app": APP[n], "files": tot,
                          "bytes": int(sum(r["size"] for r in rows)),
                          "codec": {"x265": x265, "x264": tot - x265}, "tier": {},
                          "misscored": mis + (d // 6 if mis else 0), "monitored": tot,
                          "cutoff_unmet": cut + (d * (2 if n == "sonarr" else 1) // 3 if cut else 0),
                          "missing": {"radarr": 2, "sonarr": 9}.get(n, 0),
                          "free_bytes": int(free[n] + d * 2.6e10 + (d * 7919 % 13) * 1e9), "data_sha": "demo"})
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
             "group": grp.group(1) if grp else "", "size": f["size"], "res": 2160 if "2160p" in name else 1080,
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


def write_groups(sd):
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


def write_upgrades(sd):
    def up(title, rel, days, tier, old_tier, score, old_score, size, old_size, codec="x265", old_codec="x264",
           change="up"):
        return {"title": title, "date": at(days, rnd.randint(0, 9)), "release": rel, "change": change, "tier": tier,
                "old_tier": old_tier, "score": score, "old_score": old_score, "size": int(size * GB),
                "old_size": int(old_size * GB) if old_size else None, "codec": codec, "old_codec": old_codec}
    radarr_recent = [
        up("Arrival (2016)", "Arrival.2016.1080p.BluRay.x265-Prof", 0.1, "x265 Prof", "x264 Tier 1", 5200, 1800,
           5.4, 11.8),
        up("Interstellar (2014)", "Interstellar.2014.IMAX.1080p.BluRay.x265-SEV", 0.4, "x265 SEV", "x265 QxR", 4700,
           3700, 8.6, 11.2, old_codec="x265"),
        up("Whiplash (2014)", "Whiplash.2014.1080p.BluRay.x265-Prof", 1.2, "x265 Prof", "x264 Tier 2", 5200, 1450,
           4.1, 9.7),
        up("Sicario (2015)", "Sicario.2015.1080p.BluRay.x265-QxR", 2.3, "x265 QxR", "x264 Tier 1", 3700, 1800, 6.9,
           12.4),
        up("Ex Machina (2014)", "Ex.Machina.2014.1080p.BluRay.x265-Prof", 3.6, "x265 Prof", "x265 Tier 6", 5200,
           2700, 4.9, 5.6, old_codec="x265"),
        up("Oppenheimer (2023)", "Oppenheimer.2023.IMAX.1080p.BluRay.x265-SEV", 5.1, "x265 SEV", "x264 Tier 1",
           4700, 1800, 11.3, 18.9),
        up("Edge of Tomorrow (2014)", "Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD", 6.0, "x264 Tier 1",
           "x265 QxR", 1800, 3700, 13.2, 6.1, codec="x264", old_codec="x265", change="down"),
        up("The Grand Budapest Hotel (2014)", "The.Grand.Budapest.Hotel.2014.1080p.BluRay.x265-Prof", 8.0,
           "x265 Prof", None, 5200, None, 3.8, None, old_codec="", change="new"),
    ]
    sonarr_recent = [
        up("Slow Horses S04E06", "Slow.Horses.S04E06.1080p.ATVP.WEB-DL.DDP5.1.H.264-FLUX", 0.2, "x264 Tier 1", None,
           1800, None, 2.9, None, codec="x264", old_codec="", change="new"),
        up("The Bear S03", "The.Bear.S03.1080p.BluRay.x265-SEV", 0.9, "x265 SEV", "x264 Tier 2", 4700, 1450, 11.6,
           24.5),
        up("Andor S01", "Andor.S01.1080p.BluRay.x265-Prof", 2.8, "x265 Prof", "x264 Tier 1", 5200, 1800, 19.8, 41.2),
        up("Chernobyl S01", "Chernobyl.S01.1080p.BluRay.x265-Prof", 4.4, "x265 Prof", "x265 QxR", 5200, 3700, 7.4,
           9.1, old_codec="x265"),
    ]
    anime_recent = [
        up("Frieren: Beyond Journey's End S01", "Sousou.no.Frieren.S01.1080p.BluRay.x265-Prof", 1.7, "x265 Prof",
           "x264 Tier 2", 5200, 1450, 13.1, 31.0),
    ]

    def space(s7, s30, n7, n30, grew=0):
        return {"7": {"sized": n7, "saved": int(s7 * GB), "grew": 0, "grew_bytes": 0},
                "30": {"sized": n30, "saved": int(s30 * GB), "grew": grew, "grew_bytes": int(grew * 7.1 * GB)}}
    loop = {"key": 25, "item": 25, "title": "Edge of Tomorrow", "year": 2014,
            "flags": ["imported 3 times in 30 days", "downgraded: x265 QxR 3700 → x264 Tier 1 1800"],
            "chain": [{"date": at(21), "tier": "x265 QxR", "score": 3700, "change": "up",
                       "release": "Edge.of.Tomorrow.2014.1080p.BluRay.x265-QxR"},
                      {"date": at(13), "tier": "x264 Tier 1", "score": 1800, "change": "down", "old_tier": "x265 QxR",
                       "old_score": 3700, "old": "Edge.of.Tomorrow.2014.1080p.BluRay.x265-QxR",
                       "release": "Edge.of.Tomorrow.2014.Live.Die.Repeat.1080p.BluRay.x264-CtrlHD"},
                      {"date": at(6), "tier": "x264 Tier 1", "score": 1800, "change": "same",
                       "release": "Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD"}]}
    wj(os.path.join(sd, "upgrades.json"), {"at": at(0, 2), "days": 30, "instances": {
        "radarr": {"app": "radarr", "imports": 41, "counts": {"up": 29, "down": 1, "same": 3, "new": 8},
                   "score_gain": 61850, "space": space(27.4, 118.6, 6, 29, grew=1),
                   "sweep": {"searches": 412, "upgrades": 22, "new": 3, "saved": int(96.2 * GB)},
                   "moves": [["x264 Tier 1 → x265 Prof", 9], ["x264 Tier 1 → x265 SEV", 7],
                             ["x264 Tier 2 → x265 Prof", 5], ["x265 QxR → x265 SEV", 4], ["x265 QxR → x264 Tier 1", 1]],
                   "recent": radarr_recent, "flagged": [loop], "rows": []},
        "sonarr": {"app": "sonarr", "imports": 188, "counts": {"up": 131, "down": 0, "same": 12, "new": 45},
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
        {"instance": "radarr", "downloadId": "4C2E9A71B0D35F68E1A2", "title": "Arrival", "movieId": 31, "queue_id": 329,
         "release": "Arrival.2016.1080p.BluRay.x265-SEV", "category": "needs_you", "force_import": True,
         "detail": "Sample (the file is 5.4 GB)",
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
         "waiting": "strike 2 of 3", "qb": {"state": "stalledDL", "num_seeds": 0, "availability": 0.82}},
        {"instance": "radarr", "downloadId": "SABnzbd_nzo_77mfa2", "title": "Zodiac", "movieId": 22, "queue_id": 320,
         "release": "Zodiac.2007.Directors.Cut.1080p.BluRay.x265-Prof", "category": "unpacking",
         "detail": "SABnzbd: unpacking (repairing 3 blocks)", "protocol": "usenet", "status": "downloading",
         "waiting": "waiting to unpack (1 h of 24)"},
        {"instance": "sonarr-anime", "downloadId": "SABnzbd_nzo_c41de8", "title": "Spy x Family", "seriesId": 204,
         "queue_id": 77, "release": "Spy.x.Family.S02.1080p.BluRay.x265-Prof", "category": "unpacking",
         "detail": "SABnzbd: verifying", "protocol": "usenet", "status": "downloading",
         "waiting": "waiting to unpack (12 min of 24 h)"},
        {"instance": "radarr", "downloadId": "C0FFEE12AB34CD56EF78", "title": "Alien", "movieId": 14, "queue_id": 318,
         "release": "Alien.1979.Directors.Cut.1080p.BluRay.x264-UnknownUploader", "category": "fake",
         "detail": "far too small to be real: 212 MB for a 1080p movie", "protocol": "torrent",
         "status": "downloading", "act": True},
    ]
    delayed = [{"instance": "sonarr", "title": "Severance", "seriesId": 103, "queue_id": 421,
                "release": "Severance.S02E08.1080p.BluRay.x265-SEV", "protocol": "usenet",
                "status": "delay", "downloadId": "delay-421"}]
    wj(os.path.join(sd, "queue-clean.json"), {"at": at(0, 0, 12), "applied": False, "rows": rows, "delayed": delayed,
                                             "grab_loops": [], "settings": {"categories": {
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
    wj(os.path.join(sd, "storage-audit.json"), {"at": at(1, 3), "duplicates": [dup], "fs": {
        "untracked": [{"path": "/data/media/movies/Heat (1995)/Heat.1995.1080p.BluRay.x264-old.mkv",
                       "gb": 14.2, "instance": "radarr"}],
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
        base = {"profile": "1080p", "cutoff": "Bluray-1080p", "upgrades": True, "min_score": 0, "until_score": 5600,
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
                                                             "Settings → Tags: delete it")]),
        "radarr-4k": inst("radarr-4k", "5.28.0.10274", profile="2160p", cutoff="Remux-2160p", until_score=10000),
        "sonarr": inst("sonarr", "4.0.16.2944", cutoff="WEB 1080p"),
        "sonarr-4k": inst("sonarr-4k", "4.0.16.2944", profile="2160p", cutoff="WEB 2160p", until_score=10000),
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
            {"client": "SABnzbd", "version": "4.5.3", "ok": True, "connection": "downloading", "queue": 3,
             "downloading": 1, "stalled": 0, "post_processing": 2, "free_gb": 1844.2},
            {"client": "qBittorrent", "version": "5.1.2", "ok": True, "connection": "connected", "queue": 9,
             "downloading": 2, "stalled": 1, "post_processing": 0, "free_gb": 1844.2}],
        "coverage": [{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 0, "only_4k_titles": [], "only_hd": 20,
                      "only_hd_titles": ["Alien (1979)", "Arrival (2016)", "Drive (2011)"]}]})


def profiles(n):
    if APP[n] == "radarr":
        uhd = n.endswith("4k")
        q = [{"id": 1, "name": "2160p" if uhd else "1080p", "cutoff": "Remux-2160p" if uhd else "Bluray-1080p",
              "upgrades": True, "allowed": [["Remux-2160p", None], ["Bluray-2160p", None],
                                            ["WEB 2160p", ["WEBDL-2160p", "WEBRip-2160p"]]] if uhd else
              [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
              "min_score": 0, "until_score": 10000 if uhd else 5600, "min_upgrade": 100, "language": "Original"}]
        if not uhd:
            q.append(dict(q[0], id=2, name="1080p · Efficient", until_score=4800))
        return {"quality": q, "delay": [{"id": 1, "order": 1, "tags": [], "preferred_protocol": "usenet",
                                         "usenet_delay": 0, "torrent_delay": 60, "enable_usenet": True,
                                         "enable_torrent": True, "bypass_if_highest_quality": True}],
                "release": []}
    uhd = n.endswith("4k")
    return {"quality": [{"id": 1, "name": "2160p" if uhd else "1080p", "cutoff": "WEB 2160p" if uhd else "WEB 1080p",
                         "upgrades": True, "allowed": [["WEB 2160p", ["WEBDL-2160p", "WEBRip-2160p"]]] if uhd else
                         [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
                         "min_score": 0, "until_score": 10000 if uhd else 5600, "min_upgrade": 100,
                         "language": "Original"}],
            "delay": [{"id": 1, "order": 1, "tags": [], "preferred_protocol": "usenet", "usenet_delay": 0,
                       "torrent_delay": 120, "enable_usenet": True, "enable_torrent": True,
                       "bypass_if_highest_quality": True}],
            "release": [{"id": 3, "name": "No upscales", "enabled": True, "required": [],
                         "ignored": ["/\\bupscaled?\\b/i"], "tags": []}]}


def write_plex_check(sd):
    """plex-check's report, from the run the Jobs table shows (4 h ago, in step): Media servers reads the same run"""
    wj(os.path.join(sd, "plex-check.json"), {
        "at": at(0, 4), "counts": {"not_in_plex": 0, "unmatched": 0},
        "instances": {"radarr": {"files": 412, "missing": 0, "in_plex_roots": True},
                      "sonarr": {"files": 1873, "missing": 0, "in_plex_roots": True}}})


def write_scorecard(sd):
    ix = [("UsenetPrime", 214, 92, 0.6, 3.1, 71, {}, 10, None),
          ("NZBVault", 167, 88, 0.8, 4.4, 66, {"failed": 3}, 15, None),
          ("TorrentHub", 121, 74, 2.9, 19.5, 58, {"stalled": 9, "fake": 2}, 25, 20),
          ("Orbit NZB", 58, 61, 1.4, 7.8, 49, {"failed": 11}, 20, 30)]
    wj(os.path.join(sd, "scorecard.json"), {
        "at": at(0, 5)[:19], "days": 30, "grabs": sum(x[1] for x in ix),
        "indexers": [{"indexer": a, "grabs": b, "success": c, "median_h": d, "p90_h": e, "x265": f, "removed_by": g,
                      "priority": h, "suggest": i if i is not None else h} for a, b, c, d, e, f, g, h, i in ix],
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
                 "S1 not played, added 1460 d ago; S2 last played 790 d ago (per season; rule: over 730 d / never played "
                 "over 365 d); the newest 2 episode(s) kept (S3)")], "added": [], "removed": [],
         "waiting": [], "skipped": {"played within 120 days": 8, "added under 365 days ago": 2}}]})
    jd = os.path.join(sd, "journals")
    os.makedirs(jd, exist_ok=True)
    with open(os.path.join(jd, f"leaving-soon-{NOW - datetime.timedelta(hours=8):%Y%m%d-%H%M%S}.jsonl"), "w") as fh:
        fh.write(json.dumps({"at": at(0, 8), "instance": "plex", "method": "PUT", "path": "/library/collections",
                             "phase": "ok", "what": "add The Grand Budapest Hotel to Leaving Soon"}) + "\n")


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
                                           "skip"])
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
    "storage-audit": (27, 1, 655, "STORAGE AUDIT: 1 duplicate, 1 untracked folder"),
    "leaving-soon": (8, 0, 21, "LEAVING SOON: 5 in the collection, 1 added"),
    "plex-snapshot": (6, 0, 30, "done"), "watch-audit": (28, 0, 44, "WATCH AUDIT: no ideas"),
    "posters": (14, 0, 25, "done"),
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
        [{"guard": "queue", "state": "ok", "detail": "9 downloads in the queues (limit 25)"}]


def write_search_report(sd):
    """search-report.json, as the search-report job writes it: lanes today, snoozed titles, the give-up list"""
    t = time.time()
    snoozed = [{"key": f"sonarr:{950 + i}:1", "lane": "cf_score", "streak": 3 + i % 3, "next": t + (2 + i) * 86400,
                "near": [], "manual": False} for i in range(6)]
    give = [{"key": "radarr:25:", "lane": "x264", "streak": 7, "next": t + 5 * 86400,
             "near": [["x264 below the lowest rank this profile takes", 9]], "manual": False}]
    wj(os.path.join(sd, "search-report.json"), {
        "at": at(0, 5), "lanes": {"x264": {"per_day": 20, "today": 14}, "cf_score": {"per_day": 10, "today": 8},
                                  "missing": {"per_day": 5, "today": 3}},
        "snoozed": snoozed, "give_up": give,
        "near_miss_reasons": [["below the lowest rank this profile takes", 31], ["too large for the profile", 6]], "budget": None})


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
    if why:
        res["why_not"] = why_not_for(res)
    return res


def why_not_for(res):
    """the demo's read-only Why not answer for one title (the shape arrtool why-not --json gives)"""
    return {"query": res["title"], "season": None, "errors": [], "unreachable": [],
            "titles": [{"instance": res["instance"], "app": res["app"], "id": res["id"], "title": res["title"],
                        "year": res["year"], "monitored": True, "mode": res.get("mode") or "tiered",
                        "profile": res.get("profile"), "policy": "x265",
                        "file": (res.get("files") or [{}])[0].get("name") or "no file", "profile_best": 2500,
                        "notes": [],
                        "targets": [{"lane": "upgrade", "season": "", "reason": "x264 file", "skip": "searched 2 d ago",
                                     "queued": False, "streak": 3, "last_search": utc(2),
                                     "history": [{"at": utc(2), "result": "nothing better found",
                                                  "release": ""}],
                                     "near_miss": None, "min_tier": "t2",
                                     "plan": {"at": utc(0, 1), "position": 41, "eligible": 300},
                                     "lane_today": 4, "lane_per_day": 20}],
                        "verdict": "held: searched recently"}]}


def _title_info(lib, item):
    item = int(item)
    sf = [r for r in ALL_FILES if r["lib"] == lib and r["item"] == item]
    if APP.get(lib) == "radarr":
        mid = item if lib == "radarr" else item - 500
        _, title, year, tmdb, rt = MOVIE.get(mid, MOVIE[1])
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
                {"date": at(0, 3, 5), "event": "grabbed", "release": files[0]["scene"] if files else "",
                 "quality": files[0]["quality"] if files else "", "score": files[0]["score"] if files else None},
                {"date": at(13), "event": "downloadFolderImported",
                 "release": f"{dotted(title)}.{year}.1080p.BluRay.x264-CtrlHD", "quality": "Bluray-1080p", "score": 1800}]
        return {"instance": lib, "app": "radarr", "id": item, "title": title, "year": year, "monitored": True,
                "status": "released", "path": os.path.dirname(sf[0]["path"]) if sf else "", "size": sum(r["size"] for r in sf),
                "slug": dotted(title).lower(), "tmdbId": tmdb, "tvdbId": None, "imdbId": None,
                "profile": "1080p" if lib == "radarr" else "2160p", "variant": "Standard", "cutoff": "Bluray-1080p", "cutoff_score": 5600,
                "upgrades": True, "mode": "tiered" if lib == "radarr" else "protect", "protected": lib == "radarr-4k",
                "seasons": [], "files": files, "files_total": len(files), "history": hist}
    sid = item if lib != "sonarr-4k" else item - 600
    _, title, year, tvdb, seasons, eps, rt = SHOW.get(sid, SHOW[103])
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
            air = (datetime.date(year, 2, 18) + datetime.timedelta(days=7 * (ep - 1) + 365 * (sn - 1) * 3)).isoformat()
            if sid == 103 and sn == 2:
                air = (datetime.date(2025, 1, 17) + datetime.timedelta(days=7 * (ep - 1))).isoformat()
            has = r is not None and not (sid == 103 and sn == 1 and ep == 7)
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
    hist = [{"date": at(0, 5), "event": "downloadFolderImported",
             "release": f"{dotted(title)}.S02E07.1080p.BluRay.x265-SEV", "quality": "Bluray-1080p",
             "score": 4700},
            {"date": at(0, 5, 20), "event": "grabbed", "release": f"{dotted(title)}.S02E07.1080p.BluRay.x265-SEV",
             "quality": "Bluray-1080p", "score": 4700},
            {"date": at(9), "event": "downloadFolderImported", "release": f"{dotted(title)}.S01.1080p.BluRay.x265-Prof",
             "quality": "Bluray-1080p", "score": 5200}]
    return {"instance": lib, "app": "sonarr", "id": item, "title": title, "year": year, "monitored": True,
            "status": "continuing", "path": f"/data/media/tv/{title} ({year})", "size": sum(f["size"] for f in files),
            "slug": dotted(title).lower(), "tmdbId": None, "tvdbId": tvdb, "imdbId": None, "profile": "1080p",
            "variant": "Standard", "cutoff": "WEB 1080p", "upgrades": True, "mode": "tiered", "protected": False,
            "seasons": season_rows, "episodes": episodes, "files": files, "files_total": len(files), "history": hist}


def wanted(lib, page_n=1, sort="newest"):
    app = APP.get(lib, "radarr")
    cal = ([{"item": 112, "title": "Slow Horses", "season": 5, "episode": e, "ep_id": 112500 + e,
             "ep_title": f"Episode {e}", "date": at(-(7 * (e - 3) + 2))} for e in (3, 4)]
           if app == "sonarr" else [{"item": 18, "title": "Oppenheimer", "year": 2023, "date": at(-4)[:10],
                                     "kind": "digital"}])
    # the counts Trends' last point holds (write_history's cut and missing), so the two pages agree
    n_miss, n_cut = {"radarr": 2, "sonarr": 9}.get(lib, 0), {"radarr": 7, "sonarr": 46, "sonarr-anime": 3}.get(lib, 0)
    return {"instance": lib, "app": app, "page": page_n, "page_size": 50, "at": at(0, 0, 3), "errors": [],
            "missing": {"total": n_miss, "rows": [{"item": 29, "title": "Spirited Away", "year": 2001,
                                                   "date": "2002-09-20", "kind": "digital"}] if n_miss else []},
            "cutoff": {"total": n_cut, "rows": [{"item": 7, "title": "The Dark Knight", "year": 2008,
                                                 "date": "2008-12-09"}] if n_cut else []},
            "calendar": cal, "collections": []}


def now_playing(wait=False):
    return {"plex": True, "servers": [{"server": "Plex", "error": None}], "users": 2, "sessions": [
        {"title": "Severance", "kind": "episode", "season": 2, "episode": 7, "server": "Plex"},
        {"title": "Dune", "kind": "movie", "year": 2021, "server": "Plex"}]}


# ------------------------------------------------------------------------------------------------ build it
ALL_FILES = []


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
    upd = [{"old_name": "x264 Tier 2", "body": {"name": "x264 Tier 2"}, "why": "PixelForge added to its names"}]
    plan = {"instances": {
        "radarr": {"ops": ops("radarr", "radarr", "tiered", cf_update=upd, foreign_scored=[
            {"name": "IMAX Enhanced", "profiles": [["1080p", 100], ["1080p · Efficient", 100]], "kept": False,
             "zeroed": False}])},
        "sonarr": {"ops": ops("sonarr", "sonarr", "tiered", cf_update=upd, profile_update=[
            {"name": "1080p", "changes": ["score 'x265 Tier 8 compact (Edge2020, Vyndros)': 600 -> 800"]},
            {"name": "1080p · Efficient", "changes": ["score 'x265 Tier 8 compact (Edge2020, Vyndros)': 600 -> 800"]}],
            foreign_scored=[{"name": "x265 (HD)", "profiles": [["1080p", -10000], ["1080p · Efficient", -10000]],
                             "kept": False, "zeroed": False},
                            {"name": "AMZN", "profiles": [["1080p", 50]], "kept": False, "zeroed": False}])},
        "sonarr-anime": {"ops": ops("sonarr-anime", "sonarr", "tiered", cf_update=upd)}}, "scored_deletes": []}
    # made from the staged files, as `arrtool plan` records it: Changes then calls the plan current
    plan["desired_hash"] = T.desired_hash(T.Model(data_path=S.IMAGE_TIERS,
                                                  config_path=files.get("instances.json") or svc.config_path,
                                                  overlay_path=svc.overlay_path,
                                                  moves_path=files.get("rank-moves.json") or svc.moves_path))
    pf = os.path.join(svc.state_dir, "plans", f"plan-{NOW:%Y%m%d-%H%M%S}.json")
    wj(pf, plan)
    svc.plan_result = {"at": at(0, 0, 4), "rc": 0, "file": pf, "pending": True, "edits": edits,
                       "config": files.get("instances.json") or svc.config_path,
                       "data": S.IMAGE_TIERS, "overlay": svc.overlay_path,
                       "moves": files.get("rank-moves.json") or svc.moves_path,
                       "promote": sorted(files), "confirm_deletes": False, "summary": "PLAN: 5 change(s) planned",
                       "changes": "5 change(s) planned across 3 instance(s); 0 format delete(s)"}
    with open(os.path.join(svc.state_dir, "logs", "plan.log"), "w") as fh:
        fh.write("plan against the staged files (rank-moves.json, instances.json)\n"
                 "read radarr, radarr-4k (Read only), sonarr, sonarr-4k (Language guards only), sonarr-anime\n"
                 "\n===== radarr (radarr, Managed)\n  UPDATE CF   'x264 Tier 2'  (PixelForge added to its names)\n"
                 "\n===== sonarr (sonarr, Managed)\n  UPDATE CF   'x264 Tier 2'  (PixelForge added to its names)\n"
                 "  PROFILE     '1080p': score 'x265 Tier 8 compact (Edge2020, Vyndros)': 600 -> 800\n"
                 "\nFORMAT DELETES: none\n5 change(s) planned across 3 instance(s); 0 format delete(s)\n"
                 f"plan file: {pf}\n")
    svc.compute_simulate()      # as the plan job does after a good plan: Changes only reads the estimate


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
            "why": f"{e.get('group')} added to its names"} for e in edits if e.get("kind") == "move"]
    prof = {}
    for e in edits:
        if e.get("kind") == "score":
            prof.setdefault(e.get("instance"), []).append(
                {"name": "1080p", "changes": [f"score '{e.get('key')}' -> {e.get('value')}"]})
    plan = {"made": svc.clock().isoformat(), "tool": model.tool_info(), "desired_hash": T.desired_hash(model),
            "instances": {n: {"ops": ops(n, model.c["instances"][n]["app"], cf_update=list(upd),
                                         profile_update=prof.get(n, []))} for n in tiered}, "scored_deletes": []}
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
    while len(a) >= 2 and a[0] in ("--config", "--data", "--overlay", "--rank-moves"):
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
            lines = ["restored the backup's formats and profiles (demo: nothing was sent)", "RESTORE: done"]
        elif cmd == "rename-plan":
            write_rename_plan(self.svc.state_dir)
            lines = [f"rename plan: {os.path.join(self.svc.state_dir, 'rename-plan.json')}  (3 titles, monitored "
                     "first)", "RENAME PLAN: 3 titles"]
        elif cmd == "rename-apply":
            lines = ["renamed (demo: nothing was sent)", "RENAME: done"]
        else:
            lines = [JOB_RESULTS.get(name, (0, 0, 1, f"{cmd}: done (demo: answered from memory)"))[3]]
        log.write("\n".join(lines) + "\n")
        return 0, lines

    def spawn(self, args, log, on_line):
        log.write(f"\n===== {self.svc.clock():%Y-%m-%d %H:%M:%S} upgrade search (demo: no process)\n")
        return DemoProc()


def write_rename_plan(sd):
    """rename-plan.json as `arrtool rename-plan` writes it: the naming formats that lack codec and group, and the
    mis-scored titles (mismatches.json's three), monitored first"""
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
        "affected": [],
        "order": [{"instance": "sonarr", "id": 101, "title": "Breaking Bad", "monitored": True},
                  {"instance": "sonarr", "id": 108, "title": "Fargo", "monitored": True},
                  {"instance": "radarr", "id": 12, "title": "Gladiator", "monitored": True}]})


# the title each queue row's download is for (import-as says it in its plan)
DOWNLOAD_TITLES = {"4C2E9A71B0D35F68E1A2": "Arrival (2016)", "SABnzbd_nzo_k2v9q1": "Prisoners (2013)"}


def demo_preview(do, rest):
    """act --preview for one button: the shape arrtool prints, with made-up rows"""
    inst = _opt(rest, "instance") or "radarr"
    if do == "rename":
        return {"files": [{"file": 1012, "old": "Gladiator.2000.Extended.1080p.BluRay.10bit-TAoE.mkv",
                           "new": "Gladiator (2000) {edition-Extended} [Bluray-1080p][10bit][x265]-TAoE.mkv"}]}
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
    if do in T.FIX_RUN_ACTIONS:
        return {"title": "Test them again", "rows": [{"name": "TorrentHub"}, {"name": "Orbit NZB"}]}
    if do in T.FIX_FIELD_ACTIONS:
        # the real preview's shape (arrtool's act --preview): the setting in the arr's words, now -> after
        _app, field, value, _ok, words = T.FIX_FIELD_ACTIONS[do]
        before = {"mm-propers": "preferAndUpgrade", "mm-episode-title": "always", "delay-protocol": "usenet",
                  "indexer-disable": True, "indexer-priority": 25, "indexer-reject-blocklisted": False}.get(do)
        name = ("Media management" if do.startswith("mm-") else "delay profile 1" if do == "delay-protocol" else
                "Orbit NZB")
        where = "Prowlarr" if do in T.FIX_PROWLARR_ACTIONS else inst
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
        return _done(args, "imported 1 file (demo: nothing was sent)" if "--apply" in rest else
                     f"would import 1 file: {DOWNLOAD_TITLES.get(_opt(rest, 'download'), 'Prisoners (2013)')} "
                     "[Bluray-1080p] (demo)")
    if cmd == "restore":
        return _done(args, "would restore 2 formats and 1 profile (demo: nothing was read)")
    return _json_done(args, {"ok": True, "rows": [], "more": 0, "safety_stop": [], "summary": ["nothing to do (demo)"],
                             "preview": {"rows": []}, "message": f"{cmd}: nothing to do (demo: nothing was sent)"})


def demo_explain(args):
    """the read-only lookups: explain (this tool's own formats, worked out here), why-not, title-info, wanted..."""
    cmd, rest, _ = _cmd(args)
    if cmd == "explain":
        titles = [x.split("=", 1)[1] for x in rest if x.startswith("--title=")]
        only = rest[rest.index("--only") + 1:rest.index("--only") + 2] if "--only" in rest else None
        res = T.bench_titles(DEMO[0].load_model(), titles, only)
        if "--offline" not in rest:
            # asked the arr: the real explain's shape, with the demo arr agreeing with this tool's own formats
            for one in res:
                for r in one["instances"]:
                    e = r["expected"]
                    r.update(parsed_group=one["title"].rsplit("-", 1)[-1] if "-" in one["title"] else "",
                             live={"formats": list(e["formats"]), "score": e["score"]}, mismatch=[])
        return _done(args, json.dumps(res[0] if len(res) == 1 else {"results": res, "fixtures": []}))
    if cmd == "why-not":
        t = (_opt(rest, "title") or "").lower()
        hit = next(((lib, item) for lib, item, tt in DEMO_TITLES if tt.lower() == t), ("radarr", 5))
        return _done(args, json.dumps(why_not_for(_title_info(*hit))))
    if cmd == "title-info":
        return _done(args, json.dumps(title_info(_opt(rest, "instance"), _opt(rest, "item"), "--why-not" in rest)))
    if cmd == "wanted":
        return _done(args, json.dumps(wanted(_opt(rest, "instance"), int(_opt(rest, "page") or 1))))
    if cmd == "leaving-soon":
        return _done(args, "it stays out of Leaving Soon: played 12 days ago (demo: answered from memory)")
    return _done(args, json.dumps({"ok": True, "found": [], "apps": [], "instances": {}, "errors": [], "at": at(0)}))


def demo_key_test(args):
    _, rest, _ = _cmd(args)
    return _done(args, f"OK {rest[-1] if rest else 'the key'}: answered from memory (the demo sends nothing)")


def demo_np(args):
    return _done(args, json.dumps(now_playing()))


def demo_regex(rx, titles, timeout=None):
    r = re.compile(rx)
    return [[m.start(), m.end()] if m else None for m in (r.search(t) for t in titles)]


def demo_test_notify(index):
    raise ValueError("the demo sends no notification (nothing leaves this machine)")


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
BROKEN_VERIFY_SUMMARY = ("VERIFY FAILED - the sweep is locked. Why: radarr: Heat.1995.1080p.BluRay.x265-Prof scored 0, "
                         "expected 4860 (and 1 more)")
BROKEN_VERIFY_LINES = ["  FAIL radarr: Heat.1995.1080p.BluRay.x265-Prof scored 0, expected 4860",
                       "  FAIL sonarr: Severance.S01E01.1080p.WEB.x265-SEV scored 0, expected 4860",
                       BROKEN_VERIFY_SUMMARY]
BROKEN_TRACEBACK = ["Traceback (most recent call last):",
                    "  File \"/app/arrtool.py\", line 24188, in cmd_scorecard",
                    "    rows = [grab_row(h) for h in history]",
                    "  File \"/app/arrtool.py\", line 24101, in grab_row",
                    "    return {\"indexer\": h[\"data\"][\"indexerId\"]}",
                    "KeyError: 'indexerId'"]


def make_broken(svc):
    """`--broken`: the demo's made-up state with things failing, so a review can see the error pages without a real
    server breaking. One library down (connection refused), one with a refused key, one answering HTTP 500; a failed
    job (a traceback), one that timed out and two stopped by the down library; open problems (config check failed, queue-clean safety stop, state not
    writable); the upgrade search held by the failed check; a failed Apply; a failed delivery; and a flash on load
    (Status opens with it). The same stand-ins as the rest of the demo: nothing is sent, nothing is started."""
    sd = svc.state_dir
    fp = os.path.join(sd, "fleet.json")
    fl = T.read_json_quiet(fp)
    for n in BROKEN_DOWN:
        fl["instances"].pop(n, None)
    fl["unreachable"] = list(BROKEN_DOWN)
    fl["connect_errors"] = dict(BROKEN_DOWN)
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
        "Check again didn't finish: radarr-4k refused the connection, sonarr-4k refused its key, sonarr-anime "
        "answered HTTP 500.", "apps")
    svc.broken_demo = True
    svc.save()


def build(tmp, broken=False):
    cfg = demo_config(tmp)
    cpath = os.path.join(tmp, "instances.json")
    wj(cpath, cfg)
    wj(os.path.join(tmp, "overlay.json"), {"schema": 1, "instances": {}})
    os.environ.pop(S.TOKEN_ENV, None)
    svc = S.Service(cpath, runner=None, clock=lambda: NOW, notifier=lambda *a: None)
    sd = svc.state_dir
    ALL_FILES[:] = movie_files() + episode_files()
    hermetic(svc)                                 # before anything can run: every arrtool run answered from memory
    write_history(sd, ALL_FILES)
    write_audit(sd)
    write_audit_snapshot(sd, ALL_FILES)
    write_mismatches(sd)
    write_import_check(sd)
    write_groups(sd)
    write_upgrades(sd)
    write_queue(sd)
    write_storage(sd, ALL_FILES)
    write_fleet(sd)
    write_scorecard(sd)
    write_plex_check(sd)
    write_leaving_soon(sd)
    write_sweep(sd, ALL_FILES)
    write_search_report(sd)
    fill_posters(sd)
    write_service_state(svc)
    model_info = svc.load_model().tool_info()
    svc._guards = lambda: (guards(), model_info)
    svc.password_set = lambda: True               # a page password exists, and we are logged in (DemoHandler._role)
    svc.title_info = title_info
    svc.wanted = wanted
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
    stage_changes(svc)
    svc.import_preview("decluttarr", DEMO_IMPORT, {})
    SCRUB[:] = [(tmp, "/config"), (ROOT, "/app")]
    if broken:
        make_broken(svc)
    return svc


SCRUB = []        # (this machine's temp and repo folders, what a container would show)


class DemoHandler(S.Handler):
    def _role(self):                     # the owner's login, so every button shows
        return "admin"

    def send_header(self, k, v):
        # the phone shot frames the page at 390 px (headless Chrome's window is never that narrow): same-site only
        if k == "X-Frame-Options":
            v = "SAMEORIGIN"
        elif k == "Content-Security-Policy":
            # the icons are inlined as data: URLs in the demo (inline_icons), so a shot never waits for them
            v = v.replace("frame-ancestors 'none'", "frame-ancestors 'self'").replace("img-src 'self'",
                                                                                     "img-src 'self' data:")
        return super().send_header(k, v)

    def do_GET(self):
        if self.path == "/" and getattr(self.service, "broken_demo", False):
            self.path = f"/?error={BROKEN_FLASH_ID}"        # --broken: Status opens with its flash
        if self.path.startswith("/__theme"):         # the review scripts' theme switch: /__theme?t=light
            t = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("t", [""])[0]
            if t in S.UI_THEMES:
                self.service.svc["ui_theme"] = t
            self.send_response(204)
            self.end_headers()
            return None
        if self.path.startswith("/__phone"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            src, h = q.get("u", ["/"])[0], int(q.get("h", ["1700"])[0])
            page = (f'<!DOCTYPE html><html><body style="margin:0;background:#1e1e1e"><iframe src="{html.escape(src)}" '
                    f'style="border:0;width:390px;height:{h}px;display:block"></iframe></body></html>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return None
        if self.path.startswith("/__at"):
            # one section of a long page: the page in a full-window frame opened at the section's #id (the browser
            # scrolls a frame to its fragment as it loads; no script, the page's CSP covers this wrapper too)
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            src, at_id = q.get("u", ["/"])[0], re.sub(r"[^\w-]", "", q.get("id", [""])[0])
            page = (f'<!DOCTYPE html><html><body style="margin:0;overflow:hidden"><iframe src="{html.escape(src)}#'
                    f'{at_id}" style="border:0;width:100vw;height:100vh;display:block"></iframe></body></html>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return None
        return super().do_GET()

    def _send(self, code, body, *a, **kw):
        ctype = a[0] if a else kw.get("ctype", "")
        if isinstance(body, bytes) and str(ctype).startswith("text/css"):
            body = inline_icons(body.decode()).encode()
        elif isinstance(body, str):
            for old, new in SCRUB:
                body = body.replace(old, new)
            body = inline_icons(body)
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
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), type("Bound", (DemoHandler,), {"service": svc}))


# (file, path, window height, theme, width)
SHOTS = [("status.png", "/", 1160, "dark", 1440),
         ("status-light.png", "/", 1160, "light", 1440),
         ("mobile.png", "/__phone?u=/fix&h=800", 800, "dark", 390),
         # the README tour's six: 1100 wide at 2x, so a half-width cell on GitHub stays readable
         ("fix.png", "/fix", 895, "dark", 1100),
         ("queue.png", "/queue", 1175, "dark", 1100),
         ("upgrades.png", "/upgrades", 1150, "dark", 1100),
         ("title-series.png", "/title?lib=sonarr&id=103", 1000, "dark", 1200),
         ("storage.png", "/storage?show=holdouts", 1180, "dark", 1440),
         ("leaving-soon.png", "/leaving-soon", 925, "dark", 1100),
         ("leaving-soon-rules.png", "/__at?u=/leaving-soon&id=rules", 820, "dark", 1440),
         ("title-movie.png", "/title?lib=radarr&id=5", 1150, "dark", 1440),
         ("title-movie-light.png", "/title?lib=radarr&id=5", 1150, "light", 1440),
         ("tiers.png", "/tiers", 1390, "dark", 1440),
         ("tiers-suggested.png", "/__at?u=/tiers&id=suggested-ranks", 590, "dark", 1440),
         ("storage-copies.png", "/storage?view=copies&lib=radarr", 1130, "dark", 1440),
         ("fix-storage.png", "/fix?tab=storage", 1455, "dark", 1440),
         ("apps.png", "/apps", 1110, "dark", 1440),
         ("indexers.png", "/indexers", 1275, "dark", 1440),
         ("changes.png", "/changes", 1420, "dark", 1440),
         ("profiles.png", "/profiles", 1180, "dark", 1440),
         ("settings.png", "/settings?tab=keys", 960, "dark", 1440),
         ("settings-import.png", "/settings?tab=import", 1515, "dark", 1440),
         ("templates-formats.png", "/templates?show=formats&cat=HDR", 1270, "dark", 1440),
         ("trends.png", "/trends", 1270, "dark", 1440)]


# (file, the shot it is cut from, (x, y, width, height) in that shot's pixels): the README hero, the Upgrades page
# from the Looping titles card through the Arrival row, without the sidebar, so the first screen shows the point
CROPS = [("upgrades-hero.png", "upgrades.png", (418, 580, 1782, 1468))]


def crop(svc, port, outdir, only=None):
    """cut each CROPS picture from its shot; with --only naming the crop but not its shot, the shot is rendered into
    a temp folder, so the shot already in outdir stays as it is"""
    for name, src, (x, y, w, h) in CROPS:
        if only and name not in only:
            continue
        srcdir = outdir
        if only and src not in only:
            srcdir = tempfile.mkdtemp(prefix="optimizearr-crop-")
            shoot(svc, port, srcdir, [src])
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


def shoot(svc, port, outdir, only=None, tries=3):
    """each shot is rendered until two renders in a row agree (at most tries), keeping the largest: a render that
    lost icons or rows is smaller. A page that never settles is named, so it is checked by eye before a commit."""
    os.makedirs(outdir, exist_ok=True)
    unsteady = []
    for name, path, h, theme, w in SHOTS:
        if only and name not in only:
            continue
        svc.svc["ui_theme"] = theme
        out = os.path.abspath(os.path.join(outdir, name))
        best, sizes = None, []
        for i in range(tries):
            tmp = f"{out}.{i}.png"
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}",
                            "--virtual-time-budget=10000",
                            "--run-all-compositor-stages-before-draw",
                            "--force-device-scale-factor=" + ("2" if w <= 1200 else "1"), f"--screenshot={tmp}",
                            f"http://127.0.0.1:{port}{path}"], check=True, capture_output=True, timeout=120)
            sizes.append(os.path.getsize(tmp))
            if best is None or sizes[-1] > os.path.getsize(best):
                if best:
                    os.remove(best)
                best = tmp
            else:
                os.remove(tmp)
            if len(sizes) >= 2 and steady(sizes):
                break
        os.replace(best, out)
        if not steady(sizes):
            unsteady.append(f"{name} ({', '.join(str(x) for x in sizes)} bytes)")
        if os.path.getsize(out) > 600 * 1024:            # README weight: a palette-free re-encode keeps text sharp
            subprocess.run(["sips", "-s", "format", "png", "-s", "formatOptions", "low", out], capture_output=True)
        print(f"{name}: {os.path.getsize(out) // 1024} KB", flush=True)
    svc.svc["ui_theme"] = "dark"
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
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="optimizearr-demo-")
    try:
        svc = build(tmp, broken=a.broken)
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
