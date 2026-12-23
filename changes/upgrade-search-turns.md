**Upgrade search**

- **Every title gets a turn.** In each kind of search, titles never searched go first, then the one searched longest
  ago. Before, the same few hundred came back after 30 days while others were never reached.
- **A file you just picked is safe.** The search reads a title's files again right before it searches and leaves it
  alone when they changed since its list was made.
- **Skip, Stop skipping and Let the upgrade search replace this… work while it runs.** It takes them in before its next
  search; you no longer have to stop it first.
- **Missing episodes are searched one by one** when the season also has files the search never replaces. A season search
  could have swapped them for a pack.
- **The hourly and daily limits count every search:** retries of a just-released title, and on Sonarr 4 each episode of
  an anime season. A season that needs more than is left no longer blocks the titles behind it.
- **A download that failed counts as nothing found,** so such a title rests instead of coming straight back.
- **Less load when nothing is left to search:** the next run starts after an hour, not 15 minutes. A slow interactive
  search is sent once, not again and again.
