**To fix**

- **Several titles can stop being skipped at once.** Tick skipped rows on To fix and press Stop skipping the ticked… (at most 40).
  It has the same confirm page and tick box as Skip.

**Apps and media servers**

- **Testing an indexer is one press.** Retest, Retest all and Retest indexers no longer ask first: a test changes nothing. Every
  button that changes an app still asks.
- **Refresh in Jellyfin or Emby is one press for one title.** For several ticked titles the confirm page and its tick box stay.

- **Stop checking… and Remove… have the same amber confirm page.** Stop checking a library that is gone no longer needs a tick:
  a config backup brings it back. Both pages name the saved key that goes and say that no job reads the library again.

**Storage**

- **Tick boxes on the list of biggest files.** With 25 rows a page, tick rows and press Stage selected: Efficient. It is only
  staged: nothing changes before you run the plan and Apply on Changes.

**Settings**

- **The viewer token shows the day it was last used.** Only the day is kept, not who used it or for what. A new token starts
  without one.
- **Copies of the Keep, Efficient and style lists are under Config backups.** Diff shows each title whose list differs. Roll back…
  stages those titles on Changes, and nothing is put back before the plan and Apply.
