**Notifications**

- **One message when Radarr or Sonarr stops answering, one when it is back.** Each job that failed on it sent its own. The
  message names the library and what failed. Mute or move it as `app not answering`.
- **A short restart sends almost nothing.** The config check looks again after 10 minutes. Only a job that changes something
  and missed its turn is named.
- **Most checks that failed meanwhile run again by themselves** once the app answers. A job that changes something, and the
  file integrity scan, wait for their own time.

**Pages and guides**

- **Last night says why a job failed**, also when a later run worked.
- **Trends and the weekly report no longer count old numbers.** A library the audit can't read any more says when it was last
  read, and is left out of the totals. Status and the dashboard summary do the same.
- **The line at the foot of every page names the jobs that change things on their own.** It said that changes happen only when
  you press a button, which isn't so once you turn one on.
