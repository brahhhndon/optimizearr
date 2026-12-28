**Changes**

- **A renamed or deleted quality profile stops only its own library.** The others still plan and apply; the upgrade search
  waits everywhere until it is fixed. Changes says which profile is missing, its new name if known, and where to choose it.
- **A profile that is still in use no longer fails the Apply.** The plan names the titles that use it and leaves it. Once
  they have moved, a later plan deletes it. The Apply's result names it, and the upgrade search leaves those titles out.
- **No title moves into a profile that no plan sets up.** The move is left out and the plan says why. Until that is fixed, the
  upgrade search leaves a title alone that belongs in Keep or Lossless, and a waiting Lossless movie pauses queue cleaning.
- **An Apply that needs a second round says so.** Deleting the *File on disk* format by hand, or switching a feature off,
  ended in "check found something". Now it says part 1 of 2, and one more plan and Apply does the rest.
- **Stop scoring it no longer leads to a delete.** With "Delete formats this tool didn't build" on, a format you chose to
  stop scoring stays in the app at 0.
- **A profile or format of your own with a name like ours is no longer an error.** A profile that ends in "· Keep" and that
  nothing scores, or your own format with x264 in its name, gets a note in the plan.
- **Your choice for file names stays.** An update of a format no longer turns off "Include Custom Format when Renaming".
  Compare and Restore now see that switch and the names of the conditions.
- **The plan shows every setting that changes.** Upgrades Allowed, the minimum score and the cutoff come first and never
  fold away; only long score lists do.
- **The note about changes you didn't stage shows again.** Apply's confirm had lost it. It also shows when a group's move,
  which counts for every library, is staged.
- **The plan warns of a picked 4K profile before the Apply,** not only after it.

**Restore**

- **Restore into a rebuilt app moves no wrong title.** A rebuilt app numbers its titles anew. New backups know which title
  each number was; a title that doesn't fit keeps its profile and is named. For older backups the confirm says this can't be
  checked. An empty app counts as rebuilt too.
