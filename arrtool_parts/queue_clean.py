# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= queue clean (stuck, failed, stalled, fake, malware)
# What Cleanuparr / Decluttarr do, with this tool's rules: a dry run unless --apply, a journal of every removal,
# protected libraries never touched, strikes before anything that might still recover, a safety stop when a run would
# remove an unusual number, and Usenet downloads are never deleted from the download client (only from the queue).
QUEUE_CLEAN_DEFAULTS = {
    "strikes": 3,                 # runs a stalled / slow / failed-import download must be seen in before it goes
    "min_hours": 6,               # ... and hours since it was first seen
    "slow_days": 0,               # remove a download whose ETA is over N days (0 = off)
    "remove_from_client": True,   # torrents only; Usenet data is never deleted from the client
    "keep_in_client_indexers": [],  # e.g. private trackers: leave the torrent seeding, remove it from the queue only
    # a torrent kept in the client (private, cross-seeded, below its seed target, in another queue) is removed from
    # the queue with changeCategory=true when its download client has a post-import category: the arr moves it there
    # (seeding on, out of the arr's category, so it doesn't turn up as untracked). Otherwise the queue forgets it.
    "change_category": False,
    "max_removals": 25,           # per library per run; more than this and nothing is removed (safety stop)
    "protected_libraries": [],    # protected/unlisted libraries whose QUEUE may be cleaned (formats stay read-only)
    "reset_on_progress": True,    # a stalled download that moved since the last run starts its strikes again (a slow
                                  # one: only when it moved min_progress_reset_pct, or is fast enough again)
    "stall_min_days": 0,          # qBittorrent: a stalled torrent also needs this many days since its last activity
    "ignore_above_gb": 0,         # never strike a download bigger than this as stalled or slow (0 = off)
    "slow_min_kbps": 0,           # slow: averaged under this many KB/s over slow_window_minutes (0 = off)
    "slow_window_minutes": 60,    # ... measured between runs at least this far apart
    "slow_max_hours": 0,          # slow: still downloading this many hours after it was grabbed (0 = off)
    "slow_blocklist": True,       # a slow torrent it removes is blocklisted and searched again (needs categories.slow)
    "slow_pause_on_limits": True, # qBittorrent: no slow strikes while its alternate speed limits are on, or it runs
                                  # at 80% or more of its global download limit (a cap, not a bad torrent)
    # never strike a download this far along as stalled or slow (0 = off), nor take a stuck torrent this far along out of
    # its client; only with it set may an unfinished file in qBittorrent's incomplete folder go (queue_clean_shared_reason)
    "never_above_percent": 0,
    # with it set: a stalled torrent over it that got no new byte for this many days goes after all (0 = never; 1.3.0)
    "give_up_days": 3,
    # 1.3.0: remove a stalled torrent that queue cleaning took off a queue and had to leave in qBittorrent, once nothing
    # keeps it there any more (left_behind; docs/write-gates.md). Off until the owner turns it on
    "remove_left_behind": False,
    "min_progress_reset_pct": 0,  # with reset_on_progress: how much of the size (%) must move to reset (0 = any)
    "content_blocker": True,      # qBittorrent: an executable inside a torrent makes it malware before import
    "manualimport_max": 10,       # /manualimport reads per run (each one scans the download folder)
    "lidarr": True,               # also check Lidarr's queue: report only unless protected_libraries lists it
    "unpack_wait_hours": 24,      # a download waiting to be unpacked is left alone (no strikes) this long
    "grab_loop_days": 7,
    "grab_loop_max": 3,           # after this many grabs without an import, a removal no longer searches again
    "categories": {"malware": True, "fake": True, "not_upgrade": True, "failed_import": True, "stalled": True,
                   "slow": False, "policy": False, "orphan": False, "unmonitored": False, "missing_files": True,
                   # off until the owner turns them on; reported either way
                   "metadata_stuck": False, "low_availability": False},
    # hours a torrent must be stuck fetching metadata / below availability 1 (besides the strikes)
    "metadata_stuck_hours": 6,
    "low_availability_hours": 24,
    # 1.3.0: remove an episode file that is a proven fake after its import, into Sonarr's Recycle Bin, at most 2 a day
    # (early-fakes; docs/write-gates.md). Off until the owner turns it on
    "remove_imported_fakes": False,
    # torrents never removed, by tracker host, qBittorrent category or tag
    "ignore": {"trackers": [], "categories": [], "tags": []},
    # the owner's own malware file-name patterns, as regexes matched against the whole base name (case-insensitive),
    # on top of the pinned data/malware-patterns.json. Local only: never fetched.
    "extra_malware_patterns": [],
    # named strike rules, first match wins: {"name", "privacy": private|public|any, "applies_to": new|upgrade|any,
    # "categories": [...], "strikes": n, "min_hours": h}. A torrent whose private flag is unknown counts as private
    "strike_rules": [],
    # the arr's download-client names (Settings > Download Clients) whose downloads are never removed
    "ignore_clients": [],
    # "HH:MM-HH:MM": no removals inside this window (strikes still count); the page's own Remove buttons still work
    "quiet_hours": "",
}
STRIKE_RULE_KEYS = ("name", "privacy", "applies_to", "categories", "strikes", "min_hours")
STRIKE_RULES_MAX = 20
EXTRA_MALWARE_MAX = 100
QUEUE_IGNORE_KEYS = ("trackers", "categories", "tags")
QUEUE_CATEGORIES = {
    # category: (blocklist, search for another release, needs strikes, what it means)
    "malware": (True, True, False, "executable or dangerous file in the download"),
    "fake": (True, True, True, "an episode grabbed over two days before it airs with a second sign that it isn't real, or a "
                                 "download far too small to be real"),
    "not_upgrade": (True, False, False, "finished, but Radarr/Sonarr won't import it: not an upgrade over the file on disk"),
    "failed_import": (True, True, True, "finished, but nothing in it can be imported (sample, no video, archive)"),
    "stalled": (True, True, True, "torrent stalled: no peers, or stuck fetching metadata"),
    "slow": (True, True, True, "download would take too long"),     # both only with slow_blocklist: queue_blocklists
    "policy": (False, False, False, "queue-review: the release is worse than the file it would replace"),
    "orphan": (False, False, False, "its movie or series was deleted from Radarr/Sonarr (kept so old configs load: the queue "
                                    "can't tell a deleted title from an unmatched download, so these are needs_you)"),
    "unmonitored": (False, False, False, "every movie or episode it covers is unmonitored"),
    "missing_files": (False, False, True, "the download client lost the files"),
    "metadata_stuck": (True, True, True, "torrent stuck fetching its metadata (qBittorrent metaDL) for hours "
                                         "(queue_clean.metadata_stuck_hours)"),
    "low_availability": (True, True, True, "torrent availability below 1 for hours: no peer has a full copy "
                                           "(queue_clean.low_availability_hours)"),
    "needs_you": (False, False, False, "Radarr/Sonarr needs a decision (manual import); never removed automatically"),
    "will_resolve": (False, False, False, "Radarr/Sonarr is waiting on something that sorts itself out (a TBA episode title); "
                                          "never removed"),
    "early": (False, False, False, "an episode grabbed over two days before it airs with no other sign of a fake, or a movie that claims "
                                   "a WEB or Blu-ray source more than a week before it has one; reported only, never "
                                   "removed (many are real, and release dates can be wrong)"),
    "client_error": (False, False, False, "the torrent client stopped it with an error; reported only, never removed"),
    "unpacking": (False, False, False, "still unpacking (an archive Unpackerr or the download client has to "
                                       "extract); no strikes while it waits"),
}
EARLY_DAYS = 7
QB_STALLED = ("stalledDL", "metaDL", "forcedMetaDL")
SLOW_LOOP_DAYS = 30         # slow downloads of one title count toward grab_loop_max at least this long
SLOW_LOOP_MOST = 3650       # and at most this long, whatever the config says
_RX_HOME_SOURCE = re.compile(r"web[ .-]?(dl|rip)|\bweb\b|blu-?ray|bdrip|brrip|remux|\bbd(25|50|66|100)?\b", re.I)
# no .com / .js: tracker web addresses ("www.1337x.com") end in those; checked only at the very end of a file name
DANGEROUS_EXT = r"\.(exe|lnk|scr|bat|cmd|msi|vbs|vbe|jse|wsf|ps1|jar|apk|hta|pif|cpl)"
# the arr's own texts (RejectedFileExtensionService): "Caution: Found potentially dangerous file with extension: .lnk"
_RX_MALWARE = re.compile(r"found (potentially dangerous|executable) file|(dangerous|executable|malicious) file with "
                         r"extension", re.I)
# message texts checked against real Cleanuparr event logs
_RX_WILL_RESOLVE = re.compile(r"TBA title and recently aired|episode title is TBA|waiting to import", re.I)
_RX_NOT_UPGRADE = re.compile(r"not an? (custom format |quality revision |quality )?upgrade|already imported|"
                             r"existing (movie|episode) file\(s\)? (is|are) (better|the same)", re.I)
# Sonarr's own line over a download it imported part of, or none of
_RX_PART_IMPORTED = re.compile(r"episodes? expected in this release w(as|ere) not imported", re.I)
_RX_NEEDS_YOU = re.compile(r"matched to (series|movie) by id|manual import required|unknown (series|movie)|"
                           # setup or passing trouble, not a bad release (CompletedDownloadService texts)
                           r"not a valid local path|remote path mapping|unable to parse download|"
                           r"automatic import is not possible|not enough free space|file is locked|locked file|access .*denied|"
                           r"permission|"
                           # Radarr 7 / Sonarr 5 score the renamed file too: losing the formats on rename is a naming
                           # problem, not a worse release (ImportRejectionReason.NotCustomFormatUpgradeAfterRename)
                           r"afterrename|after rename|"
                           r"invalid season or episode|unable to identify|was not found in the grab history|"
                           r"found matching (series|movie) via grab history|unable to determine if file is a sample|"
                           r"suspected multi-part file|album match is not close enough|"
                           # the import itself failed (ImportApprovedEpisodes / Movie): nothing is wrong with the release
                           r"failed to import", re.I)
_RX_JUNK = re.compile(r"no files found are eligible|\bsample\b|no video files|no audio tracks|"
                      r"password|encrypted|archive|rar file|unpack|not a valid video file|0 bytes|corrupt", re.I)
_RX_SAMPLE_NAME = re.compile(r"(\A|[-.])sample\.\w{2,4}\Z", re.I)       # sample.mkv, x-sample.mkv: never "The.Sample.2022.mkv"
_RX_STALLED = re.compile(r"stalled|no connections|downloading metadata|metadata", re.I)
# 6: downloads waiting on extraction. The arr's own text for a download that is still archives ("Found archive file,
# might need to be extracted"), Unpackerr's and SABnzbd's post-processing words. Never for an archive that can't be
# unpacked (password, CRC, missing volumes): that is a failed import as before.
_RX_UNPACK_WAIT = re.compile(r"found archive file|might need to be extracted|\bunpack(ing|errr?)?\b|\bbeing unpacked\b|\bextract(ing|ion)\b|"
                             r"waiting (for|on|to) (extract|unpack)|post-?processing|\bverifying\b|\brepairing\b|"
                             r"queued for (unpack|extract|post)", re.I)
_RX_UNPACK_FAILED = re.compile(r"password|encrypted|\bcrc\b|(unpack|extract)\w* (has )?failed|failed to (unpack|extract)|"
                               r"corrupt|missing (volume|part|block)s?|unexpected end of archive|not enough (repair )?"
                               r"blocks|repair failed", re.I)
_RX_ARCHIVE_NAME = re.compile(r"\.(rar|r\d{2,3}|\d{3}|7z|zip)$", re.I)
_RX_VIDEO_NAME = re.compile(r"\.(mkv|mp4|m4v|avi|ts|m2ts|wmv|mov|webm|iso|flac|mp3|m4a|m4b|epub|azw3|mobi|pdf)$", re.I)


def unpack_wait(r):
    """one queue record -> why it is waiting to be unpacked, or "" (not waiting, or an archive that can't be)"""
    msgs = queue_messages(r)
    if _RX_UNPACK_FAILED.search(queue_said(r)):
        return ""
    m = _RX_UNPACK_WAIT.search(msgs)
    if m:
        return f"waiting to unpack ({m.group(0).lower()}): {kept_words(msgs, 160)}"
    names = [str(sm.get("title") or "").strip() for sm in r.get("statusMessages") or [] if sm.get("title")]
    if names and any(_RX_ARCHIVE_NAME.search(x) for x in names) and not any(_RX_VIDEO_NAME.search(x) for x in names):
        arch = [x.rsplit("/", 1)[-1] for x in names if _RX_ARCHIVE_NAME.search(x)]
        return f"waiting to unpack: only archive files so far ({', '.join(arch[:3])})"
    return ""


def queue_blocklists(cat, cfg):
    """whether removing a download of this category blocklists its release (a torrent's: queue_delete_path has the
    guards). Slow has a setting of its own, on unless set false"""
    return QUEUE_CATEGORIES[cat][0] and (cat != "slow" or (cfg or {}).get("slow_blocklist") is not False)


IGNORE_CLIENTS_MAX = 50


def queue_clean_settings(model):
    cfg = copy.deepcopy(QUEUE_CLEAN_DEFAULTS)
    user = model.c.get("queue_clean") or {}
    bad = set(user) - set(cfg) - {k for k in user if k.startswith("_")}
    if bad:
        die(f"config: queue_clean has unknown key(s) {sorted(bad)}")
    for k, v in user.items():
        if k == "categories":
            if isinstance(v, dict) and "deleted" in v:      # "deleted" is another name for orphan
                v = dict({x: y for x, y in v.items() if x != "deleted"}, orphan=v["deleted"])
            badc = set(v) - set(cfg["categories"]) - {x for x in v if x.startswith("_")}
            if badc:
                die(f"config: queue_clean.categories: unknown {sorted(badc)}")
            cfg["categories"].update({x: bool(y) for x, y in v.items() if not x.startswith("_")})
        elif not k.startswith("_"):
            cfg[k] = v
    queue_clean_rule_settings(cfg)
    for k in ("protected_libraries", "keep_in_client_indexers"):     # a string would turn `in` into a substring test
        if not isinstance(cfg[k], list) or not all(isinstance(x, str) for x in cfg[k]):
            die(f"config: queue_clean.{k} must be a list of names")
    for k in ("strikes", "min_hours", "slow_days", "max_removals", "stall_min_days", "ignore_above_gb", "unpack_wait_hours",
              "manualimport_max", "grab_loop_days", "grab_loop_max", "metadata_stuck_hours", "low_availability_hours",
              "slow_min_kbps", "slow_window_minutes", "slow_max_hours", "never_above_percent", "min_progress_reset_pct",
              "give_up_days"):
        if isinstance(cfg[k], bool) or not isinstance(cfg[k], (int, float)) or cfg[k] < 0:
            die(f"config: queue_clean.{k} must be a number, 0 or more")
    for k in ("never_above_percent", "min_progress_reset_pct"):
        if cfg[k] > 100:
            die(f"config: queue_clean.{k} is a percentage, 0 to 100")
    if cfg["give_up_days"] > 365:
        die("config: queue_clean.give_up_days is 0 to 365 days (0 = never)")
    for k in ("remove_from_client", "reset_on_progress", "content_blocker", "slow_pause_on_limits", "slow_blocklist",
              "change_category", "remove_imported_fakes", "remove_left_behind"):
        if not isinstance(cfg[k], bool):
            die(f"config: queue_clean.{k} must be true or false")
    errs = extra_malware_errors(cfg["extra_malware_patterns"])
    if errs:
        die("config: " + errs[0])
    # the pinned list, then the owner's own patterns (compiled)
    cfg["malware_globs"] = malware_patterns(os.path.dirname(model.data_path)) + \
        extra_malware_rx(cfg["extra_malware_patterns"])
    return cfg


def queue_clean_rule_settings(cfg):
    """queue_clean.strikes may be a number or {"default": 3, "<category>": n} (strikes per category), and
    queue_clean.ignore lists tracker hosts, qBittorrent categories and tags whose torrents are never removed"""
    st = cfg.get("strikes")
    cfg["strikes_by_category"] = {}
    if isinstance(st, dict):
        bad = sorted(k for k in st if not k.startswith("_") and k != "default" and k not in QUEUE_CATEGORIES)
        if bad:
            die(f"config: queue_clean.strikes: unknown categor{'y' if len(bad) == 1 else 'ies'} {bad}")
        vals = {k: v for k, v in st.items() if not k.startswith("_")}
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 for v in vals.values()):
            die("config: queue_clean.strikes: each is a number, 0 or more")
        cfg["strikes"] = vals.get("default", QUEUE_CLEAN_DEFAULTS["strikes"])
        cfg["strikes_by_category"] = {k: v for k, v in vals.items() if k != "default"}
    ig = cfg.get("ignore")
    if not isinstance(ig, dict) or any(k not in QUEUE_IGNORE_KEYS for k in ig if not k.startswith("_")) or \
            not all(isinstance(ig.get(k, []), list) and all(isinstance(x, str) and x.strip() for x in ig.get(k, []))
                    for k in QUEUE_IGNORE_KEYS):
        die('config: queue_clean.ignore is {"trackers": ["tracker.example.org"], "categories": ["manual"], '
            '"tags": ["keep"]}')
    cfg["ignore"] = {k: [x.strip().lower() for x in ig.get(k, [])] for k in QUEUE_IGNORE_KEYS}
    ic = cfg.get("ignore_clients")
    if not isinstance(ic, list) or len(ic) > IGNORE_CLIENTS_MAX or not all(isinstance(x, str) and 0 < len(x.strip()) <= 100
                                                            for x in ic):
        die('config: queue_clean.ignore_clients is a list of Radarr/Sonarr\'s download-client names, e.g. ["qBittorrent '
            'manual"]')
    cfg["ignore_clients"] = [x.strip().lower() for x in ic]
    qh = cfg.get("quiet_hours")
    if qh not in ("", None) and not (isinstance(qh, str) and QUIET_HOURS_RX.match(qh)):
        die(f'config: queue_clean.quiet_hours must be "HH:MM-HH:MM" (e.g. "23:00-07:00"), not {qh!r}')
    cfg["quiet_hours"] = qh or ""
    cfg["strike_rules"] = strike_rules_checked(cfg.get("strike_rules"))
    return cfg



def strike_rules_checked(rules):
    """queue_clean.strike_rules, checked -> the list (Abort on a bad one)"""
    if rules in (None, []):
        return []
    if not isinstance(rules, list) or len(rules) > STRIKE_RULES_MAX:
        die(f"config: queue_clean.strike_rules is a list of up to {STRIKE_RULES_MAX} rules")
    out = []
    for i, r in enumerate(rules):
        where = f"config: queue_clean.strike_rules[{i}]"
        if not isinstance(r, dict):
            die(f'{where} is {{"privacy": "private", "applies_to": "upgrade", "strikes": 6}}')
        bad = sorted(k for k in r if not k.startswith("_") and k not in STRIKE_RULE_KEYS)
        if bad:
            die(f"{where}: unknown key(s) {bad}")
        if r.get("privacy", "any") not in ("private", "public", "any"):
            die(f"{where}.privacy is private, public or any")
        if r.get("applies_to", "any") not in ("new", "upgrade", "any"):
            die(f"{where}.applies_to is new, upgrade or any")
        st = r.get("strikes")
        if isinstance(st, bool) or not isinstance(st, int) or not 1 <= st <= 100:
            die(f"{where}.strikes is a whole number from 1 to 100")
        mh = r.get("min_hours")
        if mh is not None and (isinstance(mh, bool) or not isinstance(mh, (int, float)) or not 0 <= mh <= 8760):
            die(f"{where}.min_hours is a number of hours, 0 to 8760")
        cats = r.get("categories")
        if cats is not None and not (isinstance(cats, list) and cats and all(
                isinstance(c, str) and c in QUEUE_CATEGORIES and QUEUE_CATEGORIES[c][2] for c in cats)):
            die(f"{where}.categories lists categories that take strikes: "
                f"{sorted(c for c, v in QUEUE_CATEGORIES.items() if v[2])}")
        nm = r.get("name", f"rule {i + 1}")
        if not (isinstance(nm, str) and 0 < len(nm) <= 60):
            die(f"{where}.name is a short name")
        out.append({"name": nm, "privacy": r.get("privacy", "any"), "applies_to": r.get("applies_to", "any"),
                    "categories": list(cats) if cats else None, "strikes": st, "min_hours": mh})
    return out


def queue_upgrade_kind(app, rs):
    """"upgrade" when every title the download covers already has a file, "new" when one has none, "" when the queue
    record doesn't say (queue_read's includeMovie / includeEpisode)"""
    if app == "radarr":
        m = rs[0].get("movie") if isinstance(rs[0].get("movie"), dict) else None
        if m is None or not isinstance(m.get("hasFile"), bool):
            return ""
        return "upgrade" if m["hasFile"] else "new"
    if app == "sonarr":
        eps = [r.get("episode") for r in rs]
        if not eps or not all(isinstance(e, dict) and isinstance(e.get("hasFile"), bool) for e in eps):
            return ""
        return "upgrade" if all(e["hasFile"] for e in eps) else "new"
    return ""


def queue_strike_rule(cfg, cat, t, proto, kind):
    """the first queue_clean.strike_rules entry for this download, or None. Privacy: a torrent's private flag (unknown
    counts as private, the careful side); a Usenet download matches only privacy "any". kind: queue_upgrade_kind's
    answer; "" matches only applies_to "any"."""
    priv = ("private" if (t or {}).get("private") is not False else "public") if proto == "torrent" else ""
    for r in cfg.get("strike_rules") or []:
        if r["categories"] and cat not in r["categories"]:
            continue
        if r["privacy"] != "any" and r["privacy"] != priv:
            continue
        if r["applies_to"] != "any" and r["applies_to"] != kind:
            continue
        return r
    return None


# the categories whose strikes stop counting while the torrent client is unreadable, firewalled or disconnected: the
# client side may be the problem (metadata_stuck and low_availability depend on peers too)
QUEUE_SPEED_CATEGORIES = ("stalled", "slow", "metadata_stuck", "low_availability")      # about its speed or its peers
# never for a download linked to no title: every category that can remove, but malware
QUEUE_NOT_UNMATCHED = QUEUE_SPEED_CATEGORIES + ("fake", "not_upgrade", "failed_import", "policy", "orphan", "unmonitored",
                                                "missing_files")
QUEUE_FREEZE_CATEGORIES = ("stalled", "slow", "missing_files", "metadata_stuck", "low_availability")


def known_progress(t):
    """how far along the client says this torrent is, 0 to 1, or None when it doesn't say (missing, text, true/false)"""
    p = (t or {}).get("progress")
    return p if isinstance(p, (int, float)) and not isinstance(p, bool) and p == p else None


def queue_stays_too(row, t, cfg, cli, ctx, kind=""):
    """1.2.6: True when a stuck, unfinished torrent that must stay in its client (keep_in_client) stays in the app's queue
    too. Taken off, it isn't blocklisted (Remove Failed would delete it), so no other release is searched, and nobody
    imports it when it finishes. Not when the removal would still blocklist it (Remove Failed known off), nor where the
    owner chose that torrents only leave the queue (remove_from_client off, keep_in_client_indexers). And only for an
    upgrade (kind: queue_upgrade_kind's answer): while it waits in the queue, the app takes no equal release, so a title
    with no file yet, a pack with one such episode, or one it isn't known of is taken off as before"""
    if kind != "upgrade":
        return False
    if row["category"] not in QUEUE_SPEED_CATEGORIES or not row.get("keep_in_client") or t is None or \
            (known_progress(t) or 0) >= 1 or cfg.get("remove_from_client") is not True or \
            row["indexer"] in (cfg.get("keep_in_client_indexers") or []):
        return False
    if not queue_blocklists(row["category"], cfg):
        return True
    n, cache = row["instance"], ctx.setdefault("_remove_failed", {})
    if n not in cache:
        dcs = _safe_get(cli, "/downloadclient", None)
        cache[n] = {d.get("name") or "": d.get("removeFailedDownloads") for d in dcs if isinstance(d, dict)} \
            if isinstance(dcs, list) else {}
    return cache[n].get(row.get("client") or "", True) is not False


QUEUE_STAYS_WORDS = "stays in the queue until it finishes, because its torrent has to stay in the client"


KEEP_LATE = "not read yet)"             # how _away_reason's words end when its time ran out: the next snapshot goes on
KEEP_UNREAD = "couldn't be read just now)"      # and when a client didn't give a file list: the next snapshot asks again


def queue_hold_staying(rows):
    """1.2.6: hold each row whose torrent stays in the queue too (queue_stays_too), as the run's other holds do: never
    removed, and never listed as about to go. One that something else holds keeps that reason"""
    for r in rows:
        if r.get("stays") and not r.get("held"):
            r.update(act=False, waiting="", held=QUEUE_STAYS_WORDS)
        elif r.get("act") and not r.get("held") and r["category"] != "malware" and \
                str(r.get("keep_in_client") or "").endswith((KEEP_LATE, KEEP_UNREAD)):
            # 1.2.7: taken off now, its torrent would stay behind in the client, and no run would look at it again
            r.update(act=False, held="another torrent's file list couldn't be read; the next run asks for it again"
                     if r["keep_in_client"].endswith(KEEP_UNREAD) else
                     "the check for shared files isn't done yet; the next run goes on with it")
    return rows


def queue_strikes(cfg, cat):
    """the strikes a download in this category needs (queue_clean.strikes, per category where set)"""
    return (cfg.get("strikes_by_category") or {}).get(cat, cfg["strikes"])


def queue_ignored(t, cfg):
    """why queue-clean never removes this torrent (queue_clean.ignore), or "" """
    ig = cfg.get("ignore") or {}
    if not t:
        return ""
    host = _tracker_host(t.get("tracker"))
    if host and any(host == x or host.endswith("." + x) for x in ig.get("trackers") or []):
        return f"ignored: tracker {host} (your queue rules)"
    cats = torrent_categories(t) & set(ig.get("categories") or [])
    if cats:
        return f"ignored: category {sorted(cats)[0]} (your queue rules)"
    tags = {x.lower() for x in _qb_tags(t)} & set(ig.get("tags") or [])
    if tags:
        return f"ignored: tag {sorted(tags)[0]} (your queue rules)"
    return ""


# ================================================================= Ignored downloads (Settings → Rules)
# ignored_downloads: one list the owner keeps of downloads nothing here acts on, by hash (a torrent's info hash or a
# queue's download id), tag, category, tracker host or client name (the arr's download-client name, or a torrent
# client's id: qbit, transmission, deluge, rtorrent, qbit2). A read-side filter: queue cleaning holds a match (never
# removed), the torrent buttons and the scheduled torrent jobs (qbit-tag, qbit-signals, qbit-category, mover-pause,
# space-pause) leave it out, so a skipped download is never written. Each feature's own exceptions
# (queue_clean.ignore, ignore_clients, keep_in_client_indexers, protected libraries) stay as they are.
IGNORED_KINDS = (("hashes", "hash"), ("tags", "tag"), ("categories", "category"), ("trackers", "tracker"),
                 ("clients", "client"))
IGNORED_MAX = 200                     # entries in one list
IGNORED_VALUE_RX = re.compile(r"^[^\x00-\x1f\x7f,]{1,200}\Z")
IGNORED_WHERE = "Settings → Rules → Ignored downloads"


def ignored_downloads_errors(c):
    ig = c.get("ignored_downloads") if isinstance(c, dict) else None
    if ig is None:
        return []
    keys = dict(IGNORED_KINDS)
    if not isinstance(ig, dict) or any(k not in keys for k in ig if not str(k).startswith("_")):
        return ["ignored_downloads must be {" + ", ".join(f'"{k}": [...]' for k, _ in IGNORED_KINDS) + "}"]
    errs = []
    for k in keys:
        v = ig.get(k)
        if v is None:
            continue
        if not (isinstance(v, list) and len(v) <= IGNORED_MAX and
                all(isinstance(x, str) and IGNORED_VALUE_RX.match(x.strip()) for x in v)):
            errs.append(f"ignored_downloads.{k} is a list of up to {IGNORED_MAX} names (no commas, at most 200 "
                        "characters each)")
    return errs


def ignored_conf(c):
    """{kind: set of lower-case values} from the config (empty sets when there is none or it is malformed)"""
    ig = c.get("ignored_downloads") if isinstance(c, dict) else None
    ig = ig if isinstance(ig, dict) and not ignored_downloads_errors(c) else {}
    return {k: {str(x).strip().lower() for x in (ig.get(k) or []) if str(x).strip()} for k, _ in IGNORED_KINDS}


