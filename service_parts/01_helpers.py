ARRTOOL = os.path.join(HERE, "arrtool.py")
# what a job actually starts in place of arrtool.py (launch_argv): it imports arrtool, so the compiled .pyc is used
ARRTOOL_MAIN = os.path.join(HERE, "arrtool_main.py")
IMAGE_TIERS = os.path.join(HERE, "data", "tiers.json")
DEFAULTS = {
    "port": 8484,
    "allowed_hosts": [],
    "jobs": {
        "verify": {"at": "03:30"},
        "drift": {"every_hours": 6},
        "fleet": {"every_hours": 6},
        "audit": {"at": "04:00"},
        "groups-report": {"at": "04:30"},
        "sweep": {"enabled": False},
        "repair-imports": {"enabled": False, "every_hours": 1},
        # report-only until "apply": true; then it removes what its rules allow (queue_clean in the config)
        "queue-clean": {"every_hours": 0.5, "apply": False},
        "upgrade-report": {"at": "05:00"},
        "import-check": {"at": "05:15"},
        "trash-watch": {"at": "05:30"},
        "dict-watch": {"at": "05:35"},
        "search-report": {"at": "05:45"},
        # read every file of every library: weekly is enough (Sunday mornings)
        "hdr-audit": {"at": "06:00", "weekday": "sun"},
        "group-audit": {"at": "06:15", "weekday": "sun"},
        "scorecard": {"at": "06:30", "weekday": "sun"},
        # read-only against Plex; does nothing until the config has a "plex" block
        "plex-check": {"at": "06:45", "weekday": "sun"},
        # read-only; reads every file's media info, so weekly. Bazarr's sidecars count with a "bazarr" block
        "sub-audit": {"at": "06:50", "weekday": "sun"},
        # read-only; each does nothing until the config has its block ("seerr", "sab")
        "requests-audit": {"at": "07:00"},
        "usenet-audit": {"at": "07:05"},
        # read-only suggestions, Sundays: storage-audit walks folders only with a "storage" block; watch-audit does
        # nothing until the config has a "tautulli" block
        "storage-audit": {"at": "07:15", "weekday": "sun"},
        "watch-audit": {"at": "07:30", "weekday": "sun"},
        # off until the owner turns them on: plex-snapshot reads Plex's date added nightly; plex-addedat writes the
        # original date back (locked) on titles an arr upgraded, so they stay out of Recently Added
        "plex-snapshot": {"enabled": False, "at": "01:30"},
        "plex-addedat": {"enabled": False, "every_hours": 1},
        # off until the owner turns it on: syncs the "Leaving Soon" collection in Plex, Jellyfin or Emby from the
        # leaving_soon rules (writes only that collection; the unmonitor after the grace period is a plan the owner
        # applies)
        "leaving-soon": {"enabled": False, "at": "02:45"},
        # Jellyfin / Emby (a "jellyfin" or "emby" block): media-check is read-only (weekly, like plex-check);
        # media-snapshot reads DateCreated nightly and media-addedat writes it back after upgrades, both off until
        # the owner turns them on
        "media-check": {"at": "06:55", "weekday": "sun"},
        "media-snapshot": {"enabled": False, "at": "01:40"},
        "media-addedat": {"enabled": False, "every_hours": 1},
        # read-only, off until the owner turns them on: torrent-audit lists the torrent
        # folders' orphans and what the qBittorrent buttons would act on; integrity-scan runs ffprobe on library files
        "torrent-audit": {"enabled": False, "at": "07:20", "weekday": "sun"},
        "integrity-scan": {"enabled": False, "at": "02:15"},
    },
}
JOB_ARGS = {"verify": ["verify"], "drift": ["drift"], "fleet": ["fleet"], "audit": ["audit"], "groups-report": ["groups-report"],
            "repair-imports": ["repair-imports", "--apply"], "queue-clean": ["queue-clean"],
            "upgrade-report": ["upgrade-report", "--days", "30"], "import-check": ["import-check"],
            "trash-watch": ["trash-watch"], "dict-watch": ["dict-watch"],
            "search-report": ["search-report"], "hdr-audit": ["hdr-audit"], "group-audit": ["group-audit"],
            "scorecard": ["scorecard", "--days", "30"], "plex-check": ["plex-check"],
            "plex-snapshot": ["plex-snapshot"], "plex-addedat": ["plex-addedat", "--days", "2", "--apply"],
            "sub-audit": ["sub-audit"], "requests-audit": ["requests-audit"], "usenet-audit": ["usenet-audit"],
            "storage-audit": ["storage-audit"], "watch-audit": ["watch-audit"],
            "leaving-soon": ["leaving-soon", "--apply"], "media-check": ["media-check"],
            "media-snapshot": ["media-snapshot"], "media-addedat": ["media-addedat", "--days", "2", "--apply"],
            "torrent-audit": ["torrent-audit"], "integrity-scan": ["integrity-scan"]}
CONFIG_HELD_WRITERS = ("repair-imports", "plex-addedat", "leaving-soon", "media-addedat")   # not run while the config can't be read
JOB_ORDER = ["verify", "drift", "fleet", "audit", "groups-report", "repair-imports", "queue-clean", "upgrade-report",
             "import-check", "trash-watch", "dict-watch", "search-report", "hdr-audit", "group-audit", "scorecard",
             "plex-check", "plex-snapshot", "plex-addedat", "sub-audit", "requests-audit", "usenet-audit",
             "storage-audit", "watch-audit", "leaving-soon", "media-check", "media-snapshot", "media-addedat",
             "torrent-audit", "integrity-scan"]
# jobs the page may queue with Run now. Read-only on the arrs: never repair-imports (--apply) or
# queue-clean (it removes downloads when apply is on), plex-addedat or leaving-soon (they write to Plex). A fixed list
# in code, not config; a test checks it.
RUN_NOW = ("verify", "drift", "fleet", "audit", "groups-report", "upgrade-report", "import-check", "trash-watch",
           "dict-watch", "search-report", "hdr-audit", "group-audit", "scorecard", "plex-check",
           "plex-snapshot", "sub-audit", "requests-audit", "usenet-audit", "storage-audit", "watch-audit",
           "media-check", "media-snapshot", "torrent-audit", "integrity-scan")
# UI extras: two read-only jobs. posters keeps the arrs' posters of the titles the page lists (Leaving Soon first)
# (state/posters, arrtool reads them with the key); backup-check opens each arr's newest backup zip and checks its
# database on a temp copy (weekly). Both are off until the owner turns them on (Turn on and run now, or Schedule).
DEFAULTS["jobs"].update({"posters": {"enabled": False, "at": "03:20"},
                         "backup-check": {"enabled": False, "at": "07:40", "weekday": "sun"}})
JOB_ARGS.update({"posters": ["posters"], "backup-check": ["backup-check"]})
JOB_ORDER += ["posters", "backup-check"]
RUN_NOW += ("posters", "backup-check")
# profile-templates: TRaSH's and Dictionarry's quality-profile templates for the Templates page (public GETs only;
# nothing is staged by the job). Weekly, off until the owner turns it on.
DEFAULTS["jobs"]["profile-templates"] = {"enabled": False, "at": "05:40", "weekday": "sun"}
JOB_ARGS["profile-templates"] = ["profile-templates"]
JOB_ORDER.append("profile-templates")
RUN_NOW += ("profile-templates",)
# backup: arrtool's own snapshot of each library's formats, profiles, sizes, naming and settings (GETs only; it writes
# a folder in the state dir). Weekly, off until the owner turns it on; Backups has "Take a backup now".
DEFAULTS["jobs"]["backup"] = {"enabled": False, "at": "03:05", "weekday": "sun"}
JOB_ARGS["backup"] = ["backup"]
JOB_ORDER.append("backup")
RUN_NOW += ("backup",)
OVERNIGHT_FROM, OVERNIGHT_TO = 20, 8          # "Overnight" on the Activity log: 20:00 yesterday to 08:00 today
NIGHT_FILES_WAIT = datetime.timedelta(minutes=5)     # after the night's end, before the upgrade report reads it once more
# 1.1.3 (B3): the jobs that read public lists only, so they don't wait for a first setup's keys (jobs_wait_setup)
WAITS_SETUP_FREE = frozenset({"trash-watch", "dict-watch", "profile-templates"})
# missed while the container was down -> run once at start: read-only reports (writers never catch up on their own)
CATCH_UP_JOBS = frozenset({"verify", "drift", "fleet", "audit", "groups-report", "upgrade-report", "import-check",
                           "trash-watch", "backup-check", "hygiene-audit",
                           # 1.2.10 (C12-1): the other weekly reports, named one by one, never "all of RUN_NOW"
                           # (detect-deletions sends a Refresh; backup writes a file and uses up a kept place;
                           # profile-templates is a download, not a check: recheck_ok_job refuses it)
                           "hdr-audit", "group-audit", "scorecard", "plex-check", "sub-audit", "media-check",
                           "storage-audit", "watch-audit", "torrent-audit", "lidarr-report",
                           "load-report", "blocklist-report", "removal-regret"})
# one rule for Run now and a page toolbar's Refresh (Check again): once per job per 2 minutes
RUN_NOW_EVERY = 120
TOOLBAR_REFRESH_EVERY = RUN_NOW_EVERY
JUST_CHECKED_S = 60                      # how long a page says "Checked just now" after its own check ended
UI_THEMES = ("dark", "light", "auto")
ACT_POST = "/act"            # the safe commands (search, refresh, Interactive Search, Bazarr, resume SABnzbd)
# 1.1.0: Search now of one title, sent in place by the page script (JS_POSTS, the owner's decision 8 of 2026-12-18);
# it runs /act's own code (Handler._act_post) and takes only script_form_refusal's Search now shape
SEARCH_NOW_POST = "/act/search-now"
ACT_EVERY = 30               # seconds: the same button on the same title once per 30 seconds
ACT_BURST = (40, 600)        # at most 40 safe commands per 10 minutes, all buttons together
QUEUE_ACTED_KEEP = 6 * 3600   # seconds the Queue page marks a row acted on (or until the next queue-clean report)
ACT_WRITE_LIMIT = 200        # 1.2.9 (C10-2): seconds a button that sends something may take: longer than its app call's 180
ACT_END_WAIT = 10            # seconds a button's command has to say what it did, once it is told to stop
ACT_PROCS = set()            # the buttons' commands that run now (Service._run_act), for a stop of the service
PRESS_FILE = "press-running.json"      # 1.2.9 (C10-1): the presses that send something and run now, and those a stop cut off
PRESS_CUT_DAYS = 3           # days Status names a press that a stop cut off
PRESS_SAME = ("instance", "item", "season", "target", "file", "queue", "client")     # what tells one press from another of its kind
PRESS_STOPPING = "Optimizearr is stopping (a restart or an update). Nothing was sent: press it again once it is back."
PRESS_CUT_ID = "press-cut:"      # 1.3.0: + the line's own hash: Hide on a cut-off press's line (Service.hide_press_cut)


def press_cut_id(e):
    return PRESS_CUT_ID + hashlib.sha256(json.dumps([e.get(k) for k in ("do", "at") + PRESS_SAME]).encode()).hexdigest()[:16]


ACT_AT_ONCE = 3              # Interactive Searches take a minute or two: at most three commands run at the same time
PAGE_ACTS = arrtool.SAFE_ACTIONS + ("import",)          # import: import-as --apply for one needs-you download
CONFIRM_ACTS = arrtool.CONFIRM_ACTIONS + ("import",)    # these show a confirm page first
# the buttons that can take a while (an Interactive Search asks every indexer; an import or a delete waits on the
# arr): the press answers within ACT_WAIT_FIRST seconds, and a "Working…" page reloads itself until the result is in
SLOW_ACTS = ("releases", "episode-releases", "import", "search", "episode-search", "delete-file", "replace-corrupt",
             "remove-fake", "force-import", "lidarr-edition", "grab", "queue-grab",
             # 1.2.9 (X8-2): those that may take minutes too had no Working page, and their button looked unpressed
             "plex-fix-date", "ms-fix-date", "prowlarr-retest", "arr-retest", "indexer-reject-blocklisted",
             "indexer-suggested", "queue-remove") + arrtool.CLIENT_ACTIONS
ACT_WAIT_FIRST = 2.0           # seconds the POST waits for a slow button before it shows the Working… page
ACT_WAIT_PATH = "/act/wait"
ACT_WAIT_KEEP = 900            # seconds a finished result can still be shown (an Interactive Search's list)
ACT_WAIT_MAX = 20              # results kept at once
ACT_WAIT_FULL = (f"{ACT_WAIT_MAX} slow buttons are still running. Wait for one to finish, then press this again. "
                 "Nothing was sent.")
ACT_WAIT_RX = re.compile(r"^[0-9a-f]{16}\Z")
# what the Working… page says, and the wait each slow button's label shows
ACT_WAIT_WORDS = {"ls-preview": ("Reading your libraries and what was watched, to see who would enter (nothing is changed)", "a few minutes"),
                  "sweep-try-preview": ("Reading your libraries for the titles that are first in line (nothing is searched yet)", "a few minutes"),
                  "releases": ("Asking every indexer for releases (Radarr/Sonarr's Interactive Search)", "1–2 min"),
                  "episode-releases": ("Asking every indexer for this episode's releases", "1–2 min"),
                  "import": ("Radarr/Sonarr is importing the download", "up to a minute"),
                  "lidarr-edition": ("Lidarr is changing the album's edition, then importing the download (copy: the download stays)",
                                     "up to a minute or two"),
                  "force-import": ("Radarr/Sonarr is importing the download (copy: the download stays)", "up to a minute"),
                  "search": ("Sending the search to Radarr/Sonarr", "a few seconds"),
                  "episode-search": ("Sending the search to Radarr/Sonarr", "a few seconds"),
                  "grab": ("Radarr/Sonarr is sending the release to your download client", "a few seconds"),
                  "queue-grab": ("Radarr/Sonarr is sending the release to your download client", "a few seconds"),
                  "delete-file": ("Radarr/Sonarr is deleting the file", "a few seconds"),
                  "replace-corrupt": ("Radarr/Sonarr is deleting the corrupt file, then searching for a new copy",
                                      "a few seconds"),
                  "remove-fake": ("Sonarr is deleting the file, then blocklisting its release", "up to a minute"),
                  "queue-bulk-preview": ("Checking the queue again for the downloads that would go", "up to a minute"),
                  "queue-bulk": ("Removing the downloads you confirmed, each checked again first", "up to a minute"),
                  "queue-look": ("Reading every library's queue and the download clients once", "up to a minute"),
                  "search-undo-preview": ("Matching the run's searches to Radarr/Sonarr's grab history and queue (a "
                                          "dry run)", "up to a minute"),
                  "search-undo": ("Removing the downloads you confirmed, each checked again first", "up to a minute"),
                  "undo-preview": ("Reading what an undo of this run would put back (a dry run)", "up to a minute"),
                  "undo": ("Putting back what the run changed, each item checked again first", "up to a few minutes"),
                  "relabel-preview": ("Reading which files a relabel would change (a dry run)", "up to a few minutes"),
                  "relabel": ("Relabeling the files you confirmed, each read again first", "up to a few minutes"),
                  "reslabel-preview": ("Reading which quality labels would change (a dry run)", "up to a few minutes"),
                  "remuxlabel-preview": ("Reading which Remux labels would change (a dry run)", "up to a few minutes"),
                  "remuxlabel": ("Setting the labels you confirmed and renaming those files, each read again first",
                                 "up to a few minutes"),
                  "legacygroup-preview": ("Reading each file again and asking for its new score (a dry run)", "up to a few minutes"),
                  "legacygroup": ("Giving the files you confirmed their real group and name, title by title", "up to 20 minutes"),
                  "reslabel": ("Setting the quality labels you confirmed, each file read again first",
                               "up to a few minutes"),
                  "replabel-preview": ("Reading which files would get the low score (a dry run)",
                                         "up to a few minutes"),
                  "replabel": ("Giving the files you confirmed the low score, each file read again first",
                                 "up to a few minutes"),
                  "realow-preview": ("Reading which files would get the low score (a dry run)",
                                     "up to a few minutes"),
                  "realow": ("Giving the files you confirmed the low score, each file read again first",
                             "up to a few minutes"),
                  "fix-bulk": ("Sending the commands you confirmed, one after another, each checked again first",
                               "up to a few minutes")}
_TORRENT_WAIT = ("Asking the torrent client, each torrent checked again first", "a few seconds")
ACT_WAIT_WORDS.update({
    "plex-fix-date": ("Putting the date added back in Plex and reading it again", "a few seconds"),
    "ms-fix-date": ("Putting the date added back in the media server and reading it again", "a few seconds"),
    "prowlarr-retest": ("Prowlarr is testing the indexers", "up to a few minutes"),
    "arr-retest": ("Radarr/Sonarr is testing its indexers", "up to a few minutes"),
    "indexer-reject-blocklisted": ("Changing the setting; the app tests each indexer before it saves it",
                                   "up to a few minutes"),
    "indexer-suggested": ("Setting the priorities in Prowlarr, which tests each indexer before it saves it",
                          "up to a few minutes"),
    "queue-remove": ("Radarr/Sonarr is taking the download off its queue", "a few seconds"),
    **{k: _TORRENT_WAIT for k in arrtool.CLIENT_ACTIONS if k.startswith("qbit-")},
    "quarantine": ("Moving the files to the quarantine, each checked again first", "up to a minute"),
    "quarantine-undo": ("Moving the files back, each checked again first", "up to a minute"),
    "quarantine-expire": ("Deleting the expired files, each checked again first", "up to a minute")})
# who finishes it, for the ones that aren't Radarr/Sonarr's work
ACT_WAIT_WHO = {"plex-fix-date": "it finishes", "ms-fix-date": "it finishes", "prowlarr-retest": "Prowlarr finishes the tests",
                "indexer-suggested": "it finishes", **dict.fromkeys(arrtool.CLIENT_ACTIONS, "it finishes")}
# the Working… page's heading: the action, as its button said it
def act_error_words(f, e):
    """a row button's error leads with the button and the title, then the plain words, the exact error after them
    (said_with): "Import of CleanTree: radarr took too long to answer. The request was sent and may still finish: …" /
    "Rename of CleanTree: couldn't reach radarr. Check Apps." A refusal this code wrote keeps its own words"""
    f = f if isinstance(f, dict) else {}
    do, lib = str(f.get("do") or ""), str(f.get("instance") or "Radarr/Sonarr")[:100]
    name = act_wait_name(f) or str(f.get("label") or "").rstrip("…. ") or "That button"
    title = str(f.get("title") or "")[:120]
    # a button with no name of its own (most row buttons post no label): the title alone leads, never "That button"
    lead = (f"{name} of {title}: " if name != "That button" else f"{title}: ") if title else \
        f"{name}: " if name != "That button" else ""
    if isinstance(e, subprocess.TimeoutExpired):
        # 1.2.9 (C10-2): what its command said as it was ended (cmd_act)
        m = re.search(r"ended by SIGTERM \(([^()]{1,200}, nothing more was sent)\)", str(e.stderr or ""))
        more = f" When it was ended: {m.group(1)}." if m else ""
        return ((lead + said_mid(timeout_words(lib, wrote=do not in ACT_READS))) if lead else
                timeout_words(lib, wrote=do not in ACT_READS)) + more
    why, detail = split_said(arrtool.redact(e))
    if re.match(r"^not found / not reachable: ", why):
        rest = why.split(": ", 1)[1]
        # one part per library ("radarr (…); sonarr (…)"), each worded on its own
        said, down = [], []
        for part in re.split(r";\s+(?=[^\s;()]+ \()", rest):
            cause = re.match(r"^(\S+) \((.+)\)\s*$", part.strip())
            if cause and re.search(r"refused the key|answers as|answered, but|something else answers", cause.group(2)):
                # it answered: the real cause (a refused key, the wrong app on that port), not "couldn't reach"
                said.append(f"{cause.group(1)}: {cause.group(2)}.")
            else:
                down.append(part.strip())
        if down:
            said.append(f"{'Couldn' if said else 'couldn'}'t reach {'; '.join(down)}. Check Apps.")
        return lead + " ".join(said)
    if not lead or why.startswith(name) or why.startswith(lead.strip()):
        if not lead and not detail:
            why, detail = said_parts(why, lib if lib != "Radarr/Sonarr" else None)
        return said_with(why, detail)                   # it names the button already (too_soon_words)
    if not detail:
        plain, detail = said_parts(why, lib if lib != "Radarr/Sonarr" else None)
        why = plain
    return said_with(lead + said_mid(why), detail)


def short_key_words(slot):
    """why a key or password under 8 characters is refused, for its kind of slot: an API key that short is a partial
    copy (copy all of it again, from where the app shows it); a password that short couldn't be hidden in the logs
    (Deluge's stock one, "deluge", is too short); anything else, copy it whole"""
    slot = slot if isinstance(slot, dict) else {}
    label = str(slot.get("label") or "")
    if label.endswith("password"):
        return ("that is too short for a password (8 characters or more): Optimizearr can't hide one that short in "
                "its logs. Set a longer password in the app first (Deluge's stock one, deluge, is too short), then "
                "save that one here")
    if label.endswith("API key") or "API key (" in label:
        kind = slot.get("app") or ("radarr" if slot.get("kind") == "arr" else slot.get("kind")) or ""
        where = arrtool.CONN_KEY_WHERE.get(kind)                 # Radarr and Sonarr show it in the same place
        return ("that is too short for an API key, so it is probably part of one (an API key is usually 32 "
                "characters). Copy all of it" + (f" from the app's {where}" if where else " from the app") +
                ", then paste it again")
    what = label if re.match(r"^[A-Za-z][\w .:()-]{0,60}\Z", label) else "key"
    return f"that is too short for a {what} (8 characters or more): copy all of it from the app, then paste it again"


# the row buttons that only read (a timeout there changed nothing); every other one sent something
# Report only (owner decision 1.0.9): the Skip family writes only this tool's own state (sweep-meta.json and the
# journal; arrtool's sweep_snooze / sweep_snooze_series, never an app), so it still works while Report only is on
# Hold again (sweep-hold, 1.1.1) too: it only puts the guards back. Its Allow an upgrade… is refused
ACT_REPORT_ONLY_OK = ("snooze", "unsnooze", "snooze-series", "unsnooze-series", "sweep-hold")
SEARCH_COMMANDS = ("MoviesSearch", "SeriesSearch", "SeasonSearch", "EpisodeSearch")


WANTED_GONE_WORDS = "it isn't on the Wanted lists read last, or isn't out yet"


def _utc_time(r):
    """a Wanted row's date is a moment (an episode's air time, with a Z or an offset), not a plain day: a Radarr
    row's dates (it carries "kind") are days, written at midnight UTC, and stay the day they name"""
    d = str(r.get("date") or "")
    return "kind" not in r and bool(re.search(r"T\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)\Z", d))


def _cal_day(r):
    """a calendar or Wanted row's local day (YYYY-MM-DD): an episode's air time in UTC is moved to this machine's
    time first; a Radarr release date is a day already (moving its midnight UTC would put it a day early west of
    UTC)"""
    d = local_dt(r.get("date")) if _utc_time(r) else None
    return f"{d:%Y-%m-%d}" if d else str(r.get("date") or "")[:10]


def wanted_future(r, today=None):
    """a Wanted row that hasn't come out: Radarr says it isn't available yet, or its date (as the row shows it, in
    this machine's time) is after today"""
    if r.get("available") is False:
        return True
    if r.get("available") is True:
        return False
    day = _cal_day(r)
    return bool(day) and day > (today or datetime.date.today().isoformat())


def wanted_ticks(app, lib, r):
    """a Wanted row's tick box ids, each with the one search command it stands for: a movie, or an episode and its season"""
    item = _int(r.get("item"))
    if item <= 0 or app not in ("radarr", "sonarr") or wanted_future(r):
        return []
    base = {"instance": lib, "item": str(item), "title": str(r.get("title") or "")[:200]}
    if app == "radarr":
        return [(f"wanted:{lib}:{item}:0", dict(base, do="search"))]
    sid = f"wanted:{lib}:{item}:s{_int(r['season'])}" if isinstance(r.get("season"), int) else ""
    out = [(sid, dict(base, do="search", season=str(_int(r["season"]))))] if sid else []
    if _int(r.get("ep_id")) > 0:
        out.append((f"wanted:{lib}:{item}:{_int(r['ep_id'])}", dict(base, do="episode-search", episode=str(_int(r["ep_id"])), in_season=sid)))
    return out


def wanted_tick_name(app, r, act):
    """a ticked row by name, on the confirm page"""
    name = str(r.get("title") or "?") + (f" ({_int(r['year'])})" if r.get("year") else "")
    if app != "sonarr":
        return name
    if act["do"] == "search":
        return f"{name} · season {act['season']}"
    return name + (f" · S{_int(r.get('season')):02d}E{_int(r.get('episode')):02d}" if r.get("episode") is not None else "")


def searches_last_day(state_dir, now_ts):
    """1.3.0 (M7-6): the searches of the last 24 hours: the upgrade search's own, and each search command a page button sent (its
    attempt row in journals/actions-*.jsonl). None when one of those can't be read: then nobody knows"""
    state, jdir, n = {}, os.path.join(state_dir, "journals"), 0
    try:
        with open(os.path.join(state_dir, "sweep-state.json"), encoding="utf-8") as fh:
            state = json.load(fh)
        n = arrtool.searches_today(state, now_ts)
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    try:
        names = [f for f in os.listdir(jdir) if re.match(r"actions-\d{8}\.jsonl\Z", f)]
    except FileNotFoundError:
        names = []
    except OSError:
        return None
    first = f"actions-{datetime.datetime.fromtimestamp(now_ts - 86400):%Y%m%d}.jsonl"
    for f in names:
        rows = arrtool.read_journal_rows(os.path.join(jdir, f)) if f >= first else []
        if rows is None:
            return None
        for x in rows:
            if isinstance(x, dict) and x.get("path") == "/command" and x.get("phase") == "attempt" and \
                    isinstance(x.get("body"), dict) and x["body"].get("name") in SEARCH_COMMANDS:
                t = arrtool._local_iso_ts(x.get("at"))
                n += t is None or t >= now_ts - 86400
    return n


SWEEP_TRY_POST = "/search/try"              # 1.3.0 (M6-2): Upgrade search's Try 10 titles
SWEEP_TRY_FILE = "sweep-try.json"
LS_PREVIEW_POST = "/leaving-soon/preview"   # 1.3.0 (M1-4): Leaving Soon's Preview now, only while it is off


def sweep_try_end(state_dir, now, rc, lines):
    """1.3.0 (M6-2): a try's process ended: when, and why it sent no more, into state/sweep-try.json"""
    path = os.path.join(state_dir, SWEEP_TRY_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        why = next((x.partition(w)[2].strip() for x in reversed([str(x) for x in lines or ()]) for w in ("STOP:", arrtool.SWEEP_TRY_ENDED)
                    if w in x), "it stopped on an error" if rc else "")
        arrtool.write_json_atomic(path, dict(d, done=iso(now), rc=rc, why=arrtool.redact(why)[:300]))
    except (OSError, ValueError, TypeError):
        pass                                    # the page then says that it ended, and shows its searches


ACT_READS = ("releases", "episode-releases", "queue-look", "queue-bulk-preview", "undo-preview", "search-undo-preview", "relabel-preview",
             "reslabel-preview", "replabel-preview", "remuxlabel-preview", "realow-preview", "legacygroup-preview",
             "sweep-try-preview", "ls-preview")

# a message in two parts, for a flash or a "Not done" page: the plain sentence, then the exact error after this line
# break. A plain-text caller (an API, a webhook) reads both lines as they are; split_said takes them apart again
EXACT_SEP = "\nThe exact error: "


def said_with(plain, detail=""):
    """the plain sentence and the exact error as one message (a raise, a flash): split_said reads it back"""
    p, d = str(plain or "").strip(), str(detail or "").strip()
    return f"{p}{EXACT_SEP}{d}" if d and d.strip(" .") != p.strip(" .") else p


def split_said(text):
    """(plain, exact error) of a message said_with made; (the text, "") for any other"""
    t = str(text or "")
    if EXACT_SEP in t:
        p, d = t.split(EXACT_SEP, 1)
        return p.strip(), d.strip()
    return t.strip(), ""


WIZ_OTHER_ANSWERS = ("The setup's answers changed after you opened the confirm page, in another tab or window. Nothing was "
                     "saved. Check them below, then press Save… again.")


def wizard_draft_mark(draft):
    """a mark of the setup wizard's answers: its confirm page carries it, and Save saves only those"""
    return hashlib.sha256(json.dumps(draft or {}, sort_keys=True).encode()).hexdigest()[:16]


def said_join(msgs):
    """several messages (said_with's or plain ones) as one: every plain sentence first, then every exact error"""
    parts = [split_said(m) for m in msgs]
    return said_with(" ".join(p for p, _d in parts if p), " · ".join(d for _p, d in parts if d))


# raw tool or Python output (an "http://" in a sentence is not): said_parts puts only this in words
_SAID_RAW_RX = re.compile(r"\[Errno|<urlopen|Traceback|\b[A-Z]\w*(?:Error|Exception)\b|\bSTOP:|\bBLOCKED:|CRASHED|[{}]|"
                          r"/api/|exited with code|\bHTTP (?:Error )?\d{3}\b|\berrno\b|\bconnection refused\b|"
                          r"\btimed out\b", re.I)
# "Remove of Dune: radarr: DELETE …": a lead in plain words (a button, "the test failed") before a raw error
_SAID_LEAD_RX = re.compile(r"^([A-Za-z][^:\n]{0,80}? [^:\n]{1,80}): (\S.*)\Z", re.S)


# a page button's refusal as arrtool's cmd_act words it ("radarr refused it: Movie 9 does not exist (POST /command:
# HTTP 400)", "Part of it went through: 1 change was made first …; then radarr refused the next one (…)"): already
# said for a person, so never classed again. The plain sentence is the line up to its bracket, kept whole (what went
# through, which app refused, its own words); the bracket (the request and its HTTP code) is the exact error
_ACT_SAID_RX = re.compile(r"^(?:STOP:\s*)?((?:Part of it went through: .{1,400}?; then )?.{0,200}?"
                          r"\b(?:refused (?:it|the next one)|answered with an error of its own|"
                          r"may or may not have done (?:it|the next one))\b.{0,400}?)\s*"
                          r"\(((?:[A-Za-z]+ )?(?:GET|PUT|POST|DELETE) \S{1,120}: HTTP (\d{3})|"
                          r"[A-Za-z]+ \S{1,120}: HTTP (\d{3})|HTTP (\d{3}))\)\s*\Z", re.S)


def act_said_parts(text):
    """(plain, exact error) of a cmd_act line (_ACT_SAID_RX), or None for any other text. A request the app didn't
    know (HTTP 404) with no words of its own says the likely reason: the item went since the page was read"""
    m = _ACT_SAID_RX.match(str(text or "").strip())
    if not m:
        return None
    plain = m.group(1).strip().rstrip(":;,")
    code = m.group(3) or m.group(4) or m.group(5)
    plain += "" if plain.endswith((".", "?", "!")) else "."
    if code == "404" and re.search(r"\brefused (?:it|the next one)\.\Z", plain):
        plain += " It may have been removed in the app since this page was read."
    return plain[:1].upper() + plain[1:] if plain.startswith("Part") else plain, m.group(2)


def said_parts(text, lib=None, app=None):
    """(plain, exact error) for a message that may be raw tool or Python output: cmd_act's refusals kept as they are
    (act_said_parts), arrtool's STOP / BLOCKED lines through stop_line_words, raw output through error_words (a lead
    in plain words kept in front), a sentence this code wrote as it is, with no exact error"""
    t = str(text or "").strip()
    p, d = split_said(t)
    if d:
        return p, d
    act = act_said_parts(t)
    if act:
        return act
    st = stop_line_words(t)
    if st:
        return st, re.sub(r"^STOP:\s*", "", t)
    m = _SAID_LEAD_RX.match(t)
    lead, rest = (m.group(1), m.group(2)) if m and not _ERR_RAWISH_RX.search(m.group(1)) else ("", t)
    if lead:
        st = stop_line_words(rest)
        if st:
            return f"{lead[:1].upper()}{lead[1:]}: {said_mid(st)}", re.sub(r"^STOP:\s*", "", rest)
        act = act_said_parts(rest)
        if act:
            return f"{lead[:1].upper()}{lead[1:]}: {said_mid(act[0])}", act[1]
    if not _SAID_RAW_RX.search(rest):
        return t, ""
    # a sentence that names several causes ("radarr refused the connection, sonarr refused its key") is said as it is:
    # one class for it would invent a single cause
    kinds = {error_words(x, app, lib).kind for x in re.split(r"[;,] (?=[A-Za-z][\w.-]{0,40} )", rest) if x.strip()}
    if len(kinds & set(ERROR_WORDS)) > 1:
        return t, ""
    ew = error_words(rest, app, lib)
    if not ew.detail or ew.kind in ("unknown", "said"):
        return t, ""                    # no class it knows: the line as it is, never a made-up cause
    plain = ew.said + (f" {ew.fix_text}" if ew.fix_text and ew.kind in ("bug", "unknown") else "")
    return (f"{lead[:1].upper()}{lead[1:]}: {said_mid(plain)}" if lead else plain), ew.detail


# arrtool's refusals (its STOP: and BLOCKED: lines) in the page's words. arrtool's lines stay as they are (tests and
# AGENTS.md rely on them); the page says them this way and keeps the line itself as the exact error
_STOP_LIB = r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})"
_STOP_PROTECT_RX = re.compile(r"^(?:[\w-]+: )?" + _STOP_LIB + r" is protected\b(.*)\Z", re.S)
_STOP_BLOCKED_RX = re.compile(r"^BLOCKED: (?:GET|PUT|POST|DELETE) \S+ on (protected instance )?" + _STOP_LIB +
                              r"(?:: (.*)| \(.*\))?\Z", re.S)
_STOP_RUNNING_RX = re.compile(r"^([a-z][a-z0-9-]{1,40}) is running now \(another run holds its lock\)")
_STOP_NOBLOCK_RX = re.compile(r'^no "?([a-z]+)"?(?:, "?[a-z]+"? or "?[a-z]+"?)? block\b')
_STOP_NOTLIB_RX = re.compile(r"^(?:[\w-]+: )?(?:instance )?" + _STOP_LIB +
                             r"(?:: not a library| is not) in the config\b")
_STOP_NEWER_RX = re.compile(r"^(\w+) (\S+) is newer than this tool was tested on \((\w+ \d+)\)")
# what a Read only library refuses, by the words of its refusal: (what it doesn't do there)
STOP_PROTECT_VERBS = (("import", "import downloads into"), ("add the title", "add titles to"),
                      ("renamed", "rename files in"), ("rename", "rename files in"), ("replaced", "replace files in"),
                      ("groups are never changed", "relabel files in"))


PAUSED_NOTHING_SENT = "All changes are paused (Settings → General). Nothing was sent."


def paused_words(text):
    """a report's words, with a gate's "Report only is on" said by the switch's name on the pages"""
    return str(text or "").replace(arrtool.REPORT_ONLY_WORDS, PAUSED_NOTHING_SENT.rstrip("."))


