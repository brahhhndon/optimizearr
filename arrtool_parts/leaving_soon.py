# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= Leaving Soon (a Plex collection, then unmonitor)
# Titles that match the owner's leaving_soon rules go into a Plex collection ("Leaving Soon") for grace_days. After
# that, `plan` offers to unmonitor them in Radarr/Sonarr (op "unmonitor"), and `apply` writes it with its usual
# checks. NOTHING is deleted on any path: no file, no title, no collection. The collection writes follow
# python-plexapi's Collection (plexapi/collection.py): create = POST /library/collections?uri=&type=&title=&smart=0
# &sectionId=, add = PUT /library/collections/<id>/items?uri=, remove from the collection = DELETE
# /library/collections/<id>/items/<item id> (membership only: the item and its files stay). See docs/leaving-soon.md.
LEAVING_SOON_STATE = "leaving-soon-state.json"     # per instance: when each title entered the collection, and holds
LEAVING_SOON_REPORT = "leaving-soon.json"          # the last run (dry or apply) for the status page: no token, no URL
LEAVING_SOON_KEYS = {"enabled", "collection", "grace_days", "warn_days", "unmonitor", "libraries", "delete",
                     "efficient_first", "plex_promote"}
# more read-only rules per library (see "Leaving Soon: delete, Seerr clear, more rules" and "more rules (2)")
LS_RULE_LIB_KEYS = {"disk_tiers", "keep_tags", "skip_favorites", "skip_requested_days", "skip_requesters", "per_season",
                    "skip_watchlisted", "keep_until_requester_watched", "require_all_users_watched", "order_by",
                    "min_size_gb", "free_target_gb", "free_target_percent", "sonarr_status",
                    "keep_franchise_watched_days",
                    # build 5: an arr tag's own schedule, the newest episodes kept, whose favorites count, and a few
                    # fixed title properties (Maintainerr-style). Each only adds or removes candidates
                    "tag_schedules", "keep_latest_episodes", "favorites_users"}
# the fixed properties: each keeps a title out unless it matches (a fact that can't be read keeps it out)
LS_PROP_KEYS = ("rating_below", "rating_above", "rating_source", "genres_in", "genres_not_in", "labels_in",
                "labels_not_in", "resolution_in", "video_codec_in", "skip_in_playlists", "skip_in_collections")
LS_RULE_LIB_KEYS |= set(LS_PROP_KEYS)
LS_RATING_SOURCES = ("tmdb", "imdb", "trakt", "metacritic", "rottenTomatoes")     # Radarr's ratings; Sonarr has one
LS_RESOLUTIONS = ("2160p", "1440p", "1080p", "720p", "576p", "480p", "360p")
# video codecs as the arrs' MediaInfo and release names write them -> one name each
LS_CODECS = {"h264": "h264", "x264": "h264", "avc": "h264", "avc1": "h264", "hevc": "hevc", "h265": "hevc",
             "x265": "hevc", "av1": "av1", "vc1": "vc1", "vc-1": "vc1", "mpeg2": "mpeg2", "mpeg-2": "mpeg2",
             "mpeg2video": "mpeg2", "mpeg4": "mpeg4", "xvid": "mpeg4", "divx": "mpeg4", "vp9": "vp9"}
LS_PLAYLISTS_MAX = 500          # Plex playlists read for skip_in_playlists
LS_COLLECTIONS_MAX = 1000       # Plex collections read for skip_in_collections
LS_ORDER_BY = ("activity", "size", "gbh")
LS_SONARR_STATUS = ("any", "continuing", "ended")
LS_EFFICIENT_FIRST_DEFAULTS = {"enabled": False, "second_grace_days": 30}
LS_PROMOTE_KEYS = ("home", "shared_home", "recommended")
LS_PROMOTE_STATE = "leaving-soon-promote.json"     # per Plex section: the collection and the flags last sent
LS_WATCHLIST_PAGES = 200       # per Seerr user (20 titles a page)
LS_SEERR_USER_PAGES = 100      # 50 users a page
LEAVING_SOON_LIB_KEYS = {"section", "server", "watched_more_than_days", "never_played_added_more_than_days", "min_age_days",
                         "not_requested_within_days", "keep_requested_by", "exclude_played_within_days",
                         "max_per_run"} | LS_RULE_LIB_KEYS
LEAVING_SOON_DAYS = ("watched_more_than_days", "never_played_added_more_than_days", "min_age_days",
                     "not_requested_within_days", "exclude_played_within_days")
LEAVING_SOON_DEFAULTS = {"enabled": False, "collection": "Leaving Soon", "grace_days": 14, "warn_days": 3,
                         "unmonitor": True}
LS_SYNC_FRESH = 48 * 3600      # plan offers an unmonitor only while the last collection sync is this recent
LS_HOLD_DAYS = 30              # a title undone or taken out of the collection by hand stays out this long
LS_UNCONFIRMED = "add not confirmed"
LS_NEW_DAYS = 30               # watched_more_than_days: a movie's file or a new season came this recently -> stays out
LS_WATCHLIST_DAYS = 30         # a Seerr watchlist that had titles and now reads empty: kept as it was this long
LS_WATCHLIST_STATE = "leaving-soon-watchlists.json"     # hashes and counts only: no title, no user
LS_FORGET_DAYS = 60            # a title that left the collection is remembered this long (for the page)
LS_SEERR_PAGES = 200           # at most 20000 requests read
LS_MAX_PER_RUN = 20            # titles that enter a collection per run when a library sets no max_per_run
PLEX_LIBTYPE = {"movie": 1, "show": 2, "collection": 18}
_LS_PROMOTE_PATH = re.compile(r"^/hubs/sections/\d+/manage\Z")
_LS_WRITES = (("POST", re.compile(r"^/library/collections\Z")),
              ("PUT", re.compile(r"^/library/collections/\d+/items\Z")),
              ("DELETE", re.compile(r"^/library/collections/\d+/items/\d+\Z")),
              ("POST", _LS_PROMOTE_PATH))
LS_PROMOTE_PARAMS = {"metadataItemId", "promotedToRecommended", "promotedToOwnHome", "promotedToSharedHome"}
_LS_ITEM_URI = re.compile(r"^server://[A-Za-z0-9-]+/com\.plexapp\.plugins\.library/library/metadata/\d+\Z")


def _digits(v):
    """an int, or a string of digits (never a bool)"""
    return (isinstance(v, int) and not isinstance(v, bool) and v >= 0) or (isinstance(v, str) and v.isdigit())


def plex_put_refusal(path, params):
    """why a PlexClient.put isn't the exact shape plex-addedat or Refresh sends ("" = the shape): the edit carries
    exactly {type, id, addedAt.value, addedAt.locked} for one item; a refresh carries no parameters"""
    if path.endswith("/refresh"):
        return "a refresh takes no parameters" if params else ""
    if set(params) != {"type", "id", "addedAt.value", "addedAt.locked"}:
        return f"an addedAt edit carries type, id, addedAt.value and addedAt.locked only (got {sorted(params)})"
    if params["type"] not in set(PLEX_SEARCH_TYPE.values()) or not _digits(params["id"]) or \
            not _digits(params["addedAt.value"]) or params["addedAt.locked"] not in (0, 1):
        return "not one item's addedAt edit"
    return ""


def ls_plex_write_refusal(method, path, params, cols):
    """why a Leaving Soon collection write isn't the exact shape leaving-soon sends ("" = the shape). cols: the ids
    of the collections ls_find_collection found by the configured name; membership writes go only to those, one item
    per call. A new collection is regular (smart=0), made with one item. plex_promote's one call pins only such a
    collection to Home / Friends' Home / Recommended: exactly its id and the three 0/1 flags."""
    if method == "POST" and _LS_PROMOTE_PATH.match(path):
        if set(params) != LS_PROMOTE_PARAMS:
            return f"a promotion carries {', '.join(sorted(LS_PROMOTE_PARAMS))} only (got {sorted(params)})"
        if str(params["metadataItemId"]) not in cols:
            return "not the Leaving Soon collection"
        if any(params[k] not in (0, 1, "0", "1") for k in LS_PROMOTE_PARAMS - {"metadataItemId"}):
            return "the promoted flags are 0 or 1"
        return ""
    if method == "POST":
        if set(params) != {"uri", "type", "title", "smart", "sectionId"}:
            return f"a new collection carries uri, type, title, smart and sectionId only (got {sorted(params)})"
        if params["smart"] not in (0, "0") or params["type"] not in (1, 2) or not _digits(params["sectionId"]) or \
                not (isinstance(params["title"], str) and params["title"].strip()) or \
                not _LS_ITEM_URI.match(str(params["uri"])):
            return "not a regular collection made with one item"
        return ""
    cid = path.split("/")[3]
    if cid not in cols:
        return "not the Leaving Soon collection"
    if method == "PUT":
        if set(params) != {"uri"} or not _LS_ITEM_URI.match(str(params["uri"])):
            return "adds exactly one item (uri) per call"
        return ""
    return "a removal takes no parameters" if params else ""


def leaving_soon_conf_errors(c):
    """config problems in the leaving_soon block ([] when fine)"""
    ls = c.get("leaving_soon")
    if ls is None:
        return ls_feature_conf_errors(c)
    if not isinstance(ls, dict):
        return ['leaving_soon must be {"enabled": false, "libraries": {"radarr": {"section": "Movies", ...}}}']
    errs = ls_feature_conf_errors(c)
    bad = sorted(k for k in ls if not k.startswith("_") and k not in LEAVING_SOON_KEYS)
    if bad:
        errs.append(f"unknown leaving_soon key(s) {bad}")
    for k in ("enabled", "unmonitor"):
        if ls.get(k) is not None and not isinstance(ls[k], bool):
            errs.append(f"leaving_soon.{k} must be true or false")
    col = ls.get("collection")
    if col is not None and not (isinstance(col, str) and col.strip() and len(col) <= 100):
        errs.append("leaving_soon.collection is the Plex collection's name, e.g. \"Leaving Soon\"")
    v = ls.get("grace_days")
    if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < 1):
        errs.append("leaving_soon.grace_days must be a number of days, at least 1")
    v = ls.get("warn_days")
    if v is not None and not (_ls_days_ok(v, 0) or (isinstance(v, list) and 1 <= len(v) <= 6 and
                                                     all(_ls_days_ok(x, 0) for x in v))):
        errs.append("leaving_soon.warn_days is a number of days (at least 0), or a list of up to 6, e.g. [7, 3, 1]")
    errs += ls_top_conf_errors(ls)
    libs = ls.get("libraries")
    if libs is not None and not isinstance(libs, dict):
        errs.append('leaving_soon.libraries maps an instance to its rules, e.g. {"radarr": {"section": "Movies", '
                    '"watched_more_than_days": 365}}')
        libs = {}
    libs = {k: v for k, v in (libs or {}).items() if not k.startswith("_")}
    insts = c.get("instances") or {}
    if ls.get("enabled") is True:
        if not libs:
            errs.append("leaving_soon is enabled but lists no library")
        dflt = ls_default_server(c)
        for srv in sorted({str((v or {}).get("server") or dflt) for v in libs.values() if isinstance(v, dict)}):
            if srv in LS_SERVERS and not c.get(srv):
                errs.append(f"leaving_soon needs the {srv} block (its collection is in {LS_LABEL[srv]})"
                            + ("" if any(c.get(k) for k in LS_SERVERS) else
                               ": no media server is set up (plex, jellyfin or emby)") +
                            (": several media servers are set up, so name each library's server"
                             if srv == "plex" and sum(1 for k in MS_KINDS if c.get(k)) > 1 else ""))
    on = ls.get("enabled") is True
    for n, lib in libs.items():
        # while Leaving Soon is off, a library that isn't (or is no longer) an instance, or is protected, is only
        # skipped: copying the example and deleting the instance you don't have must not stop every command.
        # leaving_soon_conf leaves such a library out, so nothing reads it.
        if n not in insts:
            if on:
                errs.append(f"leaving_soon.libraries names {n!r}, not in the config's instances")
            continue
        if (insts[n] or {}).get("mode") == "protect":
            if on:
                errs.append(f"leaving_soon.libraries names {n!r}, a protected library: it is never written, so a "
                            "title could never leave it")
            continue
        if not isinstance(lib, dict):
            errs.append(f"leaving_soon.libraries.{n} must be an object of rules")
            continue
        bad = [k for k in lib if not k.startswith("_") and k not in LEAVING_SOON_LIB_KEYS]
        if bad:
            errs.append(f"unknown leaving_soon.libraries.{n} key(s) {sorted(bad)}")
        sec = lib.get("section")
        srv = lib.get("server")
        if srv is not None and srv not in LS_SERVERS:
            errs.append(f"leaving_soon.libraries.{n}.server is one of {', '.join(LS_SERVERS)} (default: plex, or "
                        "the only media server the config has)")
            srv = None
        if not ((isinstance(sec, str) and sec.strip()) or (isinstance(sec, int) and not isinstance(sec, bool))):
            errs.append(f"leaving_soon.libraries.{n}.section is the {srv or 'plex'} library's name or id (it must "
                        f"also be in {srv or 'plex'}.sections)")
        for k in LEAVING_SOON_DAYS:
            v = lib.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
                errs.append(f"leaving_soon.libraries.{n}.{k} must be a number of days above 0")
        if lib.get("watched_more_than_days") is None and lib.get("never_played_added_more_than_days") is None \
                and not lib.get("tag_schedules"):
            errs.append(f"leaving_soon.libraries.{n} needs a rule: watched_more_than_days, "
                        "never_played_added_more_than_days and/or tag_schedules")
        kb = lib.get("keep_requested_by")
        if kb is not None and not (isinstance(kb, list) and all(isinstance(x, str) and x.strip() for x in kb)):
            errs.append(f"leaving_soon.libraries.{n}.keep_requested_by is a list of Seerr user names")
        mx = lib.get("max_per_run")
        if mx is not None and (isinstance(mx, bool) or not isinstance(mx, int) or mx < 1):
            errs.append(f"leaving_soon.libraries.{n}.max_per_run must be a whole number, at least 1")
        if on and (lib.get("not_requested_within_days") or kb) and not c.get("seerr"):
            errs.append(f"leaving_soon.libraries.{n} has Seerr rules but the config has no seerr block")
    return errs


def _ls_days_ok(v, lo, strict=False):
    """a number of days: not a bool, at least lo (above lo when strict)"""
    return not isinstance(v, bool) and isinstance(v, (int, float)) and (v > lo if strict else v >= lo)


def ls_top_conf_errors(ls):
    """leaving_soon.efficient_first and leaving_soon.plex_promote"""
    errs = []
    ef = ls.get("efficient_first")
    if ef is not None:
        if not isinstance(ef, dict):
            errs.append('leaving_soon.efficient_first must be {"enabled": false, "second_grace_days": 30}')
        else:
            bad = sorted(k for k in ef if not str(k).startswith("_") and k not in LS_EFFICIENT_FIRST_DEFAULTS)
            if bad:
                errs.append(f"unknown leaving_soon.efficient_first key(s) {bad}")
            if ef.get("enabled") is not None and not isinstance(ef["enabled"], bool):
                errs.append("leaving_soon.efficient_first.enabled must be true or false")
            v = ef.get("second_grace_days")
            if v is not None and not _ls_days_ok(v, 1):
                errs.append("leaving_soon.efficient_first.second_grace_days must be a number of days, at least 1")
    pp = ls.get("plex_promote")
    if pp is not None:
        if not isinstance(pp, dict):
            errs.append('leaving_soon.plex_promote must be {"home": false, "shared_home": false, "recommended": false}')
        else:
            bad = sorted(k for k in pp if not str(k).startswith("_") and k not in LS_PROMOTE_KEYS)
            if bad:
                errs.append(f"unknown leaving_soon.plex_promote key(s) {bad}")
            for k in LS_PROMOTE_KEYS:
                if pp.get(k) is not None and not isinstance(pp[k], bool):
                    errs.append(f"leaving_soon.plex_promote.{k} must be true or false")
    return errs


def ls_efficient_first(conf):
    """leaving_soon.efficient_first merged over its defaults (off; 30 more days)"""
    ef = conf.get("efficient_first") if isinstance(conf.get("efficient_first"), dict) else {}
    out = dict(LS_EFFICIENT_FIRST_DEFAULTS, **{k: v for k, v in ef.items() if k in LS_EFFICIENT_FIRST_DEFAULTS
                                               and v is not None})
    out["enabled"] = out["enabled"] is True
    return out


def ls_grace_secs(conf):
    """from entering the collection to the final deadline (plan's unmonitor, the delete): grace_days, plus
    efficient_first.second_grace_days when efficient_first is on. Never shorter than grace_days."""
    g = float(conf["grace_days"]) * 86400
    ef = ls_efficient_first(conf)
    return g + (float(ef["second_grace_days"]) * 86400 if ef["enabled"] else 0)


def ls_warn_list(conf):
    """warn_days as seconds before the deadline, longest first ([] when 0)"""
    v = conf.get("warn_days")
    vals = v if isinstance(v, list) else [v]
    return sorted({float(x) * 86400 for x in vals if _ls_days_ok(x, 0, strict=True)}, reverse=True)


def ls_promote_flags(conf):
    """plex_promote as the three 0/1 flags Plex takes: (recommended, own home, shared home)"""
    pp = conf.get("plex_promote") if isinstance(conf.get("plex_promote"), dict) else {}
    return (int(pp.get("recommended") is True), int(pp.get("home") is True), int(pp.get("shared_home") is True))


def leaving_soon_conf(model):
    raw = model.c.get("leaving_soon")       # a refused config may still be shown: a non-object reads as none
    ls = {k: v for k, v in (raw if isinstance(raw, dict) else {}).items() if not k.startswith("_")}
    out = dict(LEAVING_SOON_DEFAULTS, **{k: v for k, v in ls.items() if v is not None})
    insts = model.c.get("instances") or {}
    # a library that isn't an instance, or is protected, is refused by the config check while Leaving Soon is on;
    # while it is off the check only skips it, so leave it out here and nothing reads it
    on = ls.get("enabled") is True
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    insts = insts if isinstance(insts, dict) else {}
    out["libraries"] = {k: ls_lib_aliases(dict(v)) for k, v in libs.items()
                        if not k.startswith("_") and isinstance(v, dict) and k in insts
                        and (on or (insts[k] or {}).get("mode") != "protect")}
    out["delete"] = ls_delete_conf(ls.get("delete"))
    out["default_server"] = ls_default_server(model.c)
    return out


def ls_default_server(c):
    """the media server a Leaving Soon library without its own "server" uses: Plex when the config has it, else the
    only Jellyfin or Emby there is (with both and no Plex each library names its own; plex is then said missing)"""
    c = c if isinstance(c, dict) else {}
    if isinstance(c.get("plex"), dict):
        return "plex"
    ms = [k for k in MS_KINDS if isinstance(c.get(k), dict)]
    return ms[0] if len(ms) == 1 else "plex"


def ls_lib_server(c, lib):
    """one leaving_soon.libraries entry's media server: its own "server", else ls_default_server"""
    return str((lib if isinstance(lib, dict) else {}).get("server") or ls_default_server(c))


def leaving_soon_rules_hash(conf, name):
    """a hold (undo, or taken out by hand) lasts until this library's rules change, or LS_HOLD_DAYS. The media server
    counts as a rule: the library's server as it resolves (its own "server", else the default), so a library that moves
    to another server starts afresh, and writing down the server it already used changes nothing. Plex is left out
    of the hash, as before servers could be named, so holds made then still count"""
    lib = conf["libraries"].get(name)
    if isinstance(lib, dict):
        srv = str(lib.get("server") or conf.get("default_server") or "plex")
        lib = {k: v for k, v in lib.items() if k != "server"}
        if srv != "plex":
            lib["server"] = srv
    return stable_hash({"lib": lib, "collection": conf["collection"]})


def ls_key(app, it):
    """the state's key for an arr title: its external id (an arr id can be reused after a delete)"""
    if app == "radarr":
        return f"tmdb:{it['tmdbId']}" if it.get("tmdbId") else None
    return f"tvdb:{it['tvdbId']}" if it.get("tvdbId") else None


def read_ls_state(model, lenient=False):
    """Leaving Soon's state. An unreadable file stops every run that uses it (read_owner_state): taken as empty, a
    run would drop the owner's Keep holds, restart every grace period and write that back over the file."""
    d = read_owner_state(state_path(model, LEAVING_SOON_STATE), "Leaving Soon's titles and Keep holds", lenient) or {}
    if not isinstance(d.get("instances"), dict):
        d["instances"] = {}
    for n, v in list(d["instances"].items()):
        if not isinstance(v, dict):
            d["instances"][n] = v = {}
        for k in ("entries", "held"):
            if not isinstance(v.get(k), dict):
                v[k] = {}
    if isinstance(model.c.get("leaving_soon"), dict):
        # a grace period made longer since a title entered counts for it too; one made shorter never does
        grace = ls_grace_secs(leaving_soon_conf(model))
        for v in d["instances"].values():
            for e in v["entries"].values():
                if isinstance(e, dict) and _ts(e.get("entered")) and _ts(e.get("deadline")):
                    e["deadline"] = max(e["deadline"], int(e["entered"] + grace))
    return d


def ls_hold_over(h, now_ts):
    """whether a hold has ended: marked so by an earlier run, and not by one whose clock ran ahead of now"""
    return bool(_ts((h or {}).get("over"))) and h["over"] <= now_ts


def ls_forgotten(e, now_ts):
    """whether an entry is dropped from the state: LS_FORGET_DAYS after it left the collection. One that Leaving Soon
    unmonitored stays listed (Past the grace period) while its files exist (1.3.0): its days count from gone_at (ls_note_gone)"""
    if e.get("status") == "in":
        return False
    since = e.get("gone_at") if e.get("status") == "unmonitored" and not e.get("deleted_at") else e.get("left_at")
    return now_ts - (_ts(since) or now_ts) >= LS_FORGET_DAYS * 86400