def download_ignored(c, h=None, t=None, client=None):
    """why the owner's Ignored downloads list skips this download, or "". h: its torrent hash or queue download id;
    t: its torrent client row (tags, category, tracker, client id); client: the arr's download-client name"""
    ig = c if isinstance(c, dict) and set(c) == {k for k, _ in IGNORED_KINDS} else ignored_conf(c)
    if not any(ig.values()):
        return ""
    t = t if isinstance(t, dict) else {}
    hs = {str(x).strip().lower() for x in (h, t.get("hash")) if x}
    hit = sorted(hs & ig["hashes"])
    if hit:
        return f"ignored: hash {hit[0][:12]}… ({IGNORED_WHERE})"
    tags = {x.lower() for x in _qb_tags(t)} & ig["tags"]
    if tags:
        return f"ignored: tag {sorted(tags)[0]} ({IGNORED_WHERE})"
    cats = torrent_categories(t) & ig["categories"]
    if cats:
        return f"ignored: category {sorted(cats)[0]} ({IGNORED_WHERE})"
    host = _tracker_host(t.get("tracker"))
    if host and any(host == x or host.endswith("." + x) for x in ig["trackers"]):
        return f"ignored: tracker {host} ({IGNORED_WHERE})"
    names = {str(client or "").strip().lower()} | ({tid(t).lower()} if t else set())
    hit = sorted((names - {""}) & ig["clients"])
    if hit:
        return f"ignored: client {hit[0]} ({IGNORED_WHERE})"
    return ""


def availability_text(v):
    """a torrent's availability (copies of it the swarm holds, a float like 49.98699951171875) in two decimals, rounded
    down: 0.996 is not a full copy, so it must never read as 1.00. Text only: every rule compares the number itself"""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    text = f"{v:.2f}"
    return f"{float(text) - 0.01:.2f}" if float(text) > v else text


def queue_torrent_rule(t, cat, cfg, r):
    """rules from what qBittorrent says: stuck fetching metadata (only when that category is on: otherwise
    it stays "stalled", as before) and availability below 1 (reported whether on or not). -> (category, detail)"""
    status = str(r.get("status") or "").lower()
    if status in ("completed", "paused", "delay") or (known_progress(t) or 0) >= 1:
        return None, ""
    state = str(t.get("state") or "")
    if cfg["categories"].get("metadata_stuck") and cat in (None, "stalled") and \
            (state in ("metaDL", "forcedMetaDL") or t.get("has_metadata") is False):
        return "metadata_stuck", f"{client_label(tid(t))}: {state or 'no metadata'}: its metadata hasn't arrived"
    a = t.get("availability")
    if cat is None and _qb_num(a) and 0 <= a < 1 and state not in (
            "pausedDL", "stoppedDL", "queuedDL", "checkingDL", "checkingResumeData", "moving", "metaDL",
            "forcedMetaDL", "allocating"):
        return "low_availability", f"availability {availability_text(a)}: no peer has a full copy"
    return None, ""


def _qnum(x):
    """a queue record's size field as a number (0 when missing or not one)"""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 else 0


def parse_timeleft(s):
    """'1.02:03:04' or '02:03:04' -> hours (None when unknown)"""
    m = re.match(r"^(?:(\d+)\.)?(\d+):(\d+):(\d+)", s or "")
    if not m:
        return None
    d, h, mi, _ = (int(x or 0) for x in m.groups())
    return d * 24 + h + mi / 60


def _all_junk(r):
    """every file the arr reported on was rejected as junk (a rejected sample next to a good file is not junk)"""
    per_file = [sm for sm in r.get("statusMessages") or [] if sm.get("messages")]
    if not per_file:
        return bool(_RX_JUNK.search(queue_said(r)))
    return all(_junk_file(r, sm) for sm in per_file)


def _junk_file(r, sm):
    """is this file junk, by what the arr says about it or by a sample's file name? Not by any other word in its name: a
    film called Password isn't locked"""
    said = _without_names(r, " | ".join(str(x) for x in sm.get("messages") or []))
    return bool(_RX_JUNK.search(said) or _RX_SAMPLE_NAME.search(str(sm.get("title") or "").strip()))


def _not_an_upgrade(app, rs):
    """do the arr's messages alone say that nothing in this download is wanted? Every file it reports on is no upgrade,
    already imported or junk. Never for a download of several episodes: one imported episode says nothing about the rest,
    so only /manualimport (import_verdict) can tell. With one episode, Sonarr's own "episodes expected ... not imported"
    line is about that one"""
    if app == "sonarr" and queue_episode_count(rs) > 1 or not _RX_NOT_UPGRADE.search(queue_messages(rs[0])):
        return False
    for sm in rs[0].get("statusMessages") or []:
        said = sm.get("messages") or []
        left = [x for x in said if not _RX_PART_IMPORTED.search(x)]
        about = " | ".join([sm.get("title") or ""] + left)
        if (left or not said) and not _RX_NOT_UPGRADE.search(about) and not _junk_file(rs[0], dict(sm, messages=left)):
            return False
    return True


def _dangerous_name(name):
    return bool(re.search(DANGEROUS_EXT + r"\s*$", (name or "").strip(), re.I))


def kept_words(text, most=200):
    """an app's message as a row, a report and the journal keep it: a key hidden first, then cut. A key that the cut goes
    through is no longer known as one"""
    return app_words(text)[:most]


def queue_messages(r):
    out = [r.get("errorMessage") or ""]
    for sm in r.get("statusMessages") or []:
        out.append(sm.get("title") or "")
        out += sm.get("messages") or []
    return " | ".join(x for x in out if x)


