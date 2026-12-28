**Queue cleaning**

- **An early episode from a file such as `readme1.mkv` or `web.mkv` gets a To fix row too.** A number or a common word in
  the name is no sign that it is the episode. It removes nothing.
- **A config check of one library no longer lifts the hold for the others.** After `verify --only sonarr`, "not an upgrade"
  downloads in Radarr stay held until a check that reads Radarr passes.
- **Remove the N flagged downloads… names a library that didn't answer**, or whose queue is too long, instead of saying that nothing is flagged.
- **Queue shows Lidarr's stalled torrents** (Lidarr 3.1.2 and newer), with what the torrent client says. They are only
  listed.
- **A Deluge torrent isn't moved off a label when that would make Deluge stop, remove or move it.** This is only so when
  the label has settings of its own for that and Deluge's general ones are on.
- **Downloads held because their library was left out of the config check still count toward the safety stop.** 21 to remove
  and 5 held that way are 26, so nothing goes.
