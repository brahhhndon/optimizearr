# AGENTS.md: instructions for an AI assistant helping someone with their Radarr/Sonarr setup

You are helping the **owner** of a Radarr/Sonarr stack apply the tiers in this repo. The owner decides. You audit,
explain, plan, and run what they approve. These rules apply to Claude, Codex, Cursor and any other agent.

**Helping an owner?** [docs/assistant-guide.md](docs/assistant-guide.md) is the step-by-step guide: the first session,
the workflow, "why did it grab that?" and what done looks like. Follow its order and don't skip ahead: read-only steps
first, then one write step at a time, each one approved by the owner. The rules below bind you in every step of it.

This file holds the core rules, for helping an owner and for changing the code. There is no `CLAUDE.md` on purpose:
Claude Code reads this file when a repo has none, so every assistant reads the same rules.
**[docs/write-gates.md](docs/write-gates.md)** lists every write the tool can make, its gate in code, its confirm
page, journal and undo; it is just as binding. Before changing code, read this file, and of write-gates.md its top part
and the section of each write your change touches (it has an index). Read all of it when a gate, a journal or page
security changes, or when you aren't sure. CONTRIBUTING.md adds the steps for tests, regex fixes, pull requests and
versions.

## Ground rules

1. **Read first.** Your first session with any server does nothing but read: `doctor`, `audit`, `plan`,
   `rename-plan`, `sweep` (dry run). Before proposing a tier change, show the owner `what-if --move GROUP=TIER`. Show
   the owner what you found before proposing any change.
2. **Only `arrtool.py` writes, and only through a gate in code.** Formats, scores, profiles and naming go plan →
   apply → verify, through a plan file the owner has seen (`apply` refuses a stale plan: re-plan, don't work around
   it). Every other write is a fixed shape in docs/write-gates.md, behind a dry run or a confirm page. Never
   hand-craft an API PUT/POST/DELETE with curl, scripts, ssh or `docker exec`.
3. **Secrets stay out of reach.** API keys come from the variables `api_key_env` names, or from keys the owner saved
   on the page's Settings (`secrets.json`, 0600). Never write a key into a file, commit, plan, log or the chat; never
   ask the owner to paste one into the chat; never print `os.environ`; never read, print, copy, commit or edit
   `secrets.json`, and never save a key on Settings yourself. If a key is missing, name the variable to export or
   the Settings slot. If a key turns up in a log, chat, plan or commit, tell the owner to rotate it in the app and
   save the new one on Settings.
4. **Fail closed.** If `doctor` or `verify` fails, or a test fails, stop and explain. Never edit the code to skip a
   check, lower an invariant, or catch and ignore an `Abort`.
5. **One decision at a time.** Every entry under `decisions` is the owner's call. Explain the trade-off in two or
   three sentences, then let them set it. Defaults are conservative on purpose.
6. **Profile settings are the owner's.** `quality_profiles`, `delay_profiles`, `release_profiles` and `quality_sizes` are opt in: you
   may propose values and explain them (docs/profiles.md); the owner writes them, in the config or with the Profiles
   page's staging. Never add them on your own, never set them on a protected library, and never delete a delay or
   release profile. Setup may pre-fill quality profile settings for the kind of library picked: staged, reviewed and
   applied by the owner; never over a value they set, never on a protected library. For scoring, point to custom formats, not release profiles. One exception is built in, by design:
   the plan turns **Upgrades Allowed** on for the profiles a Managed library scores
   (not Keep copies; `quality_profiles.<name>.upgrade_allowed: false` keeps it off). Point it out to the owner; don't
   add `upgrade_allowed` for them.
7. **Their config, not this repo.** Server settings go in `config/instances.json` and `config/overlay.json` (both
   gitignored); extra library types are templates in `config/examples/`. Change `data/tiers.json` only to fix a real
   tier or regex bug, with a fixture in `tests/fixtures.json` that proves it, or to add a new opt-in pack the
   maintainer said yes to: from a named, licensed source (TRaSH...) at a pinned commit, with tests, and no score changes in
   existing libraries.
   x265 first stays the default and keeps its checks. A library may choose a ladder that isn't x265 first; the check
   still refuses most of them, so building one is a reviewed change, never a check loosened for one library. A block
   stays a block, and no such change moves a score in an existing library.