def _without_names(r, text):
    """an arr's text without the names it can quote: the release, its files, the last part of its folder"""
    names = [r.get("title"), str(r.get("outputPath") or "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]]
    names += [sm.get("title") for sm in r.get("statusMessages") or [] if sm.get("messages")]
    for x in sorted({str(x) for x in names if len(str(x or "")) > 3}, key=len, reverse=True):
        text = text.replace(x, " ")
    return text


def queue_said(r):
    """queue_messages in the arr's (and the client's) own words alone: without the names of the release and its files,
    which can hold any word. A line without messages under it is the arr's own text, unless it is a name"""
    out = [r.get("errorMessage") or ""]
    for sm in r.get("statusMessages") or []:
        t = str(sm.get("title") or "")
        out += sm.get("messages") or ([t] if " " in t and not (_RX_VIDEO_NAME.search(t) or _RX_ARCHIVE_NAME.search(t))
                                      else [])
    return _without_names(r, " | ".join(str(x) for x in out if x))


LENGTH_UNKNOWN = "length unknown"


def _usual_length(app, rs):
    if app != "sonarr":
        return "a film"
    return "an episode" if len(rs) == 1 else f"{len(rs)} episodes"


def queue_small(model, app, rs):
    """a download far too small for its length -> (MB, MB a minute, minutes, is that length known), else None"""
    r = rs[0]
    size = r.get("size") or 0
    item = r.get("series") or r.get("movie") or {}
    known = item.get("runtime")
    known = known if isinstance(known, (int, float)) and not isinstance(known, bool) and known > 0 else 0
    runtime = 0 if app == "lidarr" else known or (45 if app == "sonarr" else 100)   # music: no floor
    per_min = size / max(1, len(rs)) / 1048576 / max(1, runtime)
    hevc = re.search(r"x265|hevc|h\.?265|av1", r.get("title") or "", re.I)
    if size and runtime >= 10 and per_min < model.d["size_floor"]["min"] / (8 if hevc else 4):
        return size / 1048576, per_min, runtime, bool(known)
    return None


_RX_DISC_FILE = re.compile(r"(?:\A|[\\/])(?:BDMV|VIDEO_TS)[\\/]", re.I)


def early_names_proof(rs, vids):
    """why these videos can't be the episode (grabbed before it aired), or "": every one has a name that is unrelated
    (name_fits). A scrambled name or a disc's numbered files say nothing: not sure is never a proof"""
    r = rs[0]
    series = r.get("series") if isinstance(r.get("series"), dict) else {}
    if not vids or not series.get("title") or not r.get("title") or any(_RX_DISC_FILE.search(x) for x in vids):
        return ""
    if any(name_fits(x, r["title"], series, queue_episodes(rs)) != "unrelated" for x in vids):
        return ""
    name = kept_words(re.split(r"[\\/]", vids[0])[-1], 120)
    return f"its video is called {name}, which fits neither the episode nor the release"


def early_fake_proof(model, app, rs):
    """1.2.11 (128): what besides its date says that an episode grabbed over 48 hours before it airs is a fake, by its queue
    record, or "": far too small for a length that is known; finished, and nothing in it can be imported; no name fits"""
    r = rs[0]
    small = queue_small(model, app, rs)
    if small and small[3]:
        return f"{small[0]:.0f} MB for {len(rs)} x {small[2]} min"
    if (r.get("trackedDownloadState") or "").lower() in ("importblocked", "importpending", "importfailed", "failedpending", "failed") \
            and _all_junk(r) and not unpack_wait(r) and not _RX_WILL_RESOLVE.search(queue_messages(r)) \
            and not _RX_NEEDS_YOU.search(queue_messages(r)):        # "Unable to determine if file is a sample": not sure
        return "nothing in it can be imported"
    # Sonarr names the files it has something to say about, not all of them: a sample or a packed one says nothing
    names = [str(sm.get("title") or "").strip() for sm in r.get("statusMessages") or []]
    if any(_RX_ARCHIVE_NAME.search(x) for x in names):
        return ""
    return early_names_proof(rs, [x for x in names if _RX_VIDEO_NAME.search(x) and not re.search(r"\bsample\b", x, re.I)])


def early_files_proof(rs, files, rules):
    """the same by the torrent client's file list and the content rules, or "": no video at all, or only unrelated ones.
    An empty list says nothing, nor does one with an archive, a file the rules don't know (.rmvb, no extension), or a
    video only among the files the client is set to skip"""
    video, known = {x.lower() for x in rules["video"]}, {x.lower() for k in ("subtitle", "extra") for x in rules[k]}
    names = [(re.sub(r"\.(?:!qB|part)\Z", "", str(f.get("name") or ""), flags=re.I), f.get("priority") != 0)
             for f in files or [] if isinstance(f, dict)]
    ext = {x: os.path.splitext(x)[1][1:].lower() for x, _ in names}
    if not any(on for _, on in names) or any(_RX_ARCHIVE_NAME.search(x) or e not in video | known for x, e in ext.items()):
        return ""
    vids = [x for x, _ in names if ext[x] in video]
    if not vids:
        return "no video file in the torrent"
    return early_names_proof(rs, vids) if any(on and ext[x] in video for x, on in names) else ""


# 1.3.0 (opt-1020): the proof that an episode grabbed before it airs is a fake (docs/write-gates.md, "Fake episodes"). It
# removes a download here at the first look, and in early_fakes.py a file that was imported. Measured on 14,964 imports:
# each sign together with the date found the 7 fakes and nothing else. Never widen it
EARLY_FAKE_HOURS = 24                  # it airs more than this long after the grab or the import
EARLY_FAKE_SHARE = 0.85                # sign A: smaller than this share of the size the indexer gave...
EARLY_FAKE_HALF = (0.48, 0.52)         # ...but not about half of it: some indexers count double
EARLY_FAKE_TWIN_DAYS = 90              # sign B: the same size, to the byte, as an earlier import of another episode


def _fake_bytes(v):
    """a size in bytes from a number or the text history keeps, or None"""
    if isinstance(v, str) and re.fullmatch(r"[0-9]{1,15}", v):
        v = int(v)
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def early_fake_short(size, said):
    """sign A in words, or "": this many bytes, of the size the indexer gave"""
    if not size or not said or size / said >= EARLY_FAKE_SHARE or EARLY_FAKE_HALF[0] <= size / said <= EARLY_FAKE_HALF[1]:
        return ""
    return f"it is {size / 1e6:,.0f} MB, and the indexer said {said / 1e6:,.0f} MB"


def early_fake_refs(cli, now_ts, cache):
    """the imports of the last EARLY_FAKE_TWIN_DAYS days, read once a library a run (cache). Raises when they can't be read"""
    if "refs" not in cache:
        since = utc_from_ts(now_ts - EARLY_FAKE_TWIN_DAYS * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
        cache["refs"] = [(_fake_bytes((x.get("data") or {}).get("size")), x.get("seriesId"), x.get("episodeId"),
                          str(x.get("downloadId") or "").upper(), str(x.get("date") or "")[:19])
                         for x in history_since(cli, since, ["downloadFolderImported"])
                         if isinstance(x, dict) and isinstance(x.get("data") or {}, dict)]
    return cache["refs"]


def early_fake_twin(refs, size, series, episode, dl, at, odd_name=False):
    """sign B in words, or "": an import before `at` of another episode, by another download, had exactly this size. In the
    same show only with odd_name (the file's name fits nothing of it): a show's renumbered episodes share a file"""
    if any(n == size and _plain_int(e) and e != episode and d and d != str(dl).upper() and when < at[:19]
           and _plain_int(s) and (s != series or odd_name) for n, s, e, d, when in refs):
        return f"it has exactly the size ({size:,} bytes) of another episode imported before"
    return ""


def early_grab(recs, dl, episode):
    """what history says of the one grab of a download for one episode -> {"id", "size" (the smallest an indexer gave),
    "release"}, or None: no grab, another episode in it too, not a torrent, or a size that isn't known"""
    grabs = [x for x in recs if isinstance(x, dict) and x.get("eventType") in ("grabbed", 1) and
             str(x.get("downloadId") or "").upper() == str(dl).upper()]
    data = [x["data"] if isinstance(x.get("data"), dict) else {} for x in grabs]
    sizes = [_fake_bytes(d.get("size")) for d in data]
    if not grabs or not all(sizes) or any(x.get("episodeId") != episode for x in grabs) or \
            any(str(d.get("protocol") or "").strip().lower() not in ("2", "torrent") for d in data):
        return None
    last = max(grabs, key=lambda x: str(x.get("date") or ""))
    return {"id": last.get("id"), "size": min(sizes), "release": str(last.get("sourceTitle") or "")[:300]}


def early_queue_proof(cli, rs, t, run_at, cache):
    """why this queued download is a proven fake, or "". One episode, over EARLY_FAKE_HOURS before it airs and not aired
    yet, a torrent whose size its client knows by now. Anything that can't be read is no proof"""
    r = rs[0]
    ep, state = r.get("episode"), str(r.get("trackedDownloadState") or "").lower()
    if len(rs) != 1 or queue_grouped(r) or not isinstance(ep, dict) or not _plain_int(r.get("episodeId")) or \
            not _plain_int(r.get("seriesId")) or not r.get("downloadId") or state in ("importing", "imported"):
        return ""
    added, air = _utc(r.get("added")), _utc(ep.get("airDateUtc"))
    if not added or not air or air <= utc_from_ts(run_at) or air - added <= datetime.timedelta(hours=EARLY_FAKE_HOURS):
        return ""
    if t is not None and t.get("has_metadata", True) is False:
        return ""
    sizes = [x for x in (_fake_bytes(r.get("size")), _fake_bytes((t or {}).get("size")),
                         _fake_bytes((t or {}).get("total_size"))) if x]
    if not sizes:
        return ""
    size, dl = max(sizes), r["downloadId"]           # files the client is set to skip don't make it small
    try:
        h = cli.get(f"/history?page=1&pageSize=50&downloadId={urllib.parse.quote(str(dl))}")
        recs, total = h.get("records"), h.get("totalRecords")
        g = early_grab(recs, dl, r["episodeId"]) if isinstance(recs, list) and _plain_int(total) and total <= len(recs) else None
        sign = g and (early_fake_short(size, g["size"]) or early_fake_twin(
            early_fake_refs(cli, run_at, cache), size, r["seriesId"], r["episodeId"], dl, str(r.get("added") or "")))
    except Exception as e:                           # noqa: BLE001  not read: no proof, today's rules go on
        print(f"  a new grab couldn't be judged ({type(e).__name__})")
        return ""
    return f"grabbed {added:%Y-%m-%d %H:%M} UTC, episode airs {air:%Y-%m-%d %H:%M} UTC; {sign}" if sign else ""


def classify_download(model, app, rs, cfg, when=None, unpack=True):
    """one download (its queue records) -> (category, detail) or (None, ""). unpack=False: a download that waited to
    be unpacked for longer than queue_clean.unpack_wait_hours is classified like any other"""
    when = when or utcnow()
    r = rs[0]
    title = r.get("title") or ""
    msgs = queue_messages(r)
    state = (r.get("trackedDownloadState") or "").lower()
    status = (r.get("status") or "").lower()
    proto = (r.get("protocol") or "").lower()
    # a release can be called The.Bell.Jar: its own name, also repeated above the arr's messages, is no file's name (C9-3)
    own = title.strip().lower() if _dangerous_name(title) else None
    names = [str(sm.get("title") or "") for sm in r.get("statusMessages") or []]
    if _RX_MALWARE.search(msgs) or any(_dangerous_name(x) and x.strip().lower() != own for x in names):
        return "malware", kept_words(msgs or title)
    globs = cfg.get("malware_globs") if isinstance(cfg, dict) else None
    hit = next((h for h in (malware_pattern_hit(
        x, globs if x.strip().lower() != own else [g for g in globs if not isinstance(g, str)]) for x in names) if h), "") \
        if globs else ""
    if hit:
        src = "queue_clean.extra_malware_patterns" if hit.startswith("re:") else f"data/{MALWARE_PATTERNS_FILE}"
        return "malware", f"a file matches the malware pattern {hit} ({src}): {kept_words(msgs, 150)}"
    if own:
        return "needs_you", (f"its name ends in .{title.strip().rsplit('.', 1)[-1]}, like a program's, and nothing else says it "
                             "is one: look at its files, then keep it or remove it")
    if app == "sonarr":
        # two days of margin: streaming drops and international premieres often land a day early
        # only when none of its episodes was out: a pack of a running season holds the ones that aired
        added = _utc(r.get("added"))
        airs = [a for a in (_utc((x.get("episode") or {}).get("airDateUtc")) for x in rs) if a]
        if airs and added and added < min(airs) - datetime.timedelta(hours=48):
            # 1.2.11 (128): many real releases are early, so the date alone is no proof. Answered here in both cases: the
            # rules below could make it "not an upgrade", which goes at once
            said = f"grabbed {added:%Y-%m-%d %H:%M} UTC, episode airs {min(airs):%Y-%m-%d %H:%M} UTC"
            proof = early_fake_proof(model, app, rs)
            return ("fake", f"{said}; {proof}") if proof else ("early", said)
    small = queue_small(model, app, rs)
    if small:
        mb, per_min, runtime, known = small
        if not known:                    # it may be a short: reported only (queue_rows holds it)
            return "fake", f"{mb:.0f} MB, little for {_usual_length(app, rs)}, but {LENGTH_UNKNOWN}"
        return "fake", f"{mb:.0f} MB for {len(rs)} x {runtime} min ({per_min:.1f} MB/min)"
    if state in ("importblocked", "importpending", "importfailed", "failedpending", "failed") or \
            (status == "completed" and (r.get("trackedDownloadStatus") or "").lower() in ("warning", "error")):
        if unpack and not _RX_NOT_UPGRADE.search(msgs):
            why = unpack_wait(r)
            if why:
                return "unpacking", kept_words(why)
        if _RX_WILL_RESOLVE.search(msgs) and not _RX_NOT_UPGRADE.search(msgs):
            return "will_resolve", kept_words(msgs)
        if _RX_NEEDS_YOU.search(msgs):
            return "needs_you", kept_words(msgs)
        if _not_an_upgrade(app, rs):
            return "not_upgrade", kept_words(msgs)
        if _all_junk(r):
            return "failed_import", kept_words(msgs)
        return "needs_you", kept_words(msgs) or "import blocked (no reason given)"
    # qBittorrent's "downloading metadata" reaches the queue as status queued; a paused or delayed torrent is left be
    if proto == "torrent" and status not in ("completed", "paused", "delay") and \
            (status == "stalled" or _RX_STALLED.search(msgs)) and (status != "queued" or re.search("metadata", msgs, re.I)):
        return "stalled", kept_words(msgs) or status
    if app == "radarr" and _RX_HOME_SOURCE.search(title):
        added, mv = _utc(r.get("added")), r.get("movie") or {}
        home = [d for d in (_utc(mv.get("digitalRelease")), _utc(mv.get("physicalRelease"))) if d]
        if added and home and added < min(home) - datetime.timedelta(days=EARLY_DAYS):
            return "early", f"grabbed {added:%Y-%m-%d}, first home release {min(home):%Y-%m-%d}"
    eta = parse_timeleft(r.get("timeleft"))
    if cfg.get("slow_days") and eta is not None and eta > cfg["slow_days"] * 24 and status == "downloading":
        return "slow", f"{eta / 24:.1f} days left (over your {cfg['slow_days']:g})"
    return None, ""


SLOW_NEARLY_DONE_PCT = 95     # a slow download this far along is left to finish
SLOW_NEARLY_DONE_HOURS = 2    # ... and so is one its own pace finishes in this long
SLOW_FRESH_MINUTES = 10       # a speed measured this long ago still stands
QUEUE_CLEAN_EVERY_HOURS = 0.5  # the queue-clean job's own schedule, when the config names none


_CRON_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


def _cron_field(text, lo, hi):
    out = set()
    for part in text.split(","):
        m = re.fullmatch(r"(\*|\d{1,2}(?:-\d{1,2})?)(?:/(\d{1,2}))?", part)
        if not m:
            return None
        step = int(m.group(2)) if m.group(2) else 1
        if step < 1:
            return None
        if m.group(1) == "*":
            a, b = lo, hi
        elif "-" in m.group(1):
            a, b = (int(x) for x in m.group(1).split("-"))
        else:
            a = int(m.group(1))
            b = hi if m.group(2) else a
        if not lo <= a <= b <= hi:
            return None
        out.update(range(a, b + 1, step))
    return out


def cron_fields(expr):
    """a five-field cron schedule (numbers, *, a-b, lists and /steps; no names or @words) -> [minutes, hours, days,
    months, weekdays, days-is-*, weekdays-is-*], or None when it isn't one"""
    if not isinstance(expr, str) or len(expr) > 100:
        return None
    parts = expr.split()
    if len(parts) != 5:
        return None
    sets = [_cron_field(p, lo, hi) for p, (lo, hi) in zip(parts, _CRON_RANGES)]
    if any(not x for x in sets):
        return None
    sets[4] = {d % 7 for d in sets[4]}
    return sets + [parts[2] == "*", parts[4] == "*"]


def _cron_match(f, t):
    if t.minute not in f[0] or t.hour not in f[1] or t.month not in f[3]:
        return False
    dom, dow = t.day in f[2], (t.isoweekday() % 7) in f[4]
    return (dom and dow) if (f[5] or f[6]) else (dom or dow)      # cron: both day fields set means either


def cron_next(f, after, days=8):
    """the first minute after `after` (local time) the schedule fires, or None within `days`"""
    t = after.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
    for _ in range(days * 1440):
        if _cron_match(f, t):
            return t
        t += datetime.timedelta(minutes=1)
    return None


def cron_prev(f, at, days=8):
    """the last minute at or before `at` the schedule fired, or None within `days`"""
    t = at.replace(second=0, microsecond=0)
    oldest = t - datetime.timedelta(minutes=days * 1440)
    while t > oldest:
        if _cron_match(f, t):
            return t
        if not _cron_match([f[0], range(24), *f[2:]], t.replace(minute=min(f[0]))):
            t = t.replace(hour=0, minute=0)              # 1.3.0: not this day at all: on to the day before
        elif t.hour not in f[1]:
            t = t.replace(minute=0)
        t -= datetime.timedelta(minutes=1)
    return None


def job_every_hours(spec):
    """R2 S05-16: how often a job's schedule runs it, in hours (a weekly "at" 168, a daily one 24, else every_hours, as
    next_run reads them); None for a job with no schedule of its own (the upgrade search), a cron or an odd spec"""
    spec = spec if isinstance(spec, dict) else {}
    if spec.get("at"):
        return 168.0 if spec.get("weekday") else 24.0
    e = spec.get("every_hours")
    return float(e) if isinstance(e, (int, float)) and not isinstance(e, bool) and e > 0 else None


def queue_every(model, run_at):
    """seconds between two queue-clean runs, by the job's schedule. A cron line: the time between its last two runs up to
    now, so a line with uneven hours allows a long gap only where it has one"""
    x = model.c
    for k in ("service", "jobs", "queue-clean"):
        x = x.get(k) if isinstance(x, dict) else None
    f = cron_fields(x.get("cron")) if isinstance(x, dict) and x.get("cron") else None
    if f:
        last = cron_prev(f, datetime.datetime.fromtimestamp(run_at), 32)
        before = cron_prev(f, last - datetime.timedelta(minutes=1), 32) if last else None
        return (last - before).total_seconds() if before else 168 * 3600.0
    return (job_every_hours(x) or QUEUE_CLEAN_EVERY_HOURS) * 3600


def strike_away(s, run_at):
    """nobody could tell, since this strike's last look, whether its download was stuck: that time is none of its hours"""
    if _qb_num(s.get("first")) and _qb_num(s.get("seen")):
        s["first"] = min(run_at, s["first"] + max(0, run_at - s["seen"]))


def strikes_unseen(strikes, n, run_at, every):
    """leave the time nobody looked out of a library's strikes, at the start of its run -> the keys changed. Unread: the
    last run couldn't read its queue or its torrent client. A gap: this tool, its container or the server was off, or the
    runs stopped. A gap is told from the schedule, or from two of the last runs' gaps that were about as long (steps),
    so a slower schedule outside the config still counts its hours, and one outage doesn't pass for a pace. The wait for unpacking is by the clock and removes nothing: left as it is"""
    away = set()
    for k, v in strikes.items():
        if not k.startswith(f"{n}:") or k.endswith(":unpacking") or not isinstance(v, dict) or \
                not (_qb_num(v.get("first")) and _qb_num(v.get("seen"))):
            continue
        gap, steps = run_at - v["seen"], v.get("steps")
        steps = [x for x in steps if _qb_num(x)] if isinstance(steps, list) else []
        unread = v.pop("unread", None)
        if unread or gap > 2.5 * every and sum(gap <= 2.5 * x for x in steps) < 2:
            strike_away(v, run_at)
            away.add(k)
        if not unread and gap > 0:
            v["steps"] = (steps + [round(gap)])[-4:]
    return away


GIVE_UP_GAP_HOURS = 6           # two looks further apart than this say nothing about the time between them
GIVEN_UP_LIMIT = 101            # never_above_percent for a torrent given up on: every unfinished one is below it


def give_up_idle(cfg, strikes, key, t, rs, run_at, unknown, not_seen, away=()):
    """1.3.0 (the owner's yes of 2026-12-29): the days a torrent at or over never_above_percent got no new byte, or None: not
    counted. Its own anchor in the strikes: the fewest bytes left so far, and when. Any new byte moves it, however few
    (min_progress_reset_pct compares two checks, so slow progress would look like none). It starts at the first check
    that sees the torrent there, never in the past. No time counts while nobody could tell (unknown: the strikes are
    frozen; not_seen, as theirs) or between two checks over GIVE_UP_GAP_HOURS apart. away: the keys strikes_unseen took that
    time out of already"""
    pct = download_percent(t, rs[0])
    if not cfg.get("give_up_days") or not cfg.get("never_above_percent") or t is None or pct is None or \
            not cfg["never_above_percent"] <= pct < 100:
        return None
    left = t.get("amount_left") if _qb_num(t.get("amount_left")) else slow_left(rs)
    s = strikes.get(key)
    if not _qb_num(left) or left <= 0:
        return None
    if not isinstance(s, dict) or not (_qb_num(s.get("first")) and _qb_num(s.get("seen")) and _qb_num(s.get("left"))) or left < s["left"]:
        s = strikes[key] = {"first": run_at, "seen": run_at, "left": left}
    elif key not in away and run_at - s["seen"] > GIVE_UP_GAP_HOURS * 3600:
        strike_away(s, run_at)
        s["seen"] = run_at
    if unknown:
        not_seen(key)
    s["seen"] = run_at
    return None if unknown else (run_at - s["first"]) / 86400


def slow_gap(cfg, every):
    """seconds between two looks at a download after which its speed is measured from new: over a longer gap (the
    container or the app was down) an average says nothing about the download"""
    return max(2 * slow_window(cfg), 2.5 * every)


def slow_window(cfg):
    """seconds between two speed measurements (queue_clean.slow_window_minutes)"""
    return max(1.0, float(cfg.get("slow_window_minutes") or 60)) * 60


def slow_left(rs):
    """the bytes a download has left, or None. Every record of a season pack carries the whole download's number, so it
    counts once; records that differ are added up (that reads faster, never slower)"""
    ls = [x.get("sizeleft") for x in rs]
    if not ls or not all(_qb_num(x) and x >= 0 for x in ls):
        return None
    return ls[0] if len(set(ls)) == 1 else sum(ls)


def slow_rule(cfg, strikes, key, rs, run_at, eta="", gap=None, paused=False):
    """the slow rules for a download still downloading -> ("slow", why, counts, still) or (None, "", False, False).
    Its speed is the average over at least slow_window_minutes, from the bytes left at two runs (so a burst or a pause
    at one moment decides nothing), and only a run that finished such a measurement gives a strike (counts) or takes
    them all back. slow_min_kbps: it is under that speed. slow_max_hours: still downloading that long after the grab,
    and its speed needs as long again. slow_days: the arr's time left (eta, its words) is over that, and so is what its
    speed says. Between two measurements a download with strikes keeps them, uncounted; still: it may go then too, when its
    speed since the last one (just after one: that one's) is slow by today's settings. paused: its speed says
    nothing now (a speed cap, a client that can't be read): measured from new afterwards"""
    rkey = f"{key}:rate"
    skey = f"{key}:slow"
    if not (cfg.get("slow_min_kbps") or cfg.get("slow_max_hours") or cfg.get("slow_days")):
        strikes.pop(rkey, None)
        return None, "", False, False
    late = ""
    added = _utc(rs[0].get("added")) if cfg.get("slow_max_hours") else None
    if added:
        hrs = (utc_from_ts(run_at).replace(tzinfo=None) - added).total_seconds() / 3600
        if hrs >= cfg["slow_max_hours"]:
            late = f"still downloading {hrs:.0f} h after it was grabbed (over your {cfg['slow_max_hours']:g} h)"
    left, base, dt, measured, kbps = slow_left(rs), strikes.get(rkey), 0, False, None

    def verdict(kbps):
        """why it is slow at kbps, or "": each rule asks what is left at that speed, so one nearly done is never slow"""
        hours = left / 1024 / kbps / 3600 if kbps > 0 else float("inf")
        if late and hours > cfg["slow_max_hours"]:
            return late
        if cfg.get("slow_min_kbps") and kbps < cfg["slow_min_kbps"] and hours > SLOW_NEARLY_DONE_HOURS:
            return f"{kbps:.0f} KB/s over {dt / 60:.0f} min (under your {cfg['slow_min_kbps']:g} KB/s)"
        return eta if eta and hours > cfg["slow_days"] * 24 else ""
    if paused or left is None:
        strikes.pop(rkey, None)
        base = None
    elif not isinstance(base, dict) or not all(_qb_num(base.get(k)) for k in ("left", "at", "seen")) or \
            left > base["left"] or run_at < base["at"] or run_at - base["seen"] > (gap or 2 * slow_window(cfg)):
        base = strikes[rkey] = {"left": left, "at": run_at, "seen": run_at}
    else:
        base["seen"], dt = run_at, run_at - base["at"]
        kbps = (base["left"] - left) / 1024 / dt if dt > 0 else None
        measured = dt >= slow_window(cfg)
    if measured:
        why = verdict(kbps)
        base.update(left=left, at=run_at, fine=not why, kbps=kbps)
        if why:
            return "slow", why, True, True
        s = strikes.get(skey)
        if cfg.get("slow_days") and parse_timeleft(rs[0].get("timeleft")) is None and isinstance(s, dict) and \
                s.get("count") and (kbps <= 0 or left / 1024 / kbps > cfg["slow_days"] * 86400):
            base["fine"] = None              # the arr gives no time left now, and its speed says it is no faster
            return "slow", str(s.get("why") or ""), False, False
        strikes.pop(skey, None)              # fast enough again: its strikes are gone
        return None, "", False, False
    s = strikes.get(skey)
    if isinstance(s, dict) and s.get("count"):
        now_kbps = (base or {}).get("kbps") if dt < SLOW_FRESH_MINUTES * 60 else kbps
        still = base is not None and base.get("fine") is False and _qb_num(now_kbps) and bool(verdict(now_kbps))
        return "slow", str(s.get("why") or late or eta or "slow at the last speed check"), False, still
    why = "" if base is not None and base.get("fine") else late or eta
    return ("slow", why, False, False) if why else (None, "", False, False)


def slow_paused(cfg, snap):
    """why the slow rule counts nothing for qBittorrent torrents now, or "": a speed cap makes every torrent slow"""
    if not cfg.get("slow_pause_on_limits"):
        return ""
    if snap.get("alt_speed"):
        return "slow rule paused: qBittorrent's alternate speed limits are on"
    sp, lim = snap.get("dl_speed"), snap.get("dl_limit")
    if isinstance(sp, (int, float)) and isinstance(lim, (int, float)) and lim > 0 and sp >= 0.8 * lim:
        return f"slow rule paused: qBittorrent downloads at {sp / 1024:.0f} of its {lim / 1024:.0f} KB/s limit"
    return ""


def download_percent(t, r):
    """how far along a download is, 0-100, from qBittorrent or the arr's size and size left; None if unknown"""
    if isinstance(t, dict) and isinstance(t.get("progress"), (int, float)):
        return t["progress"] * 100
    size, left = r.get("size"), r.get("sizeleft")
    if isinstance(size, (int, float)) and size > 0 and isinstance(left, (int, float)):
        return max(0.0, (size - left) / size * 100)
    return None


def _utc(s):
    if not s:
        return None
    try:
        return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


SEED_FIELDS = ("seedCriteria.seedRatio", "seedCriteria.seedTime", "seedCriteria.seasonPackSeedRatio",
               "seedCriteria.seasonPackSeedTime")
# a title that names its episode (S01E02, 1x02, 2026-01-31): not a season pack
_RX_ONE_EPISODE = re.compile(r"\bS\d{1,4}[ ._-]?E\d|\b\d{1,2}x\d{2,3}\b|\b(19|20)\d\d[ ._-]\d\d[ ._-]\d\d\b", re.I)


def _seed_targets(cli, names=None):
    """{indexer name: (seed ratio, seed minutes)} from the arr's own indexer settings, or None when they can't be
    read (then no finished torrent leaves the client on this run: its seed target is unknown, not absent). An indexer
    with Sonarr's own seed goal for season packs: (ratio, minutes, pack ratio, pack minutes) (seed_target_for).
    names: a set that gets every indexer's name, also of one without a goal"""
    out = {}
    try:
        ixs = get_list(cli, "/indexer")
    except Exception:
        return None
    if names is not None:
        names.update(ix.get("name") for ix in ixs)
    for ix in ixs:
        f = {x.get("name"): x.get("value") for x in ix.get("fields") or []
             if x.get("name") in SEED_FIELDS}
        v = tuple(f.get(k) for k in SEED_FIELDS)
        if any(x is not None for x in v):
            out[ix.get("name")] = v if any(x is not None for x in v[2:]) else v[:2]
    return out


def seed_target_for(target, title):
    """(ratio, minutes) one release needs, from a _seed_targets entry (None: no goal): for a season pack, or a title
    that doesn't say it is one episode, the larger of the indexer's normal and season-pack goals"""
    v = tuple(target or (None, None))
    if len(v) < 4 or _RX_ONE_EPISODE.search(str(title or "")):
        return v[0], v[1]
    return tuple(max((x for x in p if _qb_num(x)), default=None) for p in ((v[0], v[2]), (v[1], v[3])))


def seed_targets_once(cli):
    """a callable for torrent_keep_reason: reads the arr's seed targets on its first call and returns the same
    answer (None included) on every later one. Its .names: every indexer's name, by the same read"""
    box, names = [], set()

    def get():
        if not box:
            box.append(_seed_targets(cli, names))
        return box[0]
    get.names = names
    return get


def queue_grouped(r):
    """a Sonarr 5 /api/v5/queue record: one record per download with episodeIds[] / episodes[] / seasons[]. This tool
    reads Sonarr through /api/v3, which on v5 still answers one record per episode (ObsoleteQueueService) with ids
    its own DELETE accepts; a grouped record means something else answered, and its id is not one to delete by."""
    return isinstance(r, dict) and "episodeId" not in r and ("episodeIds" in r or "seasons" in r)


def queue_episodes(rs):
    """the episode dicts a download's queue records cover (v3: one per record; a grouped record: its list)"""
    out = []
    for x in rs:
        if queue_grouped(x):
            out += [e for e in x.get("episodes") or [] if isinstance(e, dict)]
        elif isinstance(x.get("episode"), dict):
            out.append(x["episode"])
    return out


def queue_episode_ids(rs):
    ids = set()
    for x in rs:
        if queue_grouped(x):
            ids |= {i for i in x.get("episodeIds") or [] if i is not None}
        elif x.get("episodeId") is not None:
            ids.add(x["episodeId"])
    return sorted(ids)


def queue_episode_count(rs):
    """how many episodes a download covers: one per v3 record, len(episodeIds) for a grouped one"""
    return sum(max(1, len(x.get("episodeIds") or [])) if queue_grouped(x) else 1 for x in rs)


def queue_unmatched(app, rs):
    """does the arr link this download to no title at all?"""
    r = rs[0]
    a, b = {"radarr": ("movieId", "movie"), "lidarr": ("artistId", "artist")}.get(app, ("seriesId", "series"))
    return r.get(a) in (None, 0) and not r.get(b)


def _unmatched(app, rs):
    """a download the arr matches to no title. The queue can't tell a title deleted from the arr from one it never
    matched (a renamed release, a manual download waiting for Import as): neither is ever removed automatically.
    Still downloading -> (None, "") (the arr matches it when it finishes); finished -> needs_you."""
    r = rs[0]
    st = str(r.get("status") or "").lower()
    tds = str(r.get("trackedDownloadState") or "").lower()
    if st != "completed" and tds not in ("importpending", "importblocked", "importfailed", "failedpending"):
        return None, ""
    what = {"radarr": "movie", "sonarr": "series", "lidarr": "artist"}.get(app, "title")
    return "needs_you", (f"Radarr/Sonarr matches it to no {what} (deleted from Radarr/Sonarr, or never matched): Import as..., "
                         "or remove it yourself; never removed automatically")


def _orphan_or_unmonitored(app, rs):
    if app == "lidarr":
        r = rs[0]
        if queue_unmatched(app, rs):
            return _unmatched(app, rs)
        if (r.get("album") or {}).get("monitored") is False:
            return "unmonitored", "the album is unmonitored"
        return None, ""
    return _orphan_or_unmonitored_video(app, rs)


def _orphan_or_unmonitored_video(app, rs):
    r = rs[0]
    if app == "radarr":
        if queue_unmatched(app, rs):
            return _unmatched(app, rs)
        if (r.get("movie") or {}).get("monitored") is False:
            return "unmonitored", "the movie is unmonitored"
        return None, ""
    if queue_unmatched(app, rs):
        return _unmatched(app, rs)
    eps = [x.get("episode") for x in rs]
    if any(queue_grouped(x) for x in rs):
        # every episode the download covers must be listed and unmonitored; a partial list says nothing
        eps = queue_episodes(rs)
        if len(eps) < queue_episode_count(rs):
            return None, ""
    if eps and all(isinstance(e, dict) and e.get("monitored") is False for e in eps):
        return "unmonitored", f"all {len(eps)} episode(s) it covers are unmonitored"
    return None, ""


# the Strikes tab's timeline (state/queue-strike-log.json): {"<library>:<download id>": {"seen": run time, "log":
# [[time, category, strike count], ...]}}, kept like the strikes themselves (a download gone or fine is forgotten)
QUEUE_STRIKE_LOG = "queue-strike-log.json"
STRIKE_LOG_MAX = 20            # strikes kept per download
STRIKE_LOG_SHOWN = 12          # of them, in the report's row


def strike_log_add(slog, key, at, cat, count):
    if slog is None:
        return
    e = slog.get(key)
    if not isinstance(e, dict) or not isinstance(e.get("log"), list):
        e = slog[key] = {"log": []}
    e["seen"] = at
    e["log"] = (e["log"] + [[round(float(at), 1), str(cat), int(count)]])[-STRIKE_LOG_MAX:]


def queue_list_room(ctx, k):
    """is there room for one more row in this list of the report? Past its 300 a download is only counted ("not_listed")"""
    if len(ctx.setdefault(k, [])) < 300:
        return True
    ctx["not_listed"] = ctx.get("not_listed", 0) + 1
    return False


QUEUE_LISTS = ("idle", "normal")      # downloads with nothing wrong: not downloading now (queued, paused), downloading
QUEUE_NORMAL_FACTS = ("state", "num_seeds", "progress", "client")
QUEUED_KEPT = 2000          # queue-clean.json's "queued" list: at most this many downloads, every library together


def client_freeze(snap):
    """why strikes about the client side don't count now (it can't be read, or isn't connected), or "" """
    if snap.get("configured"):
        if not snap.get("ok"):
            return f"{snap.get('label') or 'qBittorrent'} not readable ({snap.get('why') or 'unknown'})"
        if snap.get("connection_status") in ("firewalled", "disconnected"):
            return f"{snap.get('label') or 'qBittorrent'} is {snap['connection_status']}"
    return ""


def client_quiet(snap, cid):
    """1.2.3: why nothing tells that this torrent client reaches anyone now, or "" when something does: one of its
    torrents, seeding ones too, transfers or is connected to a peer. After an internet outage, a lost VPN or a paused
    session every torrent reads as stalled while the client still says "connected"."""
    seen = snap.setdefault("quiet", {})
    if cid not in seen:
        rows = list((snap.get("torrents") or {}).values()) + [c for cs in (snap.get("copies") or {}).values() for c in cs]
        alive = any(t.get("state") in ("downloading", "uploading") or
                    any(_qb_num(t.get(k)) and t[k] > 0 for k in ("dlspeed", "upspeed", "num_seeds", "num_leechs"))
                    for t in rows if tid(t) == cid)
        label = snap_label(snap, cid)
        seen[cid] = "" if alive else f"{label}'s session is paused" if qb_session_paused(snap, cid) else \
            f"no torrent in {label} has a peer or any speed now, so the internet or its VPN may be down"
    return seen[cid]


def qb_session_paused(snap, cid):
    """whether a qBittorrent says its whole session is paused (sync/maindata's session_state, 5.3 and newer)"""
    cl = _snap_client(snap, {"client_id": cid})          # another client's reader answers {}
    try:
        d = cl.get("sync/maindata") if cl is not None else None
    except (QbitError, PermissionError):
        return False
    st = d.get("server_state") if isinstance(d, dict) else None
    return isinstance(st, dict) and st.get("session_state") is True


def arr_quiet(rs, by_dl):
    """client_quiet for a download no torrent client here tells about (Usenet, or a client that isn't set up): "" when the
    arr gives a time left for any download of the same client, which it does only while that one moves"""
    name = rs[0].get("downloadClient") or ""
    if any((x[0].get("downloadClient") or "") == name and str(x[0].get("status") or "").lower() == "downloading" and
           re.search(r"[1-9]", str(x[0].get("timeleft") or "")) for x in by_dl.values()):
        return ""
    return f"nothing in {name or 'its download client'} is downloading now, so the internet may be down"


def plain_protocol_word(p):
    """1.2.10: a queue record's protocol for reading: "torrent" or "usenet" also where a newer Lidarr names it by its class
    ("TorrentDownloadProtocol"); any other word as it is. Never for what a removal does: that goes by the record's own word"""
    m = re.match(r"(torrent|usenet)downloadprotocol\Z", str(p or ""), re.I)
    return m.group(1).lower() if m else str(p or "").lower()


# 1.3.0 (opt-1019): a finished album whose tracks don't match the edition Lidarr expects. Which edition Lidarr knows has exactly
# these tracks? Only reads, and only these four addresses
LIDARR_EDITION_SAID = re.compile(r"album release not requested|has (missing|unmatched) tracks|tracks expected in this release", re.I)
LIDARR_EDITION_READS = re.compile(r"/album/[1-9]\d{0,9}|/track\?albumReleaseId=[1-9]\d{0,9}|/command/[1-9]\d{0,9}|"
                                  r"/manualimport\?downloadId=[A-Za-z0-9%._~-]{1,900}&filterExistingFiles=false&replaceExistingFiles=false")
LIDARR_EDITIONS_MAX = 25      # editions of the right number of tracks that are compared; more: none is suggested
LIDARR_NOT_COMPARED = "Its tracks don't match the edition Lidarr expects. Which edition fits could not be read"


def lidarr_read(cli, path):
    """one of LIDARR_EDITION_READS from a Lidarr"""
    if cli.app != "lidarr" or not LIDARR_EDITION_READS.fullmatch(path):
        die(f"not one of the reads of an album's editions: {path[:80]}")
    return cli.get(path)


def lidarr_edition_name(r):
    """"the 5-track edition (deluxe, CD, Japan)": what tells one edition of an album from another"""
    country = r.get("country") if isinstance(r.get("country"), list) else []
    what = [str(x)[:60] for x in (r.get("disambiguation"), r.get("format"), "/".join(map(str, country[:3])) + "/…" * (len(country) > 3)) if x]
    return f"the {r.get('trackCount')}-track edition" + (f" ({', '.join(what)})" if what else "")


def _seconds(v):
    """31000 (milliseconds) or "00:03:31.29" -> seconds, None when it says neither"""
    if _plain_int(v):
        return v / 1000
    m = re.match(r"(\d+):(\d\d):(\d\d(?:\.\d+)?)\Z", str(v or ""))
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def lidarr_tracks_match(items, tracks):
    """is each file exactly one track of this edition, in its place, and none left over? A file's tags give its disc, its number,
    its name and its length: the place must fit, then the name (or the length within 3 seconds), and never 10 seconds apart. More
    than half must have the name: lengths alone can be another album's"""
    place, discs, by_name = {}, collections.defaultdict(list), 0
    for t in tracks:
        discs[t.get("mediumNumber")].append(t)
    for d, ts in discs.items():
        for i, t in enumerate(sorted(ts, key=lambda t: t.get("absoluteTrackNumber") or 0), 1):
            place[(d, i)] = t
    word = lambda s: "".join(ch for ch in str(s or "").casefold() if ch.isalnum())  # noqa: E731
    for f in items:
        tags = f.get("audioTags") if isinstance(f.get("audioTags"), dict) else {}
        nums = tags.get("trackNumbers") if isinstance(tags.get("trackNumbers"), list) else []
        t = place.pop((tags.get("discNumber") or 1, nums[0]), None) if len(nums) == 1 else None
        if t is None:
            return False
        a, b = _seconds(tags.get("duration")), _seconds(t.get("duration"))
        apart = abs(a - b) if a and b else None
        named = bool(word(tags.get("title"))) and word(tags.get("title")) == word(t.get("title"))
        if apart is not None and apart > 10 or not named and (apart is None or apart > 3):
            return False
        by_name += named
    return not place and by_name * 2 > len(items)


def lidarr_edition_fit(cli, rec):
    """-> {"words", "fit", "now", "items", "album"}: which one edition of the album has exactly the tracks of this finished
    download. fit is None unless exactly one does, and it isn't the one Lidarr expects already"""
    out = {"words": "", "fit": None, "now": None, "items": [], "album": None}
    album = lidarr_read(cli, f"/album/{int(rec['albumId'])}")
    items = lidarr_read(cli, f"/manualimport?downloadId={urllib.parse.quote(str(rec['downloadId']), safe='')}"
                             "&filterExistingFiles=false&replaceExistingFiles=false")
    rs = [r for r in (album.get("releases") if isinstance(album, dict) else None) or [] if isinstance(r, dict) and _plain_int(r.get("id"))]
    items = [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []
    now_ = [r for r in rs if r.get("monitored") is True]
    if len(now_) != 1 or not items:
        return dict(out, words=LIDARR_NOT_COMPARED)
    out.update(now=now_[0], items=items, album=album)
    same = [r for r in rs if r.get("trackCount") == len(items)]
    wants = f"Lidarr expects {lidarr_edition_name(now_[0])}"
    if len(same) > LIDARR_EDITIONS_MAX:
        return dict(out, words=f"{len(same)} editions have {len(items)} tracks, too many to compare. {wants}")
    fits = []
    for r in same:
        ts = lidarr_read(cli, f"/track?albumReleaseId={r['id']}")
        if isinstance(ts, list) and lidarr_tracks_match(items, [t for t in ts if isinstance(t, dict)]):
            fits.append(r)
    if any(r["id"] == now_[0]["id"] for r in fits):
        return dict(out, words="")                       # the edition isn't what stops it
    if not fits:
        return dict(out, words=f"None of the {len(rs)} editions Lidarr knows has exactly these {len(items)} tracks. {wants}")
    if len(fits) > 1:
        return dict(out, words=f"{len(fits)} editions have exactly these {len(items)} tracks, so none is suggested: "
                               + "; ".join(lidarr_edition_name(r) for r in fits[:3]) + ("; …" if len(fits) > 3 else "") + f". {wants}")
    return dict(out, fit=fits[0], words=f"This is {lidarr_edition_name(fits[0])}. {wants}")


READ_ONLY_TORRENT = "a Lidarr torrent, only listed"


def read_only_torrent_row(model, n, app, dl, rs, cfg, told):
    """1.2.10: the row of a Lidarr torrent that is stalled, or None. The record names its protocol by its class, so no rule
    takes it for a torrent, or it is linked to no title (1.3.0), so none may take it. Nothing here may remove it: no
    strike, and act is never set. told: its torrent in the client, None when it isn't known there"""
    r = rs[0]
    if app != "lidarr" or plain_protocol_word(r.get("protocol")) != "torrent" or \
            str(r.get("protocol") or "").lower() == "torrent" and not queue_unmatched(app, rs):
        return None
    cat, detail = classify_download(model, app, [dict(r, protocol="torrent")], cfg)
    if cat != "stalled" or told is not None and told.get("state") not in QB_STALLED:
        return None
    title = " - ".join(x for x in ((r.get("artist") or {}).get("artistName"), (r.get("album") or {}).get("title")) if x)
    return {"instance": n, "queue_id": r["id"], "downloadId": dl, "title": title or "?", "release": r.get("title") or "",
            "protocol": str(r.get("protocol") or "").lower(), "indexer": r.get("indexer") or "",
            "client": r.get("downloadClient") or "", "category": cat, "detail": app_words(detail), "strikes": 0,
            "act": False, "waiting": "", "held": READ_ONLY_TORRENT, "listed_only": True, "strikes_need": 0, "hours_need": 0,
            "score": r.get("customFormatScore"), "movieId": None, "seriesId": None, "added": r.get("added"),
            "status": str(r.get("status") or "")[:40], "size": _qnum(r.get("size") or 0), "app": "lidarr",
            "artistId": r.get("artistId"), "albumId": r.get("albumId")}


def torrent_facts(snap, t):
    """what a row shows of its torrent in the client"""
    out = {k: t.get(k) for k in ("state", "availability", "num_seeds", "private", "category", "last_activity",
                                 "amount_left", "ratio", "seeding_time", "progress")}
    out["tracker"] = _tracker_host(t.get("tracker"))      # never its address: a private one's holds the passkey
    if snap.get("many_qbit") or tid(t) != "qbit":
        # several qBittorrents: which one it is in; another client by its own name (1.1.10)
        out["client"] = snap_label(snap, tid(t))
    return out


def leaving_title(model, n, cli, item, ctx):
    """1.3.0 (opt-1000): why queue cleaning leaves a download alone by its title's profile, or "": the library's
    delete_profiles names it (leaving_profile), or whether it does can't be told. The profiles are read once a run"""
    lib = model.inst(n) or {}
    if lib.get("mode") == "protect" or not lib.get("delete_profiles"):
        return ""
    names = ctx.setdefault("_profile_names", {})
    if n not in names:
        try:
            names[n] = {p.get("id"): p.get("name") for p in get_list(cli, "/qualityprofile")}
        except Exception:                            # an app that doesn't answer: nothing is known
            names[n] = {}
    name = names[n].get(item.get("qualityProfileId"))
    return leaving_profile(lib, name) if name else "its profile isn't known, and the library's delete_profiles may name it"


def queue_clean(model, n, cli, app, cfg, strikes, run_at, ctx=None):
    """-> rows [{instance, queue_id, downloadId, title, release, protocol, category, detail, strikes, act}].
    ctx (optional, from cmd_queue_clean): qBittorrent snapshot, content-verdict cache, /manualimport budget, grab
    loops, Prowlarr privacy; it also collects every download seen."""
    model = library_model(model, n)          # the library's own rank moves (rank-moves.json schema 2)
    ctx = ctx if ctx is not None else {}
    if app == "lidarr":
        q = queue_read(cli, app, "&includeArtist=true&includeAlbum=true")
    else:
        q = queue_read(cli, app, "&includeEpisode=true&includeSeries=true&includeMovie=true")
    cut = queue_truncated(q)
    if not cut:
        ctx.setdefault("read", set()).add(n)            # its whole queue was read: what isn't in it is gone
    if cut:
        # a season pack split across the cut would be judged on part of its records: report, remove nothing
        print(f"  {n}: the queue has {q.get('totalRecords')} records, more than this tool reads; nothing removed")
    by_dl = collections.defaultdict(list)       # every record of a season pack carries the whole download's size
    for r in q.get("records") or []:
        by_dl[r.get("downloadId") or r["id"]].append(r)
    seen = ctx.setdefault("seen", {})
    if app in ("radarr", "sonarr") and not cut:
        ctx.setdefault("queued_libs", []).append(n)     # its "queued" list below is the whole queue
    for dl, rs in by_dl.items():
        seen[str(dl).lower()] = {"instance": n, "protocol": (rs[0].get("protocol") or "").lower(),
                                 "client": rs[0].get("downloadClient") or "", "title": rs[0].get("title") or ""}
        if app in ("radarr", "sonarr") and len(ctx.setdefault("queued", [])) < QUEUED_KEPT:
            # every queued download by title and when it was added (ids only): the Undo page tells from it whether
            # an upgrade search run started something still downloading (Undo this search run…; reads only)
            eps = sorted({x.get("episodeId") for x in rs if _plain_int(x.get("episodeId"))})
            sns = {(x.get("episode") or {}).get("seasonNumber") for x in rs if isinstance(x.get("episode"), dict)}
            ctx["queued"].append({"instance": n, "downloadId": str(dl)[:120], "movieId": rs[0].get("movieId"),
                                  "seriesId": rs[0].get("seriesId"), "episodes": eps[:50],
                                  "season": next(iter(sns)) if len(sns) == 1 else None,
                                  "added": str(rs[0].get("added") or "")[:30] or None})
    if len(ctx.get("queued") or []) >= QUEUED_KEPT and n in (ctx.get("queued_libs") or []):
        ctx["queued_libs"].remove(n)                 # cut short: not the whole queue any more
    policy = {}
    if cfg["categories"].get("policy") and app != "lidarr":
        policy = {x["downloadId"]: x for x in queue_review(model, n, cli, app) if x["why"]}
    snap = ctx.get("snap") or {}
    qbt = snap.get("torrents") or {} if snap.get("ok") else {}
    freeze = client_freeze(snap)
    every = queue_every(model, run_at)
    away = strikes_unseen(strikes, n, run_at, every)

    def not_seen(key):
        """nothing can be told about this download now: neither the time since the last run nor until the next counts"""
        s = strikes.get(key)
        if isinstance(s, dict):
            if key not in away:
                strike_away(s, run_at)
            s["unread"] = True
    bm = ctx.get("block_msgs")
    if bm is not None:
        at = utc_from_ts(run_at).isoformat(timespec="seconds")
        for dl, rs in by_dl.items():
            m = queue_block_message(rs)
            if m:
                bm.setdefault(n, {})[str(dl).upper()] = {"msg": m, "at": at}
    loops = {}
    if ctx.get("loops_on") and app != "lidarr":
        try:
            early = []
            loops = grab_loops(cli, app, cfg.get("grab_loop_days", 7), queued=list(by_dl),
                               min_count=cfg.get("grab_loop_max", 3), ours=ctx.get("loop_ours"),
                               blocks={k: v.get("msg") for k, v in ((bm or {}).get(n) or {}).items()},
                               left=(ctx.get("left") or {}).get(n), gone=ctx.setdefault("gone", {}).setdefault(n, {}),
                               came=ctx.setdefault("came", {}).setdefault(n, {}), early=early)
            ctx.setdefault("early", []).extend(dict(x, instance=n) for x in early)
        except Exception as e:                       # a report: never a reason to skip the queue
            print(f"  {n}: grab loops not checked ({str(e)[:80]})")
        ctx.setdefault("loops", {})[n] = loops
    rules = ctx.get("content_rules") or CONTENT_RULES_DEFAULT
    content = ctx.setdefault("content", {})
    budget = ctx.setdefault("mi_budget", [cfg.get("manualimport_max", 10)])
    seed = seed_targets_once(cli)
    rows = []
    for dl, rs in by_dl.items():
        r = rs[0]
        proto = (r.get("protocol") or "").lower()
        if app != "lidarr" and str(r.get("status") or "").lower() in QUEUE_GRAB_STATES and \
                isinstance(r.get("id"), int) and len(ctx.setdefault("delayed", [])) < 300:
            # held by a delay profile (or pending): the page's Grab now. Report only; queue-clean never acts on it.
            item = r.get("series") or r.get("movie") or {}
            ctx["delayed"].append({"instance": n, "queue_id": r["id"], "title": item.get("title") or "?",
                                   "release": r.get("title") or "", "protocol": proto,
                                   "status": str(r.get("status") or "").lower(), "movieId": r.get("movieId"),
                                   "seriesId": r.get("seriesId"), "indexer": r.get("indexer") or "",
                                   "eta": r.get("estimatedCompletionTime")})
        t = qbt.get(str(dl).lower()) if proto == "torrent" else None
        # 1.2.10: the same for reading only, whatever word the arr uses. Every rule, strike and removal goes by t
        told = qbt.get(str(dl).lower()) if plain_protocol_word(proto) == "torrent" else None
        cat, detail = classify_download(model, app, rs, cfg)
        extra = {}
        ukey = f"{n}:{dl}:unpacking"
        waited = (run_at - (strikes.get(ukey) or {}).get("first", run_at)) / 3600
        unpack_over = waited >= float(cfg.get("unpack_wait_hours", 24))
        if unpack_over and ukey in strikes:
            # unpackerr: while Unpackerr still has work, the wait goes on (up to unpackerr.max_wait_hours)
            if "unpackerr" not in ctx:
                ctx["unpackerr"] = unpackerr_state(model)
                if ctx["unpackerr"]["configured"] and not ctx["unpackerr"]["ok"]:
                    print(f"  unpackerr not read ({ctx['unpackerr']['why'] or 'unknown'}): unpack_wait_hours alone")
            hold = unpackerr_hold(ctx["unpackerr"], waited)
            if hold:
                unpack_over = False
                extra["unpack_held"] = hold
        if ukey in strikes:
            strikes[ukey]["seen"] = run_at       # keeps when the wait began, so a wait that ran out stays over
        if cat == "unpacking":
            if unpack_over:
                # waited long enough: it is checked like any other download from now on (with its own strikes)
                cat, detail = classify_download(model, app, rs, cfg, unpack=False)
                extra["unpack_waited"] = f"waited {waited:.0f} h to be unpacked"
        # content blocker: what qBittorrent says is inside, before the arr ever sees it
        if t is not None and cfg.get("content_blocker", True) and cat != "malware" and t.get("has_metadata", True):
            h = t["hash"]
            files, look = [], cat == "early" and app == "sonarr"      # the verdict is kept, the names aren't: read each run
            if (h not in content or look) and _snap_client(snap, t) is not None:
                try:
                    files = _snap_client(snap, t).get("torrents/files", hash=h) or []
                    v = classify_files(files, rules, app)
                    if app == "lidarr" and v[0] != "malware":
                        v = (None, "", [])      # the junk rules look for video: every album would be "junk"
                    if files and h not in content:
                        content[h] = [v[0], v[1]]
                except QbitError:
                    pass
            v = content.get(h)
            if v and v[0] == "malware":
                cat, detail = "malware", v[1]
            elif v and v[0] == "junk":
                extra["junk_files"] = v[1]
            proof = early_files_proof(rs, files, rules) if look and cat == "early" else ""
            if proof:
                cat, detail = "fake", f"{detail}; {proof}"
        # structured import verdicts
        state = (r.get("trackedDownloadState") or "").lower()
        if state in ("importblocked", "importfailed", "importpending", "failedpending") and app != "lidarr" and \
                cat in ("not_upgrade", "needs_you", "failed_import", "will_resolve") and budget[0] > 0:
            budget[0] -= 1
            items = _safe_get(cli, f"/manualimport?downloadId={urllib.parse.quote(str(dl))}"
                                   "&filterExistingFiles=false", None)
            if isinstance(items, list):
                vc, vd, fs = import_verdict(items)
                if app in ("radarr", "sonarr") and force_import_candidates(items):
                    extra["force_import"] = True
                if vc == "failed_import" and "ArchiveFile" in vd and not _RX_UNPACK_FAILED.search(queue_said(r)):
                    if unpack_over:
                        extra["unpack_waited"] = f"waited {waited:.0f} h to be unpacked"
                    else:
                        vc, vd = "unpacking", "waiting to unpack: " + vd   # archives the unpacker hasn't reached yet
                if vc:
                    cat, detail = vc, vd
                    extra["structured"] = True
                gs = r.get("customFormatScore")
                if fs is not None:
                    extra["file_score"] = fs
                    if isinstance(gs, (int, float)) and fs < gs:
                        extra["score_gap"] = f"the file scores {fs}, the release scored {gs} when grabbed"
        if app == "lidarr" and cat == "needs_you" and state in ("importblocked", "importfailed", "importpending") and \
                LIDARR_EDITION_SAID.search(queue_messages(r)) and _plain_int(r.get("albumId")) and dl and budget[0] > 0:
            budget[0] -= 1
            try:
                ed = lidarr_edition_fit(cli, r)
            except (Abort, RuntimeError, OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
                ed = {"words": LIDARR_NOT_COMPARED, "fit": None}
            if ed["words"]:
                detail, extra["edition"] = ed["words"], bool(ed["fit"])
        # orphan / unmonitored / missing files (never blocklisted, never searched)
        if cat in (None, "stalled", "slow"):
            oc, od = _orphan_or_unmonitored(app, rs)
            if oc:
                cat, detail = oc, od
            elif (t and t.get("state") == "missingFiles") or re.search(r"files? missing|missing files",
                                                                       queue_messages(r), re.I):
                cat, detail = "missing_files", "the download client lost the files"
        # a stall counts only when qBittorrent agrees
        if t is not None and proto == "torrent":
            if cat == "stalled" and t.get("state") not in QB_STALLED:
                cat, detail = None, ""
            elif cat is None and t.get("state") in QB_STALLED and (r.get("status") or "").lower() not in (
                    "completed", "paused", "delay"):
                cat, detail = "stalled", f"{client_label(tid(t))}: {t['state']}"
        # queue rules: stuck fetching metadata, availability below 1
        low_note = ""
        if t is not None and proto == "torrent":
            qc_, qd_ = queue_torrent_rule(t, cat, cfg, r)
            if qc_ == "low_availability" and not cfg["categories"].get("low_availability"):
                low_note = qd_          # off: a note only; the other rules (policy) still decide the category
            elif qc_:
                cat, detail = qc_, qd_
        # the client stopped it with an error: no rule about its speed or its peers says anything about it
        broken = t is not None and t.get("state") == "error" and cat in (None,) + QUEUE_SPEED_CATEGORIES
        if broken:
            cat, detail, low_note = None, "", ""
        counts, still, capped = True, False, slow_paused(cfg, snap) if proto == "torrent" else ""
        # 1.2.3: strikes about a speed or about peers count only in a run that shows its client reaches someone
        quiet = "" if freeze else client_quiet(snap, tid(t)) if t is not None else arr_quiet(rs, by_dl)
        gkey = f"{n}:{dl}:give_up"
        idle_days = give_up_idle(cfg, strikes, gkey, t, rs, run_at, freeze or quiet, not_seen, away) if proto == "torrent" else None
        if not broken and cat in (None, "slow") and str(r.get("status") or "").lower() == "downloading":
            cat, detail, counts, still = slow_rule(cfg, strikes, f"{n}:{dl}", rs, run_at, eta=detail if cat else "",
                                                   gap=slow_gap(cfg, every), paused=bool(freeze or quiet or capped))
        elif cat in QUEUE_SPEED_CATEGORIES:
            # stuck for another reason now: no faster than before, so its slow strikes wait, uncounted
            if freeze or quiet or capped:
                strikes.pop(f"{n}:{dl}:rate", None)
                not_seen(f"{n}:{dl}:slow")
            for k in (f"{n}:{dl}:slow", f"{n}:{dl}:rate"):
                if isinstance(strikes.get(k), dict):
                    strikes[k]["seen"] = run_at
        if cat is None and dl in policy:
            cat, detail = "policy", "; ".join(policy[dl]["why"])
        if cat is None and broken:
            cat, detail = "client_error", kept_words(f"{snap_label(snap, tid(t))} stopped it with an error"
                                                     + (f": {queue_messages(r)}" if queue_messages(r) else ""))
            counts = False
        if cat is None and low_note:
            cat, detail, low_note = "low_availability", low_note, ""        # reported before anyone turns it on
        if app == "sonarr" and proto == "torrent" and cat != "malware":
            proof = early_queue_proof(cli, rs, t, run_at, ctx.setdefault("_early", {}).setdefault(n, {}))
            if proof:                       # 1.3.0: goes at once, before Sonarr imports it (a fake is in after 2 minutes)
                cat, detail, low_note = "fake", proof, ""
                extra.update(proven=True, no_research="the episode hasn't aired yet")
        if cat in QUEUE_NOT_UNMATCHED and queue_unmatched(app, rs):
            # 1.1.9: the client's state, the speed or a rule put it back in a category that removes: never for a download
            # that is linked to no title (nothing would be blocklisted or searched for it either)
            cat, detail = _unmatched(app, rs)
            low_note = ""
        if low_note:
            extra["low_availability"] = low_note
        if cat is None:
            row = read_only_torrent_row(model, n, app, dl, rs, cfg, told)
            if row:
                rows.append(dict(row, qb=torrent_facts(snap, told)) if told is not None else row)
            elif str(r.get("status") or "").lower() != "completed" and str(r.get("trackedDownloadState") or "").lower() in (
                    "", "downloading") and queue_list_room(ctx, QUEUE_LISTS[str(r.get("status") or "").lower() == "downloading"]):
                # the page's folded "Downloading normally": what the queue read already says. queue-clean never acts on
                # it; its queue id is for the page's own Remove… (1.2.8), and not there where this tool removes nothing
                qid = r.get("id") if isinstance(r.get("id"), int) and not any(queue_grouped(x) for x in rs) else None
                item = r.get("series") or r.get("movie") or {}
                size, left = _qnum(r.get("size")), _qnum(r.get("sizeleft"))
                # 1.3.0: one that is queued or paused has its own list ("idle"), so the page shows every download
                st = str(r.get("status") or "").lower()[:40]
                ctx[QUEUE_LISTS[st == "downloading"]].append({
                                      "instance": n, "title": item.get("title") or "?", "release": r.get("title") or "",
                                      "protocol": proto, "movieId": r.get("movieId"), "seriesId": r.get("seriesId"),
                                      "size": size, "left": left, "timeleft": str(r.get("timeleft") or "")[:20],
                                      "status": st, "queue_id": qid, "downloadId": dl, "added": str(r.get("added") or "")[:40],
                                      "qb": dict({k: v for k, v in torrent_facts(snap, told).items() if k in QUEUE_NORMAL_FACTS}
                                                 if told is not None else {}, private=(t or {}).get("private"))})
            continue
        detail = app_words(detail)          # the client's words can name the tracker's address
        item = r.get("series") or r.get("movie") or {}
        if app == "lidarr":
            ar, al = (r.get("artist") or {}).get("artistName"), (r.get("album") or {}).get("title")
            item = {"title": " - ".join(x for x in (ar, al) if x) or None}
        key = f"{n}:{dl}:{cat}"
        s = strikes.setdefault(key, {"first": run_at, "count": 0})
        held = ""
        if freeze and cat in QUEUE_FREEZE_CATEGORIES:
            held = f"strikes frozen: {freeze}"        # the client side may be the problem: count nothing
            not_seen(key)
        elif quiet and cat in QUEUE_SPEED_CATEGORIES:
            held = f"strikes frozen: {quiet}"         # not clear whether anything could download: count nothing
            not_seen(key)
        elif cat == "fake" and detail.endswith(LENGTH_UNKNOWN):
            held = "the app doesn't know how long it is, so nobody can tell whether it is too small: only reported"
            not_seen(key)
        elif cat == "slow" and capped:
            held = capped                             # everything is slow under a speed cap: count nothing
            not_seen(key)
        elif counts:
            left = rs[0].get("sizeleft")
            moved = s.get("left") is not None and left is not None and \
                (s["left"] - left) > (r.get("size") or 0) * cfg.get("min_progress_reset_pct", 0) / 100
            # it moved: like Cleanuparr's "reset strikes on progress". A slow download always moves a little: only a
            # move of min_progress_reset_pct counts there (slow_rule takes its strikes back when it is fast enough)
            if cfg.get("reset_on_progress") and (cat == "stalled" or cat == "slow" and cfg.get(
                    "min_progress_reset_pct")) and left is not None and \
                    s.get("left") is not None and left < s["left"] and moved:
                s.update(first=run_at, count=0)
            if cat == "slow":
                s["why"] = detail
                if not s["count"]:
                    s["first"] = run_at              # its hours start with its first strike
            s["left"] = left
            # one that stays in the queue has all its strikes: no more of them, check after check
            # a look (Check now) shows the strikes the runs gave, and gives none
            if not ctx.get("look") and not (s.get("stays") and s["count"] >= s["stays"]):
                s["count"] += 1
                strike_log_add(ctx.get("strike_log"), f"{n}:{dl}", run_at, cat, s["count"])
        s["seen"] = run_at
        enabled = cat not in ("needs_you", "will_resolve", "early") and cfg["categories"].get(cat, False)
        needs = QUEUE_CATEGORIES[cat][2] and not extra.get("proven")
        hours = (run_at - s["first"]) / 3600
        n_str = queue_strikes(cfg, cat)
        min_h = max(cfg["min_hours"], float(cfg.get(f"{cat}_hours") or 0))
        srule = queue_strike_rule(cfg, cat, t, proto, queue_upgrade_kind(app, rs)) if needs else None
        if srule:
            n_str = srule["strikes"]
            if srule["min_hours"] is not None:
                min_h = max(float(srule["min_hours"]), float(cfg.get(f"{cat}_hours") or 0))
        ripe = not needs or (s["count"] >= n_str and hours >= min_h)
        if ripe and cat == "slow" and not (counts or still):
            ripe = False                             # its speed isn't known now, or it is fast enough: measured first
            waiting = "" if not enabled else "measuring speed again"
        else:
            waiting = "" if ripe or not enabled else f"strike {s['count']}/{n_str}, {math.floor(hours)}/{min_h:g} h"      # never up: 5.6 of 6 h isn't 6
        idle_wait = None
        if cat == "stalled" and t and cfg.get("stall_min_days") and t.get("last_activity"):
            idle = (run_at - t["last_activity"]) / 86400
            if idle < cfg["stall_min_days"]:
                ripe = False
                idle_wait = (round(idle, 2), cfg["stall_min_days"])
                waiting = (waiting + "; " if waiting else "") + f"needs {cfg['stall_min_days']:g} days without " \
                                                                 f"activity (now {idle:.1f})"
        size = r.get("size") or 0
        if cat in ("stalled", "slow") and cfg.get("never_above_percent"):
            pct = download_percent(t, r)
            over = pct is not None and pct >= cfg["never_above_percent"]
            if over and cat == "stalled" and enabled and idle_days is not None:
                if held:
                    pass                             # something else holds it already: that is what its row says
                elif idle_days >= cfg["give_up_days"]:
                    over = False                     # the owner's give_up_days: goes like any other stalled one
                    extra["gave_up"] = {"days": cfg["give_up_days"], "left": strikes[gkey]["left"]}
                else:
                    extra["give_up_at"] = utc_from_ts(run_at + (cfg["give_up_days"] - idle_days) * 86400).isoformat(
                        timespec="seconds") + "Z"
            if over:
                held = held or f"{pct:.0f}% done, at or over your {cfg['never_above_percent']:g}% limit"
        if cat == "slow":
            pct = download_percent(t, r)
            held = held or ("how far along it is isn't known" if pct is None else
                            f"{pct:.0f}% done (left to finish)" if pct >= SLOW_NEARLY_DONE_PCT else "")
        if cat in ("stalled", "slow") and cfg.get("ignore_above_gb") and size > cfg["ignore_above_gb"] * 1e9:
            held = held or f"{size / 1e9:.0f} GB, over your {cfg['ignore_above_gb']:g} GB limit"
        if app == "sonarr" and any(queue_grouped(x) for x in rs):
            held = held or "a grouped (Sonarr 5 /api/v5) queue record: this tool removes through /api/v3 ids, so " \
                           "it is not removed"
        # 1.3.2: by told, so the owner's ignore rules also hold a torrent of a newer Lidarr, which names its protocol by its class
        if told is not None:
            held = held or queue_ignored(told, cfg)
        held = held or download_ignored(model.c, dl, told, r.get("downloadClient"))
        leaving = leaving_title(model, n, cli, item, ctx) if enabled and app in ("radarr", "sonarr") else ""
        if cat != "malware":                         # that one still goes, without a new search (below)
            held = held or leaving
        dc_name = str(r.get("downloadClient") or "").strip()
        if dc_name and dc_name.lower() in (cfg.get("ignore_clients") or []):
            held = held or f"ignored: download client {dc_name} (your queue rules)"
        if cut:
            held = held or f"the queue has {q.get('totalRecords')} records, more than this tool reads"
        if held:
            ripe = False
        row = {"instance": n, "queue_id": r["id"], "downloadId": dl, "title": item.get("title") or "?",
               "release": r.get("title") or "", "protocol": proto,
               "indexer": r.get("indexer") or "", "client": r.get("downloadClient") or "",
               "category": cat, "detail": detail, "strikes": s["count"], "act": bool(enabled and ripe),
               "waiting": "" if held else waiting, "score": r.get("customFormatScore"),
               "movieId": r.get("movieId"), "seriesId": r.get("seriesId"), "added": r.get("added"),
               "status": str(r.get("status") or "")[:40],
               # the download's size: the page tells a full film the arr took for a sample from a real one
               "size": _qnum(size)}
        if app == "lidarr":
            row.update(artistId=r.get("artistId"), albumId=r.get("albumId"), app="lidarr")
        if held:
            row["held"] = held
        elif idle_wait:
            row["idle_days"], row["idle_need"] = idle_wait     # stall_min_days still keeps it (the page says when)
        if srule:
            row["strike_rule"] = srule["name"]
        # the Strikes tab: each strike so far (newest last) and what removal needs (strikes and hours)
        lg = (ctx.get("strike_log") or {}).get(f"{n}:{dl}")
        if isinstance(lg, dict):
            lg["seen"] = run_at
            row["strike_log"] = [list(x) for x in (lg.get("log") or [])[-STRIKE_LOG_SHOWN:]]
        row.update(strikes_need=n_str if needs else 0, hours_need=min_h if needs else 0,
                   first_seen=utc_from_ts(s["first"]).isoformat(timespec="seconds") + "Z")
        if cat == "needs_you" and plain_protocol_word(proto) != "torrent" and (app in ("radarr", "sonarr") or extra.get("edition")):
            # the page offers Import… on a Usenet download only when its client has Remove Completed known off
            if "dcs" not in ctx.setdefault("_dc_cache", {}).setdefault(n, {}):
                ctx["_dc_cache"][n]["dcs"] = _safe_get(cli, "/downloadclient", None)
            dcs = ctx["_dc_cache"][n]["dcs"]
            dcn = str(r.get("downloadClient") or "")
            dc = next((d for d in dcs if isinstance(d, dict) and str(d.get("name") or "") == dcn), None) \
                if isinstance(dcs, list) and dcn else None
            if dc is not None and dc.get("removeCompletedDownloads") is False:
                row["remove_completed_off"] = True
        row.update(extra)
        g = _parse_ctx(r.get("title") or "").get("group")
        tr = tier_rank_of_group(model, g) if g else None
        if tr:
            row["tier"] = tr[0]
        if told is not None:
            row["qb"] = torrent_facts(snap, told)
        # keep in the client: private torrents, unknown privacy, and below the indexer's seed target
        if proto == "torrent":
            if row.get("held"):
                row.pop("gave_up", None)              # held by another rule: nothing is given up on
            clean = {"limit": GIVEN_UP_LIMIT if row.get("gave_up") else cfg.get("never_above_percent") or 0}
            why = torrent_keep_reason(row["indexer"], t, snap, ctx, seed, n, dc_name=row["client"], clean=clean)
            pct = download_percent(t, r)
            if not why and clean["limit"] and cat in QUEUE_SPEED_CATEGORIES and pct is not None and \
                    clean["limit"] <= pct < 100:
                why = f"{pct:.0f}% done, at or over your {clean['limit']:g}% limit"
            if not why and clean.get("exception"):
                row["exception"] = clean["exception"]        # asked again right before the removal (queue_still_goes)
                if clean["exception"] == "empty" and app == "sonarr" and none_aired(rs, run_at):
                    row["no_research"] = "no episode of it has aired yet"
            if row.get("gave_up") and (why or cfg.get("remove_from_client") is not True or
                                       row["indexer"] in (cfg.get("keep_in_client_indexers") or [])):
                # its torrent has to stay in the client: then it isn't given up on, and stays in the queue as before 1.3.0
                del row["gave_up"]
                row.update(act=False, waiting="", held=f"{pct:.0f}% done, at or over your {cfg['never_above_percent']:g}% limit")
            if why:
                row["keep_in_client"] = why
            s.pop("stays", None)
            if enabled and queue_stays_too(row, t, cfg, cli, ctx, queue_upgrade_kind(app, rs)):
                # queue_hold_staying holds it. stays_over: its strikes ran out, so the upgrade search doesn't wait for it
                row.update(stays=True, stays_over=row["act"])
                if row["act"]:
                    s["stays"] = s["count"]
        if leaving and not held:
            row["no_research"] = row.get("no_research") or leaving
        # stop re-searching a title that keeps failing
        lk = row_loop_key(app, rs)
        if lk and lk in loops and loops[lk]["failed"] >= cfg.get("grab_loop_max", 3):
            row["no_research"] = row.get("no_research") or \
                f"{loops[lk]['failed']} grabs without an import in {cfg.get('grab_loop_days', 7)} d"
        if cat == "slow":
            row["loop_ids"] = slow_loop_ids(app, rs)         # journaled with a removal: what the limit below counts
            why = slow_loop_reason(cli, app, rs, cfg, (ctx.get("slow_searched") or {}).get(n),
                                   ctx.get("slow_days") or SLOW_LOOP_DAYS)
            if why:
                row["no_research"] = row.get("no_research") or why
        rows.append(row)
    return rows


def slow_loop_ids(app, rs):
    """what a download is for: its movie's id, its episodes' or its albums'"""
    if app == "sonarr":
        return queue_episode_ids(rs)
    k = "albumId" if app == "lidarr" else "movieId"
    return sorted({x[k] for x in rs if _plain_int(x.get(k))})


def slow_loop_days(cfg, every=0):
    """how far back slow removals count toward grab_loop_max. grab_loop_days alone is too short: a release may take days
    to go, so three never fit in a week and every new one would be searched again, for ever. The longest a slow download
    may stay by these rules, twice over: slow_max_hours, the most hours and strikes any rule asks (a strike needs a whole
    slow_window_minutes and a run: every is the seconds between two), and a night of quiet hours"""
    rules = [r for r in cfg.get("strike_rules") or [] if not r["categories"] or "slow" in r["categories"]]
    strikes = max([queue_strikes(cfg, "slow")] + [r["strikes"] for r in rules])
    cycle = (cfg.get("slow_max_hours") or 0) + max([cfg.get("min_hours") or 0] + [r["min_hours"] or 0 for r in rules]) + \
        strikes * max((cfg.get("slow_window_minutes") or 0) / 60, every / 3600) + (24 if cfg.get("quiet_hours") else 0)
    return min(SLOW_LOOP_MOST, max(SLOW_LOOP_DAYS, cfg.get("grab_loop_days") or 0,
                                   math.ceil(2 * max(1, cfg.get("grab_loop_max") or 0) * cycle / 24)))


QUEUE_SLOW = "queue-slow.json"      # slow_searched's rows, kept past the journals' own days (service.retention)


def slow_searched(model, days):
    """{library: [[when, in UTC, [movie, episode or album ids], the grab]]}: the slow downloads queue cleaning removed in the
    last `days` days with a new search: its journals', and the ones queue-slow.json kept from journals since deleted. One
    that got no clear answer counts: it may have searched. A grab counts once, however often its removal was tried"""
    cut = utc_from_ts(time.time() - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    kept = read_json_quiet(state_path(model, QUEUE_SLOW))
    rows = [(str(n), *x) for n, xs in (kept.items() if isinstance(kept, dict) else ()) for x in (xs if isinstance(xs, list) else ())
            if isinstance(x, list) and len(x) == 3 and isinstance(x[0], str) and isinstance(x[2], str) and
            isinstance(x[1], list) and all(_plain_int(i) for i in x[1])]
    for r in queue_clean_removals(model, unclear=True):
        at = _local_iso_ts(r.get("at"))
        if r.get("category") == "slow" and r.get("searched") and at is not None:
            grab = f"{r['downloadId']} {r['added']}" if r.get("downloadId") and r.get("added") else ""
            rows.append((str(r.get("instance")), utc_from_ts(at).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         [i for i in r.get("loop_ids") or [] if _plain_int(i)], grab))
    last = {}
    for n, at, ids, grab in sorted(rows, key=lambda x: x[1]):
        if at >= cut:
            last[(n, grab or (at, tuple(ids)))] = [at, ids, grab]
    out = {}
    for (n, _k), x in last.items():
        out.setdefault(n, []).append(x)
    return out


def slow_loop_reason(cli, app, rs, cfg, past, days):
    """why removing this slow download starts no new search, or "": grab_loop_max slow ones were removed and searched
    again for the same movie, or for one same episode (a season pack and a single episode count together), with none
    imported since. past: slow_searched's own list for this library, of the last `days` days. Imports that can't be read
    count as none"""
    most, ids = max(1, cfg.get("grab_loop_max") or 0), slow_loop_ids(app, rs)

    def worst(came):
        return max((sum(1 for at, x, _grab in past or [] if i in x and at > came.get(i, "")) for i in ids), default=0)
    n = worst({})
    if n >= most and app in ("radarr", "sonarr"):
        came, item = {}, rs[0].get("movieId" if app == "radarr" else "seriesId")
        hist = _safe_get(cli, f"/history/movie?movieId={item}" if app == "radarr" else
                         f"/history/series?seriesId={item}", None)
        num = HISTORY_TYPES[app]["downloadFolderImported"]
        for r in hist if isinstance(hist, list) else []:
            if isinstance(r, dict) and r.get("eventType") in ("downloadFolderImported", num, str(num)):
                i = r.get("movieId" if app == "radarr" else "episodeId")
                came[i] = max(came.get(i, ""), str(r.get("date") or ""))
        n = worst(came)
    return f"{n} slow downloads removed without an import in {days:g} d" if n >= most else ""


def torrent_keep_reason(indexer, t, snap, ctx, seed_targets, instance=None, dc_name=None, clean=None):
    """why a torrent must stay in the download client ("" = it may go). Fails closed: it may go only when
    qBittorrent was read and says it is not private, Prowlarr was read and doesn't list its indexer as private, and
    a finished torrent has met the indexer's seed target, no other library's queue still has it (ctx["queue_owners"]
    from queue_id_owners: an HD and a 4K library can grab the same torrent), and its payload is known not to be
    shared with another torrent (cross-seeds: removal_shared_reason). seed_targets: a callable -> {indexer: (ratio,
    minutes)}. Any torrent client works (qbit_snapshot reads them all). Several qBittorrents: the torrent must be in
    the one the arr's download client (dc_name, the queue record's downloadClient) points at, else it stays
    (wrong_client_reason). clean: queue cleaning's own call ({"limit": never_above_percent}): the two exceptions of
    queue_clean_shared_reason, for no other caller; it gets "exception", which one let the torrent go."""
    lbl = snap.get("label") or "qBittorrent"
    if snap.get("configured") and not snap.get("ok"):
        return f"{lbl} not readable, so its private flag is unknown"
    if t is None:
        return (f"not found in {lbl}, so its private flag is unknown" if snap.get("configured") else
                "qBittorrent not configured, so its private flag is unknown")
    why = wrong_client_reason(snap, t, instance, dc_name)
    if why:
        return why
    if t.get("private") is True:
        return "private torrent"
    meta_only = metadata_only_torrent(t)
    if t.get("private") is not False and not meta_only:
        return "private flag unknown"
    if (ctx.get("private_indexers") or {}).get(indexer):
        return f"private indexer ({ctx['private_indexers'][indexer]} in Prowlarr)"
    if ctx.get("prowlarr_down") or "private_indexers" not in ctx:
        return "Prowlarr not readable, so the indexer's privacy is unknown"
    if not meta_only and known_progress(t) is None:
        return "its progress is unknown"            # so whether its seed target counts yet isn't either
    if (t.get("progress") or 0) >= 1:
        targets = seed_targets()
        if targets is None:
            return "Radarr/Sonarr's indexer settings not readable, so the seed target is unknown"
        names = getattr(seed_targets, "names", None)
        if indexer and names is not None and indexer not in names:
            # 1.2.11 (H3-2): the queue keeps the name the indexer had at the grab. Not the same as one without a goal
            return "Radarr/Sonarr has no indexer called that now (renamed, deleted, or pushed by another tool), so the seed " \
                   "target is unknown"
        sr, st = seed_target_for(targets.get(indexer), t.get("name"))
        if (sr and (t.get("ratio") or 0) < sr) or (st and (t.get("seeding_time") or 0) < st * 60):
            return "below the indexer's seed target"
    if meta_only:
        # no metadata yet: no files, nothing downloaded or seeded, so no cross-seed and no seed target to keep
        if t.get("also_in"):
            return "also in " + ", ".join(snap_label(snap, k) for k in t["also_in"])
        return other_queue_reason(ctx, t.get("hash"), instance)
    # clean only where it is given: no other caller can get the exceptions
    return (removal_shared_reason(t, snap) if clean is None else removal_shared_reason(t, snap, clean=clean)) or \
        other_queue_reason(ctx, t.get("hash"), instance)


def metadata_only_torrent(t):
    """True for a torrent still fetching its metadata (qBittorrent metaDL / forcedMetaDL, or has_metadata false)
    with nothing downloaded and no size known: it has no files yet, so its private flag being unknown (qBittorrent
    learns it from the metadata) keeps nothing safe. Owner-approved exception, 2026-12-21: such a torrent may be
    blocklisted and removed from the client. A private indexer (Prowlarr), another library's queue or another client
    holding it still keeps it"""
    if not isinstance(t, dict):
        return False
    state = str(t.get("state") or "")
    if state not in ("metaDL", "forcedMetaDL") and t.get("has_metadata") is not False:
        return False
    prog, size = t.get("progress"), t.get("size")
    for v in (prog, size):
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
            return False
    return (prog or 0) == 0 and (size or 0) <= 0


# a library's connect error when its appdata folder is gone or archived: said on Setup, Apps, To fix and by doctor
APPDATA_GONE_WORDS = ("its appdata folder is gone (deleted or archived): remove the library from the config "
                      "(Settings → Libraries → Remove a library)")


def con_method(model):
    con = model.c.get("connection") if isinstance(model.c.get("connection"), dict) else {}
    return con.get("method") or "static"


def _archived_folder(n):
    """True for a discovered appdata folder the owner set aside, named _archive..., archive-... or _old-... (the
    instance name is the path below appdata, '/' -> '_', e.g. "_archive-20250101_sonarr-1"). Its config.xml
    still names a port, often a live arr's, with a key that no longer works there."""
    return bool(re.match(r"(_archived?|archived?-|_old-)", str(n), re.I))


def _url_key(base):
    """scheme, host, port and URL base of an arr address, without the /api/vN part: two discovered config.xml files
    with the same key reach the same arr"""
    u = urllib.parse.urlsplit(re.sub(r"/api/v\d+/?$", "", str(base or "")))
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        port = None
    return (u.scheme.lower(), (u.hostname or "").lower(), port, u.path.rstrip("/").lower())


def _probe_status(base, key, n):
    """an arr's /system/status, read with a protected (read-only) client"""
    probe = Client(base, key, "?", n, True, retry_waits=[] if interactive() else PROBE_WAITS,
                   timeout=INTERACTIVE_PROBE_TIMEOUT if interactive() else 20)
    st = probe.get("/system/status") or {}
    return st if isinstance(st, dict) else {}


def _status_v3_or_v1(base, key, n):
    """(api base, status): API v3 (Radarr, Sonarr), else v1 (Readarr and forks such as Bookshelf, which answer
    appName "Readarr"). Raises when neither answers."""
    try:
        return base, _probe_status(base, key, n)
    except Exception as e:                      # noqa: BLE001
        v1 = re.sub(r"/api/v\d+$", "/api/v1", base)
        if v1 == base:
            raise
        try:
            return v1, _probe_status(v1, key, n)
        except Exception:                       # noqa: BLE001
            raise e from None


def every_arr_client(model, clients, why=None):
    """{name: (client, app, version)} for every Radarr, Sonarr and Readarr this tool can find (the configured ones
    and any discovery finds, reached read-only when the run didn't connect them) and Lidarr, or None when one of them
    can't be reached (fail closed: a library that can't be seen can't be ruled out). Reads only: Readarr's clients
    are protected and version_gate refuses its writes anyway; it is here because its download clients can remove
    torrents too. Discovered folders an owner archived (_archived_folder) are skipped unless the config names them,
    and of several discovered configs that reach the same address, one that answers stands for the rest (a stale
    copy of a live arr's config.xml answers 401 with its old key). why: a list that gets (its name, what is wrong)"""
    def unknown(n, what="it can't be reached"):
        if why is not None and n:
            why.append((n, what))
    allc = dict(clients or {})
    try:
        disc = discover(model)
    except (Exception, SystemExit):             # noqa: BLE001  discovery failed: nothing can be ruled out
        return None
    configured = {n for n, ic in (model.c.get("instances") or {}).items() if isinstance(ic, dict)}
    for n, ic in (model.c.get("instances") or {}).items():
        if isinstance(ic, dict) and ic.get("app") in ("radarr", "sonarr") and n not in allc and n not in disc:
            return unknown(n, "no address or key for it was found")
    taken = {_url_key(getattr(c[0], "base", None)) for c in allc.values() if getattr(c[0], "base", None)}
    groups = collections.defaultdict(list)
    for n, v in sorted(disc.items()):
        if n in allc or "prowlarr" in n.lower() or other_arr_app(n) in ("lidarr", "whisparr"):
            continue
        if n not in configured and _archived_folder(n):
            continue
        groups[_url_key(v[0])].append(n)
    for addr, names in sorted(groups.items(), key=lambda kv: kv[1]):
        names.sort(key=lambda x: (x not in configured, x))
        if addr in taken and not any(x in configured for x in names):
            continue                            # an arr this run already reached, under another folder's name
        got = None
        for n in names:
            try:
                base, st = _status_v3_or_v1(disc[n][0], disc[n][1], n)
            except Exception:                   # noqa: BLE001
                if n in configured:
                    return unknown(n)           # a configured library that can't be reached: unknown
                continue                        # a copy of the same address may still answer
            if got is None:
                got = (n, base, st)
        if got is None:
            return unknown(names[0])            # nothing at this address answered: unknown
        n, base, st = got
        app = str(st.get("appName") or "").lower() if isinstance(st, dict) else ""
        if not app:
            return unknown(n, "it didn't say which app it is")          # an empty answer: unknown too
        if app in ("radarr", "sonarr", "readarr"):   # protect=True: this client can't write
            allc[n] = (Client(base, disc[n][1], app, n, True), app, st.get("version"))
    if not any(c[1] == "lidarr" for c in allc.values()):
        missed = []
        try:
            allc.update(connect_lidarr(model, missed=missed, every=True))
        except (Exception, SystemExit):         # noqa: BLE001
            return None
        if missed:
            return unknown("Lidarr")
    return allc


QUEUE_FILL_S = 300                    # seconds after an app's start before its queue is believed
# why a queue doesn't count (queue_unsettled, or not read at all), as the pages say it
QUEUE_NOT_WHOLE = ("queue could not be read in full (the app is down, started less than 5 minutes ago or can't reach a "
                   "download client)")


def queue_unsettled(cli, now_ts=None):
    """1.2.1: why this app's queue may lack downloads it still waits for, or "". Radarr, Sonarr, Lidarr and Readarr keep
    the queue in memory: right after a start it is a correct, empty list, and while a download client doesn't answer
    that client's downloads are gone from it. One client of several down is only a warning there (their
    DownloadClientStatusCheck), so that one counts too; their other warnings (a sorting setting) don't.
    DownloadClientCheck's warning means that no client is turned on: an app without any client (a second Radarr that only
    holds a library) has no downloads to miss, one whose clients are all turned off may. Fails closed: no start time, one
    still to come, a /health or a list of clients that isn't a list"""
    st = cli.get("/system/status")
    at = _iso_ts(st.get("startTime")) if isinstance(st, dict) else None
    if at is None:
        return "it doesn't say when it started"
    if (now_ts or time.time()) - at < QUEUE_FILL_S:
        return "it started less than 5 minutes ago"
    health = cli.get("/health")
    if not isinstance(health, list):
        return "its health checks couldn't be read"
    if health_blockers(health, ("DownloadClient",)):
        return "its health check says that a download client doesn't work"
    warned = {h.get("source") for h in health if isinstance(h, dict) and h.get("type") not in ("ok", "notice")}
    if "DownloadClientStatusCheck" in warned:
        return "one of its download clients doesn't answer"
    if "DownloadClientCheck" in warned:
        got = cli.get("/downloadclient")
        if not isinstance(got, list):
            return "its list of download clients couldn't be read"
        if got:
            return "it has no download client turned on" if not any(
                isinstance(d, dict) and d.get("enable") for d in got) else "its download clients were just changed"
    return ""


def queue_unread(cli, app):
    """(its queue, "") when it can be believed, else (None, why): what every reader that decides on "nothing waits for
    this torrent" asks (queue_id_owners, arr_queue_ids)"""
    try:
        q = queue_read(cli, app)
        why = "it is longer than Optimizearr reads" if queue_truncated(q) else queue_unsettled(cli)
    except Exception:                           # noqa: BLE001
        return None, "it can't be reached, or its answer was no queue"
    return (None, why) if why else (q, "")


def queue_unread_words(why, who="an app"):
    """why (queue_id_owners' and arr_queue_ids' list): the first app whose queue doesn't count, and what is wrong"""
    return f"{why[0][0]}'s queue could not be read in full ({why[0][1]})" if why else f"{who}'s {QUEUE_NOT_WHOLE}"


def queue_owners_ctx(model, clients):
    """queue_id_owners for other_queue_reason: {"queue_owners", "queue_why"}"""
    why = []
    return {"queue_owners": queue_id_owners(model, clients, why=why), "queue_why": why}


def queue_id_owners(model, clients, why=None):
    """{lower-case download id: {library names whose queue has it}} across every library every_arr_client finds,
    or None when one of them can't be read in full or may not be complete (queue_unsettled; fail closed: a torrent
    another library still uses must never leave the client). Reads only. why: a list that gets (its name, what is wrong)"""
    allc = every_arr_client(model, clients, why=why)
    if allc is None:
        return None
    owners = collections.defaultdict(set)
    for n, (cli, app, _ver) in sorted(allc.items()):
        q, bad = queue_unread(cli, app)
        if q is None:
            if why is not None:
                why.append((n, bad))
            return None
        for r in q.get("records") or []:
            dl = str(r.get("downloadId") or "").lower()
            if dl:
                owners[dl].add(n)
    return dict(owners)


def other_queue_reason(ctx, h, instance):
    """"" when no other library's queue has this torrent; else why it stays in the client (fails closed)"""
    if ctx.get("queue_owners") is None:
        return f"{queue_unread_words(ctx.get('queue_why'), 'another library')}, so a second library using this torrent can't be ruled out"
    others = set(ctx["queue_owners"].get(str(h or "").lower(), ())) - {instance}
    if instance is None and len(others) < 2:
        others = set()                          # no library named: only a second queue counts
    if others:
        return f"also queued in {', '.join(sorted(others))}"
    return ""


IMPORTED_CATEGORY_FIELD = {"radarr": ("movieImportedCategory", "movieCategory"),
                           "sonarr": ("tvImportedCategory", "tvCategory")}


def post_import_categories(dcs, app):
    """the arr's /downloadclient list -> {client name: its post-import category (a set imported category that differs
    from the client's category), else False}. Radarr and Sonarr only; None when it can't be told (then a kept torrent
    is only forgotten by the queue, as before)."""
    names = IMPORTED_CATEGORY_FIELD.get(app)
    if not names or not isinstance(dcs, list):
        return None
    out = {}
    for d in dcs:
        if not isinstance(d, dict):
            continue
        f = {x.get("name"): x.get("value") for x in d.get("fields") or [] if isinstance(x, dict)}
        imp = f.get(names[0])
        out[str(d.get("name") or "")] = imp.strip() if isinstance(imp, str) and imp.strip() != "" and \
            imp != f.get(names[1]) else False
    return out


def change_category_on(model):
    """queue_clean.change_category (default off: a new category can make qBittorrent's Automatic Torrent Management
    move the files, breaking a cross-seed, and put the torrent under that category's share limits; no undo)"""
    return (model.c.get("queue_clean") or {}).get("change_category", False) is True


def category_move_block(t, snap, target):
    """"" when changing this kept torrent's category to `target` (its arr's post-import category) can't move its
    files; else why the plain removal (removeFromClient=false, no category change) goes instead. Fails closed: the
    client not read, the torrent not found, not a qBittorrent torrent, its payload shared or not known to be
    unshared (shared_payload_reason), its auto_tmm unknown, or auto_tmm on while the target category saves somewhere
    else than where it is now (qBittorrent would move it) or that can't be read."""
    if not isinstance(snap, dict) or not snap.get("ok"):
        return "the torrent client couldn't be read"
    if not isinstance(t, dict):
        return "the torrent isn't in the client"
    if (t.get("client_kind") or "qbit") != "qbit":
        return "not a qBittorrent torrent"
    why = shared_payload_reason(t, snap)
    if why:
        return why
    at = t.get("auto_tmm")
    if at is False:
        return ""
    if at is not True:
        return "its Automatic Torrent Management setting is unknown"
    qb = (snap.get("clients") or {}).get(tid(t))         # the qBittorrent server it is in (several: by its id)
    try:
        cats = qb_shape(qb.get("torrents/categories"), dict, "torrents/categories")
        c = cats.get(target)
        sp = str(c.get("savePath") or "") if isinstance(c, dict) else ""
        if not sp:                                  # qBittorrent: an empty one is <default save path>/<category>
            base = str((qb.preferences() or {}).get("save_path") or "")
            if not base:
                return "qBittorrent's default save path can't be read"
            sp = base.rstrip("/") + "/" + str(target)
    except (QbitError, PermissionError, AttributeError) as e:
        return f"qBittorrent's categories can't be read ({redact(str(e))[:60]})"
    here = str(t.get("save_path") or "")
    if not here:
        return "its save path is unknown"
    if os.path.normpath(sp) != os.path.normpath(here):
        return (f"Automatic Torrent Management is on and category {target!r} saves to {sp[:120]}, not where it is "
                f"({here[:120]}): its files would move")
    return ""


def deluge_rule_comes_back(cl, t, new):
    """1.2.10: "" unless taking this torrent off its Deluge label can stop, remove or move it. The Label plugin first undoes
    the old label: one with queue settings of its own (Apply per torrent queue settings) gives the torrent Deluge's general
    stop and remove at a ratio back, one with its own Move completed the general one, which then moves an unfinished
    torrent once it is done. new: the new label's options, already known to stop and move nothing; where it has its own,
    they win. Anything unread refuses"""
    label = str(t.get("category") or "")
    if not label:
        return ""
    o = cl.label_options(label)
    if not isinstance(o, dict):
        return f"Deluge's options for its label {label!r} now can't be read"
    done = t.get("progress")
    done = isinstance(done, (int, float)) and not isinstance(done, bool) and done >= 1
    ratio = new.get("apply_queue") is not True and o.get("apply_queue") is not False
    move = not done and new.get("apply_move_completed") is not True and o.get("apply_move_completed") is not False
    if not ratio and not move:
        return ""
    try:
        c = cl.call("core.get_config_values", ["stop_seed_at_ratio", "move_completed"])
    except (QbitError, PermissionError) as e:
        return f"Deluge's general settings can't be read ({redact(str(e))[:60]})"
    c = c if isinstance(c, dict) else {}
    if ratio and c.get("stop_seed_at_ratio") is not False:
        return (f"its label {label!r} has queue settings of its own: off that label, Deluge's general stop at a ratio would "
                "apply to it")
    if move and c.get("move_completed") is not False:
        return (f"it isn't finished, and its label {label!r} has a Move completed of its own: off that label, Deluge's "
                "general Move completed would move it once it is done")
    return ""


def label_move_block(t, snap, target, own_move=None):
    """Deluge and rTorrent (qbit-category and its Undo): "" when giving this torrent the label `target` can't move,
    stop or remove it; else why. Fails closed: the client or its labels not read, a label it doesn't have (never
    made), the payload shared or not known to be unshared (shared_payload_reason), a Deluge label that moves
    completed files or stops or removes at a ratio (its Label plugin options), anything unread. own_move: the
    journal row an Undo puts back; in rTorrent alone no torrent need have that row's label now (RTorrentLabelUndo)"""
    if not isinstance(snap, dict) or not snap.get("ok"):
        return "the torrent client couldn't be read"
    if not isinstance(t, dict):
        return "the torrent isn't in the client"
    kind = t.get("client_kind") or "qbit"
    if kind not in ("deluge", "rtorrent"):
        return "not a Deluge or rTorrent torrent"
    why = shared_payload_reason(t, snap)
    if why:
        return why
    cl = (snap.get("clients") or {}).get(tid(t))
    try:
        labels = cl.labels() if cl is not None else None
    except (QbitError, PermissionError, AttributeError):
        labels = None
    if labels is None:
        return f"{DL_CLIENT_LABELS[kind]}'s labels can't be read" + (" (is the Label plugin on?)" if kind == "deluge"
                                                                   else "")
    if target not in labels and not (own_move and cl.label_comes_back(own_move, target)):
        return f"{DL_CLIENT_LABELS[kind]} has no label {target!r} (this tool never makes one)"
    if kind == "deluge":
        o = cl.label_options(target)
        if not isinstance(o, dict):
            return f"Deluge's options for label {target!r} can't be read"
        if o.get("apply_move_completed") is not False and o.get("move_completed") is not False:
            return f"Deluge's label {target!r} moves completed files (Move completed): its files could move"
        if o.get("apply_queue") is not False and (o.get("stop_at_ratio") is not False or
                                                  o.get("remove_at_ratio") is not False):
            return f"Deluge's label {target!r} stops or removes torrents at a ratio"
        return deluge_rule_comes_back(cl, t, o)
    return ""


def torrent_label_ok(kind, label, raw=""):
    """whether a category (qBittorrent) or label (Deluge, rTorrent: as stored, raw) is one the kind's own write gate
    takes: qBittorrent's category pattern, Deluge's lower-case label, rTorrent's custom1 (the stored form, else the
    label URL-encoded as ruTorrent stores it, or as is)"""
    if kind == "qbit":
        return bool(_QB_CATEGORY.match(label)) and ".." not in label
    if kind == "deluge":
        return bool(_DE_LABEL.match(label))
    if kind == "rtorrent":
        return any(bool(x) and bool(_RT_LABEL.match(x)) for x in (raw, label, urllib.parse.quote(label)))
    return False


def torrent_category_block(t, snap, target, own_move=None):
    """qbit-category and its Undo, any client: qBittorrent's category_move_block, Deluge's and rTorrent's
    label_move_block, Transmission refused (no categories)"""
    kind = (t or {}).get("client_kind") or "qbit"
    if kind == "qbit":
        return category_move_block(t, snap, target)
    why = torrent_can(kind, "category")
    return why or label_move_block(t, snap, target, own_move=own_move)


def with_change_category(path, row, cats, snap=None):
    """a queue removal that keeps a torrent in the client -> the same removal with changeCategory=true when the row's
    download client has a post-import category (cats from post_import_categories) and category_move_block finds
    nothing against it (snap: the run's qbit_snapshot; None: never moved); any other path unchanged. Only a torrent
    the guards held (keep_in_client), never Usenet, never a removal that takes it out of the client. Why a move was
    skipped goes in row["category_kept"]."""
    target = (cats or {}).get(str(row.get("client") or row.get("downloadClient") or ""))
    if not (isinstance(target, str) and target and row.get("protocol") == "torrent" and row.get("keep_in_client")):
        return path
    new = re.sub(r"&changeCategory=false\Z", "&changeCategory=true", str(path))
    if not QUEUE_MOVE_CATEGORY_RX.match(new):
        return path
    t = ((snap or {}).get("torrents") or {}).get(str(row.get("downloadId") or "").lower()) if snap else None
    why = category_move_block(t, snap, target) if snap else "the torrent client wasn't read"
    if why:
        row["category_kept"] = f"category not changed: {why}"
        return path
    return new


def none_aired(rs, now_ts):
    """True when every episode of this download is known to air later: a search now mostly finds the next fake"""
    airs = [_utc((x.get("episode") or {}).get("airDateUtc")) for x in rs]
    return bool(airs) and all(a is not None and a > utc_from_ts(now_ts) for a in airs)


QUEUE_RECHECK_SECONDS = 300          # a run spends no more than this on queue_still_goes, one check over it at the most
QUEUE_LATER_WORDS = ("waits for the next run: checking the torrent folders again before each such removal has taken "
                     f"{QUEUE_RECHECK_SECONDS // 60} minutes in this one")
# the page's own removal (--only-ids): no run comes that removes the rest. The page shows 80 characters of a reason
QUEUE_LATER_BY_HAND = ("not reached. Press Check now, then remove the rest: checking the torrent folders again before each "
                       f"such removal has taken {QUEUE_RECHECK_SECONDS // 60} minutes")


def queue_still_goes(model, clients, r, cfg, ctx):
    """right before the removal of a torrent that goes by an exception (row["exception"]) or was given up on (row["gave_up"]):
    the client and the disk are read once more. "" when the whole check still says that it may go, and by the same
    exception, and one given up on is still stalled with no new byte; else why it stays"""
    try:
        snap = qbit_snapshot(model, clients)
    except Exception as e:                          # noqa: BLE001  anything at all: it stays
        return f"the check right before the removal failed ({redact(str(e))[:80]})"
    gave = r.get("gave_up")
    clean = {"limit": GIVEN_UP_LIMIT if gave else cfg.get("never_above_percent") or 0}
    t = (snap.get("torrents") or {}).get(str(r.get("downloadId") or "").lower())
    why = torrent_keep_reason(r["indexer"], t, snap, ctx, lambda: None, r["instance"], dc_name=r["client"], clean=clean)
    if gave and not why and (t.get("state") not in QB_STALLED or not _qb_num(t.get("amount_left", gave["left"])) or
                             t.get("amount_left", gave["left"]) < gave["left"]):
        return "it moved again right before the removal"
    return why or ("" if clean.get("exception") == r.get("exception") else "it changed right before the removal")


# ================================================================= Left behind in qBittorrent (1.3.0)
# The owner's yes of 2026-12-29 (docs/write-gates.md, "Stuck torrents queue cleaning left behind"), off until
# queue_clean.remove_left_behind is on. A stalled torrent queue cleaning took off a queue, and that had to stay in
# qBittorrent then: no run looked at it again. Now each run does. Once nothing keeps it there any more, and it is still
# stalled with all its strikes and hours again since, it goes with its data; then its release is marked failed in the app it
# came from, which blocklists it and searches again.
LEFT_LIB = "~left"              # its strikes' place in queue-strikes.json: no library's name starts with ~


def left_sent(model):
    """{hash: when} of the leftovers whose delete was sent and not clearly refused, by the journals: never sent again. A journal
    of the page that can't be opened stops it (OSError): what somebody took off by hand is in there"""
    out, d = {}, state_path(model, "journals")
    names = sorted(os.listdir(d))
    for f in names:
        if re.fullmatch(r"actions-\d{8}\.jsonl", f):
            open(os.path.join(d, f)).close()
    for f in (x for x in names if x.startswith("queue-clean-") and x.endswith(".jsonl")):
        with open(os.path.join(d, f), errors="replace") as fh:
            for line in fh:
                if '"torrents/delete"' not in line:
                    continue
                try:
                    e = json.loads(line)
                    h, at = str(e["body"]["hashes"]).lower(), _local_iso_ts(e.get("at"))
                except (ValueError, KeyError, TypeError):
                    continue
                if e.get("phase") == "error":
                    out.pop(h, None)
                elif at is not None:
                    out[h] = at
    return out


def left_strikes(cfg, t):
    """(strikes, hours) a leftover needs. What it was for isn't known any more, so of the rules for a new title, an upgrade
    and either the strictest counts"""
    need = []
    for kind in ("", "new", "upgrade"):
        rule = queue_strike_rule(cfg, "stalled", t, "torrent", kind)
        need.append((rule["strikes"], cfg["min_hours"] if rule["min_hours"] is None else rule["min_hours"]) if rule else
                    (queue_strikes(cfg, "stalled"), cfg["min_hours"]))
    return max(1, *(x[0] for x in need)), max(float(x[1]) for x in need)


def left_behind(model, clients, cfg, strikes, run_at, ctx):
    """-> the leftovers' rows: {"hash", "torrent", "off" (torrents_we_left's), "instance", "strikes", "strikes_need",
    "hours_need", "first_seen", "waiting", "held", "act", "exception"}. Only a torrent of a qBittorrent that is stalled now, that
    queue cleaning by itself (not a person, not by hand) took off as stalled, and that no queue has. Reads only"""
    snap = ctx.get("snap") or {}
    if not (cfg.get("remove_left_behind") is True and cfg.get("remove_from_client") is True and
            cfg.get("never_above_percent") and cfg["categories"].get("stalled") and snap.get("ok")):
        return []
    ctx["left_read"] = True                       # looked at whole: one that isn't in the rows below loses its strikes
    alone = {h: t for h, t in client_only(snap, ctx.get("seen") or {}).items()
             if t.get("state") == "stalledDL" and id_kind(tid(t)) == "qbit"}
    ours = {h: x for h, x in ((h, x) for h, x in torrents_we_left(model, alone).items())
            if x["by"] == "queue-clean" and x["left"] and x.get("category") == "stalled" and not x.get("by_hand")}
    if not ours:
        return []
    every, sent, rows = queue_every(model, run_at), left_sent(model), []
    away, freeze = strikes_unseen(strikes, LEFT_LIB, run_at, every), client_freeze(snap)
    for h, t in sorted(alone.items(), key=lambda x: (x[1].get("added_on") or 0, x[0])):
        off = ours.get(str(h).upper())
        if not off:
            continue
        n, left, quiet = str(off.get("instance")), t.get("amount_left"), freeze or client_quiet(snap, tid(t))
        key = f"{LEFT_LIB}:{tid(t)}:{h}"
        s = strikes.setdefault(key, {"first": run_at, "count": 0})
        if quiet or not _qb_num(left):
            if key not in away:
                strike_away(s, run_at)
            s["unread"] = True
        else:
            if cfg.get("reset_on_progress") and _qb_num(s.get("left")) and left < s["left"] and \
                    s["left"] - left > (t.get("size") or 0) * cfg.get("min_progress_reset_pct", 0) / 100:
                s.update(first=run_at, count=0)
            s["left"] = left
            if not ctx.get("look"):
                s["count"] += 1
        s["seen"] = run_at
        need, hours_need = left_strikes(cfg, t)
        hours = (run_at - s["first"]) / 3600
        waiting = "" if s["count"] >= need and hours >= hours_need else \
            f"strike {s['count']}/{need}, {math.floor(hours)}/{hours_need:g} h"
        if cfg.get("stall_min_days") and _qb_num(t.get("last_activity")) and \
                (run_at - t["last_activity"]) / 86400 < cfg["stall_min_days"]:
            waiting = (waiting + "; " if waiting else "") + f"needs {cfg['stall_min_days']:g} days without activity"
        clean = {}
        held = left_held(model, clients, cfg, ctx, snap, t, off, sent, clean) or (f"strikes frozen: {quiet}" if quiet else "")
        rows.append({"hash": h, "torrent": t, "off": off, "instance": n, "strikes": s["count"], "strikes_need": need,
                     "hours_need": hours_need, "first_seen": utc_from_ts(s["first"]).isoformat(timespec="seconds") + "Z",
                     "waiting": "" if held else waiting, "held": held, "act": not held and not waiting,
                     "exception": clean.get("exception"), "left": left})
    return rows


def left_held(model, clients, cfg, ctx, snap, t, off, sent, clean):
    """why this leftover stays in qBittorrent, or "" when nothing keeps it there any more. clean gets the exception it goes by"""
    n, h, pct = str(off.get("instance")), str(t.get("hash") or "").lower(), known_progress(t)
    lib, limit = clients.get(n), cfg["never_above_percent"]
    if h in sent and sent[h] >= float(t.get("added_on") or 0):
        return "its removal was sent before, and it isn't sent twice: look in qBittorrent"
    if not lib or lib[1] not in ("radarr", "sonarr"):
        return f"{n} wasn't read"
    if model.protected(n) and n not in (cfg.get("protected_libraries") or []):
        return f"{n} is a Read only library: report only"
    if ctx.get("queue_owners") is None:
        return f"{queue_unread_words(ctx.get('queue_why'), 'an app')}, so whether another queue has it can't be told"
    if set(clients) - set(ctx.get("read") or ()):
        return "not every queue was read whole, so whether one still has it can't be told"
    if ctx["queue_owners"].get(h):
        return f"queued in {', '.join(sorted(ctx['queue_owners'][h]))}"
    if t.get("state") != "stalledDL":
        return "it isn't stalled any more"
    if pct is None or not _qb_num(t.get("amount_left")) or t["amount_left"] <= 0:
        return "its progress is unknown"
    if pct * 100 >= limit:
        return f"{pct * 100:.0f}% done, at or over your {limit:g}% limit"
    if cfg.get("ignore_above_gb") and (t.get("size") or 0) > cfg["ignore_above_gb"] * 1e9:
        return f"{t['size'] / 1e9:.0f} GB, over your {cfg['ignore_above_gb']:g} GB limit"
    dc = str(off.get("client") or "").strip()
    if dc and dc.lower() in (cfg.get("ignore_clients") or []):
        return f"ignored: download client {dc} (your queue rules)"
    if not off.get("indexer") or off["indexer"] in (cfg.get("keep_in_client_indexers") or []):
        return "its indexer is on your keep list" if off.get("indexer") else "its indexer isn't known any more"
    if off.get("by_hand") is not False:
        return "it was taken off before version 1.3.0, which didn't note whether you had confirmed it yourself"
    clean["limit"] = limit
    why = queue_ignored(t, cfg) or download_ignored(model.c, h, t, off.get("client")) or \
        torrent_keep_reason(off["indexer"], t, snap, ctx, lambda: None, n, dc_name=off.get("client"), clean=clean)
    return why or ("" if clean.get("exception") in ("empty", "unfinished") else
                   "it isn't in qBittorrent's own folder for unfinished files, so it isn't one of these")


def left_still_goes(model, clients, r, cfg, ctx):
    """right before the delete: the client, the disk and every queue read once more. "" when it still goes, by the same
    exception and with no new byte"""
    try:
        snap = qbit_snapshot(model, clients)
        t, clean = (snap.get("torrents") or {}).get(r["hash"]), {}
        if not snap.get("ok") or t is None or tid(t) != tid(r["torrent"]):
            return "it can't be found in qBittorrent any more"
        why = client_freeze(snap) or client_quiet(snap, tid(t)) or left_held(
            model, clients, cfg, dict(ctx, **queue_owners_ctx(model, clients)), snap, t, r["off"], left_sent(model), clean)
    except Exception as e:                          # noqa: BLE001  anything at all: it stays
        return f"the check right before the removal failed ({redact(str(e))[:80]})"
    return why or ("" if clean["exception"] == r["exception"] and t["amount_left"] >= r["left"] else
                   "it changed right before the removal")


def left_grab(model, cli, app, n, cfg, ctx, off, now_ts):
    """(the history id of the grab this torrent came from, "") when its release may be marked failed, else (None, why not).
    The app then blocklists it and searches again at once, and can't be told not to: so nothing is marked where no search may
    start. Reads only"""
    if off.get("blocked"):
        return None, "it was blocklisted when it left the queue"
    if model.protected(n):
        return None, f"{n} is a Read only library"
    ik, dl = ("movieId", "seriesId")[app == "sonarr"], str(off.get("downloadId") or "")
    item = off.get(ik)
    if not _plain_int(item) or not dl:
        return None, "which title it was for isn't known"
    try:
        h = cli.get("/history?page=1&pageSize=500&sortKey=date&sortDirection=descending&downloadId=" + urllib.parse.quote(dl))
        recs = h["records"]
        if h["totalRecords"] > len(recs):
            return None, "its grab can't be told in the app's history"
        num = HISTORY_TYPES[app]
        kind = lambda r, k: str(r.get("eventType")) in (k, str(num[k]))  # noqa: E731
        recs = [r for r in recs if str(r.get("downloadId") or "").lower() == dl.lower()]
        grabs = [r for r in recs if kind(r, "grabbed")]
        if not grabs or any(r.get(ik) != item or not _plain_int(r.get("id")) for r in grabs):
            return None, "its grab can't be told in the app's history"
        if any(kind(r, "downloadFailed") or kind(r, "downloadFolderImported") for r in recs):
            return None, "the app's history says that it failed or was imported already"
        title = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{item}")
        if title.get("id") != item or title.get("monitored") is not True:
            return None, "its title isn't monitored"
        leaving, lkey = leaving_title(model, n, cli, title, ctx), str(item)
        if leaving:
            return None, leaving
        if app == "sonarr":
            ids = {r.get("episodeId") for r in grabs}
            eps = [e for e in get_list(cli, f"/episode?seriesId={item}") if e.get("id") in ids]
            if not all(_plain_int(i) for i in ids) or {e["id"] for e in eps} != ids:
                return None, "which episodes it was for isn't known"
            if not any(e.get("monitored") is True for e in eps):
                return None, "none of its episodes is monitored"
            if none_aired([{"episode": e} for e in eps], now_ts):
                return None, "no episode of it has aired yet"
            lkey = f"{item}:{','.join(str(x) for x in sorted(ids))}"
        loop = (ctx.get("loops") or {}).get(n, {}).get(lkey)
        if loop and loop["failed"] >= cfg.get("grab_loop_max", 3):
            return None, f"{loop['failed']} grabs without an import in {cfg.get('grab_loop_days', 7)} d"
        return max(grabs, key=lambda r: (str(r.get("date") or ""), r["id"]))["id"], ""
    except Exception as e:                          # noqa: BLE001  not read: nothing is marked
        return None, f"the app's history couldn't be read ({redact(str(e))[:80] or type(e).__name__})"


def left_send(model, clients, cfg, ctx, r, journal):
    """the delete of one leftover with its data, then its release's failed mark, each once and journaled first. Fills the row:
    "removed", "error", "unsure", "blocked", "not_blocked" (why)"""
    n, off, t = r["instance"], r["off"], r["torrent"]
    cli, app = clients[n][:2]
    grab, r["not_blocked"] = left_grab(model, cli, app, n, cfg, ctx, off, time.time())
    summ = dict(qbit_summary(t), do="left-behind", deleteFiles=True, instance=n, title=str(off.get("title") or "")[:200],
                why=f"left in qBittorrent on {off['at'][:10]}, stalled since")
    try:
        QbitWriter(_snap_client(ctx["snap"], t), journal, 1, left_ok=r["hash"]).write(
            "torrents/delete", {"hashes": r["hash"], "deleteFiles": "true"}, summ)
    except QbitUnsure as e:                         # done or not: never sent again (left_sent), and nothing is marked
        r.update(error=f"no answer ({redact(str(e))[:120]}): it may or may not have been removed", unsure=True, not_blocked="")
        return
    except (QbitError, PermissionError) as e:
        r.update(error=redact(str(e))[:200], not_blocked="")
        return
    r["removed"] = True
    if grab is None:
        return
    held = (cli.safe_actions, cli.retry_waits, cli.journal)
    try:
        cli.safe_actions, cli.retry_waits, cli.journal = True, [], journal
        cli.left_failed = {"path": f"/history/failed/{grab}"}
        cli.post(f"/history/failed/{grab}", None)
        r["blocked"] = True
    except (RuntimeError, OSError, http.client.HTTPException) as e:
        r["not_blocked"] = f"{app.capitalize()} didn't answer clearly: look at its Blocklist" if write_outcome(e) == "unknown" else \
            f"{app.capitalize()} refused it ({redact(str(e))[:120]})"
    finally:
        cli.left_failed = None
        cli.safe_actions, cli.retry_waits, cli.journal = held


def left_pass(model, clients, cfg, strikes, run_at, ctx, apply, journal, wanted, stopped, checked):
    """the leftovers of one run, after its queues. wanted: {library: removals its queue asked for}; both share max_removals and
    its safety stop. Its rows go to ctx["left_rows"], for the report"""
    try:
        rows = left_behind(model, clients, cfg, strikes, run_at, ctx)
    except (RuntimeError, OSError, http.client.HTTPException, AttributeError, KeyError, TypeError, ValueError) as e:
        ctx.pop("left_read", None)
        print(f"  left behind in qBittorrent: not checked ({redact(str(e))[:120]})")
        return
    quiet = cfg.get("quiet_hours") and in_quiet_hours(cfg["quiet_hours"])
    for n in sorted({r["instance"] for r in rows if r["act"]}):
        todo = [r for r in rows if r["act"] and r["instance"] == n]
        bad, total = "" if quiet else dl_unhealthy(clients[n][0]), len(todo) + wanted.get(n, 0)
        why = f"quiet hours ({cfg['quiet_hours']})" if quiet else f"download client unhealthy: {bad}" if bad else ""
        if not why and any(x.startswith(f"{n}: ") for x in stopped):
            why = "the safety stop held this run's removals"
        elif not why and total > cfg["max_removals"]:
            why = f"safety stop: {total} removals in this run (limit {cfg['max_removals']})"
            stopped.append(f"{n}: {total} downloads would go, {len(todo)} of them left behind in qBittorrent (limit "
                           f"{cfg['max_removals']})")
        for r in todo if why else ():
            r.update(act=False, held=why)
    unsure = False
    for r in rows:
        name = str(r["off"].get("title") or r["torrent"].get("name") or "?")
        print(f"  {'REMOVE' if r['act'] else 'WAIT  ' if r['waiting'] else 'HOLD  '} [left behind] {name}"
              + (f" ({r['waiting'] or r['held']})" if r["waiting"] or r["held"] else "") + f"\n         {str(r['torrent'].get('name'))[:100]}")
        if not (apply and r["act"]):
            continue
        if unsure or checked >= QUEUE_RECHECK_SECONDS:
            r.update(act=False, held="waits for the next run: qBittorrent didn't answer clearly" if unsure else QUEUE_LATER_WORDS)
            continue
        t0 = time.monotonic()
        why = left_still_goes(model, clients, r, cfg, ctx)
        checked += time.monotonic() - t0
        if why:
            r.update(act=False, held=why)
            print(f"  {name}: not removed: {why}")
            continue
        left_send(model, clients, cfg, ctx, r, journal)
        unsure = bool(r.get("unsure"))
        if r.get("removed"):
            strikes.pop(f"{LEFT_LIB}:{tid(r['torrent'])}:{r['hash']}", None)
        print(f"  {name}: " + ("removed with its data, " + ("blocklisted and searched again" if r.get("blocked") else
                               f"not blocklisted ({r['not_blocked']})") if r.get("removed") else r["error"]))
    ctx["left_rows"] = {r["hash"]: {k: v for k, v in r.items() if k not in ("hash", "torrent", "off", "exception", "left")} for r in rows}


def queue_delete_path(row, cfg, remove_failed=None):
    """remove_failed: {download client name: its "Remove Failed" setting} from /downloadclient.
    Blocklisting makes the arr mark the download failed, and with Remove Failed on the arr then deletes it from the
    client WITH its data, whatever removeFromClient says. So a download that must stay in the client (all Usenet, by
    the owner's rule; kept torrents) is only blocklisted when its client is known to have Remove Failed off. Anything
    that is not known to be a torrent (Usenet above all) is never blocklisted (AGENTS.md): a blocklisted download
    counts as failed, and Remove Failed can be turned back on at any time."""
    blocklist, search = queue_blocklists(row["category"], cfg), QUEUE_CATEGORIES[row["category"]][1]
    if row.get("no_research"):
        search = False
    # the owner's rule: Usenet downloads are never deleted from the download client (complete/incomplete stay)
    from_client = cfg.get("remove_from_client") is True and row["protocol"] == "torrent" and \
        row["indexer"] not in (cfg.get("keep_in_client_indexers") or []) and not row.get("keep_in_client")
    if blocklist and row.get("protocol") != "torrent":
        blocklist = False
        row["not_blocklisted"] = "a Usenet download is never blocklisted (it would count as failed)"
    elif blocklist and not from_client and (remove_failed or {}).get(row.get("client") or "", True) is not False:
        blocklist = False
        row["not_blocklisted"] = "kept in the download client, so not blocklisted (Radarr/Sonarr's Remove Failed " \
                                 "would delete it)"
    return (f"/queue/{row['queue_id']}?removeFromClient={str(from_client).lower()}&blocklist={str(blocklist).lower()}"
            f"&skipRedownload={str(not search).lower()}&changeCategory=false")


def queue_ends(r, cfg, remove_failed):
    """1.3.0: what a removal of this download would do, for the page: {"client": the torrent goes too, "block", "search"}"""
    if r.get("category") not in QUEUE_CATEGORIES:
        return None
    p = queue_delete_path(dict(r), cfg, remove_failed)
    block = "&blocklist=true" in p
    return {"client": "removeFromClient=true" in p, "block": block, "search": block and "&skipRedownload=false" in p}


def queue_preview_row(r):
    """one download the page's bulk confirm lists: what it is, why it goes, and what the removal does to it"""
    p = str(r.get("path") or "")
    q = dict(x.split("=", 1) for x in p.partition("?")[2].split("&") if "=" in x)
    return {"id": f"{queue_row_id(r)}|{queue_does(p)}", "instance": r.get("instance"),
            "title": no_addresses(str(r.get("title") or ""))[:200],
            # SABnzbd names a download it still fetches by its address, the indexer's key included
            "release": no_addresses(str(r.get("release") or ""))[:300], "category": r.get("category"),
            "detail": str(r.get("detail") or "")[:200], "protocol": r.get("protocol"),
            "indexer": str(r.get("indexer") or "")[:100], "from_client": q.get("removeFromClient") == "true",
            # Radarr/Sonarr search again only for a download they blocklist (marked failed)
            "blocklist": q.get("blocklist") == "true",
            "search": q.get("blocklist") == "true" and q.get("skipRedownload") == "false",
            "no_search": str(r.get("no_research") or "")[:200] or None,
            "kept": str(r.get("keep_in_client") or "")[:200] or None,
            "not_blocklisted": str(r.get("not_blocklisted") or "")[:200] or None}


def queue_sends_words(path):
    """what a removal's DELETE asks for besides leaving the queue, for the run's own list. Radarr/Sonarr search again
    only for a release they blocklist"""
    if "&blocklist=true" not in path:
        return "not blocklisted, no new search"
    return "blocklisted, " + ("searched again" if "&skipRedownload=false" in path else "no new search")


def no_addresses(v):
    """a report's value (JSON-able) as it may be shown or saved: each address in a text down to its host, and what stands under
    "tracker" the host alone. A report from before 1.2.6 holds a torrent's tracker address whole. Without redact: an id of
    32 signs is no key here"""
    if isinstance(v, str):
        return _announce_bare(_ADDRESS_REST_RX.sub(r"\1/[address hidden]", v) if ":" in v else v)
    if isinstance(v, dict):
        return {k: _tracker_host(x) if k == "tracker" and isinstance(x, str) else no_addresses(x) for k, x in v.items()}
    return [no_addresses(x) for x in v] if isinstance(v, list) else v


def dl_unhealthy(cli):
    """why removals pause on this library (its download client check is in error: import failures then aren't the
    release's fault), or None. A /health that can't be read pauses them too."""
    try:
        b = health_blockers(get_list(cli, "/health"), ("DownloadClient",))
    except Exception as e:
        return f"cannot read health ({str(e)[:80]})"
    return f"{b[0].get('source')}: {app_words(b[0].get('message') or '')[:100]}" if b else None


# the page's "Remove the N flagged downloads…" (docs/write-gates.md, "Queue removal: the page's bulk button"): a run
# limited to the downloads its danger confirm listed, by id. Each id is library|downloadId|category: the same download,
# flagged for the same reason. 1.2.8: and what the page said its removal does (queue_does), so that can't change either
QUEUE_BULK_MAX = 25
QUEUE_BULK_ID_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})\|([A-Za-z0-9_.:-]{1,120})\|([a-z_]{1,30})"
                              r"\|(files|queue|move)\|(none|block|search)\Z")


def queue_row_id(r):
    """one flagged download: library|downloadId|category (the confirm page's id has queue_does after it)"""
    return f"{r.get('instance')}|{r.get('downloadId')}|{r.get('category')}"


def queue_does(path):
    """what a removal's DELETE does, for the confirm page's id: files (it leaves the download client with its files), queue
    (it stays there) or move (it stays, and goes to its post-import category), then none, block (blocklisted) or search (blocklisted, and searched again)"""
    return ("files" if "removeFromClient=true" in path else "move" if "changeCategory=true" in path else "queue") + "|" + (
        "none" if "&blocklist=true" not in path else "search" if "&skipRedownload=false" in path else "block")


def queue_does_changed(said, does):
    """why a removal that would do something else than the confirm page said isn't sent"""
    was, would = said.split("|")[0], does.split("|")[0]
    if was != would:
        return "its files would go now, the page said they stay" if would == "files" else \
            "it would stay in the client now, the page said it goes" if was == "files" else \
            "it would go to its post-import category now, and didn't when the page was made" if would == "move" else \
            "it wouldn't go to its post-import category now, and did when the page was made"
    return "its blocklisting or new search isn't what the page said"


def queue_bulk_ids(args):
    """--only-ids for the page's bulk removal: None (a normal run), or {queue_row_id: queue_does}. Refused unless it is that exact
    shape: --apply, --understood (the confirm's tick box), --max equal to the number of ids, at most QUEUE_BULK_MAX,
    every id well formed and none twice."""
    raw = getattr(args, "only_ids", None)
    if raw is None:
        return None
    ids = [x for x in str(raw).split(",") if x]
    if not args.apply:
        die("--only-ids: only with --apply (the run without it is --preview)")
    if not getattr(args, "understood", False):
        die("--only-ids: tick the confirm page's box (--understood): nothing was removed")
    if not ids or len(ids) > QUEUE_BULK_MAX:
        die(f"--only-ids: 1 to {QUEUE_BULK_MAX} downloads, as the confirm page listed them: nothing was removed")
    if getattr(args, "max", None) != len(ids):
        die("--only-ids: --max must be the number of ids the confirm page listed: nothing was removed")
    if not all(QUEUE_BULK_ID_RX.match(x) for x in ids) or len({x.rsplit("|", 2)[0] for x in ids}) != len(ids):
        die("--only-ids: an id is not library|download id|category|files, queue or move|none, block or search, or is listed "
            "twice: nothing was removed")
    return {x.rsplit("|", 2)[0]: x.split("|", 3)[3] for x in ids}


# the last drift's result for one library -> why its "not an upgrade" removals are held (None: checked clean, not
# held for drift). The service passes these with --not-upgrade-libs; any library not listed keeps the general hold.
NOT_UPGRADE_LIB_WHY = {
    "clean": None,
    "edits": "the last Edits in Radarr or Sonarr check found formats edited in {lib}, so 'not an upgrade' can't be "
             "trusted there yet",
    "update": "this version of Optimizearr has changes to apply in {lib}, so 'not an upgrade' can't be trusted there "
              "until you apply them",
    "setup": "{lib} isn't set up yet, so its formats may be wrong: 'not an upgrade' can't be trusted there until you apply its plan",
    "move": "a movie in {lib} waits to move to its Lossless copy, or to leave it, so 'not an upgrade' can't be trusted there until you apply it",
    "keep": "a title in {lib} can't move to Keep, so 'not an upgrade' can't be trusted there until that is fixed (the plan says "
            "what to change)",
    "down": "the last Edits in Radarr or Sonarr check couldn't reach {lib}, so its formats weren't checked",
    "key": "the key for {lib} was refused in the last Edits in Radarr or Sonarr check, so its formats weren't checked",
}
NOT_UPGRADE_LIBS_MAX = 100
NOT_UPGRADE_LIB_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})=(clean|edits|setup|update|move|keep|down|key)\Z")


def not_upgrade_libs(args):
    """--not-upgrade-libs as {library: result}, or None when it isn't given. Refused (nothing is read or removed)
    unless it is that exact shape: only beside --hold-not-upgrade, LIB=RESULT items, comma separated, each library a
    valid name once, RESULT one of NOT_UPGRADE_LIB_WHY's, at most NOT_UPGRADE_LIBS_MAX. It only ever narrows the
    general hold to libraries drift didn't check clean: without --hold-not-upgrade nothing is held for drift."""
    raw = getattr(args, "not_upgrade_libs", None)
    if raw is None:
        return None
    if not (getattr(args, "hold_not_upgrade", "") or ""):
        die("--not-upgrade-libs: only with --hold-not-upgrade")
    items = str(raw).split(",")
    out = {}
    for x in items:
        m = NOT_UPGRADE_LIB_RX.match(x)
        if not m or ".." in m.group(1) or m.group(1) in out:
            die("--not-upgrade-libs: each item is library=clean|edits|update|move|down|key, every library once")
        out[m.group(1)] = m.group(2)
    if not out or len(out) > NOT_UPGRADE_LIBS_MAX:
        die(f"--not-upgrade-libs: 1 to {NOT_UPGRADE_LIBS_MAX} libraries")
    return out


VERIFY_LEFT_OUT = "the last config check left it out, so its live formats weren't checked (run a full config check)"


def verify_left_out(model):
    """1.2.10: the Managed libraries the config check that passed last didn't read (verify --only, --exclude or --app): it
    vouches for no other, as for the upgrade search. A file that doesn't say which it read vouches for none. A library
    that was empty then has words of its own; one this tool puts no formats in is never part of that check"""
    ver = read_json_quiet(state_path(model, "verified.json"))
    ver = ver if isinstance(ver, dict) else {}
    read = {str(x) for k in ("instances", "empty") for x in (ver.get(k) if isinstance(ver.get(k), (list, dict)) else ())}
    return {n for n, i in model.c["instances"].items() if i.get("mode") in ("tiered", "addon") and n not in read}


def not_upgrade_lib_hold(n, general, per_lib, verify_hold):
    """why library n's "not an upgrade" removals are held this run, or "": the drift hold for n (its own result when
    the service listed it, else the general REASON), then the verified-config hold, which covers every library"""
    drift = general or ""
    if drift and per_lib is not None and n in per_lib:
        w = NOT_UPGRADE_LIB_WHY[per_lib[n]]
        drift = w.format(lib=n) if w else ""
    return drift or verify_hold or ""


def queue_look_keep(prev, rep, missed, failed):
    """1.2.6, --look: the report with what the one before it (prev) said of the libraries that didn't answer now (missed),
    and "kept": {library: when it was read}. failed: one of them broke off while its queue was read, so which torrents
    only one side knows can't be told either: those lists stay as they were"""
    prev = no_addresses(prev) if isinstance(prev, dict) else {}
    lists = lambda d, k: [x for x in d.get(k) or [] if isinstance(x, dict)] if isinstance(d.get(k), list) else []  # noqa: E731
    was = prev.get("kept") if isinstance(prev.get("kept"), dict) else {}
    kept = {}
    for k in ("rows", "delayed", "normal", "idle", "queued", "grab_loops", "early_imports"):
        old = [x for x in lists(prev, k) if x.get("instance") in missed]
        rep[k] = [x for x in lists(rep, k) if x.get("instance") not in missed] + old
        kept.update({x["instance"]: str(was.get(x["instance"]) or prev.get("at") or "") for x in old})
    # one that broke off after its queue was read shows its old rows: read whole only if those were
    rep["queued_libs"] = [n for n in rep["queued_libs"] if n not in missed]
    for n in prev.get("queued_libs") or [] if isinstance(prev.get("queued_libs"), list) else []:
        if n in missed:
            rep["queued_libs"] = sorted(rep["queued_libs"] + [n])
    held = prev.get("not_upgrade_held") if isinstance(prev.get("not_upgrade_held"), dict) else {}
    rep["not_upgrade_held"] = dict({n: w for n, w in held.items() if n in missed}, **rep["not_upgrade_held"])
    stops = prev.get("safety_stop") if isinstance(prev.get("safety_stop"), list) else []
    rep["safety_stop"] = rep["safety_stop"] + [x for x in stops if str(x).split(": ", 1)[0] in missed]
    if failed:
        for k in ("qb_only", "arr_only"):
            rep[k] = lists(prev, k)
    else:
        # one that finished after it was taken off is told by its library's history: not read now, as it was
        old = {str(x.get("name")): x for x in lists(prev, "qb_only") if x.get("left_kind")}
        rep["qb_only"] = [old.get(str(x.get("name")), x) if x.get("left_kind") == "unread" and x.get("library") in missed
                          else x for x in lists(rep, "qb_only")]
    rep["kept"] = kept
    return rep


def cmd_queue_clean(model, args):
    """one run at a time (a CLI run beside the container's): two at once would each send the same removals, each
    count their own max_removals, and the last to write queue-strikes.json would lose the other's strikes. A run
    without --apply counts strikes too (so its list shows what would go when the strikes are reached).
    --preview: the same run, read-only, with nothing saved (no strikes, no report): the page's bulk confirm lists it.
    --look (1.2.6, Check now): reads every queue once and saves the report alone. It gives no strike and saves none, so
    the next run counts as if nobody had looked; under the same lock, so never beside a run"""
    if getattr(args, "preview", False):
        if args.apply or getattr(args, "look", False) or getattr(args, "only_ids", None) is not None:
            die("--preview only reads: not with --apply, --look or --only-ids")
        not_upgrade_libs(args)
        return _cmd_queue_clean(model, args)
    if getattr(args, "look", False) and (args.apply or getattr(args, "only_ids", None) is not None):
        die("--look only reads: not with --apply or --only-ids")
    if getattr(args, "only_ids", None) is None and (getattr(args, "max", None) is not None or
                                                    getattr(args, "understood", False)):
        die("--max and --understood belong to --only-ids (the page's bulk removal)")
    queue_bulk_ids(args)                     # refused here, before the lock and before any read
    not_upgrade_libs(args)
    with _run_lock(state_path(model, "queue-clean.lock")) as mine:
        if not mine:
            die("queue-clean is running now (another run holds its lock); try again when it has finished")
        return _cmd_queue_clean(model, args)


def row_loop_key(app, rs):
    r = rs[0]
    if app == "radarr":
        return f"{r.get('movieId')}" if r.get("movieId") is not None else None
    eps = queue_episode_ids(rs)
    return f"{r.get('seriesId')}:{','.join(str(x) for x in eps)}" if r.get("seriesId") is not None else None


def queue_block_message(rs):
    """the arr's first status message on a download's queue rows (why it waits or won't import), <= 200 chars, or
    "" """
    for r in rs or []:
        for sm in (r.get("statusMessages") or []) if isinstance(r, dict) else []:
            for m in (sm.get("messages") or []) if isinstance(sm, dict) else []:
                if isinstance(m, str) and m.strip():
                    return app_words(m.strip())[:200]
    return ""


def queue_messages_load(path, days, t_now=None):
    """queue-messages.json: {instance: {downloadId: {msg, at}}}, the arr's last queue status message per download,
    kept grab_loop_days and at most QUEUE_MESSAGES_MAX per library"""
    try:
        with open(path) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    return queue_messages_prune(d if isinstance(d, dict) else {}, days, t_now)


def _cmd_queue_clean(model, args):
    preview, look = bool(getattr(args, "preview", False)), bool(getattr(args, "look", False))
    # 1.3.0: early-fakes' look at new grabs: proven fakes alone, no strike, nothing saved but the journal of a removal
    grabs = bool(getattr(args, "grabs", False))
    only = queue_bulk_ids(args)
    if not grabs:
        banner(model, "queue-clean")
    cfg = queue_clean_settings(model)
    if grabs:
        cfg.update(lidarr=False, manualimport_max=0)
    clients = connect(model, args.only, queue_clean=True)
    missed, failed = [], []                          # Lidarrs that didn't answer; libraries whose own read broke off
    if cfg.get("lidarr", True):
        clients.update(connect_lidarr(model, args.only, missed))
    if look:
        need_an_answer(model, clients)
        for cli, *_ in clients.values():
            cli.write_block = "queue-clean --look only reads"
    sp = state_path(model, "queue-strikes.json")
    try:
        with open(sp) as fh:
            strikes = json.load(fh)
    except (OSError, ValueError):
        strikes = {}
    # another shape (a hand edit, a bad restore) counts as none, as the strike log below does
    strikes = {k: v for k, v in strikes.items() if isinstance(v, dict)} if isinstance(strikes, dict) else {}
    if preview or look or grabs:
        strikes = copy.deepcopy(strikes)     # counted as a run would, never saved
    slp = state_path(model, QUEUE_STRIKE_LOG)
    try:
        with open(slp) as fh:
            slog = json.load(fh)
        slog = slog if isinstance(slog, dict) else {}
    except (OSError, ValueError):
        slog = {}
    run_at = time.time()
    journal = None if preview or look else Journal(state_path(model, "journals", f"queue-clean-{now():%Y%m%d-%H%M%S}.jsonl"))
    out, removed, stopped, checked, later, wanted = [], 0, [], 0, 0, {}
    later_words = QUEUE_LATER_WORDS if only is None else QUEUE_LATER_BY_HAND
    # "not an upgrade" is the arr's verdict from its live formats. Unless verify passed on exactly this config,
    # data and tool (and the last drift was clean), those formats may be wrong and would blocklist good releases.
    # Malware, fake, stalled and failed downloads don't depend on the formats and are still removed.
    # The drift hold is per library (owner, 2026-12-19): --not-upgrade-libs lets through only a library the last
    # drift checked clean; verify's hold below still covers every library.
    drift_hold = getattr(args, "hold_not_upgrade", "") or ""
    per_lib = not_upgrade_libs(args)
    try:
        with open(state_path(model, "verified.json")) as fh:
            vh = json.load(fh) or {}
        vh, was_empty, to_move, to_leave, to_keep = (vh.get("desired_hash"), set(vh.get("empty") or ()), set(vh.get("to_lossless") or ()),
                                                     set(vh.get("from_lossless") or ()), set(vh.get("to_keep") or ()))
    except (OSError, ValueError, AttributeError, TypeError):
        vh, was_empty, to_move, to_leave, to_keep = None, set(), set(), set(), set()
    verify_hold = ("the live formats aren't verified for the current config (run verify)"
                   if vh != desired_hash(model) else
                   # 1.2.7: the check passes while a movie waits, and this hold covers every library, as it did before that
                   f"a movie in {', '.join(sorted(map(str, to_move)))} waits to move to its Lossless copy, so 'not an upgrade' is "
                   "held in every library until you apply it" if to_move else
                   # 1.3.1: and while one waits to leave it: the owner's yes is for the upgrade search alone
                   f"a movie in {', '.join(sorted(map(str, to_leave)))} waits to leave its Lossless copy, so 'not an upgrade' is "
                   "held in every library until you apply it" if to_leave else
                   # 1.2.8: so does a title whose move to Keep is held: a removal could have it searched where it is
                   f"a title in {', '.join(sorted(map(str, to_keep)))} can't move to Keep, so 'not an upgrade' is held in every "
                   "library until that is fixed (the plan says what to change)" if to_keep else "")
    nu_hold, left_out = drift_hold or verify_hold, verify_left_out(model)
    nu_held = {}                                     # library -> why its "not an upgrade" removals are held
    ctx = queue_clean_context(model, clients, cfg, run_at)
    ctx["strike_log"], ctx["clients"] = slog, clients
    if look:
        ctx.update(look=True, content_path=None, block_path=None)
    if grabs:
        ctx.update(look=True, loops_on=False)
    try:
        for n, (cli, app, ver) in clients.items():   # every library is reported; only allowed ones are cleaned
            try:
                rows = queue_hold_staying(queue_clean(model, n, cli, app, cfg, strikes, run_at, ctx))
            except (RuntimeError, urllib.error.URLError, http.client.HTTPException, OSError) as e:
                if not look:
                    raise
                print(f"  {n}: not read ({redact(str(e))[:120]}): its last rows stay")
                failed.append(n)
                continue
            lib_hold = not_upgrade_lib_hold(n, drift_hold, per_lib, verify_hold or (
                "it was empty at the last config check, so its release names weren't tested yet (run verify)"
                if n in was_empty else VERIFY_LEFT_OUT if n in left_out else ""))
            # kept by the newest hold alone (1.2.10): they count toward the safety stop as before it, or it would let the rest
            # of a run go that stopped. The older holds' never counted: they must not keep malware from going
            waiting = 0
            if lib_hold:
                nu_held[n] = lib_hold
                for r in rows:
                    if r["act"] and r["category"] == "not_upgrade":
                        r["act"], r["held"] = False, lib_hold
                        waiting += only is None and lib_hold == VERIFY_LEFT_OUT     # the page's confirmed list: as it was
            if only is None and not preview and cfg.get("quiet_hours") and in_quiet_hours(cfg["quiet_hours"]):
                for r in rows:                     # strikes still count; the owner's own Remove buttons still work
                    if r["act"]:
                        r["act"], r["held"] = False, f"quiet hours ({cfg['quiet_hours']})"
            if only is not None:
                # the page's bulk removal: only the downloads its confirm listed, each still flagged now for the
                # same reason (the id holds the category); everything else in this run is report only
                for r in rows:
                    if r["act"] and queue_row_id(r) not in only:
                        r["act"] = False
            if grabs:
                for r in rows:
                    r["act"] = r["act"] and r.get("proven") is True
            todo = [r for r in rows if r["act"]]
            wanted[n] = len(todo) + waiting
            note = ""
            if model.protected(n) and n not in (cfg.get("protected_libraries") or []):
                for r in rows:
                    r["report_only"] = True        # the page says so in place of when it would go
                note = " (protected library: report only)"
                todo = []
            elif todo and dl_unhealthy(cli):
                why = dl_unhealthy(cli)
                note = f" (download client unhealthy: {why}; report only)"
                for r in rows:
                    if r["act"]:
                        r["act"], r["held"] = False, f"download client unhealthy: {why}"
                todo = []
            elif todo and len(todo) + waiting > cfg["max_removals"]:
                stopped.append(f"{n}: {len(todo) + waiting} downloads would go"
                               f"{f', {waiting} of them held as not an upgrade' if waiting else ''} (limit {cfg['max_removals']})")
                note = f" (SAFETY STOP: more than {cfg['max_removals']}, nothing removed here)"
                todo = []
            if not todo:
                for r in rows:
                    r["act"] = False
            remove_failed, cats = {}, None
            if todo or any(r["waiting"] and r.get("keep_in_client") for r in rows):
                try:
                    dcs = cli.get("/downloadclient") or []
                    remove_failed = {c.get("name") or "": c.get("removeFailedDownloads") for c in dcs}
                    cats = post_import_categories(dcs, app) if cfg.get("change_category") else None
                except (RuntimeError, urllib.error.URLError, OSError, AttributeError):
                    remove_failed, cats = {}, None   # unknown: kept downloads are not blocklisted nor moved
            for r in rows:
                if r["act"] or r["waiting"]:
                    r["ends"] = queue_ends(r, cfg, remove_failed)
            print(f"\n===== {n}: {len(rows)} flagged, {len(todo)} to remove{note}")
            for r in rows:
                tag = "REMOVE" if r["act"] else "UNPACK" if r["category"] == "unpacking" else \
                    "HOLD  " if r["category"] == "needs_you" or r.get("held") else \
                    "WAIT  " if r["waiting"] else "SKIP  "
                print(f"  {tag} [{r['category']}] {r['title']}: {r['detail'][:110]}"
                      + (f" ({r['waiting']})" if r["waiting"] else "") + (f" (held: {r['held']})" if r.get("held") else "")
                      + (f" (kept in client: {r['keep_in_client']})" if r.get("keep_in_client") and r["act"] else "")
                      + (f" ({queue_sends_words(queue_delete_path(dict(r), cfg, remove_failed))})" if r["act"] else "")
                      + (f" (no new search: {r['no_research']})" if r.get("no_research") else "")
                      + f"\n         {r['release'][:100]}")
            for r in todo:
                if args.apply and (r.get("exception") or r.get("gave_up")):
                    if checked >= QUEUE_RECHECK_SECONDS:      # each check walks the torrent folders: the rest go next time
                        r.update(act=False, held=later_words)
                        later += 1
                        continue
                    t0 = time.monotonic()
                    why = queue_still_goes(model, clients, r, cfg, ctx)
                    checked += time.monotonic() - t0
                    if why:                          # something arrived since: the next run looks at it afresh
                        r.update(act=False, keep_in_client=why, held=f"it changed right before the removal ({why})")
                        print(f"  {r['title']}: not removed: {why}")
                        continue
                path = with_change_category(queue_delete_path(r, cfg, remove_failed), r, cats, ctx.get("snap"))
                if only is not None and queue_does(path) != only[queue_row_id(r)]:
                    r.update(act=False, held=queue_does_changed(only[queue_row_id(r)], queue_does(path)))
                    print(f"  {r['title']}: not removed: {r['held']}")
                    continue
                r["path"] = path
                r["by_hand"] = only is not None      # True: somebody confirmed it on the page
                if "changeCategory=true" in path:
                    r["moved_category"] = True
                elif r.get("category_kept"):
                    print(f"         {r['category_kept'][:200]}")
                if args.apply:
                    # attempt, then the outcome: a refused DELETE never stays in the journal as a removal
                    journal.write(n, "DELETE", path, None, old=no_addresses(r), phase="attempt")
                    try:
                        cli.queue_move_category = path if "changeCategory=true" in path else None
                        cli.delete(path)
                        r["removed"] = True
                        removed += 1
                        strikes.pop(f"{n}:{r['downloadId']}:{r['category']}", None)
                        journal.write(n, "DELETE", path, None, old=no_addresses(r), phase="ok")
                    except (RuntimeError, urllib.error.URLError, http.client.HTTPException, OSError) as e:
                        if write_outcome(e) == "error":
                            r["error"] = str(e)[:200]
                            journal.write(n, "DELETE", path, None, old=no_addresses(r), phase="error", error=r["error"])
                            print(f"  could not remove {r['title']}: {r['error']}")
                            continue
                        # no clear answer: the arr may or may not have removed it. Say so, and send nothing more here.
                        why = redact(str(e))[:120] if isinstance(e, RuntimeError) else type(e).__name__
                        r["error"] = f"no answer ({why}): it may or may not have been removed"
                        journal.write(n, "DELETE", path, None, old=no_addresses(r), phase="unknown",
                                      error=f"{type(e).__name__}: {e}"[:300])
                        print(f"  {r['title']}: {r['error']}; no more removals in {n} this run")
                        break
            out += rows
        if only is None and not preview and not grabs and not getattr(args, "only", None):
            left_pass(model, clients, cfg, strikes, run_at, ctx, bool(args.apply), journal, wanted, stopped, checked)
    except BaseException:
        # a library that couldn't be read, or a stop: keep every strike counted so far (unfiltered: the
        # libraries not reached this run keep theirs), so the next run doesn't start them over
        if not preview and not look and not grabs:
            for k, v in strikes.items():        # the time until a run reads them again is not time seen stuck
                if v.get("seen") != run_at and k.split(":", 1)[0] not in (ctx.get("read") or ()):
                    v["unread"] = True
            write_json_atomic(sp, strikes)
        raise
    if preview:
        rows = [queue_preview_row(r) for r in out if r["act"]]
        print(json.dumps({"ok": True, "preview": rows, "safety_stop": stopped, "not_upgrade_hold": nu_hold or None,
                          "not_upgrade_held": nu_held, "max": QUEUE_BULK_MAX,
                          "unread": libs_not_read(model, ["Lidarr" if x == "?" else x for x in missed]),
                          "cut": sorted(set(clients) - ctx.get("read", set()) - set(failed))}))     # longer than it reads
        return 0
    if grabs:
        return [r for r in out if r["act"]]
    if not look:
        # forget strikes for downloads that are gone or fine now
        off = cfg.get("remove_left_behind") is not True
        strikes = strikes_kept(strikes, run_at, set(ctx.get("read") or ()) | ({LEFT_LIB} if off or ctx.get("left_read") else set()))
        write_json_atomic(sp, strikes)
        if "slow_searched" in ctx:
            write_json_atomic(state_path(model, QUEUE_SLOW), ctx["slow_searched"])     # this run's own are in its journal
        slog = strikes_kept(slog, run_at, ctx.get("read") or ())
        write_json_atomic(slp, slog)
    last = read_json_quiet(state_path(model, "queue-clean.json"))
    extra = queue_clean_extras(model, ctx, args)
    report = dict({"at": now().isoformat(timespec="seconds"), "applied": bool(args.apply),
                   # do queue cleaning's own runs remove? A look and the page's own removal say what the last run said
                   "removes": bool(args.apply) if not look and only is None else
                   isinstance(last, dict) and last.get("removes") is True,
                   # without the malware list: the owner's own patterns are compiled in it
                   "settings": {k: v for k, v in cfg.items() if k != "malware_globs"},
                   "rows": no_addresses(out), "safety_stop": stopped, "later": later, "by_hand": only is not None,
                   "not_upgrade_hold": nu_hold,
                   "not_upgrade_held": nu_held}, **no_addresses(extra))
    if later:
        print(f"\n  {later} not removed in this run: {later_words}")
    if look:
        rp = state_path(model, "queue-clean.json")
        prev, unread = read_json_quiet(rp), {*model.c["instances"], *missed} - set(clients) | set(failed)
        if "?" in missed and isinstance(prev, dict):         # no Lidarr could be looked for: what isn't in the config stays
            unread |= {str(x.get("instance")) for x in prev.get("rows") or [] if isinstance(x, dict)} - set(clients)
        report = dict(queue_look_keep(prev, report, unread, failed), look=True)
        write_json_atomic(rp, report)
        print(json.dumps({"ok": True, "look": True, "kept": report["kept"]}))
        return 0
    write_json_atomic(state_path(model, "queue-clean.json"), report)
    acts = sum(1 for r in out if r["act"])
    for n, why in sorted(nu_held.items()):
        if any(r.get("held") == why and r.get("category") == "not_upgrade" and r.get("instance") == n for r in out):
            print(f"\n  'not an upgrade' downloads kept for now in {n}: {why}")
    if stopped:
        print("\nSAFETY STOP (nothing removed there): " + "; ".join(stopped))
    if only is not None:
        done = {queue_row_id(r) for r in out if r.get("removed")}
        errs = {queue_row_id(r): r["error"] for r in out if r.get("error") and queue_row_id(r) in only}
        now_rows = {f"{r.get('instance')}|{r.get('downloadId')}": r for r in out}
        skipped = []
        for i in sorted(set(only) - done - set(errs)):
            r = now_rows.get(i.rsplit("|", 1)[0])
            why = ("no longer in the queue" if r is None else
                   f"flagged as {r['category']} now, not {i.rsplit('|', 1)[1]}" if queue_row_id(r) != i else
                   f"held: {r['held']}" if r.get("held") else f"waiting: {r['waiting']}" if r.get("waiting") else
                   "not removable now (a guard held it)")
            skipped.append({"id": i, "title": str((r or {}).get("title") or "")[:200], "why": why})
            print(f"  SKIPPED {i}: {why}")
        print(f"\nQUEUE CLEAN (the page's {len(only)}): {len(done)} removed, {len(skipped)} skipped, {len(errs)} failed")
        print(json.dumps({"ok": True, "removed": sorted(done), "skipped": skipped,
                          "errors": [{"id": k, "error": v} for k, v in sorted(errs.items())],
                          "safety_stop": stopped}))
        return 1 if stopped else 0
    print(f"\nQUEUE CLEAN: {removed if args.apply else acts} download(s) "
          f"{'removed' if args.apply else 'would be removed (add --apply)'}, "
          f"{sum(1 for r in out if r['waiting'])} waiting on strikes, "
          f"{sum(1 for r in out if r['category'] == 'needs_you')} need you"
          + (f", {sum(1 for r in out if r['category'] == 'unpacking')} waiting to unpack"
             if any(r["category"] == "unpacking" for r in out) else ""))
    return 1 if stopped else 0


def removal_outcome(model, came, days):
    """what queue cleaning's removals of the last `days` days brought: {"days", "removed" (downloads), "searched" (those
    Radarr/Sonarr were asked to search again for), "brought" (of them, titles with a file imported since), "unknown"
    (of them, not told: their library wasn't read, or their grab is older)}. came: grab_loops' own, {library: {download
    id (upper): when its movie or its episodes were last imported, "" never}}. Counts only; reads the journals"""
    cut = (now() - datetime.timedelta(days=days)).isoformat(timespec="seconds")
    out = {"days": days, "removed": 0, "searched": 0, "brought": 0, "unknown": 0}
    for r in queue_clean_removals(model):
        if str(r.get("at") or "") < cut:
            continue
        out["removed"] += 1
        if not r.get("searched"):
            continue
        out["searched"] += 1
        at = _local_iso_ts(r.get("at"))
        got = (came.get(r.get("instance")) or {}).get(str(r.get("downloadId") or "").upper())
        if got is None or at is None:
            out["unknown"] += 1
        elif got > utc_from_ts(at).strftime("%Y-%m-%dT%H:%M:%SZ"):
            out["brought"] += 1
    return out


STRIKES_KEPT_DAYS = 7                  # a library that isn't read keeps its downloads' strikes this long


def strikes_kept(d, run_at, read):
    """the strikes (or the strike log) to save after a run: every download flagged in it, and those of a library whose
    queue this run didn't read whole (its app was down, --only left it out, a queue too long to read), for
    STRIKES_KEPT_DAYS. In a library that was read (read), one not flagged now is gone or fine: forgotten"""
    out = {}
    for k, v in d.items():
        seen = v.get("seen") if isinstance(v, dict) else None
        if seen == run_at:
            out[k] = v
        elif _qb_num(seen) and str(k).split(":", 1)[0] not in read and \
                0 <= run_at - seen <= STRIKES_KEPT_DAYS * 86400:
            out[k] = dict(v, unread=True)
    return out


def queue_clean_context(model, clients, cfg, run_at):
    """what queue-clean reads once per run besides the queues: qBittorrent, the content-verdict cache, Prowlarr's
    indexer privacy"""
    ctx = {"content_rules": content_rules(model), "loops_on": True,
           "mi_budget": [cfg.get("manualimport_max", 10)]}
    snap = qbit_snapshot(model, clients)
    ctx["snap"] = snap
    if snap["configured"]:
        print(f"{snap.get('label') or 'qBittorrent'} {snap.get('version') or ''}: " + (f"{len(snap['torrents'])} torrents, "
                                                              f"{snap.get('connection_status')}" if snap["ok"] else
                                                              f"NOT READ ({snap['why']}): stall strikes frozen, "
                                                              "torrents kept in the client"))
    days = cfg.get("grab_loop_days", 7)
    ctx["block_path"] = state_path(model, "queue-messages.json")
    ctx["block_msgs"] = queue_messages_load(ctx["block_path"], days, run_at)
    ctx["block_days"] = days
    ctx["loop_ours"] = loop_our_removals(model, days)
    if cfg["categories"].get("slow") and cfg.get("slow_blocklist"):
        ctx["slow_days"] = slow_loop_days(cfg, queue_every(model, run_at))
        ctx["slow_searched"] = slow_searched(model, ctx["slow_days"])
    ctx["left"], ctx["gone"] = queue_gone_load(read_json_quiet(state_path(model, "queue-clean.json")), days, run_at)
    cp = state_path(model, "content-verdicts.json")
    try:
        with open(cp) as fh:
            ctx["content"] = json.load(fh)
    except (OSError, ValueError):
        ctx["content"] = {}
    ctx["content"] = ctx["content"] if isinstance(ctx["content"], dict) else {}
    # a malware verdict lasts only as long as the rules that made it: with other rules its files are read again. A
    # clean one stays (a pattern added later doesn't reach back to a torrent already checked)
    ctx["content_fp"] = content_rules_print(ctx["content_rules"])
    if ctx["content"].pop("_rules", None) != ctx["content_fp"]:
        ctx["content"] = {h: v for h, v in ctx["content"].items() if not (isinstance(v, list) and v[:1] == ["malware"])}
    if snap.get("ok"):
        ctx["content"] = {h: v for h, v in ctx["content"].items() if h in snap["torrents"]}
    ctx["content_path"] = cp
    if cfg.get("remove_from_client"):
        ctx.update(prowlarr_privacy(model))
        ctx.update(queue_owners_ctx(model, clients))
    return ctx


REMOVED_TOGETHER_MIN = 5               # this many gone between two checks: one clear-out, not one at a time


def queue_gone_load(prev, days, t_now):
    """1.1.3 (APPS-5): from the last queue report: ({library: downloads then in its queue}, {library: {downloadId:
    when a check first missed it}}, the last `days` days). A queue the last run didn't read whole says nothing. A
    release that only waits (a delay profile) has no download id and stands under its queue record's number: it was
    never a download, so it can't be one that left"""
    waits = lambda x: re.fullmatch(r"\d{1,12}", str(x)) is not None  # noqa: E731
    prev = prev if isinstance(prev, dict) else {}
    libs = {str(n) for n in prev.get("queued_libs") or []} if isinstance(prev.get("queued_libs"), list) else set()
    left = {n: set() for n in libs}
    for x in prev.get("queued") or [] if isinstance(prev.get("queued"), list) else []:
        if isinstance(x, dict) and x.get("instance") in left and x.get("downloadId") and \
                not waits(x["downloadId"]):
            left[x["instance"]].add(str(x["downloadId"]).upper())
    cut = utc_from_ts(t_now - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    gone = prev.get("gone") if isinstance(prev.get("gone"), dict) else {}
    return left, {str(n): {str(k): v for k, v in m.items() if isinstance(v, str) and v >= cut and not waits(k)}
                  for n, m in gone.items() if isinstance(m, dict)}


def prowlarr_privacy(model):
    """{"private_indexers": {arr indexer name: privacy}} from Prowlarr, or {"prowlarr_down": True} when Prowlarr
    can't be found or read (then no torrent leaves the client: its indexer's privacy is unknown)"""
    try:
        pcli, _ = prowlarr_client(model, discover(model))
    except (Abort, Exception):
        pcli = None
    if pcli is None:
        return {"prowlarr_down": True}
    try:
        ixs = pcli.get("/indexer")
        if not isinstance(ixs, list):
            raise ValueError("/indexer did not return a list")
        return {"private_indexers": {f"{ix.get('name')} (Prowlarr)": ix.get("privacy") for ix in ixs
                                     if ix.get("privacy") in ("private", "semiPrivate")}}
    except Exception:
        return {"prowlarr_down": True}


def arr_categories(snap):
    """the categories Radarr's and Sonarr's own download clients use"""
    return {d["category"] for d in (snap.get("arr_clients") or {}).values() if d.get("category")}


def client_only(snap, seen):
    """{hash: row}: the unfinished torrents in one of the apps' categories that no queue read in this run has (seen)"""
    cats = arr_categories(snap)
    return {h: t for h, t in snap["torrents"].items()
            if t.get("category") in cats and (known_progress(t) or 0) < 1 and h not in seen}


LEFT_VIDEO_READS = 20


def wanted_video(files, rules):
    """does the torrent have a video its client is to download, that is no sample?"""
    video = tuple("." + x.lower() for x in rules["video"])
    return any(isinstance(f, dict) and str(f.get("name") or "").lower().endswith(video) and f.get("priority") != 0 and
               not re.search(r"\bsample\b", str(f["name"]).rsplit("/", 1)[-1], re.I) for f in files or [])


def left_videos(model, snap, rows, torrents):
    """1.3.0: marks ("video") the torrents taken off as malware or a fake that still download a video: they aren't listed
    under Fakes. rows: the report's own, each with its torrent's "hash". Reads their file lists only"""
    rules, asked = content_rules(model), 0
    for x in rows:
        t = torrents.get(str(x.get("hash") or "")) or {}
        if (x.get("took_off") or {}).get("category") not in ("malware", "fake") or asked >= LEFT_VIDEO_READS:
            continue
        asked += 1
        try:
            x["video"] = wanted_video(_snap_client(snap, t).get("torrents/files", hash=t.get("hash")), rules)
        except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
            pass                                          # not read: listed as before


def queue_clean_extras(model, ctx, args):
    """report sections beside the rows: the client side, torrents only one side knows, tracker errors, grab loops"""
    snap = ctx.get("snap") or {}
    if ctx.get("content_path"):
        write_json_atomic(ctx["content_path"], dict(ctx.get("content") or {}, _rules=ctx.get("content_fp")))
    if ctx.get("block_path"):
        write_json_atomic(ctx["block_path"], queue_messages_prune(ctx.get("block_msgs") or {},
                                                                  ctx.get("block_days", 7)))
    out = {"qbit": {k: snap.get(k) for k in ("configured", "ok", "why", "version", "connection_status")},
           "delayed": ctx.get("delayed") or [], "normal": ctx.get("normal") or [], "idle": ctx.get("idle") or [],
           "not_listed": ctx.get("not_listed") or 0, "queued": ctx.get("queued") or [], "queued_libs": sorted(set(ctx.get("queued_libs") or []))}
    seen = ctx.get("seen") or {}
    if snap.get("ok"):
        dcs = snap.get("arr_clients") or {}
        cats = arr_categories(snap)
        qb_names = {d.get("name") for d in dcs.values()}
        if not getattr(args, "only", None):
            alone = client_only(snap, seen)
            ours = torrents_we_left(model, alone)
            # took_off: the removal of this tool's that took it off the queue (OPS-4), null when none did
            out["qb_only"] = [{"hash": h, "name": t.get("name"), "category": t.get("category"), "state": t.get("state"),
                               "progress": t.get("progress"), "added_on": t.get("added_on"), "client": snap_label(snap, tid(t)),
                               "took_off": ours.get(str(h).upper()),
                               **({"left": ctx["left_rows"][h]} if h in (ctx.get("left_rows") or {}) else {})}
                              for h, t in sorted(alone.items(), key=lambda x: x[1].get("added_on") or 0)]
            left_videos(model, snap, out["qb_only"], alone)
            # 1.2.6: the ones that finished since: they left this list the moment they needed somebody
            out["qb_only"] += [{"name": t.get("name"), "category": t.get("category"), "state": t.get("state"),
                                "progress": t.get("progress"), "added_on": t.get("added_on"), "took_off": was,
                                "client": snap_label(snap, tid(t)), "left_kind": kind, "library": was.get("instance"),
                                "folder": str(t.get("content_path") or t.get("save_path") or "")[:500]}
                               for t, was, kind in left_finished(model, snap, seen, ctx.get("clients") or {}).values()]
        out["arr_only"] = [dict(v, downloadId=h) for h, v in sorted(seen.items())
                           if v["protocol"] == "torrent" and v["client"] in qb_names and h not in snap["torrents"]]
        out["tracker_errors"] = tracker_errors(snap, cats)
    # grab loops: alert once per title
    loops = []
    for n, L in (ctx.get("loops") or {}).items():
        for k, v in L.items():
            loops.append(dict(v, instance=n, key=k))
    # a look tells nobody: a new loop stays new, for the run that alerts about it
    old = {f"{x['instance']}|{x['key']}" for x in loops} if ctx.get("look") else update_grab_loops_seen(
        state_path(model, "grab-loops-seen.json"), {f"{x['instance']}|{x['key']}" for x in loops})
    new = [x for x in loops if f"{x['instance']}|{x['key']}" not in old]
    out["gone"] = {n: m for n, m in (ctx.get("gone") or {}).items() if m}
    n_at = collections.Counter(at for m in out["gone"].values() for at in m.values())
    for x in loops:
        # how many left in the same check as the last of this title's
        k = max((n_at[at] for at in (x.get("last") or {}).values()), default=0)
        if k >= REMOVED_TOGETHER_MIN:
            x["together"] = k
    out["grab_loops"] = loops
    out["early_imports"] = ctx.get("early") or []
    out["removals"] = removal_outcome(model, ctx.get("came") or {}, ctx.get("block_days", 7))
    by_title = collections.OrderedDict()
    for x in loops:
        g = by_title.setdefault((x["instance"], x["title"]), {"sets": 0, "eps": x.get("episodes") or "", "grabs": 0, "imported": 0, "failed": 0})
        g["sets"] += 1
        for k in ("grabs", "imported", "failed"):
            g[k] += x[k]
    for (n, t), g in by_title.items():
        print(f"  grab loop: {n} {t}{' ' + g['eps'] if g['eps'] and g['sets'] == 1 else ''}: {g['grabs']} grabs, {g['imported']} imported, {g['failed']} gone without an "
              f"import" + (f" ({g['sets']} episode sets)" if g["sets"] > 1 else ""))
    if new:
        nt = list(collections.OrderedDict(((x["instance"], x["title"]), 1) for x in new))
        print(f"GRAB LOOP NEW: {len(nt)} title(s) grabbed 3+ times without an import: "
              + ", ".join(f"{t} ({n})" for n, t in nt[:5]))
    for k in ("qb_only", "arr_only", "tracker_errors"):
        if out.get(k):
            print(f"  {k.replace('_', ' ')}: {len(out[k])}")
    return out




# ================================================================= Undo this search run… (1.1.2)
# The owner's approval of 2026-12-21 (docs/write-gates.md, "Undo this search run…"): take out of Radarr/Sonarr's
# queue the downloads one upgrade-search run started. Which downloads: the run's own journal (sweep-…jsonl) says what
# it searched and when; the arr's grab history says what was grabbed, for which title, when and by what (its
# releaseSource); the live queue says what is still downloading. A download counts only when all of it agrees: the
# same library and title, grabbed after the run searched it and within SEARCH_UNDO_CAUSE_MIN (a release grab of the
# run's own: within SEARCH_UNDO_GRAB_SEC), by an automatic search (an interactive pick for the run's own release
# grab), with no other search of that title in between, never imported, still in the queue. Anything else is left
# out and said. Each removal is Remove…'s own (queue_remove_keep): a Usenet download only leaves the queue, a
# cross-seed or a torrent whose client can't be read stays in its client, nothing is ever blocklisted and no new
# search starts; a Read only library only where queue_clean.protected_libraries lists it. Dry run without --apply;
# --apply needs --understood (the confirm's tick box), the ids the confirm listed and --max their count.
SEARCH_UNDO_MAX = 25                  # downloads one confirm removes (the service checks it too)
SEARCH_UNDO_CAUSE_MIN = 60            # a grab this many minutes after the run's search of the title counts
SEARCH_UNDO_GRAB_SEC = 300            # the run's own release grab: the arr's grab within this many seconds of it
SEARCH_UNDO_SKEW_SEC = 60             # clock difference allowed between this machine and the arr
SEARCH_UNDO_MAX_DAYS = 14             # an older run is not undone from the page (its downloads are long settled)
SEARCH_RUN_RX = re.compile(r"sweep-\d{8}-\d{6}\.jsonl\Z")          # a run's own journal, never sweep-repairs-…
SEARCH_UNDO_ID_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})\|([A-Za-z0-9_.:-]{1,120})\|(files|queue)\Z")
SEARCH_UNDO_SOURCES = ("Search", "UserInvokedSearch")     # what a POST /command search's grab is recorded as
SEARCH_UNDO_GRAB_SOURCES = ("InteractiveSearch",)         # what the run's own POST /release grab is recorded as
SEARCH_UNDO_UNTICKED = ("undo-search-run --apply needs --understood (the confirm page's tick box): nothing was "
                        "removed")
