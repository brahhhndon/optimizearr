**Queue**

- **Remove… and queue cleaning never delete files in a Usenet folder,** also when a torrent client saved them there. The
  download only leaves the queue.
- **Files another client may seed stay.** If Radarr, Sonarr, Lidarr or Readarr lists a torrent client that isn't set up
  here, torrents stay in their client. Set it up under Integrations, or delete it in the app if you no longer use it.
- **Two torrent clients that reach one folder under different paths** are seen as sharing its files, so they stay.
