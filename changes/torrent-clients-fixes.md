**Torrent clients**

- **Mover pause minds qBittorrent's inactive seeding limit**, which goes on counting while a torrent is stopped. One close to
  it isn't stopped, and a held one is started early, so Radarr/Sonarr doesn't remove it as finished.
- **Mover pause and space pause no longer forget a torrent** that was being checked, had missing files or was in error when
  they looked. It stays on their list and is started later, with an alert if that takes too long.
- **A proxy's error (502, 503, 504) is not taken for qBittorrent's "no".** The torrent may have stopped, so it stays on the
  list and is started again.
- **Torrents with a failing tracker are found again on qBittorrent 5.1 and newer.** Tag dead and unlinked torrents lists
  them; it doesn't tag them.
- **Unregistered torrents are found past the first 200 idle ones.** Each run goes on where the last one stopped, and the ones
  you press a button for are always checked.
- **The wait before Remove unregistered starts over when the tracker works again** in between, and an unregistered torrent no
  longer counts as a working one when a tracker outage is judged.
- **Remove with files into the quarantine moves only the torrent's own files,** as the torrent client lists them, not
  whatever else is in the folder. If the list can't be read or doesn't match, the files stay.
- **An Undo that stops half way can go on.** One torrent the client doesn't take is named, the others are still undone, and Undo
  stays offered for the rest.
