# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= safe commands (the page's buttons)
# These run on protected libraries too, one button press each, journaled. They search,
# refresh or grab one title and change no setting, file or profile. Deletes and profile edits stay plan -> apply.
# episode search and releases, queue Grab now, Unblock, Rename one title, Plex
# refresh and date-added fix for one item, NZBGet resume, Leaving Soon Keep, and Snooze/Unsnooze in the upgrade
# search. The last two write only this tool's own state (no arr or Plex call).
SAFE_ACTIONS = ("search", "refresh", "releases", "grab", "subs", "sab-resume", "monitor", "unmonitor", "queue-remove",
                "delete-file", "episode-search", "episode-releases", "queue-grab", "unblock", "rename",
                "plex-refresh", "plex-fix-date", "nzbget-resume", "ls-keep", "snooze", "unsnooze", "ms-fix-date",
                "ms-refresh", "add-title", "snooze-series", "unsnooze-series", "sweep-allow", "sweep-hold",
                "queue-keep")
# 1.1.1: Allow an upgrade… (sweep-allow, after an amber confirm with a tick box) and its undo Hold
# again (sweep-hold, one click): one allow per upgrade-search target in sweep-meta.json, this tool's own state, never
# an arr call. The allow lifts only the hand-picked, score-drift and compact-collection guards (SWEEP_ALLOW_GUARDS), for
# the files the confirm named (files_fp): once they change, the allow ends by itself.
# The Apps page's fix buttons. Each one changes one named field of one record the app
# has now (an indexer, a delay profile, the media-management settings), or runs one test or sync, after a confirm page
# with the exact before -> after; protect mode included, journaled without the record (it carries keys). Undo sends
# the old value back through the same action. indexer-delete is the one delete: an indexer with no definition, enabled or
# not, behind a danger confirm with a required tick box; it has no undo.
REJECT_BLOCKLISTED_FIELD = "rejectBlocklistedTorrentHashesWhileGrabbing"
# 1.1.3 (A6): Prowlarr has its own value of this setting for each app and writes it into every indexer it keeps there on
# every sync (Prowlarr's Sonarr and Radarr applications, SyncRejectBlocklistedTorrentHashesWhileGrabbing, off unless
# turned on), so on those indexers only Prowlarr's own switch lasts. 1.1.10: prowlarr-app-reject turns that one on, app
# by app; the words say where it is by hand
# (the setting's own name ends in "While Grabbing": left off, Apps' narrow column ran to four lines)
PROWLARR_REJECT_WHERE = "Settings → Apps → the app (Show Advanced) → Sync Reject Blocklisted Torrent Hashes"
PROWLARR_REJECT_FIX = "Prowlarr sets this on every sync. Turn it on in Prowlarr: " + PROWLARR_REJECT_WHERE


def prowlarr_synced(name):
    """whether an arr's indexer is one Prowlarr keeps in step: Prowlarr names those "<name> (Prowlarr)" """
    return str(name or "").rstrip().endswith("(Prowlarr)")


def reject_blocklisted_fix(prowlarr, own):
    """the Apps finding's fix: in Prowlarr for the indexers it syncs, in the app for the ones added there"""
    here = "Settings → Indexers → edit (Show Advanced)"
    if not prowlarr:
        return "Turn on Reject Blocklisted Torrent Hashes While Grabbing in each one: " + here
    return PROWLARR_REJECT_FIX + (". For an indexer that isn't from Prowlarr: " + here if own else "")


INDEXER_LOW_PRIORITY = 50           # Prowlarr's lowest priority (1..50, 25 is its default)
FIX_FIELD_ACTIONS = {               # do -> (app, field, the button's value, allowed values (an Undo's too), words)
    "indexer-disable": ("prowlarr", "enable", False, (True, False), "Enabled"),
    "indexer-priority": ("prowlarr", "priority", INDEXER_LOW_PRIORITY, tuple(range(1, 51)), "Priority"),
    "indexer-reject-blocklisted": ("arr", "fields." + REJECT_BLOCKLISTED_FIELD, True, (True, False),
                                   "Reject Blocklisted Torrent Hashes While Grabbing"),
    "prowlarr-app-reject": ("prowlarr app", "fields." + PROWLARR_APP_REJECT_FIELD, True, (True, False),
                            "Sync Reject Blocklisted Torrent Hashes While Grabbing"),
    "delay-protocol": ("arr", "preferredProtocol", "torrent", ("usenet", "torrent"), "Preferred Protocol"),
    "mm-propers": ("arr", "downloadPropersAndRepacks", "doNotPrefer", ("preferAndUpgrade", "doNotUpgrade",
                                                                       "doNotPrefer"), "Propers and Repacks"),
    "mm-episode-title": ("sonarr", "episodeTitleRequired", "bulkSeasonReleases",
                         ("always", "bulkSeasonReleases", "never"), "Episode Title Required"),
}
# Fix buttons whose value is worked out from what the app has now (1.0.7), not fixed by the button. An Undo sends the
# old value back (--value), accepted only as the before of the newest journaled change, as for FIX_FIELD_ACTIONS.
#   cutoff-score: one quality profile's Upgrade Until Custom Format Score set to the most its formats can reach
#     together (the Apps finding "Cutoff score out of reach"); never where the plan sets it (Managed libraries).
#   proxy-host: Prowlarr's FlareSolverr indexer proxy Host pointed at this container's Cloudflare cache, only while
#     cloudflare.proxy is on and the cache answers, after Prowlarr's own test of the new Host passes.
FIX_COMPUTED_ACTIONS = {            # do -> (app, field, words)
    "cutoff-score": ("arr", "cutoffFormatScore", "Upgrade Until Custom Format Score"),
    "proxy-host": ("prowlarr", "fields.host", "Host"),
}
CUTOFF_SCORE_MAX = 1000000
PROXY_HOST_RX = re.compile(r"^https?://[A-Za-z0-9][A-Za-z0-9.-]{0,252}(?::\d{1,5})?/?\Z")
# ---- the table of writes (1.1.8; AGENTS.md, "One table of writes"). One row per page command, with what decides how it
# is offered; the lists below are worked out from it. The Apps fix buttons are here so far: a command not in it keeps its
# lists by hand. The live checks, their order and an Undo's rights stay code (act_fix).
#   app: whose record; kind: what it does; confirm: "confirm", "danger" or "none" (one press); cap: records a press;
#   target: takes a record's id; undo: how it is put back ("" = none); script, schedule: whether page script may send it,
#   whether a job may run it
FIX_TARGETS_MAX = 20
_SAME = "the same button with the old value"


class WriteRow:
    def __init__(self, app, kind, confirm, cap, target, undo, script, schedule):
        self.app, self.kind, self.confirm, self.cap, self.target = app, kind, confirm, cap, target
        self.undo, self.script, self.schedule = undo, script, schedule


WRITE_TABLE = {
    "indexer-disable": WriteRow("prowlarr", "field", "confirm", 1, True, _SAME, False, False),
    "indexer-priority": WriteRow("prowlarr", "field", "confirm", 1, True, _SAME, False, False),
    "indexer-reject-blocklisted": WriteRow("arr", "field", "confirm", FIX_TARGETS_MAX, True, _SAME, False, False),
    # Prowlarr's record, for one library: the press names the library, and arrtool checks that the app is that one's
    "prowlarr-app-reject": WriteRow("prowlarr app", "field", "confirm", 1, True, _SAME, False, False),
    "delay-protocol": WriteRow("arr", "field", "confirm", 1, True, _SAME, False, False),
    "mm-propers": WriteRow("arr", "field", "confirm", 1, False, _SAME, False, False),
    "mm-episode-title": WriteRow("sonarr", "field", "confirm", 1, False, _SAME, False, False),
    "cutoff-score": WriteRow("arr", "computed", "confirm", 1, True, _SAME, False, False),
    "proxy-host": WriteRow("prowlarr", "computed", "confirm", 1, True, _SAME, False, False),
    # 1.3.0 (X11-5, the owner's yes of 2026-12-29): a test changes no setting, so it is one press
    "prowlarr-retest": WriteRow("prowlarr", "run", "none", 1, True, "", False, False),
    "arr-retest": WriteRow("arr", "run", "none", 1, False, "", False, False),
    "prowlarr-sync": WriteRow("prowlarr", "run", "confirm", 1, False, "", False, False),
    "indexer-delete": WriteRow("prowlarr", "delete", "danger", 1, True, "", False, False),
    "indexer-suggested": WriteRow("prowlarr", "batch", "confirm", FIX_TARGETS_MAX, True,
                                  "indexer-priority, one indexer at a time", False, False),
}


def write_rows(**want):
    """the commands of WRITE_TABLE whose row has these values, in the table's order"""
    return tuple(do for do, r in WRITE_TABLE.items() if all(getattr(r, k) == v for k, v in want.items()))


FIX_RUN_ACTIONS = write_rows(kind="run")                # no setting changes
FIX_DANGER_ACTIONS = write_rows(confirm="danger")
# Indexers' "Set the suggested priorities…": each indexer's Priority to the scorecard's suggestion, the numbers read by
# arrtool from its own scorecard.json (never from the request; --target is that report's time, so a confirm opened on
# an older report is refused). Each write is journaled as an indexer-priority change: its Undo is that button's Undo.
FIX_BATCH_ACTIONS = write_rows(kind="batch")
FIX_ACTIONS = tuple(FIX_FIELD_ACTIONS) + tuple(FIX_COMPUTED_ACTIONS) + FIX_RUN_ACTIONS + FIX_DANGER_ACTIONS + \
    FIX_BATCH_ACTIONS
FIX_PROWLARR_ACTIONS = write_rows(app="prowlarr")
FIX_NO_TARGET_ACTIONS = write_rows(kind="field", target=False)      # one media-management record per app: no --target
SAFE_ACTIONS += FIX_ACTIONS
# the page asks "are you sure?" first for these (and for import-as --apply, which is its own command)
CONFIRM_ACTIONS = ("monitor", "unmonitor", "queue-remove", "queue-keep", "delete-file", "unblock", "rename",
                   "plex-fix-date", "ms-fix-date", "add-title", "sweep-allow") + tuple(
                       do for do in FIX_ACTIONS if WRITE_TABLE[do].confirm != "none")
# these print a read-only preview (act ... --preview) that the confirm page shows
PREVIEW_ACTIONS = ("unblock", "rename", "plex-fix-date", "ms-fix-date", "add-title", "sweep-allow",
                   "queue-keep") + FIX_ACTIONS
QUEUE_KEEP_NOT_TORRENT = ("only a torrent can be taken off the queue this way (Radarr/Sonarr says this download is "
                          "not a torrent): use Remove… instead. Nothing was sent")
# Queue's Remove… of a torrent that leaves the client with its files (8a, 2026-12-21): the red confirm's tick box,
# checked by the service and here, right before the send
QUEUE_REMOVE_FILES_UNTICKED = ("queue-remove needs --understood (the confirm page's tick box: the torrent and its "
                               "downloaded files are deleted from the download client); nothing was sent")
QUEUE_REMOVE_KEPT_AS_SAID = "the confirm page said it stays"
# Rename… of one title or season with more files than this has a tick box on its confirm page, checked by the service and
# here (1.3.0, the owner's yes of 2026-12-29); Rename selected… (--bulk) always has it
RENAME_TICK_FILES = 20
RENAME_UNTICKED = (f"rename of more than {RENAME_TICK_FILES} files needs --understood (the confirm page's tick box: no button puts "
                   "the old names back); nothing was renamed")
SAFE_RELEASES_MAX = 150
SNOOZE_DAYS = ("7", "30", "90", "forever")
SNOOZE_FOREVER = 4102444800      # 2100-01-01: "forever" is a `next` no sweep reaches (plan_skip compares it)
QUEUE_GRAB_STATES = ("delay", "pending")
# The page's bulk forms of these one-title commands (To fix → a section's bar → "Search the ticked…" and its kin,
# POST /fix/bulk-act, 1.0.9). Each title is still the single command above, sent once per title with its own checks and
# journal line; --bulk=N says how many commands the press sends, and a press past the command's cap is refused here as
# well as in the service. Never a delete, a move or a removal. Monitor (1.1.1, approved by the owner 2026-12-19) only
# as To fix's capped "Monitor the ticked…" behind its red confirm: monitoring turns the arr's own searching on.
BULK_ACT_MAX = {"search": 10, "episode-search": 10, "subs": 10, "unmonitor": 10, "refresh": 20, "plex-refresh": 20,
                "ms-refresh": 20,                    # 1.3.0: Jellyfin and Emby (the owner's yes, 2026-12-29)
                "monitor": 25, "sweep-allow": 25,
                "rename": 10,                        # 1.3.0: Rename selected… (the owner's yes, 2026-12-29)
                "snooze": 40, "snooze-series": 40,   # Skip: the page's own limit, ACT_BURST (40 in 10 minutes)
                "unsnooze": 40, "unsnooze-series": 40}   # 1.3.0: Stop skipping for several (the owner's yes, 2026-12-29)
# the bulk confirm's tick box ("I checked the list: search these 3 titles"): the service sends --understood with
# --bulk only after the owner ticked it, and a --bulk command without it is refused here before anything is read
# Report only: a bulk press may send only these (Skip: this tool's own state, never an app); any other --bulk
# command is refused here before anything is read or journaled, as well as in the service
BULK_REPORT_ONLY_OK = ("snooze", "snooze-series")
# the owner's decision of 2026-12-21 (1.1.2): no tick box for the bulk forms that delete nothing and change no
# setting (Search, Search subtitles, Rescan, Refresh in Plex). Their confirm page, cap and journal stay; every other
# --bulk command still needs --understood
BULK_ACT_NO_TICK = ("search", "episode-search", "subs", "refresh", "plex-refresh")
BULK_ACT_UNTICKED = ("--bulk needs --understood (the confirm page's tick box \"I checked the list: …\"); "
                     "nothing was sent")


def bulk_act_refusal(do, n):
    """None when act --do=DO may be one of N commands of one bulk press; else why not"""
    if n is None:
        return None
    cap = BULK_ACT_MAX.get(do)
    if cap is None:
        return f"--bulk: {do} has no bulk form"
    if not _plain_int(n) or not 1 <= n <= cap:
        return f"--bulk: at most {cap} {do} commands a press"
    return None


def safe_command_body(app, do, item, season=None):
    """the /command body for a search or refresh of one title (a season with season); None when it has none"""
    if app == "radarr":
        name = {"search": "MoviesSearch", "refresh": "RefreshMovie"}.get(do)
        return {"name": name, "movieIds": [item]} if name else None
    if app == "sonarr":
        if do == "search" and season is not None:
            return {"name": "SeasonSearch", "seriesId": item, "seasonNumber": season}
        name = {"search": "SeriesSearch", "refresh": "RefreshSeries"}.get(do)
        return {"name": name, "seriesId": item} if name else None
    return None


def release_peer_count(r, key):
    """a release's seeders or leechers as the indexer reported them: a count (0 is a real zero), or None when it is
    unknown: the indexer left it out, or the release is Usenet, which has no peers to count"""
    v = r.get(key)
    if str(r.get("protocol") or "").lower() != "torrent" or isinstance(v, bool) or not isinstance(v, int) or v < 0:
        return None
    return v


def release_row(r):
    """one Interactive Search result as the page shows it: known fields only, plain values"""
    q = ((r.get("quality") or {}).get("quality") or {}).get("name")
    return {"guid": str(r.get("guid") or "")[:SAFE_GUID_MAX], "indexerId": r.get("indexerId"),
            "title": str(r.get("title") or "")[:300], "indexer": str(r.get("indexer") or "")[:80],
            "size": r.get("size") if isinstance(r.get("size"), (int, float)) else None,
            "age": r.get("age") if isinstance(r.get("age"), int) else None,
            "protocol": str(r.get("protocol") or ""), "quality": str(q or ""),
            "score": r.get("customFormatScore") if isinstance(r.get("customFormatScore"), int) else None,
            "formats": [str(f.get("name")) for f in r.get("customFormats") or [] if isinstance(f, dict)][:12],
            "languages": [str(x.get("name")) for x in r.get("languages") or [] if isinstance(x, dict)][:6],
            "seeders": release_peer_count(r, "seeders"), "leechers": release_peer_count(r, "leechers"),
            "rejected": bool(r.get("rejected")), "rejections": [str(x)[:200] for x in r.get("rejections") or []][:6],
            "fullSeason": bool(r.get("fullSeason"))}


