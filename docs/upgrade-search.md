# The upgrade search

Radarr and Sonarr only look for a better release when a new one shows up in an RSS feed. Titles you already have, or
that were released before you added them, are never searched again unless something asks. The upgrade search (the
`sweep` job) asks: a few titles at a time, all day, and only while it is safe to. It replaces Huntarr, Houndarr,
Rangarr and Upgradinatorr. Every setting is in [commands.md](commands.md#the-upgrade-search-sweep); this page is the
order to turn it on and the settings most people change.

## What it searches

Eight lanes, each with its own number of searches a day (`sweep.lanes`). Four **upgrade** lanes look for a better
copy of a file that is fine; three **fix** lanes look for a copy without a problem a report found; `own_score` goes by
your own scores (below). The fix lanes and `own_score` are off (0) until you give one searches a day: on **Settings →
Schedule**, on the upgrade search's row (*Wrong audio language*, *4K HDR fix*, *Broken files*; blank or 0 is off, up to
5,000), or in the config file. Turning one on from
off asks first on the Schedule's red confirm, like a job that changes things; raising, lowering or turning one off is
an ordinary save. Their searches count toward the same pace and caps as the rest (quiet hours, titles a batch,
`max_searches_per_day`). A title (a season, on Sonarr) is in one lane only, the first in this table that has it. So a
season another lane lists or rests is not in `missing`, even with an episode missing: Sonarr's own RSS still grabs it,
or search it yourself. A season the guards hold is the exception (1.1.8): its missing episodes are searched in
`missing`, by episode (see **Whose turn** below), and the held files are still left alone:

| Lane | Kind | What is in it | Default a day |
|---|---|---|---:|
| `x264` | upgrade | x264 files an x265 rank would replace | no lane cap |
| `cf_score` | upgrade | x265 files well below the best rank their profile can reach (at least `cf_score_min_gain`, 500, to gain), biggest gain first | 5 |
| `cutoff` | upgrade | the arr's own Cutoff Unmet list (e.g. 720p in a 1080p profile) | 2 |
| `missing` | upgrade | monitored, released, no file | 2 |
| `own_score` | your own scores | files that score under the number you set for their library, in libraries that keep their own custom formats (below) | 0 (off) |
| `language` | fix | files whose name marks a wrong audio language: a language guard (*Not original language*, *Dual audio*, *Foreign dub*, *Language code tag*, *Polish voice-over*) scores them below 0, so a right-language release scores higher | 0 (off) |
| `hdr` | fix | 4K files hdr-audit flagged (Dolby Vision with no HDR10 fallback, SDR at 2160p, generated HDR), on a profile that reaches 2160p and scores a clean HDR release higher | 0 (off) |
| `badfile` | fix | files the import check found broken (cut short, no sound, smaller video than its label, far too small), where the arr would take another copy (cutoff unmet, or a higher score it can reach) | 0 (off) |

On **Settings → Schedule**, the upgrade search's row has **Use recommended** (1.0.7): it fills in each fix lane's
searches a day from what it would search now (Upgrade search → Fix searches), at most 10 for `language` and 5 each for
`hdr` and `badfile`, and 0 for one with nothing to search. Nothing is saved until you press Save schedule… (turning a
lane on asks first). With no Managed 4K library the `hdr` lane is grayed: it would never search.

**The fix lanes only search**, like the others: never a delete, a blocklist or a queue change, and never on a Read only
library (`sweep.protected_libraries` gets the missing and cutoff lanes, and `own_score` where you set a number). They read the latest `import-check` and
`hdr-audit` reports, so they are only as fresh as those (daily and weekly). To fix lists the SDR and generated-HDR
files as notes, since the check can't tell whether an HDR release exists; the `hdr` lane still searches them when you
give it a share. A file a search can't fix is listed,
never searched, on **Upgrade search → Fix searches** with the reason; its title page has **Replace file…** (it
deletes that one file and searches again, and asks first):

- **language:** a file whose audio is wrong but whose *name* doesn't say so scores the same as a right-language copy,
  so the arr would grab nothing. A language guard the profile scores 0 is the same.
  The lane picks its titles only by the language guard in the file's name, and never searches a file whose audio
  the arr read passes the import check's own language rule (a foreign film in its own spoken language, for
  example), whatever its name scores.
