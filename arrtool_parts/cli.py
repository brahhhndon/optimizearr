# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# commands only the page runs (docs/commands.md lists the same ones): --help shows them apart, after the others
PAGE_ONLY_COMMANDS = ("title-info", "wanted", "discover", "detect-apps", "profile-usage", "posters", "lookup-worker", "test-key",
                      "test-client", "act", "ls-delete")


def cli_parser():
    """arrtool's whole command line (main parses with it; the lookup worker never does: it builds its few read
    commands' arguments itself, LOOKUP_WORKER_CMDS)"""
    class Parser(argparse.ArgumentParser):        # add_subparsers makes each command's parser of this class too
        def error(self, message):
            """1.3.0 (U9-7): "apply --only radarr PLAN" took PLAN for a second library and only said planfile is missing"""
            word = {"planfile": "plan file", "journal": "journal"}.get(message.rpartition(" are required: ")[2])
            super().error(message + (f". Put the {word} first, before --only and --exclude: they take every name after them"
                                     if word else ""))
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--data")
    ap.add_argument("--overlay")
    ap.add_argument("--rank-moves", dest="rank_moves",
                    help="the owner's rank moves (default: rank-moves.json beside the config)")
    ap.add_argument("--secrets", metavar="FILE",
                    help="the page's saved keys (default: secrets.json beside the config); only read, never copied")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def p(name, **kw):
        sp = sub.add_parser(name, **kw)
        sp.add_argument("--only", nargs="+", metavar="NAME", help="work on just these libraries (spaces or commas between them)")
        sp.add_argument("--exclude", nargs="+", metavar="NAME",
                        help="leave these libraries out (the opposite of --only)")
        sp.add_argument("--app", choices=("radarr", "sonarr"), help="only the Radarr or only the Sonarr libraries")
        return sp
    sp = p("doctor", help="checks connections, versions, the safety rules and the config (only reads)")
    sp.add_argument("--fleet", action="store_true",
                                     help="read every Radarr and Sonarr, Lidarr and Prowlarr: health, settings, sync, file loss")
    sp.add_argument("--config-review", action="store_true",
                    help="list every finding of the config review (your config against this version), with why and "
                         "where to change it; plain doctor says the counts and the problems")
    p("fleet", help="only reads: every Radarr, Sonarr, Lidarr and Prowlarr: health, settings, sync, file loss (doctor --fleet)")
    sp = p("plan", help="only reads: every change the config would make in Radarr and Sonarr, written to a plan file for apply")
    sp.add_argument("--unlisted", action="append", metavar="LIB=ID,ID", help=argparse.SUPPRESS)     # the page's own (unlisted_ids)
    sp = p("apply", help="writes a plan file's changes to Radarr and Sonarr, after a backup, and reads them back",
           description="Write a plan file (made by plan) to Radarr and Sonarr, then read it back. Read the plan first.")
    sp.add_argument("planfile", help="the plan file that plan printed")
    sp.add_argument("--confirm-deletes", action="store_true",
                    help="needed when the plan deletes a format that still has a non-zero score somewhere")
    sp.add_argument("--confirm-demotions", action="store_true",
                    help="needed when the plan demotes files on disk into upgrade targets (its FILES DEMOTED block), "
                         "or when that check couldn't run (no audit yet)")
    p("verify", help="only reads: the config check: test releases score as the config expects, and a new plan is empty",
      description="Check that test releases score as the config expects. It only reads; the upgrade search runs only after it passes.")
    p("drift", help="only reads: what was edited in Radarr or Sonarr since the last apply")
    sp = p("audit", help="only reads: how the files on disk score today, and which are scored wrong")
    sp.add_argument("--merge", action="store_true",
                    help="with --only, --exclude or --app: keep the last audit's results for the libraries this run "
                         "leaves out (the page's audit after an Apply reads only the libraries it changed)")
    sp = p("groups-report", help="only reads: grabbed release groups that no rank knows")
    sp.add_argument("--days", type=float, default=30)
    sp = p("scorecard", help="indexer and release-group scorecard from Radarr and Sonarr's history (only reads)")
    sp.add_argument("--days", type=float, default=30); sp.add_argument("--no-prowlarr", action="store_true")
    sp = p("explain", help="only reads: what each library's own parser and the formats make of a release name")
    sp.add_argument("--title", action="append"); sp.add_argument("--json", action="store_true")
    sp.add_argument("--titles-file"); sp.add_argument("--offline", action="store_true",
                                                      help="this tool's formats only; no Radarr/Sonarr call")
    sp.add_argument("--fixtures", action="store_true", help="print tests/fixtures.json entries for the titles")
    sp = p("undo-search-run", help="one upgrade-search run's downloads still in the queue: lists them, or removes them with --apply --understood",
           description="Undo this search run…: the downloads one upgrade-search run started "
           "that are still in Radarr/Sonarr's queue (a dry run), and with --apply --understood their removal")
    sp.add_argument("--journal", required=True, help="the run's journal name, sweep-YYYYmmdd-HHMMSS.jsonl (never a path)")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="the confirm page's tick box")
    sp.add_argument("--only-ids", metavar="IDS", default=None,
                    help="with --apply: the downloads the confirm listed (library|download id|files or queue, comma "
                         f"separated, at most {SEARCH_UNDO_MAX})")
    sp.add_argument("--max", type=int, default=None, help="with --only-ids: the number of ids the confirm listed")
    sp = p("queue-clean", help="stuck, fake and failed downloads in the queue: lists them, or removes them with --apply")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--preview", action="store_true",
                    help="the run without --apply, it only reads and saves nothing (strikes, report): one JSON line of "
                         "the downloads a run would remove now (the page's bulk confirm)")
    sp.add_argument("--look", action="store_true",
                    help="read every queue once and save the report alone: removes nothing and gives no strike")
    sp.add_argument("--only-ids", metavar="IDS", default=None,
                    help="with --apply, --understood and --max: remove only these downloads (library|download id|"
                         "category|files, queue or move|none, block or search, comma separated, at most 25), each only if a "
                         "fresh run still flags it for that reason and its removal would do just that (the page's Remove the N flagged downloads…)")
    sp.add_argument("--max", type=int, default=None, help="with --only-ids: the number of ids the confirm listed")
    sp.add_argument("--understood", action="store_true", help="with --only-ids: the confirm page's tick box")
    sp.add_argument("--hold-not-upgrade", metavar="REASON", default="",
                    help="report 'not an upgrade' downloads but remove none of them (the service passes this while "
                         "the last drift didn't end clean)")
    sp.add_argument("--not-upgrade-libs", metavar="LIB=RESULT,...", default=None,
                    help="with --hold-not-upgrade: the last drift's result per library (clean, edits, update, down, key). "
                         "A library drift checked clean isn't held; each other one listed is held with its own "
                         "reason; every library not listed keeps the REASON hold")
    sp = p("qbit-tag", help="tag each torrent with its tracker's host in qBittorrent, at most "
                            "qbit_writes.max_per_confirm a run (prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("mover-pause", help="stop seeding torrents on the cache before the Unraid mover and start them again after "
                               "(qbit_writes.mover_pause; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("qbit-signals", help="tag dead, not-hardlinked and tracker-error torrents in qBittorrent (tags only; "
                                "qbit_writes.signals; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("indexer-retest", help="ask a library whose indexers hold up the upgrade search to test them again, when Prowlarr "
                                  "and the Cloudflare cache are ready (prints what it would do without --apply, "
                                  "which is refused while its switches are off)")
    sp.add_argument("--apply", action="store_true")
    sp = p("early-fakes", help="find fake episodes, in the queue and just imported, by their size and air date (reads only; the "
                               "flags are the service's)")
    sp.add_argument("--apply", action="store_true", help="remove a proven imported one (refused while "
                                                         "queue_clean.remove_imported_fakes is off)")
    sp.add_argument("--apply-queue", action="store_true", dest="apply_queue",
                    help="remove a proven one from the queue, as queue-clean --apply does")
    sp.add_argument("--search", action="store_true", help="search for a removed episode once it has aired")
    sp = p("space-pause", help="stop downloading torrents while free space is below a floor and start them again "
                               "above it (qbit_writes.space_pause; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("qbit-category", help="move finished torrents to the category an owner's rule names "
                                 "(qbit_writes.category_moves; prints what it would do without --apply)")
    sp.add_argument("--apply", action="store_true")
    sp = p("upgrade-report", help="only reads: what was upgraded, what got worse, and titles that go back and forth")
    sp.add_argument("--days", type=float, default=30)
    sp.add_argument("--loop-min", type=int, default=3)
    sp = p("import-check", help="only reads: recent imports whose file is not what the release said")
    sp.add_argument("--days", type=float, default=0)
    p("group-audit", help="only reads: files whose stored release group is not the one in their name")
    p("hdr-audit", help="only reads: files whose HDR or resolution does not fit their name or library")
    p("dict-watch", help="only reads: your group lists next to Dictionarry's")
    p("trash-watch", help="only reads: your group lists next to TRaSH's")
    sp = p("import", help="only reads: another tool's settings file -> the matching Optimizearr settings")
    sp.add_argument("--from", dest="source", required=True, choices=IMPORT_SOURCES)
    sp.add_argument("file", help="the file, or - for stdin"); sp.add_argument("--json", action="store_true")
    for k in ("--radarr-library", "--sonarr-library", "--movies-section", "--tv-section"):
        sp.add_argument(k)
    p("profile-templates", help="only reads: fetch TRaSH's and Dictionarry's quality-profile templates for the "
                                "Templates page")
    p("blocklist-report", help="only reads: the blocklist of Radarr and Sonarr, by reason")
    p("removal-regret", help="only reads: downloads queue cleaning removed that you may have wanted")
    p("torrent-audit", help="only reads: orphaned, unregistered, cross-seeded and done-seeding torrents")
    p("storage-audit", help="only reads: duplicates across libraries, space by codec and variant; with a storage "
                            "block, untracked and not-hardlinked files and the recycle bins")
    p("search-report", help="only reads: what the upgrade search looks for, what it skips and gave up on, and why")
    p("cross-seed-trigger", help="only reads: the torrent imports the upgrade search caused that cross-seed would be "
                                 "asked to search (the sweep sends them when cross_seed.trigger_after_upgrade is on)")
    p("integrity-scan", help="only reads: ffprobe each library file once (integrity_scan.files_per_run a run) and list "
                             "the ones that fail to decode")
    sp = p("sub-audit", help="only reads: files in a language you don't speak with no subtitle you do; Bazarr health")
    sp.add_argument("--show", type=int, default=40)
    sp = p("requests-audit", help="only reads: why each open Seerr (Overseerr/Jellyseerr) request isn't in Plex yet")
    sp.add_argument("--days", type=float, default=0)
    sp = p("usenet-audit", help="only reads: SABnzbd paused, failing, stuck in post-processing or not imported")
    sp.add_argument("--days", type=float, default=0)
    sp = p("act", help="one of the page's safe commands (SAFE_ACTIONS): search, refresh, releases, grab, subs, "
                       "sab-resume, episode-search, queue-grab, unblock, rename, plex-refresh, nzbget-resume, snooze, ...")
    sp.add_argument("--do", required=True, choices=SAFE_ACTIONS); sp.add_argument("--instance")
    sp.add_argument("--item", type=int); sp.add_argument("--season", type=int); sp.add_argument("--title")
    sp.add_argument("--guid"); sp.add_argument("--indexer", type=int); sp.add_argument("--release")
    sp.add_argument("--guid-stdin", action="store_true", help="read --guid from stdin (the page: out of the argv)")
    sp.add_argument("--queue", type=int); sp.add_argument("--blocklist", action="store_true")
    sp.add_argument("--keep-torrent", action="store_true", dest="keep_torrent",
                    help="queue-remove: the torrent stays in the client with its files whatever a fresh check says (its "
                         "confirm page said it stays)")
    sp.add_argument("--keep-files", dest="keep_files", metavar="HASHES",
                    help="qbit-remove-*-files: the torrents whose files stay whatever a fresh check says (the first 12 "
                         "characters of each hash; the confirm page said they stay). Needed without --preview. First d "
                         "(the others are deleted) or q (they go to the quarantine: refused when they wouldn't any more)")
    sp.add_argument("--subs", metavar="IDS", help="quarantine: the subtitles that go along with their videos, as the confirm "
                                                  "page listed them (s, then 10 characters each); any other stays")
    sp.add_argument("--file", type=int); sp.add_argument("--after", choices=("search", "unmonitor"))
    sp.add_argument("--fname", help="delete-file: the file's name as the button's row had it. Another file under that number "
                                    "now: refused")
    sp.add_argument("--episode", type=int); sp.add_argument("--blk", type=int); sp.add_argument("--files")
    sp.add_argument("--rk"); sp.add_argument("--section"); sp.add_argument("--days", choices=SNOOZE_DAYS)
    sp.add_argument("--key"); sp.add_argument("--preview", action="store_true",
                                              help="only reads: what unblock, rename, plex-fix-date or ms-fix-date "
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
                                                              "replace-corrupt, remove-fake, lidarr-edition, sweep-allow: you "
                                                              "ticked the danger confirm's box; with --bulk: "
                                                              "you ticked the bulk confirm's I checked the list")
    sp = p("watch-audit", help="only reads: Keep/Efficient and 4K suggestions from Tautulli watch history")
    sp.add_argument("--show", type=int, default=25)
    p("arr-settings", help="only reads: snapshot each app's settings (download clients, indexers, lists, "
      "connections, root folders, path mappings, host; no secret kept) and list what changed since the last run")
    p("hygiene-audit", help="only reads: tags nothing uses, and per import list what it added and how much of it was "
                            "watched, went to Leaving Soon or is gone")
    p("lidarr-report", help="only reads: each Lidarr's quality profiles, size limits, Wanted totals and artists per "
                            "profile")
    sp = p("why-not", help="only reads: why the sweep hasn't upgraded or fetched one movie or series")
    sp.add_argument("--title", required=True, help="the movie or series name, optionally 'Title (2011)'")
    sp.add_argument("--season", type=int); sp.add_argument("--json", action="store_true")
    sp = p("title-info", help="only reads: one movie or series (profile, files, MediaInfo, history) for the page's "
                              "/title, as one JSON line")
    sp.add_argument("--instance", required=True); sp.add_argument("--item", type=int, required=True)
    sp.add_argument("--why-not", action="store_true", help="also why-not for exactly this title")
    sp = p("wanted", help="only reads: one library's missing and cutoff-unmet lists (one page), 14-day calendar and "
                          "Radarr collection gaps, as one JSON line")
    sp.add_argument("--instance"); sp.add_argument("--page", type=int, default=1)
    sp.add_argument("--no-collections", action="store_true")
    sp.add_argument("--all", action="store_true", help="page 1 of several libraries in one run (every Radarr/Sonarr, "
                                                       "or --libs)")
    sp.add_argument("--libs", help="with --all: the libraries to read, comma-separated")
    sp.add_argument("--whole", choices=("missing", "cutoff"), help="with --instance: every row of this one list")
    sp.add_argument("--sort", choices=WANTED_SORTS, default="newest",
                    help="missing and cutoff-unmet order: newest first (default), oldest first, or title A-Z")
    sp = p("discover", help="only reads: every app the local or SSH discovery finds (app, version, address, "
                            "answering), one JSON line; never a key")
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    sp = p("detect-apps", help="only reads: download clients, media servers and helpers on the connection's host "
                               "(folder names, an unauthenticated GET on their usual ports), one JSON line; never a key")
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    sp = p("profile-usage", help="only reads: the named libraries' quality profiles and how many titles use each, one "
                                 "JSON line (the setup wizard); never a key")
    sp.add_argument("--names", required=True, help="library names, comma separated (configured or discovered)")
    sp.add_argument("--url", action="append", metavar="NAME=URL", help=WIZARD_URL_HELP)
    sp.add_argument("--host", help=WIZARD_HOST_HELP)
    sp = p("setup-preview", help="only reads: per Managed library of the config, its files by rank and those whose name "
                                 "costs them score (the setup wizard's Review step)")
    sp.add_argument("--out", required=True, metavar="FILE", help="write the answer as JSON to FILE")
    p("now-playing", help="only reads: what Plex, Jellyfin and Emby play now (titles and a count of people), one JSON line")
    sp = p("posters", help="only reads: cache Radarr/Sonarr posters of the titles the page lists (Leaving Soon first, then "
                           "the audit's titles) in state/posters")
    sp.add_argument("--max", type=int, default=POSTER_RUN_MAX,
                    help=f"fetch at most this many missing posters a run (at most {POSTER_RUN_CAP}); then at most "
                         f"{POSTER_REFRESH_MAX} older than {POSTER_MAX_AGE // 86400} days, within the same total")
    p("backup-check", help="only reads: open each app's newest backup zip and integrity-check its database copy")
    p("load-report", help="only reads: how much each library's RSS asks of the indexers")
    p("plex-check", help="only reads: arr files vs Plex (missing, stale paths, duplicates, unmatched, watched state)")
    p("plex-snapshot", help="only reads: record every Plex movie's and episode's date added (plex.sections)")
    sp = p("plex-addedat", help="give upgraded titles their original Plex date added back (dry run without --apply)")
    sp.add_argument("--days", type=float, default=2); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--show", type=int, default=0, help="list at most N items (default: all)")
    sp.add_argument("--undo", metavar="JOURNAL", help="restore what a plex-addedat journal changed (with --apply)")
    undo_page_args(sp)
    sp.add_argument("--include-renames", action="store_true",
                    help="also give back the date of titles Radarr/Sonarr renamed (movieFileRenamed/episodeFileRenamed)")
    sp = p("leaving-soon", help="Leaving Soon: titles the leaving_soon rules pick, with reason and grace deadline "
                                "(only reads without --apply; --apply syncs the Plex collection)")
    sp.add_argument("--apply", action="store_true"); sp.add_argument("--show", type=int, default=0)
    sp.add_argument("--undo", metavar="JOURNAL", help="reverse what a leaving-soon journal did to the collection")
    undo_page_args(sp)
    sp.add_argument("--title", metavar="NAME", help="only reads: why a title is or isn't picked, rule by rule (an "
                                                     "exact title, else every title containing NAME)")
    sp = p("ls-delete", help="Leaving Soon: delete titles past the grace period that still match (the page's danger "
                             "confirm). --preview only reads")
    sp.add_argument("--sel", action="append", metavar="LIBRARY:KEY", help="a ticked title, e.g. radarr:tmdb:603")
    sp.add_argument("--shown", action="append", metavar="LIBRARY:KEY=WHAT", help="what the confirm page listed for "
                    "a title: its size in bytes, e.g. radarr:tmdb:603=size:8589934592 (another size now is refused), or, in a "
                    "per_season library, the seasons with their sizes, e.g. sonarr:tvdb:121361=1:8589934592,2:4294967296 (only "
                    "those are deleted, and a season of another size now is refused)")
    sp.add_argument("--preview", action="store_true"); sp.add_argument("--understood", action="store_true")
    sp.add_argument("--no-recycle-understood", action="store_true", help="Radarr/Sonarr has no recycle bin: you ticked "
                                                                          "that it can't be undone")
    sp.add_argument("--seerr-clear", action="store_true", help="also clear each deleted title's request in Seerr")
    sp.add_argument("--seerr-only", action="store_true", help="only clear one title's Seerr request (no Radarr/Sonarr change)")
    sp = p("detect-deletions", help="titles that lost files since the last run: refresh them in Radarr/Sonarr (--refresh) "
                                    "so it notices (never deletes)")
    sp.add_argument("--refresh", action="store_true")
    sp = p("media-check", help="only reads: arr files vs Jellyfin/Emby (missing, stale paths, duplicates, unmatched, "
                               "watched state)")
    sp.add_argument("--server", choices=MS_KINDS)
    sp = p("media-snapshot", help="only reads: record every Jellyfin/Emby movie's and episode's DateCreated "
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
    sp = p("test-client", help="one call that only reads to a Transmission, Deluge, rTorrent or NZBGet block (the page's "
                               "Test on its card)")
    sp.add_argument("kind", choices=sorted(set(DL_CLASSES) | {"qbit"}))
    sp.add_argument("--client", help="NZBGet, qBittorrent: which server, by its name in the config (needed when there "
                                     "are several)")
    sp = p("what-if", help="only reads (offline): how files and recent grabs would score if a group moved to another rank")
    sp.add_argument("--move", action="append", metavar="GROUP=TIER")
    sp.add_argument("--show", type=int, default=25)
    sp.add_argument("--library", metavar="NAME", help="the move for this Managed library only (scores only it)")
    sp.add_argument("--place", action="append", metavar="RANK=PLACE",
                    help="1.1.1: place a shipped x265 rank in --library only: top, with:OTHER, slot:OTHER (1.1.2: OTHER's default score), or default")
    sp.add_argument("--out", metavar="FILE", help="1.1.3: write the answer as JSON to FILE (the page's own run)")
    sp.add_argument("--limit", type=int, default=200, help="with --out: the most files, and grabs, listed a library")
    sp.add_argument("--state-dir", dest="state_dir", metavar="DIR", help="with --out: where the snapshots are "
                                                                      "(default: the config's state folder)")
    sp = p("simulate", help="estimate, before apply: tier mix, upgrade candidates and GB saved (offline, only reads)")
    sp.add_argument("--plan", metavar="PLAN"); sp.add_argument("--json", action="store_true")
    sp.add_argument("--out", metavar="FILE", help="1.1.2: write the estimate as JSON to FILE (the page's own run)")
    sp = p("ladder-matches", help="only reads (offline): which formats each of one Managed library's snapshot files "
                                  "matches, for the page's Organize file counts")
    sp.add_argument("--library", required=True, metavar="NAME"); sp.add_argument("--out", required=True, metavar="FILE")
    sp.add_argument("--prior", metavar="FILE", help="an earlier answer for the same snapshot")
    sp.add_argument("--plan", metavar="PLAN", help="1.1.3: the plan file that lists your formats only in Radarr/Sonarr, "
                                                   "counted too")
    sp.add_argument("--state-dir", dest="state_dir", metavar="DIR", help="where the audit snapshot is (default: the "
                                                                      "config's state folder)")
    p("lookup-worker", help="only reads: the page's lookup process (title-info, explain, why-not, wanted), one JSON "
                            "request a line on stdin; started by the page, not by hand")
    p("backup", help="saves each library's formats, profiles and settings to a folder; writes nothing to Radarr or Sonarr")
    sp = p("queue-review", help="queued downloads that are no real upgrade: lists them, or removes them with --apply")
    sp.add_argument("--apply", action="store_true")
    sp = p("import-as", help="import a stuck download as the title you name, when its only problem is the match")
    sp.add_argument("--instance", required=True); sp.add_argument("--download", required=True, metavar="DOWNLOAD_ID")
    sp.add_argument("--movie-id", type=int); sp.add_argument("--series-id", type=int)
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--key", help="the KEY the look without --apply printed: stops when anything changed since")
    sp = p("rename-plan", help="only reads: the naming format's changes, and the titles whose files score wrong because of their name")
    sp.add_argument("--all-instances", action="store_true")
    sp = p("rename-apply", help="sets the naming format and renames files, a pilot title first (dry run without --apply)")
    sp.add_argument("--set-format", action="store_true"); sp.add_argument("--pilot")
    sp.add_argument("--pilot-id", type=int, metavar="ID", help="with --pilot TITLE: that title's id in the --only library, when two have its name")
    sp.add_argument("--affected", action="store_true"); sp.add_argument("--limit", type=int, default=0)
    sp.add_argument("--every-title", action="store_true",
                    help="rename every title of the --only libraries (for rename-only libraries such as 4K)")
    sp.add_argument("--pause", type=int, default=60); sp.add_argument("--apply", action="store_true")
    sp.add_argument("--all-instances", action="store_true",
                    help="--set-format on every library that may be renamed, not only the primary/rename ones")
    sp.add_argument("--understood", action="store_true",
                    help="with --affected --limit N --apply: the batch confirm's tick box (N is 10, 25 or 50)")
    sp = p("repair-names", help="sets a scene name for files whose name can't be read (dry run without --apply)")
    sp.add_argument("--apply", action="store_true"); sp.add_argument("--overwrite", action="store_true")
    for nm, words in (
            ("relabel-groups", "writes the group names of group_relabel in the config to the files (dry run without --apply)"),
            ("overlay-pin", "adds TVDB and TMDB ids to the entries of overlay.json (dry run without --apply)")):
        sp = p(nm, help=words); sp.add_argument("--apply", action="store_true")
    sp = p("label-files", help="gives old files a legacy group label: " + "; ".join(
        f"{k}: {words}" for k, (_, words) in LABEL_KINDS.items()) + " (dry run without --apply)")
    sp.add_argument("kind", choices=tuple(LABEL_KINDS), help="which files, one kind a run"); sp.add_argument("--apply", action="store_true")
    for kind, (old, _) in LABEL_KINDS.items():
        p(old, help=f"the same as label-files {kind} (dry run without --apply)").add_argument("--apply", action="store_true")
    sp = p("legacy-groups", help="only reads: the real release group of files with a legacy label or none, from "
                                 "Radarr and Sonarr's own records")
    sp.add_argument("--minutes", type=int, default=LEGACY_GROUPS_MINUTES, help="stop after this long; the next run goes on")
    sp.add_argument("--again", action="store_true", help="read every file again, not only those not read yet")
    sp = p("legacy-relabel", help="give files the real group legacy-groups found, and the name that goes with it: one library, "
                                  "title by title (dry run unless --apply --understood)")
    sp.add_argument("--library", help="the library (required, unless --undo)")
    sp.add_argument("--list", choices=("safe", "lower"), default="safe",
                    help="safe: files whose score doesn't drop; lower: files that score lower afterwards")
    sp.add_argument("--files", metavar="IDS", help="only these files (Radarr/Sonarr's file ids, comma-separated, at most "
                                                   f"{LEGACY_RELABEL_MAX}); required with --list=lower --apply")
    sp.add_argument("--finish", action="store_true", help="only finish, or put back, what a run that was cut off left halfway")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back the old group and the old name of that run's files")
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--understood", action="store_true", help=f"required with --apply: {LEGACY_RELABEL_UNDERSTOOD}")
    sp.add_argument("--checked", action="store_true", help=f"required with --apply after the first title: {LEGACY_RELABEL_CHECKED}")
    sp.add_argument("--apply", action="store_true")
    sp = p("undo-labels", help="puts back the old values a labels or rename journal holds (dry run without --apply)")
    undo_page_args(sp)
    sp.add_argument("journal"); sp.add_argument("--apply", action="store_true")
    sp = p("relabel-files", help="the page's Relabel…: one library, one stored group -> the group its files are named")
    sp.add_argument("--library", required=True); sp.add_argument("--stored", required=True)
    sp.add_argument("--found", required=True); sp.add_argument("--max", type=int, default=RELABEL_MAX)
    sp.add_argument("--files", metavar="IDS", help="only these files (Radarr/Sonarr's file ids, comma-separated): the ones "
                                                   "the confirm page listed")
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp = p("repair-imports", help="recent imports that lost their release group: puts it back and renames them (dry run without --apply)")
    sp.add_argument("--days", type=float, default=3); sp.add_argument("--apply", action="store_true")
    sp = p("repair-quality", help="files Radarr/Sonarr holds as Remux that are encodes: set the quality, rename them")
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
    sp = p("relabel-real", help="files with a real release group that are dubbed, in another language with no "
                                 "subtitle in yours, or with a language you want behind another audio track: the "
                                 "LEGACYREPLACE label, so the upgrade search replaces them "
                                 "(dry run unless --apply --understood, with sub_audit.low_score_real_groups on)")
    sp.add_argument("--file", action="append", metavar="LIB:FILE:REASON:GROUP",
                    help="one file as the subtitle check (or, for not-first, the import check) saw it "
                         "(the page passes these); required")
    sp.add_argument("--max", type=int, default=REALLOW_MAX)
    sp.add_argument("--page", action="store_true", help="the last line is JSON for the page's confirm")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--understood", action="store_true", help="with --apply: the confirm page's tick box")
    sp.add_argument("--undo", metavar="JOURNAL", help="put back a run's release groups (dry run without --apply)")
    sp = p("keep-fixed", help="Keep it fixed: the switches the owner turned on (keep_fixed in the config) apply the "
                              "same fix as its single button to what is newly wrong, capped a run (dry run unless "
                              "--apply)")
    sp.add_argument("--apply", action="store_true", help="act for the switches that are on (the service adds it)")
    sp = p("restore", help="puts back the settings saved in a backup folder (dry run without --apply)",
           description="Put back the settings saved in a backup folder. A dry run (nothing written) unless --apply.")
    sp.add_argument("dir", help="the backup folder to restore from")
    sp.add_argument("--apply", action="store_true", help="write it (without this it is a dry run)")
    sp.add_argument("--understood", action="store_true", help="with --apply: you read the dry run")
    sp = p("sweep", help="the upgrade search: searches for better copies, a few at a time (dry run without --apply)",
           description="The upgrade search: searches for better copies, a few at a time. A dry run unless --apply.")
    sp.add_argument("--apply", action="store_true", help="run the searches (without this it is a dry run)")
    sp.add_argument("--batch", type=int, help="searches per batch")
    sp.add_argument("--pause", type=int, help="seconds to wait between batches"); sp.add_argument("--max-batches", type=int, default=0)
    sp.add_argument("--preview", type=int, nargs="?", const=10, metavar="N",
                    help="list the next N targets per lane, what goes first, and which guard holds each held target "
                         "(with counts; also state/sweep-preview.json); no indexer call, no write to Radarr or Sonarr")
    sp.add_argument("--probe", type=int, metavar="N",
                    help="interactive-search the next N targets (indexer load, never grabs) and report the best")
    sp.add_argument("--try", dest="trial", action="append", metavar="LIBRARY:ID:SEASON",
                    help="with --apply: search only this title, once, with every limit and check (repeat it, at most 10; the page's "
                         "Try 10 titles): it never waits, and sends searches only")
    # I6-8: --help lists the commands a person runs first, then the older names, then the ones only the page runs
    rows, last = sub._choices_actions, []
    for title, names in (("older names, which still work:", [old for old, _ in LABEL_KINDS.values()]),
                         ("run by the page itself, never needed by hand:", PAGE_ONLY_COMMANDS)):
        last += [sub._ChoicesPseudoAction(title, (), None)] + [r for r in rows if r.dest in names]
    rows[:] = [r for r in rows if r not in last] + last
    return ap


def main(argv=None):
    ap = cli_parser()
    a = ap.parse_args(argv)
    for k in ("only", "exclude"):        # U9-7: "radarr,sonarr" too (a library's name never holds a comma, INSTANCE_NAME_RX)
        v = getattr(a, k, None)
        if v:
            names = [x.strip() for w in v for x in w.split(",") if x.strip()]
            if not names:                # never an empty list: that would mean every library
                ap.error(f"--{k} names no library")
            setattr(a, k, names)
    if a.cmd == "explain" and not (a.title or a.titles_file):
        ap.error("explain needs --title (repeat it for several) or --titles-file")
    if a.cmd == "rename-apply" and not (a.set_format or a.pilot or a.affected or a.every_title):
        ap.error("rename-apply needs --set-format, --pilot TITLE, --affected or --every-title")
    if a.cmd == "rename-apply" and a.pilot_id is not None and not (a.pilot and len(a.only or ()) == 1):
        ap.error("--pilot-id needs --pilot TITLE and --only with one library")
    if a.cmd == "lookup-worker":
        return lookup_worker(a)              # no Model and no saved key here: each request reads them afresh
    return run_parsed(a)


def run_parsed(a):
    """run one parsed command (a: main's namespace, or one the lookup worker built) -> its exit code. Every refusal
    is a STOP line on stderr, as before"""
    try:
        model = Model(a.data, a.config, a.overlay, moves_path=a.rank_moves)
        model.secrets_file = secrets_file_arg(getattr(a, "secrets", None))
        for k in ("journal", "undo") if a.cmd != "undo-search-run" else ():      # that one takes the name itself, never a path
            v = getattr(a, k, None)
            # U9-7: a run's journal by its name alone, or journals/NAME, is looked up in the journals folder. A file that
            # is there as typed comes first, as before
            if isinstance(v, str) and not os.path.exists(v):
                name = v.removeprefix("journals/")
                path = os.path.join(model.state_dir, "journals", name)
                if name == os.path.basename(name) and os.path.isfile(path):
                    setattr(a, k, path)
        if getattr(a, "url", None):
            draft_urls(model.c, a.url)
        if getattr(a, "draft_lib", None):
            draft_lib(model.c, a.draft_lib)
        if getattr(a, "host", None):
            draft_host(model.c, a.host)
        # keys saved on the page's Settings, into this run's environment only (the environment wins). Only here: a
        # Model the page builds in its own process must not take them, or its jobs would inherit stale keys.
        apply_saved_keys(model.c, model.config_path, secrets=model.secrets_file)
        lib_filter(model, a)                  # after the drafts and the keys: it may have to look for the libraries
        if a.cmd == "doctor" and a.fleet:
            a.cmd = "fleet"
        fn = {"doctor": cmd_doctor, "fleet": cmd_fleet, "plan": cmd_plan, "apply": cmd_apply, "verify": cmd_verify, "drift": cmd_drift,
              "audit": cmd_audit, "backup": cmd_backup, "queue-review": cmd_queue_review, "import-as": cmd_import_as,
              "rename-plan": cmd_rename_plan, "rename-apply": cmd_rename_apply, "repair-names": cmd_repair_names,
              "label-files": cmd_label_files, "relabel-lo": cmd_relabel_lo, "relabel-hq": cmd_relabel_hq, "label-imports": cmd_label_imports, "label-fragments": cmd_label_fragments,
              "repair-imports": cmd_repair_imports, "repair-quality": cmd_repair_quality, "fix-resolution-label": cmd_fix_resolution_label, "relabel-replace": cmd_relabel_replace, "relabel-real": cmd_relabel_real,"relabel-groups": cmd_relabel_groups, "relabel-files": cmd_relabel_files,
              "overlay-pin": cmd_overlay_pin, "undo-labels": cmd_undo_labels, "restore": cmd_restore,
              "sweep": cmd_sweep, "groups-report": cmd_groups_report, "scorecard": cmd_scorecard,
              "what-if": cmd_what_if, "simulate": cmd_simulate, "ladder-matches": cmd_ladder_matches, "explain": cmd_explain, "queue-clean": cmd_queue_clean,
              "undo-search-run": cmd_undo_search_run, "mover-pause": cmd_mover_pause, "qbit-tag": cmd_qbit_tag,
              "qbit-signals": cmd_qbit_signals, "indexer-retest": cmd_indexer_retest, "early-fakes": cmd_early_fakes, "legacy-groups": cmd_legacy_groups, "legacy-relabel": cmd_legacy_relabel, "space-pause": cmd_space_pause, "qbit-category": cmd_qbit_category,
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
        print("\nSTOP: ended by SIGTERM " + (PART_WAY["words"] or "(what was done so far is saved)"), file=sys.stderr)
        return 143




# ================================================================= the page's lookup worker (1.1.2, owner-approved 2026-12-21)
# One long-lived arrtool process the page starts for its lookups (a title page, Explain, Why not, a Wanted page), so
# each one no longer pays Python's start, arrtool's import and its compile again. It only reads: it answers ONLY the
# commands in LOOKUP_WORKER_CMDS, each with fixed, checked fields, and never parses a command line (no request can
# name another command, an option or a path). Each request builds the Model, the saved keys and the connection
# afresh, as a one-shot run does, with the environment the worker started with, and its answer is the run's own exit
# code, stdout and stderr, so the page reads exactly what the one-shot run would have printed. The keys live in this
# process only (the page's never holds one); it ends when its stdin closes, after LOOKUP_WORKER_IDLE seconds without
# a request, or when the page stops it (a config, overlay, saved key or code change, or LOOKUP_WORKER_MAX requests).
LOOKUP_WORKER_IDLE = 600              # seconds without a request before the worker ends by itself
LOOKUP_WORKER_MAX = 500               # requests the page sends one worker before it starts a new one
LOOKUP_WORKER_LINE_MAX = 4096         # bytes in one request line (the longest title is 300 characters)
LOOKUP_TITLE_MAX = {"explain": 300, "why-not": 200}
LOOKUP_WORKER_CMDS = ("title-info", "explain", "why-not", "wanted")
# the fields each command takes: (required, optional); "cmd" and "id" are in every request
LOOKUP_WORKER_FIELDS = {"title-info": ({"instance", "item"}, {"why_not"}),
                        "explain": ({"title"}, {"instance", "app"}),
                        "why-not": ({"title"}, {"season"}),
                        "wanted": ({"instance", "page", "sort"}, {"collections"})}


def _lw_int(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _lw_title(v, most):
    return isinstance(v, str) and v.strip() == v and 0 < len(v) <= most and not any(ord(c) < 32 for c in v)


def lookup_worker_args(req, libraries):
    """one request (a decoded JSON object) -> the argparse namespace of its read command, built here field by field,
    or Abort with why it is refused. libraries: the config's Radarr/Sonarr library names. Nothing in a request is
    ever parsed as a command line"""
    if not isinstance(req, dict):
        die("refused: a request is one JSON object")
    cmd = req.get("cmd")
    if not isinstance(cmd, str) or cmd not in LOOKUP_WORKER_CMDS:
        die(f"refused: the lookup worker answers only {', '.join(LOOKUP_WORKER_CMDS)}")
    need, may = LOOKUP_WORKER_FIELDS[cmd]
    keys = set(req) - {"cmd", "id"}
    if need - keys or keys - need - may:
        die(f"refused: {cmd} takes {', '.join(sorted(need))}" + (f" (and {', '.join(sorted(may))})" if may else ""))
    if not _lw_int(req.get("id"), 0, 2 ** 53):
        die("refused: id is a plain number")
    inst = req.get("instance")
    if "instance" in req and (not isinstance(inst, str) or inst not in libraries):
        die("refused: instance is not a Radarr or Sonarr library in the config")
    base = dict(cmd=cmd, config=None, data=None, overlay=None, rank_moves=None, secrets=None, only=None, exclude=None,
                app=None)
    if cmd == "title-info":
        if not _lw_int(req["item"], 1, 999999999):
            die("refused: item is Radarr/Sonarr's id for the title")
        if "why_not" in req and not isinstance(req["why_not"], bool):
            die("refused: why_not is true or false")
        return argparse.Namespace(**base, instance=inst, item=req["item"], why_not=req.get("why_not") is True)
    if cmd == "explain":
        if not _lw_title(req["title"], LOOKUP_TITLE_MAX["explain"]):
            die("refused: title is a release name, up to 300 characters")
        if "instance" in req and "app" in req:
            die("refused: explain takes instance or app, not both")
        if "app" in req and req["app"] not in ("radarr", "sonarr"):
            die("refused: app is radarr or sonarr")
        return argparse.Namespace(**dict(base, only=[inst] if inst else None, app=req.get("app")),
                                  title=[req["title"]], json=True, titles_file=None, offline=False, fixtures=False)
    if cmd == "why-not":
        if not _lw_title(req["title"], LOOKUP_TITLE_MAX["why-not"]):
            die("refused: title is a movie or series name, up to 200 characters")
        if "season" in req and not _lw_int(req["season"], 0, 999):
            die("refused: season is a number from 0 to 999")
        return argparse.Namespace(**base, title=req["title"], season=req.get("season"), json=True)
    if not _lw_int(req["page"], 1, WANTED_PAGES_MAX):
        die("refused: page is a number, 1 or more")
    if req["sort"] not in WANTED_SORTS:
        die("refused: sort is newest, oldest or title")
    if "collections" in req and not isinstance(req["collections"], bool):
        die("refused: collections is true or false")
    return argparse.Namespace(**base, instance=inst, page=req["page"], sort=req["sort"],
                              no_collections=req.get("collections") is not True, all=False, libs=None, whole=None)


def lookup_worker_libraries(a):
    """the Radarr/Sonarr libraries of the config as it is now (a fresh read; [] when it can't be read: every request
    naming one is then refused, and the page runs it one-shot, which says why)"""
    try:
        c = load_json(a.config or os.path.join(TOOL_DIR, "config", "instances.json"), "instance config")
    except (Abort, OSError, ValueError):
        return set()
    insts = c.get("instances") if isinstance(c, dict) else None
    return {n for n, ic in (insts or {}).items() if isinstance(ic, dict) and ic.get("app") in ("radarr", "sonarr")}


def lookup_worker_answer(a, req, base_env):
    """one request -> its answer {"id", "rc", "stdout", "stderr"} (or {"id", "error"} when refused, never run)"""
    rid = req.get("id") if isinstance(req, dict) and _lw_int(req.get("id"), 0, 2 ** 53) else None
    try:
        ns = lookup_worker_args(req, lookup_worker_libraries(a))
    except Abort as e:
        return {"id": rid, "error": str(e)[:300]}
    ns.config, ns.data, ns.overlay, ns.rank_moves = a.config, a.data, a.overlay, a.rank_moves
    ns.secrets = getattr(a, "secrets", None)
    os.environ.clear()                       # the environment a one-shot run starts with: no key a request before
    os.environ.update(base_env)              # this one put there (apply_saved_keys reads secrets.json again)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = run_parsed(ns)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception:                    # noqa: BLE001  as run_script: a crash is rc 3, never "found something"
            import traceback
            print(redact(traceback.format_exc()), file=sys.stderr)
            print("\nCRASHED: see the traceback above", file=sys.stderr)
            rc = 3
    os.environ.clear()                       # and nothing of it left between requests
    os.environ.update(base_env)
    return {"id": rid, "rc": rc, "stdout": out.getvalue(), "stderr": err.getvalue()}


def lookup_worker(a):
    """the page's lookup worker (`arrtool.py lookup-worker`): one JSON request a line on stdin, one JSON answer a
    line on stdout (the real stdout; anything else printed to file descriptor 1 goes to stderr, the service log).
    Only reads. No Model and no saved key at the start: each request reads them afresh, so nothing is kept from one
    request to the next but the code"""
    import select
    signal.signal(signal.SIGTERM, signal.SIG_DFL)    # the page's stop ends it at once: nothing here to save
    base_env = dict(os.environ)
    sys.stdout.flush()
    proto = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                            # a stray write to fd 1 (a child process) can't break an answer
    sys.stdout = os.fdopen(1, "w", encoding="utf-8", closefd=False)
    fd, buf = sys.stdin.fileno(), b""
    while True:
        while b"\n" not in buf and len(buf) <= LOOKUP_WORKER_LINE_MAX:
            try:
                ready = select.select([fd], [], [], LOOKUP_WORKER_IDLE)[0]
            except InterruptedError:
                continue
            if not ready:
                return 0                     # idle: the keys are not held for nothing
            chunk = os.read(fd, 65536)
            if not chunk:
                return 0                     # the page closed its end (it stopped, or it stops this worker)
            buf += chunk
        line, sep, buf = buf.partition(b"\n")
        if not sep or len(line) >= LOOKUP_WORKER_LINE_MAX:
            proto.write(json.dumps({"id": None, "error": "refused: a request line is too long"}) + "\n")
            proto.flush()
            return 2                         # the rest of that line can't be read as a request: end here
        try:
            req = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            req = None
        ans = lookup_worker_answer(a, req, base_env) if isinstance(req, dict) else \
            {"id": None, "error": "refused: a request is one JSON object"}
        proto.write(json.dumps(ans) + "\n")
        proto.flush()
