# The status page

Nearly the whole app without a terminal, on port 8484: works without JavaScript, a phone layout and a viewer login.
This page goes through it page by page: what each one shows, what its buttons do, and the confirm page and undo behind
every button that writes (the short version: [safety.md](safety.md)). The [README's tour](../README.md#tour) has the
screenshots. New here? Read [Setup wizard](#setup-wizard) and [Finding your way around](#finding-your-way-around); the
rest is for looking things up.

> **Commands in this guide:** in the container, run a command like this (here `doctor`;
> `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`.
> Most commands have a page button; [commands.md](commands.md) says where.

**On this page:** [Setup wizard](#setup-wizard) · [Finding your way around](#finding-your-way-around) ·
[Status](#status) · [To fix](#to-fix) · [Queue](#queue) · [Changes to apply](#changes-to-apply) ·
[Library](#library) · [Title pages](#title-pages) · [Ladder, Styles and Profiles](#ladder-styles-and-profiles) ·
[Media server](#media-server) · [System](#system) · [Settings](#settings) · [Buttons that act](#buttons-that-act) ·
[How the page behaves](#how-the-page-behaves) · [Login](#login) ·
[Single sign-on](#single-sign-on-behind-authentik-or-authelia-forwardauth) · [Alerts](#alerts)

## Setup wizard

`/wizard` (Setup → **Setup wizard**) walks a new install from a fresh container to its first plan in seven steps, with
a step bar, Back and Next. It opens by itself on the first visit (after you [choose a login](#login)) while the config has no library yet or is still the
one written at the first start (`_seeded_by`); **Not now** stops that for good. The **Setup wizard** tab opens it
again at any time (while Setup has two steps or fewer done, Setup also leads with **Run the setup wizard**, which
starts on step 1, Welcome); Settings → Keys and Libraries offer it too while the config is still the first start's.
Every step's footer says what waits: nothing in the config changes until Save on the last step (and the apps only at
Apply on Changes), while a key is stored sooner (on step 2 at Save and test, on step 5 at Next). While Changes to
apply holds staged changes, step 1 and Review (when it has something to save) say how many wait and that Save
waits for them, with **Review on Changes** and **Discard staged changes…** beside it. The Setup tab says it in one quiet
line with a link to Changes, an **Apply on Changes →** button (it opens Changes' What Apply changes, where Apply… and
its confirm page are) and a smaller **Discard staged changes…** beside it.

It opens where there is something to answer: on step 1 without a page password; on step 2 with one; and on a first
start whose libraries were all found and all answer (the local connection, Unraid), on step 3. That page then carries
Welcome's sentence and links back to the steps before it.

1. **Welcome and password:** what the tool does and doesn't do, and the page password (with the setup code from the
   container log) if there isn't one yet. Most people have set it already, on the page that asks [how the page is
   protected](#login); with **No login on this network** the wizard asks for one here.
2. **Libraries:** **Find libraries** (only reads, on press) lists every Radarr and Sonarr on the server; one outside
   the config is unticked and stays untouched unless you tick it. With a static connection the wizard says why it
   can't look, and each library gets a row with its address and a key field: **Save and test** saves the key (for
   that address) and tests it, and Next with keys typed does the same. A library is added by hand with its name, app
   and address (a key name of your own sits in a closed **Optional: key name** fold; blank, it is made from the
   library's name); its row then appears in the table with the same key field (its key is saved for the address it
   was added with and tested there, before the last step's Save adds it). A key field whose key is already saved says
   *paste to replace (saved)* (a user name field, *type to replace (saved)*); leave it blank to keep the saved one. One
   whose variable another library or app already reads is taken out, and step 2 names it and says which one reads
   that variable. When Radarr or Sonarr sends the test (or Next's `/ping`) on to its own URL Base, the address lacks it:
   the test fails, names the address to use, and the row gets a **Use http://…/radarr** button. Nothing changes the
   address until you press it. On a new setup a library that still has the example address has **I don't use this
   one**: the last step's Save then leaves it out (**Use it after all** brings it back). **Add one by hand** sits
   above Back and Next. A library the last Apps check couldn't read (at the address it still has) gets an amber note on
   its row: a pill by the kind of error (**not reachable** when nothing answered, **key refused**, **answered with an error**,
   else **couldn't be read**) and the reason; a line under the
   table says the notes are from the last Apps check and that Save and test on the row (static) or Check apps again
   on Apps reads it again. A key test that passes on this step after that check clears the row's note. The step bar
   marks step 2 amber while a note is left.
   With the local connection the keys are read from each arr's appdata folder; what it needs is the **server
   address** the arrs answer at. When the config has none (`ARR_HOST` blank and nothing answered at the first start),
   the step shows a Server address field, filled in when the arrs answer `/ping` at the container's gateway or
   127.0.0.1, and steps 4 and 5 say to set it here first. Save writes it as `connection.host`. Folders named
   `_archive…`, `archive-…` or `_old-…` (set-aside copies) are left out. Taking a library out is Settings → Libraries' **Remove…**.
3. **What you want:** on a new setup (the config is still the first start's, or has no Radarr or Sonarr yet) the
   step opens with **Start from a preset**: four presets, each in one plain sentence with **What it sets** in a fold
   under it, and **Fill in this preset**, which only fills this step's choices in (every one can be changed, and nothing is saved
   until Save on Review, behind its confirm page). **Best encoders, still small** is the default below: the best encoders'
   x265 wins, upgrades stop at x265 QxR (3,700) for TV and at 4,100, between QxR and Sartre, for movies,
   lossless audio kept, language guards on. **Smallest files** ranks
   the smallest x265 encodes first ([tiers.md](tiers.md#smallest-files-125)) in the libraries you tick, so picture
   quality goes down there. **Keep big x264 /
   lossless** keeps lossless audio and also adds **Keep this copy** to every Managed library that lacks it (not 4K),
   so a big x264 file you want is kept by staging it there (any other x264 file, big ones too, is still replaced by
   x265 QxR or better); new grabs still follow the ladder. **Anime / foreign
   originals** keeps the language guards on (the original language first, dubs refused) and picks **Managed
   (anime)** for each library whose name says anime (dual audio allowed there; in the other Managed libraries a
   dual-audio release still scores under one with only the original language). A config that already has libraries
   is not offered the presets, and Review names the preset it started from. Then the choices:
   best encoders, still small (the best encoders' x265 wins; a big x264 file stays until something
   better comes, and one particular file is kept with **Keep this copy** on Upgrades once its library is Managed),
   **Keep lossless audio where you have it** (ticked: in Managed Radarr libraries, not 4K, a movie whose file is x264
   with a TrueHD, DTS-HD MA, DTS:X, FLAC or PCM track moves to a Lossless copy of its profile, where most x265 groups
   score nothing: only the top x265 ranks (Prof, SEV, Sartre, QxR) can still replace it with a smaller file and lossy
   audio; unticked, those movies are
   upgraded like the rest), the languages
   (**Mostly English**, recommended: a film in another language is still grabbed in its original language, while
   dubbed releases are refused and dual-audio ones score far lower; or **I want dubs or dual-audio**, which allows
   them, without extra points (a better-scored English copy can replace one), and turns the language guards off),
   and a type per library: **Read only**, **Language guards only**, **Managed**, and **Managed (4K)** (on a 4K
   library) or **Managed (anime)** (on any other), Read only picked and recommended. Each column says when to pick it
   (**What do these types do?** below says what each does), and a **Suggested** pill marks a choice per library from
   its name (the main Radarr and Sonarr: Managed; a 4K library: Managed (4K); an anime one: Managed (anime); music,
   sports and the like: none); **Use the suggestions and go on (N)** sets the N libraries marked Suggested, leaves
   the others on their pick (N counts only libraries it would change) and opens step 4, which says what was set (step 3 again when a preset picked
   with it changes another answer: it names which). On a
   re-run only a library the config doesn't hold yet is suggested: a saved type, Read only or Managed, is never
   suggested away (a first-start config still gets its suggestions), and step 3 says so when nothing is marked
   Suggested. The step says when to take which: Suggested is the usual choice, Read only is for looking around (it
   changes nothing; Settings → Libraries changes it later). Under each library's name stand its titles, files
   and size, and for Radarr how many of its files are x265,
   once the libraries were read.
   Language guards only keeps the library's own formats and scores and adds just the language guards. Managed (4K)
   and Managed (anime) keep the library's own profiles and qualities and add TRaSH's 2160p HDR/DV/Atmos or anime
   formats and scores (the packs, [tiers.md](tiers.md#4k-and-anime-packs-opt-in)); their row and the Review step say
   what to check first (a 2160p quality in the profile; Sonarr's Anime series type). A 4K library has no plain
   Managed choice (here, on Settings → Libraries and in the config check): the 1080p ladder would block HDR
   (`"uhd": false` marks a 4K-named library that is really 1080p, and then Managed (4K) isn't offered). A library made
   Managed gets the example's features; the confirm lists them in words. The language guards then follow the
   Languages answer only, never the library's name: a library named anime on plain Managed gets them on with Mostly
   English, and a re-run that changes nothing reviews as **Nothing to change**. Own ladders and a second ladder per
   library are set in the config file.
4. **Quality profiles:** **Read the profiles** asks each library for its profiles and how many titles use each
   (`arrtool.py profile-usage`, only reads) and ticks the most used one when nothing is picked yet. Until then a wide
   names field takes the profiles named here; a library that can't be read says "Couldn't read the profiles; type
   their names below", with the reason. With every
   library Read only it says there is nothing to pick, with Back to step 3 and Skip this step.
5. **Apps:** **Look for apps** (only reads) finds the download clients, media servers and helpers and picks each one it
   found at its address (set Not now on any you don't use; a later look doesn't pick it again); you can pick another
   address, type one (an app on a custom port), or Not now. Each app that takes a key has its field in its own row
   from the start: type the key there and it is saved when you press Next, Back or Update (a blank field changes
   nothing), for the address picked in that row under the variable the config will name (tested after Save, on
   Settings → Keys); a key typed in a row with no address picked is refused on its row. **Update** keeps the step's
   picks and keys and stays on it (a Bazarr server's key field shows once its address is picked). Every row has one
   shape: **Address**, then its key. An app already in the config (one server) shows its address in a field: leave it
   to keep it, or type its new address if it moved. The new address is kept with the step, checked as a new app's is
   (http or https, no user name or password in it), and written by the wizard's Save with the rest (its address only:
   every other setting on its card and its key's name stay); the row marks it **changed**, says what it was, and that
   the next checks use the new address and nothing else changes. Review and the confirm page list it as *address: old
   → new*. A key is never moved with it: one saved for the old address isn't sent to the new one, so the row's key
   field then saves for the new address (its pill says when the saved key belongs to the old one), or save it on
   Settings → Keys after Save. Several servers of one app (a list) keep their addresses as text, each changed on its
   Settings → Integrations card. An app in the config gets its key field too, saved and tested as Settings → Keys
   does; its one pill reads **Connected**, or **saved, refused** when the key's last test failed. A key set in the
   container has no field here either, picked or not: its row says where to change it (Unraid: Docker → Optimizearr →
   Edit → its variable). NZBGet, Transmission, Deluge and rTorrent have no key or login field on this step: their row
   says a login, if the web UI asks for one, goes on its card on Settings → Integrations after Save. A download
   client's user name and password are optional: the row says so, unless the client is known to ask for a login
   (qBittorrent answering 403 to Look for apps, or a refused login in the Apps check). Several Bazarrs each get a tick
   box, a key and tick boxes for the libraries they serve (none is guessed). Prowlarr is an optional row; with the
   local connection it is read from its appdata folder (Connected when the Apps check reads it already; else found
   there, not answering, not found, or waiting for the server address), so there is no key to type. Transmission,
   Deluge and rTorrent get a row when Radarr's or Sonarr's own download clients use one (as the last Apps check read
   them), when Look for apps found one, or when the config has one. With a torrent client around it also asks about
   private trackers: your indexers as tick boxes (the ones Prowlarr marks private or semi-private first and ticked for
   you, then those whose privacy isn't known, unticked; the public ones folded under "Public indexers (no ratio to
   keep)") and a field for others; ticking or typing one answers Yes.
6. **Reports:** the jobs that only read that are off by default (format and profile backup, Radarr and Sonarr backup check, tags and import lists,
   file integrity, and the torrent check and dates snapshots when those apps are connected), each a tick box; one
   already on has its box ticked and grayed (Settings → Schedule turns it off). Everything that changes something
   stays as it is; the upgrade search stays off until Setup's last step turns it on, once the plan is applied and the
   safety checks work (when it is on already, the step says Save leaves it on).
7. **Review:** what Save changes, grouped (libraries by mode, apps to connect with where each key goes, reports turned
   on, other), then **Stays as it is** for notes that aren't changes (a library's type set in the config file, the
   Lossless copy of a library that is Managed already and whose own config lists it; a Lossless copy Save adds, or one
   that starts moving titles because Save makes the library Managed, is listed as a change), what happens on Save, and
   the raw config change folded under it. **What this means for your files** counts, for each library Save makes
   Managed, its files by rank and the files that would score too low because of their name (`arrtool.py setup-preview`,
   only reads, on a copy of the config Save would write). The page comes first and the numbers fill in; a library that
   can't be read within three minutes says so, and Save never waits for it. **Save…** waits while Changes to apply holds staged changes. With nothing to
   change, **Done: back to Setup** closes the wizard as Not now does.

The answers are kept in `state/wizard-draft.json` (names, addresses and choices only, never a key, a password or a
cookie), so the wizard can be left and picked up again. An address a step refused is shown again without a login and without
what followed a `?` or `#`: neither goes into that file. The confirm page saves only the answers it lists: when another
tab changed one since, nothing is saved and the last step shows them again. When the settings it sets changed somewhere else since, those
answers are dropped and every step says so: Save never puts an old setting back. A re-run starts from the config as it is and lists
only what would change. Nothing reaches `instances.json` until **Save…**, which goes through a confirm page and the same
config save as Settings: the model check, the old file kept in `state/config-backups`, and the reload. It never
writes to an arr, applies a plan or turns on a writer. After Save it runs the Apps check, the library audit, Upgrades
and the storage check and makes a plan (all only read), then shows how many files would score wrong and why (Read only
libraries aren't scored: it says "not checked" for them), every library's files, size and x265 share (Read only ones
too; with a `storage` block, which makes that check walk the disks, it waits for its weekly run), **Next: review the
plan on Changes**, and the Setup steps still to do.

Prefer to do it by hand? **Setup** (System → Setup) lists the same steps, each with a link to its page. Two kinds of
step are listed but never counted in "N of M steps done", each with its own pill and its own fold:

- **Optional**: a step any server may skip. Today that is **Get alerts on your phone** (1.0.7), done once Settings →
  Notifications has a target, or **skipped** (gray) with **No thanks**. Its fold is open while it is unanswered.
- **Not needed here**: a step this server doesn't need. **Private trackers?** when no torrent client is set up, **Safety
  checks working** on a static connection (the cache, mover and parity checks don't run), and **Fix the file names** and
  **Require x264 in the name** while no library is Managed. Each row says why.

**Turn on the upgrade search** follows the search's real state: on but stopped by you (or on an
error) it shows that word in amber, as Status' Upgrade search tile does, and is not counted as done.

## Your first week

What runs on its own once the setup wizard has saved (every job here only reads):

| When | Job that only reads | Where to look |
|:---|:---|:---|
| Every 30 minutes | Queue cleaning, report only | **Queue** |
| Every 6 hours | Apps check, **Edits in Radarr or Sonarr** | **Apps**, **Status** |
| Daily 03:30 | **Config check** | **Status** |
| Daily 04:00 | Library audit | **Mis-scored files**, **To fix** |
| Daily 04:30–&#8288;07:05 | Release groups, arr settings, upgrade report, broken imports, TRaSH and Dictionarry changes, Seerr and Usenet checks | **To fix**, **Upgrades** |
| Sunday 06:00–&#8288;07:30 | 4K HDR, indexer scorecard, media server, subtitles, storage, watch history | **To fix**, **Indexers**, **Storage** |

**Last night** shows what ran between 20:00 and 08:00; **Run now** runs any job that only reads. Trends draws a disk-full
forecast after about two days and a burn-down after about nine; the **Weekly report** comes Sunday at 09:00.

**Off at first:** integrity scan, torrent audit, hygiene audit, backups, the Radarr and Sonarr backup check, posters (all
only read). Turn each on from its empty page or **Settings → Schedule**.

## Finding your way around

The page has a sidebar like Radarr's. From the top:

- **Status**: one line that says whether anything needs you, then a tile per area. Start here every day.
- **To fix**: everything any job found that you should look at, each row with a button or the command to run.
- **Queue**: what queue cleaning found in your downloads.
- **Changes to apply**: every change you staged on any page. Nothing reaches Radarr or Sonarr until you press
  **Run plan** and then **Apply…** here.
- **Library**: Wanted, Upgrades, Mis-scored files, Storage, Trends. On a wide screen it stays open when the whole menu
  fits the window (1.3.0).
- **Ranks and profiles**: Ladder (your ranks and scores, with What if, Explain and the other guides), Styles (what
  each style does with a title) and Profiles.
- **Media server**: Media servers (Plex, Jellyfin, Emby) and Leaving Soon, dimmed until you set one up.
- **System**: Setup (your first-run checklist), Apps (health of every arr), Indexers, Tasks and logs, Activity log.
- **Settings**: keys, login, libraries, schedule, notifications, integrations, rules, general, import settings.

Pages that belong together are one hub with tabs across the top:

| Sidebar link | Tabs |
|---|---|
| Changes to apply | Changes to apply · All undos · Undo an apply |
| Upgrades | Upgrades · Upgrade search |
| Mis-scored files | Mis-scored files · Naming fix · Not in your language |
| Trends | Trends · Weekly report |
| Ladder | Ladder · Groups · Your ranks and formats · Explain a release · Other guides (TRaSH and Dictionarry · Templates) |
| Styles | Styles · Titles by style |
| Profiles | Profiles · Lidarr |
| Media servers | Plex · Jellyfin · Emby |
| Setup | Setup · Setup wizard · Recommended setup |
| Tasks and logs | Tasks · Logs · About and support |

A few things work the same on every page:

- **Buttons have one role each**, so you can tell at a glance what a press does:

  | Role | Looks like | Used for |
  |---|---|---|
  | Primary | filled green | the one main step of a card or section (Save…, Apply…) |
  | Secondary | outline | a row's own action (Rename…, Import…, Search now) |
  | Quiet | words only, a box on hover | More, Run now, Check again, Explain |
  | Danger | red outline; filled red only on the confirm page | anything that deletes or removes (Replace file…, Remove…) |
  | Off | dashed outline, gray words | a button that can't be used yet; the line beside it or at the top of the page says why |
  | Link | link color, no fill (with → when it opens another page) | opens a page; never runs anything |

  A label is a few words (verb first); the whole story is on the confirm page a … button opens.
- A long page has a row of pills under its tabs that jumps to each section (with its count), and **Top ↑**; on a
  wide screen it stays under the toolbar while you scroll: To fix's tabs, Settings → General and Notifications,
  Help and Apps.
- The sidebar's foot (a wide screen) says the upgrade search's state, whether all changes are paused (amber when it is)
  and the free disk space, each a link to its page. Where the foot isn't shown, the header says *Upgrade search:
  held* while the search is held (a phone: an amber dot and *held*).

- A page that isn't set up says so beside its name, *(not set up)* or *(off)*, and shows the config block to paste
  and where its key goes. Each page's short explanation is folded under **About this page**; opened, it pushes the
  page down instead of covering it.
- A button's result shows in a banner at the top of the page it comes back to (with its Undo, when it has one). The
  **×** at the banner's top right closes it. With script off, reloading the page shows it again; with script on, a closed message stays closed.
- On a phone, a row of tabs (not a row of sort or filter pills, which wraps) is one line: with four tabs or more it
  scrolls sideways (a fade at its edge says there is more), and the tab you are on comes first when it would start off
  screen. In a card, a long value (a sentence, an error, a field) sits under its label instead of beside it.
- **Help** (the header's book icon) explains the words the page uses. Its **Where is what** is built from the sidebar's own
  lists, so every page is in it (Setup is named "Setup (under System)"), and a word's entry is highlighted when a link
  lands on it. The header's gear and the sidebar's Settings
  open the same tab, Settings → Libraries (Keys is empty on an Unraid connection, where the keys are found on their
  own), and so does a bare `/settings` link (Help, an old bookmark; a refusal about a key still opens Keys, at its
  row). The header names any job running now.
- **Find a title** (the header search, `/find`; a title's pasted Radarr, Sonarr, TMDb or TVDb address works too)
  searches every title the audit read, plus the matching rows on To
  fix, Queue, Upgrades, Mis-scored files and Wanted. Each word you type must start a word of the title: "the" finds
  *The Thing* but not *Brotherhood*; accents and punctuation don't count ("butthead" finds *Butt-Head*, "amelie"
  finds *Amélie*). A To fix row found by its details says what matched (*matched “PixelForge” in its details*). It
  says when a title is not in the last audit, and sends a pasted release name to Explain.
- Changes to apply, Apps, Indexers and Tasks carry a badge when changes are staged, an app reports a health error,
  an indexer needs a look (Indexers' own amber badge, never added into Apps') or a job is failing (the System group
  sums them, its worst color only: a red sum counts the red badges, an amber Indexers *1* beside them is named in
  its words, not added). To fix's badge is Status' own count, in
  two small pills: red for broken now, amber for the more problems, written *9 +11 more* (hover, or a screen reader: *9
  broken now, 11 more problems*); with nothing broken it is one amber count. Setup shows a badge such as *9/10* until every step is done.
- Every badge names what it counts, on hover and for a screen reader: Tasks' the failing jobs (*2 jobs failing: Library
  audit, Config check*), Apps' the apps, Indexers' the indexers and the apps' own indexer health (Prowlarr's
  errors, a library's indexers unavailable: red). A closed group's sum lists each page's part.
- **Tasks** opens on what needs a look: failed, needs a setting, findings, out of date, running or queued. The jobs
  that worked fold to one line under them, the off ones to another; **All** shows every job. A link to a folded
  job's row opens its fold. **Logs** lists each log's last result, failed ones first; a log has **Newest line ↓**.
- Changes to apply counts the planned changes not applied yet. When its *1* is a step, not a count, it says so
  (*1 step to do: updated to 1.1.3, so run plan, then Apply if it finds changes*). After an update the service makes
  that plan by itself, once, when the update's own checks are done (1.2.3). It only reads and is never applied. With
  nothing to change and a config check that passed since, the step goes away; else it says *12 changes in the plan made
  since the update to 1.2.3: read the plan, then Apply*. It never runs in safe mode, with only Read only libraries, or
  beside a job, an Apply, a restore or the upgrade search, which starts after it (or an hour after the update). When the
  last plan is applied and
  only Optimizearr changed since, it says that often there is nothing to apply.
- Status' **Tasks** tile names its jobs: the failing ones under the value (all of them on hover past three), or the
  jobs on (*6 reports on: Library audit, Config check, …*, whole on hover; Tasks says "jobs on" too).
- The Apps summary lists the Radarr and Sonarr libraries it counts as chips, above the link to their table.
- A page whose report hasn't been written yet says what it will show, when its job runs next, and offers **Run
  now**. An empty page whose job is off offers **Turn on and run now…** (a Settings save, confirm page first), only
  for jobs that only read. While Changes to apply holds staged changes that button shows grayed, with why beside it
  ("Only this button waits, until the 2 staged changes on Changes to apply are applied or discarded. Settings →
  Schedule works as usual."); the page names Settings → Schedule once.
- Each page's toolbar has its actions next to its links, a divider between them (the actions start a job that only reads;
  the links open a page): Check config and Check for edits in Radarr or Sonarr on Status (*Check for edits*
  on a phone; its To fix link is the sidebar's), and **Check again** (re-runs that page's report that only reads; once per 2 minutes) on Apps, Media
  servers, Upgrades, Upgrade search, Indexers, Mis-scored files, Profiles, Lidarr, Templates and Storage. Changes to
  apply has its one Run plan button in its step 2, not up here.

## Status

- **The verdict line:** *All good.* with last night in short (1.2.9: the files that came in, the upgrade search,
  unless it is off, and the jobs that failed; the files, the grabs and the failed jobs link to their lines), or how
  many things need you, counted in words on one line
  (for example *2 broken now · 124 more problems · 20 to decide · 1 change staged*), each count a link to its
  place: Broken now and the problems to To fix's Problems tab, *to decide* to the to-decide line on Suggestions (or
  Storage ideas), the staged changes to Changes' plan. Downloads waiting for an import count among the
  problems. **To decide** counts lists, each Suggestions or Storage list once however many rows it has (one title can
  sit in several lists); To fix's Suggestions and Storage tabs say the same number, how it splits between them, and
  name the lists (up to four a tab), each a link that opens its section.
  Until Setup is done, the first line of the headline is *Next step: ...* (the step on the way to turning the
  upgrade search on), with **Hide** at its right (it comes back when a step is done or undone). A Setup banner under
  the tiles shows only when it says more than that line: the upgrade search's warning, or a library that is gone or
  can't be read. Counts never split from their words, even on a phone.
  *All good* isn't said (1.2.10) while jobs missed their runs, or while the upgrade search is on, something has
  held it for over 24 hours and there was no search in that time. The verdict is then an amber *Nothing is broken, but 5 jobs missed their runs*,
  with a link to those. A job counts when its last run is older than twice its schedule and older than 48 hours. One you just turned
  on or moved counts from that moment, and one that never ran doesn't. Tasks'
  *Overdue* also lists the ones past twice their schedule for less than 48 hours. It sends no alert.
- On the first day (1.2.3), until something was applied, checks that never ran are one closed gray line, *14 checks run by
  themselves*, with the button to run them now inside. While the next step is the plan, the list doesn't name it again.
- **The list:** one ordered list under the verdict: Broken now (its rows and their buttons), the amber stops that
  worked, then a **Plan and apply** step (under *After that*, or *Next step* when nothing comes first) when changes
  are staged or a plan is waiting to be read and applied. When the plan already holds what is staged, the step says
  *The plan is ready* with how many changes it makes in how many libraries. The Problems areas and the To decide lists are To fix's own
  (1.1.2, the owner's call: the verdict's links lead there).
  **Last night** in the toolbar shows what ran and changed between 20:00 and 08:00. A job that failed says why in a line
  (1.2.7), also when a later run worked; a failure from before the update has no reason.
- **Problems** are amber (they need you), Broken now red, To decide gray (when you have time). On a phone a To fix
  row's **Hide** buttons sit in its More menu. When a job missed its runs, a gray line under any other verdict says so,
  with a link to them on Tasks.
- **Problems** are listed on To fix most important first (downloads waiting, files that won't play, replaced with worse
  or back and forth, mis-scored files, then the rest). A check whose last result an older version made is listed apart, gray, under
  **From before the update** with **Check again**, and is not counted until it runs again with this version's rules
  (only after an update that changed a check's rules; a plain update leaves the numbers alone). The sidebar's To fix
  badge and To fix's Problems tab leave it out the same way. On every To fix tab these lists come after the ones that
  count, closed. The weekly report says *from before the update, not counted* beside each. When such lists are all
  that is left, the verdict is a neutral *Nothing new*, never *All good*. Alerts and arr health stay under Broken now,
  and are counted there only: with something broken, Problems counts the rest (the cards under it) and the verdict
  says *9 broken now · 11 more problems*. The sidebar's To fix badge and To fix's headline say the same two numbers
  (one count); To fix's Problems tab counts its rows, the alerts included.
- **Broken now:** failing jobs and checks, apps that don't answer, a failed Apply, a full disk. The first three rows are
  whole; more are named in one fold and are whole inside it (1.3.0). Two or more apps that can't be read are one row, with
  what each one said and its exact error in a fold. The verdict counts every row, folded or not. Each row has a red
  edge and a bold red headline; its explanation and links are in the usual colors. A report that exited
  with its own findings headline is never broken, whatever an older version stored: the first start after an update
  closes such a "job failed" alert quietly (no push). Jobs that failed the
  same way (one arr down) are one card, such as "radarr isn't answering · 10 jobs failed", naming the jobs, with the fix
  line and **Open Apps**; each job's own **Run again** is on Tasks.
  The row *Queue cleaning stopped itself* is amber, not red. Its safety stop worked and nothing was removed.
  It sits under its own heading, *Stopped itself, nothing removed*, and counts with the problems, not as broken now.
  A safety stop alone makes the verdict, To fix's pill and the phone's dot amber.
- **Tiles:** the config check, the upgrade search, app health, tasks, the x265 share (it names a library that isn't read any more
  and so isn't in it), the disk (the free space of the library that fills first, with
  [Trends' forecast](trends.md#disk-forecast) of the weeks left, amber under about six months) and space saved,
  each linking to its page (the → at a tile's top right). A tile's value is colored only when something isn't fine; a
  long line under it is cut at a word, whole on hover. The Apps tile names the row that made it red (a library that
  isn't read, Prowlarr's or a client's error; a Lidarr that is only read after the rest). It links to Apps' list of things
  to look at, or with one thing to that library's row, opened; it is amber when
  only warnings are left. The upgrade search tile's value is one word (*waiting*, *held*), what it waits on on the
  line under it (*on the mover check: not set up*).
- **A safety check that isn't set up** (the mover on Unraid, say) gets its own card while the upgrade search is on:
  *The upgrade search is waiting for the mover check*, its two ways out as two short steps, and one button to
  Settings → General → Safety checks. A Cloudflare cache that is down says that instead (*The upgrade search is
  waiting: the Cloudflare cache doesn't answer*), with the exact error folded under it. While the card shows, the Setup banner
  stays hidden (the card is its next step), unless the banner has a warning of its own.
- **What acts differently** (1.3.0): the notice after an update has up to three lines on what the new version does
  otherwise by itself, each with a link. System → Tasks and logs → About keeps them.
- **After an update:** a notice under the headline headed *Updated to 1.0.7*, then *Run plan and Apply so the updated
  formats reach your arrs*, with a link to Changes to apply. With nothing to press
  (checks that run again, or a plan that comes by itself) it is one closed line instead: *Updated to 1.0.7 · 3 checks run
  again by themselves*, with the list and its button inside. Once the update's own plan has found changes, it
  gives their number and says *Read the plan, then Apply* instead. It is amber when it is the only warning on Status, and a
  plain note when other amber boxes already show. Once the config check has seen the update's changes (1.1.6), an amber
  row with the Problems, *Optimizearr 1.1.6 has changes to apply*, says it instead: how many, that nobody edited anything,
  what is held, and **Run plan** (or read the plan, then Apply). It stays until the next Apply passes (only while a library is Managed).
  When reports on Tasks are from before the update or the last Apply it names them (each with its reason), with
  **Run new and out of date checks (N)** beside it: the checks that are new (never run) or out of date, one
  after another. Jobs that change things are listed as "run by you from their own page", with a link; no button here
  runs them. At its first start with new check rules the service also queues the old reports itself, a minute apart, once
  for those rules (a job that is off stays off). The notice says *by themselves* only for the checks that are queued; the
  others run at their next time on Tasks. More than five checks are one closed fold; one or two are a plain line each,
  with when the check runs by itself and **Run it now**. Tasks' **Run checks now**
  card shows the same list, the same button and the same count.
- **Latest imports** (the name Upgrades gives the same list; a first download is marked *(new)*): the
  newest five from the last upgrade report (size, codec and score change), each linked to its title page (an import that scored lower
  also links to Explain), and how many more the whole report holds. Its score is the arr's **score at import**; a title
  page's Files show the score now; the small size bar shows how much smaller (left) or bigger (right) the new file is
  (a full half of the bar is 10 GB or more), said under the table; an x265 file replaced by x264 is marked. *(no
  rank)* links Help's entry on ranks, and a score of 0 says no rank or other format matched. Space saved is in the
  formatter Upgrades uses (*7.16 TB*); the config check tile says *just now* after a fresh check. The last searches
  link the same way.
- **Now playing:** what Plex, Jellyfin and Emby are playing now (titles and how many people, never who). The **Replace
  file…**, **Delete this copy…**, **Rename…**, **Put the date back…** and Leaving Soon **Delete ticked…** confirms
  warn when the title is playing.

Status is a summary: the upgrade search and its safety checks are on **Upgrade search**, the audit on **Trends**,
disk space on **Storage**, unknown release groups on **To fix**. With script off, the page reloads itself only while a job runs, so
open sections stay open, and **Stop auto-refresh** beside the heading ends that. With script on, it reloads itself
once something it shows has changed, keeping your place and the sections you opened.

## To fix

One list of everything that needs you, from every job: downloads waiting for a manual import, mis-scored files,
broken files and dubbed first audio tracks, 4K HDR problems (Dolby Vision without HDR10 and a file labeled 2160p
whose video isn't 4K, such as 1920x1040: **Set to 1080p…** (or 720p, the size the video really is)
sets its quality label to the same source at that size, after a confirm that lists each file, old label → new; the
section's bar sets the ticked rows the same way, and the title page's Diagnostics has the button too; a file name
that carries the label, such as *[Bluray-2160p]*, keeps it until the file is renamed on Mis-scored files; **Undo this
run…** on Activity log → Undo puts the labels back), encodes the
arr holds as Remux (**Fix the label…** on a row, or **Fix the ticked labels…**, on a library that allows it; Undo is
on Activity log → Undo; `repair-quality` does the same from a terminal, see [commands.md](commands.md)), release groups
stored wrong, files far smaller than usual, titles replaced with worse or going back and forth, new groups, TRaSH and
Dictionarry differences, and titles that never find anything.

- **Length and Broken now (1.1.2):** a tab shows 4 rows a section, its first section open; an area's page shows 25
  rows a page, and a group of more than 10 rows shows its first 10 with *Show N more in this group*. Broken now is
  Status' own list, every row; a stop that worked (*Stopped itself, nothing removed*) is a section of its own under
  it. Hide keeps your place: with script the counts are rewritten in place and the focus goes to the next row;
  without it the result shows first with *Back to the row ↓*. Undo in the message puts the row, the counts and the focus
  back (1.3.0). Keys: `j`/`k` move, `x` ticks the row, `Shift+x` ticks every row from the last ticked one to this one,
  `u` goes to the newest message's Undo, Escape closes a row's menu and goes back to the row (`?` lists them all).
- **Before a library's first full Apply (1.2.3):** mis-scored files that match no rank only because the ranks aren't in
  Radarr or Sonarr yet are a note, *These wait for your first Apply*, with a link to Changes. They aren't counted here or
  on Status. Files whose name lacks the codec, and every other problem, show and count as always.
- **Filed as fine (N):** each section keeps rows that are probably fine in a fold, with the reason, and doesn't count
  them: a season whose episodes all run about the same short length (Sonarr's runtime is probably wrong), an SD file
  from before 2008 with a low bitrate when no search of the title since the file came in brought or grabbed a better copy
  (the row says how many searches and when the last was; a search with no known result says so), audio in the title's original
  language, titles with English in the file but not first (one tip row about your media server's preferred audio
  language), and titles replaced with worse or going back and forth that the upgrade search is resting. Of those titles
  these are filed too (1.1.3), each with its reason: a low import score of a good release that the next audit has yet to
  look at (3 days at most), a title that settled on its best copy, the same release imported again, a drop under the
  profile's upgrade step, and a file you gave the low score. A resting title whose file is clearly worse than a copy it
  had in the report's days (500 points or more) counts, with both scores and what to press.
- **Settings changed in Radarr/Sonarr** (Suggestions): each change arr-settings found, in plain words: what changed in
  the arr's own labels (*Indexer Tracker (Prowlarr): switched off for all searching*, *RSS on → off*), why it matters,
  who likely did it (Prowlarr for an indexer named "(Prowlarr)": it turns an indexer off after repeated failures) and
  how to set it back, with **Open in Radarr ↗** (or Sonarr, or Prowlarr) at the right page. The exact text the check
  wrote is in *The exact change* fold. A change Optimizearr made itself (an Apps fix button, Set the suggested
  priorities…, a Keep it fixed switch, matched against its own journal) is under Filed as fine: *Made by Optimizearr at
  …*. A change that touches a safety rule (Remove Completed or Remove Failed on a Usenet download client, a root folder,
  a remote path mapping, who can log in) is a Problems row instead, under **Arr settings that touch the safety rules**,
  with why it matters for the Usenet, quarantine and login rules.
- **Legacy files with a known group** and **Legacy files that score lower after a fix** (Suggestions, 1.3.0): what the
  **Real groups of legacy files** check is sure of. The check is off, and looks when you press **Run now** on Tasks. Each row says
  the group and the score, now and after, the size, and where the group was found. They are good to know and not counted.
  - A press takes the ticked files of one library, at most 200, behind a confirm that lists them all. The first press in a
    library does one title only.
  - The second list holds every file whose score drops. One that falls under the score where upgrades stop can then be replaced
    by a new copy, and its row says so. The confirm is red and says how many those are, with their size. Leaving these files as
    they are is the safe choice.
  - If a run is cut off, a row with **Finish it…** stays there until you press it.
- **4K HDR → Set all N to 1080p…** (also 720p, 480p) sets every fake-4K file of that size from one confirm that lists
  every file. Only Dolby Vision with no HDR10 fallback and a file labeled 4K that isn't are counted (1.1.3). A plain
  SDR file and generated HDR are notes, since the check can't tell whether an HDR release exists. A file whose name
  says SDR or upscaled isn't listed.
- **The section pills** under the tabs name each section with its count (Problems' counts amber, an empty one
  dashed and gray); a pill jumps to its section on the page (opening it if it is folded), and the row stays under
  the toolbar while you scroll a wide screen. On one section's own page they open the other sections.
- **Check all again (N)** under the tabs re-runs the checks behind these lists at once (each section's own Check
  again, together; it only reads, no confirm page). A row whose button you just pressed says **Fixed just now: checking
  again…** until its check has run again by itself.
- **After an app was down (1.2.7):** when Radarr or Sonarr answers again, the checks that failed on it and only read run once
  more by themselves. Until then their row says when they failed, and which run again and which wait for their next time.
- **Out of date rows (1.1.3):** when a title page finds that the app no longer has the title, its rows say
  *Out of date* and lose their link until the checks behind them have run again.
- **legacy import:** a row or a file whose group is a label Optimizearr gave it (`LEGACY264`, `LEGACY265`,
  `LEGACY264HQ`, `LEGACY264LO`) has a small **legacy import** tag (on To fix rows and cards, Mis-scored files and its
  re-encode suspects, and the title page's files); it links to Help, which says what the label means.
  Nothing is wrong with the file: the label only sets its score. Mis-scored files and a title's files show it too.
- **The headline** of Problems says Status' numbers: *9 broken now · 11 more problems*, then the areas under them
  (*Broken now comes first, as on Status. Then downloads that need you (4), …*). Filtered by text or library, it
  counts the rows shown instead.
- **Three tabs:** **Problems** (wrong now; only these count on the sidebar badge), **Suggestions**, and **Storage
  ideas** (duplicates, untracked files grouped by title folder with one Hide per folder, watch-history ideas,
  qBittorrent torrents to tidy). A **New** tab lists what was first seen in the last two days (a check's
  first run, and its first after an update, is what the next ones are compared with, so nothing in it counts as new). **Library** (`/fix?lib=`)
  shows one library's rows, on every tab; each tab then says *45 of 185* (the number in every library, the one the
  sidebar badge and Status count). A list from before the update is left out of its tab's number (in every tab) and
  said apart with its check's **Check again**.
- **Each row** says what to do and shows its first button, with a **More** menu for the rest (one open at a time,
  with **Close ✕** inside; Skip in upgrade search and Hide sit in it as rows of small buttons, even when Hide is the
  only other action). A row that picks a rank (a new release group) has the rank list, starting on the suggested
  one, and **Stage this rank**. **Broken now** holds the same alerts as Status: each row's first button opens the
  place it is fixed (Apps, Its log) with its Check again beside it, and each row clears itself when its check passes.
  Rows that share advice sit under one *What to do* band; a row whose advice is its own says it in the row. Its first
  sentence is what to do, the reason comes after it. A row whose files are all marked for replacement already, while
  the upgrade search is on, says *Nothing to do here* and isn't counted (Audio language, Dubbed, Foreign-language). When
  a guard of the upgrade search holds the title (a file you picked by hand, say), the row says that, leads with **Allow
  an upgrade…** and counts (1.1.3). A press marks its rows at once; the checks behind them run again a minute later. A
  section whose rows have different advice says when it was checked, with **Check again**, at the right of its
  Review one by one line (on an area's own page). A long command shows
  what it runs (`arrtool plan`) with the exact line to paste one click away. A title row is marked *resolved since
  the scan* when a newer import came in (left out of the counts). A series' row needs the import of the episodes it is
  about (1.1.6). A row that knows only the season stays until its check has run: an import into that season queues the
  check, at most once an hour (not one you turned off: that waits for **Check again**).
- **Hide** (30 days or for good) takes a row off the list. A row that sums up several things (**Edits in Radarr or
  Sonarr**, mis-scored files of one cause, wrong release groups, unused tags, seasons, lists of torrents) has **Hide
  until something new**: it stays hidden while it lists only what it listed then, and comes back when anything joins it,
  within the 30 days too (1.1.9): also a library that can't be read, a refused key or another tool's writing beside a
  hidden edit, and a file past the first 500 a report lists. That ends the Hide, also when the new thing goes away
  again. A Hide on such a row from before 1.1.9 ends once, as it doesn't say what it was for.
  An Audio language row and a folder nothing tracks work the same (1.3.0); a Hide from before on those stays.
  Each section has its own *Selected in this section* bar,
  right under its rows (Hide selected for 30 days, Hide selected for good, Stage selected, Select all N in
  this section), which stays in view at the bottom of the window while you scroll a long section, ticked or not. On a
  phone it sits at the end of its list until you tick a row, then stays in view; each *What to do* band has
  **Select these N** for just its rows on the page.
  - **Counts and caps.** The bar's buttons are faded and it says *Tick rows first* until a row of that section is
    ticked, then counts them as you tick (*4 ticked:*; ticks in a folded list can't be counted, so the bar says
    *more in a closed one*). A line under the buttons gives each button's cap, from the numbers the confirm pages
    check (*Per press, at most: 200 to hide · 10 to search or unmonitor · 40 to skip*; on a phone, once a row is
    ticked); over a cap, a command's
    confirm lists only the first ones and says how many are left (Hide selected and Stage selected refuse a press
    over theirs and change nothing).
  - **Bulk commands on the bar.** The bar also has a button for each one-title command a row of that section offers:
    **Search the ticked…**, **Search subtitles for the ticked…**, **Rescan the ticked…**, **Refresh the ticked in
    Plex…**, **Unmonitor the ticked…**, **Monitor the ticked…**, **Skip the ticked for 30 days…** and
    **Stop skipping the ticked…** (1.3.0, on rows the upgrade search skips now). Each lists every
    command on a confirm page first, then sends each one as its row's own button would, with a cap a press (10
    searches or unmonitors, 25 monitors, 20 rescans or media server refreshes, 40 skips or stops). Jellyfin and Emby have their
    own button, **Refresh the ticked in Jellyfin or Emby…**. Monitor the ticked…'s confirm is
    red: monitoring turns on the arr's own searching, RSS and the upgrade search for each title, and it says how many
    may download. Unmonitor, Monitor, Skip and Stop skipping need the tick box *I checked the list: unmonitor these 3
    titles*; without it nothing is sent. Search, subtitles, Rescan and Refresh in Plex delete nothing and have
    no tick box. While all changes are paused, only **Skip the ticked for 30 days…** works, as the row's
    own Skip does (both only hide rows here); the others are refused. Dubbed and Foreign-language have
    **Let the upgrade search replace the ticked…** (the row button's red confirm, at most 50 files a press, off
    until you turn it on).
  - **Hidden** above the list shows the hidden rows (*hidden for good* or *until* a date) with **Show again**, and tick
    boxes with **Show the ticked again** (1.3.0). New items send one quiet alert.
  - **Undo** (1.3.0): the message after Hide selected has **Undo: show them again**, for the last ten such presses, until
    a restart. A list you filtered stays filtered after every button of the bar.
- **Group rows.** One finding in several places is one row, counted once, with **See the N titles** (episodes,
  libraries) opening its list of rows underneath, each with its own buttons and tick box: the *just not first* tip,
  a library's legacy-labeled *just not first* titles (one row per language in the file, with **Let the upgrade
  search replace these N…**), a season's episodes with the same finding (Files far smaller than usual, Files that look broken)
  and one arr setting changed the same way in several libraries. A group of one stays a plain row; a title hidden
  before stays a hidden row of its own. **Filed as fine** says a reason shared by several titles once, with the
  titles under it; it and a group row's list open when their link is followed.
- **A row's id** (what Hide, *new* and the counts remember) is built from report facts: the library, the arr's ids,
  the finding's kind, a key the report keeps; never from the page's words or how many rows a group holds. When 1.0.8
  changed an id's form (an Audio language row of one file, a Storage ideas row of one file, an Arr settings change, a
  Usenet finding), a row hidden under the old id stays hidden and doesn't come back as new.
- **Review one by one** (`/fix/review`) shows one card at a time with its buttons, Previous, Next and Hide (30 days
  or for good); under the card it links **Hidden**, where a hidden row is shown again. Each tab with three or more
  rows starts with **Review all N one by one** (Problems, Suggestions and Storage ideas alike), which walks the whole
  tab; an area's own page has **Review one by one →** for its rows. A button that acts on the title (a search, a Skip,
  Stage as Keep or Efficient, a confirmed Remove… or Replace file…) and Hide go on to the card that comes after, with
  one line above it that says what was done; Hide has its Undo there. A button that opens another page (a rank to
  stage, Fix the label…) leads there, and a refusal and Cancel stay on the card. The cards keep the list's order and
  none is passed over: a row whose title got a command a short time ago only has the list's label ("Search sent 2 min
  ago", "Fixed just now"). A review opened again starts at the first row that has no answer yet; one whose command
  failed, or that is still found after the fix, counts as such. After the last card the review says how many rows were
  answered and how many weren't. On a phone the main answer, Hide 30 days and Next stay in view above the menu. The
  sections come in the page's own order (1.3.0). A tab with more than 100 rows has **Review the first list one by one**.
- **Sort:** each tab has a row of plain links under its filter: Suggested order, Title A–Z, Newest first, Biggest
  saving (when a row names a size) and Library (when its rows come from more than one). Storage ideas start at the
  biggest saving, each advice band said once; Suggestions list and open the sections that wait on a decision first
  (New release groups, Settings changed in Radarr/Sonarr, Differences from TRaSH and Dictionarry), the rest by size, and
  its summary names the biggest lists. A note row (nothing to do yet) has no tick box; its Hide is under More.
- **Files that look broken · import check** and **Files that won't play · integrity scan** carry
  **Replace file…**: it deletes the one file through the arr (into its Recycle Bin when it has one), then searches
  for the title again; undo is the Recycle Bin, and the search can't be taken back. The import check
  also lists empty files (0 bytes) and files far too small for their run time, even with no media info (1.1.3).
  A row that asks you to play the file (1.3.0) has **Looks fine** beside it (it hides the row until the file changes)
  and a link that finds the title in Plex, Jellyfin or Emby. The count says how many look broken and how many may be fine.
  With
  `integrity_scan.replace_corrupt: true` (off by default) an integrity-scan row uses a single danger confirm instead,
  which checks the scan's finding again right before the delete and is refused on a Read only library and for a file
  in a Usenet folder. Details: [write-gates.md](write-gates.md).
- **Duplicates, disk used twice and files in no app** (Storage ideas): an untracked folder that no title has, under a Radarr or Sonarr root folder,
  gets **Add to** *library*… (the arr's lookup of the folder's name, then the match, quality profile and monitored
  you pick on the confirm page; nothing is searched, and the undo is removing it in the arr without ticking Delete
  files). Each untracked file says **second copy**, **not matched** or **not in any app** (1.1.3). Only a proven second
  copy counts as space to free and can have **Quarantine**.
  What waits in an app's Recycle Bin inside a library folder isn't listed; the others may be your only copy
  ([storage.md](storage.md)). A file stored twice says why it isn't hardlinked: library and download on different file systems or mounts,
  the arr set to copy, a Usenet download, a file rewritten after import, no import in the arr's history, or another
  download imported it. With that torrent client's buttons on, a row whose torrent copy belongs to a torrent that met its seed
  goal gets that torrent's **Remove…** and **Remove with files…**.
- **Played by your media server but in no Radarr or Sonarr** (Storage ideas, 1.1.3, from plex-check and
  media-check): files Plex, Jellyfin or Emby plays that are on the disk and in no Radarr or Sonarr, a row per title: no
  title has the folder, the files aren't matched to their title, or maybe a second copy of one you have. *Media server
  out of step* then lists only paths whose file is gone, or that couldn't be looked at (no **Folders** on Settings →
  General, or the folder can't be read), which its row says. A file Storage already lists isn't repeated here.
  Its advice names the media server's own library and the scan that clears all its rows at once; **Refresh in Plex** rereads
  one item only, so it shows only where that helps. A Plex row links to the item in Plex. Two different films joined
  into one item are both yours: the row says to split them apart and to delete neither. Its page lists 20 rows, as many as one press takes.
- **Had a better copy before** and **Shows still downloading that nobody watches** (Suggestions, 1.3.0) only show; neither sends
  an alert or has a button that changes something. The first lists titles whose file scores lower than one they had since the upgrade
  report began to note it, both scored by today's ladder. Titles you put on Efficient or picked by hand stay out. The second lists
  monitored shows with new files in the last 90 days that nobody has played since the first of them came in, 30 days ago or more,
  with their GB, the last play and the next episode. It says *never played* only when the watch history covers the show's whole time in the library.
- **Storage ideas from watch history** (Storage ideas) and **Often-watched titles to protect** (Suggestions: protecting a
  copy you watch isn't a storage idea): an Efficient row carries **Stage:
  Efficient (prefer smaller)**, a Keep row **Stage: Keep this copy**; in a library without Efficient the row says why
  and links the tick boxes on Settings → Libraries (none on a Read only, 4K or anime library). Keep is suggested
  only when an upgrade could still replace the copy, and never for a title on Efficient (1.1.3). A library with no Keep
  gets one line for all its often-watched titles ("145 often-watched titles could get Keep: turn Keep on for this
  library first", the titles folded under it). That line is a note: Keep frees no space, so it isn't counted on Status,
  the tab or "up to X GB to free"; every tab is always in the tab bar, one with nothing to do says 0 in gray, and a
  note never alerts as new. Each of your `watch_audit.variant_rules` adds one **Stage these N as Keep/Efficient** button
  (the first 50 rows it matched). Nothing changes until you run plan and Apply.
- **Advice that fits the row.** **Audio language** is not raised for a title whose own name is a wanted language
  (*Johnny English* tagged English) and splits in two: *English is in the file, just not first* and *No
  track in English* (Search now). *Just not first* leads with the fix that downloads nothing: set English as each
  user's preferred audio language in the media server you set up (Plex: Settings → Account → Languages, Automatically
  select audio and subtitle tracks; Jellyfin or Emby: the user's Settings → Playback; all three named when none is set
  up), or pick it in the player; MKVToolNix stays in the Advanced fold. For a file with a legacy import label (scored
  so high the upgrade search never replaces it) both kinds also have **Let the upgrade search replace it…** (or
  *these N…*, and *Let the upgrade search replace the ticked…* on the section's bar), and so does a **Files far smaller
  than usual** row of a `LEGACY265` file: its amber confirm lists
  each file with its reason and gives it the label `LEGACYREPLACE`, scored low, so the upgrade search replaces it at its
  normal pace, downloading a new copy. Nothing is deleted then; a file the new copy replaces goes when the arr imports it. Undo this run… on Activity
  log → Undo puts the old labels back on the files not replaced yet. The format behind the label comes with the plan:
  until Changes → Apply has put it in the arr, the confirm says *Apply the plan first* and has no button. (docs/write-gates.md,
  "Give files a low score from To fix".) A *just not first* file with a real release group, in a Managed library, has
  **Let the upgrade search find a copy with English first…** instead (1.1.2; the Dubbed rows' gate and switch, a red
  confirm): it downloads a whole new copy to get English first, and the new copy may have English second too, so the
  free fix above comes first. Rows say
  "movie" or "show" by the library and language names instead of codes ("Russian ×6, Ukrainian, English"). A file
  Audio language and Dubbed both list is a note on the Dubbed row of a movie, with both rows' buttons, counted once
  (only while that Audio language row is shown: hidden or resolved, the Dubbed row counts again); a series keeps its
  Dubbed row counted, with a link to its episodes under Audio language. When the track behind is the title's original
  language and no wanted language is in the file, the row says *The original language is in the file, just not first*. **Files that
  look broken** lists its kinds worst first with their counts (Unreadable, No sound, Smaller video than its label, Low
  bitrate, Shorter than expected), each kind linking to the page it starts on. **Files far smaller than usual** rows name the
  episode and the file. Far smaller means compared with files like it (1.1.3): its own show first, then its group's
  titles of the same kind (animation with animation, live action with live action). Specials, videos under 15 minutes
  and a file with no fair norm aren't listed, and a row nothing would replace says why instead of offering a button.
  The red button is *Replace file…*; its confirm's heading names the episode and says
  the title is gone from your media server until a new copy downloads (and stays missing, on Wanted, if none is
  found), the file's score, and that Interactive Search is the gentler way. **Requests** not released yet fold into one
  line per library (a note, not counted), in a Read only library too. A show with every aired episode on disk is a note too (1.1.3). **Dubbed** rows
  lead with Interactive Search (the first season of a series; the other seasons and Search now are under More);
  **Subtitles** rows get one Interactive Search per season (up to four). Both say *Specials* for season 0. Each says
  which check listed it (the subtitle check), and a row whose file has a real release group gets **Let the upgrade
  search replace the dub…** (Dubbed) or **Let the upgrade search try another copy…** (Subtitles, after Search
  subtitles): a red confirm that gives the file the low score so the upgrade search replaces it, says whether the arr's
  history shows the same release could come back, and (for Subtitles) that the new copy may have no subtitles either. It
  is off until **Subtitle check → Turn the low score for these files on…** on Settings → Rules; a Read only or add-on
  library's row says why it has none. **Mis-scored files** rows name their titles (up to three, else the first two and
  *+N more*); a row with no Rename… (its names already carry the group and codec) says what helps instead.
  **Encodes Radarr/Sonarr holds as Remux** says in plain words that they are safe to leave, with the command in a **Command line**
  fold, *File now:* and *Grabbed as:*. **Replaced with worse, or back and forth** gives short steps with links (*See the
  grabs* among them; on a card the buttons that aren't an answer are under **Other actions**): once above the list,
  and on Review one by one and the title page. Each row has a one-line verdict,
  a *Before* / *Now* pair in two aligned columns (rank, score and the change; *Now* is the file on disk when the last
  audit scored it after the import), the scores at the grab and import in a fold, and one **Explain**, with Interactive
  Search filled. A title grabbed again and again without an import says so, here and on its title page, and says another
  search would likely end the same way (1.1.3). A title whose "worse" copy only beat a legacy import label, or whose
  file now scores at least the copy it replaced, says *Probably fine*, with no filled button, and is filed (not counted
  in "to do"). The title page's *Open on To fix →* lands on the row (its library is in the address, so the library To
  fix remembers doesn't hide it). Review one by one shows each row as the list does (its file, steps, Command line fold
  and folded list). **Differences from TRaSH** leaves out what Ladder → Other guides answers "nothing to
  do" for, and *Review on TRaSH* opens its section. Each TRaSH and Dictionarry row also says what the other guide thinks
  (1.1.3). When one agrees with you, or the two disagree, it is a note with no button. A rank you never moved is called
  Optimizearr's, not yours (1.2.3). A staged group says **Staged**
  and isn't counted. **Media server** rows carry a library (a Plex library that holds one arr library counts as it), the
  file, and a link to the title when it is known. **Library setup**'s anime fold counts series, each with its title page
  and *Open in Sonarr ↗*. A title never shows its year twice.
- **Release group stored wrong** has **Relabel…** (a library that isn't Read only): an amber confirm with a tick box lists every file
  of the row (title, file, stored → new group) from a dry run, at most 200 a confirm, then changes only each file's
  stored release group in the arr. Journaled; **Undo this run…** on Activity log → Undo puts the old groups back.
- **Good to know, not counted** (1.1.3): lists that are true of your library and need nothing from you stand last on
  Suggestions under this label: *At your quality and still monitored*, *Unmonitored but upgradable*, *Held by the
  upgrade search's guards* and *Scored down by a file-only format*. Their buttons work as before, but no number counts
  them: the sidebar badge, the tabs, Status, the weekly report, alerts and a title page's *Needs you*. One held row
  does count: a file scored as blocked, which only you can fix. A list that is cut says "showing the first 50 of 456"
  above its rows, and every number about it is the whole count (1.1.6).
- **Unmonitored but upgradable** and **At your quality and still monitored** (Suggestions, 1.1.1, from the daily
  audit, which only reads). The first lists unmonitored titles (a movie; a season of an unmonitored series, or an
  unmonitored season) whose files score 500 or more under their profile's until score, on a profile with Upgrades
  Allowed on. Each row says the score now and the until score, the release group and how the title was grabbed (by
  hand with Interactive Search, or automatically, from the arr's history), and offers **Monitor…** (for a series that
  is off, **Monitor the series…**, which also turns on its other seasons whose own flag is on; the row names them).
  Left out as settled on purpose: Keep profiles, titles in your Keep or Efficient lists, and titles whose files are
  mostly one compact group (Edge2020, NeoNoir, MeGusta and their ranks) that were picked by hand. The second lists
  monitored titles whose every file scores at least the until score and meets the profile's quality cutoff, so
  neither the arr nor the upgrade search would replace them: a movie, a complete season (every episode has a file;
  never the last season of a running series or a season with an episode still to air), or a whole series once it has
  ended and every season is done. Each offers **Unmonitor…**. Specials are left out of both, and each library lists
  at most 300 rows a list. The section bars have **Monitor the ticked…** (a red confirm, at most 25 a press: each
  title may download a new copy) and **Unmonitor the ticked…** (10 a press).
- **Efficient would refuse its own file** (Problems, 1.1.1, from the daily audit, which only reads): titles in
  Efficient (their profile, your Efficient list, or staged for it on Changes) whose file carries a format the
  Efficient copy scores -10,000 or lower (from data 2026.12.19: AI upscale and extra-language dual audio; read from the
  library's planned scores, not a fixed list). On Efficient such a file scores far under the -1,000 minimum (an
  Edge2020 upscale about -7,800), so while the title is monitored the arr's own RSS replaces it with almost any
  release; the upgrade search's guards don't cover RSS. Each row names the file and the format, its score on
  Efficient and on Standard, and offers the usual **Stage: Keep this copy** (Keep turns upgrades off); the bar has
  **Stage selected: Keep this copy** only. Titles watch history suggests for Efficient are shown too, as a heads-up,
  not counted. Titles in Keep (profile, list or staged) are left out, and each library lists at most 300. The same
  warning is an amber line on the title page (beside its Stage buttons, with **Stage Keep instead**), under a staged
  Efficient row of Changes' Style lists (with **Stage Keep instead**, which replaces the staged Efficient),
  and in the result of **Stage: Efficient**. Staging is never refused, and nothing is staged by itself. The plan
  names such titles it moves into Efficient in a note (EFFICIENT WOULD REFUSE ITS OWN FILE).
- **Held by the upgrade search's guards** (Suggestions, 1.1.1): the targets the last upgrade-search plan held
  (`state/sweep-preview.json`, written by the upgrade search and `sweep --preview`; only read here), at most 300.
  Each row says what holds it and why (hand-picked, scored lower than when it was grabbed, a compact collection, a
  block-scored file, grab history not read), every other guard on it, and the file names a search could replace. A
  file at its profile's until score is done, not held, so it isn't listed. One line at the top says how many are held
  because the scores changed after the grab, with a link to just those. A row held only by guards the owner may
  lift offers **Allow an upgrade…** (an amber confirm that names the files and the guards; its undo,
  **Hold again**, is on the title page and Why not), and the bar **Allow upgrades for the ticked…** (25 a
  press, amber). A block-scored file is never let through from here; when the block is *Not original language* and the
  file's audio has that language, the row says it is a false match and how to set the file's Languages in the arr. A row
  that looks intentional (hand-picked, or a compact collection) also says so and offers one **Stage:** a home that settles it: **Keep this copy** for a
  hand-picked file; for a compact collection a style of your own built from Efficient, else **Efficient**, else Keep.
  The section's bar has **Stage selected:** with Keep, Efficient and each of your styles. Only the pending
  `overlay.json` changes (plan and Apply on Changes); nothing moves by itself.
- **Your config against this version** (Suggestions, 1.1.1): the config review, the same list as
  `doctor --config-review` ([diagnostics.md](diagnostics.md#the-config-review-doctor---config-review)). It sets your
  `instances.json` and `overlay.json` against what this version expects and says what is left over, what doesn't fit
  together and what is worth turning on. Each row has a pill: **problem** (amber: something you chose isn't used, or
  a guard of the upgrade search is off), **worth a look** (blue) or **new option**, then why in plain words, and where
  you change it: the Settings field (the row's **Settings** button goes there), or *in the config file only* with its
  key where Settings has no switch for it. A finding that costs nothing if you leave it (left-over template blocks, never the ones Setup wrote, a
  Read only library's styles) is shown but not counted. The rows are
  worked out from the config as it is now, so a fix shows at once; the parts that need the live apps (each library's
  profiles and the apps its connections name) come from the last **Config check** or `doctor`
  (`state/config-review.json`), and **Check again** runs the Config check. It never changes the config, and it never
  alerts. **Hide** hides a row as on any To fix row, for 30 days or for good.
- **Groups that keep sending fakes** has **Stage: block this group** (a rank move, staged on Changes to apply), and
  **Searched again and again, nothing better came in** leads with **Unmonitor…** (Search now is under More). It leaves out a
  title that is unmonitored, no longer in its app, or skipped by you, and a new quality profile starts its count again
  from the next Search report. When the app doesn't answer, its titles stay listed; a library no
  longer in the config leaves the list (1.1.9).
- Space hogs, Mis-scored files and To fix have CSV and JSON downloads.

## Queue

What queue cleaning found and what it did or would do. It is report only until you set
`service.jobs.queue-clean.apply` to `true`; how to set it up is in [queue-cleaning.md](queue-cleaning.md). Once it
removes downloads, a removed torrent leaves the client with its files while **Removing torrents from the client** is
on (the default; Settings → Rules → Queue cleaning rules → **Keep files in the client…** keeps the files). Cross-seeds, private
trackers' torrents and Usenet data are never deleted. The **Strikes** tab (`/queue/strikes`) lists each download
with strikes so far, newest first: the reason, each strike's time, and when queue cleaning would remove it; the
Queue shows the latest few under **Recent strikes**. A stalled download that moves a little between checks
starts its strikes again (a slow one only once it is fast enough); when that keeps happening the row says so, and **Progress to reset strikes (%)**
(Settings → Rules → Queue cleaning rules) lets small moves not count. A download the last check removed is counted apart ("8 were removed
at 13:53"), not as stalled; its row stays until the next check, and Strikes lists it in a fold of its own.

- **One list (1.3.0).** Every download of Radarr and Sonarr stands there once, in this order, and the row of buttons above it shows one
  group alone, each with its count: **Needs you**, **Stuck**, **Left behind**, **Downloading** and **Just added**. **Now** is what
  the torrent client says ("Stalled: nothing is coming in, 0%, no seeders"). **Next** is one sentence with a time: "Removed about 17:44
  if nothing comes in. Blocklisted and searched again.", with "strike 2 of 3" in amber above it. The time is the first run of queue cleaning that finds all the
  strikes and hours, so it is "about": progress starts the count again. With removals off or paused it says what would happen.
  Titles in a grab loop, tracker errors and the reports stay folded below the list. If the report of the last check is damaged,
  Queue and Strikes say so instead of showing an empty queue. Past 300 queued and 300 running downloads, a line says how many more there are.
- **Checked 12 min ago · Check now**, on Queue and Strikes, reads the queues once and shows what it found. It only looks:
  it removes nothing, searches for nothing and gives no strike.
- **A season's downloads are one row** when three or more of one season are in the same state. The row says how many,
  why, what happens next and where the torrents stay; the fold under it has each download with its own buttons.
  The row has no **Remove…** of its own: press it on the download you mean. The counts still count downloads.
- **Remove the N flagged downloads…** (with a `queue_clean` block and a page password): checks the queue again and
  lists each download it would remove on a danger confirm (at most 25, with a tick box); each is checked once more
  right before it goes, and the banner says how many went or were skipped.
- **Per download:** **Grab now** for one a delay profile holds; **Import…** for a needs-you download (`import-as`,
  its dry run on the confirm page with any file it replaces, copy mode; not on Read only libraries, and on a Usenet download only when its
  download client in the arr has Remove Completed off); **Force import…** for a download the arr blocked only
  as a sample or as matched by id (the confirm lists each file and the title it matched, then the arr imports it in
  copy mode, so the download stays; a file it replaces is named first, and a "sample" never replaces one;
  refused on Read only libraries, and for a Usenet download unless its download
  client in the arr has Remove Completed off; no undo here: delete the file in the arr); **Import this edition…** for an
  album whose tracks are those of one other edition than Lidarr expects (1.3.0; the confirm lists each track, no undo
  here); **Remove…**, and for a
  torrent **Remove and blocklist…** (a red confirm with a tick box: the torrent's files are deleted from the client)
  and **Remove from the queue, keep the torrent…** (an amber confirm: Radarr/Sonarr forgets the download, the
  torrent and its files stay in the client and keep seeding, nothing is blocklisted; no undo, and Radarr/Sonarr may
  grab it again). Every queued release has an Explain link. A needs-you row without Import…
  says so in one line in its Now cell ("Import it in Radarr: Activity → Queue → Manual Import."), each with its own app's
  name, Lidarr's too (1.3.0);
  for a Usenet one whose Import… was withheld the reason (Remove Completed not known off) and where to import it are
  in the Needs you group's lead line, the row has **Open in Radarr ↗** instead of that line (when the arr's address is
  known), and it offers no import-as command either. A Needs you row's Now says the arr's reason in plain words
  first ("Radarr thinks this is a sample clip, but at 5.4 GB it is probably the whole movie"), the arr's own words
  under it, and its Remove… confirms say the download is probably fine and what keeps it. A download still unpacking
  or held by a delay profile gets a plain (not red) **Remove…**; an unpacking one's confirm says the arr
  won't import it by itself after removal, and its undo waits for the unpacking to finish.
- **Empty queue:** one card, "Nothing is downloading. Checked … ago; problems show here.", with no filters. When
  the report still lists grab loops, the card ends with a link to them ("1 grab loop is listed below.").
  While torrents are stalled and the last Apps check found a low upload cap in qBittorrent, a note above them says the cap
  (1.1.3). **It's on purpose** hides it for that cap; Apps → Download clients shows it again. Nothing changes in
  qBittorrent.
- **Filters:** they narrow every list on the page, the healthy downloads too. A list a filter can't narrow is hidden
  while that filter is on. The Category menu also has **Waiting on a delay profile**. qBittorrent's states are said in words
  ("stalled: nothing is coming in, 3 seeds", not `stalledDL`; "no seeders" only when there are none).
- **Left behind in the download client:** torrents in no app queue. First the ones that finished after Optimizearr took them off the queue
  and were never imported, with their folder (To fix has one row for them), then the fakes, then the unfinished ones it
  took off, each with when and why it stayed. The rest were lost some other way. Nothing here is removed.
- **Private trackers:** while a torrent client is set up and no private tracker is listed (and Setup's **Private
  trackers?** step isn't answered), a banner asks about them: list them on Settings → Rules → Queue cleaning rules
  (the indexer names your queues and Prowlarr report are suggested; ones Prowlarr marks public are left out and
  named, since they have no ratio to keep), so their torrents stay seeding. When every tracker seen is public, the
  card says there is nothing to list and the Queue page stops asking; when the private ones are all listed already
  and the rest are public, it says every private tracker seen is already listed.
- **Waiting to unpack:** downloads still being unpacked (rar or multi-part archives, Unpackerr or SABnzbd
  post-processing) get no failed-import strikes for `queue_clean.unpack_wait_hours` (24).
- **Blocklist:** **Unblock…** takes out one blocklist entry, with **Unblock and search** on its confirm page (from
  `blocklist-report`).
- **Weekly reports** (one closed fold since 1.3.0): **Blocklist, by reason** and **Removals you might
  regret** (the weekly `blocklist-report` and `removal-regret` jobs, on in a new config and off in an older one until you
  turn them on; they only read): each library's blocklist counted by why it was blocked (queue
  cleaning's own reason, or the arr's message) in one table, folded, entries from an indexer the library no longer
  has in their own column (what that means said once above it), and good releases
  blocked only for being stalled or slow; then each queue-cleaning removal against what the title imported later, listing the
  ones that scored higher (with the reason they were removed and a link to Queue cleaning rules) and the typical
  hours from grab to removal per indexer. Since 1.2.7 a line for each reason says how many were removed, after how many of them
  the title got a copy later (and a worse one) or nothing new in 14 days (no loss when it already had a
  file), and how many are too new to say. A removal whose title has no later copy yet is counted apart, never as an
  all-clear. Before a first run each says so with **Run now** or **Turn on and run
  now…**; with no removals by then, "Queue cleaning had removed nothing as of Dec 20 21:05, so there was nothing to
  compare".
- *Downloading normally*, *Not downloading now* and *Just added* say what the client does, how far it is and the time left.
  Each has the same **Remove…** as the other rows, for a release
  picked by mistake: the same confirm, tick box and check for shared files. The title's page lists it too, with how far it
  is and the time left. A Usenet download goes on in its client, and the confirm says so. A row from a check
  made before 1.2.8 has no button until Queue is checked again. After Remove, Import or Grab now the row says so at once.

## Changes to apply

Every change staged from any page waits here: a rank move, a score override, a decision, a Keep this copy or
Efficient entry, a profile setting, a library made Managed, an import from another tool. Each staged row has **Unstage**
(a move on the Ladder that shifts several ranks is one row, and Unstage takes all of it back; a later move of one of
those ranks, or a score of your own for one, joins that row). A change to what the config has already is not staged.
**Use all N recommendations** stages all of them, or none when one is refused.
After an Unstage, what is still staged is planned again by itself (only reads), and Apply
waits for that plan. **Discard staged changes…** (a danger confirm that lists everything it throws away) drops them
all. While Apply runs, what it is applying can't be unstaged or discarded; when it is done that leaves the list, and a
change staged meanwhile stays. While changes are staged,
Settings' Save buttons are off, with links to review or discard them.

1. Press **Run plan** (it only reads). The page then leads with **one answer**, a single sentence for where things
   stand: **Everything is applied: Radarr and Sonarr match your settings.**, **Apply will make 12 changes in 2 libraries:
   review them, then press Apply.**, **Plan is out of date: …**, **No plan yet: …**, **The last plan failed: …** or **Apply is
   running**. When your staged changes are in the plan it says so: "This plan includes your 2 staged changes." Under
   it at most one line, for the optional choices (**6 optional choices about formats you didn't build ↓**), then a
   summary strip: what the upgrade search may save over time and **Apply…**, the same form, confirm page and checks
   as the Apply further down (with a ⚠ line, format deletes or held moves it says **Read first, then Apply ↓**
   instead, and the green Apply… is the one in the box below; with an out-of-date plan, **Run plan again ↓**; with
   Apply off, nothing). When the strip has the green Apply…, the box below says in words what Apply does instead of
   showing a second button.
   The Apply confirm and its result say **Renamed** (formats your `adopt` list names, or Optimizearr's own under a new name) apart from **Updated**,
   each on its own line under the library's counts with the format names as chips. The confirm lists the libraries
   with **Nothing to change** and the **Read only, never written** ones the same way, as chips under a line each; a
   failed last Apply reads first, in red, as three lines: what failed, what is still written, what to do.

   **Held back until you fix it** comes next when the plan holds something back: which library, what (moves out of
   Keep or Efficient) and why (a title on the lists that the library no longer has, named), then what to do (correct
   the style lists, then run plan again). A title with a TMDB or TVDB id that its library doesn't have any
   more was probably deleted: **Take these N off the lists** (1.2.8) stages that, and the lists change at Apply. The
   button isn't there when the library has far fewer titles with a file than the last audit saw. After you rebuilt Radarr or
   Sonarr, wait until all titles are back. An entry without an id
   may be a renamed title, so it stays and still holds the moves back. Where the lists are kept (`overlay.json`) and the `overlay-pin`
   command are in a fold under it. Each library's fold in step 2 names what its plan held back beside its counts
   ("no changes · held back: moves out of Keep or Efficient"), and inside it each of the plan's `note:` lines is a
   sentence.

   **What Apply changes** is a table with a row per library that changes (formats, profiles, other settings, what
   the upgrade search may upgrade and the space it may save, from the estimate; which profiles get Upgrades
   Allowed); one line under it names the managed libraries where nothing changes. With more than 3 libraries the
   table is folded under **What Apply changes, library by library (N)** (open when it holds a ⚠ note). When nothing
   changes anywhere there is no table. A Managed library whose name suggests concerts, music or sports gets a ⚠ note under its row
   until its first full Apply, and the estimate's warnings are ⚠ lines. The space counts both ways: x264 files that get
   smaller and files that move to a better, often larger, release. It is what the upgrade search does, not Apply.
   Before a library's first full Apply (1.2.3) its new formats are one closed line in the plan, *Adds 69 formats*, under
   the rows that change what is there. Settings, sizes, renamed and deleted formats never fold; only long score lists do. The three score
   settings have their names from the glossary with the app's own beside them, and the confirm says *sets up*.
   A library whose config names a quality profile that the app doesn't have waits alone (1.2.8): the plan says which
   profile, what it is called now if that is known, and where to choose it. The other libraries still plan and apply.
   Under the steps, **Whose formats** (closed; 1.1.10) says per library how many formats are Optimizearr's and how many
   are yours. It names each of yours that does the same job as one of Optimizearr's, its score now, and that the plan
   sets it to 0, with **Keep it scored as it is** (`keep_formats`: both score then). It says to turn off another tool's
   scores in those profiles. When a library leaves Managed it lists the scores that go to 0, the ones of yours that
   come back, and what stays. A library the plan stopped for, because nothing shows whose a format is, has its own box
   above the answer, with the plan's own words and **These are Optimizearr's** (`claim_formats`, staged like any
   change). **Formats of yours this tool takes over** shows only for formats your `adopt` list names or that *Delete
   formats this tool didn't build* deletes. Then one box: how many things above are marked ⚠ (when any are), the one **Apply…** button, and
   what Apply does and doesn't do.

   **Optional: formats you didn't build** is last, calm (no ⚠): formats from TRaSH, Recyclarr or by hand that still
   carry a score in a profile this tool scores, so both could count on a release. It says once that leaving them is
   safe: the plan keeps them as they are. Each row has the format's name, one sentence of what it does, its library
   and its score, then two buttons in the same order on every row, the recommended one filled:
   **Keep it scored as it is** (`keep_formats`)
   or **Stop scoring it** (`zero_formats`: 0 in the profiles it scores, a planned change). A format whose every score
   is negative, one tied to some titles, or one that scores something the rank formats don't (a remux, a resolution)
   is best kept; one that ranks release groups or codecs on its own counts twice with the rank formats, so stopping
   it is recommended. A row's **Details** fold holds what it matches (its conditions from the arr: "release group
   PMTP", "title matches Islanders (required)", "codec x265"), every profile's score and why we recommend it; a
   plan from before 1.0.4 has no conditions in it, so its rows say they were judged from the name only. **What the
   choices do** is folded above the table: Keep it scored as it is, Stop scoring it, Decide later, and a decided
   row's Change… (with Unstage while the choice is only staged). **X of N decided** with one **Use all N recommendations** stages the
   recommended choice for every undecided format, in every library; the page works them out again from the last
   plan, never from the form. A press stays in place: the browser comes back to that row with its result, and the
   row shows **Staged: …** with **Change…**. The summary stays while the only changes since the plan are these
   choices, marked out of date; when all are decided it says **All N decided. Run plan again to see what they
   change**, so the plan runs once, not after every choice. When only something else changed since the plan, the
   decided formats stay one line (*all decided, kept as they are*). Each choice is a staged change: Run plan again shows it,
   Apply saves it. Step 2 only links up here while some are undecided.

   A note at the top says when a staged change was left out because it was only half saved (a full disk, or a stop in
   between). It goes away when you stage or apply something, or after a week (1.3.1).

   **The steps** below fold to one line when they are finished or empty: **Staged changes · Nothing staged · Add a
   change**, **✓ Plan · run 5 min ago, nothing to change**, **✓ Apply · applied yesterday and checked · Undo on Undo
   an apply**. A step that needs you stays open: staged changes, an out-of-date or failed plan, changes to apply, a
   failed Apply. Inside step 2 each library's plan and the **Estimate** (ranks best first, sizes as "about 5.9 TB
   smaller") are folded, as are what the plan printed and the Read only libraries it leaves out. When the plan
   changes nothing, the Estimate is titled *what the upgrade search is looking for with today's scores*: its numbers come
   from the scores already live.
2. When the plan passes and the page has a login, **Apply…** applies that plan, puts the staged files in place and
   runs the config check, after a confirm page. While it runs, the top box and step 3 show **Applying the plan…**
   with a small spinner (still when the system asks for less motion), its steps (backups → write → check what was written →
   config check) and when it started, and step 2's Run plan waits for it (the page refuses a plan meanwhile). Wait
   for **Applied and checked** on Changes, or **Config check: passed** on Status. The first Apply of a library has two
   parts: part 1 only adds the 0-point *File on disk* format, then the plan for part 2 runs by itself (a plan only
   reads) and waits for your second **Apply…**, which sets the formats and scores. In between, Status, Changes and
   Tasks say **Part 1 of 2 done**, the upgrade search stays locked, and a real failure still shows in red. When every
   change was made but the config check after it couldn't reach a library, Status, To fix and the notification say
   *Applied; the config check couldn't reach …* in amber, with **Check config again**. If the writes landed but a check
   after them found something, the result says **applied, check found something** with each thing found on its own
   line and a Run plan again button under them, instead of a red failed; the restore command stays in what Apply
   printed. A failed Apply says what to read next and the Undo an apply line apart, and a config rolled back after an
   Apply is an amber note of two lines (what changed, then run plan). Step 2's **Last plan** is the same kind of card:
   when and how it went with its pill, then each count on a line ("7 changes planned in 2 libraries.", "1 format
   delete."). **What Apply printed** holds only
   the last Apply (its config check's lines are in the Config check log); an earlier run in the same log is a closed fold of its own after it, **An
   earlier Apply (failed)**, so its restore line never reads as this run's. **Applied and checked** names Setup's next
   step on its button and says which settings file it updated; who pressed Apply and from where stay in the logs.
   Step 3 is ✓ while the last Apply passed its check and the newest plan finds nothing to apply. A stale plan's
   refusal is one sentence with a **Run plan again** button in its box. The same steps are also printed
   as one command for the server's terminal.

   A plan made by another version of Optimizearr, or with other rank data, is **out of date** on the page (with
   both versions when known), and Apply waits for a new plan. When that plan was already applied, the page adds that
   the new plan often finds nothing to change (it can't know before the plan runs); `apply` names which part differs (tool, rank data,
   config or overlay).

Apply is the page's only config write to the arrs (the other buttons are the single-title commands and fixes in
[write-gates.md](write-gates.md), each behind its own confirm). It applies only the plan shown, refuses while the
upgrade search runs, and a plan that deletes formats still carrying a score must be applied from the terminal (the
page never passes `--confirm-deletes`). A plan with a `FILES DEMOTED` list (files on disk the new scores or a raised until score would turn
into upgrade targets, or a check that couldn't run) shows the list on Changes, and Apply's confirm turns red with a
tick box. The list says which files the upgrade search leaves (picked by hand, or scoring lower than when grabbed, by its
last plan and the stored grab history; or **held after Apply (the score moved since the grab)**, for a file that will
end up more than 500 points under its score at the grab), and how many it can't tell of; RSS has no such guard, so they still count and still need the tick.
Only with it ticked does the page pass `--confirm-demotions`. `apply` itself still refuses a stale plan, a library that changed since the
plan, a plan edited by hand and Read only libraries. Setup's x264 step opens Changes to apply with one card for
`require_x264_text` ("From Setup: turn on Require x264 in the name", one **Stage it** that lands on step 2), the other
forms folded under "Other changes you can stage". Apply's confirm page leads with what you staged, names the formats
each library updates (libraries with the same changes share one line), and says in one muted line that the formats
this tool didn't build are left as they are. When the last plan has nothing left to apply but no config check has
passed, step 3 (and Setup) offer the config check's Run now instead. Read only libraries are never in a plan: step 2
names them and says why ("4 libraries are set to Read only and left out (…): Optimizearr never changes their formats,
profiles or scores"), with how to change that (change the type from Read only on Settings → Libraries), and What
Apply changes links there from under its table.

**What a rank move writes.** Moving a release group to another rank (staged on the Ladder only, since 1.1.2: its
**Move a release group**, Suggested ranks or Ranks in use, all on its Groups tab; What if, Other guides and
**Stage: block this group** on To fix link there with the move filled in) saves only the move, in `/config/rank-moves.json`, laid on top of the tiers
that come with the image whenever they load: the rank, regex and score fixes in later releases still reach every
group you didn't move, and your move wins for the groups you did. **Ranks in use** (Ladder → Groups) lists each
move with the image's rank for that group, says when that rank changed since your move, and has **Stage: this
version's rank** to take a move out through Changes to apply. Each Apply that changes `rank-moves.json` keeps the
old copy: Settings → General → Config backups → Rank moves copies → **Roll back…** puts one back (then plan and
Apply). An old full copy, `/config/tiers.json` (what a rank
move saved before), is still read until you convert it: the Ladder shows **Your rank moves are in an old full
copy** with **Stage the conversion** (Changes to apply links there), which stages each of its moves as a line you can remove and lists what no single
move makes; on Apply the copy is kept in `state/config-backups/` and no longer read. A score override
(`score_overrides`) or a Keep this copy / Efficient entry lives in your own config the same way. Which way to change
scores is your call; [tiers.md](tiers.md#changing-the-ranks-on-your-server) compares them. The Score override form
names each legacy label in words (`Legacy import x264 (LEGACY264)`) and points to **Ladder → Your ranks and formats → Legacy labels**, where a
label is placed against the ranks and its score worked out for you. Each format in its list shows the score the
library has now and where it comes from when that isn't the default (`x265 MeGusta · 3,700 now (placed with x265
QxR) · default 650`; "varies by library" when your libraries differ, listed under the form).

**All undos** (`/undo`, 1.1.2; the second tab) lists every undo the app offers, newest first: each
Apply's and Restore's **Undo this Apply…** / **Undo this Restore…** (Restore… of the backup it took first; with two
libraries or more, one button that opens a page to pick the library, then that library's dry run and confirm), each
run's **Undo this run…** (or its command, or "No undo" and why), an upgrade search run's **Undo this search run…**
while a download it started is still in the queue (its searches themselves can't be taken back; with nothing of it
left downloading, as the last queue check saw it, the row says so),
the Apps fix buttons' **Undo…**, To fix's **Undo…** and **Move back…**, and each config backup's **Roll back…**. A
Type filter shows one kind at a time. Each button is the one on the undo's own page, with its own confirm;
Cancel comes back to this list. The
Apply's card on Changes has **Undo this Apply…** too.

**Undo this search run…** first runs a dry run that sends nothing: it matches the run's searches to Radarr/Sonarr's
grab history and the live queue, then shows a red confirm listing each download it would take out of the queue
(title, release, library, download client, what happens to its files), at most 25. Below the list it says what it
leaves alone and why: finished, failed or ignored (Remove… on Queue takes it out), already imported (not touched), no longer in the
queue, a Read only library, a download it can't tie to the run with certainty (grabbed from RSS or by hand, too long
after the search, or after another search of the same title), a library it couldn't read, and a torrent whose download
client can't be read or doesn't say how far it is. Nothing is pre-ticked but the one tick box. A torrent leaves the
download client with its files unless another torrent shares them; a Usenet download only
leaves the queue. Nothing is blocklisted and no new search starts. Undo: none; Radarr/Sonarr searches for those titles
again only when asked.

**Undo an apply** (`/backups`, the third tab) holds Optimizearr's pre-apply, pre-restore and manual backups. Each
backup is one group, headed by what it was taken before ("Before the Apply 50 min ago: 5 changes in 2 libraries", the
counts read from the apply log or journal kept beside it), with one line per library: **Compare with the next
backup** and **Restore…**. The newest backup of a library has no Compare: nothing newer was saved, so its line says
to press Restore… to see what the Apply after it changed (or what would change now, for other backups): its first
page only shows a dry run and changes nothing. A library that had 0 changes in the plan isn't counted, and a run that
changed nothing says "no changes". The five newest backups are open; older ones fold under "N older backups" (the
Applied card's Undo link opens the fold when its backup is in it). Compare's menus name each backup to the second,
with its count ("2026-12-14 19:51:00 · before an Apply · 5 changes"). A link points to Settings → General → Config
backups, where Optimizearr's own settings are kept.

- **Compare** (a backup with the next newer one, the newest one, or any other) is between two backups, never against
  the library now, and never a backup with itself (the page says so instead). The library menu lists only libraries
  both backups hold and names the ones left out. The result is a table per area in plain words: custom formats
  added, removed, changed and renamed (a rename in capital letters only is one change), each changed profile's
  settings (always shown) and scores (40 rows in all, the rest under "Show N more"), size limits, naming, media management,
  delay and release profiles (when both backups hold them) and title moves. The terminal command is folded
  under Command line, and Restore… shows only when something differs.

- **Restore…** (one backup, one library; logged in; never a Read only library, a backup of another app, or while the
  upgrade search runs) shows the restore's dry run, open, on a red confirm page with a tick box (each value that goes back,
  now → backup), then queues it. The
  dry run counts the titles that go back to the profile they had then ("12 titles go back to the profile they had
  then"), and the confirm and its tick sentence say it. The confirm also says the config isn't restored (it links
  Config backups; "this Apply's changes" only for a pre-apply backup) and that the upgrade search stays held until
  the config check passes again. Optimizearr takes a pre-restore backup first, and the page then links **Restore…**
  for that backup as the undo. The **Applied and checked** card on Changes names the backup its Apply took, linked to
  its group here.
- **Take a backup now** runs the `backup` job (GETs only; it writes a folder under the state folder; off until you
  turn it on, which the button offers). It needs a login. While Changes to apply holds staged changes the button is grayed (turning the job on is
  a settings save): one line names the weekly Format and profile backup job and Settings → Schedule, and the reason
  sits beside the grayed button once for the whole page.
- Radarr's and Sonarr's own backups are listed too, checked by the weekly `backup-check` job (off until you turn it on), which
  opens each arr's newest backup and checks its database. A folder whose name marks it as archived (`_archive-…`) is
  named under the table, not checked.

## Library

- **Wanted** opens on All libraries (or on the one library there is); the sidebar link goes back to the last library
  opened. One line says when the lists were read, in one library or all of them ("Read 4 min ago."); **Check again**
  in the toolbar reads them again. The lead answers for the list shown (Calendar: the releases coming; Collection
  gaps: the collections with gaps), and on All libraries each library's tab carries its count for that list.
  Each library has Missing, Cutoff unmet, Calendar (grouped by day, today highlighted; its time zone said once
  above the table, and "None of these is out yet" once when nothing is; one already on disk reads **have it**, a link
  to its title, with no Search now) and, for Radarr,
  Collection gaps, each paged on its own, with Search now and Interactive Search. Missing and Cutoff unmet sort
  newest first, oldest first or by title, in the order of the date each row shows; a show's episodes sit under one
  heading row (with Search season when they are one season), and a long list folds by title (**Show N more
  titles**), never between a show and its episodes. On Missing, titles that aren't out yet (Radarr says not
  available, or the date is still to come) are folded last under **Not out yet (N)**, soonest first, with no Search
  now; a page with nothing out yet, while more pages follow, points to the next pages and **Oldest first** (the arr
  pages its list by date). Collection gaps lists the first 100 collections (the heading says of how many), each list ending **… and N
  more** when it is cut, and links Radarr's own Collections page when the Apps check knows its address. **All
  libraries** merges the first page of each. It is read from the arr when you open it, kept 5 minutes, and changes
  nothing. Wanted lists only the libraries in the config; a note says how many more Radarr and Sonarr the Apps check
  found.
- **Upgrades:** the upgrade report. The lead says how many upgrades the window had and what the replacements saved
  (or grew), and counts the files and titles under **Replaced with worse, or back and forth** (To fix's name for them) by kind:
  *going back and forth* or *replaced with a lower-scoring copy*. The lower-scoring ones are split into *still worse or
  looping*, *with no file any more* and *better now or no real drop* (1.1.3). A line under the heading leads with To fix's number
  ("116 to do · 44 filed as fine · 160 in the report"). Three or more flagged episodes of one season share one row,
  with *Before* → *Now* as one number or a range and one **Search season** button (Sonarr may answer it with a whole
  season pack). Where one of those episodes is going back and forth, the button is **Interactive Search** instead,
  which grabs nothing by itself. The fold under it has each episode's own row and buttons; the counts still count
  episodes. The first 8 rows are:
  - the title, its library and a plain one-line verdict;
  - *Before* → *Now*: rank and score, and the score change as a green + or red − number. *Now* is the file on disk
    when the last audit scored it after the import, otherwise the copy at import;
  - one button, the same as To fix's row (filled when it is the recommended one; for a title grabbed again and again
      without an import it is Interactive Search, with no plain Search), and **Explain**, which puts the
    releases side by side;
  - **Probably fine** instead when the file it replaced scored only from a legacy label, or when the file on disk now
    scores at least the copy it replaced: nothing is needed, no button is filled, and To fix files the row (it is not
    counted in "to do"). The newest score counts: when the upgrade search's last plan is newer than that audit and has
    the same file lower, the row uses that score and says so, and it counts again if that is under the copy it replaced.

  **All N on To fix →** opens the whole list, with each title's chain of imports, Stage and Hide. Why each kind
  matters is in a **Why does this happen?** fold. **Imports** lists one row per import the report keeps (each library's
  newest 50; every import is in the arr's Activity → History): the first 10 show, the rest of the first 25 fold, and
  **Show all** lists them all. It has Any time / Last 24 h / Last 7 days and Every
  import / Replaced with worse / File grew / Lost lossless sound filters, sortable columns and a CSV/JSON download in plain values (*upgrade*,
  *downgrade*, *same score*, *unknown*, *first copy*; local times; a *looping* yes/no column). **Per library** folds
  hold each library's numbers (what the words mean is said once, above the folds): space saved by replacements on one
  line ("27.4 GB (7 days) · 118.6 GB (30 days)") with the real upgrades apart from the rest (a file that grew is
  shown, not netted away); the upgrade searches of the report's days and the 3 before (the tile says its window), the
  upgrades imported within a few days (`sweep.yield_days`, 3) of one, the space those imports saved, beside the kind
  of search that earned them and a suggestion (how many searches each kind gets a day is set in the config file,
  `sweep.lanes`); what each search itself brought (1.1.9: a better copy, no better, never came in, nothing grabbed), with
  a rate only from 50 searches with a known result, which then takes the place of the table of imports after a search;
  and the rank moves (old → new). The summary table's library names open that library's fold. With a
  text search the page shows only what matched ("Showing imports matching …"), never the totals; with a When or Kind
  filter on too, it says how many of those the list below shows. With a library picked, Imports still says how many of
  that library's imports are kept; a library the report doesn't hold says "No upgrade report for it yet". On a phone
  the summary table is left out (the lead has the totals). **Upgrade search** counts *better copies grabbed* (sent to
  the download client) only where a search grabs them itself, and says nothing about grabs where the arr grabs later
  on its own. Upgrades counts imports, so the two numbers differ.
- **Upgrade search** (`/search`, Upgrades' second tab) is the upgrade search's one page; how to turn it on is in
  [upgrade-search.md](upgrade-search.md).
  - Its state, progress and last searches, with **Stop upgrade search**: it ends after the current batch and stays
    stopped until the next nightly config check passes (a container restart included; a Run now config check doesn't
    restart it). Nothing it already grabbed is undone. One state word for the pill, the answer line at the top, Tasks'
    row and Status' tile ([the list](upgrade-search.md#what-the-page-says)); the normal waits (between runs, quiet
    hours, limit reached, making room, plan first) are gray, and a safety check is named only when one holds the search. Held, an error,
    paused, off, stopping, stopped by you or a check that isn't set up show no hit rate and no time estimate; held says
    what to do by cause (a score that differs: **Open Changes**; a library that didn't answer: **Open Apps**; a key
    not saved: **Settings → Keys**; a check that stopped on an error: its log), the check's own line folded under
    **The exact line**. Last searches say
    [how each ended](upgrade-search.md#what-a-search-brought). The answer line also says how long until each title was searched for once, for each kind by its
    own daily limit (1.2.10); when a total limit fills the day, one time for all. It is an estimate, and a search isn't a
    find. The bar and those times count only titles it can search; the ones it leaves out are said under it (already at their profile's score, held by its
    guards with a link to To fix, or skipped for now).
  - The **safety checks** (queue, cache, mover, parity, disk), each saying when it makes the search wait. A cache,
    mover or parity check with nothing set says **not set up** (amber) with **Fix it →**, never "says wait"; one set
    but unreadable (a missing mount) says **can't be read**, waits "always, until it can be read or is turned off",
    the exact reading on hover; with
    every check in use OK the section is one line ("Queue OK (9 of 25) · 3 need Unraid", the checks that can't run here
    in gray), also while the search only waits (1.3.0), and the cache tip shows
    only when the cache check is in use.
  - **Caps:** searches in the last hour and the last 24 hours against their limits, with where each is set (the daily
    total on Settings → Schedule, the hourly cap and each kind's daily limit in the config file; the key on hover),
    and the related settings as they are now (Sonarr's season searches for titles below the cutoff, the retry window after release
    with today's retries, tags left out per kind, and how many series are skipped whole).
  - **Prowlarr budget:** each indexer's queries in the last 24 h from all apps (an hourly limit: the last hour), its
    query and grab limits with the share used ("no limit" when it has none), and failed queries ("-" when nothing was
    queried). The lead says the search waits at 80% of a limit (`sweep.budget_stop_share`); an indexer with no limit,
    or one the searched libraries don't use, says it never holds the search.
  - **Why hasn't this title upgraded?** (the Why not form, `/search#why-not`; JSON at `/api/why-not`): type a movie
    or series (optionally `Title (2011)` and a season) and see why the upgrade search hasn't upgraded or fetched it:
    one card per match with its files, notes, each target's lane and what holds it, its searches, the releases the arr
    rejected, its place in the last plan, and the answer in plain words (no config keys: they are on hover). It runs `arrtool.py why-not --json` as a subprocess
    (the keys stay out of the page's process), one lookup at a time; more than 10 matches shows the tool's STOP line.
    Looking a title up only reads; the buttons on a result act (Search now and Rescan files at once, Unmonitor…
    after a confirm, and the Stage buttons wait on Changes to apply). The guide: [why-not.md](why-not.md).
  - **What it searches today**: per kind, how many titles wait of all it found (the last plan,
    `state/sweep-preview.json`), its searches in the last 24 h (the search history, the same count as Now and Caps) and
    its daily limit, with the next 10 titles folded under **Next in line** (1.1.3). A title whose one search costs more
    than a whole limit is listed above it under **Not searched: over your limit**, with the reason.
  - **Titles the search gave up on** (its lead always shown; with **Stage: Keep this copy** / **Skip 90
    days**), the titles skipped
    in upgrade search (with **Stop skipping**), and the last 30 days per library.
- **Not in your language** (`/language`, a tab of Mis-scored files): titles with no audio in the one language you chose for
  their library (Settings → Libraries → **Your language**; none at first, and then nothing is counted). The daily Broken file check
  counts each library's files: have it, lack it, or unknown (no media info yet, or a track that names no language).
  Below are the titles that lack it, newest first, a series by season, with a filter and **Hide**. It is a list only:
  nothing on To fix, no alert and no search button, because a search won't fetch a language by itself. A library that
  didn't answer keeps its last numbers and says so.
- **Mis-scored files** (`/mismatches`): files from the last audit that score wrong, grouped by cause and folded by
  library, with what each scores as now and should (the rank's name, or *no rank format matched (score N from other
  formats)*), **Rename…** per title and **Rename selected…** (up to 10 titles, one confirm with each title's old →
  new names from its arr; not on a Read only library unless it has `"rename": true`). The lead counts *N files in M
  groups* (a group is one library and one cause), the same number Status and To fix show, then says what each cause
  present means and lists the libraries the audit doesn't check (Read only, or not in the last audit). With a
  library picked (or remembered) it says *Showing N of the TOTAL mis-scored files (library only)* · **show all** on
  one line; a Read only
  library says it is not checked. A name that already carries the codec and the group gets no **Rename…** (renaming
  wouldn't change its score); under *x265 file matches no rank* the page counts the names that lack the codec (the
  cause only says the group is there) and says Rename… adds it to those; each of its rows has **Explain** (how the
  name scores: a group ranked only for another source or resolution matches no rank). Before a library's first full
  Apply it says those files wait for it (1.2.3), and Status and To fix leave them out of their count. *No stored release name* says the next step
  in plain words (Rename… where the name lacks the codec or group; otherwise replace the file from its title page, a
  row's **Open the title**, or leave it: it still plays fine), the scene-name repair in the Command line fold. Every
  cause's table in a library has the same column widths, with the tick-box column in every table of a library when
  any row in it has a tick box, and the library's Rename selected… bar right under the rows that have them (a library
  with only one title to rename has neither: its row's Rename… does it); a rank
  shows its short name, its groups on hover. **Rename selected…** shows grayed with *tick titles to rename* until a
  title is ticked; **Select all (N)** (ten or fewer titles) or **Select the first 10** ticks as many titles as one
  press takes. When the audit is from before the last Apply, **Check again** is the first button, and the banner
  above the list is the one place that says so. Rename… and Rename selected… warn on their confirm page when the library's naming format
  isn't set yet (Naming fix, step 2) and when a new name drops the release group or the codec (a hyphenated quality,
  audio or year word such as WEB-DL, Blu-ray or DTS-HD is not taken for a group). Both pages are amber and say what
  can go wrong; Rename selected… and more than 20 files have a tick box (1.3.0). Files that look
  broken (import-check) are on To fix.
- **Naming fix** (Mis-scored files → Naming fix, `/naming`; logged in): **Preview the renames** (only reads; step 1
  lists the libraries it covers and the ones it leaves out, with why), **Set the format…** (a confirm page with each
  library's change as example names, the tokens folded; folder formats apart, new titles only; its undo is the old
  naming settings: the file-name formats, the folder format a preset changed, and whether Rename Episodes/Movies was
  off, shown there and under step 2 once set), **Rename this one…** (one title from the plan, from a library whose
  format is set), then open it in your media server (a search link when its address is under Settings →
  Integrations: the link uses that address, the one Optimizearr reaches the server on, so if it doesn't open from
  your browser, search for the title the page names yourself) and tick **I checked the pilot**. Only then
  **Rename the next batch…** (10, 25 or 50 titles, a red confirm with a tick box), in the libraries whose pilot you
  checked under the current format. Each step runs as a queued arrtool command, one at a time and never during the
  upgrade search; while one waits or runs, the buttons are grayed and the box shows only that step. Step 2 stays done
  after later steps (arrtool keeps it in `state/rename-format.json`), until a preview made after it still finds the format different (you set the old one
  back): then Set the format… is offered again.
- **Storage** (`/storage`, only reads): **Space hogs** lists every library file from the weekly `storage-audit`:
  largest files, most GB per hour of run time, or files not in x265 yet, by library and sortable, with **Stage:
  Efficient (prefer smaller)** where that library takes it, and with 25 rows a page a tick box on those rows and **Stage
  selected: Efficient** under them (1.3.0: at most 50 a press, staged on Changes, nothing else; rows replaced since the audit are marked; Read only
  libraries are hidden unless asked, and the count line says so: "Showing 641 of 651 files (961 GB of 1.37 TB)";
  an episode file names its episode; 25/50/100/all rows a page), under one bar per library (x265, x264, other), whose
  numbers open those files. **Free up space** adds up what could come back, surest first, for the space you type, and
  links each way to its page ([how](storage.md#the-storage-page)). **Copies side by side** puts a title kept in more
  than one library in columns with **Delete this copy…** for a movie (a series pair links to the title and to Sonarr,
  where a series is deleted); the copy that can go is marked with a blue *lower score: N GB back* (or *smaller:*, when the
  scores are equal). On a wide screen the summary table is the list and a title's link opens its comparison under it; on a
  phone the comparisons are the list. **Integrity scan** shows how much of each library has been checked ("Nothing
  checked yet" after a run that checked nothing). **Quarantine** says whether quarantine is on, then lists each
  dated quarantine folder with **Move back…** beside a recent move (the same button as To fix's); with no media
  folders set yet it is a calm card with one **Set up quarantine** link. A **Disk space** panel
  shows free space, the cache pool by name (Apps links to it). The guide:
  [storage.md](storage.md).
- **Trends:** x265 share with the codec mix, mis-scored files, cutoff-unmet titles with a burn-down ("412 → 371 in
  14 days, about 19 weeks at this pace"), free space per library over up to 90 days with a disk forecast, and a
  link to the upgrade search's own numbers on Upgrade search. **Weekly report**
  is the week on one page (x265 share against 4 weeks ago, the backlog against the end of last week, what needs you, what the jobs
  did), with ‹ the week before / the week after › links; it is also pushed on Sundays. The guide: [trends.md](trends.md).

Queue, Upgrades and Mis-scored files have a filter bar (text, library, category or cause) you can bookmark; each list
shows at most 200 rows. To fix, the Activity log, Leaving Soon (with an order: title, grace deadline or size),
Storage's Space hogs and Copies side by side, and Indexers (every section: health, sync, the scorecard, All indexers
and Release groups) have the same text box (`q=`, up to 100 characters); a filter that finds nothing says Nothing
matches, with Show all (To fix keeps every tab while a search is on, so the search reaches the other tabs too). Pages,
sort headings, downloads and a button's way back keep it. Storage, To fix, Queue, Upgrades and Mis-scored files
remember their library filter in a cookie (an empty `lib=` clears it). With script on, the library on show is also put
  in the tab's own address, so a reload shows the same one whatever another tab picked since (1.3.0).

## Title pages

Every title name on To fix, Queue, Upgrades, Find, Leaving Soon, Why not, Upgrade search and Mis-scored files links
to one page per movie or series (`/title?lib=&id=`), read through `arrtool.py title-info` (a subprocess that only reads, so
no key enters the page; from 1.1.2 the one long-lived `lookup-worker` process answers it). It starts with the way
back to the page it was opened from and its library (with a **disk use →** link to that library on Storage).

- **One answer** under the name, the same in the Why no upgrade? panel and in Diagnostics (*Where it stands*): not
  out yet, missing, at its target, below its target, target can't be reached, held (upgrades off, skipped, given
  up) or needs you. A row under Suggestions never makes a title *needs you*: the page says *Nothing urgent: 1
  suggestion in Diagnostics* (1.1.3). A target above the most the profile can give a release (its best rank plus every other
  positive format) says so and links **Profiles**; a target above the best rank's own score, but within reach of
  bonus formats, says a release reaches it only with bonus formats and links Profiles too. From 1.2.7 it goes by what
  Why not goes by: it promises no search that is skipped, resting, off on Settings → Schedule, or not done in that kind of
  library, and a file under the quality cutoff is never *at target*, whatever it scores. A missing title that
  isn't monitored says nothing looks for it; a series with no aired episode says so; a file whose score isn't known,
  and a profile with no upgrade-until score, each get a sentence. A recent import reads **Upgraded** only for the
  same movie or the same episode scoring higher; otherwise *New episode S03E02 added*, *Replaced by a lower-scoring
  copy*, *Replaced by another copy* (same score) or *Imported a new copy* (scores not known). From 1.1.3 a replaced
  file that scored high only by its file name counts by the release it came from, when the history knows it. When a
  copy at least one rank step (500) better was there in the last 30 days, the page says so (*A better copy was here
  until 7 days ago*), and so does its row on Upgrades, first in the list. A title that rests because it went back and
  forth says until when; one in a Read only library says this tool does not search there. A chain where every
  import scored higher than the one before is never flagged as a loop.
- An announced film reads **Not out yet: expected <date>**, with no upgrade facts, no Rescan files and **Why isn't it
  downloaded?** instead of Why no upgrade?. A film Radarr holds back that is already in cinemas, with no home date,
  says *in cinemas since <date>* and that Radarr waits for your minimum availability.
- **A show with two or more seasons has a map**, **Every episode**: one row a season, one square an episode, and the
  season in words beside it. A square is *at target*, *below target*, *x264, below target*, *missing*, *not aired yet*
  or *no file, not monitored*. A square opens its episode, a season's name its season (on a phone, press the name).
  With more than 12 seasons the finished ones fold under **N seasons done**. While the profile's upgrades are off, a
  file just reads *has a file*. When no score is known, *at target* means the quality alone, and the map says so.
- A show with one season keeps a ring. The ring, the map and their words count an episode at its target only when its quality is at the cutoff and its score
  reaches the profile's upgrade until score (when no file's score is known, at the quality cutoff alone). An episode below its target
  that the upgrade search works on by itself (a Managed
  library, upgrades on, monitored, not skipped) reads *not at target yet* in gray; amber is kept for the rows only a
  press moves on (a skipped season, a Read only library). A skipped title or season has a small **Stop skipping**
  beside its pill. A movie with no file leads with *No file on disk*.
- The title's profile and style, its files (codec once, size, group, audio and subtitles in words, the first three
  then *+N more*, **score now**, with Explain one click away), recent history (**score then**: the score Radarr or Sonarr wrote
  down at the time, with today's under it when it differs; a rename or delete
  has no score or Explain, shows the file name with its path on hover, and the old file an upgrade replaced reads
  *Replaced by an upgrade* in a neutral tone) and everything the reports say about it (To fix rows, each with **Open
  on To fix →** filtered to it, with how old its own check is; a row whose file is newer than its check is under **Out
  of date**, and one To fix files as fine is under **Filed as fine**, neither counted; queue, upgrade flags,
  searches, Leaving Soon), with links to Radarr or Sonarr and Bazarr.
  Diagnostics draws its Upgrade search table only when it has rows. Since 1.1.1 it also lists each target
  the upgrade search's guards hold (the last plan) with the reason, and **Allow an upgrade…** or
  **Hold again**; the one answer then says the upgrade search holds it.
- Toolbar buttons: Rescan files, Search, Interactive Search (per season for a series), Monitor… / Unmonitor…, Skip in
  upgrade search, and **Stage: Keep this copy** / **Stage: Efficient** / **Stage: style <name>** for each of the
  library's own styles (1.1.1), plus **Stage: Standard** for a title held in Keep, Efficient or a style (back to the
  library's own ladder; the overlay lists only add, so this is the way out). No button for the choice already in effect,
  and *waiting on Changes →* for one already staged; one line says what each does. A library on **Smallest files** isn't
  offered Efficient: its upgrades would stop earlier there than the library's own. **Why no upgrade?** (a link)
  runs only when you press it, as a panel on the same page.
- **Interactive Search** results start with *Your file now: <group> <codec>, score N*; a release scoring lower is
  tinted (neutral) and marked *below yours* (that sentence only when there are rows). With nothing found, it links **Indexers** and **Why no upgrade?**.
  Peers read *seeders / leechers*; *?* when the indexer did not report them, a dash for Usenet. A torrent with no
  seeders gets a *no seeds* badge, a dimmed row and a sentence saying it will likely stall (1-2 seeders: *few seeds*);
  its **Grab anyway…** asks first. Nothing is hidden or reordered unless you pick **Most seeders first** or **Hide no
  seeds** above the list.
- A series has one block per season (its counts and buttons in the header, *2 of 2 aired · 4 to come* while
  episodes are still to air, the episodes with their file's quality, codec, size and score inside, each aired one
  with Search and Interactive Search), and **Skip the whole series** (7, 30, 90
  days or for good) next to the per-season skips. A whole-series skip wins while it is set; **Stop skipping the
  series** ends it and leaves the seasons' own skips as they were.
  On a phone a season's Unmonitor…, Rename… and Skip fold under **Season N actions** (the two searches stay out).
- **Posters** on title pages, Find, Wanted and Leaving Soon are cached by `title-info` and the daily `posters` job
  (off until you turn it on; about 25 KB each: up to 5,000 missing posters a night, Schedule's *new posters a night*,
  then up to 300 older than 30 days fetched again) in `state/posters/`, served from `/img/<library>/<id>.jpg`. Titles
  with no poster yet show their initials.

## Ladder, Styles and Profiles

- **Ladder** (`/ladder?lib=…`): one Managed library's ranks, scores and profiles, best first. Pick the library with the
  chips; its tabs are **Ladder**, **Groups** and **Your ranks and formats**, then **Explain a release**
  and **Other guides**. Every press only stages: nothing reaches Radarr or Sonarr until you plan and Apply on Changes.
  - **One row a level**: place, rank, files and score. Ranks that share a score are one row (*2 ranks, one level*), and
    none of them replaces another. **Count files** fills in the file counts from the last library audit. A library with
    more than 50,000 files says how many were counted ("The first 50,000 of 103,011 files").
  - **Zones:** **Kept** (nothing replaces the file once it also has the quality its profile asks for), **Replaced
    when better shows up** (a release must score at least the minimum upgrade step more), **Only when nothing else is on
    offer** and **Never grabbed**. **Your files only** marks a label for files you already have: no release gets it.
    A zone's file count goes by each file's own profile (an Efficient copy stops at its own line, a Keep copy keeps
    every file) and its whole score. The **Files** column counts by rank, so its rows can add up to another number.
  - **Upgrades stop at** is the line across the table. With staged changes it says how many more files can be replaced
    and how many no longer, even when as many stand under it as before. **Move line** picks the rank to stop at, for every profile the
    library scores; any number, the minimum and the step are in **When upgrades stop** above the table. A staged number moves
    the line, with today's kept as a thin mark.
  - **Move** on a row (**More** where it can't move) has everything for that rank:
    - **▲** and **▼** pass one line. **Move to…** puts it between two ranks (or above the first, below the last), at the top, at its
      default place, or (only when you pick it) **Same level as** another rank.
    - Its release groups (pick one to move it), **Explain a sample**, its score in your other styles, and a score of
      your own under **Advanced**.
    - It says so before you press when a move puts a rank under the line, or one takes it over. With script on, you
      can also [drag it](#what-the-page-script-adds).
  - **Move several ranks together:** tick each in its row's fold, open that section under the table, pick a place,
    **Preview the move**, then **Stage this move**. Tick **In every Managed library** there (or press **Every library…**
    on one rank) for the same place in each Managed library that has those ranks; the preview names the ones it skips.
  - **Staged** is the bar at the bottom of the window, with every library's staged changes, **Unstage** for each and
    **Run plan** (**Review and Apply** once the plan is done). A move in every library is one entry, and its Unstage
    takes all of it back. A **Careful:** line over the
    table warns when a staged change puts a rank under the line, when a moved group's files or any others fall under
    their profile's line by their whole score (with how many, once the files are counted), or leaves two ranks on the
    same score that you didn't put on the same level. A group move names every library it does this in, and counts the
    files of the one shown. Titles staged for another copy are counted on Changes, after Run plan. The message after a
    stage or an Unstage says it too for a rank. A score you type for a moved rank goes
    over its place: until you apply it, clear the box and the rank is back at that place.
  - **When upgrades stop** (above the table) says the score at which a file is finished, for each profile: today's, and
    the one after the next Apply when they differ. **Change these scores** lists the minimum score and the step too, stages
    new ones, and has **Show each rank's score per profile**. A title's page, Why not and Explain link to it where a file has
    reached its score.
- **Ladder → Groups:** **Move a release group**, one form with two buttons: **What would change** only reads and shows
  what the move would do (What if), **Stage move** stages it, and says so when no list and no file has that name;
  **Release groups by rank**, every group with a search box, a group with a staged move marked in its old rank and shown
  in its new one; **Suggested ranks**, groups none of your ranks or lists place that TRaSH's or Dictionarry's lists rank,
  each with a Stage button (groups never grabbed, and names that look like a word, are folded at the end without one;
  only x264 Tier 1 to 3 and LQ, blocked are suggested: see [tiers.md](tiers.md#suggested-ranks)); and **Ranks in use**,
  your saved moves with **Stage: this version's rank**. A move this version leaves out reads **not used:** with the
  reason.
  - A pattern (such as `de[42]`) is a gray chip: only a group name can be moved. The only group in an x265 rank can't be
    moved either (the rank would be empty); change that rank's score instead.
- **Ladder → Your ranks and formats:** **Your own ranks** (add, change, remove, each with a confirm page); your formats
  that add to a rank's score (**Keep scoring** or **Stop scoring**); **Legacy labels**, each label's score in every
  Managed library and **Rank it like** to place it (see [tiers.md](tiers.md#moving-a-legacy-label)); and **Prefer
  legacy files over low ranks**.
- **Old addresses:** the Ranks page (`/tiers`) is now the Ladder, Preferences (`/preferences`) is Styles, and Organize
  (`/tiers/organize`) is the Ladder. Bookmarks still land in the right place.
- **Styles** (`/styles/about`): what each style does, one Managed library at a time: Standard, Keep, Efficient, Lossless
  and your own styles, where each stops upgrading and how many titles are in it. It also shows where the library's
  upgrades stop, its best ranks, **the upgrade search's guards** (on or off, with the config key) and the libraries that
  aren't Managed. It only reads: ranks move on the Ladder. Its second tab, **Titles by style**, lists the titles in each
  style and stages a move for the ones you tick. **Hide staged** leaves out the titles you staged already, on every page,
  and says how many.
  - Since 1.3.0 a style you choose keeps its day and, if you type one beside the button, your reason. Both show under where the
    choice comes from. A choice from before has no day.
  - **Old choices → worth a second look** lists the choices that may be out of date: a kept movie whose file was replaced after
    you chose, a kept title nobody plays, and an Efficient title that is played often. Plays come from the watch history check
    (`watch-audit`); a title whose plays aren't known is never listed for that.
- **What if:** how moving a group to another rank would change the scores of your files and recent grabs, with **Stage
  this move on the Ladder →** to fill the move in (What if itself stages nothing). It also says what the move costs (1.3.0): how
  many files would become worth an upgrade, their size now, the searches, and the days at your daily limits. The GB to download
  and the GB that could come back are in the Estimate, and a number that can't be worked out says so. It starts from your staged changes and
  says how many files cross the line where their own profile's upgrades stop. Picking the group's current rank
  (marked **(now)**) says **Nothing would change**. The rank list starts with the ranks every Managed library shares,
  then **Only <libraries>**. Every rank a file would match is shown, joined by +, with a warning when two would add up;
  each table lists the 100 biggest changes and says how many more there are. A move into a rank that excluded the group
  by name (Tigole into QxR) takes it off that exclude list. A move that would take the last group out of an x265 rank is
  refused in words. Several `what-if --move` at once are checked one after another, as a saved rank-moves.json is.
- **Explain a release:** paste a release name and see what Radarr's or Sonarr's own parser makes of it next to what
  the formats expect. It takes up to 50 names at once and prints them as test fixtures. **Explain → sandbox**
  (`/explain?sandbox=1`) shows which of this tool's formats match and the total score per profile without asking an
  arr; a regex of your own is tested against the same names (in a separate process with a 3-second limit). Explain
  falls back to this tool's own scoring when the arr can't be asked. As Radarr does, it scores a movie release without
  the movie's name, so a word in the title counts only for the file. A name no rank matches says **no rank matched**
  with a link to place its group in What if. Radarr/Sonarr scores a name only for a title in its library, so a name
  it can't tie to one of its titles scores 0 there although the formats match; Explain says so once above the
  libraries, naming the app, and each such library's verdict adds "(not in this library, so Radarr says 0)".
  A release name pasted into Find is explained in the libraries of its own app only (a movie, with a year and no
  episode mark, in the Radarr ones; an episode, multi-episode, season, `E05`, `1of6` or daily show in the Sonarr
  ones; when the config has both), the library holding the title first, with a link to explain it in every library.
  A name that is neither clearly (no year and no episode mark, such as an absolute-numbered `Show.1071`, or a year
  with only an `NxNN` a movie title can have) is explained in every library.
- **Other guides** (`/trash`, and `/dict` with Dictionarry's rows first): one page, each row labeled with its guide.
  A guide with no check yet doesn't hide the other.
  **TRaSH**: where your group lists differ from TRaSH Guides', with buttons to stage a group as LQ or as an
  x264 rank, and **I disagree on purpose** on every row (and on its To fix row): it stages adding the row to
  `trash_watch.acknowledged`, so it stops being listed once you plan and Apply. The **Acknowledged** list at the
  bottom has **Un-acknowledge** for each entry.
  **Dictionarry**: where its group lists differ from yours (dict-watch): a group it bans that you
  rank → **Stage: block this group**; a group it ranks that you list as Low quality (LQ) → the x264 rank it gives, or **Stage: no rank (0 points)**
  when it gives none, which takes the group out of every list, its x264 ranks too. Each row says what TRaSH says as well
  (and the TRaSH rows what Dictionarry says). When one of the two agrees with you, or they disagree with each other, the row
  is a note: no button, not counted. A group both rate differently from you comes first. A staged group says **Staged** and
  isn't counted. Each row has **Open What if →** to see the move first,
  and **yours:** names the rank in effect as the Ladder does. A row
  says how many of your files are from the group, once the check has run on 1.1.3.
- **Profiles** (`/profiles`): each library's live quality, delay and (Sonarr) release profiles, from the last Apps
  check, next to what the config sets and what is staged, with the raw JSON folded below; each quality's min /
  preferred / max size (per profile on Sonarr 5). A form per profile stages `quality_profiles`, `delay_profiles`,
  `release_profiles` or `quality_sizes`; the staged config must pass arrtool's own config check, Read only libraries
  are refused and a profile is never deleted (Stop managing only takes it out of the config, and shows only where the
  config, or the staged one, manages that kind). The **Set by Optimizearr** column says what Apply sets in each
  quality profile: in the profiles a Managed library scores (named in its scored profiles, a Keep, Efficient or Lossless
  copy of a named one, or already carrying format scores, as the plan counts them), the scores.
  Upgrades Allowed is set in the named ones and their Efficient and Lossless copies, not in a Keep copy, and not where
  the config sets `upgrade_allowed`.
  With Managed's language setting on, the language Any is set where the profile has a language (Radarr's).
  Then **your settings ↓** (a jump to the comparison) shows the config's own, and a dash means a profile it leaves
  alone. A pending
  Upgrades or language change counts in the lead, the chips ("N change") and **Settings Optimizearr sets** like a
  config setting, under the column **Your config or Optimizearr**. Radarr libraries say their release profiles aren't
  read here. The quality size form starts on *pick a quality…*, each choice with its sizes now. **Score thresholds**
  (1.1.2) shows the library's minimum, upgrade-until score and upgrade step: what Radarr/Sonarr has now in the
  profiles it scores, the config's value (or the default) and what is staged, with a form that stages new ones. See
  [profiles.md](profiles.md#score-thresholds-thresholds).
  - **What Optimizearr manages here** (each Managed library, folded): what the next Apply sets and puts back after a
    hand edit (its formats and their scores in the profiles it scores and the copies made for their styles, the until score,
    upgrade step, minimum score and Upgrades Allowed there, its quality and media management rules, profile settings
    you set here, file names only when you rename), and that everything else is yours to change in the arr.
  - **Room for your own formats** (each Managed library; it only reads): how many points your own formats may add
    together before a release could rank above one from a better rank (about 20 on Radarr and 40 on Sonarr with
    1.0.9's scores), how many they use and what is left. **What the room is and which formats use it** lists each
    one with a positive score: your config's `custom_formats`, and formats only in the arr that still score in a
    scored profile (from the last plan; set to 0 with Stop scoring it on Changes, they stop counting).
    Past the room it says by how much, then one line for each format: its points, and what Changes advises while you
    have not chosen yet (with how many files Stop scoring would drop under the score where upgrades stop) or that you
    keep it. One whose title pattern names only a few of the library's titles isn't in the total. The
    plan file carries the same numbers per library (`ops.own_room`).
- **Templates** (`/templates`, under the Ladder's Other guides): TRaSH's and Dictionarry's quality-profile templates (from the
  `profile-templates` job, which downloads TRaSH's and Dictionarry's lists from GitHub each run and sends nothing about
  your library), and two views that need no job. Pick the library first: then only the templates it can take are listed
  (the only library is picked by itself), and TRaSH's sets for French and German releases are folded. **Every library**
  lists them all. A template that allows 2160p and no 1080p isn't offered for a
  Managed 1080p library, except for a profile there that is a 4K one by its name.
  The views: **Custom formats** (TRaSH's non-tier formats and cf-groups; the
  scores you can use, from -10,000 up to the highest that keeps your bonuses under the gap between two x265 ranks and
  under the room an unknown group's x264 release has below the listed x264 groups (about 20 on Radarr and 40 on
  Sonarr with this version's scores; see tiers.md), and a blocked release blocked, are shown above the list, worked
  out from the applied config (it says *before what you have staged on Changes* when you have staged a format); a
  library with no room left says *no positive score fits*; a score over it is refused in one line naming that highest
  score. A library whose x265 rank scores you override keeps the block limit and the x264 room; one that sets the x264
  tiers itself keeps the block limit only) and **Quality sizes** (TRaSH's size presets; a preset no library may take
  says why on its fold header, and an anime preset warns when offered to a library that isn't anime), each with
  Stage. See
  [profiles.md](profiles.md#templates-from-trash-and-dictionarry).
- **Lidarr:** the `lidarr-report` job's read of each Lidarr's profiles and sizes. It changes nothing in Lidarr. Like the
  tabs beside it, it has About this page and a toolbar (Check again once the job is on, Apps, its log). A Lidarr is only
  found by a local or SSH connection: with an address for each app the page says so and offers no job.

## Media server

- **Media servers → Plex:** only reads, except **Refresh in Plex** and **Put the date back…** for one item. How old
  plex-snapshot's snapshot is, whether plex-addedat is on, its last complete run and how many items an undo is holding
  back, the last run's table (each title's old and new date added, where the date came from, the result; a date put
  back after a rename is marked *(renamed)*), **Undo this run…** for the newest journal, and plex-check's counts (in
  To fix's words: "several versions in Plex", not "duplicates"; the files Plex plays that no app has are said apart,
  with their own link). A library no Plex library covers was never compared:
  its "not in Plex" cell is "–" (not checked), and when most libraries share that it is said once above the table.
  The libraries with something missing come first. When none was compared, one line says so and the table waits in a fold.
  "Clean" is only for a check that read every library: one it couldn't read is named, and its last results stay.
  With no library picked on Plex's card, the answer and the snapshot say so and link the card. The Jobs fold names
  only what is still off, each with its Schedule row; the date fix's link goes to its own row once the snapshot is
  on. The dry run to paste is one fold that says where to paste it: in the server's terminal when the line starts
  with the exec prefix, else where Optimizearr runs (in a container, its Console). A check that compared no library
  shows a gray **nothing compared** pill in the Jobs fold and on Tasks. Jellyfin and Emby's page says the same as
  Plex's when no library is picked on their card. The
  page only reads the files the jobs leave in the state folder (`/api/plex` is the same as JSON): loading it never
  calls Plex, shows no token and has no Run now for plex-addedat.
- **Media servers → Jellyfin** and **→ Emby:** the same for media-check and media-addedat, with **Refresh in
  Jellyfin/Emby…** and **Put the date back…** for one item, laid out as Plex's page and named after the one server:
  the answer first (do the server and the arrs agree, or, when the newest check failed, that it failed and what the
  last good check found; and is the date fix on, with a link to the row to turn on next), then the snapshot, the
  last date fix and its undo, the check with **Check again** and its libraries, and the Jobs folded last. A server
  that isn't connected says so and links to its card on Settings → Integrations (with the config block when the
  example is there); its tab has no Check again, which would check the other server.
- **Leaving Soon:** while it is off, the page says "Leaving Soon is off" once with the three steps that turn it on
  (step 2 is **Turn Leaving Soon on…**, the Rules card's switch with its red confirm). When it has rules for a library
  you don't have, or for a Read only one, that comes first with the way to fix it, and the button waits. The page then
  has none of Turn delete on…,
  the empty Undo, the command to paste or a second status. Otherwise it only reads, except **Keep this copy** (or **Hold
  out (this run only)** in a library that takes no Keep entry), **Stage selected: Keep this copy / Efficient** for
  ticked titles (its bar shows before anything is ticked too, faded with *Tick titles first*; it counts the ticks and
  takes 50 a press), **Undo this run…**, **Turn delete on…** (a confirm page; a Settings save) and, once delete is on,
  **Delete ticked…** and **Clear in Seerr…** under Past the grace period. The titles in the "Leaving Soon" collection
  (or that would enter it) with the reason and grace deadline, the ones past it (offered by the next plan), the last
  run's adds and removals, why other titles weren't picked, and the dry-run commands while Leaving Soon is on (none
  while it is off: that dry run would pick nothing) (`/api/leaving-soon` is the same as JSON). It names the media
  server each library's collection is in, and whose plays count: for Plex, Tautulli's users or the token's account;
  for Jellyfin and Emby, every user's own played state. Without a media server it says to add one and pick each
  library's server on Settings → Rules → Leaving Soon. No Run now. **Why is it in, or not?** (a title and one Leaving
  Soon library) checks that title against its library's rules one by one and shows where it stops. See
  [leaving-soon.md](leaving-soon.md).

**Undo this run…** (Plex, Jellyfin / Emby and Leaving Soon for the newest run; the Activity log for each, Set to
1080p… runs too, at most 200 labels a press): needs a page password; runs the undo's dry run and lists every item it
would put back (title, what, now → after) on a red confirm page with a tick box, then the undo itself, each item read
again first. Refused while that job is running. There is no button to undo the undo ([write-gates.md](write-gates.md),
"Undo a media-server run"). When the dry run finds nothing to put back, the page you pressed it on says so in a blue
note instead of a confirm page; a Leaving Soon run that wrote only the collection shows "Nothing left to undo" and no
button at all.

## System

- **Setup** (`/setup`): the first-run steps, each title a link to its page and a button for the next one, and **Run
  the setup wizard**.
- **Recommended setup** (`/setup/recommended`, a tab of Setup): every change Optimizearr would make, worked out from
  what its jobs last read, grouped: arr settings (the Apps fixes, each for every library that has it), indexer
  priorities (the scorecard's suggestions), fix searches (a number a day for each kind with titles waiting, only while
  the upgrade search is on and the kind is off), date fix libraries (a Plex, Jellyfin or Emby library an arr feeds that
  isn't ticked), folder mappings and notifications (links). Each row is pre-ticked with a one-line reason; a preference
  (Episode Title Required) is not. Also not pre-ticked: Reject Blocklisted Torrent Hashes once Prowlarr's sync has set it
  back, and a delay profile whose wait isn't known; one with no wait isn't listed. Indexer priorities are suggested only
  for indexers with 50 finished grabs and a difference that is more than chance (1.1.3), and are not pre-ticked when one
  of them has another priority than Prowlarr's own 25 or isn't known to be public; the row says which. **Apply the ticked…** asks
  first on one confirm page that lists every change (red, with a tick box, when it turns a fix search on), then runs
  each through its own button's check or a Settings save; the result lists each row's outcome. A row that started ticked
  and that you untick, or one you mark **Don't suggest this again**, is recorded as declined in `state/decisions.json`
  and isn't offered again unless what it depends on changes (indexer priorities: not until you press **Offer it
  again**, whatever the numbers are). A row that starts unticked stays offered. The folded
  **Declined** list has **Offer it again** for each; a value you set yourself is never "corrected". An applied row shows
  as applied until the check behind it runs again, a day at most; a fix that check still finds is offered again, not
  ticked, with who set it back. **Check my setup again** reads it all again and shows only what's new since. Status
  links here while anything is open, and the Activity log lists the latest decisions.
- **Apps** reads top-down: a summary strip whose warnings link to their sections, Radarr and Sonarr (the health table,
  then each library's findings), the settings matrix and 4K coverage, the arrs that are only read (Lidarr, Readarr and
  Whisparr: version, health, naming and media-management settings; never written), settings that differ between
  siblings, Prowlarr (its own health and one line on its indexers, linking Indexers), Download clients, other apps,
  **Recommendations**, Settings changed, Detect deletions and **Changed from this page**. **Recommendations** (1.0.9)
  lists other tools that do one of Optimizearr's jobs (queue cleaners, upgrade searchers, format syncers, torrent
  managers), recognized from local data only: each arr's connections, Look for apps' folders and addresses, and the
  warnings on Queue and To fix. Each card says what the tool is, which parts of Optimizearr it overlaps (each with a
  link to turn that part off here instead), the warnings it can cause ("seen now" only when one was seen in the last day; else *last seen* with the date, or
  *in the last 7 days* when the date isn't known), what turning
  it off would change and how, in that tool's own settings; it only reads and only suggests. A
  warning with no tool recognized gets a generic card. **This is mine, stop telling me** hides a card (the page's own
  state, journaled; Show again under *Hidden*). One line under the summary points to it; it never adds to the counts
  or the sidebar badge. Elsewhere, a warning whose cause is outside Optimizearr (a grab loop's next step, an app found
  by Look for apps that would double a job) is a **Recommendation:** line rather than amber text, linking here when
  another tool may be the cause. Under the count of apps checked, one line names the Radarr/Sonarr libraries among
  them set to Read only: Optimizearr never changes their formats, profiles or scores, so Changes leaves them out; the
  fix buttons on Apps still work on them (each asks first). Every section folds, open when it has something to look
  at. Every row says what it means in plain words, and its Fix cell opens the page of that app where it is fixed, in a
  new tab; some rows have a fix button ([below](#apps-fix-buttons)). The heading counts every app the check reads ("5
  apps: 2 checked, 3 couldn't be read"); only the count that couldn't be read is red, and flagged indexers are a
  separate amber link to Indexers. A library that couldn't be read keeps its row in the Radarr and Sonarr table, in
  red, and the **Couldn't read** box above says why, split into **Not answering** (check its address) and **Answered
  with an error** (it runs: a refused key, or its own log). Each library has one count of problems and warnings, the
  same in the summary, its row (whose **state** never says OK beside a count) and its fold. The summary names the
  libraries once, as one line linking to the table; the table's **to look at** column names each library's worst check
  and how many more ("Blocklisted torrents come back +1 more"), linked to its fold, and **app's own health** shows
  only when an app's own health isn't clear. The table sorts by library, version or state (problems first) and filters
  by state and by app; Prowlarr's findings list warnings before notes and filter by severity (it
  opens on the warnings, and says how many notes that hides). Every finding's severity
  is a pill, its fix buttons come first in the Fix cell, and a **Delete…** on a note is the outline button (red only
  on its confirm page); the summary's "N more" fold says the worst it holds. The arrs' **Allowed Hosts** health
  message (recent versions raise it on every default install) is an optional note, said once under the summary for
  every app it names: never a warning, never counted, never amber on Status. Lidarr, Readarr and Whisparr are only in
  their own section (with their state); one that discovery no longer finds stays listed there as *Not found* for 30 days;
  archived copies (an `_archive…` or `_old-…` folder) of any app are left out of
  every count and comparison. **Settings that differ between siblings** compares each library within its kind, as the
  matrix does (Radarr, Radarr 4K, Sonarr, Sonarr 4K), names each setting as the matrix does, shows "No majority" (":
  split evenly" when every value has as many libraries; every library's value listed, none called the odd one out; a
  majority on "not set" is still a majority) and, for a long value, the part that differs (the whole value on hover).
  The matrix colors amber only a value most of its kind don't have; an even split is marked ≈ with the libraries
  named, and on it only the side a check on the page flags (Propers, hardlinks, recycle bin) is amber. On Prowlarr, an
  indexer with no definition is one row: an error while it is on, a note ("it can be deleted", with **Delete…** behind
  its red confirm) while it is off, and then neither Status nor the Apps check's alert counts it as broken (an older
  report that doesn't say whether it is on keeps Prowlarr's own severity); an indexer that is turned off is never
  "failing"; the same indexer-tags cause (the same apps without a tag) is one row with numbered steps and the indexers
  folded. An indexer an app has lacked for a day or more says since when, and where to look in Prowlarr, in place of
  **Sync now…** (1.1.3). An upgrade until score out of reach on a profile no monitored title uses is a note, and a delay profile
  that prefers a kind no client handles says how long releases wait: with no delay set it is a note, in no Same fix
  group and not on Recommended setup. Reject Blocklisted Torrent Hashes off on indexers from Prowlarr has **Turn it on in
  Prowlarr…** (1.1.10), alone or for several libraries; once it is on there the row says there is nothing to do. Where the
  Apps check couldn't tell which app in Prowlarr is the library's, the older button stays: once Prowlarr's sync has
  set it back, its Same fix row leads with the step in Prowlarr, and **Apply to N libraries…** folds under **More**. Download clients show
  what the check found in a client's own settings (1.1.3: a share limit that removes files, a shared category, a low
  upload cap); its problems and warnings count as one thing to look at per client, and a problem is on To fix too. They show
  the connection, what the client is doing, and **stalled** (amber, linking Queue) apart from **unpacking**; under
  them one line a client says whether this tool's buttons for it are on or off (a Usenet client is only read), links
  its card on Settings → Integrations, and has **Open qBittorrent ↗** (or the client's name) when its address is in
  the config. A library's **details ↓** and its name in the summary open its fold (`/apps?open=<library>#i-<library>`)
  and land below the sticky header. A library that answered with an error of its own gets **Open <library>'s logs ↗**
  (its address from the config, or on an Unraid connection the address the Apps check tried it at) and **Check again**
  in the Couldn't read box, which comes back to Apps. The 4K coverage examples link their title pages, with "and N
  more" past the names shown. The Allowed Hosts note's list links each app's own Settings → General (Lidarr's too).
  Archived copies say "answers · nothing to do", with one line on how a library becomes an archived copy. Prowlarr's
  section is labeled Prowlarr, never with its container's name. **Changed from this page** is always there ("Nothing
  changed from this page yet" until a fix button is used); one press that changed several indexers is one row ("7
  indexers"), each indexer and its **Undo…** in its fold, the newest ten presses shown and the rest under **Older**. A
  setting changed since the last settings check gets a gray **new** pill. Every link to another site (an app, the
  repo, Apprise) opens in a new tab and ends in ↗.
- **Indexers** (`/indexers`): the indexer scorecard (each indexer's and group's share imported, hours to import,
  removals by cause, suggested Prowlarr priorities), Prowlarr's own counts, the indexers that need a look first, and
  **Prowlarr sync**: for each arr, the indexers Prowlarr should sync that it lacks, the ones Prowlarr no longer syncs,
  its own non-Prowlarr indexers, and priorities that differ, as of the last Apps check. Under the **Grab results by
  indexer** table, **Set the suggested priorities (N)…** sets every suggested number in Prowlarr at once (it asks
  first; an indexer that is off in Prowlarr or has lost its definition is left out of the count and the batch, and a
  line under the button names each one left out and why; an
  indexer Prowlarr no longer has is skipped and named; each one has its Undo on Apps → Changed from this page); a row
  has **Set priority to 50 (lowest)…** only when there is no such button, and a flagged row in Prowlarr indexer
  health whose indexer that button also sets names its suggested number instead of offering 50. **Sync now…** above
  the Prowlarr sync table runs Prowlarr's Sync App Indexers when a library differs (it asks first). A column that says the same for every row (no
  flags, none backed off, nothing removed) is left out and said once above its table; indexers turned off in Prowlarr
  come after a **Turned off in Prowlarr (N)** line; the sort headings are underlined links with an arrow. The lead
  counts what was checked: how many enabled indexers work normally, how many are turned off in Prowlarr (and how many
  of those can't work because their definition is gone, linking Apps), indexers with at least 5 finished grabs (a suggested
  priority asks for 50, and for a difference that is more than chance; an indexer whose Prowlarr count is over 5 times
  the grabs the arrs recorded gets none, and the page says so) that
  import less than 40% of the time (called enabled only when the Apps check says so), and suggested priorities waiting
  (linking the button); it says "nothing to do here" only when none of these is left. Each table names where its
  numbers come from and when: the health table is the Apps check's (failed queries as a count and a share, queries
  including RSS, the grabs Prowlarr counted and how many of them failed; its flags and backoffs are the page's only ones, a backoff on an indexer
  that is turned off gray), the Grab results by indexer table and the **All indexers** fold are the scorecard's (the
  grabs the arrs recorded, which differ from Prowlarr's count). A removal that isn't the indexer's fault (unmonitored, your own
  rules, a deleted title, files the client lost) shows in the removed column and doesn't lower the share. When the Apps check has no indexer rows (it couldn't
  read Prowlarr), the scorecard's copy keeps its own flags and backoffs, marked as of then. The suggested priority
  shows in a neutral color beside the current one (lower wins a tie). Rows with no result yet sort last either
  way. An indexer with under 20 queries (under 100 for *nothing grabbed*) gets no flag: it is *too new to judge*.
  In Release groups, a spelling the rank lists file under a group's alias is counted in that group's row (named
  beside it); codec or audio tags, one-letter names and cut-off pieces of a longer name (a short name that starts it
  and has fewer grabs) are left out, never a group the rank lists know: the page says how many and how many grabs, and
  lists them in a fold; the imported OK share has the same colors as the indexer table. A filter says "1 of 13
  shown"; the suggested priorities button still sets all of them and says so. Libraries in step with Prowlarr are one
  folded line of names, and libraries Prowlarr has no app for one line together. A row's buttons are named under the
  table only when a row has them; the toolbar's **Fakes on To fix** shows only while the scorecard found groups that
  keep sending fakes. **Stalled torrents** counts, for each torrent indexer, the grabs that queue cleaning removed as stalled or
  lists with all their strikes, says when it couldn't count them, and shows the Minimum Seeders each library uses; you change
  that number in Radarr, Sonarr or Prowlarr yourself. **Usenet: failures by age of the post** (from 50 finished Usenet
  grabs) counts grabs and failures for posts under 1, 1 to 5, 5 to 10 and over 10 years old, and points to Retention in
  Radarr and Sonarr only when old posts fail more often by more than chance. **RSS load per library** (the weekly
  `load-report` job, on in a new config, off in an older one
  until you turn it on; it only reads) lists each library's RSS check interval, indexers with RSS on, RSS checks a day
  and grabs in 30 days, and names the idle ones (nothing grabbed while RSS runs): turn RSS off for those in the arr
  (Settings → Indexers → RSS Sync Interval 0); searches still work. **Automatic indexer test** (1.2.2, once its job
  has run) lists each library's indexers left alone after failures, what the job's last look decided, and its last
  test: *Tested again at 14:05: 3 passed, 1 still failing*.
- **Tasks and logs → Tasks** (`/system/tasks`) starts with how many jobs are on, then one line for each state, naming
  its jobs (eight, then *and N more*; on a phone these lines are folded under **How they went**, and the jobs that need a
  look come first, 1.3.0) with **Show them** for the filter that shows only those: *2 failing: Library
  audit, Config check. Show them*, *1 with findings: …*, *5 OK*, *7 done, their results
  counted on another page: Apps check, Library audit, …*, *3 not run yet*. Each job's name carries a badge for
  what it does now: amber
  **Changes things** for a writer that writes when it runs, outlined **Reports only for now** (why on hover and
  under More: *its writing switch is off*, *all changes are paused*, *not set up yet*) for a writer that only reports now,
  gray **Only reads** for the rest. Every
  job with its result as a pill (**OK**, a gray **done** when what it found is already counted on To fix, Apps or
  Indexers, to which it links, a blue **Findings** for what no other number counts (amber is kept for what needs you: **needs setup** and **held**) linking to
  its page whenever a report's summary counts something to look at, such as "3 mis-scored files", "7 flagged", "22
  warnings" from the Apps check (to Apps) or "18 titles looping" (to To fix), with *N rows on To fix →* opening an
  area that has rows (To fix counts rows to do, so notes, filed, staged and hidden rows aren't in that number; the
  scorecard's flagged indexers: *See them on Indexers →*); gray **from before the update** for
  findings an older version made, or **from before the last Apply or settings change** for Edits in Radarr or Sonarr, each with
  **Check again**;
  **needs setup** when a setting it needs is missing (the row says which), gray **probably fixed** once the folders it
  asked for are saved; gray **waiting for SABnzbd or NZBGet** (or its app) while its app isn't set up; or **failed** /
  **timed out** with how many times in a row; exit 1 with a report's own headline is always Findings), last and next
  run, run time, its last 7 runs as dots that open that run in its log (green worked, blue found
  something, amber needs setup, red failed; a faded dot's run is not in the lines the log page shows, so it is not a
  link), and **Run now**. A failed job's sentence links the places it names (Status, a Settings page, its
  log); a job that ran out of time says its limit is in the config file and folds the key under **Config file**,
  with an example twice the limit it hit (copying it raises the limit, never lowers it). Failing and running jobs come first, jobs that are off
  are folded away, and the list starts with the upgrade search (last search, searches and grabs in 24 h, next). On a
  local (Unraid) connection one line under the list says `/config` is `/mnt/user/appdata/optimizearr` on Unraid by
  default, for the backup folders and logs the jobs name.
- **Tasks and logs → Logs** shows each job's last 400 lines, every line stamped with its time, each run anchored; the
  config check, Plan and Apply show their newest run whole (up to 2,000 lines) when it is longer, and say how many
  earlier lines are left out; a run longer than that (or than 512 KB) says its top is not shown. `?level=error` and
  `?q=` filter (shown once a log has 20 lines or more); the filter showing now is marked and said ("Showing errors
  only"). The list of logs names every job, with the ones not written yet gray ("nothing yet") after the others. A "0
  failures" count and a RESOLVED line are not errors. Above a job's log, **Last result** reads as its Tasks row, and
  **What to do** appears when the newest run went wrong (an earlier failed run doesn't count; a run stopped by its
  time limit points to the limit); the Service log (and the page's writes, the cookie cache) are not one job's runs
  and get neither; Plan and Apply point to Changes. **How to read this log** explains only the markers that log can
  hold. **About and support** has versions, paths, the login mode, the update check, Get help and the support bundle.
  Its **State folder** row gives the path, its size, its free space and whether it can be saved to.
  It reads "permissions allow saving" in green, or in amber "permissions don't allow saving" or "saving failed" with
  the reason from the last failed save.
  Its **Find's title index** row says whether the [state database](safety.md#the-state-database) is in use and in which mode.
  On a network share it says "Local storage is recommended".
- **Activity log** (`/activity`): every Apply, page button (the **Buttons pressed** tab), write, webhook call, backup
  and config save in one list, in words with title links, with a type filter (**All entries**, **Done by jobs** for
  what the jobs wrote, and the rest; a type with nothing in it is a link in one line under the tabs), pages and an
  **Last night** filter
  (20:00–08:00, with job runs and imports, which All entries holds too). A run that failed at another hour is in All
  entries, with its reason, for as long as Tasks shows its dot (1.3.0). It keeps its own record of the last two
  nights: every failed run (the newest 24 a job), and how many runs worked or found something, with the last one's time.
  Above its list four lines say what the night brought: the files that came in (upgraded, imported, downgraded), what the
  upgrade search looked for and grabbed, the jobs that failed, need a setting or found something, and the buttons and
  Applies. They count the list's own lines, after its filters, and each blue number shows just its lines
  (`/activity?kind=overnight&only=upgraded`). Jobs are counted, not runs; "(3 lines)" says when a job has more than one.
  The first line says "files as of" a time when the upgrade report is older than the night's end, and "at least" stands
  before a number whose list was cut at its limit (1.3.0: also when one journal is too long to read whole: a page reads the
  last 1,000 rows of each, at most 8 MB of one and 32 MB of all, and at least 1 MB of each). The runs table's **Changes**
  column and All undos say "at least" for such a journal too. The upgrade report runs once more at 08:05, so files from the night's
  last hours are in it (1.2.9); not when it is off, or runs again that day anyway. After a night without a search the second
  line says whether the search is held, paused or off now, and the first names a library the last upgrade report couldn't
  read. When that report is from before the night began, the first line says that the files aren't known yet, and its date.
  The hours and what the list holds are in a fold under them. The four lines come first, above the filters. A failed job
  names the library that didn't answer.
  A run's **log** link goes to that run; when the log page no longer shows it, the row says so and names the file. Each **Apply** (and
  Restore) is one row read from the journal its backup folder keeps: when, how many changes in which libraries
  (counted as Undo an apply's heading counts them: apply.log's moved titles and unmonitors first), and how many of its
  writes failed, linking to its backup and Restore… on Undo an apply; the backup itself reads "Backup taken before the
  Apply". A config save reads "Settings saved (Schedule, 2 changes)" ("Settings changed by an Apply (Upgrade search, 1
  change)" for a copy an Apply kept) with a link to Config backups. A write's HTTP call is in its row's closed
  **Details** fold, under a plain line ("Changed the Leaving Soon collection in Plex"). On **Last night** the upgrade
  search's rows read **searched** (gray) and **grabbed** (blue). A queue cleaning removal names its title, the reason and
  the indexer, and a run that took out malware or a fake is shown open. The Library filter finds Applies and backups by the
  libraries they hold; it isn't offered on Config saves and Undo, whose entries name none. Each filter has its own
  empty message (Webhooks says how to set them up). A write is one row, its attempt and outcome together ("attempt
  only" in amber when nothing closed it), named by its title (the one the writer journaled, else the last audit's for
  its id) with what changed under it ("quality: Remux-1080p → Bluray-1080p"); a run's writes next to each other are
  one line with their count and result ("96 changes in radarr · OK"), the rows in its fold, and **Its undo ↑** to its
  run. At the top, on All entries and Done by jobs, **Runs and how to undo them** (the newest five, the rest under
  **Older runs**) folds each journal with its undo: **Undo this run…** for a plex-addedat, media-addedat, leaving-soon
  or Set to 1080p… run (a Leaving Soon run that wrote only the collection says there is nothing left to undo), the
  command folded under **Command for the server (advanced)** for the rest, and for the others what undo means for what
  they did ("change it back in Prowlarr"), by the resource each call wrote (a file's quality, a title's monitor or
  other settings, an import exclusion, the blocklist, a queue grab), and nothing to undo for cross-seed's calls.
  **Undo** lists every run that can be undone, each restorable Apply first, then **Runs you can undo** as a table of
  its own. Every undo in one table: [safety.md](safety.md#every-undo). Changes' **Activity log** link opens This
  tool's changes.
- **Time zone:** every time on the page is the container's local time (`TZ`). With none set (or a `TZ` that isn't a
  zone name, which the C library reads as UTC) the container runs on UTC: Status, Setup, About (next to Server time),
  Tasks, the Wanted calendar, the weekly report, Undo an apply and the quiet-hours fields say so once, with how to set
  it ([install.md](install.md#time-zone)). Backup times name the zone on hover. Wanted → Missing dates an episode on
  the same local day as the Calendar.

The jobs in detail:

- **Sort and filter (1.0.8):** the headings Job, Result, Last run, Took and Next are links that sort the list (a
  second press reverses it; a job with no time goes last either way), and a row of filter chips shows All, Findings,
  Failed or needs a setting, Writers or Off. Each job keeps its name and badge with one short line under it (its
  first sentence; the lead-in "Only reads." is its badge), Schedule links beside it, and on a phone a short card.
  Both choices are in the address, so a sorted or filtered list can be linked to; anything else in the address is
  ignored.
- **Run checks now** (a card above the jobs) lists the checks that are new or out of date under its buttons, each with
  its reason on one line; more than five are a closed fold, and a reason they all share is said once. After an update
  it has the update bar's button, **Run new and out of date checks (N)**, with the same checks and count as Status;
  otherwise **Run all out of date (N)**. **Run all checks (N)** sits beside it.
  Run all out of date queues every check that only reads whose result is from before the update or the last Apply, or
  stopped on a setting saved since; Run all checks queues every check that only reads and is on, with a rough
  time from their last runs. No confirm page (nothing changes),
  and the banner names each job queued. Jobs already queued or running, or started from the page in the last two
  minutes, are left out and named. Writers are never in a Run all, and neither are detect-deletions (Run now only),
  backups, posters or the template lists.
- **Out of date** marks the job itself: a badge on its row with the reason (from before the update, from before the
  last Apply, or a setting changed after it ran), an **Out of date** filter chip beside Findings and Failed, and the
  jobs named beside Run all out of date.
- **Running and queued** sits under the Run all buttons and is always there ("Nothing running or queued" when it is
  empty). It lists every job running or waiting now, whatever started it (its schedule, Run now, a Run all button, a
  re-check, a webhook): its place in the queue, what started it, and for the running one when it started and how long
  so far. A check the last Run all queued is marked *from Run all*, with a rough time left from each check's last run
  time; the line above the table says how many are still to run. Its finished checks (done, failed, not run) follow
  in the same table (one that worked and found something says *findings*, never *failed*), so each job is listed
  once; they stay an hour after the last one ends. Columns with nothing in
  them (place, started by, time) are left out. With script off, the page reloads itself
  every ten seconds while something runs. With script on, the list follows the jobs as they run, and the page
  reloads itself once one finishes.
  Refresh reloads it by hand. It only reads.
- **A library that didn't answer:** the report keeps that library's rows from the last time it was read and says so on
  the page and on the rows, and the check runs once more ten minutes later.
  A config check that failed only because an app didn't answer runs again after 10, 20, 40 and 80 minutes, and when
  the Apps check finds the app back.
- **Re-checks by themselves:** after a button that changes something in an app, or a Settings save, the page queues
  the check that only reads behind it a minute later (several presses in a row queue one run; a check already queued
  isn't queued twice): an Apps fix button the Apps check (and the indexer scorecard for Prowlarr's indexers), a To
  fix button the check behind its list, from whichever page it was pressed on (except the integrity scan, which reads
  every file and waits for its own time), a torrent button the torrent check, a media server card or button its media
  server check, an integration card the check that reads that app. Every Settings save runs the config check too,
  once nothing is staged (only once a check has passed before: during the first setup it would only fail); that
  is the real check, and the upgrade search's wait clears only when it passes. Finishing the setup wizard queues the
  config check after its first look and plan; the wizard's done page says it is checking, then whether it passed. A
  pass lets an upgrade search that is on start by its own rules (Pause all changes, its safety checks); a failure of that
  first check, before any check has passed, is said there and on Setup, not pushed. An Apply
  that passed runs Edits in Radarr or Sonarr and the audit again. Reports cover every library, so the whole report is
  re-run, not one library. The row that was fixed says **Fixed just now: checking again…** (and keeps its buttons
  back) until then; if the check finds it again it says **Still found after the fix**.
- **Run now** is offered for every job that only reads (the config check, Edits in Radarr or Sonarr, the Apps check, the audit and
  every report job, 35 in all: `RUN_NOW` in `service_parts/01_helpers.py`), once per job per 2 minutes; while it cools down the button
  is grayed, with two quiet lines under it: when it is ready ("Ready in 2 min.") and why. detect-deletions gets it
  only once it is on (it sends only Refresh). Jobs that
  write (the upgrade search, repair-imports, queue-clean, plex-addedat, media-addedat, leaving-soon, qbit-tag,
  qbit-signals, qbit-category, space-pause and mover-pause) have none, and the ones that write on their own are held
  while the config can't be read. A Run now config check unblocks an upgrade search held by a failed config check,
  like the nightly one.
- **sub-audit** (Sundays 06:50), **requests-audit** (daily 07:00) and **usenet-audit** (daily 07:05) are scheduled;
  the last two do nothing until the config has a `seerr` block, or a `sab` or `nzbget` block. Their results are areas
  on To fix: files with no subtitle in your language and Bazarr's problems, open requests with their reason (a link
  to Why not for a title in an arr), and SABnzbd or NZBGet findings. **storage-audit** (Sundays 07:15) and
  **watch-audit** (Sundays 07:30) fill To fix → Storage ideas. The weekly report counts each.
- **Missed runs:** verify, drift, fleet, audit, groups-report, upgrade-report, import-check, trash-watch,
  backup-check, hygiene-audit, arr-settings, hdr-audit, group-audit, scorecard, plex-check, sub-audit, media-check,
  storage-audit, watch-audit, torrent-audit, lidarr-report, load-report, blocklist-report and
  removal-regret run once when the container starts again if their time passed while it was down.
  - The weekly ones start a minute apart. storage-audit and torrent-audit walk your folders, so sleeping disks may wake.
  - A backup, detect-deletions and profile-templates wait for their next time. A check on a cron line is caught up too (1.3.0).
  - A check the stop itself cut short (or one asked for after a fix or an update that still waited) runs again after
    the start, whichever it is. It counts as no failure and sends no alert.
  - Writers never catch up on their own: one the stop cut short waits for its next time.
- The service keeps running when its state disk is full or read-only: the problem shows on Status as
  **Optimizearr can't save its own state** (the alert is called "state not writable"; it is pushed) until it can write
  again. One service uses a state folder at a time: a second container on the same `/config` stops at start.

## Settings

Settings is a folding group in the sidebar (open on a Settings page, its tab marked), one link a section; the same
sections are a tab row on the page, each at its own `/settings?tab=` address (the
heading and the browser tab name the section, e.g. *Settings · Notifications*; `/settings` alone opens Libraries (the gear's tab), or
Login while the page has no password). Every save shows a confirm page first, passes the model check and keeps the old
file in `state/config-backups/`. A form drawn before another tab's save, a hand edit of the file or a change staged
on Changes is refused ("Something else changed these settings since you opened this page. Your changes weren't
saved: make them again."), so it can't undo them; the refusal comes back on the tab (and card) the form was on, with
a **Reload this tab** link (an Integrations or Rules card that comes back with what was typed still in its fields
says so instead: "They are still in the fields below: check them and press Save… again.", and has no Reload link,
which would drop them). Settings reads a hand edit as soon as you open it, so a page opened after the edit saves
at once. A save comes back where it was made: an Integrations or Rules card open (its result shown on the card too,
"Saved. Next: …" with the card's next step; a writer switch's save says no "Next:"), the Schedule fold whose job changed, a refused **Remove…** on its row;
the message links **Config backups**, and a confirm page's Cancel goes back to the same card. While a staged change
locks a form, "Off: …" is written beside its button (a locked **Remove…** opens its fold) and the banner names each
locked form (the Libraries tab's types form as "Library types", and the Add and Remove forms by name).

- **Pause all changes** (General; called Report only before 1.3.0): one switch that holds every writer at once, for
  troubleshooting. The config file and the logs still call it report only (`report_only`). While it is on, a
  banner shows on every page, jobs run as reports, the upgrade search stays paused, and every button that changes
  something is refused ("All changes are paused"), except Skip: a row's **Skip in upgrade search** (and Stop skipping)
  and To fix's **Skip the ticked for 30 days…** still work, because they only hide rows here and never write to an
  app; each job keeps its own setting. Alerts, checks that only read and Interactive Search (it asks your indexers) still run, and
  Radarr, Sonarr and your download clients go on with what they do by themselves. Turning it on is a plain save; turning
  writers back on is a red confirm with a tick box.
  - **Remind me on** (optional, 1.3.0): a day on which one notice says that all changes are still paused. The banner shows that day.
    The notice never turns a writer back on: that stays the red confirm. Without a day nothing changes.
- **Page width** (General): **Full width** lets long tables use a wide screen. It is a cookie for this browser only,
  a field of the General card (its one **Save general…** sets it; nothing goes into the config). The header's
  **Full width** button sets the same cookie from any page (not on a phone, where a page is one column).
- **Theme switch** (the header, beside Help): the button goes dark → light → follow the browser → **Settings'
  theme** → dark. Its icon shows the choice now (a moon, a sun, a half circle, or sliders for Settings' theme). It
  is a cookie for this browser only and works with script off; nothing goes into the config. Settings' theme clears
  the cookie, so this browser follows Settings → General's theme again (the theme for every browser without the
  cookie). It shows on phones too, and a viewer login can use it (and Full width) for their own browser.
- A tab with more than one Save says **Saves this card only** beside each: every card is its own form, so a Save
  sends that card's fields alone and leaves every other card's settings as saved (edits typed into another card and
  not saved are not kept). After a save the card says **Saved at 14:05**.
- **Ignored downloads** (Rules): one list, a line each (`hash: …`, `tag: …`, `category: …`, `tracker: …`,
  `client: …`). Queue cleaning never removes a match, and the torrent buttons and torrent jobs leave it out. Each
  feature's own exceptions still apply.
- **Schedule:** a job runs at a time, every so many hours or minutes (15 minutes at least; stored as hours), or on
  an advanced cron line (five fields: minute hour day-of-month month day-of-week, in the container's time zone;
  `service.jobs.<job>.cron`). Typing in one of these fields picks its button; without the page script, a save with a
  field changed beside a button that isn't picked is refused in words. A long field help sits behind a **?** beside the field; short help stays under it.
- **Keys:** a row for each key your config uses (Plex, Jellyfin, Emby, Tautulli, Seerr, each Bazarr, SABnzbd, NZBGet,
  qBittorrent, Transmission, Deluge, rTorrent, cross-seed, Unpackerr and each notification target's variable; with a
  static connection also Prowlarr and the arrs, named like *Radarr API key (library: radarr-4k)*). With the local
  connection the libraries share one row instead, folded (*N Radarr and Sonarr keys: read from each app's own settings
  on this server*; with ssh, *over ssh*): each key is read from Radarr's or Sonarr's own settings, so there is nothing
  to paste. Each row says where to find the key in its app (a gray line under its name); the variable it is saved
  under is under **More**. A download client's rows sit under one heading (qBittorrent: an API key, which only
  qBittorrent 5.2 or later with a key set uses, or its user name and password). Paste a key and press **Save and
  test**: it is saved in `secrets.json` next to the config (mode 0600), tested at once with one read, and never shown
  again. If the test fails and a key was working before, the working one is put back and the answer says so ("Not
  saved: … your old one is still in use"); with no key before, the new one stays and its row says the test failed.
  While another key test is running, Save and test saves nothing and says so; try again in a moment. The state says
  how the key last did: *saved · works (tested 2 h ago)* in green, *saved · not tested yet* in gray, *last test
  failed* in red with the test's words. A key a job read since its last test (and since it was saved) says so in
  green, by the job's name: *works (Apps check read it 1 h ago)* (the Apps check reads the libraries, Prowlarr and the
  download clients; the watch audit reads Tautulli). **Test** tries the saved key again. A key set on the container
  has no field: it wins over a saved key, so the row says where to change or clear it (Unraid: Docker → Optimizearr →
  Edit → its variable) and keeps only Test. A notification target's URL, token or user key has **Save** only: nothing
  is tested here, and Notifications → **Send test** sends one. An empty field is refused by the service's name. A
  saved key is used only with the address it was saved for (a notification target's, with that target), so changing a
  url means saving its key again. Each variable belongs to one library, app or notification target: a form that names
  one already in use is refused, with a free name suggested. A download client's user name and password are optional
  unless the client is known to ask for a login (the row says so). **Test** sits beside the key's state (it tests the
  saved key); **Remove…** is in the row's **More** fold and says which jobs and pages read the key before it goes (the
  cross-seed search and the Unpackerr wait too). *Saved keys nothing uses* lists leftovers with the app their name
  points to. Keys can be saved only once the page has a login. Each integration card on Settings → Integrations has
  the same field, state and Test for its own keys, and the answer comes back to the card; the qBittorrent, SABnzbd and
  NZBGet cards (and the other download clients') also show the Apps check's last word on them (*Answered 1 h ago* or
  *Last check failed*), and NZBGet's card has **Test the connection** as Transmission's, Deluge's and rTorrent's do.
- **Login:** the page password (set it, change it; with **No login on this network** it says so and asks for a new
  setup code; a change says *Password changed. Every other browser is logged
  out.*), **Forgot it?** (the steps below, folded), a **Sessions** section with **Log out everywhere…** (an amber confirm
  page first; it ends every session, this browser's too), [Password for me, home can
  look](#password-for-me-home-can-look) and the viewer login.
- **Libraries:** library addresses and, per library:
  - its **Address**: with a static connection the address field; with discovery the address the last Apps check
    read the library at, as text (**Found: http://… (at the last Apps check)**: the address the check's client read
    the API at, so it can lag an override just cleared until the next check; or *Not read yet: see Apps*), and the override field folded under **Use a
    different address** (open while one is set; blank uses the one found),
  - a **Mode** (see the table below; **What do these types do?** under it gives each type one *Pick this for* and one
    *What it changes* line; the same types as the wizard's step 3, with a gray **Suggested** pill for a 4K or anime
    library, never on a library saved as Read only unless the first start wrote it; on a 4K library plain Managed
    reads *Managed (1080p only, not for 4K)*, with the reason under it). Making a library **Read only** is saved at
    once (nothing to plan: its formats stay in the arr, and the writers stop using it at their next run). Any other
    type is staged on Changes to apply and takes effect with the next plan and Apply; the confirm lists what it adds
    in words. After **Save…** the message at the top says what changed for each library ("radarr: language guards
    off"), after the staged picks when the same save stages one. The first start's config and the wizard write the
    mode directly. While Leaving Soon is on and lists a library, its **Read only** is grayed ("not while Leaving Soon
    lists it"), with a line linking Leaving Soon's libraries on Settings → Rules: take it out there first (a save that
    tries is refused, said once: a library can't be both Read only and in Leaving Soon's libraries),
  - a **score_profiles** picker with a tick box for each quality profile the last Apps check read, with how many
    formats it scores (*54 formats scored*). A copy made for a style (*1080p · Keep*) sits under the profile it is a copy
    of, marked *copy made for Keep*. A copy of a ticked profile is scored with it, so it needs no tick.
    An amber line asks you to tick a copy only when the library uses it, it has no format scores yet, and its own
    profile isn't ticked although that profile carries scores. A profile that isn't ticked but already carries scores
    says it is still scored, and with what (scores, minimum, cutoff, language); in a Managed library a 4K profile says it
    is left alone when it isn't ticked, and warns when it is. On a Read only row the picker is grayed under *Used only if you make this
    library Managed* (what is ticked is kept). A library the Apps check hasn't read has a text field and *Not read
    yet: see Apps*,
  - a **language guards** tick box for Managed libraries, with one line under it on what it does,
  - **Styles: Keep, Efficient** tick boxes for a Managed library with a ladder that isn't 4K
    (`features.variants`; saved with the row, used at the next plan). Ticking one gives the library's title rows
    their Stage button. A Read only, 4K, anime or language-guards-only library says why it has none (every 4K
    library says "none on a 4K library", whatever its type). When the Lossless style is on (the setup wizard's What you want
    step sets it), the row says so. A type change
    away from Managed keeps the tick boxes saved, and the Save… confirm says so for each library that has styles on:
    they aren't built while it isn't Managed, and their profiles (and any title on one) stay in the arr.

  **Remove…** on a library takes it out of Optimizearr's config only. For a library that isn't Read only its confirm
  says its formats and scores stay in Radarr or Sonarr and keep working, and points to **Restore…** on Undo an apply
  for rolling them back first. It is offered once no other setting names the library; a Leaving Soon that is off
  doesn't hold it, and its entry for the library goes too.

  A library added from an archived appdata copy (a name starting `_archive`, possible on installs from 1.0.0) is marked
  **archived copy**; its **Remove…** takes it out.

  **Find libraries on this server** (a panel at the top of Add or remove a library, local or SSH connection) lists
  every arr in the appdata share, ticks the Radarr and Sonarr that answer and aren't libraries yet, and **Add
  ticked…** adds them Read only in one save, at most 20. Only a Radarr or Sonarr can be added; the other apps it finds (Lidarr,
  Prowlarr, Readarr, an archived copy) are listed apart under *Other apps found*, each with a link to where it is set
  up or shown (Apps, Indexers, Settings → Integrations). **Add one by hand** (a Radarr or Sonarr, Read only until you
  make it Managed, its key variable named for you; refused for a name another setting still holds, or a key variable
  another library or app uses) and **Remove a library** (refused while another setting still names it: a protected list,
  Leaving Soon's libraries, Bazarr's or sub-audit's libraries, the Apps check's skip list or 4K pairs, a media
  server's sections or watch-audit's rules: such a row shows "Off: still named in …" with a link to each place instead
  of the button; its confirm says what stops, and its Cancel or a refusal comes back to the row with the fold open)
  are folded below. Neither touches the arr. Above them, **Read only libraries: what may still reach them** (only
  when a Radarr or Sonarr library is Read only) has a row per Read only library with four tick boxes: **Renames**
  (`"rename": true`: the naming fix and Rename… may rename its files), **Quality label fix**
  (`quality_repair.rename_only_libraries`: To fix's Set to 1080p… and repair-quality; needs Renames), **Upgrade
  search** (`sweep.protected_libraries`: its missing and cutoff searches, and Your own scores where you set a number)
  and **Queue cleaning**
  (`queue_clean.protected_libraries`). Nothing is ticked unless you tick it. A save that ticks a new box is a red
  confirm naming each library and what it lets through, with a tick box; unticking is a plain save. A library made
  Managed since that a list still names gets a row with only its ticked boxes, to take it out. On a config the first
  start wrote, a banner at the top has **Start the jobs**, which ends the first-start quiet; libraries stay Read only and
  every writer keeps its own switch, off.
- **Schedule:** each fold with checks that only read that are on has **Run these now (N)**, which queues them (no confirm
  page; the jobs that change things never). Turn jobs and the upgrade search on or off and set their times. A job's
  **Change** fold also has its **time limit** in minutes (`service.jobs.<job>.timeout_min`, 1 to 1440; blank is the
  built-in limit, shown gray in the field): a run that takes longer is stopped and alerts. A job that ran out of time
  on Tasks links straight to this field. Each fold says how many of its jobs are on; Writers says how many of those
  can change your apps ("3 of 5 on · 2 can change your apps": Queue cleaning with its remove tick off only reports),
  and Needs an app first counts every job in it ("2 of 4 ticked: none run until the app is set up"; another fold with a
  ticked job whose app isn't set up says "3 running, 1 not running (app not set up)", the words its row uses). A
  torrent writer with no client yet says so, then points to the guide for finishing its config block. Turning on a job
  that writes on its own is a danger confirm; it lists every change in the same save (a job that only reads turned on with
  it too), puts the config keys the save changes in its Details fold (as the plain confirm does), and says everything
  not listed stays as it is (or, when the config file can't be read, that the other changes couldn't be listed). Both
  confirm kinds give the same undo (untick and save, or Config backups → Roll back…). The upgrade search's row, its
  turn-on confirm and Roll back…'s confirm when a backup turns it on say that it also repairs and renames recent
  imports it finds mislabeled, even with Repair imports off (`sweep.repair_imports: false` stops it, in a folded
  Config file block); the Repair imports row says so too. The Repair imports row and its turn-on confirm say in one
  sentence that it renames files, in every library that isn't Read only, and the row names those libraries.
  - A fold with a recommended job that is off says so by name ("1 recommended job off: Format and profile backup")
    and opens. Each row shows its last run (its result, linked to that run in the job's log) and its next run in one
    24-hour clock style ("next: Sun 07:40"); times are typed as HH:MM or HHMM, and under an hour reads in minutes ("every 15
    minutes"). The When column has one width in every fold and doesn't wrap.
  - Pause torrents for the mover, Pause torrents when space is low and Move finished torrents' category say **Not
    set up: does nothing yet** in gray, with a link to their section of
    [download-clients.md](download-clients.md), until their config block is finished (a torrent client's buttons on,
    the block turned on, with a `cache_map` for the mover and a rule for category moves); their keys stay in a
    folded Config file keys block, and they don't count as changing things. Without an Unraid connection the mover's job
    isn't listed until it is used (1.3.0). A job ticked for an app that isn't set
    up reads "Not running: only needed if you use …" in gray.
  - **Test failing indexers again** (1.2.2, under Writers, off) helps an upgrade search that waits because too many of a
    library's indexers failed. Turned on, it looks every 15 minutes and only reports. With its own box ticked too, it
    asks Radarr or Sonarr to test that library's indexers again, once Prowlarr is ready: at most once an hour, and
    after 3 tests in a row that didn't help it rests for 24 hours. Each test costs one request at each indexer, and
    one that fails again may be left alone for longer (3 hours instead of 1, say). It sends none in the upgrade search's
    quiet hours. It needs Prowlarr. The result is on Status and Upgrade search for a day, and on
    Activity and Indexers.
  - The upgrade search's row has **GB to keep free** (1.2.9: the search waits while a library's disk has less) and a field
    for each fix search (*Wrong audio language*, *4K HDR fix*, *Broken
    files*): searches a day, blank or 0 for off. Turning one on goes through the red confirm and its tick box;
    raising, lowering or turning one off is a plain save ([upgrade-search.md](upgrade-search.md)).
  - It also has two ticks per library, both off by default (1.2.9): **hold files with HDR** and **hold files with lossless
    sound**. Ticked, the upgrade search looks for no better file for the library's files with it.
  - Beside them, **Your own scores** (1.2.0; only with a library that keeps its own formats): a number for each such
    library with what the last search report counted, and searches a day. A new or raised number, and searches a day
    from off, go through the red confirm.
  - Three weekly reports that only read, off until ticked, Sundays, with Run now: **RSS load report** (results on
    Indexers → RSS load per library), **Blocklist report** (Queue → Blocklist, by reason) and **Removal regret
    report** (Queue → Removals you might regret). Before a first run, or with nothing to compare, each page says so.
  - A save says what it changed ("Saved: Format and profile backup: on; Apps check: every 12 hours."). A refused
    save comes back with what was typed, the field's group open and the reason beside the field ("Quiet hours: two
    times like 23:00-07:00, or leave it blank.").
- **Notifications:** notification targets with Send test, a badge per secret saying whether its value is saved (its
  variable's name on hover), **Add target…** whose confirm page asks for the URL and token (the names made for you,
  a name of your own in the form's **Advanced** fold),
  optional `token_env` for ntfy and `urls_env` for Apprise, and the built-in Gotify, Pushover, Telegram and Slack
  targets; a **Preview** (it only reads) of what the daily digest and the weekly report would send now (with no target
  yet it opens with "Nothing is sent yet: add a target above"; its digest lists what is still open one per line and
  wraps); a **What gets sent** list of every kind of message; the weekly report's day and time (it only reads); a **Delivery log**
  of each notification's target kind, alert key and HTTP status; and **Mute…** per alert key for 1, 7 or 30 days or
  until unmuted. See [notifications.md](notifications.md).
- **Integrations:** a card per block in three groups: Download clients (qBittorrent, Transmission, Deluge, rTorrent,
  SABnzbd, NZBGet; the three in the middle have **Test the connection** and are only read until their own **Turn …
  buttons on…**), Media servers (Plex, Jellyfin, Emby) and Other apps (Tautulli, Seerr, Bazarr, Prowlarr), then the
  **Webhooks**. Each card has a Set up / Not set up / Found on this server badge (a folder that didn't answer on its
  usual port reads **Folder found, no answer**), one line on what it is for, and Set up, Edit or Details opening its
  form (Details: an app found on this server that isn't set up yet). **Remove <app>…** is the card's last button,
  under its other ones. **Look for apps** finds them for you: it counts only the apps that answered and lists the
  folders that didn't apart, each linked to its card; an address read from an arr's own settings says **Suggested from
  Radarr's download client** (with a static connection, **Suggest from Radarr and Sonarr** asks only the arrs); see
  [integrations.md](integrations.md#media-servers-and-request-apps). Forms hold addresses, folders and timeouts, never
  a key: **Save…**'s confirm page asks for the key, token or password the card names (empty fields, never filled back)
  and saves it with the card, then tests it. The *names* of key variables are made for you; a name of your own (the
  **Name for its …** fields) sits in the card's closed **Advanced** fold. An empty field takes a setting back to its
  default. A number field shows its default in gray inside it when blank (*24 (default)*); no other field shows a gray
  example: the line under it gives the example ("e.g. http://192.168.1.10:8080") or what a blank means ("Blank:
  PROWLARR_API_KEY, made for you."), and number fields name their unit and what they change. Every yes/no field's
  default choice says whether it is on or off. Prowlarr read from its appdata folder (a local connection) says **Read
  from appdata** with **Details**, nothing to set, and its address folded under **Use a different address**. The forms
  never turn a writer on; the exceptions are each torrent client card's **Turn … buttons on…** (`qbit_writes.enabled`,
  `transmission.writes`, `deluge.writes`, `rtorrent.writes`), a red confirm with a tick box (**Turn off…** is one
  plain save). The Plex, Jellyfin and Emby cards start with **What this card is for** (the libraries check and the
  date fix, one line each), then the connection, **How does it log in?** (only the way the server really takes: a
  token for Plex, an API key for Jellyfin and Emby; the field for it under the choice and the variable's name in an
  **Advanced** fold), **Date fix: ready?** (five lines, each ✓ or ✗ with its one fix: the server answers, its login
  works, libraries chosen, a snapshot taken, the date fix on in Schedule) and **Libraries the date fix may change**:
  every library the server's last check listed, each with the Radarr or Sonarr library that feeds it, as tick boxes
  (the fed ones ticked while none is chosen), names it can't list typed in a fold, and **Save libraries…**. It doesn't
  need Leaving Soon, and turning the date fix on stays on Schedule ([integrations.md](integrations.md#plex)).
- **Rules:** queue cleaning rules and Leaving Soon rules, on the same label | field grid as the other cards, with
  short labels and the help under each field (Help links for Leaving Soon and Efficient). Saving here changes nothing
  in Radarr, Sonarr or any other app: queue rules sort the Queue page right away; removals and Leaving Soon act once
  their job is on (both jobs are linked). With no `queue_clean` block the Queue cleaning card reads **Defaults,
  removals off**: the defaults already sort the Queue page, and saving any one rule turns the Queue page's bulk Remove
  on. With the Schedule job's remove tick on it reads **Defaults, removals on** instead: the job removes by those
  defaults (it reads them when no block is saved). Leaving Soon rules end with **Libraries**: one row per library that
  isn't Read only, with its media server (Plex, Jellyfin or Emby; the only one you have is the default), its library
  there (the names the last media check read are suggested) and its two day rules; **Save libraries…** is a confirm
  page, and it adds the library to that server's **Libraries the date fix may change** when it isn't there. A media
  server card's **Libraries the date fix may change** is the same list (`sections`). The Queue cleaning rules card
  also has **Removing torrents from the client** (on by default, `queue_clean.remove_from_client`): **Keep files in
  the client…** is one plain save and keeps a removed torrent's files; **Turn removing from the client on…** is a red
  confirm, since removed torrents' files are deleted from then on. **Blocklisting slow torrents and searching again** (on
  by default, `queue_clean.slow_blocklist`) matters only with **Remove: slow** on; it has the same two buttons.
  **Removing imported fake episodes** (off, `queue_clean.remove_imported_fakes`, 1.3.0) is a red confirm to turn on
  ([Fake episodes](queue-cleaning.md#fake-episodes)), and so is **Removing torrents it had to leave behind** (off,
  `queue_clean.remove_left_behind`, 1.3.0; [Left behind in qBittorrent](queue-cleaning.md#left-behind-in-qbittorrent)). To fix
  lists each imported fake with **Remove this fake…**.
  Under **Files and checks** (1.0.5), cards with the
  limits that were config file keys before, each blank field showing its default, a **Defaults** pill until one is
  saved: **Quarantine rules** (most files a press, `quarantine.max_per_confirm`; how long files wait,
  `quarantine.expire_days`, 7 to 3650; and **Turn Empty expired… on…**, a red confirm, `quarantine.cleanup_enabled`),
  **Integrity scan** (files a run, time for one file, seconds decoded at the start and end, when a run stops, Lidarr's
  tracks; and **Turn Replace corrupt file… on…**, a red confirm, `integrity_scan.replace_corrupt`), **Deleted file
  check** (`detect_deletions.max_per_run`, 1 to 200), **Apps check** (`fleet.file_loss_alarm`, `fleet.failing_hours`),
  **Watch audit** (`watch_audit.unwatched_days`, `rewatch_plays`) and **Subtitle check** (`sub_audit.languages`, one a
  line; and **Turn the low score for these files on…**, a red confirm, `sub_audit.low_score_real_groups`, off by
  default). Turning a switch off is a plain save. Last, **Keep it fixed** (1.0.7): one switch per fix you accepted
  once (`keep_fixed.reject_blocklisted`, `prefer_torrent`, `date_fix_libraries`, `indexer_priorities`,
  `fake_4k_labels`, `audio_language`). **Turn on…** is a red confirm; the `keep-fixed` job (Settings → Schedule, daily
  at 04:20) then makes that fix again by itself where the same problem comes back, capped a run, and each switch shows
  its dry run under it (what it would change now, what it leaves alone and why). The two file switches (fake 4K
  labels, no audio in your language) fix the files there now too, oldest found first, at most 25 or 50 a run until
  done; their dry run and red confirm say how many ("6 files now, then new ones as they arrive; at most 25 a run").
  Prowlarr sets Reject Blocklisted Torrent Hashes on its own indexers at every sync, so that switch says to turn it
  on in Prowlarr, and Apps doesn't offer it for those: it has **Turn it on in Prowlarr…** instead. Apps' Turn it on… and Prefer torrent…, Indexers' Set the
  suggested priorities… and To fix's 4K HDR and Audio language bulk buttons have a **Keep it fixed** link to their switch.
- **General:** host names, theme (dark by default; Light or Auto follows the browser; its confirm names only what
  changed, "dark (default) → light"), **Connection** (static or local: each library's url and key, or your Unraid
  server's IP and the appdata folder, which show only under Local; one help line per option, linking Libraries and
  Keys; a refused save comes back with the method and what you typed kept and the reason at the field), **Folders**
  (`storage.path_map`: where the arrs' media folders are mounted in this container, one `arr path = path here` a line,
  each arr path once; File integrity scan, the storage walk and Quarantine need it; blank takes the folders out and
  keeps the block's other settings and `_` notes), and **Safety checks**: one row each for the upgrade search's cache,
  mover and parity checks, either **Check it, reading:** a path or **This server has none (the search won't wait for
  it)** (a red confirm names what stops being checked; the queue, disk, indexer and arr-health checks can't be skipped
  here; its own section, each row's "Now:" reading first, each row's box `#guard-cache`, `#guard-mover`,
  `#guard-parity`, where Setup's "Fix the mover check →" and Upgrade search's **Fix it →** land), and **Config backups**: first how
  many settings differ from their defaults, with **Show** for each one now and by default (read only; addresses, keys, folders,
  notification targets and libraries have no default, so they are left out), then the newest five backups, the rest
  under **Older** (below them the rank moves copies and, from 1.3.0, the copies of the
  style lists, whose **Roll back…** stages the difference on Changes): each
  backup's time and size and what replaced it, which leads the row with the file name small under it (the save's areas
  and count, "Before a save: Schedule, 2 changes", or "Before an Apply: ..." for the copy an Apply keeps when it puts
  a staged config live, kept in `state/config-backup-notes.json` and written once the new file is in place; older
  copies say not recorded), a redacted **Diff** against the live config in the page's names (the config path on hover,
  "not set" for a missing value; the open row is marked, with **Close** and **Roll back…** under the diff), and **Roll
  back…** (the older file has to pass the same check a save does first, the current file is backed up before it is
  replaced, and the Activity log records it; `secrets.json` is never rolled back). It works in safe mode too (a config
  refused at start: the page is up with nothing running), and the service restarts on the rolled-back file
  ([diagnostics.md](diagnostics.md#safe-mode-the-config-was-refused-at-start)). Roll back…'s confirm lists every
  change in words, in red when a mode, ladder, score or library changes (Check config then fails until a plan and
  Apply); a mode it sets takes effect at once. Below them, **Rank moves copies** lists each `rank-moves.json` copy an
  Apply kept, each with its own **Roll back…** (a confirm lists each group whose rank changes; off while changes are
  staged; then plan and Apply so the arrs get the old scores).
- **Import settings:** read another tool's settings file (Recyclarr, Configarr, Huntarr, Cleanuparr, Maintainerr and
  more), tick the parts you want, then **Stage these**; nothing changes until you plan and Apply. Once staged, the
  proposal says so and links **Staged on Changes →** instead of offering Stage these again (take it out on Changes
  to stage other parts). See [import.md](import.md).
- **Webhooks** (on Integrations): Radarr, Sonarr, Tautulli, Seerr, Jellyfin and Emby can call the page on an import,
  upgrade, rename, grab, health issue, Recently Added, new item, playback stop or request, so the matching checks run
  within minutes instead of at their next timer. Each source gets its own secret URL, shown once (Rotate makes a new
  one); the table's **Secret URL** column says whether it is made; the Activity log lists recent calls. A webhook only
  queues jobs: the ones that only read, and writers only if you already turned them on. **LAN only: never publish these URLs
  through a public tunnel (such as Cloudflare Tunnel) or a reverse proxy.** Setup per app:
  [integrations.md](integrations.md#webhooks).

| On the page (Libraries → Mode) | In the config | What Optimizearr does to the library |
|---|---|---|
| **Read only** | `"mode": "protect"` | No plan, apply or scheduled writer. The page's one-title buttons still work (Search, Grab, Remove…, Replace file…, Delete this copy…, the Apps fixes). Add `"rename": true` to allow the naming fix only |
| **Managed** | `"mode": "tiered"`, `"ladder": "standard"` (Radarr) or `"tv"` (Sonarr) | Writes the custom formats and scores of the full rank ladder into the profiles you tick, after you apply a plan |
| **Managed, own ladder** | `"mode": "ladder"` | The same, with a short list of groups of your own (for example a cartoons library). Set in the config file |
| **Language guards only** | `"mode": "addon"` | Leaves your formats alone and adds only the language blocks |
| **Managed (4K)** | `"mode": "addon"`, `"pack": "uhd"` | Leaves your formats, profiles and qualities alone and adds TRaSH's 2160p HDR / Dolby Vision / Atmos formats and scores, plus the language guards that suit it. Offered only on a 4K library (name says 4K/UHD/2160, a 2160p profile, or `"uhd": true`) |
| **Managed (anime)** | `"mode": "addon"`, `"pack": "anime"` | The same with TRaSH's anime formats (fansub tiers, versions, raws and dubs refused; dual audio and 10-bit allowed). On Sonarr, set each anime series' type to Anime |

Other places on the page:

- **Support bundle** (System → Tasks and logs → About and support, once the page has a login): a .zip for an issue report with
  the config (keys, passwords, host names, listed trackers and IPs replaced), versions, job results, the output of the last
  config check and of Edits in Radarr or Sonarr
  and the end of each log, all redacted. Library titles are taken out as far as the tool knows them, unless you tick the box; never `secrets.json` or a key.
  Read it before sharing.
- **For dashboards:** `/api/summary` (JSON) and `/metrics` (Prometheus); pages send an ETag, so a dashboard polling
  `/api/summary` gets a 304 when nothing changed. See [integrations.md](integrations.md).

## Buttons that act

Every button that reaches an arr needs a page password and the login (once, as in the arr apps). They are
rate-limited, journaled in `journals/actions-*.jsonl` and listed on the Activity log. They can't change a profile,
format or setting, or delete a title or more than one file; those stay behind plan → Apply. A button acts on one title,
except To fix's **… the ticked…** bulk buttons (a capped list of one-title commands, below). `arrtool.py act --do …`
is the same from a terminal. The full list, with each gate in code, is
[write-gates.md](write-gates.md).

Without a confirm page (they work on any library in the config, Read only ones too):

| Button | Where | What it does |
|---|---|---|
| **Interactive Search** and **Grab** | Title pages, Wanted, To fix, Upgrades | The arr's own release list for a title, season or episode, best first with languages and rejections; Grab takes one release from it |
| **Search now**, **Search season**, **Search episode**, **Rescan files** | Why not cards, Wanted, To fix, title pages | The arr's own search or refresh for one title, season or episode |
| **Search subtitles** | Title pages, To fix | Bazarr searches that title now |
| **Resume SABnzbd**, **Resume NZBGet** | To fix | Resumes a paused Usenet client |
| **Grab now** | Queue | Releases one download a delay profile holds |
| **Refresh in Plex** | Media servers, To fix | Plex rescans one item (no undo needed) |
| **Skip in upgrade search** (7, 30, 90 days or for good) / **Stop skipping** | Upgrades, Upgrade search, Why not, To fix, title pages | Only this tool's upgrade search state; refused while the search runs |
| **Hold again** | Why not, title pages (Diagnostics) | Ends **Allow an upgrade…**: the upgrade search's guards hold the title again (this tool's own state only) |

With a confirm page that says what will happen:

| Button | Where | What it does | Undo |
|---|---|---|---|
| **Monitor… / Unmonitor…** | Title pages, To fix | One title or season | The other button |
| **Remove…** / **Remove and blocklist…** | Queue | A queued download (a torrent from its client too, unless it shares files with another torrent; a Usenet download is only dropped from the arr's queue, SABnzbd keeps it); blocklisting searches again. A torrent's confirm is red with a tick box | None |
| **Remove from the queue, keep the torrent…** | Queue (torrents) | Only the arr's queue record; the torrent and its files stay in the client, nothing blocklisted, no search | None: Radarr/Sonarr may grab it again |
| **Replace file…** | To fix (broken files), title pages | Deletes one file through the arr, then searches again (a series: exactly the episodes that file held, monitored or not). When it can't be sure each one is searched for, it deletes nothing. The confirm page names what is searched, and says when the title isn't monitored, so nothing looks for it after that one search | The arr's Recycle Bin |
| **Delete this copy…** | Storage → Copies side by side (movies), duplicates | One file through the arr; the copy's title is then unmonitored there. The other libraries are read right before it: nothing is deleted when none has a copy now, one lists the same file, or one can't be read | The arr's Recycle Bin |
| **Import…** / **Force import…** | Queue | A needs-you or held download (above) | None |
| **Import this edition…** (1.3.0) | Queue, To fix (Lidarr) | One album: the edition Lidarr expects, then the import of its download in copy mode | None: in Lidarr, the old edition no longer counts the files |
| **Unblock…** | Queue | One blocklist entry (with **Unblock and search**) | None |
| **Allow an upgrade…** / **Allow upgrades for the ticked…** (1.1.1) | Why not, title pages (Diagnostics), To fix → Held by the upgrade search's guards | Lifts the guards that hold one title or season (hand-picked, score drift, compact collection; never the until score or a block-scored file) until its files change; amber, names the files. Only this tool's upgrade-search state | Hold again |
| **Let the upgrade search replace it…** / **these N…** / **the ticked…** | To fix → Audio language and Files far smaller than usual (a file with a legacy import label) | Gives each listed file the label `LEGACYREPLACE`, scored low, so the upgrade search downloads a new copy (nothing is deleted) | Undo this run… (Activity log → Undo) |
| **Give the real group…** / **Give the ticked their real group…** (1.3.0) | To fix → Legacy files with a known group, and Legacy files that score lower after a fix | Radarr/Sonarr stores the real release group of each listed file, then renames it so the name says it too. No search, no delete. A library's first press does one title | Undo this run… (Activity log → Undo) |
| **Let the upgrade search replace the dub…** / **these N dubs…** | To fix → Dubbed (a file with a real release group; off until Settings → Rules → Subtitle check → **Turn the low score for these files on…**) | The same label, for up to 50 files a press, after a dry run that lists each file and the release it came from | Undo this run… (Activity log → Undo) |
| **Let the upgrade search try another copy…** / **try other copies of these N…** | To fix → Foreign-language titles with no subtitle (the same switch), after **Search subtitles** | The same, with a stronger warning: no audio track and no subtitle in the file is in your language | Undo this run… (Activity log → Undo) |
| **Turn Leaving Soon on…** | Settings → Rules → Leaving Soon, and Leaving Soon's step 2 | Sets `leaving_soon.enabled` on; red confirm with a tick box. **Turn off…** is one plain save | Turn off… (or Roll back…) |
| **Rename…** | Mis-scored files | One title, or one season of a series, after listing the arr's own old → new names | Rename back in the arr |
| **Refresh in Jellyfin/Emby** (one press) | Media servers, To fix | One item | None: it only rescans |
| **Put the date back…** | Media servers, To fix | One item's date added (plex-addedat's or media-addedat's own rules, journaled) | Undo this run… |
| **Keep this copy** / **Hold out (this run only)** | Leaving Soon | Holds the title out in Leaving Soon's own state; **Keep this copy** also stages it as a Keep this copy entry (no Plex or arr call) | Unstage the staged entry |
| **Stage: Keep this copy** / **Stage: Efficient** / **Stage: style <name>** / **Stage: Standard** | Upgrade search give-ups, Upgrades, To fix, Why not, title pages, Leaving Soon (bulk: **Stage selected**, at most 50). A style and Standard: title pages; a style also To fix's bars and a held row's suggestion | Stages the title into `overlay.json`'s Keep or Efficient list, one of the library's own styles, or its Standard list (out of them), for libraries that aren't Read only and take that variant or define that style. The id comes from the last audit or an entry already in `overlay.json`, never from the page | Unstage on Changes to apply |

Other bulk buttons: **Hide selected for 30 days** and **Hide selected for good** on To fix (up to 200, the service's
own state only), the To fix bulk forms of the one-title commands above (**Search the ticked…**, **Search subtitles
for the ticked…**, **Rescan the ticked…**, **Refresh the ticked in Plex…**, **Unmonitor the ticked…**, **Skip the
ticked for 30 days…**: a blue confirm listing each command, the unmonitor and skip buttons behind the tick box *I
checked the list* (the searches, rescans and refreshes have none), 10 to 40 a press, the undo of each row's own
button; and **Monitor the ticked…**, the same with a red confirm, 25 a press,
undo Unmonitor the ticked…), and **Rename selected…** on Mis-scored files. **Select all on this
page** is a plain link (`?select_all=1`) that renders every
tick box ticked (on Mis-scored files, **Select all (N)** or **Select the first 10** of a library); it works with script off,
and with script on the ticks happen in place.

### Apps fix buttons

Some rows on **Apps** (and the matching To fix health rows) have a fix button, on any Radarr or Sonarr in the config
(Read only ones too; never Lidarr, Readarr or Whisparr). Each asks first on a confirm page that shows the exact
setting now → after (read from the app just then), changes that one field of that one record and nothing else (the
client compares every other field with what the app has), reads it back, and is journaled without the record (indexer
and app records carry keys and cookies). The confirm's table names each row's place in the app (**where in the
app**), and its button repeats the action (**Set Do not Prefer**, **Disable it**). **Changed from this page** lists
the last 7 days of them with **Undo…**, which writes the old value back the same way. When a newer Apps check finds
the old value again, the row says so (*Prowlarr's sync set it back*, or *something*) and has no Undo.

**Same fix in several libraries** (at the top of Apps): a fix whose button shows in two or more libraries gets one
row, the libraries each a tick box (all ticked; Read only ones say so), and **Apply to N libraries…**. Its confirm
page shows every library's setting now → after (and, for an indexer setting, the indexers in each), with a tick box to
leave any library out; it is the same color as the single button's. Each library is then sent the single button's own
command, one at a time, read again right before it is sent (a library already set is skipped and said), and journaled
on its own; one library's error doesn't stop the others, and the result lists each library's outcome. The apps test an indexer
before they save it: one that is refused is named with the app's reason, and the rest go on. Undo: each
library's **Undo…** under Changed from this page, or **Undo all from this press…** on the result page and in the box
(for 7 days). One fix a press, at most 20 libraries.

| Button | What it changes |
|---|---|
| **Retest** / **Retest all** | A failing Prowlarr indexer: Prowlarr's own test, one press (no setting changes) |
| **Retest indexers** | The arr's Test All, one press |
| **Disable…** | A failing, slow or never-grabbing Prowlarr indexer |
| **Set priority to 50 (lowest)…** (Apps and Indexers) | A slow indexer's priority, to 50: it loses ties, and no search gets faster |
| **Set the suggested priorities (N)…** (Indexers) | Each indexer's priority to the scorecard's suggestion (1..50), at most 20 |
| **Sync now…** | Prowlarr's Sync App Indexers, for an app that lacks indexers |
| **Turn it on…** | Reject Blocklisted Torrent Hashes on the arr's torrent indexers (on Prowlarr's own, until its next sync) |
| **Turn it on in Prowlarr…** | Prowlarr's own switch for that setting, for this library: it lasts, and Prowlarr passes it on |
| **Prefer torrent…** (or usenet) | A delay profile whose protocol has no client |
| **Set Do not Prefer…** | Propers and Repacks |
| **Set Only for Bulk Season Releases…** | Sonarr's Episode Title Required |

**Delete…** a Prowlarr indexer whose definition is gone has a red confirm page with a tick box the server checks too
(Prowlarr can't open or save it, so it can't be disabled first; no undo). **Stop checking…** has an amber confirm page
without a tick box (1.3.0), like Remove… on Settings → Libraries. It is for an unreachable library marked
`"archived": true` (or named `_archive…`), which takes it out of Optimizearr's own config
(the arr is not touched; while another setting still names the library, that setting is shown, linked, in place of
the button) with **Put it back…** as its undo while nothing else in the config changed. An upgrade until score
above what a profile's formats can reach has no button on a Managed library: the row says why and links to Changes to
apply. On a Read only library, or an add-on library whose thresholds don't set that score, **Set it to what the
formats reach…** sets that one number (Upgrade Until Custom Format Score) to the most the profile's formats can reach
together; **Changed from this page** has its Undo. **Point Prowlarr's proxy here…** (Indexers → Prowlarr indexer
health and the Apps Cloudflare card) changes only the Host of a FlareSolverr proxy in Prowlarr that points somewhere
other than this container's cache, after Prowlarr's own test passes; **Put the old host back…** undoes it.

## How the page behaves

- **Confirm pages** are a dialog with Cancel and the button: red where files are deleted, a release blocklisted or
  something removed for good (a bin on the header where files are deleted, a warning sign otherwise), amber (a
  warning sign) where the change can be put right again (Discard staged changes…, removing a saved key, a new
  webhook URL or viewer token, Log out everywhere…), and each says its undo. A tick box stays only on the deletes
  that can't be undone and the few confirms that always had one. A confirm has a plain head (no tab strip, whichever
  page opened it), and its Cancel goes back to that page (the setup wizard's Discard staged changes… back to the
  wizard). It names the item first (a queue removal: the release, its library and why it is listed), then What
  happens, What stays and Undo. Replace file… has **Interactive Search instead** beside Cancel, a link to the title
  page. On a phone the button is full width, Cancel under it.
- **After a button**, the page you come back to shows what happened in a banner at its top, and a button on a row
  further down comes back to that row with the table open. A slow button (Interactive Search, Grab, Import, Replace file…
  or Delete this copy…, removals from the Queue, the indexer tests, the torrent and quarantine buttons) shows a
  **Working…** page that checks every 3 seconds. Pressed again while it runs, it opens that page and sends nothing. If
  you left the page, the next page you open has one line with the result: a failure stays there until you open it
  (15 minutes at most).
- **After a stop.** A stop of the container waits up to 60 seconds for a button's work, if the container gets that long
  (on Unraid: Settings → Docker → Docker Stop Timeout, see [install.md](install.md#time-limits-and-stopping)). If it had
  to cut one off, Status names the button and its title for 3 days: look at the title in its app before you press again.
- **Tables** sort by clicking a column heading; the Queue and the Activity log have one-click filters; Interactive
  Search uses the arr apps' columns. Long sections fold: click a section's heading to close it, and a long table shows
  its first 20 rows with **Show N more** under it. Paged lists, confirm pages and forms are never folded.
- **Labels:** codec, quality, protocol and score labels are outlined; filled colors mean a status (green done,
  amber needs you, red act on it; blue is a note, gray is neutral: a Read only library, a plain wait, x264 bars, a
  rank score that differs from Standard is bold). Notes under a section are a lead line and a short list, with the longer tail
  folded under **More**; a form field's help sits under the field.
- **On a phone** (under 768 px) the main pages sit in a bar along the bottom: Status, To fix, Queue, Changes and
  **More**, each an icon over a short word with the sidebar's badge (To fix's is the menu's one number: broken now
  while there is one, else the problems). **More** opens the whole menu as a sheet over the bar (a tick box, so it
  works with no script; the keyboard reaches it after the four pages). Sticky bulk bars, save rows and toasts sit
  above the bar. **On a tablet** (768 to 1023 px) the same list is an icon rail down the left, and More opens the
  menu as a panel beside it. A wide table becomes one card per row, with its labels. A page's header actions get their own row
  under its name. To fix keeps its filter, plain answer, Review all, Check all again and sort behind one line
  (**Filter, sort and checks**; open while a filter is on), so the first screen shows rows. A row's buttons and its
  More share one line, a long label wrapping inside its button; sort and filter pills wrap instead of running off the
  edge. Latest imports (on Status and Upgrades) and the Tasks list are short rows, not a
  label for every value.
- **Empty lists** are one quiet dashed line that says so and, where there is one, the next step.
- **Long tables** (16 rows or more) keep their header row in view while they scroll on a wide screen, and Help's A–Z
  letters stay in view while the words scroll.
- **Keyboard:** every link, button, fold and field shows a ring when the keyboard reaches it, and changes on hover.
- **Works without JavaScript.** Settings, every button, every confirm and the login work with script off. The Trends
  chart across libraries needs it, and says so. From 1.1.0 most pages load the page's own small
  script (no third party, strict CSP), which makes them quicker. [What the page script adds](#what-the-page-script-adds)
  lists what it does.
- **Old addresses** keep working: /fleet, /scorecard, /plex, /why-not, /history, /activity-log,
  `/settings?tab=backups` and the old queue-cleaning and Leaving Soon cards on `/settings?tab=integrations` redirect,
  with their query, to Apps, Indexers, Media servers → Plex, Upgrade search, the Activity log, Settings → General →
  Config backups and Settings → Rules.
- To serve the page under a path on a reverse proxy (`service.url_base`), or to have About say when a newer release
  is out (`service.update_check`, off by default), see [integrations.md](integrations.md).
- **`service.exec_prefix`** is the text the page puts in front of the commands it shows you to copy. Outside a
  container it is empty. In the container it defaults to `docker exec -u <your user>:<your group> <container name>`.
  Set it when your container runs under another name or another way (`"exec_prefix": "docker exec -u 99:100 optimizearr"`).
  It may hold only letters, digits, spaces and `_ . : / @ = -`. It only changes the text shown. The page never runs it.
- **`service.ui_theme`** is the page's color theme when your browser has not chosen one: `"dark"` (the default),
  `"light"` or `"auto"` (follow the browser's setting). The switch in the header overrides it for that browser, and its
  "from Settings" choice returns to this value.

### What the page script adds

Everything you can do here also works without script, except the Trends chart across libraries: the same numbers are in
its table. The script never presses a button for you.

- **Drag to rank.** On the Ladder, open a row's **Move** and drag the rank (or a legacy label, or a rank of your own)
  by its grip to a new place. Dropping it stages the place it picked (between two x265 ranks: just above or just below, by name),
  the same request its Move button sends.
  - By keyboard: focus the grip, press Space to pick the row up, the arrow keys to move it, Space or Enter to drop it,
    Escape to put it back.
- **Jump to.** The header box lists matching pages and titles as you type, and Explain for a pasted release name.
  It knows every page and tab by name and by the words people use for it, the Settings places it can open (Report
  only, Quarantine, the safety checks, every other card, each integration), each setting by its own name ("grace period"
  opens that card at that field, 1.2.10), each Schedule row, and every rank and release group (each opens the Ladder's
  Groups tab with it typed in). The arrow keys pick, Enter opens; with only one page matching it is picked already.
  Enter with nothing picked, or typed faster than the list, opens Find for the text in the box. Find lists the matching
  pages and settings first, then the titles. Everyday words work too, and a page found by a word that isn't in its name
  shows that word (1.3.0). Ctrl+Enter (Cmd+Enter on a Mac) opens the picked page in a new tab.
- **Keys.** Keys do nothing while you type in a field. A key never presses a button.
  - Every page: `/` goes to the Find box, `u` to the newest message's Undo, `?` shows the keys.
  - To fix: `j` and `k` move between rows, also into a closed section, which opens. `o` or Enter opens the row's title,
    Ctrl+Enter or Cmd+Enter in a new tab, `e` opens Explain, `s` goes to the row's Search button, `h` goes to its
    Hide 30 days button. You press the button yourself.
  - A list's select: a mouse or touch pick opens its view at once. Stepping through it with the arrow keys or a letter
    waits for Enter, or for you to leave the select (1.3.0).
- **Live updates.** The sidebar's To fix count and the running pill refresh every 5 seconds while the tab is shown,
  and Running and queued and the Working page follow their jobs. When Optimizearr doesn't answer, a message says since
  when, with **Try again**; it goes once there is an answer. One slow answer is no reason yet, two in a row are. A login page
  in front of Optimizearr is no answer of its own (1.2.11).
  - When what a page shows has changed (a job finished, the queue or the config moved, a change was staged or unstaged
    in another tab), the page reloads itself, keeping its address, its place on the page, the sections you opened or
    closed and the control the keyboard was on. A tab in the background reloads when you come back to it.
    **Stop auto-refresh** beside the heading of a page that waits on a job stops that.
  - It doesn't reload while that would lose something of yours: a field you changed, a dialog, menu or pop-up that
    is open, a message with Undo, a button still sending, text you selected or the cursor in a text box. Then a quiet
    **Updated: reload** link shows beside the heading and beside the line that waits on the job, and the page reloads
    once that is over. A page that answered a form you sent only shows the link (reloading it would send the form
    again).
  - After **Check again** the page says **Checking…** beside its heading while that check waits or runs, and **Checked
    just now** for a minute once it worked, also when nothing changed (1.3.0).
  - A log on **Tasks and logs** adds its new lines as they are written (a log shown whole, not filtered).
- **In place.** These work without a page load, with a short message on the page and an Undo toast where there is
  an undo:
  - Hide and Show again, Hide selected and Stage selected, and Setup's Hide. A review card's buttons load the next card instead.
  - Run now, Run all and Check again (jobs that only read), and Stop upgrade search.
  - On the Ladder: ▲, ▼ and Move (`/changes/rank-place`, approved 2026-12-21, staging only).
  - The Changes staging buttons, and the theme and page width switches.
  - Search now of one title, season or episode.
  Anything that needs a confirm stays a form you press.
- **Long lists** (Space hogs, Upgrades' flagged titles) get a filter box from 30 rows. From 120 rows only the rows on
  screen are drawn. **Show every row** puts them all back, for the browser's own find.
- **Trends.** Point at a small chart, or use the arrow keys once it has focus, to read the value and day. The large
  chart above the table has a toggle for each measure and each library, and takes a tap, a slide and the arrow keys too.
- **Unsaved changes.** A Settings card with a changed field says **Not saved yet** by its Save button and on its closed
  line (1.3.0). Settings and the setup wizard ask before you leave with one.
- **Small things.** A Copy button follows each command, and Esc closes an open menu.

The formats and ladder map is a plain page, not script: **/wizard?map=1**, linked under Setup's checklist. Per library
it shows the formats it already has, what the plan would do with each (kept, updated, renamed, deleted, held), what
the ladder adds and which profiles get Upgrades Allowed. It only reads. Nothing is sent until you press Apply on
Changes.

## Login

**The page is locked until you choose how it is protected.** With no password and no `OPTIMIZEARR_TOKEN`, every page
shows only the choice, and the API and `/metrics` answer 401 (`/healthz` stays open). Scheduled jobs and webhooks keep
running. After an update from 1.1.4 or older with neither, do this at your first visit. A page with a password or token
works as before, except that a webhook that comes through a proxy is refused from 1.1.5 on.

Your choices, each needing the one-time setup code from the container's log:

- **Set a password** (recommended). Every page then asks for it (with `"token_for": "post"`, below, only the buttons
  do).
- **No login on this network.** Tick the box and press **Use no login**. Anyone on your network can then read every
  page, stage and discard changes, run jobs that only read, hide rows and stop the upgrade search. Setup, keys,
  settings, **Take a backup now**, Apply and every button that changes an app stay off until you set a password
  (Settings → Login). Jobs you turned on keep running.

Or set `OPTIMIZEARR_TOKEN` on the container and restart it: that is a login too.

**No login is not for use from outside.** It is meant for a direct connection from your own network (a private,
loopback or link-local address). A public address, a request through a proxy or a tunnel (a `trusted_proxy`, or any
proxy header), and a Tailscale address (`100.x` or `fd7a:…`) all get **This address needs a password**.

It can't see everything, so set a password if any of these can reach the page:

- a proxy or a tunnel that adds no header;
- a VPN or a Tailscale subnet route, which shows its own home address;
- Docker Desktop, OrbStack or rootless Docker, with a port forwarded from the internet. They can show every caller as
  Docker's own address. The page then goes by the address the request says it was opened at, and the caller writes
  that. Webhooks have only their secret there.

### Setting the first password

The setup code is printed in the container log at every start until you choose a login, so nobody else on the network
can claim the page first. The choice page, Settings → Login, the wizard's first step and System → Tasks and logs →
About and support say where it is the same way: on Unraid, **Docker → Optimizearr → Logs**, or the file
`/mnt/user/appdata/optimizearr/state/setup-code.txt`; with Docker Compose, `docker logs optimizearr`, or
`./optimizearr-config/state/setup-code.txt`. A code works once. System → Tasks and logs → About and support shows the
Unraid folder next to the `/config` paths on a local (Unraid) connection.

Once there is a password or token, every page, the API and `/metrics` need it:

- by `/login`: a cookie that lasts 30 days; a page opened before logging in is opened again after it (a path of this
  page only). A link clicked on another web site opens the page too: the login refreshes once, because the browser
  holds the cookie back on that first request;
- or by `Authorization: Bearer …` (scripts sending the header need no `Origin`). A bearer token alone reads pages and
  the API and can press Run now, Stop upgrade search and Hide; every other button (Apply, page commands, Settings, imports
  and every Changes POST) is same-origin only and needs the browser login.

`/healthz` stays open for the healthcheck. `"service": {"token_for": "post"}` protects only the actions and leaves the
pages readable by anyone who can reach them.

### Lost the password

The page reads `secrets.json` again on every request. With no password in it, the page is locked again until you choose
a login, with a new setup code.

1. Stop the container (Unraid: Docker → Optimizearr → Stop), so nothing writes the file while you edit it. Open
   `secrets.json` in the config folder (Unraid: `/mnt/user/appdata/optimizearr/secrets.json`) in a text editor.
2. Remove the whole `"page": {…}` entry, and the comma before or after it so the file is still valid JSON; leave every
   other line (your saved keys and the session entries). A file that can't be read locks the page instead of opening it; the login page then says so and why
   (not valid JSON, or an owner other than the container's user), as does service.log. `/healthz` says only that it can't
   be read.
3. Save the file and start the container.
4. Open the page: it is locked and asks for the setup code. It is in the container log (`docker logs optimizearr`, or the
   Unraid Docker tab → the container's **Logs**) and in `state/setup-code.txt`.
5. Enter the code and a new password.

After you lose `secrets.json` or put an older one back, press **Log out everywhere** (Settings → Login) once more, or
change the token: a login from before can count again.

The login page (**Lost your password?**), Settings → Login (**Forgot it?**) and System → Tasks and logs → About and support give these steps
with the full Unraid path. A viewer who lost the viewer password asks the owner, who sets a new one on Settings →
Login; the login page says so. There is no reset file: editing `secrets.json` is the one way back in.

Lost the token (`OPTIMIZEARR_TOKEN`)? Remove the variable from the container and restart it; with no password, the page
is then locked until you choose a login. About's **Lost the page
password?** fold follows the login the page has: these steps for a password, this sentence for `OPTIMIZEARR_TOKEN`,
and no fold when there is no login.

### A viewer login

For dashboards and for people who should only look, make a **viewer login** on Settings → Login: a viewer
password lets someone in your home look without changing anything, and a viewer token (shown once) is for Homepage,
Uptime Kuma or Prometheus. The tab leads with those uses; the headers (`Authorization: Bearer <token>` or
`X-Optimizearr-Token: <token>`) and paths are folded under More, and the page that shows a new token says the same and
links the docs. A viewer sees every page and API except Settings, with the buttons hidden, and every POST it sends is
refused, except the page-width and theme switches, which change only that browser's own cookie
([integrations.md](integrations.md#viewer-login)). **Remove…** uses the red confirm; **Rotate…** the amber
one (a new token is there at once). Either one stops every dashboard that uses the old token at once.

### Password for me, home can look

Off until you turn it on: Settings → Login → **Let home look…**, then the red confirm and its tick. Anyone who opens the
page straight from your home network can then look at every page except Settings, without a password. They see the
titles of every library, the logs and the addresses of your apps, but not who requested what: those names show only to
your login. A tag's name shows, also when it holds a person's name.
Changing anything still needs your password: **Log in** is at the top of each page. **Turn it off** is in the
same place.

The section says whether it can work here, and how the connection you are on would count. The page asks for the
login when it sees one of these:

- a public or Tailscale address, IPv6, or anything that shows a proxy or a tunnel;
- Docker's own address, an address that ends in .1 or .254 (where a router usually is), and the server itself. If a
  device of yours has such an address, log in on it or give it another;
- 192.168.65.x and 192.168.127.x, which Docker Desktop and Podman use for everyone;
- a page opened by a name such as `arr.example.com`. Use the server's address, or a home name such as `tower` or
  `tower.local`. Names that end in `.box` (`tower.fritz.box`) don't count, since anyone can buy one: use the address.

It does nothing on Docker Desktop, OrbStack, WSL, rootless Docker or Podman, and Kubernetes. They hide who calls, so
nobody would count as home.

**Don't use it when the page's port is forwarded to the internet, or when a proxy such as nginx or HAProxy, or a
tunnel, stands in front.** Strangers could then count as home: the page can't always see a proxy or a tunnel, or a
router that shows its own address
for forwarded traffic.

**Leave it off**, too, if strangers can come in by a VPN with a home address, another container on the server, Docker
Swarm's shared ports, or as guests. A guest network of its own counts as home as well, if it can reach the server.

While it is on, another web site can make a browser at home load a slow page here, which can keep a lookup busy for a
moment. It can't read the answer.

### Behind a reverse proxy or a host name

- **HTTPS:** examples for SWAG, Nginx Proxy Manager, Caddy and Traefik are in [https.md](https.md). The page has no
  HTTPS of its own. Settings → General shows one quiet line while the page is open over plain HTTP on a LAN address,
  because browsers turn some safeguards off there.
- Behind an HTTPS reverse proxy, set `"service": {"secure_cookies": true}` so the cookie gets the `Secure` flag (a
  `trusted_proxy` that sends `X-Forwarded-Proto: https` sets it too; the header from anyone else is ignored). When
  the page is reached through a reverse proxy without a token, the status page and `doctor` warn.
- Over HTTPS (and on localhost), browsers tell the page whether a person pressed a button. With
  `"service": {"fetch_metadata_gate": "enforce"}`, a confirm's final button that a script sent instead is refused.
  The default, `"report"`, only writes a line in the service log. Plain HTTP is never affected
  ([SECURITY.md](../SECURITY.md)). Safari (iPhone, iPad and Mac) doesn't send the header that says a person pressed
  (`Sec-Fetch-User`), so with `"enforce"` every confirm opened in Safari over HTTPS is refused. Other browsers on an iPhone
  use the same engine. If anyone confirms there, leave it on `"report"`.
- Over HTTPS (and on localhost), `"service": {"confirm_dialog": true}` opens a button's confirm in a box on the
  page instead of a new page. The confirm, its checks and its button are the same. It needs
  `"fetch_metadata_gate": "enforce"` too: the config check refuses it without. It is off by default until it
  has been checked in Chrome and Firefox. It isn't for Safari, for the same reason. Plain HTTP always gets the full confirm page.
- Open the page by the server's IP address. To use a host name instead (for example `tower.local`), list it in
  `service.allowed_hosts`. Other names get a 421, which stops another web page from reading it through DNS rebinding.
- `"service": {"bind": "127.0.0.1"}` (an IPv4 address) limits the page, and the Cloudflare cache on 8191 when it runs, to the host.

### Single sign-on behind Authentik or Authelia (ForwardAuth)

If the page sits behind a reverse proxy that already logs you in (Traefik, Caddy or nginx with Authentik or Authelia),
the proxy can vouch for you instead of the page's login. Keep the page password (or token) set: ForwardAuth is an
extra way to log in, and the page stays protected when reached directly. **Anyone the proxy vouches for is the
owner:** they can Apply, press the buttons and change Settings without the page password, so let the proxy admit only
you. Then add:

```json
"service": {"trusted_proxy": {"cidrs": ["172.18.0.5/32"], "header": "Remote-User"}}
```

- `cidrs`: the proxy's own address as the container sees it, as a `/32` (give the proxy a fixed address on its Docker
  network). Don't list the whole Docker network: Docker hands some connections to the page from the network's gateway
  (IPv6 connections to an IPv4-only container, connections from the host itself), and every other container on that
  network is inside it too, so any of them could send the header and act as you. The status page warns when a range is
  wider than one address. Only a request whose TCP peer is inside one of these and that carries the header (once, not
  empty) counts as logged in. `X-Forwarded-For` is never used to decide that. A CIDR wider than `/8` (IPv6 `/16`) is
  refused.
- `header`: the header the proxy sets to the user name after its check. **Authelia** sets `Remote-User`.
  **Authentik**'s proxy outpost sets `X-authentik-username`.
- The proxy must strip that header from incoming requests and set it only after a successful check (Authelia's and
  Authentik's ForwardAuth middlewares do: in Traefik list it under `authResponseHeaders`; in nginx use
  `auth_request_set` and `proxy_set_header`). Don't publish the page's port beyond the proxy: anything inside `cidrs`
  can claim any user.
- The header from any other address is ignored, so the LAN still has to log in. The status page warns when ForwardAuth
  is set but the page has no password or token.
- A proxy that doesn't log you in (Cloudflare Tunnel, a plain nginx): list it with `"header": null`. The page then
  only trusts its `X-Forwarded-For` (so a stranger's wrong passwords slow down only the stranger, not every login
  through the proxy) and `X-Forwarded-Proto`. The status page names an unlisted proxy it sees in front of a page with
  a login.

## Alerts

Set `notify.ntfy_url` (or `notify.targets` for Gotify, Pushover, Telegram, Slack, Apprise, Discord or a webhook; see
[notifications.md](notifications.md)). Alerts come in three levels:

- **High**, pushed at once: the config check failed, the queue cleaning safety stop, an unreadable config (queue
  removals and the upgrade search pause until it reads again), the upgrade search stopped on an error, a new Apps
  danger or health error, a job failing twice in a row, a disk forecast under 14 days (after free space jumps up, at the
  pace from before or since), a config refused at start, a service error, torrents that mover-pause or space-pause still
  holds stopped, a failed Apply from the page, and state not writable. Each opens a problem shown at the top of the
  status page. You get one notification, reminders after 24 h and 72 h, and a "resolved" notification when the check
  passes again.
- **Low**, sent quietly and at most once a day per kind: a new release group, a newly looping title, TRaSH or
  Dictionarry list changes, a job's first failure (a job that runs every hour and got no answer from an app, or couldn't
  read a library, says so only when it lasts: twice for the same reason, or three failed runs in a row), a safety
  check holding the upgrade search for over 12 hours (48 for a search limit, quiet hours or making room).
- **Digest**, one notification a day at `notify.digest_at` (08:00; `"off"`: none): edits in Radarr or Sonarr (drift), plus any low
  alert raised during `notify.quiet_hours`. A time inside quiet hours is sent as they end.

A weekly report is sent at `notify.weekly_at` (`"Sun 09:00"`). Old audits, plans, journals and backups are removed
after the nightly audit (`service.retention`). Of the backups, `backups_keep` (20) of the backup job's and as many of those an Apply or a
Restore took are kept, and always each library's newest one and its newest and oldest from before an Apply. Journals
stay at least 30 days because Undo reads them, and longer while a file they moved is still in the quarantine.
When the audit before isn't known, was more than 3 days ago or has a time
later than now, the clock may be wrong: nothing is removed until the next night (1.2.11). An audit you run less often, such
as weekly, cleans up from the fourth time on, so after the update to 1.2.11 nothing is removed for the first three or four. A Hide whose time is over by a clock
that ran ahead comes back when the clock is right again.

`notify.levels` moves a kind to another level (`{"drift found": "low"}`). The config check, the safety stop, the
config alert and state not writable always notify.

Schedules live in an optional `service` block (defaults shown in `config/instances.example.json`); times follow `TZ`.
