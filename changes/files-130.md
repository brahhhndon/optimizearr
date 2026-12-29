**Files and labels**

- **Optimizearr notices when Radarr or Sonarr was rebuilt.** Its titles have new numbers then, so skips, hidden rows and the Undo
  of older label runs could hit other titles. They are held for that library, and To fix lists the skips to set again.
- **The Undo of a label leaves a file alone when its number belongs to another title now**, and says so. Monitor and Unmonitor
  change nothing in that case either.
- **Keep it fixed leaves a label alone that you put back, also when a restart had cut its run off.**
- **The Undo of a delay profile refuses when another profile has its number now.** A profile is named with its delays and tags.
- **Rename checks the new names again.** When they changed since the confirm page, nothing is renamed. Reload a confirm page
  that was open during the update.
- **A title deleted while a batch is renamed is skipped.** It stopped the whole batch before.

**Checks**

- **The integrity scan gets past files it can't open.** They took each run's whole share. Now they come last, and get a tenth
  of it when there are other files to read.
- **A file that opens on the disk but isn't a video on two nights says so**, with Rescan and the advice to look at it yourself.
- **The integrity scan is lighter on the disks.** Files it knows are asked for once a week, so a file changed outside the app is
  noticed up to a week later.
- **Transcoded 4K titles are listed for the picture only.** Optimizearr asks Tautulli, and leaves out a title when only its sound
  was converted. When Tautulli doesn't say, the row tells you to look there first.
- **The Plex check no longer counts Plex's optimized copies as second versions**, and knows titles matched by the older agents.
- **A subtitle tagged only "hi" counts as Hindi.** Next to another language it still means hearing impaired.

**Storage and imports**

- **The Recycle Bins' size counts each file once**, also when two apps share a bin. Files that are also linked elsewhere are said
  apart, because emptying the bin frees none of them.
- **A journal stays while a file it moved is in the quarantine**, so Empty expired… and Move back… still know it.
- **Media servers lists the libraries that differ first.** When none could be compared, it says that once.
- **The Cleanuparr import names three more things it leaves out**: the malware blocker's ignored downloads, the internet check, and
  the seeding rules for Deluge and Transmission.
