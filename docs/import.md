# Import settings from another tool

Moving from another tool? Optimizearr can read its settings file and show the matching Optimizearr settings. Nothing
changes until you stage them and Apply them on **Changes to apply**, like any other config change.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

- **On the page:** Settings → **Import settings**. Pick the tool, pick its file, press **Read the file**. The page shows
  what each part maps to, with a tick box per part, then **Stage these**. **Changes to apply** then lists one "Import from …"
  change; plan → Apply writes it into `instances.json` (the previous file is kept in `state/config-backups/`), or
  Discard drops it. Back on Import settings, a staged proposal says so and links **Staged on Changes →** in place of a
  second Stage these. The Tool menu starts blank (the last tool read is not the next file's tool). Each part lists its
  settings in plain words with the value and any note together ("Slow min kbps: 100 KB/s") and the other tool's own
  key small after it; a line that repeats shows once with "(× 14)", a long list ends "and N more", and the Upgrade
  search part says the search itself stays off. If a new file is refused, the old result is folded under the error.
  **Which libraries** names the media-server fields "Plex/Jellyfin movies library" and "TV library": only a
  Maintainerr or Janitorr file needs them.
- **On the command line:** `python3 arrtool.py import --from TOOL FILE` (add `--json` for the raw result). It only
  reads and prints; it never writes the config. `FILE` may be `-` for stdin.

Options for both: `--radarr-library NAME` / `--sonarr-library NAME` choose the library the settings go to (left
out, the import picks your only library of that app, or the one marked `primary`); `--movies-section NAME` /
`--tv-section NAME` give the media-server library names a Leaving Soon import needs, when your config doesn't
have them yet.

## What it adds to, and what it replaces

- **Added to yours:** the lists of what to leave alone. Leaving Soon's `keep_tags`, `genres_not_in` and `labels_not_in`;
  queue cleaning's `ignore` lists (tags, trackers, categories) and `ignore_clients`; the upgrade search's
  `exclude_tags`; `nohl_exclude_tags`; and `favorites_users`, since a favorite keeps a title. A name you have already
  isn't added twice, in capitals or not. Without `keep_tags` of your own, the default `keep` still counts; an empty list
  (you turned it off) gets only the imported tags.
- **Replaces yours:** everything else, also the lists that say what to pick (`include_tags`, `genres_in`, `labels_in`,
  `strike_rules`, `nohl_categories`, category moves). Added to, they would pick more than either tool did. With
  `skip_favorites` on and no `favorites_users`, everybody's favorites count now; an imported list takes the place of that.
- Import settings, **Changes to apply** and Apply's confirm say it for each setting that has a value now: "Added to yours,
  together: keep, mine" or "Replaces yours: 30". Where the setting names people, it says how many, not who; for anyone but the
  owner's own login, Changes says how many of every list.
- Several files (one Maintainerr rule group after another) can be staged only one per tool: Apply the first before the next.
  The leave-alone lists add up; the other settings are the last file's.

## What is never imported

- **Keys, passwords, user names, tokens and addresses.** Fields with those names, `!secret` / `!env_var` values and
  any `scheme://` value are dropped while the file is read: they are not kept in memory, printed, logged or stored.
  The result lists their names under "Dropped". Add your arrs on Settings → Libraries, download clients and
  media servers on Settings → Integrations, and their keys on Settings → Keys, as usual.
- **Switches that turn a writer on.** `enabled`, `apply`, deletes, `protected_libraries`, `allow_protected`,
  `cleanup_enabled`, `add_import_exclusion`, `repair_quality`, the mover pause and the like are never proposed,
  even when the other tool had them on. You turn each on yourself, behind its own confirm page.
- **Protected libraries.** Nothing is staged for a library in `mode: "protect"`.
- **The file itself.** The upload is parsed in memory (1 MiB, 8 MiB for a database) and dropped; only the proposal
  is kept, in `state/import-proposal.json`, until the next import.

## The tools

| Tool | File | Maps to |
|---|---|---|
| **Recyclarr** | `recyclarr.yml` (or a file from `configs/`) | Per library: `quality_profiles` (qualities, cutoff, upgrades allowed), `quality_sizes` from `quality_definition` (TRaSH presets) and `keep_formats` for TRaSH formats you sync that this tool would otherwise clean up. Scores, naming and format groups stay this tool's and are listed as not mapped. Two instances for one library: the one with the library's name is taken, else none, and the page says so (import a copy of the file with only the one you want). |
| **Configarr** | `config.yml` | As Recyclarr, without the instances and apps that are off (`enabled: false`, `sonarrEnabled: false`); `customFormatDefinitions` and Lidarr/Readarr/Whisparr sections are listed as not mapped. |
| **Huntarr** 6.x, **NewtArr**, **NeutArr** | `radarr.json` / `sonarr.json` (`huntarr.db` for Huntarr 9) | `sweep`: items per cycle → `lanes` (per day), sleep → `pause`, queue limit → `max_queue`, free space → `root_free_margin_gb`, tags → `exclude_tags`, hourly cap → `max_searches_per_hour`, Sonarr's season-pack upgrade mode → `cutoff_season_search`. |
| **Huntarr2** (pick Huntarr) | `huntarr2.db` (its `/config` folder), or its settings JSON | `sweep`: `batch_size` × cycles a day → `lanes` (half missing, half cutoff; all cutoff when `search_missing` is off), `search_interval` → `pause`, `search_limit` → `max_searches_per_hour` (one limit for all instances, as there), `cooldown_period` → `recheck_days` (rounded up), the search window → `quiet_hours` (the hours outside it). Per-instance overrides count; instances that are off, and Lidarr and Whisparr, are listed as not mapped. Only the settings and the instances' names and app types are read, never their addresses or keys. |
| **Rangarr** | `config.yaml` | `sweep`: batches → `lanes`, `interval` → `pause`, `active_hours` → `quiet_hours` (the hours outside it), `retry_interval_days` → `recheck_days`, queue size, tags, `season_packs` → `cutoff_season_search`. |
| **Upgradinatorr** | `upgradinatorr.conf` | `Count` → the `cf_score` lane (custom-format upgrades), tags → `exclude_tags`. `SeriesStatus` has no counterpart and is listed as not mapped. |
| **Decluttarr** | `config.yaml` | `queue_clean`: one category per job, strikes, slow speed, stall days, low availability, protected tag → `ignore.tags` (`Keep`, Decluttarr's own default, when the file names none), ignored clients → `ignore_clients`; `search_unmet_cutoff`'s days between searches (its own or `job_defaults`') → `sweep.recheck_days`; obsolete tag → `qbit_writes.obsolete_tag`. |
| **Cleanuparr** | `cleanuparr.db` (in its config folder) | `queue_clean` strikes per category, stall and slow rules (per privacy type, or several → `strike_rules`), ignored downloads (trackers, tags), orphan purge → `quarantine.expire_days`, the Seeker → `sweep` (quiet hours, grace, queue, tags). Read with SQLite read-only; only settings tables are opened, never the ones that hold keys. |
| **qbit_manage** | `config.yml` | Unregistered grace → `qbit_writes.unregistered_wait_hours`, tracker error and noHL tags and `nohardlinks` categories → `qbit_writes.signals`, `cat_change` → `qbit_writes.category_moves.rules`, recycle bin days → `quarantine.expire_days`. Share limits are listed as not mapped: this tool never lowers a seed goal. |
| **Maintainerr** | A rule group's **Export** (YAML) | `leaving_soon.libraries.*`: last viewed → `watched_more_than_days`, never played + added → `never_played_added_more_than_days`, tags → `keep_tags`, watchlist → `skip_watchlisted`, the arr's ratings and Plex's IMDb or TMDb rating (Radarr) → `rating_below` / `rating_above` with `rating_source` (the arr's copy of the rating is read), genres, Plex labels, resolution, codec, playlists and collections → the fixed properties. Rules this tool has no match for are listed. |
| **Janitorr** | `application.yml` | `leaving_soon`: grace days, exclusion tags → `keep_tags`, `whole-tv-show` → `per_season`, `tag-based-deletion` → `tag_schedules`, `episode-deletion.max-episodes` → `keep_latest_episodes`, the favorites allowlist → `favorites_users`, the collection name. The expiry tables are listed as not mapped: Janitorr acts only below a free-space step, and Leaving Soon's `disk_tiers` only shorten day rules that apply at any free space (set the days by hand if you want them); so are tag schedules with a `minimum-free-disk-percent` below 100. |

## Warnings worth reading

- **A database (Cleanuparr, Huntarr):** stop that app before you copy its file. While it runs, its newest changes wait in a
  second file (`-wal`) that isn't read; the import warns you.
- **Recyclarr `reset_unmatched_scores`** and **`delete_old_custom_formats`**: this tool owns scores on the profiles
  it manages and keeps formats you list in `keep_formats`; turn the other tool's scores off for those
  profiles (its formats may stay).
- **Maintainerr rule groups that use OR**: the import maps the rules as if each were its own condition. Read the
  Leaving Soon proposal before you stage it.
- **Cleanuparr deleting private torrents**: queue cleaning removes a torrent with its files only when nothing else
  uses them; a cross-seeded or hardlinked torrent stays in the client and only the arr's queue record goes. Strike
  rules per private or public tracker (`queue_clean.strike_rules`) come over from Cleanuparr's per-privacy rules.
- **A Maintainerr rule inside an AND group that couldn't be mapped**: the rest of that group alone would pick more
  titles, so the import leaves the whole group out and lists it under COULDN'T MAP. Add a matching property by
  hand if you want the group.
- **A long interval (Rangarr, or a Huntarr with a long sleep)**: the upgrade search runs `sweep.batch` titles (5 by
  default) every `sweep.pause` seconds, and the lanes only cap the day. When the old tool searched more items per
  cycle than `sweep.batch`, and the proposal leaves `sweep.batch` at 5, the search runs fewer titles an hour than it
  did: Rangarr's 20 missing + 10 upgrades every hour would become 5 an hour. Set `sweep.batch` to their items per
  cycle (or shorten `sweep.pause`) by hand. Rangarr's `active_hours` also isn't taken into the daily lane shares,
  which are counted over 24 hours.
- **Cleanuparr's Seeker, Decluttarr's search jobs**: these are upgrade searches. The Seeker's settings map onto the
  upgrade search; Decluttarr's `search_missing` and `search_unmet_cutoff` jobs are
  listed, not mapped (only `search_unmet_cutoff`'s days between searches become `sweep.recheck_days`). Turn the old ones
  off before you turn ours on.

After you Apply, nothing imported writes yet: an import never turns a writer on, so while queue cleaning's removals are off it
only reports, and an upgrade search or Leaving Soon that is off stays off. One that is on already uses the imported settings at
its next run: the import and Changes say so for queue cleaning and the upgrade search. Compare what they would do (the Queue page, a dry run of the upgrade
search, the Leaving Soon list) with what the old tool did for a day or two. Then turn the old tool's job off,
and only after that turn on Optimizearr's writes on Settings → Schedule. Run one queue cleaner, one upgrade search
and one Leaving Soon cleaner, never two at once. Remove the old container once Status has shown a clean run with the
writes on. [switching.md](switching.md) has these steps for each tool, including the ones with no importer
(Houndarr, Nudgarr, Swaparr, qBitrr, Profilarr and Checkrr).
