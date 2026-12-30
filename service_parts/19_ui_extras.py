# ================================================================= UI and extras
# Find over every library (the audit's file snapshot), the episode grid, posters (/img/<lib>/<id>.jpg), Wanted and the
# calendar, readable job and check names, Turn on and run now (read-only jobs only, through the Settings save), rows a
# button comes back to (#r-<id>), phone sort pills, Plex now playing, the arr backup check and a few word fixes. Every
# arr, Plex or disk read here is an arrtool subprocess (the keys stay out of this process) or a report a job wrote.
ROW_FRAG_RX = re.compile(r"^r-[A-Za-z0-9_-]{1,80}\Z")
IMG_PATH_RX = re.compile(r"^/img/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/([1-9]\d{0,8})\.jpg\Z")
WANTED_BACK_RX = re.compile(r"^/wanted\?(lib=[A-Za-z0-9%._~-]{1,100}(&tab=(cutoff|calendar|gaps))?"
                            r"(&sort=(oldest|title))?(&page=[1-9]\d{0,3})?(&q=[A-Za-z0-9%._~-]{1,900})?|all=1(&tab=(cutoff|calendar))?"
                            r"(&sort=(oldest|title))?)\Z")
WANTED_TTL = 300               # seconds a library's Wanted lists are reused before arrtool reads them again
# 1.1.2: past WANTED_TTL a library's page 1 is still shown at once while one background read gets it again
WANTED_FAIL_TTL = 60           # seconds a failed Wanted read is kept (the every-library view doesn't wait on it again)
WANTED_FIND_MAX = 200          # rows a find shows
WANTED_QUEUE_FRESH = 6 * 3600  # seconds a queue report still says what is in the queue: an older one says nothing
WANTED_FIRST_WAIT = 110        # seconds the very first read (nothing to show yet) is waited for
# 1.1.2: the title page and Explain (one arrtool lookup at a time, for memory)
TITLE_TTL = 90                 # seconds a title page's title-info answer is reused (Read again reads it now)
# 1.1.3: a title whose last read took this long (a very long series) is shown from that read at once, with its age, while
# one background read gets it again; a quick one is just read. Past TITLE_STALE_MAX it is always read first
TITLE_SLOW_SECS = 1.0


class WantedDown(RuntimeError):
    """a library the last Apps check couldn't reach: Wanted and the title page don't wait on it. str(): the words
    ("radarr: not read (not answering at the last Apps check, 2 min ago)"); lib, down ({"at", "why"})"""

    def __init__(self, lib, down=None):
        self.lib, self.down = lib, down if isinstance(down, dict) else {}
        at = self.down.get("at")
        when = f", {rel_time(local_dt(at), datetime.datetime.now())}" if at and local_dt(at) else ""
        super().__init__(f"{lib}: not read (not answering at the last Apps check{when})")

    def title_words(self):
        """the title page's answer: the library, when the check found it down, and what to do"""
        at = self.down.get("at")
        when = f" ({rel_time(local_dt(at), datetime.datetime.now())})" if at and local_dt(at) else ""
        return (f"{self.lib} wasn't answering at the last Apps check{when}, so this title can't be read now. Nothing "
                "was sent.")


class WantedBatchStop(str):
    """the words for a library when the whole Wanted read of every library stopped (a time limit, busy, a STOP for
    the run): not that library's own failure, so the last Apps check isn't trusted again because of it (R2)"""
STORAGE_CACHE_IDLE = 900       # seconds storage-audit's file list stays in memory after a page last read it
STORAGE_INTERN = ("lib", "app", "codec", "video", "res", "hdr", "audio", "quality")
COMMAND_SENT_KEEP = 6 * 3600   # seconds a To fix row says "Search sent … ago"
POSTER_FN = lambda lib, item: False      # noqa: E731  the running Service's poster_exists(): a cached poster to show
COPIES_KEPT_FN = lambda inst, item, file: {}   # noqa: E731  the running Service's copies_kept()
TITLE_NAME_FN = lambda lib, item: None   # noqa: E731  the running Service's title_name(): "Heat (1995)" from the snapshot
NOW_PLAYING_FN = lambda wait=False: None  # noqa: E731  the running Service's now_playing(): Plex's sessions, cached

# one friendly name and one plain sentence for every job: Tasks and Settings → Schedule show the name first, the id
# (what the config and the logs use) second
JOB_BLURB = {
    "keep-fixed": ("Keep it fixed", "Only reads until you turn a Keep it fixed switch on. Then it makes that fix "
                                    "again by itself where the same problem comes back."),
    "early-fakes": ("Fake episode check", "Looks every half hour for episodes that were grabbed or imported before they air and are "
                                          "fakes by their size. It removes one only where you let it."),
    "sweep": ("Upgrade search", "Searches slowly for better copies of titles below their cutoff, paced for your "
              "indexers."),
    "verify": ("Config check", "Checks that the formats and scores in Radarr/Sonarr still match what this tool set up."),
    "drift": ("Edits in Radarr or Sonarr", "Looks for formats, scores or profiles edited in Radarr/Sonarr since the last "
              "apply."),
    "fleet": ("Apps check", "Reads every app's health, version and risky settings (the Apps page)."),
    "audit": ("Library audit", "Reads every file's name and score and finds the mis-scored ones."),
    "groups-report": ("New release groups", "Lists release groups grabbed lately that no rank knows yet."),
    "repair-imports": ("Repair imports", REPAIR_IMPORTS_DOES[0].upper() + REPAIR_IMPORTS_DOES[1:] + "."),
    "queue-clean": ("Queue cleaning", "Checks the download queues. Removes stuck or fake downloads only when you allow "
                    "it."),
    "upgrade-report": ("Upgrade report", "Lists what was upgraded in the last 30 days and titles that went round in "
                       "circles."),
    "import-check": ("Broken file check", "Looks at new files for no video, the wrong length or the wrong audio "
                     "language."),
    "trash-watch": ("TRaSH compare", "Only reads. Compares your release-group lists (low-quality groups, how x264 "
                    "groups rank) and a few format rules with the TRaSH Guides' current ones, and lists where they "
                    "differ or what changed. Nothing changes unless you stage a fix from its page."),
    "dict-watch": ("Dictionarry compare", "Only reads. Compares your release-group ranks with Dictionarry's database: "
                   "groups it bans that you rank, groups you call low quality that it ranks, and changes to its lists. "
                   "Nothing changes unless you stage a fix from its page."),
    "profile-templates": ("Profile templates", "Downloads TRaSH's and Dictionarry's ready-made quality profiles from "
                          "GitHub each run, for the Templates page. Sends nothing about your library. Stages nothing."),
    "backup": ("Format and profile backup", "Saves a weekly copy by default (on Sundays) of each library's "
               "formats, profiles, size limits, naming and settings, for Undo an apply to compare and restore. Apply takes its own copy first, so "
               "an apply can be undone with this off too. Only reads Radarr and Sonarr."),
    "search-report": ("Search report", "Sums up what the upgrade search looked for and what it keeps not finding."),
    "hdr-audit": ("4K HDR check", "Checks 4K files for an HDR format your players handle."),
    "group-audit": ("Release group check", "Finds files whose release group is stored wrong, or that are far "
                    "smaller than is usual for files like them."),
    "scorecard": ("Indexer scorecard", "Counts grabs, fakes and failures per indexer and release group."),
    "plex-check": ("Plex check", "Compares Plex with Radarr and Sonarr: missing items, old paths, lost watch state."),
    "plex-snapshot": ("Plex dates snapshot", "Records Plex's date added for every item, so an upgrade's date can be "
                      "put back."),
    "plex-addedat": ("Plex date fix", "Changes Plex: puts the original date added back on titles an app upgraded."),
    "sub-audit": ("Subtitle check", "Finds foreign-language titles with no subtitle in your language, and dubbed "
                  "ones."),
    "requests-audit": ("Requests check", "Finds requests in Seerr that never reached your media server."),
    "usenet-audit": ("Usenet check", "Reads SABnzbd's and NZBGet's history for failed or stuck downloads."),
    "storage-audit": ("Storage check", "Finds files stored twice and folders no app knows."),
    "watch-audit": ("Watch history ideas", "Suggests Keep this copy, Efficient and 4K changes from what people watch."),
    "leaving-soon": ("Leaving Soon sync", "Changes the Leaving Soon collection in Plex, Jellyfin or Emby."),
    "media-check": ("Jellyfin / Emby check", "Compares Jellyfin or Emby with Radarr and Sonarr."),
    "media-snapshot": ("Jellyfin / Emby dates snapshot", "Records Jellyfin's or Emby's date added for every item."),
    "media-addedat": ("Jellyfin / Emby date fix", "Changes Jellyfin or Emby: puts the original date added back "
                      "after upgrades."),
    "posters": ("Poster cache", "Only reads (it saves posters in this app's own folder). Copies posters from "
                                "Radarr and Sonarr so lists (Find, Wanted, Leaving Soon) show them beside each title. Off, those "
                                "lists show the title's initials, and a title's own page still gets its poster when "
                                "you open it. About 25 KB each."),
    "backup-check": ("Radarr and Sonarr backup check", "Opens each app's newest backup and checks its database can be read back."),
    "torrent-audit": ("Torrent check", "Reads the torrent clients for unregistered, done-seeding and "
                                       "orphaned torrents. Only reads. Any removal is a button you press."),
    "integrity-scan": ("File integrity scan", "Runs ffprobe on library files once each and lists the ones that "
                                              "fail to decode (only reads)."),
    "lidarr-report": ("Lidarr profiles", "Reads each Lidarr's quality profiles, size limits, Wanted totals and "
                                         "artists per profile, for Profiles → Lidarr. Only reads: Lidarr is never "
                                         "changed."),
    "load-report": ("RSS load report", "Shows how often each library checks its indexers for new releases and which "
                                       "ones grabbed nothing in 30 days."),
    "blocklist-report": ("Blocklist report", "Counts each library's blocklist by reason and finds good releases "
                                             "blocked only for being stalled or slow."),
    "removal-regret": ("Removal regret report", "Compares each queue-cleaning removal with what the title got "
                                                "later."),
    "detect-deletions": ("Deleted file check", "Asks Radarr/Sonarr to rescan titles whose files went missing, so "
                                               "they notice. A refresh only: it never deletes."),
    "hygiene-audit": ("Tags, import lists and new seasons", "Finds tags nothing uses, per import list how much of "
                                                            "what it added gets watched, and continuing series whose "
                                                            "next season won't be grabbed (only reads)."),
    "arr-settings": ("Radarr and Sonarr settings snapshot", "Keeps a copy of Radarr's and Sonarr's download clients, indexers, "
                                              "lists, connections, folders and host settings (never a password or key) and "
                                              "lists what changed since the last run (only reads)."),
    "mover-pause": ("Pause torrents for the mover", "Changes the torrent clients whose "
                                                    "buttons are on: stops the seeding torrents on the cache "
                                                    "shortly before the Unraid mover runs, and starts exactly those "
                                                    "again once it is done."),
    "qbit-tag": ("Tag torrents by tracker", "Adds each torrent's tracker tag in the torrent "
                                            "client (not Deluge or rTorrent: no tags), as qbit_manage's tag by "
                                            "tracker does. Report only until its tick on Settings → Schedule "
                                            "is ticked. Undo on To fix."),
    "qbit-signals": ("Tag dead and unlinked torrents", "Tags torrents that look dead, have no library hardlink or "
                                                       "whose tracker fails, in the torrent client (not "
                                                       "Deluge or rTorrent: no tags). Tags only. Report only "
                                                       "until its tick on Settings → Schedule is ticked. Undo "
                                                       "on To fix."),
    "qbit-category": ("Move finished torrents' category", "Moves finished, imported torrents to the category your "
                                                          "rules name (Settings → Rules → Torrent jobs), "
                                                          "never a shared one. Report only until its tick on "
                                                          "Settings → Schedule is ticked. Undo on To fix."),
    "indexer-retest": ("Test failing indexers again", "When failing indexers hold up a library's upgrade search, asks "
                                                      "Radarr or Sonarr to test them again. Report only until its tick "
                                                      "on Settings → Schedule is ticked."),
    "space-pause": ("Pause torrents when space is low", "Changes the torrent clients whose buttons are "
                                                         "on: stops the torrents downloading while "
                                                         "free space is below your floor, and starts exactly those "
                                                         "again once it is back."),
}


# 1.0.5: what each Schedule row says, in one place. Fixed strings written here; a page or setting is a [[key|label]]
# marker that marked_html turns into a link after escaping (keys: SCHEDULE_LINKS, fix:<area>, job:<job>, log:<job>,
# g:<anchor> for a section of the guide on GitHub). Tasks and logs and the setup wizard show the same sentence as plain
# text (JOB_BLURB below keeps the label and swaps in the words without the markers). "Reads only." or "Changes things:"
# first, then what it looks at, what it does when it finds something and where to see it.
SCHEDULE_LINKS = {
    "catmoves": "/settings?tab=rules&open=category_moves#category-moves",
    "integ": "/settings?tab=integrations", "queue": "/queue", "apps": "/apps", "trash": "/trash", "dict": "/dict",
    "templates": "/templates", "media": "/media", "plex": "/media?server=plex", "indexers": "/indexers",
    "storage": "/storage", "upgrades": "/upgrades", "search": "/search", "leaving": "/leaving-soon",
    "lssteps": "/leaving-soon#ls-steps", "mism": "/mismatches", "backups": "/backups", "lidarr": "/profiles/lidarr",
    "activity": "/activity", "status": "/", "folders": "/settings?tab=general#folders",
    "qrules": "/settings?tab=rules&open=queue_clean#int-queue_clean",
    "rssload": "/indexers#rss-load", "blrep": "/queue#q-blrep", "regret": "/queue#q-regret",
    "keepfixed": "/settings?tab=rules&open=keep_fixed#int-keep_fixed",
}
SCHEDULE_GUIDES = {         # g:<key> -> (doc, anchor): the heading's GitHub anchor; a test checks each exists
    "tag": ("download-clients.md", "scheduled-tracker-tags-qbit-tag"),
    "signals": ("download-clients.md", "signal-tags-qbit-signals"),
    "category": ("download-clients.md", "category-moves-qbit-category"),
    "mover": ("download-clients.md", "mover-pause-unraid"),
    "space": ("download-clients.md", "pause-torrents-when-space-is-low-space-pause"),
}
JOB_WORDS = {
    "sweep": "Changes things: asks Radarr and Sonarr, a few titles at a time all day, to search for a better copy "
             "(titles under their profile's cutoff, which is the quality it stops upgrading at, x264 files, x265 "
             "files below their best rank). When one is found Radarr/Sonarr downloads it and replaces your file. What it "
             "has searched is on [[search|Upgrade search]].",
    "verify": "Only reads. Re-checks that the formats and scores in Radarr and Sonarr still work the way this app set "
              "them (Radarr/Sonarr's own name parser, the rank rules, and a plan that would change nothing). A failure "
              "shows on [[status|Status]] under Broken now.",
    "drift": "Only reads. Compares each app's custom formats, scores and profiles with what this app last applied and "
             "lists edits made in Radarr/Sonarr since, under [[fix:drift|To fix → Edits in Radarr or Sonarr]].",
    "fleet": "Only reads. Reads each app's health messages, version and risky settings and reports what is new, on "
             "[[apps|Apps]].",
    "audit": "Only reads. Reads every library file's name and checks it scores the way its rank says, then lists the "
             "ones that score wrong, with the cause, on [[mism|Mis-scored files]]. Renaming is a button you press "
             "there. It also lists unmonitored titles well under their profile's until score under "
             "[[fix:unmonitored|To fix → Unmonitored but upgradable]], and monitored ones nothing would replace "
             "under [[fix:at-quality|To fix → At your quality and still monitored]].",
    "groups-report": "Only reads. Lists release groups in recent grabs that no rank in this app knows yet, so you can "
                     "place them, under [[fix:newgroups|To fix → New release groups to place]].",
    "repair-imports": "Changes things: for recent imports that lost their release group, sets the group in Radarr or "
                      "Sonarr and renames the file, in every library that isn't Read only. Each change is listed on "
                      "the [[activity|Activity log]].",
    "queue-clean": "Only reads unless you tick the box below. Checks Radarr and Sonarr's download queues for stuck, fake or "
                   "failed downloads and lists them on [[queue|Queue]]. Ticked, it removes them.",
    "upgrade-report": "Only reads. Lists what was upgraded in the last 30 days and the titles that keep being replaced "
                      "with worse copies or swapped back and forth, under [[fix:loops|To fix → Replaced with worse, or back and forth]].",
    "import-check": "Only reads. Checks the media info each app stored for every file and flags ones that look "
                    "broken: no runtime, cut short, no audio track, far too small for its resolution, a picture "
                    "size that doesn't match its label, or audio in an unexpected language. They are listed under "
                    "[[fix:import|To fix → Files that look broken]]. The file itself is never touched.",
    "trash-watch": "Only reads. Compares your release-group lists (low-quality groups, how x264 groups rank) and a "
                   "few format rules with the TRaSH Guides' current ones, and lists where they differ or what "
                   "changed. Nothing changes unless you stage a fix from its page.",
    "dict-watch": "Only reads. Compares your release-group ranks with Dictionarry's database: groups it bans that you "
                  "rank, groups you call low quality that it ranks, and changes to its lists. Nothing changes unless "
                  "you stage a fix from its page.",
    "search-report": "Only reads. Sums up what the upgrade search has been looking at: how big each list is, titles it "
                     "skipped, and titles it searched again and again while nothing better came in. It asks no "
                     "indexer anything. Shown under [[fix:search|To fix → Searched again and again]].",
    "hdr-audit": "Only reads. Looks at your 4K files for HDR trouble: a file with no HDR "
                 "(a note: it can't tell whether an HDR release exists), an HDR format many players handle badly, or a file labeled 4K that isn't. Listed "
                 "under [[fix:hdr|To fix → 4K HDR]].",
    "group-audit": "Only reads. Finds files whose release group Radarr/Sonarr stored wrong or not at all although the file "
                   "name shows it ([[fix:group|To fix → Release group stored wrong]]), and files far smaller "
                   "than is usual for files like them: their own show, or the group's similar titles "
                   "([[fix:size|To fix → Files far smaller than usual]]).",
    "scorecard": "Only reads. Counts, for each indexer and release group, how many grabs were imported, failed or "
                 "turned out fake. The counts are on [[indexers|Indexers]]. Groups that keep sending fakes are under "
                 "[[fix:lqcand|To fix → Groups that keep sending fakes]].",
    "plex-check": "Only reads. Compares Radarr and Sonarr with Plex: files Plex doesn't have, old paths after a rename, "
                  "duplicates, items Plex couldn't match, and watched marks that were lost. Listed under "
                  "[[fix:plex|To fix → Media server out of step with Radarr and Sonarr]].",
    "plex-snapshot": "Only reads. Records the date Plex shows each movie and episode as added, so [[job:plex-addedat|"
                     "Plex date fix]] can put it back after an upgrade. Stored in this app's own folder. Nothing in "
                     "Plex changes.",
    "plex-addedat": "Changes things in Plex: when an app replaces a file with an upgrade, Plex shows the title as "
                    "newly added. This sets its date added back to the original one recorded by [[job:plex-snapshot|"
                    "Plex dates snapshot]], and nothing else. Undo: [[plex|Media servers → Plex]] or the "
                    "[[activity|Activity log]] → this run → Undo this run…",
    "sub-audit": "Only reads. Finds foreign-language titles that have no subtitle in your language, titles that are "
                 "dubbed instead of in the original language, and Bazarr (the subtitle app) problems. Listed under "
                 "[[fix:subs|To fix → Foreign-language titles with no subtitle in your language]].",
    "requests-audit": "Only reads. Checks each open request in Seerr (the request app) and says why it isn't in your "
                      "media server yet. Listed under [[fix:requests|To fix → Requests not in your media server "
                      "yet]].",
    "usenet-audit": "Only reads. Reads SABnzbd's and NZBGet's history for failed or stuck downloads and lists them "
                    "under [[fix:usenet|To fix → Usenet]]. It changes nothing in those apps.",
    "storage-audit": "Only reads. Finds titles kept in two libraries and the space each codec uses. With "
                     "[[folders|Settings → General → Folders]] filled in, it also walks your folders for files no app "
                     "knows and downloads kept beside their library copy. Results: [[storage|Storage]] and "
                     "[[fix:storage|To fix → Duplicates, disk used twice and files in no app]]. It never deletes, moves or renames "
                     "anything.",
    "watch-audit": "Only reads. Uses what people watched (from Tautulli, or Jellyfin's or Emby's own play data) to "
                   "suggest Keep this copy, Efficient and 4K changes. They wait under [[fix:watch|To fix → Storage "
                   "ideas from watch history]] until you stage one.",
    "leaving-soon": "Changes things in your media server: puts the titles Leaving Soon picked into a collection in "
                    "Plex, Jellyfin or Emby. It deletes nothing. That is a separate button on [[leaving|Leaving "
                    "Soon]]. Undo: the [[activity|Activity log]] → this run → Undo this run…",
    "media-check": "Only reads. Compares Radarr and Sonarr with Jellyfin or Emby: files it doesn't have, old paths after a "
                   "rename, duplicates, items it couldn't match, and watched marks that were lost. Listed under "
                   "[[fix:plex|To fix → Media server out of step with Radarr and Sonarr]].",
    "media-snapshot": "Only reads. Records the date Jellyfin or Emby shows each item as added, so [[job:media-addedat|"
                      "Jellyfin / Emby date fix]] can put it back after an upgrade. Stored in this app's own folder. "
                      "Nothing in your media server changes.",
    "media-addedat": "Changes things in Jellyfin or Emby: when an app replaces a file with an upgrade, the title looks "
                     "newly added. This sets its date added back to the original one recorded by [[job:media-snapshot|"
                     "Jellyfin / Emby dates snapshot]]. Undo: the [[activity|Activity log]] → this run → Undo this "
                     "run…",
    "torrent-audit": "Only reads. Reads your torrent clients and lists torrents worth tidying: ones whose tracker says "
                     "they are gone (unregistered), ones done seeding, ones no app knows (orphans), and torrents that "
                     "share files (cross-seeds). It removes nothing: each removal is a button you press under "
                     "[[fix:torrents|To fix → Torrent clients: torrents to tidy]].",
    "integrity-scan": "Only reads. Opens library files with ffprobe (a video-info tool), a batch a run, newest imports "
                      "first, and remembers each one it checked. Files with no duration or with decode errors are "
                      "listed under [[fix:decode|To fix → Files that won't play]], each with a Replace file… button "
                      "you press. One that won't open is listed there to look at yourself.",
    "backup-check": "Only reads. Opens each app's newest own backup and checks its database can be read back. "
                    "Radarr and Sonarr's backups are listed on [[backups|Undo an apply]]. A backup that fails the check is a "
                    "problem on [[status|Status]].",
    "profile-templates": "Only reads. Downloads TRaSH's and Dictionarry's ready-made quality profiles from GitHub each "
                         "run, for [[templates|Profiles → Templates]]. Sends nothing about your library and stages "
                         "nothing.",
    "backup": "Doesn't change Radarr and Sonarr: saves a copy of each library's formats, profiles and naming each week, in "
              "this app's own folder, for [[backups|Undo an apply]] to compare and restore. Apply takes its own copy "
              "first, so Undo works with this off too.",
    "hygiene-audit": "Only reads. Finds tags nothing uses ([[fix:tags|To fix → Tags nothing uses]]), how much of what "
                     "each import list added gets watched ([[fix:lists|To fix → Import lists]]), and continuing "
                     "series whose next season won't be grabbed ([[fix:seasons|To fix → New seasons that won't be "
                     "grabbed]]).",
    "detect-deletions": "Changes things: when a library has fewer files than at the last run (they were deleted "
                        "outside Radarr/Sonarr), tells that app to refresh the title so it notices. A refresh only, at "
                        "most 20 a run. In a Read only library it only lists them. It never deletes anything.",
    "mover-pause": "Changes things in your torrent clients: shortly before the Unraid mover starts, stops the seeding "
                   "torrents whose files are on the cache (the mover can't move files a running torrent holds open), "
                   "and starts exactly those again when it is done. If one stays stopped, start it from [[fix:"
                   "torrents|To fix → Torrent clients: torrents to tidy]]. [[g:mover|Guide ↗]]",
    "qbit-tag": "Only reads until you tick the box below. Ticked, it gives each torrent a tag with its tracker's host "
                "name (so you can sort and filter by tracker) in every torrent client that has tags. It never removes a "
                "tag. Deluge and rTorrent have none. [[g:tag|Guide ↗]]",
    "qbit-signals": "Only reads until you tick the box below. Ticked, it tags torrents worth a look, in the torrent clients that have tags: dead (no seeders, or the tracker says it is gone, several checks in a row), noHL "
                    "(\"unlinked\": finished a day or more ago and no copy of its files in your library, so nothing "
                    "shares its space), and tracker error (no tracker works). It only tags. Nothing is stopped or "
                    "removed. [[g:signals|Guide ↗]]",
    "qbit-category": "Only reads until you tick the box below. Ticked, it moves finished torrents that no app still has "
                     "in its queue into the category your rules name (for example radarr to radarr-seeding), so they "
                     "keep seeding outside Radarr/Sonarr's category. It skips torrents whose files another torrent shares. "
                     "Not for Transmission, which has no categories. [[g:category|Guide ↗]]",
    "space-pause": "Changes things in your torrent clients: while free disk space is below your floor, stops the "
                   "torrents that are downloading, and starts exactly those again when space is back. It never "
                   "touches Usenet downloads. If one stays stopped, start it from [[fix:torrents|To fix → Torrent "
                   "clients: torrents to tidy]]. [[g:space|Guide ↗]]",
    "indexer-retest": "Only reads until you tick the box below. Radarr and Sonarr leave an indexer alone for a while after "
                      "it fails, and the upgrade search waits while too many of a library's indexers are left alone. "
                      "Ticked, this asks Radarr or Sonarr to test that library's indexers again once Prowlarr is "
                      "ready: one that passes is used again at once. At most one test an hour a library. The result is "
                      "on [[status|Status]] and [[indexers|Indexers]].",
    "arr-settings": "Only reads. Keeps a copy of each app's download clients, indexers, import lists, connections, "
                    "folders and host settings (never a password or key) and lists what changed since the last run, "
                    "under [[fix:settings|To fix → Settings changed in Radarr/Sonarr]].",
    "lidarr-report": "Only reads. Reads each Lidarr's quality profiles, size limits, Wanted totals and artists per "
                     "profile, for [[lidarr|Profiles → Lidarr]]. Lidarr is never changed.",
    "load-report": "Only reads. Counts how often each library checks its indexers for new releases (RSS) and what it "
                   "grabbed in 30 days, and names the idle ones, where you can turn RSS off in Radarr/Sonarr. Shown on "
                   "[[rssload|Indexers → RSS load per library]].",
    "blocklist-report": "Only reads. Counts each library's blocklist by reason (queue cleaning's own, or Radarr/Sonarr's), "
                        "flags entries from indexers you no longer have and good releases blocked only for being stalled or slow. "
                        "Unblocking is yours to do. Shown on [[blrep|Queue → Blocklist, by reason]].",
    "removal-regret": "Only reads. Compares each download queue cleaning removed with what the title got later, and "
                      "lists removals that were better, so you can loosen a rule that costs you good copies. Shown on "
                      "[[regret|Queue → Removals you might regret]].",
    "early-fakes": "Only reads until you turn removals on. It looks for episodes that came over a day before they air and whose "
                   "size proves them fakes. A new one leaves the queue at "
                   "once while [[job:queue-clean|queue cleaning]] removes downloads. One that was imported already is listed on "
                   "[[fix:queue|To fix]], and removed by itself only once you turn that on under [[qrules|Settings → Rules → Queue "
                   "cleaning rules]]. With Sonarr's webhook set to On Grab it also looks 40 and 100 seconds after each grab.",
    "keep-fixed": "Only reads until you turn a switch on under [[keepfixed|Settings → Rules → Keep it fixed]]: each "
                  "dry run lists what it would change. Turned on, it makes that one fix again by itself where the "
                  "same problem comes back, at most a capped number a run, each change listed with its undo on "
                  "[[apps|Apps]] → Changed from this page and the [[activity|Activity log]].",
}
_MARKER_RX = re.compile(r"\[\[([a-z0-9:_-]+)\|([^\]]+)\]\]")


def marker_href(key):
    """a marker's key -> (url, is the guide on GitHub), or (None, False) for a key nothing serves"""
    if key in SCHEDULE_LINKS:
        return SCHEDULE_LINKS[key], False
    kind, _, rest = key.partition(":")
    if kind == "fix" and rest in FIX_AREAS:
        return f"/fix?area={rest}", False
    if kind == "job" and schedule_job_known(rest):
        return schedule_url(rest), False
    if kind == "log" and schedule_job_known(rest):
        return page_url("/system/logs", job=rest), False
    if kind == "g" and rest in SCHEDULE_GUIDES:
        doc, anchor = SCHEDULE_GUIDES[rest]
        return f"{REPO_URL}/blob/main/docs/{doc}#{anchor}", True
    return None, False


def marked_html(text):
    """fixed words with [[key|label]] markers -> html: the whole text is escaped first, then each marker becomes a link
    (its href from marker_href, never from the text); an unknown key stays as its label"""
    def link(m):
        href, ext = marker_href(m.group(1))
        if not href:
            return m.group(2)
        return (f"<a href='{_e(href)}'{' target=_blank rel=noopener' if ext else ''}>{m.group(2)}</a>")
    return _MARKER_RX.sub(link, _e(text))


def plain_words(text):
    """the same words without the markers (Tasks and logs, the setup wizard)"""
    return _MARKER_RX.sub(lambda m: m.group(2), str(text))


_BOX_BELOW_RX = re.compile(r"\btick the box below\b")
_GUIDE_MARK_RX = re.compile(r" ?\[\[g:[a-z]+\|[^\]]*\]\]")


def tasks_words(text):
    """a job's Schedule sentence as Tasks and the wizard say it: they have no box under it, so it names where the box
    is (Settings → Schedule, a link on Tasks), and the guide link stays on Schedule"""
    return plain_words(_BOX_BELOW_RX.sub("tick its box on Settings → Schedule", _GUIDE_MARK_RX.sub("", str(text))))


for _n, _t in JOB_WORDS.items():
    JOB_BLURB[_n] = (JOB_BLURB[_n][0], tasks_words(_t))


def job_label(n):
    """(friendly name, sentence) of a job; its id and the old note when it has no entry"""
    return JOB_BLURB.get(n) or (str(n), JOB_NOTES.get(n, ""))


# "it worked" looks the same on Tasks, Apps and the Activity log
OK_PILL = "<span class='pill p-ok'>OK</span>"


def state_pill(cls, words):
    """Apps' state column: the words in a pill of the state's color (warn, bad), as OK_PILL is for ok"""
    return f"<span class='pill p-{'bad' if cls == 'bad' else 'warn'}'>{_e(words)}</span>"


def job_line_split(line):
    """R5 (1.0.6): a job's sentence -> (its first sentence, the rest). A lone lead-in such as "Reads only." keeps the
    next sentence with it; a full stop inside brackets doesn't end a sentence. ("", "") for nothing"""
    t = str(line or "").strip()
    cuts, depth = [], 0
    for i, ch in enumerate(t):
        depth += (ch == "(") - (ch == ")")
        if ch == "." and depth <= 0 and t[i + 1:i + 2] == " " and t[i + 2:i + 3].isupper():
            cuts.append(i + 1)
    if not cuts:
        return t, ""
    k = 0
    if len(t[:cuts[0]].split()) <= 3:
        if len(cuts) == 1:
            return t, ""
        k = 1
    return t[:cuts[k]], t[cuts[k]:].strip()


def job_name_html(n, note="", tail="", short=False):
    """a job as Tasks and Schedule show it: the friendly name, the id beside it, the sentence under it. tail: html
    after the sentence on its line (Tasks' log link). short (Tasks, R5 1.0.6): the first sentence only, the rest in a
    closed "More" fold under it"""
    name, line = job_label(n)
    if short and not note:
        first, rest = job_line_split(line)
        if rest:
            return (f"<b title='job id: {_e(n)}'>{_e(name)}</b><div class=mut>{settings_links_html(first)}{tail}</div>"
                    f"<details class=jmore><summary>More</summary><div class=mut>{settings_links_html(rest)}</div>"
                    "</details>")
    # A12: the note held to the word before it by no-break spaces, so "· daily" never sits alone on a line
    extra = ("&nbsp;·&nbsp;" if line else "") + _e(note) if note and note not in line else ""
    # the job's id (the config's and the log's name for it) on hover, not as a second name on every row
    return (f"<b title='job id: {_e(n)}'>{_e(name)}</b>"
            + (f"<div class=mut>{settings_links_html(line)}{extra}{tail}</div>" if line or extra or tail else ""))


# "Turn on and run now…": only a job the page could already Run now (read-only on the arrs). Never queue-clean, the
# sweep, a --apply job or a writer (plex-addedat, media-addedat, leaving-soon, repair-imports)
TURN_ON_NEVER = frozenset(("queue-clean", "sweep", "apply", "repair-imports", "plex-addedat", "media-addedat",
                           "leaving-soon", "mover-pause", "qbit-tag", "qbit-signals", "qbit-category",
                           "space-pause", "indexer-retest", "early-fakes", "page-write"))


def turn_on_ok(n):
    return isinstance(n, str) and n in RUN_NOW and n in JOB_ARGS and n in JOB_ORDER and n not in TURN_ON_NEVER and \
        n not in CONFIG_HELD_WRITERS and "--apply" not in JOB_ARGS[n]


def turn_on_form(n, back):
    """the empty page's button: turn a read-only job on (the Settings save: confirm page, backup, checks) and run it.
    While Changes holds staged edits a config save is refused, so it says that instead of a button that would fail"""
    if not turn_on_ok(n) or not PAGE_AUTH_FN():
        return ""
    try:
        staged = STAGED_FN()
    except Exception:
        staged = False
    if staged:
        # the button, grayed, and why (a save now would save the staged edits too); where else to turn it on is the
        # caller's sentence, said once
        return turn_on_off_html(staged)
    return post_form(CONFIG_POST, {"section": "job_on", "job": n, "back": back}, "Turn on and run now…", "pri")


TURN_ON_OFF_RX = re.compile(r"<div class='pline offbtn'>.*?</div>", re.S)


def turn_on_off_html(staged):
    """Turn on and run now… while Changes holds staged edits: the button shown grayed (no form: it sends nothing)
    and the reason beside it. staged: how many edits wait (True when not known)"""
    n = staged if isinstance(staged, int) and not isinstance(staged, bool) and staged > 0 else 0
    what = plural(n, "staged change") if n else "staged changes"
    # 1.0.6 L8: the page by its sidebar name, the changes by the word its badge uses
    return ("<div class='pline offbtn'><button type=button disabled>Turn on and run now…</button> "
            # M25 (1.0.6): it is only this button that waits; turning the job on under Settings → Schedule (the
            # caller's sentence) works as usual, so the two lines no longer seem to contradict each other
            f"<span class=mut>Only this button waits, until the {what} on <a href='/changes'>Changes to apply</a> "
            f"{'is' if n == 1 else 'are'} applied or discarded. Settings → Schedule works as usual.</span></div>")


def turn_on_back(b):
    """where Turn on and run now comes back to: a sidebar page, Setup, a To fix page or a Storage view; else
    Schedule"""
    if b in PAGE_ALIASES:                        # a page opened at its old address
        b = PAGE_ALIASES[b].split("?", 1)[0]
    return b if b in NAV_PAGES | {"/setup"} | FIX_BACKS | STORAGE_BACKS | MEDIA_TAB_BACKS else "/settings?tab=schedule"


