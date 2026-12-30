# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= build 5: upgrade-search extras, Unpackerr, cross-seed
# sweep.max_searches_per_hour (sweep_guards and the batch loop), sweep.cutoff_season_search (wanted_targets marks the
# cutoff lane's seasons; search_target sends one SeasonSearch), sweep.recent_release_retry (plan_skip), and
# sweep.lane_exclude_tags (sweep_tag_sets / tag_skip). All off unless the config sets them.
RECENT_RETRY_DEFAULTS = {"hours": 24, "every_hours": 2, "max_per_day": 20}
RECENT_RETRY_LIMITS = {"hours": (1, 168), "every_hours": (1, 168), "max_per_day": (1, 200)}
SWEEP_HOURLY_MAX = 1000
SWEEP_LANE_MAX = 5000            # searches a day for one lane (sweep.lanes), as max_searches_per_day's field
# 1.1.2 (backlog 46): sweep.library_priority {"<library>": N}, N from 0 to 9: in each turn of the upgrade search a
# library with a higher N goes first (every other library is 0). Only the order changes: no cap, share or guard does
SWEEP_PRIORITY_MAX = 9


def sweep_priority(sw):
    """sweep.library_priority as {library: N > 0} ({} when not set or not that shape: every library takes turns)"""
    p = sw.get("library_priority") if isinstance(sw, dict) else None
    if not isinstance(p, dict):
        return {}
    return {k: v for k, v in p.items() if isinstance(k, str) and not k.startswith("_") and _plain_int(v)
            and 0 < v <= SWEEP_PRIORITY_MAX}


def sweep_extras_check(c):
    """the build-5 sweep keys and the unpackerr / cross_seed blocks: shapes only (die on a wrong one)"""
    sw = c.get("sweep") if isinstance(c.get("sweep"), dict) else {}
    v = sw.get("max_searches_per_hour")
    if v is not None and not (_plain_int(v) and v <= SWEEP_HOURLY_MAX):
        die(f"config: sweep.max_searches_per_hour is a whole number from 0 (no cap) to {SWEEP_HOURLY_MAX}")
    v = sw.get("extra_searches_per_day")
    if v is not None and not (_plain_int(v) and v <= EXTRA_SEARCHES):
        die(f"config: sweep.extra_searches_per_day is a whole number from 0 (none) to {EXTRA_SEARCHES}")
    v = sw.get("max_gb_per_week")
    if v is not None and not (_plain_int(v) and v <= WEEK_GB_MAX):
        die(f"config: sweep.max_gb_per_week is a whole number of GB from 0 (no limit) to {WEEK_GB_MAX}")
    if sw.get("wait_while_watching") not in (None, True, False) or isinstance(sw.get("wait_while_watching"), (int, float)) and \
            not isinstance(sw.get("wait_while_watching"), bool):
        die("config: sweep.wait_while_watching is true or false (off by default)")
    lp = sw.get("library_priority")
    if lp is not None and not (isinstance(lp, dict) and all(
            k.startswith("_") or (INSTANCE_NAME_RX.match(k) and _plain_int(v) and v <= SWEEP_PRIORITY_MAX)
            for k, v in lp.items())):
        die(f'config: sweep.library_priority maps a library to a whole number from 0 to {SWEEP_PRIORITY_MAX} '
            '(higher is searched first in each turn), e.g. {"sonarr-bravo": 1}')
    for k in SWEEP_HOLDS.values():
        v = sw.get(k)
        if v is not None and not (isinstance(v, dict) and all(
                n.startswith("_") or (INSTANCE_NAME_RX.match(n) and isinstance(x, bool)) for n, x in v.items())):
            die(f'config: sweep.{k} maps a library to true or false (off by default), e.g. {{"radarr-4k": true}}')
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
    own_score_check(sw)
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
            (v is None and k != OWN_SCORE) or (_plain_int(v) and v <= SWEEP_LANE_MAX)))] if isinstance(lv, dict) else ["(not an object)"]
        if bad:
            die(f"config: sweep.lanes gives each lane ({', '.join(LANE_ORDER)}) its searches a day: a whole number "
                f"from 0 (off) to {SWEEP_LANE_MAX}, or null (no lane cap; not for {OWN_SCORE}, which always needs a "
                f"number); wrong: {bad[:5]}")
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


