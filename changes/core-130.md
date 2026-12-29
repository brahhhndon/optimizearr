**Jobs and alerts**

- **A check on a cron line that missed its time runs once after the start.** It used to wait for its next time. Jobs that are never caught up, such as the backup, still wait.
- **The weekly report on Monday is about the week that ended.** It counts that week's own upgrades, not 30 days, and past weeks keep what needed you and what the jobs did.
- **Daily news is a push every day.** When a check ended a little earlier than the day before, it went to the digest instead.
- **One push for a setting changed in Radarr or Sonarr,** not two about the same change.
- **The low space alert no longer comes and goes.** It ends only when the forecast is clearly over your limit.
- **Wrong passwords leave a line in the service log,** with how many and from which address.
- **A whole season's import webhooks are taken.** Up to 200 in one minute, it was 30.

**Status, Activity and Find**

- **The notice after an update says what acts differently.** Up to three lines, each with a link. About keeps them.
- **All entries lists runs that failed by day,** with the reason, for as long as Tasks shows their dot.
- **Find knows more.** Titles without a file from Wanted lists you opened, titles from the storage report, and a title's pasted Radarr, Sonarr, TMDb or TVDb address.
- **A title page that is refused because another one is loading tries again by itself.**
- **Someone who can only look no longer uses up a message meant for the owner,** and can't start an undo's dry run.
- **A staged change that was cut off halfway no longer blocks Apply,** and no command puts an old file back.
- **A damaged list of muted alerts is kept** beside a new one, and Status says so.

**Dashboards**

- **Unknown is empty, not 0.** In `/api/summary`, `misscored`, `cutoff_unmet`, `queue_needs_you`, `upgrades_7d` and `to_fix` are null until their check has run, and `/metrics` leaves them out. New: `queue_at`, `upgrades_at` and `audit_at`.
- **One sentence for a voice or a tile.** `/api/summary` has `say`, and the dashboards guide has a recipe for an iPhone shortcut.

**Container**

- **It says when no folder is mounted at /config.** Setup and the log warn before an update can lose the settings and Undo backups.
- **A /config it can't write is explained.** The log says who the program runs as, who owns the folder and what to set.
- **The Cloudflare cache's port has limits.** 256 connections at once, 128 from one address, 20 seconds to send a request. How long a solve takes doesn't count.
- **A clock set back an hour runs no job twice.**