def stop_line_words(line):
    """one arrtool refusal line ("STOP: …" or the text after it) in the page's words, or None when it isn't one of
    the shapes the page knows (the caller then shows the line as it is)"""
    t = re.sub(r"^\s*(?:STOP:\s*)+", "", str(line or "")).strip()
    if not t:
        return None
    if t.endswith(arrtool.REPORT_ONLY_WORDS):          # every gate's own words: the page calls the switch Pause all changes
        return PAUSED_NOTHING_SENT
    m = _STOP_BLOCKED_RX.match(t)
    if m:
        lib, why = m.group(2), (m.group(3) or "").strip()
        if m.group(1):
            return stop_line_words(f"{lib} is protected")
        n = _STOP_NEWER_RX.match(why)
        if n:
            why = (f"it runs {n.group(1)} {n.group(2)}, newer than the {n.group(3)} Optimizearr was tested on, so it "
                   "changes nothing there yet")
        elif "is only read in this tool" in why:
            why = f"{why.split(' is only read', 1)[0]} is only read by Optimizearr: it is read, never changed"
        elif why.startswith("HolyArrs is not supported"):
            why = "it is HolyArrs, which Optimizearr only reads"
        elif "not one of the page's safe commands" in why:
            why = "that request isn't one the page may send there"
        return f"{lib}: {why.rstrip('.') or 'refused'}. Nothing was sent."
    m = _STOP_PROTECT_RX.match(t)
    if m:
        verb = next((v for w, v in STOP_PROTECT_VERBS if w in m.group(2)), "change anything in")
        return (f"{m.group(1)} is a Read only library, so Optimizearr doesn't {verb} it. Do it in Radarr or Sonarr "
                "itself, or change the library's type on Settings → Libraries.")
    m = _STOP_RUNNING_RX.match(t)
    if m:
        try:
            name = job_label(m.group(1))[0]
        except Exception:
            name = m.group(1)
        return f"{name} is already running. Try again when it has finished; nothing was sent."
    m = _STOP_NOBLOCK_RX.match(t)
    if m:
        app = ("A media server (Plex, Jellyfin or Emby)" if " or " in t.split("block", 1)[0]
               else _app_word(m.group(1)) or m.group(1).capitalize())
        return f"{app} isn't set up yet. Add it on Settings → Integrations."
    if re.search(r"--apply needs --understood\b", t):
        return "Tick the box on the confirm page first. Nothing was changed."
    m = _STOP_NOTLIB_RX.match(t)
    if m:
        return (f"{m.group(1)} isn't a library in the settings (any more). Reload the page; if it was renamed, use "
                "its new name.")
    if t.startswith("safe mode:"):
        return SAFE_MODE_REFUSAL
    return None


# title-info's own line for an id the arr doesn't have ("radarr: no movie with id 10 (GET /movie/10: HTTP 404)")
_GONE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): no (movie|series) with id \d{1,9}\b")


def stop_words(output, button=None, lib=None, rc=None, cmd=None, wrote=False):
    """the one place a failed arrtool run becomes page words -> a said_with message: its last STOP / BLOCKED line in
    the page's words (stop_line_words; error_words for raw output), else the exit code in words (exit_words). The
    line itself, or "{cmd}: exit code N", is the exact error. button: the lead ("Why not"); wrote: the run may have
    sent something (says "Nothing more was sent" only when it can't have)"""
    lines = [x.strip() for x in str(output or "").splitlines() if x.strip()]
    line = next((x for x in reversed(lines) if re.search(r"\bSTOP:|\bBLOCKED:|is running now \(another run", x)),
                None)
    lead = f"{button}: " if button else ""
    if line is None:
        rc_ = f"exit code {rc}" if rc is not None else "no exit code"
        what = exit_words(rc)
        tail = "" if wrote else " Nothing was changed."
        return said_with(f"{lead}{what[:1].upper() if not lead else what[:1]}{what[1:]}.{tail}",
                         f"{cmd}: {rc_}" if cmd else rc_)
    raw = arrtool.redact(re.sub(r"^.*?\bSTOP:\s*", "", line, count=1)).strip()[:ERR_DETAIL_MAX]
    gone = _GONE_RX.match(raw)
    if gone:
        # R01-9: the arr answered, it just has no such title: never "the URL Base is missing"
        plain, detail = (f"This {gone.group(2)} is no longer in {gone.group(1)} (removed or replaced since this link "
                         "was made). Find it by name instead.", raw)
    elif re.match(r"^not found / not reachable: ", raw):
        # R20-06: connect's line in the words Status and Apps use ("radarr took too long to answer: …"), each library
        # named, never "Not found / not reachable: it …"; the line itself stays the exact error
        ew = _stop_error_words(raw, lib=lib)
        plain, detail = (ew.said, ew.detail or raw) if ew is not None and ew.said else said_parts(raw, lib)
    elif arrtool.SAVE_REFUSED in raw:
        # the app answered and gave its reason, which often names the indexer's trouble ("Connection refused"): said as
        # it is, never read as the app itself not answering
        plain, detail = raw, ""
    else:
        plain, detail = said_parts(raw, lib)
    # a sentence keeps its case (a library's name too); after a lead its first ordinary word goes lower case
    return said_with(lead + (said_mid(plain) if lead else plain), detail)


def tool_garbled_words(cmd, button=None, wrote=False):
    """arrtool answered, but not with what the page reads (no JSON, the wrong record) -> a said_with message"""
    lead = f"{button}: " if button else ""
    return said_with(f"{lead}{'o' if lead else 'O'}ptimizearr got an answer it couldn't read from its own tool. "
                     f"{'Nothing more was sent' if wrote else 'Nothing was changed'}. Try again; if it repeats, "
                     "download the support bundle (Tasks and logs → About and support).", f"{cmd}: the output is not what the page reads")


def act_part_words(do, stdout):
    """1.2.10: a button's command that ended with "ok": false and its own message (some torrents changed, a file deleted but
    its search not sent, nothing moved back): that message, for the page. "" for any other answer"""
    try:
        res = json.loads((str(stdout or "").strip().splitlines() or [""])[-1])
    except ValueError:
        return ""
    said = res.get("message") if isinstance(res, dict) and res.get("ok") is False else None
    return said_with(said.strip(), f"{do}: not all of it was done") if isinstance(said, str) and said.strip() else ""


# Run plan and Apply, as a refusal names them ("Run plan is running: wait for it to finish")
PLAN_APPLY_WORDS = {"plan": "Run plan", "apply": "Apply"}
# a staged change can't be taken back, and the config can't be saved, while Apply puts those very changes live
APPLY_HOLDS_STAGED = ("Apply is running, and it is putting the staged changes live now. Nothing was taken off the list. "
                      "Wait for it to finish, then look at Changes")
APPLY_HOLDS_CONFIG = ("Apply is running, and it saves the same config file when it ends. Nothing was saved. Wait for it "
                      "to finish, then save again")


def import_refused_words(source):
    """an import whose file the tool couldn't read: which tool's file, and that nothing changed"""
    tool = getattr(arrtool, "IMPORT_LABEL", {}).get(source) or str(source)
    return f"The file couldn't be read as a {tool} settings file. Nothing was changed."


def busy_words(what, n=None):
    """a button refused because others like it are still running: nothing was sent"""
    if n:
        return f"{n} buttons are already running. Try again in a moment; nothing was sent for this one."
    return f"Another {what} is running. Try again in a moment; nothing was sent for this one."


ACT_WAIT_NAMES = {"releases": "Interactive Search", "episode-releases": "Interactive Search", "import": "Import",
                  "search": "Search now", "episode-search": "Search now", "grab": "Grab", "queue-grab": "Grab now",
                  "queue-look": "Check now",
                  "queue-bulk-preview": "Remove the flagged downloads", "queue-bulk": "Remove the flagged downloads",
                  "undo-preview": "Undo this run", "undo": "Undo this run",
                  "sweep-try-preview": "Try 10 titles", "ls-preview": "Preview now",
                  "search-undo-preview": "Undo this search run", "search-undo": "Undo this search run", "relabel-preview": "Relabel files",
                  "relabel": "Relabel files", "reslabel-preview": "Set the quality label",
                  "reslabel": "Set the quality label", "replabel-preview": "Let the upgrade search replace",
                  "remuxlabel-preview": "Fix the label", "remuxlabel": "Fix the label",
                  "legacygroup-preview": "Give the real group", "legacygroup": "Give the real group",
                  "replabel": "Let the upgrade search replace", "realow-preview": "Let the upgrade search replace",
                  "realow": "Let the upgrade search replace",
                  "queue-remove": "Remove", "monitor": "Monitor", "unmonitor": "Unmonitor",
                  "plex-fix-date": "Put the date added back", "ms-fix-date": "Put the date added back",
                  "prowlarr-retest": "Test the indexers", "arr-retest": "Test the indexers",
                  "indexer-suggested": "Set the suggested priorities", "replace-corrupt": "Replace file", "remove-fake": "Remove this fake",
                  "lidarr-edition": "Import this edition",
                  "quarantine": "Move to the quarantine", "quarantine-undo": "Move the files back",
                  "quarantine-expire": "Delete the files for good"}


def too_soon_words(name, last, title=None):
    """the "pressed too soon" flash names the button (and the title): "Skip 7 days for Edge of Tomorrow was
    sent at 00:34:00: wait 30 seconds before pressing it again." """
    t = str(title or "")[:120]
    return f"{name}{' for ' + t if t else ''} was sent at {last:%H:%M:%S}: wait {ACT_EVERY} seconds before pressing it again."


def act_job_words(f):
    """1.2.9 (X8-3): a slow button and its title, for the line that says its result: "Search now of Fake Movie, season 2\""""
    title = str(f.get("title") or "")[:120]
    if title and f.get("season") not in (None, ""):
        title += f", season {f['season']}"
    elif title and f.get("do") == "episode-search":
        title += ", one episode"
    name = act_wait_name(f) or str(f.get("label") or "").rstrip("…. ") or "The button you pressed"
    return f"{name} of {title}" if title else name


def act_job_worked(j):
    """whether a finished slow button (Service.act_jobs) did what it was pressed for. False says no more than that it ended
    with an error or did only a part: one that ran out of time may still have been done"""
    return not j.get("err") and not (isinstance(j.get("res"), dict) and j["res"].get("ok") is False)


ACT_NOT_DONE = "<b>ended with an error or only in part.</b> Look before you press it again."


def act_unseen_html(rows):
    """1.2.9 (X8-3): one line at the top of the next page: the results nobody has looked at yet, failures first"""
    if not rows:
        return ""
    says = [f"{_e(w)} {'is done.' if ok else ACT_NOT_DONE} <a href='{ACT_WAIT_PATH}?t={_e(k)}'>"
            f"{'See the result' if ok else 'See what happened'}</a>" for k, w, ok in rows[:3]]
    more = f" · {len(rows) - 3} more" if len(rows) > 3 else ""
    return (f"<p class='{'mut' if all(ok for _, _, ok in rows) else 'warn'}' id=act-unseen role=status>"
            f"{' · '.join(says)}{more}</p>")


def act_wait_name(f):
    """the action's name for the Working… heading and error lead: delete-file is two buttons, named by its `after`"""
    f = f if isinstance(f, dict) else {}
    if f.get("do") == "delete-file":
        return "Replace file" if f.get("after") == "search" else "Delete this copy"
    return ACT_WAIT_NAMES.get(f.get("do"))
# "Undo this run…" on Plex, Jellyfin/Emby, Leaving Soon and the Activity log (docs/write-gates.md, "Undo a media-server
# run"): owner-pressed only (never a schedule, Run now or webhook); the journal is named by its file name, which must be
# one the service lists in its own journals folder (never a path from the request); a dry run (`--undo J --page`)
# builds the confirm page; the danger confirm's tick box is checked here and by arrtool (`--understood`)
UNDO_POST = "/undo/run"
LABELS_JOURNAL_RX = re.compile(r"^(?:labels-\d{8}-\d{6}|sweep-repairs-\d{8})\.jsonl\Z")      # never labels-undo-…
SWEEP_QUALITY_JOURNAL_RX = re.compile(r"^sweep-quality-\d{8}\.jsonl\Z")
UNDO_FORM_MAX = 4096
UNDO_TIMEOUT = 900                 # seconds: an undo reads each item back from the media server before it writes
UNDO_UNDERSTOOD = arrtool.UNDO_UNDERSTOOD
# Undo → "Undo this search run…" (1.1.2, the owner's approval of 2026-12-21; docs/write-gates.md, "Undo this search
# run…"): the downloads one upgrade-search run started that are still in Radarr/Sonarr's queue. A GET of the route
# runs arrtool's dry run (undo-search-run --journal NAME, only reads) for the red confirm; its POST with the tick box
# runs undo-search-run --apply --understood with the ids the confirm listed (at most SEARCH_UNDO_MAX, arrtool checks
# it too). The journal is a name SWEEP_RUN_JOURNAL_RX allows that the service finds in its own journals folder, never
# a path. Owner-pressed only: never in JS_POSTS, RUN_NOW, a schedule or a webhook
SEARCH_UNDO_PATH = "/undo/search-run"
SEARCH_UNDO_MAX = arrtool.SEARCH_UNDO_MAX
SEARCH_UNDO_FORM_MAX = 16384       # bytes: 25 ids (library|download id|files or queue, percent-encoded) and the rest
SEARCH_UNDO_TIMEOUT = 600          # seconds: it reads each library's grab history, its queue and the torrent clients
SEARCH_UNDO_UNDERSTOOD = ("I read the list: these downloads leave the queue now, and a torrent marked so leaves the "
                          "download client with its files. None of this can be undone here")
# Queue → "Remove the N flagged downloads…" (docs/write-gates.md, "Queue removal: the page's bulk button"): owner-pressed
# only (never a schedule, Run now or webhook), a danger confirm listing each download from a fresh read-only run
# (queue-clean --preview), a tick box the service and arrtool both check, at most QUEUE_BULK_MAX per confirm (arrtool
# enforces it too), and only the ids the confirm listed, each re-checked by arrtool right before its removal
QUEUE_BULK_POST = "/queue/remove-flagged"
QUEUE_BULK_MAX = arrtool.QUEUE_BULK_MAX
QUEUE_BULK_FORM_MAX = 16384        # bytes: 25 ids (library|download id|category, percent-encoded) and the rest
QUEUE_BULK_TIMEOUT = 600           # seconds: a queue-clean run reads every library's queue and the download clients
QUEUE_BULK_UNDERSTOOD = ("I understand these downloads leave the queue now: torrents not kept seeding lose their files "
                         "in the download client, and none of this can be undone here")
# Queue and Strikes → "Check now" (1.2.6, F3-4): queue-clean --look, its arguments fixed here. It reads the queues and
# renews the report: no removal, no search, no strike. Its own address, never RUN_NOW (that job may remove)
QUEUE_LOOK_POST = "/queue/look"
QUEUE_LOOK_EVERY = 120             # seconds between two presses
QUEUE_LOOK_BUSY = "A check is running now. This page shows it when it is done."
# To fix → "Release group stored wrong" → Relabel… (docs/write-gates.md, "Relabel files from To fix"): owner-pressed
# only (never a schedule, Run now or webhook); the row is named by its To fix id, mapped back to (library, stored,
# found) from the group-audit report the service read (never from the request text); a dry run (`relabel-files
# --page`) builds the danger confirm; its tick box is checked here and by arrtool (`--understood`); at most
# RELABEL_MAX files a confirm (arrtool caps it too); journaled first (labels-*.jsonl), undone with undo-labels
RELABEL_POST = "/relabel/run"
# TRaSH → "I disagree on purpose" / Un-acknowledge: a staged config edit (Changes: plan → Apply) of
# trash_watch.acknowledged; the key comes from the trash-watch report or the config, never from free text
TRASH_ACK_POST = "/changes/ack"
TRASH_ACK_RX = re.compile(r"^(?:[a-z][a-z0-9_]{0,30}:)?[a-z0-9][a-z0-9._+ -]{0,59}\Z")   # kind:group, or a group
RELABEL_FORM_MAX = 4096
RELABEL_SHOWN_RX = re.compile(r"[1-9]\d{0,9}(?:\.[1-9]\d{0,9})*\Z")     # 1.2.8: the file ids the confirm page listed
RELABEL_NOT_SHOWN = ("this press didn't come from the confirm page's list: nothing was changed. Press the button again for a "
                     "fresh list.")
RELABEL_TIMEOUT = 900              # seconds: a Sonarr library is read series by series
RELABEL_MAX = arrtool.RELABEL_MAX
RELABEL_UNDERSTOOD = arrtool.RELABEL_UNDERSTOOD
# To fix → 4K HDR → Set to 1080p… (docs/write-gates.md, "Set the quality label from To fix"): owner-pressed only
# (never a schedule, Run now or webhook); the rows are named by their To fix ids (one, or the ticked ones), mapped back
# to (library, file, label, frame) from the 4K HDR report the service read (never from the request text); repair-
# quality's library rule; a dry run (`fix-resolution-label --page`) builds the confirm, whose tick box is checked here
# and by arrtool (`--understood`); at most RESLABEL_MAX files a press (arrtool refuses more); journaled first
# (res-label-*.jsonl), undone with Undo this run… on Activity log → Undo (the journal-undo gate, UNDO_POST:
# fix-resolution-label --undo JOURNAL --page, its dry run, then --apply --understood) or that command
RESLABEL_POST = "/fix/res-label"
RESLABEL_MAX = arrtool.RESLABEL_MAX
RESLABEL_UNDERSTOOD = arrtool.RESLABEL_UNDERSTOOD


FILES_SHOWN_GONE = ("None of the files the confirm page listed can still be changed as listed: nothing was changed. Press the "
                    "button again for a fresh list.")


def files_listed(argv, rows):
    """1.2.8 (confirms-3): the --file values of a dry run's argv that its rows list, for the confirm page's hidden fields"""
    have = {(str(x.get("library")), str(x.get("file"))) for x in rows}
    return [a[7:] for a in argv if a.startswith("--file=") and tuple(a[7:].split(":")[:2]) in have]


def files_shown(vals, rx, most):
    """1.2.8 (confirms-3): the confirm page's hidden file fields -> the set; ValueError when there is none, too many, or one that
    arrtool's own pattern refuses"""
    vals = [str(v) for v in vals or []]
    if not vals or len(vals) > most or not all(rx.match(v) for v in vals):
        raise ValueError("this press didn't come from the confirm page's list: nothing was changed. Press the button again for a "
                         "fresh list.")
    return set(vals)


def one_file_words(words, n):
    """a confirm's tick box words ("… of these files"), singular for one file (M14: "this file"); the box itself is
    the same and the server checks it the same way"""
    if _int(n) != 1:
        return words
    return (words.replace("these files", "this file").replace("and rename them", "and rename it")
            .replace("replaces them", "replaces it"))


def reslabel_check_words(n):
    """the Set to 1080p… confirm's tick box words, singular for one file"""
    return one_file_words(RESLABEL_UNDERSTOOD, n)


# To fix → Encodes Radarr/Sonarr holds as Remux → Fix the label… (docs/write-gates.md, "Fix a Remux label from To fix"):
# owner-pressed only; the rows are named by their To fix ids, mapped back to (library, file, quality to set) from the
# audit's mismatches report the service read; repair-quality's library rule; a dry run (`repair-quality --page`) builds
# the confirm, whose tick box is checked here and by arrtool (`--understood`); at most REMUX_LABEL_MAX files a press;
# journaled first (quality-*.jsonl), undone with Undo this run… (repair-quality --undo JOURNAL --page)
REMUX_POST = "/fix/remux-label"
REMUX_LABEL_MAX = arrtool.REMUX_LABEL_MAX
REMUX_LABEL_UNDERSTOOD = arrtool.REMUX_LABEL_UNDERSTOOD
REMUX_LABEL_TIMEOUT = 900
# To fix → Legacy files with a known group (1.3.0; docs/write-gates.md, "Give legacy files their real release group"):
# owner-pressed only (never a schedule, Run now or webhook); the rows are named by their To fix ids, mapped back to
# (library, list, file) from the legacy-groups report the service read (never from the request text); one library and
# one list a press; a dry run (`legacy-relabel --page`) builds the confirm, red for files that score lower
# afterwards; its tick boxes are checked here and by arrtool (`--understood`, `--checked` after a library's first
# title); at most LEGACYGROUP_MAX files a press; journaled first (legacy-group-*.jsonl)
LEGACYGROUP_POST = "/fix/legacy-group"
LEGACYGROUP_MAX = arrtool.LEGACY_RELABEL_MAX
LEGACYGROUP_UNDERSTOOD = arrtool.LEGACY_RELABEL_UNDERSTOOD
LEGACYGROUP_CHECKED = arrtool.LEGACY_RELABEL_CHECKED
LEGACYGROUP_TIMEOUT = 2700         # seconds: arrtool starts no new title after 15 minutes, and one title may take a while
LEGACY_FIX_MAX = 200               # a library's rows on each of the two legacy lists (a press takes no more)
LEGACY_GROUP_FIX = ("Press Give the real group… to put the true group in Radarr/Sonarr and in the file name. It lists each file "
                    "and asks first. The gain is a true name: the score rarely goes up. You can also leave these files as they are.")
LEGACY_RISK_FIX = ("Safest: leave these files as they are. With its real group each scores lower. One under the score where "
                   "upgrades stop can be replaced afterwards. Give the real group… lists the ticked files and asks first.")
LEGACY_UNKNOWN_FIX = "Nothing to do now. Press Run now on Tasks later: it asks for the score again."
LEGACY_CLUE_WORDS = {
    "scene": "Found in the release name stored with the file.", "original": "Found in the file's original path.",
    "import": "Found in the import of this file.", "grab": "Found in the grab this file was imported from.",
    "rename": "Found in an earlier name of this file."}
LEGACYGROUP_FILE_RX = re.compile(r"[^\s:]{1,100}:[1-9]\d{0,9}\Z")
LEGACYGROUP_JOURNAL_RX = re.compile(r"^legacy-group-\d{8}-\d{6}\.jsonl\Z")     # never legacy-group-undo-…
RESLABEL_FORM_MAX = 96 * 1024      # bytes: the ticked row ids of a section (each at most 600 characters)
RESLABEL_ALL = (1080, 720, 480)    # the sizes Set all N to 1080p… offers (name=all), as reslabel_rows works them out
RESLABEL_TIMEOUT = 900             # seconds: up to RESLABEL_MAX files, each read again before its write
# To fix → Audio language and Files far smaller than usual → Let the upgrade search replace… (docs/write-gates.md, "Give files a
# low score from To fix"): owner-pressed only (never a schedule, Run now or webhook); the rows are named by their To
# fix ids (one, or the ticked ones), mapped back to (library, file, legacy label, reason) from the import check's and
# group-audit's reports the service read (never from the request text); a Radarr/Sonarr library in the config, not read only, not add-on; a dry run
# (`relabel-replace --page`) builds the amber confirm, whose tick box is checked here and by arrtool (`--understood`);
# at most REPLABEL_MAX files a press (arrtool refuses more); journaled first (replace-label-*.jsonl), undone with Undo
# this run… on Activity log → Undo (the journal-undo gate: relabel-replace --undo JOURNAL --page, then --apply
# --understood) or that command
REPLABEL_POST = "/fix/replace-label"
REPLABEL_MAX = arrtool.REPLABEL_MAX
REPLABEL_UNDERSTOOD = arrtool.REPLABEL_UNDERSTOOD
REPLABEL_FORM_MAX = 96 * 1024    # bytes: the ticked row ids of a section (each at most 600 characters)
REPLABEL_TIMEOUT = 900           # seconds: up to REPLABEL_MAX files, each read again before its write
# To fix → Dubbed / Foreign-language titles with no subtitle → Let the upgrade search replace… for files with a REAL
# release group (1.0.8, backlog 3, 4; docs/write-gates.md, "Give a file with a real release group a low score"): its
# own gate beside REPLABEL_POST (which stays legacy labels only). Owner-pressed only; the rows are named by their To
# fix ids, mapped back to (library, file, reason, stored group) from the subtitle check's report the service read
# (never from the request text); a Radarr/Sonarr library in the config, not read only, not add-on; a dry run
# (`relabel-real --page`) builds the red confirm, whose tick box is checked here and by arrtool (`--understood`); off
# until the owner's writer switch sub_audit.low_score_real_groups (checked here and by arrtool); at most REALLOW_MAX
# files a press; journaled first (replace-real-*.jsonl), undone with Undo this run… (relabel-real --undo)
REALLOW_POST = "/fix/replace-real"
REALLOW_MAX = arrtool.REALLOW_MAX
REALLOW_UNDERSTOOD = arrtool.REALLOW_UNDERSTOOD
REALLOW_FORM_MAX = 96 * 1024     # bytes: the ticked row ids (a section's bulk bar: up to BULK_HIDE_MAX, each at most
                                 # 400 characters) and the confirm's file list (at most REALLOW_MAX entries)
REALLOW_TIMEOUT = 900            # seconds: up to REALLOW_MAX files, each read again before its write


def low_score_check(words, n, held):
    """1.1.3 (LOOK-1): the tick box of a Let the upgrade search replace… confirm whose dry run says a guard still holds
    held of its n files: it never promises a replacement those files won't get. words: arrtool's own sentence"""
    words, end = one_file_words(words, n), ", so the upgrade search replaces "
    if not held or end not in words:
        return words
    head = words.partition(end)[0]
    if held >= n:
        return head + (". The upgrade search still holds it" if n == 1 else ". The upgrade search still holds them")
    return head + f"{end}the {plural(n - held, 'file')} it doesn't hold"


def realow_check(n):
    """the red confirm's tick box with the count (REALLOW_UNDERSTOOD's words): "… give these 3 files the low …" """
    if n == 1:
        return "I checked the list and the warnings: give this file the low score, so the upgrade search replaces it"
    return REALLOW_UNDERSTOOD.replace("give these files", f"give these {_int(n)} files")


# the labels the tool sets on purpose (arrtool.tool_set_label: data/tiers.json legacy_labels.legacyreplace; a test
# keeps the two the same): never a "Release group stored wrong" row, never a Relabel… target
TOOL_LABELS = ("LEGACYREPLACE",)
# 1.1.3 (PROB-2): the journals that say which files a press gave (or an Undo took off) that label, read by label_marks
LABEL_JOURNAL_RX = re.compile(r"^replace-(?:real|label)-(?:undo-)?\d{8}-\d{6}\.jsonl\Z")
LABEL_JOURNALS_READ = 40


class _CfgModel:
    """the page's config as arrtool.Model's library questions read it (inst, protected, rename_ok): so a rule such
    as quality_repair_writable is decided by arrtool's own code, never a copy of it"""
    inst = arrtool.Model.inst
    protected = arrtool.Model.protected
    rename_ok = arrtool.Model.rename_ok

    def __init__(self, cfg):
        cfg = cfg if isinstance(cfg, dict) else {}
        self.c = dict(cfg, instances=cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {})
# Leaving Soon → "Why is it in, or not?": a read-only GET that runs `leaving-soon --title T --only LIB` (no --apply)
LS_WHY_TITLE_RX = re.compile(r"^[^\x00-\x1f\x7f]{1,120}\Z")
REPORTS = {"queue": "queue-clean.json", "upgrades": "upgrades.json", "import-check": "import-check.json",
           "trash": "trash-watch.json", "fleet": "fleet.json", "search": "search-report.json", "hdr": "hdr-audit.json",
           "group-audit": "group-audit.json", "dict": "dict-watch.json", "mismatches": "mismatches.json",
           "groups": "groups-report.json", "scorecard": "scorecard.json", "plex": "plex-check.json",
           "subs": "sub-audit.json", "requests": "requests-audit.json", "usenet": "usenet-audit.json",
           "storage": "storage-audit.json", "watch": "watch-audit.json", "blocklist": "blocklist-report.json",
           "torrents": "torrent-audit.json", "integrity": "integrity-scan.json",
           "templates": "profile-templates.json", "language": "language-list.json",
           "library-ids": arrtool.LIBRARY_IDS}
# a job that runs past this is killed and alerts (service.jobs.<name>.timeout_min overrides); a stuck arr used to
# hold the scheduler for hours
JOB_TIMEOUT_MIN = {"fleet": 30, "queue-clean": 30, "trash-watch": 30, "dict-watch": 15, "drift": 60, "import-check": 60,
                   "plex-addedat": 20, "plex-snapshot": 30, "leaving-soon": 30, "apply": 120, "page-write": 120, "sub-audit": 60, "storage-audit": 120,
                   "media-addedat": 20, "media-snapshot": 30, "torrent-audit": 60, "integrity-scan": 120,
                   "profile-templates": 15}
JOB_TIMEOUT_DEFAULT = 180
SIMULATE_LIMIT_MIN = 20       # the Estimate's own arrtool run (1.1.2): about 35 s cold on 45k files; stopped past this
# detect-deletions, off until the owner turns it on. It sends only the arr's own
# RefreshMovie / RefreshSeries (the safe command) for titles that lost files since its last run, at most
# detect_deletions.max_per_run (20) a run; Run now is allowed once it is on. It never deletes anything.
# hygiene-audit, read-only (tags nothing uses, what each import list added and how
# much of it was watched). Weekly, off until the owner turns it on; Run now works.
DEFAULTS["jobs"]["hygiene-audit"] = {"enabled": False, "at": "07:45", "weekday": "sun"}
JOB_ARGS["hygiene-audit"] = ["hygiene-audit"]
JOB_ORDER.append("hygiene-audit")
RUN_NOW += ("hygiene-audit",)
DEFAULTS["jobs"]["detect-deletions"] = {"enabled": False, "every_hours": 6}
JOB_ARGS["detect-deletions"] = ["detect-deletions", "--refresh"]
JOB_ORDER.append("detect-deletions")
RUN_NOW += ("detect-deletions",)
# 1.1.6: Run now of these needs a login, also with No login on this network: a backup takes a place in the backups kept,
# and detect-deletions sends Radarr and Sonarr a Refresh. Every other RUN_NOW job only reads
RUN_NOW_LOGIN = ("backup", "detect-deletions")
CONFIG_HELD_WRITERS += ("detect-deletions",)
JOB_TIMEOUT_MIN["detect-deletions"] = 20
# mover-pause (qbit_writes.mover_pause), off until the owner turns it on here AND in the config: the one
# scheduled qBittorrent write. Every 15 minutes it checks whether the Unraid mover starts within lead_minutes (then it
# stops the seeding torrents on the cache) or is done (then it starts exactly those again). Never Run now, a webhook
# or Turn on and run now.
DEFAULTS["jobs"]["mover-pause"] = {"enabled": False, "every_hours": 0.25}
JOB_ARGS["mover-pause"] = ["mover-pause", "--apply"]
JOB_ORDER.append("mover-pause")
CONFIG_HELD_WRITERS += ("mover-pause",)
JOB_TIMEOUT_MIN["mover-pause"] = 10
# qbit-tag: the scheduled Tag by tracker (adds missing tracker-host tags in qBittorrent, never removes one), off until the
# owner turns it on. It only reports until service.jobs.qbit-tag.apply is true AND qbit_writes.enabled is true
# (qbit_tag_apply_hold); held while the config can't be read. Never Run now, a webhook or Turn on and run now.
DEFAULTS["jobs"]["qbit-tag"] = {"enabled": False, "apply": False, "every_hours": 6}
JOB_ARGS["qbit-tag"] = ["qbit-tag"]
JOB_ORDER.append("qbit-tag")
CONFIG_HELD_WRITERS += ("qbit-tag",)
JOB_TIMEOUT_MIN["qbit-tag"] = 10
# qbit-signals: tags dead, not-hardlinked and tracker-error torrents (tags only, never removes one); qbit-category:
# moves finished torrents to the category an owner's rule names. Both off, and report-only until their apply is true
# AND qbit_writes.enabled (and, for qbit-category, qbit_writes.category_moves.enabled). Never Run now, a webhook or
# Turn on and run now.
DEFAULTS["jobs"]["qbit-signals"] = {"enabled": False, "apply": False, "every_hours": 6}
JOB_ARGS["qbit-signals"] = ["qbit-signals"]
JOB_ORDER.append("qbit-signals")
CONFIG_HELD_WRITERS += ("qbit-signals",)
JOB_TIMEOUT_MIN["qbit-signals"] = 15
DEFAULTS["jobs"]["qbit-category"] = {"enabled": False, "apply": False, "every_hours": 1}
JOB_ARGS["qbit-category"] = ["qbit-category"]
JOB_ORDER.append("qbit-category")
CONFIG_HELD_WRITERS += ("qbit-category",)
JOB_TIMEOUT_MIN["qbit-category"] = 15
# space-pause (qbit_writes.space_pause): a scheduled qBittorrent write like mover-pause. Every 15 minutes: below the
# free-space floor it stops the torrents downloading now, above the resume level it starts exactly those again. Off
# until the owner turns it on here AND in the config. Never Run now, a webhook or Turn on and run now.
DEFAULTS["jobs"]["space-pause"] = {"enabled": False, "every_hours": 0.25}
JOB_ARGS["space-pause"] = ["space-pause", "--apply"]
JOB_ORDER.append("space-pause")
CONFIG_HELD_WRITERS += ("space-pause",)
JOB_TIMEOUT_MIN["space-pause"] = 10
# indexer-retest (1.2.2): asks Radarr or Sonarr to test a library's indexers again (POST /indexer/testall, nothing else)
# when their failures hold up the upgrade search and Prowlarr is ready. Off, and report-only until its apply is true
# (indexer_retest_apply_hold). Never Run now, a webhook or Turn on and run now; held while the config can't be read.
DEFAULTS["jobs"]["indexer-retest"] = {"enabled": False, "apply": False, "every_hours": 0.25}
JOB_ARGS["indexer-retest"] = ["indexer-retest"]
JOB_ORDER.append("indexer-retest")
CONFIG_HELD_WRITERS += ("indexer-retest",)
JOB_TIMEOUT_MIN["indexer-retest"] = 30
REPORTS["indexer-retest"] = arrtool.INDEXER_RETEST_REPORT
APPLY_JOBS = ("queue-clean", "qbit-tag", "qbit-signals", "qbit-category", "indexer-retest")   # the jobs that take service.jobs.<name>.apply
REPORTS["detect"] = arrtool.DETECT_DELETIONS_REPORT
REPORTS["hygiene"] = arrtool.HYGIENE_REPORT
# arr-settings, read-only: a nightly snapshot of each arr's settings (no secret kept) and what changed since the last
# run. On by default like fleet: it only reads.
DEFAULTS["jobs"]["arr-settings"] = {"at": "04:50"}
JOB_ARGS["arr-settings"] = ["arr-settings"]
JOB_ORDER.append("arr-settings")
RUN_NOW += ("arr-settings",)
CATCH_UP_JOBS = CATCH_UP_JOBS | {"arr-settings"}
REPORTS["arr-settings"] = arrtool.ARR_SETTINGS_REPORT
# lidarr-report, read-only: each Lidarr's quality profiles, size limits, Wanted totals and artists per profile, for the
# Apps page. Weekly, off until the owner turns it on; Run now works. It changes nothing in Lidarr.
DEFAULTS["jobs"]["lidarr-report"] = {"enabled": False, "at": "07:50", "weekday": "sun"}
JOB_ARGS["lidarr-report"] = ["lidarr-report"]
JOB_ORDER.append("lidarr-report")
RUN_NOW += ("lidarr-report",)
JOB_TIMEOUT_MIN["lidarr-report"] = 15
REPORTS["lidarr"] = arrtool.LIDARR_REPORT
# keep-fixed (1.0.7): Keep it fixed. It only reads (its dry run, shown beside each switch on Settings → Rules → Keep it
# fixed) until the owner turns a switch on there, each with its red danger confirm; then the service adds --apply
# (keep_fixed_apply_hold) and it applies that switch's fix to what is newly wrong, capped a run. date_fix_libraries is
# the service's own config change, made after each run (Service.keep_fixed_date_fix). Never Run now, a webhook or Turn
# on and run now; held while the config can't be read.
DEFAULTS["jobs"]["keep-fixed"] = {"at": "04:20"}
JOB_ARGS["keep-fixed"] = ["keep-fixed"]
JOB_ORDER.append("keep-fixed")
CONFIG_HELD_WRITERS += ("keep-fixed",)
JOB_TIMEOUT_MIN["keep-fixed"] = 60
# early-fakes (1.3.0): fake episodes, before the import and after it. It reads; it removes a proven one from the queue only
# while queue cleaning removes, and an imported one only with queue_clean.remove_imported_fakes (early_fakes_args). Sonarr's
# Grab webhook makes it look WEBHOOK_LOOKS seconds later. Never Run now or Turn on and run now; held while the config can't be read.
DEFAULTS["jobs"]["early-fakes"] = {"every_hours": 0.5}
JOB_ARGS["early-fakes"] = ["early-fakes"]
JOB_ORDER.append("early-fakes")
CONFIG_HELD_WRITERS += ("early-fakes",)
JOB_TIMEOUT_MIN["early-fakes"] = 20
REPORTS["early-fakes"] = arrtool.EARLY_FAKES_REPORT
# legacy-groups (1.3.0), read-only: the real release group of files with a legacy label or none, for To fix. Off: it runs
# when the owner presses Run now, and goes on where it stopped at the next press. The change it leads to is a gate of its
# own (LEGACYGROUP_POST), never a job
DEFAULTS["jobs"]["legacy-groups"] = {"enabled": False, "at": "08:30", "weekday": "sun"}
JOB_ARGS["legacy-groups"] = ["legacy-groups"]
JOB_ORDER.append("legacy-groups")
RUN_NOW += ("legacy-groups",)
PRESS_ONLY_JOBS = frozenset({"legacy-groups"})     # only reads, and Run now takes it while its schedule is off
JOB_TIMEOUT_MIN["legacy-groups"] = 60
REPORTS["legacy-groups"] = arrtool.LEGACY_GROUPS_REPORT
# load-report, blocklist-report and removal-regret, read-only (GETs, and queue-clean's own journals): each library's RSS
# load and whether it is idle (Indexers), the arrs' blocklists by reason and removals queue cleaning may regret
# (Queue). Weekly. Off by default for a config that doesn't name them (an existing one keeps what it has); 1.0.7: a new
# config (the example the first start writes) turns them on, as they only read. Run now works. Nothing is changed or
# unblocked by them.
for _n, _at in (("load-report", "07:55"), ("blocklist-report", "08:00"), ("removal-regret", "08:05")):
    DEFAULTS["jobs"][_n] = {"enabled": False, "at": _at, "weekday": "sun"}
    JOB_ARGS[_n] = [_n]
    JOB_ORDER.append(_n)
    RUN_NOW += (_n,)
    JOB_TIMEOUT_MIN[_n] = 30