- **hdr:** a profile that doesn't reach 2160p, or doesn't score a clean HDR release above this file.
- **badfile:** the arr counts the file as good as its profile wants (cutoff met, top score), so it won't take
  another copy of the same quality. The lane remembers the release it searched over (its stored release name, or its
  group and size). When the import after a grab is the same release again, or after 2 empty searches, the title
  rests 90 days and is listed as "the search didn't fix it".

A file that is also far below its profile's best rank is usually already in `cf_score` (or `x264`), which come first.

**Titles a search can't fix** (`sweep.skip_file_only`, off unless you tick it; 1.0.10). A file scored down by a format
only a stored file can carry (often your own format, such as one that marks `.mp4` files) looks like an upgrade, but the
copy a search brings scores the same again, so the title loops. `audit` lists these files (To fix → Suggestions). Tick
**skip titles a search can't fix** on **Settings → Schedule**, on the upgrade search's row (a plain confirm, like the
rest of that row), and the `x264` and `cf_score` lanes skip every title the last audit flagged:

- It reads audit's list (`file-only-penalty.json`) as it is and asks the arr nothing more (on Sonarr, one read of a
  series' episodes when a season goes pack first, below). `sweep --preview` and each
  run say how old the list is, and say plainly when it is more than 7 days old: run `audit` for a fresh one.
- The skipped titles are listed in `sweep --preview` with the reason, and all of them in `sweep-targets.csv`.
  That file has every title as the app gives it: a title that starts with `=`, `+`, `-` or `@` can be read as a formula
  by a spreadsheet program, so import that column as text.
  `why-not` gives the same reason.
- The list keeps 200 rows per library. When a library had more, the sweep says some flagged titles may not be
  skipped.
- With no list yet, or one that can't be read, nothing is skipped and the sweep says so. That is the safe side here:
  this setting only ever searches less, so without it the search runs as it did before.
- On Sonarr a season is skipped when every episode that makes it a target is flagged. When only some are, it goes
  **pack first**: the sweep runs the arr's interactive search for that season and grabs the best season pack the arr
  approves (with `decisions.sweep_min_tier`, only one at that rank or better). With no such pack it searches only the
  unflagged episodes, in one episode search; it never sends a season search for that season, because Sonarr would
  search each episode inside it and take the flagged one again. With `sweep_min_tier` set the episode search still
  runs when no pack reaches that rank, so the unflagged episodes don't wait; Sonarr may grab one of them below it.
  When the best pack is the release that all the season's files came from, nothing is grabbed and no episode is searched
  (1.3.0); with `sweep_min_tier` the same goes for a movie or a season. The result says so.
  The names `mid`, `midweb` and `trusted265` ask for the rank above them: a release of that very rank isn't taken. A
  season's search then grabs one release, and the season waits its usual 30 days.
  - A pack-first season can cost several searches (the interactive search, then one for each episode it searches), so it
    waits until `max_searches_per_hour` and `max_searches_per_day` have room for them all (see **Pace** below). Every
    guard runs first, and right before each send the sweep checks again that the setting is still on, the audit's list still flags the same files and
    the season's files haven't changed; if anything changed, it sends nothing and tries next run.
  - `sweep --preview` lists these seasons under "pack first" with the episodes it would search, and says it "checks
    for a season pack when it runs": a preview asks no indexer. `why-not` says the same.
  - When the audit's list can't be matched to the season's files or episodes (an older list without file ids, a
    flagged file replaced since, episodes that can't be read), the whole season is skipped and the reason is shown.
  - A grabbed pack has no undo, like any grab: the arr's own History and Blocklist. Nothing is deleted or blocklisted.
- Untick it and those titles are searched again from the next run.

The skip only stops the loop. To end it, lower or remove that format's score in the arr (often the cause is a
format you added yourself); the next audit then drops the title from the list.

