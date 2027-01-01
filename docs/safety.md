# Safety and undo

A tool that writes to Radarr, Sonarr, your torrent client and your media server can do a lot of damage in one bad night. So
Optimizearr starts Read only: nothing writes on a schedule until you turn that job on, and nothing else writes until
you press a button. A button that changes something in your apps shows a confirm page first, saying what it will do and
how to undo it (the [one-click commands](#how-a-write-is-gated), such as a search, are the exception). Every write is journaled before
it is sent, and the **Activity log** lists them all in words. Most changes can be undone from the page; this page lists which can't, and why.

This is the user's guide. The full list of writes, each with its gate in code, is
[write-gates.md](write-gates.md), written for contributors and reviewers.

**On this page:** [Questions people ask first](#questions-people-ask-first) ·
[What is off until you turn it on](#what-is-off-until-you-turn-it-on) ·
[How a write is gated](#how-a-write-is-gated) · [The Activity log and the journal](#the-activity-log-and-the-journal) ·
[Every undo](#every-undo) · [Backups and restore](#backups-and-restore) ·
[The state database](#the-state-database)

## Questions people ask first

| You might ask | The answer |
|:---|:---|
| **What runs on its own?** | Checks that only read, and the re-check a minute after each fix or Settings save. Queue cleaning runs every 30 minutes but only reports. Every writer starts off; turning one on is a red confirm that names what it will do |
| **A way to stop everything?** | **Pause all changes** (Settings → General) holds every writer at once: nothing is sent to an arr, a client, a media server or the disk, jobs run as reports, and a banner shows on every page. Alerts, checks that only read and Interactive Search still run, and Radarr, Sonarr and your download clients go on by themselves |
| **What deletes library files?** | Only buttons you press, each with a confirm page, a cap and a re-check just before. And, once you turn it on, [imported fake episodes](queue-cleaning.md#fake-episodes): at most two a day, into the Recycle Bin |
| **What deletes torrent files?** | A queue item's **Remove…**, Queue's **Remove the N flagged downloads…**, **Undo this search run…**, a torrent's **Remove with files…** (rTorrent's only into the quarantine), and queue cleaning once you tick its *remove*. That one also takes a public torrent's files unless you turn **Removing torrents from the client** off. On the command line, `queue-review --apply` can take a public torrent out of its client too, with its files |
| **Usenet?** | Never deleted, moved or blocklisted; only taken off the arr's queue |
| **Cross-seeds, private trackers?** | Kept in the client when files are shared or [hardlinked](glossary.md#hardlink), when marked [private](glossary.md#private-trackers), or when privacy can't be read. Share limits are never lowered |
| **Read only libraries?** | No plan, apply or scheduled job writes there unless you allow it. The page's one-title buttons (Search, Grab, Remove…, Replace file…, Delete this copy…) and the Apps fixes still work there, behind their confirm pages |
| **My indexers?** | 5 searches every 15 minutes by default, at most 150 a day; it waits in quiet hours and near Prowlarr's query limit. Caps are yours to set |
| **Undo?** | An apply restores from its backup. Tags, categories, date fixes, Apps fixes and quarantine moves have **Undo**; deletes, renames and searches don't, and say so |
| **Phone home?** | No telemetry. Two daily jobs read TRaSH Guides' and Dictionarry's public files from GitHub; the update check and the weekly Templates download are off |
| **The page?** | Every setting and button works without JavaScript; its own small script only, under a strict CSP (no inline script, no eval), same-origin POSTs, a setup code for the first password, a viewer login. If you turn it on, people at home can [look without a password](status-page.md#password-for-me-home-can-look). No HTTPS of its own |
| **Before a password is set?** | The page is locked: it shows only how to set one. **No login on this network** (your choice, with the setup code) lets anyone on your LAN read every page, stage changes, run jobs that only read, hide rows and stop the upgrade search; no press changes an app and Settings can't be saved. Jobs you turned on keep running |
| **A bad config?** | [Safe mode](diagnostics.md#safe-mode-the-config-was-refused-at-start): the page is up, nothing runs, **Roll back…** works |

## What is off until you turn it on

- **Every library starts Read only** (`protect`). A library you never listed counts as Read only too. Nothing is
  written there by plan and apply or by a scheduled job unless you opt in (a rename-only library,
  `queue_clean.protected_libraries`, searches in `sweep.protected_libraries`; each is a tick box on Settings → Libraries → Read only libraries,
  behind a red confirm). The **Deleted file check** only lists the titles that lost files there. The page's one-title buttons (Search,
  Grab, Monitor, Remove…, Replace file…, Delete this copy…) and the Apps fixes work on every library, Read only
  included, each behind its own confirm page where it changes something.
- **Every job that writes on its own is off:** the upgrade search (once on, it also puts back the release group on
  imports since its last run, up to 30 days back, that lost it and renames them, unless `sweep.repair_imports` is false), fixing broken imports (repair-imports), keeping
  Plex's (or Jellyfin's, Emby's) date added after an upgrade (plex-addedat, media-addedat), Leaving Soon, refreshing
  the arr after a file you deleted (detect-deletions), and pausing torrents for the mover or when space runs low
  (mover-pause, space-pause), and testing failing indexers again (indexer-retest, which also needs its own tick to send
  anything). The cross-seed request after an upgrade (`cross_seed.trigger_after_upgrade`) is off too.
  Turning one on (Settings → Schedule) is a red confirm page that says what it will do unattended. Queue cleaning
  runs from the start but only reports until you tick its *remove* box on the same page
  (`service.jobs.queue-clean.apply`). The torrent tag, signal and category jobs are off; once turned on they also
  only report until you tick their *apply* box, and they need the torrent client's buttons on (Settings → Integrations →
  qBittorrent → **Turn qBittorrent buttons on…**, `qbit_writes.enabled`; Transmission, Deluge and rTorrent each have
  the same switch on their card, `writes` in their block, off by default).
- **Keep it fixed is off** (1.0.7, Settings → Rules → Keep it fixed): one switch per kind of fix (Reject Blocklisted
  Torrent Hashes on new indexers, Prefer torrent while there's no Usenet client, newly fed date fix libraries, indexer
  priorities from the scorecard, fake 4K labels and missing audio language, the files there now first). Each is turned on by a
  red confirm; then the `keep-fixed` job makes that same fix by itself, a few a run, never on a Read only library and
  never over a value someone set by hand (it leaves it alone and says so, and stops for a library where its fixes
  are changed back twice). Every change has the single fix's own undo, and each run that changes something sends one
  notice. Its dry run is shown under each switch.
- **Queue cleaning's removals take a torrent's files.** Once its *remove* is ticked, a removed torrent leaves
  its client with its files: **Removing torrents from the client** is **on by default** (Settings → Rules → Queue
  cleaning rules, `queue_clean.remove_from_client`). **Keep files in the client…** there is one save and leaves removed torrents in
  the client; turning it back on is a red confirm. It never deletes Usenet data, a private or cross-seeded torrent,
  or one below its seed target.
- **Removing imported fake episodes is off** (`queue_clean.remove_imported_fakes`). A red confirm turns it on. Then at most two
  files a day go, into Sonarr's Recycle Bin, never without one ([what is proven](queue-cleaning.md#fake-episodes)). While queue
  cleaning removes downloads, a proven fake that is still in the queue goes at once, without strikes.
- **Removing torrents left behind is off** (`queue_clean.remove_left_behind`). A red confirm turns it on. Then queue cleaning deletes a
  stalled torrent that it once took off a queue but had to leave in qBittorrent, with its data, once nothing keeps it there.
- **A nearly finished torrent that stopped is given up on after 3 days**, but only if you set *Leave alone past*. It goes with all
  it already has (`queue_clean.give_up_days`; 0 is never).
- **Slow torrents are blocklisted and searched again** once *Remove: slow* (off by default) and queue cleaning's *remove* are
  both on. This is on by default (`queue_clean.slow_blocklist`); its **Turn off…** is on the same card.
- **Bulk deletes are off** until their own switch: quarantine, **Empty expired…**, Leaving Soon's **Delete
  ticked…**, the torrent clients' removal buttons. None of them ever runs on a schedule. The one-item buttons (**Replace file…**
  and **Delete this copy…** for one library file, a queue item's **Remove…**) need only the page login. Each shows a
  confirm page naming that one file or download, red with a tick box when the arr has no Recycle Bin or when a
  torrent's files leave its client. A queue item's **Remove from the queue, keep the torrent…** takes only the arr's
  queue record (amber: the torrent and its files stay in the client).
- **No press on the page changes an app without a page password.** Jobs you turned on keep running, with or without
  one. Until you choose a login, the page shows nothing and does nothing ([Login](status-page.md#login)). With **No
  login on this network** it can't apply, restore, save the config or press a button that writes to
  an arr, a client or a media server, but anyone on your network can read every page, stage and discard changes, run
  jobs that only read, hide rows and stop the upgrade search. Set a password and keep the page on
  your LAN.
- **The upgrade search waits for proof.** It starts only after the **Config check** (`verify`) passes for the exact config
  in use, and every apply locks it again until the next pass.

## How a write is gated

- **Plans, not surprises.** Formats, scores, profiles and naming change only through plan → apply. `apply` refuses a
  plan that is out of date, backs up first, reads every change back and fails unless a fresh plan comes back empty.
- **One fixed shape per write.** Each write the tool can send (a monitor flag, a tag, one torrent's share limits) is
  an exact call checked in code; anything else is refused.
- **Confirm pages.** Every button that changes something in your apps shows a confirm page first, except the one-click
  commands: search, refresh, grab one release you picked or one that waits in the queue, search subtitles, test an indexer
  again (**Retest**, **Retest all**), and resume SABnzbd or NZBGet. Hide, Skip, Leaving Soon's Keep and staging a change
  are one click too: they change only Optimizearr's own notes.
  The confirm page is amber when the change can be undone, red with a tick box when it deletes or can't be undone. A
  rename is amber (no file goes); many files at once have the tick box too, as no button puts the old names back. It
  says what will change and its undo, or says "none" plainly. To fix's blue bulk confirm has a tick box too (below).
- **The big confirms carry a single-use token.** Apply, a Settings save with a danger tick box, Remove a saved key,
  the viewer token and password, and a webhook's Rotate and Remove go through only with the token their own confirm
  page carries.
  - The token is kept in memory only, and is good once, for 10 minutes.
  - It is bound to that login and to exactly what the page shows.
  - So `confirmed=1` alone, sent by a script, writes nothing.
  - Pressing the buttons works as before.
- **A person pressed this.** When the browser sends Fetch Metadata (HTTPS and localhost), a confirmed write that a person
  didn't press is written to the service log. `service.fetch_metadata_gate: "enforce"` refuses it instead.
  `"report"` is the default. Safari doesn't send the header that says a person pressed, so `"enforce"` refuses every confirm
  opened in Safari over HTTPS: leave it on `"report"` if anyone uses Safari. Requests without Fetch Metadata (plain HTTP on the LAN, curl) work as before.
- **Search now in place.** With the page script on, Search now, Search season and an episode's Search now run without
  a page load. They send one title, one season or one episode in one library, with the same checks, limits and
  journal as the page.
- **Caps and re-checks.** Bulk buttons are capped per press (20 by default for quarantine and the torrent buttons), and each
  item is checked again right before it is sent. Queue cleaning removes nothing from a library where one run would
  remove more than `queue_clean.max_removals` (25).
- **To fix's bulk commands.** Tick rows, then press a section bar's button: **Search the ticked…**, **Search
  subtitles for the ticked…**, **Rescan the ticked…**, **Refresh the ticked in Plex…**, **Unmonitor the ticked…** or
  **Skip the ticked for 30 days…**.
  - Each is only the row's own one-title button, sent once per title. Never a delete, a move, a grab or a monitor
    turned on.
  - Capped per press: 10 searches or unmonitors, 20 rescans or Plex refreshes, 40 skips. The page sends at most 40
    commands in 10 minutes, all buttons together.
  - A blue confirm page lists every command first, and the rows left out and why. It sends nothing.
  - Unmonitor, Monitor, Skip and Allow upgrades need the tick box *I checked the list: unmonitor these 3 titles* (the
    count in the words, and on the button). Without the tick nothing is sent and the confirm shows again; arrtool
    refuses those bulk commands without it. Search, Search subtitles, Rescan and Refresh in Plex delete nothing, so
    their confirm has no tick box (1.1.2, the owner's decision).
  - A forged list, a command twice, or more than the cap refuses the whole press.
  - Each command is checked again right before it is sent: a row fixed or hidden since is left out.
  - Each is logged in the Activity log, as the single button is. [write-gates.md](write-gates.md) has the details.
- **Things it never does:** delete or blocklist a Usenet download (the arr's Remove Failed would then delete its
  data); delete a torrent's files when another torrent or a hardlink shares them (it removes the torrent and keeps
  the files); take a cross-seeded download out of its client when cleaning the queue; or change a login or
  credential in another app.
- **Newer arr versions:** writes to a Radarr or Sonarr major version newer than the one tested are refused until an
  update, or until you list it in `decisions.allow_untested_arr_versions` (your call;
  [diagnostics.md](diagnostics.md)). HolyArrs, Readarr and Whisparr are only read, whatever that list says, and so
  does Lidarr, apart from the queue cleaning you allow in `queue_clean.protected_libraries`.

## The Activity log and the journal

Every write is journaled **before** it is sent: an *attempt* line, then *ok*, *error* or *unknown* (sent, but no
answer). Each line holds ids, names, the fields changed and their values before and after, never a full record, a
key, a cookie or a password. Plan and apply journal to `journal.jsonl` beside their backup; the page's buttons to
`journals/actions-*.jsonl`.

**Activity log** (System, `/activity`) shows every write, webhook call, backup and config save as one list in words,
with title links, a type filter and an **Last night** filter (20:00–08:00, with job runs and imports) for "what did it
do while I slept?". Below it, each journal with its undo; **Undo** lists every run that can still be undone.

Journals are kept at least 30 days, because Undo reads them (`service.retention` removes older ones after the
nightly audit; the newest backup of each library, and its newest and oldest from before an Apply, are always kept). A
journal also stays while a file it moved is still in the quarantine: **Empty expired…** needs it.

## Every undo

From 1.1.2 the page lists them all in one place: **All undos** (`/undo`, the second tab of Changes to apply), newest first, each row with what it undoes, when, and its own button (which shows what goes
back and asks first), or "No undo" and why.

| What changed | Undo |
|---|---|
| An apply (formats, scores, profiles, sizes, naming, settings) | **Undo this Apply…** on the Apply's card on Changes, or **Changes to apply → Undo an apply → Restore…** the pre-apply backup, or `restore DIR` ([below](#backups-and-restore)) |
| A restore | **Restore…** the pre-restore backup it took first |
| A Settings save, an import | **Settings → General → Config backups → Roll back…** (each save keeps the old file; a redacted **Diff** first) |
| A rank move (applied) | **Settings → General → Config backups → Rank moves copies → Roll back…** puts back the `rank-moves.json` copy an Apply kept (a red confirm lists each group whose rank changes), then plan and Apply so the arrs get the old scores; or **Ladder → Groups → Ranks in use → Stage: this version's rank** (or stage the old rank), then Apply |
| A title given a style (Keep, Efficient, one of yours), applied | Stage its old style again, or **Settings → General → Config backups → Copies of the style lists → Roll back…** (stages every title that differs), then plan and Apply |
| A staged change not applied yet | **Unstage**, or **Discard staged changes…** |
| A plex-addedat, media-addedat or Leaving Soon run | **Undo this run…** (Media servers, Leaving Soon, or the Activity log for each run): a dry run on a red confirm page, then each item read again before it is put back |
| An Apps fix button (disable an indexer, set a priority, a setting) | **Apps → Changed from this page → Undo…** (7 days) writes the old value back |
| Monitor / Unmonitor | The other button |
| A quarantine move (and Remove with files into the quarantine) | **To fix → Storage ideas → Move back…**, also beside its dated folder on Storage → Quarantine, for 30 days ([storage.md](storage.md#quarantine)) |
| Torrent tags (qBittorrent, Transmission's labels), skipped files, seed without limit, a category move (qBittorrent, Deluge, rTorrent) | **Undo** on To fix → Storage ideas (removes only the tags it added; old priorities, limits and category back; Deluge's skipped-files Undo only while the torrent is unfinished) |
| Torrents mover-pause or space-pause stopped | They start again on their own; To fix → Storage ideas has a button to start them now |
| Relabeled release groups, repair-quality, the upgrade search's import and quality repairs | **Undo this run…** on All undos or Activity log → Undo: a dry run on a red confirm page, at most 200 files a press (or `undo-labels JOURNAL --apply`, `repair-quality --undo JOURNAL --apply`) |
| **Give the real group…** (legacy files) | **Undo this run…** on Activity log → Undo, or `legacy-relabel --undo JOURNAL`, then with `--apply --understood`: the old group and the old name, title by title |
| **Delete this copy…**, **Replace file…**, Leaving Soon's **Delete ticked…** | The arr's Recycle Bin, if it has one set (the confirm page says when there is none) |
| A blocklist entry | **Unblock…** on Queue |

An Undo of a label leaves a file alone when its number belongs to another title now, and says so (1.3.0).
When Radarr or Sonarr was rebuilt, its titles have new numbers. The audit notices (three or more, and a fifth of the numbers it
knew, belong to other titles). Undo of older label runs, skips and hidden rows are then held for that library. To fix says so
once, and nothing is cleared by itself.

**No undo**, and the confirm page says so: a search (the arr may grab something), a removed queue item or torrent (a
torrent's files can come back if they went to the quarantine), a rename (rename back in the arr), **Empty
expired…**, deleting a dead Prowlarr indexer, and an undo itself (run the job
again instead).

## Backups and restore

- **Pre-apply backups:** `apply` saves each library's formats, profiles, quality sizes, delay and release profiles,
  naming and media-management settings to `<state_dir>/pre-apply-<stamp>/` before it writes, and prints the
  `restore` command if anything goes wrong.
- **`backup` job:** the same snapshot on a schedule (weekly, off until you turn it on), or **Take a backup now** on
  **Undo an apply** (it needs a login). GETs only.
- **Undo an apply** (`/backups`) lists these backups, one group per backup with what it was taken before, and a
  per-library diff of any two (never a backup with itself, never against the library now). **Restore…** (one backup,
  one library; never a Read only library or while the upgrade search runs) shows the restore's dry run on a red
  confirm page (each value that goes back, and how many titles go back to their old profile), takes a pre-restore
  backup, restores, then reads the library back and says what isn't as in the backup. An older backup also takes back the
  later Applies in that library: the page names them first. Last, and only when the library reads back right, it
  monitors the titles again that those Applies unmonitored (Leaving Soon); the confirm names them, because the app looks
  for them again and may download. One without a file now stays unmonitored and is named too (1.3.1): Monitor… on the
  title has a new copy looked for. After an Apply made before 1.2.6 they stay unmonitored, and the restore says how
  many. From a terminal:
  `restore DIR` (dry run), then `restore DIR --apply --understood`. A restore deletes no profile; one made since the
  backup is left and listed.
- **Radarr's and Sonarr's own backups:** listed on the same page. The weekly `backup-check` job (off until you turn it on) opens
  each arr's newest backup zip and checks its database on a temporary copy, so you find out a backup is broken
  before you need it.
- **Config backups:** every config save from the page keeps the previous file in `state/config-backups/`, with a
  one-line note of what the save changed (area names and a count, never a value; an Apply that puts a staged config
  live keeps one too, "Before an Apply: ..."). `secrets.json` is never rolled back. The copies of the style lists
  (Keep, Efficient and your own) that Apply keeps are listed there too (1.3.0), each with a **Diff** and a **Roll back…** that stages the
  difference on Changes: nothing is put back before you run the plan and Apply.

## The state database

The state folder (`/config/state`) also holds one SQLite file, `optimizearr.db`. It keeps Find's title index in a form
that is quicker to search, and nothing else.

- **The log files are the record.** Every journal and history line is in its own file in the state folder. Activity, Trends, the
  weekly report and every Undo read these files, so a missing or damaged database never changes what they show.
- **The second copy is gone (1.3.0).** Versions 1.1.0 to 1.2.12 also copied the journals and the Trends history into the
  database. The first start of 1.3.0 empties that copy and makes the file smaller. It never touches the log files. If it can't (a
  full disk), the app starts all the same and tries again at the next start.
- **Old nightly copies.** Those versions also copied the database into `state/db-backups/` each night and kept the newest 3. No
  copy is made any more. The nightly cleanup removes each old one 30 days after the date in its name, whatever your retention
  setting is, and then the empty folder. The days are counted by your audits: a gap of more than 8 days between two of them counts for
  nothing, so a clock that jumps ahead removes none early. Any other file there stays. You never need a copy.
- **Going back.** An earlier version copies the files in again by itself, so nothing is lost and there is nothing to do.
  (Settings are another matter: [Going back a version](install.md#going-back-a-version).)
- **Backups.** Back up `/config` as you do now: the files are all in it. The database itself needs no backup.
- **A damaged database (1.3.0).** Each start checks the file. A damaged one is kept beside the new one as
  `optimizearr.db.damaged` (then `-2` and `-3`). The app never deletes one; you can. With three there, one more damaged file
  stays where it is and isn't used: Find then reads the last audit's list until you delete the kept ones. Otherwise Find builds its index again from the last
  audit. The service log says so. One that is only locked, or was made by a newer version, is left as it is.
- **Local storage.** Keep `/config` on a local disk. The database uses WAL mode, which does not work on a network share
  (NFS, SMB) or a Kubernetes volume shared between nodes (RWX). There it falls back to a slower mode and the page says
  "Local storage is recommended". Nothing is lost. A share that can't lock files at all stops the start, in words:
  without the lock, two copies could run on one folder.
- **Turning it off.** Set the environment variable `OPTIMIZEARR_STATE_DB=0` and restart. Find then reads the last
  audit's list. What an earlier version copied in stays there, unread, until you turn it on again or delete the file.

Going back completely is in [install.md](install.md#undoing-and-uninstalling). How keys are kept and what leaves
your server: [SECURITY.md](../SECURITY.md).
