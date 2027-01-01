# Installing

The [README](../README.md#install) has the short version. This page has the details for each way of running it.

## Unraid

1. **Apps** tab → search **Optimizearr** → **Install**.
2. Press **Apply** on the template's page. The first start finds every Radarr and Sonarr and writes a config that lists
   them all as **Read only**, so nothing is written yet.
3. Open `http://<server>:8484`. The first page asks how it is protected: set a password with the one-time setup code
   (on the **Docker** tab click the optimizearr icon → **Logs** and look for the line that starts
   `Optimizearr: the page has no password yet. Setup code`; it is also in
   `/mnt/user/appdata/optimizearr/state/setup-code.txt`; [Login](status-page.md#login) has the other choices). Then
   follow the [setup wizard](status-page.md#setup-wizard). It asks which libraries to manage, what you want (a new setup can
   start from one of four presets: **Best encoders, still small**, **Smallest files**, **Keep big x264 / lossless** or
   **Anime / foreign originals**), the quality profile(s) their titles use, and which apps to connect, then makes a first plan. Prefer to do it by hand? The
   **Setup** page (`/setup`) lists the same steps: a page password, **Settings → General → Connection** (the
   server's LAN IP, unless `ARR_HOST` or the first start filled it in, and the appdata folder), and **Settings →
   Libraries** (which
   libraries to manage and their `score_profiles`, e.g. `HD-1080p`: a fresh Radarr or Sonarr has no profile with
   format scores yet).
4. The jobs run quietly (no notifications) until the wizard's **Save**. If you skipped the wizard, press **Start the
   jobs** (the banner on **Settings → Libraries**) when you're done.
5. On **Changes to apply**, press **Run plan**, read it, and press **Apply…**. The first Apply has two parts: the page
   says "Part 1 of 2 done" when it needs the second, so plan and press **Apply…** once more. Apply runs the config check
   for you; wait for **Applied and checked** on Changes, or **Config check: passed** on Status. Apply itself deletes, moves and
   downloads no media file. From then on Radarr's and Sonarr's own RSS grabs follow the new scores (and **Upgrades
   Allowed** is on for the profiles you picked), so do the next step soon.
6. Do the naming fix (**Mis-scored files → Naming fix**, four confirmed steps; [below](#the-naming-fix-in-a-container)
   for the terminal), then turn on **Require x264 in the name** (the **Setup** page's x264 step opens Changes to apply
   with it picked) and apply again.
7. Answer Setup's **Private trackers?** step.
8. Turn on the upgrade search, once the naming and x264 steps are done.
   - First check that **Safety checks working** on **Setup** is done (the same checks are on **Upgrade search**; or run
     `doctor`). They show cache and parity working.
   - For the mover, open **Settings → General → Safety checks** and either pick **This server has none** on the mover row, or
     fill in the template's empty **Host /var/run** path and pick **Check it, reading:** `/host/run/mover.pid`
     ([below](#the-varrun-mount-mover-check)): without one of them the upgrade search waits on the mover check.
   - Then turn it on on **Settings → Schedule** ([upgrade-search.md](upgrade-search.md)). Setup shows its **Turn on…** button
     only once the steps before it are done; Schedule warns but lets you.
9. From then on, check **Status** and **To fix** once a day. Next: [connect Plex or
   Jellyfin](integrations.md#media-servers-and-request-apps) and [turn on queue cleaning](queue-cleaning.md).

### What the Unraid template mounts

The template mounts appdata and the download cache pool read-only (and, if you add it, `/var/run`: see below). The first start reads each app's key
from its `config.xml` into memory only; leave the key variables blank. Each Radarr and Sonarr port must be reachable
at `host` from the container. The template's optional `ARR_HOST` variable fills in `connection.host` on that first
start (your server's LAN IP). Left blank, the first start finds it: it asks the arrs' `/ping` (no key) at the
container's default gateway (the host, on Docker's bridge network) and then at 127.0.0.1 (host networking), and keeps
the first that answers. If none does, the setup wizard's step 2 asks for the address (Settings → General →
Connection sets it later too). Appdata folders named `_archive…`, `archive-…` or `_old-…` (set-aside copies) are left out. Without appdata the first
start writes the generic example, also with every library Read only.

*No-seed alternative:* if you'd rather write the config yourself, put your `instances.json` and `overlay.json` in
`/mnt/user/appdata/optimizearr/` before the first start, with:

```json
"state_dir": "/config/state",
"connection": {"method": "local", "host": "<server LAN IP>", "appdata": "/host/appdata",
               "mdstat": "/proc/mdstat", "mover_pid": "/host/run/mover.pid", "cache_pool": "/host/cache"},
"service": {"jobs": {"sweep": {"enabled": false}}}
```

### The /var/run mount (mover check)

The upgrade search waits while Unraid's mover runs. It knows by Unraid's `/var/run/mover.pid`, which only exists
while the mover runs, so the check needs the host's whole `/var/run` folder mounted at `/host/run`. **The template
leaves that mount empty**, because the folder also holds Unraid's control sockets, and a read-only mount doesn't stop a
program from connecting to a socket:

- `emhttpd.socket` (Unraid's own management daemon) is writable by every user, so with the mount even the service's
  own user (`PUID` 99) could send it commands;
- `docker.sock` and the others are root's: a root shell inside the container (`docker exec`) could control Docker
  on the host.

Without the mount, `doctor` names the mover check as one it can't run, and the upgrade search (off until you turn it
on) waits on it. Pick one:

- **Skip the mover check:** on **Settings → General → Safety checks**, pick **This server has none
  (the search won't wait for it)** on the mover row and save (a red confirm names what stops being checked). The search then runs
  while the mover does; the cache, parity and disk checks still hold it back.
- **Mount it:** on the template's **Host /var/run (only reads)** entry (Unraid → Docker → Optimizearr → Edit → Show
  more settings) set the host path to `/var/run` and apply. If you add it after the first start, then pick **Check it,
  reading:** `/host/run/mover.pid` on the same Safety checks row (filled in before the first start, the first start sets it).
  `doctor` then prints which sockets it can see and whether the service's own user can open any of them.

For command-line users, the same two choices are keys in `instances.json`: `"mover"` in `sweep.skip_guards` (under
`"sweep"`), or `connection.mover_pid` set to `/host/run/mover.pid`. The page picks a change to the file up within a
minute, with no restart. The cache and parity rows work the same way (`connection.cache_pool`, `connection.mdstat`,
`"cache"` and `"parity"` in `sweep.skip_guards`).

`mover-pause` needs the mount: without the mover check it stops no torrents.

### Time zone

Every time on the status page, the job schedule, quiet hours and the weekly report's week follow the container's
`TZ`. On Unraid the template has no TZ field on purpose: Unraid passes its own time zone (Settings → Date and Time)
to every container whose template doesn't set one, and an empty field would override it with UTC. An older
template may still show an empty TZ field: remove it (or fill in your zone, for example `America/New_York`), then
Apply. On other hosts, set the container's `TZ` variable; the image starts on UTC. Until a zone is set, Status, Setup, About, Tasks, the Wanted calendar, the weekly
report, Undo an apply and the quiet-hours fields say that their times are UTC, and how to change it. An air time from
Sonarr is moved to your zone before it is dated, so Wanted → Missing and the Calendar give an episode the same day;
a Radarr release date is a day and is never moved.

### Time limits and stopping

Each job has a time limit (`service.jobs.<name>.timeout_min`; 10 to 120 minutes depending on the job, 180 for any job without its own): past it the job is stopped and you get a "job failed" alert. Change it on **Settings → Schedule**: the job's **Change** fold has a **time limit** field (minutes, 1 to 1440; blank is the built-in limit, shown in the field). A job that ran out of time links there from Tasks. A library that doesn't answer is marked unreachable after about 30 seconds instead of being retried for hours. The image's healthcheck calls `/healthz?live=1`, which only checks that the scheduler is alive, so a config edit that can't be read doesn't mark the container unhealthy (plain `/healthz` also checks that the config reads; [docs/integrations.md](integrations.md)). A config that can't be read or is refused when the container starts doesn't stop it: the service starts in safe mode, with the page up and nothing running, so you can roll back to a good config ([docs/diagnostics.md](diagnostics.md#safe-mode-the-config-was-refused-at-start)).

The template sets `--stop-timeout=70`: on `docker stop` the service writes `sweep.stop` and gives the upgrade search, and a button's work that runs, up to 60 seconds to end. **A tip for Unraid: Settings → Docker → Docker Stop Timeout at 70** (nobody needs it, and the field may only show while Docker is stopped): the Stop and Update buttons of Unraid's page use that number, 10 seconds unless you changed it, not the template's; only Restart and `docker stop` use the template's. It holds for all containers and is only a maximum, so one that stops sooner isn't slowed. A check that only reads ends at once and runs again after the start. A mover that died and left `/var/run/mover.pid` behind keeps the upgrade search waiting; you get an alert after 12 hours on one safety check.

## One Radarr + one Sonarr, any Docker host

```bash
mkdir optimizearr && cd optimizearr
curl -fsSL -o docker-compose.yml https://raw.githubusercontent.com/brahhhndon/optimizearr/main/docker-compose.example.yml
(umask 077; printf 'RADARR_API_KEY=...\nSONARR_API_KEY=...\n' > .env)   # you type the keys; .env stays on this machine
docker compose up -d
```

`.env` is the one file that holds keys: Compose reads it and passes `RADARR_API_KEY` and `SONARR_API_KEY` to the
container (the compose file's `environment:` lines), it is readable by you only (the `umask`), and it never goes in
the repo or in `instances.json`. Or leave `.env` out and save the keys on **Settings → Keys** once the page is up.

The first start writes `instances.json` and `overlay.json` from the examples into `./optimizearr-config`. Both
libraries start Read only. Then:

1. Open `http://<host's IP address>:8484` (by IP: a host name needs `service.allowed_hosts` first). The page first asks how it is protected ([Login](status-page.md#login)): set a password with the one-time setup code, from
   `docker logs optimizearr`, or read `./optimizearr-config/state/setup-code.txt` (deleted once used).
2. In the wizard (or in `instances.json`), set each library's address as the container reaches it. The arrs'
   container names (`http://radarr:7878`) only resolve when the arrs share a Docker network with this container (see
   the commented `networks:` lines in the compose file); otherwise use the host's LAN IP, e.g.
   `http://192.168.1.10:7878`.
3. Tick (or name in each `score_profiles`, e.g. `["HD-1080p"]`) the quality profile(s) your titles use. A fresh Radarr
   or Sonarr has no profile with format scores yet, and `doctor` lists its profiles when this is missing.
4. The jobs run quietly (no notifications) until the wizard's **Save**. If you skipped the wizard, press **Start the
   jobs** (the banner on **Settings → Libraries**) when you're done.
5. On **Changes to apply**, press **Run plan**, read it, and press **Apply…**. The first Apply has two parts: when the page
   says "Part 1 of 2 done", plan and press **Apply…** once more. Wait for **Applied and checked**. Apply deletes, moves and
   downloads no media file, but from then on Radarr's and Sonarr's own RSS grabs follow the new scores (and **Upgrades
   Allowed** is on for the profiles you picked), so do the next step soon.
6. Do the naming fix (**Mis-scored files → Naming fix**, four confirmed steps), then turn on **Require x264 in the name**
   (the **Setup** page's x264 step) and apply again.
7. Answer Setup's **Private trackers?** step.
8. Turn on the upgrade search on **Settings → Schedule** ([upgrade-search.md](upgrade-search.md)). There is no mover, parity
   or cache check here, so set a free-space floor first (`sweep.disk_guards`, below).
9. From then on, check **Status** and **To fix** once a day. Next: [connect Plex or
   Jellyfin](integrations.md#media-servers-and-request-apps) and [turn on queue cleaning](queue-cleaning.md).

The page picks up a hand edit of `instances.json` within a minute, with no restart (a change to `.env` needs
`docker compose up -d`, which recreates the container). With `"connection": {"method": "static"}` the cache, mover and
parity checks don't run during an upgrade search (they read the Unraid host); every other check still does: the
queue, free space at the root folders, the arrs' health, indexer limits, a stuck SABnzbd or NZBGet, Prowlarr's query
limit, the Cloudflare cache, quiet hours and your caps. Add `sweep.disk_guards` for a free-space floor on the download
disk.

## The naming fix in a container

Custom formats also score the *file name*, and a name without codec or group can make a top x265 encode score 0. In a container, run the steps with `docker exec`, as the container's user (`99:100` on Unraid, your `PUID:PGID` elsewhere: `1000:1000` with the example compose file) so what it writes stays the service's. Check the pilot title in your media server before the batch:

```bash
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json rename-plan
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json rename-apply --set-format --apply
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json rename-apply --pilot "Some Movie" --apply
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json rename-apply --affected --limit 50 --apply --understood
```

(`99:100` is Unraid's; with Compose put your own `PUID:PGID` there, such as `-u 1000:1000`.)

Then turn on **Require x264 in the name** (`decisions.require_x264_text`): the **Setup** page's x264 step opens it on **Changes to apply**. From then on the x264 ranks need x264, h264 or AVC in the name, not just "not x265". Do it after the naming fix, because a file whose name has no codec would lose its x264 rank. Run the plan, Apply, and wait for **Check config** to pass.

## TrueNAS

A Custom App, by YAML or with the form: [install-truenas.md](install-truenas.md).

## Kubernetes

A Helm chart (`deploy/helm/optimizearr`) and plain manifests (`deploy/kubernetes/optimizearr.yaml`). They run the pod as 1000:1000 with a read-only root filesystem, store `/config` on a PVC, take keys from a Secret, and use `/healthz?live=1` probes. See [docs/kubernetes.md](kubernetes.md).

## Command line only

No container: run `arrtool.py` on any Linux machine or Mac with Python 3.14 or newer that can reach Radarr and Sonarr (v4+).
**On Windows, use Docker Desktop** and the [Docker steps](#one-radarr--one-sonarr-any-docker-host): without it, `audit` and the
upgrade search don't run there.

```bash
git clone https://github.com/brahhhndon/optimizearr.git && cd optimizearr
cp config/instances.example.json config/instances.json    # set each url and score_profiles (more: config/examples/)
cp config/overlay.example.json config/overlay.json        # optional: per-title Keep / Efficient lists
export RADARR_API_KEY=... SONARR_API_KEY=...              # you type these; never put them in the config or the repo
python3 arrtool.py doctor
python3 arrtool.py audit                                  # only reads: how your files score today
python3 arrtool.py plan                                   # dry run: prints every change, writes a plan file
python3 arrtool.py apply <planfile>                       # backs up first; refuses if anything changed
python3 arrtool.py plan                                   # the first setup has two parts: read part 2
python3 arrtool.py apply <planfile> --confirm-demotions   # the flag only if it is asked for, once you read each !! line
python3 arrtool.py verify                                 # live parse checks, invariants, empty re-plan
```

In `config/instances.json`, set each library's `url` and its `score_profiles`: the quality profile(s) your titles use,
e.g. `"score_profiles": ["HD-1080p"]`. A fresh Radarr or Sonarr has no profile with format scores yet; `doctor` and
`plan` list its profiles when this is missing. `"primary": true` marks your main Movies and TV libraries: the naming
fix (`rename-apply --set-format`) covers them by default, and `verify` reports their size-guard check.

`verify` (the config check) checks three things: Radarr's or Sonarr's own parser scores real release names the way
the tiers expect, rules such as "no x264 outranks a top x265 encode" still hold, and a fresh `plan` finds nothing left
to change.

- **A new, empty Radarr or Sonarr** is tested with a made-up title. When the app can't test a name without a title it has,
  the check says so in amber and the upgrade search leaves only that library out. If no other library could be tested, it
  fails with "no plain library title to test with". Add one movie or series with a plain English title (unmonitored is
  fine) and run it again.
- **A `note` line saying "no file labeled LEGACY264 over N GiB to test the size guard on"** is fine: that check needs
  one big file labeled `LEGACY264` (`label-files no-group` makes these), and verify still passes without it.

Then work in this order:

1. **The naming fix.** Custom formats also score the *file name*, and a name without codec or group can make a top
   x265 encode score 0. Pilot one title and check it in Plex or Jellyfin before the batch:

   ```bash
   python3 arrtool.py rename-plan
   python3 arrtool.py rename-apply --set-format --apply
   python3 arrtool.py rename-apply --pilot "Some Movie" --apply
   python3 arrtool.py rename-apply --affected --limit 50 --apply --understood
   ```

2. **`require_x264_text`.** Set `decisions.require_x264_text.enabled` to `true`, then run plan, apply and verify again.
3. **The upgrade search** (`sweep`) only after `verify` passes. With a `static` connection the cache, mover and
   parity checks don't run; the rest do (see [upgrade-search.md](upgrade-search.md#when-it-waits)).

Every write command is a dry run without `--apply`, but for `act`: it is one of the page's buttons and sends at once.
`--only NAME` limits a command to some libraries. Every
command is in [commands.md](commands.md).

## Configuration files

| File | What it holds |
|---|---|
| [`config/instances.json`](../config/instances.example.json) | Your libraries (url, mode, features), the connection, schedules and optional blocks (`plex`, `tautulli`, `bazarr`, `sab`, `qbit`, `leaving_soon`, `quarantine` …) |
| [`config/overlay.json`](../config/overlay.example.json) | Your per-title overrides on top of the tiers: Keep, Efficient and Lossless lists, group moves, score overrides |
| [`data/tiers.json`](../data/tiers.json) | The shipped policy: tiers, group lists, regexes, scores |
| `secrets.json` | Keys saved from the page's Settings (mode 0600). Environment variables win. |
| `state/setup-code.txt` | The one-time code that sets the first page password (mode 0600; also printed in the container log at start). Deleted once used. |
| [`config/examples/`](../config/examples/) | Ready-made blocks: extra libraries, media servers, download clients, Leaving Soon delete, the Smallest files order |
| [`config/schema/`](../config/schema/) | JSON Schemas for `instances.json` and `overlay.json`, for your editor |

Each library has a mode. The page and the docs use the page's names; the config file uses the key:

| On the page (Settings → Libraries → Type) | In the config | What Optimizearr does to the library |
|---|---|---|
| **Read only** | `"mode": "protect"` | No plan, apply or scheduled writer. The page's one-title buttons (Search, Grab, Remove…, Replace file…, Delete this copy…, the Apps fixes) still work, each behind its confirm page where it changes something. Add `"rename": true` to allow the naming fix only |
| **Managed** | `"mode": "tiered"`, `"ladder": "standard"` (Radarr) or `"tv"` (Sonarr) | Writes the custom formats and scores of the full rank ladder into the profiles you tick, after you apply a plan |
| **Managed, own ladder** | `"mode": "ladder"` | The same, with a short list of groups of your own (for example a cartoons library) |
| **Language guards only** | `"mode": "addon"` | Leaves your formats alone and adds only the language blocks |
| **Managed (4K)** | `"mode": "addon"`, `"pack": "uhd"` | Leaves your formats, profiles and qualities alone and adds TRaSH's 2160p HDR / Dolby Vision / Atmos formats and scores, plus the language guards that suit it. Only on a 4K library |
| **Managed (anime)** | `"mode": "addon"`, `"pack": "anime"` | The same with TRaSH's anime formats. On Sonarr, set each anime series' type to Anime |

Making a library **Read only** on Settings → Libraries is saved at once (nothing to plan; its formats stay in the
arr). Any other type is staged on **Changes to apply** and takes effect with the next plan and Apply. The setup
wizard's step 3 offers **Read only**, **Language guards only**, **Managed** (the app's usual ladder; grayed on a 4K
library) and **Managed (4K)** on a 4K library or **Managed (anime)** on any other (on a new setup, the **Anime /
foreign originals** preset picks Managed (anime) for each library whose name says anime); its Save sets the mode, and the formats change only with the next plan and Apply. Own ladders and a second ladder are set here, in
the config file.

A **Managed, own ladder** library lists its ranks in `tiers`, best first (keys of `cartoon_tiers` in
`data/tiers.json`: `prof`, `sev`, `sartre`, `edge`, `qxr`, `tigole`, `taoe`), with a score for each and its own cutoff.
The full example is `sonarr-cartoons` in `config/examples/extra-libraries.json`:

```json
"sonarr-cartoons": {"app": "sonarr", "mode": "ladder", "url": "http://sonarr-cartoons:8989",
                    "api_key_env": "SONARR_CARTOONS_API_KEY", "tiers": ["prof", "sev", "sartre", "qxr"],
                    "scores": {"prof": 400, "sev": 350, "sartre": 300, "qxr": 200},
                    "thresholds": {"cutoffFormatScore": 400}}
```

### Per-library options

| Key (in `config/instances.json`) | What it does |
|---|---|
| `"rename": true` on a Read only (`"mode": "protect"`) library | Rename-only library (e.g. 4K): formats, profiles and scores stay Read only; the tool may set its naming format and send rescan/rename commands, nothing else. Also puts a library in the default `rename-apply --set-format` scope. Rename every title with `rename-apply --every-title --only NAME --apply` |
| `"naming": {"radarr_movie": "…"}` (or `sonarr_episode` / `sonarr_daily` / `sonarr_anime`) | Overrides the shared naming format for one library, e.g. adding `{[MediaInfo VideoDynamicRangeType]}` for 4K |
| `"score_profiles": ["Profile name"]` | Scores a profile that carries no format scores yet (a fresh instance). A profile that already carries scores is scored without being listed; on a Managed library a 4K one is left alone unless listed. It scores that profile's Keep, Efficient and Lossless copies too. The plan turns Upgrades Allowed on for the profile and its Efficient and Lossless copies, and leaves Keep copies off. `plan` says so when no profile would use the formats |
| `features.variants`: `["Lossless", "Keep", "Efficient"]` | The styles a title can have, each a copy of a scored profile (`1080p · Keep` and so on, made when a title first moves into one). **Keep** turns upgrades off; **Efficient** settles for a compact x265 (until score 2200); **Lossless** (Radarr) moves a movie whose file is x264 with a lossless audio track. Keep and Efficient move only titles you name in `overlay.json` (Sonarr by `tvdbId`, Radarr by `tmdbId`, from 1.1.1) or stage on the page; the example config lists them for Sonarr, and Radarr adds them by hand or on Settings → Libraries. See [profiles.md](profiles.md#keep-efficient-and-lossless-styles) |
| `"score_overrides": {"tigole": 2900}` | Changes one score on this library only; the keys are the score keys in [tiers.md](tiers.md) |
| `"set_spec_values": {"<format>": {"<condition>": "<value>"}}` | Sets one condition's value on a format you made by hand |
| `features.file_marker: false` (default on) | Keeps 1.0.9's re-scored x264 tiers but builds no `File on disk` marker and no size rules: the plan's way out if the round-2 check of the marker refuses. Without it, a file you own and a release from the same group can't be told apart, so big unknown x264 releases are not lowered and listed Bluray releases get no sweet-spot bonus. See [write-gates.md](write-gates.md#the-file-marker-and-its-two-round-rollout-109) |
| `features.lo_label` + `label-files small`, `"lo_label_cap": 50` | `label-files small` labels `LEGACY264` files under `lo_gbh` GB/h `LEGACY264LO`, and (1.1.0) x264 files the arr scores Large x264 by size but under `lo_gbh`, at most `lo_label_cap` of those a run (default 50, 1 to 500); the dry run and the run say how many more wait past the cap |
| `features.hq_label` + `label-files high-bitrate` | x264 files at or above `hq_gbh` GB/h, at any size (1.1.0), get `LEGACY264HQ`, scored like a Large x264 file: no x264 release replaces them, x265 Tier 6 and up still do |
| `"group_relabel": {"E": "RealGroup"}` + `relabel-groups` | Stores a group under its real name when it tags releases with something else, so renamed files carry it. Allowed on rename-only libraries too, but refused wherever any format would score the file differently after the change |
| `"mode": "addon"` (+ `features.language_blocks`) | A library whose own formats and profiles stay as they are (e.g. 4K TV): the tool only adds the 1080p language guards (dual-language, language-code tags, non-original language, RU/UA dubs, and with `language_blocks` Polish voice-over and AI dubs in any language) and sets only their scores. It never deletes or rewrites a format it didn't build there. Coming from Managed, the plan sets Optimizearr's scores to 0 and gives back the ones of yours it had set to 0 |
| `"claim_formats": ["<format>"]` | Says a format is Optimizearr's when the plan can't tell and stops for that library (**These are Optimizearr's** on Changes writes it) |

Most settings can also be changed on the page's **Settings** tabs (Libraries, Integrations, Keys, Rules, Schedule,
Notifications, Login, General with the Connection and Config backups, Import settings). Every save asks first, keeps a backup, and can be diffed and rolled back.

## The image

The image is `ghcr.io/brahhhndon/optimizearr`. `:latest` follows `main`, every push also gets a `:<short sha>` tag, and each version gets `:v<VERSION>` (pin that one, e.g. `:v1.3.2`, if you'd rather update on purpose). Each tag is built for linux/amd64 and linux/arm64 (64-bit: a Raspberry Pi with a 64-bit system, ARM NAS boxes, Apple Silicon). A fork's own build goes to `ghcr.io/<your account>/optimizearr`, private until you change the package's visibility.

**Memory.** It grows with the number of files. With 44,500 made-up files the largest job, a first upgrade search, took 470 MB at its
peak, a plan about 300 MB and the audit about 360 MB, on top of the page itself. A server with 2 GB can run it, but not beside much else.

## Only the formats: Recyclarr, Configarr or Profilarr

```bash
python3 tools/generate.py           # writes dist/: TRaSH-layout CF JSON, configarr/*.yml, recyclarr/*.yml, profilarr/, scores.md
```

- **Configarr:** paste `dist/configarr/<app>.yml`. The definitions are inline, so you don't need a custom guide repo.
- **Recyclarr:** give it a copy of `dist/docs/json/<app>/cf` as a local folder (`type: custom-formats`), then use `dist/recyclarr/<app>.yml`. The lines are in [docs/FAQ.md](FAQ.md#how-do-i-point-recyclarr-at-this-repo).
- **Profilarr:** `dist/profilarr/` is a Profilarr v2 database (pcd.json + ops). Copy it into a repo of its own and add that in Profilarr. See [docs/kubernetes.md](kubernetes.md#profilarr).
- **No rollout gate here, so upgrades come off.** Each export says so at the top (a comment, or the description in `pcd.json`). The exports carry the size rules and the `File on disk` marker in one import: a sync gives file-only Large x264 and the size sweet spot straight away, nothing checks first that your arr tells a file from a release (Optimizearr's plan does, in two rounds), and nothing lists the files whose score drops (Optimizearr's plan does, `FILES DEMOTED`). So from 1.1.1 every exported profile imports with **upgrades off** (`allowed: false` in the Recyclarr and Configarr files, `upgrades_allowed` 0 in Profilarr's): check the new scores in Radarr/Sonarr's file list first, then turn upgrades on yourself (never on the Keep profile). Before 1.1.1 the exports turned them on.
- **What you give up without Optimizearr itself:** Lossless, Keep and Efficient profile moves, size floors, the naming fix, queue review and the upgrade search. Those need the tool, not just its exported formats.

## Updating

Pull the new image (pin `:v<VERSION>` to update on purpose), restart the container, then run `doctor`, `audit` and
`plan` and read the plan before applying it. Nothing is written until you apply. From 1.2.10 on, each
version's part of the [changelog](../CHANGELOG.md) says under "After the update" whether there is something to apply.

- **To 1.3.2 from 1.3.1 or 1.3.0, or 1.3.1 from 1.3.0:** nothing to apply. If you keep the same titles in two libraries, set the storage folder of
  each (Settings → General → Folders): without both, 1.3.2 deletes no file of such a title.
- **To 1.3.0 or later from a version before 1.3.0:** run the plan and Apply. Every Managed library has format changes, also when you changed
  nothing. If a file's score falls, the plan lists it under `FILES DEMOTED` and Apply asks for a tick. The upgrade search waits
  until you Apply.
- **To 1.2.12 from 1.2.11, or 1.2.11 from 1.2.10:** nothing to apply.
- **To 1.2.10 or later from an older version:** run the plan and Apply. Movies then stop upgrading at 4,100 instead of
  3,700 (unless the library sets its own number), and releases named NOGRP or NoGroup are no longer blocked. The plan
  lists the files that can be replaced again under `FILES DEMOTED`; Apply asks for a tick, and `apply` on the command
  line refuses without `--confirm-demotions`. The upgrade search waits until you Apply, for TV too.

### Going back a version

1. Pin the older image (`:v1.1.5`, not `:latest`) and recreate the container. The state folder stays as it is: the
   older version reads the same files.
2. If the page opens in safe mode, or says that your settings file has a mistake and every job is waiting, the older
   version doesn't know a setting you saved since. Use **Roll back…** on the config backup from before that save, or
   take the setting out of `instances.json`.
3. Radarr and Sonarr keep the formats and scores the newer version applied. To take those back too, **Restore…** the
   first pre-apply backup made after the update (**Changes to apply → Undo an apply**): it holds what the app had right
   before the newer version's first Apply. Or run a plan with the older version, read it and Apply.
4. Before 1.2.3, **Empty expired…** doesn't look whether the kept copy of a file still exists. Turn it off
   (`quarantine.cleanup_enabled`) before you go back to 1.2.2 or older.

Settings an older version refuses if they are in your `instances.json`, also when they are turned off there. A config that 1.3.0 made
for a new install has some of them from the start:

| Going back to | It refuses |
|---|---|
| 1.2.12 to 1.2.9 | from the Schedule: `sweep.extra_searches_per_day`, `sweep.max_gb_per_week`, `sweep.wait_while_watching`, and `service.jobs.early-fakes` and `service.jobs.legacy-groups`, which a change to that job sets. `integrity_scan.recheck_per_run` (**Old files read again, a run**) and `report_only.until` (the day of the Report only reminder). In `watch_audit.variant_rules`, the conditions `ended`, `codec` and `added_before` |
| 1.2.12 to 1.2.9 | only when its queue cleaning runs, which then stops: `queue_clean.remove_imported_fakes`, which **Turn removing imported fakes on…** sets, `queue_clean.remove_left_behind` (**Turn removing leftovers on…**) and `queue_clean.give_up_days`, which a save of the Queue cleaning rules sets |
| 1.2.8 | all of those, `sweep.hold_hdr` and `sweep.hold_lossless`, which the ticks **hold files with HDR** and **hold files with lossless sound** set (**Settings → Schedule**; untick every library and they are gone) |
| 1.2.7 to 1.2.5 | all of those, and `plex.watch_history`, which turning **Read watch history** off on Plex's card sets (turn it on again and it is gone; a `true` written by hand is refused too) |
| 1.2.4 to 1.2.2 | all of those, and `score_overrides.small265`, which the "Smallest files" order sets (**Settings → Libraries → Files**) |
| 1.2.1, 1.2.0 | all of those, and `service.jobs.indexer-retest` (testing indexers again) |
| 1.1.10 | all of those, `sweep.lanes.own_score`, `sweep.own_score_under` and `sweep.lane_exclude_tags.own_score` |
| 1.1.9 to 1.1.2 | all of those, and a library's `claim_formats` |
| 1.1.1 | all of those, `service.lookup_worker` and `sweep.library_priority` |
| 1.1.0 | all of those, a library's `styles` and `rank_places`, and every `sweep.respect_…` setting |
| 1.0.10 | all of those, `service.fetch_metadata_gate`, `service.confirm_dialog`, and a library's `lo_label_cap` |

1.1.4 and older don't lock a page that has no password: anyone on your network can then read it. Set a password first.

## Moving, or starting again

Everything Optimizearr knows is in its `/config` folder, its own backups too: lose the folder and they are gone with it. So back
the folder up somewhere else, and keep the copy private, because it holds your saved keys.

### To another server

Never run two containers with a copy of the same `/config`, also not to try the new one: both would search, remove and
pause, and neither knows of the other.

1. On the old one, turn off space pause and mover pause by their own switches (**Settings → Rules → Torrent jobs**), not
   only their jobs on Schedule. Wait until **To fix** lists no torrent they hold (mover pause: after the mover is done).
2. Stop the old container, and leave it stopped.
3. Copy the whole `/config` folder now, not before.
4. Start the new container with that copy. If the addresses or folder paths differ there, change them on **Settings**, then run
   a plan and read it.

### Back from last week's folder

1. Stop the container, put the whole old `/config` folder back, and start it. Don't mix files of two copies.
2. Turn on **Pause all changes** (**Settings → General**) while you look around, so no job writes.
3. What you chose since that copy is gone: titles marked Keep, skips, hidden rows, settings, and the Undo of anything done
   since. Mark those titles again.
4. Look at the **Leaving Soon** list before you press Delete: a title you kept since that copy may be on it.
5. Look in your torrent client for torrents that are stopped: if a mover or space pause stopped them after that copy was made,
   Optimizearr doesn't know of it. Start those yourself.
6. Run a plan and read it. It shows where Radarr and Sonarr differ from the old settings: change the settings that are no longer
   right and plan again. Then **Turn writers back on** there and press **Apply…**.

### A rebuilt Radarr or Sonarr

A new, empty app numbers its titles, profiles and formats anew, so what was saved from the old one doesn't fit.

1. **Don't use Restore… or an Undo from before the rebuild.**
2. Wait until all titles are back in the app, with their files.
3. Save the app's new key on **Settings → Keys** if it changed, and pick its quality profiles again on **Settings → Libraries**.
4. Run the plan, read it and press **Apply…**: it writes the formats and scores again.

## Undoing and uninstalling

Every `apply` first saves what it is about to change in `<state_dir>/pre-apply-<date>-<time>/` (in the container:
`/config/state/`). To put Radarr and Sonarr back as they were before Optimizearr, restore the **earliest** of those
folders.

**On the page:** **Changes to apply → Undo an apply**, pick the **earliest** pre-apply backup of each library and
press **Restore…**. A red confirm shows the dry run first, and a pre-restore backup is taken, so it can be undone too.

From a terminal instead, run it without `--apply` first: it shows what it would write. `99:100` is Unraid's user; with
Compose use your own `PUID:PGID` (`-u 1000:1000` with the example file). As another user the command can't read your
saved keys and stops with "no key for …".

```bash
ls /config/state | grep pre-apply                     # in the container: docker exec -u 99:100 optimizearr sh -c '…'
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json \
  restore /config/state/pre-apply-<earliest> 
docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json \
  restore /config/state/pre-apply-<earliest> --apply --understood
```

Without a container it is `python3 arrtool.py restore <state_dir>/pre-apply-<earliest> --apply --understood`. A restore saves a
`pre-restore-…` folder first, so it can be undone too.

What `restore` puts back: custom formats, quality profiles (and which profile each title uses), quality sizes, naming
and media-management settings. What it doesn't:

- **Renamed files** keep their new names. Set the old naming format back (restore does), then use the arr's own
  **Rename** if you want the old names.
- **Deleted files** come back only from the arr's Recycle Bin, if it has one.
- **Torrent client, Plex, Jellyfin, Emby and Seerr changes** have their own Undo on the page, from the journal; a
  removed torrent can't come back.

**Before you remove the container**, undo what you want undone: the Undo buttons read the journal, which goes with the
folder.

1. **Undo** (the page's Undo list): torrent tags and categories, dates in the media server, Apps fixes.
2. **Leaving Soon:** turn it off, then delete its collection and tags in Plex, Jellyfin or Emby if any are left.
3. **Quarantine** (Storage → Quarantine): press **Move back…** for the files you want. What you leave stays in
   `<media folder>/.optimizearr-quarantine/` and keeps using space.
4. **Restore…** as above, if you want your old formats back.

Then remove the container and its folder (`/mnt/user/appdata/optimizearr` on Unraid, `./optimizearr-config` with
Compose). Optimizearr keeps its own state only there. Renamed files keep their names, and files the upgrade search
replaced stay replaced.

## Next steps

- [Status page](status-page.md): the setup wizard, and what each page and button does.
- [Diagnostics](diagnostics.md): reading `doctor`, `audit`, `plan` and `verify`, and "why did it grab that?".
- [FAQ](FAQ.md): how it fits with Recyclarr, Cleanuparr and the rest.
- [Integrations](integrations.md): Plex, Jellyfin, Emby, Tautulli, Seerr, Bazarr, alerts, dashboards and a reverse proxy.
- [Upgrade search](upgrade-search.md) and [Queue cleaning](queue-cleaning.md): turning on the two jobs that do the
  most.
