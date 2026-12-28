- **Private trackers: only the tracker's name is kept now.** Since 1.0.0 the queue report held a listed torrent's full
  tracker address, often with your passkey, and `/api/queue` showed it to all who can read your pages. If that is only
  you, do nothing. If not, get a new passkey after this update.
- **Old reports are cut when they are read.** Old queue cleaning journals and the state database are not changed: they
  hold the old address until they expire (180 days unless you changed it). No page shows it. Don't share a copy of
  `/config`.
- **Keys in an app's own words are hidden too.** Three reports could show SABnzbd's API key or an indexer's. If others can
  read your pages, make new keys after this update. Then put SABnzbd's in Radarr, Sonarr and Optimizearr, and the
  indexer's wherever you use it, or downloads stop.