REPORTS["load"] = "load-report.json"
REPORTS["regret"] = "removal-regret.json"
LOG_MAX = 5 * 1024 * 1024
LOG_KEEP = 3
ALERT_EVERY = 20 * 3600               # once a day, with room: a daily check that ends a little earlier than the day before is a new day
APPLY_SWEEP_WAIT = 5 * 60      # an Apply waits this long for the upgrade search to pause, then applies nothing (1.1.3)
SWEEP_STOPS_FOR_APPLY = "ending its batch for an Apply"
# the search's reason after a start on a damaged service.json (1.1.4): whether the owner had stopped it is lost
SWEEP_STATE_LOST = "Optimizearr's saved state was damaged. Resumes after the next nightly config check passes"
GUARD_WAIT_ALERT = 12 * 3600
ROOM_WAIT_ALERT = 48 * 3600    # a search limit, quiet hours or room for a costly title: a day is normal, two are not
VERIFY_SWEEP_WAIT = 15 * 60    # the config check waits this long for it, then the search is ended (1.1.4)
# why the search is held while the last passing config check is for another version, rank data or config (arrtool's own words)
CHECK_STALE_BLOCK = "STOP: verify passed for a different tool/data/config. Run plan/apply/verify first."
CHECK_STALE_HOLD = ("removals paused: the settings or Optimizearr itself changed since the config check passed. They start "
                    "again once it passes")
PAGE_WRITE_WHAT = {"restore": "Restore", "rename-plan": "Preview the renames", "rename-format": "Set the naming format",
                   "rename-pilot": "Pilot rename", "rename-batch": "Batch rename"}
RESTORE_PREVIEW_MAX = 200_000                  # characters of a Restore…'s dry run its confirm page shows
RESTORE_CUT = "[too long to show here: run the printed command on Undo an apply to read the rest]"
# an Apply, restore or rename a restart cut off (C1-3): its exit code in the saved result, its alert and its words
CUT_RC = 137
PAGE_WRITE_CUT = "restore or rename cut off"
CUT_WAITING = "Optimizearr restarted before it began, so nothing was changed. Press the button again"
CUT_APPLY = "cut off: Optimizearr stopped during the Apply, so some changes may be made and others not"
CUT_COPYING = ("Optimizearr stopped while the settings files were being saved. Radarr and Sonarr have the changes; the "
               "settings may still be the old ones. Run plan again")
UPDATE_PLAN_TRIES = 2          # how often the update's own plan may begin: a kill in the middle of it gives it one more
SWEEP_PLAN_FIRST = "the plan after the update runs first (it only reads)"      # why the upgrade search waits for it
# the upgrade search's waits that need nothing from the owner (its state words, SWEEP_STATE_WORDS): gray on the pages
SWEEP_NORMAL_WAITS = ("between runs", "quiet hours", "limit reached", "weekly limit", "making room", "people watching", "plan first")
UPDATE_PLAN_NEAR = 300         # that plan waits for the re-checks due this soon, not for one an import set for later
UPDATE_PLAN_HOLD = 3600        # the upgrade search waits for that plan at most this long after the update
STOPPED_RCS = (-15, -9, 143, 137)      # a job the service's own stop ended: the runner's -15, or arrtool's own 143
QUEUE_FIRST_JOBS = ("mover-pause", "space-pause", "early-fakes")      # queued before the waiting reports: their minutes count
SHUTDOWN_WAIT = 60
IDLE_WAIT = 20                 # seconds between two looks of the main loop when no job can start (loop_wait)
# a report's own words for a library that didn't answer (arrtool.not_read_words, need_an_answer), and how long after it
# the check runs once more: an app that restarts at night is back by then
NOT_READ_RX = re.compile(r"\b\d+ librar(?:y|ies) not read \(|\bno library answered \(")
NOT_READ_AGAIN = datetime.timedelta(minutes=10)
# the config check holds the upgrade search, so one that only failed because an app was away runs again after each of
# these minutes, then waits for the Apps check to find the app back, or for its own schedule (Service._verify_away)
VERIFY_AWAY_AGAIN = (10, 20, 40, 80)
SIDE_RETRY = datetime.timedelta(hours=1)        # a tick side task (digest, weekly report...) that failed: try again
CLOCK_BACK_SLACK = datetime.timedelta(minutes=5)  # the clock read this much earlier than the last tick: it went back
GUARDS_TTL = 60          # seconds the status page reuses a guard reading
GUARDS_SIDEBAR_MAX_S = 600      # the sidebar and header use a safety-check reading this young, never a new one
HEALTH_TICK_MAX = 300    # /healthz fails when the scheduler hasn't ticked for this long (and no job explains it)

class _Redactor:
    """SECRET_RX.sub(_, text) is arrtool.log_words(text): one redactor for every log, summary and alert"""
    @staticmethod
    def sub(_repl, text):
        return arrtool.log_words(text)


SECRET_RX = _Redactor()
# style-src 'self': the stylesheet is one cached file (/ui/site.<hash>.css). 'unsafe-inline' stays for the style=
# attributes (icon masks, bar widths) and the one CSS-only reveal; there is still no script source of any kind
CSP = ("default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self'; font-src 'self'; form-action 'self'; "
       "base-uri 'none'; frame-ancestors 'none'")
# 1.1.0: a page that loads the page script (script_html: its one module tag, nothing inline) gets this one instead.
# script-src 'self' only: no 'unsafe-inline', 'unsafe-eval', nonce, hash or host, so no inline <script>, no on*=
# attribute and no eval can run. connect-src 'self': fetch only to this page's own address. Trusted Types 'none':
# where the browser enforces it, innerHTML and the other HTML-from-a-string sinks throw. Every other page (a confirm,
# the login, the setup code, a secret shown once, any page with a password box) keeps CSP above: no script at all
CSP_SCRIPT = ("default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; "
              "img-src 'self'; font-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; "
              "object-src 'none'; require-trusted-types-for 'script'; trusted-types 'none'")
GZIP_MIN = 1024          # a response smaller than this is sent as it is
GZIP_TYPES = ("text/", "application/json", "image/svg+xml")


SERVICE_KEYS = frozenset({"port", "jobs", "allowed_hosts", "exec_prefix", "retention", "bind", "token_for",
                          "trusted_proxy", "ui_theme", "url_base", "update_check", "secure_cookies",
                          "fetch_metadata_gate", "confirm_dialog", "lookup_worker"})   # the "service" block (config/schema reads it too)
# service.fetch_metadata_gate: what a confirmed POST that a browser says no person pressed gets (fetch_metadata_unpressed).
# "report" (the default until the three-browser check): a line in the service log, the POST goes on as today.
# "enforce": refused with a 403. A request with no Fetch Metadata at all (plain HTTP on the LAN, curl) is never touched
FETCH_GATE_MODES = ("report", "enforce")
FETCH_META_HEADERS = ("Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-User", "Sec-Fetch-Dest")
# the form fields that make a POST the final, confirmed one: the confirm page's hidden confirmed=1 and the danger tick
# box's understood=1 (no page form sends --confirm-deletes: Apply refuses such a plan and names the CLI command)
CONFIRM_FIELDS = ("confirmed", "understood")
# bytes of a form the gate reads ahead of its handler: the largest form any confirmed POST takes (the To fix bulk bar's);
# a longer body is treated as confirmed (its handler refuses it as too large anyway)
FETCH_PEEK_MAX = 128 * 1024
_FETCH_VALUE_RX = re.compile(r"[^A-Za-z0-9?_.-]")


def fetch_metadata_unpressed(headers):
    """why a POST isn't a person's press, from the Fetch Metadata the browser sent ("" when it is one). The browser
    sets these headers and page script can't: a form a person submits by a click or a key press is Sec-Fetch-Mode
    navigate with Sec-Fetch-User ?1; a fetch() is cors or same-origin, and a script's form.submit() has no ?1.
    None: no Fetch Metadata at all (plain HTTP on the LAN, curl, an older browser), so nothing to judge"""
    got = {h: headers.get(h) for h in FETCH_META_HEADERS}
    if all(v is None for v in got.values()):
        return None
    word = lambda v: "none" if v is None else _FETCH_VALUE_RX.sub("", v)[:24] or "blank"  # noqa: E731  safe to log
    why = []
    if got["Sec-Fetch-Site"] is not None and got["Sec-Fetch-Site"] != "same-origin":
        why.append(f"Sec-Fetch-Site {word(got['Sec-Fetch-Site'])}")
    if got["Sec-Fetch-Mode"] != "navigate":
        why.append(f"Sec-Fetch-Mode {word(got['Sec-Fetch-Mode'])}")
    if got["Sec-Fetch-User"] != "?1":
        why.append(f"Sec-Fetch-User {word(got['Sec-Fetch-User'])}")
    return ", ".join(why)


# the header page script puts on every request it sends (ui/js/lib/net.mjs SCRIPT_HEADER). A custom header makes a
# request from another site a CORS preflight this page never answers, and tells _script_gate that script sent it
SCRIPT_HEADER = "X-Optimizearr-Fetch"


def script_sent(headers):
    """why a request was sent by script, not by a person's link or form ("" when it wasn't): the page script's own
    header, or a browser's Fetch Metadata saying it isn't a navigation (fetch() is cors or same-origin; a form or a
    link is navigate). With neither (plain HTTP on the LAN without the header, curl) there is nothing to judge"""
    why = []
    if headers.get(SCRIPT_HEADER) is not None:
        why.append(SCRIPT_HEADER)
    mode = headers.get("Sec-Fetch-Mode")
    if mode is not None and mode != "navigate":
        why.append(f"Sec-Fetch-Mode {_FETCH_VALUE_RX.sub('', mode)[:24] or 'blank'}")
    return ", ".join(why)


def confirmed_form(body):
    """the POSTed form (bytes) is a final, confirmed one: it carries confirmed=1 or understood=1"""
    pairs = urllib.parse.parse_qsl(body.decode("utf-8", "replace"))
    return any(k in CONFIRM_FIELDS and v == "1" for k, v in pairs)


# 1.1.0 (the owner's decision 2): the big confirms (Apply, a Settings save with its danger tick, Remove a saved key,
# the viewer token and password, a webhook's rotate and remove) go through only with the single-use token their
# confirm page carries, so confirmed=1 alone (a logged-in script) can't write in one step. Kept in memory only: never
# written to a file, a log, the journal or a flash. Bound to the login it was made for, the route and the exact
# fields the page confirms; good once, for CONFIRM_TOKEN_TTL seconds
CONFIRM_TOKEN_FIELD = "ctok"
CONFIRM_TOKEN_TTL = 600
CONFIRM_TOKEN_KEEP = 512             # the most kept at once (the oldest goes first); a page asks for one per confirm
CONFIRM_TOKEN_RX = re.compile(r"[A-Za-z0-9_-]{32}\Z")
VIEWER_TYPED = ("new", "again")     # Viewer password's boxes, typed on its confirm page (never in the token's fields)
CONFIRM_PAGE_FIRST = ("open its confirm page first: send this form without confirmed=1 and with Accept: text/html, "
                      "then send that page's form back. Nothing was changed")
CONFIRM_TOKEN_REFUSAL = ("refused: this needs its confirm page first (its form is good once, for 10 minutes). "
                         "Nothing was changed.\n")


def confirm_fields_digest(fields, typed=()):
    """what a confirm token is bound to: the form's fields and values, less confirmed, the danger tick, the token
    itself, the boxes typed on the confirm page (typed) and empty ones (a blank field and none read the same)"""
    items = sorted((str(k), str(v)) for k, v in (fields or {}).items()
                   if k not in CONFIRM_FIELDS and k != CONFIRM_TOKEN_FIELD and k not in typed and str(v) != "")
    return hashlib.sha256(json.dumps(items).encode("utf-8", "replace")).hexdigest()


class ConfirmTokens:
    """the confirm pages' single-use tokens, in memory (a restart forgets them: the page's button makes a new one)"""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.tokens = {}                 # token -> (session, route, fields digest, expires)

    def issue(self, session, route, fields, typed=()):
        tok = secrets.token_urlsafe(24)
        now = self.clock()
        with self.lock:
            for k in [k for k, v in self.tokens.items() if v[3] <= now]:
                del self.tokens[k]
            while len(self.tokens) >= CONFIRM_TOKEN_KEEP:
                del self.tokens[next(iter(self.tokens))]
            self.tokens[tok] = (session, route, confirm_fields_digest(fields, typed), now + CONFIRM_TOKEN_TTL)
        return tok

    def take(self, tok, session, route, fields, typed=()):
        """True only for a token issued to this session for this route and these fields, not yet used or expired.
        A token shown here is used up whatever the answer: a wrong one never gets a second try"""
        if not isinstance(tok, str) or not CONFIRM_TOKEN_RX.match(tok):
            return False
        with self.lock:
            rec = self.tokens.pop(tok, None)
        if not rec:
            return False
        s, r, d, exp = rec
        return (self.clock() < exp and r == route and hmac.compare_digest(s, session)
                and hmac.compare_digest(d, confirm_fields_digest(fields, typed)))


# 1.1.3 (U5-02): a double click on a confirm's button sends its form twice, and the browser shows the second answer
PRESS_WAIT = 15                      # seconds the second press waits for the first one's answer
PRESS_AGAIN = 5                      # seconds after a refusal the same form still counts as the same press


class FirstPress:
    """what a confirmed form with a single-use token answered at its first press, so the same form sent again by the
    same login goes to the same result page instead of a refusal. It never runs anything and lets nothing through: a
    press it doesn't know goes on to its handler, where the token, the limits and every check run as before. In memory
    only, under a keyed digest: never the form, its token or the login itself"""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.salt = secrets.token_bytes(32)
        self.seen = collections.OrderedDict()        # key -> {"done": Event, "to": Location or None, "at", "keep"}

    def press(self, session, route, body, keep=None):
        """-> (this press's record, None) for the first press, (None, the first one's record) for the same again. keep:
        for a form with no token (1.2.9, X8-1): seconds after its answer the same form still is the same click"""
        key = hmac.new(self.salt, b"\0".join((session.encode(), route.encode(), body)), hashlib.sha256).digest()
        now = self.clock()
        with self.lock:
            for k in [k for k, r in self.seen.items() if r["at"] is not None and now - r["at"] > r["keep"]]:
                del self.seen[k]
            got = self.seen.get(key)
            if got is not None:
                return None, got
            while len(self.seen) >= CONFIRM_TOKEN_KEEP:
                self.seen.popitem(last=False)
            # its token is good for one press, so the same form is the same press for as long as the page was good
            rec = self.seen[key] = {"done": threading.Event(), "to": None, "at": None, "keep": keep or CONFIRM_TOKEN_TTL,
                                    "again": PRESS_AGAIN if keep is None else 0}
            return rec, None

    def drop(self, rec):
        """forget a press: the same form is a new one"""
        with self.lock:
            for k in [k for k, r in self.seen.items() if r is rec]:
                del self.seen[k]

    def land(self, rec, to):
        """the first press answered: `to` is the page it sent the browser to (None: a page of its own, never kept)"""
        with self.lock:
            if rec["at"] is None:
                rec["to"], rec["at"] = to, self.clock()
                if to is None:
                    rec["keep"] = 0
                elif "error=" in to:
                    rec["keep"] = rec["again"]       # refused: pressed later it is a new try, not the same click
        rec["done"].set()


# GET /api/what-if (the owner's decision 10): one running per login session, and WHATIF_PER_MINUTE a minute; past it
# a 429 with a small JSON body. The Ranks page's live preview sends one at a time, at most every 2.5 s, so it never
# meets the limit (ui/js/lib/power-whatif.mjs)
WHATIF_PER_MINUTE = 30
WHATIF_BUSY = "busy: one What if at a time, and about 30 a minute. Try again in a moment"
# 1.1.3 (N-01): What if runs as an arrtool process of its own (it held every page for its seconds): at most
# WHATIF_AT_ONCE of them for the whole page, a request waits WHATIF_WAIT_S for its turn, a run is stopped after
# WHATIF_LIMIT_S
WHATIF_AT_ONCE = 1
WHATIF_WAIT_S = 30
WHATIF_LIMIT_S = 120


class WhatIfBusy(RuntimeError):
    """another What if ran for all of WHATIF_WAIT_S: nothing was worked out"""


