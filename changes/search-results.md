**Upgrade search**

- **A file under the quality its profile wants is searched even when its score is high enough,** x265 files too. It is in
  the **Cutoff unmet** list and starts by itself where the upgrade search is on. That list's limit stays (2 a day, unless
  you changed it). A file you picked by hand is left alone.
- **Radarr and Sonarr look at quality before score,** so a 1080p file with a lower score may replace a good 720p one, also
  one with lossless sound or HDR. **Keep** or **Skip** on a title prevents it, and the two new ticks do so for a library.
- **How a search ended is told better:** the same torrent grabbed again counts for the later search, a season is followed
  until its last download is in (14 days at most), the release named is the one that came in, and a title you removed
  keeps its result.