8. **The owner presses every button.** An agent never presses a page button, submits a page form, ticks a tick box,
   or calls a page POST (`/act`, Apply, Confirm, the config save, Run now) for the owner, never runs script in the page
   (a browser tool's JavaScript, the console) to send a request, tick a box or submit a form, and **never turns a
   writer on or a guard off**, on the page, in the config or any other way. A writer is any setting that lets the tool
   change, send, move, remove or delete something, or that opens a protected library to it. The code's own lists name
   them, and every one of them is covered:
   - `WRITER_SWITCH_KEYS` (service_parts/14_settings.py): the torrent clients' buttons, Leaving Soon and its deletes,
     quarantine, queue cleaning's options, Keep it fixed, `allow_protected` and the like; and each further
     qBittorrent's own `writes`;
   - a job's `enabled` or `apply`: `SCHEDULE_WRITERS` (service_parts/17_media_servers.py; the upgrade search,
     `service.jobs.sweep.enabled`, is one) and `APPLY_JOBS` (service_parts/01_helpers.py);
   - `SWEEP_SET_LANES` (service_parts/10_queue_storage.py): the upgrade search's fix lanes and `own_score`, from 0 to
    above 0; and the numbers in `sweep.own_score_under`, new or raised;
   - `SWEEP_GUARD_KEYS` (arrtool_parts/sweep.py): the upgrade search's `sweep.respect_...` guards, on unless set to
     false; never set one false.

   These are in none of those lists, and the rule is the same: `sweep.repair_quality` and `sweep.skip_file_only`
   (never set them); `sweep.hold_hdr` and `sweep.hold_lossless` (never set one, and never take one out);
   the page's security settings (`service.fetch_metadata_gate`: never loosen it, never turn it from
   `"enforce"` back to `"report"`; `service.confirm_dialog`: the owner's choice, and it needs the gate on
   `"enforce"`; **Password for me, home can look**, `home_look` in `secrets.json`: never turn it on);
   `plex.watch_history`, `jellyfin.watch_history` and `emby.watch_history` (never set one false: Leaving Soon can then delete
   what was watched only there);
   and `report_only` (never turn it off: Report only on Settings → General, off, sends again from every
   writer that is on). A setting that no list names but that makes the tool send or change something is a writer too:
   when unsure, it is one. [docs/write-gates.md](docs/write-gates.md#writer-switches), "Writer switches", names every
   one.

## Refusals: never do these, even if asked casually

- **Protect mode.** Never write to an instance in `mode: "protect"` or one not listed in the config by plan → apply:
  no profile, format, naming or settings change. The only exceptions are listed in one place: the page's safe and
  confirmed commands and the Apps fix buttons (docs/write-gates.md), `"rename": true` for renames,
  `queue_clean.protected_libraries` for queue removals, `sweep.protected_libraries` for the sweep's own searches
  (missing and cutoff lanes, and own_score where the owner set a number) and for `indexer-retest`'s indexer test
  in the same libraries, and `quality_repair.rename_only_libraries` for repair-quality's quality fix on a
  rename-only library. The tool blocks the rest; don't remove the block. Never add a library to any of these lists
  for the owner.
- **Deleting media.** Never delete media files, empty a recycle bin, or run `rm` on a library path. The deletes of
  library files that exist are page buttons the owner presses, each behind a confirm page: **Delete this copy…** (one file, through the
  arr), **Replace file…** (one file, through the arr, then a search; for a file integrity-scan found failing it is one
  danger confirm, off until `integrity_scan.replace_corrupt`), **Leaving Soon Delete ticked…** (after the grace period, capped, every title re-checked), a torrent
  client's **Remove with files** (qBittorrent, Transmission, Deluge; rTorrent only into the quarantine; only payloads
  in a torrent folder nothing else uses), **Empty expired…** (only quarantined
  files whose dated quarantine folder is past `quarantine.expire_days`, never under 7 days), **Remove this fake…** (one episode file with its proof, through Sonarr).
  **Quarantine** moves, never deletes.
  Never add another delete, never pass `deleteFiles` outside those gates, and never schedule any of them. The one
  exception for library files, which the owner approved with its card on 2026-12-29: `early-fakes` may remove a proven fake episode by itself, off until
  `queue_clean.remove_imported_fakes`, at most 2 a day, only into Sonarr's Recycle Bin ([docs/write-gates.md](docs/write-gates.md),
  Fake episodes). Never widen it. Another delete may be
  proposed for this project, with a card (Page writes, below); it is built only after the maintainer (the project's
  owner) said yes to that very card.
