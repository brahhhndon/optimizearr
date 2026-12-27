**Fixes**

- **Queue cleaning no longer removes healthy downloads after an internet outage.** With removing on, six hours without
  internet or VPN, or with qBittorrent's session paused, counted as stalled. Now that time doesn't count, and nothing is
  removed while it isn't clear whether the line is up.
- **Empty expired… never deletes what may be the last copy.** It now checks that the copy your library kept is still on
  the disk, and leaves the file when it is gone or not known. That includes orphans, a removed torrent's files and files
  moved by an older version: Storage lists them, and you delete them by hand.