class SessionLimit:
    """at most one running and `per_minute` started in any 60 seconds, for each session (in memory)"""

    def __init__(self, per_minute, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self.lock = threading.Lock()
        self.running, self.started = set(), {}

    def enter(self, session):
        """True: go on (call leave(session) when done); False: too many"""
        now = self.clock()
        with self.lock:
            for k in [k for k, v in self.started.items() if not v or v[-1] <= now - 60]:
                if k not in self.running:
                    del self.started[k]
            got = [t for t in self.started.get(session, ()) if t > now - 60]
            if session in self.running or len(got) >= self.per_minute:
                return False
            self.running.add(session)
            self.started[session] = got + [now]
            return True

    def leave(self, session):
        with self.lock:
            self.running.discard(session)


URL_BASE_RX = re.compile(r"(?:/[A-Za-z0-9._~-]{1,64}){0,4}\Z")
# an attribute (or a CSS attribute selector, which picks the nav icons by href) that names one of the page's paths
_REBASE_ATTR = re.compile(r"""((?:\s|\[)(?:href|action|src|formaction)=)(['"]?)/(?![/\\])""")
_REBASE_URL = re.compile(r"""(url\()(['"]?)/(?![/\\])""")


def rebase_html(body, base):
    """a page's own links (href, action, src, CSS url()) under service.url_base; other text is left alone"""
    if not base:
        return body
    return _REBASE_URL.sub(lambda m: f"{m.group(1)}{m.group(2)}{base}/",
                           _REBASE_ATTR.sub(lambda m: f"{m.group(1)}{m.group(2)}{base}/", body))


def rebase_location(v, base):
    """a redirect to one of the page's own paths, under service.url_base"""
    return base + v if base and isinstance(v, str) and v.startswith("/") and not v.startswith(("//", "/\\")) else v


def service_config(cfg):
    """the instance config's optional "service" block merged over the defaults. A value of the wrong type (null, a
    list) is a ValueError like any other bad value: the service keeps its old settings instead of crashing"""
    try:
        return _service_config(cfg)
    except (TypeError, AttributeError, KeyError) as e:
        raise ValueError(f"service: a value has the wrong type ({e})") from None


def _service_config(cfg):
    if not isinstance(cfg, dict):
        raise ValueError(f"the config must be a JSON object, not {type(cfg).__name__}")
    out = copy.deepcopy(DEFAULTS)
    sv = cfg.get("service") or {}
    bad = set(sv) - SERVICE_KEYS - {k for k in sv if k.startswith("_")}
    if bad:
        raise ValueError(f"service: unknown key(s) {sorted(bad)}")
    if "port" in sv:
        out["port"] = int(sv["port"])
    # the page's colors: dark (the default), light, or auto (follow the browser's light/dark setting)
    out["ui_theme"] = sv.get("ui_theme", "dark")
    if out["ui_theme"] not in UI_THEMES:
        raise ValueError('service.ui_theme must be "dark", "light" or "auto"')
    # the address the page listens on, and what the optional OPTIMIZEARR_TOKEN protects
    out["bind"] = sv.get("bind", "0.0.0.0")
    try:
        ipaddress.IPv4Address(out["bind"])             # the page's server is IPv4 only: "::" would fail at its start
    except (TypeError, ValueError):
        raise ValueError("service.bind must be an IPv4 address such as 0.0.0.0 (all) or 127.0.0.1")
    # what a login (the page password or OPTIMIZEARR_TOKEN) protects: every page ("all", the default), or only the
    # actions ("post": the pages stay readable by anyone who can reach them). /healthz is always open.
    out["token_for"] = sv.get("token_for", "all")
    if out["token_for"] not in ("post", "all"):
        raise ValueError('service.token_for must be "all" (every page) or "post" (actions only)')
    # the login cookie gets the Secure flag: true behind a TLS reverse proxy. A trusted_proxy that says https sets it
    # too; X-Forwarded-Proto from anyone else is ignored
    out["secure_cookies"] = sv.get("secure_cookies", False)
    if not isinstance(out["secure_cookies"], bool):
        raise ValueError("service.secure_cookies must be true or false")
    out["fetch_metadata_gate"] = sv.get("fetch_metadata_gate", "report")
    if out["fetch_metadata_gate"] not in FETCH_GATE_MODES:
        raise ValueError('service.fetch_metadata_gate must be "report" (log a confirm no person pressed) or "enforce" '
                         '(refuse it)')
    # 1.1.0: open an /act button's confirm in a dialog on the page (HTTPS and localhost only). A page setting, not a
    # writer switch: the confirm, its checks and its button are the same page either way. Off until it is checked in
    # Chrome, Firefox and Safari
    out["confirm_dialog"] = sv.get("confirm_dialog", False)
    if not isinstance(out["confirm_dialog"], bool):
        raise ValueError("service.confirm_dialog must be true or false")
    # the dialog's confirm is a same-origin frame that script on the parent page could reach: only _press_gate's
    # enforce mode refuses a confirm no person pressed, so the dialog is never on in report mode
    if out["confirm_dialog"] and out["fetch_metadata_gate"] != "enforce":
        raise ValueError('service.confirm_dialog needs service.fetch_metadata_gate "enforce": the confirm box on the '
                         'page is allowed only when a confirm no person pressed is refused')
    # 1.1.2: the page's lookups go to one long-lived read-only arrtool process (LookupWorker); false: each lookup is an
    # arrtool run of its own, as before. Not a writer switch: the worker only reads
    out["lookup_worker"] = sv.get("lookup_worker", True)
    if not isinstance(out["lookup_worker"], bool):
        raise ValueError("service.lookup_worker must be true or false")
    out["trusted_proxy"] = trusted_proxy_config(sv.get("trusted_proxy"))
    # a reverse proxy that serves the page under a path (https://host/optimizearr/), as the arrs' URL Base: the
    # proxy passes the path on unchanged; the page strips it from requests and adds it to its links
    out["url_base"] = sv.get("url_base", "")
    if not isinstance(out["url_base"], str) or not URL_BASE_RX.match(out["url_base"]):
        raise ValueError('service.url_base must be "" or a path such as "/optimizearr" (letters, digits, . _ ~ -; '
                         'no trailing slash)')
    # off by default: the page's only call to the internet, a daily GET of this project's latest release on GitHub
    out["update_check"] = sv.get("update_check", False)
    if not isinstance(out["update_check"], bool):
        raise ValueError("service.update_check must be true or false")
    hosts = sv.get("allowed_hosts") or []
    if not isinstance(hosts, list) or not all(isinstance(h, str) and h.strip() for h in hosts):
        raise ValueError("service.allowed_hosts must be a list of host names")
    out["allowed_hosts"] = [h.strip().lower().rstrip(".") for h in hosts]
    ret = sv.get("retention", {})
    if ret is False:
        out["retention"] = None
    else:
        if not isinstance(ret, dict) or set(ret) - set(RETENTION_DEFAULT) - {k for k in ret if k.startswith("_")}:
            raise ValueError(f"service.retention: false, or a block with {', '.join(sorted(RETENTION_DEFAULT))}")
        out["retention"] = dict(RETENTION_DEFAULT, **{k: v for k, v in ret.items() if not k.startswith("_")})
        for k, v in out["retention"].items():
            # journals keep the qBittorrent (14 days) and quarantine (30 days) Undo buttons: never fewer days than that
            least = {"backups_keep": 1, "journals_days": 30}.get(k, 7)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < least:
                raise ValueError(f"service.retention.{k} must be a number (days at least 7, journals_days at least 30 "
                                 "(Undo reads them), backups at least 1)")
    if "exec_prefix" in sv:
        if not isinstance(sv["exec_prefix"], str) or not re.match(r"^[A-Za-z0-9 _.:/@=-]*\Z", sv["exec_prefix"]):
            raise ValueError("service.exec_prefix must be a plain command prefix such as 'docker exec optimizearr'")
        out["exec_prefix"] = sv["exec_prefix"].strip()
    for name, spec in (sv.get("jobs") or {}).items():
        if name.startswith("_"):
            continue
        if name not in out["jobs"]:
            raise ValueError(f"service.jobs: unknown job '{name}' (known: {', '.join(sorted(out['jobs']))})")
        spec = dict(spec or {})
        if "at" in spec or "every_hours" in spec or spec.get("cron"):   # your timing replaces the default one
            out["jobs"][name].pop("at", None)
            out["jobs"][name].pop("every_hours", None)
            if "weekday" not in spec:
                out["jobs"][name].pop("weekday", None)
        out["jobs"][name].update(spec)
    for name, spec in out["jobs"].items():
        if "at" in spec:
            if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d\Z", str(spec["at"])):
                raise ValueError(f"service.jobs.{name}.at must be HH:MM")
        if "weekday" in spec and (str(spec["weekday"]).lower()[:3] not in WEEKDAYS or "at" not in spec):
            raise ValueError(f"service.jobs.{name}.weekday must be mon..sun, with an \"at\" time")
        if "every_hours" in spec and not float(spec["every_hours"]) > 0:
            raise ValueError(f"service.jobs.{name}.every_hours must be > 0")
        if "cron" in spec and spec["cron"] is not None:
            if name == "sweep":
                raise ValueError("service.jobs.sweep.cron: the upgrade search runs continuously, with no cron line")
            try:
                cron_parse(spec["cron"])
            except ValueError as e:
                raise ValueError(f"service.jobs.{name}.cron: {e}") from None
        if "timeout_min" in spec:
            t = spec["timeout_min"]
            if isinstance(t, bool) or not isinstance(t, (int, float)) or not t > 0:
                raise ValueError(f"service.jobs.{name}.timeout_min must be a number of minutes > 0")
        if "per_night" in spec and (name != "posters" or not _poster_night_ok(spec["per_night"])):
            raise ValueError(f"service.jobs.{name}.per_night: only posters takes it, a whole number from 1 to "
                             f"{arrtool.POSTER_RUN_CAP}")
        if "apply" in spec and (name not in APPLY_JOBS or not isinstance(spec["apply"], bool)):
            raise ValueError(f"service.jobs.{name}.apply: only {', '.join(APPLY_JOBS)} take it, as true or false")
    return out


def _poster_night_ok(v):
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= arrtool.POSTER_RUN_CAP


# ForwardAuth (Authentik, Authelia): headers a proxy must never be allowed to name as the user header
TP_HEADER_DENY = {"host", "cookie", "authorization", "x-optimizearr-token", "origin", "referer", "content-length",
                  "content-type", "transfer-encoding", "connection", "sec-fetch-site", "accept", "user-agent",
                  "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded", "x-real-ip",
                  "cf-connecting-ip"}
TP_MIN_PREFIX = {4: 8, 6: 16}         # a CIDR wider than /8 (IPv4) or /16 (IPv6) is refused: that is "everyone"


def trusted_proxy_config(tp):
    """service.trusted_proxy -> None (off, the default) or {"nets": [ip_network], "header": name}. Fails closed: any
    doubt about the block stops the config instead of trusting more than was meant."""
    if tp in (None, False):
        return None
    if not isinstance(tp, dict):
        raise ValueError('service.trusted_proxy must be {"cidrs": ["172.18.0.5/32"], "header": "Remote-User"}')
    bad = set(tp) - {"cidrs", "header"} - {k for k in tp if k.startswith("_")}
    if bad:
        raise ValueError(f"service.trusted_proxy: unknown key(s) {sorted(bad)}")
    cidrs, header = tp.get("cidrs"), tp.get("header")
    if not isinstance(cidrs, list) or not cidrs or not all(isinstance(c, str) for c in cidrs):
        raise ValueError('service.trusted_proxy.cidrs must list the reverse proxy\'s address(es), e.g. ["172.18.0.5/32"]')
    nets = []
    for c in cidrs:
        try:
            net = ipaddress.ip_network(c.strip(), strict=False)
        except ValueError:
            raise ValueError(f"service.trusted_proxy.cidrs: {c!r} is not an address or CIDR") from None
        if net.prefixlen < TP_MIN_PREFIX[net.version]:
            raise ValueError(f"service.trusted_proxy.cidrs: {c} is too wide; list the proxy's own address or its "
                             f"Docker network (/{TP_MIN_PREFIX[net.version]} or narrower)")
        nets.append(net)
    wide = [str(n) for n in nets if n.prefixlen < n.max_prefixlen]
    if "header" in tp and header is None:      # said on purpose: the proxy's X-Forwarded-For / -Proto only, no login
        return {"nets": nets, "header": None, "wide": wide}
    if not isinstance(header, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,63}", header.strip()) or \
            header.strip().lower() in TP_HEADER_DENY:
        raise ValueError("service.trusted_proxy.header must be the header your proxy sets to the user name, such as "
                         "Remote-User or X-authentik-username (or null: no ForwardAuth, only the proxy's "
                         "X-Forwarded-For and X-Forwarded-Proto are trusted)")
    return {"nets": nets, "header": header.strip(), "wide": wide}


def peer_in(addr, nets):
    """the TCP peer address (client_address[0]) is inside one of nets; an IPv4-mapped IPv6 peer counts as IPv4"""
    try:
        ip = ipaddress.ip_address(str(addr or "").split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return any(ip.version == n.version and ip in n for n in nets or ())


WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


# 1.0.7: an advanced cron line per job (service.jobs.<job>.cron, five fields: minute hour day-of-month month
# day-of-week; numbers, *, a-b ranges, lists and /steps; Sunday is 0 or 7). It replaces "at" and "every_hours".
CRON_FIELDS = (("minute", 0, 59), ("hour", 0, 23), ("day of the month", 1, 31), ("month", 1, 12),
               ("day of the week", 0, 7))
CRON_RX = re.compile(r"^[0-9*/,-]{1,60}(?: [0-9*/,-]{1,60}){4}\Z")
CRON_PART_RX = re.compile(r"^(\*|\d{1,2}(?:-\d{1,2})?)(?:/(\d{1,2}))?\Z")


def cron_parse(line):
    """'*/15 * * * *' -> (minutes, hours, days, months, weekdays, day_star, weekday_star) as sets; ValueError in
    words for anything else"""
    line = re.sub(r"\s+", " ", str(line or "").strip())
    if not CRON_RX.match(line):
        raise ValueError("a cron line is five fields: minute hour day-of-month month day-of-week, e.g. */15 * * * *")
    out = []
    for part, (what, lo, hi) in zip(line.split(" "), CRON_FIELDS):
        vals = set()
        for item in part.split(","):
            m = CRON_PART_RX.match(item)
            if not m:
                raise ValueError(f"cron: the {what} field ({part}) isn't a number, *, a range a-b, a list or a /step")
            step = int(m.group(2)) if m.group(2) else 1
            if m.group(1) == "*":
                a, b = lo, hi
            elif "-" in m.group(1):
                a, b = (int(x) for x in m.group(1).split("-"))
            else:
                a = b = int(m.group(1))
                if m.group(2):
                    b = hi                       # 5/10: from 5, every 10
            if not (lo <= a <= b <= hi) or step < 1:
                raise ValueError(f"cron: the {what} field ({part}) must stay within {lo}-{hi}")
            vals.update(range(a, b + 1, step))
        out.append(vals)
    dow = {0 if d == 7 else d for d in out[4]}
    parts = line.split(" ")
    return out[0], out[1], out[2], out[3], dow, parts[2] == "*", parts[4] == "*"


def cron_next(line, now):
    """the first minute after now that the cron line names (naive local time), or None within four years"""
    mins, hours, days, months, dows, dstar, wstar = cron_parse(line)
    t0 = now.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
    day = t0.replace(hour=0, minute=0)
    for _ in range(4 * 366 + 1):
        if day.month in months:
            wd = (day.weekday() + 1) % 7                       # cron counts Sunday as 0
            dm, wm = day.day in days, wd in dows
            ok = (dm and wm) if (dstar or wstar) else (dm or wm)   # both restricted: either one (cron's rule)
            if ok:
                for h in sorted(hours):
                    for m in sorted(mins):
                        t = day.replace(hour=h, minute=m)
                        if t >= t0:
                            return t
        day += datetime.timedelta(days=1)
    return None


def cron_words(line):
    return f"cron {re.sub(chr(92) + 's+', ' ', str(line).strip())}"


def clocks_changed_back(prev, now):
    """did local time go back from prev to now only because the clocks changed for winter? now is then the second time
    this hour comes (fold, which the system's clock sets), and the step is no bigger than the change itself"""
    if not now.fold or prev.fold:
        return False
    first, second = now.replace(fold=0).astimezone().utcoffset(), now.astimezone().utcoffset()
    return prev - now <= first - second


def job_by_the_clock(spec):
    """does the job run at a time of day ("at", or a cron line that names hours), not every so many minutes or hours?"""
    f = arrtool.cron_fields(str(spec.get("cron")).strip()) if spec.get("cron") else None
    return len(f[1]) < 24 if f else "at" in spec


WEEKLY_ABOUT = datetime.timedelta(days=3)       # the weekly report is about the week this long before it is due


CRON_BACK_DAYS = 32                 # how far back a cron line's last due time is looked for: a monthly one is found


def cron_missed_before(line, now):
    """1.3.0 (C12-3): the due time before a cron line's last one, or None: a job whose last run is older missed a whole
    run, which is what "older than twice its schedule" says of the others (job_overdue)"""
    f = arrtool.cron_fields(str(line or "").strip())
    last = arrtool.cron_prev(f, now, CRON_BACK_DAYS) if f else None
    return arrtool.cron_prev(f, last - datetime.timedelta(minutes=1), CRON_BACK_DAYS) if last else None


def next_run(spec, now, last=None, catch_up=False, first=None):
    """when a job runs next (naive local datetimes, TZ applies), or None if it is off.
    "at": "HH:MM" -> the next time the clock shows HH:MM after now. With catch_up (the service starting, for the
    read-only jobs in CATCH_UP_JOBS): now, once, when the last run is older than the latest time it was due (the
    container was down then, as for a nightly backup or an update). A job that never ran counts from first, this
    install's first start, so one missed every week since then runs too; a "cron" line's too (1.3.0). "every_hours": N -> N hours after the last run,
    or now if it never ran (or is overdue). A last run stamped in the future (the clock was wrong, then corrected)
    counts as now, so the job waits N hours, not until that date."""
    if not spec or spec.get("enabled") is False:
        return None
    if spec.get("cron"):
        try:
            cand = cron_next(spec["cron"], now)
        except ValueError:
            return None
        last = first if last is None else last
        prev = arrtool.cron_prev(arrtool.cron_fields(spec["cron"].strip()), now, CRON_BACK_DAYS) if catch_up and last is not None else None
        return now if prev is not None and last < prev else cand
    if "at" in spec:
        h, m = (int(x) for x in str(spec["at"]).split(":"))
        cand = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand <= now:
            cand += datetime.timedelta(days=1)
        if spec.get("weekday"):                      # "weekday": "sun" -> that day of the week only
            want = WEEKDAYS.index(str(spec["weekday"]).lower()[:3])
            cand += datetime.timedelta(days=(want - cand.weekday()) % 7)
        last = first if last is None else last
        if catch_up and last is not None:
            prev = cand - datetime.timedelta(days=7 if spec.get("weekday") else 1)     # the latest time it was due
            if last < prev <= now:
                return now
        return cand
    if "every_hours" in spec:
        if last is None:
            return now
        last = min(last, now)
        return max(now, last + datetime.timedelta(hours=float(spec["every_hours"])))
    return None


def host_allowed(host_header, names):
    """DNS rebinding guard. A page on any site can point its own host name at this server's LAN address and then
    read the status page as same-origin. So the Host header must be an IP literal (a rebinding page can't make the
    browser send one) or a name the owner listed. -> bool"""
    # a Host is a name or an IP, an optional port: "evil@127.0.0.1" or "127.0.0.1/x" is not one (urlsplit took them)
    if not host_header or not re.fullmatch(r"[A-Za-z0-9.\-]+(:\d{1,5})?|\[[0-9A-Fa-f:.]+\](:\d{1,5})?",
                                           host_header.strip()):
        return False
    try:
        h = urllib.parse.urlsplit("//" + host_header.strip()).hostname
    except ValueError:
        return False
    if not h:
        return False
    h = h.lower().rstrip(".")
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return h in names


def iso(dt):
    return dt.isoformat(timespec="seconds") if dt else None


UPDATE_URL = "https://api.github.com/repos/brahhhndon/optimizearr/releases/latest"
RELEASES_PAGE = "https://github.com/brahhhndon/optimizearr/releases"
UPDATE_EVERY = datetime.timedelta(hours=24)
UPDATE_FETCH = urllib.request.urlopen          # tests replace it
VERSION_TAG_RX = re.compile(r"v?\d{1,4}\.\d{1,4}\.\d{1,4}\Z")


def version_tuple(v):
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)\Z", str(v or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def update_html(enabled, info):
    """About's "Updates" row: off, never checked, a failed check, up to date, or a newer release (a link)"""
    if not enabled:
        return ("Not checked. Turn on <a href='/settings?tab=general'>Settings → General → Look for a new release "
                "once a day</a>: one request to api.github.com for the latest release. Nothing about your server is "
                "sent.")
    if not info:
        return "On: the first check runs within a minute."
    when = when_text(info.get("at"))
    if info.get("error"):
        return (f"<span class=warn>Couldn't reach GitHub {when} ({_e(info['error'])}): it tries again tomorrow.</span> "
                + ext_link(RELEASES_PAGE, "Releases"))
    new, cur = version_tuple(info.get("latest")), version_tuple(arrtool.VERSION)
    if new and cur and new > cur:
        return (f"<b class=warn>v{_e(info['latest'])} is out</b> (this is v{_e(arrtool.VERSION)}): "
                f"{ext_link(info.get('url') or RELEASES_PAGE, 'what changed')}. "
                f"Checked {when}.")
    return f"<span class=ok>Up to date</span> (latest v{_e(info.get('latest'))}, checked {when})."


def _retest_rows(rep):
    """the indexer-retest report's libraries, only the shapes the page reads: [(name, row)]"""
    libs = rep.get("libraries") if isinstance(rep, dict) else None
    return sorted((str(n), r) for n, r in libs.items() if isinstance(r, dict)) if isinstance(libs, dict) else []


def indexer_retest_result_words(last, now=None):
    """a library's last automatic indexer test: "tested again at 14:05: 3 passed, 1 still failing" ("" without one)"""
    at = local_dt(last.get("at")) if isinstance(last, dict) else None
    if not at or not last.get("words"):
        return ""
    day = "" if at.date() == (local_dt(iso(now)) if now else datetime.datetime.now()).date() else f"{at:%b} {at.day}, "
    return f"tested again at {day}{at:%H:%M}: {str(last['words'])[:200]}"


def indexer_retest_lines(rep, now=None):
    """Status' lines on the automatic indexer test, from the last 24 hours: each library it holds back from a test while
    failing indexers hold up its search, with why, and each library tested, with its result"""
    out, day = [], datetime.timedelta(days=1)
    seen = local_dt(rep.get("at")) if isinstance(rep, dict) else None
    fresh = seen and (local_dt(iso(now)) if now else datetime.datetime.now()) - seen < day
    for n, r in _retest_rows(rep):
        if fresh and r.get("state") == "held" and isinstance(r.get("off"), list) and r["off"] and isinstance(r.get("words"), str):
            out.append(f"{n}: not tested again: {paused_words(r['words'])[:240]}")
        last = r.get("last") if isinstance(r.get("last"), dict) else {}
        at, w = local_dt(last.get("at")), indexer_retest_result_words(last, now)
        if w and ((local_dt(iso(now)) if now else datetime.datetime.now()) - at).total_seconds() < 86400:
            out.append(f"{n}: {w}")
    return out


def parse_iso(s):
    """a stored time as a local naive datetime, or None. Takes what a hand edit or another tool may leave: a trailing
    Z, an offset (turned into local time, so it compares with this clock), or a number (Unix seconds)."""
    try:
        if isinstance(s, (int, float)) and not isinstance(s, bool):
            return datetime.datetime.fromtimestamp(s)
        if not s or not isinstance(s, str):
            return None
        t = s.strip()
        if t[-1:] in ("Z", "z"):
            t = t[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(t)
        # a zone-less one: read in the zone it was written in (the container's TZ may have changed since)
        return dt.astimezone().replace(tzinfo=None) if dt.tzinfo is not None else \
            arrtool.zone_local(dt) if ":" in t else dt
    except (TypeError, ValueError, OverflowError, OSError):
        return None


TMP_LEFTOVER_RX = re.compile(r".+\.tmp(\d+)\Z")


def remove_tmp_leftovers(dirs):
    """remove the <file>.tmp<pid> files an atomic write leaves behind when its process is killed mid-write (they
    pile up: one per kill). Only in these folders and one level under them, only that name shape, and never one
    whose process is still alive (a CLI run beside the service). -> the paths removed"""
    gone = []
    seen = set()
    for top in dirs:
        try:
            subs = [top] + [os.path.join(top, d) for d in os.listdir(top) if os.path.isdir(os.path.join(top, d))
                            and not os.path.islink(os.path.join(top, d))]
        except OSError:
            continue
        for d in subs:
            if d in seen:
                continue
            seen.add(d)
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for f in names:
                m = TMP_LEFTOVER_RX.match(f)
                path = os.path.join(d, f)
                if not m or os.path.islink(path) or not os.path.isfile(path):
                    continue
                pid = int(m.group(1))
                try:
                    if pid > 0:
                        os.kill(pid, 0)
                        continue                      # alive: its write is still going on
                except ProcessLookupError:
                    pass
                except OSError:
                    continue                          # alive, someone else's (EPERM): leave it
                try:
                    os.remove(path)
                    gone.append(path)
                except OSError:
                    pass
    return gone


def fsync_dir(path):
    """flush the folder that holds path, so a rename into it survives a power cut (best effort)"""
    try:
        fd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def prune_ignored(ignored, now):
    """To fix's ignored items without the ones whose time is up (they'd stay in service.json for good)"""
    out = {}
    for k, v in (ignored.items() if isinstance(ignored, dict) else ()):
        if v == "forever":
            out[k] = v
        else:
            t = parse_iso(v) if isinstance(v, str) else None
            if t is not None and t > now:
                out[k] = v
    return out


# ================================================================= alert levels and targets
LEVEL_RANK = {"digest": 0, "low": 1, "resolved": 1, "high": 2}
ALERT_LEVELS = {"verify failed": "high", "queue clean safety stop": "high", "config unreadable": "high",
                "config refused": "high",
                "sweep stopped on an error": "high", "fleet problems": "high", "disk running out": "high",
                "drift found": "digest", "drift not checked": "digest", "state not writable": "high", "service error": "high",
                "state file damaged": "high",
                "mover pause: torrents still stopped": "high", "space pause: torrents still stopped": "high",
                "apply from the page failed": "high", "restore or rename cut off": "high"}
# 1.2.7 (U8-3): a library that doesn't answer is one problem, whatever fails because of it (Service._app_down)
APP_DOWN_ALERT = "app not answering"
APP_DOWN_JOBS = 6                        # the jobs its words name: with a whole night's list the end was cut off
ALERT_LEVELS[APP_DOWN_ALERT] = "high"
# 1.1.9: the disk alert when it is only about disks nearly full by their free space. One alert and one problem ("disk
# running out"), but a push under its own name, so it can be muted apart. The ":" makes notify.levels' and a mute of
# "disk running out" cover it too
DISK_ALERT, DISK_LOW_ALERT = "disk running out", "disk running out: nearly full"
# 1.2.7 (M5-1): the low notice in its place while regular clean-ups keep a disk steady (disk_steady). The same rule for ":"
DISK_STEADY_ALERT = "disk running out: steady"
REPORT_ONLY_ALERT = "report only until"          # 1.3.0 (I5-6): the day the owner asked to be reminded on
OVERLAY_NOTE_MAX = 100                            # 1.3.0 (M2-6): the reason kept with a Keep, Efficient or style choice
DISK_STEADY_DAYS = 30               # said again for a library after this long
DISK_CLEAR = 1.25                   # an open forecast alert ends at this many times notify.disk_days, not at the limit itself
DISK_TOLD_DAYS = 7                  # a library pushed this lately is no news when it comes back into the open alert
DISK_URGENT_DAYS = 7                # ...except with fewer days left than this, or clearly worse (disk_worse)
RESOLVED_BY_CHECK = {k for k, v in ALERT_LEVELS.items() if v == "high"}   # a check resolves each of these


def resolvable(key):
    """an alert whose check passes again later (a problem it opens gets resolved); other kinds are events"""
    return key in RESOLVED_BY_CHECK or key.startswith("job failed: ")


def disk_worse(told, days):
    """1.1.9: is a disk with this many days left (None: only nearly full) news though it was pushed lately (told: disk_check's
    own)? Under DISK_URGENT_DAYS always; else either kind after the other (nearly full after a forecast too: RC1-1), or a
    quarter of the time less than it said"""
    was = told.get("days")
    if days is None:
        return not told.get("near")
    return (days < DISK_URGENT_DAYS or not isinstance(was, (int, float)) or days <= 0.75 * was)


def disk_low_shown(v):
    """1.1.9 (RCC-4): does a page say "nearly full" for this row (a trends() or weekly_numbers() one, or disk_left's)? As
    the alert does: on its own, and before a forecast of two weeks or more. Under two weeks the days are the news"""
    d = v.get("days_left") if "days_left" in v else v.get("days")
    return bool(v.get("low")) and (d is None or d >= DISK_SOON)


# low alerts that go out every time (one a run), not once a day: Keep it fixed's notice lists that run's changes,
# and Leaving Soon says each title once (1.2.7: a run a few seconds earlier than the last one lost its household message)
EVERY_RUN_ALERTS = {"keep fixed", "fake removed", "leaving soon: new", "leaving soon: due", "leaving soon: shrink"}
ALWAYS_PUSH = {"verify failed", "queue clean safety stop", "config unreadable", "state not writable"}   # notify.levels can't lower these
FLEET_LOOK_AGAIN = 240                     # a library that didn't answer: the Apps check's second look, seconds later
REMIND_AFTER = (86400, 3 * 86400)          # an open problem is pushed again after 24 h and 72 h, then digest only
NTFY_PRIORITY = {"high": "4", "low": "2", "resolved": "2", "digest": "2"}
NTFY_TAGS = {"high": "warning", "low": "information_source", "resolved": "white_check_mark", "digest": "memo"}
APPRISE_TYPE = {"high": "failure", "low": "info", "resolved": "success", "digest": "info"}


def parse_hhmm(s):
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*\Z", str(s or ""))
    return (int(m.group(1)), int(m.group(2))) if m and int(m.group(1)) < 24 and int(m.group(2)) < 60 else None


def tool_json(text):
    """arrtool's JSON output. Bad output is the tool failing (502), not a bad request: json's error is a ValueError,
    which the handlers answer with 400"""
    try:
        return json.loads(text)
    except ValueError as e:
        raise RuntimeError(tool_garbled_words("the tool") + f" (output not JSON: {e.msg})") from None


# arrtool's update_waiting_line, on its "VERIFY WAITING" and "DRIFT WAITING" lines
UPDATE_WAITING_RX = re.compile(r"\bOptimizearr (\d[\w.+-]{0,30}) has (\d+ changes?) to apply in (\d+ librar(?:y|ies))\b")
UPDATE_ALERT = "update to apply"           # the alert's key, and the amber row on Status and To fix
EDITS_ALERT = "edits beside the update"    # the red row in its place once a newer check for edits found some
SWEEP_NO_RESUME = "The nightly config check is off, so nothing starts it again: turn that check on under Settings → Schedule"
UPDATE_LOCKED = "The upgrade search stays locked and queue removals stay paused until the config check passes."
# has the running service a plan that Apply would take as it is? (Service.plan_waiting). Else the first step is Run plan
PLAN_READY_FN = lambda: False   # noqa: E731


def update_waiting_words(summary):
    """1.1.6: "Optimizearr 1.1.6 has 42 changes to apply in 7 libraries" when that is all a config check or a check for
    edits found (arrtool proved nobody changed anything: update_waiting), else "" """
    m = UPDATE_WAITING_RX.search(str(summary or "")) if setup_waiting(summary) == "update" else None
    return m.group(0) if m else ""


def update_first_step():
    """what to do about an update's changes, as text: the first step first"""
    return ("Read the plan on Changes, then press Apply." if PLAN_READY_FN() else
            "Run plan on Changes, then press Apply.")


def setup_waiting(summary):
    """1.1.3: arrtool's "VERIFY WAITING" / "DRIFT WAITING" line (a library that never had its first full Apply has
    nothing to pass yet): "part2" when part 1 of the first Apply is done somewhere, "first" when nothing is applied
    yet, "none" for its "VERIFY NOT NEEDED" (no library is Managed: nothing to check), "update" (1.1.6) when only this
    version's own changes are left to apply, else "". Never a failure and never a pass: the upgrade search stays
    locked"""
    t = str(summary or "")
    if t.startswith("VERIFY NOT NEEDED"):
        return "none"
    if not re.match(r"(?:VERIFY|DRIFT) WAITING\b", t):
        return ""
    return "update" if UPDATE_WAITING_RX.search(t) else "part2" if "part 1 of 2 applied" in t else "first"


def verify_empty(summary):
    """the libraries a passing config check couldn't test because nothing is in them yet (arrtool's "VERIFY PASSED ...
    (empty, not searched yet: a, b)"): the upgrade search leaves only those out"""
    m = re.match(r"VERIFY PASSED\b.*\(empty, not searched yet: (.+)\)\s*\Z", str(summary or ""), re.S)
    return [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []


LOSSLESS_HELD_TOO = " (when the plan holds the move back, it says what to change first)."


def verify_keep_said(summary):
    """1.2.8: the titles on the Keep list a passing config check found can't move there, as a sentence, or "" """
    m = re.search(r"\((\d+) titles? can't move to Keep: run plan\)", str(summary or ""))
    n = int(m.group(1)) if m else 0
    return "" if not n else (f"{n} title{' on your Keep list can' if n == 1 else 's on your Keep list can'}'t move to Keep: Changes, Run plan "
                             f"says why. The upgrade search leaves {'it' if n == 1 else 'them'} alone until then, and queue cleaning's "
                             "own removals are paused.")


def lossless_waits(summary):
    """"2 movies wait", from a passing config check's line, or "" """
    m = re.search(r"\((\d+) movies? waits? to move to (?:its|their) Lossless copy: plan, then Apply\)", str(summary or ""))
    n = int(m.group(1)) if m else 0
    return f"{n:,} movie{' waits' if n == 1 else 's wait'}" if n else ""


def verify_lossless_said(summary):
    """1.2.7: the movies a passing config check found waiting to move to their Lossless copy, as a sentence, or "" """
    m = re.search(r"\((\d+) movies? waits? to move to (?:its|their) Lossless copy: plan, then Apply\)", str(summary or ""))
    n = int(m.group(1)) if m else 0
    return "" if not n else (f"{n} movie{' waits' if n == 1 else 's wait'} to move to {'its' if n == 1 else 'their'} Lossless "
                             f"copy: Changes, Run plan, then Apply{LOSSLESS_HELD_TOO} The upgrade search leaves {'it' if n == 1 else 'them'} "
                             "alone until then, and queue cleaning's own removals are paused.")


LOSSLESS_HOLD = "removals paused: "


def queue_unread_words(res):
    """1.2.10: which libraries queue-clean --preview couldn't read, or not whole; "" when it read them all"""
    cut = [str(x)[:60] for x in res.get("cut") or []] if isinstance(res.get("cut"), list) else []
    down = [str(x)[:60] for x in res.get("unread") or []] if isinstance(res.get("unread"), list) else []
    out = [f"{', '.join(down[:10])}{' and more' if len(down) > 10 else ''} didn't answer, so what "
           f"{'they have' if len(down) > 1 else 'it has'} in the queue isn't known"] if down else []
    if cut:
        out.append(f"the queue of {', '.join(cut[:10])}{' and more' if len(cut) > 10 else ''} is longer than this tool reads, "
                   "so nothing there is removed")
    return ", and ".join(out)


def lossless_hold(summary, ver):
    """1.2.7: why queue cleaning's removals stay paused after a config check that passed while movies wait to move to their
    Lossless copy (the owner's yes, 2026-12-28, is for the upgrade search alone), or None. Read from the check's line and from
    verified.json (ver): the line is cut at 200 characters"""
    d = (ver or {}).get("to_lossless")
    n = sum(max(1, _int(c)) for c in d.values()) if isinstance(d, dict) else 1 if d else 0
    if not n and not verify_lossless_said(summary):
        return keep_hold(summary, ver)
    m = re.search(r"\((\d+) movies? wait", str(summary or ""))
    n = n or int(m.group(1))
    return (f"{LOSSLESS_HOLD}{n} movie{' waits' if n == 1 else 's wait'} to move to {'its' if n == 1 else 'their'} Lossless copy, "
            f"and a removal can start a new search. Run plan on Changes, then press Apply{LOSSLESS_HELD_TOO} They start again once the config "
            "check passes with no such movie")


def keep_hold(summary, ver):
    """1.2.8: the same while a title of the Keep list can't move there: it stays where its file can be replaced"""
    d = (ver or {}).get("to_keep")
    n = sum(max(1, _int(c)) for c in d.values()) if isinstance(d, dict) else 1 if d else 0
    m = re.search(r"\((\d+) titles? can't move to Keep: run plan\)", str(summary or ""))
    n = n or int(m.group(1) if m else 0)
    return None if not n else (f"{LOSSLESS_HOLD}{n} title{'' if n == 1 else 's'} on your Keep list can't move to Keep, and a removal can start "
                               "a new search. Run plan on Changes: it says what to change first. They start again once the config check "
                               "passes with no such title")


def is_lossless_hold(hold):
    """a hold because of a move that waits (Lossless) or is held (Keep): nothing failed"""
    return str(hold or "").startswith(LOSSLESS_HOLD) and ", and a removal can start a new search. Run plan" in str(hold)


def verify_empty_said(summary):
    """verify_empty as a sentence ("" when there is none)"""
    names = verify_empty(summary)
    return "" if not names else (f"{', '.join(names)} {'is' if len(names) == 1 else 'are'} empty, so not checked and not "
                                 "searched yet. Add a title, then check again.")


PART1_DONE = "Part 1 of 2 done"
PART1_NEXT = "This Apply has two parts. One more plan and Apply does the rest."
NOTHING_TO_CHECK = "No library is Managed, so there is nothing to check."
NOT_APPLIED_YET = "Not applied yet: read the plan on Changes, then press Apply."


def setup_waiting_said(summary):
    """setup_waiting as one or two sentences ("" when it isn't one)"""
    w = setup_waiting(summary)
    if w == "update":
        return f"{update_waiting_words(summary)}. {update_first_step()}"
    return f"{PART1_DONE}. {PART1_NEXT}" if w == "part2" else NOTHING_TO_CHECK if w == "none" else \
        NOT_APPLIED_YET if w else ""


SETUP_LIB_RX = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]*) \((not applied yet|part 1 of 2 applied)\)")
FIRST_APPLY_WAITS = ("These wait for your first Apply: it adds the ranks these files match. Nothing to do here. The audit "
                     "checks them again after it.")


def setup_waiting_libs(summary):
    """{library: "first" or "part2"} of a waiting config check or check for edits (arrtool's setup_waiting_line)"""
    return {n: "part2" if w.startswith("part 1") else "first" for n, w in SETUP_LIB_RX.findall(str(summary or ""))} \
        if setup_waiting(summary) in ("first", "part2") else {}


def subs_unchecked(v, r):
    """how many files of one Subtitles row weren't checked for a subtitle file beside the video, for To fix and the
    weekly report. v: its library's block. A report from before 1.1.3 with no Bazarr hadn't looked at any"""
    return _int(r.get("side_unchecked")) if "side_unchecked" in r else \
        0 if v.get("bazarr") else max(1, _int(r.get("files")))


def apply_wait_over(ap):
    """an Apply that left something waiting (part 1 of 2, or a library not applied yet) waits no more: the config was
    rolled back after it, or a later config check passed (part 2 was applied with the printed command). A part 1 whose
    own check passed (a library set up long ago) says nothing by passing again"""
    ap = ap if isinstance(ap, dict) else {}
    if isinstance(ap.get("rolled_back"), dict):
        return True
    vj = ap.get("verify_job") if isinstance(ap.get("verify_job"), dict) else {}
    passed, at = local_dt(vj.get("passed")), local_dt(ap.get("at"))
    return ap.get("verify_rc") not in (0, None) and passed is not None and at is not None and passed > at


_APPLY_NOTHING_RX = re.compile(r"nothing was applied|made with a different|changed since the plan|BLOCKED before any write|"
                               r"before anything was written|\A(?:STOP:\s*)?refused\b", re.I)


def apply_wrote_nothing(summary):
    """1.1.9: does a failed Apply's own line say that it was refused, or stopped, before its first write?"""
    return bool(_APPLY_NOTHING_RX.search(str(summary or "").strip()))


def apply_spent(ap, pl):
    """1.1.9: the last Apply took this very plan and ended part way, or was refused because an app isn't as it was when the
    plan was made: Apply refuses that plan from now on, so only a new one helps"""
    ap, pl = ap if isinstance(ap, dict) else {}, pl if isinstance(pl, dict) else {}
    said = str(ap.get("summary") or "")
    if not pl.get("at") or str(ap.get("plan") or "") != str(pl["at"]) or ap.get("rc") in (0, None) or not said:
        return False
    return "changed since the plan" in said or not (apply_wrote_nothing(said) or "CHECKS FAILED" in said)


def apply_part1(ap):
    """this Apply wrote part 1 of 2 only (the file marker): part 2 is a plan and an Apply of its own. Not once
    apply_wait_over"""
    ap = ap if isinstance(ap, dict) else {}
    return not apply_wait_over(ap) and ap.get("rc") == 0 and str(ap.get("summary") or "").startswith("APPLY OK (part 1 of 2")


def apply_outcome(ap):
    """1.1.3: what became of an Apply, one reading for Status, To fix, Changes and the push: None (none, or it
    refused before it ran), "ok", "waiting" (part 1 of 2 written, or a library not applied yet: nothing failed),
    "write" (a change, or a check inside the Apply, failed), "down" (every change was made; the config check after it
    couldn't reach a library) or "check" (every change was made; the config check after it failed)"""
    ap = ap if isinstance(ap, dict) else {}
    if ap.get("rc") is None:
        return None
    if ap["rc"] != 0 or ap.get("promote_error"):
        return "write"
    if ap.get("verify_rc") in (0, None) or setup_waiting(ap.get("verify_summary")) == "none":
        return "ok"
    if setup_waiting(ap.get("verify_summary")):
        return "ok" if apply_wait_over(ap) else "waiting"
    return "down" if ap.get("verify_down") else "check"


APPLIED_DOWN_LEAD = "Applied; the config check couldn't reach "
APPLIED_CHECK_LEAD = "Applied; the config check after it failed"


def applied_down_words(down):
    """"Applied; the config check couldn't reach radarr and sonarr (not responding)" """
    down = [str(x) for x in down or []]
    names = ", ".join(down[:-1]) + " and " + down[-1] if len(down) > 1 else "".join(down)
    return f"{APPLIED_DOWN_LEAD}{names} (not responding)"


def job_failing(name, j):
    """the job's last run failed, as run_job decided it: it counts fails (exit 1 without the job's own headline is a
    failure too), and a verify that didn't pass is one"""
    if not isinstance(j, dict) or j.get("rc") is None:
        return False
    if job_found_something(name, j):
        return False                    # its own headline: found something, whatever an older version stored
    if setup_waiting(j.get("summary")):
        return False                    # setup isn't applied yet: nothing failed
    return (j.get("fails") or 0) > 0 or j.get("rc") not in (0, 1) or (name == "verify" and j.get("rc") != 0)


def fmt_duration(sec):
    sec = max(0, int(sec))
    if sec < 3600:
        return f"{sec // 60} min"
    if sec < 2 * 86400:
        return f"{sec / 3600:.0f} h"
    return f"{sec / 86400:.1f} days"


def config_derived(cfg, svc):
    """what the service takes from the config besides its service block, read up front: a wrong shape anywhere is
    a ValueError before the running service changes anything (at start, and on a reload)"""
    try:
        for blk in ("connection", "sweep", "notify", "cloudflare"):
            if cfg.get(blk) is not None and not isinstance(cfg.get(blk), dict):
                raise ValueError(f"{blk} must be an object")
        con_host = str((cfg.get("connection") or {}).get("host") or "").lower()
        pause = int((cfg.get("sweep") or {}).get("pause") or 900)
        targets = (cfg.get("notify") or {}).get("targets") or []
        if not isinstance(targets, list):
            raise ValueError("notify.targets must be a list")
        for t in targets:
            r = t.get("requester") if isinstance(t, dict) else None
            if r is not None and not (isinstance(r, str) and r.strip() and len(r) <= 100):
                raise ValueError("a notify target's requester is a Seerr user name (at most 100 characters)")
        register_targets(cfg)
        arrtool.add_secret((cfg.get("notify") or {}).get("ntfy_url"))
        return {"allowed_hosts": {"localhost", *svc["allowed_hosts"]} | ({con_host} if con_host else set()),
                "sweep_pause": pause, "sweep_enabled": svc["jobs"]["sweep"].get("enabled") is True}
    except (TypeError, AttributeError, KeyError) as e:
        raise ValueError(f"a value has the wrong type ({e})") from None


def config_stamp(path):
    """what tells a changed config apart: nanosecond mtime, inode and size (two saves in one second differ too)"""
    st = os.stat(path)
    return (st.st_mtime_ns, st.st_ino, st.st_size)


def live_target(path):
    """the file a config save replaces: path, or what it links to (a config kept in a Git folder), so a save never
    turns the link into a file of its own. A link to anything but a regular file of this app's user is refused"""
    if not os.path.islink(path):
        return path
    real = os.path.realpath(path)
    try:
        st = os.lstat(real)
        fine = stat.S_ISREG(st.st_mode) and os.geteuid() in (0, st.st_uid)
    except OSError:
        fine = False
    if not fine:
        raise ValueError(f"{os.path.basename(path)} is a link to {real}, which isn't a file this app's user owns: change "
                         "that file yourself, or put a plain file in the link's place. Nothing was changed")
    return real


# a Settings form drawn from an older config or an older set of staged changes than the file and Changes hold now
STALE_SETTINGS = ("Something else changed these settings since you opened this page. Your changes weren't saved: "
                  "make them again.")
# the same refusal for a card that comes back with what was typed still in its fields (and a fresh stamp)
STALE_SETTINGS_KEPT = ("Something else changed these settings since you opened this page. Your changes weren't saved. "
                       "They are still in the fields below: check them and press Save… again.")


NOTHING_TO_SAVE_WORDS = "Nothing to save: the form already matches the settings."
NOTHING_TO_SAVE_BODY = ("<h2>Nothing to save</h2><p>The form already matches the settings, so there is nothing to "
                        "save. Change a field first, then save.</p>")


class NothingToSave(ValueError):
    """a Settings card saved with no edits: a blue note back on the card, not an error (K1)"""
    def __init__(self, words=NOTHING_TO_SAVE_WORDS):
        super().__init__(words)
        self.words = words


def settings_stamp(file_stamp, edits):
    """the hidden cfg_stamp a Settings form carries: the config's config_stamp and the staged edits it was drawn
    with, as one short hash (no path, inode or edit in the page)"""
    raw = json.dumps([list(file_stamp) if file_stamp else None, edits or []], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def register_targets(cfg):
    """every notify target URL and token is a secret from the start, so no log or page ever shows one; so are the
    Plex token and the Tautulli key, which only the arrtool subprocesses use"""
    arrtool.clean_key_env(cfg)
    for blk, k, default in (("plex", "token_env", arrtool.PLEX_TOKEN_ENV), ("tautulli", "api_key_env", None)):
        b = cfg.get(blk)
        if isinstance(b, dict) and (b.get(k) or default):
            arrtool.add_secret(os.environ.get(str(b.get(k) or default)))
    for sl in arrtool.secret_slots(cfg):          # Seerr, Bazarr, SABnzbd, qBittorrent, static arrs: set on the container
        if not sl["label"].endswith("user name"):
            arrtool.add_secret(os.environ.get(sl["env"]))
    for t in (cfg.get("notify") or {}).get("targets") or []:
        if isinstance(t, dict):
            target_url(t)
            for k in ("token_env", "urls_env", "user_env"):
                if t.get(k):
                    v = os.environ.get(str(t[k]))
                    arrtool.add_secret(v)
                    if k == "urls_env" and v:             # Apprise takes several URLs: each one is a secret alone too
                        for part in re.split(r"[\s,]+", v):
                            arrtool.add_secret(part)


SAVED_SECRET_FN = lambda env: None    # noqa: E731  the running Service's saved_secret(): a key saved on Settings


def forwarded_https(xfp, fwd):
    """the scheme the trusted proxy saw, from its own (the last) entry: a proxy appends to what the client sent, so
    an earlier entry is the client's word. X-Forwarded-Proto first, else Forwarded's last element's proto="""
    if xfp:
        return xfp.split(",")[-1].strip().lower() == "https"
    if fwd:
        last = fwd.split(",")[-1]
        for part in last.split(";"):
            k, _, v = part.strip().partition("=")
            if k.strip().lower() == "proto":
                return v.strip().strip('"').lower() == "https"
    return False


def target_secret(name):
    """a notify target's token or Apprise URLs by variable name: the container's variable, else one saved on
    Settings (url_env, token_env and urls_env all read the same way); registered as a secret"""
    if not name:
        return None
    v = (os.environ.get(str(name)) or "").strip() or None
    if not v:
        try:
            v = (SAVED_SECRET_FN(str(name)) or "").strip() or None
        except Exception:
            v = None
    if v:
        arrtool.add_secret(v)
    return v


def alert_words(text, base=None):
    """1.2.8: an alert's text as it is sent out: every address in it down to its host, but this page's own links"""
    base = arrtool.link_base(base)
    parts = re.split(f"({re.escape(base)})(?=[/?#\\s]|\\Z)", str(text)) if base.startswith(("http://", "https://")) else [str(text)]
    return "".join(p if p == base else arrtool.app_words(p) for p in parts)


def notify_open(req, timeout=20):
    """send one notification: http(s) only, through arrtool's opener (a redirected POST fails instead of becoming a
    GET, and no redirect to another host or from https to http carries the token or the secret path along). That
    opener names Optimizearr in User-Agent: Discord's Cloudflare refuses Python's own name"""
    if urllib.parse.urlsplit(req.full_url).scheme.lower() not in ("http", "https"):
        raise ValueError("a notification URL must start with http:// or https://")
    return arrtool._OPENER.open(req, timeout=timeout)


NOTIFY_ONLY = ("leaving soon",)        # what a target's "only" may name: a household target gets these kinds only


def target_only(t):
    """a target's "only" list (kinds of alert it gets), or None for a target that gets everything"""
    o = t.get("only")
    if not isinstance(o, list):
        return None
    return [str(x) for x in o if str(x) in NOTIFY_ONLY]


LS_FOR = "leaving soon: for "        # the per-requester notice's alert key: this, then the requester's hash
LEGACY_TARGET_ID = "ntfy_url"        # notify.ntfy_url's name in a problem's sent_to


def target_id(t):
    """a target's name in a problem's sent_to: a short hash of its type and the names of the variables it reads,
    never a URL or a token, so the state file holds no secret"""
    parts = [str(t.get("type") or "ntfy").lower()] + [str(t.get(k) or "") for k in
                                                      ("url_env", "token_env", "user_env", "urls_env", "url_file",
                                                       "chat_id", "requester")]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:12]


def target_takes(t, key):
    """may this target get an alert of this kind? A target with "requester" gets only that requester's own
    Leaving Soon notice (its name, hashed as arrtool hashes it); a requester's notice goes to no other target. Then
    "only" (a household target) as before."""
    key = str(key or "")
    req = t.get("requester")
    if isinstance(req, str) and req.strip():
        return key == LS_FOR + arrtool._ls_user_hash(req)
    if key.startswith(LS_FOR):
        return False
    only = target_only(t)
    return only is None or any(key.startswith(p) for p in only)


PUSHOVER_URL = "https://api.pushover.net/1/messages.json"
TELEGRAM_API = "https://api.telegram.org/bot"
TELEGRAM_CHAT_RX = re.compile(r"^(-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{4,31})\Z")   # a chat id, or @channelname
TELEGRAM_TOKEN_RX = re.compile(r"^[0-9]{1,20}:[A-Za-z0-9_-]{20,100}\Z")
# the variables a target may name, with what each holds (the Keys tab, the "saved" badges, register_targets)
TARGET_VARS = (("url_env", "URL"), ("token_env", "token"), ("urls_env", "Apprise URLs"), ("user_env", "user key"))
# which of the optional variables each type takes; url_env is required except where the address is fixed
TARGET_TYPE_VARS = {"ntfy": ("token_env",), "apprise": ("urls_env",), "gotify": ("token_env",),
                    "pushover": ("token_env", "user_env"), "telegram": ("token_env",)}
TARGET_NEEDS = {"gotify": ("token_env",), "pushover": ("token_env", "user_env"), "telegram": ("token_env",)}
TARGET_NO_URL = ("pushover", "telegram")       # their address is the service's own, not a secret to save
# the Add a notification target form's labels: a refusal names the field the owner sees, not the config key
TARGET_VAR_WORDS = {"token_env": "Token variable", "urls_env": "Apprise URLs variable", "user_env": "User key variable"}


def target_url(t):
    """a target's URL from url_env (the container's variable, else one saved on Settings) or url_file, never from
    the config itself; registered as a secret. Pushover and Telegram have a fixed address: Pushover's API, and
    Telegram's with the bot token in its path (so that URL is a secret too); None while a variable is missing."""
    kind = str(t.get("type") or "ntfy").lower()
    if kind == "pushover":
        return PUSHOVER_URL if target_secret(t.get("token_env")) and target_secret(t.get("user_env")) else None
    if kind == "telegram":
        tok = target_secret(t.get("token_env"))
        if not tok or not TELEGRAM_TOKEN_RX.match(tok) or not TELEGRAM_CHAT_RX.match(str(t.get("chat_id") or "")):
            return None
        u = f"{TELEGRAM_API}{tok}/sendMessage"
        arrtool.add_secret(u)
        return u
    u = None
    if t.get("url_env"):
        u = (os.environ.get(str(t["url_env"])) or "").strip() or None
        if not u:
            try:
                u = SAVED_SECRET_FN(str(t["url_env"])) or None
            except Exception:
                u = None
    if not u and t.get("url_file"):
        try:
            with open(os.path.expanduser(str(t["url_file"]))) as fh:
                u = fh.read().strip() or None
        except OSError:
            u = None
    if u:
        arrtool.add_secret(u)
    return u


_CLOUDFLARE_RX = re.compile(r"(?:error code:?\s*|cf-error-code[^>]{0,40}>\s*)(1\d{3})\b", re.I)
_CLOUDFLARE_PAGE_RX = re.compile(r"\berror\s+(1\d{3})\b", re.I)     # its error page's heading, read without the tags
CLOUDFLARE_NO_ORIGIN = ("1016", "1033")     # it refused nothing: it can't find or reach the service (a tunnel is down)


def cloudflare_block(err):
    """" Cloudflare 1010" (its error number), or " Cloudflare" for its challenge page, when Cloudflare refused a request
    before the service behind it saw it; else "". Only the number is taken from the answer"""
    try:
        t = err.read(65536).decode("utf-8", "replace")
        m = _CLOUDFLARE_RX.search(t)
        if not m and str((err.headers or {}).get("Server") or "").strip().lower() == "cloudflare":
            m = _CLOUDFLARE_PAGE_RX.search(re.sub(r"<[^<>]*>", " ", t))
        if m:
            return f" Cloudflare {m.group(1)}"
        return " Cloudflare" if "cf-mitigated" in (err.headers or {}) else ""
    except Exception:            # noqa: BLE001  no body to read: the code alone
        return ""


def delivery_result(resp, err=None, kind=None):
    """the delivery log's result: an HTTP status, WEB_PAGE_RESULT when a web page answered (a login page: nothing was
    delivered; a plain webhook may answer with any page, so it isn't judged), or the kind of error. Never the error's text, which can carry the
    target's URL (a topic or webhook path is its secret)."""
    if err is not None:
        code = getattr(err, "code", None)
        return f"HTTP {code}{cloudflare_block(err)}" if isinstance(code, int) else f"error: {type(err).__name__}"
    code = getattr(resp, "status", None)
    raw = b""
    try:
        if str(kind or "webhook").lower() != "webhook":
            raw = resp.read(4096)
        resp.close()
    except Exception:
        pass
    if isinstance(raw, bytes) and arrtool.web_page(raw):
        return WEB_PAGE_RESULT
    return f"HTTP {code}" if isinstance(code, int) else "sent"


WEB_PAGE_RESULT = "error: WebPage"        # delivery_result's word for a login page that answered with status 200


# a target's kind as a sentence names it (the Send test flash and the Delivery log's second line)
TARGET_KIND_WORDS = {"ntfy": "ntfy", "discord": "Discord", "apprise": "Apprise", "webhook": "The webhook",
                     "gotify": "Gotify", "pushover": "Pushover", "telegram": "Telegram", "slack": "Slack",
                     "custom": "The notifier", "other": "The target", "-": "The target"}
_DELIVERY_HTTP_RX = re.compile(r"^HTTP (\d{3})( Cloudflare(?: 1\d{3})?)?\Z")
_DELIVERY_ERR_RX = re.compile(r"^error: ([A-Za-z_][A-Za-z0-9_.]{0,60})\Z")
# errors that mean the address wasn't reached at all (no answer, no name, refused, cut off)
DELIVERY_UNREACHED = {"URLError", "TimeoutError", "timeout", "gaierror", "ConnectionRefusedError",
                      "ConnectionResetError", "ConnectionAbortedError", "RemoteDisconnected", "OSError",
                      "socket.timeout", "socket.gaierror", "BrokenPipeError", "IncompleteRead"}
# those of them after the connection was made (urllib wraps every error before that in a URLError)
DELIVERY_UNSURE = {"TimeoutError", "timeout", "socket.timeout", "RemoteDisconnected", "ConnectionResetError",
                   "ConnectionAbortedError", "BrokenPipeError", "IncompleteRead"}


def delivery_words(result, kind=None):
    """what a delivery result (delivery_result's "HTTP 404", "error: URLError") means, in words, for the Send test
    flash and the Delivery log: "" for a success or a mute. Built from the status and the error's kind only, so it
    never carries the target's URL; the status itself ends the sentence (the expert's line)"""
    r = str(result or "").strip()
    name = TARGET_KIND_WORDS.get(str(kind or "").lower(), "The target")
    low = "the" + name[3:] if name.startswith("The ") else name
    m = _DELIVERY_HTTP_RX.match(r)
    if m:
        code = int(m.group(1))
        if code < 300:
            return ""
        if (m.group(2) or "").endswith(CLOUDFLARE_NO_ORIGIN):
            return (f"Cloudflare, which stands in front of {low}, couldn't reach it. Is it running, and is its tunnel or "
                    f"DNS record up? The token and webhook URL may be fine: keep them. ({r})")
        if m.group(2):
            return (f"Cloudflare, which stands in front of {low}, blocked the message before it got there. The token and "
                    f"webhook URL may be fine: keep them, and try again later. If the address is your own, allow "
                    f"Optimizearr in Cloudflare. ({r})")
        if code in (401, 403):
            return (f"{name} refused it: the token or webhook URL is wrong or was revoked. Save it again on "
                    f"Settings → Keys. ({r})")
        if code == 404:
            return f"{name} doesn't know this address: the webhook was deleted, or the URL is cut short. ({r})"
        if code == 400:
            what = {"telegram": "check the chat id", "pushover": "check the user key"}.get(
                str(kind or "").lower(), "check the target's settings")
            return f"{name} didn't accept the message: {what}. ({r})"
        if code == 429:
            return f"{name} is rate-limiting; it will work again shortly. ({r})"
        if code >= 500:
            return f"{name} had an error of its own. Try again later. ({r})"
        return f"{name} answered with an error. ({r})"
    m = _DELIVERY_ERR_RX.match(r)
    if m:
        err = m.group(1)
        if r == WEB_PAGE_RESULT:
            return (f"A web page answered instead of {low}: a login page or a proxy, so nothing was delivered. Use the "
                    "app's own address, or let Optimizearr past the login.")
        if err in DELIVERY_UNREACHED:
            return (f"Couldn't reach {low}: is the address right, and can this container reach the internet? "
                    f"({err})")
        if "SSL" in err or "Certificate" in err:
            return f"Couldn't make a secure connection to {low}: its certificate wasn't accepted. ({err})"
        return f"Sending to {low} failed; the Service log has the line. ({err})"
    return ""


_DISCORD_MD = re.compile(r"([\\*_~`|>\[\]()#<])")


def discord_escape(text):
    """text for a Discord message, every markdown character escaped (masked links, headings, spoilers, mentions)"""
    return _DISCORD_MD.sub(r"\\\1", str(text))


def open_line(body, link=None):
    """-> (a push's body, its own last line "Open: <link>" or "")"""
    tail = f"\nOpen: {link}" if link else ""
    return (str(body)[:-len(tail)], tail) if tail and str(body).endswith(tail) else (str(body), "")


def cut_message(text, room, tail="", page=True):
    """text and tail in at most room characters (a target's own limit): cut at the end of a line, or of a word when
    that line is most of the text, then said to be cut. page: may the reader open the status page?"""
    if len(text) + len(tail) <= room:
        return text + tail
    more = "\n… and more" + (" on the status page" if page else "")
    kept = text[:max(0, room - len(tail) - len(more)) + 1]             # one more: is the cut at the end of a line?
    at = next((x for x in (kept.rfind("\n"), kept.rfind(" ")) if x >= len(kept) // 2), 0)
    # one long word: never half of an escaped character
    kept = kept[:at] if at else re.sub(r"\\+\Z", "", kept[:-1])
    return kept.rstrip() + more + tail


DISCORD_COLOR = {"high": 0xD83C3E, "resolved": 0x2E9E5B, "low": 0x3B82C4}     # an embed's side bar, by severity


_DIGEST_TITLE_RX = re.compile(r"daily digest: (\d{1,6}) (?:waiting|updates?), (\d{1,6}) (?:(?:problems?|alerts?) )?"
                              r"still open")


def public_body(title, msg, level, key=None, base_url=None):
    """what a target not marked "details": true gets: the kind of alert and no titles, groups or paths. The
    weekly headline (numbers only) as it is, the digest's two counts, and an alert's fixed name (alert_fix's words,
    never the message) when the kind is one the page knows"""
    k = str(key or "")
    tail = ". Details are on the status page."
    base = arrtool.link_base(base_url)
    if k == "weekly":
        head = str(msg or "").split("\n", 1)[0].strip()
        link = f"\n{base}/report/weekly" if base.startswith(("http://", "https://")) else ""
        return (head or "The weekly report is ready") + tail + link
    m = _DIGEST_TITLE_RX.search(str(title or "")) if k == "digest" else None
    if m:
        return (f"{plural(int(m.group(1)), 'thing')} waited for the digest; "
                f"{plural(int(m.group(2)), 'alert')} still open" + tail)
    words, href, _ = alert_fix(k)
    if href and level in ("high", "low", "resolved"):
        job = k.startswith("job failed: ")
        lead = {"high": "A problem needs you", "resolved": "Fixed"}.get(
            level, "A job failed" if job else "Something changed")
        return f"{lead}: {alert_noun(k) if (job and level == 'low') or level == 'resolved' else words}" + tail
    return {"high": "A problem needs you", "resolved": "A problem was resolved",
            "low": "Something changed"}.get(level, "Something changed") + tail


def alert_title(key):
    """a push's title for an alert key: the page's words for it ("Config check failed", "Plex check failed"), "Fixed:
    Config check" for a digest's "resolved: verify failed", or the key as it is when the page has none"""
    k = str(key or "")
    if k.startswith("resolved: "):
        return f"Fixed: {alert_noun(k[len('resolved: '):])}"
    words, href, _ = alert_fix(k)
    if k.startswith("sweep waiting") and ":" in k:
        return f"{words}: {k.split(':', 1)[1].strip()}"
    return words if href else k


# the arr's own lines keep their words: titles and counts (Leaving Soon's lists, a requester's notice)
_PUSH_AS_IS = ("leaving soon: ", "resolved: ", LS_FOR)


def alert_push_text(key, msg):
    """the details a push carries: the message in plain words (plain_error: no "FLEET:" or "audit exited with code
    2:" lead), as Status shows it, then the kind's one "what to do" sentence (alert_do). Leaving Soon's title lists
    and resolved texts as they are"""
    k = str(key or "")
    t = str(msg or "") if k.startswith(_PUSH_AS_IS) else plain_error(msg)
    do = alert_do(k)
    if do and do not in t:
        t = t.rstrip() + ("" if not t or t.rstrip().endswith((".", "!", "?")) else ".") + (" " if t else "") + do
    return t


LINKLESS_TARGETS = ("telegram", "slack", "apprise", "discord", "webhook")     # no click link of their own


# a low alert, the digest and a "fixed" message make no sound on any target that can keep quiet: ntfy 2, Pushover -1,
# Gotify under 4 (its app rings from 4), Telegram's and Discord's own silent flags. Slack, Apprise and a webhook have none
SILENT_LEVELS = frozenset(("low", "resolved", "digest"))
DISCORD_NO_EMBEDS, DISCORD_SILENT = 4, 4096        # SUPPRESS_EMBEDS, SUPPRESS_NOTIFICATIONS
GOTIFY_PRIORITY = {"high": 8, "low": 3, "resolved": 2, "digest": 2}
PUSHOVER_PRIORITY = {"high": 1, "low": -1, "resolved": -1, "digest": -1}     # never 2 (emergency: it retries)


def slack_escape(text):
    """text for Slack: & < > escaped as Slack asks, so no <!channel>, <@user> or <url|link> form in a release name or
    indexer text ever renders or pings"""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _json_post(url, data, headers=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    return urllib.request.Request(url, data=json.dumps(data).encode(), method="POST", headers=h)


# what an alert's link may hold: one of the page's own fixed addresses (alert_fix), never a name, a title or a file path
ALERT_PAGE_RX = re.compile(r"/[a-z0-9/-]{1,40}(?:\?[a-z_]{1,20}=[a-z0-9_-]{1,40}(?:&[a-z_]{1,20}=[a-z0-9_-]{1,40})*)?"
                           r"(?:#[a-z0-9_-]{1,40})?\Z")


def alert_page(t, key):
    """the page an alert's link opens, after the page's address: the one alert_fix names for its kind; "/" for a kind
    with none (the digest, the weekly report, a test). A household or requester target keeps "/": those people have no
    login here"""
    if target_only(t) is not None or t.get("requester"):
        return "/"
    href = alert_fix(key)[1]
    return href if ALERT_PAGE_RX.match(href) and not href.startswith("//") else "/"


def target_request(t, url, title, body, level, key=None, base_url=None):
    kind = (t.get("type") or "ntfy").lower()
    click = (arrtool.link_base(base_url) + alert_page(t, key)) if base_url else None
    link = click if click and click.startswith(("http://", "https://")) else None
    one_line = " ".join(str(title).split())
    page = target_only(t) is None and not t.get("requester")         # the others have no login here
    said, opens = open_line(body, link)
    if kind == "gotify":
        # url is the Gotify server; the application token goes in a header, never in the URL
        tok = target_secret(t.get("token_env"))
        data = {"title": one_line[:250], "message": str(body)[:8000], "priority": GOTIFY_PRIORITY.get(level, 4)}
        if link:
            data["extras"] = {"client::notification": {"click": {"url": link}}}
        return _json_post(str(url).rstrip("/") + "/message", data, {"X-Gotify-Key": tok} if tok else None)
    if kind == "pushover":
        data = {"token": target_secret(t.get("token_env")) or "", "user": target_secret(t.get("user_env")) or "",
                "title": one_line[:250], "message": cut_message(str(body), 1024, page=page),
                "priority": PUSHOVER_PRIORITY.get(level, -1)}
        if link:
            data["url"] = link
        return _json_post(url, data)
    if kind == "telegram":
        # plain text (no parse_mode), so nothing in a release name formats or links; no link previews
        return _json_post(url, dict({"chat_id": str(t.get("chat_id") or ""), "text": cut_message(f"{one_line}\n{said}", 4096, opens, page),
                                     "link_preview_options": {"is_disabled": True}},
                                    **({"disable_notification": True} if level in SILENT_LEVELS else {})))
    if kind == "slack":
        return _json_post(url, {"text": cut_message(f"*{slack_escape(one_line)}*\n{slack_escape(said)}", 3900,
                                                    slack_escape(opens), page),
                                "unfurl_links": False, "unfurl_media": False})
    if kind == "ntfy":
        # a header value: one line of latin-1 (a newline or a non-latin-1 letter in a key would lose the push)
        h = {"Title": " ".join(title.split()).encode("latin-1", "replace").decode("latin-1"),
             "Priority": NTFY_PRIORITY.get(level, "3"), "Tags": NTFY_TAGS.get(level, "")}
        if click:
            h["Click"] = click
        tok = target_secret(t.get("token_env"))
        if tok:
            h["Authorization"] = "Bearer " + tok
        return urllib.request.Request(url, data=body.encode("utf-8", "backslashreplace"), method="POST", headers=h)
    if kind == "apprise":
        data = {"title": title, "body": body, "type": APPRISE_TYPE.get(level, "info"), "format": "text"}
        urls = target_secret(t.get("urls_env"))
        if urls:
            data["urls"] = urls
    elif kind == "discord" and t.get("embeds") is True:
        # opt in: one embed colored by severity, linking to the page (notify.base_url) when set. Text only: no
        # thumbnail, image, author icon or footer icon, so Discord fetches nothing from anywhere. The description is
        # escaped as below; an embed's title renders no markdown. Mentions never ping.
        e = {"title": " ".join(str(title).split())[:256], "description": cut_message(discord_escape(said), 4000, opens, page),
             "color": DISCORD_COLOR.get(level, DISCORD_COLOR["low"])}
        if click and click.startswith(("http://", "https://")):
            e["url"] = click
        data = dict({"embeds": [e], "allowed_mentions": {"parse": []}},
                    **({"flags": DISCORD_SILENT} if level in SILENT_LEVELS else {}))
    elif kind == "discord":
        # release names and indexer text arrive here: escaped, so no masked link or other markdown renders, and
        # SUPPRESS_EMBEDS keeps a URL in them from unfurling
        data = {"content": cut_message(f"**{discord_escape(title)}**\n{discord_escape(said)}", 2000, opens, page),
                "allowed_mentions": {"parse": []},
                "flags": DISCORD_NO_EMBEDS | (DISCORD_SILENT if level in SILENT_LEVELS else 0)}
    elif kind == "webhook":
        data = {"title": title, "body": body, "level": level, "key": key, "link": click}
    else:
        raise ValueError(f"unknown notify target type {kind!r}")
    return urllib.request.Request(url, data=json.dumps(data).encode(), method="POST",
                                  headers={"Content-Type": "application/json"})


# ================================================================= state housekeeping
CONFIG_BACKUPS_KEEP = 20
# beside the newest 20: the copy from before each of the newest 10 runs of saves (saves less than 10 minutes apart are
# one run), so a row of quick saves never pushes out the config from before it
CONFIG_RUNS_KEEP = 10
CONFIG_RUN_GAP = datetime.timedelta(minutes=10)
# in the state folder: the copies known to be a later one of their run (config_run_later), so the gaps a pruning leaves
# never read as new runs
CONFIG_RUNS = "config-backup-runs.json"
CONFIG_BACKUP_RX = re.compile(r"instances-\d{8}-\d{6}\.json\Z")   # the only names Roll back… reads
# where qBittorrent's buttons are turned on, said the same way on every page
QBIT_SWITCH_WHERE = "Settings → Integrations → qBittorrent (Turn qBittorrent buttons on…)"
# the same buttons for any torrent client: each client's card has its own switch
TORRENT_SWITCH_WHERE = ("Settings → Integrations, on the torrent client's card (Turn qBittorrent buttons on…, Turn "
                        "Transmission buttons on…, …)")
MOVES_BACKUP_RX = re.compile(r"rank-moves-\d{8}-\d{6}\.json\Z")  # the rank-moves copies Apply keeps
LISTS_BACKUP_RX = re.compile(r"overlay-\d{8}-\d{6}\.json\Z")   # the copies of the Keep, Efficient and style lists Apply keeps
CONFIG_DIFF_CAP = 500
# in the state folder, not among the copies: {copy name: "Before a save: Schedule, 2 changes"} (names, never values)
CONFIG_SUMMARIES = "config-backup-notes.json"
# a config area's name in Config backups' words (the first part of a setting's path)
CONFIG_AREA_WORDS = {"instances": "Libraries", "notify": "Notifications", "connection": "Connection",
                     "sweep": "Upgrade search", "leaving_soon": "Leaving Soon", "queue_clean": "Queue cleaning",
                     "quarantine": "Quarantine", "decisions": "Decisions", "storage": "Folders",
                     "qbit_writes": "qBittorrent buttons"}
# the notification delivery log and per-alert mutes, in the state folder
NOTIFY_LOG_KEEP = 200
NOTIFY_KEY_MAX = 200
NOTIFY_LOG_TARGETS = ("ntfy", "discord", "apprise", "webhook", "gotify", "pushover", "telegram", "slack",
                      "custom", "-")
MUTE_DAYS = {"1": 1, "7": 7, "30": 30, "forever": None}


def config_area(key):
    """the area of the page a config setting belongs to, in words: "service.jobs.audit.at" -> Schedule"""
    parts = str(key).split(".")
    top = parts[0]
    if top == "service":
        return "Schedule" if len(parts) > 1 and parts[1] == "jobs" else "Page and service"
    if top in CONFIG_AREA_WORDS:
        return CONFIG_AREA_WORDS[top]
    ed = globals().get("INTEGRATION_EDITORS") or {}
    if top in ed:
        return ed[top][0]
    return camel_words(top) if top else "Settings"


def config_save_summary(old, new):
    """one line about a save, for Config backups: the areas it changed and how many settings ("Schedule, 2
    changes"). Names and a count only, never a value"""
    rows = _dict_diff(_flat_config(old if isinstance(old, dict) else {}), _flat_config(new if isinstance(new, dict)
                                                                                         else {}), skip=())
    areas = []
    for r in rows:
        a = config_area(r["key"])
        if a not in areas:
            areas.append(a)
    if not rows:
        return "no setting changed"
    names = ", ".join(areas[:3]) + (f" and {len(areas) - 3} more" if len(areas) > 3 else "")
    return f"{names}, {plural(len(rows), 'change')}"


def apply_config_note(old_text, new_path):
    """Config backups' line for the instances.json copy an Apply kept when it put the staged config live: "Before an
    Apply: Upgrade search, 1 change", or "Before an Apply" when either file can't be read as a JSON object"""
    try:
        old = json.loads(old_text)
        with open(new_path, encoding="utf-8") as fh:
            new = json.load(fh)
    except (OSError, ValueError, TypeError):
        return "Before an Apply"
    if not isinstance(old, dict) or not isinstance(new, dict):
        return "Before an Apply"
    return "Before an Apply: " + config_save_summary(old, new)


def _flat_config(obj, pre=""):
    """a config as {dotted path: value}: objects are walked, lists, scalars and empty objects are values. Every key
    counts, "_seeded_by" too: a confirm, a roll back or the wizard's diff never hides a change"""
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{pre}.{k}" if pre else str(k)
            if isinstance(v, dict) and v:
                out.update(_flat_config(v, p))
            else:
                out[p] = v
    else:
        out[pre] = obj
    return out
RETENTION_DEFAULT = {"audits_days": 60, "plans_days": 30, "journals_days": 180, "backups_keep": 20}
STAMP_RX = re.compile(r"^(?P<label>[a-z][a-z-]*)-(?P<ts>\d{8}-\d{6})(?P<ext>\.[a-z]+)?\Z")


def _stamp(name):
    m = STAMP_RX.match(name)
    if not m:
        return None
    try:
        return m.group("label"), datetime.datetime.strptime(m.group("ts"), "%Y%m%d-%H%M%S"), m.group("ext")
    except ValueError:
        return None


DAY_STAMP_RX = re.compile(r"^(?P<label>[a-z][a-z-]*)-(?P<day>\d{8})\Z")


def config_run_later(names, later=()):
    """of one kind of config copy (their names), those that aren't the first of their run of saves. later: the ones known
    so from an earlier save, whatever was pruned since"""
    out, last = set(), None
    for n in sorted(names):
        st = _stamp(n)
        ts = st[1] if st else None
        if n in later or not ts or (last is not None and ts - last <= CONFIG_RUN_GAP):
            out.add(n)
        last = ts or last
    return out


def config_copies_gone(names, later=()):
    """of one kind of config copy (their names), those no longer kept: all but the newest CONFIG_BACKUPS_KEEP and the
    first copy of each of the newest CONFIG_RUNS_KEEP runs of saves (later: config_run_later's)"""
    names = sorted(names)
    later = config_run_later(names, later)
    firsts = [n for n in names if n not in later]
    keep = set(names[-CONFIG_BACKUPS_KEEP:]) | set(firsts[-CONFIG_RUNS_KEEP:])
    return [n for n in names if n not in keep]


def _journal_time(stem):
    """when a journal's last row can have been written: label-YYYYmmdd-HHMMSS (one run's), or label-YYYYmmdd (a
    day's: the page's actions, the upgrade search's repairs), counted from the end of that day. None for any other name."""
    st = _stamp(stem)
    if st:
        return st[1]
    m = DAY_STAMP_RX.match(stem)
    if not m:
        return None
    try:
        return datetime.datetime.strptime(m.group("day"), "%Y%m%d") + datetime.timedelta(days=1)
    except ValueError:
        return None


def journal_still_needed(path):
    """1.3.0: does this journal hold the move of a file that is still in the quarantine? Empty expired… deletes a file only with
    the record of its move. A journal or a folder that can't be read, or is empty (a disk that isn't there), is a yes"""
    roots = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"quarantine"' not in line:
                    continue
                try:
                    q = json.loads(line).get("quarantine")
                except (ValueError, AttributeError):
                    continue
                if not isinstance(q, dict) or q.get("undo_of") or not q.get("dst"):
                    continue
                dst = str(q["dst"])
                if os.path.lexists(dst):
                    return True
                root = next((dst.split(f"/{d}/")[0] for d in arrtool.QUARANTINE_DIRS if f"/{d}/" in dst), None)
                if root and root not in roots:
                    roots[root] = bool(os.listdir(root))
                if root and not roots[root]:
                    return True
    except OSError:
        return True
    return False


def retention_plan(state_dir, ret, now):
    """paths the retention rules remove: audit-*.md past audits_days, plan-*.json past plans_days, journals past
    journals_days (journal_still_needed: not one with a file still in the quarantine), and backup folders beyond the newest backups_keep of their kind (those the backup job took, and
    those an Apply or a Restore took first, are counted apart, so a row of backups never pushes out an Apply's). Never
    a library's newest backup, nor its newest and its oldest one saved before an Apply (the way back from the last
    Apply, and to how the library was: docs/install.md, Uninstall).
    Only names this tool writes (label-YYYYmmdd-HHMMSS) are ever considered."""
    out = []
    try:
        names = os.listdir(state_dir)
    except OSError:
        return out
    backups = []
    for f in names:
        st = _stamp(f)
        if not st:
            continue
        label, ts, ext = st
        age = (now - ts).total_seconds() / 86400
        path = os.path.join(state_dir, f)
        if label == "audit" and ext == ".md" and age > ret["audits_days"]:
            out.append(path)
        elif label == "plan" and ext == ".json" and age > ret["plans_days"]:
            out.append(path)
        elif ext is None and os.path.isdir(path):
            backups.append((ts, path))
    backups.sort(reverse=True)
    newest_of, newest_pre, oldest_of = {}, {}, {}
    taken, first = [], []              # the backup job's own, and those an Apply or a Restore took first
    for ts, path in backups:
        (taken if os.path.basename(path).startswith("backup-") else first).append(path)
        try:
            libs = [x[:-5] for x in os.listdir(path) if x.endswith(".json") and not x.startswith("journal")]
        except OSError:
            libs = []
        for lib in libs:
            newest_of.setdefault(lib, path)
            if os.path.basename(path).startswith("pre-apply-"):
                newest_pre.setdefault(lib, path)
                oldest_of[lib] = path
    n = int(ret["backups_keep"])
    keep = set(taken[:n] + first[:n]) | {p for d in (newest_of, newest_pre, oldest_of) for p in d.values()}
    out += [p for _, p in backups if p not in keep]
    jd = os.path.join(state_dir, "journals")
    try:
        for f in os.listdir(jd):
            ts = _journal_time(f[:-6]) if f.endswith(".jsonl") else None
            # never under 30 days, whatever the setting: an Undo reads its journal that long
            if ts and (now - ts).total_seconds() / 86400 > max(30, ret["journals_days"]) and \
                    not journal_still_needed(os.path.join(jd, f)):
                out.append(os.path.join(jd, f))
    except OSError:
        pass
    return sorted(out)


def forget_journal_rows(state_dir, path, now):
    """after retention removed a journal (or a backup folder with its journal): its rows in the state database go
    too, but only once no Undo can read them (statedb.forget_file keeps any under UNDO_KEEP_DAYS days)"""
    rel = os.path.relpath(path, state_dir).replace(os.sep, "/")
    if rel.startswith("journals/") and rel.endswith(".jsonl"):
        return statedb.forget_file(state_dir, rel, _journal_time(os.path.basename(rel)[:-6]), now)
    st = _stamp(os.path.basename(path))
    if st and st[2] is None and "/" not in rel:
        return statedb.forget_file(state_dir, f"{rel}/journal.jsonl", st[1], now)
    return False


def tree_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


# ================================================================= the "To fix" hub
# one list of everything that needs the owner, from every report. Each item: id (stable across runs), area,
# library, what, detail, fix (what to do), cmd (an arrtool command to paste, never run here), link.
# E29: the one name for titles replaced with worse or swapped back and forth (To fix, Status, Upgrades, Help). Queue's
# Grab loops are another thing: a download grabbed again and again that never imports
LOOPS_NAME = "Replaced with worse, or back and forth"
# 1.1.1: To fix → Suggestions' config review (the owner's config, against what this version expects)
CONFIG_REVIEW_NAME = "Your config against this version"


def review_sentences(text):
    """a config review finding's why, a sentence each (the row shows the first, then one a line): split after a full
    stop that ends a sentence (". " before a capital), never inside "e.g. x" or a number"""
    parts = re.split(r"(?<!e\.g\.)(?<=[.!?])\s+(?=[A-Z])", str(text or "").strip())
    return [p for p in parts if p]
# review 6 (F1, the words fixer's pattern): a name holds no brackets, so a heading's count "(2)" is the only one
FIX_AREAS = collections.OrderedDict([
    ("problem", "Broken now"), ("queue", "Downloads that need you"), ("drift", "Edits in Radarr or Sonarr"),
    ("health", "Radarr/Sonarr health errors and dangers"), ("misscored", "Mis-scored files"),
    ("effrefuse", "Efficient would refuse its own file"),
    ("mislabeled-remux", "Encodes Radarr/Sonarr holds as Remux"),
    ("import", "Files that look broken · import check"), ("language", "Audio language"), ("hdr", "4K HDR"),
    ("group", "Release group stored wrong"), ("legacy-group", "Legacy files with a known group"),
    ("legacy-risk", "Legacy files that score lower after a fix"), ("size", "Files far smaller than usual"),
    ("fileonly", arrtool.FILE_ONLY_SECTION),
    ("unmonitored", "Unmonitored but upgradable"), ("at-quality", "At your quality and still monitored"),
    ("loops", LOOPS_NAME), ("worse", "Had a better copy before"), ("newgroups", "New release groups to place"),
    ("trash", "Differences from TRaSH"), ("dict", "Differences from Dictionarry"),
    ("search", "Searched again and again, nothing better came in"),
    ("held", "Held by the upgrade search's guards"),
    ("lqcand", "Groups that keep sending fakes"),
    ("plex", "Media server out of step with Radarr and Sonarr · Plex, Jellyfin, Emby"),
    ("requests", "Requests not in your media server yet"), ("dubbed", "Dubbed: not in the original language"),
    ("subs", "Foreign-language titles with no subtitle in your language"),
    ("subscore", "Subtitle scores and Bazarr language profiles"),
    ("usenet", "Usenet · SABnzbd, NZBGet"), ("storage", "Duplicates, disk used twice and files in no app"),
    ("unmanaged", "Played by your media server but in no Radarr or Sonarr"),
    ("watch", "Storage ideas from watch history"), ("idle", "Shows still downloading that nobody watches"), ("keep", "Often-watched titles to protect"),
    ("decode", "Files that won't play · integrity scan"),
    ("notify", "Notifications that don't arrive"), ("torrents", "Torrent clients: torrents to tidy"),
    ("tags", "Tags nothing uses"), ("lists", "Import lists: what they add and what gets watched"),
    ("seasons", "New seasons that won't be grabbed"), ("settings", "Settings changed in Radarr/Sonarr"),
    ("safety", "Radarr/Sonarr settings that touch the safety rules"),
    ("setup", "Library setup: anime series type, 4K and 1080p pairs"),
    # 1.1.1: the config review (arrtool config_review): the owner's config against this version
    ("config", CONFIG_REVIEW_NAME),
])
# the To fix tabs: Problems is what's wrong now (it alone counts on the sidebar badge), Suggestions are things worth a
# look, Storage is disk-space ideas (untracked files, duplicates, watch history)
FIX_TABS = collections.OrderedDict([
    ("problems", ("Problems", ("problem", "queue", "drift", "health", "misscored", "effrefuse", "mislabeled-remux",
                               "import",
                               "language", "loops",
                               "usenet", "decode", "safety", "notify"))),
    ("suggestions", ("Suggestions", ("hdr", "group", "legacy-group", "legacy-risk", "size", "fileonly", "unmonitored", "at-quality", "worse", "newgroups",
                                     "trash", "dict", "search", "held", "lqcand", "plex",
                                     # live review core-16: protecting a copy you watch is a suggestion, not storage
                                     "keep", "idle", "requests", "dubbed", "subs", "subscore", "tags", "seasons", "settings", "setup",
                                     "config"))),
    ("storage", ("Storage ideas", ("storage", "unmanaged", "watch", "torrents", "lists"))),
])
# 1.3.0 (M3-5): a Managed library's files under 4K whose name leaves out what the video is (arrtool picture_notes)
PICTURE_NOTES = (
    ("bits10", "with 10-bit x264 video", "Nothing is wrong, and no score changes: Radarr and Sonarr score names, and these names don't "
     "say it. Many TVs and phones can't play 10-bit x264 directly, so your media server converts it. Replace one only if it "
     "plays badly."),
    ("hdr", "under 4K with HDR that their names don't say", "Nothing is wrong, and no score changes: Radarr and Sonarr score names, and "
     "these names leave HDR out. On a TV without HDR the colors can look pale. Put the HDR kind in the app's naming format, "
     "then rename these files, and the formats see it."))
FIX_TAB_OF = {a: t for t, (_, areas) in FIX_TABS.items() for a in areas}
# 1.1.3 (the owner, 2026-12-22): lists of things that are true of the library and need nothing from the owner. They
# stay on To fix with their buttons, last on their tab, but no number counts them: the menu badge, the tabs, Status,
# the weekly report, a new-row alert, a title page's "needs you". The one place that says which: fix_row_fact reads it
# (a row that does need the owner says "needs_you" and counts, such as a held file scored as blocked)
FIX_FACT_AREAS = frozenset({"at-quality", "held", "unmonitored", "fileonly", "legacy-group", "legacy-risk"})
# 1.1.3 (J-02): a path a media server has and no app does, by what the disk says of it
# 1.1.3 (FIX-7): the action first, one a library of the server ({lib}), then what the row's button does ({btn})
MS_STALE_GONE = {True: "In {s}, scan {lib} (⋯ → Scan Library Files), then empty its trash (⋯ → Manage Library → Empty "
                       "Trash). One scan covers every row of that library, and they go at the next check. The files are "
                       "gone: usually old names after a rename.{btn}",
                 False: "In {s}, scan {lib}: the old items go with it (there is nothing else to empty). One scan covers "
                        "every row of that library, and they go at the next check. The files are gone: usually old names "
                        "after a rename.{btn}"}
MS_STALE_UNSURE = ("In {s}, scan {lib}: that clears the old names a rename left, at the next check. A row still "
                   "here after that is a file no Radarr/Sonarr manages. Which one was not checked: that needs the "
                   "media folder (Settings → General → Folders).{btn}")
MS_REFRESH_NOTE = " Refresh in {s} on a row reads that one item again, not the library."
# why a file {s} plays is in no Radarr/Sonarr: (what the row says, what to do). Nothing on these is stale: no Refresh
UNMANAGED_WHY = {
    "no-title": ("no Radarr/Sonarr title has this folder", "Add the title in Radarr or Sonarr if you want it upgraded "
                 "and renamed with the rest. Or keep it as it is and Hide this for good."),
    "not-matched": ("the title is in Radarr/Sonarr, but these files aren't matched to it",
                    "In Radarr/Sonarr, use Manual Import and pick the episodes: these are often specials, or episodes "
                    "numbered another way. Or keep them as they are and Hide this for good."),
    "second": ("maybe a second copy: Radarr/Sonarr has another file for it",
               "Compare the two files first. Radarr/Sonarr manages only its own; the other one takes space and is "
               "never upgraded. Nothing is deleted from here."),
}
SUBS_UNCHECKED = "subtitle files beside the video were not checked"
SUBS_UNCHECKED_FIX = ("Look in its folder first: it may have a subtitle file already. No Bazarr covers this library and its media "
                      "folder can't be read here. To have them checked, set Folders on Settings → "
                      "General, or name the libraries your Bazarr serves (\"instances\" of its block in the config file).")


def bazarr_idle_words(cfg):
    """what to do about a Bazarr that is set up but serves no library (it names none, and which it serves can't be
    told: arrtool.bazarr_serves), "" when there is none"""
    idle = [b for b in arrtool.bazarr_confs(type("M", (), {"c": cfg or {}})()) if isinstance(b, dict)
            and not arrtool.bazarr_serves(cfg or {}, b)[0]]
    return ("" if not idle else f"Your Bazarr{' (' + str(idle[0].get('name')) + ')' if len(idle) > 1 else ''} names no "
            "library: tick the ones it serves on its card (Settings → Integrations → Bazarr).")


FIX_FACT_LABEL = "Good to know, not counted"


def _date_or_none(day):
    """"2027-01-31" as it is, None for anything else (an entry from before 1.3.0 has no day: never a guess)"""
    try:
        return day if isinstance(day, str) and datetime.date.fromisoformat(day).isoformat() == day else None
    except ValueError:
        return None


def style_looks(app, style, came, entry, plays):
    """1.3.0 (M2-6): why a title's Keep or Efficient choice is worth a second look, in words, [] when it isn't. came: the day
    its newest file came in; entry: its overlay.json entry (its day since 1.3.0); plays: watch-audit's word on it
    (quiet_titles' looks: only titles whose plays are known). A show's new episodes replace nothing, so only a movie's
    newer file says that the kept one is gone"""
    out, day, p = [], _date_or_none((entry or {}).get("since")), plays if isinstance(plays, dict) else {}
    if style == "Keep" and app == "radarr" and day and came and came > day:
        out.append(f"another file came in after you chose this ({came})")
    if style == "Keep" and p.get("quiet"):
        out.append("never played" if p["quiet"] == "never" else "no play in the known watch history")
    if style == "Efficient" and "quiet" not in p and _int(p.get("plays")) > 0:
        out.append(f"played {_int(p['plays'])} times, and small on purpose")
    return out


def tab_counts(counts):
    """{area: n} -> {tab: n}, every tab present"""
    out = {t: 0 for t in FIX_TABS}
    for a, n in (counts or {}).items():
        out[FIX_TAB_OF.get(a, "suggestions")] += _int(n)
    return out


# areas whose job already alerts on its own (or that are problems): the hub doesn't alert for them again
# (held: the upgrade search's own preview, read-only; the owner looks when it suits, so the hub never alerts for it)
# (config: the config review only says what the owner's own config could change; never an alert)
# (notify, 1.2.7: a target that takes no message; another alert is no way to say it)
# (worse, idle, 1.3.0: ideas to look at when it suits; never an alert)
FIX_ALERTED = {"problem", "drift", "health", "loops", "worse", "idle", "newgroups", "trash", "dict", "held", "config", "notify"}
FIX_SOURCES = {"import-check": ("import", "language"), "hdr-audit": ("hdr",), "group-audit": ("group", "size"),
               "legacy-groups": ("legacy-group", "legacy-risk"),
               "audit": ("misscored", "fileonly", "unmonitored", "at-quality", "effrefuse"), "queue-clean": ("queue",),
               "search-report": ("search",),
               "scorecard": ("lqcand",), "plex-check": ("plex", "unmanaged"), "sub-audit": ("subs", "dubbed", "subscore"),
               "hygiene-audit": ("tags", "lists", "seasons", "setup"), "arr-settings": ("settings", "safety"),
               "requests-audit": ("requests",), "usenet-audit": ("usenet",),
               "storage-audit": ("storage",), "watch-audit": ("watch", "keep", "idle"), "upgrade-report": ("worse",), "media-check": ("plex", "unmanaged"),
               "torrent-audit": ("torrents",), "integrity-scan": ("decode",)}
LANG_RX = re.compile(r"^(audio is |first audio track is |default audio track is )")   # language_problem() wording
FIX_SETTINGS_PATH = {"Download client": "/settings/downloadclients", "Indexer": "/settings/indexers",
                     "Import list": "/settings/importlists", "Connection": "/settings/connect",
                     "Root folder": "/settings/mediamanagement", "Remote path mapping": "/settings/downloadclients",
                     "General": "/settings/general", "version": "/system/status"}


# ---- 1.0.8: an arr settings change in plain words (To fix → Settings changed in Radarr/Sonarr, Apps → Settings
# changed). Built from the structured change arr-settings keeps (section, what, name, fields, and since 1.0.8 the
# record's protocol and kind); the row's id still hashes arrtool._settings_change_words, the exact text, which stays in
# a fold under the plain words (round 18: plain first, the exact kept), so a row hidden before keeps its id.
SETTINGS_FIELD_WORDS = {
    "enable": "Enabled", "enabled": "Enabled", "enableRss": "RSS", "enableAutomaticSearch": "Automatic Search",
    "enableInteractiveSearch": "Interactive Search", "enableAuto": "Automatic Add",
    "enableAutomaticAdd": "Automatic Add", "searchForMissingEpisodes": "Search for Missing Episodes",
    "searchOnAdd": "Search on Add", "shouldMonitor": "Monitor", "monitor": "Monitor", "implementation": "Type",
    "protocol": "Protocol", "priority": "Priority", "tags": "Tags", "removeCompletedDownloads": "Remove Completed",
    "removeFailedDownloads": "Remove Failed", "downloadClientId": "Download Client",
    "qualityProfileId": "Quality Profile", "rootFolderPath": "Root Folder", "minimumAvailability":
    "Minimum Availability", "seasonFolder": "Season Folder", "seriesType": "Series Type", "listType": "List Type",
    "path": "Path", "accessible": "Reachable", "host": "Host", "remotePath": "Remote Path", "localPath": "Local Path",
    "includeHealthWarnings": "Include Health Warnings", "name": "Name",
    "seedCriteria.seedRatio": "Seed Ratio", "seedCriteria.seedTime": "Seed Time",
    "seedCriteria.seasonPackSeedTime": "Season Pack Seed Time", "onGrab": "On Grab", "onDownload": "On Import",
    "onUpgrade": "On Upgrade", "onRename": "On Rename", "onHealthIssue": "On Health Issue",
    "onHealthRestored": "On Health Restored", "onApplicationUpdate": "On Application Update",
    "onManualInteractionRequired": "On Manual Interaction Required",
    # a provider's own fields (fields.<name>)
    "baseUrl": "URL", "apiPath": "API Path", "apiKey": "API Key", "categories": "Categories",
    "animeCategories": "Anime Categories", "minimumSeeders": "Minimum Seeders", "useSsl": "Use SSL",
    "urlBase": "URL Base", "username": "Username", "password": "Password", "port": "Port",
    "movieCategory": "Category", "tvCategory": "Category", "movieImportedCategory": "Post-Import Category",
    "tvImportedCategory": "Post-Import Category", "recentMoviePriority": "Recent Priority",
    "olderMoviePriority": "Older Priority", "recentTvPriority": "Recent Priority", "olderTvPriority": "Older Priority",
    "initialState": "Initial State", "sequentialOrder": "Sequential Order", "firstAndLast": "First and Last First",
    "contentLayout": "Content Layout", "requiredFlags": "Required Flags", "multiLanguages": "Multi Languages",
    "rejectBlocklistedTorrentHashesWhileGrabbing": "Reject Blocklisted Torrent Hashes While Grabbing",
    "earlyReleaseLimit": "Early Download Limit", "downloadClientPriority": "Download Client Priority",
    # the host settings (Settings → General)
    "bindAddress": "Bind Address", "sslPort": "SSL Port", "enableSsl": "Enable SSL",
    "launchBrowser": "Open Browser on Start", "authenticationMethod": "Authentication",
    "authenticationRequired": "Authentication Required", "analyticsEnabled": "Send Anonymous Usage Data",
    "logLevel": "Log Level", "consoleLogLevel": "Console Log Level", "branch": "Branch",
    "updateAutomatically": "Automatic Updates", "updateMechanism": "Update Mechanism",
    "instanceName": "Instance Name", "applicationUrl": "Application URL", "backupFolder": "Backup Folder",
    "backupInterval": "Backup Interval", "backupRetention": "Backup Retention", "proxyEnabled": "Use Proxy",
    "proxyType": "Proxy Type", "certificateValidation": "Certificate Validation",
    "trustCgnatIpAddresses": "Trust CGNAT IP Addresses"}
SETTINGS_VALUE_WORDS = {"none": "None", "basic": "Basic (browser pop-up)", "forms": "Forms (login page)",
                        "external": "External", "enabled": "Enabled",
                        "disabledForLocalAddresses": "Disabled for Local Addresses", "torrent": "Torrent",
                        "usenet": "Usenet"}
SETTINGS_SECTION_WORDS = {"Download client": "download client", "Indexer": "indexer", "Import list": "import list",
                          "Connection": "connection", "Root folder": "root folder",
                          "Remote path mapping": "remote path mapping", "General": "host settings"}
# the host settings that decide who can open the arr: a change is a Problems row (N7)
SETTINGS_AUTH_FIELDS = ("authenticationMethod", "authenticationRequired", "trustCgnatIpAddresses", "bindAddress")
USENET_CLIENTS = ("sabnzbd", "nzbget", "nzbvortex", "pneumatic", "usenetblackhole", "downloadstation")


def settings_field_words(f):
    """a snapshot field name as the arr's own page labels it: enableRss -> RSS, fields.baseUrl -> URL; an unknown one
    split from camelCase (movieCategory -> Movie category), never blank"""
    f = str(f or "")
    if f in SETTINGS_FIELD_WORDS:
        return SETTINGS_FIELD_WORDS[f]
    last = f[len("fields."):] if f.startswith("fields.") else f
    if last in SETTINGS_FIELD_WORDS:
        return SETTINGS_FIELD_WORDS[last]
    last = last.split(".")[-1] or f or "?"
    w = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", last).replace("_", " ").strip()
    return sentence(w.lower() if not re.search(r"[A-Z]{2}", w) else w) or "?"


def settings_value_words(v):
    """one snapshot value in words: True/False -> on/off, a list joined, an enum as the arr says it"""
    if v is True:
        return "on"
    if v is False:
        return "off"
    if v is None:
        return "(none)"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v[:12]) + (" …" if len(v) > 12 else "") if v else "(none)"
    s = str(v)
    return SETTINGS_VALUE_WORDS.get(s, s) if s else "(empty)"


def settings_safety(c):
    """the safety rule a change touches (N7) -> "usenet", "root", "path", "auth" or None"""
    sec, fields = str(c.get("section") or ""), [x for x in c.get("fields") or [] if isinstance(x, (list, tuple))]
    names = {str(x[0]) for x in fields if x}
    if sec == "Download client" and names & {"removeCompletedDownloads", "removeFailedDownloads"}:
        usenet = str(c.get("protocol") or "").lower() == "usenet" or \
            str(c.get("implementation") or "").lower() in USENET_CLIENTS
        return "usenet" if usenet else None
    if sec == "Root folder":
        return "root"
    if sec == "Remote path mapping":
        return "path"
    if sec == "General" and names & set(SETTINGS_AUTH_FIELDS):
        return "auth"
    return None


SettingsWords = collections.namedtuple("SettingsWords", "what detail why who fix safety exact prowlarr")


def settings_change_facts(c):
    """an arr-settings change's own facts, for its To fix row id (N8): its section, what happened, the record (its
    name; Prowlarr's synced copies share it across the arrs) and each field with its old and new value"""
    c = c if isinstance(c, dict) else {}
    fields = [[str(x) for x in f[:3]] for f in c.get("fields") or [] if isinstance(f, (list, tuple))] \
        if isinstance(c.get("fields"), list) else []
    return [str(c.get("section") or ""), str(c.get("what") or ""), str(c.get("name") or ""), fields]


def settings_change_plain(c, app="radarr"):
    """one arr-settings change in plain words: WHAT changed (headline and "RSS on → off"), WHY it matters, WHO likely
    did it, HOW to fix it, the safety rule it touches (or None) and the exact text (kept in a fold). Every part has a
    words-of-last-resort, so no row is ever blank"""
    c = c if isinstance(c, dict) else {}
    sec, what = str(c.get("section") or "?"), str(c.get("what") or "?")
    name = str(c.get("name") or "?")
    fields = [x for x in c.get("fields") or [] if isinstance(x, (list, tuple)) and len(x) == 3] \
        if isinstance(c.get("fields"), list) else []
    try:
        exact = arrtool._settings_change_words(dict(c, section=sec, what=what, name=name))
    except (IndexError, TypeError, KeyError):      # a hand-edited report: its readable fields only, never an error
        exact = arrtool._settings_change_words(dict(c, section=sec, what=what, name=name, fields=fields))
    appn = APP_NAMES.get(str(app or ""), "Radarr/Sonarr")
    noun = SETTINGS_SECTION_WORDS.get(sec, sec.lower() if sec != "?" else "setting")
    chg = {str(f): (o, n) for f, o, n in fields}
    detail = "; ".join(f"{settings_field_words(f)} {settings_value_words(o)} → {settings_value_words(n)}"
                       for f, o, n in fields[:12]) + (f"; and {len(fields) - 12} more" if len(fields) > 12 else "")
    prowlarr = sec == "Indexer" and name.endswith(" (Prowlarr)")
    safety = settings_safety(c)
    secret = any("(set)" in (str(o), str(n)) for _, o, n in fields)
    why, who, fix = "", "", ""
    if sec == "version":
        head = f"{appn} updated: {name}"
        why = (f"An update can change {appn}'s settings and defaults. Optimizearr checks the version before every "
               "change and waits on one it hasn't been tested with.")
        who = f"{appn}'s own updater, or a new container image."
        fix = ("Nothing to do if you meant to update. If a change is refused after it, Config check on Status says "
               "whether this version is tested yet.")
    else:
        searches = [chg.get(k) for k in arrtool.SETTINGS_SEARCH_FIELDS]
        if what == "added":
            head = f"{sentence(noun)} added: {name}"
        elif what == "removed":
            head = f"{sentence(noun)} removed: {name}"
        elif sec == "Indexer" and all(s and s[1] is False for s in searches):
            head = f"Indexer {name}: switched off for all searching"
            detail = "RSS, Automatic Search and Interactive Search all on → off" + (
                "; " + "; ".join(f"{settings_field_words(f)} {settings_value_words(o)} → {settings_value_words(n)}"
                                 for f, o, n in fields if f not in arrtool.SETTINGS_SEARCH_FIELDS)
                if len(fields) > 3 else "")
        elif sec == "Indexer" and all(s and s[1] is True for s in searches):
            head = f"Indexer {name}: switched back on for searching"
        elif "enable" in chg and isinstance(chg["enable"][1], bool) and len(chg) == 1:
            head = f"{sentence(noun)} {name}: switched {'on' if chg['enable'][1] else 'off'}"
        elif what == "changed" and fields:
            head = ("Host settings: " if sec == "General" else f"{sentence(noun)} {name}: ") + (
                f"{settings_field_words(fields[0][0])} changed" if len(fields) == 1 else
                f"{plural(len(fields), 'setting')} changed")
        else:
            head = f"{sentence(noun)} {what}: {name}"
        why = {
            "Indexer": f"Indexers are where {appn} looks for releases: one turned off or changed finds fewer "
                       "releases, for new titles and for the upgrade search alike.",
            "Download client": f"{appn} sends every grab to a download client: one turned off or changed can stop "
                               "downloads or their import.",
            "Import list": "Import lists add titles on their own: a change here changes what gets added, and "
                           "whether it is monitored and searched.",
            "Connection": f"Connections tell other apps (a media server, a chat) what {appn} grabbed and imported: "
                          "one off or changed means a server may not be told to scan.",
            "General": f"Host settings decide how {appn} is reached, logged, backed up and updated.",
        }.get(sec, f"A change in {appn}'s settings changes how it finds, grabs or imports.")
        if sec == "Indexer" and searches and all(s and s[1] is False for s in searches):
            why = (f"{appn} no longer searches this indexer at all, for new titles or upgrades.")
        if prowlarr:
            who = ("Probably Prowlarr: it keeps the indexers named “(Prowlarr)” in step with its own list. "
                   + ("Prowlarr turns an indexer off in the apps after it fails again and again, so this may have "
                      "happened on its own." if all(s and s[1] is False for s in searches) or
                      ("enable" in chg and chg["enable"][1] is False) or what == "removed" else
                      "A change to the indexer or its sync profile in Prowlarr shows up here after its next sync."))
            fix = ("Change Prowlarr's indexers in Prowlarr, not in Radarr/Sonarr: Prowlarr puts its own values back over "
                   "a change made in Radarr/Sonarr. If it is failing, test it in Prowlarr. To turn it back on, enable it "
                   "there, then Sync now on Indexers → Prowlarr sync.")
        else:
            who = (f"Someone in {appn}'s settings, an update, or another tool that changes them (Recyclarr, "
                   "Profilarr, a script).")
            where = {"Indexer": "Settings → Indexers", "Download client": "Settings → Download Clients",
                     "Import list": "Settings → Import Lists", "Connection": "Settings → Connect",
                     "General": "Settings → General"}.get(sec)
            fix = ("Nothing to do if you made this change. If you didn't, set it back in Radarr/Sonarr"
                   + (f" ({where})." if where else "."))
        if safety == "usenet":
            rf, rc = chg.get("removeFailedDownloads"), chg.get("removeCompletedDownloads")
            sw = [(lbl, v[1]) for lbl, v in (("Remove Completed", rc), ("Remove Failed", rf)) if v]
            if sw and all(isinstance(x, bool) for _, x in sw) and len({x for _, x in sw}) == 1:
                head = (f"Usenet client {name}: {' and '.join(lbl for lbl, _ in sw)} turned "
                        f"{'on' if sw[0][1] else 'off'}")
            parts = []
            if rf:
                parts.append("With Remove Failed on, Radarr/Sonarr deletes a failed Usenet download's files from the client, "
                             "and a blocklisted download counts as failed." if rf[1] is True else
                             "With Remove Failed off, failed Usenet downloads stay in the client until you remove "
                             "them.")
            if rc:
                parts.append("With Remove Completed on, Radarr/Sonarr removes a Usenet download from the client once it is "
                             "imported, its files with it." if rc[1] is True else
                             "With Remove Completed off, imported Usenet downloads stay in the client's complete folder "
                             "until you or the client clean them up.")
            parts.append("That is Radarr/Sonarr's doing: Optimizearr never blocklists or deletes a Usenet download and "
                         "leaves the Usenet complete and incomplete folders alone, so check this is what you want.")
            why = " ".join(parts)
            fix = ("If you didn't mean it, set it back in Radarr/Sonarr (Settings → Download Clients, the client's Remove "
                   "Completed and Remove Failed).")
        elif safety == "root":
            why = (f"A root folder is where {appn}'s files live. Quarantine, Leaving Soon, the folder mappings and "
                   "the disk checks all work from these paths: a folder added, removed or moved changes what they "
                   "see, and titles in a removed one are left with no home.")
            fix = ("Check the folder in Radarr/Sonarr (Settings → Media Management → Root Folders) and that the library "
                   "still finds its files, then press Check apps again on Apps.")
        elif safety == "path":
            why = (f"A remote path mapping tells {appn} where the download client's files are on its own disk. A wrong "
                   "one stops imports, and Optimizearr's download checks (the Usenet and cross-seed guards, "
                   "quarantine) match files by these paths too.")
            fix = ("Check the mapping in Radarr/Sonarr (Settings → Download Clients → Remote Path Mappings): Host is the "
                   "client's host as Radarr/Sonarr calls it, Remote Path the client's own folder, Local Path the same "
                   "folder as Radarr/Sonarr sees it.")
        elif safety == "auth":
            why = (f"These settings decide who can open {appn} without a password. Loosened (None, or Disabled for "
                   "Local Addresses on a server others can reach), anyone who can reach its address can change "
                   "everything, the settings Optimizearr changes included.")
            fix = ("If you didn't do it, set it back in Radarr/Sonarr (Settings → General → Security) and change the "
                   "password and the API key there (then save the new key on Settings).")
    if secret:
        why += " Passwords and keys are never kept, so a changed one shows only as (set)."
    return SettingsWords(head[:300], detail[:400], why.strip(), who, fix, safety, exact, prowlarr)


def settings_ours_words(ours):
    """a change the tool made itself, in words for Filed as fine: "Made by Optimizearr at 2026-12-14 09:12 (Keep it
    fixed)" """
    if not isinstance(ours, dict):
        return ""
    via = str(ours.get("via") or "")
    how = ("Keep it fixed" if via == "keep-fixed" else "Set the suggested priorities…" if via == "indexer-suggested"
           else "a fix button on Apps or Indexers")
    return f"Made by Optimizearr at {when_plain(ours.get('at'))} ({how}). Nothing to do."


# a request the arr counts as not out yet (requests-audit's blocker): folded into one line per library
REQUEST_UNRELEASED_RX = re.compile(r"not released yet|not yet released|not available yet|not aired yet|"
                                   r"no episode has aired yet", re.I)
# a request waiting for approval in Seerr: what to do about it (A29)
REQUEST_APPROVAL_FIX = ("Approve it or decline it in Seerr (Requests). Once it is approved, Seerr sends it to Radarr/Sonarr. "
                        "Nothing here changes it.")


def request_blocker_words(text, lib=None):
    """requests-audit's blocker in words: its library left out when the row names it already ("radarr: …"), "not a
    sweep target" said as what it means"""
    t = str(text or "")
    if lib and t.startswith(f"{lib}: "):
        t = t[len(lib) + 2:]
    t = re.sub(r"\bnot a sweep target\b:?\s*", "the upgrade search skips it: ", t)
    return t


# To fix → Replaced with worse, or back and forth: the advice; its steps, with links, are under it wherever the row
# is shown (the list, Review one by one, the title page)
LOOP_FIX = ("Pick a release yourself, keep the copy you have, or let the upgrade search skip it for a while. It was replaced "
            "with a worse copy, or swapped back and forth.")
LOOP_FIX_SKIPPING = ("Pick one release with Interactive Search, keep the copy you have, or press Stop skipping to let the "
                     "search try again. It was replaced with a worse copy, or swapped back and forth, and the upgrade "
                     "search is skipping it now.")


# 1.0.8 building block 7: a sub-audit row from a report before 1.0.8 names no files, so a per-file button (a later
# package's) is offered only from the next check on; this is what such a row says in its place
SUB_FILES_OLD = ("This check's report is from before 1.0.8 and names no files for this row: its per-file buttons "
                 "show after the next check (Check again).")


def sub_row_files(r):
    """a sub-audit row's per-file entries, checked -> [(file id, stored release group, season or None)], or None for
    a row from a report before 1.0.8 (no "file_rows": no per-file button until the next check, SUB_FILES_OLD)"""
    ents = r.get("file_rows") if isinstance(r, dict) else None
    if not isinstance(ents, list):
        return None
    out = []
    for x in ents[:arrtool.SUB_FILES_MAX]:
        if not isinstance(x, dict):
            continue
        fid, sn = x.get("file_id"), x.get("season")
        if not isinstance(fid, int) or isinstance(fid, bool) or fid <= 0:
            continue
        sn = sn if isinstance(sn, int) and not isinstance(sn, bool) and sn >= 0 else None
        out.append((fid, str(x.get("group") or "")[:100], sn))
    return out


def sub_row_parts(r):
    """the (season, episode) of each of a sub-audit row's files (file_part's); no episode where the check didn't know it
    (a name without one, or a report from before 1.1.6)"""
    def num(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
    return [(num(x.get("season")), num(x.get("episode"))) for x in _lst(r.get("file_rows"))[:arrtool.SUB_FILES_MAX]
            if isinstance(x, dict)]


def sub_row_episodes(r):
    """a To fix row's line naming its episodes, when the check knows every one of them (at most 12 named), else []"""
    ps = sorted(set(sub_row_parts(r)), key=lambda p: (p[0] or 0, p[1] or 0))
    if not ps or r.get("files_more") or any(s is None or e is None for s, e in ps):
        return []
    more = f" and {len(ps) - 12} more" if len(ps) > 12 else ""
    return [("Episode: " if len(ps) == 1 else "Episodes: ") + ", ".join(f"S{s:02d}E{e:02d}" for s, e in ps[:12]) + more]


SUBS_OLD_REPORT = ("Press Check again to sort these: the list is from an older Subtitle check that couldn't tell a dub from a "
                   "foreign original.")


# a title that already ends in its year ("Invasion (2021)", as Sonarr names a remake): the year is never added again
_TITLE_YEAR_RX = re.compile(r"\(\d{4}\)\s*\Z")


def season_suffix(season):
    """review 6 (F2 10): a season as every list writes it, " S02" (two digits, " Specials" for 0); "" when it isn't a
    season number. One form on every page (Mis-scored, What if, Activity, the upgrade search's give-ups)"""
    if isinstance(season, bool):
        return ""
    if isinstance(season, str) and re.match(r"^\d{1,4}\Z", season.strip()):
        season = int(season.strip())
    if isinstance(season, int):
        return " Specials" if season == 0 else f" S{season:02d}"
    return ""


def title_words(title, year=None, season=None, episode=None):
    """one title as every list writes it: "Film (2020)", "Show S02", "Show · S02E04". The year is added only when
    the title doesn't end in one already, and never beside a season or an episode"""
    t = str(title if title not in (None, "") else "?")
    m = re.match(r"^(.*\S) (S\d{1,4}E\d{1,4})\Z", t)
    if m:                       # an episode already names its season: "Stick · S02E03", never "Stick S02E03 S02"
        return f"{m.group(1)} · {m.group(2)}"
    if episode and re.match(r"^S\d{1,4}E\d{1,4}\Z", str(episode)):
        return f"{t} · {episode}"
    if isinstance(season, int) and not isinstance(season, bool):
        return t + (" Specials" if season == 0 else f" S{season:02d}")
    if year and not _TITLE_YEAR_RX.search(t):
        t += f" ({year})"
    return t


_EPISODE_IN_NAME_RX = re.compile(r"(?<![A-Za-z0-9])[Ss](\d{1,4})[Ee](\d{1,4})(?!\d)")


def episode_of(name):
    """"S19E04" from a file name that carries it ("Show - S19E04 - Title.mkv", "show.s19e04.mkv"), else "" """
    m = _EPISODE_IN_NAME_RX.search(str(name or ""))
    return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}" if m else ""


def _title(x):
    return title_words(x.get("title"), x.get("year"), x.get("season"))


# a folder below a title's own: "Season 4", "S04", "Specials" … (the same rule as arrtool's title_folder: To fix's
# Add to… ids depend on both agreeing)
_SEASON_DIR_RX = re.compile(r"^(season ?\d+|specials|s\d{1,3}|extras|featurettes|subs)\Z", re.I)
# Storage → Copies only, a Sonarr series' folder: "{Series} Season 4", stripped only when {Series} is the parent
# folder's own name (so "Open Season 2006" stays a title)
_SERIES_SEASON_DIR_RX = re.compile(r"^(.*\S)[ ._-]+season[ ._-]?\d+\Z", re.I)


STORAGE_KINDS = {"untracked": "not in any app", "not_linked": "stored twice"}
# the To fix row when quarantine is on but a media mount is read-only (the image's templates mount media read-only by
# default; the owner changes it)
def quarantine_mount_fix(roots):
    where = ", ".join(roots) or "/host/media"
    return (f"Make the mount at {where} read/write. Unraid: Docker → optimizearr → Edit → that path's Access Mode → "
            "Read/Write, then Apply. Docker compose: drop :ro from that volume. Kubernetes: media.readOnly: false. "
            "Only quarantine needs it: the Storage check, Torrent check and Integrity scan only read.")
_HOST_PREFIX = re.compile(r"^/host/")


def wbr_path(p):
    """a path or release name escaped, with a line-break chance after each / and between a name's parts (so a phone
    breaks it between words, not inside them): wrap_path, the one break helper (review5-crowding: codec tokens such
    as "x264" and "H.264" and the -GROUP suffix stay whole)"""
    return wrap_path(p)


# 1.2.6: what to do about folders a check could not read (Storage, To fix)
UNREAD_FIX = ("Let the container's user read them (the container's PUID and PGID), check that their disk or mount is there, then "
              "run the check again.")


def short_path(p):
    """a path as the owner knows it: the container's /host/ mount prefix dropped (/host/media/tv/X -> media/tv/X)"""
    return _HOST_PREFIX.sub("", str(p or ""))


def title_folder(path):
    """the folder a file belongs to as a title: /tv/Show/Season 1/x.mkv -> /tv/Show; /movies/Film (2020)/f.mkv ->
    /movies/Film (2020). 1.1.3 (MEDIA-9): arrtool's own rule ("Show Season 4" and "Show Specials" in "Show" too)"""
    return arrtool.title_folder(path)


# a Storage ideas row's id: its library names, then its kind and the hash of its folder (or, before 1.0.8, its one file)
STORAGE_ROW_RX = re.compile(r"^storage:.*:((?:untracked|not_linked)[a-z-]*:[0-9a-f]{16})\Z", re.S)
FOLDER_ROW_RX = re.compile(r"^storage:.*:((?:untracked|not_linked)-dir:[0-9a-f]{16})\Z", re.S)


# a media server's address from Settings → Integrations, the whole value: scheme://host[:port] and an optional path
MS_BASE_RX = re.compile(r"https?://[^/\s'\"<>]+(?:/[^\s'\"<>?#]*)?\Z")


def ms_search_links(title, bases):
    """[(media server, its own search page for a title)], for each one set up under Settings → Integrations (bases:
    ms_search_bases). The address is the one Optimizearr uses, which may not open from the owner's browser"""
    q, out = urllib.parse.quote(str(title or "")[:200]), []
    for name, url in bases or []:
        url = str(url or "")
        if MS_BASE_RX.match(url):
            out.append((name, f"{url}/web/index.html#!/search?query={q}" if name == "Plex" else
                        f"{re.sub(r'/emby$', '', url, flags=re.I)}/web/index.html#!/search.html?query={q}"
                        if name == "Emby" else f"{url}/web/#/search.html?query={q}"))
    return out


def queue_app(r, libs=None):
    """1.3.0 (opt-1018): the app a queued download is in, by its own name (the queue report's, the config's, or the
    library name's); "Radarr/Sonarr" when none says it"""
    n = str(r.get("instance") or "").lower()
    a = str(r.get("app") or ((libs or {}).get(r.get("instance")) or {}).get("app") or
            next((x for x in ("radarr", "sonarr", "lidarr") if n.startswith(x)), ""))
    return a.capitalize() if a in ("radarr", "sonarr", "lidarr") else "Radarr/Sonarr"


def queue_fix_words(app, can):
    """a download waiting for a person on To fix: what to do, in its own app's words. can: the row has Import…"""
    end = f" It finished downloading, but {app} didn't import it."
    return (("Press Import…: it shows what it would import and asks first." if can else
             f"Do the import by hand in {app}: Activity → Queue → Manual Import.") + end)


def path_id(path):
    """a folder or file as part of a row's id"""
    return hashlib.sha1(path.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def title_folder_before(path):
    """title_folder as it was before 1.1.3: a row's earlier id, so a Hide carries over ("was")"""
    d = os.path.dirname(path.rstrip("/"))
    while _SEASON_DIR_RX.match(os.path.basename(d)) and os.path.dirname(d) not in ("", "/"):
        d = os.path.dirname(d)
    return d


# 1.1.3 (MEDIA-3): what is known of a file no app has, and the one advice for each. Only "second" is ever something to
# remove; every other answer is "may be your only copy"
UNTRACKED_WHY = {
    "second": ("Radarr/Sonarr keeps another copy of {it}",
               "Play the kept file first. If it is fine, remove {copy}: {how}."),
    "not-matched": ("the title is in Radarr/Sonarr, but another copy of {it} was not proven: may be your only copy",
                    "Use Manual Import in Radarr/Sonarr and pick the movie or the episodes (they are often specials, or "
                    "numbered another way). Or keep them as they are and Hide this for good. Don't delete these: "
                    "they can be another cut, a sequel or an episode you have nowhere else."),
    "no-title": ("no Radarr/Sonarr title has this folder: may be your only copy",
                 "Add the title in Radarr or Sonarr if you want it upgraded and renamed with the rest. Or keep it as it is "
                 "and Hide this for good. Don't delete these: no app has another copy."),
    "": ("may be your only copy: this check didn't look for another one",
         "Press Check again first: this list is from an older version, which didn't look closely enough for another copy. "
         "The next check says it for each file. Don't delete these until then."),
}
UNTRACKED_KIND = {"second": "second copy", "not-matched": "not matched", "no-title": "not in any app", "": "not in any app"}


def hdr_fix_groups(hd):
    """the 4K HDR check's report as To fix rows: [(library, row id part, season, problems text, [its files' rows])].
    A title's (or season's) files with the same problems are one row; one id per row: a season's files can share a
    range with different problems (a 1920x1080 and a 1920x1040 file labeled 2160p). 1.3.0 (F2-3): a title is the app's
    own id, so two movies of one name are two rows; a report without ids keeps the name (hdr_fix_was: the ids before)"""
    out = []
    insts = (hd or {}).get("instances") if isinstance(hd, dict) else None
    for n, v in sorted(insts.items() if isinstance(insts, dict) else []):
        seen = collections.OrderedDict()
        for r in (v.get("rows") or []) if isinstance(v, dict) and isinstance(v.get("rows"), list) else []:
            if not isinstance(r, dict) or r.get("sdr"):    # 1.1.3: an upscale or an SDR release, as it was picked
                continue
            k = (f"i{_int(r['item_id'])}" if _int(r.get("item_id")) > 0 else _key(r.get("title")),
                 r.get("season") if isinstance(r.get("season"), int) else None, "; ".join(_strs(r.get("problems"))))
            seen.setdefault(k, []).append(r)
        ids = set()
        for (t, sn, pr), rs in seen.items():
            hid = f"{t}|{sn}|{rs[0].get('range')}"
            if hid in ids:
                hid += "|" + hashlib.sha1(pr.encode("utf-8", "replace")).hexdigest()[:8]
            ids.add(hid)
            out.append((n, hid, sn, pr, rs))
    return out


def hdr_fix_was(groups):
    """{(library, row id part): the part that row had before 1.3.0}, for hdr_fix_groups' rows: the name in place of the
    app's id, one row for every title of that name with the same problems. A Hide of that row carries over to each"""
    out, one, ids = {}, {}, set()
    for n, hid, sn, pr, rs in groups:
        t = _key(rs[0].get("title"))
        old = one.get((n, t, sn, pr))
        if old is None:
            old = f"{t}|{sn}|{rs[0].get('range')}"
            if (n, old) in ids:
                old += "|" + hashlib.sha1(pr.encode("utf-8", "replace")).hexdigest()[:8]
            ids.add((n, old))
            one[(n, t, sn, pr)] = old
        if old != hid:
            out[(n, hid)] = old
    return out


def hdr_fix(problems, blocked=None):
    """a 4K HDR row's What to do. blocked: why Set to …p… isn't offered on this row (a library the rule leaves out)"""
    p = " ".join(problems)
    if "not a 4K file" in p:
        m = re.search(r"the video is (\d+x\d+)", p)
        res = arrtool.measured_res({"resolution": m.group(1)}) if m else 0
        to = f"{res}p" if res in (1080, 720, 480) else "its real size"
        if blocked:
            return ("Use Interactive Search for a real 4K copy and grab one anyway: Radarr/Sonarr may mark them as no "
                    f"upgrade. It counts this smaller video as 4K, and Set to {to}… isn't offered here: {blocked}.")
        # V5: the same words whatever the size (the row's button names it), so one What to do covers the rows
        return ("Press the row's Set to button: it corrects the label to the size the video really is, and asks first. "
                "Radarr/Sonarr counts this smaller video as 4K. Or, for a real 4K copy, use Interactive "
                "Search and grab one anyway. Radarr/Sonarr may mark them as no upgrade.")
    if "no HDR10 fallback" in p:
        return "Search for a release with an HDR10 base layer (DV+HDR10). It plays everywhere. DV-only does not."
    if "generated" in p:
        return "It plays as it is. For a studio HDR release instead, Interactive Search shows what there is."
    return ("Nothing has to be done: this check can't tell whether an HDR release exists. Interactive Search shows what "
            "there is.")


def hdr_words(pr):
    """a 4K HDR row's problems as To fix says them: a report from before 1.1.3 claimed an HDR release it never
    looked for"""
    return str(pr).replace("SDR at 2160p: an HDR release likely exists", "SDR at 2160p: the file has no HDR")


def hdr_counts(problems):
    """does a 4K HDR row ask for something? Dolby Vision with no fallback plays wrong on many screens, and a wrong 4K
    label misleads Radarr/Sonarr; a plain SDR file or generated HDR plays fine, so its row is a note"""
    p = " ".join(problems)
    return "no HDR10 fallback" in p or "not a 4K file" in p


def size_row_words(r, gname):
    """a Files far smaller than usual row's one line: its size and the usual one it was measured against. A row from a report
    before 1.1.3 says that report's comparison was cruder"""
    what = f"{r.get('res')}p {r.get('codec')}, {plural(_int(r.get('n')), 'file')}"
    if r.get("norm") == "show":
        return f"{r.get('gbh')} GB/h; this show's other {gname} files are usually {r.get('median')} GB/h ({what})"
    of = {"animation": " animation", "live action": " live action"}.get(str(r.get("of") or ""), "")
    old = "" if r.get("norm") else (". This check is from an older version that measured cartoons and short clips "
                                    "against everything else: run it again first")
    if str(r.get("group_name") or r.get("group") or "").upper() in LEGACY_GROUPS:
        # LOOK-12: a legacy label is this tool's own, not a group: say what the files are
        cod = {"LEGACY265": "x265 ", "LEGACY264": "x264 "}.get(str(r.get("group_name") or r.get("group")).upper()[:9], "")
        return (f"{r.get('gbh')} GB/h; your older{of} {cod}imports ({gname}) are usually {r.get('median')} GB/h "
                f"({what}){old}")
    return f"{r.get('gbh')} GB/h; {gname}{of} is usually {r.get('median')} GB/h ({what}){old}"


# ================================================================= logs
STATE_WRITE_ERRORS = {}        # path -> why the service could not write it (a full or read-only disk); see tick()
STATE_WRITE_AT = {}            # path -> when it last failed (monotonic seconds)
STATE_WRITE_RECENT = 300       # a failed save this new still explains another action's failure (disk_full_words)
DISK_FULL_ERRNOS = {errno.ENOSPC, errno.EROFS, getattr(errno, "EDQUOT", errno.ENOSPC)}


def disk_full_words(e):
    """a failed action's words when the disk that holds /config is full or read-only (the service log, where the
    usual words send you, can't be written then either); "" otherwise"""
    why = None
    if isinstance(e, OSError) and e.errno in DISK_FULL_ERRNOS:
        why = e.strerror or os.strerror(e.errno)
    else:
        with STATE_WRITE_LOCK:
            now = time.monotonic()
            # 1.1.3: only a save that failed just now; an older one isn't why this action failed
            bad = sorted((p, w) for p, w in STATE_WRITE_ERRORS.items()
                         if now - STATE_WRITE_AT.get(p, now) <= STATE_WRITE_RECENT)
        if bad:
            why = str(bad[0][1])[:120]
    if why is None:
        return ""
    return (f"This action failed: the disk that holds /config is full or read-only ({why}). Free some space (or fix "
            "its permissions), then press it again. Nothing more was sent.")
STATE_WRITE_LOCK = threading.Lock()


def note_write(path, err=None):
    """a state or log write failed (err) or worked again: a full disk must not stop the service, so the failure is
    kept here and shown as a problem (and alerted) instead of raised"""
    with STATE_WRITE_LOCK:
        if err is None:
            STATE_WRITE_ERRORS.pop(path, None)
            STATE_WRITE_AT.pop(path, None)
        else:
            STATE_WRITE_ERRORS[path] = str(err)[:200]
            STATE_WRITE_AT[path] = time.monotonic()


STATE_PROBE_NAME = ".save-check"
STATE_PROBE_BYTES = 64 * 1024


def can_save_again(path):
    """whether a file whose save failed can be saved now: the file itself opens for writing when it is there (nothing
    is written to it), and its folder takes a small new file (removed again)"""
    probe = os.path.join(os.path.dirname(path) or ".", STATE_PROBE_NAME)
    try:
        if os.path.exists(path):
            with open(path, "r+b"):
                pass
        try:
            with open(probe, "wb") as fh:
                fh.write(b"\0" * STATE_PROBE_BYTES)
        finally:
            if os.path.exists(probe):
                os.remove(probe)
    except OSError:
        return False
    return True


class RotatingLog:
    """append-only log file, rotated at about 5 MB, 3 old copies kept (<job>.log.1 .. .3)"""

    def __init__(self, path, max_bytes=LOG_MAX, keep=LOG_KEEP):
        self.path, self.max_bytes, self.keep = path, max_bytes, keep
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def _rotate(self):
        for i in range(self.keep - 1, 0, -1):
            if os.path.exists(f"{self.path}.{i}"):
                os.replace(f"{self.path}.{i}", f"{self.path}.{i + 1}")
        os.replace(self.path, f"{self.path}.1")

    def write(self, text):
        text = arrtool._redact_known(text)          # no key or password this service knows reaches a log file
        with self.lock:
            try:
                if os.path.exists(self.path) and os.path.getsize(self.path) >= self.max_bytes:
                    self._rotate()
                with open(self.path, "a", encoding="utf-8", errors="replace") as fh:
                    fh.write(text)
            except OSError as e:               # a full or read-only disk: shown as a problem, never raised
                note_write(self.path, e)
                return
            note_write(self.path)


# who requested a title, as a log line, a report or a saved note from before 1.2.4 names them
_NAMED_RXS = ((re.compile(r"(\brequested (?:\d{4}-\d\d-\d\d|\?)?) by .*(?=; Seerr: )"), r"\1"),
              (re.compile(r"\brequested by (?!someone whose requests stay(?:$|[;,)]))[^\n]+"),
               "requested by someone whose requests stay"),
              (re.compile(r"(\bthat gets only )[^\n]+('s Leaving Soon notice)"), r"\1one requester\2"),
              (re.compile(r"(\bonly the Leaving Soon notice for )[^\n]+?(?= \(old copy in |$)", re.M), r"\1one requester"),
              # the hash of a name is as good as the name to someone who can guess it
              (re.compile(r"(\bLEAVING SOON FOR )[0-9a-f]{16}(?=:)"), r"\1one requester"),
              (re.compile(r"(\brequester notice )[0-9a-f]{16}\b"), r"\1sent"))


def typed_url_check(label, u, saved=None):
    """an address somebody types into a form (1.2.4): ValueError names the fault, never what was typed. Only for forms:
    _url_ok also sifts addresses that were saved or found before. None of the refused ones ever worked: the app's own
    path is added at the end, so it lands behind a ? or a #. saved: the address the config holds now: one that came back
    as it is passes, so an old one never blocks saving the form's other fields"""
    u = str(u or "")
    if u and re.sub(r"[\r\n]", "", u).strip().rstrip("/") == re.sub(r"[\r\n]", "", str(saved or "")).strip().rstrip("/"):
        return
    say = None
    if re.search(r"\s", u) or not u.isprintable():
        say = "there is a space or a character that doesn't show in it"
    elif "?" in u or "#" in u:
        say = "leave out the part from the ? or # on. A key doesn't go in an address: it has its own field on Settings → Keys"
    else:
        try:
            port = urllib.parse.urlsplit(u).port
        except ValueError:
            port = 0
        if port == 0:
            say = "the host or the port isn't valid. A port is a number from 1 to 65535"
    if say:
        raise ValueError(f"{label}: {say}")


def no_names(t):
    """a line without the name of who requested a title (1.2.4): names show only to the owner's login, and a log, a
    report and a saved note are read by others too"""
    t = str(t)
    if "request" in t or "Leaving Soon notice" in t or "LEAVING SOON FOR" in t:
        for rx, to in _NAMED_RXS:
            t = rx.sub(to, t)
    return t


# a review card: its place, and the row on it (review_row_id), so an answer knows which one it was
REVIEW_BACK_RX = re.compile(r"^/fix/review\?area=([a-z-]{1,40})&i=(\d{1,5})(?:&row=([0-9a-f]{12}))?\Z")
# the Leaving Soon rules that hold people's names
LS_PEOPLE_RULES = ("keep_requested_by", "skip_requesters", "favorites_users", "require_all_users_watched")
LS_SOMEONE = "someone the owner named"


def ls_rules_unnamed(rules):
    """{library: its Leaving Soon rules}, the people a rule names left out: that there is such a rule still shows"""
    return {n: {k: [LS_SOMEONE] if k in LS_PEOPLE_RULES and v and v != "all" else v for k, v in lib.items()}
            for n, lib in rules.items()}


def edits_unnamed(edits):
    """staged edits for /api/changes, which others than the owner read too: the people an imported Leaving Soon rule names
    left out. A copy: the plan is compared with the edits as they are"""
    out = copy.deepcopy(edits)
    for e in out if isinstance(out, list) else ():
        ls = ((e.get("blocks") if isinstance(e, dict) else None) or {}).get("leaving_soon")
        libs = ls.get("libraries") if isinstance(ls, dict) else None
        if isinstance(libs, dict):
            ls["libraries"] = {n: ls_rules_unnamed({n: v})[n] if isinstance(v, dict) else v for n, v in libs.items()}
    return out


def tail(path, n=30, size=64 * 1024):
    """the last n lines of a file (from its last `size` bytes), secrets blanked and requesters' names left out"""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - size))
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [SECRET_RX.sub("[redacted]", no_names(x)) for x in lines[-n:]]


SUMMARY_STARTS = ("SAFETY STOP", "FLEET:", "QUEUE CLEAN:", "UPGRADE REPORT:", "IMPORT CHECK:", "TRASH WATCH:", "CRASHED:",
                  "TIMED OUT:", "PLEX CHECK:", "PLEX SNAPSHOT:", "PLEX ADDEDAT:", "SUB AUDIT:", "REQUESTS AUDIT:",
                  "USENET AUDIT:", "STORAGE AUDIT:", "WATCH AUDIT:", "DICT WATCH:", "AUDIT:", "KEEP IT FIXED:",
                  "INDEXER TEST:", "EARLY FAKES:")


def summary_of(lines):
    # a command's own summary line starts the line; queue rows and release names never do (they are indented)
    for line in reversed(lines):
        if line.startswith(SUMMARY_STARTS):
            return no_names(SECRET_RX.sub("[redacted]", line.strip()))[:200]
    marks = ("VERIFY PASSED", "VERIFY FAILED", "VERIFY WAITING", "VERIFY NOT NEEDED", "DRIFT WAITING", "DRIFT:", "no drift", "POST-APPLY CHECKS FAILED", "GROUPS REPORT:", "STOP:", "DOCTOR",
             "report:", "repaired", "sweep run finished")
    lines = list(lines)
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i]
        if any(m in line for m in marks):
            out = line.strip()
            if out.endswith(":"):        # "DRIFT:" alone heads its list: show what follows, not just the heading
                rest = [x.strip() for x in lines[i + 1:i + 4] if x.startswith((" ", "\t")) and x.strip()]
                out = (out + " " + "; ".join(rest)) if rest else out
            return no_names(SECRET_RX.sub("[redacted]", out))[:200]
    return no_names(SECRET_RX.sub("[redacted]", next((x.strip() for x in reversed(lines) if x.strip()), "")))[:200]


def only_unreachable(summary):
    """a drift summary ("DRIFT: a; b") whose every item is a library it couldn't reach: a connection problem, not
    formats that differ"""
    s = str(summary or "")
    s = s[len("DRIFT:"):] if s.startswith("DRIFT:") else s
    items = [x.strip() for x in s.split(";") if x.strip()]
    return bool(items) and all("not reachable" in x for x in items)


# a job's last line when the app it needs didn't answer at all (off, restarting): not a refusal, not a wrong answer
NO_ANSWER_RX = re.compile(r"connection refused|timed out|timeout|connection reset|remote end closed|no route to host|"
                          r"name or service not known|temporary failure in name|HTTP 50[234]\b|not reachable", re.I)


# a run that did its work except for what it couldn't read ("0 put back; 1 could not be read (looked at again next run)").
# A write that failed in the same run is said as it always was
_UNREAD_RX = re.compile(r"\b\d+ could not be read \(looked at again next run\)|: a server could not be read")


def no_answer_kind(summ):
    """why a failed run's last line says an app didn't answer: "app" (the one the job needs), "unread" (a part it
    couldn't read), or "" when it says anything else"""
    s = str(summ or "")
    return "app" if NO_ANSWER_RX.search(s) else "unread" if _UNREAD_RX.search(s) and " FAILED" not in s else ""


_VERIFY_DOWN_RX = re.compile(r"^\s*FAIL\s+([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): configured but not reachable\s*\Z")


def verify_unreachable_only(rc, lines):
    """1.1.2 (65): the libraries a failed config check couldn't reach, when that is its only failure (every FAIL line
    is "<library>: configured but not reachable", none inconclusive, its own summary printed); else []. A check that
    failed for anything else, or whose output can't be told, is a failure as it always was"""
    if rc in (0, None):
        return []
    lines = [str(x) for x in lines or []]
    if not any("VERIFY FAILED" in x for x in lines) or any(x.lstrip().startswith("??") for x in lines):
        return []
    fails = [x for x in lines if re.match(r"^\s*FAIL\s", x)]
    down = [m.group(1) for m in (_VERIFY_DOWN_RX.match(x) for x in fails) if m]
    if not fails or len(down) != len(fails):
        return []
    return sorted(set(down))[:20]


_NOBODY_ANSWERED_RX = re.compile(r"^\s*FAIL\s+no library answered, so nothing was checked\s*\Z")


def verify_away(rc, lines):
    """None, or the libraries a failed config check failed for only because an app didn't answer ([]: it names none):
    verify_unreachable_only's (away at the start or in the middle of the check), or no library at all answered"""
    down = verify_unreachable_only(rc, lines)
    if down:
        return down
    lines = [str(x) for x in lines or []]
    fails = [x for x in lines if re.match(r"^\s*FAIL\s", x)]
    if rc in (0, None, 124) or any(x.lstrip().startswith("??") for x in lines) or \
            not any("VERIFY FAILED" in x for x in lines):
        return None
    return [] if fails and all(_NOBODY_ANSWERED_RX.match(x) for x in fails) else None


# drift's line of each Managed library's result (arrtool DRIFT_BY_LIBRARY), as queue-clean's --not-upgrade-libs words
DRIFT_LIB_RESULT = {"clean": "clean", "found edits": "edits", "waits for setup": "setup", "waits for Apply": "update", "a move waits": "move", "a move to Keep is held": "keep", "not reachable": "down", "key refused": "key"}
DRIFT_LIB_ITEM_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}) (clean|found edits|waits for setup|waits for Apply|a move waits|a move to Keep is held|not reachable|key refused)\Z")
DRIFT_LIBS_MAX = 100