SEARCH_UNDO_JOURNAL_READ_MAX = 8 << 20


def imported_by_hand(t, was, app, recs, imports):
    """1.2.6: was this torrent imported after it was taken off (was: torrents_we_left's)? Radarr and Sonarr often write a
    Manual Import without the download's id. imports: the library's imports since. One counts that came from the torrent's
    own file or folder, by its name in droppedPath (a Move takes it away, so the disk can't say). So do later imports of
    all it was grabbed for (recs: its own history): the movie, or every episode of it"""
    off, key = _local_iso_ts(was["at"]), "movieId" if app == "radarr" else "episodeId"
    save = str(t.get("save_path") or "").rstrip("/") + "/"
    at = str(t.get("content_path") or "")
    names = {str(t.get("name") or ""), at[len(save):].split("/")[0] if at.startswith(save) else ""} - {"", ".", ".."}
    later = [r for r in imports if (parse_utc(r.get("date")) or 0) > (off or 0)]
    for r in later:
        d = r.get("data") if isinstance(r.get("data"), dict) else {}
        if names & set(re.split(r"[\\/]", str(d.get("droppedPath") or ""))):
            return True
    want = {r.get(key) for r in recs} - {None, 0}
    return bool(want) and want <= {r.get(key) for r in later}


LEFT_LOOKUPS = 60                   # history reads a run for torrents that finished after they were taken off


