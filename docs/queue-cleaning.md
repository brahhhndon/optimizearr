# Queue cleaning

Downloads get stuck: a torrent with no seeders, a fake that turns out to be an `.exe`, a release the arr won't import
because it isn't an upgrade. The arr leaves them in the queue, and while they sit there the title isn't searched
again. Queue cleaning (the `queue-clean` job) finds them, and once you allow it, removes them and lets the arr search
again. It replaces Cleanuparr and Decluttarr. Every setting is in
[commands.md](commands.md#the-download-queue-and-clients); this page is the order to turn it on and what you will see.

## What it looks for

| Category | What it means | On by default | Removed |
|---|---|:---:|---|
| malware | an executable inside the download (the arr's own warning, or a file name from the pinned malware list), even one the torrent client is set to skip | yes | at once |
| fake | far too small (length unknown: only listed), or grabbed over two days before the episode airs with [a second sign](#early-episodes) that it isn't real | yes | after strikes |
| not an upgrade | the arr refuses to import it because it isn't better than the file you have | yes | at once |
| failed import | a sample, no video, an archive the arr can't open | yes | after strikes |
| stalled | a torrent that stopped moving (the torrent client must agree, when one is set up) | yes | after strikes |
| missing files | the download client lost the files | yes | after strikes |
| slow | still downloading far too slowly or for too long ([Slow downloads](#slow-downloads)) | no | after strikes; a torrent is blocklisted and searched again (`slow_blocklist`) |
| stuck metadata (`metadata_stuck`) | a magnet that never fetched its metadata for `metadata_stuck_hours` (6), never sooner than `min_hours` | no | after strikes |
| low availability (`low_availability`) | a torrent below availability 1 (no peer has a full copy) for `low_availability_hours` (24), never sooner than `min_hours` | no | after strikes |
| unmonitored | every movie or episode it covers is unmonitored in the arr | no | at once, no blocklist or new search |
| worse than your file (`policy`) | the queued release is worse than the file it would replace, by your ranks (the check `queue-review` makes) | no | at once, no blocklist or new search |
| orphan | its title was deleted from the arr. Kept so old configs load: the queue can't tell this from an unmatched download, so these show as needs you | no | never |
| needs you | a manual import the arr is waiting for, or a season pack only part of which was imported | always listed | never: **Import…**, **Force import…** or, for an album in Lidarr, **Import this edition…** (1.3.0) on the Queue page |
| early | an episode grabbed over two days before it airs, with no second sign of a fake; or a movie that claims a WEB or Blu-ray source more than a week before it has one | always listed | never |
| torrent in error (`client_error`) | the client stopped it with an error (a full disk, for example): fix that, then press **Recheck…** (1.3.0, where that client's buttons are on) or start it again there | always listed | never |
| will resolve | the arr waits on something that sorts itself out (a TBA episode title) | always listed | never |

One file is no malware: `RARBG_DO_NOT_MIRROR.exe` (99 bytes), which RARBG put into its own releases. It counts for nothing only
with exactly that name, under 1 KB, next to the video that makes up at least 90% of the torrent. Any other program beside it
is still malware.

A release whose own name ends like a program's (*The.Bell.Jar*) isn't malware by that name: without a file inside or a warning
that says the same, it is listed as needs you. Only qBittorrent says how much of a torrent its peers have, so low availability
never fires for one in Transmission, Deluge or rTorrent.

### Early episodes

Many real episodes are out days before they air, so the date alone removes nothing. A download grabbed over two days before
its episode airs (a season pack: before any of its episodes does) is a fake only with a second sign:

- it is far too small, and the episode's length is known;
- it is finished, and nothing in it can be imported (only samples, no video, a locked archive);
- the torrent client lists no video in it, or every video has a name that fits neither the episode nor the release.

An executable inside is malware, as always. Anything that isn't sure counts for nothing: a scrambled name, an archive that isn't
unpacked, a disc, a file of an unknown kind, a video the client is set to skip, "Unable to determine if file is a sample", a file
list that can't be read. Such a download is listed as early and stays, also after the episode airs. One
without seeders then waits until you press **Remove…**. The names are checked only while `queue_clean.content_blocker` is on.

An episode already imported more than two days before it airs isn't in the queue any more. When the file's name fits
neither the episode nor the release (`readme1.mkv`, `web.mkv`), it gets a To fix row: it may be a fake. Nothing is removed
for its name alone. [Fake episodes](#fake-episodes) says what is.

"After strikes" means it has to be flagged on `strikes` (3) runs spread over at least `min_hours` (6). For a stalled
download, progress starts the count again: any progress, unless **Progress to reset strikes (%)**
(`min_progress_reset_pct`) asks for more. For a slow one, a good speed does. Queue says when
a stalled download's strikes keep starting again. Downloads still being unpacked (by Unpackerr or SABnzbd) get no failed-import strikes
for `unpack_wait_hours` (24).

When Radarr or Sonarr can't be read for a while, that library's strikes are kept, up to 7 days. Time nobody could
look counts as no strike and not toward `min_hours`: Radarr or Sonarr didn't answer or its queue couldn't be read, the
torrent client was unreadable, firewalled or disconnected, or Optimizearr or the server was off.
Neither does the time on either side of a check that couldn't look. So when the torrent client can't be read on every second
check, a stalled download gets strikes but no hours, and it stays until two checks in a row can read the client.
A download that is gone from a queue that was read loses its strikes.

Time in which nothing shows that the internet was up doesn't count either. After an outage, a lost VPN or a paused qBittorrent
session every torrent reads as stalled. So a strike about speed or peers counts only while a torrent in the same client,
one that seeds too, has a peer or a speed. For Usenet, or without a torrent client on Settings, another download of the same
client must be coming in. When nothing shows it, the download is listed with the reason and never removed. So a dead
torrent that is all alone in its client stays until something else there downloads or seeds.
When the other torrents have a peer only now and then, a dead one can stay listed for a long time too.

## Slow downloads

Off by default. Turn **slow** on and set at least one of these (Settings → Rules → Queue cleaning has a field for each); a
download goes only when it is slow by one of them:

- `slow_min_kbps`: its average speed is under this many KB/s, and what is left would take over 2 hours more.
- `slow_max_hours`: it is still downloading this long after the grab, and at its speed it needs as long again.
- `slow_days`: its time left, by the arr and at its measured speed, is over this many days.

How it is judged:

- The speed is measured between two runs at least `slow_window_minutes` (60) apart, once for the whole download, so a
  season pack counts as one. Each slow hour is one strike. Small progress doesn't start the strikes again.
- One hour at a good speed takes every slow strike back, also after the strikes are full.
- Left alone: a download 95% done or more, one whose size or progress isn't known, one that is paused, and any while the
  torrent client can't be read or runs under a speed limit (`slow_pause_on_limits`).
- With the defaults (3 strikes, 6 hours) the first removal comes 6 hours after the first slow strike.

What happens then:

- Radarr or Sonarr blocklists the release and searches for another at once (their own Redownload Failed must be on, as
  it is by default). This is `slow_blocklist`, **on by default** since 1.1.9.
- To stop it: Settings → Rules → Queue cleaning rules → **Blocklisting slow torrents and searching again** → **Turn off…**.
  A slow torrent then only leaves the queue, and the same release may come back. Turning it on again is a red confirm.
- A Usenet download is never blocklisted, so it starts no search. A torrent that stays in the client (a cross-seed, a
  private tracker's, one still seeding, or one that can't be checked) is blocklisted only when Remove Failed is known to
  be off for its download client in Radarr or Sonarr.
- A limit on repeats: after `grab_loop_max` (3) slow downloads of one movie or episode, none of them imported, the next is
  blocklisted but not searched again. They count over 30 days, or over twice the longest time your rules let that many
  slow downloads take, when that is more. A season pack counts for each of its episodes, and a removal that got no
  clear answer counts too. What still gets past it: slow downloads farther apart than that, for example when the
  client can't be read for weeks in between.

Before 1.1.8 any small progress started a slow download's strikes again, so almost none was ever removed. If you had the
slow rules on, look at **Queue** once after updating: they work now.

## What it never removes

- **Usenet data.** A Usenet download is only taken off the arr's queue; SABnzbd or NZBGet keeps its files, and it is
  never blocklisted.
- **Cross-seeds.** A torrent that shares files with another torrent (same path, one inside the other, or hardlinked)
  stays in the client; only the arr's queue record goes. The same when the client can't be read
  ([download-clients.md](download-clients.md#cross-seeds)).
  Two exceptions, for qBittorrent and only when queue cleaning removes:
  - A torrent that never got a byte, when both qBittorrent and the disk say so, is removed and blocklisted. Another
    torrent of the same folders must be found here first, which shows that `path_map` is right: a finished one, or since
    1.3.0 an unfinished one with all the data qBittorrent says it has. One limit: when no
    other torrent is in qBittorrent's folder for incomplete torrents, a missing mount there looks like an empty folder, and
    only qBittorrent's own word is left (0 bytes over the torrent's whole life, and no check running or waiting).
  - An unfinished file in qBittorrent's folder for incomplete torrents goes with its torrent only while **Leave alone past**
    (`never_above_percent`) is set and the torrent is below it. Its part already downloaded is deleted. Without a limit
    such a torrent stays, a season's folder too.
- **A stalled torrent past your Leave alone past limit**, for the first days. Since 1.3.0 it goes after all when not one new
  byte came in for `give_up_days` (3). See [Nearly finished, and stopped](#nearly-finished-and-stopped).
- **A stuck upgrade whose torrent has to stay in its client.** It stays in the queue too, marked "stays in the queue until it
  finishes", so Radarr or Sonarr still imports it when it does. It gets no more strikes than it needs, and once the reason
  is gone it is removed. The upgrade search doesn't wait for it. A title with no file yet (or a pack with one such episode)
  leaves the queue as before and its torrent stays in the client, because Radarr and Sonarr take no equal release while one
  waits in the queue. Without a `path_map` no torrent can be checked, so there no stuck upgrade leaves by itself.
- **Private torrents.** A torrent its client or Prowlarr marks private, one whose privacy can't be read, one from a
  tracker you list (`keep_in_client_indexers`, or the private trackers Setup asks about), and one still below its seed
  goal stay seeding. A season pack needs the larger of the indexer's normal and season-pack goals (Sonarr). When the
  arr has no indexer of its name now (renamed, deleted, or pushed by another tool), its goal isn't known, and a finished
  torrent stays.
- **Read only libraries and Lidarr**, unless you name one in `queue_clean.protected_libraries` (Settings → Libraries → Read only
  libraries, behind a red confirm; then only its queued downloads may go). Their rows say "only reports here".
  A stalled torrent of Lidarr 3.1.2 or newer is only listed, with what the torrent client says, also when you name Lidarr there.
  Your ignore rules by tag, category and tracker hold a torrent in every Lidarr.
  So is one that Lidarr links to no title, in every Lidarr. A stall that only the torrent client knows of isn't listed for
  Lidarr.
- **A title in a profile you are deleting.** While the library's `delete_profiles` names the title's profile, nothing scores the
  title and no search runs for it, so its downloads stay, marked held with the reason. The same when the profile can't
  be read. Give the title another profile first. Malware still goes, without a new search.
- **More than `max_removals` (25) from one library in one run.** A run that would remove more removes nothing from
  that library (the safety stop, a high alert). "Not an upgrade" downloads that are held only because the
  last config check left their library out count too; those another hold keeps don't.
- **"Not an upgrade" in a library the last check for edits didn't check clean.** The hold is per library. Queue
  cleaning still lists that library's "not an upgrade" downloads but removes none of them while the last **Check for
  edits** (`drift`):
  - found its formats differ from your config (their scores may be your hand edits, not ours),
  - found an update's own changes not applied there yet,
  - couldn't reach it,
  - had its key refused,
  - or didn't check it (a Read only library, Lidarr, or one added since).

  A library that check found clean isn't held, even when another library is.
  A check that didn't finish (it crashed, ran out of time, was stopped or couldn't start) holds every library.
  The hold applies in report mode too, so the Queue page counts only what **Remove the N flagged downloads…** lists.
  So does a check from an older version, which doesn't say each library's result.
  The Queue page says why, one line per library.
  Before the first check has run, the config check's own guard (verify passed on this config) still applies, to
  every library. A config check of one library (`verify --only`, `--exclude` or `--app`) vouches for no other: the ones it
  left out are held until a full one passes.

- **Downloads the arr can't link to a title** (its movie or series was deleted, or the release never matched one).
  While it downloads it is left alone; once finished it is listed as Needs you, for **Import as…** or your own
  **Remove…**: no replacement search is possible, so it is never removed automatically, however slow or stalled it is.
  The one exception is a dangerous file inside it, with **Malware** on.
- **Your Ignored downloads** (Settings → Rules: a hash, tag, category, tracker or client name).

A torrent it does remove is taken out of its torrent client with its files while **Removing torrents from the client** is on
(the default; `queue_clean.remove_from_client`). The switch is on the Queue cleaning rules card (its line says files are deleted with the torrent, the default,
lists the exceptions, and says nothing happens while removals are off): **Keep files in the client…** is one
plain save, and turning it back on is a red confirm with a tick box, since files are deleted from then on.

**While removals are paused** (the last config check failed, an update's changes wait for your Apply, or a movie waits to
move to its Lossless copy or to leave it) nothing is removed. Queue and Strikes say why, and no download is given a removal time.

## Turning it on

1. **Check the rules.** It already runs with the defaults above. To change them: **Settings → Rules → Queue cleaning
   rules** (or a `queue_clean` block in the config; see below). With a download client set up
   ([download-clients.md](download-clients.md)), the stall rules ask the torrent client too.
2. **Answer the private-tracker question.** With a torrent client set up, the Queue page and Setup ask which trackers
   are private, suggesting the indexer names it sees. Their torrents then keep seeding after a removal.
3. **Watch the report for a week.** The job runs every 30 minutes and only reports: the **Queue** page lists every
   download it flags, why, and how many strikes it has. Check it doesn't flag something you want.
   Fixed something and don't want to wait for the next run? **Check now** on Queue and Strikes reads the queues once. It
   only looks: nothing is removed and no strike is given, also when the job removes on its own. Once in 2 minutes, and
   not while the job runs. A library that doesn't answer keeps its last downloads, with their age.
4. **Remove by hand, if you like.** **Remove the N flagged downloads…** on the Queue page checks the queue again and
   removes the ones it still flags, after a danger confirm (at most 25 a press). It needs a page password and a
   `queue_clean` block in the config (saving Settings → Rules → Queue cleaning rules writes one), and it is hidden
   while the job removes on its own.
5. **Let it remove on its own.** On **Settings → Schedule**, tick *let it remove what it flags* under queue
   cleaning (a danger confirm; in the config, `service.jobs.queue-clean.apply: true`). That is your standing yes: from then
   on each run removes what it flags, journals every removal, and blocklists and searches again where that makes
   sense.

## The settings most people change

On the page, **Settings → Rules → Queue cleaning rules** has most of these. They are also config keys in
`instances.json` (Unraid: `/mnt/user/appdata/optimizearr/instances.json`; the page picks up an edit within a minute, with
no restart):

```json
"queue_clean": {
  "strikes": 3,
  "min_hours": 6,
  "max_removals": 25,
  "keep_in_client_indexers": ["MyPrivateTracker"],
  "categories": {"slow": false},
  "ignore": {"trackers": [], "categories": ["manual"], "tags": ["keep"]},
  "quiet_hours": "23:00-07:00"
}
```

- `strikes` / `min_hours`: how sure it must be before a stalled or failed download goes. `strikes` may be per category
  (`{"default": 3, "stalled": 5}`), and `strike_rules` sets strikes and hours per private or public tracker and per
  new download or upgrade.
- `min_progress_reset_pct` (0): how much of the size, in percent, must move before the strikes start again. For a slow
  download 0 means only a good speed starts them again.
- `never_above_percent` (0) and `give_up_days` (3): [Nearly finished, and stopped](#nearly-finished-and-stopped).
- `remove_left_behind` (false): [Left behind in qBittorrent](#left-behind-in-qbittorrent).
- `keep_in_client_indexers`: private trackers whose torrents keep seeding.
- `categories`: turn a category on or off (`slow`, `metadata_stuck`, `low_availability`, `unmonitored` and `policy`
  are off by default).
- `slow_blocklist` (true): a slow torrent it removes is blocklisted and searched again ([Slow downloads](#slow-downloads)).
- `ignore` / `ignore_clients`: torrents (by tracker, category or tag) or whole download clients it never touches.
- `quiet_hours`: the scheduled run removes nothing inside this window (strikes still count). Your own buttons still work.
- `extra_malware_patterns`: your own file-name patterns. A download already checked and found clean isn't read again for a
  new pattern; one flagged as malware is, when the patterns change.

## Nearly finished, and stopped

**Leave alone past (% done)** keeps a stuck torrent that is nearly done. Many of those never finish. So since 1.3.0 a stalled
one past the limit is removed after 3 days without one new byte: with its data, blocklisted, and searched again. Queue shows
the day.

- **Give up on those after (days)** (`give_up_days`, Settings → Rules → Queue cleaning rules) sets the days. 0 keeps them for ever,
  as before 1.3.0. Without a Leave alone past limit it does nothing.
- Any new byte starts the days again. Time in which qBittorrent couldn't be read or wasn't connected doesn't count. The days
  start at the first check after the update.
- A private or cross-seeded torrent, and any other that has to stay in its client, stays in the queue too.

## Left behind in qBittorrent

A stalled torrent that has to stay in qBittorrent (because Prowlarr didn't answer, or its files couldn't be checked) only leaves
the queue. Radarr or Sonarr no longer waits for it, and it sits in qBittorrent. Queue lists it under **Left behind**.

**Settings → Rules → Queue cleaning rules → Turn removing leftovers on…** (`remove_left_behind`, off by default) lets queue cleaning
look at them again. Once nothing keeps such a torrent there any more, and it is still stalled with all its strikes and hours
again, it is deleted with its data. Then its release is blocklisted and searched again.

- It needs queue cleaning's removals, **Removing torrents from the client** and a **Leave alone past** limit. qBittorrent only.
- It never touches a torrent you removed from a queue yourself, a finished one, or one taken off as malware or a fake.
- It never touches one taken off by a version before 1.3.0 either: that version didn't note whether you had confirmed the removal
  on the page. Queue says so on its row. Remove those in qBittorrent.
- Nothing is searched when the title isn't monitored any more, has too many failed grabs, or its grab can't be found.
- What it already downloaded is lost. The exact rules: [write-gates.md](write-gates.md).

## Fake episodes

A fake is often imported two or three minutes after its grab, long before three strikes. So since 1.3.0 there is one proof
that needs no strikes. All of this must be true:

- One episode in Sonarr that airs over a day from now, from one torrent whose grab is in Sonarr's history.
- And one of two size signs. Either its file is under 85% of the size the indexer said (48% to 52% doesn't count: a file at
  half its size can be real). Or it has exactly the same number of bytes as an episode from another download of the last 90 days.

Movies, season packs, Usenet downloads and anything that can't be read are never proven this way.

**Before the import.** While queue cleaning removes downloads, a proven fake leaves the queue at the first look, is blocklisted
and isn't searched again. The **Fake episode check** (`early-fakes`) looks every half hour. To make it look 40 and 100 seconds
after each grab, add [Sonarr's webhook](integrations.md) with **On Grab** ticked. One job runs at a time, so a look can wait for
a long report, and a fake can still get in.

**After the import, by hand.** To fix lists each one with both sizes and what is in the file. **Remove this fake…** shows the
file and asks (a red confirm). Sonarr deletes that one file, into its Recycle Bin when it has one, and blocklists its release.

**After the import, by itself.** This is off. **Settings → Rules → Queue cleaning rules → Turn removing imported fakes on…**
turns it on (`queue_clean.remove_imported_fakes`). Then the check removes a proven one by itself:

- after two looks at least 25 minutes apart that say the same;
- at most one a library a run, and two in 24 hours over all libraries, with a notification each time;
- never without a Recycle Bin in Sonarr, during queue cleaning's quiet hours, on a Read only library, or for a file another
  library has;
- nothing at all when more than two look like fakes at once. You get a notification instead.

With **Redownload Failed** on in Sonarr, blocklisting makes Sonarr search again at once, and it may grab another early copy. With
it off, Optimizearr searches once for the episode, 3 hours to 7 days after it airs, when it is monitored and still has no file.

## Grab loops

A title with `grab_loop_max` (3) failed grabs in `grab_loop_days` (7) is listed under **Grab loops**
on Queue (and said on To fix, Upgrades and the title's page when the title is there), with what took each grab out of
the queue, what the arr said while it waited, and one hint. A grab still downloading is not a failed one. After that many grabs a removal no longer searches again, so
the same title isn't grabbed over and over. Slow downloads also have a longer count of their own
([Slow downloads](#slow-downloads)).

## Coming from Cleanuparr or Decluttarr

Settings → **Import settings** reads a Cleanuparr or Decluttarr file and stages the matching `queue_clean` settings
(strikes per category, stall and slow rules, ignored clients, trackers and tags). See [import.md](import.md). Run one
queue cleaner, not two: two cleaners removing the same download make grab loops hard to read.

## Another tool marks downloads failed

A grab loop row on Queue may say a grab was "marked failed through Sonarr's API by another tool or by hand".
That means something besides Optimizearr took it out of the queue: another queue cleaner, a script, or a person.

- The row's **Recommendation** line links to **Apps → Recommendations**.
- Recommendations names the tool when it can tell, from local data only: each arr's connections (Settings → Connect),
  and the folders and addresses Look for apps found. It knows Huntarr, Cleanuparr, Decluttarr, Swaparr, qBitrr,
  qbit_manage, the other upgrade searchers and the format syncers.
- Each card says what the tool is, which warnings it can cause, what turning it off would change, and how to turn it
  off in that tool's own settings.
- When no tool is recognized, a generic card says the same in general words.
- It only reads and only suggests. Optimizearr never changes another app's settings or logins.
- If the tool is yours on purpose, press **This is mine, stop telling me** on its card. **Show again** under
  *Hidden* brings it back.
- To keep the other tool instead, turn Optimizearr's queue cleaning off on Settings → Schedule. Either way, one tool
  cleans the queue.
