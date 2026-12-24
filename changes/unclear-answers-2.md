**Buttons and confirms**

- **A torrent whose removal got no clear answer is no longer counted as "not sent".** The page names it, says it may
  or may not have been removed and where to look, and says whether its files may be gone.
- **Restore says which profile changes are not certain.** Titles whose change got no clear answer are listed apart from
  those Radarr or Sonarr refused.

**Leaving Soon**

- **One collection, also after a bad answer.** When making the collection got no clear answer, the same run no longer
  makes a second one for the next library.
- **A title added without a clear answer is still looked after.** If it stops matching the rules before the next run, it
  is taken out again.
- **Disk tiers read the right disk.** When Radarr or Sonarr left the library's disk out of its list, the container's own disk
  was read in its place, and a nearly full one could shorten the days. Now the normal rules apply then.
- **A pin to Home is not repeated blindly.** After no clear answer, the next run first looks where Plex has it pinned.

**Download clients**

- **Transmission: a missing file list keeps the files.** If Transmission leaves out the file list of a torrent whose
  name may differ on disk, nothing is removed with its files.
