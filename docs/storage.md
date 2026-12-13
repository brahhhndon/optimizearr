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
   → Folders**, or add a `storage` block by hand. Without one, `storage-audit` reads only the arrs: copies across
   libraries and space by codec and variant.

   ```json
   "storage": {"path_map": {"/data": "/host/media"}, "torrent_roots": ["/host/media/torrents"]}
   ```

   `path_map` maps the arrs' root folders to the same folders as this container sees them, mounted read-only
   ([download-clients.md](download-clients.md#path_map-the-same-folder-as-each-side-sees-it)). The walk never enters
   the Usenet folders, pauses during an Unraid parity check, and stops after `max_files` (500,000).
2. **Read the Storage page** after the Sunday `storage-audit`, or press **Run now**.
3. **Quarantine** (optional): make the media share writable (Unraid template: *Media share* `/host/media` →
   Read/Write; Compose: drop `:ro`), then **Settings → General → Quarantine**. To fix says so while the share is
   read-only.
4. **Empty expired…** (optional, a separate switch): `quarantine.cleanup_enabled`.
5. **Integrity scan** (optional): turn the job on under **Settings → Schedule**.

## The Storage page

`/storage` is read-only. It is built from the weekly `storage-audit` (Sundays 07:15; Run now works) and the reads it
already makes.

- **Space hogs:** every library file, sortable: largest first, most GB per hour of run time, or files not in x265
  yet, by library, with CSV and JSON. A text box filters by title, path, library, codec or quality, and the score
  column sorts too. Each row links to its title page and offers **Stage: Efficient (prefer smaller)** where that
  library takes it, so the upgrade search looks for a smaller copy; a library whose rows have no such button says why
  above the list, with the one thing to do (for example, tick Efficient on Settings → Libraries). Rows replaced since
  the audit are marked; Read only libraries are hidden unless you ask.
- **Copies side by side:** a title kept in more than one library (same TMDB or TVDB id) in columns: library,
  quality, codec, resolution, HDR, audio, size, score and path, and what keeping only the biggest copy would free.
  A 4K copy next to a 1080p one is listed apart, as expected. For a movie, **Delete this copy…** removes one copy
  through its arr (a confirm page; the arr's Recycle Bin is the undo) and unmonitors that title there. A series pair
  has **Open the title** and **Open in Sonarr ↗** instead: a whole series is unmonitored and deleted in Sonarr.
- **Integrity scan:** how much of each library `integrity-scan` has checked ([below](#integrity-scan)).
- **Quarantine:** each dated quarantine folder with its age, file count and size; open it to see the files.
- **Disk space:** free space now. The trend and the day each disk fills are on [Trends](trends.md#disk-forecast).

The rest of the audit's findings land on **To fix → Storage ideas**: files stored twice, untracked files (each untracked title folder with **Add to** *library*…, the arr's own lookup
to add it, nothing searched; not on Read only libraries), recent
quarantine moves (with Move back…), and, with Tautulli (or Jellyfin's or Emby's watch history) connected, big titles
nobody has watched in two years (`watch-audit`), with about how many GB each would give back as Efficient.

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

Off until you turn it on (Settings → General → Quarantine, `quarantine.enabled`). Untracked library files and
orphaned torrent-folder files then get a **Quarantine…** button.

- It **moves**, never copies or deletes: a link and unlink on the same file system into
  `<root>/.optimizearr-quarantine/<YYYYMMDD>/`, keeping the path under the root. A move across file systems is
  refused.
- It refuses anything under `usenet/complete` or `usenet/incomplete` (and the folders `sab.path_map` or
  `nzbget.path_map` point at), anything outside the media roots, folders, symlinks, and any file an arr or a torrent
  still uses. If it can't read the arrs or the torrent client, it moves nothing.
- A video's subtitle files beside it go with it, each checked the same way.
- At most `quarantine.max_per_confirm` (20) files a press, each journaled before it moves.
- **Undo:** To fix → Storage ideas → **Move back…** puts the files back exactly where they were, and refuses if
  something already sits at the old path.

The Unraid template's media share is optional and read-only, so the container itself can't change your library.
Quarantine needs it read-write: on Unraid set the template's *Media share* (`/host/media`) Access Mode to Read/Write (with Compose,
drop `:ro`). To fix says so while the mount is read-only.

## Empty expired…

Off until `quarantine.cleanup_enabled`, a switch of its own (turning quarantine on doesn't turn this on). On
**Storage → Quarantine**, **Empty expired…** permanently deletes quarantined files whose dated folder is older than
`quarantine.expire_days` (30; never less than 7). A red confirm page lists each file and says it can't be undone; you
tick the box; at most `quarantine.max_per_confirm` files a press. Every file is checked again right before it goes:
still inside a dated quarantine folder of a media root, no symlink, not in a Usenet folder, past its expiry. Never
scheduled. Move back… can't bring these back.

## Integrity scan

`integrity-scan` (off by default; Run now works) runs `ffprobe` on library files, newest imports first,
`integrity_scan.files_per_run` (200) a run, remembering each file it checked. Files that won't open, have no
duration or report decode errors go to To fix → *Files that won't play*, with **Replace file…** (delete it through
the arr, then search; the Recycle Bin is the undo). Details: [commands.md](commands.md#files-and-storage).

What each write here does, its gate and its undo: [safety.md](safety.md) and [write-gates.md](write-gates.md#files-on-disk).