def not_there(e):
    """1.2.6: does this error say that the file or folder isn't there (gone while a check walked)? Any other one says that
    it is and can't be read: a report names it, and never counts it as empty"""
    return isinstance(e, (FileNotFoundError, NotADirectoryError))


def nothing_there(lp):
    """1.2.6: is it certain that this download isn't on the disk? Only when looking says "not there" (a file that can't be
    looked at is there) in a folder that holds something else: a mount that is gone leaves a bare one"""
    try:
        os.lstat(lp)
        return False
    except OSError as e:
        if not not_there(e):
            return False
    try:
        return bool(os.listdir(os.path.dirname(lp)))
    except OSError:
        return False


def left_finished(model, snap, seen, clients):
    """1.2.6: {hash: (row, took_off, kind)}: the torrents queue cleaning took off a queue as stuck and left in their client,
    and that are complete there now, though no app waits for them. kind: "finished" (never imported: the library's history
    has no import of that download, none from its folder and none of its movie or episodes since), "nofile" (complete, and surely nothing on disk: a fake) or "unread" (its library's history couldn't be
    read). One that was imported since, or came back into a queue, is none. Reads only"""
    done = {h: t for h, t in (snap.get("torrents") or {}).items()
            if isinstance(t.get("progress"), (int, float)) and t["progress"] >= 1 and h not in seen}
    out, asked, since, ours = {}, 0, {}, torrents_we_left(model, done)
    for h, was in sorted(ours.items()):
        t = done.get(h.lower())
        if t is None or was["by"] != "queue-clean" or not was["left"] or was.get("category") not in QUEUE_SPEED_CATEGORIES:
            continue
        cli, app = (clients.get(was.get("instance")) or (None, None))[:2]
        kind = "unread"
        if cli is not None and app in ("radarr", "sonarr") and asked < LEFT_LOOKUPS:
            asked += 1
            try:
                r = cli.get(f"/history?page=1&pageSize=200&downloadId={urllib.parse.quote(h)}")
                recs = r["records"]
                num = HISTORY_TYPES[app]["downloadFolderImported"]
                if any(x.get("eventType") in ("downloadFolderImported", num, str(num)) for x in recs):
                    continue
                if was["instance"] not in since:       # one read a library, back to the oldest removal
                    first = min(_local_iso_ts(w["at"]) for w in ours.values() if w.get("instance") == was["instance"])
                    since[was["instance"]] = history_since(cli, utc_from_ts(first).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                           ["downloadFolderImported"])
                if imported_by_hand(t, was, app, recs, since[was["instance"]]):
                    continue
                kind = "finished"
            except Exception:                       # noqa: BLE001  not read: said as that, never as "not imported"
                kind = "unread"
        lp = _xseed_state(snap)["local"].get(h.lower())
        if kind == "finished" and lp and nothing_there(lp):
            kind = "nofile"
        out[h.lower()] = (t, was, kind)
    return out


