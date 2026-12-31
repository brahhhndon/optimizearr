# Diagnostics

Four questions, answered here: what does the page's message mean, why won't `doctor` pass, why did the arr grab that
release, and why does a file score differently from the release it came from. For one title's whole story (its lane, what holds it and the
releases the arr rejected) the page's **Why not** form is faster: [why-not.md](why-not.md). On a first run, start
with the first section below. Words you don't know: [glossary.md](glossary.md).

## What the page says, and what to do

The page's words first, the command-line line (if there is one) second. Nothing here is broken beyond what it says,
and none of these delete anything.

| The page says | What it means | What to do |
|---|---|---|
| **"… refused its key"** (HTTP 401) | The app answered, but didn't accept the API key | Copy the key again from the app (Settings → General → Security → API Key) and paste it on **Settings → Keys**; it is tested at once |
| **"… isn't answering"** (connection refused or timed out; `doctor`: `configured but not reachable`) | Nothing answered at that address from inside the container | Check the app is running, then its address on **Settings → Libraries**: the server's LAN IP and port (`http://192.168.1.10:7878`), not `localhost` |
| **"Config check failed"** (`VERIFY FAILED`) | A test release no longer scores the way your config expects, most often because a format or score was edited in Radarr or Sonarr. Nothing is deleted; the upgrade search waits | Press **Check for edits** on Status, then **Run plan** and **Apply…** on Changes to apply. Why it waits: [upgrade-search.md](upgrade-search.md#when-it-waits) |
| **Config check "not needed"** (`VERIFY NOT NEEDED`) | No library is Managed, so there is nothing to check | Nothing, if you only want to watch. The upgrade search stays off. For better files, make a library Managed on Settings → Libraries, then plan and Apply |
| **"Upgrade search: waiting on …"** | Normal. It names the safety check (queue, mover, parity, cache, quiet hours) and starts again by itself | Nothing, unless it says a check "couldn't check": then open **Settings → General → Safety checks** |
| **"Plan is out of date"** (`this plan was made with a different tool (1.0.5 -> 1.0.6)` / `rank data` / `config` / `overlay`, or `… changed since the plan was made`) | Something changed after the plan was made, so Apply won't use it | Press **Run plan** again on Changes to apply |
| **`STOP: Nothing can be saved in /config`** in the container's log, and it restarts | The config folder belongs to another user, is mounted read-only, or its disk is full | The line says who the program runs as, who owns the folder and what to set |
| **"No folder of yours is mounted at /config"** on Setup and in the log | The container was made without `-v …:/config`, so Docker made a volume without a name | Copy `/config` out first (`docker cp optimizearr:/config ./optimizearr-config`), then make the container again with that folder mounted at `/config` |
| **"Optimizearr can't save its own state"** (the alert "state not writable"; `doctor`: `state_dir … is not writable`) | The config folder belongs to another user, or the disk is full or read-only | Set `PUID`/`PGID` to the folder's owner (Unraid: 99 and 100) or free space; jobs resume by themselves |
| The page asks for a password you lost | Only you can set a new one | Five steps in [status-page.md](status-page.md#lost-the-password) |
| **Safe mode** (a banner; nothing runs) | The config was refused at start | [Safe mode](#safe-mode-the-config-was-refused-at-start) below |

## The same checks from a terminal: `doctor`

On the page the same checks show as **Status → Broken now**, **Setup**'s open steps and **Apps**. `doctor` itself has no
page button. To run it in the container (`-u` is your PUID:PGID):

```bash
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor
```

### Common doctor failures

Each `DOCTOR FAILED` line, and what fixes it:

| The line starts with | What it means | Fix |
|---|---|---|
| `NAME: configured but not reachable at URL` | Nothing answered at that address from where the tool runs | Check the library's address on **Settings → Libraries** (`url` in `instances.json`: `http://`, the right port, the LAN IP or a shared Docker network) and that the app is running |
| `NAME: nothing planned. … name a profile … doesn't have` | A profile in `score_profiles` (or `quality_profiles`) was renamed or deleted in that app. Only this library waits; the config check fails until it is right | On **Settings → Libraries**, tick the quality profiles to score, or copy a name from the list it prints, exactly |
| `cache guard cannot be evaluated` (or `mover`, `parity`) | The upgrade search's Unraid safety check can't read its source, so the upgrade search would wait forever | On **Settings → General → Safety checks** pick **Check it, reading:** the path (`/host/cache`, `/host/run/mover.pid`, `/proc/mdstat`; the Unraid template mounts them), or **This server has none** if the server doesn't have one (a pools-only server: parity). In the config that is `sweep.skip_guards` (`"parity"`) |
| `cannot read cache pool …: this path isn't a pool` | The cache path is an empty folder or a folder of the container's own file system (the template's `/mnt/cache` on a server whose pools have other names), so its fullness says nothing | Point the template's **Download cache pool** at your pool (Main → Pool Devices names it). **Settings → General → Safety checks** lists the pools the container can see and which one downloads land on |
| `disk guard cannot be evaluated` | A `sweep.disk_guards` path isn't visible here | Mount the path, or remove it from `disk_guards` |
| `cloudflare guard cannot be evaluated` | The cookie cache doesn't answer | Check `cloudflare.url`, or set `cloudflare.fail_closed: false` |
| `state_dir … is not writable` | The service can't write its state folder | Set `PUID`/`PGID` to the folder's owner, or `chown` the config folder to the uid it prints |
| `NAME: Radarr N is newer than this tool was tested on` | A newer major version than tested: writes are refused there | Wait for an Optimizearr update. Listing it in `decisions.allow_untested_arr_versions` is your call |
| `NAME: HolyArrs is not supported (...): it is only read` | The instance names itself HolyArrs in `/system/status` (`instanceName` or `packageAuthor`) though it answers as Radarr/Sonarr | Nothing is written there, whatever `allow_untested_arr_versions` says; reads (doctor, fleet, audit) still work. Point the config at the real Radarr/Sonarr |
| `NAME is Sonarr v5: set decisions.season_pack_release_types to [3, 4]` | Multi-season packs wouldn't get the season-pack bonus | Set it as the line says |
| `plex: …` or `plex.sections: Plex has no section …` | The Plex block can't be read, or names a library Plex doesn't have | Check the Plex key and address on **Settings → Integrations → Plex** (`PLEX_TOKEN`, `plex.url`); copy a section name from the list it prints |
| `NAME: …` from the invariants | The plan you'd get would break a tier rule on your data | Usually a `score_overrides` value: undo the last change; [tiers.md](tiers.md) lists the rules |

`WARNING` lines (Analyse video files off, renamed files scoring lower) don't fail `doctor`, but read them before the
naming fix.

A `room    WARNING:` block (doctor) or the same `warn` lines (verify) appear when a Managed library's own formats can add
more points than the ladder leaves room for (about 20 on Radarr, 40 on Sonarr), and some of them are formats only in
the arr (a TRaSH or Recyclarr set still scored in a profile this tool scores). It names the library, the room, the
total and each format, one a line. Neither `doctor` nor `verify` fails for it, and their exit codes don't change.
Past the room, a release could rank above one from a better rank. For each format with no choice yet it gives the
advice Changes gives (keep it, or **Stop scoring it**, `zero_formats`) and how many files would fall under the score
where upgrades stop if you stop scoring it. From 1.1.3 a format you chose to keep is a plain note, not a warning, and one
whose title pattern names only a few of the library's titles isn't in the total. **Profiles** shows the same room per
library. Your config's own `custom_formats` past the room already fail `plan` and `verify`.

### The config review (`doctor --config-review`)

`doctor` ends with a short review of your config against this version: `review  your config against 1.1.1: 1 problem,
3 worth a look, 2 new options`, then each problem on a line. `doctor --config-review` lists every finding, with why and
where to change it. It only reads and never changes `doctor`'s verdict or exit code. `doctor` and the **Config check**
(`verify`, which says nothing about it) write `state/config-review.json`; the page shows the same list on **To fix →
Suggestions → Your config against this version**, worked out again from the config as it is now. A finding names a
key or a Settings field, never a value (an address is only "set" or "not set"). The page shows `variant-no-copy`,
`example-blocks`, `protect-variants` and the `sweep.repair_quality` option without counting them: leaving them costs nothing.

| Finding (id) | Says | Kind |
|---|---|---|
| `one-address` | Two libraries of the config are one Radarr or Sonarr (1.3.0). Both would write to it | problem |
| `overlay-variant-unlisted` | `overlay.json` lists titles under Keep, Efficient or Lossless for a library whose `features.variants` leaves that variant out: the plan skips every one of them | problem |
| `guard-off` | A guard of the upgrade search that is on unless set to false is off (`sweep.respect_handpicked`, `respect_score_drift`, `respect_compact_collections`, `respect_blocked`, `health_guard`, `command_guard`, `indexer_guard`) | problem |
| `variant-unlisted` | `score_profiles` names a Keep, Efficient or Lossless copy (or the arr has one of a named profile, holding titles) whose variant isn't in `features.variants`. The plan still scores the copy by its name, but never moves a title into or out of it, and the page doesn't offer it | worth a look |
| `variant-no-copy` | A variant in `features.variants` has no copy in the arr yet: the plan makes one when a title first moves into it | worth a look |
| `example-blocks` | Template blocks from the example config (`_sab_example`, an instance's `_quality_profiles_example`, ...) that nothing reads. Never the ones Setup wrote and nobody changed (1.2.3), never the real blocks, never a `_why` note | worth a look |
| `old-key` | A key this version doesn't read: an old name (with what replaced it, such as the old decision survivor_pack_fix) or one no part knows | worth a look |
| `integration` | An app the arrs' own download clients, connections or indexers name (by kind only), or an appdata folder is named like, with no block in the config: what connecting it adds (SABnzbd: the upgrade search's pause guard and usenet-audit) | worth a look |
| `notify-nowhere` | No `notify.ntfy_url` and no `notify.targets`: alerts only show on the page | worth a look |
| `search-pace` | A lane with no daily cap (`null`) while `sweep.max_searches_per_hour` and `max_searches_per_day` are 0: how many searches a day the pace allows, and that public indexers may rate-limit. Not a must | worth a look |
| `profile-uncovered` | A profile no `score_profiles` entry covers, with no format score, holding 10 or more titles and 5% or more of the library | worth a look |
| `protect-variants` | A Read only library lists `features.variants`: nothing is built there | worth a look |
| `new:` | An option that is off unless set, offered while your config doesn't set it either way: Keep and Efficient copies on a Managed library, Require x264 in the name, the upgrade search's fix lanes (hdr only with a Managed 4K library), `sweep.skip_file_only`, `sweep.repair_quality` | new option |

Each check is one small function in `CONFIG_REVIEW_CHECKS` (`arrtool_parts/config_review.py`).

## Safe mode: the config was refused at start

If `instances.json` isn't valid JSON, or fails the config check (a `service` value of the wrong type, a job time
such as `"25:99"`, `"sweep": "x"`, `"notify": []`), when the service starts, it no longer stops. It starts in
**safe mode** and the container log says `SAFE MODE: the config was refused at start: …`:

- every page behind the login has a red **Safe mode** banner with the file's path and the error, and `/api/status` has it as
  `safe_mode`;
- nothing runs: every scheduled job, the upgrade search, webhooks (503), Run now and every button that changes
  something are off, and no arrtool command runs. The Cloudflare cache isn't started. The pages show a stand-in
  config with no libraries; only the state folder and the page's own `service` settings (port, bind, allowed hosts,
  login, proxy, URL base, theme) are kept from your file, each only if it passes on its own;
