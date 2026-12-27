**Queue**

- **Remove… and queue cleaning never delete files in a Usenet folder,** also when a torrent client saved them there. The
  download only leaves the queue.
- **A Usenet Folders setting that covers your torrents too** keeps them all in their client when no Usenet folder is found
  beside them, or when SABnzbd and NZBGet share such a folder. The page says how to set it right.
- **Files another client may seed stay.** If Radarr, Sonarr, Lidarr or Readarr lists a torrent client that isn't set up
  here, torrents stay in their client. Set it up under Integrations, or delete it in the app if you no longer use it.
- **One qBittorrent under two addresses counts as two.** If Radarr, Sonarr and Optimizearr reach it at different addresses,
  torrents now stay in it. Use the same address in all of them; the Queue page names both.
- **A torrent saved in a library folder stays,** so a title's own file never goes with it. If a root folder
  is the whole share, that keeps every torrent: the Queue page says how to correct it.
- **Two torrent clients that reach one folder under different paths** are seen as sharing its files, so they stay.