def _local_iso_ts(v):
    """a journal row's "at" (this machine's local time, no zone) -> epoch seconds, else None"""
    try:
        return datetime.datetime.fromisoformat(str(v)).timestamp()
    except (TypeError, ValueError):
        return None


def _ids(v, most=50):
    return [x for x in v if _plain_int(x)][:most] if isinstance(v, list) else []


def search_rows_of(rows, own_release=True):
    """a journal's searches and grabs that were sent ("ok", or "unknown": no answer, so maybe sent) -> [{instance, at,
    kind ("search" | "grab"), movie, series, season, episodes}]. A release grab names its title only by the row's
    target (the sweep's, from 1.1.2) or item (the page's commands); one with neither is listed as {kind: "untied"}.
    own_release False: a page journal's /release (another's search, for the in-between check) needs its item"""
    out, tried = [], {}
    for r in rows:
        if not isinstance(r, dict) or r.get("method") != "POST":
            continue
        rpath = re.sub(r"^/api/v\d{1,2}(?=/)", "", str(r.get("path") or ""))
        r = dict(r, path=rpath)
        key = (r.get("instance"), rpath)
        if r.get("phase") == "attempt":
            tried[key] = r                               # the body is on the attempt row; its answer comes next
            continue
        if r.get("phase") not in ("ok", "unknown"):
            tried.pop(key, None)
            continue
        a = tried.pop(key, None)
        if a is not None and r.get("body") is None:
            r = dict(r, body=a.get("body"), at=a.get("at"), **{k: a[k] for k in ("target", "item") if k in a})
        at, inst = _local_iso_ts(r.get("at")), r.get("instance")
        if at is None or not isinstance(inst, str) or not INSTANCE_NAME_RX.match(inst):
            continue
        b = r.get("body") if isinstance(r.get("body"), dict) else {}
        tgt = str(r.get("target") or "").rsplit(":", 2)
        t_id = int(tgt[1]) if len(tgt) == 3 and tgt[0] == inst and re.match(r"^\d{1,9}\Z", tgt[1]) else None
        t_season = int(tgt[2]) if t_id is not None and re.match(r"^\d{1,4}\Z", tgt[2]) else None
        row = {"instance": inst, "at": at, "movie": None, "series": None, "season": None, "episodes": None}
        if r.get("path") == "/command":
            name = b.get("name")
            if name == "MoviesSearch" and len(_ids(b.get("movieIds"))) == 1:
                row.update(kind="search", movie=_ids(b["movieIds"])[0])
            elif name == "EpisodeSearch" and _ids(b.get("episodeIds")):
                row.update(kind="search", episodes=set(_ids(b["episodeIds"])),
                           series=t_id if t_id is not None else (b.get("seriesId") if _plain_int(b.get("seriesId"))
                                                                  else None))
            elif name == "SeasonSearch" and _plain_int(b.get("seriesId")) and _plain_int(b.get("seasonNumber")):
                row.update(kind="search", series=b["seriesId"], season=b["seasonNumber"])
            elif name in ("SeriesSearch",) and _plain_int(b.get("seriesId")):
                row.update(kind="search", series=b["seriesId"])
            else:
                continue                                 # a refresh, a rename: not a search
        elif r.get("path") == "/release":
            item = r.get("item") if _plain_int(r.get("item")) else None
            if t_id is not None:
                row.update(kind="grab", movie=t_id if t_season is None else None,
                           series=t_id if t_season is not None else None, season=t_season, title_any=True)
            elif item is not None and not own_release:
                row.update(kind="grab", movie=item, series=item, title_any=True)
            else:
                row.update(kind="untied")
        else:
            continue
        out.append(row)
    return out


