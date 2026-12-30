# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ---------------------------------------------------------------- the time zones stored times were written in
# Stored times are local and carry no zone ("2026-12-15T22:04:00"). When the container's TZ changes (an empty TZ, so
# UTC, set to America/New_York), a time written before reads in the new zone and is off by hours: last runs "in 46
# min", "checked in 4 h". The service keeps a short list of the zones it has run in (ZONE_HISTORY, in the state
# folder: each with the UTC time it started), and a zone-less stored time is read in the zone that was in use when it
# was written. One zone on the list (the usual case) changes nothing.
ZONE_HISTORY = "zone-history.json"
ZONE_HISTORY_MAX = 20
_ZONES = {"path": None, "eras": [], "read": 0.0}
_ZONE_SLACK = datetime.timedelta(minutes=5)


def zone_ident():
    """this process's zone as stored: the TZ setting (None when unset), its short names and its offset now"""
    lt = time.localtime()
    return {"tz": os.environ.get("TZ"), "names": list(time.tzname), "offset": int(lt.tm_gmtoff or 0)}


def _same_zone(a, b):
    return isinstance(a, dict) and a.get("tz") == b.get("tz") and list(a.get("names") or []) == list(b["names"])


def _zone_eras(path):
    try:
        with open(path) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return []
    eras = []
    zs = d.get("zones") if isinstance(d, dict) else None
    for e in zs if isinstance(zs, list) else []:          # a hand edit of another shape reads as no list
        if not isinstance(e, dict) or not isinstance(e.get("since"), str):
            continue
        try:
            since = datetime.datetime.fromisoformat(e["since"].replace("Z", "+00:00"))
        except ValueError:
            continue
        if since.tzinfo is None:
            continue
        tz = e.get("tz") if isinstance(e.get("tz"), str) else None
        names = [str(x) for x in e["names"]] if isinstance(e.get("names"), list) else []
        off = e.get("offset") if isinstance(e.get("offset"), int) and not isinstance(e.get("offset"), bool) else 0
        eras.append({"since": since, "tz": tz, "names": names, "offset": off})
    return sorted(eras, key=lambda e: e["since"])


def zone_history_init(state_dir, record=False, at=None):
    """point the readers at state_dir's zone list; record: add this process's zone when it differs from the last one
    (the service does, on start). Never fails: without the list, times read as they always did (the current zone)."""
    path = os.path.join(os.path.expanduser(state_dir), ZONE_HISTORY) if state_dir else None
    _ZONES.update(path=path, eras=_zone_eras(path) if path else [], read=time.time())
    if not (record and path):
        return
    cur = zone_ident()
    eras = _ZONES["eras"]
    if eras and _same_zone(eras[-1], cur):
        return
    at = at or datetime.datetime.now(datetime.timezone.utc)
    rows = [dict(e, since=e["since"].isoformat(timespec="seconds")) for e in eras][-(ZONE_HISTORY_MAX - 1):]
    rows.append(dict(cur, since=at.isoformat(timespec="seconds")))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_text_atomic(path, json.dumps({"zones": rows}, indent=1))
    except OSError:
        return
    _ZONES.update(eras=_zone_eras(path), read=time.time())


def _era_tz(e):
    """an era's zone as a tzinfo: the TZ name's rules when this system has them, else its fixed offset"""
    tz = e.get("tz")
    if isinstance(tz, str) and tz.strip():
        name = tz.strip().lstrip(":")
        if re.match(r"(?:Etc/)?(?:UTC|UCT|GMT|Universal|Zulu)\Z", name, re.I):
            return datetime.timezone.utc
        try:
            import zoneinfo
            return zoneinfo.ZoneInfo(name)
        except Exception:                            # noqa: BLE001  no tzdata, a POSIX rule, a typo: the offset
            pass
    elif tz is not None:                             # TZ= (empty): the C library runs on UTC
        return datetime.timezone.utc
    try:
        return datetime.timezone(datetime.timedelta(seconds=int(e.get("offset") or 0)))
    except (TypeError, ValueError):
        return datetime.timezone.utc


def zone_local(d, now_utc=None):
    """a zone-less stored time (naive) -> the same moment as a naive time in this process's zone. Read in the zone
    that was in use when it was written: the newest zone it fits (its moment is after that zone started and not in
    the future), else the zone of the era it falls in, else the oldest zone. Unchanged with one zone (or none) known.
    """
    if not isinstance(d, datetime.datetime) or d.tzinfo is not None:
        return d
    if _ZONES["path"] and time.time() - _ZONES["read"] > 30:      # another process may have added a zone
        _ZONES.update(eras=_zone_eras(_ZONES["path"]), read=time.time())
    eras = _ZONES["eras"]
    if len(eras) < 2:
        return d
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    cand = []
    for i, e in enumerate(eras):
        try:
            u = d.replace(tzinfo=_era_tz(e)).astimezone(datetime.timezone.utc)
        except (OverflowError, ValueError):
            continue
        end = eras[i + 1]["since"] if i + 1 < len(eras) else None
        cand.append((i, u, e["since"] - _ZONE_SLACK <= u and (end is None or u < end + _ZONE_SLACK)))
    if not cand:
        return d
    pick = None
    for i, u, fits in reversed(cand):
        if fits and (u <= now_utc + _ZONE_SLACK or i < len(eras) - 1):
            pick = u
            break
    if pick is None:
        # a future time in the newest zone (a next run, a snooze) or one before every recorded zone
        last = cand[-1]
        pick = last[1] if last[2] else cand[0][1]
    try:
        return pick.astimezone().replace(tzinfo=None)
    except (OverflowError, ValueError, OSError):
        return d


def utcnow():
    """naive UTC now, the value the old utcnow call gave (that call is deprecated from Python 3.12, noisy in job logs)"""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def utc_from_ts(ts):
    """naive UTC datetime for a Unix time, the value the old utcfromtimestamp call gave (deprecated from Python 3.12)"""
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).replace(tzinfo=None)


def _cf_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _int0(x):
    return x if isinstance(x, int) and not isinstance(x, bool) else 0


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def hide_marks(things):
    """1.1.9: a short mark for each thing a To fix row sums up: what the row's Hide is tied to (the page's hide_set)"""
    return sorted({hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode("utf-8", "replace")).hexdigest()[:12]
                   for x in things})


