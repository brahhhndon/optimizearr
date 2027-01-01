# Quality, delay and release profiles

A quality profile's cutoff, a delay profile's wait, a quality size someone changed in the arr's UI: these settings
decide what gets grabbed as much as the scores do, and nothing usually checks them. Hand a library's quality profile,
delay profiles, Sonarr's release profiles and quality sizes to Optimizearr and they get what custom formats already
have: a plan you read, an apply that reads back what it wrote, and `verify` and `drift` that flag a setting changed
behind its back.

It is **opt in** per library. By default the tool manages custom formats, their scores, the score thresholds,
naming, the size floor, the copies made for the styles (Efficient / Lossless / Keep) and one profile setting: it
turns **Upgrades Allowed** on for the profiles a Managed library scores (a scored profile with upgrades off never
upgrades). Keep copies stay off. `upgrade_allowed: false` below keeps one off. With Managed's language setting
(`profile_language_any`) on, it also sets the language of every profile it scores to Any, so the language formats decide.
That covers the named profiles, their Keep, Efficient and Lossless copies, and any profile that already carries format
scores, ticked or not: each gets the scores, the minimum and the cutoff too. One exception: a 4K profile you didn't
name is left alone, because Managed's ranks are for 1080p and refuse HDR and Dolby Vision. The Profiles page shows both in its **Set by Optimizearr**
column. It leaves a profile's cutoff,
qualities and language otherwise, your delay profiles and Sonarr's release profiles alone. A library without
these blocks is planned, applied and verified exactly as before. They are your settings, not this repo's: an
assistant may propose values and explain them, you write them into the config (or stage them on the Profiles page).

They go through the same plan → apply → verify as everything else: `plan` lists each change, `apply` writes it,
reads it back and re-plans (must be empty), `verify` and `drift` fail when the live setting differs. Changes to apply
shows them in the plan summary and its Apply writes them under the same rules. Read only libraries refuse the keys at
load (they would never be written), and the version gate checks `/qualityprofile`, `/delayprofile` and
`/releaseprofile` before the first write.

Only the keys you write are managed. Every other field stays as the arr sent it (including Sonarr 5's per-quality
sizes inside a profile). Nothing is deleted: a delay or release profile the config doesn't name is left as it is and
listed as a `note:` in the plan.

