# Optimizearr compared

Read from each project's public README (Notifiarr: its wiki; Cleanuparr's malware lists and dry run: its docs; momentarr: its Unraid Community
Apps listing) on
2026-12-11. Recyclarr, Configarr, Cleanuparr and Rangarr, Profilarr's drift check and Maintainerr's login were read again on
2026-12-27. **Y** yes, **P** partly (see the note under the table), **-** no, **?** the README doesn't say. Projects
change fast; if a row is wrong, open an issue with the link. Where each tool is better than Optimizearr is [at
the end](#where-another-tool-is-the-better-fit); [switching.md](switching.md) walks through moving
from each one.

There is one table per job, each with only the tools that do that job, and a last table for the things every tool
has or lacks (web UI, logins, notifications).

**Apps each tool writes to.** Optimizearr: Radarr and Sonarr; once you turn them on, qBittorrent, Transmission,
Deluge and rTorrent, and Plex, Jellyfin and Emby (dates added, the Leaving Soon collection). Recyclarr, Profilarr, Notifiarr: Radarr and Sonarr.
Configarr: Radarr and Sonarr, plus Whisparr, Readarr, Chaptarr, Lidarr and Seerr (experimental). Houndarr: Radarr, Sonarr, Lidarr, Readarr, Whisparr. Huntarr2:
Radarr, Sonarr, Lidarr, Whisparr (NewtArr adds Readarr). Cleanuparr: 8 arrs. Decluttarr: 6 arrs. qbit_manage:
qBittorrent. Maintainerr: Radarr, Sonarr, Sportarr, Seerr, Ombi, and the download client as a rule action. Janitorr: Radarr, Sonarr. Checkrr: Radarr, Sonarr,
Lidarr. Swaparr: Radarr and Sonarr, plus Lidarr, Readarr and Whisparr (experimental). Rangarr: Radarr, Sonarr, Lidarr,
Readarr, Whisparr. Upgradinatorr: Radarr, Sonarr. Nudgarr: Radarr, Sonarr. qBitrr: qBittorrent and
Radarr, Sonarr, Lidarr, Readarr. Byparr / FlareSolverr: a proxy for Prowlarr. momentarr: a cookie cache for
Prowlarr.

## Only here

Not in any tool on this page, by their public docs on 2026-12-11. If one does it now,
[open an issue](https://github.com/brahhhndon/optimizearr/issues).

**Before you apply**

1. **The space you'll save.** From your own files, **Estimate** on **Changes to apply** works out the GB the
   x264 → x265 search could free.
2. **What if.** Rescores every file you own with one release group moved, before you stage the move.
3. **The files your arr would throw away.** `audit` finds good encodes whose *names* score below their release; the
   **Naming fix** renames one pilot title, waits for you to check it in Plex, then the rest.
4. **Format changes you can check and take back.** `apply` refuses a plan if anything changed since you read it;
   `verify` has the arr's own parser score real release names; **Undo an apply** restores the backup taken just
   before.

**While it runs**

5. **An upgrade search that waits for your server.** It holds off for the Unraid mover, a parity check, the cache
   pool, free space, indexer limits and a stuck SABnzbd or NZBGet.
6. **Jobs that know about each other.** While **Check for edits** finds hand edits to your formats, queue cleaning
   removes no "not an upgrade" download.
7. **Upgrades kept out of Recently Added.** On Plex, Jellyfin and Emby, with Undo.
8. **Leaving Soon that won't delete what someone just started.** Right before each delete, every title is checked
   again: still past its grace period, not played since it entered, not marked Keep.

**Afterwards**

9. **Every upgrade checked.** Each import is paired with the file it replaced on **Upgrades**: space saved, files
   that grew, copies that scored lower, and loops.
10. **It grades its own work.** Each arr's newest backup opened and checked, each import list's payoff counted, good
    releases blocked only for being stalled or slow listed, and **Removals you might regret** on Queue for queue removals
    where the title later came in worse.
11. **A journal of every write, written before it is sent.** On the **Activity log**, with Undo where one exists.

## Formats and profiles

| Capability | Optimizearr | Recyclarr | Profilarr | Configarr | Notifiarr |
|---|---|---|---|---|---|
| Custom formats and scores | Y (own ladder) | Y | Y | Y | Y (Patron) |
| TRaSH formats as written (HDR, audio, any resolution) | P (1) | Y | Y | Y | Y |
| Quality profiles and sizes | Y | Y | Y | Y | Y |
| Change proved by the arr's parser after sync | Y | - | P (2) | ? | ? |
| Drift check for edits made in the arr | Y | ? | Y (reports only) | ? | ? |
| Naming fix / bulk rename with preview | Y (pilot first) | P (3) | Y | ? | - |
| Imports another tool's settings | Y (12 importers, 13 tools) | - | - | P (4) | - |

(1) One 1080p ladder of its own. TRaSH's 4K and HDR formats come as the opt-in `uhd` pack; TRaSH's other formats
(HDR, audio, streaming, language) and its quality-profile templates can be staged per library from **Templates**.
TRaSH's guide isn't synced as written. (2) A C# parser test and scoring simulation before a sync. (3) Sets the naming
format; doesn't rename files. (4) Reads Recyclarr templates.

## Upgrade search

| Capability | Optimizearr | Houndarr | Huntarr2 / NewtArr | Cleanuparr (Seeker) | Decluttarr | Profilarr | Nudgarr | Rangarr | Upgradinatorr | qBitrr |
|---|---|---|---|---|---|---|---|---|---|---|
| Missing and cutoff unmet | Y | Y | Y | Y | Y | Y | Y | Y | P (upgrades) | Y |
| By score past the cutoff | Y (x264 → x265 lane) | Y | - | Y | - | ? | Y (CF score pass) | Y | ? | ? |
| Hourly search cap | Y | Y | Y | ? | P | P (cooldowns) | Y | ? | P (N a run) | ? |
| Waits for the queue | Y | Y | ? | Y (active download limit) | ? | ? | P (skips queued titles) | Y (`max_queue_size`, off by default) | ? | ? |
| Waits for disk, indexer limits, mover, parity | Y (mover, parity: Unraid) | - | - | - | - | - | - | - | - | P (free space) |

## Queue and torrents

| Capability | Optimizearr | Cleanuparr | Decluttarr | qbit_manage | Swaparr | qBitrr |
|---|---|---|---|---|---|---|
| Queue clean: stalled, slow, failed import, strikes | Y | Y | Y | - | P (stalled and slow, strikes) | Y (stalled and failed) |
| Malware blocking | Y (list ships in the image) | Y (list from the internet) | P (risky extensions) | - | - | ? |
| Cross-seeds kept on removal | Y | Y | ? | Y | - | ? |
| Torrent clients it writes to | qBittorrent, Transmission, Deluge, rTorrent (as far as each API goes: no tags in Deluge or rTorrent, no categories in Transmission) | qBittorrent, Transmission, Deluge, µTorrent, rTorrent, aMule (and SABnzbd, for Usenet) | qBittorrent | qBittorrent | - (through the arr) | qBittorrent |
| Tracker and not-hardlinked tags | Y (qBittorrent, Transmission) | - | - | Y | - | ? |
| Remove torrents at ratio / seed time on a schedule | - (a button) | Y | Y | Y | - | Y |
| Orphaned files | P (5) | Y | - | Y | - | ? |
| Dry run before writing | Y (report mode by default) | Y (a switch) | Y (`test_run`) | ? | Y (`DRY_RUN`) | ? |

(5) Lists video files no arr knows and moves them to a quarantine you can undo; never deletes them on a schedule.

## Library clean-up and files

| Capability | Optimizearr | Maintainerr | Janitorr | Checkrr |
|---|---|---|---|---|
| Leaving Soon collection with grace period | Y (Plex, Jellyfin, Emby) | Y (Plex, Jellyfin, Emby) | Y (Jellyfin, Emby) | - |
| Rule builder (AND/OR, many sources) | P (fixed rules) | Y | P | - |
| Deletes library files on a schedule | - (by design) | Y | Y | Y |
| Poster overlays | - | Y | - | - |
| File integrity scan | Y (ffprobe) | - | - | Y (+hash cache) |
| Restores date added after an upgrade | Y (Plex, Jellyfin, Emby) | - | - | - |
| Dry run before writing | Y (every writer) | ? | Y (on by default) | Y |
| Imports another tool's settings | Y (12 importers, 13 tools) | P (6) | - | - |

(6) Imports its own rule exports.

## Cloudflare

| Capability | Optimizearr | Byparr / FlareSolverr | momentarr |
|---|---|---|---|
| Solves Cloudflare | - (needs a solver) | Y | - (needs a solver) |
| Caches solved Cloudflare cookies | Y | P (7) | Y |
| One solve per site at a time | Y | ? | Y |
| Backs off a failing site | Y | ? | ? |
| The upgrade search waits on it | Y | - | - |

(7) FlareSolverr keeps cookies in a session you create; Byparr's README describes no cookie reuse.

## Platform

| Capability | Optimizearr | Recyclarr | Profilarr | Configarr | Notifiarr | Houndarr | Huntarr2 / NewtArr | Cleanuparr | Decluttarr | qbit_manage | Maintainerr | Janitorr | Checkrr |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Web UI | Y (works without JavaScript) | Y | Y | - | Y (hosted) | Y | Y | Y | - | ? | Y | - | Y |
| Viewer login | Y | ? | ? | - | ? | - | - | ? | - | - | - (no login of its own) | - | - |
| Single sign-on | P ([forward auth](status-page.md#single-sign-on-behind-authentik-or-authelia-forwardauth)) | Y (OIDC) | Y (OIDC) | - | ? | - | - | Y (OIDC) | - | - | - | - | - |
| Notifications | Y (8) | Y (Apprise) | Y | ? | Y (Discord) | ? | ? | Y | ? | Y (Notifiarr, Apprise) | Y | ? | ? |
| Prometheus metrics | Y | Y | - | - | - | - | - | ? | - | - | P (health) | - | P (InfluxDB) |
| Journal of every write | Y (each one before it is sent, Undo where one exists) | P (sync history) | - | - | - | - | - | - | - | - | - | - | - |
| Server hardware monitoring | - | - | - | - | Y | - | - | - | - | - | - | - | - |

(8) ntfy, Apprise, Discord, Gotify, Pushover, Telegram, Slack, webhook. Searches, renames and removals have no Undo
([safety.md](safety.md)).

**Where Optimizearr wins:** jobs that know about each other (the search waits for the queue, disk, indexer limits and,
on Unraid, the mover and parity; the queue cleaner keeps what a cross-seed needs, and removes no "not an upgrade"
download while **Check for edits** finds your formats differ from the config), changes checked by the arr's own
parser, a journal with Undo, one import door, and a cookie cache built in that the upgrade search waits on.
**Where it ties:** queue cleaning and Leaving Soon, on Radarr and Sonarr with qBittorrent, Transmission, Deluge or
rTorrent.
**Where it loses:** other arrs, µTorrent and aMule, TRaSH's full format set as written for any resolution,
library-file deletes and ratio/seed-time torrent removals that run on their own, poster overlays, native OIDC. Most of
those are on purpose: see the [FAQ](FAQ.md#what-doesnt-it-do-on-purpose).

## Where another tool is the better fit

Read from each project's README on 2026-12-11.

| Tool | Where it's better than Optimizearr |
|---|---|
| **Houndarr** | A web UI only for searching, for more arr types (Lidarr, Readarr, Whisparr), with time windows per instance, a random or chronological order, and keys encrypted at rest. |
| **Huntarr** | Gone (see [Migrating from Huntarr?](FAQ.md#migrating-from-huntarr)). |
| **NewtArr**, **NeutArr** | Lidarr, Readarr and Whisparr too. |
| **Huntarr2** | Sonarr, Radarr, Lidarr and Whisparr, with pacing that speeds up for big backlogs, search windows and an hourly cap. |
| **Rangarr** | Small and quiet: one YAML file, no UI, for Radarr, Sonarr, Lidarr, Readarr and Whisparr, staggered across instances, with a season-pack ratio and a dry run. |
| **Upgradinatorr** | A small script that searches N titles a run and tags them, with nothing else to run. |
| **Nudgarr** | A web UI only for searching, with auto-exclusion of titles that never import and Apprise alerts. |
| **Cleanuparr** | More download clients (µTorrent, aMule, and SABnzbd as a client it cleans) and arr types, a download cleaner that removes torrents by seed time on a schedule, orphaned-file moves, and malware lists refreshed from the internet. |
| **Decluttarr** | More arr types (Lidarr, Readarr, Whisparr) and message patterns of your own. |
| **Swaparr** | Tiny: one container per arr, set with a few environment variables. |
| **qBitrr** | One process for qBittorrent and the arrs: per-tracker seeding limits, Lidarr and Readarr, its own web UI. |
| **qbit_manage** | Share-limit groups (lowering limits and removing at them), categories from save paths, orphaned-file and recycle-bin clean-up on a schedule, Notifiarr and Apprise. |
| **Recyclarr**, **Configarr** | TRaSH Guides as written: every format group, any resolution, TRaSH's naming and ready templates. Recyclarr has a web UI with a sync preview; Configarr adds Lidarr, Readarr, Whisparr, Chaptarr and Seerr (experimental). |
| **Profilarr** | A web UI for profiles and formats from Dictionarry, TRaSH or your own database, any resolution, with upgrade searches, bulk renames, a scoring simulation and OIDC sign-in. |
| **Maintainerr** | A rule builder with AND/OR groups over many apps, poster overlays, community rules, more actions, and deletes it runs for you. |
| **Janitorr** | Symlinked "leaving soon" folders for Jellyfin and Emby, scheduled deletes by age and a free-space ladder, and watch dates from Jellystat or Streamystats. |
| **Checkrr** | Magic-number and MIME checks besides ffprobe, a hash cache for fast repeat scans, Lidarr, and it deletes and re-requests a bad file by itself. |
| **Notifiarr** | Server and service monitoring, dozens of integrations, and TRaSH format sync (Patron only). |
| **Byparr**, **FlareSolverr** | They solve the Cloudflare challenge; Optimizearr only caches the cookies (port 8191, [cloudflare.md](cloudflare.md)). |
