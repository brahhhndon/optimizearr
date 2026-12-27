**Fixes**

- **Queue cleaning no longer removes healthy downloads after an internet outage.** With removing on, six hours without
  internet or VPN, or with qBittorrent's session paused, counted as stalled. Now that time doesn't count, and nothing is
  removed while it isn't clear whether the line is up.