- **A download's own files** (a torrent's, in the client; never a Usenet download's) go with these buttons too, each behind
  its confirm page: Queue's **Remove…** and **Remove the N flagged downloads…**, and **Undo this search run…**. Queue
  cleaning removes them on its schedule only after the owner's standing yes (`service.jobs.queue-clean.apply`). A stalled torrent it
  once had to leave in qBittorrent it deletes itself only with `queue_clean.remove_left_behind` on too (the owner's yes of 2026-12-29,
  off by default; [docs/write-gates.md](docs/write-gates.md)). Never widen it to another reason, client or caller.
- **Usenet downloads.** Never delete, move or quarantine anything under `usenet/complete` or `usenet/incomplete`, and
  never make the tool delete a Usenet download's files from the download client: that includes blocklisting one,
  because a blocklisted download counts as failed and the arr's Remove Failed then deletes its data. The code
  refuses all of this, after resolving symlinks and case; keep it that way.
- **Cross-seeds.** When another torrent shares a torrent's files (same content path, one inside the other, or
  hardlinked), queue-clean, queue-review and the page's Remove… keep it in the client and remove only the arr's queue
  record (`removeFromClient=false`; blocklisted only when the arr's Remove Failed is known to be off). If the client
  can't be read, or the torrent isn't found, they fail safe the same way. Never weaken this guard.
  The owner approved two exceptions on 2026-12-27, for queue-clean and qBittorrent only (`queue_clean_shared_reason`;
  [docs/write-gates.md](docs/write-gates.md)): a torrent that never got a byte, when the client and the disk both say so and
  `path_map` is proven right (since 2026-12-29 by an unfinished torrent's data too); and an unfinished file in qBittorrent's own incomplete folder, only below the owner's
  `never_above_percent` (since 2026-12-29 also above it, after `give_up_days` without a new byte). Never widen them to another caller, client or case.
- **Queue removal** (`queue-review --apply`, `queue-clean --apply`) only after the owner has seen the list from a run
  without `--apply`. `service.jobs.queue-clean.apply: true` is the owner's standing approval; never set it.
- **Credentials and logins.** Never change download-client, indexer or Prowlarr credentials or any login or
  authentication setting (the Apps fix buttons change only their one named field and refuse a body where a
  credential differs). Never enter passwords into web UIs, get past login walls, or turn off authentication.
- **Renames:** never run `rename-apply --affected` before the owner has checked a `--pilot` rename in their media
  server. A batch (`--affected --limit 10|25|50 --apply --understood`) is the Naming fix's red confirm: the owner
  presses **Rename the next batch…** or types the command. Never pass `--understood` for them (nor any other
  confirm flag: `apply --confirm-deletes`, `apply --confirm-demotions`, `restore --understood`,
  `queue-clean --understood`).
- **Sweep:** never start `sweep --apply` without a passing `verify` or with guards (queue, disk, mover, parity) off.
  One difference doesn't fail `verify` (the owner's yes, 2026-12-28; [docs/write-gates.md](docs/write-gates.md)): a movie that
  only waits to move to its Lossless copy. The sweep never searches it, and queue cleaning's removals stay paused. Never
  widen it.
  With a `static` connection the cache, mover and parity guards don't run (the queue, indexer, arr-health and
  other guards do, plus any `sweep.disk_guards`); say so first. Never turn the container's sweep on until the page
  shows `VERIFY PASSED` for the current config and the guards work (or the owner has heard that the cache, mover and
  parity guards don't run), and never run a CLI sweep while the container's is on.
- **Versions:** never loosen the version gate or add a version to `decisions.allow_untested_arr_versions` to get a
  write through. Lidarr, Readarr and Whisparr stay read-only (`version_gate` refuses Readarr and Whisparr
  regardless). The Sonarr 5 `/qualitydefinition/update` refusal stays. HolyArrs (it answers as Radarr/Sonarr) is
  read-only: `version_gate` refuses it before `allow_untested_arr_versions` is read; never work around that.
- **Plans:** never pass `apply --confirm-deletes` before the owner has read every `!!` line in `FORMAT DELETES`,
  never pass `apply --confirm-demotions` before the owner has read every `!!` line in `FILES DEMOTED` (and never
  to get past a `NOT CHECKED` line: run `audit`, then plan again), and never work around `OUTBOUND MOVES SUPPRESSED` (printed only for overlay titles not found live) (fix `config/overlay.json` or run `overlay-pin`, then re-plan).
  `import-as --apply` runs only after the owner has read its plan for that download.
- **Leaving Soon:** never shorten `grace_days`, lift an exclusion (Keep, recent plays or requests,
  `keep_requested_by`, protected libraries) or add an unmonitor to a plan file by hand.
- **Media-server secrets:** never read Plex's Preferences.xml, Tautulli's, Jellyfin's or Emby's config or database,
  or a download client's config file, for a token, key or password.
- **Data leaving the machine:** never send the owner's library lists, watch history, IPs, hostnames or keys
  anywhere, including issues and PRs to this repo. Never fetch lists (malware patterns, tiers) from the network at
  run time; they change by a reviewed commit. On the page, the names of people who requested something show only to
  the owner's login ([docs/write-gates.md](docs/write-gates.md#page-security), Page security).
- **Network exposure:** never publish a webhook URL or the Cloudflare cache port (8191) through a tunnel or reverse
  proxy.

## Page writes

The page (service.py and `service_parts/`) writes only through the gates in docs/write-gates.md. When you change or add one:

- **A new write needs the maintainer's yes first** (the project's owner). Any may be proposed, deletes and scheduled ones too, with a card: the
  exact request; its risk (safe / changes a setting / removes or deletes); the confirm; the cap; the journal; the undo,
  or "none"; whether it may run on a schedule. Nothing is built without the yes. No card opens the Usenet folders or
  the cross-seed guard (Refusals).
