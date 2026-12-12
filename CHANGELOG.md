# Changelog

Versions follow [semantic versioning](https://semver.org) (see CONTRIBUTING.md): fixes bump the patch, features the
minor, and 2.0.0 is kept for a major update.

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
  for what saves, applies or changes something, grey for Back, Cancel and Not now.
- **Hide this row** shows as its own button on a To fix row whose only other action is one button.
- **What each type writes, said before Save.** Step 3 says what to pick each type for and, per library, which of its
  own formats (TRaSH, Recyclarr) Managed would replace and that Recyclarr must stop syncing it. Language guards only
  says its exact formats, scores and profiles (an already-scored profile gets them too), honours the Languages answer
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
