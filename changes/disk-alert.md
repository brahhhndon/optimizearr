**Alerts**

- **Disk alert: two big writes count as use.** On a disk whose total size normally stays the same they could look like
  two removed disks, so the alert came late or never. The price: if you really remove two disks within 30 days, you may
  get a false alert, which nearly always ends by itself.
- **"Disk nearly full" can be muted on its own** (Settings → Notifications). Its push now has that name instead of
  "Disk running out". A mute of "Disk running out" still covers both.
- **Fewer repeats of the disk alert.** A library that leaves the open alert and comes back within a week is not sent
  again, unless it has under 7 days left or is clearly worse than before. The first alert about a library never comes later.
- **Status, Trends and the weekly report say "nearly full"** also when more than two weeks are left, for as long as the
  alert does.
- **Two libraries on one disk now say the same time left** after a disk was removed, also when Radarr or Sonarr lists
  that disk's size for only one of them.