The `x264` lane is unchanged by the size rules in 1.0.9: every x265 Tier 7 release still beats every x264 release and replaces every listed x264 file (a Tier 7 release with an edition tag it lacks is the one exception: an edition file is not swapped for a plain cut), and a big x264 file you own from an unknown group keeps Large x264 (2450). What changed is the other way round: a *new* big x264 Bluray release from an unknown group now scores about 1300, under every listed group, so the arr no longer grabs it over a better-ranked file ([tiers.md](tiers.md#how-size-and-unknown-groups-score-109)).
`sweep --preview` lists every lane, the fix lanes too while they are off (each row "off until you give it searches a
day"), and the files a search can't fix. The `search-report` job (05:45) puts the same on **Upgrade search**.

**Your own scores (`own_score`, 1.2.0).** For libraries that keep their own custom formats: Language guards only, 4K,
anime, and Read only libraries you listed for the upgrade search. Never a Managed library: it has the `x264` and
`cf_score` lanes. **Upgrade search → Files by your own scores** counts how many files score under a few round numbers,
how many are held and why, and how long one round takes. Counting searches nothing. To search, set a number for the
library and searches a day on **Settings → Schedule**, on the upgrade search's row (`sweep.own_score_under` and
`sweep.lanes.own_score`). Both are needed, and turning it on, or raising a number, asks first. A daily limit of its own
is a must here: `null` (no limit) is refused.

It searches the lowest score first and sends the same searches as the other lanes. A file is held, so that the same
release doesn't come in again and again, when:

- Radarr/Sonarr doesn't rename files, or its file name format has no `{Release Group}`;
- its release scored higher when it was grabbed than the file does now, unless that release would score no more today;
- it isn't known where the file came from and it was searched once already;
- the last round brought nothing that scores higher: it rests 90 days, and after a second such round until you press
  **Stop skipping**;
- the number is above the profile's until score, the profile gives no format a positive score, or its upgrades are off;
- one of the guards below holds it.

A season with a held file is searched two episodes at a time, so a season pack can't replace that file.

**Whose turn.** Within a lane, titles the search never searched go first, then the one it searched longest ago, so
every title gets a turn before any gets a second one. Among those the lane's own order counts (biggest gain, lowest
bitrate). Of the missing titles never searched, the newest release goes first (1.3.0). Once a day the oldest of them goes
before all the others, so new releases never shut the old ones out; with a share of 1 a day that is every second day.

A season with 3 or more missing episodes gets one season search. Sonarr may then also take a pack that scores above the
episodes you have, so a season holding files the guards protect is searched by episode instead, two at a time. The
next two follow a day later, until each has had its turn; then an episode rests `recheck_days` (30) like any title.
Your Skip of the season or the series covers its missing episodes too, and so does a rest after a loop. Every search
counts toward the same caps.

**Pace.** Every `sweep.pause` seconds (900, so every 15 minutes) it searches up to `sweep.batch` titles (5), taken
from the lanes until each lane's daily share is used. With the defaults that is at most 20 an hour. The x264 lane has
no daily share of its own, so `max_searches_per_hour` and `max_searches_per_day` are what hold it back. They count searches: a retry counts
again, a search of two episodes counts two (Sonarr searches each on its own), and on Sonarr 4 a season search for a
series of type Anime counts one for the season and one for each aired episode, because Sonarr sends that many. When
nothing is left to search, the next run starts after an hour.

- **A target that costs more than what is left** goes first as soon as older searches have aged out, within an hour for
  the hourly limit and a day for the daily one. In the first hour of its wait smaller ones use the room it can't. After
  that they go only when they don't delay it. When nothing fits beside it, Upgrade search says which title it makes room
  for. No limit is passed for it.
- **A target that can't be searched today** (its lane's daily share or the retry limit is used up, or its download queue
  can't be read) never makes others wait.
- **A target that costs more than a whole limit** (a season of 25 episodes with 20 searches an hour) holds up nobody. It
  is only searched when no other search counts against that limit. Until then Upgrade search names it, with the reason.

Right before each search the title's files are read again. When they changed since the run's list was made (you picked
a release meanwhile, say), it isn't searched until the next list.

With [Tautulli](integrations.md#tautulli), or without it Plex (1.3.0), or Jellyfin or Emby watch history, titles watched in the last 90 days go first and never-watched ones
last, among titles searched equally long ago. A title grabbed or searched recently waits. After 3 empty searches
(nothing was grabbed, or the download failed or never came) with no better copy in between, a title rests for a while and shows as
skipped. A better copy that comes in ends the rest. A search whose result isn't known, or that brought a copy that is no
better, changes nothing, and nor does one still without a known result after 15 days.
A title that looped (the upgrade report saw 2 or more imports that scored lower than the file they
replaced, or brought back a copy it had before) rests 90 days from its last import: To fix → Replaced with worse, or back and forth files it
as "rested: pick a release yourself if you care", unless its file is
clearly worse than a copy it had: then it counts there. **Stop skipping** wakes it, and the same loop never puts it back to
sleep; its title page says until when it rests, at the top and in **Why no upgrade?**.
Your own Skip always stands. A Read only library is searched only if you list it in `sweep.protected_libraries`, and then only in
the missing and cutoff lanes, and in `own_score` where you set a number. A title whose quality profile has **Upgrades Allowed** off is never searched (a search
couldn't replace its file). The plan turns it on for the profiles a Managed library scores, and for their Efficient and Lossless copies.
It scores a Keep, Efficient or Lossless copy of a profile named in `score_profiles` with that profile.
Keep copies stay off on purpose.

**What it never replaces (1.1.1).** The upgrade search never makes a library worse than you chose. A target is
held, listed but never searched, when its file is already at the profile's until score (but one under the quality its
profile wants is searched, in the `cutoff` lane: Radarr/Sonarr still takes a better quality; see
below), carries a block format
(-10000; not when the arr's own quality says SDTV or DVD, or the name says XviD or DivX: that block is certain; nor when every block is a name match, a low-quality group or a dub or audio-description tag), came from a release you picked by hand (Interactive Search) or a manual import, scores more than one tier
step lower than when it was grabbed (the scores moved, or the file isn't what its release name said; the drop
made by the low score of **Let the upgrade search replace…** doesn't count), or belongs to a title that is mostly one compact
group on a Standard profile. `sweep --preview` lists what would go first and every held target with its guard and the
counts (also in `state/sweep-preview.json`); `why-not` names the guard for one title. Each guard but the until score
can be turned off in the config (`sweep.respect_blocked`, `respect_handpicked`, `respect_score_drift`,
`respect_compact_collections`); that is yours alone to do. [commands.md](commands.md#the-upgrade-search-sweep) has the
details.

A file that reached its score but is under the quality its profile wants is searched since 1.2.9. Radarr and Sonarr look at
quality before score, so a 1080p file with a lower score may replace a good 720p one, also one with lossless sound or HDR.
**Keep** or **Skip** on a title prevents it. For a whole library there are two ticks on **Settings → Schedule**, on the
upgrade search's row, both off by default (1.2.9): **hold files with HDR** (`sweep.hold_hdr`) and **hold files with lossless
sound** (`sweep.hold_lossless`).

- Ticked, every search for a better file (Cutoff unmet, x264, low score, Your own scores) leaves the library's files with
  HDR, or with lossless sound, alone: also files it took before 1.2.9. A file whose picture or sound Radarr or Sonarr
  hasn't read yet is left alone too.
- In a season, one such file is enough. Its missing episodes are then searched one by one. In a season without missing
  episodes, Your own scores still looks for the other episodes, a few at a time and by episode. A release found for one
  episode can hold more than one, so it can still replace such a file of an episode beside it.
- What remains: Radarr and Sonarr can still take a release that comes by on its own. A search you start by hand and the
  fixes for a wrong language, poor 4K HDR and broken files can still replace such a file; in a season, also the files
  beside it.
- To fix → **Held by the upgrade search's guards** lists what they hold. **Let the upgrade search replace this…** doesn't
  lift them: untick the library, and the next run searches its files again.
- Optimizearr has no rename for a library. If you change a library's name in the config file, its ticks stay under the old
  name and hold nothing. The upgrade search's row and its log say so (1.2.10): tick the holds for the new name.
  To end this message, take the old name out of `sweep.hold_hdr` and `sweep.hold_lossless` in the config file.

To let one title through instead of turning a guard off for all of them, press **Let the upgrade search replace
this…** (Why not's target table, the title page's Diagnostics, or To fix → **Held by the upgrade search's guards**,
where the bar has **Allow upgrades for the ticked…**, 25 a press). Its amber confirm names the file(s) a
download could replace and the guards it lifts, for that title (or season) only: hand-picked, scored lower than when
it was grabbed, a compact collection. Never the until score or a block-scored file. Live-action titles the arr
grabbed in a compact group by itself (a season of Cobra Kai, say) are the usual case. The release lasts until the
title's files change: an upgrade, a new pick or a re-import is guarded again by itself. **Hold again** ends it sooner.
Only this tool's own `sweep-meta.json` changes. A running search takes a Skip, Stop skipping or an allow in before its
next search; a title you let through goes on its list at the next run.

## When it waits

The search waits (and says why on **Upgrade search**) while any safety check holds:

- **queue:** the download queue holds more than `sweep.max_queue` (25) downloads;
- **cache, mover, parity** (Unraid): the download pool is over `max_cache_pct` (75) full, the mover runs, or a
  parity check runs, or an array disk is disabled (another failed disk could lose files);
- **disk:** a root folder or the download pool is nearly full (`root_free_margin_gb`, `pool_margin_gb`);
- **the arrs and indexers:** a health error, a backup or update running, many searches already queued, half or more
  of a library's indexers backing off, Prowlarr near its query limit, Cloudflare backing off
  ([cloudflare.md](cloudflare.md));
- **your limits:** `quiet_hours`, `max_searches_per_hour`, `max_searches_per_day`. Every search that was sent counts, also
  one whose answer never came or made no sense. Three of those in a row end the run. A search you send from the page counts in
  both numbers too (1.3.1). When nobody can tell how many those were (their file in `state/journals` can't be read), the search
  waits and says so.

A Managed library that was empty at the last config check, and couldn't be tested, is left out until a check passes with a
title in it. The other libraries go on.

With a static connection (not Unraid) the cache, mover and parity checks don't run, because they read the Unraid
host; every other check above still does, plus any `sweep.disk_guards` you add.

## What the page says

**Upgrade search** gives its state in one word, the same in the pill, the answer line at the top, Tasks' row and
Status' tile:

| Word | What it means | Color |
|---|---|---|
| searching | it is searching now | green |
| between runs | the last run finished; it starts again by itself at the time shown | gray |
| quiet hours | your quiet hours; it goes on by itself when they end | gray |
| limit reached | the hourly or daily limit is used up; it goes on as older searches age out | gray |
| making room | a title that costs many searches waits until your limits have room for it; smaller ones go on beside it | gray |
| plan first | after an update, the plan that only reads runs first; the search starts after it, or an hour after the update | gray |
| waiting on a safety check | a check holds it (named: the download queue, the mover…); a cache, mover or parity check that isn't set up, or is set but can't be read (a missing mount), says so with its **Set up** button and won't clear by itself | amber |
| paused | the config check runs or a plan is being applied, or the settings file has an error | amber |
| stopping | it ends after its current batch, or pauses for an Apply and then starts again by itself | amber |
| held | the config check failed; or an update's own changes wait for your Apply; **What to do** follows the cause: a format or score differs → **Open Changes**, run the plan and Apply; a library didn't answer → **Open Apps**; a key isn't saved → **Settings → Keys**; the check stopped on an error → its log. It starts again once the check passes (the Tasks row links to the Config check row) | amber: it waits on purpose, nothing broke |
| error | it stopped on an error; it starts again after the next config check passes | red |
| stopped by you | you pressed **Stop upgrade search**; it starts again after the next nightly config check. With that check off, nothing starts it again until you turn it on (the page says so) | gray |
| off | it doesn't search until you turn it on on **Settings → Schedule** | gray |

A held search names every reason it waits: the first, then "It is also waiting on: …" for the rest. It never says
it goes on by itself while something holds it. When it hasn't searched for a day or more while on, the page says how
long (*No upgrade searches for 3 days*) and what holds it.

The config check stamps each part it checked: the tool, its data, your config, the overlay and your rank moves. When
one of them changes, the page says which (*the update changed the tool*, *the config changed*) and offers **Check
config again**. On a stale check the service holds the search with arrtool's own STOP line instead of starting it,
and after an update (only the tool or its data changed) it queues the config check by itself. arrtool's sweep
refuses on a stale check before it reads the libraries.

While it is held, stopped, paused or off, or waits on a check that isn't set up or can't be read, the page shows no
hit rate and no time estimate. Otherwise it says how many of its searches brought a better copy or a first one, but only
from 50 searches with a known result; before that it says it is too early, and how many there are. An empty Upgrade search log
says where to turn it on; the first lines appear after its first batch.

## Turning it on

1. **Finish Setup's naming and x264 steps first (a Managed library).** Do **Fix the file names**, then **Require x264
   in the name**. Until then the search may replace good files whose names lack the codec. Setup shows its **Turn on…**
   button only once both are done; **Settings → Schedule** warns with the same sentence but lets you go ahead. A
   library that is Read only or Language guards only has no such steps.
2. **Pass the Config check.** The upgrade search starts only after the config check passes for the config in use. Press
   **Check config** on **Status**, or let **Apply…** run it for you; with nothing to apply (every library Read only)
   it passes at once. A failed nightly check stops the search again until one passes.
3. **Check the safety checks.** **Upgrades → Upgrade search** lists each one; on Unraid, cache, mover and parity must
   say OK. If one says it can't be read, open **Settings → General → Safety checks**: each of the
   cache, mover and parity rows is either **Check it, reading:** a path or **This server has none (the search won't wait for it)**
   (a red confirm names what stops being checked). The Unraid template's paths are the other way to make one
   readable: its **Download cache pool** is `/host/cache` inside the container, its empty **Host /var/run** gives the
   mover check `/host/run/mover.pid`, and the parity check reads `/proc/mdstat`. Setup's **Safety checks working** step
   says which one is open.
   - *The cache row says "this path isn't a pool":* the path is an empty folder or a folder of the container's own
     file system, not a pool mounted there (the template's default `/mnt/cache` is an empty folder on a server whose
     pools have other names, e.g. `cache_dl`). The check waits on it like any check it can't read, and the
     save refuses such a path. The cache row lists the pools the container can see and, once the torrent check has
     read your torrent client's save paths, which pool downloads land on: put that pool's path in the template's
     **Download cache pool**.
   - *No parity (a pools-only server):* pick **This server has none** on the parity row.
   - *SSH connection:* set `sweep.cache_pool` to the download pool's path on the server (e.g. `"/mnt/downloads"`;
     `doctor` lists the pools).
   - *Not Unraid:* the cache, mover and parity checks show n/a; every other check above runs. Add `sweep.disk_guards`
     for a free-space floor on a path you choose.
   - For command-line users the page writes these keys: `connection.cache_pool`, `connection.mover_pid`,
     `connection.mdstat` and the `"cache"`, `"mover"` and `"parity"` entries of `sweep.skip_guards`.
4. **See what it would do.** **Upgrades → Upgrade search** shows the lanes, what is waiting and each safety check,
   with the search still off (from the daily `search-report`; **Check again** on Upgrade search, or **Run now** on Tasks, refreshes it). For a full dry run from a
   terminal: `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json sweep
   --preview` (`-u` is your PUID:PGID; on the command line, `python3 arrtool.py sweep --preview`). It searches nothing
   and saves nothing.
5. **Turn it on** on **Settings → Schedule** (Upgrade search; a danger confirm, because it writes on its own), or set `service.jobs.sweep.enabled: true`.
   Watch it for a week: **Upgrade search** shows its last searches, **Upgrades** what came in and what it saved, and
   **Trends** the backlog shrinking ([trends.md](trends.md)).

**Stop upgrade search** (on Upgrade search) ends it after the current batch. It starts again after the next nightly
**Config check** passes, so it is a pause until tomorrow. To turn it off, untick it on **Settings → Schedule**.
Nothing it already grabbed is undone.

You don't need to stop it to apply a plan: **Apply…** asks it to pause, waits up to 5 minutes for it, and it starts again
by itself once the config check passes. **Restore…** and the Naming fix still need it stopped.

**Not sure yet?** While it is off, **Upgrade search → Try 10 titles…** (1.3.0) names the ten titles that are first in line and, after you
confirm, searches each of them once, with every check and limit above. It stays off. The page then shows what each search brought, with
the sizes, and offers to turn it on or to try 10 more.

## The settings most people change

On the page, **Settings → Schedule → Upgrade search** has quiet hours, titles per batch, minutes between batches,
searches a day and GB to keep free. The rest are config keys in `instances.json` (Unraid: `/mnt/user/appdata/optimizearr/instances.json`;
the page picks up an edit within a minute, with no restart):

```json
"sweep": {
  "batch": 5,
  "pause": 900,
  "lanes": {"x264": 10, "cf_score": 5, "cutoff": 2, "missing": 2},
  "max_searches_per_hour": 20,
  "quiet_hours": "23:00-07:00",
  "exclude_tags": ["no-upgrade"],
  "release_grace_days": 7
}
```

- `batch` / `pause`: titles per batch (5) and seconds between batches (900). A bigger batch or a shorter pause
  searches more an hour; the caps below still hold.
- `lanes`: searches a day per lane (`null` = no lane cap, which `own_score` can't have, `0` = lane off; a whole number up
  to 5,000). It counts titles, on Sonarr seasons; a season can cost more than one search, and the caps below count
  those. **Upgrades**
  (each library's fold) hints at a change once a lane has 50 searches; the page names the lanes *x264 files*, *x265
  below its best rank*, *Cutoff unmet*, *Missing*, *Wrong audio language*, *4K HDR fix* and *Broken files*, and
  changes nothing itself. The fix lanes are off until you set them, for example `"language": 2, "badfile": 1`, here
  or on Settings → Schedule (which writes only those three keys and keeps the other lanes as written).
- `max_searches_per_hour` / `max_searches_per_day`: hard caps (0 = none). 20 an hour is polite for public indexers. A new
  install starts with 150 a day (from the example config); a config without the key has no cap.
  **Upgrade search → Caps** shows each beside what the upgrade search sent; its **Now** card names those sent from the page.
  They go by the server's clock. If it jumps ahead, by days even, the searches really sent in the last day still count, for a day or
  until the clock is right again (1.3.1). A search sent from the page while the clock ran ahead counts for one day from when it is right
  again, and for one more day when the date it was given comes. **One case stays open:** a server that starts while its clock
  is already more than a day ahead. Nothing on it says so, and one more day's number of searches can go out, once.
- `extra_searches_per_day` (1.3.0; 0 to 20, not set = 20, 0 = none): searches a day on top of the daily numbers of `cutoff`
  and `missing`, for both together. They go out only when no other lane has a title left, also none that waits for
  its lane's next day, and the two lanes' own numbers are used up. Only a lane whose number is the shipped 2, or not set, gets them: a number of your own stays its
  limit, and 0 stays off. `max_searches_per_day`, `max_searches_per_hour`, quiet hours, the indexers' limits, every pause and
  hold, Skip and Read only count for them as for any search. **Extra searches a day** on Settings → Schedule sets it and
  says how many were used; so does Upgrade search. They never use up the next day's own numbers.
- `max_gb_per_week` (1.3.0; off unless you set it): the search waits while searches grabbed this many GB or more in the last 7
  days. For a private tracker's ratio, or a line with a data cap. It counts by Radarr's and Sonarr's own histories, a season
  pack once: every grab of a search, also one you started there yourself, not what RSS grabs. A grab with no size counts as 10 GB, and a
  history that can't be read holds the search, also that of a library that was down when the run began. One batch can go over the limit, since a size is known only after the grab.
  **GB a week** on Settings → Schedule sets it (0 to 100,000; blank or 0: no limit).
- `quiet_hours`: no searches inside this window.
- `wait_while_watching` (1.3.0; off unless you tick it): the search waits while Plex, Jellyfin or Emby plays a movie or an
  episode, and goes on when nothing plays, or after 4 hours. Paused and music don't count, and a media server that doesn't
  answer holds nothing. The integrity scan waits too, for at most half of its time. It reads how many streams play, never who
  watches. **wait while people are watching** on Settings → Schedule, the upgrade search's row.
- `root_free_margin_gb`: the search waits while a library's root folder has less than this many GB free, on top of Radarr's
  or Sonarr's own minimum. A new install starts with 50 (from the example config, 1.2.9); a config without the key uses 10,
  as before. **GB to keep free** on Settings → Schedule sets it.
- **What it costs:** each better copy is a new download, and while a torrent still seeds the old file, both stay on the disk.
  The confirm that turns the search on says how many searches a day it may send, how many files are x264 or below the
  wanted quality, about how much replacing them all would download, and which library has no Recycle Bin.
- `library_priority` (1.1.2): which library goes first in each turn, for example `{"sonarr-bravo": 1}` (0 to 9,
  higher first; a library not named is 0). The search still takes turns between the lanes (from 1.3.0 each run starts with the lane
  searched longest ago, so a small daily limit reaches them all) and keeps each library's own
  order; only the order changes, never the caps, a lane's share or a guard. Settings → Schedule's **searched first**
  picks one library; Upgrade search's **Searched first** section puts a library ahead of the others (one above the
  highest number) or takes it out, one press and a confirm each. In each lane the other libraries wait until the first
  one has nothing left to search there. With a long list and a small daily limit that can take weeks.
- `exclude_tags` / `include_tags` / `lane_exclude_tags`: leave titles out by the arr's own tags, from every lane or one.
- `release_grace_days`: leave a just-released missing title to RSS for that many days. `recent_release_retry` does
  the opposite: searches a title released in the last day again every few hours. Such a title goes first in the missing
  lane, also when it was never searched (1.3.0), and its searches count toward that lane's share a day: with a share of
  2, two are sent.

## What a search brought

Since 1.2.4 a title's page, **Why hasn't this title upgraded?** and **Upgrade search**'s last
searches say how each search ended:

- *better copy, 6.1 GB became 2.4 GB*, or *a better or first copy came in, 2.4 GB* when no old size is known. A season's
  sizes are all its files that came and all they replaced: *better copies came in: 10 files, 20 GB; they replaced 3 GB*.
- *a copy came in, but no better*. The *x264 files* lane looks for x265, so an x264 copy that scores higher is counted here
  too. It says *a better copy came in, still x264* (1.3.0).
- *grabbed, but the download failed*, or *grabbed, but nothing came in for 4 days*.
- *grabbed, still on its way*. After 9 days: *grabbed, not known if it came in*, because nothing looked since.
- *nothing grabbed*: Radarr or Sonarr took nothing. It doesn't mean that no better release exists.
- *no known result*, with the reason, such as a library that didn't answer. *Grabbed, no known result* when the search
  itself grabbed something.

A search is looked at an hour or more after it was sent, and one from before 1.1.8 has no result. Both still say
*asked Radarr/Sonarr to search*.

On **Upgrades**, each number under **What the searches brought** opens the searches it counts, newest first, over the
last 90 days. Those that never came in or grabbed nothing also say **solved since** when a later search of the same
title and season brought a better copy (perhaps of another episode, or by another kind of search). Else they say *no later
search did*: a copy that came by RSS or by hand isn't seen here. The numbers are the upgrade report's, the list is read when you open it, so they
can differ. It all comes from the state folder: no app is asked.

## Why hasn't this title upgraded?

Type the title into **Why hasn't this title upgraded?** on **Upgrade search** (or run `arrtool.py why-not --title
NAME`). It shows the lane the title is in, or the rule that keeps it out (Keep this copy, upgrades off, not
monitored, not released yet, too small a gain), what holds it now, its last searches, the releases the arr rejected,
and the verdict. It searches nothing. More, with What if and the naming trap: [why-not.md](why-not.md).

**Skip in upgrade search** (7, 30, 90 days or for good; on title pages, To fix and Upgrade search) rests one title, or
a whole series with **Skip the whole series**. **Stop skipping** ends the rest. It doesn't shorten the `recheck_days` (30)
after a title's last search: the page and `why-not` give the later date (1.3.0).

**Skip the ticked for 30 days…** on a To fix section's bar skips many at once:

- Tick the rows, then press it. A confirm page lists each title, season or series first.
- At most 40 a press (the page sends at most 40 commands in 10 minutes). Press again for the rest.
- Each is the row's own Skip 30 days, checked again right before it is sent.
- Undo: tick them again and press **Stop skipping the ticked…** (1.3.0: the same page, tick box and 40 a press), press
  **Stop skipping** on one title, or wait 30 days.

## Coming from another upgrade searcher

Settings → **Import settings** reads Huntarr 6.x (`radarr.json` / `sonarr.json`, or `huntarr.db` for Huntarr 9), Huntarr2 (`huntarr2.db`),
NewtArr, NeutArr, Rangarr and Upgradinatorr files and stages the matching `sweep` settings: items per cycle become
`lanes`, sleep becomes `pause`, tags become `exclude_tags`, Rangarr's active hours become `quiet_hours` (turned around).
Check `batch` afterwards: if the old tool searched more items per cycle, raise it
([import.md](import.md#warnings-worth-reading)). Houndarr has no importer: copy its settings by hand
([switching.md](switching.md#houndarr)). Run one upgrade searcher, not two: turn the old one off before you turn this
one on.
