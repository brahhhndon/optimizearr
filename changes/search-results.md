**Upgrade search**

- **A file under the quality its profile wants is searched even when its score is high enough,** x265 files too. The daily
  limit of that list stays (2 a day, unless you changed it), and a file you picked by hand is left alone.
- **Quality comes before score there:** a 720p x265 file with a high score can be replaced by a 1080p x264 one, as Radarr
  and Sonarr already do on their own.
- **How a search ended is told better:** the same torrent grabbed again counts for the later search, a season is followed
  until its last download is in (14 days at most), the release named is the one that came in, and a title you removed
  keeps its result.