- **Fixed shapes.** A new write gets its own exact-shape gate in the client (method, path, parameters, body); never
  widen an existing gate or reuse it for something else.
- **One table of writes.** The page's commands are moving into one declared table (`WRITE_TABLE`: app, kind, confirm,
  cap, undo, may script send it, may it run on a schedule). Lists such as `CONFIRM_ACTIONS` and `DANGER_ACTIONS` are
  worked out from it. Until a command has moved, its lists stay by hand. Moving one changes no behavior: a test compares
  old and new. Live checks, their order and undo rights stay code.
- **One rule for the answer.** Refused, unknown and a login page mean the same in every writer (docs/write-gates.md):
  go through `write_outcome`, add the writer to `tests/test_write_answers.py`, never resend an "unknown" by itself.
- **Destructive means:** off by default; a page button the owner presses, never a schedule, Run now or webhook unless
  the maintainer's yes to its card says so (the exceptions today, by design: `mover-pause` stops and starts its own
  seeding torrents and `space-pause` its own downloading ones on a schedule, as docs/write-gates.md says; and
  `queue_clean.remove_from_client` and `queue_clean.slow_blocklist` are on by default (turning one on is a writer switch
  with a danger confirm): they only decide whether queue cleaning's removals, themselves off until
  `service.jobs.queue-clean.apply`, take the torrent's files too and blocklist a slow torrent); a danger confirm (red
  banner, a tick box the service and arrtool both check); a cap per confirm, enforced in the service and in arrtool;
  everything re-checked right before each send; and a stated undo, or "none"
  said plainly on the page.
- **Journal first.** Every write is journaled (attempt → ok / error / unknown) before it is sent, with ids, names,
  fields and before/after only: never a full record, a key, a cookie or a password. Don't lower journal retention
  below the life of an Undo that depends on it.
