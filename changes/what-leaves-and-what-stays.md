**Deletes and quarantine**

- **An unfinished Transmission download is no longer offered for Quarantine…** Its `.part` file was listed as left behind.
- **Quarantine… now goes by Deluge's own file list,** so a torrent you renamed by hand there no longer loses its file. If the
  list can't be read, nothing moves.
- **Quarantine… leaves subtitles alone when another video there has the same name.** They may belong to the copy that stays.
- **Empty expired…, Quarantine… and the torrent buttons now do only what their confirm page lists.** A file or torrent shown as
  "left alone" was sent too, and done if its reason was gone by the time you pressed.
- **Turning off per-season rules gives the whole series a new grace period.** It kept the old date of its one season.
- **The Monitor and Unmonitor confirms now say that Sonarr turns on every episode of a season,** and the Restore… confirm says how
  many of the titles it monitors again have no file now.
- **Compare with now on Storage takes less memory on a large library.** It reads only what it compares, and uses the file list the
  Storage page already holds.
