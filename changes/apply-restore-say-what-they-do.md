**Changes, Apply and Undo**

- **Restore… lists what goes back.** Its dry run and confirm page name every value, now → backup: scores, minimum
  scores, conditions, sizes, naming, delay and release profiles. Before, only the number of formats was shown.
- **Restore checks itself.** It reads the library back after its last write and says "restored and checked", or lists
  what isn't as in the backup and counts as failed.
- **Apply stops at the first library that fails its check.** The libraries after it get no changes, and the result says
  which are done, which failed and which were not touched.
- **The plan names the release groups.** A format's update says which groups are added and removed, instead of only
  "update its conditions".
- **A restart during Apply is no longer silent.** An Apply, restore or rename that a restart cut off or never started
  shows as a result with what to do next, on To fix and as a push. It is never started again by itself.
- **Undo after a half-finished run names the right backup.** When the run before didn't finish on a library, its older
  backup is shown too, with its own Restore…
- **Compare shows delay and release profiles** when both backups hold them.