# what a mark is made from, by kind of list: the report and the page make the same one
HIDE_THING = {
    "misscored": lambda r: [r.get("item"), r.get("season"), r.get("name")],
    "group": lambda r: r.get("file_id") or r.get("file") or r.get("title"),
    "pair": lambda r: [r.get("id"), r.get("why")],
    "anime": lambda r: r.get("id") or r.get("title"),
    "seed": lambda r: r.get("hash") or r.get("name")}


def cut_marks(kind, rows, limit):
    """the marks of every row, for a report that lists only the first `limit` (None: nothing is left out)"""
    return hide_marks(HIDE_THING[kind](r) for r in rows) if len(rows) > limit else None


def load_json(path, what):
    if not os.path.exists(path):
        hint = ("\n  Next step: copy config/instances.example.json to config/instances.json and edit it, or open the "
                "page's setup wizard." if what == "instance config" else "")
        die(f"{what} not found: {path}{hint}")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        die(f"{what} is not valid JSON ({path}): {e}")


def load_overlay(path):
    """the overlay file, which must be an object whose "instances" (if there) is an object of objects: a list, null or
    a string there must not load and then either crash later or read as "no per-title choices" (fail closed: STOP)"""
    o = load_json(path, "overlay")
    if not isinstance(o, dict):
        die(f"STOP: overlay {path} is not a JSON object (it is {type(o).__name__}); fix it or remove the file")
    inst = o.get("instances", {})
    if not isinstance(inst, dict) or not all(isinstance(v, dict) for k, v in inst.items() if not str(k).startswith("_")):
        die(f'STOP: overlay {path}: "instances" must be an object of per-library objects')
    o.setdefault("instances", {})
    return o


# ================================================================= model: data + config + overlay
KNOWN_FEATURES = {"variants", "season_pack_bonus", "language_guards", "language_blocks", "lo_label", "hq_label", "codec_rules", "size_floor",
                  "profile_language_any", "edition_traps", "file_marker"}
KNOWN_INSTANCE_KEYS = {"primary", "app", "mode", "ladder", "tiers", "scores", "score_overrides", "adopt", "delete_profiles",
                       "fallback_season_pack", "drop_specs", "drop_release_type_specs", "set_spec_values", "delete_cfs", "bonus",
                       "tier_names", "extra_names", "lq_exclude", "large264", "streaming", "thresholds", "remux",
                       "merge_qualities", "features", "url", "discovery_url", "api_key_env", "rename", "naming",
                       "score_profiles", "group_relabel", "pack", "quality_profiles", "delay_profiles",
                       "release_profiles", "quality_sizes", "keep_formats", "zero_formats", "claim_formats", "verify_cases", "archived", "uhd",
                       "custom_formats", "custom_tiers",
                       # 1.1.1: a shipped x265 rank placed elsewhere in this library only (rank_place_errors)
                       "rank_places", "styles",
                       # 1.1.0: how many Large-sized starved x264 files relabel-lo labels a run (data lo_label_cap)
                       "lo_label_cap"}
LO_LABEL_CAP_MAX = 500
KNOWN_CONFIG_KEYS = {"schema", "connection", "state_dir", "notify", "decisions", "sweep", "ladders", "instances", "service",
                     "queue_clean", "fleet", "prowlarr", "qbit", "import_check", "trash_watch", "cloudflare",
                     "plex", "tautulli", "bazarr", "seerr", "sab", "sub_audit", "storage",
                     "watch_audit", "leaving_soon", "transmission", "deluge", "rtorrent", "nzbget", "jellyfin", "emby",
                     # qBittorrent writes, quarantine moves, the ffprobe integrity scan
                     "qbit_writes", "quarantine", "integrity_scan",
                     # repair-quality on rename-only (protected) libraries the owner lists
                     "quality_repair",
                     # 1.0.7: Keep it fixed, the standing approvals (each off until its red confirm);
                     # Settings → General's Report only; Settings → Rules' Ignored downloads
                     "keep_fixed", "report_only", "ignored_downloads"}
# sections that may also be a list of objects (one per server): only apps where two servers can't step on each other
# (each Bazarr serves its own libraries; each Usenet client downloads its own grabs; each qBittorrent holds its own
# torrents, read by hash, and a torrent in two of them is a cross-seed the guards keep). block_confs reads them.
LIST_OK_SECTIONS = {"bazarr", "sab", "nzbget", "qbit"}
# a server's name in such a list: the block's name for the first, then block2, block3, ... (block_confs)
SERVER_NAME_RX = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
BAZARR_NAME_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}\Z")     # a Bazarr's name, as configs had them
# each list block's app name, and the start of its variables' names: BAZARR_API_KEY, BAZARR2_API_KEY, ...
MANY_LABEL = {"bazarr": "Bazarr", "sab": "SABnzbd", "nzbget": "NZBGet", "qbit": "qBittorrent"}
MANY_ENV_BASE = {"bazarr": "BAZARR", "sab": "SAB", "nzbget": "NZBGET", "qbit": "QBIT"}
# a qBittorrent server's name: qbit, qbit2, qbit-4k, ... It is the server's client id everywhere a torrent row, a
# journal row or a held torrent names its client (tid), so it always starts with "qbit" and never reads as another
# client's kind (transmission, deluge, rtorrent)
QBIT_SERVER_RX = re.compile(r"qbit[a-z0-9_-]{0,36}\Z")
KNOWN_DECISIONS = {"hevc_webdl_untouched", "require_x264_text", "qxr_low_bitrate_penalty",
                   "delete_unmanaged_formats",
                   "size_floor_exact", "season_pack_release_types", "sweep_min_tier", "naming", "recycle_bin",
                   "allow_untested_arr_versions"}
