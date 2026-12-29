# Sonarr v5

**For you:** on Sonarr 5 everything works as on v4, writes included. The one difference you'll see: Sonarr 5 keeps
quality sizes inside each quality profile, so the plan shows size floors per profile (`SIZE FLOOR  profile '…'`)
instead of one global change. The rest of this page is what was checked and how.

## Moving from 4

On 2026-12-29 Sonarr 5 is still a beta: version 4 is the stable release, and 5 comes on the `develop` tag
([Sonarr's announcement](https://forums.sonarr.tv/t/sonarr-v5-beta/41099)). Before you change the tag:

1. **Back up first, and keep the copy somewhere else.** In Sonarr: System → Backup → Backup Now, then download the file.
   There is no way back to 4 without a backup made in 4.
2. **Let a running search or Apply finish**, and take a backup here too: `arrtool.py backup`.
3. **Basic login is gone.** Sonarr 5 uses its own login form, or a single sign-on. A script or proxy that logs in to Sonarr with
   a basic login needs the API key instead. Optimizearr already uses the API key, so nothing changes here.
4. **Quality sizes move into the profiles.** Sonarr copies your global sizes into every profile. From then on each profile
   has its own, and a size you change in one profile stays there.
5. **After the move, press Run plan and read it** before the next Apply. Size floors are now listed per profile.

A database that was already damaged can fail to move, even when 4 still ran on it: that is one more reason for the backup.

**The older API.** Optimizearr talks to Sonarr's v3 API. Sonarr 5 still answers it and calls it deprecated: it will go in some
later version, and no date is known. Nothing to do now.

## What was checked

What changes for this tool on Sonarr 5, and what was checked against Sonarr's own source and a live Sonarr 5.

Source checked on 2026-12-07: Sonarr's `develop` branch is v5 (it has `src/Sonarr.Api.V5`; `main` is v4 and has
neither that nor the migrations below). Pinned commit
[`5c6c271`](https://github.com/Sonarr/Sonarr/tree/5c6c271fdabaf3f6dda17511672f1f2ad7596ec5). Latest release at the
time: `v5.0.0.3119`, a pre-release. Links below are to that commit (`S/` = `https://github.com/Sonarr/Sonarr/blob/5c6c271fdabaf3f6dda17511672f1f2ad7596ec5/`).

## Verified in the source

**Quality sizes moved into the profiles.**
- Migration 207 ([`207_add_size_to_quality_profiles.cs`](https://github.com/Sonarr/Sonarr/blob/5c6c271fdabaf3f6dda17511672f1f2ad7596ec5/src/NzbDrone.Core/Datastore/Migration/207_add_size_to_quality_profiles.cs))
  copies each quality definition's `MinSize`/`MaxSize`/`PreferredSize` onto every profile's quality items, top level
  and inside groups. Then it drops the three columns from `QualityDefinitions`. Group items themselves get no sizes.
- `TableMapping.cs` ignores the three fields on `QualityDefinition`, so `GET /api/v3/qualitydefinition` answers them
  as `null`. `/api/v5/qualitydefinition` has no size fields at all (`Sonarr.Api.V5/Qualities/QualityDefinitionResource.cs`).
- `QualityProfileQualityItemResource` carries `minSize`, `maxSize` and `preferredSize` in **both** the v3 and v5 API
  (`Sonarr.Api.V3/Profiles/Quality/QualityProfileResource.cs`, same in V5); `ToModel` copies them straight through.
  A profile PUT that leaves them out therefore sets them to null (unlimited). That is why `merge_qualities` and
  `merge_remux` now deep-copy items instead of building `{quality, items, allowed}` dicts.
- `QualityProfileResourceValidator` (v3) checks each **top-level** item: `0 <= min`, `min <= preferred <= max`,
  `max <= 1000` (`QualityDefinitionLimits`). Items inside groups aren't validated.
- **Correction to the audit:** `PUT /api/v3/qualitydefinition/update` is *not* refused on v5. It still answers and,
  for every definition with any size set, writes its min, max **and** preferred into every profile
  (`QualityDefinitionController.UpdateMany` -> `QualityProfileService.UpdateAllSizeLimits`). A floor raise sent
  there would set every profile's max and preferred to whatever the body holds. The tool never calls it on v5:
  `version_gate` keeps refusing that path on Sonarr 5 even when writes are allowed, and the size floor is written
  per profile instead.

**v3 vs v5 API.** `Sonarr.Api.V3` is still in the v5 tree (201 files). Every endpoint the size work needs answers
there with the same fields as v5: quality profiles (with item sizes), quality definitions, custom formats, naming
and media management. So this tool stays on `/api/v3`. Not diffed field by field for every other endpoint the tool
uses (see "not verified").

**Queue.** `/api/v3/queue` on v5 is served by `ObsoleteQueueService`: one record per episode with `episodeId`, ids
hashed per episode, and its DELETE resolves those ids (`FindPendingQueueItemObsolete`). The grouped shape
(`episodeIds[]`, `episodes[]`, `seasons[]`, one record per download) is `/api/v5/queue` only
(`Sonarr.Api.V5/Queue/QueueResource.cs`, `NzbDrone.Core/Queue/QueueService.cs`). So queue-review/queue-clean work on
v5 unchanged. They now also read the grouped shape correctly (episode count, unmonitored check, loop key), and
never remove a grouped record, since its id is not one the v3 DELETE takes.

**Delayed and pending releases.** On v5 the paged `/queue` id of a delayed or pending release is not the id
`POST /queue/grab/{id}` takes: the grab looks pending releases up by their `/queue/details` id. The queue's **Grab
now** (`queue_grab_id`) therefore reads `/queue/details` for that series and uses the one record with the same
series, the same release title and a delayed or pending status; with none, or more than one, it grabs nothing and
says so. On Radarr and Sonarr 4 the two ids are the same and it is used as it is.

**Media info.** `/api/v3/episodefile` on v5 still has only the flat fields (`audioCodec` etc. from the first
stream). `/api/v5` has `audioStreams[]` with `codec` (Sonarr's formatted name, e.g. `DTS-HD MA`, `TrueHD Atmos`,
plain `DTS` when the profile is unknown), `profile` (ffprobe's raw profile, e.g. `DTS-HD MA`, `Dolby TrueHD + Dolby
Atmos`), `bitrate`, `channels` (decimal, formatted like `5.1`), `channelPositions`, `title`, `language`
(`MediaInfoStreamResource.cs`, `MediaInfoFormatter.FormatAudioCodec`). The audit's `channelLayout`, `streamOrder` and
integer channels are not in the resource. `is_lossless_x264` now reads codec and profile together, on every
track.

**Episode ordering.** v5 adds `series.seasonType` (default `"official"`) and `seasonTypes[]`
(`NzbDrone.Core/Tv/SeasonType.cs`, `Sonarr.Api.V3/Series/SeriesResource.cs`): a series can follow another TVDB
season type. The v3 `EpisodeResource` has the episode's own `tvdbId`. plex-addedat now matches episodes by that id
(Plex's episode `tvdb://` guid) first. It falls back to show + season/episode only when Plex has no id for the
episode, and not at all on a series with a non-official season type. It warns when the two disagree.

**Release types.** `ReleaseType.MultiSeasonPack = 4` (`NzbDrone.Core/Parser/Model/ReleaseType.cs`), as the FAQ says.

## What the tool does on v5

| | Sonarr 4 | Sonarr 5 |
|---|---|---|
| size floor | `/qualitydefinition/update`, global | each profile's items (`SIZE FLOOR  profile '...'` in the plan), every profile not being deleted; preferred raised with min if under it; an item whose max is under the floor is left alone with a note |
| read-back after a profile PUT | scores, thresholds | also every item's min/max/preferred |
| invariants | global floor never lowered | per profile: floor met on every floor quality, never lowered against the state before the plan/apply |
| restore | puts the definitions back | sizes go back inside the profiles. A Sonarr 4 backup's global sizes are copied onto each restored profile's items (like migration 207) with a warning. Profiles not in the backup keep theirs. `/qualitydefinition/update` is never called |

`read_live` asks the client's version (set by `connect` from `/system/status`) and marks Sonarr 5 with
`sizes_in_profiles`. The MemArr test double has a v5 mode (`version="5.x"`) that does what the source above
does, including `/qualitydefinition/update` overwriting every profile. `tests/test_sonarr_v5.py` runs plan, apply,
verify, drift and restore on it.

## Tested

Writes are on for Sonarr 5: `TESTED_MAJOR["sonarr"]` is 5, so it needs no `allow_untested_arr_versions` entry.
`/qualitydefinition/update` stays refused on v5 whatever the gate says, because v5 copies those sizes over every
profile.

Checked live on Sonarr 5.0.0.3041 (a fresh install, not a real library):

- `doctor` reports v5, the `/qualitydefinition/update` note, and asks for `season_pack_release_types` `[3, 4]`.
- `plan` lists only per-profile size floors (`SIZE FLOOR  profile '...'`), no global size line.
- Profile JSON: every quality item carries `minSize` and `preferredSize`; an unlimited `maxSize` is left out, not
  sent as null; groups and `/qualitydefinition` carry no size keys. The tool sets only `minSize` and sends the rest
  back as read.
- `plan` + `apply` + `verify` + `drift`: formats created, size floors raised in every profile and nothing else
  changed, no drift, and 53 parser checks against v5's `/parse` with no failures.
- `restore <pre-apply dir> --apply --understood` put profiles, formats, sizes, naming, media management, delay and release
  profiles back exactly, as the v3 API reads them. That API can't show one fault: a release profile for **any** indexer
  is stored as one that matches none (Sonarr issue 9418), so since 1.1.4 `plan` refuses to save one and `restore` skips it.

Not run live: queue records for multi-episode downloads and `plex-addedat` after an upgrade, which need an indexer,
a download client and a real upgrade. Both are covered offline by the MemArr tests built from Sonarr 5's source.
Authentication changes, .NET 10 and the upgrade path itself are outside this tool.

## A later Sonarr or Radarr major

Writes are refused on a major newer than `TESTED_MAJOR`. To try one on your own install, add it (for example
`"sonarr 6"`) to `decisions.allow_untested_arr_versions` in `config/instances.json`; `doctor` shows it, and removing
the entry undoes it. To support it for everyone, a pull request raises `TESTED_MAJOR` with a note on what was tested,
updates `tests/test_sonarr_v5.py`'s gate assertion and `config/instances.example.json`'s
`_allow_untested_arr_versions_why`.
