# Download clients

Optimizearr reads your download clients so the rest of the app can make safe decisions. [Queue
cleaning](queue-cleaning.md) knows which torrents are cross-seeded or hardlinked and leaves them seeding; the upgrade
search waits while SABnzbd or NZBGet is paused or can't be read; `torrent-audit` finds cross-seeds, unregistered and
orphaned torrents and share limits below a tracker's seed goal. It writes only through the opt-in torrent buttons
and jobs (off by default: `qbit_writes.enabled` for qBittorrent, `writes` in the Transmission, Deluge and rTorrent
blocks), each journaled before it is sent, most with an Undo ([safety.md](safety.md#every-undo)). SABnzbd and NZBGet
are only read.

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

qBittorrent, SABnzbd, Transmission, Deluge and rTorrent are tested against live servers (the torrent clients with
the [live tests](#live-tests): Transmission 4.1.4, Deluge 2.2.0, rTorrent 0.16.28, qBittorrent 5.3.1). Reading and
**Remove with files** were also checked once on Transmission 4.0.6. NZBGet has only been tested against made-up answers.
Before you let anything remove, read what the jobs that only read report: the **Queue** page (queue cleaning in report
mode), **To fix → Storage ideas** (`torrent-audit`) and **To fix** (`usenet-audit`). From a terminal: `torrent-audit`,
`queue-clean`, `usenet-audit`.

Add any of them on **Settings → Integrations → Download clients** (or let **Look for apps** find it, or the setup
wizard's apps step, which offers Transmission, Deluge and rTorrent when Radarr's or Sonarr's own download clients use
one). **Save…** asks on its confirm page for the login, if it has one (leave it blank if it doesn't); later, a new key or
password goes on its card or on Settings → Keys with **Save and test**. The Transmission,
Deluge and rTorrent cards take the address, `path_map`, `torrent_roots` and `timeout` (the login's variable names,
made for you, are in an **Advanced** fold);
their **Test the connection** reads the client's version, with or without a login (an `scgi://` rTorrent has none).
The card refuses what the config check would: an `scgi://` address without a port, or with a login. One of
each of these three. Each is only read until you turn its buttons on, on its card (see
[the torrent buttons in each client](#the-torrent-buttons-in-each-client)). The table is what each block holds.

| Block | Client | Used by | Login (names of environment variables) |
|---|---|---|---|
| `qbit` | qBittorrent WebUI API v2 | queue-clean, queue-review, fleet, torrent-audit | `api_key_env`, or `user_env` + `pass_env` |
| `transmission` | Transmission RPC | queue-clean, queue-review, fleet, torrent-audit | `user_env` + `pass_env` (HTTP Basic) |
| `deluge` | Deluge Web UI JSON-RPC | queue-clean, queue-review, fleet, torrent-audit | `pass_env` (the Web UI password) |
| `rtorrent` | rTorrent XML-RPC (`/RPC2` or `scgi://`) | queue-clean, queue-review, torrent-audit | `user_env` + `pass_env` for `/RPC2`; none for SCGI |
| `sab` | SABnzbd API | usenet-audit, the upgrade search's safety check | `api_key_env` |
| `nzbget` | NZBGet JSON-RPC | usenet-audit, the upgrade search's safety check | `user_env` + `pass_env` (ControlUsername/ControlPassword) |

`sab`, `nzbget` and `qbit` may each be several servers (a list of blocks, each with its own `name`): **Add
another…** on their card, see [integrations.md](integrations.md#several-servers-of-one-app). For qBittorrent every
server is read, cross-seeds are found across them, a torrent leaves its client only when it is in the server the arr's
download client points at, and each server other than `qbit` has its own buttons switch. Transmission, Deluge and
rTorrent stay one of each.

To edit the file by hand instead, the examples are `_transmission_example`, `_deluge_example`, `_rtorrent_example`
and `_nzbget_example` in `config/instances.example.json`. Passwords stay in the environment, or in the status page's Settings (saved keys);
the config holds only the variable names, one variable per secret (qBittorrent's user name and password can't share
its API key's variable). Each torrent block also takes `path_map` (the client's paths to the same
folders here, mounted read-only), `torrent_roots` and `timeout`. If you configure several torrent clients, they are
read together. If any one of them can't be read, the whole snapshot counts as unread and every torrent stays in
its client.

### `path_map`: the same folder, as each side sees it

Each key is a folder as the **client** (or Plex, or the arr) names it; each value is the same folder as **this
container** sees it, mounted read-only. One example: qBittorrent saves to `/data/torrents`, and Optimizearr's
container mounts the host's torrents folder at `/host/torrents`:

```json
"qbit":    {"url": "http://qbittorrent:8080", "api_key_env": "QBIT_API_KEY",
            "path_map": {"/data/torrents": "/host/torrents"}},
"sab":     {"url": "http://sabnzbd:8080", "api_key_env": "SAB_API_KEY",
            "path_map": {"/downloads": "/data/usenet"}},
"storage": {"path_map": {"/data": "/host/media"}, "torrent_roots": ["/host/media/torrents"]}
```

- `qbit` (and `transmission`, `deluge`, `rtorrent`): the client's save paths. Without it no torrent leaves the client,
  because a cross-seed can't be ruled out. While it is blank, the torrent check still reads the client's save paths
  (only reads) and matches them with the folders this container sees under `/host/media` (a finished torrent's own
  name is in one folder only; an arr's Remote Path Mapping through `storage.path_map` counts most) into
  `state/folder-detect.json`. The card then shows "These look like the same folder: use `/data = /host/media/torrents`?",
  filled in for its **Save…** (nothing is saved until you press it, and a set map is never replaced). A set line
  whose right side this container can't see is said to look wrong.
- `sab` and `nzbget`: their download folders, so those folders are always refused by every delete and move.
- `storage`: the arrs' root folders (the path the arr shows) to the same folders here, for storage-audit,
  integrity-scan and the quarantine.
- `plex`, `jellyfin` and `emby` map the other way: the media server's path to the arrs' path, e.g.
  `{"/media": "/data/media"}` (see [integrations.md](integrations.md)).

A longer key wins over a shorter one. A path that is under no key is treated as unknown, which keeps the torrent
in the client.

## Cross-seeds

A torrent leaves the client (`queue-clean --apply`, `queue-review --apply`) only when all of these are known:
the client says it is public, Prowlarr doesn't list its indexer as private, it met its seed target (not known when its
indexer was renamed or deleted since, so a finished one stays), and **its files are not shared with another torrent**.
They count as shared when:

- another torrent has the same content path, or one torrent's path is inside the other's;
- the same torrent is in two clients;
- another client reaches the same folder here under a second path (a folder mounted twice);
- one of its files is hardlinked to a file somewhere else in the torrent folders. Optimizearr walks the folders the
  clients save to (through `path_map`) and `torrent_roots`. It never walks the Usenet folders.
- a symlink anywhere in those torrent folders points into its files, or its own file or folder there is a symlink
  (cross-seed's `linkType: symlink`). A link that can't be read counts as shared;
- another library's queue (an HD and a 4K Radarr, say) still tracks the same download. If any library's queue
  can't be read, every torrent counts as shared.

A hardlink outside the torrent folders, such as the arr's import into the library, doesn't count.

If any of this can't be checked, the torrent stays in the client. That covers no `path_map` for its client, a
path outside the `path_map`, files that aren't readable here, a list of download clients in Radarr, Sonarr, Lidarr or
Readarr that couldn't be read, a torrent folder that couldn't be walked, a
torrent saved under a `usenet` folder that can't be read here, a torrent whose files, or some of them, are missing here (its disk or
mount may be away) and that has a file of the same size or whose file list couldn't be read (yet), any torrent
whose path isn't mapped, and more than 200,000 files. So **without a `path_map`, no torrent leaves the client**.
It still leaves the arr's queue. Only while such a file list isn't read yet does queue cleaning keep the row for its next run.

**A torrent client Optimizearr isn't told about.** When one of those apps lists a torrent client that isn't set up here,
every torrent stays in its client, because a torrent in the other one may use the same files. A client you turned off in the
app counts too: it may still seed. To let files go again, set that client up under Integrations, or delete it from the app's
Settings → Download Clients if you no longer use it. Give one client the same address (host, port and URL base) in every
app: at two addresses it looks like two clients.

**A torrent saved in a library folder** (in, or around, a root folder of any of those apps) always stays: its files are the
library's. Without `storage.path_map`, the app's path is compared with the client's own. If a root folder is the whole
share, correct it in the app (Settings → Media Management).

**Every app's queue has to be complete.** A torrent stays when an app's queue can't be read in full, when the app started
less than 5 minutes ago, while its health check says a download client can't be reached, or when all its download clients
are turned off: its queue is short then. The reason names the app. An app with no download client at all doesn't count.

**Files in a Usenet folder** always stay, also when a torrent client saved them there: any folder named `usenet`, and the
folders `sab.path_map` and `nzbget.path_map` point at. A map that names the whole share is fine
when the Usenet folder lies beside the torrents and is named `usenet`, or SABnzbd told `usenet-audit` where it is: then
only that folder counts. That is for one Usenet client: with two on shared folders, give each its own. Otherwise
everything under the map counts as Usenet, and the page says to set it to the client's own download folder.

Since 1.2.8 a map of NZBGet that names the whole share keeps every torrent under it, also with a folder named `usenet` beside
them. NZBGet's real folder isn't known: the call that tells it also tells its passwords, so Optimizearr never makes it. Set
`nzbget.path_map` to NZBGet's own download folder, and only that folder counts. If SABnzbd saves in another folder than the one named
`usenet`, set its map to that folder, or run `usenet-audit` once: without either, a torrent saved in SABnzbd's real folder can be deleted.

**Layouts that keep every torrent:** an app whose root folder is the whole share (`/data` or `/downloads` itself), and a
Usenet client's map that covers the torrents with no Usenet folder found beside them, or with a second Usenet client.

**cross-seed itself** (optional `cross_seed` block: `url`, `api_key_env`, `config_path`): `doctor` pings it and,
with `config_path` pointing at its `config.js`, takes only `linkType` and `linkDirs` from that file (never its
`apiKey` or tracker URLs). It warns when a link folder sits inside an arr root folder (the arr would see the
linked files), notes a link folder on another top folder than the root folders when `linkType` is hardlink, and
says that `reflink` copies are not tied to the original by the guard above (removing one leaves the other).
`cross_seed.trigger_after_upgrade` (off by default) lets the upgrade search ask cross-seed to search each torrent it
brought in; see [write-gates.md](write-gates.md#download-clients).

**Unpackerr** (optional `unpackerr` block; it only reads): with `url` (its web server, `webserver.metrics = true`,
port 5656) queue-clean reads `GET /metrics`; with `log_path` it reads the last queue line of its log. While Unpackerr
still has downloads waiting, queued or extracting, a download waiting to be unpacked keeps waiting past
`queue_clean.unpack_wait_hours`, up to `unpackerr.max_wait_hours` (72). When it can't be read, the timer alone
decides, as before.

A torrent kept in the client keeps its category unless `queue_clean.change_category` is on (off by default). With
it on, queue-clean and queue-review move it to the arr's post-import category, but never one whose files are shared
(or not known not to be) and never one with qBittorrent's Automatic Torrent Management on while the new category
saves somewhere else: qBittorrent would move its files, and a cross-seed using them would break. A new category can
also bring that category's share limits (qBittorrent 5.2+: Remove, or Remove with content). The page's Remove…
never changes a category.

## Torrent jobs and buttons

Each of these is off until you turn it on, and each needs the torrent client's buttons on too: Settings →
Integrations → qBittorrent → **Turn qBittorrent buttons on…** (a red confirm with a tick box; **Turn off…** is one
plain save; in the config, `qbit_writes.enabled`), or the same switch on the Transmission, Deluge or rTorrent card
(`"writes": true` in its block). The rest of `qbit_writes` (caps, seed goals, signals, category moves, mover and space
pause) is one policy for every torrent client. Their rows are on To fix → Storage ideas → *Torrent clients: torrents to tidy*. **Remove with files** sends the payload into the quarantine when that is on, so **Move back…** can bring the files back ([storage.md](storage.md#quarantine)); done-seeding torrents also show on Storage ideas' *stored twice* rows ([storage.md](storage.md#files-stored-twice)).

### The torrent buttons in each client

Turning a client's buttons on gives its torrents the same buttons and jobs as
qBittorrent's, with the same confirm pages, caps, checks and Undo, wherever the client's API can do the same thing.
A torrent in two clients at once is left alone.

| | qBittorrent | Transmission | Deluge | rTorrent |
|---|---|---|---|---|
| Remove (done seeding, unregistered) | yes | yes | yes | yes, unless an erase could delete files (ruTorrent's "delete data" set, or an erase handler it doesn't know) |
| Remove with files | yes | yes | yes | only with quarantine on (rTorrent can't delete files; the files go into the quarantine) |
| Recheck | yes | yes | yes | yes |
| Skip unwanted files + Undo | yes | yes | yes (Undo only while unfinished: a Deluge 2.2 bug) | yes |
| Tag by tracker, Tag obsolete, signal tags + Undo | yes | yes (labels; the first label and the arrs' own category label stay) | no tags | no tags |
| Seed without limit + Undo | yes | yes | ratio only | no per-torrent limits |
| Category moves + Undo | yes | no categories | yes (existing labels) | yes (existing ruTorrent labels) |
| Mover pause, space pause + Start the torrents paused for … | yes | yes | yes | yes (Stop = stop and close, as ruTorrent) |

Space pause reads free space from qBittorrent; with only the other clients, set `qbit_writes.space_pause.path`.

### Mover pause (Unraid)

Unraid's mover can't move a file a seeding torrent holds open, so seeding torrents keep their files on the cache. The
`mover-pause` job stops the seeding torrents whose files are on the cache shortly before the mover's scheduled start
and starts exactly those again once the mover is done, in every torrent client whose buttons are on. It is off until
all three are on: a torrent client's buttons (`qbit_writes.enabled` for qBittorrent, `writes` in the Transmission,
Deluge or rTorrent block), `qbit_writes.mover_pause.enabled` and Settings → Schedule → Pause torrents for the mover.

On the page (1.0.7): **Settings → Rules → Torrent jobs → Mover pause** edits the cache map, the lead time, the caps and
the schedule (a blank cache map is filled in from the torrent client's folders and the pools the container sees, and
each saved line says whether the container sees its folder), and **Turn mover pause on…** is a red confirm that shows
the job's dry run: which torrents it would stop at the mover's next start, and when that is. Space pause and category
moves have their own card, Turn … on… and dry run there too. If a mover user script (qbit_manage's `mover.py` in User Scripts, for
example) runs the mover itself, Unraid's own mover schedule may be weekly or off: set the schedule here to when the
mover really runs, and stop the script's own torrent pausing so the two don't fight.
The job looks every 15 minutes, so keep the lead time at 15 or more: with less, the mover can start between two looks. The
page warns about it, and the job's log says when a start passed without a look.

```json
"qbit_writes": {"enabled": true, "mover_pause": {
  "enabled": true,
  "cache_map": {"/data/torrents": "/mnt/cache/data/torrents"},
  "lead_minutes": 20, "max_per_run": 300, "max_pause_hours": 8}}
```

- `cache_map`: a torrent client's path (as the client shows it) → the same folder on the cache pool, as this container
  (or, with `ssh-discovery`, the server) sees it. A torrent counts as on the cache when its mapped path exists there.
  Empty: nothing is stopped.
- The mover's schedule comes from `schedule` (a five-field cron line) if set, else Unraid's own: over SSH with
  `ssh-discovery`, or with `local` from `connection.share_cfg`, the path of Unraid's `/boot/config/share.cfg`
  mounted read-only. If it can't be read, nothing is stopped.
- It only stops torrents seeding now (`uploading`, `stalledUP`), never a downloading, forced or queued one; at most
  `max_per_run` a run. Every hash goes into `state/mover-pause.json` and the action journal first.
- A stopped torrent past its seed goal is one Radarr, Sonarr or Lidarr removes, files and all, when the download
  client's Remove Completed is on. The goal is judged by the arrs' own rule for that client: qBittorrent's ratio,
  seeding-time or inactive-seeding limit (its own or the global one); Transmission's own or session ratio and idle
  limits; Deluge's stop-at-ratio settings. rTorrent's goal comes from seed settings the arr keeps to itself, so a
  finished rTorrent torrent always counts as "can't tell". A torrent at its goal, or one that can't be told, stays
  seeding unless every arr this tool finds is known to have Remove Completed off on its download clients of that
  kind. The run says how many it left seeding. qBittorrent's inactive-seeding limit goes on counting while a torrent is
  stopped: one that would reach it before the mover is done isn't stopped, and a held one is started again before it does.
- `cache_map` applies to every client's paths. A client none of whose seeding torrents falls under a `cache_map`
  folder gets a line in the run saying so; add its path (as that client shows it) to `cache_map`.
- After the mover's start, once the mover is idle (or after `max_pause_hours` whatever the mover says), it starts
  only those torrents, and only while their client still shows them as stopped. The client is asked only near the
  mover's start and while the job holds torrents, not all day. One being checked or in error stays on
  its list until it shows as stopped. A failed start, or one it can't start for `max_pause_hours`, is a high alert.
- `python3 arrtool.py mover-pause` (no `--apply`) prints what it would do. To fix → Storage ideas → Torrent clients: torrents to
  tidy → **Start the torrents paused for the mover…** starts everything it holds now.

### Seed without limit

To fix → Storage ideas → *Torrent clients: torrents to tidy* lists private torrents that a ratio, seeding-time or inactive-seeding limit (their own, or
qBittorrent's global one) will stop before it is met (in Transmission too; in Deluge the ratio only; see
[each client](#the-torrent-buttons-in-each-client)). **Seed without limit: N torrents…** sets all three to none, so a tracker's
minimum seeding time (hit and run) is met; you stop or remove the torrent yourself later. The inactive limit goes
too: left on "use the global" under a short global inactive limit, the arrs still count the torrent at its goal and
remove it. It never lowers a limit, and sends qBittorrent's share-limit action (5.2+) and share mode (5.3+) back as
they are.
It needs the client's buttons on (`qbit_writes.enabled` for qBittorrent, `writes` for the others; qBittorrent must be 4.6
or newer), and takes at most `qbit_writes.max_per_confirm` torrents a press.

Undo is narrower on purpose. With the old limits back, a torrent that reaches them stops, and an arr with Remove
Completed on then removes it with its files (a cross-seed sharing them loses them too). So Undo puts the limits back
only when every Radarr, Sonarr, Readarr and Lidarr this tool finds is known to have Remove Completed off, and the
old limits (inactive one included) wouldn't put the torrent at its goal now. Otherwise it leaves the torrent and says why: set the limits in
qBittorrent by hand if you want them.

### Scheduled tracker tags (qbit-tag)

The `qbit-tag` job does what the **Tag N torrents…** button on the *not tagged with their tracker* row does, on a
schedule: it adds `qbit_writes.tracker_tag_prefix` +
the tracker's host (never the URL or passkey) to each torrent that lacks it, newest first, at most
`qbit_writes.max_per_confirm` a run, in qBittorrent and Transmission (Deluge and rTorrent have no tags). It never
removes a tag. It is off, and only reports what it would tag until both switches are on (`qbit_writes.enabled` below,
or `writes` in the Transmission block). On the page the job's switch is its **write tick** on Settings → Schedule,
behind the Schedule's danger confirm; in the config:

```json
"qbit_writes": {"enabled": true},
"service": {"jobs": {"qbit-tag": {"enabled": true, "apply": true, "every_hours": 6}}}
```

Each run is one Undo on To fix → Storage ideas → Torrent clients: torrents to tidy ("Changed from this page: Tag by tracker"). It is held while the config
can't be read, and Run now never starts it. `python3 arrtool.py qbit-tag` prints what it would tag.

### Signal tags (qbit-signals)

The `qbit-signals` job tags torrents worth a look, in qBittorrent and Transmission, and changes nothing else. Its settings are in
`qbit_writes.signals`:

```json
"qbit_writes": {"enabled": true, "signals": {"dead_tag": "dead", "nohl_tag": "noHL", "tracker_error_tag": "issue",
                "checks": 3, "nohl_min_hours": 24}}
```

- **dead** (`dead_tag`): stalled with no seeders and under one full copy, or the tracker says unregistered, for
  `checks` (3) runs in a row; not while most of a tracker's torrents say unregistered at once (an outage). A run in
  which no torrent of the client has a peer or any speed (the internet or its VPN may be down, or its session is paused)
  counts no stalled torrent there: each keeps the count it had, and the job's log says why. Transmission doesn't say
  whether the peers have a full copy, so there only an unregistered torrent becomes dead; the log counts the others.
- **noHL** (`nohl_tag`): finished `nohl_min_hours` (24) ago or more, and no file has a link outside the torrent
  folders, so no library copy shares its space. A torrent whose finish time the client doesn't say is left alone, and
  the job's log says how many (`nohl_min_hours: 0` checks without the wait). `nohl_exclude_tags` and `nohl_categories` narrow it.
- **tracker error** (`tracker_error_tag`, "issue"): no tracker works, for `checks` runs.

qBittorrent 5.1 and newer names a torrent's tracker even when it fails. Torrents found that way (dead because
unregistered, or tracker error) are listed in the job's log and on To fix, and not tagged. qBittorrent 5.2 and newer says
itself which trackers fail; from an older version each run reads up to 300 idle torrents and the next run goes on with the
rest.

Report only until `service.jobs.qbit-signals.apply` (Settings → Schedule: its write tick, behind the danger confirm)
and a torrent client's buttons (`qbit_writes.enabled`, or `writes` in the Transmission block) are both on. `""` leaves a signal
out. Each run is one Undo on To fix.

### Category moves (qbit-category)

`qbit_writes.category_moves.rules` (`[{"from": "radarr", "to": "radarr-seeding"}]`, optional `min_hours` and
`trackers`) moves a finished torrent that no arr still has in its queue to another category, so it keeps seeding
outside the arr's, in qBittorrent, Deluge or rTorrent (their labels; Transmission has no categories). Never a torrent
whose files another torrent shares (or isn't known not to), never one whose Automatic Torrent Management would move
its files, never into a category (or label) the client doesn't have. rTorrent keeps no list of labels: it has one once
some torrent carries it. Undo puts a torrent's old label back there even when no torrent has it any more. A torrent waits `min_hours` (1) after it finished; when the client doesn't say when that was, it
stays, and the job's log says so (`min_hours: 0` moves without the wait). Rules that go in a circle (`radarr` to `seed`
and `seed` to `radarr`) move nothing until one of them is gone: the job and Schedule say so, and turning category moves on is refused. A new category
can bring that category's share limits (qBittorrent 5.2+). Report only until `category_moves.enabled`,
a torrent client's buttons (`qbit_writes.enabled`, or `writes` in its block) and `service.jobs.qbit-category.apply`
(Settings → Schedule: its write tick, behind the danger confirm); each run is one Undo on To fix.

On the page (1.3.0): **Settings → Rules → Torrent jobs → Category moves** has a row for each rule: from, to, and the hours to
wait. The names offered are the categories the last torrent check saw. A rule's `trackers` has no field: it stays as it is in
the config file. Without a rule there is no button to turn
category moves on, for it would move nothing. The red confirm to turn it on shows the dry run: what would move now, and why each other torrent stays.

### Pause torrents when space is low (space-pause)

`qbit_writes.space_pause` (`enabled`, `pause_below_gb` 50, `resume_above_gb` 100, optional `path`, `max_per_run`)
with `service.jobs.space-pause.enabled` (every 15 minutes): below the floor it stops the torrents downloading now
(never finished, forced or Usenet ones); above the resume level it starts exactly those again, and so does its next
run after you set `space_pause.enabled` back to false. One you started yourself meanwhile is yours: if you stop it again, it
stays stopped (once a run, every 15 minutes, has seen it running). It has to know how much room is left: one qBittorrent tells it.
The two limits and the folder are on **Settings → Rules → Torrent jobs → Space pause** (1.3.0).
With several, or with Transmission, Deluge or rTorrent alone, set `path` to the download folder as Optimizearr sees it;
until then it stops nothing, says so, and counts as not set up. Turning the job itself off leaves them stopped: To fix lists
what it holds, with **Start the torrents paused for low space…** to start them at once. SABnzbd and NZBGet are never touched. A
stop that got no answer is sent again at the next run while the torrent still downloads.

When the job didn't run for more than 7 days (it or the server was off), it starts nothing it held before that: you may not want
those downloads any more. Once space is back, a high alert says so, and **Start the torrents paused for low space…** on To fix
starts them. Mover pause has no such wait.

A start that fails is a high alert ("torrents still stopped"). If you turn the job off while that alert is up, it is
resolved once space-pause holds no torrent it stopped; until then it stays up and names the torrents it still holds.

## torrent-audit sections (report only)

- **CROSS-SEED:** groups of torrents that share files, and how (`same files`, `hardlinks`, `in two clients`).
- **UNREGISTERED:** none of the torrent's trackers work, and one of them says the torrent is gone. The match is
  case-insensitive and catches "unregistered", "not registered", "torrent not found", "infohash not found",
  "unknown torrent" and the rest of qbit_manage's list (`QB_UNREGISTERED`). Nothing is removed. Remove unregistered (a page button) waits `unregistered_wait_hours` (24) from the first time a torrent was seen unregistered (`state/qbit-unregistered-seen.json`), and holds a tracker's torrents while more than `unregistered_outage_share` (0.3) of its torrents (at least 3) say unregistered at once: To fix shows those as a likely tracker outage. A tracker that works again in between starts the wait over. A run reads at most 200 idle torrents' trackers (qBittorrent 5.2 and newer says which fail, so only those are read); the next run goes on with the rest, and the ones you press a button for are always read.
- **ORPHAN TORRENT:** no file of the torrent has a link outside the torrent folders, and no arr has it in its queue
  or history. The history is looked up by `downloadId`, at most 300 torrents a run.
- **UNTRACKED:** a torrent in an arr's category that no arr has in its queue or history.
- **SHARE LIMIT:** a client-wide ratio or seeding-time limit below an indexer's seed target. Radarr and Sonarr set
  a limit on each torrent they grab, so this matters for torrents added by hand or grabbed before the target was
  set. rTorrent's limits are not read.

A torrent whose history lookup fails, or whose files can't be read, is left out of these lists rather than
guessed at. Transmission names only the folder a torrent goes to once it is done, so its folder for unfinished torrents is
read from its settings and counts as in use. The cross-seed, orphan and untracked sections walk the folders, so they don't run during an Unraid
parity check.

## Protocol notes

- **qBittorrent:** `POST /api/v2/auth/login`. Before 5.2 a good login answers 200 `Ok.` with a `SID` cookie; from 5.2
  the cookie is `QBT_SID_<port>` and a good login may be a 204 with no body. The cookie is sent back under the name
  it came with. `Fails.` is a wrong password, and a login with no session cookie (a proxy dropping it) counts as
  failed; neither is retried.
- **Transmission:** POST JSON to `<url>/transmission/rpc`. The first answer is HTTP 409 with an
  `X-Transmission-Session-Id` header; the request is sent once more with that header. `isPrivate` counts only once
  the metadata is in (`metadataPercentComplete` 1). The category is the label Radarr's, Sonarr's or Lidarr's own
  Transmission client is set to use, wherever it is among the labels. Without one it is the first label, or else the
  last folder of `downloadDir` (the arrs put their category there as a subfolder). An ignored category matches any
  label. Before 4.1 a name like `Harbor: Two?` is `Harbor_ Two_` on disk: for such names the path comes from the
  torrent's own file list. A tracker's second address in the same tier is only a backup, so it doesn't count as a
  working tracker. A different tracker in the tier does, until it has answered itself.
- **Deluge:** POST JSON-RPC to `<url>/json`. `auth.login` returns a `_session_id` cookie, which goes with every
  later call. The torrent list comes from `web.update_ui`. The category is the Label plugin's `label`. The version is
  `daemon.get_version` (Deluge 2; `daemon.info` on 1.3). Deluge keeps only a torrent's latest tracker status, and
  libtorrent's retry message ("skipping tracker announce (unreachable)") replaces a tracker's "Unregistered torrent"
  until its next announce, so an unregistered Deluge torrent is seen only some of the time. A deleted payload keeps
  showing as Seeding until Deluge next reads the files. A torrent's name is only a label, so before files go with a
  torrent every Deluge torrent's file list is read (`core.get_torrents_status`), and what can't be told apart stays.
  In Error, Deluge says 100% whatever is there: what is left to download counts instead.
- **rTorrent:** XML-RPC, either through the web server's `/RPC2` (as ruTorrent and the arrs reach it) or straight
  to rTorrent's SCGI port (`scgi://host:port`). Ratios come back ×1000. The category is `d.custom1`, URL-decoded.
  Each torrent's trackers come in the same `d.multicall2` (a nested `t.multicall`), so its working tracker is named
  as qBittorrent names it. A stopped torrent whose files are gone ("Could not open file: No such file or directory",
  or a failed hash check) is `missingFiles`. File names start with a multi-file torrent's folder, as qBittorrent's do.
  rTorrent keeps no seeding time, so an indexer seed-time target keeps its torrents in the client.
- **Done seeding** (the buttons on To fix) goes by the rules Radarr and Sonarr use. Transmission: the torrent's own idle limit
  is its seeding time goal, for the apps write one there; when the indexer asks for longer, that counts. It isn't one when the
  indexer asks for a ratio alone, or when its goal isn't known: it couldn't be read, or
  the grab is more than 120 days old. The idle limit of the whole session is no goal.
  rTorrent: the indexer's seed settings, with the time since the torrent finished, only while it is seeding now.
  A goal or a time that isn't known keeps the torrent.
- **NZBGet:** POST JSON-RPC to `<url>/jsonrpc`. The queue and history are mapped onto SABnzbd's shape, so
  `usenet-audit` reports on both clients the same way. A download's id is the arrs' `drone` parameter, else its
  NZBID. If NZBGet is paused, or can't be read, the upgrade search waits (`sweep.sab_guard: false` turns that off).

## What "only reads" means in code

- Every reader class has an allowlist of read methods, and anything else raises `PermissionError` before a request
  goes out (the writes are separate writer classes, each with its own exact shapes: [write-gates.md](write-gates.md#download-clients)):
  - Transmission: `torrent-get`, `session-get` and `session-stats`.
  - `fleet` reads a few settings from Transmission (`session-get`) and Deluge (`core.get_config_values`) and lists
    the ones that trip the arrs on Apps: torrents added paused, Deluge removing a torrent at its ratio before
    import, unfinished files under their final names, a seed ratio under 1, Deluge's move-completed folder.
    It only reads. One Transmission and one Deluge: several are not supported, since their cross-seed checks and path
    maps assume one. (Several qBittorrents are: `fleet` checks each server against the arr download clients that
    point at it.)
  - Deluge: `auth.login`, `web.connected`, `web.update_ui`, `core.get_torrents_status`, `core.get_torrent_status`,
    `core.get_session_state` (the daemon's own list, so a list the web UI hasn't filled yet counts as not read), `core.get_config_values`, `daemon.get_version`, (Deluge 1.3) `daemon.info`, and the Label plugin's
    `label.get_labels` and `label.get_options`.
  - rTorrent: `system.client_version`, `system.api_version`, `d.multicall2`, `f.multicall`, `t.multicall`,
    `method.get` (only for `event.download.erased`) and `d.custom5` (one hash, read before each erase). The
    multicalls run whatever commands they are given, so each command string must also be one of a fixed list of
    getters (the nested tracker getter is one fixed string too). `d.erase=` and `execute=` can't be sent. One of
    the getters, `d.is_meta=`, marks a magnet still fetching its metadata (an rTorrent older than 0.9.7 without it
    is read without it), and `d.timestamp.finished=` says when it finished.
  - NZBGet: `version`, `status`, `listgroups` and `history`. `config` is never called, because its answer contains
    NZBGet's passwords.
- These RPCs all use POST. A redirected POST is refused, and so is a redirect to another host or from https to
  http (`_NoWriteRedirect`, the same handler qBittorrent and the arrs use).
- A refused login is never retried in the same run.
- Deluge's Web UI must already be connected to its daemon. Optimizearr never calls `web.connect`.

## Live tests

`tests/live` runs arrtool's readers, and the Transmission, Deluge and rTorrent writes, against real Transmission,
Deluge, rTorrent and qBittorrent in Docker, with a small tracker of its own. They are opt in and never run in the regular suite.

```bash
python3 tests/live/harness.py up        # make the test torrents, start the clients, load every torrent into each
OPTIMIZEARR_LIVE=1 python3 -m unittest discover -s tests/live -v
python3 tests/live/harness.py status    # what each client holds, through the readers
python3 tests/live/harness.py down      # stop them; rm -rf tests/live/.state starts over
```

- `docker-compose.yml` pins each image by tag and digest and binds every port to 127.0.0.1: Transmission 19091,
  Deluge 18112, rTorrent 18000 (`/RPC2`, Basic login) and 15000 (SCGI), qBittorrent 18080, the tracker 16969.
- The harness makes its torrents from seeded random bytes (a stdlib bencoder; the info hashes are the same on every
  machine): a single file, a season folder, a private torrent, a cross-seed pair sharing one payload, a payload
  hardlinked into a library folder, a dead tracker, an unregistered one (the tracker answers "Unregistered
  torrent"), and one whose file is taken away after it verified. Every client gets every torrent, complete, with
  its category or label.
- The test passwords are generated on the first `up` into `tests/live/.state/env` (0600, gitignored). They are
  test values for these containers only. One harness runs per machine: from a second clone or worktree, link the
  first one's `tests/live/.state` instead of running `up` (`status`, `up`, `down` and the tests refuse, and name the
  clone that owns the running containers).
- The tests check what queue-clean, queue-review, torrent-audit and the Apps page read: hash, name, state, progress,
  ratio, seeding time, category, tracker and its status, private flag, paths, files, share limits and the settings
  lint, through the readers, the config path (url and `*_env` variables) and `arrtool.py torrent-audit` itself.
- The harness adds the torrents, labels and a few settings. arrtool's readers still only read.
  `tests/live/test_live_writes.py` drives the Transmission, Deluge and rTorrent writes and their Undo through arrtool
  (the buttons' `act_qbit`, space-pause, the writers), each on scratch torrents of its own that it removes again,
  and checks that an off-shape call or a client whose switch is off sends nothing.