# old decision names that do nothing now: an old config still loads (with a note on stderr), but the schema leaves
# them out so an editor flags them. survivor_pack_fix: listing a format in drop_release_type_specs is the opt-in.
OLD_DECISIONS = {"survivor_pack_fix"}
# an instance name becomes a file name (backups, plans, state) and a page parameter, so it is one plain word
INSTANCE_NAME_RX = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}\Z")
# newest major of each app this tool's writes were tested against. A newer major can change what an endpoint writes
# (Sonarr 5's /qualitydefinition/update also writes max and preferred sizes into every profile), so writes are
# refused there until decisions.allow_untested_arr_versions lists it, e.g. ["radarr 8"].
# Radarr 7 (7.0.3, tested live): custom format, quality profile and quality definition resources and their PUT/POST
# endpoints are unchanged from 6.4.4 apart from typed return values (source diff of src/Radarr.Api.V3); media info
# gained audioStreams[]/subtitleStreams[] (read first by audio_info), and imports are scored on the renamed name
# (doctor's naming line). 7.1.2.11103 (throwaway container, 2026-12-26): only the manual import and the indexer test
# Lidarr: queue-clean's queue DELETE only (same parameters as Radarr/Sonarr in Lidarr 3.1.6's QueueController)
# Prowlarr 3 (3.0 and 3.1.0.5799, stable since 2026-11-23): a .NET 10 bump and small fixes; the v1 provider routes
# (ProviderControllerBase, IndexerController), /indexerstats, /indexer/schema and /command the fix buttons use have the
# same routes and shapes as 2.x (source diff of src/Prowlarr.Api.V1). 3.2.1.5871 ran beside Radarr for the indexer test
# Sonarr 5 (5.0.0.3041 on a throwaway container, docs/sonarr-v5.md "Tested"): plan, apply (sizes set per
# profile item, max/preferred and left-out keys kept), drift, verify's 53 parser checks and restore all ran clean. The
# /qualitydefinition/update refusal below stays whatever this says. Sonarr 4's newest run: 4.0.20.3014 (2026-12-26), the
# manual import, and how it answers the indexer test
TESTED_MAJOR = {"radarr": 7, "sonarr": 5, "lidarr": 3, "prowlarr": 3}
# what decisions.allow_untested_arr_versions may list (the config check, and version_words' advice)
ALLOW_VERSION_RX = re.compile(r"^(radarr|sonarr|lidarr|readarr|whisparr) \d+\Z")
# Readarr and Whisparr are read in fleet and doctor (health, version, naming and media-management settings) and never
# written: version_gate refuses every write to them whatever allow_untested_arr_versions says.
READ_ONLY_APPS = ("readarr", "whisparr")
OTHER_ARR_API = {"lidarr": "/api/v1", "readarr": "/api/v1", "whisparr": "/api/v3"}
KNOWN_SWEEP_KEYS = {"skip_guards", "batch", "pause", "max_queue", "max_cache_pct", "cache_pool", "skip_specials", "skip_keep",
                    "tv_requires_naming_fix", "recheck_days", "repair_imports", "repair_quality",
                    "max_searches_per_day",
                    "indexer_guard", "indexer_backoff_share", "disk_guards", "health_guard", "command_guard",
                    "max_queued_searches", "wait_on_queue_errors", "lanes", "quiet_hours", "skip_recent_grab_days",
                    "snooze_after", "snooze_days", "snooze_max_days", "cf_score_min_gain", "prowlarr_budget",
                    "budget_stop_share", "library_path_map", "cloudflare_guard", "yield_days",
                    "pool_guard", "pool_margin_gb", "root_free_guard", "root_free_margin_gb", "sab_guard",
                    "include_tags", "exclude_tags", "release_grace_days", "seerr_first", "protected_libraries",
                    # build 5: an hourly cap, season searches for the cutoff lane, a retry window right after
                    # release, and tag excludes per lane (sweep_extras_check)
                    "max_searches_per_hour", "cutoff_season_search", "recent_release_retry", "lane_exclude_tags",
                    # 1.0.10: skip a title the last audit found scored down by a file-only format (off unless set)
                    "skip_file_only",
                    # 1.1.1: the upgrade search's guards, on unless set to false (turning one off is the owner's)
                    "respect_handpicked", "respect_score_drift", "respect_compact_collections", "respect_blocked",
                    # 1.1.2: which library goes first in each turn of the upgrade search (the order only)
                    "library_priority",
                    # 1.2.0: search by the owner's own scores: a number per library (own_score.py)
                    "own_score_under",
                    # 1.3.0: more searches a day for missing and cutoff when nothing else is left (20 unless set, 0: none)
                    "extra_searches_per_day",
                    # 1.3.0: the search waits while searches grabbed this many GB in the last 7 days (off unless set)
                    "max_gb_per_week",
                    # 1.3.0: the search and the file check wait while people are watching (off unless true)
                    "wait_while_watching",
                    # 1.2.9: {library: true}: its files with HDR / lossless sound are left alone by the upgrade search
                    "hold_hdr", "hold_lossless"}
# "cloudflare": Optimizearr's own keys, plus cfcache.Config's (the cookie cache the container runs when proxy is true)
CLOUDFLARE_KEYS = {"proxy", "url", "timeout", "fail_closed", "solver_url", "port", "cache_ttl_minutes",
                   "validate_cached", "validate_timeout_seconds", "max_concurrent_solves", "failure_threshold",
                   "backoff_minutes", "backoff_max_minutes", "default_timeout_seconds", "fresh_reject_seconds",
                   "fresh_reject_threshold", "bypass_hours", "allow_private_targets", "allowed_hosts"}


def real_ladders(c):
    """the config's ladder names, without "_" comment keys"""
    return [k for k in (c.get("ladders") or {}) if not k.startswith("_")]


