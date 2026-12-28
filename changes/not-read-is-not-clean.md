**Checks**

- **A setting the Apps check couldn't read is "not checked".** It used to drop the warning, and could say "fixed". Now it
  names what it couldn't read and keeps what the last check found there. Lidarr, Readarr and Whisparr too.
- **The Plex, Jellyfin and Emby checks no longer say "Clean" when a library couldn't be read.** They name it and keep its
  last results. A library that had files and suddenly lists none counts as empty after three checks.
- **Lost watched marks stay on To fix** until the title is watched again, is gone, or you hide it. They were listed once,
  then forgotten. If you marked something unwatched on purpose, hide its row.
- **Jellyfin and Emby:** when the played state can't be read, watched titles are no longer all listed as lost, and
  the check doesn't say "Clean". A server that doesn't answer keeps its last results on To fix.
- **Home videos in Plex are no longer listed as "unmatched".** Only movie libraries that share a folder with Radarr count.
- **The deleted file check no longer loses its memory** when an app lists no titles once.
