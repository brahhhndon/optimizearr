**Deletes**

- **Delete this copy… checks the other copy first.** It reads the other libraries right before the delete and stops when
  none has a copy on the disk any more, when one lists the very same file, or when one can't be read. The confirm names only copies
  it just read.
- **Leaving Soon never deletes a folder another library uses.** It asks every other library first, and stops when one has
  files in that folder or can't be read.
- **A title counts as added when its files came**, not when Radarr or Sonarr first listed it: a movie that waited a year
  for its release is not old the day it downloads.
- **Watch history is matched by the Plex item too**, so a show Plex names differently isn't called never played. While Tautulli's
  history is younger than a rule, nothing is called never played.
- **A longer grace period** also counts for titles already in Leaving Soon.
- **A season delete that stops halfway** stays in the list, so it can be tried again.
- **Clear in Seerr leaves the other library's request alone** while that library still has the title, such as the 4K copy.

**Storage**

- **One file in two libraries is no longer called a duplicate.** Storage and To fix say it is one file, with no Delete
  button.
- **A Read only library that is down** no longer makes its files look untracked: the check says it wasn't read.
- **Integrity scan: a run that can't read everything loses nothing.** A library that is down or not mounted keeps its
  results, and its bad files stay on To fix with the date they were found.
- **A replaced episode** is only called ok when that same episode was checked.
- **Quarantine leaves the kept copy's subtitles** where they are.
- **"Why isn't this hardlinked?"** finds the import of a file that was renamed since.
- **Watch history ideas** read all of Tautulli's history, and don't suggest Efficient where it would replace nothing.
- **The 4K / 1080p comparison** also finds 4K libraries by their name or pack.

**Undo**

- **A journal cut off in its last line can still be undone.** The undo says it left the line out, and names a change that
  may have been applied.
