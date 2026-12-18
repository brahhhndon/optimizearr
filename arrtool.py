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

Read-only commands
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
  relabel-lo [--apply]         legacy x264 under lo_gbh GB/h -> LEGACY264LO (Standard titles only)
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
  relabel-hq [--apply]         x264 at/above hq_gbh GB/h but under the Large size -> LEGACY264HQ, scored like a
                               Large x264 file: no x264 replaces it, Tier 6 x265 and up still do (Standard titles)
  label-imports [--apply]      files with no release group -> LEGACY264 / LEGACY265
  label-fragments [--apply]    x265 episodes whose "group" is an episode-title fragment -> LEGACY265
  sweep [--apply]              guarded upgrade searches over four lanes (x264, low x265, cutoff unmet, missing)
                               and three fix lanes, off until given searches a day (language, hdr, badfile)
  overlay-pin [--apply]        resolve overlay titles to tvdbIds and write them into overlay.json
  backup | restore DIR [--apply --understood] | undo-labels JOURNAL [--apply]
  plex-snapshot                record every Plex movie's/episode's date added (read-only; nightly in the container)
  plex-addedat [--days N] [--include-renames] [--apply] | --undo JOURNAL [--apply]
                               upgraded (with --include-renames, also renamed) titles get their original Plex date
                               added back, locked (dry run first)
  leaving-soon [--apply] | --undo JOURNAL [--apply]
                               titles the leaving_soon rules pick go into a Plex collection for a grace period; after
                               it, plan offers to unmonitor them (never deletes; dry run without --apply)

Suggestions only (read-only, nothing is changed)
  watch-audit [--show N]       from Tautulli watch history: big unwatched titles for Efficient (GB reclaimable),
                               rewatched titles for Keep, transcoded 4K titles with no 1080p copy