def drift_libraries(rc, lines):
    """each Managed library's result in a drift run's output, {library: clean|edits|setup|update|move|keep|down|key}, or None when it
    can't be told (the service's runs keep this line however long the output is: Proc's PROC_PIN_STARTS): drift's one "  by library: radarr clean, sonarr found edits" line, read only on a run that ended
    with its own result (0 or 1), present exactly once, every item well formed, each library once, at most
    DRIFT_LIBS_MAX. None (an older drift, a crash, a line drift didn't print) holds "not an upgrade" in every
    library; a run of 1 that calls every library clean can't be right, so it is None too (owner, 2026-12-19)"""
    if rc not in (0, 1):
        return None
    found = [str(x).rstrip("\r\n") for x in (lines or []) if str(x).startswith(arrtool.DRIFT_BY_LIBRARY)]
    if len(found) != 1:
        return None
    out = {}
    for x in found[0][len(arrtool.DRIFT_BY_LIBRARY):].split(", "):
        m = DRIFT_LIB_ITEM_RX.match(x)
        if not m or ".." in m.group(1) or m.group(1) in out:
            return None
        out[m.group(1)] = DRIFT_LIB_RESULT[m.group(2)]
    if not out or len(out) > DRIFT_LIBS_MAX or (rc == 1 and all(v == "clean" for v in out.values())):
        return None
    return out