class Model:
    def __init__(self, data_path=None, config_path=None, overlay_path=None, need_overlay=None, moves_path=None):
        self.data_path = data_path or os.path.join(TOOL_DIR, "data", "tiers.json")
        self.config_path = config_path or os.path.join(TOOL_DIR, "config", "instances.json")
        # the overlay sits beside the config (as the service has it): --config /config/instances.json reads
        # /config/overlay.json without --overlay
        self.overlay_path = overlay_path or os.path.join(os.path.dirname(os.path.abspath(self.config_path)),
                                                         "overlay.json")
        # the owner's rank moves sit beside the config too, and are laid on the shipped tiers here, in the one place
        # every command and the page load the tier data: a later release's tier, regex and score fixes still arrive
        # (moves_path False: the shipped data alone, as tools/generate.py exports it)
        self.moves_path = None if moves_path is False else \
            moves_path or os.path.join(os.path.dirname(os.path.abspath(self.config_path)), RANK_MOVES_FILE)
        self.d, self.rank_moves, self.moves_skipped = load_tier_data(self.data_path, self.moves_path)
        for g, t, why in self.moves_skipped:
            print(f"note: rank move {g} -> {t} in {self.moves_path} is not used: {why}", file=sys.stderr)
        self.c = load_json(self.config_path, "instance config")
        nt = self.c.get("notify") if isinstance(self.c, dict) else None
        add_secret(nt.get("ntfy_url") if isinstance(nt, dict) else None)       # another type: _validate names it
        try:
            self._validate()
        except (KeyError, TypeError, AttributeError) as e:      # a missing/mistyped section is a stop, not a traceback
            die(f"data/config is missing or mistypes a required entry: {e!r}")
        REPORT_ONLY["on"] = report_only_conf_on(self.c)
        # A missing overlay is an empty one: a fresh install has no per-title choices yet. Nothing is lost by it:
        # the overlay only adds, so with no list no title leaves the Keep/Efficient profile the arr holds it in
        # (plan_moves). need_overlay is kept for callers.
        self.o = {"instances": {}}
        self.overlay_missing = not os.path.exists(self.overlay_path)
        if not self.overlay_missing:
            self.o = load_overlay(self.overlay_path)
        self.state_dir = os.path.expanduser(self.c.get("state_dir") or "~/arrtool-state")
        self.live_versions = {}          # {instance: version} from connect(): Builder.season_pack_types
        # the owner's moves for one library only (rank-moves.json schema 2): laid on that library's tier data by
        # d_for. A move that can't be laid on is said here; verify fails for a Managed library that has one
        self._lib_d = {}
        self.library_skipped = self._library_moves_skipped()
        for lib, rows in self.library_skipped.items():
            for g, t, why in rows:
                print(f"note: rank move {g} -> {t} for {lib} in {self.moves_path} is not used: {why}", file=sys.stderr)

    def _validate(self):
        d, c = self.d, self.c
        if d.get("schema") != 1 or c.get("schema") != 1:
            die("unsupported data/config schema (expected 1)")
        # every section is an object: a null, a list, a string or a number passing here would take a page
        # (or plan, verify and audit) down where the section is read. schema and state_dir are the two plain values.
        for k in sorted(c):
            if k.startswith("_") or k not in KNOWN_CONFIG_KEYS:
                continue
            if k == "state_dir":
                if c[k] is not None and not isinstance(c[k], str):
                    die('config: "state_dir" must be a folder path, e.g. "/config/state"')
            elif k in LIST_OK_SECTIONS and isinstance(c[k], list) and all(isinstance(x, dict) for x in c[k]):
                continue                                   # several servers: a list of objects
            elif k != "schema" and not isinstance(c[k], dict):
                what = "null" if c[k] is None else type(c[k]).__name__
                die(f'config: "{k}" must be an object {{...}}, not {what} (leave the key out for none)')
        # a typo in a decision ("require_x264_txt") or a section name must not be silently ignored
        for where, have, known in (("config", c, KNOWN_CONFIG_KEYS),
                                   ("decisions", c.get("decisions") or {}, KNOWN_DECISIONS | OLD_DECISIONS),
                                   ("sweep", c.get("sweep") or {}, KNOWN_SWEEP_KEYS)):
            bad = [k for k in have if not k.startswith("_") and k not in known]
            if bad:
                die(f"config: unknown {where} key(s) {sorted(bad)}")
        badf = [k for k in (c.get("fleet") or {}) if not k.startswith("_") and k not in KNOWN_FLEET_KEYS]
        if badf:
            die(f"config: unknown fleet key(s) {sorted(badf)}")
        # 1.3.0 (C9-4): null is "not set" for the keys read when the formats are built, and another type is refused by name
        dec = c.get("decisions") or {}
        if dec.get("season_pack_release_types", 0) is None:
            del dec["season_pack_release_types"]
        spt = dec.get("season_pack_release_types", [])
        if not isinstance(spt, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in spt):
            die("config: decisions.season_pack_release_types must be a list of whole numbers, e.g. [3] or [3, 4]")
        rb = (c.get("decisions") or {}).get("recycle_bin")
        if rb is not None and not isinstance(rb, dict):
            die('config: decisions.recycle_bin must be an object, e.g. {"manage": false}')
        if (rb or {}).get("manage"):
            tpl, days = rb.get("path_template"), rb.get("cleanup_days")
            try:
                ok = isinstance(tpl, str) and bool(tpl.strip()) and isinstance(tpl.format(instance="x"), str)
            except (KeyError, IndexError, ValueError, AttributeError):
                ok = False
            if not ok:
                die('config: decisions.recycle_bin.manage is on, so path_template must be a folder path with {instance} '
                    'as its only placeholder, e.g. "/data/recycle/{instance}/"')
            if not isinstance(days, int) or isinstance(days, bool) or days < 0:
                die("config: decisions.recycle_bin.manage is on, so cleanup_days must be a whole number from 0 up")
        for k in sorted(OLD_DECISIONS & set(c.get("decisions") or {})):
            print(f"note: config decisions.{k} is an old name that does nothing now; remove it", file=sys.stderr)
        if not isinstance(c.get("instances"), dict):
            die('config: "instances" must be an object, e.g. {"radarr": {...}, "sonarr": {...}}')
        for inst in c["instances"]:
            if not INSTANCE_NAME_RX.match(inst) or ".." in inst:
                die(f"config: instance name {inst!r} must be letters, digits, '-', '_' or '.', not starting with '.' or "
                    "'-', and no '..' (it becomes a file name), e.g. \"radarr-4k\"")
        spl = (c.get("sweep") or {}).get("protected_libraries") if isinstance(c.get("sweep"), dict) else None
        if spl is not None:
            if not (isinstance(spl, list) and all(isinstance(x, str) and INSTANCE_NAME_RX.match(x) for x in spl)):
                die('config: sweep.protected_libraries is a list of library names, e.g. ["radarr-4k"]')
            managed = [x for x in spl if isinstance(c["instances"].get(x), dict) and
                       c["instances"][x].get("mode") != "protect"]
            if managed:
                die(f"config: sweep.protected_libraries names {managed}: those are managed already, so the sweep "
                    "covers them; the list is for protect-mode (or unlisted) libraries only (their missing and cutoff "
                    "lanes, and own_score where you set a number)")
        qrc = c.get("quality_repair")
        if qrc is not None:
            if not isinstance(qrc, dict) or any(k != "rename_only_libraries" for k in qrc if not k.startswith("_")):
                die('config: quality_repair must be {"rename_only_libraries": ["radarr-4k"]}')
            rol = qrc.get("rename_only_libraries")
            if rol is not None and not (isinstance(rol, list) and
                                        all(isinstance(x, str) and INSTANCE_NAME_RX.match(x) for x in rol)):
                die('config: quality_repair.rename_only_libraries is a list of library names, e.g. ["radarr-4k"]')
            bad = [x for x in rol or [] if not (isinstance(c["instances"].get(x), dict) and
                                               c["instances"][x].get("mode") == "protect" and
                                               c["instances"][x].get("rename") is True)]
            if bad:
                die(f"config: quality_repair.rename_only_libraries names {bad}: it is for protect-mode libraries with "
                    '"rename": true only (a managed library is repaired already; a Read only one never is)')
        rq = (c.get("sweep") or {}).get("repair_quality") if isinstance(c.get("sweep"), dict) else None
        if rq is not None and not isinstance(rq, bool):
            die("config: sweep.repair_quality is true or false (off by default)")
        sfo = (c.get("sweep") or {}).get("skip_file_only") if isinstance(c.get("sweep"), dict) else None
        if sfo is not None and not isinstance(sfo, bool):
            die("config: sweep.skip_file_only is true or false (off by default)")
        for gk in ("respect_handpicked", "respect_score_drift", "respect_compact_collections", "respect_blocked"):
            gv = (c.get("sweep") or {}).get(gk) if isinstance(c.get("sweep"), dict) else None
            if gv is not None and not isinstance(gv, bool):
                die(f"config: sweep.{gk} is true or false (on by default: the upgrade search's guard)")
        sweep_extras_check(c)
        for e in report_only_conf_errors(c) + ignored_downloads_errors(c):
            die(f"config: {e}")
        pc = c.get("prowlarr")
        if pc is not None and (not isinstance(pc, dict) or (pc.get("url") and not pc.get("api_key_env"))):
            die('config: prowlarr must be {"url": "http://host:9696", "api_key_env": "PROWLARR_API_KEY"}')
        bc = c.get("cloudflare")
        if bc is not None:
            if not isinstance(bc, dict):
                die('config: cloudflare must be {"proxy": true, "solver_url": "http://byparr:8191"} (see '
                    'docs/cloudflare.md)')
            badb = [k for k in bc if not k.startswith("_") and k not in CLOUDFLARE_KEYS]
            if badb:
                die(f"config: unknown cloudflare key(s) {sorted(badb)}")
            for k in ("url", "solver_url"):
                if bc.get(k) is not None and not re.match(r"^https?://[^\s/]+", str(bc[k])):
                    die(f"config: cloudflare.{k} must be http(s)://host:port, not {bc[k]!r}")
            if bc.get("proxy") and not bc.get("solver_url"):
                die("config: cloudflare.proxy needs solver_url, the Byparr or FlareSolverr address (e.g. "
                    "http://byparr:8191)")
            if bc.get("allow_private_targets") is not None and not isinstance(bc["allow_private_targets"], bool):
                die("config: cloudflare.allow_private_targets must be true or false")
            ah = bc.get("allowed_hosts")
            if ah is not None and (not isinstance(ah, list) or not all(
                    isinstance(h, str) and re.fullmatch(r"[A-Za-z0-9.\-]{1,253}", h) for h in ah)):
                die('config: cloudflare.allowed_hosts must be a list of host names, e.g. ["cache.example.lan"]')
            for k in CLOUDFLARE_KEYS - {"proxy", "url", "fail_closed", "solver_url", "validate_cached",
                                        "allow_private_targets", "allowed_hosts"}:
                if bc.get(k) is not None and (isinstance(bc[k], bool) or not isinstance(bc[k], (int, float))
                                              or bc[k] < 0):
                    die(f"config: cloudflare.{k} must be a number")
        for e in qbit_conf_errors(c):
            die(f"config: {e}")
        for blk, keys, env in (("plex", PLEX_KEYS, "token_env"), ("tautulli", TAUTULLI_KEYS, "api_key_env")):
            bc = c.get(blk)
            if bc is None:
                continue
            if blk == "plex" and isinstance(bc, dict) and env not in bc:
                bc = dict(bc, token_env=PLEX_TOKEN_ENV)        # the default variable name
            if not isinstance(bc, dict) or not re.match(r"^https?://[^/\s]+", str(bc.get("url") or "")) or \
                    not isinstance(bc.get(env), str) or not bc[env]:
                die(f'config: {blk} must be {{"url": "http://host:port", "{env}": "NAME_OF_THE_VARIABLE"}} (the '
                    'secret itself stays in the environment)')
            badk = [k for k in bc if not k.startswith("_") and k not in keys]
            if badk:
                die(f"config: unknown {blk} key(s) {sorted(badk)}")
            if bc.get("watch_history") is not None and not isinstance(bc["watch_history"], bool):
                die(f"config: {blk}.watch_history must be true or false")
            pm = bc.get("path_map")
            if pm is not None and (not isinstance(pm, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) for k, v in pm.items() if not k.startswith("_"))):
                die(f'config: {blk}.path_map maps Plex paths to Radarr\'s and Sonarr\'s paths, e.g. {{"/media": "/data/media"}}')
            sc = bc.get("sections") if blk == "plex" else None
            if sc is not None and not (
                    (isinstance(sc, list) and all(isinstance(x, (str, int)) and not isinstance(x, bool) for x in sc))
                    or (isinstance(sc, dict) and all(k.startswith("_") or v is None or (isinstance(v, list) and all(
                        isinstance(x, str) for x in v)) for k, v in sc.items()))):
                die('config: plex.sections is a list of Plex library names or ids, e.g. ["Movies", "TV Shows"], or '
                    '{"Movies": ["radarr"], "TV Shows": ["sonarr"]} to name the instances that feed each one '
                    '(null: the instances whose root folders it covers)')
            if isinstance(sc, dict):
                unknown = sorted({x for k, v in sc.items() if not k.startswith("_") for x in v or []}
                                 - set(c.get("instances") or {}))
                if unknown:
                    die(f"config: plex.sections names instance(s) {unknown} that are not in the config's instances")
        wa = c.get("watch_audit")
        if wa is not None:
            if not isinstance(wa, dict):
                die('config: watch_audit must be {"unwatched_days": 730, "min_gbh": 4, "efficient_gbh": 1.5, '
                    '"rewatch_plays": 3}')
            badw = [k for k in wa if not k.startswith("_") and k not in WATCH_AUDIT_KEYS and k != "variant_rules"]
            if badw:
                die(f"config: unknown watch_audit key(s) {sorted(badw)}")
            for e in variant_rules_errors(wa.get("variant_rules"), c.get("instances") or {}):
                die(f"config: {e}")
            for k in sorted(WATCH_AUDIT_KEYS):
                v = wa.get(k)
                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
                    die(f"config: watch_audit.{k} must be a number above 0")
        for e in many_conf_errors(c) + side_conf_errors(c) + storage_conf_errors(c) + leaving_soon_conf_errors(c) + \
                dl_client_conf_errors(c) + ms_conf_errors(c):
            die(f"config: {e}")
        for e in qbit_writes_conf_errors(c) + quarantine_conf_errors(c) + integrity_conf_errors(c) + \
                arr_settings_conf_errors(c) + keep_fixed_conf_errors(c):
            die(f"config: {e}")
        qh = (c.get("sweep") or {}).get("quiet_hours")
        if qh not in (None, "") and not QUIET_HOURS_RX.match(str(qh)):
            # a typo must not read as "never quiet" (the sweep would search through the night)
            die(f'config: sweep.quiet_hours must be "HH:MM-HH:MM" (e.g. "23:00-07:00"), not {qh!r}')
        av = (c.get("decisions") or {}).get("allow_untested_arr_versions")
        if av is not None and (not isinstance(av, list) or
                               not all(isinstance(x, str) and ALLOW_VERSION_RX.match(x) for x in av)):
            # lidarr: version_gate guards queue-clean's Lidarr deletes too, and its refusal names "lidarr N"
            die('config: decisions.allow_untested_arr_versions must be a list like ["radarr 7", "sonarr 5"]')
        dg = (c.get("sweep") or {}).get("disk_guards")
        if dg is not None:
            if not isinstance(dg, list) or not all(
                    isinstance(g, dict) and isinstance(g.get("path"), str) and g["path"].strip() and
                    (g.get("max_pct") is None or (not isinstance(g["max_pct"], bool) and
                                                  isinstance(g["max_pct"], (int, float)) and 0 < g["max_pct"] <= 100))
                    for g in dg):
                die('config: sweep.disk_guards must be a list of {"path": "...", "max_pct": 1-100}')
        sg = (c.get("sweep") or {}).get("skip_guards")
        if sg is not None and (not isinstance(sg, list) or not all(x in HOST_GUARDS for x in sg)):
            die('config: sweep.skip_guards must be a list of guards this server lacks, from '
                '["cache", "mover", "parity"]')
        smt = (c.get("decisions") or {}).get("sweep_min_tier")
        if smt is not None and smt not in d["x265_tiers"]:
            die(f"config: decisions.sweep_min_tier '{smt}' is not a tier ({', '.join(d['x265_tiers'])})")
        nerr = naming_conf_errors((c.get("decisions") or {}).get("naming"))
        for inst_n, ic in (c.get("instances") or {}).items():
            if isinstance(ic, dict) and ic.get("naming") is not None:
                nerr += [f"instances.{inst_n}.{e}" for e in naming_conf_errors(ic.get("naming"), own=True)]
        if nerr:
            die("config: " + "; ".join(nerr))
        for k, v in d["regex"].items():
            if k in ("lang3", "lang_codes"):
                continue
            try:
                re.compile(v, re.I)
            except re.error as e:
                die(f"tier data regex '{k}' does not compile: {e}")
        lads = c.get("ladders")
        if lads is not None and not isinstance(lads, dict):
            die('config: "ladders" must be an object of named tier lists, e.g. {"standard": ["tier1", "tier2"]}')
        for ln, lv in (lads or {}).items():
            if not ln.startswith("_") and (not isinstance(lv, list) or not lv or
                                           not all(isinstance(t, str) for t in lv)):
                die(f"config: ladder {ln} must be a non-empty list of tier names")
        for inst, cfg in c["instances"].items():
            if not isinstance(cfg, dict):
                die(f"config: instance {inst} must be an object with an app and a mode; every entry under "
                    f"\"instances\" is a library, so put a note outside instances (a key starting with _ at the top "
                    f"of the file)")
            bad = set(cfg) - KNOWN_INSTANCE_KEYS - {k for k in cfg if k.startswith("_")}
            if bad:
                die(f"config: instance {inst} has unknown keys {sorted(bad)}")
            if cfg.get("app") not in ("radarr", "sonarr"):
                die(f"config: instance {inst} app must be radarr or sonarr")
            if cfg.get("mode") not in ("tiered", "ladder", "protect", "addon"):
                die(f"config: instance {inst} mode must be tiered, ladder, addon or protect")
            if cfg["mode"] == "tiered":
                lad = cfg.get("ladder")
                if not isinstance(lad, str) or lad not in real_ladders(c):
                    have = ", ".join(repr(k) for k in sorted(real_ladders(c))) or "none"
                    die(f"config: instance {inst} ladder '{lad}' is not defined (set \"ladder\" to one of the "
                        f"config's ladders: {have})")
                for t in c["ladders"][lad]:
                    if t not in d["x265_tiers"]:
                        die(f"config: ladder {lad} names unknown tier '{t}'")
                if is_4k_conf(inst, cfg):
                    die(TIERED_4K_MSG.format(inst=inst))
            if cfg.get("pack") is not None:
                pack_validate(d, inst, cfg)
                if cfg.get("pack") == "uhd" and not uhd_pack_fits(inst, cfg):
                    die(UHD_PACK_1080_MSG.format(inst=inst))
            if cfg["mode"] == "ladder" and (not isinstance(cfg.get("tiers"), list) or not cfg["tiers"]):
                die(f"config: instance {inst} (mode ladder) needs \"tiers\": a list of ladder tiers (data/tiers.json cartoon_tiers)")
            if cfg["mode"] == "addon" and not real_ladders(c):
                die(f"config: instance {inst} (mode addon) builds its language guards from a ladder: define \"ladders\"")
            if cfg["mode"] == "ladder":
                for t in cfg.get("tiers", []):
                    if t not in d["cartoon_tiers"]:
                        die(f"config: instance {inst} names unknown ladder tier '{t}' (data/tiers.json cartoon_tiers)")
            for k in ("features", "score_overrides", "delete_cfs"):
                if k in cfg and cfg[k] is None:
                    del cfg[k]
            if not isinstance(cfg.get("features", {}), dict):
                die(f'config: instance {inst} features must be an object, e.g. {{"file_marker": true}}')
            dcf = cfg.get("delete_cfs", [])
            if not isinstance(dcf, list) or not all(isinstance(k, str) and k for k in dcf):
                die(f"config: instance {inst} delete_cfs must be a list of format names")
            feats = cfg.get("features") or {}
            badf = set(feats) - KNOWN_FEATURES
            if badf:
                die(f"config: instance {inst} has unknown features {sorted(badf)}")
            if "file_marker" in feats and not isinstance(feats["file_marker"], bool):
                die(f"config: instance {inst} features.file_marker must be true or false (false: no file marker and "
                    "no x264 size rules)")
            for vc in cfg.get("verify_cases") or []:
                if not (isinstance(vc, dict) and isinstance(vc.get("title"), str) and vc["title"].strip()
                        and all(isinstance(vc.get(k, []), list) and all(isinstance(x, str) for x in vc.get(k, []))
                                for k in ("must", "not"))
                        and set(vc) <= {"title", "must", "not", "_why"}):
                    die(f"config: instance {inst} verify_cases entries are "
                        f"{{\"title\": ..., \"must\": [formats], \"not\": [formats]}}")
            if cfg.get("custom_formats") is not None:
                if cfg["mode"] not in ("tiered", "addon"):
                    die(f"config: instance {inst} custom_formats need a tiered or addon library (this tool writes no "
                        f"format to a {cfg['mode']} one)")
                cfe = custom_format_errors(cfg["custom_formats"])
                if cfe:
                    die(f"config: instance {inst} custom_formats: " + "; ".join(cfe[:5]))
            if cfg.get("custom_tiers") is not None:
                if cfg["mode"] != "tiered":
                    # fail closed, but say what to do (final review 1.0.9 L4): the page reads this line back
                    die(f"config: instance {inst} has ranks of your own (custom_tiers), which only a Managed (tiered) "
                        f"library can have, not this {cfg['mode']} one: remove them first (the Ladder, Your own ranks: Remove… on "
                        "each, then apply on Changes; or take custom_tiers out of the config), then change its type")
                cte = custom_tier_errors(cfg["custom_tiers"])
                if cte:
                    die(f"config: instance {inst} custom_tiers: " + "; ".join(cte[:5]))
            if not isinstance(cfg.get("uhd", False), bool):
                die(f"config: instance {inst} uhd must be true or false")
            if not isinstance(cfg.get("archived", False), bool):
                die(f"config: instance {inst} archived must be true or false")
            cap = cfg.get("lo_label_cap")
            if cap is not None and (isinstance(cap, bool) or not isinstance(cap, int) or
                                    not 1 <= cap <= LO_LABEL_CAP_MAX):
                die(f"config: instance {inst} lo_label_cap must be a whole number from 1 to {LO_LABEL_CAP_MAX} (how "
                    "many files relabel-lo labels a run that score Large x264 by size but are under lo_gbh)")
            url = cfg.get("url")
            if url not in (None, "") and not (isinstance(url, str) and re.match(r"^https?://[^\s/]", url, re.I)):
                die(f'config: instance {inst} url must start with http:// or https://, e.g. '
                    f'"http://192.168.1.10:{7878 if cfg.get("app") == "radarr" else 8989}"')
            sp = cfg.get("score_profiles", [])
            if not isinstance(sp, list) or not all(isinstance(k, str) and k.strip() for k in sp):
                die(f'config: instance {inst} score_profiles must be a list of quality profile names, e.g. '
                    f'["HD-1080p"]')
            keep = cfg.get("keep_formats", [])
            if not isinstance(keep, list) or not all(isinstance(k, str) and k for k in keep):
                die(f"config: instance {inst} keep_formats must be a list of format names")
            both = sorted(set(keep) & set(cfg.get("delete_cfs") or []))
            if both:
                die(f"config: instance {inst} lists {both} in both keep_formats and delete_cfs")
            zero = cfg.get("zero_formats", [])
            if not isinstance(zero, list) or not all(isinstance(k, str) and k for k in zero):
                die(f"config: instance {inst} zero_formats must be a list of format names")
            both = sorted(set(keep) & set(zero))
            if both:
                die(f"config: instance {inst} lists {both} in both keep_formats and zero_formats")
            both = sorted(set(zero) & set(cfg.get("delete_cfs") or []))
            if both:
                die(f"config: instance {inst} lists {both} in both zero_formats and delete_cfs: a format is either "
                    f"scored 0 and left in place, or deleted; list it in one")
            claim = cfg.get("claim_formats", [])
            if not isinstance(claim, list) or not all(isinstance(k, str) and k for k in claim):
                die(f"config: instance {inst} claim_formats must be a list of format names")
            both = sorted(set(claim) & (set(keep) | set(zero)))
            if both:
                die(f"config: instance {inst} lists {both} in claim_formats and in keep_formats or zero_formats: a format "
                    "is either Optimizearr's or yours")
            if not isinstance(feats.get("language_guards", True), bool):
                die(f"config: instance {inst} features.language_guards must be true or false")
            for v in feats.get("variants", []):
                if v not in d["variants"]:
                    die(f"config: instance {inst} names unknown variant '{v}'")
            for e in profile_conf_errors(inst, cfg):
                die(f"config: {e}")
            for e in score_override_errors(d, inst, cfg):
                die(f"config: {e}")
            lad_ = (c.get("ladders") or {}).get(cfg.get("ladder")) if cfg.get("mode") == "tiered" else None
            for e in rank_place_errors(d, inst, cfg, lad_ if isinstance(lad_, list) else []):
                die(f"config: {e}")
            for e in style_errors(d, inst, cfg, lad_ if isinstance(lad_, list) else []):
                die(f"config: {e}")
            STYLE_NAMES.update(styles_of(cfg))

    def library_moves(self, name):
        """{group: move} the owner made for library `name` only (empty when none), less the moves made for a library
        of that name on another server (library_move_inactive "moved": never picked up by a new library)"""
        mm = ((self.rank_moves or {}).get("libraries") or {}).get(name) or {}
        ic = (self.c.get("instances") or {}).get(name)
        if not any(isinstance(m, dict) and m.get("where") for m in mm.values()):
            return mm
        return collections.OrderedDict((g, m) for g, m in mm.items()
                                       if (library_move_inactive(name, m, ic) or ("",))[0] != "moved")

    def _library_moves_skipped(self):
        """{library: [(group, target, why)]}: the library moves that are not laid on. A library the config doesn't
        list, or one that isn't Managed (its ranks are never planned), uses none of its moves"""
        out = {}
        for lib, mm in ((self.rank_moves or {}).get("libraries") or {}).items():
            cfg = (self.c.get("instances") or {}).get(lib)
            if not isinstance(cfg, dict):
                out[lib] = [(g, m["to"], f"there is no library named {lib} in the config") for g, m in mm.items()]
            elif cfg.get("mode") != "tiered":
                out[lib] = [(g, m["to"], f"{lib} is not a Managed library, so its ranks are never planned")
                            for g, m in mm.items()]
            else:
                moved = [(g, m["to"], library_move_inactive(lib, m, cfg)[1]) for g, m in mm.items()
                         if (library_move_inactive(lib, m, cfg) or ("",))[0] == "moved"]
                sk = lay_rank_moves(self.d, self.library_moves(lib))[1] \
                    if isinstance(self.d, dict) and "x265_tiers" in self.d else []
                if moved or sk:
                    out[lib] = moved + sk
        return out

    def d_for(self, name):
        """the tier data library `name` uses: self.d with the owner's moves for that library laid on (self.d itself
        when it has none, or isn't a Managed library). Built once per tier data (a what-if copy has its own d). On a
        library's view (for_library) its own data, never laid on twice; another library's from the whole model"""
        base = getattr(self, "_lib_base", None)
        if base is not None:
            return self.d if name == self._lib_view else base.d_for(name)
        mm = self.library_moves(name)
        if not mm or (self.inst(name) or {}).get("mode") != "tiered" or not isinstance(self.d, dict) or \
                "x265_tiers" not in self.d:
            return self.d
        c = self._lib_d.get(name)
        if c is None or c[0] is not self.d:
            c = (self.d, lay_rank_moves(self.d, mm)[0])
            self._lib_d[name] = c
        return c[1]

    def for_library(self, name):
        """this model as library `name` sees it: a shallow copy whose d is d_for(name) (self when the same)"""
        base = getattr(self, "_lib_base", None)
        if base is not None:
            return self if name == self._lib_view else base.for_library(name)
        d = self.d_for(name)
        if d is self.d:
            return self
        m = copy.copy(self)
        m.d, m._lib_base, m._lib_view = d, self, name
        return m

    # -- convenience
    def rx(self, k):
        return self.d["regex"][k]

    @property
    def dec(self):
        return self.c.get("decisions") or {}

    def decision(self, k, field="enabled", default=False):
        v = self.dec.get(k)
        if isinstance(v, dict):
            return v.get(field, default)
        return default if v is None else v

    def inst(self, name):
        return self.c["instances"].get(name)

    def protected(self, name):
        cfg = self.inst(name)
        return cfg is None or cfg.get("mode") == "protect"

    def rename_ok(self, name):
        """may this instance's files be renamed? Every non-protected instance; a protected one only with "rename": true
        (its formats, profiles and scores stay read-only: only the naming setting and rename commands are allowed)"""
        cfg = self.inst(name)
        return cfg is not None and (not self.protected(name) or cfg.get("rename") is True)

    def relabel_map(self, name):
        return {k: v for k, v in ((self.inst(name) or {}).get("group_relabel") or {}).items() if not k.startswith("_")}

    def rename_default(self, name):
        """in the default rename scope (no --only / --all-instances): "primary" or "rename": true"""
        cfg = self.inst(name) or {}
        return self.rename_ok(name) and bool(cfg.get("primary") or cfg.get("rename"))

    def feat(self, name, f):
        return (self.inst(name) or {}).get("features", {}).get(f)

    def lo_label_cap(self, name):
        """1.1.0: the most files relabel-lo labels a run in library `name` that score Large x264 by size but are under
        lo_gbh: the library's lo_label_cap, else data/tiers.json's (50); never above LO_LABEL_CAP_MAX, never under 1"""
        v = (self.inst(name) or {}).get("lo_label_cap")
        if v is None:
            v = self.d.get("lo_label_cap", 50)
        if isinstance(v, bool) or not isinstance(v, int):
            return 50
        return max(1, min(v, LO_LABEL_CAP_MAX))

    def lang_code_re(self):
        return self.d["lang_code_tag_template"].format(codes=self.rx("lang_codes"))

    def ai_dub_re(self):
        """1.0.5: an AI dub or AI voice-over in any language (PL.Ai, GER.AI, AI.DUBBED, Doblaje IA, KI-Synchro): never
        the original audio, so a block whatever the arr parses the language as"""
        return self.d["ai_dub_template"].format(codes=self.rx("lang_codes"))

    def lang_named_re(self, template, app=None):
        """a template of data/tiers.json with its language words, release words and sound formats filled in. app: for
        lang_tag_template, which also takes what may stand between the two in that app's names (lang_tag_between)"""
        return template.format(between=self.d["lang_tag_between"][app] if app else "", **{k: self.rx(v) for k, v in (
            ("langs", "lang_words"), ("origs", "lang_dual_originals"), ("marks", "lang_marks"), ("tracks", "lang_mark_tracks"),
            ("sounds", "lang_mark_sounds"), ("track", "sound_track"), ("eng", "english_track"))})

    def dual3_re(self):
        return self.d["dual3_template"].format(l3=self.rx("lang3"))

    def tool_info(self):
        moves = self.moves_path if self.rank_moves is not None else None
        # the tier data in use is the shipped file plus the rank moves: its sha covers both (the sweep wakes on it)
        dsha = sha256_file(self.data_path)
        if moves:
            dsha = hashlib.sha256((dsha + sha256_file(moves)).encode()).hexdigest()
        return {"tool": TOOL_PATH, "version": VERSION, "sha": tool_sha256()[:16],
                "data": self.data_path, "data_version": self.d.get("version"), "data_sha": dsha[:16],
                "rank_moves": moves, "rank_moves_count": len(rank_moves_flat(self.rank_moves)),
                "config": self.config_path, "config_sha": sha256_file(self.config_path)[:16],
                "overlay": self.overlay_path if os.path.exists(self.overlay_path) else None}


