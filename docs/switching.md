# Switching from another tool

Every switch goes in the same order, one job at a time:

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

1. **Import** the old tool's settings on Settings → Import settings (or copy them by hand where there is no importer), stage
   them and apply them on **Changes to apply**. An import never turns a writer on, so nothing changes in your arrs yet, unless that job is on here already.
2. **Check** what Optimizearr would do, before it does anything, next to what the old tool does: the Queue page for queue
   cleaning, **Upgrade search** for searching, **Leaving Soon** for clean-up, the plan on **Changes to apply** for formats.
3. **Turn the old tool's job off.**
4. **Only then turn Optimizearr's job on**, on Settings → Schedule (or apply the plan, for formats).
5. **Remove the old container** once Status has shown a clean run with Optimizearr's job on, and you no longer want
   the old tool's history.

Never run two queue cleaners, two upgrade searches or two Leaving Soon cleaners at once. Two searches spend your
indexers' limits twice, and two cleaners remove what the other one only struck. Two format syncers on one profile
undo each other's writes (**Check for edits**, `drift`, names "another tool" when it sees that).

What each importer reads and maps is in [import.md](import.md). Keys, passwords and switches that turn a writer on
are never imported.

## Recyclarr / Configarr

1. **Import:** Settings → Import settings → Recyclarr (`recyclarr.yml` or a file from `configs/`) or Configarr
   (`config.yml`); on the command line `arrtool.py import --from recyclarr FILE`. It maps `quality_profiles`,
   `quality_sizes` and `keep_formats`; scores, naming and format groups are listed as not mapped.
2. **Check:** the import's warnings about `delete_old_custom_formats` and `reset_unmatched_scores`. Then set one library to
   Managed on Settings → Libraries and run the plan (a Read only library is never in one). Nothing changes until you apply it:
   **Whose formats** names each of your formats that goes to 0 because Optimizearr has one for the same job. None is
   renamed, rewritten or deleted.
3. **Turn off its scores** for the profiles you put in `score_profiles`: take the `assign_scores_to` of those profiles
   out of its config, and `reset_unmatched_scores`, which sets Optimizearr's scores to 0. Its formats may stay. With the
   scores left on, each sync puts back what the plan set to 0, and both count. Recyclarr 9 syncs on its own schedule, each
   midnight unless you change it, and no longer reads `CRON_SCHEDULE`. To stop it: `enabled: false` on the instance (9.1
   or newer), or `enabled: false` under `server` → `schedule` in its `settings.yml`.
4. **Turn on:** apply the plan for that one library, leave the rest Read only, and wait for the config check to pass.
5. **Keep it?** Yes, if you want it for formats Optimizearr doesn't manage (HDR, audio, streaming): press **Keep it
   scored as it is** for those on **Changes to apply** (`keep_formats`). The longer walk-through is in the
   [FAQ](FAQ.md), "I use TRaSH Guides with Recyclarr".

## Profilarr