def read_journal_rows(path, most=SEARCH_UNDO_JOURNAL_READ_MAX):
    """a journal file's rows (bad lines skipped); None when it can't be read or is too big"""
    try:
        if os.path.getsize(path) > most:
            return None
        with open(path, encoding="utf-8", errors="replace") as fh:
            rows = []
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
        return rows
    except OSError:
        return None


def search_run_summary(path):
    """an upgrade-search run's journal -> {"start", "end", "searches": search_rows_of(...)}, None when unreadable.
    Reads only this one file (the page uses it too, for whether to offer the button)"""
    rows = read_journal_rows(path)
    if rows is None:
        return None
    ats = [t for t in (_local_iso_ts(r.get("at")) for r in rows if isinstance(r, dict)) if t is not None]
    return {"start": min(ats) if ats else None, "end": max(ats) if ats else None, "searches": search_rows_of(rows)}


def search_hits(s, app, movie=None, series=None, season=None, episodes=()):
    """is this (a grab record's or a queued download's) title the one search s looked for? A season search needs the
    season known; an episode search one of its episodes"""
    if s.get("kind") not in ("search", "grab"):
        return False
    if app == "radarr":
        return s.get("movie") is not None and movie == s["movie"]
    if s.get("title_any") and s.get("series") is not None and s.get("season") is None and s.get("movie") == s["series"]:
        return series == s["series"]                     # a page grab of a series (no season known): the series
    if s.get("episodes"):
        return bool(set(episodes or ()) & s["episodes"])
    if s.get("series") is None or series != s["series"]:
        return False
    return s.get("season") is None or season == s["season"]


