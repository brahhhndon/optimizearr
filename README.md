<p align="center">
  <img src="unraid/logo.svg" alt="Optimizearr" width="360">
</p>

<h3 align="center">Fewer containers, upgrades that are really upgrades, and nothing deleted behind your back.</h3>

<p align="center">
  One container that sits beside Radarr and Sonarr (v4+). It sets the rules they use to pick one release over another
  (their <i>custom formats</i> and <i>scores</i>), searches for better copies of what you have, clears stuck
  downloads, and lists unwatched titles in a Leaving Soon collection before you delete anything. Out of the box it
  prefers careful x265 (HEVC) encodes, which are about half the size; keep x264 or your own TRaSH formats instead and
  everything else still works. <a href="docs/glossary.md">Words explained</a>.
</p>

<p align="center">
  <a href="https://github.com/brahhhndon/optimizearr/actions/workflows/image.yml"><img alt="Tests and image" src="https://img.shields.io/github/actions/workflow/status/brahhhndon/optimizearr/image.yml?branch=main&label=tests%20%26%20image&logo=githubactions&logoColor=white"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Unraid, Compose, TrueNAS, Helm" src="https://img.shields.io/badge/Unraid%20%C2%B7%20Compose%20%C2%B7%20TrueNAS%20%C2%B7%20Helm-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <b>Nothing changes until you press a button or apply a plan you have read.</b><br>
  Every library starts <i>Read only</i>. Changed your mind? <b>Undo an apply &rarr; Restore&hellip;</b> puts the formats,
  profiles and naming settings back. <a href="docs/install.md#undoing-and-uninstalling">What to undo before you remove it</a>.<br>
  <sub>Every&nbsp;setting&nbsp;and&nbsp;button&nbsp;works&nbsp;without&nbsp;JavaScript · Python&nbsp;standard&nbsp;library&nbsp;only · about&nbsp;14,000&nbsp;offline&nbsp;tests</sub>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick&nbsp;start</b></a> · <a href="#is-it-safe">Is&nbsp;it&nbsp;safe?</a>&nbsp;·
  <a href="#what-it-replaces">What&nbsp;it&nbsp;replaces</a> · <a href="#tour">Tour</a>&nbsp;·&nbsp;<a href="#documentation">Docs</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/status.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/status-light.png">
    <img src="docs/screenshots/status.png" alt="The status page: the next step, problems, config check, upgrade search, apps, space saved and the latest imports" width="900">
  </picture><br>
  <sub>Sample data. <b>Status</b>: everything that needs you, the next step first, and the latest imports. Light,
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
  <img src="docs/screenshots/upgrades-hero.png" alt="Upgrades: Edge of Tomorrow going back and forth between x265 and x264, with its imports and Explain the 3 releases; below, Arrival moved to a very good x265 encode, 5.4 GB smaller" width="720"><br>
  <sub>Sample data. <b>Upgrades</b> catches the first one: an "upgrade" that was really a downgrade, explained.<br>
  Below it, Arrival moved from x264 to a very good x265 encode and got 5.4&nbsp;GB&nbsp;smaller.</sub>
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
  and [cross-seeded](docs/glossary.md#cross-seed) torrents stay in the client.
- **Fake downloads taken out.** An `.exe` in place of the episode is listed on the next check, and removed so the title
  can be searched again once you turn removing on ([queue cleaning](docs/queue-cleaning.md)).
- **A setup that works itself out.** **Recommended setup** lists every change it would make, pre-ticked with a reason,
  for you to confirm once; **Apply to all** does one fix in several libraries; checks that only read re-run by themselves
  after each fix; **Keep it fixed** (off until you turn it on) repeats a fix when the problem comes back.
- **A To fix list you can work through.** Sort and filter links, one row for a finding that repeats (**See the N
  titles**), a bulk bar that stays in view, **Hide selected for good**, and plain-words reasons for what it left
  alone. A dubbed or unsubtitled file can be given a low score so the upgrade search replaces it (off until you turn
  it on, behind a red confirm). A file no app has is called a second copy only when its name proves it; the rest may
  be your only copy. You can also tick rows and run **Search the ticked…**, **Rescan the ticked…**,
  **Skip the ticked for 30 days…** and more from the bar, each behind a confirm page with a cap.
- **A ladder you can see and arrange.** The **Ladder** shows every rank by score with each profile's cutoff from
  Radarr and Sonarr, moves one rank or several just above or just below another (in one library or every Managed
  one), warns when a move would drop another rank under the score where upgrades stop, and lets you add ranks of your
  own (staged until you Apply).
- **Other tools named for you.** **Apps → Recommendations** finds tools that do one of its jobs (queue cleaners,
  searchers, format syncers) from local data and says how to turn each off. It never changes another app.
- **See what is running.** **Tasks → Running and queued** lists every job that is running or waiting and what started it.
- **Nothing deleted behind your back.** Leaving Soon for Plex, Jellyfin and Emby has a grace period, and every
  delete of a library file is a button you press. Only imported fake episodes can go by themselves, once you turn that
  on. An upgrade replaces the old file.

<table>
  <tr><td width="50%" valign="top"><img src="docs/screenshots/queue.png" alt="Queue"><br><sub><b>Queue</b>: fakes, stalled and failed imports, <b>Import…</b></sub></td><td width="50%" valign="top"><img src="docs/screenshots/leaving-soon.png" alt="Leaving Soon"><br><sub><b>Leaving Soon</b>: each title's rule and grace deadline</sub></td></tr>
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

## Is it for you?

For Radarr and Sonarr v4+. Each library is **Managed** (kept to the x265-first ladder), **Language guards only**
(your own formats), **Read only**, or, for a 4K or anime library, **Managed (4K)** or **Managed (anime)** (TRaSH's
formats added to your own profiles). Everything starts Read only.

| If you are | Start with |
|:---|:---|
| **Short on disk** | The plan, the naming fix, then the upgrade search |
| **Happy with x264, or with Recyclarr or Profilarr** | Keep them: **Language guards only** (your formats stay) or Read only, then queue cleaning and the upgrade search's missing and cutoff lanes ([what are those?](docs/glossary.md#lanes); [FAQ](docs/FAQ.md)) |
| **The family Plex, Jellyfin or Emby admin** | The date fix (dry run first), then Leaving Soon and a viewer login |
| **On private trackers** | The private-trackers step on **Setup**, then queue cleaning in report mode |
| **Usenet only** | SABnzbd or NZBGet on Settings → Integrations, then the upgrade search |
| **Anime or foreign-language** | **Managed (anime)** for an anime library; elsewhere Read only, or *I want dubs or dual-audio* in the wizard (language guards off) |
| **On TrueNAS, Compose or Kubernetes** | A free-space limit (`sweep.disk_guards`): the Unraid mover, parity and cache checks don't run there |

**Probably not for you if you want** TRaSH Guides exactly as written for every library, writes to Lidarr, Readarr or
Whisparr, library deletes on a schedule, a torrent client other than qBittorrent, Transmission, Deluge or rTorrent, or the page on the open
internet (it is built for your LAN; webhooks refuse public addresses).

**Limits:** up to six qBittorrent, SABnzbd, NZBGet and Bazarr servers each, and one of every other download client and media
server; single sign-on through ForwardAuth only, no full
4K ladder.

## Quick start

### 1. Install

*Unraid:* **Apps** tab → search **Optimizearr** → **Install** ([step by step](docs/install.md#unraid)). It mounts
appdata and the cache pool read-only and reads each app's key from its `config.xml`. One choice before the upgrade
search can run: on **Settings → General → Safety checks**, pick **This server has none** for the mover
check, or fill in the template's empty **Host /var/run** path and pick **Check it, reading:** there ([why it's
empty](docs/install.md#the-varrun-mount-mover-check)); with neither, the upgrade search waits on the mover check.
Setup's **Safety checks working** step links to that field.

*Any Docker host:* set `TZ` to your time zone (job times and quiet hours follow it) and `PUID`/`PGID` to the config
folder's owner, so the container can write its own files there ([what they are](docs/glossary.md#puid-and-pgid)).

```bash
docker run -d --name optimizearr \
  --restart unless-stopped --stop-timeout 70 -p 8484:8484 \
  -e TZ=UTC -e PUID=1000 -e PGID=1000 \
  -v "$PWD/optimizearr-config:/config" \
  ghcr.io/brahhhndon/optimizearr:latest
docker logs -f optimizearr 2>&1 \
  | grep -m1 "Setup code"
```

Once the code shows, press Ctrl+C: the command waits for the next log line.

<a id="install"></a>**Other ways to install:** [Docker Compose](docs/install.md#one-radarr--one-sonarr-any-docker-host) ·
[TrueNAS](docs/install-truenas.md) · [Kubernetes / Helm](docs/kubernetes.md) ·
[command line only](docs/install.md#command-line-only) · [Unraid without the wizard](docs/install.md#unraid) ·
with an AI assistant ([the guide it follows](docs/assistant-guide.md), under the rules in [AGENTS.md](AGENTS.md)). Image: `ghcr.io/brahhhndon/optimizearr` (amd64 and arm64).

### 2. Run the setup wizard

Open `http://<server IP>:8484`. The first page asks how the page is protected: set a password, with the setup code from
the log (on Unraid: the Docker tab → the container's **Logs**). On Unraid the wizard then finds your Radarr and Sonarr.
Elsewhere, have each app's address (`http://<server IP>:7878`, Sonarr `:8989`) and API key (in the app: Settings →
General) ready. It asks:

- what you want: the best encoders, still small, or the smallest files, whether titles with lossless audio move to a Lossless copy of their profile,
  and whether dubs matter
- a type per library: **Read only**, **Language guards only**, **Managed**, or **Managed (4K)** / **Managed
  (anime)**, with a suggestion for each
- which quality profiles to score (the plan turns **Upgrades Allowed** on for those)
- which download clients, media server and helpers to connect, with a key field for each

Save goes through a confirm page. The wizard never writes to an arr.

### 3. Read what it found

How many files score wrong today and why, the plan and its **Estimate**.
**Your formats and the ladder** (linked from the setup wizard's last page) shows what the plan will do with each format you already have.
All of it only reads.

### 4. Turn things on one at a time

**Recommended setup** (System → Setup) lists the changes in one place, each ticked with its reason: confirm once, and what
you untick is not offered again. Or go one at a time, in the order the **Setup** page shows, each behind a confirm: apply the plan
(the first time in two parts: plan and Apply twice; Apply runs the config check; Status' **Config check** tile must say
**passed**) → the **Naming fix** → **Require x264 in the name** → the safety checks → the private-trackers step
→ last, the upgrade search. Apply itself deletes, moves and downloads no media file; from then on Radarr's and
Sonarr's own [RSS grabs](docs/glossary.md#rss-grabs) follow the new scores (and **Upgrades Allowed** is on for the profiles you picked), so do the
naming fix soon after. The upgrade search replaces files only once you turn it on. What runs on its own meanwhile only reads: [your first week](docs/status-page.md#your-first-week).

## Is it safe?

| You might ask | The answer |
|:---|:---|
| **What runs on its own?** | Checks that only read, and the re-check a minute after each fix or Settings save. Queue cleaning runs every 30 minutes but only reports. Every writer starts off; turning one on is a red confirm that names what it will do |
| **A way to stop everything?** | **Report only** (Settings → General) holds every writer at once: nothing is sent to an arr, a client, a media server or the disk, jobs run as reports, and a banner shows on every page |
| **What deletes library files?** | Only buttons you press, each with a confirm page, a cap and a re-check just before. And, once you turn it on, [imported fake episodes](docs/queue-cleaning.md#fake-episodes): at most two a day, into the Recycle Bin |
| **What deletes torrent files?** | A queue item's **Remove…**, Queue's **Remove the N flagged downloads…**, **Undo this search run…**, a torrent's **Remove with files…** (rTorrent's only into the quarantine), and queue cleaning once you tick its *remove*. That one also takes a public torrent's files unless you turn **Removing torrents from the client** off. On the command line, `queue-review --apply` can take a public torrent out of its client too, with its files |
| **Usenet?** | Never deleted, moved or blocklisted; only taken off the arr's queue |
| **Cross-seeds, private trackers?** | Kept in the client when files are shared or [hardlinked](docs/glossary.md#hardlink), when marked [private](docs/glossary.md#private-trackers), or when privacy can't be read. Share limits are never lowered |
| **Read only libraries?** | No plan, apply or scheduled job writes there unless you allow it. The page's one-title buttons (Search, Grab, Remove…, Replace file…, Delete this copy…) and the Apps fixes still work there, behind their confirm pages |
| **My indexers?** | 5 searches every 15 minutes by default, at most 150 a day; it waits in quiet hours and near Prowlarr's query limit. Caps are yours to set |
| **Undo?** | An apply restores from its backup. Tags, categories, date fixes, Apps fixes and quarantine moves have **Undo**; deletes, renames and searches don't, and say so |
| **Phone home?** | No telemetry. Two daily jobs read TRaSH Guides' and Dictionarry's public files from GitHub; the update check and the weekly Templates download are off |
| **The page?** | Every setting and button works without JavaScript; its own small script only, under a strict CSP (no inline script, no eval), same-origin POSTs, a setup code for the first password, a viewer login. If you turn it on, people at home can [look without a password](docs/status-page.md#password-for-me-home-can-look). No HTTPS of its own |
| **Before a password is set?** | The page is locked: it shows only how to set one. **No login on this network** (your choice, with the setup code) lets anyone on your LAN read every page, stage changes, run jobs that only read, hide rows and stop the upgrade search; no press changes an app and Settings can't be saved. Jobs you turned on keep running |
| **A bad config?** | [Safe mode](docs/diagnostics.md#safe-mode-the-config-was-refused-at-start): the page is up, nothing runs, **Roll back…** works |

- **One way in.** Every change to Radarr and Sonarr goes through one function in a separate process; the page
  never calls them itself. Tests fail if a safety check there is removed or loosened ([how it's built](#how-its-built)).
- **No out-of-date plans.** Apply refuses a plan made before something changed, takes a backup first, and checks
  afterwards that nothing is left to change. If the upgrade search is running, Apply pauses it first and it starts
  again after the check passes.
- **One write to know about.** Once on, the upgrade search also restores the release group on imports that lost it
  since its last run, up to 30 days back, and renames them (`sweep.repair_imports`).

> [!WARNING]
> One container holding every key is a bigger target: never publish the page, its webhooks or port 8191 through a
> public tunnel.

Every gate and undo: [safety](docs/safety.md) · [write gates](docs/write-gates.md) · [SECURITY.md](SECURITY.md)

## What it replaces

| If you run | Optimizearr's part |
|:---|:---|
| Recyclarr, Configarr, Profilarr, Notifiarr's TRaSH sync<br><sub>Covers most, for one 1080p ladder</sub> | **Formats, scores, profiles, quality sizes.** Checked by the arr's parser; **Check for edits** every 6 hours; Keep / Efficient / Lossless per title |
| Houndarr, Huntarr2, NewtArr, NeutArr, Nudgarr, Rangarr, Upgradinatorr, Cleanuparr's Seeker<br><sub>Covers their missing and upgrade searches, for Radarr and Sonarr</sub> | **The upgrade search.** An x264 → x265 lane; waits for queue, disk, indexer limits, mover and parity |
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

**What only it does** (none of the tools above, by their public docs on 2026-12-11): **Estimate** the space before
you apply, **What if** for a moved release group, find good encodes whose *names* score below their release, and
format changes you can check and take back. Eleven in all: [compare.md](docs/compare.md#only-here).

## Tour

Made-up sample data; the posters are original artwork made for the demo.

<table>
  <tr><td width="50%" valign="top"><img src="docs/screenshots/fix.png" alt="To fix"><br><sub><b>To fix</b>: what every job found, with what to do</sub></td><td width="50%" valign="top"><img src="docs/screenshots/title-series.png" alt="Series title page"><br><sub><b>Title page</b>: each episode's codec, size and score</sub></td></tr>
  <tr><td valign="top"><img src="docs/screenshots/storage.png" alt="Storage"><br><sub><b>Storage</b>: files not in x265 yet, by GB per hour</sub></td><td valign="top"><img src="docs/screenshots/trends.png" alt="Trends"><br><sub><b>Trends</b>: x265 share and when each disk fills</sub></td></tr>
</table>

<details>
<summary><b>21 more screenshots</b></summary>

<table>
  <tr><td width="50%"><img src="docs/screenshots/jump-to.png" alt="Jump to"><br><sub><b>Jump to</b>: pages and titles as you type</sub></td><td width="50%"><img src="docs/screenshots/ladder-drag.png" alt="Ladder, a row mid-drag"><br><sub><b>Ladder</b>: drag a rank, its new score shown live</sub></td></tr>
  <tr><td colspan="2"><img src="docs/screenshots/trends-chart.png" alt="Trends chart" width="540"><br><sub><b>Trends chart</b>: each library's value on the day under the pointer</sub></td></tr>
  <tr><td width="50%"><img src="docs/screenshots/upgrades.png" alt="Upgrades"><br><sub><b>Upgrades</b>, the whole page</sub></td><td width="50%"><img src="docs/screenshots/title-movie.png" alt="Movie title page"><br><sub><b>Title page</b>: the file, its score and a slow download</sub></td></tr>
  <tr><td><img src="docs/screenshots/storage-copies.png" alt="Copies side by side"><br><sub><b>Copies</b> of one title side by side</sub></td><td><img src="docs/screenshots/fix-storage.png" alt="Storage ideas"><br><sub><b>Storage ideas</b>: why a file isn't hardlinked</sub></td></tr>
  <tr><td><img src="docs/screenshots/profiles.png" alt="Profiles"><br><sub><b>Profiles</b>: arr, config and staged</sub></td><td><img src="docs/screenshots/templates-formats.png" alt="Templates"><br><sub><b>Templates</b>: TRaSH's formats, staged per library</sub></td></tr>
  <tr><td><img src="docs/screenshots/changes.png" alt="Changes to apply"><br><sub><b>Changes to apply</b>: staged edits and the plan</sub></td><td><img src="docs/screenshots/tiers.png" alt="Rank ladder"><br><sub><b>Ladder, Groups</b>: every release group by rank</sub></td></tr>
  <tr><td><img src="docs/screenshots/tiers-suggested.png" alt="Suggested ranks"><br><sub><b>Suggested ranks</b> from TRaSH or Dictionarry</sub></td><td><img src="docs/screenshots/leaving-soon-rules.png" alt="Leaving Soon rules"><br><sub><b>Leaving Soon rules</b> per library</sub></td></tr>
  <tr><td><img src="docs/screenshots/apps.png" alt="Apps"><br><sub><b>Apps</b>: health, risky settings, fixes</sub></td><td><img src="docs/screenshots/indexers.png" alt="Indexers"><br><sub><b>Indexers</b>: grabs followed to import</sub></td></tr>
  <tr><td><img src="docs/screenshots/settings.png" alt="Settings, Keys"><br><sub><b>Settings</b>: keys, saved and tested</sub></td><td><img src="docs/screenshots/settings-import.png" alt="Import settings"><br><sub><b>Import settings</b>: another tool's file, mapped</sub></td></tr>
  <tr><td><img src="docs/screenshots/ladder.png" alt="Ladder"><br><sub><b>Ladder</b>: every rank, its score and where upgrades stop</sub></td><td><img src="docs/screenshots/apps-recommendations.png" alt="Recommendations"><br><sub><b>Recommendations</b>: another tool doing the same job</sub></td></tr>
  <tr><td colspan="2"><img src="docs/screenshots/mobile.png" alt="Phone layout" width="240"> <img src="docs/screenshots/title-movie-light.png" alt="Light theme" width="300"><br><sub><b>Phone layout</b> and the <b>light theme</b></sub></td></tr>
</table>
</details>

More small things that save you hours (fakes before release day, the dub that plays first, Dolby Vision that shows
purple, …): [FAQ](docs/FAQ.md#small-things-that-save-you-hours).

## The ladder

The default ladder puts **x265 first: the smallest file that still looks good**. Good x264, lossless audio and big
encodes you already own are kept from being replaced by worse ones. Small bonuses (edition, streaming service, repack, Bluray
source) only break ties.

| Score | What lands here |
|---:|:---|
| 5200–&#8288;3200 | **Top and very good x265 encoders**; upgrades stop at QxR (3700) for TV and at 4100, between QxR and Sartre, for movies: a file there or higher is kept once it has the wanted quality |
| 2950–&#8288;2200 | **Good and decent x265**, big x264 files you already own from unknown groups (2450) |
| 1800–&#8288;1700 | **x264**, ranked by group quality (a new big x264 Bluray from an unknown group scores about 1300) |
| 650–&#8288;600 | **Small x265 files**, when nothing better exists |
| −500&nbsp;/&nbsp;−900 | **AV1 and VVC**, last resort only |
| −10000 | **Blocked**: fakes, low-quality groups, 3D, wrong-language dubs (HDR/DV on 1080p is −20000) |

Per title: **Keep** never upgrades, **Efficient** settles for a compact x265 ([cutoff](docs/glossary.md#cutoff) 2200), **Lossless** keeps x264
with lossless audio until a top x265 encode, or QxR (3700 or more), turns up. Not your taste? Try **What if**, then
`score_overrides`. Every rank and group: [docs/tiers.md](docs/tiers.md).

Short on space? **Smallest files** is a second order you can pick per library: small x265 files come first, and picture
quality goes down ([its ranks](docs/tiers.md#smallest-files-125)).

The full 1080p ladder, rank by rank: [dist/scores.md](dist/scores.md) and [docs/tiers.md](docs/tiers.md).

### How much space?

It depends on your library, so Optimizearr shows your own numbers: **Estimate** before the first apply, **Upgrades**
and the Status tile after (old file minus new; files that grew count too), the weekly report, and **Storage** by GB
per hour.

**An example, not a promise.** A two-hour 1080p film held as a 10 GB x264 Bluray encode is often 4 to 6 GB as a
careful x265 encode, so 4 to 6 GB back once the search finds one. Big, good x264 encodes and lossless audio are kept
unless a top x265 encode turns up, so some titles never shrink. Nothing is re-encoded, so the total grows over weeks.
While a torrent still seeds the old file, both copies take space.

## How it's built

Optimizearr is written with heavy AI assistance (Claude), directed and reviewed by its maintainer, and runs every
night on the maintainer's own Unraid server. What keeps that honest:

- **About 14,000 offline tests** run on every change, and CI won't publish an image if one fails.
- **Live tests**, run by hand before a release, send each torrent-client write and its Undo to real Transmission,
  Deluge, rTorrent and qBittorrent. The Jellyfin and Emby date fix was tried once on a real server of each. NZBGet and
  Lidarr have only met made-up answers.
- **Every write is listed** in [docs/write-gates.md](docs/write-gates.md): its exact request, its gate in code, its
  confirm page, its journal entry and its Undo. Each client refuses any request that isn't one of those shapes.
- **Mutation tests** break each safety check on purpose and make sure a test catches it: 84 mutation-&#8288;kill tests
  fail if one guard line is removed or loosened.
- **Fail closed:** when something can't be read or checked, it does nothing and says why.
- **Config as code:** JSON Schemas, every config save kept for roll back, and
  90 CLI commands, each with `--only <library>` (and `--json` on explain, import, why-not and simulate)
  ([commands](docs/commands.md#for-power-users)).

Found something that looks wrong? Open an issue; for anything security-related, use GitHub's private reporting
([SECURITY.md](SECURITY.md)).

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
    <td valign="top"><a href="docs/install.md">Install</a><br><a href="docs/install-truenas.md">TrueNAS</a><br><a href="docs/kubernetes.md">Kubernetes</a><br><a href="docs/switching.md">Switching</a><br><a href="docs/import.md">Import</a><br><a href="docs/integrations.md">Integrations</a><br><a href="docs/https.md">HTTPS</a><br><a href="docs/notifications.md">Notifications</a><br><a href="docs/cloudflare.md">Cloudflare</a></td>
    <td valign="top"><a href="docs/status-page.md">Status&nbsp;page</a><br><a href="docs/upgrade-search.md">Upgrade&nbsp;search</a><br><a href="docs/queue-cleaning.md">Queue&nbsp;cleaning</a><br><a href="docs/download-clients.md">Download&nbsp;clients</a><br><a href="docs/storage.md">Storage</a><br><a href="docs/leaving-soon.md">Leaving&nbsp;Soon</a><br><a href="docs/trends.md">Trends</a><br><a href="docs/dashboards.md">Dashboards</a></td>
  </tr>
  <tr><th align="left" colspan="2">Reference</th></tr>
  <tr><td colspan="2"><a href="docs/tiers.md">Ranks</a> · <a href="docs/profiles.md">Profiles</a> · <a href="docs/why-not.md">Why&nbsp;not&nbsp;and&nbsp;the&nbsp;naming&nbsp;fix</a> · <a href="docs/diagnostics.md">Diagnostics</a> · <a href="docs/safety.md">Safety&nbsp;and&nbsp;undo</a> · <a href="docs/write-gates.md">Write&nbsp;gates</a> · <a href="docs/commands.md">Commands</a> · <a href="docs/FAQ.md">FAQ</a> · <a href="docs/glossary.md">Glossary</a> · <a href="docs/compare.md">Compared</a> · <a href="docs/sonarr-v5.md">Sonarr&nbsp;v5</a> · <a href="CHANGELOG.md">Changelog</a></td></tr>
</table>

## Support the project

Optimizearr is free and MIT licensed. If it saves you disk space or a bad upgrade:

<p>
  <a href="https://buymeacoffee.com/brahhhndon"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black&style=for-the-badge"></a>
  <a href="https://thanks.dev/u/gh/brahhhndon"><img alt="thanks.dev" src="https://img.shields.io/badge/thanks.dev-000000?style=for-the-badge"></a>
</p>

- **Bugs and ideas.** [Issues](https://github.com/brahhhndon/optimizearr/issues); **System → Tasks and logs → About and support →
  Support bundle** builds a redacted .zip (read it before you share it).
- **A fix.** See [CONTRIBUTING.md](CONTRIBUTING.md).
- **A security problem.** Report it privately, as [SECURITY.md](SECURITY.md) explains.

## License and credits

MIT; see [LICENSE](LICENSE). Group lists and regexes are adapted in part from [TRaSH Guides](https://trash-guides.info)
(MIT), and the Profilarr export follows [Dictionarry](https://dictionarry.dev)'s schema (MIT). Full attributions are in
[NOTICE](NOTICE). Not affiliated with Radarr, Sonarr, Plex, Jellyfin, Emby or any indexer.