def set_monitored(cli, app, item, on, season, n, label, model=None):
    """monitor or unmonitor one movie, one series, or one season of a series: the arr's own record with only the
    monitored flag changed (the client checks that nothing else differs)"""
    path = f"/{'movie' if app == 'radarr' else 'series'}/{item}"
    rec = cli.get(path) or {}
    if rec.get("id") != item:
        die(f"{n} has no title {item}")
    if season is not None:
        if app != "sonarr":
            die("a season is a Sonarr thing")
        hit = [x for x in rec.get("seasons") or [] if x.get("seasonNumber") == season]
        if not hit:
            die(f"{label} has no season {season}")
        hit[0]["monitored"] = on
    else:
        rec["monitored"] = on
    rec.pop("statistics", None)
    # 1.2.10 (J5-2): the app can have another title under that number than the button's row had (it was rebuilt): the
    # answer and the journal name the one that was changed
    live = str(rec.get("title") or "").strip()[:120]
    if live and not str(label).startswith("#") and not _same_row_title(live, str(label), n):
        live = redact(live)
        # 1.3.0 (171a): the last audit knew another title under this number, or the app was rebuilt lately: refused
        v = library_ids(model).get(n) if model else None
        ext, reb = rec.get("tmdbId" if app == "radarr" else "tvdbId"), ((v or {}).get("rebuilt") or {}).get("at") or ""
        if v and (v["ids"].get(str(item), ext) != ext or reb > (now() - datetime.timedelta(days=30)).isoformat()):
            die(f"Nothing was changed: number {item} in {n} is {live} now, not {label}. {n} was rebuilt since that page was made. "
                "Open the title's own page and press it there")
        label = f"{live} (the button said {label})"
        if isinstance(getattr(cli, "journal", None), _ActJournal):
            cli.journal.what += f" (that number is {live} now)"
    cli.put(path, rec)
    return f"{n}: {label}{f' season {season}' if season is not None else ''} is now {'monitored' if on else 'unmonitored'}"


class _ActJournal(Journal):
    """the safe commands' journal: every row also says what the button was, for History, and the arr's id of the
    title it acted on (item; set by cmd_act for this process), so a title's page finds its own commands by id"""
    current_item = None
    sent_ok = []        # this process's writes the app accepted ("METHOD path"): cmd_act names them if a later one fails
    in_doubt = ""       # the write sent last ("METHOD path") while its answer isn't known
    part = ""           # what was done and what wasn't, in words, when a later write of this button fails
    by_hand = ""        # how to finish it in the app then, when the button can't be pressed for it again

    def __init__(self, path, what, extra=None):
        super().__init__(path)
        self.what = what
        self.extra = dict(extra or {})          # ids only (the queue Remove's downloadId)

    def write(self, inst, method, path, body, old=None, **extra):
        if _ActJournal.current_item is not None and "item" not in extra:
            extra["item"] = _ActJournal.current_item
        for k, v in self.extra.items():
            extra.setdefault(k, v)
        super().write(inst, method, path, _act_journal_body(method, path, body), old, what=self.what, **extra)
        if str(method).upper() != "GET" and extra.get("phase"):
            if extra["phase"] == "ok":
                _ActJournal.sent_ok.append(f"{method} {path}")
            _ActJournal.in_doubt = f"{method} {path}" if extra["phase"] in ("attempt", "unknown") else ""


def _act_journal_body(method, path, body):
    """a monitor change PUTs the arr's whole movie or series record: the journal keeps only what changed (the id, the
    monitored flag, each season's flag), never the full record"""
    if method == "PUT" and isinstance(body, dict) and re.match(r"^/(movie|series)/\d+\Z", str(path)):
        out = {"id": body.get("id"), "monitored": body.get("monitored")}
        if isinstance(body.get("seasons"), list):
            out["seasons"] = [{"seasonNumber": s.get("seasonNumber"), "monitored": s.get("monitored")}
                              for s in body["seasons"] if isinstance(s, dict)]
        return out
    if method == "PUT" and isinstance(body, dict) and re.match(r"^/album/\d+\Z", str(path)):
        return {"id": body.get("id"), "edition": next((r.get("id") for r in body.get("releases") or [] if r.get("monitored")), None)}
    if method == "POST" and isinstance(body, dict) and path in ("/movie", "/series"):
        return {k: v for k, v in body.items() if k != "seasons"}
    if method == "POST" and path == "/command" and isinstance(body, dict) and body.get("name") == "ManualImport":
        # Force import: the download id and, per file, its base name and the title ids; never a full path, a
        # quality or language object
        fs = [f for f in body.get("files") or [] if isinstance(f, dict)] if isinstance(body.get("files"), list) else []
        out = {"name": "ManualImport", "importMode": body.get("importMode"),
               "downloadId": next((str(f.get("downloadId")) for f in fs if f.get("downloadId")), None), "files": []}
        for f in fs:
            row = {"file": os.path.basename(str(f.get("path") or ""))}
            for k in ("movieId", "seriesId", "albumId", "albumReleaseId"):
                if _plain_int(f.get(k)):
                    row[k] = f[k]
            if isinstance(f.get("episodeIds"), list):
                row["episodeIds"] = [x for x in f["episodeIds"] if _plain_int(x)]
            out["files"].append(row)
        return out
    return body


def _side_failed(journal, inst, method, shown, what, path, e, hide):
    """side_action's end when its write raised e: journaled as write_outcome says, then said that way. hide: the key"""
    http_e = isinstance(e, urllib.error.HTTPError)
    why = f"HTTP {e.code}" if http_e else redact(str(e)).replace(hide, "[redacted]")[:200]
    phase = write_outcome(e)
    journal.write(inst, method, shown, None, phase=phase,
                  error=why if http_e else short_error(why, 80) if isinstance(e, BadAnswer) else type(e).__name__)
    if phase == "unknown":
        die(maybe_done_words(what, why))
    die(f"{what}: {why}" + (f" on {path}" if http_e else ""))


def side_action(what, conf, header, query, path, params, journal, inst):
    """the one write each of Bazarr, SABnzbd and NZBGet may get from the page: Bazarr's "search missing subtitles"
    for one title, SABnzbd's resume, NZBGet's resumedownload. A fixed method, path and parameter set; journaled like
    an arr write."""
    report_only_gate(f"{what} {path}")
    if what == "NZBGet":
        if path != "/jsonrpc" or params != {"method": "resumedownload"}:
            die(f"BLOCKED: {path} on NZBGet: not one of the page's safe commands")
        return _nzbget_resume(conf, journal, inst)
    allowed = {("PATCH", "/api/movies"): {"radarrid", "action"}, ("PATCH", "/api/series"): {"seriesid", "action"},
               ("GET", "/api"): {"mode", "output"}}
    method = "GET" if what == "SABnzbd" else "PATCH"
    # an unknown method/path never matches, even with no parameters at all (set() == set() let it through)
    if (method, path) not in allowed or set(params) != allowed[(method, path)] or \
            params.get("action", "search-missing") != \
            "search-missing" or params.get("mode", "resume") != "resume":
        die(f"BLOCKED: {method} {path} on {what}: not one of the page's safe commands")
    env = conf.get("api_key_env") or ""
    key = os.environ.get(env) or ""
    if not key:
        die(f"environment variable {env or '(api_key_env not set)'} (the {what} API key) is not set")
    add_secret(key)
    q = dict(params, **({query: key} if query else {}))
    url = str(conf["url"]).rstrip("/") + path + "?" + urllib.parse.urlencode(q)
    shown = path + "?" + urllib.parse.urlencode(params)
    journal.write(inst, method, shown, None, phase="attempt")
    hdr = {"Accept": "application/json"}
    if header:
        hdr[header] = key
    try:
        with _SIDE_OPENER.open(urllib.request.Request(url, method=method, headers=hdr),
                               timeout=conf.get("timeout") or 30) as r:
            ans = write_answer(method, path, r.read(1 << 20), answer_type(r), json_only=what == "SABnzbd")
        if what == "SABnzbd" and not (isinstance(ans, dict) and isinstance(ans.get("status"), bool)):
            raise UnclearAnswer(f"{method} {path}: the answer is cut short or can't be read")
    except (BadAnswer, urllib.error.URLError, http.client.HTTPException, OSError) as e:
        _side_failed(journal, inst, method, shown, what, path, e, key)
    if what == "SABnzbd":
        # SABnzbd answers a refused call (a wrong key, say) with HTTP 200 and {"status": false, "error": ...}
        if not ans["status"]:
            why = redact(str(ans.get("error") or "status false")[:120]).replace(key, "[redacted]")
            journal.write(inst, method, shown, None, phase="error", error=why)
            die(f"SABnzbd refused the resume: {why}")
    journal.write(inst, method, shown, None, phase="ok")


def _nzbget_resume(conf, journal, inst):
    """NZBGet JSON-RPC resumedownload (the queue's download, as its Resume button): POST /jsonrpc with the control
    user and password from the variables user_env and pass_env name. NZBGet's own config is never read."""
    import base64
    user = os.environ.get(conf.get("user_env") or "") or ""
    pw = os.environ.get(conf.get("pass_env") or "") or ""
    if not pw:
        die(f"environment variable {conf.get('pass_env') or '(nzbget.pass_env not set)'} (the NZBGet password) is not "
            "set")
    tok = base64.b64encode(f"{user}:{pw}".encode()).decode()
    add_secret(pw)
    add_secret(tok)
    url = str(conf["url"]).rstrip("/")
    url = url if url.endswith("/jsonrpc") else url + "/jsonrpc"
    body = json.dumps({"method": "resumedownload", "params": [], "id": 1}).encode()
    journal.write(inst, "POST", "/jsonrpc resumedownload", None, phase="attempt")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json", "Authorization": "Basic " + tok})
    try:
        with _SIDE_OPENER.open(req, timeout=conf.get("timeout") or 30) as r:
            ans = write_answer("POST", "/jsonrpc", r.read(1 << 20), answer_type(r), json_only=True)
        if not isinstance(ans, dict) or not (ans.get("error") or isinstance(ans.get("result"), bool)):
            raise UnclearAnswer("POST /jsonrpc: the answer is cut short or can't be read")
    except (BadAnswer, urllib.error.URLError, http.client.HTTPException, OSError) as e:
        _side_failed(journal, inst, "POST", "/jsonrpc resumedownload", "NZBGet", "/jsonrpc", e, pw)
    if ans.get("result") is not True:
        err = ans.get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else err
        journal.write(inst, "POST", "/jsonrpc resumedownload", None, phase="error", error=str(msg or "no result")[:200])
        die(f"NZBGet did not resume: {redact(str(msg or 'no result'))[:150]}")
    journal.write(inst, "POST", "/jsonrpc resumedownload", None, phase="ok")


def ls_keep(model, n, item, key, label, jpath):
    """Leaving Soon's Keep on the page: hold this title out of the collection in Leaving Soon's own state (no Plex or
    arr call). The next leaving-soon run takes it out of the collection if it is in, never adds it back and never
    offers it for unmonitoring; the hold ends when the title is in Keep (the staged overlay entry, applied)."""
    if not re.match(r"^(tmdb|tvdb):\d{1,10}\Z", key or ""):
        die("--key: Leaving Soon's key for the title (tmdb:<id> or tvdb:<id>)")
    conf = leaving_soon_conf(model)
    if n not in conf["libraries"]:
        die(f"{n} is not a Leaving Soon library")
    with _run_lock(state_path(model, "leaving-soon.lock")) as mine:
        if not mine:
            die("leaving-soon is running now; try again in a minute")
        st = read_ls_state(model)
        inst = st["instances"].get(n) or {"entries": {}, "held": {}}
        e = (inst.get("entries") or {}).get(key)
        rep = read_json_quiet(state_path(model, LEAVING_SOON_REPORT)) or {}
        if ls_report_is_preview(rep):
            die(f"Leaving Soon's last look was a preview, made while it was off: {label} was not put in, so there is "
                "nothing to hold out. Keep works again after Leaving Soon's next sync")
        listed = any(isinstance(lb, dict) and lb.get("instance") == n and any(
            isinstance(x, dict) and x.get("key") == key and x.get("id") == item
            for x in (lb.get("in") or []) + (lb.get("added") or []))
            for lb in rep.get("libraries") or [] if isinstance(lb, dict))
        if not ((e and e.get("id") == item) or listed):
            die(f"{label} is not in Leaving Soon's last run for {n}; look at the page again")
        inst.setdefault("held", {})[key] = {"at": int(time.time()), "rules": leaving_soon_rules_hash(conf, n),
                                            "why": "Keep on the Leaving Soon page", "keep": True, "id": item,
                                            "title": label}
        j, jp, what = Journal(jpath), f"{LEAVING_SOON_STATE} hold {key}", f"Leaving Soon Keep: {label}"
        j.write("leaving-soon", "STATE", jp, None, phase="attempt", what=what)
        try:
            write_ls_state(model, {n: inst})
        except OSError as e:
            j.write("leaving-soon", "STATE", jp, None, phase="error", what=what, error=str(e)[:200])
            die(f"could not save Leaving Soon's state: {e}")
        j.write("leaving-soon", "STATE", jp, None, phase="ok", what=what)
    return (f"{label} is held out of {conf['collection']!r}: the next Leaving Soon run takes it out of the collection "
            "if it is in, and plan never offers it for unmonitoring")


def read_json_aside(path):
    """a state file that is only a baseline (alerts on what is new since): one that can't be read is moved aside as
    <name>.unreadable-<time> and the baseline starts over, instead of stopping every run until someone deletes it"""
    try:
        with open(path) as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            return d
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    dest = f"{path}.unreadable-{now():%Y%m%d-%H%M%S}"
    try:
        os.replace(path, dest)
        print(f"  note: {path} could not be read; moved to {dest}, starting over")
    except OSError:
        pass
    return {}


def sweep_snooze(model, n, app, item, season, days, label, jpath):
    """Snooze (days: 7/30/90/forever) or Unsnooze (days None) one upgrade-search target in sweep-meta.json, this
    tool's own state (sweep_meta_change: a running search takes it in before its next search)."""
    if app == "radarr" and season is not None:
        die("a movie has no season")
    if app == "sonarr" and season is None:
        die("--season: the sweep searches a series one season at a time")
    if days is not None and days not in SNOOZE_DAYS:
        die(f"--days: one of {', '.join(SNOOZE_DAYS)}")
    key = f"{n}:{item}:{'' if season is None else season}"

    def decide(meta):
        m = meta.get(key) if isinstance(meta.get(key), dict) else {}
        if days is None:
            own = meta.get(key + SWEEP_MISSING_KEY)          # a held season's missing episodes rest on their own
            # 1.2.0: a round of own_score that gained nothing rests on its own too
            rounds = m.get("own") if isinstance(m.get("own"), dict) else {}
            if not any((x.get("next") or 0) > time.time() for x in (m, own, rounds) if isinstance(x, dict)):
                die(f"{label} is not snoozed")
            last, sw = _read_sweep_state(model).get(key), model.c.get("sweep") or {}
            turn = turn_after(0, last if isinstance(last, (int, float)) else 0, sw, time.time())
            day = datetime.datetime.fromtimestamp(turn)
            # its loop_at stays: the same loop never puts it back to sleep
            return ({"key": key, "set": {"next": 0, "streak": 0, "pending": None}, "drop": ["manual", "loop_rest", "was_skipped", "own_rest"],
                     "wake": True, "wake_own": True},
                    f"Unsnooze: {label}", f"{label} is back in the upgrade search: it may pick it again" + (
                        f" from {day:%b} {day.day} on, {sw.get('recheck_days', 30)} days after its last search" if turn else ""))
        nxt = SNOOZE_FOREVER if days == "forever" else int(time.time() + int(days) * 86400)
        # 1.3.0 (C14-3): the title's own tmdb or tvdb id: a number can be another title's once the app was rebuilt
        ext = (library_ids(model).get(n) or {"ids": {}})["ids"].get(str(item))
        return ({"key": key, "set": {"next": nxt, "manual": days, "pending": None, "ext": ext}, "drop": ["was_skipped", "own_rest"]},
                f"Snooze {days}{'' if days == 'forever' else ' days'}: {label}",
                f"{label} is skipped in the upgrade search " + ("until you press Stop skipping" if days == "forever"
                                                                 else f"for {days} days"))
    return sweep_meta_change(model, key, jpath, decide)


SWEEP_ALLOW_UNTICKED = ("sweep-allow needs --understood (the confirm page's tick box: the upgrade search may replace "
                        "the file); nothing was changed")


