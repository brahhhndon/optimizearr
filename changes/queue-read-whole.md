**Queue**

- **A queue that can't be read whole removes nothing.** An empty answer from Radarr or Sonarr, or a queue of over 1,000
  downloads that moved while it was read, counted as "nothing else needs it". Now the files stay and the page says why.
- **An app that just started isn't believed yet.** For its first 5 minutes, and while it can't reach a download client, its
  queue may look empty. Until then nothing is deleted from a torrent client, and the page names the app and the cause.
- **An app that answers with nothing stops the check that asked.** The upgrade search, queue cleaning, Remove with files
  and the quarantine took an empty answer about health, running tasks, free space or the library as "all is well".
- **A long queue gets more time to answer,** up to 2 minutes.