def ls_came_back(state, snap):
    """1.3.0 (I4-5): the titles Leaving Soon deleted whole (its state keeps one LS_FORGET_DAYS days) that the last library
    audit saw in the same library again, by a file that came in after the delete -> {"deleted": how many, "back":
    [{"instance", "title", "year", "days": after how many}], "unsure": those no audit could look for since}. "Back", never
    "missed": a restore or an import list looks the same"""
    out = {"deleted": 0, "back": [], "unsure": 0}
    libs = (snap or {}).get("instances") if isinstance(snap, dict) else None
    try:
        at = datetime.datetime.fromisoformat(snap["at"]).timestamp()
    except (KeyError, TypeError, ValueError):
        at = None
    for n, v in ((state or {}).get("instances") or {}).items() if isinstance((state or {}).get("instances"), dict) else []:
        gone = {k: e for k, e in ((v or {}).get("entries") or {}).items() if isinstance(e, dict) and e.get("deleted") == "title"
                and _ts(e.get("deleted_at"))} if isinstance(v, dict) and isinstance(v.get("entries"), dict) else {}
        if not gone:
            continue
        out["deleted"] += len(gone)
        lib, came = libs.get(n) if isinstance(libs, dict) else None, {}
        for f in (lib.get("files") or []) if isinstance(lib, dict) else []:
            for k in (f"tmdb:{f.get('tmdbId')}", f"tvdb:{f.get('tvdbId')}"):
                ts = _iso_ts(f.get("added")) if k in gone else None
                if ts and ts > gone[k]["deleted_at"]:
                    came[k] = min(ts, came.get(k, ts))
        for k, e in gone.items():
            if k in came:
                out["back"].append({"instance": n, "title": str(e.get("title") or "?")[:200], "year": e.get("year"),
                                    "days": int((came[k] - e["deleted_at"]) // 86400)})
            elif not isinstance(lib, dict) or not at or at <= e["deleted_at"]:
                out["unsure"] += 1
    out["back"].sort(key=lambda r: (r["days"], r["title"]))
    return out


def ls_note_gone(app, entries, items, now_ts):
    """the unmonitored entries whose files are gone, or that somebody monitors again: gone_at, when that was first seen"""
    for k, e in entries.items():
        if e.get("status") != "unmonitored" or e.get("deleted_at"):
            continue
        it = items.get(k)
        if it and _has_copy(app, it) and not (ls_monitored_seasons(it, e.get("unmonitored_seasons") or e["seasons"]) if "seasons" in e
                                              else it.get("monitored")):
            e.pop("gone_at", None)
        else:
            e.setdefault("gone_at", int(now_ts))


def write_ls_state(model, updates, now_ts=None):
    """merged per instance: a run limited by --only (or a plan's apply) rewrites only its own instances. Titles that
    left the collection are forgotten after LS_FORGET_DAYS (ls_forgotten), holds after LS_HOLD_DAYS. A hold that ends is first only
    marked (1.2.11, W3-3): it counts for nobody from then on, but a clock that ran ahead can be put right"""
    now_ts = now_ts or time.time()
    st = read_ls_state(model)
    for n, v in updates.items():
        v = dict(v)
        v["entries"] = {k: e for k, e in (v.get("entries") or {}).items() if not ls_forgotten(e, now_ts)}
        held = {}
        for k, h in (v.get("held") or {}).items():
            h = dict(h or {})
            if h.get("keep") or now_ts - (_ts(h.get("at")) or 0) < LS_HOLD_DAYS * 86400:
                h.pop("over", None)
            elif not ls_hold_over(h, now_ts):
                h["over"] = int(now_ts)
            elif now_ts - h["over"] >= LS_HOLD_DAYS * 86400:
                continue
            held[k] = h
        v["held"] = held
        st["instances"][n] = v
    write_json_atomic(state_path(model, LEAVING_SOON_STATE), st, indent=1)
    return st


SEERR_TAKE = 100


def _seerr_page(sc, skip):
    """one page of /api/v1/request, newest first -> (reply, rows). A reply that isn't {"results": [...]} (a login
    page, a proxy's answer, another app's shape) raises instead of reading as "no requests"."""
    d = sc.get("/api/v1/request", take=SEERR_TAKE, skip=skip, filter="all", sort="added")
    rows = d.get("results") if isinstance(d, dict) else None
    if not isinstance(d, dict) or not isinstance(rows, list):
        raise RuntimeError("Seerr: /api/v1/request did not answer with a list of requests")
    return d, rows


def _seerr_last_page(d, rows, skip):
    """skip already counts rows. With pageInfo.results, read until it is reached (an empty page before that raises);
    without it (a proxy or a fork that drops it), a full page means there may be more, so keep reading"""
    total = (d.get("pageInfo") or {}).get("results") if isinstance(d.get("pageInfo"), dict) else None
    if not rows:
        if isinstance(total, int) and not isinstance(total, bool) and skip < total:
            raise RuntimeError(f"Seerr: its requests stopped at {skip} of {total}; not all read")
        return True
    if isinstance(total, int) and not isinstance(total, bool):
        return skip >= total
    return len(rows) < SEERR_TAKE


def ls_seerr_index(sc, max_pages=LS_SEERR_PAGES):
    """every Seerr request -> {("movie", tmdb) | ("tvdb", id) | ("tv", tmdb): {"last": epoch, "by": {names}}}.
    Names are lowercased display name, user name, Plex user name, Jellyfin user name (Jellyseerr) and email, for
    keep_requested_by and keep_until_requester_watched."""
    out, skip = {}, 0
    for _ in range(max_pages):
        d, rows = _seerr_page(sc, skip)
        for r in rows:
            if not isinstance(r, dict):
                raise RuntimeError("Seerr: a request that isn't an object; not all read")
            media = r.get("media") or {}
            kind = r.get("type") or media.get("mediaType")
            u = r.get("requestedBy") or {}
            names = {str(u.get(k)).strip().lower() for k in ("displayName", "username", "plexUsername",
                                                             "jellyfinUsername", "email") if u.get(k)}
            ts = _iso_ts(r.get("createdAt")) or 0
            keys = [("movie", media.get("tmdbId"))] if kind == "movie" else \
                [("tvdb", media.get("tvdbId")), ("tv", media.get("tmdbId"))]
            for k in keys:
                if not k[1]:
                    continue
                e = out.setdefault((k[0], int(k[1])), {"last": 0, "by": set()})
                e["last"] = max(e["last"], int(ts))
                e["by"] |= names
        skip += len(rows)
        if _seerr_last_page(d, rows, skip):
            return out
    raise RuntimeError(f"Seerr: more than {max_pages * SEERR_TAKE} requests; not all read")


def _ls_seerr(seerr, app, it):
    if not seerr:
        return None
    if app == "radarr":
        return seerr.get(("movie", int(it["tmdbId"]))) if it.get("tmdbId") else None
    a = seerr.get(("tvdb", int(it["tvdbId"]))) if it.get("tvdbId") else None
    b = seerr.get(("tv", int(it["tmdbId"]))) if it.get("tmdbId") else None
    if a and b:
        return {"last": max(a["last"], b["last"]), "by": a["by"] | b["by"]}
    return a or b


def ls_saved_since(e, d, now_ts=None, grace=0):
    """why an entry leaves although it still matches the rules ('' when it doesn't): someone played it, or requested it in
    Seerr, after it entered (1.3.0, F13-2). d: its candidate row; "asked" is None without a request, 0 for one with no date.
    now_ts, grace: 1.3.1 (state-2): an entry date later than now was written by a clock that ran ahead, and nobody knows the
    real one. So a play or a request since the last run that looked ("ahead"), at most one grace period back, keeps it too"""
    at = _ts(e.get("entered"))
    if now_ts and at and (at > now_ts or e.get("ahead")):
        seen = _ts(e.get("ahead")) or 0
        since = max(seen if seen <= now_ts else 0, now_ts - grace)
        for x, w in ((d.get("last"), "played"), (d.get("asked"), "requested in Seerr")):
            if x and since < x <= min(at, now_ts):
                return f"{w} recently, and its entry date is from a clock that ran ahead"
    if at and d.get("last") and d["last"] > at:
        return "played since it entered Leaving Soon"
    if d.get("asked") == 0:
        return "requested in Seerr, date unknown"
    return "requested in Seerr since it entered Leaving Soon" if at and d.get("asked") and d["asked"] > at else ""


def ls_jumped(e, inst, now_ts, grace):
    """1.3.1 (state-3): did an entry's whole grace period pass between two runs? A server that started with an old date and got
    the right one later looks like that, and so does a job that was off: in both nobody was warned. It gets new days, once
    ("jumped"), and until a run gave it those nothing of it is deleted. inst: the library's state as the last run left it"""
    last, end = _ts(inst.get("ran_at")) or _ts(inst.get("synced_at")) or _ts(e.get("entered")), _ts(e.get("deadline"))
    return bool(last and end and not e.get("jumped") and last < end <= now_ts and now_ts - last >= max(grace, LS_SYNC_FRESH))


def ls_note_jumped(e, inst, now_ts, grace):
    """ls_jumped for the sync, which writes down that the entry gets its new days -> bool"""
    j = e.get("jumped")
    if isinstance(j, dict) and (_ts(j.get("at")) or 0) > now_ts + LS_SYNC_FRESH:
        # given by a clock that ran ahead: the date it had, but never less than a whole grace period from now
        e.pop("jumped")
        e["deadline"] = max(_ts(j.get("deadline")) or 0, int(now_ts + grace))
    jumped = ls_jumped(e, inst, now_ts, grace)
    if jumped:
        e["jumped"] = {"at": int(now_ts), "deadline": e["deadline"]}
    return jumped


def ls_jumped_words(n):
    """what the run says about n titles that got new days (ls_note_jumped)"""
    return (f"The whole grace period of {plural_n(n, 'title')} passed since the last run: the job was off, or the server's clock "
            f"was wrong. {'It gets' if n == 1 else 'They get'} new days, once.")


def ls_drop_undated(c, entries, there, mine):
    """1.3.1 (state-5): a request with no date takes a title out (ls_saved_since), so with one it doesn't enter either. One in
    the collection that isn't this tool's (there: the ids in it, without another library's) stays a candidate: the sync
    notes it as the owner's"""
    for k in [k for k, r in c["cands"].items() if r.get("asked") == 0 and (entries.get(k) or {}).get("status") not in ("in", "owner")]:
        rk = c["cands"][k]["rk"]
        if rk not in there or mine.get(k, ())[1:] == ("add", rk):
            c["cands"].pop(k)
            c["why"][k] = "requested in Seerr, date unknown"


def ls_rk_in(c, k, e, members):
    """the id by which entry k of a library is in the collection, or None. By the id its media server gives the title now; the one
    saved when it entered counts only for a title that isn't listed, and never once another title has that id (1.3.1)"""
    row = (c.get("plex") or {}).get(k) or {}
    cur = row.get("rk")
    if not cur and e.get("rk") and not any(e["rk"] in (x.get("rks") or [x.get("rk")]) for j, x in (c.get("plex") or {}).items() if j != k):
        cur = e["rk"]
    return cur if cur and cur in members else None


def ls_plex_section(pc, sec):
    """-> {state key: {"rk", "title", "last" (lastViewedAt), "added"}} for the section's movies or shows"""
    if isinstance(pc, MediaServerClient):
        return ms_ls_section(pc, sec)
    out, none, movie = {}, 0, sec["type"] == "movie"

    def done():
        pc.no_ids = dict(getattr(pc, "no_ids", None) or {}, **{sec["key"]: (
            sec.get("title"), "movie(s) with no tmdb id" if movie else "series with no tvdb id", none)})
        return out
    if movie:
        for m in pc.paged(f"/library/sections/{sec['key']}/all", type=1, includeGuids=1):
            none += not any(k.startswith("tmdb:") for k in plex_movie_keys(m))
            for k in plex_movie_keys(m):
                if k.startswith("tmdb:"):
                    _ls_put(out, k, {"rk": str(m.get("ratingKey")), "title": m.get("title"),
                                     "played": plex_was_played(m), "last": _ts(m.get("lastViewedAt")), "added": _ts(m.get("addedAt"))})
        return done()
    for s in pc.paged(f"/library/sections/{sec['key']}/all", type=2, includeGuids=1):
        tv = plex_show_tvdb(s)
        none += not tv
        if tv:
            _ls_put(out, f"tvdb:{tv}", {"rk": str(s.get("ratingKey")), "title": s.get("title"),
                                        "played": plex_was_played(s), "last": _ts(s.get("lastViewedAt")), "added": _ts(s.get("addedAt"))})
    return done()


def ms_was_played(ud):
    """does a user's UserData say the item was played or started? A date or a position without a count is one too: another
    version's play, or state a sync tool brought in"""
    return bool(ud.get("Played") or ud.get("PlayCount") or _ms_ts(ud.get("LastPlayedDate")) or
                _int0(ud.get("PlaybackPositionTicks")) > 0)


def plex_was_played(m):
    """does Plex say this item (a movie, show or season) was played or started, dated or not?"""
    return bool(_ts(m.get("lastViewedAt")) or any(_int0(m.get(k)) > 0 for k in ("viewCount", "viewedLeafCount",
                                                                                "viewOffset")))


def _ls_put(out, k, row):
    """one media-server item under its provider key. Two items under one key (two series sharing a tvdb id) make the
    key ambiguous: {"ambiguous": N, "rks": [...], "rows": [each item's own row]}, never one of them picked"""
    prev = out.get(k)
    if prev is None:
        out[k] = row
        return
    rks = list(prev.get("rks") or [prev.get("rk")])
    if row["rk"] not in rks:
        rks.append(row["rk"])
    out[k] = {"ambiguous": len(rks), "rks": rks, "rows": (prev.get("rows") or [prev]) + [row]} if len(rks) > 1 else prev


def ls_find_collection(pc, sec, title):
    """-> {"rk", "smart", "members": {item rk}} or None. Collections are listed with libtype collection (18), as
    python-plexapi's LibrarySection.collections() searches them; members are /library/collections/<id>/children."""
    if isinstance(pc, MediaServerClient):
        return ms_find_collection(pc, title)
    path = f"/library/sections/{sec['key']}/all"
    rows = [x for x in plex_rows(pc.get(path, type=PLEX_LIBTYPE["collection"]), path, "Directory") if
            str(x.get("title") or "").strip().lower() == title.strip().lower()]
    if not rows:
        return None
    if len(rows) > 1:
        raise Abort(f"Plex library {sec['title']!r} has {len(rows)} collections named {title!r}: rename the extra "
                    "one(s) in Plex (this tool won't pick one)")
    c = rows[0]
    rk = str(c.get("ratingKey") or "")
    if not rk.isdigit():
        raise RuntimeError(f"Plex collection {title!r} has no usable id")
    smart = str(c.get("smart") or "0") in ("1", "true", "True")
    cols = getattr(pc, "_ls_cols", None)
    if cols is not None and not smart:
        cols.add(rk)                    # PlexClient.write takes membership writes for this collection only
    members = set() if smart else {str(m.get("ratingKey")) for m in pc.paged(f"/library/collections/{rk}/children")}
    return {"rk": rk, "smart": smart, "members": members}


def ls_judge(model, name, app, it, profiles, lib, plex, watch, seerr, now_ts, window, extra=None):
    """_ls_judge_own, then the other media servers' plays (extra["others"], ls_other_plays): asked only of a title that is a
    candidate already, so a play there can keep a title and never pick one. A series kept by season: it counts for each season.
    Plex's rows take Tautulli's play of the item itself too: its title there and the arr's can differ"""
    args = (model, name, app, it, profiles, lib, plex, watch, seerr, now_ts, window)
    got = _ls_judge_own(*args, extra)
    rows = [(srv, r) for srv, d in ((extra or {}).get("others") or {}).items() for r in d.get(ls_key(app, it)) or []] if got[0] else []
    if not rows:
        return got
    tr = extra.get("_trace")
    own = extra.get("own_server")              # its own server's other libraries (ls_same_server_plays)
    dark = next((srv for srv, r in rows if r.get("unread") or r.get("undated") or r.get("played") and not r.get("last")), None)
    last, srv = max((max(r.get("last") or 0, ((watch or {}).get(_plex_key(r.get("rk"))) or {}).get("last") or 0
                         if srv == "plex" else 0), srv) for srv, r in rows)
    if dark:
        why = f"another library on {LS_LABEL[dark]} has it too and can't say when it was last played" if dark == own else \
            f"{LS_LABEL[dark]} has it too and can't say when it was last played"
    elif not last:
        return got
    else:
        again = _ls_judge_own(*args, dict(extra, last_now=max(last, extra.get("last_now") or 0), _trace=None))
        if again[0]:
            return again
        why = f"last played {(now_ts - last) / 86400:.0f} d ago in another library on {LS_LABEL[srv]}" if srv == own else \
            f"last played {(now_ts - last) / 86400:.0f} d ago on {LS_LABEL[srv]}"
    if tr is not None:
        tr.append(("other media servers", False, why))
    return False, why, None


def _ls_judge_own(model, name, app, it, profiles, lib, plex, watch, seerr, now_ts, window, extra=None):
    """-> (True, reason, sort key) when a title is a candidate, else (False, why, None). Every exclusion is checked
    before a rule matches: Keep, not monitored, no file, not in the Plex section, too new, played recently, requested
    recently or by a kept user, on a watchlist, not yet watched by its requester or by every listed user, the Sonarr
    status, a franchise sibling played recently, under min_size_gb. extra (ls_compute_extra): the arr keep tags, the
    media server's favorites, per-season judging, the watchlists and per-user plays and, for Leaving Soon's delete,
    ignore_monitored. extra["_trace"] (a list, leaving-soon --title): each check as (check, passed, detail)."""
    extra = extra if extra is not None else {}
    tr = extra.get("_trace")

    def note(check, ok, detail=""):
        if tr is not None:
            tr.append((check, ok, detail))

    def stop(check, why):
        note(check, False, why)
        return False, why, None
    key = ls_key(app, it)
    if not key:
        return stop("ids", "no tmdb/tvdb id")
    if not it.get("monitored") and not extra.get("ignore_monitored"):
        return stop("monitored", "not monitored")
    note("monitored", True, "monitored" if it.get("monitored") else "not monitored (judged as if it were)")
    if not _has_copy(app, it):
        return stop("file", "no file")
    note("file", True, "has a file")
    if _overlay_variant(model, name, app, it, any_keep=True) == "Keep" or variant_of(profiles.get(it.get("qualityProfileId")) or "") == "Keep":
        return stop("Keep", "in Keep")
    note("Keep", True, "not in Keep")
    tagged = ls_keep_tagged(it, extra)
    if tagged is None:
        return stop("keep tags", "it has a tag Radarr/Sonarr gives no name for, so a keep tag can't be ruled out")
    if tagged:
        return stop("keep tags", f"tagged {tagged} in Radarr/Sonarr")
    note("keep tags", True, "no keep tag")
    p = plex.get(key)
    if not p:
        return stop("media server", "not in the media server's library")
    if p.get("ambiguous"):
        return stop("media server", f"ambiguous: {p['ambiguous']} items share this id")
    if p.get("unread"):
        return stop("last play", "the media server's users' lists don't hold it, so its plays aren't known")
    note("media server", True, "in the library")
    if p.get("rk") in (extra.get("favorites") or ()):
        return stop("favorites", "a user's favorite")
    per_season = bool(extra.get("season_data")) and app == "sonarr"
    days = lambda ts: (now_ts - ts) / 86400                    # noqa: E731
    added = _iso_ts(it.get("added")) or p.get("added")
    if not added:
        return stop("added", "date added unknown")
    if lib.get("min_age_days") and days(added) < lib["min_age_days"] and not per_season:
        return stop("min_age_days", f"added {days(added):.0f} d ago (min_age_days {lib['min_age_days']:g})")
    note("added", True, f"added {days(added):.0f} d ago")
    w = _watch_lookup(watch, app, it.get("title"), it.get("year"), p.get("rk") if extra.get("plex") else None) \
        if watch else None
    if per_season:
        # the media server's show-level play is replaced by each season's own; Tautulli (whole show) still counts
        p = dict(p, last=None, played=False)
    # last_now: Leaving Soon's delete read the title's plays once more, right before it
    named = (w or {}).get("named")
    last = max([x for x in ((w or {}).get("last"), p.get("last"), extra.get("last_now")) if x] or [0]) or None
    if not last and p.get("played"):
        # the server says it was played but keeps no date: never "never played", and no age to judge it by
        return stop("last play", "played, date unknown")
    note("last play", True, f"last played {days(last):.0f} d ago" if last else f"not played in {window:g} d of history")
    ex = lib.get("exclude_played_within_days")
    if ex and last and days(last) < ex:
        return stop("exclude_played_within_days", f"played {days(last):.0f} d ago")
    rq = _ls_seerr(seerr, app, it)
    keep_by = {x.strip().lower() for x in lib.get("keep_requested_by") or []}
    if rq and keep_by & rq["by"]:
        return stop("keep_requested_by", "requested by someone whose requests stay")
    nr = lib.get("not_requested_within_days")
    if nr and rq and not rq["last"]:
        return stop("not_requested_within_days", "requested in Seerr, date unknown")
    if nr and rq and days(rq["last"]) < nr:
        return stop("not_requested_within_days", f"requested in Seerr {days(rq['last']):.0f} d ago")
    if lib.get("keep_until_requester_watched") or lib.get("require_all_users_watched") is not None or \
            lib.get("skip_watchlisted") or lib.get("sonarr_status") not in (None, "any") or \
            lib.get("keep_franchise_watched_days") or lib.get("min_size_gb"):
        why = ls_more_refusal(app, it, lib, rq, extra, now_ts)
        if why:
            return stop(why[0], why[1])
        note("more rules", True, "watchlist, per-user, status, franchise and size rules pass")
    if any(lib.get(k) is not None for k in LS_PROP_KEYS):
        why = ls_prop_refusal(app, it, p, lib, extra)
        if why:
            return stop(why[0], why[1])
        note("properties", True, "rating, genre, label, resolution, codec, playlist and collection rules pass")
    rules = extra.setdefault("_rule", {}) if isinstance(extra, dict) else {}
    if per_season:
        ok, why, sort = ls_judge_seasons(it, lib, extra, p, last, now_ts, window, named)
        note("rule (per season)", ok, why)
        return ok, why, sort
    if isinstance(extra.get("_last"), dict):
        extra["_last"][key] = last              # Leaving Soon's delete: "not played since it entered"

    # when its files first came, never before it was added (a title can wait for a file for years); asked only of a
    # title a rule matches, since it can take a read of the arr's history
    came = lambda need, **kw: max(added, (extra["file_came"](it, now_ts - need * 86400, **kw)            # noqa: E731
                                          if extra.get("file_came") else 0) or 0)
    wm, npd, mn = (lib.get(k) for k in ("watched_more_than_days", "never_played_added_more_than_days", "min_age_days"))
    ts, hit, why = ls_tag_schedule(it, lib, extra), None, ""
    try:
        # unfinished (Jellyfin/Emby): started, never watched to the end. That play protects a title; it isn't "watched".
        # Nor is a play only its Plex item has in Tautulli (_watch_lookup): it can be another title's
        if wm and last and days(last) > wm and not (named or p.get("last")):
            why = (f"last played {days(last):.0f} d ago under another name in Tautulli, which keeps it but doesn't "
                   "count for watched_more_than_days")
        elif wm and last and days(last) > wm and not (p.get("unfinished") and not named):
            hit = ("watched_more_than_days", f"{wm:g}", f"last played {days(last):.0f} d ago (rule: over {wm:g} d)", last)
            t = came(LS_NEW_DAYS, season="new")
            if t > added and days(t) < LS_NEW_DAYS:       # something new to watch: it gets its days first
                hit, why = None, (f"last played {days(last):.0f} d ago, but "
                                  f"{'its file' if app == 'radarr' else 'a new season'} came {days(t):.0f} d ago "
                                  f"(stays out for {LS_NEW_DAYS} d)")
        if not hit and npd and not last and days(added) > npd:
            why = ls_history_short(extra, npd, now_ts)
            t = 0 if why else came(npd)
            if t and days(t) > npd:
                hit = ("never_played_added_more_than_days", f"{npd:g}", f"not played in {window:g} d of history, added "
                       f"{days(t):.0f} d ago (rule: over {npd:g} d)", t)
            why = why or f"never played, but its file came {days(t):.0f} d ago (rule: over {npd:g} d)"
        if not hit and ts and days(added) > ts[1]:
            t = came(ts[1])
            if days(t) > ts[1]:
                hit = (f"tag_schedules: {ts[0]}", f"{ts[1]:g}",
                       f"tagged {ts[0]}, added {days(t):.0f} d ago (tag schedule: over {ts[1]:g} d)", t)
            why = why or f"tagged {ts[0]}, but its file came {days(t):.0f} d ago (tag schedule: over {ts[1]:g} d)"
        if hit and mn and days(came(mn)) < mn:
            return stop("min_age_days", f"its file came {days(came(mn)):.0f} d ago (min_age_days {mn:g})")
    except (RuntimeError, Abort, OSError) as e:
        return stop("rule", f"when its file came, or where the watch history starts, could not be read ({redact(e)[:80]})")
    if not hit:
        return stop("rule", why or "no rule matches")
    note("rule", True, f"{hit[0]} {hit[1]}")
    rules[key] = hit[0]
    return True, hit[2], hit[3]


def ls_history_short(extra, npd, now_ts):
    """never_played_added_more_than_days: "" when the library's watch history is older than the rule, else why nothing
    is called never played yet. history_since -> (epoch, history_too_young's first words)"""
    since = extra.get("history_since")
    if not since:
        return ""
    at, who = since()
    return history_too_young(at, npd, now_ts, who)


def ls_oldest_play(pc, sec, plex, now_ts):
    """history_since without Tautulli (Jellyfin, Emby, Plex alone): the server keeps no log, so the oldest play it has
    in this library is as far back as its history is known to go. No play: now, so nothing there is "never played\""""
    ms = isinstance(pc, MediaServerClient)
    who = pc.label if ms else "Plex"
    at = (getattr(pc, "oldest_play", None) or {}).get(sec["key"]) if ms else \
        min([r["last"] for r in plex.values() if r.get("last")], default=None)
    return (at, f"the oldest play {who} has in this library is from") if at else \
        (now_ts, f"{who} has no play in this library yet, so its watch history starts")


FILE_CAME_IN = {"downloadFolderImported", "movieFolderImported", "seriesFolderImported"}
FILE_CAME_GONE = {"movieFileDeleted", "episodeFileDeleted"}


def file_first_came(rows):
    """when the file one movie or episode has now first came, from its arr history: the first import since it last
    had none. An upgrade deletes the old file and imports the new one: the title never went without. None: no import"""
    first = None
    for h in sorted((h for h in rows if _iso_ts(h.get("date"))), key=lambda h: _iso_ts(h["date"])):
        if h.get("eventType") in FILE_CAME_IN:
            first = first or _iso_ts(h["date"])
        elif h.get("eventType") in FILE_CAME_GONE and \
                str((h.get("data") or {}).get("reason") or "").lower() != "upgrade":
            first = None
    return first


def season_first_came(rows):
    """when a season began to come, from its episodes' arr history: the first import since it last had no file at all
    (an upgrade never empties it; later episodes don't start it again). None: no import, or empty now"""
    first, have = None, set()
    for h in sorted((h for h in rows if _iso_ts(h.get("date"))), key=lambda h: _iso_ts(h["date"])):
        if h.get("eventType") in FILE_CAME_IN:
            first = first if have else _iso_ts(h["date"])
            have.add(h.get("episodeId"))
        elif h.get("eventType") in FILE_CAME_GONE and \
                str((h.get("data") or {}).get("reason") or "").lower() != "upgrade":
            have.discard(h.get("episodeId"))
    return first if have else None


def ls_file_came(cli, app):
    """-> fn(item, before, season=None): when the newest of a title's files first came (epoch), or None when no file has
    a date. Files dated before `before` answer it by themselves; a newer one may be an upgrade, so the arr's history says
    when the first copy came (each episode's own, for a series). season (a series; a movie has none): when that season
    began to come, or, "new", the season that began last (specials aside): a weekly episode changes neither. Raises
    when a read fails"""
    seen = {}

    def came(it, before, season=None):
        i = int(it["id"])
        if app == "radarr":
            mf = it.get("movieFile") if isinstance(it.get("movieFile"), dict) else {}
            t = _iso_ts(mf.get("dateAdded"))
            if not t or t <= before:
                return t
            if i not in seen:
                seen[i] = file_first_came(_ls_rows(cli.get(f"/history/movie?movieId={i}")))
            return min(seen[i] or t, t)
        if i not in seen:
            seen[i] = [_ls_rows(cli.get(f"/episodefile?seriesId={i}")), None, None]
        files, eps, hist = seen[i]
        if season is not None:
            starts = {}
            for f in files:
                sn, t = f.get("seasonNumber"), _iso_ts(f.get("dateAdded"))
                if t and _plain_int(sn) and (sn == season or (season == "new" and sn > 0)):
                    starts[sn] = min(starts.get(sn) or t, t)
            for sn, t in starts.items():
                if t <= before:
                    continue
                if hist is None:
                    eps, hist = seen[i][1:] = (_ls_rows(cli.get(f"/episode?seriesId={i}")),
                                               _ls_rows(cli.get(f"/history/series?seriesId={i}")))
                ids = {e.get("id") for e in eps if e.get("seasonNumber") == sn}
                starts[sn] = min(season_first_came([h for h in hist if h.get("episodeId") in ids]) or t, t)
            return max(starts.values(), default=None)
        dates = {f.get("id"): _iso_ts(f.get("dateAdded")) for f in files}
        new = {k: t for k, t in dates.items() if t and t > before}
        if new and hist is None:
            eps, hist = seen[i][1:] = (_ls_rows(cli.get(f"/episode?seriesId={i}")),
                                       _ls_rows(cli.get(f"/history/series?seriesId={i}")))
        for k, t in new.items():
            firsts = [file_first_came([h for h in hist if h.get("episodeId") == e.get("id")])
                      for e in eps if e.get("episodeFileId") == k]
            if firsts:
                dates[k] = max(min(x or t, t) for x in firsts)
        return max([t for t in dates.values() if t] or [0]) or None
    return came


def _ls_rows(x):
    """an arr answer that must be a list of records"""
    if not isinstance(x, list):
        raise RuntimeError("no list in the answer")
    return [r for r in x if isinstance(r, dict)]


def ls_item_size(it):
    """a title's size on disk (bytes) as the arr reports it, or None"""
    st = it.get("statistics") if isinstance(it.get("statistics"), dict) else {}
    size = it.get("sizeOnDisk") if "sizeOnDisk" in it else st.get("sizeOnDisk")
    if size is None and isinstance(it.get("movieFile"), dict):
        size = it["movieFile"].get("size")
    return size if isinstance(size, (int, float)) and not isinstance(size, bool) else None


def ls_item_hours(app, it, seasons=None):
    """hours of video on disk: the movie's runtime, or the series' episode runtime times its episode files (only the
    given seasons' files). None when the arr gives no runtime."""
    rt = it.get("runtime")
    if not isinstance(rt, (int, float)) or isinstance(rt, bool) or rt <= 0:
        return None
    if app == "radarr":
        return rt / 60.0
    if seasons:
        n = sum(((s.get("statistics") or {}).get("episodeFileCount") or 0) for s in it.get("seasons") or []
                if isinstance(s, dict) and s.get("seasonNumber") in seasons)
    else:
        n = ((it.get("statistics") or {}).get("episodeFileCount") or 0) if isinstance(it.get("statistics"), dict) else 0
    return rt * n / 60.0 if n else None


def ls_more_refusal(app, it, lib, rq, extra, now_ts):
    """the watchlist, per-user, Sonarr status, franchise and size rules -> (check, why) when one keeps the title
    out, else None. A rule whose facts are missing keeps the title out (fail closed)."""
    days = lambda ts: (now_ts - ts) / 86400                     # noqa: E731
    mn = lib.get("min_size_gb")
    if mn:
        size = ls_item_size(it)
        if size is None:
            return "min_size_gb", "size unknown (min_size_gb)"
        if size < float(mn) * 1e9:
            return "min_size_gb", f"{size / 1e9:.1f} GB, under min_size_gb {mn:g}"
    st = lib.get("sonarr_status")
    if app == "sonarr" and st not in (None, "any"):
        cur = str(it.get("status") or "").strip().lower()
        if st == "ended" and cur != "ended":
            return "sonarr_status", f"the series is {cur or 'of unknown status'} (sonarr_status: ended)"
        if st == "continuing" and cur in ("ended", ""):
            return "sonarr_status", f"the series is {cur or 'of unknown status'} (sonarr_status: continuing)"
    if lib.get("skip_watchlisted"):
        wl = extra.get("watchlist")
        if wl is None:
            return "skip_watchlisted", "the watchlists were not read"
        tm = it.get("tmdbId")
        if not _plain_int(tm) or not tm:
            return "skip_watchlisted", "no TMDB id, so the watchlists can't be checked"
        if ("movie" if app == "radarr" else "tv", int(tm)) in wl:
            return "skip_watchlisted", "on a user's watchlist"
    need_req, req_all = lib.get("keep_until_requester_watched"), lib.get("require_all_users_watched")
    if need_req or req_all is not None:
        plays = extra.get("plays")
        if plays is None:
            return "per-user rules", "each user's plays were not read"
        e = _watch_lookup(plays, app, it.get("title"), it.get("year")) or {}
        seen = set((e.get("users") or {}).keys())
        if need_req and rq and rq.get("by"):
            if not ({_ls_user_hash(x) for x in rq["by"]} & seen):
                return "keep_until_requester_watched", "its requester hasn't watched it yet"
        if req_all is not None:
            people = (extra.get("people") or []) if req_all == "all" else \
                [frozenset({_ls_user_hash(x)}) for x in req_all]
            if not people:
                return "require_all_users_watched", "no user to check (Tautulli lists no plays)"
            left = sum(1 for u in people if not (set(u) & seen))
            if left:
                return "require_all_users_watched", f"not yet watched by {left} of {len(people)} user(s)"
    fd = lib.get("keep_franchise_watched_days")
    if fd and app == "radarr":
        col = (it.get("collection") or {}).get("tmdbId") if isinstance(it.get("collection"), dict) else None
        if _plain_int(col) and col:
            sib = [(t, x) for i, t, x in (extra.get("franchise") or {}).get(int(col), []) if i != it.get("id") and x]
            if sib:
                t, x = max(sib, key=lambda s: s[1])
                if x == LS_PLAY_UNKNOWN:
                    return "keep_franchise_watched_days", (f"when {t}, in the same collection, was last played isn't known "
                                                           f"(keep_franchise_watched_days {fd:g})")
                if days(x) < fd:
                    return "keep_franchise_watched_days", (f"{t}, in the same collection, was played {days(x):.0f} d "
                                                           f"ago (keep_franchise_watched_days {fd:g})")
    return None


def ls_tag_schedule(it, lib, extra):
    """tag_schedules {"tag": days}: the title's own schedule (an arr tag it carries, any case; the shortest when it
    has several) -> (tag, days) or None"""
    sch = lib.get("tag_schedules")
    if not isinstance(sch, dict) or not sch:
        return None
    names = extra.get("tag_names") or {}
    want = {str(k).strip().lower(): float(v) for k, v in sch.items() if not str(k).startswith("_") and
            _ls_days_ok(v, 0, strict=True)}
    hits = [(names.get(t), want[names.get(t)]) for t in it.get("tags") or [] if names.get(t) in want]
    return min(hits, key=lambda x: (x[1], x[0])) if hits else None


def ls_latest_seasons(it, n):
    """keep_latest_episodes N: the seasons (above 0, newest first) that hold the series' newest N episode files, by
    season number and each season's episode file count -> a set ({} when N is not set)"""
    if not _ls_days_ok(n, 0, strict=True):
        return set()
    out, left = set(), float(n)
    for s in sorted((s for s in it.get("seasons") or [] if isinstance(s, dict) and _plain_int(s.get("seasonNumber"))
                     and s["seasonNumber"] >= 1), key=lambda s: -s["seasonNumber"]):
        c = (s.get("statistics") or {}).get("episodeFileCount") or 0
        if c <= 0:
            continue
        out.add(s["seasonNumber"])
        left -= c
        if left <= 0:
            break
    return out


def ls_rating(app, it, source):
    """a title's rating as the arr gives it: Radarr's ratings[source] (tmdb by default), Sonarr's one rating. None
    when unknown (no value, or no votes)"""
    r = it.get("ratings") if isinstance(it.get("ratings"), dict) else {}
    x = r if app == "sonarr" else (r.get(source or "tmdb") if isinstance(r.get(source or "tmdb"), dict) else {})
    v, votes = x.get("value"), x.get("votes")
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
        return None
    if isinstance(votes, int) and not isinstance(votes, bool) and votes <= 0:
        return None
    return float(v)


def ls_codec(name):
    """a video codec name -> its one name (LS_CODECS), or None"""
    s = re.sub(r"[^a-z0-9-]", "", str(name or "").lower())
    return LS_CODECS.get(s)


def ls_file_facts(app, it, extra):
    """[(resolution "1080p" or None, codec or None)] of a title's files: Radarr's movieFile, Sonarr's episode files
    (read once per series through extra["episode_files"]). None when they can't be read."""
    if app == "radarr":
        fs = [it["movieFile"]] if isinstance(it.get("movieFile"), dict) else []
    else:
        get = extra.get("episode_files")
        try:
            fs = get(it) if get else None
        except RuntimeError:
            fs = None
        if fs is None:
            return None
    out = []
    for f in fs:
        q = ((f.get("quality") or {}).get("quality") or {}) if isinstance(f.get("quality"), dict) else {}
        res = q.get("resolution")
        mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
        out.append((f"{int(res)}p" if _plain_int(res) and res > 0 else None, ls_codec(mi.get("videoCodec"))))
    return out


def ls_prop_refusal(app, it, p, lib, extra):
    """the fixed properties (LS_PROP_KEYS) -> (check, why) when one keeps the title out, else None. Each one only
    narrows: a title whose fact is unknown stays out."""
    lo, hi = lib.get("rating_below"), lib.get("rating_above")
    if lo is not None or hi is not None:
        src = lib.get("rating_source") or "tmdb"
        r = ls_rating(app, it, src)
        where = "rating" if app == "sonarr" else f"{src} rating"
        if r is None:
            return "rating", f"no {where} known"
        if lo is not None and not r < float(lo):
            return "rating_below", f"{where} {r:g}, not below {float(lo):g}"
        if hi is not None and not r > float(hi):
            return "rating_above", f"{where} {r:g}, not above {float(hi):g}"
    gi, gn = lib.get("genres_in"), lib.get("genres_not_in")
    if gi or gn:
        genres = {str(x).strip().lower() for x in it.get("genres") or [] if str(x).strip()}
        if not genres:
            return "genres", "no genres known"
        if gi and not genres & {x.strip().lower() for x in gi}:
            return "genres_in", "not in genres_in"
        if gn and genres & {x.strip().lower() for x in gn}:
            return "genres_not_in", f"genre {sorted(genres & {x.strip().lower() for x in gn})[0]} (genres_not_in)"
    li, ln = lib.get("labels_in"), lib.get("labels_not_in")
    if li or ln:
        labs = extra.get("labels")
        if labs is None:
            return "labels", "the media server's labels were not read"
        rk = str(p.get("rk") or "")
        if li and not any(rk in labs.get(x.strip().lower(), ()) for x in li):
            return "labels_in", "no label from labels_in"
        hit = next((x for x in ln or [] if rk in labs.get(x.strip().lower(), ())), None)
        if hit:
            return "labels_not_in", f"labeled {hit} (labels_not_in)"
    ri, ci = lib.get("resolution_in"), lib.get("video_codec_in")
    if ri or ci:
        facts = ls_file_facts(app, it, extra)
        if not facts:
            return "files", "its files' resolution and codec are not known"
        if ri:
            want = {str(x).strip().lower() for x in ri}
            bad = [r for r, _ in facts if not r or r not in want]
            if bad:
                return "resolution_in", f"a file is {bad[0] or 'of unknown resolution'} (resolution_in)"
        if ci:
            want = {ls_codec(x) for x in ci}
            bad = [c for _, c in facts if not c or c not in want]
            if bad:
                return "video_codec_in", f"a file is {bad[0] or 'of unknown codec'} (video_codec_in)"
    if lib.get("skip_in_playlists"):
        pl = extra.get("playlists")
        if pl is None:
            return "skip_in_playlists", "the playlists were not read"
        if str(p.get("rk") or "") in pl:
            return "skip_in_playlists", "in a playlist"
    if lib.get("skip_in_collections"):
        cl = extra.get("collections")
        if cl is None:
            return "skip_in_collections", "the other collections were not read"
        if str(p.get("rk") or "") in cl:
            return "skip_in_collections", f"in the collection {cl[str(p.get('rk'))]}"
    return None


def ls_plex_labels(pc, sec, names):
    """labels_in / labels_not_in: {label (lower case): {item rk}} for the named labels of a Plex section (the
    section's /label list, then /all?label=<id>). A label Plex doesn't have holds nothing."""
    want = {str(x).strip().lower() for x in names if str(x).strip()}
    path = f"/library/sections/{sec['key']}/label"
    rows = plex_rows(pc.get(path) or {}, path, "Directory")
    out = {w: set() for w in want}
    typ = PLEX_LIBTYPE["movie" if sec["type"] == "movie" else "show"]
    for x in rows:
        t = str(x.get("title") or "").strip().lower()
        k = str(x.get("key") or "")
        if t in want and re.match(r"^\d{1,10}\Z", k):
            out[t] |= {str(m.get("ratingKey")) for m in pc.paged(f"/library/sections/{sec['key']}/all", type=typ,
                                                                   label=k)}
    return out


def ls_plex_playlists(pc):
    """skip_in_playlists: the movie and show rks on any video playlist of the token's account (an episode counts
    for its show), smart ones too. Raises when there are more than LS_PLAYLISTS_MAX playlists (not all read)."""
    rows = plex_rows(pc.get("/playlists", playlistType="video") or {}, "/playlists")
    if len(rows) > LS_PLAYLISTS_MAX:
        raise RuntimeError(f"Plex: more than {LS_PLAYLISTS_MAX} playlists; not all read")
    out = set()
    for pl in rows:
        rk = str(pl.get("ratingKey") or "")
        if not rk.isdigit():
            continue
        for m in pc.paged(f"/playlists/{rk}/items"):
            out.add(str(m.get("grandparentRatingKey") or m.get("ratingKey") or ""))
    out.discard("")
    return out


def ls_plex_other_collections(pc, sec, names, own, met=None):
    """skip_in_collections: {item rk: collection title} for the section's collections other than Leaving Soon's own
    (own), all of them (names True) or only the named ones. met: a set that gets the names that hold something"""
    path = f"/library/sections/{sec['key']}/all"
    rows = plex_rows(pc.get(path, type=PLEX_LIBTYPE["collection"]) or {}, path, "Directory")
    if len(rows) > LS_COLLECTIONS_MAX:
        raise RuntimeError(f"Plex: more than {LS_COLLECTIONS_MAX} collections in {sec['title']!r}; not all read")
    want = None if names is True else {str(x).strip().lower() for x in names or []}
    out = {}
    for c in rows:
        t = str(c.get("title") or "").strip()
        rk = str(c.get("ratingKey") or "")
        if t.lower() == str(own or "").strip().lower() or not rk.isdigit() or (want is not None and t.lower() not in want):
            continue
        for m in pc.paged(f"/library/collections/{rk}/children"):
            out.setdefault(str(m.get("ratingKey") or ""), t)
            if met is not None:
                met.add(t.lower())
    out.pop("", None)
    return out


def ls_window(conf, model):
    """how much watch history to read: the longest rule window, at least tautulli.days"""
    vals = [float(v) for lib in conf["libraries"].values() for k in ("watched_more_than_days",
            "never_played_added_more_than_days", "exclude_played_within_days") for v in [lib.get(k)] if v]
    return max(vals + [float((model.c.get("tautulli") or {}).get("days", 365))]) + 1


def ls_sections(pc, model, conf, names):
    """this run's libraries -> {instance: section}; each section must be one plex.sections lists, of the kind its
    instance's app is (movie: radarr, show: sonarr)"""
    ms = isinstance(pc, MediaServerClient)
    secs, missing = plex_resolve_sections(pc, pc.conf if ms else model.c["plex"])
    blk = pc.kind if ms else "plex"
    out = {}
    for n in names:
        ref = str(conf["libraries"][n]["section"])
        s = next((x for x in secs if x["key"] == ref), None) or next(
            (x for x in secs if str(x["title"] or "").strip().lower() == ref.strip().lower()), None)
        if s is None:
            raise Abort(f"leaving_soon.libraries.{n}.section {ref!r} is not a library {blk}.sections lists (the only "
                        f"{'Plex' if not ms else pc.label} libraries this tool may change)")
        want = "movie" if model.inst(n)["app"] == "radarr" else "show"
        if s["type"] != want:
            raise Abort(f"leaving_soon.libraries.{n}: {'Plex' if not ms else pc.label} library {s['title']!r} is a "
                        f"{s['type']} library, not "
                        f"{want}s")
        out[n] = s
    return out


def leaving_soon_compute(model, clients, pc, conf, names, now_ts, watch=None, seerr=None, opts=None):
    """-> {instance: {"section", "cands": {key: row}, "why": {key: why}, "items": {key: arr item}}} (reads only).
    opts: {"deletable": True} also judges unmonitored titles as if monitored ("del_cands": the titles
    Leaving Soon's delete may offer); the library's extra rules come from ls_compute_extra."""
    opts = opts or {}
    secs = ls_sections(pc, model, conf, names)
    window = ls_window(conf, model)
    plex_cache, out = {}, {}
    for n in names:
        cli, app, _v = clients[n]
        sec = secs[n]
        if sec["key"] not in plex_cache:
            plex_cache[sec["key"]] = ls_plex_section(pc, sec)
        plex = plex_cache[sec["key"]]
        # an odd answer stops the job: no titles would empty the collection, no profiles would forget a Keep profile
        items = get_list(cli, "/movie" if app == "radarr" else "/series")
        profiles = {p["id"]: p["name"] for p in get_list(cli, "/qualityprofile")}
        lib, extra = ls_compute_extra(model, n, cli, app, pc, sec, plex, conf["libraries"][n], now_ts, items)
        for k, v in (opts.get("more") or {}).items():
            if k in ("watchlist", "plays", "people"):
                extra[k] = v
        own = ls_server(conf, n)
        extra["others"] = {s: d for s, d in ((opts.get("more") or {}).get("others") or {}).items() if s != own}
        same, same_notes = ls_same_server_plays(model, pc, own, sec, plex, plex_cache) if "others" in (opts.get("more") or {}) else ({}, [])
        if same:
            extra["others"][own], extra["own_server"] = same, own
        if lib.get("skip_watchlisted") and (opts.get("more") or {}).get("watchlist_note"):
            extra["notes"].append(opts["more"]["watchlist_note"])
        loose = (getattr(pc, "loose_plays", None) or {}).get(sec["key"])
        others = [(ls_loose_words(ls_server(conf, n), loose), True)] if loose else []
        others += [(w, warn) for s, kind, w, warn in (opts.get("more") or {}).get("other_notes") or [] if s != ls_server(conf, n) and
                  kind in (None, "movie" if app == "radarr" else "show")]
        others += same_notes
        extra["notes"] += [w for w, _warn in others]
        extra["unseen"] = [w for w, warn in others if warn]
        if isinstance(pc, MediaServerClient) and (lib.get("keep_until_requester_watched") or
                                                  lib.get("require_all_users_watched") is not None):
            # per-user rules on Jellyfin/Emby: each user's own played state on the server (never Tautulli's)
            if "users" not in plex_cache:
                plex_cache["users"] = ms_user_plays(pc, list({s["key"]: s for s in secs.values()}.values()),
                                                    window, now_ts)
            extra["plays"], extra["people"] = plex_cache["users"]
        if lib.get("keep_franchise_watched_days") and app == "radarr":
            extra["franchise"] = ls_franchise(items, plex, watch, extra.get("plex"), extra["others"])
        if lib.get("free_target_gb") or lib.get("free_target_percent"):
            try:
                extra["free_space"] = ls_free_space(cli)
            except RuntimeError:
                extra["free_space"] = None
        want = opts.get("deletable")
        dk = True if want is True else set((want or {}).get(n) or ())
        cands, why, byk, dels = {}, {}, {}, {}

        def row(k, it, reason, sk, ex=extra):
            return dict(ls_cand_row(k, it, plex, reason, sk, ex), asked=(_ls_seerr(seerr, app, it) or {}).get("last"))   # noqa: B023
        for it in items:
            k = ls_key(app, it)
            if not k:
                continue
            byk[k] = it
            tr = opts.get("trace")            # leaving-soon --title: {"want": fn(instance, item), "out": {}}
            if tr is not None:
                extra["_trace"] = tr["out"].setdefault((n, k), []) if tr["want"](n, it) else None
            ok, reason, sk = ls_judge(model, n, app, it, profiles, lib, plex, watch, seerr, now_ts, window, extra)
            if tr is not None:
                extra["_trace"] = None
            if ok:
                cands[k] = row(k, it, reason, sk)
                cands[k]["hours"] = ls_item_hours(app, it, cands[k].get("seasons"))
                cands[k]["variant"] = _overlay_variant(model, n, app, it) or \
                    variant_of(profiles.get(it.get("qualityProfileId")) or "") or ""
            else:
                why[k] = reason
            if dk is True or k in dk:
                # past the grace period: judged again as if monitored (plan may have unmonitored it, or its seasons)
                if ok and not extra.get("season_data"):
                    dels[k] = cands[k]
                elif ok or reason == "not monitored":
                    ok2, r2, sk2 = ls_judge(model, n, app, it, profiles, lib, plex, watch, seerr, now_ts, window,
                                            dict(extra, ignore_monitored=True))
                    if ok2:
                        dels[k] = row(k, it, r2, sk2)
        base = conf["libraries"][n]
        stays = {} if not base.get("disk_tiers") else ls_tier_stays(
            lambda it, rules, ex: ls_judge(model, n, app, it, profiles, rules, plex, watch, seerr, now_ts, window, ex), base,        # noqa: B023
            {k: (e, byk[k], cands.get(k)) for k, e in ((opts.get("entries") or {}).get(n) or {}).items() if k in byk}, extra, plex, row)
        nid = (getattr(pc, "no_ids", None) or {}).get(sec["key"])
        out[n] = {"section": sec, "stays": stays, "tier": ls_disk_tier(base, extra.get("free_pct")), "cands": cands, "why": why, "items": byk, "plex": plex, "app": app,
                  "no_ids": f"{nid[2]} {nid[1]} in {LS_LABEL[ls_server(conf, n)]} (never matched, so never in the collection)"
                  if nid and nid[2] else "", "del_cands": dels, "notes": extra.get("notes") or [],
                  "free_pct": extra.get("free_pct"), "lib": lib, "extra": extra, "profiles": profiles,
                  "seerr": seerr is not None}
    return out


def _ls_uri(mid, rk):
    return f"server://{mid}/com.plexapp.plugins.library/library/metadata/{rk}"


LS_NO_ANSWER = "no clear answer, it may have been done: the next run looks first"


def ls_plex_write(pc, journal, method, path, params, **extra):
    """one collection write, journaled before and after (attempt, then ok / error / unknown) -> (ok, answer).
    ok None: no clear answer (it may have been done; the next run reads the collection first)"""
    if not any(method == m and rx.match(path) for m, rx in _LS_WRITES):
        raise Abort(f"leaving-soon: refusing {method} {path} (not a collection membership write)")
    journal.write("plex", method, path, params, None, phase="attempt", **extra)
    try:
        ans = pc.write(method, path, **params)
    except PlexUnsure as e:
        journal.write("plex", method, path, params, None, phase="unknown", error=f"no answer: {redact(e)}", **extra)
        return None, None
    except RuntimeError as e:
        journal.write("plex", method, path, params, None, phase="error", error=redact(e), **extra)
        return False, None
    journal.write("plex", method, path, params, None, phase="ok", **extra)
    return True, ans


def _ls_scope(pc, sec):
    """what one collection belongs to: a Plex section, or (Jellyfin/Emby) the server: their collections are global"""
    return "collections" if isinstance(pc, MediaServerClient) else sec["key"]


def _ls_remove(pc, journal, col, rk, **extra):
    """take one title out of the collection (membership only) -> ok"""
    if isinstance(pc, MediaServerClient):
        return ms_ls_write(pc, journal, "DELETE", f"/Collections/{col['rk']}/Items", {"Ids": rk}, **extra)[0]
    return ls_plex_write(pc, journal, "DELETE", f"/library/collections/{col['rk']}/items/{rk}", {}, **extra)[0]


def _ls_add(pc, journal, col, sec, title, rk, extra):
    """put one title into the collection, creating it (regular, never smart) with that title when there is none ->
    (ok, the collection, created)"""
    if isinstance(pc, MediaServerClient):
        if col is None:
            ok, ans = ms_ls_write(pc, journal, "POST", "/Collections", {"Name": title, "Ids": rk, "IsLocked": "false"},
                                  ls_create=True, **extra)
            if not ok:
                return ok, None, False
            col = ms_find_collection(pc, title)
            if not col:
                raise RuntimeError(f"{pc.label} answered but no collection {title!r} is listed")
            return True, col, True
        ok, _ = ms_ls_write(pc, journal, "POST", f"/Collections/{col['rk']}/Items", {"Ids": rk}, **extra)
        return ok, col, False
    mid = getattr(pc, "_ls_mid", None)
    if mid is None:
        mid = str(pc.get("/").get("machineIdentifier") or "")
        if not re.match(r"^[A-Za-z0-9-]+\Z", mid):
            raise RuntimeError("Plex did not give its machine identifier")
        try:
            pc._ls_mid = mid
        except AttributeError:
            pass
    if col is None:
        ok, ans = ls_plex_write(pc, journal, "POST", "/library/collections",
                                {"uri": _ls_uri(mid, rk), "type": PLEX_LIBTYPE[sec["type"]],
                                 "title": title, "smart": 0, "sectionId": sec["key"]},
                                ls_create=True, **extra)
        if not ok:
            return ok, None, False
        col = ls_find_collection(pc, sec, title)
        if not col:
            raise RuntimeError(f"Plex answered but no collection {title!r} is listed")
        return True, col, True
    ok, _ = ls_plex_write(pc, journal, "PUT", f"/library/collections/{col['rk']}/items", {"uri": _ls_uri(mid, rk)},
                          **extra)
    return ok, col, False


def ls_own_writes(model):
    """{(library, title key, collection): (epoch, "add" or "remove", item id)}: this tool's newest collection write of
    each title that was or may have been applied, from the leaving-soon journals (undo's too). It tells a title an
    interrupted run added from one the owner put in. A line that can't be read is left out"""
    out = {}
    jdir = state_path(model, "journals")
    for f in sorted(os.listdir(jdir)) if os.path.isdir(jdir) else []:
        if not re.match(r"^leaving-soon-(?:undo-)?\d{8}-\d{6}\.jsonl\Z", f):
            continue
        before = {}
        with open(os.path.join(jdir, f), errors="replace") as fh:
            for x in fh:
                try:
                    r = json.loads(x)
                    if not isinstance(r, dict) or r.get("ls_op") not in ("add", "remove"):
                        continue
                    at = datetime.datetime.fromisoformat(str(r.get("at"))).timestamp()     # this machine's own time
                except (ValueError, OSError, OverflowError):
                    continue
                k = (r.get("instance_name"), r.get("key"), r.get("collection"))
                if r.get("phase") == "error":           # refused: what was known before it still holds
                    if k in before:
                        out[k] = before.pop(k)
                    else:
                        out.pop(k, None)
                    continue
                if r.get("phase") == "attempt" and k in out:
                    before[k] = out[k]
                b = r.get("body") if isinstance(r.get("body"), dict) else {}
                rk = re.search(r"([0-9A-Za-z-]+)\Z", str(b.get("Ids") or b.get("uri") or r.get("path") or ""))
                out[k] = (at, r["ls_op"], rk.group(1) if rk else "")
    return out


LS_SAID_MAX = 10                       # titles a notice names; the rest are a count


def ls_title_words(x):
    """a title as a notice names it: "Show One (season 1)" when only those seasons are in"""
    ss = [s for s in x.get("seasons") or [] if _plain_int(s)]
    if not ss:
        return str(x.get("title"))
    nums = [str(s) for s in ss if s]
    words = [f"season{'' if len(nums) == 1 else 's'} {', '.join(nums)}"] * bool(nums) + ["specials"] * (0 in ss)
    return f"{x.get('title')} ({' and '.join(words)})"


def ls_by_date(rows):
    """"after 2026-12-28: Alpha, Bravo; after 2027-01-10: Show One (season 1)": each title's own date, soonest first"""
    rows = sorted(rows, key=lambda x: (_ts(x.get("deadline")) or 0, str(x.get("title"))))
    days = collections.OrderedDict()
    for x in rows[:LS_SAID_MAX]:
        days.setdefault(_day(x.get("deadline")), []).append(ls_title_words(x))
    return "; ".join(f"after {d}: {', '.join(ts)}" for d, ts in days.items()) + (
        f"; and {len(rows) - LS_SAID_MAX} more" if len(rows) > LS_SAID_MAX else "")


def ls_said_row(k, e):
    return {"key": k, "title": e.get("title"), "deadline": e.get("deadline"), "seasons": e.get("seasons") or [],
            "rule": e.get("rule") or ""}


def ls_print_said(rep):
    """the lines the service's notices are made of, one library's"""
    for tag in ("new", "due", "shrink"):
        for line in rep[f"{tag}_lines"]:
            print(f"LEAVING SOON {tag.upper()}: {line}", flush=True)


def ls_hand_over(model, conf, done, comps, seerr, now_ts):
    """after each library's lines are printed: the requesters' own lines, then every notice is marked as said and saved.
    In this order, a run that is cut off says a notice twice and never not at all. done: {library: (its state, its
    report, the titles that entered in this run)}"""
    if not done:
        return
    if seerr is not None:
        for h, text in ls_requester_lines(ls_requester_names(model), conf,
                                          {n: rep for n, (_, rep, _) in done.items()}, comps, seerr):
            print(f"LEAVING SOON FOR {h}: {text}", flush=True)
    warns = ls_warn_list(conf)
    for v, rep, just in done.values():
        # a show with no season left was named in no notice, so it isn't marked as warned either
        ls_due_warnings({k: e for k, e in v["entries"].items() if e.get("seasons") != []}, just, warns, now_ts, True)
        for x in rep["entered"]:
            v["entries"][x["key"]].pop("unsaid", None)
        for k in rep["shrink_keys"]:
            v["entries"][k]["shrink_said"] = True
    write_ls_state(model, {n: v for n, (v, _, _) in done.items()}, now_ts)


def ls_wanted_elsewhere(model, pc, conf, comp, st, updates, own, n, sec):
    """1.3.0 (F13-3): the item ids of library n's collection that another Leaving Soon library has in it (an HD and a 4K
    Radarr on one Plex library): this tool's own, not the owner's, and taken out only when no library wants them. From this
    run's state of a library done already, else the last one's, and the adds of a run that was stopped before it was saved"""
    out, title = set(), conf["collection"]
    for m in conf["libraries"]:
        if m == n or ls_server(conf, m) != ls_server(conf, n) or model.protected(m):
            continue
        v = updates.get(m) or st["instances"].get(m) or {}
        at_sec = comp[m]["section"]["key"] if m in comp else v.get("section")
        if not isinstance(pc, MediaServerClient) and str(at_sec) != str(sec["key"]):
            continue
        for k, e in (v.get("entries") or {}).items():
            if isinstance(e, dict) and e.get("status") == "in":
                out |= {e.get("rk"), (((comp.get(m) or {}).get("plex") or {}).get(k) or {}).get("rk")}
        out |= {rk for (i, _k, t), (at, op, rk) in own.items() if m not in updates and i == m and t in (title, None) and op == "add"
                and at > (_ts(v.get("synced_at")) or 0)}
    return {str(x) for x in out if x}


def leaving_soon_sync(model, pc, conf, comp, st, now_ts, apply, journal=None, log=print, save=None, done=None):
    """the collection changes for each instance in comp -> (state updates, per-instance report). With apply, Plex is
    written (journaled); without, nothing is. Only titles this tool put in the collection are ever taken out.
    save(library, its state): called after each write, so a run that is stopped half way leaves a state that knows it.
    done: a dict that gets each library as it is finished, for ls_hand_over (a later one may stop the run)"""
    own = ls_own_writes(model)
    grace = ls_grace_secs(conf)                     # with efficient_first: grace_days + second_grace_days
    shrink = float(conf["grace_days"]) * 86400 if ls_efficient_first(conf)["enabled"] else None
    warns = ls_warn_list(conf)
    title = conf["collection"]
    srv = pc.label if isinstance(pc, MediaServerClient) else "Plex"
    updates, report, counts = {}, {}, collections.Counter()
    by_sec = collections.defaultdict(list)
    for n, c in comp.items():
        by_sec[_ls_scope(pc, c["section"])].append(n)
    for skey, insts in by_sec.items():
        sec = comp[insts[0]]["section"]
        col = ls_find_collection(pc, sec, title)
        if col and col["smart"]:
            raise Abort(f"Plex collection {title!r} in {sec['title']!r} is a smart collection: this tool only adds "
                        "to a regular one. Rename it, or set leaving_soon.collection to another name")
        members = set(col["members"]) if col else set()
        unsure_create = False             # this run's create had no clear answer: no library of this scope sends another
        for n in insts:
            c = comp[n]
            old = (st["instances"].get(n) or {})
            entries = copy.deepcopy(old.get("entries") or {})
            held = copy.deepcopy(old.get("held") or {})
            rh = leaving_soon_rules_hash(conf, n)
            lib = conf["libraries"][n]
            # Keep on the page (ls_keep): held out until the title is in Keep (the staged overlay was applied); a
            # kept title in the collection leaves it at this run, and is never re-added or offered for unmonitoring
            for k in [k for k, h in held.items() if (h or {}).get("keep") and c["why"].get(k) == "in Keep"]:
                held.pop(k)
            kept = {k for k, h in held.items() if (h or {}).get("keep")}
            c = dict(c, cands={k: v for k, v in c["cands"].items() if k not in kept},
                     why=dict(c["why"], **{k: "kept (Keep on the Leaving Soon page)" for k in kept}))
            isec = c["section"]           # this instance's own library (Jellyfin/Emby: one collection, many libraries)
            # a write newer than the last whole run: that run was stopped before its state was saved
            mine = {k: w for (i, k, t), w in sorted(own.items(), key=lambda x: x[1][0])      # the newest one last
                    if i == n and t in (title, None) and w[0] > (_ts(old.get("synced_at")) or 0)}
            shared = ls_wanted_elsewhere(model, pc, conf, comp, st, updates, own, n, isec)
            stays, n_jumped = 0, None     # titles that leave this library's list but not the collection; None: new days not given yet
            keep = lambda: save and apply and save(n, dict(old, section=isec["key"], section_title=isec["title"], entries=entries, held=held,  # noqa: E731
                                                           **({} if n_jumped is None else {"ran_at": int(now_ts)})))
            rep = {"instance": n, "section": isec["title"], "added": [], "removed": [], "kept": [], "waiting": 0,
                   "failed": [], "outside": [], "new_lines": [], "due_lines": []}
            # 1.2.10 (L3-10): another Plex library than at the last run has a collection of its own. The old one isn't
            # read or written any more, so nobody took its titles out: none of this tool's is held, and one that still
            # matches enters anew
            other_lib = not isinstance(pc, MediaServerClient) and old.get("section") and str(old["section"]) != str(isec["key"])
            left_there = 0
            # still matching only by the disk tier it entered under: stays with its date, and waits (leaving_soon_unmonitor)
            waits = {k: r for k, r in (c.get("stays") or {}).items() if k not in kept and (entries.get(k) or {}).get("status") == "in"}
            c["cands"].update(waits)
            for k, e in entries.items():
                e.pop("tier_wait", None)
                if k in waits:
                    e["tier_wait"] = waits[k]["wait"]
            # in the collection by a run whose clock was ahead, so that its hold looked over (1.3.0): the hold still
            # stands, so it is out again
            for k, h in held.items():
                if (entries.get(k) or {}).get("status") == "in" and k not in kept and h.get("rules") == rh and not ls_hold_over(h, now_ts):
                    c["cands"].pop(k, None)
                    c["why"][k] = f"held out ({h.get('why') or 'taken out of the collection'})"
            # played or requested since it entered: out, whatever the rules say, and held, or a rule that doesn't look at
            # plays or requests would put it straight back
            for k, e in entries.items():
                w = ls_saved_since(e, c["cands"][k], now_ts, grace) if e.get("status") == "in" and k in c["cands"] else ""
                if (_ts(e.get("entered")) or 0) > now_ts:
                    e["ahead"] = int(now_ts)                # looked at until now (ls_saved_since)
                else:
                    e.pop("ahead", None)
                if w:
                    c["cands"].pop(k)
                    c["why"][k] = w
                    held[k] = {"at": int(now_ts), "rules": rh, "why": w}
            # titles in the collection that left it by hand (or the collection was deleted): held, not re-added
            for k, e in entries.items():
                if e.get("status") != "in":
                    continue
                if not ls_rk_in(c, k, e, members):
                    if other_lib:
                        e.update(status="removed", left_at=int(now_ts), left_why="another Plex library was chosen")
                        left_there += 1
                        continue
                    if mine.get(k, (0, ""))[1] == "remove":        # by this tool, in a run that was stopped
                        e.update(status="removed", left_at=int(now_ts), left_why="no longer matched the rules")
                        continue
                    e.update(status="removed", left_at=int(now_ts), left_why=f"taken out of the collection in {srv}")
                    held[k] = {"at": int(now_ts), "rules": rh, "why": f"taken out in {srv}"}
                    rep["outside"].append(e.get("title"))
            # titles the owner put in the collection by hand: never taken out, never added, never offered for
            # unmonitoring. Once the owner takes one out, it is held like any title taken out by hand.
            rep["owner"] = []
            for k, e in list(entries.items()):
                if e.get("status") != "owner":
                    continue
                cur = (c["plex"].get(k) or {}).get("rk")
                if {e.get("rk"), cur} & members & shared:
                    entries.pop(k)             # until 1.2.12 another library's title was taken for the owner's
                elif {e.get("rk"), cur} & members:
                    rep["owner"].append(e.get("title"))
                else:
                    entries.pop(k)             # after a change of library too: the owner's own, not the tool's to add there
                    held[k] = {"at": int(now_ts), "rules": rh, "why": "the owner's title, in the old library's collection"
                               if other_lib else f"the owner's title, taken out in {srv}"}
            if left_there:
                c.setdefault("notes", []).append(
                    f"The Plex library is {isec['title']} now, not {old.get('section_title') or 'the one before'}. The collection "
                    f"{title!r} there had {plural_n(left_there, 'title')} from this tool at its last run, and it no longer changes it: "
                    "delete that collection in Plex if you don't want it. A title that still matches starts again with new days.")
            ls_drop_undated(c, entries, members - shared, mine)
            # in the collection by this tool's own add that was never confirmed, and no longer a candidate: taken over
            # first, so that it leaves like any other (without it, the title would stay there and nobody would know)
            for k, (at, op, rk) in mine.items():
                if op == "add" and rk in members and k not in c["cands"] and (
                        (entries.get(k) or {}).get("status") not in ("in", "owner")):
                    it = (c.get("items") or {}).get(k) or entries.get(k) or {}
                    entries[k] = {"title": it.get("title") or k, "year": it.get("year"), "id": it.get("id"), "rk": rk,
                                  "entered": int(at), "deadline": int(at + grace), "status": "in", "warned": False,
                                  "unsaid": True}
            # leave: an entry that is no longer a candidate
            for k, e in sorted(entries.items()):
                if e.get("status") != "in" or k in c["cands"]:
                    continue
                why = c["why"].get(k) or "no longer in Radarr/Sonarr"
                rk = ls_rk_in(c, k, e, members)
                stays += rk in shared
                if rk and rk not in shared:
                    if apply:
                        ok = _ls_remove(pc, journal, col, rk, ls_op="remove", instance_name=n, key=k,
                                        title=e.get("title"), entered=e.get("entered"), collection=title, why=why)
                        if not ok:
                            rep["failed"].append(f"{e.get('title')}: {LS_NO_ANSWER if ok is None else 'not taken out'}")
                            continue
                        members.discard(rk)
                status = "unmonitored" if why == "not monitored" and e.get("unmonitored_at") else "removed"
                if apply:
                    e.update(status=status, left_at=int(now_ts), left_why=why)
                    keep()
                rep["removed"].append({"title": e.get("title"), "year": e.get("year"), "why": why})
            ls_note_gone(c.get("app"), entries, c.get("items") or {}, now_ts)
            n_wait = sum(1 for e in entries.values() if e.get("status") == "in" and e.get("tier_wait"))
            if n_wait:
                c.setdefault("notes", []).append(
                    f"disk_tiers: {plural_n(n_wait, 'title')} matched, in whole or for some seasons, only while the disk was fuller. "
                    f"Until free space is {LS_TIER_SLACK} points over that line, or while it can't be read, "
                    f"{'it stays' if n_wait == 1 else 'they stay'} in the collection with the same date, and that part isn't "
                    "unmonitored or deleted.")
            # stay
            n_jumped = 0
            for k, e in entries.items():
                if e.get("status") == "in" and k in c["cands"]:
                    e["reason"] = c["cands"][k]["reason"]
                    e["rule"] = c["cands"][k].get("rule") or ""
                    # 1.2.11: monitored again since Leaving Soon unmonitored it, so its days start anew (never earlier than
                    # they were), or the owner's own unmonitoring later could have it deleted at once
                    again = e.get("unmonitored_at") and ("seasons" not in e or ls_monitored_seasons(
                        (c.get("items") or {}).get(k) or {}, e["unmonitored_seasons"] if isinstance(e.get("unmonitored_seasons"), list)
                        else e["seasons"]))
                    jumped = ls_note_jumped(e, old, now_ts, grace)
                    n_jumped += jumped
                    if ls_stay_seasons(e, c["cands"][k]) or again or jumped:
                        # 1.2.8 (H1-4): a season was announced, the whole series leaves now. A whole new grace period, said
                        # again. "entered" stays: a play since then still keeps it
                        # and what the tool unmonitored of it was the season's own round: this one is offered as new
                        for x in ("warned_days", "shrink_said", "shrink_at", "unmonitored_at", "unmonitored_seasons"):
                            e.pop(x, None)
                        e.update(deadline=max(_ts(e.get("deadline")) or 0, int(now_ts + grace)), warned=False, unsaid=True)
                        if shrink is not None:
                            e["shrink_at"] = int(now_ts + shrink)
                    rep["kept"].append(k)
            if n_jumped:
                c.setdefault("notes", []).append(ls_jumped_words(n_jumped))
            # enter: new candidates, oldest activity first, at most max_per_run
            new = [r for k, r in c["cands"].items() if (entries.get(k) or {}).get("status") not in ("in", "owner")
                   and not (k in held and held[k].get("rules") == rh and not ls_hold_over(held[k], now_ts))]
            # in the collection already, by this tool's own add in a run that was stopped: taken over, its days start now
            # (new holds no title that is in or the owner's; an older entry of one that left before doesn't count)
            ours = {r["key"] for r in new if r["rk"] in members and mine.get(r["key"], ())[1:] == ("add", r["rk"])}
            if stays:
                c.setdefault("notes", []).append(f"{plural_n(stays, 'title')} left Leaving Soon here and stay{'s' * (stays == 1)} in the "
                                                 f"collection: another library in Leaving Soon has {'it' if stays == 1 else 'them'} there too.")
            # a candidate already in the collection that this tool didn't put there: the owner's, left alone
            owners = [r for r in new if r["rk"] in members - shared and r["key"] not in ours]
            back = [r for r in new if r["key"] in ours]
            new = [r for r in new if r["key"] not in ours and r["rk"] not in members - shared]   # one pass: list.remove was O(n²)
            for r in owners:
                if apply:
                    entries[r["key"]] = {"title": r["title"], "year": r["year"], "id": r["id"], "rk": r["rk"],
                                         "status": "owner", "seen": int(now_ts)}
                rep["owner"].append(r["title"])
            new.sort(key=ls_order_key(lib.get("order_by")))
            mx = lib.get("max_per_run") or LS_MAX_PER_RUN
            new, held_back = ls_free_target_pick(lib, c, entries, new)
            if len(new) > mx:
                rep["waiting"] = len(new) - mx           # a count: the titles were the whole library on a broad rule
                new = new[:mx]
            rep["waiting"] += held_back
            just = {r["key"] for r in new} | ours
            for i, r in enumerate(back + new):
                if apply and r["rk"] not in members:
                    if unsure_create and col is None:
                        rep["failed"].append(f"{len(back + new) - i} title(s) not sent: making the collection had no "
                                             "clear answer, and a second one must not be made. The next run looks first")
                        break
                    extra = dict(ls_op="add", instance_name=n, key=r["key"], title=r["title"], entered=int(now_ts),
                                 collection=title)
                    ok, col, created = _ls_add(pc, journal, col, sec, title, r["rk"], extra)
                    if created:
                        members = set(col["members"])
                    if not ok:
                        rep["failed"].append(f"{r['title']}: {LS_NO_ANSWER if ok is None else 'not added'}")
                        if ok is None and col is None:
                            unsure_create = True       # it may exist now: a second create would make another one
                        continue
                    members.add(r["rk"])
                if apply:
                    entries[r["key"]] = {"title": r["title"], "year": r["year"], "id": r["id"], "rk": r["rk"],
                                         "entered": int(now_ts), "deadline": int(now_ts + grace), "reason": r["reason"],
                                         "rule": r.get("rule") or "", "status": "in", "warned": False,
                                         "unsaid": True}           # until its notice was handed over (ls_hand_over)
                    if shrink is not None:
                        entries[r["key"]]["shrink_at"] = int(now_ts + shrink)     # efficient_first: stage Efficient
                    if lib.get("disk_tiers"):
                        entries[r["key"]]["tier"] = list(c.get("tier") or ()) or None       # ls_entry_tier
                    if r.get("seasons"):
                        entries[r["key"]]["seasons"] = list(r["seasons"])     # per_season: only these seasons
                    # a hold that is over by a clock that ran ahead can be put right (W3-3), so it stays until write_ls_state
                    # forgets it; one of other rules is over for good
                    if (held.get(r["key"]) or {}).get("rules") != rh:
                        held.pop(r["key"], None)
                    keep()
                rep["added"].append({"title": r["title"], "year": r["year"], "reason": r["reason"],
                                     "rule": r.get("rule") or "",
                                     "deadline": int(now_ts + grace), "key": r["key"], "id": r["id"]})
            # read back: every title the state says is in must be in the collection
            if apply and col:
                now_members = ls_find_collection(pc, sec, title)
                now_members = now_members["members"] if now_members else set()
                for k, e in entries.items():
                    if e.get("status") == "in" and k in just and e.get("rk") not in now_members:
                        rep["failed"].append(f"{e.get('title')}: not in the collection on read-back")
                        e.update(status="removed", left_at=int(now_ts), left_why=f"{LS_UNCONFIRMED} by {srv}")
                members = set(now_members)
            # what a notice says: the titles that entered and weren't said yet (an earlier run may have been cut off), and
            # those near their deadline. Which season leaves, and each title's own date
            keeps = f" A title someone watches {'or requests in Seerr ' * bool(c.get('seerr'))}before that stays."     # ls_saved_since
            # (a per_season show none of whose seasons matches any more is in none: nothing of it leaves)
            said = {k: e for k, e in entries.items() if e.get("status") == "in" and e.get("seasons") != []}
            rep["entered"] = [ls_said_row(k, e) for k, e in said.items() if e.get("unsaid")]
            if rep["entered"]:
                small = sorted(_ts(e.get("shrink_at")) for e in said.values() if e.get("unsaid") and _ts(e.get("shrink_at")))
                rep["new_lines"].append(f"{plural_n(len(rep['entered']), 'title')} entered {title!r} in {isec['title']}, "
                                        f"leaving {ls_by_date(rep['entered'])}."
                                        + (f" To stage as Efficient after {_day(small[0])}"
                                           + (" at the earliest." if _day(small[0]) != _day(small[-1]) else ".")
                                           if shrink and small else "")
                                        + keeps)
            dk = {id(e): k for k, e in entries.items()}
            rep["due"] = [ls_said_row(dk[id(e)], e) for e in ls_due_warnings(said, just, warns, now_ts, False)]
            if rep["due"]:
                rep["due_lines"].append(f"{plural_n(len(rep['due']), 'title')} in {title!r} in {isec['title']} "
                                        f"leave{'s' if len(rep['due']) == 1 else ''} soon, {ls_by_date(rep['due'])}."
                                        + keeps + ("" if ls_delete_conf(conf.get("delete"))["enabled"] else
                                                               " Nothing is deleted."))
            rep["shrink_lines"] = []
            sh = [e for k, e in said.items() if _ts(e.get("shrink_at")) and
                  e["shrink_at"] <= now_ts < (_ts(e.get("deadline")) or 0) and not e.get("shrink_said")]
            if sh:
                rep["shrink_lines"].append(f"{len(sh)} title(s) in {title!r} ({n}) are past the first grace period: "
                                           + ", ".join(str(e.get("title")) for e in sh[:8])
                                           + (" ..." if len(sh) > 8 else "") + "; stage them as Efficient on the "
                                           "Leaving Soon page to keep a smaller copy (efficient_first)")
            rep["shrink_keys"] = [dk[id(e)] for e in sh]
            # in: what the collection holds after this run (a dry run: the entries that stay)
            rep["in"] = sorted(({"title": e.get("title"), "year": e.get("year"), "entered": e.get("entered"),
                                 "key": k, "id": e.get("id"),
                                 "deadline": e.get("deadline"), "reason": e.get("reason"),
                                 "rule": (c["cands"].get(k) or {}).get("rule") or e.get("rule") or "",
                                 "due": bool(_ts(e.get("deadline")) and e["deadline"] <= now_ts and e.get("tier_wait") is not True),
                                 "shrink_at": e.get("shrink_at"),
                                 "shrink": bool(_ts(e.get("shrink_at")) and e["shrink_at"] <= now_ts <
                                                (_ts(e.get("deadline")) or 0)),
                                 "variant": (c["cands"].get(k) or {}).get("variant") or ""}
                                for k, e in entries.items() if e.get("status") == "in" and (apply or k in c["cands"])),
                               key=lambda x: (x["deadline"] or 0, str(x["title"] or "")))
            rep["skipped"] = dict(collections.Counter(re.sub(r"\d+", "N", w) for w in c["why"].values()))
            rep["no_ids"] = c.get("no_ids") or ""
            counts.update(added=len(rep["added"]), removed=len(rep["removed"]), failed=len(rep["failed"]),
                          due=sum(1 for x in rep["in"] if x["due"]), inside=len(rep["in"]))
            updates[n] = {"synced_at": int(now_ts) if apply and not rep["failed"] else old.get("synced_at"),
                          "ran_at": int(now_ts) if apply else old.get("ran_at"),        # also of a run with a failed title (ls_jumped)
                          "section": isec["key"], "section_title": isec["title"], "entries": entries, "held": held}
            report[n] = rep
            if done is not None and apply:
                done[n] = (updates[n], rep, just)
    return updates, report, counts


def ls_reentered(e, conf, ent):
    """an entry an undo put back: its old entry date, warnings to be said again, efficient_first's first deadline"""
    for k in ("left_at", "warned_days", "shrink_said", "shrink_at", "unsaid"):
        e.pop(k, None)
    if ls_efficient_first(conf)["enabled"]:
        e["shrink_at"] = int(ent + float(conf["grace_days"]) * 86400)


def ls_order_key(order_by):
    """the order new titles enter in: activity (oldest play or add first, the default), size (largest first) or gbh
    (most GB per hour of video first; titles without a runtime last)"""
    if order_by == "size":
        return lambda r: (-(r.get("size") or 0), str(r.get("title") or ""))
    if order_by == "gbh":
        return lambda r: (0 if r.get("hours") and r.get("size") else 1,
                          -((r.get("size") or 0) / 1e9 / r["hours"]) if r.get("hours") else 0, str(r.get("title") or ""))
    return lambda r: (r.get("sort") or 0, str(r.get("title") or ""))


def ls_free_target_pick(lib, c, entries, new):
    """free_target_gb / free_target_percent: of the titles that would enter (in order), just enough that the free
    space now, plus the titles already in the collection, plus these reaches the target -> (titles, how many held
    back). Free space unknown: none enter (and a note says why). No target: all of them."""
    gb, pct = lib.get("free_target_gb"), lib.get("free_target_percent")
    if not (gb or pct):
        return new, 0
    notes = c.setdefault("notes", [])
    fs = (c.get("extra") or {}).get("free_space")
    if not fs:
        notes.append("free target: the free space is unknown (Radarr/Sonarr's /diskspace has no disk for the root folder), "
                     "so no new title entered")
        return [], len(new)
    free, total = fs
    want = float(gb) * 1e9 if gb else float(pct) / 100.0 * total
    coming = sum((c["cands"].get(k) or {}).get("size") or 0 for k, e in entries.items() if e.get("status") == "in")
    need = want - free - coming
    if need <= 0:
        notes.append(f"free target: {free / 1e9:.0f} GB free and {coming / 1e9:.0f} GB already in the collection "
                     f"reach the target of {want / 1e9:.0f} GB, so no new title entered")
        return [], len(new)
    out, got = [], 0.0
    for r in new:
        if got >= need:
            break
        out.append(r)
        got += r.get("size") or 0
    notes.append(f"free target: {free / 1e9:.0f} GB free, {coming / 1e9:.0f} GB already in the collection; "
                 f"{len(out)} title(s) ({got / 1e9:.0f} GB) picked toward {want / 1e9:.0f} GB")
    return out, len(new) - len(out)


def ls_due_warnings(entries, just, warns, now_ts, apply):
    """the titles to warn about now: each warn_days threshold (e.g. 7, 3, 1 days before the deadline) is said once
    per title. A title warned before the list existed (warned: true) counts as warned for every threshold it has
    passed."""
    due = []
    for k, e in entries.items():
        if e.get("status") != "in" or k in just or not _ts(e.get("deadline")):
            continue
        rem = e["deadline"] - now_ts
        reached = [t for t in warns if rem <= t]
        if not reached:
            continue
        done = e.get("warned_days")
        if not isinstance(done, list):
            done = [t / 86400 for t in reached] if e.get("warned") else []
        if min(reached) / 86400 not in done:
            due.append(e)
        if apply:
            e["warned_days"] = sorted(set(done) | {t / 86400 for t in reached})
            e["warned"] = True
    return due


def cmd_leaving_soon(model, args):
    """read-only without --apply: the titles the leaving_soon rules pick, each with its reason and grace deadline.
    --apply syncs the Plex collection (journaled); --undo JOURNAL [--apply] reverses a run. While Leaving Soon is off,
    --apply does nothing and a run without it is a preview: who would enter, and why (ls_preview_report)"""
    banner(model, "leaving-soon")
    conf = leaving_soon_conf(model)
    if args.undo:
        return undo_page(args, lambda: leaving_soon_undo(model, args, conf))
    preview = not conf["enabled"]
    if preview and args.apply:
        print("leaving_soon is off (leaving_soon.enabled is not true in the config): nothing to do. See "
              "docs/leaving-soon.md")
        if not ls_report_is_preview(read_json_quiet(state_path(model, LEAVING_SOON_REPORT))):
            write_ls_report(model, args, time.time(), conf, {}, error="leaving_soon is off")
        return 0
    if preview:
        why = ls_preview_refusal(model, conf)
        if why:
            print(f"LEAVING SOON PREVIEW: Leaving Soon is off, and there is nothing to preview: {why}")
            if not getattr(args, "title", None):
                write_ls_report(model, args, time.time(), conf, {}, error=why)
            return 0
    for srv in sorted({ls_server(conf, n) for n in conf["libraries"]}):
        if not model.c.get(srv):
            die(f"leaving_soon needs the {srv} block")
    names = [n for n in conf["libraries"] if not args.only or n in args.only]
    names = [n for n in names if not model.protected(n)]
    if not names:
        print("LEAVING SOON: no library to look at")
        return 0
    if getattr(args, "title", None):
        return leaving_soon_explain(model, args, conf, names)
    if not args.apply:
        return _leaving_soon_run(model, args, conf, names)
    with _run_lock(state_path(model, "leaving-soon.lock")) as mine:
        if not mine:
            print("LEAVING SOON: another leaving-soon --apply or --undo is running; nothing changed")
            return 1
        return _leaving_soon_run(model, args, conf, names)


def ls_report_is_preview(rep):
    """is this leaving-soon.json a preview, written while Leaving Soon was off? It lists who would enter and is never
    a run: nothing may be kept, deleted, unmonitored or counted from it"""
    return isinstance(rep, dict) and rep.get("preview") is True


def ls_preview_refusal(model, conf):
    """why there is nothing to preview, or "". The config check asks for these only once Leaving Soon is on"""
    if not conf["libraries"]:
        return ("no library has Leaving Soon rules yet. Add one first (Settings → Rules → Leaving Soon → Libraries, or "
                "leaving_soon.libraries); a Read only library can't take part")
    for srv in sorted({ls_server(conf, n) for n in conf["libraries"]}):
        if not model.c.get(srv):
            return ("no media server is set up. Add Plex, Jellyfin or Emby on Settings → Integrations first"
                    if not any(model.c.get(k) for k in LS_SERVERS) else
                    f"a library's rules use {LS_LABEL.get(srv, srv)}, which isn't set up (Settings → Integrations)")
    if not model.c.get("seerr") and any(lib.get(k) for lib in conf["libraries"].values() for k in LS_SEERR_RULES):
        return "a library's rules read Seerr's requests, and Seerr isn't set up (Settings → Integrations)"
    return ""


def ls_preview_library(rep):
    """one library of a preview's report: who would enter and why, no more. No deadline and no key (Keep needs one):
    nothing entered. still_in: how many titles the collection still holds from when Leaving Soon was on"""
    return dict({k: rep.get(k) for k in ("instance", "section", "server", "waiting", "skipped", "no_ids", "notes")},
                added=[{k: x.get(k) for k in ("title", "year", "reason", "rule", "id")} for x in rep["added"]],
                still_in=len(rep["in"]) + len(rep["removed"]))


def ls_print_preview(report, show=0):
    """a preview in words: no date and no "add --apply", which would do nothing while it is off"""
    for n, rep in report.items():
        print(f"\n## {n} -> {LS_LABEL.get(rep.get('server'), 'Plex')} {rep['section']!r}: {len(rep['added'])} would enter")
        for x in rep["added"][:show or None]:
            print(f"  would ENTER  {x['title']} ({x.get('year') or '?'}): {x['reason']}")
        if rep["waiting"]:
            print(f"  {rep['waiting']} more match the rules and would wait for a later run (max_per_run or the free target)")
        if rep["still_in"]:
            print(f"  {rep['still_in']} still in the collection from when Leaving Soon was on")
        for t in rep.get("notes") or []:
            print(f"  note: {t}")
        if rep.get("no_ids"):
            print(f"  {rep['no_ids']}")
    print(f"LEAVING SOON PREVIEW: Leaving Soon is off. {sum(len(x['added']) for x in report.values())} title(s) would "
          "enter if it were on. Nothing was changed.")


def _leaving_soon_inputs(model, conf, names, now_ts, fresh=False):
    """watch history (Tautulli, when configured; fresh: read now, never from the cache) and Seerr requests (when configured,
    1.3.0: one takes a title out again, ls_saved_since). A source that can't be read stops the run: no title enters or
    leaves on half the facts."""
    watch = None
    if model.c.get("tautulli"):
        watch = watch_stats(model, ls_window(conf, model), now_ts, fresh)
    seerr = None
    if any(conf["libraries"][n].get("not_requested_within_days") or conf["libraries"][n].get("keep_requested_by")
           or conf["libraries"][n].get("keep_until_requester_watched") for n in names) or \
            model.c.get("seerr"):
        seerr = ls_seerr_now(model)
    return watch, seerr


def ls_seerr_now(model):
    """every Seerr request, read now (ls_seerr_index)"""
    return ls_seerr_index(SideClient("Seerr", model.c["seerr"], header="X-Api-Key"))


def ls_requester_names(model):
    """the Seerr requesters the owner set on notify targets ("requester"): each gets a line of its own titles"""
    ts = (model.c.get("notify") or {}).get("targets") if isinstance(model.c.get("notify"), dict) else None
    return sorted({str(t["requester"]).strip() for t in ts or [] if isinstance(t, dict) and
                   isinstance(t.get("requester"), str) and t["requester"].strip()})


def ls_requester_lines(names, conf, report, comps, seerr):
    """the per-requester notice: for each name, the titles it requested in Seerr that entered the collection or
    reached a warning this run -> [(hash of the name, text)]. Counts and titles only: the text never holds a name"""
    out = []
    for nm in names:
        low = nm.strip().lower()
        got = []
        for n, rep in report.items():
            c = comps.get(n) or {}
            for x in list(rep.get("entered") or []) + list(rep.get("due") or []):
                it = (c.get("items") or {}).get(x.get("key"))
                rq = _ls_seerr(seerr, c.get("app"), it) if it else None
                if rq and low in rq["by"] and x.get("title") not in [g.get("title") for g in got]:
                    got.append(x)
        if got:
            one = len(got) == 1
            out.append((_ls_user_hash(nm), f"{plural_n(len(got), 'title')} you requested {'is' if one else 'are'} in "
                                           f"{conf['collection']!r} and leave{'s' if one else ''} {ls_by_date(got)}."
                                           " A title that is watched or requested again before that stays."))
    return out


def _ls_user_hash(name):
    """a user name as Leaving Soon's per-user rules compare it: hashed, lower case (never written anywhere)"""
    return hashlib.sha256(("ls-user|" + str(name).strip().lower()).encode()).hexdigest()[:16]


def ls_seerr_users(sc, max_pages=LS_SEERR_USER_PAGES):
    """every Seerr user's id. A reply that isn't a page of users raises: no watchlist may be skipped unread"""
    ids, skip = [], 0
    for _ in range(max_pages):
        d = sc.get("/api/v1/user", take=50, skip=skip)
        rows = d.get("results") if isinstance(d, dict) else None
        pi = d.get("pageInfo") if isinstance(d, dict) else None
        if not isinstance(rows, list) or not isinstance(pi, dict):
            raise RuntimeError("Seerr: /api/v1/user did not answer with a page of users")
        for u in rows:
            if not isinstance(u, dict) or not _plain_int(u.get("id")):
                raise RuntimeError("Seerr: a user without an id; the watchlists can't all be read")
            ids.append(u["id"])
        skip += len(rows)
        page, pages = pi.get("page"), pi.get("pages")
        if not (_plain_int(page) and _plain_int(pages)):
            raise RuntimeError("Seerr: /api/v1/user didn't say how many pages it has")
        if page >= pages:
            if not ids:
                raise RuntimeError("Seerr: /api/v1/user lists no user, so no watchlist was read")
            return ids
        if not rows:
            raise RuntimeError(f"Seerr: its users stopped at {skip}; the watchlists can't all be read")
    raise RuntimeError(f"Seerr: more than {max_pages * 50} users; the watchlists were not all read")


def ls_seerr_watchlists(sc, max_pages=LS_WATCHLIST_PAGES, counts=None, short=None):
    """skip_watchlisted: the titles on any Seerr user's watchlist (Seerr's own, or a Plex user's plex.tv watchlist,
    which Seerr reads for it) -> {("movie" | "tv", tmdb id)}. Which user is never kept. A read Seerr says failed raises.
    An empty list is {page 1, totalPages 1, totalResults 0, results []} for a user without a Plex login and totalPages 0
    for one with (Seerr 3.5.2, Jellyseerr 2.7.3, Overseerr 1.35.0: server/routes/user/index.ts). When plex.tv fails,
    Seerr answers like the second. In the middle of a list that raises, as does a page without the titles its own total
    counts; a whole list like that is counts' caller's to judge (counts: {user id: how many titles}, filled). Seerr leaves
    out a title without a TMDB id, and since 3.5 one plex.tv was too slow for (server/api/plextv.ts), but still counts
    it: short (a set) gets the users whose lists name fewer titles than that."""
    out = set()
    for uid in ls_seerr_users(sc):
        page, pages, named = 1, 1, 0
        while page <= pages:
            if page > max_pages:
                raise RuntimeError(f"Seerr: a watchlist over {max_pages} pages; not all read")
            d = sc.get(f"/api/v1/user/{int(uid)}/watchlist", page=page)
            rows = d.get("results") if isinstance(d, dict) else None
            if not isinstance(rows, list):
                raise RuntimeError(f"Seerr: user {int(uid)}'s watchlist did not answer with a list")
            tp, n = d.get("totalPages"), d.get("totalResults")
            if not rows and (page > 1 or n != 0 or tp not in (0, 1)):
                why = f" (Seerr counts {n} title(s) on it and names none of this page's)" if _plain_int(n) and n else ""
                raise RuntimeError(f"Seerr: user {int(uid)}'s watchlist stopped at page {page}; not all read{why}")
            named += len(rows)
            if counts is not None:
                counts[uid] = counts.get(uid, 0) + len(rows)
            for x in rows:
                if isinstance(x, dict) and _plain_int(x.get("tmdbId")) and x.get("mediaType") in ("movie", "tv"):
                    out.add((x["mediaType"], int(x["tmdbId"])))
            pages = tp if _plain_int(tp) else page
            page += 1
        if short is not None and _plain_int(n) and named < n:
            short.add(uid)
    return out


def ls_watchlists_known(model, now_ts):
    """ls_seerr_watchlists, knowing that a list Seerr couldn't read looks empty -> (titles, note). A user whose list held
    titles at the last read and is empty now, or lost some and is short of Seerr's own count: for LS_WATCHLIST_DAYS every
    title that was on a watchlist then still counts as on one. The state keeps no title and no user: a count under each
    user's hash, and the titles' hashes."""
    counts, short, conf = {}, set(), model.c["seerr"]
    wl = ls_seerr_watchlists(SideClient("Seerr", conf, header="X-Api-Key"), counts=counts, short=short)
    h = lambda *x: hashlib.sha256("|".join(("ls-watchlist", str(conf.get("url")), *map(str, x))).encode()).hexdigest()[:16]  # noqa: E731
    path = state_path(model, LS_WATCHLIST_STATE)
    old = read_json_quiet(path)
    old = old if isinstance(old, dict) else {}
    was = old.get("users") if isinstance(old.get("users"), dict) else {}
    users, doubt = {}, 0
    for uid, n in counts.items():
        p = was.get(h("user", uid)) if isinstance(was.get(h("user", uid)), dict) else {}
        since = _ts(p.get("empty_since")) or int(now_ts)
        if (not n or uid in short) and n < (p.get("n") or 0) and now_ts - since < LS_WATCHLIST_DAYS * 86400:
            users[h("user", uid)] = {"n": p["n"], "empty_since": since}
            doubt += 1
        else:
            users[h("user", uid)] = {"n": n}
    titles = {h(*t) for t in wl} | ({str(x) for x in old.get("titles") or []} if doubt else set())
    write_json_atomic(path, {"at": int(now_ts), "users": users, "titles": sorted(titles)})
    empty = sum(1 for n in counts.values() if not n)
    note = (f"skip_watchlisted: {doubt} watchlist(s) had titles before and came back empty, or without some that Seerr "
            f"still counts. Seerr says the same when it can't read them, so for {LS_WATCHLIST_DAYS} days the titles that "
            "were on a watchlist stay out" if doubt else
            f"skip_watchlisted: {empty} of {len(counts)} watchlist(s) are empty, or couldn't be read: Seerr's answer is "
            "the same" if empty else "")
    return _LsWatchlist(wl, titles, h), note


class _LsWatchlist(set):
    """the watchlisted titles ("movie" | "tv", tmdb id), with the hashes of the ones that count from the last good read"""
    def __init__(self, titles, hashes, hasher):
        super().__init__(titles)
        self.hashes, self.hasher = hashes, hasher

    def __contains__(self, t):
        return super().__contains__(t) or self.hasher(*t) in self.hashes


def ls_user_plays(conf, days, now_ts):
    """per-user rules: finished plays per title and user, from Tautulli -> ({watch key: {"last", "users": {user
    hash: last}}}, [each user who played anything in the window: a frozenset of their name hashes]). In memory only:
    the names are hashed and never written."""
    plays, people = {}, {}
    for rows in _tautulli_rows(conf, days, now_ts, {"grouping": 1}):
        for h in rows:
            if not isinstance(h, dict):
                continue
            ids = frozenset(_ls_user_hash(x) for x in (h.get("user"), h.get("friendly_name")) if x)
            if not ids:
                continue
            people.setdefault(str(h.get("user_id") or h.get("user") or h.get("friendly_name")), set()).update(ids)
            k = _history_key(h)
            if k is None or not _counts_as_play(h):
                continue
            ts = int(h.get("date") or h.get("stopped") or 0)
            e = plays.setdefault(k, {"last": 0, "users": {}})
            e["last"] = max(e["last"], ts)
            for u in ids:
                e["users"][u] = max(e["users"].get(u, 0), ts)
    return plays, [frozenset(v) for v in people.values()]


def ls_more_needs(conf, names):
    libs = [conf["libraries"][n] for n in names]
    return {"watchlist": any(lb.get("skip_watchlisted") for lb in libs),
            "plays": any(lb.get("keep_until_requester_watched") or lb.get("require_all_users_watched") is not None
                         for lb in libs)}


def _ls_more_inputs(model, conf, names, now_ts):
    """the other media servers' plays (ls_other_plays), and, read only when a rule needs them, the watchlists
    (skip_watchlisted) and each user's plays (the per-user rules). A source a rule needs that can't be read stops the run, as _leaving_soon_inputs does."""
    need, out = ls_more_needs(conf, names), dict(zip(("others", "other_notes"), ls_other_plays(model, conf, names)))
    if need["watchlist"]:
        out["watchlist"], out["watchlist_note"] = ls_watchlists_known(model, now_ts)
    # per-user rules: a Plex library's plays come from Tautulli; Jellyfin's and Emby's from the server itself
    # (leaving_soon_compute reads those)
    if need["plays"] and any(ls_server(conf, n) == "plex" and (
            conf["libraries"][n].get("keep_until_requester_watched") or
            conf["libraries"][n].get("require_all_users_watched") is not None) for n in names):
        if not model.c.get("tautulli"):
            raise RuntimeError("the per-user rules need Tautulli, and the config has no tautulli block")
        out["plays"], out["people"] = ls_user_plays(model.c["tautulli"], ls_window(conf, model), now_ts)
    return out


def ls_server(conf, n):
    """the media server whose collection a Leaving Soon library uses: plex (the default), jellyfin or emby"""
    return str((conf["libraries"].get(n) or {}).get("server") or conf.get("default_server") or "plex")


def ls_uncounted_plays(c, names=None):
    """the plays Leaving Soon doesn't see, a sentence for each server they are on ([] when it sees all): every media server is
    asked (ls_other_plays), but for one whose watch history the owner turned off, and Plex alone dates only its own account's
    plays (for a library on Plex the page says that in its own words). With Plex left out, Tautulli's plays still count, by name. A library on that server still reads its own. c: the config; names: these libraries only (the confirm page's)"""
    c = c if isinstance(c, dict) else {}
    libs = (c.get("leaving_soon") if isinstance(c.get("leaving_soon"), dict) else {}).get("libraries")
    libs = libs if isinstance(libs, dict) else {}
    on = {ls_lib_server(c, v) for n, v in libs.items() if not str(n).startswith("_") and (names is None or n in names)}
    out = []
    for other in [k for k in LS_SERVERS if isinstance(c.get(k), dict) and c[k].get("watch_history") is False]:
        blind = [LS_LABEL[k] for k in LS_SERVERS if k in on - {other}]
        if blind and other == "plex" and c.get("tautulli"):
            out.append(f"Plex's own plays aren't counted for libraries on {' and '.join(blind)}: Read watch history is off for it. "
                       f"Plays that Tautulli has still count when the title has the same name there. {LS_PLEX_NOW}")
        elif blind:
            out.append(f"Plays on {LS_LABEL[other]} aren't counted for libraries on {' and '.join(blind)}: Read watch history is "
                       "off for it." + (f" {LS_PLEX_NOW}" if other == "plex" else ""))
    blind = [LS_LABEL[k] for k in LS_SERVERS if k in on - {"plex"}]
    if blind and isinstance(c.get("plex"), dict) and c["plex"].get("url") and not c.get("tautulli") and \
            c["plex"].get("watch_history") is not False:
        out.append("On Plex only the plays of the account its token belongs to are counted for libraries on "
                   f"{' and '.join(blind)}. Add Tautulli to count everyone's.")
    return out


def ls_loose_words(srv, n):
    return f"{plural_n(n, 'played episode')} in {LS_LABEL[srv]} under no show: a play of one there can't keep a title here."


def ls_other_plays(model, conf, names):
    """1.2.8: what the media servers that aren't a library's own say of its titles -> ({server: {state key: [each item's row, as
    ls_plex_section gives it]}}, notes [(server, "movie", "show" or None for both, words,
    True when a play there can be missed: the Delete confirm says those too)]). Every movie or TV library there is
    read. One that can't be read raises, and so does one that lists nothing (its disk can be away): its plays aren't known,
    and not known is never "not played". A server with watch_history off is left out (ls_uncounted_plays says so)"""
    out, notes = {}, []
    plex = model.c.get("plex")
    for srv in (["plex"] if isinstance(plex, dict) and plex.get("watch_history") is not False else []) + ms_watch_sources(model):
        want = {"movie" if model.inst(n)["app"] == "radarr" else "show" for n in names if ls_server(conf, n) != srv}
        if not want:
            continue
        try:
            pc, got = ls_client(model, srv), collections.defaultdict(list)
            secs = [{"key": str(d.get("key")), "title": d.get("title"), "type": d.get("type")} for d in
                    plex_rows(pc.get("/library/sections"), "/library/sections", "Directory")] if srv == "plex" else ms_libraries(pc)
            kinds = {sec["type"] for sec in secs} & {"movie", "show"}
            if not kinds:
                raise RuntimeError("it lists no movie or TV library")
            for kind in sorted(want):
                word = "movie" if kind == "movie" else "TV"
                if kind not in kinds:
                    notes.append((srv, kind, f"{LS_LABEL[srv]} has no {word} library, so no play there can keep a title here.", False))
                    continue
                found = 0
                for sec in [x for x in secs if x["type"] == kind]:
                    rows = ls_plex_section(pc, sec)
                    for k, r in rows.items():
                        got[k] += r.get("rows") or [r]
                    found += len(rows)
                    nid = (getattr(pc, "no_ids", None) or {}).get(sec["key"])
                    loose = (getattr(pc, "loose_plays", None) or {}).get(sec["key"])
                    if loose:
                        notes.append((srv, kind, ls_loose_words(srv, loose), True))
                    if nid and nid[2]:
                        notes.append((srv, kind, f"{nid[2]} {nid[1]} in {LS_LABEL[srv]}: a play of one there can't keep a title here.", True))
                    elif not rows:                      # 1.3.0: not only a server where every library is empty
                        raise RuntimeError(f"its library {str(sec.get('title'))[:60]} lists no title (its disk may be away)")
                if not found:
                    raise RuntimeError(f"it lists no title it knows by id in its {word} libraries")
            notes += [(srv, None, w, True) for w in ls_libs_not_read(srv, pc)]
        except (RuntimeError, Abort, OSError, ValueError, AttributeError, TypeError) as e:
            raise RuntimeError(f"{LS_LABEL[srv]}'s plays couldn't be read, and one there can keep a title. "
                               f"{LS_LEAVE_OUT[srv]}. The error: {redact(str(e))[:120]}") from None
        out[srv] = dict(got)
    return out, notes


def ls_libs_not_read(srv, pc):
    """the libraries of a Jellyfin or Emby that no play is read from, each in words (ms_libraries skips them, and says which)"""
    return [f"{LS_LABEL[srv]}'s library {name} {what}: it isn't read, so no play there can keep a title here."
            for k, what in (("mixed_libs", "mixes movies and TV"), ("other_libs", "is one for home videos")) for name in getattr(pc, k, None) or ()]


def ls_same_server_plays(model, pc, srv, sec, own, cache):
    """1.3.2: the same titles in the other libraries of a library's own media server (a 4K library beside it) -> ({state key: [each
    item's row, as ls_plex_section gives it]}, notes [(words, True: the Delete confirm says it too)]). As on another server
    (ls_other_plays), a play there can keep a title and never picks one, and a library that can't be read raises. One that
    lists nothing is only said: an empty library beside the real one is no reason to stop. own: the library's own section, whose
    items are left out; cache: the sections this run has read. A server with watch_history off gives only its own library"""
    if (model.c.get(srv) or {}).get("watch_history") is False:
        return {}, []
    out, notes = collections.defaultdict(list), []
    try:
        if "sections" not in cache:
            cache["sections"] = [{"key": str(d.get("key")), "title": d.get("title"), "type": d.get("type")} for d in
                                 plex_rows(pc.get("/library/sections"), "/library/sections", "Directory")] if srv == "plex" else ms_libraries(pc)
        for other in [x for x in cache["sections"] if x["type"] == sec["type"] and x["key"] != sec["key"]]:
            if other["key"] not in cache:
                cache[other["key"]] = ls_plex_section(pc, other)
            name = f"{LS_LABEL[srv]}'s library {str(other.get('title'))[:60]}"
            for k, r in cache[other["key"]].items():
                mine = {x.get("rk") for x in (own.get(k) or {}).get("rows") or [own.get(k) or {}]}
                out[k] += [x for x in r.get("rows") or [r] if x.get("rk") not in mine]
            nid = (getattr(pc, "no_ids", None) or {}).get(other["key"])
            loose = (getattr(pc, "loose_plays", None) or {}).get(other["key"])
            if loose:
                notes.append((f"{name}: {ls_loose_words(srv, loose)}", True))
            if nid and nid[2]:
                notes.append((f"{nid[2]} {nid[1]} in {name}: a play of one there can't keep a title here.", True))
            elif not cache[other["key"]]:
                notes.append((f"{name} lists no title, so no play there can keep a title here.", True))
        notes += [(w, True) for w in ls_libs_not_read(srv, pc)]
    except (RuntimeError, Abort, OSError, ValueError, AttributeError, TypeError) as e:
        raise RuntimeError(f"{LS_LABEL[srv]}'s other libraries couldn't be read, and a play there can keep a title. "
                           f"The error: {redact(str(e))[:120]}") from None
    return {k: v for k, v in out.items() if v}, notes


def ls_client(model, srv):
    pc = MediaServerClient(srv, model.c[srv]) if srv != "plex" else PlexClient(model.c["plex"])
    pc.whole = True                     # a list cut short raises: nothing unread counts as "none"
    pc.started = True                   # and what was only started counts as a play (ms_played)
    return pc


def _leaving_soon_run(model, args, conf, names):
    now_ts = time.time()
    groups = collections.OrderedDict()
    for n in names:
        groups.setdefault(ls_server(conf, n), []).append(n)
    pcs = {srv: ls_client(model, srv) for srv in groups}
    clients = connect(model, names)
    missing = [n for n in names if n not in clients]
    if missing:
        print(f"LEAVING SOON: stopped, nothing changed: {', '.join(missing)} could not be read")
        write_ls_report(model, args, now_ts, conf, {}, error=f"{', '.join(missing)} not read")
        return 1
    was = read_ls_state(model)
    dkeys = ls_due_keys(was, names, now_ts)     # past the grace period: judged for the delete too
    inside = {n: {k: e for k, e in ((was["instances"].get(n) or {}).get("entries") or {}).items() if e.get("status") == "in"} for n in names}
    try:
        watch, seerr = _leaving_soon_inputs(model, conf, names, now_ts)
        more = _ls_more_inputs(model, conf, names, now_ts)
        comps = collections.OrderedDict((srv, leaving_soon_compute(model, clients, pcs[srv], conf, ns, now_ts, watch,
                                                                   seerr, {"deletable": dkeys, "more": more, "entries": inside}))
                                        for srv, ns in groups.items())
        for comp in comps.values():
            for n, c in comp.items():
                if not c["plex"] and inside[n] and str((was["instances"].get(n) or {}).get("section") or c["section"]["key"]) == \
                        str(c["section"]["key"]):
                    # 1.3.1 (state-6): or every title would count as taken out by hand, and stay out for LS_HOLD_DAYS
                    raise RuntimeError(f"{LS_LABEL[ls_server(conf, n)]}'s library {str(c['section'].get('title'))[:60]} lists no title "
                                       f"this tool knows by id, and {plural_n(len(inside[n]), 'title')} of {n} should be in its collection (its "
                                       "disk may be away). If it is empty on purpose, take it out of Leaving Soon")
    except RuntimeError as e:
        print(f"LEAVING SOON: stopped, nothing changed: {redact(e)}")
        write_ls_report(model, args, now_ts, conf, {}, error=f"stopped, nothing changed: {e}")
        return 1
    st = read_ls_state(model)
    journal = Journal(state_path(model, "journals", f"leaving-soon-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    updates, report, counts = {}, collections.OrderedDict(), collections.Counter()
    promote, done = [], collections.OrderedDict()
    try:
        for srv, comp in comps.items():
            u, rp, cn = leaving_soon_sync(model, pcs[srv], conf, comp, st, now_ts, args.apply, journal,
                                           save=lambda n, v: write_ls_state(model, {n: v}, now_ts), done=done)
            updates.update(u)
            for n, x in rp.items():
                x["server"] = srv
                x.update(ls_report_extras(model, conf, n, u.get(n) or {}, comp[n], now_ts))
                report[n] = x
            counts.update(cn)
            if not conf["enabled"]:
                continue                      # a preview: only who would enter
            if srv == "plex":
                pl, pf = ls_promote(model, pcs[srv], conf, comp, args.apply, journal, now_ts)
                promote += pl
                counts["failed"] += pf
            elif any(ls_promote_flags(conf)):
                promote.append(f"plex_promote: {LS_LABEL.get(srv, srv)} has no Home pinning this tool sets; only "
                               "Plex collections are promoted")
    except (RuntimeError, Abort) as e:
        # the libraries finished before the stop: their notices go out, for their titles are in the collection. The time
        # of their last whole run stays the old one, as after any run that was stopped
        for n, (v, rep, _just) in done.items():
            v["synced_at"] = (st["instances"].get(n) or {}).get("synced_at")
            ls_print_said(rep)
        ls_hand_over(model, conf, done, {n: c for comp in comps.values() for n, c in comp.items()}, seerr, now_ts)
        if isinstance(e, Abort):
            raise
        print(f"LEAVING SOON: stopped: {redact(e)}" + ("" if not args.apply else " (what was written is in the journal)"))
        write_ls_report(model, args, now_ts, conf, {}, error=f"stopped: {e}",
                        journal=journal.path if journal and os.path.exists(journal.path) else None)
        return 1
    if not conf["enabled"]:                    # cmd_leaving_soon let it this far: a preview, never --apply
        report = collections.OrderedDict((n, ls_preview_library(x)) for n, x in report.items())
        ls_print_preview(report, args.show or 0)
        write_ls_report(model, args, now_ts, conf, report)
        return 0
    if args.apply:
        write_ls_state(model, updates, now_ts)
    show = args.show or 0
    for n, rep in report.items():
        print(f"\n## {n} -> {LS_LABEL.get(rep.get('server'), 'Plex')} {rep['section']!r}: {len(rep['in'])} in "
              f"{conf['collection']!r}")
        verb = "" if args.apply else "would "
        for x in rep["added"][:show or None]:
            print(f"  {verb}ADD     {x['title']} ({x.get('year') or '?'}): {x['reason']}; deadline {_day(x['deadline'])}")
        for x in rep["removed"][:show or None]:
            print(f"  {verb}REMOVE  {x['title']} ({x.get('year') or '?'}): {x['why']}")
        for x in rep["in"][:show or None]:
            print(f"  {'DUE' if x['due'] else 'IN '}     {x['title']} ({x.get('year') or '?'}): since "
                  f"{_day(x['entered'])}, deadline {_day(x['deadline'])}" + (" (offered by plan)" if x["due"] else "")
                  + (" (stage as Efficient: efficient_first)" if x.get("shrink") else ""))
        if rep["waiting"]:
            print(f"  {rep['waiting']} more match the rules and wait for a later run (max_per_run or the free target)")
        for t in rep.get("notes") or []:
            print(f"  note: {t}")
        for t in rep["outside"]:
            print(f"  {t}: taken out of the collection in {LS_LABEL.get(rep.get('server'), 'Plex')}; held out for {LS_HOLD_DAYS} days or until the rules "
                  "change")
        if rep.get("no_ids"):
            print(f"  {rep['no_ids']}")
        if rep.get("owner"):
            print(f"  {len(rep['owner'])} title(s) in the collection aren't in this tool's records (put there by you, or by "
                  "it before an older /config folder came back): left alone (never taken out or unmonitored by this tool): " + ", ".join(str(t) for t in rep["owner"][:8])
                  + (" ..." if len(rep["owner"]) > 8 else ""))
        for f in rep["failed"]:
            print(f"  FAILED: {f}")
    for line in promote:
        print(f"  {line}")
    if args.apply:                             # last of all: the service reads the end of a long run's lines
        for rep in report.values():
            ls_print_said(rep)
    ls_hand_over(model, conf, done, {n: c for comp in comps.values() for n, c in comp.items()}, seerr, now_ts)
    jpath = journal.path if journal and os.path.exists(journal.path) else None
    if jpath:
        print(f"journal: {jpath}  (undo: leaving-soon --undo {jpath} --apply)")
    write_ls_report(model, args, now_ts, conf, report, journal=jpath, promote=promote)
    print(f"LEAVING SOON: {counts['inside']} in the collection, {counts['added']} "
          f"{'added' if args.apply else 'to add'}, {counts['removed']} {'taken out' if args.apply else 'to take out'}, "
          f"{counts['due']} past the grace deadline (offered by plan)" + (f", {counts['failed']} FAILED" if counts["failed"] else "")
          + ("" if args.apply else " (dry run: add --apply)") + ". Nothing is deleted.")
    return 1 if counts["failed"] else 0


LS_SERVERS = ("plex", "jellyfin", "emby")
# the library rules that read Seerr (skip_requested_days and skip_requesters are read as the first two)
LS_SEERR_RULES = ("not_requested_within_days", "keep_requested_by", "keep_until_requester_watched", "skip_watchlisted")
LS_LABEL = {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby"}
LS_PLEX_NOW = "Delete still holds a title that is playing there at that moment, if Plex answers."
LS_LEAVE_OUT = {k: f"To leave {LS_LABEL[k]} out, turn its Read watch history off on Settings → Integrations" for k in LS_SERVERS}


def write_ls_report(model, args, now_ts, conf, report, error=None, journal=None, promote=None):
    ef = ls_efficient_first(conf) if conf.get("grace_days") else {"enabled": False}
    rep = {"at": datetime.datetime.fromtimestamp(now_ts).isoformat(timespec="seconds"),
           "mode": "apply" if getattr(args, "apply", False) else "dry run", "enabled": bool(conf.get("enabled")),
           "preview": not conf.get("enabled") and not getattr(args, "apply", False),
           "collection": conf.get("collection"), "grace_days": conf.get("grace_days"),
           "efficient_first": {"enabled": ef["enabled"], "second_grace_days": ef.get("second_grace_days")},
           "promote": [redact(str(x))[:300] for x in promote or []],
           "unmonitor": bool(conf.get("unmonitor")), "error": redact(error) if error else None, "journal": journal,
           "delete": {k: (conf.get("delete") or {}).get(k) for k in ("enabled", "max_per_batch", "allow_protected")},
           "libraries": [{k: v for k, v in r.items() if k not in ("kept",)} for r in report.values()]}
    try:
        write_json_atomic(state_path(model, LEAVING_SOON_REPORT), rep)
    except OSError as e:
        print(f"  WARNING: could not write {LEAVING_SOON_REPORT}: {e}")
    return rep


# an undo's "put back" row: the entry is an ordinary one again, so the rules decide at the next sync
LS_PUT_BACK = "put back; the next sync takes it out again while it still isn't a match"


def ls_undo_rows(rows):
    """a leaving-soon journal's rows an undo can reverse -> (collection adds/removes, Plex promotions): the newest row
    per title and per promotion, errors left out. Both empty: the run wrote only the collection itself (the page
    says so instead of offering Undo this run…)"""
    latest, prom = {}, {}
    for r in rows:
        if isinstance(r, dict) and r.get("instance") in LS_SERVERS and r.get("ls_op") in ("add", "remove") and \
                not r.get("undo") and isinstance(r.get("key"), str):
            latest[(r.get("instance_name"), r["key"])] = r
        elif isinstance(r, dict) and r.get("instance") == "plex" and r.get("ls_op") == "promote" and \
                not r.get("undo") and isinstance(r.get("path"), str) and _LS_PROMOTE_PATH.match(r["path"]):
            prom[r["path"]] = r
    return ([r for r in latest.values() if r.get("phase") != "error"],
            [r for r in prom.values() if r.get("phase") != "error"])


def leaving_soon_undo(model, args, conf):
    """reverse what a leaving-soon journal did to the collection, where Plex still shows it: a title it added is
    taken out again (and held out, so the job doesn't add it back), a title it took out goes back in with its old
    entry date. A collection the run created stays (empty): nothing is ever deleted."""
    if not any(model.c.get(k) for k in LS_SERVERS):
        die('no "plex", "jellyfin" or "emby" block in the config')
    rows = undo_journal(args.undo)
    rows, prom = ls_undo_rows(rows)

    def run():
        rc = 0
        if prom:
            if model.c.get("plex"):
                rc = max(rc, _ls_undo_promote(model, args, conf, prom))
            else:
                print("LEAVING SOON UNDO: the journal has a Plex promotion but the config has no plex block")
                rc = 1
        plex_rows = [r for r in rows if r.get("instance") == "plex"]
        if plex_rows or not (rows or prom):
            if model.c.get("plex"):
                rc = max(rc, _ls_undo_run(model, args, conf, plex_rows))
            elif plex_rows:
                print("LEAVING SOON UNDO: the journal has Plex rows but the config has no plex block; they are left")
        for kind in MS_KINDS:
            krows = [r for r in rows if r.get("instance") == kind]
            if krows:
                if not model.c.get(kind):
                    print(f"LEAVING SOON UNDO: the journal has {MS_LABEL[kind]} rows but the config has no {kind} block")
                    rc = max(rc, 1)
                    continue
                rc = max(rc, _ls_undo_run_ms(model, args, conf, krows, kind))
        return rc
    if not args.apply:
        return run()
    with _run_lock(state_path(model, "leaving-soon.lock")) as mine:
        if not mine:
            print("LEAVING SOON: another leaving-soon --apply or --undo is running; nothing changed")
            return 1
        return run()


def ls_pins_now(pc, skey, rk):
    """where Plex shows one collection pinned now: (Recommended, Home, Friends' Home) as 0/1, or None when that can't be
    read. The read python-plexapi's Collection.visibility() makes; a collection never pinned has no Hub in the answer"""
    try:
        mc = pc.get(f"/hubs/sections/{skey}/manage", metadataItemId=rk)
    except RuntimeError:
        return None
    hubs = mc.get("Hub", [])
    if not mc or not isinstance(hubs, list) or not all(isinstance(h, dict) for h in hubs):
        return None
    hub = next((h for h in hubs if str(h.get("identifier") or "").endswith(f".{rk}")), None)
    if hub is None:
        return None if hubs else (0, 0, 0)
    return tuple(int(str(hub.get(k)).lower() in ("1", "true"))
                 for k in ("promotedToRecommended", "promotedToOwnHome", "promotedToSharedHome"))


def ls_promote(model, pc, conf, comp, apply, journal, now_ts):
    """plex_promote: pin the Leaving Soon collection of each Plex library in comp to Home, Friends' Home and/or
    Recommended (POST /hubs/sections/<id>/manage, the call python-plexapi's and Maintainerr's hub settings make).
    Only the collection this tool finds by its name, never smart; sent only when the wanted flags differ from the
    ones last sent, journaled; an undo (the same call with every flag 0) holds until plex_promote changes. Off
    (every flag false) sends nothing unless an earlier run turned one on. A pin with no clear answer is never sent again
    blind: the next run reads what Plex has first (ls_pins_now). -> (lines, failed)"""
    if isinstance(pc, MediaServerClient):
        return [], 0
    flags = ls_promote_flags(conf)
    path = state_path(model, LS_PROMOTE_STATE)
    pst = read_json_quiet(path)
    secs = pst.get("sections") if isinstance(pst, dict) and isinstance(pst.get("sections"), dict) else {}
    chash = stable_hash(list(flags))
    lines, failed, changed, seen = [], 0, False, set()
    words = lambda f: ", ".join(w for w, x in zip(("Recommended", "Home", "Friends' Home"), f) if x) or "nowhere"  # noqa: E731
    for n, c in comp.items():
        sec = c["section"]
        if sec["key"] in seen:
            continue
        seen.add(sec["key"])
        col = ls_find_collection(pc, sec, conf["collection"])
        if not col or col["smart"]:
            if any(flags):
                lines.append(f"plex_promote: {sec['title']} has no {conf['collection']!r} collection yet")
            continue
        old = secs.get(sec["key"]) if isinstance(secs.get(sec["key"]), dict) else {}
        same = old.get("rk") == col["rk"]
        before = tuple(old.get("flags") or (0, 0, 0)) if same else (0, 0, 0)
        if same and old.get("undone") and old.get("conf") == chash:
            if any(flags):
                lines.append(f"plex_promote: {sec['title']}: undone by you; change leaving_soon.plex_promote to pin "
                             "it again")
            continue
        if same and old.get("unclear"):
            before = ls_pins_now(pc, sec["key"], col["rk"])
            if before is None and old.get("conf") == chash:
                # a note, not a failure: the run that sent it failed already, and nothing here would end a daily one
                lines.append(f"plex_promote: note: the last pin of {conf['collection']!r} in {sec['title']} had no clear "
                             "answer, and Plex doesn't say where it is pinned: look in Plex. It is not sent again until "
                             "leaving_soon.plex_promote changes")
                continue
            if before == flags:
                lines.append(f"plex_promote: {conf['collection']!r} in {sec['title']} is pinned to {words(flags)}: the last "
                             "run's pin went through")
                if apply:
                    secs[sec["key"]] = {"rk": col["rk"], "flags": list(flags), "conf": chash, "at": int(now_ts)}
                    changed = True
                continue
        if before == flags:
            continue
        before = before or (0, 0, 0)              # not readable, and plex_promote changed since: the new wish is sent
        if not apply:
            lines.append(f"plex_promote: would pin {conf['collection']!r} in {sec['title']} to {words(flags)}")
            continue
        params = {"metadataItemId": col["rk"], "promotedToRecommended": flags[0], "promotedToOwnHome": flags[1],
                  "promotedToSharedHome": flags[2]}
        ok, _ = ls_plex_write(pc, journal, "POST", f"/hubs/sections/{sec['key']}/manage", params, ls_op="promote",
                              section=sec["key"], collection=conf["collection"], before=list(before), after=list(flags))
        if not ok:
            failed += 1
            lines.append(f"plex_promote: {'FAILED to pin' if ok is False else 'no clear answer to pinning'} "
                         f"{conf['collection']!r} in {sec['title']} (see the journal)")
            if ok is None:
                secs[sec["key"]] = {"rk": col["rk"], "flags": list(before), "conf": chash, "unclear": True,
                                    "at": int(now_ts)}
                changed = True
            continue
        secs[sec["key"]] = {"rk": col["rk"], "flags": list(flags), "conf": chash, "at": int(now_ts)}
        changed = True
        lines.append(f"plex_promote: {conf['collection']!r} in {sec['title']} pinned to {words(flags)}")
    if changed:
        write_json_atomic(path, {"sections": secs})
    return lines, failed


def _ls_undo_promote(model, args, conf, rows):
    """undo plex_promote: the same call with every flag 0, for the collection the journal pinned, while it is still
    the Leaving Soon collection. The next runs leave it unpinned until plex_promote changes."""
    pc = PlexClient(model.c["plex"])
    path = state_path(model, LS_PROMOTE_STATE)
    pst = read_json_quiet(path)
    secs = pst.get("sections") if isinstance(pst, dict) and isinstance(pst.get("sections"), dict) else {}
    journal = Journal(state_path(model, "journals", f"leaving-soon-undo-{now():%Y%m%d-%H%M%S}.jsonl"))
    failed = changed = 0
    for r in rows:
        skey = r["path"].split("/")[3]
        rk = str((r.get("body") or {}).get("metadataItemId") or "")
        col = ls_find_collection(pc, {"key": skey, "title": f"library {skey}"}, conf["collection"])
        if not col or col["smart"] or col["rk"] != rk:
            print(f"  library {skey}: the pinned collection is gone or renamed; left alone")
            continue
        if not args.apply:
            print(f"  would unpin {conf['collection']!r} in library {skey}")
            undo_row(f"{conf['collection']} (library {skey})", "pinned to Home / Recommended", "pinned", "unpinned")
            continue
        ok, _ = ls_plex_write(pc, journal, "POST", r["path"], {"metadataItemId": rk, "promotedToRecommended": 0,
                                                              "promotedToOwnHome": 0, "promotedToSharedHome": 0},
                              ls_op="promote", undo=True, section=skey, collection=conf["collection"],
                              before=r.get("after"), after=[0, 0, 0])
        if not ok:
            failed += 1
            print(f"  {fail_words(ok)}: unpinning {conf['collection']!r} in library {skey} (see the journal)")
            continue
        secs[skey] = {"rk": rk, "flags": [0, 0, 0], "conf": stable_hash(list(ls_promote_flags(conf))), "undone": True,
                      "at": int(time.time())}
        changed += 1
        print(f"  unpinned {conf['collection']!r} in library {skey}")
    if changed:
        write_json_atomic(path, {"sections": secs})
    return 1 if failed else 0


def leaving_soon_explain(model, args, conf, names):
    """leaving-soon --title NAME: read-only. Each title whose name matches, checked against its library's rules one
    by one (the first check that fails is why it isn't picked), with its Leaving Soon state. Writes nothing."""
    want = str(args.title).strip().lower()
    if not want:
        die("--title: a title (or part of one)")
    now_ts = time.time()
    groups = collections.OrderedDict()
    for n in names:
        groups.setdefault(ls_server(conf, n), []).append(n)
    clients = connect(model, names)
    missing = [n for n in names if n not in clients]
    if missing:
        die(f"{', '.join(missing)} could not be read")
    exact = any(str(it.get("title") or "").strip().lower() == want for n in names
                for it in clients[n][0].get("/movie" if clients[n][1] == "radarr" else "/series") or []
                if isinstance(it, dict))
    pick = (lambda n, it: str(it.get("title") or "").strip().lower() == want) if exact else \
        (lambda n, it: want in str(it.get("title") or "").lower())
    trace = {"want": pick, "out": {}}
    try:
        watch, seerr = _leaving_soon_inputs(model, conf, names, now_ts)
        more = _ls_more_inputs(model, conf, names, now_ts)
        comps = {}
        for srv, ns in groups.items():
            comps.update(leaving_soon_compute(model, clients, ls_client(model, srv), conf, ns, now_ts, watch, seerr,
                                              {"more": more, "trace": trace}))
    except RuntimeError as e:
        die(f"the rules could not be read ({redact(e)[:400]})")
    st = read_ls_state(model)
    found = 0
    for (n, k), tr in sorted(trace["out"].items()):
        it = comps[n]["items"].get(k) or {}
        found += 1
        cand = comps[n]["cands"].get(k)
        print(f"\n## {it.get('title')} ({it.get('year') or '?'}) in {n}: "
              + (f"PICKED: {cand['reason']}" if cand else f"not picked: {comps[n]['why'].get(k)}"))
        for check, ok, detail in tr:
            print(f"  {'ok  ' if ok else 'STOP'} {check}: {detail}")
        e = ((st["instances"].get(n) or {}).get("entries") or {}).get(k)
        h = ((st["instances"].get(n) or {}).get("held") or {}).get(k)
        if e:
            print(f"  state: {e.get('status')}, entered {_day(e.get('entered'))}, deadline {_day(e.get('deadline'))}"
                  + (f", stage as Efficient after {_day(e['shrink_at'])}" if _ts(e.get("shrink_at")) else ""))
        if h and not ls_hold_over(h, now_ts):
            print(f"  held out: {h.get('why') or 'taken out of the collection'}")
    print(f"LEAVING SOON TITLE: {found} title(s) match {args.title!r}. Nothing was written.")
    return 0 if found else 1


def _ls_undo_run(model, args, conf, rows):
    pc = PlexClient(model.c["plex"])
    names = sorted({r.get("instance_name") for r in rows if r.get("instance_name") in conf["libraries"]
                    and not model.protected(r.get("instance_name"))})
    secs = ls_sections(pc, model, conf, names) if names else {}
    st = read_ls_state(model)
    journal = Journal(state_path(model, "journals", f"leaving-soon-undo-{now():%Y%m%d-%H%M%S}.jsonl"))
    now_ts = time.time()
    done = gone = invalid = failed = changed = 0
    cols, mid, touched = {}, None, set()
    for r in reversed(rows):
        n = r.get("instance_name")
        if n not in secs:
            invalid += 1
            continue
        sec = secs[n]
        if sec["key"] not in cols:
            cols[sec["key"]] = ls_find_collection(pc, sec, conf["collection"])
        col = cols[sec["key"]]
        m = re.match(r"^/library/collections/(\d+)/items(?:/(\d+))?\Z", r.get("path") or "")
        mc = re.match(r"^server://[A-Za-z0-9-]+/com\.plexapp\.plugins\.library/library/metadata/(\d+)\Z",
                      str((r.get("body") or {}).get("uri") or ""))
        rk = (m.group(2) if m and m.group(2) else None) or (mc.group(1) if mc else None)
        if r.get("collection", conf["collection"]) != conf["collection"] and not r.get("undo"):
            invalid += 1
            continue
        if not col or not rk or (m and m.group(1) != col["rk"]) or (not m and not r.get("ls_create")):
            invalid += 1 if col else 0
            gone += 0 if col else 1
            continue
        inst = st["instances"].setdefault(n, {"entries": {}, "held": {}})
        e = inst["entries"].get(r["key"])
        if r["ls_op"] == "add":
            if rk not in col["members"]:
                changed += 1
                continue
            if args.apply:
                ok, _ = ls_plex_write(pc, journal, "DELETE", f"/library/collections/{col['rk']}/items/{rk}", {},
                                      ls_op="remove", undo=True, instance_name=n, key=r["key"], title=r.get("title"))
                if not ok:
                    failed += 1
                    continue
                col["members"].discard(rk)
                if e:
                    e.update(status="removed", left_at=int(now_ts), left_why="undo")
                inst["held"][r["key"]] = {"at": int(now_ts), "rules": leaving_soon_rules_hash(conf, n), "why": "undo"}
        else:
            if rk in col["members"]:
                changed += 1
                continue
            if args.apply:
                if mid is None:
                    mid = str(pc.get("/").get("machineIdentifier") or "")
                ok, _ = ls_plex_write(pc, journal, "PUT", f"/library/collections/{col['rk']}/items",
                                      {"uri": _ls_uri(mid, rk)}, ls_op="add", undo=True, instance_name=n,
                                      key=r["key"], title=r.get("title"))
                if not ok:
                    failed += 1
                    continue
                col["members"].add(rk)
                ent = _ts(r.get("entered")) or int(now_ts)
                inst["entries"][r["key"]] = dict(e or {}, title=r.get("title"), rk=rk, entered=ent,
                                                 deadline=int(ent + ls_grace_secs(conf)),
                                                 status="in", warned=False)
                ls_reentered(inst["entries"][r["key"]], conf, ent)
                inst["held"].pop(r["key"], None)
        touched.add(n)
        done += 1
        print(f"  {'' if args.apply else 'would '}{'take out' if r['ls_op'] == 'add' else 'put back'}: {r.get('title')}")
        undo_row(r.get("title"), "Leaving Soon collection", "in" if r["ls_op"] == "add" else "out",
                 "taken out (held out)" if r["ls_op"] == "add" else LS_PUT_BACK)
    if args.apply and touched:
        write_ls_state(model, {n: st["instances"][n] for n in touched}, now_ts)
    print(f"LEAVING SOON UNDO: {done} {'undone' if args.apply else 'would be undone (add --apply)'}"
          + (f"; {changed} left alone (changed since)" if changed else "") + (f"; {gone} collection gone" if gone else "")
          + (f"; {invalid} journal row(s) ignored" if invalid else "") + (f"; {failed} FAILED" if failed else "")
          + ". A collection the run created stays; nothing is deleted.")
    if args.apply and os.path.exists(journal.path):
        print(f"journal: {journal.path}")
    return 1 if failed else 0


def ls_rows_in_collection(model, conf, name, rows, entries):
    """1.3.1: of the titles plan would unmonitor, those that are in the collection now -> (rows, notes). One taken out by hand
    is kept from that moment, as the delete has it (ls_not_in_collection), not from the next sync. A collection that can't be
    read offers none. Reads the media server, and only when there is a title to look for"""
    if not rows:
        return [], []
    try:
        pc = ls_client(model, ls_server(conf, name))
        sec = ls_sections(pc, model, conf, [name])[name]
        comp, read = {"section": sec, "plex": ls_plex_section(pc, sec)}, {}
        why = {r["key"]: ls_not_in_collection(model, conf, name, r["key"], entries[r["key"]], comp, read) for r in rows}
        unread = next((x for x in read.values() if isinstance(x, str)), "")
    except (RuntimeError, Abort, OSError, ValueError, AttributeError, KeyError, TypeError) as e:
        why, unread = {}, f"the {conf['collection']!r} collection couldn't be read just now ({redact(str(e))[:100]})"
    if unread:
        return [], [f"leaving soon: {plural_n(len(rows), 'title')} past the grace deadline not offered: {unread}"]
    out = [r for r in rows if why[r["key"]]]
    return [r for r in rows if not why[r["key"]]], [f"leaving soon: {plural_n(len(out), 'title')} past the grace deadline not offered: "
                                                   f"no longer in the {conf['collection']!r} collection"] if out else []


def leaving_soon_unmonitor(model, name, app, live, now_ts=None):
    """plan's "unmonitor" op for one instance -> (rows, notes): titles whose grace deadline passed while in the
    collection, still monitored, with the same external id, not in Keep now, and still in the collection now (1.3.1). Only
    from a collection sync newer than LS_SYNC_FRESH (it re-checked the rules and watch history)."""
    conf = leaving_soon_conf(model)
    if not conf["enabled"] or not conf["unmonitor"] or name not in conf["libraries"] or model.protected(name):
        return [], []
    now_ts = now_ts or time.time()
    inst = read_ls_state(model)["instances"].get(name) or {}
    entries = inst.get("entries") or {}
    due = {k: e for k, e in entries.items() if e.get("status") == "in" and _ts(e.get("deadline")) and
           e["deadline"] <= now_ts}
    if not due:
        return [], []
    synced = _ts(inst.get("synced_at"))
    if not synced or not -3600 <= now_ts - synced <= LS_SYNC_FRESH:      # an hour ahead at most: a clock that was set back a little
        return [], [f"leaving soon: {len(due)} title(s) past their grace deadline, but the last good collection sync "
                    f"is {'missing' if not synced else _day(synced)}: run leaving-soon --apply first (it re-checks the "
                    "rules), then plan again"]
    by_id = {it["id"]: it for it in live.get("items") or []}
    held, rh = inst.get("held") or {}, leaving_soon_rules_hash(conf, name)
    rows = []
    for k, e in sorted(due.items(), key=lambda kv: (kv[1].get("deadline") or 0, str(kv[1].get("title")))):
        it = by_id.get(e.get("id"))
        if not it or ls_key(app, it) != k or not it.get("monitored"):
            continue
        # monitored again since an Apply unmonitored it (by hand, or by Undo's Restore…): kept, as its delete has it
        ours = e.get("unmonitored_seasons") if isinstance(e.get("unmonitored_seasons"), list) else \
            e.get("seasons") if e.get("unmonitored_at") else []
        wait = e.get("tier_wait") or []             # it matches only by the disk tier it entered under (ls_tier_stays)
        if e.get("unmonitored_at") and "seasons" not in e or wait is True:
            continue
        h = held.get(k) or {}
        if h.get("keep") or h and h.get("rules") == rh and not ls_hold_over(h, now_ts):     # Keep on the page, or held: never offered
            continue
        if _overlay_variant(model, name, app, it, any_keep=True) == "Keep":
            continue
        row = {"id": it["id"], "key": k, "title": it.get("title"), "year": it.get("year"),
               "entered": e.get("entered"), "deadline": e.get("deadline"), "reason": e.get("reason")}
        if "seasons" in e and app == "sonarr":
            # per_season: only the entry's seasons that are still monitored; the series itself stays monitored
            row["seasons"] = ls_monitored_seasons(it, [s for s in e["seasons"] if s not in (ours or []) and s not in wait])
            if not row["seasons"]:
                continue
        rows.append(row)
    return ls_rows_in_collection(model, conf, name, rows, entries)


def ls_mark_unmonitored(model, name, rows, now_ts=None):
    """after apply: the state remembers when each title was unmonitored (the next sync takes it out of the
    collection, as "unmonitored")"""
    now_ts = now_ts or time.time()
    with _run_lock(state_path(model, "leaving-soon.lock"), wait=120) as mine:     # never beside a leaving-soon run
        if not mine:
            print(f"  note: Leaving Soon was running, so the unmonitor time of {len(rows)} title(s) in {name} was not "
                  "recorded; its next run sees them as unmonitored in Radarr/Sonarr")
            return
        st = read_ls_state(model)
        inst = st["instances"].get(name)
        if not inst:
            return
        for r in rows:
            e = inst["entries"].get(r.get("key"))
            if e:
                e["unmonitored_at"] = int(now_ts)
                ls_note_unmonitored(e, r.get("seasons"))
        write_ls_state(model, {name: inst}, now_ts)


# ================================================================= Leaving Soon: delete, Seerr clear, more rules
# Read-only rules added to the matching: free-disk tiers, the arr's
# keep tags, Jellyfin/Emby favorites, Seerr aliases (skip_requested_days, skip_requesters) and per-season judging.
# And one destructive step, only by a button the owner presses: after the grace period, delete the titles that still
# match (ls-delete), behind a danger confirm, a cap per confirm and the arrs' recycle-bin check; never scheduled, never
# automatic, journaled (attempt -> ok/error/unknown), no undo (the arr's recycle bin). Seerr's request for a deleted or
# unmonitored title may be cleared (seerr_write: two exact DELETE shapes). Keys stay in this process.
LS_DELETE_DEFAULTS = {"enabled": False, "max_per_batch": 10, "allow_protected": False, "add_import_exclusion": False}
LS_DELETE_HARD_MAX = 50
LS_KEEP_TAGS = ("keep",)
LS_SHOWN_RX = re.compile(r"^([A-Za-z0-9_.-]{1,100}:(?:tmdb|tvdb):\d{1,10})=("
                         r"\d{1,5}(?::(?:\d{1,18}|unknown))?(?:,\d{1,5}(?::(?:\d{1,18}|unknown))?){0,199}|size:(?:\d{1,18}|unknown))\Z")
LS_SEL_RX = re.compile(r"^([A-Za-z0-9_.-]{1,100}):((?:tmdb|tvdb):\d{1,10})\Z")
SEERR_CLEAR_SHAPES = (re.compile(r"^/api/v1/request/\d{1,9}\Z"), re.compile(r"^/api/v1/media/\d{1,9}\Z"))
LS_UNDERSTOOD = "I understand the files are deleted"
LS_NO_RECYCLE = "no recycle bin: this can't be undone"
LS_SEERR_UNDERSTOOD = "I understand its Seerr requests are deleted"     # Clear in Seerr…'s own tick box


def ls_delete_conf(d):
    """leaving_soon.delete merged over the defaults (off; 10 per confirm, never more than 50)"""
    d = {k: v for k, v in (d or {}).items() if not str(k).startswith("_")} if isinstance(d, dict) else {}
    out = dict(LS_DELETE_DEFAULTS, **{k: v for k, v in d.items() if k in LS_DELETE_DEFAULTS and v is not None})
    try:
        out["max_per_batch"] = max(1, min(int(out["max_per_batch"]), LS_DELETE_HARD_MAX))
    except (TypeError, ValueError):
        out["max_per_batch"] = LS_DELETE_DEFAULTS["max_per_batch"]
    out["enabled"] = out["enabled"] is True
    out["allow_protected"] = out["allow_protected"] is True
    out["add_import_exclusion"] = out["add_import_exclusion"] is True
    return out


def ls_lib_aliases(lib):
    """skip_requested_days and skip_requesters are the Seerr rules' other names (not_requested_within_days,
    keep_requested_by): one set of checks reads them"""
    if lib.get("skip_requested_days") is not None and lib.get("not_requested_within_days") is None:
        lib["not_requested_within_days"] = lib["skip_requested_days"]
    sr = lib.get("skip_requesters")
    if isinstance(sr, list) and sr:
        have = list(lib.get("keep_requested_by") or [])
        lib["keep_requested_by"] = have + [x for x in sr if x not in have]
    return lib


def ls_feature_conf_errors(c):
    """config problems in leaving_soon.delete, the new library rules, detect_deletions"""
    errs = []
    ls = c.get("leaving_soon") if isinstance(c.get("leaving_soon"), dict) else {}
    d = ls.get("delete")
    if d is not None:
        if not isinstance(d, dict):
            errs.append('leaving_soon.delete must be {"enabled": false, "max_per_batch": 10}')
        else:
            bad = sorted(k for k in d if not str(k).startswith("_") and k not in LS_DELETE_DEFAULTS)
            if bad:
                errs.append(f"unknown leaving_soon.delete key(s) {bad}")
            for k in ("enabled", "allow_protected", "add_import_exclusion"):
                if d.get(k) is not None and not isinstance(d[k], bool):
                    errs.append(f"leaving_soon.delete.{k} must be true or false")
            mx = d.get("max_per_batch")
            if mx is not None and (isinstance(mx, bool) or not isinstance(mx, int) or not 1 <= mx <= LS_DELETE_HARD_MAX):
                errs.append(f"leaving_soon.delete.max_per_batch must be a whole number from 1 to {LS_DELETE_HARD_MAX}")
    insts = c.get("instances") or {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    for n, lib in libs.items():
        if str(n).startswith("_") or not isinstance(lib, dict):
            continue
        where = f"leaving_soon.libraries.{n}"
        dt = lib.get("disk_tiers")
        if dt is not None and not (isinstance(dt, list) and dt and all(
                isinstance(t, list) and len(t) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                          for x in t) and 0 < t[0] < 100 and t[1] > 0 for t in dt)):
            errs.append(f"{where}.disk_tiers is a list of [free % below, days], e.g. [[5, 15], [10, 30], [20, 60]]")
        for k in ("keep_tags", "skip_requesters"):
            v = lib.get(k)
            if v is not None and not (isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)):
                errs.append(f"{where}.{k} is a list of " + ("arr tag names" if k == "keep_tags" else "Seerr user names"))
        for k in ("skip_favorites", "per_season"):
            if lib.get(k) is not None and not isinstance(lib[k], bool):
                errs.append(f"{where}.{k} must be true or false")
        v = lib.get("skip_requested_days")
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
            errs.append(f"{where}.skip_requested_days must be a number of days above 0")
        if lib.get("per_season") is True and (insts.get(n) or {}).get("app") not in (None, "sonarr"):
            errs.append(f"{where}.per_season is for a Sonarr library (a movie has no seasons)")
        if ls.get("enabled") is True and (lib.get("skip_requested_days") or lib.get("skip_requesters")) and \
                not c.get("seerr"):
            errs.append(f"{where} has Seerr rules but the config has no seerr block")
        errs += ls_more_lib_errors(c, ls, where, lib, (insts.get(n) or {}).get("app"))
        errs += ls_prop_lib_errors(lib, where, (insts.get(n) or {}).get("app"))
    dd = c.get("detect_deletions")
    if dd is not None:
        if not isinstance(dd, dict):
            errs.append('detect_deletions must be {"max_per_run": 20}')
        else:
            bad = sorted(k for k in dd if not str(k).startswith("_") and k not in DETECT_DELETIONS_DEFAULTS)
            if bad:
                errs.append(f"unknown detect_deletions key(s) {bad}")
            mx = dd.get("max_per_run")
            if mx is not None and (isinstance(mx, bool) or not isinstance(mx, int) or not 1 <= mx <= 200):
                errs.append("detect_deletions.max_per_run must be a whole number from 1 to 200")
            ins = dd.get("instances")
            if ins is not None and not (isinstance(ins, list) and all(isinstance(x, str) and x in insts for x in ins)):
                errs.append("detect_deletions.instances is a list of the config's Radarr/Sonarr instance names")
    return errs


def ls_more_lib_errors(c, ls, where, lib, app):
    """one library's watchlist, per-user, order, size, free-space target, Sonarr status and franchise rules"""
    errs, on = [], ls.get("enabled") is True
    for k in ("skip_watchlisted", "keep_until_requester_watched"):
        if lib.get(k) is not None and not isinstance(lib[k], bool):
            errs.append(f"{where}.{k} must be true or false")
    ra = lib.get("require_all_users_watched")
    if ra is not None and ra != "all" and not (isinstance(ra, list) and ra and len(ra) <= 50 and all(
            isinstance(x, str) and x.strip() and len(x) <= 100 for x in ra)):
        errs.append(f'{where}.require_all_users_watched is "all" or a list of user names (as Tautulli, Jellyfin or '
                    'Emby shows them)')
    ob = lib.get("order_by")
    if ob is not None and ob not in LS_ORDER_BY:
        errs.append(f"{where}.order_by is one of {', '.join(LS_ORDER_BY)} (default activity)")
    for k in ("min_size_gb", "free_target_gb", "keep_franchise_watched_days"):
        if lib.get(k) is not None and not _ls_days_ok(lib[k], 0, strict=True):
            errs.append(f"{where}.{k} must be a number above 0")
    fp = lib.get("free_target_percent")
    if fp is not None and not (_ls_days_ok(fp, 0, strict=True) and fp < 100):
        errs.append(f"{where}.free_target_percent must be a number above 0 and below 100")
    if lib.get("free_target_gb") is not None and fp is not None:
        errs.append(f"{where}: set free_target_gb or free_target_percent, not both")
    st = lib.get("sonarr_status")
    if st is not None and st not in LS_SONARR_STATUS:
        errs.append(f"{where}.sonarr_status is one of {', '.join(LS_SONARR_STATUS)}")
    if st not in (None, "any") and app not in (None, "sonarr"):
        errs.append(f"{where}.sonarr_status is for a Sonarr library")
    if lib.get("keep_franchise_watched_days") is not None and app not in (None, "radarr"):
        errs.append(f"{where}.keep_franchise_watched_days is for a Radarr library (a movie collection)")
    if on and (lib.get("skip_watchlisted") or lib.get("keep_until_requester_watched")) and not c.get("seerr"):
        errs.append(f"{where} reads Seerr (watchlists or requesters) but the config has no seerr block")
    if on and (lib.get("keep_until_requester_watched") or ra is not None) and ls_lib_server(c, lib) == "plex" \
            and not c.get("tautulli"):
        # a Jellyfin or Emby library reads each user's own played state from the server instead
        errs.append(f"{where} has per-user rules: in a Plex library they read each user's plays from Tautulli, and "
                    "the config has no tautulli block")
    return errs


def ls_prop_lib_errors(lib, where, app):
    """one library's tag schedules, newest-episodes keep, favorites allowlist and fixed properties"""
    errs = []
    strs = lambda v: isinstance(v, list) and v and len(v) <= 100 and all(        # noqa: E731
        isinstance(x, str) and x.strip() and len(x) <= 100 for x in v)
    ts = lib.get("tag_schedules")
    if ts is not None and not (isinstance(ts, dict) and ts and all(
            str(k).startswith("_") or (str(k).strip() and _ls_days_ok(v, 0, strict=True)) for k, v in ts.items())):
        errs.append(f'{where}.tag_schedules maps an app tag to days, e.g. {{"7d": 7, "30d": 30}}')
    kl = lib.get("keep_latest_episodes")
    if kl is not None:
        if isinstance(kl, bool) or not isinstance(kl, int) or kl < 1:
            errs.append(f"{where}.keep_latest_episodes must be a whole number, at least 1")
        if app not in (None, "sonarr") or lib.get("per_season") is not True:
            errs.append(f"{where}.keep_latest_episodes is for a Sonarr library with per_season: true (seasons are "
                        "what leaves)")
    fu = lib.get("favorites_users")
    if fu is not None:
        if not strs(fu):
            errs.append(f"{where}.favorites_users is a list of Jellyfin/Emby user names")
        if lib.get("skip_favorites") is not True:
            errs.append(f"{where}.favorites_users needs skip_favorites: true")
    for k in ("rating_below", "rating_above"):
        if lib.get(k) is not None and not _ls_days_ok(lib[k], 0, strict=True):
            errs.append(f"{where}.{k} must be a number above 0 (the rating's own scale)")
    rs = lib.get("rating_source")
    if rs is not None and (rs not in LS_RATING_SOURCES or app == "sonarr"):
        errs.append(f"{where}.rating_source is one of {', '.join(LS_RATING_SOURCES)} (Radarr; Sonarr has one rating)")
    for k in ("genres_in", "genres_not_in", "labels_in", "labels_not_in"):
        if lib.get(k) is not None and not strs(lib[k]):
            errs.append(f"{where}.{k} is a list of names")
    ri = lib.get("resolution_in")
    if ri is not None and not (strs(ri) and all(str(x).lower() in LS_RESOLUTIONS for x in ri)):
        errs.append(f"{where}.resolution_in is a list of {', '.join(LS_RESOLUTIONS)}")
    vc = lib.get("video_codec_in")
    if vc is not None and not (strs(vc) and all(ls_codec(x) for x in vc)):
        errs.append(f"{where}.video_codec_in is a list of codecs: {', '.join(sorted(set(LS_CODECS.values())))}")
    if lib.get("skip_in_playlists") is not None and not isinstance(lib["skip_in_playlists"], bool):
        errs.append(f"{where}.skip_in_playlists must be true or false")
    sc = lib.get("skip_in_collections")
    if sc is not None and sc is not True and sc is not False and not strs(sc):
        errs.append(f"{where}.skip_in_collections is true (any other collection) or a list of collection names")
    return errs


def ls_keep_tagged(it, extra):
    """the keep tag a title carries in the arr (keep_tags, default "keep"), or ''. None: it carries a tag the arr's own
    tag list has no name for, which may be one"""
    names, keep = extra.get("tag_names") or {}, extra.get("keep_tags") or set()
    labs = [names.get(t) for t in it.get("tags") or []] if keep else []
    return next((x for x in labs if x in keep), "" if all(labs) else None)


def ls_free_pct(cli):
    """the lowest free share (%) of the disks under the library's root folders, as the arr reports them (/rootfolder
    and /diskspace, the readings the Disk Space panel and the history roll-up use) -> % or None when unknown"""
    fs = ls_free_space(cli)
    return round(100.0 * fs[0] / fs[1], 1) if fs else None


LS_PLAY_UNKNOWN = math.inf        # a play whose date nobody knows, in ls_franchise: it counts as one now


def ls_franchise(items, plex, watch, by_item=False, others=None):
    """keep_franchise_watched_days: {Radarr collection tmdb id: [(movie id, title, last play)]} for the movies in a
    collection (last play: Tautulli or a media server, whichever is later; None when never). by_item: the library's
    server is Plex, so Tautulli's rows are looked up by its item too. others (1.2.8): the other media servers' plays
    (ls_other_plays), as ls_judge counts them. A play without a date and one that can't be known: LS_PLAY_UNKNOWN"""
    out = collections.defaultdict(list)
    for it in items or []:
        col = (it.get("collection") or {}).get("tmdbId") if isinstance(it, dict) and \
            isinstance(it.get("collection"), dict) else None
        if not _plain_int(col) or not col:
            continue
        key = ls_key("radarr", it) or ""
        p = plex.get(key) or {}
        w = _watch_lookup(watch, "radarr", it.get("title"), it.get("year"), p.get("rk") if by_item else None) \
            if watch else None
        rows = p.get("rows") or [p]
        last = max([x for x in ((w or {}).get("last"), *(r.get("last") for r in rows)) if x] or [0]) or None
        dark = any(r.get("unread") for r in rows) or not last and any(r.get("played") for r in rows)
        last = max(last or 0, p.get("last") or 0) or None
        for srv, d in (others or {}).items():
            for r in d.get(key) or []:
                dark = dark or r.get("unread") or r.get("undated") or r.get("played") and not r.get("last")
                seen = ((watch or {}).get(_plex_key(r.get("rk"))) or {}).get("last") if srv == "plex" else None
                last = max(last or 0, r.get("last") or 0, seen or 0) or None
        if dark:
            last = LS_PLAY_UNKNOWN
        out[int(col)].append((it.get("id"), it.get("title"), last))
    return dict(out)


def disk_of_folder(path, disks):
    """the /diskspace row that holds the folder (the longest path it lies under), or None"""
    rp, best, long = str(path or "").rstrip("/") + "/", None, 0
    for x in disks:
        dp = str(x.get("path") or "").rstrip("/") + "/"
        if rp.startswith(dp) and len(dp) > long:
            best, long = x, len(dp)
    return best


LS_SAME_FREE = 50 * 1000 * 1000     # two readings of one disk, moments apart


def ls_free_space(cli):
    """(free bytes, total bytes) of the disk under the library's root folders with the lowest free share, as the
    arr reports them -> or None when unknown. A list can leave the library's mount out, and then "/" is the container's
    own disk (seen on a real Sonarr, 1.1.8): "/" counts for a folder below it only with the folder's own free space"""
    roots = [r for r in cli.get("/rootfolder") or [] if isinstance(r, dict) and r.get("path")]
    disks = [x for x in cli.get("/diskspace") or [] if isinstance(x, dict)]
    pcts = []
    for r in roots:
        best = disk_of_folder(r["path"], disks)
        tot = (best or {}).get("totalSpace")
        free = (best or {}).get("freeSpace")
        own = r.get("freeSpace")
        if best and not str(best.get("path") or "").rstrip("/") and str(r["path"]).rstrip("/") and not (
                isinstance(own, (int, float)) and isinstance(free, (int, float)) and abs(own - free) <= LS_SAME_FREE):
            continue
        if isinstance(tot, (int, float)) and tot > 0 and isinstance(free, (int, float)) and free >= 0 and \
                not isinstance(tot, bool) and not isinstance(free, bool):
            pcts.append((free / tot, free, tot))
    return min(pcts)[1:] if pcts else None


LS_TIER_SLACK = 2              # % free above its tier's line before a title that entered below it is judged without the tier


def ls_disk_tier(lib, pct):
    """the tightest of the library's disk_tiers that applies at pct % free: (X, Y), or None"""
    return next(((x, y) for x, y in sorted((float(t[0]), float(t[1])) for t in lib.get("disk_tiers") or [])
                 if pct is not None and pct < x), None)


def ls_tier_days(lib, tier):
    """the library's rules with that tier's days"""
    out = dict(lib)
    for k in ("watched_more_than_days", "never_played_added_more_than_days"):
        if out.get(k):
            out[k] = min(float(out[k]), tier[1])
    return out


def ls_entry_tier(lib, e, pct):
    """the tier an entry is still judged by (1.3.0, F13-6), or None: the one it entered under, until free space is
    LS_TIER_SLACK points over its line, and as long as free space can't be read. An entry from before 1.3.0 doesn't say:
    the tightest one while free space can't be read. A tier that is no longer in the config is none"""
    tiers = [(float(t[0]), float(t[1])) for t in lib.get("disk_tiers") or []]
    if "tier" not in e:
        return min(tiers, default=None) if pct is None else None
    t = tuple(float(x) for x in e["tier"] or ())
    return t if t in tiers and (pct is None or pct < t[0] + LS_TIER_SLACK) else None


def ls_tier_stays(judge, lib, entries, extra, plex, row):
    """the entries that still match only by the tier they entered under (ls_entry_tier) -> {key: their row, "wait": True, or
    the seasons only the tier matches}. They stay in the collection with their date; nothing of them is unmonitored or
    deleted until today's rules match again. lib: the library's own rules; judge(item, rules, extra) and row as in compute"""
    out = {}
    for k, (e, it, cand) in entries.items():
        tier = ls_entry_tier(lib, e, extra.get("free_pct"))
        if not tier or cand and not cand.get("seasons"):
            continue
        ex = dict(extra, _seasons={}, _last={}, _rule={}, _trace=None)
        ok, reason, sk = judge(it, ls_tier_days(lib, tier), ex)
        if not ok:
            continue
        r = row(k, it, reason, sk, ex)
        more = [s for s in r.get("seasons") or [] if s not in cand["seasons"]] if cand else True
        if more:
            if cand:                    # today's seasons and these: the row's play is the newer of the two
                r = dict(r, seasons=sorted({*cand["seasons"], *more}), last=max(r["last"] or 0, cand["last"] or 0) or None)
            out[k] = dict(r, wait=more)
    return out


def ls_disk_tier_lib(lib, pct, notes):
    """disk_tiers [[X, Y], ...]: below X % free the library's day rules become Y days (the tightest tier that applies;
    never longer than the library's own rule). Unknown free space: the normal rules."""
    if pct is None:
        notes.append("disk_tiers: free space unknown (Radarr/Sonarr's /diskspace has no disk for the root folder); the "
                     "normal rules apply, and titles already in Leaving Soon stay as they are")
        return lib
    hit = ls_disk_tier(lib, pct)
    if not hit:
        return lib
    out = ls_tier_days(lib, hit)
    notes.append(f"disk_tiers: {pct:g}% free is below {hit[0]:g}%: the rules use {hit[1]:g} days")
    return out


def ms_favorites(mc, sec, only_users=None):
    """Jellyfin/Emby: the movie or series ids any enabled user marked a favorite (a season's or an episode's favorite
    counts for its series). only_users (favorites_users): only these users' favorites count, by user name, any case
    (compared in memory, never stored). Ids only; never who."""
    show = sec["type"] != "movie"
    out = set()
    want = {str(x).strip().lower() for x in only_users or [] if str(x).strip()} if only_users else None
    for u in mc.users():
        if want is not None and str(u.get("Name") or "").strip().lower() not in want:
            continue
        for x in mc.user_items(str(u["Id"]), ParentId=sec["key"], Recursive="true", Filters="IsFavorite",
                               IncludeItemTypes="Series,Season,Episode" if show else "Movie", EnableUserData="true"):
            ud = x.get("UserData") if isinstance(x.get("UserData"), dict) else {}
            if ud.get("IsFavorite") is False:
                continue
            iid = x.get("SeriesId") if show and x.get("Type") in ("Season", "Episode") else x.get("Id")
            if iid:
                out.add(str(iid))
    return out


def ms_ls_tags(mc, sec, names):
    """labels_in / labels_not_in on Jellyfin/Emby: {tag (lower case): {movie or series id}} for the named tags of one
    library, from each item's Tags (the server's own word for Plex's labels). A tag no item has holds nothing."""
    want = {str(x).strip().lower() for x in names if str(x).strip()}
    out = {w: set() for w in want}
    typ = "Movie" if sec["type"] == "movie" else "Series"
    for x in mc.items("/Items", ParentId=sec["key"], Recursive="true", IncludeItemTypes=typ, Fields="Tags"):
        for t in x.get("Tags") or [] if isinstance(x.get("Tags"), list) else []:
            t = str(t).strip().lower()
            if t in want and x.get("Id"):
                out[t].add(str(x["Id"]))
    return out


def ms_ls_playlists(mc):
    """skip_in_playlists on Jellyfin/Emby: the movie and series ids on any playlist of any enabled user (an episode
    counts for its series). Playlists belong to their users, so every user the API key sees is read. Raises when
    there are more than LS_PLAYLISTS_MAX playlists (not all read)."""
    out, seen = set(), set()
    for u in mc.users():
        uid = str(u["Id"])
        for pl in mc.user_items(uid, IncludeItemTypes="Playlist", Recursive="true"):
            pid = str(pl.get("Id") or "")
            if not MS_ID_RX.match(pid) or pid in seen:
                continue
            seen.add(pid)
            if len(seen) > LS_PLAYLISTS_MAX:
                raise RuntimeError(f"{mc.label}: more than {LS_PLAYLISTS_MAX} playlists; not all read")
            for m in mc.items(f"/Playlists/{pid}/Items", userId=uid):
                iid = m.get("SeriesId") if m.get("Type") in ("Episode", "Season") else m.get("Id")
                if iid:
                    out.add(str(iid))
    return out


def ms_ls_other_collections(mc, names, own, met=None):
    """skip_in_collections on Jellyfin/Emby: {movie or series id: collection name} for the server's collections
    (BoxSets, server-wide) other than Leaving Soon's own (own): all of them (names True) or only the named ones.
    Members are read in a user's view, as ms_find_collection reads them. met: as ls_plex_other_collections has it."""
    want = None if names is True else {str(x).strip().lower() for x in names or []}
    rows = list(mc.items("/Items", IncludeItemTypes="BoxSet", Recursive="true"))
    if len(rows) > LS_COLLECTIONS_MAX:
        raise RuntimeError(f"{mc.label}: more than {LS_COLLECTIONS_MAX} collections; not all read")
    try:
        uid = mc.user_id()
    except RuntimeError:
        uid = None
    out = {}
    for c in rows:
        t = str(c.get("Name") or "").strip()
        cid = str(c.get("Id") or "")
        if t.lower() == str(own or "").strip().lower() or not MS_ID_RX.match(cid) or \
                (want is not None and t.lower() not in want):
            continue
        for m in (mc.user_items(uid, ParentId=cid) if uid else mc.items("/Items", ParentId=cid)):
            iid = m.get("SeriesId") if m.get("Type") in ("Episode", "Season") else m.get("Id")
            if iid:
                out.setdefault(str(iid), t)
                if met is not None:
                    met.add(t.lower())
    return out


def ls_keeps_nothing(lib, sec, extra, items, ms, met):
    """1.2.8 (L3-9): the labels, collections and tags the owner's rules keep titles by that no title has (renamed, or gone with a
    library made again): a sentence each. A list that couldn't be read never gets here, it stops the run. met: the names of the
    collections that hold something. The tool's own tag ("keep") is no news before its first use"""
    def names(k):
        return [str(x).strip() for x in (lib.get(k) if isinstance(lib.get(k), list) else None) or [] if str(x).strip()]
    word, where = "tag" if ms else "label", (sec or {}).get("title")
    out = [f"No {word} {x!r} in {where}: it keeps nothing." for x in names("labels_not_in")
           if not (extra.get("labels") or {}).get(x.lower())]
    out += [f"No collection {x!r} that holds a title{'' if ms else f' of {where}'}: it keeps nothing."
            for x in names("skip_in_collections") if x.lower() not in met]
    if "tag_names" in extra or items is not None:
        used = {(extra.get("tag_names") or {}).get(t) for it in items or [] if isinstance(it, dict) for t in it.get("tags") or []}
        out += [f"No title in {where} has the tag {x!r}: it keeps nothing." for x in names("keep_tags")
                if x.lower() not in used and x.lower() not in LS_KEEP_TAGS]
    return out


def ms_user_plays(mc, secs, days, now_ts):
    """the per-user rules on Jellyfin/Emby: each enabled user's own played state (UserData LastPlayedDate) in these
    libraries -> ({watch key: {"last", "users": {user hash: last}}}, [each user who played something in the window:
    a frozenset of their name's hash]), ls_user_plays' shape. The server keeps each user's last play of a title, not
    a log, so a title a user played counts whenever that was; "all users" are the ones who played anything in the
    window (an account nobody uses doesn't hold every title). A play the server has no date for doesn't count (fail
    closed: the title stays), nor does one stopped halfway (IsPlayed): these rules keep a title until it is watched. In memory only: names are hashed, never written."""
    cut = now_ts - float(days) * 86400
    plays, people = {}, []
    for u in mc.users():
        h = _ls_user_hash(u.get("Name") or u["Id"])
        any_ = False
        for sec in secs:
            typ = "Movie" if sec["type"] == "movie" else "Episode"
            for x in mc.user_items(str(u["Id"]), ParentId=sec["key"], Recursive="true", IncludeItemTypes=typ,
                                   Filters="IsPlayed", Fields="ProductionYear", EnableUserData="true"):
                ud = x.get("UserData") if isinstance(x.get("UserData"), dict) else {}
                ts = _ms_ts(ud.get("LastPlayedDate"))
                if not (ud.get("Played") or ud.get("PlayCount")) or not ts:
                    continue
                k = _watch_key("movie", x.get("Name"), x.get("ProductionYear")) if typ == "Movie" else \
                    _watch_key("show", x.get("SeriesName"))
                if k is None:
                    continue
                any_ = any_ or ts >= cut
                e = plays.setdefault(k, {"last": 0, "users": {}})
                e["last"] = max(e["last"], ts)
                e["users"][h] = max(e["users"].get(h, 0), ts)
        if any_:
            people.append(frozenset({h}))
    return plays, people


def ls_ms_season_play(d, r):
    """ms_ls_section: one played episode into its series' {season: {"last", "played"}}"""
    sn = r.get("season")
    if not _plain_int(sn):
        return
    e = d.setdefault(sn, {"last": 0, "played": False, "unfinished": True})
    e["unfinished"] = e["unfinished"] and not r.get("finished")
    e["last"] = max(e["last"], r.get("last") or 0)
    e["played"] = True


def ls_season_data(cli, pc, it, p):
    """per_season: {season: {"last", "played", "added"}}. added: the newest episode file of the season (Sonarr's
    dateAdded); last/played: the media server's season (Plex: the season's lastViewedAt; Jellyfin/Emby: any user's
    played episodes of it). unlisted: why the media server's plays of a season with files aren't known: it doesn't list
    the season, or lists fewer episodes than Sonarr has files (not scanned yet, or numbered otherwise)"""
    out, have = collections.defaultdict(dict), collections.Counter()
    for f in _ls_rows(cli.get(f"/episodefile?seriesId={int(it['id'])}")):
        if _plain_int(f.get("seasonNumber")):
            have[f["seasonNumber"]] += 1
            out[f["seasonNumber"]]["added"] = out[f["seasonNumber"]].get("added")
            t = _iso_ts(f.get("dateAdded"))
            if t:
                out[f["seasonNumber"]]["added"] = max(out[f["seasonNumber"]].get("added") or 0, t)
    if isinstance(pc, MediaServerClient):
        for sn, v in (p.get("seasons_play") or {}).items():
            out[int(sn)].update(last=v.get("last") or None, played=bool(v.get("played")),
                                unfinished=bool(v.get("unfinished")))
        listed, who = p.get("seasons_listed") or {}, pc.label
    else:
        listed, who, path = {}, "Plex", f"/library/metadata/{p['rk']}/children"
        for s in plex_rows(pc.get(path) or {}, path):
            if _plain_int(s.get("index")):
                listed[s["index"]] = s["leafCount"] if _plain_int(s.get("leafCount")) else have[s["index"]]
                out[s["index"]].update(last=_ts(s.get("lastViewedAt")), played=plex_was_played(s))
    for sn, n in have.items():
        if sn not in listed:
            out[sn]["unlisted"] = f"{who} doesn't list season {sn}"
        elif listed[sn] < n:
            out[sn]["unlisted"] = f"{who} lists {listed[sn]} of the {n} episodes in season {sn}"
    return dict(out)


def ls_judge_seasons(it, lib, extra, p, tlast, now_ts, window, named=None):
    """per_season (a Sonarr library): each season with files is judged on its own (min_age_days, played within,
    watched_more_than_days, never_played_added_more_than_days); specials (season 0) never. A play Tautulli saw counts
    for every season (it can't say which); one not under the series' own name (named: the last that is) only keeps them.
    A season with files the media server doesn't list (or lists in part) keeps the whole series: numbered otherwise, its
    plays may stand under any other season.
    -> (True, reason, sort) with the seasons in extra["_seasons"]"""
    data = extra["season_data"](it, p)
    days = lambda ts: (now_ts - ts) / 86400                     # noqa: E731
    ign = bool(extra.get("ignore_monitored"))
    wm, npd = lib.get("watched_more_than_days"), lib.get("never_played_added_more_than_days")
    ex, mn = lib.get("exclude_played_within_days"), lib.get("min_age_days")
    ts = ls_tag_schedule(it, lib, extra)
    newest = ls_latest_seasons(it, lib.get("keep_latest_episodes"))
    try:
        young = npd and ls_history_short(extra, npd, now_ts)
    except (RuntimeError, Abort, OSError) as e:           # the same words as ls_judge's
        return False, f"when its file came, or where the watch history starts, could not be read ({redact(e)[:80]})", None
    matched, unmon, why, sort, lasts, names, kept = [], [], [], None, [], [], []
    for s in it.get("seasons") or []:
        sn = s.get("seasonNumber") if isinstance(s, dict) else None
        if _plain_int(sn) and sn > 0 and ((s.get("statistics") or {}).get("episodeFileCount") or 0) > 0:
            unread = data[sn].get("unlisted") if sn in data else f"Sonarr gave no files for season {sn}"
            if unread:
                return False, f"{unread}, so its plays aren't known", None
    for s in it.get("seasons") or []:
        sn = s.get("seasonNumber") if isinstance(s, dict) else None
        if not _plain_int(sn) or sn < 1 or ((s.get("statistics") or {}).get("episodeFileCount") or 0) <= 0:
            continue
        if sn in newest:
            continue                    # keep_latest_episodes: this season holds one of the newest episode files
        d = data.get(sn) or {}
        added = d.get("added") or _iso_ts(it.get("added")) or p.get("added")
        last = max([x for x in (d.get("last"), tlast) if x] or [0]) or None
        if not last and d.get("played"):
            kept.append(f"S{sn} played, date unknown")
        if not added or (mn and days(added) < mn) or (not last and d.get("played")) or (ex and last and days(last) < ex):
            continue
        if wm and last and days(last) > wm and (d.get("last") or named) and not (d.get("unfinished") and not named):
            hit, w, rn = last, f"S{sn} last played {days(last):.0f} d ago", "watched_more_than_days"
            try:
                t = extra["file_came"](it, now_ts - LS_NEW_DAYS * 86400, season=sn) if extra.get("file_came") else None
            except (RuntimeError, Abort, OSError) as e:       # this series stays; the others are still judged
                return False, ("when its file came, or where the watch history starts, could not be read "
                               f"({redact(e)[:80]})"), None
            if t and days(t) < LS_NEW_DAYS:
                kept.append(f"S{sn} came {days(t):.0f} d ago (stays out for {LS_NEW_DAYS} d)")
                continue
        elif npd and not last and days(added) > npd and not young:
            hit, w, rn = added, f"S{sn} not played, added {days(added):.0f} d ago", "never_played_added_more_than_days"
        elif ts and days(added) > ts[1]:
            hit, w, rn = added, f"S{sn} added {days(added):.0f} d ago, tagged {ts[0]}", f"tag_schedules: {ts[0]}"
        else:
            if npd and not last and days(added) > npd and young and young not in kept:
                kept.append(young)
            continue
        if s.get("monitored") or ign:
            matched.append(sn)
            why.append(w)
            lasts.append(last or 0)
            names.append(rn)
            sort = hit if sort is None else min(sort, hit)
        else:
            unmon.append(sn)
    key = ls_key("sonarr", it)
    if matched:
        extra.setdefault("_seasons", {})[key] = matched
        extra.setdefault("_rule", {})[key] = "per season: " + ", ".join(dict.fromkeys(names))
        if isinstance(extra.get("_last"), dict):
            extra["_last"][key] = max(lasts) or None
        rules = " / ".join(x for x in (f"over {wm:g} d" if wm else "", f"never played over {npd:g} d" if npd else "",
                                       f"tagged {ts[0]} over {ts[1]:g} d" if ts else "") if x)
        # "the newest episode kept" or "the newest 2 episodes kept", never "episode(s)"
        kle = lib.get("keep_latest_episodes") if newest else None
        kept = (f"; the newest {'episode' if kle == 1 else f'{kle:g} episodes'} kept "
                f"(S{', S'.join(str(x) for x in sorted(newest))})" if newest else "")
        return True, f"{'; '.join(why)} (per season; rule: {rules}){kept}", sort
    if unmon:
        return False, "not monitored", None
    if kept:
        return False, "no season matches: " + "; ".join(kept), None
    if newest:
        return False, "no season matches (keep_latest_episodes keeps the seasons with the newest episodes)", None
    return False, "no season matches", None


def ls_compute_extra(model, n, cli, app, pc, sec, plex, lib, now_ts, items=None):
    """one library's extra rules for ls_judge -> (the library's rules with disk_tiers applied, extra)"""
    extra = {"notes": [], "_seasons": {}, "_last": {}}
    keep = lib.get("keep_tags", list(LS_KEEP_TAGS))
    keep = {str(x).strip().lower() for x in keep or [] if str(x).strip()}
    if (keep or lib.get("tag_schedules")) and (items is None or any(it.get("tags") for it in items
                                                                     if isinstance(it, dict))):
        try:
            tags = cli.get("/tag") or []
        except RuntimeError as e:
            raise RuntimeError(f"{n}: its tags could not be read for keep_tags or tag_schedules "
                               f"({redact(e)[:120]})") from None
        extra["tag_names"] = {t.get("id"): str(t.get("label") or "").strip().lower() for t in tags if isinstance(t, dict)}
        extra["keep_tags"] = keep
    ms, met = isinstance(pc, MediaServerClient), set()
    extra["plex"] = not ms                      # Tautulli's rows carry Plex's item ids (Emby's look the same)
    extra["file_came"] = ls_file_came(cli, app)
    if not ms and model.c.get("tautulli"):
        extra["history_since"] = lambda: (watch_history_since(model, now_ts), "Tautulli's watch history starts")
    else:
        extra["history_since"] = lambda: ls_oldest_play(pc, sec, plex, now_ts)
    if lib.get("labels_in") or lib.get("labels_not_in"):
        names = list(lib.get("labels_in") or []) + list(lib.get("labels_not_in") or [])
        # Plex labels; in Jellyfin and Emby the same idea is an item's Tags
        extra["labels"] = ms_ls_tags(pc, sec, names) if ms else ls_plex_labels(pc, sec, names)
    if lib.get("skip_in_playlists"):
        extra["playlists"] = ms_ls_playlists(pc) if ms else ls_plex_playlists(pc)
    if lib.get("skip_in_collections"):
        own = ((model.c.get("leaving_soon") or {}).get("collection") or LEAVING_SOON_DEFAULTS["collection"])
        extra["collections"] = (ms_ls_other_collections(pc, lib["skip_in_collections"], own, met=met) if ms else
                                ls_plex_other_collections(pc, sec, lib["skip_in_collections"], own, met=met))
    extra["keeps_nothing"] = ls_keeps_nothing(lib, sec, extra, items, ms, met)
    extra["notes"] += extra["keeps_nothing"]
    if app == "sonarr" and (lib.get("resolution_in") or lib.get("video_codec_in")):
        cache = {}

        def episode_files(it):
            if it["id"] not in cache:
                fs = cli.get(f"/episodefile?seriesId={int(it['id'])}")
                cache[it["id"]] = [f for f in fs if isinstance(f, dict)] if isinstance(fs, list) else None
            return cache[it["id"]]
        extra["episode_files"] = episode_files
    if lib.get("disk_tiers"):
        try:
            pct = ls_free_pct(cli)
        except RuntimeError:
            pct = None
        extra["free_pct"] = pct
        lib = ls_disk_tier_lib(lib, pct, extra["notes"])
    if lib.get("skip_favorites"):
        if isinstance(pc, MediaServerClient):
            extra["favorites"] = ms_favorites(pc, sec, lib.get("favorites_users"))
        else:
            extra["notes"].append("skip_favorites: Plex watchlists are not read here (Jellyfin/Emby favorites only)")
    if lib.get("per_season") and app == "sonarr":
        extra["season_data"] = lambda it, p: ls_season_data(cli, pc, it, p)
    return lib, extra


def ls_seasons_size(it, seasons):
    return sum(((s.get("statistics") or {}).get("sizeOnDisk") or 0) for s in it.get("seasons") or []
               if isinstance(s, dict) and s.get("seasonNumber") in seasons)


def ls_cand_row(k, it, plex, reason, sk, extra):
    """one candidate as compute keeps it: the ids, reason, sort key, size and path (the delete's confirm page), and
    per_season's seasons"""
    row = {"key": k, "id": it["id"], "title": it.get("title"), "year": it.get("year"), "rk": plex[k]["rk"],
           "reason": reason, "sort": sk, "last": (extra.get("_last") or {}).get(k), "path": it.get("path"),
           "rule": (extra.get("_rule") or {}).get(k) or ""}
    size = ls_item_size(it)
    seasons = (extra.get("_seasons") or {}).get(k) if extra.get("season_data") else None
    if seasons:
        row["seasons"] = list(seasons)
        size = ls_seasons_size(it, seasons)
    row["size"] = size if isinstance(size, (int, float)) and not isinstance(size, bool) else None
    return row


def ls_stay_seasons(e, cand):
    """a per_season entry that stays: only the seasons that still match (never more than when it entered). -> True when it
    held seasons and is the whole series now (per_season was turned off)"""
    if cand.get("seasons") and "seasons" in e:
        e["seasons"] = [s for s in e["seasons"] if s in cand["seasons"]]
    elif cand.get("seasons"):
        e["seasons"] = list(cand["seasons"])
    else:
        return e.pop("seasons", None) is not None
    return False


def ls_monitored_seasons(it, seasons):
    """the given seasons that the series still monitors"""
    on = {s.get("seasonNumber") for s in it.get("seasons") or [] if isinstance(s, dict) and s.get("monitored")}
    return [s for s in seasons or [] if s in on]


def ls_note_unmonitored(e, seasons):
    """a per_season entry: which seasons Leaving Soon unmonitored, so only those can be monitored again"""
    if seasons:
        e["unmonitored_seasons"] = sorted(set(e.get("unmonitored_seasons") or []) | set(seasons))


def ls_unmonitor_now(u, now_rows):
    """apply: a planned unmonitor as plan would offer it now (per_season: only seasons offered now) or None"""
    cur = now_rows.get(u.get("id")) or {}
    if "seasons" not in cur:
        if "seasons" in u:
            return None                     # planned for some seasons, offered whole now: never widen to the series
        return dict(u)
    want = [s for s in (u.get("seasons") if isinstance(u.get("seasons"), list) else cur["seasons"]) if s in cur["seasons"]]
    return dict(u, seasons=want) if want else None


# what the owner does when a season is unmonitored but some of its episodes are not (Sonarr sets a season's episodes
# only when the season's own flag changes): said in each refusal, so a refusal that repeats every run has its fix
LS_EPISODES_FIX = ("Fix it in Sonarr: on the series page, switch those episodes to unmonitored, or switch the season "
                   "to monitored and back to unmonitored (that sets every episode in it). The next run then goes "
                   "ahead.")


def season_episodes_monitored(cli, series_id, seasons):
    """ids of the episodes in these seasons that the arr still lists as monitored. Read from /episode, one by one:
    a season's own monitored flag is not taken to say what its episodes are (Sonarr's series PUT sets them to match
    when the season's flag changes, and only then; see docs/leaving-soon.md). Raises on a read that fails."""
    want = set(seasons or [])
    ids = [e.get("id") for e in cli.get(f"/episode?seriesId={int(series_id)}") or []
           if isinstance(e, dict) and e.get("seasonNumber") in want and e.get("monitored") is True]
    # an episode without a number id still counts (it is monitored): sorted after the numbered ones, never a TypeError
    return sorted(ids, key=lambda x: (not _plain_int(x), x if _plain_int(x) else 0))


def execute_unmonitor_seasons(cli, cur, rows, log, readback=True):
    """per_season unmonitors: each series' record with only the given seasons' monitored set false (one PUT per
    series; the series stays monitored). A MemArr (plan's simulation) is changed in place."""
    done = 0
    for u in rows:
        it = cur.get(u["id"])
        if not it:
            continue
        want = set(ls_monitored_seasons(it, u.get("seasons")))
        if not want:
            continue
        if isinstance(cli, MemArr):
            for s in next((x for x in cli.items if x["id"] == u["id"]), {}).get("seasons") or []:
                if s.get("seasonNumber") in want:
                    s["monitored"] = False
            continue
        rec = cli.get(f"/series/{u['id']}") or {}
        for s in rec.get("seasons") or []:
            if s.get("seasonNumber") in want:
                s["monitored"] = False
        rec.pop("statistics", None)
        cli.put(f"/series/{u['id']}", rec)
        if readback:
            back = cli.get(f"/series/{u['id']}") or {}
            if ls_monitored_seasons(back, want):
                die(f"read-back: {u.get('title')} still monitors season(s) {sorted(want)} after unmonitor")
            left = season_episodes_monitored(cli, u["id"], want)
            if left:
                die(f"read-back: {u.get('title')} season(s) {sorted(want)} are unmonitored, but {len(left)} of their "
                    f"episodes are still monitored. {LS_EPISODES_FIX}")
        done += 1
    if done:
        log(f"  unmonitored the past-deadline seasons of {done} series (Leaving Soon per_season; files kept)")


def ls_due_keys(st, names, now_ts):
    """{instance: keys of entries past their grace deadline} (in, or unmonitored by plan; not deleted)"""
    out = {}
    for n in names:
        es = ((st.get("instances") or {}).get(n) or {}).get("entries") or {}
        out[n] = {k for k, e in es.items() if isinstance(e, dict) and e.get("status") in ("in", "unmonitored")
                  and _ts(e.get("deadline")) and e["deadline"] <= now_ts and not e.get("deleted_at")}
    return out


def ls_entry_seasons(e, d):
    """the seasons Leaving Soon's delete may touch: the entry's that still match (None: the whole title)"""
    if "seasons" in e:
        return [s for s in e.get("seasons") or [] if s in ((d or {}).get("seasons") or [])]
    if (d or {}).get("seasons"):
        return list(d["seasons"])            # per_season turned on since it entered: only what matches now
    return None


def ls_delete_refusal(model, conf, n, k, e, held, comp, now_ts, inst=None):
    """why Leaving Soon's delete must not touch this title now ('' when it may): past the grace period, still a
    candidate, not played or requested since it entered, not Keep, not held out, not the owner's, not a protected library.
    inst: the library's whole state, for ls_jumped"""
    if model.protected(n) and not conf["delete"]["allow_protected"]:
        return "a protected (Read only) library: Leaving Soon never deletes there"
    if not isinstance(e, dict):
        return "not in Leaving Soon"
    if e.get("status") == "owner":
        return "you put it in the collection yourself"
    if e.get("deleted_at"):
        return "already deleted"
    if e.get("status") not in ("in", "unmonitored"):
        return "not in Leaving Soon now"
    if not _ts(e.get("deadline")) or e["deadline"] > now_ts:
        return f"still in its grace period (until {_day(e.get('deadline'))})"
    if ls_jumped(e, inst or {"ran_at": now_ts}, now_ts, ls_grace_secs(conf)):
        return "its whole grace period passed since the last Leaving Soon run, so nobody was warned: run Leaving Soon first"
    h = held.get(k) or {}
    if h.get("keep"):
        return "kept (Keep on the Leaving Soon page)"
    if h and not ls_hold_over(h, now_ts):
        return f"held out ({h.get('why') or 'taken out of the collection'})"
    d = (comp.get("del_cands") or {}).get(k)
    if not d and e.get("tier_wait"):
        return "it matches only by the disk tier it entered under, and free space is over that line now or can't be read"
    if not d:
        w = (comp.get("why") or {}).get(k)
        return f"no longer matches the rules ({w})" if w and w != "not monitored" else "no longer matches the rules"
    if e.get("id") is not None and d.get("id") != e.get("id"):
        return "Radarr/Sonarr's id for it changed"
    w = ls_saved_since(e, d, now_ts, ls_grace_secs(conf))
    if w:
        return w
    if ls_entry_seasons(e, d) == []:
        return "its seasons no longer match"
    return ""


def ls_report_extras(model, conf, n, upd, comp, now_ts):
    """leaving-soon.json additions for one library: the titles past the grace period (each with whether Leaving
    Soon's delete may take it, and why not), the rules' notes and the free share disk_tiers read"""
    entries, held = upd.get("entries") or {}, upd.get("held") or {}
    rows = []
    for k, e in sorted(entries.items(), key=lambda kv: (kv[1].get("deadline") or 0, str(kv[1].get("title")))):
        if not isinstance(e, dict) or e.get("status") not in ("in", "unmonitored") or e.get("deleted_at") or \
                not _ts(e.get("deadline")) or e["deadline"] > now_ts:
            continue
        why = ls_delete_refusal(model, conf, n, k, e, held, comp, now_ts, upd)
        d = (comp.get("del_cands") or {}).get(k) or {}
        rows.append({"key": k, "id": e.get("id"), "title": e.get("title"), "year": e.get("year"),
                     "status": e.get("status"), "entered": e.get("entered"), "deadline": e.get("deadline"),
                     "reason": d.get("reason") or e.get("reason"), "size": d.get("size"), "path": d.get("path"),
                     "seasons": ls_entry_seasons(e, d), "ok": not why, "why": why})
    return {"past_grace": rows, "notes": list(comp.get("notes") or []), "free_pct": comp.get("free_pct")}


class _LsDeleteJournal(Journal):
    """Leaving Soon's delete and Seerr clear, in the page's actions journal (as _ActJournal: what, the title's arr
    id): never a request body or a record, only the title, its ids, path, size, seasons and the arr's recycle bin
    (ls_delete); errors as the HTTP status and a short message"""
    def __init__(self, path, what, info):
        super().__init__(path)
        self.what, self.info = redact(what)[:200], info

    def write(self, inst, method, path, body, old=None, **extra):
        if _ActJournal.current_item is not None and "item" not in extra:
            extra["item"] = _ActJournal.current_item
        if extra.get("error"):
            extra["error"] = short_error(extra["error"], 80)
        extra["ls_delete"] = self.info
        super().write(inst, method, path, None, None, what=self.what, **extra)


def seerr_write(conf, journal, method, path):
    """the only writes Seerr gets: DELETE one request (/api/v1/request/<id>) or one media item (/api/v1/media/<id>:
    Seerr's own "Clear Data", which makes the title requestable again; never its /file variant). The key from the
    variable api_key_env names, in a header; journaled before and after. -> "ok" or "404": Seerr answers a delete that
    failed for any reason with 404, so the caller looks whether it is still there (seerr_clear_one)"""
    report_only_gate(f"{method} {path} on Seerr")
    if method != "DELETE" or not any(rx.match(path) for rx in SEERR_CLEAR_SHAPES):
        die(f"BLOCKED: {method} {path} on Seerr: only one request or one media item is cleared")
    env = conf.get("api_key_env") or ""
    key = os.environ.get(env) or ""
    if not key:
        die(f"environment variable {env or '(api_key_env not set)'} (the Seerr API key) is not set")
    add_secret(key)
    journal.write("seerr", method, path, None, phase="attempt")
    req = urllib.request.Request(str(conf["url"]).rstrip("/") + path, method=method,
                                 headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with _SIDE_OPENER.open(req, timeout=conf.get("timeout") or 30) as r:
            write_answer(method, path, r.read(1 << 20), answer_type(r))
    except urllib.error.HTTPError as e:
        journal.write("seerr", method, path, None, phase=write_outcome(e), error=f"HTTP {e.code}")
        if e.code == 404:
            return "404"
        raise (UnclearAnswer if write_outcome(e) == "unknown" else RuntimeError)(f"Seerr: HTTP {e.code} on {path}"
                                                                                 ) from None
    except BadAnswer as e:
        journal.write("seerr", method, path, None, phase=write_outcome(e), error=str(e))
        raise type(e)(f"Seerr: {redact(e)}") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        journal.write("seerr", method, path, None, phase="unknown", error=type(e).__name__)
        raise UnclearAnswer(f"Seerr: no answer on {path} ({type(e).__name__})") from None
    journal.write("seerr", method, path, None, phase="ok")
    return "ok"


def seerr_clear_one(conf, journal, sc, app, it, kind, num):
    """one of Seerr's requests ("request") or its media item ("media") deleted -> how many were gone already (0 or 1).
    After a 404 it is looked up once: still there, or not readable, raises instead of reading as gone"""
    path = f"/api/v1/{kind}/{num}"
    if seerr_write(conf, journal, "DELETE", path) != "404":
        return 0
    if kind == "request":
        try:
            there = isinstance(sc.get(path), dict)
        except RuntimeError as e:
            there = False if "HTTP 404" in str(e) else None
    else:                                   # Seerr has no read of one media item: the title's own page names it
        try:
            tmdb = it.get("tmdbId")
            info = _side_obj(sc, f"/api/v1/{'movie' if app == 'radarr' else 'tv'}/{int(tmdb)}").get("mediaInfo")
            there = isinstance(info, dict) and info.get("id") == num
        except (RuntimeError, TypeError, ValueError):
            there = None
    if there is False:
        return 1
    what = "the request" if kind == "request" else "the media entry"
    raise RuntimeError(f"Seerr: {what} {num} was not cleared: Seerr answered 404 and still has it" if there else
                       f"Seerr: {what} {num} may still be there: Seerr answered 404 and couldn't be read after it. Look in "
                       "Seerr")


def seerr_clear_targets(sc, app, it, max_pages=LS_SEERR_PAGES, is4k=None):
    """Seerr's requests and media item for one arr title, matched by tmdb id (a movie) or tvdb/tmdb id (a series):
    -> (request ids, media ids). is4k: another library still has the title, so only the requests of this quality, and
    no media item (Seerr has one for both, and deletes its requests with it). Reads only."""
    want = "movie" if app == "radarr" else "tv"
    tmdb = it.get("tmdbId") if _plain_int(it.get("tmdbId")) and it.get("tmdbId") else None
    tvdb = it.get("tvdbId") if _plain_int(it.get("tvdbId")) and it.get("tvdbId") else None
    reqs, media, skip = [], [], 0
    for _ in range(max_pages):
        d, rows = _seerr_page(sc, skip)
        for r in rows:
            if not isinstance(r, dict):
                continue
            m = r.get("media") or {}
            if (r.get("type") or m.get("mediaType")) != want:
                continue
            hit = (tmdb and m.get("tmdbId") == tmdb) if want == "movie" else \
                ((tvdb and m.get("tvdbId") == tvdb) or (tmdb and m.get("tmdbId") == tmdb))
            if not hit or (is4k is not None and bool(r.get("is4k")) != is4k):
                continue
            if _plain_int(r.get("id")) and r["id"] not in reqs:
                reqs.append(r["id"])
            if _plain_int(m.get("id")) and m["id"] not in media:
                media.append(m["id"])
        skip += len(rows)
        if _seerr_last_page(d, rows, skip):
            break
    if is4k is not None:
        return reqs, []
    if tmdb:
        try:
            info = (_side_obj(sc, f"/api/v1/{want}/{int(tmdb)}")).get("mediaInfo") or {}
        except RuntimeError:
            info = {}
        if _plain_int(info.get("id")) and info.get("tmdbId") in (None, tmdb) and info["id"] not in media:
            media.append(info["id"])
    return reqs, media


def ls_held_elsewhere(app, k, others, unread):
    """the other libraries that still have this title with a file, or couldn't be read (others_now's answer)"""
    return sorted([n for n, (_c, a, items) in others.items() if a == app and any(
        ls_key(a, x) == k and _has_copy(a, x) for x in items)] + list(unread))


def seerr_clear(model, app, it, label, jpath, sc=None, preview=False, n=None, held=()):
    """clear one title in Seerr: each of its requests, then its media item (Seerr's Clear Data), so it can be
    requested again -> words for the page (preview: what would be cleared). held: other libraries that still have it
    (ls_held_elsewhere); then only library n's own kind of request (4K or not) goes"""
    conf = model.c.get("seerr")
    if not isinstance(conf, dict):
        die("no seerr block in the config")
    sc = sc or SideClient("Seerr", conf, header="X-Api-Key")
    uhd = is_4k(n, model) if held else None
    reqs, media = seerr_clear_targets(sc, app, it, is4k=uhd)
    if preview:
        return {"requests": len(reqs), "media": len(media), "held": list(held), "uhd": uhd}
    kept = f"; its entry stays, {' and '.join(held)} may still have the title" if held else ""
    if not reqs and not media:
        return f"Seerr has no {'4K ' if uhd else ''}request{'' if held else ' or media entry'} for {label}{kept}"
    j = _LsDeleteJournal(jpath, f"Leaving Soon: clear in Seerr: {label}",
                         {"title": str(label)[:120], "tmdbId": it.get("tmdbId"), "tvdbId": it.get("tvdbId"),
                          "requests": reqs, "media": media})
    gone = 0
    for rid in reqs:
        gone += seerr_clear_one(conf, j, sc, app, it, "request", rid)
    for mid in media:
        gone += seerr_clear_one(conf, j, sc, app, it, "media", mid)
    return (f"Seerr: cleared {len(reqs)} request(s) and {len(media)} media entr{'y' if len(media) == 1 else 'ies'} "
            f"for {label}" + (f" ({gone} already gone)" if gone else "") + (kept or "; it can be requested again"))


SPACE_FREED_MAX_FILES = 20000          # a folder with more files than this is "unknown", not walked to the end


def space_freed(model, arr_paths, max_files=SPACE_FREED_MAX_FILES):
    """read-only: what deleting these files or folders (arr paths) would really give back. A file with another
    hardlink (a torrent still seeding it, or a copy in another library) frees nothing until that copy goes too.
    -> {"size", "frees", "held", "held_files", "unknown": why or None}. Paths are mapped through storage.path_map;
    Usenet folders are never looked at; symlinks are not followed. "unknown" when the files can't be read here."""
    out = {"size": 0, "frees": 0, "held": 0, "held_files": 0, "unknown": None}
    sc = _storage_conf(model) if storage_set(model.c.get("storage")) else None
    if not sc:
        out["unknown"] = "storage.path_map isn't set, so the files can't be looked at here"
        return out
    forbid = usenet_client_dirs(model.c)
    n = 0
    for ap in arr_paths:
        lp = _map_path(str(ap or ""), sc["path_map"]) if ap else None
        if not lp:
            out["unknown"] = "a path isn't under storage.path_map"
            return out
        lp = os.path.normpath(lp)
        if usenet_forbidden(lp, forbid):
            out["unknown"] = "a path is in a Usenet folder, which is never looked at"
            return out
        try:
            top = os.lstat(lp)
        except OSError:
            out["unknown"] = "a file or folder isn't readable here"
            return out
        if stat.S_ISREG(top.st_mode):
            todo = [top]
        elif stat.S_ISDIR(top.st_mode):
            todo = []
            for d, dirs, files in os.walk(lp):
                for f in files:
                    n += 1
                    if n > max_files:
                        out["unknown"] = f"more than {max_files} files"
                        return out
                    try:
                        st_ = os.lstat(os.path.join(d, f))
                    except OSError:
                        continue
                    if stat.S_ISREG(st_.st_mode):
                        todo.append(st_)
        else:
            continue                       # a symlink frees only itself
        for st_ in todo:
            out["size"] += st_.st_size
            if st_.st_nlink > 1:
                out["held"] += st_.st_size
                out["held_files"] += 1
            else:
                out["frees"] += st_.st_size
    return out


def space_freed_words(sf, recycle=None):
    """one sentence for a confirm page"""
    if not isinstance(sf, dict):
        return ""
    if sf.get("unknown"):
        return f"Space freed: unknown ({sf['unknown']})."
    s = f"Frees {_gb_words(sf.get('frees'))} of {_gb_words(sf.get('size'))}"
    if sf.get("held"):
        s += (f"; {_gb_words(sf['held'])} in {plural_n(int(sf.get('held_files') or 0), 'file')} stays on disk: each "
              "has another hardlink (most likely a torrent still seeding it, or a copy in another library)")
    s += "."
    if sf.get("partial"):
        s += f" Not counted: the {plural_n(int(sf['partial']), 'title')} losing only some seasons."
    if recycle:
        s += " Radarr/Sonarr moves the files into its Recycle Bin, so the space comes back only when the bin is emptied."
    return s


def _gb_words(b):
    return f"{b / 1e9:.1f} GB" if isinstance(b, (int, float)) and not isinstance(b, bool) else "? GB"


def ls_shown_seasons(raw):
    """--shown LIBRARY:KEY=1:123,2:456 -> {(library, key): {each season the confirm page listed for deletion: its size, in
    ls_size_shown's words, None on a page from before 1.3.0}}, and of a whole title LIBRARY:KEY=size:123 -> those words"""
    out = {}
    for s in raw or []:
        m = LS_SHOWN_RX.match(s or "")
        if not m:
            die("--shown: a ticked title and its seasons with their sizes, e.g. sonarr:tvdb:121361=1:4000000000; nothing was deleted")
        out[LS_SEL_RX.match(m.group(1)).groups()] = m.group(2) if m.group(2).startswith("size:") else \
            {int(sn): f"size:{size}" if size else None for sn, _, size in (x.partition(":") for x in m.group(2).split(","))}
    return out


def ls_size_shown(size):
    """a whole title's size as the confirm page sends it back"""
    return f"size:{int(size)}" if isinstance(size, (int, float)) and not isinstance(size, bool) and size >= 0 else "size:unknown"


def ls_season_sizes(it, seasons):
    """{season: its size, in ls_size_shown's words}: what the confirm page lists of a title kept by season"""
    have = {s.get("seasonNumber"): s.get("statistics") for s in it.get("seasons") or [] if isinstance(s, dict)}
    return {s: ls_size_shown((have.get(s) or {}).get("sizeOnDisk")) for s in seasons}


LS_SIZE_CHANGED = "its files changed while the confirm page was open (another size): open it again"


def ls_only_shown(rows, refused, shown, comps):
    """the rows as the owner confirmed them: of a title kept by season only the seasons the page listed. One the page listed
    another way (the whole title, or no seasons at all) is refused: nobody confirmed what would go now. So is a whole title
    of another size (1.2.11), or a season of one (1.3.0): a new file came while the page was open"""
    keep = []
    for r in rows:
        was, words = shown.get((r["instance"], r["key"])), "the confirm page didn't list what would be deleted now: open it again"
        whole = isinstance(was, str)
        if r["seasons"] is not None and was and not whole:
            it = comps[r["instance"]]["items"].get(r["key"]) or {}
            r["seasons"] = [s for s in r["seasons"] if s in was]
            r["size"], r["season_sizes"] = ls_seasons_size(it, r["seasons"]), ls_season_sizes(it, r["seasons"])
            if not r["seasons"]:
                words = "none of the seasons on the confirm page matches the rules now"
            elif any(was[s] != size for s, size in r["season_sizes"].items()):
                words, was = words if None in was.values() else LS_SIZE_CHANGED, None
        elif whole and r["seasons"] is None and was != ls_size_shown(r["size"]):
            words = LS_SIZE_CHANGED
            whole = False
        if (r["seasons"] is None) == whole and was and r["seasons"] != []:
            keep.append(r)
        else:
            refused.append({"instance": r["instance"], "key": r["key"], "title": r["title"], "why": words})
    return keep


def cmd_ls_delete(model, args):
    """Leaving Soon's delete after the grace period, one JSON line. --preview reads only:
    each ticked title re-checked, with size, path and the arrs' recycle bins. Without it: needs --understood (and
    --no-recycle-understood when an arr has no recycle bin), re-checks every title again right before its delete.
    --seerr-only: clear one title's Seerr request (a title that left Leaving Soon by unmonitor); no arr write."""
    out = act_print                    # one JSON line, every string in it redacted
    conf = leaving_soon_conf(model)
    dconf = conf["delete"]
    seerr_only = bool(getattr(args, "seerr_only", False))
    if not conf["enabled"]:
        die("Leaving Soon is off (leaving_soon.enabled): nothing was deleted")
    if not seerr_only and not dconf["enabled"]:
        die("Leaving Soon's delete is off: turn on leaving_soon.delete.enabled (Settings, or the config) first; "
            "nothing was deleted")
    sels = []
    for s in args.sel or []:
        m = LS_SEL_RX.match(s or "")
        if not m:
            die("--sel: a library and Leaving Soon's key, e.g. radarr:tmdb:603")
        if (m.group(1), m.group(2)) not in sels:
            sels.append((m.group(1), m.group(2)))
    if not sels:
        die("--sel: tick at least one title")
    cap = min(dconf["max_per_batch"], LS_DELETE_HARD_MAX)
    if seerr_only and len(sels) != 1:
        die("--seerr-only: one title at a time")
    if len(sels) > cap:
        die(f"{len(sels)} titles ticked: at most {cap} per confirm (leaving_soon.delete.max_per_batch); nothing was "
            "deleted")
    ls_shown_seasons(getattr(args, "shown", None))          # refused before anything is read
    names = sorted({n for n, _ in sels})
    for n in names:
        if n not in conf["libraries"]:
            die(f"{n} is not a Leaving Soon library")
    if (seerr_only or getattr(args, "seerr_clear", False)) and not model.c.get("seerr"):
        die("no seerr block in the config: nothing to clear")
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    with _run_lock(state_path(model, "leaving-soon.lock")) as mine:
        if not mine:
            die("leaving-soon is running now; try again in a minute (nothing was deleted)")
        if seerr_only:
            return _ls_seerr_only(model, args, conf, sels[0], jpath, out)
        if getattr(args, "preview", False):
            return _ls_delete_run(model, args, conf, sels, names, jpath, out)
        with delete_lock(model):
            return _ls_delete_run(model, args, conf, sels, names, jpath, out)


def _ls_recheck(model, conf, names, sels, now_ts, fresh=False):
    """the facts for a delete, read now: the arrs (safe-command clients), the media servers, watch history (from its
    cache for the confirm page; fresh: read again), Seerr, and compute with the ticked titles judged for the delete ->
    (clients, comps, watch, seerr, window)"""
    groups = collections.OrderedDict()
    for n in names:
        groups.setdefault(ls_server(conf, n), []).append(n)
    for srv in groups:
        if not model.c.get(srv):
            die(f"leaving_soon needs the {srv} block")
    clients = connect(model, only=names)
    for n in names:
        cli = clients[n][0]
        cli.safe_actions, cli.retry_waits, cli.timeout = True, [], 180
    dk = {n: {k for m, k in sels if m == n} for n in names}
    try:
        watch, seerr = _leaving_soon_inputs(model, conf, names, now_ts, fresh)
        more = _ls_more_inputs(model, conf, names, now_ts)
        comps = {}
        for srv, ns in groups.items():
            comps.update(leaving_soon_compute(model, clients, ls_client(model, srv), conf, ns, now_ts, watch, seerr,
                                              {"deletable": dk, "more": more}))
    except RuntimeError as e:
        die(f"the rules could not be checked again ({redact(e)[:400]}); nothing was deleted")
    return clients, comps, watch, seerr, ls_window(conf, model)


def ls_not_in_collection(model, conf, n, k, e, comp, read=None):
    """why a title the state calls "in" must not be deleted, by the collection as its media server lists it now ('' when it
    is still in it, or when Leaving Soon unmonitored it and took it out itself). A title someone took out by hand is kept
    from that moment, not from the next sync (1.2.7). A collection that is gone, smart or can't be read in full holds
    nothing. read: {(server, what the collection belongs to): the collection or the refusal}, one read for a whole confirm page"""
    if e.get("status") != "in":
        return ""
    srv, name = ls_server(conf, n), conf["collection"]
    label = LS_LABEL.get(srv, srv)
    key = (srv, "" if srv != "plex" else comp["section"]["key"])
    read = {} if read is None else read
    if key not in read:
        try:
            read[key] = ls_find_collection(ls_client(model, srv), comp["section"], name) or \
                f"{label} has no {name!r} collection now, so it counts as taken out"
        except (RuntimeError, Abort, *NO_ANSWER_ERRORS) as err:
            read[key] = f"the {name!r} collection in {label} couldn't be read just now ({redact(err)[:100]})"
    col = read[key]
    if isinstance(col, str):
        return col
    if col["smart"]:
        return f"the {name!r} collection in {label} is a smart one now, so nobody can tell what is still in it"
    # by the id its server gives the title now: the one saved when it entered can be another title's by now
    rk = ((comp.get("plex") or {}).get(k) or {}).get("rk")
    return "" if rk and str(rk) in col["members"] else f"taken out of the {name!r} collection in {label}"


def _ls_delete_run(model, args, conf, sels, names, jpath, out):
    now_ts = time.time()
    st = read_ls_state(model)
    clients, comps, watch, seerr, window = _ls_recheck(model, conf, names, sels, now_ts,
                                                       not getattr(args, "preview", False))
    rows, refused, others, cols = [], [], {}, {}
    for n, k in sels:
        inst = st["instances"].get(n) or {}
        e = (inst.get("entries") or {}).get(k)
        why = ls_delete_refusal(model, conf, n, k, e, inst.get("held") or {}, comps[n], now_ts, inst) if e else \
            "not in Leaving Soon"
        why = why or ls_not_in_collection(model, conf, n, k, e, comps[n], cols)
        title = (e or {}).get("title") or k
        if why:
            refused.append({"instance": n, "key": k, "title": title, "why": why})
            continue
        d = comps[n]["del_cands"][k]
        if n not in others:
            others[n] = others_now(model, n)               # every other library, read now
        why = folder_delete_refusal(model, d.get("path") or "", *others[n], key=k)
        if why:
            refused.append({"instance": n, "key": k, "title": title, "why": why})
            continue
        rows.append({"instance": n, "key": k, "id": d["id"], "title": title, "year": d.get("year"),
                     "elsewhere": ls_held_elsewhere(comps[n]["app"], k, *others[n]), "size": d.get("size"), "path": d.get("path"), "seasons": ls_entry_seasons(e, d),
                     "app": comps[n]["app"]})
        if rows[-1]["seasons"]:
            rows[-1]["season_sizes"] = ls_season_sizes(comps[n]["items"].get(k) or {}, rows[-1]["seasons"])
    if not getattr(args, "preview", False):
        rows = ls_only_shown(rows, refused, ls_shown_seasons(getattr(args, "shown", None)), comps)
    recycle = {}
    for n in sorted({r["instance"] for r in rows}):
        try:
            mm = clients[n][0].get("/config/mediamanagement") or {}
        except RuntimeError as e:
            die(f"{n}: its media management settings (the recycle bin) could not be read ({redact(e)[:120]}); "
                "nothing was deleted")
        recycle[n] = str(mm.get("recycleBin") or "").strip()
    if getattr(args, "preview", False) and not conf["delete"]["add_import_exclusion"]:
        for n in sorted({r["instance"] for r in rows if r["app"] == "radarr"}):
            ls_note_collections(clients[n][0], [r for r in rows if r["instance"] == n])
    total = sum(r["size"] or 0 for r in rows)
    if getattr(args, "preview", False):
        whole = [r["path"] for r in rows if not r.get("seasons")]
        freed = space_freed(model, whole) if whole else None
        if freed is not None and len(whole) < len(rows):
            freed["partial"] = len(rows) - len(whole)        # per-season rows: their seasons' files aren't counted
        return out(ok=True, preview={"rows": rows, "refused": refused, "recycle": recycle, "total": total,
                                     "freed": freed, "uncounted": ls_uncounted_plays(model.c, {r["instance"] for r in rows}) + [
                                         x for x in dict.fromkeys(w for r in rows for w in
                                                                  (comps[r["instance"]].get("extra") or {}).get("unseen") or [])],
                                     "keeps_nothing": [x for n in dict.fromkeys(r["instance"] for r in rows)
                                                       for x in (comps[n].get("extra") or {}).get("keeps_nothing") or []],
                                     "seerr": bool(model.c.get("seerr")), "cap": min(conf["delete"]["max_per_batch"],
                                                                                     LS_DELETE_HARD_MAX),
                                     "import_exclusion": conf["delete"]["add_import_exclusion"]})
    if not rows:
        die("nothing to delete: " + "; ".join(f"{x['title']}: {x['why']}" for x in refused)[:2500])
    if not getattr(args, "understood", False):
        die(f"tick \"{LS_UNDERSTOOD}\" first: nothing was deleted")
    no_bin = sorted(n for n, p in recycle.items() if not p)
    if no_bin and not getattr(args, "no_recycle_understood", False):
        die(f"{', '.join(no_bin)} has no recycle bin: tick \"{LS_NO_RECYCLE}\" too; nothing was deleted")
    done, failed, gone, seerr_msgs = [], [], [], []
    for r in rows:
        try:
            ok, msg = ls_delete_one(model, conf, r, clients, comps, watch, seerr, window, now_ts, jpath, recycle, st)
        except (RuntimeError, Abort, OSError) as e:        # one title's failure (a timeout too) is reported; the
            ok, msg = False, f"{r['title']}: {redact(e)[:200]}"   # rest of the batch still runs
        (done if ok else failed).append(msg)
        if ok:
            gone.append(r)
    # after every delete, with the other libraries read again: a title ticked in two of them is held by neither now
    now_others = {}
    for r in gone if getattr(args, "seerr_clear", False) else []:
        n = r["instance"]
        if r["seasons"]:
            seerr_msgs.append(f"Seerr: {r['title']} kept its request (only some seasons were deleted)")
            continue
        try:
            if n not in now_others:
                now_others[n] = others_now(model, n)
            seerr_msgs.append(seerr_clear(model, r["app"], comps[n]["items"].get(r["key"]) or {}, r["title"], jpath, n=n,
                                          held=ls_held_elsewhere(r["app"], r["key"], *now_others[n])))
        except (RuntimeError, Abort, OSError) as e:
            seerr_msgs.append(f"Seerr: {r['title']} not cleared ({redact(e)[:150]})")
    bins = "; ".join(f"{n}: {p or 'none (gone for good)'}" for n, p in sorted(recycle.items()))
    seasons = sum(len(r["seasons"]) for r in gone if r["seasons"])         # the confirm page's count: a show kept by season stays
    whole = sum(1 for r in gone if not r["seasons"])
    msg = ("Deleted " + (" and ".join(plural_n(x, w) for x, w in ((whole, "title"), (seasons, "season")) if x) or "nothing")
           + (f" ({'; '.join(done)})" if done else "") +
           (f"; FAILED {len(failed)}: {'; '.join(failed)}" if failed else "") +
           (f"; not deleted: {'; '.join(x['title'] + ' (' + x['why'] + ')' for x in refused)}" if refused else "") +
           f". Undo: none here; restore from Radarr/Sonarr's Recycle Bin ({bins})." +
           (" " + " ".join(seerr_msgs) if seerr_msgs else ""))
    if not done:
        die(msg[:900])
    return out(ok=True, message=msg[:1500], recycle=recycle, deleted=len(done), failed=len(failed))


def ls_note_collections(cli, rows):
    """each movie row's "collection": the monitored Radarr collection it is in (Radarr adds a missing movie of one
    again), "" for none, None when the collections can't be read. For the confirm page's words only"""
    try:
        cols = [c for c in _ls_rows(cli.get("/collection")) if c.get("monitored")]
    except (RuntimeError, OSError):
        cols = None
    for r in rows:
        r["collection"] = None if cols is None else next(
            (str(c.get("title") or "a collection")[:120] for c in cols for m in c.get("movies") or []
             if isinstance(m, dict) and f"tmdb:{m.get('tmdbId')}" == r["key"]), "")


def ls_delete_path_refusal(model, cli, cur):
    """"" when a whole-title delete (deleteFiles=true) may go to this record's folder; else why not:
    its path (and, mapped through storage.path_map, its real path here) must not be in a Usenet folder
    (sab.path_map's folders too), must not be or hold an arr root folder, and must be inside one of the arr's own
    root folders (GET /rootfolder)"""
    import posixpath
    path = str(cur.get("path") or "")
    if re.match(r"[A-Za-z]:[\\/]|\\\\", path):
        return "Radarr/Sonarr runs on Windows, and only a folder with a Unix path (/data/movies) can be checked before a delete"
    if not path.startswith("/"):
        return "Radarr/Sonarr gives no folder for it"
    path = posixpath.normpath(path)
    forbid = _sab_forbid(model)
    if usenet_forbidden(path, forbid):
        return "its folder is in a Usenet folder"
    sc = _storage_conf(model)
    lp = _map_path(path, sc["path_map"]) if sc else None
    if lp:
        real = os.path.realpath(lp)
        if usenet_forbidden(lp, forbid) or usenet_forbidden(real, forbid) or \
                usenet_forbidden(real, [os.path.realpath(x) for x in forbid]):
            return "its folder is in a Usenet folder (after links are followed)"
    roots = [posixpath.normpath(str(x.get("path"))) for x in cli.get("/rootfolder") or []
             if isinstance(x, dict) and str(x.get("path") or "").startswith("/")]
    if not roots:
        return "Radarr/Sonarr's root folders could not be read"
    if any(_path_under(rt, path) for rt in roots):
        return "its folder is (or holds) a root folder"
    if not any(path != rt and _path_under(path, rt) for rt in roots):
        return "its folder is not inside one of Radarr/Sonarr's root folders"
    if lp and sc:
        rr = [os.path.realpath(x) for x in (_map_path(rt, sc["path_map"]) for rt in roots) if x]
        if any(_path_under(x, real) for x in rr):
            return "its folder (after links are followed) is or holds a root folder"
    return ""


def ls_playing_now(pc, app, rk, seasons):
    """is anyone playing this title now (seasons: one of these seasons, or one the server doesn't number)? From the
    server's own sessions (Plex GET /status/sessions, Jellyfin/Emby GET /Sessions): Jellyfin dates a play of something
    watched before only once it is past its first minutes, and Plex dates only the token's user's. Raises when they can't
    be read"""
    if isinstance(pc, MediaServerClient):
        d = pc.get("/Sessions")
        if not isinstance(d, list):
            raise RuntimeError(f"{pc.label} /Sessions: the answer has no list of sessions")
        rows = [x["NowPlayingItem"] for x in d if isinstance(x, dict) and isinstance(x.get("NowPlayingItem"), dict)]
        item, season = "Id" if app == "radarr" else "SeriesId", "ParentIndexNumber"
    else:
        rows = plex_rows(pc.get("/status/sessions"), "/status/sessions")
        item, season = "ratingKey" if app == "radarr" else "grandparentRatingKey", "parentIndex"
    return any(str(x.get(item)) == rk and (seasons is None or x.get(season) in seasons or
                                           not _plain_int(x.get(season))) for x in rows)


LS_PLEX_NOW_WAIT = 5            # seconds the extra look below waits for a Plex that was left out


def ls_playing_on_plex(model, conf, n, app, it, c):
    """is the title playing on a Plex the owner left out (watch_history false)? Asked right before its delete, as an extra: True
    holds the title, and a Plex that doesn't answer, or answers with an error, stops nothing and isn't asked again for this
    library (c). A title is known by its id there, or by its name; of a series any episode counts"""
    pc = model.c.get("plex")
    if not isinstance(pc, dict) or pc.get("watch_history") is not False or ls_server(conf, n) == "plex" or c.get("_plex_silent"):
        return False
    movie = app == "radarr"
    name = lambda x, k, y=None: _watch_key("movie" if movie else "show", x.get(k), y)                     # noqa: E731
    try:
        pc = PlexClient(pc)
        pc.timeout = LS_PLEX_NOW_WAIT
        for x in plex_rows(pc.get("/status/sessions"), "/status/sessions"):
            if x.get("type") not in (None, "movie" if movie else "episode"):
                continue
            named = (name(x, "title", x.get("year")), name(it, "title", it.get("year"))) if movie else \
                (name(x, "grandparentTitle"), name(it, "title"))
            if named[0] and named[0] == named[1]:
                return True
            rk = str(x.get("ratingKey" if movie else "grandparentRatingKey") or "")
            if not rk.isdigit():
                continue
            try:
                md = (pc.get(f"/library/metadata/{rk}", includeGuids=1).get("Metadata") or [{}])[0]
            except PlexNoAnswer:
                raise
            except RuntimeError:
                continue                    # this one can't be told: the others can
            if ls_key(app, it) in (plex_movie_keys(md) if movie else [f"tvdb:{plex_show_tvdb(md)}"]):
                return True
    except (RuntimeError, Abort, OSError, ValueError, AttributeError, TypeError):
        c["_plex_silent"] = True
    return False


def ls_last_played_now(model, conf, n, app, rk, seasons, window, now_ts, srv=None):
    """the one title's last play read again right before its delete, from what the judge reads: its media server
    (Plex lastViewedAt; Jellyfin/Emby each user's LastPlayedDate; what is playing now) and Tautulli when configured
    (Plex). Any play counts, by any user, finished or not. seasons: only those seasons' plays (per_season). -> epoch or
    None (not played). Raises RuntimeError when a source can't be read or doesn't hold the title or one of the seasons:
    not known is never "not played". srv: another media server that has the title too (1.2.8), with its own rk there"""
    srv = srv or ls_server(conf, n)
    rk = str(rk or "")
    if not re.fullmatch(r"[0-9A-Za-z-]{1,64}", rk):
        raise RuntimeError("its media server item is unknown")
    lasts, seen, undated = [], set(), False
    pc = ls_client(model, srv)
    if ls_playing_now(pc, app, rk, seasons):        # before the histories: a play that stops meanwhile is in those
        lasts.append(int(now_ts))
    if srv == "plex":
        if seasons is None:
            md = (pc.get(f"/library/metadata/{rk}").get("Metadata") or [None])[0]
            if not isinstance(md, dict):
                raise RuntimeError("its Plex item is gone")
            lasts.append(_ts(md.get("lastViewedAt")))
            undated = plex_was_played(md)
        else:
            path = f"/library/metadata/{rk}/children"
            for x in plex_rows(pc.get(path), path):
                if x.get("index") in seasons:
                    seen.add(x["index"])
                    lasts.append(_ts(x.get("lastViewedAt")))
                    undated = undated or (plex_was_played(x) and not lasts[-1])
    else:                       # watch_history false or not: without this read nothing says whether it was played
        for u in pc.users():
            q = ({"Ids": rk, "Recursive": "true"} if app == "radarr" else
                 {"ParentId": rk, "Recursive": "true", "IncludeItemTypes": "Episode"})
            for x in pc.user_items(str(u["Id"]), EnableUserData="true", **q):
                if not isinstance(x.get("UserData"), dict) or x.get("LocationType") == "Virtual" or \
                        (seasons is not None and x.get("ParentIndexNumber") not in seasons):
                    continue
                ud = x["UserData"]
                seen.add(x.get("ParentIndexNumber") if seasons is not None else
                         rk if app != "radarr" or str(x.get("Id")) == rk else None)
                if ms_was_played(ud):
                    lasts.append(_ms_ts(ud.get("LastPlayedDate")) or now_ts)     # played, no date: count it now
        if seasons is None and rk not in seen:    # an id that is gone (an upgrade gives a new one) answers an empty list
            raise RuntimeError(f"{pc.label}'s users' lists don't hold it")
    if seasons is not None and set(seasons) - seen:
        raise RuntimeError(f"{LS_LABEL.get(srv, srv)} doesn't list season "
                           f"{', '.join(str(s) for s in sorted(set(seasons) - seen))}")
    tc = model.c.get("tautulli")
    if isinstance(tc, dict) and srv == "plex":
        extra = {"rating_key": rk} if app == "radarr" else {"grandparent_rating_key": rk}
        for rows in _tautulli_rows(tc, window, now_ts, extra):
            hit = False
            for h in rows:
                if not isinstance(h, dict):         # stopped halfway counts too, as it does for the judge
                    continue
                if seasons is not None and h.get("parent_media_index") not in (None, "") and \
                        str(h.get("parent_media_index")) not in {str(x) for x in seasons}:
                    continue
                lasts.append(_ts(h.get("stopped")) or _ts(h.get("date")) or int(now_ts))
                hit = True
            # newest first: the first page holding a play of these seasons holds their last one. A page of other
            # seasons' plays says nothing, and an empty one may be cut short (_tautulli_rows then raises): read on
            if hit:
                break
    if undated and not any(lasts):
        raise RuntimeError("Plex says it was played, but not when")
    return max([x for x in lasts if x] or [0]) or None


def _ls_save_entry(model, n, k, e):
    """write one entry of Leaving Soon's state over the file as it is now (a Keep or hold the owner set meanwhile,
    or another title's delete, is kept)"""
    st = read_ls_state(model)
    inst = st["instances"].setdefault(n, {"entries": {}, "held": {}})
    inst["entries"][k] = e
    write_ls_state(model, {n: inst})


def ls_unclear(e):
    """a delete sent with no clear answer: none at all, a gateway's 502/503/504, or a 200 nobody can read. The arr may
    have done it. A refusal (any other HTTP status, or a gate's) is clear"""
    if isinstance(e, Abort):
        return False
    return write_outcome(e) == "unknown" or \
        (isinstance(e, RuntimeError) and not re.match(r"^DELETE \S+: HTTP \d{3}", str(e)))


def ls_gone_now(cli, path):
    """is this record gone from the arr? True (the arr's own 404), False (still there), None (can't be read). A proxy
    may answer 404 for an arr that is restarting, and the arr's 404 need not say whose it is (Radarr 7's is empty). So
    only a 404 between two answers of the arr itself counts, and never one with a web page in it"""
    def up():
        st = cli.get("/system/status")
        return isinstance(st, dict) and str(st.get("appName") or "").lower() == cli.app
    try:
        if not up():
            return None
        try:
            return False if cli.get(path) else None
        except RuntimeError as e:
            return True if re.match(r"^GET \S+: HTTP 404(?!\s*<)", str(e)) and up() else None
    except (RuntimeError, *NO_ANSWER_ERRORS):
        return None


LS_MAYBE_DELETED = "it may or may not have been deleted: look in Radarr/Sonarr before you press Delete again"


def ls_delete_one(model, conf, r, clients, comps, watch, seerr, window, now_ts, jpath, recycle, st):
    """one title: read Leaving Soon's state, the overlay and the arr again, judge it again (as if monitored), read its
    last play again, then delete it with its files (or, per_season, unmonitor its matching seasons and delete their
    episode files). The state is written right after the delete. -> (ok, words)"""
    n, k, app = r["instance"], r["key"], r["app"]
    cli = clients[n][0]
    c = comps[n]
    # the state file (Keep, held, owner, deleted) and the overlay's Keep, read again now
    st = read_ls_state(model)
    inst = st["instances"].setdefault(n, {"entries": {}, "held": {}})
    e = inst["entries"].get(k)
    if os.path.exists(model.overlay_path):
        model.o = load_overlay(model.overlay_path)
    why = ls_delete_refusal(model, conf, n, k, e, inst.get("held") or {}, c, now_ts, inst) if e else "not in Leaving Soon"
    if why:
        return False, f"{r['title']}: {why}; not deleted"
    ipath = f"/{'movie' if app == 'radarr' else 'series'}/{int(r['id'])}"
    cur = cli.get(ipath) or {}
    if cur.get("id") != r["id"] or ls_key(app, cur) != k:
        return False, f"{r['title']}: Radarr/Sonarr's record changed; not deleted"
    if r["seasons"] is None and ls_size_shown(ls_item_size(cur)) != ls_size_shown(r["size"]):
        return False, f"{r['title']}: {LS_SIZE_CHANGED}; not deleted"
    if r["seasons"] is not None and ls_season_sizes(cur, r["seasons"]) != r.get("season_sizes"):
        return False, f"{r['title']}: {LS_SIZE_CHANGED}; not deleted"
    extra = dict(c["extra"], ignore_monitored=True, file_came=ls_file_came(cli, app))
    if cur.get("tags"):                    # a keep tag added since the page was read counts too
        keep = {str(x).strip().lower() for x in c["lib"].get("keep_tags", list(LS_KEEP_TAGS)) or [] if str(x).strip()}
        if keep:
            extra["keep_tags"] = keep
            extra["tag_names"] = {t.get("id"): str(t.get("label") or "").strip().lower()
                                  for t in cli.get("/tag") or [] if isinstance(t, dict)}
    ok, why, _ = ls_judge(model, n, app, cur, c["profiles"], c["lib"], c["plex"], watch, seerr, now_ts, window, extra)
    if not ok:
        return False, f"{r['title']}: no longer matches the rules ({why}); not deleted"
    seasons = None
    if r["seasons"] is not None:
        seasons = [s for s in r["seasons"] if s in ((extra.get("_seasons") or {}).get(k) or [])]
        if not seasons:
            return False, f"{r['title']}: its seasons no longer match; not deleted"
    last = (extra.get("_last") or {}).get(k)
    if last and _ts(e.get("entered")) and last > e["entered"]:
        return False, f"{r['title']}: played since it entered Leaving Soon; not deleted"
    if e.get("status") == "unmonitored" or e.get("unmonitored_at"):
        # Leaving Soon unmonitored it: someone monitoring it again since is a "keep it", whatever the rules say
        if seasons is None and cur.get("monitored"):
            return False, f"{r['title']}: monitored again since Leaving Soon unmonitored it; not deleted"
        # an entry without the list is from before it was kept: any of its seasons
        ours = e.get("unmonitored_seasons") if isinstance(e.get("unmonitored_seasons"), list) else seasons
        if seasons is not None and ls_monitored_seasons(cur, [s for s in seasons if s in ours]):
            return False, f"{r['title']}: monitored again since Leaving Soon unmonitored it; not deleted"
    # before the reads below: a slow Plex puts no time between them and the delete
    if ls_playing_on_plex(model, conf, n, app, cur, c):
        return False, f"{r['title']}: it is playing on Plex now; not deleted"
    try:
        # the item as listed now, not as it entered: Jellyfin gives an upgraded movie a new id
        last2 = ls_last_played_now(model, conf, n, app, (c.get("plex") or {}).get(k, {}).get("rk") or e.get("rk"),
                                   seasons, window, time.time())
        for srv, d in (extra.get("others") or {}).items():       # 1.2.8: and on each other server that has it, any season
            for x in d.get(k) or []:
                last2 = max(last2 or 0, ls_last_played_now(model, conf, n, app, x.get("rk"), None, window, time.time(), srv) or 0) or None
    except (RuntimeError, Abort, OSError) as err:
        return False, f"{r['title']}: its last play could not be read again ({redact(err)[:100]}); not deleted"
    if last2 and _ts(e.get("entered")) and last2 > e["entered"]:
        return False, f"{r['title']}: played since it entered Leaving Soon (read again just now); not deleted"
    if seerr is not None:
        # 1.3.1 (state-4): the requests too, for each title: one made while the titles before it were deleted keeps it
        try:
            seerr = ls_seerr_now(model)
        except (RuntimeError, Abort, OSError) as err:
            return False, f"{r['title']}: its requests in Seerr could not be read again ({redact(err)[:100]}); not deleted"
        why = ls_saved_since(e, {"asked": (_ls_seerr(seerr, app, cur) or {}).get("last")}, time.time(), ls_grace_secs(conf))
        if why:
            return False, f"{r['title']}: {why}; not deleted"
    # that read asks for the media server's own item: a play the lists above missed (another title there) counts too
    extra["last_now"] = last2
    ok, why, _ = ls_judge(model, n, app, cur, c["profiles"], c["lib"], c["plex"], watch, seerr, now_ts, window, extra)
    if not ok or (seasons and set(seasons) - set((extra.get("_seasons") or {}).get(k) or [])):
        return False, f"{r['title']}: no longer matches the rules ({why}); not deleted"
    if seasons is None:
        why = ls_delete_path_refusal(model, cli, cur)
        if why:
            return False, f"{r['title']}: {why}; its files are not deleted"
    files = None
    if seasons is not None:
        try:                                    # 1.2.7: an answer that is no list is no "nothing left to delete"
            files = get_list(cli, f"/episodefile?seriesId={int(r['id'])}")
        except (RuntimeError, *NO_ANSWER_ERRORS) as err:
            return False, f"{r['title']}: its files could not be read ({redact(err)[:100]}); nothing changed"
    # the last read before the first write: someone can take it out while the confirm page is open
    why = ls_not_in_collection(model, conf, n, k, e, c)
    if why:
        return False, f"{r['title']}: {why}; not deleted"
    info = {"title": str(r["title"])[:120], "instance": n, "id": r["id"], "key": k, "path": str(r.get("path") or ""),
            "size": r.get("size"), "seasons": seasons, "recycle_bin": recycle.get(n) or None}
    _ActJournal.current_item = r["id"]
    excl = "true" if conf["delete"]["add_import_exclusion"] else "false"
    if seasons is None:
        path = (f"/movie/{int(r['id'])}?deleteFiles=true&addImportExclusion={excl}" if app == "radarr" else
                f"/series/{int(r['id'])}?deleteFiles=true&addImportListExclusion={excl}")
        cli.journal = _LsDeleteJournal(jpath, f"Leaving Soon: delete {r['title']} and its files", info)
        cli.ls_delete_paths = {path}
        unclear = ""
        try:
            cli.delete(path)
        except (RuntimeError, *NO_ANSWER_ERRORS) as err:
            if not ls_unclear(err):
                raise
            unclear = redact(err)[:100]
            if not ls_gone_now(cli, ipath):
                return False, f"{r['title']}: no clear answer to the delete ({unclear}); {LS_MAYBE_DELETED}"
        finally:
            cli.ls_delete_paths = None                         # a failed send never leaves its path allowed
        e["deleted_at"] = int(time.time())
        e["deleted"] = "title"
        _ls_save_entry(model, n, k, e)                         # right after the delete, before anything else
        if unclear:
            return True, f"{r['title']} ({_gb_words(r.get('size'))}; no clear answer, but it is gone from Radarr/Sonarr)"
        try:
            still = cli.get(ipath)
        except RuntimeError as err:
            still = None if "HTTP 404" in str(err) else {"?": 1}
        if still:
            return True, f"{r['title']} ({_gb_words(r.get('size'))}; Radarr/Sonarr still lists it: look again)"
        return True, f"{r['title']} ({_gb_words(r.get('size'))})"
    files = [f for f in files if f.get("seasonNumber") in seasons and _plain_int(f.get("id"))]
    cli.journal = _LsDeleteJournal(jpath, f"Leaving Soon: delete {r['title']} season(s) "
                                          f"{', '.join(str(s) for s in seasons)}", dict(info, files=len(files)))
    paths = [f"/episodefile/{f['id']}" for f in files]
    # unmonitored first, so a delete that stops part way never leaves a season monitored with files gone (the arr
    # would search it again); what was deleted is recorded whatever happens
    cli.monitor_target = ipath                  # the client takes a monitored PUT for this one series only
    try:
        for s in seasons:
            rec = cli.get(ipath) or {}
            if any(x.get("seasonNumber") == s and x.get("monitored") for x in rec.get("seasons") or []):
                set_monitored(cli, app, r["id"], False, s, n, r["title"])
                # recorded at once: if the delete stops now, the title stays on the page to be tried again
                if not e.get("unmonitored_at") or "unmonitored_seasons" in e:
                    e["unmonitored_at"] = e.get("unmonitored_at") or int(time.time())
                    ls_note_unmonitored(e, [s])
                    _ls_save_entry(model, n, k, e)
    except BaseException:
        cli.monitor_target = None               # a failed unmonitor never leaves the PUT allowed
        raise
    # the season flag is not enough: each episode's own flag is read, and a monitored one stops the delete (the arr
    # would search for it as soon as its file is gone)
    try:
        left = season_episodes_monitored(cli, r["id"], seasons)
    except (RuntimeError, Abort, OSError) as err:
        cli.monitor_target = None
        return False, f"{r['title']}: its episodes could not be read ({redact(err)[:100]}); no file deleted"
    if left:
        cli.monitor_target = None
        return False, (f"{r['title']}: season(s) {', '.join(str(s) for s in seasons)} are unmonitored, but "
                       f"{len(left)} of their episodes are still monitored; no file deleted. {LS_EPISODES_FIX}")
    gone = []
    try:
        cli.ls_delete_paths = set(paths)
        for f, p in zip(files, paths):
            try:
                cli.delete(p)
            except (RuntimeError, *NO_ANSWER_ERRORS) as err:
                if not ls_unclear(err):
                    raise
                if not ls_gone_now(cli, p):
                    return False, (f"{r['title']}: {len(gone)} of {len(paths)} file(s) deleted, then no clear answer "
                                   f"({redact(err)[:100]}) for one more; {LS_MAYBE_DELETED}")
            gone.append(f.get("seasonNumber"))
    finally:
        cli.ls_delete_paths = None
        touched = sorted(set(gone))
        full = len(gone) == len(paths)
        if full or touched:
            done_s = seasons if full else [s for s in touched if gone.count(s) == sum(
                1 for f in files if f.get("seasonNumber") == s)]
            e["seasons"] = [s for s in e.get("seasons") or [] if s not in done_s]
            e["deleted_seasons"] = sorted(set(e.get("deleted_seasons") or []) | set(done_s))
            if not full:
                e["partly_deleted_seasons"] = sorted(set(e.get("partly_deleted_seasons") or []) |
                                                     (set(touched) - set(done_s)))
                e["deleted_files"] = int(e.get("deleted_files") or 0) + len(gone)
            if not e["seasons"]:
                e["deleted_at"] = int(time.time())
            e["deleted"] = "seasons"
            _ls_save_entry(model, n, k, e)
    left = [f for f in cli.get(f"/episodefile?seriesId={int(r['id'])}") or []
            if isinstance(f, dict) and f.get("seasonNumber") in seasons]
    return True, (f"{r['title']} season(s) {', '.join(str(s) for s in seasons)}: {len(paths)} file(s), "
                  f"{_gb_words(r.get('size'))}, seasons unmonitored" + (f" ({len(left)} file(s) still listed: look "
                                                                         "again)" if left else ""))


def _ls_seerr_only(model, args, conf, sel, jpath, out):
    """Clear in Seerr for a title that left Leaving Soon by unmonitor (or whose delete just ran): no arr write"""
    n, k = sel
    st = read_ls_state(model)
    e = ((st["instances"].get(n) or {}).get("entries") or {}).get(k)
    if not isinstance(e, dict) or e.get("status") == "owner" or not (e.get("unmonitored_at") or
                                                                     e.get("status") == "unmonitored" or
                                                                     e.get("deleted") == "title"):
        die("Clear in Seerr is for a title Leaving Soon unmonitored (or deleted) after its grace period")
    if e.get("deleted") == "seasons" or "seasons" in e or e.get("deleted_seasons"):
        die("Leaving Soon took only some seasons of it: clearing the whole show in Seerr would be wrong, so its request "
            "stays")
    if not getattr(args, "preview", False) and not getattr(args, "understood", False):
        die(f"tick \"{LS_SEERR_UNDERSTOOD}\" first: nothing was cleared")
    clients = connect(model, only=[n])
    cli, app = clients[n][0], clients[n][1]
    try:
        it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{int(e['id'])}") or {}
    except RuntimeError:
        it = {}
    if ls_key(app, it) != k:
        kind, num = k.split(":")
        it = {"tmdbId": int(num)} if kind == "tmdb" else {"tvdbId": int(num)}
    label = str(e.get("title") or k)[:120]
    _ActJournal.current_item = e.get("id") if _plain_int(e.get("id")) else None
    held = ls_held_elsewhere(app, k, *others_now(model, n, app))
    if getattr(args, "preview", False):
        p = seerr_clear(model, app, it, label, jpath, preview=True, n=n, held=held)
        return out(ok=True, preview=dict(p, title=label, instance=n, key=k))
    return out(ok=True, message=seerr_clear(model, app, it, label, jpath, n=n, held=held))


