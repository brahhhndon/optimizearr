# Optimizearr compared

Read from each project's public README (Notifiarr: its wiki; Cleanuparr's malware lists and dry run: its docs; momentarr: its Unraid Community
Apps listing) on
2026-12-11. **Y** yes, **P** partly (see the note under the table), **-** no, **?** the README doesn't say. Projects
change fast; if a row is wrong, open an issue with the link. Where each tool is better than Optimizearr is in the
[FAQ](FAQ.md#how-does-it-compare-with-the-tools-it-replaces); [switching.md](switching.md) walks through moving
from each one.

There is one table per job, each with only the tools that do that job, and a last table for the things every tool
has or lacks (web UI, logins, notifications).

**Apps each tool writes to.** Optimizearr: Radarr and Sonarr; once you turn them on, qBittorrent, Transmission,
Deluge and rTorrent, and Plex, Jellyfin and Emby (dates added, the Leaving Soon collection). Recyclarr, Profilarr, Notifiarr: Radarr and Sonarr.
Configarr: Radarr and Sonarr, plus four experimental. Houndarr: Radarr, Sonarr, Lidarr, Readarr, Whisparr. Huntarr2:
Radarr, Sonarr, Lidarr, Whisparr (NewtArr adds Readarr). Cleanuparr: 8 arrs. Decluttarr: 6 arrs. qbit_manage:
qBittorrent. Maintainerr: Radarr, Sonarr, Sportarr, Seerr, Ombi, and the download client as a rule action. Janitorr: Radarr, Sonarr. Checkrr: Radarr, Sonarr,
Lidarr. Swaparr: Radarr and Sonarr, plus Lidarr, Readarr and Whisparr (experimental). Rangarr: Radarr, Sonarr, Lidarr,
Readarr, Whisparr. Upgradinatorr: Radarr, Sonarr. Nudgarr: Radarr, Sonarr. qBitrr: qBittorrent and
Radarr, Sonarr, Lidarr, Readarr. Byparr / FlareSolverr: a proxy for Prowlarr. momentarr: a cookie cache for
Prowlarr.

## Formats and profiles

| Capability | Optimizearr | Recyclarr | Profilarr | Configarr | Notifiarr |
|---|---|---|---|---|---|
| Custom formats and scores | Y (own ladder) | Y | Y | Y | Y (Patron) |
| TRaSH formats as written (HDR, audio, any resolution) | P (1) | Y | Y | Y | Y |
| Quality profiles and sizes | Y | Y | Y | Y | Y |
| Change proved by the arr's parser after sync | Y | - | P (2) | ? | ? |
| Drift check for edits made in the arr | Y | ? | ? | ? | ? |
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
| By score past the cutoff | Y (x264 → x265 lane) | Y | - | Y | - | ? | Y (CF score pass) | ? | ? | ? |
| Hourly search cap | Y | Y | Y | ? | P | P (cooldowns) | Y | ? | P (N a run) | ? |
| Waits for the queue | Y | Y | ? | ? | ? | ? | P (skips queued titles) | ? | ? | ? |
| Waits for disk, indexer limits, mover, parity | Y (mover, parity: Unraid) | - | - | - | - | - | - | - | - | P (free space) |

## Queue and torrents

| Capability | Optimizearr | Cleanuparr | Decluttarr | qbit_manage | Swaparr | qBitrr |
|---|---|---|---|---|---|---|
| Queue clean: stalled, slow, failed import, strikes | Y | Y | Y | - | P (stalled and slow, strikes) | Y (stalled and failed) |
| Malware blocking | Y (list ships in the image) | Y (list from the internet) | P (risky extensions) | - | - | ? |
| Cross-seeds kept on removal | Y | Y | ? | Y | - | ? |
| Torrent clients it writes to | qBittorrent, Transmission, Deluge, rTorrent (as far as each API goes: no tags in Deluge or rTorrent, no categories in Transmission) | qBittorrent, Transmission, Deluge, µTorrent, rTorrent | qBittorrent | qBittorrent | - (through the arr) | qBittorrent |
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
| Web UI | Y (no JavaScript) | Y | Y | ? | Y (hosted) | Y | Y | Y | - | ? | Y | - | Y |
| Read-only viewer login | Y | ? | ? | - | ? | - | - | ? | - | - | ? | - | - |
| Single sign-on | P (forward auth) | ? | Y (OIDC) | - | ? | - | - | ? | - | - | ? | - | - |
| Notifications | Y (8) | ? | Y | ? | Y (Discord) | ? | ? | Y | ? | Y (Notifiarr, Apprise) | Y | ? | ? |
| Prometheus metrics | Y | - | - | - | - | - | - | ? | - | - | P (health) | - | P (InfluxDB) |
| Journal of every write | Y (Undo where one exists) | - | - | - | - | - | - | - | - | - | - | - | - |
| Server hardware monitoring | - | - | - | - | Y | - | - | - | - | - | - | - | - |

(8) ntfy, Apprise, Discord, Gotify, Pushover, Telegram, Slack, webhook. Searches, renames and removals have no Undo
([safety.md](safety.md)).

**Where Optimizearr wins:** jobs that know about each other (the search waits for the queue, disk, indexer limits and,
on Unraid, the mover and parity; the queue cleaner keeps what a cross-seed needs, and removes no "not an upgrade"
download while **Check for edits** finds your formats differ from the config), changes checked by the arr's own
parser, a journal with Undo, one import door, and a cookie cache built in that the upgrade search waits on.
**Where it ties:** queue cleaning and Leaving Soon, on Radarr and Sonarr with qBittorrent, Transmission, Deluge or
rTorrent.
**Where it loses:** other arrs and µTorrent, TRaSH's full format set as written for any resolution,
library-file deletes and ratio/seed-time torrent removals that run on their own, poster overlays, native OIDC. Most of
those are on purpose: see the [FAQ](FAQ.md#what-doesnt-it-do-on-purpose).
