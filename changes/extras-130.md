**Upgrade search**

- **An update can search more: up to 20 extra searches a day for missing titles and titles below their cutoff, together.** Only when
  no other kind has a title left, and only where that kind's daily number is still the shipped 2. A number of your own stays. Set
  Extra searches a day to 0 on Settings → Schedule to turn it off.
- **Try 10 titles.** While the upgrade search is off, it names the ten titles that are first in line, searches each once after you
  confirm, and shows what came of it, with the sizes. It stays off.
- **A limit in GB a week for what the upgrade search downloads**, off until you set one on Settings → Schedule. Setup asks for it.
- **It can wait while somebody watches** Plex, Jellyfin or Emby, at most four hours, and so can the integrity scan. Off until you
  tick it.
- **Without Tautulli, titles played lately in Plex are searched first.** It asks Plex for its last plays.

**Buttons**

- **Tick titles on Wanted and search them together**, at most 10 a press and inside your searches a day.
- **Undo this run… for Relabel… and the upgrade search's two repair jobs.** It needed the command line before.
- **Lidarr: the Queue page says which edition of an album a download is** when Lidarr expects another one, and **Import this
  edition…** picks it in Lidarr and imports it. It asks first, takes one album a press, and has no Undo here. When two editions
  fit, it suggests none.
- **An undo goes on without a library that can't be reached or is no longer in the config**, and names it with its number of
  skipped files. The whole undo was refused before.
- **Leaving Soon has Preview now while it is off.** It shows who would enter, and changes nothing.

**Checks**

- **The integrity scan can read old files again**, off until you set Old files read again, a run on Settings → Rules. It lists a file
  that changed on the disk while its size and date didn't. It compares samples only: most small damage is missed.

**Your own rules**

- **Keep and Efficient rules can ask for ended series, a codec and the day a title was added** (`ended`, `codec`, `added_before`).