Standard library only (Python 3.9+). Run: python3 arrtool.py doctor
"""
import argparse, collections, contextlib, copy, csv, datetime, errno, functools, glob, gzip, hashlib, io, json, math, os, re, shlex, sqlite3, \
    socket, stat, subprocess, sys, tarfile, threading, time, unicodedata
import concurrent.futures
import http.client, urllib.error, urllib.parse, urllib.request
import signal

import statedb  # noqa: E402  the state database (1.1.0): journals, Trends, snapshots, Find; files stay the record

VERSION = "1.0.10"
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
# protect mode's refusals. PARTS_SHA256 is the sha of the parts' text, so arrtool.py's own sha (tool_info, a plan's
# fingerprint, the page's "Optimizearr was updated") changes whenever a part does: tests/test_arrtool_parts.py checks
# it and prints the new value.
PARTS = ("model", "formats", "gates", "connect", "planning", "execution", "commands", "file_fixes", "reports", "sweep",
         "page_reads", "queue_clean", "qbit", "torrent_clients", "torrent_reports", "plex", "leaving_soon", "watches",
         "safe_commands", "side_apps", "storage", "hygiene_media", "keys", "importers")
PARTS_DIR = os.path.join(TOOL_DIR, "arrtool_parts")
PART_FILES = tuple(os.path.join(PARTS_DIR, p + ".py") for p in PARTS)
PARTS_SHA256 = "5d61ee352c0ce78d30c1555d81e886dbde4a9ebd8cb0875f2f7305634480378c"


def _load_parts():
    import importlib.machinery
    for path in PART_FILES:
        name = "arrtool_parts." + os.path.basename(path)[:-3]
        exec(importlib.machinery.SourceFileLoader(name, path).get_code(name), globals())


_load_parts()


# ================================================================= build 5: upgrade-search extras, Unpackerr, cross-seed
# sweep.max_searches_per_hour (sweep_guards and the batch loop), sweep.cutoff_season_search (wanted_targets marks the
# cutoff lane's seasons; search_target sends one SeasonSearch), sweep.recent_release_retry (plan_skip), and
# sweep.lane_exclude_tags (sweep_tag_sets / tag_skip). All off unless the config sets them.
RECENT_RETRY_DEFAULTS = {"hours": 24, "every_hours": 2, "max_per_day": 20}
RECENT_RETRY_LIMITS = {"hours": (1, 168), "every_hours": (1, 168), "max_per_day": (1, 200)}
SWEEP_HOURLY_MAX = 1000
SWEEP_LANE_MAX = 5000            # searches a day for one lane (sweep.lanes), as max_searches_per_day's field


def sweep_extras_check(c):
    """the build-5 sweep keys and the unpackerr / cross_seed blocks: shapes only (die on a wrong one)"""
    sw = c.get("sweep") if isinstance(c.get("sweep"), dict) else {}
    v = sw.get("max_searches_per_hour")
    if v is not None and not (_plain_int(v) and v <= SWEEP_HOURLY_MAX):
        die(f"config: sweep.max_searches_per_hour is a whole number from 0 (no cap) to {SWEEP_HOURLY_MAX}")
    v = sw.get("cutoff_season_search")
    if v is not None and not isinstance(v, bool):
        die("config: sweep.cutoff_season_search is true or false (off by default)")
    rr = sw.get("recent_release_retry")
    if rr is not None:
        bad = [k for k in rr if not k.startswith("_") and k not in RECENT_RETRY_DEFAULTS] if isinstance(rr, dict) \
            else ["(not an object)"]
        if bad:
            die('config: sweep.recent_release_retry is {"hours": 24, "every_hours": 2, "max_per_day": 20}; unknown: '
                f"{bad}")
        for k, (lo, hi) in RECENT_RETRY_LIMITS.items():
            x = rr.get(k)
            if x is not None and not (_plain_int(x) and lo <= x <= hi):
                die(f"config: sweep.recent_release_retry.{k} is a whole number from {lo} to {hi}")
        if _plain_int(rr.get("every_hours")) and rr["every_hours"] > (rr.get("hours") or RECENT_RETRY_DEFAULTS["hours"]):
            die("config: sweep.recent_release_retry.every_hours can't be longer than its hours")
    lx = sw.get("lane_exclude_tags")
    if lx is not None:
        if not isinstance(lx, dict) or any(not k.startswith("_") and (k not in LANE_ORDER or not isinstance(v, list) or
                                                                      not all(isinstance(t, str) for t in v))
                                           for k, v in lx.items()):
            die(f'config: sweep.lane_exclude_tags maps a lane ({", ".join(LANE_ORDER)}) to tag labels, e.g. '
                '{"cutoff": ["no-upgrade"]}')
    lv = sw.get("lanes")
    if lv is not None:
        bad = [k for k, v in lv.items() if not k.startswith("_") and (k not in LANE_ORDER or not (
            v is None or (_plain_int(v) and v <= SWEEP_LANE_MAX)))] if isinstance(lv, dict) else ["(not an object)"]
        if bad:
            die(f"config: sweep.lanes gives each lane ({', '.join(LANE_ORDER)}) its searches a day: a whole number "
                f"from 0 (off) to {SWEEP_LANE_MAX}, or null (no lane cap); wrong: {bad[:5]}")
    uc = c.get("unpackerr")
    if uc is not None:
        if not isinstance(uc, dict) or [k for k in uc if not k.startswith("_") and k not in UNPACKERR_KEYS]:
            die(f"config: unpackerr takes {sorted(UNPACKERR_KEYS)} (url is its web server with metrics on, log_path "
                "its log file)")
        if not uc.get("url") and not uc.get("log_path"):
            die("config: unpackerr needs url (its web server, metrics = true) or log_path (its log file)")
        if uc.get("url") and not re.match(r"^https?://[^\s/@]+(/[^\s@]*)?\Z", str(uc["url"])):
            die("config: unpackerr.url must be http(s)://host:port (no user or password in it)")
        if uc.get("api_key_env") is not None and not (isinstance(uc["api_key_env"], str) and
                                                      _ENV_NAME.match(uc["api_key_env"])):
            die("config: unpackerr.api_key_env names an environment variable, e.g. UNPACKERR_API_KEY")
        mw = uc.get("max_wait_hours")
        if mw is not None and not (_plain_int(mw) and 1 <= mw <= 720):
            die("config: unpackerr.max_wait_hours is a whole number from 1 to 720")
    xc = c.get("cross_seed")
    if xc is not None:
        if not isinstance(xc, dict) or [k for k in xc if not k.startswith("_") and k not in CROSS_SEED_KEYS]:
            die(f"config: cross_seed takes {sorted(CROSS_SEED_KEYS)}")
        if xc.get("url") and not re.match(r"^https?://[^\s/@]+(/[^\s@]*)?\Z", str(xc["url"])):
            die("config: cross_seed.url must be http(s)://host:port (no user or password in it)")
        if xc.get("api_key_env") is not None and not (isinstance(xc["api_key_env"], str) and
                                                      _ENV_NAME.match(xc["api_key_env"])):
            die("config: cross_seed.api_key_env names an environment variable, e.g. CROSS_SEED_API_KEY")
        tr = xc.get("trigger_after_upgrade")
        if tr is not None and not isinstance(tr, bool):
            die("config: cross_seed.trigger_after_upgrade is true or false (off by default)")
        if tr is True and not (xc.get("url") and xc.get("api_key_env")):
            die("config: cross_seed.trigger_after_upgrade needs cross_seed.url and cross_seed.api_key_env")
        mh = xc.get("max_per_hour")
        if mh is not None and not (_plain_int(mh) and 1 <= mh <= CROSS_SEED_MAX_PER_HOUR_CAP):
            die(f"config: cross_seed.max_per_hour is a whole number from 1 to {CROSS_SEED_MAX_PER_HOUR_CAP}")
        if xc.get("config_path") is not None and not isinstance(xc["config_path"], str):
            die("config: cross_seed.config_path is the path of cross-seed's config.js, as this tool sees it")


def recent_retry_conf(sw):
    """sweep.recent_release_retry with its defaults, or {} when it is not set (off)"""
    rr = (sw or {}).get("recent_release_retry")
    if not isinstance(rr, dict):
        return {"max_per_day": 0}
    return dict(RECENT_RETRY_DEFAULTS, **{k: v for k, v in rr.items() if k in RECENT_RETRY_DEFAULTS and _plain_int(v)})


def recent_retry_due(r, last, sw, now_ts):
    """a missing title released in the last recent_release_retry.hours, last searched at least every_hours ago:
    -> when its window ends (the sweep may search it again now), else None"""
    rc = recent_retry_conf(sw)
    rel = r.get("released")
    if not rc.get("hours") or r.get("lane") != "missing" or not isinstance(rel, (int, float)) or rel > now_ts:
        return None
    until = rel + rc["hours"] * 3600
    if now_ts >= until or now_ts - (last or 0) < rc["every_hours"] * 3600:
        return None
    return until


def hot_retries_today(meta, now_ts=None):
    """searches sent in the last 24 h as retries in the window after release (recent_release_retry.max_per_day)"""
    t = (now_ts or time.time()) - 86400
    return sum(1 for v in (meta or {}).values() if isinstance(v, dict) and (v.get("hot_last") or 0) >= t)


SERIES_SKIP_SEASON = "*"         # sweep-meta.json's key for a whole series: "library:seriesId:*"


def series_skip(meta, r, now_ts):
    """why the upgrade search leaves this Sonarr target alone because the owner skipped its whole series, or "" """
    if r.get("app") not in (None, "sonarr") or r.get("season") in (None, ""):
        return ""
    m = (meta or {}).get(f"{r['instance']}:{r['id']}:{SERIES_SKIP_SEASON}")
    if not (isinstance(m, dict) and m.get("manual") and (m.get("next") or 0) > now_ts):
        return ""
    return ("whole series skipped by you, until you search it again" if m["next"] >= SNOOZE_FOREVER else
            f"whole series skipped by you until {datetime.datetime.fromtimestamp(m['next']):%m-%d}")


def sweep_snooze_series(model, n, app, item, days, label, jpath):
    """Skip a whole series in the upgrade search (days: 7/30/90/forever) or Stop skipping (days None): one key,
    "library:seriesId:*", in sweep-meta.json, this tool's own state. No arr call. Its seasons' own skips stay as they
    are; while the series skip is set it wins (plan_skip). Refused while a sweep holds its lock."""
    if app != "sonarr":
        die("a whole series is skipped on a Sonarr library; a movie is skipped on its own")
    if days is not None and days not in SNOOZE_DAYS:
        die(f"--days: one of {', '.join(SNOOZE_DAYS)}")
    if not _plain_int(item):
        die("--item: the arr's id for the series")
    key = f"{n}:{item}:{SERIES_SKIP_SEASON}"
    handle = take_sweep_lock(state_path(model, "sweep.lock"), lambda held: (
        "the upgrade search is running now (it holds its lock and would overwrite the change): try again when it has "
        "finished, or stop it after its batch"))
    try:
        meta = load_meta(model)
        m = meta.get(key) if isinstance(meta.get(key), dict) else {}
        if days is None:
            if not ((m.get("next") or 0) > time.time() and m.get("manual")):
                die(f"{label} is not skipped as a whole series")
            meta.pop(key, None)
            what, msg = (f"Search the whole series again: {label}",
                         f"{label} is back in the upgrade search (a season you skipped on its own stays skipped)")
        else:
            m = {"next": SNOOZE_FOREVER if days == "forever" else int(time.time() + int(days) * 86400),
                 "manual": days, "series": True}
            meta[key] = m
            what = f"Skip the whole series {days}{'' if days == 'forever' else ' days'}: {label}"
            msg = (f"{label}: every season is skipped in the upgrade search " +
                   ("until you search it again" if days == "forever" else f"for {days} days"))
        j = Journal(jpath)
        j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="attempt", what=what)
        try:
            save_meta(model, meta)
        except OSError as e:
            j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="error", what=what, error=str(e)[:200])
            die(f"could not save the sweep's state: {e}")
        j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="ok", what=what)
    finally:
        handle.release()
    return msg


def sweep_caps(model, state=None, meta=None, now_ts=None):
    """the upgrade search's caps and build-5 settings, with what they have counted (search-report, the page)"""
    sw = model.c.get("sweep") or {}
    now_ts = now_ts or time.time()
    state = state if isinstance(state, dict) else {}
    rc = recent_retry_conf(sw)
    return {"per_hour": sw.get("max_searches_per_hour") or 0, "last_hour": searches_last_hour(state, now_ts),
            "per_day": sw.get("max_searches_per_day") or 0, "last_24h": searches_today(state, now_ts),
            "cutoff_season_search": sw.get("cutoff_season_search") is True,
            "recent_release_retry": ({k: rc[k] for k in RECENT_RETRY_DEFAULTS} if rc.get("hours") else None),
            "retries_today": hot_retries_today(meta, now_ts),
            "lane_exclude_tags": {k: [str(t) for t in v][:20] for k, v in (sw.get("lane_exclude_tags") or {}).items()
                                  if k in LANE_ORDER and isinstance(v, list)},
            "series_skipped": sorted(k for k, v in (meta or {}).items() if isinstance(k, str) and
                                     k.endswith(":" + SERIES_SKIP_SEASON) and isinstance(v, dict) and v.get("manual")
                                     and (v.get("next") or 0) > now_ts)[:300]}


