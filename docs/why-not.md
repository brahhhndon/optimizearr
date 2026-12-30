# Why not, What if and the naming fix

"Why hasn't this upgraded?" is the question every upgrade tool gets asked most, and usually the answer means reading
logs from three apps. Optimizearr answers it for one title at a time, in one verdict, without searching or changing
anything. Two more tools answer the questions around it: **What if** shows how your own files would score if a
release group moved rank, and **Explain** shows how any release name scores and why. And if a top encode in your
library scores 0, the cause is almost always its file name: the **naming fix** below.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

**On this page:** [Why hasn't this title upgraded?](#why-hasnt-this-title-upgraded) · [What if](#what-if) ·
[Explain a release](#explain-a-release) · [The naming trap](#the-naming-trap)

## Why hasn't this title upgraded?

On **Upgrades → Upgrade search**, type a movie or series into **Why hasn't this title upgraded?** (`Title (2011)` or
`Title 2011` picks one year; add a season for a series). Accents don't matter, and any alphabet works. Each title page
has the same check as a **Why no upgrade?** link, and Seerr requests
on To fix link to it. One card per match shows:

- its files, and which list of the upgrade search each is on (x264 files waiting for an x265 encode, x265 files
  below their best rank, below the arr's cutoff, or missing, and the fix lanes: wrong audio language, 4K HDR, broken
  files; [the lanes](upgrade-search.md#what-it-searches)), with why a fix lane won't search a file it found, or the rule that keeps it out: Keep this copy, upgrades off, not monitored, not released yet, too small a gain (`cf_score_min_gain`), a lane
  turned off, x265 files that still score as unknown;
- what holds it now: skipped (snoozed), searched or grabbed recently, in the queue, waiting for the naming fix;
- its last searches by the upgrade search and [how each ended](upgrade-search.md#what-a-search-brought), the releases the arr rejected and why, and its place in the last plan;
- the answer in plain words, ending with what to do: "Nothing to do" only for a normal wait (searched lately, in
  line); a title you skipped names **Stop skipping**, one that isn't monitored names **Monitor…**, one waiting for
  the naming fix links it, and a title that isn't on the list says why (a Read only library, a library kind the
  search skips, or the first rule that keeps it out) and what you can do about it. A title in line says when its turn
  comes at the earliest, by the daily limit that is reached first. Config keys are on hover, not in the sentence.

Under the answer: **← Upgrade search**, **Check again** (the same lookup again) and the search's log. The command
line's `WHY NOT` line keeps the tool's own verdict.

It uses the same rules as the upgrade search and calls no indexer. From a terminal:
`arrtool.py why-not --title NAME [--season N] [--json]`; dashboards can ask `/api/why-not`.

If its searches bring nothing better in, **Skip in upgrade search** (7, 30, 90 days or for good) rests the
title, and **Stage: Keep this copy** stops upgrades for it altogether. How the lanes work:
[upgrade-search.md](upgrade-search.md).

## A file and a release score differently

Since 1.0.9 the same name can score differently as a release (what Interactive Search shows) and as a file you own. A big x264 Bluray from a group no list knows scores about 1300 as a release and 2515 as your file; a listed group's x264 file scores the sweet-spot bonus (`x264 kept`) whatever its size, while its Bluray release scores by size. The tool tells them apart with the 0-point format `File on disk` (the file name ends in `.mkv` or another media extension). **Explain** on a history row scores the release; a title's files score as files. An owned file never scores lower than before, except one whose extension `File on disk` does not list, such as `.mts` ([tiers.md](tiers.md#how-size-and-unknown-groups-score-109)).

A file can also score lower than any release of it because a format matches only stored files (an `MP4` format whose
condition is the `.mp4` ending). The card then says **Scored down by a file-only format**: which format, how much higher
its own release scores, and that grabbing the same release again would carry the same penalty (another group's MKV
would not carry an MP4 one). For a language format, check the audio first and leave the score alone. Otherwise changing
or removing that format in the arr is your call ([diagnostics.md](diagnostics.md#green-upgrade-arrows-on-a-file-whose-replacement-is-the-same-container)).

## What if

The ranks are one person's taste in encoders ([tiers.md](tiers.md)). Before you move a release group to another
rank, **What would change** on **Ladder → Groups** shows how your files and recent grabs would score after the move. It reads the snapshot the last `audit` and `groups-report` saved, so it calls
no API and changes nothing. A button stages the move; it goes live only through **Run plan → Apply** on Changes to
apply, and is saved as one line in `/config/rank-moves.json` on top of the image's ranks
([tiers.md](tiers.md#changing-the-ranks-on-your-server)). From a terminal: `arrtool.py what-if --move GROUP=TIER`.

The page starts from what you have staged and says so, so it shows the files as they would score after the next Apply.
A library that is staged to become Read only is answered as it is today, and the page says so.
Each file is scored whole, with your own formats, and held against the line where its own profile's upgrades stop: the
page says how many files better releases can replace from then on, how many no longer, and how many go down but still
can't be replaced (over their line, or in a profile that never upgrades).

## Explain a release

**Ladder → Explain a release** takes a release name (up to 50 at once) and shows what Radarr's or Sonarr's own parser
makes of it next to what the formats expect: the formats that matched and the score. Every queued download, history row and file on a title page has an Explain link. **Explain → Sandbox (no arr)**
(`/explain?sandbox=1`) scores names with this tool's formats alone, without asking an arr, and tests a regex of your
own against the same names. From a terminal: `arrtool.py explain --title A --title B [--offline]`.

**Would it replace your file?** For one release name, the library that holds the title answers first, in a sentence:
"Your file scores 1,895. This release scores 4,860, so it counts as an upgrade." It compares in the app's own order:
what the profile refuses, Upgrades Allowed, the goal, quality, proper or repack, then score. For a season pack it says
for how many episodes; Sonarr 4 refuses the whole pack when one of them is no upgrade, Sonarr 5 has a setting for it.

Some releases are refused whatever they score, and the answer says so (1.3.0): a pack of several seasons, a season that
hasn't all aired, a part of an episode, a release without an episode that your file also holds, and in Radarr a language
the profile doesn't want. A title that isn't monitored is never taken by itself. A proper is taken by itself only for a
file added in the last 7 days, and only when the app is set to upgrade to propers; a search can still take it.

Size limits, delays, release profiles, the queue and the blocklist aren't checked and can still stop a release. An answer
is kept for up to 10 minutes; the page then says when your file was read, with a link to read it again. The libraries that don't hold the title are folded under it. `--json` has the answer as `file`.

A name has no size, but Radarr and Sonarr also give points for size once they see the release. Explain reads the
profile's formats that ask for a size and works out the lowest and highest score this release can have. When that could
turn a no into a yes, or a yes into a no, it says so: "Can't tell without the release's size: by its name it scores 75,
and its size can bring that up to 1,365. Your file scores 600." A format that also asks for a language goes by the
languages the app found for the title (1.2.10).

The scores are the ones the app has now. When you saved a change to this library's points or goals and didn't apply it yet, the
answer starts with "It depends on the Apply". Look again after it.

When a release matched a format it shouldn't, that is a regex bug: [diagnostics.md](diagnostics.md#why-did-it-grab-that).

## The naming trap

Radarr and Sonarr score an existing file from its stored scene name, or from its file name when there is none, and
Sonarr's season-pack imports and Radarr's truncated names often leave none. With a bare naming format such as
`{Movie Title} ({Release Year})`, a file from a top x265 encoder carries no codec and no group in its name, so it
scores 0, and the arr happily "upgrades" it to a worse x264 release. `audit` counts these as **mis-scored files**;
**Library → Mis-scored files** lists them by cause.

The fix is a naming format that carries the quality, the video codec and the release group. The page walks it on
**Mis-scored files → Naming fix** (`/naming`), one step at a time:

1. **Preview the renames** (only reads).
2. **Set the format…**: a confirm page with each library's change (new titles only; folders untouched).
3. **Rename this one…**: one pilot title. Open it in your media server and check it still plays and matches.
4. Tick **I checked it in my media server…** and press **I checked the pilot**. Only then **Rename the next batch…** (10, 25 or 50 titles, a red confirm page).

A rename has no undo button (rename back in the arr), which is why the pilot comes first. The commands, the naming
presets for Plex, Jellyfin and Emby folder names, and what to do with files that still can't be parsed are in
[diagnostics.md](diagnostics.md#files-that-score-differently-from-releases).
