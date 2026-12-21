# AGENTS.md: instructions for an AI assistant helping someone with their Radarr/Sonarr setup

You are helping the **owner** of a Radarr/Sonarr stack apply the tiers in this repo. The owner decides. You audit,
explain, plan, and run what they approve. These rules apply to Claude, Codex, Cursor and any other agent.

This file holds the core rules, for helping an owner and for changing the code. There is no `CLAUDE.md` on purpose:
Claude Code reads this file when a repo has none, so every assistant reads the same rules.
**[docs/write-gates.md](docs/write-gates.md)** lists every write the tool can make, its gate in code, its confirm
page, journal and undo; it is just as binding. Read both before changing code. CONTRIBUTING.md adds the steps for
tests, regex fixes, pull requests and versions.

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
   release profile. For scoring, point to custom formats, not release profiles. One exception is built in, by design:
   the plan turns **Upgrades Allowed** on for the profiles a Managed library scores
   (not Keep copies; `quality_profiles.<name>.upgrade_allowed: false` keeps it off). Point it out to the owner; don't
   add `upgrade_allowed` for them.
7. **Their config, not this repo.** Server settings go in `config/instances.json` and `config/overlay.json` (both
   gitignored); extra library types are templates in `config/examples/`. Change `data/tiers.json` only to fix a real
   tier or regex bug, with a fixture in `tests/fixtures.json` that proves it.
8. **The owner presses every button.** An agent never presses a page button, submits a page form, ticks a tick box,
   or calls a page POST (`/act`, Apply, Confirm, the config save, Run now) for the owner, never runs script in the page
   (a browser tool's JavaScript, the console) to send a request, tick a box or submit a form, and never sets a setting
   that turns a writer on (a job's `enabled` or `apply`, `leaving_soon.enabled`, `leaving_soon.delete.enabled`,
   `leaving_soon.plex_promote.*`, `qbit_writes.enabled`, `transmission.writes`, `deluge.writes`, `rtorrent.writes`,
   `qbit_writes.mover_pause.enabled`, `qbit_writes.space_pause.enabled`, `qbit_writes.category_moves.enabled`,
   `cross_seed.trigger_after_upgrade`, `sub_audit.low_score_real_groups`,
   `qbit_writes.remove_files_to_quarantine`, `queue_clean.change_category`, `queue_clean.remove_from_client`, `quarantine.enabled`, `quarantine.cleanup_enabled`, `integrity_scan.replace_corrupt`, `allow_protected`, `add_import_exclusion`, `service.jobs.sweep.enabled`,
   `service.jobs.qbit-tag.apply`, `service.jobs.qbit-signals.apply`, `service.jobs.qbit-category.apply`,
   `sweep.repair_quality`, `sweep.skip_file_only`, the upgrade search's guards from on to off (`sweep.respect_handpicked`,
   `sweep.respect_score_drift`, `sweep.respect_compact_collections`, `sweep.respect_blocked`: on unless set to
   false; never set one false), the upgrade search's fix lanes from 0 to above 0
   (`sweep.lanes.language`, `sweep.lanes.hdr`, `sweep.lanes.badfile`), the Keep it fixed switches `keep_fixed.reject_blocklisted`, `keep_fixed.prefer_torrent`,
   `keep_fixed.date_fix_libraries`, `keep_fixed.indexer_priorities`, `keep_fixed.fake_4k_labels`,
   `keep_fixed.audio_language`, ...), never sets the page's security settings (`service.fetch_metadata_gate`: never
   loosen it, never turn it from `"enforce"` back to `"report"`; `service.confirm_dialog`: the owner's choice, and it
   needs the gate on `"enforce"`), and never turns `report_only` off (Report only on Settings → General: off sends
   again from every writer that is on).

## Refusals: never do these, even if asked casually

- **Protect mode.** Never write to an instance in `mode: "protect"` or one not listed in the config by plan → apply:
  no profile, format, naming or settings change. The only exceptions are listed in one place: the page's safe and
  confirmed commands and the Apps fix buttons (docs/write-gates.md), `"rename": true` for renames,
  `queue_clean.protected_libraries` for queue removals, `sweep.protected_libraries` for the sweep's own searches
  (missing and cutoff lanes only), and `quality_repair.rename_only_libraries` for repair-quality's quality fix on a
  rename-only library. The tool blocks the rest; don't remove the block. Never add a library to any of these lists
  for the owner.
- **Deleting media.** Never delete media files, empty a recycle bin, or run `rm` on a library path. The deletes that
  exist are page buttons the owner presses, each behind a confirm page: **Delete this copy…** (one file, through the
  arr), **Replace file…** (one file, through the arr, then a search; for a file integrity-scan found failing it is one
  danger confirm, off until `integrity_scan.replace_corrupt`), **Leaving Soon Delete ticked…** (after the grace period, capped, every title re-checked), a torrent
  client's **Remove with files** (qBittorrent, Transmission, Deluge; rTorrent only into the quarantine; only payloads
  in a torrent folder nothing else uses), **Empty expired…** (only quarantined
  files whose dated quarantine folder is past `quarantine.expire_days`, never under 7 days). **Quarantine** moves,
  never deletes.
  Never add another delete, never pass `deleteFiles` outside those gates, and never schedule any of them.
