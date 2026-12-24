**Updates and restarts**

- **An update is said as an update.** When only the new version changed something, Status, To fix and the alert say so in
  amber, with the version and the first step. A change made by hand in an app stays red.
- **This update can still show a failed config check once**: 1.1.5 kept no record of what it last applied. Run plan, then
  Apply.
- **Check for edits no longer blames another tool** for an update's own changes. Edits it finds while an update waits for
  Apply are said in red.
- **Queue and Strikes say why removals are paused**, and promise no removal time while they are.
- **A stop is no longer lost or read as a failure**: not while the container starts, during a plan, or during the config
  check after Apply.
- **Turning the config check off no longer leaves the upgrade search paused.**