def _sweep_key(n, app, item, season):
    if app == "radarr" and season is not None:
        die("a movie has no season")
    if app == "sonarr" and season is None:
        die("--season: the sweep searches a series one season at a time")
    if app not in ("radarr", "sonarr"):
        die("the upgrade search works on Radarr and Sonarr libraries")
    if not _plain_int(item):
        die("--item: Radarr/Sonarr's id for the title")
    return f"{n}:{item}:{'' if season is None else season}"


def sweep_allow_preview(model, n, app, item, season):
    """the confirm page of Allow an upgrade…: why-not for exactly this title (only reads), its
    target for this season, every guard that holds it and the files a download could replace. Refused when nothing
    holds it, or when a guard this button can't lift holds it (the until score, a block-scored file, unread history).
    -> {"key": "<files_fp>-<guard.guard>", "holds", "files", "files_n", "title", "season", "lane", "reason"}"""
    key = _sweep_key(n, app, item, season)
    clients = connect(model, [n])
    if n not in clients:
        die(f"{n}: not reachable now, so its files can't be read; try again later")
    it = clients[n][0].get(f"/movie/{item}" if app == "radarr" else f"/series/{item}")
    if not isinstance(it, dict) or it.get("id") != item:
        die(f"{n} has no title #{item}")
    res = why_not(model, {n: clients[n]}, "", season, picks=[(n, it)])
    t = (res.get("titles") or [{}])[0]
    want = "" if season is None else season
    tg = [x for x in t.get("targets") or [] if x.get("season") == want and x.get("holds")]
    if not tg:
        die(f"the upgrade search's guards don't hold {key} now" + (f": {t['verdict']}" if t.get("verdict") else
                                                                   " (Why not says what it does with it)"))
    x = tg[0]
    if x.get("allowed") and not str(x.get("skip") or "").startswith("held: "):
        die("you already let the upgrade search replace it: Hold again ends that")
    holds = [[str(h[0]), str(h[1])] for h in x["holds"] if isinstance(h, (list, tuple)) and len(h) == 2]
    kept = [h for h in holds if h[0] not in SWEEP_ALLOW_GUARDS]
    if kept:
        die(f"held because {SWEEP_GUARD_WORDS.get(kept[0][0], kept[0][0])}: this button lifts only the hand-picked, "
            f"score-drift and compact-collection guards ({kept[0][1]})")
    lift = [h[0] for h in holds]
    k = f"{x.get('files_fp')}-{'.'.join(lift)}"
    if not SWEEP_ALLOW_KEY_RX.match(k):
        die("the files of this target couldn't be read")
    return {"key": k, "holds": holds, "files": [str(f)[:200] for f in x.get("files_names") or []][:SWEEP_ALLOW_NAMES],
            "files_n": x.get("files_n") or 0, "title": t.get("title"), "year": t.get("year"), "season": want,
            "lane": x.get("lane"), "reason": str(x.get("reason") or "")[:300], "instance": n}


def sweep_allow(model, n, app, item, season, allow_key, label, jpath):
    """Allow an upgrade…: one allow, in sweep-meta.json, for one target: the guards allow_key names
    (only SWEEP_ALLOW_GUARDS) are lifted while its files are the ones the confirm named (allow_key's fingerprint).
    allow_key None: Hold again (the allow removed). This tool's own state, never an arr call (sweep_meta_change: a
    running search takes it in); journaled attempt, then ok or error"""
    key = _sweep_key(n, app, item, season)
    if allow_key is not None and not SWEEP_ALLOW_KEY_RX.match(str(allow_key)):
        die("--key: the confirm page's fingerprint of the files and the guards it lifts")

    def decide(meta):
        m = meta.get(key) if isinstance(meta.get(key), dict) else {}
        if allow_key is None:
            if "allow" not in m:
                die(f"{label}: the upgrade search isn't let to replace it")
            return ({"key": key, "drop": ["allow"]}, f"Hold again: {label}",
                    f"{label} is held by the upgrade search's guards again")
        fp, gs = allow_key.split("-", 1)
        gs = gs.split(".")
        if len(set(gs)) != len(gs):
            die("--key: each guard once")
        words = ", ".join(SWEEP_GUARD_WORDS[g] for g in gs)
        return ({"key": key, "set": {"allow": {"guards": gs, "fp": fp, "at": int(time.time())}}},
                f"Let the upgrade search replace: {label} (lifts: {words})",
                f"{label}: the upgrade search may replace it now ({words} no longer holds it). Once its files "
                "change, the guards hold it again")
    return sweep_meta_change(model, key, jpath, decide)


def plex_refresh_one(model, rk, jpath):
    """Plex's Refresh Metadata for one item in a section plex.sections lists: PUT /library/metadata/<rk>/refresh"""
    conf = plex_conf_or_none(model)
    if not conf:
        die('no "plex" block with sections in the config')
    pc = PlexClient(conf)
    secs, _ = plex_resolve_sections(pc, conf)
    md = (pc.get(f"/library/metadata/{rk}").get("Metadata") or [{}])[0]
    if str(md.get("librarySectionID") or "") not in {str(x["key"]) for x in secs}:
        die("that Plex item is not in a section plex.sections lists")
    title = md.get("grandparentTitle") or md.get("title") or f"#{rk}"
    if md.get("type") == "episode":
        title += f" S{_int0(md.get('parentIndex')):02d}E{_int0(md.get('index')):02d}"
    j = _ActJournal(jpath, f"Plex refresh: {str(title)[:150]}")
    path = f"/library/metadata/{rk}/refresh"
    j.write("plex", "PUT", path, None, phase="attempt")
    try:
        pc.put(path)
    except PlexUnsure as e:
        j.write("plex", "PUT", path, None, phase="unknown", error=redact(e)[:200])
        die(f"Plex gave no answer ({redact(e)[:120]}); it may still refresh")
    except RuntimeError as e:
        j.write("plex", "PUT", path, None, phase="error", error=redact(e)[:200])
        die(redact(e)[:200])
    j.write("plex", "PUT", path, None, phase="ok")
    return f"Plex is refreshing {title}"


def plex_fix_one(model, rk, section, apply, jdir):
    """plex-addedat for one item: the same plan (every rule: external-id match only, never later than Plex's date,
    the snapshot / history / fallback order), only this item's row. Without apply -> the row (the confirm page);
    with apply -> sets it locked and reads it back, journaled in a plex-addedat-*.jsonl journal (its undo works)."""
    conf = plex_conf_or_none(model)
    if not conf:
        die('no "plex" block with sections in the config')
    pc = PlexClient(conf)
    rep = read_json_quiet(state_path(model, ADDEDAT_REPORT)) or {}
    hit = next((r for r in rep.get("rows") or [] if isinstance(r, dict) and str(r.get("rk")) == rk and
                str(r.get("section_key")) == section), None)
    now_ts = time.time()
    days = float(ADDEDAT_MAX_DAYS)
    if hit and _ts(hit.get("upgraded")):
        days = min(float(ADDEDAT_MAX_DAYS), max(1.0, (now_ts - hit["upgraded"]) / 86400 + 1))
    renames = bool(hit and hit.get("change") == "renamed")
    st = read_addedat_state(model)
    clients = connect(model, None)
    rows, skipped, secs = plex_addedat_plan(model, clients, pc, conf, read_addedat_snapshot(model, log=lambda *a: None),
                                            days, now_ts=now_ts, log=lambda *a: None, undone=st["undone"],
                                            renames=renames)
    row = next((r for r in rows if str(r["rk"]) == rk and str(r["section"]) == section), None)
    if row is None:
        why = "; ".join(f"{k} ({v})" for k, v in skipped.most_common(3) if v)
        die("plex-addedat has nothing to put back for that item now" + (f" (skipped: {why})" if why else ""))
    if not apply:
        return {"title": row["title"], "section": row["section_title"], "instance": row["instance"],
                "upgraded": row["upgraded"], "old": row["old"], "new": row["new"], "source": row["source"]}
    with _run_lock(state_path(model, "plex-addedat.lock")) as mine:
        if not mine:
            die("plex-addedat is running now; try again in a minute")
        cur = pc.metadata(rk)
        if not cur["addedAt"] or row["new"] >= cur["addedAt"]:
            die("Plex's date changed since the check; nothing written (look again)")
        j = _ActJournal(os.path.join(jdir, f"plex-addedat-{now():%Y%m%d-%H%M%S}.jsonl"),
                        f"Put the date back (Plex): {str(row['title'])[:150]}")
        ok, _ = plex_set_addedat(pc, j, row, row["new"], True, before=cur)
    if not ok:
        die(f"{row['title']}: not confirmed by Plex (see the journal {os.path.basename(j.path)})")
    return (f"{row['title']}: date added put back to {_day(row['new'])} (locked); undo: plex-addedat --undo "
            f"{j.path} --apply")


def release_current(cli, app, item, file_id=None):
    """the file on disk an Interactive Search compares against (read only): a movie's file, or one episode's
    (file_id). -> {name, group, codec, quality, score} or None (no file, or it can't be read: the results still
    show)"""
    try:
        if app == "radarr":
            fs = cli.get(f"/moviefile?movieId={int(item)}") or []
            f = next((x for x in fs if isinstance(x, dict)), None) if isinstance(fs, list) else None
        elif _plain_int(file_id) and file_id > 0:
            f = cli.get(f"/episodefile/{int(file_id)}")
        else:
            return None
    except Exception:                        # noqa: BLE001  the comparison is a help, not the answer
        return None
    if not isinstance(f, dict) or not f:
        return None
    row = title_file_row(f)
    return {k: row.get(k) for k in ("name", "group", "codec", "quality", "score")}


def episode_of(cli, item, episode):
    """the arr's episode record, checked to be the series' own"""
    ep = cli.get(f"/episode/{episode}") or {}
    if ep.get("id") != episode or ep.get("seriesId") != item:
        die("that episode is not this series' any more; check again")
    return ep


def blocklist_entry(cli, app, item, blk):
    """one blocklist entry, found in the arr's list filtered to this title (fails closed: not found = refused)"""
    q = {"page": 1, "pageSize": 1000, "sortKey": "date", "sortDirection": "descending",
         ("movieIds" if app == "radarr" else "seriesIds"): item}
    recs = (cli.get("/blocklist?" + urllib.parse.urlencode(q)) or {}).get("records") or []
    idk = "movieId" if app == "radarr" else "seriesId"
    b = next((r for r in recs if isinstance(r, dict) and r.get("id") == blk), None)
    if not b or b.get(idk) != item:
        die("that blocklist entry is not this title's (or is gone); check again")
    return b


def rename_preview(cli, app, item, season):
    """the arr's own rename preview for one title (a season of a series) -> [{file, old, new}]"""
    if app == "radarr":
        q = {"movieId": item}
    else:
        q = {"seriesId": item, **({"seasonNumber": season} if season is not None else {})}
    rows = []
    got = cli.get("/rename?" + urllib.parse.urlencode(q))
    for r in got if isinstance(got, list) else []:
        if not isinstance(r, dict):
            continue
        fid = r.get("movieFileId") if app == "radarr" else r.get("episodeFileId")
        if not _plain_int(fid):
            continue
        if (r.get("movieId") if app == "radarr" else r.get("seriesId")) not in (item, None):
            continue
        rows.append({"file": fid, "old": str(r.get("existingPath") or "")[:300],
                     "new": str(r.get("newPath") or "")[:300]})
    return rows


def rename_key(files):
    """1.3.0: a fingerprint of a rename preview's files and their new names: the confirm sends it back"""
    return hashlib.sha256(json.dumps(sorted([r["file"], str(r.get("new") or "")] for r in files)).encode()).hexdigest()[:16]


def act_cross_seed_keep(model, clients, q, instance=None, partial=True):
    """why the page's Remove from queue keeps this torrent in its client ("" = it may go): another torrent shares its
    files (same content path, save path + name, one inside the other, another client, hardlinked or symlinked
    files), it is saved in a library folder, another library's queue still has it, it is in another qBittorrent than the one the arr's download client
    points at (several qBittorrents), or the torrent clients or a queue can't be read (fail safe).
    Reads only."""
    try:
        snap = qbit_snapshot(model, clients)
    except Exception as e:                          # noqa: BLE001  anything at all: keep it
        return f"cross-seed check failed ({redact(str(e))[:80]}), so it stays"
    if not snap.get("configured"):
        return "no torrent client in the config, so a cross-seed can't be ruled out"
    if not snap.get("ok"):
        return f"{snap.get('label') or 'qBittorrent'} not readable ({str(snap.get('why') or '?')[:80]}), so a " \
               "cross-seed can't be ruled out"
    t = (snap.get("torrents") or {}).get(str(q.get("downloadId") or "").lower())
    if t is None:
        return f"not found in {snap.get('label') or 'qBittorrent'}, so a cross-seed can't be ruled out"
    # several qBittorrents: only the server the arr's download client points at may lose it
    why = wrong_client_reason(snap, t, instance, q.get("downloadClient")) or \
        (removal_shared_reason(t, snap) if partial else shared_payload_reason(t, snap) or library_place_reason(t, snap))
    if why:
        return why
    return other_queue_reason(queue_owners_ctx(model, clients), t.get("hash"), instance)


def queue_remove_keep(model, clients, q, instance=None, partial=True):
    """Remove…'s choice for one queued download (cmd_act's queue-remove, and Undo this search run… the same way):
    (torrent, keep, from_client). A Usenet download (anything not known to be a torrent) only leaves the arr's queue,
    never its client; a torrent leaves its client with its files unless act_cross_seed_keep keeps it there (a
    cross-seed, shared files, another library's queue, another qBittorrent, a client that can't be read). partial=False:
    an unfinished torrent with only its .!qB file on disk stays too (the owner's yes of 2026-12-22 names Remove… and
    queue cleaning, not the Undo). Reads only"""
    torrent = (q or {}).get("protocol") == "torrent"
    keep = act_cross_seed_keep(model, clients, q, instance, partial=partial) if torrent else ""
    return torrent, keep, bool(torrent and not keep)


BLOCKLIST_IMPORT_MATCH_MIN = 10        # minutes between a file's dateAdded and its import, when the name changed since


def _hist_event(r, name, num):
    return isinstance(r, dict) and r.get("eventType") in (name, num)


def blocklist_release_check(cli, app, item, f):
    """may Replace file… (delete the file, then search) also blocklist the release the file came from? Reads the arr's history for the
    title: the import of this file (by path, else by the time it was added) and the grab with the same download id.
    -> {"ok", "why", "history_id" (the grab's history id), "release", "indexer"}. Never for a Usenet download (the
    grab's protocol, or a SABnzbd/NZBGet id), never when the import or the grab isn't in history, never when it is
    ambiguous. Reads only."""
    def no(why):
        return {"ok": False, "why": why}
    try:
        if app == "radarr":
            hist = cli.get(f"/history/movie?movieId={item}") or []
            eps = None
        else:
            hist = cli.get(f"/history/series?seriesId={item}") or []
            eps = {e.get("id") for e in cli.get(f"/episode?seriesId={item}") or []
                   if isinstance(e, dict) and e.get("episodeFileId") == f.get("id")}
            if not eps:
                return no("no episode of this series lists the file")
    except Exception as e:                       # noqa: BLE001  a read that fails: nothing is offered
        return no(f"Radarr/Sonarr's history couldn't be read ({redact(str(e))[:80]})")
    hist = hist.get("records") if isinstance(hist, dict) else hist
    hist = [r for r in hist or [] if isinstance(r, dict)]

    def ours(r):
        return r.get("movieId") == item if app == "radarr" else (r.get("episodeId") in eps)
    imports = [r for r in hist if _hist_event(r, "downloadFolderImported", 3) and ours(r)]
    fp = str(f.get("path") or "")
    base = os.path.basename(fp or str(f.get("relativePath") or ""))
    match = [r for r in imports if fp and str((r.get("data") or {}).get("importedPath") or "") == fp]
    if not match and base:
        match = [r for r in imports if os.path.basename(str((r.get("data") or {}).get("importedPath") or "")) == base]
    if not match:
        try:
            added = datetime.datetime.fromisoformat(str(f.get("dateAdded") or "").replace("Z", "+00:00"))
        except ValueError:
            added = None
        if added is not None:
            for r in imports:
                try:
                    at = datetime.datetime.fromisoformat(str(r.get("date") or "").replace("Z", "+00:00"))
                except ValueError:
                    continue
                if abs((at - added).total_seconds()) <= BLOCKLIST_IMPORT_MATCH_MIN * 60:
                    match.append(r)
    ids = {str(r.get("downloadId") or "").lower() for r in match}
    if not match:
        return no("the import of this file isn't in Radarr/Sonarr's history (imported by hand, or the history was cleared)")
    if len(ids) != 1 or "" in ids:
        return no("Radarr/Sonarr's history doesn't say which download this file came from" if "" in ids else
                  "Radarr/Sonarr's history has more than one download for this file")
    did = ids.pop()
    if did.startswith(("sabnzbd_", "nzbget")):
        return no("it came from a Usenet download: those are never blocklisted (Radarr/Sonarr's Remove Failed would "
                  "delete it)")
    grabs = sorted([r for r in hist if _hist_event(r, "grabbed", 1) and str(r.get("downloadId") or "").lower() == did
                    and (r.get("movieId") == item if app == "radarr" else r.get("seriesId") in (item, None))],
                   key=lambda r: str(r.get("date") or ""), reverse=True)
    if not grabs:
        return no("the grab of this file's release isn't in Radarr/Sonarr's history")
    g = grabs[0]
    if not _plain_int(g.get("id")):
        return no("the grab in Radarr/Sonarr's history has no id")
    proto = str((g.get("data") or {}).get("protocol") or "").strip().lower()
    if proto in ("1", "usenet"):
        return no("it came from a Usenet download: those are never blocklisted (Radarr/Sonarr's Remove Failed would "
                  "delete it)")
    if proto not in ("2", "torrent"):
        return no("Radarr/Sonarr's history doesn't say the release was a torrent")
    if any(_hist_event(r, "downloadFailed", 4) and str(r.get("downloadId") or "").lower() == did for r in hist):
        return no("that release is marked failed already (it is in Radarr/Sonarr's Blocklist)")
    return {"ok": True, "why": "", "history_id": g["id"], "release": str(g.get("sourceTitle") or "")[:300],
            "indexer": str((g.get("data") or {}).get("indexer") or "")[:80]}