def drift_differs_read(state_dir, since):
    """1.1.9: the marks of what the drift run just ended found different (arrtool drift_differs), or None when its file
    is not from this run (since: the wall clock at its start) or can't be read"""
    p = os.path.join(state_dir, "drift-history.json")
    try:
        if os.stat(p).st_mtime < since - 2:
            return None
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)["differs"]
        return sorted({str(x)[:40] for v in d.values() for x in v})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# ================================================================= running arrtool
def launch_argv(args):
    """the argument list a child process really gets: `python3 arrtool.py ...` becomes `python3 arrtool_main.py ...`,
    the same program started through an import, so Python loads arrtool's compiled .pyc instead of compiling its
    46k lines again on every job, lookup and button (about 0.25 s each). Everything else is unchanged: the commands
    the page shows, the logs and the tests' fakes keep arrtool.py. Without arrtool_main.py (a partial copy):
    arrtool.py, as before."""
    args = list(args)
    if len(args) >= 2 and args[1] == ARRTOOL and os.path.isfile(ARRTOOL_MAIN):
        args[1] = ARRTOOL_MAIN
    return args


# the lines of a run the service keeps: the last PROC_KEEP_LINES, plus the "pinned" ones (a line starting with one of
# PROC_PIN_STARTS and the PROC_PIN_AFTER lines after it, at most PROC_PIN_MAX in all) even after they fall out of the
# last lines. Drift prints its "  by library:" line and its "DRIFT:" heading before its list: a list of 400 lines or
# more would push both out, the per-library "not an upgrade" result would be lost (every library held) and an exit 1
# without the heading would read as a failed job (code review 3, item 3)
PROC_KEEP_LINES = 400
PROC_PIN_STARTS = ("DRIFT:", arrtool.DRIFT_BY_LIBRARY, "  note: configured but not reachable: ")
PROC_PIN_AFTER = 3          # summary_of shows the first 3 items under a heading that ends in ":"
PROC_PIN_MAX = 16