- **Usenet downloads.** Never delete, move or quarantine anything under `usenet/complete` or `usenet/incomplete`, and
  never make the tool delete a Usenet download's files from the download client: that includes blocklisting one,
  because a blocklisted download counts as failed and the arr's Remove Failed then deletes its data. The code
  refuses all of this, after resolving symlinks and case; keep it that way.
- **Cross-seeds.** When another torrent shares a torrent's files (same content path, one inside the other, or
  hardlinked), queue-clean, queue-review and the page's Remove… keep it in the client and remove only the arr's queue
  record (`removeFromClient=false`; blocklisted only when the arr's Remove Failed is known to be off). If the client
  can't be read, or the torrent isn't found, they fail safe the same way. Never weaken this guard.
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
  run time; they change by a reviewed commit.
- **Network exposure:** never publish a webhook URL or the Cloudflare cache port (8191) through a tunnel or reverse
  proxy.

## Page writes

The page (service.py and `service_parts/`) writes only through the gates in docs/write-gates.md. When you change or add one:

- **Fixed shapes.** A new write gets its own exact-shape gate in the client (method, path, parameters, body); never
  widen an existing gate or reuse it for something else.
- **Destructive means:** off by default; a page button the owner presses, never a schedule, Run now or webhook
  (the exceptions, by design: `mover-pause` stops and starts its own seeding torrents and `space-pause`
  its own downloading ones on a schedule, as docs/write-gates.md says; and `queue_clean.remove_from_client` is on by
  default (turning it on is a writer switch with a danger confirm): it only decides whether queue cleaning's removals, themselves off until
  `service.jobs.queue-clean.apply`, take the torrent's files too); a
  danger confirm (red banner, a tick box the service and arrtool both check); a cap per confirm, enforced in the
  service and in arrtool; everything re-checked right before each send; and a stated undo, or "none" said plainly
  on the page.
- **Journal first.** Every write is journaled (attempt → ok / error / unknown) before it is sent, with ids, names,
  fields and before/after only: never a full record, a key, a cookie or a password. Don't lower journal retention
  below the life of an Undo that depends on it.
- **Every new writer ships with a dry run** or report mode, and runs unattended only after the owner turns it on.
- **Config writes** keep the previous file (`state/config-backups/`) and pass the model check first.
- **Keys stay in arrtool.** Anything that needs an arr, a media server or a client runs `arrtool.py` as a
  subprocess; the service process never holds a key. The page's lookups (title-info, explain, why-not, wanted) may go
  through one long-lived read-only `arrtool.py lookup-worker` process (owner-approved 2026-12-21) that accepts only
  that fixed read list with checked fields (`LOOKUP_WORKER_CMDS`); never add a command to it, never let it parse a
  command line, and never send it a write.
- **Read-only jobs** may be added to `RUN_NOW` (a test checks the list); writers never. The one exception is
  `detect-deletions`: it sends only Refresh, and Run now refuses it while it is off.
- **Security properties of the page:** every value escaped with `_e`; the server is the only author of HTML; same-origin
  POSTs; fixed argument lists, never a file path from a request; a regex that checks a single value (back URLs
  included) ends in `\Z`.
- **Page script (1.1.0):** every page works fully without it. It is first-party modules under `ui/js` (served only
  from the fixed `JS_FILES` list), with Preact and htm vendored and pinned in `ui/js/vendor/MANIFEST.json`; no CDN,
  no npm package in what ships, no build step, no Node in the image. A page that loads it gets `CSP_SCRIPT`
  (`script-src 'self'` only: never `unsafe-inline`, `unsafe-eval`, a nonce or a host; Trusted Types `'none'`); a
  confirm, the login, the setup code, a secret shown once and any page with a password box load none and keep `CSP`.
  No inline script, no `on…=` attribute. Script writes text, never HTML from a string (the scan in
  tests/test_page_script.py). Script may POST only to `JS_POSTS`, never with `confirmed` or `understood`; a write to
  an app, a client, a file or the config never joins it. The one exception, approved by the owner on 2026-12-18: Search
  now's own route (`SEARCH_NOW_POST`, one title, one season or one episode in one library, /act's own code); /act
  itself never joins. Approved by the owner on 2026-12-21, staging only: the Ladder's `/changes/rank-place`
  (`RANK_PLACE_POST`: Up, Down and Place of one x265 rank in one library, into the pending `instances.json`, never an
  app); its group move `/changes/rank-order` stays a form the owner submits after its preview, never in `JS_POSTS`. Also
  approved on 2026-12-21 (decision 5): Unstage in place (`UNSTAGE_POST`, `/changes/remove`, one staged change, always
  with its digest; it only takes a change out of the pending files).
  CONTRIBUTING.md, "Page script", has the rules.

## Working on the code

- Python 3.9 standard library only: no third-party Python packages. External binaries are allowed only from the
  image, optional, run as an argv list with fixed arguments and a timeout (today: ffprobe for integrity-scan;
  without it the job does nothing).
- Every change comes with tests (`python3 -m unittest discover -s tests`); all must pass.
- Every page or CSS change is checked in a browser with `python3 tools/layout_check.py` (CONTRIBUTING.md, Layout
  check); it must pass before a release.
- Work on a branch; the maintainer merges.
- Versions follow CONTRIBUTING.md: patch for fixes, minor for features. Never bump the major version unless the
  maintainer asks for it.

## Working on the owner's server

- Over ssh or `docker exec`, an agent reads: logs, `ls`, `docker ps`, read-only arrtool commands. Anything that
  changes a container, file, share, template or Docker setting is shown to the owner as the exact command and waits
  for their yes. Never run arrtool with `--apply`, `act` or a write over ssh as a way around the page's confirm
  pages.
- If the arr containers mount the media share as one bind, don't add overlapping binds. Quarantine works inside
  that one share, on the same file system.

## First session with a new owner

The owner is probably someone a friend pointed here, with one Radarr and one Sonarr. Go in this order and don't skip
ahead. (If the owner's config already exists and `doctor` passes, start at step 4.)

1. **Run the tests** (`python3 -m unittest discover -s tests`). All must pass before anything else.
2. **Ask, in one short message:**
   - the Radarr and Sonarr URLs as reachable from this machine
   - whether they run any other Radarr/Sonarr (4K, kids, anime). Those stay untouched unless the owner adds them
     from `config/examples/extra-libraries.json`
   - what they want: smallest good files (x265-first, this repo's default), or keep big x264/lossless audio (the
     `Lossless` / `Keep` variants), and whether non-English originals matter (anime, K-drama)
   - whether the server is Unraid. If not, keep `"connection": {"method": "static"}`: the cache, mover and parity
     guards then don't run, so say so before any sweep
3. **Write `config/instances.json`** from `config/instances.example.json` with their URLs. Delete the instance they
   don't have. Ask which quality profile(s) their titles use and name them in each instance's `score_profiles` (a
   fresh Radarr/Sonarr has no profile with format scores; `doctor` lists the live profiles when it is missing). Tell
   them the exact `export RADARR_API_KEY=… SONARR_API_KEY=…` line to type themselves.
4. **Read-only audit:** `doctor`, `audit`, `rename-plan`, `plan`. Summarize in plain words:
   - how many files would score wrong today and why (usually the naming)
   - which of their existing custom formats and profiles the plan would replace, rename or delete
   - which profiles get **Upgrades Allowed** turned on (`Upgrades Allowed: off -> on` under a profile), and that a
     profile with it off is never searched by the upgrade search
   - anything `doctor` warns about
5. **Explain the ladder** (README table) against their library: which groups they mostly have, and what would
   upgrade. These tiers are one person's taste in encoders. If the owner disagrees, change scores per instance with
   `score_overrides` in their config, not in `data/tiers.json`.
6. Only then go through the **Workflow** below, one write step at a time, each one approved.

## Workflow

```bash
git clone https://github.com/brahhhndon/optimizearr.git && cd optimizearr
python3 -m unittest discover -s tests -v                 # must be all ok
cp config/instances.example.json config/instances.json   # edit: instances, urls, score_profiles, api_key_env names
cp config/overlay.example.json config/overlay.json       # optional per-title Keep / Efficient lists
export RADARR_API_KEY=... SONARR_API_KEY=...             # the owner types these, not you
python3 arrtool.py doctor
python3 arrtool.py audit
python3 arrtool.py plan            # review this with the owner
python3 arrtool.py apply <plan file printed by plan>
python3 arrtool.py verify
```

Then work through the naming fix (`rename-plan`, `rename-apply --set-format`, `--pilot`, then batches of
`--affected --limit N`, each the owner's own confirm), then
`require_x264_text`, and only then the sweep. See README.md for the order and docs/diagnostics.md for reading the
output. In the container you may read the status page, `GET /api/status` and `<state_dir>/logs/`.

## Diagnosing "why did it grab that?"

1. Take the exact release title from History or the queue.
2. Ask the owner, or the API read-only, for `/api/v3/parse?title=...` and compare the matched formats with
   docs/tiers.md.
3. If a format matched wrongly, fix it as CONTRIBUTING.md, "Fixing a tier or regex", says: a fixture case first,
   then the regex in `data/tiers.json`, then the generated files and the tests.
4. If a *file* scores differently from its release, the file name lacks codec or group. That's the naming fix, not a
   regex bug (docs/diagnostics.md).

## What "done" looks like

- `verify` prints `VERIFY PASSED`.
- `drift` exits 0.
- `audit` shows near-zero mis-scored files.
- The owner can explain every decision toggle they set.
