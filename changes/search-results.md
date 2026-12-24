**Upgrade search**

- **Missing episodes of a held season get their turn.** A season the search's guards hold (hand-picked files, say) used
  to hide its missing episodes too. They are now searched by episode, two a day, under the same caps and skips. The held
  files are still left alone.
- **Each search's result is written down.** Nothing, coming, better, another file, lost or unknown, in
  `state/search-results.jsonl`. No page shows it yet. It costs one small read per search on Radarr/Sonarr and asks no
  indexer.