To see where each profile's cutoff falls on a library's ladder, open the **Ladder**: a dashed line per cutoff,
read from the last Apps check, with the files below it (upgrade candidates) counted. See
[tiers.md](tiers.md#the-ladder-and-your-own-ranks).

## Ranks and a studio's own library (Disney)

A rank is built into custom formats, and custom formats belong to one Radarr or Sonarr. So a rank move **in one
library only** (What if, the Ladder, Changes → Move a group) works on a whole Radarr or Sonarr, never on a profile or a
set of titles inside one.

- To rank groups differently for Disney (or any studio), Disney must be **its own Radarr** with its own entry in `instances.json`.
- Disney titles in a Radarr shared with other titles use that Radarr's formats. Their profile can't rank a group differently.
- For a few titles in a shared Radarr, use a style (Keep, Efficient) instead.
- What if, the Ladder and the staging row say this in the same words.

## Keep, Efficient and Lossless (styles)

A Managed library's `features.variants` lists the styles it may use. Each is a copy of a scored profile (`1080p · Keep`). It
is made the first time a title moves into it, scored as its base with the style's changes from `data/tiers.json`:

- **Keep**: Upgrades Allowed off. The file you have stays; neither the arr nor the upgrade search replaces it.
- **Efficient**: the compact x265 ranks (and MeGusta where the library builds it) score 2200 and the until score is
  2200, so a compact file settles the title. AI upscales and extra-language dual audio score -10000 there.
- **Lossless** (Radarr): the x265 ranks that would replace a lossless track score 0.

Keep and Efficient move only the titles you name, in `overlay.json` (one `Keep`, `Efficient` and optional `Standard`
list per library; Sonarr entries by `tvdbId`, Radarr entries by `tmdbId`, title and year as the fallback, never another title of the same name) or with the
page's **Stage: Keep this copy** / **Stage: Efficient**. Radarr has them from 1.1.1, when its `features.variants`
list them (the example config lists only Lossless for Radarr; add `"Keep", "Efficient"` or tick them on Settings →
Libraries). The lists only add: a title the arr already holds in Keep or Efficient stays there unless a list names it
elsewhere, and the `Standard` list is the way back out. An entry that no longer resolves (renamed, deleted, two titles
of one name) stops every move out of Keep and Efficient that run (`OUTBOUND MOVES SUPPRESSED`). A missing or empty
list holds nothing back: with no list, no title leaves its copy, and a title you name under `Standard` leaves it.

A title belongs in one list. When a file edited by hand has it in two, an entry with its id wins over one by name (1.2.10; the
page always writes the id), else the later list does; a later `Keep` list always wins. The plan says which one is used, and
Leaving Soon leaves a title alone that any `Keep` entry names. `overlay-pin` leaves such a title alone.

**Radarr with Lossless as well.** Lossless goes by the file; Keep and Efficient go by your lists, and the lists win:

1. A movie named in Keep or Efficient goes there even when its file is lossless x264, and out of `· Lossless` too.
2. The Lossless moves never take a movie out of Keep or Efficient.
3. A movie named under `Standard` leaves Keep or Efficient for its Lossless copy when its file is lossless x264, else
   for the base profile. A movie whose file isn't analyzed yet stays where it is (or, leaving a list, goes to the base).

A new movie with lossless sound waits in its base profile until your next Apply. The config check still passes, and says how
many wait. The upgrade search leaves those movies alone until then, so no upgrade search replaces it. Radarr itself still
can, when a better release turns up in its feeds before you apply.
A movie in a Lossless copy whose file is no longer lossless x264 waits the same way to go back to the base profile (1.3.1).
Queue cleaning removes nothing by itself meanwhile.

## Styles of your own (1.1.1)

A Managed library can have styles of your own beside Keep, Efficient and Lossless (`styles` in its entry
in `config/instances.json`; example: `config/examples/styles.json`). A style is built from `Standard` (the library's
own ladder) or `Efficient`, and changes one or more of:

- `places`: a rank's place in this copy only, as `rank_places` takes it (`"top"` or `"with:<rank>"`,
  [tiers.md](tiers.md#placing-this-versions-x265-ranks-in-one-library-111)).
- `scores`: a score of your own for one of the library's ranks (its x265 ranks, `t1` to `t3`, the legacy labels).
- `until`: the copy's until score.

```json
"styles": {
  "Cartoons": {"from": "Efficient", "places": {"megusta": "top"}},
  "Best Only": {"from": "Standard", "until": 5600}
}
```

Its titles go in `overlay.json` under its name, beside Keep and Efficient (`config/examples/styles.overlay.json`),
and the same rules hold: the lists only add, `Standard` is the way out, an unresolved entry stops every move out of
it. The plan creates the copy (`1080p · Cartoons`) the first time a title
moves into it; Apply scores it; verify checks its scores and until score, and runs the ladder's checks (gaps,
blocks, x264 under Tier 6, the size rules) on each style's scores as on the library's. Its notes about the
order of the ranks ([Ranks](tiers.md#changing-the-ranks-on-your-server)) cover each style too. A style changed so that files
in its copy score lower is listed under FILES DEMOTED like any change. A style name is letters and digits starting
with a capital, up to three words, not Keep, Efficient, Lossless or Standard; at most 8 a library. The title page
offers **Stage: style <name>** for each style of its library (and **Stage: Standard** to move a title back out), To
fix's bars **Stage selected: style <name>**, and a held compact collection suggests a style built from Efficient. Each
writes only the pending `overlay.json`; a style that is only staged (not yet in the live config) gets no button until
it is applied. The **Styles** page lists each library's styles (Standard, Keep, Efficient, Lossless and its
styles) with what each changes, where its upgrades stop and how many titles are in it. Its second tab, **Titles by style**
(1.1.2), lists one library's titles in each style from the last audit: files, size, x264 / x265 counts, main groups
and where the choice comes from (picked in Sonarr or Radarr, `overlay.json`, or a staged change). Filter and search,
tick titles and **Stage selected: Standard / Keep / Efficient / style**, at most 50 a press: it writes only the
pending `overlay.json`, then plan → Apply on Changes. A title Sonarr or Radarr holds in Keep or Efficient with no
`overlay.json` entry stays there until you stage another style for it; **Standard** is the way back to the base
profile.

The same x265 order as **Smallest files** ([tiers.md](tiers.md#smallest-files-125)) can be a style too, for the titles you
list and no others: `_for_single_titles` in `config/examples/smallest-files.json`.

## quality_profiles

Keyed by the **base** profile's name. Its copies (`1080p · Keep`, `1080p · Efficient`, `1080p · Lossless`) follow
it, and a style's own rule wins: Keep keeps upgrades off whatever `upgrade_allowed` says.

```json
"quality_profiles": {
  "1080p": {
    "qualities": [
      {"name": "WEB 1080p", "qualities": ["WEBDL-1080p", "WEBRip-1080p"]},
      "Bluray-1080p",
      "HDTV-1080p"
    ],
    "cutoff": "WEB 1080p",
    "upgrade_allowed": true,
    "language": "Original"
  }
}
```

The example config turns `features.profile_language_any` on for Radarr. Take that line out (or leave `language` out
here) before you paste this, or the config won't load.

- `qualities`: the allowed qualities, **highest first** (as the UI shows them). A string is one quality; an object is
  a group. Every quality the profile has stays in it: the ones you don't list keep their order below, not allowed. A
  live group with the same name keeps its id; a group you don't mention whose qualities you don't list stays as it
  is (not allowed). Names are the arr's own (`WEBDL-1080p`, `Bluray-2160p`, `Remux-1080p` …); a name the profile
  doesn't have stops the plan. When you set `qualities`, the tool's own quality merges (`merge_qualities`,
  `remux: replace`) and its BR-DISK rule stay out of that profile: your layout wins.
- `cutoff`: the quality or group to upgrade until (the UI's "Upgrade Until"; `cutoff` in the API). It must be an
  allowed top-level entry. The custom-format "upgrade until" score stays with the library's `thresholds`
  ([Score thresholds](#score-thresholds-thresholds)). If you change
  `qualities` and the old cutoff isn't allowed any more, the plan stops and asks for `cutoff`.
  The Profiles page checks the name when you press Stage, against what the last Apps check read (and the groups the
  plan makes first): a name the profile won't have is refused there, in the open form, with the names to pick from.
  Not read yet: it stages, and says the plan checks it.
- `upgrade_allowed`: true or false. Without it, the plan turns **Upgrades Allowed** on for every profile a
  managed (tiered) library names in `score_profiles`, and their Lossless and Efficient copies, as a
  `PROFILE` line (`Upgrades Allowed: off -> on`): a scored profile with upgrades off never upgrades, and the
  upgrade search skips its titles. Keep copies stay off; add-on and Read only libraries are never changed.
  Set `upgrade_allowed: false` to keep a profile's upgrades off; your value wins.
- `language` (Radarr only; Sonarr 4+ profiles have none): `"Any"`, `"Original"` or `{"id": N, "name": "..."}` with
  the id from `/api/v3/language`. Not together with `features.profile_language_any`.

A declared profile that carries no format scores gets these settings only, never scores. A Keep, Efficient or
Lossless copy of a profile named in `score_profiles` is the exception: the plan scores it with its base, even
before it carries a score of its own (1.1.0), so it needs no name of its own in `score_profiles`. A copy of a
profile that is scored only because it already carries scores (not named) is not scored for it.

## Score thresholds (thresholds)

The minimum score, the upgrade-until score and the upgrade step are **one setting per library**, not per profile:
`thresholds` in the library's entry in `config/instances.json`. Apply sets them in every profile the library scores
(its `score_profiles`, their Lossless copies and its styles; an Efficient copy keeps its own until score, a style its
own `until`, and a Keep copy never upgrades). A key you leave out keeps the default: the tier data's for a Managed
library (`minFormatScore` -1000, `cutoffFormatScore` 3700, or 4100 in Radarr, `minUpgradeFormatScore` 100, see
[tiers.md](tiers.md#profile-thresholds)), the pack's for a Language guards only library with a pack, and Radarr/Sonarr's
own for a Ladder library.

```json
"thresholds": {"cutoffFormatScore": 4200}
```

**Stage them on the page (1.1.2).** Profiles shows a **Score thresholds** block under each library that isn't Read
only: for each of the three, what Radarr/Sonarr has now in the profiles it scores, what your config asks for (or the
default) and what is staged, and a form to stage new values. The Ladder's profile line has the same three fields.
Stage writes only the pending `instances.json`, through the same staging as the other profile settings; plan, read and
Apply on Changes. Unstage takes it off Changes as any staged change.

- Whole numbers. The minimum and the until score from -100,000 to 100,000; the step from 1 (Radarr and Sonarr's
  least) to 100,000. A blank field is left as it is; **back to the defaults** takes the three keys out of your config.
- The minimum can't be over the until score (with the defaults for the ones you leave out).
- On a Managed library the ladder's own checks run on the staged config, as for a score change: a step over a gap
  the ranks keep (so a better rank would never replace a file) or one a tie-breaker reaches on its own is refused in
  those words.
- Never on a Read only library, nor on a Language guards only library without a pack (Optimizearr never sets its
  thresholds).

## delay_profiles

A list, matched to the arr's delay profiles by their **tags** (`[]` is the default profile). A tag name that doesn't
exist stops the plan (create it in Settings → Tags first). An entry whose tags match no profile is created.

```json
"delay_profiles": [
  {"tags": [], "preferred_protocol": "usenet", "usenet_delay": 0, "torrent_delay": 60,
   "bypass_if_highest_quality": true, "bypass_if_above_score": true, "minimum_score": 3700},
  {"tags": ["anime"], "preferred_protocol": "torrent", "torrent_delay": 0}
]
```

Keys: `enable_usenet`, `enable_torrent`, `preferred_protocol` (`usenet` / `torrent`), `usenet_delay` and
`torrent_delay` (minutes), `bypass_if_highest_quality`, `bypass_if_above_score` and `minimum_score` (bypass the delay
when a release scores at least that much). Usenet and torrent can't both be off. The profiles' order is not changed.

## release_profiles (Sonarr only)

A list matched by **name**. A name that two release profiles share stops the plan. One that doesn't exist is created
(it needs a required or ignored term).

```json
"release_profiles": [
  {"name": "No upscales", "enabled": true, "ignored": ["/\\bupscaled?\\b/i"], "indexer": null, "tags": []}
]
```

Keys: `enabled`, `required` and `ignored` (lists of terms; `/regex/` works as in Sonarr), `indexer` (an indexer's
name, `null` for any) and `tags` (names). On Sonarr 5 name an indexer: `plan` refuses to save a profile for any indexer
there, because Sonarr would store it as one that matches none ([Sonarr issue 9418](https://github.com/Sonarr/Sonarr/issues/9418)). Only the indexer's id and name are read; its settings are never kept.

**TRaSH recommends custom formats over release profiles** for anything that scores or ranks releases: a release
profile only accepts or rejects. Use one for a hard must / must-not term, and keep preferences in custom formats.

## quality_sizes

```json
"quality_sizes": {
  "WEBDL-1080p": {"min": 8, "preferred": 40, "max": 120},
  "Remux-2160p": {"max": null}
}
```

Per quality, in MB per minute as the arr's Settings › Quality sliders show them: `min`, `preferred` and `max`, any
of them (a key you leave out stays as the arr has it). `null` is "no limit" for `preferred` and `max`; `min` is
always a number (0 for none). Values run from 0 to 2000 on Radarr and 0 to 1000 on Sonarr, and must stay in order
(min ≤ preferred ≤ max, after the change too). Name a quality exactly as the arr does; one it doesn't have stops the
plan. Plan lists each change as `QUALITY SIZE ...`.

- **Radarr and Sonarr 4** keep sizes in Settings › Quality: the plan writes those definitions.
- **Sonarr 5** keeps them in each quality profile, so the same entry is written into every profile that has the
  quality (base profiles and their copies alike), never through the old definitions endpoint (the version gate refuses
  that one on Sonarr 5).
- **The size floor** (`features.size_floor`, 10 MB/min for the 1080p WEB/HDTV/Bluray qualities) leaves a quality
  whose `min` you declare alone: your value wins, and plan says so in a `note:` when it is under the floor.

The x264 size sweet spot ([tiers.md](tiers.md#how-size-and-unknown-groups-score-109)) is a score, not a quality size, so it is not set here. When two releases score the same, the arr's last tie-break takes the one nearer the quality's `preferred` size (the larger one when none is set).

**Suggested (1.1.0): Bluray-1080p `preferred` 95.** The size condition of a custom format is absolute GiB, but a quality size is MB per minute, which the arr multiplies by each title's runtime (a season pack per episode). So `preferred` is the one size setting that knows runtime:

```json
"quality_sizes": {"Bluray-1080p": {"preferred": 95}}
```

- 95 MB per minute is about 11 GB for 2 hours, 4.3 GB for 45 minutes and 2.1 GB for 22 minutes: the middle of the x264 sweet spot.
- It changes no score and no upgrade (upgrades go by quality and format score). It only decides between two releases that score the same, after protocol, indexer priority, seeders and age.
- Only `preferred`: a `min` high enough to reject a starved x264 would reject small x265 Bluray encodes first (they share the Bluray-1080p quality), and a `max` would reject big encodes outright.
- Small x265 encodes are not affected in practice: two tied x265 encodes are both under 95, so the nearer one is the bigger one, as the arr picks today.
- The Profiles page shows it beside the quality sizes of a Managed library, with a link that fills in the quality size form below (you press Stage, then Apply on Changes). The setup wizard proposes it the same way. Neither is offered where your config already sets a Bluray-1080p `preferred`, and Optimizearr never sets it for you.

**Runtime and size (1.1.1).** What can see a title's runtime, and what can't:

- **A custom format can't.** Radarr and Sonarr hand a format's Size condition the release's size as it is (Sonarr a
  season pack's whole size: `DownloadDecisionMaker` passes `Release.Size`, and the condition compares it with its
  min and max), never runtime, bitrate or an episode count. So the x264 size bands are absolute GiB: a 90- and a
  180-minute film at 9 GiB score the same, and a 22-minute episode reaches a band more easily than a 60-minute one.
  Per-episode bands by typical runtime would need a runtime the format never gets, so there are none; season packs
  get bands that assume 6 to 24 episodes instead ([tiers.md](tiers.md#how-size-and-unknown-groups-score-109)).
- **A quality size can.** min, preferred and max are MB per minute, and the arr multiplies them by the title's
  runtime; Sonarr adds up the runtime of every episode in a release, so a pack is sized per episode too. A
  Sonarr release whose runtime it can't tell yet (a new show with none listed) can be refused for that reason
  until Sonarr knows it.
- **Optimizearr can, on files you own:** `label-files small` and `label-files high-bitrate` read each file's runtime and label it by GB
  per hour ([tiers.md](tiers.md), Legacy labels).

**Minimums as a floor.** A quality's `min` rejects anything smaller for the runtime, so it is the place for a floor
against broken or starved releases, not for ranking. `features.size_floor` raises the 1080p WEB, HDTV and Bluray
minimums to 10 MB per minute where they are lower (about 1.2 GiB for 2 hours, 450 MiB for 45 minutes); it never
lowers a stricter one. Higher is not safer: the smallest encoders the ladder ranks share those qualities (Tier 8
compact x265 at about 1.4 GiB for 2 hours is 12 MB per minute, a Tier 7 at 2.5 GiB is 21), while a starved x264
at 2 GB per hour is about 32. Any `min` that rejects the starved x264 rejects the smaller x265 first. Leave `min`
at the floor, let the scores rank, and use `preferred` (above) for ties. A remux or 2160p quality is yours to
floor as you like; the ladder doesn't rank them.

The **Profiles** page shows each library's min / preferred / max per quality (per profile on Sonarr 5), with the
GB per hour each means, and a form that stages one `quality_sizes` entry into the pending instances.json (Read only
libraries have no form).

## Templates from TRaSH and Dictionarry

The **Templates** page (Profiles → Templates) lists the TRaSH Guides' and Dictionarry's ready-made quality profiles,
read weekly by the `profile-templates` job (off until you turn it on; Run now works). Each one is shown as the
`quality_profiles` entry it becomes: allowed qualities highest first, Upgrade Until, upgrades on or off and, on Radarr,
`Any` or `Original` language (Dictionarry's Sonarr quality names, such as `Bluray-1080p Remux`, are mapped for you).
**Stage** puts it into the pending instances.json for one library's base profile; plan, read and Apply it on Changes to apply
like any entry above. A quality name your arr doesn't have stops the plan.

What a template doesn't carry over: its **format scores** and score thresholds (this tool's own formats and
`thresholds` keep deciding which release wins), and any language other than Any or Original. A template whose
Upgrade Until isn't one of its allowed entries can't be staged. A library with `features.profile_language_any` keeps
that, and the template's language is left out. The entry records where it came from in `_template`. A template that
changed since the job's last run is marked **changed**.

## TRaSH custom formats and size presets

The Templates page's **Custom formats** and **Quality sizes** views list TRaSH Guides' non-tier formats (HDR, audio,
streaming services, language), their cf-groups, and their quality-size presets. They come from
`data/trash-formats.json`, a copy made from a reviewed TRaSH commit by `tools/vendor_trash.py` (never fetched while
the tool runs; NOTICE names the commit). No job is needed.

- **Stage** (one format) puts it into one Managed or Language guards only library's `custom_formats` with the score you type (0
  marks matching releases without changing which wins; TRaSH's score is shown beside it). **Stage the group** stages
  the group's required and default formats at score 0. Positive scores count in the bonus stack the x265 tier gap must
  stay above, and (Managed libraries, 1.0.9) in the room an unknown group's fully stacked x264 Bluray release has
  under the lowest listed x264 release (about 20 on Radarr, 40 on Sonarr), so Changes refuses one that would cross
  either.
- Formats TRaSH's `conflicts.json` lists together (SDR and SDR (no WEBDL), for one) are never staged into the same
  library; a same-named format the library keeps with `keep_formats` counts too.
- A format whose regex only .NET understands (a variable-length look-behind) is listed but can't be staged.
- A **size preset** stages every one of its qualities into the library's `quality_sizes` (a quality the library
  doesn't have is left out and named).

Each entry records its TRaSH id in `_trash_id` and its source in `_template`. Plan, read and Apply on Changes to apply.

## Backups, restore and stale plans

Backups (`backup`, and the one `apply` takes first) now hold the delay profiles, tags and, on Sonarr, the release
profiles. They always held the quality definitions (and on Sonarr 5 the profiles with their sizes), so
`quality_sizes` comes back the same way. `restore DIR --apply --understood` writes back each one that differs, and creates one deleted since; one made since the
backup is left in place and listed (a restore deletes no profile). Profile settings come back with the profiles.

The plan's fingerprint covers the delay and release profiles and the quality sizes too: edit one by hand between `plan` and `apply` and
`apply` refuses the plan. Re-plan.

Scores themselves, and why each rank sits where it does: [tiers.md](tiers.md). Live profiles next to the config on
the page: [status-page.md](status-page.md#ladder-styles-and-profiles). Undoing an apply: [safety.md](safety.md#backups-and-restore).
