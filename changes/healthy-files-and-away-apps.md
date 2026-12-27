**Fixes**

- **Healthy x265 files are no longer called mis-scored** in libraries without Optimizearr's x265 ranks: Language guards
  only, Managed (anime) and Managed (4K), and for groups that a library's own ranks don't name. The missing and cutoff
  searches skipped every series that held one.
- **An app that was away for a moment no longer stops the upgrade search for a day.** The config check runs again after 10
  minutes, then less often, and once more when the Apps check finds the app back. An app that stopped answering in the
  middle of the check was called a bug in Optimizearr.
- **A config check that found no plain title to test with says so** on Status, with what to do. Before, it blamed an edit
  in Radarr or Sonarr that nobody made.