def act_remove_failed(cli, client_name):
    """the arr's "Remove Failed" for the download client of a queued item: True, False, or None (unknown)"""
    try:
        for c in cli.get("/downloadclient") or []:
            if isinstance(c, dict) and (c.get("name") or "") == (client_name or ""):
                v = c.get("removeFailedDownloads")
                return v if isinstance(v, bool) else None
    except (RuntimeError, urllib.error.URLError, OSError):
        return None                                  # unknown: a kept download is then not blocklisted
    return None


# ---------------------------------------------------------------- the Apps page's fix buttons
def fix_get(rec, field):
    """(found, value) of a record's field; "fields.<name>" is the value of that entry of its fields list"""
    if not isinstance(rec, dict):
        return False, None
    if field.startswith("fields."):
        hits = [f for f in rec.get("fields") or [] if isinstance(f, dict) and f.get("name") == field[7:]]
        return (True, hits[0].get("value")) if len(hits) == 1 and "value" in hits[0] else (False, None)
    return (field in rec), rec.get(field)


def fix_set(rec, field, value):
    out = copy.deepcopy(rec)
    if field.startswith("fields."):
        for f in out.get("fields") or []:
            if isinstance(f, dict) and f.get("name") == field[7:]:
                f["value"] = value
    else:
        out[field] = value
    return out


def fix_value(do, raw):
    """a fix button's value: the action's own (raw empty) or, for an Undo, the old value sent back; one of its
    allowed values, typed (true/false, a whole number, an enum)"""
    if do in FIX_COMPUTED_ACTIONS:
        # the button works its value out itself (None); a value is only an Undo's old one
        if raw is None or str(raw) == "":
            return None
        s_ = str(raw).strip()
        if do == "cutoff-score":
            if re.fullmatch(r"-?\d{1,7}", s_) and abs(int(s_)) <= CUTOFF_SCORE_MAX:
                return int(s_)
            die(f"--value for {do}: a whole number")
        if PROXY_HOST_RX.match(s_):
            return s_
        die(f"--value for {do}: an address like http://host:8191/")
    spec = FIX_FIELD_ACTIONS.get(do)
    if not spec:
        die(f"{do} sets no value")
    allowed = spec[3]
    if raw is None or str(raw) == "":
        return spec[2]
    s_ = str(raw).strip()
    if all(isinstance(a, bool) for a in allowed):
        v = {"true": True, "false": False}.get(s_.lower())
    elif all(_plain_int(a) for a in allowed):
        v = int(s_) if re.fullmatch(r"\d{1,3}", s_) else None
    else:
        v = s_
    if v is None or not any(_same_typed(v, a) for a in allowed):
        die(f"--value for {do}: one of {', '.join(str(a).lower() if isinstance(a, bool) else str(a) for a in allowed[:6])}"
            + (" …" if len(allowed) > 6 else ""))
    return v


def fix_undo_refusal(jdir, do, inst, target, value, where, name, words):
    """(why, True) when an Undo that puts value back on this record is refused, else ("", False). 1.2.10 (J5-3): also when the
    app has another name for it than the journal, for a number can be another record's after the app was rebuilt or moved;
    then True is False: it is this record's alone, and the others of the press go on"""
    fx = fix_latest(jdir, do, inst, target)
    if not fx or not _same_typed(fx["before"], value):
        return (f"--value {_fix_value_words(value)}: not the old value of {name}'s {words} in this tool's journal (an Undo "
                "puts back only what the latest change from the page replaced)"), True
    was = str(fx.get("name") or "")
    if re.fullmatch(r"delay profile \d+", was) and str(name).startswith(was + " ("):
        was = ""                                            # journaled before 1.3.0: only its number, which says nothing
    if was and was[:100] != str(name)[:100]:
        return (f"This was changed on {was}. {where} now calls it {name}, so it was renamed or it is another one. Nothing was "
                f"sent. If it is the same one, set {words} back to {_fix_value_words(value)} in {where}."), False
    return "", False


def fix_journaled_before(jdir, do, inst, target):
    """the "before" of the latest page change (phase ok) of this action on this record in the actions journals ->
    (True, value), or (False, None) when there is none"""
    fx = fix_latest(jdir, do, inst, target)
    return (True, fx["before"]) if fx else (False, None)


def fix_latest(jdir, do, inst, target):
    """that latest change itself: the journal row's fix ({"name", "before", "after", ...}), or None"""
    try:
        names = sorted((f for f in os.listdir(jdir) if re.fullmatch(r"actions-\d{8}\.jsonl", f)), reverse=True)
    except OSError:
        return None
    for f in names[:60]:
        best = None
        try:
            with open(os.path.join(jdir, f), errors="replace") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    fx = r.get("fix") if isinstance(r, dict) and r.get("phase") == "ok" else None
                    if isinstance(fx, dict) and fx.get("do") == do and str(fx.get("instance") or "") == str(inst or "") \
                            and str(fx.get("target")) == str(target) and "before" in fx and \
                            (best is None or str(r.get("at") or "") >= str(best.get("at") or "")):
                        best = r
        except OSError:
            continue
        if best is not None:
            return best["fix"]
    return None


def scorecard_stamp(at):
    """a scorecard report's time as the 14 digits Set the suggested priorities… carries: YYYYMMDDHHMMSS"""
    d = re.sub(r"\D", "", str(at or ""))[:14]
    return d if len(d) == 14 else ""


def priority_move_skipped(row):
    """a Prowlarr indexer row (indexer_health) the suggested priorities leave out: turned off in Prowlarr (an older
    report without the flag counts as on), or one whose definition is gone (Prowlarr can't save it)"""
    return row.get("enable") is False or row.get("no_definition") is True


def suggested_priority_moves(model):
    """-> (stamp, [{"id", "name", "before", "after"}]): the scorecard's suggestions that differ from the priority it
    read, matched to Prowlarr's indexer ids by name in the same report; all of them (act_fix stops after
    FIX_TARGETS_MAX it will change, so the ones already set don't use up the batch)"""
    try:
        with open(state_path(model, "scorecard.json")) as fh:
            rep = json.load(fh)
    except (OSError, ValueError):
        die("no scorecard yet: run the Indexer scorecard first")
    ih = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    ids, skip = {}, set()
    for x in ih.get("rows") or []:
        if isinstance(x, dict) and _plain_int(x.get("id")) and isinstance(x.get("name"), str):
            ids.setdefault(x["name"], []).append(x["id"])
            if priority_move_skipped(x):
                skip.add(x["name"])
    out = []
    for r in rep.get("indexers") or []:
        if not isinstance(r, dict):
            continue
        sug, pr, nm = r.get("suggest"), r.get("priority"), r.get("indexer")
        if priority_no_guide(r):                   # a report from before 1.1.3 suggested on these too
            continue
        if not (_plain_int(sug) and _plain_int(pr) and 1 <= sug <= 50 and sug != pr):
            continue
        if len(ids.get(nm) or []) != 1:            # no id, or two indexers by that name: never a guess
            continue
        if nm in skip:                             # off in Prowlarr, or its definition is gone (Prowlarr answers 404)
            continue
        out.append({"id": ids[nm][0], "name": str(nm)[:100], "before": pr, "after": sug})
    return scorecard_stamp(rep.get("at")), out


def fix_targets(raw, many=False):
    parts = str(raw if raw is not None else "").split(",")
    if not parts or len(parts) > (FIX_TARGETS_MAX if many else 1) or len(set(parts)) != len(parts) or \
            not all(re.fullmatch(r"\d{1,9}", x) for x in parts):
        die("--target: the record's id" + (f" (up to {FIX_TARGETS_MAX}, comma-separated)" if many else ""))
    return [int(x) for x in parts]


_FIX_SECRET_NAME = re.compile(r"key|pass|cookie|token|secret|hash|uid|auth|session|user", re.I)


def fix_secrets(rec):
    """hide a record's credentials in every redacted text from here on (they never go to a journal or a page anyway)"""
    for f in (rec or {}).get("fields") or [] if isinstance(rec, dict) else []:
        if isinstance(f, dict) and isinstance(f.get("value"), str) and \
                (str(f.get("privacy") or "normal") != "normal" or _FIX_SECRET_NAME.search(str(f.get("name") or ""))):
            add_secret(f["value"])


def fix_refused(what, e):
    """an app's error answer without its body (it can echo a record's fields): the status and its own messages. A write
    with no clear answer says that it may have been done"""
    t = str(e)
    if isinstance(e, BadAnswer) or (gateway_answer(e) and not t.startswith("GET ")):
        why = short_error(t, 60)
        return f"{what}: {why}" if write_outcome(e) == "error" or t.startswith("GET ") else maybe_done_words(what, why)
    m = re.search(r"HTTP (\d{3})", t)
    msgs = re.findall(r'"errorMessage"\s*:\s*"([^"]{1,200})"', t)
    return (f"{what} answered HTTP {m.group(1) if m else '?'}" if m else f"{what}: no answer ({type(e).__name__})") + \
        (": " + "; ".join(app_words(x)[:150] for x in msgs[:3]) if msgs else "")


SAVE_REFUSED = "refused the save"        # a record's own refusal: the batch goes on (the page reads these words, too)


def save_refused(where, e, tested=False):
    """"" unless the app said no to this one record (HTTP 400: nothing is saved): then that, with its own reason. Radarr,
    Sonarr and Prowlarr test an enabled indexer before they save it; one that answers but has nothing recent in its
    categories is refused too, so this never says the indexer is failing. The reason holds the indexer's address and
    query: hidden. Nothing here ever forces the save (?forceSave)"""
    if not isinstance(e, RuntimeError) or not re.search(r": HTTP 400\b", str(e)):
        return ""
    try:
        said = [x.get("errorMessage") for x in json.loads(getattr(e, "answer", None) or str(e).split("HTTP 400", 1)[1])
                if isinstance(x, dict)]
    except (ValueError, TypeError):
        said = re.findall(r'"errorMessage"\s*:\s*"([^"]{1,400})', str(e))
    said = [redact(re.sub(r"\[?\bhttps?://[^\s\]\"']*\]?|\([\w.-]+:\d{1,5}\)", "[address hidden]", str(x),
                          flags=re.I)).strip()[:200].rstrip(". ")
            for x in said if x]
    return f"{where} {'tested it and ' if tested else ''}{SAVE_REFUSED}" + (f": {'; '.join(said[:2])}" if said else "")


def refused_words(refused):
    """[{"name", "why"}] in words, every name before the first reason (a page cuts a long message at its end)"""
    whys = {}
    for r in refused:
        whys.setdefault(r["why"], []).append(r["name"])
    names = "Not changed: " + ", ".join(r["name"] for r in refused)
    if len(whys) == 1:
        return f"{names} ({next(iter(whys))})"
    return names + ". " + ". ".join(f"{', '.join(n)}: {w}" for w, n in whys.items())


class _GrabJournal(_ActJournal):
    """a Grab's journal: the release guid is often a download link carrying an indexer API key or a tracker passkey
    (in the query or the path), so it is never written; the row keeps the indexer id and the release name"""
    def write(self, inst, method, path, body, old=None, **extra):
        if isinstance(body, dict) and "guid" in body:
            body = {k: v for k, v in body.items() if k != "guid"}
        super().write(inst, method, path, body, old, **extra)


class _FixJournal(_ActJournal):
    """a fix button's journal: never a request body or a record (indexer, client and app records carry API keys,
    cookies and passwords in fields), only the summary: the record's id and name, the field, before and after"""
    def __init__(self, path, what, fix=None):
        super().__init__(path, redact(what)[:200])
        self.fix = fix

    def write(self, inst, method, path, body, old=None, **extra):
        if extra.get("error"):
            extra["error"] = short_error(extra["error"], 60)
        if self.fix:
            extra["fix"] = self.fix
        super().write(inst, method, path, None, None, **extra)


def delay_name(rec):
    """a delay profile has no name of its own (1.3.0, 171c): its number, then its tags and its delays, so an Undo can tell when
    another one has that number now. Not its protocol, which the button changes"""
    tags = sorted(x for x in rec.get("tags") or [] if _plain_int(x))
    who = f"tags {' '.join(map(str, tags))}" if tags else "no tag"
    return (f"delay profile {rec.get('id')} (Usenet {rec.get('usenetDelay')} min, torrent {rec.get('torrentDelay')} min, {who})")


def _fix_name(rec, fallback):
    return redact(str((rec or {}).get("name") or fallback))[:120]


# the arrs' setting values as their own UI shows them (an Apps finding, a fix's confirm rows, its journal line)
ARR_VALUE_WORDS = {"preferAndUpgrade": "Prefer and Upgrade", "doNotUpgrade": "Do not Upgrade Automatically",
                   "doNotPrefer": "Do not Prefer", "always": "Always", "bulkSeasonReleases": "Only for Bulk Season Releases",
                   "never": "Never", "usenet": "Usenet", "torrent": "Torrent"}


def arr_value_words(v):
    """an arr setting's value in the arr's own words; anything not in the map as it is"""
    return ARR_VALUE_WORDS.get(v, str(v)) if isinstance(v, str) else str(v)


def _fix_value_words(v):
    return "on" if v is True else "off" if v is False else arr_value_words(v)


def _fix_tests(res, names):
    """the test results (testall's list) -> (passed, [failing names])"""
    rows = [r for r in res if isinstance(r, dict)] if isinstance(res, list) else []
    bad = []
    for r in rows:
        if r.get("isValid") is False:
            msgs = [str(x.get("errorMessage") or "") for x in r.get("validationFailures") or [] if isinstance(x, dict)]
            nm = names.get(r.get("id"), f"#{r.get('id')}")
            bad.append(nm + (f" ({app_words(msgs[0])[:100]})" if msgs and msgs[0] else ""))
    return sum(1 for r in rows if r.get("isValid") is True), bad


def prowlarr_act_client(model):
    """the Prowlarr client a fix button uses (a protected one: the page's gate only)"""
    pcli, why = prowlarr_client(model, discover(model))
    if pcli is None:
        die(why)
    pcli.safe_actions, pcli.retry_waits, pcli.timeout = True, [], 180
    try:                               # the same version gate as the arrs: no write to an untested Prowlarr major
        pst = pcli.get("/system/status") or {}
        ver = pst.get("version") if isinstance(pst, dict) else None
    except Exception as e:
        die(f"Prowlarr's version could not be read ({type(e).__name__}): nothing was changed")
    pcli.write_block, pcli.blocked_paths = version_gate(model, "prowlarr", ver, pst)
    return pcli


