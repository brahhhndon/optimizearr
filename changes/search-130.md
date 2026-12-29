**Upgrade search**

- **A small daily limit reaches every kind.** Each run starts with the kind searched longest ago. Before, the first kinds
  could use up the limit each day and the last ones never got a search.
- **New missing titles go first.** Of the missing titles never searched, the newest release goes first, and one place a
  day goes to the oldest.
- **Retry after release works during a long run.** A title whose digital or disc release was in the last days goes
  before the other missing titles, and new ones are looked for each hour. Its searches use the missing files' daily limit.
- **A Keep title is left alone even when its profile allows upgrades**, also with "Leave Keep titles alone" off. And a
  title whose profile was set to allow no upgrades after the run began is no longer searched for a better copy.
- **The same release isn't grabbed twice.** With a minimum rank set, or for a season pack, the search grabs nothing
  when the best release is the one your files came from, and says so. The grab history must show it for each file.
- **Dates on Skipped are right.** A title is searched 30 days after its last search at the earliest. The list and
  **Stop skipping** now name that date when it is later than the end of the rest.
- **A wrong clock no longer stops searches for long.** Searches stamped in the future count from now, so the limits are
  free again a day later.
- **"No better" is only said when it is true.** A copy that scores higher but is still x264 now says so.
- **Less work before each search.** What this tool works out itself is worked out once per library, not before each search. The
  last check of a title still reads it from Radarr or Sonarr.

**Checks and reports**

- **The audit clears old state.** It removes what this tool kept of titles that a library no longer lists: their import
  history, search rests and posters. Your skips stay, and a library that didn't answer loses nothing.

**Indexers**

- **The automatic indexer test waits with the search.** It sends nothing while you have stopped the upgrade search, or
  while the search waits for a config check that passes.
- **An indexer that Prowlarr backs off has a way out.** The page says to turn that one off in Prowlarr, so that the
  others can be tested.
