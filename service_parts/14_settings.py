# ================================================================= Settings → Rules: Ignored downloads
# 1.0.7: one list of downloads nothing here acts on (arrtool.download_ignored): queue cleaning holds them, the torrent
# buttons and the scheduled torrent jobs leave them out. A read-side filter, so it is a plain config save: it can only
# make the tool do less. One entry a line, "kind: value"
QC_NO_TITLE_WORDS = ("A download Radarr/Sonarr can't link to a title (its movie or series was deleted, or the release never "
                     "matched one) is never removed automatically: no search for a replacement is possible. While it "
                     "downloads it is left alone. Once finished it is listed as Needs you on Queue, for Import as… or "
                     "your own Remove….")
IGNORED_LINE_RX = re.compile(r"^(hash|tag|category|tracker|client)\s*:\s*(\S.{0,199})\Z", re.I)
IGNORED_FORM_MAX_LINES = 5 * arrtool.IGNORED_MAX


def ignored_text(ig):
    """{kind: set} -> the textarea's lines, "tag: keep" (sorted, kinds in a fixed order)"""
    ig = ig if isinstance(ig, dict) else {}
    return "\n".join(f"{one}: {x}" for k, one in arrtool.IGNORED_KINDS for x in sorted(ig.get(k) or ()))


def ignored_downloads_mutation(f, cfg):
    """Settings → Rules → Ignored downloads: sets only ignored_downloads (each kind a list; none: the block goes)"""
    lines = [x.strip() for x in str(f.get("ignored") or "").splitlines() if x.strip()]
    if len(lines) > IGNORED_FORM_MAX_LINES:
        raise ValueError(f"ignored downloads: at most {arrtool.IGNORED_MAX} of each kind")
    keys = {one: k for k, one in arrtool.IGNORED_KINDS}
    got = {k: [] for k, _ in arrtool.IGNORED_KINDS}
    for ln in lines:
        m = IGNORED_LINE_RX.match(ln)
        if not m or not arrtool.IGNORED_VALUE_RX.match(m.group(2).strip()):
            raise ValueError(f"ignored downloads: {ln[:60]!r} isn't kind: value (hash, tag, category, tracker or "
                             "client, then a colon, then one name with no comma)")
        k, val = keys[m.group(1).lower()], m.group(2).strip()
        if k == "trackers":
            val = arrtool._tracker_host(val) or ""
            if not val:
                raise ValueError(f"ignored downloads: {ln[:60]!r}: a tracker is its host name, e.g. tracker.example.org")
        if val.lower() not in {x.lower() for x in got[k]}:
            got[k].append(val)
    if any(len(v) > arrtool.IGNORED_MAX for v in got.values()):
        raise ValueError(f"ignored downloads: at most {arrtool.IGNORED_MAX} of each kind")

    def mutate(c):
        keep = {k: v for k, v in got.items() if v}
        old = c.get("ignored_downloads") if isinstance(c.get("ignored_downloads"), dict) else {}
        keep.update({k: v for k, v in old.items() if str(k).startswith("_")})      # the owner's comments stay
        if any(not str(k).startswith("_") for k in keep):
            c["ignored_downloads"] = keep
        else:
            c.pop("ignored_downloads", None)
    n = sum(len(v) for v in got.values())
    return mutate, f"Ignored downloads: {plural(n, 'entry', 'entries')}" if n else "Ignored downloads: none"


def render_ignored_downloads(v):
    """Settings → Rules: the one Ignored downloads list (a plain save: it only makes the tool do less)"""
    ig = v.get("ignored") if isinstance(v.get("ignored"), dict) else {}
    n = sum(len(x) for x in ig.values())
    # live review (system-21): a summary card with Edit, as the Rules cards above it (its list folds away)
    pill = (f"<span class='pill p-ok'>{plural(n, 'download')} left alone</span>" if n else
            "<span class='pill p-mut'>None</span>")
    open_ = " open" if v_open_card() == "ignored_downloads" else ""
    return ("<section id=ignored-downloads><h2>Ignored downloads</h2><div class='igrid rgrid'>"
            f"<details class=icard id=int-ignored_downloads{open_}><summary><span class=iname>Ignored downloads</span>"
            f"{pill}<span class='btn small iact'>Edit</span>{ICARD_CLOSE}<span class=iwhat>Downloads nothing here acts "
            "on: queue cleaning never removes them, and the torrent buttons and the torrent jobs (tags, categories, "
            "mover and space pause) leave them out.</span></summary>"
            "<form method=post action='/settings/config'><input type=hidden name=section value=ignored_downloads>"
            "<label>Downloads to leave alone, one a line<br><textarea name=ignored rows=5 cols=50 spellcheck=false "
            "autocomplete=off>" + _e(ignored_text(ig)) + "</textarea>"
            "<span class=mut>kind: value, e.g. <code>tag: keep</code>, <code>category: manual</code>, "
            "<code>tracker: tracker.example.org</code></span></label>"
            # C26 (1.0.8): the kinds explained in a "More about this" fold like the other cards, not a lone "?"
            "<details class=hmore><summary>More about this: the kinds of line</summary><p class=mut>Each line is a "
            "kind, a colon and a value: hash (a torrent's hash or a queue's download id), tag, category, tracker (its "
            "host name, its subdomains too) or client (Radarr/Sonarr's download client name, or qbit, transmission, deluge, "
            "rtorrent). Case doesn't matter. Each feature's own exceptions (private trackers, protected libraries, "
            "queue cleaning's ignore lists) still apply as well.</p></details>"
            + _pw_field() + "<div class=saverow><button>Save ignored downloads…</button></div></form></details></div>"
            "</section>")


# ================================================================= Settings → General: Report only
# report_only.enabled: one switch that stops every writer at once (arrtool.report_only_gate is the check each write
# gate passes through), while each job keeps its own setting. On is a plain save (it only stops things); off turns
# every writer that is on back on, so it is a red danger confirm with a tick box the save checks.
REPORT_ONLY_UNDERSTOOD = "I understand every writer that is on sends changes again"
REPORT_ONLY_HOLD = "changes held: all changes are paused (Settings → General)"
REPORT_ONLY_REFUSAL = ("All changes are paused (Settings → General): buttons that change things are off, so nothing was "
                       "sent. Turn writers back on there first.")
# what the pause doesn't stop: said on the card, its confirm page and in Help
PAUSE_STILL_RUNS = ("Alerts, checks that only read and Interactive Search still run, and Radarr, Sonarr and your download "
                    "clients go on with what they do by themselves.")
REPORT_ONLY_FN = lambda: False   # noqa: E731  the running Service's report_only_on(): every page's banner
REPORT_ONLY_BANNER = ("<section class='warn robanner' id=report-only-on role=status><p><b>All changes are paused:</b> no "
                      "writer sends anything. Jobs run as reports, and buttons that change things are refused. Each "
                      "job keeps its own setting. <a href='/settings?tab=general#report-only'>Settings → General</a>"
                      "</p></section>")


def report_only_banner(until=""):
    """every page's banner while Report only is on, with the day its reminder is due (1.3.0, I5-6)"""
    return REPORT_ONLY_BANNER if not until else REPORT_ONLY_BANNER.replace(
        " Each job keeps", f" You asked to be reminded on {_e(day_label(until))}. Each job keeps", 1)


def report_only_mutation(f, cfg):
    """Settings → General → Report only: sets only report_only.enabled (the confirm, backup and model check are the
    usual config save's)"""
    want = f.get("enabled")
    if want not in ("on", "off"):
        raise ValueError("enabled: on or off")
    day = str(f.get("until") or "").strip() if want == "on" else ""
    if day and not arrtool.report_only_until({"report_only": {"until": day}}):
        raise ValueError("Remind me on: a day like 2027-01-31, or empty for no reminder")

    def mutate(c):
        ro = c.get("report_only") if isinstance(c.get("report_only"), dict) else {}
        ro["enabled"] = want == "on"
        ro.pop("until", None)                 # off, or saved without a day: no reminder
        if day:
            ro["until"] = day
        c["report_only"] = ro
    if day:
        return mutate, f"Report only: ON (no writer sends anything), a reminder on {day}"
    return mutate, ("Report only: ON (no writer sends anything)" if want == "on" else
                    "Report only: OFF (every writer that is on sends again)")


def report_only_confirm_text(want, until=""):
    """Turn report only on's plain confirm, and Turn writers back on's danger one"""
    if want == "on":
        return ("<h2>Pause all changes?</h2>" + confirm_lines(
            does="No writer sends anything: scheduled jobs that change things run as reports, the upgrade search "
                 "waits, and every button that would change an app, a torrent or a file is refused. A banner says "
                 "so on every page.",
            keeps=(f"The reminder on {_e(day_label(until))} is one notice: it never turns a writer back on. " if until else "")
                  + PAUSE_STILL_RUNS + " Each job's own setting, and every other setting. Torrents mover-pause or space-pause stopped "
                  "stay stopped until you turn writers back on.",
            undo="Turn writers back on here (a red confirm).",
            detail="Saved in Optimizearr's own settings. The old file is kept under Settings → General → Config "
                   "backups (<code>state/config-backups</code>)."))
    return ("<h2>Turn writers back on?</h2><p>Every writer that is on starts sending again at its next run: the "
            "upgrade search, queue cleaning's removals, the torrent jobs and buttons, and the page's buttons that "
            "change things.</p>" + confirm_lines(
                does="The pause ends. Nothing is sent by this save itself. Each job sends at its own next run.",
                keeps="Each job's own setting, as it was before the pause.",
                undo="Pause all changes again here at any time (a plain save).",
                detail="The old settings are kept under Settings → General → Config backups "
                       "(<code>state/config-backups</code>)."))


def render_report_only_switch(v, auth):
    """Settings → General: the Report only switch, its state and the one button (off is a danger confirm)"""
    on = v.get("report_only") is True
    btn = ("" if not auth else post_form(CONFIG_POST, {"section": "report_only", "enabled": "off" if on else "on"},
                                         "Turn writers back on…" if on else "Pause all changes…",
                                         WRITER_ON_BTN if on else "small"))
    # C19 (1.0.8): the switch that pauses every writer, first on General: its state in the heading, in words and a
    # pill (never color alone), the button full size
    state = ("<span class='pill p-warn'>on: nothing is sent</span>" if on else
             "<span class='pill p-ok'>off: writers send as usual</span>")
    # 1.3.0 (I5-6): an optional day to be reminded on; while it is on, a small form of its own changes that day
    until = v.get("report_only_until") or ""
    ask = ("<label>Remind me on <span class=mut>(optional)</span> <input type=date name=until"
           + (f" value='{_e(until)}'" if until else "") + "></label> ")
    if auth:
        form = (f"<form class=inline method=post action='{_e(CONFIG_POST)}'><input type=hidden name=section value=report_only>"
                f"<input type=hidden name=enabled value=on>{ask}<button class=small>"
                f"{'Save the reminder…' if on else 'Pause all changes…'}</button></form>")
        btn = f"{btn} {form}" if on else form
    return (f"<section id=report-only class='rocard{' roon' if on else ''}'><h2>Pause all changes {state}</h2>"
            "<div class=ropara>The pause is <b>" + ("on" if on else "off") + "</b>: "
            + ("no writer sends anything. Jobs that change things run as reports, and buttons that change things "
               "are refused." if on else "writers that are on send as usual.")
            # review 3 (B10): no "?" beside the link to its meaning (on a phone it sat alone at a line's start); what
            # it held is said in plain lines
            + " " + gloss_link("What the pause does", "pause-all-changes") + "</div>"
            + "<p class='mut ronote'>A pause for every writer at once, for troubleshooting. The config file and the logs call it "
              "report only.</p>"
            + "<p class='mut ronote'>" + PAUSE_STILL_RUNS + "</p>"
            + "<p class='mut ronote'>Each job keeps its own setting, so ending the pause brings back exactly what "
              "was on.</p>"
            + "<p class='mut ronote'>A reminder is one notice on the day you pick. It never turns a writer back on.</p>"
            + writer_jobs_line(v.get("writer_jobs"), on)
            + (f"<div class=acts>{btn}</div>" if btn else "") + "</section>")


def writer_jobs_line(jobs, held):
    """1.3.0 (X4-4): the Report only card's line of the jobs that change things on their own now, each a link to its row on
    Schedule. jobs: Service.writer_jobs_on; None: not known, so nothing is said"""
    if jobs is None:
        return ""
    links = ", ".join(f"<a href='{schedule_href(n)}'>{_e(w)}</a>" for n, w in jobs)
    return ("<p class=ronote>" + (("<b>Held now, on again when the pause ends:</b> " if held else
                                   "<b>On now, without a press:</b> ") + links if links else
                                  "<b>On now:</b> no job that changes things on its own.") + "</p>")


# the writer switches on Settings → Integrations and Rules (section writer_switch). Each sets one
# key: on is a red danger confirm with a tick box the service checks, off is one plain save. switch -> (card, label,
# button word, the tick box's words)
PAGE_SWITCHES = {
    "qbit_writes.enabled": ("qbit", "qBittorrent's buttons", "Turn qBittorrent buttons on…",
                            "I understand the qBittorrent buttons can remove torrents and delete their files, each "
                            "after its own confirm"),
    # the same buttons and jobs for the other torrent clients: one switch each, on its card
    "transmission.writes": ("transmission", "Transmission's buttons", "Turn Transmission buttons on…",
                            "I understand the Transmission buttons can remove torrents and delete their files, each "
                            "after its own confirm"),
    "deluge.writes": ("deluge", "Deluge's buttons", "Turn Deluge buttons on…",
                      "I understand the Deluge buttons can remove torrents and delete their files, each after its own "
                      "confirm"),
    "rtorrent.writes": ("rtorrent", "rTorrent's buttons", "Turn rTorrent buttons on…",
                        "I understand the rTorrent buttons can remove torrents (and, with quarantine on, move their "
                        "files into it), each after its own confirm"),
    "queue_clean.remove_from_client": ("queue_clean", "Removing torrents from the client (with their files)",
                                       "Turn removing from the client on…",
                                       "I understand queue cleaning then deletes the files of the torrents it removes"),
    "queue_clean.slow_blocklist": ("queue_clean", "Blocklisting slow torrents and searching again",
                                   "Turn blocklist and search on…",
                                   "I understand Radarr and Sonarr then blocklist each slow torrent it removes and search "
                                   "again"),
    "queue_clean.remove_imported_fakes": ("queue_clean", "Removing imported fake episodes", "Turn removing imported fakes on…",
                                          "I understand it then deletes episode files from my library by itself, at most "
                                          f"{arrtool.EARLY_FAKES_DAY_MAX} a day"),
    "queue_clean.remove_left_behind": ("queue_clean", "Removing torrents it had to leave behind", "Turn removing leftovers on…",
                                       "I understand it then deletes stuck torrents from qBittorrent by itself, with what they "
                                       "already downloaded"),
    # 1.0.5 (D105): two buttons that had only a config file key, on their Settings → Rules cards
    "quarantine.cleanup_enabled": ("quarantine", "Empty expired…", "Turn Empty expired… on…",
                                   "I understand Empty expired… deletes quarantined files for good, each time after "
                                   "its own confirm"),
    "integrity_scan.replace_corrupt": ("integrity_scan", "Replace corrupt file…", "Turn Replace corrupt file… on…",
                                       "I understand Replace file… then deletes a file that fails to decode and "
                                       "searches for it, each time after its own confirm"),
    # 1.0.8: Let the upgrade search replace… for files with a real release group (relabel-real), on Settings → Rules
    # → Subtitle check; off unless set (the confirm proposes it, never turned on for the owner)
    "sub_audit.low_score_real_groups": ("sub_audit", "Low score for dubbed and unsubtitled files",
                                        "Turn the low score for these files on…",
                                        "I understand the button then gives files with a real release group the low "
                                        "score, so the upgrade search downloads new copies that replace them, each "
                                        "time after its own confirm"),
    # 1.0.8 (B31): Leaving Soon itself, on Settings → Rules → Leaving Soon and in Leaving Soon's steps (it had only a
    # config file key); its deleting keeps its own button (ls_delete)
    "leaving_soon.enabled": ("leaving_soon", "Leaving Soon", "Turn Leaving Soon on…",
                             "I understand Leaving Soon then adds the titles its rules pick to a collection in my "
                             "media server at each sync, and offers them to be unmonitored after the grace period"),
    # 1.0.7: the torrent jobs' own switches, on Settings → Rules → Torrent jobs (they had only a config file key)
    "qbit_writes.mover_pause.enabled": (TORRENT_JOBS_CARD, "Mover pause", "Turn mover pause on…",
                                        "I understand mover pause stops seeding torrents on its own before the mover "
                                        "runs and starts them again after"),
    "qbit_writes.space_pause.enabled": (TORRENT_JOBS_CARD, "Space pause", "Turn space pause on…",
                                        "I understand space pause stops downloading torrents on its own while free "
                                        "space is low and starts them again after"),
    "qbit_writes.category_moves.enabled": (TORRENT_JOBS_CARD, "Category moves", "Turn category moves on…",
                                           "I understand category moves change finished torrents' categories on "
                                           "their own"),
}
# 1.0.7: Keep it fixed (Settings → Rules → Keep it fixed), one switch per kind of fix: on, the keep-fixed job applies
# the same fix to what is newly wrong, by itself, capped a run. switch -> (label, what it does when on, the single fix
# it repeats, where that fix's Undo is)
KEEP_FIXED_CARD = "keep_fixed"
KEEP_FIXED_WHERE = "/settings?tab=rules&open=keep_fixed"
KEEP_FIXED_INFO = {
    "reject_blocklisted": (
        "Reject Blocklisted Torrent Hashes on new indexers",
        "turns on Reject Blocklisted Torrent Hashes While Grabbing for torrent indexers that have it off, at each run. "
        "On indexers from Prowlarr it doesn't last: Prowlarr sets it back on its next sync, and this switch then "
        "leaves them alone",
        "Apps → Turn it on…", "Apps → Changed from this page"),
    "prefer_torrent": (
        "Prefer torrent while there is no Usenet client",
        "sets delay profiles that prefer Usenet to prefer torrents, only in a library with no Usenet download "
        "client at all",
        "Apps → Prefer torrent…", "Apps → Changed from this page"),
    "date_fix_libraries": (
        "Date fix: add newly fed libraries",
        "adds a Plex, Jellyfin or Emby library that a Radarr or Sonarr library newly feeds to the libraries the date "
        "fix may change (this tool's own settings, with the old file kept under Config backups)",
        "the media server card's Libraries the date fix may change", "untick it on that list (it then stays off)"),
    "indexer_priorities": (
        "Indexer priorities from the scorecard",
        f"moves each Prowlarr indexer's priority toward the scorecard's suggestion once a week, at most "
        f"{arrtool.KEEP_FIXED_STEP} a week, skipping indexers whose priority was set by hand",
        "Indexers → Set the suggested priorities…", "Apps → Changed from this page"),
    "fake_4k_labels": (
        "Fake 4K labels",
        "sets files labeled 2160p whose video is smaller than 4K to their real size: the ones there now, oldest "
        f"found first, then new imports as they arrive, at most {arrtool.KEEP_FIXED_CAPS['fake_4k_labels']} a run",
        "To fix → 4K HDR → Set to 1080p…", "Activity log → Undo → Undo this run…"),
    "audio_language": (
        "No audio in your language, on titles first made in it",
        "gives files with no track in your language the low score, so the upgrade search replaces them: the ones "
        "there now, oldest found first, then new ones as they arrive, at most "
        f"{arrtool.KEEP_FIXED_CAPS['audio_language']} a run, only for titles whose original language is yours (never "
        "a title first made in another language)",
        "To fix → Audio language → Let the upgrade search replace it…", "Activity log → Undo → Undo this run…"),
}
for _k in arrtool.KEEP_FIXED_SWITCHES:
    PAGE_SWITCHES[f"keep_fixed.{_k}"] = (
        KEEP_FIXED_CARD, KEEP_FIXED_INFO[_k][0], "Turn on…",
        f"I understand Optimizearr then makes this change by itself, at most {arrtool.KEEP_FIXED_CAPS[_k]} a run, "
        "each with its undo")
# the Rules card each of these switches' words come from (a switch of a Files and checks card)
RULE_SWITCH_WORDS = {
    "queue_clean.slow_blocklist": (
        "on (the default): when queue cleaning removes a slow torrent, Radarr or Sonarr blocklists that release and "
        "searches for another at once. It matters only while Remove: slow and queue cleaning's removals are on. A title "
        "whose slow downloads never import isn't searched again after a few (the number under Grabs without an import, "
        f"counted over {arrtool.SLOW_LOOP_DAYS} days or more). A Usenet download is never blocklisted.",
        "off: a slow torrent only leaves the queue. Nothing is blocklisted and no new search starts, so the same release "
        "may come back."),
    "queue_clean.remove_imported_fakes": (
        "on: an episode that was imported over a day before it airs, and is a fake by its size, is deleted into Sonarr's Recycle "
        f"Bin by itself and its release blocklisted. At most {arrtool.EARLY_FAKES_DAY_MAX} a day, with a notification each time. "
        "Without a Recycle Bin in Sonarr, nothing is removed.",
        "off: such an episode is listed on To fix with a Remove this fake… button, and nothing is removed by itself."),
    "queue_clean.remove_left_behind": (
        "on: a stalled torrent that queue cleaning took off a queue but had to leave in qBittorrent is checked again at every run. "
        "Once nothing keeps it there and it has all its strikes and hours again, it is deleted with its data. Then its release is "
        "blocklisted and searched again. It works only while queue cleaning's removals and Removing torrents from the client are "
        "on and Leave alone past is over 0. What a version before 1.3.0 left there stays: remove that in qBittorrent.",
        "off: such a torrent stays in qBittorrent until you remove it. The Queue page lists it."),
    "leaving_soon.enabled": (
        "on: once its job, Leaving Soon sync, is on (Settings → Schedule), each sync adds the titles its rules pick to "
        "the collection in your media server. After the grace period the next plan on Changes lists them to be "
        "unmonitored. Deleting has its own button.",
        "off: nothing is picked and nothing is changed in a media server."),
    "sub_audit.low_score_real_groups": (
        "on: on To fix → Dubbed and Foreign-language titles with no subtitle, a file with a real release group gets "
        "Let the upgrade search replace…, and on Audio language one whose language you want is in it but not first "
        "gets Let the upgrade search find a copy with it first…, each press behind its own red confirm that lists "
        "every file.",
        "off: those rows offer Interactive Search and Search subtitles only (Audio language's, the media server "
        "setting). Their button explains how to turn this on and changes nothing."),
    "quarantine.cleanup_enabled": (
        "on: Storage → Quarantine offers Empty expired… for dated folders past the wait, each press behind its own red "
        "confirm.",
        "off: expired quarantine folders stay until you delete them by hand."),
    "integrity_scan.replace_corrupt": (
        "on: on To fix → Files that won't play, Replace file… is one red confirm that checks the scan's finding again, "
        "deletes the file through Radarr/Sonarr and searches for another copy.",
        "off: on To fix → Files that won't play, Replace file… is the usual two steps (delete the file, then search), "
        "each behind its own confirm."),
}


# one qBittorrent server's buttons, several qBittorrents (the switch writer_switch's forms name with a server field):
# the qBittorrent named qbit keeps qbit_writes.enabled; every other one its own `writes`, off until its own danger
# confirm. Like PAGE_SWITCHES, never set by an agent (AGENTS.md rule 8)
QBIT_SERVER_SWITCH = "qbit.writes"


def switch_spec(f):
    """(card, label, button word, the tick box's words) of a writer_switch form: a PAGE_SWITCHES switch, or one
    qBittorrent server's (QBIT_SERVER_SWITCH with a server name other than qbit, a fixed shape ending in \\Z); None
    for anything else"""
    sw = (f or {}).get("switch")
    if sw in PAGE_SWITCHES:
        return PAGE_SWITCHES[sw]
    sv = (f or {}).get("server")
    if sw == QBIT_SERVER_SWITCH and isinstance(sv, str) and arrtool.QBIT_SERVER_RX.match(sv) and sv != "qbit":
        return ("qbit", f"qBittorrent {sv}'s buttons", f"Turn qBittorrent {sv} buttons on…",
                f"I understand the qBittorrent {sv} buttons can remove torrents and delete their files, each after "
                "its own confirm")
    return None


def switch_form_on(cfg, f):
    """whether the switch a writer_switch form names is on now"""
    if f.get("switch") in PAGE_SWITCHES:
        return page_switch_on(cfg, f["switch"])
    sv = arrtool.qbit_server_conf(cfg or {}, f.get("server")) if f.get("switch") == QBIT_SERVER_SWITCH else None
    return bool(sv and sv.get("writes") is True)


def page_switch_on(cfg, switch):
    """a PAGE_SWITCHES switch as the tool reads it (queue_clean.remove_from_client is on unless set false)"""
    blk, key = switch.split(".", 1)
    return _switch_on(cfg or {}, blk, key)


def torrent_job_clients(cfg, job):
    """1.3.0 (F19-6): the torrent clients with their buttons on that this job can change ([id]): category moves leave out
    Transmission, which has no categories"""
    try:
        kinds = list(arrtool.qbit_writes_conf(cfg or {})["kinds"])
    except (TypeError, ValueError, AttributeError):
        return []
    return [k for k in kinds if job != "qbit-category" or not arrtool.torrent_can(arrtool.id_kind(k), "category")]


def category_circle_words(cfg):
    """why the category rules move nothing (they go in a circle), or "" """
    try:
        return arrtool.category_moves_circle_words(arrtool.category_moves_conf(cfg or {})["rules"])
    except (TypeError, ValueError, AttributeError):
        return ""


def writer_switch_mutation(f, cfg):
    """Settings → Integrations / Rules: Turn … on… / Turn off… for one PAGE_SWITCHES switch. Only that one key; the
    confirm, backup and model check are the usual config save's. -> (mutate, what)"""
    sw, want = f.get("switch"), f.get("enabled")
    if switch_spec(f) is None:
        raise ValueError("no such switch")
    if want not in ("on", "off"):
        raise ValueError("enabled: on or off")
    if sw == QBIT_SERVER_SWITCH:
        return qbit_server_switch_mutation(f["server"], want, cfg)
    blk, key = sw.split(".", 1)
    if (cfg or {}).get(blk) is not None and not isinstance(cfg.get(blk), dict):
        raise ValueError(f"{blk} is not a block in the config: edit it in instances.json")
    sub = key.split(".")[0] if "." in key else None
    if sub and isinstance((cfg or {}).get(blk), dict) and cfg[blk].get(sub) is not None and \
            not isinstance(cfg[blk].get(sub), dict):
        raise ValueError(f"{blk}.{sub} is not a block in the config: edit it in instances.json")
    if sub == "category_moves" and want == "on" and not arrtool.category_moves_conf(cfg or {})["rules"]:
        raise ValueError("category moves stay off: there is no rule yet, so nothing would move. Add one first (Settings → Rules → "
                         "Torrent jobs → Category moves)")
    circle = category_circle_words(cfg) if sub == "category_moves" and want == "on" else ""
    if circle:
        raise ValueError(f"category moves stay off: {circle}")

    def mutate(c):
        b = c.get(blk) if isinstance(c.get(blk), dict) else {}
        if sub:
            # a torrent job's switch (qbit_writes.mover_pause.enabled): only that one key of its own block
            inner = b.get(sub) if isinstance(b.get(sub), dict) else {}
            inner[key.split(".", 1)[1]] = want == "on"
            b[sub] = inner
        else:
            b[key] = want == "on"
        c[blk] = b
    lbl = PAGE_SWITCHES[sw][1]
    return mutate, f"{lbl} " + ("ON (only by its button and danger confirm)" if want == "on" else "OFF")


def qbit_server_switch_mutation(server, want, cfg):
    """one qBittorrent server's buttons (several qBittorrents): its `writes` key only, every other key and server
    kept. The server is one of the list's names in the config (not qbit, whose switch is qbit_writes.enabled)"""
    if not arrtool.block_is_list(cfg or {}, "qbit"):
        raise ValueError("qBittorrent is one server: its buttons are Turn qBittorrent buttons on…")
    names = [x["name"] for x in arrtool.block_confs(cfg, "qbit")]
    if server not in names or len(names) != len(arrtool.block_raw(cfg, "qbit")):
        raise ValueError(f"qBittorrent: no server named {server} in the config (changed since this page was drawn): "
                         "reload the page; nothing was changed")
    if server == "qbit":
        raise ValueError("qBittorrent qbit's buttons are Turn qBittorrent buttons on… (qbit_writes.enabled)")
    i = names.index(server)

    def mutate(c):
        ents = arrtool.block_raw(c, "qbit")      # the same dicts as the config's list: the one entry is changed
        if [x["name"] for x in arrtool.block_confs(c, "qbit")] != names or not isinstance(ents[i], dict):
            raise ValueError("qBittorrent: the servers changed since this page was drawn: nothing was changed")
        ents[i]["writes"] = want == "on"
    return mutate, f"qBittorrent {server}'s buttons " + ("ON (only by its button and danger confirm)" if want == "on"
                                                         else "OFF")


def render_qbit_server_switch(server, on, auth=True):
    """one qBittorrent server's buttons switch in its row (several qBittorrents): its state in words and the one button
    (on is a danger confirm)"""
    word = switch_spec({"switch": QBIT_SERVER_SWITCH, "server": server})[2]
    btn = ("" if not auth else post_form(CONFIG_POST, {"section": "writer_switch", "switch": QBIT_SERVER_SWITCH,
                                                       "server": server, "enabled": "off" if on else "on"},
                                         "Turn off…" if on else word, "small" if on else WRITER_ON_BTN))
    what = (f"on: To fix, Storage and the Queue page offer the torrent buttons for qBittorrent {server}'s torrents, "
            "each behind its own confirm, and the torrent jobs act on them too." if on else
            f"off: no button or job changes a qBittorrent {server} torrent (they are read for the reports only).")
    return (f"<div class=wswitch id='sw-qbit-writes-{_e(server)}'><p><b>qBittorrent {_e(server)}'s buttons</b> are "
            f"{_e(what)}</p>" + (f"<div>{btn}</div>" if btn else "") + "</div>")


def torrent_off_words(cfg):
    """(what is off, where it is turned on): qBittorrent's own words when it is the only torrent client set up"""
    if any(isinstance((cfg or {}).get(k), dict) for k in arrtool.TORRENT_WRITE_KINDS):
        return "the torrent buttons are off", TORRENT_SWITCH_WHERE
    return "qBittorrent's buttons are off", QBIT_SWITCH_WHERE


def _qbit_jobs_waiting(cfg, kind="qbit"):
    """the torrent jobs that start writing on their own once this client's buttons are on: [label]. 4-2: a job
    whose write the client can't do (tags in Deluge and rTorrent, categories in Transmission) is left out"""
    try:
        jobs = service_config(cfg or {})["jobs"]
    except ValueError:
        return []
    qw = (cfg or {}).get("qbit_writes") if isinstance((cfg or {}).get("qbit_writes"), dict) else {}
    out = []
    for n in ("qbit-tag", "qbit-signals", "qbit-category"):
        spec = jobs.get(n) or {}
        if arrtool.torrent_can(kind, "category" if n == "qbit-category" else "tags"):
            continue
        if spec.get("enabled") is True and spec.get("apply") is True and \
                (n != "qbit-category" or _switch_on(cfg, "qbit_writes", "category_moves.enabled")):
            out.append(job_label(n)[0])
    for n, sub in (("mover-pause", "mover_pause"), ("space-pause", "space_pause")):
        if (jobs.get(n) or {}).get("enabled") is True and isinstance(qw.get(sub), dict) and \
                qw[sub].get("enabled") is True:
            out.append(job_label(n)[0])
    return out


# what each client's buttons can't do, said on its switch's confirm (arrtool.TORRENT_CANT)
CLIENT_SWITCH_LACKS = {
    "transmission": "Transmission has no categories, so category moves leave its torrents alone.",
    "deluge": "Deluge has no tags (its one label is the category), so Tag by tracker, Tag obsolete and the signal "
              "tags leave its torrents alone.",
    "rtorrent": "rTorrent can't delete files: Remove with files moves them into the quarantine when quarantine is on, "
                "and is not offered otherwise. Before removing a torrent it checks that rTorrent is set to leave the "
                "files on disk, and refuses if it can't tell. It has no tags and no seed limit per torrent, so "
                "tagging and Seed without limit leave its torrents alone."}
CONFIG_SAVED_DETAIL = ("Saved in Optimizearr's own settings. The old file is kept under Settings → General → Config "
                       "backups (<code>state/config-backups</code>).")


def client_switch_confirm_text(kind, want, cfg):
    """Turn Transmission / Deluge / rTorrent buttons on… or off…: the same buttons and jobs as qBittorrent's, in that
    client, under the same qbit_writes policy"""
    name = arrtool.DL_CLIENT_LABELS[kind]
    if want != "on":
        return (f"<h2>Turn {name}'s buttons off?</h2>" + confirm_lines(
            does=f"The torrent buttons go away for {name}'s torrents, and the torrent jobs leave them alone.",
            keeps=f"Nothing changes in {name}, and what a button or job already did stays done.",
            undo="turn the buttons on again here at any time.", detail=CONFIG_SAVED_DETAIL))
    jobs = _qbit_jobs_waiting(cfg, kind)
    cap = _int(arrtool.qbit_writes_conf(cfg or {}).get("max_per_confirm"))
    files = ("Remove with files moves a torrent's downloaded files into the quarantine (only with quarantine on: "
             "rTorrent itself can't delete files), so Move back… can bring them back." if kind == "rtorrent"
             else f"Remove with files deletes a torrent's downloaded files in {name} (into the quarantine when "
                  "quarantine is on, so Move back… can bring them back).")
    return (f"<h2>Turn {name}'s buttons on?</h2><p>{name}'s torrents get the same buttons as qBittorrent's on To fix → "
            "Storage ideas and Storage (Remove…, Remove with files…, Recheck…, Skip files…, Start the torrents paused…), and "
            "the torrent jobs that are on act on them too. Nothing changes in "
            f"{name} by turning this on.</p>" + confirm_lines(
                does=f"Every press is yours: each button has its own confirm page listing each torrent, at most {cap} "
                     "a press. It follows the same limits as qBittorrent's buttons. " + files,
                keeps="Files another torrent also uses (a cross-seed) and Usenet downloads are never deleted. "
                      + _e(CLIENT_SWITCH_LACKS[kind]),
                undo="turn the buttons off here at any time. What a button or job already did stays done (the "
                     "Activity log lists each change).",
                detail="The rules are the <code>qbit_writes</code> block of the config file "
                       "(docs/download-clients.md). " + CONFIG_SAVED_DETAIL)
            + ("<p class=bad>These jobs are on and set to change things, so they start changing " + _e(name) + " at their "
               "next run: " + _e(", ".join(jobs)) + ".</p>" if jobs else ""))


def writer_switch_confirm_text(sw, want, cfg, server=None, preview=None, backlog=None, also=()):
    """the switch's confirm: on is what becomes possible, what is never touched and the undo; off is plain. server:
    one qBittorrent server's switch (QBIT_SERVER_SWITCH). preview: mover pause's dry run (Service.mover_pause_preview).
    also: lines on what the same save brings with it (bulk_remove_starts)"""
    if also:
        return writer_switch_confirm_text(sw, want, cfg, server, preview, backlog) + "".join(f"<p>{_e(x)}</p>" for x in also)
    if sw == QBIT_SERVER_SWITCH:
        return qbit_server_switch_confirm_text(server, want, cfg)
    if sw.startswith("keep_fixed."):
        return keep_fixed_confirm_text(sw.split(".", 1)[1], want, cfg, backlog=backlog)
    if sw in RULE_SWITCH_WORDS:
        return rule_switch_confirm_text(sw, want, cfg)
    if sw in TORRENT_JOB_SWITCH_WORDS:
        return torrent_job_switch_confirm_text(sw, want, cfg, preview)
    if sw.endswith(".writes") and sw.split(".")[0] in arrtool.TORRENT_WRITE_KINDS:
        return client_switch_confirm_text(sw.split(".")[0], want, cfg)
    if sw == "qbit_writes.enabled":
        if want != "on":
            return ("<h2>Turn qBittorrent's buttons off?</h2>" + confirm_lines(
                does="The qBittorrent buttons on To fix, Storage and the Queue page go away, and the torrent jobs "
                     "leave qBittorrent's torrents alone.",
                keeps="Nothing changes in qBittorrent, and what a button or job already did stays done.",
                undo="turn the buttons on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        jobs = _qbit_jobs_waiting(cfg)
        cap = _int(arrtool.qbit_writes_conf(cfg or {}).get("max_per_confirm"))
        return ("<h2>Turn qBittorrent's buttons on?</h2><p>Torrents on To fix → Storage ideas, Storage and the Queue "
                "page get qBittorrent buttons (Remove…, Remove with files…, Start them now…). Nothing changes in "
                "qBittorrent by turning this on.</p>" + confirm_lines(
                    does=f"Every press is yours: each button has its own confirm page listing each torrent, at most "
                         f"{cap} a press. Remove with files deletes a torrent's downloaded files (into the "
                         "quarantine when quarantine is on, so Move back… can bring them back). The torrent jobs "
                         "(tags, category moves, mover pause, space pause) change qBittorrent only with this on "
                         "(another client's switch lets them change that client). Each keeps its own switch on "
                         "Settings → Schedule.",
                    keeps="Files another torrent also uses (a cross-seed) and Usenet downloads "
                          "(usenet/complete, usenet/incomplete) are never deleted.",
                    undo="turn the buttons off here at any time. What a button or job already did stays done (the "
                         "Activity log lists each change).", detail=CONFIG_SAVED_DETAIL)
                + ("<p class=bad>These jobs are on and set to change things, so they start changing qBittorrent at their "
                   "next run: " + _e(", ".join(jobs)) + ".</p>" if jobs else ""))
    if want != "on":
        return ("<h2>Keep removed torrents in the client?</h2>" + confirm_lines(
            does="When queue cleaning removes a stuck torrent from the queue, the torrent and its files stay in the "
                 "torrent client.",
            keeps="Nothing changes in any app, and torrents removed earlier stay removed.",
            undo="turn the removal back on here at any time.", detail=CONFIG_SAVED_DETAIL))
    on_now = queue_removals_on(cfg)
    return ("<h2>Remove torrents from the client too, with their files?</h2><p>When queue cleaning removes a stuck "
            "torrent from the queue, Radarr/Sonarr then removes it from the torrent client <b>and deletes its downloaded "
            "files</b>.</p>" + confirm_lines(
                does="Queue cleaning's removals also delete the torrent's files, but only for torrents nothing else "
                     "uses.",
                keeps="A cross-seed (another torrent shares its files), a private tracker's torrent and a torrent "
                      "below its seed goal stay in the client, and only the queue record goes. Usenet data is never "
                      "deleted.",
                undo="none for files already deleted: the torrent client deletes them, outside any recycle bin. "
                     "Turn this off here at any time to stop it for the next run.", detail=CONFIG_SAVED_DETAIL)
            + ("<p class=bad>Queue cleaning's removals are on: from its next run, each torrent it removes has its "
               "files deleted.</p>" if on_now else
               "<p>Queue cleaning's removals are off (Settings → Schedule → Queue cleaning), so nothing is deleted "
               "until you turn them on there.</p>"))


# E35: what mover.py is, said where it is named (the mover moves new files from the cache pool to the array)
MOVER_SCRIPT_LINES = (
    "The mover is Unraid's job that moves new files from the fast cache pool to the array.",
    "A mover user script (for example qbit_manage's mover.py, a script that pauses torrents and runs the mover, in "
    "User Scripts) may run it on its own schedule.",
    "Unraid's mover schedule (Settings → Scheduler → Mover) may then be weekly or off.",
    "Mover pause would then stop torrents at the wrong time.",
    "Mover pause follows Unraid's schedule, or the Mover's schedule field here: set it to when the mover really runs.",
    "Stop the script's own torrent pausing too, so they don't fight.")
MOVER_SCRIPT_WORDS = " ".join(MOVER_SCRIPT_LINES)


def mover_script_html():
    """the mover note one fact a line (round 2: it was one six-clause paragraph)"""
    return "".join(f"<span class=ln>{_e(x)}</span>" for x in MOVER_SCRIPT_LINES)


# the mover pause form's fields (section mover_pause): (form field, key in qbit_writes.mover_pause, label, help).
# Never "enabled": that is its own switch (PAGE_SWITCHES) behind a red confirm
MOVER_PAUSE_FIELDS = (("mp_lead_minutes", "lead_minutes", "Stop torrents this long before the mover (minutes)"),
                      ("mp_max_per_run", "max_per_run", "Most torrents stopped a run"),
                      ("mp_max_pause_hours", "max_pause_hours", "Start them again after at most (hours)"))
MOVER_PAUSE_FORM_KEYS = frozenset({"section", "confirmed", "cfg_stamp", "mp_cache_map", "mp_schedule"} |
                                  {k for k, _c, _l in MOVER_PAUSE_FIELDS})
_CRON_RX = re.compile(r"^[0-9*/,-]{1,40}( [0-9*/,-]{1,40}){4}\Z")


def cron_said(mp):
    """the mover's schedule as a mover_pause block has it, with single spaces"""
    return " ".join(str((mp if isinstance(mp, dict) else {}).get("schedule") or "").split())


def mover_lead_short_words(mp, jobs=None):
    """1.3.0 (F19-5): the job looks every 15 minutes (or as its row on Schedule says), so a shorter lead time can fall between
    two looks -> why that matters, or "" """
    every = arrtool.job_every_hours(((jobs if isinstance(jobs, dict) else {}).get("mover-pause")) or {}) or 0.25
    every, lead = round(every * 60), arrtool.mover_pause_conf({"qbit_writes": {"mover_pause": mp}})["lead_minutes"]
    return "" if lead >= every else (f"{lead} minutes is shorter than the {every} minutes between two looks, so on some nights "
                                     f"the mover starts without a look and no torrent is stopped. Use {every} or more.")


def mover_pause_mutation(f, cfg):
    """Settings → Rules → Torrent jobs → Mover pause -> (mutate, what): only qbit_writes.mover_pause's cache_map,
    lead_minutes, max_per_run, max_pause_hours and schedule; never enabled (its own switch), never another key. Blank
    takes a key out (its default)"""
    extra = sorted(str(k) for k in f if k not in MOVER_PAUSE_FORM_KEYS)
    if extra:
        raise ValueError("the mover pause form sets only its own fields: " + ", ".join(extra[:5])
                         + " refused; nothing was changed")
    qw = (cfg or {}).get("qbit_writes")
    if qw is not None and not isinstance(qw, dict) or isinstance(qw, dict) and qw.get("mover_pause") is not None \
            and not isinstance(qw.get("mover_pause"), dict):
        raise ValueError("qbit_writes.mover_pause isn't the usual shape: edit it in the config file")
    want = {}
    if "mp_cache_map" in f:
        want["cache_map"] = parse_path_map(f.get("mp_cache_map"), "Cache map") or None
    for fk, key, label in MOVER_PAUSE_FIELDS:
        if fk not in f:
            continue
        raw = str(f.get(fk) or "").strip().replace(",", "")
        if not raw:
            want[key] = None
            continue
        lo, hi = arrtool.MOVER_PAUSE_LIMITS[key]
        if not re.match(r"^\d{1,6}\Z", raw) or not lo <= int(raw) <= hi:
            raise ValueError(f"{label}: a whole number from {lo} to {hi}")
        want[key] = int(raw)
    if "mp_schedule" in f:
        sc = " ".join(str(f.get("mp_schedule") or "").split())
        if sc and (not _CRON_RX.match(sc) or arrtool.cron_fields(sc) is None):
            raise ValueError("The mover's schedule: five cron fields, e.g. 40 3 * * * (blank: read Unraid's own)")
        if sc and sc != cron_said((qw or {}).get("mover_pause")) and cron_next(sc, datetime.datetime.now()) is None:
            raise ValueError(f"The mover's schedule: {sc} never comes: {CRON_NEVER_WORDS}")
        want["schedule"] = sc or None
    if not want:
        raise ValueError("nothing to save: fill in a field; nothing was changed")
    cur = ((qw or {}).get("mover_pause") or {}) if isinstance(qw, dict) else {}
    changed = [k for k, v in want.items() if cur.get(k) != v and not (v is None and k not in cur)]
    if not changed:
        raise NothingToSave()

    words = {"cache_map": "cache map", "lead_minutes": "lead time", "max_per_run": "most a run",
             "max_pause_hours": "longest hold", "schedule": "the mover's schedule"}
    short = want.get("lead_minutes") and mover_lead_short_words(
        {"lead_minutes": want["lead_minutes"]}, ((cfg or {}).get("service") or {}).get("jobs"))
    return torrent_job_set("mover_pause", want), "mover pause's " + ", ".join(words[k] for k in changed) + " (it stays " + (
        "on" if isinstance(cur, dict) and cur.get("enabled") is True else "off") + ": its switch is its own button)" + (
        f". {short}" if short else "")


SPACE_PAUSE_FIELDS = (("sps_below", "pause_below_gb", "Stop downloads below this much free space (GB)"),
                      ("sps_above", "resume_above_gb", "Start them again above (GB)"))
CATEGORY_RULES_MAX = 50
_CATEGORY_FIELD_RX = re.compile(r"^cm_(from|to|hours)_(\d{1,2})\Z")


def torrent_job_block(cfg, sub):
    """qbit_writes.<sub> as saved ({} when not set); refused when it isn't the usual shape"""
    qw = (cfg or {}).get("qbit_writes")
    b = qw.get(sub) if isinstance(qw, dict) else None
    if qw is not None and not isinstance(qw, dict) or b is not None and not isinstance(b, dict):
        raise ValueError(f"qbit_writes.{sub} isn't the usual shape: edit it in the config file")
    return b or {}


def torrent_job_set(sub, want):
    """-> mutate(cfg) that sets these keys of qbit_writes.<sub> (None: takes one out) and keeps every other"""
    def mutate(c):
        q = c.get("qbit_writes") if isinstance(c.get("qbit_writes"), dict) else collections.OrderedDict()
        b = q.get(sub) if isinstance(q.get(sub), dict) else collections.OrderedDict()
        for k, v in want.items():
            if v is None:
                b.pop(k, None)
            else:
                b[k] = v
        q.pop(sub, None) if not b else q.update({sub: b})
        c.pop("qbit_writes", None) if not q else c.update(qbit_writes=q)
    return mutate


def _stays_words(cur):
    return f" (it stays {'on' if cur.get('enabled') is True else 'off'}: its switch is its own button)"


def space_pause_mutation(f, cfg):
    """1.3.0 (F19-7): Settings → Rules → Torrent jobs → Space pause -> (mutate, what): only pause_below_gb, resume_above_gb and
    path of qbit_writes.space_pause; never enabled (its own switch). Blank takes a key out (its default)"""
    extra = sorted(str(k) for k in f if k not in {"section", "confirmed", "cfg_stamp", "sps_path"} | {x[0] for x in SPACE_PAUSE_FIELDS})
    if extra:
        raise ValueError(f"the space pause form sets only its own fields: {', '.join(extra[:5])} refused; nothing was changed")
    cur, want = torrent_job_block(cfg, "space_pause"), {}
    for fk, key, label in SPACE_PAUSE_FIELDS:
        raw = str(f.get(fk) or "").strip().replace(",", "")
        if fk in f and raw and (not re.match(r"^\d{1,6}(\.\d{1,2})?\Z", raw) or not 1 <= float(raw) <= 100000):
            raise ValueError(f"{label}: a number from 1 to 100,000")
        if fk in f:
            want[key] = None if not raw else int(float(raw)) if float(raw).is_integer() else float(raw)
    if "sps_path" in f:
        p = str(f.get("sps_path") or "").strip()
        if p and (not p.startswith("/") or ".." in p.split("/") or len(p) > 300):
            raise ValueError("Download folder: a full path as this container sees it, e.g. /host/media/downloads")
        want["path"] = p or None
    now = {**arrtool.SPACE_PAUSE_DEFAULTS, **{k: v for k, v in {**cur, **want}.items() if v is not None}}
    if not now["resume_above_gb"] > now["pause_below_gb"]:
        raise ValueError(f"Start them again above ({now['resume_above_gb']:g} GB) must be more than the free space it stops "
                         f"downloads below ({now['pause_below_gb']:g} GB): with no gap it would stop and start them all the time")
    names = {"pause_below_gb": "the free space it stops below", "resume_above_gb": "the free space it starts above",
             "path": "download folder"}
    changed = [k for k, v in want.items() if cur.get(k) != v]
    if not changed:
        raise NothingToSave()
    return torrent_job_set("space_pause", want), "space pause's " + ", ".join(names[k] for k in changed) + _stays_words(cur)


def category_moves_mutation(f, cfg):
    """1.3.0 (F19-7): Settings → Rules → Torrent jobs → Category moves -> (mutate, what): only qbit_writes.category_moves.rules,
    one row each (from, to, hours). A row with both names blank is taken out; a rule's trackers, which have no field, stay.
    Never enabled (its own switch)"""
    extra = sorted(str(k) for k in f if k not in ("section", "confirmed", "cfg_stamp", "cm_n") and not _CATEGORY_FIELD_RX.match(str(k)))
    if extra:
        raise ValueError(f"the category moves form sets only its own fields: {', '.join(extra[:5])} refused; nothing was changed")
    cur = torrent_job_block(cfg, "category_moves")
    old = cur.get("rules") or []
    if not isinstance(old, list) or not all(isinstance(r, dict) for r in old):
        raise ValueError("The category rules aren't the usual shape: edit them in the config file")
    if str(f.get("cm_n")) != str(len(old)):
        raise ValueError("The category rules changed since this page was drawn: reload it; nothing was changed")
    rows = sorted({int(m.group(2)) for m in map(_CATEGORY_FIELD_RX.match, map(str, f)) if m} | set(range(len(old))))
    rules = []
    for i in rows:
        r = dict(old[i]) if i < len(old) else {}
        if f"cm_from_{i}" not in f and i < len(old):
            rules.append(r)                              # not on the form: kept as it is
            continue
        a, b, h = (str(f.get(f"cm_{k}_{i}") or "").strip() for k in ("from", "to", "hours"))
        if not a and not b:
            continue
        for v in (a, b):
            if not arrtool._QB_CATEGORY.match(v) or ".." in v:
                raise ValueError(f"Rule {i + 1}: fill in both categories, each as the torrent client names it (letters, digits, "
                                 "space . _ / -)")
        if a == b:
            raise ValueError(f"Rule {i + 1}: from and to are the same category")
        if h and (not h.isdigit() or int(h) > 8760):
            raise ValueError(f"Rule {i + 1}: hours is a whole number from 0 to 8760")
        r.update({"from": a, "to": b})
        r.pop("min_hours", None)
        rules.append(dict(r, min_hours=int(h)) if h else r)
    if len(rules) > CATEGORY_RULES_MAX:
        raise ValueError(f"At most {CATEGORY_RULES_MAX} category rules")
    plain = [r["from"] for r in rules if not r.get("trackers")]
    twice = sorted({x for x in plain if plain.count(x) > 1})
    if twice:
        raise ValueError(f"Two rules start from {twice[0]}: a category can move to one place only")
    circle = arrtool.category_moves_circle(rules)
    if circle:
        raise ValueError(f"The rules go in a circle ({circle}): each run would move the same torrents again. Take one of them out")
    if rules == old:
        raise NothingToSave()
    return torrent_job_set("category_moves", {"rules": rules or None}), (
        f"category moves' rules ({len(rules) or 'none'})" + _stays_words(cur))


def cache_map_suggestion(state_dir, cfg, pools):
    """{client path: the same folder on the cache pool as this container sees it} for a blank cache map: each torrent
    client folder line (its Folders, else their suggestion) whose folder under the media share is also on a pool
    (<pool>/<rest> or <pool>/<share>/<rest>, exactly one found). {} when it can't be told"""
    det = read_json_or_none(os.path.join(state_dir, arrtool.FOLDER_DETECT_REPORT)) if isinstance(state_dir, str) \
        else None
    cl = (det or {}).get("clients") if isinstance(det, dict) else None
    out = collections.OrderedDict()
    for _cid, x in (cl or {}).items() if isinstance(cl, dict) else ():
        if not isinstance(x, dict):
            continue
        pm = x.get("set") if isinstance(x.get("set"), dict) and x.get("set") else x.get("proposal")
        for left, right in (pm or {}).items() if isinstance(pm, dict) else ():
            if not isinstance(right, str) or left in out:
                continue
            rest = next((right[len(r.rstrip("/")):].strip("/") for r in arrtool.FOLDER_ROOTS
                         if arrtool._under(right, [r])), None)
            if rest is None:
                continue
            found = []
            for p in pools or []:
                base = str(p.get("path") or "")
                if not base:
                    continue
                cands = [base.rstrip("/") + ("/" + rest if rest else "")]
                try:
                    cands += [base.rstrip("/") + "/" + n + ("/" + rest if rest else "")
                              for n in sorted(os.listdir(base))[:60] if not n.startswith(".")]
                except OSError:
                    pass
                found += [c for c in cands if container_readable(c)]
            if len(found) == 1:
                out[str(left)] = found[0]
    return out


def torrent_job_card(cid, name, pill, what, body, opened, both=""):
    """one card of Settings → Rules → Torrent jobs: a summary with its pill and Edit, the body folded. both: its switch and
    its job in one line (split_state_line)"""
    body = (f"<p>{both}</p>" if both else "") + body
    return (f"<details class=icard id={cid}{' open' if opened else ''}><summary><span class=iname>{_e(name)}</span>{pill}"
            f"<span class='btn small iact'>Edit</span>{ICARD_CLOSE}<span class=iwhat>{_e(what)}</span></summary>{body}</details>")


def space_pause_card(v, qw, on):
    """1.3.0 (F19-7): space pause's three fields; its switch stays under On or off"""
    sp = qw.get("space_pause") if isinstance(qw.get("space_pause"), dict) else {}
    path, d = sp.get("path"), arrtool.SPACE_PAUSE_DEFAULTS
    seen = "" if not path else (f"<p class=ok>{_e(path)} exists ✓</p>" if container_readable(str(path)) else
                                f"<p class=warn>This container can't see {_e(path)}, so it can't tell how much space is free and "
                                "stops nothing.</p>")
    nums = "".join(f"<label>{_e(label)} <input name={fk} inputmode=decimal pattern='[0-9.,]+' class=w5 "
                   f"value='{_e('' if sp.get(key) is None else sp.get(key))}'{default_placeholder(d[key])}></label>"
                   for fk, key, label in SPACE_PAUSE_FIELDS)
    form = ("<form method=post action='/settings/config' class=stackform><input type=hidden name=section value=space_pause>" + nums
            + f"<label>Download folder, as this container sees it <input name=sps_path size=32 maxlength=300 value='{_e(path or '')}' "
              "placeholder='qBittorrent&#39;s own answer (default)'>"
            + help_line("Blank asks qBittorrent how much space is free. With several qBittorrents, or with another torrent client "
                        "only, it needs this folder.")
            + "</label>" + seen + _pw_field() + "<div class=saverow><button>Save space pause…</button></div></form>")
    return torrent_job_card(
        "space-pause", "Space pause", on_off_pill(on), "Stops the torrents that are downloading while the disk is nearly full, and "
        "starts them again once there is room.",
        help_list(["Seeding, finished and forced torrents are left alone, and so are Usenet downloads.",
                   "It starts only the torrents it stopped."]) + form, v_open_card() == "space_pause",
        split_state_line(on, "space-pause", v.get("jobs")))


def category_moves_card(v, qw, on):
    """1.3.0 (F19-7): category moves' rules, a row each and two blank ones; its switch stays under On or off"""
    cm = qw.get("category_moves") if isinstance(qw.get("category_moves"), dict) else {}
    rules = cm.get("rules") or []
    what = ("Moves a finished torrent to another category, for example the one your seeding limits use, once Radarr or Sonarr has "
            "imported it.")
    pill = on_off_pill(on) + ("" if rules else " <span class='pill p-find'>no rules yet</span>")
    opened = v_open_card() == "category_moves" or (on and not rules)
    if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
        return torrent_job_card("category-moves", "Category moves", pill, what, "<p class=warn>The saved rules aren't the usual shape: "
                                "edit them in the config file (<code>qbit_writes.category_moves.rules</code>).</p>", opened)
    known = [str(x) for x in v.get("torrent_categories") or [] if arrtool._QB_CATEGORY.match(str(x))][:200]
    dl = "<datalist id=torrent-cats>" + "".join(f"<option value='{_e(x)}'>" for x in known) + "</datalist>" if known else ""
    lst = " list=torrent-cats" if known else ""
    wait = cm.get("min_hours") if isinstance(cm.get("min_hours"), int) else arrtool.CATEGORY_MOVES_DEFAULTS["min_hours"]
    rows = ""
    for i, r in enumerate((rules + [{}, {}])[:max(CATEGORY_RULES_MAX, len(rules))]):
        trk = r.get("trackers") if isinstance(r.get("trackers"), list) else []
        cell = "".join(
            f"<td><input name=cm_{k}_{i}{lst} maxlength=64 size=16 aria-label='Rule {i + 1}: {w}' value='{_e(r.get(k) or '')}'>"
            + (f"<div class=mut>only from {_e(', '.join(map(str, trk[:5])))}</div>" if trk and k == "from" else "") + "</td>"
            for k, w in (("from", "from category"), ("to", "to category")))
        rows += (f"<tr>{cell}<td><input name=cm_hours_{i} type=number min=0 max=8760 class=w5 aria-label='Rule {i + 1}: hours after it "
                 f"finished' value='{_e('' if r.get('min_hours') is None else r.get('min_hours'))}'{default_placeholder(wait)}></td></tr>")
    form = ("<form method=post action='/settings/config' class=stackform><input type=hidden name=section value=category_moves>"
            f"<input type=hidden name=cm_n value={len(rules)}>{dl}<table class=catrules><tr><th>From category</th><th>To category</th>"
            f"<th>Hours after it finished</th></tr>{rows}</table>"
            + help_line("Empty both names to take a rule out. Both categories must exist in the torrent client: it never makes one.")
            + _pw_field() + "<div class=saverow><button>Save category rules…</button></div></form>")
    return torrent_job_card("category-moves", "Category moves", pill, what, help_list(
        ["A torrent an app still has in its queue is left alone.", "So is one whose files would move with it, or are shared with "
         "another torrent.", "Transmission has no categories."]) + form, opened,
        split_state_line(on, "qbit-category", v.get("jobs")))


def on_off_pill(on):
    return "<span class='pill p-ok'>On</span>" if on else "<span class='pill p-mut'>Off</span>"


def render_torrent_jobs(v):
    """1.0.7: Settings → Rules → Torrent jobs: mover pause's settings (its cache map pre-filled from what was found,
    each folder checked here), 1.3.0: space pause's and category moves' too, then the three torrent jobs' switches, each
    on behind its own red confirm"""
    qw = v.get("qbit_writes") if isinstance(v.get("qbit_writes"), dict) else {}
    mp = qw.get("mover_pause") if isinstance(qw.get("mover_pause"), dict) else {}
    sw = v.get("switches") or {}
    cmap = mp.get("cache_map") if isinstance(mp.get("cache_map"), dict) else {}
    sug = v.get("cache_map_sug") if isinstance(v.get("cache_map_sug"), dict) else {}
    shown = cmap or sug
    checks = ""
    if cmap:
        checks = "<ul class=fcheck>" + "".join(
            f"<li><code>{_e(k)} = {_e(r)}</code>: " + ("<span class=ok>exists ✓</span>" if container_readable(str(r))
                                                     else f"<span class=warn>this container can't see {_e(r)}: "
                                                          "nothing under it will be stopped</span>") + "</li>"
            for k, r in list(cmap.items())[:50] if not str(k).startswith("_")) + "</ul>"
    lead = ("" if cmap else
            f"<p class=help>From the torrent client's folders and the pools this container sees: <code>"
            f"{_e(path_map_text(sug))}</code> <span class=mut>(filled in below: press Save mover pause… to keep "
            "it)</span></p>" if sug else
            "<p class=warn>No cache map yet: with it empty, mover pause stops nothing. Each line is a folder as the "
            "torrent client names it = the same folder on the cache pool, as this container sees it.</p>")
    d = arrtool.MOVER_PAUSE_DEFAULTS
    nums = "".join(
        f"<label>{_e(label)} <input name={fk} type=number min={arrtool.MOVER_PAUSE_LIMITS[key][0]} "
        f"max={arrtool.MOVER_PAUSE_LIMITS[key][1]} class=w5 value='{_e('' if mp.get(key) is None else mp.get(key))}'"
        f"{default_placeholder(d[key])}></label>" for fk, key, label in MOVER_PAUSE_FIELDS)
    short = mover_lead_short_words(mp, v.get("jobs"))
    # C25 (1.0.8): labels over their fields (as the Rules cards above), not long right-aligned labels beside them
    form = ("<form method=post action='/settings/config' class=stackform><input type=hidden name=section value=mover_pause>"
            "<label>Cache map: the torrent client's path = the same folder on the cache pool<br><textarea "
            f"name=mp_cache_map rows=3 cols=60 spellcheck=false>{_e(path_map_text(shown))}</textarea>"
            + help_line("One folder a line, e.g. /data = /host/cache/library/torrents. Only torrents whose files "
                        "are under a right-hand folder are stopped.") + "</label>" + checks + nums + (f"<p class=warn>{_e(short)}</p>" if short else "") +
            f"<label>The mover's schedule <input name=mp_schedule size=16 maxlength=60 "
            f"value='{_e(mp.get('schedule') or '')}' placeholder='Unraid&#39;s own (default)'>"
            + help_line(Html("Five cron fields, e.g. <code class=nw>40 3 * * *</code>. Blank reads Unraid's own mover "
                             "schedule (share.cfg)."))
            + "</label>" + _pw_field() + "<div class=saverow><button>Save mover pause…</button></div></form>")
    cm = qw.get("category_moves") if isinstance(qw.get("category_moves"), dict) else {}
    switches = torrent_switch_list(sw, jobs=v.get("jobs"), rules=len(cm["rules"]) if isinstance(cm.get("rules"), list) else 0)
    mp_on = bool(sw.get("qbit_writes.mover_pause.enabled"))
    mp_pill = on_off_pill(mp_on) + (
        "" if cmap else " <span class='pill p-find'>no cache map yet</span>")
    mp_open = v_open_card() == "mover_pause" or (mp_on and not cmap)
    # V11: one card like Ignored downloads below it (header bar, full-width intro); mover pause's settings form
    # first, then the three switches under their own heading, apart from its Save
    # review 2 (19): short lines, not paragraphs: what each job needs, what mover pause does, and the mover script
    # case under More about this (as Rules' own top card does)
    return ("<section id=int-torrent_jobs class=tjobs><h2>Torrent jobs</h2>"
            + help_list(["Each needs a torrent client with its buttons on.",
                         "Each needs its job on Settings → Schedule.",
                         "Each has its own switch at the bottom of this card. Turning one on asks first."],
                        lead="Jobs that stop, start or recategorize torrents on their own.")
            # live review (system-21): Mover pause's settings are a summary card with Edit, as the Rules cards
            + "<div class='igrid rgrid'>" + torrent_job_card(
                "mover-pause", "Mover pause", mp_pill, "Stops the torrents Unraid's mover can't move while they seed, just before "
                "it runs, and starts them after.", help_list(["Unraid's mover can't move a file a torrent is seeding.",
                         "Mover pause stops those torrents just before the mover runs, and starts them after.",
                         "It follows Unraid's mover schedule, or the Mover's schedule field below."],
                        more=MOVER_SCRIPT_LINES) + (
                    "<p class=mut>Your connection is static, so this only helps when the apps run on Unraid all the same. Its job is "
                    "listed on Settings → Schedule once something is saved here.</p>" if v.get("method") == "static" else "")
                + lead + form, mp_open, split_state_line(mp_on, "mover-pause", v.get("jobs")))
            + space_pause_card(v, qw, bool(sw.get("qbit_writes.space_pause.enabled")))
            + category_moves_card(v, qw, bool(sw.get("qbit_writes.category_moves.enabled"))) + "</div><h3 id=torrent-job-switches>On or off</h3>" + switches + "</section>")


def split_state_line(on, job, jobs, what="Switch"):
    """1.3.0 (F17-8): one line with both halves of a job that needs its switch on Rules and its job on Schedule ("Switch on ·
    job off"); "" when the jobs aren't known. what: the half that is on the card"""
    spec = (jobs if isinstance(jobs, dict) else {}).get(job)
    if not isinstance(spec, dict):
        return ""
    jon = _sched_on(job, spec)
    half = "its apply tick off" if jon and job in APPLY_TICK and spec.get("apply") is not True else ""
    return (f"<span class='mut splitst'>{_e(what)} {'on' if on else 'off'} · <a href='{schedule_href(job)}'>job "
            f"{'on' if jon else 'off'}</a>" + (f", {half}" if half else "")
            + (". It changes things only with both on." if on != (jon and not half) else "") + "</span>")


def sched_when_words(spec):
    """when a job runs, in words: "daily at 04:00", "every Sun at 06:00", every so many hours, or its cron line's"""
    wd = str(spec.get("weekday") or "")[:3].title()
    return (cron_words(str(spec["cron"])) if spec.get("cron") else
            every_hours_words(spec.get("every_hours") or 6) if "every_hours" in spec else
            f"{'every ' + wd if wd else 'daily'} at {spec.get('at') or '04:00'}")


def torrent_switch_list(sw, auth=True, jobs=None, rules=None):
    """rules: how many category rules are saved (None: not known). 1.3.0 (I6-3): with none, category moves has no button to turn
    it on, only the words that say why. C25 (1.0.8): Torrent jobs' three switches as one list in the Rules cards' pattern: name, an On / Off pill, what
    that means, and the one button (on is the red confirm, as before; the form is render_writer_switch's)"""
    rows = []
    for s_ in TORRENT_JOB_SWITCHES:
        on = bool((sw or {}).get(s_))
        _card, lbl, word, _tick = PAGE_SWITCHES[s_]
        what = TORRENT_JOB_SWITCH_WORDS[s_][1 if on else 2].split(": ", 1)[-1]
        btn = ("" if not auth else post_form(CONFIG_POST, {"section": "writer_switch", "switch": s_,
                                                           "enabled": "off" if on else "on"},
                                             "Turn off…" if on else word, "small" if on else WRITER_ON_BTN))
        pill = "<span class='pill p-ok'>On</span>" if on else "<span class='pill p-mut'>Off</span>"
        if auth and rules == 0 and not on and s_ == "qbit_writes.category_moves.enabled":
            btn = ("<span class=mut>Add a rule first: <a href='/settings?tab=rules&amp;open=category_moves#category-moves'>Category "
                   "moves</a></span>")
        both = split_state_line(on, TORRENT_JOB_SWITCH_WORDS[s_][0], jobs)
        rows.append(f"<tr class=wswitch id='sw-{_e(s_.replace('.', '-'))}'><td class=nw><b>{_e(lbl)}</b></td>"
                    f"<td>{pill}</td><td>{_e(what[:1].upper() + what[1:])}"
                    + (f"<div>{both}</div>" if both else "") + f"</td><td class=act>{btn}</td></tr>")
    return ("<table class=swlist><tr><th>Job</th><th>State</th><th>What it does now</th><th class=act><span class=sr>"
            "Turn on or off</span></th></tr>" + "".join(rows) + "</table>")


TORRENT_PREVIEW_DID = {"mover-pause": "nothing was stopped", "space-pause": "nothing was stopped", "qbit-category": "nothing was moved"}


def mover_preview_html(preview, job="mover-pause"):
    """a torrent job's dry run on its confirm page: the lines the job prints without --apply (reads only), or why it
    couldn't run"""
    if not isinstance(preview, dict):
        return ""
    if preview.get("error"):
        return (f"<p class=warn>The dry run couldn't run: {_e(friendly_error(preview['error']))}. Turning it on still "
                f"works.<br>Its log on Settings → Schedule ({_e(job_label(job)[0])}) says later what it does.</p>")
    # mover-pause's own lines: its state line, "would stop N …", and each torrent indented under it. Anything else a
    # run prints (a JSON line, a log marker) is left out: the page says it in words
    lines = [str(x)[:300] for x in preview.get("lines") or [] if str(x).strip()
             and not str(x).lstrip().startswith(("{", "[", "demo:"))][:41]
    if not lines:
        return ""
    out, items = [], []

    def flush():
        if items:
            out.append("<ul class=alist>" + "".join(f"<li>{_e(x)}</li>" for x in items) + "</ul>")
            items.clear()
    left = False
    for ln in lines:
        if ln[:1].isspace():
            t = ln.strip()
            if t.startswith("LEAVE ") and not left:       # 1.3.0 (F19-7): category moves' own words for each torrent
                flush()
                left = True
                out.append("<p class=mut>Left alone, and why:</p>")
            items.append(re.sub(r"^(?:LEAVE|MOVE) +", "", t).replace(" -> ", " → "))
            continue
        flush()
        t = re.sub(r"^(?:mover-pause|MOVER PAUSE|space-pause|SPACE PAUSE|qbit-category):\s*", "", ln.strip())
        out.append(f"<p class=mut>{_e(t[:1].upper() + t[1:])}</p>")
    flush()
    return (f"<p><b>What it would do now</b> (a dry run, just read: {TORRENT_PREVIEW_DID[job]}):</p>"
            "<div class=mpprev>" + "".join(out) + "</div>")


def space_pause_blind_words(cfg):
    """space pause can't tell the free space (html), or "" when it can"""
    try:
        why = arrtool.space_pause_blind(cfg)
    except (TypeError, ValueError, AttributeError):
        why = "the config can't be read"
    return f"It can't tell how much space is free, so it stops nothing: {_e(why)}." if why else ""


def torrent_job_switch_confirm_text(sw, want, cfg, preview=None):
    """1.0.7: Turn mover pause / space pause / category moves on… (red, with the tick box) and their plain Turn off…"""
    job, _on, _off = TORRENT_JOB_SWITCH_WORDS[sw]
    name = PAGE_SWITCHES[sw][1]
    cfg = cfg if isinstance(cfg, dict) else {}
    try:
        job_on = service_config(cfg)["jobs"].get(job, {}).get("enabled") is True
    except ValueError:
        job_on = False
    clients = bool(torrent_job_clients(cfg, job))
    if want != "on":
        held = (" Torrents it stopped and still holds are started again at its next run, as long as its job is on."
                if job in ("mover-pause", "space-pause") else "")
        return (f"<h2>Turn {_e(name.lower())} off?</h2>" + confirm_lines(
            does=f"{_e(name)} stops changing torrents." + held,
            keeps="What it already changed stays changed. Every other setting stays as it is.",
            undo="turn it on again here at any time.", detail=f"<code>{_e(sw)}</code>. " + CONFIG_SAVED_DETAIL))
    if sw == "qbit_writes.mover_pause.enabled":
        mp = arrtool.mover_pause_conf(cfg)
        cmap = mp.get("cache_map") or {}
        body = ("<h2>Turn mover pause on?</h2><p>Before each scheduled run of Unraid's mover, mover pause stops the "
                "torrents seeding from the cache pool, so the mover can move their files to the array, and starts "
                "them again once the mover is done.</p>"
                + ("" if cmap else "<p class=bad>Its cache map is empty, so nothing will be stopped until you "
                   "fill it in (Settings → Rules → Torrent jobs → Mover pause).</p>")
                + mover_preview_html(preview)
                # a mover script that runs the mover on its own schedule: a warning to read first, not an undo matter
                + f"<p class=warn>{mover_script_html()}</p>" + confirm_lines(
                    does=f"At most {mp['max_per_run']} torrents a run, from {mp['lead_minutes']} minutes before the "
                         f"mover starts. Each is started again once the mover is idle, or after "
                         f"{mp['max_pause_hours']} hours, whatever the mover says. Each one is journaled.",
                    keeps="Usenet downloads, torrents still downloading, and torrents whose files aren't on the cache "
                          "pool (by the cache map). A torrent past its seed goal stays seeding unless every app has "
                          "Remove Completed off: an app removes a stopped torrent past its goal, files and all.",
                    undo="turn it off here. Torrents it holds: To fix → Storage ideas → Start the torrents paused for "
                         "the mover… starts them now.",
                    detail=f"<code>{_e(sw)}</code>. " + CONFIG_SAVED_DETAIL))
    elif sw == "qbit_writes.space_pause.enabled":
        sp, blind = arrtool.space_pause_conf(cfg), space_pause_blind_words(cfg)
        body = ("<h2>Turn space pause on?</h2><p>While free space is below its floor, space pause stops the torrents "
                "downloading now, and starts them again once there is room.</p>"
                + (f"<p class=bad>{blind}</p>" if blind else "") + mover_preview_html(preview, job) + confirm_lines(
                    does=f"Below {sp['pause_below_gb']} GB free it stops at most {sp['max_per_run']} downloading "
                         f"torrents a run. Above {sp['resume_above_gb']} GB it starts the ones it stopped. Each one is "
                         "journaled.",
                    keeps="Seeding and finished torrents, forced ones, Usenet downloads, and SABnzbd and NZBGet.",
                    undo="turn it off here (it then starts the ones it holds at its next run). To fix → Storage ideas "
                         "→ Start the torrents paused for low space… starts them now.",
                    detail="<code>qbit_writes.space_pause</code>. " + CONFIG_SAVED_DETAIL))
    else:
        rules = arrtool.category_moves_conf(cfg).get("rules") or []
        body = ("<h2>Turn category moves on?</h2><p>A finished torrent in a rule's category moves to the rule's new "
                "category (for example, to the one your seeding limits use).</p>"
                + ("" if rules else "<p class=bad>No rules yet, so nothing moves until you add one (Settings → Rules → Torrent "
                   "jobs → Category moves).</p>") + mover_preview_html(preview, job) + confirm_lines(
                    does="Its job moves finished torrents' categories, one torrent a change, each journaled. It changes things "
                         "only with its own tick on Settings → Schedule.",
                    keeps="A torrent an app still has in its queue, a cross-seed, and anything that would move its "
                          "files.",
                    undo="turn it off here first, or the next run moves them again. To fix offers Undo for each run "
                         "(the old categories back).",
                    detail="<code>qbit_writes.category_moves</code>. " + CONFIG_SAVED_DETAIL))
    if not clients:
        body += (f"<p class=warn>No torrent client {'with categories ' if job == 'qbit-category' else ''}has its buttons on "
                 "yet, so it changes nothing until one does (Settings → Integrations, on the client's card)."
                 + (" Transmission has no categories." if torrent_job_clients(cfg, "") else "") + "</p>")
    if not job_on:
        body += (f"<p class=warn>Its job is off on Settings → Schedule ({_e(job_label(job)[0])}): it runs only once "
                 "that is on too.</p>")
    return body


def ls_enable_confirm_text(want, cfg):
    """B31 (1.0.8): Turn Leaving Soon on… (red, with its tick box) and its plain Turn off…"""
    ls = (cfg or {}).get("leaving_soon") if isinstance((cfg or {}).get("leaving_soon"), dict) else {}
    try:
        job_on = service_config(cfg or {})["jobs"].get("leaving-soon", {}).get("enabled") is True
    except ValueError:
        job_on = False
    if want != "on":
        return ("<h2>Turn Leaving Soon off?</h2>" + confirm_lines(
            does="Its sync stops picking titles and changes nothing more in the media server. No title past its grace "
                 "period is offered for deleting.",
            keeps="Titles already in the collection stay there until you undo the last run (Leaving Soon → Undo), "
                  "and its rules stay as they are.",
            undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
    libs = sorted(str(k) for k in (ls.get("libraries") or {})) if isinstance(ls.get("libraries"), dict) else []
    grace = _int(ls.get("grace_days")) or _int(arrtool.LEAVING_SOON_DEFAULTS.get("grace_days"))
    return ("<h2>Turn Leaving Soon on?</h2><p>Leaving Soon then picks the titles its rules match"
            + (f" in {_e(', '.join(libs))}" if libs else "") + " and adds them to its collection in your media "
            "server at each sync. Nothing is changed by turning this on: its job, <b>Leaving Soon sync</b>, does the "
            "changing" + (" (it is on, so its next run changes things)." if job_on else
                         ", and it is off: turn it on on Settings → Schedule (it asks first too).") + "</p>"
            + confirm_lines(
                does="Each sync adds titles to, and takes titles it added out of, one regular collection (never a "
                     "smart one, never an item you put in yourself). "
                     + (f"After the grace period ({grace} days), " if grace else "After the grace period, ")
                     + "the next plan on Changes lists those titles to be unmonitored. Nothing changes in Radarr or "
                       "Sonarr until you apply it.",
                keeps="Nothing is deleted: deleting has its own button and red confirm, and stays off. Titles marked "
                      "Keep this copy and Read only libraries are left out. A title that someone plays"
                      + (", or requests in Seerr," if (cfg or {}).get("seerr") else "") + " after it entered is taken out "
                      "again at the next sync.",
                undo="turn it off here at any time; Leaving Soon → Undo takes out what a sync added.",
                detail="<code>leaving_soon.enabled</code>. " + CONFIG_SAVED_DETAIL))


def rule_switch_confirm_text(sw, want, cfg):
    """1.0.5 (D105): Turn Empty expired… on… / Turn Replace corrupt file… on… (red, with the tick box) and their plain
    Turn off…; 1.0.8: the low score for files with a real release group, and Leaving Soon itself (B31)"""
    if sw == "leaving_soon.enabled":
        return ls_enable_confirm_text(want, cfg)
    if sw == "sub_audit.low_score_real_groups":
        if want != "on":
            return ("<h2>Turn the low score for dubbed and unsubtitled files off?</h2>" + confirm_lines(
                does="To fix's Dubbed and Foreign-language rows stop offering Let the upgrade search replace… for "
                     "files with a real release group, and Audio language's “just not first” rows stop "
                     "offering Let the upgrade search find a copy with it first…",
                keeps="Files already given the low score keep it until a new copy replaces them or you undo that run "
                      "(Activity log → Undo).",
                undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        return ("<h2>Turn the low score for dubbed and unsubtitled files on?</h2><p>On To fix → Dubbed and "
                "Foreign-language titles with no subtitle in your language, a file with a real release group then "
                "gets <b>Let the upgrade search replace…</b>: it gives the file the low-scoring label, so the upgrade "
                "search downloads a new copy that replaces it. On To fix → Audio language, a file with a real release "
                "group whose language you want is in it, just not first, gets <b>Let the upgrade search find a copy "
                "with it first…</b> the same way: a whole new download, to get that language first. Nothing changes "
                "by turning this on.</p>" + confirm_lines(
                    does="Each press lists every file (at most " + str(REALLOW_MAX) + "), with what Radarr/Sonarr's history "
                         "says about the release it came from, and asks on its own red confirm.",
                    keeps="Read only and add-on libraries are refused. It never runs on a schedule, from Run now, a "
                          "webhook or Keep it fixed. Nothing is deleted when you press it: Radarr/Sonarr replaces each file "
                          "only when a better copy is imported.",
                    risk="The new copy may be no better: the same release, still without subtitles, or with your language "
                         "still second.",
                    undo="turn it off here at any time. Each press has Undo this run… on Activity log → Undo.",
                    detail="<code>sub_audit.low_score_real_groups</code>. " + CONFIG_SAVED_DETAIL))
    if sw == "queue_clean.slow_blocklist":
        if want != "on":
            return ("<h2>Stop blocklisting slow torrents?</h2>" + confirm_lines(
                does="A slow torrent queue cleaning removes only leaves the queue. Its release isn't blocklisted and no new "
                     "search starts, so the same release may come back.",
                keeps="Releases blocklisted earlier stay blocklisted. Every other kind of removal stays as it is.",
                undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        cats = ((cfg or {}).get("queue_clean") or {}).get("categories")
        live = queue_removals_on(cfg) and isinstance(cats, dict) and cats.get("slow") is True
        return ("<h2>Blocklist slow torrents and search again?</h2><p>When queue cleaning removes a torrent as slow, Radarr "
                "or Sonarr then <b>blocklists that release and searches for another</b> at once.</p>" + confirm_lines(
                    does="Each slow torrent it removes starts one search, which may grab another release.",
                    keeps="A Usenet download is never blocklisted. A torrent that stays in the client (a cross-seed, a "
                          "private tracker's, one still seeding, or one that can't be checked) is blocklisted only when "
                          "Remove Failed is known to be off for that download client in Radarr or Sonarr. After as many slow "
                          "downloads of one title as Grabs without an import says, none imported, it stops searching.",
                    undo="turn it off here at any time. A blocklisted release can be taken off in Radarr or Sonarr "
                         "(Activity → Blocklist).",
                    detail="<code>queue_clean.slow_blocklist</code>. " + CONFIG_SAVED_DETAIL)
                + ("<p class=bad>Remove: slow and queue cleaning's removals are on, so this starts at its next run.</p>"
                   if live else "<p>Nothing happens until both Remove: slow (in these rules) and queue cleaning's removals "
                   "(Settings → Schedule → Queue cleaning) are on.</p>"))
    if sw == "queue_clean.remove_imported_fakes":
        if want != "on":
            return ("<h2>Stop removing imported fakes?</h2>" + confirm_lines(
                does="An imported episode that is a fake is only listed on To fix.",
                keeps="Files already removed stay in Sonarr's Recycle Bin until it empties it. Queue cleaning still stops a fake "
                      "before its import.",
                undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        return ("<h2>Remove imported fakes by itself?</h2><p>Sometimes a fake of an episode that hasn't aired is imported. The fake "
                "episode check then <b>deletes that file from your library without asking</b> and blocklists its release.</p>"
                + confirm_lines(
                    does=f"At most {arrtool.EARLY_FAKES_DAY_MAX} files a day in all libraries together, each with its own notification. "
                         "Only an episode that airs over a day after the import, and whose file is much smaller than the indexer "
                         "said or has exactly the size of another episode. It must be so in two looks, half an hour apart.",
                    keeps="Movies, Read only libraries, titles on your Keep list, Usenet downloads and files another library has. "
                          "Nothing goes while anything can't be read, when more than "
                          f"{arrtool.EARLY_FAKES_DAY_MAX} look like fakes at once, or when Sonarr has no Recycle Bin.",
                    risk="with Redownload Failed on in Sonarr, it searches for the episode again at once and may grab another fake.",
                    undo="move the file back from Sonarr's Recycle Bin while it is there. Turn this off here at any time.",
                    detail="<code>queue_clean.remove_imported_fakes</code>. " + CONFIG_SAVED_DETAIL))
    if sw == "queue_clean.remove_left_behind":
        if want != "on":
            return ("<h2>Stop removing torrents left behind?</h2>" + confirm_lines(
                does="A torrent that queue cleaning has to leave in qBittorrent stays there until you remove it.",
                keeps="What was removed stays removed. Queue cleaning goes on with the downloads in the queues.",
                undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        return ("<h2>Remove torrents left behind by itself?</h2><p>Queue cleaning sometimes takes a stalled torrent off the queue but "
                "must leave it in qBittorrent. With this on it looks at them again, and once nothing keeps one there it "
                "<b>deletes that torrent and its data without asking</b>.</p>" + confirm_lines(
                    does="Only a torrent that queue cleaning itself took off as stalled, that no app's queue has, that is still "
                         "stalled below your Leave alone past limit, and that got all its strikes and hours again since. After the "
                         "delete, its release is blocklisted in Radarr or Sonarr and searched again.",
                    keeps="Private torrents, torrents that share files with another one, Usenet downloads, finished torrents, and "
                          "anything you removed from a queue yourself. What a version before 1.3.0 left there stays too: remove "
                          "that in qBittorrent. Nothing goes while anything can't be read. Its removals "
                          "count toward Safety stop, as the others do.",
                    risk="the part it already downloaded is lost, and it can't be brought back.",
                    undo="turn this off here at any time. A blocklisted release can be taken off in Radarr or Sonarr "
                         "(Activity → Blocklist).",
                    detail="<code>queue_clean.remove_left_behind</code>. " + CONFIG_SAVED_DETAIL))
    if sw == "quarantine.cleanup_enabled":
        exp = _int(arrtool.quarantine_conf(cfg or {}).get("expire_days")) or 30
        if want != "on":
            return ("<h2>Turn Empty expired… off?</h2>" + confirm_lines(
                does="Storage → Quarantine stops offering Empty expired….",
                keeps="Quarantined files stay where they are. Files already emptied stay deleted.",
                undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
        return ("<h2>Turn Empty expired… on?</h2><p>Storage → Quarantine then offers <b>Empty expired…</b> for "
                f"dated quarantine folders older than {exp} days. Nothing is deleted by turning this on.</p>"
                + confirm_lines(
                    does="Each press of Empty expired… <b>deletes those files for good</b>, after its own red confirm "
                         "that lists them. It never runs on a schedule.",
                    keeps=f"Only files in a quarantine folder past its wait ({exp} days, never under "
                          f"{arrtool.QUARANTINE_EXPIRE_MIN}). Nothing in the library, and never Usenet data.",
                    risk="files emptied are gone: they skip any recycle bin.",
                    undo="turn it off here at any time. Files already emptied can't be brought back.",
                    detail="<code>quarantine.cleanup_enabled</code>. " + CONFIG_SAVED_DETAIL))
    if want != "on":
        return ("<h2>Turn Replace corrupt file… off?</h2>" + confirm_lines(
            does="To fix stops offering the integrity scan's Replace corrupt file… for files that fail to decode.",
            keeps="Files already replaced stay replaced. The scan keeps listing what fails.",
            undo="turn it on again here at any time.", detail=CONFIG_SAVED_DETAIL))
    return ("<h2>Turn Replace corrupt file… on?</h2><p>On To fix → Files that won't play, <b>Replace file…</b> becomes "
            "one red confirm: it checks the integrity scan's finding again right before it deletes the file through "
            "Radarr/Sonarr, then searches for another copy. Nothing is deleted by turning this on.</p>" + confirm_lines(
                does="Each press deletes one file through Radarr/Sonarr (into its Recycle Bin if it has one) and starts one "
                     "search, after its own red confirm.",
                keeps="Read only libraries and files in Usenet folders are refused, and so is every file the scan "
                      "didn't flag. It never runs on a schedule.",
                undo="turn it off here at any time. A file deleted without a Recycle Bin can't be brought back.",
                detail="<code>integrity_scan.replace_corrupt</code>. " + CONFIG_SAVED_DETAIL))


def qbit_server_switch_confirm_text(server, want, cfg):
    """Turn qBittorrent qbit2 buttons on… or off…: the qBittorrent buttons and jobs, for that server's torrents only"""
    name = f"qBittorrent {server}"
    if want != "on":
        return (f"<h2>Turn {_e(name)}'s buttons off?</h2>" + confirm_lines(
            does=f"The torrent buttons go away for {name}'s torrents, and the torrent jobs leave them alone.",
            keeps=f"Nothing changes in {name}, the other qBittorrents keep their own switch, and what a button or job "
                  "already did stays done.",
            undo="turn the buttons on again here at any time.", detail=CONFIG_SAVED_DETAIL))
    jobs = _qbit_jobs_waiting(cfg)
    cap = _int(arrtool.qbit_writes_conf(cfg or {}).get("max_per_confirm"))
    return (f"<h2>Turn {_e(name)}'s buttons on?</h2><p>{_e(name)}'s torrents get the same buttons as the first "
            "qBittorrent's on To fix → Storage ideas, Storage and the Queue page (Remove…, Remove with files…, "
            "Recheck…, Skip files…, Start the torrents paused…), and the torrent jobs that are on act on them too. "
            f"Nothing changes in {_e(name)} by turning this on, and the other qBittorrents keep their own switch."
            "</p>" + confirm_lines(
                does=f"Every press is yours: each button has its own confirm page listing each torrent, at most {cap} a "
                     "press whichever servers they are in, and each change goes to the server the torrent is in. "
                     "Remove with files deletes a torrent's downloaded files (into the quarantine when quarantine is "
                     "on, so Move back… can bring them back).",
                keeps="Files another torrent also uses (a cross-seed, in this server or another one) and Usenet "
                      "downloads are never deleted. A torrent in two qBittorrents at once is left alone.",
                undo="turn the buttons off here at any time. What a button or job already did stays done (the "
                     "Activity log lists each change, and each Undo goes back to the server it was made in).",
                detail="The rules are the <code>qbit_writes</code> block of the config file "
                       "(docs/download-clients.md). " + CONFIG_SAVED_DETAIL)
            + ("<p class=bad>These jobs are on and set to change things, so they start changing " + _e(name) + " at their "
               "next run: " + _e(", ".join(jobs)) + ".</p>" if jobs else ""))


def writer_switch_off_label(sw, server=None):
    """the button on a switch's turn-off confirm: it names what happens, so it agrees with the heading"""
    if sw == QBIT_SERVER_SWITCH and isinstance(server, str) and arrtool.QBIT_SERVER_RX.match(server):
        return f"Turn qBittorrent {server}'s buttons off"
    if sw == "queue_clean.remove_from_client":
        return "Keep them in the client"
    if sw == "queue_clean.slow_blocklist":
        return "Stop blocklisting them"
    if sw.startswith("keep_fixed."):
        return "Turn it off"
    if sw == "qbit_writes.enabled":
        return "Turn qBittorrent's buttons off"
    if sw in RULE_SWITCH_WORDS or sw in TORRENT_JOB_SWITCH_WORDS:
        return f"Turn {PAGE_SWITCHES[sw][1].lower() if sw in TORRENT_JOB_SWITCH_WORDS else PAGE_SWITCHES[sw][1]} off"
    if sw.endswith(".writes") and sw.split(".")[0] in arrtool.TORRENT_WRITE_KINDS:
        return f"Turn {arrtool.DL_CLIENT_LABELS[sw.split('.')[0]]}'s buttons off"
    return "Turn off"


# the remove-from-client switch's turn-off button: it names what you get, not a bare "Turn off…" (same switch, same
# plain confirm)
REMOVE_FROM_CLIENT_OFF_BUTTON = "Keep files in the client…"


def render_writer_switch(sw, on, auth=True, removals_on=None):
    """one PAGE_SWITCHES switch on its card: its state in words and the one button (on is a danger confirm).
    removals_on: queue cleaning's removals (the remove-from-client line says nothing happens while they are off)"""
    _card, lbl, word, _tick = PAGE_SWITCHES[sw]
    off_word = REMOVE_FROM_CLIENT_OFF_BUTTON if sw == "queue_clean.remove_from_client" else "Turn off…"
    btn = ("" if not auth else post_form(CONFIG_POST, {"section": "writer_switch", "switch": sw,
                                                       "enabled": "off" if on else "on"},
                                         off_word if on else word, "small" if on else WRITER_ON_BTN))
    if sw.endswith(".writes"):
        name = arrtool.DL_CLIENT_LABELS[sw.split(".")[0]]
        what = (f"on: To fix and Storage offer the torrent buttons for {name}'s torrents, each behind its own confirm, "
                "and the torrent jobs act on them too." if on else
                f"off: no button or job changes a {name} torrent (they are read for the reports only).")
    elif sw == "qbit_writes.enabled":
        what = ("on: To fix, Storage and the Queue page offer qBittorrent buttons, each behind its own confirm."
                if on else "off: no button or job changes a qBittorrent torrent (they are read for the reports only).")
    elif sw in RULE_SWITCH_WORDS:
        what = RULE_SWITCH_WORDS[sw][0 if on else 1]
    elif sw.startswith("keep_fixed."):
        what = ("on: it " + KEEP_FIXED_INFO[sw.split(".", 1)[1]][1] + "." if on else
                "off. Turned on, it " + KEEP_FIXED_INFO[sw.split(".", 1)[1]][1] + ".")
    elif sw in TORRENT_JOB_SWITCH_WORDS:
        what = TORRENT_JOB_SWITCH_WORDS[sw][1 if on else 2]
    else:
        # said as a setting for when queue cleaning removes something (its removals have their own switch), not
        # as a state that sounds live
        idle = (" Nothing happens while queue cleaning's removals are off (Settings → Schedule → Queue cleaning)."
                if removals_on is False else "")
        return (f"<div class=wswitch id='sw-{_e(sw.replace('.', '-'))}'><p>"
                + ("<b>Files:</b> deleted with the torrent when queue cleaning removes it (the default)." + idle
                   + "</p><p class=mut>Except: a cross-seed (another torrent shares its files), a private tracker's "
                   "torrent and a torrent below its seed goal stay in the client, and only the queue record goes. "
                   "Usenet data is never deleted." if on else
                   "<b>Files:</b> kept. When queue cleaning removes a torrent, it leaves the torrent and its files in "
                   "the client." + idle)
                # 7.7: the words say the state; no bracketed switch name after them
                + "</p>"
                + (f"<div>{btn}</div>" if btn else "") + "</div>")
    verb = "are" if sw == "qbit_writes.enabled" or sw.endswith(".writes") else "is"
    return (f"<div class=wswitch id='sw-{_e(sw.replace('.', '-'))}'><p><b>{_e(lbl)}</b> {verb} {what}</p>"
            + (f"<div>{btn}</div>" if btn else "") + "</div>")


def _ls_model(cfg):
    return type("M", (), {"c": cfg if isinstance(cfg, dict) else {}})()


def ls_lib_servers(cfg):
    """{library: the media server its collection is in} for Leaving Soon's libraries: each library's own server,
    else the default (Plex when the config has it, else the only Jellyfin or Emby). {} when the config can't be read"""
    try:
        conf = arrtool.leaving_soon_conf(_ls_model(cfg))
    except Exception:                    # noqa: BLE001  a config the page can't read says nothing here
        return {}
    return {n: arrtool.ls_server(conf, n) for n in conf.get("libraries") or {}}


def ls_plex_owner_plays_only(cfg):
    """Leaving Soon picks titles in a Plex library while no Tautulli is set up: Plex's own listing gives only the
    plays of the account whose token it is, so a title only someone else watched reads as never played"""
    cfg = cfg if isinstance(cfg, dict) else {}
    if cfg.get("tautulli") or not cfg.get("plex"):
        return False                     # no Plex: nothing of Plex's to warn about (ls_needs_server says the rest)
    return "plex" in ls_lib_servers(cfg).values()


def ls_ms_kinds(cfg):
    """the Jellyfin/Emby servers Leaving Soon's libraries use (their watch note: whose plays count)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    return sorted({k for k in ls_lib_servers(cfg).values() if k in arrtool.MS_KINDS and cfg.get(k)})


def ls_needs_server(cfg):
    """why Leaving Soon can't run as the config stands, in the page's words ("" when it can): no media server at
    all, or a library pointed at one that isn't set up. The page says it, and turning the job or its delete on is
    refused (arrtool would stop on it anyway)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    have = [k for k in arrtool.LS_SERVERS if isinstance(cfg.get(k), dict) and cfg[k].get("url")]
    if not have:
        return ("Leaving Soon needs a media server: add Plex, Jellyfin or Emby on Settings → Integrations first, "
                "then pick each library's server and library on Settings → Rules → Leaving Soon.")
    for n, srv in sorted(ls_lib_servers(cfg).items()):
        if srv not in have:
            return (f"Leaving Soon: {n} uses {arrtool.LS_LABEL.get(srv, srv)}, which isn't set up. Pick its server "
                    "on Settings → Rules → Leaving Soon, or add it on Settings → Integrations.")
    return ""


# whose plays count, per media server (the Tautulli note's twin for Jellyfin and Emby)
LS_MS_PLAYS_WORDS = ("In {label}, every user's own played state counts: all the users its API key can see (an "
                     "administrator's key sees every user, and disabled users are left out). {label} keeps each user's "
                     "last play, not a play log: a title counts as played from that user's last play.")


LS_OWNER_PLAYS_WORDS = ("Without Tautulli, only plays by the Plex account whose token this is count: a title only "
                        "someone else in the household watched looks never played, so it can enter the collection "
                        "(and, with Delete on, be offered for deleting). Add Tautulli on Settings → Integrations to "
                        "count everyone's plays.")


def ls_recycle_rows(cfg, fleet):
    """Turn delete on…: [(library, True set / False none / None not known)] for each library Leaving Soon covers, from
    the Apps check's last read of each arr's Recycle Bin (fleet.json's settings row)"""
    insts = ((fleet or {}).get("instances") or {}) if isinstance(fleet, dict) else {}
    out = []
    for n in sorted(ls_lib_servers(cfg)):
        m = (insts.get(n) or {}).get("matrix") if isinstance(insts.get(n), dict) else None
        v = m.get("recycleBin set") if isinstance(m, dict) else None
        out.append((n, v if isinstance(v, bool) else None))
    return out


def ls_recycle_html(rows):
    """the Recycle Bin of each library, in words (Turn delete on…)"""
    if not rows:
        return ""
    words = {True: "Recycle Bin set: deleted files go there first",
             False: "<b class=bad>no Recycle Bin: deleted files are gone for good</b>",
             None: "not known: press Check apps again on <a href='/apps'>Apps</a>, then open this again"}
    return ("<p>Each library's Recycle Bin, as the Apps check last read it:</p><ul>"
            + "".join(f"<li><b>{_e(n)}</b>: {words[v]}</li>" for n, v in rows) + "</ul>")


def ls_delete_confirm_text(want, cfg=None, fleet=None):
    """Leaving Soon → Turn delete on/off…: what becomes possible, and how to take it back. fleet: the Apps check's
    report, for each arr's Recycle Bin"""
    if want != "on":
        return ("<h2>Turn deleting off for Leaving Soon?</h2>" + confirm_lines(
            does="The Delete ticked… button goes away. Titles past their grace period are only marked not to "
                 "download again, and only when you apply a plan, as before.",
            keeps="Nothing is deleted or changed in any app by this.",
            undo="Turn deleting on again here at any time.", detail=CONFIG_SAVED_DETAIL))
    cap = arrtool.ls_delete_conf(((cfg or {}).get("leaving_soon") or {}).get("delete"))["max_per_batch"]
    return ("<h2>Turn on deleting for Leaving Soon?</h2><p>Titles whose grace period ended get a tick box and a "
            "<b>Delete ticked…</b> button. Nothing is deleted by turning this on.</p>" + confirm_lines(
                does="Every delete is still yours: you tick titles and press Delete ticked…, and a red confirm page "
                     "lists each one (size, path, Radarr/Sonarr's Recycle Bin) before anything happens. Never on a "
                     f"schedule, at most {cap} titles a press, and each title is checked again right before it goes "
                     "(still past its grace period, not played since, not marked Keep this copy).",
                keeps="Nothing is deleted or changed in any app by this.",
                risk="a file deleted later comes back only from its app's Recycle Bin. Where an app has none, it is "
                     "gone for good.",
                # H13: the Recycle Bin is said once, under What can't be undone
                undo="Turn deleting off on Leaving Soon at any time.")
            + ls_recycle_html(ls_recycle_rows(cfg, fleet))
            + (f"<p class=warn>{_e(LS_OWNER_PLAYS_WORDS)}</p>" if ls_plex_owner_plays_only(cfg) else "")
            # H13: the Details fold last, under the Recycle Bin list, as on every other confirm page
            + confirm_lines(detail=CONFIG_SAVED_DETAIL))


def render_detect_deletions(rep):
    """Apps: what detect-deletions refreshed at its last run (titles whose files went missing), or nothing"""
    if not isinstance(rep, dict) or not isinstance(rep.get("instances"), dict):
        return ""
    rows = []
    for n, r in sorted(rep["instances"].items()):
        if not isinstance(r, dict):
            continue
        for x in r.get("refreshed") if isinstance(r.get("refreshed"), list) else []:
            if isinstance(x, dict):
                rows.append(f"<tr><td>{_e(n)}</td><td>{title_link(str(x.get('title') or ''), n, x.get('id'))}</td>"
                            f"<td>{_e(x.get('why'))}</td><td>{'<span class=bad>' + error_fix_html(x['error'], lib=n) + '</span>' if x.get('error') else 'refresh sent' if rep.get('mode') == 'refresh' else 'would refresh'}</td></tr>")
        for x in r.get("left") if isinstance(r.get("left"), list) else []:
            if isinstance(x, dict):
                rows.append(f"<tr><td>{_e(n)}</td><td>{title_link(str(x.get('title') or ''), n, x.get('id'))}</td>"
                            f"<td>{_e(x.get('why'))}</td><td class=mut>nothing: Read only library</td></tr>")
        if _int(r.get("left_more")):
            rows.append(f"<tr><td>{_e(n)}</td><td colspan=3 class=mut>and {_int(r['left_more'])} more, nothing sent: Read only library</td></tr>")
        if _int(r.get("pending")):
            rows.append(f"<tr><td>{_e(n)}</td><td colspan=3 class=mut>{_int(r['pending'])} more wait for the next "
                        "run <span title='Config file: detect_deletions.max_per_run'>(each run takes a set number, "
                        "set in the config file)</span></td></tr>")
        if r.get("error"):
            rows.append(f"<tr><td>{_e(n)}</td><td colspan=3 class=bad>{error_fix_html(r['error'], lib=n)}</td></tr>")
    body = ("<table><tr><th>library</th><th>title</th><th>why</th><th>sent</th></tr>" + "".join(rows) + "</table>"
            if rows else "<p class='mut emptyl'>Nothing lost files since the run before.</p>")
    return (f"<section id=detect-deletions><h2>Deleted file check <span class=mut>{when_text(rep.get('at'))}"
            "</span></h2><p class=mut>Titles whose file count dropped since the job's last run (or that Radarr/Sonarr's "
            "history lists as MissingFromDisk) get Radarr/Sonarr's own Refresh, so it notices and applies its own "
            "\"unmonitor deleted\" setting. Titles in a Read only library are only listed. It never deletes anything.</p>" + body + "</section>")


def _date(ts):
    """a day from a unix time, as every page shows a date: 'Dec 12' ('Dec 12 2025' in another year); '-' for none"""
    try:
        d = datetime.datetime.fromtimestamp(ts) if ts else None
    except (TypeError, OverflowError, OSError, ValueError):
        d = None
    if not d:
        return "-"
    return f"{MONTHS[d.month - 1]} {d.day}" + (f" {d.year}" if d.year != datetime.date.today().year else "")


def ls_deadline(ts):
    """a Leaving Soon grace deadline: 'Dec 12 (in 2 days)'"""
    try:
        days = (datetime.date.fromtimestamp(ts) - datetime.date.today()).days if ts else None
    except (TypeError, OverflowError, OSError, ValueError):
        days = None
    if days is None:
        return _date(ts)
    rel = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days > 1 else \
        "yesterday" if days == -1 else f"{-days} days ago"
    return f"{_date(ts)} ({rel})"


def plex_row_acts(r):
    """a plex-addedat row's buttons: Refresh in Plex, and Put the date back… (asks first, with its dry run) when the last
    run did not put it back"""
    out = plex_refresh_acts(r.get("rk"), r.get("title"))
    if out and re.match(r"^\d{1,6}\Z", str(r.get("section_key") or "")) and r.get("result") != "put back":
        out.append({"do": "plex-fix-date", "rk": str(r["rk"]), "section": str(r["section_key"]),
                    "title": str(r.get("title") or "")[:200], "label": "Put the date back…"})
    return "".join(act_form(a, "/media?server=plex", "small") for a in out)


def ms_row_acts(kind, r):
    """a media-addedat row's buttons: Refresh in Jellyfin/Emby (one press) and Put the date back… (asks first,
    through the confirm page)"""
    back = f"/media?server={kind}"                 # this tab, not /media (Plex first when it is set up)
    refresh = "".join(act_form(a, back, "small") for a in ms_refresh_acts(kind, r.get("rk"), r.get("title")))
    if r.get("result") == "put back" or not arrtool.MS_ID_RX.match(str(r.get("rk") or "")) or \
            not arrtool.MS_SECTION_RX.match(str(r.get("section_key") or "")):
        return refresh
    return refresh + act_form({"do": "ms-fix-date", "server": kind, "rk": str(r["rk"]), "section": str(r["section_key"]),
                     "title": str(r.get("title") or "")[:200], "label": "Put the date back…"}, back, "small")


def stale_report_html(job, at):
    """a report older than twice its job's interval (48 h for a nightly one) says so in place of a quiet "as
    of", with why from what the page knows (the job off, failing or never finished since) and where to fix it. ""
    when it is fresh or the time is unknown"""
    try:
        j = JOB_INFO_FN(job) or {}
    except Exception:
        j = {}
    t = local_dt(at)
    if t is None or not j:
        return ""
    now = local_dt(j.get("now")) or datetime.datetime.now()
    if (now - t).total_seconds() < max(2 * _int(j.get("every_s") or 86400), 4 * 3600):
        return ""
    name = job_label(job)[0]
    if not j.get("enabled"):
        why = (f"{_e(name)} is off. <a class='btn small' href='{schedule_href(job)}'>Settings → "
               "Schedule</a>")
    elif j.get("running") or j.get("queued"):
        why = f"{_e(name)} is {'running' if j.get('running') else 'queued'} now: this page reloads when it is done."
    elif j.get("rc") not in (None, 0) and j.get("rc") != 1:
        why = (f"{_e(name)}'s last run failed ({_e(said_mid(last_run_words(job, j).said).rstrip('.'))}). "
               f"<a class='btn small' href='/system/logs?job={_e(job)}'>Its log →</a>")
    else:
        why = (f"{_e(name)} hasn't saved a new one since. <a class='btn small' href='/system/logs?job={_e(job)}'>"
               "Its log →</a>")
    return (f"<p class=warn>This list is from {when_text(at)}, older than it should be: {why} Check in Radarr/Sonarr before "
            "acting on a row.</p>")


def snapshot_row(x, feeds=None):
    """a Media snapshot row: the counts right-aligned with thousands separators, the remembered count marked when it
    differs from the items now (1.0.8). Live review (system-16): the mark is gray, not amber, with what it means on
    hover (snapshot_diff_note says it under the table): a difference needs nothing. feeds: {section title: [library]}
    (the last date fix run's sections), for a "fed by" cell; None leaves the column out"""
    seen, rem = _int(x.get("seen")), _int(x.get("remembered"))
    diff = seen != rem
    n = abs(seen - rem)
    tip = (f"{n:,} remembered dates for items no longer here: kept in case they come back, nothing to do" if rem > seen
           else f"{n:,} items added since the snapshot: the next snapshot remembers them, nothing to do")
    fed = ""
    if feeds is not None:
        libs = feeds.get(str(x.get("title"))) or []
        fed = f"<td>{_e(', '.join(libs))}</td>" if libs else "<td class=mut>-</td>"
    return (f"<tr{' class=snapdiff' if diff else ''}><td>{_e(x['title'])}</td><td>{_e(x['type'])}</td>{fed}"
            f"<td class=num>{seen:,}</td><td class=num>{rem:,}"
            + (f" <span class='pill p-mut' title='{_e(tip)}'>{'-' if rem < seen else '+'}{n:,}</span>" if diff else "")
            + "</td></tr>")


def snapshot_diff_note(sections):
    """the line under a snapshot table whose counts differ (live review, system-16): what + and - mean, so a
    "+478" doesn't read as an alarm; "" when every count agrees"""
    xs = [x for x in sections or [] if isinstance(x, dict)]
    more = any(_int(x.get("remembered")) > _int(x.get("seen")) for x in xs)
    fewer = any(_int(x.get("remembered")) < _int(x.get("seen")) for x in xs)
    if not (more or fewer):
        return ""
    bits = (["+N: dates kept for items no longer there, in case they come back."] if more else []) + (
        ["-N: items added since the snapshot; the next one remembers them."] if fewer else [])
    return "<p class=mut>" + _e(" ".join(bits)) + " Neither needs anything from you.</p>"


def snapshot_feeds(lr):
    """{section title: [libraries]} from the last date fix run's sections (lr["sections"]), or None without them"""
    secs = (lr or {}).get("sections") if isinstance(lr, dict) else None
    if not isinstance(secs, list) or not secs:
        return None
    return {str(x.get("title")): [str(i) for i in x.get("instances") or [] if isinstance(i, str)]
            for x in secs if isinstance(x, dict)}


def date_fix_count_words(lr):
    """the last date fix run's count, said once (live review, system-16): "0 changed, 88 skipped (Plex kept its
    date)" rather than "0 items" beside a table of 88 skipped"""
    n = len(lr.get("rows") or [])
    sk = sum(_int(v) for v in (lr.get("skipped") or {}).values()) if isinstance(lr.get("skipped"), dict) else 0
    if not sk:
        return f"<b>{n}</b> {'item' if n == 1 else 'items'}"
    return f"<b>{n}</b> changed, <b>{sk:,}</b> skipped <span class=mut>(why: below)</span>"


def snapshot_stale_html(n, j, app):
    """a snapshot over two days old: why, from what the page knows (the job off, or its last run failed), and where
    to fix it; never a question"""
    name = job_label(n)[0]
    if not j.get("enabled"):
        return (f"<p class=bad>The snapshot is over two days old: {_e(name)} is off. <a class='btn small' "
                f"href='{schedule_href(n)}'>Settings → Schedule</a></p>")
    if j.get("rc") not in (None, 0):
        return (f"<p class=bad>The snapshot is over two days old: the last run failed "
                f"({_e(summary_text(j.get('summary')) or 'exit ' + str(j.get('rc')))}). <a class='btn small' "
                f"href='/system/logs?job={_e(n)}'>Its log →</a></p>")
    card = ERROR_APP_CARD.get(app, "")
    return (f"<p class=bad>The snapshot is over two days old, though {_e(name)} is on and its last run didn't fail. "
            f"<a class='btn small' href='/system/logs?job={_e(n)}'>Its log →</a>"
            + (f" <a class='btn small' href='/settings?tab=integrations&amp;open={card}#int-{card}'>Check the "
               "connection →</a>" if card else "") + "</p>")


def snapshot_empty_html(n, j, back):
    """no snapshot yet: the read-only snapshot job's Turn on and run now… (off) or Run now (on)"""
    if not j.get("enabled"):
        return turn_on_form(n, back)
    return run_now_cell(n, j, back) or ""


def media_lead(d, jobs, now=None, failed=False, card=False):
    """Media servers → Jellyfin / Emby: the plain answer, as Plex's (plex_lead): do the server and the arrs agree (and
    when that was checked), is the date fix on (with the one place to turn it on), and where its address and key are.
    failed: the newest media-check run failed at job level (job_pill says failed); the saved report is then older
    than that run, so the answer says the check failed first and what the last good check found after it. card: the
    date fix card below holds the picking step and the turn-on step (H6), so the lead only points to it"""
    sv, kind = d.get("label") or "Jellyfin", d.get("server") or "jellyfin"
    pc = d.get("check")
    bits = []

    def found_words(pc):
        found = ms_disagree_n(pc)
        return ("nothing in what it read" if not found and (pc.get("not_read") or pc.get("watch_unread")) else
                "they agree" if not found else f"they disagree on {plural(found, 'item')}"), found

    if failed:
        bits.append(f"<b>The last {_e(sv)} check failed</b>: the reason is under {_e(sv)} check below.")
        if isinstance(pc, dict) and not pc.get("error") and pc.get("at"):
            words, found = found_words(pc)
            words = "nothing to compare" if not found and ms_none_compared(pc) else words
            when = rel_time(pc.get("at"), now)
            bits.append(f"The last good check{_e(' (' + when + ')' if when else '')} found {_e(words)}"
                        + (": <a href='/fix?area=plex'>see them on To fix</a>." if found else "."))
            bits += [x for x in (ms_unmanaged_line(pc, sv),) if x]
    elif isinstance(pc, dict) and pc.get("error"):
        bits.append(f"<b>{_e(sv)} was not read</b> in the last check: the reason is under {_e(sv)} check below.")
    elif isinstance(pc, dict) and ms_none_compared(pc) and not found_words(pc)[1]:
        bits.append(f"<b>Nothing compared yet</b>: no {_e(sv)} library covers your libraries' folders, so the "
                    f"{_e(sv)} check had nothing to compare ({_e(sv)} check below).")
    elif isinstance(pc, dict):
        found = found_words(pc)[1]
        when = f" (checked {rel_time(pc.get('at'), now)})" if pc.get("at") and rel_time(pc.get("at"), now) else ""
        bits.append(f"<b>{ms_agree_words(pc, sv)}</b>{_e(when)}." if not found else
                    f"<b>{_e(sv)}, Radarr and Sonarr disagree on {plural(found, 'item')}</b>{_e(when)}: "
                    "<a href='/fix?area=plex'>see them on To fix</a>.")
        bits += [x for x in (ms_unmanaged_line(pc, sv),) if x]
    else:
        bits.append("<b>Not checked yet</b>: the " + _e((ms_cadence(jobs, "media-check", "weekly") + f" {sv} check")
                                                        .strip()) + f" compares {_e(sv)} with Radarr and Sonarr.")
    card = f"/settings?tab=integrations&open={kind}#int-{kind}"
    if d.get("sections_set") is False and not card:
        # connected, and no library picked: the snapshot and the date fix save nothing (1.5), the step before
        # Schedule's (with the date fix card below, the card says it)
        bits.append(f"<span class=warn>{_e(ms_no_sections_words(sv))}</span> <a href='{_e(card)}'>Tick them on "
                    f"{_e(sv)}&#x27;s card</a>.")
    fix_on = (jobs.get("media-addedat") or {}).get("enabled")
    snap_on = (jobs.get("media-snapshot") or {}).get("enabled")
    # the link goes to the row to turn on next: the snapshot first (the date fix reads it), then the date fix
    how = ("" if fix_on else
           " (<a href='" + schedule_href("media-addedat") + "'>turn it on under Settings → Schedule</a>)." if snap_on else
           " (<a href='" + schedule_href("media-snapshot") + "'>turn on its dates snapshot, then the date fix, under "
           "Settings → Schedule</a>).")
    if card and not fix_on and d.get("sections_set") is False:
        how = f". How to turn it on is under {_e(sv)} date fix, below."
    # review 5 (C6): one fact a line
    bits.append(f"Date fix: <b>{'on' if fix_on else 'off'}</b>.")
    if not fix_on and how.startswith(". "):
        bits.append(f"It keeps upgraded titles from showing as new in {_e(sv)}.")
        bits.append(how[2:])
    else:
        bits.append(f"It keeps upgraded titles from showing as new in {_e(sv)}" + ("." if fix_on else how))
    return ("<p class=pans>" + "".join(f"<span class=ln>{b}</span>" for b in bits) + f"</p><p class=mut>{_e(sv)}&#x27;s address and key are on "
            f"<a href='{_e(card)}'>Settings → Integrations → {_e(sv)}</a>.</p>")


# a media server check's counts in the words To fix uses for the same rows (one name for each kind of row)
MS_CHECK_COUNT_WORDS = {"missing": "not in {s}", "stale": "in {s} at a path no app has", "unmatched": "unmatched in {s}",
                        "unmanaged": "played by {s}, in no Radarr/Sonarr",
                        "duplicates": "several versions in {s}", "watched_lost": "watched before, unwatched now",
                        "shared_ids": "sharing one id in {s}"}


def ms_disagree_n(pc):
    """1.1.3 (MEDIA-14): a check's rows to look at (To fix → Media server out of step): every count but the files the
    server plays that no app has, which are space, not a disagreement"""
    return sum(_int(v) for k, v in ((pc or {}).get("counts") or {}).items() if k != "unmanaged")


def ms_unmanaged_line(pc, sv):
    """the files a media server plays that no app has, as a sentence with its own link ('' for none)"""
    n = _int(((pc or {}).get("counts") or {}).get("unmanaged"))
    return (f"{plural(n, 'file')} {_e(sv)} plays {'is' if n == 1 else 'are'} in no app: "
            "<a href='/fix?tab=storage'>see Storage ideas</a>.") if n else ""


def ms_counts_line(found, sv):
    """a check's counts, each part with the list that holds it"""
    rest, un = {k: v for k, v in found.items() if k != "unmanaged"}, ms_unmanaged_line({"counts": found}, sv)
    return (f"<p>{ms_counts_html(rest, sv)} · <a href='/fix?area=plex'>see them on To fix</a></p>" if rest else "") + (
        f"<p>{un}</p>" if un else "")


def ms_counts_html(found, sv):
    """'<b>2</b> not in Plex · <b>1</b> several versions in Plex' for a check's non-zero counts"""
    return " · ".join(f"<b>{_int(v)}</b> {_e(MS_CHECK_COUNT_WORDS.get(k, k.replace('_', ' ')).format(s=sv))}"
                      + (" (To fix lists the first 500)" if k == "unmatched" and _int(v) > 500 else "")
                      for k, v in found.items())


def ms_check_result(pc, found, sv):
    """the check section's answer: its counts, or "Clean" only when every library was read and compared (1.2.10,
    S10-4), and which ones weren't read"""
    unread = pc.get("not_read") or []
    said = ("<p class=mut>Nothing was compared: see the libraries below.</p>" if not found and ms_none_compared(pc) else
            ms_counts_line(found, sv) if found else
            "<p class=mut>Nothing found in the libraries it read.</p>" if unread else
            "<p class=mut>Nothing found in what it read. The watched state couldn't be read.</p>" if pc.get("watch_unread") else
            f"<p class=ok>Clean: {_e(sv)}, Radarr and Sonarr agree.</p>")
    return said + (f"<p class=warn>Not read by this check: {_e(', '.join(unread))}. What an earlier check found there "
                   "is kept.</p>" if unread else "")


def ms_agree_words(pc, sv):
    """a media server page's lead when the check found nothing: "agree" only when it read every library, and the
    watched state when it was wanted"""
    return "Nothing found in the libraries the last check read" if (pc or {}).get("not_read") else \
        "Nothing found in what the last check read" if (pc or {}).get("watch_unread") else \
        f"{_e(sv)}, Radarr and Sonarr agree"


def job_cadence(spec):
    """"weekly" (a weekday set), "daily" (a time of day) or "" (every so many hours) from a job's schedule: the word
    a page puts before the job's name"""
    spec = spec if isinstance(spec, dict) else {}
    return "" if "every_hours" in spec or spec.get("cron") else "weekly" if spec.get("weekday") else "daily"


def ms_cadence(jobs, n, dflt):
    """the check's cadence word as it is scheduled ("weekly" by default; "" for every so many hours)"""
    c = ((jobs or {}).get(n) or {}).get("cadence")
    return c if c in ("weekly", "daily", "") else dflt


def ms_none_compared(pc):
    """a check report whose every library lies outside the server's libraries: it compared nothing, so "they agree"
    would be a guess"""
    ins = [v for v in ((pc or {}).get("instances") or {}).values() if isinstance(v, dict)] if isinstance(pc, dict) \
        else []
    return bool(ins) and not any(v.get("in_plex_roots", True) for v in ins)


def ms_job_result(n, j):
    """a Jobs fold row's line under its pill: a needs-setup run in words (never a raw config key), else its
    summary"""
    if needs_setup(j):
        return last_run_words(n, j).said
    return summary_text(j.get("summary"))


def ms_check_job_cell(n, j, pc, sv):
    """the check's Jobs fold cell: (pill, line). A run that compared nothing is a gray "nothing compared", also when
    its saved headline is an older "clean" and its report covers no library (pc: the page's check report)"""
    kind, pill = job_pill(n, j)
    if kind == "ok" and isinstance(pc, dict) and not pc.get("error") and ms_none_compared(pc) and \
            not sum(_int(v) for v in (pc.get("counts") or {}).values()):
        kind, pill = "unchecked", NOTHING_COMPARED_PILL
    if kind == "unchecked":
        return pill, f"No {sv} library covers your libraries' folders"
    return pill, ms_job_result(n, j)


def ms_check_table(instances, sv, kind):
    """the check's libraries: its files and how many are not in the server. A library no server library covers was
    never compared: "–" (not checked), never a 0 that reads as "all there"; when most rows share that, it is said
    once above the table instead of on every row"""
    # 1.3.0 (F12-8): the libraries with something missing first, those not compared last, each group in its own order
    rows = sorted(((n, v) for n, v in (instances or {}).items() if isinstance(v, dict)),
                  key=lambda x: (not x[1].get("in_plex_roots", True), -_int(x[1].get("missing"))))
    if not rows:
        return ""
    unc = [n for n, v in rows if not v.get("in_plex_roots", True)]
    card = f"/settings?tab=integrations&open={kind}#int-{kind}"
    # only Folders changes what the check covers (the libraries ticked on the card are the date fix's, not the
    # check's): Plex's path = this machine's path
    where = (f"set Folders on <a href='{_e(card)}'>{_e(sv)}&#x27;s card</a> ({_e(sv)}&#x27;s path = this machine&#x27;s "
             f"path). A library {_e(sv)} doesn&#x27;t hold needs nothing")
    once = len(unc) >= 2 and len(unc) * 2 >= len(rows)
    none = once and len(unc) == len(rows)
    out = []
    if none:                                           # a table of dashes says nothing: it waits in a fold
        out.append(f"<p><span class=warn>{len(rows)} libraries, none compared. No {_e(sv)} library covers these libraries&#x27; "
                   f"folders:</span> {where}.</p><details class=hfold><summary>The {len(rows)} libraries</summary>")
    elif once:
        # H6: the warning in amber, its link in the page's own link style (p.warn would turn it amber, underlined)
        out.append(f"<p><span class=warn>{plural(len(unc), 'library', 'libraries')}: no {_e(sv)} library covers their folders, "
                   f"so they were not checked (–):</span> {where}.</p>")
    out.append(f"<table><tr><th>library</th><th class=num>files</th><th class=num>not in {_e(sv)}</th></tr>")
    for n, v in rows:
        cov = v.get("in_plex_roots", True)
        note = "" if cov or once else f" <span class=warn>(no {_e(sv)} library covers its folders: {where})</span>"
        miss = (f"{_int(v.get('missing')):,}" if cov else
                f"<span class=mut title='Not checked: no {_e(sv)} library covers its folders'>–"
                "<span class=sr> not checked</span></span>")
        out.append(f"<tr><td>{_e(n)}{note}</td><td class=num>{_int(v.get('files')):,}</td><td class=num>{miss}</td></tr>")
    out.append("</table>" + "</details>" * none)
    return "".join(out)


def ms_jobs_note(jobs, snap, fix, check, what):
    """the Jobs fold's last line: only what is still off, each with its own Schedule row (what: "Plex",
    "Jellyfin")"""
    j = lambda n: (jobs or {}).get(n) or {}  # noqa: E731
    off = [(n, w) for n, w in ((snap, "the dates snapshot"), (fix, "the date fix"), (check, f"the {what} check"))
           if not j(n).get("enabled")]
    if not off:
        return ""
    links = [f"<a href='{schedule_href(n)}'>{_e(w)}</a>" for n, w in off]
    said = links[0] if len(links) == 1 else ", ".join(links[:-1]) + " and " + links[-1]
    # H6: each link opens its own row on Settings → Schedule; how to turn the date fix on is said once, above
    return f"<p class=mut>Still off: {said}.</p>"


def ms_dry_run_fold(cmd, prefixed=False):
    """the date fix's dry run to paste: one fold, with where to paste it. prefixed: the line starts with the
    service's exec prefix (docker exec, or the owner's own), so it goes in the server's terminal; a bare line goes
    where Optimizearr runs (a clone on this machine, or inside its container)"""
    where = ("Paste it in a terminal on the server (on Unraid: the Terminal button at the top right of its web page)."
             if prefixed else "Paste it in a terminal where Optimizearr runs. In a container, that is its Console. On Unraid, "
             "open the Docker tab, click Optimizearr's icon, then Console.")
    return ("<details class=hfold><summary>A dry run you can paste (it changes nothing)</summary>"
            f"<p class=mut>{where}</p><code class=cmd>{_e(cmd)}</code></details>")


def render_media(d, note="", err=""):
    """/media: Jellyfin or Emby, laid out as Plex's page: the plain answer first, then the snapshot, the last date
    fix, its undo and the check (with Check again and its libraries), and the jobs folded last. What media-snapshot
    and media-addedat last did, and media-check's counts, for one server (the picker switches). Never a Run now for
    media-addedat (it writes); the undo is a dry-run command to paste. A row's button puts one item's date back
    (asks first)."""
    now, kind, sv = d.get("now"), d.get("server"), d.get("label") or "Jellyfin"
    here = f"/media?server={kind}"
    out = [flash_html(note, err)]
    if not d.get("configured"):
        # nothing below can run without it: where to connect it (a link that needs no file), the config block when
        # the shipped example is there, and one line on what the page shows afterwards
        out.append(f"<section><p>{_e(sv)} isn't connected yet, so its jobs have nothing to do.</p>" +
                   (setup_snippet(kind) or setup_link_html(kind)) + "</section><p class=mut>Once it is connected, "
                   "this page shows its jobs, the date snapshot, the last date fix and the library check.</p>")
        # the same About box, and no Check again: media-check would check the other server, not this one
        # intro "...: not connected" has no PAGE_ACTIONS entry (see NO_ACTIONS_SUFFIX there), so no toolbar Check again
        return page("Jellyfin / Emby", "".join(out), current=here, doc_title=sv,
                    intro="Jellyfin / Emby" + NO_ACTIONS_SUFFIX)
    jobs = d.get("jobs") or {}
    # the check's newest run: when it failed, the saved report is older than it (the lead and the check say so)
    mj = JOB_INFO_FN("media-check") or {}
    failed = job_pill("media-check", mj)[0] == "failed"
    # nothing yet in the snapshot, the last run or the undo: one date fix card (below) holds the picking step
    card = not d.get("snapshot") and not d.get("last_run") and not ((d.get("undo") or {}).get("command"))
    out.append(media_lead(d, jobs, now, failed, card=card))
    sn = d.get("snapshot")
    mark = len(out)
    out.append("<section><h2>Snapshot</h2>")
    if sn:
        age = sn.get("age_h")
        cls = "bad" if age is not None and age > 48 else ""
        out.append(f"<p>Taken {_e((sn.get('at') or '')[:16].replace('T', ' '))} "
                   f"<span class='mut {cls}'>({_e(rel_time(sn.get('at'), now) or 'unknown age')})</span>: "
                   f"<b>{_int(sn.get('items')):,}</b> dates remembered</p><table class=snapt><tr><th>library</th><th>type</th>"
                   "<th class=num>items now</th><th class=num>remembered</th></tr>")
        for x in sn.get("sections") or []:
            out.append(snapshot_row(x))
        out.append("</table>" + snapshot_diff_note(sn.get("sections")))
        if cls:
            out.append(snapshot_stale_html("media-snapshot", jobs.get("media-snapshot") or {}, kind))
    elif d.get("sections_set") is False:
        out.append(ms_no_sections_short(f"/settings?tab=integrations&open={kind}#int-{kind}", "p"))
    else:
        out.append(f"<p class=mut>No snapshot yet: the {_e(sv)} dates snapshot saves it (nightly once it is on, "
                   "under Settings → Schedule).</p>"
                   + snapshot_empty_html("media-snapshot", jobs.get("media-snapshot") or {}, here))
    out.append("</section>")
    lr = d.get("last_run")
    out.append(f"<section><h2>Last {_e(sv)} date fix run</h2>")
    if lr:
        mode = ("<span class='pill p-mut'>ran · nothing to change</span>" if lr["mode"] == "apply" and not lr["rows"]
                else "<span class='pill p-ok'>applied</span>" if lr["mode"] == "apply" else REPORT_ONLY_PILL)
        out.append(f"<p>{mode} {_e((lr.get('at') or '')[:16].replace('T', ' '))} "
                   f"<span class=mut>({_e(rel_time(lr.get('at'), now))})</span> · looked back "
                   f"{_e(plural(lr['days'], 'day') if lr.get('days') is not None else '? days')} · "
                   f"{date_fix_count_words(lr)}</p>")
        if lr.get("error"):
            out.append(f"<div class='bad errbox'>{error_fix_html(lr['error'], kind)}</div>")
        if lr["rows"]:
            head = (f"<tr><th>title</th><th>library</th><th>upgraded</th><th>{_e(sv)} had</th>"
                    "<th>put back to</th><th>from</th><th>result</th><th class=act><span class=sr>Actions</span></th></tr>")
            trs = []
            for r in lr["rows"][:ROW_CAP]:
                res = r.get("result") or ""
                cls = "bad" if res.startswith("FAILED") else ("ok" if res == "put back" else "mut")
                trs.append(f"<tr><td>{_e(r.get('title'))}<div class=mut>{_e(r.get('instance'))}</div></td>"
                           f"<td>{_e(r.get('section'))}</td><td>{_date(r.get('upgraded'))}</td>"
                           f"<td>{_date(r.get('old'))}</td><td>{_date(r.get('new'))}</td><td>{_e(r.get('source'))}</td>"
                           f"<td class={cls}>{_e(res)}</td><td class=act>{ms_row_acts(kind, r)}</td></tr>")
            if len(lr["rows"]) > ROW_CAP:
                trs.append(f"<tr><td colspan=8 class=mut>… and {len(lr['rows']) - ROW_CAP} more (/api/media has "
                           "them all)</td></tr>")
            out.append(fold_rows(("media-addedat", kind), head, trs))
        if lr.get("skipped"):
            out.append("<table><tr><th>skipped because</th><th>items</th></tr>" + "".join(
                f"<tr><td>{_e(k)}</td><td>{v}</td></tr>" for k, v in sorted(lr["skipped"].items(),
                                                                          key=lambda kv: -kv[1])) + "</table>")
    else:
        out.append(f"<p class=mut>No run recorded yet. Every {_e(sv)} date fix run, dry or applied, is recorded "
                   "here.</p>")
    if d.get("dry_run"):
        out.append(ms_dry_run_fold(d["dry_run"], d.get("exec_prefix")))
    out.append("</section>")
    u = d.get("undo")
    out.append("<section><h2>Undo</h2>")
    if u and u.get("command"):
        out.append(f"<p class=pline>Newest run: {journal_html(u['journal'])}.</p><div class=btnrow>{undo_button(u['journal'])} "
                   "<span class=mut>shows what goes back, then asks</span></div>" + undo_cmd(u["command"], "On the server: this dry run "
                   "shows what an undo would put back. Add --apply to do it."))
    else:
        out.append(f"<p class=mut>The date fix has never changed anything in {_e(sv)}.</p>")
    out.append(ALL_UNDOS + "</section>")
    if not sn and not lr and not (u and u.get("command")):
        # nothing yet in any of the three: one empty-state card, one line each, as on Plex's page
        del out[mark:]
        # review3 A1: an ordinary card (left-aligned, a heading bar), not the centered empty state with its circle
        sj = jobs.get("media-snapshot") or {}
        out.append("<section class=msempty>"
                   f"<h2>{_e(sv)} date fix</h2><p>Puts an upgraded title's added date back in {_e(sv)}, so it "
                   f"doesn't show as new. Nothing has been changed to {_e(sv)} yet, so there is nothing to undo. To use it:</p>"
                   "<ul class=help>"
                   + (ms_pick_libraries_li(sv, f"/settings?tab=integrations&open={kind}#int-{kind}")
                      if d.get("sections_set") is False else
                      f"<li>{_e(plex_snapshot_words(sj, now).replace('Plex', sv))}</li>")
                   + f"<li>No run recorded yet: each {_e(sv)} date fix run, dry or applied, is listed here.</li></ul>"
                   + (snapshot_empty_html("media-snapshot", sj, here) if d.get("sections_set") is not False else
                      plex_turn_on_words(jobs, "media-snapshot", "media-addedat"))
                   + (ms_dry_run_fold(d["dry_run"], d.get("exec_prefix")) if d.get("dry_run") else "") + "</section>")
    pc = d.get("check")
    out.append(f"<section><h2>{_e(sv)} check</h2>")
    # its last run failed (the server down, its key refused): why, in words, where to check (mj, failed: above)
    if failed:
        out.append(f"<div class='bad errbox'>The last check failed: {error_fix_html(mj.get('summary'), kind)}</div>")
    if pc and pc.get("error"):
        out.append(f"<div class='bad errbox'>{_e(sv)} was not read: {error_fix_html(pc['error'], kind)}</div>")
    elif pc:
        found = {k: v for k, v in (pc.get("counts") or {}).items() if v}
        out.append(f"<p class=mut>{when_rel_html(pc.get('at'), now)}"
                   + ("" if pc.get("watch_read") else " · watched state not read") + "</p>")
        out.append(ms_check_result(pc, found, sv))
    else:
        out.append(f"<p class=mut>No {_e(sv)} check report yet: the "
                   + _e((ms_cadence(jobs, "media-check", "weekly") + f" {sv} check").strip())
                   + f" fills this (files Radarr and Sonarr have that {_e(sv)} doesn't).</p>")
    # S18: Check again is the toolbar's (the same read-only Run now); the card has its own button only as Check now,
    # before there is any report. Then the libraries it compared
    if not (pc or failed):
        out.append(run_now_cell("media-check", mj, here, "Check now", "small"))
    if pc and not pc.get("error") and pc.get("instances"):
        out.append(ms_check_table(pc["instances"], sv, kind))
    out.append("</section>")
    # the jobs table goes last, folded, as on Plex's page: the answer comes first
    out.append("<section class=fold id=jobs><details><summary><h2>Jobs <span class=mut>(3)</span></h2></summary>"
               "<table><tr><th>job</th><th>state</th><th>result</th><th>last run</th><th>next</th></tr>")
    for n, what in (("media-snapshot", "nightly"), ("media-addedat", f"changes {sv}"),
                    # H6: the check's own sentence already says it reads only: the cadence alone beside it
                    ("media-check", ms_cadence(jobs, 'media-check', 'weekly'))):
        j = jobs.get(n) or {}
        pill, said = ms_check_job_cell(n, j, pc if n == "media-check" else None, sv)
        out.append(f"<tr><td>{job_name_html(n, what)}</td>"
                   f"<td>{'<span class=ok>on</span>' if j.get('enabled') else '<span class=mut>off</span>'}</td>"
                   f"<td>{pill}<div class=mut>{_e(said)}</div></td><td>{when_cell(j.get('last'), now)}</td>"
                   f"<td>{when_cell(j.get('next'), now, future=True) if j.get('enabled') else '<span class=mut>off</span>'}</td></tr>")
    stt = d.get("state") or {}
    last_ok = (stt.get("last_ok") or "never")[:16].replace("T", " ")
    out.append(f"</table><p>Dates last put back on {_e(sv)}: <b>{_e(last_ok)}</b>"
               + (f" <span class=mut>({_e(rel_time(stt['last_ok'], now))})</span>" if stt.get("last_ok") else "")
               + f" · titles held by an undo: <b>{_int(stt.get('undo_held'))}</b></p>"
               + ms_jobs_note(jobs, "media-snapshot", "media-addedat", "media-check", sv)
               + "<p class=mut>Only an item's date added changes, never later than now, matched by its movie or show "
               "id.</p></details></section>")
    return page("Jellyfin / Emby", "".join(out), current=here, doc_title=sv)


def render_plex(d, cmd=None, note="", err=""):
    """/plex: What plex-snapshot and plex-addedat last did, and plex-check's counts. Never a Run now for
    plex-addedat (it writes); the undo is a dry-run command to paste. A row's buttons refresh one item, or fix one
    item's date added (asks first)."""
    now = d.get("now")
    out = [flash_html(note, err)]
    if not d.get("configured"):
        out.append("<section><p>Plex isn't connected yet, so its jobs have nothing to do.</p>" +
                   setup_snippet("plex") + "</section><p class=mut>Once it is connected, this page shows its jobs, "
                   "the date snapshot, the last date fix and the library check.</p>")
        return page("Plex", "".join(out), current="/media?server=plex")
    jobs = d.get("jobs") or {}
    # nothing yet in the snapshot, the last run or the undo: one Plex date fix card (below) holds the turn-on step
    card = not d.get("snapshot") and not d.get("last_run") and not d.get("undo")
    out.append(plex_lead(d, jobs, now, card=card))
    # the jobs table goes last, folded: the answer (the lead, then the date fix and the check) comes first
    jobs_at = len(out)
    out.append("<section class=fold id=jobs><details><summary><h2>Jobs <span class=mut>(3)</span></h2></summary><table><tr>"
               "<th>job</th><th>state</th><th>result</th><th>last run</th><th>next</th></tr>")
    for n, what in (("plex-snapshot", "nightly"), ("plex-addedat", "changes Plex"),
                    # H6: the check's own sentence already says it reads only: the cadence alone beside it
                    ("plex-check", ms_cadence(jobs, 'plex-check', 'weekly'))):
        j = jobs.get(n) or {}
        pill, said = ms_check_job_cell(n, j, d.get("plex_check") if n == "plex-check" else None, "Plex")
        out.append(f"<tr><td>{job_name_html(n, what)}</td>"
                   f"<td>{'<span class=ok>on</span>' if j.get('enabled') else '<span class=mut>off</span>'}</td>"
                   f"<td>{pill}<div class=mut>{_e(said)}</div></td><td>{when_cell(j.get('last'), now)}</td>"
                   f"<td>{when_cell(j.get('next'), now, future=True) if j.get('enabled') else '<span class=mut>off</span>'}</td></tr>")
    stt = d.get("state") or {}
    out.append(f"</table><p>Dates last put back: <b>{_e((stt.get('last_ok') or 'never')[:16].replace('T', ' '))}</b>"
               + (f" <span class=mut>({_e(rel_time(stt['last_ok'], now))})</span>" if stt.get("last_ok") else "")
               + f" · titles held by an undo: <b>{_int(stt.get('undo_held'))}</b></p><p class=mut>The next "
               "run of the date fix looks back to the last complete one. An item an undo put back keeps that date "
               "until it is upgraded again.</p>" + ms_jobs_note(jobs, "plex-snapshot", "plex-addedat", "plex-check", "Plex")
               + "</details></section>")
    jobs_html = "".join(out[jobs_at:])
    del out[jobs_at:]
    sn = d.get("snapshot")
    # live review (system-16): which libraries feed each section is a column of the snapshot table, not a second list
    feeds = snapshot_feeds(d.get("last_run")) if sn else None
    mark = len(out)
    out.append("<section><h2>Snapshot</h2>")
    if sn:
        age = sn.get("age_h")
        cls = "bad" if age is not None and age > 48 else ""
        out.append(f"<p>Taken {_e((sn.get('at') or '')[:16].replace('T', ' '))} "
                   f"<span class='mut {cls}'>({_e(rel_time(sn.get('at'), now) or 'unknown age')})</span>: "
                   f"<b>{_int(sn.get('items')):,}</b> dates remembered</p><table class=snapt><tr><th>section</th><th>type</th>"
                   + ("<th>fed by</th>" if feeds is not None else "")
                   + "<th class=num>items now</th><th class=num>remembered</th></tr>")
        for x in sn.get("sections") or []:
            out.append(snapshot_row(x, feeds))
        out.append("</table>" + snapshot_diff_note(sn.get("sections")))
        if cls:
            out.append(snapshot_stale_html("plex-snapshot", jobs.get("plex-snapshot") or {}, "plex"))
    elif d.get("sections_set") is False:
        out.append(ms_no_sections_short(PLEX_SECTIONS_HREF, "p"))
    else:
        out.append("<p class=mut>No snapshot yet: the Plex dates snapshot saves it (nightly once it is on, under Settings → Schedule).</p>"
                   + snapshot_empty_html("plex-snapshot", jobs.get("plex-snapshot") or {}, "/media?server=plex"))
    out.append("</section>")
    lr = d.get("last_run")
    out.append("<section><h2>Last Plex date fix run</h2>")
    if lr:
        # B23: a run that changed nothing isn't green: "ran · nothing to change", neutral
        mode = ("<span class='pill p-mut'>ran · nothing to change</span>" if lr["mode"] == "apply" and not lr["rows"]
                else "<span class='pill p-ok'>applied</span>" if lr["mode"] == "apply" else REPORT_ONLY_PILL)
        out.append(f"<p>{mode} {_e((lr.get('at') or '')[:16].replace('T', ' '))} "
                   f"<span class=mut>({_e(rel_time(lr.get('at'), now))})</span> · looked back "
                   f"{_e(plural(lr['days'], 'day') if lr.get('days') is not None else '? days')} · "
                   f"{date_fix_count_words(lr)}</p>")
        if lr.get("sections") and feeds is None:
            out.append(media_section_map_html(lr["sections"]))
        if lr.get("error"):
            out.append(f"<div class='bad errbox'>{error_fix_html(lr['error'], 'plex')}</div>")
        if lr["rows"]:
            head = ("<tr><th>title</th><th>section</th><th>upgraded</th><th>Plex had</th><th>put back to</th>"
                    "<th>from</th><th>result</th><th class=act><span class=sr>Actions</span></th></tr>")
            trs = []
            for r in lr["rows"][:ROW_CAP]:
                res = r.get("result") or ""
                cls = "bad" if res.startswith("FAILED") else ("ok" if res == "put back" else "mut")
                trs.append(f"<tr><td>{_e(r.get('title'))}<div class=mut>{_e(r.get('instance'))}</div></td>"
                           f"<td>{_e(r.get('section'))}</td><td>{_date(r.get('upgraded'))}</td>"
                           f"<td>{_date(r.get('old'))}</td><td>{_date(r.get('new'))}</td><td>{_e(r.get('source'))}{' (renamed)' if r.get('change') == 'renamed' else ''}</td>"
                           f"<td class={cls}>{_e(res)}</td><td class=act>"
                           f"{plex_row_acts(r) if d.get('configured') else ''}</td></tr>")
            if len(lr["rows"]) > ROW_CAP:
                trs.append(f"<tr><td colspan=8 class=mut>… and {len(lr['rows']) - ROW_CAP} more (/api/plex has them "
                           "all)</td></tr>")
            out.append(fold_rows("plex-addedat", head, trs))
        if lr.get("skipped"):
            out.append("<table><tr><th>skipped because</th><th>items</th></tr>" + "".join(
                f"<tr><td>{_e(k)}</td><td>{v}</td></tr>" for k, v in sorted(lr["skipped"].items(),
                                                                          key=lambda kv: -kv[1])) + "</table>")
    else:
        out.append("<p class=mut>No run recorded yet. Every Plex date fix run, dry or applied, is recorded here.</p>")
    if cmd:
        out.append(ms_dry_run_fold(cmd(["plex-addedat", "--days", "2"]), d.get("exec_prefix")))
    out.append("</section>")
    u = d.get("undo")
    out.append("<section><h2>Undo</h2>")
    if u:
        out.append(f"<p class=pline>Newest run: {journal_html(u['journal'])}.</p><div class=btnrow>{undo_button(u['journal'])} "
                   "<span class=mut>shows what goes back, then asks</span></div>" + undo_cmd(u["command"], "On the server: this dry run "
                   "shows what an undo would put back. Add --apply to do it."))
    else:
        out.append("<p class=mut>The date fix has never changed anything in Plex.</p>")
    out.append(ALL_UNDOS + "</section>")
    if not sn and not d.get("last_run") and not u:
        # nothing yet in any of the three: one empty-state card, one line each, not three gray boxes
        del out[mark:]
        # review3 A1: an ordinary card (left-aligned, a heading bar), not the centered empty state with its circle
        out.append("<section class=msempty><h2>Plex date fix</h2><p>Puts an upgraded title's added date back "
                   "in Plex, so it doesn't show as new. Nothing has been changed in Plex yet, so there is nothing to "
                   "undo.</p><ul class=help>"
                   + (ms_pick_libraries_li("Plex", PLEX_SECTIONS_HREF) if d.get("sections_set") is False else
                      f"<li>{_e(plex_snapshot_words(jobs.get('plex-snapshot') or {}, now))}</li>")
                   + "<li>No run recorded yet: each Plex date fix run, dry or applied, is listed here.</li></ul>"
                   + plex_turn_on_words(jobs)
                   + (snapshot_empty_html("plex-snapshot", jobs.get("plex-snapshot") or {}, "/media?server=plex")
                      if d.get("sections_set") is not False else "")
                   + (ms_dry_run_fold(cmd(["plex-addedat", "--days", "2"]), d.get("exec_prefix")) if cmd else "") + "</section>")
    pc = d.get("plex_check")
    out.append("<section><h2>Plex check</h2>")
    # its last run failed (Plex down, its token refused): why, in words, where to check, and Check again
    pj = JOB_INFO_FN("plex-check") or {}
    if job_pill("plex-check", pj)[0] == "failed":
        out.append(f"<div class='bad errbox'>The last check failed: {error_fix_html(pj.get('summary'), 'plex')}</div>"
                   + run_now_cell("plex-check", pj, "/media?server=plex", "Check again", "small"))
    if pc:
        found = {k: v for k, v in (pc.get("counts") or {}).items() if v}
        out.append(f"<p class=mut>{when_rel_html(pc.get('at'), now)}</p>")
        out.append(ms_check_result(pc, found, "Plex"))
        if pc.get("instances"):
            out.append(ms_check_table(pc["instances"], "Plex", "plex"))
    else:
        out.append("<p class=mut>No Plex check report yet: the " + _e((ms_cadence(jobs, "plex-check", "weekly") +
                                                                     " Plex check").strip()) + " fills this (files Radarr and Sonarr have "
                   "that Plex doesn't).</p>" + run_now_cell("plex-check", pj, "/media?server=plex", "Check now", "small"))
    out.append("</section>")
    out.append(jobs_html)
    return page("Plex", "".join(out), current="/media?server=plex")


KEY_STATE = {"env": ("ok", "set in the container (it wins over a saved key)"),
             "saved": ("ok", "saved"),
             "moved": ("bad", "saved for another address: not used until you save it again"),
             "unset": ("mut", "not set: the jobs that read it fail until it is saved")}
# download clients whose user name and password are optional: many run without a login (a LAN bypass), so a blank
# one is said as optional, never as a failing key, unless the client is known to have asked for one
LOGIN_OPTIONAL_KINDS = ("qbit", "transmission", "deluge", "rtorrent", "nzbget")


def key_is_optional(r):
    """a Keys row (or step 5 slot) that is only a download client's login: user name or password"""
    labels = [str(x) for x in r.get("labels") or [r.get("label") or ""]]
    return r.get("kind") in LOGIN_OPTIONAL_KINDS and bool(labels) and all(
        re.search(r"(?:user name|password)(?: at \S+)?(?: \(.*\))?\Z", x) for x in labels)


def key_state_words(r):
    """(class, words) for a key's state; a blank optional login says it is optional (or that the client asked for
    one, when that is known: r["login_asked"]) instead of "not set: the jobs fail" """
    app = arrtool.DL_CLIENT_LABELS.get(r.get("kind"), "it")
    if r.get("state") == "unset" and key_is_optional(r):
        if r.get("login_asked"):
            return "bad", f"{app} asked for a login: add its user name and password"
        return "mut", f"Optional: leave blank if {app} doesn't ask for a login"
    return KEY_STATE.get(r.get("state"), ("mut", ""))


KEY_TESTS = "key-tests.json"          # state: each key's last test (when, passed or not, the words; never the key)

# a key's name in a test line or a sentence: "Plex token", "Bazarr API key (server: kr)", "Radarr API key (library:
# radarr-4k)" (one bracket at the end, which may hold a colon)
KEY_LABEL_RX = r"[^:.()\n]{1,80}(?: \([^()\n]{1,120}\))?"
_KEY_FAILED_LEAD_RX = re.compile(r"(?:^|(?<=\. ))" + KEY_LABEL_RX + r" failed the test: ")
_KEY_RESULT_LEAD_RX = re.compile(r"^" + KEY_LABEL_RX + r" (?:works|failed the test): ")

# the download clients' logins: where each is set (Keys' "Where to find it" line); the others' keys come from
# arrtool.CONN_KEY_WHERE
KEY_LOGIN_WHERE = {"qbit": "Use the user name and password of qBittorrent's web page (Tools → Options → Web UI → "
                           "Authentication).",
                   "transmission": "Use the user name and password Transmission's web page asks for (its RPC "
                                   "user name and password, in Transmission's own settings).",
                   "deluge": "Use the password of Deluge's web page (Preferences → Interface → Password).",
                   "rtorrent": "Use the user name and password of the web server in front of rTorrent (ruTorrent's "
                               "login).",
                   "nzbget": "In NZBGet: Settings → Security → ControlUsername and ControlPassword."}
# where a container variable is changed on Unraid (4.10): the template's field carries the variable's name
UNRAID_EDIT_WORDS = "Unraid: Docker → Optimizearr → Edit → "
# what reads a key besides the jobs in JOB_NEEDS (Remove…'s confirm names them)
KEY_USED_BY = {"tautulli": ("the upgrade search (it searches titles played lately first)", "Leaving Soon", "the watch audit"),
               "seerr": ("Leaving Soon (its requested-titles rule)",),
               "plex": ("the Plex page", "Leaving Soon", "the upgrade search's order, without Tautulli"),
               "jellyfin": ("the Jellyfin page", "Leaving Soon"),
               "emby": ("the Emby page", "Leaving Soon"),
               "cross_seed": ("the cross-seed search after an upgrade (when it is turned on)",
                              "the config check's cross-seed line"),
               "unpackerr": ("queue cleaning's wait while Unpackerr is still unpacking",
                             "the config check's Unpackerr line")}
# a key test refused because another is running (Save and test refuses it before saving anything)
KEY_TEST_BUSY = "a test is running. Nothing was saved or tested. Try again in a moment"
# Deluge's web page asks for a password only: a user name row (user_env in its block) is never sent
KEY_DELUGE_USER_WHERE = ("Deluge's web page asks only for a password, so this user name isn't sent: you can take "
                         "user_env out of the deluge block.")
KEY_PLEX_WHERE = ("Open Plex in a browser, signed in, and open any movie's ⋯ menu → Get Info → View XML: the token is "
                  "the X-Plex-Token= part at the end of the address that opens.")
KEY_QBIT_API_WORDS = ("Only for qBittorrent 5.2 or later with an API key set (Tools → Options → Web UI → API key). "
                      "Otherwise leave it blank and the user name and password are used.")


def key_where_words(r):
    """where a Keys row's secret is found in its app, in plain words (6.7), or "" when unknown"""
    kind = str(r.get("kind") or "")
    # one server of several names itself after the label ("qBittorrent user name (server: qbit2)")
    labels = [re.sub(r" \(server: [^()]*\)\Z", "", str(x)) for x in r.get("labels") or [r.get("label") or ""]]
    if kind == "notify":
        return ""
    if kind == "plex":
        return KEY_PLEX_WHERE
    if kind == "deluge" and labels and all(x.endswith("user name") for x in labels):
        return KEY_DELUGE_USER_WHERE
    if kind in KEY_LOGIN_WHERE and any(x.endswith(("user name", "password")) for x in labels):
        return KEY_LOGIN_WHERE[kind]
    if kind == "qbit":
        return KEY_QBIT_API_WORDS
    app = r.get("app") or ("radarr" if kind == "arr" else kind)
    where = arrtool.CONN_KEY_WHERE.get(str(app).lower())
    if not where:
        return ""
    name = arrtool.CONN_APP_LABELS.get(kind) or arrtool.MS_LABEL.get(kind) or (
        str(app).capitalize() if kind == "arr" else str(kind))
    return f"In {name}: {where}."


def key_service_name(r):
    """a Keys row's service as one name, for the flashes and buttons ("Plex token", "Radarr API key (library:
    radarr-4k)"); its variable only when no label is known"""
    labels = [str(x) for x in r.get("labels") or [] if x]
    return " and ".join(labels) or str(r.get("env") or "key")


def key_card(v):
    """an Integrations card a key form was sent from (its block name, from the fixed list), else None"""
    return v if isinstance(v, str) and v in INTEGRATION_EDITORS else None


def key_reason(lines):
    """a key test's sentence without the key's name in front (the message names it already); several services'
    sentences are kept whole"""
    words = key_test_words(lines)
    n = sum(1 for x in lines or [] if re.match(r"^\s*(?:OK|FAILED|SAVED)\s", str(x)))
    if n <= 1:
        words = _KEY_RESULT_LEAD_RX.sub("", words, count=1)
    return words[:1].upper() + words[1:] if words else ""


# a connection test's exact error: the brackets that close arrtool's conn_words sentence (one level of brackets
# inside it, as in "HTTP 401 (wrong API key, or a proxy …)")
_CONN_DETAIL_RX = re.compile(r"\s*\(((?:[^()]|\([^()]*\))*)\)[.]?\s*\Z")
KEYS_PAGE_WORDS = "Settings → Keys"


def conn_said(text):
    """(the plain sentence, the exact error) of a connection test's words: the closing brackets are the exact error,
    shown under the sentence"""
    t = str(text or "").strip()
    m = _CONN_DETAIL_RX.search(t)
    if not m or not m.start():
        return t, ""
    plain = t[:m.start()].rstrip()
    plain += "" if plain.endswith((".", "?")) else "."
    return re.sub(r"\b(is|are) in the brackets\.", r"\1 below.", plain), m.group(1).strip()


def key_save_words(r, ok, lines, kept_old, tested=True):
    """Save and test's answer, led by the service's name (7.F7): saved and tested; not saved because the new key
    failed and the old one stays (4.F1); saved but failing; or, for a notification secret, saved and where Send
    test is (6.F1: nothing claims a test ran)"""
    name = key_service_name(r)
    if not tested:
        return f"{name} saved. Nothing was sent to test it: press Send test on Settings → Notifications to try it."
    reason = key_reason(lines)
    if ok:
        return f"{name} saved and tested. {reason or 'It works.'}"
    app = arrtool.slot_app({"kind": r.get("kind"), "app": r.get("app"),
                            "label": (r.get("labels") or [""])[0]})[0] if r.get("kind") else "the app"
    reason, exact = conn_said(reason)            # two parts, or the page would read the name's own brackets as the lead
    if kept_old:
        return said_with(f"Not saved: the new {name} failed its test, so your old one is still in use. If {app} was just "
                         f"down, try again when it's up. {reason}", exact)
    return said_with(f"{name} saved, but it failed its test. {reason}", exact)


def key_is_notify(r):
    """a notification target's URL, token or user key: saved here but never tested by Test (Notifications → Send
    test sends one)"""
    return r.get("kind") == "notify"


def key_tested_words(t, now=None):
    """(class, words) of a key's last test: green "works (tested 2 h ago)", red "last test failed"; None if none"""
    if not isinstance(t, dict) or t.get("ok") not in (True, False):
        return None
    ago = rel_time(t.get("at"), now or datetime.datetime.now()) if local_dt(t.get("at")) else ""
    if t["ok"]:
        return "ok", "works" + (f" (tested {ago})" if ago else "")
    return "bad", "last test failed"


def key_pill(r, now=None):
    """(class, html) of a Keys row's state (2.7): saved or set in the container, and then whether its last test
    passed: green "saved · works (tested 2 h ago)", gray "saved · not tested yet", red "saved · last test failed".
    A job's read since (r["read"], key_last_read) says green "works (Plex check read it 4 h ago)" (K3).
    A notification secret can't be tested here: it says where Send test is. Never a value"""
    cls, what = key_state_words(r)
    st = r.get("state")
    if st not in ("saved", "env"):
        return cls, _e(what)
    head = "set in the container" if st == "env" else "saved"
    if st == "saved" and r.get("saved"):
        head += " " + when_text(r["saved"], now, short=True)
    else:
        head = _e(head)
    if key_is_notify(r):
        return "mut", head + " · " + _e("not tested here: Send test on Notifications sends one")
    tw = key_tested_words(r.get("test"), now)
    rd = r.get("read") if isinstance(r.get("read"), dict) else None
    if rd and (tw is None or tw[0] == "ok" and str(rd.get("at") or "") > str((r.get("test") or {}).get("at") or "")):
        # K3: a job read it since (the daily runs), newer than any passed test: it works
        ago = rel_time(rd.get("at"), now or datetime.datetime.now()) if local_dt(rd.get("at")) else ""
        # "4 h ago" kept whole: never "4" at a line's end and "h ago" under it
        return "ok", head + " · " + _e(f"works ({rd.get('by')} read it") + (
            f" <span class=nw>{_e(ago)})</span>" if ago else ")")
    if tw is None:
        return "mut", head + " · not tested yet"
    return tw[0], head + " · " + _e(tw[1])


# what a read-only viewer's pages leave out: every form that POSTs, and the tick boxes that belong
# to one (the HTML form attribute). GET forms (Find, filters) stay.
VIEWER_FORM_RX = re.compile(r"<form\b[^>]*\bmethod=['\"]?post\b[^>]*>.*?</form>", re.S | re.I)
VIEWER_INPUT_RX = re.compile(r"<input\b[^>]*\sform=[^>]*>", re.I)
VIEWER_BUTTON_RX = re.compile(r"<button\b[^>]*\sform=['\"]?([^\s'\">]+)[^>]*>.*?</button>", re.S | re.I)
VIEWER_NOTE = ("<section class=warn id=viewer-note><p><b>Viewer login.</b> You can look at every page except "
               "Settings. Buttons that change anything are hidden, and the page refuses them.</p>"
               "<form class=inline method=post action='/logout'><button>Log out</button></form></section>")


# ---- 1.2.4: "Password for me, home can look" (Handler._home_no says who counts as home)
HOME_POST = "/settings/home-look"        # on (its confirm, with a tick) or off: one of OPS_POSTS
HOME_DOES = ("Anyone who opens this page straight from your home network can look at every page except Settings, without a "
             "password. They see the titles of every library, the logs and the addresses of your apps.")
HOME_KEEPS = ("Every change, Settings and your keys still need your password. Names of people who requested something show only "
              "to your login. A tag's name shows, also when it holds a person's name. Where the page sees that a visitor comes from outside, it asks for the login as now.")
HOME_CANT_TELL = ("Don't use this when this page's port is forwarded to the internet, or when a proxy such as nginx or HAProxy, "
                  "or a tunnel, stands in front of it: strangers could then count as home. A VPN with a home address, other containers "
                  "on this server, Docker Swarm's shared ports, and guests can't be told apart from home either, also "
                  "guests on a Wi-Fi of their own, if they can reach this server.")
HOME_TICK = ("I understand: anyone on my home network, guests too, can look without a password. The port isn't forwarded to "
             "the internet, and no proxy or tunnel stands in front")
HOME_NEVER_WORDS = {
    "desktop": "it does nothing here. Docker Desktop, OrbStack and WSL hide who calls, so nobody would count as home.",
    "rootless": "it does nothing here. Rootless Docker and rootless Podman hide who calls, so nobody would count as home.",
    "kubernetes": "it isn't offered on Kubernetes, which can hide who calls.",
    "unread": "it does nothing here. The page can't read its own network route, so it can't tell who is at home.",
    "post": "service.token_for is \"post\" in the config, so anyone who can reach the pages reads them already."}
HOME_HERE_WORDS = {
    "": "This connection counts as home.",
    "outside": "This connection doesn't count as home: it came from another network, or through a proxy or a tunnel.",
    "gateway": "This connection doesn't count as home: its address is Docker's own, or ends in .1 or .254 as a router's "
               "usually does. Such an address can stand for anyone.",
    "desktop": "This connection doesn't count as home: its address is one that Docker Desktop or Podman shows for everyone.",
    "self": "This connection doesn't count as home: it came from the server itself, as a proxy on it would.",
    "ipv6": "This connection doesn't count as home: it came over IPv6. Open the page by the server's IPv4 address.",
    "name": "This connection doesn't count as home: the page was opened by a name that isn't a home name. Open it by the "
            "server's own address."}


def render_home(h, token_post):
    """Settings → Login: "Password for me, home can look", on or off, and how this very connection counts"""
    never = h.get("never") or ("post" if token_post else "")
    out = ["<section id=home-look><h2>Password for me, home can look</h2>" + help_list(
        [HOME_DOES, HOME_KEEPS, HOME_CANT_TELL],
        lead="Your family looks without a password. Changes still need yours. Off until you turn it on."),
        f"<p>Now: <b>{'on' if h.get('on') else 'off'}</b>.</p>"]
    if never:
        out.append(f"<p class=mut>{_e(HOME_NEVER_WORDS[never][:1].upper() + HOME_NEVER_WORDS[never][1:])}</p>")
    else:
        out.append(f"<p class=mut>{_e(HOME_HERE_WORDS.get(h.get('here') or '', HOME_HERE_WORDS['outside']))}</p>")
    if h.get("on"):
        out.append(post_form(HOME_POST, {"on": "0"}, "Turn it off"))
    elif not never:
        out.append(post_form(HOME_POST, {"on": "1"}, "Let home look…"))
    return "".join(out) + "</section>"


# the POSTs a read-only viewer may send (the owner's answer of 2026-12-18): its own browser's page width and theme,
# a cookie each, never the config, an app or anyone else's session
VIEWER_OWN_POSTS = (WIDTH_POST, THEME_POST)


def _viewer_form(m):
    # the header's theme switch and Full width stay (each its own cookie only); every other POST form goes
    return m.group(0) if m.group(0).startswith((f"<form class=thm method=post action='{THEME_POST}'>",
                                                f"<form class=wdt method=post action='{WIDTH_POST}'>")) else ""


def viewer_html(body, login=None):
    """a page as a read-only viewer sees it: no POST form, no input or button bound to one, and a note saying so. The forms kept
    are Log out (added back; for a viewer it only clears its own cookie) and the header's theme switch and Full
    width (VIEWER_OWN_POSTS: this browser's own cookie). login: for a home reader (1.2.4), who has no login to log
    out of: the page to come back to after Log in, which the note links instead."""
    body = VIEWER_INPUT_RX.sub("", VIEWER_FORM_RX.sub(_viewer_form, body))
    ids = set(re.findall(r"<form\b[^>]*\sid=['\"]?([^\s'\">]+)", body))
    body = VIEWER_BUTTON_RX.sub(lambda m: m.group(0) if m.group(1) in ids else "", body)   # its form is gone: it does nothing
    if login is not None:
        body = body.replace(_e(access_note()), "You are looking without a login.")
    note = VIEWER_NOTE if login is None else (
        "<section class=warn id=viewer-note><p><b>You are looking without a login.</b> At home you can look at every page "
        "except Settings. Buttons that change anything are hidden until you log in.</p><a class=btn href='/login?next="
        f"{_e(urllib.parse.quote(login, safe='/'))}'>Log in</a></section>")
    return body.replace("<div class=content>", "<div class=content>" + note, 1)


# the two headers a token may come in (Authorization: Bearer, or this one), said the same on Login and the token page
VIEWER_TOKEN_HEADER = "X-Optimizearr-Token"
VIEWER_DOCS_URL = REPO_URL + "/blob/main/docs/integrations.md#viewer-login"


def render_viewer(v, auth):
    """Settings → Login: the read-only viewer's token (for Homepage, Uptime Kuma, Prometheus) and password
    (for people). Whether each is set and when; never a value or a hash."""
    out = ["<section id=viewer><h2>Viewer login</h2>" + help_list(
        [Html("A <b>viewer password</b> lets someone in your home look at every page without changing anything: they "
              "log in with it on the login page. Settings stays yours."),
         Html("A <b>viewer token</b> is for a dashboard or monitor such as Homepage or Uptime Kuma: paste it there "
              "once and it can read the status."),
         "Either one sees the pages with every button hidden, and the page refuses any change it tries."],
        [Html("The token goes in a header: <code>Authorization: Bearer &lt;token&gt;</code> or "
              f"<code>{VIEWER_TOKEN_HEADER}: &lt;token&gt;</code>. It reads every page except Settings, <code>/api/*</code>, "
              "<code>/metrics</code> and <code>/healthz</code>. Anything that would change something is refused "
              "(HTTP 403)."),
         Html("Both are kept in <code>secrets.json</code> as hashes. The token is shown once, when it is made."),
         "The day the token was last used is noted from 1.3.0 on. A new token starts without one.",
         Html(f"Examples for Homepage and Prometheus: <a href='{_e(VIEWER_DOCS_URL)}' target=_blank "
              "rel=noopener>Viewer login in the docs ↗</a>")],
        lead="A second login that can look but not change anything.")]
    if not auth:
        out.append("<p>Set a password first: a viewer login is made only on a page that has a login.</p></section>")
        return "".join(out)
    v = v or {}
    if v.get("unreadable"):
        out.append("<p class=bad>secrets.json can't be read: no viewer login works until it can.</p></section>")
        return "".join(out)
    if v.get("token"):
        used = str(v.get("token_used") or "")[:10]
        tok = (f"<span class=ok>set</span> <span class=mut>(<span class=nw>made {_e(str(v.get('token_created') or '')[:10])},</span> "
               f"<span class=nw>{'last used ' + _e(used) if used else 'no use seen yet'})</span></span> " +
               post_form(VIEWER_POST, {"action": "token-rotate"}, "Rotate…", aria="Rotate the viewer token…") +
               post_form(VIEWER_POST, {"action": "token-remove"}, "Remove…", aria="Remove the viewer token…"))
    else:
        tok = "<span class=mut>none</span> " + post_form(VIEWER_POST, {"action": "token-create"}, "Make a token…")
    if v.get("password"):
        pw = (f"<span class=ok>set</span> <span class=mut>({_e(str(v.get('password_created') or '')[:10])})</span> " +
              post_form(VIEWER_POST, {"action": "password-set"}, "Change…", aria="Change the viewer password…") +
              post_form(VIEWER_POST, {"action": "password-remove"}, "Remove…", aria="Remove the viewer password…"))
    else:
        pw = "<span class=mut>none</span> " + post_form(VIEWER_POST, {"action": "password-set"}, "Set a password…")
    out.append(f"<table><tr><th>Viewer token</th><td>{tok}</td></tr><tr><th>Viewer password</th><td>{pw}</td></tr>"
               "</table></section>")
    return "".join(out)


def logout_confirm_page():
    """Settings → Login → Log out everywhere…: the amber confirm (every session ends, this one too; nothing else
    changes). Its button sends the same POST /logout, with confirmed=1"""
    return render_confirm(
        "Confirm", "<h2>Log out everywhere?</h2>", "/logout", {}, "Log out everywhere", "/settings?tab=login#sessions",
        tone="warn",
        does="Every browser that is logged in to this page is logged out, this one too: each has to log in again "
             "with the page password.",
        keeps="The page password, the viewer token, your keys and every setting. Jobs keep running.",
        undo="log in again with the page password.")


def viewer_confirm(act, v):
    """the confirm page for a viewer action -> (body, fields, label, danger, inputs)"""
    if act in ("token-create", "token-rotate"):
        rot = act == "token-rotate"
        body = ("<h2>" + ("Rotate the viewer token?" if rot else "Make a viewer token?") + "</h2>" + confirm_lines(
            does="A new token is made and shown once, on the next page: copy it then."
                 + (" <b>The old token stops working at once</b>: update Homepage, Uptime Kuma or Prometheus with "
                    "the new one." if rot else ""),
            keeps="Your own login is not affected. Whoever has the token can read every page except Settings and "
                  "change nothing." + ("" if rot else " Keep it off chats and screenshots: a copy someone already "
                                       "has keeps working until you remove or rotate it."),
            # only Rotate has something that can't be undone (the old token); Make's copy goes when it is removed
            risk=("the old token can't be brought back: everything that uses it stops reading until you paste the "
                  "new one. A copy of the new token someone gets keeps working until you remove or rotate it: keep "
                  "it off chats and screenshots." if rot else None),
            undo=("none for the old token. Rotate again to replace this one." if rot else
                  "Remove the token on Settings → Login at any time."),
            detail="Only the token's hash is saved, in <code>secrets.json</code>."))
        # Rotate breaks every dashboard until the new token is pasted, but a new one is there at once: an amber
        # confirm ("warn", H1), no tick box (those stay on deletes that can't be undone); the same POST
        return body, {"action": act}, "Replace the token" if rot else "Make the token", "warn" if rot else False, ""
    if act == "token-remove":
        return ("<h2>Remove the viewer token?</h2><p>The token is deleted. <b>This can't be undone.</b></p>" +
                confirm_lines(
                    does="Anything that uses the token (Homepage, Uptime Kuma, Prometheus) can no longer read "
                         "Optimizearr until you make a new token and paste it there.",
                    keeps="Your own login is not affected.",
                    undo="none. Make a new token. <small>Apps still using the old one get HTTP 401.</small>"),
                {"action": act}, "Remove the token", True, "")
    if act == "password-remove":
        return ("<h2>Remove the viewer password?</h2><p><b>This can't be undone.</b></p>" + confirm_lines(
            does="Every viewer session ends, and nobody can log in with the viewer password any more.",
            keeps="The owner's login is unchanged.",
            undo="none. Set a new viewer password on Settings → Login."), {"action": act},
            "Remove the password", True, "")
    pw = lambda n: (f"<input type=password name={n} autocomplete=new-password required "   # noqa: E731
                    f"minlength={PASSWORD_MIN} aria-label='{'Viewer password' if n == 'new' else 'Again'}'>")
    body = ("<h2>" + ("Change the viewer password?" if (v or {}).get("password") else "Set a viewer password?") +
            "</h2><p>Type it below, twice. At least " + str(PASSWORD_MIN) + " characters, and not the owner's "
            "password.</p>" + confirm_lines(
                does="Whoever logs in with it at /login can look at every page except Settings and change nothing. "
                     "A new password ends every viewer session.",
                keeps="The owner's login is unchanged.",
                undo="remove the viewer password on Settings → Login at any time.",
                detail="It is saved as a hash in <code>secrets.json</code> and never shown again."))
    return (body, {"action": act}, "Set the password", False,
            f"<label>Viewer password {pw('new')}</label> <label>Again {pw('again')}</label> ")


def render_viewer_token(tok, rotated=False):
    return page("Viewer token", "<section class=ok><h2>Viewer token " + ("rotated" if rotated else "made") + "</h2>"
                "<p>Copy it now: <b>it is not shown again</b> (only its hash is saved). " +
                ("The old token no longer works. " if rotated else "") + f"</p><code class=cmd>{_e(tok)}</code>"
                "<p>Paste it into Homepage, Uptime Kuma or Prometheus. It can read every page except Settings, and "
                "it can't change anything.</p><details class=hmore><summary>How to send it</summary><p>In a header: "
                f"<code>Authorization: Bearer &lt;token&gt;</code> or <code>{VIEWER_TOKEN_HEADER}: &lt;token&gt;"
                "</code>. It reads every page except Settings, <code>/api/*</code>, <code>/metrics</code> and "
                "<code>/healthz</code>. Anything that would change something is refused (HTTP 403).</p><p>Examples for Homepage and "
                f"Prometheus: <a href='{_e(VIEWER_DOCS_URL)}' target=_blank rel=noopener>Viewer login in the docs "
                "↗</a></p></details>"
                "<p><a href='/settings?tab=login#viewer'>Back to Settings</a></p></section>", script=False)


_ROLLBACK_ARR_KEY_RX = re.compile(r"^instances\.[^.]+(?:\.(?:mode|ladder|score_overrides|score_profiles|features|"
                                  r"custom_formats)(?:\.|$)|$)|^(?:ladders|decisions|custom_formats|score_overrides)"
                                  r"(?:\.|$)")


def rollback_words(path, old):
    """what a roll back to the config old changes, in the page's words (config_change_words: "sonarr-anime:
    mode read only → managed", "radarr-remux: taken out"), and whether it changes what the arrs should hold (a type,
    ladder, score override or format: the arrs keep what was applied until a plan and Apply)"""
    def mutate(c):
        c.clear()
        c.update(copy.deepcopy(old))
    words = config_change_words(path, mutate, cap=40) or []
    ch = config_changes(path, mutate) or []
    try:
        with open(path, encoding="utf-8") as fh:
            cur = json.load(fh)
    except (OSError, ValueError):
        cur = {}
    ci = cur.get("instances") if isinstance(cur, dict) and isinstance(cur.get("instances"), dict) else {}
    oi = old.get("instances") if isinstance(old.get("instances"), dict) else {}
    # a library the roll back takes out or brings back is one line, not one per setting
    gone, back = sorted(set(ci) - set(oi)), sorted(set(oi) - set(ci))
    whole = set(gone) | set(back)
    words = ([f"{n}: taken out" for n in gone] + [f"{n}: added back" for n in back]
             + [w for w in words if w.split(": ", 1)[0] not in whole])
    if len(words) > 40:
        words = words[:40] + [f"and {len(words) - 40} more (see the diff)"]
    return words, bool(whole) or any(_ROLLBACK_ARR_KEY_RX.match(k) for k, _a, _b in ch)


def rollback_change_html(words, arr):
    """the roll back confirm's lead: each change in words, and the warning when the arrs no longer match"""
    out = ("<ul>" + "".join(f"<li>{_e(w)}</li>" for w in words) + "</ul>") if words else ""
    if arr:
        out += ("<p class=bad>This config asks for formats or scores Radarr and Sonarr don't have now (a type, ladder, score "
                "or library changes back). It changes Optimizearr's config only: until you plan and Apply on "
                "<a href='/changes'>Changes</a>, the nightly config check fails and the upgrade search waits. A mode "
                "set here takes effect at once, Read only → managed too (Settings → Libraries stages that one for a "
                "plan).</p>")
    return out


def backup_when_words(name, now=None):
    """K25: a config backup named by when it was taken ("Dec 15 00:33", the year too when it isn't this one), from
    its file name instances-YYYYMMDD-HHMMSS.json; the name itself when it isn't that shape"""
    m = re.match(r"instances-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}\.json\Z", str(name or ""))
    if not m:
        return str(name or "")
    try:
        t = datetime.datetime(*(int(x) for x in m.groups()))
    except ValueError:
        return str(name)
    # K25-date: month first, as the rest of the site writes a date ("Dec 15 08:21")
    year = "" if t.year == (now or datetime.datetime.now()).year else f", {t.year}"
    return f"{t:%b} {t.day}{year} {t:%H:%M}"


def rollback_confirm(name, n, words=(), arr=False):
    """Roll back… for a config backup: what it does first, then each change as now → after the roll back, the
    backup named by its date (its file name in Details)"""
    diff = ("<a href='/settings?tab=general&amp;diff=" + _e(urllib.parse.quote(name)) + "#diff'>see the diff</a>")
    when = backup_when_words(name)
    return (f"<h2>Roll the config back to {_e(when)}?</h2>"
            f"<p>Optimizearr's settings go back to how they were on {_e(when)} ({plural(n, 'setting')} "
            + ("differs" if n == 1 else "differ") + f" from today's: {diff}). It was checked just now and is valid.</p>"
            + ("<p>What changes (now → after roll back):</p>" if words else "") + rollback_change_html(words, arr)
            + confirm_lines(
                does="Optimizearr's settings file is replaced by this backup. No app is changed.",
                keeps="Radarr and Sonarr, your saved keys and passwords (the viewer token and webhooks too), and "
                      "anything staged on Changes. A roll back is refused while a change is staged.",
                undo="today's settings are saved as a backup first, so Roll back… to that one.",
                detail=f"The backup: <code>{_e(name)}</code>. <code>instances.json</code> is replaced in one step "
                       "and the Activity log records it. <code>secrets.json</code>, <code>config/pending</code> and "
                       "overlay.json are never touched (overlay.json is not part of these backups)."))


def moves_rollback_confirm(name, words):
    """Roll back… for a rank-moves copy: each group whose rank changes, the warning that the arrs keep what was
    applied, and what is never touched"""
    lead = ("<p>What changes:</p><ul>" + "".join(f"<li>{_e(w)}</li>" for w in words[:40]) + "</ul>"
            + (f"<p class=mut>and {len(words) - 40} more</p>" if len(words) > 40 else "")) if words else \
        "<p class=mut>No rank changes: the live rank moves already match this copy.</p>"
    return (f"<h2>Roll the rank moves back to {_e(name)}?</h2>" + lead +
            ("<p class=bad>Radarr and Sonarr keep the scores the last Apply set. Until you plan and Apply on "
             "<a href='/changes'>Changes</a>, the nightly config check fails and the upgrade search waits.</p>"
             if words else "") + confirm_lines(
                does="Optimizearr's rank moves go back to the copy Apply kept before it copied a new one in. It was "
                     "checked just now and is valid. No app is changed.",
                keeps="Your other settings (libraries, keys, passwords) and anything staged on Changes. A roll back "
                      "is refused while a change is staged.",
                undo="today's rank moves are saved as a backup first, so Roll back… to that one.",
                detail="<code>rank-moves.json</code> is replaced in one step and the Activity log records it. "
                       "<code>instances.json</code> (roll it back in the list above), <code>secrets.json</code>, "
                       "overlay.json and <code>config/pending</code> are never touched. The current file is kept in "
                       "<code>state/config-backups</code> first."))


LISTS_DIFF_ROWS = 300            # titles a lists copy's Diff shows; the rest is counted


def lists_diff_table(rows):
    """a lists copy's Diff: a title a row, the list it is on now and the one it was on in the copy"""
    said = lambda v: _e(variant_words(v)) if v else "<span class=mut>on no list</span>"          # noqa: E731
    return ("<table><tr><th>title</th><th>library</th><th>now</th><th>in the copy</th></tr>" + "".join(
        f"<tr><td>{_e(r['title'])}{f" ({_e(r['year'])})" if r.get('year') else ''}</td><td>{_e(r['instance'])}</td>"
        f"<td>{said(r.get('now'))}</td><td>{said(r.get('then'))}</td></tr>" for r in rows) + "</table>")


def lists_rollback_confirm(name, rows, n, left):
    """Roll back… for a copy of the Keep, Efficient and style lists: each title that changes list, and what is staged"""
    more = f"<p class=mut>and {len(rows) - 40} more</p>" if len(rows) > 40 else ""
    lead = lists_diff_table(rows[:40]) + more if rows else "<p class=mut>Nothing differs: the lists already match this copy.</p>"
    out = "".join(f"<li>{_e(w)}</li>" for w in left[:10])
    return (f"<h2>Stage the lists as they were in {_e(name)}?</h2>" + lead
            + (f"<p><b>Left out ({len(left)}):</b></p><ul class=rleft>{out}</ul>" if left else "") + confirm_lines(
                does=f"{plural(n, 'title')} {'is' if n == 1 else 'are'} staged on <a href='/changes'>Changes</a>, as if you had "
                     "staged each one there. Nothing else happens until you run the plan and Apply.",
                keeps="The live lists, Radarr and Sonarr until that Apply, and everything else staged on Changes.",
                undo="Unstage or Discard staged changes… on Changes. After an Apply: roll back to the copy that Apply keeps.",
                detail="A title on Standard counts as on no list. Each title is looked up in the last audit, so one that "
                       "has left its library is left out."))


# K22: the alerts the page has no fixed name for that a Mute… is offered on, in words
MUTE_NAMES = {"weekly": "the weekly report", "digest": "the daily digest"}


def alert_name(key):
    """an alert by the page's name for it: "the weekly report", "Config check failed", or "the alert <key>" when the
    page has none (K22, NOTIFY-log)"""
    shown = alert_title(key)
    return MUTE_NAMES.get(str(key)) or (shown if shown and shown != key else f"the alert {key}")


def mute_confirm(key, days):
    """Mute…'s confirm: the alert by the page's name for it ("Mute the weekly report for 1 day?"); the alert key
    itself only in the Details fold"""
    n = MUTE_DAYS.get(days)
    name = alert_name(key)
    return (f"<h2>Mute {_e(name)} {'for ' + plural(n, 'day') if n else 'until you unmute it'}?</h2>" + confirm_lines(
        does="Its notifications are held back: each one is recorded in the delivery log as <b>muted</b> and not sent. "
             "Its reminders and its \"fixed\" notification are held too.",
        # NOTIFY-log: a report (weekly, digest) isn't a problem the status page shows
        keeps="Other alerts are not muted." if str(key) in MUTE_NAMES else
              "A forecast that puts a disk within your days of full is still sent, and the status page still shows the "
              "problem." if key == DISK_LOW_ALERT else
              "The alert that a disk is running out or nearly full is still sent." if key == DISK_STEADY_ALERT else
              "Other alerts are not muted, and the status page still shows the problem. \"Disk nearly full\" is part of "
              "this alert and is held back too: to mute only that, use Mute… on its own row." if key == DISK_ALERT else
              "Other alerts are not muted, and the status page still shows the problem.",
        undo="unmute it from Settings → Notifications at any time.",
        detail=f"<p class=mut>Its alert key: <code>{_e(key)}</code></p>"))


def render_webhooks(hooks, auth, servers=None):
    """Settings: one row per webhook source, with its state, last call and count. The URL itself is shown once, when
    it is made (render_webhook_created); here only whether there is one. servers: the media servers in the config, so
    only their date fix is named (None: not known, both are)"""
    fixes = "".join(w for w, on in (("Plex date fix, ", servers is None or "plex" in servers), (
        "Jellyfin / Emby date fix, ", servers is None or bool({"jellyfin", "emby"} & set(servers)))) if on)
    out = ["<section id=webhooks><h2>Webhooks</h2>" + help_list(
        ["Each source gets its own secret URL, shown once when you make it.",
         Html("<b>LAN only:</b> never publish these URLs through a tunnel or a reverse proxy."),
         f"A webhook only queues jobs. A job that changes things (Repair imports, {fixes}"
         "Queue cleaning's removals) runs only if you have already turned it on."],
        ["What they report: an import, an upgrade, a rename, a grab, a health issue, a request, a new item, a "
         "finished playback."],
        lead="Radarr, Sonarr, Tautulli, Seerr, Jellyfin and Emby can tell this page when something happens, so the "
             "matching checks that only read run within minutes instead of at their next timer.")]
    if not auth:
        out.append("<p>Set a password first: webhooks are made only on a page that has a login.</p></section>")
        return "".join(out)
    # 7.F12: the column says whether its secret URL is made (the URL itself is shown once, when it is made)
    out.append("<table><tr><th>Source</th><th>Secret URL</th><th>Last call</th><th class=num>Calls</th><th><span class=sr>Actions</span></th></tr>")
    # live review (system-19): a source whose app isn't set up has no row (it can't be made yet): one line under the
    # table names each, with the step that comes first as a link
    later = []
    for h in hooks or []:
        if not h["set"] and not h.get("ready", True):
            src = h["source"]
            href = "/settings?tab=libraries" if src in ("radarr", "sonarr") else \
                f"/settings?tab=integrations&open={src}#int-{src}"
            # C22 (1.0.8): no Create that looks like the live ones: the step that comes first, as a link
            later.append(f"<a class='whneed nw' href='{_e(href)}'>Set up {_e(h['label'])} →</a>")
            continue
        if h["set"]:
            state = f"<span class=ok>made</span> <span class=mut>({when_text(h.get('created'))})</span>"
            acts = (post_form(WEBHOOK_POST, {"source": h["source"], "action": "rotate"}, "Rotate…",
                              aria=f"Rotate the {h['label']} webhook…") +
                    post_form(WEBHOOK_POST, {"source": h["source"], "action": "remove"}, "Remove…", "del",
                              aria=f"Remove the {h['label']} webhook…"))
        else:
            state = "<span class=mut>not made yet</span>"
            acts = post_form(WEBHOOK_POST, {"source": h["source"], "action": "create"}, "Create")
        ev = str(h.get("event") or "")
        last = (f"<span class=when>{_when(h['last'])}</span>" +
                (f" <span class=mut title='{_e(ev)}'>({_e(WEBHOOK_EVENT_NOUNS.get(ev, ev.lower()))})</span>" if ev
                 else "") if h.get("last") else "<span class=mut>never</span>")
        out.append(f"<tr><td>{_e(h['label'])}</td><td>{state}</td><td>{last}</td><td class=num>"
                   f"{_int(h.get('count')):,}</td><td><div class=acts>{acts}</div></td></tr>")
    out.append("</table>" + (f"<p class=mut>These can send one once they are set up: {' · '.join(later)}</p>"
                             if later else "") + "<p class=mut>Rotate makes a new URL and the old one stops working at once. Recent calls "
               "are on <a href='/activity?kind=webhook'>Activity</a>. Where to paste the URL in each app shows when you "
               "make it.</p></section>")
    return "".join(out)


def render_webhook_created(source, url, rotated=False):
    label = WEBHOOK_LABELS.get(source, source)
    where = {"radarr": "Radarr: Settings &gt; Connect &gt; + &gt; Webhook. Method POST. Tick On Grab, On File Import, "
                       "On File Upgrade, On Rename, On Health Issue, On Health Restored, On Manual Interaction "
                       "Required.",
             "sonarr": "Sonarr: Settings &gt; Connect &gt; + &gt; Webhook. Method POST. Tick On Grab, On File Import, "
                       "On File Upgrade, On Import Complete, On Rename, On Health Issue, On Health Restored, On Manual "
                       "Interaction Required.",
             "tautulli": "Tautulli: Settings &gt; Notification Agents &gt; Add a new notification agent &gt; "
                         "Webhook. Method POST. Triggers: Recently Added. Data: <code>{\"event\": \"{action}\", "
                         "\"rating_key\": \"{rating_key}\"}</code>.",
             "seerr": "Seerr: Settings &gt; Notifications &gt; Webhook. Enable it, keep the default JSON payload, "
                      "tick the request and issue types you want.",
             "jellyfin": "Jellyfin: install the Webhook plugin (Dashboard &gt; Plugins &gt; Catalog), then Dashboard "
                         "&gt; Plugins &gt; Webhook &gt; Add Generic Destination. Webhook URL: this one. Notification "
                         "Type: Item Added and Playback Stop. Item Type: Movies, Episodes. Template: "
                         "<code>{\"NotificationType\": \"{{NotificationType}}\"}</code>. Add a header "
                         "<code>Content-Type: application/json</code>.",
             "emby": "Emby: Settings &gt; Webhooks (Emby Server 4.7+) &gt; Add Webhook. URL: this one. Request "
                     "content type: application/json. Events: Library &gt; New Media Added and Playback &gt; Stop. "
                     "Send Test shows on the Activity log as system.notificationtest."}[source]
    return page(f"{label} webhook", f"<section class=ok><h2>{_e(label)} webhook {'rotated' if rotated else 'made'}"
                f"</h2><p>Copy this URL now: <b>it is not shown again</b> (only its hash is saved). "
                f"{'The old URL no longer works. ' if rotated else ''}</p><code class=cmd>{_e(url)}</code>"
                f"<p>{where}</p><p class=mut>Use the server's LAN address as seen from {_e(label)} (an IP, or a name "
                "listed in service.allowed_hosts). <b>Never publish this URL through a tunnel or a "
                "reverse proxy</b>: anyone with it can make the page run its checks.</p>"
                "<p><a href='/settings?tab=integrations#webhooks'>Back to Settings</a></p></section>", script=False)


SETTINGS_SECTION_TAB = {"schedule": "schedule", "notify": "notifications", "notify_add": "notifications",
                        "notify_remove": "notifications", "general": "general", "sweep_on": "schedule",
                        "job_on": "schedule", "start_jobs": "libraries", "connection": "general",
                        "storage_folders": "general"}
TIMING_KEYS = ("at", "every_hours", "weekday", "cron")
NOTIFY_TYPES = ("ntfy", "discord", "apprise", "webhook", "gotify", "pushover", "telegram", "slack")
# each type as its service writes its name (the value sent stays the id)
NOTIFY_TYPE_WORDS = {"ntfy": "ntfy", "discord": "Discord", "apprise": "Apprise", "webhook": "Webhook",
                     "gotify": "Gotify", "pushover": "Pushover", "telegram": "Telegram", "slack": "Slack"}
JOB_NOTES = {"sweep": "the upgrade search: runs continuously while on, paced by the upgrade search block",
             "repair-imports": "changes Radarr/Sonarr: fixes imports it can match",
             "plex-addedat": "changes Plex: puts original added dates back after upgrades",
             "leaving-soon": "changes the Leaving Soon collection (Plex, Jellyfin or Emby)",
             "media-snapshot": "reads Jellyfin/Emby's date added (nightly)",
             "media-addedat": "changes Jellyfin/Emby: puts original added dates back after upgrades",
             "queue-clean": "removes downloads only when 'remove downloads' is ticked"}
JOB_NOTES["detect-deletions"] = "sends Radarr/Sonarr's Refresh for titles that lost files (at most 20 a run). It never deletes"
JOB_NOTES["indexer-retest"] = ("asks Radarr/Sonarr to test a library's indexers again when their failures hold up the "
                               "upgrade search. Only with service.jobs.indexer-retest.apply. Otherwise a report")
JOB_NOTES["early-fakes"] = ("removes a proven fake from the queue while 'remove downloads' is ticked, and an imported one only with "
                            "queue_clean.remove_imported_fakes. Otherwise a report")
JOB_NOTES["qbit-tag"] = ("changes the torrent clients: adds missing tracker tags. Only with service.jobs.qbit-tag.apply "
                         "and a client's buttons on (Settings → Integrations, on its card). Only in that client, and "
                         "never in Deluge or rTorrent, which have no tags. Otherwise a report")
JOB_NOTES["qbit-signals"] = ("changes the torrent clients: tags dead, not-hardlinked and tracker-error torrents. Only "
                             "with service.jobs.qbit-signals.apply and a client's buttons on (Settings → Integrations, "
                             "on its card). Only in that client, and never in Deluge or rTorrent, which have no tags. "
                             "Otherwise a report")
JOB_NOTES["qbit-category"] = ("changes the torrent clients: moves finished torrents to the category your rules name "
                              ". Only with service.jobs.qbit-category.apply, a client's buttons on (Settings → "
                              "Integrations, on its card) and qbit_writes.category_moves.enabled. Only in that client, "
                              "and never in Transmission, which has no categories. Otherwise a report")
JOB_NOTES["space-pause"] = ("changes the torrent clients whose buttons are on: stops downloading torrents while "
                            "free space is low and starts "
                            "them again when it is back (also needs Space pausing set up in the config file)")
JOB_NOTES["mover-pause"] = ("changes the torrent clients whose buttons are on: stops seeding torrents on the "
                            "cache before the Unraid mover and "
                            "starts them again after (also needs Mover pausing set up in the config file)")
SETTINGS_SECTION_TAB["ls_delete"] = "general"          # Leaving Soon's "Turn delete on/off…"
SETTINGS_SECTION_TAB["quarantine_on"] = "rules"        # Quarantine rules' "Turn quarantine on…" / "Turn off…"
SETTINGS_SECTION_TAB["report_only"] = "general"        # General's "Turn report only on…" / "Turn writers back on…"
SETTINGS_SECTION_TAB["ignored_downloads"] = "rules"    # Rules' "Ignored downloads"
SETTINGS_SECTION_TAB["host_guards"] = "general"        # General → Connection: the cache, mover and parity rows
SETTINGS_SECTION_TAB["writer_switch"] = "integrations"  # the cards' "Turn qBittorrent buttons on…" and the like
SETTINGS_SECTION_TAB["library_language"] = "libraries"   # Libraries → Your language: the list Not in your language
SETTINGS_SECTION_TAB["ro_exceptions"] = "libraries"  # Libraries → Read only libraries: what may still reach them
SETTINGS_SECTION_TAB["ls_libraries"] = "rules"          # Leaving Soon's libraries: server, library and two rules
SETTINGS_SECTION_TAB["cloudflare"] = "integrations"     # 1.0.7: the Cloudflare cache card
SETTINGS_SECTION_TAB["mover_pause"] = "rules"           # 1.0.7: Torrent jobs → Mover pause's settings
SETTINGS_SECTION_TAB["space_pause"] = SETTINGS_SECTION_TAB["category_moves"] = "rules"      # 1.3.0: beside it
SETTINGS_SECTION_TAB.update(instance_add="libraries", instance_add_many="libraries", instance_remove="libraries",
                            integration="integrations", integration_remove="integrations", rules="rules",
                            integration_add="integrations", integration_server="integrations",
                            integration_server_remove="integrations")
# the sections of one Integrations card: its Save…, Remove…, and a list card's Add another… and server rows
INTEGRATION_SECTIONS = ("integration", "integration_remove", "integration_add", "integration_server",
                        "integration_server_remove")
_HHMM = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d\Z")
# a time field's pattern: the iPhone's number pad has no colon. 1.2.10: three digits only when they can be one time (330;
# 100 is 1:00 or a 10:0_ cut short)
HHMM_TYPED = "([01]?[0-9]|2[0-3]):[0-5][0-9]|([01][0-9]|2[0-3])[0-5][0-9]|(2[45]|[3-9][0-5])[0-9]"


def typed_hhmm(s):
    """a time typed without its colon (330, 0330) as HH:MM (03:30); anything else as it is, for _HHMM to judge"""
    s = str(s or "").strip()
    return f"{s[:-2]:0>2}:{s[-2:]}" if s.isdigit() and re.fullmatch(HHMM_TYPED, s) else s


_HOST_RX = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?\Z")


# M32 (1.0.6): a Rules card's Save… names its card (the Rules tab has several forms; each saves only its own)
RULE_SAVE_WORDS = {"queue_clean": "Save queue rules…", "leaving_soon": "Save Leaving Soon rules…",
                   "quarantine": "Save quarantine rules…", "integrity_scan": "Save integrity scan…",
                   "detect_deletions": "Save deleted file check…", "fleet": "Save Apps check…",
                   "watch_audit": "Save watch audit…", "sub_audit": "Save subtitle check…"}
RULE_CARDS = ("queue_clean", "leaving_soon",
              # 1.0.5 (D105): the rules of a job or a button that had only config file keys
              "quarantine", "integrity_scan", "detect_deletions", "fleet", "watch_audit", "sub_audit")


# a save's flash names the backup as the page does; its words pick the Config backups link (FLASH_FIX_WORDS)
BACKUP_KEPT_WORDS = "The old settings are kept under Config backups."


def client_test_words(kind, msg):
    """a download client card's Test answer with the card's own name first ("Transmission works: …"), never the
    config's lowercase block name"""
    title = (INTEGRATION_EDITORS.get(kind) or (kind,))[0]
    msg = str(msg or "")
    if msg.lower().startswith(str(kind).lower() + " "):
        return title + msg[len(kind):]
    return msg if msg.startswith(title) else f"{title}: {msg}"


# 3.3: an out-of-date form's "Reload this tab" (the tab, or the card, drawn again): fixed addresses only
FLASH_FIXES.update({f"reload_{k}": (f"/settings?tab={k}", "Reload this tab")
                    for k, _ in SETTINGS_TABS})


# live review (system-21): the Rules tab's own cards a link may open (?open=), beside the Integrations ones
RULES_PAGE_CARDS = ("mover_pause", "space_pause", "category_moves", "ignored_downloads")


def settings_form_back(f, tab):
    """where a Settings form came from, as a same-origin address built from fixed names only (3.3, 3.F7, 3.13): its
    card open (an Integrations or Rules card, a writer switch's card, Leaving Soon's libraries), the Remove… row of a
    library with its fold open, else the tab"""
    f = f if isinstance(f, dict) else {}
    tab = tab if tab in dict(SETTINGS_TABS) else SETTINGS_FIRST
    base = f"/settings?tab={tab}"          # always named: the card links below add &open=..., which needs a ?
    sec, blk = f.get("section"), f.get("block")
    if sec in ("mover_pause", "space_pause", "category_moves"):
        return f"{base}&open={sec}#{sec.replace('_', '-')}"
    if sec == "quarantine_on":
        return f"{base}&open=quarantine#int-quarantine"
    if sec == "ignored_downloads":
        return f"{base}&open=ignored_downloads#ignored-downloads"
    if sec == "cloudflare":
        return f"{base}#cloudflare"
    if sec == "writer_switch" and f.get("switch") == "leaving_soon.enabled" and f.get("from") == "leaving-soon":
        return "/leaving-soon#ls-steps"          # B31 (1.0.8): pressed in Leaving Soon's steps: back there
    if sec == "writer_switch" and f.get("switch") in TORRENT_JOB_SWITCHES:
        return f"{base}#int-torrent_jobs"
    if sec == "writer_switch" and f.get("switch") == QBIT_SERVER_SWITCH and switch_spec(f) is not None:
        return f"{base}&open=qbit#int-qbit-{f['server']}"
    if sec == "writer_switch" and str(f.get("switch") or "").startswith("keep_fixed.") and \
            f.get("switch") in PAGE_SWITCHES:
        return f"/settings?tab=rules&open={KEEP_FIXED_CARD}#sw-{f['switch'].replace('.', '-')}"
    if sec == "writer_switch" and f.get("switch") in PAGE_SWITCHES:
        blk, sec = PAGE_SWITCHES[f["switch"]][0], "integration"
    if sec in INTEGRATION_SECTIONS and blk in INTEGRATION_ORDER:
        if sec == "integration_server" and isinstance(f.get("server"), str) and \
                arrtool.SERVER_NAME_RX.match(f["server"]):
            return f"{base}&open={blk}#int-{blk}-{f['server']}"
        return f"{base}&open={blk}#int-{blk}"
    if sec == "ls_libraries":
        return f"{base}&open=leaving_soon#ls-libraries"

    if sec == "ro_exceptions":
        return f"{base}#ro-exceptions"
    if sec == "library_language":
        return f"{base}#library-language"
    if sec == "instance_remove" and library_name_ok(f.get("instance") or ""):
        n = urllib.parse.quote(str(f["instance"]), safe="-_.")
        return f"{base}&remove={n}#rmlib-{n}"
    return base


def _sched_when_words(spec):
    """a job's timing as the Schedule's summary says it: every 6 hours, daily at 04:00, every Sun at 07:40"""
    if spec.get("cron"):
        return cron_words(spec["cron"])
    if "every_hours" in spec:
        return every_hours_words(spec.get("every_hours") or 6)
    wd = str(spec.get("weekday") or "")[:3].lower()
    return f"{'every ' + wd.title() if wd else 'daily'} at {spec.get('at') or '04:00'}"


# the upgrade search's pace fields on Schedule, in the order its row shows them, and their names in a saved message
SCHED_PACE_FIELDS = (("max_searches_per_day", "searches a day"),
                    ("extra_searches_per_day", "extra searches a day"), ("max_gb_per_week", "GB a week"), ("batch", "titles a batch"),
                    ("pause", "pause between batches (s)"), ("quiet_hours", "quiet hours"),
                    ("root_free_margin_gb", "GB kept free"))


def _pace_val(v):
    """a pace value in a saved message: "default" when unset"""
    return "default" if v in (None, "") else str(v)[:40]


def schedule_saved_words(before, after, cap=4):
    """5.F3: what a Schedule save changed, in a few words per job ("Format and profile backup: on", "Apps check: every
    12 hours", "upgrade search: pace"); [] when nothing (or it can't be told)"""
    try:
        a, b = service_config(before or {})["jobs"], service_config(after or {})["jobs"]
    except ValueError:
        return []
    out = []
    for n in ["sweep"] + list(JOB_ORDER):
        x, y = a.get(n) or {}, b.get(n) or {}
        if x == y:
            continue
        name = job_label(n)[0]
        on_x = x.get("enabled") is True if n == "sweep" else x.get("enabled") is not False
        on_y = y.get("enabled") is True if n == "sweep" else y.get("enabled") is not False
        bits = []
        if on_x != on_y:
            bits.append("on" if on_y else "off")
        if n != "sweep" and {k: x.get(k) for k in TIMING_KEYS} != {k: y.get(k) for k in TIMING_KEYS}:
            bits.append(_sched_when_words(y))
        if bool(x.get("apply")) != bool(y.get("apply")):
            bits.append("changes things" if y.get("apply") else "only reports")
        if x.get("timeout_min") != y.get("timeout_min"):
            bits.append(f"time limit {y['timeout_min']} min" if y.get("timeout_min") else "time limit: default")
        # 1.1.2 (R12-01): a job whose settings only differ in how they are written (a default filled in) is not
        # named: only the jobs that changed, each with the field
        if bits:
            out.append(f"{name}: {', '.join(bits)}")
    sa = (before or {}).get("sweep") if isinstance((before or {}).get("sweep"), dict) else {}
    sb = (after or {}).get("sweep") if isinstance((after or {}).get("sweep"), dict) else {}
    # 1.1.2 (R12-02): the pace field by name, before → after ("searches a day 30 → 40")
    for k, w in SCHED_PACE_FIELDS:
        if sa.get(k) != sb.get(k):
            out.append(f"Upgrade search: {w} {_pace_val(sa.get(k))} → {_pace_val(sb.get(k))}")
    if arrtool.sweep_priority(sa) != arrtool.sweep_priority(sb):
        pb = arrtool.sweep_priority(sb)
        out.append("upgrade search: searched first " + (", ".join(sorted(pb, key=lambda k: (-pb[k], k))) if pb
                                                         else "none (every library takes turns)"))
    if (sa.get("skip_file_only") is True) != (sb.get("skip_file_only") is True):
        out.append("upgrade search: skip titles a search can't fix " + ("on" if sb.get("skip_file_only") is True
                                                                       else "off"))
    if (sa.get("wait_while_watching") is True) != (sb.get("wait_while_watching") is True):
        out.append("upgrade search and file check: wait while people are watching " +
                   ("on" if sb.get("wait_while_watching") is True else "off"))
    for n, on in sweep_holds_changed(sa, sb):
        out.append(f"{n}: " + " and ".join(on))
    na, nb = arrtool.own_score_numbers(sa), arrtool.own_score_numbers(sb)
    for n in sorted({*na, *nb}):
        if na.get(n) != nb.get(n):
            out.append(f"{n}: " + (f"search files that score under {nb[n]:,}" if n in nb else
                                   "no number for your own scores"))
    for L in SWEEP_SET_LANES:
        x, y = sweep_lane_now(sa, L), sweep_lane_now(sb, L)
        if x != y:
            out.append(f"{sweep_lane_words(L)} searches: " + ("off" if y == 0 else "no daily limit" if y is None
                                                                else f"{y} a day"))
    if len(out) > cap:
        out = out[:cap] + [f"{len(out) - cap} more"]
    return out


def schedule_changed_job(before, after):
    """the first Schedule job (in the page's order) whose settings a save changed, or None: the fold a save comes
    back to (3.F7)"""
    try:
        a, b = service_config(before or {})["jobs"], service_config(after or {})["jobs"]
    except ValueError:
        return None
    sa = (before or {}).get("sweep") if isinstance((before or {}).get("sweep"), dict) else {}
    sb = (after or {}).get("sweep") if isinstance((after or {}).get("sweep"), dict) else {}
    if any(sweep_lane_now(sa, L) != sweep_lane_now(sb, L) for L in SWEEP_SET_LANES) or \
            arrtool.own_score_numbers(sa) != arrtool.own_score_numbers(sb) or \
            (sa.get("skip_file_only") is True) != (sb.get("skip_file_only") is True) or \
            (sa.get("wait_while_watching") is True) != (sb.get("wait_while_watching") is True) or sweep_holds_changed(sa, sb) or \
            any(sa.get(k) != sb.get(k) for k, _w in SCHED_PACE_FIELDS):
        return "sweep"                     # 1.0.5: a fix lane's field is on the upgrade search's row (and 1.0.10's tick)
    # 1.1.2 (R12-01): the first job schedule_saved_words names, not one whose dict only reads differently
    return next((n for n in ["sweep"] + list(JOB_ORDER) if a.get(n) != b.get(n) and _job_changed(n, a.get(n) or {},
                                                                                         b.get(n) or {})), None)


def _job_changed(n, x, y):
    """the fields schedule_saved_words names differ for job n (on or off, timing, apply, time limit)"""
    on = (lambda s_: s_.get("enabled") is True) if n == "sweep" else (lambda s_: s_.get("enabled") is not False)
    return (on(x) != on(y) or (n != "sweep" and any(x.get(k) != y.get(k) for k in TIMING_KEYS))
            or bool(x.get("apply")) != bool(y.get("apply")) or x.get("timeout_min") != y.get("timeout_min"))


def card_next_step(block, cfg, key_rows=()):
    """3.F7: after a card's Save…, the one thing left on it, in words ("" when nothing is): a secret still to paste,
    the connection to test, or when the rules act"""
    cfg = cfg if isinstance(cfg, dict) else {}
    cur = cfg.get(block)
    if block == "queue_clean":
        return ("the Queue page sorts by these rules now. Downloads are removed only once removals are on (Settings → "
                "Schedule, Queue cleaning).")
    if block == "leaving_soon":
        return "Leaving Soon acts only once its job is on (Settings → Schedule, Leaving Soon)."
    if not isinstance(cur, dict) or not cur:
        return ""
    title = (INTEGRATION_EDITORS.get(block) or (block,))[0]
    missing = [r for r in key_rows or () if isinstance(r, dict) and r.get("kind") == block
               and r.get("state") not in ("saved", "env")]
    if missing:
        return f"paste {title}'s secret in the field on its card, then press Save and test."
    if block in CLIENT_TEST_KINDS and cur.get("url"):
        return f"press Test the connection on the {title} card."
    if cur.get("url"):
        return "the Apps check reads it at its next run. The Apps page then says whether it answers."
    return ""


# ------------------------------------------------------------------ R3 (1.0.6): a secret pasted with its save
# A save that names a key, token, password or URL (an Integrations card, Add another…, Add a notification target, a
# library added by hand) asks for the secret on its own confirm page, so the owner pastes it in the same step and never
# picks a name: the name is made for them (the default the card or target always had, or the next free one), and a
# name of their own goes in the form's closed Advanced fold. A paste~ field posts only with the confirmed save (a
# confirm page draws it empty, never with a value), is taken out of the form before anything else reads it (never
# a hidden field, a typed-fields copy, a redirect or a log), and is saved after the config save through the Keys
# gate's own save_key (secrets.json, 0600), then tested once.
PASTE_PREFIX = "paste~"
PASTE_SECTIONS = ("integration", "integration_add", "notify_add", "instance_add")
# the secrets a save names only once one is pasted (a download client's login, an ntfy topic's token, a stateless
# Apprise's URLs): left out of the config until then, as the setup wizard does (a blank login never reaches it)
PASTE_OPTIONAL = {"qbit": ("user_env", "pass_env"), "transmission": ("user_env", "pass_env"),
                  "deluge": ("pass_env",), "rtorrent": ("user_env", "pass_env"), "nzbget": ("user_env", "pass_env")}
NOTIFY_PASTE_OPTIONAL = {"ntfy": ("token_env",), "apprise": ("urls_env",)}
_NOTIFY_VAR_WHAT = {"url_env": "URL", "token_env": "token", "urls_env": "Apprise URLs", "user_env": "user key"}
_NOTIFY_URL_WHAT = {"discord": "webhook URL", "slack": "webhook URL", "webhook": "webhook URL",
                    "gotify": "server address", "ntfy": "topic URL", "apprise": "Apprise API address"}


def paste_label(slot):
    """a pasted secret's name on its confirm page: "qBittorrent password", "Discord webhook URL" """
    lb = str(slot.get("label") or "")
    m = re.match(r"^Notifications: (\w+) (.+)\Z", lb)
    if m:
        kind, what = m.groups()
        what = _NOTIFY_URL_WHAT.get(kind, "URL") if what == "URL" else what
        return f"{NOTIFY_TYPE_WORDS.get(kind, kind)} {what}"
    return lb


def _reuse_saved_env(after, store, dflt, put, others, own):
    """an optional secret (a login, a token) not named in the form whose value is still saved for this very address:
    the name it was saved under, to be named again rather than asked for (a blanked Advanced name, a removed target
    added again). Candidates: the default name, then saved names of the same shape (QBIT_2_USER for QBIT_USER);
    one another setting uses is never taken. -> the name, or None. Names only, never a value"""
    keys = (store or {}).get("keys") if isinstance(store, dict) else None
    if not isinstance(keys, dict) or not keys:
        return None
    head, tail = dflt.split("_")[0] + "_", "_" + dflt.rsplit("_", 1)[-1]
    for env in [dflt] + sorted(e for e in keys if e != dflt and e.startswith(head) and e.endswith(tail)):
        if env in own or env not in keys or not env_name_ok(env) or arrtool.key_env_user(others, env) is not None:
            continue
        trial = json.loads(json.dumps(after))
        put(trial, env)
        if arrtool.saved_key_state(trial, store, env) == "saved":
            return env
    return None


def paste_slots(f, cfg, store, environ=None):
    """the secrets the confirm page of this save asks for, in the form's order: [{field, env, label, kind, app,
    optional, saved}]. Only the block, server, target or library this save is about; a variable set in the container
    is left out (it wins over a saved one). saved: a key already kept for it (a name a removed target or library had
    is used again: said, no field). optional: a login, token or URL list not named yet; pasting one names it (env)
    in the same save. reuse: an optional one not named in the form whose value is still saved for this address
    (_reuse_saved_env): the save names it again (the handler puts it in the form), no field is drawn, and quiet when
    the config names it already (nothing to say). Names only, never a value"""
    environ = os.environ if environ is None else environ
    f = f if isinstance(f, dict) else {}
    sec = f.get("section")
    cfg = cfg if isinstance(cfg, dict) else {}
    if sec not in PASTE_SECTIONS or (sec == "integration" and f.get("part")) or \
            (sec == "integration" and f.get("block") in INTEGRATION_RULES):
        return []
    try:
        mutate, _w = config_mutation(f, cfg)
    except NothingToSave:
        mutate = None
    except (ValueError, KeyError, TypeError, AttributeError):
        return []
    after = json.loads(json.dumps(cfg))
    if mutate:
        mutate(after)
    before = {s_["env"] for s_ in arrtool.secret_slots(cfg)}
    pairs = []                                   # (form field, variable, optional, label of an optional one)
    reuse = set()                                # fields named again for a value saved for this address
    if sec == "integration":
        name = f.get("block")
        blk = after.get(name)
        if name not in INTEGRATION_EDITORS or not isinstance(blk, dict):
            return []
        title = INTEGRATION_EDITORS[name][0]
        scgi = name == "rtorrent" and str(blk.get("url") or "").lower().startswith("scgi://")
        own = {_edit_get(blk, k) for k, kind, *_x in INTEGRATION_EDITORS[name][1] if kind == "env"}
        for key, kind, _label, _lim in INTEGRATION_EDITORS[name][1]:
            if kind != "env":
                continue
            env = _edit_get(blk, key) or IMPLICIT_KEY_ENV.get((name, key))
            if env:
                pairs.append((key, env, False, ""))
            elif key in PASTE_OPTIONAL.get(name, ()) and blk.get("url") and not scgi:
                others = {k: v for k, v in after.items() if k != name}
                env = _reuse_saved_env(after, store, env_placeholder(name, key),
                                       lambda c, e, _k=key: _edit_set(c[name], _k, e), others, own)
                if env:
                    _edit_set(blk, key, env)             # named again: its saved value stays this block's
                    own.add(env)
                    reuse.add(key)
                    pairs.append((key, env, False, ""))
                    continue
                env = free_key_env(others, env_placeholder(name, key), taken=own)[0]
                own.add(env)
                pairs.append((key, env, True, f"{title} {'user name' if key == 'user_env' else 'password'}"))
    elif sec == "notify_add":
        ts = (after.get("notify") or {}).get("targets") or []
        t = ts[-1] if ts and isinstance(ts[-1], dict) else {}
        kind = str(t.get("type") or "")
        own = {t.get(k) for k, _w in TARGET_VARS}
        for key, _w in TARGET_VARS:
            if t.get(key):
                pairs.append((key, t[key], False, ""))
            elif key in NOTIFY_PASTE_OPTIONAL.get(kind, ()):
                dflt = f"{kind.upper()}_{'TOKEN' if key == 'token_env' else 'URLS'}"
                env = _reuse_saved_env(after, store, dflt,
                                       lambda c, e, _k=key: c["notify"]["targets"][-1].__setitem__(_k, e), after, own)
                if env:
                    t[key] = env                         # the token a removed target kept: used again
                    own.add(env)
                    reuse.add(key)
                    pairs.append((key, env, False, ""))
                    continue
                env = free_key_env(after, dflt, taken=own)[0]
                own.add(env)
                pairs.append((key, env, True, f"Notifications: {kind} {_NOTIFY_VAR_WHAT[key]}"))
    elif sec == "integration_add":
        name = f.get("block")
        new = after.get(name)
        new = new[-1] if isinstance(new, list) and new and isinstance(new[-1], dict) else {}
        for key, _sfx in MANY_ENV_FIELDS.get(name, ()):
            if new.get(key):
                pairs.append((key, new[key], False, ""))
    elif sec == "instance_add":
        inst = ((after.get("instances") or {}).get(f.get("new_name")) or {})
        if isinstance(inst, dict) and inst.get("api_key_env"):
            pairs.append(("api_key_env", inst["api_key_env"], False, ""))
    slots = {}
    for s_ in arrtool.secret_slots(after):
        slots.setdefault(s_["env"], s_)
    out = []
    for key, env, opt, olabel in pairs:
        if not env_name_ok(env) or environ.get(env):
            continue
        s_ = slots.get(env)
        if not opt and (s_ is None or (sec != "integration" and env in before)):
            continue
        saved = not opt and arrtool.saved_key_state(after, store or {}, env) == "saved"
        quiet = saved and env in before          # kept for this block already: nothing to ask or say
        if quiet and key not in reuse:
            continue
        slot = s_ or {"env": env, "kind": f.get("block") or "notify", "label": olabel}
        out.append({"field": key, "env": env, "label": slot.get("label") or olabel, "kind": slot.get("kind"),
                    "app": slot.get("app"), "optional": opt, "saved": saved, "reuse": key in reuse,
                    "quiet": quiet})
    return out


def key_value_check(value, slot, user=False):
    """the Keys gate's rules for a value (save_key's own): 1 to 512 printable characters, and 8 or more unless it is
    a user name (redaction hides only values of 8+ characters, so a shorter one would show in logs). -> the value,
    stripped; raises ValueError (never naming the value)"""
    value = (value or "").strip()
    if not value or len(value) > 512 or any(not 32 <= ord(ch) < 127 for ch in value):
        raise ValueError("a key is 1 to 512 printable characters")
    if len(value) < 8 and not user:
        raise ValueError(short_key_words(slot))
    return value


def paste_take(offered, pasted):
    """the confirmed save's pasted secrets, checked: each one a field this save's confirm page asked for, by the Keys
    gate's rules. -> [(slot, value)] in the page's order; raises ValueError naming the secret, never its value"""
    by = {o["field"]: o for o in offered if not o["saved"]}
    for field, v in pasted.items():
        if str(v or "").strip() and field not in by:
            raise ValueError("that secret isn't one this save asks for; nothing was saved")
    out = []
    for o in offered:
        v = str(pasted.get(o["field"]) or "").strip()
        if o["saved"] or not v:
            continue
        try:
            out.append((o, key_value_check(v, o, user=str(o["label"]).endswith("user name"))))
        except ValueError as e:
            raise ValueError(f"{paste_label(o)}: {e}. Nothing was saved: paste it again") from None
    return out


def made_name_words(line, typed=()):
    """a confirm page's change line, escaped; a secret's variable the owner didn't type (made for them) in plain
    words, the name itself in title=: "Prowlarr: API key: will be kept under a name made for it" """
    m = re.match(r"^(.*?): Variable with its (.+?): (.*) → ([A-Z][A-Z0-9_]{1,63})\Z", str(line))
    if not m or m.group(4) in set(typed or ()):
        return _e(line)
    return (f"{_e(m.group(1))}: {_e(m.group(2)[:1].upper() + m.group(2)[1:])}: <span title='{_e(m.group(4))}'>will "
            "be kept under a name made for it</span>")


def login_only_confirm_body(block):
    """R3: the confirm page of a card Save… with nothing else to save that can still take a login (a download client
    with none yet): its heading only; the fields are paste_fields_html's"""
    title = (INTEGRATION_EDITORS.get(block) or ("the app",))[0]
    return f"<h2>Add a login to the {_e(title)} card?</h2>"

def paste_fields_html(offered):
    """the confirm page's fields for the secrets a save names (paste_slots): one empty field each, a secret never
    drawn back; a name a removed target or library had, with its key still kept, says it is used again"""
    offered = [o for o in offered or () if not o.get("quiet")]
    if not offered:
        return ""
    rows, said = [], set()
    for o in offered:
        lbl = paste_label(o)
        if o["saved"]:
            keys_ = "<a href='/settings?tab=keys'>Settings → Keys</a>"
            rows.append(f"<p class=help>{_e(lbl)}: the one saved before is used again" + (
                f": it sends to the {_e(lbl.split(' ', 1)[-1])} saved before. To use a different one, replace it on "
                f"{keys_} after saving.</p>" if o.get("kind") == "notify" else
                f". To use a different one, replace it on {keys_} after saving.</p>"))
            continue
        user = str(o["label"]).endswith("user name")
        where = key_where_words({"kind": o.get("kind"), "app": o.get("app"), "labels": [o["label"]]})
        where, _w = ("" if where in said else where), said.add(where)      # a login's two fields: said once
        notes = (["Only if it asks for one."] if o["optional"] and o["kind"] != "notify" else
                 ["Only if " + ("your topic needs one." if o["field"] == "token_env" else "you send without a saved "
                                "Apprise config.")] if o["optional"] else []) + ([where] if where else [])
        rows.append(f"<label>{_e(lbl)} <input type={'text' if user else 'password'} name='{PASTE_PREFIX}"
                    f"{_e(o['field'])}' autocomplete={'off' if user else 'new-password'} spellcheck=false "
                    f"maxlength=512 size=36 placeholder='{_e(key_placeholder({'kind': o.get('kind'), 'labels': [o['label']]}))}'>"
                    + (f"<span class=fhelp>{_e(' '.join(notes))}</span>" if notes else "") + "</label>")
    # S13: a notification target has no card to paste on later: only Settings → Keys, as a link
    later = ("" if all(o.get("kind") == "notify" for o in offered) else "its card or on ")
    return ("<fieldset class=paste><legend>Its secrets</legend><p class=help>Kept in Optimizearr's saved keys, never in "
            f"the settings file, and never shown again. Leave a field blank to paste it later on {later}"
            "<a href='/settings?tab=keys'>Settings → Keys</a>.</p>" + "".join(rows) + "</fieldset>")


def settings_moved(q):
    """an old Settings address -> where it lives now, or None: ?tab=backups is General's Config backups section,
    ?tab=integrations&open=queue_clean (or leaving_soon) is the Rules tab. The query's other fields are kept, each
    checked (never a raw value from the request in the Location)"""
    tab = q.get("tab")
    keep = {k: v for k, v in q.items() if k in ("diff", "msg", "error", "open") and isinstance(v, str)
            and _ALIAS_QUERY_RX.match(v)}
    if tab in SETTINGS_TAB_MOVED:
        to, anchor = SETTINGS_TAB_MOVED[tab]
        return page_url("/settings", tab=to, **keep) + (f"#{anchor}" if not keep.get("diff") else "#diff")
    if tab == "integrations" and q.get("open") in RULE_CARDS:
        return page_url("/settings", tab="rules", **keep) + f"#int-{q['open']}"
    return None


# the download clients whose card shows the Apps check's last word on them (5.19): qBittorrent, SABnzbd and NZBGet
CLIENT_CHECK_KINDS = ("qbit", "sab", "nzbget", "transmission", "deluge", "rtorrent")


def client_checks(svc):
    """{kind: {ok, why, at}}: each download client's row in the Apps check's last report (nothing is read here)"""
    try:
        rep = svc.report("fleet") if hasattr(svc, "report") else None
    except Exception:                                   # noqa: BLE001  only words on a card
        return {}
    rows = rep.get("download_clients") if isinstance(rep, dict) else None
    at = rep.get("at") if isinstance(rep, dict) else None
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get("kind") in CLIENT_CHECK_KINDS:
            row = {"ok": bool(r.get("ok")), "why": str(r.get("why") or "")[:150], "at": at,
                   "version": str(r.get("version") or "")[:40]}
            if isinstance(r.get("server"), str) and r["kind"] in arrtool.LIST_OK_SECTIONS:
                out[f"{r['kind']}~{r['server']}"] = row          # one server's row on a list card
                if r["kind"] in out and not out[r["kind"]]["ok"]:
                    continue                                       # the card's own pill: the first failure stays
            out[r["kind"]] = row
    return out


def client_check_pill(chk, now=None):
    """a client card's pill from its last Apps check (5.19): green "answered 2 h ago", red "last check failed"; ""
    when it hasn't been checked"""
    if not isinstance(chk, dict):
        return ""
    ago = rel_time(chk.get("at"), now or datetime.datetime.now()) if local_dt(chk.get("at")) else ""
    tip = ("The Apps check's last read of it" + (f": {chk['why']}" if chk.get("why") and not chk.get("ok") else "")
           + ".")
    if chk.get("ok"):
        return (f"<span class='pill p-ok' title='{_e(tip)}'>Answered"
                + (f" {_e(ago)}" if ago else "") + "</span>")
    return f"<span class='pill p-bad' title='{_e(tip)}'>Last check failed</span>"


def ls_blocks_read_only(cfg, n):
    """3.8: Leaving Soon is on and its libraries name library n, so n can't be made Read only (arrtool's
    leaving_soon_conf_errors refuses a protected library there while it is on)"""
    ls = (cfg or {}).get("leaving_soon") if isinstance((cfg or {}).get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    return ls.get("enabled") is True and n in libs


LS_LIBRARIES_HREF = "/settings?tab=rules&open=leaving_soon#ls-libraries"


def settings_view(svc):
    """what the config tabs show: the effective schedule, the notify block, instance addresses, backups"""
    cfg = svc.cfg or {}
    try:
        sv = service_config(cfg)
    except ValueError:
        sv = service_config({})
    static = ((cfg.get("connection") or {}).get("method") or "static") == "static"
    insts = {n: (i.get("url") if static else i.get("discovery_url")) or ""
             for n, i in sorted((cfg.get("instances") or {}).items()) if config_library(n, i)}
    modes = {n: {"mode": i.get("mode"), "ladder": i.get("ladder"), "app": i.get("app"), "is_4k": arrtool.is_4k_conf(n, i),
                 "pack": i.get("pack"), "kind": lib_kind(i), "offered": kinds_offered(n, i),
                 "anime": _wiz_anime(n),
                 "score_profiles": i.get("score_profiles") if isinstance(i.get("score_profiles"), list) else [],
                 "language_guards": (i.get("features") or {}).get("language_guards") is not False
                 if isinstance(i.get("features") or {}, dict) else True,
                 "language_blocks": bool((i.get("features") or {}).get("language_blocks"))
                 if isinstance(i.get("features") or {}, dict) else False,
                 "lang_any": i.get("app") == "radarr" and isinstance(i.get("features"), dict)
                 and bool(i["features"].get("profile_language_any")),
                 "variants": _wiz_variants(i.get("features")), "small_files": small_files_view(n, i),
                 "features_ok": isinstance(i.get("features", {}), dict),
                 # 3.8: Leaving Soon is on and lists it: Read only would make the settings stop loading
                 "ls_listed": ls_blocks_read_only(cfg, n),
                 # 3.13: where else the config names it (Remove… is refused until it is taken out there)
                 "refs": config_refs_where(cfg, n, removing=True)}
             for n, i in sorted((cfg.get("instances") or {}).items()) if config_library(n, i)}
    for e in svc.pending_edits() if hasattr(svc, "pending_edits") else []:
        if e.get("kind") == "mode" and e.get("instance") in modes:       # the pick staged on Changes
            modes[e["instance"]]["staged"] = (e.get("mode"), e.get("ladder"), e.get("pack"))
        if e.get("kind") == "files" and (modes.get(e.get("instance")) or {}).get("small_files"):
            modes[e["instance"]]["small_files"]["staged"] = e.get("value")
    live = live_quality_profiles(svc)
    targets = []
    tid_health = svc.notify_health() if hasattr(svc, "notify_health") else {}
    nt = cfg.get("notify") if isinstance(cfg.get("notify"), dict) else {}
    for t in nt.get("targets") or [] if isinstance(nt.get("targets"), list) else []:
        if isinstance(t, dict):
            targets.append({k: bool(target_secret(t.get(k))) for k, _ in TARGET_VARS if t.get(k)})
            if tid_health.get(push_id(t)):
                targets[-1]["health"] = tid_health[push_id(t)]
    return {"jobs": sv["jobs"], "allowed_hosts": sv["allowed_hosts"], "notify": cfg.get("notify") or {},
            "ui_theme": sv.get("ui_theme", "dark"), "update_check": bool(sv.get("update_check")),
            "instances": insts, "static": static, "backups": svc.config_backups()[:10],
            "staged": bool(svc.pending_edits()), "staged_n": staged_count(svc.pending_edits()),
            "verify_ok": svc.verify_ok() if hasattr(svc, "verify_ok") else True,
            "sweep": cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {},
            # 1.1.2: the libraries Schedule's "searched first" may pick (sweep.library_priority)
            "sweep_libs": sweep_first_libraries(cfg),
            "sweep_round": dict(svc.sweep_progress(), pace=sweep_pace(cfg.get("sweep"))) if hasattr(svc, "sweep_progress") else {},
            "hold_strays": arrtool.sweep_hold_strays(cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}, cfg.get("instances")),
            # 1.1.2 (owner's decision 2026-12-21): the Schedule form carries the fingerprint of what it was drawn from
            "sched_seen": schedule_seen(cfg),
            "cloudflare": cfg.get("cloudflare") if isinstance(cfg.get("cloudflare"), dict) else {},
            "storage": cfg.get("storage"),
            "quarantine": arrtool.quarantine_conf(cfg),
            "report_only": arrtool.report_only_conf_on(cfg), "report_only_until": arrtool.report_only_until(cfg), "writer_jobs": svc.writer_jobs_on(),
            "ignored": arrtool.ignored_conf(cfg) if not arrtool.ignored_downloads_errors(cfg) else {},
            "staged_paths": svc.staged_paths() if hasattr(svc, "staged_paths") else ["*"],
            "cfg_stamp": svc.drawn_stamp() if hasattr(svc, "drawn_stamp") else None,
            "modes": modes, "ladders": sorted(cfg.get("ladders") or {}),
            "method": (cfg.get("connection") or {}).get("method") or "static",
            "host": (cfg.get("connection") or {}).get("host") or "", "seeded": bool(cfg.get("_seeded_by")),
            "appdata": (cfg.get("connection") or {}).get("appdata") or "",
            "host_guards": host_guard_conf(cfg), "guard_state": settings_guard_state(svc),
            "sweep_waits": settings_sweep_waits(svc),
            "key_rows": svc.key_rows() if hasattr(svc, "key_rows") else [],
            "client_checks": client_checks(svc),
            "preview": _safe_preview(svc), "live_profiles": live, "target_saved": targets,
            "versions": lib_versions(svc),
            # 5.13: the address the last Apps check used for each library (shown as text; nothing is read here)
            "found_urls": {n: str(x.get("ui") or "") for n, x in
                           (svc.arr_links() if hasattr(svc, "arr_links") else {}).items() if isinstance(x, dict)},
            "blocks": {b: cfg.get(b) for b in INTEGRATION_ORDER if b in cfg},
            # Bazarr's libraries (its server rows' tick boxes): the config's Radarr and Sonarr libraries
            "arr_libs": sorted(n for n, i in (cfg.get("instances") or {}).items()
                               if isinstance(i, dict) and i.get("app") in INSTANCE_APPS),
            "switches": {sw: page_switch_on(cfg, sw) for sw in PAGE_SWITCHES},
            # 1.0.7: Keep it fixed's dry run beside each switch (the keep-fixed job's last report, and the date fix's)
            "keep_fixed": keep_fixed_view(svc, cfg),
            # the Rules cards' pill: what the rules do now, not whether the block has a setting
            "rules_on": {"queue_clean": queue_removals_on(cfg),
                         "leaving_soon": ls_rule_state(cfg)},
            # 3.5: mover pausing, space pausing and category moves: is their config block finished?
            "writer_setup": writer_setup_state(cfg),
            "writer_parts": writer_setup_parts(cfg),
            "qbit_writes": cfg.get("qbit_writes") if isinstance(cfg.get("qbit_writes"), dict) else {},
            "indexer_names": svc.indexer_names(),
            "public_indexers": sorted(svc.public_indexer_names()) if hasattr(svc, "public_indexer_names") else [],
            "ms_sections": media_known_sections(getattr(svc, "state_dir", None)),
            # the media server cards' date fix: every library the server has, what feeds it, and its checklist
            "ms_libraries": media_known_libraries(getattr(svc, "state_dir", None)),
            # 1.0.7: the Folders a blank card could have (folder_suggestions), and the arrs' root folders
            "folder_sug": folder_suggestions(getattr(svc, "state_dir", None), cfg),
            "arr_roots": fleet_arr_roots(svc),
            "ms_datefix": ms_datefix_state(svc),
            "ls_libs": ls_library_rows(cfg),
            "ls_stray": ls_stray_libraries(cfg),
            # 1.0.5 (D105): the protect-mode exceptions per read-only library, and names the lists hold besides
            "ro_exceptions": ro_exceptions_now(cfg),
            "library_language": library_language_now(cfg),
            # C5 (1.0.8): when each Settings card was last saved from the page (since the service started)
            "card_saved": dict(getattr(svc, "card_saved", None) or {}),
            "ro_others": sorted({x for k in _RO_LIST_PATH for x in _ro_list(cfg, k)} -
                                set(ro_exception_libraries(cfg)) - set(ro_named_others(cfg)))}


def settings_guard_state(svc):
    """{guard: its last reading} for the cache, mover and parity rows on Settings → General (the 60 s cached
    readings Status uses; {} when they can't be had)"""
    try:
        got = svc.guards() if hasattr(svc, "guards") else None
        rows = got[0] if isinstance(got, tuple) else got
        return {g["guard"]: g for g in rows or [] if isinstance(g, dict) and g.get("guard") in HOST_GUARD_ROWS}
    except Exception:                    # noqa: BLE001  the field still shows; "not read yet"
        return {}


def settings_sweep_waits(svc):
    """1.1.2 live review (system-1): the checks the upgrade search waits on now, whole, as Status' tile, Setup and
    Upgrade search name them (sweep_wait_list over the same cached readings): [] when none, or it is off"""
    try:
        sw = dict(getattr(svc, "sweep", None) or {})
        if not sw.get("enabled") or sweep_report_only_now(sw):
            return []
        got = svc.guards() if hasattr(svc, "guards") else None
        rows = got[0] if isinstance(got, tuple) else got
        return [t for _k, t, _s in sweep_wait_list({"sweep": {"state": sw.get("state"), "reason": sw.get("reason")},
                                                     "guards": rows or []})]
    except Exception:                    # noqa: BLE001  the form still shows
        return []


# each media server's date fix jobs: (snapshot, date fix, libraries check), and the page that shows their runs
MS_DATEFIX_JOBS = {"plex": ("plex-snapshot", "plex-addedat", "plex-check"),
                   "jellyfin": ("media-snapshot", "media-addedat", "media-check"),
                   "emby": ("media-snapshot", "media-addedat", "media-check")}


def ms_datefix_page(kind):
    return "/plex" if kind == "plex" else page_url("/media", server=kind)


def ms_datefix_state(svc):
    """{plex|jellyfin|emby: {snapshot_at, snapshot_items, snap_on, job_on, check_at, check_failed}} for the media
    server cards' date fix checklist: what the jobs left in the state folder and whether they are on. Nothing is read
    from a server here; a server not in the config has no entry."""
    cfg = svc.cfg if isinstance(getattr(svc, "cfg", None), dict) else {}
    sd = getattr(svc, "state_dir", None)
    out = {}
    for kind, (snap_job, fix_job, check_job) in MS_DATEFIX_JOBS.items():
        if not isinstance(cfg.get(kind), dict):
            continue
        d = {"snapshot_at": None, "snapshot_items": 0, "snap_on": False, "job_on": False, "check_at": None,
             "check_failed": False}
        try:
            names = arrtool.ms_files(kind) if kind != "plex" else {"snapshot": arrtool.ADDEDAT_SNAPSHOT}
            snap = read_json_or_none(os.path.join(sd, names["snapshot"])) if isinstance(sd, str) else None
            if isinstance(snap, dict) and isinstance(snap.get("sections"), dict):
                d["snapshot_at"] = str(snap.get("at") or "")[:40] or "?"
                d["snapshot_items"] = sum(len(v["items"]) for v in snap["sections"].values()
                                          if isinstance(v, dict) and isinstance(v.get("items"), dict))
            if hasattr(svc, "job_spec"):
                d["snap_on"] = svc.job_spec(snap_job).get("enabled") is not False
                d["job_on"] = svc.job_spec(fix_job).get("enabled") is not False
            if kind == "plex":
                rep = read_json_or_none(os.path.join(sd, "plex-check.json")) if isinstance(sd, str) else None
                d["check_at"] = str(rep.get("at") or "")[:40] or None if isinstance(rep, dict) else None
            else:
                mc = read_json_or_none(os.path.join(sd, arrtool.MS_CHECK_REPORT)) if isinstance(sd, str) else None
                rep = ((mc.get("servers") or {}).get(kind) if isinstance(mc, dict) and
                       isinstance(mc.get("servers"), dict) else None)
                if isinstance(rep, dict):
                    d["check_failed"] = bool(rep.get("error"))
                    d["check_at"] = str(rep.get("at") or mc.get("at") or "")[:40] or None
            j = (getattr(svc, "jobs", None) or {}).get(check_job) if kind == "plex" else None
            if isinstance(j, dict) and _int(j.get("fails")) > 0:
                d["check_failed"] = True            # its last run stopped (a server it couldn't read, a refused key)
        except Exception:                           # noqa: BLE001  only the card's checklist; it says "not yet"
            pass
        out[kind] = d
    return out


def media_known_sections(state_dir):
    """{plex|jellyfin|emby: [(library name, "movie"|"show")]} as the last Plex check and Jellyfin/Emby check read
    them (plex-check.json, media-check.json): the names the Leaving Soon and Libraries fields suggest. Nothing is read
    from a server here; a server not checked yet has no entry (the fields are then typed)."""
    out = {}
    if not isinstance(state_dir, str):
        return out

    def rows(secs):
        return [(str(x.get("title"))[:100], str(x.get("type"))) for x in secs if isinstance(x, dict) and x.get("title")
                and x.get("type") in ("movie", "show")][:40] if isinstance(secs, list) else []
    pc = read_json_or_none(os.path.join(state_dir, "plex-check.json"))
    if isinstance(pc, dict) and rows(pc.get("sections")):
        out["plex"] = rows(pc.get("sections"))
    mc = read_json_or_none(os.path.join(state_dir, arrtool.MS_CHECK_REPORT))
    for k, v in ((mc or {}).get("servers") or {}).items() if isinstance(mc, dict) and \
            isinstance(mc.get("servers"), dict) else ():
        if k in arrtool.MS_KINDS and isinstance(v, dict) and rows(v.get("sections")):
            out[k] = rows(v.get("sections"))
    return out


def _roots_meet(a, b):
    """do two lists of folders overlap: one is the other, or holds it"""
    return any(arrtool._under(x, [y]) or arrtool._under(y, [x]) for x in a for y in b)


def media_known_libraries(state_dir):
    """{plex|jellyfin|emby: {"libs": [{title, type, key, feeds}], "feeds_known": bool}} as the last Plex check and
    Jellyfin/Emby check read them: every movie and TV library the server has, and the Radarr/Sonarr libraries whose
    root folders are in it (feeds: by folders, after the card's path map). feeds_known is False for a report from
    before the check kept each library's root folders. Nothing is read from a server here; a server not checked yet
    (or whose check failed) has no entry."""
    out = {}
    if not isinstance(state_dir, str):
        return out

    def one(rep):
        secs = rep.get("sections") if isinstance(rep, dict) else None
        if not isinstance(secs, list):
            return None
        ins = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
        roots = {str(n)[:60]: [str(r) for r in v.get("roots")[:20] if isinstance(r, str) and r.startswith("/")]
                 for n, v in ins.items() if isinstance(v, dict) and isinstance(v.get("roots"), list)}
        libs = []
        for x in secs[:40]:
            if not (isinstance(x, dict) and x.get("title") and x.get("type") in ("movie", "show")):
                continue
            sr = [str(r) for r in x.get("roots") or [] if isinstance(r, str) and r.startswith("/")] \
                if isinstance(x.get("roots"), list) else []
            libs.append({"title": str(x["title"])[:100], "type": x["type"], "key": str(x.get("key") or "")[:64],
                         "feeds": sorted(n for n, rs in roots.items() if sr and _roots_meet(sr, rs))})
        return {"libs": libs, "feeds_known": bool(roots)}
    pc = read_json_or_none(os.path.join(state_dir, "plex-check.json"))
    got = one(pc)
    if got is not None:
        out["plex"] = got
    mc = read_json_or_none(os.path.join(state_dir, arrtool.MS_CHECK_REPORT))
    for k, v in ((mc or {}).get("servers") or {}).items() if isinstance(mc, dict) and \
            isinstance(mc.get("servers"), dict) else ():
        if k in arrtool.MS_KINDS and isinstance(v, dict) and not v.get("error"):
            got = one(v)
            if got is not None:
                out[k] = got
    return out


# 1.0.7: the Folders a card could have, worked out from what the last checks read (layer 1 of the automatic setup):
# a torrent client's save paths against the folders this container sees (arrtool's folder-detect.json, written by the
# torrent check), a media server's library folders against the arrs' root folders (its last check). Shown pre-filled
# in a blank Folders field, saved only by the card's own Save… (a config save); a set one is never replaced
FOLDER_CARDS = ("qbit", "transmission", "deluge", "rtorrent", "plex", "jellyfin", "emby")


def folder_suggestions(state_dir, cfg):
    """{card or "qbit~server": {"map": {left: right}, "from": words}} for the cards whose Folders could be filled in"""
    out = {}
    if not isinstance(state_dir, str):
        return out
    det = read_json_or_none(os.path.join(state_dir, arrtool.FOLDER_DETECT_REPORT))
    for cid, x in ((det or {}).get("clients") or {}).items() if isinstance(det, dict) and \
            isinstance(det.get("clients"), dict) else ():
        prop = x.get("proposal") if isinstance(x, dict) else None
        if not isinstance(prop, dict) or not prop:
            continue
        clean = {str(a)[:250]: str(b)[:250] for a, b in list(prop.items())[:8]
                 if isinstance(a, str) and isinstance(b, str) and a.startswith("/") and b.startswith("/")}
        if clean:
            kind = arrtool.id_kind(cid) if hasattr(arrtool, "id_kind") else cid
            out[cid if kind != "qbit" or cid == "qbit" else f"qbit~{cid}"] = {
                "map": clean, "from": "its torrents' folders, and the folders this container sees"}
    reps = {"plex": read_json_or_none(os.path.join(state_dir, "plex-check.json"))}
    mc = read_json_or_none(os.path.join(state_dir, arrtool.MS_CHECK_REPORT))
    for k in arrtool.MS_KINDS:
        v = ((mc or {}).get("servers") or {}).get(k) if isinstance(mc, dict) and \
            isinstance(mc.get("servers"), dict) else None
        reps[k] = v if isinstance(v, dict) and not v.get("error") else None
    for k, rep in reps.items():
        if not isinstance(rep, dict) or not isinstance(rep.get("sections"), list):
            continue
        locs = [str(r) for x in rep["sections"][:40] if isinstance(x, dict) and isinstance(x.get("roots"), list)
                for r in x["roots"][:20] if isinstance(r, str) and r.startswith("/")]
        ins = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
        roots = [str(r) for v in ins.values() if isinstance(v, dict) and isinstance(v.get("roots"), list)
                 for r in v["roots"][:20] if isinstance(r, str) and r.startswith("/")]
        if not locs or not roots or _roots_meet(locs, roots):
            continue                     # they meet already: nothing to map
        prop = arrtool.propose_path_map(locs, targets=roots)
        if prop:
            out[k] = {"map": dict(prop), "from": "its libraries' folders, and Radarr's and Sonarr's root folders"}
    return out


def folder_problems(card, pm, arr_roots=()):
    """a set Folders' lines that look wrong: [(left, right, why)]. A torrent client's right side must be a folder this
    container sees; a media server's (the arrs' path) must meet an arr root folder, when they are known"""
    out = []
    for a, b in list((pm or {}).items())[:50] if isinstance(pm, dict) else ():
        if str(a).startswith("_") or not isinstance(b, str):
            continue
        if card in ("plex", "jellyfin", "emby"):
            if arr_roots and not _roots_meet([b], list(arr_roots)):
                out.append((a, b, "no Radarr or Sonarr root folder is in it or holds it"))
        elif not container_readable(b):
            out.append((a, b, "this container can't see it"))
    return out


def folder_hint_html(card, sug, blank, problems, title):
    """the words over a card's Folders field: the suggestion (pre-filled below while the field is blank) or what looks
    wrong in the one set"""
    out = ""
    if blank and sug and sug.get("map"):
        lines = "; ".join(f"{a} = {b}" for a, b in sug["map"].items())
        out += (f"<p class=help>These look like the same folder: use <code>{_e(lines)}</code>? <span class=mut>(from "
                f"{_e(sug.get('from') or 'the last check')}, filled in below: press Save… to keep it)</span></p>")
    for a, b, why in problems[:6]:
        out += f"<p class=warn>Folders: <code>{_e(a)} = {_e(b)}</code> looks wrong: {_e(why)}.</p>"
    return out


# Leaving Soon's libraries on Settings → Rules: the media server and its library, and the two rules that put a title
# in. Every other rule of a library stays in the config file (docs/leaving-soon.md) and is kept as it is
LS_PAGE_LIB_KEYS = ("section", "server", "watched_more_than_days", "never_played_added_more_than_days")
LS_PAGE_DAYS = (1, 3650)


def ls_media_servers(cfg):
    """the media servers set up (an address): the Leaving Soon library rows' choices, in a fixed order"""
    cfg = cfg if isinstance(cfg, dict) else {}
    return [k for k in arrtool.LS_SERVERS if isinstance(cfg.get(k), dict) and cfg[k].get("url")]


def ls_library_rows(cfg):
    """one row per Radarr/Sonarr library Leaving Soon may use (not read only): its server (own or default), library
    there, the two rules, and the rules the config file adds"""
    cfg = cfg if isinstance(cfg, dict) else {}
    ls = cfg.get("leaving_soon") if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    dflt = arrtool.ls_default_server(cfg)
    out = []
    for n, i in sorted((cfg.get("instances") or {}).items()):
        if not config_library(n, i) or i.get("app") not in ("radarr", "sonarr") or i.get("mode") == "protect":
            continue
        lib = libs.get(n) if isinstance(libs.get(n), dict) else {}
        out.append({"instance": n, "app": i["app"], "server": str(lib.get("server") or dflt),
                    "own_server": bool(lib.get("server")), "section": "" if lib.get("section") is None else
                    str(lib.get("section")), "watched": lib.get("watched_more_than_days"),
                    "never": lib.get("never_played_added_more_than_days"),
                    "more": sorted(k for k in lib if not str(k).startswith("_") and k not in LS_PAGE_LIB_KEYS)})
    return out


def ls_stray_libraries(cfg):
    """1.1.3 (U2-01): the names leaving_soon.libraries has that are no library in the config (left from the example
    file, or a library renamed by hand), in the config's order. The config check refuses Leaving Soon on while one is
    there, so the Libraries table lists each with a Take it out box. Never a library that exists, whatever its type"""
    cfg = cfg if isinstance(cfg, dict) else {}
    ls = cfg.get("leaving_soon") if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
    return [str(n) for n in libs if not str(n).startswith("_") and n not in insts]


def ls_blocking_libraries(cfg):
    """the libraries whose rules stop Leaving Soon from being turned on, as the config check refuses them: (names that
    are no library in the config, Read only libraries)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    ls = cfg.get("leaving_soon") if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
    return ls_stray_libraries(cfg), [str(n) for n in libs if not str(n).startswith("_") and isinstance(
        insts.get(n), dict) and insts[n].get("mode") == "protect"]


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def sent_back(raw, cur, shown=None):
    """whether a number field came back as the form drew it (shown: the text it drew when that isn't the number
    itself). The config file may hold a number the tool accepts and a form wouldn't (strikes 0, a job every 336
    hours): it is kept as it is, so one such field never blocks saving the others"""
    return is_number(cur) and raw == (str(cur) if shown is None else shown)


def number_limits(lo, hi, cur, step=""):
    """a number field's min, max and step; none for a saved number outside them, which the browser would refuse to
    send back"""
    odd = is_number(cur) and (not lo <= cur <= hi or not step and cur != int(cur))
    return " step=any" if odd else f" min={lo} max={hi}{step}"


def _ls_days_field(f, key, n, label, cur=None):
    """a days field of one Leaving Soon library row. cur: the config's value now (sent_back)"""
    raw = str(f.get(key) or "").strip()
    if not raw:
        return None
    if sent_back(raw, cur):
        return cur
    if not re.match(r"^\d{1,4}\Z", raw) or not LS_PAGE_DAYS[0] <= int(raw) <= LS_PAGE_DAYS[1]:
        raise ValueError(f"{n}: {label}: a whole number of days from {LS_PAGE_DAYS[0]} to {LS_PAGE_DAYS[1]}")
    return int(raw)


def _sections_has(sc, ref):
    """does a media server's sections (a list, or {name: [instances]}) already name this library"""
    names = list(sc) if isinstance(sc, (list, dict)) else []
    return any(str(x).strip().lower() == str(ref).strip().lower() for x in names if not str(x).startswith("_"))


def ls_libraries_mutation(f, cfg):
    """Settings → Rules → Leaving Soon → Libraries: each library's media server, its library there and the two rules
    that put a title in (srv~N, sec~N, wm~N, np~N for each library row the form sent). A blank library takes it out of
    Leaving Soon (only when the config file gives it no other rule). stray~N=1 takes out the entry of a library that
    isn't in the config (ls_stray_libraries). The library is added to that server's sections
    (the libraries this tool may change) when it isn't there, and the confirm page says so. Never a writer switch:
    leaving_soon.enabled and delete stay with their own buttons."""
    cfg = cfg if isinstance(cfg, dict) else {}
    rows = {r["instance"]: r for r in ls_library_rows(cfg)}
    have = ls_media_servers(cfg)
    sent = [n for n in rows if f"sec~{n}" in f]
    if not sent:
        raise ValueError("no library in the form")
    if not have:
        raise ValueError("add Plex, Jellyfin or Emby on Settings → Integrations first: Leaving Soon's collection is "
                         "in a media server")
    dflt = arrtool.ls_default_server(cfg)
    ls = json.loads(json.dumps(cfg.get("leaving_soon"))) if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    libs = dict(libs)
    adds = {}                                   # server -> library names added to its sections
    said = []
    for n in ls_stray_libraries(cfg):
        # 1.1.3 (U2-01): an entry for a library that isn't in the config, ticked to be taken out: only that entry
        if f.get(f"stray~{n}") == "1":
            libs.pop(n)
            said.append(f"{n}: its rules taken out (there is no library called {n})")
    for n in sent:
        sec = str(f.get(f"sec~{n}") or "").strip()
        cur = libs.get(n) if isinstance(libs.get(n), dict) else None
        if not sec:
            if cur is None:
                continue
            more = rows[n]["more"]
            if more:
                raise ValueError(f"{n}: the config file gives it more rules ({', '.join(more)}): take them out there "
                                 "first, or keep a library for it")
            libs.pop(n)
            said.append(f"{n}: out of Leaving Soon")
            continue
        if len(sec) > 100 or any(ord(ch) < 32 for ch in sec):
            raise ValueError(f"{n}: the library's name, up to 100 characters on one line")
        srv = str(f.get(f"srv~{n}") or dflt)
        if srv not in have:
            raise ValueError(f"{n}: pick a media server that is set up ({', '.join(arrtool.LS_LABEL[k] for k in have)})")
        wm = _ls_days_field(f, f"wm~{n}", n, "Watched, then not played for", (cur or {}).get("watched_more_than_days"))
        npd = _ls_days_field(f, f"np~{n}", n, "Never played and in the library for",
                             (cur or {}).get("never_played_added_more_than_days"))
        new = dict(cur or {})
        new["section"] = int(sec) if sec.isdigit() and isinstance((cur or {}).get("section"), int) else sec
        new["server"] = srv                      # always written: a library never follows a default that moves
        for k, v in (("watched_more_than_days", wm), ("never_played_added_more_than_days", npd)):
            if v is None:
                new.pop(k, None)
            else:
                new[k] = v
        if new.get("watched_more_than_days") is None and new.get("never_played_added_more_than_days") is None \
                and not new.get("tag_schedules"):
            raise ValueError(f"{n}: give it a rule: Watched, then not played for, or Never played and in the library for (days)")
        if new != cur:
            libs[n] = new
            rule = "; ".join(x for x in (f"watched more than {wm} days" if wm else "",
                                         f"never played and added more than {npd} days" if npd else "") if x)
            said.append(f"{n} → {arrtool.LS_LABEL[srv]} {sec!r}" + (f" ({rule})" if rule else ""))
        if not _sections_has((cfg.get(srv) or {}).get("sections"), sec) and \
                sec.lower() not in {x.lower() for x in adds.get(srv, [])}:
            adds.setdefault(srv, []).append(sec)
    if not said and not adds:
        raise NothingToSave()

    def mutate(c):
        if not isinstance(c.get("leaving_soon"), dict):
            c["leaving_soon"] = {}
        c["leaving_soon"]["libraries"] = libs
        for srv, names in adds.items():
            b = c.get(srv)
            sc = b.get("sections")
            if isinstance(sc, dict):
                for x in names:
                    sc[x] = [n for n in sent if str((libs.get(n) or {}).get("section")) == x] or None
            else:
                b["sections"] = list(sc or []) + names
    what = "Leaving Soon libraries: " + "; ".join(said) if said else "Leaving Soon libraries"
    for srv, names in adds.items():
        what += (f"; {arrtool.LS_LABEL[srv]} libraries this tool may change: + {', '.join(names)} (its date fix "
                 "covers them too, once that job is on)")
    return mutate, what


def live_quality_profiles(svc):
    """{library: [{name, scored}]} from the last Apps check (fleet's Profiles view): the score_profiles picker's tick
    boxes. Nothing is read from an arr here; a library the check didn't read has no entry (the text field stays)."""
    try:
        ins = (svc.report("fleet") or {}).get("instances") or {}
    except Exception:
        return {}
    out = {}
    for n, v in ins.items() if isinstance(ins, dict) else ():
        pr = v.get("profiles") if isinstance(v, dict) else None
        q = pr.get("quality") if isinstance(pr, dict) else None
        if isinstance(q, list):
            rows = [{"name": str(p.get("name") or "")[:100], "scored": _int(p.get("scored")),
                     **({"uhd": True} if arrtool.is_4k_profile(p) else {})}
                    for p in q[:60] if isinstance(p, dict) and p.get("name")]
            if rows:
                out[n] = rows
    return out


def lib_versions(svc):
    """{library: {version, holyarrs}} from the last Apps check, for the version note on Settings → Libraries. Nothing
    is read from an arr here"""
    try:
        ins = (svc.report("fleet") or {}).get("instances") or {}
    except Exception:                                    # noqa: BLE001  only words
        return {}
    return {n: {"version": str(v.get("version") or "")[:30],
                "holyarrs": any(isinstance(f, dict) and f.get("check") == "holyarrs" for f in v.get("findings") or [])}
            for n, v in ins.items() if isinstance(v, dict) and v.get("app") in ("radarr", "sonarr")} \
        if isinstance(ins, dict) else {}


def _safe_preview(svc):
    try:
        return svc.notify_preview()
    except Exception:                 # a page never fails over its preview
        return None


WEEKDAY_WORDS = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday",
                 "sat": "Saturday", "sun": "Sunday"}


def weekly_when_words(spec):
    """6.F10: the weekly report's day and time in words ("Sunday at 09:00"), from notify.weekly_at (the sender's own
    rule: a weekday name and a time; Sunday 09:00 when not set); "" when the setting can't be read"""
    spec = "Sun 09:00" if spec in (None, "") else spec
    m = re.match(r"^\s*(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w*\s+(\d{1,2}):(\d{2})\s*\Z", str(spec), re.I)
    if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
        return ""
    return f"{WEEKDAY_WORDS[m.group(1).lower()]} at {int(m.group(2)):02d}:{m.group(3)}"


def weekly_when_parts(spec):
    """notify.weekly_at -> ("sun", "09:00"), or ("", "") when it can't be read (it is then not sent)"""
    words_ = weekly_when_words(spec).split(" at ")
    return (words_[0][:3].lower(), words_[1]) if len(words_) == 2 else ("", "")


def weekly_when_html(spec):
    """1.3.0 (F17-8): the weekly report's day and time as fields of When and how (they were in the config file only)"""
    day, at = weekly_when_parts(spec)
    return ("<label id=weekly-when title='Config file: notify.weekly_at'>Weekly report on <select name=weekly_day>"
            + ("" if day else "<option value='' selected>not sent</option>")
            + "".join(f"<option value={d}{' selected' if d == day else ''}>{w}</option>" for d, w in WEEKDAY_WORDS.items())
            + f"</select> at <input name=weekly_time value='{_e(at)}' size=5 maxlength=5 class='w5 hhmm' inputmode=numeric "
            f"pattern='{HHMM_TYPED}' title='24-hour clock, for example 0900 or 09:00'>"
            + ("" if day else "<span class='fhelp warn'>The day and time in the config file can't be read, so it is not sent. "
                              "Pick a day and a time here.</span>")
            + help_line(Html("The container's time. Its page is <a href='/report/weekly'>the weekly report</a>.")) + "</label>")


DIGEST_OFF = "off"            # notify.digest_at while the daily digest is turned off (Service._maybe_digest sends at a time only)


def digest_when_html(nt):
    """1.3.0 (F17-8): the daily digest's tick and its time; without the tick no digest goes out"""
    off = nt.get("digest_at") == DIGEST_OFF
    return ("<input type=hidden name=digest_shown value=1><label class=tick><input type=checkbox class=sw name=digest_on"
            + ("" if off else " checked") + "> Send a daily digest</label>"
            + help_line("Off: what waits for it (low alerts held by quiet hours, news, problems open for over 72 hours) isn't "
                        "sent. High alerts still go out at once.").replace("<span class=fhelp>", "<p class='mut relhelp'>").replace("</span>", "</p>")
            + f"<label>Daily digest at <input name=digest_at value='{_e('08:00' if off else nt.get('digest_at') or '08:00')}' ")


def what_sent_html(nt):
    """5.F1: Settings → Notifications → What gets sent: every kind of message, when it goes and what holds it back.
    Read only; the digest time and quiet hours are the settings above and below it"""
    nt = nt if isinstance(nt, dict) else {}
    dig = nt.get("digest_at") or "08:00"
    dig_off = dig == DIGEST_OFF
    qh = nt.get("quiet_hours")
    always = ", ".join(sorted(ALWAYS_PUSH))
    items = [
        ("High alerts", "something is broken and needs you (the config check failing, a safety stop, the config "
                        "unreadable, a disk about to fill, a job that failed twice in a row). Sent at once, and "
                        "again after 24 hours and after 72 hours while still open. After that it appears in the "
                        "daily digest only."),
        ("Low alerts", "news worth a look but nothing broken yet (a job that failed once). "
                       "Sent without a sound where the service can (ntfy, Discord, Telegram, Pushover, Gotify), at most once a day per alert" + (f". Between {qh} they wait for the daily digest instead"
                                        if qh else ". With quiet hours set below they wait for the daily digest "
                                        "during those hours") + "."),
        ("Resolved", "one short message when a problem's check passes again: it is fixed. It goes only to the "
                     "targets that got the problem."),
        ("Sent again", "a message a target didn't take because it gave no answer or had an error of its own is sent to it "
                       "again for up to 24 hours, unless the problem is fixed by then."),
        ("Daily digest", "off: what would wait for it isn't sent. Turn it on under When and how.") if dig_off else ("Daily digest", f"one message a day at {dig} with what waited for it: low alerts held by quiet hours, "
                         "the news that is never sent at once, and any open problem past its 72 hour reminder. A time "
                         "inside quiet hours is sent when they end."),
        ("Weekly report", f"one message a week ({weekly_when_words(nt.get('weekly_at')) or 'day not readable'}): "
                          "the week's headline in numbers, with a link to the full report when the status page "
                          "address is set."),
    ]
    return ("<section id=what-sent><h2>What gets sent</h2><ul>"
            + "".join(f"<li><b>{_e(a)}:</b> {_e(b)}</li>" for a, b in items)
            + f"</ul><p class=mut>These are always sent, at once, and can't be muted or turned down: "
            f"{_e(always)}. A target set to <b>high alerts only</b> gets high alerts and their resolved "
            "messages, and nothing else: no low alerts, digest or weekly report. Nothing is sent from this page except a test you ask for.</p></section>")


def preview_body_lines(body, titles=None):
    """6.13: the digest's "Still open: a, b, c" head as one item per line (the real message keeps its one line).
    titles: the open alerts' titles (S2: built from the list, never by splitting the joined line, since a title can
    hold ", " itself); None: split the line, as before"""
    body = str(body or "")
    first, nl, rest = body.partition("\n")
    if first.startswith("Still open: "):
        items = ([str(x) for x in titles] if isinstance(titles, list) and titles else
                 first[len("Still open: "):].split(", "))
        first = "Still open:" + "".join("\n  · " + x for x in items if x)
    return first + nl + rest


def target_field_types(cls):
    """the notification types a field of Add a notification target belongs to (its label's class), from the same
    tables the server checks the form with: the page script sends only the chosen type's fields (1.1.0 PR 5); the
    server still refuses or ignores the rest as before"""
    if cls == "f-chat":
        return ("telegram",)
    if cls == "f-embed":
        return ("discord",)
    if cls == "f-url":
        return tuple(t for t in NOTIFY_TYPES if t not in TARGET_NO_URL)
    var = {"f-token": "token_env", "f-user": "user_env", "f-urls": "urls_env"}.get(cls)
    return tuple(t for t in NOTIFY_TYPES if var in TARGET_TYPE_VARS.get(t, ())) if var else NOTIFY_TYPES


def target_types_attr(cls):
    return f" data-types='{_e(' '.join(target_field_types(cls)))}'"


def render_notify_preview(pv, targets=None):
    """Settings -> Notifications: what the digest and the weekly report would send now (read-only; no Send here, the
    targets' Send test is above). Quiet hours are set above, not repeated. targets: how many notification targets
    the config has (0: nothing is sent at all, said first, 1.F23; None: not known)"""
    if not isinstance(pv, dict):
        return ""
    lead = ("<p><b>Nothing is sent yet: add a target above.</b> Once one is added, this is what it would get, built "
            "the same way as the real message.</p>" if targets == 0 else
            "<p class=mut>What would be sent now, built the same way as the real message. Nothing is sent from here "
            "and nothing is cleared.</p>")
    out = ["<section id=notify-preview><h2>Preview</h2>" + lead]
    if targets == 0:
        # C29 (1.0.8): with no target nothing is sent: the sample messages wait in a fold, the card one line tall
        out.append("<details class=hfold><summary>Show what a target would get</summary>")
    for key, what in (("digest", "Daily digest"), ("weekly", "Weekly report")):
        m = pv.get(key)
        out.append(f"<h3>{what}</h3>")
        if not m:
            out.append("<p class='mut emptyl'>Nothing waiting: no digest would be sent.</p>")
        elif m.get("error"):
            out.append(f"<p class=warn>Could not build it: {_e(m['error'])}</p>")
        elif m.get("none"):
            out.append(f"<p class=mut>{_e(m['none'])}</p>")
        else:
            out.append(f"<p><b>{_e(m.get('title'))}</b></p><pre class=pv>{_e(preview_body_lines(m.get('body'), m.get('open')))}</pre>")
    out.append("<p class=mut>The weekly report's own page: <a href='/report/weekly'>open the weekly report</a>.</p>")
    out.append("</details></section>" if targets == 0 else "</section>")
    return "".join(out)


def target_health_html(h):
    """a target's own row: when it last took a message, or that its last ones failed, and how many wait (1.2.7)"""
    if not h:
        return ""
    now = datetime.datetime.now()
    out = []
    if h.get("failed"):
        n = h["failed"]
        out.append(f"<div><span class=bad>{'Last message' if n == 1 else f'Last {n} messages'} failed</span></div>")
    if h.get("ok"):
        out.append(f"<div class=mut>Last delivered {when_rel_html(h['ok'], now)}</div>")
    if h.get("waits"):
        out.append(f"<div class=mut>{plural(h['waits'], 'message')} {'waits' if h['waits'] == 1 else 'wait'} to be sent "
                   "again</div>")
    return "".join(out)


def render_notify_log(rows, mutes, always=()):
    """Settings → Notifications: what was sent, to which kind of target (never its URL or topic), and the result;
    Mute… per alert key, and the mutes in force with Unmute…"""
    rows = rows or []
    # C29 (1.0.8): an empty log is one line; what the columns mean is said once there are rows to read
    out = ["<section id=notify-log><h2>Delivery log</h2>" + ("" if not rows else help_list(
        # K27: muting is said once here; Muted alerts below only lists the mutes
        ["Never the URL or topic.", "Mute… on a row holds that alert back: it is listed as muted and not sent. "
                                    "The mutes in force are under Muted alerts."],
        lead=f"Every notification, newest first (the last {NOTIFY_LOG_KEEP}): the kind of target, the alert, its level "
             "and the HTTP status or kind of error, with what a failure means under it."))]
    if not rows:
        # 5.F7: the Muted alerts section below is shown with an empty log too (its list of always-sent alerts)
        out.append(f"<p class='mut emptyl'>No notifications sent yet. Once one is, it is listed here (the last "
                   f"{NOTIFY_LOG_KEEP}), never with its URL or topic.</p>")
    else:
        opts = "".join(f"<option value={k}>{lbl}</option>" for k, lbl in (("1", "1 day"), ("7", "7 days"),
                                                                          ("30", "30 days"),
                                                                          ("forever", "until unmuted")))
        out.append("<table><tr><th>when</th><th>target</th><th>alert</th><th>level</th><th>result</th><th><span class=sr>Actions</span></th></tr>")
        seen = set()
        for r in rows:
            key = r.get("key") or ""
            res = r.get("result") or ""
            cls = "mut" if res == "muted" else "ok" if res.startswith("HTTP 2") or res in ("sent",
                                                                                         "handed to the notifier") \
                else "bad"
            act = ""
            if key and key not in seen and key not in (mutes or {}) and key not in always and key != "test" and \
                    not (key in (DISK_LOW_ALERT, DISK_STEADY_ALERT) and DISK_ALERT in (mutes or {})):
                act = (f"<form class='inline small' method=post action='{MUTE_POST}'><input type=hidden name=action "
                       f"value=mute><input type=hidden name=key value='{_e(key)}'><select name=days "
                       f"aria-label='mute for'>{opts}</select><button>Mute…</button></form>")
            seen.add(key)
            means = delivery_words(res, r.get("target"))
            means = f"<br><small class=mut>{_e(means)}</small>" if means else ""
            # NOTIFY-log: the time as the other tables say it, the alert by its name (its key on hover)
            nm = alert_name(key) if key else ""
            nm = nm[4:] if nm.startswith("the ") else nm          # "Weekly report", as a table cell says it
            nm = nm[:1].upper() + nm[1:]
            out.append(f"<tr><td class=mut>{when_rel_html(r.get('at', ''), datetime.datetime.now())}</td>"
                       f"<td>{_e(r.get('target'))}</td><td title='{_e(key)}'>{_e(nm)}</td><td>{_e(r.get('level'))}"
                       f"</td><td class={cls}>{_e(res)}"
                       f"{means}</td><td>{act}</td></tr>")
        out.append("</table>")
    out.append("</section><section id=mutes><h2>Muted alerts</h2>")
    if not mutes:
        out.append("<p class='mut emptyl'>None. Alerts that are always sent "
                   f"({_e(', '.join(always or sorted(ALWAYS_PUSH)))}) can't be muted.</p></section>")
        return "".join(out)
    out.append("<table><tr><th>alert</th><th>until</th><th>muted on</th><th><span class=sr>Actions</span></th></tr>")
    for k, m in sorted(mutes.items()):
        until = str(m.get("until") or "")[:16].replace("T", " ") or "until unmuted"
        out.append(f"<tr><td><code>{_e(k)}</code></td><td>{_e(until)}</td><td class=mut>"
                   f"{_e(str(m.get('at') or '')[:16].replace('T', ' '))}</td><td>"
                   f"{post_form(MUTE_POST, {'action': 'unmute', 'key': k}, 'Unmute…', 'small')}</td></tr>")
    out.append("</table></section>")
    return "".join(out)


def _size(n):
    n = int(n or 0)
    return f"{n} B" if n < 1000 else f"{n / 1000:.1f} KB" if n < 1000000 else f"{n / 1000000:.1f} MB"


def render_moves_backups(rows, staged=False):
    """the rank-moves.json copies Apply keeps, each with Roll back… (a confirm page; the copy must load)"""
    if not rows:
        return ""
    out = ["<section id=moves-backups><h3>Rank moves copies</h3><p class=mut>Each Apply that copies in a new "
           "<code>rank-moves.json</code> keeps the old one here. Roll back… puts one back after a confirm page that "
           "lists each group whose rank changes. Restore… on <a href='/backups'>Undo an apply</a> puts Radarr/Sonarr back. "
           "This puts the config's rank moves back.</p><table><tr><th>copy</th><th>taken</th><th>size</th><th><span class=sr>Actions</span></th>"
           "</tr>"]
    for r in rows:
        out.append(f"<tr><td><code>{_e(r['name'])}</code></td><td>{_e(str(r.get('at') or '').replace('T', ' '))}"
                   f"</td><td>{_e(_size(r.get('size')))}</td><td>"
                   + ("<button disabled title='Off while Changes holds staged edits'>Roll back…</button>" if staged
                      else post_form(MOVES_ROLLBACK_POST, {'backup': r['name']}, 'Roll back…'))
                   + "</td></tr>")
    out.append("</table></section>")
    return "".join(out)


def render_lists_backups(rows, staged=False, diff=None):
    """1.3.0 (C14-4): the copies of the Keep, Efficient and style lists (overlay.json) Apply keeps, each with a Diff and
    Roll back… (a confirm page, then staged on Changes). diff: {"name", "lists"} of the one compared"""
    if not rows:
        return ""
    off = "<button disabled title='Off while Changes holds a staged change to these lists'>Roll back…</button>"
    out = ["<section id=lists-backups><h3>Copies of the style lists</h3><p class=mut>Each Apply that changes "
           "which titles are in Keep, Efficient or a style of yours keeps the old lists here. Roll back… stages the difference on <a href='/changes'>Changes</a>. Nothing is "
           "put back before you run the plan and Apply.</p><table><tr><th>copy</th><th>taken</th><th>size</th>"
           "<th><span class=sr>Actions</span></th></tr>"]
    name = (diff or {}).get("name")

    def roll(n):
        return off if staged else post_form(LISTS_ROLLBACK_POST, {"backup": n}, "Roll back…")
    for r in rows:
        here = r["name"] == name
        out.append(f"<tr{' class=cur aria-current=true' if here else ''}><td><code>{_e(r['name'])}</code>"
                   + (" <span class='pill p-mut'>open below</span>" if here else "")
                   + f"</td><td>{_e(str(r.get('at') or '').replace('T', ' '))}</td><td>{_e(_size(r.get('size')))}</td><td>"
                   f"<a class=btn href='/settings?tab=general&amp;diff={_e(urllib.parse.quote(r['name']))}#diff'>Diff →</a> "
                   + roll(r["name"]) + "</td></tr>")
    out.append("</table></section>")
    if diff and "lists" in diff:
        rs = diff["lists"]
        out.append(f"<section id=diff><h2>{_e(name)} against the live lists</h2>"
                   + (lists_diff_table(rs[:LISTS_DIFF_ROWS]) + (f"<p class=mut>and {len(rs) - LISTS_DIFF_ROWS:,} more</p>"
                                                                if len(rs) > LISTS_DIFF_ROWS else "") if rs else "<p class=mut>No difference: the live lists match this copy.</p>")
                   + "<div class=dacts><a class=btn href='/settings?tab=general#lists-backups'>Close</a> "
                   + (roll(name) if rs else "") + "</div></section>")
    return "".join(out)


CONFIG_BACKUPS_OPEN = 5             # config backups listed open; older ones fold under "Older backups (N)" (C30)


def config_diff_table(rows, other):
    """Diff's table: a setting a row, its value now and the other one (other: that column's name)"""
    labels = _config_labels()
    return (f"<table><tr><th>setting</th><th>now</th><th>{_e(other)}</th></tr>" + "".join(
        f"<tr><td><span title='{_e(r['key'])}'>{_e(config_key_name(r['key'], labels))}</span></td>"
        f"<td>{_e(_v(r.get('live')))}</td><td>{_e(_v(r.get('backup')))}</td></tr>" for r in rows) + "</table>")


def defaults_diff_html(rows):
    """1.3.0 (X4-3): Config backups → Changed from the defaults → Show: read only, nothing to roll back"""
    return ("<section id=diff><h2>Changed from the defaults</h2><p class=mut>Now is the config in use. Only settings that have a "
            "default are here: addresses, keys, folders, notification targets and your libraries are not.</p>"
            + (config_diff_table(rows, "default") if rows else "<p class=mut>Nothing differs.</p>")
            + "<div class=dacts><a class=btn href='/settings?tab=general#config-backups'>Close</a></div></section>")


def render_config_backups(rows, diff=None, staged=False, moves=(), defaults=None, lists=""):
    """Settings → General → Config backups: the copies the Settings saves kept, each with the save that replaced it
    ("Before a save: Schedule, 2 changes"), a redacted diff of one against the live config in plain names, and
    Roll back… (a confirm page; the backup must pass the same check a save does first). defaults: changed_from_defaults'
    rows, counted in the first line (None: not known). lists: render_lists_backups' own block"""
    if "lists" in (diff or {}):
        diff = None                       # shown under its own table
    show_dfl = defaults is not None and (diff or {}).get("name") == "defaults"
    diff = None if show_dfl else diff
    out = ["<section id=config-backups><h2>Config backups</h2>" + help_list(
        [Html("<b>Diff</b> compares one with the live config, with keys, passwords, tokens, URL paths and host names "
              "hidden."),
         Html("<b>Roll back…</b> puts one back after a confirm page. The older file has to pass the same check a "
              "save does before it is put back, and the current config is backed up before it is replaced."),
         Html("<span title='secrets.json'>Saved keys</span> are never rolled back.")],
        lead=Html(f"Every save from Settings keeps the old <span title='instances.json, kept in state/config-backups'>"
                  f"config file</span> here: the newest {CONFIG_BACKUPS_KEEP}, and the first of each of the last "
                  f"{CONFIG_RUNS_KEEP} groups of saves made close together."))]
    if defaults is not None:
        out.append(f"<p class=cfgdfl>Changed from the defaults: <b>{len(defaults)}</b>"
                   + (" · <a href='/settings?tab=general&amp;diff=defaults#diff'>Show</a>" if defaults else "") + "</p>")
    if staged and (rows or moves):
        out.append("<p class=warn>Roll back… is off while <a href='/changes'>Changes</a> holds staged edits: a roll "
                   "back would leave them made from the old config. Apply or discard them there first.</p>")
    if not rows:
        out.append("<p class='mut emptyl'>None yet: one is kept before every save from Settings.</p>"
                   + render_moves_backups(moves, staged) + lists + "</section>" + (defaults_diff_html(defaults) if show_dfl else ""))
        return "".join(out)
    open_name = (diff or {}).get("name")
    # C30 (1.0.8): what replaced it and when lead; the file name is small under them. The newest few are open, the
    # rest fold under "Older backups (N)" (open when the one being compared is among them)
    head = ("<table class=cfgbk><tr><th>what replaced it</th><th>taken</th><th>size</th>"
            "<th><span class=sr>Actions</span></th></tr>")
    trs = []
    for r in rows:
        q = urllib.parse.quote(r["name"])
        here = r["name"] == open_name
        said = (_e(r["summary"]) if r.get("summary") else
                "<span class=mut>not recorded</span>")
        trs.append(f"<tr{' class=cur aria-current=true' if here else ''}><td>{said}"
                   + (" <span class='pill p-mut'>open below</span>" if here else "")
                   + f"<div class='mut bkname'><code>{_e(r['name'])}</code></div>"
                   + f"</td><td>{when_text(r.get('at'), zone=True) if local_dt(r.get('at')) else _e(str(r.get('at') or '').replace('T', ' '))}"
                   f"</td><td>{_e(_size(r.get('size')))}</td><td><a class=btn href='/settings?tab=general&amp;"
                   f"diff={_e(q)}#diff'>Diff →</a> "
                   + ("<button disabled title='Off while Changes holds staged edits'>Roll back…</button>" if staged
                      else post_form(ROLLBACK_POST, {'backup': r['name']}, 'Roll back…'))
                   + "</td></tr>")
    out.append(head + "".join(trs[:CONFIG_BACKUPS_OPEN]) + "</table>")
    if trs[CONFIG_BACKUPS_OPEN:]:
        older = rows[CONFIG_BACKUPS_OPEN:]
        op = " open" if any(r["name"] == open_name for r in older) else ""
        out.append(f"<details class=hfold id=older-config-backups{op}><summary>Older backups ({len(older)})</summary>"
                   + head + "".join(trs[CONFIG_BACKUPS_OPEN:]) + "</table></details>")
    out.append(render_moves_backups(moves, staged) + lists + "</section>")
    if show_dfl:
        out.append(defaults_diff_html(defaults))
    if diff:
        rs = diff.get("rows") or []
        name = diff.get("name")
        known = {r["name"] for r in rows}
        acts = ("<div class=dacts><a class=btn href='/settings?tab=general#config-backups'>Close</a> "
                + ("" if staged or name not in known else post_form(ROLLBACK_POST, {'backup': name}, 'Roll back…'))
                + "</div>")
        out.append(f"<section id=diff><h2>{_e(name)} against the live config</h2>")
        if not rs:
            out.append("<p class=mut>No difference: the live config matches this backup.</p>")
        else:
            out.append("<p class=mut>Now is the config in use. Backup is what Roll back… would put back. "
                       "[redacted] hides a secret-looking value.</p>" + config_diff_table(rs, "backup"))
        out.append(acts + "</section>")
    return "".join(out)


def start_jobs_warnings(cfg, fleet):
    """Start the jobs' confirm page: what will make every job fail (and alert) the moment they start"""
    out = []
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    if con.get("method") == "local" and not con.get("host"):
        out.append("Warning: the server address isn't set (Settings → General → Connection), so every job fails, and "
                   "alerts, until it is. Set it first.")
    insts = [n for n, i in (cfg.get("instances") or {}).items() if isinstance(i, dict)]
    down = set(str(x) for x in (fleet.get("unreachable") or [])) if isinstance(fleet, dict) else set()
    if insts and down and all(n in down for n in insts):
        out.append("Warning: no library answered the last Apps check (" + ", ".join(sorted(down)[:6]) + "): the "
                   "jobs that read them will fail and alert. Fix the address or key on Apps first.")
    return out


START_JOBS_BANNER = (
    "<section class=warn id=start-jobs><h2>First start: the jobs are quiet</h2><p>Optimizearr created this config "
    "when it first started, so its jobs run but don't alert you yet. Pick the libraries below and name the quality profiles their "
    "titles use, then start the jobs. Every library stays Read only until you make it Managed, and anything that "
    "changes an app keeps its own switch, off.</p><form method=post action='/settings/config'><input type=hidden "
    "name=section value=start_jobs><button class=pri>Start the jobs</button></form></section>")


def sched_tally_html(t):
    """live re-check system-3: Settings → Schedule's total, in Tasks' own numbers ("34 jobs on of 46"), and what the
    folds below hold besides (the upgrade search, a ticked job that waits for an app), so adding up the folds' "N of K"
    and reading Tasks never give two answers"""
    if not isinstance(t, dict) or not t.get("jobs"):
        return ""
    extra = []
    if t.get("sweep") is not None:
        extra.append(f"the upgrade search ({'on' if t['sweep'] else 'off'}, with its own card on Tasks)")
    if t.get("wait"):
        extra.append(f"{plural(t['wait'], 'ticked job')} that {'waits' if t['wait'] == 1 else 'wait'} for an app "
                     "you haven't set up (Tasks counts it as off)" if t["wait"] == 1 else
                     f"{plural(t['wait'], 'ticked job')} that wait for an app you haven't set up (Tasks counts them "
                     "as off)")
    return (f"<p class='mut schtally'><b>{_int(t['on']):,} of "
            f"{plural(t['jobs'], 'job')} on</b>, as <a href='/system/tasks'>Tasks</a> counts them"
            + (". The groups below also count " + " and ".join(extra) if extra else "") + ".</p>")


# Settings → Schedule's folds, in order: the daily checks first, the jobs that change things together, and the ones
# waiting on an app at the end. Every fold starts closed; a link to one job (schedule_url, open=) opens its group
SCHEDULE_WRITERS_GROUP = "Writers: they change things"
SCHEDULE_GROUPS = ("Core checks", SCHEDULE_WRITERS_GROUP, "Library reports", "Media server", "Downloads",
                   "Needs an app first")
SCHEDULE_CORE = ("verify", "drift", "fleet", "audit", "backup", "backup-check", "arr-settings")
REC_PILL = " <span class='pill p-rec'>recommended</span>"
# the jobs a new owner should have on: they only read, and the rest of the page builds on them
SCHEDULE_RECOMMENDED = ("verify", "drift", "fleet", "audit", "backup", "import-check", "groups-report")
SCHEDULE_MEDIA = ("plex-check", "plex-snapshot", "media-check", "media-snapshot", "watch-audit", "sub-audit",
                  "requests-audit", "posters")
# the qBittorrent taggers and the category mover change qBittorrent only once their apply is on (their blurbs say
# "report only until its apply is on"), so they sit with the other download jobs, not under Library reports
SCHEDULE_DOWNLOADS = ("usenet-audit", "torrent-audit", "import-check", "qbit-tag", "qbit-signals", "qbit-category",
                      "blocklist-report", "removal-regret")



# 1.3.0 (I6-7): two jobs that are one thing to an owner, drawn as one entry with two ticks in the second one's fold: {the first
# job: (the second, right after it in JOB_ORDER; the entry's name; how they work together)}. Each keeps its own tick, time and id
_DATES_WORDS = "Two jobs that need each other: the first notes the dates, the second puts them back after an upgrade."
SCHEDULE_PAIRS = {"plex-snapshot": ("plex-addedat", "Keep the original date added in Plex", _DATES_WORDS),
                  "media-snapshot": ("media-addedat", "Keep the original date added in Jellyfin or Emby", _DATES_WORDS),
                  "trash-watch": ("dict-watch", "Other guides", "One job for each guide, so one being down doesn't stop "
                                  "the other. Both only read."),
                  "qbit-tag": ("qbit-signals", "Tag torrents", "Two jobs, each with its own ticks. They only add tags.")}


def schedule_group(n, missing=None):
    """the Schedule fold a job sits in"""
    if missing:
        return "Needs an app first"
    if n in SCHEDULE_WRITERS or n in ("queue-clean", "keep-fixed", "early-fakes"):
        return SCHEDULE_WRITERS_GROUP
    if n in SCHEDULE_CORE:
        return "Core checks"
    if n in SCHEDULE_MEDIA:
        return "Media server"
    if n in SCHEDULE_DOWNLOADS:
        return "Downloads"
    return "Library reports"


def every_hours_words(h):
    """'every 6 hours' / 'every hour' / 'every 15 minutes' (the word, not 'h', in a sentence; under an hour in
    minutes, never "every 0.25 hours": 6.20)"""
    h = float(h)
    if 0 < h < 1:
        return f"every {format(round(h * 60, 1), 'g')} minutes"
    return "every hour" if h == 1 else f"every {format(h, 'g')} hours"


CRON_HELP = ("Cron: five fields, minute hour day-of-month month day-of-week, in this container's time zone. For "
             "example */15 * * * * is every 15 minutes, 30 3 * * 1-5 is 03:30 on weekdays. It replaces the time or "
             "the hours above while it is picked.")


def every_minutes(h):
    """' (15 min)' beside an hours field under one hour, so 0.25 reads as what it means"""
    try:
        h = float(h)
    except (TypeError, ValueError):
        return ""
    return f" <span class=mut>({h * 60:g} min)</span>" if 0 < h < 1 else ""


def _pw_field():
    return ""          # login once: a Settings save shows a confirm page instead of asking again


_CONFIG_FORM_RX = re.compile(r"<form\b[^>]*action='/settings/config'[^>]*>.*?</form>", re.S)
_CONFIG_FORM_OPEN_RX = re.compile(r"<form\b[^>]*action='/settings/config'[^>]*>")


# what each Settings form writes, as config key paths ("*" any one key): the lock rule locks a form only while a staged
# change sets one of them (Service.staged_paths); the save itself checks the exact keys again (save_config)
_FORM_KEY_RX = re.compile(r"<input type=hidden name=(?:'?)(section|block|instance|switch)(?:'?) value=(?:'?)([A-Za-z0-9_.-]+)")


_ROX_ROW_RX = re.compile(r"<input type=hidden name='roxshown~([A-Za-z0-9_.-]{1,101})'")
_GENERAL_ROW_RX = re.compile(r"<input (?:type=hidden )?name='(url_|sp_|spshown~|lgshown~|vkshown~)([A-Za-z0-9_.-]{1,60})'")


# the keys a Libraries row's fields write under instances.<name>. (form_config_paths): a library's name may hold a dot
# (INSTANCE_NAME_RX), so the name is what is left once one of these is taken off the end, never the second dot part
_ROW_PATH_KEYS = (".features.language_guards", ".features.variants", ".score_profiles", ".discovery_url", ".url")


def _row_path_library(p):
    """instances.<name>.<a row key> -> name (radarr.4k for instances.radarr.4k.url)"""
    rest = p[len("instances."):]
    return next((rest[:-len(k)] for k in _ROW_PATH_KEYS if rest.endswith(k)), rest.split(".")[0])


def _lock_library_rows(form, libs, why):
    """the Libraries form with only these libraries' fields off (address, profiles, language guards); their
    Mode select stays (Managed is staged anyway, and Read only takes a staged pick out as it saves), and every other
    row saves as usual"""
    for n in sorted(libs):
        rx = re.compile(r"<input (?=[^>]*\bname='(?:url_|sp_|spk~|spshown~|lg~|lgshown~|vk~|vkshown~)" + re.escape(n)
                        + r"(?:~\d{1,2})?')(?![^>]*\bdisabled)")
        form = rx.sub(f"<input disabled title='{_e(why)}' ", form)
    return form.replace("<div class=saverow>", "<div class=saverow><span class='mut why'>Some fields are off: "
                        "Changes holds a staged edit of " + _e(", ".join(sorted(libs))) + " (see above)</span> ", 1)


def form_config_paths(form):
    """a Settings form's HTML -> the config paths its save may change"""
    got = dict(_FORM_KEY_RX.findall(form))
    sec, blk = got.get("section", ""), got.get("block", "")
    if sec == "schedule":
        return ["service.jobs", "sweep.quiet_hours", "sweep.batch", "sweep.pause", "sweep.max_searches_per_day",
                "sweep.extra_searches_per_day", "sweep.max_gb_per_week",
                "sweep.skip_file_only", "sweep.wait_while_watching", "sweep.library_priority", *(f"sweep.{k}" for k in arrtool.SWEEP_HOLDS.values())]
    if sec in ("sweep_on", "job_on"):
        return ["service.jobs"]
    if sec == "quarantine_on":
        return ["quarantine.enabled"]
    if sec == "report_only":
        return ["report_only"]
    if sec == "ignored_downloads":
        return ["ignored_downloads"]
    if sec == "writer_switch":
        sw = got.get("switch", "")
        return [sw] if sw in PAGE_SWITCHES else ["qbit"] if sw == QBIT_SERVER_SWITCH else ["*"]
    if sec.startswith("notify"):
        return ["notify"]
    if sec in INTEGRATION_SECTIONS + ("rules",):
        return [blk] if blk else ["*"]
    if sec == "general":
        # each library row's own keys, from the fields on the form (a staged edit of one library's mode no
        # longer matches every row's address through "instances.*")
        libs = []
        for kind, n in _GENERAL_ROW_RX.findall(form):
            libs += {"url_": [f"instances.{n}.url", f"instances.{n}.discovery_url"],
                     "sp_": [f"instances.{n}.score_profiles"], "spshown~": [f"instances.{n}.score_profiles"],
                     "lgshown~": [f"instances.{n}.features.language_guards"],
                     "vkshown~": [f"instances.{n}.features.variants"]}[kind]
        return ["service.allowed_hosts", "service.ui_theme", "service.update_check", "connection.host",
                "_seeded_by"] + list(dict.fromkeys(libs))
    if sec == "connection":
        return ["connection"]
    if sec == "storage_folders":
        return ["storage"]
    if sec in ("mover_pause", "space_pause", "category_moves"):
        return [f"qbit_writes.{sec}"]
    if sec == "cloudflare":
        return ["cloudflare"]
    if sec == "host_guards":
        return [f"connection.{r[0]}" for r in HOST_GUARD_ROWS.values()] + ["sweep.skip_guards"]
    if sec == "instance_remove":
        return [f"instances.{got.get('instance') or '*'}"]
    if sec in ("instance_add", "instance_add_many"):
        return []                       # a new library: nothing staged can name it yet
    if sec == "start_jobs":
        return ["_seeded_by"]
    if sec == "library_language":
        return ["import_check.library_language"]
    if sec == "ro_exceptions":
        return [f"instances.{n}.rename" for n in _ROX_ROW_RX.findall(form)] + \
            [".".join(p) for p in _RO_LIST_PATH.values()]
    if sec == "ls_delete":
        return ["leaving_soon.delete"]
    if sec == "ls_libraries":
        return ["leaving_soon.libraries"] + [f"{k}.sections" for k in arrtool.LS_SERVERS]
    return ["*"]


def card_save_key(f, tab):
    """C5 (1.0.8): one Settings card's save form, as a key the save and the page agree on: the tab, the form's
    section and the block, switch or library it is for (fixed names from the form's hidden fields)"""
    f = f if isinstance(f, dict) else {}
    return f"{tab}:{f.get('section') or ''}:{f.get('block') or f.get('switch') or f.get('instance') or ''}"


def saved_at_words(at, now=None):
    """"Saved at 14:05" today, "Saved 3 Dec, 14:05" on another day, from an ISO time; "" when unreadable"""
    t = local_dt(at)
    if not t:
        return ""
    now = now or datetime.datetime.now()
    return f"Saved at {t:%H:%M}" if t.date() == now.date() else f"Saved {t.day} {t:%b}, {t:%H:%M}"


CARD_ONLY_WORDS = "Saves this card only"
# C24 (1.0.8): the gray lines every 4K row of Settings → Libraries repeated, said once over the table instead
FOURK_ROW_NOTES = (WIZ_4K_NO_MANAGED, "Styles (Keep, Efficient): none on a 4K library.")
SCHED_OFF_NAMES = 4                 # jobs a Schedule group's summary names as off before "and N more" (C18)
WIDTH_SET_WORDS = "Page width set, for this browser only. Nothing else on the General card changed."
# the saves whose answer names the one card that went in (the card forms of a tab with several Save buttons)
CARD_ONLY_SECTIONS = ("general", "schedule", "notify", "connection", "storage_folders", "host_guards", "ro_exceptions", "library_language",
                      "ignored_downloads", "mover_pause", "space_pause", "category_moves")


def card_save_marks(html_, tab, saved=None, now=None):
    """C5 (1.0.8): every card's own form posts only its own fields, so one card's Save never writes, or clears, what
    another card holds; but a page with several Save buttons reads as one form. Where a tab has two or more save rows,
    each says "Saves this card only"; the card saved last says when ("Saved at 14:05"), so after a save it is plain
    which card's edits went in. With script on, a card with a changed field says "Not saved yet" there (1.3.0,
    quick-forms.mjs markUnsaved)"""
    saved = saved if isinstance(saved, dict) else {}
    forms = [m for m in _CONFIG_FORM_RX.finditer(html_) if "<div class=saverow>" in m.group(0)]
    many = len(forms) > 1

    def mark(m):
        form = m.group(0)
        if "<div class=saverow>" not in form:
            return form
        got = dict(_FORM_KEY_RX.findall(form))
        if got.get("section") == "general" and "name=tab value=libraries" in form:
            key = card_save_key(got, "libraries")
        else:
            key = card_save_key(got, tab)
        at = saved_at_words(saved.get(key), now)
        bits = (f"<span class='ok cardsaved' role=status>{_e(at)}</span>" if at else "") + \
            (f"<span class='mut cardonly'>{CARD_ONLY_WORDS}</span>" if many else "")
        return form.replace("<div class=saverow>", f"<div class=saverow>{bits}", 1) if bits else form
    return _CONFIG_FORM_RX.sub(mark, html_) if forms else html_


def render_config_tab(tab, v, auth):
    """one Settings tab. While Changes holds staged edits, a form whose save would set what a staged change sets is
    shown off, with the reason and the way to clear it; every other form saves as usual."""
    html_ = card_save_marks(_render_config_tab(tab, v, auth), tab, v.get("card_saved"))
    if v.get("cfg_stamp"):
        # every config form says which config and staged edits it was drawn from (save refuses a stale one)
        html_ = _CONFIG_FORM_OPEN_RX.sub(lambda m: m.group(0) + "<input type=hidden name=cfg_stamp value='"
                                         + _e(v["cfg_stamp"]) + "'>", html_)
    if not (auth and v.get("staged")):
        return html_
    why = "Off while Changes holds a staged edit of the same setting: apply or discard it first"
    staged = v.get("staged_paths", ["*"])     # not worked out: every form locks (fail closed)
    locked = []                               # 3.F10: what is off, named in the banner

    def lock(m):
        paths = form_config_paths(m.group(0))
        if not paths_clash(paths, staged):
            return m.group(0)
        got = dict(_FORM_KEY_RX.findall(m.group(0)))
        if got.get("section") == "general" and \
                not paths_clash([p for p in paths if not p.startswith("instances.")], staged):
            libs = {_row_path_library(p) for p in paths if p.startswith("instances.") and paths_clash([p], staged)}
            locked.extend(sorted(f"{x}'s fields" for x in libs if x))
            return _lock_library_rows(m.group(0), libs, why)
        locked.append(locked_form_name(got, tab))
        f = re.sub(r"<button(?![^>]*\bdisabled)", f"<button disabled title='{_e(why)}'", m.group(0))
        # every field off too (not only Save), so nothing is typed into a form that can't be saved; the reason is
        # words on the page, not only a tooltip touch screens never show
        f = re.sub(r"^(<form\b[^>]*>)", r"\1<fieldset disabled class=locked>", f, count=1)
        f = f[:-len("</form>")] + "</fieldset></form>"
        off = "<span class='mut why'>Off: Changes holds a staged edit of the same setting (see above)</span>"
        if "<div class=saverow>" in f:
            return f.replace("<div class=saverow>", f"<div class=saverow>{off} ", 1)
        # 3.F10: a form with no save row (a card's Save…, a Remove…) gets the same visible words beside its button
        return f[:-len("</fieldset></form>")] + f" {off}</fieldset></form>"
    out = _CONFIG_FORM_RX.sub(lock, html_)
    if any(x.startswith("Remove ") for x in locked):
        # 3.F10: a locked Remove… sits in a fold: open it, so its "Off: …" words are in view
        out = out.replace("<details class=hfold><summary>Remove a library", "<details class=hfold open><summary>"
                          "Remove a library", 1)
    names = list(dict.fromkeys(x for x in locked if x))
    if names:                                   # nothing named: the banner keeps its plain words, no "()"
        out = out.replace("The forms marked “Off” below set what", "The forms marked “Off” below (" + _e(
            ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")) + ") set what", 1)
    if "<fieldset disabled class=locked>" not in out:            # nothing here overlaps: the banner's lock words go
        out = re.sub(r"<section class=warn id=staged-save>.*?</section>", staged_note_html(tab, v.get("staged_n")),
                     out, count=1, flags=re.S)
    return out


def locked_form_name(got, tab=""):
    """a Settings form a staged edit locks, named for the banner (3.F10): its card's title, the library a Remove…
    is for, or the section's own name (the Libraries tab's "general" form is its library types, not the General
    tab)"""
    sec, blk = got.get("section", ""), got.get("block", "")
    if sec == "general" and tab == "libraries":
        return "Library types"
    if blk in INTEGRATION_EDITORS:
        return INTEGRATION_EDITORS[blk][0] + (" (Remove…)" if sec == "integration_remove" else "")
    if sec == "instance_remove" and got.get("instance"):
        return f"Remove {got['instance']}"
    if sec == "writer_switch" and got.get("switch") in PAGE_SWITCHES:
        return PAGE_SWITCHES[got["switch"]][1]
    if sec == "writer_switch" and switch_spec(got) is not None:
        return switch_spec(got)[1]
    return {"schedule": "the schedule", "notify": "When and how", "general": "General", "connection": "Connection",
            "storage_folders": "Folders", "mover_pause": "Mover pause", "space_pause": "Space pause",
            "category_moves": "Category moves", "cloudflare": "Cloudflare cache", "host_guards": "Safety checks", "quarantine_on": "Quarantine",
            "report_only": "Pause all changes", "ignored_downloads": "Ignored downloads",
            "ls_libraries": "Leaving Soon's libraries", "start_jobs": "Start the jobs",
            "ro_exceptions": "Read only libraries' exceptions", "library_language": "Your language",
            "sweep_on": "the upgrade search", "job_on": "Turn on and run now", "notify_add": "Add a target",
            "notify_remove": "Remove a target", "instance_add": "Add a library"}.get(sec, "")


def staged_note_html(tab, n=None):
    """Settings while Changes holds staged edits that no form on this tab touches: saving here goes ahead (said in a
    short line, only on the tabs whose saves go into the same config file as those edits)"""
    if tab in ("notifications",):
        return ""
    k = _int(n)
    # review 7 (15): "staged", the word Status and Organize use for the same changes
    what = plural(k, "staged change") if k else "staged changes"
    return (f"<section class=note id=staged-save><p>You have {what} on <a href='/changes'>Changes</a>. Saving here is "
            "fine.</p><p>Your staged changes stay as they are. If a plan was made before, Apply asks you to plan again."
            "</p></section>")


def _render_config_tab(tab, v, auth):
    if not auth:
        return ("<section class=warn><h2>Set a password first</h2><p>These settings are saved only on a page that "
                "has a login. Set one on <a href='/settings?tab=login'>Settings → Login</a>.</p></section>")
    out = []
    if v.get("staged"):
        # one next action: Review on Changes (Discard stays on Changes, not as the loudest button here)
        out.append("<section class=warn id=staged-save><p><b>Some saves here are off for now.</b> The forms marked "
                   "“Off” below set what an edit waiting on Changes sets, and one save would overwrite the other. "
                   "Apply or discard that edit on Changes. Those Save buttons come back on by themselves. The other "
                   "forms save as usual.</p><p class=btnrow><a class=btn href='/changes'>Review on Changes →</a>"
                   "</p></section>")
    # how a save works (the config file, its backup, used at once) is said once, in the page's intro
    note = ""
    if tab == "integrations":
        out.append(render_integration_forms(v))
        out.append(render_cloudflare_card(v))   # 1.0.7: shown with a solver found, or the cache on
        return "".join(out)
    if tab == "rules":
        # live review (system-21): every section of the tab in one row of chips, as General has
        out.append(section_index([("#int-queue_clean", "Queue cleaning", None, False, False),
                                  ("#int-leaving_soon", "Leaving Soon", None, False, False),
                                  ("#int-quarantine", "Files and checks", None, False, False),
                                  ("#int-keep_fixed", "Keep it fixed", None, False, False),
                                  ("#int-torrent_jobs", "Torrent jobs", None, False, False),
                                  ("#ignored-downloads", "Ignored downloads", None, False, False)]))
        out.append(render_integration_forms(v, rules=True))
        out.append(render_torrent_jobs(v))      # 1.0.7: mover pause and the torrent jobs' switches
        out.append(render_ignored_downloads(v))
        return "".join(out)
    if tab == "schedule":
        # C28 (1.0.8): the words Help explains link to it (dotted, not blue)
        # live review (system-22): the one place these rules are said (the tab's lead is one line)
        note = (f"<p class=mut>Turning on a job under {gloss_link('Writers', 'writers')}, or a tick marked <span "
                "class='pill p-warn'>changes things</span> (Queue cleaning, the torrent jobs under Downloads), asks "
                "first on a red confirm page. Turning one off doesn't. Checks that only read report "
                + gloss_link("findings", "findings") + ".</p>")
        jobs = v.get("jobs") or {}
        days = "".join(f"<option value={d}>{d.title()}</option>" for d in WEEKDAYS)
        rows = {}
        configured = set(v["blocks"]) if isinstance(v.get("blocks"), dict) else None
        # 6.F3: a refused save comes back with what was typed (schedule_typed_values) and the field it was about
        typed = (v.get("typed") or {}).get("schedule")
        typed = typed if isinstance(typed, dict) else None
        ferr_job = typed.get("_job") if typed else None
        setup = v.get("writer_setup") if isinstance(v.get("writer_setup"), dict) else {}
        runs = v.get("job_runs") if isinstance(v.get("job_runs"), dict) else {}
        rec_off = {}                               # 5.F2: group -> recommended jobs that are off
        offs = {}                                  # C18 (1.0.8): group -> every job in it that is off
        tally = {"jobs": 0, "on": 0, "wait": 0, "sweep": None}       # sched_tally_html: Tasks' own counts

        def tv(key, saved):
            """a field's value: what was typed (a refused save) or the saved one"""
            return str(typed.get(key, "")) if typed else saved

        def was(key, saved):
            """the saved value of a field redrawn as typed: the page script puts it back when another button is picked"""
            return f" data-saved='{_e(saved)}'" if typed and tv(key, saved) != str(saved) else ""
        sweep_on = (jobs.get("sweep") or {}).get("enabled") is True
        for n in ["sweep"] + [j for j in JOB_ORDER if j in jobs]:
            spec = jobs.get(n) or {}
            by_sweep = n == "repair-imports" and sweep_on           # 1.1.3 (CHG-6): as Service.job_spec has it
            on = spec.get("enabled") is True if n == "sweep" else spec.get("enabled") is not False
            ticked = (f"en_{n}" in typed) if typed else on
            ferr = (f"<div class='bad errbox ferr' role=alert>{_e(typed.get('_err'))}</div>"
                    if typed and ferr_job == n and typed.get("_err") else "")
            # H9 (1.0.6): the upgrade search's pace and fix-search fields go in a row of their own across the table
            # (pace_row below), not squeezed into the narrow When column
            cell = ("<span class=mut>continuous</span>" if n != "sweep" else
                    "<span class=mut>continuous, paced: <a href='#job-sweep-pace'>pace below ↓</a></span>")
            pace_row = ("" if n != "sweep" else
                        f"<tr id='job-sweep-pace' class=pacerow><td colspan=2>{sweep_pace_cell(v.get('sweep'), typed, v.get('lanes'), v.get('sweep_libs'), v.get('hold_strays'), v.get('sweep_round'))}"
                        f"{ferr}</td></tr>")
            if n != "sweep":
                every = "every_hours" in spec
                chosen = sched_when_words(spec)
                # 1.3.0 (X4-2): its own time, beside one of the owner's
                usual = sched_when_words(DEFAULTS["jobs"].get(n) or {})
                usual = f"<div class=mut>default: {_e(usual)}</div>" if n in DEFAULTS["jobs"] and usual != chosen else ""
                crons = str(spec.get("cron") or "")
                wd = str(spec.get("weekday") or "")[:3].lower()
                kind_t = tv(f"kind_{n}", "cron" if crons else "every" if every else "at")
                kind_every = kind_t == "every"
                wd_t = tv(f"wd_{n}", wd)
                # 1.0.7: under an hour in minutes (stored as hours, as before: 30 minutes is every_hours 0.5)
                unit_s, every_s = every_drawn(spec)
                unit_t, every_t = tv(f"unit_{n}", unit_s), tv(f"every_{n}", every_s)
                cron_t = tv(f"cron_{n}", crons)
                lbl = _e(job_label(n)[0])
                # 6.F11: one clock style: a 24-hour HH:MM text field (a time field shows "04:00 AM" in some
                # browsers, beside the 24-hour summaries); the save checks it as before (_HHMM)
                # K21: a fold, not a button that asks first: "Change" (no ellipsis), the whole summary one link
                cell = (f"<details class=when{' open' if ferr or v_open_job() == n else ''}><summary>{_e(chosen)} · "
                        "Change</summary>"
                        f"<label><input type=radio name='kind_{n}' value=at{' checked' if kind_t == 'at' else ''}> at "
                        f"<input name='at_{n}' value='{_e(tv(f'at_{n}', spec.get('at') or '04:00'))}' size=5 "
                        "maxlength=5 class='w5 hhmm' inputmode=numeric pattern='" + HHMM_TYPED + "' "
                        f"placeholder='HH:MM' title='24-hour clock, for example 0330 or 03:30' aria-label='{lbl}: time of day'"
                        f"{was(f'at_{n}', spec.get('at') or '04:00')}> "
                        f"<select name='wd_{n}' aria-label='{lbl}: day of the week'{was(f'wd_{n}', wd)}><option value=''>every day</option>" +
                        days.replace(f"value={_e(wd_t)}>", f"value={_e(wd_t)} selected>") + "</select></label>"
                        f"<label><input type=radio name='kind_{n}' value=every{' checked' if kind_every else ''}> "
                        f"time between runs <input type=number name='every_{n}' min=0.25 step=any class=w5 "
                        f"value='{_e(every_t)}' aria-label='{lbl}: how long between runs'{was(f'every_{n}', every_s)}> "
                        f"<select name='unit_{n}' aria-label='{lbl}: hours or minutes'{was(f'unit_{n}', unit_s)}>"
                        + "".join(f"<option value={u_}{' selected' if u_ == unit_t else ''}>{u_}</option>"
                                  for u_ in ("hours", "minutes")) + "</select></label>"
                        f"<label><input type=radio name='kind_{n}' value=cron{' checked' if kind_t == 'cron' else ''}"
                        f"> cron <input name='cron_{n}' value='{_e(cron_t)}' size=14 maxlength=80 class=cron "
                        f"spellcheck=false autocomplete=off aria-label='{lbl}: cron line'{was(f'cron_{n}', crons)}>"
                        "</label>" + field_help(CRON_HELP, block=True)
                        + job_limit_field(n, spec, typed) + ferr + "</details>" + usual)
            extra = ""
            if n == "queue-clean":
                qc_t = ("qc_apply" in typed) if typed else bool(spec.get("apply"))
                extra = (f"<label><input type=checkbox class=sw name=qc_apply{' checked' if qc_t else ''}> "
                         # SCH-pill: the pill inside the label, kept whole after its words, never alone on a line
                         "let it remove what it flags <span class=nw><span class='pill p-warn'>changes things</span>"
                         "</span></label>"
                         # 1.0.7: the long words behind a "?" beside the tick (field_help)
                         + field_help(Html(QC_APPLY_WORDS), block=True))
            elif n in APPLY_TICK:
                # the job's own write switch (service.jobs.<job>.apply): off, it only reports
                ap_t = (f"ap_{n}" in typed) if typed else spec.get("apply") is True
                extra = (f"<input type=hidden name='apshown_{n}' value=1><label><input type=checkbox class=sw name='ap_{n}'"
                         f"{' checked' if ap_t else ''}> {_e(APPLY_TICK[n][0])} <span class=nw><span class='pill "
                         f"p-warn'>changes things</span></span></label>"
                         + field_help(Html(marked_html(APPLY_TICK[n][1])
                                           + (" " + marked_html(APPLY_TICK_NEEDS[n]) if n in APPLY_TICK_NEEDS and
                                              not (n in WRITER_SETUP_GUIDE and not setup.get(n)) else "")),
                                      block=True))
            elif n == "posters":
                extra = posters_night_cell(spec, typed)
            elif n == "sweep":
                rep_on = sweep_repairs_on({"sweep": v.get("sweep")})
                extra = (field_help(SWEEP_REPAIRS_WORDS if rep_on else SWEEP_REPAIRS_OFF_WORDS, block=True)
                         + sweep_repairs_fold(rep_on))
            elif n == "repair-imports" and sweep_repairs_on({"sweep": v.get("sweep")}):
                extra = f"<div class=mut>{_e(REPAIR_IMPORTS_SWEEP_WORDS)}</div>"
            elif n == "leaving-soon" and (v.get("rules_on") or {}).get("leaving_soon") == "off":
                # its switch is in the config file, not here: the link goes to the steps, not round in a circle
                extra = ("<div class=mut>It also needs Leaving Soon itself turned on (Turn Leaving Soon on…): the "
                         "steps are on <a href='/leaving-soon#ls-steps'>Leaving Soon</a>. Until then it changes nothing."
                         "</div>")
            elif n in PAUSE_JOB_NEEDS and setup.get(n):
                extra = (f"<div class=mut>{_e(PAUSE_JOB_SET_UP)}</div><details class=hfold><summary>Config file "
                         f"keys</summary><p class=mut><code>{_e(PAUSE_JOB_KEYS[n])}</code></p></details>")
            if by_sweep:
                extra += f"<div class=mut>{_e(REPAIR_IMPORTS_WAITS_WORDS)}</div>"
            if n == "repair-imports":
                # 7.11: the libraries it renames files in, by name (the ones that aren't read only)
                libs = [x for x, m in sorted((v.get("modes") or {}).items())
                        if isinstance(m, dict) and m.get("mode") in ("tiered", "ladder", "addon")]
                if libs:
                    extra += f"<div class=mut>Renames files in: {_e(', '.join(libs))}.</div>"
            missing = job_missing_app(n, configured)
            unset = n in WRITER_SETUP_GUIDE and not setup.get(n) and not missing
            if unset:
                # 3.5: its config block isn't finished: gray, says it does nothing, the guide one click away; the
                # keys stay in their fold
                extra += (writer_not_set_up_html(n, (v.get("writer_parts") or {}).get(n)) + "<details class=hfold><summary>Config file keys</summary><p "
                          f"class=mut><code>{_e(PAUSE_JOB_KEYS[n])}</code></p></details>")
            locked = n == "sweep" and not on and not v.get("verify_ok", True)
            # the Writers group's heading says it for its rows; a writer elsewhere (Needs an app first) keeps the pill
            wpill = (" <span class='pill p-warn'>changes things</span>" if n in SCHEDULE_WRITERS and
                     schedule_group(n, job_missing_app(n, configured)) != SCHEDULE_WRITERS_GROUP else "")
            if locked:
                extra += (f"<div class=mut>{_e(SWEEP_GATE_WORDS[0].upper() + SWEEP_GATE_WORDS[1:])}: "
                          "<a href='/setup'>Setup</a> shows the steps.</div>")
            if missing:
                anyof = JOB_NEEDS.get(n) if len(JOB_NEEDS.get(n) or ()) > 1 else False
                if on:
                    # 2.6: ticked for an app the owner may not use: gray words, not an amber warning
                    extra += (f"<div class=mut>Not running: only needed if you use {_e(need_app_title(missing, anyof))}"
                              f". <a href='/settings?tab=integrations&amp;open={_e(missing)}#int-{_e(missing)}'>Set it "
                              "up →</a></div>")
                else:
                    extra += f"<div>{needs_app_html(missing, anyof)}</div>"
                if n in WRITER_SETUP_GUIDE and not setup.get(n):
                    # 3.5: the client is only the first step; its config block needs finishing too
                    extra += ("<div class='mut wsetup'>Then finish its config block: <a href='"
                              f"{_e(DL_CLIENTS_GUIDE_URL)}#{_e(WRITER_SETUP_GUIDE[n][1])}' target=_blank "
                              "rel=noopener>How to set it up ↗</a></div>")
            if n != "sweep" and n in runs:
                la_ = v.get("log_anchors") if isinstance(v.get("log_anchors"), dict) else None
                extra += schedule_run_line(n, runs[n], on, v.get("now"), shown=la_.get(n) if la_ is not None else None)
            grp = own_grp = schedule_group(n, missing)
            pair = SCHEDULE_PAIRS.get(n) if (SCHEDULE_PAIRS.get(n) or ("",))[0] in jobs else None
            if pair:
                grp = schedule_group(pair[0], job_missing_app(pair[0], configured))
            pcls = (" class=pair1" if pair else
                    " class=pair2" if any(p[0] == n and k_ in jobs for k_, p in SCHEDULE_PAIRS.items()) else "")
            phead = f"<div class=pairhd>{_e(pair[1])}</div><div class='mut pairw'>{_e(pair[2])}</div>" if pair else ""
            if n in SCHEDULE_RECOMMENDED and not on and not missing:
                rec_off.setdefault(grp, []).append(n)
            line = job_label(n)[1] if n in JOB_BLURB else JOB_NOTES.get(n, "")
            line_h = marked_html(JOB_WORDS[n]) if n in JOB_WORDS else _e(line)
            # its fields stay in the form (Save reads every job's), so a save changes nothing about it
            unlisted = n == "mover-pause" and not ticked and rows.get(grp) and mover_job_hidden(
                v.get("method") == "static", on, (runs.get(n) or {}).get("last"),
                (v.get("qbit_writes") or {}).get("mover_pause") if isinstance(v.get("qbit_writes"), dict) else None)
            rows.setdefault(grp, []).append(
                f"<tr id='job-{_e(n)}'{' hidden' if unlisted else ''}{pcls}><td>{phead}<label><input type=checkbox class=sw name='en_{n}'{' checked' if ticked else ''}"
                f"{' disabled' if locked else ''}> "
                f"<b title='job id: {_e(n)}'>{_e(job_label(n)[0])}</b></label>{wpill}"
                f"{REC_PILL if n in SCHEDULE_RECOMMENDED else ''}<div class=mut title='Config file: service.jobs.{_e(n)}'>"
                f"{line_h}{schedule_results_link(n, line_h)}"
                f"</div>{extra}</td>"
                "<td class=when>"
                f"{cell}</td></tr>{pace_row}")
            if unlisted:
                rows[grp][-2:] = ["".join(rows[grp][-2:])]      # one row to the counts, which leave it out
                continue
            on = on and not by_sweep                # from here on only counts: what runs by itself
            rows[grp + "#on"] = rows.get(grp + "#on", 0) + bool(on)
            if not on:
                offs.setdefault(grp, []).append(n)       # C18 (1.0.8): named in the group's summary line
            # Run these now (1.0.7): the fold's read-only checks that are on, not queued or running already
            rv_ = runs.get(n) or {}
            ra_now = bool(on and not missing and recheck_ok_job(n) and not rv_.get("queued") and not rv_.get("running"))
            rows[own_grp + "#ra"] = rows.get(own_grp + "#ra", 0) + ra_now
            if ra_now and own_grp != grp:                   # Run these now of its own fold still runs it: named there
                rows.setdefault(own_grp + "#raelse", []).append(f"{job_label(n)[0]} ({grp.split(':')[0]})")
            if on and not missing and not (recheck_ok_job(n) and not rv_.get("queued") and not rv_.get("running")):
                # live review 2026-12-21 (system-3): an on job Run these now leaves out is named beside its count
                rows.setdefault(grp + "#raout", []).append(
                    (n, "already queued or running" if rv_.get("queued") or rv_.get("running") else
                     "not a check: it runs on its schedule or from Tasks"))
            rows[grp + "#wait"] = rows.get(grp + "#wait", 0) + bool(on and missing)
            if n == "sweep":
                tally["sweep"] = bool(on)
            else:
                tally["jobs"] += 1
                tally["on"] += bool(on and not missing)
                tally["wait"] += bool(on and missing)
            # 1.35: a writer that is on but only reports (its remove or write tick off) changes nothing; 3.5: nor
            # does one whose config block isn't set up
            rows[grp + "#writes"] = rows.get(grp + "#writes", 0) + bool(
                on and not missing and not unset and own_grp == grp and
                not ((n == "queue-clean" or n in APPLY_TICK) and spec.get("apply") is not True))
        folds, ra_forms = [], []
        want = v_open_job()
        if typed and schedule_job_known(ferr_job):
            want = ferr_job                        # 6.F3: the refused field's group opens
        for grp in SCHEDULE_GROUPS:
            if not rows.get(grp):
                continue
            k, on_n = len(rows[grp]), rows.get(grp + "#on", 0)
            wait_n = rows.get(grp + "#wait", 0)
            rec = [x for x in SCHEDULE_RECOMMENDED if f"id='job-{x}'" in "".join(rows[grp])]
            # every group folded, its state in the summary: a job ticked for an app that isn't set up waits, it
            # doesn't run
            if grp == "Needs an app first":
                # 1.F22: every job in it is counted, ticked or not, as the other folds count theirs
                # 2.6: the rows say 'Not running', so the summary does too
                state = (f"{on_n} of {k} {'job is' if on_n == 1 else 'jobs are'} ticked but {'waits' if on_n == 1 else 'wait'} for an app you haven't set up" if on_n else
                         f"0 of {k} ticked. Each needs an app first")
            elif grp == SCHEDULE_WRITERS_GROUP:
                # SCH-writers: the other groups' "N of K on", then how many of those can change an app now (an
                # on writer whose remove/write tick is off only lists)
                state = f"{on_n} of {k} on · {rows.get(grp + '#writes', 0)} can change your apps"
            else:
                state = (f"{on_n - wait_n} running, {wait_n} not running (app not set up)" if wait_n
                         else f"{on_n} of {k} on")
            off = rec_off.get(grp) or []
            # C18 (1.0.8): which jobs are off, by name, without opening the fold (a recommended one as before)
            others = [x for x in offs.get(grp) or [] if x not in off] if grp != "Needs an app first" else []
            o_names = [job_label(x)[0] for x in others[:SCHED_OFF_NAMES]] + (
                [f"{len(others) - SCHED_OFF_NAMES} more"] if len(others) > SCHED_OFF_NAMES else [])
            if off:
                # 5.F2: a recommended job that is off is named, and its fold opens
                state += (f" · {plural(len(off), 'recommended job')} off: "
                          + ", ".join(job_label(x)[0] for x in off))
                if o_names:
                    state += " · also off: " + ", ".join(o_names)
            else:
                if rec:
                    # live review (system-22): the recommended ones' state, not just how many there are
                    state += (" · its recommended job is on" if len(rec) == 1 else
                              f" · all {len(rec)} recommended jobs are on")
                if o_names:
                    state += " · off: " + ", ".join(o_names)
            # the one group a link asked for (?open=<job>, checked against the jobs) opens; without such a link, a
            # group with a recommended job off opens (5.F2)
            opened = " open" if (f"<tr id='job-{_e(want)}'" in "".join(rows[grp]) if want else off) else ""
            ra_n = rows.get(grp + "#ra", 0) if grp in SCHEDULE_GROUPS[:-1] else 0
            # its button submits a form of its own after the Save form (forms can't nest): no JavaScript
            ra_out = rows.get(grp + "#raout") or []
            out_w = (". Left out: " + " · ".join(f"{job_label(x)[0]} ({w})" for x, w in ra_out[:4])
                     + (f" and {len(ra_out) - 4} more" if len(ra_out) > 4 else "")) if ra_out else ""
            ra = (f"<div class='btnrow runall'><button class=small form='ra-{SCHEDULE_GROUPS.index(grp)}'>Run these "
                  f"now ({ra_n})</button> <span class=mut>the checks in this group that are on and only read"
                  + _e("".join(f", and {x}" for x in rows.get(grp + "#raelse") or [])) + f". Nothing "
                  f"here changes anything{_e(out_w)}</span></div>") if ra_n else ""
            if ra:
                ra_forms.append(f"<form id='ra-{SCHEDULE_GROUPS.index(grp)}' class=inline method=post "
                                f"action='/jobs/run'><input type=hidden name=job value='{RUN_ALL_FOLD}"
                                f"{SCHEDULE_GROUPS.index(grp)}'><input type=hidden name=back "
                                "value='/settings?tab=schedule'></form>")
            # review 6 (F1-5): the group's jobs on (ticked and able to run) and its jobs, for tools/numbers_table.py
            run_n = 0 if grp == "Needs an app first" else on_n - wait_n
            folds.append(f"<details class=sched{opened}><summary><b>{_e(grp)}</b> <span class='mut scnt'"
                         f"{data_counts(on=run_n, jobs=k)}>"
                         f"{_e(state)}</span></summary>{ra}<table><tr><th>Job</th><th>When</th></tr>"
                         + "".join(rows[grp]) + "</table></details>")
        # M30 (1.0.6): the page run by the clock says a UTC clock as Notifications does, the amber card with its
        # steps above the schedule, not a gray line inside it
        # L10b (1.0.6): the tab's one card stays a plain card (class=solo: auto_fold leaves it alone)
        out.append(zone_card(folded=True) + "<section class=solo id=schedule-card><h2>Schedule</h2>" + note
                   + "<form method=post action='/settings/config'>"
                   "<input type=hidden name=section value=schedule>"
                   + (f"<input type=hidden name=sched_seen value='{_e(v['sched_seen'])}'>"
                      if SCHEDULE_SEEN_RX.match(str(v.get("sched_seen") or "")) else "") + sched_tally_html(tally)
                   + "".join(folds) +
                   _pw_field() + "<div class=saverow><button>Save schedule…</button></div></form>"
                   + "".join(ra_forms) + "</section>")
    elif tab == "notifications":
        nt = v.get("notify") or {}
        # 1.0.7: blank, it is filled in with the address this page was opened at (saved only by Save…)
        origin = v.get("page_origin") if not nt.get("base_url") else None
        when_sec = ("<section id=when-how><h2>When and how</h2>" + note + "<form method=post action='/settings/config'>"
                   "<input type=hidden name=section value=notify>"
                   f"<label>Status page address, for links in notifications <input name=base_url size=36 "
                   f"value='{_e(nt.get('base_url') or origin or '')}'>"
                   + ("<span class=fhelp>e.g. http://192.168.1.10:8484</span>" if nt.get("base_url") else
                      "<span class=fhelp>Filled in with the address you opened this page at: press Save… to keep "
                      "it, so notifications link back here.</span>" if origin else
                      "<span class=fhelp>e.g. http://192.168.1.10:8484. Blank: notifications then carry no links "
                      "back to this page.</span>") + "</label>"
                   # K24: a 24-hour HH:MM text field, as the Schedule's and quiet hours' times (a time field shows
                   # "08:00 AM" in some browsers)
                   + digest_when_html(nt) +
                   "size=5 maxlength=5 class='w5 hhmm' inputmode=numeric pattern='" + HHMM_TYPED + "' "
                   "title='24-hour clock, for example 0800 or 08:00'>"
                   f"</label><label>Quiet hours for notifications <input name=quiet_hours size=14 value='{_e(nt.get('quiet_hours') or '')}' "
                   "><span class=fhelp>Two times like 22:00-07:00. Low alerts wait for the digest, "
                   "and a digest due inside them goes out when they end "
                   "(<a href='#what-sent'>what gets sent</a>)</span></label>" + weekly_when_html(nt.get("weekly_at")) +
                   _pw_field() + "<div class=saverow><button>Save…</button></div></form></section>")
        ts = [t for t in nt.get("targets") or [] if isinstance(t, dict)] if isinstance(nt.get("targets"), list) else []
        saved = v.get("target_saved") or []
        rows = []
        for i, t in enumerate(ts):
            src = (f"variable {t['url_env']}" if t.get("url_env") else f"file {t['url_file']}" if t.get("url_file")
                   else f"{t.get('type')}'s own address" if str(t.get("type") or "") in TARGET_NO_URL
                   else "no URL set")
            have = saved[i] if i < len(saved) and isinstance(saved[i], dict) else {}
            badges = "".join(
                # R3: the secret by what it is; its variable's name on hover only
                f"<div title='{_e(t.get(k))}'>{_e(lbl[:1].upper() + lbl[1:])}: " + (
                    "<span class='pill p-ok'>saved</span>" if have.get(k) else
                                                      "<span class='pill p-find'>not saved yet</span> <a "
                                                      f"href='/settings?tab=keys#key-{_e(t.get(k))}'>Keys →</a>") + "</div>"
                for k, lbl in TARGET_VARS if t.get(k))
            badges += target_health_html(have.get("health"))
            tname = NOTIFY_TYPE_WORDS.get(str(t.get("type") or "ntfy").lower(), str(t.get("type") or "ntfy"))
            sends = target_sends_words(t)
            rows.append(f"<tr><td>{_e(tname)}</td><td><code>{_e(src)}</code>{badges}</td>"
                        f"<td>{_e(sends[:1].upper() + sends[1:])}</td>"
                        f"<td>{'yes' if t.get('details') else 'no'}</td>"
                        f"<td class=act>{post_form('/settings/notify-test', {'index': i}, 'Send test', 'small', aria=f'Send test to the {tname} target')}"
                        f"<form class='inline small' method=post action='/settings/config'><input type=hidden "
                        f"name=section value=notify_remove><input type=hidden name=index value={i}>"
                        f"<button class='small del' aria-label='Remove… the {_e(tname)} target'>Remove…</button></form></td></tr>")
        opts = "".join(f"<option value={k}>{_e(NOTIFY_TYPE_WORDS.get(k, k))}</option>" for k in NOTIFY_TYPES)
        out.append("<section id=notify-targets><h2>Notification targets</h2>" + (
            "<table><tr><th>Type</th><th>URL from</th><th>Sends</th><th>Titles and details</th><th class=act><span class=sr>Actions</span></th></tr>" +
            "".join(rows) + "</table>" if rows else
            # K23: a delivery log below with rows went to a target that is gone now
            "<p class=mut>No notification targets yet." + (" The delivery log below lists what was sent to a target "
                                                          "that has since been removed." if v.get("notify_log") else "")
            + "</p>") +
            "<p class=mut>ntfy, Discord, Gotify, Pushover, Telegram, Slack and plain webhooks are built in. Matrix, "
            "email and about a hundred more: run an " + ext_link("https://github.com/caronc/apprise-api", "Apprise API") + " "
            "container and add it here as <b>Apprise</b>.</p>"
            "<h3>Add a notification target</h3><form method=post action='/settings/config' class=addtarget><input type=hidden "
            f"name=section value=notify_add><label>Type <select name=type>{opts}</select>"
            # R3: no name to pick: the URL and token are asked for on the confirm page, pasted in the same step
            "<span class=fhelp>Its URL, token or key is asked for on the next page</span></label>"
            "<label class=f-chat" + target_types_attr("f-chat") + ">Chat id <input name=chat_id size=20><span "
            "class=fhelp>Telegram: a chat id (e.g. -1001234567890) or @channel</span></label>"
            "<label>Send <select name=min_level><option value=low>everything</option><option value=high>high alerts "
            "only</option></select><span class=fhelp>High and low alerts are explained under <a href='#what-sent'>What "
            "gets sent</a></span></label><label><input type=checkbox name=details> Include titles and details (a "
            "private topic only).<br>The two Leaving Soon choices below always send titles.</label><label><input "
            "type=checkbox name=household> Leaving Soon only, for the household (the titles entering the collection "
            "and nearing their deadline, sent when the job runs, and nothing else). Titles are sent even with the box "
            "above unticked"
            "</label><label>For one requester only <input name=requester size=16 maxlength=100>"
            "<span class=fhelp>Optional, a Seerr user name: this target gets only that person's Leaving Soon "
            "notice (the titles they requested that are leaving), nothing else. Sends titles. With Leaving Soon only "
            "ticked too, this one applies</span></label><label class=f-embed" + target_types_attr("f-embed") + "><input type=checkbox name=embeds> Discord: as an embed colored by "
            # A17/K16: Add target… in the save row at the card's left edge, as every other Save… (K13)
            "severity</label>"
            # R3: a name of the owner's own (a variable already set on the container) in a closed fold
            "<details class='hmore flat lgadv'><summary>Advanced: a name of your own for its secrets</summary>"
            "<p class=help>Only if you set the secret on the container yourself under another name. Blank: "
            "Optimizearr makes the name (DISCORD_URL, NTFY_TOKEN, ...).</p>"
            "<label class=f-url" + target_types_attr("f-url") + ">Name for its URL <input name=url_env size=20 pattern='[A-Z][A-Z0-9_]{1,63}' "
            "autocomplete=off spellcheck=false></label>"
            "<label class=f-token" + target_types_attr("f-token") + ">Name for its token <input name=token_env size=20 pattern='[A-Z][A-Z0-9_]{1,63}' "
            "autocomplete=off spellcheck=false></label>"
            "<label class=f-user" + target_types_attr("f-user") + ">Name for its user key <input name=user_env size=20 pattern='[A-Z][A-Z0-9_]{1,63}' "
            "autocomplete=off spellcheck=false></label>"
            "<label class=f-urls" + target_types_attr("f-urls") + ">Name for its Apprise URLs <input name=urls_env size=20 "
            "pattern='[A-Z][A-Z0-9_]{1,63}' autocomplete=off spellcheck=false></label></details>"
            + _pw_field() + "<div class=saverow><button>Add target…</button></div></form>"
            # S12: that it is asked for on the next page is said once, under Type; here only where it is kept
            "<p class=mut>The URL is a secret, so it is never saved in the settings file. It is kept in "
            "Optimizearr's saved keys (<a href='/settings?tab=keys'>Settings → Keys</a>), or set it on the container "
            "instead.</p></section>")
        out.append(what_sent_html(nt))
        out.append(zone_card() + when_sec)
        out.append(render_notify_preview(v.get("preview"), len(ts)))
        out.append(render_notify_log(v.get("notify_log"), v.get("mutes"), v.get("always_push") or ()))
    elif tab == "libraries":
        if v.get("seeded"):
            out.append(START_JOBS_BANNER)
        # the libraries' own form posts the same "general" section, with only these fields: a field it doesn't
        # send (host names, theme, server address) is left as it is
        out.append("<section class=solo id=libraries-card><h2>Libraries</h2>" + note +
                   "<form method=post action='/settings/config'>"
                   "<input type=hidden name=section value=general><input type=hidden name=tab value=libraries>")
        insts = v.get("instances") or {}
        modes = v.get("modes") or {}
        ladders = v.get("ladders") or []
        if insts:
            which = "address"
            rows = []
            fourk = {}                     # C24 (1.0.8): a 4K row's gray line -> the libraries it was taken from
            for n, u in insts.items():
                m = dict(modes.get(n) or {})
                # a view built without the types (older callers): worked out from the mode here
                m.setdefault("kind", lib_kind(m))
                m.setdefault("offered", kinds_offered(n, m))
                m.setdefault("anime", _wiz_anime(n))
                # 2.F10: a saved Read only is the owner's pick, except on a config the first start wrote
                m.setdefault("seeded", bool(v.get("seeded")))
                if m.get("kind") and ladders:
                    mode = libraries_mode_select(n, m, ladders)
                else:
                    mode = (f"{_e(mode_words(m.get('mode'), m.get('ladder'), m.get('pack')))} "
                            f"<span class=mut>(set in the config file)</span>")
                sp_cell = libraries_profiles_cell(n, m, (v.get("live_profiles") or {}).get(n) or [])
                lg = ""
                if lg_settable(m):
                    lg = (f"<div><input type=hidden name='lgshown~{_e(n)}' value=1><label class=nw "
                          f"title='{_e(LG_HINT)}'><input type=checkbox class=sw name='lg~{_e(n)}' aria-label='language guards: {_e(n)}'"
                          f"{' checked' if m.get('language_guards', True) else ''}> language guards</label>"
                          # 5.16: what the box does is said once, in the legend over the table (M33, 1.0.6)
                          "</div>")
                    if m.get("mode") == "addon" and not m.get("language_guards", True):
                        lg += f"<div class='mut fhelp'>{_e(addon_off_words(m.get('language_blocks')))}</div>"
                lg += variant_boxes(n, m)
                if m.get("kind") and ladders:
                    lg += libraries_ls_note(n, m)
                app_line = f"<div class=mut>{_e(APP_NAMES.get(m.get('app'), m.get('app') or ''))}</div>"
                vr = (v.get("versions") or {}).get(n)
                if isinstance(vr, dict):
                    # an untested version or HolyArrs, said before the first Apply is refused
                    app_line += version_note_html(m.get("app"), vr.get("version"), vr.get("holyarrs"))
                if m.get("is_4k"):
                    # C24 (1.0.8): the 4K rows' shared gray lines are said once over the table (FOURK_ROW_NOTES)
                    for w_ in FOURK_ROW_NOTES:
                        hit = f"<div class='mut fhelp'>{_e(w_)}</div>"
                        if hit in mode + lg:
                            fourk.setdefault(w_, []).append(n)
                            mode, lg = mode.replace(hit, ""), lg.replace(hit, "")
                rows.append(f"<tr id='lib-{_e(n)}'><td><b>{_e(n)}</b>{app_line}</td><td>{mode}{lg}</td>"
                            f"<td>{sp_cell}</td>"
                            f"<td class=laddr>{libraries_address_cell(n, u, v.get('static'), (v.get('found_urls') or {}).get(n))}"
                            "</td></tr>")
            # M33 (1.0.6): what every row would repeat, said once over the table
            # live review (system-17): the legend keeps only what is about some rows (4K, Read only); what Language
            # guards are folds under More about this, and Found is said on the Address column's hover
            legend = []
            # R2 S10-18: the libraries that share every 4K line get one line, not two that both start with their names
            by_libs = {}
            for w_, libs_ in fourk.items():
                by_libs.setdefault(tuple(libs_), []).append(w_)
            for libs_, ws_ in by_libs.items():
                legend.append(f"<b>{_e(', '.join(libs_))}</b>: {_e(' '.join(ws_))}")
            ro_rows = [n for n in insts if ((modes.get(n) or {}).get("staged") or
                                            ((modes.get(n) or {}).get("mode"),))[0] == "protect"]
            if ro_rows:
                # C24 (1.0.8): said once here, not in gray on every Read only row
                legend.append(f"<b>{gloss_link('Read only', 'read-only-and-managed')}</b> rows: the profiles "
                              "listed are scored only once the library is Managed. Pick another type to change them.")
            # C4 (1.0.8): how saving works and what the types do come before the rows they explain, not under them
            # live review (system-17): one line before the rows; the rest of how saving works, per-title copies and
            # the profile ticks fold under More about this
            out.append(help_list([],
                           # 5.14: what saves at once and what waits for Apply, said here only
                           [LIBRARIES_SAVE_WORDS,
                            "Styles: a title staged as Keep is never upgraded away from the copy you "
                            "have. One staged as Efficient prefers a smaller copy until it reaches Tier 7's score. A better-ranked "
                            "file stays, however big. Ticking one "
                            "gives the library's title rows its Stage button. The plan makes the copy of the profile "
                            "the first time a title moves into it, and scores it with the profile it is a copy of.",
                            "Quality profiles: tick the ones your titles use (\"formats scored\" counts the formats "
                            "that already carry a score in it). A profile that already carries scores is scored "
                            "without a tick too, except a 4K one in a Managed library: that is left alone unless you "
                            "tick it. Tick boxes appear once the Apps check has read the "
                            "library. Before that, type the names, separated by commas.",
                            ("Address: blank uses the one found on this server. " if not v.get("static") else
                             "Address: where the library answers. ") +
                            "A key saved on Settings → Keys is tied to the address: after changing it, save the key "
                            "again.",
                            "A fresh Radarr or Sonarr has no profile with format scores, so nothing uses the formats "
                            "until you name the profiles your titles use.",
                            Html(f"<b>{gloss_link('Language guards', 'language-guards')}</b>: {_e(LG_HINT)}")],
                           lead=LIBRARIES_SAVE_LEAD) + MODE_HELP)
            if legend:
                out.append("<p class='mut fhelp libleg'>" + "<br>".join(legend) + "</p>")
            out.append(f"<table class=libs><tr><th>Library</th><th>Type</th><th>Quality profiles to score"
                       f"</th><th>{_e(which.capitalize())}</th></tr>" + "".join(rows) + "</table>")
        if not (v.get("instances") or {}):
            out.append("<p class=mut>No library in the config yet: Find libraries, below, adds them.</p>")
        # M32 (1.0.6): each Save… names its card, so two forms on one tab are never mistaken for one save
        out.append(_pw_field() + "<div class=saverow><button>Save libraries…</button></div></form></section>")
        out.append(render_ro_exceptions(v))
        out.append(render_library_language(v, _pw_field()))
        out.append(render_instance_forms(v))
    else:
        hosts = "\n".join(v.get("allowed_hosts") or [])
        # 6.2: the host names are an advanced setting, folded under the rest (open when some are set), with the
        # example under the field, not gray text in it that reads as filled in
        # C19 (1.0.8): the switch that pauses every writer leads the tab, its state in words
        out.append(render_report_only_switch(v, auth))
        out.append("<section id=general-card><h2>General</h2>" + note + "<form method=post action='/settings/config'>"
                   "<input type=hidden name=section value=general>")
        cur = v.get("ui_theme") if v.get("ui_theme") in UI_THEMES else "dark"
        out.append("<label id=theme>Theme <select name=ui_theme>" + "".join(
            f"<option value={t}{' selected' if t == cur else ''}>{lbl}</option>"
            for t, lbl in (("dark", "Dark"), ("light", "Light"), ("auto", "Auto (follow the browser)"))) +
            "</select>" + help_line("Dark is the default. Auto turns light when the browser or system asks for it.") +
            theme_cookie_note(getattr(PAGE_PREFS, "theme", None)) + "</label>")
        # C20 (1.0.8): Page width is a field of this card (one Save), not a card and a Set button of its own; it is
        # kept in this browser only (a cookie), never in the config
        out.append(width_field(getattr(PAGE_PREFS, "wide", False)))
        out.append("<input type=hidden name=update_check_shown value=1><label class=tick><input type=checkbox class=sw "
                   "name=update_check" + (" checked" if v.get("update_check") else "") + "> Look for a new release "
                   "once a day</label>" + help_line("One request a day to api.github.com for the latest release. "
                                                    "Nothing about your server is sent. About shows the answer.")
                   .replace("<span class=fhelp>", "<p class='mut relhelp'>").replace("</span>", "</p>"))
        out.append(f"<details class='hmore flat hosts'{' open' if hosts else ''}><summary>Advanced: other web addresses for this page"
                   + (f" ({len(v.get('allowed_hosts') or [])} set)" if hosts else "") + "</summary>"
                   "<label>Other host names<br><textarea name=allowed_hosts rows=3 cols=40>" + _e(hosts)
                   + "</textarea>" + field_help("Only when this page is reached by another name, e.g. a reverse "
                                                "proxy's optimizearr.example.lan: one name a line. Blank: none.")
                   + "</label></details>")
        out.append(_pw_field() + "<div class=saverow><button>Save general…</button></div></form>"
                   + (https_hint_html() if v.get("plain_http") else "")
                   + (confirm_dialog_note_html() if v.get("confirm_dialog") else "") + "</section>")
        out.append(render_connection_form(v))
        out.append(render_folders_form(v))
        out.append(render_config_backups(v.get("backup_rows") or [], v.get("diff"), staged=bool(v.get("staged")),
                                         moves=v.get("moves_backup_rows") or (), defaults=v.get("default_changes"),
                                         lists=render_lists_backups(v.get("lists_backup_rows") or (), bool(v.get("lists_staged")),
                                                                    v.get("diff"))))
    return "".join(out)


def _url_ok(u):
    p = urllib.parse.urlparse(u)
    return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password


def _scgi_url_ok(u, need_port=True):
    """rTorrent's scgi://host:port: a host and a port, nothing else (no login, no path). need_port=False: the shape
    only, so the card can say "needs a port" in arrtool's own words"""
    try:
        p = urllib.parse.urlsplit(str(u or ""))
        port = p.port
    except ValueError:
        return False
    return (p.scheme.lower() == "scgi" and bool(p.hostname) and (port is not None and 0 < port < 65536 or
                                                                  not need_port and port is None)
            and not p.username and not p.password and p.path in ("", "/") and not p.query and not p.fragment)


def block_url_ok(block, u):
    """an address a block may take: http(s), or for rTorrent also scgi://host:port"""
    return _url_ok(u) or (block == "rtorrent" and _scgi_url_ok(u))


# ================================================================= Settings → Integrations: block editors
# One form per integration or policy block. Only the fields listed here are read from a form; every other key in
# the block (sections, libraries, rules this page doesn't show) is kept as it is. Keys are never fields: a block names
# the variable that holds its key, and the key itself is saved on Settings → Keys. No field turns a writer on:
# qbit_writes.*, leaving_soon.enabled / delete / plex_promote, quarantine.*, queue_clean.remove_from_client / slow_blocklist,
# service.jobs.*.apply and allow_protected
# stay with their own confirm flows (a test checks this list against WRITER_SWITCH_KEYS).
# (key, kind, label, limits). kinds: url, rpc_url (http(s) or scgi://host:port), env, int (lo, hi), num (lo, hi), bool,
# text (max), path_map, list (max), paths (max: folders here, one a line)
_EDIT_TIMEOUT = ("timeout", "int", "Timeout (seconds)", (1, 600))
# a media server's libraries this tool may change (the date fix and Leaving Soon's collection): one name a line
_SECTIONS_FIELD = ("sections", "sections", "Libraries the date fix may change (one a line, as the server names them)",
                   50)
# rule blocks, not apps: their card says On / Off instead of Configured / Not set up
INTEGRATION_RULES = RULE_CARDS
# 1.0.5 (D105): Rules cards that run on their defaults with no block (their pill says Defaults, never Off)
RULE_DEFAULT_CARDS = ("queue_clean", "quarantine", "integrity_scan", "detect_deletions", "fleet", "watch_audit",
                      "sub_audit")
# Queue cleaning rules: what each removal category catches, one line under its select (docs/queue-cleaning.md)
# queue cleaning's categories on Settings → Rules: what each one removes, and when
# K16: each starts with a capital, as every help line under a field does
QC_CATEGORY_HINT = {
    "stalled": "A torrent that stopped moving (the torrent client must agree when one is set up). After strikes",
    "slow": "A download that would take too long at its speed over the last hour. It needs at least one of the three Slow limits "
            "above. After strikes, which reset only when it speeds up. Nearly finished downloads are left alone. A slow torrent "
            "is then blocklisted and searched again, unless you turn that off below",
    "failed_import": "A sample, no video, or an archive Radarr/Sonarr can't open. After strikes",
    "fake": "Far too small, or an episode grabbed over two days before it airs with a second sign that it isn't real (such as "
            "a file whose name doesn't fit). Early alone is only listed. After strikes",
    "malware": "An executable inside the download. At once",
    "not_upgrade": "Radarr/Sonarr refuses to import it: not better than the file you have. At once, except while the "
                   "formats in Radarr or Sonarr were changed by hand and no longer match the settings here",
    "missing_files": "The download client lost its files. After strikes",
}


INTEGRATION_EDITORS = {
    "qbit": ("qBittorrent", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                             ("user_env", "env", "Variable with its user name", None),
                             ("pass_env", "env", "Variable with its password", None),
                             ("path_map", "path_map", "Folders: qBittorrent's path = this machine's path", None),
                             _EDIT_TIMEOUT]),
    "transmission": ("Transmission", [("url", "url", "Address", None),
                                      ("user_env", "env", "Variable with its RPC user name", None),
                                      ("pass_env", "env", "Variable with its RPC password", None),
                                      ("path_map", "path_map", "Folders: Transmission's path = this machine's path",
                                       None),
                                      ("torrent_roots", "paths", "More torrent folders here (one a line)", 20),
                                      _EDIT_TIMEOUT]),
    "deluge": ("Deluge", [("url", "url", "Address", None),
                          ("pass_env", "env", "Variable with its Web UI password", None),
                          ("path_map", "path_map", "Folders: Deluge's path = this machine's path", None),
                          ("torrent_roots", "paths", "More torrent folders here (one a line)", 20), _EDIT_TIMEOUT]),
    "rtorrent": ("rTorrent", [("url", "rpc_url", "Address (/RPC2 or scgi://host:port)", None),
                              ("user_env", "env", "Variable with its web server's user name (/RPC2 only)", None),
                              ("pass_env", "env", "Variable with its web server's password (/RPC2 only)", None),
                              ("path_map", "path_map", "Folders: rTorrent's path = this machine's path", None),
                              ("torrent_roots", "paths", "More torrent folders here (one a line)", 20),
                              _EDIT_TIMEOUT]),
    "plex": ("Plex", [("url", "url", "Address", None), ("token_env", "env", "Variable with its token", None),
                      ("path_map", "path_map", "Folders: Plex's path = this machine's path", None),
                      ("min_age_hours", "int", "Not-in-Plex check: wait (hours)", (0, 720)),
                      ("watch_history", "bool", "Read watch history", None), _SECTIONS_FIELD,
                      _EDIT_TIMEOUT]),
    "jellyfin": ("Jellyfin", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                              ("user", "text", "User whose view is read", 100),
                              ("path_map", "path_map", "Folders: Jellyfin's path = this machine's path", None),
                              ("min_age_hours", "int", "Not-in-Jellyfin check: wait (hours)", (0, 720)),
                              ("watch_history", "bool", "Read watch history", None), _SECTIONS_FIELD,
                              _EDIT_TIMEOUT]),
    "emby": ("Emby", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                      ("user", "text", "User whose view is read", 100),
                      ("path_map", "path_map", "Folders: Emby's path = this machine's path", None),
                      ("min_age_hours", "int", "Not-in-Emby check: wait (hours)", (0, 720)),
                      ("watch_history", "bool", "Read watch history", None), _SECTIONS_FIELD, _EDIT_TIMEOUT]),
    "seerr": ("Seerr (Overseerr, Jellyseerr)", [("url", "url", "Address", None),
                                                ("api_key_env", "env", "Variable with its API key", None),
                                                ("days", "int", "Requests from the last N days", (1, 3650)),
                                                _EDIT_TIMEOUT]),
    "bazarr": ("Bazarr", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                          ("min_score", "int", "Lowest subtitle score counted as good", (0, 100)), _EDIT_TIMEOUT]),
    "sab": ("SABnzbd", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                        ("path_map", "path_map", "Folders: SABnzbd's path = this machine's path", None),
                        ("days", "int", "History of the last N days", (1, 365)),
                        ("stuck_hours", "int", "Post-processing stuck after this many hours", (1, 720)),
                        _EDIT_TIMEOUT]),
    "nzbget": ("NZBGet", [("url", "url", "Address", None), ("user_env", "env", "Variable with its user name", None),
                          ("pass_env", "env", "Variable with its password", None),
                          ("path_map", "path_map", "Folders: NZBGet's path = this machine's path", None),
                          ("days", "int", "History of the last N days", (1, 365)),
                          ("stuck_hours", "int", "Post-processing stuck after this many hours", (1, 720)),
                          _EDIT_TIMEOUT]),
    "prowlarr": ("Prowlarr", [("url", "url", "Address", None),
                              ("api_key_env", "env", "Variable with its API key", None)]),
    "tautulli": ("Tautulli", [("url", "url", "Address", None), ("api_key_env", "env", "Variable with its API key", None),
                              ("days", "int", "Watch history of the last N days", (1, 3650)),
                              ("recent_days", "int", "Recently played: within (days)", (1, 3650)),
                              _EDIT_TIMEOUT]),
    "queue_clean": ("Queue cleaning rules", [
        ("strikes", "int", "Strikes", (1, 50)),
        ("min_hours", "int", "Stuck for at least (hours)", (0, 720)),
        ("max_removals", "int", "Most removals a run", (1, 500)),
        ("keep_in_client_indexers", "names", "Keep these seeding", 50),
        ("reset_on_progress", "bool", "Progress resets strikes", None),
        ("min_progress_reset_pct", "int", "Progress to reset strikes (%)", (0, 100)),
        ("slow_days", "int", "Slow: time left over (days)", (0, 365)),
        # 1.3.0 (F3-5): the other two limits, which only the config file had
        ("slow_min_kbps", "int", "Slow: under (KB/s)", (0, 1000000)),
        ("slow_max_hours", "int", "Slow: not done after (hours)", (0, 8760)),
        ("stall_min_days", "int", "Stalled: idle for (days)", (0, 365)),
        ("ignore_above_gb", "int", "Leave alone over (GB)", (0, 100000)),
        ("never_above_percent", "int", "Leave alone past (% done)", (0, 100)),
        ("give_up_days", "int", "Give up on those after (days)", (0, 365)),
        ("unpack_wait_hours", "int", "Wait to unpack (hours)", (0, 720)),
        ("grab_loop_max", "int", "Grabs without an import", (1, 50)),
        ("categories.stalled", "bool", "Remove: stalled", QC_CATEGORY_HINT["stalled"]),
        ("categories.slow", "bool", "Remove: slow", QC_CATEGORY_HINT["slow"]),
        ("categories.failed_import", "bool", "Remove: failed import", QC_CATEGORY_HINT["failed_import"]),
        ("categories.fake", "bool", "Remove: fake", QC_CATEGORY_HINT["fake"]),
        ("categories.malware", "bool", "Remove: malware", QC_CATEGORY_HINT["malware"]),
        ("categories.not_upgrade", "bool", "Remove: not an upgrade", QC_CATEGORY_HINT["not_upgrade"]),
        ("categories.missing_files", "bool", "Remove: missing files", QC_CATEGORY_HINT["missing_files"])]),
    "leaving_soon": ("Leaving Soon rules", [
        ("collection", "text", "Collection name", 100),
        ("grace_days", "int", "Grace period (days)", (1, 365)),
        ("warn_days", "int", "Warn before the deadline (days)", (0, 90)),
        ("unmonitor", "bool", "Unmonitor after the grace period", None),
        ("efficient_first.enabled", "bool", "Efficient first", None),
        ("efficient_first.second_grace_days", "int", "Efficient first: then wait (days)", (1, 365))]),
    # 1.0.5 (D105): fields for keys only the config file had. Each card's writer switch (Empty expired…, Replace
    # file…) is its PAGE_SWITCHES button, never a field here
    "quarantine": ("Quarantine rules", [
        ("max_per_confirm", "int", "Most files a press", (1, arrtool.QUARANTINE_HARD_MAX)),
        ("expire_days", "int", "Keep quarantined files at least (days)",
         (arrtool.QUARANTINE_EXPIRE_MIN, arrtool.QUARANTINE_EXPIRE_MAX))]),
    "integrity_scan": ("Integrity scan", [
        ("files_per_run", "int", "Files checked a run", (1, 100000)),
        ("timeout", "int", "Time for one file (seconds)", (5, 3600)),
        ("decode_seconds", "int", "Decode the start and end (seconds)", (0, 600)),
        ("recheck_per_run", "int", "Old files read again, a run", (0, 1000)),
        ("max_minutes", "int", "Stop a run after (minutes)", (1, 1440)),
        ("lidarr", "bool", "Also check Lidarr's tracks", None)]),
    "detect_deletions": ("Deleted file check", [
        ("max_per_run", "int", "Most titles refreshed a run", (1, 200))]),
    "fleet": ("Apps check", [
        ("file_loss_alarm", "int", "Alarm when a library loses (files)", (1, 100000)),
        ("failing_hours", "int", "Indexer failing for (hours)", (1, 720))]),
    "watch_audit": ("Watch audit", [
        ("unwatched_days", "int", "Unwatched after (days)", (1, 36500)),
        ("rewatch_plays", "int", "Rewatched after (plays)", (1, 1000))]),
    "sub_audit": ("Subtitle check", [
        ("languages", "list", "Subtitle languages wanted", 20)]),
}
# switches that turn a writer on: never a field above (AGENTS.md rule 8; they keep their own danger confirm)
WRITER_SWITCH_KEYS = {("qbit_writes", "enabled"), ("qbit_writes", "mover_pause.enabled"), ("leaving_soon", "enabled"),
                      ("qbit_writes", "space_pause.enabled"), ("qbit_writes", "category_moves.enabled"),
                      ("leaving_soon", "delete.enabled"), ("leaving_soon", "plex_promote.home"),
                      ("leaving_soon", "plex_promote.shared_home"), ("leaving_soon", "plex_promote.recommended"),
                      ("quarantine", "enabled"), ("quarantine", "cleanup_enabled"), ("queue_clean", "apply"),
                      ("leaving_soon", "allow_protected"), ("queue_clean", "allow_protected"),
                      ("leaving_soon", "delete.allow_protected"), ("leaving_soon", "delete.add_import_exclusion"),
                      ("queue_clean", "change_category"), ("qbit_writes", "remove_files_to_quarantine"),
                      ("cross_seed", "trigger_after_upgrade"), ("integrity_scan", "replace_corrupt"),
                      ("queue_clean", "remove_from_client"), ("queue_clean", "slow_blocklist"),
                      ("queue_clean", "remove_imported_fakes"), ("queue_clean", "remove_left_behind"), ("transmission", "writes"), ("deluge", "writes"),
                      ("rtorrent", "writes"), arrtool.REALLOW_SWITCH} | \
    {("keep_fixed", k) for k in arrtool.KEEP_FIXED_SWITCHES}
# the writer switches that are on when the config leaves them out (their default is on): off -> on is false -> unset
WRITER_SWITCH_DEFAULT_ON = {("queue_clean", "remove_from_client"), ("queue_clean", "slow_blocklist")}
# each card's defaults, shown as placeholders and "default (on)" (the values the tool uses when a field is blank)
INTEGRATION_DEFAULTS = {"queue_clean": arrtool.QUEUE_CLEAN_DEFAULTS,
                        # Efficient first is off unless set (arrtool reads efficient_first.enabled is True)
                        "leaving_soon": dict(arrtool.LEAVING_SOON_DEFAULTS,
                                             efficient_first=dict(arrtool.LS_EFFICIENT_FIRST_DEFAULTS, enabled=False)),
                        # what arrtool uses when a field is left out (its readers' `or N` / `.get(k, N)`)
                        "qbit": {"timeout": 20}, "transmission": {"timeout": 20}, "deluge": {"timeout": 20},
                        "rtorrent": {"timeout": 20},
                        "nzbget": {"timeout": 20, "days": 7, "stuck_hours": 6},
                        "sab": {"timeout": 30, "days": 7, "stuck_hours": 6},
                        "plex": {"timeout": 60, "min_age_hours": 24, "watch_history": True},
                        # watch history is read unless set to false (arrtool: watch_history is not False)
                        "jellyfin": {"timeout": 60, "min_age_hours": 24, "watch_history": True},
                        "emby": {"timeout": 60, "min_age_hours": 24, "watch_history": True},
                        "tautulli": {"timeout": 60, "days": 365, "recent_days": 90},
                        "seerr": {"timeout": 30, "days": 60},
                        "bazarr": {"timeout": 30, "min_score": arrtool.BAZARR_MIN_SCORE},
                        # 1.0.5 (D105): the Files and checks cards (arrtool's own defaults)
                        "quarantine": {k: arrtool.QUARANTINE_DEFAULTS[k] for k in ("max_per_confirm", "expire_days")},
                        "integrity_scan": {k: v for k, v in arrtool.INTEGRITY_DEFAULTS.items()
                                           if k != "replace_corrupt"},
                        "detect_deletions": {"max_per_run": arrtool.DETECT_DELETIONS_DEFAULTS["max_per_run"]},
                        "fleet": {k: arrtool.FLEET_DEFAULTS[k] for k in ("file_loss_alarm", "failing_hours")},
                        "watch_audit": {k: arrtool.WATCH_AUDIT_DEFAULTS[k] for k in ("unwatched_days",
                                                                                     "rewatch_plays")},
                        "sub_audit": {"languages": ["English"]}}
# a text field whose blank means something other than a value: the line under it says what (6.2: never a gray
# placeholder that reads as filled in)
INTEGRATION_BLANK = {"user": "the first administrator"}
# what a field changes, said under it in plain words (6.F5, 6.17); its default is added after ("Blank: 24.")
_MS_AGE_HELP = ("A file Radarr and Sonarr have that {s} doesn't list is reported only once it is older than this, so a new "
                "import isn't flagged while {s} scans it. Only that library check uses it.")
INTEGRATION_FIELD_HELP = {
    ("plex", "min_age_hours"): _MS_AGE_HELP.format(s="Plex"),
    ("jellyfin", "min_age_hours"): _MS_AGE_HELP.format(s="Jellyfin"),
    ("emby", "min_age_hours"): _MS_AGE_HELP.format(s="Emby"),
    **{(k, "watch_history"): f"Leaving Soon asks {s} too, so a play there keeps a title. Turned off, a title watched only "
                             "there can be deleted." for k, s in (("jellyfin", "Jellyfin"), ("emby", "Emby"))},
    ("plex", "watch_history"): "Leaving Soon asks Plex too, so a play there keeps a title. Turned off, a title watched only there "
                               "can be deleted. Plays that Tautulli has still count when the title has the same name there.",
    ("tautulli", "days"): "How far back the watch history is read.",
    ("tautulli", "recent_days"): "Sets the upgrade search's order: titles played within this many days are searched "
                                 "first, then ones played longer ago, then never played ones.",
    ("seerr", "days"): "Approved requests from this many days back move their titles up in the upgrade search.",
    ("bazarr", "min_score"): "A percent: a subtitle that scored lower is reported as a low score.",
    ("sab", "days"): "How far back the download history is read.",
    ("nzbget", "days"): "How far back the download history is read.",
    ("sab", "stuck_hours"): "A download still unpacking or repairing after this many hours is reported as stuck.",
    ("nzbget", "stuck_hours"): "A download still unpacking or repairing after this many hours is reported as stuck.",
    ("queue_clean", "strikes"): "A stuck download gets one strike each run it is seen stuck, and may be removed after "
                                "this many.",
    ("queue_clean", "min_hours"): "…and only once it has been stuck this long since it was first seen.",
    ("queue_clean", "max_removals"): "Safety stop: at most this many removals per library in one run.",
    ("queue_clean", "keep_in_client_indexers"): "One indexer name a line, as Radarr and Sonarr name it (e.g. "
                                                "MyTracker (Prowlarr)). A comma is part of the name.",
    ("queue_clean", "reset_on_progress"): "A stalled download that moved again starts its strikes from zero. "
                                          "A slow one does when it is fast enough again.",
    ("queue_clean", "min_progress_reset_pct"): "How much of the download must arrive between two checks to start its "
                                               "strikes again (0 = any progress). For a slow download, 0 "
                                               "means only a good speed does.",
    ("queue_clean", "slow_days"): "A download counts as slow when its time left, also at its speed over an hour, is "
                                  "over this many days (0 = off).",
    ("queue_clean", "slow_min_kbps"): "A download counts as slow when its speed over an hour is under this, and what is left "
                                      "would take over 2 hours more (0 = off).",
    ("queue_clean", "slow_max_hours"): "A download counts as slow when it is still downloading this long after the grab, and "
                                       "at its speed needs as long again (0 = off).",
    ("queue_clean", "stall_min_days"): "qBittorrent only: a stalled torrent also needs this many days with no "
                                       "activity (0 = no extra wait).",
    ("queue_clean", "never_above_percent"): "A stuck torrent this far along or further is never removed from its client (0 = no "
                                            "limit). With a limit set, a stuck torrent below it that is still in "
                                            "qBittorrent's folder for incomplete torrents is deleted with the part it "
                                            "already has. With 0 those stay.",
    ("queue_clean", "give_up_days"): "A stalled torrent past that limit is removed after all when not one new byte came in for "
                                     "this many days, with everything it already has. It is blocklisted and searched again "
                                     "(0 = never). It does nothing while Leave alone past is 0.",
    ("queue_clean", "ignore_above_gb"): "A download bigger than this never counts as stalled or slow (0 = no limit).",
    ("queue_clean", "unpack_wait_hours"): "A download waiting to be unpacked is left alone this long.",
    ("queue_clean", "grab_loop_max"): "Radarr/Sonarr stops searching a title again after this many grabs that never "
                                      f"imported (in {arrtool.QUEUE_CLEAN_DEFAULTS['grab_loop_days']} days unless the "
                                      f"config says another number). Slow ones count for {arrtool.SLOW_LOOP_DAYS} days or more.",
    ("leaving_soon", "collection"): "The collection's name in your media server.",
    ("leaving_soon", "grace_days"): "How long a title stays in the collection before anything happens to it.",
    ("leaving_soon", "warn_days"): "Notifications name a title this many days before its deadline.",
    ("leaving_soon", "unmonitor"): Html("After the grace period, the plan offers to unmonitor the title in Radarr "
                                       "or Sonarr, so it isn't downloaded again. It changes only when you apply the "
                                       "plan on <a href='/changes'>Changes</a>."),
    ("leaving_soon", "efficient_first.enabled"): Html(
        "Before a title leaves, it is first offered for a smaller copy (<a href='/help#keep-this-copy-and-efficient'>"
        "Efficient</a>) on the Leaving Soon page: you tick it and stage it. Only if it is still not played after the "
        "wait below does it go on to the unmonitor and the delete."),
    ("leaving_soon", "efficient_first.second_grace_days"): "With Efficient first on: the extra wait after the "
                                                           "grace period. The final deadline is the grace period plus this.",
    ("quarantine", "max_per_confirm"): "The most files one Quarantine… confirm page may move.",
    ("quarantine", "expire_days"): f"A quarantined file waits at least this long before Empty expired… may delete it "
                                   f"(never under {arrtool.QUARANTINE_EXPIRE_MIN}).",
    ("integrity_scan", "files_per_run"): "Files checked each run. The rest wait for the next. A file is checked once "
                                         "until it changes.",
    ("integrity_scan", "timeout"): "A file that takes longer is listed as couldn't check, not as broken.",
    ("integrity_scan", "decode_seconds"): "Also plays this many seconds at the start and end of each file, to catch a "
                                          "copy cut short. 0 = off. Slower when on.",
    ("integrity_scan", "recheck_per_run"): "Once every file was checked, reads this many again, those read longest ago "
                                           "first, and compares samples with the last time. 0 = off. Small damage is "
                                           "mostly missed.",
    ("integrity_scan", "max_minutes"): "A run stops on its own after this long. Blank: just before the job's time "
                                       "limit (Settings → Schedule).",
    ("integrity_scan", "lidarr"): "Reads Lidarr's track files too (found on this server). Nothing is changed there.",
    ("detect_deletions", "max_per_run"): "Titles that lost files get Radarr/Sonarr's own refresh, at most this many a run. "
                                         "The rest wait for the next.",
    ("fleet", "file_loss_alarm"): "An alarm when a library has this many fewer files than at the last check.",
    ("fleet", "failing_hours"): "An indexer Prowlarr has had turned off for this long is listed as failing.",
    ("watch_audit", "unwatched_days"): "A title nobody has finished in this long counts as unwatched.",
    ("watch_audit", "rewatch_plays"): "A title played this many times counts as rewatched.",
    ("sub_audit", "languages"): "One language a line, as Bazarr, Radarr and Sonarr name it (e.g. English). Blank: the "
                                "audio languages the import check wants, else English.",
}
# the usual port of each app, for the Address example
URL_EXAMPLE_PORT = {"qbit": 8080, "transmission": 9091, "deluge": 8112, "rtorrent": 80, "plex": 32400,
                    "jellyfin": 8096, "emby": 8096, "seerr": 5055, "bazarr": 6767,
                    "sab": 8080, "nzbget": 6789, "tautulli": 8181, "prowlarr": 9696}
# a long card's fields in groups: (heading, its fields' keys), in order
INTEGRATION_FIELD_GROUPS = {"queue_clean": (
    ("When a download counts as stuck", ("strikes", "min_hours", "reset_on_progress", "min_progress_reset_pct",
                                         "slow_days", "slow_min_kbps", "slow_max_hours", "stall_min_days",
                                         "ignore_above_gb", "never_above_percent", "give_up_days",
                                         "unpack_wait_hours", "grab_loop_max")),
    ("Private trackers", ("keep_in_client_indexers",)),
    ("What may be removed", ("categories.stalled", "categories.slow", "categories.failed_import", "categories.fake",
                             "categories.malware", "categories.not_upgrade", "categories.missing_files",
                             "max_removals")))}
# a line at the top of a card: which of its fields to fill
INTEGRATION_LEAD = {
    "qbit": "Either an API key (qBittorrent 5.2 and later) or a user name and password: not both.",
    "transmission": "Its RPC user name and password, if Transmission asks for one (leave both blank if not). A "
                    "password saved here needs 8 characters or more: a shorter one can't be kept out of the logs.",
    "deluge": "Only the Web UI password: Deluge has no user name. The Web UI must already be connected to its daemon "
              "(this tool never connects it). A password saved here needs 8 characters or more, because a shorter "
              "one can't be kept out of the logs. So Deluge's stock password, deluge, is refused: set a longer one "
              "in Deluge first (Preferences → Interface → Password) and save that.",
    "rtorrent": "Either the web server's /RPC2 address (as Radarr and Sonarr and ruTorrent reach it, with its login if it has "
                "one) or scgi://host:port straight to rTorrent: that one needs its port and takes no login. A "
                "password saved here needs 8 characters or more: a shorter one can't be kept out of the logs.",
    "queue_clean": Html("Removals stay off until you turn them on: Settings → <a href='"
                        + schedule_href("queue-clean") + "'>Schedule</a> → Queue cleaning, behind a red confirm page. Until then the "
                        "rules here only sort the Queue page."),
}
# the torrent clients besides qBittorrent: their buttons off until their own switch is on, one of each kind
# (arrtool.DL_CLIENT_KEYS)
DL_CARD_KINDS = ("transmission", "deluge", "rtorrent")
# the cards with Test the connection: arrtool test-client's read-only kinds (NZBGet's too: 5.19)
CLIENT_TEST_KINDS = DL_CARD_KINDS + ("nzbget",)
# a server row's Test on a list card (several servers): NZBGet's, and each qBittorrent's (arrtool test-client qbit
# --client=NAME; one qBittorrent is tested from Settings → Keys, as before)
CLIENT_ROW_TEST_KINDS = CLIENT_TEST_KINDS + ("qbit",)
TORRENT_BLOCKS = ("qbit",) + DL_CARD_KINDS
INTEGRATION_ORDER = ("qbit", "transmission", "deluge", "rtorrent", "sab", "nzbget", "plex", "jellyfin", "emby",
                     "tautulli", "seerr", "bazarr", "prowlarr",
                     "queue_clean", "leaving_soon",
                     "quarantine", "integrity_scan", "detect_deletions", "fleet", "watch_audit", "sub_audit")
# 3.3: an out-of-date card's "Reload this tab" draws its tab again with the card open
FLASH_FIXES.update({f"reload_int_{b}": (f"/settings?tab={'rules' if b in RULE_CARDS else 'integrations'}&open={b}"
                                        f"#int-{b}", "Reload this tab") for b in INTEGRATION_ORDER})
# the Integrations card a link opens (Setup's private-trackers step, the Queue page's banner): set per request
OPEN_CARD = threading.local()


def v_open_card():
    return getattr(OPEN_CARD, "v", None)


# the Schedule job a link opens (schedule_url's open=): set per request, a known job id or None
OPEN_JOB = threading.local()


def v_open_job():
    return getattr(OPEN_JOB, "v", None)
_PATH_RX = re.compile(r"^/[^\x00-\x1f\x7f]{0,500}\Z")


def _edit_get(block, key):
    """a (possibly dotted) field's value in a block, or None"""
    cur = block
    for part in key.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _edit_set(block, key, value):
    """set (value not None) or remove (None) a dotted field; a parent left empty by a removal goes too"""
    parts = key.split(".")
    if len(parts) == 1:
        if value is None:
            block.pop(key, None)
        else:
            block[key] = value
        return
    parent = block.get(parts[0])
    if not isinstance(parent, dict):
        if value is None:
            return
        parent = block[parts[0]] = {}
    _edit_set(parent, ".".join(parts[1:]), value)
    if not parent:
        block.pop(parts[0], None)


ENV_FIELD_RX = re.compile(r"^[A-Z][A-Z0-9_]*\Z")
# the variable a Variable field suggests: QBIT_PASSWORD, PLEX_TOKEN, ...
ENV_FIELD_SUFFIX = {"api_key_env": "API_KEY", "user_env": "USER", "pass_env": "PASSWORD", "token_env": "TOKEN"}


def env_placeholder(block, key):
    """the variable a Variable field suggests, and the one a blank field a block needs is given (DEFAULT_KEY_ENV):
    one rule for the Integrations cards and the setup wizard"""
    if key == "api_key_env" and block in DEFAULT_KEY_ENV:
        return DEFAULT_KEY_ENV[block]
    return f"{block.upper()}_{ENV_FIELD_SUFFIX.get(key, 'KEY')}"


def path_map_text(pm):
    return "\n".join(f"{k} = {v}" for k, v in pm.items() if not str(k).startswith("_")) if isinstance(pm, dict) else ""


def parse_path_map(text, label):
    """'from = to' per line, both absolute, one '=', no '..' or '.' part, each left-hand path once, at most 50 lines
    (counted as typed) -> {from: to}"""
    out = {}
    lines = [ln for ln in str(text or "").splitlines() if ln.strip()]
    if len(lines) > 50:
        raise ValueError(f"{label}: at most 50 lines")
    for ln in lines:
        a, sep, b = ln.partition("=")
        a, b = a.strip(), b.strip()
        if not sep or "=" in b or not _PATH_RX.match(a) or not _PATH_RX.match(b) or \
                {".", ".."} & set(a.split("/") + b.split("/")):
            raise ValueError(f"{label}: one 'path = path' per line, both starting with / (no . or .. parts, one =)")
        if a in out:
            raise ValueError(f"{label}: {a} is on two lines; keep one")
        out[a] = b
    return out


def _edit_value(kind, raw, label, lim, cur=None):
    """a form field -> the config value (None: take the key out, so the default applies). cur: its value now"""
    raw = str(raw if raw is not None else "").strip()
    if kind == "int" and sent_back(raw, cur):
        return cur
    if kind == "path_map":
        return parse_path_map(raw, label) or None
    if kind == "bool":
        if raw in ("", "default"):
            return None
        if raw not in ("on", "off"):
            raise ValueError(f"{label}: on, off or default")
        return raw == "on"
    if not raw:
        return None
    if kind in ("url", "rpc_url"):
        typed_url_check(label, raw, cur)
    if kind == "url":
        if not _url_ok(raw) or len(raw) > 500:
            raise ValueError(f"{label}: an http(s) address with no user name or password in it")
        return raw.rstrip("/")
    if kind == "rpc_url":
        if len(raw) > 500 or not (_url_ok(raw) or _scgi_url_ok(raw, need_port=False)):
            raise ValueError(f"{label}: an http(s) address (the web server's /RPC2) or scgi://host:port, with no user "
                             "name or password in it")
        return raw.rstrip("/")
    if kind == "paths":
        paths = [x.strip() for x in raw.splitlines() if x.strip()]
        if len(paths) > lim or any(not _PATH_RX.match(x) or ".." in x.split("/") for x in paths):
            raise ValueError(f"{label}: at most {lim} folders, one a line, each starting with / (no ..)")
        return list(dict.fromkeys(x.rstrip("/") or "/" for x in paths)) or None
    if kind == "env":
        # the field takes a variable's NAME; anything else (a password typed by mistake) is refused here and never
        # written, logged or shown back
        if not ENV_FIELD_RX.match(raw) or not arrtool._ENV_NAME.match(raw) or arrtool._ENV_DENY.match(raw):
            raise ValueError(f"{label}: a variable name (capital letters, digits and _, like QBIT_PASSWORD), "
                             "not the password or key itself. Nothing was saved; save the secret on Settings → Keys")
        return raw
    if kind in ("list", "names", "sections"):
        # a comma parts two language codes; in an indexer's or a library's name it is part of the name
        names = [x.strip() for x in (raw.replace(",", "\n") if kind == "list" else raw).splitlines() if x.strip()]
        if len(names) > lim or any(len(x) > 100 or any(ord(ch) < 32 for ch in x) for x in names):
            raise ValueError(f"{label}: at most {lim} names, one a line, each up to 100 characters")
        return list(dict.fromkeys(names)) or None
    if kind == "int":
        if not re.match(r"^-?\d{1,9}\Z", raw) or not lim[0] <= int(raw) <= lim[1]:
            raise ValueError(f"{label}: a whole number from {lim[0]} to {lim[1]}")
        return int(raw)
    if kind == "text":
        if len(raw) > lim or any(ord(ch) < 32 for ch in raw):
            raise ValueError(f"{label}: at most {lim} characters on one line")
        return raw
    raise ValueError(f"{label}: unknown field")


# the variable a block's key goes in when its form sends only an address (the example config's names): the config
# check refuses these blocks without one
DEFAULT_KEY_ENV = {"prowlarr": "PROWLARR_API_KEY", "sab": "SAB_API_KEY", "tautulli": "TAUTULLI_API_KEY",
                   "seerr": "SEERR_API_KEY", "bazarr": "BAZARR_API_KEY"}
INTEGRATION_MANY_MAX = 6
# the blocks the setup wizard's step 5 offers as several servers (one address each); SABnzbd and NZBGet may be
# several too (arrtool.LIST_OK_SECTIONS), added on their Integrations card with Add another…
WIZARD_MANY = ("bazarr",)
# the variable a block reads with its field left out of the config (arrtool.secret_slots' defaults)
IMPLICIT_KEY_ENV = dict([(("plex", "token_env"), arrtool.PLEX_TOKEN_ENV)] +
                        [((k, "api_key_env"), arrtool.MS_KEY_ENV[k]) for k in arrtool.MS_KINDS])


def integration_many_mutation(f, cfg):
    """the setup wizard's several servers of one list block (Bazarr, WIZARD_MANY), new to the config:
    url~0.. -> [{name, url, api_key_env}], named bazarr, bazarr2, ... (arrtool.bazarr_confs' names) with their key in
    BAZARR_API_KEY, BAZARR2_API_KEY, ... A block already in the config is edited in the file."""
    name = f.get("block", "")
    if name not in WIZARD_MANY or name not in INTEGRATION_EDITORS:
        raise ValueError("only Bazarr can be several servers")
    title = INTEGRATION_EDITORS[name][0]
    if cfg.get(name):
        raise ValueError(f"{title} is already in the config: edit it there")
    urls = [str(f[k]).strip().rstrip("/") for k in sorted((k for k in f if re.fullmatch(r"url~\d", str(k))),
                                                          key=lambda k: int(k[4:]))]
    for u in urls:
        typed_url_check(f"{title}'s address", u)
    if not 1 <= len(urls) <= INTEGRATION_MANY_MAX or len(set(urls)) != len(urls) or \
            not all(_url_ok(u) and len(u) <= 200 for u in urls):
        raise ValueError(f"{title}: 1 to {INTEGRATION_MANY_MAX} different http(s) addresses")
    arrs = {n for n, i in (cfg.get("instances") or {}).items() if isinstance(i, dict) and i.get("app") in INSTANCE_APPS}
    base = DEFAULT_KEY_ENV[name][:-len("_API_KEY")]
    new = []
    for i, u in enumerate(urls):
        libs = [x.strip() for x in str(f.get(f"libs~{i}", "")).split(",") if x.strip()]
        if any(x not in arrs for x in libs):
            raise ValueError(f"{title}: the libraries it serves must be Radarr or Sonarr libraries in the config")
        e = collections.OrderedDict([("name", name if i == 0 else f"{name}{i + 1}"), ("url", u),
                                     ("api_key_env", f"{base}{'' if i == 0 else i + 1}_API_KEY")])
        if libs:
            e["instances"] = list(dict.fromkeys(libs))     # the libraries whose subtitles it keeps
        why = key_env_taken({k: v for k, v in cfg.items() if k != name}, e["api_key_env"],
                            f"{title} at {u}", filled=f"its key goes in {e['api_key_env']}")
        if why:
            raise ValueError(why)
        new.append(e)
    if len(new) == 1:                                       # one server: the plain block the Settings card edits
        new[0].pop("name")
        new = new[0]

    def mutate(c):
        c[name] = new
    return mutate, f"{title}: {len(new) if isinstance(new, list) else 1} server(s)"


# Settings → Integrations: the apps that may be several servers (arrtool.LIST_OK_SECTIONS: each Bazarr serves its
# own libraries, each Usenet client downloads its own grabs, each qBittorrent holds its own torrents), with Add
# another… on their card. Plex, Jellyfin, Emby, Tautulli, Prowlarr, Seerr, Cloudflare, cross-seed, Unpackerr,
# Transmission, Deluge and rTorrent stay one each (two would read or write the same library, queue or seeding torrents
# twice)
MANY_BLOCKS = ("bazarr", "sab", "nzbget", "qbit")
# a server row's fields in a list block: (key, kind, label, limit), the same kinds as INTEGRATION_EDITORS
SERVER_FIELDS = {
    "bazarr": [("url", "url", "Address", None), ("min_score", "int", "Lowest subtitle score counted as good", (0, 100))],
    "sab": [("url", "url", "Address", None),
            ("path_map", "path_map", "Folders: SABnzbd's path = this machine's path", None)],
    "nzbget": [("url", "url", "Address", None),
               ("path_map", "path_map", "Folders: NZBGet's path = this machine's path", None)],
    "qbit": [("url", "url", "Address", None),
             ("path_map", "path_map", "Folders: qBittorrent's path = this machine's path", None)],
}
# each list block's variable fields, and the end of the name a new server's field is given (BAZARR2_API_KEY, ...)
MANY_ENV_FIELDS = {"bazarr": (("api_key_env", "_API_KEY"),), "sab": (("api_key_env", "_API_KEY"),),
                   "nzbget": (("user_env", "_USER"), ("pass_env", "_PASSWORD")),
                   "qbit": (("user_env", "_USER"), ("pass_env", "_PASSWORD"))}
# a server's name in a form: arrtool.SERVER_NAME_RX, or a Bazarr's older free name (arrtool.BAZARR_NAME_RX)
SERVER_FIELD_RX = arrtool.BAZARR_NAME_RX


def many_server_envs(block, n):
    """the variables server n (2, 3, ...) of a list block reads by default: {field: name}"""
    base = arrtool.MANY_ENV_BASE[block] + (str(n) if n > 1 else "")
    return {k: base + suf for k, suf in MANY_ENV_FIELDS[block]}


def many_libs(f, cfg, key):
    """the Radarr/Sonarr libraries ticked for a Bazarr (key~0, key~1, ...: each a library in the config)"""
    arrs = {n for n, i in (cfg.get("instances") or {}).items() if isinstance(i, dict) and i.get("app") in INSTANCE_APPS}
    picks = [str(f[k]) for k in sorted(f) if re.match(rf"^{re.escape(key)}~\d{{1,3}}\Z", str(k))]
    if len(picks) > 200 or any(x not in arrs for x in picks):
        raise ValueError("the libraries it serves must be Radarr or Sonarr libraries in the config")
    return list(dict.fromkeys(picks))


def _many_block(f, cfg):
    """(block, title, its servers) of an Add another… or a server row's form; refused for any other app"""
    name = f.get("block", "")
    if name not in MANY_BLOCKS or name not in arrtool.LIST_OK_SECTIONS or name not in INTEGRATION_EDITORS:
        raise ValueError("only Bazarr, SABnzbd, NZBGet and qBittorrent can be several servers")
    return name, INTEGRATION_EDITORS[name][0], arrtool.block_confs(cfg, name)


def _many_server(f, cfg):
    """(block, title, servers, index, server) of a server row's form: the block a list in the config, the server one
    of its names"""
    name, title, confs = _many_block(f, cfg)
    if not isinstance(cfg.get(name), list):
        raise ValueError(f"{title} is one server: edit it on its card")
    sv = f.get("server", "")
    if not (isinstance(sv, str) and SERVER_FIELD_RX.match(sv)):
        raise ValueError(f"{title}: no such server")
    i = next((k for k, x in enumerate(confs) if x["name"] == sv), None)
    if i is None or len(confs) != len(cfg[name]):
        raise ValueError(f"{title}: no server named {sv} in the config (changed since this page was drawn): reload "
                         "the page; nothing was changed")
    return name, title, confs, i, confs[i]


def integration_add_mutation(f, cfg):
    """Add another X… on the Bazarr, SABnzbd or NZBGet card: one more server of that app. A plain block becomes a
    list (the server already there keeps every key, its address and its variables, so its saved key still works,
    and is named after the block), or the server is added to the list; at most INTEGRATION_MANY_MAX. The new server
    is named block2, block3, ... and reads its secrets from BLOCK2_API_KEY (NZBGET2_USER, NZBGET2_PASSWORD) unless
    the form names others; a variable anything else uses is refused (one variable, one consumer)."""
    name, title, confs = _many_block(f, cfg)
    cur = cfg.get(name)
    if not confs or not any(x.get("url") for x in confs):
        raise ValueError(f"{title}: set the first one up on its card first")
    if len(confs) >= INTEGRATION_MANY_MAX:
        raise ValueError(f"{title}: at most {INTEGRATION_MANY_MAX} servers")
    url = _edit_value("url", f.get("url"), "Address", None)
    if not url:
        raise ValueError(f"{title}: the new server's address first")
    if url in {str(x.get("url") or "").rstrip("/") for x in confs}:
        raise ValueError(f"{title}: {url} is already one of them")
    names = {x["name"] for x in confs}
    k = next(k for k in range(2, 100) if f"{name}{k}" not in names)
    new = collections.OrderedDict([("name", f"{name}{k}"), ("url", url)])
    dflt = many_server_envs(name, k)
    labels = {key: label for key, kind, label, _lim in INTEGRATION_EDITORS[name][1] if kind == "env"}
    taken = set()
    for key, _suf in MANY_ENV_FIELDS[name]:
        raw = str(f.get(key) or "").strip()
        # R3: a blank field gets its default, or the next name nothing else uses
        env = _edit_value("env", raw, labels.get(key, key), None) if raw else \
            free_key_env(cfg, dflt[key], taken=taken)[0]
        if env in taken:
            raise ValueError(f"{title} {new['name']}: give each of its variables its own name")
        why = key_env_taken(cfg, env, f"{title} {new['name']}", dflt=dflt[key], filled=not raw)
        if why:
            raise ValueError(why)
        taken.add(env)
        new[key] = env
    if name == "bazarr":
        libs = many_libs(f, cfg, "lib")
        if libs:
            new["instances"] = libs
    first = collections.OrderedDict([("name", name)] + [(a, b) for a, b in cur.items() if a != "name"]) \
        if isinstance(cur, dict) else None

    def mutate(c):
        c[name] = ([first] if first is not None else list(c[name])) + [new]
    return mutate, (f"{title}: another server, {new['name']} at {url}, its secrets in "
                    + ", ".join(new[key] for key, _s in MANY_ENV_FIELDS[name])
                    + (" (the one already there stays as it is, named " + name + ")" if first is not None else ""))


def integration_server_mutation(f, cfg):
    """one server's row on a list card (several Bazarrs, SABnzbds or NZBGets): its SERVER_FIELDS only (address,
    folders; Bazarr's libraries and lowest score), every other key of it and every other server kept"""
    name, title, confs, i, sv = _many_server(f, cfg)
    raw = cfg[name][i]
    new = json.loads(json.dumps(raw))
    changed = []
    for key, kind, label, lim in SERVER_FIELDS[name]:
        if key not in f:
            continue
        v = _edit_value(kind, f.get(key), label, lim, _edit_get(new, key))
        if _edit_get(new, key) != v:
            _edit_set(new, key, v)
            changed.append(key)
    if name == "bazarr" and f.get("libshown") == "1":
        libs = many_libs(f, cfg, "lib") or None
        if new.get("instances") != libs:
            _edit_set(new, "instances", libs)
            changed.append("instances")
    if not new.get("url"):
        raise ValueError(f"{title} {sv['name']}: the address can't be left blank. To take it out, press Remove "
                         "this server…")
    if "url" in changed and new["url"] in {str(x.get("url") or "").rstrip("/") for k, x in enumerate(confs) if k != i}:
        raise ValueError(f"{title}: {new['url']} is already another of its servers")
    if not changed:
        raise NothingToSave()

    def mutate(c):
        c[name][i] = new
    return mutate, f"{title} {sv['name']}: {', '.join(changed)}"


def integration_server_remove_mutation(f, cfg):
    """Remove this server… on a list card: that one server out of the list (a list of one stays a list); the last one
    is taken out with Remove X… instead. Its saved keys that nothing else names go too (the handler: keys_going_after)"""
    name, title, confs, i, sv = _many_server(f, cfg)
    if len(confs) < 2:
        raise ValueError(f"{title} {sv['name']} is the only one: press Remove {title}… to take it out")

    def mutate(c):
        del c[name][i]
    return mutate, f"{title} {sv['name']} removed from the config"


def integration_mutation(f, cfg):
    """Settings → Integrations: one block's fields from the form -> (mutate, what). Only the block's listed fields
    are read; every other key stays. A block holding a list (several Bazarrs) is edited in the config file."""
    name = f.get("block", "")
    if name not in INTEGRATION_EDITORS:
        raise ValueError("no such block")
    title, fields = INTEGRATION_EDITORS[name]
    cur = cfg.get(name)
    if cur is not None and not isinstance(cur, dict):
        raise ValueError(f"{title} is several servers: change each one in its own row on the card")
    # 1.0.5: a media server card's own small forms send only their part: its libraries (Save libraries…) or its
    # variable's name (How does it log in? → Advanced); every other field stays as it is
    part = f.get("part")
    if part not in (None, "", "sections", "login") or (part and name not in MS_SECTION_CARDS):
        raise ValueError("no such part of the card")
    if part:
        if not isinstance(cur, dict) or not cur.get("url"):
            raise ValueError(f"{title}: save its address first")
        fields = [x for x in fields if x[1] == ("sections" if part == "sections" else "env")]
        if part == "sections" and isinstance((cur or {}).get("sections"), dict):
            raise ValueError(f"{title}: its libraries are set per library in the config file; change them there")
    new = json.loads(json.dumps(cur or {}))
    changed = []
    for key, kind, label, lim in fields:
        if (name, key) in WRITER_SWITCH_KEYS:           # never; the list above is checked by a test too
            raise ValueError(f"{label} turns a writer on: use its own button")
        if kind == "bool":
            raw = f.get(key, "default")
        elif key in f:
            raw = f.get(key)
        elif part == "sections" and kind == "sections":
            raw = ""                                     # Save libraries…: the ticked ones are the whole list
        else:
            continue                                     # a field the form didn't send stays as it is
        if kind in ("list", "names", "sections"):
            # names ticked from "seen in your queues" (or a library the last check read) come as <key>~0, <key>~1,
            # ...: added to the typed list
            picks = [str(f[k]) for k in sorted(f) if re.match(rf"^{re.escape(key)}~\d{{1,2}}\Z", str(k))]
            raw = "\n".join([str(raw or "")] + picks)
        v = _edit_value(kind, raw, label, lim, _edit_get(new, key))
        if (name, key) == ("plex", "watch_history") and v:
            v = None                 # on is what it does unset: a version before 1.2.8 refuses a config that has the key
        if _edit_get(new, key) != v:
            bad = arrtool.unknown_languages(v or []) if (name, key) == ("sub_audit", "languages") else []
            if bad:
                raise ValueError(f"{label}: {', '.join(bad)[:200]} isn't a language this check knows. Write it as Radarr "
                                 "does (Portuguese, Spanish), or its three-letter code")
            _edit_set(new, key, v)
            changed.append(key)
    filled = False
    if name in DEFAULT_KEY_ENV and new.get("url") and not new.get("api_key_env"):
        # the config check needs a variable name beside the address: a blank field gets the name its placeholder
        # shows (env_placeholder), the same one the wizard gives
        # R3: or the next one nothing else uses, so the owner never has to pick one
        new["api_key_env"] = free_key_env({k: v for k, v in cfg.items() if k != name},
                                          env_placeholder(name, "api_key_env"))[0]
        filled = True
        if "api_key_env" not in changed:
            changed.append("api_key_env")
    if not changed:
        raise NothingToSave()
    if name in MS_SECTION_CARDS and "sections" in changed:
        # a library Leaving Soon puts its collection in stays: its run would stop on a library not listed here
        for ref, insts in sorted(ms_ls_used(cfg, name, spelled=True).items()):
            if _sections_has((cur or {}).get("sections"), ref) and not _sections_has(new.get("sections"), ref):
                raise ValueError(f"{title}: {ref} is Leaving Soon's library for {', '.join(insts)}: keep it ticked, "
                                 "or take it out of Leaving Soon first (Settings → Rules → Leaving Soon)")
    slow_ = ("slow_days", "slow_min_kbps", "slow_max_hours")
    if name == "queue_clean" and _edit_get(new, "categories.slow") is True and not any(new.get(k) for k in slow_) and \
            set(changed) & {"categories.slow", *slow_}:
        # 1.3.0 (F3-5): it would be on and never find one (a config that already is so can still save its other rules)
        raise ValueError("Remove: slow needs a limit, or nothing counts as slow: fill in Slow: time left over (days), Slow: under "
                         "(KB/s) or Slow: not done after (hours), or leave slow off")
    # one variable, one consumer: a key saved for it would go to every address that names it
    block_key_env_check(cfg, name, cur, new, changed, filled)
    if any(k == "url" for k, *_ in fields) and not new.get("url"):
        if isinstance(cur, dict) and cur.get("url"):
            raise ValueError(f"{title}: the address can't be left blank. To take {title} out of the config, press "
                             f"Remove {title}… on its card")
        raise ValueError(f"{title}: an address first")
    if name in DL_CARD_KINDS and new:
        # arrtool's own rules for the block (an scgi:// rTorrent needs its port and takes no login), said here before
        # the confirm page rather than by the model check after it
        errs = arrtool.dl_client_conf_errors({name: new})
        if errs:
            raise ValueError(f"{title}: {errs[0]}")

    def mutate(c):
        if new:
            c[name] = new
        else:
            c.pop(name, None)
    what = f"{title}: {', '.join(changed)}"
    if name in MS_SECTION_CARDS and changed == ["sections"]:
        was, now_ = ((cur or {}).get("sections") or []), new.get("sections") or []
        what = (f"{title}: libraries the date fix may change: {', '.join(map(str, now_)) or 'none'} (was: "
                f"{', '.join(map(str, was)) or 'none'}). It changes dates there only once it is on (Settings → "
                "Schedule)")
    return ls_keep_servers(cfg, name, mutate, what)


def ls_keep_servers(cfg, name, mutate, what, removing=False):
    """a media server's Save… or Remove… never moves a Leaving Soon library to another server without a word. A
    library with no "server" of its own follows arrtool.ls_default_server, which changes when Plex, Jellyfin or Emby
    is added or removed: each such library gets the server it uses now written into the config by the same save, and
    the confirm page names it. Libraries on a removed server are named as stopping. -> (mutate, what)"""
    if name not in arrtool.LS_SERVERS:
        return mutate, what
    ls = cfg.get("leaving_soon") if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    libs = {n: v for n, v in libs.items() if not str(n).startswith("_") and isinstance(v, dict)}
    if not libs:
        return mutate, what
    after_cfg = json.loads(json.dumps(cfg))
    mutate(after_cfg)
    before = {n: arrtool.ls_lib_server(cfg, v) for n, v in libs.items()}
    after = {n: arrtool.ls_lib_server(after_cfg, v) for n, v in libs.items()}
    keep = sorted(n for n in libs if before[n] != after[n])          # only a library without its own server moves
    stop = sorted(n for n in libs if removing and before[n] == name)
    if keep:
        def pinned(c, mutate=mutate):
            mutate(c)
            for n in keep:
                lib = ((c.get("leaving_soon") or {}).get("libraries") or {}).get(n)
                if isinstance(lib, dict) and not lib.get("server"):
                    lib["server"] = before[n]
        mutate = pinned
        stay = [n for n in keep if n not in stop]
        if stay:
            what += "; Leaving Soon: " + "; ".join(
                f"{n} stays on {arrtool.LS_LABEL.get(before[n], before[n])}" for n in stay) + \
                " (its media server is saved in its settings, so this change doesn't move its collection)"
    if stop:
        what += (f"; Leaving Soon libraries on {arrtool.LS_LABEL[name]} stop: {', '.join(stop)} (pick another media "
                 "server for them on Settings → Rules → Leaving Soon, and their collection there is left as it is)")
    return mutate, what


def typed_card_values(block, f):
    """{field: text} of one Integrations card's post, for showing it again after a refusal. Never a secret: a
    Variable field is kept only when it is a variable name; an address only with no '@' or '?' in it (no login or
    token can ride along); the rest only as plain short text."""
    if block not in INTEGRATION_EDITORS or not isinstance(f, dict):
        return {}
    out = {}
    for key, kind, _label, _lim in INTEGRATION_EDITORS[block][1]:
        if key not in f:
            continue
        raw = str(f.get(key) or "").strip()
        if kind == "env":
            ok = not raw or (ENV_FIELD_RX.match(raw) and arrtool._ENV_NAME.match(raw) and not arrtool._ENV_DENY.match(raw))
        elif kind in ("url", "rpc_url"):
            ok = len(raw) <= 500 and not re.search(r"[@?\s]", raw)
        elif kind == "bool":
            ok = raw in ("", "default", "on", "off")
        elif kind == "int":
            ok = bool(re.match(r"^-?\d{0,9}\Z", raw))
        else:
            ok = len(raw) <= 4000 and not any(ord(ch) < 32 and ch not in "\r\n" for ch in raw)
        if ok:
            out[key] = raw
    return out


def integration_remove_mutation(f, cfg):
    """Remove X… on an Integrations card: takes that one block out of the config (the same config save: confirm page,
    model check, the old file kept in state/config-backups, the service log line). The block's saved keys that no
    other block names are removed from secrets.json after the save (the handler: block_keys_going, then
    wizard_drop_unused_keys; the confirm page names them). Never a Rules block (those have no address to remove)."""
    name = f.get("block", "")
    if name not in INTEGRATION_EDITORS or name in INTEGRATION_RULES:
        raise ValueError("no such integration")
    title = INTEGRATION_EDITORS[name][0]
    if cfg.get(name) in (None, {}, []):
        raise ValueError(f"{title} is not in the config: nothing to remove")

    def mutate(c):
        c.pop(name, None)
    return ls_keep_servers(cfg, name, mutate, f"{title} removed from the config"
                           + INTEGRATION_REMOVE_SWITCH.get(name, ""), removing=True)


# what happens to a block's writer switch when Remove… takes the block out (said on its confirm page)
INTEGRATION_REMOVE_SWITCH = {
    "qbit": " (the torrent buttons switch stays as it is: it covers every torrent client)",
    "transmission": " (its buttons switch goes with it)",
    "deluge": " (its buttons switch goes with it)",
    "rtorrent": " (its buttons switch goes with it)",
    "plex": " (the Plex jobs then stop reading it: turn them off on Settings → Schedule)",
}


# Settings → Integrations: the cards in groups, and one plain line each on what the block is for
INTEGRATION_GROUPS = (("Download clients", ("qbit", "transmission", "deluge", "rtorrent", "sab", "nzbget")),
                      ("Media servers", ("plex", "jellyfin", "emby")),
                      ("Other apps", ("tautulli", "seerr", "bazarr", "prowlarr")),
                      ("Rules", ("queue_clean", "leaving_soon")),
                      # 1.0.5 (D105): on the Rules tab too, under their own heading
                      ("Files and checks", ("quarantine", "integrity_scan", "detect_deletions", "fleet",
                                            "watch_audit", "sub_audit")))
# the groups the Rules tab shows (the rest are Integrations')
RULES_GROUPS = ("Rules", "Files and checks")
# what a whole group of cards gives, said once above its cards (each card then says only what is its own)
INTEGRATION_GROUP_WHAT = {
    "Download clients": "A torrent client gives queue checks, cross-seed safety and its torrent buttons (off until "
                        "you turn them on). A Usenet client gives Usenet checks, and the upgrade search waits while "
                        "it is busy.",
    "Media servers": "Each keeps the date added on upgrades, reads watch history and holds Leaving Soon's collection.",
    # S20: Settings → Schedule as a link (an Html line, kept as is by _igwhat)
    "Files and checks": Html("The limits of the checks that run on <a href='/settings?tab=schedule'>Settings → "
                             "Schedule</a> and of the Quarantine buttons. Blank fields use the defaults shown."),
}


def _igwhat(title):
    """a settings group's one line under its heading: an Html line as it is, plain text escaped"""
    v = INTEGRATION_GROUP_WHAT[title]
    return v if isinstance(v, Html) else _e(v)
INTEGRATION_WHAT = {
    "qbit": "Torrents · an API key, or a user name and password.",
    "transmission": "Torrents · an RPC user name and password, if it asks for one.",
    "deluge": "Torrents · the Web UI password.",
    "rtorrent": "Torrents · through its web server's /RPC2, or scgi:// straight to it.",
    "sab": "Usenet · an API key.",
    "nzbget": "Usenet · a user name and password.",
    "plex": "A token · Tautulli adds every user's plays.",
    "jellyfin": "An API key · reads one user's view (the first administrator's unless you name one).",
    "emby": "An API key · the same fields as Jellyfin.",
    "tautulli": "Plex watch history of every user, for the upgrade search's order, storage ideas and Leaving Soon "
                "(without it, Leaving Soon counts only the plays of the Plex token's own account).",
    "seerr": "Requests: who asked for a title, so Leaving Soon keeps it.",
    "bazarr": "Subtitle checks.",
    "prowlarr": "Indexer health on Apps and Indexers, and its Test and Sync buttons.",
    "queue_clean": "How stuck downloads are sorted, and when they may be removed.",
    "leaving_soon": "The collection's name, the grace period, what happens after it, and each library's media server.",
    "quarantine": "How many files a Quarantine… press may move, and how long they wait before they may be emptied.",
    "integrity_scan": "How many files a run checks, and how long each may take.",
    "detect_deletions": "How many titles a run may refresh.",
    "fleet": "When the Apps check calls a drop in files or a failing indexer a problem.",
    "watch_audit": "When a title counts as unwatched or rewatched.",
    "sub_audit": "The subtitle languages the subtitle check looks for.",
}
_PREFILL_RX = re.compile(r"[a-z_]{2,20}\Z")


_PREFILL_AT_RX = re.compile(r"[0-9]\Z")


def arr_words(name):
    """a library's name as a sentence says it: radarr → Radarr, sonarr → Sonarr, any other name as it is"""
    n = str(name or "")
    return {"radarr": "Radarr", "sonarr": "Sonarr"}.get(n, n)


def suggested_html(x):
    """where an address Look for apps found came from, when an arr named it: "Suggested from Radarr's download
    client", and the arr's own address when that one didn't answer from here (a container name, localhost). Never
    the client's login: only host, port, SSL and URL base are read from the arr"""
    if not isinstance(x, dict) or not x.get("via"):
        return ""
    what = "download client" if x.get("src") == "downloadclient" else "connections" if x.get("src") else None
    out = (f" <span class=sugg>Suggested from {_e(arr_words(x['via']))}'s {what}</span>" if what else
           f" <span class=mut>· named in {_e(x['via'])}</span>")
    says = x.get("arr_says")
    if isinstance(says, str) and says != x.get("address") and _url_ok(says):
        out += (f" <span class=mut>({_e(arr_words(x['via']))} names it <code>{_e(says)}</code>, which doesn't answer "
                "from here)</span>")
    return out


def _found_addresses(a):
    """a detect row's addresses that answered: [{address, version, via}] (an older result has only address)"""
    xs = [x for x in a.get("found") if isinstance(x, dict)] if isinstance(a.get("found"), list) else []
    if not xs and a.get("address"):
        xs = [{"address": a.get("address"), "version": a.get("version")}]
    return [x for x in xs if isinstance(x.get("address"), str) and _url_ok(x["address"])]


def detect_prefill(use, detected, at=None):
    """?use=<block>[&at=N] on Settings → Integrations: {block: address} when Look for apps found that block (its Nth
    address) and it isn't set up yet, else {}. The address comes from the detect result, never from the request."""
    if not isinstance(use, str) or not _PREFILL_RX.match(use) or use not in INTEGRATION_EDITORS:
        return {}
    if at is None or at == "":
        i = 0
    elif isinstance(at, str) and _PREFILL_AT_RX.match(at):
        i = int(at)
    else:
        return {}
    for a in (detected or {}).get("apps") or [] if isinstance(detected, dict) else []:
        if isinstance(a, dict) and a.get("block") == use and not a.get("configured"):
            xs = _found_addresses(a)
            return {use: xs[i]["address"]} if i < len(xs) else {}
    return {}


def _integration_found(v):
    """{block: detect row} from the last Look for apps"""
    d = v.get("detected")
    return {a["block"]: a for a in (d.get("apps") or [] if isinstance(d, dict) else [])
            if isinstance(a, dict) and a.get("block") in INTEGRATION_EDITORS}


# why a scan can't run with the static connection, in words, and where to change it
# a static connection: what this owner does first; the Unraid way (the Local method) after it, as a side note
# V16: the connection type in plain words, as its select names the two choices, said once
CONN_STATIC_WHY = ("{alt}: the connection type is Static (a fixed address per app), so it doesn't look for {what}. "
                   "On Unraid, switch it to Local (Unraid appdata folder): Settings → General → Connection.")
CONN_LINK = " <a href='/settings?tab=general#connection'>Set the connection →</a>"
APPDATA_MOUNT = "/host/appdata"          # where the Unraid template mounts the appdata share (seed_config's default)


def appdata_has_configs(path):
    """True when path is a folder with at least one <app>/config.xml in it (what local discovery reads)"""
    try:
        return os.path.isdir(path) and any(os.path.isfile(os.path.join(path, d, "config.xml"))
                                           for d in os.listdir(path)[:500])
    except OSError:
        return False


# 1.0.6 (M7): short enough that a phone's select shows the whole option
CONN_METHODS = (("static", "Static (a fixed address per app)"),
                ("local", "Local (Unraid appdata folder)"))
_APPDATA_RX = re.compile(r"/[A-Za-z0-9._ /-]{0,250}\Z")


def conn_static_why(what, alt):
    """the static connection's note in words: what to do here first, the Unraid way last"""
    return CONN_STATIC_WHY.format(what=what, alt=alt[:1].upper() + alt[1:])


def conn_static_line(alt):
    """K27: the static connection said in one linked line on a Settings tab (General → Connection explains it)"""
    return (f"Method is Static: {_e(alt)} (change it on <a href='/settings?tab=general#connection'>General → "
            "Connection</a>).")


def conn_static_html(what, alt, unraid=None):
    """the static connection's note, with a link to the place that changes it when the appdata share is mounted
    (Unraid's template; a Compose install without it isn't sent to a setting that doesn't apply)"""
    unraid = os.path.isdir(APPDATA_MOUNT) if unraid is None else unraid
    return _e(conn_static_why(what, alt)) + (CONN_LINK if unraid else "")


# where the Folders section lives (the Storage check, the integrity scan and quarantine link to it)
FOLDERS_HREF = "/settings?tab=general#folders"


def render_folders_form(v):
    """Settings → General → Folders: storage.path_map, the arrs' paths as this container sees them (read-only mounts),
    as each client's card has its own Folders. Saved like any other setting (confirm page, model check, a backup of
    the old file). The rest of the storage block (torrent_roots, video_ext, max_files) stays as it is."""
    sc = v.get("storage")
    if sc is not None and not isinstance(sc, dict):
        return ("<section id=folders><h2>Folders</h2><p class=mut>The config's storage block isn't the usual shape: "
                "edit it in the file.</p></section>")
    saved = (sc or {}).get("path_map") if isinstance((sc or {}).get("path_map"), dict) else {}
    pm = path_map_text(saved)
    sug = folder_suggestion(v.get("arr_roots") or [])
    media = container_has(MEDIA_MOUNT)
    text = sug if v.get("folders_suggest") and sug and media else pm
    if sug and media and sug != pm:
        tip = (f"<p class=help>From Radarr and Sonarr's root folders: <a class='btn small' href='/settings?tab=general&amp;"
               f"folders_suggest=1#folders'>Use the suggestion: {_e(sug)}</a>"
               + (" <span class=mut>(filled in below: press Save folders… to keep it)</span>" if text == sug else "") + "</p>")
    elif sug and not media:
        tip = (f"<p class=help>{MEDIA_MOUNT} isn't mounted in this container, so there is nothing to point "
               f"{_e(sug.split(' = ')[0])} at yet: on Unraid, Docker → optimizearr → Edit → Show more settings → "
               f"Media share (read-only) → the share that holds {_e(sug.split(' = ')[0])} (e.g. /mnt/user/media), "
               "Apply.</p>")
    else:
        tip = ""
    checks = ""
    if saved and text == pm:
        # K8: a folder this container can't see is amber, with the next step (the template's mount, or the line)
        checks = "<ul class=fcheck>" + "".join(
            f"<li><code>{_e(k)} = {_e(r)}</code>: " + ("<span class=ok>exists and is readable ✓</span>"
                                                     if container_readable(str(r)) else
                                                     f"<span class=warn>this container can't see {_e(r)}. Add it "
                                                     "to the template (Docker → optimizearr → Edit → Show more "
                                                     "settings → Media share (read-only)) or fix the right-hand "
                                                     "side.</span>") + "</li>"
            for k, r in list(saved.items())[:50] if not str(k).startswith("_")) + "</ul>"
    return ("<section id=folders><h2>Folders</h2><p class=mut>Where Radarr's and Sonarr's folders are inside this container. "
            "Storage, the File integrity scan and quarantine need this to read your files." +
            ("" if pm else " Until you set them, those three say they have nothing to read.") + "</p>"
            "<p class=help><span class=ln>Left: the folder as Radarr/Sonarr see it (their Root Folders, e.g. /data).</span> "
            f"<span class=ln>Right: the same folder here, under the Media share path ({MEDIA_MOUNT}).</span> "
            f"<span class=ln>Example: <code>/data = {MEDIA_MOUNT}</code></span></p>" + tip +
            "<form method=post action='/settings/config'><input type=hidden name=section value=storage_folders>"
            # E35: a short label, the sentence it was in the help line under it
            "<label>Folder paths <textarea name=storage_path_map rows=3 cols=50 "
            f">{_e(text)}</textarea>" + help_line(
                "One line per folder: Radarr/Sonarr's path = this container's path. "
                "Mount those folders read-only in the container. Blank takes the setting out.") +
            "</label>" + checks + _pw_field() + "<div class=saverow><button>Save folders…</button></div></form></section>")


_ROOT_RX = re.compile(r"/[^/\x00-\x1f]{1,120}")


def folder_suggestion(roots):
    """the arrs' root folders -> "/data = /host/media" when they all sit under one top folder, else "" """
    tops = set()
    for r in roots or []:
        m = _ROOT_RX.match(str(r).strip())
        if not m or m.group(0) in ("/", "/..", "/.") or ".." in str(r):
            continue
        tops.add(m.group(0))
    return f"{tops.pop()} = {MEDIA_MOUNT}" if len(tops) == 1 else ""


def fleet_arr_roots(svc):
    """the arrs' root folders as the last Apps check read them (no arr call from the service)"""
    inst = (svc.report("fleet") or {}).get("instances") or {} if hasattr(svc, "report") else {}
    out = []
    for i in inst.values() if isinstance(inst, dict) else []:
        m = i.get("matrix") if isinstance(i, dict) else None
        if isinstance(m, dict) and m.get("roots"):
            out += [r.strip() for r in str(m["roots"]).split(",") if r.strip()]
    return sorted(set(out))[:50]


def storage_folders_mutation(f, cfg):
    """Settings → General → Folders -> (mutate, what): storage.path_map only; the block's other keys stay. Blank
    takes path_map out (the whole block when nothing else is in it); arrtool's own check runs before the confirm"""
    cur = cfg.get("storage")
    if cur is not None and not isinstance(cur, dict):
        raise ValueError("Folders: the config's storage block isn't the usual shape: edit it in the file")
    pm = parse_path_map(f.get("storage_path_map"), "Folders")
    keep_too = "Folders: the storage block's other settings (torrent_roots, video_ext, max_files) need it. Take " \
               "them out of the file first, or keep a line here"

    def apply(st):
        """storage.path_map set in st (the block, edited in place: every other key, "_" comments and the key order
        stay) -> the block, or None when nothing is left in it"""
        if pm:
            old = st.get("path_map") if isinstance(st.get("path_map"), dict) else collections.OrderedDict()
            for k in [k for k in old if not str(k).startswith("_")]:
                del old[k]                           # the folders go, then the typed ones are added, in order
            old.update(pm)
            st["path_map"] = old
            return st
        st.pop("path_map", None)
        if [k for k in st if not str(k).startswith("_")]:
            raise ValueError(keep_too)
        return st or None                            # only "_" comment keys left: the block stays with them
    new = apply(json.loads(json.dumps(cur or {}), object_pairs_hook=collections.OrderedDict))
    errs = arrtool.storage_conf_errors({"storage": new}) if new else []
    if errs:
        raise ValueError(f"Folders: {errs[0]}")
    if (new or {}) == (cur or {}):
        raise NothingToSave()

    def mutate(c):
        st = c.get("storage")
        if st is not None and not isinstance(st, dict):
            raise ValueError("Folders: the config's storage block isn't the usual shape: edit it in the file")
        got = apply(st if isinstance(st, dict) else collections.OrderedDict())
        if got is not None:
            c["storage"] = got
        else:
            c.pop("storage", None)
    return mutate, ("the folders: " + "; ".join(f"{a} = {b}" for a, b in pm.items()) if pm else
                    "the folders: taken out (the Storage check then lists only what Radarr and Sonarr report)")


CONN_KEPT_CHECKS = (("conn_method", lambda x: x in dict(CONN_METHODS)),
                    ("conn_host", lambda x: 0 < len(x) <= 253 and bool(_HOST_RX.match(x.lower()))),
                    ("conn_appdata", lambda x: 0 < len(x) <= 250 and bool(_APPDATA_RX.match(x))))


def connection_kept_values(f):
    """a refused Connection form's method, server address and appdata folder (only values the form itself accepts)"""
    out = {}
    for key, ok in CONN_KEPT_CHECKS:
        val = str((f or {}).get(key) or "").strip()
        if val and ok(val):
            out[key] = val
    return out


def connection_kept_query(svc, f):
    """6.F7: a refused Connection form's values kept on the server (Service.keep_typed, like every other card's) ->
    the "&typed=<id>" that brings them back to the form; never the values themselves in the address"""
    k = svc.keep_typed("connection", f, connection_kept_values(f))
    return f"&typed={k}" if k else ""


def connection_kept(typed, err=""):
    """the Connection form's view keys from a refused save's values kept under an id this process handed out
    (Service.typed_for(id)["connection"], checked again), with the refusal's plain sentence to show at the form.
    Never read from the request's own query: a link can't pre-fill the form"""
    kept = connection_kept_values(typed if isinstance(typed, dict) else {})
    if kept.get("conn_method") and err:
        kept["conn_error"] = flash_err_parts(err)[0]
    return kept


def render_connection_form(v):
    """Settings → General → Connection: how Optimizearr finds the arrs. Saved like any other setting (confirm page,
    model check, a backup of the old file). Keys are never here. After a refused save the form comes back with the
    method and what was typed kept (conn_method, conn_host, conn_appdata) and the reason at its field (conn_error)."""
    cur = v.get("conn_method") or v.get("method") or "static"
    opts = list(CONN_METHODS) + ([(cur, f"{cur} (set in the config file)")] if cur not in dict(CONN_METHODS) else [])
    host = v.get("conn_host") if v.get("conn_host") is not None else v.get("host")
    appdata = v.get("conn_appdata") or v.get("appdata") or (APPDATA_MOUNT if appdata_has_configs(APPDATA_MOUNT) else "")
    err = ("<p class=bad id=conn-error role=alert><b>Not saved:</b> " + _e(v["conn_error"]) +
           (f" On Unraid: edit the Optimizearr container, add a Path with the host folder /mnt/user/appdata and the "
            f"container folder {_e(APPDATA_MOUNT)} (Read only), press Apply, then type {_e(APPDATA_MOUNT)} below."
            if "appdata" in str(v["conn_error"]).lower() and not appdata_has_configs(APPDATA_MOUNT) else "")
           + "</p>") if v.get("conn_error") else ""
    return ("<section id=connection><h2>Connection</h2><p class=mut>How Optimizearr finds Radarr and Sonarr.</p>"
            "<ul class=connhelp><li><b>Static:</b> you type each library's address on <a href='/settings?tab=libraries'>"
            "Settings → Libraries</a> and its key on <a href='/settings?tab=keys'>Settings → Keys</a>. It works on any "
            "server.</li>"
            "<li>With Static on Unraid, the upgrade search can't wait for the cache, the mover or a parity check.</li>"
            "<li><b>Local (Unraid):</b> reads each app's address and key from the appdata folder, so Radarr/Sonarr keys need "
            "nothing on Keys. It needs your Unraid server's IP and the appdata folder, below.</li>"
            "<li>The appdata folder is where Unraid keeps each container's own settings (/mnt/user/appdata on the "
            "server).</li></ul>" + err + "<form class=conn method=post "
            "action='/settings/config'><input type=hidden name=section value=connection><label>Method <select "
            "name=conn_method>" + "".join(f"<option value={_e(m)}{' selected' if m == cur else ''}>{_e(lbl)}</option>"
                                          for m, lbl in opts) + "</select></label>"
            "<label class=connlocal>Your Unraid server's IP <input name=conn_host size=20 maxlength=253 "
            f"value='{_e(host)}'>" + help_line(
                "Local only. The address Radarr and Sonarr's published ports answer on, e.g. 192.168.1.10. Discovery uses it "
                "with each port.") +
            "</label><label class=connlocal>Appdata folder <input name=conn_appdata size=30 maxlength=250 "
            f"value='{_e(appdata)}'>" + help_line(
                "Local only. The folder, as this container sees it, that holds each app's config folder. The Unraid "
                f"template mounts the appdata share read-only at {APPDATA_MOUNT}: type that unless you mounted it "
                "somewhere else.") + "</label>" + _pw_field() +
            "<div class=saverow><button>Save connection…</button></div></form></section>" + render_host_guards_form(v))