def _nodef_delete_ok(cli, target):
    """indexer-delete's rule, read now: Prowlarr lists the indexer, IndexerNoDefinitionCheck names it, and its
    definition is gone from /indexer/schema. -> (record, why not). Enabled or not: Prowlarr can't read or save such an
    indexer (GET and PUT /indexer/{id} map the missing definition and answer 404), so it can't be disabled first."""
    rec = next((x for x in cli.get("/indexer") or [] if isinstance(x, dict) and x.get("id") == target), None)
    if rec is None:
        return None, "Prowlarr has no indexer with that id now"
    if rec.get("name") not in prowlarr_nodef(cli.get("/health") or []):
        return rec, f"{_fix_name(rec, target)} still has a definition in Prowlarr: only an indexer without one is " \
                    "deleted from here"
    # the health check names indexers, and two can share a name: the record's own definition must be gone from
    # Prowlarr's list of definitions too
    dn = str(rec.get("definitionName") or "").strip()
    if not dn:
        return rec, f"{_fix_name(rec, target)}: Prowlarr gives no definition name for it, so it can't be checked"
    try:
        schema = get_list(cli, "/indexer/schema")
        if not schema:                          # Prowlarr always has some: an empty list would call each one gone
            return rec, "Prowlarr's list of indexer definitions came back empty, so it can't be checked"
    except RuntimeError as e:
        return rec, f"Prowlarr's indexer definitions could not be read ({fix_refused('Prowlarr', e)})"
    have = {str(x.get(k) or "").strip().lower() for x in schema if isinstance(x, dict)
            for k in ("definitionName", "implementation")} - {""}
    if dn.lower() in have:
        return rec, f"{_fix_name(rec, target)}: Prowlarr still has the definition {redact(dn)[:60]}: only an " \
                    "indexer without one is deleted from here"
    return rec, ""


def _done_words(done):
    """indexer-suggested's written rows ({"id", "name", "after"}) in words, e.g. A 10, B 40"""
    return ", ".join(f"{d['name']} {d['after']}" for d in done)


def profile_reach(prof):
    """the most a quality profile's formats can reach together: the sum of its positive format scores (the Apps
    finding's "cutoff score out of reach" compares the cutoff with this)"""
    return sum(max(0, fi.get("score")) for fi in (prof or {}).get("formatItems") or []
               if isinstance(fi, dict) and isinstance(fi.get("score"), int) and not isinstance(fi.get("score"), bool))


def cutoff_plan_owned(model, n):
    """why the plan sets this library's cutoff scores (so cutoff-score leaves them to the plan), or "": a Managed
    library (tiered, own ladder) always; a Language guards only library whose pack or config sets one"""
    cfg = model.inst(n) or {}
    m = cfg.get("mode")
    if m in ("tiered", "ladder"):
        return f"{n} is Managed: the plan sets its upgrade until scores (from the rank thresholds); plan it on Changes"
    if m == "protect":
        return ""
    pk = ((model.d.get("packs") or {}).get(cfg.get("pack")) or {}) if cfg.get("pack") else {}
    th = dict(pk.get("thresholds") or {}, **(cfg.get("thresholds") or {}))
    if "cutoffFormatScore" in th:
        return f"the plan sets {n}'s upgrade until score (thresholds.cutoffFormatScore); change it there"
    return ""


def cache_hosts(model):
    """the addresses Prowlarr may reach this container's Cloudflare cache at, in the order Point Prowlarr's proxy
    here… tries them: the container's usual name (optimizearr), then its host name (Docker's short id, which Docker's
    network answers to as well, or the name a template set). Each with the cache's port and a closing slash, as
    Prowlarr writes a Host"""
    bc = model.c.get("cloudflare") or {}
    port = int(bc.get("port") or 8191)
    names = ["optimizearr"]
    try:
        h = os.uname()[1].strip()
    except (AttributeError, OSError):
        h = ""
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,62}", h) and h.lower() not in names:
        names.append(h)
    return [f"http://{x}:{port}/" for x in names]


def _host_key(h):
    return str(h or "").strip().rstrip("/").lower()


def cache_answers(model):
    """(True, "") when cloudflare.proxy is on and this container's cache answers its /stats now; else (False, why)"""
    bc = model.c.get("cloudflare") or {}
    if not bc.get("proxy"):
        return False, "the Cloudflare cache is off here (cloudflare.proxy): turn it on first"
    conf = cloudflare_conf(model)
    try:
        cloudflare_stats(conf["url"], conf["timeout"])
    except Exception as e:                 # noqa: BLE001  any failure: not answering
        return False, f"the Cloudflare cache doesn't answer ({type(e).__name__}): restart the container, then try again"
    return True, ""


def prowlarr_proxy_words(name):
    """the proxy as a finding names it: "Prowlarr's FlareSolverr proxy Solver", or "Prowlarr's proxy FlareSolverr"
    when its own name already says FlareSolverr (Prowlarr's default name), never the word twice"""
    name = str(name or "").strip()
    if not name:
        return "Prowlarr's FlareSolverr proxy"
    return f"Prowlarr's proxy {name}" if "flaresolverr" in name.lower() else f"Prowlarr's FlareSolverr proxy {name}"


def prowlarr_proxy_findings(pcli, model):
    """Prowlarr's FlareSolverr indexer proxies whose Host is not this container's Cloudflare cache (cache_hosts), each
    a finding with the proxy's id (the page's Point Prowlarr's proxy here…). Only the Host is kept, and only when it is
    a plain address (never one carrying a user or password)"""
    keys = {_host_key(h) for h in cache_hosts(model)}
    F = []
    for p in pcli.get("/indexerproxy") or []:
        if not isinstance(p, dict) or str(p.get("implementation") or "") != "FlareSolverr" or not _plain_int(p.get("id")):
            continue
        ok, host = fix_get(p, "fields.host")
        if not ok or not isinstance(host, str) or _host_key(host) in keys:
            continue
        shown = host.strip() if PROXY_HOST_RX.match(host.strip()) else "another address"
        F.append(finding("info", "prowlarr-proxy", f"{prowlarr_proxy_words(_fix_name(p, p['id']))} sends to "
                         f"{shown}, not to this container's Cloudflare cache",
                         "Point its Host at the cache: Prowlarr → Settings → Indexers → the proxy",
                         ref={"proxy": p["id"]}))
    return F


def act_fix_computed(model, args, jpath, out, cli, where, inst, raw_target):
    """cutoff-score and proxy-host (FIX_COMPUTED_ACTIONS): one record, one field, the value worked out now (or an
    Undo's old value, only as the journal's latest before); the same gate (one field of the record as the app has it
    now), journal, read back and Undo as the other Apps fix buttons. proxy-host tests the new Host with Prowlarr's own
    test (it saves nothing) before it is offered and again right before the write."""
    do = args.do
    preview = bool(getattr(args, "preview", False))
    _, field, words = FIX_COMPUTED_ACTIONS[do]
    target = fix_targets(raw_target)[0]
    undo_v = fix_value(do, getattr(args, "value", None))
    if do == "cutoff-score":
        owned = cutoff_plan_owned(model, inst)
        if owned:
            die(owned)
        path = f"/qualityprofile/{target}"
    else:
        path = f"/indexerproxy/{target}"
    try:
        rec = cli.get(path)
    except RuntimeError as e:
        die(fix_refused(where, e))
    if not isinstance(rec, dict) or rec.get("id") != target:
        die(f"{where} has no such record ({path}) now")
    fix_secrets(rec)
    ok, before = fix_get(rec, field)
    nm = _fix_name(rec, target)
    candidates = []
    if do == "cutoff-score":
        if not ok or not isinstance(before, int) or isinstance(before, bool):
            die(f"{where}: profile {nm} has no {words}")
        nm = f"profile {nm}"
        if undo_v is None:
            if not rec.get("upgradeAllowed"):
                die(f"{where}: {nm} has Upgrades Allowed off, so its upgrade until score is never used: nothing to change")
            reach = profile_reach(rec)
            if reach <= 0 or before <= reach:
                die(f"{where}: {nm}'s upgrade until score {before} is within the {reach} its formats can "
                    "reach: nothing to change")
            value = reach
    else:
        if str(rec.get("implementation") or "") != "FlareSolverr":
            die(f"{nm} is not a FlareSolverr proxy: only its Host is set from here")
        if not ok or not isinstance(before, str):
            die(f"Prowlarr: {nm} has no Host setting")
        if undo_v is None:
            ready, why = cache_answers(model)
            if not ready:
                die(why)
            candidates = cache_hosts(model)
            if _host_key(before) in {_host_key(h) for h in candidates}:
                die(f"{nm} already sends to this container's Cloudflare cache: nothing to change")
    if undo_v is not None:
        why, _all = fix_undo_refusal(os.path.dirname(jpath), do, "" if do in FIX_PROWLARR_ACTIONS else inst, target, undo_v,
                                     where, nm, words)
        if why:
            die(why)
        value = undo_v
    tried = []
    if candidates:
        value = None
        for h in candidates:
            # Prowlarr's own test of the proxy with this Host (as its Test button): it saves nothing
            cli.fix_writes = [{"kind": "proxytest", "method": "POST", "path": "/indexerproxy/test", "read": path,
                               "field": field, "value": h}]
            # journaled first, the confirm page's test too (preview: true): it is a POST to Prowlarr
            tfix = {"do": "proxy-test", "target": target, "name": nm, "host": h}
            if preview:
                tfix["preview"] = True
            cli.journal = _FixJournal(jpath, f"Prowlarr: test {nm} with Host {h}"
                                      + (" (for the confirm page)" if preview else ""), tfix)
            try:
                cli.post("/indexerproxy/test", fix_set(rec, field, h))
            except RuntimeError as e:
                tried.append(f"{h} ({fix_refused('its test', e)})")
                continue
            value = h
            break
        cli.fix_writes, cli.journal = (), None
        if value is None:
            die("Prowlarr's test of the cache failed at " + "; ".join(tried) + ": nothing was changed. Prowlarr "
                "reaches containers by name only on the same Docker network: put Optimizearr on Prowlarr's network "
                "(or set the proxy's Host to the server's address and the cache's port yourself)")
    if _same_typed(before, value):
        die(f"{words} is already {value}: nothing to change")
    shown_before = before if do == "cutoff-score" or PROXY_HOST_RX.match(str(before).strip()) else "another address"
    if preview:
        note = "Only this setting changes; everything else stays as the app has it."
        if do == "cutoff-score":
            note += (f" {before} is above the {value} the profile's formats can reach together, so Radarr/Sonarr never "
                     "stops upgrading." if undo_v is None else "")
            if (model.inst(inst) or {}).get("mode") == "protect":
                note += (" This library is Read only: like the other Apps fix buttons, this one setting may still be "
                         "changed from here; formats, scores and the rest of the profile are not.")
        elif undo_v is None:
            note += f" Prowlarr tested {value} just now and it passed" + (
                f" (it failed at {'; '.join(tried)})" if tried else "") + "."
        return out(ok=True, preview={"title": f"Change {words} in {where}?", "field": field,
                                     "rows": [{"id": target, "name": nm, "setting": words, "before": shown_before,
                                               "after": value}], "note": note, "tested": bool(candidates)})
    # the journal keeps the old value only when it is a plain address (Undo puts it back); never one with a login
    fix = {"do": do, "instance": "" if do in FIX_PROWLARR_ACTIONS else inst, "target": target, "name": nm,
           "field": field, "before": before if shown_before == before else None, "after": value}
    cli.fix_writes = [{"kind": "field", "method": "PUT", "path": path, "read": path, "field": field, "value": value}]
    cli.journal = _FixJournal(jpath, f"{where}: {nm}: {words} {shown_before} → {value}", fix)
    try:
        cli.put(path, fix_set(rec, field, value))
    except RuntimeError as e:
        die(fix_refused(where, e))
    back = fix_get(cli.get(path), field)
    if not (back[0] and _same_typed(back[1], value)):
        cli.journal.write(inst, "GET", path, None, phase="error", error="read back: not changed")
        die(f"{nm}: {where} still shows {words} {back[1] if do == 'cutoff-score' else 'the old value'}")
    return out(ok=True, message=f"{where}: {nm}: {words} is now {value} (read back)")


def act_prowlarr_app(model, args, jpath, out):
    """prowlarr-app-reject: Prowlarr's own Sync Reject Blocklisted Torrent Hashes, on the one app that is this library's
    (matched by address as the Apps check does, never taken from the request alone). Prowlarr tests the app, saves it and
    then passes the value on to that app's torrent indexers by itself"""
    do, n, preview = args.do, args.instance, bool(getattr(args, "preview", False))
    cfg = model.inst(n) if n else None
    if not cfg or cfg.get("app") not in ("radarr", "sonarr"):
        die(f"{n}: not a Radarr or Sonarr library in the config")
    field, words = FIX_FIELD_ACTIONS[do][1], FIX_FIELD_ACTIONS[do][4]
    value = fix_value(do, getattr(args, "value", None))
    target = fix_targets(getattr(args, "target", None))[0]
    cli = prowlarr_act_client(model)
    path = f"/applications/{target}"
    rec = next((x for x in cli.get("/applications") or [] if isinstance(x, dict) and x.get("id") == target), None)
    if rec is None:
        die("Prowlarr has no such app now")
    if value is False:
        # an Undo: only what this button turned on for this library, the newest change of it
        why, _all = fix_undo_refusal(os.path.dirname(jpath), do, n, target, value, "Prowlarr", _fix_name(rec, target), words)
        if why:
            die(why)
    else:
        arr = connect(model, only=[n])[n][0]
        base = getattr(arr, "base", "")
        mine = _prowlarr_app_for(cfg["app"], base, prowlarr_app_rows(cli.get("/applications") or [], {}))
        if not isinstance(mine, dict) or mine["id"] != target:
            die(f"Prowlarr's app {_fix_name(rec, target)} isn't the one that points at {n} now: let the Apps check run again")
        if not prowlarr_app_is(mine, base):
            die(f"Prowlarr's app {_fix_name(rec, target)} is at {prowlarr_app_at(mine)}, another address than {n} has here, so "
                "it may be another library's. Turn it on in Prowlarr: Settings → Apps → the app (Show Advanced). Nothing was sent")
    fix_secrets(rec)
    why = prowlarr_app_refusal(rec)
    if why:
        die(f"{_fix_name(rec, target)}: {why}. Nothing was sent")
    before, name = fix_get(rec, field)[1], f"{_fix_name(rec, target)} (Settings → Apps)"
    try:
        running = get_list(cli, "/command")
    except RuntimeError as e:
        die(f"Prowlarr's running tasks could not be read ({fix_refused('Prowlarr', e)}). Nothing was sent")
    if any(c.get("name") == "ApplicationIndexerSync" and c.get("status") in ("queued", "started") for c in running):
        die("Prowlarr is syncing now. Try again in a minute. Nothing was sent")
    if preview:
        return out(ok=True, preview={"title": f"Change {words} in Prowlarr?", "field": field, "rows": [
            {"id": target, "name": name, "setting": words, "before": before, "after": value}],
            "note": f"The app is the one at {prowlarr_app_at(prowlarr_app_rows([rec], {})[0])}. "
                    "Only this setting of the app changes; its address, key, categories, tags and sync level stay."})
    if before is value:
        die(f"{words} is already {_fix_value_words(value)}: nothing to change")
    cli.fix_writes = [{"kind": "appfield", "method": "PUT", "path": path, "value": value}]
    cli.journal = _FixJournal(jpath, f"Prowlarr: {_fix_name(rec, target)}: {words} {_fix_value_words(before)} → "
                                     f"{_fix_value_words(value)}",
                              {"do": do, "instance": n, "target": target, "name": _fix_name(rec, target), "field": field,
                               "before": before, "after": value})
    try:
        cli.put(path, fix_set(cli.get(path), field, value))
    except RuntimeError as e:
        die(save_refused("Prowlarr", e, tested=True) or fix_refused("Prowlarr", e))
    back = fix_get(cli.get(path), field)
    if not (back[0] and _same_typed(back[1], value)):
        cli.journal.write("prowlarr", "GET", path, None, phase="error", error="read back: not changed")
        die(f"Prowlarr still shows {words} {_fix_value_words(back[1])} for {_fix_name(rec, target)}")
    return out(ok=True, message=f"Prowlarr: {words} is now {_fix_value_words(value)} for {_fix_name(rec, target)} (read "
                                f"back). Prowlarr is passing it on to {n}'s torrent indexers now. One that is off or failing "
                                "in Prowlarr gets it at a later sync")