# ---------------------------------------------------------------- Unpackerr (read-only)
# Unpackerr's web server, when its metrics are on (webserver.metrics = true, default port 5656), serves Prometheus
# text on /metrics: unpackerr_gauges{name="waiting|queued|extracting|..."}. Without it, its log's queue line, written
# every minute: "[Unpackerr] Queue: N waiting, N queued, N extracting, N extracted, N imported, N failed, N deleted".
# queue-clean then holds a download that waits to be unpacked past unpack_wait_hours while Unpackerr still has work,
# up to unpackerr.max_wait_hours. Nothing is ever sent to Unpackerr apart from that GET.
UNPACKERR_KEYS = {"url", "api_key_env", "log_path", "timeout", "max_wait_hours"}
UNPACKERR_BUSY = ("waiting", "queued", "extracting")
UNPACKERR_MAX_WAIT_HOURS = 72
UNPACKERR_LOG_STALE = 15 * 60          # the queue line comes every minute: a log quiet this long says nothing
UNPACKERR_READ_MAX = 4 * 2 ** 20
UNPACKERR_GAUGE_RX = re.compile(r'^unpackerr_gauges\{[^}]*\bname="([a-z_]{1,30})"[^}]*\}\s+([0-9.eE+-]{1,30})\s*$', re.M)
UNPACKERR_LOG_RX = re.compile(r"Queue: (\d+) waiting, (\d+) queued, (\d+) extracting, (\d+) extracted, (\d+) imported, "
                              r"(\d+) failed, (\d+) deleted")


def unpackerr_conf(model):
    uc = model.c.get("unpackerr")
    if not isinstance(uc, dict) or not (uc.get("url") or uc.get("log_path")):
        return None
    return dict(uc, max_wait_hours=uc.get("max_wait_hours") or UNPACKERR_MAX_WAIT_HOURS, timeout=uc.get("timeout") or 15)


def parse_unpackerr_metrics(text):
    """Prometheus text -> {gauge name: int}; {} when there are none"""
    out = {}
    for name, v in UNPACKERR_GAUGE_RX.findall(text or ""):
        try:
            out[name] = int(float(v))
        except ValueError:
            continue
    return out


def parse_unpackerr_log(text):
    """the last queue line of Unpackerr's log -> {waiting, queued, ...}, or {}"""
    m = None
    for m in UNPACKERR_LOG_RX.finditer(text or ""):
        pass
    if not m:
        return {}
    return dict(zip(("waiting", "queued", "extracting", "extracted", "imported", "failed", "deleted"),
                    (int(x) for x in m.groups())))


def unpackerr_state(model, now_ts=None):
    """-> {"configured", "ok", "busy", "counts", "source", "why", "max_wait_hours"}. Never raises."""
    conf = unpackerr_conf(model)
    if not conf:
        return {"configured": False, "ok": False, "busy": 0, "counts": {}, "why": "not configured"}
    out = {"configured": True, "ok": False, "busy": 0, "counts": {}, "source": None, "why": "",
           "max_wait_hours": conf["max_wait_hours"]}
    counts, why = {}, []
    if conf.get("url"):
        hdr = {"Accept": "text/plain"}
        env = conf.get("api_key_env")
        key = os.environ.get(env) if env else None
        if key:
            add_secret(key)
            hdr["X-Api-Key"] = key
        try:
            req = urllib.request.Request(str(conf["url"]).rstrip("/") + "/metrics", method="GET", headers=hdr)
            with _SIDE_OPENER.open(req, timeout=conf["timeout"]) as r:
                raw = r.read(UNPACKERR_READ_MAX + 1)
            if len(raw) > UNPACKERR_READ_MAX:
                raise RuntimeError("its /metrics answer is too big")
            counts = parse_unpackerr_metrics(raw.decode("utf-8", "replace"))
            if counts:
                out["source"] = "metrics"
            else:
                why.append("its /metrics has no unpackerr_gauges (webserver.metrics on?)")
        except urllib.error.HTTPError as e:
            why.append(f"/metrics answered HTTP {e.code}")
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, RuntimeError) as e:
            why.append(f"/metrics not read ({redact(str(e))[:100]})")
    if not counts and conf.get("log_path"):
        p = str(conf["log_path"])
        try:
            age = (now_ts or time.time()) - os.path.getmtime(p)
            if age > UNPACKERR_LOG_STALE:
                why.append(f"its log has not changed for {int(age // 60)} min")
            else:
                with open(p, "rb") as fh:
                    fh.seek(max(0, os.path.getsize(p) - 256 * 1024))
                    counts = parse_unpackerr_log(fh.read().decode("utf-8", "replace"))
                if counts:
                    out["source"] = "log"
                else:
                    why.append("no queue line in the end of its log")
        except OSError as e:
            why.append(f"its log not read ({type(e).__name__})")
    if counts:
        out.update(ok=True, counts=counts, busy=sum(counts.get(k, 0) for k in UNPACKERR_BUSY))
    out["why"] = "; ".join(why)
    return out


def unpackerr_hold(ux, waited_h):
    """the words for a download queue-clean keeps waiting on because Unpackerr is still busy, or "" """
    if not (ux and ux.get("ok") and ux.get("busy")) or waited_h >= (ux.get("max_wait_hours") or 0):
        return ""
    c = ux.get("counts") or {}
    return (f"Unpackerr is still working ({', '.join(f'{c.get(k, 0)} {k}' for k in UNPACKERR_BUSY)}): waiting up to "
            f"{ux['max_wait_hours']} h")


# ---------------------------------------------------------------- cross-seed: doctor check and the trigger
# cross-seed (https://www.cross-seed.org) has no read API apart from /api/ping. doctor reads its config.js only when
# the owner names it (cross_seed.config_path) and takes only linkType and linkDirs out of it (never apiKey or a
# tracker URL). The one write: after an import the upgrade search caused, POST /api/webhook {"infoHash": <hash>} so
# cross-seed looks for that torrent elsewhere. Off by default (cross_seed.trigger_after_upgrade), capped per hour,
# journaled, its key from cross_seed.api_key_env in the X-Api-Key header. Torrents only: a Usenet download's id is
# never an info hash, so it never matches.
CROSS_SEED_KEYS = {"url", "api_key_env", "config_path", "trigger_after_upgrade", "max_per_hour", "timeout"}
CROSS_SEED_MAX_PER_HOUR = 10
CROSS_SEED_MAX_PER_HOUR_CAP = 60
CROSS_SEED_HASH_RX = re.compile(r"[0-9A-Fa-f]{40}\Z")
CROSS_SEED_STATE = "cross-seed-triggers.json"
CROSS_SEED_CAUSE_DAYS = 7          # an import counts as the sweep's when it searched the title this recently before
CROSS_SEED_KEEP_DAYS = 30
CROSS_SEED_CONFIG_MAX = 2 ** 20


def cross_seed_conf(model):
    xc = model.c.get("cross_seed")
    if not isinstance(xc, dict):
        return None
    return dict(xc, max_per_hour=xc.get("max_per_hour") or CROSS_SEED_MAX_PER_HOUR, timeout=xc.get("timeout") or 15)


def cross_seed_on(model):
    xc = cross_seed_conf(model)
    return bool(xc and xc.get("trigger_after_upgrade") is True and xc.get("url") and xc.get("api_key_env"))


def cross_seed_write_ok(method, path, body):
    """the cross-seed gate: exactly POST /api/webhook with {"infoHash": 40 hex digits}, nothing else"""
    return (method == "POST" and path == "/api/webhook" and isinstance(body, dict) and set(body) == {"infoHash"}
            and isinstance(body["infoHash"], str) and CROSS_SEED_HASH_RX.match(body["infoHash"]) is not None)


class CrossSeedUnsure(RuntimeError):
    pass