# the Apps page's check column in words (the id stays on hover): every finding id the jobs write
CHECK_WORDS = {
    "recycle-bin": "Recycle Bin", "recycle-shared": "Shared recycle bin", "propers": "Propers and repacks (re-releases that fix a flaw)",
    "hardlinks": "Hardlinks off", "naming-space": "Space in a naming format", "episode-title": "Episode title required",
    "root-folder": "Library folder missing", "root-free": "Library folder almost full",
    "unmapped-folders": "Folders no title owns", "cf-duplicate": "Duplicate custom format",
    "cf-size-zero": "Custom format that never matches", "completed-handling": "Completed download handling off",
    "redownload": "Failed downloads not replaced", "import-list-sync": "Import list removes titles",
    "indexer-blocklist": "Blocklisted torrents come back", "cutoff-score": "Cutoff score out of reach",
    "delay-profile": "Delay profile without a client", "release-profile": "Release profile rejects good names",
    "availability": "Grabs before release", "unused-tag": "Unused tag", "stuck-task": "Scheduled task stuck",
    "backup-age": "Old or missing backups", "file-loss": "Files deleted as missing", "health": "Health not read",
    "unreachable": "Not reachable", "not-found": "Not found", "prowlarr-definition": "Indexer definition missing",
    "prowlarr-proxy": "Solver proxy skips the cache",
    "prowlarr-failing": "Indexer failing in Prowlarr", "indexer-failing": "Indexer searches failing",
    "indexer-slow": "Slow indexer", "indexer-zero-yield": "Indexer that never yields a grab",
    "indexer-health": "Indexer health", "prowlarr-sync": "Prowlarr sync off", "prowlarr-tags": "Indexer tags",
    "prowlarr-app": "Prowlarr app link", "prowlarr-missing": "Indexers missing from the app",
    "prowlarr-extra": "Indexers Prowlarr no longer syncs", "prowlarr-local": "Indexers added by hand",
    "app": "Not the app it is named after", "naming": "Renaming off", "settings": "Settings not read",
    "profiles": "Profiles", "matrix": "Settings differ between siblings", "lint": "Config lint",
    "not-checked": "Not checked this time",
    "cloudflare-backoff": "Cloudflare cache backing off", "cloudflare-bypass": "Cloudflare cache bypassed",
    "cloudflare-solve-failures": "Cloudflare solves failing", "cloudflare-unreachable": "Cloudflare cache unreachable",
    "qbit-category": "qBittorrent category", "qbit-connection": "qBittorrent connection",
    "qbit-excluded-files": "qBittorrent excluded files", "qbit-share-limit": "qBittorrent share limit",
    "qbit-tmm": "qBittorrent automatic management", "qbit-upload": "qBittorrent upload limit",
}


CHECK_WORDS.update({
    "AllowedHostsCheck": "Allowed hosts", "AppDataLocationCheck": "App data inside the install folder",
    "ApplicationLongTermStatusCheck": "Apps failing for 6 hours", "ApplicationStatusCheck": "Apps failing",
    "DownloadClientCheck": "Download client unreachable",
    "DownloadClientRemovesCompletedDownloadsCheck": "Download client removes finished downloads",
    "DownloadClientRootFolderCheck": "Downloads inside a library folder",
    "DownloadClientSortingCheck": "Download client sorting on", "DownloadClientStatusCheck": "Download client failing",
    "ImportListRootFolderCheck": "Import list folder missing", "ImportListStatusCheck": "Import list failing",
    "ImportMechanismCheck": "Completed download handling", "IndexerJackettAllCheck": "Jackett 'all' indexer",
    "IndexerLongTermStatusCheck": "Indexers failing for 6 hours", "IndexerNoDefinitionCheck": "Indexer definition missing",
    "IndexerProxyStatusCheck": "Indexer proxy failing", "IndexerRssCheck": "No indexer with RSS",
    "IndexerSearchCheck": "No indexer with search", "IndexerStatusCheck": "Indexers failing",
    "IndexerVIPCheck": "Indexer VIP ends soon", "IndexerVIPExpiredCheck": "Indexer VIP ended",
    "MountCheck": "Mount is read-only", "NotificationStatusCheck": "Notifications failing", "ProxyCheck": "Proxy failing",
    "RecyclingBinCheck": "Recycle bin not writable", "RemotePathMappingCheck": "Remote path mapping",
    "RootFolderCheck": "Library folder missing", "SystemTimeCheck": "Clock wrong", "UpdateCheck": "Update pending",
})


def check_words(c):
    """a check id in words: CHECK_WORDS, an arr health source split into words, else the id"""
    c = str(c or "")
    if c in CHECK_WORDS:
        return CHECK_WORDS[c]
    if re.match(r"^[A-Z][A-Za-z]{2,80}Check\Z", c):
        w = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", c[:-5])
        return w[:1] + w[1:].lower()
    return c


def check_words_html(c):
    """a finding's check in words, its id as hover text"""
    c = str(c or "")
    w = check_words(c)
    return f"<span title='{_e(c)}'>{_e(w)}</span>" if w != c else _e(c)


def queue_row_id(r):
    """a Queue category row's element id (To fix's Downloads waiting rows link to it)"""
    return row_id("q", r.get("instance"), r.get("downloadId") or r.get("title"))


def row_id(*parts):
    """an element id for one row (the fragment a button comes back to): letters, digits, - and _ only, plus a short
    hash of the whole key so two keys that clean up the same stay apart"""
    raw = ":".join(str(p) for p in parts)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", raw).strip("-")[:60] or "x"
    return f"r-{safe}-{hashlib.sha1(raw.encode('utf-8', 'replace')).hexdigest()[:6]}"


def row_back(back, rid):
    """back + #<row id>, the id checked again; a back that already has a #fragment keeps only its path"""
    base = str(back or "").partition("#")[0]
    return f"{base}#{rid}" if ROW_FRAG_RX.match(str(rid or "")) else base


def sort_pills(head):
    """the sortable headings of a table as a "Sort:" pill row (shown on phones only, where the header row is hidden).
    head: the header row's HTML, already escaped by sort_th"""
    links = re.findall(r"<a class='(srt[^']*|on|)' href='([^']*)'[^>]*>(.*?)</a>", head or "", re.S)
    if not links:
        return ""
    out = []
    for c, h, t in links:
        cur = " aria-current=page" if re.search(r"\b(asc|desc|on)\b", c) else ""
        # 1.0.6 H7: the sorted pill shows its direction, as the desktop heading's arrow does
        arrow = (" <span aria-hidden=true>▼</span>" if re.search(r"\bdesc\b", c) else
                 " <span aria-hidden=true>▲</span>" if re.search(r"\basc\b", c) else "")
        out.append(f"<a href='{h}'{cur}>{t}{arrow}</a>")
    # review 2 (14): a list in its page's own order (no column sorted yet) says so, marked as the sorted pill is,
    # so the row always shows which order is on
    if not any("aria-current" in x for x in out):
        out.insert(0, "<span class=sdef aria-current=true>Default</span>")
    return "<div class='qf sortp'><span class=mut>Sort:</span>" + "".join(out) + "</div>"


def render_settings_changes(rep):
    """Apps: what changed in each arr's settings, marking what the last arr-settings run found. Never a secret: the
    snapshot keeps only (set) / (empty) for those."""
    if not isinstance(rep, dict) or not isinstance(rep.get("instances"), dict):
        return ""
    rows = []
    for n, v in sorted(rep["instances"].items()):
        if not isinstance(v, dict):
            continue
        last = {c.get("at") for c in _lst(v.get("changes")) if isinstance(c, dict)}
        for c in v.get("recent") or [] if isinstance(v.get("recent"), list) else []:
            if not isinstance(c, dict):
                continue
            # 1.0.8: the plain words (what changed, in the arr's own labels), the exact text in a fold
            pw = settings_change_plain(c, v.get("app"))
            ours = c.get("ours") if isinstance(c.get("ours"), dict) and c["ours"].get("all") is True else None
            # the owner's own edits in the arr: news, not a warning (a neutral pill; 2.10)
            tag = (" <span class='pill p-mut' title='changed since the last settings check'>new</span>"
                   if c.get("at") in last else "")
            if ours:
                tag += (f" <span class='pill p-mut' title='{_e(settings_ours_words(ours))}'>made by Optimizearr"
                        "</span>")
            elif pw.safety:
                tag += (" <a class='pill p-warn' href='/fix?area=safety' title='it touches a safety rule: see To "
                        "fix'>safety rule</a>")
            rows.append(f"<tr><td>{_e(n)}</td><td>{_e(pw.what)}{tag}"
                        + (f"<div class=mut>{_e(pw.detail)}</div>" if pw.detail else "")
                        + (f"<div class=mut>{_e(settings_ours_words(ours))}</div>" if ours else "")
                        + f"<details class=errd><summary>The exact change</summary><code>{_e(pw.exact[:400])}</code>"
                        f"</details></td><td class=mut>{when_text(c.get('at'))}</td></tr>")
    head = (f"<section id=arr-settings><h2>Settings changed</h2><p class=mut>Snapshot {when_text(rep.get('at'))}. "
            "Changes in each app's download clients, indexers, lists, connections, folders and host settings over the "
            f"last {_e(plural(_int(rep.get('recent_days')) or 7, 'day'))}. Passwords and keys show only as (set).</p>")
    if not rows:
        return head + "<p class=ok>Nothing changed.</p></section>"
    return head + "<table><tr><th>library</th><th>change</th><th>when</th></tr>" + "".join(rows[:200]) + \
        "</table></section>"


def labeled_rows(rows):
    """a header-less table as phone cards: rows of [(label, cell html, td class)] -> <table class=cards> rows with
    data-labels (the first cell is the card's title)"""
    out = []
    for r in rows:
        tds = "".join(f"<td data-label='{_e(lbl)}'{' class=' + cls if cls else ''}><div class=v>{cell}</div></td>"
                      for lbl, cell, cls in r)
        out.append(f"<tr>{tds}</tr>")
    return "<table class=cards>" + "".join(out) + "</table>"


def poster_img(lib, item, big=False, name=""):
    """the title's cached poster (served by /img/<lib>/<id>.jpg), or "". The title page's big poster says what it is;
    a list's small one is decoration beside the title's own link (alt="")"""
    try:
        ok = bool(POSTER_FN(lib, item))
    except Exception:
        ok = False
    if not ok or not arrtool.POSTER_LIB_RX.match(str(lib or "")) or not re.match(r"^[1-9]\d{0,8}\Z", str(item or "")):
        return ""
    w, h = (120, 180) if big else (32, 48)
    alt = f"Poster: {name}" if big and name else ""
    return (f"<img class=pst src='/img/{_e(lib)}/{int(item)}.jpg' alt='{_e(alt)}' width={w} height={h} loading=lazy "
            "decoding=async>")


def poster_initials(name):
    """up to two letters for a title with no poster: "The Dark Knight" -> "DK" ("The"/"A" skipped)"""
    words = [w for w in re.findall(r"[^\W_]+", str(name or "")) if w.lower() not in ("the", "a", "an")]
    return "".join(w[0] for w in words[:2]).upper()


def poster_box(lib, item, name="", big=False):
    """the poster when one is cached, else a box of the same size (initials, or a screen glyph by CSS) so rows line
    up whether or not a poster came"""
    img = poster_img(lib, item, big, name)
    if img:
        return img
    return f"<span class='pst ph' aria-hidden=true>{_e(poster_initials(name))}</span>"


def with_poster(lib, item, name, inner, lead=""):
    """a list cell: the poster box on the left, the title and its lines beside it (flex, no float). lead: a tick box
    that sits beside the poster, not above it"""
    return f"<div class=tw>{lead}{poster_box(lib, item, name)}<div>{inner}</div></div>"


def unknown_title_name(lib, item):
    """the name of a title the last audit didn't list (added since, or gone from the arr): said plainly, never a
    made-up name; the one wording for /search and the To fix list"""
    return f"a title not in the last audit ({lib}, id {item})"


def search_key_label(key):
    """a sweep target key ("radarr:5:" / "sonarr:42:3") as a person reads it: the title from the audit snapshot and
    the season; the key itself when the title isn't known"""
    lib, item = key_item(key)
    parts = str(key or "").rsplit(":", 2)
    try:
        name = TITLE_NAME_FN(lib, item) if lib else None
    except Exception:
        name = None
    sn = parts[2] if len(parts) == 3 else ""
    if not name:                    # never the raw key; the library and its id until the snapshot names it
        if not lib or not item:
            return str(key or "")
        name = unknown_title_name(lib, item)
    return name + (f" · season {sn}" if re.match(r"^\d{1,4}\Z", sn) else
                   " · whole series" if sn == arrtool.SERIES_SKIP_SEASON else "")


def search_key_note(key):
    """no raw sweep key under a title any more (the title and its season say it); kept as the one place to
    change that"""
    return ""


QUEUE_FIRST = ("needs_you",)
# A15: also open on the Queue (a decision waits), listed after Needs you
QUEUE_OPEN = ("unmonitored", "client_error")


def queue_category_order(cats):
    """the Queue's sections: the ones that need a person first, then the report's own order"""
    keys = list(cats)
    return collections.OrderedDict((c, []) for c in [k for k in QUEUE_FIRST if k in keys] +
                                   [k for k in keys if k not in QUEUE_FIRST])


def sent_label(r, now=None):
    """'Search sent 2 min ago' from one actions-journal row"""
    what = str(r.get("what") or "").split(":", 1)[0].strip() or "Command"
    rel = rel_time(local_dt(r.get("at")), now or datetime.datetime.now()) if local_dt(r.get("at")) else ""
    bad = r.get("phase") in ("error", "unknown")
    return f"{what} {'failed' if bad else 'sent'}{' ' + rel if rel else ''}"


FIND_Q_MAX = 300
RELEASE_WORD_RX = re.compile(r"(?i)x26[45]|h\.?26[45]|hevc|\b\d{3,4}p\b|web-?dl|webrip|blu-?ray|remux|hdtv")
RELEASE_GROUP_END_RX = re.compile(r"\.[^.]+-[A-Za-z0-9]+\Z")


def release_like(text):
    """does the Find box hold a release name (Explain answers it) rather than a title? No spaces, a dot, and a
    codec, resolution or source word or a -GROUP at the end"""
    t = str(text or "").strip()
    if not 8 <= len(t) <= FIND_Q_MAX or re.search(r"\s", t) or "." not in t:
        return False
    return bool(RELEASE_WORD_RX.search(t) or RELEASE_GROUP_END_RX.search(t))


# a title's page in Radarr or Sonarr, on TMDb or TVDb, pasted: its kind and its last part (M1-5)
FIND_ADDRESS_RX = re.compile(r"(?i)^(?:https?://)?[^\s/?#]+(?:/[^\s/?#]+)*?/(movies?|series|tv)/([^\s/?#]+)/?(?:[?#]\S*)?\Z")


def find_typed(svc, text):
    """1.3.0 (M1-5): what to look for when a title's address is pasted in Find: its last part as words ("heat-1995"), or
    the movie the audit knows by the number in it (Radarr's and TMDb's addresses). Anything else: the text as typed"""
    m = FIND_ADDRESS_RX.match(text)
    if not m:
        return text
    last = urllib.parse.unquote(m[2])
    num = re.match(r"([1-9]\d{0,8})(?:-(.+))?\Z", last)
    if num and m[1].lower().startswith("movie"):
        for t in svc.find_index():
            if t.get("app") == "radarr" and str(t.get("tmdbId")) == num[1]:
                return str(t.get("title") or "")
    if num and num[2] and m[1].lower() != "series":        # "603-the-matrix"; Sonarr's own "24-legacy" is a name
        last = num[2]
    return " ".join(re.sub(r"[-_+]+", " ", last).split()) or text


def find_release_href(svc, text):
    """Explain for a release name pasted in Find: in the libraries of its own app only (a movie in Radarr's) when the
    config has both kinds and the name is clearly one (release_app None: every library)"""
    app = release_app(text)
    apps = {c.get("app") for c in ((svc.cfg or {}).get("instances") or {}).values() if isinstance(c, dict)}
    return explain_href(text, app=app if app and app in apps and len(apps & {"radarr", "sonarr"}) > 1 else None)


# 1.1.0 PR 8: the jump-to box's read. GET only, the login of every page; a few titles, never a path or file name
FIND_API = "/ui/api/find"
FIND_API_MAX = 8
FIND_API_MIN = 2


def find_api(svc, q):
    """the jump-to box's answer for what is typed: {"q", "release": the Explain link when it is a release name (as
    /find sends it there), "titles": [{"title", "year", "lib", "href"}] (the first FIND_API_MAX), "total"}"""
    text = find_typed(svc, str(q or "").strip()[:FIND_Q_MAX])
    out = {"q": text[:100], "release": None, "titles": [], "total": 0}
    if release_like(text):
        out["release"] = find_release_href(svc, text)
        return out
    text = text[:100]
    if len(text) < FIND_API_MIN:
        return out
    hits, total = svc.find_titles(text, FIND_API_MAX)
    libs = svc.libs() or {}
    for t in hits[:FIND_API_MAX]:
        lib, item = str(t.get("lib") or ""), t.get("item")
        ok = lib in libs and (libs.get(lib) or {}).get("app") in ("radarr", "sonarr") and \
            not isinstance(item, bool) and re.match(r"^[1-9]\d{0,8}\Z", str(item if item is not None else ""))
        out["titles"].append({"title": str(t.get("title") or "")[:300], "year": t.get("year")
                              if isinstance(t.get("year"), int) and not isinstance(t.get("year"), bool) else None,
                              "lib": lib, "href": title_href(lib, item) if ok else page_url("/find", q=text)})
    out["total"] = total
    return out


def render_find_others(rows, libs=None):
    """Find: titles the audit's file list doesn't hold, from the other pages"""
    trs = [f"<tr><td>{title_link(t['title'], t['lib'], t.get('item'), libs)}</td><td>{_e(t['lib'] or '-')}</td>"
           f"<td class=mut>{_e(', '.join(t['where']))}</td></tr>" for t in rows]
    return (f"<section><h2>Titles not in the audit <span class=mut>({len(rows)})</span></h2><p class=mut>Titles the queue, "
            "upgrades, To fix, Storage or Wanted name that the last audit's list doesn't hold (no file yet, or added "
            "since).</p><table><tr><th>title</th><th>library</th><th>seen on</th></tr>" + "".join(trs) +
            "</table></section>")


def find_pages():
    """every page and tab name the page's own fixed lists hold -> [(href, name)]: the sidebar, its hubs' tabs,
    Settings' tabs and To fix's tabs. Never a path from a request"""
    out = [(u, lbl) for u, lbl in NAV]
    out += [(u, lbl) for _hub, _name, tabs in HUB_TABS for u, lbl in tabs]
    out += [(u, lbl) for row in HUB_MORE.values() for u, lbl, _ in row]
    out += [(f"/settings?tab={k}", lbl) for k, lbl in SETTINGS_TABS]
    out += [(f"/fix?tab={k}", v[0]) for k, v in FIX_TABS.items()]
    return out


def find_page_match(q):
    """R17-4: the page whose name is exactly what was typed (case, spaces and a trailing "(preview)" aside) ->
    (href, name), else None"""
    t = " ".join(str(q or "").lower().split())
    if not t or len(t) > 40:
        return None
    for href, lbl in find_pages():
        name = re.sub(r"\s*\(preview\)\Z", "", str(lbl)).lower()
        if t in (name, str(lbl).lower()):
            return href, re.sub(r"\s*\(preview\)\Z", "", str(lbl))
    return None


FIND_READ_AGAIN = 60                # seconds before Find reads an audit list again that couldn't be read


def render_find_titles(q, hits, total, audit_at=None, others=False, unread=False):
    """Find: every title in the libraries the audit read whose name matches"""
    if isinstance(audit_at, datetime.datetime):
        audit_at = audit_at.isoformat(timespec="seconds")
    if not hits:
        when = f" ({when_text(audit_at)})" if audit_at else ""
        if unread:
            return ("<section><h2>Titles <span class=mut>(not read)</span></h2><p class=warn>The last audit's list "
                    "couldn't be read just now, so Find can't say whether a title is in it. Try again in a minute. If it "
                    "stays, run the audit from <a href='/system/tasks#job-audit'>Tasks</a>.</p></section>")
        if not audit_at:
            return ("<section><h2>Titles <span class=mut>(0)</span></h2><p class=mut>There is no audit yet, so "
                    "Find has no list of every title. "
                    + ("The titles below come from the other pages. " if others else "") +
                    "Run the audit from <a href='/system/tasks#job-audit'>Tasks</a>.</p></section>")
        return (f"<section><h2>Titles <span class=mut>(0)</span></h2><p class=mut><b>{_e(q)}</b> is not in the last "
                f"audit{when}. The audit lists every title with a file in the libraries this tool manages. A "
                "title without a file, or added since, isn't in it"
                + (": see the titles not in the audit below." if others else ".") + "</p></section>")
    rows = []
    many = collections.Counter((str(t.get("title") or "").lower(), t.get("year")) for t in hits)
    for t in hits:
        yr = f" ({t['year']})" if t.get("year") else ""
        # R2 (S09-09, S12-O8): on the title's own line, in its text column (one line a row, not two under the poster)
        extra = f" <span class='mut fwhy'>· <a href='{_e(title_href(t['lib'], t['item']))}&amp;why=1#whynot'>Why no upgrade?</a>" + (
            f" · <a href='{_e(page_url('/storage', view='copies'))}'>side by side →</a>"
            if many[(str(t.get("title") or "").lower(), t.get("year"))] > 1 else "") + "</span>"
        link = (f"<a class=tl href='{_e(title_href(t['lib'], t['item']))}'><span class=t>{_e(t['title'] or '(no title)')}</span>"
                f"{_e(yr)}</a>")
        rows.append(f"<tr id='{row_id('find', t['lib'], t['item'])}'>"
                    f"<td>{with_poster(t['lib'], t['item'], t['title'], link + extra)}</td>"
                    f"<td>{_e(t['lib'])}</td><td class=num>{_int(t.get('files'))}</td>"
                    f"<td class=num>{size_text(t.get('size'))}</td><td>{codec_pill(t.get('codec'))}</td></tr>")
    more = f"<p class=mut>The first {len(hits)} of {total}: type more of the name.</p>" if total > len(hits) else ""
    return (f"<section><h2>Titles <span class=mut>({total})</span></h2><table><tr><th>title</th><th>library</th>"
            "<th class=num>files (audit)</th><th class=num>size</th><th>codec</th></tr>" + "".join(rows) + "</table>" + more +
            "<p class=mut>From the last audit's file list" + (f", read {when_text(audit_at)}" if audit_at else "")
            + " (no app was asked). Open a title for its files, episodes and buttons.</p></section>")


def episode_state(e, today=None):
    """(word, css class) for one episode: has a file, not at target yet (below cutoff), missing, not aired yet, unmonitored"""
    if e.get("has_file"):
        return ("not at target yet", "warn") if e.get("cutoff_unmet") else ("has file", "ok")
    air = local_dt(e.get("air"))           # airDateUtc: compared in local time, not as a UTC date string
    if not e.get("air") or (air.date().isoformat() > today if air and today else air > datetime.datetime.now()
                            if air else str(e.get("air"))[:10] > (today or datetime.date.today().isoformat())):
        return "not aired yet", "mut"
    return ("missing", "bad") if e.get("monitored") else ("missing (unmonitored)", "mut")


file_episodes = arrtool.name_episodes


def file_pills(f):
    """one file's quality, codec, size and score as pills (an episode row's file, inline)"""
    if not isinstance(f, dict):
        return ""
    bits = [quality_pill(f.get("quality")), codec_pill(f.get("codec")),
            f"<span class=mut>{_e(size_text(f.get('size')))}</span>" if f.get("size") else "",
            score_pill(f.get("score")) if f.get("score") is not None else ""]
    return "<div class=fp>" + " ".join(x for x in bits if x) + "</div>"


def title_file_maps(files):
    """a series' files -> ({season: [file]}, {(season, episode): file}, {id: file}): a file's season is its own, else
    its name's; None holds what has neither"""
    file_by, file_of = {}, {}
    for f in files:
        sn = f.get("season")       # a report's season: a number, or anything else filed under "Other files"
        sn = sn if isinstance(sn, int) and not isinstance(sn, bool) else \
            int(sn) if isinstance(sn, str) and sn.isdigit() and len(sn) < 5 else None
        fe = file_episodes(f.get("name"))
        if sn is None and fe:
            sn = fe[0]
        file_by.setdefault(sn, []).append(f)
        if fe:
            for n in fe[1]:
                file_of.setdefault((fe[0], n), f)
    return file_by, file_of, {f["id"]: f for f in files if _int(f.get("id")) > 0}


SEASON_MAP_FOLD = 12            # a show with more seasons than this folds its finished ones on the map
SEASON_MAP_STATES = (           # (state, the words the legend and a season's line use), in the legend's order
    ("at", "at target"), ("low", "below target"), ("x264", "x264, below target"), ("miss", "missing"),
    ("soon", "not aired yet"), ("off", "no file, not monitored"))


def season_map_states(res):
    """a series' episodes for its map: {season: [(episode, state)]}, by episode number. A file is at its target exactly
    when ep_at_target says so (every file is while the profile's upgrades are off); x264 is told apart only while the
    scores are known, as the target then counts them"""
    eps = [e for e in res.get("episodes") or [] if isinstance(e, dict) and _int(e.get("id")) > 0]
    scored, kept = _eps_scored(res), res.get("upgrades") is False
    cut = title_cut(res) if scored else None
    _by, file_of, by_id = title_file_maps([f for f in res.get("files") or [] if isinstance(f, dict)])
    out = {}
    for e in sorted(eps, key=lambda e: _int(e.get("episode"))):
        sn = _int(e.get("season"))
        if e.get("has_file"):
            f = by_id.get(e.get("file")) or file_of.get((sn, _int(e.get("episode")))) or {}
            codec = str(f.get("codec") or release_codec(f.get("name"))).lower()
            st = "at" if kept or ep_at_target(e, cut) else "x264" if scored and codec == "x264" else "low"
        else:
            st = {"not aired yet": "soon", "missing": "miss"}.get(episode_state(e)[0], "off")
        out.setdefault(sn, []).append((e, st))
    return out


def season_map_shown(res):
    """does this title's page have the episode map: a series with episodes in two or more seasons, one of them aired"""
    if res.get("app") != "sonarr":
        return False
    seasons = {_int(e.get("season")) for e in res.get("episodes") or [] if isinstance(e, dict) and _int(e.get("id")) > 0}
    return len(seasons - {0}) > 1 and any(isinstance(e, dict) and (e.get("has_file") or episode_state(e)[0] !=
                                          "not aired yet") for e in res.get("episodes") or [])