def act_fix(model, args, jpath, out):
    """one Apps fix button (FIX_ACTIONS). --preview reads only and prints the exact before -> after"""
    do = args.do
    preview = bool(getattr(args, "preview", False))
    if do == "prowlarr-app-reject":
        return act_prowlarr_app(model, args, jpath, out)
    if do in FIX_PROWLARR_ACTIONS:
        cli = prowlarr_act_client(model)
        where, inst = "Prowlarr", cli.name
    else:
        n = args.instance
        cfg = model.inst(n) if n else None
        if not cfg:
            die(f"{n}: not a library in the config")
        if cfg.get("app") not in ("radarr", "sonarr"):
            die(f"{n} is only read in this tool")
        if do == "mm-episode-title" and cfg.get("app") != "sonarr":
            die("Episode Title Required is a Sonarr setting")
        found = connect(model, only=[n])
        cli = found[n][0]
        cli.safe_actions, cli.retry_waits, cli.timeout = True, [], 180
        where, inst = n, n
    raw_target = getattr(args, "target", None)

    if do == "prowlarr-sync":
        body = {"name": "ApplicationIndexerSync"}
        if preview:
            return out(ok=True, preview={"title": "Sync Prowlarr's indexers to its apps now?", "rows": [],
                                         "note": "Prowlarr runs its own Sync App Indexers task (as Settings → Apps → "
                                                 "Sync App Indexers): every app gets the indexers its tags and "
                                                 "categories say. No setting here changes."})
        cli.fix_writes = [{"kind": "post", "method": "POST", "path": "/command", "body": body}]
        cli.journal = _FixJournal(jpath, "Prowlarr: Sync App Indexers", {"do": do})
        try:
            cli.post("/command", body)
        except RuntimeError as e:
            die(fix_refused("Prowlarr", e))
        return out(ok=True, message="Prowlarr is syncing its indexers to the apps")

    if do in ("prowlarr-retest", "arr-retest"):
        ixs = [x for x in cli.get("/indexer") or [] if isinstance(x, dict)]
        names = {x.get("id"): _fix_name(x, x.get("id")) for x in ixs}
        one = None
        if do == "prowlarr-retest" and str(raw_target or "all") != "all":
            one = fix_targets(raw_target)[0]
            if one not in names:
                die("Prowlarr has no indexer with that id now")
        if preview:
            rows = [{"name": names[one], "setting": "test", "before": "", "after": "tested now"}] if one is not None \
                else [{"name": names[x.get("id")], "setting": "test", "before": "", "after": "tested now"}
                      for x in ixs if x.get("enable")]
            return out(ok=True, preview={"title": f"Test {names[one] if one is not None else 'every enabled indexer'}"
                                                  f" in {where} now?", "rows": rows[:60],
                                         "note": f"{where} tests " + ("this indexer" if one is not None else
                                                                      "its enabled indexers, as its Test All button")
                                                 + ". A passing test clears its failure backoff. No setting changes."})
        if one is not None:
            rec = cli.get(f"/indexer/{one}")
            fix_secrets(rec)
            cli.fix_writes = [{"kind": "test", "method": "POST", "path": "/indexer/test", "read": f"/indexer/{one}"}]
            cli.journal = _FixJournal(jpath, f"Prowlarr: test {names[one]}", {"do": do, "target": one,
                                                                              "name": names[one]})
            try:
                cli.post("/indexer/test", rec)
            except RuntimeError as e:
                return out(ok=True, message=f"Prowlarr tested {names[one]}: it still fails ("
                                            f"{fix_refused('the test', e)})")
            return out(ok=True, message=f"Prowlarr tested {names[one]}: it passed")
        cli.fix_writes = [{"kind": "post", "method": "POST", "path": "/indexer/testall", "body": None}]
        cli.journal = _FixJournal(jpath, f"{where}: test all indexers", {"do": do})
        try:
            res = cli.post("/indexer/testall", None)
        except RuntimeError as e:
            if not re.search(r"HTTP 400", str(e)):
                die(fix_refused(where, e))
            # one that fails makes the whole answer a 400, with every indexer's result in it
            try:
                res = json.loads(getattr(e, "answer", b"") or b"null")
            except ValueError:
                res = None
            if not _fix_tests(res, names)[1]:
                return out(ok=True, message=f"{where} tested its indexers: some are failing (see the app)")
        good, bad = _fix_tests(res, names)
        return out(ok=True, message=f"{where} tested its indexers: {good} passed" +
                   (f"; failing: {', '.join(bad)}" if bad else ""))

    if do == "indexer-delete":
        target = fix_targets(raw_target)[0]
        rec, why = _nodef_delete_ok(cli, target)
        if why:
            die(why)
        nm, impl = _fix_name(rec, target), redact(str(rec.get("implementation") or rec.get("definitionName") or "?"))[:80]
        if preview:
            return out(ok=True, preview={"title": f"Delete {nm} from Prowlarr?", "danger": True,
                                         "rows": [{"name": nm, "setting": "indexer", "before":
                                                   f"{impl}, {'enabled' if rec.get('enable') else 'disabled'}, no "
                                                   "definition", "after": "deleted"}],
                                         "note": "Prowlarr deletes this indexer and its settings."})
        if not getattr(args, "understood", False):
            die("tick \"I understand this can't be undone\" first")
        cli.fix_writes = [{"kind": "delete", "method": "DELETE", "path": f"/indexer/{target}",
                           "check": lambda c: not _nodef_delete_ok(c, target)[1]}]
        cli.journal = _FixJournal(jpath, f"Prowlarr: delete {nm}", {"do": do, "target": target, "name": nm,
                                                                    "implementation": impl})
        try:
            cli.delete(f"/indexer/{target}")
        except RuntimeError as e:
            die(fix_refused("Prowlarr", e))
        gone = not any(isinstance(x, dict) and x.get("id") == target for x in cli.get("/indexer") or [])
        return out(ok=True, message=f"Prowlarr deleted {nm}" + ("" if gone else " (it still lists it: look again)"))

    if do == "indexer-suggested":
        stamp, moves = suggested_priority_moves(model)
        if not stamp or str(raw_target or "") != stamp:
            die("the scorecard changed since this page was opened: open Indexers again and look at the new numbers")
        rows, gone = [], []
        for m in moves:
            if sum(1 for r in rows if not r["keep"]) >= FIX_TARGETS_MAX:
                break
            try:
                rec = cli.get(f"/indexer/{m['id']}")
            except RuntimeError as e:
                # an indexer deleted in Prowlarr since the scorecard: skipped and named, the rest go ahead
                if "HTTP 404" in str(e):
                    gone.append(m["name"])
                    continue
                die(fix_refused("Prowlarr", e))
            if not isinstance(rec, dict) or rec.get("id") != m["id"]:
                continue
            fix_secrets(rec)
            ok, now_ = fix_get(rec, "priority")
            # only where Prowlarr still has the number the scorecard read (and the same name): a priority changed
            # since is the owner's, and stays
            same = ok and _same_typed(now_, m["before"]) and str(rec.get("name") or "") == m["name"]
            rows.append(dict(m, setting="Priority", rec=rec, keep=not same, now=now_ if ok else None))
        gone_w = f" No longer in Prowlarr: {', '.join(gone)}." if gone else ""
        todo = [r for r in rows if not r["keep"]]
        if not todo:
            # the same refusal before the confirm page as after it: a confirm with nothing to confirm is no use
            die("nothing to change: every indexer already has its priority, or was changed in Prowlarr since"
                + (f" (no longer in Prowlarr: {', '.join(gone)})" if gone else ""))
        if preview:
            show = [{"id": r["id"], "name": r["name"], "setting": "Priority", "before": r["now"],
                     "after": r["now"] if r["keep"] else r["after"]} for r in rows]
            kept = [r["name"] for r in rows if r["keep"]]
            return out(ok=True, preview={"title": "Set the suggested priorities in Prowlarr?", "rows": show,
                                         "note": "Only Priority changes, on each indexer listed; lower wins a tie."
                                                 + (f" Left as they are (changed in Prowlarr since the scorecard read "
                                                    f"them): {', '.join(kept)}." if kept else "") + gone_w})
        done, refused = [], []
        for r in todo:
            path = f"/indexer/{r['id']}"
            fix = {"do": "indexer-priority", "via": do, "instance": "", "target": r["id"], "name": r["name"],
                   "field": "priority", "before": r["before"], "after": r["after"]}
            cli.fix_writes = [{"kind": "field", "method": "PUT", "path": path, "read": path, "field": "priority",
                               "value": r["after"]}]
            cli.journal = _FixJournal(jpath, f"Prowlarr: {r['name']}: Priority {r['before']} → {r['after']}", fix)
            try:
                cli.put(path, fix_set(r["rec"], "priority", r["after"]))
            except RuntimeError as e:
                why = save_refused("Prowlarr", e, tested=True)
                if why:                                 # this one only: named, and the rest go on
                    refused.append({"id": r["id"], "name": r["name"], "why": why})
                    continue
                die(fix_refused("Prowlarr", e) + (f" (changed before it: {_done_words(done)})" if done else ""))
            back = fix_get(cli.get(path), "priority")
            if not (back[0] and _same_typed(back[1], r["after"])):
                cli.journal.write(inst, "GET", path, None, phase="error", error="read back: not changed")
                die(f"{r['name']}: Prowlarr still shows Priority {back[1]}" +
                    (f" (changed before it: {_done_words(done)})" if done else ""))
            done.append({"id": r["id"], "name": r["name"], "after": r["after"]})
        if not done:
            die(refused_words(refused))
        kept = len(rows) - len(todo)
        # done: what was written, as data (the page records it by Prowlarr id, never by parsing the message)
        return out(ok=True, message=f"Prowlarr: Priority is now set for {_done_words(done)} (read back)"
                   + (f"; {kept} left as changed in Prowlarr" if kept else "")
                   + (f"; no longer in Prowlarr: {', '.join(gone)}" if gone else "")
                   + (f". {refused_words(refused)}" if refused else ""), done=done, refused=refused)

    if do in FIX_COMPUTED_ACTIONS:
        return act_fix_computed(model, args, jpath, out, cli, where, inst, raw_target)

    # one named field of one (or a few) records
    _, field, _, _, words = FIX_FIELD_ACTIONS[do]
    value = fix_value(do, getattr(args, "value", None))
    if do.startswith("mm-"):
        reads = [("/config/mediamanagement", None)]
    elif do == "delay-protocol":
        reads = [(f"/delayprofile/{t}", t) for t in fix_targets(raw_target)]
    else:
        reads = [(f"/indexer/{t}", t) for t in fix_targets(raw_target, many=do == "indexer-reject-blocklisted")]
    rows = []
    for read, t in reads:
        rec = cli.get(read)
        if not isinstance(rec, dict) or (t is not None and rec.get("id") != t) or not _plain_int(rec.get("id")):
            die(f"{where} has no such record ({read}) now")
        fix_secrets(rec)
        ok, before = fix_get(rec, field)
        if not ok:
            die(f"{where}: {read} has no {words} setting")
        if do == "indexer-reject-blocklisted" and rec.get("protocol") != "torrent":
            die(f"{_fix_name(rec, t)} is not a torrent indexer")
        if before is not None and not isinstance(before, (bool, int, str)):
            die(f"{where}: {words} is not a plain value here")
        nm = ("Media management" if do.startswith("mm-") else
              delay_name(rec) if do == "delay-protocol" else _fix_name(rec, t))
        rows.append({"id": rec["id"], "name": nm, "setting": words, "before": before, "after": value, "rec": rec,
                     "read": read, "path": read if t is not None else f"{read}/{rec['id']}"})
    if do == "delay-protocol":
        # the fix points a delay profile at the protocol that has an enabled client: either one, read now. A value
        # with no enabled client (the one the fix moved away from) is only ever an Undo, and needs the journal.
        try:
            protos = {c.get("protocol") for c in cli.get("/downloadclient") or [] if isinstance(c, dict)
                      and c.get("enable")}
        except RuntimeError as e:
            die(f"{where}: download clients not readable ({redact(str(e))[:120]})")
        undo = value not in protos
    else:
        # an indexer button sends no value of its own, so one that is given is an Undo's, also when it is the button's (50)
        undo = not _same_typed(value, FIX_FIELD_ACTIONS[do][2]) or do.startswith("indexer-") and str(
            getattr(args, "value", None) or "") != ""
    refused = []
    if undo:
        # an Undo: only the old value this tool journaled for this record and action, the latest change of it
        for r in rows:
            why, everything = fix_undo_refusal(os.path.dirname(jpath), do, "" if do in FIX_PROWLARR_ACTIONS else inst, r["id"],
                                               value, where, r["name"], words)
            if why and (everything or len(rows) == 1):
                die(why)
            if why:                                     # renamed since: this one only, and the rest go on
                refused.append({"id": r["id"], "name": r["name"], "why": why})
        rows = [r for r in rows if r["id"] not in {x["id"] for x in refused}]
        if not rows:
            die(refused_words(refused))
    todo = [r for r in rows if not _same_typed(r["before"], value)]
    if preview:
        return out(ok=True, preview={"title": f"Change {words} in {where}?", "field": field,
                                     "rows": [{k: r[k] for k in ("id", "name", "setting", "before", "after")}
                                              for r in rows],
                                     "note": "Only this setting changes; everything else stays as the app has it."
                                             + (" Already set where before and after match." if len(todo) < len(rows)
                                                else "") + (f" {refused_words(refused)}" if refused else "")})
    if not todo:
        die(f"{words} is already {_fix_value_words(value)}: nothing to change" + (
            f". {refused_words(refused)}" if refused else ""))
    done = []
    for r in todo:
        fix = {"do": do, "instance": "" if do in FIX_PROWLARR_ACTIONS else inst, "target": r["id"],
               "name": r["name"], "field": field, "before": r["before"], "after": value}
        cli.fix_writes = [{"kind": "field", "method": "PUT", "path": r["path"], "read": r["read"], "field": field,
                           "value": value}]
        cli.journal = _FixJournal(jpath, f"{where}: {r['name']}: {words} {_fix_value_words(r['before'])} → "
                                         f"{_fix_value_words(value)}", fix)
        try:
            cli.put(r["path"], fix_set(r["rec"], field, value))
        except RuntimeError as e:
            why = save_refused(where, e, tested=r["read"].startswith("/indexer/"))
            if why:                                     # this one only: named, and the rest go on
                refused.append({"id": r["id"], "name": r["name"], "why": why})
                continue
            die(fix_refused(where, e) + (f" (changed before it: {', '.join(done)})" if done else ""))
        back = fix_get(cli.get(r["read"]), field)
        if not (back[0] and _same_typed(back[1], value)):
            cli.journal.write(inst, "GET", r["read"], None, phase="error", error="read back: not changed")
            die(f"{r['name']}: {where} still shows {words} {_fix_value_words(back[1])}" +
                (f" (changed before it: {', '.join(done)})" if done else ""))
        done.append(r["name"])
    if not done:
        die(refused_words(refused))
    return out(ok=True, message=f"{where}: {words} is now {_fix_value_words(value)} for {', '.join(done)} (read back)"
               + (f". {refused_words(refused)}" if refused else ""), refused=refused)


# ================================================================= Keep it fixed (1.0.7)
# Standing approvals the owner turns on, one switch per kind of fix (Settings → Rules → Keep it fixed; each is turned
# on only by its red danger confirm, AGENTS.md rule 8). The keep-fixed job applies the same fix the matching single
# button applies, through that button's own gate: Client._fix_write's exact one-field shape (indexer, delay profile,
# Prowlarr priority), or fix-resolution-label / relabel-replace with their --file picks (each file read again before
# its write). Capped per run (KEEP_FIXED_CAPS), journaled first, each change with the single fix's own undo. It never
# fights a value set by hand: it keeps a record of what it set (KEEP_FIXED_STATE); an item whose value differs now
# was changed by someone else and is left alone, and KEEP_FIXED_REVERTS of those in a row stand the switch down for
# that library until the owner turns it off and on again. Read only libraries are never touched. A switch that is
# off, or a run without --apply, only reads: the report is the dry run shown beside each switch. date_fix_libraries
# is a change to this tool's own config, so the service makes it (it owns config saves and their backups); arrtool
# only checks the key.
KEEP_FIXED_SWITCHES = ("reject_blocklisted", "prefer_torrent", "date_fix_libraries", "indexer_priorities",
                       "fake_4k_labels", "audio_language")
