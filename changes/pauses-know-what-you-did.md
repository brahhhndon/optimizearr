**Torrent pauses**

- **A torrent you started and then stopped yourself stays stopped.** The pauses for low space and for the mover no longer
  start it again, once one of their runs has seen it running.
- **Deluge: a torrent that vanished in the middle of a pause no longer leaves others stopped for good.** Those that were
  stopped are remembered and started again.
- **The mover pause counts its longest hold for each torrent by itself.** A torrent starts again after 8 hours at most, or
  after the hours you set, whatever the mover says.
- **When a torrent client's address changed, the torrents stopped at the old one aren't forgotten.** An alert says so, and
  the Start button takes them off the list.
