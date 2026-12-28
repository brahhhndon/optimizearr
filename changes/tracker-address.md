- **Private trackers: only the tracker's name is kept now.** Since 1.0.0 the queue report held a listed torrent's full
  tracker address, often with your passkey. Anyone who could read your pages could get it through `/api/queue`. If
  others can see your pages or files, get a new passkey after this update.
- **Old reports are cut when they are read.** Old queue cleaning journals and the state database are not changed: they
  hold the old address until they expire (180 days unless you changed it). No page shows it. Don't share a copy of
  `/config`.
- **Keys in an app's own words are hidden too.** Radarr or Sonarr can quote SABnzbd's API key in a health message, and
  SABnzbd can name a download after its address, indexer key included. To fix and two reports showed that as it was.
  Now only the host stays.
