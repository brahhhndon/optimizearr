**Media servers**

- **Jellyfin and Emby: older files get their date back too.** When an upgrade's file was made days ago, the date fix
  skipped it and the title looked new. It now puts the recorded date back. Without a recorded date it leaves the title
  alone and says so.
- **Refresh in Emby works.** It refused every title before, because it asked Emby for the library in a way Emby
  doesn't answer.

**Download clients**

- **Transmission: your Ignored categories always match.** Radarr and Sonarr add their label in any place, and only the
  first one was read. Every label counts now, and tag cleaning never removes the apps' own label.
- **Transmission 4.0: names with characters like : or ? are found on disk.** Those files have another name there, so
  "Remove with files" could miss that another torrent uses them. The path now comes from the torrent's file list.
- **Transmission: a dropped torrent with two addresses for one tracker is found.** The unused second address made it
  look as if the tracker still worked, so the torrent was never offered for removal.
