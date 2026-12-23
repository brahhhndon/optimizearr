**Torrent clients**

- **Mover pause minds qBittorrent's inactive seeding limit**, which goes on counting while a torrent is stopped. One close to
  it isn't stopped, and a held one is started early, so Radarr/Sonarr doesn't remove it as finished.
- **Mover pause and space pause no longer forget a torrent** that was being checked, had missing files or was in error when
  they looked. It stays on their list and is started later, with an alert if that takes too long.
- **A proxy's error (502, 503, 504) is not taken for qBittorrent's "no".** The torrent may have stopped, so it stays on the
  list and is started again.