def _hist_season(r):
    ep = r.get("episode") if isinstance(r.get("episode"), dict) else {}
    return ep.get("seasonNumber") if _plain_int(ep.get("seasonNumber")) or ep.get("seasonNumber") == 0 else None


def search_undo_match(inst, app, searches, grabs, imports, others, queue):
    """one library: which of its queued downloads this run started. searches: this run's (search_rows_of) in this
    library; grabs, imports: the arr's grabbed / downloadFolderImported history records since the run began; others:
    every other journal's searches of this library (search_rows_of) in that time; queue: the live queue records.
    -> {"tied": [{downloadId, records, grab_at, search_at, release, source}], "untied": [{release, why}],
        "imported": [...], "gone": [...]} (tied: still queued, never imported)"""
    mine = [s for s in searches if s["instance"] == inst and s.get("kind") in ("search", "grab")]
    by_dl = collections.OrderedDict()
    for g in sorted((g for g in grabs if isinstance(g, dict) and g.get("downloadId")),
                    key=lambda g: str(g.get("date") or "")):
        by_dl.setdefault(str(g["downloadId"]).lower(), []).append(g)
    imported = {str(r.get("downloadId") or "").lower() for r in imports if isinstance(r, dict) and r.get("downloadId")}
    queued = collections.defaultdict(list)
    for q in queue:
        if isinstance(q, dict) and q.get("downloadId"):
            queued[str(q["downloadId"]).lower()].append(q)
    out = {"tied": [], "untied": [], "imported": [], "gone": []}
    for dl, recs in by_dl.items():
        g_at = min(t for t in (parse_utc(r.get("date")) for r in recs) if t is not None) if any(
            parse_utc(r.get("date")) is not None for r in recs) else None
        if g_at is None:
            continue
        rel = no_addresses(str(recs[0].get("sourceTitle") or ""))[:300]

        def hit(s):
            return any(search_hits(s, app, r.get("movieId"), r.get("seriesId"), _hist_season(r),
                                   [r.get("episodeId")] if _plain_int(r.get("episodeId")) else ()) for r in recs)
        cands = [s for s in mine if hit(s)]
        if not cands:
            continue                                     # another title's grab: not this run's business
        src = str((recs[0].get("data") or {}).get("releaseSource") or "") if isinstance(recs[0].get("data"),
                                                                                         dict) else ""
        win = [s for s in cands if s["at"] - SEARCH_UNDO_SKEW_SEC <= g_at <= s["at"] + (
            SEARCH_UNDO_GRAB_SEC if s["kind"] == "grab" else SEARCH_UNDO_CAUSE_MIN * 60)]
        why = ""
        if not win:
            if all(g_at < s["at"] - SEARCH_UNDO_SKEW_SEC for s in cands):
                continue                                 # grabbed before the run searched it: never the run's
            why = f"grabbed more than {SEARCH_UNDO_CAUSE_MIN} minutes after the run searched it"
        else:
            s = max(win, key=lambda x: x["at"])          # the run's last search of it before the grab
            ok_src = SEARCH_UNDO_GRAB_SOURCES if s["kind"] == "grab" else SEARCH_UNDO_SOURCES
            if not src or src == "Unknown":
                why = "Radarr/Sonarr's history doesn't say what started this grab"
            elif src not in ok_src:
                why = {"Rss": "grabbed from RSS, not from the run's search",
                       "InteractiveSearch": "picked by hand in an interactive search",
                       "ReleasePush": "sent to Radarr/Sonarr by another app"}.get(
                    src, f"grabbed by {src[:40]}, not by the run's search")
            elif any(o["instance"] == inst and s["at"] < o["at"] <= g_at + SEARCH_UNDO_SKEW_SEC and hit(o)
                     for o in others):
                why = "another search of this title came between the run's search and the grab"
        row = {"downloadId": dl, "release": rel, "grab_at": g_at, "records": recs}
        if why:
            out["untied"].append(dict(row, why=why))
            continue
        row.update(search_at=s["at"], source=src)
        if dl in imported:
            out["imported"].append(row)
        elif dl not in queued:
            out["gone"].append(row)
        else:
            out["tied"].append(dict(row, queue=queued[dl]))
    return out


def search_undo_finished(model, clients, recs, snap=None):
    """1.2.8: why the Undo leaves this download alone, or "". recs: its queue records. What the app says (download_finished),
    and for a torrent what its client says: the app's queue can lag behind it. A client that is set up and can't be read, or
    that doesn't say how far the torrent is: nobody can tell, so it stays. snap: qbit_snapshot's answer, read once for a list"""
    why = next((w for w in map(download_finished, recs) if w), "")
    if why or not any(isinstance(q, dict) and q.get("protocol") == "torrent" for q in recs):
        return why
    try:
        snap = qbit_snapshot(model, clients) if snap is None else snap
    except Exception as e:                              # noqa: BLE001  anything at all: leave it
        return f"its download client couldn't be read ({redact(str(e))[:80]})"
    if not snap.get("configured"):
        return ""                                       # no torrent client here: the app's word is all there is
    if not snap.get("ok"):
        return f"{snap.get('label') or 'its download client'} couldn't be read ({str(snap.get('why') or '?')[:80]})"
    t = (snap.get("torrents") or {}).get(str(recs[0].get("downloadId") or "").lower())
    if t is None:
        return ""                                       # not seen: act_cross_seed_keep leaves it and its files in its client
    done = known_progress(t)
    return "its download client doesn't say how far it is" if done is None else "its download client has all of it" if done >= 1 else ""


def search_undo_preview_row(n, app, t, torrent, keep, from_client):
    q = t["queue"][0]
    item = q.get("movie") if app == "radarr" else q.get("series")
    title = str((item or {}).get("title") or "")[:200] if isinstance(item, dict) else ""
    files = ("the torrent and its downloaded files leave the download client" if from_client else
             f"the torrent stays in the download client ({keep})" if torrent else
             "only Radarr/Sonarr's queue forgets it: the Usenet download and its files stay in the download client")
    return {"id": f"{n}|{t['downloadId']}|{'files' if from_client else 'queue'}", "instance": n,
            "title": title or f"#{q.get('movieId') if app == 'radarr' else q.get('seriesId')}",
            "release": no_addresses(str(q.get("title") or t.get("release") or ""))[:300],
            "protocol": "torrent" if torrent else "usenet",
            "client": str(q.get("downloadClient") or "")[:100], "from_client": from_client,
            "kept": str(keep)[:200] or None, "files": files, "queue_id": q.get("id")}


def _search_undo_args(args):
    """the command line's checks, before anything is read: the journal a name SEARCH_RUN_RX allows (never a path),
    --apply only with --understood, the confirm's ids (SEARCH_UNDO_ID_RX, none twice, 1 to SEARCH_UNDO_MAX) and --max
    their count. -> the ids (None for the dry run)"""
    name = str(getattr(args, "journal", None) or "")
    if not SEARCH_RUN_RX.match(name) or "/" in name or "\\" in name:
        die("--journal: an upgrade-search run's journal name (sweep-YYYYmmdd-HHMMSS.jsonl), never a path")
    raw = getattr(args, "only_ids", None)
    if not args.apply:
        if raw is not None or getattr(args, "max", None) is not None:
            die("--only-ids and --max: only with --apply (the run without it is the dry run)")
        return None
    if not getattr(args, "understood", False):
        die(SEARCH_UNDO_UNTICKED)
    ids = [x for x in str(raw or "").split(",") if x]
    if not ids or len(ids) > SEARCH_UNDO_MAX:
        die(f"--only-ids: 1 to {SEARCH_UNDO_MAX} downloads, as the confirm page listed them: nothing was removed")
    if getattr(args, "max", None) != len(ids):
        die("--max must be the number of downloads the confirm page listed: nothing was removed")
    if len(set(ids)) != len(ids) or not all(SEARCH_UNDO_ID_RX.match(x) for x in ids):
        die("--only-ids: a download is not library|download id|files or queue, or is listed twice: nothing was "
            "removed")
    return ids


def _other_searches(model, jdir, name, start, end):
    """every other journal's searches and grabs (the page's commands, other upgrade-search runs) from start on: a
    grab after one of them can't be told from this run's"""
    out = []
    for f in sorted(os.listdir(jdir)) if os.path.isdir(jdir) else []:
        if f == name or not (f.startswith("actions-") or SEARCH_RUN_RX.match(f)):
            continue
        m = re.search(r"-(\d{8})(?:-\d{6})?\.jsonl\Z", f)
        if m:
            try:
                day = datetime.datetime.strptime(m.group(1), "%Y%m%d").timestamp()
            except ValueError:
                continue
            if day + 2 * 86400 < start or day > end + 86400:
                continue
        rows = read_journal_rows(os.path.join(jdir, f))
        out += [s for s in search_rows_of(rows or [], own_release=False) if s["at"] >= start - SEARCH_UNDO_SKEW_SEC]
    return out


def search_undo_print(**kw):
    """act_print, with each download's id whole (1.2.8): Radarr and Sonarr give an NZBGet download one of 32 hex characters, which
    the redactor takes for a key, and the page sends the id back. Only an id of the page's own shape; a key this run knows still goes"""
    whole = lambda i, hid: _redact_known(i) if isinstance(i, str) and SEARCH_UNDO_ID_RX.match(i) else hid           # noqa: E731
    out = redact_tree(kw)
    for was, now_ in ((kw.get("skipped"), out.get("skipped")), (kw.get("errors"), out.get("errors")),
                      ((kw.get("preview") or {}).get("remove"), (out.get("preview") or {}).get("remove"))):
        for x, y in zip(was or [], now_ or []):
            y["id"] = whole(x["id"], y["id"])
    if "removed" in kw:
        out["removed"] = [whole(i, h) for i, h in zip(kw["removed"], out["removed"])]
    print(json.dumps(out), flush=True)


def cmd_undo_search_run(model, args):
    """Undo this search run…: the downloads one upgrade-search run started that are still in Radarr/Sonarr's queue,
    and with --apply --understood their removal, the confirm's ids only, each checked again right before its send.
    Prints one JSON line"""
    ids = _search_undo_args(args)
    if ids is not None:
        report_only_gate("undo-search-run --apply")
    name = args.journal
    jdir = state_path(model, "journals")
    path = os.path.join(jdir, name)
    if not os.path.isfile(path) or os.path.islink(path):
        die(f"{name}: no such upgrade-search run in the journals folder (it may have been cleaned up): nothing was "
            "removed")
    run = search_run_summary(path)
    if run is None or run["start"] is None:
        die(f"{name}: the run's journal can't be read: nothing was removed")
    now_ts = time.time()
    if run["end"] < now_ts - SEARCH_UNDO_MAX_DAYS * 86400:
        die(f"that run is more than {SEARCH_UNDO_MAX_DAYS} days old: what it started has long finished or been "
            "replaced. Remove a download on Queue instead: nothing was removed")
    newest = max((f for f in os.listdir(jdir) if SEARCH_RUN_RX.match(f)), default=None)
    if sweep_lock_holder(model) and name == newest:
        die("that upgrade search is still running: stop it first (Upgrade search → Stop after this batch) or let it "
            "finish, then undo it: nothing was removed")
    mine = run["searches"]
    untied_grabs = sum(1 for s in mine if s.get("kind") == "untied")
    libs = sorted({s["instance"] for s in mine if s.get("kind") in ("search", "grab")})
    qc = model.c.get("queue_clean") if isinstance(model.c.get("queue_clean"), dict) else {}
    allowed = qc.get("protected_libraries") if isinstance(qc.get("protected_libraries"), list) else []
    res = {"journal": name, "started": run["start"], "ended": run["end"], "searched": sum(
        1 for s in mine if s.get("kind") in ("search", "grab")), "remove": [], "finished": [], "imported": [], "gone": [],
        "untied": [], "protected": [], "unread": [], "max": SEARCH_UNDO_MAX}
    if untied_grabs:
        res["untied"].append({"instance": "", "release": "", "why": f"{plural_n(untied_grabs, 'release grab')} of this "
                              "run name no title in its journal (an older version wrote it): not tied to a download"})
    others = _other_searches(model, jdir, name, run["start"], now_ts)
    clients = connect(model, only=libs, queue_clean=True) if libs else {}
    since = utc_from_ts(run["start"] - SEARCH_UNDO_SKEW_SEC - 60).strftime("%Y-%m-%dT%H:%M:%SZ")
    plans = {}
    for n in libs:
        if n not in clients:
            res["unread"].append({"instance": n, "why": "Radarr/Sonarr didn't answer, or isn't in the config"})
            continue
        cli, app, _ = clients[n]
        if app not in ("radarr", "sonarr"):
            continue
        cli.search_undo = {}                         # nothing may be sent through this client but the bound removal
        try:
            inc = "&includeEpisode=true" if app == "sonarr" else ""
            hist = history_since(cli, since, ["grabbed", "downloadFolderImported"], inc)
            q = queue_read(cli, app, "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true")
        except (RuntimeError, urllib.error.URLError, OSError, ValueError) as e:
            res["unread"].append({"instance": n, "why": f"its history or queue couldn't be read ({redact(str(e))[:80]})"})
            continue
        if queue_truncated(q):
            res["unread"].append({"instance": n, "why": f"its queue has {q.get('totalRecords')} records, more than "
                                                        "this tool reads"})
            continue
        grabs = [r for r in hist if _hist_kind(r) == "grab"]
        imps = [r for r in hist if _hist_kind(r) == "import"]
        m = search_undo_match(n, app, mine, grabs, imps, others, q.get("records") or [])
        for k in ("untied", "imported", "gone"):
            res[k] += [{"instance": n, "release": x["release"], "why": x.get("why") or ""} for x in m[k]]
        if not m["tied"]:
            continue
        if model.protected(n) and n not in allowed:
            res["protected"] += [{"instance": n, "release": x["release"],
                                  "why": "a Read only library that queue_clean.protected_libraries doesn't list"}
                                 for x in m["tied"]]
            continue
        plans[n] = (cli, app, m["tied"])
    rows, snap = [], None
    for n, (cli, app, tied) in plans.items():
        for t in tied:
            if snap is None and any(q.get("protocol") == "torrent" for q in t["queue"]):
                try:
                    snap = qbit_snapshot(model, clients)
                except Exception as e:                  # noqa: BLE001
                    snap = {"configured": True, "ok": False, "why": redact(str(e))}
            why = search_undo_finished(model, clients, t["queue"], snap)
            if why:
                res["finished"].append({"instance": n, "release": t["release"], "why": why})
                continue
            torrent, keep, from_client = queue_remove_keep(model, clients, t["queue"][0], n, partial=False)
            rows.append((n, cli, app, t, search_undo_preview_row(n, app, t, torrent, keep, from_client)))
    if ids is None:
        res["remove"] = [r[4] for r in rows[:SEARCH_UNDO_MAX]]
        res["more"] = max(0, len(rows) - SEARCH_UNDO_MAX)
        search_undo_print(ok=True, preview=res)
        return 0
    want = list(ids)
    by_id = {r[4]["id"]: r for r in rows}
    by_dl = {r[4]["id"].rsplit("|", 1)[0]: r for r in rows}
    jpath = state_path(model, "journals", f"search-undo-{now():%Y%m%d-%H%M%S}.jsonl")
    done, skipped, errors = [], [], []
    for i in want:
        r = by_id.get(i)
        if r is None:
            now_r = by_dl.get(i.rsplit("|", 1)[0])
            skipped.append({"id": i, "why": "what happens to its files changed since the confirm: look again" if now_r
                            else "no longer one this run started that is still downloading (finished, imported, gone, or not "
                                 "tied to the run now)"})
            continue
        n, cli, app, t, pv = r
        q0 = t["queue"][0]
        try:
            q = queue_record(cli, q0.get("id"), app, q0.get("movieId") if app == "radarr" else q0.get("seriesId"))
        except (RuntimeError, urllib.error.URLError, OSError) as e:
            errors.append({"id": i, "error": f"its queue record couldn't be read again ({redact(str(e))[:80]})"})
            continue
        if not q or str(q.get("downloadId") or "").lower() != t["downloadId"]:
            skipped.append({"id": i, "why": "no longer in the queue"})
            continue
        why = search_undo_finished(model, clients, [q])                    # it may have finished since the confirm
        if why:
            skipped.append({"id": i, "why": why})
            continue
        torrent, keep, from_client = queue_remove_keep(model, clients, q, n, partial=False)        # again, right before the send
        if ("files" if from_client else "queue") != i.rsplit("|", 1)[1]:
            skipped.append({"id": i, "why": "what happens to its files changed since the confirm: look again"})
            continue
        qpath = (f"/queue/{q['id']}?removeFromClient={'true' if from_client else 'false'}&blocklist=false"
                 "&skipRedownload=false&changeCategory=false")
        what = (f"Undo search run: remove from queue{' with its files' if from_client else ''}"
                f"{' (kept in the client)' if torrent and keep else ''}: {pv['title'][:120]}: {pv['release'][:160]}")
        cli.journal = _ActJournal(jpath, what, {"downloadId": t["downloadId"][:100], "run": name})
        cli.search_undo = {"path": qpath, "downloadId": t["downloadId"]}
        try:
            cli.delete(qpath)
            done.append(i)
            print(f"  REMOVED {n}: {pv['release'][:120]} ({pv['files']})")
        except Abort:
            raise
        except (RuntimeError, urllib.error.URLError, OSError) as e:
            errors.append({"id": i, "error": redact(str(e))[:200] + (
                ": it may or may not have been removed" if write_outcome(e) == "unknown" else "")})
        finally:
            cli.search_undo, cli.journal = {}, None
    search_undo_print(ok=True, removed=done, skipped=skipped, errors=errors,
                      journal=os.path.basename(jpath) if done or errors else None)
    return 0 if not errors else 1