KEEP_FIXED_ARR_SWITCHES = ("reject_blocklisted", "prefer_torrent", "indexer_priorities", "fake_4k_labels",
                           "audio_language")      # the ones this command acts on (date_fix_libraries: the service)
KEEP_FIXED_CAPS = {"reject_blocklisted": 50, "prefer_torrent": 20, "date_fix_libraries": 10,
                   "indexer_priorities": 20, "fake_4k_labels": 25, "audio_language": 50}
KEEP_FIXED_STEP = 5                       # indexer priorities: at most this far per indexer per week
KEEP_FIXED_WEEK_S = 7 * 86400 - 6 * 3600  # weekly, with room for a run that starts a few hours early
KEEP_FIXED_FILES_S = 20 * 3600            # the two file switches read every file: at most about once a day
KEEP_FIXED_REVERTS = 2
KEEP_FIXED_STATE = "keep-fixed.json"
KEEP_FIXED_REPORT = "keep-fixed-report.json"
KEEP_FIXED_VIA = "keep-fixed"             # the journal's "via" on every change this job makes
KEEP_FIXED_ROWS = 200                     # rows a switch's report keeps
KEEP_FIXED_WORDS = {"reject_blocklisted": "Reject Blocklisted Torrent Hashes",
                    "prefer_torrent": "Prefer torrent in delay profiles",
                    "date_fix_libraries": "Date fix: newly fed libraries",
                    "indexer_priorities": "Indexer priorities from the scorecard",
                    "fake_4k_labels": "Fake 4K labels",
                    "audio_language": "No audio in your language"}


def keep_fixed_conf_errors(c):
    k = c.get("keep_fixed")
    if k is None:
        return []
    if not isinstance(k, dict):
        return ['keep_fixed must be {"reject_blocklisted": false, ...}']
    bad = sorted(x for x in k if not str(x).startswith("_") and x not in KEEP_FIXED_SWITCHES)
    errs = [f"unknown keep_fixed key(s) {bad}"] if bad else []
    return errs + [f"keep_fixed.{x} must be true or false" for x in KEEP_FIXED_SWITCHES
                   if x in k and not isinstance(k[x], bool)]


def keep_fixed_on(c, key):
    """a switch is on only when the config says exactly true (the owner's red confirm wrote it)"""
    k = (c or {}).get("keep_fixed")
    return key in KEEP_FIXED_SWITCHES and isinstance(k, dict) and k.get(key) is True


def kf_load(model):
    """this job's record: per switch, what it set (items), the items it left alone, the reverts counted per library,
    the libraries it stood down for, when the file switches first found each file and the last times it ran. A
    "baseline" left by a 1.0.7 build before the file switches fixed what was already there is ignored (and dropped at
    the next save): those files are fixed too. 1.2.10 (C15-1): a record that can't be read stops the run and stays as
    it is (read_owner_state): taken as empty, this job would set again what the owner changed back"""
    st = read_owner_state(state_path(model, KEEP_FIXED_STATE), "what Keep it fixed set, and what was changed back since") or {}
    sw = st.get("switches") if isinstance(st.get("switches"), dict) else {}
    out = {}
    for k in KEEP_FIXED_SWITCHES:
        s = sw.get(k) if isinstance(sw.get(k), dict) else {}
        out[k] = {"items": {str(i): v for i, v in (s.get("items") or {}).items() if isinstance(v, dict)}
                  if isinstance(s.get("items"), dict) else {},
                  "reverts": {str(i): v for i, v in (s.get("reverts") or {}).items() if _plain_int(v)}
                  if isinstance(s.get("reverts"), dict) else {},
                  "stood_down": {str(i): str(v) for i, v in (s.get("stood_down") or {}).items()}
                  if isinstance(s.get("stood_down"), dict) else {},
                  "found": {str(i): str(v) for i, v in (s.get("found") or {}).items()
                            if isinstance(v, str) and len(v) <= 40} if isinstance(s.get("found"), dict) else {},
                  "last_write": str(s.get("last_write") or ""), "files_at": str(s.get("files_at") or "")}
    return {"switches": out}


def kf_save(model, st):
    write_json_atomic(state_path(model, KEEP_FIXED_STATE), st, indent=1, sort_keys=True)


def _kf_age_s(at, t):
    """seconds since a stored time (read in the zone it was written in); None when unreadable or in the future (a
    zone change moved the clock back): treated as expired, so the switch runs rather than waits"""
    try:
        d = datetime.datetime.fromisoformat(str(at))
    except ValueError:
        return None
    if d.tzinfo is None and t.tzinfo is None:
        d = zone_local(d)
    try:
        age = (t - d).total_seconds()
    except TypeError:
        return None
    return age if age >= 0 else None


def kf_changed(sst, lib, ikey, value_now, t):
    """True when this switch set the item and it holds another value now: someone else changed it (the owner, a
    Prowlarr sync, another tool). It is left alone for good; counted once against its library"""
    rec = sst["items"].get(ikey)
    if not isinstance(rec, dict) or "value" not in rec:
        return False
    if not rec.get("reverted") and _same_typed(rec.get("value"), value_now):
        return False
    if not rec.get("reverted"):
        rec["reverted"] = t.isoformat(timespec="seconds")
        sst["reverts"][lib] = int(sst["reverts"].get(lib) or 0) + 1
        sst.setdefault("_new_reverts", set()).add(lib)
    return True


def kf_latest_from_page(jdir, do, inst, target):
    """the latest page change (phase ok) of this action on this record in the actions journals: its fix, or None. A
    journal that can't be read stops the switch (Abort): it may hold the owner's own Undo"""
    def unread(name, e):
        die(f"the actions journal {name} can't be read ({e.strerror or e}), and it may hold your own Undo: nothing set. "
            "Make it readable, or move it aside")
    try:
        names = sorted((f for f in os.listdir(jdir) if re.fullmatch(r"actions-\d{8}\.jsonl", f)), reverse=True)
    except FileNotFoundError:
        return None
    except OSError as e:
        unread(jdir, e)
    for f in names[:60]:
        best = None
        try:
            with open(os.path.join(jdir, f), errors="replace") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    fx = r.get("fix") if isinstance(r, dict) and r.get("phase") == "ok" else None
                    if isinstance(fx, dict) and fx.get("do") == do and str(fx.get("instance") or "") == str(inst) \
                            and str(fx.get("target")) == str(target) and "after" in fx and \
                            (best is None or str(r.get("at") or "") >= str(best.get("at") or "")):
                        best = r
        except FileNotFoundError:
            continue                         # cleared by age since the list was read
        except OSError as e:
            unread(f, e)
        if best is not None:
            return best["fix"]
    return None


def kf_undone_from_page(jdir, do, inst, target, value):
    """that latest change set another value than the switch's: an Undo or a press by the owner, so the record keeps it"""
    fx = kf_latest_from_page(jdir, do, inst, target)
    return fx is not None and not _same_typed(fx["after"], value)


def kf_libraries(model):
    """the Radarr/Sonarr libraries a switch may change: in the config, not Read only (protect)"""
    return sorted(n for n, i in (model.c.get("instances") or {}).items()
                  if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr") and not model.protected(n))


def _kf_row(sw, lib, ident, name, before, after, state="would", why=""):
    return {"switch": sw, "library": str(lib)[:100], "id": ident, "name": redact(str(name or ident))[:200],
            "before": before, "after": after, "state": state, "why": why}


def kf_put(cli, jpath, do, inst, where, path, rec, field, value, name, words):
    """one field of one record through the single fix's own gate (Client._fix_write: this record as the app has it
    now, read again inside the gate, with only this field changed), journaled first as that fix with via keep-fixed
    (Apps → Changed from this page lists it with its Undo), then read back. -> "", or why the app refused this one
    record (nothing saved): the run goes on to the next"""
    ok, before = fix_get(rec, field)
    fix = {"do": do, "via": KEEP_FIXED_VIA, "instance": inst, "target": rec["id"], "name": name, "field": field,
           "before": before, "after": value}
    cli.safe_actions, cli.retry_waits = True, []
    cli.fix_writes = [{"kind": "field", "method": "PUT", "path": path, "read": path, "field": field, "value": value}]
    cli.journal = _FixJournal(jpath, f"Keep it fixed: {where}: {name}: {words} {_fix_value_words(before)} → "
                                     f"{_fix_value_words(value)}", fix)
    try:
        cli.put(path, fix_set(rec, field, value))
    except RuntimeError as e:
        why = save_refused(where, e, tested=path.startswith("/indexer/"))
        if not why:
            raise
        return why
    finally:
        cli.fix_writes = ()
    try:
        back = fix_get(cli.get(path), field)
    except NO_ANSWER_ERRORS:
        return ""           # the app took the change (journaled ok); it only didn't answer the look after it
    if not (back[0] and _same_typed(back[1], value)):
        cli.journal.write(inst, "GET", path, None, phase="error", error="read back: not changed")
        raise RuntimeError(f"{name}: {where} still shows {words} {_fix_value_words(back[1])}")
    return ""


def kf_reject_blocklisted(model, clients, sst, t, jdir):
    rows = []
    # 1.1.10: the libraries whose own switch in Prowlarr is off, as the last Apps check read it: Prowlarr would set its
    # indexers there back at the next sync, so they are left to the button that lasts
    pr = (read_json_quiet(state_path(model, "fleet.json")) or {}).get("prowlarr")
    off = {r.get("arr") for r in (pr.get("sync") if isinstance(pr, dict) else None) or [] if isinstance(r, dict) and
           isinstance(r.get("reject"), dict) and r["reject"].get("on") is False}
    for n, (cli, _app, _v) in sorted(clients.items()):
        try:
            ixs = cli.get("/indexer") or []
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            rows.append(_kf_row("reject_blocklisted", n, None, n, None, None, "error",
                                f"indexers not readable ({redact(str(e))[:100]})"))
            continue
        for x in ixs:
            if not isinstance(x, dict) or x.get("protocol") != "torrent" or not _plain_int(x.get("id")):
                continue
            ok, v = fix_get(x, "fields." + REJECT_BLOCKLISTED_FIELD)
            ikey = f"{n}:{x['id']}"
            if not ok or v is True:
                if ok:
                    kf_changed(sst, n, ikey, v, t)      # nothing to do; a revert back to on is not counted
                continue
            row = _kf_row("reject_blocklisted", n, x["id"], _fix_name(x, x["id"]), v, True)
            if n in off and prowlarr_synced(x.get("name")):
                row.update(state="left", why="off in Prowlarr, which would set it back: turn it on in Prowlarr, from Apps")
            elif kf_changed(sst, n, ikey, v, t):
                row.update(state="left", why="Prowlarr's sync set it back since this switch set it: left alone. Turn it "
                                             "on in Prowlarr" if prowlarr_synced(x.get("name")) else
                           "changed by someone else since this switch set it: left alone")
            elif kf_undone_from_page(jdir, "indexer-reject-blocklisted", n, x["id"], True):
                row.update(state="left", why="turned off from Apps → Changed from this page: left alone")
            rows.append(row)
    return rows


def kf_reject_apply(model, clients, rows, sst, t, jpath):
    for r in rows:
        cli = clients[r["library"]][0]
        path = f"/indexer/{r['id']}"
        rec = cli.get(path)                       # right before the write: still a torrent indexer with it off?
        ok, v = fix_get(rec, "fields." + REJECT_BLOCKLISTED_FIELD)
        if not isinstance(rec, dict) or rec.get("id") != r["id"] or rec.get("protocol") != "torrent" or not ok or \
                v is not False:
            r.update(state="left", why="changed since this run read it: left alone")
            continue
        fix_secrets(rec)
        why = kf_put(cli, jpath, "indexer-reject-blocklisted", r["library"], r["library"], path, rec,
                     "fields." + REJECT_BLOCKLISTED_FIELD, True, _fix_name(rec, r["id"]), FIX_FIELD_ACTIONS[
                         "indexer-reject-blocklisted"][4])
        if why:
            r.update(state="error", why=why)
            continue
        r["state"] = "set"
        sst["items"][f"{r['library']}:{r['id']}"] = {"value": True, "at": t.isoformat(timespec="seconds"),
                                                     "library": r["library"]}


def _kf_protocols(cli):
    """(protocols of every download client, protocols of the enabled ones) in one arr"""
    dcs = [c for c in cli.get("/downloadclient") or [] if isinstance(c, dict)]
    return {c.get("protocol") for c in dcs}, {c.get("protocol") for c in dcs if c.get("enable")}


def kf_prefer_torrent(model, clients, sst, t, jdir):
    rows = []
    for n, (cli, _app, _v) in sorted(clients.items()):
        try:
            every, enabled = _kf_protocols(cli)
            profs = [p for p in cli.get("/delayprofile") or [] if isinstance(p, dict) and _plain_int(p.get("id"))]
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            rows.append(_kf_row("prefer_torrent", n, None, n, None, None, "error",
                                f"download clients or delay profiles not readable ({redact(str(e))[:100]})"))
            continue
        for p in profs:
            ikey = f"{n}:{p['id']}"
            if p.get("preferredProtocol") != "usenet":
                kf_changed(sst, n, ikey, p.get("preferredProtocol"), t)
                continue
            row = _kf_row("prefer_torrent", n, p["id"], delay_name(p), "usenet", "torrent")
            if kf_changed(sst, n, ikey, "usenet", t):
                row.update(state="left", why="changed by someone else since this switch set it: left alone")
            elif "usenet" in every:
                row.update(state="left", why="this library has a Usenet download client: preferring Usenet is "
                                             "a choice, left alone")
            elif "torrent" not in enabled:
                row.update(state="left", why="no torrent download client is on in this library: left alone")
            elif kf_undone_from_page(jdir, "delay-protocol", n, p["id"], "torrent"):
                row.update(state="left", why="put back from Apps → Changed from this page: left alone")
            rows.append(row)
    return rows


def kf_prefer_apply(model, clients, rows, sst, t, jpath):
    for r in rows:
        cli = clients[r["library"]][0]
        every, enabled = _kf_protocols(cli)            # read again: still no Usenet client, a torrent one on?
        path = f"/delayprofile/{r['id']}"
        rec = cli.get(path)
        if "usenet" in every or "torrent" not in enabled or not isinstance(rec, dict) or \
                rec.get("id") != r["id"] or rec.get("preferredProtocol") != "usenet":
            r.update(state="left", why="changed since this run read it: left alone")
            continue
        why = kf_put(cli, jpath, "delay-protocol", r["library"], r["library"], path, rec, "preferredProtocol", "torrent",
                     delay_name(rec), FIX_FIELD_ACTIONS["delay-protocol"][4])
        if why:
            r.update(state="error", why=why)
            continue
        r["state"] = "set"
        sst["items"][f"{r['library']}:{r['id']}"] = {"value": "torrent", "at": t.isoformat(timespec="seconds"),
                                                     "library": r["library"]}


def kf_priority_yours(jdir, target, cur):
    """1.2.10 (H2-2): the priority Prowlarr has now is the one the owner's own press set last (an Undo, or Set priority
    to 50): that change has no "via", which this switch's steps and Set the suggested priorities… have"""
    fx = kf_latest_from_page(jdir, "indexer-priority", "", target)
    return fx is not None and not fx.get("via") and _same_typed(fx["after"], cur)


def kf_priorities(model, pcli, sst, t):
    """the scorecard's suggested priorities, a step of at most KEEP_FIXED_STEP from what Prowlarr has now"""
    stamp, moves = suggested_priority_moves(model)
    jdir = state_path(model, "journals")
    rows = []
    for m in moves:
        try:
            rec = pcli.get(f"/indexer/{m['id']}")
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                continue
            raise
        ok, cur = fix_get(rec, "priority")
        if not isinstance(rec, dict) or rec.get("id") != m["id"] or not ok or not _plain_int(cur):
            continue
        ikey = f"prowlarr:{m['id']}"
        step = max(-KEEP_FIXED_STEP, min(KEEP_FIXED_STEP, m["after"] - cur))
        row = _kf_row("indexer_priorities", "Prowlarr", m["id"], m["name"], cur, cur + step)
        mine = (sst["items"].get(ikey) or {}).get("value")
        if kf_changed(sst, "Prowlarr", ikey, cur, t):
            row.update(state="left", why="put back or set from this page: left alone" if (sst["items"].get(ikey) or {}).get(
                "yours") else "set by hand since this switch last set it: left alone")
        elif cur != m["before"] and not _same_typed(mine, cur):
            row.update(state="left", why="changed in Prowlarr since the scorecard read it: left alone")
        elif step == 0 or str(rec.get("name") or "") != m["name"]:
            continue
        elif kf_priority_yours(jdir, m["id"], cur):
            row.update(state="left", why="put back or set from this page: left alone")
            # kept in this switch's own record: the journals are cleared by age, and this isn't
            at = t.isoformat(timespec="seconds")
            sst["items"][ikey] = {"value": cur, "at": at, "library": "Prowlarr", "reverted": at, "yours": True}
        rows.append(row)
    return stamp, rows


def kf_priorities_apply(model, pcli, rows, sst, t, jpath):
    for r in rows:
        path = f"/indexer/{r['id']}"
        rec = pcli.get(path)
        ok, cur = fix_get(rec, "priority")
        if not isinstance(rec, dict) or not ok or not _same_typed(cur, r["before"]) or not 1 <= r["after"] <= 50:
            r.update(state="left", why="changed since this run read it: left alone")
            continue
        fix_secrets(rec)
        why = kf_put(pcli, jpath, "indexer-priority", "", "Prowlarr", path, rec, "priority", r["after"],
                     _fix_name(rec, r["id"]), "Priority")
        if why:
            r.update(state="error", why=why)
            continue
        r["state"] = "set"
        sst["items"][f"prowlarr:{r['id']}"] = {"value": r["after"], "at": t.isoformat(timespec="seconds"),
                                               "library": "Prowlarr"}


def _kf_call(fn, model, **kw):
    """run one of the single fixes' own commands in this process, as the page runs it (--page): its last line"""
    ns = argparse.Namespace(undo=None, apply=False, understood=False, file=[], max=None, only=None, page=True,
                            reason=None)
    for k, v in kw.items():
        setattr(ns, k, v)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(model, ns)
    lines = [x for x in buf.getvalue().splitlines() if x.strip()]
    try:
        got = json.loads(lines[-1]) if lines else {}
    except ValueError:
        got = {}
    return got if isinstance(got, dict) else {}


def kf_labels_set(jdir, sw):
    """1.3.0 (171b): {"library:file": when} of the labels the fix behind this file switch set, and of the ones an Undo put back,
    from their own journals. A run that a restart cut off left its files there, not in this switch's record"""
    pre = "res-label" if sw == "fake_4k_labels" else "replace-label"
    kind, out = RESLABEL_KIND if sw == "fake_4k_labels" else REPLABEL_KIND, {}
    try:
        names = sorted(f for f in os.listdir(jdir) if re.fullmatch(pre + r"-(?:undo-)?\d{8}-\d{6}\.jsonl", f))
    except OSError:
        return out
    for f in names:
        try:
            with open(os.path.join(jdir, f), errors="replace") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict) and r.get("phase") == "ok" and r.get("kind") in (kind, kind + "-undo") \
                            and _plain_int(r.get("file")):
                        out[f"{r.get('instance')}:{r['file']}"] = str(r.get("at") or "")
        except OSError:
            continue
    return out


