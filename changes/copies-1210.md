**Storage**

- **Copies names the library whose files weren't found,** and asks whether its folder is mounted when none was.
- **Quarantine leaves the kept copy's subtitles** when both videos have the same name (`Film.mkv` and `Film.mp4`).
- **Quarantine refuses a file left behind in a torrent folder when it can't ask every torrent client** that Radarr or Sonarr
  names, and a file that Deluge lists under a name set by hand.
- **The storage check's log no longer counts a file twice** that two libraries share.
