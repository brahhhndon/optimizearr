**Queue**

- **Remove… and queue cleaning never delete files in a Usenet folder,** also when a torrent client saved them there. The
  download only leaves the queue. A SABnzbd or NZBGet folder setting that covers your torrents too counts as a whole, unless
  the Usenet folder lies beside them: then the page says to set it to the client's own download folder.
- **Files another client may seed stay.** If Radarr, Sonarr, Lidarr or Readarr lists a torrent client that isn't set up
  here, torrents stay in their client. Set it up under Integrations, or delete it in the app if you no longer use it.
- **One qBittorrent under two addresses counts as two.** If Radarr, Sonarr and Optimizearr reach it at different addresses,
  torrents now stay in it. Use the same address in all of them; the Queue page names both.
- **A torrent saved in a library folder stays,** so a title's own file never goes with it.
- **Two torrent clients that reach one folder under different paths** are seen as sharing its files, so they stay.
