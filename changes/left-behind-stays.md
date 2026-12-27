**Queue**

- **A stuck torrent that has to stay in qBittorrent now stays in the queue too.** Before, it was only taken off the queue, so
  Radarr/Sonarr never imported it when it finished. With `change_category` on it isn't moved to another category either.
