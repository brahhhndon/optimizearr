# The status page

Nearly the whole app without a terminal, on port 8484: no JavaScript, a phone layout and a read-only viewer login. This page
goes through it page by page: what each one shows, what its buttons do, and the confirm page and undo behind every
button that writes (the short version: [safety.md](safety.md)). The [README's tour](../README.md#tour) has the screenshots. New here? Read [Setup wizard](#setup-wizard) and
[Finding your way around](#finding-your-way-around); the rest is for looking things up.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

**On this page:** [Setup wizard](#setup-wizard) · [Finding your way around](#finding-your-way-around) ·
[Status](#status) · [To fix](#to-fix) · [Queue](#queue) · [Changes to apply](#changes-to-apply) ·
[Library](#library) · [Title pages](#title-pages) · [Ranks and profiles](#ranks-and-profiles) ·
[Media server](#media-server) · [System](#system) · [Settings](#settings) · [Buttons that act](#buttons-that-act) ·
[How the page behaves](#how-the-page-behaves) · [Login](#login) ·
[Single sign-on](#single-sign-on-behind-authentik-or-authelia-forwardauth) · [Alerts](#alerts)

## Setup wizard

`/wizard` (Setup → **Setup wizard**) walks a new install from a fresh container to its first plan in seven steps, with a step bar, Back and
Next. It opens by itself on the first visit while the config has no library yet or is still the one written at the
first start (`_seeded_by`); **Not now** stops that for good. **Run the setup wizard** on Setup starts it again at any
time; Settings → Keys and Libraries offer it too while the config is still the first start's.

1. **Welcome and password:** what the tool does and doesn't do, and the page password (with the setup code from the
   container log) if there isn't one yet.
2. **Libraries:** **Find libraries** (read-only, on press) lists every Radarr and Sonarr on the server; one outside
   the config is unticked and stays untouched unless you tick it. With a static connection the wizard says why it
   can't look, and each library gets a row with its address and a key field: **Save and test** saves the key (for
   that address) and tests it, and Next with keys typed does the same. A library is added by hand with its name,
   address and the *name* of the variable holding its key; its row then appears in the table with the same key field
   (its key is saved for the address it was added with and tested there, before the last step's Save adds it). One
   whose variable another library or app already reads is taken out, and step 2 names it and says which one reads
   that variable.
   With the local connection the keys are read from each arr's appdata folder; what it needs is the **server
   address** the arrs answer at. When the config has none (`ARR_HOST` blank and nothing answered at the first start),
   the step shows a Server address field, filled in when the arrs answer `/ping` at the container's gateway or
   127.0.0.1, and steps 4 and 5 say to set it here first. Save writes it as `connection.host`. Folders named
   `_archive…`, `archive-…` or `_old-…` (set-aside copies) are left out. Taking a library out is Settings → Libraries' **Remove…**.
3. **What you want:** smallest good files (the best encoders' x265 wins; a big x264 file stays until something
   better comes, and one particular file is kept with **Keep this copy** on Upgrades once its library is Managed),
   **Keep lossless audio where you have it** (ticked: in Managed Radarr libraries, not 4K, a movie whose file is x264
   with a TrueHD, DTS-HD MA, DTS:X, FLAC or PCM track moves to a Lossless copy of its profile, where most x265 groups
   score nothing, so the upgrade search won't swap it for a smaller file with lossy audio; unticked, those movies are
   upgraded like the rest), the languages
   (**Mostly English**, recommended: a film in another language is still grabbed in its original language, while
   dubbed releases are refused and dual-audio ones score far lower; or **I want dubs or dual-audio**, which turns the
   language guards off),
   and a type per library: **Read only**, **Language guards only**, **Managed**, and **Managed (4K)** (on a 4K
   library) or **Managed (anime)** (on any other), Read only picked and recommended. Each column says when to pick it
   (**What do these types do?** below says what each does), and a **Suggested** pill marks a choice per library from
   its name (the main Radarr and Sonarr: Managed; a 4K library: Managed (4K); an anime one: Managed (anime); music,
   sports and the like: none); **Use the suggestions** sets them, nothing is picked for you otherwise.
   Language guards only keeps the library's own formats and scores and adds just the language guards. Managed (4K)
   and Managed (anime) keep the library's own profiles and qualities and add TRaSH's 2160p HDR/DV/Atmos or anime
   formats and scores (the packs, [tiers.md](tiers.md#4k-and-anime-packs-opt-in)); their row and the Review step say
   what to check first (a 2160p quality in the profile; Sonarr's Anime series type). A 4K library has no plain
   Managed choice (here, on Settings → Libraries and in the config check): the 1080p ladder would block HDR
   (`"uhd": false` marks a 4K-named library that is really 1080p, and then Managed (4K) isn't offered). A library made
   Managed gets the example's features; the confirm lists them in words (on an anime-named library the language
   guards and codec rules stay off). Own ladders and a second ladder per library are set in the config file.
4. **Quality profiles:** **Read the profiles** asks each library for its profiles and how many titles use each
   (`arrtool.py profile-usage`, read-only) and ticks the most used one when nothing is picked yet. With every
   library Read only it says there is nothing to pick, with Back to step 3 and Skip this step.
5. **Apps:** **Look for apps** (read-only) finds the download clients, media servers and helpers and picks each one
   it found at its address (set Not now on any you don't use; a later look doesn't pick it again); you can pick
   another address, type one (an app on a custom port), or Not now. Each picked app's key field is in its own row:
   type the key there and it is saved when you press Next, Back or Update (a blank field changes nothing), for the
   address picked under the variable the config will name (tested after Save, on Settings → Keys). Changed a pick or
   typed a new address? **Update** shows its key field. An app already in the config gets its field in its row too,
   saved and tested as Settings → Keys does. A download client's user name and password are optional: the row says
   so, unless the client is known to ask for a login (qBittorrent answering 403 to Look for apps, or a refused login
   in the Apps check). Several Bazarrs each get a tick box,
   a key and tick boxes for the libraries they serve (none is guessed). Prowlarr is an
   optional row; with the local connection it is read from its appdata folder (found there, not answering, not found,
   or waiting for the server address), so there is no key to type.
   Transmission, Deluge and rTorrent get a row when Radarr's or Sonarr's own download clients use one (as the last
   Apps check read them), when Look for apps found one, or when the config has one. With a torrent client around it
   also asks about private trackers: your indexers as tick boxes (the ones Prowlarr marks private or semi-private
   first and ticked for you, then those whose privacy isn't known, unticked; the public ones folded under "Public
   indexers (no ratio to keep)") and a field for others; ticking or typing one answers Yes.
6. **Reports:** the read-only jobs that are off by default (format and profile backup, arr backup check, tags and import lists,
   file integrity, and the torrent check and dates snapshots when those apps are connected). Everything that changes
   something stays off; the upgrade search is turned on later on Settings → Schedule, once Check config passes.
7. **Review:** what Save changes, grouped (libraries by mode, apps to connect with where each key goes, reports
   turned on, other), what happens on Save, and the raw config change folded under it. **Save…** waits while Changes
   to apply holds staged changes.

The answers are kept in `state/wizard-draft.json` (names, addresses and choices only, never a key, a password or a
cookie), so the wizard can be left and picked up again. A re-run starts from the config as it is and lists only what
would change. Nothing reaches `instances.json` until **Save…**, which goes through a confirm page and the same
config save as Settings: the model check, the old file kept in `state/config-backups`, and the reload. It never
writes to an arr, applies a plan or turns on a writer. After Save it runs the Apps check, the library audit and Upgrades
and makes a plan (all read-only), then shows how many files would score wrong and why (Read only libraries aren't
scored: it says "not checked" for them), **Next: review the plan on Changes**, and the Setup steps still to do.

Prefer to do it by hand? **Setup** (System → Setup) lists the same steps, each with a link to its page.

## Your first week

What runs on its own once the setup wizard has saved (every job here only reads):

| When | Read-only job | Where to look |
|:---|:---|:---|
| Every 30 minutes | Queue cleaning, report only | **Queue** |
| Every 6 hours | Apps check, **Check for edits** | **Apps**, **Status** |
| Daily 03:30 | **Check config** | **Status** |
| Daily 04:00 | Library audit | **Mis-scored files** |
| Daily 04:30–&#8288;07:05 | Release groups, arr settings, upgrade report, broken imports, TRaSH and Dictionarry changes, Seerr and Usenet checks | **To fix**, **Upgrades** |
| Sunday 06:00–&#8288;07:30 | 4K HDR, indexer scorecard, media server, subtitles, storage, watch history | **To fix**, **Indexers**, **Storage** |

**Overnight** shows what ran between 20:00 and 08:00; **Run now** runs any read-only job. Trends draws a disk-full
forecast after about two days and a burn-down after about nine; the **Weekly report** comes Sunday at 09:00.

**Off at first:** integrity scan, torrent audit, hygiene audit, backups, the arr backup check, posters (all
read-only). Turn each on from its empty page or **Settings → Schedule**.

## Finding your way around

The page has a sidebar like Radarr's. From the top:

- **Status**: one line that says whether anything needs you, then a tile per area. Start here every day.
- **To fix**: everything any job found that you should look at, each row with a button or the command to run.
- **Queue**: what queue cleaning found in your downloads.
- **Changes to apply**: every change you staged on any page. Nothing reaches Radarr or Sonarr until you press
  **Run plan** and then **Apply…** here.
- **Library**: Wanted, Upgrades, Mis-scored files, Storage, Trends.
- **Ranks and profiles**: Ranks (the rank ladder, What if, Explain, TRaSH and Dictionarry) and Profiles.
- **Media server**: Media servers (Plex, Jellyfin, Emby) and Leaving Soon, dimmed until you set one up.
- **System**: Setup (your first-run checklist), Apps (health of every arr), Indexers, Tasks and logs, Activity log.
- **Settings**: keys, login, libraries, schedule, notifications, integrations, rules, general, import settings.

Pages that belong together are one hub with tabs across the top:

| Sidebar link | Tabs |
|---|---|
| Changes to apply | Changes · Undo an apply |
| Upgrades | Upgrades · Upgrade search |
| Mis-scored files | Files · Naming fix |
| Trends | Trends · Weekly report |
| Ranks | Ranks (headed Rank ladder) · What if · Explain a release · TRaSH compare · Dictionarry |
| Profiles | Profiles · Templates · Lidarr |
| Media servers | Plex · Jellyfin · Emby |
| Setup | Steps · Setup wizard |
| Tasks and logs | Tasks · Logs · About |

A few things work the same on every page:

- A page that isn't set up says so beside its name, *(not set up)* or *(off)*, and shows the config block to paste
  and where its key goes. Each page's short explanation is folded under **About this page**.
- **Help** (the header's book icon) explains the words the page uses. The header's gear opens Settings → Schedule
  (Settings → Libraries while the config isn't set up yet), and the header names any job running now.
- **Find a title** (the header search, `/find`) searches every title the audit read, plus the matching rows on To
  fix, Queue, Upgrades, Mis-scored files and Wanted. It says when a title is not in the last audit, and sends a
  pasted release name to Explain.
- Changes to apply, Apps, Indexers and Tasks carry a badge when changes are staged, an app reports a health error,
  an indexer needs a look or a job is failing (the System group sums them). To fix's badge counts only Problems. Setup shows a badge such as *9/10* until every step is done.
- A page whose report hasn't been written yet says what it will show, when its job runs next, and offers **Run
  now**. An empty page whose job is off offers **Turn on and run now…** (a Settings save, confirm page first), only
  for jobs that only read.
- Each page's toolbar has its actions next to its links: Check config and Check for edits on Status, Run plan on
  Changes to apply, and **Check again** (re-runs that page's read-only report; once per 2 minutes) on Apps, Media
  servers, Upgrades, Upgrade search, Indexers, Mis-scored files, Profiles, Templates and Storage.

## Status

- **The verdict line:** *All good.* with last night's numbers, or how many things need you, with a chip per area
  that links to it (Problems on To fix, staged changes, ideas). Downloads waiting for an import count among the
  problems. Until Setup is done, Status also shows the next step on one line with **Hide** (it comes back when a step
  is done or undone).
- **The list:** one ordered list under the verdict: Broken now, then Problems (wrong now), then To decide
  (Suggestions and Storage ideas, when you have time), then **Last step: Plan and apply** when changes are staged.
  **Overnight** in the toolbar shows what ran and changed between 20:00 and 08:00.
- **Broken now:** failing jobs and checks, apps that don't answer, a failed Apply, a full disk. Jobs that failed the
  same way (one arr down) are one card, such as "radarr isn't answering · 10 jobs failed", naming the jobs, with the fix
  line and **Open Apps**; each job's own **Run again** is on Tasks.
- **Tiles:** the x265 share gauge, the config check, the upgrade search, app health, tasks and space saved, each
  linking to its page. The Apps tile names its first warning.
- **Recent upgrades:** the newest three from the last upgrade report (size, codec and score change), each linked to
  its title page (a downgrade also to Explain). The last searches link the same way.
- **Health:** only when an app has something to say.
- **Now playing:** what Plex, Jellyfin and Emby are playing now (titles and how many people, never who). The **Replace
  file…**, **Delete this copy…**, **Rename…**, **Put the date back…** and Leaving Soon **Delete ticked…** confirms
  warn when the title is playing.

Status is a summary: the upgrade search and its safety checks are on **Upgrade search**, the audit on **Trends**,
disk space on **Storage**, unknown release groups on **To fix**. The page reloads itself only while a job runs, so
open sections stay open; **Stop auto-refresh** beside the heading ends that.

## To fix

One list of everything that needs you, from every job: downloads waiting for a manual import, mis-scored files,
broken files and dubbed first audio tracks, 4K HDR problems (Dolby Vision without HDR10, SDR at 2160p, and a file
labelled 2160p whose video isn't 4K, such as 1920x1040), encodes the
arr holds as Remux (`repair-quality` fixes them from a terminal; see [commands.md](commands.md)), release groups
stored wrong, undersized encodes, looping titles, new groups, TRaSH and Dictionarry differences, and titles that never
find anything.

- **Three tabs:** **Problems** (wrong now; only these count on the sidebar badge), **Suggestions**, and **Storage
  ideas** (duplicates, untracked files grouped by title folder with one Hide per folder, watch-history ideas,
  qBittorrent torrents to tidy). A **New** tab lists what arrived since you last looked. **Library** (`/fix?lib=`)
  shows one library's rows, on every tab.
- **Each row** says what to do and shows its first button, with a **More** menu for the rest (one open at a time,
  with **Close ✕** inside; Skip in upgrade search and Hide sit in it as rows of small buttons). A long command shows
  what it runs (`arrtool plan`) with the exact line to paste one click away. A title row is marked *resolved since
  the scan* when a newer import came in (left out of the counts).
- **Hide** (30 days or for good) takes a row off the list. Each section has its own *Selected in this section* bar
  (Hide selected, Stage selected, Select all in this section). New items send one quiet alert.
- **Review one by one** (`/fix/review`) shows one card at a time with its buttons, Next, Skip and Hide 30 days.
  With three or more problems, **Review all N one by one** (`/fix/review?area=all`) walks every open problem.
- **Files that look broken (import check)** and **Files that won't play (integrity scan)** carry
  **Replace file…**: it deletes the one file through the arr (into its Recycle Bin when it has one), then searches
  for the title again; undo is the Recycle Bin, and the search can't be taken back. With
  `integrity_scan.replace_corrupt: true` (off by default) an integrity-scan row uses a single danger confirm instead,
  which checks the scan's finding again right before the delete and is refused on a Read only library and for a file
  in a Usenet folder. Details: [write-gates.md](write-gates.md).
- **Duplicates and disk used twice** (Storage ideas): an untracked title folder under a Radarr or Sonarr root folder
  gets **Add to** *library*… (the arr's lookup of the folder's name, then the match, quality profile and monitored
  you pick on the confirm page; nothing is searched, and the undo is removing it in the arr without ticking Delete
  files). A file stored twice says why it isn't hardlinked: library and download on different file systems or mounts,
  the arr set to copy, a Usenet download, a file rewritten after import, no import in the arr's history, or another
  download imported it. With that torrent client's buttons on, a row whose torrent copy belongs to a torrent that met its seed
  goal gets that torrent's **Remove…** and **Remove with files…**.
- **Storage ideas from watch history:** a Keep this copy row carries **Stage: Keep this copy** and an Efficient row
  **Stage: Efficient (prefer smaller)**; in a library without that copy the row says why and links the Keep/Efficient
  tick boxes on Settings → Libraries (none on a Read only, 4K or anime library). Each of your `watch_audit.variant_rules` adds one **Stage these N as Keep/Efficient** button
  (the first 50 rows it matched). Nothing changes until you run plan and Apply.
- **Release group stored wrong** has **Relabel…** (a library that isn't Read only): a red confirm lists every file
  of the row (title, file, stored → new group) from a dry run, at most 200 a confirm, then changes only each file's
  stored release group in the arr. Journaled; undo with `undo-labels JOURNAL --apply` (the result names the journal).
- **Groups that keep sending fakes** has **Stage as low quality** (a rank move, staged on Changes to apply), and
  **Searched again and again, nothing found** keeps its **Unmonitor…**.
- Space hogs, Mis-scored files and To fix have CSV and JSON downloads.

## Queue

What queue cleaning found and what it did or would do. It is report only until you set
`service.jobs.queue-clean.apply` to `true`; how to set it up is in [queue-cleaning.md](queue-cleaning.md). Once it
removes downloads, a removed torrent leaves the client with its files while **Removing torrents from the client** is
on (the default; Settings → Rules → Queue cleaning rules → **Turn off…** keeps the files). Cross-seeds, private
trackers' torrents and Usenet data are never deleted.

- **Remove the N flagged downloads…** (with a `queue_clean` block and a page password): checks the queue again and
  lists each download it would remove on a danger confirm (at most 25, with a tick box); each is checked once more
  right before it goes, and the banner says how many went or were skipped.
- **Per download:** **Grab now** for one a delay profile holds; **Import…** for a needs-you download (`import-as`,
  its dry run on the confirm page, copy mode; not on Read only libraries, and on a Usenet download only when its
  download client in the arr has Remove Completed off); **Force import…** for a download the arr blocked only
  as a sample or as matched by id (the confirm lists each file and the title it matched, then the arr imports it in
  copy mode, so the download stays; refused on Read only libraries, and for a Usenet download unless its download
  client in the arr has Remove Completed off; no undo here: delete the file in the arr); **Remove…**, and for a
  torrent **Remove and blocklist…**. Every queued release has an Explain link.
- **Private trackers:** while a torrent client is set up and no private tracker is listed (and Setup's **Private
  trackers?** step isn't answered), a banner asks about them: list them on Settings → Rules → Queue cleaning rules
  (the indexer names your queues and Prowlarr report are suggested), so their torrents stay seeding.
- **Waiting to unpack:** downloads still being unpacked (rar or multi-part archives, Unpackerr or SABnzbd
  post-processing) get no failed-import strikes for `queue_clean.unpack_wait_hours` (24).
- **Blocklist:** **Unblock…** takes out one blocklist entry, with **Unblock and search** on its confirm page (from
  `blocklist-report`).
- *Downloading normally* (done, size, time left) is folded. After Remove, Import or Grab now the row says so at once.

## Changes to apply

Every change staged from any page waits here: a rank move, a score override, a decision, a Keep this copy or
Efficient entry, a profile setting, a library made Managed, an import from another tool. Each staged row has **Unstage**, and **Discard
staged changes…** (a danger confirm that lists everything it throws away) drops them all. While changes are staged,
Settings' Save buttons are off, with links to review or discard them.

1. Press **Run plan** (read-only). Once there is a plan, **What Apply changes** leads the page: a table, one row per
   library (formats, profiles, other settings, what the upgrade search may upgrade and the space it may save, from
   the estimate; which profiles get Upgrades Allowed), a note under a Managed library whose name suggests concerts,
   music or sports, then **Look at these first** (⚠), one table grouped by library: formats this tool didn't build
   that still carry a score in a profile it scores (from TRaSH, Recyclarr or by hand: both would count on a
   release), each with **Keep it scored as it is** (`keep_formats`),
   **Stop scoring it** (`zero_formats`: 0 in the profiles it scores, a planned change) or **Decide later** (the
   default: left as it is), and **Keep all of these** per library; then **Your own formats the plan replaces**
   (renamed into the ladder or deleted), each with **Keep this one instead** (`keep_formats`: left as it is, the
   ladder's built beside it, its points stack on top). Once every format there is decided and nothing else wants a
   look, its heading is **Formats you decided** (no ⚠). Each choice is a staged change: Run plan again shows it, Apply
   saves it. The card ends in one box: how many things above are marked ⚠, the one **Apply…** button, and what Apply
   does and doesn't do. Each
   library's plan and the **Estimate** (ranks best first, sizes as "about 5.9 TB smaller") are folded under step 2.
2. When the plan passes and the page has a login, **Apply…** applies that plan, puts the staged files in place and
   runs the config check, after a confirm page. Wait for **Applied and checked** on Changes, or **Config check: passed** on Status. The same steps are also
   printed as one command for the server's terminal.

Apply is the page's only config write to the arrs (the other buttons are the single-title commands and fixes in
[write-gates.md](write-gates.md), each behind its own confirm). It applies only the plan shown, refuses while the
upgrade search runs, and a plan that deletes formats still carrying a score must be applied from the terminal (the
page never passes `--confirm-deletes`). `apply` itself still refuses a stale plan, a library that changed since the
plan, a plan edited by hand and Read only libraries. Setup's x264 step opens Changes to apply with
`require_x264_text` already picked.

**What a rank move writes.** Moving a release group to another rank (from What if, Suggested ranks, TRaSH compare,
Dictionarry or **Stage as low quality**) saves only the move, in `/config/rank-moves.json`, laid on top of the tiers
that come with the image whenever they load: the rank, regex and score fixes in later releases still reach every
group you didn't move, and your move wins for the groups you did. **Ranks → Rank ladder → Ranks in use** lists each
move with the image's rank for that group, says when that rank changed since your move, and has **Stage: this
version's rank** to take a move out through Changes to apply. Each Apply that changes `rank-moves.json` keeps the
old copy: Settings → General → Config backups → Rank moves copies → **Roll back…** puts one back (then plan and
Apply). An old full copy, `/config/tiers.json` (what a rank
move saved before), is still read until you convert it: Changes to apply shows **Your rank moves are in an old full
copy** with **Stage the conversion**, which stages each of its moves as a line you can remove and lists what no single
move makes; on Apply the copy is kept in `state/config-backups/` and no longer read. A score override
(`score_overrides`) or a Keep this copy / Efficient entry lives in your own config the same way. Which way to change
scores is your call; [tiers.md](tiers.md#changing-the-ranks-on-your-server) compares them.

**Undo an apply** (`/backups`, the second tab) holds Optimizearr's pre-apply, pre-restore and manual backups, with a
per-library diff of two of them (or one against the latest): formats, profile scores and settings, size limits,
naming, media management, title moves.

- **Restore…** (one backup, one library; logged in; never a Read only library, a backup of another app, or while the
  upgrade search runs) shows the restore's dry run on a red confirm page with a tick box, then queues it.
  Optimizearr takes a pre-restore backup first, and the page then links **Restore…** for that backup as the undo.
- **Take a backup now** runs the `backup` job (GETs only; it writes a folder under the state folder; off until you
  turn it on, which the button offers).
- The arrs' own backups are listed too, checked by the weekly `backup-check` job (off until you turn it on), which
  opens each arr's newest backup and checks its database.

## Library

- **Wanted** opens on All libraries (or on the one library there is); the sidebar link goes back to the last library
  opened. Each library has Missing, Cutoff unmet, Calendar (grouped by day, today highlighted) and, for Radarr,
  Collection gaps, each paged on its own, with Search now and Interactive Search. Missing and Cutoff unmet sort
  newest first, oldest first or by title; a show's episodes sit under one heading row (with Search season when they
  are one season). **All libraries** merges the first page of each. It is read from the arr when you open it, kept 5
  minutes, and changes nothing. Wanted lists only the libraries in the config; a note says how many more Radarr and
  Sonarr the Apps check found.
- **Upgrades:** the upgrade report: up, down, rank moves and looping titles; space saved over 7 and 30 days
  (upgrades that grew a file are shown, not netted away), and which imports followed an upgrade search. **Imports**
  lists one row per import, with Any time / Last 24 h / Last 7 days and Every import / Downgrades / File grew filters,
  sortable columns and CSV/JSON.
- **Upgrade search** (`/search`, Upgrades' second tab) is the upgrade search's one page; how to turn it on is in
  [upgrade-search.md](upgrade-search.md).
  - Its state, progress and last searches, with **Stop upgrade search**: it ends after the current batch and stays
    stopped until the next nightly config check passes (a container restart included; a Run now config check doesn't
    restart it). Nothing it already grabbed is undone.
  - The **safety checks** (queue, cache, mover, parity, disk), each saying when it makes the search wait.
  - **Caps:** searches in the last hour and the last 24 hours against `sweep.max_searches_per_hour` and
    `sweep.max_searches_per_day`, and the related settings as they are now (Sonarr's cutoff-lane season searches, the
    retry window after release with today's retries, tags left out per lane, and how many series are skipped whole).
  - **Why hasn't this title upgraded?** (the Why not form, `/search#why-not`; JSON at `/api/why-not`): type a movie
    or series (optionally `Title (2011)` and a season) and see why the upgrade search hasn't upgraded or fetched it:
    one card per match with its files, notes, each target's lane and what holds it, its searches, the releases the arr
    rejected, its place in the last plan, and the verdict in bold. It runs `arrtool.py why-not --json` as a subprocess
    (the keys stay out of the page's process), one lookup at a time; more than 10 matches shows the tool's STOP line.
    Nothing is searched or changed. The guide: [why-not.md](why-not.md).
  - The lanes, the titles it gave up on (with **Stage: Keep this copy** / **Stage: Efficient**), the titles skipped
    in upgrade search (with **Stop skipping**), and the last 30 days per library.
- **Mis-scored files** (`/mismatches`): files from the last audit that score wrong, grouped by cause and folded by
  library, with what each scores as now and should, **Rename…** per title and **Rename selected…** (up to 10 titles,
  one confirm with each title's old → new names from its arr; not on a Read only library unless it has
  `"rename": true`). Files that look broken (import-check) are on To fix.
- **Naming fix** (Mis-scored files → Naming fix, `/naming`; logged in): **Preview the renames** (reads only), **Set
  the format…** (a confirm page with each library's change; folder formats apart, new titles only), **Rename this
  one…** (one title from the plan), then open it in your media server and tick **I checked the pilot**. Only then
  **Rename the next batch…** (10, 25 or 50 titles, a red confirm with a tick box), in the libraries whose pilot you
  checked under the current format. Each step runs as a queued arrtool command, one at a time and never during the
  upgrade search; the last result and its output are on the page.
- **Storage** (`/storage`, read-only): **Space hogs** lists every library file from the weekly `storage-audit`:
  largest files, most GB per hour of run time, or files not in x265 yet, by library and sortable, with **Stage:
  Efficient (prefer smaller)** where that library takes it (rows replaced since the audit are marked; read-only
  libraries are hidden unless asked; 25/50/100/all rows a page). **Copies side by side** puts a title kept in more
  than one library in columns with **Delete this copy…** for a movie (a series pair links to the title and to Sonarr,
  where a series is deleted). **Integrity scan** shows how much of each library has been checked. **Quarantine** lists each
  dated quarantine folder. A **Disk space** panel shows free space (Apps links to it). The guide:
  [storage.md](storage.md).
- **Trends:** x265 share with the codec mix, mis-scored files, cutoff-unmet titles with a burn-down ("412 → 371 in
  14 days, about 19 weeks at this pace"), free space per library over 7/30/90 days with a disk forecast, and an
  upgrade search section (searches per library, titles left, and the days a safety check held it). **Weekly report**
  is the week on one page (x265 share against 4 weeks ago, the backlog and its trend, what needs you, what the jobs
  did), with ‹ the week before / the week after › links; it is also pushed on Sundays. The guide: [trends.md](trends.md).

Queue, Upgrades and Mis-scored files have a filter bar (text, library, category or cause) you can bookmark; each list
shows at most 200 rows. To fix, the Activity log, Leaving Soon (with an order: title, grace deadline or size), Storage's
Space hogs and Copies side by side, and Indexers (every section: health, sync, the scorecard, All indexers and Release
groups) have the same text box (`q=`, up to 100 characters); a filter that
finds nothing says Nothing matches, with Show all (To fix keeps every tab while a search is on, so the search reaches
the other tabs too). Pages, sort headings, downloads and a button's way back keep it. Storage, To fix, Queue, Upgrades and Mis-scored files remember their library filter in a
cookie (an empty `lib=` clears it).

## Title pages

Every title name on To fix, Queue, Upgrades, Find, Leaving Soon, Why not, Upgrade search and Mis-scored files links
to one page per movie or series (`/title?lib=&id=`), read through `arrtool.py title-info` (a read-only subprocess, so
no key enters the page). It starts with the way back to the page it was opened from and where it sits.

- The title's profile and variant, its files (codec, size, group, score, with Explain one click away), recent
  history (each row with Explain) and everything the reports say about it (To fix rows, queue, upgrade flags,
  searches, Leaving Soon), with links to Radarr or Sonarr and Bazarr.
- Toolbar buttons: Rescan files, Search, Interactive Search (per season for a series), Monitor… / Unmonitor…, Skip in
  upgrade search, and **Stage: Keep this copy** / **Stage: Efficient**. **Why no upgrade?** (a link) runs only when you press it, as
  a panel on the same page.
- A series has one block per season (its counts and buttons in the header, the episodes with their file's quality,
  codec, size and score inside, each with Search and Interactive Search), and **Skip the whole series** (7, 30, 90
  days or for good) next to the per-season skips. A whole-series skip wins while it is set; **Stop skipping the
  series** ends it and leaves the seasons' own skips as they were.
- **Posters** on title pages, Find, Wanted and Leaving Soon are cached by `title-info` and the daily `posters` job
  (off until you turn it on; up to 300 a night, about 25 KB each) in `state/posters/`, served from
  `/img/<library>/<id>.jpg`. Titles with no poster yet show their initials.

## Ranks and profiles

- **Rank ladder** (`/tiers`): every lane's custom format in score order with its Standard, Efficient, Lossless and
  Keep score, worked out offline by arrtool's own builder, the release groups at each rank (each links to What if), a
  sample release to Explain, and a search box.
  - **Suggested ranks:** release groups none of your ranks or lists place, that TRaSH's or Dictionarry's lists rank
    (grabbed ones first), each with the rank suggested and a Stage button. Only x264 Tier 1 to 3 and low quality are
    suggested; an x265 rank is always your call. See [tiers.md](tiers.md#suggested-ranks).
  - **Ranks in use:** the image's ranks or your edited copy in `/config` (see
    [What a rank move writes](#changes-to-apply)).
- **What if:** how moving a group to another rank would change the scores of your files and recent grabs, with a
  button to stage it.
- **Explain a release:** paste a release name and see what Radarr's or Sonarr's own parser makes of it next to what
  the formats expect. It takes up to 50 names at once and prints them as test fixtures. **Explain → sandbox**
  (`/explain?sandbox=1`) shows which of this tool's formats match and the total score per profile without asking an
  arr; a regex of your own is tested against the same names (in a separate process with a 3-second limit). Explain
  falls back to this tool's own scoring when the arr can't be asked.
- **TRaSH compare:** where your group lists differ from TRaSH Guides', with buttons to stage a group as LQ or as an
  x264 rank, and **I disagree on purpose** on every row (and on its To fix row): it stages adding the row to
  `trash_watch.acknowledged`, so it stops being listed once you plan and Apply. The **Acknowledged** list at the
  bottom has **Un-acknowledge** for each entry.
- **Dictionarry** (`/dict`): where Dictionarry's group lists differ from yours (dict-watch): a group it bans that you
  rank → **Stage as low quality**; a group it ranks that you list as LQ → **Stage: take it out of LQ**.
- **Profiles** (`/profiles`): each library's live quality, delay and (Sonarr) release profiles, from the last Apps
  check, next to what the config sets and what is staged, with the raw JSON folded below; each quality's min /
  preferred / max size (per profile on Sonarr 5). A form per profile stages `quality_profiles`, `delay_profiles`,
  `release_profiles` or `quality_sizes`; the staged config must pass arrtool's own config check, Read only libraries
  are refused and a profile is never deleted (Stop managing only takes it out of the config). See
  [profiles.md](profiles.md).
- **Templates** (`/templates`, a Profiles tab): TRaSH's and Dictionarry's quality-profile templates (from the
  `profile-templates` job), and two views that need no job: **Custom formats** (TRaSH's non-tier formats and
  cf-groups) and **Quality sizes** (TRaSH's size presets), each with Stage. See
  [profiles.md](profiles.md#templates-from-trash-and-dictionarry).
- **Lidarr:** the `lidarr-report` job's read of each Lidarr's profiles and sizes. Lidarr is never written.

## Media server

- **Media servers → Plex:** read-only, except **Refresh in Plex** and **Put the date back…** for one item. How old
  plex-snapshot's snapshot is, whether plex-addedat is on, its last complete run and how many items an undo is holding
  back, the last run's table (each title's old and new date added, where the date came from, the result; a date put
  back after a rename is marked *(renamed)*), **Undo this run…** for the newest journal, and plex-check's counts. The
  page reads only the files the jobs leave in the state folder (`/api/plex` is the same as JSON): loading it never
  calls Plex, shows no token and has no Run now for plex-addedat.
- **Media servers → Jellyfin / Emby:** the same for media-check and media-addedat, with **Refresh in Jellyfin/Emby…**
  and **Put the date back…** for one item.
- **Leaving Soon:** read-only, except **Keep this copy** (or **Hold out (this run only)** in a library that takes no
  Keep entry), **Stage selected: Keep this copy / Efficient** for ticked titles, **Undo this run…**, **Turn delete
  on…** (a confirm page; a Settings save) and, once delete is on, **Delete ticked…** and **Clear in Seerr…** under
  Past the grace period. The
  titles in the "Leaving Soon" collection (or that would enter it) with the reason and grace deadline, the ones past
  it (offered by the next plan), the last run's adds and removals, why other titles weren't picked, and the dry-run
  commands (`/api/leaving-soon` is the same as JSON). It names the media server each library's collection is in, and
  whose plays count: for Plex, Tautulli's users or the token's account; for Jellyfin and Emby, every user's own played
  state. Without a media server it says to add one and pick each library's server on Settings → Rules → Leaving Soon.
  No Run now. **Why is it in, or not?** (a title and one Leaving
  Soon library) checks that title against its library's rules one by one and shows where it stops. See
  [leaving-soon.md](leaving-soon.md).

**Undo this run…** (Plex, Jellyfin / Emby and Leaving Soon for the newest run; the Activity log for each): needs a
page password; runs the undo's dry run and lists every item it would put back (title, what, now → after) on a red
confirm page with a tick box, then the undo itself, each item read again first. Refused while that job is running.
There is no button to undo the undo ([write-gates.md](write-gates.md), "Undo a media-server run").

## System

- **Setup** (`/setup`): the first-run steps, each title a link to its page and a button for the next one, and **Run
  the setup wizard**.
- **Apps** reads top-down: a summary strip whose warnings link to their sections, Radarr and Sonarr (the health table,
  then each library's findings), the settings matrix and 4K coverage, the read-only arrs (Lidarr, Readarr and
  Whisparr: version, health, naming and media-management settings; never written), settings that differ between
  siblings, Prowlarr (its own health and one line on its indexers, linking Indexers), Download clients, other apps,
  Settings changed, Detect deletions and **Changed from this page**. Every section folds, open when it has something
  to look at. Every row says what it means in plain words, and its Fix cell opens the page of that app where it is
  fixed, in a new tab; some rows have a fix button ([below](#apps-fix-buttons)).
- **Indexers** (`/indexers`): the indexer scorecard (each indexer's and group's share imported, hours to import,
  removals by cause, suggested Prowlarr priorities), Prowlarr's own counts, the indexers that need a look first, and
  **Prowlarr sync**: for each arr, the indexers Prowlarr should sync that it lacks, the ones Prowlarr no longer syncs,
  its own non-Prowlarr indexers, and priorities that differ, as of the last Apps check. Under the Indexers table,
  **Set the suggested priorities (N)…** sets every suggested number in Prowlarr at once (it asks first; an indexer
  Prowlarr no longer has is skipped and named; each one has its Undo on Apps → Changed from this page); a row has
  **Set it to 50 (lowest)…** only when there is no such button. **Sync now…** above the Prowlarr sync table runs
  Prowlarr's Sync App Indexers when a library differs (it asks first).
- **Tasks and logs → Tasks** (`/system/tasks`): every job with its result as a pill (**OK**, **Findings** linking to
  its page whenever a report's summary counts something to look at, such as "3 mis-scored files" or "7 flagged", **needs
  setup** when a setting it needs is missing (the row says which), or **failed** / **timed out** with how many times in
  a row), last and next run, run time, its last 7 runs as dots that open that run in its log (green OK, amber found
  something or needs setup, red failed), and **Run now**. Failing and running jobs come first, jobs that are off
  are folded away, and the list starts with the upgrade search (last search, searches and grabs in 24 h, next).
- **Tasks and logs → Logs** shows each job's last 400 lines, every line stamped with its time, each run anchored;
  `?level=error` and `?q=` filter. **About** has versions, paths, the login mode, the update check and the support
  bundle.
- **Activity log** (`/activity`): every write, webhook call, backup and config save in one list, in words with title
  links, with a type filter, pages and an **Overnight** filter (20:00–08:00, with job runs and imports). Below it,
  each journal with its undo: **Undo this run…** for a plex-addedat, media-addedat or leaving-soon run, the command
  folded under **Show the command** for the rest. **Undo** lists every run that can be undone. Every undo in one
  table: [safety.md](safety.md#every-undo).

The jobs in detail:

- **Run now** is offered for every read-only job (the config check, edits in the arrs, the Apps check, the audit and
  every report job, 32 in all: `RUN_NOW` in service.py), once per job per 2 minutes; while it cools down the button
  says how many minutes are left. detect-deletions gets it only once it is on (it sends only Refresh). Jobs that
  write (the upgrade search, repair-imports, queue-clean, plex-addedat, media-addedat, leaving-soon, qbit-tag,
  qbit-signals, qbit-category, space-pause and mover-pause) have none, and the ones that write on their own are held
  while the config can't be read. A Run now config check unblocks an upgrade search held by a failed config check,
  like the nightly one.
- **sub-audit** (Sundays 06:50), **requests-audit** (daily 07:00) and **usenet-audit** (daily 07:05) are scheduled;
  the last two do nothing until the config has a `seerr` block, or a `sab` or `nzbget` block. Their results are areas
  on To fix: files with no subtitle in your language and Bazarr's problems, open requests with their reason (a link
  to Why not for a title in an arr), and SABnzbd or NZBGet findings. **storage-audit** (Sundays 07:15) and
  **watch-audit** (Sundays 07:30) fill To fix → Storage ideas. The weekly report counts each.
- **Missed runs:** verify, drift, fleet, audit, groups-report, upgrade-report, import-check, trash-watch, backup-check, hygiene-audit and arr-settings run once when the container starts again if their time passed while it was down. The other reports (scorecard, hdr-audit, storage-audit and the like) wait for their next time. Writers never catch up on their own.
- The service keeps running when its state disk is full or read-only: the problem shows on Status as **Its own state can't be saved**
  (the alert is called "state not writable"; it is pushed) until it can write again. One service uses a state folder at a time: a second container on the same
  `/config` stops at start.

## Settings

Settings is one sidebar link; its sections are a tab row on the page, each at its own `/settings?tab=` address (the
heading and the browser tab name the section, e.g. *Settings · Notifications*; `/settings` alone opens Keys, or Login
while the page has no password). Every save shows a confirm page first, passes the model check and keeps the old
file in `state/config-backups/`. A form drawn before another tab's save, a hand edit of the file or a change staged
on Changes is refused ("the settings changed since this page was drawn: reload it"), so it can't undo them. Settings
reads a hand edit as soon as you open it, so a page opened after the edit saves at once.

- **Keys:** a row for each key your config uses (Plex, Jellyfin, Emby, Tautulli, Seerr, each Bazarr, SABnzbd, NZBGet,
  qBittorrent, Transmission, Deluge, rTorrent, cross-seed, Unpackerr and each notification target's variable; with a
  static connection also Prowlarr and the arrs). Paste a key,
  press **Save and test**: it is saved in `secrets.json` next to the config (mode 0600), tested at once with one read,
  and never shown again; the row then says where the key comes from. A variable set on the container wins over a
  saved key. A saved key is used only with the address it was saved for (a notification target's, with that target),
  so changing a url means saving its key again. Each variable belongs to one library, app or notification target:
  a form that names one already in use is refused, with a free name suggested. A download client's user name and password are optional unless the client is known to ask for a login (the row says so). Keys can be saved only once the page has a login. Each integration card on Settings → Integrations has the
  same field for its own keys.
- **Login:** the page password (set it, change it), **Log out** (ends every session) and the read-only viewer.
- **Libraries:** library addresses and, per library:
  - a **Mode** (see the table below; **What do these types do?** under it says what each does; the same types and
    **Suggested** pills as the wizard's step 3). Making a library **Read only** is saved at once (nothing to plan: its
    formats stay in the arr, and the writers stop using it at their next run). Any other type is staged on Changes to
    apply and takes effect with the next plan and Apply; the confirm lists what it adds in words. The first start's config and the wizard write the mode
    directly,
  - a **score_profiles** picker with a tick box for each quality profile the last Apps check read, with how many
    formats it scores,
  - a **language guards** tick box for Managed libraries,
  - **Per-title copies: Keep, Efficient** tick boxes for a Managed library with a ladder that isn't 4K
    (`features.variants`; saved with the row, used at the next plan). Ticking one gives the library's title rows
    their Stage button. A Read only, 4K, anime or language-guards-only library says why it has none.

  A library added from an archived appdata copy (a name starting `_archive`, possible on installs from 1.0.0) is marked
  **archived copy**; its **Remove…** takes it out.

  **Find libraries on this server** (a panel at the top of Add or remove a library, local or SSH connection) lists
  every arr in the appdata share, ticks the Radarr and Sonarr that answer and aren't libraries yet, and **Add
  ticked…** adds them Read only in one save, at most 20. **Add one by hand** (a Radarr or Sonarr, Read only until you
  make it Managed, its key variable named for you; refused for a name another setting still holds, or a key variable
  another library or app uses) and **Remove a library** (refused while another setting still names it: a protected list,
  Leaving Soon's libraries, Bazarr's or sub-audit's libraries, the Apps check's skip list or 4K pairs, a media
  server's sections or watch-audit's rules; its confirm says what stops) are folded below. Neither touches the arr. On a config the first start
  wrote, a banner at the top has **Start the jobs**, which ends the first-start quiet; libraries stay Read only and
  every writer keeps its own switch, off.
- **Schedule:** turn jobs and the upgrade search on or off and set their times. Turning on a job that writes on its
  own is a danger confirm.
- **Notifications:** notification targets with Send test, a badge per variable saying whether its value is saved,
  optional `token_env` for ntfy and `urls_env` for Apprise, and the built-in Gotify, Pushover, Telegram and Slack
  targets; a read-only **Preview** of what the daily digest and the weekly report would send now; a **Delivery log**
  of each notification's target kind, alert key and HTTP status; and **Mute…** per alert key for 1, 7 or 30 days or
  until unmuted. See [notifications.md](notifications.md).
- **Integrations:** a card per block in three groups: Download clients (qBittorrent, Transmission, Deluge, rTorrent,
  SABnzbd, NZBGet; the three in the middle have **Test the connection** and are only read until their own **Turn …
  buttons on…**), Media servers
  (Plex, Jellyfin, Emby) and Other apps (Tautulli, Seerr, Bazarr, Prowlarr), then the **Webhooks**. Each card has a Set up / Not
  set up / Found on this server badge, one line on what it is for, and Set up or Edit opening its form. **Look for
  apps** finds them for you; an address read from an arr's own settings says **Suggested from Radarr's download
  client** (with a static connection, **Suggest from Radarr and Sonarr** asks only the arrs); see
  [integrations.md](integrations.md#media-servers-and-request-apps). Forms hold
  addresses, folders, timeouts and the *names* of key variables, never a key; an empty field takes a setting back to
  its default. The forms never turn a writer on; the exceptions are each torrent client card's **Turn … buttons on…**
  (`qbit_writes.enabled`, `transmission.writes`, `deluge.writes`, `rtorrent.writes`), a red confirm with a tick box
  (**Turn off…** is one plain save).
- **Rules:** queue cleaning rules and Leaving Soon rules. Leaving Soon rules end with **Libraries**: one row per
  library that isn't Read only, with its media server (Plex, Jellyfin or Emby; the only one you have is the default),
  its library there (the names the last media check read are suggested) and its two day rules; **Save libraries…**
  is a confirm page, and it adds the library to that server's **Libraries it may change** when it isn't there. A
  media server card's **Libraries it may change** is the same list (`sections`). The Queue cleaning rules card also has **Removing torrents
  from the client** (on by default, `queue_clean.remove_from_client`): **Turn off…** is one plain save and keeps a
  removed torrent's files; **Turn removing from the client on…** is a red confirm, since removed torrents' files are
  deleted from then on.
- **General:** host names, theme (dark by default; Light or Auto follows the browser), **Connection** (static or
  local: each library's url and key, or the server address the arrs' ports answer on and the appdata folder),
  **Folders** (`storage.path_map`: where the arrs' media folders are mounted in this container, one `arr path =
  path here` a line, each arr path once; File integrity scan, the storage walk and Quarantine need it; blank takes the
  folders out and keeps the block's other settings and `_` notes), and **Safety checks**: one row each for the upgrade search's cache, mover and parity checks,
  either **Read it from** a path or **This server has none: don't wait for it** (a red confirm names what stops being
  checked; the queue, disk, indexer and arr-health checks can't be skipped here),
  **Quarantine** (**Turn quarantine on…**, a red confirm; see [storage.md](storage.md#quarantine)) and
  **Config backups**: each backup's time and size, a redacted **Diff** against the live config, and **Roll back…**
  (the backup must load first, the current file is backed up before it is replaced, and the Activity log records it;
  `secrets.json` is never rolled back). It works in safe mode too (a config refused at start: the page is up with
  nothing running), and the service restarts on the rolled-back file
  ([diagnostics.md](diagnostics.md#safe-mode-the-config-was-refused-at-start)). Roll back…'s confirm lists every
  change in words, in red when a mode, ladder, score or library changes (Check config then fails until a plan and
  Apply); a mode it sets takes effect at once. Below them, **Rank moves copies** lists each `rank-moves.json` copy an
  Apply kept, each with its own **Roll back…** (a confirm lists each group whose rank changes; off while changes are
  staged; then plan and Apply so the arrs get the old scores).
- **Import settings:** read another tool's settings file (Recyclarr, Configarr, Huntarr, Cleanuparr, Maintainerr and
  more), tick the parts you want, then **Stage these**; nothing changes until you plan and Apply. See
  [import.md](import.md).
- **Webhooks** (on Integrations): Radarr, Sonarr, Tautulli, Seerr, Jellyfin and Emby can call the page on an import,
  upgrade, rename, grab, health issue, Recently Added, new item, playback stop or request, so the matching checks run
  within minutes instead of at their next timer. Each source gets its own secret URL, shown once (Rotate makes a new
  one); the Activity log lists recent calls. A webhook only queues jobs: read-only ones, and writers only if you
  already turned them on. **LAN only: never publish these URLs through a public tunnel (such as Cloudflare Tunnel) or
  a reverse proxy.** Setup per app: [integrations.md](integrations.md#webhooks).

| On the page (Libraries → Mode) | In the config | What Optimizearr does to the library |
|---|---|---|
| **Read only** | `"mode": "protect"` | No plan, apply or scheduled writer. The page's one-title buttons still work (Search, Grab, Remove…, Replace file…, Delete this copy…, the Apps fixes). Add `"rename": true` to allow the naming fix only |
| **Managed** | `"mode": "tiered"`, `"ladder": "standard"` (Radarr) or `"tv"` (Sonarr) | Writes the custom formats and scores of the full rank ladder into the profiles you tick, after you apply a plan |
| **Managed, own ladder** | `"mode": "ladder"` | The same, with a short list of groups of your own (for example a cartoons library). Set in the config file |
| **Language guards only** | `"mode": "addon"` | Leaves your formats alone and adds only the language blocks |
| **Managed (4K)** | `"mode": "addon"`, `"pack": "uhd"` | Leaves your formats, profiles and qualities alone and adds TRaSH's 2160p HDR / Dolby Vision / Atmos formats and scores, plus the language guards that suit it. Offered only on a 4K library (name says 4K/UHD/2160, a 2160p profile, or `"uhd": true`) |
| **Managed (anime)** | `"mode": "addon"`, `"pack": "anime"` | The same with TRaSH's anime formats (fansub tiers, versions, raws and dubs refused; dual audio and 10-bit allowed). On Sonarr, set each anime series' type to Anime |

Other places on the page:

- **Support bundle** (System → Tasks and logs → About, once the page has a login): a .zip for an issue report with
  the config (keys, passwords, host names and IPs replaced), versions, job results, the last config check and edits-in-the-arrs output
  and the end of each log, all redacted. No library titles unless you tick the box, and never `secrets.json` or a key.
  Read it before sharing.
- **For dashboards:** `/api/summary` (JSON) and `/metrics` (Prometheus); pages send an ETag, so a dashboard polling
  `/api/summary` gets a 304 when nothing changed. See [integrations.md](integrations.md).

## Buttons that act

Every button that reaches an arr needs a page password and the login (once, as in the arr apps). They are
rate-limited, journaled in `journals/actions-*.jsonl` and listed on the Activity log. They can't change a profile,
format or setting, delete a title or more than one file, or act on more than one title; those stay behind plan →
Apply. `arrtool.py act --do …` is the same from a terminal. The full list, with each gate in code, is
[write-gates.md](write-gates.md).

Without a confirm page (they work on any library in the config, Read only ones too):

| Button | Where | What it does |
|---|---|---|
| **Interactive Search** and **Grab** | Title pages, Wanted, To fix, Upgrades | The arr's own release list for a title, season or episode, best first with languages and rejections; Grab takes one release from it |
| **Search now**, **Search season**, **Search episode**, **Rescan files** | Why not cards, Wanted, To fix, title pages | The arr's own search or refresh for one title, season or episode |
| **Search subtitles** | Title pages, To fix | Bazarr searches that title now |
| **Resume SABnzbd**, **Resume NZBGet** | To fix | Resumes a paused Usenet client |
| **Grab now** | Queue | Releases one download a delay profile holds |
| **Refresh in Plex** | Media servers, To fix | Plex rescans one item (no undo needed) |
| **Skip in upgrade search** (7, 30, 90 days or for good) / **Stop skipping** | Upgrades, Upgrade search, Why not, To fix, title pages | Only this tool's upgrade search state; refused while the search runs |

With a confirm page that says what will happen:

| Button | Where | What it does | Undo |
|---|---|---|---|
| **Monitor… / Unmonitor…** | Title pages, To fix | One title or season | The other button |
| **Remove…** / **Remove and blocklist…** | Queue | A queued download (a torrent from its client too, unless it shares files with another torrent; a Usenet download is only dropped from the arr's queue, SABnzbd keeps it); blocklisting searches again | None |
| **Replace file…** | To fix (broken files), title pages | Deletes one file through the arr, then searches again | The arr's Recycle Bin |
| **Delete this copy…** | Storage → Copies side by side (movies), duplicates | One file through the arr; the copy's title is then unmonitored there | The arr's Recycle Bin |
| **Import…** / **Force import…** | Queue | A needs-you or held download (above) | None |
| **Unblock…** | Queue | One blocklist entry (with **Unblock and search**) | None |
| **Rename…** | Mis-scored files | One title, or one season of a series, after listing the arr's own old → new names | Rename back in the arr |
| **Refresh in Jellyfin/Emby…** | Media servers, To fix | One item | None: it only rescans |
| **Put the date back…** | Media servers, To fix | One item's date added (plex-addedat's or media-addedat's own rules, journaled) | Undo this run… |
| **Keep this copy** / **Hold out (this run only)** | Leaving Soon | Holds the title out in Leaving Soon's own state; **Keep this copy** also stages it as a Keep this copy entry (no Plex or arr call) | Unstage the staged entry |
| **Stage: Keep this copy** / **Stage: Efficient** | Upgrade search give-ups, Upgrades, To fix, Why not, title pages, Leaving Soon (bulk: **Stage selected**, at most 50) | Stages the title into `overlay.json`'s Keep or Efficient list, for libraries that aren't Read only and take that variant. The id comes from the last audit or an entry already in `overlay.json`, never from the page | Unstage on Changes to apply |

Other bulk buttons: **Hide selected for 30 days** on To fix (up to 200, the service's own state only) and **Rename
selected…** on Mis-scored files. **Select all on this page** is a plain link (`?select_all=1`) that renders every
tick box ticked; there is no script.

### Apps fix buttons

Some rows on **Apps** (and the matching To fix health rows) have a fix button, on any Radarr or Sonarr in the config
(Read only ones too; never Lidarr, Readarr or Whisparr). Each asks first on a confirm page that shows the exact
setting now → after (read from the app just then), changes that one field of that one record and nothing else (the
client compares every other field with what the app has), reads it back, and is journaled without the record (indexer
and app records carry keys and cookies). **Changed from this page** lists the last 7 days of them with **Undo…**,
which writes the old value back the same way.

| Button | What it changes |
|---|---|
| **Retest…** / **Retest all…** | A failing Prowlarr indexer: Prowlarr's own test (no setting changes) |
| **Retest indexers…** | The arr's Test All |
| **Disable…** | A failing, slow or never-grabbing Prowlarr indexer |
| **Lower its priority…** (Indexers: **Set it to 50 (lowest)…**) | A slow indexer's priority, to 50 |
| **Set the suggested priorities (N)…** (Indexers) | Each indexer's priority to the scorecard's suggestion (1..50), at most 20 |
| **Sync now…** | Prowlarr's Sync App Indexers, for an app that lacks indexers |
| **Turn it on…** | Reject Blocklisted Torrent Hashes on the arr's torrent indexers |
| **Prefer torrent…** (or usenet) | A delay profile whose protocol has no client |
| **Set Do not Prefer…** | Propers and Repacks |
| **Set Only for Bulk Season Releases…** | Sonarr's Episode Title Required |

Two have a red confirm page with a tick box the server checks too: **Delete…** a Prowlarr indexer whose definition is
gone (Prowlarr can't open or save it, so it can't be disabled first; no undo), and **Stop checking…** for an
unreachable library marked `"archived": true` (or named `_archive…`), which takes it out of Optimizearr's own config
(the arr is not touched; while another setting still names the library, that setting is shown, linked, in place of
the button) with **Put it back…** as its undo while nothing else in the config changed. A cutoff score
above what a profile's formats can reach has no button: the row says why and links to Changes to apply.

## How the page behaves

- **Confirm pages** are a dialog with Cancel and the button: red where files are deleted or a release blocklisted,
  amber where the change can be undone, and each says its undo.
- **After a button**, the page you come back to shows what happened in a banner at its top, and a button on a row
  further down comes back to that row with the table open. A slow button (Interactive Search, Import, Replace file…
  or Delete this copy…, the Queue's bulk removal) shows a **Working…** page that checks every 3 seconds.
- **Tables** sort by clicking a column heading; the Queue and the Activity log have one-click filters; Interactive
  Search uses the arr apps' columns. Long sections fold: click a section's heading to close it, and a long table shows
  its first 20 rows with **Show N more** under it. Paged lists, confirm pages and forms are never folded.
- **Labels:** codec, quality, protocol and score labels are outlined; filled colours mean a status (green done,
  amber look at this, red act on it). Notes under a section are a lead line and a short list, with the longer tail
  folded under **More**; a form field's help sits under the field.
- **On a phone** the sidebar folds behind a **Menu** button (the keyboard reaches it too), and a wide table becomes
  one card per row, with its labels.
- **No JavaScript.** Every page works without a script.
- **Old addresses** keep working: /fleet, /scorecard, /plex, /why-not, /history, /activity-log,
  `/settings?tab=backups` and the old queue-cleaning and Leaving Soon cards on `/settings?tab=integrations` redirect,
  with their query, to Apps, Indexers, Media servers → Plex, Upgrade search, the Activity log, Settings → General →
  Config backups and Settings → Rules.
- To serve the page under a path on a reverse proxy (`service.url_base`), or to have About say when a newer release
  is out (`service.update_check`, off by default), see [integrations.md](integrations.md).

## Login

**The page has no login until you set a password on Settings or give it a token.** Without a login it can't write to
Radarr or Sonarr (Apply needs one), but anyone who can reach it sees your library names and can stage changes, run
read-only jobs or stop the upgrade search. Keep it on your LAN.

### Setting the first password

Setting the first password on Settings takes the one-time **setup code** the service prints in its log at start
(`docker logs optimizearr`, or on Unraid the Docker tab → the container's **Logs**; it is also in `setup-code.txt` in the state folder), so nobody else on the network can
claim the page first. Or set `OPTIMIZEARR_TOKEN` on the container.

Once there is a login, every page, the API and `/metrics` need it:

- by `/login`: a cookie that lasts 30 days; a page opened before logging in is opened again after it (a path of this
  page only);
- or by `Authorization: Bearer …` (scripts sending the header need no `Origin`). A bearer token alone reads pages and
  the API and can press Run now, Stop upgrade search and Hide; every other button (Apply, page commands, Settings, imports
  and every Changes POST) is same-origin only and needs the browser login.

`/healthz` stays open for the healthcheck. `"service": {"token_for": "post"}` protects only the actions and leaves the
pages readable by anyone who can reach them.

### Lost the password

No restart is needed: the page reads `secrets.json` again on every request, and opening **Settings** with no password
set makes a new setup code, prints it to the container log and saves it in `state/setup-code.txt`.

1. Open `secrets.json` in the config folder (Unraid: `/mnt/user/appdata/optimizearr/secrets.json`) in a text editor.
   Stopping the container first is safest, so nothing writes the file while you edit it.
2. Remove the whole `"page": {…}` entry, and the comma before or after it so the file is still valid JSON; leave every
   other line (your saved keys and the session entries). A file that can't be read locks the page instead of opening it.
3. Save the file and start the container (or leave it running).
4. Open **Settings**: the page asks for a setup code. It is in the container log (`docker logs optimizearr`, or the
   Unraid Docker tab → the container's **Logs**) and in `state/setup-code.txt`.
5. Enter the code and a new password.

Lost the token (`OPTIMIZEARR_TOKEN`)? Remove the variable from the container and restart it.

### A read-only viewer

For dashboards and for people who should only look, make a **read-only viewer** on Settings → Login: a viewer token
(shown once; for Homepage, Uptime Kuma, Prometheus) and/or a viewer password (for `/login`). A viewer sees every page
and API except Settings, with the buttons hidden, and every POST it sends is refused
([integrations.md](integrations.md#read-only-viewer)).

### Behind a reverse proxy or a host name

- Behind an HTTPS reverse proxy, set `"service": {"secure_cookies": true}` so the cookie gets the `Secure` flag (a
  `trusted_proxy` that sends `X-Forwarded-Proto: https` sets it too; the header from anyone else is ignored). When
  the page is reached through a reverse proxy without a token, the status page and `doctor` warn.
- Open the page by the server's IP address. To use a host name instead (for example `tower.local`), list it in
  `service.allowed_hosts`. Other names get a 421, which stops another web page from reading it through DNS rebinding.
- `"service": {"bind": "127.0.0.1"}` limits the page, and the Cloudflare cache on 8191 when it runs, to the host.

### Single sign-on behind Authentik or Authelia (ForwardAuth)

If the page sits behind a reverse proxy that already logs you in (Traefik, Caddy or nginx with Authentik or Authelia), the proxy can vouch for you instead of the page's login. Keep the page password (or token) set: ForwardAuth is an extra way to log in, and the page stays protected when reached directly. **Anyone the proxy vouches for is the owner:** they can Apply, press the buttons and change Settings without the page password, so let the proxy admit only you. Then add:

```json
"service": {"trusted_proxy": {"cidrs": ["172.18.0.5/32"], "header": "Remote-User"}}
```

- `cidrs`: the proxy's own address as the container sees it, as a `/32` (give the proxy a fixed address on its Docker network). Don't list the whole Docker network: Docker hands some connections to the page from the network's gateway (IPv6 connections to an IPv4-only container, connections from the host itself), and every other container on that network is inside it too, so any of them could send the header and act as you. The status page warns when a range is wider than one address. Only a request whose TCP peer is inside one of these and that carries the header (once, not empty) counts as logged in. `X-Forwarded-For` is never used to decide that. A CIDR wider than `/8` (IPv6 `/16`) is refused.
- `header`: the header the proxy sets to the user name after its check. **Authelia** sets `Remote-User`. **Authentik**'s proxy outpost sets `X-authentik-username`.
- The proxy must strip that header from incoming requests and set it only after a successful check (Authelia's and Authentik's ForwardAuth middlewares do: in Traefik list it under `authResponseHeaders`; in nginx use `auth_request_set` and `proxy_set_header`). Don't publish the page's port beyond the proxy: anything inside `cidrs` can claim any user.
- The header from any other address is ignored, so the LAN still has to log in. The status page warns when ForwardAuth is set but the page has no password or token.
- A proxy that doesn't log you in (Cloudflare Tunnel, a plain nginx): list it with `"header": null`. The page then only trusts its `X-Forwarded-For` (so a stranger's wrong passwords slow down only the stranger, not every login through the proxy) and `X-Forwarded-Proto`. The status page names an unlisted proxy it sees in front of a page with a login.

## Alerts

Set `notify.ntfy_url` (or `notify.targets` for Gotify, Pushover, Telegram, Slack, Apprise, Discord or a webhook; see [notifications.md](notifications.md)). Alerts come in three levels:

- **High**, pushed at once: the config check failed, the queue cleaning safety stop, an unreadable config (queue removals and the upgrade search pause until it reads again), the upgrade search stopped on an error, a new Apps danger or health error, a job failing twice in a row, a disk forecast under 14 days, a config refused at start, a service error, torrents that mover-pause or space-pause still holds stopped, a failed Apply from the page, and state not writable. Each opens a problem shown at the top of the status page. You get one notification, reminders after 24 h and 72 h, and a "resolved" notification when the check passes again.
- **Low**, sent quietly and at most once a day per kind: a new release group, a newly looping title, TRaSH or Dictionarry list changes, a job's first failure, a safety check holding the upgrade search for over 12 hours.
- **Digest**, one notification a day at `notify.digest_at` (08:00): edits in the arrs (drift), plus any low alert raised during `notify.quiet_hours`.

A weekly report is sent at `notify.weekly_at` (`"Sun 09:00"`). Old audits, plans, journals and backups are removed after the nightly audit (`service.retention`; the newest backup of each library is always kept, and journals stay at least 30 days because Undo reads them).

`notify.levels` moves a kind to another level (`{"drift found": "low"}`). The config check, the safety stop, the config alert and state not writable always notify.

Schedules live in an optional `service` block (defaults shown in `config/instances.example.json`); times follow `TZ`.
