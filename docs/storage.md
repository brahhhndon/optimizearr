# Storage and quarantine

"Where did my disk go?" usually has four answers: a few huge files, the same title kept twice, a download and its
library copy that aren't hardlinked, and video files no arr knows about. The weekly `storage-audit` finds all four,
and the **Storage** page (Library in the sidebar) shows them with sizes. Nothing here deletes on its own: a file no
arr or torrent uses can go to the **quarantine**, a move on the same disk that **Move back…** undoes, and emptying
the quarantine is a separate button, off by default, never sooner than 7 days.

**On this page:** [Turning it on](#turning-it-on) · [The Storage page](#the-storage-page) ·
[Files stored twice](#files-stored-twice) · [Quarantine](#quarantine) · [Empty expired…](#empty-expired) ·
[Integrity scan](#integrity-scan)

## Turning it on

1. **Let it walk the folders** (optional, for files stored twice and untracked files): fill in **Settings → General
   → Folders**, or add a `storage` block by hand. Without one, `storage-audit` only reads the arrs: copies across
   libraries and space by codec and variant.

   ```json
   "storage": {"path_map": {"/data": "/host/media"}, "torrent_roots": ["/host/media/torrents"]}
   ```

   `path_map` maps the arrs' root folders to the same folders as this container sees them, mounted read-only
   ([download-clients.md](download-clients.md#path_map-the-same-folder-as-each-side-sees-it)). The walk never enters
   the Usenet folders, pauses during an Unraid parity check, and stops after `max_files` (500,000). A folder it can't
   read is named on Storage and To fix, never counted as empty: let the container's user (PUID and PGID) read it. Leaving Soon deletes nothing
   there while another library could be using the same folder, or lists a file of the same title that isn't there.
2. **Read the Storage page** after the Sunday `storage-audit`, or press **Check again** on Storage (or **Run now** on Tasks).
3. **Quarantine** (optional): make the media share writable (Unraid template: *Media share* `/host/media` →
   Read/Write; Compose: drop `:ro`), then **Settings → Rules → Quarantine rules**. To fix says so while the share is
   read-only.
4. **Empty expired…** (optional): **Turn Empty expired… on…** on **Settings → Rules → Quarantine rules** (a red
   confirm; `quarantine.cleanup_enabled`). The same card sets how many files a press may move and how long files wait.
5. **Integrity scan** (optional): turn the job on under **Settings → Schedule**.

## The Storage page

`/storage` only reads. It is built from the weekly `storage-audit` (Sundays 07:15; Run now works) and the reads it
already makes.

- **Space hogs:** every library file, sortable: largest first, most GB per hour of run time, or files not in x265
  yet, by library, with CSV and JSON. The headline says how much of the x264 is in libraries the upgrade search covers
  (Managed ones) and how much is in libraries it doesn't search. What upgrades saved is on **Upgrades**.
  With 25 rows a page, each row that has **Stage: Efficient** has a tick box too, and **Stage selected: Efficient** under the
  list stages the ticked titles together. A tick stands for the whole title. Nothing changes before the plan and Apply.
  **Space per library**, under the files, has one bar per library, the biggest first, all on one scale: x265, x264, and other or unknown
  codecs. Each number opens exactly those files (**Show:** x265 only, x264 only, Other or unknown codec). **Rows: Each season** adds up a
  series' files per season and lists a movie as one row (counted as movies, not seasons); a season or title whose
  files have more than one codec shows **mixed**. A text box filters by title, path, library, codec or quality, and the score
  column sorts too. Each row links to its title page and offers **Stage: Efficient (prefer smaller)** where that
  library takes it, so the upgrade search looks for a smaller copy while the file scores below Tier 7 (a
  better-ranked file stays, however big). A library on **Smallest files** isn't offered it: it goes further already. A
  library whose rows have no such button says why
  in one muted line above the list, each library's reason and the one thing to do folded under it (for example,
  tick Efficient on Settings → Libraries). Rows replaced since
  the audit are marked; Read only libraries are hidden unless you ask.
- **Free up space:** type how much you need. The page adds up what could come back, surest first: what is in the
  Recycle Bins, files in the quarantine whose time is over, old files no app uses that are proven second copies,
  torrents done seeding, titles kept in two libraries at the same resolution (the number **Copies side by side** has),
  Leaving Soon titles past their date, 4K copies nobody played, and x264 files the upgrade search could replace.
  A file counts once, in the first way that has it.
  - It adds up. Each way links to the page that has its button.
  - With Seerr connected, one line counts the requested titles that nobody has played (1.3.0): in the library for 30 days or
    more, with their size. It never says who asked. Titles whose plays aren't known are counted apart.
  - The total says "up to": a file that a torrent still seeds, or that is linked somewhere else, frees nothing when it
    is deleted. Torrents and old files are the exceptions, because their links are checked: a linked one adds nothing.
  - **Already in the quarantine** is listed when you open the page. Only files older than the days you set add space. It
    also says how much still waits. A file that is linked somewhere else, or that may be your only copy, adds nothing. A
    folder that can't be read is named. With the quarantine off and empty there is no such row.
  - The other numbers come from the last reports. A report that is missing, damaged or older than 8 days adds nothing, and
    the page says which job to run.
  - **4K copies nobody played** come from `watch-audit`: the title is in one HD and one 4K library, the HD copy has every
    episode, the 4K file is older than **Unwatched after (days)**, and neither copy was played in that time. The history
    knows titles, not files, so a play of the HD copy counts too. A watch history younger than that gives no list.
    - The HD copy has to be a good one: Radarr or Sonarr measured 720p or more in every file, and none is a cinema
      recording, a screener, SD or of an unknown quality. The list shows its resolution.
    - The plays have to be known. Every media server you connected must have the title under its TMDB or TVDB id, and the
      server's own last play counts too. Plex needs Tautulli beside it, and Tautulli needs Plex. Without one of the two,
      or with **Read watch history** off for Jellyfin or Emby, there is no list and the page says why.
    - Pairs that are left out are counted under the list, with the reason.
    - A movie has **Compare →** (its place on Copies side by side) and **Delete this copy…**, the same button as there. It
      deletes that one 4K file after its confirm page. A series is deleted in Sonarr.
  - **x264 files** get an amount only once 20 of that library's x264 files were replaced by x265 in 30 days. It is what
    those lost in size, so it is a guess. Files the search leaves alone aren't counted: titles or seasons that aren't
    monitored, and files whose profile upgrades no further by score. The step says how many. (A storage check from before
    1.2.7 doesn't know them yet.)
- **Hard to get again** (1.3.0): the files you imported by hand, picked by hand in a search, or keep in Keep, with their size. These
  are worth a real backup. **Download the list** gives one path a line, as Radarr and Sonarr see it, for `rsync --files-from` or
  `restic --files-from-verbatim`. It needs the library audit and the storage check. A file whose origin isn't known is counted, and
  whether a file's indexer is gone isn't checked.
- **Copies side by side:** a title kept in more than one library (same TMDB or TVDB id) in columns: library,
  quality, codec, resolution, HDR, audio, size, score and path, and what comes back when only the better copy stays.
  Of a movie's copies, the one with the lower score can go; with equal scores, the smaller one. No copy is named when a score or a
  resolution isn't known, when the copy with the best score has the lower resolution, or when the libraries don't give the same points:
  scores from two rankings (Best and Smallest files, or a library without points) can't be compared. To fix → Storage ideas has the same
  rule and the same GB, and its first button is for that copy.
  Since 1.2.8 a copy that failed the last **integrity scan** is the one to go, whatever its score (this needs the storage folders). When
  every copy failed, none is named. Of a series one damaged episode doesn't change which library stays: the page names that episode, to
  replace first. Every check before a delete stays the same.
  A 4K copy next to an HD one (1080p or less) is usually on purpose: a title in exactly one HD and one 4K library is
  a pair, hidden until you press **Show the N pairs of an HD and a 4K copy**; the headline counts only titles kept
  twice at the same resolution (with the space that comes back), and a shown pair says "HD + 4K: kept on
  purpose in both". A title in three libraries with two HD copies (or two 4K ones) is a real duplicate: it stays in
  the headline, and only its copies of the same resolution are compared. Of a series, the biggest copy stays (unless none of its files plays). It is
  compared by episode: only episodes both libraries hold count, a series split between libraries (other seasons in
  each) isn't kept twice, and the seasons only the smaller copy may have are named. A file name with no clear episode
  (S01E05 and 1x05 are clear, 105 isn't) never counts as kept twice, so some real duplicates aren't listed. A number of
  its own in the title ("S01E01 und 02", "S02E01 - Chapter 9") may be one more episode: such a file counts only when the
  other copy's name has the same episode and the same title, signs too. Both apps must have the file in the same season.
  Since 1.2.8 the storage check also asks each Sonarr which episodes a file holds, for series kept in more than one library. The names
  and Sonarr's own episodes must both say that the other copy has them. When Sonarr doesn't answer, nothing of that series is named.
  A damaged file is no second copy of a good one.
  A file that an app lists is no copy when it isn't in the storage folders, when it is empty or not the size its app
  gives, or when it may be the other library's own file seen through a second mount (the same name and size on another
  file system, such as `/mnt/user` and `/mnt/disk1`), or when only one of the libraries has a storage folder. Copies and
  `storage-audit` say how many there are, and why. When none of a library's files was found, Copies asks whether its folder is
  mounted (1.2.10).
  Without a storage folder for any of them nobody can look, and the page and To fix say so.
  With three or more libraries, To fix says which copy to keep only when one of them has every episode. Where it says
  "Don't delete a whole copy", no copy has an Unmonitor button. For a movie, **Delete this copy…** removes one copy
  through its arr (a confirm page; the arr's Recycle Bin is the undo) and unmonitors that title there, after
  reading that another library still has its own copy. A copy that failed the last integrity scan, and hasn't changed since,
  doesn't count. It is refused unless the other copy is proven to be another file, and a whole one. So both libraries need a storage
  folder: without one nobody can look, and the page names the library whose folder to set. **When another library lists a file of the
  same title that isn't there, nothing of that title is deleted in any library**, because it may be this very file, renamed or moved. The
  page names the library and the missing file. Look for the file first, and check that its disk is there. Then set the right folder in that library (Edit →
  Path). **Press Refresh & Scan on the title only after that**, or when you are sure that the file is gone for good: a scan that
  doesn't find the file makes the library forget it, and then the delete goes ahead. Radarr and Sonarr also scan by themselves (every 24 and 12 hours, unless Rescan after refresh was changed there), so
  this holds a delete only until such a scan. A Radarr or Sonarr on Windows gives paths such as
  `D:\Movies`, which no storage folder can cover, so a title it shares with another library is always refused here: delete that file in
  Radarr or Sonarr. That holds for **Replace file…**, Replace corrupt file…, Remove this fake… and
  Leaving Soon too, so also for a title in an HD and a 4K library, and for a whole series when one of its episodes is missing. When the
  other library's movie folder was renamed and its app doesn't know, Replace file… goes on only if that library's own file is found under
  the new name (the same file name and exact size, in a folder named after the movie); the confirm says where.
  One file that two libraries list is no second copy: the page
  says so and has no button for it. A series pair
  has **Open the title** and **Open in Sonarr ↗** instead (the series page; **Open Sonarr ↗**, the library's own
  address, when an older storage report has no link to the series, and none when Apps doesn't know the address): a
  whole series is unmonitored and deleted in Sonarr. A series' Folder is the series folder, also when its season
  folders are named "{Series} Season N" ({Series} being the series folder's own name; a title folder such as "Open
  Season 2006" is left alone); when a series' files sit under different folders, it is the folder most of them use.
  A title in the summary table opens its own fold. The storage log's "4K copies" count uses the same rule as these
  pairs (one HD and one 4K library, by the files' resolution, or by the library's 4K setting when no file says its
  resolution). The `copies_4k` list in `storage-audit.json` is still built by the library's 4K setting alone, so it
  can differ (a 4K library's copy that is 1080p); the page doesn't read it.
- **Integrity scan:** how much of each library `integrity-scan` has checked ([below](#integrity-scan)). A run that
  checked nothing says **Nothing checked yet** and why (and, once Folders are set, that the next run will check).
- **Quarantine:** says first whether quarantine is on (when off: where to turn it on), its help folded; then each
  dated quarantine folder with its age, file count and size, open it to see the files, and **Move back…** beside a
  folder whose move is still inside the 30 days.
- **Disk space:** free space now; the cache pool by its name, libraries on one disk sharing a row, the libraries with
  no reading yet named, and the colors. The cache pool is green under 80% used, amber from 80% and red above 90%. A
  disk with libraries has a bar once the nightly audit knows its size. It is amber only when it is nearly full. The trend and the day
  each disk fills are on [Trends](trends.md#disk-forecast).

The rest of the audit's findings land on **To fix → Storage ideas**: files stored twice, untracked files, recent
quarantine moves (with Move back…), and, with Tautulli (or Jellyfin's or Emby's watch history) connected, big titles
nobody has watched in two years (`watch-audit`), with about how many GB each would give back as Efficient (files
Efficient would not replace are left out). There are none while the watch history is younger than that: it starts at
Tautulli's first play, or at the oldest play Jellyfin or Emby still has; with more than one, the later start counts.

An untracked file is in a library folder, but in no Radarr or Sonarr. Each row says what the Storage check found:

- **Second copy:** the file's own name says it is the same movie or episodes, in the same cut, as a file Radarr or Sonarr
  keeps, and that file is on the disk. The row names it. Only these count as space to free, and only these get **Quarantine…**.
- **Not matched:** the title is in Radarr or Sonarr, but another copy of the file was not proven. It may be your only copy.
  Often a special, or an episode numbered another way: use Manual Import.
- **Not in any app:** no title has that folder, so it may be your only copy. **Add to** *library*… looks it up in the
  arr and adds it (nothing is searched; not on Read only libraries).

A title's files are one row for each of these. A row you hid before its season folders became one row, or before it was
split this way, stays hidden. When only some of the older rows were hidden, the row shows.

A file the check can't judge is never called a second copy: a sequel, another cut, a part, an extra, a name with no year
(an episode's with no year and no episode title), or a name with a word the check doesn't know. The files a media server
plays that are listed here are not
listed again under *Played by your media server but in no Radarr or Sonarr*.

### Older file lists

A disk that dies takes its files out of the arrs' lists too, and the next check writes the file list anew. So each weekly
`storage-audit` also keeps its list as a dated copy in `state/storage-copies/`, to see later what was there: title,
library, path, size and quality of every file. It is a list only, not a backup of the files.

- One copy a week stays, for the last 8 weeks with a check, and always the newest one. More checks in one week make more
  copies, but those go first: they never push out another week's. No copy is ever written over.
- When a library has 20 or more files fewer than in the last copy that read it, that copy is **kept for good** (its name ends
  in `-kept`), up to 12 of them. The tool never removes one: delete the file yourself when you don't need it.
- A library that couldn't be read is no loss, and the last copy that read it stays until it is read again.
- A check of some libraries only (`--only`) makes no copy, and a full disk never stops the check itself.
- On a large server (56,000 files) a copy is about 2 MB, so 8 are about 16 MB.

**Compare with now** (1.2.7) lists the titles and seasons that have fewer files in the current list than in that copy, the
title that lost most first, with the files and sizes then and now, and as CSV or JSON.

- It counts files per title and season, so an upgraded file is no loss. Two files that became one double episode are none
  either, when the names say so. A new episode can hide a lost one of the same season. So can a double episode that was
  split: when E01-E02 and E03 became E01 and E03, there are two files before and after, and the lost E02 isn't listed.
- A title is found by its id in the app. When Radarr or Sonarr was built new, it is found by its TMDB or TVDB id.
- A library that wasn't read in one of the two lists is named as not compared, never as gone.
- It shows what Radarr and Sonarr knew, not the disk. One exception (1.3.2): the storage check looks on the disk for the
  files of titles that two libraries have, where it has a storage folder for them. One it didn't find counts as not there,
  in either list, and the page says how many of those the current list has. One it couldn't judge counts as there.
- A title you deleted, moved to another library, or renamed when one of the lists has no TMDB or TVDB id for it, or
  episodes moved to another season, look the same as lost ones.
- The count for a library adds up only what is missing. Files added elsewhere don't lower it.
- It only reads, and it offers no search. One comparison runs at a time: another one is asked to try again in a minute.

A copy opens with any tool that reads `.json.gz`. **Download** and **Compare with now** need the owner's login (a viewer login
can't), and the support bundle never has a copy.

## Files stored twice

A torrent and the library file the arr imported from it should be one file with two names (a hardlink), so seeding
costs no extra space. When they aren't, the file uses the disk twice. `storage-audit` finds library files with one
link while a torrent of the same name and size exists, and says why for each:

- the library and the download folder are on different file systems or mounts (a hardlink can't cross them);
- the arr is set to copy (Media Management → *Use Hardlinks instead of Copy* off; Apps warns about it too);
- it was a Usenet download (nothing to link to);
- the file was rewritten after import (a tag or subtitle edit breaks the link);
- no import in the arr's history matches, or another download was imported.

When the torrent is done seeding, the row has its torrent client's **Remove…** and **Remove with files…** buttons (once
that client's buttons are on: Settings → Integrations → its card → **Turn … buttons on…**; [download-clients.md](download-clients.md#torrent-jobs-and-buttons)). Remove with files keeps
the payload whenever another torrent or a hardlink shares it, and sends the files into the quarantine when it is on.

## Quarantine

Off until you turn it on (Settings → Rules → Quarantine rules, `quarantine.enabled`). Untracked library files and
orphaned torrent-folder files then get a **Quarantine…** button.

What it catches: only files this tool's own buttons take out of library or torrent folders (**Quarantine…**, and a
torrent client's **Remove with files** while quarantine is on). It does not catch deletes made through Radarr or
Sonarr (**Delete this copy…**, **Replace file…**, Leaving Soon, or a delete in the arr itself: those go to the arr's
Recycle Bin, if it has one) or queue cleaning's removals (the download client deletes those). Storage → Quarantine
and the turn-on confirm say the same.

- It **moves**, never copies or deletes: a link and unlink on the same file system into
  `<root>/.optimizearr-quarantine/<YYYYMMDD>/`, keeping the path under the root. A move across file systems is
  refused.
- It refuses anything under `usenet/complete` or `usenet/incomplete` (and the folders `sab.path_map` or
  `nzbget.path_map` point at), anything outside the media roots, folders, symlinks, and any file an arr or a torrent
  still uses. If it can't read the arrs or the torrent client, it moves nothing.
- A library file goes only when it is a proven second copy, checked again at the press. Right before the move the kept file
  must still be there, be a file of its own and not be empty. The confirm names it.
- A video's subtitle files beside it go with it, each checked the same way. They stay when another video there has the same
  name but for its ending (`Film.mkv` beside `Film.mp4`): they may belong to that one.
- A file left behind in a torrent folder goes only when every torrent client your apps name is set up here, and Deluge's own
  file lists don't have it (1.2.10).
- At most `quarantine.max_per_confirm` (20) files a press, and up to 30 subtitle files beside each video on top, each journaled before it moves.
- **Undo:** To fix → Storage ideas → **Move back…** (the same button is beside the dated folder on Storage →
  Quarantine) puts the files back exactly where they were for 30 days after the move, and refuses if something
  already sits at the old path. It works only while quarantine is on.

The Unraid template's media share is optional and read-only, so the container itself can't change your library.
Quarantine needs it read-write: on Unraid set the template's *Media share* (`/host/media`) Access Mode to Read/Write (with Compose,
drop `:ro`). To fix says so while the mount is read-only.

## Empty expired…

Off until `quarantine.cleanup_enabled`: **Turn Empty expired… on…** on **Settings → Rules → Quarantine rules**, a
red confirm with a tick box (**Turn off…** is a plain save). Turning quarantine on doesn't turn this on. On
**Storage → Quarantine**, **Empty expired…** permanently deletes quarantined files whose dated folder is older than
`quarantine.expire_days` (30; never less than 7). A red confirm page lists each file and says it can't be undone; you
tick the box; at most `quarantine.max_per_confirm` files a press. Every file is checked again right before it goes:
still inside a dated quarantine folder of a media root, no symlink, not in a Usenet folder, past its expiry, and the copy
your library kept is still on the disk. When that copy is gone, isn't known (orphans, a removed torrent's files, files
moved by 1.2.2 or older), or failed the last integrity scan and hasn't changed since, the file stays and the page lists it: delete it by hand when you're sure. It waits for a Delete or
Replace that is running, so the kept copy can't go at the same moment. Never scheduled. Move back… can't bring these back.

The page lists the oldest 5,000 files. The button takes the oldest that may go, also from past those (1.2.11). It looks only as
far as one press needs, so with more than that waiting the page says "at least".

## Integrity scan

`integrity-scan` (off by default; Run now works) runs `ffprobe` on library files, newest imports first,
`integrity_scan.files_per_run` (200) a run, remembering each file it checked. Files that have no duration or report
decode errors go to To fix → *Files that won't play*, with **Replace file…** (delete it through the arr, then search;
the Recycle Bin is the undo). A file that `ffprobe` can't open, or that takes too long, shows there as "couldn't
check", without that button: it may be the disk or a permission. When Optimizearr can read the file, and `ffprobe` said
on two nights in a row that it isn't a video, the row says "won't open, two nights in a row": look at it yourself. Such
files are tried again after the ones never tried, with a tenth of each run. Once a week the scan looks at every file on
the disk. In between it asks only for new files, files that Radarr or Sonarr lists differently, and files not checked
yet. A library that is down, or whose folder isn't mounted, keeps what earlier runs found.

**Old files read again** (1.3.0, off by default): set **Old files read again, a run** (`integrity_scan.recheck_per_run`, 0 to 1000) on
Settings → Rules → Integrity scan. Once every file was checked, each run also reads that many of the files read longest ago, never the
same one twice in a week and never more than `files_per_run` in all. It keeps a small fingerprint of 16 samples a file. A file whose
samples changed while its size and date didn't is on To fix as "changed on the disk", without a Replace button. These are samples only:
most small damage is missed. After a disk rebuild, Storage → Integrity scan offers it. Details: [commands.md](commands.md#files-and-storage).

What each write here does, its gate and its undo: [safety.md](safety.md) and [write-gates.md](write-gates.md#files-on-disk).
