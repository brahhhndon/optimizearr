**Queue cleaning**

- **A film called *The.Bell.Jar* isn't malware.** A release whose name only ends like a program's needs a second sign: a file inside, or the warning of Radarr or Sonarr. Without one it is listed as needs you, and nothing is removed.
- **Titles in a profile you are deleting are left alone.** While a library's `delete_profiles` names a title's profile, or the profile can't be read, its downloads stay and the row says why. Malware still goes, without a new search.
- **Stalled Lidarr torrents that belong to no title are listed.** They are only shown: no strike, no button and no removal.
- **More unfinished files count.** A file ending in `.part` under a torrent's name now keeps a torrent that never got a byte, as one ending in `.!qB` did.

**Torrent clients**

- **An unfinished Transmission file no longer holds back a finished torrent.** Transmission adds `.part` to a file it is still writing. Such a file counts as there now, so another torrent with a file of the same size can be removed without waiting for it. A shared or linked file still keeps both.
- **A lost connection tags nothing as dead.** While no torrent of a client has a peer or any speed, `qbit-signals` counts no stalled torrent there, and its log says why. Before, three such runs tagged them all.
- **What a client doesn't say is said.** Transmission doesn't tell whether peers have a full copy, so the log counts the stalled torrents left out.
- **Seeding time goals work in Transmission and rTorrent.** More torrents can show as done seeding, with Remove…. A Transmission
  torrent's own idle limit is its goal, unless its indexer wants a ratio alone. rTorrent's time counts from when it finished.
- **An unknown seeding goal keeps the torrent.** So does a grab from more than 120 days ago, when the torrent has only its own
  idle limit.

**Indexers**

- **A removal counts only in its own library.** The same torrent in two libraries, removed from one, counted in both. An indexer's share can go up, and suggested Prowlarr priorities can change: in a made-up example 60% became 75%, and two indexers that looked alike got different numbers.
