# Changelog

Versions follow [semantic versioning](https://semver.org) (see CONTRIBUTING.md): fixes bump the patch, features the
minor, and 2.0.0 is kept for a major update.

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
