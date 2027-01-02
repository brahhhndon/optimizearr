# Changelog

Versions follow [semantic versioning](https://semver.org) (see CONTRIBUTING.md): fixes bump the patch, features the
minor, and 2.0.0 is kept for a major update.

## Version 1.3.2 (2027-01-02)

Fixes only. The most important one: a delete could take the one file that two libraries share, after its folder was renamed or moved. Leaving Soon also counts plays in a second library on the same server. Nothing that is off comes on, and there is no new setting.

After the update: nothing to apply. No score, format or profile changed.

**Storage**

- **Compare with now counts a file that's missing on the disk as missing.** When the storage check looked for a file and
  didn't find it, the comparison still counted it as there. The page now says how many such files there are.
- **The comparison and its guide name one more thing they can't see:** a double episode that was split in two can hide
  another lost episode of that season.

**Queue**

- **Removals you might regret** no longer says some are left out when a library had exactly 300 removals, and says how
  many there were in all when there were more. That number comes with the report's next run.

**Buttons and confirms**

- **Replace file… works when the other library's movie folder was renamed.** It looks for that library's own file under the new
  name and goes on only when it is certain. The confirm says which folder to set there. Otherwise it refuses, as before.
- **Delete this copy… names the renamed folder** instead of saying this may be your only copy. It still refuses until the other library
  has the new folder.
- **Deletes refuse while another library lists a missing file of the same title.** It may be this very file, renamed or moved.
  That holds for Replace file…, Delete this copy…, Replace corrupt file…, Remove this fake… and Leaving Soon. They name that
  library and the file.
- **They refuse only as long as that library lists the file.** Radarr and Sonarr also scan by themselves, every 24 and 12 hours
  unless *Rescan after refresh* was changed there. A scan that doesn't find the file forgets it, and then these deletes go ahead.
- **A title in two libraries needs storage folders for both** before one of its files can be deleted here. Without them nobody can
  look whether it is one file or two.
- **Look for a missing file before you scan.** Set its right folder in that library first, then press Refresh & Scan there. A scan
  that doesn't find the file makes the library forget it, and then the delete goes ahead.
- **Radarr or Sonarr on Windows:** no storage folder can cover paths such as `D:\Movies`, so these deletes refuse a title it shares
  with another library. Delete that file in Radarr or Sonarr.
- After the update: if you keep titles in two libraries, set the storage folder of each (Settings → General → Folders).

**Torrent clients**

- **Deluge right after a start.** For about a second its web page says it is connected and lists no torrent. That now counts as "not read", so jobs wait for the next run instead of taking every torrent for gone.
- **Transmission's folder for unfinished torrents counts as in use.** Torrent check no longer calls that folder, or an old unfinished file in it, left behind, and Quarantine refuses those files.
- **Your ignore rules hold Lidarr's torrents too.** With Lidarr 3.1.2 or newer, a rule by tag, category or tracker didn't hold its downloads in the queue.

**Leaving Soon**

- **A play in another library on the same server keeps a title.** With HD and 4K libraries on one Plex, Jellyfin or Emby, a movie watched in one no longer leaves from the other. A library that can't be read stops the sync and the delete.
- **The page names a library on the same Jellyfin or Emby that isn't read,** because it mixes movies and TV or is for home videos: a play there can't keep a title.

## Version 1.3.1 (2027-01-01)

Fixes only: Leaving Soon, the upgrade search's limits, Undo and the reports are more careful, and the image has the newest system packages. Nothing that is off comes on, and there is no new setting.

After the update: nothing to apply. No score, format or profile changed.

- **The image has Alpine's current system packages.** Every build now takes in the fixes for the packages that come with
  the base image too, among them security fixes for musl, busybox and SQLite. Python and Alpine stay on the same version.

**Dashboards**

- **What `/healthz` answers.** The docs now say that it gives a fixed sentence when the config can't be read or safe mode
  is on. The exact error is on the page and in the logs.

**Real groups of legacy files**

- **A damaged journal says what to do.** One damaged line in the journal of an earlier run still stops new runs and Undo, but the
  message and To fix now name its titles and say to move that file out of the journals folder.
- **A busy app holds up only its own library.** A title left halfway in another library no longer stops a press while that app is
  busy or answers with an error. It is finished later.
- **Undo works after a changed naming format.** If the format changes while a title is being put back, the title keeps its new
  group and name, and Undo this run… now finds it once the format is back.

**Queue**

- **An almost complete torrent no longer reads as complete.** Availability is rounded down, so 0.997 shows as 0.99 in the
  queue cleaning log and on Queue, not as 1.00 beside "no peer has a full copy". What counts as stuck is the same.
- **Import this edition… says how to finish.** When Lidarr took the new edition but not the files, the result now says where to
  import them by hand in Lidarr.

**Pages**

- **Changes says when a staged change was left out.** One that was only half saved, because the disk was full or
  Optimizearr stopped, was named only in the log.
- **Hide selected: Undo always takes back your own press**, also when two tabs press at the same moment.

**Reports**

- **A past weekly report says when it was really made**, and an earlier week without a report says so.
- **Upgrades: "scored lower or went back and forth".** The count always had both, but its name said only the first.
- **`/api/summary` names the libraries a total leaves out**, in the new field `not_counted`.
- **Upgrades and space saved leave out a library the last check couldn't read**, and say so. Its older numbers counted as
  this week's.
- **Searches that can't be counted are "not known", not 0**, on the pages and in the weekly report. `searches_today` in
  `/api/summary` is null then.

**Upgrade search**

- **Searches you send from the page count in its daily and hourly limit.** So it may search a little less on a day you search a lot.
  If their record can't be read, the search waits and says why.
- **A clock that jumps ahead starts no new day.** The searches really sent in the last day still count. One case stays open: a server
  that starts with its clock already more than a day ahead can send one more day's number, once.
- **One movie that waits to leave its Lossless copy no longer stops the upgrade search.** The config check passes and says
  how many wait. The search leaves those movies alone until your next Apply moves them. Queue cleaning's own removals stay
  paused until then, as before.

**Settings**

- **Tidier tops.** The words at the top of Rules and General are one short paragraph, and the box that says "Saved" has
  even room around its button, on every page.

**Leaving Soon**

- **A wrong server clock no longer costs a title its days.** One that entered while the clock ran ahead is saved by a play or a request
  again. One whose whole grace period passed between two runs gets new days and a new notice, once.
- **A job that was off for a whole grace period** gives the titles that ran out meanwhile new days too, once. So one that always runs
  less often than the grace period gives each title one extra period. Delete refuses such a title until Leaving Soon has run.
- **Delete reads Seerr again before each title.** A request made while other titles are being deleted keeps its title.
- **A title whose Seerr request has no date doesn't enter any more.** It used to enter, leave the next day, and enter again a month later.
- **An empty library stops the run, for all libraries.** With its disk away, every title counted as taken out by hand and stayed out for
  30 days. If a library is empty on purpose, take it out of Leaving Soon.
- **After a disk was away, titles keep their date.** So they can be deleted sooner than in 1.3.0, which held them back for 30 days by
  accident.
- **Plan no longer offers a title you took out of the collection.** Plan and Apply look at the collection first. If it can't be read, no
  title is unmonitored, and the plan says so.

**Undo and backups**

- **Undoing an Apply no longer brings back what you deleted.** A movie, season or series that Leaving Soon was done with
  and that has no file now stays unmonitored. The confirm page names each one. If a file was lost by accident, press
  Monitor… on the title to have it downloaded again.

## Version 1.3.0 (2026-12-30)

More control over what is searched, clearer lists and safer clean-ups. The upgrade search can use up to 20 extra searches a day, try ten titles first and stay under a limit in GB a week. Fake episodes are found sooner, and one that was imported has a button. Queue says what each download waits for. Leaving Soon keeps every title that somebody watched or requested. The database's second copy of the logs is gone. New rules for release names are in the next plan.

After the update: read the plan, then press Apply. Until you do, the upgrade search waits, and Radarr and Sonarr score as before.

**Status**

- **A bad day is shorter to read.** Broken now shows its first three rows whole and names the others in a fold, one press away with
  their buttons. All apps that can't be read are one row, with what each one said. The count is still every row.

**Mis-scored files**

- **Both rename pages say what can go wrong.** They are amber now, and say when you haven't checked a renamed title of that library
  yet. Rename selected…, and a rename of more than 20 files, need a tick: no button puts the old names back.

**To fix**

- **Several titles can stop being skipped at once.** Tick skipped rows on To fix and press Stop skipping the ticked… (at most 40).
  It has the same confirm page and tick box as Skip.
- **Looks fine is on the row.** A file you should play first has Looks fine and Replace file… beside each other, and a link that finds it in Plex, Jellyfin or Emby.
- **Hide selected has an Undo,** and the Hidden view can show several rows again at once.
- **A filtered list stays filtered** after Hide selected and the other buttons for ticked rows.
- **Hide is for the files you saw.** An Audio language row or an untracked folder comes back when a new file joins it. What you hid before stays hidden.
- **Two movies with the same name are two rows** under 4K HDR.
- **The import check says how many files look broken and how many may be fine.**
- **Review one by one follows the page's order,** and a tab with over 100 rows offers its first list.
- **Dubbed rows name the title's own original language.**
- **Had a better copy before.** A new suggestion lists titles whose file scores lower than one they had before, with both files and both scores.
- **Shows still downloading that nobody watches.** Another lists monitored shows with new files from the last 90 days that nobody has played since the first came in, a month ago or more, with their GB. It says "never" only when your watch history covers the show's whole time in the library.
- **Both only show.** Neither sends an alert or changes anything.
- **Find the real group of legacy files.** Press Run now on Tasks → **Real groups of legacy files**. It looks in what Radarr and Sonarr recorded about files labeled LEGACY264 or LEGACY265, or with no group, and only reads. A group counts only when it is certain.
- **Give the real group…** puts that group in Radarr or Sonarr and in the file name, for the files you tick. It asks first, and a library's first press does one title. If anything is off, the title gets its old group and name back.
- **Files that score lower afterwards have their own list.** A real group rarely scores higher than LEGACY265, so the gain is a true name. Some files score lower, and some of those could be replaced. Nothing is ticked, the confirm is red, and it says how many could be replaced, with their size.

**Apps and media servers**

- **Testing an indexer is one press.** Retest, Retest all and Retest indexers no longer ask first: a test changes nothing. Every
  button that changes an app still asks.
- **Refresh in Jellyfin or Emby is one press for one title.** For several ticked titles the confirm page and its tick box stay.
- **Stop checking… and Remove… have the same amber confirm page.** Stop checking a library that is gone no longer needs a tick:
  a config backup brings it back. Both pages name the saved key that goes and say that no job reads the library again.

**Storage**

- **Tick boxes on the list of biggest files.** With 25 rows a page, tick rows and press Stage selected: Efficient. It is only
  staged: nothing changes before you run the plan and Apply on Changes.
- **A file two libraries share counts once.** The numbers above the biggest files and copies added such a file up twice.
- **The biggest files come first on their page.** The bars with the space each library uses moved below the list.
- **Delete this copy… works from the list of unplayed 4K movies.** One file at a time, with the same checks and confirm page as on Copies. A row where anything is unsure has no button.
- **A disk with libraries has a size and a bar.** It turns amber only when the disk is nearly full, as on Trends.
- **No Hours column in the list of biggest files.** The CSV and a file's details on a phone still have it.

**Settings**

- **The viewer token shows the day it was last used.** Only the day is kept, not who used it or for what. A new token starts
  without one.
- **Copies of the style lists are under Config backups.** Diff shows each title whose list differs. Roll back…
  stages those titles on Changes, and nothing is put back before the plan and Apply.
- **Pause all changes can remind you.** Pick a day and you get one notice if it is still on. It never turns a writer back on.
- **Space pause and Category moves have cards.** Settings → Rules → Torrent jobs has their fields, which were only in the config
  file. Before you turn one on, its confirm shows a dry run, with a reason for each torrent it leaves alone. Both stay off.
- **Category moves need a rule first.** Without one there is no button to turn them on, for they would move nothing. Do you use
  category moves? Tell us in an issue: with nobody using them, they may go in a later version.
- **Your numbers beside the defaults.** A changed number on Rules, and a changed time on Schedule, names its default. A card says
  Custom only when a value differs, with how many.
- **See what you changed.** Settings → General → Config backups starts with the number of settings that differ from their
  defaults. Show lists each one, now and by default. Addresses, keys and libraries are left out.
- **What acts on its own, in one place.** The Pause all changes card lists the jobs that change things without a press, each a link to
  its row on Schedule.
- **Jobs that belong together are one entry on Schedule.** The date snapshot sits with the date fix it is for, and the two
  tagging jobs are together. Each keeps its own tick and time.
- **Both other limits for slow downloads are fields.** Queue cleaning has Slow: under (KB/s) and Slow: not done after (hours).
  Slow can't be turned on without a limit, because it would never find one.
- **More of the notification times are yours.** The weekly report's day and time are fields, and the daily digest can be turned
  off.
- **The quarantine switch is with its limits.** Its card on Rules turns quarantine on and off. A job that needs two switches
  says on one line which of them is on.
- **Saves that would lock you out or do nothing are caught.** A confirm names an address the page would stop answering, and a
  cron line or quiet hours that could never act are refused.
- **Mover pause warns about a short lead.** With a lead time shorter than the time between two looks, a mover start can pass
  unseen. The form says so, and the log names a start that passed.

**Everywhere**

- **A confirm page's heading has no gaps around a name.** "Remove the library radarr from Optimizearr?" reads as one line again.

**The plan and Apply**

- **The plan reads in words.** Values, names and settings have their page names, the same change is listed once with its libraries, and what you staged comes first. The confirm of an Apply reads the same.
- **An Apply names the libraries it left out**, instead of "APPLY OK" for all of them.
- **A renamed format is explained.** When you renamed one of Optimizearr's formats in the app, the plan says so before it makes a new one.
- **A title that is back in your library stays on your list.** Taking a missing title off a list is planned again when the library could be read, and only what is still missing goes.
- **Asking for the file name switch works on a format that is already there.** If your config asks for it, the next plan has one change.
- **A failed Apply and the plan beside it agree.** It no longer says "run plan again" and "the plan is current" in one box.
- **A failed config check after an old update says why.** It may only be the update: make a plan and look.
- **Two libraries with one address are on To fix**, and in `doctor`.

**Undo**

- **All undos comes first**, before Undo an apply, and Cancel on a button you pressed there goes back to it. An Apply of more than 12 libraries lists them all.
- **A cut line in a journal no longer blocks an undo.** It is left out and named; the rest is put back. Other damage still stops it.
- **A restore says when it can't tell** what an Apply stopped monitoring.

**The Ladder**

- **One form to move a release group.** **What would change** shows the effect, **Stage move** stages it. The What if tab is gone; its page still opens from there and from search.
- **A misspelled group is noticed.** The field offers the known names, and staging a name nobody knows says so, with the nearest one.
- **A staged group is marked** in its old rank and shown in its new one.
- **The counts agree.** A rank shows one number from today to after Apply, and says which files stay targets.
- **Notes about a rank's order have This is on purpose**, and they now look at last-resort groups, re-posts, legacy labels and the Efficient and Lossless copies too.
- **A score may have a comma** (3,200), and a refused one names its limit.

**Queue**

- **Recheck… on a torrent in error**, a search for a series that is grabbed again and again, and the download client by its own name. The weekly reports share one fold.
- **Queue cleaning waits for a library whose setup isn't applied yet**, and the edits check says that instead of "found edits".

**Commands**

- **Commands you are shown can be pasted as they are**, with the config, files and `docker exec` they need. `--help` says what each command does.
- **`--only` and `--exclude` take commas**, and an undo command finds a journal by its name alone.
- **A misspelled library after `--exclude` stops the command** and names the libraries there are. Before, it was ignored and that library was worked on. `--exclude` leaves out a Lidarr too.
- **Wrong types in the config are refused by name**: five settings that were read wrong before.
- **A proxy's error page is called that**, not another app.

**Queue cleaning**

- **A film called *The.Bell.Jar* isn't malware.** A release whose name only ends like a program's needs a second sign: a file inside, or the warning of Radarr or Sonarr. Without one it is listed as needs you, and nothing is removed.
- **Titles in a profile you are deleting are left alone.** While a library's `delete_profiles` names a title's profile, or the profile can't be read, its downloads stay and the row says why. Malware still goes, without a new search.
- **Stalled Lidarr torrents that belong to no title are listed.** They are only shown: no strike, no button and no removal.
- **More unfinished files count.** A file ending in `.part` under a torrent's name now keeps a torrent that never got a byte, as one ending in `.!qB` did.
- **Nearly finished torrents that stopped now go after 3 days.** Only if you set Leave alone past: a stalled one over it without a new byte for 3 days is removed with its data, blocklisted and searched again. To keep them, set Give up on those after (days) to 0 on Settings → Rules.
- **It can clean up what it left in qBittorrent.** Turn removing leftovers on… (Settings → Rules, off) deletes a stalled torrent it takes off a queue from this version on but has to leave, once nothing keeps it there. Then its release is blocklisted and searched again.
- **More empty torrents can go.** A stalled torrent at 0 bytes used to stay when no finished torrent shared its folder. Now an unfinished one with data there shows that the folder is right.
- **RARBG_DO_NOT_MIRROR.exe is no malware.** That marker file, under 1 KB and beside a real video, no longer has a good release removed. Any other program file still does.

**Torrent clients**

- **An unfinished Transmission file no longer holds back a finished torrent.** Transmission adds `.part` to a file it is still writing. Such a file counts as there now, so another torrent with a file of the same size can be removed without waiting for it. A shared or linked file still keeps both.
- **A lost connection tags nothing as dead.** While no torrent of a client has a peer or any speed, `qbit-signals` counts no stalled torrent there, and its log says why. Before, three such runs tagged them all.
- **What a client doesn't say is said.** Transmission doesn't tell whether peers have a full copy, so the log counts the stalled torrents left out.
- **Seeding time goals work in Transmission and rTorrent.** More torrents can show as done seeding, with Remove…. A Transmission
  torrent's own idle limit is its goal, unless its indexer wants a ratio alone. rTorrent's time counts from when it finished.
- **An unknown seeding goal keeps the torrent.** So does a grab from more than 120 days ago, when the torrent has only its own
  idle limit.

**Indexers**

- **A removal counts only in its own library.** The same torrent in two libraries, removed from one, counted in both. An indexer's share can go up, and suggested Prowlarr priorities can change: in a made-up example 60% became 75%, and two indexers that looked alike got different numbers.
- **The automatic indexer test waits with the search.** It sends nothing while you have stopped the upgrade search, or
  while the search waits for a config check that passes.
- **An indexer that Prowlarr backs off has a way out.** The page says to turn that one off in Prowlarr, so that the
  others can be tested.

**Jobs and alerts**

- **A check on a cron line that missed its time runs once after the start.** It used to wait for its next time. Jobs that are never caught up, such as the backup, still wait.
- **The weekly report on Monday is about the week that ended.** It counts that week's own upgrades, not 30 days, and past weeks keep what needed you and what the jobs did.
- **Daily news is a push every day.** When a check ended a little earlier than the day before, it went to the digest instead.
- **One push for a setting changed in Radarr or Sonarr,** not two about the same change.
- **The low space alert no longer comes and goes.** It ends only when the forecast is clearly over your limit.
- **Wrong passwords leave a line in the service log,** with how many and from which address.
- **A whole season's import webhooks are taken.** Up to 200 in one minute, it was 30.

**Status, Activity and Find**

- **The notice after an update says what acts differently.** Up to three lines, each with a link. About keeps them.
- **All entries lists runs that failed by day,** with the reason, for as long as Tasks shows their dot.
- **Find knows more.** Titles without a file from Wanted lists you opened, titles from the storage report, and a title's pasted Radarr, Sonarr, TMDb or TVDb address.
- **A title page that is refused because another one is loading tries again by itself.**
- **Someone who can only look no longer uses up a message meant for the owner,** and can't start an undo's dry run.
- **A staged change that was cut off halfway no longer blocks Apply,** and no command puts an old file back.
- **A damaged list of muted alerts is kept** beside a new one, and Status says so.

**Dashboards**

- **Unknown is empty, not 0.** In `/api/summary`, `misscored`, `cutoff_unmet`, `queue_needs_you`, `upgrades_7d` and `to_fix` are null until their check has run, and `/metrics` leaves them out. New: `queue_at`, `upgrades_at` and `audit_at`.
- **One sentence for a voice or a tile.** `/api/summary` has `say`, and the dashboards guide has a recipe for an iPhone shortcut.

**Container**

- **It says when no folder is mounted at /config.** Setup and the log warn before an update can lose the settings and Undo backups.
- **A /config it can't write is explained.** The log says who the program runs as, who owns the folder and what to set.
- **The Cloudflare cache's port has limits.** 256 connections at once, 128 from one address, 20 seconds to send a request. How long a solve takes doesn't count.
- **A clock set back an hour runs no job twice.**

**Why not, Explain and the Estimate**

- **Explain knows more reasons for a no.** It now says so when a title isn't monitored, and when a release is a pack of several seasons, a season that hasn't all aired, part of an episode, or lacks an episode your file also holds.
- **Explain tells a search from the app's own pick.** A proper is taken by itself only for a file added in the last 7 days, and only when the app upgrades to propers. A search can still take it.
- **Explain checks the profile's language in Radarr.** A release in another language than the profile wants is a no, when both languages are known.
- **Explain gives a clear no for a mixed season pack on Sonarr 4.** When one episode of the pack is no upgrade, Sonarr 4 refuses the whole pack.
- **Why not says what to do.** A title that isn't on the search's list now gets a next step, and one in line says when its turn comes at the earliest.
- **The search report counts each refused release once.** The same reason with other numbers in it is now one reason, and a search that finds nothing clears the old entry.
- **The Estimate no longer mixes short and long files.** It compares GB per hour at the same resolution, so it can be much lower than before. It says "unknown" until the next audit has noted the running times.
- **Real swaps come before the Estimate.** Once x265 has replaced 20 x264 files here in 30 days, what they really saved stands first.
- **Not in your language finds more files.** A commentary track the tool knows about no longer makes a file's language unknown.

**Upgrade search**

- **An update can search more: up to 20 extra searches a day for missing titles and titles below their cutoff, together.** Only when
  no other kind has a title left, and only where that kind's daily number is still the shipped 2. Set Extra searches a day to 0 on
  Settings → Schedule to turn it off.
- **Try 10 titles.** While the upgrade search is off, it names the ten titles that are first in line, searches each once after you
  confirm, and shows what came of it, with the sizes. It stays off.
- **A limit in GB a week for what the upgrade search downloads**, off until you set one on Settings → Schedule. Setup asks for it.
- **It can wait while somebody watches** Plex, Jellyfin or Emby, at most four hours, and so can the integrity scan. Off until you
  tick it.
- **Without Tautulli, titles played lately in Plex are searched first.** It asks Plex for its last plays.
- **It says when searches brought no better copy.** A title's page, Why hasn't this title upgraded? and To fix give the number of searches since the file came in and the day of the last one. A search with no known result says so.
- **A small daily limit reaches every kind.** Each run starts with the kind searched longest ago. Before, the first kinds
  could use up the limit each day and the last ones never got a search.
- **New missing titles go first.** Of the missing titles never searched, the newest release goes first, and one place a
  day goes to the oldest.
- **Retry after release works during a long run.** A title whose digital or disc release was in the last days goes
  before the other missing titles, and new ones are looked for each hour. Its searches use the missing files' daily limit.
- **A Keep title is left alone even when its profile allows upgrades**, also with "Leave Keep titles alone" off. And a
  title whose profile was set to allow no upgrades after the run began is no longer searched for a better copy.
- **The same release isn't grabbed twice.** With a minimum rank set, or for a season pack, the search grabs nothing
  when the best release is the one your files came from, and says so. The grab history must show it for each file.
- **Dates on Skipped are right.** A title is searched 30 days after its last search at the earliest. The list and
  **Stop skipping** now name that date when it is later than the end of the rest.
- **A wrong clock no longer stops searches for long.** Searches stamped in the future count from now, so the limits are
  free again a day later.
- **"No better" is only said when it is true.** A copy that scores higher but is still x264 now says so.
- **Less work before each search.** What this tool works out itself is worked out once per library, not before each search. The
  last check of a title still reads it from Radarr or Sonarr.

**Buttons**

- **Tick titles on Wanted and search them together**, at most 10 a press and inside your searches a day.
- **Undo this run… for Relabel… and the upgrade search's two repair jobs.** It needed the command line before.
- **Lidarr: the Queue page says which edition of an album a download is** when Lidarr expects another one, and **Import this
  edition…** picks it in Lidarr and imports it. It asks first, takes one album a press, and has no Undo here. When two editions
  fit, it suggests none.
- **An undo goes on without a library that can't be reached or is no longer in the config**, and names it with its number of
  skipped files. The whole undo was refused before.
- **Leaving Soon has Preview now while it is off.** It shows who would enter, and changes nothing.

**Checks**

- **The integrity scan can read old files again**, off until you set Old files read again, a run on Settings → Rules. It lists a file
  that changed on the disk while its size and date didn't. It compares samples only: most small damage is missed.
- **The integrity scan gets past files it can't open.** They took each run's whole share. Now they come last, and get a tenth
  of it when there are other files to read.
- **A file that opens on the disk but isn't a video on two nights says so**, with Rescan and the advice to look at it yourself.
- **The integrity scan is lighter on the disks.** Files it knows are asked for once a week, so a file changed outside the app is
  noticed up to a week later.
- **Transcoded 4K titles are listed for the picture only.** Optimizearr asks Tautulli, and leaves out a title when only its sound
  was converted. When Tautulli doesn't say, the row tells you to look there first.
- **The Plex check no longer counts Plex's optimized copies as second versions**, and knows titles matched by the older agents.
- **A subtitle tagged only "hi" counts as Hindi.** Next to another language it still means hearing impaired.

**Your own rules**

- **Keep and Efficient rules can ask for ended series, a codec and the day a title was added** (`ended`, `codec`, `added_before`).

**Fake episodes**

- **A proven fake leaves the queue at once.** An episode that airs over a day from now, and whose file is far smaller than the indexer said or has exactly the size of another episode, needs no strikes any more. It is blocklisted and not searched again. Only while queue cleaning removes downloads.
- **It looks right after a grab.** The new job `early-fakes` (Fake episode check) looks every half hour. With Sonarr's webhook set to On Grab it also looks 40 and 100 seconds after each grab.
- **Imported fakes have a button.** To fix shows both sizes and what is really in the file. **Remove this fake…** deletes that one file after a red confirm and blocklists its release.
- **Imported fakes can go by themselves. This is off.** Settings → Rules → Queue cleaning rules turns it on. At most two a day, each with a notification, into Sonarr's Recycle Bin. Without a Recycle Bin nothing goes, and never a movie.

**Files and labels**

- **Optimizearr notices when Radarr or Sonarr was rebuilt.** Its titles have new numbers then, so skips, hidden rows and the Undo
  of older label runs could hit other titles. They are held for that library, and To fix lists the skips to set again.
- **The Undo of a label leaves a file alone when its number belongs to another title now**, and says so. Monitor and Unmonitor
  change nothing in that case either.
- **Keep it fixed leaves a label alone that you put back, also when a restart had cut its run off.**
- **The Undo of a delay profile refuses when another profile has its number now.** A profile is named with its delays and tags.
- **Rename checks the new names again.** When they changed since the confirm page, nothing is renamed. Reload a confirm page
  that was open during the update.
- **A title deleted while a batch is renamed is skipped.** It stopped the whole batch before.

**Storage and imports**

- **The Recycle Bins' size counts each file once**, also when two apps share a bin. Files that are also linked elsewhere are said
  apart, because emptying the bin frees none of them.
- **A journal stays while a file it moved is in the quarantine**, so Empty expired… and Move back… still know it.
- **Media servers lists the libraries that differ first.** When none could be compared, it says that once.
- **The Cleanuparr import names three more things it leaves out**: the malware blocker's ignored downloads, the internet check, and
  the seeding rules for Deluge and Transmission.

**Confirm pages**

- **Every confirm that deletes files shows the bin sign.** Quarantine and Relabel are amber now, because they can be put back. Their tick box is the same.

**Status, Queue and Tasks**

- **A download that waits for you names its own app,** Lidarr too, and mentions Import… only when it has that button.
- **An app's error gets fitting advice.** A damaged database, a locked one and a full disk each say what to do.
- **The line about a press that was cut off has a Hide.**
- **On a phone Tasks starts with the jobs that need a look.**
- **Without Unraid, its three safety checks are one line,** and the mover's job isn't listed until you use it.
- **The menu's Library section stays open** on a wide screen that has room for it.
- **A search is said to be able to replace a file,** also for a Read only library, and several lines on Status, Changes, Apps and the reports read more plainly.
- **Remove… names your own Usenet client,** not always SABnzbd, and three messages about profiles say which setting is in the config file.
- **An empty date from an app no longer breaks a page** in time zones west of UTC.
- **Staged changes that no list names are kept aside.** A plan used to delete them. The newest five sets stay in the state folder.

**Indexers and Apps**

- **A removal that isn't the indexer's fault no longer counts against it.** Unmonitored titles, your own rules, deleted titles and
  files the download client lost stay in the removed column, but not in the share or the suggested priority.
- **Too new to judge.** An indexer is called failing or nothing grabbed only after enough queries, not after one or two.
- **A priority only decides ties.** The page now says so. For a slow indexer it offers Disable first, because a priority makes
  no search faster.
- **Usenet: failures by age of the post.** From 50 finished grabs, Indexers shows how often old posts fail. When that is more
  than chance, it points to Retention in Radarr and Sonarr.
- **Sorting by priority works.** Indexers with a suggestion went last, whatever their number was.
- **Buttons come back to where you pressed them.** Point Prowlarr's proxy here… and Interactive Search under Titles in a grab loop
  ended on To fix.
- **A Lidarr that isn't found is said to be.** It stays on Apps as Not found for 30 days with its last findings, instead of
  dropping out of the check.
- **Do not Prefer for Propers and Repacks** is advised only where a profile in use scores a Repack format.
- **SABnzbd behind a proxy.** When SABnzbd refuses a call through a proxy, the page names the setting to change there. A refused host name
  is no longer called a refused key.
- **Only the apps you have.** Queue's setup blocks are of the download clients Radarr and Sonarr list. Indexers says Prowlarr is
  optional and links to its form.

**Ladder**

- **One page for TRaSH and Dictionarry.** Their lists are together under Ladder → Other guides, with the guide named on each row.
  Both old addresses still work, and their jobs share one entry on Schedule.
- **An outage no longer empties TRaSH compare.** A list that can't be read is compared as last read, and with none read the last
  report stays.
- **Templates start with your library.** Pick one to see only what it can take. French and German sets are folded, descriptions
  are whole, and TRaSH's test profile is gone.
- **Lidarr says when it can't be read.** With an address for each app no Lidarr is found, so the page offers no job there.

**Changes and ranks**

- **What a change costs, before you make it.** The Estimate and a library's own confirm say how many files could be replaced, the GB to download, the GB that could come back, the searches and the days they take. What if says how many files, their size now, the searches and the days.
- **A style you choose keeps its day,** and your reason if you type one. Titles by style can list the old choices that are worth a second look.

**Storage, Trends and Leaving Soon**

- **Hard to get again** is a new list on Storage: files you imported or picked by hand, or keep in Keep. You can download it as a list for your backup.
- **Free up space counts the requested titles nobody has played,** without saying who asked. It needs Seerr.
- **Trends compares x265 and x264 on each player:** how often the picture was converted. It needs Tautulli.
- **Leaving Soon says how many deleted titles are back in the library,** and after how many days.

**Activity and Undo**

- **Activity, Trends and every Undo read the log files themselves.** Until now a damaged database could show wrong rows there,
  while the files were right. Nothing to do.
- **"At least" stands before a count when a log is too long to read whole**, in Activity's runs, Last night and All undos.
- **The docs no longer say to restore a nightly copy of the database.** If it is damaged, stop the app and delete it: it is
  built again from the files. [How](docs/safety.md#the-state-database)

**Command line**

- **One command for the four label jobs.** `label-files small`, `high-bitrate`, `no-group` or `title-piece` does what
  `relabel-lo`, `relabel-hq`, `label-imports` and `label-fragments` do. The older names still work.
- **`--help` starts with the commands you may need.** The eleven only the page runs are listed last, apart from the others.

**Words on the pages**

- **Report only is now called Pause all changes.** The switch on Settings → General that stops every writer at once has a name
  of its own. Report only stays the word for a job that only lists what it would do. The config file and the logs still say
  report only.
- **A score is no longer called a cutoff.** Cutoff is the quality at which upgrades stop, as in Radarr and Sonarr. The score at
  which they stop is the upgrade until score, on every page.
- **Keep, Efficient and Lossless are styles.** The pages also called them variants, per-title copies, exceptions and lists.
  Settings → Libraries now says Styles, the word the Styles page uses.
- **Pause all changes says what goes on while it is on.** Alerts, checks that only read and Interactive Search still run, and
  Radarr, Sonarr and your download clients go on with what they do by themselves. That was so before; the page now says it.

**The state folder**

- **The app no longer keeps a second copy of its logs and Trends in the database.** The first start empties that copy and makes
  `optimizearr.db` smaller. The log files stay as they are, and every page and Undo reads them. An earlier version copies them
  in again, so you can still go back.
- **The old nightly copies of the database go too.** Earlier versions kept the newest three in `state/db-backups`. No new ones are
  made, and the nightly cleanup removes each old one 30 days after its date. They are the app's own copies: no log, setting or
  backup of your apps is in question.
- **A damaged database is noticed and put right.** Each start checks `optimizearr.db`. A damaged one is kept beside the new one as
  `optimizearr.db.damaged`, and Find builds its title list again. The app never deletes a damaged one.

**Phones**

- **Nothing is cut off.** Long names on a confirm page break, Setup's format map is cards, Renaming's button has its own line, Indexers' Show more folds again, and a ticked row's edge no longer covers its words.
- **Titles by style has To fix's bar on a phone.** One button and More, so it no longer covers the list.
- **More room to search.** The gear left the header on a phone. Settings is in the More menu.

**Pages**

- **A calmer look.** Three text sizes where five hardly differed, one weight for bold, one ring on the filter you picked, even space above the first card and one size for a card's own buttons.
- **Trends says what moved.** A sentence over the chart names the library that moved most and least, and says where the scale starts. A small change now looks small, and the 7th to 12th library have their own colors.
- **A run's dot has a shape on Tasks.** A filled dot worked, a ring needs a look, a square failed.
- **Pages print.** Black on white, without the menu and the tools. An empty tick box prints empty.
- **Windows' high contrast** shows the icons, the bars, and the page or tab you are on.
- **Storage's headings stay in view** on a long list, and Leaving Soon's "apply on Changes before" date is no longer cut off.
- **Large browser text gets the narrower layout,** as zooming in does, so tables and buttons no longer run off the side.

**Queue page**

- **Queue is one list.** Each download stands there once: Needs you, Stuck, Left behind, Downloading, Just added, each with its count. Now is what the client says. Next says what happens and about when: "Removed about 17:44 if nothing comes in. Strike 2 of 3".
- **It says why a torrent stays.** "Nothing is downloaded yet" instead of "its files aren't readable here", and for one left in the client what took it off, and whether it was blocklisted and searched again.
- **The same release again is no regret.** A removal is not listed as a mistake when the same release came in later, or one that only scored lower for sound or a season pack.
- **Names with an apostrophe read right**, without `&#039;`.

**Guides**

- **The guides say how to try a change in one library first.** From a terminal, plan, Apply and check one library, look at the
  result, then do the rest. The upgrade search waits until all are done ([docs/tiers.md](docs/tiers.md)).
- **Still on Sonarr 4? There is a short list for the move to 5.** Back up first, because there is no way back without it. Basic
  login goes, and quality sizes move into the profiles ([docs/sonarr-v5.md](docs/sonarr-v5.md)).
- **The Unraid app page has a shorter description.** It starts with what the tool does and which tools it covers.
- **The README starts with five steps** and says who makes this and how. Is it for you, Quick start and Is it safe come first. All
  the safety answers are in [docs/safety.md](docs/safety.md#questions-people-ask-first).
- **There is a guide for moving, and for starting again**: another server, last week's folder, or a rebuilt Radarr or Sonarr
  ([docs/install.md](docs/install.md#moving-or-starting-again)).
- **The install guide says that Windows needs Docker Desktop**, and gives Docker its own last steps. The FAQ has a list of its
  questions and shorter paragraphs.

**The image**

- **The health check is lighter.** It asks with the image's small `wget` instead of starting Python every minute, and no longer
  asks through a proxy set for the container.

**Scores**

- **The next plan has score and format changes in every managed library**, also when you changed nothing. They come from the entries below. Read the plan before you press Apply.
- **HDR and Dolby Vision names in one word count.** `DVHDR10`, `HDRDV`, `DVP5`, `HDRVivid` and `PQ10` are read like `DV.HDR10`: refused in a 1080p library, scored in the 4K pack. Dolby Vision alone (`DVP5`, `DoVi5`) from the web is now refused there: its colors are wrong on many screens.
- **More German dubs are refused in an English library.** Other words may stand after the language: `German.DC.1080p`, `German.REAL.PROPER`, `German.READ.NFO`, `German.DTSX`. A title such as *The German Doctor* and a name that says `German.Subbed` stay fine.
- **Russian and Ukrainian films in their own language aren't refused.** `RUS` and `UKR` in a name count only where the title's own language is another one. The anime pack takes `MULTi`. Everywhere else `MULTi` stays refused.
- **A tag after the group's name costs nothing.** `[ UIndex.org ]` behind a name hid its group, so the release scored 0 and its file did not. Both score the same now.
- **A `UTR` re-post scores the same every time.** One that names two encoders could change its rank when the list of names grew.
- **`RePACKPOST` counts as a re-post** and loses 25 points like the others.
- **`Audio.Described` and `AD.INTERNAL` count as audio description.** They are refused as `Audio.Description` is.
- **Two more TRaSH groups in the 4K pack for movies.** ATELiER is in UHD Bluray Tier 01, CHORTLE in WEB Tier 02.
- **Explain and Test names score a movie release as Radarr does.** Radarr leaves the movie's name out, so a word in the title counts only for the file.
- **Long release names are read quickly.** A made-up name could keep a language check busy for seconds.
- **The Ladder answers sooner.** Its trial builds work out the shared lists of groups once.

**Keyboard and focus**

- **`j` and `k` reach every row of To fix.** A closed section opens when the keys come to it.
- **Tick a run of rows:** `Shift+x` ticks every row from the last ticked one to this one.
- **Ctrl+Enter or Cmd+Enter opens in a new tab,** in the header's search box and on a To fix row.
- **Arrow keys on a list's filter no longer leave the page at the first step** on Windows and Linux. The view opens with
  Enter or when you leave the filter. A mouse or touch pick still opens it at once.
- **A page that reloads itself keeps your place for the keyboard too,** not only its scroll position.
- **Undo gives the focus back** to the row it brings back, and closing a message gives it back to where you were.

**Lists and filters**

- **The filter typed on a list and its library stay** when you act on a row, sort, or turn the page.
- **A hidden row is no longer ticked,** so the next press for all ticked rows leaves it out.
- **Undo after Hide puts the counts right at once.**

**Messages and live updates**

- **Check again says what it is doing:** "Checking…" while it waits or runs, then "Checked just now", also when nothing
  changed. It said "Updated: reload" before anything had run.
- **A short message on Changes stays 3 seconds before the page reloads,** and longer while you point at it. The page
  no longer waits for it to go.
- **A Settings card with a changed field says "Not saved yet"** by its Save button and on its closed line.
- **The schedule preview never shows an old answer beside a new time,** and says so when it can't check.

**Search box**

- **The header's search box finds pages by everyday words,** and shows the word that matched when it isn't in the page's
  name.

**Checks and reports**

- **The audit clears old state.** It removes what this tool kept of titles that a library no longer lists: their import
  history, search rests and posters. Your skips stay, and a library that didn't answer loses nothing.

**Setup and logs**

- **The setup wizard explains its choices.** Step 3 has one plain sentence per preset and says when to pick Suggested or Read
  only. The dubs choice names every block that stays. It also says that an API key is saved as soon as you test it.
- **Step 2 is quicker and says more.** Keys are tested side by side. When no library could be read at the server's address, it
  says so once. Up to 40 libraries can be added by hand.
- **Logs search everything.** A search and Errors only read the whole log and its older copies, and one box searches every log.
  Real failures are red, healthy lines and titles are not.

**Last night and confirm pages**

- **Last night starts with the answer.** Its four lines come before the filters. A failed job names the library that didn't
  answer, and a night the upgrade report hasn't seen yet says so instead of "No file came in".
- **Shorter words.** Four long sentences on confirm and help pages are short now, and Restore's confirm says what happens and what
  stays, as every other confirm does.

**Leaving Soon**

- **Watching or requesting a title always takes it out again.** Until now a tag schedule ignored plays, and a request counted
  only with a rule about requests. With Seerr set up, every sync and every delete reads it, and stops when it can't.
- **One empty library on another media server stops the sync and the delete.** Its disk may be away, so its plays aren't known.
  The message names the library. If it is meant to be empty, add a title to it or remove the library there.
- **Two libraries on one Plex library each have their own titles and days.** With an HD and a 4K Radarr there, the second one's
  title was shown as put in by you. A title leaves the collection when neither has it in any more.
- **Disk tiers no longer empty the collection over a small change in free space.** A title stays, with its date, until free space
  is 2 points over the line, or while it can't be read. It is unmonitored or deleted only when today's rules match it.
- **A title Leaving Soon unmonitored stays under Past the grace period while its file exists.** It dropped off after 60 days.
- **Delete ticked… skips a season whose size changed while the confirm page was open**, as it does for a whole title. Reload a
  confirm page that was open during the update.
- **A title you took out stays out when the server's clock runs ahead for a while**, also after two syncs.
- **A delete refused because Radarr or Sonarr runs on Windows says so.** Jobs that work on files need Unix paths.

**Speed**

- **The first visit loads faster.** The page script comes as one file instead of 28, at less than half the size. The styles are
  smaller too, and the browser loads only the part of the font it needs.
- **Slow Radarr or Sonarr? You wait less.** A title's page, Explain for every library and Setup's step 2 ask their questions side
  by side. With an app that takes 0.8 seconds for each answer, they took a third to a half of the time.
- **Status and Storage open faster with several tabs.** What Status shows is worked out once for all of them, and again as soon as
  something changes. An age such as "5 min ago" can be up to 30 seconds behind.
- **Large libraries need less memory.** A plan and the upgrade search leave out pictures, plots and other fields they never use, and
  Why not no longer reads all your libraries at once. The install guide says how much memory to expect.
- **The audit reads a Read only library once,** not once for each check.

**Upgrades and Wanted**

- **Upgrades says what brought them.** One line counts the last 30 days by RSS, by searches and by hand. An upgrade that RSS brought no longer counts for the upgrade search.
- **Lost lossless sound is shown.** A new copy without the lossless sound the old one had gets its own mark and filter.
- **The page shows a new read by itself.** Wanted reads in the background, and the page now shows the result without a reload. While you are using the page, it offers a link instead.
- **Shorter tops.** The numbers behind the headline on Upgrades and Wanted are folded under it.
- **The newest seasons come first** where Wanted shows a series with many seasons.
- **The first press on a heading sorts the useful way.** Dates, sizes and counts start with the newest or the biggest.

**Titles and To fix**

- **A title's page shows what Jellyfin and Emby have wrong,** with Refresh beside it, as it did for Plex.
- **Refresh up to 20 titles in Jellyfin or Emby at once.** Tick them on To fix. A confirm page lists each one first.
- **10-bit x264 is named.** A title's page says it, and To fix has one note a library about it, and one about HDR that file names leave out. Notes only: no score changes.
- **Back to the review.** Set to 1080p…, its related buttons and a title's link now lead back to the card you came from.
- **Torrents that are the last seed say so,** and they are listed last among the ones to remove.

**Naming, styles and indexers**

- **Naming goes on by itself.** After a batch, the preview runs again and suggests the title with the fewest files. A library that is not your main one can be ticked in on the page.
- **An empty style says why it is empty,** and which edit still waits.
- **No suggested file size with Smallest files.** There the smaller file wins, so the advice was wrong.
- **An indexer that is off says until when,** or since when it fails.

**Dashboards and exports**

- **`/version` says which version runs.** It needs no login and returns only `{"version": "…"}`, so another tool on your network
  can read it. A public or Tailscale address, a proxy or a tunnel gets nothing from it.

**The page**

- **Error answers without a login are plain now.** They are words only, and the login page is shorter while the settings file
  can't be read. Once you are logged in, every page looks as before.

**For contributors**

- **What page script may send is one list** in docs/write-gates.md, with the approval of each route. A new route needs its
  row there, and a new page command needs its row in `WRITE_TABLE` or in tests/test_page_commands.py.
- **The release has its own job on GitHub.** Only that job may write to the repository. It stops when the version's image was
  built from another commit, and the release page now shows the version's own words.
- **A release needs a line for three checks nobody runs by itself**: the layout check, the Unraid template's and the live
  client tests (`tools/release.py --checked`).
- **`tools/run_tests.py` can run the suite in several processes.** `--jobs` says how many; GitHub runs three on each machine.
- **Once a week GitHub looks for newer packages than the published image has.** It only reports.
- **Ranks and scores change at most once every two to four weeks**, unless the shipped ones do harm. Fixes in the code don't wait.
- **There is a "Question or idea" form** beside the ones for bugs and scores.

## Version 1.2.12 (2026-12-28)

Small fixes to the page: Changes, Status and Tasks are easier to read. Nothing about scores, checks or what is sent changed.

After the update: nothing to apply. No score, format or profile changed.

**Status and settings**

- **Changes: the notice at the top uses the whole width of its box.** "Plan is out of date…" broke its line at a little
  over half of it.
- **Changes: "Run plan is waiting" says when the running job started.** It showed the code of the time label instead.
- **Status: the words in a red or amber row sit in the middle of it.** They sat too high.
- **Tasks: the counts are easier to see.** Each number is bold, and colored where the state needs a look, is
  running or is OK. The two folded lines under the list ("more jobs on", "jobs off") have the same numbers and more room above.
- **Tasks: on a narrow window "turn on →" stays in its column.** Between 761 and 919 px wide it ran into the next one, and
  on a touch screen the Run now button did too.

## Version 1.2.11 (2026-12-28)

Fixes and safer checks, and nothing new is turned on. Queue cleaning no longer calls an early episode a fake by its date alone.
Leaving Soon skips a title whose file changed while the confirm page was open. After more than a week without a run, downloads
paused for low space wait for your press. Trends now says why files are still waiting for an upgrade.

After the update: nothing to apply. No score, format or profile changed.

**Queue cleaning**

- **An early episode is no longer called a fake by its date alone.** Grabbed over two days before it airs, it is listed as Early
  and stays, unless a second sign says it is a fake: far too small, no video in it, or a file name that doesn't fit. One without
  seeders waits for your **Remove…**.
- **A finished torrent now stays in the client when Radarr or Sonarr has no indexer of its name**: it was renamed or deleted since
  the grab, or another tool pushed the release. Its seed goal isn't known then.
- **Remove and blocklist… never blocklists when its page said it can't.** A confirm page left open during this update has to be
  opened again.
- **Removals the safety stop held can go now.** An early episode that stays no longer counts for that stop. So a library it held
  for being just over the limit can lose up to 25 downloads (your own limit, if you set one) in one run. Each was due before.

**Low space pause**

- **A pause that never arrived is tried again at the next run**, while the torrent still downloads.
- **After more than 7 days without a run, paused downloads wait for you.** Once space is back an alert says so, and **Start the
  torrents paused for low space…** on To fix starts them. Before, they started by themselves.
- **A torrent you start again can be paused once more** when Optimizearr got no answer to its first pause, and no run had seen the
  torrent stopped before you started it.

**Leaving Soon**

- **A new file stops a delete.** When a whole title's size changed since its confirm page was opened (a better copy came in), it is
  skipped, and the page says so.
- **A title monitored again gets new days.** If somebody monitors a title that Leaving Soon had unmonitored, its grace period
  starts over. After it the title can be deleted. Press Keep to hold it for good.
- **A hold survives a wrong clock.** A title taken out by hand stays out when the server's clock jumped ahead for a while.
- **Deleted seasons are counted as seasons,** not as titles.
- **A confirm page left open during this update has to be opened again.** Its delete is refused.

**Libraries**

- **The deleted file check sends nothing to a Read only library.** Its titles are still listed.

**Trends**

- **What is left says why files wait.** It now shows how many were asked for three times or more with nothing better found, how
  many wait, and how many you left alone. Files below the quality cutoff no longer count as done, from the next audit on.

**Storage**

- **Empty expired… finds old files behind many others.** With more than 5,000 files in the quarantine it could offer nothing
  while files that may go were there. It now offers the oldest that may go, so you may see more to delete. Each file is
  checked as before, and nothing goes without your press.
- **One failed read of the file list no longer empties Storage for 15 minutes.** The next page reads it again.
- **Compare with now** says so when another comparison is running. It waited for minutes before.
- **Expired files that Empty expired… leaves are counted** also when none of them is among the first 5,000.

**Status and settings**

- **A wrong clock deletes nothing that night.** After a jump of the clock, the nightly cleanup of old audits, plans, journals
  and backups waits a night, and Hides come back once the clock is right. The first night after this update removes
  nothing either.
- **Turning on the upgrade search names the day of its file counts.** They can be two weeks old.
- **"No answer from Optimizearr"** also shows when a login page answers in its place, and no longer after one slow answer.

**Docs**

- **README and the guides match this version again:** what to do after an update, which buttons delete torrent files, how many
  servers of each kind you can add, and which apps can send webhooks.
- **20 of the README's pictures are new,** taken of the pages as they are in this version, with made-up data.

## Version 1.2.10 (2026-12-28)

Movies now stop upgrading at 4,100 instead of 3,700, and releases named NOGRP are no longer blocked. **Run the plan and press Apply
after the update.** Until then the upgrade search waits, for TV too, and NOGRP releases are still refused. After Apply, expect more
searches, downloads and disk use for movies. To keep 3,700, set it on the Ladder before you Apply (see "Ranks and scores").
The rest is fixes and clearer words, and nothing new is turned on.

After the update: read the plan, then press Apply. Until you do, the upgrade search waits, and Radarr and Sonarr score as before.

**Ranks and scores**

- **Movies stop upgrading at 4,100, not 3,700.** This is the new default in every Managed Radarr library. A QxR movie can
  now be replaced by its Bluray, a repack, Sartre, SEV or Prof. A Sartre, SEV or Prof file is finished. TV stays at 3,700.
- **Expect more searches, downloads and disk use for movies.** Every QxR movie is open again, and better groups make
  bigger files. Expect one more download for a QxR Bluray, up to two for a web file, and one for a repack. The plan
  lists these files under FILES DEMOTED, and Apply asks for a tick.
- **To keep 3,700, or pick another number,** set Upgrade until score for that library on the Ladder before you Apply. A
  library with its own number keeps it.
- **A movie label placed as "never replaced" may still sit at 3,700,** and can be replaced after Apply. The plan and the
  confirm page name each one. To keep its files, place it as never replaced again on the Ladder first.
- **A movie label or rank of your own placed just above QxR** now gets one point under the score where upgrades stop
  (4,099 by default). Sartre, SEV and Prof can replace a plain file there. A file with any bonus reaches the line and
  is kept. One placed there before keeps its score.
- **Lossless copies, and styles without their own stop score, go to 4,100 too.** Efficient copies stay at 2,200.
- **After the update, the upgrade search waits until you Apply the plan,** for TV too.
- **A release named NOGRP or NoGroup is no longer blocked: run plan and Apply after the update.** The name only says that
  nobody knows the group, so it scores like any unknown one. The cost: a poor one can come in when nothing better is
  offered. Until then Radarr and Sonarr still refuse these names.

**Deletes and quarantine**

- **A torrent stays when another one on a missing disk may share its files.** Also when the other one finished or seeded
  before and started over because its disk was away, and when the torrent to remove isn't finished, so its file is smaller
  than the one the other torrent lists.

**Storage**

- **Copies names the library whose files weren't found,** and asks whether its folder is mounted when none was.
- **Quarantine refuses a file left behind in a torrent folder when it can't ask every torrent client** that Radarr or Sonarr
  names. To fix goes by Deluge's own file lists too, and no longer says to delete such a
  file by hand.
- **The storage check's log no longer counts a file twice** that two libraries share.
- **A button that did only a part says what it did,** such as a corrupt file deleted without a new search. The page called that
  an answer it couldn't read.
- **Move back… says which files stayed and why,** and no longer calls it done when none moved.
- **Beside a damaged copy it says when the other copy hasn't been scanned yet,** on To fix, on Copies and before a delete.

**Settings**

- **An import says when its rules act right away:** queue cleaning's removals, or the upgrade search, are on already.
- **Remove… and Stop checking also take out what is that library's own:** its number for the Your own scores search, its
  language, and its holds on files with HDR or lossless sound. A library you add later under the same name used to get
  them. The confirm names what goes, and Undo puts it back.
- **A hold on HDR or lossless files that is set for a name that is no library is said on Schedule and in the upgrade
  search's log.** That happens when you change a library's name in the config file. Tick the hold for the new name.
- **A time you type on Schedule is no longer lost.** Typing in a time, hours or cron field now picks its button. Without
  the page script, the save says which field was changed beside a button that isn't picked. The path fields under Safety
  checks work the same way.
- **A time typed with three digits is refused when it can mean two times,** such as 100. Type 0100 or 1000. 930 is still 09:30.

**Security**

- **The support bundle hides the trackers and indexers your settings name,** in its logs too, and a Telegram chat id.
- **An app's health line is kept without the rest of an address.** A health row you hid that has an address in it comes back once.

**Docs**

- **How to move to another server,** and corrected words about logging out, imports and quarantine.
- **The security guide says that Safari can't pass `fetch_metadata_gate: "enforce"`.** Every confirm opened in Safari over
  HTTPS is refused then. The default, `"report"`, works.
- **The FAQ's steps for coming from TRaSH, Recyclarr or Profilarr show a real plan** before anything is applied, and how to go
  back. A Read only library is never in a plan.

**Trends**

- **The large chart on Trends answers a tap, a slide and the arrow keys.** It shows each library's value for the day, also to a
  screen reader.
- **What is left:** for each Managed library, how many files have nothing left to gain in score, can still get better, or are
  left alone. The three add up to its files.
- **No time to clear while the fall is slowing.** It only grew from week to week.
- **The Estimate no longer counts files of a season that isn't monitored** as ones the search would upgrade.

**Pages**

- **Sorting or paging Storage and Queue keeps you at the table.** The page no longer jumps back to its top.
- **The search box finds a setting by its own name.** Type "grace period" and it opens the Leaving Soon rules
  at that field. Where a field has no place of its own, it opens the card.

**Keep it fixed and Undo**

- **An indexer priority you put back stays put back.** Keep it fixed moved it again when you had undone Set the suggested
  priorities….
- **A label run that stops half way says what it did set.** When Radarr or Sonarr didn't answer in the middle, the report was
  lost, and Keep it fixed set a label again that you had undone.
- **Undo of an Apps fix checks the name.** After an app was rebuilt or moved, the same number can be another indexer. The Undo
  of that one is refused then, also after a rename, and says how to set it back yourself. The others of the press go back.
- **Monitor and Unmonitor name the title they changed**, also when that number is another title now than on the page.

**Apps**

- **Keep it fixed stops when its own record can't be read.** It used to start a new one, and could then set again what you
  had changed back. It now leaves the file alone and says how to go on: restore it, or move it aside.

**Upgrade search**

- **After a long pause it leaves old imports alone.** The repair of imports that lost their release group looks at most 30
  days back. `repair-imports --days N` lists older ones.
- **It doesn't start when an app no longer holds Optimizearr's formats,** such as after you put Radarr or Sonarr back from
  its own backup. One such library holds the search for every Managed library. It asks for the config check, then plan and
  apply.
- **A clock that ran ahead no longer ends your skips.** A title you skipped for 90 days is skipped again once the time is right.
- **How long until each title was searched for once, for each kind by its own daily limit:** "x264 files: about 7 days",
  "Cutoff unmet and Missing: about 5 months, at 2 a day each". One number for all of them was far too short for the slow
  kinds.

**Changes**

- **Apply's confirm lists imports and list clean-ups first,** not under "and N more".
- **Restore's last line names what was left alone.**

**Leaving Soon**

- **Another Plex library chosen: its titles no longer count as taken out by hand.** They were held out for 30 days. Now those
  that still match start again with new days, and the run says that the old library's collection stays.
- **Titles it doesn't know in its collection** are no longer called yours for certain: after an older /config folder came
  back, they can be its own.

**Checks**

- **A setting the Apps check couldn't read is "not checked".** It used to drop the warning, and could say "fixed". Now it
  names what it couldn't read and keeps what the last check found there. Lidarr, Readarr and Whisparr too.
- **The Plex, Jellyfin and Emby checks no longer say "Clean" when a library couldn't be read.** They name it and keep its
  last results. A library that had files and suddenly lists none counts as empty after three checks.
- **Lost watched marks stay on To fix** until the title is watched again, is gone, or you hide it. They were listed once,
  then forgotten. If you marked something unwatched on purpose, hide its row.
- **Jellyfin and Emby:** when the played state can't be read, watched titles are no longer all listed as lost, and
  the check doesn't say "Clean". A server that doesn't answer keeps its last results on To fix.
- **Home videos in Plex are no longer listed as "unmatched".** Only movie libraries that share a folder with Radarr count.
- **The deleted file check no longer loses its memory** when an app lists no titles once.

**Torrent pauses**

- **A torrent you started and then stopped yourself stays stopped.** The pauses for low space and for the mover no longer
  start it again, once one of their runs has seen it running.
- **Deluge: a torrent that vanished in the middle of a pause no longer leaves others stopped for good.** Those that were
  stopped are remembered and started again.
- **The mover pause counts its longest hold for each torrent by itself.** A torrent starts again after 8 hours at most, or
  after the hours you set, whatever the mover says.
- **When a torrent client's address changed, the torrents stopped at the old one aren't forgotten.** An alert says so, and
  the Start button takes them off the list.

**Queue cleaning**

- **An early episode from a file such as `readme1.mkv` or `web.mkv` gets a To fix row too.** A number or a common word in
  the name is no sign that it is the episode. It removes nothing.
- **A config check of one library no longer lifts the hold for the others.** After `verify --only sonarr`, "not an upgrade"
  downloads in Radarr stay held until a check that reads Radarr passes.
- **Remove the N flagged downloads… names a library that didn't answer**, or whose queue is too long, instead of saying that nothing is flagged.
- **Queue shows Lidarr's stalled torrents** (Lidarr 3.1.2 and newer), with what the torrent client says. They are only
  listed.
- **A Deluge torrent isn't moved off a label when that would make Deluge stop, remove or move it.** This is only so when
  the label has settings of its own for that and Deluge's general ones are on.
- **Downloads held because their library was left out of the config check still count toward the safety stop.** 21 to remove
  and 5 held that way are 26, so nothing goes.

**Setup and the first day**

- **A wrong key is put right in its own row.** When a key or an address fails its test on the setup wizard's step 2, the
  answer says what to do in that row. It used to send you to Settings → Keys, where the right key failed too.
- **An address without its URL Base is named.** Radarr and Sonarr answered such a read, but every change would have failed.
  The test now says which address to use, with a button that fills it in. Test on Settings → Keys says it too.
- **Only have Radarr, or only Sonarr?** Press I don't use this one on step 2 of a new setup, and Save leaves the other
  example library out.
- **Save saves what its confirm page listed.** When another tab changed an answer since, nothing is saved and you check
  again. A private tracker you tick is saved by its name, also when the list changed meanwhile.
- **An address that was refused is kept without its login or key.** What followed a ? or # in it is no longer kept in the
  setup's draft file.
- **A /config folder that can't lock files is named as the reason** when Optimizearr doesn't start. It used to say that
  another copy was running.

**Notifications and jobs**

- **Messages that wait for a target go out about a minute after it works again,** also after a Send test that arrives.
- **With Report only on, the Deleted file check runs as a report.** It ended as failed.
- **A "New on To fix" message opens the New tab.** It opened the first tab with rows, often old ones.
- **Weekly checks missed during a stop now run after the start.** A server that is off on Sunday morning never ran them,
  and nothing said so. They only read, and start a minute apart. The storage and torrent checks may wake sleeping disks.
  A job on a cron line still waits for its next time.

**Safety**

- **A key right after the host (`https://host;jsessionid=…`) is hidden** in an app's own error text too.
- **Removing a webhook needs a page with a login,** as making one does. With "No login on this network" anyone at home could.
- **A title in two lists of `overlay.json` (a hand edit):** the page's own Keep or Efficient now wins over an entry by name,
  except one in a later Keep list, as before. The plan says which list is used. Leaving Soon leaves a title alone that any
  Keep entry names.

**Pages and guides**

- **Explain knows a release's language** for a format that asks for a size and a language, so it can answer more often.
- **The docs say that the Deleted file check also refreshes titles in Read only libraries.**

**Status, Ladder and Templates**

- **The notice after an update is one closed line when there is nothing to press.** It says how many checks run again; the
  list and its button are inside. It stays an open amber card while a plan or an Apply waits for you.
- **Hide staged on Titles by style no longer leaves a page empty.** The pages now hold only the titles that are left, and
  the page says how many staged ones are hidden.
- **A legacy label lands where the Ladder says.** With a rank change staged, its places and the preset for low ranks could
  stage another score than the one shown.
- **A 4K-only template can't be staged for a Managed 1080p library.** It would have stopped every 1080p release there.
  A profile named as a 4K one still takes it.

**Status**

- **Status no longer says All good when jobs missed their runs, or when something has held the upgrade search for over a
  day.** It turns amber and says which, with a link. It sends no alert.

**On a phone**

- **Scores below zero and times can be typed on an iPhone.** A time may be typed without its colon, as 0330.

**Ladder**

- **When upgrades stop has its own card near the top.** It says in plain words at which score a file is finished, for each
  profile, and **Change these scores** opens the form. It was a folded line called Profiles under the table.
- **A file that has reached its score links to that card**, on its title page, in Why not and in Explain. The search box
  finds it too: type "stop upgrading", "until" or "cutoff".
- **The Staged bar's two halves stand on one line**, also while a plan runs, and the dot of a Staged mark no longer
  covers its first letter.

**Recommended setup**

- **Indexer priorities you set yourself are no longer ticked for you.** The row starts unticked when one of its indexers
  has another priority than Prowlarr's own 25, or is private, and says which.
- **Declined indexer priorities stay declined.** They came back each time the suggested numbers changed. **Offer it
  again** brings them back.

## Version 1.2.9 (2026-12-28)

Pages open faster with a large library, and a stop of the container no longer cuts off a button's work at once. Status says what
last night did. **If the upgrade search is on, read "Upgrade search" first:** it also searches files that reached their score but
are under the quality their profile wants, at most 2 a day unless you changed that.
No score changes, and nothing new is turned on.

**Speed**

- **Pages open faster with a large library.** In a test with 44,000 made-up files, Storage's file list took a quarter of
  the time or less, and Status, Search, Tasks, Trends and most of Settings about half to two thirds.
- **Why not and Check again on Apps ask your apps side by side.** In a test with eight made-up libraries that each took
  0.15 seconds to answer, Why not took 6 instead of 18 seconds, and the Apps check 9 instead of 44, with half the data.

**Queue cleaning**

- **A long message from an app can't leave part of a key behind.** Queue cleaning now hides a key in it before it cuts the message
  short, not after. No real message with one is known.

**Status**

- **Status says what last night did, in short.** The green card counts the files that came in, what the upgrade
  search looked for and grabbed, and the jobs that failed. The files, the grabs and the failed jobs link to their lines.

**Activity**

- **Last night no longer misses files that came in after 05:00.** The upgrade report reads once more at 08:05, when the
  night is over.
- **A night without a search says so.** When the upgrade search is held, paused or off now, Last night tells you, with a
  link to the reason.
- **Last night names a library that didn't answer** the last upgrade report, as its files may be missing.

**Upgrade search**

- **The confirm that turns the search on says what it costs:** searches a day, how many files are x264 or below the
  wanted quality, about how much that is to download, that a seeding torrent keeps the old file, and which library has
  no Recycle Bin.
- **GB to keep free is a field on Settings → Schedule.** The search waits while a library's disk has less. A new install
  starts with 50 GB. Your setup keeps what it has: 10 GB unless you changed it.
- **A file under the quality its profile wants is searched even when its score is high enough,** x265 files too. It is in
  the **Cutoff unmet** list and starts by itself where the upgrade search is on. That list's limit stays (2 a day, unless
  you changed it). A file you picked by hand is left alone.
- **Radarr and Sonarr look at quality before score,** so a 1080p file with a lower score may replace a good 720p one, also
  one with lossless sound or HDR. **Keep** or **Skip** on a title prevents it, and the two new ticks do so for a library.
- **How a search ended is told better:** the same torrent grabbed again counts for the later search, a season is followed
  until its last download is in (14 days at most), the release named is the one that came in, and a title you removed
  keeps its result.
- **Keep HDR or lossless sound, per library.** Two new ticks on Settings → Schedule, both off: hold files with HDR, and hold
  files with lossless sound. Ticked, the upgrade search looks for no better file for them. Untick both before you go back to
  1.2.8 or older.
- **What the ticks don't stop:** a release that Radarr or Sonarr takes on its own, a search you start by hand, and the fixes
  for a wrong language, poor 4K HDR and broken files. In a season, those can also replace the files beside it.
- **Without the ticks, a better quality can cost a file its HDR or its lossless sound.** That goes for files the search takes
  since this version and for those it took before.

**Indexers**

- **Stalled torrents:** a new table on Indexers counts, for each torrent indexer, the grabs that queue cleaning found
  stalled, beside the Minimum Seeders Radarr and Sonarr use for it. It only reads, and it says when queue cleaning couldn't
  count. It fills with the next Indexers report.

**Buttons and confirms**

- **A stop of the container waits up to 60 seconds for a button's work** instead of cutting it off. If that isn't
  enough, Status names the button and the title for 3 days, so you can look before you press again.
- **A tip for Unraid, not needed:** Settings → Docker → Docker Stop Timeout at 70 gives a button that time with Unraid's own
  Stop and Update too. They use that number (10 seconds unless you changed it), not the template's. The field may only
  show while Docker is stopped.
- **22 more buttons that can take minutes show a Working… page,** such as Remove from queue, the indexer tests and the
  torrent buttons. Pressed again while it runs, a button opens that page and sends nothing.
- **A double click on a confirm shows the result** of the first click, no longer "wait 30 seconds".
- **A result that came after you left is said.** Search now's message stays until the result is in, and any page you
  open next names what is done and what ended with an error, with a link.
- **A button waits as long as the app may need:** up to 200 seconds, not 90. When its time is over it says what went
  through and what was not sent.

**Pages**

- **A page says when Optimizearr stops answering,** and since when, with a Try again button. A button that gets no answer
  within 30 seconds says that it may still have been done.

**Alerts and jobs**

- **A check that only reads ends at once when the container stops,** so it no longer alerts about apps that stop
  at the same time. It keeps its last result and runs again after the start.

## Version 1.2.8 (2026-12-28)

A removal does what its confirm page said, or nothing. A play on any of your media servers keeps a title out of Leaving Soon, and one missing quality
profile no longer stops plan and Apply for the other libraries. **With two media servers, read "Leaving Soon" first:** one that is off now stops its
sync and its Delete. **If the upgrade search or queue cleaning is on, read "Upgrade search" first:** it can start again by itself.
No score changes, one new setting (for Plex), and nothing new is turned on.

**Notifications**

- **An alert shows only the host of an address.** The rest can hold a tracker's or an indexer's key. Links to this page stay whole.

**Deletes and quarantine**

- **Kept twice goes by the episodes Sonarr says a file holds**, not only by its name ("S01E01 Folge2" may hold two). One more read for each
  series kept in two libraries. When Sonarr doesn't answer, nothing of that series is named.
- **A movie's copy that failed the last integrity scan is the one to go**, whatever its score: on Copies, To fix and Free up space.
- **A damaged episode is named, to replace first.** The biggest library of a series stays the one to keep.
- **Replace file… and Leaving Soon refuse more:** another library that lists a file or folder that isn't there may mean this one, renamed. The size
  doesn't matter any more, so a real HD or 4K copy can be refused too. The page says what to do in the other library first.
- **A torrent under NZBGet's whole-share folder stays**, and the page says why. Set `nzbget.path_map` to NZBGet's own download folder.
- Texts saved before 1.2.2 no longer show the end of a password that was cut off or holds a quote.
- **A torrent stays when another one that may share its files has only some of its own here.** Before, one new file in that
  torrent's folder was enough to take all of it for present, though its disk or mount was away. Now the files are looked for by
  name.
- **An unfinished Transmission download is no longer offered for Quarantine…** Its `.part` file was listed as left behind.
- **Quarantine… now goes by Deluge's own file list,** so a torrent you renamed by hand there no longer loses its file. If the
  list can't be read, nothing moves.
- **Quarantine… leaves subtitles alone when another video there has the same name.** They may belong to the copy that stays.
- **Compare with now on Storage takes less memory on a large library.** It reads only what it compares, and uses the file list the
  Storage page already holds.

**Queue**

- **A download that is going fine can be removed too.** Under "Downloading normally" on Queue, and on the title's page, each
  has Remove… with the usual confirm and checks. The title's page also says how far it is.
- **Remove… on a running Usenet download doesn't stop it in SABnzbd or NZBGet.** The confirm says so: stop it there too.

**To fix**

- **Review one by one goes on by itself.** After an answer the next card opens, with a line that says what was done, and Undo
  for Hide. At the end it says how many rows have no answer yet.
- **On a phone the main button, Hide and Next stay in view** while you read a review card.

**Changes**

- **One button for deleted titles on your lists.** One deleted title on a Keep or Efficient list holds back every move out of them in that
  library. Changes now names the ones that are gone and offers to take them off. It is staged like any other change, until you Apply.
- **A renamed or deleted quality profile stops only its own library.** The others still plan and apply; the upgrade search
  waits everywhere until it is fixed. Changes says which profile is missing, its new name if known, and where to choose it.
- **A profile that is still in use no longer fails the Apply.** The plan names the titles that use it and leaves it. Once
  they have moved, a later plan deletes it. The Apply's result names it, and the upgrade search leaves those titles out.
- **No title moves into a profile that no plan sets up.** The move is left out and the plan says why. Until that is fixed, the
  upgrade search leaves a title alone that belongs in Keep or Lossless, and while one waits, queue cleaning's own removals pause.
- **An Apply that needs a second round says so.** Deleting the *File on disk* format by hand, or switching a feature off,
  ended in "check found something". Now it says part 1 of 2, and one more plan and Apply does the rest.
- **Stop scoring it no longer leads to a delete.** With "Delete formats this tool didn't build" on, a format you chose to
  stop scoring stays in the app at 0.
- **A profile or format of your own with a name like ours is no longer an error.** A profile that ends in "· Keep" and that
  nothing scores, or your own format with x264 in its name, gets a note in the plan.
- **Your choice for file names stays.** An update of a format no longer turns off "Include Custom Format when Renaming".
  Compare and Restore now see that switch and the names of the conditions.
- **The plan shows every setting that changes.** Upgrades Allowed, the minimum score and the cutoff come first and never
  fold away; only long score lists do.
- **The note about changes you didn't stage shows again.** Apply's confirm had lost it. It also shows when a group's move,
  which counts for every library, is staged.
- **The plan warns of a picked 4K profile before the Apply,** not only after it.

**Buttons and confirms**

- **An old Replace file… or Delete this copy… can't hit another title's file.** The button now names its file and title, and nothing
  is deleted when the app has another one under that number, as after a library was pointed to another app. The confirm shows
  both as the app has them now.
- **The Monitor and Unmonitor confirms now say that Sonarr turns on every episode of a season,** and the Restore… confirm says how
  many of the titles it monitors again have no file now.
- **A removal does what its confirm page said, or nothing.** With Remove with files… and Remove the N flagged downloads…, files the page
  said stay could still be deleted when the reason was gone by the press. Now they stay, or the download is skipped and named.
- **Reload a page that was open during the update.** Remove with files… and some other buttons refuse a press from a confirm page of
  the older version, because it doesn't say everything they now check. Nothing is sent.
- **Fix the label…, Set to 1080p… and Relabel… change only the files their page lists.** One shown as left alone, or that came later, waits for
  the next press. Relabel… now lists every file it changes.
- **Empty expired…, Quarantine… and the torrent buttons do only what their confirm page lists.** A file, subtitle or torrent shown as
  "left alone" could be done too. Not so for Undo, Move back and the two Start torrents buttons: they check again when you press.

**Safety**

- **An import adds to your "leave alone" lists.** Leaving Soon's keep tags and people, and the tags, trackers and clients
  that queue cleaning and the upgrade search skip were replaced by the other tool's. Now both count, and the page says what
  an import adds to and what it replaces.

**Leaving Soon**

- **A play on any of your media servers now keeps a title.** With Plex and Jellyfin (or Emby) both set up, a library asked only
  its own server, so a movie watched yesterday on the other one could still be deleted. Without Tautulli, Plex tells only its
  own account's plays, and the page says so.
- **"Franchise watched recently" counts those plays too,** for a movie of the same collection. One that was played, but nobody knows
  when, counts as played now.
- **A second server that is off or empty now stops the sync and the delete,** and the page says which one. To leave a server
  out, turn its **Read watch history** off. The page then says that its plays aren't counted.
- **On Jellyfin 12, a title in a collection should no longer vanish from Leaving Soon's list.** It asks for the titles themselves now, not
  the collections. Not tried on a real Jellyfin 12 yet.
- **What a server can't tell is named:** Plex titles without an id, home video libraries, and played episodes under no show. For
  Leaving Soon, a title that was started counts as played even when the server's play count says 0.
- **Plex can be left out too:** Settings → Integrations → Plex → **Read watch history**, on until you turn it off. Off, your
  libraries on Jellyfin or Emby don't wait for a Plex that is off, and a title watched only on Plex can be deleted.
- **Turn Read watch history on again for Plex before you go back to 1.2.7 or older:** those refuse a config that has it off.
- **A label, collection or tag that keeps nothing is now named.** When one you keep titles by was renamed or is gone, its titles
  could leave without a word. The page, the run and the Delete confirm now say "No label 'Never delete' in Movies: it keeps
  nothing."
- **Turning off per-season rules gives the whole series a new grace period.** It kept the old date of its one season.
- **The Delete confirm says "1 season" when only a season goes.** Its heading and button called it a title.

**Restore**

- **Restore into a rebuilt app moves no wrong title.** A rebuilt app numbers its titles anew. New backups know which title
  each number was; a title that doesn't fit keeps its profile and is named. For older backups the confirm says this can't be
  checked. An empty app counts as rebuilt too.

**Upgrade search**

- **Undo this search run leaves finished downloads alone.** A torrent that was done and waited for its import could go with
  its files, though the confirm said it would be skipped. The list now names it, with why. So does one whose progress can't be
  read.
- **Undo this search run works for NZBGet's downloads.** They were left off its list without a word.
- **A title you unmonitor is no longer searched by the run that is under way.** Its list can be a day old. Now each title is
  looked at again right before its search: unmonitored or tagged to be left out by now, it is skipped. So is one in a Keep
  profile, when Keep titles are left out of searches.
- **The upgrade search and queue cleaning can start again by themselves after this update, if you turned them on.** That is when the
  config check failed before and passes now, for instance because of titles in a profile you are deleting, or a move or a delete that
  this version no longer plans.
- **Don't want that yet?** Turn both off on Settings → Schedule before you update. The search asks for new files, and queue cleaning removes
  bad downloads, without a press.

## Version 1.2.7 (2026-12-28)

Alerts that arrive, and pages that promise only what happens. One message says that Radarr or Sonarr is down and one that it
is back, a message that didn't get through is sent again, and a title's page gives the same answer as the upgrade search. A new
movie with lossless sound no longer stops that search. No score changes, no new setting and nothing new is turned on: coming
from 1.2.6, this version itself asks for no Apply.

- **Free up space leaves out x264 files that won't be replaced.** Titles that aren't monitored, and files whose profile
  upgrades no further by score, are named beside the number. The next storage check has to run first.
- **A file moved to the quarantine is no longer counted twice** on Free up space.
- **The torrent check no longer calls a torrent orphaned** when Radarr or Sonarr gives an answer it can't read, and
  Leaving Soon no longer writes a season down as deleted after such an answer.
- **Compare an older file list with now** (Storage → Space hogs → Older file lists): which titles and seasons have fewer
  files since then, with the sizes and a CSV. For the owner's login only. It only reads.
- **What came after each queue-cleaning removal, by reason** (Queue → Removals you might regret): how often the title got
  a copy later, a worse one, or nothing new in 14 days, and how many are too new to say.

**Notifications**

- **A message that couldn't be delivered is sent again**, to that target only, for up to 24 hours: when it gave no answer,
  was rate-limiting or had an error of its own. A problem fixed meanwhile isn't sent.
- **"Fixed" reaches a target that gets high alerts only** when quiet hours held it back.
- **To fix names a target that takes no messages**, with what its answer means and Send test. Its row on Settings →
  Notifications says when it last took one.
- **A long digest ends at a whole line** on Discord, Pushover, Slack and Telegram, says that there is more, and keeps its
  link.
- **The Home Assistant, Uptime Kuma and Prometheus recipes see open problems too**, such as an app that is down. Copy them
  again from the guides: `ok` alone never said that.
- **One title the media server refuses no longer silences Leaving Soon's notices.** What a stopped run didn't say goes out
  with the next one.
- **A household target gets every Leaving Soon notice.** A run a little under a day after the last one kept its notice for
  the digest, which such a target doesn't get.
- **Leaving Soon's notices name the season and give each title its own date**, soonest first. "Nothing is deleted" is said
  only while Delete is off.
- **One message when Radarr or Sonarr stops answering, one when it is back.** Each job that failed on it sent its own. The
  message names the library and what failed. Mute or move it as `app not answering`.
- **A short restart sends almost nothing.** The config check looks again after 10 minutes. Only a job that changes something
  and missed its turn is named.
- **Most checks that failed meanwhile run again by themselves** once the app answers. A job that changes something, and the
  file integrity scan, wait for their own time.
- **A disk you clean up regularly no longer sets off the disk alert each time.** While each clean-up brings back what was
  used, you get one quiet notice a month that says how long the space lasts without the next one. A missed clean-up or a
  nearly full disk still gives the loud alert.

**Buttons and confirms**

- **A torrent stays when a missing disk may hide who shares its files.** When another torrent's files are missing here and
  one has the same size, this torrent now keeps its files. Until now they counted as shared with nobody. Queue says what to
  do.

**Leaving Soon**

- **A title you take out of the collection by hand is no longer deleted.** Until the next sync, **Delete ticked…** still
  offered and deleted it. Now it reads the collection in Plex, Jellyfin or Emby again, for the confirm page and before
  each delete. If it can't be read, nothing from it is deleted.
- **The Delete confirm now deletes only the titles it lists for deletion.** One it showed under "Not deleted" was deleted too,
  if its reason was gone by the time you pressed. With per-season rules, a season the page didn't list could go too. Both
  faults are older than this version.
- **A second media server: the page now says which plays aren't counted.** With Plex and Jellyfin both set up, a play on
  one doesn't hold back a title on the other, unless Tautulli tells it. The Leaving Soon page and the Delete confirm warn of that.
- **The Monitor… confirm no longer promises too much.** It said Leaving Soon never deletes a title you monitor again. It can
  offer it again later. The confirm now says what keeps it for good.

**Upgrade search**

- **A new movie with lossless sound no longer stops the upgrade search.** In a Managed Radarr library it waits to move to its
  Lossless copy until you press Apply. The config check now passes and says so. The search leaves that movie alone.
- **Queue cleaning's removals still pause while such a movie waits**, and Queue, Status and Tasks say so.

**Changes**

- **A title that arrives between Run plan and Apply no longer fails the Apply.** The next plan moves it. When a planned title
  left meanwhile, the message says that, not "edited by hand?".

**Pages and guides**

- **Last night says why a job failed**, also when a later run worked.
- **Trends and the weekly report no longer count old numbers.** A library the audit can't read any more says when it was last
  read, and is left out of the totals. Status and the dashboard summary do the same.
- **The line at the foot of every page names the jobs that change things on their own.** It said that changes happen only when
  you press a button, which isn't so once you turn one on.
- **A title's page promises no search that won't happen.** It could say the upgrade search looks for a title that it skips,
  rests, holds or leaves out by a setting. Now the page, Why not and the search's plan give the same answer.
- **A title page says how many searches found nothing,** and until when it rests. It no longer says the search gave up.
- **Why not no longer calls a missing title "due"** when its Keep profile or a tag for that kind of search leaves it out.
- **A file under the quality cutoff is no longer "At target"** on its title page. A better quality still replaces it,
  whatever it scores, and the page says so.
- **Why not finds titles with accents and in other alphabets.** "Amelie" finds "Amélie", and "Title 2011" works without
  brackets.
- **Review one by one: Hide no longer skips the next card.**
- **A library on "Smallest files" is no longer offered "Efficient"** for a title. Its upgrades would stop earlier there than
  the library's own, so it could keep a bigger file.

## Version 1.2.6 (2026-12-28)

Queue cleaning and deletes with fewer surprises, finished downloads that nothing imported, and two small score changes. After the
update one plan runs by itself and only reads. Read it, then press Apply. **Until you do, the upgrade search waits**, and Radarr
and Sonarr score as before. **If queue cleaning removes downloads for you, read "Queue" first:** it now also removes torrents that
never got any data and, only with "Leave alone past" set, stuck ones in the incomplete folder. Category moves on Deluge or
rTorrent: read the first line below. No job or option is turned on for you.

- **Category moves now work on Deluge and rTorrent.** If you have them on, finished torrents there really move to the
  rule's category from the first run after this update. Before, the tool didn't read when a torrent finished, so none
  was ever moved. No move without that time.
- **Private trackers: only the tracker's name is kept now.** Since 1.0.0 the queue report held a listed torrent's full
  tracker address, often with your passkey, and `/api/queue` showed it to all who can read your pages. If that is only
  you, do nothing. If not, get a new passkey after this update.
- **Old reports are cut when they are read.** Old queue cleaning journals and the state database are not changed: they
  hold the old address until they expire (180 days unless you changed it). No page shows it. Don't share a copy of
  `/config`.
- **Keys in an app's own words are hidden too.** Three reports could show SABnzbd's API key or an indexer's. If others can
  read your pages, make new keys after this update. Then put SABnzbd's in Radarr, Sonarr and Optimizearr, and the
  indexer's wherever you use it, or downloads stop.

**Torrent clients**

- **Category rules that go in a circle move nothing.** With `radarr` to `seed` and `seed` to `radarr`, the same torrents
  were moved again at every run. Now the job says which rules, turning it on is refused, and an import leaves them out.
- **Undo of a category move works on rTorrent when the old label is gone.** rTorrent has a label only while a torrent has
  it, so after moving the last one Undo put nothing back. It now puts back the label that torrent had, and no other.
- **A torrent that just finished in Transmission is no longer tagged "noHL".** The 24-hour wait counted from when it was
  added, not from when it finished. If a client doesn't say when a torrent finished, it isn't tagged, and the log says
  so.
- **Space pause says when it can't tell how much room is left.** Without qBittorrent, or with several, it needs `path`
  in its settings. Without it, it did nothing and still counted as set up. The turn-on page, Schedule and the job's
  result now say so.
- **A torrent under a `usenet` folder that can't be read here keeps the others in the client.** It may link to their
  files, so nobody can tell whether they are shared.

**Storage and deletes**

- **The delete button is for the worse copy.** For a movie in two libraries, To fix and Copies side by side now name the same one:
  the lower score, or the smaller file when the scores are equal. No copy is named when that can't be told, or when the
  libraries give points in different ways.
- **"GB to free" is right for titles kept twice.** It counts what really comes back: every copy but the one to keep, and of a series
  only the episodes both libraries have.
- **Same file name, no storage folders set:** Delete this copy… is now refused also when the sizes differ, because an app can list an
  old size. Set the storage folders to let Optimizearr look.
- **Two deletes never cross.** Delete this copy…, Replace corrupt file…, Leaving Soon's delete and Empty expired… now wait for each
  other, so two presses at once can't delete both copies of a title.
- **A damaged file no longer counts as the copy that stays.** When the last integrity scan found that the other copy won't play,
  Delete this copy… and Empty expired… now refuse, and say why.
- **A Recycle Bin inside a library folder** no longer shows up as files that no app has, and a folder in it can't be added as a title.
- **Quarantine says when a file may be your only copy:** a leftover file from a torrent folder says so on the confirm page. Every page
  now says that Empty expired… is turned on under Settings → Rules → Quarantine rules.

**Docs**

- **README and install say what stays behind when you remove the container,** and what to undo first.
- **The README's `docker run` gives the container 70 seconds to stop,** so an update no longer cuts an upgrade search short.
- **The FAQ answers "Why does it grab the same release again?" and other common troubles,** and the comparison page is up to
  date for Recyclarr, Configarr, Cleanuparr and Rangarr.
- **The assistant guide starts with `doctor`,** not the whole test suite, and covers both parts of the first setup.

**Explain**

- **"Would it replace your file?" says when that depends on an Apply:** with saved changes that you haven't applied yet, such as
  Smallest files, it no longer says a plain no about a release that may be an upgrade after the Apply.

**Naming fix**

- **The pilot renames the title you confirmed, and no other.** Two titles of one name in a library were both renamed. When
  the list changed since the page was drawn, it asks you to pick again.
- **A pilot that renamed nothing no longer unlocks the batches.** It says so, and you pick another title.
- **It lists only files a rename can help.** Files whose names already have the codec and the group are counted in one line
  that links to Mis-scored files.
- **Every library can get its pilot.** The menu stopped at 300 titles over all libraries, so a second library could be left
  out. The counts are of all titles now.

**Free up space**

- **Already in the quarantine is one of the ways.** It shows the space of files whose time is over, and how much still
  waits. Files that are linked somewhere else, or that may be your only copy, are counted apart and add nothing.
- **Titles kept in two libraries are now one of the ways,** with the same number Copies side by side shows and a link to it. Before,
  the page left them out and said that no second copy was found.
- **An old file that a torrent or another folder still links to adds nothing now,** because deleting it frees no space. The page says how
  many there are.

**Queue cleaning**

- **A word in a release's name no longer makes it a failed import.** A finished download called "Password…" or "The
  Sample…" that only waited, for example on a locked file, could be removed. Now only what Radarr or Sonarr says counts,
  or a sample's file name.
- **"Far too small" no longer guesses a length.** With no length known in Radarr or Sonarr, a small download was judged
  as a 100-minute film or a 45-minute episode and could be removed. Now it is only listed, with "length unknown".

**Queue**

- **Check now on Queue and Strikes:** reads the queues once and shows what it finds, without waiting for the next run. It
  only looks: nothing is removed, no search starts and no strike is given, also when queue cleaning removes on its own.
- **`queue-clean --look` renews the report and does nothing else:** no removal, no strike, no search. Queue and Strikes say
  so, and how old the downloads of a library are that didn't answer.
- **Queue cleaning now removes and blocklists a torrent that never downloaded anything** (qBittorrent only). qBittorrent and
  the disk must both say so, and `path_map` must be shown right by another torrent. No new search before the episode airs.
- **Downloads that finished after they were taken off the queue are listed,** with their folder, under In qBittorrent only,
  and as one row on To fix. Fakes left in qBittorrent have their own list there.
- **Your limit "Leave alone past" now also decides about unfinished torrents in qBittorrent's incomplete folder.** With no
  limit they all stay: a stuck season pack there could be removed before, and isn't now. With one, stuck ones below it are
  deleted with the part they have.
- **If you already set `never_above_percent`, that deleting starts with this update.** Set it to 0 (Settings → Rules → Queue
  cleaning rules → Leave alone past) if you don't want it.
- **A stuck upgrade whose torrent has to stay in its client now stays in the queue too,** so Radarr/Sonarr still imports it when
  it finishes. This is only so when every title in it is known to have a file.
- **Any other stuck torrent that must stay in its client leaves the queue as before,** so another release can come. If it
  finishes later, nothing imports it by itself: To fix lists it, and you import it by hand.
- **Without a `path_map`, no stuck upgrade leaves the queue by itself any more,** because its files can't be checked. Set it under
  Settings → Integrations, at your torrent client ([how](docs/download-clients.md#cross-seeds)).

**Changes to apply**

- **Undoing an Apply also monitors the titles again that it unmonitored (Leaving Soon).** Restore… names them first:
  the app looks for them again and may download. A season that had an episode off before stays off, and is named.
  For an Apply made before this version it only says how many stay off.

**Wanted**

- **A list that couldn't be read says "not read", never 0.** The last good list stays, with its age. Check again no longer
  throws the lists away before it reads.
- **Below cutoff says what the file is and what it should be:** "WEBDL-720p, wants Bluray-1080p".
- **Find a title** on one library's Missing or Below cutoff list. It says how many titles it looked through.
- **"In the queue" on titles that are there,** so you don't search them again. It says when the queue was checked.

**Scores**

- **4K: an MP4 release ranks below the same one in MKV.** Managed (4K) libraries get one more format, "MP4 release" at -125; Dolby Vision, HDR or a listed group still counts for more. It needs an Apply. A 4K file you have from an MP4 release can be replaced by the MKV.
- **More Usenet re-posts keep their encoder's rank.** This is for encoders whose name counts only at the end: `-Scrambled`, `-RePACKPOST`, and two such tags in a row, such as `-xpost-Obfuscated`. It needs an Apply.

**To fix**

- **An episode imported days before it airs, from a file with an unrelated name,** gets a row: it may be a fake, so play it
  first. Early files with a fitting name are left out.

**Buttons and confirms**

- **A torrent stays when a file in the torrent folders can't be looked at.** An older fault: in a folder that could be listed
  but not opened, a file shared with another torrent went unseen, so this torrent's files could be deleted. A hardlinked
  copy survived that, a symlink lost its data.
- **Queue says what to do when a folder keeps torrents in their client** because it can't be read.

**Leaving Soon**

- **A title stays when its folder can't be looked at here** and another library may keep files in it. Until now that check
  found nothing then, and the delete could take the other library's files too.

**Storage**

- **The Storage check names the folders it couldn't read** on Storage and To fix. Until now their files were missing from the
  lists as if all was well, and a Recycle Bin that couldn't be read counted as 0 GB.
- **The torrent check names them too,** on To fix, instead of saying 0 left behind and 0 dangerous files.
- **Quarantine no longer says it is empty** when its folder can't be opened.

## Version 1.2.5 (2026-12-27)

Score fixes, a "Smallest files" order you can pick, and an answer to "would this release replace my file?". After the
update one plan runs by itself, and it only reads. Read it, then press Apply. **Until you do, the upgrade search waits**, and
Radarr and Sonarr score as before. Nothing is applied by itself. Nothing new is on: "Smallest files" changes a library only
when you pick it, read its plan and apply it.

**Pages**

- **Explain says if a release would replace your file.** The library that holds the title answers first, by quality
  and score: is it an upgrade, and if not, why. Season packs say for how many episodes.
  When points for the release's size could change the answer, it says that instead. It only reads.
- **Trends draws your x265 share over time.** Each library has a line for it, and the large chart opens on it. The numbers
  come from the nightly audits you already have.

**Fixes**

- **Queue cleaning follows a library's own order of ranks.** With places or scores of your own, it could call a download worse
  than your file, and remove it, though your order puts it higher. It now removes fewer, never more.

**Ranks and scores**

- **The config check notes an order of ranks that makes no sense**, such as small bonuses that lift a release over a better
  rank, or upgrades that never stop. It names both releases and their scores. A note blocks nothing.
- **Score fixes: run the plan once and press Apply.** Some files can score differently afterwards; the plan says which.
- **More German and other dubs are refused:** names such as `German.LPCM`, `German.FLAC`, `German.7.1` or `German.UNCUT`
  passed before. Slovak, Bulgarian, Catalan and Brazilian dubs too.
- **An episode whose name ends in "Ad" is no longer blocked** as audio description. `AD` in capitals before the resolution
  still is.
- **A Usenet re-post keeps its rank.** A name such as `x265-HONE-xpost` scored like an unknown group for 25 encoders.
- **A UTR re-post that names its encoder keeps that encoder's rank** for more encoders, such as `(… Ghost) [UTR]`,
  `(… Prof) [UTR]` and `(… SEV) [UTR]`.
- **AV1 and H.266 releases from x264 groups are a last resort now,** as the docs say. They had the group's x264 rank, and
  `x266` in a name wasn't known at all.
- **More HDR and AI upscale names are refused in 1080p libraries:** `DVHDR10`, `DVP5`, `DoVi5`, `HDRVivid`, `AIUP` and
  `AIUPS`.
- **Seven encoder names count only at the end of a release name** (SEV, SAMPA, Ainz, LSt, YELLO, Ralphy, Goki), so an episode
  title with such a word no longer gets a high rank. A QxR release by one of them gets QxR's rank.
- **Two season packs no longer replace each other in turn.** In Sonarr, a Blu-ray x264 pack from a group on no list got points
  its episodes lost after import. Now only listed groups' packs get them. Three formats change in each Managed Sonarr: run
  plan, then Apply. No file scores differently.
- **A new "Smallest files" order for libraries where space matters more than picture quality.** Pick it on Settings →
  Libraries → Files, or in Setup. It is only staged: the plan lists each file it would replace, and Apply asks first. Nobody
  gets it without picking it.
- **In "Smallest files", only four groups known for small x265 files get extra points:** PSA, RARBG, iVy and Pahe. Weak x264
  groups such as YTS don't replace good files. Pahe comes from the plan and wasn't measured on real files.
- **Setup's "Smallest good files" is now called "Best encoders, still small".** What it does hasn't changed.
- **Before you go back to 1.2.4 or older,** set such a library back to "Best encoders, still small". An older version
  doesn't know this order, refuses the settings file and opens in safe mode.
- **An id tag after the group no longer hides it.** A file named like `x265-SEV [tmdbid-1234]` or `{imdb-tt0123456}` keeps
  the rank of an encoder whose name counts only at the end. Before, it scored like an unknown group.
- **The next Apply adds one custom format.** "x265 Bluray source" got a second one, "x265 Bluray source (name at the end)".
  A release has one of them at most, for the same score as before.

## Version 1.2.4 (2026-12-27)

People at home can look at the pages without a password, if you turn that on: not with the port forwarded to the internet, a
proxy or a tunnel in front. Every search now says how it ended. There is nothing to do after the update: one plan runs by
itself, and it only reads. The scoring data didn't change; if that plan finds changes, read it, then Apply.

- **Home can look without a password.** New on Settings → Login, off: people at home see every page but Settings, and changes
  need your password. **Never turn it on with the port forwarded to the internet, or a proxy or tunnel in front.** It does
  nothing on Docker Desktop, OrbStack or rootless Docker.
- **Who requested a title shows only to your login.** A viewer, a page without a password and the logs no longer show
  those names.
- **A visitor who hangs up halfway no longer fills the container log.** Each one wrote a long error, on the page and the
  Cloudflare cache. Now it writes nothing. A real failure is one line, without the error's text, which could hold a site's key.
  The cache no longer names its Python version.
- **An address with a key, a space or an impossible port in it is no longer saved.** A key typed as `?apikey=…` stood in
  plain text in the settings file, and in a link to the app. If you ever did that, take it out of the address in Settings and
  get a new key.

**Upgrade search**

- **Each search says how it ended.** A title's page, Why not and Upgrade search's last searches now read "better copy,
  6.1 GB became 2.4 GB", "nothing grabbed" or "grabbed, but the download failed". Before, most said only that Radarr or Sonarr was asked.
- **The numbers under What the searches brought open their searches.** On Upgrades, "never came in" lists the titles, their
  releases, and whether a later search solved it.

## Version 1.2.3 (2026-12-27)

Fixes of older faults, clearer undo and updates, a quieter first day, and an upgrade search that waits less. Queue cleaning
no longer takes an internet outage for stalled downloads, and Empty expired… never deletes what may be the last copy. After
the update one plan runs by itself: it only reads. The scoring data didn't change; if that plan finds changes, read it, then
Apply. The reports run again by themselves, and only read.

**Upgrade search**

- **Small searches no longer wait behind big ones.** While a season that costs many searches waits for room in your
  limits, smaller searches use the room it can't. Your limits are the same. With a tight daily limit, a big one can
  come some hours later than before.
- **A title that can't be searched today no longer holds up the others**, such as one whose daily share is used up or
  whose download queue can't be read.

**Setup and the first day**

- **Before your first Apply, To fix no longer asks you to rank groups that are ranked already.** Files that only wait for
  that Apply are a note, "These wait for your first Apply", and aren't counted. Every real problem shows as before.
- **The first plan is shorter.** New formats are one closed line, "Adds 69 formats", so what changes in your own profiles
  stands on top. Score settings have plain names, and the confirm says the plan sets up a library, not that it matches your
  saved config.
- **To fix no longer puts Optimizearr's own choices down to you.** The example blocks that Setup wrote are no row, and a guide
  that differs says "Optimizearr ranks it" until you move that group yourself.
- **Status is quieter on the first day.** The checks that run by themselves are one closed line, and reading the plan is named
  once.
- **Fixed: on a desktop, two columns of "What Apply changes" ran into each other** when a plan turned Upgrades Allowed on.
- **The first of the two Applies says what it is:** part 1 of 2, one format that scores nothing. The real plan comes next, and
  you read it before part 2. The columns about upgrades and space wait until then.
- **No advice about a rank you never moved.** When a library's first Apply ranks files lower, the page now says how to keep one:
  Stage: Keep this copy.

**Fixes**

- **Healthy x265 files are no longer called mis-scored** in libraries without Optimizearr's x265 ranks: Language guards
  only, Managed (anime) and Managed (4K), and for groups that a library's own ranks don't name. The missing and cutoff
  searches skipped every series that held one.
- **An app that was away for a moment no longer stops the upgrade search for a day.** The config check runs again after 10
  minutes, then less often, and once more when the Apps check finds the app back. An app that stopped answering in the
  middle of the check was called a bug in Optimizearr.
- **A config check that found no plain title to test with says so** on Status, with what to do. Before, it blamed an edit
  in Radarr or Sonarr that nobody made.
- **Queue cleaning no longer removes healthy downloads after an internet outage.** With removing on, six hours without
  internet or VPN, or with qBittorrent's session paused, counted as stalled. Now that time doesn't count, and nothing is
  removed while it isn't clear whether the line is up.
- **Empty expired… never deletes what may be the last copy.** It now checks that the copy your library kept is still on
  the disk, and leaves the file when it is gone or not known. That includes orphans, a removed torrent's files and files
  moved by an older version: delete those by hand.
- **While a library is down, other warnings keep their own row.** A disk running out or queue cleaning's own stop was folded
  under "isn't answering" when it named that library.
- **Once the app is back, its row says so.** Checks and jobs that failed meanwhile read "failed while radarr was down" and say
  whether they run again by themselves. Check apps again no longer promises to run them.

**Undo and updates**

- **Undoing an older Apply says what else goes back.** The backup is the library as it was then, so later Applies in the same
  library are taken back too. The list, the page to pick a library and the confirm now name them, with their dates.
- **A restore says what it leaves.** Titles that an Apply unmonitored (Leaving Soon) stay unmonitored. The dry run and the
  result now say how many, and where to turn monitoring on again.
- **Restore stops at the first library that isn't right**, as Apply does. It names the libraries done, the one that isn't
  right and those not touched, and says how to go on. Before, it went on writing to the next library.
- **An Apply that a restart cut off says how far it got**: the libraries done, the one it was part way through and those not
  touched. When its log doesn't tell, it says that instead of guessing.
- **After an update, one plan runs by itself.** It only reads. When the update changes nothing for your libraries, the "1 step
  to do" goes away; else it says how many changes to read before you Apply. The upgrade search waits for it, an hour at most.

## Version 1.2.2 (2026-12-27)

One new job, off: when failing indexers hold up the upgrade search, it can ask Radarr or Sonarr to test them again. There is
nothing to do after the update. The scoring data didn't change, so there is nothing to Apply: if the page shows "1 step to
do", run plan, and it finds no changes.

- **The upgrade search can get going again by itself.** A new job, off: when failing indexers hold up a library's
  search, it asks Radarr or Sonarr to test them again, at most once an hour. It needs Prowlarr. Turn it on in
  Settings → Schedule; it only reports until you tick its box.
- **The Activity log says that an indexer test needs no undo,** also for the tests your own Retest buttons send: it changed
  no file and no setting.

## Version 1.2.1 (2026-12-27)

This release fixes older faults: a delete, a queue removal or an import could take the last good file in rare setups, and a
key or password could show in an error's text. When Optimizearr can't be sure, the file stays, so Storage may list fewer
copies and more torrents may stay in their client; the pages say why. The scoring data didn't change, so there is nothing to
Apply: if the page shows "1 step to do", run plan. The reports run again by themselves, and only read.

- **A key or password no longer shows in an error's text.** In every version before this one, a key variable ending in a
  line break, or a login typed into an app's address, could stand readable in logs, on pages and in the support bundle.
- **An app's error text shows no tracker or indexer key.** A tracker's passkey could show in a refused Grab or indexer test.
  An address in such a text is now cut down to its host.
- **Shared a support bundle or logs from an earlier version?** Search them for `Invalid header value` and
  `nonnumeric port`. If a key or password stands there, replace it in that app, and delete what you posted.
- **An address with a login in it is refused** with a plain message, and the service log names the setting. It never
  worked. Take the login out of the address in the config, or open its card in Settings and save it.

**Queue**

- **Force import… no longer puts a broken download over a good file.** Radarr and Sonarr call a broken file a "sample" and delete
  your current file before they import. A "sample" is now refused when the library has a file already.
- **Import… and Force import… name the file they replace,** and say if it goes to the Recycle Bin or is gone for good. If
  anything changed since you looked, nothing is imported.
- **Two files for the same film or episode in one download are no longer imported together.** The second would delete the
  first.
- **Remove… and queue cleaning never delete files in a Usenet folder,** also when a torrent client saved them there. The
  download only leaves the queue.
- **A Usenet Folders setting that covers your torrents too** keeps them all in their client when no Usenet folder is found
  beside them, or when SABnzbd and NZBGet share such a folder. The page says how to set it right.
- **Files another client may seed stay.** If Radarr, Sonarr, Lidarr or Readarr lists a torrent client that isn't set up
  here, torrents stay in their client. Set it up under Integrations, or delete it in the app if you no longer use it.
- **One qBittorrent under two addresses counts as two.** If Radarr, Sonarr and Optimizearr reach it at different addresses,
  torrents now stay in it. Use the same address in all of them; the Queue page names both.
- **A torrent saved in a library folder stays,** so a title's own file never goes with it. If a root folder
  is the whole share, that keeps every torrent: the Queue page says how to correct it.
- **Two torrent clients that reach one folder under different paths** are seen as sharing its files, so they stay.
- **A queue that can't be read whole removes nothing.** An empty answer from Radarr or Sonarr, or a queue of over 1,000
  downloads that moved while it was read, counted as "nothing else needs it". Now the files stay and the page says why.
- **An app that just started isn't believed yet.** For its first 5 minutes, and while it can't reach a download client, its
  queue may look empty. Until then nothing is deleted from a torrent client, and the page names the app and the cause.
- **An app that answers with nothing stops the check that asked.** The upgrade search, queue cleaning, Remove with files
  and the quarantine took an empty answer about health, running tasks, free space or the library as "all is well".
- **A long queue gets more time to answer,** up to 2 minutes.

**Storage**

- **A file that is gone from the disk no longer counts as the other copy.** An app can still list it, so the advice could
  be to delete the only one left. This also holds for 4K copies nobody played. Where no storage folder is set, the page
  says it couldn't look.
- **Copies of a series are compared within the season each app gives them**, so two different episodes with the same
  number in their names are no longer a pair.
- **Two files that four libraries share in pairs** are no longer called one file.
- **A file that may hold one more episode is no longer called kept twice.** "S01E01 und 02" or "S01E01 Pilot + 02 Two" was
  read as episode 1 alone, so the advice could be to delete the only copy of episode 2. Such a file now counts only
  beside a copy with the same title.

**Upgrades and the upgrade search**

- **A warning about an episode stays when a file may still hold it** ("S01E01 und 02" may hold episode 2).

**Buttons and confirms**

- **Delete this copy… needs proof of a second, whole file.** With storage folders set, it is refused when the other copy is
  empty, cut short or can't be read, or when it may be this same file. The page says why.
- **Set the storage folders of both libraries, or of none.** With only one set, Delete this copy… and Replace file… are
  refused for a title both have, also for an HD and a 4K library. The page names the folder to set: Settings → General →
  Folders. With none set, Delete this copy… only warns.
- **Storage, Copies and To fix no longer call such a file a second copy.** Copies says in one line how many files it left
  out, and why.
- **Replace file… and Delete this copy… refuse a file in a Usenet folder**, also when a library's own folder lies in one.
- **Replace file… is refused when the file may be another library's too**: at another path, or still listed there under
  an old name. Press Refresh & Scan on the title in that library, then try again.
- **Leaving Soon keeps a title when another library may use the same folder** at another path, or still lists its file
  there under an old name.
- **When another library's app gives an empty or odd answer, nothing is deleted.** It counted as "no files" before.
- **The Leaving Soon job stops on such an answer.** It took every title out of the collection, and the next run put them
  back with a new deadline and new alerts. It could also add titles in a Keep profile.
- **Delete this copy… says when it can't look for the other copy on the disk**, because no storage folder is set for it.
  Open the title there first, or set the folders. On To fix, a movie with one shared file and a separate copy now says
  that only the separate one can be deleted.

**To fix and Activity log**

- **Every group of rows on To fix says its own warning.** Advice such as "Compare it in your player" before a delete was left
  out of a group when the group above it had said it already.

## Version 1.2.0 (2026-12-25)

This release answers three questions: where did the space go, what isn't in my language, and what happened last night. Free
up space is new on Storage, and the Not in your language page is new. Setup now shows your library as you go. Search by
your own scores is there for libraries that keep their own formats. No new feature searches, or writes to your apps, until
you turn it on. A search of two episodes now counts as two, so your hourly and daily limits are used up sooner.

**Notifications**

- **An alert's link opens the page it is about.** It used to open the start page. A failed job opens its log, a queue
  alert opens Queue. This needs the page's address on Settings → Notifications. Links never hold a title or a library's
  name, and household messages keep their link.

**Storage and quarantine**

- **Older file lists, for when a disk dies.** The weekly storage check keeps its file lists of the last 8 weeks as dated
  copies. When a library has lost 20 files or more, the copy from before is kept for good. Storage lists them with a
  download for the owner's login.
- **Free up space.** A new tab on Storage. Type how much space you need, and it adds up what could come back, surest
  first. Each file counts once. The page deletes nothing: it links to where each button is.
- It counts Recycle Bins, second copies, finished torrents, Leaving Soon titles past their date, 4K copies nobody played
  whose HD copy stays, and x264 files the upgrade search could replace.
- **One bar per library.** Space hogs starts with the space each library takes, split into x265, x264 and other codecs.
  Each number opens exactly those files. What upgrades saved is on Upgrades only.
- **Fewer watched titles are called unwatched.** With Plex, Jellyfin or Emby connected, Storage ideas match plays by the
  title's own item, and leave out a title whose plays aren't known. With Tautulli alone they still go by name, and each
  idea now says so.
- An own rule with `plays_max` no longer takes plays that couldn't be read for no plays.
- **No Unmonitor where To fix says "Don't delete a whole copy".** The button stood on every copy of such a series, though
  each library may have episodes the others lack. Rows that name a copy to keep are as before.

**Library**

- **Not in your language.** Choose one language for a library on Settings → Libraries, and this new page lists the titles
  with no audio in it, newest first, with how many files have it, lack it or can't be told. A list only: it searches for
  nothing.

**Activity**

- **Last night in four lines.** Above the list, Activity → Last night says how many files came in, what the search looked
  for and grabbed, which jobs failed or need a setting, and what was pressed or applied. Each blue number shows just its
  lines.

**Leaving Soon**

- **See who would enter before you turn Leaving Soon on.** While it is off, `leaving-soon` lists the titles your rules
  would pick, and why, and the page shows that list as a preview. It only reads: nothing goes into a collection.

**Upgrades and the upgrade search**

- **Search by your own scores.** For libraries that keep their own custom formats, Upgrade search now counts the files
  that score under a few numbers. Set a number and searches a day on Settings → Schedule to have them searched. Off
  until you do.
- **Two episodes count as two searches.** Sonarr searches each episode on its own, so the hourly and daily limits now
  count them that way. A search that goes by episode uses up the limit sooner than before.
- **A season that costs several searches gets its turn.** It goes first in the next batch, and after an hour the others
  wait until the limits have room for it. One that costs more than a whole limit is named on Upgrade search with why.
- The page no longer keeps saying "limit reached" while the search is searching again, and the false "sweep waiting" alert
  after 12 hours is gone.

**Queue**

- A damaged library name or reason in the saved queue report no longer keeps the Queue page from opening.

**Setup**

- **Setup starts with your library.** With a login, the setup wizard skips the empty first step; on Unraid it opens on
  "What you want" when every library it found answers. Each library shows its titles, files and size, and Radarr its
  x265 share.
- **See what Managed means before you save.** Review counts your files by rank, and the ones that would score too low
  because of their name. It only reads, and you can save without waiting for it.
- **"Use the suggestions and go on" is one press.** It sets the suggested types and opens the next step.
- **A Read only setup ends with facts.** After Save the wizard shows each library's files, size and x265 share.

## Version 1.1.10 (2026-12-25)

Optimizearr now keeps apart which custom formats are yours and which are its own. In a Managed library the next plan has
something to Apply: three of our formats get a new name, and formats of yours that do the same job as ours go to 0
instead of being taken over. Read "Whose formats these are" on Changes before the first Apply. In Storage and To fix,
"kept twice" now counts only episodes that a file's name clearly says, so some duplicates leave the list. The reports
from before the update run again by themselves.

- **Dark mode's field edges and the Ladder's "your files only" label are easier to see.** With larger browser text on a
  phone, Ladder names and the bottom menu's words are no longer cut, and Activity log no longer scrolls sideways.
- **The search box finds what you need, not only page names.** "Stop everything" leads to Report only, "why not" to the upgrade search's answer, and "last night", "free space" or "changelog" to their pages.
- **On a phone, More starts with "Find a page or title".** Help moved into that menu too, so the box in the header is wider.
- **The compact x265 ranks can go to the top of a library's Ladder.** Placing one higher was refused with a sentence
  about an unknown group's x264 release. Nothing changes in a library that didn't place one.
- **The Ladder keeps your place and your typed scores after a move.** Moving a rank loads the page again: scores you typed
  in other rows, ticks and open rows now stay, and the button you pressed stays in sight on a phone.
- **Storage and To fix read every multi-episode file name.** A file named like S01E01-03 counted as episode 1 only, so
  To fix could advise deleting the one copy that held the other episodes. No button here did that delete.
- **Only a clear episode counts as kept twice.** Names like 1x05 were compared by season, so 1x05 and 1x01 looked like
  copies. They are read now. A name with no clear episode is never called a duplicate, so some real ones go unnamed.
- **A series in three libraries: no wrong "Keep one copy".** To fix said it when no single copy had every episode. It now
  names the copy that has them all, or says not to delete a whole copy. Storage's Copies page checks the same.
- **Messages name the right thing.** A stalled torrent names the client it is in, a Sonarr grab loop its episode, Apply's confirm a changed delay profile, and a Restore only the titles that are not back in their profile.
- **The plan's check of your files counts right with more than 1,000 format ids.** The planned copy could give a new
  custom format the id of one you already have, so files were judged by the wrong scores. Nothing wrong was written.
- **A title's page says how a file arrived.** Under Grabbed: from the RSS feed, by a search or picked by hand, and at which indexer.
- **"Why no upgrade?" answers sooner.** It asks Radarr or Sonarr for the one title, not for the whole library.
- **A title held back by the upgrade search no longer says "Nothing to do."** It links to the page that says why the search is held and what starts it again.
- **Before Apply you read that Radarr and Sonarr upgrade files by themselves.** It stands beside the count of files a plan opens to better releases: turning the upgrade search off here doesn't stop them.
- **Mis-scored files no longer says every file scores right when no library was checked.** With every library Read only nothing is scored, and the page now says so.
- **A plan's warnings are whole sentences again.** They were cut into bullets at their commas.
- **Leaving Soon no longer marks its rules as done without a media server.** Remove buttons in Settings also name what they remove, for a screen reader.
- **To fix has no Unmonitor button for the series copy it says to keep.** And Copies side by side no longer says to delete
  the smaller copy when a series is in the list: it gives the size of the files held twice.

**Buttons and confirms**

- **Turn it on in Prowlarr** (Apps). On indexers from Prowlarr, Reject Blocklisted Torrent Hashes went off again at
  Prowlarr's next sync. The new button turns on Prowlarr's own switch for that library, so it lasts. It asks first and has
  an Undo.

**Whose formats these are**

- **Changes says whose formats these are.** It counts Optimizearr's and yours, and names each of yours the plan sets to 0. When nothing shows whose a format is, that library waits for your answer: "These are Optimizearr's", or rename yours.
- **Managed no longer takes over your formats.** It renamed, rewrote or deleted TRaSH's or your own when they did the same job as one of ours. Now yours stay and are set to 0, so points don't count twice. "Keep it scored as it is" keeps one.
- **Turn off another tool's scores in Managed profiles.** Recyclarr and others put back at each sync what the plan set to 0. Their formats may stay. Turn off Recyclarr's `reset_unmatched_scores` there too.
- **Three formats have a new name.** Ours are now "LQ groups (block)", "LQ titles (block)" and "Repack or proper", so TRaSH's LQ and Repack/Proper stay yours. Scores are the same.
- **LQ and Repack/Proper from an earlier version: say whose they are.** When nothing proves it, Changes asks once, with "These are Optimizearr's". Then they are renamed. Without an answer they stay at 0 beside the new ones.
- **Leaving Managed takes our scores back.** They stayed in your profiles. Now the plan sets ours to 0 and gives back the ones of yours it had set to 0. One you stopped yourself with "Stop scoring it" stays at 0.
- **The upgrade search no longer holds files because an Apply changed scores.** A file could look worse than when it was grabbed only because your old format went to 0.

## Version 1.1.9 (2026-12-24)

See what the upgrade search really brought, and one count of what a change does to your files, the same on every page.
Restore lists the values that go back and checks them after. Two things act differently after the update: if you turned
on removing slow downloads, their releases are now blocklisted and searched again; and some rows you hid in To fix show
once more. The scoring data didn't change, so there is nothing to Apply: if the page asks you to run plan after the
update, it finds no changes.

**Changes, Apply and Undo**

- **Restore… lists what goes back.** Its dry run and confirm page name every value, now → backup: scores, minimum
  scores, conditions, sizes, naming, delay and release profiles. Before, only the number of formats was shown.
- **Restore checks itself.** It reads the library back after its last write and says "restored and checked", or lists
  what isn't as in the backup and counts as failed.
- **Apply stops at the first library that fails its check.** The libraries after it get no changes, and the result says
  which are done, which failed and which were not touched.
- **The plan names the release groups.** A format's update says which groups are added and removed, instead of only
  "update its conditions".
- **A restart during Apply is no longer silent.** An Apply, restore or rename that a restart cut off or never started
  shows as a result with what to do next, on To fix and as a push. It is never started again by itself.
- **Undo after a half-finished run names the right backup.** When the run before didn't finish on a library, its older
  backup is shown too, with its own Restore…
- **Compare shows delay and release profiles** when both backups hold them.
- **After an Apply that didn't finish, Changes asks for a new plan.** It still called the old plan ready, and Apply then
  refused it.

**Alerts**

- **Disk alert: two big writes count as use.** On a disk whose total size normally stays the same they could look like
  two removed disks, so the alert came late or never. The price: if you really remove two disks within 30 days, you may
  get a false alert, which nearly always ends by itself.
- **"Disk nearly full" can be muted on its own** (Settings → Notifications). Its push now has that name instead of
  "Disk running out". A mute of "Disk running out" still covers both.
- **Fewer repeats of the disk alert.** A library that leaves the open alert and comes back within a week is not sent
  again, unless it has under 7 days left or is clearly worse than before. The first alert about a library never comes later.
- **Status, Trends and the weekly report say "nearly full"** also when more than two weeks are left, for as long as the
  alert does.
- **Two libraries on one disk now say the same time left** after a disk was removed, also when Radarr or Sonarr lists
  that disk's size for only one of them.

**Changes to apply**

- **The Ladder warns when a moved group's files fall under the line.** Moving a group to a lower rank could make many
  files upgrade targets with no warning. A **Careful:** line now names the move and counts the files.
- **Every page counts files the same way.** Changes, the Ladder, What if and the Estimate go by each file's whole score
  and the line where its own profile's upgrades stop.
- **Changes says what a plan does to your files.** For each library: how many can be replaced from then on, how many no
  longer, and how many score higher or lower.
- **What if starts from your staged changes.** It counts your own formats too, and says how many files cross their
  profile's line.

**Upgrades and the upgrade search**

- **What the searches brought.** Upgrades and Upgrade search now count how each search ended: a better copy, no better,
  never came in, or nothing grabbed. A rate shows only from 50 searches with a known result. Until then the page says it
  is too early, and how many there are.
- **The Estimate is checked against what happened.** Under each library: how often its searches brought a better copy,
  and the sizes before and after of the x264 files x265 replaced in 30 days, once there are 20.
- **When a title rests, by real results.** A download that fails or never comes counts as an empty search, so
  that title rests sooner. A search with no known result no longer counts: that title may be searched
  again sooner than before. A better copy that comes in ends the rest.
- **No page says more than the search knows.** A title page says nothing better came in, and from how many searches with
  a known result.
- **Upgrades says files where it counts files,** not titles.

**Queue cleaning**

- **A slow torrent that is removed is now blocklisted and searched again.** If you have **Remove: slow** and queue
  cleaning's removals on, this starts after you update. To turn it off: Settings → Rules → Queue cleaning rules →
  **Blocklisting slow torrents and searching again** → **Turn off…**.
- **Slow downloads have a limit.** After three slow downloads of the same movie or episode with no import, within 30 days
  or longer if your rules wait longer, the next is blocklisted but not searched again. A Usenet download is never
  blocklisted.
- **The Blocklist report also lists good releases blocked for being slow,** not only the stalled ones.
- **A download that belongs to no movie or series is left alone again.** A stalled or slow one could be removed with its
  files, if removals were on. Now it waits for you: **Import as…** or your own **Remove…**. Only a dangerous file in it
  is still removed.
- **The Blocklist report finds a release under its other name,** when the torrent client names it differently.

**To fix and Activity log**

- **Hide no longer hides later edits.** Hide on Edits in Radarr or Sonarr, mis-scored files, wrong release groups, unused tags, seasons and lists of torrents is for what the row lists now. It comes back when something new joins it.
- **An old Hide on those rows ends once.** It didn't record what it was for, so the row shows again after the update, one row a list and library, with no alert. Press Hide again if you still want it hidden.
- **Searched again and again follows what you did.** Titles that are unmonitored, gone or skipped by you leave the list, and a new quality profile starts the count again. If the app doesn't answer, its titles stay.
- **One short outage no longer sends an alert.** An hourly job that couldn't read a library is treated like one that got no answer: the alert comes an hour later, when it lasts. A write that failed is still said at once.
- **Last night names season searches.** They show the show's title and season, not "SeasonSearch".
- **Log links go to a run you can read.** When the log page no longer shows that run, the row says so and names the file.
- **List counts are the true count.** To fix, its chips and Upgrade search count every title, also when a list is cut, and a chip follows a Hide at once. Up to 2,000 mislabeled Remux files a library are listed, not 200.

## Version 1.1.8 (2026-12-24)

Truer numbers: space saved now stands beside what happened to your free space, and the Ladder and the Estimate count
the right files. Slow downloads can really be removed, but only if you turned that on; default settings remove nothing
new. A held season's missing episodes are searched too. The scoring data didn't change, so there is nothing to Apply:
if the page asks you to run plan after the update, it finds no changes.

**Ladder**

- **Every file is counted on its own row.** The LQ rows show their files, which "Other files" held before. A second
  profile that carries scores, and a Lossless one, now show on the Ladder too.
- **A zone counts each file by its own profile.** An Efficient copy stops at its own line and a Keep copy keeps every
  file, so "Replaced when better shows up" is no longer too high.
- **Careful and the arrows count only the files that cross the line.** Moving a rank under the line said every file on
  it is an upgrade target, those in a Keep or an Efficient copy too. Now it reads "After Apply 63 of its 79 files".
- **Careful names every profile a move touches.** It left out a copy, such as Lossless, that scores the rank as the
  library does, and so its files.
- **Kept says what it needs.** Nothing replaces a file over the line once it also has the quality its profile asks for.
  Before that, a better quality still can (1080p over 720p).
- **A cut count says so.** A library with more than 50,000 files reads "The first 50,000 of 103,011 files".
- **A staged group move marks every row it touches**, the x264 ranks and the LQ rows too. A move staged to go back says
  so and has no second Stage button.

**Changes to apply**

- **The plan says how many files Upgrades Allowed opens.** When it turns that on in a profile, an amber line on Changes,
  and one in the command's output, give the number of files better releases can then replace. There is nothing to tick.
- **It counts moved titles too:** the files of titles the same plan moves out of a profile with upgrades off.
- **The Estimate counts the files the upgrade search takes.** Each goes by its own profile's line. Files that aren't
  monitored are left out, and low-quality or unranked x265 files are counted.
- **The Estimate counts your own formats without a new plan.** After a change to the config it left out the points of
  the formats that are only in Radarr or Sonarr. Now it takes them from the last audit.

**Buttons and confirms**

- **"Refused" and "may have been done" now mean the same everywhere.** When an app, or a proxy in front of it, gives no
  clear answer to a change, the page and the Activity log say it may or may not have been done and where to look. It is
  never sent again by itself.
- **A login page is never counted as done.** When a proxy's login page answers instead of the app, the change is shown
  as failed, with what to check. This covers Plex, Jellyfin, Emby, Seerr, Bazarr, SABnzbd, cross-seed and qBittorrent.
- **Clear in Seerr looks twice.** Seerr answers "not found" for some deletes that failed. The request is now read again,
  and the page says whether it is still there.
- **A torrent whose removal got no clear answer is no longer counted as "not sent".** The page names it, says it may
  or may not have been removed and where to look, and says whether its files may be gone.
- **Restore says which profile changes are not certain.** Titles whose change got no clear answer are listed apart from
  those Radarr or Sonarr refused.

**Notifications**

- **A login page is a failed delivery.** Send test and the Delivery log say so, instead of "sent".

**Media servers**

- **Jellyfin and Emby: older files get their date back too.** When an upgrade's file was made days ago, the date fix
  skipped it and the title looked new. It now puts the recorded date back. Without a recorded date it leaves the title
  alone and says so.
- **Refresh in Emby works.** It refused every title before, because it asked Emby for the library in a way Emby
  doesn't answer.

**Download clients**

- **Transmission: your Ignored categories always match.** Radarr and Sonarr add their label in any place, and only the
  first one was read. Every label counts now, and tag cleaning never removes the apps' own label.
- **Transmission 4.0: names with characters like : or ? are found on disk.** Those files have another name there, so
  "Remove with files" could miss that another torrent uses them. The path now comes from the torrent's file list.
- **Transmission: a dropped torrent with two addresses for one tracker is found.** The unused second address made it
  look as if the tracker still worked, so the torrent was never offered for removal.
- **Mover pause leaves the client alone most of the day.** It asks the torrent client only near the mover's start and while it holds stopped torrents.
- **Transmission: a missing file list keeps the files.** If Transmission leaves out the file list of a torrent whose
  name may differ on disk, nothing is removed with its files.

**Queue cleaning**

- **Slow downloads can really be removed.** With Slow on, a limit set and removals on (Settings → Schedule), a download that stays too slow now goes, with its files in the torrent client. Small progress no longer starts its strikes again. If you had Slow on, look at Queue after updating.
- **A fast or nearly done download is left alone.** The speed is measured over an hour, once for a whole season pack. One good hour takes every slow strike back, and a download that is 95% done is never removed as slow.
- **Strikes stay when an app was down.** If Radarr or Sonarr can't be read, that library's strikes are kept for up to 7 days, so a stuck download can go sooner than before. Time nobody could look doesn't count, also when the torrent client or Optimizearr was off.
- **A torrent in error has its own row on Queue.** When the torrent client stopped it with an error, such as a full disk, Queue says so. It is never removed for it.
- **Queue and Strikes promise only what will happen.** They no longer give a removal time for a Read only library, for a torrent still waiting for its idle days, or when the safety stop would hold the run. Strikes says when a torrent stays in the client.
- **Queue says what the removals brought.** About queue cleaning counts the last week's removals, how many were searched again and how many got a new file. The words no longer promise a new search where none starts.
- **Episodes are counted once.** Six downloads of one episode read as 6 downloads, not 6 episodes. On Upgrades, a season's Now leaves out the episodes that have no file.

**Upgrade search**

- **Missing episodes of a held season get their turn.** A season the search's guards hold (hand-picked files, say) used
  to hide its missing episodes too. They are now searched by episode, two a day, under the same caps and skips. The held
  files are still left alone.
- **Each search's result is written down.** Nothing, coming, better, another file, lost or unknown, in
  `state/search-results.jsonl`. No page shows it yet. It costs one small read per search on Radarr/Sonarr and asks no
  indexer.

**Trends and reports**

- **Space saved says where the space went.** Status, Upgrades, Space hogs and the weekly report show the change in free
  space over the same days and what the Recycle Bins hold beside it, with why they differ. "Not known" when there is
  no reading.
- **A disk added, removed or wiped is no longer read as space won or used.** The count and the disk forecast start
  after it, and the page says so. The nightly audit now also keeps the disk's total size.
- **The weekly report tells upgrades from other replacements** in its line on space. It called all of it upgrades.
- **The disk forecast waits for a week of nightly audits.** It used to speak after three, and could halve in two nights.
  The "disk running out" alert doesn't wait: the pages then show the same early estimate and call it early.
- **The "disk running out" alert also comes for a disk that is nearly full** (under 50 GB, or 5% of a small disk),
  without any trend. A missing reading no longer ends it, and a library that joins an open alert is pushed at once.
- **The weekly report no longer ranks indexers that are turned off in Prowlarr.**
- **New numbers for dashboards:** `free_change_gb_30d` and `recycle_bins_gb` in `/api/summary`, and the same two in
  `/metrics`.

**Changes and the Ladder**

- **Taking back a move never leaves two ranks tied unseen.** A score you type for a moved rank stays one entry with the
  move: Unstage takes back all of it, and until you apply it, clearing the box puts the rank back at its place. If a
  change does leave two ranks on the same score, the page says so.
- **The staged list holds only real changes.** A place or a score a rank has already isn't staged, and a place in the
  list that ties with another rank says so.
- **What was applied leaves the list.** It stayed there when you staged something else while Apply ran, when the
  service stopped during the config check, or after the printed command.
- **Several presses at once each get their own check.** Two tabs, or a press beside a loading page, could fail or stage
  a score that breaks a scoring rule.
- **Use all recommendations stages all of them or none.** A Discard in another tab could leave half.
- **The Ladder fits a phone better.** The open staged list has the full width, the open library is in view in the strip,
  and the profiles' numbers stack instead of running off the side.
- **Keyboard use on the Ladder.** The staged bar no longer covers the row that has the focus, and after Unstage the
  focus stays in the list.
- **Each download's buttons name its episode.** A screen reader now says which one Remove or Import is for.
- **Space on Changes stays inside its card** in the library by library table.

**Leaving Soon**

- **One collection, also after a bad answer.** When making the collection got no clear answer, the same run no longer
  makes a second one for the next library.
- **A title added without a clear answer is still looked after.** If it stops matching the rules before the next run, it
  is taken out again.
- **Disk tiers read the right disk.** When Radarr or Sonarr left the library's disk out of its list, the container's own disk
  was read in its place, and a nearly full one could shorten the days. Now the normal rules apply then.
- **A pin to Home is not repeated blindly.** After no clear answer, the next run first looks where Plex has it pinned.

**For contributors**

- **A Managed library takes only listed writes.** A new write to Radarr or Sonarr needs a row in `MANAGED_WRITES`, and a
  new writer needs one in `tests/test_write_answers.py`; both fail closed.

## Version 1.1.7 (2026-12-24)

One fix: Apply no longer refuses its own plan when "Require x264 in the name" is on. If your Apply stopped with "are not
what plan makes now", update, run plan again and Apply.

**Changes to apply**

- **Apply takes the plan it just made** when "Require x264 in the name" is on and the last audit found x264 files with
  no x264 in their name. It stopped with "are not what plan makes now" every time, before writing anything.

## Version 1.1.6 (2026-12-24)

Fixes only: nothing here adds a new kind of write to your apps. Leaving Soon keeps a title when it can't tell whether it
was watched, an update no longer looks like a breakdown, and more foreign dubs are blocked. The scoring data changed, so
run plan and Apply after the update. Until you do, the upgrade search and queue removals wait.

**Leaving Soon**

- **Not known no longer counts as never played.** A season your media server doesn't list or numbers differently, a play
  history that is too short, and an unclear answer right before a delete all keep the title. The page says why,
  in plain words.
- **Plays by Tautulli's archived users and libraries count.**
- **A title watched long ago stays 30 days after a new season or a new file.**
- **A watchlist that suddenly reads empty still protects its titles for 30 days**, and smart Plex playlists protect
  theirs.
- **A run that was stopped no longer takes its own titles for yours.** Titles an older version marked that way stay as
  they are.
- **A play that is running, or was stopped halfway, keeps a title at the last check before a delete**, whoever is
  watching. That check reads the plays again and never uses saved ones.
- **A delete without a clear answer is looked up**, and only Radarr's or Sonarr's own answer counts as gone. The delete
  page names the monitored Radarr collections that can bring a movie back.
- **What can't be read keeps the title.** A playlist, collection or tag list that Jellyfin or Emby cuts short stops the
  run, and a tag without a name keeps its title. A series whose history can't be read stays; the run goes on.

**Login**

- **Searched first, Take a backup now and the deleted file check's Run now need a login**, as every other save does.
- **Many saves in a row no longer push out older config copies** or the last Apply's backup.
- **The page and the docs say when "No login on this network" isn't safe**: with Docker Desktop, OrbStack or rootless
  Docker, and behind a proxy or tunnel that hides the caller. Set a password there.
- **Correction to 1.1.5:** dashboards and `/metrics` are refused until you choose a login, and then need a token
  (yours or a viewer's), except with "No login on this network". A webhook through any proxy is refused.
- **Correction to the docs:** the page can read your keys. It never shows, logs or uses one itself.

**Alerts**

- **Discord takes our alerts again**: they now name Optimizearr as the sender. A message Cloudflare blocked is said as that,
  not as a wrong webhook, and a service it can't reach isn't called blocked.
- **A daily digest whose time falls in quiet hours is sent when they end.**
- **Low alerts make no sound on Discord, Telegram and Gotify too.**

**To fix**

- **An import clears only the rows about the episode it replaced**, not every row of the series. A row that knows only the
  season stays until its check has run, and most of these checks are queued by themselves.
- **Dubbed names the episodes** it is about, where the file names say them.
- **Remove with files counts what will really be deleted** in its title and on its button.
- **Replace file, Monitor, Unmonitor and Add to end their row** from whichever page you press them, and a solved row sends
  no alert.
- **Rows that say "Nothing to do" are no longer counted**, nor is a requested movie that isn't released yet.
- **A shortened "not counted" list says how many it shows of how many.**
- **An odd file name no longer stops a check or breaks a page.**

**Apps**

- **Undo all from this press covers the whole press**, also over 60 changes.
- **An indexer the app refuses to save is named with the app's reason**, and the others are still changed.
  A library done only in part is amber, not red.
- **When an app refuses the address Optimizearr uses, the page names the host** to add to its allowed hosts.

**Downloads**

- **Deluge: Remove with files deletes the files only when Deluge's own file lists prove no other torrent uses them.**
  Otherwise it keeps them and says so. A remove Deluge didn't confirm is never shown as done.

**Updates and restarts**

- **An update is said as an update.** When only the new version changed something, Status, To fix and the alert say so in
  amber, with the version and the first step. A change made by hand in an app stays red.
- **This update can still show a failed config check once**: 1.1.5 kept no record of what it last applied. Run plan, then
  Apply.
- **Check for edits no longer blames another tool** for an update's own changes. Edits it finds while an update waits for
  Apply are said in red.
- **Queue and Strikes say why removals are paused**, and promise no removal time while they are.
- **A stop is no longer lost or read as a failure**: not while the container starts, during a plan, or during the config
  check after Apply.
- **Turning the config check off no longer leaves the upgrade search paused.**

**Upgrade search**

- **Every search sent counts toward the caps**, also when the app's answer was lost.
- **It waits while an array disk is disabled**, where Optimizearr can read the disks.
- **An empty library no longer stops the search for the others.**
- **The "all indexers are down" guard works in every app language.**
- **The config check never picks a title with a word like Web or Remux in it** to test with.

**Scoring**

- **More foreign dubs are blocked**, also when a sound format follows the language. Smaller fixes: a title ending in "It"
  is not iTunes, AV1 gets no x264 Bluray bonus, and DTS-HD HRA counts as lossy.
- **Japanese, Korean or Chinese with English is dual audio, not a foreign dub**, also when each has its sound format
  (`Japanese.DDP5.1.English.DDP5.1`). The anime pack takes it now. Elsewhere it scores 3000 lower (4K: 2000), so only a
  well ranked group's copy can still be taken.

## Version 1.1.5 (2026-12-23)

The Ladder is redrawn as one plain list, with Ranks and Preferences folded in. A season is one row on Queue and
Upgrades, and a show's page maps every episode. A page with no login is now locked until you choose one: if yours has
neither a password nor `OPTIMIZEARR_TOKEN`, have the setup code from the container's log ready. One new low-quality group
changes scores, so plan and Apply after the update.

- **Running from a clone now needs Python 3.14.** An older Python is refused at the start, in one sentence. The
  container brings its own Python: update the image and there is nothing else to do.

**Changes to apply**

- **Files demoted names more files the upgrade search will leave alone**: those that end up more than 500 points under
  their score at the grab. RSS may still replace them, so the tick stays.
- **What if counts those files too**: how many of the files a move scores lower the upgrade search would leave alone.

**Ladder**

- **The Ladder is one plain list.** Each rank is one line: its place, its name, its files and its score. **Move** on a
  line opens everything you can do with that rank.
- **Ranks that share a level are one line**, and the ranks sit in zones: Kept, Replaced when better shows up, Only when
  nothing else is on offer, Never grabbed.
- **Move line** sets where upgrades stop by picking a rank. A rank's fold says before you press when a move puts it under
  that line.
- **Moving a release group and your own ranks have tabs of their own** at the top of the Ladder. Older links still go to
  the right place.
- **Staged changes stay at the bottom of the window.** A move in every library is one entry there, and its Unstage takes
  all of it back.
- **▲ and ▼ on a legacy label or your own rank now always pass one line**, and the other arrow goes back to the score it
  has today. There, nothing is left staged.
- **A staged "upgrade until" score now moves the line on the Ladder**, with today's line kept as a thin mark.
- **Ranks is part of the Ladder now.** Its sidebar link is gone. Every release group by rank, with the search, is on the
  Ladder's **Groups** tab; the legacy labels are on **Your ranks and formats**. Old links and bookmarks still land in the
  right place.
- **What if, Explain a release and the other guides are tabs of the Ladder.** TRaSH compare, Dictionarry and Templates sit
  together under **Other guides**.
- **Each rank's score per profile** is a table you open from **Profiles** under the Ladder.
- **Preferences is now Styles**: what Standard, Keep, Efficient, Lossless and your own styles do, with Titles by style as
  its second tab. Its copy of the ladder is gone; the Ladder has it.
- **A press on a rank comes back with that rank open**, and Unstage comes back to the tab it was pressed on, with the
  page's script off too.

**Login**

- **The page is locked until you choose a login.** With no password and no `OPTIMIZEARR_TOKEN`, it shows only how to set
  one, with the setup code from the container's log. If yours has neither, do this at your first visit after the update.
  Scheduled jobs keep running.
- **No login on this network** is a choice you can make there. Anyone at home can then read the page, stage changes and
  run the checks that only read. Changing an app or a setting still needs a password.
- **It never counts from outside.** A public or Tailscale address, or a request through a proxy or a tunnel, still needs
  a password. A webhook that comes through a proxy is refused too, even when the proxy's
  header is empty.
- **A page with a password or `OPTIMIZEARR_TOKEN` works exactly as before.**
- **The steps for a lost password** now end where the page does: locked, asking for the new setup code.

**Scores (data version 2026.12.23)**

- **Releases from the group jennaortega are blocked as low quality**, as TRaSH lists them. After the update, run plan
  and Apply. Files you have from it score lower too: the plan names any that count as `FILES DEMOTED`.

**Library and titles**

- **A show's page has a map of every episode.** One row a season and one square an episode: at its target, below it,
  x264, missing or not aired yet, with the season in words beside it. A season's name opens that season. It takes the
  place of the ring; a show with one season keeps the ring.
- **Upgrades shows a season as one row.** Three or more flagged episodes of one season share a row with one **Search
  season** button. Sonarr may answer that search with a whole season pack. Every episode keeps its own row and buttons
  in the fold under it.
- **On a narrow tablet a season's episodes fit their box**, so Search stays in sight. The air date shows from a wider
  window on.
- **A show's page says how many aired episodes are missing.** It said "Nothing to do" beside them.

**Queue**

- **A season's downloads are one row on Queue**, and one line under Recent strikes. Three or more in the same state
  share it, which says once when they would leave the queue and where the torrents stay. So does a title page's queue. **Remove…** stays on each download, in the fold under the row.

**For contributors**

- The Ladder's styles are in `ui/css/95-ladder.css` alone. What a row says is in its data attributes; the list is at the
  top of `service_parts/24_ladder_editor.py`.
- **Python 3.14 is the floor and the only version CI tests.** The image, ruff and `doctor` use it too.

## Version 1.1.4 (2026-12-23)

A release of fixes. Deleting a copy checks the other copy first, queue cleaning leaves partly imported season packs
alone, Import… never takes a show's own files, and Leaving Soon matches plays more surely. Checks now say when an app
didn't answer instead of calling all well, and every title gets its turn in the upgrade search. Nothing in an existing
config needs changing.

**Checks and reports**

- **A library that doesn't answer is named by the subtitle, request and Usenet checks.** Its subtitle rows stay from the
  last good check, no request is called missing because of it, and finished downloads aren't called "not imported".
- **A forced subtitle (signs only) no longer counts as a subtitle** where Bazarr, the app or the file check says it is one.
- **"Portuguese (Brazil)" and "Spanish (Latino)" work as wanted languages.** Settings refuses a name the check doesn't
  know.
- **A request in two libraries is judged by the one that has the file.**

**Buttons and confirms**

- **Replace file… says when nothing was searched** because blocklisting the old release failed after the delete.
- **"I want dubs or dual-audio" in setup says what it does:** dubs are allowed, not preferred, and a better-scored
  English copy can replace one.
- **A button that gets no answer after its first step says what went through.** **Replace file…** used to look as if
  nothing had happened when the file was already deleted and only the search timed out.
- **Keep it fixed carries on when an app doesn't answer**, and remembers what it changed before that.

**Leaving Soon**

- **A title someone stopped halfway in Jellyfin or Emby counts as played.** Leaving Soon took it for never played and
  could list it. It isn't counted as watched either, so an old unfinished play lists nothing.

**Media servers**

- **Refresh in Jellyfin works.** It always refused, saying the item was not in a library you listed.

**Queue and clients**

- **Import… never takes a show's own files.** On Sonarr 4 it listed the show's library files instead of the download,
  and Sonarr could then delete them. It now takes only the download's files, and only as the show Sonarr matched; for
  another show use Manual Import in Sonarr.
- **Done seeding follows qBittorrent 5.3's "all limits" choice.** When a torrent, its category or the app wants every
  share limit met, one limit is no longer enough to offer Remove. Limits set on a category count too.

**Import settings**

- **Decluttarr's jobs and its Keep tag are read as Decluttarr reads them.** `no` and `off` are off, a job missing from the
  file is listed as off, and its default protected tag, Keep, comes along when the file doesn't name one.
- **Two Recyclarr or Configarr instances never land on one library.** The one with the library's name is taken; else none
  is, and the page says so. Instances and apps that are off in the file are skipped.
- **Recyclarr's own sizes are laid over the TRaSH sizes of the type**, and a size that isn't a number is listed, never
  read as "no limit".
- **A Cleanuparr or Huntarr database in write-ahead mode can be imported**, with a warning to stop the app first.
- **A search rate over 5,000 a day is cut to 5,000**, so the upgrade search part can be staged.
- **A file with a block in the wrong shape is refused by that block's name.**

**Indexers and Apps**

- **Failed grabs show on Indexers,** beside each indexer's count of grabs.
- **RSS load per library says "RSS checks a day",** which is what it counts. One check can be several calls to an
  indexer.
- **Test all indexers names every one that failed.** With many indexers it named only the first few.
- **A stuck request names your media server.** It said Plex even with Jellyfin or Emby.
- **NZBGet's renaming and script steps count as post-processing,** not as downloads.

**Cloudflare cache**

- **A request that gave up waiting is in the log,** with a count of them in the cache's status.

**Profiles**

- **On Sonarr 5, Plan warns before it changes a release profile** that the profile keeps only one of its indexers.

**Deletes**

- **Delete this copy… checks the other copy first.** It reads the other libraries right before the delete and stops when
  none has a copy on the disk any more, when one lists the very same file, or when one can't be read. The confirm names only copies
  it just read.
- **Leaving Soon never deletes a folder another library uses.** It asks every other library first, and stops when one has
  files in that folder or can't be read.
- **A title counts as added when its files came**, not when Radarr or Sonarr first listed it: a movie that waited a year
  for its release is not old the day it downloads.
- **Watch history is matched by the Plex item too**, so a show Plex names differently isn't called never played. While Tautulli's
  history is younger than a rule, nothing is called never played.
- **A longer grace period** also counts for titles already in Leaving Soon.
- **A season delete that stops halfway** stays in the list, so it can be tried again.
- **Clear in Seerr leaves the other library's request alone** while that library still has the title, such as the 4K copy.

**Storage**

- **One file in two libraries is no longer called a duplicate.** Storage and To fix say it is one file, with no Delete
  button.
- **A Read only library that is down** no longer makes its files look untracked: the check says it wasn't read.
- **Integrity scan: a run that can't read everything loses nothing.** A library that is down or not mounted keeps its
  results, and its bad files stay on To fix with the date they were found.
- **A replaced episode** is only called ok when that same episode was checked.
- **Quarantine leaves the kept copy's subtitles** where they are.
- **"Why isn't this hardlinked?"** finds the import of a file that was renamed since.
- **Watch history ideas** read all of Tautulli's history, and don't suggest Efficient where it would replace nothing.
- **The 4K / 1080p comparison** also finds 4K libraries by their name or pack.

**Undo**

- **A journal cut off in its last line can still be undone.** The undo says it left the line out, and names a change that
  may have been applied.

**Login and page**

- **A link on another web site opens the page when you are logged in.** It showed the login before.
- **A damaged or unreadable `secrets.json` is said on the login page.** The right password was called wrong.
- **Grab shows the Working… page** when Radarr or Sonarr is slow to answer.
- **A slow webhook call no longer writes its secret into `service.log`.** If you use webhooks, look for
  `slow page: POST /api/webhooks/` there; if you find one, make a new address on Settings.
- **The health check works with `service.bind` set to one address**, and in a read-only container with no `/tmp`.

**Jobs and alerts**

- **An hourly job that got no answer once is no longer an alert.** It is said when the next run fails too. The Plex date
  fix also waits for a restarting Plex.
- **A library the edit check couldn't reach is said as that**, not as an edit made by hand.
- **Downloads still in the queue are no grab loop.**
- **A restart no longer counts as a failed job.** A check that a stop cuts short runs again after the start; a job
  that changes things waits for its next time.
- **A job you turn off while it waits in the queue doesn't run any more.** Saving a setting also no longer pushes a
  job that is due to the next day.
- **A muted alert stays out of the daily digest too.**
- **A damaged state file is kept and reported.** It was dropped in silence. The upgrade search is then held until
  the next nightly config check passes.

**Saved history**

- **A row after a cut-off one can be read again.** A full disk could cut a journal row short and spoil the next.

**Beside Recyclarr, Configarr and Profilarr**

- **A Language guards only library no longer tells you to turn your format tool off.** Apps and Check for edits now say to
  keep it, and name the guard formats to add to it.
- **Using this repo's formats in Recyclarr is explained the way that works:** a local folder of formats, with the lines to
  paste, in the FAQ and at the top of each snippet.
- **The FAQ no longer says you can mix Recyclarr and Optimizearr in one app:** three formats share TRaSH's names. The
  Recyclarr and Configarr import warns about it too.
- **A change TRaSH made stays in TRaSH compare, with its date,** until the update that brings it.

**Settings**

- **A linked `instances.json` stays a link.** A save writes the file it points to, or is refused when that file isn't the
  app's own. Settings and Apply now write the file with the same layout.
- **A setting only the config file can hold no longer blocks its form.** A job every 336 hours, 80 titles a batch or a
  half-second timeout stays as it is when you save something else on the page.
- **Strikes set for each kind of problem** (Import writes them so) are shown on the Queue cleaning rules card and stay
  as they are. Before, every save of that card was refused.
- **A tracker name with a comma stays one name** in Keep these seeding, so its torrents keep seeding. If yours was
  split into two, tick it again. Names go one a line; a comma no longer separates them.
- **Not-in-Jellyfin and Not-in-Emby checks take a wait of 0 hours**, as Plex's does.

**Changing and applying**

- **All undos has its own tab** under Changes to apply, and the search box at the top finds it.

**Lists and charts**

- **Trends draws each audit at its date.** Days without an audit are a gap, not a straight line, and the readout leaves
  out a library with no audit that day.
- **Sorting a list that is only partly shown sorts all of it**, and rows with no number come last either way.
- **A series split between two libraries is not called kept twice.** Storage counts only the episodes both libraries
  have, and names the seasons only the smaller copy has before you delete it.
- **Leaving Soon's Rules per library** says what each rule really does, in the order it does it.
- **An episode's air date on a title page is your local day**, as on Wanted.
- **The "playing right now" warning** also finds a title whose name differs a little on the button.

**On a phone, by keyboard or with a screen reader**

- **Text follows your browser's text size.** At the normal size nothing looks different.
- **The Save row no longer hides the field you tab to**, and Latest imports' Explain is easier to tap.
- **Buttons and tick boxes that repeat on every row name their row** for a screen reader: the setup wizard's library
  choices, Settings → Libraries, Storage, Upgrades and Ranks.

**Live pages**

- **A page that is loading is left alone.** A live update no longer cancels a slow page or a download, throws away
  text you are typing, or reloads while the server restarts.
- **Holding Alt and an arrow on the Ladder moves a rank once**, and a rank picked up by its grip stays picked up.

**Docker and Unraid**

- **Files another owner left inside the state or pending folder** are repaired at every start, not only when the
  folder itself has the wrong owner.

**Changes to apply**

- **A raised "Upgrade until" score asks first.** Files that were done and can be replaced again now show under FILES
  DEMOTED with the red confirm, and the Ladder says it when you stage it. A library's first Apply only says how many.
- **An old Keep or Efficient entry never moves another title of the same name.** Its year and id must fit; the plan
  lists the ones that don't.
- **An Apply or Restore that is stopped part-way says so** and names the restore command. With Report only on, both
  refuse before they touch anything.
- **Sonarr 5: a release profile for any indexer is no longer saved.** Sonarr would store it as one that matches no
  indexer. Name an indexer, or set it in Sonarr.
- **A format your file names may use is kept** when "delete formats this tool didn't build" is on.
- **The config check no longer fails because of a series' name** such as a streaming service's.

**Queue cleaning**

- **A partly imported season pack is no longer removed.** If one episode was imported and another wasn't, the
  download waits for you instead of counting as "not an upgrade".
- **A season pack grabbed during its season is no longer called a fake** because its last episodes hadn't aired.
- **Season packs keep seeding to the indexer's season-pack goal** when Sonarr has one that is longer than the normal goal.
- **A season pack shows its real size** on Queue, not its size times the number of episodes.
- **A malware verdict goes when the pattern that made it does.** The download's files are read again.
- **Extra malware patterns no longer break the run**, and a damaged strikes file no longer stops every later one.
- **Remove the flagged downloads… works in quiet hours**, as the other buttons do.
- **Grab loops count failed grabs only.** One still downloading isn't counted, and a title whose failed grabs were all
  picked by hand no longer blames another tool.
- **Import… is gone where it could only fail:** on a download Radarr/Sonarr matched to no title. The row says where to
  import it by hand.

**Reports**

- **A library that doesn't answer keeps its last results.** An arr that restarts during the nightly checks no longer
  empties its half of a report. Its rows stay, with the time they are from, and the check runs once more ten minutes
  later. When no library answers, nothing changes.
- **Titles already reported don't alert again** when their library is back after an outage.
- **Space saved counts a file once.** A file with two episodes was counted once for each.
- **Removals you might regret compares the same episode.** A removed release was compared with whatever the series
  imported last.
- **Upgrades finds the release behind a replaced episode.** A long series hid it, so a real upgrade could read as
  "Replaced with worse".
- **Which lanes find upgrades counts searches that led to an import.** One season search that brought in twenty episodes
  made a poor lane look good.
- **Folders with a torrent's file in them are never listed as left behind.** This was wrong for qBittorrent's
  "Create subfolder".
- **Setup warns again about x264 files whose name doesn't say x264** before you turn on the rule that needs it.
- **eztv and TGx are no longer listed as new release groups.** They are the sites that posted the release.
- **A format whose pattern only Radarr and Sonarr can read is named as left out of the score**, instead of silently
  counting as no match.

**Other fixes**

- **Restore names the titles that didn't go back to their profile**, finishes the rest and says to run it again. It
  said "restored" before.
- **A finished Usenet download nobody imported shows its size.** When queue cleaning took it off the queue, To fix says
  so instead of sending you to import it by hand.
- **To fix says when your Bazarr names no library** and where to tick them. It said to add a Bazarr.

**Setup and Changes**

- **The setup wizard never puts old settings back.** When a library, profile, app address or report changed on Settings
  after you started it, or an update did, its old answers are dropped and it says so. Review and the confirm list each
  type, profile and tracker that would change.
- **Discard and Unstage wait for a running Apply.** They said "nothing reached Radarr/Sonarr" while the change was going
  live. A settings save waits too when Apply is about to write the same file.
- **Discard takes only what its confirm page listed.** If the list changed meanwhile, it is shown again first.
- **A staged change for a library you took out of the config** is named in words, with what to do, instead of an
  error page.
- **Hide on To fix keeps your place on every list**, and "See Config check" works on a filtered Tasks page.
- **A setup that only watches is finished.** With every library Read only, the config check says "not needed" instead of
  failing, and Setup no longer asks for a plan and an Apply. The upgrade search stays locked.
- **Remuxes that win over every score are said.** Radarr's stock HD-1080p profile allows remuxes above the 1080p group,
  so a remux beats any x265. The plan, the config check and Profiles now warn, and say how to turn it off.
- **Efficient says what it can't do.** It stops at Tier 7's score, so a better-ranked file stays, however big. The
  pages say so, and Storage ideas counts only the space an Efficient copy could really give back.
- **The Ladder's Place list offers only places it can take.** Tier 6, Tier 7 and the compact ranks listed places that
  were always refused.
- **A title no longer says "still looks" when the upgrade search is off,** stopped or held. The page says so instead,
  and Why no upgrade gives no place in line. A file at its profile's best rank says only bonus formats can replace it.
- **Find doesn't clear a title it hasn't seen.** One that isn't in the last library audit is named as such, not as
  needing nothing.
- **The Ladder of an anime or 4K library** shows that library's own scores. It showed another library's ladder without
  saying so. Preferences says it too.
- **The wizard warns earlier.** Step 3 names the libraries that already score formats of their own, before you pick
  Managed, and the last page says that the first plan is part 1 of 2.
- **Anime file names keep the audio languages and bit depth** in the example config, for new setups. A naming format you
  already have stays as it is.

**To fix, Trends and the weekly report**

- **New rows stay marked for two days, and the weekly report counts seven.** Each check compares with its own last run,
  so its first run, or its first after an update, no longer alerts every row.
- **A second finding on the same day is no longer lost.** It waits for the daily digest, with its count.
- **Hiding a health problem hides only that one.** A Hide made before this update has to be made again.
- **A library you removed no longer counts.** A library you added is no drop in x265, and a full disk no longer reads as
  fine.
- **The oldest backup from before an Apply is always kept.** It is the way back to how a library was.

**Torrent clients**

- **Mover pause minds qBittorrent's inactive seeding limit**, which goes on counting while a torrent is stopped. One close to
  it isn't stopped, and a held one is started early, so Radarr/Sonarr doesn't remove it as finished.
- **Mover pause and space pause no longer forget a torrent** that was being checked, had missing files or was in error when
  they looked. It stays on their list and is started later, with an alert if that takes too long.
- **A proxy's error (502, 503, 504) is not taken for qBittorrent's "no".** The torrent may have stopped, so it stays on the
  list and is started again.
- **Torrents with a failing tracker are found again on qBittorrent 5.1 and newer.** Tag dead and unlinked torrents lists
  them; it doesn't tag them.
- **Unregistered torrents are found past the first 200 idle ones.** Each run goes on where the last one stopped, and the ones
  you press a button for are always checked.
- **The wait before Remove unregistered starts over when the tracker works again** in between, and an unregistered torrent no
  longer counts as a working one when a tracker outage is judged.
- **Remove with files into the quarantine moves only the torrent's own files,** as the torrent client lists them, not
  whatever else is in the folder. If the list can't be read or doesn't match, the files stay.
- **An Undo that stops half way can go on.** One torrent the client doesn't take is named, the others are still undone, and Undo
  stays offered for the rest.

**Upgrade search**

- **Every title gets a turn.** In each kind of search, titles never searched go first, then the one searched longest
  ago. Before, the same few hundred came back after 30 days while others were never reached.
- **A file you just picked is safe.** The search reads a title's files again right before it searches and leaves it
  alone when they changed since its list was made.
- **Skip, Stop skipping and Let the upgrade search replace this… work while it runs.** It takes them in before its next
  search; you no longer have to stop it first.
- **Missing episodes are searched one by one** when the season also has files the search never replaces. A season search
  could have swapped them for a pack.
- **The hourly and daily limits count every search:** retries of a just-released title, and on Sonarr 4 each episode of
  an anime season. A season that needs more than is left no longer blocks the titles behind it.
- **A download that failed counts as nothing found,** so such a title rests instead of coming straight back.
- **Less load when nothing is left to search:** the next run starts after an hour, not 15 minutes. A slow interactive
  search is sent once, not again and again.

**For contributors**

- **A change brings its own changelog note** in `changes/`, and nobody edits `PARTS_SHA256` any more: a git checkout
  works it out. `tools/release.py` finishes both at a release, and CI refuses a new version without it.
- **AGENTS.md is shorter.** The guide for helping an owner is docs/assistant-guide.md, and docs/write-gates.md has an
  index, so an ordinary change needs only the sections it touches.

## Version 1.1.3 (2026-12-22)

Apply works while the upgrade search is on, To fix stops warning about things that are fine, and a first setup no
longer looks like it failed. Plan, Apply and queued jobs are quicker, and long series show every season's files.
Nothing in an existing config needs changing.

- **Apply… works while the upgrade search is on** (the owner's decision of 2026-12-22): Changes no longer says "ready" with
  no button. The confirm page says the search pauses first; Apply waits for it (at most 5 minutes, else nothing is
  applied and you are told), then runs with every check made again. The search starts again by itself after the config
  check passes. One you stopped yourself stays stopped, and one started from the command line still blocks Apply.
- Dev only (CI): the test suite runs in 4 shards per leg (3.9, 3.12, 3.12 with the state database on), balanced by
  tests/shard_times.json (`tools/test_shards.py`), so the wait is about a quarter of what it was. A final `test-all`
  job fails unless every module in tests/ ran in exactly one shard and every shard passed, and the image waits for
  it; a newer push to a pull request cancels its older run (never on main). The demo the tests build keeps each
  format match by its exact inputs (docs/screenshots/make.py), so a process builds it in a fraction of the time after
  the first, with the same scores; the tests check the same things.

**New setups**

- The first Apply says "Part 1 of 2 done" instead of failing, and the plan for part 2 runs by itself. You still press
  Apply.
- Staged changes plan and apply with keys saved on the page. Before, they stopped with "no key".
- Only Radarr or only Sonarr? Remove… now takes the other one out, and a missing key says which library it is for.
- The setup wizard reads each library's profiles on its own, so one missing key no longer hides the rest.
- Setup no longer reopens because a parity check or the mover is running.
- An Apply that worked is no longer called failed when only the config check after it couldn't reach an app.

**Scoring and profiles**

- A 4K quality profile in a Managed library is left alone unless you tick it: Managed's ranks are for 1080p and refuse
  HDR and Dolby Vision. The plan says why it was left out, and warns when you tick one. A 4K profile an earlier
  version already scored keeps its scores; the plan and the config check say how to take HDR again.
- Settings → Libraries, its confirm and the setup wizard say when a profile you didn't tick is still scored, and what
  Apply sets in it.
- A format of yours that cancels the x265 ranks (TRaSH's `x265 (HD)` at -10,000) is now recommended at 0. The plan
  marks it, and the config check passes with a warning while it stays.
- The plan and Changes name each of your formats a first Apply replaces, rewrites or deletes. "Delete formats this
  tool didn't build" now says it only covers formats the tool has no use for. When Apply is held for a scored delete,
  the page names both ways on.
- Ladder, Ranks, Preferences and Titles by style show a Managed (anime) or Managed (4K) library's formats and scores
  instead of asking you to make one Managed.
- Places on the Ladder are named by where the score lands, so "just above x264 Tier 3" no longer sits under it.
- A format of your own that you chose to keep is a quiet note, not a warning, on Profiles, doctor and the config check.
  One made for a few titles isn't added to your own formats' total. Before you stop scoring one, the page says how many
  files would start upgrading.
- Past the room for your own formats, Profiles has one line per format saying what to do; the sums are in the fold.
  Changes no longer calls your own formats safe while they pass a library's room.
- The Ladder's "score below it" and the Estimate count the points of formats that are only in Radarr or Sonarr.
- Files demoted: the page says which ones the upgrade search leaves alone, and that RSS may still replace them.
  A blocked format is named first.
- Changes shows the space the upgrade search may save and add, together. The note about a music or sports library
  stops after its first full Apply.

**Clearer pages**

- **Status has one green button**, for the next step. An update's new formats are part of that step, and lists made by
  the older version are one line, not a row each.
- **The green button follows the plan** on Changes and the Ladder: Run plan, then Review and Apply, then none right
  after an Apply.
- **A new install shows no failed jobs before setup is done**: jobs that need a key say "waits for setup". Next on the
  wizard's step 3 uses the preset that is ticked.
- To fix: a new group's suggested rank is a line under its name, and closed lists join up again. On a phone or tablet
  the bar shows only Select all until you tick a row.
- Upgrades and Status: a Bluray bonus is no longer shown as a file's rank.
- Preferences and the wizard say the top x265 ranks can still replace a lossless-audio file. They used to say none can.
- Upgrade search, Tasks and Last night: "467 searches, 152 upgrades imported after them" instead of "0 grabbed", which
  can't be known for a normal search.
- Storage says how much x264 the upgrade search covers, not that it will shrink all of it.
- Queue: the last cleaning says how many downloads it removed and how many wait.
- A Cloudflare cache that is down is said plainly, with the exact error folded under it.
- A long library name no longer runs over the next column in What Apply changes. Score override's help is two short
  sentences. Garbled sentences on Notifications and Setup are fixed. Storage's rows fit on fewer lines, and the
  selected tab in the light theme's phone menu is readable.

- **What to do starts with the action** on every To fix row, then the reason. It names only buttons and switches that
  exist for that library: a Read only library is no longer sent to a Keep switch it doesn't have.
- To fix names the lists to decide, each a link. Lists from before the update come last, closed. Media server out of
  step gives one scan instruction per library.
- Status' cards open where their number is. Tasks folds the out of date checks under their buttons; one or two are a
  plain line each, with **Run it now**.
- Status says how many changes a ready plan makes, in how many libraries.
- Tasks counts a check's findings only when no other page counts them; the others say "done" and link there. It says
  why To fix's number is lower than a report's. Run all's list says "findings" for a check that found something, not
  "failed".
- Tasks and Schedule agree on Repair imports while the upgrade search is on. The backup check names archived copies
  instead of checking them.
- The disk forecast starts again when free space jumps up (a disk added, a big clean-up) and says which pace it uses.
  The disk alert gives each library its own pace, and the weekly report uses Trends' pace for the backlog.
- **Queue**: "In qBittorrent only" says which torrents Optimizearr took off the queue, when and why they stayed. A
  download whose strikes keep starting again says so, and Settings has **Progress to reset strikes (%)**.
- Activity log: a queue cleaning removal names its title, reason and indexer; malware and fakes are shown open.
- Upgrade search: titles it won't search now are no longer counted as left, and a pause names the reason, not only the
  library. The list of held titles keeps the ones worth a look when it is cut, and its count covers all of them.
- **Files far smaller than usual** is the new name of "Encodes far smaller than their group's norm", and the storage
  section on To fix is **Duplicates, disk used twice and files in no app**.
- Apps shows what the check finds in a download client's own settings, with the steps, and counts it. Queue says when a
  low upload cap in qBittorrent may be why torrents stall; **It's on purpose** hides that.
- Apps: an indexer an app has lacked for a day or more says since when and where to look in Prowlarr. Warnings about the
  same missing tag are one row. When Prowlarr's sync turned a setting back off, the step in Prowlarr comes first.
  Recommendations say when a warning was last seen, and "seen now" only for the last day.
- TRaSH and Dictionarry rows say what the other guide thinks, one fact a line, and a staged one says it waits for Apply.
- Grab loops say how many days they count. Buttons are level with their row's name, no button's words run past its
  edge on a small window, and on a phone the Ladder's rank list stays inside its card.
- Last night keeps every failed run and how often each job ran, all day. The Weekly report's "since last week" matches
  last week's page.
- Queue: the filter narrows every list, and downloads the last check removed are counted apart.
- Every Settings card can be found from the search box at the top. Enter never opens a result for older text, and Find
  lists pages and settings before titles.
- Recommended setup: a row that starts unticked is no longer saved as declined, and a Declined list can offer one again.
- Leaving Soon says first what stops it from being turned on.
- Why no upgrade?: a title resting because it went back and forth says until when. One line per reason, and no place in
  line for a title just searched. Wanted's calendar says "have it" for an episode you have.
- On a phone: tables that hid their last column are cards, buttons start at the same edge, and a rank's groups use the
  card's full width. Library names stay on one line where they fit, and buttons keep their words on a tablet.

**Fewer false warnings**

- **After this update the read-only checks run once more by themselves**, so problems about files that are gone drop
  off. Until then those lists say they are from the older version and aren't counted. Another build of the same version
  does the same.
- Reject Blocklisted Torrent Hashes: Prowlarr sets it on every sync, so Apps now names Prowlarr's own switch
  (Settings → Apps → the app, Show Advanced). A fix that was set back says so, and offers no Undo.

- To fix: lists that are true but need nothing from you are labeled "Good to know, not counted". No number counts
  them, and their buttons stay.
- Replaced with worse: before a drop is believed, the replaced file is scored by the release it came from, looked up in
  Radarr's or Sonarr's history. A Tigole file renamed to `…-QxR.mkv` used to count as x265 QxR, so a real upgrade over
  it was listed as worse. When the history can't say, the row's scores fold does.
- Title pages use the same rule, say when a clearly better copy was there in the last 30 days, and ask for nothing about
  files that were replaced since the check or are filed as fine.
- Upgrade search: an episode imported together with others is no longer held because of another episode's score. The
  first search after the update reads the import history again once, which can take a minute or more.
- Files already marked for replacement aren't counted while the upgrade search is on. One that a guard holds says why,
  leads with **Allow an upgrade…** and is counted. After a press the rows say so at once.
- **Let the upgrade search replace…** now works on files that scored well when grabbed: the drop the low score itself
  makes no longer holds them. The confirm names files another guard still holds, and promises a replacement only for
  the others.
- A title grabbed again and again without an import says so on To fix, Upgrades and its own page, and Upgrades gives
  the same advice as To fix.
- Replaced with worse: no more rows for a low score given only during import, a settled title, the same release again
  or a tiny drop. A resting title with a clearly worse file now counts, and a newer search plan's lower score counts.
- Upgrades says "scored lower" and splits it into the ones still worse, gone and fine now.
- A file is called a second copy only when its own name proves it: same title and year, same cut, exactly the same
  episodes. Sequels, other cuts, parts and extras may be your only copy, and only real second copies count as space to
  free. **Quarantine** checks again right before the move that the kept file is there, and its confirm names it.
- A file no app has is listed once, not under two headings with opposite advice. **Add** shows only where no title has
  the folder. Storage ideas you hid stay hidden when season folders become one row.
- Files that look broken now lists empty files and files far too small for their run time. Short files are no longer
  passed over as clips because of a word in their title.
- Plex: two different films joined into one item are named as such, and nothing says to delete one. Rows link to the
  item in Plex and show Refresh only where it helps.
- Watched before, unwatched now leaves out titles still watched in another library. Requests: a show with every aired
  episode is a note. New seasons that won't be grabbed leaves out finished seasons.
- A language block that the file's audio contradicts says so, and what to set in Radarr or Sonarr.
- **Files far smaller than usual** compares like with like: a show with itself, cartoons with cartoons. Clips, specials,
  untouched WEB-DLs and Efficient titles no longer fill the list, and a file nothing would replace says why.
- TRaSH and Dictionarry: when the other guide agrees with you, the row is a note. A staged group isn't counted.
- 4K HDR no longer claims an HDR release exists. Plain SDR files are notes; Dolby Vision without HDR10 still counts.
- Keep isn't suggested where nothing would replace the copy, or against an Efficient choice.
- Delay profile advice is a fix only when a delay makes releases wait. A cutoff score out of reach is a note when no
  monitored title uses the profile.
- Suggested indexer priorities need at least 50 finished grabs and a clear difference.
- Removals you might regret gives an all-clear only for removals that have a later copy to compare.
- Rows about a title the app no longer has say they are out of date.
- Scored down by a file-only format: the advice fits the format.
- Apps: a Prowlarr update that is only available is a note, not "can't be installed".
- Replaced with worse: a title whose file is gone, or was scored too early, stops being listed as a problem after the
  next audit.
- Apps check alert: "fixed" is sent only when nothing is left, new problems are sent while an old one is open, and a
  library still down after a second look is named.
- Upgrades in 7 days counts every upgrade of the week.
- Storage: a check put off by a parity check keeps the last lists and says the folders were not checked.
- Subtitles: a subtitle file beside the video counts, with or without a Bazarr.
- Media server check: files that are still on disk but in no Radarr or Sonarr have their own list on Storage ideas.
  Only paths whose file is gone are called old names.
- Import check: no more false language warnings for commentary tracks, a release that names its language, a subtitle
  file beside the video, or a mistyped `cpe`. It reads which track plays first, or says it wasn't checked.
- Upgrade search: shows how many titles wait per kind and which are next. Searches already made are no longer called
  queued.

**Buttons and confirms**

- **A change staged before an update can be applied after it.** Apply said "a settings file changed after this plan was
  made" with no way on: the only difference was the version that wrote the file. When a settings file really did
  change, the page now says the plan is out of date, and Run plan again takes the change in.
- **Queue's buttons work for every download.** Remove…, Keep, Force import and Grab now refused any download whose id
  has 10 digits, about half of them.
- **Let the upgrade search replace…** says "Turn this on first", with a link to its switch, while that switch is off. It
  used to ask its question with no button to answer it. Long release names wrap, so the table fits.
- **On a phone, Cancel and the red button are never hidden** under the bottom menu, and neither is To fix's "Keep the
  first 20 ticked".
- The selection bar's words ("Per press, at most…", "Select all…") are level with its buttons.
- **The Ladder warns when a move drops another rank under the score where upgrades stop**, before and after you stage
  it, with the way to avoid it. After a stage or an Unstage the page plans what is left and shows the next step by itself.
- **Profiles refuses a cutoff the profile doesn't have** when you press Stage, lists the names, and keeps what you typed.
- **The browser's Back to a confirm** opens the page it came from, not "Not found".
- **To fix's bar says which ticked rows a button takes.** A button none of the ticked rows can use is off and says
  why. One that only some can use says "2 of the 5 ticked". With script off, the bar prints how many rows each button
  takes.
- **A refused bulk press names the rows and why.** This replaces "Nothing here this button can act on" and "tick at
  least one title first". The Fix the label… and Set to 1080p… confirms list the reasons too.
- **Files already marked for replacement say so** on Audio language, and say they are waiting for the upgrade search.
- **Queue's Remove… confirm says what will really happen.** A torrent that must stay (cross-seeded, or can't be
  checked) gets an amber confirm with the reason, and stays.
- **Remove… and queue cleaning can delete an unfinished single-file torrent** and its partial (.!qB) file, after the
  same checks as a finished one.
- **Leaving Soon rules for a library you no longer have** can be taken out on Settings.
- **The Undo of an Apps fix says what the undo does.**
- **A hidden or filtered row leaves the screen on phones and tablets.**
- A damaged report no longer takes To fix, Upgrades, Queue, Storage, Apps or a title's page down.

**Speed**

- **Plan and Apply are quicker on a big library**: the check for files a plan would demote prepares each library's
  formats once. In a test with 10,000 files a library it took about a quarter of the time, with the same lists.
- **The next queued job starts a second after the one before it**, not up to 20 seconds later, and a button starts its
  job at once. The config check after an Apply shows its own run time.
- **What if no longer slows the other pages**: it runs on its own, one at a time. If one is still running after 30
  seconds, the page says so and keeps what you typed.
- **A confirm that can be used only once**, pressed twice, opens the first press's result page instead of an error:
  Apply's, and Settings' for keys, webhooks and switches that need a second look. Nothing runs twice.
- **Storage's Space hogs** shows at most 500 rows a page with Per page on all. The page numbers go through the rest,
  and the CSV has every row.
- **A move on the Ladder is one staged change**: Unstage puts back every rank it shifted (it used to put back one of
  the two and leave a tie).
- **Every open tab follows what you stage or unstage.** An arrow pressed on an old Ladder page is refused with a
  request to reload, instead of moving the rank two places.
- With every staged change taken back, the menu and the Ladder no longer count the old plan's changes.

**Long series, saving and CI**

- **A long series shows every season's files.** The title page kept only the 400 oldest files, so the newest seasons
  looked empty. It now reads up to 3,000, newest first, and much faster.
- **A slow title page shows its last read at once**, with its age, and reads again behind it. The slow-page log line
  names the app read that was slow.
- **Replace file… searches for exactly the episodes the deleted file held**, monitored or not, instead of the whole
  season. A season search skips unmonitored episodes, so a file with two of them could be deleted with nothing looked
  for. If Radarr/Sonarr can't say which episodes a file holds and a season search could miss one, nothing is deleted.
  The confirm says when a title isn't monitored, so nothing looks for it later.
- **"Can't save its own state" goes away once the disk is fine again**, and an old failed save is no longer blamed for
  a new problem.
- **For contributors:** main skips the test shards when the pull request already passed on exactly the same files, and
  lint runs before the tests. A release check compares the published Unraid template with this repo's.

## Version 1.1.2 (2026-12-21)

Fewer clicks and clearer pages, from a month of live use. The Ladder is now the one place to change ranks, scores
and thresholds (Organize and Ranks staging are gone; existing config keeps working). Undo covers more: one Undo this
Apply… per Apply, and Undo this search run…, which takes out of the queue the downloads one upgrade search run
started, behind a red confirm. Safety checks each give their own reason, queue cleaning handles torrents stuck
getting metadata and blocks executables, and phones get a bottom bar. Nothing in an existing config needs changing.

- The version is 1.1.2 (arrtool, cfcache, the Helm chart, the Kubernetes image, the install docs and the Profilarr
  export).
- Merge follow-ups: Queue quotes Radarr/Sonarr's own words under a Needs you row's plain why in 12px at 1280 px
  and up, so they keep to three lines in the Why column; To fix's warning on an old Edits in Radarr or Sonarr list is
  two short sentences; Undo this search run's message separates its skips and failures with " · ".
- A tabbed page's heading no longer draws the hub before the tab ("Upgrades ›"): the tab bar under it already shows
  both. A screen reader still reads it.
- **Undo this search run…** (new write, the owner's approval of 2026-12-21): on Undo, an upgrade search run whose
  downloads are still in the queue offers to take them out. A dry run matches the run's searches to Radarr/Sonarr's
  grab history and queue and lists each download on a red confirm (what happens to its files, at most 25), with what
  it leaves alone and why (already imported, a grab it can't tie to the run, a Read only library). Removal is
  Remove…'s own: Usenet only leaves the queue, cross-seeds stay in the client, nothing is blocklisted; journaled first,
  each re-checked before its send. Undo: none. The upgrade search's journal now names the title of each release grab.
- **Live review, third pass (core-4, 6, 7, 8, 14, system-2, 4)**: a To fix tab never cuts a section by one row
  ("Showing 4 of 5"), and on a tab a group's select link says its part of the heading's number ("Select these 3 of
  5"); every Stage: Keep this copy / Efficient button is outlined like the Ladder's Stage; a tab's chips are one short
  row with the rest behind "+N more", and the Suggestions lead says its count only (the chips name the lists);
  Changes says an out-of-date plan once, in the stepper card with the page's one Run plan again, the last plan's line
  reads "Last plan 17 h ago (now out of date)", an applied plan is folded for reference, and the applied plan's age
  uses the page's one clock; "Still found after the fix" is one short line, the check's name on hover; Apps has one
  Change history (Changed from this page, then what changed in the apps' own settings) and a jump row of the sections
  with something to look at ("Radarr and Sonarr 12 libraries", "Prowlarr 2 warnings"), the rest behind
  "+N more"; Mis-scored files' Actions column is never narrower than "Open the title →".
- **Phone and tablet, second live check**: To fix's ticked bar keeps "Hide 30 days" whole on a phone (the count
  wraps inside its own box and the switch says More under 480 px); a section's What to do and its steps sit behind one
  "What to do" line on a phone, so the first row is on the first screen (a warning that the list is old stays on
  show); on a tablet each Ladder rank is one row again; the load report's per-library RSS calls have a comma.
- **Undo page** (live review core-19): an Apply of several libraries has one **Undo this Apply…**, which opens a page
  to pick the library; the pick opens that library's own Restore dry run and red confirm, as before (one library a
  run, nothing widened). An upgrade search run now says "No undo: a search can't be taken back" instead of offering a
  server command that put nothing back. Config saves read "Schedule settings saved (1 change)", a Low score run says
  what it did, each run shows the time of its last change (as the Activity log does), and the header link reads
  Radarr/Sonarr backups.
- **Latest imports** (live re-check core-17): the size bar's legend is one line, and a rank change that wraps starts
  its second line with "→ new rank" instead of leaving the arrow alone at the end of the first.
- **Settings → Libraries rows are shorter** (live re-check system-17): an address found by itself is one closed line
  ("Found · use a different address", the address on hover and inside) instead of two lines on every row.
- **Activity log** (live re-check system-14, system-15): a run says its span ("Upgrade search, Dec 21 11:53 to
  14:00"), a run whose undo is a server command says "No undo from the page" plainly, a job's result is a pill with
  its own findings under its name, and an import's release name sits under its title, the Result its pill alone.
- **Settings → Schedule says Tasks' total** (live re-check system-3): one line above the groups, "22 of 46 jobs on, as
  Tasks counts them", and what the groups count besides (the upgrade search, ticked jobs that wait for an app), so the
  two job pages never give two totals.
- **Apps' To look at column has one shape** (live re-check system-6): every row says its worst finding first, then
  "+N more", its Same fix link and details; a row with two Same fix groups names each link by its check instead of
  two "same fix ↑" links that go to different fixes.
- **Media server check counts** (live re-check system-11): "stale 500" was the 500 rows kept, not the number found;
  the Plex, Jellyfin and Emby checks now count every stale path, duplicate, unmatched item and lost watched state.
- **Tasks** (live re-check system-2, system-10): the Apps check row says Apps' own count (the check's own count line
  is its hover title), an empty Running and queued is hidden (it shows when a job runs), and Run checks now's small
  print is one paragraph.
- **Queue and Changes words** (live re-check core-13, core-21): the grab loop section and its chip share one name
  ("Titles in a grab loop"), a Recommendation the rows share is said once above the table, a series row says where to
  search it instead of a bare "-"; a plan made before the fix shows the overlay note as one paragraph, without the
  file name.
- **"17 lists to decide"** (live review core-18, the owner's call): Status' headline, To fix, Weekly and the weekly
  report say the to decide number counts lists, so it no longer reads as 17 things beside "72 problems"; the header's
  theme switch is its icon at every width, its words a hover label.
- **Each safety check names its own reason** (live re-check): Unraid's "disk clear is running" and "disk rebuild is
  running" are the parity check's readings, not the free disk space check's, so Tasks, Status, Setup and a library's
  Upgrade search all name parity, and Setup says each reason once.
- **Phone and tablet menu** (live review): More no longer repeats the bar's four pages, dims the page behind it (a
  tap there closes it), sits flush on the bar and never moves the page when it opens; its badge is a dot (the count is
  on the section inside), its chevrons line up, and More lights on a page that isn't in the bar.
- **A shorter phone header**: the logo shares one row with Jump to and scrolls away with the page, a short row of page
  buttons fits on one line, and the bare green search dot is left out (Status' card says the state in words).
- **Tasks on a phone**: the run-history dots stay small circles (they stretched into tall ovals).
- **To fix on a phone**: Review one by one is a button under the tabs, the fold's label no longer repeats the count,
  and the tabs wrap so a fourth tab (New) is always in view.
- **To fix's Before / Now pair** says a score once (a change from 0 was the score again), with one minus sign, and a
  change counted from this tool's score of the replaced copy says "vs 2,000 today".
- **Queue on a phone**: the summary, chips and headings say "downloading normally"; the client's own lists (In
  qBittorrent only, Tracker errors, In a queue only) have chips; the filters fold behind one "Filter (All)" line; a
  grab loop's latest releases are a list; Recent strikes names each release and says why a count past its limit is
  still there; a torrent kept in the client says "can't check whether another torrent shares its files", and
  qBittorrent's metaDL reads "fetching its metadata".
- **Upgrade search**: the "What it searches today" fold says which report it counts, the progress bar counts titles
  this round, and a safety check that isn't waiting is one short line on a phone. The load report writes 6,696 RSS
  calls/day with a comma.
- **Latest imports on a phone** no longer explains a size bar it doesn't draw, keeps a library name whole, and
  "(same size)" is always gray. The Ladder's file count says the audit's time in the app's words, and a format of
  your own says where it is kept (Changes → your own formats).
- **The upgrade search says one state everywhere** (live review): Status' tile, its line, the sidebar, the header,
  Setup, Settings → General, Tasks and Upgrade search name the same checks that say wait (the search's own first,
  then each one Status read), never "searching" beside one, and an indexer reason is whole ("3 of 5 indexers un" was
  cut at 40 letters); the indexer check is a row of its own in the Safety checks table, a held search names each check
  once, and the sidebar says "held" when Status does.
- **Changes** (live review): its badge shows "!" with its words when the one thing to do is a step (the plan out of
  date), never "1" beside "Nothing staged"; the out-of-date reason is said once at the top, the last plan never reads
  "ok" beside "out of date", and step 2 and step 3 round the Apply's age the same way. The held-titles note is two
  plain sentences without the overlay file's name.
- **Queue** (live review): strikes read "7 (limit 3)" and a stalled row's wait "7 strikes (limit 3 reached), stuck 3 of
  the 6 h it needs", never "7/3"; Recent strikes shows each release under its title; the biggest flagged group opens;
  Grab loops' release names break at dots and dashes and its button wraps in its own cell at 1024 px, and its link to
  the replaced-titles list goes to To fix.
- **Audio language**: the group row's button says "for 5 of these 25" when only some of its titles can be changed.
- **Status → Latest imports**: the size-bar legend is one line and hides with the bars; "(same size)" is always gray.
- **Storage ideas**: a torrent row says how many get the tag on the job's next run and how many are still being
  counted, and "last watched" is a relative time.
- **Replaced with worse** cards: with the replaced copy rescored, Before's big number is this tool's score today (the
  one Now's change counts from), Radarr/Sonarr's at the time quiet after it; no change chip counted from 0.
- **Undo**: the column says "what happened", a config save reads "Settings saved: Schedule, 1 change" and a run with
  no undo "No undo: a download removed …", never "None:".
- **To fix**: a row still found after its fix names its own check ("the audio language check, part of the Broken file
  check"), not only the job's name.
- **Library counts agree or say why** (live review): Upgrade search counts the upgrades Upgrades traces to its
  searches and never says "no better copy found" while there are some; Wanted's headline, Trends' tiles and Storage
  each name their source and when it was read; imports per search is a ratio ("5.5 per search"), never "550.0%".
- **Upgrades** (live review): the rank column keeps its chips whole at 1024; Before, Now and the change add up; a
  back-and-forth title shows its churn; the worse replacements are one funnel; the saved space is named as net;
  "Explain the 4 releases"; Latest imports of 50 or fewer opens whole.
- **Wanted** (live review): one name, Below cutoff; episode gaps and years said plainly; the count in titles; About
  this list folded; on a laptop many library tabs become a picker.
- **Storage, Trends and Mis-scored** (live review): the table fits at 1024, disk space is one line, title links look
  like links; Trends opens on the series that moves, each line its own style, tiles two by two; Mis-scored has the
  one library notice every Library page uses.
- **Explain and the title page** (live review): a title not in the library leads with the expected score; opened from a
  Library page, Explain has a way back. An unmonitored title says so plainly and puts Monitor… before quieter
  searches; the score target is said once; a missing title "wants" its quality; at 1024 the toolbar is icons and
  Audio and Subtitles fold into the file cell.
- **Upgrade search** (live review): the kinds fold says it is today's plan and how old; Searched first names the Read
  only libraries it leaves out.
- **Replaced with worse** cards say one number a side, both by this tool today; Radarr/Sonarr's score at the time is
  a line in "Scores at the grab and import" (live review, second pass).
- **To fix's Stage links** are one outlined style: a Dictionarry row's link to the Ladder is no longer the green main
  button, its What to do names the Ladder, and TRaSH's says why its rows open the TRaSH page.
- **To fix's lists**: Review all one by one is offered up to 100 rows; under the chips the closed lists are one short
  joined list; every tab is always in the bar (an empty one says 0 in gray); a section's footer names what it leaves
  out as its heading does ("+1 staged, 2 notes"); a row's text takes the spare width and its buttons keep their order
  when they wrap; the select bar is one line (Select all N · Shift-click) until a row is ticked; Filed as fine has
  the same chevron as every fold; Often-watched titles to protect moved to Suggestions.
- **Queue**: one button leads each row (Remove…, or Grab now, Import…), the rest under More; a library name breaks
  only after a dash; In qBittorrent only, Tracker errors and In a queue only are one column, where it is and what the
  client says on a quiet line under the name.
- **Status → Latest imports**: a codec change ("x264 → x265") stays on one line.
- **Undo**: a Type filter (Applies, job runs, Apps fixes, torrents and quarantine, config saves, or only rows with a
  button), and an Apply of many libraries has one Undo this Apply… with its libraries in a fold.
- **Changes**: no empty strip under the answer when nothing follows it.
- **Upgrade search**: a held search's What to do for a score difference is two short sentences.
- **After the live review's merges** (layout check and tests): a subtitle row's advice and the upgrade search's wait
  reasons are short sentences or one fact apart, never joined with "; "; Settings → Schedule folds the Times are in UTC
  steps so its Save row clears the phone bar; a phone title's i disc stays on screen under a long title.

- **The Ladder, from the live review of 2026-12-21:** it now shows the whole ladder, down to the LQ formats as read-only
  rows. The Staged list sits right above the table at every width, so the table gets the full width and each copy's
  scores show at 1440 px. There is one line for each score where upgrades stop, naming every profile that stops there
  (a profile only your config names gets its line too, with 0 files). Each line says its file count covers the
  profiles it names, and a last "Other files" row makes the Files column add up to the total. Profiles are a small
  table (each name in quotes, its copy in its own column), folded to one line, and the same fold holds the thresholds
  form. A rank's group count opens its groups under the name. x264 rows link to their groups on the same page. Each
  Move to… choice says "just above", "just below" or "same level as". A format of yours that adds points gets a line
  over the table and a badge on the rank it names. The audit time reads "10 h ago". Suggested ranks are folded with a
  count. On a phone each rank is a card with its controls on one line, and the library chips scroll sideways.
- **Ranks, What if, Preferences and Profiles point at the Ladder:** Ranks has one "Edit on the Ladder" link, opens
  "Ranks and scores", and puts suggested ranks on one line that links to the Ladder. What if repeats its Stage link at
  the top, folds each library's tables, uses a shorter heading and explains a file's whole score. Preferences says
  thresholds are staged on the Ladder, draws its cutoff in the Ladder's amber, and drops the empty "your choice"
  column. Profiles drops the repeated "Read only" pill and uses the Ladder's style for the selected library.
- **One ladder, one set of lines** (live review, the rest of the ranks findings): Ranks draws the Ladder's own amber
  "Upgrades stop at" lines between its ranks; score thresholds are staged in one place, the Ladder's Profiles line
  (Profiles shows now, config and staged and links there; its "back to the defaults" tick moved with it); the Ladder's
  Move a release group lists only the ranks that library's Ladder has; and a group chip's What if shows the move one
  rank up, one rank down and to LQ at once, as links, with Stage a move on the Ladder beside them.
- **Ranks and the Ladder agree, second look** (live re-check): Ranks gives a copy its own column when a profile the
  library scores is that copy by name ("1080p · Lossless"), as the Ladder lists it, instead of calling it off. A
  Ladder line whose file count differs from the Files cells under it says that sum beside it and why (it counts its
  profiles by whole score, the column every profile by rank). Preferences sums up its ladder in two lines (how many
  ranks, the best three, your own choices), the whole table in a fold. The Ladder's empty Staged panel names the step
  Changes to apply still has (the sidebar's "!"). Preferences, Titles by style and Organize say the audit's time as
  "15 h ago". The Move a group rank list is wide enough for a rank's whole name.
- **Library pages, second look** (live re-check): Explain keeps its "← Back to Upgrades" (or Mis-scored files) with no
  Referer, from a new tab or a reload. An unmonitored title's Search now and Interactive Search really are quiet now.
  A title's "legacy import" pill sits under its group, never under the Score pill, at 1024 px. Space hogs' Quality
  detail wraps between its parts, so the table fits its card at 1024 px.
- **Apps' counts say what they count** (live review, system-2): "N things to look at" says the warnings inside them
  (in libraries, in Prowlarr), the libraries' heading and chip read "Radarr and Sonarr libraries", and Tasks' Apps
  check says "across N apps read" with a line on how Apps counts the same report.
- **Apps is shorter** (live review, system-4, 5, 6, 8): the library folds are one fold under the table, not a second
  list of the same names; the version is said once above the table unless libraries differ; Read only never wraps;
  a Same fix row still names its finding; what it means folds under the check's name instead of a column.
- **Tasks reads from the job list down** (live review, system-9, 10, 11): the upgrade search's reason is its own
  line across the card, starting with the cause; Run checks now has one line of small print; an empty Running and
  queued is one line; a result above To fix's rows says why there are fewer; "500+" when a media check's list
  stops at 500; "2160p file(s)" reads "2160p files"; the run dots are labeled as a group.
- **A closed sidebar section names the page its number comes from** (live review, system-25): "System" shows
  "Apps 11", not a bare 11.
- **Indexers' numbers match what they say** (live review, system-12, 13): a suggested priority the button leaves
  out is gray with "(left out)" and why on hover; the RSS table says why its 30-day grabs are more than Grab
  results' (a season pack counts once per episode there).
- **Schedule's Run these now names what it leaves out** (live review, system-3): "Run these now (6)" in a group of
  7 on says which job isn't in it and why.
- **Apps wording** (live review, system-7): no "back back" under Changed from this page; the episode-title fix has
  one colon.
- **Media servers' snapshot says what a difference means** (live review, system-16): a "+478" is a gray mark with a
  line under the table (dates kept for items no longer there; items added since), Plex's table gains a "fed by"
  column in place of the separate sections list, and the last date fix run says "0 changed, 88 skipped" in one line.
- **Settings → Integrations puts the apps you run first** (live review, system-19): the ones not set up fold into one
  "Add another: Transmission · Deluge · …" row per group, the Webhooks table lists only sources that can send (the
  rest are one "Set up …" line), and every set-up card says "Answered 2 h ago", "Last check failed" or "Not checked
  yet" (from its saved key's last Test or the last job that read it).
- **Settings → Rules** (live review, system-21): its lead and a chip row name every section; Mover pause and Ignored
  downloads are summary cards with Edit like the rest; pills are On / Off (or "Removals off · default rules") for a
  card that acts and Default / Custom for limits; no "Keep it fixed" heading over the card of that name.
- **Settings → Libraries opens on the rows** (live review, system-17, system-18): one lead line, the rest of how
  saving works and the Language guards note under More about this, the empty Other profiles box behind "+ add a
  profile name", the found address and its Use a different address on one line, and every Type select one width.
- **The header box says "Jump to a page or title" on every page** (live review, system-20), Settings → Integrations
  and the other pages without script too: Find there already offers a page whose name you type. The "/" key hint
  stays a script-on extra.
- **Settings → Schedule says its rules once** (live review, system-22): a one-line lead, the confirm rule in the card
  only, and each group says its recommended jobs are on ("all 5 recommended jobs are on") instead of "5 of them
  recommended".
- **The parity safety check names what Unraid is doing** (live review, system-23): a new disk being cleared reads
  "disk clear is running", a parity sync or disk rebuild says so, a check stays "parity check is running". It reads
  `mdResyncAction`; when and how long the upgrade search waits is unchanged.
- **Queue cleaning** treats a torrent with an executable or other blocked file as malware even when qBittorrent is set
  not to download that file (its excluded file names). Such a release is bait: the rest of it is usually fake too, so
  it is removed and blocklisted like any other malware. A skipped file that isn't blocked is still never junk.
- **The Ladder is the only place a rank change is staged** (owner decision, 2026-12-21). The Ladder gains **Move a
  release group** (a group, its new rank or "this version's rank", every library or one), each rank's groups as
  chips that fill it in, **Suggested ranks** and **Ranks in use** with their Stage buttons, all the same
  `/changes/move` staging. Ranks, What if (and Ranks' inline What if), Changes, To fix, TRaSH compare and
  Dictionarry no longer stage a move: each links to the Ladder with the move filled in, and nothing is staged until
  you press Stage there. Changes' Score override leaves out a rank's and a legacy label's score (set on the Ladder).
  A test renders every demo page and fails if any page but the Ladder has a rank staging form.
- **Stage the conversion is on the Ladder** (owner decision, 2026-12-21). While an old `/config/tiers.json` copy is in
  use, the Ladder shows its explanation, the differences no single move makes and **Stage the conversion** (the same
  route as before, landing back on the Ladder); Changes and Ranks link there. While a change is staged and not
  applied, every rank row it touches (its score, place or order, a group moved in or out, your own rank added or
  going), each profile whose thresholds it changes, and the conversion itself show a **Staged** badge: it waits for
  plan and Apply on Changes. The badge goes after Apply or Unstage.
- **The Ladder is the one rank editor** (owner decision 1). It is no longer a preview, and it is the first page under
  Ranks and profiles. The old Organize address (`/tiers/organize`) sends you to the Ladder for the same library.
  Ranks only reads now, with an **Edit on the Ladder** link for each library. Preferences keeps its lists, guards
  and other libraries, and its ranks link to their Ladder rows instead of having their own Place forms. Your own
  ranks, their groups and codec line, the group count and the legacy preset moved to the Ladder first.
- **Ladder: just above and just below** (owner decision 2). A rank's Move list offers "just above X" and "just
  below X" places that never make a tie. Only "same level as X" makes one. ▲ and ▼ swap a rank with the one above or
  below it, and show only where the swap keeps the ladder's checks. A rank that takes another's place is saved as
  `slot:<rank>` in `rank_places`.
- **Ladder: move several ranks at once** (owner decision 2). Tick ranks in the first column, pick where they go and
  press Preview the move. The preview shows the new order, and **Stage this move** stages it as one change, all or
  nothing. It works the same without script.
- **Ladder: in every Managed library** (owner decision 12). A move can stage the same placement in every Managed
  library that has the rank. It is off by default, and the preview lists the libraries it stages for and the ones it
  skips (Read only, Language guards only or rename only) before anything is staged.
- **Ladder: Unstage in place.** With script on, Unstage on the Ladder's staged list works like it does on Changes,
  then the page reloads to show the new scores.
- `/changes/rank-place` is listed in AGENTS.md as an owner-approved script route (2026-12-21). It only stages. The
  new group move (`/changes/rank-order`) is a plain form and never sent by script.
- **Queue:** a torrent row has **Remove from the queue, keep the torrent…**: Radarr or Sonarr forgets the download,
  and the torrent, its files and its seeding stay in the download client. Nothing is blocklisted and no search
  starts. Its confirm page is amber, and it refuses anything that isn't a torrent.
- **Queue:** **Remove…** and **Remove and blocklist…** on a torrent, which delete its files from the download client,
  now need the red confirm's tick box.
- **Leaving Soon:** **Turn delete on…** is a red confirm with a tick box.
- **Score thresholds from the page** (owner decision 3): a library's minimum score, upgrade-until score and upgrade
  step (`thresholds` in instances.json, set in every profile it scores) are staged on Profiles, in a new Score
  thresholds block that shows what Radarr/Sonarr has now, what the config asks for (or the default) and what is
  staged, and from the Ladder's profile line. Whole numbers, the minimum never over the until score, the step at
  least 1, and the ladder's own checks run on the staged values; never on a Read only library. Plan and Apply on
  Changes; Unstage takes it back.
- **Changes: Unstage in place.** With script on, Unstage takes the change off the staged list and updates the counts
  without a page load, and the page stays where it was. If the list changed in another tab, it is refused with the
  same words as before, shown on the row, and nothing is unstaged. Without script it is the same form as before.
  (`/changes/remove` joins the routes page script may post to, approved by the owner on 2026-12-21; it always
  carries the digest of the change the page showed.)
- **Undo:** one list of every undo the app offers (`/undo`), newest first: Applies and Restores, job runs, the Apps
  fix buttons, torrent client and quarantine changes, and config saves. Each row says what it undoes and when, with
  that undo's own button, which shows what goes back and asks first. A run with no undo says "No undo" and why. Undo
  an apply's **All undos** and Activity log → Undo link there.
- **Changes: Undo this Apply…** on the Apply's card and its result: Restore… of the backup that Apply took first, one
  button a library, with its usual dry run and confirm.
- **Status** says its counts on one line, "2 broken now · 124 more problems · 20 to decide", each part a link to its
  place on To fix (Broken now, Problems, the to-decide line on Suggestions). The Problems and To decide tiles are
  To fix's own now (owner, 2026-12-21: this replaces Round 6's "Status keeps Problems"). Broken now's rows and their
  buttons stay on Status.
- **To decide** counts each Suggestions or Storage list once, never its rows: one title can sit in several lists, and
  a list of 400 rows is one decision. Status, To fix's Suggestions and Storage tabs (a new "N to decide" line) and
  the Weekly report say the same number.
- **Phones and tablets:** the main pages leave the Menu fold for a bar of their own. A phone has a bottom bar
  (Status, To fix, Queue, Changes, More), each an icon over a short word with the sidebar's badge; a tablet has the
  same as an icon rail down the left. More opens the whole menu, as a sheet over the bar or a panel beside the rail.
  It works with no script, and the sticky bulk bars, save rows and toasts sit above the bottom bar.
- **Queue cleaning** blocklists a torrent that never got its metadata, and removes it from the torrent client. It
  has no files and nothing downloaded, so its unknown private flag no longer keeps it there; Sonarr or Radarr then
  tries another release instead of the same dead magnet. Anything with files keeps every guard it had.
- **Queue:** a removal that left the torrent in the client says "removed from the queue only" and "still in
  qBittorrent: why", not "removed".
- **Changes** says an applied plan was applied: step 2 reads "Applied 6 h ago: 194 titles moved in sonarr", not
  "194 changes planned", and the Apply card says "applied OK" (and the config check after it) before why the plan is
  out of date now. A rebuild that keeps the version number says "Optimizearr's code changed (still version 1.1.1)",
  never "the update to 1.1.1".
- **Queue:** a row's result is said inside the row's own group, where Remove… comes back to, not at the top of the
  page out of view. The rows' buttons come back with their group open.
- **Unstage** (Changes and the Ladder) carries a short digest of the change it shows; when the staged list changed
  since (another tab, a press that rewrote it), it is refused with "The staged list changed: reload and try again"
  and nothing is unstaged. A form without the digest still unstages by its place in the list.
- **Counts say what they count:** Upgrades' lead reads "1,387 imports, 1,217 of them upgrades"; Tasks says why the
  upgrade report's count is above To fix's (the rest were resolved, hidden or filed as fine since); To fix's Review
  all says when Broken now, counted in the Problems tab, isn't one of the cards.
- **Unmatched downloads** (Queue, To fix → Downloads that need you) are named by their release, with "Radarr/Sonarr
  couldn't match it to a title", never "?".
- **Layout check fixes:** the Ladder stays a table down to a 720 px column (between 721 and 1,100 px its two copy columns fold away and a line says so), fits its card at 1,400 px with the staged list beside it, and its staged group pill wraps under the score source; its Your formats list keeps each name on one line with Keep and Stop in columns. Organize on a phone keeps a score and a file count on one line. Schedule's "changes things" pill no longer wraps on a phone. Profiles says "not re-read since Apply" once, not on every library chip. Long fixed notes on Ranks (legacy labels), Profiles, Organize, Storage, Upgrade search and a language What to do are split into short lines.
- **Plain pages stay quick while Organize counts files.** The file counts' matching (after a start, after every audit
  and plan, and after a staged group move) ran inside the page's own process and held Python's lock while it worked,
  so Status, To fix, Changes and Queue took 5 to 10 times longer (and Organize and the page's live updates up to
  30 seconds) whenever a count ran. It is now a read-only arrtool run of its own (`arrtool.py ladder-matches`,
  offline: it reads the config, the rank data and the last audit's snapshot, and changes nothing), one at a time,
  stopped past 10 minutes. The page shows the ladder with the last counts, or "counting…", meanwhile.
- **Title pages, Explain, Why not and Wanted answer sooner.** Each lookup used to start a new arrtool process, which
  paid Python's start and arrtool's import every time. Now one long-lived arrtool process answers them
  (`arrtool.py lookup-worker`, approved 2026-12-21). It only reads: it takes only those four lookups, each with fixed,
  checked fields, and refuses anything else without running it. The API keys stay in that process, never in the
  page's. It reads the config and the saved keys again for every lookup, and the page starts a new one after a config,
  overlay, saved-key or code change, after 500 lookups and after 10 minutes without one. Its answers are the same as
  before; a lookup it can't answer runs the old way. `service.lookup_worker: false` turns it off.
- **Every page does less work a load:** the page cache's key is worked out once a request (Status worked it out five
  times, each a look at every state file), each report file is read once a request, and a job's log is read again
  only when it changed (Status read all of them on every load, while holding the lock the jobs wait on).
- The Ladder count worker no longer drops a count queued just as it finishes. The log page's live stream is no
  longer written to the service log as a slow page. A download the arr couldn't match is named by its release (or
  "Unmatched download"), never "?", on To fix and in its alert. A page button that changes a title makes its title
  page read it again.

- **Wanted** opens at once from the last read: a read older than 5 minutes is shown, marked "reading again…", while
  one background read (one `arrtool.py wanted --all` process for every library) gets it again. Sorting never reads,
  collection gaps are read only on their own tab (kept 30 minutes; "not counted yet" until then), a failed library is
  kept a minute instead of being asked on every view, and a library the last Apps check couldn't reach is named, not
  waited on (Check again reads it anyway). A failed library never makes the page say "Nothing is wanted"; Cutoff
  unmet splits scored and Read only libraries; a long show folds past five episodes; the chips say "missing".
  `/api/wanted` without `lib` answers 400 with the library names.
- **Title page** is faster and says what's true now: the same title within 90 seconds comes from memory (Read again
  reads it), two opens at once share one read instead of one being refused, another lookup is waited for up to 10
  seconds (and named when it isn't done), and a library down at the last Apps check answers at once with Try anyway.
  A long series builds only its open seasons; the others are links that open one. An unmonitored title's hero says
  it isn't monitored, as Why no upgrade does; a stuck download is the hero's next step; Diagnostics rows that no
  longer match the file, episode or season on disk are grayed with why, and each block says how old its report is.
  A replaced file reads "Replaced by a new copy" (never "New episode"); an import links to Explain beside the copy
  before it. A title removed from the arr is a 404 with Find, and "not reachable" errors say which library.
- **Explain** answers the same release from memory for 10 minutes and waits for another lookup instead of refusing.
- **Find** offers the page whose name you typed ("queue", "keys", "to fix") first, and says how old the audit is.
- Local discovery (`connection: local`) reads a named library's config.xml directly instead of walking appdata.
- **To fix is shorter:** a tab shows 4 rows a section (was 10) and only its first section open; an area's page shows
  25 rows a page (was 200), and an advice band over more than 10 rows shows its first 10 with *Show N more in this
  group* (a link, no script). A section's What to do and its steps show their first sentence, the rest behind
  *More*. The Problems headline says the count only: the section index under it names each area. Each footer
  counts in the heading's own unit (*Showing 4 of 17 to do (+1 resolved) · All 18 →*).
- **One Broken now:** To fix's Broken now is Status' own list, the same rows and words, every one shown; a stop that
  worked (nothing removed) is its own section under it, counted with the problems as Status counts it. The tab,
  its chip, the headline, the sidebar badge and `/api/summary` say one number on every demo state. Before Setup's
  keys are saved an empty To fix says *Nothing to fix yet: finish Setup first* with the next step. A check whose last
  run failed is named (*its last run failed*), never an all-clear, and the time says the oldest and newest check.
- **Bulk bar:** up to 1,024 px wide it is one line: the count, the first button (*Hide 30 days*) and *More actions* for the
  rest. With nothing ticked it no longer sticks to the window's foot. On a wide screen it keeps its place when a row
  is ticked (no jump).
- **Stays in place:** after Hide (one row or the ticked ones, with script) the lead, the section's heading, its chip, each
  tab's "of N" and "Select all N" are rewritten from the server's answer, the sidebar badge redraws, and the focus goes to the next row
  (or the section heading when none is left). Without script, Hide and a row's button come back with the result
  first and *Back to the row ↓* (`&row=`, checked against the row id's shape), and the keys go on from that row.
- **Keys:** `x` ticks or unticks the row (a tick sends nothing), `u` goes to the newest message's button (Undo),
  Escape from a row's More menu goes back to the row, and `j`/`k` work while a tick box has the focus. Past a
  button's cap the bar offers *Keep the first N ticked*; *Select all N in this section* ticks in place with script;
  the bar says Shift-click ticks a run of rows.
- **Words:** a back-and-forth loop's row says *Hide this loop*; its steps lead with Interactive Search, a one-time
  drop's with Search, and the bulk Search's left-out line says why a loop has no plain Search. A Replaced with worse
  row in a library with no Keep profile shows *Keep this copy…* off, with *Tick one on Settings → Libraries →*. The
  steps name no menu, so they read the same on a title's page. An episode's Search and Interactive Search buttons
  name their episode to a screen reader.
- **Upgrades is short again:** Replaced with worse lists its first 8 rows, one line each (title, the score before and
  now, one button and Explain, which has the release names), with **All N on To fix →**. The line under its heading
  leads with To fix's number ("116 to do · 44 filed as fine · 160 in the report"). Latest imports shows 10 rows,
  folds the rest of its first 25, and has Show all. The page script no longer opens a folded list by itself.
- **Replaced with worse is judged on the file on disk now:** when the last audit's file for that title scores at
  least the copy it replaced (both scored by today's rules, and the file is not the lower import itself), the row is filed as "Probably fine: the file scores X now, above the Y it replaced"
  and leaves To fix's "to do". The row shows Before and Now. The scores at the grab and at import are in a fold,
  worded by who scored them (Radarr/Sonarr's own record, or today's rules). No new call to the arr: the audit's
  file snapshot is scored. A track tagged "any" (any case) names no language.
- **Leaving Soon:** a title whose Keep is staged says "Keep staged · apply on Changes before <date>" and its button
  reads Staged.
- **One disk, one row:** libraries whose free space is within 10 GB (or 0.2%) are one disk on Storage, Trends and
  Weekly, with one forecast. A Read only library says the audit skips it, not "the next audit records it".
- **Filters stay:** a button on Upgrades comes back to the page as filtered, and Queue keeps its sort. Upgrades,
  Queue and Storage say when the library shown is your last pick, with a link to every library.
- **Weekly** counts Needs you as Status does (broken now, more problems, to decide), gives units ("349 files in 2
  groups"), heads the current week "This week so far", and words a negative saving as space used.
- **Activity:** All entries holds last night's job runs too, so it never counts less than Last night, and a job's
  runs that worked are one row a night. **Trends** draws dashed lines from the 7th library and says the chart
  needs the page script.
- Smaller: Strikes rows link their titles and the queue row; TRaSH's "yours" names the rank in words; a kept
  cross-seed's reason is shorter and names no path; Upgrades' imports table fits under 1280 px; Undo an apply
  marks and lists first the libraries that Apply changed.
- Profiles: staging one field of a profile (Upgrades, the cutoff, a delay) keeps the profile's other managed
  settings, in the staged config too (Stop managing stays the only way to drop them). A Stage lands back on that
  library's comparison and the message names the change (`Staged: radarr · 1080p · Upgrades yes → no`).
- Profiles shows one library at a time (`?lib=`; the library with something to change comes first), the others as
  one line each with their state, and links to that library's Ladder, Preferences and Titles by style. Libraries the
  Apps check couldn't read are named first. A read older than the last Apply is one line with Check again, and opens
  no card. The Stage forms stack their button below the fields on narrower windows.
- One ladder: Ranks folds its score matrix and its legacy labels to one line each (the labels open after a press
  there), and every rank on Ranks, Organize, Preferences and the legacy labels has **Edit on Ladder →** to its row.
  Place's "your own score…" goes to that rank's score box on the Ladder. Preferences says where upgrades stop per
  profile, today and after the next Apply, and leaves a default row's choice blank.
- Organize and the Ladder's staged lists have **Run plan** (the existing `/changes/plan`); Organize says "Counting
  files…" while it counts. Without script, Up, Down and Place land back at the row they moved, and say what was
  staged in plain words (`Staged: x265 QxR goes from 3,700 to 4,200 (level with x265 Sartre), radarr only.`). A rank
  that can't be placed says its one reason.
- Organize's rows line Up, Down and Place up in fixed columns, the group count a small chip on the name line; Place
  opens over the row with script (Escape closes it and returns to the button). Between about 760 and 1,100 px the
  Organize, Ranks and legacy tables switch to their stacked cards instead of scrolling sideways.
- Titles by style: the bulk bar sits after the list, the buttons say **Move selected to Keep / Efficient /
  Standard**, Select all leaves titles already staged unticked, and a "hide staged" filter. "Nothing can be staged" comes
  before the filters.
- Changes: the three steps sit at the top with the one next button (Run plan, or what is running). A stage press on
  Changes plans by itself (read only, one plan however many presses; one more follows a running one), and a plan of
  changes in one Managed library reads only that library when every other one had nothing to change. A change equal
  to the config is not staged ("Nothing to stage: … already …"); one that puts a staged change back unstages it. A
  score too close to the next x265 rank says both ranks and the score that would do; a score typed for a placed rank
  takes the place off. Unstage and Discard say what they did. Score overrides are listed with Change… and Remove.
- Changes: one answer at the top. Waiting is not running (how many jobs are ahead), a failed plan names the
  libraries it couldn't read and why, a failed Apply has one wording (a lost answer may or may not have gone through;
  an HTTP 5xx points to the app's own log) and shows under the answer in every state, and an Apply made before an
  update says so. The Apply summary and confirm name libraries the last Apps check couldn't read or that run an
  untested version, and changes in libraries no staged change names.
- Changes: format choices fold to one line once all are decided, libraries with no change are one line of names,
  a plan of a few libraries opens each, the grab loops table drops an empty Actions column; Undo names delay and
  release profiles. Explain adds your own formats' scores to the expected total and says a staged move.

- The upgrade search has one state, said the same on Status, Tasks and Upgrade search: a held search names every
  reason it waits (the first, then what else it waits on) and never says it goes on by itself; no search for a day
  or more says how long. The config check stamps each part it checked (tool, data, config, overlay, rank moves), so
  "changed since" names what changed and an update reads as an update. On a stale check the service holds the
  search with the same STOP line arrtool prints, instead of starting it, and queues the check after an update;
  arrtool's sweep refuses before it builds its targets.
- Status: a config or service problem is its own first row under Broken now and never folds under a library that is
  down; every problem folded under a row is named; a job that failed only for a key while Setup isn't done is one
  gray line; the Apps tile counts what Apps counts (indexers are on Indexers); a pass from before a failed Apply says
  so; every link to a list opens all libraries.
- Indexers names the apps' own indexer health (Prowlarr's errors, each library's indexers unavailable) at the top,
  counted in its sidebar badge. Apps: Same fix groups list their libraries in a fold, with a severity pill, problems
  first; the table links a covered warning to its group; Prowlarr opens on its warnings; long "What it means" text
  folds; the Allowed Hosts and Read only notes move to a folded Notes section. The /apps page is about a fifth
  shorter on a desktop and a quarter shorter on a phone.
- Tasks opens on what needs a look (failed, needs a setting, findings, out of date, running), the jobs that worked
  folded to one line; All is a chip. A job that is due says "due now", not "just now". Logs lists each log's last
  result, failed ones first, and a log has a Newest line link to its end.
- Settings: Managed, then Read only, then Managed again keeps an anime library's language guards and codec rules as
  you set them. A Schedule save names only the jobs that changed, and a pace field by name with its old and new
  value. A failed save never shows "Saved at" on its card, and a save's message is the place the page lands on.
- The header's jump box finds every page and tab by its own name and by the words people use for it ("delay" finds
  Profiles, "hand-picked" Upgrade search), each Settings place it can open (Quarantine, Report only, the safety
  checks, Plex, Queue cleaning rules and more), each Schedule row, and every rank and release group (each opens
  Ranks with it typed in). One match is picked, so Enter opens it. The index is fixed data, read once from
  `/ui/api/jump` and cached; a page carries only its hash.
- A hub's tab page is headed by the tab's own name, the hub a small crumb before it ("Ranks › Organize"), and the
  browser tab says both. Settings is headed by its open tab. The sidebar names the hubs' first tabs as the hub
  (Changes to apply, Mis-scored files, Setup, Tasks and logs).
- Ranks, Organize, What if, Ladder and Preferences keep the library you picked when you move between them (their tab
  row and the sidebar carry `?lib=`).
- The header's running pill names the job as the Tasks page does ("Running: Config check"), with how long it has run
  and how many wait behind it. With the held pill on a wide screen the header's buttons stay at its right end.
- A long confirm keeps Cancel and its button in view at the bottom of the window. A confirm opened with script
  closes when you go Back. The theme and header switches keep focus while they work.
- Layout: Tasks between 761 and 1399 px gives Result the hidden Took column's room (pills on one line); To fix's
  row buttons end at the right edge, More first; Status' rows start their buttons in one column at the top;
  "From before the update" rows are no longer faded; the sidebar's badges end at one edge; To fix's section chips
  wrap instead of scrolling sideways; a rank pill wraps inside a table cell; a title page's six buttons are a
  two-column grid on a phone; the phone header keeps its icons on the search row; 44 px touch targets for Tasks'
  log links, Settings' switches and a title's Stage buttons. Full width shows only above 1810 px, where it changes
  something.
- The icons are cached for a day.
- **Preview:** Ladder (`/ladder`), first under Ranks and profiles: one library's ranks, scores, where each score comes
  from and where each profile's upgrades stop, on one page. Up, Down, Move, drag (or the keyboard) and a typed score
  all stage, the same pending entries Organize and Preferences make, with every staged change listed beside it
  (Unstage, Review and plan…). It scores no file to load; Count files reads the last audit on demand. An x265 rank's
  Up, Down and Place (`/changes/rank-place`, staging only) now send in place with script, on Organize and
  Preferences too.
- Staging a change in place (a score override, a decision, a rank move) updates the sidebar's Changes to apply count
  at once, and on Changes the staged list reloads once the message is gone.
- The Apply confirm lists each profile line per library (`1080p: x265 MeGusta: 650 → 3400`), the first 12 shown and
  the rest under Details. With nothing staged it says the plan puts the libraries back to your saved config (or that
  it finds nothing to change), not that it holds every staged change.
- After Apply, the library audit reads only the libraries the plan changed (`audit --only … --merge` keeps the
  others' last results); it reads every library when that can't be told or a library was added or changed mode. The
  config check after Apply, drift and the Apps check run as before.
- Changes says what still runs after an Apply or a plan: each check after it (running, waiting, or about to start,
  and the libraries the audit reads) and the Estimate, in order.
- When the config check after Apply fails only because a library didn't answer, the Apply step says "Applied; the
  config check couldn't reach <library> (not responding)" in amber with what to do, and offers Check config again. A
  check that failed for another reason still says so, beside "applied", with the same button.
- The sidebar's "updated to …, so run plan and Apply" step also clears when, since the update, a plan found nothing
  to change and a config check passed.
- **Titles by style** (Preferences' second tab): one Managed library's titles in Standard, Keep, Efficient, Lossless and each style, from the last audit, with files, size, x264 / x265 counts, main groups and where the choice comes from (picked in Sonarr/Radarr, overlay.json, staged). Filter, search, tick and **Stage selected** (Standard, Keep, Efficient or a style; at most 50 a press) through the existing staging: only the pending overlay.json, then plan → Apply. Linked from Preferences and Settings → Libraries (backlog 45).
- Upgrade search: `sweep.library_priority` (`{"<library>": N}`, 0 to 9) puts a library's titles first in each turn of the search; Settings → Schedule's **searched first** picks one library. Off by default; it changes the order only, never the caps, a lane's share or a guard (backlog 46).
- No heavy work in the page's process: the job thread's own hooks (To fix scan, disk check, housekeeping, the
  weekly report, the digest) measured on the big demo, each well under half a second; a test keeps them there.
- Organize after a staged change: back in a fraction of a second, and the other libraries stay cached. The page
  keeps which formats each file matches apart from the scores, so a staged score, place or step only adds the
  numbers up again (big demo: Radarr 1.5 s → 0.14 s after a rank place, untouched Sonarr 5.7 s → 0.07 s). A group
  move, a conversion or an own format matches again only the formats it changes, in a worker of its own: the
  ladder shows at once and the staged file counts follow. A stage in one library never recounts another.
- Organize, Ranks, Preferences and Titles by style each keep their own cache, least recently used out first (a
  visit to another page no longer empties all of them), and two requests for one page work it out once.
  Organize's counts are worked out after each audit in the background (in the container), so the first visit
  is quick.
- Profiles, Changes and Templates build each library's formats once, not 16 times a load (big demo: Profiles
  0.15 s → 0.04 s, Templates 0.14 s → 0.04 s, Changes 0.22 s → 0.12 s). The cached pages no longer rebuild every
  minute, nor on every log line a running job writes (at most once every 5 seconds).
- Slow pages are logged: a request over 2 seconds writes one line to the service log with its path (never the
  query), its time and what was running ("GET /fix 19.5 s while: queue-clean, estimate").
- Replaced with worse: Hide is for that downgrade, not the title. A new import of the title brings the row back,
  and the buttons say so ("Hide until a new import").
- Replaced with worse: a one-time "score went down" row gets a plain Search, so Search the ticked… works on Radarr
  rows too; a real loop (back and forth) keeps Interactive Search only. A drop smaller than the profile's upgrade
  step (minUpgradeFormatScore, 100 when unknown) is no longer listed.
- Replaced with worse: a title a later import put right (at or above the copy it first lost) is no longer listed.
- Downgrade rows score the new copy as the file it became (its file name and size, as audit does), so files-only
  formats such as Large x264 count; the arr's own score at the grab is shown beside today's when they differ.
- Let the upgrade search replace… confirms: "Left as they are" lists a title or season once, with its file count,
  not once per episode.
- Broken now: a writer job that failed because its download client wasn't answering (qbit-signals, mover-pause…)
  gets Check again, a read-only connection test of that client; the row then says it answers again and clears at
  the job's next run. The job itself never runs from it.
- Audio language: Let the upgrade search replace the ticked… on the "English is in the file, just not first" titles
  says which rows have no such button and why (their files score normally: a player setting or MKVToolNix fixes it).
- Audio language: a "just not first" title whose file has a real release group, in a Managed library, gets **Let the
  upgrade search find a copy with English first…** (and the section bar's *Let the upgrade search find copies with the
  language first for the ticked…*; the tip group row has one for its titles). It is the Dubbed rows' gate
  (`relabel-real`, new reason `not-first`): off until Settings → Rules → Subtitle check → Turn the low score for these
  files on…, a red confirm with its tick box, at most 50 files a press, each file read again before its write,
  journaled, and Undo this run… puts the old release group back on the files not replaced yet. It downloads a whole
  new copy, and nothing in the scoring looks at track order, so the confirm says the new copy may have English second
  too. Read only, rename-only and add-on libraries, Keep copies and legacy-labeled files are left out as before
  (backlog 74).
- The tier gap check matches how Radarr and Sonarr compare scores: an upgrade step equal to the gap between two ranks
  now passes (a score 100 under QxR with a step of 100 was refused). A step over the gap still fails.
- Organize: an x265 rank's Place list ends in "your own score…". It keeps the rank's score as your override, takes
  its place off in the same step, and opens Score override on Changes with the rank picked.
- Changes → Score override shows each format's score in the library now and where it comes from (a place, your
  override), not only the default.
- The "both score_overrides and rank_places" error names the rank, its place and your score, and says where to take
  either one off.
- Drift's "another tool is probably writing" line names the plain cause too: a score changed by hand in Radarr or
  Sonarr, which the next Apply puts back (make the change in Optimizearr instead).
- Changes: "What the choices do" (was "the two choices") explains every button the format rows show: Keep it scored
  as it is, Stop scoring it, Decide later, and a decided row's Change… and Unstage.
- Organize lines up: Up and Down in fixed columns (an empty slot where a step doesn't exist), text and buttons on one
  top line, and every Place one shape (with script, one "Place ▾" button). A row with no buttons says why (a rank
  another is placed with, your own score, the x264 ranks, the size rule).
- Organize lists your formats that add to the ladder under it (a kept "1080" format's +300), with their points in
  each profile.
- Profiles: each Managed library has "What Optimizearr manages here": the formats and their scores in the profiles it
  scores, the score settings and Upgrades Allowed there, its quality and media management rules, and what is yours to
  change in the arr.
- **Wanted** never replaces a library's last good read with a failed one: a timeout, a busy read or a failed library
  shows the last read as "read N min ago · the last read failed: … · Check again". Each library gets 30 seconds to
  read, and the background read can no longer stay on "reading again…". A show is one row ("6 episodes · S04E01–E06",
  its days, Search season) with the episodes folded: All libraries is 2,337 px tall on the big demo, was 4,068. Check
  again on one library in All libraries stays on All.
- **Title page:** one read that works clears the last Apps check's "not answering" for every title in that library. A
  button inside a season comes back with that season open and on its row. An error message, where nothing was sent,
  no longer reads the title again. Mis-scored rows are grayed when a copy was imported since the audit, and an "at
  your quality" row is checked against the live read. "Compare with the copy before" pairs only the same episode. The
  goal reads "upgrade until WEB 1080p · score target 3,700". A stale row is muted with a bar at its start, no longer
  faded. Interactive Search sits in the phone's button grid like the others.
- **Why no upgrade** answers from memory for 90 seconds with Read again, waits for another lookup instead of
  refusing, answers 503 with Try anyway when no Radarr or Sonarr answered the last Apps check, and a failed lookup is
  a 502. On Find it sits on the title's line, and To fix is built once per search. Explain's cache watches the
  overlay file the service actually reads.
- **Organize and the Ladder never score files while the page loads:** a library not counted yet shows its ladder at
  once (with the last counts, if any) and counts in the background; the page updates by itself and says so if a count
  fails. Each Managed library is counted soon after the service starts. While the files after your staged changes
  are counted, the column keeps today's count ("208 → …") and each cutoff line says "With the staged changes:
  counting…".
- **The Ladder's file counts are Organize's:** now and with the staged changes ("N → M") on each rank and cutoff line.
  Up, Down and Place in place update the staged count and the row's score at once. A stage on Organize, the Ladder or
  the legacy labels plans by itself, as one on Changes does. A press's result shows under its row.
- **Ladder:** Set refuses the score a rank already has, and "top" says when it is lower than now. The rows stack
  instead of scrolling sideways on narrow screens and the staged list comes after the ladder. Move needs its button
  again (an arrow key never stages). Focus returns to the control you pressed. The copy columns name their copy and
  show every score, and x264 and No rank rows link to What if. Edit on Ladder shows only where the label is on that
  ladder.
- **Preferences** shows staged scores and places, with Unstage on the Ladder. The Estimate re-checks only the formats
  a change touched. Organize shows staged group moves (+G / −G), says "the score where upgrades stop (N)", and folds
  its help; it keeps one row per rank at 1,024 and 1,100 px. Titles by style sorts without The, A and An.
- **Changes:** a config check that fails after the plan marks the plan out of date everywhere on the page (top line,
  steps, Apply step and card) and never says the check passed. Staged changes are on the first screen. Your own
  formats (not made by Optimizearr) fold after step 3, with one line and one Use all N recommendations under the
  answer. A plan reads only the changed libraries only while no drift or failed config check has come since, and
  names when the others last matched.
- **Changes lands where the result is:** Run plan, the Changes badge and stage presses land at the top, where the
  steps strip says the result, and the Apply step says what to read first. The page reloads itself when a running
  plan or Apply ends, never while you type and not on the add form.
- **Profiles and Ranks:** Stage lands on the compare block with its message, and a stage that changes nothing says so.
  The stale line is one sentence. Rank chips keep their library, a rank's only group links to its Ladder row, What if
  can stage the move, and ranks are listed in ladder order. A staged score links to its Ladder row, and Queue's
  Unblock returns to its row. Mis-scored files shows 25 rows per library, then Show all (the CSV keeps every row).
- **To fix numbers agree:** a library-filtered page shows one Problems number: the tab's "of N" is every library's
  Problems tab, and the lead, the tab and the chips agree. A section with nothing left after a Hide says so and its
  chip leaves the index. The focus goes on to the next row after a mouse press as well. A remembered library pick is
  one line with one "Show every library". `/api/summary` leaves out a job that exits non-zero for findings, as Status
  does.
- **To fix keeps its place:** a bulk Search comes back inside its section, opened, and the confirm's Cancel goes back
  there. A Hide on a sorted tab keeps the sort. A paged section says "Select all N on this page". The ticked bar's
  real height is the room under the rows, the toasts sit above it, and the count never cuts to "1 selec…".
- **Config check:** a stamp from before 1.1.2 says "changed since it passed (an update, the rank data or your
  settings)", never "settings changed".
- **Upgrade search:** a held search names every hold once (a stale config check first, then any check that is not set
  up), Status shows one card, and the Now card says when it goes on next and the searches of the last 24 hours. Stop
  is no longer the main button while held. A given-up title that is already resting says until when. The statistic
  sections fold to a one-line count under jump chips, and links to the page land on its lead sentence (4,940 to
  2,152 px at 1440). Numbers like 1,199 have their separator.
- **Status and Tasks:** Problems says how old its checks are and which missed their runs, never "wrong now". Tasks has
  an Overdue chip, and after Run now the job's row says queued at once. The To decide tile says "N more lists" with
  their count.
- **Replaced with worse** is "Probably fine" only when both copies are scored by today's rules (the upgrade report
  rescores the replaced copy). A row that only Radarr or Sonarr's old score called fine stays in to do, and each
  number says who scored it.
- **Upgrades** counts the titles still to do on To fix in the lead, the short list, its "All N on To fix" button and
  each library's line. Resolved, hidden or filed titles are said apart. Show all opens every row it holds, and every
  filter, sort and row button on it keeps it. The Replaced with worse rows fit a phone, and a rank chip no longer
  breaks a letter a line.
- **Queue:** Remove… on a row in an opened group comes back to that group, opened, not the top of the page.
- **Storage:** Space hogs opens 10 rows with Show N more. On a phone each file is two lines (title and size; library,
  codec and points) with File details folded: 3,223 px at 390 px wide, was 9,942. The shared disk reads "one share
  for N libraries" and its note gives the real tolerance.
- **Weekly:** To decide leaves out lists from before the update, as Status does, so both say one number. The browser
  tab says what the heading says, and counts have thousands separators.
- **Words:** "no rank" has no parentheses in Latest imports, Status' Latest imports say when the newest import was
  (not "last night"), LQ is "Low quality (LQ)", "no rank (0 points)" and "grayed" are one spelling everywhere.
  Settings → Libraries says the 4K notes once per library. The About texts on To fix and Naming fix, and Find with
  no audit yet, say what the page really does.
- **Layout:** section chips no longer cut a heading mid-sentence. The jump box no longer opens a page on Enter before
  titles have arrived, unless its name is exactly what you typed. Indexers, the quality profiles on Profiles, Queue
  and the Apps settings matrix fit their card between 761 and 1,280 px. Tasks gives Result more room between 761
  and 1,279 px. Under 1,024 px only the top bar stays on screen while scrolling, and every switch is a 44 px target
  on a phone. On Status, Check again on "From before the update" ends at the card's edge, and To fix keeps "checked
  N h ago" on one line.
- **To fix:** Search the ticked…, Search subtitles for the ticked…, Rescan the ticked… and Refresh the ticked in
  Plex… no longer need the "I checked the list" tick box (they delete nothing). Their confirm page, cap and Activity
  log line stay; every other bulk button keeps its tick box.
- **Upgrade search** has a Searched first section: **Search this library first…** on a library's row puts it ahead
  of the others in each turn of the upgrade search, and **Stop searching first…** takes it out. It saves only
  `sweep.library_priority`, after a confirm page, with the old config kept under Config backups. The searches a day,
  each kind's share and every safety check stay as they are.
- **Settings → Schedule** saves only the fields you changed. A job you didn't touch keeps exactly what the config
  file says, and a save from a page opened before the schedule changed somewhere else is refused, saying so, instead
  of putting the old values back. Turning a writer on still asks first on its red confirm page.

## Version 1.1.1 (2026-12-20)

Safety first: nothing the tool does makes a library worse than the owner chose. The overlay file only adds, the
upgrade search holds hand-picked, drifted, compact and blocked files, and `apply` refuses a plan that would demote a
file unless you confirm it. Also scoring and size fixes (data version 2026.12.20), a config review for every install,
pages that reload when they go stale, Titles by style, Preferences, setup wizard presets, Keep and Efficient on
Radarr, and the per-library ladder. Read "Updating from 1.1.0" below before your first `apply`.


**Updating from 1.1.0: what your first plan shows.** Run `doctor`, `audit`, then `plan` and read it before `apply`.
- New formats are created (`x264 Bluray size: far too big`, `x264 Bluray season pack: a bit big` and `: too big`,
  `x264 WEBRip (other group, release)`) and some are updated (the UTR, Extras, Foreign dub and Audio description
  regexes, the Efficient -10,000 refusals), each listed as `CREATE CF` or `UPDATE CF`.
- Every scored Managed profile shows `cutoffFormatScore: 5600 -> 3700` (the until score) unless the library sets its own
  `thresholds.cutoffFormatScore` (set 5600 there to keep the old line).
- `FILES DEMOTED` lists any file the change would drop into an upgrade target. `apply` refuses a plan that has any
  unless you pass `--confirm-demotions`, and refuses when no audit exists yet ("run audit first, then plan").
- Without a plan: the overlay file only adds, the upgrade search's guards are on, and the `dist/` exports import with
  upgrades off.

**Safety first: nothing the tool does makes a library worse than the owner chose**
- The overlay file only adds now. Before, one title staged into Keep or Efficient (a page button) made the next plan
  move every other title Sonarr held in that profile, but the file didn't list, back to Standard; Keep to Standard
  turns upgrades back on. Those titles now stay, and the plan says how many. To move one back, set its profile in
  Sonarr or list it under `Standard` in overlay.json. That works with no Keep or Efficient list too: a missing or
  empty list no longer holds a title named under `Standard` (OUTBOUND MOVES SUPPRESSED is now said only for overlay
  titles that aren't found live).
- The upgrade search's guards: a target is held (listed, never searched) when its file came from a release picked by
  hand (Interactive Search) or a manual import (`sweep.respect_handpicked`), scores more than one tier step lower than
  when it was grabbed (`sweep.respect_score_drift`: the UTR re-posts of Tigole encodes grabbed at 3,760, 650 now),
  belongs to a title that is mostly one compact group on a Standard profile (`sweep.respect_compact_collections`), or
  carries a block format (`sweep.respect_blocked`). All on by default; turning one off is the owner's. They cover the
  x264, cf_score and cutoff lanes. The grab and import history they read is cached in `state/sweep-provenance.json`
  (all of it once, then only what is new); with none read, a library's targets are held until it can be. A movie
  (or a title or season of one or two files) is "all one compact group" by arithmetic, so the compact guard holds it
  only when its file may be a choice: picked or imported by hand, or with no automatic grab found in the history.
  The block guard lets through a file whose block is certain from the arr's own record: an SDTV or DVD quality, or
  XviD or DivX in its name. It also lets through a file whose every block is a name match (`LQ`, `LQ (Release
  Title)`, `Foreign dub (RU/UA)`, `Polish voice-over (block)`, `AI dub (block)`, `Audio description`): a low-quality
  group like alfaHD or a dub tag is replaced. 3D, Extras, HDR/DV, Hi10P, Suspicious release, the language guards and
  the edition and Efficient refusals still hold a file, since those can be a choice.
- Every lane honors the profile's until score: a file or season at or above it is held, as the fix lanes already did
  (never by lowering the best tier, which would drop an 1,800 file on a 2,200 profile under the minimum gain). A
  fragmented season never shows a negative gain, and the best tier counts your own ranks (`custom_tiers`).
- `sweep --preview` lists what would be searched first and, for every held target, which guard holds it, with counts;
  the sweep also writes it to `state/sweep-preview.json` for the page. `why-not` names the guard.
- **Allow an upgrade…** releases one title or season from the hand-picked, score-drift and compact-collection guards
  (never the until score or a block-scored file), for example a compact file the arr grabbed itself on a live-action
  title, without turning a guard off for the whole library. On Why not, the title page's
  Diagnostics and a new To fix section, **Held by the upgrade search's guards** (each held target with every guard's
  reason, read from `sweep-preview.json`), whose bar has **Allow upgrades for the ticked…** (25 a press).
  An amber confirm names the files and the guards; only `sweep-meta.json` changes, journaled, refused while the
  upgrade search runs. The release ends by itself once the title's files change (an upgrade or a new hand-pick is
  guarded again); **Hold again** ends it sooner. `sweep-preview.json`'s held rows now list every guard and the file
  names (no folder).
- A CLI sweep that runs past a day no longer drops a lane whose daily share was spent: its targets wait and come back
  when the 24-hour window frees a search.
- Plan lists the files a change would demote (`FILES DEMOTED`). It scores every file the last audit saw under
  today's formats and scores and under the planned ones; a file that would drop into an upgrade target (under its
  profile's until score, under a rank it was at or over, or to one upgrade step under a rank so a bare release of
  that rank now replaces it) is counted by cause: a format that matches it
  differently, a group moved rank, a score override, a title moving profile, a rank's score. `apply` refuses such a
  plan without `--confirm-demotions`, and so it does when the check couldn't run (no audit yet). On the page the
  list sits on Changes and Apply's confirm turns red with its own tick box. A Tigole encode at 3,760 that a data
  change would score 650 is now said before the apply, not found after the upgrade search replaced it.

**Scoring fixes (data version 2026.12.19)**
- A UTR re-post that names its encoder the way QxR does, "(1080p Bluray x265 … Tigole) [UTR]", scores as that
  encoder's rank again, not as x265 fallback (650). Before, a Tigole encode grabbed at 3,760 later scored 650, so any
  bigger x264 release replaced it. Any other UTR title ("… Tigole-UTR", a REUP) stays fallback. A file renamed by the
  naming fix ("… [Bluray-1080p][x265]-UTR.mkv") scores from its scene name the same way, and one with no scene name
  stays fallback. A re-post from an encoder whose rank takes only one source (Sartre, PiRaTeS, HONE beside the
  untouched HEVC format) stays fallback, so no re-post is left with no rank.
  A title word that is also an encoder's name ("A Ghost Story", "Kung Fu Panda") no longer counts as that encoder,
  so such a re-post keeps x265 Bluray source, and an owner's rank move into a split list (QxR) never leaves it with
  no rank.
- Extras (block) no longer refuses a movie that comes with its extras: "Extras" after the resolution
  ("… AAC 5.1 Extras QxR"), right before QxR's quality brackets ("Remastered Extras (1080p BluRay x265 …) [QxR]"),
  or anywhere in a QxR title as Radarr stores it with the brackets dropped ("Enemy Mine 1985 Extras 1080p BluRay x265
  … r00t QxR"). An extras-only release ("Movie.2013.Extras.1080p…") and a bonus disc still block, Bonus Disc, Special
  Features and Featurettes after the resolution included. A bare "Bonus" no longer blocks; Bonus Disc, Features,
  Material or Content does.
- Foreign dub (RU/UA) needs a Cyrillic word (two letters together), not one stylized letter: "HOMЯ" in an episode
  title no longer scores -10000. It and Audio description no longer match a legacy-labelled file, as the dual-audio
  guards already didn't (a -10000 on top of a legacy label made the upgrade search pick it first).
- Audio description reads "DVS" only after the year or the episode tag, so a title such as "DVS Skate More" isn't
  refused.
- Efficient refuses AI upscales and extra-language dual audio in full (-10000 on Efficient copies). Efficient stops at
  2200, so their usual -2000 and -3000 left a release at +200 or -800, above the -1000 minimum, and the arr took one
  when nothing better was on offer. Standard keeps -2000 and -3000. The next plan lists the two score changes on each
  Efficient profile.
- Smaller: HLG counts as HDR in the 1080p HDR block; "SBS" counts as 3D only as a 3D tag (H-SBS, Half SBS, Full SBS)
  or on a Bluray release, not as a broadcaster's name; "Hybrid" and "Extended" earn the edition bonus only after the
  year or episode tag, not as title words; the anime pack's ZigZag rule matched "-ZigZab" and a stray control
  character, now "-ZigZag".
- Two groups move after a bitrate review: YAWNTiC goes from Tier 6 to Tier 5 (its encodes match Tier 5's bitrate and
  keep the source audio; still under the until line, so the upgrade search still replaces them with QxR or better), and
  Telly goes from the LQ block (-10,000) to the last-resort LQ groups (-25), like FGT and LAMA, which are listed for the
  same reason (retagging): a Telly release can be taken again when nothing else is on offer.
- A new install starts with `sweep.max_searches_per_day: 150` (the example config), so a first backlog of thousands of
  upgrade targets clears over weeks instead of asking every indexer thousands of times a day. Existing configs keep
  what they have; Settings → Schedule → Upgrade search (Pace) changes it.

**Size and repacks (data version 2026.12.20, backlog 22-27)**
- Season packs are scored by what a season could hold. Sonarr hands a custom format the pack's whole size, never
  per episode, so the bands assume 6 to 24 episodes: a one-season x264 Bluray pack keeps +90 up to 144 GiB (24
  episodes at 6 GiB), gets +20 up to 216 GiB (24 at 9 GiB) and -30 past it. A multi-season pack (S01-S03, Complete
  Series) keeps +90 up to 144 GiB and gets no band past it. Releases only: no file you own scores differently.
- A big x264 WEBRip from a group the ranks don't know gets a lift of 900 (movies over 7 GiB, episodes 3-12 GiB, not
  Hulu), like the WEB-DL lift (1000) but under it: over Tier 8 compact x265, under every listed x264 group. Before it
  scored 0 and lost to a 1.4 GiB compact encode. Releases only; the file it becomes scores Large x264, so it is
  never grabbed again.
- A second size step past "too big": an x264 Bluray release over 30 GiB (episodes over 13 GiB) scores -60, not -30,
  so a 40 GiB copy no longer ties a 25 GiB one of the same tier. Releases only, never a repack or a multi-episode
  release; no file you own scores differently. Ties left inside one band go to the quality's preferred size
  (docs/profiles.md, the suggested Bluray-1080p preferred).
- A listed x264 repack file that names an edition (a DON Director's Cut REPACK) keeps its score: a Tier 7 x265
  release replaces it only when it names the same edition, as in 1.1.0 (a release without the edition is often
  another cut).
- The Recyclarr, Configarr and Profilarr exports in `dist/` import with upgrades off in every profile (they turned
  them on before): they can't carry the two-round rollout or the FILES DEMOTED list, so a sync could start upgrades
  at once. The note at the top of each file says to check the new scores first, then turn upgrades on (never on
  Keep).
- Docs (backlog 22): docs/profiles.md says what can see a title's runtime: a custom format can't (Radarr and Sonarr
  pass it the release's size, a pack's whole size), a quality size can (MB per minute times the runtime, a pack per
  episode), and Optimizearr's relabel-lo and relabel-hq can on files you own; and why a quality's `min` is a floor
  (the size floor's 10 MB per minute), never a way to reject starved x264: it would reject the smaller x265 first.

**Pages reload themselves when they go stale (with the script)**
- A page now reloads itself once what it shows has changed (a job finished, the queue or the config moved), keeping
  its address, anchor, scroll position and the folds you opened. Changes said "this page refreshes every 5 s" while a
  plan or an Apply ran but only showed a quiet **Updated: reload** link beside the heading, often off screen. It now
  says "this page reloads when it is done", and does.
- It doesn't reload while that would lose something of yours (a field you changed, an open dialog, menu or pop-up, a
  message with Undo, a button still sending, selected text, the cursor in a text box): the **Updated: reload** link
  shows beside the heading and beside the running line instead, and the page reloads once that is over. A page that
  answered a form you sent only shows the link; reloading it would send the form again.
- A tab in the background reloads when you come back to it. One reload per change; a page that keeps changing reloads
  more slowly, down to once a minute. **Stop auto-refresh** shows with script on too and stops it.
- Backups' "a backup is being taken: refresh in a minute" and To fix's "reload in a minute" now fill in by themselves,
  with script on or off.

**Titles by style (backlog 45)**
- A title page offers **Stage: style <name>** for each of its library's own styles, beside Keep this copy and
  Efficient, and **Stage: Standard** for a title held in Keep, Efficient or a style: the overlay lists only add, so
  this is the page's way back to the library's own ladder. To fix's bars have **Stage selected: style <name>** too.
- To fix → Held by the upgrade search's guards: a row that looks intentional (a hand-picked file, a compact
  collection) says so and offers one Stage: Keep this copy for a hand-picked file; for a compact collection a style
  of yours built from Efficient, else Efficient. Every one of these only stages (the pending `overlay.json`); nothing
  moves until you plan and Apply.

**Preferences (backlog 44)**
- A new page, **Preferences** (Ranks and profiles in the sidebar), shows your taste in plain words, one Managed
  library at a time: the ladder best first with the until line across it and what you changed (a rank placed at the
  top or level with another, a score of your own, your own ranks), each x265 rank's **Place** (the same staging as
  Organize), the lists titles can follow (Standard, Keep, Efficient, Lossless, your styles) with what each does, where
  its upgrades stop and how many titles are in it, and the upgrade search's guards, on or off (shown, never switched
  here). It only reads; a Place waits on Changes like every staged change.
- On a phone, Preferences' ladder and lists are one card per row, each rank's Place under it; the wide table had put
  the Place picker and button off the right edge.
- Long lists with the page script (Upgrades' flagged titles, Space hogs): the row count and **Show every row** sat on
  top of the first row, and on a phone the count read one letter a line. The toolbar now sits above the list, and
  Show every row shows only while the list is drawn a screen at a time.

**Setup wizard presets (backlog 37)**
- On a new setup, the wizard's step 3 starts with three presets, each listing what it sets: **Smallest good files**
  (today's default: x265 first, until x265 QxR at 3,700, lossless audio kept, language guards on), **Keep big x264 /
  lossless** (the same, plus Keep this copy offered on every Managed library, not 4K; other x264 files, big ones
  too, are still replaced by x265 QxR or better until you keep the title, and the preset says so) and **Anime / foreign
  originals** (language guards on, Managed (anime) for each library whose name says anime). **Fill in this preset**
  only fills the step in; every choice can still be changed, and nothing is saved until Review's Save and its confirm
  page. A config that already has libraries keeps its choices: the presets aren't offered there.

**Your config, against this version (a review every install gets)**
- `doctor` ends with a review of your config (`instances.json`, `overlay.json`) and your live apps against what this
  version expects: the counts and each problem. `doctor --config-review` lists every finding, with why and where to
  change it. To fix → Suggestions has the same list, **Your config against this version**, each row with a pill
  (problem, worth a look, new option), the Settings field or config key to change, and Hide. It only reads, never
  changes the config and never alerts.
- What it finds: overlay.json choices for a variant the library doesn't list (the plan skips them), Keep, Efficient or
  Lossless copies named or held in the arr whose variant isn't listed, a guard of the upgrade search set to false,
  template blocks left from the example config (`_sab_example`), keys this version doesn't read, apps the arrs'
  connections or the appdata folders name but the config doesn't connect (SABnzbd, Prowlarr, Bazarr, Plex, ...),
  alerts that go nowhere but the page, a lane with no cap and no daily ceiling (with how many searches a day that
  allows), profiles holding many titles that nothing scores, variants on a Read only library, and options that are
  off until you set them. Names and keys only: never an address, a key or a password. `doctor` and the Config check
  write `state/config-review.json`.

**Titles turned off by mistake, and titles already done (To fix → Suggestions)**
- **Unmonitored but upgradable:** unmonitored titles and seasons whose files score 500 or more under their profile's
  until score, on a profile that upgrades. Each row says the score, the release group and how it was grabbed, and
  has **Monitor…**. Keep profiles, your Keep and Efficient lists, and compact groups you picked by hand are left out.
- **At your quality and still monitored:** monitored titles whose every file is at the until score and the quality
  cutoff, so nothing would replace them: movies, complete seasons (never a running series' last season) and ended
  series. Each row has **Unmonitor…**.
- **Monitor the ticked…** on those section bars: the bulk form of Monitor…, at most 25 a press, behind a red confirm
  that says monitoring turns the arr's own searching and the upgrade search on and how many titles may download.
  Undo: Unmonitor the ticked…. Report only refuses it. Unmonitor the ticked… keeps its cap of 10.
- Both lists come from the daily audit, which only reads (it adds the arr's grab history for the first list).

**Keep and Efficient on Radarr**
- A Radarr library can use the Keep and Efficient copies Sonarr has, so a movie (a hand-picked compact encode, a kids
  film) is settled without unmonitoring it. Add `"Keep", "Efficient"` to the library's `features.variants` (or tick
  them on Settings → Libraries); nothing changes until you do. The copies are built and scored as Sonarr's, and
  overlay.json's Radarr lists name movies by `tmdbId` (title and year as the fallback; `overlay-pin` fills it in).
  The lists only add, `Standard` is the way out, and an entry that no longer resolves stops every move out of Keep and
  Efficient, as on Sonarr. Stage: Keep this copy / Stage: Efficient, bulk staging, the watch-audit rules and Leaving
  Soon's Keep work for these libraries.
- With Lossless on too, the lists win: a movie named in Keep or Efficient goes there even with a lossless x264 file
  (and out of Lossless), and the Lossless moves never take a movie out of Keep or Efficient (docs/profiles.md).

**Efficient would refuse its own file (To fix → Problems)**
- Efficient scores AI upscales and extra-language dual audio at -10,000 (data 2026.12.19). A title in Efficient whose
  own file carries one scores about -7,800 on it, and while monitored the arr's RSS replaces it with almost anything.
  The daily audit now lists such titles (`state/efficient-refuse.json`, only reads); To fix shows the ones in
  Efficient, on your Efficient list or staged for it, each with **Stage: Keep this copy** (the bar: **Stage selected:
  Keep this copy**), plus the ones watch history suggests for Efficient as a heads-up.
- The title page, Changes' Keep / Efficient lists and the result of **Stage: Efficient** say so in amber, with **Stage
  Keep instead**. Staging Efficient is never refused. The plan names such titles it moves into Efficient.

**Your ladder, per library (Phase B)**
- The ladder's checks read each library's own scores: verify and plan compare the ranks where its score overrides
  put them (a rank scored into another's band is checked there), MeGusta and the compact ranks included, and the
  fallback (UTR) left out. A gap beside a rank only your `score_overrides` place is still your call, as before.
- Efficient follows the library's own Tier 7: its until score and its compact and MeGusta scores move with Tier 7's
  score there (2,200 on the shipped ladder), and a rank the library already scores higher keeps its score in the
  Efficient copy. Before, verify asked every Efficient copy for 2,200 and the plan pulled a higher MeGusta back down.
- Upgrades stop at QxR: the until score (`cutoffFormatScore`) drops from 5,600 to 3,700 on every scored profile of
  a Managed library on the shipped ladders (Radarr's and Sonarr's), unless the library sets its own
  `thresholds.cutoffFormatScore`. A file at QxR or better is kept (the arr and the upgrade search's cutoff lane leave
  it alone); everything under QxR still upgrades, and a missing title still takes the best release, Prof first. The
  plan shows it per profile (`cutoffFormatScore: 5600 -> 3700`) for you to read before Apply; no file scores lower,
  so FILES DEMOTED stays empty. LEGACY265 (5,600) stays over the line. To keep the old line in a library, set
  `"thresholds": {"cutoffFormatScore": 5600}` there. Ranks → Legacy labels' "never replaced" is now 3,700, and never
  lowers a label already over it.
- Place this version's x265 ranks in one library (`rank_places`): on Ranks → Organize each x265 rank row has Up,
  Down and Place, staged on Changes like any change. A place is "at the top" (over every rank and never under the
  library's until score: its files are never replaced, its releases are grabbed first), "with" another rank, or back
  to this version's place; the tool works out the score, so the ladder keeps its spacing. `what-if --place
  RANK=PLACE --library NAME` shows what would score differently and how many files reach the until score. A rank
  scored by hand (`score_overrides`) can't also be placed. Example: `config/examples/rank-places.json`.
- Styles of your own (`styles`, per Managed library): a profile copy beside Keep, Efficient and Lossless
  (`1080p · Cartoons`), built from Standard or Efficient with its own rank places, scores and until score, its titles
  listed in `overlay.json` under its name (the lists only add, as Keep's and Efficient's do). The plan creates and
  scores the copy, verify checks it, and the ladder's checks run on every style's scores; a style change that lowers
  files is listed under FILES DEMOTED. Examples: `config/examples/styles.json` and `styles.overlay.json`; docs/profiles.md.

**After the first 1.1.1 Apply on a real library (overnight review)**
- Organize and Profiles no longer say "The next Apply sets 3,700" after that Apply ran: an Apply that passes queues
  the Apps check too (with drift and the audit), and until it has read the profiles again both pages say the read is
  from before the last Apply.
- The upgrade search while it is turned off: the Status tile says off (or stopping while a run winds down), and the
  header says "Upgrade search: stopping", never "Searching for upgrades". Status' next step to turn it on says "when
  you're ready" and points to its preview.
- A Schedule-only save (turning a job or the upgrade search on or off) no longer marks Edits in Radarr or Sonarr out of
  date; a clean drift result stays current through the config check the save runs.
- To fix: Replaced with worse no longer asks to tick a Keep profile for a Read only library; a replacement that only
  lost to a legacy import label is filed as fine (no real downgrade), not counted as a problem; the same health
  message in several apps (a paused download client) is one group row; Held by the upgrade search's guards and the
  monitor lists say "Showing the first 300 of N" when they are cut (the blocked titles first); "The plan must be
  applied first" shows only while something waits; a collective language tag such as `cpe` is said in words; an Audio
  language row says why its button takes fewer files than the row lists.
- Preferences lists a Keep, Efficient or Lossless copy that holds titles but isn't in the library's per-title copies,
  and each other base profile with titles as its own row; the count is "titles with a file".
- A Keep title's page shows no "upgrade until" goal and no "not at target yet" on its episodes.
- The setup wizard: a preset picked and Next pressed is filled in (step 3 shows what it set), not dropped; the anime
  preset says when no library is named anime.
- The sidebar's disk line and Status' Disk tile read one value. The config review says "no daily cap set", not
  "(null)".
- After an update (a new image or new rank data), Changes no longer shows "Applied and checked · The config check
  passed" for the plan applied before it: the plan is out of date until it is run again, as the sidebar and the
  config check already said.
- A qBittorrent job that stops because qBittorrent doesn't answer names qBittorrent ("qBittorrent took too long to
  answer"), not "It took too long to answer". A Radarr health message sent as its untranslated key
  (`DownloadClientStatusCheckAllClientMessage`) reads as Sonarr's words and joins the same group row.
- The config review no longer says Prowlarr isn't connected when a local or SSH connection already reads it from its
  appdata folder.

## Version 1.1.0 (2026-12-19)

The page gets a small first-party script: quicker lists, live updates, actions in place and a few power tools. Every
page still works fully with script off, and every write still goes through its gate on the server. Also a state
database, faster pages, a stricter check on confirmed writes, new scoring (data version 2026.12.18), and the two big
files split into parts. No new kind of write to an arr or a client, and nothing turns itself on. Two existing
writes reach further, by the owner's approval: `relabel-hq` and `relabel-lo` (under Scoring), and **Search now** can
also search one season or one episode in place. Queue cleaning's "not an upgrade" hold is now per library.

**The page script (works without it)**
- The page now loads one small script of its own, served from the container (Preact 11.3.0 and htm 3.1.1, vendored
  with their licenses; their hashes are pinned in `ui/js/vendor/MANIFEST.json`). No CDN, no build step, nothing from
  Node in the image.
- A page with the script gets its own security header: scripts from the page only, no inline script, no eval,
  Trusted Types on. Pages without it (confirm pages, login, password and setup-code pages, a secret shown once) keep
  the old script-free header.
- The script may send only a short fixed list of requests in place (`JS_POSTS`); any other request from script is
  refused, and a confirmed write (a confirm page's button, a danger tick box) never comes from script.
- Without the script every page works as in 1.0.10, and the release check runs every page both ways.

**Live updates (with the script)**
- The sidebar badges, the running pill and Tasks' Running and queued list stay current (a small read every few
  seconds, paused while the tab is hidden), instead of the whole page reloading.
- When a page's own data changes, a quiet **Updated: reload** link appears beside its heading. Pages never reload on
  their own, except the Working… page once its result is in.
- Logs follow new lines as they arrive (secrets hidden as on the log page; at most 8 open at once, 2 per address).
- With script off, pages keep their timed refresh as before.

**Fewer page loads (with the script)**
- Hide / Show again on To fix (with its Undo), Run now on Tasks, Stop on the upgrade search, Up/Down (and a legacy label's Place) on Ranks →
  Organize and the Changes staging buttons work in place, with a short message on the page. Each keeps its own check,
  cap and journal on the server.
- More buttons work in place too: Place for your own ranks on Organize, Hide selected and Stage selected on To fix
  and Upgrades, a review card's Hide, Setup's Hide and "No thanks", Run all and Check again, Keep all formats, and the
  Score override and Decision forms on Changes.
- **Search now** works in place, and so do **Search season N** and an episode's **Search now**. They have their own
  route that takes one title, one season or one episode in one library. It runs the same checks, limits and journal
  as before. This is the one in-place button that sends something to Radarr or Sonarr.
- **Use the recommendations** on Changes works in place too. A message says how many choices it staged.
- On Organize, a legacy label's **Up** and **Down** move it one place from where it sits now, like your own ranks'
  do. Pressing Up twice in place moves it twice, with no reload in between.
- Interactive Search shows its progress in the button.
- Settings → Schedule shows when a job would run as you type its time; Profiles' size fields say when min,
  preferred and max are out of order; number fields show their limits under the field.
- An in-page confirm dialog is built but **off** (`service.confirm_dialog`): it is for HTTPS or localhost only and
  waits for a check in Chrome, Firefox and Safari. It needs `service.fetch_metadata_gate: "enforce"` too: the config
  check refuses it without, and Settings → General says so while it is on.
- A Search now that is still running after two seconds says it is on its way, not that it was sent: the link shows
  the result once it is in.

**Power features (with the script)**
- **Drag to rank** on Ranks → Organize, by mouse, finger or keyboard, with the new score and the files below each
  cutoff shown while you drag. A drop picks the place; you still press Place.
- **Jump to** in the header: page names and titles as you type; a pasted release name offers Explain. The box says
  "Jump to a page or title", with a `/` hint on a wide screen, and Help points to `?` for the keys.
- **Keys**: `/` goes to Find and `?` lists the keys. On To fix, `j`/`k` move between rows, `o` opens the title and
  `e` Explain; `s` and `h` move to the row's Search or Hide button for you to press.
- **Trends**: values under the pointer, and a larger chart with lines you can turn on and off.
- **What if** preview on Ranks, answered in place.
- **Long lists** (Storage's space hogs, Upgrades) draw only the rows on screen, with a filter and a **Show every row**
  button.
- Trends' chart has a key: each library's button shows its line's color and dash. The chart has its top and bottom
  values, its first and last day and a caption saying what it plots, and it uses the card's full width.
- What if has one name and one **Show** button on both tabs, its longer notes under **More about this**, and an
  example of an answer.
- Ranks → Organize: a rank's name links to its groups, so the rows lose their repeated link. With script a row's
  place list and Place fold into one **Place ▾**. Each cutoff line runs unbroken across its row.

**Faster pages**
- The To fix list, the problem count and the sidebar are worked out once per change, not on every request, and an
  unchanged Status, To fix or Changes page is answered from the browser's copy. On a large demo library the main
  pages load two to three times faster.
- Jobs start in about 0.08 s instead of 0.3 s: the tool's code is compiled once, when the image is built.

**Setup and help**
- **Your formats and the ladder** (`/wizard?map=1`, linked from the wizard's last page): for each library, what the
  plan will do with every format it already has (kept, replaced, renamed, held, deleted), what the ladder adds and
  which profiles get Upgrades Allowed. Read only; each row links to the control that changes it.
- **Room for your own formats** on Profiles: how many points your own formats may add in each Managed library (20 on
  Radarr, 40 on Sonarr), which formats use it, and a plain warning when they go past it. Read only.
- `doctor` and `verify` warn too when a Managed library's own formats go past that room and some of them are only in
  the arr: the library, the room, the total and each format, one a line, and what to do. Neither fails for it.
- Setup's checklist links **Your formats and the ladder** once a library is Managed. The line isn't a step: the
  count of steps done stays the same.
- **HTTPS**: a new guide ([docs/https.md](docs/https.md)) for SWAG, Nginx Proxy Manager, Caddy and Traefik, and a
  quiet line on Settings → General when the page is opened over plain HTTP from another machine.
- Docs: "What the page script adds" on the page guide (drag to rank, Jump to, keys, live updates, long lists), a
  "The state database" section in docs/safety.md (what it holds, `db-backups/`, local storage, turning it off with
  `OPTIMIZEARR_STATE_DB=0`), and the page guide's notes on `service.exec_prefix` and `service.ui_theme`.

**Safety**
- **A person pressed this.** When the browser sends Fetch Metadata (HTTPS and localhost), a confirmed write that
  wasn't a person's own press is written to the service log. `service.fetch_metadata_gate: "enforce"` refuses it
  instead; `"report"` is the default until the three-browser check. Requests without Fetch Metadata (plain HTTP on
  the LAN, curl) work as before.
- The big confirms need their confirm page: Apply, a Settings save with a danger tick box, Remove a saved key, the
  viewer token and password, and a webhook's Rotate and Remove. Each confirm page carries a single-use token (kept
  in memory, good for 10 minutes, for that login and exactly what the page shows), so `confirmed=1` alone from a
  script no longer writes. Pressing the buttons works as before.
- Mute, Discard, your own ranks, Stop checking, Roll back and the wizard's Save stay one step. Both lists are in
  docs/write-gates.md.
- The About page, which has the support bundle's form, loads no script.
- What if's live preview on Ranks is limited to one at a time and about 30 a minute for each login. Past it the
  preview says "Busy, try again in a moment."
- Run now in place is only for the read-only checks. Detect deletions (it asks the arrs to refresh), backup, posters
  and profile templates keep their Run now as a page load.
- A slow button's result goes only to the owner's login, never to a visitor with no login.
- Behind a trusted reverse proxy, the live log's 2-per-address limit counts each browser, not the proxy.
- Open live logs no longer use up the page's own connection limits, so pages and in-place buttons stay quick behind
  a proxy. Live logs have their own limits: 2 per browser, 4 through one proxy, 8 in all.
- With a settings file that isn't valid JSON, a second copy of the service now checks for the first one before
  anything else. It no longer removes the first one's sweep stop file or its unfinished saves.
- A bearer token can no longer reach Apps' Recommendations Hide, Log out everywhere or To fix's Hide selected. They
  take a same-origin press only, like the other page writes.
- Safe mode leaves the sweep stop file and unfinished `.tmp` saves alone.
- Two pages drawing Changes, Activity or /api/backups at once no longer fail with an error page.
- A page answered "unchanged" always repeats the security header it was first sent with.
- Queue cleaning holds its "not an upgrade" removals per library. A library the last Edits in Radarr or Sonarr check
  found edits in, couldn't reach, had its key refused or didn't check keeps its own. A library that check found clean
  isn't held, even when another library is.
  A check that crashed, timed out, was stopped or couldn't start holds every library. Before, only a check that found
  edits held them, and it held every library.
  The Queue page says why, one line per library.
- The Edits in Radarr or Sonarr check says a refused key apart from an app that's down: "configured, but its key was
  refused (not reachable)".
- With the confirm dialog on, a press whose answer isn't a confirm page (the login has ended, Report only, safe mode,
  too many presses, a refusal) shows a short page in the box. It says what happened and "Nothing was done", with a
  link that opens in the whole tab. The login page is never shown in the box.
- A button is sent in place only when its real fields, read as the browser reads them, fit the server's check.
  Setup's Stage it card on Changes was marked in place and then refused: it posts as a page again. Settings →
  Schedule's Run these now (read-only checks) works in place.
- A slow button that is still running is never pushed out of the result list by newer presses. With 20 running, a
  new press is refused and nothing is sent.
- A copy missing one of the page script's files loads no script, so its pages keep their timed refresh.
- A Git clone with Windows line ends starts: `.gitattributes` keeps text files LF, and the parts check reads CRLF as
  LF.

**State database**
- A SQLite file in the state folder (`optimizearr.db`, standard library `sqlite3`) holds the journals, the Trends
  history and Find's title index (FTS5 when the SQLite build has it). The big audit snapshots stay in their files.
- On the first start the existing files are copied in once. The files are kept, and every writer still writes them
  first, so going back to 1.0.10 loses nothing.
- Pages read the database and fall back to the files. If the database can't be opened, everything works as in
  1.0.10.
- On a network share where SQLite's WAL mode can't be set, it uses the slower DELETE mode, and System → About says
  that local storage is recommended for `/config/state`.
- Each night a copy is made with SQLite's backup function in `state/db-backups/` (the newest 3 are kept), so a file
  backup of `/config` always holds a consistent copy.
- A busy database at start is no longer taken for a network share: that read uses the files, and WAL mode stays.
- The rows of a journal whose file is gone are dropped once they are past 60 days (a backup folder's journal, for
  example).
- On a share without WAL, each new page request no longer tries WAL again (each try could wait 5 seconds).
- Find no longer shows an older audit's titles after two audits finish close together.
- A journal file replaced by a shorter copy is copied in again in one step, so a page never reads it as empty.
- A slow first open of the database no longer holds up other pages.
- The old snapshot rows an earlier 1.1.0 build stored are removed at start, before the page comes up.

**Quicker pages with script on (everything still works with it off)**
- Typing in a list's filter box hides the rows that don't match at once. Enter still asks the server.
- A column heading's sort link reorders a fully loaded table in place, and the address keeps the server's sort.
- A list's selects (Library, Show, Order) open the chosen view at once.
- A pressed button says "Working…", and a second press of the same form is ignored for a few seconds.
- The bulk bar counts what is ticked ("3 selected · 12.4 GB · cap 10"), ticks a run of rows with Shift-click,
  stops at the bar's cap, and pauses a button whose own cap is lower. The server checks every cap again.
- Settings and the setup wizard ask before you leave with a change you haven't saved.
- Esc and a click outside close a row's More menu, the phone menu and About this page.
- A closed result message stays closed after a reload.
- Copy buttons beside the commands to paste and the full paths.
- A Full width switch in the header (the Settings → General choice, a cookie for this browser).
- A theme switch in the header (dark, light, follow the browser, Settings' theme). It is a cookie for this browser
  only, and works with script off too. Settings' theme clears the cookie, so the browser follows Settings → General
  again.
- The theme switch shows on phones too.
- The theme switch has its own icon for each state. Settings' theme is a screen with a gear, no longer the sliders
  of Changes.
- Settings → General says when this browser uses its own theme from the header switch, and which one.
- A viewer login can use the theme switch and Full width. Each changes only that viewer's own browser.
- The theme switch no longer carries a refused address back into the page (a log page opened with a bad job name).
- Add a notification target sends only the fields of the type you picked.
- Hide selected and Stage selected sent in place send every ticked row, not only the last one. The rows leave the
  list only when the server says it hid all of them.
- The button you pressed is always sent with its own choice (Hide for good, Stage as Efficient), on every browser. A
  browser that can't say which button was pressed posts the form as a page.
- A ticked row the filter hides is never sent. The bar's count says how many it left out.
- Organize: after a legacy label's Up or Down, its Up and Down wait for a reload, so a second press can't stage the same
  place twice.
- Long lists (Space hogs, Upgrades) no longer go blank on every other scroll.
- The Logs page's find box no longer says "Showing 0 of 0 rows".
- An expired login says "Your login has ended. Reload the page to log in again." on an in-place button, the header's
  switches, the live log and beside the heading, in place of silence or "HTTP 401".
- The confirm dialog gives the focus back to the button when it closes. Escape closes an open dialog, not a row menu
  behind it. The To fix keys open a row's More menu the same way a press does.
- Toasts stay while the pointer is over them or the focus is in them, and the first one is read out.
- Jump to: an entry held down a moment still opens.
- Interactive Search's button works again after 3 minutes if its page never came.
- Tasks: a running job's time counts from the server's own count, so a browser clock that is off can't skew it.
- A sort in the page orders a When column by the time itself: "5 days ago" no longer comes before "12 min ago".
  Time cells carry their exact time for this, and dates sort by the whole date.
- A cell counts as a number only when the whole cell is one ("12 GB", "−100", "12%"). One word such as "new" in a
  score column no longer turns the column into a text sort: the numbers sort by value and the word goes after them.
- A sort keeps the words typed in the filter box in the address, so a reload shows the same rows.
- The bulk bar's cap counts only the ticks a press would send, not ticks the filter hides.
- Shift-click after a sort in the page ticks the rows between the two in the order shown.
- A review card's Hide 30 days stays off after it worked, so a second press can't hide it again.
- Interactive Search's button keeps its own count for the whole search. A second press of an in-place button keeps
  its "Working…" until its own answer.
- The keys do nothing while a dialog is open, and Escape closes the confirm dialog with a To fix row focused.
- After an in-place Hide, the To fix keys go on from the next row, never from the row that left the list.
- Jump to: a list just drawn has nothing picked, so Enter sends the box as typed. Leaving the box and coming back at
  once keeps the list open.
- The Working… page keeps "Done: opening the result…" while the result loads.
- The live log clears its stop words when lines come again, stops trying after the login ends, and no longer starts
  with a blank line after old lines leave.
- A link whose #fragment isn't valid no longer stops a long list's search box from starting.

**Polish**

<details>
<summary>More small fixes</summary>

- Storage's Space hogs table fits its card on a desktop with the Stage: Efficient column (the buttons were cut at the
  card's edge). What Efficient does is in About this list, not a line of its own above the table.
- Profiles' Language field says what Apply sets one profile a line. Ranks keeps room for the groups when a library has
  three copies' columns. Mis-scored files' Open the title → fits its column. Wanted's Cutoff unmet note is two lines.
- Apps no longer fails to show when a stored library address isn't text.
- After the update, drift and the setup wizard's map say "new formats in this update rely on the file marker" for a
  library whose rollout finished long ago, as verify does, not "rollout round 2 pending".
- A refused key names the library's app ("Radarr refused the key … copy it again from Radarr"). A key test with no
  app yet says "Radarr or Sonarr", not "an app". A few help texts and the path_map message read right again.
- Pages that joined facts with "; " now show one fact a line, as lines, lists or sentences, on every
  page (To fix areas, Profiles, Changes, Upgrades, Settings tabs, Tasks, Apps, Queue, Setup and the rest). On the
  demos that is 334 joins to none on the normal demo and 883 to none on the big one. Machine text shown as it is
  (in code, and the plan's own text) keeps its own words. A fix row's detail, a search reason and a plan change of
  several parts show one part a line, while the reports keep their own text.
- Storage: when no row on the view has a Stage: Efficient button, the fold says "Why no row here has a Stage: Efficient
  button" (each library's reason and link stay inside), not "Why rows in radarr and sonarr-4k…".
- Pages say Radarr/Sonarr or Radarr and Sonarr, never "the arr" or "the arrs" (job names and the
  glossary term "Arr" stay). "Written" and "writes" become "changed" and "changes" in page text, so the Activity tab
  is "Done by jobs". "What to do:" is said once per To fix section. Sentences that joined facts with "; " are split
  on Indexers, Media servers, Upgrade search, About, Help and the Trends footnote. The Media servers, Upgrade search and Indexers
  headlines are one fact a line.
- Setup gives the steps it doesn't count two names. "Optional" is a step any server may skip (phone alerts).
  "Not needed here" is a step this server doesn't need (private trackers with no torrent client, the safety checks
  on a static connection, the naming fix and x264 while no library is Managed). Each has its own pill, its own
  line under the count and its own fold. "N of M steps done" counts neither.
- The recommended choice on Changes says "(recommended)" in its words, not a ✓ that reads as already picked.
- Changes has one pair of names for formats of yours the plan takes over: Let the tool take it over (recommended) and
  Keep mine separate. The buttons, the prose and the formats map use the same words.
- One name each: Upgrades says "replaced with worse" (not "downgrades"), Status' button says "Check for edits in
  Radarr or Sonarr", and the Activity tab is "Done by jobs". The loop card's next step names Stop skipping.
- Profiles' Used, Left and over are in points. Storage says how many of its files are in Read only libraries, which
  Trends doesn't count.
- Plain phrases on first use: cutoff unmet, strike, propers and repacks, writers, "takes only renames", a bold score
  in the ladder, a size rule. Long chained sentences on Profiles, Upgrades, Wanted, the mover note and Status are one
  fact a line.
- A bulk bar's buttons stay readable before a row is ticked, and a filter's selected segment is clearly marked.
- Light theme: card edges stand out from the page.
- "Read only" names one thing, a library's mode (written the same way everywhere, like "Report only"). A job, command,
  page or key that doesn't write now says it only reads, its badge says "Only reads", and the viewer login is no
  longer called read-only.
- Status' Tasks tile says "N with findings" when jobs found something, as Tasks does, instead of "all OK".
- Upgrade search's kinds table says it counts titles in the 24 h before the search report. When Status' "N searches in
  24 h" differs, a line under it says why.
- Status tiles: at most four a row on a wide screen, and the line under a value wraps instead of being cut. The tiles
  and Problems' tiles share one grid, so a last row of fewer tiles lines up with the row above and leaves no hole.
- To fix: a row's rank picker no longer covers the row's text. The sticky Hide selected bar has an edge. With script
  it waits at the end of its list until a row is ticked.
- To fix on a wide screen folds the filter, sort and Check all again behind "Filter, sort and checks", as on a phone.
- Run now, Check again and Wanted's Check again look like buttons.
- Phone: the Status card is left-aligned, with Hide beside Next step. Row tick boxes, the Storage pager, the drag grip
  and Run now are at least 40 px to tap.
- The header's Full width is on every page, About and the setup wizard's formats map too, and works with script
  off. The page head is one height on every tab, so a page no longer jumps when you switch tabs.
- Phone: the running pill is a dot beside Find, and a page's head buttons stay on one row that scrolls. Settings'
  tabs scroll in one row too.
- A path's Copy button sits on the path's line.
- Queue: a row's state and buttons line up at the top, the release name wraps instead of being cut, the Fake row's
  buttons stay on one line, and the ⓘ button says Explain.
- Short label columns (Upgrade search's kinds, rank names, Profiles' Set by Optimizearr, episode titles) no longer
  wrap a word or two a line.
- Every fold heading has one look: plain text with its arrow, never blue or underlined like a link. Folds have one
  spacing and one left edge, in a card and on Profiles, Activity, Settings → Rules and Settings → General.
- Keys: the Test button sits under a key's state, not in the middle of it.
- The formats-and-ladder map says once, at the top, when the plan is older than the map, with a link to make a new
  plan. Its heading matches the links to it, and the plan time is in the page's usual date style.
- One name for titles replaced with worse or swapped back and forth, on To fix, Status, Upgrades, Help and the docs.
  Queue's Grab loops are said apart: a download grabbed again and again that never imports.
- Changes: the answer says how many changes Apply makes, then your staged changes apart. The own-formats note no
  longer says "doing nothing is the usual choice"; the map uses the buttons' words.
- Profiles: a fold under the quality profile table says what each column means, with points as the unit. Size
  suggestions use one unit a line (GB, no GiB).
- Ranks opens on three short lines ("Higher rows win"); the notes on one library and Organize are in How to read
  the ladder.
- Stop upgrade search says first that it is a pause that starts again after the nightly config check.
- Tasks says what jobs on, All, Writers, Off and the Run all number count, and that the Run all time is an estimate.
- Settings: Static, Local and the appdata folder each get a short line; the safety checks are one fact a line;
  Folder paths is a short label; Rules says what the mover and mover.py are.
- Smaller fixes: To fix's Queue link says See it on Queue; Wanted says "No missing titles in …" and heads its date
  column "release or air date"; Activity log's All changes and Done by jobs, with empty kinds in one line; LQ said in
  full on new groups; Storage's run time and GB per hour headings; what RSS and "backed off" mean on Indexers;
  "Read only" capitalized as a status word.
- Organize: the line where upgrades stop after the next Apply is a dashed line with an "after Apply" pill, not text
  on stripes.
- A time like "2 h ago" never breaks between the number and its unit.
- The page head's buttons fit inside the head band, lined up with the links beside them.
- Phone: a strip that scrolls sideways fades clearly at its edge, also when the browser asks for less motion. Report
  only's "?" stays on its line, the Storage pager is one row, To fix puts "checked …" under a section's title,
  Profiles' library chips give their change pill room, and Trends' chart toggles are one scrolling row each.
- Sortable column headings have one look everywhere (gray, the sorted one with its arrow), and Profiles' column heads
  no longer look like links. A phone's Sort row marks "Default" when no column is sorted.
- "Keep this fixed" is the size of the row's other actions, and Changes' format rows put their buttons at the top
  like Queue's.
- Activity shows a run's result in the Result column. Jump to's list is as wide as its box. Settings → General's
  update check has its help right under the switch.
- Trends' chart: its key names only lines it draws, and a library with no data for that chart is said under the key
  ("No data yet"), never drawn as 0. The middle grid
  line has its value, and each line has its own dash pattern, so lines don't rely on color alone.
- The sticky page head is solid: text scrolled under it no longer shows through.
- Organize: the row you drag is lifted, not dimmed.
- Space hogs' table fits its card when its rows have Stage: Efficient buttons.
- README screenshots are taken with the page script started, without the empty strip on the right, with the
  sidebar's names on one line. The Organize drag and Trends chart shots show the drag and the pointer's values.
- Status' Tasks tile names whole jobs and counts the rest ("+6 more"), never a name cut short. "N with findings" is
  amber, like Apps' "to look at".
- The header's theme switch says what it is: "Theme: Dark", or "Theme: Dark (Settings)" while it follows Settings.
- Phone: the running dot is green and round while the upgrade search runs, blue and a triangle while a job runs, and
  a screen reader hears its name. The About this page "i" has no ring until it has focus.
- To fix: every section says "checked … Check again" at the right of its heading. "What to do" has one look, and
  Select all in this section is a line of its own.
- The formats-and-ladder map lists the formats the plan changes first and folds the ones it leaves alone under a
  count. A score that is the same in every profile is said once. The browser tab has the page's heading.
- Profiles: one fold for the room for your own formats, and how staging works is inside Stage a profile setting.
- Tasks: a job is three lines: its name, one line of what it does, then More, its log and Schedule.
- Settings → Rules → Torrent jobs reads in short lines, with the mover script case under More about this.
- What if says "Read only: nothing is changed." on the What if tab and in Ranks' card alike.
- Media servers: the Plex (and Jellyfin / Emby) date fix card is an ordinary left-aligned card, without the empty
  circle that looked like a stuck spinner. Its off button is solid, not dashed.
- To fix: a "What to do" box folded by Read more shows whole lines only.
- Title pages: the title keeps its space when the head buttons wrap. Interactive Search looks like its neighbors.
- Organize: the rows you can move are as tall as the others, with their buttons on the name's line. A long name wraps
  beside the drag grip.
- Small alignment fixes: Schedule's "recommended" pill, a Suggestions row with a rank list, the score range on
  Templates, the Queue's head row at middle widths, a phone's Setup next step and the "i" beside a phone page title.
- To fix: a group's What to do in the middle of a list is a sub-heading row, with Select all for that group at its
  right. A row's own What to do is as wide as the row, and row buttons sit on the title's line.
- Narrow columns: Queue's Why column is wider (a Fake row's Remove and blocklist… is under More). Upgrade search's
  kinds and daily limits, Profiles' "on Apply" and the title page's Files table no longer wrap a word a line.
- The formats map marks the Steps tab, says "Choose on Changes →" in each row, and lines up every library's table.
  A ladder format whose score changes no longer says "No change".
- Storage: the headline says one fact a line, the row button is "Stage: Efficient" (what it does is said once above
  the table), and its tabs look like every other page's. On a phone the Quality value lines up, and a library's name
  never breaks at its hyphen.
- Wanted: the headline comes first, the list switch and Sort share one row, and "No missing titles in …" is under
  the list.
- Phone: Sort rows scroll on one row with "Default" in the keys' size. Short head rows and Trends' toggles wrap
  instead of cutting a word. Queue's Needs you folds why a Usenet download has no Import….
- Profiles' top block is two plain sentences. Setup's summary is three lines with no step number
  ("9 of 10 steps done", "Next: Private trackers?", "1 step isn't needed on this server"), and the alerts step says
  optional once.
- One name each: **Keep it fixed** (the link on To fix and Apps matches the Settings switch), "Checked 3 min ago" on
  Wanted, "x265 rank" and "x264 rank" in Organize's Kind column.
- Units and plain words: Score columns on Storage, Upgrades and Organize say points, Ranks says "Scores are points" and
  what its bold scores mean, and Trends' chart axis says files. Trends says "Below your quality" (Radarr and Sonarr
  call it Cutoff unmet), the Status button and Activity tab say "Last night", the settings snapshot job and About's
  database line say what they are, and Queue explains a strike.
- Shorter text: the Schedule intro and the Folders card are short lines, the upgrade search says "off until you set a
  daily limit", the note under its table says why Status counts differently, and Changes' formats-of-yours sentence
  reads plainly.
- Activity's tab counts are the lines in the table under them (a run's writes count once), not the raw entries.
- Status' Apps tile says whole phrases and counts the rest ("+1 more"), never two cut phrases. A short name such as
  "Apps check" never breaks across a line.
- Tasks: "Findings" is amber, as Status says it, and the writers filter says "Writers: they change things".
- Changes: the recommended choice looks like the other button and sits beside it; "(recommended)" says which.
- Apps' summary card puts what to look at first and the Read only note after it.
- Templates: Stage is an outlined button, as on every other page. Staged pills have one look: "Staged:" in green.
- Settings → General: Report only has no "?" beside its own "What report only means" link.
- Trends' chart: sonarr-anime's line is slate, not a second blue. The libraries under the picker are a key, struck
  through when hidden. A line at 0 no longer sits on a grid line that reads as the axis. The free space sparkline
  above the chart is left out while the chart shows free space.
- Light theme: an amber pill's words ("after Apply", "needs setup") are darker, for contrast on their tint.
- Screenshots: a light shot's Settings shows the theme its header says. fix.png, organize-drag.png and
  trends-chart.png are framed to show whole rows and card edges.
- The "; " joins on Queue's Needs you, To fix's What to do,
  Organize's cutoff row, Storage's count line, the Plex/Jellyfin date fix notes and Settings' intros are lines or
  sentences. One name each: "Downloads that need you", "Edits in Radarr/Sonarr", "1 year" in Leaving Soon's rules,
  "Your formats and the ladder" on the wizard map. "the arr" says Radarr/Sonarr on Status, Queue, Wanted and
  Profiles. Profiles' own-formats block opens with its verdict and folds the long resolution advice. Changes says
  "a check of what was written" and "3 renamed". Indexers: one name for the priority button on Apps and Indexers, "Set priority to 50 (lowest)…", "queries (including RSS)", and the
  opening line leaves the numbers to the table. Activity's Type column says change and button, not write and command.
- Phone: a short tab row never breaks a word ("Step / s" on Setup). A fold title that wraps lines up under its first
  word. Tasks' filter is one row that scrolls. Organize's legacy rows keep Down and Place on their files line.
  Trends' metric buttons share one row and the library key sits closer.
- Phone: tick boxes are 24 px, and close link pairs ("log · schedule", "CSV · JSON") are taller to press.
- Light theme: an off switch has a darker outline, so its edge shows on white.
- The running dot on a phone is named with the same words as the header's pill.
- Small fixes: room around "season" and "to" between fields, the private-trackers button and link one size, About's
  tick label on one line, To fix's section pills one row while they stick, Apps' "1 note" a plain link, Copies side
  by side in a card without a column that said the same on every row, "Stage: x264 Tier 3" on Suggested ranks, no
  second "Staging changes nothing" line on Suggestions, and a gray "today" pill on Organize's cutoff that Apply moves.
- Screenshots: the phone shot is the page at 390 px, without a scroll bar strip on the right.
- Each count names what it counts. Changes' table says "2 profiles" and "1 delay profile". Profiles counts settings
  ("3 settings"), without the old rule about how Changes counts. Organize says how many staged changes are for its
  ladder.
- Activity's tabs are "All entries" and "Done by jobs": each number counts lines, and a line notes when Last night
  holds more kinds of line than All entries.
- Setup: the next step wears a dot, not its number. The steps not needed here are said to be outside the count, and
  the Done fold has no ✓ while a step is open. On Steps the wizard's staged-changes note is one quiet line.
- Trends' and Status' audit card says the library total once ("3 more libraries: …"). The Below your quality column
  says "nothing below your quality ✓".
- Mis-scored files' last card is "Also on To fix", and says each number once.
- Demo: the staged plan holds the profile settings Profiles lists, so the two pages agree.
- To fix: the What to do at a section's top is one tinted box everywhere, with no extra line over it. A group's
  link says "Select these 3", and the section's own link counts what it ticks ("Select all 4 in this section").
  4K HDR says "The arr counts this smaller video as 4K" once. Each row's own box has one right edge on every tab.
- One look for a button that is off: the Plex date fix card's is dashed like every other.
- Trends' metric picker is the segmented control other pick-one rows use, so its choices no longer look off.
- Page head buttons hold their icon and label in the middle of the box.
- Row buttons sit on the row's first line on Wanted, a series' episodes and Queue's other tables. Leaving Soon's tick
  boxes sit on the title's line.
- A series' episode rows are one line: quality, codec, size and score stay together, and Search is at the right.
- More room where columns were narrow: Profiles' headers and "on Apply · your settings ↓", a title's audio and its
  language on one line, Queue's Why (about 330 px at 1100 px wide, 290 at 1280).
- The Upgrades back-and-forth timeline lines up. Leaving Soon's "taken out of the collection" table is full width.
  Tasks' gray pill is the short "Only reads", on the job's name line. Why it only reads is the first line of More.
- Templates: Stage in a row is the size of Stage the group, and the TRaSH score keeps clear of the next column.
- Indexers: one recommended priority per indexer. A flagged health row whose indexer Set the suggested priorities…
  also sets names that number and links to it, instead of offering Set priority to 50 (lowest)…. Apps keeps its
  button.
- Tasks: a writer whose writing is off wears an outlined "Reports only for now", never "Only reads".
- To fix: Downloads that need you says how its count splits into Queue's groups ("3 under Needs you, 1 under Fake").
  A download that needs you leads with Open in Radarr ↗ as on Queue, with Remove… under More.
- The formats map says "Updated" for a format the plan changes, as Changes does (it said "Replaced").
- Profiles says why Changes can count more profiles than it lists settings: Changes also counts format score changes.
- Trends: the audit card's fold names its libraries, the table's note says "Not in the table" for Read only ones, and
  the forecast note names the Below your quality column.
- Queue: on a wide screen the Download column is about 225 px again. A release name breaks only between its parts,
  never inside "H.264" or "DDP5.1".
- To fix: every What to do in a section is the same tinted box. 4K HDR's "Set all 2 to 1080p…" and Keep it fixed
  sit in the box of the rows they set.
- To fix: on a wide screen the section pills fade at the right while more are off to the side. A section whose
  rows start under its heading has one line there, not two.
- Phone: a link inside a sentence has no gaps around it. Organize's legacy rows give the name the row's width. The
  Menu word sits in the middle of its box.
- Organize: the "today" pill sits right after the score, as "after Apply" does.
- Changes' short counts stay on one line. Storage keeps a 4K file's video and audio on one line. Help's page names
  keep clear of their descriptions. A Templates group of one format has one Stage button.
- File and release names, paths, config keys and exact errors break only between their parts on every page (never
  "x26" on one line and "4" on the next). Tasks' "waiting for its app" pill stays on one line (the app is named in
  the row and on hover).
- Tasks, Queue and Apps give their text columns more room at 1280 px, so a result or reason runs to three lines at
  most. Queue's widest button row puts Explain on a second line there. Storage no longer scrolls sideways at 1400 px.
- Indexers names each indexer Set the suggested priorities… leaves out (off in Prowlarr, or its definition gone),
  beside the button. Its help no longer says it sets every number.
- Search's "a search can't fix these" shows language names, not codes ("audio is French: no Japanese or English
  track").
- Changes: what Apply does, as numbered steps, sits right under Apply…, not after the formats Apply takes over. Those
  formats show open, since Apply replaces them unless you keep yours.
- Status on a phone puts the gray sentence after the headline on its own line. Each Problems tile is one cell wide.
- To fix: a Broken now row whose detail is only the exact error shows it on its own line, as the other rows do. 4K
  HDR's Set all… sits under its steps, apart from Select these N. A phone shows no double line above a group's box.
  An empty list shows no row help and no download links.
- Setup lists optional steps before not-needed ones, the order of the folds. The Your formats and the ladder link
  says what it is. Profiles keeps "3 settings" on one line. With script off, the search box says "Find a title",
  short enough for a phone.
- Your own formats that take points away no longer "still add points": they "still score releases", and the formats
  map says their points add to or take away from the ladder's.
- Status' notice after an Apply or a settings change is titled "Checks to run again" ("Updated to …" only after an
  update). Its first line is split in two, and its writers line no longer reads as a to-do: "Not run by this button,
  because they change things … Nothing here needs you to run them."
- Mis-scored files and To fix say "No stored release name" once, not twice. Every group's "what to do" text has one
  look. Seasons are written S02 there, as on every other page. The command line's lead is three short lines.
- One name for each button: "Open the title →" everywhere, "Check apps again" on Status as on To fix. Broken now
  shows the button that acts first, then the link that goes, on both pages and every row. Status' Apply failed row
  has the Run plan again button and Changes → link, as To fix does.
- "Optimizearr can't save its own state" (was "Its own state can't be saved"). "Plex, Radarr and Sonarr agree".
  "Radarr/Sonarr health" and "Edits in Radarr or Sonarr" replace the last "arr" words on Settings and About.
- The formats map: "Already the ladder's format. The plan changes it: …".
- Upgrades says "it" for one title and sizes with one decimal (−6.4 GB, as Status). Keep it fixed on Rules says
  "Reports only for now" with its switches off, as Tasks does. Help names Radarr and Sonarr one way in a line.
- Queue's fake and stalled groups say first that queue cleaning removes nothing now, then what happens once removals
  are on.
- A failed config check reads "(1 change not applied, and more)", one bracket. "Or a proxy in front of it wants its
  own login." is its own sentence on every row. The title lookup's help is one fact a line.
- Wanted says it shows "up to" the first 50 of each library.
- Profiles lists the score thresholds the next Apply sets (an Efficient copy's Upgrade until score 4,800 → 2,200,
  as Organize's "after Apply" line says), each with "→ N on Apply" under it, and counts them in its settings.
- The sidebar says the upgrade search is held, in amber, when a failed config check holds it (was "error").
- The phone's To fix count is the red broken-now number alone when something is broken.
- To fix lists every Broken now row, as Status does (it cut at 10).
- Tasks' Writers count matches the writers it lists and says the upgrade search has its own card. Status, Tasks and
  Settings → Schedule say one number of jobs on.
- Queue's grab loops chip says "titles", and its lead says these aren't downloads in the queue now.
- Status' Apps tile counts the flagged indexer it names, as the sidebar and Apps do.
- A new release group an Apply placed after the check ran is filed as placed, not "to do".
- The demo's libraries have the per-title copies their config lists, so Ranks' columns, Profiles and the plan agree.
  Two profiles are "both profiles", never "all 2".
- Status lists its problems in To fix's order. Suggestions' headline names the lists that wait on a decision first,
  as its chips and sections do.
- Organize says when a staged change moves no score, instead of promising arrows.
- An empty To fix says when it last checked, and names the checks that are out of date or haven't run (no green tick
  then).
- One Plex key failure is one row on Status and To fix: Plex check leads, with its Check Plex again; Leaving Soon sync
  is listed under it as "failed because of it too".
- The upgrade counts are named by what they count: Organize "below this score cutoff", Trends and Help "below the
  quality cutoff (Cutoff unmet)".
- The upgrade search's safety line says "3 not running (cache, mover, parity): a static connection can't run them"
  (was "3 need Unraid").
- Upgrades' per-library column is "scored lower" (imports that scored lower), not "replaced with worse".
- To fix area names hold no brackets ("Files that look broken · import check (2)"), so a heading has one.
- Activity and Undo no longer read a journal as empty when a line was added while the database caught up with it (the
  file looked shorter than it was, and its copy was dropped).
- Queue counts only the downloads Remove the N flagged downloads… would take: a "not an upgrade" download held while
  the last Edits in Radarr or Sonarr check didn't check its library clean is held in report mode too. When the confirm
  finds nothing to remove, it says that hold.
- A long Edits in Radarr or Sonarr result (400 lines or more) is still a finding, not a failed job: the run keeps its
  "DRIFT:" heading and its per-library line. To fix says "changed by hand" only for a result with that heading.
- To fix's Problems headline names "replaced with worse or back and forth" without its inner comma (the broken-now
  split too). The empty To fix's "Run new and out of date checks" counts what the button runs, the same number as
  Status.
- Tasks names the job that is on and only reads but isn't in Run all checks (Poster cache), so the counts add up.
- Scores in a pill have no plus sign (a plus means a change). A quoted profile name, a library heading on Profiles,
  the Apps tile and Ranks' copy headings no longer leave a lone "·" at a line's end.
- Smaller words: one profile's format score reads "2,150 in 1 of 4 profiles (1080p)", a one-file Mis-scored group
  is singular, the Trends tile says "below the quality cutoff", Radarr's release-profile note and the size
  suggestion have headings, and To fix's About box is one fact a line.
- Setup's staged-changes line leads with an **Apply on Changes** button. Changes' own Apply… and its confirm page do
  the rest. Discard staged changes… sits smaller beside it.
- While the upgrade search is held, the header says so: an amber dot and "held" on a phone, "Upgrade search: held"
  where the sidebar foot isn't shown.
- To fix's sidebar badge reads "11 +4 more": the red count, then the amber count with "more".
- "Queue cleaning stopped itself" (its safety stop worked and nothing was removed) is amber, not red. It leads
  Status' Problems section instead of Broken now. A lone safety stop makes Status' verdict, To fix's pill and the
  phone's dot amber.
- About shows the State folder's free space and whether it can be saved to (or why the last save failed), beside its path.
- A sidebar section's number counts its worst color only. Red counts red items only (System's red 11), and the
  amber ones, such as Indexers 1, are named in the hover text after "Also:". Amber alone shows an amber number.

</details>

**Scoring (data version 2026.12.18)**
- **A big x264 WEB-DL from an unknown group** gets a lift of 1000, like the Bluray lift (movies over 7 GiB, episodes
  3-12 GiB, WEB-DL only, never Hulu, never a file you own). An 8 GiB unknown-group AMZN WEB-DL goes from 70 to 1070:
  over Tier 8 compact x265 (760), still under every listed x264 group. Under 7 GiB it stays 70. Its file still scores
  Large x264, so the release never scores over its own file.
- **x264 Bluray season packs** get one size band, +90, when the whole pack is 15 GiB or more (any named group, not a
  repack). A Tier 2 KNiVES pack of 40 GiB goes from 1885 to 1975, over Tier 1 NTb's AMZN WEB-DL pack (1920). Under
  15 GiB it stays 1885. On purpose, a pack one tier higher now replaces a listed x264 Bluray episode file by tier
  alone: the one stated exception to "a tier alone never swaps one listed x264 file for another", for packs only.
- **Too big**: an x264 Bluray release over 20 GiB (an episode over 9 GiB, not a multi-episode release) scores 30 less.
  A 30 GiB Tier 2 Bluray goes from 1835 to 1805, so it no longer ties a 3 GiB one. It is the first negative size
  band. It is for releases only: no file you own scores lower and it starts no upgrade.
- A Tier 7 x265 release replaces a listed x264 repack file that names an edition (a Director's Cut REPACK) only when
  it names the same edition. No change: docs/tiers.md now says so.
- In the simulator (294 releases against 994 files) these changes let 651 release/file pairs upgrade that didn't
  before (119 packs, 532 WEB-DL), and none that did stop. No file scores lower, and nothing re-grabs itself.
- **Suggested size for Bluray-1080p**: Profiles shows a suggested preferred size of 95 MB per minute (about 11 GiB
  for 2 hours) beside the quality sizes, with a link that fills in the quality size form. The setup wizard proposes
  it too. You press Stage; it is never set for you, and never offered where your config sets one. It only breaks
  ties between releases that score the same.
- **relabel-hq and relabel-lo reach further**: `relabel-hq` labels x264 files at or above
  3.5 GB/h at any size, not only under the Large x264 size, so plain Tier 7 no longer replaces a big high-bitrate
  listed file (a 15.8 GiB CtrlHD goes from about 1965 to 2450; Tier 6 still does). `relabel-lo` also labels an x264
  file that scores Large x264 by size but is under 2 GB/h for its runtime (LEGACY264LO, 1050), so it can be replaced:
  at most 50 such files a run in a library (`lo_label_cap` in the library's config, 1 to 500), and the dry run and
  the run say how many more wait. Both still need their feature switch, show a dry run, journal every write and undo with `undo-labels`. `audit`
  counts both first, with the commands' own filters (Standard titles, the switch on), as "up to N": the dry run then
  asks the arr how each file scores.
- `relabel-lo` leaves an unknown-group Bluray file inside the Bluray lift (movies over 7 GiB, episodes 3-12 GiB)
  alone. Labeled, it would score 1125 under its own release's 1305, and the arr would grab that release again.
- `relabel-lo` past its cap counts the files that wait without reading each one from the arr ("up to N more wait").
- **Keep, Efficient and Lossless copies are scored with their profile**: the plan now scores a copy of a profile
  named in `score_profiles` even before the copy carries a score of its own, as Profiles' Set by Optimizearr column
  already said. An Efficient or Lossless copy also gets Upgrades Allowed on. A Keep copy keeps it off. A copy of a profile that isn't named (scored only because it already carries scores) is left as it
  is, as are Read only libraries and profiles in `delete_profiles`. Settings → Libraries no longer asks you to tick
  such a copy. Your next plan may list these copies' scores: read them, then Apply.
- **After updating, plan and Apply once.** The new formats rely on the file marker, so the first plan holds them like
  round 2 of the 1.0.9 rollout, and verify fails until you Apply. verify, doctor and audit now say "new formats in
  this update rely on the file marker", not that round 1's Apply is missing.

**Under the hood**
- service.py and arrtool.py are split into parts (`service_parts/`, `arrtool_parts/`), loaded into the same module,
  so `python3 arrtool.py …` and every command work as before. The write gates live in `arrtool_parts/gates.py`.
- arrtool refuses to start when a file in `arrtool_parts/` isn't the one its release shipped (a part edited or copied
  without the rest), so the tool's sha, which a plan and the verify stamp record, always covers every part.
- A tool that can't start (a part that doesn't match, a missing file) exits 3 from both `arrtool.py` and the
  service's launcher. Its last line is "STOP: Optimizearr can't start: …", so Tasks shows a failed job with the
  owner's sentence. Before, the launcher exited 1, which drift and the new-groups report count as "found something".
- drift and the new-groups report count exit 1 as findings only with their own headline. Anything else is a failed job.
- The x264 checks cover the new formats: no WEB-DL lift may match an x265 title, and the WEB-DL lift and season-pack
  ranges must end above where they start. New fixtures sit at each range's exact edges.
- The page's CSS moved out of Python into `ui/css/`; the served stylesheet was checked byte for byte at the move.
- The layout check has a `scroll` rule: at desktop widths, a table wider than the card that scrolls it sideways.
- CI checks Python with ruff (syntax and pyflakes rules) and the script with Node (syntax, types, lint and unit
  tests); Node is used only in CI and development.
- The release layout check loads every page with script on and with script off, and fails on console errors, CSP
  errors or a script that doesn't load.
- The CI test job may run 45 minutes (from 1.0.10's last fix).
- README: three new screenshots of what the page script adds (Jump to, an Organize row mid-drag, the Trends
  chart under the pointer). They are taken with script on over the layout check's Chrome driver.
- Three README shots no longer have a white strip on the right, and Suggested ranks shows the whole logo.
- The demo's plan carries the formats-and-ladder map, so the map page shows each library's formats.
- CI runs the tests a third time with the state database on, as an owner's container has it.
- The pull request check starts the built image with no network or keys: every module imports and a page renders.
- The image no longer carries `tools/` (contributor scripts nothing reads at run time).
- Tests: `test_no_semicolon_walls.py` also reads every main page of both demos and fails on a new "; ".
- Tests: every real confirm, login, password, setup code and secret page is checked to load no script at all.
- Tests: the private-words scan reads the page script, the stylesheet, `ruff.toml`, icons and HTML too.
- Tests: `ruff.toml` is pinned key by key, and the JS tests may not skip.
- The layout check's help-prose exceptions end at the paragraph they name.
- The Unraid template says "only reads" where it isn't naming a library's Read only mode.
- Review tools for contributors (`tools/`, not in the image): `shot_diff.py` compares two folders of screenshots,
  `numbers_table.py` puts each count the pages show side by side and flags any two that disagree, and
  `review_shots.py` shoots the review pages in named states (folds open, script off, empty, broken, applied). The
  layout check has three more rules: `midword` (a release name broken mid-word), `pill` (a pill on two lines) and
  `tall` (a table cell's text past three lines at desktop widths). Pages mark the counts their sentences say with
  `data-count-*` attributes, which nothing reads at run time.
- A job's result, a reason and a plan change split their facts the same way everywhere: a "; " inside brackets stays
  with its fact, so a long result no longer cuts "(audio is fre; wanted English)" in two or counts one result too
  many. A note on Why not? now shows one fact a line.
- Test fixes: a reader in `numbers_table.py` that fails is reported instead of shown as "not shown", and the word
  checks list each exception with its reason. The rendered-page checks run on live pages only, and the layout
  check's browser tests run in CI (a new `layout` workflow).
- The `layout` workflow starts Chrome without its sandbox, which GitHub's runner may refuse. That happens only there:
  the layout check keeps the sandbox on everywhere else.
- Tasks' group headings say the jobs on and how many of the group are off below ("3 jobs on · 5 more off below").
  Status, Tasks and To fix name their lists in one order, and To fix's headline names each list without a comma of
  its own ("replaced with worse or back and forth").
- "Optimizearr can't save its own state" points to About and says it is the disk your /config folder is on, not
  your media disk.
- Organize names a cutoff line's profiles in quotes ("profiles “1080p” and “1080p · Lossless”") and says "Radarr
  has" or "Sonarr has", not "Radarr/Sonarr has".
- Changes and the formats map say a format's scores the same way ("2,800 in all 3 profiles", "800 in 2 of 3
  profiles"), without plus signs. Changes' saved-space total adds up the sizes its rows show.
- A down library's row no longer says its name twice. A job stopped at its time limit says to raise the limit in
  its Change fold on Settings → Schedule.
- Smaller wording: Help says "Radarr and Sonarr" throughout, Status' imports list is "Latest imports" as on
  Upgrades, the Tasks tile says "jobs on", the Queue chip is "Titles in a grab loop", the Profiles delay table shows
  "→ 120 min on Apply", and Settings' staged note says what saving does to staged changes. An empty To fix with
  checks out of date offers Status' "Run new and out of date checks" button.
- The demo tells one story: each title is the same file on every page, Wanted lists every missing title it counts,
  the quality repair run changes 12 files of the 30, and the demo with nothing to fix shows Apps and Tasks clear.

## Version 1.0.10 (2026-12-17)

Easier-to-read pages on servers with many libraries, two fixes for names the page had defined twice, and one new
switch that stops the upgrade search from looping on titles a search can't fix. One new write, only with that switch
on: a season pack grab on Sonarr. Nothing turns itself on.

**Upgrade search: skip titles a search can't fix**
- **`sweep.skip_file_only`** (off by default; a tick on Settings → Schedule, in the upgrade search row). When it is on,
  the x264 and cf_score lanes skip a title that the last audit found scored down by a format only a stored file
  carries (such as an MP4 format of your own). A new copy would carry the same penalty, so the search would loop.
- It reads only the audit's `file-only-penalty.json` (no extra calls to the arr). The sweep says how old that list
  is, says plainly when it is more than 7 days old, names every title it skips and why, and says when a library's
  list hit its 200-row cap. With no list it skips nothing and searches as before. Turned off, nothing is skipped
  from the next run.
- **On Sonarr, pack first.** A season where only some of the episodes needing an upgrade are flagged is not skipped
  whole: the sweep runs one interactive search for the season and grabs the best season pack Sonarr approves (and,
  with `sweep_min_tier` set, one at that tier). With no such pack it searches only the unflagged episodes, by
  episode (also with `sweep_min_tier` set, so they don't wait for a pack; Sonarr may grab one below that tier); it never sends a season search for such a season, since Sonarr would grab the flagged episode again. The
  grab is a new write with its own gate (`POST /release`, exactly the release it picked), journaled before it is sent
  (the release's guid as a hash, since a guid can carry a passkey), counted in the sweep's caps and guards; undo:
  none, like any grab (the arr's History and Blocklist). A season is skipped whole when every episode is flagged or a
  flagged file can't be matched to its episodes, and says why. A preview lists these seasons but never runs the
  interactive search. Title pages say why a title is held and link to the setting. Removing or lowering the format that causes the penalty ends the loop for good.

**Easier to read**
- **Config check failed** on Status and To fix shows one library a line (its name and "N changes not applied"), the
  instruction on its own line and the buttons under the list, however many libraries are out of step.
- The other per-item lists that ran together as one sentence are lists now: queue cleaning's safety stop, disk
  running out, the checks after Apply, jobs that failed for the same cause, the Apply confirm's "You staged",
  "Playing right now" and "Left out" notes, and the backups compare.
- Counts now say what they count: the Tasks badge and the Status Tasks tile open the failing jobs (or the one job),
  the Apps badge links to its list, and the Changes badge names what is staged.
- A failed Apply's To fix row shows a real list instead of "- a; - b". The Upgrades "grew" line is split in two.
  A long What to do on To fix (over 480 characters) shows its first sentence, then its steps behind Read more.
  Interactive Search on a title page has room in its toolbar. Recommendations offer turning a part off only when it
  is on.

**Fixes**
- A title with another year in brackets inside its name ("Blade Runner (1982) Final Cut", released 2007) was shown
  without its own year: a second regex with the same name replaced the year check.
- Some webhook events showed as raw lowercase names on Webhooks and the Activity log: two word lists shared one name.
  Each now names every event.
- A title or format with a comma in its name ("Love, Death & Robots") is listed whole in Changes' held-back and
  left-in-place notes: arrtool now quotes the titles it couldn't find, as it already did format names, and the page
  lists the names exactly as written instead of splitting the sentence at commas. A plan made by an older version
  shows that note on one line.
- Jobs finish up to half a second sooner: the service now notices arrtool exiting at once instead of checking twice
  a second.

**Exports**
- The Recyclarr, Configarr and Profilarr exports carry a note: importing them applies the 1.0.9 file-only size
  formats in one step, with no two-round rollout, so existing files can score differently and start upgrades. It says
  how to check first. `NOTICE.md` and `scores.md` say the same for the JSON files, which can't hold comments.

**For contributors**
- The layout check has a new `wall` finding: one text block over about 220 characters or three lines inside a row or
  card. Help text you open on purpose is allowlisted with its reason.
- A realistic demo (`make.py --unraid --big --out-of-step`, "realistic" in the layout check): eight libraries out of
  step and a long exact error, so per-library lists are as long as on a real server.
- Demo scores are worked out with arrtool's own scoring, so the 1.0.9 bonuses show in the demo and screenshots.
- Two new tests: a module-level name may be assigned only once (with a short allowlist), and page text may not join
  a list with "; " outside an allowlist.

## Version 1.0.9 (2026-12-17)

Ranks you can see and arrange, other tools that cause warnings named for you, actions on many rows at once, and a
Tasks page that shows what is running. One new page write that stages only (your own ranks); every bulk action is the
same write you already had, one press for several titles, behind a confirm page and a cap. Nothing turns itself on.

**x264 size and unknown groups (data version 2026.12.17)**
- **x264 Tier 2 and Tier 3 are re-scored** from 1450 and 1100 to 1750 and 1700 (Tier 1 stays 1800). The steps are 50, under
  the 100-point upgrade step, so a group's tier alone never swaps one listed x264 file for another. What does not change:
  x265 first (every x265 Tier 7 release still beats every x264 release), and no file you own scores lower (one
  exception below).
- **Hulu x264 from a listed group** goes from -700 to -200: one band under its own tier (Tier 1 Hulu is 1610) instead of
  sinking to Tier 3, and still over every unknown-group x264 release. Unknown-group Hulu releases stay at 0.
- **LEGACY264** goes from 1950 to 1990, so it stays just under plain Tier 7 now that listed x264 files score a little
  more. A big legacy file still totals 2450 (`Large x264 (legacy import)` is 460 now).
- **Large x264 keeps the files you own.** A big x264 file from a group no list ranks still scores 2450, as before. A
  new *release* from such a group no longer does: a Bluray release gets one fixed lift (1200; movies over 7 GiB,
  episodes 3-12 GiB), under every listed group and over Tier 8, and a WEB-DL or WEBRip release gets none (its size is the
  service's bitrate). So a 7 GiB x264 Bluray from an unknown group offered in Interactive Search scores 1315 instead of
  2525, and the same name as your file 2515 as before. A release you pick by hand over a better-scored file is refused
  at import on Radarr 7 and Sonarr 5.
- **Size sweet spot for a named group's x264 Bluray release** (any non-legacy group while Large x264 keeps an unknown
  group's file; listed groups only in a library with `large264: false`): movies 8-14 GiB +90, 6-8 +30, 14-20 +20,
  anything else +0; episodes 2.5-6 GiB +90, 1.5-2.5 +30, 6-9 +20. Bigger never scores more past the peak, so a 10 GiB
  Tier 2 Bluray (1925) now beats a 20 GiB Tier 1 one (1905). The bonus is under the upgrade step, so size alone never
  forces a re-download; season packs get none. New score keys: `x264_size_small`, `x264_size_sweet`, `x264_size_big`, `unknown_x264_lift`.
- **Owned files stay safe.** A listed x264 file you own scores as if it were in the sweet spot (`x264 kept (listed
  group)`, +90, also on a listed group's repack release, so a repack still replaces its own file), and a listed x264 WEB
  file whose name lost its service tag gets the top service bonus back (+60). Nothing you own scores lower than before,
  except a file whose extension `File on disk` does not list (for example `.mts`): it scores as a release would.
- **`File on disk`** (0 points) is a new format on every file of a Managed library. It is how a file you own is told apart
  from a release: the file name ends in a media extension. It costs nothing and only decides which size rule applies.
- **Two plan/apply rounds** put it in place. Round 1 plans only `File on disk` and holds everything else (no score
  changes). Round 2 is planned only after the plan read your arr and proved the marker works (stored files list it, a
  test release does not); if it doesn't, plan refuses and says so, and nothing has changed. `features.file_marker: false`
  per library keeps 1.0.9 without the size rules and without the marker. Between the rounds `verify` passes with a
  ROLLOUT warning (it fails if the arr's formats or profiles changed since round 1's Apply) and `drift` says round 2
  is pending. The Recyclarr, Configarr and Profilarr exports in `dist/` have no rollout gate: importing them gives
  file-only Large x264 and the size rules straight away.
- **`verify` check X9** proves the marker on every Managed library: it exists at 0, stored files list it, a test release
  does not, a listed x264 file lists `x264 kept`, and a big unknown file still lists Large x264. Any failure is VERIFY
  FAILED and keeps the sweep locked. The plan also refuses a score override that breaks one of the new ranking rules.
- **The scores you can use for your own custom formats are smaller in a Managed library:** about 20 on Radarr and 40
  on Sonarr (was 155 and 165). Your formats can match an unknown group's x264 release too, and it must stay under the
  lowest listed x264 release (Tier 3 Hulu stereo); Templates shows the new range and Changes refuses a score over it.

**Organize ranks**
- **Ranks → Organize** shows a library's whole ladder by score: this version's ranks, the legacy labels (LEGACY264,
  LEGACYREPLACE and the rest), your own ranks and *no rank*, with the file count on each row.
- A dashed line marks each profile's **cutoff**, read from the last Apps check. It says "Radarr has X; the next Apply
  sets Y" when they differ. After a staged change the counts show how many files sit above and below it.
- **Your own ranks** (for example Legacy264) are added, edited and removed on that page, up to 12 per library and 40
  groups each. Each press has a confirm page and is journaled; it only stages, and Apply makes the format ("Your rank:
  NAME"). They are kept in `config/instances.json` as `custom_tiers`; a version before 1.0.9 refuses a config that has them.
- Up, Down and Place move a legacy label or one of your ranks with the same staging as before.
- What if and Ranks now say that a rank move for one library works on a whole Radarr or Sonarr, so a studio library
  (Disney) must be its own Radarr or Sonarr to be ranked differently.

**Work on many rows at once**
- One shared **bulk bar** (kept in view, *N ticked*, **Select all N in this group**). On To fix it offers **Search the
  ticked…**, **Search subtitles for the ticked…**, **Rescan the ticked…**, **Refresh the ticked in Plex…**,
  **Unmonitor the ticked…** and **Skip the ticked for 30 days…**, each only where a row has that single button.
- Each press lists every command on a confirm page first, sends only what it listed, re-checks each title, and is capped
  (40 skips, 10 searches or unmonitors, 20 rescans or Plex refreshes). It needs a page password set and you logged in
  (nothing to type per press), the buttons that write to an app never run while Report only is on (Skip, single and
  bulk, only hides rows here and still works), and none of them deletes or moves a file.
- So a bulk button can't be pressed by accident, its confirm has a tick box with the count (*I checked the list: search
  these 3 titles*) and the button names it too (**Search 3 titles**). Nothing to type. Without the tick nothing is sent
  and the confirm shows again with one line saying so; arrtool refuses a bulk command without it as well.
- Dubbed and foreign-language rows: **Let the upgrade search replace the ticked…** (the low-score writer from 1.0.8,
  still off until you turn it on, red confirm, 50 files a press, Undo). Its tick box now names the count too (*I
  checked the list and the warnings: give these 3 files the low score, …*).
- The bar counts as you tick (*4 ticked:*, each section its own count) and says each button's cap in one line under
  its buttons (*Per press, at most: 200 to hide · 10 to search or unmonitor · 40 to skip*), from the same numbers the
  confirm pages and arrtool check. Over a cap, a bulk command's confirm still lists the first ones and says how many
  are left; Hide and Stage still refuse a press over theirs.
- Leaving Soon's **Stage selected** bar shows before you tick anything too, like the others: faded, with *Tick titles
  first*, until a title is ticked. A press with nothing ticked stages nothing.

**Apps → Recommendations**
- Other tools that do one of Optimizearr's jobs, found from local data only (each arr's connections, the folders and
  addresses Look for apps found, the queue's "marked failed by another tool" lines): queue cleaners, upgrade searchers,
  format syncers and torrent managers. Each card says what it is, what it overlaps, which warning it can cause (seen
  now, with counts) and how to turn it off in that app. Optimizearr never changes another app.
- **This is mine, stop telling me** hides one; **Show again** brings it back. Warnings with an outside cause now say
  **Recommendation:** instead of amber prose. Look for apps knows eight more tools by folder name.

**Tasks**
- **Running and queued**, always shown under the Run all buttons: every job that is running or waiting, what started
  it (Run all, Run now, the schedule, a re-check, a webhook), its place in the queue, how long it has run, and a rough
  time left.
- Jobs that are **out of date** carry a badge with the reason (from before the update, before the last Apply, or a
  setting changed), an **Out of date** filter chip, and are named next to **Run all out of date**.
- After an update, Status offers **Run new and out of date checks**: read-only jobs, one after another. Jobs that
  change things are listed with a link and are never run from there.

**Easier to read**
- **Applied and checked**, the Apps summary and the Last Apply line: one fact to a line, the amber note apart, names
  as chips, a quiet footer.
- The same for the other result lines that ran facts together: what to do after a failed Apply (read what it printed,
  then Undo an apply, each a line), each thing a check after Apply found, a rolled-back config (an amber note of two
  lines), step 2's last plan (when and how it went, then each count), the Apply confirm's Renamed and Updated (a line
  each, the names as chips), Status' grouped job failures and a restored library, a roll back's message, and the
  Upgrades space lines (one window a line). The words are the same.
- **Tasks** starts with *N jobs on*, then one line a state that names its jobs and links the filter showing only
  those (*2 failing: Library audit, Config check. Show them*), not one long run-on tally.
- The last packed lines, one fact a line: the Apply confirm's **Nothing to change** and **Read only, never written**
  libraries as chips; a failed Apply's red note (what failed, what is still written, what to do); Changes' other
  managed libraries as chips and its footer's two facts; the Restore confirm's config note; Status' **Apply failed**
  row and each thing a check after Apply found; the Cloudflare cache's stats and error; Upgrades' upgrades apart from
  other replacements in each window; What if's files and grabs; a queue row's notes; a title's size, goal and
  upgrades-off facts. The words are the same.
- **Replaced with a worse file** and Looping titles: one card per title with a plain verdict, a Was / Now pair with the
  score change as a colored number, a timeline for three or more imports, one **Explain**, and one recommended button.
- Phone layout fixes on Organize, Tasks and Dubbed / Subtitles To fix.
- **Dropdowns** have room for their arrow: the page draws it 12px in from the right edge in the text's color (the
  browser's own sat against the edge). List boxes and Windows high-contrast mode keep the browser's look.
- **No count without its items:** the sidebar badges (Tasks, Apps, Indexers, a closed group's sum) name what they
  count on hover; Status' Tasks tile names its jobs; the Apps summary lists its libraries as chips; Changes to apply
  counts the planned changes, and says *1 step to do* when its 1 is a step.
- Repeated recommended buttons (Looping titles, Upgrades' finding cards, Changes' optional formats) use the quiet row
  style; one filled button a page. Counts say *1 file is*, *1 needs setup*, *3 titles*.
- **American spelling throughout:** the page, docs and code say color, gray, organize, labeled and the rest (Organize is
  at `/tiers/organize`). Names from other apps keep theirs, such as Radarr's *Analyse video files*.

**Fixes**
- **4K and 1080p coverage** listed X-Men (2000) as 4K-only although a 1080p copy existed, because Radarr had matched
  that folder to a different film. A title not found by TMDb or TVDb id is now looked up by IMDb id, folder name, then
  title and year; a copy under another entry is listed apart and not counted as missing, and each row says how it was
  looked up. watch-audit's "transcoded 4K, no 1080p copy" suggestion uses the same lookup.
- **Notifications** saved base URL, quiet hours and digest time on an untouched save; it now writes only what you changed.
- **Leaving Soon** unmonitoring a season relied on Sonarr's season-to-episode cascade, which is not guaranteed; it now
  reads each episode back and deletes nothing if one is still monitored (and says how to fix it).
- **The bulk bar now stays in view** at the window's foot, ticked or not (Leaving Soon's as well); on a phone only
  while a row is ticked, so it never covers the first rows. Its card's sideways scroll held it; wide tables there
  scroll in their own box now.
- **Organize:** a staged move shows the row and the cutoff lines where it will be; adding a rank under the old name of
  one being renamed is refused (it replaced the rename without a word); two groups that would empty a rank are refused
  on the confirm page, not after Confirm; a change that changes nothing is refused; Keep profiles (upgrades off) get no
  cutoff line and count no upgrade candidates; the cutoffs follow a new Apps check; **Edit ↓** opens the rank's fold.
- **To fix bulk buttons:** a forged, repeated or oversized command list refuses the whole press, as the docs say.
  One command says what it is (*Search 1 season?*).
- **Apps → Recommendations:** every library Check for edits names reaches the "writes formats" card (only the first
  did); a grab loop that only left the queue gets its card (the link led nowhere); Report only counts the upgrade
  search as off.
- Smaller: a Settings save no longer fails on `"notify": null`; a Leaving Soon episode with no id no longer stops the
  season delete; one name in two Unicode forms is one folder for coverage; the out-of-date lists keep their spacing on
  a desktop; Running and queued fits a phone; a read Read more leaves the tab order; "no estimate yet" without "left".
- **Scored down by a file-only format (new, read-only):** a format that matches only a stored file (one named for a
  `.mp4` container, say) scores your file below the same name as a release, so the arr shows an upgrade the new copy
  can't keep. `audit`, `why-not`, `sweep --preview` and To fix → Suggestions now name such files; nothing is skipped
  or changed.
- **LQ groups:** a release from `YTS MX` (a space, not a dot) is now low quality like `YTS.MX`. Radarr read the group that way, so it scored 0 and looked like an upgrade over a YIFY file.

**Docs**
- tiers.md has a section **How size and unknown groups score (1.0.9)** with the size bands and what a release scores now; write-gates.md, diagnostics.md, install.md, why-not.md, upgrade-search.md, profiles.md and the glossary (File on disk, Large x264) say what the marker, the two rounds and X9 do.
- safety.md and status-page.md describe the bulk confirm's *I checked the list* tick box; install.md pins `:v1.0.9`.
- tiers.md (Organize ranks and your own ranks), profiles.md (studio libraries), queue-cleaning.md (another tool marks
  downloads failed), upgrade-search.md, safety.md, leaving-soon.md, FAQ.md, glossary (Recommendation, Your own rank,
  Organize) and write-gates.md for the new gates (`/changes/custom-tier`, `/fix/bulk-act`, `/apps/recommendation`).

## Version 1.0.8 (2026-12-16)

A page that is easier to read and work through, and a few more things To fix can do. Every list sorts and filters
with plain links, one finding that repeats is one row, buttons and colors follow one set of rules, and numbers agree
from page to page. One new writer, off until you turn it on through a red confirm; nothing else turns itself on.

**Numbers that agree**
- Mis-scored files, To fix, Status, Setup, the sidebar badge, Looping titles and Indexers each show one number for one
  quantity. A To fix tab says *45 of 185* when a library filter is on (the 185 is what the sidebar and Status count).
  A report from before the update is left out of a tab's number and said apart, with its **Check again**.
- Setup's *Turn on the upgrade search* follows the search's real state: on but stopped by you shows amber and is not
  counted as done. An optional step that was skipped is gray; the step circles no longer overflow at 10 and 11.

**To fix you can work through**
- **Sort and filter links** on every tab (Suggested order, Title A-Z, Newest first, Biggest saving, Library); Storage
  ideas start at the biggest saving; Suggestions put what waits on a decision first.
- **Group rows:** one finding in several places (a season's episodes, a library's legacy-labeled *just not first*
  titles, one arr setting changed in several libraries) is one row with **See the N titles**, counted once. Each
  *What to do* band has **Select all N in this group**.
- **Bulk bar** under each section, kept in view while you scroll, counting *N ticked*, with **Hide selected for 30
  days** and **Hide selected for good** (up to 200 rows; never a Broken now row). Section pills with counts and a
  **Top ↑** link replace the link grid.
- **Filed as fine** says a shared reason once, with the titles under it. A legacy import's *English is in the file,
  just not first* rows are one group row with **Let the upgrade search replace these N…**.
- A row's id is built from report facts, so rewording or regrouping no longer brings a hidden row back as new; rows
  hidden under an old id stay hidden.
- **Suggested tier for a new release group:** *New release groups to place* says "Suggested: x265 Tier 7 (based on 3
  grabs...)" from your own grabs only (nothing is fetched), picks it only when enough grabs agree, and never stages it
  for you; its dropdown, button and More line up.

**Arr settings changed, in plain words**
- Each row says what changed in the arr's own words, why it matters, who likely did it and how to set it back, with
  **Open in Radarr / Sonarr / Prowlarr** at the right page. The exact text is in a fold.
- A change Optimizearr made itself (an Apps fix, Set the suggested priorities, a Keep it fixed switch) is filed as
  fine ("Made by Optimizearr at ..."), not counted.
- A change that touches a safety rule (Remove Completed or Remove Failed on a Usenet client, a root folder, a remote
  path mapping, who can log in) is a Problems row, no longer a Suggestion.
- **Reject Blocklisted Torrent Hashes While Grabbing** is now compared (it was hidden as a secret because of its
  name); it holds no secret.

**Low-score path (dubbed, no subtitle, left as they are)**
- **New writer `relabel-real`** (off by default): To fix → Dubbed and Subtitles rows whose file has a real release
  group get **Let the upgrade search replace the dub…** or **try another copy…**: a red confirm that gives the file
  the `LEGACYREPLACE` label so the upgrade search replaces it. Off until **Settings → Rules → Subtitle check → Turn
  the low score for these files on…** (`sub_audit.low_score_real_groups`, default `false`). At most 50 files a press,
  Read only and add-on libraries refused, a dry run first that lists each file and the release the arr's history says
  it came from (and whether that release could be grabbed again), **Undo this run…** on Activity log → Undo. The
  Subtitles confirm says that nothing in the scoring looks for subtitles. CLI: `relabel-real` (84 commands now).
  Its writes are journaled as the new kinds `replace-real` (one row per
  file: the library, file id, title, reason, and the release group before and after) and `replace-real-undo` (an
  Undo puts each file's old release group back); both show on the Activity log.
- **Left as they are** rows give one next step: **Monitor this title…** / **Monitor season N…**, an unmonitored
  episode (the check now looks at episodes), or **Apply the plan first**. A Monitor… confirm says that monitoring
  turns on the arr's own search and that a title Leaving Soon unmonitored counts as kept once monitored again.
  Read only and add-on libraries say why a row has no button.
- A file labeled `LEGACYREPLACE` keeps its name in every rename (`rename-apply`, the title page's Rename…), and
  `rename-plan` lists such files apart. The subtitle check's report keeps one row per file.

**Checks that read more**
- **Shorter than expected:** a file is judged against the episode's own runtime (Sonarr's) and, when two
  measurements disagree, integrity-scan's ffprobe duration or Plex, Jellyfin or Emby's: a file that reads full length
  is filed as fine with the measurement.
- **Mixed resolutions:** `doctor`, `verify` and the Profiles page warn when a scored quality profile groups several
  resolutions (the arr then ranks 720p and 1080p by score alone). docs/tiers.md explains the fix.

**Interactive Search**
- A torrent with no seeders gets a *no seeds* badge and a dimmed row (1-2: *few seeds*); leechers are shown
  (*seeders / leechers*, *?* when the indexer didn't say, a dash for Usenet). **Grab anyway…** asks first.
  **Most seeders first** and **Hide no seeds** are links above the list; nothing is hidden or reordered unless picked.

**Ranks in one library**
- **Move a group in one library only:** What if, Changes' Move a group and `what-if --move GROUP=TIER --library
  NAME` rank a group differently in one Managed library (Edge2020 up in Disney only); only that library's formats
  change. Ranks and What if say that moving a group in one library moves only that group, while overriding a rank's
  score on Changes moves every group in that rank. `rank-moves.json` becomes **schema 2** with a `libraries`
  section; a file with no library move is still
  written as schema 1 so 1.0.7 can read it. Roll back… works across the change. A file with a newer schema stops
  every command in one sentence naming the version that wrote it. `verify` fails for a library whose saved move
  can't be laid on, so the sweep stays locked.

**Look and feel**
- **Button roles:** primary (filled green, one per card), secondary (outline), quiet (words only), danger (red
  outline), off (dashed), link (with → when it opens a page). A color meaning each: amber needs you, red is broken
  or can't be undone, gray is when you have time. Status' verdict is **Review N problems →**; tiles color only when
  something isn't fine; a **Disk** tile shows the free space of the library that fills first and the weeks left.
  The sidebar's foot says the upgrade search's state, Report only and free space.
- **Status:** Recent upgrades lists the newest five (it was three). **Problems** are amber now (they were violet) and
  **To decide** is gray (it was amber).
- **Tasks:** each job carries a badge: amber **Changes things** for a writer that writes when it runs, gray **Reads
  only (its writing switch is off)** for a writer that only reports now, gray **Reads only** for the rest.
  Sortable headings (Job, Result, Last run, Took, Next), filter chips (Findings, Failed or needs a
  setting, Writers, Off), one short line a job, Took right-aligned.
- **Activity log:** a write is one row (attempt and outcome together), named by its title with what changed, a run's
  writes are one line with a count; **Runs and how to undo them** is at the top. **Apps** and **Indexers** sort and
  filter their tables and say a column that is the same for every row once, above its table.
  Indexers' results table is now **Grab results by indexer**.
- **Settings:** each card is its own form (**Saves this card only**, *Saved at 14:05*); a **Report only** card;
  **Turn Leaving Soon on…** (a red confirm) replaces hand-editing a file in Leaving Soon's step 2; Full width is a
  field of the General card; keys read from the arrs' own settings fold into one row; Help's A-Z letters stay in view.
- **Profiles** opens only the library with something to see (a change on the next Apply, a staged edit) and lists an
  Allowed quality per line. **Changes** shows the libraries that change first, the rest in one quiet fold.
  **Upgrades** marks a "worse" copy that only beat a legacy import label's score (*replaced a legacy label*) and can
  show real downgrades alone.
- Tables fit their cards (Storage, Legacy labels), Storage's pager jumps to a page, long tables keep their
  header in view, empty lists are one quiet line with the next step, and every link, button and field shows a ring
  for the keyboard and a hover.
- **Phone:** To fix keeps its filter and checks behind one *Filter, sort and checks* line so the first screen shows
  rows; a row's buttons and More share a line; the count sits beside Menu; Tasks is short rows.

**Upgrading from 1.0.7**
- No setting is turned on for you, and your config is kept. `sub_audit.low_score_real_groups` starts off.
- Reports from before 1.0.8 re-run by themselves. A Dubbed or Subtitles row from an older subtitle check says it
  has no file details yet: run **Check again** before using the new button.
- `rank-moves.json` is rewritten as schema 2 only when you stage a one-library move. Before downgrading to 1.0.7,
  take such a move out (**Stage: every library's rank**) or Roll back… to an earlier copy.

**Safety**
- One new write gate (`relabel-real`, docs/write-gates.md): its own exact shape, a journal row before each send, a
  cap of 50 a press, a re-check right before each write, an undo, and refused while Report only is on. The
  one-library rank move is the same staging into the same file, with the writer's version stamped in it.

## Version 1.0.7 (2026-12-16)

A setup that configures itself and stays right. After every fix or Settings save the page re-runs the read-only check
behind it, **Recommended setup** lists every change Optimizearr would make for you to confirm once, **Apply to all**
does one fix in several libraries, and **Keep it fixed** repeats a fix you accepted when the problem comes back.
It also adds **Report only**, a few new fix buttons, and fixes for bugs found on a real install. Only read-only
re-checks turn themselves on; every new writer is off until you turn it on through a red confirm.

**Setup that works itself out**
- **Recommended setup** (System → Setup): every change Optimizearr would make (arr settings, indexer priorities, fix
  searches, date fix libraries, folder and notification links), each pre-ticked with a one-line reason.
  **Apply the ticked…** asks once and lists every change; what you untick is remembered as declined. **Check my setup
  again** shows only what is new. Status links to it while anything is open.
- **Folders filled in for you:** a blank Folders field of a torrent client is filled in from its save paths, a media
  server's from its library folders and the arrs' root folders. Nothing is saved until you press Save…, and a mapping
  you set is never replaced. A library an arr feeds that isn't ticked for the date fix shows "fed by … but not ticked:
  add it?". **Use recommended** on Schedule fills in the fix searches' daily numbers.
- **Look for apps** also finds Byparr or FlareSolverr, Recyclarr, Configarr, Profilarr, Notifiarr, Cleanuparr,
  Huntarr, Decluttarr, Unpackerr and cross-seed, with one line on each (amber when the two would fight). With Byparr
  found and the cache off, **Turn on the Cloudflare cache with Byparr…** fills in the solver's address.
- **Mover pause on the page** (Settings → Rules → Torrent jobs): the cache map, lead time and caps, with a dry run
  on the red **Turn mover pause on…** (Space pause and Category moves have theirs). Setup's **Get alerts on your
  phone** step is optional and never counts toward steps left.
- New installs start with three read-only reports on: RSS load, Blocklist by reason, Removals you might regret.

**Checks that run again by themselves**
- After a fix button or a Settings save the read-only check behind it runs a minute later (several presses run it
  once); the row says "Fixed just now: checking again…" and, if it is still found, "Still found after the fix". Every
  save runs the config check once nothing is staged, so the upgrade search's wait clears on its own (once a check
  has passed before). Finishing the setup wizard runs the config check by itself; its done page says "Checking your
  config now", and when it passes an upgrade search that is on starts by its own rules.
- After an Apply that passed, Edits in the arrs and the audit re-run; after an update, every report from before it
  re-runs, a minute apart. Status says "Updated to X. Run plan and Apply" with a link to Changes until then, and the
  Changes badge is amber while an Apply is due.
- **Run all** buttons (read-only only, no confirm page): Tasks' *Run all out of date (N)* and *Run all read-only
  checks (N)*, each Schedule fold's *Run these now (N)*, To fix's *Check all again (N)*.

**Apply to all, Keep it fixed and Report only**
- **Apply to all:** Apps has a **Same fix in several libraries** box; one confirm lists every library's setting now →
  after, each goes through its own fix button's checks one at a time, and **Undo all from this press…** puts them
  back.
- **Keep it fixed** (Settings → Rules): six switches, each off until a red confirm, that repeat a fix you accepted
  once: Reject Blocklisted Torrent Hashes, Prefer torrent, date fix libraries, indexer priorities (weekly), fake 4K
  labels, and the low score for no audio in your language. The two file switches fix the files there now too,
  oldest found first, at most 25 (fake 4K) or 50 (audio) a run until done, then new ones as they arrive; the dry run
  and the red confirm say how many ("6 files now, then new ones as they arrive; at most 25 a run"). Each has the single button's change, checks and undo, a
  cap per run, a dry run, one notice a run, and never touches a Read only library. A value someone changes back is
  left alone and reported; twice in a row stops the switch there. New job on Schedule (04:20 daily; reads only until
  a switch is on).
- **Report only** (Settings → General): one switch that stops every writer at once, for troubleshooting. Nothing is
  sent to an arr, client, media server or disk, jobs run as reports, the upgrade search waits ("Paused: Report only
  is on"), and a banner shows everywhere. Turning writers back on is a red confirm.

**New fix buttons and calmer To fix**
- **Set it to what the formats reach…** (Apps → Cutoff score out of reach): sets Upgrade Until Custom Format Score
  to the most the formats can reach, on Read only and add-on libraries. **Point Prowlarr's proxy here…** points a
  FlareSolverr proxy at the cache after Prowlarr's own test passes; **Put the old host back…** undoes it.
- To fix: **Fix the label…** for encodes held as Remux, **Set all N to 1080p…** for fake 4K, and a **Filed as fine
  (N)** fold (short-runtime seasons, old low-bitrate SD, original-language audio, English-not-first, resting loops)
  with the reason, not counted. A title that loops rests 90 days. A group named as an AI dub starts on LQ, blocked.
- **Queue → Strikes** lists each download's strikes, reason, time and when it would be removed. **Ignored
  downloads** (Rules) keeps hashes, tags, categories, trackers or clients out of queue cleaning and torrent jobs.
- Schedule can run a job every so many minutes or on a cron line; **Full width** (General); Settings folds in the
  sidebar; on/off settings are switches and long help sits behind a **?**.

**Fixes**
- Apps, Indexers and Status read Prowlarr again when qBittorrent is also set up.
- **Times stay right after a time zone change**; a past run never reads "in …". The Unraid template drops the empty
  TZ field (Unraid passes its zone) and the 8191 port entry, which published the cache on a random LAN port.
- After a Settings save, the page no longer says "Config check passed" while the search waits; it says your settings
  changed since the check, in amber.
- The cache safety check no longer reads an empty folder as "OK, 5% full": it says "this path isn't a pool".
- Tasks, Profiles, Queue and Ranks no longer cover or squeeze text at 1280 px; the layout check measures it.

**Safety**
- New write gates, each its own exact shape with a journal row, cap, re-check and undo (docs/write-gates.md): the
  cutoff score, Prowlarr's proxy host, Apply to all, Recommended setup's Apply, the Cloudflare cache save, the torrent
  job switches and each Keep it fixed switch. New writer switches, all off: `keep_fixed.reject_blocklisted`,
  `.prefer_torrent`, `.date_fix_libraries`, `.indexer_priorities`, `.fake_4k_labels`, `.audio_language`.
- Report only is checked at the one send point per app, client and disk, so no writer can slip past it.

## Version 1.0.6 (2026-12-15)

A look-and-feel release, built from a page-by-page review at desktop and phone width. Buttons, colors and confirms
follow one set of rules, Changes and To fix are quicker to act on, saving a key takes one step, and phones fit
better. Nothing new turns itself on; the one new write is a label that lets the upgrade search replace a file.

**Safer, clearer confirms**
- Colors mean one thing each: amber asks you to look, red is broken or can't be undone, blue is information, green
  is the one main action on a page. Discard staged changes…, removing a saved key, the webhook's and the viewer
  token's Rotate… are amber now (each can be put right again). Every **Delete this copy…** has the red outline; the
  blue *smaller* pill alone marks the suggested copy.
- **Log out everywhere…** asks first, on an amber confirm.
- A link button that goes to another page ends in **→** and is never filled green. *Use all N recommendations*,
  *Fix addresses*, *Look for apps*, *Read the file*, *Check again* and *Open the title* are plain buttons, so a page's
  one green button is its main action.
- A file delete's confirm shows a bin, an amber confirm a warning sign; one-file confirms say "this file".
- The setup wizard's step 2 shows a library that can't be reached, or a key refused, in red.
- Indexers has its own amber sidebar badge; Apps' count and red no longer include them.

**Keys in one step, no names to make up**
- **Settings → Integrations, Notifications and Libraries → Add one by hand** ask for the key, token, password or URL
  on the confirm page of **Save…**, **Add target…** and **Add…**, so you paste it in the same step. It is kept in
  the saved keys (never in the settings) and tested. The name it is kept under is made for you (the app's usual
  one, or the next free one); a name of your own sits in a closed **Advanced** fold. Existing names and container
  variables work as before.
- A saved key's field says so ("paste to replace (saved)"). Confirm pages that ask for a key or login show the
  fields first, then Cancel and the button on one row.

**Changes**
- **Changes** opens with a summary strip: what the upgrade search may save over time, and **Apply…** (the same form,
  confirm page and checks as the one under the table). With a warning, format deletes or held moves it says **Read
  first, then Apply ↓**. With more than 3 libraries the per-library table folds under **What Apply changes, library
  by library (N)**. The answer says when your staged changes are in the plan, and the Apply confirm says **Renamed**
  (your formats taken over) apart from **Updated**. One green Apply… on the page.

**Ranks and legacy labels**
- **Move a legacy label by rank, not by number.** Ranks has a **Legacy labels** block: each label in words, its
  score in every Managed library and where it sits on the ladder. **Rank it like** (never replaced, just above or
  below a rank) works the score out and stages it on Changes; **Prefer legacy files over low ranks** keeps legacy
  files against Tier 7 and lower. The Score override form on Changes names each label and links there.
- Ranks, What if and Legacy labels name ranks as the ladder does ("x265 Tier 7 WEB (PiRaTeS, Sartre)"); a staged
  legacy label says where it will sit after Apply. A color legend for the bars; the reading guide is folded.

**To fix**
- **Let the upgrade search replace it…** for legacy-labeled files a new copy would fix: Audio language rows (the
  first track isn't a language you want, or none is) and Encodes far smaller rows of a legacy x265 file. An amber
  confirm lists each file and its reason, then puts the new label `LEGACYREPLACE` (scored 100, under every rank) on
  it, so the upgrade search may replace it with a new copy. At most 200 files a press; only the files the confirm
  listed are written; **Undo this run…** on Activity log → Undo puts the labels back. The plan adds its format:
  apply it first. New CLI command `relabel-replace`.
- **Audio language:** a title that names a wanted language, like *Johnny English* tagged English, is no longer
  flagged. For "English is in the file, just not first" the advice leads with the fix that downloads nothing: the
  preferred audio language in your media server (Plex, Jellyfin or Emby), per user; MKVToolNix stays in the Advanced
  fold. The two "not first" bands say how they differ.
- Every tab starts with **Review all N one by one**, counting the same rows as the tab. A row's own advice sits in
  the row and a band only over rows that share it; shorter rename advice; advice names only buttons the row has;
  the release group is named as one (*group NTb*); the bulk bar says *Tick rows to use these* until a row is
  ticked; *Settings → …* places in the advice are links.
- Review one by one: a narrower card, a progress bar you can see, one way back, a link to the hidden rows.

**Status, Library and Wanted**
- Status: To decide's two tiles share the row evenly; the Setup banner no longer repeats the *Next step* line (Hide
  moved onto it); *Press Apply in Unraid*; the size bar in Recent upgrades says what it shows.
- **Wanted**: **Check again** is in the toolbar; Calendar and Collection gaps have their own lead; on All libraries
  each library's tab shows its count; the calendar's counts match its rows, and *The rest:* links to each library's
  own list. A release kept in several libraries (HD, 4K, anime) is one calendar row with the libraries as pills, and
  the calendar says it uses the 24-hour clock.
- **Upgrades**: a title going back and forth has **Interactive Search** and **Skip in upgrade search** on its own
  card (as on To fix).
- **A title's seasons**: on a phone, Unmonitor…, Rename… and Skip fold under **Season N actions**.
- **Storage**: Space hogs' phone card keeps the file's name, and the sorted pill shows its direction; Copies side by
  side shows one library under the other on a phone.
- **Mis-scored files** explains renaming in full once, then in a short line. **Trends** shows "not in the last
  audit" for a library the audit didn't cover, not a flat 0.
- **Setup** says "7 of 10 needed steps done, 3 to go." In the wizard a saved key's field says it is saved, helper
  cards are blue, and Explain's and Add one by hand's labels sit left in a short column.

**Settings and System**
- Each Save button says what it saves (*Save libraries…*, *Save general…*, *Save queue rules…*); the forms send the
  same fields as before. Other profiles to score on its own line; the language guards explained once above the
  table; an open Integrations card has a Close button; Rules cards one to a row; the password form has a Save row.
- Schedule: the upgrade search's pace sits under its row in two columns (Pace, Fix searches).
- Media servers opens the server that has libraries picked.
- Indexers: answer times over a second in seconds, the row buttons in their own column; an import rate under 70% is
  amber. Tasks: each job's first sentence, the rest under More. Profiles: a one-line lead with the changes in a fold.
- Weekly report: a To fix → link by Needs you; the storage counts match To fix's. The digest preview lists each open
  alert once.
- Plain words where file names and config keys were (Keys, Config backups, Schedule's torrent jobs, Profiles' Raw
  JSON folds, the Transmission login); the exact names stay on hover.

**Look and phone layout**
- **Result banners close**: every banner (a button's "Done", an error, a note) has an **×**.
- **About this page** opens in the page instead of covering its tabs and buttons; on a phone its chip is a round "i".
- **Phones:** a tab row is one line that scrolls; the Queue's group chips wrap; To fix's area chips stay one line
  each; long card values sit under their label; select arrows have room.
- **Buttons:** a link button is the same size as a button beside it; one radius family; the sticky toolbar, Save row
  and wizard bar have a soft edge.
- **Charts:** an x265 share gauge is solid emerald; size bars start at their center line, with the scale on hover;
  sparklines fade; the codec caption has color dots; Disk space marks 80% and 90%.
- **Light theme:** pill and row-button hovers keep their contrast; bar tracks and code blocks show on white.

**Safety**
- The upgrade search's replace label writes only the files its confirm page listed; two files of one name are two
  rows, and a legacy-labeled small file gets no red Replace file….
- The size check keeps up to 300 legacy rows apart from the real groups' 300. Group-audit now compares legacy x265
  files with each other.

## Version 1.0.5

Built from running 1.0.4 on a real library and from a second page-by-page review at desktop and phone width. It fixes
language guards that flagged good files, adds the fix searches, the quality-label fix and three weekly reports, and
makes every page read and fit better. Nothing new turns itself on.

**Language and formats**
- **Fewer false language flags.** A film in its own language is no longer flagged when the file name says nothing
  about a dub and Radarr lists a foreign original, or when the file has subtitles in a language you want.
- **AI dubs and the Polish guard.** A new **AI dub (block)** format catches AI dubs in any language, and the Polish
  guard catches `PL.Ai`.
- **More naming tricks caught**: language words before HDRip, REPACK and the like, a language code just before
  `-GROUP`, dub words in many languages, and lists of Indian languages.
- **Extras are not a penalty.** "+ Extras", "with Extras" and the like no longer score -10000 (a real library had
  252 good releases hit by it).
- **Mis-scored files** no longer flags a group ranked only for some sources when the file is from another source.
- **Copies side by side** sorts HD and 4K by the measured frame, not by the quality label.

**New: fix searches, the quality-label fix and weekly reports**
- **Three fix searches in the upgrade search: wrong audio language, 4K HDR and broken files.** Each is a new lane,
  off until you give it searches a day in `sweep.lanes` (`language`, `hdr`, `badfile`). *Language* searches files
  whose name marks a wrong language (a language guard lowers their score), so a right-language copy wins; *4K HDR*
  searches 4K files with Dolby Vision and no HDR10 fallback, SDR or generated HDR where the profile scores a clean
  HDR copy higher; *Broken files* searches files the import check found broken where the arr would take another
  copy, and rests a title 90 days when the same release comes back or after 2 empty searches. They only search,
  never on a Read only library. **Upgrade search** says which kinds upgrade and which fix, what each would search,
  and lists the files a search can't fix (a wrong language the name doesn't show, a file already as good as its
  profile wants) with a link to their title's **Replace file…**; `sweep --preview` and `why-not` show the same
  ([upgrade search](docs/upgrade-search.md#what-it-searches)).
- **The fix searches are set on Settings → Schedule**, on the upgrade search's row: a field for each (*Wrong audio
  language*, *4K HDR fix*, *Broken files*), searches a day, blank or 0 for off. Turning one on asks first on the
  Schedule's red confirm; raising, lowering or turning one off is an ordinary save. Only those three settings
  change, and Roll back… and the saved message name them in words.
- **Set to 1080p… on To fix → 4K HDR.** A file the arr labels 2160p whose video is smaller (1920x800 held as
  Bluray-2160p) gets a button that sets its quality label to the same source at its real size (1080p, 720p or 480p,
  from the arr's own list). The section's bar sets the ticked rows; the title page's Diagnostics has it too. An
  amber confirm lists each file, old label → new, with a tick box the page and arrtool both check. Only the label
  changes (no rename, no search), each file is read again right before its change, at most 200 files a press, and
  every change is journaled first. Undo is on the command line only: `fix-resolution-label --undo JOURNAL` puts them
  back. Libraries follow repair-quality's rule; a Read only one says why instead of the button.
- **Three weekly reports on the Schedule, with their results on the page.** RSS load report (each library's RSS
  checks and grabs in 30 days, and the idle ones, where RSS can be turned off in the arr) shows on **Indexers → RSS
  load per library**; Blocklist report (the blocklist by reason, entries from indexers no longer set up, good
  releases blocked only for stalling) and Removal regret report (queue-cleaning removals that scored higher than
  what came in later, and hours from grab to removal per indexer) show on **Queue**. They only read, are off until
  you turn them on, run Sundays, and have Run now; before a first run, or with nothing to compare, each says so.

**New: several servers of one app**
- **Several servers of Bazarr, SABnzbd and NZBGet.** Their card on Settings → Integrations has **Add another…**: the
  server already there keeps its settings and saved key, and each server gets its own row (address, folders,
  Bazarr's libraries and lowest score, its key fields, Test for NZBGet, **Remove this server…**). Settings → Keys
  has a row per server. Every check reads each server: usenet-audit names it, the upgrade search waits while any one
  is paused or can't be read, the Apps check lists each, and every server's folders are never walked, moved,
  quarantined or deleted in. **Resume** names its server (`act --do=sab-resume --client=NAME`). Other apps stay one
  each ([why](docs/integrations.md#several-servers-of-one-app)).
- **Several qBittorrents.** qBittorrent's card has **Add another qBittorrent…**, with a row per server (address,
  `path_map`, login fields, Test, its own buttons switch, **Remove this server…**). Every server is read (any one
  unread: nothing is decided), cross-seeds are found across servers (same hash, same files or a hardlink), and a
  torrent leaves its client only when it is in the server the arr's download client points at. A second server's
  buttons are off until its own switch is turned on behind a danger confirm; every button, job, journal entry, mover
  and space pause hold, and Undo names its server, and the per-confirm cap counts all servers together. Old configs
  with one qBittorrent work as before.
- **Posters fill faster.** The poster cache fetches up to 5,000 missing posters a night (a field on Schedule) and
  refreshes each at most every 30 days, 300 a night, so a big library has its posters in a night or two.

**Pages that explain themselves**
- **Changes to apply reads at a glance.** One answer at the top ("Everything is applied: Radarr and Sonarr match
  your settings.", "12 changes ready in 2 libraries: review them, then Apply.", out of date, no plan yet…) and at
  most one line under it; What Apply changes lists only the libraries that change, and no table when none does; the
  formats you didn't build are a calm optional list (one sentence each, library and score, the recommended button
  always first, conditions in a Details fold, one **Use all N recommendations**); what the plan holds back says
  what, why and how to fix it, and a library's fold names it; finished or empty steps fold to one line. Nothing else
  changed: the same buttons, confirms and gates.
- **Plex, Jellyfin and Emby cards, clearer.** Each card says what it is for (the libraries check, and the date fix
  that puts back an upgraded title's original date added so it stays out of Recently Added), asks **How does it log
  in?** (only what the server really takes: a token for Plex, an API key for Jellyfin and Emby; the variable's name
  in an Advanced fold), shows a **Date fix: ready?** checklist with one fix per missing step, and lists **Libraries
  the date fix may change** as tick boxes: every library the server's last check listed, each with the Radarr or
  Sonarr library that feeds it, the fed ones ticked while none is chosen. No typing names, and no Leaving Soon
  needed; the list is still `sections`, so configs are unchanged. Turning the date fix on stays on Schedule
  ([integrations.md](docs/integrations.md#plex)).
- **Settings → Schedule says what every job does.** Each row now leads with "Reads only." or "Changes things:", says
  what it looks at and what it does with what it finds, and links every page or setting it names (To fix sections,
  Queue, Settings → Integrations, the guide's sections); the torrent tag and category jobs explain "unlinked" and
  drop the qbit_manage jargon, and their write ticks say what ticking does and where the Undo is.
- **Schedule's writer rows list what they need.** Mover pausing, space pausing and category moves list their two
  requirements, each marked met or not from your config; queue cleaning's tick says what it changes, what it removes
  and never removes, and where to look first; the upgrade search's help says searches a day is a ceiling on the
  pace, with the most the saved pace allows.

**More settings on the page**
- **A job's time limit is a field.** Settings → Schedule → a job's **Change** fold has its **time limit** in minutes
  (blank: the built-in limit, shown gray in the field). A job that ran out of time on Tasks links to it, instead of
  JSON to paste into the config file.
- **Read only libraries: what may still reach them** on Settings → Libraries: per Read only library, tick boxes for
  **Renames**, **Quality label fix** (To fix → 4K HDR's Set to 1080p… on a rename-only library links here now),
  **Upgrade search** (missing and cutoff searches only) and **Queue cleaning**. Ticking a new one is a red confirm
  naming the library and what it lets through; unticking is a plain save. Nothing is ticked for you.
- **Files and checks** on Settings → Rules: cards for the Quarantine buttons (most files a press, how long files wait,
  and **Turn Empty expired… on…**), the integrity scan (files a run, time for one file, decoding the start and end,
  when a run stops, Lidarr's tracks, and **Turn Replace corrupt file… on…**), the deleted file check, the Apps check's
  alarms, the watch audit and the subtitle check's languages. Each blank field shows its default; both switches are
  red confirms.
- Keys, passwords and logins stay on Settings → Keys, and `decisions.allow_untested_arr_versions` stays in the config
  file only, on purpose.

**Layout and small fixes**
- **Storage** has its filter row aligned and no focus ring on the moved-to message.
- **Thousands separators** in counts across the pages (12,345, not 12345).
- **Save rows** have as much room under the button as above it, and on Schedule a job's name and its pill sit on one
  line.
- **Settings tabs** start with Libraries, and every Settings link names its tab (Settings → Schedule, not just
  Settings).
- **Setup** gives its Step column the page's width again, a safety check's two ways out are a list, and the
  sidebar's Setup count is recounted after any button press, so every page agrees with Setup.
- **Title page** toolbar aligned; the weekly report's gauge fits a phone; folds fade only.

**Second look at every page (desktop and phone)**
- **Phone layout.** Tables become cards on a phone, toolbars, tabs and chips fit as grids, phone footers stack (the
  action full width, Cancel under it), pills wrap, and logs and commands wrap instead of running off the page.
- **Shared parts.** **Undo this run…** with nothing to put back is a blue note, not a button; held is amber and
  links to its Config check row; "Times are in UTC" is an amber card with its steps; filter rows are one height with
  a small clear button; fold arrows sit on the left everywhere; counts and arrows never break from their words.
- **Confirm pages** have no tab strip, say plainly where new names come from, lead a queue removal with the release,
  its library and why it is listed, and Replace file… names the episode.
- **Status** counts each item once ("9 broken now · 11 more problems"), the safety check card has two short steps
  and one button, and the upgrade search tile is one word.
- **To fix and Review one by one** give first buttons that match the advice, name titles and ranks instead of ids,
  and no longer show an empty advice box.
- **Queue**: Needs you is amber and its Why says the arr's reason in plain words first; rows carry their size; the
  removal rule is in About queue cleaning.
- **Changes, What if and Why not**: a failed last Apply is said first, in red, at the top and on the Apply confirm;
  counts agree between the steps and the confirm; What if starts on pick a rank; Why not says what its buttons do.
- **Library pages**: Mis-scored next steps, Storage counts and episode names, calm title page rows, one Upgrades
  legend, one Trends audit age and one Wanted freshness line.
- **Ranks, Profiles, Templates and media pages**: differences said once, phone cards with scores on one line,
  Profiles' staging on a grid; the date fix's turn-on step said once; Leaving Soon's reasons in one set of words.
- **Apps, Indexers, Tasks and About**: Apps' settings matrix as cards on a phone, states as pills, fix lines start
  with a verb; Indexers leads with one plain line; Tasks leaves room for Run now; **About and support** has one
  heading and a facts table.
- **Activity and the setup wizard**: one row shape on step 5, an amber refused key on step 2, Next as the primary
  button, plain words for steps 3 and 6, and a Buttons pressed tab on Activity.
- **The setup wizard can change an app's address.** On step 5 an app already in the config has its address in a
  field; a new one is checked as a new app's is, saved by the wizard's Save (nothing else on its card changes) and
  listed on Review and the confirm page as *address: old → new*. A key saved for the old address is never sent to
  the new one: the row's key field saves it for the new address.
- **Settings**: a save with no edits is a note, keys say which job read them, Remove… is last, steps to do are
  amber, mute and roll back confirms name what they change, and the digest time reads HH:MM.
- **To fix's badge says what Status says.** The sidebar shows two small counts on To fix, red for broken now and
  amber for the other problems (*9 broken now, 11 more problems* on hover and for a screen reader), and To fix's
  headline uses the same two numbers. Status, the badge and To fix share one count.
- **Number fields show their default.** A blank number field on Settings (Integrations, Rules, Schedule) shows its
  default in gray, such as *3 (default)*, instead of a "Blank: 3 (the default)" line under it.
- **Set to 1080p… can be undone on the page.** Its run is listed under Activity log → Undo with **Undo this run…**:
  a dry run lists each label still as the run left it, then a red confirm with a tick box puts them back (at most
  200 a press, journaled). The Set to 1080p… confirm names that button, and says a file name such as
  *[Bluray-2160p]* keeps the old label until the file is renamed (on Mis-scored files).
- **Clearer failures on Media servers and Leaving Soon.** A failed Plex check is the first thing Media servers says
  (not an older "agree"), and a Leaving Soon sync that stopped says so at the top, with the fix for its media server.

**For contributors**
- **Layout check.** `tools/layout_check.py` crawls the demos in headless Chrome at 1400 and 390 px and fails on
  squeezed text, sideways overflow, overlapping controls, clipped text and 5xx pages. Run it before every release
  (CONTRIBUTING.md).
- **Demo fixtures** agree with each other (one plan behind the staged log and counts, the title's own files in the
  rename preview), and the README captures use the page's reduced-motion rules.
- **Tests** use made-up notification tokens instead of the providers' documentation examples.
- **`make.py --broken`** also has Plex refusing its token: a failed Plex check on Media servers and a failed Leaving
  Soon sync, each with its fix.

## Version 1.0.4

Built from a page-by-page review of the whole interface and a full bug test. The theme: every page says what is true
now, every suggestion has a button or a plain reason why not, and nothing new turns itself on.

**Pages say what is true**
- **One answer everywhere.** Status, To fix, Mis-scored files, Tasks, Apps, Upgrades and Wanted now count the same
  things the same way ("N files in M groups", one upgrade-search state word, one name per number). Old results from
  before an update are marked as such, a report that only found something is a finding and not a failure, and a safety
  check with no path set says "(no path set)".
- **Title pages and Wanted.** A title page gives one answer about its upgrade (hero, Why no upgrade?, Seasons), and
  Wanted lists what you can get now.
- **Apps and Indexers.** Counts, reachability and health agree. The arrs' Allowed Hosts message is an optional note.
  Indexers' lead counts what was actually read, and its tables say where each number comes from. Apps has working
  links, folds and fix confirms, and says which libraries are set to Read only.
- **Time and reports.** With no `TZ` the container runs on UTC and the pages say so. The weekly report, Trends and the
  Activity log use one time zone, and an earlier week reads its numbers at the end of that week.
- **Color and phone layout.** Amber means only "needs you". Findings has its own blue pill, waits and Read only
  libraries are gray, a selected filter is the accent color, and on a phone Wanted's library tabs fold into one
  select. The sidebar's Settings link has its gear again.

**Changes, Profiles and plans**
- **Format choices explain themselves.** Each format of yours the plan would take over shows what it matches and what
  we recommend, with **Use the recommendations (N)** to stage them all at once. The press comes back to its own row,
  and "ladder" is now "rank formats" or "group rankings".
- **Plans stay honest.** A plan made by another version, or before new rank data, is out of date and says why. Plan and
  Apply show a neutral "running" box, Apply's confirm leads with what you staged, size floors no longer fail Apply's
  check by arriving late, and Changes lists only the libraries it can change.
- **Profiles say what Apply sets.** The Managed column is "Set by Optimizearr", and a Managed profile that already
  carries scores is handled and explained.
- **Ranks, What if and Explain.** The Ranks lead is right about "rank" and order. What if starts where the group is and
  says what moving it really does. A saved rank move this version leaves out is said on Ranks. The LQ rank has one
  name, Suggested ranks lists recently grabbed groups first, and Templates say which scores fit.
- **Add a change starts blank**, and the decision pickers start on "pick a decision…".

**Fixes, Wanted and the Naming fix**
- **To fix gives advice that fits each row** (audio language, a looping row in Review one by one, the Naming fix, an
  x265 file that matches no rank) instead of one generic line.
- **The Naming fix keeps its place.** Step 2 stays done after the pilot and counts only when arrtool's own record says
  so. From Setup, one link opens Changes with the x264 choice staged for you to confirm, and Setup's step says where
  you stand.
- **Legacy import tag.** A file whose group is a label Optimizearr gave it (`LEGACY264` and the like) shows a small
  **legacy import** tag linked to a Help entry that says nothing is wrong with the file.
- **Upgrade search.** Held and unreadable checks name the real cause, the Finishing and Stopped states match the pages,
  and the lists say what they hold.

**Undo, backups and confirms**
- **Undo an apply says which Apply each backup came before**, never compares a backup with itself, and Restore… says
  what it does to titles. The Applied and checked card links its undo, and each saved config copy has a one-line note
  about what the save changed.
- **Confirms say what stays and what can't be undone**: Turn delete on… (Leaving Soon), Rotate… on the viewer key,
  and the queue, Copies and Schedule confirms say what really happens. Quarantine says where its undo is.

**Settings and Setup**
- **Settings says what is true, and a save comes back where you were.** A form opened before something else changed is
  refused with a reason. Libraries show what each row does and, with discovery, the address found at the last Apps
  check. Integrations and Rules are cards, gray placeholders are only format hints, and Schedule says what each job
  does now. Notifications, General and Import read plainly.
- **Safety checks.** One way to the fix when a cache, mover or parity check can't be read, each row says whether this
  container can see what it reads, Folders explains both sides with an example, and Save… no longer always fails.
- **Setup wizard.** Each step says what is true now (a library the last check couldn't reach, an exact Review), Review
  and step 2 are exact, and the wizard no longer turns off language guards because of a library's name.
- **Login help** is in one place, and the read-only viewer help leads with what it is for.

**Other pages**
- **Storage, logs and job rows.** The integrity view after a run that checked nothing says so, the Service log has no
  Tasks button it can't use, and job rows say what is true.
- **Media servers and Leaving Soon.** Plex, Jellyfin and Emby say what is really set up, and the Jellyfin and Emby
  pages are laid out as Plex's. While Leaving Soon is off the page says so once, with the real steps. Jellyfin and
  Emby tabs no longer dead-end in the image.
- **Help** lists every sidebar page, defines the upgrade search and its four kinds, and has entries for the Naming
  fix, Quality profile, Remux, Writers, Dictionarry, Hardlink and Legacy import. The Rank ladder's Explain column is
  no longer empty in the image.

**Bug-test fixes**
- A format of yours whose only condition is a codec or container written with word boundaries (`\bAVC\b`) reads as a
  codec or container on Changes, so its recommendation is zero for a codec.
- A refused Connection save keeps what was typed behind an id, as every other card does, so a link can't pre-fill it.
- Removing a staged rank move is refused when it would leave a later staged move unused.
- Settings drift and the Apps matrix use the one 4K rule (the library's `uhd` setting, its pack and profiles).
- A bare `/settings` opens the same tab as the gear, and Settings → Rules links Leaving Soon's steps only while it is
  off. An old "job failed" alert for a report that only found something is no longer counted.

**For contributors**
- A review demo the size of a real install: `docs/screenshots/make.py --unraid --big`, with `--state applied|staged`
  and `tests/_bigdemo.py` to test pages against it. Its headline numbers are tested against the pages they link to.
- Every README and docs screenshot is made again from the final pages.

## Version 1.0.3

- **Changes to apply reads as tables.** What Apply changes is one row per library (formats, profiles, other changes,
  the files the upgrade search may upgrade and the space), instead of a paragraph each. Look at these first is one
  table of the formats this tool didn't build, grouped by library: each format's scores in one short cell ("+2800 in
  3 profiles"), its choice and its buttons lined up; how to choose is folded. Apply sits in one box with the count of
  ⚠ to read first, and What Apply does and doesn't do is folded under it.
- **"Plan is running" and the Deleted file check show their time**, not `<time title=…>` as text.
- **Apps: archived library copies are never a problem.** An old copy kept for reference (`_archive…` or
  `"archived": true`) no longer shows as Not reachable on Apps, Status, the sidebar or To fix; Apps lists them in one
  fold with their state, and Stop checking… for one that can't be reached. Each app's findings now fold on their own,
  open when one is a problem.
- **Setup: done steps keep their numbers**, so a list with step 7 done before step 6 no longer jumps from 6 to 8.
- **Tasks: a missing setting is "needs setup", not "failed".** Torrent check without a client's Folders and File
  integrity scan without Folders say what to fill in and where. Tasks counts them ("1 need setup"), its legend says
  amber also means a setting is missing, Status's Tasks tile says how many need setup instead of "all OK", and a
  failure alert that turns into a missing setting says so instead of "ran without an error". The Tags, import lists
  and new seasons report's findings show as Findings, not a failure.
- **Settings → General → Folders.** Where the arrs' media folders are mounted in this container
  (`storage.path_map`) is a field on the page, saved like the other settings (a confirm page, the old config kept,
  checked first). File integrity scan, Quarantine and the storage report's "needs Folders" links go to it.
- **Tasks: a job that can write says why it has no Run now** ("runs on its schedule only (it can write)"), instead of
  an empty cell.
- **Config check: a plan not applied yet is said as one** ("radarr doesn't match the plan yet (48 changes not
  applied)", with Changes to apply as the fix), not as a format edited in the arr.
- **Indexers: Disable… and Lower its priority… show at once.** The row says what was read back from Prowlarr until
  the next Apps check, instead of still showing the indexer on. The scorecard shows the new priority too, after Set
  the suggested priorities…, Lower its priority… or an Undo.
- **Media servers → Plex:** where its address and token are set is its own line.
- **Indexers: Set the suggested priorities….** One button under the Indexers table sets every suggested (orange)
  priority in Prowlarr. The page's lead names the suggested number and that button; an indexer's own Lower its
  priority… (which sets 50, the lowest) says so, and isn't repeated on scorecard rows the batch already covers. Its confirm page lists each indexer's priority now and after; an indexer whose priority was
  changed in Prowlarr since the scorecard read it is left alone. Each change has its own Undo on Apps → Changed from
  this page. The numbers come from the scorecard itself, never from the page's request (docs/write-gates.md).
- **Long pages fold per library:** Profiles (every library, with Quality sizes folded inside), What if, Leaving Soon's
  last run and Templates. Profiles no longer says the quality-size units twice.
- **To fix rows read in short lines:** a Remux row says held as → should be, then why, then the release name, each on
  its own line; a meaning and a command every row in a section shares are said once above the rows, and "run on the
  server" sits on the command's own line.
- **Broken imports: a short episode is judged against its season too.** An episode is "cut short" only when it runs
  under half of both its series' runtime and the typical runtime of its season's other episodes (two or more, not
  counting the episode itself), so a show whose episodes all run shorter than Sonarr's series runtime no longer
  flags every episode. The next import check drops the old rows.
- **Broken imports: a small file is a maybe, judged by its real frame and its season.** "Mbit/s overall" uses the
  video's measured size, not the arr's label; an episode is flagged only when it is also under half its season's
  typical bitrate (a compact x265 anime season flags nothing, one odd 30 MB episode still is), and an HEVC movie's
  floor is 0.5 Mbit/s. It reads "small for 1080p, maybe too small: play a minute of it".
- **To fix groups broken imports by problem:** short, low bitrate, no sound, unreadable and wrong resolution label
  each have their own advice, so "by advice" puts them together; the file name is its own line.
- **4K HDR: a 1080p file held as 2160p is no longer "SDR at 2160p".** The check reads the video's real size: a file
  under 3000 pixels wide *and* under 1700 high is said as "labeled 2160p but the video is 1920x1040: not a 4K file"
  (a 4:3 4K file such as 2880x2160 still counts as 4K), with the same advice as the import check's wrong label
  (Interactive Search, or Replace file… on the title page, or Hide it) and an Open the title link.
- **Settings → Libraries: Keep and Efficient tick boxes.** Each Managed library with a ladder (not 4K, not anime or
  language guards only) has "Per-title copies: Keep, Efficient", saved like the rest of the row; ticking one gives
  that library's title rows their Stage button (the plan makes the profile copy). A library that can't have them
  says why on its row.
- **Storage: why a big file has no Stage: Efficient button is said plainly.** Each library without one gets its own
  open note: why (Efficient not ticked, Read only, a 4K library, or a Type that builds no copies) and the one thing
  to do, with a link (Tick Efficient on Settings → Libraries where it can be ticked), and why it matters (a file
  that already has the best rank its profile asks for is never searched again, however big).
- **Storage ideas from watch history: the advice matches the buttons.** A Keep or Efficient idea shows only the
  button it names; in a library without that copy it says why and links Tick Keep (or Efficient) on Settings →
  Libraries, or says plainly that a Read only, 4K or anime library gets none.
- **Config check on many libraries:** one line per library, and the message no longer gets cut off mid-word.
- **Indexers → Prowlarr sync:** an Open in Prowlarr ↗ link, plainer words for "no app" and "two apps", and Sync now…
  (the same confirm as on Apps) above the table when a library differs from what Prowlarr syncs.
- **To fix → Storage ideas: torrent rows name only buttons that are there.** With the torrent buttons off they say
  to remove it in the torrent client and point to the note at the top; the garbled "(turned on at …)" is gone. The
  qBittorrent signals row says how many torrents wait to be tagged and how many runs in a row it takes, with a link
  to the job.
- **Queue: a Usenet download that needs you** opens Radarr's or Sonarr's queue (Open in Radarr ↗) and says plainly
  why there is no Import… here.
- **Storage → Copies:** a series pair says "22.2 GB back if the sonarr copy goes (a whole series is deleted in
  Sonarr)", with Open the title and Open in Sonarr ↗ on its row and how to do it said once above the list, instead
  of "Delete the sonarr copy" with no way to.
- **Changes and Storage explain their words:** "files below their profile's target score" instead of "below
  upgrade-until", and ladder, upgrade until score (and Keep and Efficient on Storage) are linked to Help.
- **Apps: Stop checking… is offered and checked from one list**, so a shown button is never refused.
- **Empty pages with staged edits say the one thing to do:** "Turn it on under Settings → Schedule. The one-press
  button is off here while Changes holds staged edits.", once, instead of two sentences that disagree.
- **To fix → broken imports:** no empty paragraph when only the meaning is shared.
- **Setup wizard, step 6: File integrity scan's note has a working link** to Folders on Settings → General, instead of
  showing the link's markup as text. Its search line links Settings → Schedule.
- **Tasks: a failed run's dot is red again**, not green.
- **Status and Setup count only the steps needed here.** A step Setup lists as not needed (naming and x264 with no
  Managed library, say) no longer keeps "Setup 7 of 7 done" on Status, is never its "next", and no longer holds back
  Setup's Turn on… for the upgrade search or its warning.
- **Pointers that lead somewhere:** Naming fix's "Stop it" goes to the upgrade search, and its login line links
  Settings → Login; Keys with nothing to show links Settings → Libraries, Settings → Integrations (where Plex,
  Tautulli, Seerr, Bazarr, SABnzbd and qBittorrent are set up) and the setup wizard.
- **Setup wizard, step 2: a library added by hand gets its API key field at once.** Its row appears in the table above,
  with the same key field and Save and test as the others: the key is saved for the address it was added with and
  tested there, before the last step's Save writes the library.
- **Changes to apply: no ⚠ when nothing is left to look at.** With every format decided, the table's heading is
  Formats you decided; the Keep / Efficient note points at Apply… under What Apply changes.
- **Buttons that open a confirm page end in "…"**: Setup's Turn on… and a notification target's Remove….
- **A link to a job on Settings → Schedule opens that job's group** (every group still starts folded otherwise), in
  every browser.
- **Errors and hints say where to fix them:** Leaving Soon's "needs a media server" links Settings → Integrations and
  Settings → Rules → Leaving Soon, and a failed collection write is an error box with what to check; the media
  servers' "no library covers it" links Folders on that server's card, and "Check now" / "Check again" buttons
  replace "Tasks has Run now" (Jellyfin and Emby now say why their last check failed, as Plex does); the Deleted file
  check, Prowlarr's indexer health and the Cloudflare cache say each error in words with its fix; the arr backup
  check links the connection setting and says what to do about a backup that fails its check; Prowlarr sync's "not
  read" links its row on Apps; the empty Profiles and Wanted pages link Settings → Libraries and the wizard; File
  integrity scan with no folder map names Folders on Settings → General; Setup's hints link the Settings place they
  name.
- **Negative scores are red again** on Upgrades, and in light mode the codec, quality and protocol tags stay outlined.
- **Light mode: the dark sidebar and header use their own colors** for "off" words, focus rings and lines, so they
  stay readable.
- **Changes: the format table's buttons wrap inside their column** on wide screens; the Apply box and each library's
  row in the table read as bands.
- **Screen readers keep every card table's meaning on a phone**, not only the plain ones.
- **Indexers: Set the suggested priorities… skips an indexer deleted in Prowlarr** and names it, instead of stopping;
  with nothing to change it says so before the confirm page; its count leaves out a name two Prowlarr indexers share
  and stops at 20, as the write does.
- **Long tables fold:** Leaving Soon's Past the grace period (each path wraps; a folded row's tick box still counts),
  the Plex and Jellyfin / Emby date fix runs, and a title's history.
- **Page markup:** a line holding a button is no longer a paragraph a browser splits in two (an empty line under
  Naming fix's, Leaving Soon's, Setup's and the wizard's buttons is gone); an empty page's heading keeps its own
  margins; phones get the tighter card padding again; Naming fix's two lists have names for a screen reader; an
  unknown release group's name is readable; a pill that wraps keeps a rounded box.
- **Search, sort and filter on more pages**, all with the same filter box: To fix finds rows by title, detail, path or
  library; the Activity log by what, type or result, and one library; Leaving Soon by title, why or path, one library,
  and in title, grace deadline or size order (Last run and Past the grace period); Storage's Space hogs by title, path
  or codec, with a sortable score column; Copies side by side by title or library, sorted by title, size or space
  back; Indexers and Release groups by name, with sortable Release groups columns.
- **A filter that finds nothing says Nothing matches**, with a Show all link, instead of "all clear". Pages, sort
  headings, downloads and a button's way back keep the filter (To fix kept only the library before). To fix keeps
  every tab while a search is on, so the search reaches the other tabs too. With a library picked, the words name it
  ("Nothing matches “x” in radarr", "No problems in radarr right now"). Queue and Mis-scored files say Nothing
  matches too, instead of "The queue is empty" or "No mis-scored files"; Indexers shows no empty table under it; the
  Activity log's journals and its Undo count follow the search; Leaving Soon's empty Past the grace period still says
  no title is past it; Storage's Show all and its new clear link drop the library as well.
- **To fix now remembers its library filter**, as Storage, Queue, Upgrades and Mis-scored files do.
- **Indexers: the search box filters the whole page**, above every section: Prowlarr indexer health, Prowlarr
  sync (by library or any indexer a row names), the scorecard, All indexers (opened while searching) and Release
  groups; each says Nothing matches when the search leaves it empty. The All indexers fold sits in the health card
  again, not in the sync card after it.
- **Upgrades: a search that finds nothing says Nothing matches**, instead of "Nothing for you to do"; a search that
  finds imports but no looping title says so; a library filter names the library in the answer.
- **Indexers: "set just now" survives a restart.** The priorities set from the page are read back from the actions
  journal, so the rows and Set the suggested priorities…'s count agree after the container restarts. The journal is
  read once and again only when a journal file changes, only its priority lines are parsed, and a press is found
  however many other lines that day wrote after it.
- **One key variable per library.** Setup wizard step 2's Add by hand (and the key test behind it) and Settings →
  Libraries → Add a library refuse a key variable another library or app already uses (Prowlarr, SABnzbd, Plex, a
  download client...), so a key typed for one can't replace another's. The refusal suggests the blank field's
  variable only when that one is free; otherwise it asks for another name.
- **A long search in another alphabet keeps its place**: To fix's buttons and Hide, the Queue and Mis-scored files
  come back to the same filtered page with a search of up to 100 characters in any script (before, a long
  non-ASCII search sent them back to the plain page).
- **Indexers with no scorecard yet** shows its search box (and clear) above the Prowlarr health and sync it filters.
- **Settings → General → Folders keeps the `_` comment lines** in `storage.path_map` when it saves.
- **Settings → Libraries: a type change and the Keep/Efficient tick boxes in one save** follow the new type: a
  library switched to Read only or Language guards only keeps its per-title copies setting as it was.
- **4K HDR: one season with files of two sizes labeled 2160p** gives two rows that hide on their own, not two rows
  with one Hide.
- **Indexers: Set the suggested priorities… with more than 20 suggestions** sets the first 20, then the rest on the
  next press (before, the second press was refused until the scorecard ran again). The lead says how many numbers
  the button sets.
- **Setup wizard, step 2: an address the key test can't use** (with a `?` part, or a path over 80 characters) is
  refused at Add, with the reason, instead of failing at Save and test. Step 4 says to press Read the profiles before
  it talks about tick boxes.
- **Docs:** Copies side by side's Delete this copy… is for movies (a series pair links to Sonarr); the 4K HDR list
  names the not-a-4K-file row; `test-key` lists `--url` and `--draft-lib`; integrity-scan points to Folders.
- **One key variable, one user.** A variable a key, token or password is read from now belongs to one library, one app
  or one notification target. An Integrations card (Seerr, SABnzbd, Plex, a download client...) refuses a variable
  another library, app or target already uses, including the one a blank field would take, and says why; so does Add
  a notification target. The setup wizard refuses a library added by hand whose variable an app picked on step 5
  uses, never offers that variable as an app's key, and checks an older draft again. Two libraries that already
  share a variable in your config are left as they are; only a new or changed field is refused. The suggested name
  is always one you can use. qBittorrent's user name and password can't be read from its own API key's variable
  either. When the wizard takes a library you added by hand out for this, step 2 names it and says which library or
  app already reads its variable.
- **A notification target's saved token stays with that target.** A second target naming the same variable no longer
  gets the first one's token or URL: the saved value then shows "saved for another address" until you save it again.
  Tokens saved before this update keep working.
- **Settings can't undo another tab's save.** A Settings form drawn before another tab saved, before the file was
  edited by hand or before a change was staged on Changes is refused with "the settings changed since this page was
  drawn: reload it", instead of putting the old values back or taking the staged change out. A library taken out of
  the file by hand since the page was drawn is refused in words, not an error page. Settings and the setup wizard
  read a hand edit as soon as you open them, so a page opened after the edit saves at once.
- **Read only → Managed is always staged on Changes**, whichever form sends it (before, a form without the Libraries
  tab's marker saved it at once).
- **Stop checking… is refused while another setting names the library**, with the same words as Remove…, and Add a
  library refuses a name a setting still holds (a protected list or Leaving Soon), so a new library never inherits it.
  Apps then shows that setting, linked, in place of the button. Only settings that really name libraries count (the
  protected lists, Leaving Soon's libraries, Bazarr's and sub-audit's libraries, the Apps check's skip list and 4K
  pairs, a media server's sections, watch-audit's rules): a qBittorrent category or a Plex section that happens to
  share the library's name no longer blocks Remove…, Stop checking… or Add a library.
- **Settings → General → Folders:** a blank save keeps the storage block's `_` notes; the lines keep their order;
  a path on two lines, a second `=`, a `.` part or a hidden control character is refused, and the 50-line limit
  counts the lines as typed.
- **A config file that isn't UTF-8 is refused, not rewritten:** Settings asks you to fix it by hand, and every backup
  keeps the old file's exact bytes.
- **A title page's way back keeps a long search** in any script (up to 100 characters), as the list pages do.

## Version 1.0.2

Plainer words everywhere on the page, a rebuilt Apps step in the setup wizard, and a page for every action that opens on a one-line answer.

Setup wizard and Setup

- **Each app's key field is in its own row on step 5.** Pick an app (or let Look for apps pick what it found) and its key
  field is right there: a one-line field with the key's state (Saved ✓ or not saved yet), qBittorrent's user name
  and password, one per Bazarr. Keys are typed in the step's form and saved with Next, Back or Update; a blank field
  changes nothing and a saved key is never shown back. A refused key says why on its row and keeps the other picks
  and typed addresses. The separate Keys and passwords section and the Show key slots button are gone; Update shows
  the field of a pick changed on the page. The same one-line fields are on the integration cards.
- **Look for apps picks what it found**, so the key fields show at once. An app set to Not now stays so on the next
  look.
- **Optional logins say so.** A download client's user name and password (qBittorrent, Transmission, Deluge,
  rTorrent, NZBGet) read "Optional: leave blank if it doesn't ask for a login" on step 5 and Settings → Keys instead
  of "not set: the jobs fail", and aren't listed as keys still needed. When the client is known to ask for one
  (qBittorrent answering 403 to Look for apps, or a refused login in the Apps check) the row, Review and the Save
  confirm say so.
- **The tab is called Setup wizard**, as every button and page that leads to it already said ("Guided setup" before).
- **Step 3 asks what each library is first:** "What may Optimizearr change in each library?" with its table leads,
  then Files, then Languages. Each language choice is two sentences; the details fold under More.
- **Steps 5 and 6 agree on queue cleaning:** step 5 says it only lists stuck downloads until you turn removals on,
  step 6 lists it as "Queue cleaning (report only)", and the Queue page's private-trackers question says the same.
- **A Managed library with no quality profile picked** gets a note on step 5 and on Review ("its plan will score
  nothing", with a link to step 4); Next and Save still go on. Read the profiles stays the primary button on step 4
  until it has run.
- **Step 2 (static connection):** Add one by hand asks for a "Name for its key (optional)", made from the library's
  name when blank, and says the key itself goes on Settings → Keys. The In the config now table's header reads Type,
  not mode. A static connection's suggested addresses (from Radarr's and Sonarr's own download clients) can be picked
  on step 5; Next refused them before.
- **Bazarr's row is shorter:** each server's libraries fold under one line ("serves: radarr, sonarr · change"),
  with that server's key field under it; a typed address gets its libraries once Update or Next keeps it.
- **Private trackers:** the Others field's example reads "e.g. MyTracker (Prowlarr)", so it doesn't look like an entry.
  The indexers Prowlarr marks private or semi-private come first (ticked), those whose privacy isn't known next
  (unticked), and the public ones are folded under "Public indexers (no ratio to keep)".
- **The wizard returns a refused step to the step that raised it**, not one guessed from the words in the error (a
  library called reports-4k no longer lands on the Reports step), and a write error such as a read-only config
  folder reads "Not saved: Optimizearr can't write to ...", with the exact error kept.
- **Setup's hints say where on the page:** the library step offers the setup wizard or Settings → Libraries (the
  config file's path is on About), the connect step names Settings → Libraries and Keys, the plan step says to read
  What Apply changes and press Apply…, and a library with no quality profile picked is named with where to pick
  one. Times come from each job's schedule ("every 6 h", "nightly"), not fixed clock times.
- **Setup's count:** while no library is Managed, Setup says more steps appear once one is (the naming fix and
  Require x264). The wizard's done page numbers Still to do as Setup does and names Settings → General → Config
  backups for the old config.
- **Status while setting up** says "Setting up: N steps left. Next: …" instead of "All good." The Upgrade search
  tile reads "Setup's last step turns it on" while it is off, the Tasks tile "N reports scheduled", and the Audit
  box names the Library audit and its next run.
- **Settings → Schedule** warns on its confirm, as Setup does, when the upgrade search is turned on before the
  naming fix and Require x264 steps are done (the confirm still saves).
- **Safety checks on Settings → General → Connection.** One row each for the upgrade search's cache, mover and
  parity checks: "Read it from <path>" or "This server has none: don't wait for it". A default Unraid install
  (Host /var/run left empty) no longer needs a hand edit of instances.json to finish Setup's safety-checks step.
  Turning a check off is a red confirm that names what stops being checked; the download queue, disk, indexer and
  arr health checks can't be turned off there. Setup, Status and the Upgrade search's Safety checks point at it.

Libraries and apps

- **A library whose appdata folder is gone** (deleted, or an archived copy added before 1.0.1 skipped those) says so
  on Setup, Status, Apps, To fix and in doctor, with the fix: remove it on Settings → Libraries (the link opens its
  Remove… row; nothing is removed for you), instead of "not reachable" with Run now and Keys.
- **A removed library is no longer named** by the last Apps check, rename preview or Lidarr report as not reachable:
  the pages read those lists for the libraries the config has now, so Setup's step is no longer held open by it.
- **Libraries named "_archive-…" are shown.** 1.0.0's first start could add archived appdata copies under names
  starting with "_"; the tool reads them as libraries, but Settings → Libraries hid them as comments, so they kept
  being flagged with no way to remove them. They are now listed, marked "archived copy", with Remove….
- **An untested Radarr/Sonarr major is said up front**: Test, Apps and the Settings → Libraries row say "Optimizearr
  was tested with Radarr 7, so it reads this library but changes nothing in it until you allow Radarr 8", the key
  `decisions.allow_untested_arr_versions` in small text (no page field; the version gate is unchanged). HolyArrs and
  the read-only apps are said the same way ("This is HolyArrs, not Radarr…").

Changes, Apply and Undo

- **Changes to apply says what Apply does.** Once there is a plan, a **What Apply changes** card leads the page:
  a line per library in plain words (formats added and taken over, Upgrades Allowed, and about how many x264 files
  would then rank below an x265 copy, with the estimated size change), a note under a Managed library whose name
  suggests concerts, music or sports, the things to look at first, what Apply does and doesn't do (no media file is
  deleted, moved or downloaded; what Undo puts back), the next steps and the one Apply… button. Each library's plan
  and the Estimate are folded; the estimate lists ranks best first (six, then "N more"), explains files with no rank
  once, and says sizes as "about 5.9 TB smaller", "about 189 GB larger" or "about the same size" (it showed
  "~-189.0 GB"). Each library's estimate is one table (Name, Files, Size, Est. change) with the ranks and what would
  upgrade as two row groups, so the numbers line up, and every library's table has the same column widths.
- **Keep your own formats.** A format this tool didn't build that still carries a score (a tier set of your own, MP4, a
  TRaSH set) has **Keep it scored as it is**, **Stop scoring it** or **Decide later** (the default), and **Keep all
  of these** per library; a library's own format the plan would rename into the ladder or delete has **Keep this one
  instead**. Each is a staged change (`keep_formats`, or the new `zero_formats`: 0 in the profiles it scores, as a
  planned change). A kept format is no longer adopted into the ladder; its points stack with the ladder's.
- **Choosing for a leftover format:** Look at these first opens with a rule of thumb (a format that ranks groups or
  codecs: Stop scoring it; one added for something else: keep it), the config keys last. The format deletes table
  says what is removed, what "Still scored" means and that Undo an apply puts them back; kept formats read "kept
  scored" instead of "(keep_formats)".
- **After a good Apply, Changes leads with the result:** the Applied and checked card sits where What Apply changes
  was, says no file was touched, and its button names Setup's next step ("Next: Fix the file names →"), or says
  setup is done. Add a change stays folded whenever nothing is staged, and the "Read / Look / Apply…" line no longer
  repeats the steps' numbers.
- **No estimate yet** (no Library audit file list) is a line with the audit's Run now, not a ⚠ to look at. A plan
  with nothing to apply says "Nothing to apply: Radarr and Sonarr already match." and has no Apply… button.
- **Changes → Last Apply is a sentence.** "Every change was written and read back…", "Nothing was applied: the settings
  or the rank data changed after this plan was made. Press Run plan again…"; apply's printed line is in the fold, now
  called "What Apply printed, line by line (last 60)". Apply's refusals lead plain (format deletes, an upgrade search
  from the command line, a settings file changed since the plan).
- **The config check reads as words everywhere.** Tasks and Changes showed arrtool's raw "VERIFY PASSED - sweep
  unlocked for this exact tool/data/config." line; they now say "Config check passed: the upgrade search may run." or
  "Config check failed: the upgrade search waits. Why: …", without the command line's prefix. Changes, Undo an apply
  and the Restore confirm say "the config check", not "verify".
- **Undo an apply says "backup"** (not "snapshot" or "pre-apply"), and the Activity log points to Changes → Undo an
  apply, not a Backups page. Undo from the Activity log returns there, and its journals fold opens when one has an
  Undo button.
- **Restore…'s confirm opens with the effect:** "Restoring would change 14 custom formats in radarr…", lists each
  warning, and folds the dry run under "The dry run's own output (what you are ticking that you read)"; a refused dry
  run says "Nothing was restored" and the button names the library.
- **Naming fix** shows an example file name now and after (the format tokens fold) and the pilot's confirm lists
  its files now and after; the pilot button waits ("After step 2: the pilot uses the new format.") until the format
  is set, so it can't rename with the old one; no preview yet says "press Preview the renames".
- **Naming → Rename the next batch…** says what can go wrong (a media server may treat a renamed file as new), what
  stays, that there is no undo button, and lists the first titles in a Details fold. Its tick says so too; the button
  names the number ("Rename up to 25 titles").

The action and report pages

- **The action pages open with a plain answer.** Upgrades, Upgrade search, Why not, a title's page, Leaving Soon,
  the Queue, Space hogs, Copies side by side, Storage ideas, Naming fix and Find each start with one line saying
  what is going on and whether anything needs you; the detail (per-library tables, Why not's search table, Leaving
  Soon's rules, queue cleaning's schedule) folds under it.
- **Each report page opens on one line that answers it:** To fix (per tab), Wanted, Plex, Mis-scored files,
  Indexers, Profiles, Ranks and What if say what this is, how things stand and the one next step.
- **Upgrades and upgrade search** count imports against the 30 days in the heading; Give up? offers Keep the copy
  you have or one Skip 90 days button; search lanes and hit rates read in words ("about 1 in 5 searches finds a
  better copy: that's normal"); the static-connection safety checks say once what they need.
- **Upgrades says "29 better, 1 worse, 3 same score, 8 first copies, ≈ +2,133 points per upgrade"** with a one-line
  key under it, instead of "up / down / same / new" explained only on hover.
- **The upgrade search says its state in words everywhere.** Status, Tasks and Upgrade search read one helper:
  "searching", "between runs: it starts again by itself at 14:20", "stopped by you", "paused while the nightly config
  check runs", and "held" (was "error") with "Why: radarr: a test release didn't score as expected" when the config
  check failed; the check's own line is kept in small text. `sweep_state` in /api/status keeps its values.
- **A title's page** says its verdict (upgraded when, from which codec, score against target) instead of a ring
  for a movie; Keep this copy there lands back on the title with a link to Changes; "below cutoff" reads "not at
  target yet".
- **Leaving Soon**: a staged Keep shows "waiting on Changes" with its link; each rule is one sentence, folded; with
  nothing past the grace period, Turn delete on… is a small button on one line. "Why is it in, or not?" shows one
  heading and a row per rule ("passes" or "this is the rule that keeps it out") with the check's own output folded.
- **Queue**: a download that needs you shows Import… first and the rest in More; Import…'s confirm names the title
  and lists each file. The repeated "would be removed" box is one line in an About fold.
- **Storage**: one disk line when no total is known; Copies side by side has a summary table, folds closed and
  can hide 4K pairs; Delete this copy… says what it frees and which copy stays; Storage ideas says the torrent
  buttons' off note once at the top with its link, and Hide moves into More; Quarantine and Integrity explain
  themselves in words.
- **To fix → Suggestions' rank picker starts on the suggested rank** (low quality, or the rank the release-group
  watcher suggests, marked "(suggested)"), never on the top rank; with no suggestion it starts on a blank "pick a
  rank…" the form won't send. Changes → Add a change → Move a group starts on "pick a rank…" too, and Stage refuses
  a move with no rank.
- **To fix:** queue rows say the arr's reason in plain words ("Radarr says: …" in small print under it); the review
  card puts its red buttons under Other actions and has a way back to the list; Sonarr rows with no episode open the
  title; a section's own "Review one by one" goes when the tab's Review all is there. Alerts not cleared says what
  Status says.
- **Plex:** the snapshot card agrees with the jobs table; the jobs table is last, folded.
- **Apps:** the settings matrix shows only the settings where a library stands out, every setting folded under it;
  a health cell with warnings says how many instead of OK. **Profiles:** only the rows Apply changes, the rest
  folded; in-sync libraries fold. **Tasks:** a job with findings links to them; job ids show on hover.
- **Long lists read as lists.** Apps' summary is a headline ("14 apps checked · 16 things to look at") and a short
  table, one row per app linking to its section, not-reachable ones first, the rest folded past eight. Its Not
  reachable box lists one library a line with its fix; an arr message naming a run of indexers lists them; archived
  instances and Cloudflare back-offs fold or list. The same on Status' Apps tile (no name cut mid-word), Indexers'
  Prowlarr sync (one name a line) and fake-sending groups, and Storage (a disk many libraries share, and libraries
  with the same reason for no Stage button, fold their names). A Jobs Result that lists many libraries shows one
  short line and how many more, with each part on its own line under it.
- **Settings:** each tab opens on its own line (no page-wide About box); the staged-changes note is one sentence;
  Schedule folds every group, marks the recommended read-only jobs, shows each job's timing as one line with
  Change…, and says which jobs wait for an app. Integrations and Notifications say what "Name for its …" fields are.
- **Rules → Queue cleaning** offers only torrent indexers as private trackers (never a Usenet one), and the client
  removal setting reads as what happens when cleaning removes something.
- **Help** starts with "Where is what" and a README link; its words are sorted A–Z. Tasks' About tab reads About
  and support. **About** puts checksums in a fold and says what the connection means. Help's glossary has the words
  pages use most: the arrs, indexer, grab and import, monitored, blocklist, RSS, Findings, held, report only, the
  upgrade search's states, and a Buttons entry (a button ending in … asks first; one without acts at once and deletes
  nothing). Headwords lose their internal word ("Apps", not "Apps (fleet)"); it is at the end of the definition
  instead. Help opens with the buttons rule, and the footer links to it.
- **Every page's About box lists its words,** now also on Upgrade search, Apps, Tasks, Logs, Activity log, Undo an
  apply, Naming fix, Trends, Wanted, Explain a release, Plex, Jellyfin / Emby, Settings, Find and a title's page.
- **Error pages:** an unknown host name (421) gets a page with the one thing to do; Keys' Remove… is no longer red;
  Import settings shows each part in words with its JSON folded.
- **First-run pages name the task, not its id.** An empty page reads "The Upgrade report fills this page; its next
  run is in 16 h", and the other empty pages (Storage, Jellyfin / Emby, Plex, Lidarr, Undo an apply, Mis-scored
  files) use the same names. Logs list each log by its name with the file beside it. Each log page shows the job's
  last result above the log and a "How to read this log" key; the plan's text, the plan log and a Restore or naming
  step's output say what they are and how the command-line hints map to buttons.
- **Buttons off for want of a page password say so on the page:** one line above the first table ("The buttons on
  this page are off until the page has a password…") with a Set a page password link; the hover text stays.
- **Status words:** a date fix run that only listed is "report only" (was "dry run"); a safety check reads "says
  wait" or "couldn't check" (was "waiting" / "error"); Run again reads "Check apps again" / "Check Plex again"; the
  toolbar's Check again tells a screen reader what it runs ("Check again: run the Apps check now").
- **Meaning that lived only in a tooltip is on the page too:** resolved and replaced rows say a newer file arrived;
  a skipped title says how to stop skipping; Explain's "rejected" says below the profile's minimum score; the read
  only pill on a title links to Help; the sidebar says "off" / "not set up" in a small word, not a dot; the Activity
  log shows each row's HTTP call; Setup's Hide says "until a step changes"; Profiles' score headers link to Help;
  Schedule shows each job's config key; the row menus' Skip and Hide lines say what they leave alone.
- **Names, headers, labels and empty states in words.** Buttons, headings and screen-reader labels name a job by its
  label, not its id: "Start the torrents paused for low space…" and "…for the mover…", "Last Plex date fix run",
  "Jellyfin / Emby check", "Deleted file check", "the next Queue cleaning run". Settings → Schedule announces each
  time, day and hours control as "<job name>: time of day", shows `service.jobs.<job>` as small code, and puts the
  pause jobs' config keys in a "Config file keys" fold. Settings → Rules says "Strikes before a stuck download may be
  removed", "Slow: counts as stuck when the time left is over this many days", "Watched, then not played for
  (days)". Headers say their unit: Apps → Settings ("Propers and repacks", "Recycle Bin: days kept", "RSS check,
  minutes", "Minimum free space (MB)"), Indexers ("average answer time (ms)", "typical hours to import", flags in
  words: slow, nothing grabbed, failing, backed off by Prowlarr, with the legend under the table), Profiles →
  Quality sizes ("Your config", GB per hour worked out in decimal like every other GB), file sizes in KB and MB. A
  library's type, not its config value, is shown where a note named its mode; Libraries' "Mode" column is "Type",
  Apps' "instance" column is "library", Tasks' heading is "Tasks", and Schedule's group summaries say how many of the
  group are recommended. Empty lists say why and what fills them (no library: Settings → Libraries or the setup
  wizard; Storage with a filter on: Show all; Wanted; Leaving Soon sync; Rules). Small label fixes: action columns
  have a screen-reader header, "More about this", "Library audit", the variant pill says what the variant keeps, an
  unknown codec says "codec unknown".

Errors and refusals, in plain words

- **Test the connection says the same sentence for every app**, on the page and from `test-key` / `test-client`:
  what happened, what to do, then the exact error in brackets, e.g. "Radarr refused the key. Copy it again from Radarr
  (Settings → General → API Key) and save it on Settings → Keys. (… HTTP 401 …)", "Nothing answered at
  http://radarr:7878. Is Radarr running, and is the port right? ([Errno 111] Connection refused)", "No key for Plex
  is saved yet. Paste it on Settings → Keys. (PLEX_TOKEN … is not set)". A login page in front of Seerr, Bazarr,
  SABnzbd, Plex, Jellyfin or Emby is said as "A web page answered", not as a JSON error; a qBittorrent 403 on login
  names its ban after failed logins. The address is shown without any login in it, and no key is ever printed. The
  refused-key line in doctor, plan and verify gives the real code (401 or 403) and the same instruction as Test.
- **Settings → Keys shows a failed test plain first**, the exact error under it in small gray (folded when long), with
  a link to the address when that is what to check; the setup wizard's key rows do the same. A missing token or key
  reads "No key is saved for it" for arrtool's "environment variable … is not set" too (Plex, Tautulli, Seerr), and
  the jobs that stopped on it run again once a key tests OK.
- **Every app or library error leads with what happened and what to do**, then the exact error: one small gray line
  when it is short, a fold named "The exact error" when it is long (kept whole, not cut at 300 characters). Status,
  Tasks, To fix, the logs' What to do, the red banner after a button and every page panel that reads an app use the
  same words, with a "Check its address · its key" link where it helps. A refusal the page wrote itself reads as before.
- **Errors that had no plain line get one:** an app's own error (HTTP 500), one starting up or behind a proxy (502,
  503, 504; a proxy's 504 on Test is said as a proxy that can't reach the app, not as a timeout), an address it
  doesn't know (404), an untrusted https certificate, an answer that isn't JSON or was cut short, a full or read-only
  disk, a permission problem ("can't read or write", not just "read").
- **The right cause, not a near one:** a title id such as `/movie/403` is no longer read as a refused key; a login
  page or a redirect says a web page answered (not "refused its key" or "not answering"); a name that doesn't resolve
  keeps the library's name and gets its "Check its address" link.
- **A crash says it is a bug** ("It stopped on an error inside Optimizearr itself"), with the support bundle; a
  permission, disk or app error is no longer called a bug in Optimizearr. A page or action that failed inside
  Optimizearr shows the error's type and the service log's time.
- **arrtool's refusals in the page's words.** "is protected" reads "… is a Read only library, so Optimizearr doesn't
  import downloads into it"; a version the tool wasn't tested on, "… is already running", "Plex isn't set up yet",
  "Tick the box on the confirm page first" and a library no longer in the settings say so plainly. The tool's own
  line stays underneath; the command line prints exactly what it did.
- **A row button that fails names the button and the title on every error**, and a failure with no reason says what
  its exit code means ("it refused or couldn't read something") instead of "queue-remove failed" or "why-not printed
  something that is not a result". A timeout says whether the request may still finish. `act` turns an arr's HTTP 4xx
  into a STOP line "radarr refused it: Movie 9 does not exist (POST /command: HTTP 400)" (5xx: "answered with an
  error of its own") instead of ending as a crash with only "search failed" on the page.
- **A button that sends two things says when the first went through**: Unblock and search whose search is refused
  reads "Part of it went through: 1 change was made first (the Activity log lists it); then radarr refused the next
  one: …", never "refused it" alone. The refusal for an unticked Remove with files quotes the box the page showed; To
  fix's Apply failed row ends on "run plan again", like its button.
- **"Not done" pages.** A refused button is "Not done", a page that can't be shown "Can't show this". A button sent
  from another address, a form that didn't arrive whole and an address that only works from a button say what to do;
  the words for an API caller stay as the exact error. Python's own refusals (431, 414, 501) add one plain sentence.
- **Run now refusals name the job and say when it can run again** ("Apps check was already started from this
  page at 14:02 … wait until 14:12"); "is off" names Settings → Schedule, with the config key small. Busy buttons say
  nothing was sent ("3 buttons are already running. Try again in a moment; nothing was sent for this one.").
- **Safe mode leads with what it means and the fix** (Roll back… puts the last working settings back); a JSON error
  reads "instances.json, line 24: a comma is missing just before this point", the parser's text small. Buttons in
  safe mode no longer repeat the cause.
- **Import refusals say the file couldn't be read as that tool's settings.**
- **Status: one row per failure.** Queue cleaning's safety stop no longer shows a second "Queue cleaning failed"
  row; a failed Apply leads with the plain words, the arr's line as the exact error; the Apps check's count reads
  "1 warning across 2 libraries", with no zero counts.
- **Tasks shows a failed job's error in words** with the same links as Status, and its exit code under it (a phone
  can't read the pill's hover text); a failed job's pill says what happened before the exit code (on hover), and
  Tasks explains the run dots. A run that failed without an error line says what its exit code means instead of
  "exit 2".
- **Job result lines say what happened.** A crash reads "It stopped on an error inside Optimizearr itself", a safety
  stop "Stopped itself, nothing removed", a time-out "Library audit took longer than 60 minutes and was stopped", a
  refusal "Refused: …", a block "Nothing was written: …". A library name keeps its lower case ("binhex-radarr: 48
  differences from your settings"), a job is named by its label, and arrtool's own words (invariants, desired state,
  `--apply`, "sweep run finished", "LQ candidates") read as the page's. The command line prints what it always printed.
- **A refused Settings save says "This wasn't saved" and what to change.** The config check's lines ("config:
  instance radarr mode must be tiered, ladder, addon or protect") now name the library as "library" with the page's
  type names (Managed, Language guards only, Read only); a job's schedule names the job and Settings → Schedule. The
  tool's exact line stays after it. The same words show on the "config refused" alert and on the pages that can't
  load the config. Anything refused before is still refused.
- **The Changes form refusals use the page's words** ("Rank: pick one of the ranks in the list."), a save blocked by
  a change waiting on Changes names what both set and has a link to Changes, Schedule's refusals name the job by its
  label, and a form from an old page says "This page is out of date: reload it and press the button again."

Confirm pages

- **Confirm pages have a fixed place for what happens, what stays and the undo.** Under the heading (and any red
  warning), "What happens:", "What stays as it is:" and "Undo:" come in that order before any table; ids, config keys
  and commands sit in a Details fold. Cancel says where it goes ("Cancel, back to Settings → Schedule"), and the
  browser tab names what is being confirmed instead of "Confirm". This covers every Settings, switch, roll back,
  viewer, mute, webhook, key, Naming, Apply, Save the setup and Discard confirm, and every row and torrent confirm
  (Monitor, Remove from the queue, Delete or Replace a file, Force import, Import, Add to Radarr/Sonarr, Unblock,
  Rename, Put the date back, Refresh, the Apps fixes, every torrent button, the quarantine moves, Undo this run,
  Relabel and Queue → Remove the flagged downloads). Job ids (`mover-pause`, `space-pause`, `plex-addedat`) and the
  arr's field names are gone from the headings. No tick box, cap or gate changed.
- **Settings saves say what they save.** "Save the schedule?" with a "Save the schedule" button instead of "Save these
  settings? / Schedule." and "Save"; the page says nothing is changed in Radarr, Sonarr or your files, and the undo is
  Settings → General → Config backups → Roll back… (removed saved keys aren't in that backup, and the page says so).
  When the form matches the config there is no Save button. Removing a library names its type in words ("Radarr,
  Read only").
- **Schedule's red confirm** says in words what the upgrade search does (looks for a better copy, a few at a time, and
  repairs the names of files it just imported), what a queue-cleaning removal does to a torrent's files, and what stays
  (jobs you didn't tick, Read only libraries).
- **Leaving Soon's Delete ticked…** is a standard confirm: the red line says the titles and their files are deleted,
  the undo says where a Recycle Bin can bring them back and where they are gone for good, `deleteFiles=true` moves to
  the Details fold, and the no-Recycle-Bin tick is a sentence ("I understand radarr has no Recycle Bin: its files are
  gone for good").
- **Buttons say what they do and carry the object and the count.** The queue-cleaning switch's turn-off reads "Keep
  them in the client"; a client's reads "Turn Deluge's buttons off"; "Roll back to NAME's settings", "Save the
  setup", "Remove the viewer token", "Mute for 7 days", "Remove the Plex webhook", "Make a new Plex URL", "Remove 3
  torrents", "Delete 3 torrents and their files", "Import 2 files", "Rename 4 files", "Add to Radarr". The tick boxes
  are sentences; Remove with files' tick names the one outcome that applies (files deleted for good, or moved to the
  quarantine). The checks are the same.
- **The six Apps fixes name their effect.** "Turn off the indexer NAME in Prowlarr?" / "Turn it off" replaces
  "Change Enabled in Prowlarr?" / "Change it"; the arr's own wording is the detail line.
- **Viewer token, password, webhook and key removals** say they can't be undone and what stops working, without
  "HTTP 401/404" in the main sentence. Mute names the alert in words (its key in small print).
- **Roll backs and Apply** say "Optimizearr's settings go back to how they were at NAME" and what stays (Radarr and
  Sonarr, saved keys, staged changes), without "model check" or "atomic". Apply says what its backup, writes, read-back
  and config check do and that no file is downloaded, renamed or deleted.

Notifications and dashboards

- **Push titles and bodies changed** (alert keys, levels, `notify.levels`, `only` and mutes did not). Every kind has
  a title in words: "New release groups to rank", "Settings changed in Radarr/Sonarr", "TRaSH's group lists
  changed", "New on To fix (from the Apps check)", "Optimizearr hit an error of its own", where they read as the raw
  key before. Bodies drop arrtool's capitals ("GROUPS REPORT:", "FLEET:") and "exited with code", and end with what
  to do ("Place them on Changes."). **A filter on the old title text needs updating.**
- **"Fixed" instead of "resolved":** "Optimizearr: fixed: Config check" / "The config check passed; it had been open
  for 2 h. The upgrade search may run." (was "resolved: Config check failed" with "verify passed"); the reasons name
  checks, not job ids.
- **High alerts say what to do:** queue cleaning's safety stop ("it wanted to remove 12 of radarr's downloads at once
  (the limit is 10). Nothing was removed there."), torrents still stopped after the mover or low space, the Apps
  check's summary (health checks in words, "serious finding" for danger), the upgrade search stopped or waiting, the
  disk forecast and the scheduler's own error; each keeps its raw detail last.
- **The daily digest** is titled "Optimizearr daily digest: 4 updates, 2 problems still open", names each kind in
  words ("- Fixed: Config check: …", no "key: key:" doubling) and lists Leaving Soon's titles one per line. Household
  targets get "Leaving soon: new this week" (one line per title) and a requester "Leaving soon: titles you
  requested". A target without details reads "A job failed: Apps check." (was "Something failed: Apps check
  failed.").
- **Send test and the Delivery log say what a failure means:** 401/403 (token or webhook URL wrong or revoked), 404
  (webhook deleted or URL cut short), 400 (Telegram's chat id, Pushover's user key), 429, 5xx and unreachable; the
  status stays, and the URL is never shown. "State can't be saved" links to About.
- **`/api/summary` gains `open_problems_text` and `failing_jobs_text`** (the problems and failing jobs in the page's
  words); `open_problems` and `failing_jobs` are unchanged ids. docs/dashboards.md's Home Assistant and Homepage
  examples use the new fields; docs/notifications.md says "the config check failing (alert key `verify failed`)".

Docs and the Unraid template

- **A glossary in the docs.** `docs/glossary.md` is written by `tools/gen_docs.py` from the page's Help glossary, plus
  Hardlink, PUID and PGID, Remux, Reverse proxy and RSS grabs, so the two can't drift (a test checks it). The README
  links it from its first screen and Documentation table.
- **README's first screen says what it does in plain words**, explains custom formats and scores, and says how to back
  out (every library starts Read only; **Undo an apply** puts Radarr and Sonarr back). "Is it safe?" drops the
  reviewer words; `TZ` and `PUID`/`PGID` say why they are set.
- **diagnostics.md starts with "What the page says, and what to do"**: a refused key, "It didn't answer", a failed
  config check, the upgrade search waiting, an out-of-date plan, "Its own state can't be saved" and a lost password.
  `doctor` now has its container command and the page places that show the same checks.
- **Commands have a container form and a page place.** commands.md opens with the `docker exec` line, its table has an
  "On the page" column, and the guides that show a command point to it.
- **Lost password: five numbered steps** in status-page.md, matching the login page: no restart is needed (the page
  reads `secrets.json` on every request, and opening Settings makes the new setup code). The setup code's place on
  Unraid (the Logs button, `state/setup-code.txt`) is named.
- **The docs and the Unraid template match the page.** The upgrade search's steps (docs/upgrade-search.md, the FAQ,
  switching) put the naming fix and Require x264 first; the mover, cache and parity choices point to Settings →
  General → Connection → Safety checks, with the config keys as a footnote; "Config check: passed" replaces `VERIFY
  PASSED` outside the command line; the TRaSH and Recyclarr answers are written around the Changes choices; the
  first Apply's effect and Undo an apply → Restore… are said up front. The template's descriptions and Overview lose
  "edit instances.json" and jargon (no default, path or mode changed). The FAQ, the Compose example and
  `instances.example.json`'s notes say the page's word first (upgrade search, rank, library, config check).
- **Smaller doc fixes.** install.md's Compose steps say "from step 5" (that is Apply), and its size-guard line quotes
  the real message; status-page.md names "Its own state can't be saved".

For contributors

- **A broken demo for review.** `python3 docs/screenshots/make.py --broken` serves the screenshot demo with things
  failing: three libraries down (connection refused, a refused key, HTTP 500), a failed job and a timed-out one, a
  failed config check, Apply and queue-clean safety stop, an unwritable state folder, a failed delivery and a flash on
  load. It talks to no network, and the README shots don't use it.

Fixes before release

Errors that were already in words, kept in those words.

- **A job stopped because an arr is down names that arr.** Its row read "Refused isn't answering", with a link to a
  library called Refused; it now reads "radarr isn't answering: is it running?", the same as a button, with
  arrtool's own line as the exact error. A version or Read only refusal on a job row is said as on a button, never as
  "Something went wrong … open an issue".
- **A button the app refused keeps its whole sentence.** "Part of it went through: 1 change was made first (the
  Activity log lists it); then radarr refused the next one: …" stays as it is, and so does "radarr refused it: Movie 9
  does not exist". The request and its HTTP code are the exact error under it. A refusal with no words of the app's
  own no longer comes out with broken brackets; a 404 there says the item may have gone since the page was read.
- **A proxy's 502, 503 or 504 on a button's write** says the write may or may not have gone through and to look in the
  app before pressing again. Its journal row says "unknown" (may have been applied), not "error", so Undo counts it.
- **Transmission, Deluge, SABnzbd and NZBGet errors name that client**, with a link to its card, not qBittorrent's.
- **Smaller fixes.** Tautulli's "Invalid apikey" and SABnzbd's "API Key Incorrect" read as a refused key; a 504 is
  "starting up, or a proxy can't reach it" everywhere; Status' setup line says "can't be read" for libraries that are
  down, not "isn't answering" whatever the cause; a path at the end of a sentence no longer gets two full stops;
  Settings → Keys no longer says "in the brackets" where it shows none; a row button with no name of its own leads
  with the title, not "That button of …"; queue cleaning's stop is said once on Status and ends without its config
  key; a key that is too short says a whole API key is usually 32 characters (the Deluge password advice is only for
  passwords); a newer Prowlarr says to wait for an Optimizearr update, and a newer Radarr or Sonarr names the exact
  value to add ("radarr 8"), never a value the config check refuses.

Daily pages that said two things at once now say one.

- **Apps counts the same everywhere**: the heading, the Status tile and the sidebar badge all count one thing per app
  (each library that can't be read counts on its own, the indexers one), and System's badge is the sum of the badges
  under it. A library that answered with an error (a refused key, an error of its own) reads "can't be read", not
  "not reachable".
- **To fix, Alerts**: the hint names the button the row really has ("press Check config again", "press Queue"), and
  "Free some space on it" says "on that disk".
- **Indexers**: the suggestion says what its button sets (the lowest, 50) and that the suggested number is set by hand;
  the footnote follows whether the page shows that button.
- **A title's verdict follows the upgrade search**: a title the search skipped or gave up on no longer reads "still
  looks for a better release".
- **Upgrades fits a phone**: its per-library summary is cards, not a table wider than the screen.
- **Smaller wording fixes**: Remove… on a library still named in Leaving Soon names the page to change, not a config
  key; "Turn on and run now…" waiting on staged edits no longer describes a button that is not shown; the Plex date fix
  card no longer says "Nothing has run yet" beside a last run, and its Jobs fold lines up; Keep this copy on a title
  page no longer says "added to Changes" before it is pressed, and reads "Stage: Keep this copy" on Leaving Soon too;
  Storage says "2 libraries have no Efficient profile yet".
- **Keep all of these with nothing left to keep** says so and stages nothing, instead of "Staged: 0 format choices";
  a format already kept is not staged again.
- **A saved estimate of another shape** (edited by hand, or from another version) no longer makes Changes answer with
  an error, and an estimate that is not a number reads "unknown" instead of "about nan GB larger".
- The screenshot demo agrees with itself: the config check's summary says why, Import… and Force import… name the
  right title and list a file, the slow indexer has its answer time, and Wanted and Trends count the same titles.

Saved keys and the safety checks.


- **Switching Connection from Local to Static asks first, in red**: it stops the cache, mover and parity checks, so it
  gets the same danger confirm and tick box as turning one off under Safety checks, and the page refuses the save
  without the tick.
- **Removing a library takes its saved key with it**, as an Integrations card's Remove… does: Remove… on Settings →
  Libraries and Stop checking on Apps name the key on their confirm page and take it out of `secrets.json`, unless
  another library or app still uses it. The Remove… confirm says the library is taken out in one line, not one
  "→ not set (default)" line per setting.
- **Settings → Keys lists saved keys nothing uses**, each with Remove…: a key saved on the setup wizard's Apps step
  whose Save never ran, or one left from a library taken out by hand. No saved key is out of the page's reach.
- The Settings lock turns off the right library row when a library's name has a dot (`radarr.4k`).

First-run pages say what they did.


- **A LAN address is no longer called "the example".** Only the Docker names (`radarr`, `sonarr`) get "same as the
  example: check it" on step 2, on Review and on the Save confirm; `192.168.1.10` can be a real server.
- **Suggest addresses and Find libraries say when they found nothing to pick or add** instead of claiming addresses
  were picked or "tick the ones to add".
- **Back on a wizard step says when a typed value was not kept** (an address without `http://`), instead of dropping it
  without a word.
- **The Estimate names the lane whose GB figure is unknown** and counts the same files the estimate measures from.
- **Keep all of these** sits beside a note, and formats that rank codecs or groups (x265, Tier) are marked "Stop
  scoring it is usual".
- Step 2: each address hint has its app's port, "Add one by hand" hides the key-row name under More and points at the
  table for the key; Review's "table above" only appears when there is a list; Status says "Setup 1 of 7 done"; step 6's
  integrity scan names `storage.path_map` and the empty Media share path instead of "Settings → Storage".

Config checks.

- **A comment inside `instances` is refused in plain words.** Every entry under `instances` is a library, so a note
  there (a string, a null, a list) now stops the config with "instance _x must be an object ..., put a note outside
  instances" instead of a message that listed the string's letters.
- **`zero_formats` and `delete_cfs` can't name the same format.** A format is either scored 0 and left in place or
  deleted, so the config is refused with a message naming it, as for `keep_formats` beside either of them.

## Version 1.0.1

Fixes and plainer words in the setup wizard, mostly for a fresh Unraid install.

- **Server address found on first start.** With ARR_HOST blank, the container tries the Docker gateway, then
  127.0.0.1, asking each arr's /ping (no key is read). If nothing answers, step 2 of the wizard asks for the server's
  address, and steps 4 and 5 say to set it first instead of "no library answered".
- **Set-aside appdata folders** (named _archive..., archive-... or _old-...) are no longer offered as libraries.
- **Save no longer fails** for Tautulli, Seerr, SABnzbd or Bazarr picked in the wizard: each gets its usual key
  variable (TAUTULLI_API_KEY, SEERR_API_KEY, SAB_API_KEY, BAZARR_API_KEY).
- **Several Bazarrs.** Step 5 finds a second Bazarr on the next ports, gives each its own tick box, key and the
  libraries it serves (ticked by you, never guessed).
- **Every app takes a typed address** on step 5, for an app on a custom port, and each app picked gets its key field
  on the same step.
- **Step 3** offers Language guards only next to Read only and Managed, says when to pick each, marks a suggestion
  per library (with a Use the suggestions button), and words the Files and Languages choices plainly.
- **A 4K library can't be made Managed** (the wizard, Settings and the config check refuse it): the 1080p ladder
  would block HDR. Use Managed (4K), Language guards only or Read only.
- **Managed (4K) and Managed (anime)** are library types on step 3 and Settings → Libraries (the 4K and anime packs),
  each with when to pick it and what to check first. Managed (4K) is offered on a 4K library and suggested there;
  Managed (anime) is offered on any other and suggested for one named anime. The config check refuses the 4K pack on a
  library that isn't 4K, and the plan warns when a 4K pack library's profiles allow no 2160p quality, and tells a
  Sonarr anime library to set its series type to Anime.
- **An anime library made Managed** from the page keeps its language guards and codec rules off (dual audio and
  10-bit x264 are normal there).
- **TRaSH size presets** that refuse small x265 encodes (Movie, Series, Streaming) aren't offered for a Managed
  library, and the 4K one only for a 4K library; the plan says when a size minimum would refuse the ladder's encodes.
- **Require x264 in the name** says how many x264 files would lose their rank until the naming fix renames them
  (checklist and plan).
- **Leaving Soon without Tautulli** says plainly that only the Plex token owner's plays count (Leaving Soon page and
  the delete confirm), and points to Tautulli. The Rules card says which rules are set in the config file.
- **Schedule** has a write tick for Tag torrents, Tag dead and unlinked torrents and Move finished torrents' category
  (behind the Schedule's confirm for jobs that change things); Mover pause and Space pause say which config keys they
  also need.
- **Profiles** shows Language as "Any, set by Managed" where Managed sets it, instead of a choice that was always
  refused. Queue cleaning's categories say what each removes. Efficient first shows its default as off.
- **Plainer words**: page names instead of config names (protect, tiered, addon, api_key_env, qbit_writes,
  leaving_soon.delete.enabled) where the config key isn't the point; the glossary lists only the types offered.
- **Step 4** says plainly when there is nothing to pick (every library Read only).
- **Private trackers** on step 5: your indexers as tick boxes, the ones Prowlarr marks private ticked for you.
- **Review and the Save confirm** group the changes: libraries, apps to connect (with where each key goes),
  reports turned on, then what Save does.
- The wizard is one column at any width; Not now sits apart from Back and Next.

Settings forms and error messages outside the wizard:

- **Integrations cards check before the confirm page.** An address alone saves (a blank key variable takes the name
  shown in it, the wizard's name, Prowlarr included); a card that would be refused says so in the card, which comes
  back open with what you typed.
- **Remove… on each Integrations card** takes that app out of the config (confirm page, old file kept). A card with
  no address no longer says Configured, and one whose login is optional says how to get a key field.
- **Rules cards** say On only when queue removals or Leaving Soon deleting are on.
- **Settings → Connection** refuses a local connection with no server address or an appdata folder this container
  can't see; the appdata field suggests /host/appdata. A first start leaves out an appdata folder whose name can't be
  a library name (said in the log) and never writes a config that doesn't load.
- **A Read-only library that doesn't answer is said**, with the cause (down, key refused, another app on that port):
  doctor warns (and fails when no library answers), Apps lists it, drift, plan and the naming preview say nothing
  was read, and Search now and the other title buttons name the cause instead of "couldn't reach".
- **A failed config check says why** (no library answered, none is Managed yet), and the "edited in the arr" hint
  shows only when a test release scored wrong.
- **Save and test** on a Radarr key fails when a Sonarr (or another app) answers there; the Keys row keeps a failed
  test's result, and an unset key says the jobs that read it fail.
- **Look for apps** without a server address reads the appdata folders, tries the address the wizard would, and says
  to set the address; a second folder of an app with one address answering is pointed out.
- **Empty pages say when their job failed** and link the fix; a missing server address links General → Connection; a
  cache or mover check that isn't set up is no longer "Disk nearly full"; the first Apps check counts as done only
  when it finished; Start the jobs warns when nothing can be read yet; Check again is hidden for jobs that are off or
  whose app isn't connected; notification-target errors name the form's fields.
- **Easier to read pages.** Text inside a card fills the card (only free-standing text keeps a reading width);
  Integrations and Rules cards sit on one grid per group; a sentence every card shared is said once (per group, in
  the section's lead, or after the last library on Leaving Soon); every Settings Save is green; empty fields show
  their default or an example; profile settings, Leaving Soon rules and the library type use page words, not config
  keys; per-library tables line up; Queue cleaning's fields come in three groups; Storage's Filter sits on its
  selects' line; on a phone, card labels keep their capital and Schedule's times fit one line.

- **Plain "Managed"** everywhere (Settings → Libraries, step 3, the Remove list, the docs): the ladder is named only
  when a config has more than one.
- **Forward buttons are blue.** Every Next ›, Done and "Next: …" link in a stepper is a blue `btn nav`; green is kept
  for what saves, applies or changes something, gray for Back, Cancel and Not now.
- **Hide this row** shows as its own button on a To fix row whose only other action is one button.
- **What each type writes, said before Save.** Step 3 says what to pick each type for and, per library, which of its
  own formats (TRaSH, Recyclarr) Managed would replace and that Recyclarr must stop syncing it. Language guards only
  says its exact formats, scores and profiles (an already-scored profile gets them too), honors the Languages answer
  (dubs wanted: the guards are off, and the page says it then adds nothing), and Review says it in the same words.
- **The anime rule is one rule.** The first start, the wizard and Settings → Libraries all turn the language guards
  and codec rules off for a library named anime; Settings → Libraries can tick the guards for a Language guards only
  library, and a Save that changes nothing no longer writes language_guards.
- **A refused wizard step keeps what you typed**, and Not now keeps the step's edits as Back does. On a static
  connection, Next on step 2 says which library address didn't answer (Next again goes on anyway).
- **qBittorrent's login on step 5.** A qBittorrent that asks for a login gets user and password slots (QBIT_USER,
  QBIT_PASSWORD) on step 5, Review and Settings → Keys; Review says where to add it instead of "none needed", and an
  Apps login error links the client's card. Keys saved on step 5 for an app later set to Not now are removed on Save
  (logged).
- **Static connection words.** The caveat names exactly which checks don't run (cache, mover, parity) and which still
  do, in one sentence on Setup, the sweep confirm, step 6 and the command line; Unraid advice comes last; the
  first-start log, the Compose file's comments and install.md follow the wizard. The 421 page gives the exact
  allowed_hosts line.
- **Smaller fixes.** The address probe no longer follows redirects; the private-tracker pre-tick covers torrent
  indexers only; one app answering on two addresses is listed once; "N apps found, not set up yet" counts against the
  config now; several Bazarrs show on their card with their keys; a local Prowlarr card says it is read from appdata;
  Remove qBittorrent… says the torrent buttons switch stays; a Schedule write tick on a job that is off says when it
  takes effect; the plan notes a pack profile with Upgrades Allowed off; Setup marks the naming and x264 steps not
  needed with no Managed library; a DNS failure is said in words; step 6 says integrity-scan needs the media mounted.
- **Jellyfin and Emby do everything Plex does** for an owner without Plex. Leaving Soon no longer needs Plex: each
  library picks its media server and library on Settings → Rules → Leaving Soon → Libraries (the only media server
  is the default; Save libraries… is a confirm page and also adds the library to that server's Libraries it may
  change). The per-user rules read each Jellyfin/Emby user's own played state (no Tautulli), labels are their tags,
  playlists are every user's and other collections are the server's. The Leaving Soon page names each library's
  server and whose plays count. Media server cards have a Libraries it may change field. Pinning the collection to
  Home stays Plex only, and the page says so.
- **Suggested download client addresses.** Look for apps (Settings → Integrations and the wizard's step 5) reads
  each Radarr's and Sonarr's own download clients (host, port, SSL and URL base; never the login) and marks what it
  finds "Suggested from Radarr's download client". A container name or localhost there is tried both through the
  server address and as named; the one that answers is offered. With a static connection, Suggest from Radarr and
  Sonarr asks only the arrs.
- **`--host H`** on `discover`, `detect-apps` and `profile-usage`: the setup wizard's read-only runs on a local
  connection reach the arrs at that address, as if `connection.host` said so (never written).
- **A Leaving Soon library never moves to another media server by itself.** Save libraries… always writes each
  library's server, and adding or removing Plex, Jellyfin or Emby writes the server a library without one uses now;
  the confirm page names each library that stays and each that stops. Emby can be added beside Jellyfin while
  Leaving Soon is on. A library that moves to another server starts its holds afresh.
- **Remove… on an Integrations card removes that app's saved keys too** (named on the confirm page, each logged by
  its variable name), so Settings → Keys never keeps a key it can't show.
- **One 4K rule** for the page, the config check and plan: a library whose name or ladder says 4K, or whose scored
  profiles are all 4K ones (Ultra-HD, 2160p), is refused as Managed everywhere; `"uhd": false` says it is really
  1080p.
- **Smaller fixes.** An Integrations card refused for a bad Folders (path map) field comes back with what you typed
  instead of an error page; a Leaving Soon library whose days the config file set to a value the page doesn't offer
  (30.5, 4000) no longer blocks saving the others; a title button's error names each library's cause on its own when
  two don't answer.

## Version 1.0.0: first public release

Optimizearr is one container for Radarr and Sonarr (v4 and later) that ranks release groups as custom formats,
searches for upgrades, cleans the queue and your torrent client, runs Leaving Soon and checks every upgrade it made.
Nothing changes until you press a button or apply a plan you have read. README.md has the tour.

- **Release-group tiers** as Radarr and Sonarr custom formats, x265 first by default, with Keep, Efficient and
  Lossless profile variants, size floors, language guards for English libraries, and opt-in 4K HDR and anime packs.
  Rank moves (What if, Suggested ranks, TRaSH and Dictionarry compare) are saved on their own and applied on top of
  the shipped ladder. Exports for Recyclarr, Configarr, Profilarr and TRaSH-style JSON (`tools/generate.py`, `dist/`).
- **Fail-closed sync:** plan → apply → verify, with backups, read-back, invariants, an empty re-plan, Undo and a
  version gate per arr (Sonarr 5 supported; Lidarr, Readarr, Whisparr and HolyArrs read only). Read only libraries are
  never written. The plan turns Upgrades Allowed on for the profiles a Managed library scores.
- **The naming fix:** finds good encodes whose file names score below their release, renames one pilot title for you
  to check in your media server, then the rest in capped batches.
- **A guarded upgrade search** with missing, cutoff and x264 → x265 lanes, daily and hourly caps, season searches,
  tag rules and skips. It waits for the Unraid mover, parity checks, cache and disk space, busy indexers, a stuck
  download client and quiet hours.
- **Queue cleaning** for malware, fakes, stalled, failed and stuck imports, with strike rules per tracker type.
  Report only until you turn removals on. Usenet downloads and cross-seeded torrents keep their files.
- **Torrent clients:** qBittorrent, Transmission, Deluge and rTorrent are read for cross-seed safety and torrent
  audits. Each client's buttons and jobs (remove, remove with files into the quarantine, recheck, tracker and signal
  tags, category moves, seed without limit, mover-pause, space-pause) are off until that client's own switch is on,
  and go as far as its API allows. SABnzbd and NZBGet are read.
- **Plex, Jellyfin and Emby:** library checks, upgrades kept out of Recently Added (with Undo), now playing, and
  Leaving Soon: a collection with a grace period and rules for watch history, requests, tags, ratings, genres and disk
  space. Each delete is a capped button you press, checked again right before it is sent.
- **Storage:** space hogs, copies side by side, untracked files, hardlink reasons, an ffprobe integrity scan with
  Replace file…, and a quarantine that moves files and never deletes them until you empty expired ones.
- **Upgrades checked afterwards:** each import paired with the file it replaced (space saved, files that grew,
  downgrades, grab loops), plus weekly trends and reports on arr settings, Prowlarr sync and 4K/1080p coverage.
- **A status page** with no JavaScript: Status, To fix, Queue, Changes to apply, Library (Wanted, Upgrades,
  Mis-scored files, Storage, Trends), Ranks and profiles, Media servers, Apps, Indexers, an Activity log and Settings.
  It has a setup wizard, a login with a one-time setup code, a read-only viewer, single sign-on through ForwardAuth,
  readable contrast, keyboard focus and phone layouts.
- **Import settings** from 13 tools (Recyclarr, Configarr, Huntarr, Huntarr2, NewtArr, NeutArr, Rangarr,
  Upgradinatorr, Decluttarr, Cleanuparr, qbit_manage, Maintainerr and Janitorr). Only what maps is staged; never a key or a
  writer switch. TRaSH's custom formats and quality-size presets are bundled, never fetched.
- **Notifications and integrations:** ntfy, Gotify, Pushover, Telegram, Discord, Slack, Apprise and webhooks;
  incoming webhooks from the arrs, Tautulli, Seerr, Jellyfin and Emby; Prometheus metrics with a Grafana dashboard;
  about 25 read-only JSON views; CSV and JSON downloads.
- **A built-in Cloudflare cookie cache** (port 8191) for Prowlarr, so each site is solved once.
- **Every write** sits behind its own fixed-shape gate, a dry run or confirm page, a cap, and a journal written
  before it is sent, with Undo where one exists ([docs/write-gates.md](docs/write-gates.md)).
- **Install** on Unraid (template), Docker Compose, TrueNAS, Kubernetes (Helm chart or plain manifest) or from the
  command line. One image for linux/amd64 and linux/arm64, standard-library Python only:
  `ghcr.io/brahhhndon/optimizearr:v1.0.0`.
