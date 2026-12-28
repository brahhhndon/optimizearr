**Buttons and confirms**

- **A torrent stays when a file in the torrent folders can't be looked at.** An older fault: in a folder that could be listed
  but not opened, a file shared with another torrent went unseen, so this torrent's files could be deleted. A hardlinked
  copy survived that; one that was only a symlink lost its data.

- **Queue says what to do when a folder keeps torrents in their client** because it can't be read.

**Leaving Soon**

- **A title stays when its folder can't be looked at here** and another library may keep files in it. Until now that check
  found nothing then, and the delete could take the other library's files too.

**Storage**

- **The Storage check names the folders it couldn't read** on Storage and To fix. Until now their files were missing from the
  lists as if all was well, and a Recycle Bin that couldn't be read counted as 0 GB.
- **The torrent check names them too,** on To fix, instead of saying 0 left behind and 0 dangerous files.
- **Quarantine no longer says it is empty** when its folder can't be opened.
