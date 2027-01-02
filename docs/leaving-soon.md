# Leaving Soon

Clear out what nobody watches without surprising anyone. Titles that match your rules (not played in a year, never
played since they were added, the disk filling up, …) go into a **Leaving Soon** collection in Plex, Jellyfin or
Emby for a grace period, so the household can see them and watch or request them; a household notification channel
can tell them ([notifications.md](notifications.md#leaving-soon-for-the-household)). A title someone watches in the
meantime comes back out, and so does one requested in Seerr when a `seerr` block is set, whatever your rules look at.
When the grace period is over, the next `plan` lists the rest as **UNMONITOR** and
`apply` (the CLI or the page's Apply) unmonitors them in Radarr/Sonarr, with every check `apply` already makes.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

**Nothing is deleted on its own, on any path.** Not a file, not a title in an arr, not a Plex item, not the
collection. Unmonitoring only stops Radarr/Sonarr from searching for and upgrading the title; the file stays where it
is. The one delete is the page's **Delete ticked…** button (below, off until you turn it on), after a danger confirm
page; it is never scheduled.

## Setup

On the page: the **Plex**, **Jellyfin** or **Emby** card on **Settings → Integrations**, then **Settings → Rules →
Leaving Soon rules**. Under the collection's name and grace period, **Libraries** has one row per Radarr/Sonarr
library that isn't Read only: its media server (the only one you have is the default), its library there (the names
the last Plex or Jellyfin/Emby check read are suggested) and the two rules that put a title in (watched more than, and
never played and added more than, in days). **Save libraries…** shows the change on a confirm page; it also adds the
library to that server's **Libraries the date fix may change** when it isn't there. A blank library takes it out of Leaving
Soon (only when the config file gives it no other rule). Leaving Soon itself is turned on with **Turn Leaving Soon
on…** at the foot of its card (a red confirm; **Turn off…** is a plain save): while it is off, the **Leaving Soon**
page says so once and lists the three steps (fill in the rules; **Turn Leaving Soon on…**, the same switch; turn on
the Leaving Soon sync on Settings → Schedule, behind its red confirm). While it is off, the page shows no Turn delete on…, no empty Undo or
Last run section, and the sync's state is said once ("never run"). It does show a [preview](#preview-while-it-is-off). The Rules card's pill
reads both switches: **Off** (or **Off: no library set**), **On, deleting off**, **On, deleting on**. The steps
below are the same settings in the config file.

1. A media server block: `plex`, `jellyfin` or `emby`, with the library in its `sections` (the only libraries this
   tool may change; the **Libraries the date fix may change** field on its card). A library's `"server"` is `plex`, `jellyfin`
   or `emby`. **Save libraries…** always writes it. Left out in a hand-written config, it is Plex when the config has
   Plex, else the only Jellyfin or Emby there is (with both Jellyfin and Emby and no Plex, each library names its
   own); adding or removing a media server on Settings → Integrations then writes the server such a library uses now,
   so it never moves without a word (the confirm page names it). Jellyfin's and Emby's collections are server-wide, so
   there is one Leaving Soon collection per server.
2. Watch history. Plex: optional `tautulli` (all users). Without it, Plex's own `lastViewedAt` is used, which only
   counts the account the token belongs to. With it, both are used (the later play wins). Jellyfin and Emby: every
   user's own played state (each user's last play of a title, from the server), for all the users the API key can
   see; disabled users are left out. No Tautulli is needed for them.
   **With two kinds of media server**, all of them are asked: a play on any of them can keep a title, and never picks one.
   Titles are matched by their TMDB or TVDB id, so a title without one there isn't seen. A play of a series on another
   server counts for all its seasons. A server that is off or can't be read stops the sync and the delete, and the page
   says which one: a play there may be the reason to keep a title. To leave a server out, turn its **Read watch
   history** off on its card on Settings → Integrations (`"watch_history": false`; it is on until you do). **A title watched
   only on that server is then no longer kept and can be deleted.** The Leaving Soon page and the Delete confirm say that its
   plays aren't counted. A Leaving Soon library that is on that server still reads it. With Plex left out, plays that Tautulli
   has still count, but only when the title has the same name in Plex as in Radarr or Sonarr, and the sync still stops when
   Tautulli can't be read. Plays from before you set up Tautulli are known only to Plex, so they no longer count. Right before
   each delete Plex is still asked what is playing: a title playing there at that moment is not deleted. A Plex that doesn't
   answer within 5 seconds, or answers with an error, stops nothing. Plex without Tautulli tells only the plays of its token's own account, and both pages say that. A server that lists no library, or one
   movie or TV library there that lists no title, stops them too, since its disk may be away: the message names the library. Add a
   title to a library you never filled, or take it out there. A library that
   mixes movies and TV, or one for home videos, isn't read, and the page names it. Titles there without an id, and played
   episodes under no show, are counted on the page.
   **With two libraries of the same kind on one server**, such as HD and 4K, a play in the other library keeps the title too
   (1.3.2). It never picks one. A library there that can't be read stops the sync and the delete, and the page names one that
   lists no title, or that isn't read because it mixes movies and TV or is for home videos. With that server's **Read watch history** off, only the library itself is read. Plays of a Jellyfin or Emby user that is turned off there don't count.
3. Optional: `seerr`, needed for `not_requested_within_days` and `keep_requested_by`. With it set, a request newer than
   the day a title entered takes it out again, so every run and every delete reads Seerr, and stops when it can't. A delete reads it
   again before each title (1.3.1). A title whose request has no date doesn't enter.
4. A `leaving_soon` block (see `config/instances.example.json`):

```json
"leaving_soon": {
  "enabled": false,
  "collection": "Leaving Soon",
  "grace_days": 14,
  "warn_days": 3,
  "unmonitor": true,
  "libraries": {
    "radarr": {"section": "Movies", "watched_more_than_days": 730, "never_played_added_more_than_days": 365,
               "min_age_days": 180, "exclude_played_within_days": 90, "not_requested_within_days": 180,
               "keep_requested_by": ["alice"], "max_per_run": 20}
  }
}
```

5. Leave `enabled` at `false` at first. Press **Preview now** on the **Leaving Soon** page (or run `python3 arrtool.py
   leaving-soon`; both only read), and check who would enter and why. Then set `enabled` to `true` and turn on the job on Settings → Schedule.
   `enabled` is a writer switch: from then on the job fills the collection, and the next plan offers the titles past
   their grace period for unmonitoring.

On the page, each title has **Keep this copy**: it holds the title out of Leaving Soon now and stages it as a Keep
this copy entry on Changes to apply (plan and Apply make it stay). A library that takes no Keep entry (no Keep
profile) shows **Hold out (this run only)** instead, which keeps the title off the list only for now.

## Preview while it is off

With a media server and a library's rules set, `leaving-soon` without `--apply` shows who would enter, and why, before
you turn anything on. The page shows the same list under **Preview: who would enter**. **Preview now** on the page runs that same
command (1.3.0).

- It only reads. No title goes into a collection, no days are counted, and no notification is sent.
- The preview's titles have no button, tick box or date. **Keep this copy** works after Leaving Soon's first sync, not on a preview.
- `--apply`, the scheduled sync, a plan's unmonitor and **Delete ticked…** all refuse while Leaving Soon is off, also
  with a preview there.
- With no library, no media server, or a rule that needs Seerr without Seerr, it says which one is missing.
- `leaving-soon --title NAME` and **Why is it in, or not?** work while it is off too.

Once you turn Leaving Soon on, the preview leaves the page; its first sync fills in **Last run**.

## Rules

A title is picked when **a rule matches**:

- `watched_more_than_days`: its last play (Tautulli or Plex; on Jellyfin or Emby, each user's played state) is
  longer ago than this. On Jellyfin or Emby a title someone started and nobody finished counts as played, so it isn't
  "never played" and `exclude_played_within_days` protects it, but not as watched, so this rule leaves it alone, or
- `never_played_added_more_than_days`: no play in the watch history read (the longest rule window, at least
  `tautulli.days`), and its files have been there longer than this, or
- `tag_schedules` (below): it carries an arr tag with its own schedule and its files have been there longer than it,

and **no exclusion holds**:

- it is in Keep this copy (the overlay's `Keep` list, or a Keep profile)
- the library is Read only (`mode: protect`): such a library can't be listed at all
- it is not monitored, or has no file, or isn't in the media server's library
- it was added, or its first file came, less than `min_age_days` ago
- it was played in the last `exclude_played_within_days`
- it was requested in Seerr in the last `not_requested_within_days`, or by anyone in `keep_requested_by` (Seerr
  display name, user name, Plex user name or email; any time)

"There longer than" counts from the day the files first came, never before the title was added: a movie can wait on the
list for a year before it downloads. An upgrade doesn't start the days again (the arr's history says when the first copy
came), a file deleted and downloaded again does.

**Something new came.** A title watched long ago stays out for 30 days after something new came: a movie's file, or the
first episode of the season that began last; later episodes of that season don't start the days again, so a weekly show
is kept 30 days a season, not for good. With `per_season` each season has its own 30 days.

**Not known is never "never played".** When a play can't be ruled out, the title stays, and the page says why:

- The watch history must be older than the rule. With Tautulli (Plex) it starts at Tautulli's first play. Plex alone,
  Jellyfin and Emby keep no log, so it starts at the oldest play the server still has in that library. A library
  nobody has played anything in yet has no history, so nothing there is called never played.
- A title no Jellyfin or Emby user's list holds, or one the server calls played without a date, stays.
- Tautulli's archived users and libraries count too, also for `require_all_users_watched`.
- An answer without its list, or one that stops short of its own total, stops the run with nothing changed: plays,
  playlists, collections, labels and tags, requests and watchlists.
- A title with a tag Radarr/Sonarr gives no name for stays: it could be a keep tag.
- A series whose history in Sonarr can't be read stays; the others are still judged.

The last read before a delete keeps the same rules: an item or season the server doesn't list any more is not deleted.
**What counts as a play there** is any play since the title entered Leaving Soon, on any media server you set up, by
anyone, finished or not:

- one that is running now, from the media server's own list of sessions (Plex, Jellyfin and Emby)
- one stopped halfway, whether or not Tautulli calls it watched, read from Tautulli at that moment and never from the
  6-hour cache. Tautulli keeps no play shorter than its own ignore time (two minutes unless you changed it)
- without Tautulli, Plex dates only the plays of the token's account: another user's play counts only while it runs
- Jellyfin gives a title someone watched before no new date when they start it again and stop in the first minutes

Plays are matched by title and by the Plex item itself, so a show the arr
and Plex name differently is never called never played. A play found only by its item keeps a title; it doesn't count for
`watched_more_than_days`, since a rebuilt Plex library can give one title's item number to another.

At most `max_per_run` titles enter per run (20 when a library doesn't set it), oldest activity first (or `order_by`, below); the rest wait
for the next run, and the page and report give only their number. A source a rule
needs (Tautulli, Seerr, the media server, the arr) that can't be read stops the run with nothing changed.

## Commands

```bash
python3 arrtool.py leaving-soon                      # only reads: what would enter and leave, and why
python3 arrtool.py leaving-soon --apply              # sync the media server's collection (journaled)
python3 arrtool.py leaving-soon --undo JOURNAL       # what an undo would change
python3 arrtool.py leaving-soon --undo JOURNAL --apply
python3 arrtool.py plan                              # lists UNMONITOR for titles past their deadline
python3 arrtool.py apply <plan file>
```

`--apply` adds new candidates and takes out titles that no longer match (watched, requested, put in Keep, unmonitored
or gone since). It only ever takes out titles it put in: one you added by hand stays. So does one it added itself when an
older copy of `/config` came back since, for it no longer knows it: take it out by hand, and it is held out like any other. The state is saved after each
title, and a title an interrupted run added is known from its journal, so it never counts as yours. A title you take out of the
collection in Plex, Jellyfin or Emby is held out for 30 days or until that library's rules change; so is one an undo took out,
and one that came out because someone played or requested it after it entered.
Choosing another Plex library is no such hold: titles that still match start again there with new days, and the old library's
collection stays as it is until you delete it in Plex.
Two libraries can use one Plex library (an HD and a 4K Radarr): each has its own titles and days, and a title leaves the
collection when neither has it there any more.
The hold starts at the next sync, but Delete ticked… and plan's unmonitor already keep the title: they read the collection again first.
`<state_dir>/leaving-soon-state.json` records when each title entered (merged per instance, so `--only` touches only
its own libraries); the grace deadline is that date plus `grace_days`. A longer `grace_days` counts for the titles
already in it; a shorter one only for titles that enter later. If that file can't be read, every Leaving Soon
run (and Keep, and plan's unmonitor step) stops until it is restored or moved aside: it is never taken as empty, which
would drop your Keep holds.

**When the server's clock was wrong (1.3.1).** A title that entered while the clock ran ahead has an entry date later than now. A play
or a request since the last run, at most one grace period back, takes it out all the same; its deadline stays the late one. When a
title's whole grace period passed between two runs, because the clock was behind or the job was off, nobody was warned: the next run
gives it a new grace period and a new notice, once, and Delete refuses it until then. A clock that was behind by less than the grace
period can't be told from a normal one: such a title has that many days fewer.

**When its library lists no title (1.3.1)**, and titles of it should be in the collection, the run stops and changes nothing: the disk may
be away. If the library is empty on purpose, take it out of Leaving Soon.

A collection must be a regular one: a smart
collection by the same name is refused.

## The unmonitor step

`plan` offers a title for unmonitoring only when:

- its deadline has passed, and it is in the collection now: plan and apply read the collection again (1.3.1), so a title taken out
  by hand is kept from that moment. When it can't be read, none is offered and plan says so
- the last good collection sync is under 48 hours old (it re-checked the rules); otherwise plan prints a note to run
  `leaving-soon --apply` first
- it is still monitored, has the same tmdb/tvdb id, and isn't in Keep now
- `leaving_soon.unmonitor` is true

`apply` keeps every refusal it has (stale plan, changed tool/config, Read only library, upgrade search lock, version gate) and
re-derives the list: a planned unmonitor that plan wouldn't offer now (watched since, back in Keep, hand-added to
the plan file) is left out. The write is `PUT /movie/editor` (or `/series/editor`) with the ids and
`"monitored": false` only, read back afterwards. The next collection sync then takes the title out of the collection.

## Delete after the grace period

Off until `leaving_soon.delete.enabled` is true (the config, or the **Turn delete on…** button, which saves it after a
confirm page). That confirm puts the risk on its own **What can't be undone** line (a deleted file comes back only
from its arr's Recycle Bin) and lists each Leaving Soon library's Recycle Bin as the Apps check last read it: set, none
(gone for good), or not known yet (press Check again on Apps). The page's **Past the grace period** section lists the titles whose grace period is over, with size and
path, and why any can't be deleted. Tick some, press **Delete ticked…**; the confirm page has a red banner, each title
with its size and path, the total, each arr's Recycle Bin (`GET /config/mediamanagement`), and a required tick box
"I understand the files are deleted". When an arr has no recycle bin a second one is required: "no recycle bin: this
can't be undone".

Each title is checked when the confirm page is built and again in arrtool right before its delete (the record read
again, its tags read again): still a candidate by the rules, past its grace period, not played or requested in Seerr since it entered, not
in Keep or tagged with a keep tag, not held, not one you added, and its folder used by no other library (every other
Radarr or Sonarr is read; one that doesn't answer stops the title). When another library's file isn't where its app says,
the title stays too: it can be this one, renamed or moved. That holds for every file of the same title, wherever its folder is
(1.3.2), so a missing HD file also holds the 4K one. The page names the library and the file. Look for it first; when the title's folder got a new
name or place, set that there (Edit → Path). Rescan it there only after that, or when you are sure that the file is gone for good: a scan
that doesn't find the file makes that library forget it, and then the delete goes ahead. Radarr and Sonarr also scan by themselves (every 24 and 12 hours, unless Rescan after refresh was changed there),
so this keeps a title only until such a scan.
If that app means another folder by the same path, delete the title in Radarr or Sonarr. Without storage folders
(`storage.path_map`) for both libraries nobody can look, so a title that another library has too is kept.
A whole title whose size changed while the confirm page was open
(a better copy came in) is skipped too, and so is a series kept by season when one of the seasons listed there changed size:
open the page again. A Radarr or Sonarr that runs on Windows gives paths such as `D:\Movies`; the checks need Unix paths, so
none of its whole titles is deleted from here. A title that fails is skipped with the reason; the
others go on.

| Library | Call |
|---|---|
| Radarr | `DELETE /api/v3/movie/<id>?deleteFiles=true&addImportExclusion=<add_import_exclusion>` |
| Sonarr | `DELETE /api/v3/series/<id>?deleteFiles=true&addImportListExclusion=<add_import_exclusion>` |
| Sonarr, `per_season` | those seasons unmonitored first (`PUT /api/v3/series/<id>`), then `DELETE /api/v3/episodefile/<id>` for each of their files |

**Unmonitoring a season and its episodes.** Sonarr's own code sets every episode of a season to match when a
`PUT /series/<id>` changes that season's `monitored` flag (checked against Sonarr's v4/v5 source,
`SeriesService.UpdateSeries`). It does this only when the flag changes, so a season already unmonitored keeps whatever
its episodes were, and the bulk series editor does not do it at all. Sonarr v3 was not checked against source.
Optimizearr does not rely on it:

- After a per-season unmonitor it reads every episode of those seasons and stops, before any file is deleted, if one is still monitored.
- That stop repeats every run until you fix it, for example when the season was already unmonitored but some of its
  episodes were not. The refusal says how. In Sonarr, on the series page, either:
  - switch those episodes to unmonitored, or
  - switch the season to monitored, then back to unmonitored (that sets every episode in it).

  The next run then goes ahead.
- The page counts how many of the titles deleted in the last 60 days are back in the library, and after how many days (1.3.0). It
  says "back", not why: a restore looks the same as a new request. A title no audit has looked for since is counted apart.
- Turning `per_season` off while a season is in Leaving Soon gives the whole series a new grace period, and a new notice.
- A title monitored again after Leaving Soon unmonitored it gets a new grace period too, from the next run on (1.2.11). After it the title can be
  deleted, monitored or not. Press Keep to hold it for good.
- Turning a season on with **Monitor** sets all its episodes on, including ones you had switched off by hand.
- The checks that decide whether the upgrade search will look at a file (To fix, the fix lanes) read the season's flag and each episode's own flag.

| Key (`leaving_soon.delete`) | Default | |
|---|---|---|
| `enabled` | `false` | shows the tick boxes and the button |
| `max_per_batch` | `10` | titles per confirm; never over 50 |
| `allow_protected` | `false` | has no effect: a Read only library can't be in Leaving Soon at all |
| `add_import_exclusion` | `false` | the arr's import (list) exclusion on the delete |

While `add_import_exclusion` is off, something else may add a deleted title again: an import list, or a monitored Radarr
collection the movie is in. The confirm page names each such collection (or says the collections couldn't be read).

When the arr gives no clear answer to a delete (a time-out, a gateway's error), the title is read once more. It counts as
deleted only when the arr itself says it has no such title: a "not found" from a proxy while the arr restarts doesn't
count. Otherwise the result says it may or may not have been deleted, and nothing is sent again.

Each delete is journaled before it is sent and again with its outcome in `journals/actions-*.jsonl` (title, ids, path,
size, recycle bin; never a key or the arr's record), and shows on the Activity log. There is no undo here: restore from the
arr's Recycle Bin. The arr client allows only these exact paths, and only the ones this run named.

**When a torrent still holds the space.** A file hardlinked from a download is one file with two names. Deleting the
library's name frees nothing while the torrent still uses the other. The confirm page says so ("Frees 0.0 GB of
12.4 GB; … stays on disk"). The space comes back when that torrent and its files are removed, which
Leaving Soon never does: remove it in your torrent client once it has seeded enough.

**Clear in Seerr.** The confirm page has "also clear its request in Seerr" (on when a `seerr` block is set): each of the
title's requests (`DELETE /api/v1/request/<id>`), then its media entry (`DELETE /api/v1/media/<id>`, Seerr's Clear
Data), so it can be requested again. While another library still has the title with a file, only the requests of this
library's kind go (4K or not) and the media entry stays: Seerr has one entry for both. A season delete keeps the request. A title Leaving Soon only unmonitored has
**Clear in Seerr…** (one title, its own confirm page, no arr call).

## More rules

Per library, each optional, and it only reads:

- `disk_tiers`: `[[5, 15], [10, 30], [20, 60]]` means below 5 % free on the disk under the library's root folders (the
  arr's `/rootfolder` and `/diskspace`) the day rules become 15 days, below 10 % 30 days, below 20 % 60 days; never
  longer than the rule itself. Unknown free space: the normal rules. A title that came in by such a step stays, with its
  date, until free space is 2 points over that step's line (12 % for the 10 % step), or while free space can't be read.
  Meanwhile nothing of it is unmonitored or deleted: that needs the rules of the day to match.
- `keep_tags` (default `["keep"]`): an arr tag with one of these names (any case) keeps a title out. `[]` turns it off.
- `skip_favorites`: a movie or series any user marked a favorite (a season or episode counts for its series) on the
  library's own Jellyfin or Emby stays out. A favorite on another media server of yours doesn't count, though a
  play there does. Plex watchlists are not read; the page says so.
- `skip_requested_days` / `skip_requesters`: other names for `not_requested_within_days` / `keep_requested_by`.
- `per_season` (Sonarr): each season with files is judged on its own (its newest episode file's date added, the
  season's own last play in Plex or Jellyfin/Emby; a Tautulli play counts for every season; specials never). The
  unmonitor and the delete touch only the seasons that match. When the media server doesn't list a season Sonarr has
  files for, or lists fewer episodes of it (it numbers them otherwise, or hasn't scanned them), the whole series stays.
- `skip_watchlisted`: a title on any user's watchlist in Seerr stays out (Seerr's own watchlist, and the plex.tv
  watchlist Seerr reads for a Plex user). Every user's watchlist is read through the Seerr API
  (`GET /api/v1/user`, then `GET /api/v1/user/<id>/watchlist`, every page); a read Seerr says failed stops the run
  with nothing changed. When plex.tv can't be read, Seerr answers as if the list were empty; when it is slow, Seerr can
  leave out a title it still counts. So when a list that held titles comes back empty, or loses some that way, every
  title that was on any watchlist then still stays out for 30 days, and the page says so. The 30 days count for each
  user's list, the titles for all of them together: when another list empties meanwhile, they stay out until its 30 days
  are over too. A page that names none of the titles Seerr counts on it stops the run.
  A list that never held any looks really empty: the page counts those. A user with titles on Seerr's own watchlist gets
  only those from Seerr. Which user listed a title is never kept (only hashes and counts, in
  `leaving-soon-watchlists.json`). A title without a TMDB id stays out (it can't be checked).
- `keep_until_requester_watched`: a title requested in Seerr stays out until one of its requesters (Seerr display name,
  user name, Plex user name or Jellyfin user name) has a finished play of it: in Tautulli for a Plex library, in that
  user's own played state for a Jellyfin or Emby library.
- `require_all_users_watched`: `"all"` (every user with a play in the history window) or a list of user names as
  Tautulli, Jellyfin or Emby shows them. The title stays out until each of them has played it. Plex: a finished play
  in Tautulli, and a play older than the window counts as unknown, so the title stays out (needs the `tautulli`
  block). Jellyfin and Emby: each user's own last play of the title (the server keeps no log, so a play counts
  whenever it was; a play with no date, or one stopped halfway, doesn't count). The names are compared hashed, in memory, and never written.
- `sonarr_status`: `ended`, `continuing` or `any` (default). A series whose status Sonarr doesn't give stays out.
- `keep_franchise_watched_days` (Radarr): a movie stays out while another movie of its Radarr collection (the same
  `collection.tmdbId`) was played in the last N days, on any media server Leaving Soon reads. When that movie was played but nobody knows
  when, it counts as played now.
- `min_size_gb`: only titles at least this big on disk. A title whose size is unknown stays out.
- `order_by`: the order titles enter in when more match than may enter: `activity` (oldest play or add first, the
  default), `size` (largest first) or `gbh` (most GB per hour of video first; Radarr's `runtime`, or Sonarr's episode
  `runtime` times its episode files; a title without a runtime goes last).
- `free_target_gb` or `free_target_percent`: pick only enough titles to reach this much free space on the disk under
  the library's root folders (the arr's `/diskspace`), counting what is free now and what is already in the
  collection. Still capped by `max_per_run`. It only chooses which titles enter; nothing is freed until the grace
  period, the unmonitor and your delete. Free space unknown, or already at the target: no title enters, with a note.

- `tag_schedules`: `{"7d": 7, "30d": 30}` maps an arr tag (any case) to days: a title with that tag is picked once
  its files have been there longer (a season's newest file with `per_season`), whatever the play rules
  say. The shortest schedule of its tags counts. It only adds candidates: every exclusion above still wins. A library
  may have only `tag_schedules` as its rule.
- `keep_latest_episodes` (Sonarr, needs `per_season`): the seasons that hold the series' newest N episode files
  (by season number) never leave. Seasons are what leave, so a season with one of them stays whole.
- `favorites_users` (with `skip_favorites`): only these Jellyfin/Emby users' favorites keep a title out (names
  compared in memory, never written).

Fixed title properties, each optional; each only **keeps titles out** unless they match, and a fact that can't be
read keeps the title out:

| Key | A title stays a candidate only when |
|---|---|
| `rating_below` / `rating_above` | its rating is below / above the number. Radarr: `rating_source` `tmdb` (default), `imdb`, `trakt`, `metacritic` or `rottenTomatoes` (the last two count to 100); Sonarr: its one rating. No votes: unknown |
| `genres_in` / `genres_not_in` | it has one of / none of these arr genres |
| `labels_in` / `labels_not_in` | it has one of / none of these labels (Plex labels; Jellyfin and Emby tags) |
| `resolution_in` | every file is one of `2160p`, `1440p`, `1080p`, `720p`, `576p`, `480p`, `360p` |
| `video_codec_in` | every file's codec is one of `h264`, `hevc`, `av1`, `vc1`, `mpeg2`, `mpeg4`, `vp9` (`x264`, `x265` are read as h264, hevc) |
| `skip_in_playlists` | it is on no playlist: Plex, the token's account's video playlists (smart ones too); Jellyfin and Emby, every user's playlists (they belong to their users). An episode counts for its show |
| `skip_in_collections` | it is in no other collection (`true`), or none of the named ones (Plex: the library's collections; Jellyfin and Emby: the server's) |

A label, a named collection or a tag in `keep_tags` that no title has keeps nothing. It may have been renamed, or be gone. The
run, the page and the Delete confirm say so, and nothing stops for it. The default tag `keep` is the exception: when no title
has it, nothing is said, because most people never use it. If you do use it, check now and then that Radarr or Sonarr still has it.
A list that can't be read does stop the run.

The page's rows show which rule put each title there (`watched_more_than_days`, `tag_schedules: 7d`, `per season:
...`), and **Rules per library** lists each library's rules, marking the ones that put titles in.

Top-level, also optional:

- `warn_days` may be a list, e.g. `[7, 3, 1]`: each title's deadline is announced once at each.
- `efficient_first: {"enabled": true, "second_grace_days": 30}`: a title past `grace_days` is first offered for
  staging as **Efficient** (the Leaving Soon page marks it "stage as Efficient"; tick it and press **Stage selected:
  Efficient**, then apply the plan on Changes to apply). Nothing is staged on its own. Only after `second_grace_days` more with
  still no play does plan offer the unmonitor and the page offer the delete. The grace period is never shortened:
  the final deadline is `grace_days` + `second_grace_days`. Keep titles and Read only libraries never enter at all.
- `plex_promote: {"home": false, "shared_home": false, "recommended": false}`: pin the Leaving Soon collection to
  your Home, your Friends' Home, and/or Recommended in each Plex library. See "Plex promotion" below.

`leaving-soon --title NAME` (only reads) shows, for each title whose name is NAME (or contains it), every check in
order and the one that keeps it out, with its Leaving Soon dates. Each title's page gives the command to paste.

## Notifications

The container's `leaving-soon` job (off until `service.jobs.leaving-soon.enabled` is true; daily at 02:45) puts two
lines in the daily digest: titles that entered the collection, and titles whose deadline is within `warn_days`
(said once per title, or once per threshold with a list). With `efficient_first`, a third line lists titles past
the first grace period. Each line names the season when only some seasons are in, and gives each title's own date,
soonest first. It says that watching a title keeps it only where the rule that picked it looks at plays. A title the
media server refuses makes the job fail, and the lines about the others are sent all the same; a line a stopped run
couldn't hand over goes out with the next run. A notification target with `"only": ["leaving soon"]` (Settings → Notifications, "Leaving Soon
only") is a household target: it gets these Leaving Soon lines when the job runs, and nothing else. 

**Per-requester notice (opt in).** A notification target with `"requester": "alice"` (Settings → Notifications,
"For one requester only"; a Seerr display name, user name, Plex user name or email) gets only that person's notice:
when the job's run puts a title they requested in Seerr into the collection, or it reaches a warning, one push lists
how many and which titles, and when each leaves. No other target and not the digest gets it, and that target gets
nothing else. Needs the `seerr` block; the job's log file has the name's hash, never the name, and the pages show
neither. The **Leaving Soon** page (Media server) lists the titles with their reason and grace deadline,
the last run's adds and removals, and the dry-run commands. There is no Run now for the job (it writes to the media server).

## Plex API

The collection calls are the ones python-plexapi makes (`plexapi/collection.py`, `plexapi/library.py`,
`plexapi/server.py`, https://github.com/pkkid/python-plexapi):

| what | request | python-plexapi |
|---|---|---|
| list collections | `GET /library/sections/<id>/all?type=18` | `LibrarySection.collections()` (search with libtype `collection`) |
| members | `GET /library/collections/<id>/children` | `Collection.items()` |
| create | `POST /library/collections?uri=…&type=1\|2&title=…&smart=0&sectionId=<id>` | `Collection._create` |
| add | `PUT /library/collections/<id>/items?uri=…` | `Collection.addItems` |
| take out | `DELETE /library/collections/<id>/items/<item id>` | `Collection.removeItems` |
| machine id for `uri` | `GET /` (`machineIdentifier`) | `PlexServer._uriRoot()` |

### Plex promotion

`plex_promote` makes one more call, the one python-plexapi's `ManagedHub` and Maintainerr use:
`POST /hubs/sections/<library id>/manage?metadataItemId=<collection id>&promotedToRecommended=0|1&promotedToOwnHome=0|1&promotedToSharedHome=0|1`.
**Unverified:** this tool's author has not run it against a live Plex server, and it may need Plex Pass. The code
allows exactly that path, those four parameters with 0/1 flags, and only the id of the collection this tool found by
its name (never a smart one). It is sent only when the wanted flags differ from the last ones sent, journaled before
and after; the last flags are in `leaving-soon-promote.json`. If Plex gives no clear answer, the next run first reads
where the collection is pinned (`GET` of the same path, as python-plexapi's `Collection.visibility()` does) and sends
the call again only when Plex says it isn't there. If Plex can't say, each run
notes it (no failure) and sends nothing until you change `plex_promote`: look in Plex.
`leaving-soon --undo JOURNAL --apply` sends the same call with every flag 0, and later runs leave it
unpinned until you change `plex_promote`. Jellyfin and Emby are not
promoted: neither has a Home or Recommended pinning this tool can set for a collection, so the run and the Leaving Soon
page say so instead.

`uri` is `server://<machineIdentifier>/com.plexapp.plugins.library/library/metadata/<ratingKey>`. The "take out"
DELETE removes the item from the collection only; the item, its metadata and its files stay. The code refuses any
other write path, and a redirected Plex write is refused (`_PlexRedirect`). Every write is journaled before it is sent
and again with its outcome. An undo never deletes the collection a run created; delete an empty one in Plex if you
like.

## See also

- [integrations.md](integrations.md#plex) and [integrations.md](integrations.md#seerr): the Plex, Jellyfin, Emby,
  Tautulli and Seerr blocks Leaving Soon reads.
- [notifications.md](notifications.md): the household target and the per-requester notice.
- [safety.md](safety.md#every-undo): **Undo this run…** and what the delete can and can't take back.
- [storage.md](storage.md) and [trends.md](trends.md#disk-forecast): the other ways to free space, and when the disk fills.
