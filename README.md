<p align="center">
  <img src="unraid/logo.svg" alt="Optimizearr" width="360">
</p>

<h3 align="center">Fewer containers, upgrades that are really upgrades, and nothing deleted behind your back.</h3>

<p align="center">
  One container for Radarr and Sonarr (v4+) that searches for upgrades, cleans the queue and your torrent client, runs
  Leaving Soon and checks every upgrade it made. Out of the box it ranks release groups x265 first for smaller files;
  keep x264 or your own TRaSH formats instead and everything else still works.
</p>

<p align="center">
  <a href="https://github.com/brahhhndon/optimizearr/actions/workflows/image.yml"><img alt="Tests and image" src="https://img.shields.io/github/actions/workflow/status/brahhhndon/optimizearr/image.yml?branch=main&label=tests%20%26%20image&logo=githubactions&logoColor=white"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Unraid, Compose, TrueNAS, Helm" src="https://img.shields.io/badge/Unraid%20%C2%B7%20Compose%20%C2%B7%20TrueNAS%20%C2%B7%20Helm-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <b>Nothing changes until you press a button or apply a plan you have read.</b><br>
  <sub>No&nbsp;JavaScript · Python&nbsp;standard&nbsp;library&nbsp;only · over&nbsp;4,000&nbsp;offline&nbsp;tests</sub>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick&nbsp;start</b></a> · <a href="#what-it-replaces">What&nbsp;it&nbsp;replaces</a> ·
  <a href="#is-it-safe">Is&nbsp;it&nbsp;safe?</a>&nbsp;·&nbsp;<a href="#tour">Tour</a>&nbsp;·&nbsp;<a href="#documentation">Docs</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/status.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/status-light.png">
    <img src="docs/screenshots/status.png" alt="The status page: problems, setup, upgrade search, apps, space saved and last night's upgrades" width="900">
  </picture><br>
  <sub>Sample data. <b>Status</b>: everything that needs you, worst first, and what the jobs did overnight. Light,
  dark or auto, with&nbsp;a&nbsp;phone&nbsp;layout.</sub>
</p>

## The problem

- **Your arr "upgrades" good encodes into worse ones.** Get custom-format scores slightly wrong and a careful 1080p
  x265 encode is replaced by a bigger, worse x264 release, and sometimes back again.
- **Your file names can score 0.** Custom formats score the file name too. A name without codec or release group
  makes a top encode look unknown, so the arr replaces it.
- **Fixing it takes a pile of containers.** Each holds your keys: a format syncer, an upgrade searcher, a queue
  cleaner, qbit_manage, a Leaving Soon tool and a Cloudflare cookie cache.

<p align="center">
  <img src="docs/screenshots/upgrades-hero.png" alt="Upgrades: Edge of Tomorrow flagged as downgraded from x265 to x264, with Explain both; below, Arrival moved to a top x265 encode, 6.40 GB smaller" width="720"><br>
  <sub>Sample data. <b>Upgrades</b> catches the first one: an "upgrade" that was really a downgrade, explained.<br>
  Below it, Arrival moved from x264 to a top x265 encode and got 6.4&nbsp;GB&nbsp;smaller.</sub>
</p>

## What you get