def end_child(p, wait):
    """tell a child process to stop, and end it when it hasn't after `wait` seconds; never an error"""
    for end in (p.terminate, p.kill):
        try:
            end()
            p.wait(wait)
            return
        except (OSError, subprocess.TimeoutExpired):
            continue


PROC_READ_END = 60                  # seconds an ended child's output may still be read before its exit counts anyway


def proc_ended(p):
    """a Proc's exit code without waiting for it (Proc.ended), or None while it runs"""
    return p.ended() if hasattr(p, "ended") else p.poll()


class Proc:
    """a running arrtool subprocess whose output goes to a RotatingLog (and to on_line)"""

    def __init__(self, args, log, on_line=None):
        env = dict(os.environ, PYTHONUNBUFFERED="1", ARRTOOL_NO_NOTIFY="1")
        self.lines = collections.deque(maxlen=PROC_KEEP_LINES)
        self.lines_lock = threading.Lock()
        self.count = 0              # every line the pump has read
        self.pinned = []            # (line number, line): kept from the whole output (PROC_PIN_STARTS)
        self._pin_left = 0
        self.p = subprocess.Popen(launch_argv(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  errors="backslashreplace",       # 1.1.6 (C5-1): a file name that isn't UTF-8 is a line too
                                  bufsize=1, env=env, cwd=HERE)
        self.t = threading.Thread(target=self._pump, args=(log, on_line), daemon=True)
        self.t.start()

    def _pump(self, log, on_line):
        """drain the child's output to the end whatever happens to one line: a pipe nobody reads blocks the child
        on its next print. The pipe is closed when the child's output ends."""
        try:
            for line in self.p.stdout:
                try:
                    # each line stamped with its time (the run's date is on its ===== line above)
                    log.write(f"{datetime.datetime.now():%H:%M:%S} {line}")
                except OSError:          # a full disk: keep draining the pipe, or the child blocks on its next print
                    pass
                with self.lines_lock:
                    self.keep(line.rstrip("\n"))
                if on_line:
                    try:
                        on_line(line.rstrip("\n"))
                    except Exception:    # a bad line for the reader: still drain the rest
                        pass
        except (OSError, ValueError):    # the pipe closed under us (a kill)
            pass
        finally:
            try:
                self.p.stdout.close()
            except OSError:
                pass

    def keep(self, line):
        """one line read from the child (under lines_lock): into the last lines, and pinned when it is one of
        PROC_PIN_STARTS or follows one closely"""
        if len(self.pinned) < PROC_PIN_MAX:
            if line.startswith(PROC_PIN_STARTS):
                self.pinned.append((self.count, line))
                self._pin_left = PROC_PIN_AFTER
            elif self._pin_left > 0:
                self.pinned.append((self.count, line))
                self._pin_left -= 1
        self.lines.append(line)
        self.count += 1

    def snapshot(self):
        """the pinned lines that fell out of the last lines, then the last lines, in the order they were printed;
        copied while the pump can't append (a list() of a deque being appended to raises)"""
        with self.lines_lock:
            first = self.count - len(self.lines)
            return [x for i, x in self.pinned if i < first] + list(self.lines)

    def poll(self):
        rc = self.p.poll()
        if rc is not None:
            self.t.join(5)
        return rc

    def ended(self):
        """1.3.0 (C10-3): poll() for a caller that holds a lock: never waits. The exit counts once the reader has the
        last lines (it may need that lock for them), or PROC_READ_END seconds later if something keeps the pipe open"""
        rc = self.p.poll()
        if rc is None or not self.t.is_alive():
            return rc
        self.exit_at = getattr(self, "exit_at", None) or time.monotonic()
        return rc if time.monotonic() - self.exit_at > PROC_READ_END else None


# how often Runner.run asks should_abort while an arrtool run is going (the wait itself ends when the child exits)
RUN_ABORT_EVERY = 0.5


class Runner:
    """runs arrtool commands. Tests swap this for a fake."""

    def __init__(self, base_args):
        self.base = base_args

    def run(self, name, args, log, should_abort=lambda: False):
        """-> (rc, output lines). Blocks; checks should_abort every RUN_ABORT_EVERY seconds so a shutdown or a time
        limit can give up on it, and returns as soon as the child exits (a short job waits no extra half second)"""
        log.write(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} arrtool {' '.join(args)}\n")
        pr = Proc(self.base + args, log)
        while pr.poll() is None:
            if should_abort():
                pr.p.terminate()
                try:
                    pr.p.wait(10)
                except subprocess.TimeoutExpired:
                    pr.p.kill()
                    try:
                        pr.p.wait(5)             # reaped: no zombie left behind
                    except subprocess.TimeoutExpired:
                        pass
                pr.t.join(5)                     # the pump has the last lines before they are read
                return -15, pr.snapshot()
            try:
                pr.p.wait(RUN_ABORT_EVERY)       # returns the moment the child exits
            except subprocess.TimeoutExpired:
                pass
        return pr.poll(), pr.snapshot()

    def spawn(self, args, log, on_line):
        log.write(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} arrtool {' '.join(args)}\n")
        return Proc(self.base + args, log, on_line)


# ================================================================= the lookup worker (1.1.2, owner-approved 2026-12-21)
# The page's lookups (a title page, Explain, Why not, a Wanted page) go to ONE long-lived `arrtool.py lookup-worker`
# process instead of a new arrtool run each, so each no longer pays Python's start and arrtool's import. The keys
# stay in arrtool: the worker is a child process like every other, with a fixed argument list, the service's cwd and
# no shell, and it answers only its fixed read list (arrtool's LOOKUP_WORKER_CMDS); this process sends it checked
# fields, never a command line. It is started on the first lookup, used by one lookup at a time (busy: that lookup
# runs one-shot, as before), stopped and started again when the config, the overlay, the saved keys, the rank moves,
# the tier data or arrtool's code change, after LOOKUP_WORKER_MAX requests and after LOOKUP_WORKER_IDLE seconds
# without one (it also ends by itself then). A lookup it can't answer (it didn't start, its answer is not one JSON
# line for that request, it refused the request) runs one-shot; one it doesn't answer in time is ended, as a one-shot
# run's time limit ends that run. service.lookup_worker: false runs every lookup one-shot.
LOOKUP_WORKER_IDLE = arrtool.LOOKUP_WORKER_IDLE
LOOKUP_WORKER_MAX = arrtool.LOOKUP_WORKER_MAX
LOOKUP_TIMEOUT = 120             # seconds one lookup may take: the one-shot run's time limit, and the worker's
LOOKUP_WORKER_RETRY = 60          # seconds before a worker that failed to start for the same files is tried again
LOOKUP_WORKER_LOG_MAX = 500       # characters of one worker stderr line kept in the service log


def lookup_worker_files(config_path, overlay_path, moves_path, data_path):
    """the files whose change starts a new worker: the config, the overlay, secrets.json (a key saved on Settings), the
    rank moves, the tier data, and arrtool's code (arrtool.py, its launcher, statedb.py and every part)"""
    cdir = os.path.dirname(os.path.abspath(config_path))
    return [config_path, overlay_path, os.path.join(cdir, arrtool.SECRETS_FILE), moves_path,
            data_path or os.path.join(HERE, "data", "tiers.json"), ARRTOOL, ARRTOOL_MAIN,
            os.path.join(HERE, "statedb.py")] + list(arrtool.PART_FILES)


def lookup_worker_stamp(flags, files):
    """what a worker was started for: its argument list and each file's (mtime, size), None when missing"""
    out = []
    for f in files:
        try:
            st = os.stat(f)
            out.append((f, st.st_mtime_ns, st.st_size))
        except (OSError, TypeError, ValueError):
            out.append((f, None))
    return (tuple(flags), tuple(out))


class LookupWorker:
    """one `arrtool.py lookup-worker` child, used by one lookup at a time. run() -> the CompletedProcess the one-shot
    run would have given, None when the caller should run it one-shot, or subprocess.TimeoutExpired"""

    def __init__(self, log_line=None, popen=None):
        self.lock = threading.Lock()
        self.p = None
        self.stamp = None
        self.count = 0                # requests sent to this worker
        self.last = 0.0               # monotonic time of its last answer (or start)
        self.spawns = 0               # workers started (the tests count them)
        self.failed = None            # (stamp, monotonic time) of a worker that didn't start or answer
        self.answers = None
        self.next_id = 0
        self.log_line = log_line or (lambda line: None)
        self.popen = popen or subprocess.Popen

    def alive(self):
        return self.p is not None and self.p.poll() is None

    def stop(self):
        """end the worker: its stdin closed (it ends by itself), then SIGKILL if it doesn't within 2 s"""
        p, self.p, self.stamp, self.count = self.p, None, None, 0
        if p is None:
            return
        try:
            p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            p.wait(2)
        except subprocess.TimeoutExpired:
            p.kill()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                pass

    def _pump_out(self, p, answers):
        try:
            for line in p.stdout:
                answers.put(line)
        except (OSError, ValueError):
            pass
        finally:
            try:
                p.stdout.close()
            except (OSError, ValueError):
                pass
        answers.put(None)             # its end: a lookup waiting for an answer reads it as a protocol error
        try:
            p.wait(5)                 # reaped: no zombie left after it ends by itself
        except subprocess.TimeoutExpired:
            pass

    def _pump_err(self, p):
        try:
            for line in p.stderr:
                line = line.rstrip("\n")
                if line.strip():
                    try:
                        self.log_line(SECRET_RX.sub("[redacted]", line)[:LOOKUP_WORKER_LOG_MAX])
                    except Exception:     # noqa: BLE001  a log that can't be written never stops the drain
                        pass
        except (OSError, ValueError):
            pass
        finally:
            try:
                p.stderr.close()
            except (OSError, ValueError):
                pass

    def _start(self, flags, stamp):
        import queue
        args = [sys.executable, ARRTOOL] + list(flags) + ["lookup-worker"]
        env = dict(os.environ, ARRTOOL_NO_NOTIFY="1", **{arrtool.INTERACTIVE_ENV: "1"})
        self.p = self.popen(launch_argv(args), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=HERE, env=env)
        self.spawns += 1
        self.stamp, self.count, self.last = stamp, 0, time.monotonic()
        self.answers = queue.Queue()
        threading.Thread(target=self._pump_out, args=(self.p, self.answers), name="lookup-worker-out",
                         daemon=True).start()
        threading.Thread(target=self._pump_err, args=(self.p,), name="lookup-worker-err", daemon=True).start()

    def run(self, req, args, flags, stamp, timeout):
        """send one request (req: its checked fields, never a command line); args: the one-shot argument list, for
        the CompletedProcess and its TimeoutExpired"""
        import queue
        if not self.lock.acquire(blocking=False):
            return None               # another read has it: this one runs one-shot, as before
        try:
            now = time.monotonic()
            if self.failed and self.failed[0] == stamp and now - self.failed[1] < LOOKUP_WORKER_RETRY:
                return None
            if self.p is not None and (not self.alive() or self.stamp != stamp or self.count >= LOOKUP_WORKER_MAX
                                       or now - self.last >= LOOKUP_WORKER_IDLE - 30):
                self.stop()           # changed files or code, worn out, or about to end by itself: a new one
            try:
                if self.p is None:
                    self._start(flags, stamp)
                self.next_id += 1
                rid = self.next_id
                self.count += 1
                self.p.stdin.write(json.dumps(dict(req, id=rid)) + "\n")
                self.p.stdin.flush()
            except (OSError, ValueError):
                self._broken(stamp)
                return None
            try:
                line = self.answers.get(timeout=timeout)
            except queue.Empty:
                self.stop()           # as a one-shot run past its time limit: ended
                raise subprocess.TimeoutExpired(args, timeout) from None
            try:
                ans = json.loads(line) if line is not None else None
            except ValueError:
                ans = None
            if not isinstance(ans, dict) or ans.get("id") != rid:
                self._broken(stamp)
                return None
            self.last = time.monotonic()
            self.failed = None
            if "error" in ans:
                return None           # refused (never run): the one-shot run gives the page its own answer
            rc, out, err = ans.get("rc"), ans.get("stdout"), ans.get("stderr")
            if not isinstance(rc, int) or isinstance(rc, bool) or not isinstance(out, str) or not isinstance(err, str):
                self._broken(stamp)
                return None
            return subprocess.CompletedProcess(list(args), rc, out, err)
        finally:
            self.lock.release()

    def _broken(self, stamp):
        """no usable answer: the worker is ended and not tried again for the same files for a while"""
        self.failed = (stamp, time.monotonic())
        self.stop()


# ================================================================= safe mode
SAFE_MODE_WHY_MAX = 600
SAFE_MODE_FN = lambda: None  # noqa: E731  the running Service's safe_mode_info: every page's red banner
# the service block keys safe mode keeps from a refused config, each only if it passes the check on its own: the
# page must answer on the same port and host names, behind the same proxy, with the same login rule and write gate
SAFE_MODE_KEEP = ("port", "bind", "allowed_hosts", "token_for", "secure_cookies", "trusted_proxy", "url_base",
                  "ui_theme", "fetch_metadata_gate")


class SafeModeRunner:
    """the Runner in safe mode: every arrtool run is refused (tick runs no job there anyway)"""

    def __init__(self, why):
        self.why = why

    def run(self, name, args, log, should_abort=lambda: False):
        log.write(f"STOP: safe mode: {name} not run while the config is refused ({self.why})\n")
        return 2, [f"STOP: safe mode: not run while the config is refused ({self.why})"]

    def spawn(self, args, log, on_line):
        raise OSError(f"safe mode: nothing starts while the config is refused ({self.why})")


def load_start_config(path):
    """read and check the config the way the service starts on it -> (cfg, service block, derived). OSError or
    ValueError (saying which file) when it can't be used"""
    with open(path, encoding="utf-8") as fh:
        try:
            cfg = json.load(fh)
        except ValueError as e:              # say which file: "line 24 column 3" alone sends you hunting
            raise ValueError(f"{path} is not valid JSON: {e}") from None
    svc = service_config(cfg)
    return cfg, svc, config_derived(cfg, svc)


def safe_mode_config(path):
    """the stand-in config safe mode runs on: no library, every job off, and from the refused file only the state
    folder (where the config backups are) and the service keys in SAFE_MODE_KEEP that pass on their own. A file that
    isn't JSON still gives its state_dir if the text names one; else <config folder>/state when it exists (the
    container's layout), else the default"""
    raw, text = None, ""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(4 * 1024 * 1024)
        raw = json.loads(text)
    except (OSError, ValueError):
        pass
    raw = raw if isinstance(raw, dict) else {}
    sd = raw.get("state_dir")
    if not (isinstance(sd, str) and sd.strip()):
        m = None if raw else re.search(r'"state_dir"\s*:\s*"((?:[^"\\\n]|\\.){1,500})"', text)
        try:
            sd = json.loads(f'"{m.group(1)}"') if m else None
        except ValueError:
            sd = None
    if not (isinstance(sd, str) and sd.strip()):
        here = os.path.join(os.path.dirname(os.path.abspath(path)), "state")
        sd = here if not raw and os.path.isdir(here) else "~/arrtool-state"
    sv = raw.get("service") if isinstance(raw.get("service"), dict) else {}
    keep = {}
    for k in SAFE_MODE_KEEP:
        if k in sv:
            try:
                service_config({"service": {k: sv[k]}})
                keep[k] = sv[k]
            except ValueError:
                pass
    con = raw.get("connection") if isinstance(raw.get("connection"), dict) else {}
    host = con.get("host")
    if isinstance(host, str) and host.strip() and re.match(r"^[A-Za-z0-9.:\[\]_-]{1,253}\Z", host.strip()):
        keep["allowed_hosts"] = list(keep.get("allowed_hosts") or []) + [host.strip()]
    keep["jobs"] = {n: {"enabled": False} for n in DEFAULTS["jobs"]}
    cfg = {"state_dir": sd, "service": keep, "instances": {}}
    try:
        service_config(cfg)
    except ValueError:
        cfg["service"] = {"jobs": keep["jobs"]}
    return cfg


# a JSON parser's complaint in words, by its start: (what is wrong at that point)
JSON_ERROR_WORDS = (("Expecting ',' delimiter", "a comma is missing just before this point, or a quote isn't closed"),
                    ("Expecting ':' delimiter", "a colon is missing after a name"),
                    ("Expecting property name", "a name must be in double quotes here (often a comma too many before "
                                                "a closing brace)"),
                    ("Expecting value", "a value is missing here (often a comma too many, or the file is empty)"),
                    ("Unterminated string", "a quote isn't closed"),
                    ("Extra data", "there is more text after the end of the settings"),
                    ("Invalid control character", "a line break or a tab inside quotes"),
                    ("Invalid \\escape", "a backslash inside quotes needs to be doubled"))
_JSON_WHY_RX = re.compile(r"^(?P<path>\S*?([^/\s]+\.json)) is not valid JSON: (?P<msg>.+?): line (?P<line>\d+) column "
                          r"(?P<col>\d+)")
# every refusal in safe mode says this (the banner at the top of each page has the cause and the fix)
SAFE_MODE_REFUSAL = ("Safe mode is on: the settings file can't be read, so this is off. The red box at the top of the "
                     "page says what is wrong and how to put the last working settings back.")


def safe_mode_why_words(why):
    """what is wrong with the refused config, in words: a JSON error as "instances.json, line 24: a comma is missing…",
    an OS error through friendly_error, anything else as it is"""
    t = str(why or "").strip()
    m = _JSON_WHY_RX.match(t)
    if m:
        what = next((w for k, w in JSON_ERROR_WORDS if m.group("msg").startswith(k)), m.group("msg"))
        return f"{m.group(2)}, line {m.group('line')}: {what}"
    if _ERRNO_RX.search(t) or _ERR_PERM_RX.search(t):
        return friendly_error(t)
    return t


def safe_mode_html():
    """the red banner every page shows in safe mode ("" otherwise): what it means and the easiest fix first, then
    what is wrong in words, then the exact text small"""
    try:
        info = SAFE_MODE_FN()
    except Exception:
        info = None
    if not info:
        return ""
    why = str(info.get("why") or "")
    if info.get("restarting"):
        state = ("<p><b>The config loads again:</b> the service is restarting on it to leave safe mode. Reload this "
                 "page in a few seconds.</p>")
    else:
        state = ("<p>Or fix the file by hand. As soon as it loads, the service restarts itself on it within a minute "
                 "and leaves safe mode. Restarting the container does the same.</p>")
    words = safe_mode_why_words(why)
    exact = f"{info.get('path')}: {why}" if info.get("path") else why
    easy = ("Easiest fix: <a href='/settings?tab=general#config-backups'>Settings → General → Roll back…</a> puts the last "
            "working settings back.")
    if info.get("backups") is False:
        # 1.3.0 (S9-4): a first start cut off halfway: there is nothing to roll back to
        easy = ("There is no backup of the settings to go back to. Is this a new install? Then delete the file and restart "
                "the container: the setup starts again. If you have set it up before, fix the file by hand instead: "
                "deleting it loses what you set.")
    return (f"<section class=bad id=safe-mode role=alert><h2>Safe mode: the settings file can't be read</h2>"
            f"<p><span class=errp>Everything is paused, and nothing is lost. {easy}</span></p><p><b>What is wrong:</b> {_e(words)}</p>{error_detail_html(exact)}{state}"
            "<p class=mut>Until it loads, nothing runs: every scheduled job, the upgrade search, webhooks, Run now and "
            "every button that changes something are off, and nothing is changed in Radarr or Sonarr. The Cloudflare cache is not "
            "started. Pages show a stand-in config with no libraries.</p></section>")


# ================================================================= scheduler
# ---------------------------------------------------------------- Backups page (read-only) and the support bundle
BACKUP_DIR_RX = re.compile(r"^(?P<label>pre-apply|pre-restore|backup)-(?P<ts>\d{8}-\d{6})\Z")
APPLY_WHERE_RX = re.compile(re.escape(arrtool.APPLY_STOPPED_AT) + r" done: (.+?); (failed its check|part way|sent, not checked|not checked): (\S+); "
                            r"not touched: (.+)\Z")


APPLYING_RX = re.compile(r"--- applying (\S+) \((\d+) changes\)\Z")


def apply_where(lines):
    """the line of an Apply that stopped (arrtool's apply_stopped_at) -> {"done": [...], "how", "at", "left": [...]}, or
    None"""
    for ln in reversed(lines or []):
        m = APPLY_WHERE_RX.match(str(ln).strip())
        if m:
            done, left = ([x for x in g.split(", ") if x != "none"] for g in (m.group(1), m.group(4)))
            return {"done": done, "how": m.group(2), "at": m.group(3), "left": left}
    return None


def apply_reached(lines):
    """how far an Apply that ended with no WHERE IT STOPPED line got, from its "--- applying" lines -> (libraries done,
    [the one it was on]). One the plan changes nothing in was never at risk"""
    got = [m.groups() for m in (APPLYING_RX.match(str(ln).strip()) for ln in lines or []) if m]
    return [n for n, _ in got[:-1]], [n for n, k in got[-1:] if k != "0"]


def cut_apply_where(text, changed):
    """how far an Apply that was cut off got, from its apply.log (text; None: there is none, or it can't be read) and the
    libraries its plan changes (None: not known) -> apply_where's fields. "at" is the last library it began, so it is said
    as part way; None when it began none, or the plan changes nothing in that one. {"unknown": True} when the log doesn't
    tell: never a guess"""
    if text is None or changed is None or "\0" in text:
        return {"unknown": True}
    lines = text.splitlines()
    said = apply_where(lines)
    if said:
        return said
    if lines and not text.endswith("\n"):             # its last line was cut: it may be the one that names a library
        head, tail = "--- applying ", lines[-1]
        if head.startswith(tail[:len(head)]) and not APPLYING_RX.match(tail):
            return {"unknown": True}
    got = [m.groups() for m in (APPLYING_RX.match(ln.strip()) for ln in lines) if m]
    began, on = {n for n, _ in got}, apply_reached(lines)[1]
    return {"done": [n for n, k in got[:-1] if k != "0"], "how": "part way", "at": on[0] if on else None,
            "left": [n for n in changed if n not in began]}


def log_text(path):
    """a small log's text; None when there is none, or it can't be read whole"""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(BACKUP_MAX_BYTES + 1)
    except OSError:
        return None
    return text if len(text) <= BACKUP_MAX_BYTES else None


def cut_apply_words(w):
    """cut_apply_where in a sentence each: "Done: a. Part way: b. Not touched: c." """
    if not isinstance(w, dict) or w.get("unknown"):
        return "It can't be told which libraries it did"
    done, left, at = _strs(w.get("done")), _strs(w.get("left")), w.get("at")
    return ". ".join(([f"Done: {', '.join(done)}"] if done else []) + ([f"{str(w.get('how')).capitalize()}: {at}"] if at else [])
                     + ([f"Not touched: {', '.join(left)}"] if left else [])) or "It changed nothing"


def read_lines(path):
    """a small log's lines: [] when there is no file, None when it can't be read"""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(BACKUP_MAX_BYTES).splitlines()
    except FileNotFoundError:
        return []
    except OSError:
        return None


def cut_over(cut, kind, instance):
    """a page run of this kind ended well: does it settle the restore or rename a restart cut off ({"kind", "instance"})?
    A restore only the same library's; a rename its own kind or the preview, which lists what is left"""
    if cut.get("kind") == "restore":
        return kind == "restore" and cut.get("instance") == instance
    return kind in (cut.get("kind"), "rename-plan")


def backup_taken(backups, label, at):
    """the first of backups (Service.backups' rows) of this kind (pre-apply, pre-restore) taken in the two hours after a
    run started at `at`: its name, or None. 1.1.9: never one from before it, which another run took"""
    at = parse_iso(at)
    if at is None:
        return None
    at = at.replace(tzinfo=None, microsecond=0)
    for x in reversed(backups):                  # oldest first
        if x["label"] != label:
            continue
        try:
            t = datetime.datetime.strptime(x["ts"], "%Y%m%d-%H%M%S")
        except ValueError:
            continue
        if at <= t <= at + datetime.timedelta(hours=2):
            return x["name"]
    return None


BACKUP_FILE_RX = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}\.json\Z")    # arrtool.INSTANCE_NAME_RX + .json
BACKUP_MAX_BYTES = 64 * 1024 * 1024
# Compare and Restore's dry run read two copies of a library the same way (arrtool_parts/page_reads.py)
_named, _dict_diff, backup_diff = arrtool._named, arrtool._dict_diff, arrtool.backup_diff