- the page still takes a login, the first password (Roll back… needs a login), **Settings → General → Config
  backups → Roll back…** and Discard on Changes (a staged change blocks a roll back);
- `/healthz` answers 503 with only `safe mode: the config was refused at start` (it needs no login, so the error itself
  is on the page and in the container log); `/healthz?live=1` (the image's healthcheck) stays 200, so a restart policy
  doesn't loop on it.

To leave it, roll back to a good backup on the page, or fix the named key in the file by hand (the backups are in
`<state_dir>/config-backups`, by default `/config/state/config-backups`; copy one back to `/config/instances.json`).
The service looks at the file every minute: as soon as it loads, the service restarts itself on it (the banner says
"restarting") and leaves safe mode. Restarting the container does the same.

## Reading the output

- **`doctor`** checks Python, connectivity, app versions, and whether the state the config asks for would pass the invariants (the rank rules this tool refuses to break, listed [below](#invariants-checked-before-apply-on-the-simulated-result-and-after-apply-on-live)) on your data. Fix every `DOCTOR FAILED` line before planning.
- **`plan`** prints, per instance:
  - formats to create, update or delete, with old→new names when it adopts your existing formats
  - score changes per profile
  - profile moves (Lossless, Keep, Efficient)
  - `Upgrades Allowed: off -> on` for a profile a Managed library scores (a profile with upgrades off never upgrades; `upgrade_allowed: false` in `quality_profiles` keeps it off)
  - size-floor raises and settings changes

  - at the end, a `FORMAT DELETES` block with every format the plan deletes. A `!!` line still has a non-zero score in some profile (any instance read, Read only ones too); `apply` refuses such a plan unless you add `--confirm-deletes`.
  - then a `FILES DEMOTED` block (1.1.1): every file the last `audit` saw is scored under the live formats and scores and under the planned ones. A file whose score drops so it becomes an upgrade target (it was at or over its profile's until score and falls under it, or it falls under a rank's score it was at or over, or to within the upgrade step under a rank it was further from, so a bare release of that rank now replaces it), or whose score stays while the until score goes up over it, is counted by library and cause (a format matches it differently, its group moved rank, a score override, the title moves profile, a rank's score changed, the until score raised), with a few examples. On a library's first Apply the files under its new until score are only said, and need no flag. Files on a profile with Upgrades Allowed off are only counted. With no audit yet, or a library missing from it, the block says `NOT CHECKED`. Either way `apply` refuses the plan unless you add `--confirm-demotions`.
  - formats the tool didn't build stay unless `decisions.delete_unmanaged_formats` is on: the plan lists them in a "not deleted" note. With it on, it deletes formats scored 0 everywhere (never one with *Include Custom Format when Renaming* on: file names may use it, and never one in `zero_formats`) and old copies of formats it replaces (`1080p`, `NF`, `IMAX`, ...), these only when their conditions look like the old format. Off or on, a format of yours that does the job of one of the tool's stays in a Managed library, and the plan sets it to 0 in the profiles it scores. `WHOSE FORMATS` names each one, and the scores that come back when the library leaves Managed. When nothing shows whose a format with one of our names is, that library plans nothing and says why. A format in an instance's `keep_formats` list (format names) keeps its score and is never deleted; its `delete_cfs` list always is. Its `zero_formats` list (formats the tool didn't build) is set to 0 in every profile it scores, as a planned change.

  **Look out for deletes of formats you still use, and for any change on a library you meant to keep Read only.**
- **`apply`:**
  1. Backs up to `<state_dir>/pre-apply-<stamp>/`, together with `journal.jsonl`.
  2. Writes, reading each change back.
  3. Re-reads live and checks the invariants.
  4. Re-plans.

  It only prints `APPLY OK` if the re-plan is empty, or holds only a profile the app wouldn't delete (it names it), or only the second part of this Apply: then it says `part 1 of 2`, and one more plan and Apply does the rest.
- **`verify`** runs live `/parse` checks of known titles against the expected formats, plus the invariants and an empty plan. `VERIFY PASSED` unlocks the upgrade search (`sweep`) for exactly this tool, data and config. Change anything and you must verify again. It also fails when a scored profile has Upgrades Allowed off (someone turned it off in the arr): run plan and Apply. Its `warn` lines (a profile that groups two resolutions, own formats past the room) never fail it.
- **`drift`** (good for cron) exits 1 if anything drifted, for example when someone edited a format in the UI. Set `notify.ntfy_url` to get a push.

## "Why did it grab that?"

On the page, every queued download, and each history row on a title page, has an **Explain** link that does steps 2 and 3 for you
([why-not.md](why-not.md#explain-a-release)). By hand:

1. **Get the exact title.** Use Activity → History, or the queue. Use the release title, not the file name.
2. **Ask the app how it scores it.**
   - In the UI: Interactive Search, then hover the score.
   - Through the API (only reads): `GET /api/v3/parse?title=<url-encoded title>` with header `X-Api-Key`. `customFormats` lists the matches and `customFormatScore` gives the total.
3. **Compare with [tiers.md](tiers.md).** Common surprises:

| Symptom | Usual cause | Fix |
|---|---|---|
| A foreign dub (iTA, PL, Lektor, DLMux, an AI dub like PL.Ai) scores high | No language-code block, `language_guards` off, or the original language isn't set | Enable `language_blocks`; check `features.language_guards`; check the movie's original language |
| A dual-audio or non-English release you wanted scores -10000 or -3000 (-2000 on an addon library) | The language guards (on by default) | Set `features.language_guards: false` on that library (docs/FAQ.md) |
| A 720p or SD release sits above a good 1080p x264 | A legacy label or tier match without a resolution condition, or a missing size floor | Run `audit`; enable `size_floor` |
| Good x265 file "upgraded" to x264 | The **file** scores 0 because its name has no codec or group | The naming fix (below) |
| AMIABLE / KNiVES / FHC_CREW scored as Large x264 instead of their tier | Group missing from `x264_groups` | Add it, plus a fixture |
| A big x264 release from an unknown group scores about 1300 in Interactive Search, but 2515 once it is your file | By design since 1.0.9: a release is ranked on merit (the 1200 lift), a file you own keeps Large x264 | [tiers.md](tiers.md#how-size-and-unknown-groups-score-109) |
| On Radarr 7 / Sonarr 5, importing a big unknown release you picked by hand over a better-scored file is refused | The release scores about 1300, the file 2515: a file you own is never replaced by a lower score | Pick a listed group's release, or keep the file |
| Every file lists `File on disk` (0 points) | The file marker (1.0.9): it tells a stored file from a release | Nothing to fix; `features.file_marker: false` removes it and the size rules |
| A season pack got no bonus from a format you made | A release-type condition on that format | List the format in the library's `drop_release_type_specs` |
| A hand-made bonus format still skips packs | Its title regex needs an episode number (e.g. `S5[0-9]E[0-9][0-9]`) | `set_spec_values` on that instance: `{"<format>": {"<condition name>": "<new regex>"}}`; `plan` shows the change |
| The same episode downloads again and again | Two formats flip-flopping across the cutoff | Raise `minUpgradeFormatScore`; check `queue-review` |

## Files that score differently from releases

Radarr and Sonarr re-score an existing file from its stored scene name, *or* its file name if there is none:

- Sonarr season-pack imports leave the scene name empty.
- Radarr truncates it.

So with a bare naming format like `{Movie Title} ({Release Year})`, a Prof x265 file scores 0, and the app happily replaces it. (The page's version of this section, with the Naming fix steps: [why-not.md](why-not.md#the-naming-trap).)

`audit` counts these "mis-scored" files, and `rename-plan` lists the ones a rename can help: files whose release name and
file name both miss the codec or the group. It counts the rest (`named` in `rename-plan.json`). Name a pilot that two
titles share with `--pilot TITLE --pilot-id ID --only NAME`. The fix is a naming format that carries `{Quality Full}`, `{MediaInfo VideoCodec}` and `{-Release Group}` (see `decisions.naming`), applied in three steps:

1. `rename-apply --set-format --apply` (instances marked `"primary"` or `"rename": true`; add `--only NAME` or `--all-instances` for the rest)
2. `--pilot TITLE --apply`, then check the file in your media server
3. `--affected --limit 10|25|50 --apply --understood` in batches (`--understood` is the confirm page's tick box;
   without `--limit` it renames every affected title in one go). It refuses until a pilot was renamed in that library under the same naming format
   (`state/rename-pilot.json`); change the format and you rename a pilot again.

The status page has the same steps on **Mis-scored files → Naming fix** (`/naming`): rename-plan, set the format, rename one
title, tick that you checked it in your media server, then batches of 10, 25 or 50, each behind a confirm page. Step 1
lists the libraries the fix covers and the ones it leaves out (Read only, or not marked `"primary"` / `"rename": true`).
**Add another library** there ticks one in (it saves `"rename": true`). The pilot it suggests is the title with the fewest files,
and after each batch the preview runs again by itself and says how many titles are left.

On **Mis-scored files**, a file whose name already carries the codec and the release group (cause *x265 file matches
no rank*) is not a naming problem: if you applied changes since the audit, **Check again** first; a file still listed
afterwards needs its group in a rank. The cause only checks the group: a name in it that lacks the codec is
counted apart on the page, and Rename… adds the codec to it. *No stored release name* files whose names lack the codec or group get Rename…; the rest score from the file name only and
play fine: replace one from its title page (a movie's Replace file…, a series' season search) or leave it. The
scene-name repair (`repair-names`) is in the page's Command line fold.

A file the page gave the low score on purpose (label `LEGACYREPLACE`, from **Let the upgrade search replace…**) keeps
its name in every rename-apply rename: its label would otherwise go into the file name. `rename-plan` lists those
files (`tool_labels` in `rename-plan.json`).

Don't use the `{Custom Formats}` token: it changes names whenever scores change. Use `repair-names` as a fallback only, for files whose names still can't be parsed.

### Green upgrade arrows on a file whose replacement is the same container

Some formats match only a stored file. One named `MP4` whose condition is a name ending in `.mp4` is the usual one: a
release title never has an extension, so no release ever matches it. Your `.mp4` file scores 500 lower than the same
release would, the arr shows green upgrade arrows, the upgrade search finds the same release, and the copy it brings is
a `.mp4` that scores the same low score again.

`audit` lists these files under **Scored down by a file-only format** (To fix → Suggestions on the page), and
`why-not --title` says it for one title. It compares the file's own score with the arr's `/parse` score of its release
name (the scene name, else the file name without its extension). A file is listed when formats its profile scores below
zero are on the file but not on the release, and the gap is at least the profile's upgrade step. The tool's own
file-only formats (`File on disk`, `x264 kept`, `Large x264`) never score below zero and are never listed. The check only
reads, and the upgrade search still searches these titles unless you turn on `sweep.skip_file_only` (Settings →
Schedule, the upgrade search's row: **skip titles a search can't fix**; off by default), which skips the titles the last
audit listed in the x264 and cf_score lanes ([upgrade-search.md](upgrade-search.md#what-it-searches)). The cause is
often your own format, such as one for MP4 files. Whether to keep it is your call: if you don't mind the container,
change its score or remove it in the arr, and the loop ends.

### Naming presets and folder names

The example `decisions.naming` follows TRaSH's naming guide without its `{Custom Formats}` token: `{Episode
CleanTitle:90}`, the audio codec and channels, the HDR type, and (anime) the absolute number, audio
languages and bit depth (in the example since 1.1.4; a config made before keeps its own format), besides the quality, the
video codec and the release group the scoring needs. `decisions.naming.preset` (or a library's own `naming.preset`)
picks the folder format for **new** titles with your media server's id in it, so the server matches by id:

| preset | Radarr movie folder | Sonarr series folder |
|---|---|---|
| `none` (default) | not changed | not changed |
| `plex` | `{Movie CleanTitle} ({Release Year}) {tmdb-{TmdbId}}` | `{Series CleanTitleWithoutYear} {(Series Year)} {tvdb-{TvdbId}}` |
| `jellyfin` | `… [tmdbid-{TmdbId}]` | `… [tvdbid-{TvdbId}]` |
| `emby` | `… [tmdb-{TmdbId}]` | `… [tvdb-{TvdbId}]` |

`radarr_folder` and `sonarr_series_folder` set a folder format by hand (one folder name: no `/`). The season folder
format is never changed. Renaming files never moves an existing title's folder, and this tool doesn't move folders:
`rename-plan` lists a folder-format change on its own, with that note. To move existing folders, use the arr's own
Movie/Series Editor (it moves files on disk; check your media server afterwards).

## Invariants checked (before apply, on the simulated result, and after apply, on live)

- Read only libraries (`protect`) have zero planned writes.
- Lossless variants score the zeroed ranks (tiers) at 0 and keep the rest. Efficient variants have their compact scores and cutoff 2200. Keep variants have upgrades off.
- The Large x264 format exists, has the configured minimum size and, on Sonarr, the season-pack exclusion, and (with the file marker on) only matches a file on disk, never a release.
- Verify X9 (the file marker): `File on disk` is there at 0, stored files list it, a test release with and without `.mkv` does not list it or the file-only formats ([write-gates.md](write-gates.md#the-file-marker-and-its-two-round-rollout-109)).
- The x264 tiers are under one upgrade step apart (1800, 1750, 1700), the size bonuses are under one step, an unknown group's lift stays under every listed group and over Tier 8, and Tier 7 replaces every listed x264 file: a `score_overrides` value that breaks one stops the plan with the reason.
- x264 Tier 2 contains every group the data lists for it. This guards against a stale list being re-added.
- No x264 format matches a known x265 title.
- Season pack (prefer) has the same score in every profile.
- Every block format exists at its block score in every scored profile (−10000; HDR/DV at 1080p −20000), and still blocks: the best tier with every bonus can't lift it to the minimum score.
- No size floor is lowered (unless `size_floor_exact` is on, or `quality_sizes` sets that quality's `min`).
- The gaps between x265 ranks (tiers) are 500 or more.

## Rollback

`restore <state_dir>/pre-apply-<stamp> --apply --understood` (or a `backup-<stamp>` folder from the `backup` command) restores formats, profiles, size floors, naming, media-management settings and profile assignments. `undo-labels <journal> --apply` reverts group-label and scene-name writes. File renames are not reversed automatically.

## Per-library options

The per-library keys (`rename`, `naming`, `score_profiles`, `score_overrides`, `group_relabel` and the rest) are in
[install.md](install.md#per-library-options).