class CrossSeedClient:
    """cross-seed's API with one write, trigger(); the key from api_key_env, sent as X-Api-Key, kept out of every
    output (add_secret). Any other method or body is refused before anything is sent."""

    def __init__(self, conf):
        env = conf.get("api_key_env") or ""
        key = os.environ.get(env) or ""
        if not key:
            raise RuntimeError(f"environment variable {env or '(cross_seed.api_key_env not set)'} (the cross-seed API "
                               "key) is not set")
        add_secret(key)
        self.base, self.key, self.timeout = str(conf["url"]).rstrip("/"), key, conf.get("timeout") or 15

    def _send(self, method, path, body):
        report_only_gate(f"cross-seed {method} {path}")
        if not cross_seed_write_ok(method, path, body):
            raise Abort(f"cross-seed: refused {method} {path} (only POST /api/webhook with one infoHash)")
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method=method,
                                     headers={"Content-Type": "application/json", "X-Api-Key": self.key})
        try:
            with _SIDE_OPENER.open(req, timeout=self.timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"cross-seed: HTTP {e.code} on {path}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise CrossSeedUnsure("cross-seed: " + redact(str(e)).replace(self.key, "[redacted]")[:200]) from None

    def trigger(self, infohash):
        return self._send("POST", "/api/webhook", {"infoHash": str(infohash).lower()})


def cross_seed_candidates(model, clients, state, since_ts, now_ts=None):
    """torrent imports since since_ts that the upgrade search caused: the title (its season) was searched by the
    sweep, and grabbed after that search within CROSS_SEED_CAUSE_DAYS. -> [{hash, instance, key, title, at}],
    oldest first, one per info hash"""
    now_ts = now_ts or time.time()
    since = utc_from_ts(since_ts - 3600).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, seen = [], set()
    for n, (cli, app, ver) in sorted(clients.items()):
        if app not in ("radarr", "sonarr"):
            continue
        recs = history_since(cli, since, ["grabbed", "downloadFolderImported"],
                             "&includeEpisode=true" if app == "sonarr" else "")
        grabbed = {}
        for r in recs:
            if str(r.get("eventType") or "").lower() == "grabbed" and r.get("downloadId"):
                t = parse_utc(r.get("date"))
                if t:
                    grabbed[str(r["downloadId"]).upper()] = max(t, grabbed.get(str(r["downloadId"]).upper(), 0))
        for r in recs:
            if str(r.get("eventType") or "").lower() != "downloadfolderimported":
                continue
            h = str(r.get("downloadId") or "")
            at = parse_utc(r.get("date"))
            if not CROSS_SEED_HASH_RX.match(h) or not at or at < since_ts or h.upper() in seen:
                continue
            if app == "radarr":
                key = f"{n}:{r.get('movieId')}:"
            else:
                key = f"{n}:{r.get('seriesId')}:{(r.get('episode') or {}).get('seasonNumber')}"
            searched = state.get(key) if isinstance(state.get(key), (int, float)) else None
            g = grabbed.get(h.upper())
            if not searched or g is None or not (searched <= g <= searched + CROSS_SEED_CAUSE_DAYS * 86400):
                continue
            seen.add(h.upper())
            out.append({"hash": h.lower(), "instance": n, "key": key, "at": at,
                        "title": str(r.get("sourceTitle") or "")[:200]})
    return sorted(out, key=lambda x: x["at"])


def _xseed_trigger_state(model):
    d = read_json_quiet(state_path(model, CROSS_SEED_STATE))
    d = d if isinstance(d, dict) else {}
    sent = {k: v for k, v in (d.get("sent") or {}).items() if isinstance(v, (int, float)) and CROSS_SEED_HASH_RX.match(k)}
    return {"sent": sent, "since": d.get("since") if isinstance(d.get("since"), (int, float)) else None}


def cross_seed_still_on(model):
    """the switch as the config file on disk has it now (the owner may have turned it off mid-sweep)"""
    try:
        with open(model.config_path) as fh:
            c = json.load(fh)
    except (OSError, ValueError):
        return False
    xc = c.get("cross_seed") if isinstance(c, dict) else None
    return isinstance(xc, dict) and xc.get("trigger_after_upgrade") is True


def cross_seed_after_upgrade(model, clients, state, apply, now_ts=None, log=print, client=None):
    """send cross-seed one webhook per torrent import the sweep caused (apply and the switch on), or list them (dry
    run). Capped at cross_seed.max_per_hour, one send per info hash ever (kept 30 days), journaled attempt → ok /
    error / unknown before and after each send. -> number sent (or that would be sent)"""
    conf = cross_seed_conf(model)
    if not conf or not conf.get("url"):
        log("  cross-seed: no cross_seed.url in the config")
        return 0
    now_ts = now_ts or time.time()
    xs = _xseed_trigger_state(model)
    since = xs["since"] or now_ts - 86400
    cands = [c for c in cross_seed_candidates(model, clients, state, since, now_ts) if c["hash"] not in xs["sent"]]
    if not apply or not cross_seed_on(model):
        for c in cands[:50]:
            log(f"  cross-seed: would ask it to search {c['hash'][:12]}… ({c['instance']} {c['title'][:80]})")
        if cands and not cross_seed_on(model):
            log("  cross-seed: cross_seed.trigger_after_upgrade is off: nothing was sent")
        return len(cands)
    cli = client or CrossSeedClient(conf)
    j = Journal(state_path(model, "journals", f"cross-seed-{now():%Y%m%d}.jsonl"))
    sent_n, held = 0, None
    for c in cands:
        recent = sum(1 for t in xs["sent"].values() if t >= time.time() - 3600)
        if recent >= conf["max_per_hour"]:
            held = c["at"]
            log(f"  cross-seed: {recent} sent in the last hour (cross_seed.max_per_hour {conf['max_per_hour']}); the "
                "rest go next time")
            break
        # re-checked right before the send: the switch is still on in the file, and this hash wasn't sent meanwhile
        if not cross_seed_still_on(model):
            held = c["at"]
            log("  cross-seed: cross_seed.trigger_after_upgrade was turned off; stopping")
            break
        if c["hash"] in _xseed_trigger_state(model)["sent"]:
            continue
        what = f"cross-seed search after an upgrade: {c['instance']} {c['title'][:120]}"
        body = {"infoHash": c["hash"]}
        j.write("cross-seed", "POST", "/api/webhook", body, phase="attempt", what=what)
        try:
            cli.trigger(c["hash"])
        except Abort:
            j.write("cross-seed", "POST", "/api/webhook", body, phase="error", what=what, error="refused by the gate")
            raise
        except CrossSeedUnsure as e:
            j.write("cross-seed", "POST", "/api/webhook", body, phase="unknown", what=what, error=str(e)[:200])
            log(f"  cross-seed: no answer ({str(e)[:100]}); it may have searched")
        except RuntimeError as e:
            j.write("cross-seed", "POST", "/api/webhook", body, phase="error", what=what, error=str(e)[:200])
            log(f"  cross-seed: {str(e)[:120]}")
            held = c["at"]
            break
        else:
            j.write("cross-seed", "POST", "/api/webhook", body, phase="ok", what=what)
            log(f"  cross-seed: asked it to search {c['hash'][:12]}… ({c['instance']} {c['title'][:80]})")
            sent_n += 1
        xs["sent"][c["hash"]] = time.time()
        write_json_atomic(state_path(model, CROSS_SEED_STATE), {
            "sent": {k: v for k, v in xs["sent"].items() if v >= now_ts - CROSS_SEED_KEEP_DAYS * 86400},
            "since": since})
    xs["since"] = held if held is not None else now_ts
    write_json_atomic(state_path(model, CROSS_SEED_STATE), {
        "sent": {k: v for k, v in xs["sent"].items() if v >= now_ts - CROSS_SEED_KEEP_DAYS * 86400},
        "since": xs["since"]})
    return sent_n


def cmd_cross_seed_trigger(model, args):
    """read-only: the torrent imports the upgrade search caused that cross-seed would be asked to search (the sweep
    sends them itself when cross_seed.trigger_after_upgrade is on). Nothing is sent from here."""
    banner(model, "cross-seed-trigger")
    clients = connect(model, args.only)
    state = _read_sweep_state(model)
    n = cross_seed_after_upgrade(model, clients, state if isinstance(state, dict) else {}, False)
    print(f"\nCROSS-SEED TRIGGER (dry run): {n} import(s) the upgrade search caused"
          + ("" if cross_seed_on(model) else "; the trigger is off (cross_seed.trigger_after_upgrade)"))
    return 0


def _cross_seed_config_bits(text):
    """linkType and linkDirs from cross-seed's config.js, nothing else (the file holds its apiKey and tracker URLs:
    those are never taken). -> {"linkType": str or None, "linkDirs": [str]}"""
    lt = re.search(r"\blinkType\s*:\s*[\"'`]([a-z]{1,20})[\"'`]", text or "")
    dirs = []
    m = re.search(r"\blinkDirs\s*:\s*\[([^\]]{0,4000})\]", text or "")
    if m:
        dirs = re.findall(r"[\"'`]([^\"'`\n]{1,500})[\"'`]", m.group(1))
    m1 = re.search(r"\blinkDir\s*:\s*[\"'`]([^\"'`\n]{1,500})[\"'`]", text or "")
    if m1 and m1.group(1) not in dirs:
        dirs.append(m1.group(1))
    return {"linkType": lt.group(1) if lt else None, "linkDirs": dirs[:20]}


def _top_folder(p):
    parts = [x for x in str(p or "").replace("\\", "/").split("/") if x]
    return "/" + parts[0] if parts else "/"


def cross_seed_checks(bits, roots):
    """-> [(level, text)] for cross-seed's linkType and linkDirs against the arrs' root folders (paths as each app
    sees them: a different top folder is a hint to check, not proof of a second filesystem)"""
    out = []
    lt, dirs = bits.get("linkType"), bits.get("linkDirs") or []
    if lt is None:
        out.append(("note", "linkType not set in config.js: cross-seed's default is hardlink"))
        lt = "hardlink"
    if lt == "reflink":
        out.append(("note", "linkType reflink: each cross-seed is its own copy on disk, so this tool's cross-seed guard "
                            "(same path or hardlinked) doesn't tie it to the original; removing one leaves the other"))
    elif lt == "symlink":
        out.append(("ok", "linkType symlink: the cross-seed guard follows the links"))
    elif lt == "hardlink":
        out.append(("ok", "linkType hardlink: the cross-seed guard sees the shared files"))
    else:
        out.append(("warn", f"linkType {lt!r} is not one cross-seed documents (symlink, hardlink, reflink)"))
    if not dirs:
        out.append(("note", "no linkDirs: cross-seed injects matches where the original's data is (fine for the "
                            "guard, nothing to compare)"))
    for d in dirs:
        inside = [r for r in roots if str(d).rstrip("/").startswith(str(r).rstrip("/") + "/") or
                  str(d).rstrip("/") == str(r).rstrip("/")]
        if inside:
            out.append(("warn", f"linkDir {d} is inside the arr root folder {inside[0]}: the arr would see cross-seed's "
                                "linked files as library files. Move it next to the downloads instead"))
        elif lt == "hardlink" and roots and _top_folder(d) not in {_top_folder(r) for r in roots}:
            out.append(("note", f"linkDir {d} shares no top folder with the root folders ({', '.join(sorted({_top_folder(r) for r in roots}))}): "
                                "hardlinks need it on the same filesystem as the downloads; check the mounts"))
        else:
            out.append(("ok", f"linkDir {d}"))
    return out


def doctor_cross_seed(model, clients):
    """doctor's cross-seed lines (never a reason for doctor to fail): /api/ping, and with cross_seed.config_path its
    link type and link folders against the root folders"""
    conf = cross_seed_conf(model)
    if not conf:
        return
    if conf.get("url"):
        try:
            with _SIDE_OPENER.open(urllib.request.Request(str(conf["url"]).rstrip("/") + "/api/ping", method="GET"),
                                   timeout=conf["timeout"]) as r:
                print(f"  cross-seed {'answers' if 200 <= r.status < 300 else f'HTTP {r.status}'} at /api/ping")
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            print(f"  cross-seed not reached ({redact(str(e))[:100]})")
    print("  cross-seed trigger after upgrades: " + ("ON (cross_seed.trigger_after_upgrade), at most "
                                                    f"{conf['max_per_hour']} an hour" if cross_seed_on(model) else "off"))
    p = conf.get("config_path")
    if not p:
        print("  cross-seed link check skipped: set cross_seed.config_path to its config.js to compare its link folders")
        return
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            bits = _cross_seed_config_bits(fh.read(CROSS_SEED_CONFIG_MAX))
    except OSError as e:
        print(f"  cross-seed config.js not read ({type(e).__name__}); only linkType and linkDirs would be taken from it")
        return
    roots = []
    for n, (cli, app, ver) in clients.items():
        try:
            roots += [str(r.get("path")) for r in cli.get("/rootfolder") or [] if isinstance(r, dict) and r.get("path")]
        except Exception:
            continue
    for lvl, text in cross_seed_checks(bits, sorted(set(roots))):
        print(f"  cross-seed {lvl.upper() if lvl == 'warn' else lvl:5} {text}")


def doctor_unpackerr(model):
    ux = unpackerr_state(model)
    if not ux["configured"]:
        return
    if ux["ok"]:
        c = ux["counts"]
        print(f"  unpackerr read from its {ux['source']}: " + ", ".join(f"{c.get(k, 0)} {k}" for k in UNPACKERR_BUSY)
              + f"; queue-clean waits for it up to {ux['max_wait_hours']} h")
    else:
        print(f"  unpackerr not read ({ux['why'] or 'unknown'}): queue-clean uses queue_clean.unpack_wait_hours alone")

KNOWN_CONFIG_KEYS.update({"unpackerr", "cross_seed"})



def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--data")
    ap.add_argument("--overlay")
    ap.add_argument("--rank-moves", dest="rank_moves",
                    help="the owner's rank moves (default: rank-moves.json beside the config)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def p(name, **kw):
        sp = sub.add_parser(name, **kw)
        sp.add_argument("--only", nargs="+", metavar="NAME", help="work on just these libraries")
        sp.add_argument("--exclude", nargs="+", metavar="NAME",
                        help="leave these libraries out (the opposite of --only)")
        sp.add_argument("--app", choices=("radarr", "sonarr"), help="only the Radarr or only the Sonarr libraries")
        return sp
    sp = p("doctor"); sp.add_argument("--fleet", action="store_true",
                                     help="read every arr, Lidarr and Prowlarr: health, settings, sync, file loss")
    p("fleet")
    p("plan")
    sp = p("apply", description="Write a plan file (made by plan) to Radarr and Sonarr, then read it back. Read the plan first.")
    sp.add_argument("planfile", help="the plan file that plan printed")
    sp.add_argument("--confirm-deletes", action="store_true",
                    help="needed when the plan deletes a format that still has a non-zero score somewhere")
    p("verify", description="Check that test releases score as the config expects. Read only; the upgrade search runs only after it passes.")
    p("drift")
    p("audit")
    sp = p("groups-report"); sp.add_argument("--days", type=float, default=30)
    sp = p("scorecard", help="indexer and release-group scorecard from the arrs' history (read-only)")
    sp.add_argument("--days", type=float, default=30); sp.add_argument("--no-prowlarr", action="store_true")
    sp = p("explain"); sp.add_argument("--title", action="append"); sp.add_argument("--json", action="store_true")
    sp.add_argument("--titles-file"); sp.add_argument("--offline", action="store_true",
                                                      help="this tool's formats only; no Radarr/Sonarr call")
    sp.add_argument("--fixtures", action="store_true", help="print tests/fixtures.json entries for the titles")
    sp = p("queue-clean"); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--preview", action="store_true",
                    help="the run without --apply, read-only and saving nothing (strikes, report): one JSON line of "
                         "the downloads a run would remove now (the page's bulk confirm)")
    sp.add_argument("--only-ids", metavar="IDS", default=None,
                    help="with --apply, --understood and --max: remove only these downloads (library|download id|"
                         "category, comma separated, at most 25), each only if a fresh run still flags it for that "
                         "reason (the page's Remove the N flagged downloads…)")
    sp.add_argument("--max", type=int, default=None, help="with --only-ids: the number of ids the confirm listed")
    sp.add_argument("--understood", action="store_true", help="with --only-ids: the confirm page's tick box")
    sp.add_argument("--hold-not-upgrade", metavar="REASON", default="",
                    help="report 'not an upgrade' downloads but remove none of them (the service passes this while "
                         "the last drift found differences)")
    sp = p("qbit-tag", help="tag each torrent with its tracker's host in qBittorrent, at most "
                            "qbit_writes.max_per_confirm a run (prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("mover-pause", help="stop seeding torrents on the cache before the Unraid mover and start them again after "
                               "(qbit_writes.mover_pause; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("qbit-signals", help="tag dead, not-hardlinked and tracker-error torrents in qBittorrent (tags only; "
                                "qbit_writes.signals; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("space-pause", help="stop downloading torrents while free space is below a floor and start them again "
                               "above it (qbit_writes.space_pause; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("qbit-category", help="move finished torrents to the category an owner's rule names "
                                 "(qbit_writes.category_moves; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("upgrade-report"); sp.add_argument("--days", type=float, default=30)
    sp.add_argument("--loop-min", type=int, default=3)
    sp = p("import-check"); sp.add_argument("--days", type=float, default=0)
    p("group-audit")
    p("hdr-audit")
    p("dict-watch")
    p("trash-watch")
    sp = p("import", help="read-only: another tool's settings file -> the matching Optimizearr settings")
    sp.add_argument("--from", dest="source", required=True, choices=IMPORT_SOURCES)
    sp.add_argument("file", help="the file, or - for stdin"); sp.add_argument("--json", action="store_true")
    for k in ("--radarr-library", "--sonarr-library", "--movies-section", "--tv-section"):
        sp.add_argument(k)
    p("profile-templates", help="read-only: fetch TRaSH's and Dictionarry's quality-profile templates for the "
                                "Templates page")
    p("blocklist-report")
    p("removal-regret")
    p("torrent-audit")
    p("storage-audit", help="read-only: duplicates across libraries, space by codec and variant; with a storage "
                            "block, untracked and not-hardlinked files and the recycle bins")
    p("search-report")
    p("cross-seed-trigger", help="read-only: the torrent imports the upgrade search caused that cross-seed would be "
                                 "asked to search (the sweep sends them when cross_seed.trigger_after_upgrade is on)")
    p("integrity-scan", help="read-only: ffprobe each library file once (integrity_scan.files_per_run a run) and list "
                             "the ones that fail to decode")
    sp = p("sub-audit", help="read-only: files in a language you don't speak with no subtitle you do; Bazarr health")
    sp.add_argument("--show", type=int, default=40)
    sp = p("requests-audit", help="read-only: why each open Seerr (Overseerr/Jellyseerr) request isn't in Plex yet")
    sp.add_argument("--days", type=float, default=0)
    sp = p("usenet-audit", help="read-only: SABnzbd paused, failing, stuck in post-processing or not imported")
    sp.add_argument("--days", type=float, default=0)
    sp = p("act", help="one of the page's safe commands (SAFE_ACTIONS): search, refresh, releases, grab, subs, "
                       "sab-resume, episode-search, queue-grab, unblock, rename, plex-refresh, nzbget-resume, snooze, ...")
    sp.add_argument("--do", required=True, choices=SAFE_ACTIONS); sp.add_argument("--instance")
    sp.add_argument("--item", type=int); sp.add_argument("--season", type=int); sp.add_argument("--title")
    sp.add_argument("--guid"); sp.add_argument("--indexer", type=int); sp.add_argument("--release")
    sp.add_argument("--guid-stdin", action="store_true", help="read --guid from stdin (the page: out of the argv)")
    sp.add_argument("--queue", type=int); sp.add_argument("--blocklist", action="store_true")
    sp.add_argument("--file", type=int); sp.add_argument("--after", choices=("search", "unmonitor"))
    sp.add_argument("--episode", type=int); sp.add_argument("--blk", type=int); sp.add_argument("--files")
    sp.add_argument("--rk"); sp.add_argument("--section"); sp.add_argument("--days", choices=SNOOZE_DAYS)
    sp.add_argument("--key"); sp.add_argument("--preview", action="store_true",
                                              help="read-only: what unblock, rename, plex-fix-date or ms-fix-date "
                                                   "would do")
    sp.add_argument("--server", choices=MS_KINDS, help="ms-fix-date, ms-refresh: jellyfin or emby")
    sp.add_argument("--client", help="sab-resume, nzbget-resume, and the torrent buttons with several qBittorrents: "
                                     "which server, by its name in the config (sab/nzbget: needed "
                                     "when there are several)")
    sp.add_argument("--profile", type=int, help="add-title: the quality profile's id")
    sp.add_argument("--bulk", type=int, help="the page's bulk form: how many commands this press sends (refused past "
                                             "BULK_ACT_MAX for the command)")
    sp.add_argument("--monitored", choices=("yes", "no"), help="add-title: monitor the title or not")
    sp.add_argument("--target", help="an Apps fix button: the record's id (indexer, delay profile; all for a retest)")
    sp.add_argument("--value", help="an Apps fix button's value (an Undo sends the old one back)")
    sp.add_argument("--understood", action="store_true", help="indexer-delete, qbit-remove-*-files, quarantine, quarantine-expire, "
                                                              "replace-corrupt: you "
                                                              "ticked the danger confirm's box; with --bulk: "
                                                              "you ticked the bulk confirm's I checked the list")
    sp = p("watch-audit", help="read-only: Keep/Efficient and 4K suggestions from Tautulli watch history")
    sp.add_argument("--show", type=int, default=25)
    p("arr-settings", help="read-only: snapshot each arr's settings (download clients, indexers, lists, "
      "connections, root folders, path mappings, host; no secret kept) and list what changed since the last run")
    p("hygiene-audit", help="read-only: tags nothing uses, and per import list what it added and how much of it was "
                            "watched, went to Leaving Soon or is gone")
    p("lidarr-report", help="read-only: each Lidarr's quality profiles, size limits, Wanted totals and artists per "
                            "profile (Lidarr is never written)")
    sp = p("why-not", help="read-only: why the sweep hasn't upgraded or fetched one movie or series")
    sp.add_argument("--title", required=True, help="the movie or series name, optionally 'Title (2011)'")
    sp.add_argument("--season", type=int); sp.add_argument("--json", action="store_true")
    sp = p("title-info", help="read-only: one movie or series (profile, files, MediaInfo, history) for the page's "
                              "/title, as one JSON line")
    sp.add_argument("--instance", required=True); sp.add_argument("--item", type=int, required=True)
    sp.add_argument("--why-not", action="store_true", help="also why-not for exactly this title")
    sp = p("wanted", help="read-only: one library's missing and cutoff-unmet lists (one page), 14-day calendar and "
                          "Radarr collection gaps, as one JSON line")
    sp.add_argument("--instance", required=True); sp.add_argument("--page", type=int, default=1)
    sp.add_argument("--no-collections", action="store_true")
    sp.add_argument("--sort", choices=WANTED_SORTS, default="newest",
                    help="missing and cutoff-unmet order: newest first (default), oldest first, or title A-Z")
    sp = p("discover", help="read-only: every arr the local or SSH discovery finds (app, version, address, "
                            "answering), one JSON line; never a key")
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    sp = p("detect-apps", help="read-only: download clients, media servers and helpers on the connection's host "
                               "(folder names, an unauthenticated GET on their usual ports), one JSON line; never a key")
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    sp = p("profile-usage", help="read-only: the named libraries' quality profiles and how many titles use each, one "
                                 "JSON line (the setup wizard); never a key")
    sp.add_argument("--names", required=True, help="library names, comma separated (configured or discovered)")
    sp.add_argument("--url", action="append", metavar="NAME=URL", help=WIZARD_URL_HELP)
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    p("now-playing", help="read-only: what Plex, Jellyfin and Emby play now (titles and a count of people), one JSON line")
    sp = p("posters", help="read-only: cache the arr posters of the titles the page lists (Leaving Soon first, then "
                           "the audit's titles) in state/posters")
    sp.add_argument("--max", type=int, default=POSTER_RUN_MAX,
                    help=f"fetch at most this many missing posters a run (at most {POSTER_RUN_CAP}); then at most "
                         f"{POSTER_REFRESH_MAX} older than {POSTER_MAX_AGE // 86400} days, within the same total")
    p("backup-check", help="read-only: open each arr's newest backup zip and integrity-check its database copy")
    p("load-report")
    p("plex-check", help="read-only: arr files vs Plex (missing, stale paths, duplicates, unmatched, watched state)")
    p("plex-snapshot", help="read-only: record every Plex movie's and episode's date added (plex.sections)")
    sp = p("plex-addedat", help="give upgraded titles their original Plex date added back (dry run without --apply)")
    sp.add_argument("--days", type=float, default=2); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--show", type=int, default=0, help="list at most N items (default: all)")
    sp.add_argument("--undo", metavar="JOURNAL", help="restore what a plex-addedat journal changed (with --apply)")
    undo_page_args(sp)
    sp.add_argument("--include-renames", action="store_true",
                    help="also give back the date of titles the arr renamed (movieFileRenamed/episodeFileRenamed)")
    sp = p("leaving-soon", help="Leaving Soon: titles the leaving_soon rules pick, with reason and grace deadline "
                                "(read-only without --apply; --apply syncs the Plex collection)")
    sp.add_argument("--apply", action="store_true"); sp.add_argument("--show", type=int, default=0)
    sp.add_argument("--undo", metavar="JOURNAL", help="reverse what a leaving-soon journal did to the collection")
    undo_page_args(sp)
    sp.add_argument("--title", metavar="NAME", help="read-only: why a title is or isn't picked, rule by rule (an "
                                                     "exact title, else every title containing NAME)")
    sp = p("ls-delete", help="Leaving Soon: delete titles past the grace period that still match (the page's danger "
                             "confirm). --preview reads only")
    sp.add_argument("--sel", action="append", metavar="LIBRARY:KEY", help="a ticked title, e.g. radarr:tmdb:603")
    sp.add_argument("--preview", action="store_true"); sp.add_argument("--understood", action="store_true")
    sp.add_argument("--no-recycle-understood", action="store_true", help="an arr has no recycle bin: you ticked "
                                                                          "that it can't be undone")
    sp.add_argument("--seerr-clear", action="store_true", help="also clear each deleted title's request in Seerr")
    sp.add_argument("--seerr-only", action="store_true", help="only clear one title's Seerr request (no arr write)")
    sp = p("detect-deletions", help="titles that lost files since the last run: refresh them in the arr (--refresh) "
                                    "so it notices (never deletes)")
    sp.add_argument("--refresh", action="store_true")
    sp = p("media-check", help="read-only: arr files vs Jellyfin/Emby (missing, stale paths, duplicates, unmatched, "
                               "watched state)")
    sp.add_argument("--server", choices=MS_KINDS)
    sp = p("media-snapshot", help="read-only: record every Jellyfin/Emby movie's and episode's DateCreated "
                                  "(<server>.sections)")
    sp.add_argument("--server", choices=MS_KINDS)
    sp = p("media-addedat", help="give upgraded titles their original Jellyfin/Emby date added back (dry run without "
                                 "--apply)")
    sp.add_argument("--server", choices=MS_KINDS)
    sp.add_argument("--days", type=float, default=2); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--show", type=int, default=0, help="list at most N items (default: all)")
    sp.add_argument("--undo", metavar="JOURNAL", help="restore what a media-addedat journal changed (with --apply)")
    undo_page_args(sp)
    sp = p("test-key", help="one read with a saved or set key, to check it works (the page's Settings uses this)")
    sp.add_argument("env", metavar="VARIABLE")
    sp.add_argument("--url", action="append", metavar="NAME=URL", help=WIZARD_URL_HELP)
    sp.add_argument("--draft-lib", metavar="NAME=APP=VARIABLE=URL", help=WIZARD_LIB_HELP)
    sp = p("test-client", help="one read-only call to a Transmission, Deluge, rTorrent or NZBGet block (the page's "
                               "Test on its card)")
    sp.add_argument("kind", choices=sorted(set(DL_CLASSES) | {"qbit"}))
    sp.add_argument("--client", help="NZBGet, qBittorrent: which server, by its name in the config (needed when there "
                                     "are several)")
    sp = p("what-if"); sp.add_argument("--move", action="append", metavar="GROUP=TIER")
    sp.add_argument("--show", type=int, default=25)
    sp.add_argument("--library", metavar="NAME", help="the move for this Managed library only (scores only it)")
    sp = p("simulate", help="estimate, before apply: tier mix, upgrade candidates and GB saved (offline, read-only)")
    sp.add_argument("--plan", metavar="PLAN"); sp.add_argument("--json", action="store_true")
    p("backup")
    sp = p("queue-review"); sp.add_argument("--apply", action="store_true")
    sp = p("import-as", help="import a stuck download as the title you name, when its only problem is the match")
    sp.add_argument("--instance", required=True); sp.add_argument("--download", required=True, metavar="DOWNLOAD_ID")
    sp.add_argument("--movie-id", type=int); sp.add_argument("--series-id", type=int)
    sp.add_argument("--apply", action="store_true")
    sp = p("rename-plan"); sp.add_argument("--all-instances", action="store_true")
    sp = p("rename-apply"); sp.add_argument("--set-format", action="store_true"); sp.add_argument("--pilot")
    sp.add_argument("--affected", action="store_true"); sp.add_argument("--limit", type=int, default=0)
    sp.add_argument("--every-title", action="store_true",
                    help="rename every title of the --only libraries (for rename-only libraries such as 4K)")
    sp.add_argument("--pause", type=int, default=60); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--all-instances", action="store_true",
                    help="--set-format on every library that may be renamed, not only the primary/rename ones")
    sp.add_argument("--understood", action="store_true",
                    help="with --affected --limit N --apply: the batch confirm's tick box (N is 10, 25 or 50)")
    sp = p("repair-names"); sp.add_argument("--apply", action="store_true"); sp.add_argument("--overwrite", action="store_true")
    for nm in ("relabel-lo", "relabel-hq", "relabel-groups", "label-imports", "label-fragments", "overlay-pin"):
        sp = p(nm); sp.add_argument("--apply", action="store_true")
    sp = p("undo-labels"); sp.add_argument("journal"); sp.add_argument("--apply", action="store_true")
    sp = p("relabel-files", help="the page's Relabel…: one library, one stored group -> the group its files are named")
    sp.add_argument("--library", required=True); sp.add_argument("--stored", required=True)
    sp.add_argument("--found", required=True); sp.add_argument("--max", type=int, default=RELABEL_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp = p("repair-imports"); sp.add_argument("--days", type=float, default=3); sp.add_argument("--apply", action="store_true")
    sp = p("repair-quality", help="files the arr holds as Remux that are encodes: set the quality, rename them")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back a run's qualities (dry run without --apply)")
    sp.add_argument("--file", action="append", metavar="LIB:FILE:QUALITY",
                    help="one file as the audit saw it (the page's Fix the label… passes these)")
    sp.add_argument("--max", type=int, default=REMUX_LABEL_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--understood", action="store_true", help="with --page --apply: the confirm page's tick box")
    sp = p("fix-resolution-label", help="files labeled 2160p whose video is smaller: set the label to the same "
                                         "source at the measured resolution (dry run unless --apply --understood)")
    sp.add_argument("--file", action="append", metavar="LIB:FILE:QUALITY:WxH",
                    help="one file as the 4K HDR check saw it (the page passes these); without it every such file")
    sp.add_argument("--max", type=int, default=RESLABEL_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back a run's labels (dry run without --apply)")
    sp = p("relabel-replace", help="legacy-labeled files a new copy would fix (first audio track not a wanted language, "
                                    "no wanted language, a starved LEGACY265 file): the LEGACYREPLACE label, so the "
                                    "upgrade search replaces them (dry run unless --apply --understood)")
    sp.add_argument("--file", action="append", metavar="LIB:FILE:LABEL:REASON",
                    help="one file as the check that listed it saw it (the page passes these); without it every such "
                         "file")
    sp.add_argument("--reason", action="append", choices=REPLABEL_REASONS,
                    help="without --file: which reasons to look for (all three by default)")
    sp.add_argument("--max", type=int, default=REPLABEL_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back a run's labels (dry run without --apply)")
    sp = p("relabel-real", help="files with a real release group that are dubbed, or in another language with no "
                                 "subtitle in yours: the LEGACYREPLACE label, so the upgrade search replaces them "
                                 "(dry run unless --apply --understood, with sub_audit.low_score_real_groups on)")
    sp.add_argument("--file", action="append", metavar="LIB:FILE:REASON:GROUP",
                    help="one file as the subtitle check saw it (the page passes these); required")
    sp.add_argument("--max", type=int, default=REALLOW_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back a run's release groups (dry run without --apply)")
    sp = p("keep-fixed", help="Keep it fixed: the switches the owner turned on (keep_fixed in the config) apply the "
                              "same fix as its single button to what is newly wrong, capped a run (dry run unless "
                              "--apply)")
    sp.add_argument("--apply", action="store_true", help="act for the switches that are on (the service adds it)")
    sp = p("restore", description="Put back the settings saved in a backup folder. A dry run (nothing written) unless --apply.")
    sp.add_argument("dir", help="the backup folder to restore from")
    sp.add_argument("--apply", action="store_true", help="write it (without this it is a dry run)")
    sp.add_argument("--understood", action="store_true", help="with --apply: you read the dry run")
    sp = p("sweep", description="The upgrade search: searches for better copies, a few at a time. A dry run unless --apply.")
    sp.add_argument("--apply", action="store_true", help="run the searches (without this it is a dry run)")
    sp.add_argument("--batch", type=int, help="searches per batch")
    sp.add_argument("--pause", type=int, help="seconds to wait between batches"); sp.add_argument("--max-batches", type=int, default=0)
    sp.add_argument("--preview", type=int, nargs="?", const=10, metavar="N",
                    help="list the next N targets per lane and what holds them; no indexer call, no write")
    sp.add_argument("--probe", type=int, metavar="N",
                    help="interactive-search the next N targets (indexer load, never grabs) and report the best")
    a = ap.parse_args(argv)
    if a.cmd == "explain" and not (a.title or a.titles_file):
        ap.error("explain needs --title (repeat it for several) or --titles-file")
    if a.cmd == "rename-apply" and not (a.set_format or a.pilot or a.affected or a.every_title):
        ap.error("rename-apply needs --set-format, --pilot TITLE, --affected or --every-title")
    try:
        model = Model(a.data, a.config, a.overlay, moves_path=a.rank_moves)
        lib_filter(model, a)
        if getattr(a, "url", None):
            draft_urls(model.c, a.url)
        if getattr(a, "draft_lib", None):
            draft_lib(model.c, a.draft_lib)
        if getattr(a, "host", None):
            draft_host(model.c, a.host)
        # keys saved on the page's Settings, into this run's environment only (the environment wins). Only here: a
        # Model the page builds in its own process must not take them, or its jobs would inherit stale keys.
        apply_saved_keys(model.c, model.config_path)
        if a.cmd == "doctor" and a.fleet:
            a.cmd = "fleet"
        fn = {"doctor": cmd_doctor, "fleet": cmd_fleet, "plan": cmd_plan, "apply": cmd_apply, "verify": cmd_verify, "drift": cmd_drift,
              "audit": cmd_audit, "backup": cmd_backup, "queue-review": cmd_queue_review, "import-as": cmd_import_as,
              "rename-plan": cmd_rename_plan, "rename-apply": cmd_rename_apply, "repair-names": cmd_repair_names,
              "relabel-lo": cmd_relabel_lo, "relabel-hq": cmd_relabel_hq, "repair-imports": cmd_repair_imports, "repair-quality": cmd_repair_quality, "fix-resolution-label": cmd_fix_resolution_label, "relabel-replace": cmd_relabel_replace, "relabel-real": cmd_relabel_real,"relabel-groups": cmd_relabel_groups, "relabel-files": cmd_relabel_files, "label-imports": cmd_label_imports, "label-fragments": cmd_label_fragments,
              "overlay-pin": cmd_overlay_pin, "undo-labels": cmd_undo_labels, "restore": cmd_restore,
              "sweep": cmd_sweep, "groups-report": cmd_groups_report, "scorecard": cmd_scorecard,
              "what-if": cmd_what_if, "simulate": cmd_simulate, "explain": cmd_explain, "queue-clean": cmd_queue_clean,
              "mover-pause": cmd_mover_pause, "qbit-tag": cmd_qbit_tag,
              "qbit-signals": cmd_qbit_signals, "space-pause": cmd_space_pause, "qbit-category": cmd_qbit_category,
              "upgrade-report": cmd_upgrade_report, "import-check": cmd_import_check,
              "group-audit": cmd_group_audit, "hdr-audit": cmd_hdr_audit, "dict-watch": cmd_dict_watch,
              "trash-watch": cmd_trash_watch, "blocklist-report": cmd_blocklist_report,
              "removal-regret": cmd_removal_regret, "torrent-audit": cmd_torrent_audit,
              "storage-audit": cmd_storage_audit, "integrity-scan": cmd_integrity_scan,
              "search-report": cmd_search_report, "why-not": cmd_why_not, "title-info": cmd_title_info, "sub-audit": cmd_sub_audit,
              "cross-seed-trigger": cmd_cross_seed_trigger,
              "requests-audit": cmd_requests_audit, "usenet-audit": cmd_usenet_audit, "act": cmd_act, "watch-audit": cmd_watch_audit, "load-report": cmd_load_report,
              "plex-check": cmd_plex_check, "plex-snapshot": cmd_plex_snapshot,
              "plex-addedat": cmd_plex_addedat, "leaving-soon": cmd_leaving_soon, "test-key": cmd_test_key,
              "test-client": cmd_test_client,
              "media-check": cmd_media_check, "media-snapshot": cmd_media_snapshot,
              "media-addedat": cmd_media_addedat, "ls-delete": cmd_ls_delete,
              "detect-deletions": cmd_detect_deletions, "profile-templates": cmd_profile_templates, "import": cmd_import,
              "hygiene-audit": cmd_hygiene_audit, "lidarr-report": cmd_lidarr_report, "arr-settings": cmd_arr_settings,
              "keep-fixed": cmd_keep_fixed, **UI_EXTRA_CMDS}[a.cmd]
        return fn(model, a) or 0
    except Abort as e:
        print(f"\nSTOP: {redact(e)}", file=sys.stderr)
        return 2
    except PermissionError as e:       # an unwritable state folder (a PUID change, a root docker exec): no traceback
        print(f"\nSTOP: permission denied: {redact(e.filename or str(e))}. {permission_hint()}", file=sys.stderr)
        return 2
    except Terminated:
        print("\nSTOP: ended by SIGTERM (what was done so far is saved)", file=sys.stderr)
        return 143


def run_script():
    """arrtool as a program: `python3 arrtool.py ...`, and arrtool_main.py (the service's launcher, which imports this
    module so its compiled .pyc is used instead of compiling all of it again on every start)"""
    signal.signal(signal.SIGTERM, _on_sigterm)      # the process only: a test calling main() keeps its own handler
    try:
        sys.exit(main())
    except Exception:              # rc 1 means "found something" for several commands; a crash must not look like that
        import traceback
        print(redact(traceback.format_exc()), file=sys.stderr)
        print("\nCRASHED: see the traceback above", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    run_script()
