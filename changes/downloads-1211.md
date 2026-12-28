**Queue cleaning**

- **An early episode is no longer called a fake by its date alone.** Grabbed over two days before it airs, it is listed as Early
  and stays, unless a second sign says it is a fake: far too small, no video in it, or a file name that doesn't fit. One without
  seeders waits for your **Remove…**.
- **A finished torrent now stays in the client when Radarr or Sonarr has no indexer of its name**: it was renamed or deleted since
  the grab, or another tool pushed the release. Its seed goal isn't known then.
- **Remove and blocklist… never blocklists when its page said it can't.** A confirm page left open during this update has to be
  opened again.

**Low space pause**

- **A pause that never arrived is tried again at the next run**, while the torrent still downloads.
- **After more than 7 days without a run, paused downloads wait for you.** Once space is back an alert says so, and **Start the
  torrents paused for low space…** on To fix starts them. Before, they started by themselves.