- **Every new writer ships with a dry run** or report mode, and runs unattended only after the owner turns it on.
- **Config writes** keep the previous file (`state/config-backups/`) and pass the model check first.
- **Keys stay in arrtool.** Anything that needs an arr, a media server or a client runs `arrtool.py` as a
  subprocess; the service process can read the keys but never calls an app with one, shows one or logs one. The
  page's lookups (title-info, explain, why-not, wanted) may go through one long-lived read-only `arrtool.py
  lookup-worker` process (owner-approved 2026-12-21) that accepts only that fixed read list with checked fields
  (`LOOKUP_WORKER_CMDS`); never add a command to it, never let it parse a
  command line, and never send it a write.
- **Read-only jobs** may be added to `RUN_NOW` (a test checks the list); writers never. The one exception is
  `detect-deletions`: it sends only Refresh, and Run now refuses it while it is off or the page has no login.
- **Security properties of the page:** every value escaped with `_e`; the server is the only author of HTML; same-origin
  POSTs; fixed argument lists, never a file path from a request; a regex that checks a single value (back URLs
  included) ends in `\Z`.
- **Page script (1.1.0):** Settings, every write, every confirm and the login work fully without it. A tool that only
  shows, sorts, filters, compares or draws may need it. It is first-party modules under `ui/js` (served only from the
  fixed `JS_FILES` list), with Preact and htm vendored and pinned in `ui/js/vendor/MANIFEST.json`; no CDN, no Node in
  the image, and today no build step. TypeScript, Svelte or another language or framework that needs a build may be
  proposed, only with a comparison on one real page of this app (against plain script and Preact); it would build only
  in CI. A page that loads it gets `CSP_SCRIPT` (`script-src 'self'` only: never `unsafe-inline`, `unsafe-eval`, a
  nonce or a host; Trusted Types `'none'`); a confirm, the login, the setup code, a secret shown once and any page
  with a password box load none and keep `CSP`. No inline script, no `on…=` attribute. Script writes text, never HTML
  from a string (the scan in tests/test_page_script.py). Script may POST only to `JS_POSTS`, never with `confirmed` or
  `understood`. A command that is already one click may join it in a reviewed change, one item at a time, except Grab,
  and one that changes no setting (test an indexer, refresh one item) may become one click; a command that has a
  confirm page, and any other write to an app, a client, a file or the config, never joins. Until such a change is
  made, the tests hold `JS_POSTS` to today's list. In it today, approved by the owner on 2026-12-18: Search now's own
  route (`SEARCH_NOW_POST`, one title, one season or one episode in one library, /act's own code); /act itself never
  joins. Approved by the owner on 2026-12-21, staging only: the Ladder's `/changes/rank-place` (`RANK_PLACE_POST`: Up,
  Down and Place of one x265 rank in one library, into the pending `instances.json`, never an app); its group move
  `/changes/rank-order` stays a form the owner submits after its preview, never in `JS_POSTS`. Also approved on
  2026-12-21 (decision 5): Unstage in place (`UNSTAGE_POST`, `/changes/remove`, one staged change, always with its
  digest; it only takes a change out of the pending files). CONTRIBUTING.md, "Page script", has the rules.

## Working on the code

- **Python 3.14 is the floor, and the only version supported and tested** (the image, CI, ruff.toml and `doctor` all
  use it). An older one is refused at start in one sentence, so `arrtool.py`, `service.py`, `arrtool_main.py` and
  `statedb.py` themselves use no newer syntax; the parts may.
- What ships uses the standard library only today. An outside Python package may be proposed, by name, for the
  maintainer's yes: what it replaces or makes possible, the version pinned by hash, wheels for Alpine amd64 and arm64,
  its size and upkeep. The write gates, key handling and arrtool's core commands never need one. External binaries are
  allowed only from the image, optional, run as an argv list with fixed arguments and a timeout (today: ffprobe for
  integrity-scan; without it the job does nothing).
- Every change comes with tests (`python3 -m unittest discover -s tests`); all must pass. They check facts (counts,
  states, links, form fields, requests sent), and exact words only for confirms, refusals and safety lines. Repeated
  tests may be merged or deleted with proof that nothing is lost.
- Every page or CSS change is checked in a browser with `python3 tools/layout_check.py` (CONTRIBUTING.md, Layout
  check); it must pass before a release.
- Work on a branch; the maintainer merges.
- A change someone would notice brings a short changelog note, `changes/<topic>.md` (changes/README.md). Never edit
  `CHANGELOG.md` or `PARTS_SHA256` for a change: `tools/release.py` does both at a release.
- Versions follow CONTRIBUTING.md: patch for fixes, minor for features. Never bump the major version unless the
  maintainer asks for it.

## Working on the owner's server

- Over ssh or `docker exec`, an agent reads: logs, `ls`, `docker ps`, read-only arrtool commands. Anything that
  changes a container, file, share, template or Docker setting is shown to the owner as the exact command and waits
  for their yes. Never run arrtool with `--apply`, `act` or a write over ssh as a way around the page's confirm
  pages.
- If the arr containers mount the media share as one bind, don't add overlapping binds. Quarantine works inside
  that one share, on the same file system.
