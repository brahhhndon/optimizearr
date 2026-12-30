# Trends and reports

A tool that works slowly in the background is hard to trust: is the upgrade search getting anywhere, or just
spending indexer hits? Optimizearr keeps score. **Trends** tracks each library's x265 share, its mis-scored files and
the upgrade backlog with a burn-down and an ETA, and free space with a forecast of the day each disk fills.
**Upgrades** measures what each import really saved, from the arr's own history. The **Weekly report** puts the week
on one page and on your phone. Before any of it, **Estimate** works out from your own files what the plan could save.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

**On this page:** [Before you apply: Estimate](#before-you-apply-estimate) · [Trends](#trends) ·
[Disk forecast](#disk-forecast) · [Space saved](#space-saved) · [Weekly report](#weekly-report) ·
[Indexers](#indexers) · [On a dashboard](#on-a-dashboard)

## Before you apply: Estimate

**Changes to apply → Estimate** (`arrtool.py simulate`) takes the x264 files an x265 encode would replace and works
out roughly how many GB that frees, from your own files: GB per hour at the same resolution, so short films don't make
long ones look small. It reads the last audit's snapshot, calls no API and changes nothing.
It counts the files the upgrade search would take: monitored, under their own
profile's line where upgrades stop, and either x264 or far enough under the best rank (`sweep.cf_score_min_gain`). The
search's guards (a file you picked by hand, for one) aren't asked, so the search can take fewer. With fewer than 5
files of a known running time on either side it says "unknown" rather than guess (the audit notes running times since
1.3.0, so run one after the update), and the page labels every number an estimate.
Under each library, **What really happened here** (1.1.9) checks the estimate: how many of its searches for a better copy
brought one (from 50 known results), and what the x264 files x265 replaced in the last 30 days weighed before and after
(from 20 files; from then on it stands above the estimate). Until then it says it is too early.
Points of your own formats that are only in Radarr or Sonarr count too: from the last plan, or from the last audit when the
config changed since that plan.

## Trends

**Trends** (`/trends`, Library in the sidebar) follows each library through its nightly audits (kept in
`state/history/`, up to 90 days, and copied into the [state database](safety.md#the-state-database); Read only libraries aren't drawn, and the page says "Not checked" for them). It
says how much history there really is (the Per library heading: "since Dec 9 · as of Dec 15", the history's last point
said once there), and its Libraries tile counts the libraries scored and the Read only ones ("4 scored · 1 Read only").
The Library audit card's age is the one Mis-scored files gives the same audit. Until a forecast can be drawn it says
which one is still to come and when: the disk forecast after a week of nightly audits, the backlog's pace after about
2 weeks. The x265 share, mis-scored files, below your quality and free space each have a line, with one point a day (that
day's last audit), and a gap where a day had none. With more than one library, a larger chart above the table draws one of
them for every library; it opens on the x265 share:

- **x265 share,** with the codec mix: the number that should rise as the upgrade search works. Its line's height stands for
  at least 10 points, so a small move looks small.
- **Mis-scored files:** files whose names hide their codec or group ([why-not.md](why-not.md#the-naming-trap)); it
  should fall to near zero after the naming fix.
- **Below your quality** (the arrs' Cutoff unmet), with a burn-down: "412 → 371 in 14 days, about 19 weeks at this pace". The ETA is the last 14
  days' pace, so it moves as the search speeds up or a batch of new titles arrives. No time is given while the fall is
  slowing (under 90% of the 14 days before, 1.2.10): some of these files have nothing better, so the time would only grow.
- **What is left** (1.2.10): each Managed library's files in three numbers that add up. *Nothing left to gain* in score (or less than the search's smallest gain), *can
  still get better* (the Estimate's own numbers), and *left alone* (on profiles with upgrades off, not monitored, or specials
  the search skips). It counts the files of the last audit with the scores of the last plan, so it needs a plan.
  - Once the upgrade search has made its list (1.2.11) the table also says why files wait. *Asked 3 times or more*: the last three
    searches or more took no better copy, by their own results, and the search asks again after a longer rest. *Waits*: a safety check holds the file, its
    kind of search is off, or it isn't in the search's list yet. *Left alone* then also has what you skipped or picked by hand.
  - A file that Radarr or Sonarr want in a better quality isn't done, whatever it scores. An audit from before 1.2.11 doesn't know
    these; the page says so.
- **x265 and x264 on your players** (1.3.0): how often each player had the picture converted when it played an x265 file, beside
  the same for x264. It needs Tautulli and at least 10 plays of each on that player. Only a converted picture counts, not
  converted sound. A play counts only when the file it played is still there. The Estimate shows the same numbers for up to 5 players.
- **Free space,** over up to 90 days, with the [disk forecast](#disk-forecast).

The upgrade search's searches and grabs per library are on its own page, **Upgrade search**; Trends links to it.

With the page script on, the chart adds more:

- Point at the chart, or use the arrow keys once it has focus, to read each library's value and the day.
- A larger chart sits above the table, with a toggle for each measure and each library. Tap it, slide a finger or point at it to
  read a day; with the keyboard, Tab to it and use the arrow keys, Home and End (1.2.10).
- Each library's button shows its line's color and dash, so lines don't rely on color alone.
- The chart shows its top and bottom values and its first and last day. A sentence says which library moved most and least since
  the first day (1.3.0), and for a count the total then and now. It gives no reason, as the numbers don't hold one.
- A count starts at 0. The x265 share and free space don't, so the chart says where their scale starts. Free space spans at least a
  tenth of the most free, so a small change looks small.
- A library with no data for a chart is listed as "No data yet", never drawn as 0. One with no audit on a day is left
  out of that day's values.

Without script the chart across libraries isn't drawn; everything else works.

A library the audit no longer reads (its last reading is over two days older than the newest one) keeps its row, with
"last read Dec 15" under its name. Its old numbers are left out of the tiles and the totals, and the page says which
library that is (1.2.7).

## Disk forecast

From the free-space points of each library (several libraries on one share are forecast once), a straight line
over the last 30 days gives the days until the disk is full at the current rate. It needs a
week of nightly audits (seven nights; where the audit runs less often, three audits over two weeks), because the
first few nights swing too much. Before that it says there is no forecast yet. It says
nothing while free space isn't shrinking.

**The alert doesn't wait.** It also goes by an early estimate from three readings over two days, counted from the last
jump, so a disk that fills fast is told about at once. While that estimate is under `notify.disk_days` and shorter
than the careful one, every page shows it too and says "early estimate, from 3 nights". It can still swing.

**After a jump** the line starts again from that day, so a disk that was added, removed or replaced never reads as a
trend. A jump is one clear step in the disk's total size, or free space that goes up far more than it usually changes in a
day (a wiped pool, a big clean-up). The audit keeps the total size since 1.1.8, when Radarr or Sonarr reports it. A total
that moves along with use (a ZFS dataset's falls when other datasets fill the pool) is no jump: that is use. So are two
steps down within 30 days: on a quiet pool those are two big writes. The price: if you really remove two disks within 30
days, you may get a false alert, which nearly always ends by itself. One removed disk gives none. An app that doesn't
list the library's disk gets the total of a library on the same disk (the same free space every night, changing alike);
that total never makes a disk count as less full. For
readings without a total, a sudden drop of a tenth of the free space or more counts as a jump too. Until
there are enough nights after it (a week again), the forecast is the pace from before the jump with today's free space. The page
says which pace it used ("at the pace before free space jumped"). Status, Trends, the weekly report, the alert,
`/api/summary` and `/metrics` all use this one forecast; the early estimate has its own field there
(`days_left_early`, `optimizearr_disk_days_left_early`).

When the forecast (not always the 30-day rate, see above) puts a disk under `notify.disk_days` (14) days from
full, that is a high alert ([notifications.md](notifications.md#levels)). A disk with under 50 GB free (on a small
disk: under 5% of its size) gives the same alert without any trend: "nearly full". Some apps don't list the library's
disk, so its size isn't known: then the line is 10 GB, or 5% of the most free space seen in 30 days when that is more
(50 GB at most). A library the open alert didn't name yet is pushed at once; one that left it and comes back within 7
days is pushed only with under 7 days left, or clearly worse than its last push said: a quarter of the time less, or
days left after only "nearly full" or the other way round. Otherwise it is pushed when the 7 days are over, if it is still in the alert then.
The alert ends when the readings show enough room (for "nearly full", half as much again as its line), never
because a reading is missing. One about days left ends only when they are clearly over the limit (a quarter more:
17.5 days for 14), so a forecast that swings around the limit doesn't alert and end again and again. Until then every page says "nearly full" too, with the time left when that is two weeks
or more ("nearly full, about 3 weeks left"). "Nearly full" has [a mute of its own](notifications.md#delivery-log-and-mutes).
**Clean-ups that keep a disk steady.** The forecast starts again after each clean-up, so it sees what is used and not what
comes back. When the last 30 days show at least two clean-ups, and the free space before each one is no lower than
before, the disk isn't filling. Every page then says "about 9 days left without your next clean-up", and in place of the
high alert you get one low notice, again after 30 days. This needs 14 nights with at most one night missing (what was used
over it counts as one night, and may be no more than two nights like the worst one), the disk's own size,
unchanged, and at the lowest point enough room for three more nights like the worst one before "nearly full". When any
of that is missing, or a clean-up is late or frees less than the ones before, you get the high alert as before. "Nearly
full" is always the high alert.
The levers that free space are gathered in
[storage.md](storage.md); Leaving Soon's `disk_tiers` shorten its day rules as the disk fills
([leaving-soon.md](leaving-soon.md)).

## Space saved

The upgrade report pairs every import with the file it replaced and takes both sizes from the arr's history, so
"saved" is measured, not estimated. A file that holds several episodes counts once.

- **Upgrades** (Library) has a line per library: space saved by upgrades in 7 and 30 days. Upgrades that made a
  file bigger (lossless audio, a larger encode) are counted apart and shown in amber, with a **File grew** filter,
  and the total can go negative. A strip shows the GB saved by imports the upgrade search earned: what the
  RSS feed brought isn't counted there. A line says how many upgrades came by RSS, by searches and by hand. **Every import**
  lists each import with its own size change, with CSV and JSON.
- **Status** has a **Space saved** tile (30 days).

**Free space can say something else.** So beside the space saved, Status, Upgrades, the weekly report and the
`upgrade-report` command show two more numbers:

- **The change in free space over the same days,** from the nightly audits, each disk once. "Not known" when the
  history doesn't go back that far or a disk had no reading (it names the library). When a disk was added, removed,
  replaced or wiped in that time, every disk is counted from after it, and the line says so. The disks of Read only
  libraries aren't read.
- **What the Recycle Bins hold,** from the last Storage check (it needs `storage.path_map`), with its date.
  A file counts once. One with a hardlink outside the bins is said apart, because emptying the bin frees none of it.

Free space can go down even though replacements saved space: a replaced file takes up room until it leaves the
Recycle Bin and stops seeding, and new downloads fill the disk too.

## Weekly report

**Trends → Weekly report** (`/report/weekly`) is the week on one page: the x265 share against four weeks ago (one
number, to one decimal, the same the push sends), the backlog and its trend in whole numbers, the upgrades of
the last 7 days (with the upgrade report's own window, 30 days by default, in small print), what needs you on To fix (and how much is
new this week), and what the jobs did: titles the upgrade search searched, upgrades imported, space saved by replacements in 7 days (the
upgrades and the other replacements apart, with the change in free space and the Recycle Bins),
the last queue clean-up, storage and watch-history findings, the best and worst indexer by share of grabs imported (one
turned off in Prowlarr is left out).
Each line opens its page; a job that failed last time is listed by name, linking to its log. **Disk full in** is the
free-space forecast (after a jump in free space it says which pace it used; the backlog's pace is Trends', and only in
a week that went down): once above the table when every library is on one share, else per library, and "not enough
history yet", "not filling up" or "no free-space reading" (no root folder reported free space) where there is none.
The week runs Monday to Sunday in the container's time zone (with no `TZ` set that is UTC, and the page says so).

The tabs at the top go to the week before and the week after, back to the first week with audit history and no
further; an earlier week shows its library numbers as they stood at the end of that week (its Sunday), and what
needed you and what the jobs did as that week's report said it (weeks reported since 1.3.0), Read
only libraries left out as this week (a week where the audit saw only Read only libraries says so instead), or "No
audit history for this week yet". "‹" never leads to a week with no history. Each week is kept in `state/reports/`,
as a small JSON file since 1.3.0 (a web page before, which nothing opened).

A library that wasn't read in the shown week says when it was last read. It has no "vs last week" and is left out of the
totals, the x265 share and the push's headline, which says how many weren't read lately (1.2.7).

It is also pushed at `notify.weekly_at` (`"Sun 09:00"`; one sent from Monday to Wednesday is about the week before,
which its link opens): the headline and what needs you, with a link when
`notify.base_url` is set. **Settings → Notifications → Preview** shows what it would send now.

## Indexers

**Indexers** (System, the weekly `scorecard`) follows every grab of the last 30 days to its import, failure or
queue-clean removal: per indexer and per release group, the share imported, hours to import, the x265 share and
removals by cause, with suggested Prowlarr priorities once an
indexer has 50 finished grabs and the difference is more than chance. When queue cleaning keeps removing one release group's
downloads as fake or malware, that group shows on To fix with **Stage: block this group**. Nothing is changed in Prowlarr unless you press a button
([status-page.md](status-page.md#system)).

## On a dashboard

The same numbers are in `/api/summary` (`x265_pct`, `saved_gb_30d`, `free_change_gb_30d`, `recycle_bins_gb`, each library's `days_left`) and `/metrics`
(`optimizearr_space_saved_30d_bytes`, `optimizearr_disk_days_left`) for Home Assistant, Homepage or Grafana:
[dashboards.md](dashboards.md).