def hot_retries_today(meta, now_ts=None):
    """searches sent in the last 24 h as retries in the window after release (recent_release_retry.max_per_day)"""
    t = (now_ts or time.time()) - 86400
    return sum(((v.get("hot_last") or 0) >= t) + earlier_searches(v, t, hot=True)
               for v in (meta or {}).values() if isinstance(v, dict))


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
    are; while the series skip is set it wins (plan_skip). A running search takes it in (sweep_meta_change)."""
    if app != "sonarr":
        die("a whole series is skipped on a Sonarr library; a movie is skipped on its own")
    if days is not None and days not in SNOOZE_DAYS:
        die(f"--days: one of {', '.join(SNOOZE_DAYS)}")
    if not _plain_int(item):
        die("--item: Radarr/Sonarr's id for the series")
    key = f"{n}:{item}:{SERIES_SKIP_SEASON}"

    def decide(meta):
        m = meta.get(key) if isinstance(meta.get(key), dict) else {}
        if days is None:
            if not ((m.get("next") or 0) > time.time() and m.get("manual")):
                die(f"{label} is not skipped as a whole series")
            return ({"key": key, "remove": True}, f"Search the whole series again: {label}",
                    f"{label} is back in the upgrade search (a season you skipped on its own stays skipped)")
        nxt = SNOOZE_FOREVER if days == "forever" else int(time.time() + int(days) * 86400)
        return ({"key": key, "set": {"next": nxt, "manual": days, "series": True,
                                     "ext": (library_ids(model).get(n) or {"ids": {}})["ids"].get(str(item))}, "drop": ["was_skipped", "own_rest"]},
                f"Skip the whole series {days}{'' if days == 'forever' else ' days'}: {label}",
                f"{label}: every season is skipped in the upgrade search " +
                ("until you search it again" if days == "forever" else f"for {days} days"))
    return sweep_meta_change(model, key, jpath, decide)


def sweep_caps(model, state=None, meta=None, now_ts=None):
    """the upgrade search's caps and build-5 settings, with what they have counted (search-report, the page)"""
    sw = model.c.get("sweep") or {}
    now_ts = now_ts or time.time()
    state = state if isinstance(state, dict) else {}
    rc = recent_retry_conf(sw)
    return {"per_hour": sw.get("max_searches_per_hour") or 0, "last_hour": searches_last_hour(state, now_ts),
            "per_day": sw.get("max_searches_per_day") or 0, "last_24h": searches_today(state, now_ts),
            "extra": {"used": extra_used(state, now_ts)[0], "per_day": extra_per_day(sw), "kinds": extra_lanes(sw)},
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


class CrossSeedUnsure(UnclearAnswer):
    """no clear answer: cross-seed may have started its search, so the hash is never sent again"""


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
                write_answer(method, path, r.read(1 << 20), answer_type(r))
                return r.status
        except urllib.error.HTTPError as e:
            raise (CrossSeedUnsure if write_outcome(e) == "unknown" else RuntimeError)(
                f"cross-seed: HTTP {e.code} on {path}") from None
        except BadAnswer as e:
            raise (CrossSeedUnsure if write_outcome(e) == "unknown" else RuntimeError)(
                f"cross-seed: {redact(e)}") from None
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
            # the season's own search, or that of its missing episodes alone
            searched = [t for t in (state.get(key), state.get(key + SWEEP_MISSING_KEY)) if isinstance(t, (int, float)) and t]
            g = grabbed.get(h.upper())
            if g is None or not any(t <= g <= t + CROSS_SEED_CAUSE_DAYS * 86400 for t in searched):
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
            out.append(("warn", f"linkDir {d} is inside Radarr/Sonarr root folder {inside[0]}: Radarr/Sonarr would see cross-seed's "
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