def kf_files(model, sw, libs, sst, t):
    """fake_4k_labels / audio_language: the rows the single fix's own dry run finds, the files there now as well as
    new ones, oldest found first (sst["found"]: when a run first listed each, then the arr's file id), less the ones
    it set that came back (left alone) and, for audio_language, every title whose original language isn't a wanted
    one. The cap per run (KEEP_FIXED_CAPS) works through them over the runs"""
    if sw == "fake_4k_labels":
        res = _kf_call(cmd_fix_resolution_label, model, only=libs, max=RESLABEL_MAX)
    else:
        # only the reasons Keep it fixed may use (REPLABEL_REASON_TABLE "keep_fixed": no-language alone)
        res = _kf_call(cmd_relabel_replace, model, only=libs, max=REPLABEL_MAX, reason=list(REPLABEL_KEEP_FIXED))
    wanted = {str(x).strip().lower() for x in (model.c.get("import_check") or {}).get("languages") or ["English"]}
    cands = [r for r in res.get("rows") or [] if isinstance(r, dict) and _plain_int(r.get("file"))
             and (sw == "fake_4k_labels" or r.get("reason", REPLABEL_KEEP_FIXED[0]) in REPLABEL_KEEP_FIXED)]
    keys = [f"{r.get('library')}:{r.get('file')}" for r in cands]
    at = t.isoformat(timespec="seconds")
    # first found: kept for the files still listed, so the oldest are fixed first across runs; gone ones drop out
    sst["found"] = {k: sst["found"].get(k) or at for k in keys}
    order = sorted(range(len(cands)), key=lambda i: (sst["found"][keys[i]], str(cands[i].get("library")),
                                                     int(cands[i]["file"])))
    rows, set_before = [], kf_labels_set(state_path(model, "journals"), sw)
    for r, k in ((cands[i], keys[i]) for i in order):
        n = str(r.get("library"))
        now_v = r.get("from_id") if sw == "fake_4k_labels" else r.get("from")
        row = _kf_row(sw, n, r["file"], f"{r.get('title') or '?'}: {r.get('name') or ''}", r.get("from"), r.get("to"))
        if sw == "fake_4k_labels":
            row.update(spec=f"{n}:{r['file']}:{r.get('from_id')}:{r.get('video')}", video=r.get("video"))
        else:
            row.update(spec=f"{n}:{r['file']}:{r.get('from')}:{r.get('reason') or REPLABEL_KEEP_FIXED[0]}",
                       original=r.get("original"))
        if k in set_before and k not in sst["items"]:       # set and listed again: put back. Not counted as this switch's
            sst["items"][k] = {"value": r.get("to") if sw == "audio_language" else _kf_to_id(r), "at": set_before[k],
                               "library": n, "reverted": at}
        if kf_changed(sst, n, k, now_v, t):
            row.update(state="left", why="put back by someone else since it was set: left alone")
        elif sw == "audio_language" and str(r.get("original") or "").strip().lower() not in wanted:
            row.update(state="left", why=(f"its original language is {r['original']}: the audio matches it"
                                          if r.get("original") else "Radarr/Sonarr doesn't say its original language"))
        rows.append(row)
    return rows


def kf_files_apply(model, sw, rows, sst, t):
    """the picked files, a library at a time (1.2.10, H2-3): what was set in one is recorded before the next one is read"""
    for lib in sorted({r["library"] for r in rows}):
        _kf_files_apply_library(model, sw, [r for r in rows if r["library"] == lib], sst, t)


def _kf_files_apply_library(model, sw, rows, sst, t):
    picks = [r["spec"] for r in rows]
    if sw == "fake_4k_labels":
        res = _kf_call(cmd_fix_resolution_label, model, file=picks, max=KEEP_FIXED_CAPS[sw], apply=True,
                       understood=True)
    else:
        res = _kf_call(cmd_relabel_replace, model, file=picks, max=KEEP_FIXED_CAPS[sw], apply=True, understood=True)
    got = {(str(x.get("library")), x.get("file")): x for x in res.get("rows") or [] if isinstance(x, dict)}
    for r in rows:
        x = got.get((r["library"], r["id"]))
        if x and x.get("result") == "set":
            r["state"] = "set"
            sst["items"][f"{r['library']}:{r['id']}"] = {
                "value": x.get("to") if sw == "audio_language" else _kf_to_id(x),
                "at": t.isoformat(timespec="seconds"), "library": r["library"], "journal": res.get("journal")}
        elif x and x.get("result") == "error":
            r.update(state="error", why="refused, or no clear answer, so it may or may not be done: look in "
                                             "Radarr/Sonarr. This library stopped here; any other library went on")
        elif x and not x.get("result") and res.get("ok") is False:
            r.update(state="error", why="not sent: this library stopped before it")
        else:
            r.update(state="left", why="changed since this run read it: left alone" if x else "not set (see the "
                                                                                                "fix's own words)")


def _kf_to_id(x):
    return x.get("to_id") if _plain_int(x.get("to_id")) else x.get("to")


def kf_summary_words(sw, rows):
    """one switch's changes this run, in words for the notice"""
    done = [r for r in rows if r.get("state") == "set"]
    if not done:
        return ""
    libs = sorted({r["library"] for r in done})
    where = ", ".join(libs)
    if sw == "reject_blocklisted":
        return f"turned on Reject Blocklisted Torrent Hashes for {plural_n(len(done), 'indexer')} in {where}"
    if sw == "prefer_torrent":
        return f"set {plural_n(len(done), 'delay profile')} in {where} to prefer torrents"
    if sw == "indexer_priorities":
        return "moved the priority of " + ", ".join(f"{r['name']} {r['before']} → {r['after']}" for r in done[:6]) \
            + (" …" if len(done) > 6 else "") + " in Prowlarr"
    if sw == "fake_4k_labels":
        return f"set {plural_n(len(done), 'file')} labeled 2160p to their real size in {where}"
    return f"gave {plural_n(len(done), 'file')} with no audio in your language the low score in {where}"


def cmd_keep_fixed(model, args):
    """Keep it fixed: for each switch that is on (keep_fixed.<switch> true in the config), apply the same fix the
    single button applies to what is wrong (for the two file switches the files there already too, oldest found
    first), through that button's gate, at most KEEP_FIXED_CAPS a run.
    Without --apply, or for a switch that is off: a dry run that only reads (the report shows what it would do).
    Writes KEEP_FIXED_REPORT; prints KEEP FIXED DONE: (the run's changes, one notice) and KEEP FIXED STOOD DOWN:
    lines for the service"""
    t = now()
    st = kf_load(model)
    jpath = state_path(model, "journals", f"actions-{t:%Y%m%d}.jsonl")
    jdir = os.path.dirname(jpath)
    os.makedirs(jdir, exist_ok=True)
    try:
        with open(state_path(model, KEEP_FIXED_REPORT)) as fh:
            old_rep = json.load(fh)
    except (OSError, ValueError):
        old_rep = {}
    old_sw = old_rep.get("switches") if isinstance(old_rep, dict) and isinstance(old_rep.get("switches"), dict) else {}
    rep = {"at": t.isoformat(timespec="seconds"), "apply": bool(args.apply), "switches": {}}
    libs = kf_libraries(model)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        banner(model, "keep-fixed")
    clients = connect(model, only=libs) if libs else {}
    for cli, _a, _v in clients.values():
        cli.retry_waits, cli.timeout = [], 180
    notes, stood = [], []
    for sw in KEEP_FIXED_ARR_SWITCHES:
        sst = st["switches"][sw]
        on = keep_fixed_on(model.c, sw)
        sst.pop("_new_reverts", None)
        if not on:
            # off: stand-downs and revert counts start again when it is turned on; what it set stays recorded, so a
            # value changed by hand meanwhile is still left alone
            sst["stood_down"], sst["reverts"] = {}, {}
        entry = {"on": on, "rows": [], "note": "", "stood_down": []}
        try:
            if sw in ("fake_4k_labels", "audio_language"):
                age = _kf_age_s(sst["files_at"], t)
                # on: about daily; off (the dry run only), weekly: both read every file of every library
                every = KEEP_FIXED_FILES_S if on else KEEP_FIXED_WEEK_S
                if age is not None and age < every and isinstance(old_sw.get(sw), dict) and \
                        old_sw[sw].get("on") == on:
                    rep["switches"][sw] = dict(old_sw[sw], skipped=True)
                    continue
                rows = kf_files(model, sw, libs, sst, t)
                sst["files_at"] = t.isoformat(timespec="seconds")
            elif sw == "indexer_priorities":
                pcli = prowlarr_act_client(model)
                _stamp, rows = kf_priorities(model, pcli, sst, t)
                age = _kf_age_s(sst["last_write"], t)
                if age is not None and age < KEEP_FIXED_WEEK_S:
                    entry["note"] = "weekly: it moves priorities again after " + (
                        datetime.datetime.fromisoformat(sst["last_write"]) + datetime.timedelta(days=7)).strftime(
                        "%Y-%m-%d")
                    for r in rows:
                        if r["state"] == "would":
                            r.update(state="wait", why="next week")
            elif sw == "reject_blocklisted":
                rows = kf_reject_blocklisted(model, clients, sst, t, jdir)
            else:
                rows = kf_prefer_torrent(model, clients, sst, t, jdir)
        except Abort as e:
            sst.pop("_new_reverts", None)          # a set: never saved
            entry["note"] = redact(str(e))[:200]
            rep["switches"][sw] = entry
            continue
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            sst.pop("_new_reverts", None)
            entry["note"] = f"not read: {redact(str(e))[:160]}"
            rep["switches"][sw] = entry
            continue
        # two changes by someone else in a row: this switch stops for that library
        for lib in sorted(sst.get("_new_reverts") or ()) if on else ():
            if int(sst["reverts"].get(lib) or 0) >= KEEP_FIXED_REVERTS and lib not in sst["stood_down"]:
                sst["stood_down"][lib] = t.isoformat(timespec="seconds")
                # turning the switch off and on would only have Prowlarr undo it again
                by_p = sw == "reject_blocklisted" and any(r["library"] == lib and prowlarr_synced(r["name"]) for r in rows)
                stood.append((f"{KEEP_FIXED_WORDS[sw]} in {lib}", PROWLARR_REJECT_FIX if by_p else
                              "Turn the switch off and on again on Settings → Rules → Keep it fixed to start again"))
        for r in rows:
            if r["state"] == "would" and r["library"] in sst["stood_down"]:
                r.update(state="left", why="this switch stopped for this library: something else changed its fixes "
                                           f"back {KEEP_FIXED_REVERTS} times")
        todo = [r for r in rows if r["state"] == "would"]
        cap = KEEP_FIXED_CAPS[sw]
        for r in todo[cap:]:
            r.update(state="over", why=f"over this run's cap of {cap}: the next run")
        todo = todo[:cap]
        if on and args.apply and todo:
            try:
                if sw == "reject_blocklisted":
                    kf_reject_apply(model, clients, todo, sst, t, jpath)
                elif sw == "prefer_torrent":
                    kf_prefer_apply(model, clients, todo, sst, t, jpath)
                elif sw == "indexer_priorities":
                    kf_priorities_apply(model, pcli, todo, sst, t, jpath)
                else:
                    kf_files_apply(model, sw, todo, sst, t)
            except (Abort, RuntimeError, *NO_ANSWER_ERRORS) as e:
                entry["note"] = f"stopped: {redact(str(e))[:160]}"
                for r in todo:
                    if r["state"] == "would":
                        r.update(state="error", why="not sent, or not answered: the run stopped here")
            if sw == "indexer_priorities" and (any(r["state"] == "set" for r in todo) or
                                               not (entry["note"] or any(r["state"] == "error" for r in todo))):
                # one step a week, also when it stopped half way or some were refused
                sst["last_write"] = t.isoformat(timespec="seconds")
        for lib in {r["library"] for r in rows if r["state"] == "set"} - set(sst.get("_new_reverts") or ()):
            sst["reverts"][lib] = 0          # a change that held, with no new revert: the count starts again
        sst.pop("_new_reverts", None)
        if not on:
            sst["reverts"], sst["stood_down"] = {}, {}      # counted only while it is on
        if on and args.apply:
            kf_save(model, st)              # what it set so far, whatever a later switch does
        entry["rows"] = rows[:KEEP_FIXED_ROWS]
        entry["stood_down"] = sorted(sst["stood_down"])
        entry["counts"] = {s: sum(1 for r in rows if r["state"] == s)
                           for s in ("would", "set", "left", "old", "over", "wait", "error")}
        rep["switches"][sw] = entry
        w = kf_summary_words(sw, rows)
        if w:
            notes.append(w)
    kf_save(model, st)
    write_json_atomic(state_path(model, KEEP_FIXED_REPORT), rep, default=str)
    for s, todo_ in stood:
        print(f"KEEP FIXED STOOD DOWN: {s}: something else changed its fixes back {KEEP_FIXED_REVERTS} times, so it "
              f"stopped there. {todo_}.")
    if notes:
        print("KEEP FIXED DONE: " + "; ".join(notes))
    on_n = sum(1 for e in rep["switches"].values() if e.get("on"))
    would = sum((e.get("counts") or {}).get("would", 0) for e in rep["switches"].values())
    done = sum((e.get("counts") or {}).get("set", 0) for e in rep["switches"].values())
    print(f"KEEP IT FIXED: {(f'{on_n} switch' + ('' if on_n == 1 else 'es'))} on; {plural_n(done, 'change')} made"
          + (f"; {would} would change with its switch on" if would else ""))
    return 0


