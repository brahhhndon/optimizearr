# Integrations

Each app you connect makes another part of Optimizearr better. Tautulli, Plex, Jellyfin or Emby watch history puts
recently watched titles first in the [upgrade search](upgrade-search.md). Plex, Jellyfin and Emby keep an upgraded
file's original date added (so old movies don't jump into Recently Added), show what is playing now (the delete,
rename and date confirm pages warn when that title is playing), and host [Leaving Soon](leaving-soon.md). Seerr gives
every open request a plain reason. Bazarr gets a subtitle audit and a **Search subtitles** button. Then come status
URLs, webhooks and a reverse proxy. Notifications are in [notifications.md](notifications.md), download clients in
[download-clients.md](download-clients.md), and dashboards in [dashboards.md](dashboards.md).

**On this page:** [Media servers and request apps](#media-servers-and-request-apps) · [Plex](#plex) ·
[Jellyfin and Emby](#jellyfin-and-emby) · [Tautulli](#tautulli) · [Seerr](#seerr) · [Bazarr](#bazarr) ·
[Prowlarr](#prowlarr) · [Several servers of one app](#several-servers-of-one-app) ·
[Status URLs](#status-urls) · [Homepage](#homepage) · [Uptime Kuma](#uptime-kuma) ·
[Prometheus and Grafana](#prometheus-and-grafana) · [Notifications](notifications.md) ·
[With a page token](#with-a-page-token) · [Viewer login](#viewer-login) · [Webhooks](#webhooks) ·
[Downloads](#downloads-csv-and-json) · [Under a path on a reverse proxy](#under-a-path-on-a-reverse-proxy) ·
[Update check](#update-check-off-by-default)

## Media servers and request apps

**The easy way:** Settings → Integrations → **Look for apps** (local or SSH connection) finds Plex, Jellyfin, Emby,
Tautulli, Seerr, Bazarr, qBittorrent, Transmission, Deluge, rTorrent, SABnzbd and NZBGet on your server by their
appdata folder's name, the addresses your Radarr and Sonarr connections name (rTorrent only there), and their usual ports, without a key or a login. Press **Use this address** on a found app: its form
opens with the address filled in. **Save…** it: the confirm page asks for the app's key (a download client's login,
if it has one), so you paste it in the same step; it is saved and tested with the card, and the old config is kept.
You never pick a name for it (a name of your own goes in the card's **Advanced** fold). Later, a new key goes in the
key field on its card (or on Settings → Keys) with **Save and test**. The setup wizard's Apps step does the
same. With no server address set yet (Settings → General → Connection), Look for apps only reads the appdata folders
and says so.

**Other apps on this server** (1.0.7). Look for apps also finds apps that share Optimizearr's work, the same way (a
folder named like it, or an identifying GET on its usual port with no key): Byparr or FlareSolverr (port 8191; the
Cloudflare cache can sit in front of it), another Cloudflare cookie cache, Recyclarr, Configarr, Profilarr and Notifiarr
(they sync formats and profiles: keep a library they sync Read only here, or the two undo each other), Cleanuparr,
Huntarr and Decluttarr (run one upgrade search and one queue cleaner), Unpackerr and cross-seed. They get no card:
one line each says what Optimizearr does next to it. Recyclarr, Configarr, Decluttarr and Unpackerr are
found by their folder only. (Recyclarr 9 has a web page, on port 7982, but Optimizearr doesn't ask it.) Since 1.0.9 it
also knows NewtArr, NeutArr, Houndarr, Nudgarr, Rangarr, Upgradinatorr, Swaparr, qBitrr and qbit_manage, by their folder
only (no port is asked). One that would double a job
here is a **Recommendation:** line linking **Apps → Recommendations**, and the last answer is kept
(`state/apps-seen.json`: names, folders and addresses) so Recommendations can name the tool later.

**Suggested from Radarr's download client.** Radarr and Sonarr already know where your download clients are (Settings
→ Download Clients there). Look for apps only reads each one's host, port, SSL tick and URL base (never its user name
or password) from `GET /api/v3/downloadclient` and `/notification`, and marks what it found that way **Suggested from
Radarr's download client** (or Sonarr's, or "connections" for a media server). When the arr names a container
(`qbittorrent`) or `localhost`, this container may not reach it by that name, so both are tried with the app's
identifying GET (qBittorrent's `/api/v2/app/version`, and so on): the server address from Settings → General →
Connection (with a static connection, the host of the arr's own address), and the address as the arr names it. The
one that answers is offered; when only the translated one does, the card says what the arr calls it. With a static
connection nothing is looked around for: the wizard's Apps step and Settings → Integrations show **Suggest from
Radarr and Sonarr** instead, which asks only the arrs whose key is set. A card's key name is made for you; a name of your own sits in its closed **Advanced** fold, and left blank there it takes the name shown in it. Each variable belongs to one app, library or notification target: a card that names one already in use (or whose blank field would take one) is refused, with a free name to use instead. **Remove Plex…** (and so on) on a card takes
that app out of the config (a confirm page; the old file is kept).

**By hand:** copy the block from `config/instances.example.json` (`_plex_example`, `_tautulli_example`,
`_seerr_example`, `_bazarr_example`: rename each without the `_` and `_example`) or from
`config/examples/media-servers.json` (Jellyfin, Emby) into `instances.json`, and set the key as below.

Keys never go into the config. Each block names the variable that holds its key (`api_key_env`, or `token_env` for
Plex). Set that variable on the container, or save the key on Settings → Keys: it goes into `secrets.json` (mode
0600) and is never shown again. Optimizearr never reads a key from the app's own config files.

| App | What it unlocks | Writes |
|---|---|---|
| **Plex** | `plex-check` (arr files Plex doesn't have, old paths after a rename), Recently Added kept in order after upgrades (`plex-snapshot` / `plex-addedat`), Leaving Soon, Now playing, **Refresh in Plex** | Only plex-addedat (dates, off until you turn it on), Leaving Soon (its collection, off until you turn it on) and the one-item buttons |
| **Jellyfin**, **Emby** | The same as Plex (`media-check`, `media-snapshot` / `media-addedat`, Leaving Soon), plus watch history from the server itself | The same, each off until you turn it on |
| **Tautulli** | Watch history for every Plex user: the upgrade search searches recently watched titles first, `watch-audit` storage ideas, Leaving Soon's play rules | None |
| **Seerr** (Overseerr, Jellyseerr) | `requests-audit` (why each open request isn't there yet), `sweep.seerr_first`, Leaving Soon's request rules | Only Leaving Soon's **Clear in Seerr…** (a confirm page) |
| **Bazarr** | `sub-audit` (titles with no subtitle in your language, Bazarr's health), **Search subtitles** | Only Search subtitles (one title) |
| **Prowlarr** | Indexer health on **Apps** and **Indexers**, each arr's sync against Prowlarr, grabs followed to import per indexer, Prowlarr's query limit as an upgrade-search safety check, private indexers kept seeding | Only the Apps and Indexers fix buttons (**Retest** (one press), **Sync now…**, **Disable…**, **Set priority to 50 (lowest)…**, **Delete…** for an indexer whose definition is gone), all but Retest behind a confirm page |

### Plex

```json
"plex": {"url": "http://192.168.1.10:32400", "token_env": "PLEX_TOKEN", "path_map": {"/media": "/data/media"},
         "min_age_hours": 24, "sections": ["Movies", "TV Shows"]}
```

**The card.** Plex's card on Settings → Integrations (Jellyfin's and Emby's are the same) says first what it is
for: the **libraries check** (Plex sees the same files as Radarr and Sonarr: titles Plex is missing, old paths
after a rename, files Plex plays that no Radarr/Sonarr manages, lost watched marks; weekly, only reads) and the **date fix** (an upgrade or a re-import makes a title
jump to the top of Recently Added; the date fix puts its original date added back). Then come its connection
(Address, Folders, the check's wait), **How does it log in?** and the date fix.

- **How does it log in?** shows only the ways the server really takes. Plex: a token (`X-Plex-Token`), always; there
  is no user name and password login and no way in without one. Jellyfin and Emby: an API key, always (their **User**
  field only picks whose view is read). The token goes in the field under the choice (**Save and test**): it is saved
  in `secrets.json` and never shown again. The variable's name (`token_env`, default `PLEX_TOKEN`) is in the
  **Advanced** fold, with its own **Save…**, only for a secret you set on the container under another name. Copy the
  token from Plex Web (an item's Get Info → View XML, the `X-Plex-Token` in the address), never from Plex's own
  Preferences.xml.
- **Date fix: ready?** is a checklist, each line ✓ or ✗ with its one fix: Plex answers (the last Plex check read it,
  or the token's test reached it; else **check Plex now** or its log), the token works, libraries chosen, a snapshot
  of the dates taken (`plex-snapshot`; its nightly run off is said too), and the date fix on in Settings → Schedule.
  Turning it on stays there, behind its red confirm page: nothing on the card turns it on.
- **Libraries the date fix may change** (`sections`) lists every movie and TV library Plex had at its last check,
  each with the Radarr or Sonarr library that feeds it (its root folders are in that Plex library, after **Folders**),
  as tick boxes. While none is chosen, the fed ones come ticked; nothing is saved until you press **Save
  libraries…** (the confirm page; the old config is kept). A library the check couldn't list (or before the first
  check) is typed in the fold under the list. Before the first check, the card says so and links to **check Plex
  now** on Media servers → Plex. This list doesn't need Leaving Soon: Leaving Soon picks its own libraries (Settings
  → Rules → Leaving Soon), and a library it uses stays ticked here (Save libraries… refuses to untick it, since its
  collection lives there). Once a list is saved, a library a Radarr or Sonarr feeds that isn't ticked is offered on
  the card and as a To fix row ("Shows is fed by sonarr but not ticked: add it?"); it is never ticked for you. As an
  object, `{"Movies": ["radarr"], "TV Shows": ["sonarr"]}`, the list also names the
  libraries that feed each one; that form is changed in the config file.
- **`path_map`** (**Folders**): the folder Plex calls `/media`, as the arrs call it, when the two containers mount the
  media at different places. The check and the "fed by" labels use it. While it is blank, the card works it out from
  the last check (Plex's library folders against the arrs' root folders, matched by their common end, e.g.
  `/media/movies` and `/library/media/movies`): "These look like the same folder: use `/media = /library/media`?",
  filled in for the card's **Save…** to keep (nothing is saved until you press it). A set one is never replaced; one
  whose right side meets no Radarr or Sonarr root folder is said to look wrong. Jellyfin and Emby work the same way.
- With no library chosen, the card's pill says **Connected · libraries not picked** (amber); the snapshot and the date
  fix then read nothing and save nothing, and their run shows **needs setup** on Tasks and Media servers (never a
  green OK). Choosing libraries turns it into **probably fixed** until the next run. After a failed Apps check the
  pill reads **Set up · libraries not picked**. The libraries chosen don't change what the check compares: a library
  no Plex library covers is fixed by **Folders**; the check then says **nothing compared** (a gray pill, never a green
  OK) until one is covered.
- **Read watch history** (`watch_history`, on unless set to false): Leaving Soon asks Plex about its libraries on Jellyfin or
  Emby too, so a play there keeps a title. Turn it off when Plex is mostly off: Leaving Soon no longer waits for it, and a title
  watched only on Plex can be deleted. Plays that Tautulli has still count when the title has the same name there, but not
  those from before Tautulli was set up. A title playing on Plex right then is still not deleted, if Plex answers. A Leaving Soon library on Plex, the libraries check and
  the date fix still read Plex. Without Tautulli, the upgrade search also puts what Plex says was played in the last 90 days
  first (1.3.0; read every 6 hours, for the order only, and only the plays of the account the token belongs to). `watch-audit` then calls no title unwatched. Version 1.2.7 and older refuse a config with this key: turn it on again before you go back.
- `plex-check` runs weekly and only reads. The date fix (`plex-snapshot` nightly, `plex-addedat` hourly) is off until
  you turn both on on Settings → Schedule; run `plex-addedat --days 10` once by hand first and read its dry run. See
  [commands.md](commands.md#media-servers-and-leaving-soon).

### Jellyfin and Emby

Copy the `jellyfin` or `emby` block from `config/examples/media-servers.json`. The key goes in `JELLYFIN_API_KEY` /
`EMBY_API_KEY` (or Settings → Keys); create it in Jellyfin under Dashboard → API Keys, in Emby under Settings →
Advanced → API Keys. The card is laid out as Plex's (above): what it is for, **How does it log in?** (an API key
only), **Date fix: ready?** and **Libraries the date fix may change** (`sections`: every library the last Jellyfin or
Emby check listed, with what feeds it, as tick boxes). Those are the only libraries media-addedat and Leaving Soon
may change; as an object it also maps each library to your Radarr and Sonarr (edit that form in the config file). `path_map` works as for Plex. Watch history comes from each user's played state on
the server itself, for all the users the key can see (an administrator's key sees every user; disabled users are
left out; `"watch_history": false` turns it off for `watch-audit`, which then
calls no title unwatched; Leaving Soon still reads it for a library on this
server, but no longer for libraries on another one). The server keeps each user's last play of a title, not a log.

Everything Plex does works with Jellyfin and Emby, through their own fixed-shape gates
([write-gates.md](write-gates.md)): media-check, the date fix, Leaving Soon (its collection, delete after the grace
period, Undo), the per-user rules (each user's own played state instead of Tautulli), labels (their tags), playlists
(every user's) and other collections (the server's). Pick each library's server and library on Settings → Rules →
Leaving Soon; with only Jellyfin (or only Emby) set up, that is the default. One thing is Plex only: pinning the
Leaving Soon collection to Home (`plex_promote`). Jellyfin and Emby have no collection pinning this tool can set, so
the run and the Leaving Soon page say so.

### Tautulli

```json
"tautulli": {"url": "http://192.168.1.10:8181", "api_key_env": "TAUTULLI_API_KEY", "days": 365, "recent_days": 90}
```

The key is in Tautulli → Settings → Web Interface → API key. `days` is how much history to read and `recent_days`
what counts as recently watched. With it, the upgrade search searches titles watched in the last 90 days first and
never-watched ones last; only the order changes. Leaving Soon uses its plays for every user (without it, only Plex's
own `lastViewedAt` for the token's account). The play counts are cached hashed, never as titles or user names.

### Seerr

```json
"seerr": {"url": "http://192.168.1.10:5055", "api_key_env": "SEERR_API_KEY", "days": 60}
```

Seerr, Overseerr and Jellyseerr all work; the key is in Settings → General → API Key. `requests-audit` (daily) gives
one reason per open request on To fix: waiting for approval, Seerr's send failed, not in any arr, not monitored, the
arr has the file but the media server hasn't caught up, or the upgrade search's own Why not verdict.
A show with every aired episode on disk is only a note (1.1.3).
`"sweep": {"seerr_first": true}` puts approved, still-open requests first in the missing lane. Leaving Soon uses it for
`not_requested_within_days` and `keep_requested_by`.

### Bazarr

```json
"bazarr": {"name": "bazarr", "url": "http://192.168.1.10:6767", "api_key_env": "BAZARR_API_KEY",
           "instances": ["radarr", "sonarr"]}
```

The key is in Bazarr → Settings → General → API key; `instances` names the libraries this Bazarr serves. Several
Bazarrs (for example one for a Korean library) are a list of these blocks, each with its own name. `sub-audit`
(Sundays) lists titles whose audio is in none of your languages (`sub_audit.languages`, default English) and that have
no subtitle in one of them: in the file, known to Bazarr, or (1.1.3) as a file beside the video
(`<video name>.en.srt`, `.en.sdh.srt`, `.eng.ass`), read from the disk when Settings → General → **Folders** maps the
library's folder, with or without a Bazarr. Where neither can be read, the row says its subtitle files were not checked
and isn't counted. With one Bazarr, one Radarr and one Sonarr you may leave `instances` out: it is read as serving both
once its titles match theirs. The check also reports Bazarr's wanted counts, health issues, throttled providers and low subtitle scores.
`sub_audit.low_score_real_groups` (off by default; only its Settings button turns it on, behind a red confirm) lets
To fix's Dubbed and Subtitles rows give a file with a real release group the low score, so the upgrade search
replaces it ([write-gates.md](write-gates.md#give-a-file-with-a-real-release-group-a-low-score-to-fix--dubbed-foreign-language-and-audio-language-108)).
Bazarr's settings endpoint is never read (it holds provider passwords).

### Several servers of one app

**An app that checks host names.** Bazarr (from 1.6.3), Radarr, Sonarr and Prowlarr can have an Allowed Hosts list. Once
it is set, they refuse any address not on it, an IP address too: put the host Optimizearr uses for the app (the one in
its address here) on the list. SABnzbd may refuse a host name such as a container's (HTTP 403, "Hostname verification
failed"): use its IP address, or add the name to `host_whitelist` in SABnzbd (Config → Specials). While SABnzbd refuses,
the upgrade search waits. From 5.2, SABnzbd also refuses calls that come through a proxy it doesn't trust: add the proxy's
address to `xff_trusted_hosts` there, with `verify_xff_header` on.

Bazarr, SABnzbd and NZBGet may each be several servers: their card on Settings → Integrations has **Add another
Bazarr…** (SABnzbd…, NZBGet…). Its confirm page is a config save like any card's (the old file is kept under Config
backups, the config check runs first). The server already there keeps its address, its settings and its variable, so
its saved key keeps working; it is named after the block (`sab`), and the new one `sab2`, `sab3`, ... with its key in
`SAB2_API_KEY` (`BAZARR2_API_KEY`; NZBGet: `NZBGET2_USER` and `NZBGET2_PASSWORD`) unless you type other names. A
variable something else already reads is refused. At most six.

The card then has a row per server: its address, its folders (SABnzbd and NZBGet), and for Bazarr the libraries it
serves (tick boxes of your Radarr and Sonarr libraries) and its lowest good score; its key fields; **Test the
connection** for NZBGet; and **Remove this server…** (a list of one is fine; the last one goes with Remove
SABnzbd…). Settings → Keys has a row per server. In the config they are a list:

```json
"sab": [{"name": "sab", "url": "http://192.168.1.10:8080", "api_key_env": "SAB_API_KEY",
         "path_map": {"/downloads": "/mnt/user/data/usenet"}},
        {"name": "sab2", "url": "http://192.168.1.11:8080", "api_key_env": "SAB2_API_KEY",
         "path_map": {"/downloads": "/mnt/user/data/usenet2"}}]
```

Every check reads each server: `usenet-audit` reads each one and names it ("SABnzbd (sab2) is paused"), the upgrade
search waits while **any** of them is paused or can't be read, the Apps check has a row each, and every server's
folders are Usenet folders that nothing ever walks, moves, quarantines or deletes in. **Resume** on To fix names the
server it resumes. The setup wizard offers several Bazarrs; SABnzbd and NZBGet get their second server on the card.

**Several qBittorrents.** qBittorrent's card has **Add another qBittorrent…** too (once the first has an address): the
new server is `qbit2` with its login in `QBIT2_USER` and `QBIT2_PASSWORD`, and its row has its address, its
`path_map` (each server's own: `/data` in one is not `/data` in the other), its key fields, **Test the connection**,
its own buttons switch and **Remove this server…**. In the config the block is a list; a name is `qbit` or starts
with it (`qbit2`, `qbit-private`), and every server has its own `url`:

```json
"qbit": [{"name": "qbit", "url": "http://192.168.1.10:8080", "user_env": "QBIT_USER", "pass_env": "QBIT_PASSWORD",
          "path_map": {"/data": "/mnt/user/data/torrents"}},
         {"name": "qbit2", "url": "http://192.168.1.10:8081", "user_env": "QBIT2_USER", "pass_env": "QBIT2_PASSWORD",
          "path_map": {"/data": "/mnt/user/data/private"}}]
```

What changes with two or more:

- **Every server is read, or nothing is decided.** If any one can't be read, the whole snapshot counts as unread and
  every torrent stays in its client.
- **Cross-seeds across servers.** A torrent whose files another server's torrent also uses (the same hash, the same
  files through either server's `path_map`, one inside the other, or a hardlink) is a cross-seed: queue cleaning
  removes only the arr's queue record, and Remove with files is never offered for it.
- **The right server only.** Queue cleaning, queue review and the Queue page's Remove… take a torrent out of its
  client only when it is in the qBittorrent the arr's download client points at (matched by host and port). Found in
  another server, or a download client that matches none of them, it stays in the client and only the queue record
  goes.
- **Buttons per server.** The server named `qbit` keeps **Turn qBittorrent buttons on…** (`qbit_writes.enabled`);
  every other server has its own switch in its row (`"writes": true` on that server, off by default, turned on behind
  a danger confirm). A button acts only in the server its torrents are in, names it on its confirm page, and the
  per-confirm cap (`qbit_writes.max_per_confirm`) counts every server's torrents together. The journal records the
  server of each change; **Undo** goes back to that server and is refused if it has been removed from the config.
- **Mover pause and space pause** read every server and stop only in those whose buttons are on. A server removed
  while it has torrents held keeps them held (nothing new is stopped until they are started by hand or the server is
  back). Space pause with several qBittorrents needs `qbit_writes.space_pause.path` (one folder's free space: each
  server reports its own); without it nothing is stopped. Mover pause maps every server's paths onto the one cache
  folder list, so two servers that show different folders under the same path can't be told apart: give them
  distinct paths.
- The jobs (tag by tracker, signals, category moves) run in each server whose buttons are on, and the pages name
  the server ("qBittorrent (qbit2)") wherever a torrent is listed.

The other apps stay one each:

- **Plex, Jellyfin, Emby:** one media server per kind holds Leaving Soon's collection and the date fix for a library;
  two would write the same library's dates and collection twice.
- **Tautulli:** reads one Plex's watch history; a second would count the same plays twice.
- **Seerr:** one request list; two would put the same request first twice.
- **Prowlarr:** the indexer checks and buttons work on the one Prowlarr the arrs sync from.
- **Transmission, Deluge, rTorrent:** one of each; their buttons, cross-seed checks and pauses match torrents by
  hash in one client, and two of one kind sharing a download folder could remove each other's files. (qBittorrent may
  be several, above: its checks compare every server's torrents and files.)
- **cross-seed, Unpackerr, Cloudflare cache:** each is asked about one queue or cache; a second has nothing of its own
  to answer.

### Prowlarr

```json
"prowlarr": {"url": "http://192.168.1.10:9696", "api_key_env": "PROWLARR_API_KEY"}
```

Needed only with a `static` connection: `local` and `ssh-discovery` find Prowlarr's own config on the server (Look for
apps doesn't list it). With a static connection, set its address on **Settings → Integrations → Prowlarr** (or the
wizard's Apps step) and save `PROWLARR_API_KEY` on Settings → Keys; the key is in Prowlarr → Settings → General → API
Key. With it, **Indexers** shows each indexer's health and what it brought in, **Apps** lists the indexers an arr is
missing or still has after Prowlarr stopped syncing them, queue cleaning keeps torrents from indexers Prowlarr marks
private, and the upgrade search waits while an indexer nears its query limit (`sweep.prowlarr_budget`). The fix
buttons are the only writes, each a confirm page, journaled, and undone from Apps → Changed from this page where an
undo exists ([write-gates.md](write-gates.md#apps-fix-buttons)).

## Status URLs

These URLs only read. They read files the service has already written, so polling them never calls Radarr or
Sonarr. Use the server's IP address in these URLs, or list the host name you use in `service.allowed_hosts`; other
names get a 421.

| URL | What it returns |
|---|---|
| `/healthz` | 200 while the scheduler is alive and the config reads; 503 otherwise, with a short fixed sentence and no details, because it needs no login: the config can't be read, safe mode ([diagnostics.md](diagnostics.md#safe-mode-the-config-was-refused-at-start)), or how long the scheduler has not ticked. The exact error is on the page and in service.log |
| `/healthz?live=1` | liveness only: 200 while the scheduler ticks, even if a config edit can't be read (the body says that it can't, not why); Kubernetes' liveness probe uses it, so a bad edit doesn't restart the pod |
| `/version` | only the version, `{"version": "1.3.1"}`, with no login, also before one is chosen. It answers only a direct request from your own network (another container on the server counts). A public or Tailscale address, a proxy or a tunnel gets the same answer as for an unknown address |
| `/api/summary` | flat JSON: `ok`, `say` (the numbers in a sentence), `verify_age_h`, `sweep_state`, `searches_today`, `misscored`, `queue_needs_you`, `upgrades_7d`, `saved_gb_30d`, `x265_pct`, `cutoff_unmet`, `open_alerts`, `open_problems` (ids) and `open_problems_text` (the same in words), `to_fix`, `to_fix_old`, `to_fix_by_area`, `failing_jobs` and `failing_jobs_text`, `libraries[]`, `not_checked` (the Read only libraries the audit doesn't score), `not_counted` (since 1.3.1: the libraries a total leaves out because they weren't read, by the total's name: [dashboards.md](dashboards.md)) |
| `/metrics` | Prometheus text format, `optimizearr_` prefix |
| `/api/metrics` | the audit history as JSON lines (one line per library per audit) |
| `/api/status` | everything the status page shows |
| `/api/fix` | the To fix list: `counts` by area and every `item` (`id`, `area`, `library`, `what`, `detail`, `fix`, `cmd`, `ignored`, `new`) |
| `/api/scorecard` | the indexer and release-group scorecard (`indexers[]`, `groups[]`, `lq_candidates[]`) |
| `/api/weekly` | the weekly report as JSON (`week`, `at`, `headline`, `x265_pct`, `x265_pct_4w`, `libraries`, `not_checked` (the Read only libraries the audit doesn't score), `needs_you`, `needs_areas`, `to_fix`, `robots`, `upgrades`, `saved_7d`) |

`ok` is true when verify passed in the last 48 hours and no job is failing. An open high alert (an app that is down, a
disk nearly full) doesn't change it: those are in `open_problems`, so a check for "all is well" reads both.

## Homepage

More recipes, with Home Assistant and Homarr and every field of `/api/summary`, are in [dashboards.md](dashboards.md).
A block widget with the headline numbers. The icon is the app's own: the container serves it at `/icon.png` (and
`/favicon.svg`), with no login needed.

`/api/*` and `/metrics` need a token, or they answer 401: make a **viewer token** ([Viewer login](#viewer-login)) and put
it where the examples say `<viewer token>`. With **No login on this network** a dashboard at home that asks the page
directly needs none: leave those lines out. With [home can look](status-page.md#password-for-me-home-can-look) use the
token: a dashboard on the same server often doesn't count as home.

```yaml
- optimizearr:
    href: http://192.168.1.10:8484
    icon: http://192.168.1.10:8484/icon.png
    widget:
      type: customapi
      url: http://192.168.1.10:8484/api/summary
      headers:
        Authorization: Bearer <viewer token>
      refreshInterval: 60000
      mappings:
        - field: x265_pct
          label: x265
          format: percent
        - field: misscored
          label: Mis-scored
          format: number
        - field: upgrades_7d
          label: Upgrades (7d)
          format: number
        - field: queue_needs_you
          label: Needs you
          format: number
```

One row per library:

```yaml
      display: dynamic-list
      mappings:
        items: libraries
        name: name
        label: x265_pct
```

## Uptime Kuma

- **Is the service alive:** an HTTP(s) monitor on `http://192.168.1.10:8484/healthz`, every 60 s.
- **Is everything fine:** an HTTP(s) – Json Query monitor on `/api/summary`. Set the query to
  `ok and $count(open_problems) = 0` and the expected value to `true`. It goes down when verify is older than 48 hours, a
  job keeps failing or a high alert is open.
  Under **HTTP Options → Headers** add `{"Authorization": "Bearer <viewer token>"}`.

## Prometheus and Grafana

```yaml
scrape_configs:
  - job_name: optimizearr
    scrape_interval: 5m          # the numbers change after each job, not every second
    authorization:
      credentials: <viewer token>
    static_configs:
      - targets: ["192.168.1.10:8484"]
```

Metrics:

- `optimizearr_to_fix{area}`: items on the To fix page;
- `optimizearr_up`, `optimizearr_verify_age_hours`, `optimizearr_searches_24h`, `optimizearr_queue_needs_you`, `optimizearr_upgrades_7d`, `optimizearr_space_saved_30d_bytes`, `optimizearr_free_change_30d_bytes`, `optimizearr_recycle_bins_bytes`, `optimizearr_open_alerts`, `optimizearr_open_problems`;
- per `library`: `files`, `x265_ratio` (0–1), `misscored`, `cutoff_unmet`, `free_bytes` (to the byte), `disk_days_left` (at the last 30 days' rate, or the rate around a jump up in free space; absent while the disk isn't filling, or before a week of nightly audits), `disk_days_left_early` (the early estimate, only while it is under `notify.disk_days` and the shorter one);
- per job (the label is `job`; Prometheus stores it as `exported_job`, because the scrape job's own `job` label wins):
  `job_last_rc`, `job_fails` (1 when its last run failed, as the page counts it), `job_last_run_timestamp_seconds`;
- `optimizearr_info{version}`: always 1, the version in its label.
- A number whose check has never run has no line (since 1.3.0; it was 0 before). `optimizearr_job_last_run_timestamp_seconds{job}`
  says how old a number is.

Labels never carry titles or group names.

A ready dashboard is in `deploy/grafana/optimizearr-dashboard.json` (Dashboards → New → Import, then pick your Prometheus data source).

Alert rules to start from (Prometheus `rule_files`):

```yaml
groups:
  - name: optimizearr
    rules:
      - alert: OptimizearrDown       # a 401 (no token, or an old one) looks the same as down: check /healthz first
        expr: up{job="optimizearr"} == 0 or optimizearr_up == 0
        for: 30m
      - alert: OptimizearrOpenProblem      # a high alert not resolved yet: an app that is down, a disk nearly full
        expr: optimizearr_open_problems > 0
        for: 30m
        annotations: {summary: "Optimizearr: {{ $value }} open, see To fix on its page"}
      - alert: OptimizearrJobFailing
        expr: optimizearr_job_fails == 1
        for: 2h
        annotations: {summary: "Optimizearr job {{ $labels.exported_job }} failed its last run"}
      - alert: OptimizearrDiskFillingUp
        expr: optimizearr_disk_days_left < 30
        for: 6h
        annotations: {summary: "{{ $labels.library }}: about {{ $value | humanize }} days of space left"}
      - alert: OptimizearrVerifyStale
        expr: optimizearr_verify_age_hours > 48
        for: 1h
```

## Notifications

Push notifications (ntfy, Discord, Slack, Telegram, Pushover, Gotify, Apprise, webhooks), their levels, quiet hours,
the digest, the household Leaving Soon target and the delivery log moved to [notifications.md](notifications.md).

## With a page token

Until you [choose a login](status-page.md#login) these answer 401; with **No login on this network** a direct request
from your LAN needs no token. Once the page has a password or `OPTIMIZEARR_TOKEN`, dashboards and Prometheus need a
token too (`service.token_for` is `"all"` by default): send `Authorization: Bearer <token>`, the owner's or a viewer
login token (Prometheus: `authorization: {credentials: <token>}` in the scrape config). `/healthz` never needs it.
With `"token_for": "post"`, only actions need a login and these read endpoints stay open to anyone who can reach the
page.

## Viewer login

Rather than hand your own token or password to a dashboard, make a **viewer token** on Settings → Login →
Viewer login (**Make a token…**, after a confirm page; the page needs a password or `OPTIMIZEARR_TOKEN` first).
It is shown once, when it is made; `secrets.json` keeps only its hash. Send it the same way (`Authorization: Bearer
<viewer token>`, or `X-Optimizearr-Token`) from Homepage, Uptime Kuma or Prometheus. It reads every page except Settings, and it reads `/api/*`
and `/metrics`; every POST it sends gets 403, except `/ui/width` and `/ui/theme`, which change only that browser's own cookie. **Rotate…** makes a new one and the old one
stops at once (an amber confirm: the new one is there at once); **Remove…** ends it (the red confirm). Both stop
every dashboard using the old token. Beside the token, Settings shows the day it was made and the day it was last
used (noted from 1.3.0 on, the day only), so you can see whether anything still reads with it before you remove it.

For people, **Set a password…** there adds a viewer password: logging in with it at `/login` shows every page except
Settings with the buttons hidden, and the page refuses any write from that login. A viewer's **Log out** clears only
its own cookie. A new or removed viewer password ends every viewer session; the owner's **Log out everywhere…** (an
amber confirm first) ends them too.

```yaml
# Homepage: add the header to the customapi widget
      headers:
        Authorization: Bearer <viewer token>
```

```yaml
# Prometheus
    authorization:
      credentials: <viewer token>
```

## Webhooks

Radarr, Sonarr, Tautulli, Seerr, Jellyfin and Emby can call the service when something happens, so the matching checks run within a few minutes instead of at their next 30–60 minute (or nightly) timer. Unlike the status URLs above, these calls come *in*.

**LAN only.** Never publish a webhook URL through a public tunnel (such as Cloudflare Tunnel) or a reverse proxy: the
secret in the path is its only login. The service refuses webhook calls that carry proxy headers (`X-Forwarded-For`,
`CF-Connecting-IP` …), browser headers (`Origin`, `Sec-Fetch-*`) or come from a non-private address. It can't see a
port forwarded from the internet when Docker shows its own address instead of the caller's: there only the secret
protects the URL.

1. Set a page password on **Settings** (webhooks are made only on a page that has a login). When the login is taken away
   later, a webhook's address keeps working. It can be removed only once a password is set again (1.2.10).
2. On **Settings → Integrations → Webhooks**, press **Create** for a source. The page shows its URL once, for example `http://192.168.1.10:8484/api/webhooks/radarr/<secret>`; copy it then. Only a hash of the secret is saved (in `secrets.json`), so it can't be shown again: **Rotate…** makes a new one and the old URL stops working, **Remove…** turns it off. Settings shows each source's last call and count; the **Activity log** lists recent calls and what each queued.
3. Add it in the app, with the server's LAN IP (or a name listed in `service.allowed_hosts`; others get a 421):
   - **Radarr / Sonarr:** Settings › Connect › + › Webhook. URL: the one above, Method: POST, no user name or password. Tick On Grab, On File Import, On File Upgrade, On Rename, On Health Issue, On Health Restored, On Manual Interaction Required (Sonarr: also On Import Complete). Press Test: the call shows on the Activity log as `Test`.
   - **Tautulli:** Settings › Notification Agents › Add a new notification agent › Webhook. Webhook URL: the one above, Method: POST. Triggers: Recently Added. Data › Recently Added: `{"event": "{action}", "rating_key": "{rating_key}"}`.
   - **Seerr (Overseerr/Jellyseerr):** Settings › Notifications › Webhook. Enable it, paste the URL, keep the default JSON payload (it carries `notification_type`), tick the request and issue types you want.
   - **Jellyfin:** install the **Webhook** plugin (Dashboard › Plugins › Catalog › Webhook, then restart Jellyfin). Dashboard › Plugins › Webhook › Add Generic Destination. Webhook Url: the one above. Notification types: Item Added, Playback Stop (and Test). Item types: Movies, Episodes. Template: `{"NotificationType": "{{NotificationType}}"}`. Add a request header `Content-Type: application/json`. No header with a key: the URL is the login. The service only reads `NotificationType`.
   - **Emby:** Settings › Webhooks (Emby Server 4.7+; on newer versions under Notifications) › Add Webhook. URL: the one above, Request content type: `application/json`. Events: Library › New Media Added and Playback › Stop. Press **Send Test**: it shows on the Activity log as `system.notificationtest` (or `system.webhooktest`).

What each event queues (after 30 s, so a burst queues each job once; Plex jobs wait 5 minutes for Plex to scan):

| Source | Event | Jobs |
|---|---|---|
| Radarr, Sonarr | Download (import, upgrade), ImportComplete | import-check, upgrade-report, integrity-scan‡, repair-imports\*, plex-addedat\*, media-addedat\*† |
| Radarr, Sonarr | Rename | plex-check, media-check† |
| Radarr, Sonarr | Grab, ManualInteractionRequired | queue-clean (removes only if `service.jobs.queue-clean.apply` is true) |
| Sonarr | Grab | early-fakes too, 40 and 100 seconds after the grab ([Fake episodes](queue-cleaning.md#fake-episodes)) |
| Radarr, Sonarr | Health, HealthRestored, ApplicationUpdate | fleet |
| Tautulli | created (Recently Added) | plex-addedat\*, plex-check |
| Seerr | MEDIA_\* (pending, approved, auto-approved, auto-requested, available, declined, failed) | requests-audit |
| Seerr | ISSUE_CREATED, ISSUE_REOPENED | import-check |
| Jellyfin | ItemAdded | media-check, media-addedat\* |
| Jellyfin | PlaybackStop | watch-audit |
| Emby | library.new | media-check, media-addedat\* |
| Emby | playback.stop | watch-audit |

\* a writer: queued only when you have turned it on (`service.jobs.<name>.enabled: true`), and it runs exactly as its schedule runs it. A job that is off is never queued. Test events and anything else are recorded and queue nothing.

† only when the config has a `jellyfin` or `emby` block; otherwise the call records it as not set up.

‡ It only reads, but only once its schedule is on (`service.jobs.integrity-scan.enabled`); it waits 2 minutes so the
import has finished moving the file.

Rules the service keeps: a webhook only queues jobs (never `--apply` of its own, never Apply, never anything the schedule couldn't run); one webhook run per job per 5 minutes (15 for import-check and fleet, 30 for integrity-scan, an hour for plex-check, media-check and watch-audit; Jellyfin and Emby jobs wait 5 minutes for the server to finish its scan); at most 200 calls per source per minute (more get 429); bodies up to 64 KiB of JSON, never logged or stored (only the event name and numeric ids are kept); a wrong or unknown secret gets 404 and costs the same one-second wait as a wrong password.

## Downloads: CSV and JSON

Space hogs, Mis-scored files, Upgrades and To fix each have **Download this list: CSV · JSON** under their filters. The file holds
the rows the page shows with the same filters and sort, every page of them, not just the visible ones. The CSV opens
in a spreadsheet: a cell that starts with `=`, `+`, `-` or `@` gets a leading `'` so it is never run as a formula.
The viewer login can download them too. The same addresses work from a script:
`/storage/export`, `/mismatches/export`, `/upgrades/export` and `/fix/export`, with `fmt=csv` or `fmt=json` and the page's filters.

## Under a path on a reverse proxy

The page normally lives at the root of its own host name or port. To serve it under a path instead, such as
`https://home.example/optimizearr/`, set the path as the URL base, the way the arr apps do:

```json
"service": {"url_base": "/optimizearr", "allowed_hosts": ["home.example"]}
```

- The proxy passes the path on unchanged (nginx `proxy_pass http://optimizearr:8484;` with no path after the port;
  Traefik without a strip-prefix middleware).
- The page adds the base to every link, form, redirect and its login cookie. A request outside the base gets 404,
  except `/`, which redirects to the base, `/version`, which answers at both (Status URLs, above), and `/healthz`,
  which stays at the root for the image's health check and Kubernetes probes.
- The Homepage, Uptime Kuma and Prometheus addresses get the base too:
  `https://home.example/optimizearr/api/summary`.
- Webhook URLs get the base in their path too, but the arrs and media servers must still call the page directly on
  its LAN address (`http://192.168.1.10:8484/optimizearr/api/webhooks/...`), never through the proxy: a webhook call
  that carries proxy headers is refused (Webhooks, above).
- Set `notify.base_url` to the full address with the base, so alert links open the right page.

Example proxy blocks for `"url_base": "/optimizearr"`, with the page at `http://192.168.1.10:8484`. Add your own TLS
([https.md](https.md)) and login in front as usual. With a login proxy (Authentik, Authelia), also see [ForwardAuth](status-page.md#single-sign-on-behind-authentik-or-authelia-forwardauth).

**nginx:**

```nginx
location /optimizearr/ {
    proxy_pass http://192.168.1.10:8484;          # no path after the port: the base is passed on
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

**Caddy:**

```caddy
home.example {
    handle /optimizearr/* {
        reverse_proxy 192.168.1.10:8484           # handle, not handle_path: keep the base
    }
}
```

**Traefik** (Docker labels on the Optimizearr container; no strip-prefix middleware):

```yaml
labels:
  - traefik.enable=true
  - traefik.http.routers.optimizearr.rule=Host(`home.example`) && PathPrefix(`/optimizearr`)
  - traefik.http.routers.optimizearr.entrypoints=websecure
  - traefik.http.services.optimizearr.loadbalancer.server.port=8484
```

In each case add `home.example` to `service.allowed_hosts`. For the page to trust the proxy's `X-Forwarded-For` and
`X-Forwarded-Proto` (and set the `Secure` cookie flag), list the proxy's address in `service.trusted_proxy`, with
`"header": null` unless the proxy logs you in ([status-page.md](status-page.md#single-sign-on-behind-authentik-or-authelia-forwardauth)).

## Update check (off by default)

Out of the box, the only internet address the service calls is GitHub, for TRaSH Guides' and Dictionarry's public
files (trash-watch, dict-watch, and profile-templates if you turn it on), besides your own apps and notification targets. To have About tell you when a new version of
Optimizearr is out, turn the check on:

```json
"service": {"update_check": true}
```

Once a day it asks GitHub for this project's latest release (`GET
https://api.github.com/repos/brahhhndon/optimizearr/releases/latest`). The request carries nothing about your
server: no key, no library, no host name, just a `User-Agent` with the version you run. About shows "Up to date", or
the new version with a link to its release notes. Nothing is downloaded or installed: update the image as you
normally would.
