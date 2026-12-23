**Reports**

- **A library that doesn't answer keeps its last results.** An arr that restarts during the nightly checks no longer
  empties its half of a report. Its rows stay, with the time they are from, and the check runs once more ten minutes
  later. When no library answers, nothing changes.
- **Titles already reported don't alert again** when their library is back after an outage.
- **Space saved counts a file once.** A file with two episodes was counted once for each.
- **Removals you might regret compares the same episode.** A removed release was compared with whatever the series
  imported last.
- **Upgrades finds the release behind a replaced episode.** A long series hid it, so a real upgrade could read as
  "Replaced with worse".
- **Which lanes find upgrades counts searches that led to an import.** One season search that brought in twenty episodes
  made a poor lane look good.
- **Folders with a torrent's file in them are never listed as left behind.** This was wrong for qBittorrent's
  "Create subfolder".
- **Setup warns again about x264 files whose name doesn't say x264** before you turn on the rule that needs it.
- **eztv and TGx are no longer listed as new release groups.** They are the sites that posted the release.
- **A format whose pattern only Radarr and Sonarr can read is named as left out of the score**, instead of silently
  counting as no match.

**Other fixes**

- **Restore names the titles that didn't go back to their profile**, finishes the rest and says to run it again. It
  said "restored" before.
- **A finished Usenet download nobody imported shows its size.** When queue cleaning took it off the queue, To fix says
  so instead of sending you to import it by hand.
- **To fix says when your Bazarr names no library** and where to tick them. It said to add a Bazarr.
