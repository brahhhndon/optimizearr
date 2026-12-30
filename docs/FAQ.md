# FAQ

Questions about fit and switching. For what Optimizearr does that its alternatives don't, start with the README's
"What it replaces" table, or the side-by-side matrix in [compare.md](compare.md).

**On this page**

- **Switching from other tools**
  - [Do I need Optimizearr itself, or can I use Recyclarr/Configarr?](#do-i-need-optimizearr-itself-or-can-i-use-recyclarrconfigarr)
  - [How do I point Recyclarr at this repo?](#how-do-i-point-recyclarr-at-this-repo)
  - [I use Profilarr.](#i-use-profilarr)
  - [I use Cleanuparr, Decluttarr or Swaparr.](#i-use-cleanuparr-decluttarr-or-swaparr)
  - [Queue says "marked failed … by another tool or by hand". Which tool?](#queue-says-marked-failed--by-another-tool-or-by-hand-which-tool)
  - [I use TRaSH Guides with Recyclarr (or Configarr, Profilarr or Notifiarr). How do I switch?](#i-use-trash-guides-with-recyclarr-or-configarr-profilarr-or-notifiarr-how-do-i-switch)
  - [Migrating from Huntarr?](#migrating-from-huntarr)
  - [Can I use only the upgrade search, and keep Recyclarr or Profilarr for formats?](#can-i-use-only-the-upgrade-search-and-keep-recyclarr-or-profilarr-for-formats)
  - [How does it compare with the tools it replaces?](#how-does-it-compare-with-the-tools-it-replaces)
  - [Does it replace Tdarr or Unmanic?](#does-it-replace-tdarr-or-unmanic)
  - [Does it help with Cloudflare-protected indexers?](#does-it-help-with-cloudflare-protected-indexers)
- **Using it**
  - [Where did my disk space go?](#where-did-my-disk-space-go)
  - [The page says something I don't understand.](#the-page-says-something-i-dont-understand)
  - [How do I know it's working?](#how-do-i-know-its-working)
  - [I use Jellyfin or Emby, not Plex.](#i-use-jellyfin-or-emby-not-plex)
  - [How do I update, go back a version, or remove it?](#how-do-i-update-go-back-a-version-or-remove-it)
  - [I lost the password.](#i-lost-the-password)
- **When something goes wrong**
  - [Why does Radarr or Sonarr grab the same release again?](#why-does-radarr-or-sonarr-grab-the-same-release-again)
  - [Why isn't it searching or upgrading this title?](#why-isnt-it-searching-or-upgrading-this-title)
  - [I get `.exe` files instead of the episode.](#i-get-exe-files-instead-of-the-episode)
  - [Can it take a season pack when I already have some episodes?](#can-it-take-a-season-pack-when-i-already-have-some-episodes)
  - [I deleted a file and it was downloaded again.](#i-deleted-a-file-and-it-was-downloaded-again)
  - [I deleted a file and got no space back.](#i-deleted-a-file-and-got-no-space-back)
  - [Can it upgrade only when the new file is really better?](#can-it-upgrade-only-when-the-new-file-is-really-better)
- [Small things that save you hours](#small-things-that-save-you-hours)
- **On purpose**
  - [What doesn't it do, on purpose?](#what-doesnt-it-do-on-purpose)
- **Ranks and formats**
  - [How do I change the ranks?](#how-do-i-change-the-ranks)
  - [Can I add a format of my own?](#can-i-add-a-format-of-my-own)
  - [What is `trash_scores`?](#what-is-trash_scores)
  - [HolyArrs?](#holyarrs)
- **4K, anime and other libraries**
  - [4K, Dolby Vision, HDR?](#4k-dolby-vision-hdr)
  - [Can I keep two versions of one title, such as 4K and 1080p, or theatrical and extended?](#can-i-keep-two-versions-of-one-title-such-as-4k-and-1080p-or-theatrical-and-extended)
  - [Anime?](#anime)
  - [Kids, documentaries, remuxes, music videos?](#kids-documentaries-remuxes-music-videos)
  - [My library is mostly non-English, or I want dual-audio releases.](#my-library-is-mostly-non-english-or-i-want-dual-audio-releases)
  - [Can it show what I don't have in my language, and find it?](#can-it-show-what-i-dont-have-in-my-language-and-find-it)
  - [Sonarr v5?](#sonarr-v5)
  - [My TV/player can't pass through TrueHD or DTS-HD.](#my-tvplayer-cant-pass-through-truehd-or-dts-hd)
- **Help**
  - [Can a friend's AI run this for me?](#can-a-friends-ai-run-this-for-me)

## Switching from other tools

### Do I need Optimizearr itself, or can I use Recyclarr/Configarr?

For the formats and scores alone, either works: `tools/generate.py` writes both snippets. Lossless, Keep and Efficient profile
moves, size floors, the naming fix, queue review and the gated upgrade search exist only in Optimizearr (its command-line tool
is `arrtool.py`).

**Don't let both write formats to the same Radarr or Sonarr.** `LQ`, `LQ (Release Title)` and `Repack/Proper` have TRaSH's own
names, Recyclarr takes over a format it finds by name, and a format's conditions count in every profile of that app. `drift`
shows it when it happens.

Different apps are fine (Recyclarr for one Radarr, Optimizearr for another), and so is a **Language guards only** library, which
adds a few formats of its own names beside your tool's.

### How do I point Recyclarr at this repo?

Give it a folder. Recyclarr also takes whole guide repositories, but those need a `metadata.json` this repo doesn't have.

1. Copy `dist/docs/json/radarr/cf` (and `dist/docs/json/sonarr/cf`) to a folder Recyclarr can read, such as
   `/config/optimizearr/radarr/cf`.
2. Add it to Recyclarr's `settings.yml`, one entry per app:

   ```yaml
   resource_providers:
     - name: optimizearr-radarr
       type: custom-formats
       service: radarr
       path: /config/optimizearr/radarr/cf
   ```

3. Paste `dist/recyclarr/<app>.yml` into your config. Copy the folder again after an update.

These lines follow [Recyclarr's documentation](https://recyclarr.dev/reference/settings/resource-providers/); run its
preview first.

If your version can't add sources, use Configarr, which takes the definitions inline.

### I use Profilarr.

`tools/generate.py` writes `dist/profilarr/`, a Profilarr v2 database. Copy it into a repository of its own and add that in Profilarr ([install.md](install.md#only-the-formats-recyclarr-configarr-or-profilarr)). As with Recyclarr, don't let Profilarr and arrtool manage the same format. There is no import: Profilarr's profiles live in its own database. Stop Profilarr syncing the profiles you put in `score_profiles`; for its other formats, choose on **Changes to apply** what happens to each ([switching.md](switching.md#profilarr), and the TRaSH answer below).

### I use Cleanuparr, Decluttarr or Swaparr.

Queue cleaning (`queue-clean`) does the same job: it sorts stuck downloads (malware, fake, not an upgrade, failed import, stalled, slow, needs you) and removes them with strikes, minimum ages and a safety stop per run. It is report-only until you turn it on, never deletes Usenet files, and keeps cross-seeded torrents in the client. Run one queue cleaner, not two: [switching.md](switching.md) has the order for each tool. See also [commands.md](commands.md) and [download-clients.md](download-clients.md).

### Queue says "marked failed … by another tool or by hand". Which tool?

Open **Apps → Recommendations** (the grab loop row links there). It lists the other tools it recognizes from what
Optimizearr already reads (each arr's connections, Look for apps, the warnings on Queue and To fix), with:

- what the tool is
- which warnings it can cause, marked "seen now" when one was seen in the last day (else when it was last seen)
- what turning it off would change
- how to turn it off, in that tool's own settings (Optimizearr never changes another app)

If you keep the tool on purpose, press **This is mine, stop telling me** on its card
([queue-cleaning.md](queue-cleaning.md#another-tool-marks-downloads-failed)).

### I use TRaSH Guides with Recyclarr (or Configarr, Profilarr or Notifiarr). How do I switch?

Nothing changes until you apply a plan, so start by looking:

1. Install it and go through the setup wizard once. Every library starts **Read only** (`"mode": "protect"` in the config):
   leave it so and Save. A Read only library is never in a plan.
2. Look at one library first. On **Settings → Libraries** set its Mode to **Managed** and press **Save…**. Nothing in Radarr or
   Sonarr changes until you apply a plan. Then open **Changes to apply** and press **Run plan**. The plan lists every format it would create
   or change, and every profile score it would set. Your own formats stay: none is renamed, rewritten or deleted (only
   *Delete formats this tool didn't build*, off as shipped, deletes any). One of yours that does the same job as one of
   Optimizearr's (TRaSH's WEB Tier 01-03, usually) is set to 0, so its points don't count twice. **Whose formats** on
   Changes names each one, with **Keep it scored as it is**. Leaving Managed puts your scores back.
   To go back, press **Discard staged changes…** on Changes, or set the library to **Read only** again.
   To see how your files would rank, open the setup wizard, pick Managed (step 3) and a profile (step 4), and read "What this
   means for your files" on Review. Leave with **Not now**: your picks stay in the wizard, and no setting is saved.
3. Turn off the other tool's scores for those profiles. Its formats may stay. In Recyclarr also turn off
   `reset_unmatched_scores` there: it sets Optimizearr's scores to 0. If both keep
   writing, `drift` reports the same change coming back and names "another tool" as the likely cause.
   An update's own changes are never counted as that.
4. Read the plan, then press **Apply** for that one library and leave the rest Read only. Apply saves a backup of it first (`arrtool.py backup` takes one by hand). Wait for the config check to pass, then do the next library.
   From a terminal, `plan` reads the saved settings, not the staged ones: it shows this library once it is applied
   (in a container, see [install.md](install.md#the-naming-fix-in-a-container)).

Apply itself deletes, moves and downloads no media file. From then on Radarr's and Sonarr's own RSS grabs follow the new scores (and **Upgrades Allowed** is on for the profiles you picked), so do the naming fix soon after; the upgrade search replaces files only once you turn it on.

Settings → Import settings can read your `recyclarr.yml` or Configarr `config.yml` first, for the profiles and sizes
([switching.md](switching.md#recyclarr--configarr)).

Stop Recyclarr syncing a library before you make it Managed, or the two will fight. Your TRaSH formats that
Optimizearr doesn't build are left as they are unless you choose otherwise, but in a profile the ladder scores their
points add to or take away from the ladder's, so a release can be counted twice. After **Run plan**, **Changes to apply → Optional:
formats you didn't build** lists each one with what it does, its library and score, the recommended button first
(**Keep it scored as it is** or **Stop scoring it**: 0 in those profiles, shown in the plan before you Apply), and
what it matches in its **Details**; not choosing leaves it as it is, and **Use all N recommendations**
stages every recommended choice at once. A format that ranks release groups
or codecs on its own does the ladder's job twice: stop scoring it. One that pushes x265 down is not safe to leave:
TRaSH's `x265 (HD)` at -10,000 outweighs every x265 rank, so no x265 release is ever grabbed. The page recommends
**Stop scoring it**, the plan marks it `!!`, and the config check passes with a warning while it stays. One tied to
some titles, one that only pushes other
releases down, or one you added for something else (IMAX, a streaming service, Repack) is safe to keep. A format of
yours that does the same job as one of Optimizearr's is under **Whose formats** instead: the plan sets it to 0, and
**Keep it scored as it is** keeps its points beside ours. In the config these are the library's
`keep_formats` and `zero_formats` lists. To have Optimizearr manage a format of your own instead, write it in the
library's `custom_formats` (name, score, and conditions in the arr's export shape; see below). Going back is **Undo
an apply → Restore…** on **Changes to apply** ([install.md](install.md#undoing-and-uninstalling)).

### Migrating from Huntarr?

Huntarr's repository was taken down in February 2026, after a public security review reported that its settings
endpoint gave out the stored arr API keys without a login. If you ran it, rotate the API key of every arr it held (Settings → General → Security → API Key in each arr), then save the new
keys on Optimizearr's Settings → Keys, and remove the Huntarr container.

Its settings come over with Settings → Import settings → Huntarr (`radarr.json` / `sonarr.json` from 6.x, NewtArr or
NeutArr, or `huntarr.db` from 9.x). Keys in those files are dropped while they are read. The steps are in
[switching.md](switching.md#huntarr-newtarr-neutarr). Huntarr2 comes over the same way: Settings → Import settings
→ Huntarr with its `huntarr2.db` ([switching.md](switching.md#huntarr2)).

The upgrade search (`sweep`) does Huntarr's job: missing and cutoff-unmet titles, a few each run, watched titles
first. It stays off until the config check passes. Turn it on with Settings → Schedule after the plan is applied, the config check has passed and, for a Managed library, Setup's naming and x264 steps are done. Its pause guards (queue, disk, mover, parity, indexer limits) are listed on the status page.
Run one upgrade search, not two.

### Can I use only the upgrade search, and keep Recyclarr or Profilarr for formats?

Yes. Leave those libraries Read only (`"mode": "protect"` in the config: Optimizearr then writes no format, profile or
setting there) and tick **Upgrade search** for each on **Settings → Libraries → Read only libraries: what may still
reach them** (a red confirm page asks first). That writes `sweep.protected_libraries`, the same as this in
`instances.json`:

```json
"sweep": {"protected_libraries": ["radarr", "sonarr"]}
```

The upgrade search then searches their Missing and Cutoff Unmet lists with the arr's own search, scored by the formats you
already have, under the same safety checks (queue, disk, mover, parity, indexer limits, daily caps). It sends only search
commands there: no refresh, no grab, no change of any kind. The x264 and cf_score lanes stay off, because they rank
files by this tool's ranks. Those two lists go by quality, never by score: a file at its
cutoff quality with a low score is on neither. To search those too, set a number for the library under **Your own
scores** on Settings → Schedule ([how it works](upgrade-search.md)); it is off until you do. The config check has nothing to check on a Read only library, so with every library Read only
it passes at once and the upgrade search can be turned on from Settings → Schedule.

### How does it compare with the tools it replaces?

Each of those does one job, and most do that job with more options than Optimizearr. What Optimizearr adds:

- one config, one login and one page for all of them, for Radarr and Sonarr only
- jobs that know about each other: the upgrade search waits while the queue is full, and the queue cleaner never removes what
  a cross-seed still needs
- the same safety rules everywhere: report-only until you turn a job on, and deleting a library file only as a capped button
  you press

[compare.md](compare.md) has it row by row, and [where another tool is the better
fit](compare.md#where-another-tool-is-the-better-fit). [switching.md](switching.md) says how to switch, tool by tool, and
[import.md](import.md) what each importer maps. An import drops every key and password in the other tool's file and never shows
or keeps one.

Whatever you switch, use the same order: import, check the report, turn the old tool's job off, and only then turn
Optimizearr's on. Two tools on one job fight. Keep qbit_manage for share limits and orphan clean-up only, and don't let both
remove torrents.

### Does it replace Tdarr or Unmanic?

For 1080p x264 files, often: the upgrade search's x264 lane fetches an x265 encode from a careful group instead of re-encoding
your file. It costs no CPU or GPU time, and the new file is imported (and hardlinked) like any other download; a file re-encoded in
place stops being a hardlink of the torrent you seed, so the disk holds both. Run **Estimate** (`simulate`) first to see roughly
how many GB it could free ([trends.md](trends.md)).

It can't help with a title no good group has encoded in x265, with 4K or remuxes you want shrunk, or with audio. Keep Tdarr for
those, and point it away from files you are still seeding.

### Does it help with Cloudflare-protected indexers?

Only alongside a solver (Byparr or FlareSolverr). Its cookie cache sits between Prowlarr and the solver, so each site
is solved once and its cookies reused, instead of a fresh browser for every search: [cloudflare.md](cloudflare.md).

## Using it

### Where did my disk space go?

**Storage** lists the biggest files and the most GB per hour, the same title kept in two libraries, and the quarantine.
**To fix → Storage ideas** has files stored twice instead of hardlinked (with the reason) and video files no arr knows, each marked as a second copy,
not matched to its title, or in no app (it may be your only copy):
[storage.md](storage.md).

### The page says something I don't understand.

[diagnostics.md](diagnostics.md#what-the-page-says-and-what-to-do) lists the messages a newcomer meets (a refused
key, "It didn't answer", a failed config check, an out-of-date plan, a lost password), what each means and what to do.
The words are in the [glossary](glossary.md).

### How do I know it's working?

**Trends** shows the x265 share rising and the upgrade backlog shrinking with an ETA; **Upgrades** the space each
import saved; the weekly report sums up the week: [trends.md](trends.md). Everything it wrote is on the Activity log
([safety.md](safety.md)).

### I use Jellyfin or Emby, not Plex.

Everything that uses a media server works with Jellyfin and Emby too: the media check, Recently Added kept in order
after upgrades, watch history for the upgrade search and storage ideas, and Leaving Soon with its collection, delete
after the grace period, Undo and every rule. Set the server up on Settings → Integrations, then pick each library's
server and library on Settings → Rules → Leaving Soon (with only one media server, it is the default). Each user's
own played state counts, for every user the key can see; no Tautulli is needed. Labels are the server's tags, and
playlists are every user's. The one Plex-only part is pinning the Leaving Soon collection to Home (`plex_promote`):
Jellyfin and Emby have no pinning this tool can set. See [integrations.md](integrations.md#jellyfin-and-emby).

### How do I update, go back a version, or remove it?

[Updating](install.md#updating), [going back a version](install.md#going-back-a-version) and
[uninstalling](install.md#undoing-and-uninstalling), with what to undo before you delete the container.

### I lost the password.

Five steps put a new one in place: [Lost the password](status-page.md#lost-the-password).

## When something goes wrong

### Why does Radarr or Sonarr grab the same release again?

Most often the file on disk scores lower than its release did, because its name lost the codec or the group. The
**Naming fix** (Mis-scored files) ends that, and **Upgrades** lists the titles that loop:
[upgrade-search.md](upgrade-search.md).

### Why isn't it searching or upgrading this title?

Open the title's page or run `why-not`: it names the rule that holds the title back
([why-not.md](why-not.md)).

### I get `.exe` files instead of the episode.

**Queue** lists them as *malware* on the next check and, once you let it remove, takes them out
([queue-cleaning.md](queue-cleaning.md)). If the same fake comes back, turn on **Reject Blocklisted Torrent Hashes** for that
indexer (a fix on **Apps**).

### Can it take a season pack when I already have some episodes?

Only for a season where some episodes are being skipped: it then tries a [pack first](upgrade-search.md). For old,
finished seasons Sonarr has its own setting on each indexer, *Maximum Single Episode Age*: past that age it takes only
packs.

### I deleted a file and it was downloaded again.

The title was still monitored, so Radarr or Sonarr looked for it again. Turn on *Unmonitor Deleted Movies* or *Unmonitor
Deleted Episodes* there (Settings → Media Management), or unmonitor the title before you delete.

### I deleted a file and got no space back.

A torrent still uses the same data, or the file went to the app's Recycle Bin. Leaving Soon's confirm page says which
([leaving-soon.md](leaving-soon.md#delete-after-the-grace-period)).

### Can it upgrade only when the new file is really better?

Yes. On the default ladder a new file must score at least 100 points more than yours; another streaming
service alone doesn't reach that. Change the step per library: [profiles.md](profiles.md).

## Small things that save you hours

**Downloads and indexers**

- **A Cloudflare cookie cache.** Point Prowlarr's FlareSolverr proxy at port 8191 and each site is solved once, not on
  every search; a site whose fresh cookies are rejected stops being cached. Off until you set `cloudflare.proxy`; while
  the container is down, point Prowlarr back at the solver ([how](cloudflare.md)).
- **Torrent buttons for the client you already run.** qBittorrent, Transmission, Deluge and rTorrent, each switched
  on from its own card. What a client can't do is left out, not faked: no categories in Transmission, no tags in Deluge
  or rTorrent; rTorrent has no seed limits and removes files only into the quarantine
  ([each client](download-clients.md#the-torrent-buttons-in-each-client)).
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
- **A restart doesn't lose a night.** Reports that only read, weekly ones too, run once at start when they were
  missed while it was down.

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

## On purpose

### What doesn't it do, on purpose?

These are design choices, not missing features:

- **No scheduled deletes of library files.** Deleting a library file or a quarantined file is a button you press,
  behind a confirm page, capped per press. The one scheduled removal is queue cleaning once you set its `apply`: it
  removes stuck downloads, and a public torrent's files unless you turn **Removing torrents from the client** off
  (never Usenet data, a private torrent or a cross-seed's shared files). Other scheduled jobs only tag, pause or start
  torrents, move a category, put a date back, fix a file's quality label or name, keep the Leaving Soon collection,
  send a Refresh or search, and each one is off until you turn it on.
- **Nothing applied from the network on its own.** The tiers and malware patterns ship in the image and change by
  a reviewed release. `trash-watch` and `dict-watch` only report upstream changes; TRaSH profile templates are only
  staged for you to read and apply.
- **No Usenet deletes or blocklisting.** `usenet/complete` and `incomplete` are never touched, and a Usenet download is
  never blocklisted, because the arr's Remove Failed would then delete it.
- **Lidarr, Readarr and Whisparr are only read.** Two exceptions in Lidarr: its queue can be cleaned if you list it in
  `queue_clean.protected_libraries`, and **Import this edition…** on Queue, which you press yourself for one album. The torrent buttons work in qBittorrent, Transmission, Deluge and rTorrent, as far
  as each client's API allows ([each client](download-clients.md#the-torrent-buttons-in-each-client)); other torrent
  clients aren't read.
- **No poster overlays or countdown badges.** Kometa can draw them on the Leaving Soon collection.
- **Drag to rank and live updates need the page script.** With script on, the Ladder lets you drag a rank, and
  the sidebar and logs update as things happen and a page reloads itself once a job it waits on is done
  ([what the script adds](status-page.md#what-the-page-script-adds)).
  With script off, every page still works. Pages keep their timed refresh, so they reload on their own as before.
- **No cloud relay or chat bot.** Alerts go only to the targets you configure.
- **No cross-seed injection.** It keeps cross-seeds safe; run cross-seed itself for that. With
  `cross_seed.trigger_after_upgrade` on, it asks your cross-seed to search after an upgrade it caused (one info
  hash at a time, capped per hour).

## Ranks and formats

### How do I change the ranks?

The shipped tiers are one person's taste in encoders: x265 first, the best encoders, still small. Change them for your own
server, not in `data/tiers.json`.

**To change a score,** set `score_overrides` per library in `config/instances.json`:

- On a Managed library the keys are the score keys of `data/tiers.json` `scores` (listed in [tiers.md](tiers.md)), not format
  names: `"score_overrides": {"tigole": 2900, "av1": -750}`.
- On a 4K or anime pack library they are the pack's format names (`{"DV (w/o HDR fallback)": 0}`) and the language-guard keys.
- An unknown key stops the config from loading and lists the keys that work. `verify` fails if an override breaks a block, lets
  a tie-breaker re-download on its own or lifts an x264 format to Tier 6.

**To move a group to another rank,** open the page's **What if** (or run `arrtool.py what-if --move GROUP=TIER`) to see how your
files and recent grabs would score, then stage the move there. It goes live only through **Run plan → Apply** on **Changes to
apply**.

The Keep, Efficient and Lossless variants change it per title. The group lists and reasoning are in [tiers.md](tiers.md); a real
regex bug is fixed as CONTRIBUTING.md, "Fixing a tier or regex", says.

### Can I add a format of my own?

Yes, on a Managed or Language guards only library, with `custom_formats` in `config/instances.json`. Paste the conditions from the
arr's own **Export** of a format, and give one score (set in every profile the library scores):

```json
"custom_formats": [{"name": "My IMAX", "score": 20, "specifications": [
  {"name": "IMAX", "implementation": "ReleaseTitleSpecification", "negate": false, "required": true,
   "fields": [{"name": "value", "value": "\\bIMAX\\b"}]}]}]
```

The plan (Run plan on Changes to apply) shows it being created (or updated, if a format of that name is already there),
Apply writes it and the config check (`verify`) checks its score. Keep scores small: together your formats count as one more bonus, and the config check fails if they could
lift a release over the next rank. Taking one out of the config never deletes it from the arr.

### What is `trash_scores`?

These are named score sets: `default`, plus one per profile variant (`lossless`, `keep`, `efficient`). Tools that read TRaSH JSON can pick a set by name. The Recyclarr snippet writes explicit scores, so it doesn't depend on that.

### HolyArrs?

HolyArrs is a separate, opinionated full stack. Optimizearr never writes to it: it answers `/system/status` as Radarr or Sonarr,
but it names itself there and doesn't apply formats the same way. So the check (`doctor`) says "HolyArrs is not supported" and
every write is refused (reads still work), whatever `allow_untested_arr_versions` says.

You can still import the generated CF JSON into it by hand:

- Long group regexes are split into conditions of 900 characters or fewer where the meaning allows it: OR-able positive
  conditions, and negated required ones. The one that can't be split, the required `Group` condition of `x265 Bluray source`,
  is 774 characters for Radarr and 782 for Sonarr today, under the limit, so nothing is split there.
- The largest format is Sonarr's `Streaming service: Hulu (penalty)` with 233 conditions. `generate.py` warns when a format has
  more than 240 conditions (some importers reject one near 250) or a regex is over 1000 characters; today's dist has neither.
- If your tool rejects a format, split it into one format per tier with the same score.

## 4K, anime and other libraries

### 4K, Dolby Vision, HDR?

The 1080p ladder is for 1080p SDR, and it refuses every HDR and Dolby Vision release, at any resolution. So in a Managed library
a 4K quality profile (its qualities are all 2160p, or it is named so) is left alone unless you tick it, and the plan says so when
it carries scores. Tick one and the plan warns you. If a version before 1.1.3 already scored yours, nothing is put back: set
`HDR/DV (block)` to 0 in that profile to take HDR again.

Best is to keep 4K in its own instance:

- **Read only** (`"mode": "protect"`), or
- **Managed (4K)** (`"mode": "addon"` with the opt-in `"pack": "uhd"`): TRaSH's 2160p formats, which are Remux/UHD Bluray/WEB
  tiers, DV, HDR10+, HDR, HLG, IMAX Enhanced and Atmos.

The setup wizard's step 3 and Settings → Libraries offer Managed (4K) on a 4K library and suggest it there; the 4K pack is refused
on a library that isn't 4K (its name, a 2160p profile or `"uhd": true` says so). Its profiles must allow a 2160p quality, or
nothing is scored (the plan warns). See [tiers.md](tiers.md#4k-and-anime-packs-opt-in).

### Can I keep two versions of one title, such as 4K and 1080p, or theatrical and extended?

Not in one Radarr or Sonarr: each keeps one file per movie or episode. It is the most-voted feature request in both
apps, and it belongs to the arrs, so Optimizearr doesn't try to work around it. What works today is a second
instance beside the first (a sibling): a `radarr-4k` next to `radarr`, each with its own root folder, download
category and quality profiles. Seerr can send 4K requests to the 4K one.

Optimizearr then keeps the two apart and in step:

- **Add the sibling as its own library.** `config/examples/extra-libraries.json` has ready entries: `protect`
  (only reads), rename-only (`"rename": true`), or `"mode": "addon"` with `"pack": "uhd"` for TRaSH's 4K formats. The
  1080p ladder never touches a 4K library. For a second 1080p cut (extended editions), copy the main library's entry and
  give it its own name, URL and key variable.
- **Apps** compares each library with others of its kind (Radarr, Radarr 4K, Sonarr, Sonarr 4K) in the settings
  matrix and flags settings that differ between siblings. With the pair named in the Apps check's `pairs` setting (the `fleet` block), it
  lists titles that have a 4K file but no 1080p one, and the reverse.
  Titles are matched by TMDb (movies) or TVDb (series) id.
  A title not found that way is looked up again by IMDb id, folder name, then title and year.
  Each listed title says how the other library was looked up (**How these were looked up**).
  A title found only by those later steps, with a file, is not counted as missing. It is listed under **with the
  other copy under another entry**: the two entries have different ids, so one of them is probably matched to the
  wrong movie or series in its arr. Open both and fix the wrong one there.
- **Storage → Copies side by side** (`storage-audit`) lists every title kept in two libraries, with quality, codec,
  HDR, audio, size and score in columns. 4K copies next to 1080p ones are listed apart, as expected; any other copy
  is one to look at. For a movie, **Delete this copy…** there removes one copy through its arr (asks first); a
  series pair links to Sonarr, where a series is deleted.
- The upgrade search and the queue cleaner treat each instance as its own library, with its own safety checks and caps.

Keep, Efficient and Lossless are per-title policies for the one file a library keeps, not extra copies.

### Anime?

The 1080p ladder isn't tuned for it: its language guards would refuse dual audio and its codec rules 10-bit x264, both normal for
anime. Use a separate instance, one of two ways:

- **Managed (anime)** (`"mode": "addon"` and the opt-in `"pack": "anime"`): TRaSH's anime BD/web tiers, versions, LQ/raws blocks,
  Dual Audio and Uncensored as small bonuses. It is offered for any Radarr or Sonarr on the wizard's step 3 and Settings →
  Libraries, and suggested for one whose name says anime.
- TRaSH's anime profiles, with the instance Read only here.

On Sonarr, set each anime series' type to Anime (the `hygiene-audit` job lists those that aren't) and merge the qualities as
TRaSH's anime profile does. A library named anime made plain Managed on Settings → Libraries gets its language guards and codec
rules turned off (the setup wizard sets the guards from its Languages answer only).

### Kids, documentaries, remuxes, music videos?

There are only two packs (4K and anime); other kinds of library use the types that exist:

- **Kids or family:** Managed with the movie or tv ladder (the `radarr-family` and `sonarr-kids` templates in
  `config/examples/extra-libraries.json`), with `score_overrides` if you like.
- **Cartoons and old animation:** Managed with an own ladder (`sonarr-cartoons`, set in the config file).
- **Documentaries:** Managed or Language guards only.
- **Remux-only or collector libraries:** Read only or Language guards only (the ladder prefers small x265 encodes).
- **Music videos, concerts, sports:** Read only.
- **Foreign-language libraries:** Managed with the language guards off (next answer), or Read only.
- **An archive:** Read only (`radarr-archive`).

### My library is mostly non-English, or I want dual-audio releases.

Four guards assume an English library, and they're on by default: `Foreign dub (RU/UA)` (-10000),
`Dual audio (extra language)` (-3000), `Dual audio (English title)` (-10000) and `Not original language` (-10000). What they
refuse is dubs; dual-audio releases are refused or score far lower.

- **`Not original language` doesn't refuse a foreign film in its own language.** It matches only a release that names a language
  and has audio that isn't the title's original, so Korean audio on a Korean film scores fine (the setup wizard's **Mostly
  English** choice). That goes for `RUS` and `UKR` in a name too.
- **`Foreign dub (RU/UA)` doesn't ask for the title's language.** It refuses `MULTi` on every title, a French film too, because
  that word doesn't say which languages are in it (the anime pack takes it), and it refuses Russian letters and voice-over tags
  (`MVO`, `DVO`).
- **English beside the original is dual audio, not a dub:** a name that gives English a sound track of its own beside Japanese,
  Korean or Chinese (`Japanese.DDP5.1.English.DDP5.1`). The anime pack takes it; elsewhere it scores 3000 lower (4K: 2000). Any
  other language beside English still counts as a dub.

**To turn them off,** set `"features": {"language_guards": false}` on that library: the next plan stops building them and scores
any copy already in the arr 0 (kept, not deleted). The wizard's **I want dubs or dual-audio** choice does the same for its
Managed libraries. `Audio description` and the other blocks stay, and so do `Polish voice-over (block)`,
`Language code tag (not original)` and `AI dub (block)` while `language_blocks` is on.

That allows dubs, it doesn't prefer them: they get no extra points, so an upgrade can replace one with a better-scored English
copy. Use *Keep this copy* on a title whose dub you want to keep.

### Can it show what I don't have in my language, and find it?

It can show it. Choose a language per library on Settings → Libraries → **Your language**. After the next daily file
check, **Mis-scored files → Not in your language** lists the titles with no audio in it. It can't find it for you: a
search won't fetch a language by itself. Open the title and use Interactive Search to pick a copy by hand.

### Sonarr v5?

Set `decisions.season_pack_release_types` to `[3, 4]` so multi-season packs get the season-pack bonus. `doctor` warns when it sees v5 with `[3]`. A Sonarr 4 library in the same config is built without the 4 (Sonarr 4 has no multi-season release type and would refuse the format). Reads and writes work on v5 (tested live). Quality sizes live in each profile there, and the tool writes them per profile. See [sonarr-v5.md](sonarr-v5.md).

### My TV/player can't pass through TrueHD or DTS-HD.

That's a playback question. The policy still values lossless audio for the future, and the server transcodes in the meantime. If you never want lossless audio, don't enable the Lossless variant.

## Help

### Can a friend's AI run this for me?

Yes. That's what [AGENTS.md](../AGENTS.md) (the rules) and the [assistant guide](assistant-guide.md) (the steps) are for. It audits first (it only reads), shows you the plan, keeps your API keys in environment variables, and leaves every destructive action to a button you press behind a confirm page.
