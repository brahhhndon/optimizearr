**Queue cleaning**

- **Slow downloads can really be removed.** With Slow on, a limit set and removals on (Settings → Schedule), a download that stays too slow now goes, with its files in the torrent client. Small progress no longer starts its strikes again. If you had Slow on, look at Queue after updating.
- **A fast or nearly done download is left alone.** The speed is measured over an hour, once for a whole season pack. One good hour takes every slow strike back, and a download that is 95% done is never removed as slow.
- **Strikes stay when an app was down.** If Radarr or Sonarr can't be read, that library's strikes are kept for up to 7 days, so a stuck download can go sooner than before. Time nobody could look doesn't count, also when the torrent client or Optimizearr was off.
- **A torrent in error has its own row on Queue.** When the torrent client stopped it with an error, such as a full disk, Queue says so. It is never removed for it.
- **Queue and Strikes promise only what will happen.** They no longer give a removal time for a Read only library, for a torrent still waiting for its idle days, or when the safety stop would hold the run. Strikes says when a torrent stays in the client.
- **Queue says what the removals brought.** About queue cleaning counts the last week's removals, how many were searched again and how many got a new file. The words no longer promise a new search where none starts.
- **Episodes are counted once.** Six downloads of one episode read as 6 downloads, not 6 episodes. On Upgrades, a season's Now leaves out the episodes that have no file.

**Download clients**

- **Mover pause leaves the client alone most of the day.** It asks the torrent client only near the mover's start and while it holds stopped torrents.