1. **Import:** none. Profilarr keeps its profiles in its own database. Start from the shipped ladder.
2. **Check:** set one library to Managed on Settings → Libraries, then run the plan on **Changes to apply**.
3. **Turn off:** Profilarr syncing the profiles you put in `score_profiles`.
4. **Turn on:** apply the plan and wait for the config check to pass.
5. **Keep it** for the formats Optimizearr doesn't manage: press **Keep it scored as it is** for those on **Changes to apply** (`keep_formats`). To keep Profilarr for
   everything instead, use the export (`dist/profilarr/`, [install.md](install.md#only-the-formats-recyclarr-configarr-or-profilarr)).

## Huntarr, NewtArr, NeutArr

Huntarr's repository was taken down in February 2026, after a public security review reported that its settings
endpoint gave out the stored arr API keys without a login. **If you ran
Huntarr, rotate the API key of every arr it held first** (each arr's Settings → General → Security → API Key), then
save the new keys on Settings → Keys ([FAQ](FAQ.md), "Migrating from Huntarr?").

1. **Import:** Settings → Import settings → Huntarr, NewtArr or NeutArr (`radarr.json` / `sonarr.json`, or `huntarr.db` from
   Huntarr 9). Items per cycle become daily lane shares, sleep becomes `sweep.pause` (seconds between batches,
   [upgrade-search.md](upgrade-search.md#what-it-searches)), and the hourly cap, queue limit, free
   space, tags and Sonarr's season-pack upgrade mode map too. Tags it wrote into the arr, its search order and
   Lidarr, Readarr and Whisparr settings are not mapped.
2. **Check:** the **Upgrade search** page with the search still off (lanes, caps and what is waiting, from the daily
   search report), or a dry run (`sweep --preview`, [upgrade-search.md](upgrade-search.md#turning-it-on)); then read
   **Upgrade search → Caps**.
3. **Turn off:** stop the old container.
4. **Turn on:** the upgrade search on Settings → Schedule, once the plan is applied, the config check has passed and, for a Managed library, Setup's naming and x264 steps are done.
5. **Remove** the old container.

## Houndarr

1. **Import:** none (Houndarr keeps its settings, and your keys, in its own database). Copy them by hand:
   - its passes → `sweep.lanes` (missing and cutoff; its upgrade pass is closest to the `cf_score` lane)
   - its hourly cap per instance → `sweep.max_searches_per_hour` (add the instances up)
   - batch size and sleep → `sweep.batch` and `sweep.pause`; its cooldown → `sweep.recheck_days`
   - episode or season context → `sweep.cutoff_season_search`
   - its time windows → `sweep.quiet_hours` (the hours outside them)
   - its queue limit → `sweep.max_queue`; its tag excludes per pass → `sweep.lane_exclude_tags`
2. **Check:** the **Upgrade search** page or a dry run, as above.
3. **Turn off:** Houndarr's instances for the libraries Optimizearr searches.
4. **Turn on:** the upgrade search on Settings → Schedule.
5. **Keep it** if you want Lidarr, Readarr or Whisparr searched; otherwise remove the container.

## Huntarr2

1. **Import:** Settings → Import settings → Huntarr, with `huntarr2.db` from Huntarr2's `/config` folder (or its
   settings JSON). Only its settings and the instances' names and app types are read; their addresses and encrypted
   keys are not. It maps:
   - its hourly search limit → `sweep.max_searches_per_hour` (one limit for all instances, as in Huntarr2)
   - its search window → `sweep.quiet_hours` (the hours outside it)
   - batch size × cycles a day → `sweep.lanes` (half `missing`, half `cutoff`; all `cutoff` when it doesn't search
     missing items), its search interval → `sweep.pause`, and the batch size → `sweep.batch`
   - its cooldown → `sweep.recheck_days` (rounded up to whole days)

   Per-instance overrides count; its speed-up for big backlogs has no counterpart (the lanes use its base interval).
2. **Check:** the **Upgrade search** page or a dry run, as above.
3. **Turn off:** Huntarr2's instances for the libraries Optimizearr searches.
4. **Turn on:** the upgrade search on Settings → Schedule.
5. **Keep it** if you want Lidarr or Whisparr searched; otherwise remove the container.

## Rangarr

1. **Import:** Settings → Import settings → Rangarr (`config.yaml`). Batch sizes become daily lane shares, `interval`
   becomes `pause`, `active_hours` becomes `quiet_hours` (the hours outside them), and the queue size, tags,
   `retry_interval_days` and `season_packs` map too. Disabled instances and arr types other than Radarr and Sonarr
   are skipped. Check `sweep.batch` against Rangarr's items per cycle, or the search may run fewer titles an hour
   ([import.md](import.md#warnings-worth-reading)).
2. **Check:** the **Upgrade search** page or a dry run, as above.
3. **Turn off:** stop the container.
4. **Turn on:** the upgrade search on Settings → Schedule.
5. **Remove** the container.

## Upgradinatorr

1. **Import:** Settings → Import settings → Upgradinatorr (`upgradinatorr.conf`). `Count` becomes the `cf_score`
   lane's daily share and `IgnoreTag` becomes `exclude_tags`. `TagName` isn't needed: the upgrade search keeps its own
   state.
2. **Check:** the **Upgrade search** page or a dry run, as above. Upgradinatorr searches any monitored title not yet
   tagged, so you may want shares on the `cutoff` and `missing` lanes too.
3. **Turn off:** its scheduled task.
4. **Turn on:** the upgrade search on Settings → Schedule. You may remove its tag from your titles in the arr.

## Nudgarr

1. **Import:** none. Copy its settings by hand:
   - its Cutoff Unmet and Backlog caps → `sweep.lanes` (`cutoff` and `missing`); its CF Score pass → the `cf_score`
     lane
   - its cooldown → `sweep.recheck_days`
   - batch size and sleep → `sweep.batch` and `sweep.pause`
2. **Check:** the **Upgrade search** page or a dry run, as above.
3. **Turn off:** Nudgarr's searches for the libraries Optimizearr searches.
4. **Turn on:** the upgrade search on Settings → Schedule.
5. **Remove** the container.

## Cleanuparr

1. **Import:** Settings → Import settings → Cleanuparr (`cleanuparr.db` from its config folder; read with SQLite read-only,
   and the tables that hold keys are never opened). Strikes per category, stall and slow rules (several become
   `queue_clean.strike_rules`), ignored trackers and tags, the orphan purge days and the Seeker's settings map.
   Seed-time removals, clients other than qBittorrent and its internet malware lists are not mapped.
2. **Check:** the Queue page in report mode lists what queue cleaning would remove and why; **Upgrade search** shows
   what the Seeker's settings became.
3. **Turn off:** Cleanuparr's Queue Cleaner, Malware Blocker, Download Cleaner **and** Seeker. The Seeker is an
   upgrade search of its own.
4. **Turn on:** queue cleaning's removals and the upgrade search, on Settings → Schedule. Its Download Cleaner
   (seed-time and orphan removal) becomes buttons you press, never a schedule: **Remove…** on To fix's "met their
   seed goal" row (To fix → Storage ideas → *Torrent clients: torrents to tidy*), and **Quarantine…** on Storage.
5. **Remove** the container.

## Decluttarr

1. **Import:** Settings → Import settings → Decluttarr (`config.yaml`, the V2 layout). Each `remove_*` job becomes its queue
   cleaning category (stalled, slow, failed import, stuck metadata, missing files, orphan, unmonitored, low
   availability), with strikes, stall days, slow speed, the protected tag and ignored clients. Message patterns,
   `remove_done_seeding` (a page button here) and `timer` are not mapped.
2. **Check:** the Queue page in report mode.
3. **Turn off:** Decluttarr, and its search jobs (`search_missing`, `search_unmet_cutoff`) if you used them.
4. **Turn on:** queue cleaning's removals on Settings → Schedule (and the upgrade search, if Decluttarr searched).
   Decluttarr's `detect_deletions` unmonitors what you deleted; detect-deletions here only sends the arr a Refresh so
   it notices the file is gone. Unmonitor the title yourself (or tick it for Leaving Soon) if you don't want it
   grabbed again.
5. **Remove** the container.

## Swaparr

1. **Import:** none (Swaparr is set with environment variables only). Copy them by hand:
   - `MAX_STRIKES` → `queue_clean.strikes`
   - `MAX_DOWNLOAD_TIME` → `queue_clean.slow_max_hours` (or `queue_clean.slow_days` for a rule on the ETA)
   - `IGNORE_ABOVE_SIZE` → `queue_clean.ignore_above_gb`
   - `REMOVE_FROM_CLIENT=false` → Settings → Rules → Queue cleaning rules → **Keep files in the client…** on *Removing torrents from
     the client* (`queue_clean.remove_from_client`, on by default; turning it back on is a red confirm)
   - `DRY_RUN` → nothing to set: queue cleaning only reports until you turn its removals on.

   Make sure `queue_clean.categories` has `stalled` and `slow` on. A slow torrent it removes is then blocklisted and searched
   again (`queue_clean.slow_blocklist`, on by default).
2. **Check:** the Queue page in report mode.
3. **Turn off:** every Swaparr container (there is one per arr).
4. **Turn on:** queue cleaning's removals on Settings → Schedule.
5. **Remove** the containers.

## qBitrr

1. **Import:** none. Copy by hand what overlaps:
   - its stalled and failed-download rules → `queue_clean` (strikes, `min_hours`, `categories`)
   - its free-space pause → `space-pause` (`qbit_writes.space_pause`: `pause_below_gb`, `resume_above_gb`)
   - its missing and upgrade searches → `sweep.lanes`
   - its per-tracker seeding limits stay in qBittorrent (or in qBitrr): Optimizearr never lowers a seed goal.
2. **Check:** the Queue page in report mode and the **Upgrade search** page.
3. **Turn off:** qBitrr's queue handling and searches for the libraries Optimizearr cleans and searches.
4. **Turn on:** queue cleaning's removals and the upgrade search on Settings → Schedule.
5. **Keep it** for seeding limits, Lidarr or Readarr; otherwise remove the container.

## qbit_manage

1. **Import:** Settings → Import settings → qbit_manage (`config.yml`). The unregistered grace, tracker-error and noHL tags,
   `nohardlinks` categories, `cat_change` rules and recycle-bin days map. Share limits are not mapped: Optimizearr
   never lowers a seed goal. Category paths, ignore lists and `.torrent` saving aren't either.
2. **Check:** the qBittorrent rows on To fix and the reports of `qbit-tag`, `qbit-signals` and `qbit-category`,
   which only report until you turn their writes on.
3. **Turn off:** qbit_manage's `rem_unregistered`, `tag_nohardlinks`, `cat_change` and tagging commands.
4. **Turn on:** qBittorrent's buttons (Settings → Integrations → qBittorrent → **Turn qBittorrent buttons on…**,
   `qbit_writes.enabled`), then each job's writes on Settings → Schedule. Unregistered torrents and torrents that met
   their seed goal are rows on To fix → Storage ideas (*Torrent clients: torrents to tidy*) with **Remove…** and
   **Remove with files…** buttons, never a schedule.
   If you need them unattended, keep qbit_manage's `rem_unregistered` and share limits, and turn off only the commands
   Optimizearr now does.
5. **Keep it** for share limits and orphan clean-up only, and never let both remove torrents.

## Maintainerr

1. **Import:** Settings → Import settings → Maintainerr, one rule group's **Export** (YAML) at a time; give the library's
   media-server section. Last viewed, never played and added, arr tags, the watchlist, the arr's ratings, genres,
   Plex labels, resolution, codec, playlists and collections map.
2. **Check:** the import's warnings, and the **Leaving Soon** page (it lists who would enter and why, with `enabled`
   still false), next to Maintainerr's collection.
   A rule group that uses OR is mapped as if each rule stood alone. A rule inside an AND group that couldn't be mapped
   leaves the **whole group** out, listed under COULDN'T MAP: the rest of the group alone would pick **more** titles than
   Maintainerr did. Add a matching property by hand if you want the group.
3. **Turn off:** the rule group's action (delete or unmonitor) in Maintainerr.
4. **Turn on:** Leaving Soon (`leaving_soon.enabled` and its job on Settings → Schedule). Deleting stays a separate
   button, off until you turn it on.
5. **Remove** Maintainerr's collection so the media server doesn't show two, then the container.

## Janitorr

1. **Import:** Settings → Import settings → Janitorr (`application.yml`); give each library's media-server section.
   - Mapped: grace days, exclusion tags (`keep_tags`), tag-based deletion (`tag_schedules`), `max-episodes`
     (`keep_latest_episodes`), `whole-tv-show` (`per_season`), the favorites allowlist and the collection name.
   - Not mapped: the expiry tables and the tag schedules gated on free disk space. Janitorr acts only below a
     free-space step; Leaving Soon's `disk_tiers` can't express that, so mapping them would pick more titles than
     Janitorr does. Set day rules by hand if you want them.
2. **Check:** the **Leaving Soon** page (who would enter and why) before you turn it on.
3. **Turn off:** set Janitorr to `dry-run: true`, and remove its leaving-soon symlink folder and collection.
4. **Turn on:** Leaving Soon, as above.
5. **Remove** the container.

## Checkrr

1. **Import:** none; there is nothing to carry over. Point `storage.path_map` at the same folders.
2. **Check:** Run now on the `integrity-scan` job and read To fix.
3. **Turn off:** Checkrr's automatic delete right away: set `sonarr.process` and `radarr.process` to `false`.
4. **Turn on:** the integrity-scan job on Settings → Schedule. A broken file then waits on To fix for you to press
   **Replace file…**.
5. **Keep it** only for Lidarr; otherwise remove it.
