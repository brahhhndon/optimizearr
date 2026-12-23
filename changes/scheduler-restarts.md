**Jobs and alerts**

- **A restart no longer counts as a failed job.** A check that a stop cuts short runs again after the start; a job
  that changes things waits for its next time.
- **A job you turn off while it waits in the queue doesn't run any more.** Saving a setting also no longer pushes a
  job that is due to the next day.
- **A muted alert stays out of the daily digest too.**
- **A damaged state file is kept and reported.** It was dropped in silence. The upgrade search is then held until
  the next nightly config check passes.
