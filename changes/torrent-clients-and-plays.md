**Torrent clients**

- **Deluge right after a start.** For about a second its web page says it is connected and lists no torrent. That now counts as "not read", so jobs wait for the next run instead of taking every torrent for gone.
- **Transmission's folder for unfinished torrents counts as in use.** Torrent check no longer calls that folder, or an old unfinished file in it, left behind, and Quarantine refuses those files.
- **Your ignore rules hold Lidarr's torrents too.** With Lidarr 3.1.2 or newer, a rule by tag, category or tracker didn't hold its downloads in the queue.

**Leaving Soon**

- **A play in another library on the same server keeps a title.** With HD and 4K libraries on one Plex, Jellyfin or Emby, a movie watched in one no longer leaves from the other. A library that can't be read stops the sync and the delete.
- **The page names a library on the same Jellyfin or Emby that isn't read,** because it mixes movies and TV or is for home videos: a play there can't keep a title.