- **Fewer containers.** The format sync, the upgrade search, queue cleaning, torrent tags, Leaving Soon and a
  Cloudflare cookie cache run in one ([what it replaces](#what-it-replaces)).
- **Smaller files from careful encoders.** The default ladder ranks by release group, x265 first; bonuses only break
  ties. Nine x265 formats (about 65 encoder groups) sit above the three x264 ranks,
  and four small-file x265 formats sit below them, taken only when nothing better exists. TRaSH Guides' 1080p profiles keep x265 out.
  [Rather keep x264?](#keeping-x264-or-your-own-formats)
- **No upgrade loops.** The plan refuses scores that would let a bonus beat a better rank, and the arr's own parser
  checks the result. Titles imported again and again are flagged, with **Explain both**.
- **A search that knows when to wait.** For the queue, free space, indexer limits and quiet hours, and on Unraid for
  the mover and parity.
- **A queue cleaner that keeps your seeds.** Report mode first; never deletes or blocklists a Usenet download; private
  and cross-seeded torrents stay in the client.
- **Nothing deleted behind your back.** Leaving Soon for Plex, Jellyfin and Emby has a grace period, and every delete
  is a button you press.

<table>
  <tr><td width="50%" valign="top"><img src="docs/screenshots/queue.png" alt="Queue"><br><sub><b>Queue</b>: fakes, stalled and failed imports, <b>Force import…</b></sub></td><td width="50%" valign="top"><img src="docs/screenshots/leaving-soon.png" alt="Leaving Soon"><br><sub><b>Leaving Soon</b>: each title's rule and grace deadline</sub></td></tr>
</table>

<a id="keeping-x264-or-your-own-formats"></a>

> [!TIP]
> **Keeping x264 or your own formats?** The x265 ladder is one part, and you don't have to use it:
>
> - **Language guards only.** Your own formats and scores (hand-made, Recyclarr, Profilarr or TRaSH's from
>   **Templates**) stay exactly as they are; it adds only wrong-language blocks, and the upgrade search runs your
>   profile's own missing and cutoff searches.
> - **Read only.** The formats are left untouched entirely.
> - **Stay on the ladder.** Mark single titles **Keep** or **Lossless**.
>
> Whichever you pick, the rest works the same: Status, queue cleaning, torrent hygiene, Leaving Soon, the Apps
> fixes, Upgrades' downgrade checks, the integrity scan, the cookie cache and notifications.

<p align="center"><b><a href="#quick-start">Quick&nbsp;start&nbsp;→</a></b> Install, run the setup wizard, read what
it found. The wizard never writes to an arr.</p>

## What it replaces

| If you run | Optimizearr's part |
|:---|:---|
| Recyclarr, Configarr, Profilarr, Notifiarr's TRaSH sync<br><sub>Covers most, for one 1080p ladder</sub> | **Formats, scores, profiles, quality sizes.** Checked by the arr's parser; **Check for edits** every 6 hours; Keep / Efficient / Lossless per title |
| Houndarr, Huntarr2, NewtArr, NeutArr, Nudgarr, Rangarr, Upgradinatorr, Cleanuparr's Seeker<br><sub>Covers all, for Radarr and Sonarr</sub> | **The upgrade search.** An x264 → x265 lane; waits for queue, disk, indexer limits, mover and parity |
| Cleanuparr, Decluttarr, Swaparr, qBitrr's queue rules<br><sub>Covers most; no µTorrent</sub> | **Queue cleaning.** Never touches Usenet data; waits for Unpackerr; cross-seeds checked before every removal |
| qbit_manage<br><sub>Covers part</sub> | **Tracker, noHL and error tags, categories, mover pause, remove buttons**, in qBittorrent and, as far as each allows, Transmission, Deluge and rTorrent. Keep it for share-limit groups and scheduled clean-up |
| Maintainerr, Janitorr<br><sub>Covers part / most</sub> | **Leaving Soon.** Fixed rules; each delete a capped button. Want unattended deletes or overlays? Keep Maintainerr |
| Checkrr<br><sub>Covers part</sub> | **Integrity scan (ffprobe).** Broken files land on **To fix** with **Replace file…** |
| A Cloudflare cookie cache<br><sub>Covers all</sub> | **Built in (port 8191).** The upgrade search waits while it backs a site off |
| Unraid User Scripts<br><sub>Covers the ones listed</sub> | **<code>mover-&#8288;pause</code>, <code>space-&#8288;pause</code>, the parity wait, the date fixes.** Stops only its own torrents, starts exactly those again |
| Tdarr or Unmanic, to shrink x264<br><sub>Covers part: 1080p x264</sub> | **The x264 lane.** Grabs an x265 encode instead: no CPU time, and the new file stays hardlinked to its seed |

Each of those does its one job with more options, and most cover more apps; Optimizearr is Radarr and Sonarr, its
format sync is one 1080p ladder (or your own formats left alone), and its torrent buttons go as far as each client's
API ([one table per job](docs/compare.md)). On a typical Unraid box that is up to four containers gone; your download
clients, Prowlarr, Byparr or FlareSolverr, Unpackerr, cross-seed, Tautulli, Seerr and Bazarr stay.

**Run one queue cleaner and one upgrade search, never two.**

**Switching?** Use **Settings → Import settings**: it reads another tool's files and stages what maps, never a key or
a switch that turns a writer on. It reads 13 tools, Recyclarr to Janitorr ([import](docs/import.md),
[switching](docs/switching.md)). Coming from Huntarr? Rotate every arr's API key first
([why](docs/switching.md#huntarr-newtarr-neutarr)).

## Only here

Not in any tool in the table above, by their public docs on 2026-12-11. If one does it now,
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
   that grew, downgrades and loops.
10. **It grades its own work.** Each arr's newest backup opened and checked, each import list's payoff counted, good
    releases blocked only for stalling listed, and `removal-regret` (command line) for queue removals where the title
    later came in worse.
11. **A journal of every write, written before it is sent.** On the **Activity log**, with Undo where one exists.

## Is it safe?

| You might ask | The answer |
|:---|:---|
| **What runs on its own?** | Read-only checks. Queue cleaning runs every 30 minutes but only reports. Every writer starts off; turning one on is a red confirm that names what it will do |
| **What deletes library files?** | Only buttons you press, each with a confirm page, a cap and a re-check just before |
| **What deletes torrent files?** | A queue item's **Remove…**, a torrent's **Remove with files…** (rTorrent's only into the quarantine), and queue cleaning once you tick its *remove*. That one also takes a public torrent's files unless you turn **Removing torrents from the client** off |
| **Usenet?** | Never deleted, moved or blocklisted; only taken off the arr's queue |
| **Cross-seeds, private trackers?** | Kept in the client when files are shared or hardlinked, when marked private, or when privacy can't be read. Share limits are never lowered |
| **Read only libraries?** | No plan, apply or scheduled job writes there unless you allow it. The page's one-title buttons (Search, Grab, Remove…, Replace file…, Delete this copy…) and the Apps fixes still work there, behind their confirm pages |
| **My indexers?** | 5 searches every 15 minutes by default; it waits in quiet hours and near Prowlarr's query limit. Caps are yours to set |
| **Undo?** | An apply restores from its backup. Tags, categories, date fixes, Apps fixes and quarantine moves have **Undo**; deletes, renames and searches don't, and say so |
| **Phone home?** | No telemetry. Two daily jobs read TRaSH Guides' and Dictionarry's public files from GitHub; the update check and the weekly Templates download are off |
| **The page?** | No JavaScript (CSP <code>default-&#8288;src&nbsp;'none'</code>), same-origin POSTs, a setup code for the first password, a viewer login. No HTTPS of its own |
| **Before a password is set?** | Nothing reaches an app and Settings can't be saved, but anyone on your LAN can read every page, stage changes and run read-only jobs |
| **A bad config?** | [Safe mode](docs/diagnostics.md#safe-mode-the-config-was-refused-at-start): the page is up, nothing runs, **Roll back…** works |

- **One way in.** Every write goes through one function in `arrtool.py`, a separate process that holds the app keys;
  83 mutation-&#8288;kill tests fail if one guard line is removed or loosened.
- **No stale plans.** `apply` refuses a stale plan, backs up first, and fails unless a fresh plan is empty.
- **One write to know about.** Once on, the upgrade search also restores the release group on fresh imports that lost
  it and renames them (`sweep.repair_imports`).

> [!WARNING]
> One container holding every key is a bigger target: never publish the page, its webhooks or port 8191 through a
> public tunnel.

Every gate and undo: [safety](docs/safety.md) · [write gates](docs/write-gates.md) · [SECURITY.md](SECURITY.md)

## How it's built

Optimizearr is written with heavy AI assistance (Claude), directed and reviewed by its maintainer, and runs every
night on the maintainer's own Unraid server. What keeps that honest:

- **Over 4,000 offline tests** run on every change, and CI won't publish an image if one fails. Live tests run each
  torrent-client write and its Undo against real Transmission, Deluge, rTorrent and qBittorrent.
- **Every write is listed** in [docs/write-gates.md](docs/write-gates.md): its exact request, its gate in code, its
  confirm page, its journal entry and its Undo. Each client refuses any request that isn't one of those shapes.
- **Mutation tests** break each safety check on purpose and make sure a test catches it.
- **Fail closed:** when something can't be read or checked, it does nothing and says why.

Found something that looks wrong? Open an issue; for anything security-related, use GitHub's private reporting
([SECURITY.md](SECURITY.md)).

## Is it for you?

For Radarr and Sonarr v4+. Each library is **Managed** (kept to the x265-first ladder), **Language guards only**
(your own formats), or **Read only**, and everything starts Read only.

| If you are | Start with |
|:---|:---|
| **Short on disk** | The plan, the naming fix, then the upgrade search |
| **Happy with x264, or with Recyclarr or Profilarr** | Keep them: **Language guards only** (your formats stay) or Read only, then queue cleaning and the upgrade search's missing and cutoff lanes ([FAQ](docs/FAQ.md)) |
| **The family Plex, Jellyfin or Emby admin** | The date fix (dry run first), then Leaving Soon and a viewer login |
| **On private trackers** | The private-trackers step on **Setup**, then queue cleaning in report mode |
| **Usenet only** | SABnzbd or NZBGet on Settings → Integrations, then the upgrade search |
| **Anime or foreign-language** | That library Read only, or language guards off, or the anime pack |
| **On TrueNAS, Compose or Kubernetes** | A free-space limit (`sweep.disk_guards`): the Unraid mover, parity and cache checks don't run there |

**Probably not for you if you want** TRaSH Guides exactly as written for every library, writes to Lidarr, Readarr or
Whisparr, library deletes on a schedule, a torrent client other than qBittorrent, Transmission, Deluge or rTorrent, or the page on the open
internet (it is built for your LAN; webhooks refuse public addresses).

## Quick start

### 1. Install

*Unraid:* **Apps** tab → search **Optimizearr** → **Install**. It mounts appdata and the cache pool read-only and
reads keys from each app's `config.xml`. The upgrade search's mover check needs one more mount you add yourself
([why it's off by default](docs/install.md#the-varrun-mount-mover-check)).

*Any Docker host:* set `TZ` and `PUID`/`PGID` to the config folder's owner.

```bash
docker run -d --name optimizearr \
  --restart unless-stopped -p 8484:8484 \
  -e TZ=UTC -e PUID=1000 -e PGID=1000 \
  -v "$PWD/optimizearr-config:/config" \
  ghcr.io/brahhhndon/optimizearr:latest
docker logs optimizearr 2>&1 \
  | grep "Setup code"
```

### 2. Run the setup wizard

Open `http://<server>:8484`. It finds your Radarr and Sonarr (and, optionally, Prowlarr), tests each key, and asks:

- whether non-English originals matter
- whether titles with lossless audio move to a Lossless copy of their profile
- **Read only** or **Managed**, for each library
- which quality profiles to score (the plan turns **Upgrades Allowed** on for those)

The wizard never writes to an arr.

### 3. Read what it found

How many files score wrong today and why, the plan and its **Estimate**. All of it only reads.

### 4. Turn things on one at a time

In the order the **Setup** page shows, each behind a confirm: apply the plan (**Check config** must say
`VERIFY PASSED`) → the **Naming fix** → **Require x264 in the name** → the safety checks → the private-trackers step
→ last, the upgrade search.

<details>
<summary><b>Your first week</b></summary>

| When | Read-only job | Where to look |
|:---|:---|:---|
| Every 30 minutes | Queue cleaning, report only | **Queue** |
| Every 6 hours | Apps check, **Check for edits** | **Apps**, **Status** |
| Daily 03:30 | **Check config** | **Status** |
| Daily 04:00 | Library audit | **Mis-scored files** |
| Daily 04:30–&#8288;07:05 | Release groups, arr settings, upgrade report, broken imports, TRaSH and Dictionarry changes, Seerr and Usenet checks | **To fix**, **Upgrades** |
| Sunday 06:00–&#8288;07:30 | 4K HDR, indexer scorecard, media server, subtitles, storage, watch history | **To fix**, **Indexers**, **Storage** |

**Overnight** shows what ran between 20:00 and 08:00; **Run now** runs any read-only job. Trends draws a disk-full
forecast after about two days and a burn-down after about nine; the **Weekly report** comes Sunday at 09:00.

**Off at first:** integrity scan, torrent audit, hygiene audit, backups, the arr backup check, posters (all
read-only). Turn each on from its empty page or **Settings → Schedule**.
</details>

<a id="install"></a>**Other ways to install:** [Docker Compose](docs/install.md#one-radarr--one-sonarr-any-docker-host) ·
[TrueNAS](docs/install-truenas.md) · [Kubernetes / Helm](docs/kubernetes.md) ·
[command line only](docs/install.md#command-line-only) · [Unraid without the wizard](docs/install.md#unraid) ·
with an AI assistant ([AGENTS.md](AGENTS.md)). Image: `ghcr.io/brahhhndon/optimizearr` (amd64 and arm64).

## Tour

Made-up sample data; the posters are original artwork made for the demo.

<table>
  <tr><td width="50%" valign="top"><img src="docs/screenshots/fix.png" alt="To fix"><br><sub><b>To fix</b>: what every job found, with what to do</sub></td><td width="50%" valign="top"><img src="docs/screenshots/title-series.png" alt="Series title page"><br><sub><b>Title page</b>: each episode's codec, size and score</sub></td></tr>
  <tr><td valign="top"><img src="docs/screenshots/storage.png" alt="Storage"><br><sub><b>Storage</b>: files not in x265 yet, by GB per hour</sub></td><td valign="top"><img src="docs/screenshots/trends.png" alt="Trends"><br><sub><b>Trends</b>: x265 share and when each disk fills</sub></td></tr>
</table>

<details>
<summary><b>16 more screenshots</b></summary>

<table>
  <tr><td width="50%"><img src="docs/screenshots/upgrades.png" alt="Upgrades"><br><sub><b>Upgrades</b>, the whole page</sub></td><td width="50%"><img src="docs/screenshots/title-movie.png" alt="Movie title page"><br><sub><b>Title page</b> with Explain and history</sub></td></tr>
  <tr><td><img src="docs/screenshots/storage-copies.png" alt="Copies side by side"><br><sub><b>Copies</b> of one title side by side</sub></td><td><img src="docs/screenshots/fix-storage.png" alt="Storage ideas"><br><sub><b>Storage ideas</b>: why a file isn't hardlinked</sub></td></tr>
  <tr><td><img src="docs/screenshots/profiles.png" alt="Profiles"><br><sub><b>Profiles</b>: arr, config and staged</sub></td><td><img src="docs/screenshots/templates-formats.png" alt="Templates"><br><sub><b>Templates</b>: TRaSH's formats, staged per library</sub></td></tr>
  <tr><td><img src="docs/screenshots/changes.png" alt="Changes to apply"><br><sub><b>Changes to apply</b>: staged edits and the plan</sub></td><td><img src="docs/screenshots/tiers.png" alt="Rank ladder"><br><sub><b>Ranks</b>: every rank and its groups</sub></td></tr>
  <tr><td><img src="docs/screenshots/tiers-suggested.png" alt="Suggested ranks"><br><sub><b>Suggested ranks</b> from TRaSH or Dictionarry</sub></td><td><img src="docs/screenshots/leaving-soon-rules.png" alt="Leaving Soon rules"><br><sub><b>Leaving Soon rules</b> per library</sub></td></tr>
  <tr><td><img src="docs/screenshots/apps.png" alt="Apps"><br><sub><b>Apps</b>: health, risky settings, fixes</sub></td><td><img src="docs/screenshots/indexers.png" alt="Indexers"><br><sub><b>Indexers</b>: grabs followed to import</sub></td></tr>
  <tr><td><img src="docs/screenshots/settings.png" alt="Settings, Keys"><br><sub><b>Settings</b>: keys, saved and tested</sub></td><td><img src="docs/screenshots/settings-import.png" alt="Import settings"><br><sub><b>Import settings</b>: another tool's file, mapped</sub></td></tr>
  <tr><td colspan="2"><img src="docs/screenshots/mobile.png" alt="Phone layout" width="240"> <img src="docs/screenshots/title-movie-light.png" alt="Light theme" width="300"><br><sub><b>Phone layout</b> and the <b>light theme</b></sub></td></tr>
</table>
</details>

## Small things that save you hours

**Downloads and indexers**

- **A Cloudflare cookie cache.** Point Prowlarr's FlareSolverr proxy at port 8191 and each site is solved once, not on
  every search; a site whose fresh cookies are rejected stops being cached. Off until you set `cloudflare.proxy`; while
  the container is down, point Prowlarr back at the solver ([how](docs/cloudflare.md)).
- **Torrent buttons for the client you already run.** qBittorrent, Transmission, Deluge and rTorrent, each switched
  on from its own card. What a client can't do is left out, not faked: no categories in Transmission, no tags in Deluge
  or rTorrent; rTorrent has no seed limits and removes files only into the quarantine
  ([each client](docs/download-clients.md#the-torrent-buttons-in-each-client)).
- **No half-extracted removals.** Queue cleaning leaves a download alone while Unpackerr works on it (up to 24 hours).
- **Fakes before release day.** Flagged on **Queue**: a movie grabbed as a home release before there is one.
- **Usenet without opening SABnzbd.** Failures by reason and downloads never imported, with **Resume**.
- **Settings that swap good files for worse ones.** The **Apps** page flags them and fixes one field at a time, with
  Undo: Propers and Repacks to *Do not prefer*, Reject Blocklisted Torrent Hashes, a delay profile's protocol, failing
  Prowlarr indexers.

**The search and the nightly jobs**

- **Watched titles first.** With Tautulli, Jellyfin or Emby, titles watched in the last 90 days go first; open Seerr
  requests can too.
- **No grabs the arr would refuse.** The search waits while a root folder is below the arr's own minimum free space.
- **A restart doesn't lose a night.** Read-only reports missed while it was down run once at start.

**Your library and media server**

- **One Wanted page.** Missing, cutoff unmet, a 14-day calendar and Radarr collection gaps, for every library.
- **The next season that never comes.** <code>hygiene-&#8288;audit</code> lists series whose next season won't be
  grabbed, unused tags and what each import list added that anyone watched.
- **The dub that plays first.** The daily import check flags a dub as the first audio track, no original-language
  audio, or a runtime far too short.
- **Dolby Vision that shows purple.** <code>hdr-&#8288;audit</code> flags profile 5 files with no HDR10 fallback.
- **Plex losing track after a rename.** <code>plex-&#8288;check</code> and <code>media-&#8288;check</code> list missing
  files, old paths and lost watched state.
- **Folders the arr never imported.** They get **Add to Radarr/Sonarr…** on **To fix → Storage ideas**.

## The ladder

The default ladder puts **x265 first: the smallest file that still looks good**. Good x264, lossless audio and big
encodes are kept from being replaced by worse ones. Small bonuses (edition, streaming service, repack, Bluray
source) only break ties.

| Score | What lands here |
|---:|:---|
| 5200–&#8288;3200 | **Top and very good x265 encoders** |
| 2950–&#8288;2200 | **Good and decent x265**, big x264 encodes from unknown groups |
| 1800–&#8288;1100 | **x264**, ranked by group quality |
| 650–&#8288;600 | **Small x265 files**, when nothing better exists |
| −500&nbsp;/&nbsp;−900 | **AV1 and VVC**, last resort only |
| −10000 | **Blocked**: fakes, low-quality groups, 3D, wrong-language dubs (HDR/DV on 1080p is −20000) |

Per title: **Keep** never upgrades, **Efficient** settles for a compact x265 (cutoff 2200), **Lossless** keeps x264
with lossless audio until a top x265 encode, or QxR (3700 or more), turns up. Not your taste? Try **What if**, then
`score_overrides`. Every rank and group: [docs/tiers.md](docs/tiers.md).

<details>
<summary><b>The full 1080p ladder</b> (also in <a href="dist/scores.md">dist/scores.md</a>)</summary>

| Score | Rank | What lands here |
|---:|:---|:---|
| 5200<br>4700<br>4200 | **Top x265 encoders** | Efficient, near-transparent encodes from the most careful encoders (one rank is Bluray-only) |
| 3700<br>3200 | **Very good x265 encoders** | Consistent, well-tuned encodes, a little behind the top |
| 2950 | **Untouched HEVC WEB-DL** (optional) | H.265 straight from a streaming service (a decision, off by default) |
| 2700 | **Good x265 encoders** | Solid encodes, often larger or less consistent |
| 2450 | **Large x264 encodes** | Big x264 1080p from a group the lists don't know¹ |
| 2200 | **Decent x265** | Smaller encoders, and HEVC from trusted x264 or WEB groups |
| 1800<br>1450<br>1100 | **x264 ranks** | Good x264 and WEB groups, best first |
| 650<br>600 | **x265 fallback / compact** | Very small x265 files, taken when nothing better exists |
| −500<br>−900 | **AV1 / VVC** | Last resort only (the profiles' floor is −1000) |
| −10000 | **Blocked** | About 90 low-quality and fake groups, 3D, Hi10P x264, wrong-language dubs, audio description² |

¹ Over 6 GiB for a movie; over 2.5 and up to 12 GiB per episode. Listed groups keep their rank's score.<br>
² About 110 more groups lose a few points and are taken only as a last resort.

A variant sibling (` · Keep`, ` · Efficient`, ` · Lossless`) is created the first time a title moves into it.

</details>

### How much space?

It depends on your library, so Optimizearr shows your own numbers: **Estimate** before the first apply, **Upgrades**
and the Status tile after (old file minus new; files that grew count too), the weekly report, and **Storage** by GB
per hour.

**An example, not a promise.** A two-hour 1080p film held as a 10 GB x264 Bluray encode is often 4 to 6 GB as a
careful x265 encode, so 4 to 6 GB back once the search finds one. Big, good x264 encodes and lossless audio are kept
unless a top x265 encode turns up, so some titles never shrink. Nothing is re-encoded, so the total grows over weeks.

## For power users

- **Modes per library:** Managed, Managed with its own short ladder, Language guards only (plus an optional 4K or
  anime pack), and Read only ([install.md](docs/install.md#per-library-options)).
- **Fleet view:** settings that drifted between sibling libraries, Prowlarr sync drift, 4K/1080p gaps, and an alert
  when 20 or more files go missing in a day.
- **Metrics, API and webhooks:** `/metrics` and a Grafana dashboard, about 25 read-only JSON views, and webhooks from
  the arrs, Tautulli, Seerr, Jellyfin and Emby ([dashboards](docs/dashboards.md)).
- **Config as code:** JSON Schemas, every config save kept for roll back, and
  80 CLI commands, each with `--only <library>` (and `--json` on explain, import, why-not and simulate) ([commands](docs/commands.md)).

**Limits:** one download client and one media server of each kind, single sign-on through ForwardAuth only, no full
4K ladder.

## Integrations

| Area | Works with |
|:---|:---|
| **Media servers** | Plex, Jellyfin, Emby |
| **Requests and stats** | Seerr, Overseerr, Jellyseerr · Tautulli |
| **Torrents** | qBittorrent, Transmission, Deluge, rTorrent (reads; writes once their buttons are on) · cross-seed |
| **Usenet** | SABnzbd, NZBGet |
| **Indexers** | Prowlarr · Byparr or FlareSolverr |
| **Helpers** | Unpackerr · Bazarr |
| **Alerts** | ntfy, Gotify, Pushover, Telegram, Discord, Slack, Apprise, webhooks |
| **Dashboards** | Home Assistant, Homepage, Homarr, Uptime Kuma, Prometheus, Grafana |

Only want the formats? `tools/generate.py` writes them for Configarr, Recyclarr, Profilarr and TRaSH's layout
([how](docs/install.md#only-the-formats-recyclarr-configarr-or-profilarr)).

## Documentation

<table>
  <tr><th align="left">Set up</th><th align="left">Use it</th></tr>
  <tr>
    <td valign="top"><a href="docs/install.md">Install</a><br><a href="docs/install-truenas.md">TrueNAS</a><br><a href="docs/kubernetes.md">Kubernetes</a><br><a href="docs/switching.md">Switching</a><br><a href="docs/import.md">Import</a><br><a href="docs/integrations.md">Integrations</a><br><a href="docs/notifications.md">Notifications</a><br><a href="docs/cloudflare.md">Cloudflare</a></td>
    <td valign="top"><a href="docs/status-page.md">Status&nbsp;page</a><br><a href="docs/upgrade-search.md">Upgrade&nbsp;search</a><br><a href="docs/queue-cleaning.md">Queue&nbsp;cleaning</a><br><a href="docs/download-clients.md">Download&nbsp;clients</a><br><a href="docs/storage.md">Storage</a><br><a href="docs/leaving-soon.md">Leaving&nbsp;Soon</a><br><a href="docs/trends.md">Trends</a><br><a href="docs/dashboards.md">Dashboards</a></td>
  </tr>
  <tr><th align="left" colspan="2">Reference</th></tr>
  <tr><td colspan="2"><a href="docs/tiers.md">Ranks</a> · <a href="docs/profiles.md">Profiles</a> · <a href="docs/why-not.md">Why&nbsp;not&nbsp;and&nbsp;the&nbsp;naming&nbsp;fix</a> · <a href="docs/diagnostics.md">Diagnostics</a> · <a href="docs/safety.md">Safety&nbsp;and&nbsp;undo</a> · <a href="docs/write-gates.md">Write&nbsp;gates</a> · <a href="docs/commands.md">Commands</a> · <a href="docs/FAQ.md">FAQ</a> · <a href="docs/compare.md">Compared</a> · <a href="docs/sonarr-v5.md">Sonarr&nbsp;v5</a> · <a href="CHANGELOG.md">Changelog</a></td></tr>
</table>

## Support the project

Optimizearr is free and MIT licensed. If it saves you disk space or a bad upgrade:

<p>
  <a href="https://github.com/sponsors/brahhhndon"><img alt="GitHub Sponsors" src="https://img.shields.io/badge/GitHub%20Sponsors-db61a2?logo=githubsponsors&logoColor=white&style=for-the-badge"></a>
  <a href="https://buymeacoffee.com/brahhhndon"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black&style=for-the-badge"></a>
  <a href="https://thanks.dev/u/gh/brahhhndon"><img alt="thanks.dev" src="https://img.shields.io/badge/thanks.dev-000000?style=for-the-badge"></a>
</p>

- **Bugs and ideas.** [Issues](https://github.com/brahhhndon/optimizearr/issues); **System → Tasks and logs → About →
  Support bundle** builds a redacted .zip (read it before you share it).
- **A fix.** See [CONTRIBUTING.md](CONTRIBUTING.md).
- **A security problem.** Report it privately, as [SECURITY.md](SECURITY.md) explains.

## License and credits

MIT; see [LICENSE](LICENSE). Group lists and regexes are adapted in part from [TRaSH Guides](https://trash-guides.info)
(MIT), and the Profilarr export follows [Dictionarry](https://dictionarry.dev)'s schema (MIT). Full attributions are in
[NOTICE](NOTICE). Not affiliated with Radarr, Sonarr, Plex, Jellyfin, Emby or any indexer.