class CompareNote(ValueError):
    """Undo an apply's Compare has nothing to show for this pick (a backup with itself, a library one backup lacks):
    said on the page as a note, not an error page"""


BACKUP_APPLY_LINE_RX = re.compile(r"^--- applying (\S{1,100}) \((\d{1,7}) changes?\)", re.M)
BACKUP_SUMMARY_MAX = 4 * 1024 * 1024        # bytes of apply.log / journal.jsonl read for a backup's summary


def _backup_run_counts(path):
    """(changes, {library: changes}, failed, unknown, from apply.log) for the run a backup was taken before: changes
    and libraries from apply.log's "--- applying <library> (N changes)" lines (one per moved title or unmonitor, as
    Apply counts), else journal.jsonl's written rows (a PUT, POST or DELETE to a library, "ok" or "unknown", or with no phase);
    failed and unknown are always the journal's writes. None when neither file says"""
    rows = None
    try:
        with open(os.path.join(path, "apply.log"), encoding="utf-8", errors="replace") as fh:
            rows = BACKUP_APPLY_LINE_RX.findall(fh.read(BACKUP_SUMMARY_MAX)) or None
    except OSError:
        pass
    try:
        with open(os.path.join(path, "journal.jsonl"), encoding="utf-8", errors="replace") as fh:
            text = fh.read(BACKUP_SUMMARY_MAX)
        have_journal = True
    except OSError:
        text, have_journal = "", False
    jn, jlibs, failed, unknown = 0, collections.Counter(), 0, 0
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not (isinstance(r, dict) and r.get("method") in ("PUT", "POST", "DELETE") and r.get("instance")):
            continue
        ph = r.get("phase")
        if ph in (None, "ok", "unknown"):
            jn += 1
            jlibs[str(r["instance"])[:100]] += 1
        if ph == "error":
            failed += 1
        elif ph == "unknown":
            unknown += 1
    if rows is not None:
        # a library the plan holds with 0 changes is listed too: it isn't a library this run changed
        libs = collections.Counter()
        for name, c in rows:
            if int(c):
                libs[name[:100]] += int(c)
        return sum(int(c) for _, c in rows), libs, failed, unknown, True
    if not have_journal or not (jn or failed):
        return None
    return jn, jlibs, failed, unknown, False


def backup_run_summary(path):
    """what the run a backup was taken before did (_backup_run_counts): -> {"changes": N, "libraries": M} or None when
    neither apply.log nor the journal says. Undo an apply's heading; the Activity row (backup_run_detail) says the same
    number"""
    c = _backup_run_counts(path)
    if c is None or not (c[0] or c[4]):       # apply.log saying 0 changes is "no changes"; a journal with none, nothing
        return None
    return {"changes": c[0], "libraries": len(c[1])}


def backup_run_detail(path):
    """the Activity log's row for the Apply (or Restore) a backup was taken before, from the same counts as
    backup_run_summary (so the row and the Undo an apply heading it links to say one number): -> {"changes": N,
    "libraries": [names changed], "failed": N, "unknown": N} (failed and unknown: the journal's writes) or None when
    neither file says, or the run changed nothing and nothing failed. Read only, capped"""
    c = _backup_run_counts(path)
    if c is None or (not c[0] and not c[2]):
        return None
    return {"changes": c[0], "libraries": sorted(c[1]), "failed": c[2], "unknown": c[3]}


def backup_cached(svc, cache_name, bs, field, build):
    """x[field] = build(x) for each backup in bs, kept per folder while its apply.log and journal.jsonl are
    unchanged (size and mtime). Request threads share the cache: its own lock (never the Service's lock, so a draw
    never waits on the scheduler for this) guards each look-up, insert and eviction; the disk reads run outside it"""
    lock = svc.__dict__.setdefault("_backup_cache_lock", threading.Lock())
    cache = svc.__dict__.setdefault(cache_name, {})
    seen = set()
    for x in bs:
        key = [x["name"]]
        for f in ("apply.log", "journal.jsonl"):
            try:
                st_ = os.stat(os.path.join(x["path"], f))
                key.append((st_.st_size, st_.st_mtime_ns))
            except OSError:
                key.append(None)
        key = tuple(key)
        seen.add(key)
        with lock:
            hit = key in cache
            got = cache.get(key)
        if not hit:
            got = build(x)
            with lock:
                cache[key] = got
        x[field] = got                                      # this call's own value, never a second look-up
    with lock:
        for k in [k for k in list(cache) if k not in seen]:   # a folder pruned or written since
            cache.pop(k, None)
    return bs


BUNDLE_LOG_LINES = 200
BUNDLE_TITLE_KEYS = {"title", "release", "file", "sourceTitle", "series_title", "movie_title", "filename"}
_SENSITIVE_KEY = re.compile(r"key|token|pass|secret|cookie|auth|webhook|topic|user|login|session|hash|salt|chat_?id|"
                            r"requested_by|requester|email", re.I)
_URL_RX = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{1,10})://(?:[^/\s@'\"<>]+@)?(\[[0-9a-f:.]+\]|[^/\s:'\"<>?#]+)"
                     r"(:\d{1,5})?([^\s'\"<>]*)")
_IPV4_RX = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
# IPv6 candidates (checked with ipaddress before they are renamed: a time such as 12:30:45 is left alone)
_IPV6_RX = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?:%[\w.-]{1,32})?(?![\w:.])")
_EMAIL_RX = re.compile(r"(?<![\w.%+-])[\w.%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,24}\b")
# who asked for a title, as requests-audit prints it ("requested 2026-12-01 by Name; Seerr: …")
_REQUESTED_BY_RX = re.compile(r"(\brequested\b[^;\n]{0,40}?\bby )[^;\n]{1,120}")
_RELEASE_RX = re.compile(r"\S*(?:\b\d{3,4}p\b|\b[xh]\.?26[45]\b|\bhevc\b|\bweb-?dl\b|\bwebrip\b|\bblu-?ray\b|"
                         r"\bremux\b|\bhdtv\b|\bS\d{1,2}E\d{1,3}\b|\.mkv\b|\.mp4\b)\S*", re.I)
# a "Title (Year)" shape anywhere in a line, for the redaction (not _TITLE_YEAR_RX, which is the year at the end)
_REDACT_TITLE_YEAR_RX = re.compile(r"[^\s:;,|(][^\n:;|()]{0,80}?\((?:19|20)\d\d\)")
_QUOTED_RX = re.compile(r"'[^'\n]{2,200}'|\"[^\"\n]{2,200}\"")


class Scrubber:
    """the support bundle's redaction: secrets (arrtool.redact), every URL's host and every IPv4 address (named
    host-1, ip-1 … the same way across the bundle), a URL's path and query, and unless titles are allowed, library
    titles: the ones the reports name, release names and "Title (Year)" shapes. trackers (config_trackers, 1.2.10): for
    the bundle, the trackers and indexers the config names are hidden too; None, the owner's own pages: they are shown"""

    def __init__(self, hosts=(), titles=(), keep_titles=False, trackers=None):
        self.map = {}
        self.bundle = trackers is not None
        names = {x for t in trackers or () for x in (t, tracker_bare(t)) if len(x) >= 2}
        self.trackers_rx = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(
            re.escape(x) for x in sorted(names, key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I) if names else None
        self.hosts = sorted({h for h in hosts if isinstance(h, str) and len(h) >= 3}, key=len, reverse=True)
        self.titles = sorted({t for t in titles if isinstance(t, str) and len(t) >= 4}, key=len, reverse=True)[:20000]
        self.keep_titles = keep_titles

    def _name(self, kind, value):
        k = (kind, value.lower())
        if k not in self.map:
            self.map[k] = f"{kind}-{sum(1 for x in self.map if x[0] == kind) + 1}"
        return self.map[k]

    def _trackers(self, t):
        return self.trackers_rx.sub(lambda m: self._name("tracker", tracker_bare(m.group(0))), t) if self.trackers_rx else t

    def text(self, t):
        t = self._trackers(arrtool.redact(str(t)))

        def url(m):
            path = m.group(4) or ""
            return f"{m.group(1)}://{self._name('host', m.group(2))}{m.group(3) or ''}" + \
                ("/[path]" if path.strip("/") else path[:1])
        t = _URL_RX.sub(url, t)
        for h in self.hosts:
            t = re.sub(r"(?<![A-Za-z0-9.-])" + re.escape(h) + r"(?![A-Za-z0-9-])",
                       lambda m: self._name("host", m.group(0)), t, flags=re.I)
        t = self._people(t)
        t = _IPV4_RX.sub(lambda m: self._name("ip", m.group(0)), t)
        if not self.keep_titles:
            for x in self.titles:
                if x in t:
                    t = t.replace(x, "[title]")
            t = _RELEASE_RX.sub("[release]", t)
            t = _REDACT_TITLE_YEAR_RX.sub("[title]", t)
            t = _QUOTED_RX.sub("'[…]'", t)
        return t

    def config(self, obj, key=""):
        if isinstance(obj, dict):
            return {k: self.config(v, str(k)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.config(v, key) for v in obj]
        if isinstance(obj, str):
            if key and not key.startswith("_") and _SENSITIVE_KEY.search(key) and not key.endswith("_env") and \
                    key not in ("token_for",):
                return "[redacted]"
            if self.bundle and names_tracker(key):                  # 1.2.10: which private trackers someone uses
                return self._name("tracker", tracker_bare(obj))
            t = self._trackers(arrtool.redact(obj))
            t = _URL_RX.sub(lambda m: f"{m.group(1)}://{self._name('host', m.group(2))}{m.group(3) or ''}" +
                            ("/[path]" if (m.group(4) or "").strip("/") else ""), t)
            if key in ("host", "ssh", "bind") or key.endswith("_host"):
                return self._name("host", t) if t and not _IPV4_RX.fullmatch(t) else _IPV4_RX.sub(
                    lambda m: self._name("ip", m.group(0)), t)
            for h in self.hosts:
                t = re.sub(r"(?<![A-Za-z0-9.-])" + re.escape(h) + r"(?![A-Za-z0-9-])",
                           lambda m: self._name("host", m.group(0)), t, flags=re.I)
            return _IPV4_RX.sub(lambda m: self._name("ip", m.group(0)), self._people(t))
        if self.bundle and obj is not None and not isinstance(obj, bool) and not key.startswith("_") and _SENSITIVE_KEY.search(key):
            return "[redacted]"                                    # a chat id written as a number
        return obj

    def _people(self, t):
        """IPv6 addresses (ip-N, as IPv4), email addresses (email-N) and who requested a title (user-N)"""
        def v6(m):
            raw = m.group(0)
            addr = raw.split("%", 1)[0]
            if len(addr) < 6 or len([g for g in addr.split(":") if g]) < 2:
                return raw                       # ::1, a::b: too short to say anything about the network
            try:
                ipaddress.IPv6Address(addr)
            except ValueError:
                return raw
            return self._name("ip", raw)
        t = _IPV6_RX.sub(v6, t)
        t = _EMAIL_RX.sub(lambda m: self._name("email", m.group(0)), t)
        return _REQUESTED_BY_RX.sub(lambda m: m.group(1) + self._name("user", m.group(0)[len(m.group(1)):]), t)


def names_tracker(key):
    """does a config key's value name trackers or indexers"""
    return key in ("trackers", "indexer") or key.endswith("_indexers")


def tracker_bare(name):
    """an indexer's name without the " (Prowlarr)" that Prowlarr's sync adds to it"""
    return re.sub(r" \(Prowlarr\)\Z", "", str(name).strip())


def config_trackers(cfg):
    """every tracker and indexer the config names: the bundle hides them, in its logs too"""
    out = set()

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, str(k))
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str) and names_tracker(key) and o.strip():
            out.add(o.strip())
    walk(cfg)
    return out


def config_hosts(cfg):
    """every host name the config mentions (urls, connection.host/ssh, allowed_hosts): the bundle hides them"""
    out = set()

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, str(k))
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str):
            for m in _URL_RX.finditer(o):
                out.add(m.group(2).strip("[]"))
            if key in ("host", "ssh") or key.endswith("_host"):
                out.add(o.split("@")[-1].strip())
    walk(cfg)
    svc = (cfg or {}).get("service") or {}
    out |= {h for h in svc.get("allowed_hosts") or [] if isinstance(h, str)}
    return {h for h in out if h}


def collect_titles(obj, out, depth=0):
    if len(out) > 20000 or depth > 12:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in BUNDLE_TITLE_KEYS and isinstance(v, str):
                out.add(v)
            else:
                collect_titles(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            collect_titles(v, out, depth + 1)
    return out


SANDBOX_MAX_TITLES = 50
REGEX_MAX = 500              # characters in a pasted regex
REGEX_TIMEOUT = 3            # seconds the child process may spend matching it against the titles
_REGEX_CHILD = ("import json,re,sys\n"
                "d=json.load(sys.stdin)\n"
                "rx=re.compile(d['rx'],re.I)\n"
                "out=[]\n"
                "for t in d['titles']:\n"
                "    m=rx.search(t)\n"
                "    out.append([m.start(),m.end()] if m else None)\n"
                "print(json.dumps(out))\n")


def run_regex_child(rx, titles, timeout=REGEX_TIMEOUT):
    """match one untrusted regex against the titles in a separate Python (isolated mode, no site), killed after
    timeout seconds: catastrophic backtracking can't hold a page thread or the GIL. -> [[start, end] | None, ...]"""
    r = subprocess.run([sys.executable, "-I", "-S", "-c", _REGEX_CHILD], input=json.dumps({"rx": rx, "titles": titles}),
                       capture_output=True, text=True, timeout=timeout, cwd=HERE, env={"PYTHONHASHSEED": "0"})
    if r.returncode != 0:
        raise RuntimeError("the regex could not be run: " +
                           ((r.stderr or "").strip().splitlines() or ["error"])[-1][:160])
    out = json.loads(r.stdout)
    if not isinstance(out, list) or len(out) != len(titles):
        raise RuntimeError("the regex check printed something unexpected")
    return [x if isinstance(x, list) and len(x) == 2 and all(isinstance(i, int) for i in x) else None for x in out]


def config_paths(a, b, pre=""):
    """the dotted key paths where two configs differ, down to the first value that isn't an object in both"""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            out += config_paths(a.get(k, _MISSING), b.get(k, _MISSING), f"{pre}.{k}" if pre else str(k))
        return out
    return [] if json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str) \
        else [pre or "(the whole config)"]


_MISSING = object()


def paths_clash(mine, theirs):
    """the first of mine that equals one of theirs or holds it, or sits inside it (a "*" part matches any one key);
    None when the two sets of paths don't touch"""
    def touch(x, y):
        xs, ys = x.split("."), y.split(".")
        return all(p == q or "*" in (p, q) for p, q in zip(xs, ys))
    return next((x for x in mine for y in theirs if touch(x, y)), None)


def drift_config_view(cfg):
    """the config as drift compares it: without the service block (the Schedule, the page's own settings), which
    changes nothing in Radarr or Sonarr (1.1.1: drift_stale)"""
    if not isinstance(cfg, dict):
        return cfg
    return {k: v for k, v in cfg.items() if k != "service"}


def cfg_view(cfg):
    """the config as the pages read it: a known section that isn't an object (null, a list, "x", 5) reads as {}, so a
    hand edit the config check refuses still lets every page show that refusal (and Settings its backups) instead
    of an error. Only the in-memory copy: every config write starts from the file itself, and the check (which
    every job runs) still refuses the file."""
    if not isinstance(cfg, dict):
        return cfg
    bad = [k for k, v in cfg.items() if k in arrtool.KNOWN_CONFIG_KEYS and k not in ("schema", "state_dir")
           and not isinstance(v, dict) and not (k in arrtool.LIST_OK_SECTIONS and isinstance(v, list))]
    return dict(cfg, **{k: {} for k in bad}) if bad else cfg


# a drift line "<library>: no quality profile carries format scores. [score_profiles names …]" (arrtool.invariants)
_NO_SCORED_PROFILE_RX = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]{0,63}): no quality profile carries format scores\."
                                   r"\s*(score_profiles names )?")

SETUP_BADGE_MAX_AGE = 30          # seconds the sidebar's Setup count may lag a job that finished a step

# The page cache: To fix's list, its count, the sidebar and the ETag of a few pages are worked out once per change of
# what they read (Service.page_state_key: the state and config folders' files, the service's own job and problem
# state, a POST, the minute), not again on every request. It is on only in the running service (main() turns it on):
# a Service the tests or the demo build is changed in ways no file or counter shows, so it works it all out each time.
PAGE_BUILD_WAIT = 10              # seconds a request waits for another one that builds the same value, then builds it itself
PAGE_CACHE_MAX_AGE = 30           # seconds a cached value is trusted at most, even when nothing it reads changed
PAGE_CACHE_SKIP = frozenset({"posters"})     # state folders no cached value reads (the poster cache changes often)
# limits and names the service's own jobs and lookups use (kept in this part, so no part needs a later one for them)
WEBHOOK_RATE = (200, 60)             # at most 200 calls per source per 60 s (a season's import is one an episode, often two);
                                     # more get 429 and queue nothing. However many come, WEBHOOK_JOB_EVERY holds the jobs
WEEKLY_KEPT_MAX = 2_000_000           # bytes read of a kept week's file (state/reports/<week>.json)
TITLE_BUSY_AGAIN = 5                 # seconds until a title page refused by another lookup tries again by itself
LOGIN_WRONG_MAX = 50                 # addresses the service log names for wrong passwords; more are "other addresses"
WEBHOOK_SETTLE = 30                  # seconds a queued job waits, so a burst of events queues it once
WEBHOOK_JOB_EVERY = 300              # at least this long between two webhook runs of one job
RECHECK_KEEP = 24 * 3600         # seconds a fix is remembered (its "still found after the fix" line)
RECHECK_CHECKING_MAX = 3 * 3600  # a re-check that never ran (its job turned off) stops saying "checking" after this
RECHECK_FILE = "recent-fixes.json"
RECHECK_FIXES_MAX = 400          # entries kept (a bulk button keeps one a row it fixed)
RECHECK_REFS_MAX = 200           # rows of one bulk press kept for their "Fixed just now" lines
RUN_ALL_CHECKS = "run-all-checks"        # every read-only check that is on
RUN_ALL_FIX = "run-all-fix"              # To fix's Check all again: the checks behind its sections
RUN_ALL_UPDATE = "run-all-update"        # the update bar's button: the new checks and the out of date ones
RUN_ALL_FOLD = "run-all-fold-"           # + a Schedule fold's number: its read-only jobs that are on
LOOKUP_WAIT = 10               # seconds a lookup waits for another one before it says busy
LOOKUP_SHARE_WAIT = 130        # seconds a second request for the same lookup waits for the first one's answer
LOOKUP_CACHE_MAX = 12          # answers kept (a long series' answer is large)
WANTED_GAPS_TTL = 1800         # seconds the Collection gaps tab's own read (the whole movie list) is reused
WANTED_LOCK_WAIT = 10          # seconds one library's read waits for another read of the apps before it says busy
WANTED_BG_LOCK_WAIT = 120      # seconds the background read waits for the apps
TITLE_STALE_MAX = 86400
TITLE_FAIL_TTL = 60            # seconds a failed background read is kept before the next view tries again
EXPLAIN_TTL = 600              # seconds an Explain answer is reused, until the config, overlay or an Apply changes
APPS_DOWN_TRUST = 1800         # seconds the last Apps check's "not answering" is believed (then: read and see)
DISCOVER_TTL = 300             # seconds Find libraries reuses the last discovery
NOW_PLAYING_TTL = 60           # seconds Plex's now-playing answer is reused
FIND_MAX = 100                 # titles one Find lists

# the pages whose ETag is checked before the page is built: a browser or widget asking again with If-None-Match gets
# 304 without the page being made, when nothing it shows has changed since it was last answered the same way
PAGE_ETAG_PATHS = frozenset({"/", "/fix", "/changes", "/api/status", "/api/summary", "/api/changes", "/api/fix"})
PAGE_ETAG_KEEP = 256              # requests remembered (each: a digest of the request, the state key and the ETag)
# answered in full every time: a flash message's words and a library filter's cookie belong to one press or choice
PAGE_ETAG_SKIP_Q_RX = re.compile(r"(?:^|&)(?:lib|msg|error|note|info)=")
# request headers that never change a page's words (the rest are part of the request's digest, the cookie included)
PAGE_ETAG_SKIP_HEADERS = frozenset({"if-none-match", "if-modified-since", "cache-control", "pragma", "connection",
                                    "keep-alive"})
_PAGE_MEMO_LOCK = threading.Lock()


def _page_copy(v):
    """a caller's own copy of a cached value (it may change what it gets): pickle is several times faster than
    deepcopy on To fix's list"""
    try:
        return pickle.loads(pickle.dumps(v, pickle.HIGHEST_PROTOCOL))
    except Exception:                    # noqa: BLE001  anything pickle can't take: the slower copy
        return copy.deepcopy(v)


def found_total(up):
    """every library's stored counts of what the searches brought, added up (arrtool.found_counts), or None when the
    upgrade report holds none"""
    insts = up.get("instances") if isinstance(up, dict) else None
    got = [c for c in (arrtool.found_counts(r.get("results")) for r in
                       (insts.values() if isinstance(insts, dict) else ()) if isinstance(r, dict)) if c]
    return {k: sum(c[k] for c in got) for k in got[0]} if got else None


def found_rate_words(c, brought="a better copy or a first one", what="searches"):
    """how often a search brings something, from found_counts' numbers: a rate only from arrtool.FIND_RATE_MIN searches
    with a known result, before that that it is too early and how many there are"""
    n, k = c["judged"], arrtool.FIND_RATE_MIN
    if n >= k:
        return (f"{c['better']:,} of {n:,} {what} with a known result brought {brought} "
                f"({c['better'] * 100 / n:.0f}%)")
    return (f"Too early to say how often {what} bring {brought}: "
            + (f"{n:,} {'has' if n == 1 else 'have'} a known result so far" if n else "none has a known result yet")
            + f". The rate shows from {k}")


def estimate_beside(up):
    """the upgrade report's stored counts estimate_beside_html shows -> {library: {"results", "x265_swaps"}}"""
    insts = up.get("instances") if isinstance(up, dict) else None
    return {str(n): {k: v.get(k) for k in ("results", "x265_swaps")}
            for n, v in (insts.items() if isinstance(insts, dict) else ()) if isinstance(v, dict)}


def clean_ls_preview(rep):
    """a preview's leaving-soon.json (made while Leaving Soon was off) as the page reads it: when, why it stopped, and
    per library who would enter and why. Nothing else is taken over, so nothing on the page can act on it"""
    c = clean_ls_report(rep)
    still = {str(x.get("instance") or ""): _int(x.get("still_in")) for x in rep.get("libraries") or []
             if isinstance(x, dict)} if isinstance(rep.get("libraries"), list) else {}
    return {"at": c["at"], "error": c["error"], "libraries": [
        dict({k: lb.get(k) for k in ("instance", "section", "server", "waiting", "notes", "skipped")},
             added=[{k: x.get(k) for k in ("title", "year", "reason", "rule", "id")} for x in lb["added"]],
             still_in=still.get(lb["instance"], 0)) for lb in c["libraries"]]}


# 1.2.7: what a job's result is read by, here because the service (02) uses it too
# a host name that doesn't resolve (Linux, macOS and musl words)
_DNS_FAIL_RX = re.compile(r"name or service not known|nodename nor servname|temporary failure in name resolution|"
                          r"no address associated with hostname|\[Errno -[23]\]|\[Errno 8\]|getaddrinfo failed", re.I)
_NOT_FOUND_RX = re.compile(r"^not found / not reachable: (.+?)(?: \(--app \w{1,20} leaves out the other app\))?\Z", re.S)
_NOT_FOUND_SPLIT_RX = re.compile(r";\s+(?=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}(?: \(|\Z))")
_NOT_FOUND_PART_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})(?: \((.+)\))?\Z", re.S)
_FLEET_SUM_RX = re.compile(r"^(?:FLEET:\s*)?(\d+) danger, (\d+) warning(?:\(s\)|s)?, (\d+) health error(?:\(s\)|s)? on "
                           r"(\d+) (?:instance|librar)\S*(?:, (\d+) new(?:: (\S+) (\S+))?)?(?:; (\d+) not reachable)?\s*\Z")
_FLEET_DOWN_RX = re.compile(r"^NOT ANSWERING: ([^|]{1,120}) \| ([A-Za-z]{0,20}) \| ([0-9T:.+-]{10,40}) \| (.{0,400})\Z")
RUN_WHY_MAX = 200                   # characters of a failed run's last line it keeps ("why"; redacted first: run_why)


def fleet_without_down(summ, report):
    """1.2.7: the Apps check's FLEET line without the libraries that don't answer, as if the rest were all it found; ""
    when nothing else in it is new. report: fleet.json, whose "new" names each new thing"""
    m = _FLEET_SUM_RX.match(str(summ or "").strip())
    if not m:
        return ""
    new = report.get("new") if isinstance(report, dict) else None
    if isinstance(new, list):
        other = [str(k) for k in new if "|unreachable|" not in str(k)]
        n, first = len(other), " ".join(other[0].split("|")[:2]) if other and other[0].count("|") > 1 else ""
    else:                                         # no report to ask: its own count, less the unread libraries
        n = max(0, int(m.group(5) or 0) - (int(m.group(8) or 0) if m.group(7) == "unreachable" else 0))
        first = f"{m.group(6)} {m.group(7)}" if m.group(6) and m.group(7) != "unreachable" else ""
    if not n:
        return ""
    return (f"FLEET: {m.group(1)} danger, {m.group(2)} warning(s), {m.group(3)} health error(s) on {m.group(4)} "
            f"instance(s), {n} new" + (f": {first}" if re.match(r"^\S+ \S+\Z", first) else ""))


def read_lately(libs):
    """the libraries whose numbers are current (mark_old_readings)"""
    return {n: v for n, v in (libs or {}).items() if not v.get("old")}


def old_readings(libs, now=None):
    """["radarr (last read Dec 15)"] of the libraries that aren't read any more"""
    return [f"{n} (last read {day_label(v['old'], now)})" for n, v in (libs or {}).items() if v.get("old")]


def disk_steady_words(rows):
    """1.2.7: the disks that clean-ups keep steady, each with how long its space lasts without the next one, a sentence each (the
    last without its full stop). rows: [(days, library)]"""
    return ". ".join(f"{n}: {disk_time(d) if d < 13.5 else f'about {d:.0f} days'} left without your next clean-up"
                     for d, n in sorted(rows)[:6])


def run_why(summ):
    """1.2.7 (F16-3): what a failed run keeps of its last line, for Last night: redacted, then cut"""
    return arrtool.redact(SECRET_RX.sub("[redacted]", str(summ or "").strip()))[:RUN_WHY_MAX]
