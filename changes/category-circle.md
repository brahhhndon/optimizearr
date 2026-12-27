**Torrent clients**

- **Category rules that go in a circle move nothing.** With `radarr` to `seed` and `seed` to `radarr`, the same torrents
  were moved again at every run. Now the job says which rules, turning it on is refused, and an import leaves them out.
- **Undo of a category move works on rTorrent when the old label is gone.** rTorrent has a label only while a torrent has
  it, so after moving the last one Undo put nothing back. It now puts back the label that torrent had, and no other.
