**Upgrades and the upgrade search**

- **Two episodes count as two searches.** Sonarr searches each episode on its own, so the hourly and daily limits now
  count them that way. A search that goes by episode uses up the limit sooner than before.
- **A season that costs several searches gets its turn.** It goes first in the next batch, and after an hour the others
  wait until the limits have room for it. One that costs more than a whole limit is named on Upgrade search with why.