def _ep_runs(nums):
    """[1, 2, 3, 7] -> "E01–E03, E07"; past three runs, how many"""
    runs = []
    for n in sorted(set(nums)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    if len(runs) > 3:
        return f"{len(set(nums))} episodes"
    return ", ".join(f"E{a:02d}" if a == b else f"E{a:02d}–E{b:02d}" for a, b in runs)


def _season_map_words(eps, kept=False):
    """one season's line beside its squares: what isn't at its target, by episode; "done" when all of it is"""
    aired = [(e, st) for e, st in eps if st != "soon"]
    got = {st for _e2, st in aired}
    words = dict(SEASON_MAP_STATES)
    if not aired:
        return "not aired yet"
    if got == {"at"}:
        out = ["every file kept" if kept else "at target" if len(aired) < len(eps) else "done"]
    elif len(got) == 1:
        out = ["all " + words[got.pop()]]
    else:
        out = [f"{_ep_runs([_int(e.get('episode')) for e, s in aired if s == st])} {w}" for st, w in SEASON_MAP_STATES
               if st in got - {"at"}]
    to_come = len(eps) - len(aired)
    return " · ".join(out + ([f"{to_come} to come"] if to_come else []))


def render_season_map(res, back):
    """1.1.5: a show on one screen: one row a season, one square an episode, and the season in words beside it. The
    squares say with their shape as well as their color what each episode is; the words say it all again, so a screen
    reader gets the words alone. A square opens its episode and a season's name its season (on a phone only the name:
    a square is too small to press). "" for a movie or a show with one season"""
    if not season_map_shown(res):
        return ""
    lib, by, kept = res["instance"], season_map_states(res), res.get("upgrades") is False
    base = back.replace("&why=1", "").partition("#")[0]
    size = {_int(x.get("season")): _num(x.get("size")) for x in res.get("seasons") or [] if isinstance(x, dict)}
    words = dict(SEASON_MAP_STATES)
    rows, done = [], []
    keys = sorted(by, key=lambda k: (k == 0, -k))
    for sn in keys:
        href = f"{base}&season={sn}"
        sq = "".join(f"<a class=q-{st} tabindex=-1 href='{_e(href)}#{row_id('ep', lib, e['id'])}' "
                     f"title='S{sn:02d}E{_int(e.get('episode')):02d}: {_e('has a file' if kept and st == 'at' else words[st])}'></a>"
                     for e, st in by[sn])
        w = _season_map_words(by[sn], kept) + (f" · {size_text(size[sn])}" if size.get(sn) else "")
        full = all(st == "at" for _x, st in by[sn])
        (done if full and len(keys) > SEASON_MAP_FOLD else rows).append(
            f"<li><a class=smn href='{_e(href)}#season-{sn}'>{'Specials' if sn == 0 else f'Season {sn}'}</a>"
            f"<span class=sms aria-hidden=true>{sq}</span><span class='smw{' mut' if full else ''}'>{_e(w)}</span></li>")
    has = {st for v in by.values() for _x, st in v}
    files = [st for v in by.values() for _x, st in v if st in ("at", "low", "x264")]
    at, n, miss, aired = title_ep_counts(res)
    count = "" if kept or not files else f"{at:,} of {n:,} {aired}at target" + (f" · {miss:,} missing" if miss else "")
    legend = "".join(f"<span><i class=q-{st}></i>{_e('has a file' if kept and st == 'at' else w)}</span>"
                     for st, w in SEASON_MAP_STATES if st in has)
    # the numbers over the squares only when every season counts from 1, as its place in the row then is its number
    ruler = "<li class=smr aria-hidden=true><span></span><span class=sms>" + "".join(
        f"<b style='--n:{k}'>{k}</b>" for k in (1, 5, 10, 15, 20) if k <= max(map(len, by.values()))) + "</span></li>" \
        if all([_int(e.get("episode")) for e, _s in v] == list(range(1, len(v) + 1)) for v in by.values()) else ""
    note = ("Upgrades are off for its profile, so every file stays as it is." if kept else
            "" if not files or _eps_scored(res) else
            "No score to compare here, so at target means the quality alone.")
    return (f"<section id=epmap class=epmap><h2>Every episode{f' <span class=mut>({count})</span>' if count else ''}</h2>"
            f"<div class=sml aria-hidden=true>{legend}</div>" + (f"<p class=mut>{_e(note)}</p>" if note else "")
            + (f"<ul class=smap>{ruler}{''.join(rows)}</ul>" if rows else "")
            + (f"<details class=hfold><summary>{plural(len(done), 'season')} done</summary><ul class=smap>{''.join(done)}</ul>"
               "</details>" if done else "") + "</section>")


def render_seasons(res, back, libs=None, snoozed=(), season=None):
    """a series' seasons as one accordion, as the arr apps show a series: each season's header carries its counts and
    its buttons (Interactive Search, Search season, Monitor / Unmonitor…, Rename…, Snooze); inside it the episodes
    with their file's quality, codec, size and score inline, and the season's files (MediaInfo, Explain, Replace
    file…) folded below. Every button is the same safe command as before. 1.1.2 (R15-4): only the seasons that open
    by themselves (and season, asked for with &season=N) are built in full; every other season is its header line
    as a plain link to the page with that season open (from the remembered answer, no script), so a long series is
    not megabytes of closed folds"""
    if res.get("app") != "sonarr":
        return ""
    lib, item, app = res["instance"], res["id"], res.get("app")
    name = str(res.get("title") or f"#{item}")
    base = {"instance": lib, "item": str(item), "title": name[:200]}
    seasons = {_int(x.get("season")): x for x in res.get("seasons") or [] if isinstance(x, dict)}
    eps = [e for e in res.get("episodes") or [] if isinstance(e, dict) and _int(e.get("id")) > 0]
    files = [f for f in res.get("files") or [] if isinstance(f, dict)]
    ep_by = {}
    for e in sorted(eps, key=lambda e: _int(e.get("episode"))):
        ep_by.setdefault(_int(e.get("season")), []).append(e)
    file_by, file_of, by_id = title_file_maps(files)     # by_id: Sonarr's own link, whatever the file is named
    cut_short = _int(res.get("files_total")) > len(files)
    keys = sorted(set(seasons) | set(ep_by) | {k for k in file_by if k is not None}, key=lambda k: (k == 0, -k))
    if None in file_by:
        keys.append(None)
    if not keys:
        return "<section id=seasons class=seasons><h2>Seasons</h2><p class=mut>No seasons or files.</p></section>"
    today = None                        # episode_state compares each air time with now, in local time
    # an episode below the profile's target score counts as not at target yet, as on the hero
    target = title_cut(res) if _eps_scored(res) else None
    # 1.1.1: upgrades off for its profile (a Keep copy): nothing is "not at target yet", every file stays as it is
    kept = res.get("upgrades") is False
    # the upgrade search works on a monitored episode below its target by itself (a Managed library, upgrades on, the
    # series and its season monitored and not skipped, a target the profile can reach): such a row is calm gray.
    # Amber stays for the rows only a press moves on
    top, cut_ = _score_int(res.get("profile_top")), title_cut(res)
    covers = (storage_search_covers(libs, lib) and res.get("upgrades") is not False
              and res.get("monitored") is not False and not (cut_ and top is not None and cut_ > top)
              and f"{lib}:{item}:{arrtool.SERIES_SKIP_SEASON}" not in snoozed)
    out = ["<section id=seasons class=seasons><h2>Seasons</h2>"]
    opened = False
    back_plain = back.replace("&why=1", "")      # a closed season's link: that season open, without Why not
    # when no season opens by itself (nothing missing or below target) and none is asked for, the newest opens
    newest = next((k for k in keys if k is not None and k != 0), None)
    any_open = False
    for sn in keys:
        x, es, fs = seasons.get(sn) or {}, ep_by.get(sn) or [], file_by.get(sn) or []
        states = [episode_state(dict(e, cutoff_unmet=False) if kept and e.get("has_file") else
                                dict(e, cutoff_unmet=True) if e.get("has_file") and not ep_at_target(e, target) else e,
                                today) for e in es]
        miss = sum(1 for w, _ in states if w == "missing")
        s_cov = covers and f"{lib}:{item}:{sn}" not in snoozed and (x or {}).get("monitored") is not False
        states = [("not at target yet", "mut") if w == "not at target yet" and s_cov and e.get("monitored") is not False
                  else (w, c) for e, (w, c) in zip(es, states)]
        low = sum(1 for w, _ in states if w == "not at target yet")
        low_calm = sum(1 for w, c in states if w == "not at target yet" and c == "mut")
        label = "Other files" if sn is None else "Specials" if sn == 0 else f"Season {sn}"
        if es:
            have, total = sum(1 for e in es if e.get("has_file")), len(es)
        else:
            have, total = _int(x.get("files")) if x else len(fs), _int(x.get("episodes")) if x else 0
        size = _num(x.get("size")) if x.get("size") is not None else (sum(_num(f.get("size")) for f in fs) or None)
        head = [f"<b>{_e(label)}</b>"]
        if x:
            head.append(f"<span>{mon_icon(bool(x.get('monitored')))}"
                        f"{'monitored' if x.get('monitored') else 'not monitored'}</span>")
        to_come = sum(1 for w, _ in states if w == "not aired yet")
        if sn is not None:
            # "2 of 2 aired · 4 to come": an episode that hasn't aired is no gap
            head.append(f"<span>{have} of {total - to_come} aired · {to_come} to come</span>" if total and to_come else
                        f"<span>{have} of {total} episodes</span>" if total else f"<span>{plural(have, 'file')}</span>")
        if miss:
            head.append(f"<b class=bad>{miss} missing</b>")
        if low and low == low_calm:
            head.append(f"<span class=mut title='The upgrade search works on these by itself'>{low} not at target "
                        "yet</span>")
        elif low:
            head.append(f"<b class=warn>{low} not at target yet</b>")
        if size:
            head.append(f"<span class=mut>{_e(size_text(size))}</span>")
        # every season with a missing episode opens (the worse problem), then the first only below cutoff
        op = len(keys) == 1 or (sn is not None and (bool(miss) or (bool(low) and not opened)))
        opened = opened or bool(op and low)
        any_open = any_open or op
        sid = 'x' if sn is None else sn
        if not op and sn is not None and sn != season:
            out.append(f"<a class=ssn-shut id='season-{_e(sid)}' href='{_e(back_plain)}&amp;season={_int(sn)}"
                       f"#season-{_int(sn)}' title='Open {_e(label)}: its episodes, files and buttons'>"
                       f"{''.join(head)}</a>")
            continue
        body = []
        # R2 (S08-03): this season's buttons come back with this season open
        sback = back.partition("#")[0] + (f"&season={_int(sn)}" if sn is not None and "&season=" not in back else "")
        if x:
            s_ = str(sn)
            sb = dict(base, season=s_)
            # one per season: the tonal row primary, so a page with several seasons shows no row of filled buttons
            acts = [act_form(dict(sb, do="search", label=f"Search season {s_}"), sback, "pri rowpri"),
                    act_form(dict(sb, do="releases", label=f"Interactive Search season {s_}"), sback)]
            more = [act_form(dict(sb, do="unmonitor" if x.get("monitored") else "monitor",
                                  label="Unmonitor…" if x.get("monitored") else "Monitor…",
                                  aria=f"{'Unmonitor' if x.get('monitored') else 'Monitor'} season {s_}…"), sback,
                             "small")]
            if rename_ok(libs, lib) and _int(x.get("files")):
                more.append(act_form(dict(sb, do="rename", label="Rename…", aria=f"Rename season {s_}…"), sback,
                                     "small"))
            more.append(snooze_menu(snooze_target(lib, app, item, s_, name, libs, f"{lib}:{item}:{s_}" in snoozed),
                                    sback))
            # 1.0.6 R8: on a phone the season's other buttons fold under "Season N actions" (the two searches stay
            # out); a wide screen shows them in the row as before (CSS, where the browser can style the fold)
            body.append(f"<div class=ssn-acts>{''.join(acts)}<details class=ssn-more><summary>{_e(label)} actions"
                        f"</summary><div class=ssn-mb>{''.join(more)}</div></details></div>")
        if es:
            rows = []
            # the Monitored column only when an episode here is unmonitored (it is empty for monitored ones)
            mcol = any(not e.get("monitored") for e in es)
            for e, (word, cls) in zip(es, states):
                rid = row_id("ep", lib, e["id"])
                b = row_back(sback, rid)
                ep = dict(base, episode=str(_int(e["id"])))
                # nothing to find before it airs: no search menu (its file cell says not aired yet)
                acts = "" if word == "not aired yet" else \
                    row_menu(f"ep|{lib}|{_int(e['id'])}", f"{name} {e.get('title') or ''}",
                             [[act_form(dict(ep, do="episode-search", label="Search now"), b, "small"),
                               act_form(dict(ep, do="episode-releases", label="Interactive Search"), b,
                                        "small")]], "Search")
                num = f"S{sn:02d}E{_int(e.get('episode')):02d}" if e.get("episode") is not None else f"S{sn:02d}"
                f = (by_id.get(e.get("file")) or file_of.get((sn, _int(e.get("episode"))))) if e.get("has_file") else None
                tint = (" class=eps-miss" if word == "missing" else
                        " class=eps-cut" if word == "not at target yet" and cls != "mut" else "")
                monc = (f"{mon_icon(True)}yes" if e.get("monitored") else f"{mon_icon(False)}no")
                stc = "" if word == "has file" else f"<span class={cls}>{_e(word)}</span>"
                if e.get("has_file") and f is None and cut_short:     # never an empty cell that reads as no file
                    stc += " <span class=mut>file details not read</span>"
                if word == "missing" and sn is not None:
                    # why this one is missing: Why not for its season (read-only)
                    stc += (f" <a class=mut href='{_e(page_url('/why-not', title=name[:200], season=sn))}'>Why?</a>")
                rows.append(f"<tr id='{rid}'{tint}><td class=nw>{_e(num)}</td>"
                            f"<td class=ept>{_e(e.get('title') or '')}</td>"
                            f"<td class='nw epa'>{wanted_date(str(e['air'])) if e.get('air') else '-'}</td>"
                            + (f"<td class=epm>{monc}</td>" if mcol else "") +
                            f"<td class=epf>{stc}{file_pills(f)}</td>"
                            f"<td class='act fx'><div class=acts>{acts}</div></td></tr>")
            body.append("<table class=eps><tr><th>episode</th><th>title</th><th>air date</th>"
                        + ("<th>monitored</th>" if mcol else "") + "<th>file</th><th class=act><span class=sr>actions</span></th></tr>" + "".join(rows) +
                        "</table>")
        if fs:
            body.append(f"<details class=files{'' if es else ' open'}><summary>{plural(len(fs), 'file')} · "
                        f"{_e(size_text(sum(_num(f.get('size')) for f in fs)))}: MediaInfo, Explain, Replace file…"
                        "</summary>" + title_files_table(res, fs, sback, libs) + "</details>")
        elif not es:
            body.append("<p class=mut>No files on disk.</p>")
        out.append(f"<details class=ssn id='season-{_e(sid)}'{' open' if op or sn == season else ''}>"
                   f"<summary>{''.join(head)}</summary><div class=ssn-b>{''.join(body)}</div></details>")
    if not any_open and season is None and newest is not None:
        return render_seasons(res, back, libs, snoozed, newest)   # nothing opened by itself: the newest season
    if len(eps) >= arrtool.TITLE_EPISODES_MAX:
        out.append(f"<p class=mut>The first {arrtool.TITLE_EPISODES_MAX} episodes.</p>")
    if _int(res.get("files_total")) > len(files):
        out.append(f"<p class=mut>File details for the newest {len(files)} of {_int(res['files_total'])} files.</p>")
    out.append("<p class=mut>Search asks Radarr/Sonarr for that one episode now. Interactive Search lists its releases to "
               "pick from (a minute or two). A season's Interactive Search lists season packs.</p></section>")
    return "".join(out)


def np_servers(np):
    """[(server name, error or None)] a now-playing answer read: Plex alone in older answers"""
    if not isinstance(np, dict):
        return []
    rows = [(str(s.get("server") or "?"), s.get("error")) for s in np.get("servers") or [] if isinstance(s, dict)]
    if not rows and np.get("plex"):
        rows = [("Plex", np.get("error"))]
    return rows


def now_playing_html(np):
    """the Status page's "Now playing" strip (Plex, Jellyfin, Emby): titles and how many people, never who or from
    where"""
    srv = np_servers(np)
    if not srv:
        return ""
    bad = [(n, e) for n, e in srv if e]
    read = [n for n, e in srv if not e]
    errs = "".join(f" <span class=mut>{_e(n)} was not read: {_e(e)}</span>" for n, e in bad)
    if not read:
        return f"<section class=strip><b>Now playing</b>{errs}</section>"
    on = " or ".join(read) if len(read) < 3 else ", ".join(read[:-1]) + " or " + read[-1]
    ss = [s for s in np.get("sessions") or [] if isinstance(s, dict)]
    if not ss:
        return (f"<section class=strip><b>Now playing</b> <span class=mut>nothing on {_e(on)} right now</span>"
                f"{errs}</section>")
    names = []
    for s in ss[:8]:
        t = str(s.get("title") or "?")
        if s.get("kind") == "episode" and s.get("season") is not None and s.get("episode") is not None:
            t += f" S{_int(s['season']):02d}E{_int(s['episode']):02d}"
        elif s.get("year"):
            t += f" ({_int(s['year'])})"
        names.append(_e(t))
    more = f" and {len(ss) - 8} more" if len(ss) > 8 else ""
    where = sorted({str(s.get("server") or "Plex") for s in ss})
    return (f"<section class='strip np'><b>Now playing</b><span>{' · '.join(names)}{more}</span>"
            f"<span class=mut>{plural(np.get('users') or len(ss), 'person', 'people')} watching on "
            f"{_e(' and '.join(where))}</span>{errs}</section>")


def _bare_title(t):
    return re.sub(r"(?:\s*\((?:19|20)\d\d\))+\s*$", "", str(t or "")).strip().lower()


def playing_now(np, title, year=None):
    """the Plex, Jellyfin and Emby sessions playing this title now (by name, and a movie's year where both have one: an
    episode's session may carry the episode's own year, never the series')"""
    if not isinstance(np, dict) or not title:
        return []
    want = _bare_title(title)
    return [s for s in np.get("sessions") or [] if isinstance(s, dict) and _bare_title(s.get("title")) == want and
            not (year and s.get("year") and s.get("kind") != "episode" and _int(s["year"]) != _int(year))]


PLAYING_WARN_ACTS = ("delete-file", "rename", "plex-fix-date", "ms-fix-date")


def with_playing_warning(body, f):
    """a confirm page's text with a warning line under its heading when Plex is playing that title now"""
    if f.get("do") not in PLAYING_WARN_ACTS:
        return body
    try:
        np = NOW_PLAYING_FN(wait=True)
    except Exception:
        np = None
    # by the library's own name for the form's ids first: a button's title can say more than the name ("Heat (1995) in
    # radarr", "Show · S02E01")
    try:
        name = TITLE_NAME_FN(f.get("instance"), f.get("item")) if f.get("instance") and f.get("item") else None
    except Exception:                    # noqa: BLE001  no title index: the form's own title
        name = None
    hits = (playing_now(np, name, f.get("year")) if name else []) or playing_now(np, f.get("title"), f.get("year"))
    if not hits:
        return body
    where = " and ".join(sorted({str(s.get("server") or "Plex") for s in hits}))
    warn = (f"<div class='banner bad' role=alert><b>Playing on {_e(where)} right now</b> "
            f"({plural(len(hits), 'stream')}): someone is watching {_e(f.get('title'))}. "
            + ("Deleting the file stops their playback." if f.get("do") == "delete-file" else
               "Renaming the file can stop their playback." if f.get("do") == "rename" else
               "The date change shows after they finish.") + "</div>")
    i = body.find("</h2>")
    out = body[:i + 5] + warn + body[i + 5:] if i >= 0 else warn + body
    return confirm_text(out, **getattr(body, "slots", {}))


def render_lidarr_page(rep, job=None, static=False):
    """Profiles → Lidarr: the Lidarr profiles (render_lidarr_report) as their own tab. static: the connection is by app
    addresses, where no Lidarr is ever found (connect_lidarr): the page says so, and offers no job to turn on"""
    if static and not (isinstance(rep, dict) and rep.get("instances")):
        return page("Lidarr", "<section class=empty><h2>Lidarr can't be read on this setup</h2><p>Lidarr is only found when "
                    "Optimizearr looks for your apps itself: a local connection, or one over SSH. This setup uses an address "
                    "for each app, and there is no address for Lidarr, so this page stays empty.</p>"
                    "<p><a href='/settings?tab=general#connection'>Settings → General → Connection</a> shows which one it is.</p></section>",
                    current="/profiles/lidarr")
    body = render_lidarr_report(rep, job)
    if not body:
        body = ("<section class=empty><h2>No Lidarr</h2><p>Lidarr is read when the config lists one: its quality "
                "profiles, size limits and Wanted totals show here. This tool never changes Lidarr.</p></section>")
    return page("Lidarr", body, current="/profiles/lidarr")


def render_lidarr_report(rep, job=None):
    """Profiles → Lidarr: each Lidarr's quality profiles, size limits and Wanted totals (the lidarr-report job's last
    report). Naming and media management are on Apps (fleet); this adds what fleet doesn't read."""
    head = "<section id=lidarr><h2>Lidarr profiles</h2>"
    if not isinstance(rep, dict):
        if not job:
            return ""
        return (head + "<p class=mut>No Lidarr report yet. The Lidarr profiles report reads each Lidarr's quality "
                "profiles, size limits, Wanted totals and artists per profile. It only reads."
                + ("" if job.get("enabled") else f" Turn it on under <a class=nw href='{schedule_href('lidarr-report')}'>"
                   "Settings → Schedule</a>.") + "</p>" +
                (run_now_cell("lidarr-report", job, "/profiles/lidarr") if job.get("enabled") else
                 turn_on_form("lidarr-report", "/profiles/lidarr")) + "</section>")
    out = [head, f"<p class=mut>read {when_text(rep.get('at'))}. It only reads: this tool never changes Lidarr.</p>"]
    nr = _strs(rep.get("not_read"))
    if nr:
        out.append(f"<p class=warn>Not reachable: {_e(', '.join(nr)[:300])}</p>")
    inst = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
    if not inst:
        out.append("<p class=mut>No Lidarr found (Lidarr is found by local or ssh discovery).</p>")
    for n, r in sorted(inst.items()):
        if not isinstance(r, dict):
            continue
        w = r.get("wanted") if isinstance(r.get("wanted"), dict) else {}

        def cnt(v):
            return _e(v) if isinstance(v, int) and not isinstance(v, bool) else "?"
        out.append(f"<h3>{_e(n)} <span class=mut>Lidarr {_e(r.get('version'))} · {cnt(r.get('artists'))} artists · "
                   f"Wanted: {cnt(w.get('missing'))} missing, {cnt(w.get('cutoff'))} below cutoff</span></h3>")
        profs = [x for x in r.get("profiles") or [] if isinstance(x, dict)]
        if profs:
            out.append("<table><tr><th>quality profile</th><th class=num>artists</th><th>cutoff</th>"
                       "<th>upgrades</th><th>allows</th></tr>")
            for x in profs:
                out.append(f"<tr><td>{_e(x.get('name'))}</td><td class=num>{cnt(x.get('artists'))}</td>"
                           f"<td>{_e(x.get('cutoff') or '-')}</td><td>{'on' if x.get('upgrade_allowed') else 'off'}"
                           f"</td><td>{_e(', '.join(_strs(x.get('allowed')))[:300])}</td></tr>")
            out.append("</table>")
        sizes = [x for x in r.get("sizes") or [] if isinstance(x, dict)]
        if sizes:
            out.append("<details><summary>Quality size limits</summary><table><tr><th>quality</th>"
                       "<th class=num>min</th><th class=num>preferred</th><th class=num>max</th></tr>")
            for x in sizes:
                out.append(f"<tr><td>{_e(x.get('quality'))}</td>" + "".join(
                    f"<td class=num>{_e(x.get(k)) if x.get(k) is not None else '-'}</td>"
                    for k in ("minSize", "preferredSize", "maxSize")) + "</tr>")
            out.append("</table></details>")
        mps = [x for x in r.get("metadata_profiles") or [] if isinstance(x, dict)]
        if mps:
            out.append("<p class=mut>Metadata profiles: " + _e(", ".join(
                f"{x.get('name')} ({x.get('artists') if isinstance(x.get('artists'), int) else '?'})"
                for x in mps)[:400]) + "</p>")
        for x in _strs(r.get("flags"))[:12]:
            out.append(f"<p class=warn>{_e(x[:240])}</p>")
        for x in _strs(r.get("notes"))[:10]:
            out.append(f"<p class=mut>note: {_e(x[:200])}</p>")
    out.append("</section>")
    return "".join(out)


def _report_empty(n, what, job, back):
    """a results view whose job hasn't saved a report yet: what it would show, that it only reads, and the one way to
    get it (Run now while it is on, else Turn on and run now…), never an empty table"""
    btn = ((run_now_cell(n, job, back) if job.get("enabled") else turn_on_form(n, back)) if job else "")
    when = (f"It runs weekly (<a class=nw href='{schedule_href(n)}'>Settings → Schedule</a>)." if job and job.get("enabled")
            else f"Turn it on under <a class=nw href='{schedule_href(n)}'>Settings → Schedule</a> (it runs weekly).")
    return (f"<p class=mut>No {_e(mid_sentence(job_label(n)[0]))} yet. {_e(what)} It only reads. {when}</p>" + btn)


def _num_or_none(v):
    """a count from a report, or None when it isn't one"""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def render_indexer_retest(rep, now=None):
    """Indexers → Automatic indexer test (indexer-retest's last look); nothing before its first run"""
    if not isinstance(rep, dict) or not isinstance(rep.get("libraries"), dict):
        return ""
    rows = []
    for n, r in _retest_rows(rep):
        off = [str(x) for x in r["off"]] if isinstance(r.get("off"), list) else []
        failing = (r.get("last") or {}).get("failing") if isinstance(r.get("last"), dict) else None
        failing = [str(x) for x in failing] if isinstance(failing, list) else []
        res, total = indexer_retest_result_words(r.get("last"), now), _int(r.get("all"))
        rows.append(f"<tr><td>{_e(n)}</td><td>{f'{len(off)} of {total}' if off else 'none'}"
                    + (f"<div class=mut>{_e(', '.join(off[:12]))}</div>" if off else "") + "</td>"
                    f"<td>{_e(sentence(str(r.get('words') or '')[:300]))}</td><td>{_e(sentence(res)) if res else 'none yet'}"
                    + (f"<div class=mut>Still failing: {_e(', '.join(failing[:12]))}</div>" if failing else "") + "</td></tr>")
    body = ("<table><tr><th>library</th><th>indexers left alone after failures</th><th>last look</th><th>last test</th></tr>"
            + "".join(rows) + "</table>" if rows else
            f"<p class='mut emptyl'>{_e(sentence(str(rep.get('off') or 'no library was looked at')))}.</p>")
    return (f"<section id=indexer-retest><h2>Automatic indexer test <span class=mut>{when_text(rep.get('at'), now)}</span>"
            "</h2><p class=mut>When failing indexers hold up a library's upgrade search, Radarr or Sonarr is asked to test "
            "them again, at most once an hour. "
            + ("" if rep.get("mode") == "apply" else "Now it only reports. ")
            + "Its switches are on <a href='/settings?tab=schedule'>Settings → Schedule</a>.</p>" + body + "</section>")


def render_load_report(rep, job=None):
    """Indexers → RSS load per library (the load-report job's last report): how often each library asks its indexers
    for new releases, how much it grabbed in 30 days, and the idle ones, where RSS can be turned off in the arr"""
    # E36: RSS in one plain line, said before anything uses the word
    head = ("<section id=rss-load><h2>RSS load per library</h2><p class=help>RSS is the list of new releases each "
            "indexer publishes. Radarr and Sonarr read it every few minutes and grab a match without a search.</p>")
    if not isinstance(rep, dict):
        if not job:
            return ""
        return head + _report_empty("load-report", "It shows how often each library asks its indexers for new "
                                    "releases (RSS) and which libraries grabbed nothing in 30 days.", job,
                                    "/indexers#rss-load") + "</section>"
    inst = {str(k): v for k, v in (rep.get("instances") or {}).items() if isinstance(v, dict)} \
        if isinstance(rep.get("instances"), dict) else {}
    out = [head, f"<p class=mut>Read {when_text(rep.get('at'))}. Each library's own RSS setting, its indexers with "
                 "RSS on and its grabs in the last 30 days. Nothing is changed.</p>"]
    if not inst:
        out.append("<p class=mut>No library could be read on that run. Check <a href='/apps'>Apps</a>, then run it "
                   "again.</p></section>")
        return "".join(out)
    idle = sorted(n for n, v in inst.items() if v.get("idle"))
    if idle:
        # 1.0.10 (36): the libraries as chips, then what to do and what it leaves working, a line each
        out.append(f"<p class=warn><b>{plural(len(idle), 'library', 'libraries')} grabbed nothing in 30 days</b> but "
                   f"{'checks' if len(idle) == 1 else 'check'} RSS all day:</p>{sc_chips(idle, cap=40)}"
                   "<p class=mut>To spare your indexers, turn RSS off for that library in Radarr/Sonarr: Settings → Indexers "
                   "→ RSS Sync Interval 0.</p><p class=mut>Searches (yours and the upgrade search) still work. New "
                   "releases are then found only by a search.</p>")
    else:
        out.append("<p class=mut>No library is idle: each one grabbed something in the last 30 days, or has RSS "
                   "off already.</p>")
    out.append("<table><tr><th>library</th><th class=num>monitored titles</th><th>RSS check</th>"
               "<th class=num>indexers with RSS on</th><th class=num>RSS checks a day</th>"
               "<th class=num>grabs in 30 days</th><th>what to do</th></tr>")
    for n in sorted(inst):
        v = inst[n]
        iv = _num_or_none(v.get("rss_interval"))
        every = "off" if iv == 0 else f"every {_e(int(iv))} min" if iv else "?"
        g = _num_or_none(v.get("grabs_30d"))
        todo = ("<span class=warn>Idle: turn RSS off in Radarr/Sonarr</span>" if v.get("idle") else
                "<span class=mut>RSS is off</span>" if iv == 0 else "<span class=mut>nothing to do</span>")
        out.append(f"<tr><td>{_e(n)}</td><td class=num>{_int(v.get('monitored')):,}</td><td>{every}</td>"
                   f"<td class=num>{_int(v.get('rss_indexers'))}</td><td class=num>"
                   f"{'-' if iv == 0 else '~' + format(_int(v.get('rss_calls_per_day')), ',')}</td><td class=num>{_e(int(g)) if g is not None else '?'}</td><td>{todo}</td></tr>")
    # live review 2026-12-21 (system-13): why its grab total is higher than Grab results by indexer's on the same page
    out.append("</table><p class=mut>Grabs in 30 days counts every grab Radarr/Sonarr recorded: Sonarr records a "
               "season pack once for each episode in it. Grab results by indexer counts each download once, so its "
               "total is lower.</p></section>")
    return "".join(out)


def _reason_words(r):
    """a blocklist reason as the report keeps it ("queue-clean: stalled", or the arr's own message)"""
    r = str(r or "?")
    if r.startswith("queue-clean: "):
        return "Queue cleaning: " + r[len("queue-clean: "):].replace("_", " ")
    return r


def when_date(at):
    """a report's own date for "As of …": "Dec 20 21:05", escaped ("the last check" when it has none)"""
    d = local_dt(at)
    return _e(f"{d:%b} {d.day} {d:%H:%M}") if d else "the last check"


def queue_reports_fold(html):
    """1.3.0 (F3-6): Queue's two weekly reports in one closed fold at the end: they are history, not what is in the queue"""
    return fold_section("q-reports", "Weekly reports", html, open_=False) if html else ""


def render_blocklist_report(rep, job=None):
    """Queue → Blocklist by reason (the blocklist-report job's last report): each library's blocklist counted by why it
    was blocked (queue cleaning's own reason when it removed it), entries from indexers no longer set up, and good
    releases blocked only for being stalled or slow. Unblocking stays the owner's: in the arr, or Unblock… on the Queue's list"""
    title = "Blocklist, by reason"
    if not isinstance(rep, dict):
        if not job:
            return ""
        return fold_section("q-blrep", title, _report_empty(
            "blocklist-report", "It counts each library's blocklist by why each release was blocked, and finds good "
            "releases blocked only because their download stalled or was slow.", job, "/queue#q-blrep"), open_=False)
    inst = {str(k): v for k, v in (rep.get("instances") or {}).items() if isinstance(v, dict)} \
        if isinstance(rep.get("instances"), dict) else {}
    # APPS-8: the list with Unblock… is named only when it is on the page (it has a row)
    good = any(isinstance(v.get("stalled_good_tier"), list) and v["stalled_good_tier"] for v in inst.values())
    out = [f"<p class=mut>Read {when_text(rep.get('at'))}. Unblocking is your call: in Radarr/Sonarr (Activity → "
           "Blocklist)" + (", or under <a href='#q-blocklisted'>Good releases blocklisted as stalled or slow</a>" if good
                           else "") + ". This list changes nothing.</p>"]
    if not inst:
        out.append("<p class=mut>No library's blocklist could be read on that run. Check <a href='/apps'>Apps</a>, "
                   "then run it again.</p>")
        return fold_section("q-blrep", title, "".join(out), count=0, open_=False)
    total = sum(_int(v.get("count")) for v in inst.values())
    if not total:
        out.append("<p class=mut>Every library's blocklist is empty: nothing is blocked.</p>")
        return fold_section("q-blrep", title, "".join(out), count=0, open_=False)
    mine = any(str((x or [""])[0]).startswith("queue-clean: ") for v in inst.values()
               for x in _lst(v.get("by_reason")) if isinstance(x, list))
    if not mine:
        out.append(f"<p class=mut>None of these were blocked by queue cleaning as of {when_date(rep.get('at'))}, so "
                   "each reason is Radarr/Sonarr's own message.</p>")
    stalls = sum(len(v.get("stalled_good_tier") or []) for v in inst.values() if isinstance(v.get("stalled_good_tier"), list))
    if stalls:
        out.append(f"<p class=warn><b class=ln>{plural(stalls, 'good release')} {'is' if stalls == 1 else 'are'} "
                   "blocked only because the download stalled or was slow.</b><span class=ln>That is often the tracker or the "
                   "client, not the release.</span><span class=ln>Unblock it in Radarr/Sonarr, or with <b>Unblock…</b> under "
                   "<a href='#q-blocklisted'>Good releases blocklisted as stalled or slow</a>, if you want it tried again."
                   "</span></p>")
    # A16: one table for every library (library, why, from indexers you removed, by indexer), the "a removed indexer
    # still blocks" sentence said once above it, not once per indexer per library
    trs, gone_n = [], 0
    for n in sorted(inst):
        v = inst[n]
        if not _int(v.get("count")):
            continue
        reasons = [x for x in _lst(v.get("by_reason")) if isinstance(x, list) and len(x) == 2]
        gone = {str(k): _int(c) for k, c in (v.get("indexer_gone") or {}).items()} \
            if isinstance(v.get("indexer_gone"), dict) else {}
        gone_n += sum(gone.values())
        ixs = [x for x in _lst(v.get("by_indexer")) if isinstance(x, list) and len(x) == 2]
        trs.append(f"<tr><td>{_e(n)}<div class=mut>{plural(_int(v.get('count')), 'release')} blocked</div></td><td>"
                   # 1.0.10 (36): one reason, one indexer a line, never a run-on list
                   + ln_html(f"{_e(_reason_words(r))} <span class=mut>{_int(c):,}</span>" for r, c in reasons[:12])
                   + "</td><td>" + ("<span class=warn>" + ln_html([_e(f"{ix} {c:,}") for ix, c in sorted(
                       gone.items(), key=lambda x: -x[1])[:12]] + ([f"<span class=mut>and {len(gone) - 12} more</span>"]
                                                                  if len(gone) > 12 else [])) + "</span>"
                                    if gone else "<span class=mut>-</span>")
                   + "</td><td class=mut>" + (ln_html(_e(f'{i} {_int(c):,}') for i, c in ixs[:12]) or "-")
                   + "</td></tr>")
    if gone_n:
        out.append(f"<p class=warn><b>{plural(gone_n, 'entry', 'entries')} came from indexers you removed.</b> They "
                   "still block those releases from every indexer: clear them in Radarr/Sonarr (Activity → Blocklist) if "
                   "you want them back.</p>")
    out.append(fold_rows(("blrep",), "<tr><th>library</th><th>why it was blocked</th><th>from indexers you removed"
                                     "</th><th>by indexer</th></tr>", trs))
    # A15: information only, so it starts folded (the actionable lists above are open); its heading says the key
    # numbers
    if gone_n:
        title += f" <span class=mut>({total:,} blocked · {gone_n:,} from indexers you removed)</span>"
    return fold_section("q-blrep", title, "".join(out), count=None if gone_n else total, open_=False)


REGRET_WAIT_DAYS = 14          # a title that got nothing new this long after a removal has had its time
REGRET_SHARE_MIN = 20          # under so many removals a share says nothing


def removal_reasons_html(rep, inst):
    """1.2.7 (I4-3): what came after the removals, a line for each reason. Every removal is in one of: a copy came later, nothing
    in REGRET_WAIT_DAYS, too new to say, can't tell (no time, no movie or series, or a show's name without an episode: nothing
    can be matched to those).
    "Later", never "because": an import after a removal may have come anyway"""
    by, capped = collections.defaultdict(collections.Counter), []
    for n, v in sorted(inst.items()):
        read = local_dt(v.get("kept_at") or rep.get("at"))           # a library not read this time keeps its older rows
        rows = [x for x in (v.get("rows") if isinstance(v.get("rows"), list) else []) if isinstance(x, dict)]
        if len(rows) >= 300:                                         # cmd_removal_regret keeps so many
            capped.append(n)
        for x in rows:
            c, at = by[str(x.get("category") or "unknown reason").replace("_", " ")], local_dt(x.get("at"))
            c["all"] += 1
            name = str(x.get("release") or "").replace("/", " ")
            if x.get("final"):
                c["later"] += 1
                c["worse"] += x.get("regret") is True
                c["blind"] += _num_or_none(x.get("score")) is None or _num_or_none(x.get("final_score")) is None
            elif not at or not read or not (x.get("movieId") or x.get("seriesId")) or x.get("seriesId") and not (
                    arrtool._episodes_named(name) or arrtool._SEASON_IN_NAME_RX.search(name)):
                c["unknown"] += 1
            else:
                c["none" if read - at >= datetime.timedelta(days=REGRET_WAIT_DAYS) else "new"] += 1
    lis = []
    for reason, c in sorted(by.items(), key=lambda x: (-x[1]["all"], x[0])):
        share = f" ({c['later'] * 100 / c['all']:.0f}%)" if c["all"] >= REGRET_SHARE_MIN and c["later"] else ""
        bits = [f"{c['later']:,} got a copy later{share}" + (f", {c['worse']:,} of them a worse one" if c["worse"] else "")
                + (f", {c['blind']:,} with no known score" if c["blind"] else "")] if c["later"] else []
        bits += [f"{c[k]:,} {w}" for k, w in (("none", f"where nothing new came in {REGRET_WAIT_DAYS} days or more"), ("new", "too new to say"),
                                              ("unknown", "can't be told (no time, no title, or no episode in the name)")) if c[k]]
        lis.append(f"<li><b>{_e(sentence(reason))}</b>: {c['all']:,} removed. {'. '.join(bits)}.</li>")
    if not lis:
        return ""
    return ("<h3>What came after, by reason</h3><ul>" + "".join(lis) + "</ul>"
            + ("<p class=mut>Nothing new is no loss when the title already had a file.</p>" if any(c["none"] for c in by.values()) else "")
            + (f"<p class=mut>Only the last 300 removals of {', '.join(_e(n) for n in capped)} are counted.</p>" if capped else ""))


def render_removal_regret(rep, job=None, removing=False):
    """Queue → Removals you might regret (the removal-regret job's last report): each queue-cleaning removal against
    what the title imported afterwards; a regret is a removed release that scored higher than what finally came in.
    Also how long each indexer's grabs lasted before queue cleaning removed them. removing: queue cleaning's removals
    are on"""
    title = "Removals you might regret"
    rules = SCHEDULE_LINKS["qrules"]
    if not isinstance(rep, dict):
        if not job:
            return ""
        return fold_section("q-regret", title, _report_empty(
            "removal-regret", "It checks each download queue cleaning removed against what the title got afterwards, "
            "and lists removals that were better than what came in.", job, "/queue#q-regret"), open_=False)
    out = [f"<p class=mut>Read {when_text(rep.get('at'))}. A regret is a download queue cleaning removed that "
           "scored higher than the copy the title imported later. This list changes nothing.</p>"]
    if not _int(rep.get("removals")):
        out.append(f"<p class=mut>Queue cleaning had removed nothing as of {when_date(rep.get('at'))}, so there was nothing "
                   "to compare. Its removals are on: this report's next run compares what they took off.</p>" if removing
                   else
                   f"<p class=mut>Queue cleaning had removed nothing as of {when_date(rep.get('at'))}, so there was nothing "
                   "to compare. This fills in after its removals are on (<a href='" + schedule_href("queue-clean")
                   + "'>Settings → "
                   "Schedule</a>, Queue cleaning) and it has removed something.</p>")
        return fold_section("q-regret", title, "".join(out), count=0, open_=False)
    inst = {str(k): v for k, v in (rep.get("instances") or {}).items() if isinstance(v, dict)} \
        if isinstance(rep.get("instances"), dict) else {}
    if not inst:
        out.append(f"<p class=mut>Queue cleaning removed {plural(_int(rep.get('removals')), 'download')}, but no "
                   "library's history could be read to compare them. Check <a href='/apps'>Apps</a>, then run it "
                   "again.</p>")
        return fold_section("q-regret", title, "".join(out), count=0, open_=False)
    out.append(removal_reasons_html(rep, inst))
    rows = [dict(x, instance=n) for n, v in sorted(inst.items()) for x in v.get("rows") or []
            if isinstance(x, dict) and x.get("regret") is True]
    n_rem = sum(len(v.get("rows") or []) for v in inst.values() if isinstance(v.get("rows"), list))
    if rows:
        cats = collections.Counter(str(x.get("category") or "?") for x in rows).most_common(1)[0]
        # 1.0.10 (36): the count, the most common reason and what to do: a line each
        out.append(f"<p class=warn><b class=ln>{plural(len(rows), 'removal')} of {n_rem:,} scored higher than what "
                   f"came in later.</b><span class=ln>Most were removed as {_e(cats[0].replace('_', ' '))}.</span>"
                   f"<span class=ln>If one reason keeps coming up, loosen that rule on <a href='{_e(rules)}'>Settings → "
                   "Rules → Queue cleaning rules</a>. To get a better copy now, search the title again in Radarr/Sonarr."
                   "</span></p>")
        trs = [f"<tr><td>{_e(x.get('title') or '?')}<div class='mut small'>{_e(str(x.get('release') or '')[:160])}"
               f"</div></td><td>{_e(x['instance'])}</td><td>{_e(str(x.get('category') or '?').replace('_', ' '))}</td>"
               f"<td class=num>{_e(x.get('score')) if _num_or_none(x.get('score')) is not None else '?'}</td>"
               f"<td class=num>{_e(x.get('final_score')) if _num_or_none(x.get('final_score')) is not None else '?'}"
               f"<div class='mut small'>{_e(str(x.get('final') or '')[:160])}</div></td>"
               f"<td>{_e(str(x.get('at') or '')[:10])}</td></tr>" for x in rows[:100]]
        out.append(fold_rows(("regret",), "<tr><th>title and the release removed</th><th>library</th><th>removed as"
                                         "</th><th class=num>its score</th><th class=num>score of what came in</th>"
                                         "<th>removed</th></tr>", trs) + more_rows(len(rows), 100))
    else:
        # 1.1.3 (OPS-11): only a removal whose title got a copy later, both scores known, says anything
        cmp_ = sum(1 for v in inst.values() for x in v.get("rows") or [] if isinstance(x, dict) and x.get("final")
                   and _num_or_none(x.get("score")) is not None and _num_or_none(x.get("final_score")) is not None)
        rest = n_rem - cmp_
        if not cmp_:
            out.append(f"<p class=mut>{plural(n_rem, 'download')} removed. None can be compared yet: no title has a later "
                       "copy with a known score.</p>")
        else:
            out.append(f"<p class=ok>None of the {plural(cmp_, 'removal')} with a later copy scored higher than it: there, "
                       "queue cleaning's rules didn't cost you a better copy.</p>"
                       + (f"<p class=mut>{rest:,} more can't be compared yet: no later copy with a known score.</p>"
                          if rest else ""))
    med = [(n, str(ix), h) for n, v in sorted(inst.items()) if isinstance(v.get("hours_to_removal_median"), dict)
           for ix, h in sorted(v["hours_to_removal_median"].items()) if _num_or_none(h) is not None]
    if med:
        out.append("<details><summary>Hours from grab to removal, by indexer</summary><p class=mut>The typical "
                   "(median) time a grab from each indexer lasted before queue cleaning removed it. An indexer whose "
                   "grabs go within hours often sends fakes or dead torrents: <a href='/indexers'>Indexers</a> "
                   "has its scorecard.</p><table><tr><th>library</th><th>indexer</th><th class=num>hours</th></tr>"
                   + "".join(f"<tr><td>{_e(n)}</td><td>{_e(ix)}</td><td class=num>{_e(h)}</td></tr>" for n, ix, h in med)
                   + "</table></details>")
    return fold_section("q-regret", title, "".join(out), count=len(rows), open_=bool(rows))


def render_backup_check(rep, job=None):
    """Apps: each arr's newest backup and whether its database reads back (the backup-check job's last report)"""
    tag = "" if isinstance(rep, dict) else " <span class='pill p-mut'>not checked yet</span>"
    head = (f"<section id=arr-backups><h2>Radarr's and Sonarr's own backups{tag}</h2><p class=mut>Not to be confused "
            "with the backups above: these are the zips Radarr and Sonarr make themselves.</p>")
    if not isinstance(rep, dict):
        off = bool(job) and not job.get("enabled")
        btn = ((run_now_cell("backup-check", job, "/backups") if job.get("enabled") else
                turn_on_form("backup-check", "/backups")) if job else "")
        return (head + "<p class=mut>No backup check yet. The Radarr and Sonarr backup check opens each app's newest backup zip and "
                "checks its database with sqlite's integrity check, on a copy."
                + (f" Turn it on under <a class=nw href='{schedule_href('backup-check')}'>Settings → Schedule</a>." if off
                   else "") + "</p>" + btn + "</section>")
    out = [head, f"<p class=mut>checked {when_text(rep.get('at'))}. It opens each app's newest zip in its Backups folder. The "
                 "database inside is copied out and checked Read only (config.xml in it is never opened).</p>"]
    if rep.get("note"):
        # the job's own words, and where the connection is set when that is what it needs
        note = str(rep["note"])
        out.append(f"<p class=warn>{settings_links_html(note + (' Set it on Settings → General → Connection.' if 'connection method' in note else ''))}</p>")
    inst = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
    if inst:
        out.append("<table><tr><th>app</th><th>newest backup</th><th>made</th><th>database</th></tr>")
        for n, r in sorted(inst.items()):
            if not isinstance(r, dict):
                continue
            ok = r.get("ok") is True
            res = "; ".join(_strs(r.get("result")))[:300]
            age = r.get("age_days")
            known = isinstance(age, (int, float)) and not isinstance(age, bool)
            old = known and age > BACKUP_STALE_DAYS
            # the zip's own time (the file's, in this container's zone, named on hover), whole days: never "3.5 days",
            # and the same whole number as the amber line under it
            days = ("today" if known and age < 1 else f"{plural(int(age), 'day')} ago" if known else "")
            dt = local_dt(r.get("made"))
            z = f" {zone_name()}" if zone_name() else ""
            made = (f"<time title='{dt:%Y-%m-%d %H:%M}{_e(z)}'>{_e(days)}</time>" if dt and days else
                    when_text(r.get("made"), zone=True) if dt else
                    _e(str(r.get("made") or "-")[:16].replace("T", " ")) + (f"<div class=mut>{_e(days)}</div>"
                                                                             if days else ""))
            stale = (f"<div class=warn>The newest backup is {plural(int(age), 'day')} old: check Radarr/Sonarr's backup "
                     "schedule (System → Backup there), or make one now.</div>" if old else "")
            out.append(f"<tr><td>{_e(n)}</td><td>{_e(r.get('backup') or '-')}<div class=mut>"
                       f"{_e(backup_size_text(r.get('size')) if r.get('size') else '')}</div></td>"
                       f"<td class={'warn' if old else ''}>{made}"
                       f"</td><td class={'warn' if ok and old else 'ok' if ok else 'bad'}>"
                       f"{'reads back fine' if ok else _e(res or 'problem')}{stale}"
                       + ("" if ok else "<div class=mut>Make a new backup in Radarr/Sonarr (System → Backup), then Check "
                          "again.</div>") + "</td></tr>")
        out.append("</table>")
    elif not rep.get("note") and not rep.get("archived"):
        out.append("<p class=mut>No app backup folder found under the appdata mount.</p>")
    if rep.get("archived"):
        k = len(rep["archived"])
        out.append(f"<p class=mut>Not checked: {plural(k, 'archived copy', 'archived copies')} "
                   f"({_e(', '.join(rep['archived'][:10]))}{' …' if k > 10 else ''}). No app runs there to make a new "
                   "backup.</p>")
    if job:
        out.append(f"<div>{run_now_cell('backup-check', job, '/backups', 'Check again')}</div>")
    out.append("</section>")
    return "".join(out)


BACKUP_STALE_DAYS = 14       # an arr's newest backup older than this is amber: its backup schedule may be off


def backup_size_text(b):
    """an arr backup zip's size: MB under 1 GB (they are small: "0 GB" said nothing), else as size_text"""
    if not isinstance(b, (int, float)) or isinstance(b, bool):
        return "-"
    if b < 1e9:
        mb = b / 1e6
        return f"{mb:.1f} MB" if mb < 10 else f"{mb:.0f} MB"
    return size_text(b)


def clean_backup_check(rep):
    """backup-check.json as the page reads it: plain values only"""
    if not isinstance(rep, dict):
        return None
    inst = {}
    # 1.1.3 (CHG-7): archived copies are named under the table. A report from before that has them among its rows
    arch = [str(x)[:100] for x in rep["archived"] if isinstance(x, str)] if isinstance(rep.get("archived"), list) else None
    for n, r in (rep.get("instances") or {}).items() if isinstance(rep.get("instances"), dict) else []:
        if isinstance(r, dict):
            if "archived" not in rep and arrtool._archived_folder(n):
                arch = (arch or []) + [str(n)[:100]]
                continue
            inst[str(n)[:100]] = {"backup": str(r.get("backup") or "")[:200] or None, "ok": r.get("ok") is True,
                                  "made": str(r.get("made") or "")[:25], "result": _strs(r.get("result"))[:5],
                                  "size": r.get("size") if isinstance(r.get("size"), int) else None,
                                  "age_days": r.get("age_days") if isinstance(r.get("age_days"), (int, float)) and
                                  not isinstance(r.get("age_days"), bool) else None}
    return {"at": str(rep.get("at") or "")[:25] or None, "note": str(rep["note"])[:300] if rep.get("note") else None,
            "instances": inst, "archived": arch or []}


WANTED_TABS = collections.OrderedDict([("missing", "Missing"), ("cutoff", "Below cutoff"), ("calendar", "Calendar"),
                                       ("gaps", "Collection gaps")])


# a library with nothing on the list shown, in words (the every-library view's line under its tabs)
WANTED_ZERO_WORDS = {"missing": "No missing titles in", "cutoff": "No titles below their quality cutoff in",
                     "calendar": "Nothing coming out in the next two weeks in"}

# the every-library view's library tabs: what their number counts, for the list shown
# the lists by name, for a sentence about one that couldn't be read
WANTED_LIST_WORDS = {"missing": "Missing list", "cutoff": "Below cutoff list", "calendar": "Calendar"}
WANTED_NOT_READ = "<span class='c cmut'>not read</span>"
WANTED_CHIP_WORDS = {"missing": "missing", "cutoff": "below cutoff", "calendar": "coming"}

WANTED_SORT_LABELS = collections.OrderedDict([("newest", "Newest first"), ("oldest", "Oldest first"),
                                              ("title", "Title A–Z")])


def _wsort(sort):
    """a sort for a URL: the default (newest) is left out"""
    return sort if sort in WANTED_SORT_LABELS and sort != "newest" else None


def wanted_href(lib, page_n=None, tab=None, sort=None):
    """one library's Wanted tab (Missing when tab is None), page page_n of its list, in the given order"""
    return page_url("/wanted", lib=lib, tab=tab if tab in WANTED_TABS and tab != "missing" else None,
                    sort=_wsort(sort) if tab in (None, "missing", "cutoff") else None,
                    page=page_n if page_n and page_n > 1 else None)


def wanted_queued(rep, now=None):
    """1.2.6: what the last queue check saw in the queues -> {"at", "movies": {(library, movie id)}, "episodes": {(library,
    episode id)}}, or None when that report is missing or too old to say. A title it doesn't name says nothing. A library that didn't
    answer that check is left out"""
    at = local_dt(rep.get("at")) if isinstance(rep, dict) and isinstance(rep.get("at"), str) else None
    rows = [x for x in rep["queued"] if isinstance(x, dict)] if isinstance(rep, dict) and isinstance(rep.get("queued"), list) else []
    if at is None or not rows or ((now or datetime.datetime.now()) - at).total_seconds() > WANTED_QUEUE_FRESH:
        return None
    old = rep["kept"] if isinstance(rep.get("kept"), dict) else {}
    rows = [x for x in rows if x.get("instance") not in old]
    return {"at": rep["at"], "movies": {(x.get("instance"), x["movieId"]) for x in rows if _int(x.get("movieId")) > 0},
            "episodes": {(x.get("instance"), e) for x in rows if isinstance(x.get("episodes"), list) for e in x["episodes"]}}


def wanted_mark(x, queued, lib=None):
    """a library's Wanted read with "in_queue" on each missing or below cutoff row the queue holds (a copy)"""
    if not isinstance(x, dict) or not queued:
        return x
    n, x = lib or x.get("instance"), dict(x)

    def mark(rows):
        return [dict(r, in_queue=True) if isinstance(r, dict) and (
            (n, r.get("item")) in queued["movies"] if x.get("app") == "radarr" else (n, r.get("ep_id")) in queued["episodes"])
            else r for r in rows]
    for k in ("missing", "cutoff"):
        if isinstance(x.get(k), dict) and isinstance(x[k].get("rows"), list):
            x[k] = dict(x[k], rows=mark(x[k]["rows"]))
    if isinstance(x.get("rows"), list):          # a find's whole list
        x["rows"] = mark(x["rows"])
    return x


def wanted_queued_html(rows, queued):
    """under a list with a title that is in the queue: when the queue was looked at"""
    if not queued or not any(isinstance(r, dict) and r.get("in_queue") for r in rows):
        return ""
    return f"<p class=mut>“In the queue” is as the <a href='/queue'>Queue</a> check saw it {when_text(queued['at'])}.</p>"


def _wanted_state(r):
    """a row's second line: what the file is and what the profile wants, and whether it is in the queue"""
    have, want = str(r.get("have") or ""), str(r.get("want") or "")
    q = f"{have}, wants {want}" if have and want and have != want else ""
    pill = "<span class='pill p-run'>in the queue</span>" if r.get("in_queue") else ""
    return (f"<div class=mut>{_e(q)}</div>" if q else "") + (f"<div>{pill}</div>" if pill else "")


def wanted_find_form(lib, tab, sort, q):
    """the find box of one library's Missing or Below cutoff list: a plain GET form, read when it is sent"""
    keep = "".join(f"<input type=hidden name={k} value='{_e(v)}'>" for k, v in (
        ("lib", lib), ("tab", tab if tab != "missing" else None), ("sort", _wsort(sort))) if v)
    return (f"<form class=filters method=get action='/wanted' role=search>{keep}"
            + q_input(q, "find a title on this list", "wq").replace(">Filter</label>", ">Find a title</label>") + "<button>Find</button>"
            + (f" <a href='{_e(wanted_href(lib, None, tab, sort))}'>Show the whole list</a>" if q else "") + "</form>")


def wanted_find(x, q):
    """the rows of a whole list (wanted_whole) whose title matches q, as Find matches: accents and punctuation ignored, a
    year counts as a word"""
    ws = find_words(q)
    return [r for r in x.get("rows") or [] if isinstance(r, dict) and ws and
            find_match(ws, f"{r.get('title') or ''} {r.get('year') or ''}") is not None]


def _wanted_found_html(x, lib, tab, sort, q, back, libs, queued):
    """what the find box found in one library's list, and how much it looked through"""
    app, rows = x.get("app"), [r for r in x.get("rows") or [] if isinstance(r, dict)]
    hits = wanted_find(x, q)
    if app == "sonarr":
        n_t = len({r.get("item") for r in rows})
        looked = f"{plural(n_t, 'show')} ({plural(len(rows), 'episode')})"
    else:
        looked = plural(len(rows), "movie")
    items = _wanted_merge([(app, lib, r) for r in hits], sort)
    said = (f"Looked through {looked} on this list, read {when_text(x.get('at'))}."
            + (f" The list is longer than that: it holds {_int(x.get('total')):,}." if x.get("cut") else "")
            + (f" Showing the first {WANTED_FIND_MAX} of {len(items):,}: type more of the title." if len(items) > WANTED_FIND_MAX else ""))
    shown = [i[2] for i in items[:WANTED_FIND_MAX]]
    return (f"<section id={tab}><h2>“{_e(q)}” in the {_e(WANTED_LIST_WORDS[tab])} <span class=mut>({len(items):,})</span></h2>"
            f"<p class=mut>{said}</p>" + wanted_failed_html(lib, x, wanted_href(lib, None, tab, sort) + "&fresh=1")
            + (wanted_queued_html(shown, queued) + _wanted_table(app, lib, shown, back, libs, "released" if app == "radarr" else "air date",
                                                                 split=tab == "missing") if shown else
               f"<p class='mut emptyl'>No title here matches “{_e(q)}”.</p>") + "</section>")


def wanted_all_href(tab=None, sort=None):
    """every library's Wanted: Missing (tab None), Cutoff unmet or Calendar"""
    return page_url("/wanted", all=1, tab=tab if tab in ("cutoff", "calendar") else None,
                    sort=_wsort(sort) if tab in (None, "missing", "cutoff") else None)


def _wanted_sort_bar(href, sort):
    """the order links of a Missing or Cutoff unmet list; href(sort) -> its URL"""
    return ("<div class='qf sub' role=navigation aria-label='Order'><span class=mut>Sort:</span>" + "".join(
        f"<a href='{_e(href(k))}'{' aria-current=page' if k == sort else ''}>{_e(v)}</a>"
        for k, v in WANTED_SORT_LABELS.items()) + "</div>")


WANTED_NOT_OUT = "<span class=mut>not out yet</span>"


def wanted_acts(app, lib, r, back, libs, future=False):
    """a Wanted or calendar row's buttons: Search now and Interactive Search (the existing safe commands). future: a
    calendar row that hasn't come out yet (nothing to find before it airs)"""
    if future:
        return WANTED_NOT_OUT
    where = f"<span class=mut>search it in {_e(APP_NAMES.get(app, 'Radarr/Sonarr'))}</span>"
    if lib not in (libs or {}) or _int(r.get("item")) <= 0:
        return where
    base = {"instance": lib, "item": str(_int(r["item"])), "title": str(r.get("title") or "")[:200]}
    if app == "sonarr":
        if _int(r.get("ep_id")) <= 0:
            # no episode to search here: the title's own page has its Search buttons (never a dead end)
            return f"<a class=btn href='{_e(title_href(lib, _int(r['item'])))}'>Open the title →</a>"
        ep = dict(base, episode=str(_int(r["ep_id"])))
        return (act_form(dict(ep, do="episode-search", label="Search now"), back, "pri") +
                act_form(dict(ep, do="episode-releases", label="Interactive Search"), back, "small"))
    return (act_form(dict(base, do="search", label="Search now"), back, "pri") +
            act_form(dict(base, do="releases", label="Interactive Search"), back, "small"))


# 1.3.0 (M7-6, the owner's yes of 2026-12-29): tick boxes on Missing and Below cutoff, and Search the ticked…: To fix's own bulk
# search (FIX_BULK_ACT_POST, kind search): its cap of 10, its confirm that lists each one, its journal lines
WANTED_GONE_WORDS = "it isn't on the Wanted lists read last, or isn't out yet"
WANTED_TICK_FORM = "wsearch"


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


def wanted_tick(app, lib, r, libs, season=False):
    """the tick box of a Wanted row that has a Search button ("" for one that hasn't); season: a show's heading row of one season"""
    got = [x for x in wanted_ticks(app, lib, r) if (x[1].get("do") == "search") == (season or app == "radarr")]
    if not got or lib not in (libs or {}):
        return ""
    return (f"<label class='mut pick'><input type=checkbox form={WANTED_TICK_FORM} name=id value='{_e(got[0][0])}' class=bsel "
            f"aria-label='Select {_e(wanted_tick_name(app, r, got[0][1])[:120])} for Search the ticked'><span class=sr>Select</span></label>")


def wanted_tick_bar(back):
    """the bar under a list with tick boxes"""
    spec = FIX_BULK_ACTS["search"]
    why = NOPASS_TIP_ONE if not PAGE_AUTH_FN() else "Report only is on: nothing is searched" if REPORT_ONLY_FN() else ""
    return bulk_bar(WANTED_TICK_FORM, FIX_BULK_ACT_POST, back, [
        f"<button class=bfirst disabled title='{_e(why)}'>{_e(spec['button'])}</button> " if why else
        f"<button class=bfirst name=kind value=search title='Lists them and asks first (at most {spec['max']} a press)'>{_e(spec['button'])}"
        "</button> "], "<span class='mut tkoff'>Tick rows first. </span>" + bulk_caps_line([("to search", spec["max"])]), lead="")


# a Radarr calendar row's kind, in words
RELEASE_KIND_WORDS = {"digital": "Digital release", "physical": "Physical release", "cinemas": "In cinemas",
                      "incinemas": "In cinemas", "inCinemas": "In cinemas",
                      "in cinemas": "In cinemas"}         # library-11: the calendar's own word, capitalized like the rest


def wanted_date(x, year=False):
    """a Wanted date as every page shows a day: "Sep 20 2002" ("Sep 20" this year; the ISO date on hover); "-" for
    none. x: a Wanted row (its day as the Calendar files it: _cal_day) or a date text. An air time in UTC
    ("2026-12-15T01:00:00Z") is moved to this machine's time first, so Missing and the Calendar date an episode
    alike; its hover names the local time and zone"""
    r = x if isinstance(x, dict) else {"date": x}
    raw = _cal_day(r)
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return _e(raw or "-")
    t = local_dt(r.get("date")) if _utc_time(r) else None
    tip = f"{raw} {t:%H:%M} {zone_name()}".strip() if t else raw
    lbl = day_label(raw)
    if year and not re.search(r" \d{4}\Z", lbl):
        lbl += f" {raw[:4]}"            # library-9: a range that crosses a year says the year on both ends
    return f"<time title='{_e(tip)}'>{_e(lbl)}</time>"


def _utc_time(r):
    """a Wanted row's date is a moment (an episode's air time, with a Z or an offset), not a plain day: a Radarr
    row's dates (it carries "kind") are days, written at midnight UTC, and stay the day they name"""
    d = str(r.get("date") or "")
    return "kind" not in r and bool(re.search(r"T\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)\Z", d))


def _cal_release(app, r):
    """a calendar row's release column: an episode's local air time, a movie's kind of release in words"""
    if app == "sonarr":
        t = local_dt(r.get("date")) if "T" in str(r.get("date") or "") else None
        return f"{t:%H:%M}" if t else "-"
    k = str(r.get("kind") or "")
    return _e(RELEASE_KIND_WORDS.get(k, k.capitalize() if k else "-"))


def _wanted_row_html(app, lib, r, back, libs, show_lib=False, show_date=True, future=False, also=()):
    """also: other libraries that hold the same release on the same day (the calendar on every library groups them
    into this one row, its libraries as pills; 1.0.6 R7). A row whose file is on disk (the calendar lists those too)
    says so with a link to its title, and has no search button (1.1.3, LIB-10)"""
    rid = row_id("w", lib, r.get("item"), r.get("ep_id") or "")
    yr = f" ({_int(r['year'])})" if r.get("year") else ""
    ep = ""
    if app == "sonarr":
        num = (f"S{_int(r.get('season')):02d}E{_int(r.get('episode')):02d}"
               if r.get("season") is not None and r.get("episode") is not None else "")
        ep = f"<div>{_e(num)} <span class=mut>{_e(r.get('ep_title') or '')}</span></div>"
    # E36: which date it is in words ("Digital release"), not the arr's bare id ("digital")
    kind = (f"<div class=mut>{_e(RELEASE_KIND_WORDS.get(str(r['kind']), str(r['kind'])))}</div>"
            if r.get("kind") else "")
    title = str(r.get("title") or "?")
    where = ("<div class=callibs>" + " ".join(f"<span class='pill lab'>{_e(n)}</span>" for n in (lib, *also))
             + "</div>" if also else f"<div class=mut>{_e(lib)}</div>" if show_lib else "")
    cell = with_poster(lib, r.get("item"), title, title_link(title + yr, lib, r.get("item"), libs) + ep + _wanted_state(r) + where,
                       lead=wanted_tick(app, lib, r, libs) if show_date and not future else "")
    when = (f"<td>{wanted_date(r)}{kind}</td>" if show_date else f"<td>{_cal_release(app, r)}</td>")
    if r.get("has_file") and not show_date:
        ref = title_href(lib, r["item"]) if _int(r.get("item")) > 0 else ""
        have = f"<a class='pill p-ok' href='{_e(ref)}'>have it</a>" if ref else "<span class='pill p-ok'>have it</span>"
        return f"<tr id='{rid}'><td>{cell}</td>{when}<td class='act fx'><div class=acts>{have}</div></td></tr>"
    return (f"<tr id='{rid}'><td>{cell}</td>{when}<td class='act fx'><div class=acts>"
            f"{wanted_acts(app, lib, r, row_back(back, rid), libs, future)}</div></td></tr>")


def _wanted_ep_row(lib, r, back, libs, future=False):
    """an episode under its show's heading row: the number and title only (the show and poster are above it)"""
    rid, ep, date, acts = _wanted_ep_parts(lib, r, back, libs, future)
    return (f"<tr id='{rid}' class=wsub><td>{ep}</td><td>{date}</td><td class='act fx'><div class=acts>{acts}</div>"
            "</td></tr>")


def _wanted_ep_parts(lib, r, back, libs, future=False):
    """an episode row's id and its three parts (number and title, date, buttons), as Html"""
    rid = row_id("w", lib, r.get("item"), r.get("ep_id") or "")
    num = (f"S{_int(r.get('season')):02d}E{_int(r.get('episode')):02d}"
           if r.get("season") is not None and r.get("episode") is not None else "")
    return (rid, f"<div class=ep>{'' if future else wanted_tick('sonarr', lib, r, libs)}{_e(num)} <span class=mut>{_e(r.get('ep_title') or '')}</span></div>" + _wanted_state(r),
            wanted_date(r), wanted_acts("sonarr", lib, r, row_back(back, rid), libs, future))


def _wanted_ep_li(lib, r, back, libs, future=False):
    """a folded episode (Show N more episodes): the row's parts as a list item, so the list's table holds no table
    inside it (a phone's cards and the table's roles stay on the whole list)"""
    rid, ep, date, acts = _wanted_ep_parts(lib, r, back, libs, future)
    return (f"<li id='{rid}' class=wsub><div class=wgc>{ep}</div><div class=wgc>{date}</div>"
            f"<div class='wgc act'><div class=acts>{acts}</div></div></li>")


def wanted_future(r, today=None):
    """a Wanted row that hasn't come out: Radarr says it isn't available yet, or its date (as the row shows it, in
    this machine's time) is after today"""
    if r.get("available") is False:
        return True
    if r.get("available") is True:
        return False
    day = _cal_day(r)
    return bool(day) and day > (today or datetime.date.today().isoformat())


def wanted_split(items, today=None):
    """([(app, lib, row)] out now, [(app, lib, row)] not out yet), each in the order given"""
    flags = [wanted_future(x[2], today) for x in items]
    return [x for x, f in zip(items, flags) if not f], [x for x, f in zip(items, flags) if f]


WANTED_SEASON_BUTTONS = 3        # a show's heading row on Wanted: one Search season button per season, up to this many (the newest)


def season_search_act(lib, item, title, sn, hint="", plain=True):
    """the one season search button (Wanted, Upgrades): /act's fields for one season of one series. plain False: the
    season's Interactive Search instead, which lists releases and grabs nothing by itself"""
    act = {"instance": lib, "item": str(_int(item)), "title": str(title)[:200], "season": str(sn),
           "do": "search" if plain else "releases",
           "label": f"{'Search' if plain else 'Interactive Search'} season {sn}"}
    return dict(act, hint=hint) if hint and plain else act


def season_fold(lis, cols, what, hint=""):
    """the row under a season's row: its own rows as a folded list ("The 15 episodes"), no script. A list, not a
    table inside the table: a nested table keeps the whole list from being a phone's cards. hint: what is in there,
    after the count"""
    hint = f" <span class=mut>· {_e(hint)}</span>" if hint else ""
    return (f"<tr class=wgx><td colspan={cols}><details class=wgm><summary>The {plural(len(lis), what)}{hint}</summary>"
            f"<ul class=wgt>{''.join(lis)}</ul></details></td></tr>")


def _wanted_group_head(lib, rows, back, libs, show_lib=False, future=False):
    """a show's heading row over its episodes on this page: poster, name, how many, and Search season when they are
    all one season (the existing one-season search); none when they haven't aired (future)"""
    r = rows[0]
    title = str(r.get("title") or "?")
    yr = f" ({_int(r['year'])})" if r.get("year") else ""
    seasons = {r_.get("season") for r_ in rows}
    rid = row_id("w", lib, r.get("item"), "s" + "-".join(str(x) for x in sorted(seasons, key=str)))
    act = ""
    # 1.3.0 (F5-4): the newest seasons first, the specials (season 0) last
    nums = sorted({_int(x) for x in seasons if x is not None}, key=lambda s: (s == 0, -s))
    if nums and lib in (libs or {}) and _int(r.get("item")) > 0 and not future:
        act = "".join(act_form(season_search_act(lib, r["item"], title, sn, SEASON_SEARCH_HINT), row_back(back, rid), "small")
                      for sn in nums[:WANTED_SEASON_BUTTONS])
        if len(nums) > WANTED_SEASON_BUTTONS:
            act += (f"<a class='btn small' href='{_e(title_href(lib, r['item']))}'>"
                    f"{plural(len(nums) - WANTED_SEASON_BUTTONS, 'more season')} →</a>")
    # R2 (S01-5): one row a show: how many, which episodes and which days ("6 episodes · S04E01–E06"; "Dec 14–19")
    span = _wanted_ep_span(rows)
    span = f"<span class=dsep> · </span><span class=nw>{span[3:]}</span>" if span else ""      # "S04E14–E50" never breaks at its dash
    cell = with_poster(lib, r.get("item"), title, title_link(title + yr, lib, r.get("item"), libs) +
                       f" <span class=mut>· {plural(len(rows), 'episode')}{span}</span>" + _wanted_group_state(rows) +
                       (f"<div class=mut>{_e(lib)}</div>" if show_lib else ""),
                       lead=wanted_tick("sonarr", lib, r, libs, season=True) if len(nums) == 1 and not future else "")
    return (f"<tr id='{rid}' class=grp><td>{cell}</td><td>{_wanted_day_span(rows)}</td><td class='act fx'>"
            f"<div class=acts>{act}</div></td></tr>")


def _wanted_group_state(rows):
    """a show's heading: its quality line when every episode here has the same one, and how many are in the queue"""
    same = {(r.get("have"), r.get("want")) for r in rows}
    n = sum(1 for r in rows if r.get("in_queue"))
    return ((_wanted_state(dict(rows[0], in_queue=False)) if len(same) == 1 else "")
            + (f"<div><span class='pill p-run'>{n:,} in the queue</span></div>" if n else ""))


def _wanted_ep_span(rows):
    """" · S04E01–E06" (one season) or " · S01E03–S02E05": the first and last episode of a show's group, '' when the
    rows carry no numbers"""
    eps = sorted((_int(x.get("season")), _int(x.get("episode"))) for x in rows
                 if x.get("season") is not None and x.get("episode") is not None)
    if not eps:
        return ""
    eps = sorted(set(eps))
    (s0, e0), (s1, e1) = eps[0], eps[-1]
    if (s0, e0) == (s1, e1):
        return f" · S{s0:02d}E{e0:02d}"
    if s0 == s1 and e1 - e0 + 1 != len(eps):
        # live review (library-9): episodes with gaps ("2 episodes · S03E01–E06" read as six): each one, or "with
        # gaps" when there are many
        if len(eps) <= 4:
            return f" · S{s0:02d}" + ", ".join(f"E{e:02d}" for _s, e in eps)
        return f" · S{s0:02d}E{e0:02d}–E{e1:02d}, with gaps"
    return f" · S{s0:02d}E{e0:02d}–" + (f"E{e1:02d}" if s0 == s1 else f"S{s1:02d}E{e1:02d}")


def _wanted_day_span(rows):
    """a show's group's days as the rows show them: one day, or the first–last ("Dec 14–Dec 19")"""
    days = sorted({_cal_day(x) for x in rows if _cal_day(x)})
    if not days:
        return ""
    lo = next(x for x in rows if _cal_day(x) == days[0])
    hi = next(x for x in rows if _cal_day(x) == days[-1])
    if len(days) == 1:
        return wanted_date(lo)
    # live review (library-9): "Jul 30 2025–Jun 24" read backwards: a range across years names both years
    both = days[0][:4] != days[-1][:4]
    return f"{wanted_date(lo, both)}–{wanted_date(hi, both)}"


def wanted_series_together(items):
    """A18: a show's episodes on one list, together under its first (newest, in newest-first order) place: one
    heading row and one Search season button per season, never the same show split into several groups by the
    other titles' dates in between. A movie or a row with no title id stays where it is"""
    first, groups = [], {}
    for x in items:
        app, lib, r = x
        key = (lib, r.get("item")) if app == "sonarr" and r.get("item") is not None else None
        if key is None:
            first.append([x])
        elif key in groups:
            groups[key].append(x)
        else:
            groups[key] = [x]
            first.append(groups[key])
    return [x for g in first for x in g]


def _wanted_rows_html(items, back, libs, show_lib=False, date_head="air date", first_head="title", future=False,
                      key="wanted"):
    """a Missing or Cutoff unmet list: [(app, lib, row)] in order. Consecutive episodes of one show (same library) sit
    under one heading row with its poster; a single episode or a movie is one row as before. A long list folds by
    title, never between a show's heading and its episodes ("Show N more titles"). future: rows not out yet (no
    search buttons)."""
    head = (f"<!--nofold--><tr><th>{_e(first_head)}</th><th>{_e(date_head)}</th><th class=act><span class=sr>actions"
            "</span></th></tr>")
    items = wanted_series_together(items)
    chunks = []
    i = 0
    while i < len(items):
        app, lib, r = items[i]
        j = i + 1
        if app == "sonarr" and r.get("item") is not None:
            while j < len(items) and items[j][0] == "sonarr" and items[j][1] == lib and \
                    items[j][2].get("item") == r.get("item"):
                j += 1
        if j - i > 1:
            grp = [x[2] for x in items[i:j]]
            chunks.append(_wanted_group_head(lib, grp, back, libs, show_lib, future) +
                          _wanted_group_eps(lib, grp, back, libs, future))
        else:
            chunks.append(_wanted_row_html(app, lib, r, back, libs, show_lib, future=future))
        i = j
    return fold_rows((key, back, future), head, chunks, what="titles") + (
        wanted_tick_bar(back) if any(f"form={WANTED_TICK_FORM} " in c for c in chunks) else "")


WANTED_GROUP_SHOWN = 0         # a show's episodes listed under its heading before "Show N more episodes" (R2: none)


def _wanted_group_eps(lib, grp, back, libs, future=False):
    """a show's episode rows under its heading: the first WANTED_GROUP_SHOWN, the rest folded in the row after them
    (a plain <details>, no script), so one long-running show doesn't push every other title down the list. R2
    (S01-5): every episode folds (the heading row says which and has Search season)"""
    if len(grp) <= WANTED_GROUP_SHOWN + (1 if WANTED_GROUP_SHOWN else 0):
        return "".join(_wanted_ep_row(lib, x, back, libs, future) for x in grp)
    rest = [_wanted_ep_li(lib, x, back, libs, future) for x in grp[WANTED_GROUP_SHOWN:]]
    word = f"Show {len(rest):,} more episodes" if WANTED_GROUP_SHOWN else f"The {len(rest):,} episodes"
    # a list, not a table inside the table: a nested table keeps the whole list from being a phone's cards
    return ("".join(_wanted_ep_row(lib, x, back, libs, future) for x in grp[:WANTED_GROUP_SHOWN])
            + f"<tr class=wgx><td colspan=3><details class=wgm><summary>{word}</summary>"
            f"<ul class=wgt>{''.join(rest)}</ul></details></td></tr>")


def _wanted_list_html(items, back, libs, show_lib=False, date_head="air date", first_head="title", more=""):
    """a Missing list: what is out now first (with its search buttons), then a folded "Not out yet (N)" group with
    no Search now, soonest first. more: the words (Html) for a page with nothing out yet while later pages remain:
    where the released titles are"""
    now_, later = wanted_split(items)
    out = []
    if now_:
        out.append(_wanted_rows_html(now_, back, libs, show_lib, date_head, first_head))
    elif later and more:
        out.append(f"<p class=pans>{more}</p>")
    elif later:
        out.append("<p class='mut emptyl'>Nothing here is out yet.</p>")
    if later:
        later = sorted(later, key=lambda x: (_cal_day(x[2]) or "9999", str(x[2].get("title") or "").lower()))
        out.append(f"<details class=hfold id=not-out><summary>Not out yet ({len(later)})</summary>"
                   "<p class=mut>Monitored, but not released yet: Radarr/Sonarr grabs each one once it comes out, so there "
                   "is nothing to search for now.</p>"
                   + _wanted_rows_html(later, back, libs, show_lib, date_head, first_head, future=True) + "</details>")
    return "".join(out)


def _wanted_table(app, lib, rows, back, libs, date_head="air date", split=False, more=""):
    items = [(app, lib, r) for r in rows]
    if split:
        return _wanted_list_html(items, back, libs, False, date_head, "episode" if app == "sonarr" else "title", more)
    return _wanted_rows_html(items, back, libs, False, date_head, "episode" if app == "sonarr" else "title")


def _wanted_merge(items, sort):
    """every library's first pages merged in the chosen order (dates as the page shows them; no date sorts last)"""
    if sort == "title":
        return sorted(items, key=lambda x: (str(x[2].get("title") or "").lower(), x[1], _int(x[2].get("season")),
                                            _int(x[2].get("episode"))))
    dated = [x for x in items if x[2].get("date")]
    rest = [x for x in items if not x[2].get("date")]
    dated.sort(key=lambda x: (str(x[2]["date"]), x[1], str(x[2].get("title") or "").lower(),
                              _int(x[2].get("season")), _int(x[2].get("episode"))), reverse=sort != "oldest")
    return dated + rest


def _cal_day(r):
    """a calendar or Wanted row's local day (YYYY-MM-DD): an episode's air time in UTC is moved to this machine's
    time first; a Radarr release date is a day already (moving its midnight UTC would put it a day early west of
    UTC)"""
    d = local_dt(r.get("date")) if _utc_time(r) else None
    return f"{d:%Y-%m-%d}" if d else str(r.get("date") or "")[:10]


def _cal_group_key(app, r):
    """one release on one day, whichever library holds it (1.0.6 R7: grouped on the every-library calendar)"""
    return (app, str(r.get("title") or "").lower(), r.get("year"), r.get("season"), r.get("episode"),
            str(r.get("date") or ""), str(r.get("kind") or ""), bool(r.get("has_file")))


def calendar_shown_n(items, today=None):
    """how many rows the every-library calendar shows for items [(app, lib, row)]: a release not out yet that several
    libraries hold is one row (as _calendar_html groups it); one out today or before stays a row per library"""
    today = today or datetime.date.today().isoformat()
    keys, n = set(), 0
    for app, _lib, r in items:
        day = _cal_day(r)
        if day > today:
            keys.add((day, _cal_group_key(app, r)))
        else:
            n += 1
    return n + len(keys)


def _calendar_html(items, back, libs, show_lib=False, today=None):
    """the calendar grouped by day, each day a heading row; today's is highlighted. items: [(app, lib, row)]"""
    today = today or datetime.date.today().isoformat()
    by = collections.OrderedDict()
    for app, lib, r in sorted(items, key=lambda x: (_cal_day(x[2]), str(x[2].get("date") or ""))):
        by.setdefault(_cal_day(r), []).append((app, lib, r))
    z = zone_name()
    # nothing out yet: every row would say "not out yet" (no Search before it airs); said once instead
    # (1.1.3, LIB-10: one already on disk says "have it" in the actions column, so the column stays)
    all_future = bool(by) and all(str(day) > today for day in by) and not any(r.get("has_file") for _a, _l, r in items)
    zn = zone_note("Air times and days here")
    # V8: with the UTC note shown, the zone isn't said a second time
    intro = " ".join(x for x in (("24-hour clock." if zn else f"Times in {_e(z)}, 24-hour clock.") if z else "",
                                 "None of these is out yet, so they have no Search buttons." if all_future else "")
                     if x)
    out = [zn, f"<p class=mut>{intro}</p>" if intro else "",
           # G18: with nothing out yet there are no buttons: no actions column at all (every row then runs the
           # full width, as the day bands do), not an empty one
           "<table><tr><th>title</th><th>release</th>" + ("" if all_future else
                                                          "<th class=act><span class=sr>actions</span></th>") + "</tr>"]
    for day, rows in by.items():
        try:
            dd = datetime.date.fromisoformat(day)
            label = f"{dd:%A} {dd.day} {dd:%B}"
        except ValueError:
            dd, label = None, day or "no date"
        tag = (" <span class='pill p-ok'>Today</span>" if day == today else
               " <span class='pill p-mut'>Tomorrow</span>" if dd and (dd - datetime.timedelta(days=1)).isoformat() ==
               today else "")
        if show_lib and day > today:
            # 1.0.6 R7: the same episode or film on the same day in several libraries (HD, 4K, anime) is one row
            # with its libraries as pills; nothing is out yet, so no row has a button to tell apart
            grouped = collections.OrderedDict()
            for app, lib, r in rows:
                grouped.setdefault(_cal_group_key(app, r), []).append((app, lib, r))
            rows_html = [_wanted_row_html(g[0][0], g[0][1], g[0][2], back, libs, show_lib, show_date=False,
                                          future=True, also=tuple(x[1] for x in g[1:]))
                         for g in grouped.values()]
        else:
            rows_html = [_wanted_row_html(app, lib, r, back, libs, show_lib, show_date=False, future=day > today)
                         for app, lib, r in rows]
        n_day = len(rows_html)       # P2: the rows shown (one per release, however many libraries hold it)
        out.append(f"<tr class='day{' today' if day == today else ''}'><td colspan={2 if all_future else 3}>"
                   f"{_e(label)}{tag} "
                   f"<span class=mut>{plural(n_day, 'release')}</span></td></tr>")
        if all_future:
            rows_html = [x.replace(f"<td class='act fx'><div class=acts>{WANTED_NOT_OUT}</div></td>", "")
                         for x in rows_html]
        out += rows_html
    out.append("</table>")
    return "".join(out)


def title_mon_pill(mon):
    """the title page's monitored state, beside its pills (the page heading carries the name)"""
    if not isinstance(mon, bool):
        return ""
    return f"<span class=pill-mon>{mon_icon(mon)}{'monitored' if mon else 'not monitored'}</span> "


WANTED_MISSING_WORDS = Html("Monitored, no file yet.<br>Titles not out yet are listed last, without Search now.")
WANTED_CUTOFF_WORDS = Html("Has a file below the profile's cutoff.<br>Radarr/Sonarr still upgrades it, and this "
                           "tool's <a href='/search'>upgrade search</a> works through these at its own pace.")
WANTED_ALL_TABS = collections.OrderedDict([("missing", "Missing"), ("cutoff", "Below cutoff"),
                                           ("calendar", "Calendar")])


def _wanted_unlisted_note(n):
    if not n:
        return ""
    return (f"<p class=mut>{_int(n)} more Radarr/Sonarr found on this server aren't in the config, so they're not "
            "shown here. <a href='/settings?tab=libraries&amp;find=1#find'>Find libraries</a> adds them Read only: they're "
            "only read, plus the Search buttons.</p>")


def wanted_fresh_html(at, fresh_href, link=True, reading=()):
    """Wanted's one freshness sentence, the same in one library and in all of them: "Checked 4 min ago (Check again)."
    at: the read's time (all libraries: the oldest read). link False: Check again is in the page's toolbar
    (wanted_check_again), so the sentence is only the time (1.0.6 M21). reading: the libraries whose read is older than
    WANTED_TTL and is being read again in the background ("Read 7 min ago · reading again…"); the page script waits for
    them and opens the page again with the new read (live-wanted.mjs, 1.3.0)"""
    when = when_text(at) if at and local_dt(at) else f"in the last {WANTED_TTL // 60} minutes"
    if reading:
        return (f"<p class='mut wfresh' data-reading='{_e(' '.join(reading))}'>Read {when} · reading again… <span class=mut>(this page shows the new "
                f"read when you open it again{'' if link else ', or press Check again'})</span>"
                + (f" <a href='{_e(fresh_href)}'>Check again</a>" if link else "") + "</p>")
    if not link:
        return f"<p class=mut>Checked {when}.</p>"
    return f"<p class=mut>Checked {when} (<a href='{_e(fresh_href)}'>Check again</a>).</p>"


def wanted_failed_html(lib, x, href):
    """R2 (S08-01): a library's read shown with the read that failed since it, as a note on its age, never in its
    place: "radarr: read 14 min ago · the last read failed: <why> · Check again". '' when nothing failed"""
    if not isinstance(x, dict) or not x.get("failed"):
        return ""
    at = x.get("at")
    when = when_text(at) if at and local_dt(at) else "earlier"
    tried = f" ({when_text(x['failed_at'])})" if x.get("failed_at") and local_dt(x.get("failed_at")) else ""
    return (f"<p class='mut wfail'><b>{_e(lib)}</b>: read {when} · the last read failed{tried}: "
            f"{_e(said_mid(str(x['failed'])[:300]))} · <a href='{_e(href)}'>Check again</a></p>")


def wanted_kept_html(lib, x, href):
    """1.2.6: a list that failed in a read whose other lists came: the one from the read before is shown, and this says how
    old it is"""
    kept = x.get("kept") if isinstance(x, dict) and isinstance(x.get("kept"), dict) else {}
    return "".join(
        f"<p class='mut wfail'><b>{_e(lib)}</b>: the {_e(WANTED_LIST_WORDS[k])} is from "
        f"{when_text(at) if local_dt(at) else 'an earlier read'}, the last read of it failed · <a href='{_e(href)}'>Check again</a></p>"
        for k, at in kept.items() if k in WANTED_LIST_WORDS)


def wanted_all_check_href(lib, tab=None, sort=None):
    """R2 (S08-08): Check again for one library on the all-libraries view: reads that library now and comes back to
    every library (the same read-only GET as its own tab's Check again)"""
    return page_url("/wanted", all=1, tab=tab if tab in ("cutoff", "calendar") else None,
                    sort=_wsort(sort) if tab in (None, "missing", "cutoff") else None, check=lib)


def wanted_down_html(e, href):
    """a library Wanted didn't read because the last Apps check couldn't reach it, with Check again (reads it now)"""
    why = str((getattr(e, "down", None) or {}).get("why") or "")
    return Html(f"{_e(str(e))}{': ' + _e(why[:160]) if why else ''}. <a href='{_e(href)}'>Check again</a> · "
                "<a href='/apps#unreachable'>Apps →</a>")


def wanted_check_again(fresh_href):
    """Wanted's Check again in the toolbar, where every other page has it: the same read-only GET (fresh=1) that
    reads the arrs' lists again"""
    return tb_link(fresh_href, "Check again", "refresh", "Read the Wanted lists from Radarr and Sonarr again (only reads)",
                   act=True)


def _render_wanted_all(out, every, choices, libs, tab, sort, queued=None):
    """every library's Wanted together: Missing and Cutoff unmet (page 1 of each library, merged in the chosen
    order) or the 14-day calendar. every: [(lib, its Wanted read or an error)]"""
    tab = tab if tab in WANTED_ALL_TABS else "missing"
    reads = [(n, x) for n, x in every if isinstance(x, dict)]
    failed = [n for n, x in every if not isinstance(x, dict)]
    # a library that didn't answer: why, what to check, and its own tab to try again. One the last Apps check
    # couldn't reach isn't waited on: Check again reads it now
    errs = [wanted_down_html(x, wanted_all_check_href(n, tab, sort)) if isinstance(x, WantedDown) else
            Html(f"{lib_error_html(n, x)} <a href='{_e(wanted_href(n, None, tab, sort))}'>Try again</a>")
            for n, x in every if not isinstance(x, dict)]

    def total(x, k):
        return wanted_total(x, k) or 0
    # 1.2.6: a list one library couldn't give is said, never counted as 0
    unread = {k: [n for n, x in reads if wanted_total(x, k) is None] for k in WANTED_ALL_TABS}
    cal_items = [(x.get("app"), n, r) for n, x in reads for r in x.get("calendar") or [] if isinstance(r, dict)]
    # P2: the calendar's count is its rows, a release several libraries hold counted once (as the list groups it)
    cal_n = calendar_shown_n(cal_items)

    def every_total(k):
        if reads and len(unread[k]) == len(reads):
            return None
        return cal_n if k == "calendar" else sum(total(x, k) for _n, x in reads)
    # review 3 (B11): the headline first, then one row of controls (the list switch, and Sort beside it)
    seg = ("<div class='qf sub' role=navigation aria-label='Wanted lists'>" + "".join(
        f"<a href='{_e(wanted_all_href(k, sort))}'{' aria-current=page' if k == tab else ''}>{_e(v)}"
        f"<span class=sr> </span>{WANTED_NOT_READ if every_total(k) is None else f'<span class=c>{every_total(k)}</span>'}</a>" for k, v in WANTED_ALL_TABS.items()) +
        "</div>")
    # R19-06: the cutoff count split by Managed (scored) and Read only libraries, as Trends counts the first only
    ro = set(readonly_libraries(libs or {}))
    split = (sum(total(x, "cutoff") for n, x in reads if n not in ro), sum(total(x, "cutoff") for n, x in reads
                                                                          if n in ro))
    out.append(wanted_lead(every_total("missing"), every_total("cutoff"), len(reads), tab=tab,
                           n_tab=every_total(tab), failed=failed, read=[n for n, _x in reads], split=split,
                           unread={WANTED_LIST_WORDS[k]: v for k, v in unread.items() if v and (tab == "calendar") == (k == "calendar")}))
    out.append(wanted_fresh_html(min((str(x.get("at")) for _n, x in reads if local_dt(x.get("at"))), default=None),
                                 wanted_all_href(tab, sort) + "&fresh=1", link=False,
                                 reading=[n for n, x in reads if x.get("reading")]))
    out += [wanted_failed_html(n, x, wanted_all_check_href(n, tab, sort)) + wanted_kept_html(n, x, wanted_all_check_href(n, tab, sort))
            for n, x in reads]
    failed += unread[tab]                      # for the list below: it is without these too
    back = wanted_all_href(tab, sort)
    if tab == "calendar":
        items = cal_items
        for n, x in reads:
            errs += [f"{n}: {e}" for e in _strs(x.get("errors")) if e.startswith("calendar")]
        out += [f"<div class='warn errbox'>{e if isinstance(e, Html) else _e(e)}</div>" for e in errs]
        out.append(f"<div class=wctl>{seg}</div>")
        out.append(f"<section id=calendar><h2>Next {arrtool.CALENDAR_DAYS} days, every library <span class=mut>"
                   f"({'not read' if every_total(tab) is None else cal_n})</span></h2>" + (_calendar_html(items, back, libs, True) if items else
                                                    "<p class='mut emptyl'>The calendar couldn't be read.</p>" if unread[tab] else
                                                    "<p class='mut emptyl'>Nothing monitored comes out in the next two weeks."
                                                    "</p>") + "</section>")
        return wanted_all_href(tab, sort) + "&fresh=1"
    items = []
    for n, x in reads:
        blk = x.get(tab) if isinstance(x.get(tab), dict) else {}
        items += [(x.get("app"), n, r) for r in blk.get("rows") or [] if isinstance(r, dict)]
        errs += [f"{n}: {e}" for e in _strs(x.get("errors")) if e.startswith(tab)]
    # 1.0.6 M21: each library's count is on its tab above (wanted_lib_counts), not a second row of library names
    out += [f"<div class='warn errbox'>{e if isinstance(e, Html) else _e(e)}</div>" for e in errs]
    what = (WANTED_MISSING_WORDS if tab == "missing" else WANTED_CUTOFF_WORDS)
    out.append(f"<div class=wctl>{seg}{_wanted_sort_bar(lambda k: wanted_all_href(tab, k), sort)}</div>")
    tot = sum(total(x, tab) for _n, x in reads)
    # 1.1.2: every library's page 1 is read newest first once and sorted here (Sort is never a new read), so
    # another order is that of the newest rows each library gave
    shown_n = f"newest {len(items):,} of {tot:,}" if len(items) < tot else f"{tot:,}"
    if any(a == "sonarr" for a, _n, _r in items):
        # live review (library-9): the list shows titles (a show's episodes under one row), so the heading counts
        # them too, and says the other number counts episodes and movies one by one
        n_t = len({(n, r.get("item")) if a == "sonarr" and r.get("item") is not None else (n, "r", i)
                   for i, (a, n, r) in enumerate(items)})
        shown_n = f"{plural(n_t, 'title')} · {shown_n} episodes and movies"
    if every_total(tab) is None:
        shown_n = "not read"
    order = ("" if sort == "newest" or len(items) >= tot else
             f"<p class=mut>Sorted {_e(WANTED_SORT_LABELS.get(sort, sort).lower())} from each library's newest "
             f"{arrtool.WANTED_PAGE}. Open a library for its whole list in this order.</p>")
    out.append(f"<section id={tab}><h2>{WANTED_ALL_TABS[tab]}, every library <span class=mut>"
               f"({shown_n}{', without ' + _e(', '.join(failed)) if failed else ''})"
               # review 6 (F2 14): "up to": a library's stored list can hold fewer than its total
               # r6 checks: what the list is and how much of it shows, each its own line (one block was 222 chars)
               # live review (library-10): what the list is, folded, so the first title is on the first screen
               f"</span></h2><details class='hfold wabout'><summary>About this list</summary><p class=mut>"
               f"{_help_h(what)}</p><p class=mut>Shows up to the first "
               f"{arrtool.WANTED_PAGE} of each library. Open a library for the rest of its list.</p></details>" + order
               + wanted_rest_links(reads, tab, sort, items) + wanted_queued_html([r for _a, _n, r in items], queued)
               + ((_wanted_list_html if tab == "missing" else _wanted_rows_html)(
                   _wanted_merge(items, sort), back, libs, True, "release or air date") if items else
                  "<p class='mut emptyl'>Nothing on this list in the libraries that were read.</p>") + "</section>")
    return wanted_all_href(tab, sort) + "&fresh=1"


def wanted_rest_links(reads, tab, sort, items):
    """V8: under an every-library list that shows fewer than a library holds, a link to each such library's own list
    ("the rest: open radarr →")"""
    shown = collections.Counter(n for _a, n, _r in items)
    rest = []
    for n, x in reads:
        blk = x.get(tab) if isinstance(x.get(tab), dict) else {}
        if _int(blk.get("total")) > shown[n]:
            rest.append(f"<a class=nw href='{_e(wanted_href(n, None, tab, sort))}'>open {_e(n)} →</a>")
    return f"<p class='mut wrest'>The rest: {' · '.join(rest)}</p>" if rest else ""


def wanted_lib_counts(every, tab):
    """every library's count for the list shown on the all-libraries view ({library: n}; a library that didn't
    answer, or whose list couldn't be read, is left out): shown on its library tab (1.0.6 M21)"""
    tab = tab if tab in WANTED_ALL_TABS else "missing"
    got = {n: wanted_total(x, tab) for n, x in every or [] if isinstance(x, dict)}
    return {n: k for n, k in got.items() if k is not None}


def render_wanted(d, lib, choices, libs=None, note="", err="", tab=None, every=None, sort="newest", unlisted=0,
                  ui=None, queued=None, find="", found=None):
    """Library → Wanted: one library's lists as tabs (Missing, Cutoff unmet, Calendar, and for Radarr Collection gaps),
    each paged on its own and, Missing and Cutoff unmet, in the chosen order; or every library together (every:
    [(lib, its Wanted read or an error)]) with the same three lists. A show's episodes next to each other share one
    heading row. unlisted: Radarr/Sonarr the fleet run found outside the config (a note says why they're missing).
    Read-only; the buttons are the existing one-title and one-season searches. ui: {library: its web address} from
    the fleet report (Collection gaps links Radarr's Collections page). queued: wanted_queued's answer. find: the find
    box's text, found: the whole list it looked through (wanted_whole) or why it couldn't be read."""
    d = wanted_mark(d, queued, lib)
    every = [(n, wanted_mark(x, queued, n)) for n, x in every] if every is not None else None
    sort = sort if sort in WANTED_SORT_LABELS else "newest"
    # the library tabs look like every other hub's tab row; on the all-libraries view each carries its count for the
    # list shown (1.0.6 M21: no second row of library names under the list's heading)
    cnt = wanted_lib_counts(every, tab) if every is not None else {}

    # R19-13: what the number counts, said on the tab (the list shown: missing, below cutoff or coming)
    cword = WANTED_CHIP_WORDS.get(tab if tab in WANTED_CHIP_WORDS else "missing")

    def tab_c(n):
        return (f"<span class=sr> </span><span class=c>{cnt[n]:,}</span><span class=cw> {cword}</span>"
                if n in cnt else "")
    # A19: on the every-library view a library with nothing on the list shown isn't a tab of its own: the libraries
    # with something come first, the empty ones are one quiet line under the tabs (still a link each)
    zero = [n for n in choices if n in cnt and not cnt[n] and n != lib] if len(choices) > 1 else []
    tabs = "<div class=hub role=navigation aria-label='Wanted libraries'>" + (f"<a href='{_e(wanted_all_href(None, sort))}'"
                                 f"{' aria-current=page' if every is not None else ''}>All libraries</a>"
                                 if len(choices) > 1 else "") + "".join(
        f"<a href='{_e(wanted_href(n, None, None, sort))}'{' aria-current=page' if n == lib else ''}>{_e(n)}{tab_c(n)}</a>"
        for n in choices if n not in zero) + "</div>"
    # after the phone's library picker too (F1): a wide screen hides the picker, so it still follows the tabs there
    # E36: what is empty, said plainly ("No missing titles in radarr-4k or sonarr-4k.")
    zlinks = [f"<a href='{_e(wanted_href(n, None, None, sort))}'>{_e(n)}</a>" for n in zero]
    zwords = (", ".join(zlinks[:-1]) + " or " + zlinks[-1]) if len(zlinks) > 1 else "".join(zlinks)
    wzero = (f"<p class='mut wzero'>{WANTED_ZERO_WORDS.get(tab, WANTED_ZERO_WORDS['missing'])} {zwords}.</p>"
             if zero else "")
    if len(choices) > 1:
        # a phone: the library tabs fold into one select (a GET form, no script); the empty value is every library
        # live review (library-10): more than five tabs wrap into rows on a laptop; there the picker shows instead
        many = sum(1 for n in choices if n not in zero) + 1 > 5
        tabs = tabs.replace("<div class=hub ", f"<div class='hub wtabs{' wmany' if many else ''}' ", 1) + (
            "<form class=wsel method=get action='/wanted'><label>Library <select name=lib>"
            f"<option value=''{' selected' if every is not None else ''}>All libraries</option>" + "".join(
                f"<option value='{_e(n)}'{' selected' if n == lib else ''}>{_e(n)}"
                f"{f' ({cnt[n]:,})' if n in cnt else ''}</option>" for n in choices)
            + "</select></label>" + (f"<input type=hidden name=sort value='{_e(_wsort(sort))}'>" if _wsort(sort) else "")
            + "<button>Show</button></form>")
    # review 3 (B11): which libraries have nothing on the list is a footnote: under the list, not above the headline
    out = [tabs, flash_html(note, err)]
    if not choices:
        out.append("<section class=empty><h2>No Radarr or Sonarr library</h2><p>Add one on <a href='/settings?tab=libraries'>Settings → Libraries</a>, or run the <a href='/wizard'>setup wizard</a>.</p></section>")
        out.append(_wanted_unlisted_note(unlisted))
        return page("Wanted", "".join(out), current="/wanted")
    if every is not None:
        fresh = _render_wanted_all(out, every, choices, libs, tab, sort, queued)
        out.append(wzero)
        out.append(_wanted_unlisted_note(unlisted))
        return page("Wanted", "".join(out), current="/wanted", tools=wanted_check_again(fresh) if fresh else "")
    if not lib:
        out.append("<section class=empty><h2>Pick a library above</h2><p>Each tab reads that library's Wanted lists "
                   f"and calendar from Radarr/Sonarr. A read is kept for {WANTED_TTL // 60} minutes. After that the "
                   "page shows it at once while it reads the library again.</p></section>")
        out.append(_wanted_unlisted_note(unlisted))
        return page("Wanted", "".join(out), current="/wanted")
    if not isinstance(d, dict) and isinstance(err, WantedDown):
        # the last Apps check couldn't reach it: not waited on; Check again reads it now
        out[1] = flash_html(note)
        out.append(f"<section class=bad id=msg role=alert><p>{wanted_down_html(err, wanted_href(lib, None, tab, sort) + '&fresh=1')}"
                   "</p><p class=mut>Nothing was read or changed.</p></section>")
        return page("Wanted", "".join(out), current="/wanted")
    if not isinstance(d, dict):
        # why (in words, with the place to check it), and the same tab again; nothing was changed
        out[1] = flash_html(note)
        out.append(f"<section class=bad id=msg role=alert><div class=errbox>"
                   f"{lib_error_html(lib, err or 'no answer')}</div><p>Nothing was changed. <a class='btn small' "
                   f"href='{_e(wanted_href(lib, None, tab, sort))}'>Try again</a> <a class='btn small' "
                   "href='/apps#unreachable'>Apps →</a></p></section>")
        return page("Wanted", "".join(out), current="/wanted")
    app, page_n = d.get("app"), _int(d.get("page")) or 1
    cols = d.get("collections")
    # Radarr's Collection gaps: its own read (the whole movie list), only when its tab is opened; until then the tab
    # says "not counted yet"
    shown = [k for k in WANTED_TABS if k != "gaps" or app == "radarr"]
    tab = tab if tab in shown else "missing"
    if tab in ("calendar", "gaps"):
        page_n = 1
    back = wanted_href(lib, page_n, tab, sort)
    cal = [r for r in d.get("calendar") or [] if isinstance(r, dict)]

    def count(k):
        if k == "gaps":                    # every collection with a gap, not the first 100 the page lists
            return max(_int(d.get("collections_total")), len(cols)) if isinstance(cols, list) else None
        return wanted_total(d, k)
    # review 3 (B11): the headline first, then one row of controls (the list switch, and Sort beside it)
    seg = ("<div class='qf sub' role=navigation aria-label='Wanted lists'>" + "".join(
        f"<a href='{_e(wanted_href(lib, None, k, sort))}'{' aria-current=page' if k == tab else ''}>"
        f"{_e(WANTED_TABS[k])}<span class=sr> </span>" + (f"<span class=c>{count(k)}</span>" if count(k) is not None else
                                                          "<span class='c cmut'>not counted yet</span>" if k == "gaps" and tab != "gaps"
                                                          else WANTED_NOT_READ) + "</a>"
        for k in shown) + "</div>")
    out.append(wanted_lead(count("missing"), count("cutoff"), 1, lib, tab=tab, n_tab=count(tab)))
    fresh = wanted_href(lib, page_n, tab, sort) + "&fresh=1"
    out.append(wanted_fresh_html(d.get("at"), fresh, link=False, reading=[lib] if d.get("reading") else ()))
    out.append(wanted_failed_html(lib, d, fresh) + wanted_kept_html(lib, d, fresh))
    sort_bar = (_wanted_sort_bar(lambda k: wanted_href(lib, None, tab, k), sort)
                if tab in ("missing", "cutoff") else "")
    for e in _strs(d.get("errors")):
        # each list's error on its own tab (a Cutoff unmet error isn't Missing's)
        if not any(e.startswith(k) for k in WANTED_TABS) or e.startswith(tab or "missing"):
            out.append(f"<div class='warn errbox'>{error_fix_html(e, lib=lib)}</div>")
    out.append(f"<div class=wctl>{seg}{sort_bar}</div>")
    if tab in ("missing", "cutoff"):
        out.append(wanted_find_form(lib, tab, sort, find))
    if find and tab in ("missing", "cutoff"):
        back = page_url("/wanted", lib=lib, tab=tab if tab != "missing" else None, sort=_wsort(sort), q=find)
        out.append(_wanted_found_html(wanted_mark(found, queued, lib), lib, tab, sort, find, back, libs, queued) if isinstance(found, dict) else
                   f"<div class='warn errbox'>{found if isinstance(found, Html) else lib_error_html(lib, found or 'no answer')}</div>")
        return page("Wanted", "".join(out), current="/wanted", tools=wanted_check_again(back + "&fresh=1"))
    size = _int(d.get("page_size")) or arrtool.WANTED_PAGE
    if tab in ("missing", "cutoff"):
        what = (WANTED_MISSING_WORDS if tab == "missing" else WANTED_CUTOFF_WORDS)
        blk = d.get(tab) if isinstance(d.get(tab), dict) else {}
        rows = [r for r in blk.get("rows") or [] if isinstance(r, dict)]
        if sort != "title":
            # in the order of the date each row shows (Radarr sorts its page by the cinema date; a row shows the
            # digital or physical date when there is one)
            rows = [x[2] for x in _wanted_merge([(app, lib, r) for r in rows], sort)]
        total = count(tab) or 0
        pages = min(max(1, -(-total // size) if size else 1), arrtool.WANTED_PAGES_MAX)
        # the arr pages by its own date, newest first: a page of titles not out yet says where the released ones are
        more = ""
        if tab == "missing" and min(page_n, pages) < pages:
            more = Html("Nothing on this page is out yet. Released titles are on the <a href='"
                        + _e(wanted_href(lib, min(page_n, pages) + 1, tab, sort)) + "'>next pages</a>"
                        + (", or choose <a href='" + _e(wanted_href(lib, None, tab, "oldest")) + "'>Oldest first</a>"
                           if sort != "oldest" else "") + ".")
        out.append(f"<section id={tab}><h2>{WANTED_TABS[tab]} <span class=mut>({'not read' if count(tab) is None else total})</span></h2><p class=mut>"
                   f"{_help_h(what)}</p>" + wanted_queued_html(rows, queued) + (_wanted_table(app, lib, rows, back, libs, "released" if app == "radarr"
                                                       else "air date", split=tab == "missing", more=more)
                                         if rows else f"<p class='mut emptyl'>{_e(lib)}'s list couldn't be read.</p>" if count(tab) is None else
                                         f"<p class='mut emptyl'>Nothing on this list for {_e(lib)}.</p>") +
                   pager(lambda n: wanted_href(lib, n, tab, sort), min(page_n, pages), pages) + "</section>")
    elif tab == "calendar":
        out.append(f"<section id=calendar><h2>Next {arrtool.CALENDAR_DAYS} days <span class=mut>({'not read' if count(tab) is None else len(cal)})</span>"
                   "</h2>" + (_calendar_html([(app, lib, r) for r in cal], back, libs) if cal else
                              f"<p class='mut emptyl'>{_e(lib)}'s calendar couldn't be read.</p>" if count(tab) is None else
                              "<p class='mut emptyl'>Nothing monitored comes out in the next two weeks.</p>") + "</section>")
    else:
        cols = cols if isinstance(cols, list) else []
        ctot = max(_int(d.get("collections_total")), len(cols))
        cnt = (f"first {len(cols):,} of {ctot:,} collections" if ctot > len(cols) else
               plural(len(cols), "collection"))
        ui_ = str((ui or {}).get(lib) or "")
        add = (f"Add one in <a href='{_e(ui_.rstrip('/') + '/collections')}' target=_blank rel=noopener>Radarr "
               "(Collections) ↗</a>" if ui_.startswith(("http://", "https://")) else "Add one in Radarr (Collections)")
        if ctot and d.get("gaps_at") and any(e.startswith("collections") for e in _strs(d.get("errors"))):
            out.append(f"<p class='mut wfail'>This list is from {when_text(d['gaps_at'])}: the last read of it failed.</p>")
        # V8: with none, the lead above says so: no count of 0 and no second "no gaps" here
        out.append("<section id=collections><h2>Collection gaps"
                   + (f" <span class=mut>({cnt})</span>" if cols else "") + "</h2>"
                   f"<p class=mut>Collections you have part of: the movies in them you don't have. {add} if you want "
                   "it. This page never adds titles.</p>")

        def gap_cell(c):
            ms = [m for m in c.get("missing") or [] if isinstance(m, dict)]
            more = max(0, _int(c.get("missing_total")) - len(ms))
            return ", ".join(_e(str(m.get('title') or '?') + (f" ({_int(m['year'])})" if m.get('year') else ''))
                             for m in ms) + (f" … and {more:,} more" if more else "")
        if cols:
            out.append("<table><tr><th>collection</th><th class=num>you have</th><th>missing</th></tr>" + "".join(
                f"<tr><td>{_e(c.get('collection'))}</td><td class=num>{_int(c.get('have'))}</td><td>"
                + gap_cell(c) + "</td></tr>" for c in cols if isinstance(c, dict)) + "</table>")
        out.append("</section>")
    return page("Wanted", "".join(out), current="/wanted", tools=wanted_check_again(fresh))


PORT_FILE = "/tmp/optimizearr.port"        # ADDRESS:PORT the page answers on inside the container
# characters that start a new line or are invisible controls: kept out of values that reach a log line
_LINE_BREAKS = {"\x7f", "\x85", "\u2028", "\u2029"}


def has_line_break_or_control(s):
    """s has a control character or a Unicode line break (U+0085, U+2028, U+2029: str.splitlines splits on them,
    so a title carrying one could start a fake line in service.log)"""
    return any(ord(c) < 32 or c in _LINE_BREAKS for c in str(s))


TOKEN_ENV = "OPTIMIZEARR_TOKEN"
TOKEN_MIN = 16              # a shorter OPTIMIZEARR_TOKEN gets a warning on the status page
TOKEN_ENV_OLD = "OPTIMIZE_ARR_TOKEN"      # an older name, still read when TOKEN_ENV isn't set
SESSION_COOKIE = "oa_session"
SESSION_DAYS = 30           # a login lasts this long on the server too, not only in the browser
SESSION_VALUE_RX = re.compile(r"(\d{1,12})\.([0-9a-f]{16})\.([0-9a-f]{64})\Z")
PROXY_WARN_DAYS = 7         # the reverse-proxy warning lasts this long after the last request through one
SOURCE_INFLIGHT = 2        # credential checks (each wrong answer's second included) at once from one source
_SRC_LOCK = threading.Lock()
_SRC_BUSY = {}             # source address -> checks in flight from it
PASSWORD_CHECKS = threading.BoundedSemaphore(4)    # PBKDF2 checks at once, every source: a flood can't burn every core
PASSWORD_WAIT = 5          # seconds a check waits for a PBKDF2 slot before the answer is "too many at once"


def _take_source(src):
    """one of the source's SOURCE_INFLIGHT slots, or False when they are all taken (a flood from there)"""
    with _SRC_LOCK:
        n = _SRC_BUSY.get(src, 0)
        if n >= SOURCE_INFLIGHT:
            return False
        _SRC_BUSY[src] = n + 1
        return True


def _give_source(src):
    with _SRC_LOCK:
        n = _SRC_BUSY.get(src, 0) - 1
        if n > 0:
            _SRC_BUSY[src] = n
        else:
            _SRC_BUSY.pop(src, None)


FLOODED = object()           # _source_check's answer when the source already has SOURCE_INFLIGHT checks in flight
WRONG_ANSWER_COST = 1.0      # seconds a wrong answer holds its source's slot


def _source_check(src, check):
    """run check() holding one of src's SOURCE_INFLIGHT slots, taken before anything is compared. A wrong (falsy)
    answer keeps the slot for WRONG_ANSWER_COST seconds before it is given back, so one address gets at most
    SOURCE_INFLIGHT guesses a second. With no slot free the credential is refused unchecked and at once (FLOODED):
    no parallel guesses, and a flood doesn't sit on the page's connection slots. Other sources never wait behind it.
    -> check()'s answer, or FLOODED."""
    if not _take_source(src):
        return FLOODED
    try:
        ok = check()
        if not ok:
            Handler._slow_wrong(src)                     # the wrong answer's second, with the slot still held
        return ok
    finally:
        _give_source(src)


PROXY_HEADERS = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-IP",
                 "CF-Connecting-IP")

APPLY_POST = "/changes/apply"
# 1.1.1 A1: Apply's red confirm when the plan demotes files on disk (its FILES DEMOTED); the service and arrtool
# (--confirm-demotions) both check it
DEMOTIONS_TICK = "I read the files demoted: the upgrade search or RSS may replace them"
CONFIG_POST = "/settings/config"
CONFIG_FORM_MAX = 16384          # bytes: Settings → Libraries with its profile tick boxes and library rows
SETTINGS_POSTS = ("/settings/password", "/settings/key", "/settings/remove", "/settings/test", CONFIG_POST,
                  "/settings/notify-test")
BUNDLE_POST = "/settings/bundle"
# the viewer login, config Roll back… and per-alert mutes. Same-origin only (never a bearer
# token), the owner's login, a confirm page each time
VIEWER_POST = "/settings/viewer"
ROLLBACK_POST = "/settings/rollback"
MOVES_ROLLBACK_POST = "/settings/rollback-moves"     # a rank-moves.json copy Apply kept
MUTE_POST = "/settings/notify-mute"
OPS_POSTS = (VIEWER_POST, HOME_POST, ROLLBACK_POST, MOVES_ROLLBACK_POST, MUTE_POST)
VIEWER_ACTIONS = {"token-create": "Make a viewer token", "token-rotate": "Rotate the viewer token",
                  "token-remove": "Remove the viewer token", "password-set": "Set the viewer password",
                  "password-remove": "Remove the viewer password"}
_SETTINGS_TAB_BACK_RX = re.compile(r"^/settings\?tab=[a-z]{2,20}\Z")
# a wizard step a confirm opened from it goes back to (Discard staged changes… on its first step)
# a wizard step, or Setup (its staged-changes note, J7): where Discard staged changes… goes back to
WIZARD_STEP_BACK_RX = re.compile(r"^/(?:wizard\?step=[1-7]|setup)\Z")
CONVERT_POST = "/changes/convert-tiers"
FMTKEEP_POST = "/changes/format-choice"
CHANGE_POSTS = (FMTKEEP_POST, "/changes/move", "/changes/score", "/changes/decision", "/changes/remove", "/changes/discard",
                "/changes/plan", "/changes/overlay", UNLIST_POST, "/changes/profile", BULK_POST, "/changes/template", TRASH_ACK_POST,
                "/changes/trash-format", "/changes/trash-sizes", CONVERT_POST, LEGACY_POST, CTIER_POST,
                LEGACY_STEP_POST, RANK_PLACE_POST, RANK_ORDER_POST)
# safe mode (the config was refused at start): the only POSTs it takes. Logging in, the first password (Roll
# back needs a page login), Roll back… itself, and Discard (a staged change blocks a roll back). Nothing else, so no
# button, Run now or webhook can start a job or an arrtool write until the service restarts on a config that loads
SAFE_MODE_POSTS = ("/login", "/logout", "/settings/password", ROLLBACK_POST, "/changes/discard")
# Report only (Settings → General): the page POSTs that change an app, a torrent or a file, refused while it is on
# (/act is checked by its action: its reads still work)
REPORT_ONLY_POSTS = (APPLY_POST, LS_DELETE_POST, BULK_RENAME_POST, RESTORE_POST, NAMING_POST, QUEUE_BULK_POST, UNDO_POST,
                     SEARCH_UNDO_PATH,
                     RELABEL_POST, RESLABEL_POST, REPLABEL_POST, REMUX_POST, APPS_BULK_POST, APPS_UNDO_ALL_POST,
                     REALLOW_POST, SWEEP_TRY_POST)
# FIX_BULK_ACT_POST is checked by its kind (_fix_bulk_act_post, fix_bulk_send): only Skip the ticked for 30 days…
# (snooze: this tool's own state, never an app) works while Report only is on; every other
# kind is refused, and arrtool refuses an act --bulk of any other command too (BULK_REPORT_ONLY_OK)
FIX_BULK_REPORT_ONLY_KINDS = frozenset({"snooze"})
# RECOMMEND_POST is refused too while Report only is on, except its read-only op=recheck (_bulk_setup_post)
PROFILE_FORM_MAX = 24576           # bytes: two release-profile term lists (3000 chars each, percent-encoded up to
                                   # 3x) and a quality list fit
ACT_FORM_MAX = 8192                # bytes: a Grab's release guid (SAFE_GUID_MAX 2000, percent-encoded) and the rest
BULK_BACKS = frozenset({"/leaving-soon", "/upgrades"}) | FIX_BACKS
# 1.1.0: the only POSTs page script may send (fetch, with SCRIPT_HEADER). Every other POST a browser sends must be a
# navigation (a form a person submits); _script_gate refuses the rest, and refuses a script's POST that carries
# confirmed or understood on any route. Never a write to an app, a torrent client, a media server, a file or the
# config, a confirm, a writer switch or a danger confirm: tests/test_page_script.py checks this list against those.
# ui/js/lib/net.mjs repeats it word for word (the test compares them). Decision 4 of the plan names what may join it
# in later PRs (Hide / Show again, Run now of a RUN_NOW job, Stop upgrade search, Ranks Up/Down, Changes staging,
# Search now), each with its own review.
# 1.1.0 PR 7 (fewer page loads) adds, from decision 4: Hide / Show again of one To fix row (/fix/ignore), Run now of a
# RUN_NOW job (/jobs/run), Stop upgrade search (/api/stop-sweep), Organize's (now the Ladder's) Up and Down (CTIER_POST,
# LEGACY_POST) and the Changes staging buttons (/changes/move, FMTKEEP_POST, /changes/overlay). Each is this tool's
# own state or a staged change (nothing reaches an arr until plan → Apply). A script's request to one of them must
# also fit script_form_refusal (one row, one read-only job, one place), checked after the login.
# 1.1.0 in place, part 2 (the owner's answers of 2026-12-18): Organize's (now the Ladder's) Place for your own ranks (CTIER_POST
# do=place), To fix's bulk Hide (BULK_HIDE_POST), a review card's Hide, Setup's banner Hide (SETUP_HIDE_POST) and its
# "No thanks" (phone alerts), Check all again / Run all / Check again (RUN_ALL_RX, RECHECK_APPS: read-only checks
# only), and the staging buttons Keep all formats, Use the recommendations, /changes/score, /changes/decision and
# Keep/Efficient in bulk (BULK_POST). Each writes this tool's own state or a staged change (pending files), never the config.
# SEARCH_NOW_POST is the ONE route here that reaches an app: Search now of one title, one season or one episode in one
# library, approved by the owner on 2026-12-18 (decision 8, widened to a season and an episode the same day). It is /act's own code (Handler._act_post): the same checks, rate limits, arrtool
# subprocess and journal; /act itself never joins this list
# 1.1.0 decision 7 adds the header's theme switch (THEME_POST): a cookie for this browser, like WIDTH_POST
# review4-updown (the owner's decision of 2026-12-18) adds LEGACY_STEP_POST: Organize's Up and Down for a legacy label,
# moved from where it sits now (the place worked out by the server). Ranks Up/Down of decision 4, staging only
# 1.1.2 preview (the Ladder, approved by the owner on 2026-12-21 as a prototype): RANK_PLACE_POST, Up, Down and Place
# of one x265 rank in one library. It only stages (rank_places in the pending instances.json), like CTIER_POST
# 1.1.2 (the owner's decision 5 of 2026-12-21): UNSTAGE_POST, Unstage of one staged change in place, always with the
# digest of the change the page showed (a list that changed since is refused, as for the form). It only takes a change
# back out of the pending files: nothing reaches an arr, a client or the config
UNSTAGE_POST = "/changes/remove"
JS_POSTS = frozenset({WIDTH_POST, THEME_POST, "/fix/ignore", "/jobs/run", "/api/stop-sweep", CTIER_POST, LEGACY_POST,
                      "/changes/move", FMTKEEP_POST, "/changes/overlay", SEARCH_NOW_POST, BULK_HIDE_POST,
                      SETUP_HIDE_POST, "/changes/score", "/changes/decision", BULK_POST, LEGACY_STEP_POST,
                      RANK_PLACE_POST, UNSTAGE_POST})
# the one JS_POSTS route that sends something to an app (an arr's search); the tests name it as the one exception
JS_APP_WRITES = frozenset({SEARCH_NOW_POST})
# the bytes of a script's form _script_shape_gate reads ahead (every JS_POSTS form is small; a longer one is refused);
# the two bulk forms carry their ticked rows, so they may be as long as their own handler takes
SCRIPT_FORM_MAX = 8192
SCRIPT_FORM_MAX_FOR = {BULK_HIDE_POST: BULK_HIDE_FORM_MAX, BULK_POST: BULK_FORM_MAX}
# the routes whose form may name a field more than once (their ticked rows); on every other a repeated field is refused
SCRIPT_REPEATS_OK = frozenset({BULK_HIDE_POST, BULK_POST})
FIX_IGNORE_DAYS = ("0", "30", "7", "90", "forever")
# Search now's own route takes exactly the fields /act's search buttons send (act_form, tb_act): Search now of one title,
# Search season N (one season number with it) or an episode's Search now (episode-search, one episode id; the owner's
# answer of 2026-12-18), nothing else
SEARCH_NOW_FIELDS = frozenset({"do", "instance", "item", "title", "back"})
SEARCH_NOW_EXTRA = {"search": "season", "episode-search": "episode"}


def search_now_refusal(f):
    """why SEARCH_NOW_POST may not take this form ("" when it may): Search now of one title, one season of one series
    or one episode, in one library, the fields /act's search buttons send and nothing more. /act's own checks run
    after this (Service.act_args: the library is one in the config, the ids numbers, an episode only on Sonarr), then
    arrtool's"""
    do = f.get("do")
    if do not in SEARCH_NOW_EXTRA:
        return "only Search now"
    extra = sorted(set(f) - SEARCH_NOW_FIELDS - {SEARCH_NOW_EXTRA[do]})
    if extra:
        return "only the fields Search now sends"
    if not arrtool.INSTANCE_NAME_RX.match(str(f.get("instance") or "")):
        return "one library"
    if not re.match(r"^[1-9]\d{0,8}\Z", str(f.get("item") or "")):
        return "one title"
    if do == "search" and "season" in f and not re.match(r"^\d{1,4}\Z", str(f.get("season"))):
        return "one season"
    if do == "episode-search" and not re.match(r"^[1-9]\d{0,8}\Z", str(f.get("episode") or "")):
        return "one episode"
    return ""


def unstage_refusal(f):
    """why UNSTAGE_POST may not take this form from script ("" when it may): Unstage of one change, the fields its
    button sends (Changes: index and digest; the Ladder adds back and lib), and always the digest of the change the
    page showed, so script never unstages by index alone. The handler checks the digest against the list again"""
    if not set(f) <= {"index", "digest", "back", "lib"}:
        return "only the fields Unstage sends"
    if not re.match(r"^\d{1,4}\Z", str(f.get("index") or "")):
        return "one staged change"
    if not UNSTAGE_DIGEST_RX.match(str(f.get("digest") or "")):
        return "only Unstage of the change the page showed (reload the page)"
    if f.get("back", LADDER_BACK) != LADDER_BACK:
        return "only Unstage on Changes or the Ladder"
    if f.get("lib") and not arrtool.INSTANCE_NAME_RX.match(str(f["lib"])):
        return "one library"
    return ""


def script_form_refusal(path, f):
    """why page script may not send this form to this JS_POSTS route ("" when it may): the narrow shape each in-place
    button has. The same function marks the forms script takes over (inplace_forms), so a form script sends in place
    always fits. Everything else on these routes (Setup's "No private trackers", add/edit/remove a rank, the
    preset, Setup's focused decision card) stays a form a person submits, answered
    with a page as before. A bulk form's ticked rows and a typed form's values are not hidden fields: marking reads
    what is there, and the handler checks every value as it always did"""
    f = f if isinstance(f, dict) else {}
    if path in (WIDTH_POST, "/api/stop-sweep", "/changes/overlay", SETUP_HIDE_POST, "/changes/score"):
        return ""
    if path == THEME_POST:
        return "" if f.get("theme") in THEME_CHOICES else "theme must be dark, light, auto or settings"
    if path == SEARCH_NOW_POST:
        return search_now_refusal(f)
    if path == "/fix/ignore":
        if f.get("days") not in FIX_IGNORE_DAYS:
            return "days must be 0, 7, 30, 90 or forever"
        if f.get("id") == PRIVATE_TRACKERS_ID:
            return "this answer goes on to another page: press it on the page"
        if str(f.get("id") or "").startswith((UPLOAD_CAP_ID, ORDER_NOTE_ID)):
            return "this answer changes the page around it: press it on the page"
        if f.get("id") == PHONE_ALERTS_ID and f.get("days") != "forever":
            return "only No thanks"
        if "review" in f and not ((f.get("review") in FIX_AREAS or f.get("review") in FIX_REVIEW_TABS) and
                                  re.match(r"^\d{1,5}\Z", str(f.get("i") or ""))):
            return "only a review card's own Hide"
        return ""
    if path == BULK_HIDE_POST:
        return "" if f.get("days", "30") in BULK_HIDE_DAYS else "only Hide selected for 30 days or for good"
    if path == BULK_POST:
        # 1.1.1: or one of the owner's styles, by name (stage_bulk checks the library takes it, title by title)
        v = f.get("variant", "Keep")
        # 1.1.2: or Standard (Titles by style's way out of Keep, Efficient or a style; stage_bulk checks each title)
        return "" if v in OVERLAY_VARIANTS or v == "Standard" or (isinstance(v, str) and arrtool.STYLE_NAME_RX.match(v) and
                                               v.lower() not in arrtool.STYLE_RESERVED) else \
            "only Stage selected as Keep, Efficient, Standard or one of your styles"
    if path == "/jobs/run":
        # recheck_ok_job: the read-only checks Run all and a re-check queue. Never detect-deletions (it sends Refresh to
        # the arrs) and never a writer; their Run now stays a form a person submits
        j = f.get("job")
        return "" if recheck_ok_job(j) or j == RECHECK_APPS or RUN_ALL_RX.match(str(j or "")) else \
            "only Run now, Run all or Check again of jobs that only read"
    if path == CTIER_POST:
        return "" if f.get("do") in ("up", "down", "place") else "only Up, Down and Place"
    if path == LEGACY_STEP_POST:
        return legacy_step_refusal(f)
    if path == RANK_PLACE_POST:
        # the hidden fields Up, Down and Place send (the place is a list, so it may be missing here); the handler
        # checks the whole form again (rank_place_refusal)
        if f.get("do") not in RANK_PLACE_DO or not set(f) <= {"do", "instance", "key", "place", "from", "shown"}:
            return "only Up, Down and Place of one rank"
        return "" if f.get("from", LADDER_BACK) == LADDER_BACK else "only Up, Down and Place of one rank"
    if path == LEGACY_POST:
        return "" if "preset" not in f and f.get("back") in ("organize", "ladder") else \
            "only Up, Down and Place on Organize or the Ladder"
    if path == "/changes/move":
        return "" if f.get("group") and f.get("tier") else "only a staged move of one group"
    if path == FMTKEEP_POST:
        if f.get("all") == "1":
            return "" if f.get("choice", "keep") == "keep" else "only Keep all"
        if f.get("all") == "recommended":
            # Use the recommendations (the owner's answer of 2026-12-18): the server works the choices out again
            # from the last plan, never from the form, so the form names at most a library
            return "" if set(f) <= {"all", "instance"} else "only Use the recommendations"
        return "" if "all" not in f and f.get("name") else "only one format's choice, Keep all or the recommendations"
    if path == "/changes/decision":
        return "" if "then" not in f else "Setup's card goes on to Run plan: press it on the page"
    if path == UNSTAGE_POST:
        return unstage_refusal(f)
    return "not a route page script may post to"


_INPLACE_FORM_RX = re.compile(
    r"<form\b([^>]*?)\baction='(" +
    "|".join(re.escape(p) for p in sorted(JS_POSTS - {WIDTH_POST, THEME_POST, SEARCH_NOW_POST})) +
    r")'([^>]*)>(.*?)</form>", re.S)
# an /act button that opens a confirm page (CONFIRM_ACTS; a grab only sometimes, so never): with service.confirm_dialog
# and a secure page, script opens that confirm in a dialog (dialog-confirm.mjs)
_ACT_FORM_RX = re.compile(r"<form\b([^>]*?)\baction='/act'([^>]*)>(.*?)</form>", re.S)


import html.parser  # noqa: E402  what a form sends, read as the browser reads it


class _HiddenFieldParser(html.parser.HTMLParser):
    """a form's hidden fields as a browser's FormData reads them: any quoting, any attribute order, entities decoded,
    the type in any case; a disabled or nameless input is not sent. A name given twice: the last value (as the
    server's dict of the body) and `repeated` set"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields, self.repeated = {}, False

    def handle_starttag(self, tag, attrs):
        if tag != "input":
            return
        a = {}
        for k, v in attrs:
            a.setdefault(k, "" if v is None else v)      # the browser keeps an attribute's first copy
        if (a.get("type") or "").strip().lower() != "hidden" or not a.get("name") or "disabled" in a:
            return
        self.repeated = self.repeated or a["name"] in self.fields
        self.fields[a["name"]] = a.get("value", "")

    handle_startendtag = handle_starttag


def _form_hidden(inner):
    """(fields, repeated) of a form's inner HTML, parsed as the browser parses it; None when it can't be read (such a
    form is never marked: fails closed)"""
    p = _HiddenFieldParser()
    try:
        p.feed(inner)
        p.close()
    except Exception:                   # noqa: BLE001
        return None
    return p.fields, p.repeated


def _hidden_fields(inner):
    """the hidden fields of a form's inner HTML (name -> value), as the browser sends them ({} when unreadable)"""
    got = _form_hidden(inner)
    return got[0] if got else {}


def _inplace_refusal(path, inner):
    """why the form with this inner HTML may not be marked for this route ("" when it may): its real hidden fields
    (any quoting) must fit script_form_refusal, or search_now_refusal for /act, as _script_shape_gate checks the body"""
    got = _form_hidden(inner)
    if got is None:
        return "the form can't be read"
    f, repeated = got
    if repeated and path not in SCRIPT_REPEATS_OK:
        return "a field comes more than once"
    return search_now_refusal(f) if path == "/act" else script_form_refusal(path, f)


def inplace_forms(body, dialog=False):
    """a page's forms marked for its script: data-inplace on a JS_POSTS form whose hidden fields fit
    script_form_refusal (script sends it and shows the answer as a toast), and on an /act form that is Search now of
    one title, one season or one episode (search_now_refusal: script sends it to SEARCH_NOW_POST); with dialog, data-dialog on an /act form
    that opens a confirm page. Inert without script: the forms post as they always did"""
    def reviewing(act, inner):
        # 1.2.8 (X2-1): a review card's answer is a page load: the next card, with what was done above it
        f = _hidden_fields(inner)
        return act != "/jobs/run" and ("review" in f or REVIEW_BACK_RX.match(f.get("back") or ""))

    def one(m):
        tag_a, act, tag_b, inner = m.groups()
        if "data-inplace" in tag_a + tag_b or reviewing(act, inner) or _inplace_refusal(act, inner):
            return m.group(0)
        if act == UNSTAGE_POST and "back" in _hidden_fields(inner):
            return m.group(0)            # the Ladder's Unstage: its own script sends it (dialog-inplace.mjs unstageInPlace)
        return f"<form{tag_a}action='{act}'{tag_b} data-inplace>{inner}</form>"
    body = _INPLACE_FORM_RX.sub(one, body)

    def search(m):
        # /act's Search now of one title, season or episode: script sends it to SEARCH_NOW_POST instead (dialog-inplace.mjs); with
        # script off it is the same /act form as ever
        tag_a, tag_b, inner = m.groups()
        if "data-inplace" in tag_a + tag_b or reviewing("/act", inner) or _inplace_refusal("/act", inner):
            return m.group(0)
        return f"<form{tag_a}action='/act'{tag_b} data-inplace>{inner}</form>"
    body = _ACT_FORM_RX.sub(search, body)
    if dialog:
        def act(m):
            tag_a, tag_b, inner = m.groups()
            if _hidden_fields(inner).get("do") not in CONFIRM_ACTS or "data-dialog" in tag_a + tag_b:
                return m.group(0)
            return f"<form{tag_a}action='/act'{tag_b} data-dialog>{inner}</form>"
        body = _ACT_FORM_RX.sub(act, body)
    return body


# ---- the confirm dialog (1.1.0 PR 7; service.confirm_dialog, off until it is checked in Chrome, Firefox and Safari).
# With it on, a page opened over a secure origin (the server saw Fetch Metadata, which browsers send only to HTTPS
# and localhost) gets DIALOG_META and CSP_SCRIPT_DIALOG (frame-src 'self' added). Its script opens an /act button's
# confirm in a <dialog>: the button's own form, pressed by the person, posts into a same-origin <iframe> there. The
# confirm page itself loads no script and is built and checked as always; only its answer to that framed request
# (Sec-Fetch-Dest iframe, same-origin) is framed: frame-ancestors 'self' and X-Frame-Options SAMEORIGIN (CSP_FRAMED),
# and its forms and links get target=_top, so its button is a real top-level navigation a person presses
# (Sec-Fetch-User ?1, which _press_gate checks). Script never reads or writes the confirm's HTML
DIALOG_META = "<meta name=confirm-dialog content=on>"
CSP_SCRIPT_DIALOG = CSP_SCRIPT + "; frame-src 'self'"
CSP_FRAMED = CSP.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
CONFIRM_PAGE_RX = re.compile(r"<section class='dlg dlg-(?:bad|pri|info|warn)(?: dlg-del)?' aria-labelledby=dlg-h>")
_TOP_TARGET_RX = re.compile(r"<(form|a)\b(?![^>]*\btarget=)")


def framed_confirm_html(body):
    """a confirm page for the dialog's iframe: every form and link opens in the whole tab (target=_top), and
    <html> carries data-in-dialog (18-js-dialog.css hides the page's frame around the confirm card)"""
    body = _TOP_TARGET_RX.sub(lambda m: f"<{m.group(1)} target=_top", body)
    return re.sub(r"<html\b", "<html data-in-dialog", body, count=1)


# cr2 M1 (the owner's answer of 2026-12-18, "Show it in the dialog"): the dialog's frame asked for a confirm and the
# answer is something else (the login has ended, Report only, safe mode, too many presses, a refusal). Those pages may
# not be framed (frame-ancestors 'none'), so the frame would show the browser's "refused to connect". Instead the
# frame gets this small fixed page (no script, no form, framed by this page only): what happened, whether anything was
# done, and one link that opens in the whole tab. /login itself is never framed (it has a password box): its link goes
# there in the whole tab. {status: (heading, what to do)}; "Nothing was done." is said for every one of them
FRAMED_AWAY_WORDS = {
    "login": ("Your login has ended", "Log in again in the whole tab, then press the button again."),
    409: ("Report only is on", "Buttons that change things are off (Settings → General)."),
    503: ("Safe mode is on", "The settings file can't be read, so buttons that change things are off."),
    429: ("Too many presses", "Wait a minute, then press the button again."),
    403: ("This press was refused", "Reload the page, then press the button again."),
}


def framed_away_html(code, location, back, theme="dark"):
    """the page the dialog's frame gets instead of an answer that isn't a confirm (Handler._send): (status, html).
    code, location: the answer's status and its Location (a redirect); back: the page the press came from (a
    same-origin path). The link is a same-origin path only (login_next), opened with target=_top"""
    back = login_next(back) or "/"
    loc = str(location or "")
    if 300 <= code < 400 and loc.split("?")[0] == "/login":
        kind, href, label = "login", "/login" + ("?next=" + urllib.parse.quote(back, safe="/") if back != "/" else ""), \
            "Log in →"
    elif code >= 400:
        kind, href, label = code, back, "Back to the page →"
    else:
        kind, href, label = None, login_next(loc) if 300 <= code < 400 else None, "Open it in the whole tab →"
        href = href or back
    if kind is None:
        head, what, done = "This button opens a page of its own", "It didn't open a confirm page here.", ""
    else:
        head, what = FRAMED_AWAY_WORDS.get(kind, ("Not done", f"The page answered HTTP {int(code)}. Reload the page, "
                                                              "then press the button again."))
        done = "<p><b>Nothing was done.</b></p>"
    theme = theme if theme in UI_THEMES else "dark"
    body = (f"<!doctype html><html lang=en data-theme={theme}><head><meta charset=utf-8><meta name=viewport "
            f"content='width=device-width,initial-scale=1'>{THEME_COLOR.get(theme, THEME_COLOR['dark'])}"
            f"<title>{_e(head)} · Optimizearr</title><link rel=stylesheet href='{css_href()}'></head>"
            + BARE_BODY.format(f"<section class='{'bad' if kind not in (None, 'login') else 'warn'} framed-away' id=msg "
                               f"role=alert><h2>{_e(head)}</h2>{done}<p>{_e(what)}</p><p><a class=btn target=_top "
                               f"href='{_e(href)}'>{_e(label)}</a></p></section>"))
    return (code if code >= 400 else 200), body


# ------------------------------------------------------------ profile templates (TRaSH / Dictionarry)
TEMPLATE_POST = "/changes/template"
TEMPLATE_ID_RX = re.compile(r"^(trash|dict):(radarr|sonarr):[a-z0-9-]{1,80}\Z")
# where a Stage form comes back to: the page with its filters (source, then one library or one app)
TEMPLATE_BACK_RX = re.compile(r"^/templates(\?(source=(TRaSH|Dictionarry)(&(app=(radarr|sonarr)|lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}))?|"
                              r"app=(radarr|sonarr)|lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}))?\Z")
# TRaSH's sets for French and German releases: folded, as few homes want them
TEMPLATE_LANG_RX = re.compile(r"\b(french|german|vostfr)\b", re.I)


# ------------------------------------------------------------ Settings → Import (another tool's settings -> a proposal)
# The upload is parsed by `arrtool.py import` (its stdin; the file is never written to disk). The proposal it prints
# (no key, password or address: arrtool drops them while reading) is kept in state/import-proposal.json so Stage these
# can name it by id; staging is the usual /config/pending path (Changes → plan → Apply). No arr is called.
IMPORT_POST = "/settings/import"
IMPORT_STAGE_POST = "/settings/import/stage"
IMPORT_POSTS = (IMPORT_POST, IMPORT_STAGE_POST)
IMPORT_FORM_MAX = arrtool.IMPORT_MAX_DB_BYTES + 65536     # bytes: the file (8 MiB for a database) and the fields
IMPORT_PROPOSAL = "import-proposal.json"


def scrub_import_result(res):
    """an import result's couldn't-map rows keep only plain numbers and yes/no (arrtool.import_safe_value), and a
    row whose name says secret keeps no value at all. -> True when something was taken out"""
    changed = False
    for u in res.get("unmapped") or [] if isinstance(res, dict) else []:
        if not isinstance(u, dict) or "value" not in u:
            continue
        keep = arrtool.import_safe_value(u["value"])
        if keep is not None and arrtool.import_secret_key(str(u.get("from") or "").rsplit(".", 1)[-1]):
            keep = None
        if keep is not u["value"]:
            u["value"] = keep
            changed = True
    return changed
IMPORT_ID_RX = re.compile(r"^[0-9a-f]{16}\Z")
IMPORT_SECTION_RX = re.compile(r"^[^\x00-\x1f<>]{1,100}\Z")
# Settings → Import settings: each config block an import may stage, by the name the page gives it
IMPORT_BLOCK_WORDS = {"sweep": "Upgrade search", "queue_clean": "Queue cleaning rules",
                      "qbit_writes": "Torrent buttons and jobs (every torrent client)", "quarantine": "Quarantine",
                      "leaving_soon": "Leaving Soon rules"}
IMPORT_TIMEOUT = 60
IMPORT_EDIT_MAX = 65536                                   # bytes of one staged import (JSON)


def clean_templates(rep):
    """profile-templates.json as the page reads it: plain values only. A template's value is re-checked by
    arrtool.profile_conf_errors when it is staged, never trusted from here."""
    if not isinstance(rep, dict):
        return None
    out = []
    for t in rep.get("templates") or [] if isinstance(rep.get("templates"), list) else []:
        if not isinstance(t, dict) or not TEMPLATE_ID_RX.match(str(t.get("id") or "")) or \
                t.get("app") not in ("radarr", "sonarr") or t.get("source") not in ("TRaSH", "Dictionarry") or \
                not isinstance(t.get("value"), dict):
            continue
        sc = t.get("scores") if isinstance(t.get("scores"), dict) else {}
        url = str(t.get("url") or "")
        out.append({"id": t["id"], "source": t["source"], "app": t["app"], "name": str(t.get("name") or "")[:80],
                    "about": str(t.get("about") or "")[:600],
                    "url": url if url.startswith(("https://trash-guides.info/", "https://dictionarry.dev/")) else "",
                    "value": t["value"], "unusable": _strs(t.get("unusable"))[:5],
                    "left_out": _strs(t.get("left_out"))[:5], "changed": t.get("changed") is True,
                    "new": t.get("new") is True,
                    "scores": {k: sc.get(k) for k in ("min", "until", "min_upgrade", "formats")
                               if isinstance(sc.get(k), int) and not isinstance(sc.get(k), bool)}})
    return {"at": str(rep.get("at") or "")[:25] or None, "templates": out, "notes": _strs(rep.get("notes"))[:10]}


def template_qualities_text(v):
    out = []
    for x in (v or {}).get("qualities") or []:
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            ms = _strs(x.get("qualities"))
            out.append(f"{x.get('name')} ({', '.join(ms[:6])}{' …' if len(ms) > 6 else ''})")
    return out


def template_about(about, most=240):
    """a template's description as one line: its lines joined, a long one cut after a whole word"""
    t = " ".join(str(about or "").split())
    return t if len(t) <= most else t[:most].rsplit(" ", 1)[0] + "…"


def template_targets(profiles, app, only_4k=()):
    """[(value, label)] for the Stage form: each base profile of each library of this app that may be staged (never
    a protected one, of one in only_4k just its 4K profiles: template_fit), from the Apps check's last
    read; [] when it hasn't read any"""
    out = []
    for lb in (profiles or {}).get("libraries") or []:
        if lb.get("app") != app or lb.get("protected"):
            continue
        bases = sorted({arrtool.base_of(str(p["name"])) for p in ((lb.get("live") or {}).get("quality") or [])
                        if isinstance(p, dict) and p.get("name")})
        out += [(f"{lb['instance']}|{b}", f"{lb['instance']} · {b}") for b in bases
                if lb["instance"] not in only_4k or arrtool.is_4k_profile({"name": b})]
    return out


TEMPLATE_NOTE = help_list(
    [Html("<b>Stage</b> sets them for the base profile you pick. Its Keep / Efficient / Lossless variants follow it. "
          "Then plan, read and Apply on <a href='/changes'>Changes</a>, as with any profile setting."),
     Html("<b>Scores stay yours</b>: this tool's own formats and score thresholds keep deciding which release wins, "
          "so a template's format scores are listed, never staged."),
     "Nothing here changes an app.",
     "The profile templates job downloads TRaSH's and Dictionarry's lists from GitHub each time it runs. It only "
     "downloads: nothing about your library is sent."],
    lead="Each template becomes the allowed qualities (highest first), Upgrade Until, upgrades on or off and, on "
         "Radarr, the language.")


def render_templates(rep, profiles, q=None, note="", err="", insts=None):
    """/templates: the profile-templates job's last read, each with a Stage form for the libraries it fits
    (template_fit; insts: the config's libraries). 1.3.0: the library is picked first (?lib=; the only one is picked by
    itself), and then only what it can take is listed. With none picked: every template, folded, by source and app"""
    q = q or {}
    insts = insts if isinstance(insts, dict) else {}
    rep = clean_templates(rep)
    if not rep:
        return page("Templates", templates_tabs("") + flash_html(note, err) + empty_state(
            "No profile templates yet", "TRaSH's and Dictionarry's ready-made quality profiles, each with a button "
            "to stage it for one of your profiles.", "profile-templates", "/templates"), current="/templates")
    src = q.get("source") if q.get("source") in ("TRaSH", "Dictionarry") else ""
    app = q.get("app") if q.get("app") in ("radarr", "sonarr") else ""
    out = [flash_html(note, err), TEMPLATE_NOTE,
           f"<p class=mut>Read {when_text(rep.get('at'))}.</p>"]
    for x in rep["notes"]:
        out.append(f"<p class=warn>{_e(x)}</p>")

    # the libraries a template may be staged for (never a protected one), and the one picked
    may = [lb for lb in (profiles or {}).get("libraries") or [] if lb.get("app") in APP_NAMES and not lb.get("protected")
           and arrtool.INSTANCE_NAME_RX.match(str(lb.get("instance") or ""))]
    one = next((lb for lb in may if lb["instance"] == q.get("lib")), may[0] if len(may) == 1 and not app else None)
    lib = one["instance"] if one else ""
    if one:
        app, profiles = "", {"libraries": [one]}

    def chip(label, s, a, on, n=""):
        # the source filter keeps the library or app chosen and the other way round: the filters combine
        qs = "&".join(f"{k}={v}" for k, v in (("source", s), ("app", a), ("lib", n)) if v)
        return (f"<a href='/templates{'?' + qs if qs else ''}'{' aria-current=page' if on else ''}>{_e(label)}"
                "</a>")
    # §9.2: two segmented bars (which filter), as every list's filters, not green-filled chips
    out.append("<div class=qfs>" + (
        "<div class=qf aria-label='Library'>" + "".join(
            chip(lb["instance"], src, "", lib == lb["instance"], lb["instance"]) for lb in may) +
        chip("Every library", src, "", not lib and not app) + "</div>" if len(may) > 1 else "") +
        "<div class=qf aria-label='Source'>" + "".join(chip(lb, sv, app, src == sv, lib) for lb, sv in (
            ("All sources", ""), ("TRaSH", "TRaSH"), ("Dictionarry", "Dictionarry"))) + "</div>" +
        ("" if lib else "<div class=qf aria-label='App'>" + "".join(chip(lb, src, av, app == av) for lb, av in (
            ("Both apps", ""), ("Radarr", "radarr"), ("Sonarr", "sonarr"))) + "</div>") + "</div>")
    qs = "&".join(f"{k}={v}" for k, v in (("source", src), ("app", app), ("lib", lib)) if v)
    back = "/templates" + ("?" + qs if qs else "")
    libs = {a: [lb["instance"] for lb in ([one] if one else may) if lb["app"] == a] for a in ("radarr", "sonarr")}
    sel = [t for t in rep["templates"] if (not src or t["source"] == src) and (not app or t["app"] == app)]
    if one:
        every = [t for t in sel if t["app"] == one["app"]]
        sel = [t for t in every if not t["unusable"] and (
            not template_fit(t, lib, insts.get(lib)) or template_targets(profiles, t["app"], [lib]))]
        left = len(every) - len(sel)
        out.append(f"<p class=mut>What {_e(lib)} can take." + (
            f" {plural(left, 'template')} left out: it can't be staged, or doesn't fit this library." if left == 1 else
            f" {left} templates left out: they can't be staged, or don't fit this library." if left else "") + "</p>")
    elif len(may) > 1:
        out.append("<p class=mut>Pick a library to see only what fits it.</p>")
    if not sel:
        out.append("<p class=mut>No template matches.</p>")
    for (s, a) in (("TRaSH", "radarr"), ("TRaSH", "sonarr"), ("Dictionarry", "radarr"), ("Dictionarry", "sonarr")):
        grp = [t for t in sel if t["source"] == s and t["app"] == a]
        if not grp:
            continue
        out.append(f"<section class=fold><details{' open' if lib or src or app else ''}><summary><h2>{_e(s)} <span class=mut>"
                   f"{_e(APP_NAMES.get(a, a))} · {len(grp)}</span></h2></summary>")
        head = ("<table><tr><th>template</th><th>allowed, highest first</th><th>upgrade until</th>"
                "<th>stage for</th></tr>")
        trs = {False: [], True: []}                     # True: French and German releases only
        for t in grp:
            v = t["value"]
            flag = (" <span class='pill p-find'>changed</span>" if t["changed"] else
                    " <span class='pill p-run'>new</span>" if t["new"] else "")
            name = (f"<a href='{_e(t['url'])}' rel='noopener noreferrer'>{_e(t['name'])}</a>" if t["url"]
                    else _e(t["name"]))
            sc = t["scores"]
            kept = []
            if sc:
                kept.append(f"its scores (min {_e(sc.get('min', '-'))}, until {_e(sc.get('until', '-'))}, "
                            f"{_e(sc.get('formats', 0))} formats)")
            kept += [_e(x) for x in t["left_out"]]
            why = {n: template_fit(t, n, insts.get(n)) for n in libs[a]}
            fits, held = [n for n in libs[a] if not why[n]], [n for n in libs[a] if why[n]]
            if t["unusable"]:
                stage = "<span class=warn>can't be staged: " + _e("; ".join(t["unusable"])) + "</span>"
            elif not libs[a]:
                stage = f"<span class=mut>no {_e(APP_NAMES.get(a, a))} library that may be staged</span>"
            elif not fits and not template_targets(profiles, a, held):
                stage = f"<span class=mut>Not for the 1080p profiles of {_e(', '.join(held))}: it {_e(why[held[0]])}.</span>"
            else:
                hid = (f"<input type=hidden name=template value='{_e(t['id'])}'>"
                       f"<input type=hidden name=back value='{_e(back)}'>")
                targets = template_targets(profiles, a, held)
                if targets:
                    pick = _sel("target", targets, "library and profile")
                else:
                    pick = (_sel("instance", [(n, n) for n in fits], "library") +
                            "<input name=profile required maxlength=120 placeholder='base profile name' "
                            "aria-label='base profile'>")
                stage = f"<form class=ctl method=post action='{TEMPLATE_POST}'>{hid}{pick}<button class=stg>Stage</button></form>"
                if held:
                    stage += f"<div class=mut>Not for the 1080p profiles of {_e(', '.join(held))}: it {_e(why[held[0]])}.</div>"
            trs[bool(TEMPLATE_LANG_RX.search(t["name"]))].append(
                       f"<tr><td><span class=t>{name}</span>{flag}"
                       f"{'<div class=mut>' + _e(template_about(t['about'])) + '</div>' if t['about'] else ''}"
                       f"{'<div class=mut>Not staged: ' + '; '.join(kept) + '</div>' if kept else ''}</td>"
                       f"<td>{_e(', '.join(template_qualities_text(v)))}</td>"
                       f"<td>{_e(v.get('cutoff') or '-')}<div class=mut>upgrades "
                       f"{'on' if v.get('upgrade_allowed') else 'off'}"
                       f"{', language ' + _e(v['language']) if v.get('language') else ''}</div></td>"
                       f"<td>{stage}</td></tr>")
        if trs[False]:
            out.append(head + "".join(trs[False]) + "</table>")
        if trs[True]:
            out.append(f"<details class=hfold><summary>For French or German releases ({len(trs[True])})</summary>"
                       + head + "".join(trs[True]) + "</table></details>")
        out.append("</details></section>")
    out.append("<p class=mut>The library and profile lists come from the Apps check's last read of your profiles "
               "(<a href='/profiles'>Profiles</a>). A quality name Radarr/Sonarr doesn't have stops the plan on Changes, "
               "before anything is changed.</p>")
    return page("Templates", templates_tabs("") + "".join(out), current="/templates")


# ------------------------------------------------------------ TRaSH formats and size presets (data/trash-formats.json)
TRASH_FORMAT_POST = "/changes/trash-format"
TRASH_SIZES_POST = "/changes/trash-sizes"
TEMPLATES_BACK_RX = re.compile(r"^/templates\?show=(formats|sizes)(&app=(radarr|sonarr))?"
                               r"(&cat=(HDR|Audio|Streaming|Language))?\Z")
TRASH_CAT_WORDS = {"HDR": "HDR formats", "Audio": "Audio", "Streaming": "Streaming services", "Language": "Language"}


def templates_tabs(show):
    """the Templates page's three views: TRaSH's and Dictionarry's quality profiles (the profile-templates job), and
    TRaSH's custom formats and size presets (the vendored copy, no job). Under the hub's underline tabs they are the
    segmented bar every other "which view of this list" uses (quick_filters), not green-filled chips (§9.2: one
    look per job, and green is for the main action)"""
    return "<div class='qf ttabs' aria-label='Template kinds'>" + "".join(
        f"<a href='/templates{'?show=' + v if v else ''}'{' aria-current=page' if show == v else ''}>{_e(lb)}</a>"
        for lb, v in (("Quality profiles", ""), ("Custom formats", "formats"), ("Quality sizes", "sizes"))) + "</div>"


def trash_source_line(cat):
    s = (cat or {}).get("source") or {}
    c = str(s.get("commit") or "")
    return (f"Copied into this version from TRaSH Guides commit <code>{_e(c[:12] or '?')}</code>"
            f"{' (' + _e(s.get('date')) + ')' if s.get('date') else ''} by a reviewed change, never fetched while "
            "it runs.")


def trash_formats_in_use(cfg, pending):
    """{(instance, format name): (score, staged)}: the custom_formats each library has in its config, and those
    staged on Changes (a staged one wins)"""
    out = {}
    for n, c in ((cfg or {}).get("instances") or {}).items():
        for x in (c or {}).get("custom_formats") or [] if isinstance((c or {}).get("custom_formats"), list) else []:
            if isinstance(x, dict) and isinstance(x.get("name"), str):
                out[(n, x["name"])] = (x.get("score"), False)
    for e in pending or []:
        if isinstance(e, dict) and e.get("kind") == "cformat" and isinstance(e.get("value"), dict):
            out[(e.get("instance"), e["value"].get("name"))] = (e["value"].get("score"), True)
    return out


def trash_score_range(ls, room):
    """the score box's usable range for the libraries ls: '-10,000 to 155', or per library when they differ. A
    library with no room left (a headroom of 0 or less) is said in words: 0 and every negative score still stage
    there, no positive one does."""
    tops = {n: (max(0, min(10000, room[n])) if isinstance(room.get(n), int) else 10000) for n in ls}
    if not tops:
        return ""
    full = [n for n, v in tops.items() if v == 0]
    vals = set(tops.values())
    if len(vals) == 1:
        if full:
            return f"-10,000 to 0 (no positive score fits in {', '.join(full)} now)"
        return f"-10,000 to {fmt_n(vals.pop())}"
    return "-10,000 up to " + ", ".join(f"{fmt_n(v)} in {n}" for n, v in tops.items() if v > 0) + \
        (f"; no positive score fits in {', '.join(full)} now" if full else "")


def render_trash_formats(cat, libs, have, q=None, note="", err="", room=None, pending=None):
    """/templates?show=formats: TRaSH's HDR, audio, streaming and language formats by cf-group, each with a Stage
    form (library and score) and each group with Stage the group (its required and default formats, score 0).
    libs: {app: [libraries a format may be staged for]}; have: trash_formats_in_use()"""
    q = q or {}
    if not cat:
        return page("Templates", intro="Template formats", body=templates_tabs("formats") + flash_html(note, err) +
                    "<p class=warn>This version has no copy of TRaSH's formats (data/trash-formats.json is missing "
                    "or unreadable).</p>", current="/templates")
    app = q.get("app") if q.get("app") in ("radarr", "sonarr") else \
        ("sonarr" if not libs.get("radarr") and libs.get("sonarr") else "radarr")
    c_ = q.get("cat") if q.get("cat") in arrtool.TRASH_CATEGORIES else ""
    back = page_url("/templates", show="formats", app=app, cat=c_)
    ca = cat[app]
    # the answer first: these are optional extras; the rules for staging them and where they come from under More
    out = [templates_tabs("formats"), flash_html(note, err),
           "<p class=pans><b>Optional extras: most owners need none of these.</b> Add one only for something the ladder "
           "doesn't cover, for example to prefer Atmos audio or one streaming service. Stage it for a library, then "
           "plan and Apply on <a href='/changes'>Changes</a>. Nothing here changes an app.</p>", help_list(
        ["Stage the group stages a group's required and default formats at score 0. Then give each the score you "
         "want in its row."],
        more=[Html("<b>Score</b>: 0 marks matching releases without changing which one wins. A positive score is a "
                   "bonus on top of the release-group ladder: all your formats' bonuses together must stay under the "
                   "gap between two x265 ranks and under the room an unknown group's x264 release has below the "
                   "listed x264 groups, so Changes refuses one that would cross either. TRaSH's own score is shown "
                   "beside, for reference."),
              "Formats TRaSH lists as conflicting are never staged together in one library.",
              "Where this tool's own formats already cover part of a group, its card names them: a release that "
              "matches both is scored by both.",
              "Managed and Language guards only libraries only: those are the modes that build your own custom formats. "
              "Read only libraries are never offered.",
              "A format whose regex uses syntax only .NET understands (a look-behind of varying length) can't pass "
              "this tool's config check, so it isn't offered: the last fold names them.",
              Html("TRaSH Guides' HDR, audio, streaming-service and language custom formats. Staged, one becomes one "
                   "of that library's own custom formats. " + trash_source_line(cat))])]

    def chip(label, a, cc, on):
        return f"<a href='{_e(page_url('/templates', show='formats', app=a, cat=cc))}'{' aria-current=page' if on else ''}>" \
               f"{_e(label)}</a>"
    # §9.2: the app and the category as two segmented bars, not green-filled chips
    out.append("<div class=qfs><div class=qf aria-label='App'>" + "".join(chip(APP_NAMES[a], a, c_, a == app)
                                                                         for a in ("radarr", "sonarr")) +
               "</div><div class=qf aria-label='Kind'>" + "".join(chip(lb, app, v, v == c_) for lb, v in (("All", ""),) + tuple(
                   (TRASH_CAT_WORDS[k], k) for k in arrtool.TRASH_CATEGORIES)) + "</div></div>")
    ls = libs.get(app) or []
    if not ls:
        out.append(f"<p class=mut>No Managed or Language guards only {_e(APP_NAMES[app])} library to stage for: the list is shown "
                   "for reading.</p>")
    conf = collections.defaultdict(list)
    for s in ca["conflicts"]:
        for x in s:
            conf[x["id"]] += [y["name"] for y in s if y["id"] != x["id"]]
    hid = (f"<input type=hidden name=app value='{_e(app)}'>"
           f"<input type=hidden name=back value='{_e(back)}'>")
    pick = _sel("instance", [(n, n) for n in ls], "library") if ls else ""
    rng = trash_score_range(ls, room or {})
    if rng:
        # the range before any box: TRaSH's own scores are far bigger than this ladder leaves room for. It comes from
        # the applied config (a GET writes nothing), so a format staged since is said, not counted
        staged = any(isinstance(e, dict) and e.get("kind") == "cformat" and e.get("instance") in ls
                     for e in (pending or ()))
        out.append(f"<p class=mut><b>Scores you can use here: {_e(rng)}"
                   f"{' (before what you have staged on Changes)' if staged else ''}.</b> A positive score is a "
                   "bonus on top of the ranks, so it has to stay under the gap between two x265 ranks and under the "
                   "room an unknown group's x264 release has below the listed x264 groups, and keep a blocked "
                   "release blocked (less what your other formats already add). TRaSH's score column is for "
                   "reference: most of them won't fit.</p>")
    dotnet = collections.OrderedDict()           # formats whose regex only .NET compiles: named once, at the end
    for g in ca["groups"]:
        if c_ and g["category"] != c_:
            continue
        shown = [m for m in g["formats"] if not trash_dotnet_only(ca["formats"][m["id"]])]
        for m in g["formats"]:
            if m not in shown:
                dotnet[m["id"]] = ca["formats"][m["id"]]["name"]
        if not shown:
            continue
        body = []
        if g["about"]:
            body.append(f"<p class=mut>{_e(g['about'].splitlines()[0][:300])}</p>")
        ov = [x for x in arrtool.TRASH_OVERLAPS.get(g["category"], ())]
        if ov:
            body.append(f"<p class=mut>Already covered by this tool's own: {_e(', '.join(ov))}.</p>")
        n_std = sum(1 for m in shown if m["required"] or m["default"])
        # review 3 (B7): Stage is outlined, as on every other page (stg: 29-review3-pages.css); filled green is a
        # page's one main action
        # review 5 (B7): a group of one format has one Stage, its row's (Stage the group beside it staged the same)
        one_ = len(shown) == 1 and not ca["formats"][shown[0]["id"]]["unusable"]
        if ls and n_std and not one_:
            body.append(f"<form class=ctl method=post action='{TRASH_FORMAT_POST}'>{hid}"
                        f"<input type=hidden name=group value='{_e(g['id'])}'>{pick}"
                        f"<button class=stg>Stage the group</button><span class=hint>{_e(plural(n_std, 'format'))}, at "
                        "score 0</span></form>")
        # one column layout for every group's table, so the columns line up card to card
        body.append("<table class=tfmt><colgroup><col><col class=tf-s><col class=tf-u><col class=tf-st></colgroup>"
                    "<tr><th>format</th><th class=num>TRaSH score</th><th>in your libraries</th>"
                    "<th>stage for</th></tr>")
        for m in shown:
            f = ca["formats"][m["id"]]
            tags = []
            if m["required"]:
                tags.append("required")
            elif m["default"]:
                tags.append("default")
            sub = []
            if conf.get(f["id"]):
                sub.append("conflicts with " + ", ".join(conf[f["id"]]))
            if f["unusable"]:
                sub.append("can't be staged: " + "; ".join(f["unusable"]))
            used = [f"{n} ({sc}{', staged' if st else ''})" for (n, nm), (sc, st) in sorted(have.items(), key=str)
                    if nm == f["name"] and n in (libs.get(app) or [])]
            if f["unusable"] or not ls:
                stage = "<span class=mut>-</span>"
            else:
                stage = (f"<form class=ctl method=post action='{TRASH_FORMAT_POST}'>{hid}"
                         f"<input type=hidden name=format value='{_e(f['id'])}'>{pick}"
                         "<input name=score maxlength=6 size=6 value='0' "
                         f"aria-label='score for {_e(f['name'])}' title='{_e(rng)}'><button class=stg>Stage</button>"
                         f"<span class=hint>{_e(rng)}</span></form>")
            body.append(f"<tr><td><span class=t>{_e(f['name'])}</span>"
                        + "".join(f" <span class='pill p-run'>{_e(t)}</span>" for t in tags)
                        + (f"<div class=mut>{_e(' · '.join(sub))}</div>" if sub else "")
                        + f"</td><td class=num>{_e(fmt_n(f['score']) if f['score'] is not None else '-')}</td>"
                        f"<td>{_e(', '.join(used)) if used else '<span class=mut>none</span>'}</td>"
                        f"<td>{stage}</td></tr>")
        body.append("</table>")
        sid = "tf-" + re.sub(r"[^a-z0-9]+", "-", g["name"].lower()).strip("-")[:60]
        out.append(fold_section(sid, _e(g["name"]), "".join(body), count=len(shown), open_=bool(c_)))
    if dotnet:
        out.append(fold_section(
            "tf-dotnet", _e(f"{plural(len(dotnet), 'format')} can't be checked safely here, so they aren't offered"),
            "<p class=mut>Their regex uses a look-behind of varying length, which only .NET (Radarr and Sonarr) "
            "understands. This tool checks every regex before it stages one, so these aren't offered here. Add them "
            "in Radarr/Sonarr yourself if you want them.</p><ul>" + "".join(f"<li>{_e(n)}</li>" for n in dotnet.values())
            + "</ul>", open_=False))
    return page("Templates", "".join(out), current="/templates", intro="Template formats")


def trash_dotnet_only(f):
    """a TRaSH format kept out only because a regex of it compiles in .NET and not in Python's re"""
    why = f.get("unusable") or []
    return bool(why) and all("the regex doesn't compile" in str(w) for w in why)


# TRaSH's size preset ids as names
SIZE_PRESET_WORDS = {"sqp-streaming": "SQP streaming", "sqp-uhd": "SQP UHD", "anime": "Anime", "movie": "Movie",
                     "series": "Series"}


def size_preset_words(name):
    return SIZE_PRESET_WORDS.get(str(name), str(name))


def trash_size_fit(z, n, inst):
    """why TRaSH size preset z isn't offered for library n (config block inst), or "": a UHD preset only for a 4K
    library; a preset whose 1080p minimum refuses compact x265 encodes (Movie, Series, SQP streaming) not for a
    Managed one, whose ladder ranks exactly those encodes"""
    inst = inst if isinstance(inst, dict) else {}
    if "uhd" in str(z.get("name") or "").lower() and not library_is_4k(n, inst):
        return "is a 4K preset, for 4K libraries only"
    if inst.get("mode") in ("tiered", "ladder") and trash_size_x265_hostile(z):
        return "refuses small x265 encodes, so it isn't for a Managed library"
    return ""


def library_is_anime(n, inst):
    """an anime library: the anime pack, or 'anime' in its name"""
    inst = inst if isinstance(inst, dict) else {}
    return inst.get("pack") == "anime" or "anime" in str(n).lower()


def trash_size_x265_hostile(z):
    """the 1080p qualities of preset z whose min refuses compact x265 encodes (arrtool.size_min_refuses_x265)"""
    d = tiers_data()
    if not d.get("size_floor") or "lo_gbh" not in d:
        return []
    return [q for q, v in (z.get("qualities") or {}).items() if isinstance(v, dict)
            and arrtool.size_min_refuses_x265(d, q, v.get("min"))]


def render_trash_sizes(cat, libs, have=None, note="", err="", insts=None):
    """/templates?show=sizes: TRaSH's quality-size presets per app, each with a Stage form that stages every
    quality of it into one library's quality_sizes. libs: {app: [libraries]}; have: {instance: quality_sizes}. A
    preset no library may take says why once, on its fold header; one only some may take names those it skips."""
    have = have or {}
    out = [templates_tabs("sizes"), flash_html(note, err)]
    if not cat:
        out.append("<p class=warn>This version has no copy of TRaSH's size presets (data/trash-formats.json is "
                   "missing or unreadable).</p>")
        return page("Templates", "".join(out), current="/templates", intro="Template sizes")
    out.append(help_list(
        ["Stage puts every quality of the preset into the library's quality_sizes (min, preferred and max in MB "
         "per minute). A quality the library doesn't have is left out and named.",
         Html("Then plan, read and Apply on <a href='/changes'>Changes</a>. A quality's size you set yourself on "
              "<a href='/profiles'>Profiles</a> is replaced. Nothing here changes an app."),
         "A Managed library already gets a size floor from this tool (the smallest a good compact x265 encode "
         "is), so it needs no preset: most presets would refuse those encodes."],
        lead=Html("TRaSH Guides' quality-size presets. " + trash_source_line(cat))))
    insts = insts if isinstance(insts, dict) else {}
    for app in ("radarr", "sonarr"):
        for z in cat[app]["sizes"]:
            all_ = list(libs.get(app) or [])
            why = {n: trash_size_fit(z, n, insts.get(n)) for n in all_}
            ls = [n for n in all_ if not why[n]]
            held = collections.OrderedDict()
            for n in all_:
                if why[n]:
                    held.setdefault(why[n], []).append(n)
            rows = ["<table><tr><th>quality</th><th class=num>Min (MB/min)</th><th class=num>Preferred (MB/min)</th>"
                    "<th class=num>Max (MB/min)</th></tr>"]
            for qn, v in z["qualities"].items():
                rows.append(f"<tr><td>{_e(qn)}</td>" + "".join(f"<td class=num>{_mbm(v.get(k))}</td>"
                                                              for k in ("min", "preferred", "max")) + "</tr>")
            rows.append("</table>")
            head = []
            using = [n for n in ls if all((have.get(n) or {}).get(qn) == v for qn, v in z["qualities"].items())]
            if using:
                head.append(f"<p class=mut>Already in the config of {_e(', '.join(using))}.</p>")
            bad = trash_size_x265_hostile(z)
            x265_words = ("Its minimum for " + ", ".join(bad) + f" is above "
                          f"{format(arrtool.x265_size_limit(tiers_data()), '.0f')} MB per minute (about "
                          f"{format(tiers_data().get('lo_gbh'), 'g')} GB an hour), so many of the x265 ladder's "
                          "compact encodes would be refused.") if bad else ""
            blocked = bool(all_) and not ls
            hdr_why = ""
            if blocked:
                # said once: the header names why, the body says it in full, no second "no library" line
                reasons = list(held)
                hdr_why = (f"can't be staged: it {reasons[0]}" if len(reasons) == 1 else
                           "can't be staged for any of your libraries")
                more = ([] if len(reasons) == 1 else
                        [f"For {', '.join(ns)} it {w}." for w, ns in held.items()]) + ([x265_words] if bad else [])
                if more:
                    head.append(f"<p class=warn>{_e(' '.join(more))}</p>")
            else:
                if bad:
                    head.append(f"<p class=warn>Refuses small x265 encodes. {_e(x265_words)} Not for a Managed "
                                "library.</p>")
                for w, ns in held.items():
                    head.append(f"<p class=mut>Not offered for {_e(', '.join(ns))}: it {_e(w)}.</p>")
            anime_on = [n for n in ls if not library_is_anime(n, insts.get(n))]
            if "anime" in str(z.get("name") or "").lower() and anime_on:
                head.append(f"<p class=warn>Made for anime. {_e(', '.join(anime_on))} "
                            f"{'is not an anime library' if len(anime_on) == 1 else 'are not anime libraries'}: these "
                            "sizes would apply "
                            "to every title there. Stage it only for an anime library.</p>")
            if ls:
                head.append(f"<form class=ctl method=post action='{TRASH_SIZES_POST}'>"
                            f"<input type=hidden name=app value='{_e(app)}'>"
                            f"<input type=hidden name=preset value='{_e(z['name'])}'>"
                            "<input type=hidden name=back value='/templates?show=sizes'>"
                            + _sel("instance", [(n, n) for n in ls], "library") +
                            "<button class=stg>Stage</button></form>")
            elif not all_:
                head.append(f"<p class=mut>No {_e(APP_NAMES[app])} library that may be staged.</p>")
            title = f"{APP_NAMES[app]} · {size_preset_words(z['name'])}" + (
                f" ({size_preset_words(z['type'])})" if z["type"] and z["type"] != z["name"] else "")
            label = _e(title) + (f" <span class=mut>· {_e(hdr_why)}</span>" if hdr_why else "")
            out.append(fold_section(f"ts-{app}-{z['name']}", label, "".join(head + rows), count=len(z["qualities"]),
                                    open_=False))
    return page("Templates", "".join(out), current="/templates", intro="Template sizes")


# ------------------------------------------------------------ event webhooks (docs/write-gates.md, "Jobs, Run now and webhooks")
# Radarr, Sonarr, Tautulli and Seerr POST to /api/webhooks/<source>/<secret> so the matching checks run soon instead
# of at their next timer. A webhook only queues jobs from WEBHOOK_JOBS, a fixed list in code: the read-only ones, and
# the scheduled writers only when the owner has turned them on (queue-clean removes only with its own apply: true).
# It never passes --apply itself and never takes an Apply; the secret is the only thing that lets it past the page
# login and the same-origin check. LAN only: never publish these URLs through a tunnel or reverse proxy.
WEBHOOK_PREFIX = "/api/webhooks/"
WEBHOOK_POST = "/settings/webhook"
# Jellyfin (its Webhook plugin) and Emby (Settings > Webhooks) post here too
WEBHOOK_SOURCES = ("radarr", "sonarr", "tautulli", "seerr", "jellyfin", "emby")
WEBHOOK_LABELS = {"radarr": "Radarr", "sonarr": "Sonarr", "tautulli": "Tautulli",
                  "seerr": "Seerr (Overseerr, Jellyseerr)", "jellyfin": "Jellyfin", "emby": "Emby"}
WEBHOOK_PATH_RX = re.compile(r"^/api/webhooks/([a-z]{1,16})/([A-Za-z0-9_-]{20,128})/?\Z")
WEBHOOK_BODY_MAX = 64 * 1024         # bytes: a Sonarr season-pack import is a few KB
WEBHOOK_SETTLE_JOB = {"plex-addedat": 300, "plex-check": 300,     # Plex scans the new file first
                      "media-addedat": 300, "media-check": 300,      # so do Jellyfin and Emby
                      "integrity-scan": 120}                         # the import finishes moving the file
WEBHOOK_JOB_EVERY_JOB = {"import-check": 900, "fleet": 900, "plex-check": 3600, "media-check": 3600,
                         "watch-audit": 3600, "integrity-scan": 1800}
WEBHOOK_LOOKS = (40, 100)            # early-fakes looks this many seconds after a grab, each time (1.3.0)
WEBHOOK_LOOKS_APART = 15             # two looks closer than this are one
WEBHOOK_LOOKS_MAX = 20
WEBHOOK_EVENTS_KEEP = 50
# queued only when service.jobs.<name>.enabled is true
WEBHOOK_WRITERS = ("repair-imports", "plex-addedat", "media-addedat")
WEBHOOK_JOBS = ("import-check", "upgrade-report", "fleet", "plex-check", "requests-audit", "queue-clean",
                "media-check", "watch-audit", "integrity-scan", "early-fakes") + WEBHOOK_WRITERS
# an import also queues the Jellyfin/Emby date fix (a writer: only once its job is on, and only with a jellyfin or
# emby block) as it does Plex's; a rename re-checks both media servers' paths. integrity-scan (read-only, only when
# its schedule is on) probes new imports first, so an import is checked soon
_ARR_HOOK = {"Download": ("import-check", "upgrade-report", "repair-imports", "plex-addedat", "media-addedat",
                          "integrity-scan"),
             "ImportComplete": ("import-check", "upgrade-report", "repair-imports", "plex-addedat", "media-addedat",
                                "integrity-scan"),
             "Rename": ("plex-check", "media-check"), "Grab": ("queue-clean",), "ManualInteractionRequired": ("queue-clean",),
             "Health": ("fleet",), "HealthRestored": ("fleet",), "ApplicationUpdate": ("fleet",), "Test": ()}
_SEERR_MEDIA = ("MEDIA_PENDING", "MEDIA_APPROVED", "MEDIA_AUTO_APPROVED", "MEDIA_AUTO_REQUESTED", "MEDIA_AVAILABLE",
                "MEDIA_DECLINED", "MEDIA_FAILED")
WEBHOOK_EVENTS = {
    "radarr": _ARR_HOOK, "sonarr": dict(_ARR_HOOK, Grab=("early-fakes", "queue-clean")),
    # Tautulli sends what its JSON Data template says: {"event": "{action}"}; "created" is Recently Added
    "tautulli": {"created": ("plex-addedat", "plex-check"), "test": ()},
    "seerr": dict({k: ("requests-audit",) for k in _SEERR_MEDIA}, ISSUE_CREATED=("import-check",),
                  ISSUE_REOPENED=("import-check",), TEST_NOTIFICATION=()),
    # the Jellyfin Webhook plugin sends what its template says: {"NotificationType": "{{NotificationType}}"}
    "jellyfin": {"ItemAdded": ("media-check", "media-addedat"), "PlaybackStop": ("watch-audit",), "Test": ()},
    # Emby's own webhooks (application/json): {"Event": "library.new", ...}
    "emby": {"library.new": ("media-check", "media-addedat"), "playback.stop": ("watch-audit",),
             "system.notificationtest": (), "system.webhooktest": ()},
}
_HOOK_EVENT_RX = re.compile(r"^[A-Za-z][A-Za-z_.]{0,39}\Z")


def _hook_int(x):
    """a positive id from an untrusted body, or None: ints and short digit strings only"""
    if isinstance(x, bool):
        return None
    if isinstance(x, str) and re.fullmatch(r"\d{1,10}", x.strip()):
        x = int(x.strip())
    return x if isinstance(x, int) and 0 < x < 2 ** 31 else None


def webhook_classify(source, body):
    """(event, jobs, ids) for one parsed webhook body. event is a name from the source's own list (else "other"),
    jobs the fixed tuple for it, ids only validated integers. Nothing else from the body is kept, logged or shown."""
    def get(d, *path):
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
        return d
    table = WEBHOOK_EVENTS.get(source) or {}
    if source in ("radarr", "sonarr"):
        raw = body.get("eventType")
    elif source == "tautulli":
        raw = body.get("event", body.get("action"))
    elif source == "jellyfin":
        raw = body.get("NotificationType", body.get("notificationType"))
    elif source == "emby":
        raw = body.get("Event", body.get("event"))
    else:
        raw = body.get("notification_type")
    raw = raw.strip() if isinstance(raw, str) else ""
    key = next((k for k in table if k.lower() == raw.lower()), None)
    event = key if key else ("other: " + raw if _HOOK_EVENT_RX.match(raw) else "other")
    if key == "Download" and body.get("isUpgrade") is True:
        event = "Download (upgrade)"
    ids = {}
    for name, val in (("movie", get(body, "movie", "id")), ("series", get(body, "series", "id")),
                      ("rating_key", body.get("rating_key")), ("tmdb", get(body, "media", "tmdbId")),
                      ("tvdb", get(body, "media", "tvdbId"))):
        n = _hook_int(val)
        if n is not None:
            ids[name] = n
    return event, (tuple(table[key]) if key else ()), ids


def webhook_episodes(source, body):
    """[[season, episode], ...] a Sonarr webhook names (numbers only, at most 200): which files an import replaced"""
    out = []
    for e in body.get("episodes") if source == "sonarr" and isinstance(body.get("episodes"), list) else ():
        p = [e.get("seasonNumber"), e.get("episodeNumber")] if isinstance(e, dict) else []
        if p and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 100000 for x in p) and p not in out:
            out.append(p)
    return out[:200]


# http.server's own refusals (the request may be half parsed): one plain sentence under the code, still plain text
SEND_ERROR_WORDS = {
    400: "The request didn't arrive whole. Reload the page and try again.",
    408: "The request came too slowly. Reload the page and try again.",
    414: "The address is too long. Go back to the page and use its buttons and links.",
    431: "The request's headers are too large: clear this site's cookies and reload.",
    501: "This address only answers the page's own requests. Open the page and use its buttons.",
    505: "This browser or tool speaks an HTTP version the page doesn't. Open it in an ordinary browser.",
}

# the "Not done" page's words for refusals written for an API caller: (pattern, plain sentence). The text itself is
# kept as the exact error (an API caller gets only it)
REFUSAL_WORDS = (
    (re.compile(r"^(?:use POST|use GET|method not allowed)\b", re.I),
     "This address only works from a button on the page. Go back and press the button."),
    (re.compile(r"^cross-origin request refused\b"),
     "For safety this button only works when the page is opened at its own address. Open Optimizearr the way you "
     "normally do and press it again."),
    (re.compile(r"^(?:send the form with a Content-Length|bad Content-Length|request too large|the request body came "
                r"too slowly|the form is too large|bad form)\b", re.I),
     "The form didn't arrive whole. Go back, reload the page and try again."),
    (re.compile(r"^area: one of the To fix areas"), "That To fix list doesn't exist. Go back to To fix and pick one."),
    (re.compile(r"^title: a movie or series name\s*\Z"), "Type a movie or series name first."),
    (re.compile(r"^viewer login\b"),
     "This login can look but not change anything. Log in with the owner's password to change things."),
    (re.compile(r"^this page failed; see service\.log|^this action failed; see service\.log"),
     "This failed inside Optimizearr. Nothing more was sent. The service log has the details."),
)


def refusal_parts(text):
    """(plain sentence, exact error) for a "Not done" page: a sentence written for an API caller in the page's words
    (REFUSAL_WORDS), a said_with message in its two parts, raw output through said_parts"""
    t = str(text or "").strip()
    for rx, words in REFUSAL_WORDS:
        if rx.search(t):
            return words, t
    return said_parts(t)


def refusal_html(text):
    """a refused button's or a failed page's message as html: the plain sentence (and its fix link) first, the exact
    error under it"""
    plain, detail = refusal_parts(text)
    ew = error_words(detail) if detail else None
    fix = ew.fix if ew and ew.kind in ERROR_WORDS and ew.kind != "notjson" else ""
    return f"<p><span class=errp>{_e(plain)}{' ' + fix if fix else ''}</span></p>{error_detail_html(detail)}"


# ------------------------------------------------------------ re-check by itself after a fix or a save (1.0.7)
# After any change the page makes, or any Settings save, the service queues the read-only check that reported the
# problem, as Run now would (RUN_NOW only, never a writer), a minute later so several presses in a row queue one run.
# A job already queued or running isn't queued twice. Until it has run, the row that was fixed says "Fixed just now:
# checking…" instead of the old warning; after it, the row is gone, or says it was still found. Every page write and
# every Settings save names its re-check below (a test checks no gate is missing): the jobs, or () with the reason.
# Jobs whose report covers every library are re-run whole: a partial run (--only) would replace the report with one
# library's rows, so the library a fix touched is kept only for the "Fixed just now" line.
RECHECK_DEBOUNCE = 60            # seconds between a fix or a save and its re-check (later presses join it)
UPDATE_STAGGER = 60              # seconds between the re-runs of the reports from before an update
# in RUN_NOW but never part of a re-check or a Run all: detect-deletions sends Refresh (its own rule: Run now only,
# while it is on), and the other three are not checks (a backup, posters, the template lists)
RECHECK_NOT_CHECKS = ("detect-deletions", "backup", "posters", "profile-templates")
# re-run after an Apply that passed: their results are "from before the last Apply" (Edits in Radarr or Sonarr, the audit,
# and the Apps check, whose profile read Organize's cutoff lines and Profiles show: 1.1.1, so neither says "the next
# Apply sets" a number the last Apply set)
AFTER_APPLY_JOBS = ("drift", "audit", "fleet")


def _audit_only_args(libs):
    """the audit after an Apply, of the libraries it changed only: the others keep their last audit's results"""
    return ["--only"] + [str(x) for x in libs] + ["--merge"]


# 1.1.2 (61): the checks after an Apply that read only the libraries it changed (job -> its extra arguments). The audit
# reads every file (minutes on a big server); drift and the Apps check are quick and report on every library, so they
# still read them all
RECHECK_SCOPED = {"audit": _audit_only_args}
AFTER_ACTIVITY_S = 1800      # Changes names the checks still running after an Apply (or plan) for this long after it
_FIX_BUTTONS = ("fleet",)
_INDEXER_BUTTONS = ("fleet", "scorecard")
_NO_ARR_CALL = "it changes only Optimizearr's own state, which the page reads when it opens"
_ASKS_THE_ARR = "it asks Radarr/Sonarr to search, grab or refresh. What arrives shows on the Queue and in the next reports"
_QUEUE_MARKS = "the Queue page marks the row at once. Queue cleaning, which lists the queue, is a writer and never re-run"
# a page button (an /act "do", or a slow button's kind run by act_start): the checks to run again after it worked
RECHECK_ACTS = {
    "cutoff-score": (("fleet",), ""), "proxy-host": (("fleet",), ""), "remuxlabel": (("audit",), ""),
    "remuxlabel-preview": ((), "a dry run"),
    "apps-bulk": (("fleet",), ""), "apps-undo-all": (("fleet",), ""), "recommend-apply": (("fleet", "verify"), ""),
    "apps-bulk-preview": ((), "a preview only reads"),
    "search": ((), _ASKS_THE_ARR), "episode-search": ((), _ASKS_THE_ARR), "refresh": ((), _ASKS_THE_ARR),
    "releases": ((), "it only lists releases"), "episode-releases": ((), "it only lists releases"),
    "grab": ((), _ASKS_THE_ARR), "queue-grab": ((), _QUEUE_MARKS), "queue-remove": ((), _QUEUE_MARKS),
    "queue-keep": ((), _QUEUE_MARKS),
    "subs": ((), "it asks Bazarr to search. The subtitle check reads what arrives at its next run"),
    "sab-resume": ((), "the Queue page reads the download client when it opens"),
    "nzbget-resume": ((), "the Queue page reads the download client when it opens"),
    "monitor": ((), "the title's own page reads it from Radarr/Sonarr when it opens"),
    "unmonitor": ((), "the title's own page reads it from Radarr/Sonarr when it opens"),
    "delete-file": (("audit", "storage-audit"), ""), "unblock": ((), _ASKS_THE_ARR), "rename": (("audit",), ""),
    "plex-refresh": (("plex-check",), ""), "plex-fix-date": (("plex-check",), ""),
    "ms-fix-date": (("media-check",), ""), "ms-refresh": (("media-check",), ""),
    "ls-keep": ((), "Leaving Soon shows the Keep at once. Its own job is a writer"),
    "snooze": ((), _NO_ARR_CALL), "unsnooze": ((), _NO_ARR_CALL), "snooze-series": ((), _NO_ARR_CALL),
    "unsnooze-series": ((), _NO_ARR_CALL),
    # 1.1.1: Allow an upgrade… / Hold again write only sweep-meta.json, as Skip does
    "sweep-allow": ((), _NO_ARR_CALL), "sweep-hold": ((), _NO_ARR_CALL),
    "add-title": ((), "a new title. To fix's folder row that offers it is checked again (RECHECK_ROW_ACTS)"),
    # the Apps fix buttons: the Apps check (and the indexer scorecard for Prowlarr's indexers)
    "indexer-disable": (_INDEXER_BUTTONS, ""), "indexer-priority": (_INDEXER_BUTTONS, ""),
    "indexer-reject-blocklisted": (_FIX_BUTTONS, ""), "prowlarr-app-reject": (_FIX_BUTTONS, ""), "delay-protocol": (_FIX_BUTTONS, ""),
    "mm-propers": (_FIX_BUTTONS, ""), "mm-episode-title": (_FIX_BUTTONS, ""),
    "prowlarr-retest": (_INDEXER_BUTTONS, ""), "arr-retest": (_FIX_BUTTONS, ""), "prowlarr-sync": (_FIX_BUTTONS, ""),
    "indexer-delete": (_INDEXER_BUTTONS, ""), "indexer-suggested": (_INDEXER_BUTTONS, ""),
    # torrent client buttons: the torrent check lists those torrents
    **{d: (("torrent-audit",), "") for d in arrtool.QBIT_ACTIONS},
    "quarantine": (("storage-audit", "torrent-audit"), ""), "quarantine-undo": (("storage-audit",), ""),
    "quarantine-expire": ((), "it empties dated quarantine folders; Storage reads the quarantine when it opens"),
    "replace-corrupt": ((), "the replacement is searched for. The integrity scan reads every file (slow) and checks "
                            "the new one at its next run"),
    "remove-fake": ((), "it takes its row out of the fake episode check's report itself"),
    "force-import": (("import-check",), ""), "import": (("import-check",), ""),
    # the slow buttons act_start runs: the dry runs change nothing
    "undo-preview": ((), "a dry run"), "relabel-preview": ((), "a dry run"), "reslabel-preview": ((), "a dry run"),
    "replabel-preview": ((), "a dry run"), "queue-bulk-preview": ((), "a dry run"),
    "queue-look": ((), "it only reads the queue, and renews its report itself"),
    "undo": (("group-audit", "hdr-audit", "import-check"), ""), "relabel": (("group-audit",), ""),
    "reslabel": (("hdr-audit",), ""), "replabel": (("import-check", "group-audit"), ""),
    "realow-preview": ((), "a dry run"), "realow": (("sub-audit", "import-check"), ""),
    "sweep-try-preview": ((), "a dry run"), "ls-preview": ((), "a dry run"),
    "queue-bulk": ((), _QUEUE_MARKS), "search-undo-preview": ((), "a dry run"), "search-undo": ((), _QUEUE_MARKS),
    "fix-bulk": ((), "each command it sends is the single button, which queues its own re-check"),
}
# 1.1.6 (P2-3): buttons with no check of their own that still end the To fix row that offers them: that row's check
# runs again (Service._recheck_row_jobs)
RECHECK_ROW_ACTS = frozenset({"add-title", "monitor", "unmonitor"})
# a Restore or naming step run from the page (run_page_write's kinds)
RECHECK_PAGE_WRITES = {"restore": (("drift",), ""), "rename-format": (("fleet",), ""),
                       "rename-pilot": (("audit",), ""), "rename-batch": (("audit",), ""),
                       "rename-plan": ((), "it only reads")}
# an Integrations or Rules card (a Settings save's block): the check that reads that app or uses those rules
RECHECK_BLOCKS = {"qbit": ("torrent-audit",), "transmission": ("torrent-audit",), "deluge": ("torrent-audit",),
                  "rtorrent": ("torrent-audit",), "plex": ("plex-check", "plex-snapshot"),
                  "jellyfin": ("media-check", "media-snapshot"), "emby": ("media-check", "media-snapshot"),
                  "prowlarr": ("fleet", "scorecard"), "sab": ("usenet-audit",), "nzbget": ("usenet-audit",),
                  "seerr": ("requests-audit",), "tautulli": ("watch-audit",), "bazarr": ("sub-audit",),
                  "fleet": ("fleet",), "sub_audit": ("sub-audit",), "watch_audit": ("watch-audit",),
                  "quarantine": ("storage-audit",), "queue_clean": (), "leaving_soon": (), "integrity_scan": (),
                  "detect_deletions": ()}
_SAVE_ONLY = "the config check runs after every save. Nothing else reads this"
_BLOCK = "block"                  # the card's own row in RECHECK_BLOCKS
# a Settings save (its form's section): the checks it runs again, besides the config check every save runs
RECHECK_SECTIONS = {
    "cloudflare": (("fleet",), ""), "mover_pause": (("torrent-audit",), ""),
    "space_pause": ((), _SAVE_ONLY), "category_moves": ((), _SAVE_ONLY),
    "ignored_downloads": ((), "it only makes the jobs do less, from their next run"),
    "report_only": ((), _SAVE_ONLY),
    "schedule": ((), "it changes when jobs run. A job turned on runs at its time (or Turn on and run now)"),
    "job_on": ((), "Turn on and run now queues the job itself"), "sweep_on": ((), _SAVE_ONLY),
    "start_jobs": ((), "Start the jobs queues the first runs itself"),
    "notify": ((), _SAVE_ONLY), "notify_add": ((), _SAVE_ONLY), "notify_remove": ((), _SAVE_ONLY),
    "general": (("fleet",), ""), "connection": (("fleet",), ""), "host_guards": ((), _SAVE_ONLY),
    "storage_folders": (("storage-audit",), ""),
    "instance_add": (("fleet",), ""), "instance_add_many": (("fleet",), ""), "instance_remove": (("fleet",), ""),
    "integration": (_BLOCK, ""), "integration_add": (_BLOCK, ""), "integration_remove": (_BLOCK, ""),
    "integration_server": (_BLOCK, ""), "integration_server_remove": (_BLOCK, ""), "integration_many": (_BLOCK, ""),
    "rules": (_BLOCK, ""), "ls_libraries": (("plex-check", "media-check"), ""),
    "ls_delete": ((), "a writer switch: Leaving Soon re-checks each title before it deletes"),
    "quarantine_on": ((), _SAVE_ONLY), "writer_switch": ((), _SAVE_ONLY), "ro_exceptions": ((), _SAVE_ONLY),
    "library_language": ((), "the next Broken file check counts it"),
    "stop_checking": (("fleet",), ""), "stop_checking_undo": (("fleet",), ""),
}
_STAGES_ONLY = "it stages, plans or takes out a change on Changes: no app changes until Apply"
_HIDES = "it hides a row. Nothing changed in an app"
# every page POST: "act" (its button's row in RECHECK_ACTS), "section" (its form's row in RECHECK_SECTIONS, and the
# config check), the jobs, or () with the reason
RECHECK_POSTS = {
    "/ui/width": ((), "a page preference cookie"),
    THEME_POST: ((), "a page preference cookie"),
    "/fix/remux-label": ("act", ""),
    "/apps/apply-all": ("act", ""), "/apps/undo-all": ("act", ""), "/setup/recommended": ("act", ""),
    "/act": ("act", ""), "/act/search-now": ("act", ""), "/settings/config": ("section", ""),
    "/changes/apply": (AFTER_APPLY_JOBS, ""), "/mismatches/rename-bulk": (("audit",), ""),
    "/backups/restore": ("page-write", ""), "/naming/act": ("page-write", ""),
    "/relabel/run": ("act", ""), "/fix/res-label": ("act", ""), "/fix/replace-label": ("act", ""), "/fix/replace-real": ("act", ""),
    "/fix/bulk-act": ("act", ""),
    "/queue/look": ("act", ""), "/undo/run": ("act", ""), "/queue/remove-flagged": ("act", ""), "/undo/search-run": ("act", ""),
    "/leaving-soon/delete": ((), "Leaving Soon is a writer. Its page re-reads each title before a delete"),
    "/settings/rollback": (("verify",), ""), "/wizard": (("verify",), ""),
    "/settings/key": ((), "a key that tests OK re-runs every check a missing key stopped (after_key_ok)"),
    "/settings/remove": ((), "no finding is fixed by taking a key out"), "/settings/test": ((), "a test only reads"),
    "/settings/password": ((), "the page login"), "/settings/notify-test": ((), "a test message only"),
    "/settings/bundle": ((), "a download"), "/settings/viewer": ((), "the page login"),
    "/settings/home-look": ((), "the page login"),
    "/settings/notify-mute": ((), "it mutes a push. Nothing changed in an app"),
    "/settings/rollback-moves": ((), "rank moves: Changes says to plan again"),
    "/settings/webhook": ((), "it sets up incoming webhooks"),
    "/settings/import": ((), "it reads a file into a proposal"), "/settings/import/stage": ((), _STAGES_ONLY),
    "/status/hide-setup": ((), "it hides a banner"), "/login": ((), "the page login"), "/logout": ((), "the page login"),
    "/fix/ignore": ((), _HIDES), "/fix/ignore-bulk": ((), _HIDES), "/apps/recommendation": ((), _HIDES),
    "/jobs/run": ((), "it is a run itself"), "/api/stop-sweep": ((), "it stops the upgrade search"),
    PROBLEM_RECHECK_POST: ((), "a connection test only reads; the row clears at its job's next run"),
    LS_PREVIEW_POST: ((), "it only reads: Leaving Soon's run without --apply"),
    SWEEP_TRY_POST: ((), "it runs the upgrade search on the titles it names: that search looks at each one itself"),
    SEARCH_FIRST_POST: ((), "it orders the upgrade search; the config save runs the config check by itself"),
}
for _p in ("/changes/format-choice", "/changes/move", "/changes/score", "/changes/decision", "/changes/remove",
           "/changes/discard", "/changes/plan", "/changes/overlay", UNLIST_POST, "/changes/profile", "/changes/overlay-bulk",
           "/changes/template", "/changes/ack", "/changes/trash-format", "/changes/trash-sizes",
           "/changes/convert-tiers", "/changes/legacy", "/changes/custom-tier", "/changes/legacy-step",
           "/changes/rank-place", "/changes/rank-order"):
    RECHECK_POSTS[_p] = ((), _STAGES_ONLY)
RECHECK_FIX_JOBS = {a: n for n, areas in FIX_SOURCES.items() for a in areas}     # To fix area -> its check
RECHECK_FIX_JOBS["mislabeled-remux"] = "audit"     # the audit's mismatches report lists them (not an alerting area)
_FIX_BACK_AREA_RX = re.compile(r"^/fix(?:/review)?\?(?:.*&)?area=([a-z-]{1,40})(?:[&#].*)?\Z")


def fix_row_refs(ids, rows):
    """a slow To fix button's confirmed rows -> [{"scope": library, "row": the To fix row id}], each row the service's
    own report offers (rows: {id: {"library", "ok", ...}} or {id: (library, ...)}), for its "Fixed just now" line"""
    out = []
    for i in ids or ():
        r = (rows or {}).get(str(i or "")[:600])
        if isinstance(r, dict) and r.get("ok") is not False and r.get("library"):
            out.append({"scope": str(r["library"]), "row": str(i)})
        elif isinstance(r, tuple) and r and r[0]:
            out.append({"scope": str(r[0]), "row": str(i)})
    return out[:RECHECK_REFS_MAX]


def recheck_ok_job(n):
    """a job a re-check or a Run all may queue: a read-only check Run now allows (never a writer, never
    detect-deletions)"""
    return n in RUN_NOW and n in JOB_ARGS and n not in RECHECK_NOT_CHECKS


def recheck_jobs(kind, key, block=None, back=None):
    """the checks a page write or a save names (RECHECK_*), in order, each once. kind: "act" (a button's do),
    "section" (a Settings form), "page-write" (run_page_write's kind) or "post" (a path). back: a To fix button's
    back address adds the check behind its area"""
    table = {"act": RECHECK_ACTS, "section": RECHECK_SECTIONS, "page-write": RECHECK_PAGE_WRITES,
             "post": RECHECK_POSTS}.get(kind) or {}
    jobs = (table.get(key) or ((), ""))[0]
    if jobs == _BLOCK:
        jobs = RECHECK_BLOCKS.get(str(block or ""), ())
    jobs = list(jobs) if isinstance(jobs, tuple) else []
    m = _FIX_BACK_AREA_RX.match(str(back or "")) if kind == "act" else None
    if m and RECHECK_FIX_JOBS.get(m.group(1)) and jobs:
        jobs.append(RECHECK_FIX_JOBS[m.group(1)])
    return tuple(n for n in dict.fromkeys(jobs) if recheck_ok_job(n))


# the page's view of the recent fixes (Service.fix_state): {"state": "checking" | "after", "at", "ran", "job"} or
# None. A Service sets it; nothing is shown without one
RECHECK_STATE_FN = lambda job, scope=None, do=None, item=None, row=None: None      # noqa: E731


def recheck_state(job, scope=None, do=None, item=None, row=None):
    try:
        st = RECHECK_STATE_FN(job, scope, do, item, row) if row is not None else RECHECK_STATE_FN(job, scope, do, item)
    except Exception:                          # a page never fails over this line
        return None
    return st if isinstance(st, dict) and st.get("state") in ("checking", "after") else None


# 1.1.2 live review (core-2): a To fix section one job checks along with others names its own check first, so an
# Audio language row never says only "Broken file check" (import-check checks both)
RECHECK_AREA_WORDS = {"language": "the audio language check"}


def recheck_fix_line(st, area=None):
    """the line a row that was just fixed shows: checking (amber-free, neutral) or still found after the fix. area: the
    To fix section the row is in, for its own check's name (RECHECK_AREA_WORDS): "the audio language check (part of
    the Broken file check)" """
    if not st:
        return ""
    job = job_label(st.get("job"))[0]
    own = RECHECK_AREA_WORDS.get(str(area or ""))
    name = _e(f"{own}, part of the {job}" if own else job)
    if st["state"] == "checking":
        return (f"<div class=fixnow><span class='pill p-run'>Fixed just now</span> <span class=mut>checking again "
                f"({name}, within a few minutes)…</span></div>")
    d = local_dt(st.get("ran"))
    # live review core-14: one short line on the row ("Still found after the fix · rechecked 05:15"); which check
    # ran again, and when, is its hover title (it took three lines at 1024 px)
    tip = (f"{name}, ran again at {d:%H:%M}" if own and d else f"{name}, ran again" if own else
           f"{name} ran again" + (f" at {d:%H:%M}" if d else "")) + " and found it again."
    return (f"<div class='fixnow warn' title='{tip[:1].upper() + tip[1:]}'>Still found after the fix"
            + (f" <span class=nw>· rechecked {d:%H:%M}</span>" if d else "") + "</div>")


# Run all (Tasks, Settings → Schedule's folds, To fix, Status): read-only checks only, no confirm page (nothing here
# changes anything). The page sends one of these names to /jobs/run; the service works out the jobs itself
RUN_ALL_OLD = "run-all-old"              # every check whose result is out of date (an update, an Apply, a fix)
RUN_ALL_RX = re.compile(r"^(?:run-all-old|run-all-update|run-all-checks|run-all-fix|run-all-fold-\d)\Z")
RUN_ALL_BACKS = frozenset({"/settings?tab=schedule", "/system/tasks", "/", "/fix"})


def run_all_form(kind, label, back, n, cls="small"):
    """a Run all button: a POST to /jobs/run with its kind (the service picks the jobs), or nothing when n is 0"""
    if not n:
        return ""
    return post_form("/jobs/run", {"job": kind, "back": back}, f"{label} ({n})", cls)


def run_all_row(ra, back="/system/tasks"):
    """Tasks' Run all buttons: the checks out of date, and every read-only check that is on (with a rough time from
    their last runs). Nothing here changes anything, so no confirm page"""
    if not isinstance(ra, dict) or not (ra.get("old") or ra.get("checks") or ra.get("new")):
        return ""
    olds = [x for x in (ra.get("old_jobs") or []) if isinstance(x, (list, tuple)) and len(x) == 2]
    new = [n for n in (ra.get("new") or []) if isinstance(n, str)]
    if new:          # after an update: the same button, set of jobs and words as Status' update bar
        old = run_all_form(RUN_ALL_UPDATE, UPDATE_RUN_LABEL, back, len(set(new) | {n for n, _ in olds}), "small pri")
    else:
        old = run_all_form(RUN_ALL_OLD, "Run all out of date", back, _int(ra.get("old")), "small pri")
    allc = run_all_form(RUN_ALL_CHECKS, "Run all checks", back, _int(ra.get("checks")))
    mins = _int(ra.get("minutes"))
    return (f"<section class=runall id=run-all><h2>Run checks now</h2><div class=btnrow>{old} {allc}</div>"
            + update_jobs_html(new, olds)
            # live review 2026-12-21 (system-10): one line of small print, not four (the job list is what the page
            # is for)
            # live re-check system-10: the small print is one paragraph, the estimate in a few words
            + (f"<p class=mut>Run all checks runs the {plural(_int(ra.get('checks')), 'job')} that are on "
               "and only read, one after another"
               + (f" (about {plural(mins, 'minute')})" if mins else "")
               + ". The jobs that change things never run from here."
               # review 8 (3): a job on that only reads but checks nothing (Posters) is in Tasks' jobs on, not here
               + (lambda nc: f" Not in it: {_e(', '.join(job_label(n)[0] for n in nc))} ("
                  + ("it checks nothing)." if len(nc) == 1 else "they check nothing).")
                  if nc else "")([n for n in (ra.get("not_checks") or []) if isinstance(n, str)])
               + "</p>" if _int(ra.get("checks")) else "")
            + ("" if _int(ra.get("checks")) else "<p class=mut>The jobs that change things never run from here.</p>")
            + "</section>")


BATCH_KIND_WORDS = {RUN_ALL_OLD: "Run all out of date", RUN_ALL_CHECKS: "Run all checks",
                    RUN_ALL_FIX: "Check all again", RUN_ALL_UPDATE: "Run new and out of date checks"}


def left_words(secs, known=True):
    """a rough time left: "under a minute", "about 3 minutes"; "no estimate yet" when a job has never run"""
    if not known:
        return "no estimate yet"
    m = int(round(float(secs or 0) / 60))
    return "under a minute" if m < 1 else f"about {plural(m, 'minute')}"


BATCH_PILLS = {"waiting": "<span class='pill p-mut'>waiting</span>", "running": "<span class='pill p-run'>running</span>",
               "done": "<span class='pill p-ok'>done</span>", "failed": "<span class='pill p-bad'>failed</span>",
               "findings": "<span class='pill p-warn'>findings</span>",
               "needs setup": "<span class='pill p-find'>needs setup</span>",
               "not run": "<span class='pill p-mut'>not run</span>"}
# a finished check's job_pill kind -> its state in the queue panel; every other kind is "done"
BATCH_STATE_OF = {"failed": "failed", "findings": "findings", "old": "findings", "setup": "needs setup",
                  "fixed": "needs setup"}


def run_batch_head(rb):
    """the last Run all in one line, and when it started: "2 checks still to run, about 8 minutes left." """
    w = run_batch_words(rb)
    if not w:
        return ""
    return f"<p class=rbhead><b>Last Run all:</b> {_e(w[0])}</p><p class=mut>{_e(w[1])}</p>"


def run_batch_words(rb):
    """run_batch_head's two lines as text: ("2 checks still to run, about 8 minutes left.", "Started by … at 14:03.
    Read-only checks only, one after another."), or None when there is no batch"""
    if not isinstance(rb, dict) or not rb.get("jobs"):
        return None
    kinds = " and ".join(BATCH_KIND_WORDS.get(k, "Run all") for k in rb.get("kinds") or [])
    pend = _int(rb.get("pending"))
    at = local_dt(rb.get("at"))
    # (1.0.9 review, H5) no estimate yet: no "left" after it, as _batch_time says it
    head = (f"{plural(pend, 'check')} still to run, {left_words(rb.get('left'), not rb.get('unknown'))}"
            + ("" if rb.get("unknown") else " left") if pend else "All finished")
    return (f"{head}.", f"Started by {kinds}" + (f" at {at:%H:%M}" if at else "") + ". Only jobs that only read"
            + (", one after another" if len(rb.get("jobs") or []) > 1 else "") + ".")


def _batch_time(r):
    stt = str(r.get("state"))
    if stt in ("waiting", "running"):
        return left_words(r.get("left"), r.get("known")) + (" left" if r.get("known") else "")
    if r.get("took") not in (None, ""):
        return "took " + fmt_secs(r.get("took"))
    return ""


def run_batch_html(rb, back="/system/tasks"):
    """the last Run all on its own (kept for callers that show no queue): its line and each check, in order, with its
    state and a rough time left from its last run"""
    if not isinstance(rb, dict) or not rb.get("jobs"):
        return ""
    return run_queue_html([], rb, back, section=False)


def run_queue_rows(live, rb):
    """Tasks' Running and queued rows as data, in order (run_queue_html draws them; the page script redraws them from
    pulse, pulse_view): [{"pos" its place ("" running or done), "job", "label", "chip" (from Run all, shown while
    something runs or waits), "state" (a BATCH_PILLS key), "src" what started it, "time" words, "log" (a failed check's
    log link), "since" HH:MM, "started" (epoch seconds) and "age" (seconds so far, by the server's clock) for the
    running one, so a page can count up from when the pulse came without reading its own clock against the server's}]"""
    rb = rb if isinstance(rb, dict) and rb.get("jobs") else None
    batch = {str(r.get("job")): r for r in (rb or {}).get("jobs") or []}
    live = live if isinstance(live, list) else []
    rows, shown = [], set()
    for r in live:
        n, stt = str(r.get("job")), str(r.get("state"))
        shown.add(n)
        at = local_dt(r.get("started"))
        el = r.get("elapsed")
        b = batch.get(n)
        run = stt == "running"
        if run and at and el is not None:
            t = f"since {at:%H:%M}, {fmt_secs(el)} so far"
        else:
            t = _batch_time(b) if b else ""
        try:
            started = int(at.timestamp()) if run and at else None
        except (OverflowError, OSError, ValueError):
            started = None
        try:
            age = max(0, int(el)) if run and el is not None else None
        except (TypeError, ValueError, OverflowError):
            age = None
        rows.append({"pos": "" if run else str(r.get("pos") if r.get("pos") is not None else ""), "job": n,
                     "label": job_label(n)[0], "chip": bool(b), "state": "running" if run else "waiting",
                     "src": str(r.get("src") or ""), "time": t, "log": False,
                     "since": f"{at:%H:%M}" if run and at else None, "started": started, "age": age})
    for n, b in batch.items():                   # the Run all's checks that are not running or waiting any more
        if n in shown:
            continue
        stt = str(b.get("state"))
        rows.append({"pos": "", "job": n, "label": job_label(n)[0], "chip": bool(live), "state": stt, "src": "",
                     "time": _batch_time(b), "log": stt == "failed", "since": None, "started": None, "age": None})
    return rows


def run_queue_html(live, rb, back="/system/tasks", section=True):
    """Tasks' Running and queued section, always shown: every job running or waiting now (what queued it, its place,
    and how long so far or a rough time left), each one the last Run all queued marked "from Run all", then that Run
    all's finished checks. A job is listed once. With script on, the page redraws it from pulse (run_queue_rows);
    with script off, a reload or Refresh updates it"""
    rb = rb if isinstance(rb, dict) and rb.get("jobs") else None
    # the chip tells a Run all's checks from other queued jobs: needed only while something runs or waits
    chip = " <span class='pill p-mut rbchip'>from Run all</span>"
    rows = []
    for r in run_queue_rows(live, rb):
        n, stt = r["job"], r["state"]
        extra = f" <a href='/system/logs?job={_e(n)}'>log</a>" if r["log"] else ""
        rows.append((_e(r["pos"]), f"<a href='#job-{_e(n)}'>{_e(r['label'])}</a>{chip if r['chip'] else ''}",
                     BATCH_PILLS.get(stt, _e(stt)) + extra, _e(r["src"]), _e(r["time"])))
    has_t = any(r[4] for r in rows)
    has_src = any(r[3] for r in rows)
    has_p = any(r[0] for r in rows)
    if rows:
        head = (("<tr><th class=num>place</th>" if has_p else "<tr>") + "<th>job</th><th>state</th>"
                + ("<th>started by</th>" if has_src else "") + ("<th>time</th>" if has_t else "") + "</tr>")
        body = "<table class=rq>" + head + "".join(
            "<tr>" + (f"<td class=num>{p}</td>" if has_p else "") + f"<td>{j}</td><td>{s_}</td>"
            + (f"<td class='mut nw'>{src}</td>" if has_src else "")
            + (f"<td class='mut nw'>{t}</td>" if has_t else "") + "</tr>" for p, j, s_, src, t in rows) + "</table>"
    else:
        body = "<p class=mut>Nothing running or queued.</p>"
    if not section:
        return run_batch_head(rb) + body
    head = run_batch_head(rb)
    if not rows and not head:
        # live review 2026-12-21 (system-10): empty, it is one short line (its heading, the words and Refresh); the
        # page script still finds its heading and last line to draw a queue into
        return (f"<section class='runqueue rqe' id=run-queue><h2>Running and queued</h2>{body}"
                f"<p class=mut><a href='{_e(back)}#run-queue'>Refresh</a></p></section>")
    return (f"<section class=runqueue id=run-queue><h2>Running and queued</h2>{head}{body}"
            "<p class=mut>Every job running or waiting now, whatever started it: its schedule, Run now, a Run all button "
            "or a re-check. <a href='" + _e(back) + "#run-queue'>Refresh</a></p></section>")


def fix_check_all_html():
    """To fix's Check all again: the checks behind its sections that are on, queued at once (each section's own
    Check again, together); nothing when none can run now"""
    n = 0
    for job in FIX_SOURCES:
        try:
            j = JOB_INFO_FN(job) or {}
        except Exception:
            j = {}
        n += bool(recheck_ok_job(job) and j.get("run_now") and not j.get("queued") and not j.get("running"))
    btn = run_all_form(RUN_ALL_FIX, "Check all again", "/fix", n)
    return f"<div class='fxall btnrow'>{btn} <span class=mut>re-runs the checks behind these lists</span></div>" \
        if btn else ""


def run_all_words(queued, skipped):
    """a Run all's result line: each job it queued by name, and the ones it left (already queued, running, or started
    from the page in the last two minutes)"""
    names = lambda ns: ", ".join(job_label(n)[0] for n in ns)                  # noqa: E731
    left = (f" Left out, already queued, running or started in the last {plural(RUN_NOW_EVERY // 60, 'minute')}: "
            f"{names(skipped)}." if skipped else "")
    if not queued:
        return "Nothing new to run." + left if skipped else "Nothing to run: no check here is on and out of date."
    if len(queued) == 1:
        return f"Queued 1 check: {names(queued)}. It starts within a minute; Tasks shows it." + left
    return (f"Queued {plural(len(queued), 'check')}: {names(queued)}. They run one after another, starting within a "
            "minute; Tasks shows each one." + left)


UPDATE_RUN_LABEL = "Run new and out of date checks"
UPDATE_LINES_OPEN = 5                 # more checks than this are folded in Status' update note
AFTER_UPDATE_RERUN_TITLE = "Checks to run again"


def update_job_lines(new, olds):
    """the new and out of date read-only checks, one per line, in the same words on Status and Tasks"""
    lines = [f"<li><b>{_e(job_label(n)[0])}</b> <span class=mut>new: it has not run yet</span></li>" for n in new]
    lines += [f"<li><b>{_e(job_label(n)[0])}</b> <span class=mut>out of date: {_e(OOD_WORDS.get(r, r))}</span></li>"
              for n, r in olds if n not in new]
    return f"<ul class='oodlist'>{''.join(lines)}</ul>" if lines else ""


def update_jobs_html(new, olds):
    """update_job_lines as Status and Tasks show it: more than UPDATE_LINES_OPEN checks are one closed fold (1.1.3,
    STATUS-6: 23 names stood above Tasks' first row). A reason they all share is said once, on the fold's line"""
    lines = update_job_lines(new, olds)
    total = len(set(new) | {n for n, _ in olds})
    if total <= UPDATE_LINES_OPEN or not lines:
        return lines
    why = {r for n, r in olds if n not in new}
    if new or len(why) != 1:
        return f"<details><summary>The {total} checks</summary>{lines}</details>"
    r = why.pop()
    names = "".join(f"<li><b>{_e(job_label(n)[0])}</b></li>" for n, _ in olds)
    return (f"<details><summary>The {total} checks <span class=mut>out of date: {_e(OOD_WORDS.get(r, r))}</span>"
            f"</summary><ul class='oodlist'>{names}</ul></details>")


def update_when_words(total, due):
    """when the listed checks run without a press (1.1.3, STATUS-1): "by themselves" only for the ones the service has
    queued to run in the next minutes (due); the others at their next time on Tasks"""
    if due >= total:
        return "It runs again by itself." if total == 1 else "They run again by themselves, a minute apart."
    if due:
        return (f"{due} of the {total} {'runs' if due == 1 else 'run'} again by {'itself' if due == 1 else 'themselves'} "
                "in the next minutes, " + ("the other at its" if total - due == 1 else "the others at their")
                + " next time on Tasks.")
    return f"{'It runs' if total == 1 else 'Each one runs'} at its next time on Tasks."


def update_fold_words(total, due, plan):
    """1.2.10 (backlog 115): the closed notice's line: how many checks run again, by themselves only when every one of
    them is queued (due), and the plan that comes by itself"""
    if not total:
        return "A plan runs by itself soon. Nothing to press here."
    when = (("runs again by itself" if total == 1 else "run again by themselves") if due >= total else
            ("runs again at its" if total == 1 else "run again at their") + " next time on Tasks" if not due else
            "run again, some at their next time on Tasks")
    return f"{plural(total, 'check')} {when}{', then a plan' if plan else ''}. Nothing to press here."


UPDATE_LINE_MAX = 2                   # this many checks to run again are a plain line each, not a card


def update_lines_html(new, olds, due, jobs, now, back="/"):
    """1.1.3 (OPS-10): one or two checks to run again: a quiet line each, with when it runs by itself and Run it now"""
    out = []
    for n, why in [(n, None) for n in new] + [(n, r) for n, r in olds if n not in new]:
        j = (jobs or {}).get(n) if isinstance((jobs or {}).get(n), dict) else {}
        d = local_dt(j.get("next"))
        when = ("It is running now." if j.get("running") else "It runs in a moment." if j.get("queued") else
                "It runs again by itself in the next minutes." if n in due else
                f"It runs {short_when(d, local_dt(now or time.time()))}." if d else "")
        said = "is new and has not run yet" if why is None else f"is out of date: {OOD_WORDS.get(why, why)}"
        # LOOK-2: a div: a browser ends a <p> where its form starts, and the button fell onto a line of its own
        out.append(f"<div class='mut afterline'><span><b>{_e(job_label(n)[0])}</b> {_e(said)}. {_e(when)}</span>"
                   + run_now_cell(n, j, back, "Run it now", "small") + "</div>")
    return f"<div id=after-update>{''.join(out)}</div>"


def after_update_html(au, back="/", planned=False, main=True, jobs=None, now=None, quiet=False, reader=False):
    """Status' notice after an update (Service.after_update): what to do, until the next Apply passes; and the
    Run all out of date button beside it. Review 6 (F2 2): titled by its cause. "Updated to <version>" only while the
    update is a cause (its plan line, or a check from before the update), else "Checks to run again" (after an Apply
    or a settings change, the checks that only read are out of date: the notice still shows, its button reruns them).
    1.1.3 (B1): planned: Status' Plan and apply step says the update's plan already, so its line is left out. main:
    nothing above holds the page's green button, so the first step here does. quiet: nothing was ever applied (1.2.3, FIRST-5): checks that never ran run by
    themselves, so they are one closed line, never an amber card. 1.2.10: so is every notice with nothing to press (checks
    to run again, a plan that comes by itself): the amber card is for a plan or an Apply that waits. reader: a visitor who can only look (1.2.4) gets no
    steps and no words about a button that isn't there"""
    if not au:
        return ""
    new = [n for n in (au.get("new") or []) if isinstance(n, str)]
    olds = [x for x in (au.get("old_jobs") or []) if isinstance(x, (list, tuple)) and len(x) == 2]
    updated = bool(au.get("plan")) or any(r == "update" for _, r in olds) or (bool(au.get("old")) and not olds)
    title = f"Updated to {_e(au.get('version'))}" if updated else AFTER_UPDATE_RERUN_TITLE
    out = [f"<h3>{title}</h3>"]
    plan = bool(au.get("plan")) and not planned
    if jobs is not None and not plan and 0 < len(set(new) | {n for n, _ in olds}) <= UPDATE_LINE_MAX:
        return update_lines_html(new, olds, au.get("due") or [], jobs, now, back)
    quiet = quiet and bool(new) and not olds and not updated
    if reader:
        said = (["The owner still has to plan and apply its changes."] if plan else []) + \
            (["The checks run again by themselves."] if au.get("old") or new else [])
        return f"<section class=info id=after-update>{out[0]}<p>{' '.join(said)}</p></section>" if said else ""
    closed = not plan or (bool(au.get("coming")) and not _int(au.get("planned")))    # nothing here waits for a press
    main, total = main and not closed, 0
    if plan and _int(au.get("planned")):
        out.append(f"<p>The plan made since this update holds {plural(_int(au['planned']), 'change')}"
                   + (", with the ones you staged" if au.get("staged") else "") + ". Read the plan, then Apply. "
                   f"<a class='{'btn pri nw' if main else 'nw'}' href='/changes'>Changes to apply →</a></p>")
    elif plan and au.get("coming"):
        out.append(f"<p>A plan runs by itself {'after these checks' if au.get('old') or new else 'soon'}. It only reads. "
                   "Nothing to press yet.</p>")
    elif plan:
        out.append("<p>Run plan and Apply so the updated formats reach Radarr and Sonarr. "
                   f"<a class='{'btn pri nw' if main else 'nw'}' href='/changes'>Changes to apply →</a></p>")
    if au.get("old") or new:
        total = len(set(new) | {n for n, _ in olds}) if olds else len(new) + _int(au.get("old"))
        btn = run_all_form(RUN_ALL_UPDATE, UPDATE_RUN_LABEL, back, total, "small")
        lines = update_jobs_html(new, olds)
        out.append("<p class=mut>These checks only read.</p><p class=mut>Each one is new or out of date"
                   + (": its line says why" if lines else "") + ".</p><p class=mut>"
                   + update_when_words(total, len(au.get("due") or [])) + " Or now"
                   + (", one after another" if total > 1 else "") + f":</p>{lines}<div class=btnrow>{btn}</div>")
    acts = acts_differently_html(au.get("version")) if updated else ""
    if acts:                                    # 1.3.0 (U3-6): in the closed line as it is, in the amber card folded
        out.append(acts if closed else f"<details class=hmore><summary>What acts differently</summary>{acts}</details>")
    wr = [n for n in (au.get("writers") or []) if isinstance(n, str)]
    if wr:
        # review 6 (F2 2): never a to-do. These run on their own schedule, the button leaves them out
        out.append("<p class=mut>Not run by this button, because they change things: "
                   + ", ".join(f"<a href='{schedule_href(n)}'>{_e(job_label(n)[0])}</a>" for n in wr) + ".</p>"
                   "<p class=mut>They run on their own schedule. Nothing here needs you to run them.</p>")
    if closed and len(out) > 1:
        head = (f"<b>{plural(len(new), 'check')}</b> <span class=mut>run by themselves. Nothing to press.</span>" if quiet else
                f"<b>{title}</b> <span class=mut>{update_fold_words(total, len(au.get('due') or []), plan)}</span>")
        return f"<details class='sc oldfold' id=after-update><summary>{head}</summary>{''.join(out[1:])}</details>"
    return f"<section class='warn afterup' id=after-update>{''.join(out)}</section>" if len(out) > 1 else ""


