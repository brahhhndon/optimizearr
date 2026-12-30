# Command reference

Every `arrtool.py` command and what it does, in detail. The [README](../README.md) has the overview;
[status-page.md](status-page.md) covers the same features as the web page shows them. To set up the two busiest jobs,
start with the guides: [upgrade-search.md](upgrade-search.md) and [queue-cleaning.md](queue-cleaning.md).

**On this page:** [For power users](#for-power-users) · [All commands at a glance](#all-commands-at-a-glance) · [General](#general) · [Formats, scores and groups](#formats-scores-and-groups) ·
[The upgrade search](#the-upgrade-search-sweep) · [The download queue and clients](#the-download-queue-and-clients) ·
[Files and storage](#files-and-storage) · [Media servers and Leaving Soon](#media-servers-and-leaving-soon) ·
[Subtitles and requests](#subtitles-and-requests) · [Apps](#apps) ·
[Quality, delay and release profiles](#quality-delay-and-release-profiles-opt-in)

## For power users

- **Modes per library:** Managed, Managed, own ladder, Managed (4K), Managed (anime), Language guards
  only and Read only ([install.md](install.md#per-library-options)).
- **Fleet view:** settings that drifted between sibling libraries, Prowlarr sync drift, 4K/1080p gaps, and an alert
  when 20 or more files go missing in a day.
- **Metrics, API and webhooks:** `/metrics` and a Grafana dashboard, about 25 JSON views that only read, and webhooks from
  the arrs, Tautulli, Seerr, Jellyfin and Emby ([dashboards](dashboards.md)).
- **Config as code:** JSON Schemas, every config save kept for roll back, and every command below, each with
  `--only <library>`.

## All commands at a glance

Every write command is a dry run without `--apply`. "Writes" names what a command can change once you add `--apply`
(or what it sends, for the page's own commands).

> **In the container**, run any command like this (here `doctor`; `-u` is your PUID:PGID):
> `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; the last column says where. "Tasks and logs: NAME" is the
> job as **System → Tasks and logs** lists it (**Run now** there for the jobs that only read).

| Command | What it does | Reads or writes | On the page |
|---|---|---|---|
| `doctor` | Checks connections, versions, safety checks and the config. Ends with the config review's counts and its problems; `--config-review` lists every finding with why and where to change it ([diagnostics.md](diagnostics.md#the-config-review-doctor---config-review)) | Reads | Status, To fix and Setup show the same findings (the review: To fix → Suggestions → Your config against this version); no button runs it |
| `fleet` | The Apps check: every arr's health, settings and siblings | Reads | Tasks and logs: Apps check |
| `audit` | How your files score today | Reads | Tasks and logs: Library audit |
| `plan` | Every change the config would make, as a plan file | Reads | Changes to apply → **Run plan** |
| `apply PLAN` | Writes exactly that plan, backed up first (`--confirm-deletes`, `--confirm-demotions` when the plan asks) | Writes formats, profiles, naming | Changes to apply → **Apply…** |
| `verify` | The config check: the arr's parser, the rules, an empty re-plan | Reads | Tasks and logs: Config check |
| `drift` | Edits made in the arrs since the last apply | Reads | Tasks and logs: Edits in Radarr or Sonarr |
| `simulate` | Day-one estimate of upgrades and GB saved | Reads (offline) | Changes to apply → Estimate |
| `ladder-matches --library NAME --out FILE [--plan PLAN]` | Which formats each of one Managed library's files (from the last audit) matches: the page's own run for the Ladder's file counts | Reads (offline) | Ladder (its file counts) |
| `setup-preview --out FILE` | Per Managed library, its files by rank and those whose name costs them score, before anything is saved: the page's own run | Reads | Setup wizard: Review |
| `backup` / `restore DIR` | Snapshot each library's settings / put one back (on the page: Format and profile backup) | `restore` writes | Changes to apply → Undo an apply |
| `backup-check` | Opens each arr's newest backup and checks its database | Reads | Tasks and logs: Radarr and Sonarr backup check |
| `arr-settings` | Snapshots each arr's settings and lists what changed (on the page: Radarr and Sonarr settings snapshot) | Reads | Tasks and logs: Arr connections snapshot |
| `import --from TOOL FILE` | Another tool's settings as Optimizearr settings | Reads | Settings → Import settings |
| **Formats, ranks and groups** | | |
| `explain --title NAME` | What the arr and the formats make of a release name | Reads | Ladder → Explain a release |
| `what-if` | How scores would change if a group moved rank | Reads (offline) | Ladder → Groups → What would change |
| `trash-watch` / `dict-watch` | Your group lists against TRaSH's / Dictionarry's | Reads | Tasks and logs: TRaSH compare / Dictionarry compare |
| `groups-report` | Grabbed release groups no rank knows | Reads | Tasks and logs: New release groups |
| `group-audit` | Files whose stored release group is wrong | Reads | Tasks and logs: Release group check |
| `profile-templates` | TRaSH's and Dictionarry's quality-profile templates | Reads | Tasks and logs: Profile templates |
| `hygiene-audit` | Unused tags, import lists, seasons that won't be grabbed | Reads | Tasks and logs: Tags, import lists and new seasons |
| `lidarr-report` | Each Lidarr's profiles and sizes | Reads | Tasks and logs: Lidarr profiles |
| `overlay-pin` | Adds TVDB/TMDB ids to `overlay.json` entries | Writes `overlay.json` | Command line only |
| **Naming and labels** | | |
| `rename-plan` / `rename-apply` | The naming fix: preview, set the format, pilot, batch | Writes naming, renames files | Mis-scored files → Naming fix |
| `repair-names` | Scene names for files a rename can't fix | Writes scene names | Command line only |
| `repair-imports` | Recent imports that lost their release group | Writes groups, renames | Tasks and logs: Repair imports |
| `repair-quality` | Encodes Radarr/Sonarr holds as Remux | Writes quality, renames | To fix → Fix the label… (asks first), or the command line |
| `fix-resolution-label` | Files labeled 2160p whose video is smaller | Writes quality labels | To fix → 4K HDR: Set to 1080p… |
| `relabel-replace` | Legacy-labeled files a new copy would fix (audio language, starved LEGACY265) | Writes group labels | To fix → Audio language and Files far smaller than usual: Let the upgrade search replace… |
| `relabel-real` | Files with a real release group that are dubbed, or foreign-language with no subtitle | Writes group labels (off until `sub_audit.low_score_real_groups`) | To fix → Dubbed and Subtitles: Let the upgrade search replace… |
| `label-files small`, `high-bitrate`, `no-group` or `title-piece` | Legacy group labels for old files, one kind a run (the older names `relabel-lo`, `relabel-hq`, `label-imports` and `label-fragments` still work) | Writes group labels | Command line only |
| `relabel-files` | One library's files whose stored group isn't the one in their name | Writes group labels | To fix → Relabel… |
| `legacy-groups` | The real release group of files with a legacy label or none | Reads | Tasks and logs: Real groups of legacy files |
| `legacy-relabel` | Gives those files their real group and name | Changes files' group and name (`--apply`) | To fix → Legacy files with a known group |
| `relabel-groups` | A group you gave another name in the config (`group_relabel`) | Writes group labels | Command line only |
| `undo-labels JOURNAL` | Puts a labels or rename journal's old values back | Writes | Activity log → Undo (release groups; the rest on the command line) |
| **Upgrade search** | | |
| `sweep` | The upgrade search | Sends searches | Upgrades → Upgrade search |
| `search-report` | Lanes, skipped titles, give-ups, rejections | Reads | Tasks and logs: Search report |
| `why-not --title NAME` | Why one title hasn't upgraded | Reads | Upgrades → Upgrade search → Why hasn't this title upgraded? |
| `upgrade-report` | What upgraded, what went down, titles replaced with worse or going back and forth | Reads | Tasks and logs: Upgrade report |
| `load-report` | Each library's RSS load on the indexers | Reads | Indexers → RSS load per library |
| `indexer-retest` | Tests a library's indexers again when their failures hold up the upgrade search | Sends a test (with `--apply`, only while both its switches are on) | Indexers → Automatic indexer test |
| `scorecard` | Indexer and release-group scorecard | Reads | Tasks and logs: Indexer scorecard |
| `cross-seed-trigger` | What cross-seed would be asked after an upgrade | Reads | Command line only |
| **Queue and download clients** | | |
| `queue-clean` | Queue cleaning: stuck, fake and failed downloads | Removes downloads | Queue |
| `early-fakes` | Fake episodes, in the queue and imported before they air | Removes downloads (`--apply-queue`), deletes files (`--apply`) and searches (`--search`) | To fix |
| `undo-search-run` | The downloads one upgrade search run started that are still in the queue | Removes downloads | Undo → Undo this search run… |
| `queue-review` | Queue downloads not worth keeping | Removes downloads | Queue |
| `import-as` | Imports a stuck download as the title you name | Imports | Queue → **Import…** |
| `blocklist-report` / `removal-regret` | The blocklist by reason; removals you'd regret | Reads | Queue → Blocklist, by reason / Removals you might regret |
| `keep-fixed` | Keep it fixed: each switch's dry run, and with `--apply` its changes (only switches turned on) | Changes things when a switch is on | Settings → Rules → Keep it fixed |
| `torrent-audit` | Orphaned, unregistered, cross-seeded and done-seeding torrents | Reads | Tasks and logs: Torrent check |
| `qbit-tag` / `qbit-signals` | Tracker tags; dead, noHL and tracker-error tags | Writes torrent tags | Tasks and logs: Tag torrents by tracker / Tag dead and unlinked torrents |
| `qbit-category` | Moves finished torrents to another category | Writes torrent categories | Tasks and logs: Move finished torrents' category |
| `space-pause` / `mover-pause` | Stops torrents while space is low / before the mover | Stops and starts torrents | Tasks and logs: Pause torrents when space is low / Pause torrents for the mover |
| `usenet-audit` | SABnzbd and NZBGet problems | Reads | Tasks and logs: Usenet check |
| **Files and storage** | | |
| `storage-audit` | Duplicates, untracked files, disk used twice | Reads | Tasks and logs: Storage check |
| `import-check` | Files whose media info says they are broken | Reads | Tasks and logs: Broken file check |
| `integrity-scan` | ffprobe each file once | Reads | Tasks and logs: File integrity scan |
| `hdr-audit` | 2160p HDR problems | Reads | Tasks and logs: 4K HDR check |
| `detect-deletions` | Refreshes titles that lost files outside the arr | Sends Refresh | Tasks and logs: Deleted file check |
| **Media servers, subtitles and requests** | | |
| `plex-check` / `media-check` | Arr files against Plex / Jellyfin or Emby | Reads | Tasks and logs: Plex check / Jellyfin / Emby check |
| `plex-snapshot` / `media-snapshot` | Records every item's date added | Reads | Tasks and logs: Plex dates snapshot / Jellyfin / Emby dates snapshot |
| `plex-addedat` / `media-addedat` | Puts upgraded titles' date added back | Writes dates | Tasks and logs: Plex date fix / Jellyfin / Emby date fix |
| `now-playing` | What the media servers play now | Reads | Media server → Media servers |
| `watch-audit` | Keep this copy, Efficient and 4K ideas from watch history | Reads | Tasks and logs: Watch history ideas |
| `leaving-soon` | Leaving Soon's titles; syncs the collection | Writes the collection | Media server → Leaving Soon |
| `sub-audit` | Titles with no subtitle in your language; Bazarr health | Reads | Tasks and logs: Subtitle check |
| `requests-audit` | Why each open Seerr request isn't there yet | Reads | Tasks and logs: Requests check |

The status page runs eleven more, which print one JSON line for it; run by hand they do the same.
These eleven are page-only: the page calls each one itself, and you never need one to set anything up.
`python3 arrtool.py --help` lists them last, apart from the others.
- `title-info`, `wanted`, `discover`, `detect-apps`, `profile-usage`, `posters` and `lookup-worker` only read, for a
  page or card.
- `test-key` and `test-client` make one read to check a key or a login.
- `act` and `ls-delete` run one page button behind its confirm page.

Each one:

- `title-info --instance NAME --item ID [--why-not]` (only reads): one movie or series for `/title`: profile, files,
  MediaInfo and history.
- `lookup-worker` (only reads; 1.1.2): the page's one long-lived lookup process. It reads one JSON request a line on
  stdin and answers one JSON line on stdout, for `title-info`, `explain`, `why-not` and `wanted` only, each with fixed,
  checked fields (any other command, field or shape is refused and never run; nothing in a request is read as a
  command line). Each request reads the config, the saved keys and the connection afresh, as a run of its own does,
  and answers with that run's exit code and output. It ends when its stdin closes or after 10 minutes without a
  request; the page starts a new one after a config, overlay, saved-key or code change and after 500 requests.
  `service.lookup_worker: false` runs each lookup as a run of its own instead.
- `wanted --instance NAME [--page N] [--sort newest|oldest|title] [--no-collections]` (only reads): one library's
  missing and cutoff-unmet lists in the arr's own order (Sonarr: air date or series title; Radarr: cinema date or
  title), a 14-day calendar (a movie shows the release date inside it) and Radarr collection gaps, for `/wanted`. Rows below
  the cutoff say the file's quality and the profile's. A list that couldn't be read has the total `null`.
  `--whole missing|cutoff` gives every row of that one list, at most 20,000 (the page's find box).
- `discover [--host H]` (only reads): every Radarr, Sonarr, Lidarr, Readarr and Prowlarr the local or SSH discovery finds in the
  appdata share, each asked for its `/system/status` with a client that only reads: folder, app, version, address, whether
  it answers, whether it is already a library, and folders that reach the same arr. Never a key. With a static
  connection it says discovery isn't available. For Settings → Libraries → **Find libraries**. `--host H` (here and on
  `detect-apps` and `profile-usage`) is for the setup wizard's runs that only read, local connection only,
  the server's address to reach the apps at, as if `connection.host` said so (never written to the config).
- `detect-apps [--host H]` (only reads): qBittorrent, SABnzbd, NZBGet, Plex, Jellyfin, Emby, Tautulli, Seerr and Bazarr on the
  connection's host, found by their folder's name in the appdata share (names only: no file inside a folder is
  opened) and by one unauthenticated GET that identifies the app (a login page's title, a public version or identity
  endpoint). It tries first the addresses the Radarr and Sonarr libraries' own connections name (`/notification` and
  `/downloadclient`, read with a client that only reads; only host, port, useSsl and urlBase are kept, never a key or
  password; localhost or a container name means the connection's host), then each app's usual ports. Several of one
  app (two Bazarrs) are all listed. No key, password or cookie is sent; redirects are followed only on the same host
  and port; 3-second timeouts. With a static connection it asks only the addresses the Radarr and Sonarr libraries'
  own download clients and connections name (no usual port, no folder). With a local connection and no
  `connection.host` it runs only the folder half (no port is asked), so a card can say a folder named like the app is
  there and ask for its address. Its `helpers` list (1.0.7) names other apps that share the work (Byparr or
  FlareSolverr, a Cloudflare cookie cache, Recyclarr, Configarr, Profilarr, Notifiarr, Cleanuparr, Huntarr,
  Decluttarr, Unpackerr, cross-seed) by folder name and one identifying GET on a usual port. For Settings →
  Integrations → **Look for apps**.
- `profile-usage --names A,B [--host H]` (only reads): for each named Radarr or Sonarr (in the config, or found by the local or
  SSH discovery; at most 20), its quality profiles, how many movies or series use each and how many formats each
  scores, as one JSON line. GETs only, with a client that can't write; never a key. For the setup wizard's
  **Read the profiles**.
- `posters [--max N]` (only reads): caches the arr posters of the titles the page lists in `state/posters`: the
  Leaving Soon titles first, then every title of the last `audit`. It fetches at most N a run (default and most: 5,000): missing
  posters first, then, within the same N, at most 300 that are older than 30 days. A title whose arr has no poster is tried again after 30 days.
- `test-key VARIABLE [--url NAME=URL] [--draft-lib NAME=APP=VARIABLE=URL]`: one read with a saved or set key, for
  Settings → Keys' **Test**. `--url` tests a library at the address the setup wizard typed; `--draft-lib` tests a
  library added by hand on wizard step 2 (added as Read only, in that run's config only; a name the config already
  has, or a key variable another library, app or notification target uses, is refused).
- `test-client transmission|deluge|rtorrent|nzbget|qbit [--client NAME]`: one version call that only reads with the login
  the block names (none for an `scgi://` rTorrent), for the **Test the connection** on the Transmission, Deluge and
  rTorrent Integrations cards and on each row of a list of NZBGet or qBittorrent servers (`--client` names the
  server, needed when there are several).
- `act --do ACTION …`: one page button (search, refresh, grab, rename, the Apps fixes, the torrent and quarantine
  buttons, …), each behind its own gate in [write-gates.md](write-gates.md). The page shows a preview and a confirm
  page first; by hand it sends at once, with no dry run. `--preview` only reads, for the buttons that have a preview.
  With several qBittorrents a torrent button may name its server (`--client=qbit2`): a torrent found in another server
  is then refused.
- `ls-delete --sel LIBRARY:KEY … [--preview]`: Leaving Soon's **Delete ticked…** (danger confirm, below). Without the
  page's tick boxes (`--understood`, `--no-recycle-understood`) it refuses; `--preview` only reads. Each title also needs
  what the page listed: its size in bytes for a whole title (`--shown radarr:tmdb:603=size:8589934592`, refused at another
  size, 1.2.11), its seasons in a `per_season` library, each with its size (`--shown sonarr:tvdb:121361=1:8589934592,2:4294967296`;
  no other season is deleted, and one of another size is refused, 1.3.0).

### General

- Every write command is a dry run without `--apply`.
- `--config`, `--data` (tier data), `--overlay`, `--rank-moves` and `--secrets` (the keys saved on the page, `secrets.json`) come before the command and name other files than the defaults.
- `--only NAME…` limits a command to some instances; `--exclude NAME…` leaves some out (spaces or commas between the names; a plan file or journal goes before them; a name that is no library stops the command), and `--app radarr|sonarr` keeps only one app's libraries. Both narrow the libraries a command connects to and never widen it (a rename's default libraries stay the default).
- Writes are refused on an arr major newer than this tool was tested on (Radarr 7, Sonarr 5, Lidarr 3, Prowlarr 3: the Prowlarr fix buttons were checked against Prowlarr 3.1's source, whose routes and shapes match 2.x) until `decisions.allow_untested_arr_versions` lists it; `doctor` warns. HolyArrs (it answers as Radarr or Sonarr but names itself in `instanceName` / `packageAuthor`) is only read, whatever that list says. A write that gets redirected fails instead of quietly turning into a read.
- `undo-labels JOURNAL` and every `--undo JOURNAL` take the journal's path, or only its name when it is in the journals folder.
- Every write is journaled before it is sent and again with its outcome; a write that got no answer shows as "unknown outcome" in `undo-labels`. An undo leaves out a line a crash cut short, says which one, and names a write that has no outcome as "may have been applied"; a line damaged any other way stops it. The **Activity log** (`/activity`) prints each journal's own undo command (`undo-labels`, or `plex-addedat --undo`; queue removals and imports have none).
- `simulate [--plan PLAN] [--json]` is the day-one estimate, best read before the first apply: under the config's scores (and the latest plan's profile moves, when that plan was made from the same config) it gives each tiered library's tier mix, the files the x264 and cf_score lanes would search for, and the GB that could save, from your own files' GB per hour at the same resolution ("unknown" when either side has fewer than 5 files with a known running time; missing and cutoff titles aren't in the snapshot, so they show as unknown). It calls no API and changes nothing: it reads the snapshot the last `audit` saved. Every number is an estimate. Changes to apply shows the same thing under **Estimate** once a plan is ready.
- `what-if --move GROUP=TIER [--library NAME]` (`--out FILE`: the answer as JSON, the page's own run) shows how your files and recent grabs would score if a group moved rank (`t1`–`t3`, an x265 tier key such as `qxr`, `lq` or `none`). It changes nothing and calls no API: it reads the snapshot the last `audit` and `groups-report` saved. A move into a rank that excludes the group by name (QxR excludes Tigole) takes it off that exclude list; a move that would take the last group out of an x265 rank stops with the reason (a rank with no group would match every x265 release), and a rank-moves.json entry that would do so is left out with a note. Each file is held against the line where its own profile's upgrades stop, with your own formats counted: the command says how many can be replaced from then on and how many no longer. Every rank a file matches is listed, and a file that would match two ranks at once is warned about. The status page has the same view under **What if**; staging the move there saves just that move in `/config/rank-moves.json` on Apply, laid over the image's tiers ([tiers.md](tiers.md#changing-the-ranks-on-your-server), [why-not.md](why-not.md#what-if)). With `--library NAME` the move is for that Managed library only and only it is scored ([tiers.md](tiers.md#moving-a-group-in-one-library-only)). `what-if --place RANK=PLACE --library NAME` (1.1.1) places a whole x265 rank in that library instead (`top`, `with:OTHER`, `slot:OTHER` (1.1.2: OTHER's default score) or `default`, as `rank_places` and the Ladder take it): the rank's files and grabs are scored, and it says how many files reach the library's until score or fall under it ([tiers.md](tiers.md#placing-this-versions-x265-ranks-in-one-library-111)).
- `rename-apply --every-title --only NAME --apply` renames every title in one library (use it once on a rename-only library). `--pause S` (60) waits that many seconds between titles.
- `repair-names [--apply] [--overwrite]` sets a scene name for files whose name can't be parsed (a fallback after the naming fix); `--overwrite` also replaces a scene name the arr already stored.
- `rename-apply --affected --apply` (and `--every-title`) refuses until `--pilot TITLE --apply` renamed a title in that library under the current naming format; check that title in your media server first. A batch (`--affected --limit N --apply`) also needs `--understood`, and N is 10, 25 or 50.
- `restore DIR --apply --understood`: `--understood` says you read the dry run; without it nothing is restored. When the arr refuses to put titles back in the profile they had, the rest is still restored, the titles are named and it exits 1: run it again.
- `plan` ends with a `FILES DEMOTED` block (1.1.1): the files the last `audit` saw, scored under today's formats and
  scores and under the planned ones; a file that would drop into an upgrade target, or that a raised until score
  opens to upgrades again, is listed by library and cause
  with examples. It says how many the upgrade search's guards hold; those still count, since RSS may replace
  them. `apply PLAN --confirm-demotions` is needed when it lists any, or says `NOT CHECKED` (no audit yet:
  run `audit`, then plan again). When the plan turns Upgrades Allowed on in a profile, the block says how many of its
  files stand under its until score, so better releases can replace them. The files of titles it moves out of a profile
  with that off, to one that has it on, are said apart. Both are only said and need no flag.
  `apply` scores them again and refuses a plan whose list differs from what it finds.
  `apply PLAN --confirm-deletes` is needed when `FORMAT DELETES` has a `!!` line.

Instance modes (the page's names first): **Managed** `tiered`, **Managed, own ladder** `ladder`, **Read only** `protect` (add `"rename": true` for a rename-only library) and **Language guards only** `addon` (only adds the language guards); the table is in [install.md](install.md#configuration-files). An `addon` library can also select an opt-in preset pack, `"pack": "uhd"` (2160p HDR / Dolby Vision / Atmos) or `"pack": "anime"` (TRaSH's anime tiers): the tool then adds that pack's TRaSH formats and scores too, through the same plan, apply and verify. Read [the pack notes](tiers.md#4k-and-anime-packs-opt-in) before turning one on. See [docs/diagnostics.md](diagnostics.md). Changes are listed in [CHANGELOG.md](../CHANGELOG.md).

### Formats, scores and groups

- `explain --title A --title B … [--offline] [--fixtures]` explains many releases at once (`--titles-file FILE` reads one release name a line, up to 200); `--offline` uses only this tool's formats (no arr call), `--fixtures` prints entries for `tests/fixtures.json`. With one title it also says whether the release would replace your file (`file` in `--json`).
- `trash-watch` compares your LQ and x264 group lists with TRaSH Guides' current ones: new LQ groups, groups TRaSH tiers that you don't know, and disagreements. A change to a TRaSH format stays in the report, with its date, until the version that brings it. Exit 1 when something is new since the last run. It also watches TRaSH's Bad Dual, LQ title, generated-HDR, upscaled, retag, obfuscated, extras and 3D formats by value: a regex that changes under the same name, a condition added or removed, a file that disappears, a group TRaSH tiers differently, and LQ title rules that catch a group you rank. Deliberate disagreements go in `trash_watch.acknowledged`. NoGroup, which TRaSH lists as LQ, is never reported (`no_group_names` in `data/tiers.json`). A list that can't be read is compared as last read, and with none read the last report stays.
  A group the `LQ titles (block)` format blocks already is no gap. Each row says how many of your files are from the group.
- `profile-templates` (weekly, off until turned on) reads TRaSH's and Dictionarry's quality-profile templates for the **Templates** page, which stages one as a `quality_profiles` entry for one of your profiles (plan → Apply on Changes to apply; scores stay this tool's). The Templates page's **Custom formats** and **Quality sizes** views need no job: they come from the vendored `data/trash-formats.json`. See [docs/profiles.md](profiles.md#templates-from-trash-and-dictionarry).
- `dict-watch` reads Dictionarry's database daily: groups it bans that you rank, groups you list as LQ that it tiers, and changes to its lists (once they hold for two runs). `groups-report` then shows what TRaSH and Dictionarry call each unknown group. It leaves out codec, audio, source and language tags the arr hands over as a group (AC3, BR, ENG) and lists new groups most grabbed first.
  To fix, `/dict` and `/trash` put both guides beside your list: a guide that agrees with you, or two guides that disagree with
  each other, make the row a note with no button.
- `groups-report [--days N]` lists grabbed release groups that no tier, alias or LQ list knows (exit 1 when one is new), with a rank estimated from their grabs when no guide names them ([tiers.md](tiers.md#suggested-ranks)).
- `hygiene-audit` (weekly, off until turned on) lists tags nothing uses, continuing Sonarr series whose next season won't be grabbed (Monitor New Seasons is None, or the latest season is unmonitored, and still lacks episodes, while earlier ones are monitored; ranked by plays) and, per import list, how many titles it added, how many were watched and how many went to Leaving Soon or were deleted (a list is measured through a tag only it applies). It also lists Sonarr series that look like anime (genre Anime, or a tag with "anime" in its label) but are set to Standard or Daily, and, for each 4K library (`"uhd": true`, the uhd pack, or 4K in its name), a 4K / 1080p pairing with the same app's 1080p library (the one marked `"primary"` when there are several; a note says when none is marked or there is no 1080p library): titles in only one of the two, and titles whose profile doesn't fit (the 4K library's stops at 1080p, or the 1080p library's allows 2160p). It only reads: deleting a tag or a list, or changing a series type or a profile, is yours to do in the arr. Findings are on **To fix** (Suggestions, Storage).
- `lidarr-report` (weekly, off until turned on) reads each Lidarr (found by local or ssh discovery) for its quality profiles (allowed qualities, cutoff, upgrades), quality size limits, the Wanted missing and cutoff-unmet totals and artists per quality and metadata profile, and shows them on **Profiles → Lidarr**. GETs only; Lidarr is never written.
- `arr-settings` (nightly, only reads, in Run now) keeps a snapshot of each Radarr and Sonarr's download clients, indexers, import lists, connections, root folders, remote path mappings and host settings under `state/arr-settings/` (one per library, dated copies kept `arr_settings.keep_days`, 30) and lists what changed since the last run, an arr version change included: on **Apps** (Settings changed), on To fix (Suggestions; one that touches a safety rule, such as a Usenet client's Remove Completed/Failed, a root folder, a remote path mapping or authentication, under Problems) for `arr_settings.recent_days` (7), and pushed once (low). A change Optimizearr made itself (an Apps fix, Keep it fixed), found in its own actions journal, is marked `OURS`, filed as fine and not counted. No secret is kept: a field the arr marks private or whose name says password, key, token, user name, cookie or webhook keeps only `(set)` or `(empty)` (a yes/no switch whose name only says hash, such as Reject Blocklisted Torrent Hashes While Grabbing, is compared: it holds no secret); a URL keeps only its scheme, host and port; the host block keeps a fixed list of keys.

### The upgrade search (sweep)

- `sweep` searches four upgrade lanes, each with its own daily share (`sweep.lanes`): x264 files, x265 files well below their profile's best tier (`cf_score`), and the arr's own cutoff-unmet and missing lists. Three fix lanes come after them and are off (0) until given a share: `language` (a file whose name marks a wrong audio language, so a language guard lowers its score), `hdr` (a 4K file hdr-audit flagged, on a 2160p profile that scores a clean HDR release higher) and `badfile` (a file import-check found broken, where the arr would take another copy; the same release back, or 2 empty searches, rests it 90 days). A lane of its own, `own_score` (off, 0), searches files under a score you set, in libraries that keep their own formats. The fix lanes only search, never on a Read only library; a file a search can't fix is listed in `sweep --preview` and `search-report` (`fix_lanes`) for Replace file… on its title page. See [the upgrade search](upgrade-search.md#what-it-searches). Titles that keep finding nothing rest for a while (`snooze_*`). `sweep --preview` shows the plan and the guards without searching; `sweep --probe N` searches N targets interactively and reports what it would grab, without grabbing. It also waits in `quiet_hours` and while a Prowlarr indexer nears its query limit.
  - `sweep.batch` (5) and `sweep.pause` (900): every `pause` seconds it searches up to `batch` titles, taken from the lanes until each lane's daily share is used; with the defaults that is at most 20 searches an hour. `max_searches_per_hour` and `max_searches_per_day` still cap it.
  - `sweep --apply --max-batches 1` runs one batch and stops; `--batch N` and `--pause S` override `sweep.batch` and `sweep.pause` for that run.
  - `sweep.exclude_tags` / `include_tags` (the arr's tag labels, any case): a title with an excluded tag is never searched; with `include_tags`, only titles with one of them are. If they are set and the arr's tags can't be read, that library isn't searched.
  - `sweep.release_grace_days`: a missing movie released (digital or physical) or an episode aired within that many days is left to RSS. The cutoff lane isn't affected.
  - `sweep.seerr_first: true` (with a `seerr` block): approved, still-open Seerr requests go first in the missing lane. If Seerr can't be read the order is as usual; it never changes what is searched.
  - `sweep.library_priority` (1.1.2): `{"<library>": N}`, N from 0 to 9. In each turn over the lanes, a library with a higher N is searched first (every other library is 0); its own order is kept. The other libraries wait in a lane until that one has nothing left there. It changes the order only: the daily and hourly caps, each lane's share and every guard stay as they are. Settings → Schedule's **searched first** sets one library to 1; several libraries or other numbers are set in the config file.
  - Add-on libraries (`mode: "addon"`, such as 4K or anime) get the missing and cutoff lanes, and `own_score` where you set a number, under every guard, once verify has covered them. They have no x264 or cf_score lane: there are no tier formats to upgrade towards.
  - `upgrade-report` and the Upgrades page give each lane's searches and the imports that followed them, with a hint for `sweep.lanes` once a lane has 50 searches.
- **What each search ended with** (1.1.8) is written to `state/search-results.jsonl`, one row a search.
  `result` is `nothing`, `coming` (grabbed, not in yet), `better`, `other` (a file came, but no better; with `up: true` a better one that is still x264, 1.3.0), `lost`
  (failed, or not in after 4 days) or `unknown` (Radarr/Sonarr didn't answer, or it can't be told; `why` says which).
  - A download belongs to the search whose command was running when it was grabbed (`tie: command`), or whose release was
    held back and grabbed within 4 days (`later`). One download counts for one search: another that ran at the same time and
    could have grabbed it too (two seasons, one pack) says `unknown`, not `nothing`. `dl` holds the last 8 characters of each download id.
  - The upgrade search looks every 3 hours, also while it waits or has nothing left to search. Once a day it looks again at
    downloads still on their way or lost. So does `upgrade-report`, also with the search off:
    either is enough. It only reads: one small read a search, and three or four history reads a library each time. No indexer is asked.
  - **The rest counter goes by it** (1.1.9, `snooze_after`): `nothing` and `lost` add one, once a search; `better` clears it
    and ends the rest, also when it comes after one of those; `other` and `unknown` change nothing; `coming` is waited for,
    at most 15 days. After a longer pause of the search its last results still count, with the rest running from the search
    itself. With neither the search nor the report running for days, Radarr/Sonarr forget the command: that search stays
    `unknown` unless something was grabbed.
  - **`upgrade-report` counts the rows** of the last 90 days per library and kind (`results` in `upgrades.json`), for
    Upgrades, Upgrade search and the Estimate. A rate shows only from 50 searches with a known result (`better`, `other`,
    `lost`, `nothing`). Beside it, `x265_swaps`: the x264 files x265 replaced in 30 days, with their sizes before and after
    (`unsized`: those left out because a size isn't known).
  - `why-not --json` and `title-info --why-not` give it beside each search of a title's `history` as `ended` (`result`, and
    `why`, `release`, `files`, `gb`, `gb_was`, `failed`, `old`, `up` where known), and `/api/status` in `recent_searches` (1.2.4). No `ended`: no
    row for that search.
  - The newest row of a search counts (`at`, `instance`, `id` and `season` name it). Rows are kept 400 days, at most
    100,000. Searches from before 1.1.8 have none.
- The `cf_score` lane ranks x265 files by how far they sit below their profile's best tier, whether or not the arr lists them under Wanted → Cutoff Unmet, and searches the biggest gains first (after the titles it never searched: every title gets a turn before a second one) at a few a day.
- `search-report` lists lane use, snoozed titles, titles to give up on (not those unmonitored, gone or skipped by you; one
  title list is read from each library concerned) and why releases were rejected (also the **Upgrade search** page,
  `/search`). `load-report` (weekly, on in a new config, off in an older one until turned on) shows each library's RSS
  load and the idle ones (no grab in 30 days while RSS runs) on **Indexers → RSS load per library**; turning RSS off
  for an idle library is yours to do in the arr (Settings → Indexers → RSS Sync Interval 0).
- `why-not --title NAME [--season N] [--json]` explains why the upgrade search hasn't upgraded or fetched one movie or series: its lane (or the rule that keeps it out: Keep, upgrades off, not monitored, not released, under `cf_score_min_gain`, a lane turned off, x265 files that still score as unknown), what holds it now (snoozed, searched recently, grabbed recently, in the queue, the naming fix), its last sweep searches, the releases the arr rejected and its place in the last saved plan. `Title (2011)` picks one year. It only reads: it uses the same rules as the upgrade search and calls no indexer.
- `sweep` pauses while an Unraid parity check runs (a paused check doesn't count) or an array disk is disabled, and repairs recent imports after every batch: those since its last run, up to 30 days back (`repair-imports --days N` for older ones).
- The upgrade search also waits while half or more of a library's indexers are backing off, and stops for the day at `sweep.max_searches_per_day` (0 = no cap; a new install starts with 150). A search that was sent counts whatever its answer.
- `sweep.max_searches_per_hour` (0 = no cap) is a hard cap per rolling hour, checked with the other guards and before each search; the **Caps** section of **Upgrade search** shows it beside what it counted.
- `sweep.cutoff_season_search: true` makes Sonarr's cutoff lane send one season search per season, also for one or two episodes (without it, 1-2 episodes are searched one by one and 3 or more as a season). The lane always groups a series' cutoff-unmet episodes by season.
- `sweep.recent_release_retry` (off unless set, e.g. `{"hours": 24, "every_hours": 2, "max_per_day": 20}`) searches a missing title released in the last `hours` again every `every_hours`, at most `max_per_day` such retries a day, before `recheck_days` would; an empty search in that window adds no snooze. It goes first in the missing lane, and from 1.3.0 so does a title in that window that was never searched; a run then reads the missing list again about every hour. These searches use the missing lane's own daily share: once that is spent, none is sent. `release_grace_days` still keeps a title out until its grace is over.
- `sweep.skip_file_only` (off unless set; 1.0.10): the x264 and cf_score lanes skip a title the last `audit` found scored down by a file-only format (a format only a stored file can carry, such as an `MP4` one), because the copy a search brings would carry the same penalty and the title would loop. It reads audit's list (`file-only-penalty.json`) as it is, with no `/parse` call: `sweep` and `sweep --preview` say how old the list is (and plainly when it is more than 7 days old), list the skipped titles with the reason (all of them in `sweep-targets.csv`), and say when a library's list hit its 200 rows, so some flagged titles may not be skipped. With no list, or one that can't be read, nothing is skipped and the sweep says so: it searches as before. Off again, those titles are searched from the next run. `why-not` gives the same reason. The tick is on **Settings → Schedule**, the upgrade search's row; an assistant never sets it ([AGENTS.md](../AGENTS.md) rule 8). See [diagnostics.md](diagnostics.md#green-upgrade-arrows-on-a-file-whose-replacement-is-the-same-container).
- `sweep.hold_hdr` and `sweep.hold_lossless` (off; 1.2.9), e.g. `{"radarr-4k": true}`: the cutoff, x264, cf_score and own_score lanes leave that library's files with HDR, or with lossless sound, alone, and files whose picture or sound the arr hasn't read. A season with one such file is held, and its missing episodes are searched one by one. Only `true` counts. The arr can still take a release that comes by on its own, and the fix lanes don't look at these keys.
- **The guards (1.1.1): the upgrade search never makes a library worse than you chose.** Every lane honors the profile's until score (`cutoffFormatScore`): a movie or a season whose target files already score at or above it is held, never searched (the arr wouldn't upgrade it; one under the quality its profile wants goes to the cutoff lane instead, 1.2.9), and a fragmented season never shows a negative gain. The best tier a profile reaches counts your own ranks (`custom_tiers`) too. On top of that, an x264, cf_score or cutoff target is held, and never searched, when any of these holds (each is on unless you set it to `false`; turning one off is yours alone, [AGENTS.md](../AGENTS.md) rule 8):
  - `sweep.respect_blocked`: a file in the season (or the movie's file) carries a format its profile scores at -10000 or lower, or scores -10000 or lower in all. Often a false match: check it first. A file whose block is certain is not held: its stored quality is SDTV or DVD (576 lines or fewer), or its scene or file name says XviD or DivX. Nor is a file whose every block is a name match: `LQ`, `LQ (Release Title)`, `Foreign dub (RU/UA)`, `Polish voice-over (block)`, `AI dub (block)` or `Audio description` (a low-quality group or a dub tag). 3D, Extras, HDR/DV, Hi10P, Suspicious release, the language guards and the edition and Efficient refusals still hold it.
  - `sweep.respect_handpicked`: the file came from a release you picked by hand (the grab's `releaseSource` is `InteractiveSearch`) or from a manual import (an import with no download id). Rss, Search, UserInvokedSearch (the upgrade search itself, or a Search button) and ReleasePush grabs are automatic.
  - `sweep.respect_score_drift`: the file scores more than one tier step (500) lower now than when it was grabbed (the higher of the grab's and the import's `customFormatScore`): the scores moved, not the file (the UTR re-posts of Tigole encodes grabbed at 3,760 that score 650 now). The reason names the episode and its file. When the file's own resolution or codec differs from its release name, it says that instead (1.1.3). For a file you gave the low score (Let the upgrade search replace…), the drop the low score itself makes is left out (1.1.3); any other drop still holds it, and so does every other guard.
  - `sweep.respect_compact_collections`: on a profile that is no Keep, Efficient or Lossless copy, at least 60% of the title's files (else of the season's) are one compact group (the compact, compact2 and MeGusta tiers): that looks intentional. A movie, or a title or season of one or two files, is always "100% one group", so it is held only when its compact file may be a choice: picked or imported by hand, or no automatic grab (Rss, Search, UserInvokedSearch, ReleasePush) is found for it in the history.
  - The hand-picked and drift guards read the arrs' grab and import history (`/history/since`, read only), all of it the first time and only what is new after, kept in `state/sweep-provenance.json` (how far a run that found nothing new has read is in `sweep-provenance-read.json`). On a large library that first read is one big answer per event type (grabs, imports) and can take a minute or more; if it times out, that library's targets are held ("grab history not read") and the next run reads again. A file is matched to its import by its `dateAdded` (within 10 minutes), so a rename doesn't lose it, and never to an import whose file id is another file's (1.1.3: episodes imported seconds apart; the first run after the update reads the history from the start once for these ids). A library whose history can't be read uses what was read before; with nothing read yet, its targets are held ("grab history not read") until it can be.
  - `sweep --preview` lists what would be searched first and, for every held target, the guard that holds it, with counts per guard and per skip reason; `sweep` and `sweep --preview` also write it to `state/sweep-preview.json` (titles and ids, no paths) for the page. `why-not` names the guard too, and `sweep-targets.csv` gives each held row's words in `skip`.
  - A lane whose daily share is spent mid-run waits aside and comes back when its 24-hour window frees a search, so a CLI sweep that runs for days keeps every lane.
- `sweep.lane_exclude_tags` (e.g. `{"cutoff": ["no-upgrade"]}`) leaves titles with those arr tags out of one lane only; `sweep.exclude_tags` still leaves them out of every lane.
- A series' title page has **Skip the whole series** (7, 30, 90 days or for good) next to the per-season skips; it wins while set, and **Stop skipping the series** leaves the seasons' own skips as they were.
- `cross-seed-trigger` lists the torrent imports the upgrade search caused that cross-seed would be asked to search, and sends nothing. With `cross_seed.trigger_after_upgrade` on (off by default), the upgrade search asks cross-seed itself (`POST /api/webhook`, one info hash at a time, at most `cross_seed.max_per_hour`); see [write-gates.md](write-gates.md#download-clients).
- The upgrade search also waits while an arr has a download-client, root-folder or import health error, runs a backup or update, or has many searches queued, and skips titles already downloading. queue-clean removes nothing from a library whose download client is in error.
- `sweep.protected_libraries` lists Read only libraries whose Missing and Cutoff Unmet lists the upgrade search searches anyway, with the arr's own search commands and nothing else (`own_score` too where you set a number; no x264 or cf_score lane, no refresh, no grab, no setting changed). `verify` isn't needed for them; see [the FAQ](FAQ.md) for using only the upgrade search.
- `sweep.skip_guards` (the page's **Settings → General → Safety checks** writes it: **This server has none (the search won't wait for it)**) turns off the cache, mover or parity guard on a server that has none of that thing (no cache pool, not Unraid): list them, for example `["mover", "parity"]`. Without it a local or ssh-discovery connection waits on a guard it can't read, and `doctor` says so. A guard you configured but that can't be read still holds the sweep.
- `sweep.cache_pool` (the SSH connection only) has no default: set it to your download pool's path as the SSH session sees it, for example `"/mnt/downloads"` (`doctor` lists the pools it finds). In the container (local connection) the pool is `connection.cache_pool` instead, its path inside the container (`/host/cache` with the Unraid template). Besides its percent-full limit, the upgrade search also waits when what is still downloading (the queues' `sizeleft`) plus the next batch would leave less than `sweep.pool_margin_gb` (50) free there; `"pool_guard": false` turns that off. It also waits while a library's root folder has less free space than that arr's own "minimum free space when importing" plus `sweep.root_free_margin_gb` (10; the config a new install starts with sets 50): the arr would refuse the imports (`"root_free_guard": false` turns it off). `fleet` warns about the same thing. `sweep.disk_guards` adds disk-fullness checks that work with any connection method.
- **Cloudflare indexers (optional):** with `"cloudflare": {"proxy": true, "solver_url": "http://byparr:8191"}` the container also runs a cookie cache in front of Byparr or FlareSolverr on port 8191; point Prowlarr's FlareSolverr proxy at it. It reuses solved cookies, runs one solve per site at a time and backs off a failing site, and the upgrade search waits during a backoff. It's off by default and needs nothing else. See [docs/cloudflare.md](cloudflare.md).
- With a `tautulli` block (`TAUTULLI_API_KEY` in the environment), or a `jellyfin` or `emby` block whose watch history is on (plays of the last 365 days; with Tautulli too, the latest play wins), the upgrade search searches titles watched in the last 90 days first and never-watched ones last, among the titles it never searched and then among those searched equally long ago; each lane keeps its own order within those groups. Only an order: nothing is proposed for deletion, and the watch data stays in a hashed cache on your server.

### The download queue and clients

### undo-search-run

`undo-search-run --journal=sweep-YYYYmmdd-HHMMSS.jsonl` lists the downloads that upgrade search run started that are
still in Radarr/Sonarr's queue (a dry run: one JSON line, nothing sent), and what it leaves alone and why (finished,
already imported, a grab it can't tie to the run, a Read only library). The page's **Undo this search run…** confirm runs it
with `--apply --understood --only-ids=… --max=N` (at most 25); you don't type that yourself. Each removal is Remove…'s
own: Usenet only leaves the queue, a cross-seed stays in the client, nothing is blocklisted. Undo: none. The gate is
in [write-gates.md](write-gates.md), "Undo this search run…".

### queue-clean

`queue-clean [--apply]` replaces Cleanuparr/Decluttarr-style queue cleaners. How to turn it on:
[queue-cleaning.md](queue-cleaning.md). Settings: `queue_clean` in the config.

- **What it flags:** every stuck download, sorted into
  - malware (an executable inside, from the arr's own warning),
  - fake (far too small, or grabbed over two days before the episode airs with a second sign that it isn't real),
  - not an upgrade,
  - failed import (sample, no video, archive),
  - stalled torrent,
  - slow (off by default),
  - missing files (on), and, off by default, orphan, unmonitored and worse than your file (`policy`), stuck fetching
    metadata and low availability (the full table is in [queue-cleaning.md](queue-cleaning.md)),
  - needs-you (manual import: never removed),
  - early (a movie grab claiming WEB or Blu-ray more than a week before its digital or physical release: reported,
    never removed).
- **When it removes:** stalled, slow and failed imports need `strikes` runs over `min_hours` first; strikes start
  again when a stalled download makes progress. It blocklists and searches again where that makes sense, removes nothing in
  a library where one run would remove more than `max_removals` (25), and journals every removal.
- **What it never removes:** a Usenet download's files in the client. A torrent another torrent shares files with (a
  cross-seed: same path, nested, or hardlinked) stays in the client and only the arr's queue record goes ("kept in the
  client: cross-seeded"); the same holds when the client can't be read. The page's **Remove…** and **Remove and
  blocklist…** do the same.
- **Files in the client:** a removed torrent leaves the client with its files while `queue_clean.remove_from_client`
  is on (the default; Settings → Rules → Queue cleaning rules → **Keep files in the client…**). With it off, only the arr's queue
  record goes. Turning it back on is a red confirm.
- **Flags:** `--preview` is the run without `--apply` with nothing saved (no strikes, no report), ending in one JSON
  line of the downloads it would remove. `--look` reads every queue once and saves the report alone: it removes nothing,
  gives no strike and saves none, so the next run counts as if nobody had looked. Both may also note the file sizes of
  torrents whose files are missing here (`torrent-file-sizes.json`), which saves the next run that reading. A library that doesn't answer keeps its
  last rows, with their time (`kept` in the report). `--apply --only-ids=LIB|ID|CATEGORY,… --max=N --understood` removes only
  those (at most 25), each only if the run still flags it for that category: the Queue page's **Remove the N flagged
  downloads…** ([write-gates.md](write-gates.md#queue-removal-the-pages-bulk-button)).
  `--hold-not-upgrade REASON` lists "not an upgrade" downloads but removes none. With it,
  `--not-upgrade-libs LIB=RESULT,…` (each RESULT `clean`, `edits`, `update`, `move`, `down` or `key`, the last drift's
  result) narrows that hold: a library drift checked clean isn't held, each other listed library is held with its own reason, and every
  library not listed keeps the hold. The service passes both (docs/queue-cleaning.md).
- **Category change** (`queue_clean.change_category: true`, off by default): queue-clean and queue-review also move a
  torrent they keep in the client to its download client's post-import category when the arr's download client has
  one set (`changeCategory=true`), so it keeps seeding outside the arr's category; with none set the queue only
  forgets it. It is off by default because a new category can make qBittorrent's Automatic Torrent Management move
  the files (breaking a cross-seed that shares them) and put the torrent under that category's share limits
  (qBittorrent 5.2+ can Remove, or Remove with content), with no undo. Even when on, the category stays as it is for
  a torrent whose files are shared (or not known not to be), whose Automatic Torrent Management is on while the new
  category saves somewhere else, or when either can't be read; the run says why. The page's Remove… never changes a
  category.
- **Grab loops** (a title grabbed `grab_loop_max` times or more in `grab_loop_days` without an import) say why: what
  took each grab out of the queue (queue-clean or the page's Remove…, by its journal; "marked failed through the
  arr's API by another tool or by hand"; the arr's own failure text), what the arr said while it waited (queue-clean
  keeps the last queue message per download in `queue-messages.json`, for `grab_loop_days`), and one hint (a TBA
  episode title: set Episode Title Required to "Only for bulk season releases" and let no other queue cleaner remove
  it). A loop whose movie or episodes were all imported after its last failed grab, by any download (a season pack
  too), is over and left out.
- **Read only libraries and Lidarr:** Read only libraries are skipped unless named in
  `queue_clean.protected_libraries`; there it may only remove queued downloads. Lidarr's queue is checked too (found
  by the local or SSH connection): malware, stalled, missing files and unmonitored albums; a finished download the arr
  matches to no title (Radarr, Sonarr or Lidarr) is listed as needs-you and never removed, since the queue can't tell
  a deleted title from one never matched. Lidarr 3.1.2 and newer name a torrent in another way: a stalled one is only
  listed, with what the torrent client says. It never applies the video size floor or the video junk rules there. Like
  any Read only library it is report only until `queue_clean.protected_libraries` names it (`"lidarr": false` leaves
  it out).

- queue-clean's stall rules: `metadata_stuck` (magnet without metadata for `metadata_stuck_hours`, 6) and `low_availability` (under one full copy for `low_availability_hours`, 24; listed before it's turned on) are off by default, and `min_hours` (6) is the least either waits; `deleted` is another name for `orphan`; `queue_clean.ignore` holds torrents by tracker, category or tag; `strikes` may be per category (`{"default": 3, "stalled": 5}`); file-name malware patterns come from the pinned `data/malware-patterns.json` (never downloaded), plus your own in `queue_clean.extra_malware_patterns`: up to 100 regexes, each matched case-insensitively against a file's whole base name (as if it ended in `\Z`), checked when the config loads (a bad one stops queue-clean with its name), never fetched.
- queue-clean's slow rules (the `slow` category, off by default): `slow_days` (time left over N days), `slow_max_hours`
  (still downloading N hours after the grab, and needing as long again) and `slow_min_kbps` (an average under N KB/s
  with over 2 hours left). The speed is measured between two runs at least `slow_window_minutes` (60) apart, once for a
  whole season pack; each slow measurement is one strike, and a good one takes them all back. A slow torrent it
  removes is blocklisted and searched again (`slow_blocklist`, on; [how it is judged](queue-cleaning.md#slow-downloads)). While qBittorrent's
  alternate speed limits are on, or it runs at 80% of its global
  download limit, slow strikes pause (`slow_pause_on_limits`, on). `never_above_percent` never strikes a download that
  far along as stalled or slow (a stalled one goes after `give_up_days`, 3, without a new byte; 0 is never), and with it set a stuck torrent below it may go with its unfinished file from qBittorrent's
  incomplete folder ([what it never removes](queue-cleaning.md#what-it-never-removes)); `min_progress_reset_pct` is how much of the size must move before `reset_on_progress`
  starts the strikes again (0: any progress, for a slow one only a good speed; on the page: Settings → Rules → Queue cleaning rules, **Progress to reset
  strikes (%)**). Removal is unchanged: strikes, the dry run, the safety stop.
- `queue_clean.remove_left_behind` (off) lets `queue-clean --apply` delete a stalled torrent it once had to leave in qBittorrent
  ([how](queue-cleaning.md#left-behind-in-qbittorrent)). It is the one thing queue-clean writes to qBittorrent.
- With a `qbit` block, queue-clean reads qBittorrent (it writes nothing there with that switch off): stalls count only when qBittorrent agrees and freeze while it is firewalled or unreachable, or while none of its torrents has a peer or a speed (the internet or its VPN may be down), an executable inside a torrent is malware before import, private torrents and ones below their seed target stay in the client, and titles grabbed 3+ times without an import stop being searched again. See `_qbit_example` in the example config.
- Transmission, Deluge and rTorrent (`transmission`, `deluge`, `rtorrent` blocks) work the same way, beside or instead of qBittorrent, and NZBGet (`nzbget`) beside or instead of SABnzbd in `usenet-audit` and the upgrade search's pause check. Their readers only read, by construction; the torrent buttons and jobs below are off until each client's own switch (the `writes` on its Integrations card; see [the torrent buttons in each client](download-clients.md#the-torrent-buttons-in-each-client)). The torrent clients are tested against live servers ([live tests](download-clients.md#live-tests)); NZBGet is only read and tested against fakes only. A torrent also stays in the client when its files are shared with another torrent (same path, or hardlinked in the torrent folders), or when that can't be checked; without a `path_map` for its client, no torrent leaves the client. See [docs/download-clients.md](download-clients.md).
- `import --from TOOL FILE [--json]` (only reads) reads another tool's settings file (Recyclarr, Configarr, Huntarr (and Huntarr2), NewtArr, NeutArr, Rangarr, Upgradinatorr, Decluttarr, Cleanuparr, qbit_manage, Maintainerr, Janitorr) and prints the matching Optimizearr settings, what it couldn't map and the key, password and address fields it dropped (names only). It writes nothing; Settings → Import settings stages the result. See [docs/import.md](import.md).
- `import-as --instance NAME --download ID [--movie-id N | --series-id N] [--apply]` imports a stuck download as the title you name, when the arr's only objection is the match ("matched by ID", unknown movie or series, unparseable name). Only files of that download, never one in the title's own folder; on Sonarr 4 only as the show Sonarr itself matched (choose another show in Sonarr's own Manual Import). It prints the plan first, with each file of yours the arr deletes to make room (`REPLACES`) and a `KEY`; `--key KEY` with `--apply` stops when anything changed since. Two files for the same film or episode are refused. Anything else (not an upgrade, a sample, no quality) is refused, and Read only libraries are never written. It imports in copy mode (hardlink or copy), so the download stays where it is; a Usenet download is refused unless its download client in the arr has Remove Completed off. The Queue page shows the command under each needs-you download.
- A report whose library doesn't answer (an arr that is restarting) keeps that library's results of the last run, with
  their own time, and its last line names the library: `1 library not read (radarr)`. When none answers it stops and
  changes nothing. This holds for `audit`, `groups-report`, `upgrade-report`, `import-check`, `group-audit`,
  `hdr-audit`, `blocklist-report` and `removal-regret`. `sub-audit` keeps a library's last results the same way.
- `blocklist-report`, `removal-regret` and `torrent-audit` are reports that only read: the blocklist by reason and
  indexer, removals that scored above what came in later for that title (in Sonarr, that episode), with one that has no later copy yet counted apart (the first
  two weekly, on in a new config, off in an older one until turned on, shown on **Queue** as **Blocklist, by reason**
  and **Removals you might regret**; unblocking is yours to do in the arr or with **Unblock…**), and orphaned, bait and
  unlinked files in the torrent folders (`torrent-audit` needs a `path_map` in the `qbit`, `transmission`, `deluge` or
  `rtorrent` block). `torrent-audit` also lists cross-seeded groups, unregistered torrents (the tracker says it's gone),
  orphaned torrents (no link outside the torrent folders, unknown to every arr's queue and history), torrents in an arr
  category that no arr tracks, and client share limits below an indexer's seed target. All of these are reports; nothing
  is removed.
- **Torrent buttons** (off until that client's buttons are on: Settings → Integrations → qBittorrent → **Turn
  qBittorrent buttons on…**, `qbit_writes.enabled`, or the same on the Transmission, Deluge or rTorrent card, `writes`
  in its block; a red confirm; see `config/examples/clients-and-files.json` and
  [download-clients.md](download-clients.md#torrent-jobs-and-buttons); what each client can't do is in
  [its table](download-clients.md#the-torrent-buttons-in-each-client)):
  - **What torrent-audit lists for them:** torrents done seeding (their ratio or time goal met, not in any arr's
    queue; for a tracker in `qbit_writes.seed_goal_and`, or every private torrent with `"private"` there, ratio AND
    time; a torrent qBittorrent gives no goal uses its indexer's seed settings in the arr, found through the grab's
    history, and is never done when none is found), unregistered ones, unwanted files (samples, .nfo, .exe…) and
    torrents to tag by tracker or as obsolete. A row with files to skip gives the size of those files, not the torrent's.
  - **The buttons** (To fix → Storage ideas → *Torrent clients: torrents to tidy*): **Remove N torrents…** and
    **Remove with files: N torrents…** for torrents done seeding, **Remove…** and **Remove with files…** per
    unregistered torrent, Skip unwanted files, Tag by tracker, Tag obsolete, Recheck, Seed without limit (private torrents a
    ratio or time limit would stop early: the ratio, seeding-time and inactive limits to none; Undo only where no arr could then remove the torrent)
    and Undo, each after a confirm page, at most `max_per_confirm` (20) torrents at a time.
  - **Removing unregistered torrents** waits `qbit_writes.unregistered_wait_hours` (24) after a torrent is first seen
    unregistered, and holds every torrent of a tracker while more than `qbit_writes.unregistered_outage_share` (0.3)
    of its torrents say unregistered at once (an outage, not a removal); both are checked again at send time.
  - **Remove with files…** deletes a payload only when no other torrent shares it and no file has another hardlink (an
    imported copy); its confirm has a red banner and a tick box. With the quarantine on (`quarantine.enabled` and its
    `roots`), it removes the torrent only and moves its files into the quarantine instead
    (`qbit_writes.remove_files_to_quarantine`, unset = on; `false` = qBittorrent deletes them): Undo on To fix moves
    the files back, the torrent can't come back, and Empty expired… leaves them: no kept copy of them is on record, so you delete them by hand.
  - **Space freed:** the **Replace file…**, **Delete this copy…** and Leaving Soon **Delete ticked…** confirms say how much space the delete really frees: a
    file with another hardlink (a torrent still seeding, a copy in another library) frees nothing, and without
    `storage.path_map` or a current read it says unknown.
  - **What they send:** in qBittorrent `torrents/delete`, `filePrio`, `addTags`, `removeTags`, `recheck`,
    `setShareLimits` and `setCategory`, and the matching calls in the other clients
    ([write-gates.md](write-gates.md#download-clients)), each journaled first; mover-pause and space-pause add stop
    and start. The buttons are never scheduled; the scheduled jobs that write to the torrent clients (`qbit-tag`, `qbit-signals`, `qbit-category`,
    `space-pause`, `mover-pause`) are below, each off until you turn it on.
- `qbit-tag [--apply]` adds each torrent's missing tracker tag in qBittorrent and Transmission (Tag by tracker on a schedule: the tracker's host only, newest first, at most `qbit_writes.max_per_confirm` a run; it never removes a tag). Without `--apply` it prints what it would tag; `--apply` needs a torrent client's buttons on (`qbit_writes.enabled`, or `writes` in its block), and the service passes it only when `service.jobs.qbit-tag.apply` is true too. Off by default; each run is one Undo on To fix. See [download-clients.md](download-clients.md).
- `qbit-signals [--apply]` tags dead torrents (no seeders, or unregistered, for `checks` runs in a row), ones with no library hardlink (noHL) and ones whose trackers all fail, in qBittorrent and Transmission (`qbit_writes.signals`). Tags only: it never removes a torrent, a tag or a file. Report only until `service.jobs.qbit-signals.apply` and a torrent client's buttons (`qbit_writes.enabled`, or `writes` in its block); each run is one Undo on To fix.
- `qbit-category [--apply]` moves finished torrents no arr still queues from one category to another (`qbit_writes.category_moves.rules`), never a cross-seed's shared files; the category (a label in Deluge or rTorrent; Transmission has none) must exist. Report only until `qbit_writes.category_moves.enabled`, a torrent client's buttons (`qbit_writes.enabled`, or `writes` in its block) and `service.jobs.qbit-category.apply`; each run is one Undo on To fix.
- `space-pause [--apply]` stops downloading torrents while free space is under `qbit_writes.space_pause.pause_below_gb` and starts exactly those again above `resume_above_gb` (or at the next run after `qbit_writes.space_pause.enabled` is turned off; turning the job off on Schedule leaves them stopped). Off by default; without `--apply` it prints what it would do. To fix offers **Start the torrents paused for low space…**.
- `mover-pause [--apply]` stops the seeding torrents whose files are on the Unraid cache shortly before the mover's start and starts exactly those again once the mover is done (`qbit_writes.mover_pause`). Off by default; without `--apply` it prints what it would do. To fix offers **Start the torrents paused for the mover…**. See [download-clients.md](download-clients.md#mover-pause-unraid).
- **Force import…** on the Queue page, for a download the arr blocked only as a sample or as matched by id: the confirm page lists each file and the title the arr matched, then the arr imports it in copy mode (the download stays). When the library has a file already, the page names it: the arr deletes it first. A "sample" is refused there, since a broken download is called one too. Refused on Read only libraries, and for a Usenet download unless its download client in the arr has Remove Completed off. Undo: none (delete the file in the arr).
- **Import this edition…** (1.3.0) on the Queue page, for an album Lidarr didn't import because it expects another edition. The row says which edition the download is, when exactly one that Lidarr knows has exactly its tracks. The confirm page lists each track; then Lidarr gets that edition and imports the files in copy mode (the download stays). Refused when Lidarr has files for the album already. Undo: none. Ticking Automatically Switch Release for an album in Lidarr (the album → Edit) lets Lidarr do this by itself.
- `queue_clean.strike_rules` (strikes and hours per private/public tracker and new/upgrade, first match wins), `queue_clean.ignore_clients` (the arr's download-client names never touched) and `queue_clean.quiet_hours` (`HH:MM-HH:MM`: the scheduled run removes nothing then) tune queue-clean.
- `storage-audit` says, for each file stored twice (on To fix's stored-twice rows), why it isn't hardlinked: library and download on different file systems or mounts, the arr set to copy, a Usenet download, a file rewritten after import, no import in the arr's history, or another download imported it.
- `torrent-audit`'s **seed value** (report only): per finished torrent, the GB uploaded per GB it holds and per month since it finished, and the days since it last moved. Torrents idle 30+ days and uploading under 0.05 GB per GB a month are listed on To fix; check the tracker's rules before removing any.
- `usenet-audit` checks SABnzbd (a `sab` block and `SAB_API_KEY`): paused (and the free space), failed downloads grouped by reason, downloads stuck in post-processing, downloads completed but never imported by an arr, arr queue rows stuck on import, SABnzbd's warnings and Direct Unpack. It also reports dead posts: a queued download missing more than 10% of its articles (SABnzbd) or below its critical health (NZBGet), the download at the head of the queue not moving for 45 minutes, and SABnzbd's *Abort jobs that cannot be completed* (`fail_hopeless_jobs`) when it is off. Report only: nothing is removed or blocklisted. With a `sab` block the upgrade search also waits while SABnzbd is paused or can't be read (`sweep.sab_guard: false` turns that off); with an `nzbget` block the same holds for NZBGet. Nothing in SABnzbd or the usenet folders is ever changed. While a library can't be read, completed downloads are not called never imported.
- `scorecard [--days 30] [--no-prowlarr]` (only reads; the **Indexers** page at `/indexers`, Sundays; `--no-prowlarr`
  skips reading Prowlarr) follows every grab of the last 30 days to its import, failure or queue-clean removal. Per
  indexer and per release group it shows the share imported, hours to import (median and p90), x265 share and removals
  by cause. It suggests Prowlarr priorities from 10 (best) to 40 (worst), only for an indexer with 50 finished grabs and
  a difference that is more than chance (none when Prowlarr counted over 5 times the grabs the arrs recorded), and
  prints them as steps; nothing is changed in Prowlarr. Groups that queue-clean keeps removing as fake, malware or
  unimportable go to **To fix**, with a **Stage: block this group** button. Failures another tool marked with no reason
  (Cleanuparr) never make a group a candidate. Below that, Prowlarr's own counts per indexer for the same window:
  average response time, queries, RSS polls, grabs and failed share, flagged slow (average over `fleet.slow_indexer_ms`,
  default 3000), nothing grabbed (queried, nothing grabbed), failing (`fleet.failing_indexer_share` of queries failed,
  default 20%) or backed off by Prowlarr. With a `cloudflare` block, Cloudflare cache hosts in backoff or bypass show
  next to the indexer whose URL they match. If Prowlarr can't be read the scorecard says so and carries on.
  For each torrent indexer it also counts the stalled grabs: removed by queue cleaning as stalled or stuck on its metadata, or listed as such in its
  last report with all their strikes. It says when queue cleaning only reports, never ran or couldn't judge. Beside them it shows the Minimum Seeders set in each
  library (from `/indexer`; only the name and that number are kept). Nothing is changed.

### Files and storage

- `integrity-scan` (only reads; job off by default, Run now works) runs `ffprobe` on library files. Needs `storage.path_map` (Settings → General → **Folders**). The image includes ffmpeg; elsewhere, without `ffprobe` on PATH, it says so and does nothing.
  - **Which files:** `integrity_scan.files_per_run` (200) not-yet-checked files a run, remembering each by path, size and mtime. New imports go first (newest `dateAdded`, else mtime), and with the job on, an arr Download webhook queues a run.
  - **A run that can't read everything loses nothing.** A library that is down, left out with `--only`, or whose folder isn't mounted ("folder not readable") keeps its results, and its bad files stay listed with the date they were found. So does the whole report when a parity check stops the run.
  - **What it flags:** files that have no duration or report decode errors, in To fix → *Files that won't play · integrity scan*. With `integrity_scan.decode_seconds` N (0, off), each file that probes clean also has its first and last N seconds decoded by `ffmpeg` (an argv list, `-protocol_whitelist file`, a minimal environment, the job's timeout); the end catches a copy cut short. Known-harmless stderr lines (Dolby Vision side data, subtitle streams it can't size, chapter quirks) never count, and a timeout or an ffmpeg that can't run is "couldn't check", never corrupt.
  - **A file that won't open** is "couldn't check" too, since it may be the disk. When Optimizearr can read it and `ffprobe` said on two
    nights in a row that it isn't a video, the row says "won't open, two nights in a row": look at it yourself. No Replace button.
  - **Files that couldn't be checked** come after the ones never tried, with a tenth of each run, or what the others leave.
  - **Once a week every file is looked at on the disk.** In between only new files, files the arr lists differently and files not
    checked yet, so a file changed outside the arr is noticed up to a week later.
  - **Old files read again** (1.3.0): `integrity_scan.recheck_per_run` N (0, off): when a run has room left after the files not checked
    yet, it reads up to N of those read longest ago again (at least a week ago), and compares 16 samples of 64 KB with the first time.
    `CHANGED ON THE DISK` has the same size and date and other bytes. Only reads; samples miss most small damage.
  - **Replace file…:** deletes the file through the arr, then searches. Its replacement is probed first when it arrives and the result shows as `REPLACEMENT` (ok, fails too, or no replacement within 30 days; for an episode only a new file of that same episode counts); a replacement that fails too is back on To fix. With `integrity_scan.replace_corrupt: true` (off by default) the row's **Replace file…** is one danger confirm that deletes the file through the arr and searches for its movie or the episodes it held, checking the scan's finding again right before the delete; it is refused on Read only libraries and for files in Usenet folders, and the undo is the arr's Recycle Bin (the search can't be taken back). See [write-gates.md](write-gates.md#files-on-disk).
  - **Tracks:** the same ffprobe call keeps each file's tracks (`-show_streams`): `import-check` then judges the audio a player starts with by the default-flagged track rather than the first, and the scan sums files with only image subtitles (PGS, VobSub) and Dolby Vision profiles (profile 5 has no HDR10 fallback).
  - **Lidarr:** with `integrity_scan.lidarr: true` it probes Lidarr's track files too (found by the local or SSH connection, GETs only; every `.flac` with `-count_packets`, so a track whose frames can't be read fails, not only one whose header is broken); a failing track is listed with no button: delete it in Lidarr.
- `import-check [--days N]` lists files whose media info says they are broken: empty (0 bytes) or far too small to be the title, far shorter than the title, no audio, a bitrate far too low, or a resolution below their label. A file far shorter than the title is judged against the episode's own runtime when Sonarr keeps one (else the series'), and a second measurement of the same file can clear it: integrity-scan's ffprobe duration (same size), or the duration Plex, Jellyfin or Emby read in the last `plex-check` / `media-check` run after the file was added. When that reads the file full length, the row is filed under To fix's *Filed as fine* with the measurement ("Plex reads 21:30; the arr's stored runtime looks wrong"): Rescan files on its title page updates the arr. It also flags audio: no track in the title's original language or `import_check.languages`, or a dub as the first track. Commentary tracks don't count, a subtitle file beside the video counts as a subtitle, and a creole tag (`cpe`) is reported as a wrong tag. For the files it would list it reads the tracks once with `ffprobe` (when installed and `storage.path_map` is set; at most 300 files and 10 minutes a run, never during a parity check; kept in `import-probe.json`), so it knows which track plays first; without that the row says it wasn't checked.
  With `import_check.library_language` (`{"radarr": "German"}`; one language per library, none at first) a whole run also
  counts the files that have that language, lack it or can't be told, and lists the titles that lack it, in
  `state/language-list.json`. It searches for nothing and flags nothing. A `--days` run leaves the list alone.
- `repair-quality [--apply] [--only NAME] [--undo JOURNAL]` finds files the arr holds as Remux-1080p/2160p that are
  encodes (the codec reads x264/x265, or the scene name or original path exists and has no "remux"; a group in an
  encode tier only adds to that, never alone) and lists each with the quality it should be (Bluray, or WEB when the
  source says so). Without `--apply` it sends nothing. With `--apply` it reads each file again, sets its quality alone
  through the arr's file editor (the revision kept), then renames just those files; each file is journaled first.
  `--undo JOURNAL` (a dry run first, then `--apply`) puts back only files still at the quality the run set. Read only
  libraries only report, and so do rename-only ones not listed in `quality_repair.rename_only_libraries`. The sweep
  checks recent imports after each batch and fixes them only with `sweep.repair_quality: true` (off by default).
  To fix shows them as **Encodes Radarr/Sonarr holds as Remux**, with **Fix the label…**
  (`--page --file=LIB:FILE:QUALITY`, at most `--max` 200 files, `--apply` only with `--understood`; the last line is
  JSON for the page).
- `relabel-replace [--reason first-track|no-language|small] [--file LIB:FILE:LABEL:REASON ...] [--only NAME]
  [--apply --understood] [--undo JOURNAL]` finds files labeled `LEGACY264`, `LEGACY265`, `LEGACY264HQ` or
  `LEGACY264LO` that a new copy would fix: `first-track`, the first (or default) audio track is a language you don't
  want while a wanted one (`import_check.languages`, English by default) is in the file; `no-language`, no track in a
  wanted language (as import-check reports it); `small`, a `LEGACY265` file far smaller than the library's other
  `LEGACY265` files (group-audit's rule, below: under 0.4 × what is usual for files like them). It lists each with its
  reason and the label it becomes: `LEGACYREPLACE`, scored 100, so the upgrade search replaces it with a new copy. A
  remux, a title or season that isn't monitored, a profile with upgrades off, and every file of a library whose arr
  doesn't have the `Legacy import (replace)` format yet (run plan and apply first) are left as they are,
  with the reason. Without `--apply` it sends nothing; `--apply` needs `--understood` (the confirm page's tick box),
  reads each file again right before its write, changes the release group alone (no search, no rename, no delete)
  and journals it first, with the reason (`journals/replace-label-….jsonl`). At most 200 files a run. Read only and add-on libraries are
  never changed. The dry run also names each file a guard of the upgrade search would still hold after the press, with
  why (1.1.3; `relabel-real` too). `--undo JOURNAL` (a dry run first, then `--apply`) puts back each label still at `LEGACYREPLACE`. On the
  page it is To fix → Audio language and Files far smaller than usual: **Let the upgrade search replace…**, its undo **Undo this run…** on Activity
  log → Undo.
- `relabel-real --file LIB:FILE:REASON:GROUP ... [--apply --understood] [--undo JOURNAL]` (1.0.8) does the same for
  files with a real release group, for two reasons: `dubbed` (the title was first made in one of the subtitle check's
  languages, `sub_audit.languages`, and no audio track is one) and `no-subtitle` (a title first made in another
  language, no audio or subtitle in yours, and no external one Bazarr knows). It takes only the files named (never a
  whole library), lists the release the arr's history says each came from, and leaves out what relabel-replace leaves
  out, plus a file that already scores at or under the low score. `--apply` needs `--understood` and
  `sub_audit.low_score_real_groups: true` (off by default; Settings → Rules → Subtitle check turns it on), at most 50
  files a run, journaled in `journals/replace-real-….jsonl`; `--undo JOURNAL` puts each file's old release group
  back exactly. Read only and add-on libraries are refused. On the page it is To fix → Dubbed and Subtitles: **Let
  the upgrade search replace the dub…** / **try another copy…**.
- `fix-resolution-label [--file LIB:FILE:QUALITY:WxH ...] [--only NAME] [--apply --understood] [--undo JOURNAL]`
  finds files the arr labels 2160p whose measured video is smaller (under 3000 wide and under 1700 high, such as
  1920x800) and lists each with the label it becomes: the same source at the measured size (1800 wide or 1000 high
  and up is 1080p, 1200 wide or 700 high and up is 720p, else 480p), from the arr's own quality list. A file whose
  source has no quality at that size, a 4K frame, or a file with no measured resolution is left as it is, with the
  reason. Without `--apply` it sends nothing; `--apply` needs `--understood` (the confirm page's tick box), reads each
  file again right before its write, sets the label alone through the file editor (no rename, no search) and
  journals it first (`journals/res-label-….jsonl`). At most 200 files a run. `--undo JOURNAL` (a dry run first, then
  `--apply`) puts back each label still as the run set it. Libraries: repair-quality's rule (Read only libraries are
  left alone; a rename-only one only when `quality_repair.rename_only_libraries` lists it). On the page it is To fix →
  4K HDR's **Set to 1080p…**.
- `relabel-files --library NAME --stored GROUP --found GROUP [--max N] [--apply --understood]` sets the stored
  release group of files group-audit found stored wrong (at most 200 a run; `--understood` is the confirm page's tick
  box) and journals each; `undo-labels JOURNAL` puts them back. On the page it is To fix's **Relabel…**.
- `legacy-groups [--only NAME] [--minutes 30] [--again]` (only reads) looks for the real release group of files with a
  legacy label (`LEGACY264`, `LEGACY264HQ`, `LEGACY264LO`, `LEGACY265`) or no group stored. It reads what Radarr and Sonarr
  recorded about each file: the scene name, the original path, and the import, the grab and the renames in its history.
  Read only libraries are left out, and `LEGACYREPLACE` is never looked at.
  - A group is **sure** only when a record belongs to this very file, the codec and resolution in its name fit the video,
    and no other record names another group. An import counts by its file id, a grab by that import's download, and a
    rename when it came after the file was added and leads to the name the file has now.
  - Re-post tags, words such as `NoGroup` and pieces of the title are no group. The encoders of one crew count as one
    group (`Celdra` and `QxR`). A name found only inside the video file is never used.
  - A group no rank knows is listed as sure, but it can't be offered for a change.
  - It stops after `--minutes`, and the next run goes on. What it found stays while the file is the same (`--again` reads
    everything again). The report is `<state_dir>/legacy-groups.json`. History rows hold download links with keys, so none is saved.
- `legacy-relabel --library NAME --list safe|lower [--files ID,…] [--apply --understood]` gives files the group `legacy-groups`
  found, and the name that goes with it. Without `--apply` it only lists each file: name, group and score, now and after.
  - `safe` holds files whose score doesn't drop. `lower` holds every file that scores lower afterwards. One under the score where
    upgrades stop can then be replaced by a new copy.
  - At most 200 files a run. The first run in a library does one title. Look at it in your media server, then add `--checked`.
  - Each title is one step: the group, then the name. If anything is off after that, the title gets its old group and name back, and the run stops.
  - `--finish` finishes, or puts back, only what a run that was cut off left halfway. Any other run does that first too.
  - `--undo JOURNAL` (a dry run first, then `--apply --understood`) puts back the old group and name. The journal is
    `journals/legacy-group-….jsonl`. On the page it is To fix's **Give the real group…**.
- `upgrade-report [--days 30] [--loop-min 3]` pairs every import with the file it replaced and scores both with the current formats: what upgraded, what went down, rank moves, and titles that loop (imported `--loop-min` (3) or more times, a lower score, x265 replaced by x264). Exit 1 when it finds any.
- `storage-audit` (only reads, Read only libraries too) lists the same movie (tmdb id) or series (tvdb id) with files in two libraries, with both paths and sizes (a 4K library next to a 1080p one is listed apart as expected 4K copies; one file that both libraries list says so and is no second copy), and each library's GB by codec and by profile variant. With a `storage` block (`path_map` from the arrs' paths to the same folders here, mounted read-only) it also walks the root folders for video files no arr tracks (50 MB and up; sample, trailer and extras folders left out) and says of each one whether an arr keeps another copy of it (`why`: `second` only when its own name proves the same movie or episodes in the same cut, and `kept_files` are on the disk, else `not-matched` or `no-title`: maybe your only copy), finds library files with one link while a torrent of the same name and size exists in `torrent_roots` (default: `qbit.path_map`'s folders), and measures each recycle bin. It never deletes, moves or renames anything, never walks the Usenet `complete/` and `incomplete/` folders (nor the folders `sab.path_map` or `nzbget.path_map` point at), walks nothing during an Unraid parity check, and stops after `max_files` files (500,000). Writes `<state_dir>/storage-audit.json`; exit 1 when it finds duplicates, untracked or unlinked files.
- `hdr-audit` (only reads, Read only libraries too) lists each 2160p library's HDR types and flags Dolby Vision with no
  HDR10 fallback, groups TRaSH lists for generated DV/HDR10+, SDR at 2160p, and a file labeled 2160p whose video isn't
  4K (under 3000 wide and under 1700 high, such as 1920x1040; `fix-resolution-label` sets its label). On To fix the SDR
  and generated-HDR ones are notes, and a file whose name says SDR or upscaled stays in the report (`sdr`) but isn't
  listed there; the `hdr` lane reads the report as before. `group-audit` finds files whose name ends in a known group
  the arr didn't store (fix with `repair-names` or `group_relabel`), and groups stored as `10bit-NAME`. It also lists
  files under 0.4 × the usual GB/h of files like them (same group, resolution and codec, at least 5 files):
  - the same show's own files, and the group's files of the same kind (animation and live action apart, from the arr's genres
    or series type; at least 3 titles). With both, the smaller norm counts. A live-action show that is small as a whole
    (under 0.3 × its group's norm) is measured by its group's.
  - An untouched WEB-DL and a title on an Efficient profile are measured by their own show only.
  - Season 0 and videos under 15 minutes are left out, and a file with no fair norm isn't listed.
- **Quarantine** (off until `quarantine.enabled` is true; the guide is [storage.md](storage.md)): untracked library files and orphaned torrent-folder files get a Quarantine… button that moves the file (a rename on the same disk; never a copy or a delete) into `<root>/.optimizearr-quarantine/<YYYYMMDD>/`, with Undo. It refuses the Usenet complete/incomplete folders, anything outside the media roots, folders, symlinks and files an arr or a torrent still uses. The media share is mounted read-only by default; to use it, set the Unraid template's *Media share* (`/host/media`) Access Mode to Read/Write (with compose, drop `:ro`). To fix says so when the mount is read-only.
- **Storage page** (`/storage`, Library in the sidebar; only reads): **Space hogs** lists every library file from the
  weekly `storage-audit` (which also saves `storage-files.json.gz`, from the reads it already makes): largest files,
  most GB per hour of run time, or files not in x265 yet, by library and sortable, each linked to its title page with
  **Stage: Efficient (prefer smaller)** where that library takes it, under one bar per library. **Free up space** adds up what
  could come back from the saved reports, and has no button that changes anything. **Copies side by side** puts a title kept in more than one
  library (same TMDB or TVDB id, 4K copies included) in columns: library, quality, codec, resolution, HDR, audio, size,
  custom-format score and path, with the usual **Delete this copy…** for a movie (one file through the arr, then
  unmonitored there; asks first); a series pair links to the title and to Sonarr, where a series is deleted. **Integrity scan** shows how much of each library `integrity-scan` has checked. **Quarantine** lists each
  `.optimizearr-quarantine/<date>/` folder with its age, file count and size, and the files.
- **Empty expired…** (off until `quarantine.cleanup_enabled` is true): on Storage → Quarantine, permanently deletes
  quarantined files whose dated folder is older than `quarantine.expire_days` (30; at least 7). A danger confirm lists
  each file and says it can't be undone; you tick the box; at most `quarantine.max_per_confirm` files a press; every
  file is checked again right before it is deleted (still in a dated quarantine folder of a media root, no symlink, not
  in a Usenet folder, past its expiry, and the copy the library kept still there; not known is a no). Empty folders left behind are removed. Never scheduled.

### Media servers and Leaving Soon

- `plex-check` (only reads; with a `plex` block and `PLEX_TOKEN` in the environment, never Plex's own Preferences.xml) compares the arrs' files with Plex: files Plex doesn't have, Plex paths no arr has (an old name after a rename), movies with several versions (and which films their files are: two films joined into one are both yours), unmatched items, and items that were watched and no longer are (in none of its libraries). Run it before and after `rename-apply --pilot`. A lost watched mark stays listed until the title is watched again, is gone from the server, or you hide it. Unmatched items are counted only in movie libraries that share a folder with Radarr, so home videos aren't. A library whose titles or folders couldn't be read is named as not read and keeps its last results. Weekly in the container; results go to **To fix**. It never asks Plex to scan.
- **Upgrades stay out of Recently Added.** When Radarr/Sonarr replace a file with an upgrade, Plex resets the item's "date added", so old titles jump to the front of Recently Added (the upgrade search upgrades hundreds). Two commands fix that, for the Plex libraries named in `plex.sections` only:
  - `plex-snapshot` (only reads) records every movie's and episode's date added by external id (tmdb/imdb; the show's tvdb id plus season/episode) in `<state_dir>/plex-addedat.json`, keeping the earliest date it has seen.
  - `plex-addedat [--days N] [--apply]` finds upgrades in the last N days (default 2) in the arrs' history (a file deleted with reason Upgrade, paired with the import that replaced it; Read only libraries' history is read, nothing is written to any arr) and puts the original date back: the snapshot's, else the earliest import before the upgrade, else Radarr's `added` (Sonarr: the later of the series' `added` and the episode's air date); a date before 2000 or not before the upgrade is never used. It is never later than Plex's current date, skips items whose Plex date already predates the upgrade (Plex kept it), matches Plex items by external id only, locks the field (as python-plexapi's `editAddedAt` does), reads each edit back and journals it. A title that was newly added is never touched. Dry run without `--apply`. Undo: `plex-addedat --undo <journal> --apply` (only items still at the value it set; the hourly job then leaves them alone until they are upgraded again). If an arr's history can't be read, or an instance that feeds a listed section is down, those items are skipped, never given a weaker date: the run ends with exit 1 and the next one looks back far enough to pick them up. Two runs that write (`--apply`, `--undo --apply`) never overlap: a second one stops with nothing changed.
  - `plex-addedat --include-renames` (off by default; the container's hourly job doesn't pass it) also takes the files the arrs renamed in the window (Radarr `movieFileRenamed`, Sonarr `episodeFileRenamed`), for when `rename-apply` renamed many files and Plex took some as new. A renamed item gets its date back exactly as an upgraded one does (same rows, dry run, read-back, journal and undo; rows say `renamed`), and only when Plex's current date is newer than the rename and later than the original. Rename history that can't be read makes the run exit 1 and keeps its last good run where it was. After a big `rename-apply`, run `plex-addedat --include-renames --days N` once by hand, read it, then add `--apply`.
  - In the container both are off until you turn them on: `plex-snapshot` nightly (01:30, before Plex's own maintenance), `plex-addedat --days 2 --apply` hourly; after an outage it looks back to its last good run (at most 30 days). To catch up on what an earlier sweep upgraded, run `plex-addedat --days 10` once by hand, read it, then add `--apply`. Multiple editions of one movie in one Plex library share a tmdb id; the snapshot keeps the earliest date between them.
- **Jellyfin and Emby** (a `jellyfin` and/or `emby` block, see `config/examples/media-servers.json`; the key in `JELLYFIN_API_KEY` / `EMBY_API_KEY` or saved on Settings → Keys (or in the integration's card), never their own config files). The page's **Jellyfin** and **Emby** tabs under Media servers (`/media?server=jellyfin`, `?server=emby`) show all of this:
  - `media-check [--server jellyfin|emby]` (only reads, weekly) is `plex-check` for them: arr files the server doesn't have, paths no arr has, movies with several versions, unmatched items, and items watched before but not now. Findings go to **To fix** (the media server area), and the report to `media-check.json`.
  - `media-snapshot` and `media-addedat [--days N] [--apply] [--undo JOURNAL]` are `plex-snapshot` and `plex-addedat` for them: an upgraded item gets
    its original `DateCreated` back (snapshot, else history, else the arr's added date), matched by provider ids only, also when the new file's own
    time, which they use as the date, is older than the upgrade (only when the snapshot has an earlier date), never later than now, written as the
    item's own record with only that field changed, then read back. Every write is journaled (`<server>-addedat-*.jsonl`); `--undo` puts the old dates
    back (dry run first). Both jobs are off until you turn them on. A row on the page has **Put the date back…** for one item (it asks first).
    Jellyfin and Emby can't lock DateCreated: a full metadata refresh may reset it, and the next run fixes it again.
  - **Leaving Soon** works on them too: give a library `"server": "jellyfin"` or `"emby"` in `leaving_soon.libraries`. Their collections are server-wide, so there is one collection per server. The same rules and the same unmonitor-through-plan step; it never deletes an item or the collection.
  - **Watch history** comes from the server's own played state (each user's), with no Jellystat. It feeds `watch-audit` and Leaving Soon (for every library, whichever server it is on) next to (or instead of) Tautulli; `"watch_history": false` turns it off for `watch-audit` and for Leaving Soon's libraries on another server (it always reads the plays of a library on that server). Only hashed keys and counts are cached, never titles or user names.
- `watch-audit [--show N]` (only reads; needs the same `tautulli` block, or a `jellyfin` or `emby` block whose watch history is on) turns watch history into storage advice for tiered libraries (with Tautulli all of its history is read, and nothing is called unwatched for longer than that history goes back; plays are matched by title and, with a `plex` block, by the Plex item that has the title's TMDB or TVDB id; a title the connected media servers don't have under that id is not called unwatched, and nothing is while a connected server's plays aren't read; with Tautulli alone they go by name only, and the report and To fix say so): **Efficient** for titles in a Standard or Lossless profile not watched in `watch_audit.unwatched_days` (730) and above `min_gbh` (4 GB/h), with the GB an Efficient copy at `efficient_gbh` (1.5 GB/h) would give back, biggest first (a file already at Efficient's until score and the quality cutoff would not be replaced, so it counts for nothing, and a title with only such files is left out); **Keep** for titles played `rewatch_plays` (3) times or more that aren't in Keep or Efficient (profile or overlay list) and whose copy an upgrade could still replace (monitored, upgrades on, not yet at the until score and quality cutoff); and **transcoded 4K** for titles in a 4K library that Plex had to transcode and that have no copy in a 1080p library of the same app. Tautulli is asked whether the picture was converted in those plays (`get_stream_data`, at most 100 a run): a title with only its sound converted is left out, and when it isn't known the row says to look in Tautulli first. It also lists the 4K copies nobody played while a good HD copy with every episode stays (720p or more, no cinema recording or screener; `uhd_unplayed` in the report, for Storage → Free up space; they don't change the exit code). It never deletes media and never changes a profile or overlay.json: the suggestions go to `<state_dir>/watch-audit.json` (instance, id, title, year, tmdbId/tvdbId per row). A show's plays are its finished episode plays divided by the episodes played. Exit 1 when there is a suggestion. Read only and own-ladder libraries get none (a 4K library is only read). The play counts sit in a hashed cache like the upgrade search's. **Your own rules:** `watch_audit.variant_rules` is a list (at most 20) of `{"name", "when", "stage", "libraries"}`: `stage` is `efficient` or `keep`; `when` holds one or more of `unwatched_days`, `min_gbh`, `max_gbh`, `min_gb`, `plays_min`, `plays_max` and, since 1.3.0, `ended` (`true`: a series that has ended, `false`: one that goes on; a movie never matches), `codec` (such as `"x264"`: every file has it) and `added_before` (a date such as `"2024-01-31"`: in the library before that day, UTC), and every one must hold. What isn't known of a title never matches; `libraries` (optional) names tiered libraries. Each match is a `rule` row (the rule's name, the variant). `plays_max` and `unwatched_days` leave out a title whose plays aren't known. A title already in that variant, or in Keep for an Efficient rule, is skipped. The config check refuses an unknown key, condition or library, a Read only library, `plays_min` above `plays_max`, and `plays_min` with `unwatched_days`. Rules only list: To fix offers **Stage these N as Keep/Efficient** (pending overlay.json, at most 50 a press), and nothing changes until plan and apply.
  - Since 1.3.0 it also lists monitored shows with files from the last 90 days that nobody has played since the first of them came in, 30
    days ago or more (`quiet` in the report), requested titles never played, choices worth a second look, and x265 beside x264 plays for each
    player (`players`). These only show: they don't change the exit code, and unknown plays are never called unplayed.
- **Leaving Soon** (off until `leaving_soon.enabled` is true; needs a media server block, `plex`, `jellyfin` or `emby`: each library's `"server"`, which Settings → Rules → Leaving Soon always writes; left out by hand, Plex when the config has it, else the only Jellyfin or Emby): titles that match your rules (last played over N days ago, or never played and in the library over N days; with exclusions for Keep, recent plays, recent Seerr requests or chosen requesters, a minimum age and a cap per run) go into a "Leaving Soon" collection in that media server for `grace_days`. `leaving-soon` (only reads) lists them with the reason and the grace deadline; `leaving-soon --apply` syncs the collection (adds new ones, takes out titles watched or requested since; only titles it added are ever taken out), journaled, with `leaving-soon --undo JOURNAL --apply`. After the grace period, `plan` lists those titles as **UNMONITOR** and `apply` (the CLI or the page's Apply) unmonitors them in Radarr/Sonarr. Nothing is deleted on its own: no file, no title, no media-server item, no collection (the one delete is the page's button below, off until you turn it on). In the container the `leaving-soon` job (daily) is off until you turn it on, has no Run now, and puts the new and near-deadline titles in the daily digest. See [docs/leaving-soon.md](leaving-soon.md).
- **Leaving Soon: delete after the grace period** (off until `leaving_soon.delete.enabled` is true, which Settings can turn on): the Leaving Soon page lists the titles **past the grace period** that still match. Tick some, press **Delete ticked…**, and a danger confirm page shows each title with its size and path, the total, and each arr's Recycle Bin; you tick "I understand the files are deleted" (and, when an arr has no recycle bin, "no recycle bin: this can't be undone"). Every title is checked again then and right before its delete: still in the collection (unless Leaving Soon unmonitored it and took it out itself), still a candidate, past its grace period, not played since it entered, not in Keep or tagged keep, not held, not one you added, never on a Read only library. Radarr: `DELETE /movie/<id>?deleteFiles=true&addImportExclusion=<add_import_exclusion>`; Sonarr: `DELETE /series/<id>?deleteFiles=true&addImportListExclusion=<add_import_exclusion>` (`leaving_soon.delete.add_import_exclusion`, false by default), or with `per_season` only those seasons' episode files (`DELETE /episodefile/<id>`) and those seasons unmonitored. At most `max_per_batch` (10, never over 50) per confirm; never on a schedule. Journaled in `journals/actions-*.jsonl` (title, ids, path, size, recycle bin; never a key or a record). There is no undo: restore from the arr's Recycle Bin. The confirm page can also **clear the title's request in Seerr** (`DELETE /api/v1/request/<id>`, then `DELETE /api/v1/media/<id>`, so it can be requested again), and a title Leaving Soon only unmonitored has **Clear in Seerr…**.
- **More Leaving Soon rules** (each optional, per library): `disk_tiers` (e.g. `[[5, 15], [10, 30], [20, 60]]`: below 5 % free the day rules become 15 days), `keep_tags` (an arr tag that keeps a title out; default `["keep"]`), `skip_favorites` (any Jellyfin/Emby user's favorite), `skip_requested_days` / `skip_requesters` (Seerr), `per_season` (Sonarr: each season judged, unmonitored and deleted on its own). See [config/examples/leaving-soon-delete.json](../config/examples/leaving-soon-delete.json).
- **detect-deletions** (a container job, off until you turn it on; Run now once it is on): titles whose file count dropped since its last run, or that the arr's history lists as MissingFromDisk, get the arr's own **Refresh** (`RefreshMovie` / `RefreshSeries`), at most `detect_deletions.max_per_run` (20) a run, journaled, so the arr notices a file deleted outside it. Titles in a Read only library are only listed. A library that suddenly lists no titles counts as not read, until it does so three runs in a row. It never deletes anything. The Apps page shows what it refreshed.

### Subtitles and requests

- `sub-audit` lists files whose audio is in none of your languages (`sub_audit.languages`, default English) and that have no subtitle in one of them: embedded (from the arr's media info) or external (from Bazarr, with a `bazarr` block and `BAZARR_API_KEY`). It also reports Bazarr's wanted counts, health issues and throttled providers, subtitles whose score is under `bazarr.min_score` (default 80), titles whose Bazarr language profile differs from their siblings' (same root folder and original language), and a profile name two Bazarrs fill with different languages. A forced track (signs only) doesn't count as a subtitle where the app or the file check says it is one. A library that can't be read keeps its last results and is named. Bazarr's settings endpoint is never read (it holds provider passwords). Several Bazarrs (for example one for a Korean library) are a list of blocks, each naming the libraries it serves.
- `requests-audit` gives one reason per open Seerr request (Overseerr and Jellyseerr work too; a `seerr` block and `SEERR_API_KEY`): waiting for approval, Seerr's send failed, not in any arr, not monitored, the arr has the file but Plex or Seerr hasn't caught up, or the upgrade search's own `why-not` verdict. A show whose next episode hasn't aired yet, with every aired one on disk, is only a note. A library that can't be read is named, and a request it may have is not called missing.
- All three only read: GET requests only, the keys come from the environment (never from those services' config files) and are redacted from every output, and a redirect to another host is refused.

### Apps

- `fleet` (or `doctor --fleet`) checks every arr on the server, Read only ones too. It only reads: their own health checks, dangerous settings (a recycle bin inside a download folder, import lists that delete, Completed Download Handling off…), no backup in 14 days, settings that differ between sibling instances, Prowlarr sync problems and sudden file loss. What couldn't be read is listed as "not checked", and keeps what the last run found: it is neither solved nor new. Exit 1 only when a danger or health error is new since the last run. The **Apps** page (`/apps`) also has a settings matrix: one row per library and one column per setting that matters (the profile most titles use, its cutoff, upgrades allowed, min and upgrade-until scores, whether the file name keeps the codec and group, propers, recycle bin, RSS interval, free-space minimum, hardlinks, root folders, tags). Each library is compared with others of its kind (Radarr, Radarr 4K, Sonarr, Sonarr 4K); a value most of its kind don't have is amber and links to the setting. Paired 4K and 1080p libraries list titles that have a 4K file but no 1080p one, and the reverse (matched by TMDb/TVDb id, then IMDb id, folder name, title and year; a title found only by those later steps is listed apart, as probably matched to the wrong title in one arr, and each title says how it was looked up). It also flags Prowlarr indexers that are slow, nothing grabbed or failing (see `scorecard`). The **Indexers** page lists each Prowlarr indexer (the ones that need a look first: enabled, disabled till, failing since, failed queries), and its **Prowlarr sync** section lists, for each arr, the indexers Prowlarr should sync that it lacks, the ones Prowlarr no longer syncs, its own indexers and priorities that differ (**Sync now…** asks Prowlarr to sync, after a confirm page; or fix it in Prowlarr → Settings → Apps → Sync App Indexers). Apps' **Download clients** section lists each download client's connection, queue depth, stalled or post-processing count and free space (it only reads). Tune it with an optional `fleet` block (`file_loss_alarm`, `failing_hours`, `max_queued_searches`, `skip`, `baseline`, `pairs`, `slow_indexer_ms`, `indexer_window_days`, `failing_indexer_share`).


## Quality, delay and release profiles (opt in)

A library's config can also declare its quality profiles' cutoff, upgrades, allowed qualities (order and groups) and language (`quality_profiles`, by base profile; variants follow, Keep keeps upgrades off), its delay profiles (`delay_profiles`, by tags), on Sonarr, its release profiles (`release_profiles`, by name) and its per-quality sizes in MB/min (`quality_sizes`; Sonarr 5 writes them into every profile). Only the keys you write are managed, through the same plan, apply, verify and drift; nothing is deleted, and a library without them is unchanged. TRaSH recommends custom formats over release profiles for scoring. See [docs/profiles.md](profiles.md).
