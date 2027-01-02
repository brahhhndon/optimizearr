# Write gates: every write this tool can make

This is the full list of writes, for people checking the tool's safety and for contributors and AI assistants
changing its code. To *use* Optimizearr you don't need it: each button's confirm page says what it will do and how to
undo it, [safety.md](safety.md) is the plain-words version (what is off by default, the Activity log, every undo),
and [status-page.md](status-page.md) describes every button.

AGENTS.md holds the core rules. This file lists every write, where its gate lives in code, what confirms it, how it
is journaled and how it is undone. It is binding in the same way: never widen a gate, never add a shape, app or path
to one, and never skip its confirm page or tick box.

**How much to read.** For an ordinary change: this top part (down to the index) and the section of each write your
change touches. Read the whole file when you add or change a gate, a journal or its undo, or anything about page
security (a login, a token, a CSP, a confirm, what script may send). Not sure which it is? Read all of it.

arrtool's code is in `arrtool_parts/` (1.1.0; CONTRIBUTING.md, "arrtool's files"). The arr client's write gate,
the version gate, protect mode's refusals, Report only (the page's Pause all changes) and the journal are in `arrtool_parts/gates.py`. The other
writers' gates stay with their own client (`qbit.py`, `torrent_clients.py`, `plex.py`, ...). A name below such as
`Client._req` is arrtool's, whichever part holds it.

The rules that hold for every row (AGENTS.md, "Page writes"):

- **The owner presses every button.** An agent never presses a page button, submits a page form, or calls `/act`,
  `/changes/apply`, the config save or any other page POST for the owner; never ticks a tick box; never sets a setting that
  turns a writer on (`enabled`, `apply`, `allow_protected`, `add_import_exclusion`, ...).
- Page writes need a page password or token set, the login, and a same-origin POST (no bearer token). A bearer token
  is accepted only for Run now, Stop upgrade search, To fix's one-row Hide and Setup's Hide. It is never accepted for
  Log out everywhere, To fix's Hide selected, Apply, a page command, Settings (password, keys, config), an import,
  or any Changes POST (stage, unstage, Discard, Run plan). They are
  rate-limited (`ACT_EVERY`, `ACT_BURST`, `ACT_AT_ONCE`) and run arrtool as a subprocess: the service process never
  calls an app with a key.
- Every write is journaled (attempt, then ok / error / unknown) before it is sent. Journals hold ids, names, fields
  and before/after values, never a full record (records carry keys, cookies and passwords), a key or a cookie.
- **One rule for the answer (1.1.8)**, the same in every app (`write_outcome` and `write_answer` in
  `arrtool_parts/gates.py`): **ok** is a 2xx with the app's own body, or none. **error** (refused, nothing changed) is
  any other HTTP status, a refused redirect, a gate's refusal, or a web page with status 200 (a login page: the write
  never reached the app). **unknown** (it may have been done) is no answer, a gateway's (502, 503, 504, Cloudflare's
  520 to 524), or a 2xx that is cut short or can't be read. From Plex, a bare "200 OK" page is unknown too: its clients
  take any 2xx, so it may be Plex's own; a changed date is then read back. Whoever sees "unknown" says so, says where to look, and
  never sends the write again by itself. `tests/test_write_answers.py` runs every writer through each answer and fails
  when a new one isn't in its table. Notifications write to no app; a login page there is a failed delivery.
- **A Managed library takes a fixed list of writes too (1.1.8)**, `MANAGED_WRITES` in `gates.py`: the writes of plan →
  apply, restore, the file fixes, queue cleaning and the upgrade search, by app, method, path and the body's shape.
  `Client._req` refuses anything else (a file or title delete, `/system/...`, the app's own login settings). A new
  write needs its own row (or, as Restore's monitoring, a gate of its own that is bound for that one send).
- **A record that was read without all its fields is never sent back (1.3.0).** Long lists that a job only looks at are read
  without pictures, plots and the like (`Client.get_slim`), and each such record says so (`SLIM_MARK`, also in a copy). `Client._req`
  refuses any write that holds one, before every other gate, and names the missing fields. A write that needs the whole record reads
  it again first.
- **The journal files are the only record (1.3.0).** A row is on disk in its file before the write is sent (`append_line`).
  Every Undo (torrents and the quarantine too), Empty expired…'s look for the kept copy, Activity and Trends read the file. The
  state database (`<state>/optimizearr.db`, `statedb.py`) holds Find's title index alone: 1.1.0 to 1.2.12 copied the rows there
  too, and every start empties that copy (`drop_copies`: all of it in one transaction or nothing, never a file).
- No job, webhook or schedule sends a page command. Run now takes only `RUN_NOW` (below).
- **Writes are navigations (1.1.0).** A page write is a form a person submits. Page script may POST only to
  `JS_POSTS` (Page security, below), never with `confirmed` or `understood`. A new write joins it only as
  AGENTS.md, "Page script", allows: a command that is already one click, in a reviewed change, one at a time.
  Which routes script may send today, and the owner's approval of each, is one list:
  [What page script may send](#what-page-script-may-send). It has one app write, Search now's own route.

## Index

- [Formats and profiles: plan → apply → verify](#formats-and-profiles-plan--apply--verify): the plan path, stale plans, what apply refuses;
  [the file marker](#the-file-marker-and-its-two-round-rollout-109)
- [The page's own config (Settings)](#the-pages-own-config-settings): every config save;
  [searched first](#searched-first-upgrade-search-112) · [Try 10 titles](#try-10-titles-upgrade-search-130) · [Report only](#report-only-settings--general) ·
  [ignored downloads](#ignored-downloads-settings--rules) · [page width](#page-width-settings--general) ·
  [theme](#theme-switch-the-header)
- [Jobs, Run now and webhooks](#jobs-run-now-and-webhooks): what runs on a schedule;
  [the automatic indexer test](#the-automatic-indexer-test-indexer-retest-122) ·
  [fake episodes](#fake-episodes-before-and-after-the-import-early-fakes-130) ·
  [torrents queue cleaning left behind](#stuck-torrents-queue-cleaning-left-behind-queue_cleanremove_left_behind-130).
- [Safe commands (one click) and confirmed commands](#safe-commands-one-click-and-confirmed-commands): `/act`, title pages, Queue, Indexers;
  [To fix's bulk forms](#to-fixs-bulk-forms-of-the-one-title-commands-fixbulk-act-109)
- [Apps fix buttons](#apps-fix-buttons): one named field of an app;
  [Apply to all](#apply-to-all-the-same-apps-fix-in-several-libraries) · [Recommended setup](#recommended-setup)
- [Keep it fixed](#keep-it-fixed): the fixes that repeat by themselves.
- [Writer switches](#writer-switches): every setting that turns a writer on.
- [Danger confirms](#danger-confirms): red banner, tick box.
- [Restore and rename from the page](#restore-and-rename-from-the-page).
- [Leaving Soon](#leaving-soon): collection, unmonitor, delete.
- [Media servers](#media-servers): Plex, Jellyfin, Emby;
  [Undo this run…](#undo-a-media-server-run-the-pages-undo-this-run) ·
  [Relabel…](#relabel-files-from-to-fix-the-pages-relabel) ·
  [the real group of legacy files](#give-legacy-files-their-real-release-group-legacy-groups-130) ·
  [Fix the label…](#fix-a-remux-label-from-to-fix-the-pages-fix-the-label) ·
  [Set to 1080p…](#set-the-quality-label-from-to-fix-the-pages-set-to-1080p)
- [Download clients](#download-clients): torrents and Usenet;
  [Queue: Check now](#queue-check-now) · [bulk queue removal](#queue-removal-the-pages-bulk-button) ·
  [Undo this search run…](#undo-this-search-run-112)
- [Files on disk](#files-on-disk): quarantine and its emptying;
  [Let the upgrade search replace…](#give-files-a-low-score-from-to-fix-the-pages-let-the-upgrade-search-replace) ·
  [the same for a real release group](#give-a-file-with-a-real-release-group-a-low-score-to-fix--dubbed-foreign-language-and-audio-language-108)
- [CLI writers](#cli-writers): commands with `--apply`.
- [Page security](#page-security): login, CSP, tokens, presses;
  [What page script may send](#what-page-script-may-send): the one list of `JS_POSTS` and the owner's approvals.

## Formats and profiles: plan → apply → verify

- `arrtool.py plan` / `apply` / `verify` is the only path for custom formats, scores, quality profiles, delay and
  release profiles, quality sizes and Leaving Soon's **UNMONITOR** rows. Naming has a second path: `rename-apply
  --set-format` (CLI writers, below). `apply` refuses a stale, changed or hand-edited plan, protect mode and a held
  sweep lock. It also refuses a plan whose `FILES DEMOTED` block lists files (or couldn't check them) without
  `--confirm-demotions`, and one whose list is not what the same check finds at apply time. An instance's `custom_formats` (formats the owner writes in the arr's JSON shape, on a tiered or add-on
  library) go the same way: the config check refuses an unknown key, a condition type outside a fixed list, a regex
  that doesn't compile, a score outside ±10000 and a name the tool builds itself; `plan` lists each create or update
  (a same-named format in the arr is updated to the config's conditions), `verify` fails while a score differs, and
  their positive scores count in the bonus stack the x265 tier gap must stay above and, in a Managed library, in the
  room under the lowest listed x264 release (invariant I4: about 20 on Radarr, 40 on Sonarr). Nothing deletes one: taken out of the
  config it stays in the arr with its last score, under the normal rule for formats the tool doesn't build.
  The scored profiles are the ones that carry a format score, the ones a library names in `score_profiles`, and
  (1.1.0) the Keep, Efficient and Lossless copies of a named one, even before they carry a score; never a Read only
  library's, never one in `delete_profiles`, and (1.1.3) never a 4K profile of a Managed library that `score_profiles`
  doesn't name, even when it carries scores (`left_out_4k`: plan, apply and verify all ask it).
  A scored profile's `PUT /qualityprofile/<id>` also carries `upgradeAllowed: true` for the profiles a tiered
  library names in `score_profiles` (not Keep copies, not where `quality_profiles` sets `upgrade_allowed`), shown
  in the plan as `Upgrades Allowed: off -> on`; `verify` and `drift` count it like any other profile field.
  Undo: set the profile back in the arr, or `upgrade_allowed: false` in `quality_profiles` and plan → apply.
  Besides formats and profiles, `apply` sends exactly what the plan lists:
  - `PUT /config/mediamanagement/<id>`: the arr's own record with only the `mediamanagement` keys the plan's
    `SETTINGS` line names changed;
  - `DELETE /qualityprofile/<id>` for each profile `delete_profiles` names that still exists. One that a title still
    uses after the plan's moves isn't planned: a note names the titles (1.2.8), and no search looks at those titles in
    any lane (`leaving_profile`), since nothing scores that profile any more. One that the arr itself keeps (an import
    list or a collection uses it) is said, and the Apply goes on; the config check then fails (and names it when that is the only change left);
  - `PUT /movie/editor` / `/series/editor` `{movieIds|seriesIds: [...], qualityProfileId}` in batches of 200: the
    planned moves, each title moved only while it is still in the profile the plan saw (a hand-added move is refused).
    Not planned, and said in the plan and the config check (`hold_unsafe_moves`, 1.2.8): a move into a profile of
    `delete_profiles`, into a `· Keep` this library's plan doesn't set and that has Upgrades Allowed on, or into such an
    Efficient, Lossless or style copy that nothing scores. The title stays where it is, and the upgrade search still leaves a
    movie alone that belongs in a Lossless copy, and a title of the Keep list that can't move to its Keep copy (`keep_held_ids`,
    asked again right before each search): both stay where their file can be replaced. The check passes and names them in its
    result, amber on the page. Either one pauses queue cleaning, like a movie that waits for Apply (`to_lossless`, `from_lossless`, `to_keep`);
  - the size floor (`PUT /qualitydefinition/update`, or the profiles on Sonarr 5).

  - **Whose formats these are (1.1.10).** `<state>/format-owners.json` (`arrtool_parts/owners.py`; names, ids, hashes
    and scores only) says per library which formats Optimizearr made. Only `apply` and `restore` write it, never the
    page. A plan renames, rewrites and deletes only a format the record proves, or one the config names (`adopt`,
    `delete_cfs`, *Delete formats this tool didn't build*). A format of the owner's that does the job of one of ours
    stays, and the plan sets it to **0** in the profiles it scores, inside the same `PUT /qualityprofile/<id>`; the
    old score is recorded first. `keep_formats` keeps it scored. A 4K profile that isn't named is never touched.
    With no proof for a name and other conditions, or a record that can't be read, that library plans nothing and says
    why; the others go on. The same goes for a library where `score_profiles` or `quality_profiles` names a profile the
    app doesn't have (1.2.8): `verify` and `drift` fail with that reason, so the search stays locked.
    Each Apply and Restore also keeps the record as it left it beside its own backup
    (`format-owners.after`), so a record that is gone is taken from the newest one. A Restore replaces the record only
    after its last write, and sets a damaged one aside (`format-owners.json.bad-<time>`). A library that left Managed
    before its first record is asked the same questions, against what Managed builds. `keep_formats` on a format an
    Apply already set to 0 gives its recorded score back, once. Undo: when a library leaves Managed, the next plan sets our scores to 0 and gives back
    the recorded ones (a score changed since stays as it is), or Restore.

  Each plan row for a format that changes names the release groups added and removed, or the condition that changes
  (`diff`, part of what apply works out again and compares: a plan file with another one is refused).
  Libraries go one at a time, each checked after its writes. The first one that fails, in a write or in its check, ends
  the run: nothing is sent to the libraries after it. The line `WHERE IT STOPPED:` (output and `apply.log`) names those
  done, the one that failed and those not touched, and the Apply card says it. A read-back that
  gets no answer after a library's writes ends it the same way, as `sent, not checked`.
  A stop signal between two of these ends it part-way: the output and `apply.log` say so and name the restore command.
  The plan made after a library's writes must be empty. Two things may be left (1.2.8), and the output then says
  `part 1 of 2`: what a held round held back, and unused formats that only this Apply set to 0. A third is the delete of a
  profile the arr kept: the output names it and how to end it. Anything more is a failure.
  A format that is rewritten keeps its *Include Custom Format when Renaming* as it is in the app; only a config that
  turns it on changes it. A format in `zero_formats` is never deleted as unused.
  With Report only on, `apply` and `restore --apply` refuse before they back up or drop `verified.json`.
  
  Its journal (`<backup>/journal.jsonl`, attempt → ok / error / unknown) keeps each body as a summary (ids, name,
  plain values, list lengths), never a full record. Undo is `restore <backup> --apply --understood` from the pre-apply backup,
  which holds the full records.
- **A restart in between** (1.1.9). The service saves a record before it queues an Apply, a restore or a rename, and at
  each phase (waiting, writing, copying, checking): the plan's id, who pressed it, the backup and library. Never a key,
  a title, an argument or an app's record. At the next start an open one becomes its plain result with the next step, a
  To fix row and a push. A cut-off Apply says how far it got, from its own `apply.log` (1.2.3): *Done: a. Part way: b. Not
  touched: c.* With no log, or one whose last line was cut, it says that it can't be told. It is never run again by
  itself; only the config check after a finished Apply is (it reads).
  When the last Apply or restore on a library didn't finish, the next one's result names the older backup too, with its
  own **Restore…**: the newer one holds the library half written.
  That ends when a config check that read the library passes, or a later Apply or restore leaves it right. A rename
  preview that a restart cut off sends no push: it only reads.
- **Apply from the page** applies exactly the plan file whose summary the page rendered, by the id the page gave it,
  never a path from the request. It must:
  - need the login (a session, as the arr apps: no second password prompt; Log out everywhere…, after its amber
    confirm page, ends every session, on every browser) and show a confirm page on every Apply that says what it
    will do; the Apply goes through only with that page's own single-use token (1.1.0, Page security → "Big
    confirms need their confirm page"), so `confirmed=1` alone never applies;
  - refuse when no password or token is set, since the page is then open to anyone on the LAN;
  - never pass `--confirm-deletes`: a plan with a `FORMAT DELETES` block shows the CLI command instead;
  - pass `--confirm-demotions` (1.1.1) only after its own danger confirm: a plan whose `FILES DEMOTED` block lists
    files on disk that would drop into upgrade targets, or says the check couldn't run (no audit, or a library
    missing from it), shows that list on Changes and gets a red Apply confirm with a tick box ("I read the files
    demoted…"). The confirm page carries the list's digest as a field, bound into its single-use token; the
    service refuses without the tick or with another digest, checks the digest again when the Apply job runs, and
    only then adds `--confirm-demotions`. `apply` itself scores the files again from live and the snapshot and
    refuses when its list differs from the plan's (run plan again), or when the flag is missing;
  - never run while the sweep is running or its lock is held. The service's own upgrade search is asked to pause (1.1.3,
    the owner's decision of 2026-12-22; Apply only, Restore and the Naming fix still refuse): the press queues the Apply,
    `tick` writes `sweep.stop` once the Apply is next in line, and the Apply runs only after that process has ended. Every
    refusal is checked again then, the lock included. After `APPLY_SWEEP_WAIT` (5 minutes) nothing is applied, and an alert
    says so. The search starts again by itself after its pause (`sweep.pause`), only if the config check passed; one the
    owner stopped stays stopped. A sweep started outside the page still refuses the press;
  - run `arrtool.py apply` as a subprocess, so every refusal in `apply` still runs;
  - record who-and-when in the job log and show apply's output and the verify result on the page.
  - a plan of staged changes and its Apply run from a copy of the staged config. That run is told where the live
    `secrets.json` is (`--secrets <path>`, 1.1.3): the file is only read there, never copied beside the copy, and no key
    is in an argument;
- **Staging** writes only files under `/config/pending/`, live only after Run plan → Apply:
  - Changes to apply: rank moves, score overrides, decisions. A rank move (`/changes/move`) is staged from the Ladder
    only (1.1.2, the owner's decision of 2026-12-21): its **Move a release group** form, its Suggested ranks and its
    Ranks in use Stage buttons, each with `back=ladder` and `lib` (where the press lands, a checked name); What if,
    Changes, To fix (Stage: block this group), Other guides only link to it with the move
    filled in by a GET, and `tests/test_1_1_2_ladder_only_staging.py` renders every demo page to prove no other page
    has a form for it, nor for a rank's place, a legacy label or your own ranks. It stages only the move into the pending `rank-moves.json`
    (group → rank, plus removals; tier `shipped` takes the owner's move out), never a copy of the tier data; Apply
    copies it to `/config/rank-moves.json` (the old file kept in `state/config-backups/`), and arrtool lays it on the
    shipped `data/tiers.json` whenever it loads. A move that would take the last group out of an x265 rank is
    refused at staging, and so is a change (a move back to this version's rank too) that would leave another staged
    or saved move unused (Remove on Changes runs the same check: taking a staged move away that a later move needs
    is refused, nothing removed); a saved `rank-moves.json` that holds one has it left out, said on Ladder → Groups → Ranks in use
    ("not used: why"): a rank with no group would match every x265 release. **Stage the conversion**
    (`POST /changes/convert-tiers`; on the Ladder only since 1.1.2, the owner's decision of 2026-12-21, with
    `back=ladder` and `lib`, a checked name, which only say where the press lands; Changes links to it)
    stages an old full copy `/config/tiers.json` as rank moves, one line per group, worked out from that file and the
    shipped data only; while the copy is in use any staged move brings the conversion with it. On Apply, once
    rank-moves.json is live, the old copy is kept in `state/config-backups/tiers-<date-time>.json` and removed, so it
    is no longer read; until then it stays the tier data in use. Undo: stage the move back, or copy the kept file back
    to `/config/tiers.json` and remove `/config/rank-moves.json`. No arr is called. A move for one library only
    (1.0.8: `/changes/move` with `library`, a Managed library of the config, else refused) is the same staging into
    the same file, under `libraries` (schema 2); it never replaces a move for every library, nor the other way round.
    A file with no library move is written as schema 1, stamped `written_by`; a schema this version doesn't know is
    refused in words, never rewritten. Each library move keeps `where`, a 12-hex-digit fingerprint of the library's
    app and host:port (never the address): a library added later under the same name on another server doesn't use
    it (Ranks in use says "not active", and verify fails for that library until it is taken out). A move whose library
    is gone or isn't Managed is shown as not active with no Stage button (`/changes/move` refuses a library that isn't
    Managed); it is taken out by making the library Managed again and staging it back, or by Roll back….
    Undo: **Stage: every library's rank** on Ranks in use, or Roll back….
  - **Your own ranks** (the Ladder's Your own ranks, the old Organize page's until 1.1.2; 1.0.9: `POST /changes/custom-tier`, `instance`, `do` = add | edit |
    remove | up | down | place, `key` (the rank's name, for all but add), `name`, `groups` (space or comma
    separated), `codec` = any | x265 | x264, `place` (a place token of that library's ladder, as Rank it like)) stages
    one entry of that library's `custom_tiers` into the pending `instances.json`, never an arr call. Only a Managed
    library of the config; Read only, Language guards only and add-on libraries are refused. Name and groups are
    checked by fixed patterns (`CUSTOM_TIER_NAME_RX`, `CUSTOM_TIER_GROUP_RX`, ending in `\Z`); a legacy label, a group
    in another of the library's own ranks and a group that is the only one in its x265 rank are refused. Cap: 12
    ranks a library, 40 groups a rank, score 0 to 10000 (`custom_tier_errors`, also the config check). A group the
    library still ranks gets a staged library rank move to `none` in the same press (the usual `/changes/move` checks,
    `move_refusal`); the moves and the rank are written together under the pending lock, and if any part fails (the
    staged config must load in `arrtool.Model`, build and pass the ladder invariants) everything staged by that press
    is put back. Add, edit and remove need a confirm page (`confirmed=1`; remove is amber); up, down and place stage
    at once (a score change of one of the owner's own rows, as Rank it like does). Journaled before the write (`custom-tier:<do>`,
    attempt → ok / error: library, rank name, score, the groups moved and the file only). Undo: Unstage on Changes before Apply; after Apply, stage the
    old place or Remove…, or Roll back… (instances.json is kept in `state/config-backups/`). A removed rank's format
    is scored 0 by the next plan, never deleted.
    Remove… doesn't take back the rank moves to `none` that adding the rank staged: its groups stay on "no rank" in
    that library until the owner moves them back (What if, or Stage: every library's rank). The remove confirm page
    says so.
  - **A shipped rank's place in one library** (the Ladder, the old Organize page until 1.1.2; 1.1.1: `POST
    /changes/rank-place`, `do` = up | down | place, `instance`, `key` (an x265 rank key), `from` = ladder
    (or none) and `place` only with `do=place`: `top`, `with:<rank>`, `above:<rank>`,
    `below:<rank>`, `own` or `default`; 1.1.3: with up or down also `shown`, the score the page showed: a rank moved
    since, in another tab, is refused; `rank_place_refusal`, each field by a pattern ending in `\Z`, no other field)
    stages that library's `rank_places` into the pending `instances.json`, never an arr call. Only a Managed library; a
    rank the library scores by hand (`score_overrides`) or one another rank is placed with is refused. Place takes only
    a token from the rank's own list (`rank_place_options`). 1.1.2 (the owner's decision 2 of 2026-12-21): `above:` and
    `below:` are form tokens, never stored: the server takes the rank out of its level and puts it just above or just
    below the named rank's level, and every level then takes, best first, the default scores the levels had
    (`ladder_reorder`), so nothing ties that didn't; each rank whose score moves is staged `slot:<rank>` (that rank's
    default score, `rank_places`; `rank_place_errors` checks it) or back to its default, all in one write, all or none.
    Up and Down swap the rank with the level above or below it (the same reorder), drawn only where the swap keeps the
    ladder's invariants (`ladder_steps`); a rank that shares its level gets no swap. `with:<rank>` (same level, a tie)
    is only ever the owner's pick from the list. The staged config must load, build and pass the ladder invariants. It
    stages at once, no confirm page (a place, as Rank it like); a page-script route since 1.1.2 (in `JS_POSTS`,
    approved by the owner on 2026-12-21, staging only). 1.1.8: a staged score of the owner's own goes over the rank's staged place, which stays in the list with
    it (`linked_edits`: one row, one Unstage). Undo: Unstage on Changes or the Ladder before Apply (every rank the
    move shifted, together); after
    Apply, Place → its default place (and the ranks it swapped with), or Roll back…. The plan's FILES DEMOTED gate
    lists any file a place lowers. Styles (Preferences until 1.1.5) only reads (no form posts there).
  - **The Ladder's group move and "In every Managed library"** (1.1.2, the owner's decisions 2 and 12 of
    2026-12-21: `POST /changes/rank-order`, `RANK_ORDER_POST`: exactly `instance`, `keys` (one to twelve x265 rank
    keys, comma-separated), `to` (`above:<rank>` or `below:<rank>`; for one rank also `top`, `with:<rank>` or
    `default`), `from=ladder`, and `every=1` only when ticked; `rank_order_refusal`, each field by a pattern ending in
    `\Z`, no other field) stages the same reorder as just above / just below for the ticked ranks, in that library or,
    with `every=1`, in every Managed library where the ranks are (`ladder_order_libraries`; a Read only, Language
    guards only or rename-only library is skipped and the preview says so). The owner ticks ranks, picks a place and
    presses Preview the move (a GET of the Ladder: the new order, the libraries it stages in and the ones it skips,
    nothing staged); Stage this move on that preview is the only form that posts it. Every library's entries go in one
    write, all or none, recomputed from the staged config when pressed. Not a page-script route (not in `JS_POSTS`).
    Never an arr call. Undo: Unstage each line (one a library) on Changes or the Ladder before Apply; after Apply, move the ranks back
    or Roll back….
  - **Profiles page**: `POST /changes/profile` stages one `quality_profiles`, `delay_profiles` or
    `release_profiles` entry into `/config/pending/instances.json`. The staged config must load in `arrtool.Model`
    and build; protected libraries are refused; release profiles are Sonarr only; "Stop managing" only takes an
    entry out of the config (never a delete in the arr). No direct profile write from the page.
  - **Score thresholds** (1.1.2, owner decision 3): the same `POST /changes/profile`, section `thresholds`
    (`instance`, `min_score`, `until_score`, `min_upgrade`, optional `remove=1`, `back=ladder` from the Ladder's
    profile line), stages the library's `thresholds` (`minFormatScore`, `cutoffFormatScore`,
    `minUpgradeFormatScore`, no other key) into the pending `instances.json` (`Service._threshold_edit`): whole
    numbers in range (step at least 1), the minimum never over the until score, never a protected library or an add-on
    library without a pack; then the model check and, on a Managed library, the ladder's invariants. `remove=1` takes
    the three keys out (back to the defaults). No arr call; plan → Apply writes them in every scored profile. Undo:
    Unstage on Changes before Apply; after Apply, stage the old values (or back to the defaults), or Roll back….
  - **Bulk staging** (`POST /changes/overlay-bulk`): at most 50 ticked titles as Keep, Efficient or (1.1.1) one of
    the library's own styles (`styles`, by name: `STYLE_NAME_RX`, never Standard or another reserved word from page
    script) into the pending `overlay.json`; a ticked title whose library doesn't define that style is skipped with
    the reason; ids come from the audit snapshot or overlay.json, never the request. Its form limit (16 KiB) is
    raised for that endpoint alone. From To fix the ticks arrive as To fix row ids (each section's own bar, the same
    tick box as Hide selected): the page maps each to that row's library and arr id from its own To fix list, then
    stages exactly as above (same cap, same checks). From Storage's Space hogs (1.3.0, the owner's approval of 2026-12-29) the
    ticks are the rows that have their own **Stage: Efficient**, with 25 rows a page only, and the bar offers Efficient alone:
    same endpoint, cap and checks, and no button for the whole list.
  - **One title's style** (`POST /changes/overlay`: `instance`, `variant`, `item`, `title`, `year`, `back`): Keep,
    Efficient, (1.1.1) one of the library's own styles, or `Standard` (the way back out of them) into the pending
    `overlay.json`, the id resolved from the last audit (`_overlay_edit`); a style the live config doesn't define for
    that library is refused. No arr call; undo: Unstage on Changes.
  - **Deleted titles off the lists** (1.2.8, `POST /changes/unlist`: `instance`, `plan`): stages taking them out of the
    pending `overlay.json`. Which ones comes from the plan the page showed (`overlay_gone`: an id the library doesn't
    have, and no title there of the same name), never from the request; refused when a newer plan ran, or when the
    plan's answer held under 90% of the titles the last audit saw. The staged change's own plan looks at the library once more
    (`plan --unlisted`, 1.3.0): a title it has again leaves the staged change and one more plan runs (`_relist_back`). `OUTBOUND MOVES SUPPRESSED` itself is unchanged: moves
    stay held until a plan finds every entry. Not for page script (`JS_POSTS`). Undo: Unstage on Changes.
  - Stage: block this group on To fix is the usual `/changes/move` staging, pressed on the Ladder (the To fix row links
    there, filled in). Dictionarry's rows under the Ladder's Other guides (`/dict`, from `dict-watch.json`) and To fix's Dictionarry
    rows link the same way: a group Dictionarry bans
    that you rank → `lq`; a group it tiers that you list as LQ → `none` (out of LQ). Group and tier pass the usual
    `/changes/move` checks; nothing else is written.
  - **Format choices on Changes** (`POST /changes/format-choice`, `instance`, `name`, `choice` = keep | zero |
    claim | later; or `all=1` with `choice=keep` for every format the plan lists as not built by this tool; or
    `all=recommended`, with or without `instance`, for the recommended choice of every format that has none yet,
    worked out again on the server from the last plan file, never from the form, at most 200; or (1.1.10) `all=claim` with
    `instance`, **These are Optimizearr's**, for the names the last plan couldn't prove, read from the plan file) stage
    the library's `keep_formats` / `zero_formats` / `claim_formats` in the pending `instances.json`. Only a Managed library, and only a
    format the last good plan named for it (not built by this tool and still scored, or one of the library's own the
    plan sets to 0, renames or deletes) or one its config already lists; zero is refused for the library's own formats.
    Claim is refused for any name the plan didn't ask about, and is the only choice for one it couldn't prove. For the
    three names earlier versions used too (LQ, LQ (Release Title), Repack/Proper), while ours isn't there yet, the plan
    also asks: claim or keep, and Run plan works without an answer. Nothing
    reaches an arr until Run plan → Apply: `zero_formats` sets those scores to 0 as planned profile changes, and
    `keep_formats` keeps a format from being adopted, renamed or deleted. Undo: Decide later or Unstage.
  - **TRaSH "I disagree on purpose"** (`POST /changes/ack`, `key`, `on=1`) stages adding
    one `kind:group` key to `trash_watch.acknowledged` in the pending `instances.json`; **Un-acknowledge** (`on=0`,
    Other guides' Acknowledged list) stages taking one out. The key is checked against the last trash-watch
    report (adding: a row it lists, not yet acknowledged) or the live config's list (taking out); never free text.
    Plan → Apply writes it like any staged change; it changes only this tool's config, never an arr.
  - **Templates page**: `POST /changes/template` stages one TRaSH or Dictionarry quality-profile
    template as a `quality_profiles` entry, through the same `_profile_edit` and model check as the Profiles page.
    The form names the template by id only; its value is read again from `profile-templates.json` and only
    `QP_KEYS` are kept (scores never). Unusable templates, the wrong app, a style's copy of a profile and protected libraries are
    refused. The `profile-templates` job that fills the report only fetches public files and writes nothing else.
  - **TRaSH formats and size presets** (Templates page, no new write): `POST /changes/trash-format` stages one
    format (by TRaSH id, with the owner's score, -10000 to 10000) or a cf-group's required and default formats (score
    0) into one Managed or Language guards only library's `custom_formats`; `POST /changes/trash-sizes` stages one preset's
    qualities into `quality_sizes` through `_profile_edit`. Conditions come only from the vendored
    `data/trash-formats.json` (never the request, never the network); protected and Ladder libraries, unknown ids,
    formats the config check can't compile and a set `conflicts.json` names are refused; the model check then runs
    as for any staged change.
  - **Settings → Import settings** (`POST /settings/import`, then `POST /settings/import/stage`): the
    upload (multipart, 1 MiB, 8 MiB for a database) goes to `arrtool.py import --from TOOL -
    --json` on its stdin and is never written to disk; arrtool drops key, password, token, user name and address fields
    while it reads (snake_case or camelCase, any case; a secret word anywhere in the name), and a setting it can't
    map keeps only a number or yes/no, never a string. Only the proposal is kept (`state/import-proposal.json`, with a random id). **Stage these** names
    that id and the ticked parts; it stages one `kind: import` change in the pending `instances.json`, limited to
    the `sweep`, `queue_clean`, `qbit_writes`, `quarantine` and `leaving_soon` blocks and to `quality_profiles`,
    `quality_sizes` and `keep_formats` on libraries that are not protected. A writer switch (`enabled`, `apply`,
    `delete`, `protected_libraries`, `allow_protected`, `cleanup_enabled`, `add_import_exclusion`, `change_category`,
    ...; `IMPORT_NEVER`) anywhere in it is refused, and the model check runs as for every staged change. Plan → Apply writes it; no arr is called.
  - **Quality sizes**: the Profiles page's sizes form (`POST /changes/profile`, section `sizes`) stages
    one `quality_sizes` entry (a quality name and min / preferred / max in MB per minute) through the same
    `_profile_edit` and model check. Protected libraries are refused; Stop managing only takes the entry out of the
    config.
- **Quality sizes** (`quality_sizes`, opt in per library): plan lists each change (`QUALITY SIZE ...`);
  apply writes, reads every value back and re-plans to empty; verify and drift fail on a difference. Radarr and
  Sonarr 4: `PUT /qualitydefinition/update`. Sonarr 5 keeps sizes in the profiles, so there it is a
  `PUT /qualityprofile/<id>` per profile and the version gate refuses `/qualitydefinition/update` before the first
  write. A quality the arr doesn't have, or sizes that would end out of order, stop the plan. Protected libraries
  refuse the key when the config loads. The pre-apply backup holds the definitions (and the profiles), and restore
  writes them back. No schedule writes it: only the owner's apply.

### The file marker and its two-round rollout (1.0.9)

No new write shape: the 1.0.9 formats (`File on disk`, the three `x264 Bluray size` formats, `x264 Bluray (other group,
release)`, `x264 kept (listed group)`, `x264 kept WEB file, no service tag`, and the file-only condition on the Large
x264 formats) are ordinary custom-format and profile-score writes through plan → apply → verify. Only a **tiered**
(Managed) library gets them; ladder, add-on and Read only libraries get nothing new. `File on disk` scores 0
everywhere.

- **Round 1.** `plan` finds no `File on disk` (or one whose condition differs) and plans only that format and its
  0-point profile items. Everything else is held and printed as one note ("held until part 2: N format, M profile
  changes (the file marker must be proven first)"). Applies to a new library too. It changes no score.
- **Round 2.** With the marker there and the rest missing, `plan` reads the live arr first (GETs it already uses:
  `/customformat`, `/moviefile` or `/episodefile`, `/parse`): up to 3 stored files list `File on disk`, and `/parse` of
  a test release title, with and without `.mkv`, does not. Pass: the full desired state is planned. Fail: `plan`
  **refuses** (`Abort`) and says which check failed and the way out, `instances.<name>.features.file_marker: false`
  (keeps 1.0.9 without the size rules and without the marker; nothing has changed). A library with no file yet
  proceeds with a note, and `verify` checks the marker once one exists. `apply` re-checks right before it writes
  round 2. The stage is read from the live arr each time, never stored: it is in the plan's ops (`rollout`), so
  apply's re-derived ops must match it. It is not in `desired_hash`: a verify pass between the rounds stores
  `rollout_pending` in `verified.json`, and the round-2 apply drops `verified.json` (as every apply does), so the
  sweep stays locked until verify passes again after round 2.
- **Between the rounds** `verify` runs its usual cases plus X9 a, b and d, passes with `warn ROLLOUT: round 2 of 2
  pending on <library>: plan and Apply again` and prints `VERIFY PASSED - sweep unlocked ... (rollout round 2
  pending: <libraries>)`; that is safe because round 1 changes no score. The plan holds every change between the
  rounds, so "live differs from desired" can't see a hand edit there: each apply records, per held library, a hash of
  the arr's formats, profiles, quality sizes, media management, delay and release profiles and tags as it left them
  (`applied.json` `rollout_held`, the plan fingerprint), and verify **fails** (sweep locked) while live differs from
  it, or when there is no record (round 1 applied by an older build): plan and Apply round 2, whose plan shows every
  change. `drift` exits 1 ("changes pending", rollout round 2 pending): never "done".
- **A library's first Apply (1.1.3).** Before it, and between its two rounds, a library has none of the ladder's
  formats, so `verify` can't pass. It then says `VERIFY WAITING - the sweep is locked until setup is applied: <library>
  (not applied yet | part 1 of 2 applied)` and `drift` says `DRIFT WAITING`; both still exit 1, no `verified.json` is
  written and the sweep stays locked exactly as after a failure. It is only said for a library that has no rank format
  and no full Apply or passing verify on record (`library-setup.json` in the state folder), and between the rounds
  only while live is what round 1 left. A hand edit, a failed marker check (X9), a score that breaks a rank rule or an
  app that doesn't answer, also one that stops in the middle of the check, is still `VERIFY FAILED`. With no Managed library at all and at least one that answered,
  `verify` says `VERIFY NOT NEEDED`: exit 1, no `verified.json`, the sweep locked, the same as waiting. After round 1 the page queues the second **plan** by itself (a
  plan only reads); the second Apply is the owner's button, as every Apply is.
- **A movie that waits for its Lossless copy (1.2.7).** On 2026-12-28 the owner agreed that this one difference no longer
  fails the check. In a Managed Radarr library, a planned move from a base profile to that profile's Lossless copy (and the
  copy's profile, when only such a move needs it) is counted apart: `verify` passes with `(1 movie waits to move to its
  Lossless copy: plan, then Apply)`, and `drift` ends clean with the same words. `lossless_waiting` proves each move again on
  what was read. A title in a profile that isn't in the list, a movie listed twice or two profiles with one name count as
  before. Every other difference still fails, also beside such a movie: a move into Keep or Efficient, a
  score, a format. The move itself is still only made by Apply.
  **1.3.1, the way back** (the owner's yes of 2026-12-30): a planned move out of a Lossless copy into its own base profile, which
  has to be there already, is counted apart the same way (`lossless_leaving`): `(1 movie waits to leave its Lossless copy: plan,
  then Apply)`. Proven again: the file's video and audio were read, and it is no x264 file with a lossless track. A move out of
  Lossless into Keep or Efficient still fails the check.
  The upgrade search never sends such a movie, whichever way it waits, in any lane (`hold_lossless`), and asks again right before each search
  (`lossless_now`). `left_alone_now` (1.2.8) asks the same way whether the title, its season and its episodes are still
  monitored, and what its tags say, whether its profile is one that `delete_profiles` names, and, with `sweep.skip_keep`,
  whether it is a Keep one. 1.3.0: a Keep one whose Upgrades Allowed is on is left alone with `skip_keep` off too
  (`keep_left_alone`), and a title whose profile allows no upgrades now is searched for a missing file only. A library or a
  movie that can't be read for it isn't searched. Never widen it to another kind of move.
  The yes is for the upgrade search alone. Queue cleaning's own removals stay paused in every library while such a movie
  waits, either way (`lossless_hold`, from the check's line and `verified.json` `to_lossless` and `from_lossless`), since a removal can make Radarr search
  for that movie. A title of the Keep list whose move there is held pauses them the same way (`keep_hold`, `to_keep`, 1.2.8).
  "Not an upgrade" stays held in every library too, also for the page's **Remove the N flagged downloads…**.
- **A title that arrives between plan and Apply (1.2.7).** `apply` still compares the plan with one made now. Only a move of
  a title the plan didn't move, a copy only that title needs, and how many changes a held part counts are left out of the
  compare, of the demotion check and of the check after. Such a title isn't moved: the next plan has it. The plan keeps the
  ids of the titles it moves on their own (`moved`), so a move taken out of the file by hand still fails the check after the
  writes, as does a title that something else puts in another profile while Apply writes.
- **An update's own changes (1.1.6).** When only a new version's formats or rank data differ from what the apps hold,
  `verify` says `VERIFY WAITING - the sweep is locked until you apply: Optimizearr X has N changes to apply in M
  libraries`, and `drift` says `DRIFT WAITING`. Both still exit 1, `verified.json` is taken away and the sweep and the
  queue removals stay held, exactly as after a failure. It is only said when it is proven (`last-match.json` in the state
  folder, written after an Apply, a passing verify or a clean drift): the config (only what can change a
  format, a score, a profile or naming: the libraries, `ladders` and `decisions`; not, say, a changed schedule), the
  title lists and the rank moves are the ones of the last match, the tool or its data isn't, and every format, profile
  and setting to change is still exactly as it was then. With no record, or with anything changed in the app, it is
  `VERIFY FAILED` and `DRIFT:` as before. A drift that finds only the update never closes a failed config check, and
  one that finds edits after the config check takes the update's row away and says the edits in red. The first update to 1.1.6 has no record yet, so it can still say failed once.
- **An empty library locks only its own searches (1.1.6).** A Managed library with no title in it is tested with a
  made-up one, the same cases with the same pass (Sonarr 4 lists a name's formats without a series). Where the app's
  parser lists no format at all without a title it has, those cases can't run. Then, and only then, `verify` still
  passes for the other libraries: it prints `warn <library>: no title in it yet …`, ends `VERIFY PASSED - …
  (empty, not searched yet: <libraries>)` (amber on the page) and stores the name under `empty` in `verified.json`, not
  under `instances`. The sweep leaves that library's searches out, and queue-clean keeps its "not an upgrade" downloads.
  Everything else of that library (formats, scores, sizes, an empty plan) is still checked. Any failure there or in
  another library, or no other library that could be tested, locks the whole sweep as before.
- **verify X9** (every tiered library with `file_marker` on): a. `File on disk` exists with the exact condition at 0 in
  every scored profile; b. up to 3 stored files list it; c. one listed-group x264 1080p file lists `x264 kept (listed
  group)` (a note if none); d. `/parse` of the synthetic unknown Bluray title, with and without `.mkv`, lists none
  of `File on disk`, `Large x264 (other group)`, `Large x264 Bluray source`, `x264 kept (listed group)`. Only the
  `File on disk` part of d can really fail: `/parse` sends no size and the test group (NOGRP) is unlisted, so the
  Large and kept formats can't match the test title whatever the marker does; d proves that the arr strips the
  extension from a release title. The offline tests (MemArr) prove the code path, not the arr's parser; e. one big
  unknown-group x264 file lists `Large x264 (other group)` (a note if none); f. a count of files whose extension is
  not in the marker's list (they score as releases; a note, never a failure). Any failure: VERIFY FAILED, sweep
  locked.
- `large264: false` on an instance removes the three Large formats and the lift, and gives the size bands to listed
  groups only (nothing would give an unknown group's file its band back); `features.file_marker: false`
  removes every format above and the file-only condition, and keeps the re-scored x264 tiers, Hulu and LEGACY264.
- The `dist/` exports for Recyclarr, Configarr and Profilarr are not gated: importing them gives file-only Large x264
  and the size rules at once, in one sync.

## The page's own config (Settings)

- A config save (Schedule, Notifications, General, Integrations, Rules, **Turn on and run now…**, **Turn delete on…**,
  **Turn quarantine on…**) shows a confirm page first (a save with a danger tick box goes through only with that
  page's own single-use token, 1.1.0: Page security → "Big confirms need their confirm page"), is refused while a
  staged change sets one of the same keys
  (`Service._staged_clash`; any other save goes ahead and the staged files are made again from the new config, the
  last plan marked out of date), is refused while a running Apply will put its own `instances.json` in place
  (`Service._apply_holds`; Report only **on** never waits), must pass `service_config` and the arrtool model check before anything is written,
  keeps the old file in `state/config-backups/`, and never touches an arr. A library's Type on Settings → Libraries:
  **managed → Read only** is saved at once as this same save (backup, model check; the plan has nothing to do for a
  Read only library, and its formats stay in the arr), taking out any mode change staged for that library first (and
  staging it again if the save is refused); **Read only → Managed** is not saved there: it is staged on Changes to
  apply (`kind: "mode"`) and planned and applied with the rest (the first-start config and the setup wizard still save
  it). The server decides that: any `general` save holding a `mode_` field stages, whatever tab or `next` the request
  names (the wizard's Save writes its modes through its own `wizard_save` call).
- Every Settings form carries a hidden `cfg_stamp` (`settings_stamp`: a hash of the config's `config_stamp` and the
  staged edits it was drawn with). A save whose stamp no longer matches the file and Changes is refused ("Something
  else changed these settings since you opened this page. Your changes weren't saved: make them again.", on the tab
  and card it came from, with a Reload this tab link; a card whose typed values come back says they are still in its
  fields instead, with no Reload link), so a second tab can't undo another tab's save or a staged change;
  `save_config` checks the file's stamp again under its lock. Settings and the wizard reload a changed file as they
  draw (`Service.reload_if_changed`, the tick's own `_maybe_reload`), so a page drawn after a hand edit carries the
  file's stamp and saves; one drawn before is still refused. Without a stamp (a scripted post) a pick back to the live
  mode never takes a staged one out. The form's checks run again on the file as `save_config` reads it under the
  lock (as the wizard's Save does): a library taken out by hand since is refused in words, never an HTTP 500. The file
  is read as bytes, kept in the backup as those exact bytes, and must be UTF-8: a file that isn't is refused ("fix the
  file by hand"), not rewritten.
- **One variable, one consumer.** A variable a key, token, user name or password is read from is named by one
  library, one app block or one notification target only: a key saved for it goes to every address that names it.
  `key_env_taken` (on `arrtool.key_env_user`) is the one check, with the same words everywhere: Add a library, the
  wizard's Add by hand and its hand-added libraries against the apps it sets up (`wizard_add_hand`, `wizard_preview`,
  `wizard_clean`, `save_key`), an Integrations card's variable fields that change or are filled in by default
  (`block_key_env_check`; a block's own fields, such as qBittorrent's key, user name and password, don't count against
  each other there, but its user name or password may not share its key's variable: `own_key_env_clash`, for any
  block with a key field and a user or password field) and Add a notification target (a target's own variables are
  all different). A hand-added library `wizard_clean` drops for a clash is kept by name and variable only
  (`draft.dropped`, until the wizard is past step 2), and step 2 says which library or app reads its variable. Only a newly named or changed field is refused: two libraries that
  already share a variable in an existing config stay as they are. The hint names the blank field's variable only
  when it is valid and free, else a free one.
- **Rules → Quarantine rules: Turn quarantine on…** (`quarantine_on`) sets only `quarantine.enabled`: on is a red danger
  confirm (what becomes possible, where files go, the undo) with a tick box (`understood`) the service checks;
  **Turn off…** is a plain confirm. `quarantine.cleanup_enabled` is never set here. Undo: Turn off.
- **Schedule saves only what changed (1.1.2, the owner's decision of 2026-12-21).** The Schedule form still posts
  whole (about 475 fields; it works without script, and the server never depends on script sending fewer), but
  `config_mutation` compares each job's fields (on, when, the apply tick, the time limit, posters a night) with the
  config as it is, and writes a job's key only when its field differs: a key the file sets to its default value, or
  any job the owner didn't touch, stays exactly as written. The form carries `sched_seen` (`schedule_seen`: a
  fingerprint of `service.jobs` and the Schedule's sweep keys, `SCHEDULE_SEEN_RX` ending in `\Z`); a schedule changed
  since the page was drawn is refused in words (`SCHEDULE_STALE`) at the confirm and again on the file under the
  save's lock, and the page comes back fresh, never with the old values typed in. A writer turned on keeps its red
  confirm and tick box (`schedule_turning_on`, `SCHEDULE_UNDERSTOOD`), as before.
- **Schedule → Upgrade search** also saves `sweep.quiet_hours`, `sweep.batch`, `sweep.pause` and
  `sweep.max_searches_per_day` (`sweep_pace_form`, only the keys that changed; blank puts the default back).
  1.3.0: also `sweep.extra_searches_per_day`, a whole number from 0 (none) to 20 (the default; `EXTRA_SEARCHES`): searches for
  the cutoff and missing lanes together once their shipped daily numbers are used up and no title of another lane is left. They
  are ordinary searches: every cap, pause, guard and refusal below holds for them.
  And `sweep.max_gb_per_week`, a whole number from 0 to 100,000 (blank or 0: no limit, the default): it only makes the search wait.
  1.2.9: also `sweep.root_free_margin_gb`, a whole number from 10 (the default) to 50,000. A lower one is for the config
  file only, and the page keeps it as it is.
  It saves the three fix lanes and own_score too, `sweep.lanes.language`, `hdr`, `badfile` and `own_score`
  (`sweep_lanes_form`: a whole number 0 to 5,000, only the lanes that changed; blank or 0 takes the key out, which is
  off; every other lane is kept as written). One of them going from off to a number of searches a day is a writer
  turned on (below). They only search. And `sweep.own_score_under` (1.2.0, `_own_score_form`): a whole number for each
  library own_score may search, blank takes it out; a new or raised number is a writer turned on too. And `sweep.skip_file_only` (1.0.10, the **skip titles a search can't fix**
  tick, `sw_fo_shown`/`sw_skip_file_only`): ticked sets it true, unticked takes it out (off, its default); a `false`
  the file holds stays while unticked. It only makes the search skip titles, so it is a plain save. So is
  `sweep.wait_while_watching` (1.3.0, `sw_ww_shown`/`sw_wait_while_watching`): it only makes the search and the integrity scan
  wait. The same goes for
  `sweep.hold_hdr` and `sweep.hold_lossless` (1.2.9, `_sweep_holds_form`: a tick per library, `hold_shown`): ticked sets
  that library true, unticked takes a true out, and only an explicit true counts.
- **Integrations** only reads the fields listed in `INTEGRATION_EDITORS` for one block and keeps every other key of
  it. None of them turns a writer on (`WRITER_SWITCH_KEYS`, checked by a test): `qbit_writes.*`,
  `leaving_soon.enabled` / `delete` / `plex_promote`, `quarantine.*`, `queue-clean.apply`, `allow_protected`,
  `queue_clean.remove_from_client`, `queue_clean.slow_blocklist`, `queue_clean.remove_left_behind`, `cross_seed.trigger_after_upgrade`,
  `integrity_scan.replace_corrupt` and
  `sub_audit.low_score_real_groups` keep
  their own buttons and danger confirms. Keys are never fields of the card's form, only the names of the variables that
  hold them, and those sit in the card's closed **Advanced** fold: a blank one is named for the owner (below).
  The Prowlarr card (optional, also the wizard's step 5) holds only its address and `api_key_env`; the wizard, which
  sends only the address, names `PROWLARR_API_KEY`. The Transmission, Deluge and rTorrent cards hold only the keys
  `DL_CLIENT_KEYS` allows and run arrtool's own block check (`dl_client_conf_errors`) before the confirm page. None
  of their fields turns a writer on: each card's one writer switch (`transmission.writes`, `deluge.writes`,
  `rtorrent.writes`, below) is its own danger confirm, shown once the card is set up. A Name for its … field a block can't
  do without, left blank, gets the default name the line under it shows (`env_placeholder`, the same
  `DEFAULT_KEY_ENV` name the wizard gives), or the next name nothing else uses (`free_key_env`) when another setting
  holds that one; a download client's optional login is named only when one is pasted on the confirm page. Like every config save, the model check runs before the confirm page as well as in `save_config`;
  a refused card comes back open with what was typed (a variable name only if it is one, an address only with no
  `@` or `?`: never a key). An address can't be blanked on a configured card: **Remove X…** (`integration_remove`)
  takes the whole block out through the same config save (confirm page, staged-clash check, model check, backup,
  service log line); a Rules block has none. The block's saved keys that no other block names are removed from
  `secrets.json` right after the save (`block_keys_going`, then the wizard's `wizard_drop_unused_keys`); the confirm
  page names each variable, and the service log says each by its variable name only. A variable field that changes or
  is filled in by default must name a variable no library, other app or notification target uses (one variable, one
  consumer, above). A Plex, Jellyfin or Emby save or
  Remove… never moves a Leaving Soon library to another server (`ls_keep_servers`): a library with no `server` of
  its own gets the one it uses now written by the same save, and the confirm page names it; libraries on a removed
  server are named as stopping. Undo: save the card again, or Config backups → Roll back (a removed key is saved
  again on Settings → Keys).
- **Integrations → Bazarr / SABnzbd / NZBGet: several servers** (`MANY_BLOCKS` = `arrtool.LIST_OK_SECTIONS`; a test
  lists them, and no other block gets these forms). Each is the same config save (confirm page, staged-clash check,
  model check, backup in `state/config-backups/`, service log line); none contacts an app or turns a writer on.
  - **Add another X…** (`integration_add`: `block`, `url`, optional variable names, Bazarr's `lib~N` ticks):
    only once the block has an address; a plain block becomes a list whose first server keeps every key it had
    (its address and variables, so its saved key still works) and is named after the block; else one server is
    appended. At most `INTEGRATION_MANY_MAX` (6). The new server is named `block2`, `block3`, ... and reads
    `BLOCK2_API_KEY` (`NZBGET2_USER`, `NZBGET2_PASSWORD`) unless the form names other variables; a variable anything
    else uses is refused (`key_env_taken`). An address already one of its servers is refused; libraries must be
    Radarr or Sonarr libraries in the config.
  - **A server row's Save…** (`integration_server`: `block`, `server`, then only `SERVER_FIELDS`: the address, the
    folders for SABnzbd and NZBGet, Bazarr's lowest score and its libraries as tick boxes): that one entry of the
    list is changed, every other key of it and every other server kept. The server must be one of the list's
    names (`SERVER_FIELD_RX`, then `block_confs`); its address can't be blanked or be another server's. Variables
    are not fields here (they are fixed when the server is added).
  - **Remove this server…** (`integration_server_remove`: `block`, `server`): that one entry out of the list (a list
    of one stays a list; the last server goes with Remove X…). Its saved keys that nothing else names are removed
    from `secrets.json` after the save (`keys_going_after`, then `wizard_drop_unused_keys`), named on the confirm
    page.
  Undo: Add another… or Remove this server… again, or Config backups → Roll back (a removed key is saved again on
  Settings → Keys). Every reader of these blocks goes through `arrtool.block_confs` (a test fails on any other read),
  so each server is read, and each server's folders are Usenet folders (`usenet_client_dirs`).
  qBittorrent (`qbit`) takes the same three forms (its row fields: the address and `path_map`; its variables
  `QBIT2_USER` / `QBIT2_PASSWORD`; a name is `qbit` or starts with it, `QBIT_SERVER_RX`), and Add another
  qBittorrent… is offered only once the first has an address (with several, every server needs its own). A new
  server's buttons are off. What several servers change for torrent writes is under
  [qBittorrent writes](#download-clients) below.
- **Integrations → qBittorrent → a server's row: Turn qBittorrent NAME buttons on…** (several qBittorrents; the
  `writer_switch` save with `switch=qbit.writes` and `server`, `QBIT_SERVER_SWITCH`, `qbit_server_switch_mutation`):
  sets only that one server's `writes` key in the list (every other key and server kept), never on the server named
  `qbit` (its switch stays `qbit_writes.enabled`) or on a plain block. The server must be one of the list's names at
  form time and again at save time. Turning it on is the same red danger confirm with the tick box (`understood`),
  checked by the service; Turn off… is one plain save. Roll back… lists it (`writers_turned_on`, key
  `qbit.writes:NAME`). Undo: Turn off.
- **Integrations → qBittorrent: Turn qBittorrent buttons on…** (`qbit_writes.enabled`), **Integrations →
  Transmission / Deluge / rTorrent: Turn Transmission buttons on…** etc. (`transmission.writes`, `deluge.writes`,
  `rtorrent.writes`; the confirm also says what that client can't do) and **Rules → Queue cleaning
  rules: Turn removing from the client on…** (`queue_clean.remove_from_client`, on unless set false) and **Turn blocklist and search on…**
  (`queue_clean.slow_blocklist`, on unless set false), **Turn removing leftovers on…** (`queue_clean.remove_left_behind`, off) are the
  `writer_switch` save (`writer_switch_mutation`, `PAGE_SWITCHES`): it sets only
  that one key, through the same config save (confirm, staged-clash check, model check, backup). Turning one **on**
  (off to on, as the tool reads it, `page_switch_on`) is a red danger confirm that says what becomes possible (the
  client's buttons, each behind its own confirm, and the torrent jobs already set to write that start at
  their next run; or that queue cleaning deletes removed torrents' files, only torrents nothing else uses, never
  Usenet data; or that a slow torrent's release is blocklisted and searched again), with a tick box (`understood`) the service checks; **Turn off…** (for
  `queue_clean.remove_from_client`: **Keep files in the client…**) is one plain save. Undo: Turn
  off; files already deleted stay deleted. Roll back… counts them like every writer switch (`writers_turned_on`).
- **Settings → Rules → Files and checks** (1.0.5) are more `integration` saves, the same gate as every Rules card
  (`INTEGRATION_EDITORS`, `RULE_CARDS`: confirm page, staged-clash check, model check, backup): `quarantine`
  (`max_per_confirm` 1 to 100, `expire_days` 7 to 3650), `integrity_scan` (`files_per_run`, `timeout`,
  `decode_seconds`, `recheck_per_run`, `max_minutes`, `lidarr`), `detect_deletions` (`max_per_run` 1 to 200), `fleet` (`file_loss_alarm`,
  `failing_hours`), `watch_audit` (`unwatched_days`, `rewatch_plays`) and `sub_audit` (`languages`). Only those
  fields are read; every other key of the block stays (`quarantine.roots`, `detect_deletions.instances`,
  `watch_audit.variant_rules`, `sub_audit.instances` stay file-only). Blank takes the key out (its default). None is a
  writer switch (`WRITER_SWITCH_KEYS`, checked by a test). Undo: save the old value again, or Config backups → Roll
  back.
- **Settings → Rules → Quarantine rules: Turn Empty expired… on…** (`quarantine.cleanup_enabled`) and **Integrity
  scan: Turn Replace corrupt file… on…** (`integrity_scan.replace_corrupt`) are two more `writer_switch` saves
  (`PAGE_SWITCHES`, `writer_switch_mutation`: that one key only). On is the red danger confirm with its tick box
  (`understood`), checked by the service (`rule_switch_confirm_text` says what becomes possible, what is never
  touched, and that emptied files can't be brought back); **Turn off…** is one plain save. Roll back… counts them
  (`writers_turned_on`). They only offer the buttons: each Empty expired… and Replace file… press keeps its own danger
  confirm (below). Undo: Turn off. **Subtitle check: Turn the low score for these files on…**
  (`sub_audit.low_score_real_groups`, 1.0.8) is one more, the same way; it only offers To fix's real-group
  Let the upgrade search replace… (see "Give a file with a real release group a low score").
  **Leaving Soon: Turn Leaving Soon on…** (`leaving_soon.enabled`, 1.0.8) is one more, on the Leaving Soon card's
  foot and in Leaving Soon's off steps (that button sends `from=leaving-soon`, which only picks the page Cancel and the
  answer go back to): the red confirm with its tick box says what the sync writes and that deleting stays off;
  **Turn off…** is one plain save. It writes nothing itself: the `leaving-soon` job does, once it is on too.
- **Settings → Integrations → Cloudflare cache** (1.0.7, `cloudflare`, `cloudflare_mutation`): the same config save
  (confirm page, staged-clash check on `cloudflare`, model check, backup). **Turn on the Cloudflare cache with …**
  sets only `cloudflare.proxy: true` and `cloudflare.solver_url` (an `http(s)://host[:port]` address, pre-filled from
  Look for apps' solver, never read from anything but the form); **Turn the Cloudflare cache off…** sets only
  `proxy: false`. Any other field refuses the form; every other key of the block stays. Nothing is sent to the solver
  or Prowlarr: the cache starts or stops at the next container restart, and Prowlarr's proxy is the owner's to point.
  Undo: the other button (or Roll back… to the kept file).
- **Settings → Rules → Torrent jobs** (1.0.7). **Mover pause**'s settings (`mover_pause`, `mover_pause_mutation`) are
  the same config save (confirm page, staged-clash check on `qbit_writes.mover_pause`, model check, backup): they set
  only `qbit_writes.mover_pause`'s `cache_map` (parsed like a Folders field), `lead_minutes`, `max_per_run`,
  `max_pause_hours` (each within `MOVER_PAUSE_LIMITS`) and `schedule` (five cron fields); the form is refused whole for
  any other field (`MOVER_PAUSE_FORM_KEYS`), so `enabled` is never one of them, and every other key of the block and
  of `qbit_writes` stays. Blank takes a key out (its default). A blank cache map is shown pre-filled from the torrent
  check's folders and the pools the container sees (`cache_map_suggestion`), saved only by this Save…; each saved line
  says whether this container sees its right-hand folder. **Space pause** (`space_pause`, `space_pause_mutation`: only
  `pause_below_gb`, `resume_above_gb` and `path`) and **Category moves** (`category_moves`, `category_moves_mutation`: only
  `rules`, a circle or two rules from one category refused) are the same kind of save (1.3.0), and `enabled` is never one of
  their fields either. **Turn mover pause on…**, **Turn space pause on…** and
  **Turn category moves on…** (`qbit_writes.mover_pause.enabled`, `qbit_writes.space_pause.enabled`,
  `qbit_writes.category_moves.enabled`) are three more `writer_switch` saves (`PAGE_SWITCHES`,
  `writer_switch_mutation`: that one key of its own sub-block, every other key kept). On is the red danger confirm with
  its tick box (`understood`), checked by the service (`torrent_job_switch_confirm_text`: what it stops or changes,
  its caps, what it never touches, the seed-goal risk, a mover user script running the mover on its own schedule, and
  whether a torrent client's buttons and its job are on); each also shows its dry run (the job without
  `--apply`, only reads, `Service.mover_pause_preview`). **Turn off…** is one plain save. Roll back… counts them
  (`writers_turned_on`). Each job still needs its own Schedule switch (`service.jobs.<job>.enabled`; category moves
  also its write tick). Undo: Turn off; the torrents they hold are started by their jobs' next run or To fix's Start
  the torrents paused… buttons. `qbit_writes.remove_files_to_quarantine` stays file-only.
- **Settings → Libraries → Read only libraries: what may still reach them** (1.0.5, `ro_exceptions`,
  `ro_exceptions_mutation`) is the same config save and the one page form for the protect-mode exceptions (AGENTS.md
  "Protect mode"): per Read only Radarr/Sonarr library, `instances.<name>.rename`, and its name in
  `quality_repair.rename_only_libraries`, `sweep.protected_libraries` and `queue_clean.protected_libraries`. Only the
  libraries the form showed (`roxshown~NAME`) and only those four tick boxes (`rox~KEY~NAME`; any other field is
  refused); a library that isn't Read only any more is refused for adding, and offered only to be taken out of a list
  that still names it; a name a list holds that the form doesn't show (a Lidarr, a library taken out by hand) is kept.
  The quality label fix needs Renames on the same library (refused otherwise, as the model check does). **Adding**
  any library to any of them (`ro_exceptions_adding`) is a red danger confirm naming each library and what it lets
  through, with a tick box (`understood`, `RO_EXCEPTIONS_UNDERSTOOD`) the service checks; taking one out is a plain
  confirm. Nothing is ticked by default and no code path adds a library: only this form. Undo: untick and save, or
  Config backups → Roll back.
- **Settings → Libraries → Your language** (1.2.0, `library_language`, `library_language_mutation`) is a config save like
  the others and writes only `import_check.library_language`, one language per library, for the page Not in your
  language. That page only lists. Its Hide is `/fix/ignore` with `mylang:` ids: this tool's own state, never an arr.
- **Settings → Schedule → a job's time limit** (1.0.5, `to_<job>` in the `schedule` save, `job_limit_form`) sets only
  `service.jobs.<job>.timeout_min`, a whole number of minutes 1 to 1440; blank takes it out (the built-in limit), and
  a value the file set (2000, 0.5) sent back unchanged stays. Not a writer: it only stops a run sooner or later.
  Apply and page writes have no row, so their limit stays file-only. Undo: save the old value, or blank.
- **Schedule** turns the scheduled writers on (`SCHEDULE_WRITERS`: the sweep, `repair-imports`, `plex-addedat`,
  `leaving-soon`, `media-addedat`, `detect-deletions`, `mover-pause`, `space-pause`, `indexer-retest`) and sets
  `service.jobs.queue-clean.apply`
  (the "let it remove what it flags" tick) and `service.jobs.<job>.apply` for `qbit-tag`, `qbit-signals`,
  `qbit-category` and `indexer-retest` (their write ticks, `APPLY_TICK`; a tick the form didn't show leaves the value as it is). Ticking
  one is a writer turned on, listed by `writers_turned_on`'s key (`qbit_tag_apply`, …). Turning on `queue-clean`, `qbit-tag`, `qbit-signals` or
  `qbit-category` while its `apply` is already true counts the same (it writes from the next run), on Schedule and
  in Roll back… (`writers_turned_on`). A save that turns any of them **on** shows a red danger confirm
  naming each one and what it does, with a tick box (`understood`); the service refuses the save without it
  (`schedule_turning_on`). Turning one off is an ordinary save. A fix lane of the upgrade search turned on from off
  (`sweep.lanes.language` / `hdr` / `badfile`, `sweep_lanes_turning_on`), own_score's searches a day, or a new or raised
  number for it (`own_score_turning_on`) is listed on the same confirm, and Roll back…
  counts it too (`writers_turned_on`); raising, lowering or turning one off is an ordinary save. The upgrade search turns on (Schedule, or Setup's
  **Turn on**, `sweep_on`) only once the config check has passed (`Service.verify_ok`); arrtool's `sweep` refuses
  without `verified.json` as well. Undo: untick and save.
- Notification URLs and keys never go into the config: they are saved as keys (`secrets.json`, 0600). A target's
  saved values are bound to that target (`notify:<type>:<url_env>`, `arrtool.notify_binding`), as an arr's key is
  bound to its address: a second target naming the same variable turns the saved value "moved" instead of sending
  it there. A value 1.0.2 saved (bound to `""`) stays in use while one target alone names its variable. Add a
  notification target refuses a variable a library, an app or another target already uses; a blank name is made for
  the target (`DISCORD_URL`, or `DISCORD_2_URL` when that one is used), and its URL is pasted on the confirm page.
- **Turn on and run now…** saves `service.jobs.<job>` and then calls Run now, only where `turn_on_ok`
  allows it: jobs in `RUN_NOW`, with no `--apply`, not in `TURN_ON_NEVER` or `CONFIG_HELD_WRITERS` (never
  queue-clean, the sweep, apply, repair-imports, plex-addedat, media-addedat, leaving-soon or detect-deletions).
- **Stop checking** (an amber confirm page, `confirmed=1`, no tick box since 1.3.0: the owner's approval of 2026-12-29) takes a library the last fleet run could not reach and that is
  marked `"archived": true` (or named `_archive…`) out of this tool's config through the same save (`save_config`); its **Put it back…** restores that one backup while nothing else in the config changed.
  Like Remove…, it is refused while another block still names the library (`config_refs`, the same words), checked
  again on the file under the write lock. Apps offers the button only when that check passes (`render_fleet` gets the
  config): a library a setting names shows that setting, linked when the page has one (`config_refs_where`), instead.
  `config_refs` only reads the fields that name libraries: `sweep.protected_libraries`,
  `queue_clean.protected_libraries`, `quality_repair.rename_only_libraries`, `leaving_soon.libraries`' keys,
  `watch_audit.variant_rules[].libraries`, `bazarr` `instances` (one block or a list), `sub_audit.instances`' keys and
  `skip_instances`, `detect_deletions.instances`, `fleet.skip`, both sides of `fleet.pairs`, and the libraries a
  `plex` / `jellyfin` / `emby` `sections` object lists. A qBittorrent category, a section name or `fleet.baseline`'s
  app keys are never a reference.
  Remove… has the same amber confirm page without a tick box (1.3.0); both name the saved key that goes and say that no
  job reads the library again. Remove… (not Stop checking) doesn't count a `leaving_soon` block that is off: it takes the library's entry out of
  `leaving_soon.libraries` in the same save, and the confirm's Details list it.
  Its saved key that no other library or app names is removed from `secrets.json` right after the save
  (`keys_going_after`, then `wizard_drop_unused_keys`), as Integrations' Remove… does: the confirm page names it,
  and Put it back… doesn't bring it back (save it again on Keys).
- **Libraries → Add one by hand / Remove a library…** (`instance_add`, `instance_remove`) are the same config save. Add writes
  one Radarr or Sonarr entry in `mode: "protect"` (a name `INSTANCE_NAME_RX` allows, no `..`, not taken; an http(s)
  address; with a static connection a key variable `_ENV_NAME` allows and nothing else uses, never a key; refused for
  a name another block still names, `config_refs`, so a new library never takes on an old one's protected list or
  Leaving Soon entry). Remove takes one entry out and is
  refused for the last library or while another block still names it; its confirm page says what stops, in one
  line for the library (its keys in Details). Remove's saved key that no other library or app names is removed from
  `secrets.json` right after the save (`keys_going_after`, then `wizard_drop_unused_keys`), named on the confirm page
  and said in the service log by its variable name only. Neither contacts the arr. Undo: Remove (or Add) again, or
  Config backups → Roll back (a removed key is saved again on Settings → Keys).
- **General → Connection** (`connection`) is the same config save: it sets `connection.method` to `static` or
  `local` and, for local, `appdata` (a full path, no `..`, a folder this container sees with an app's `config.xml`
  in it) and `host` (`_HOST_RX`, required for local); every other key of the block (the guard paths) is kept. No key is a field. Switching to `static` from another method while any of the cache, mover or parity checks isn't already
  in `sweep.skip_guards` (`conn_static_guards_off`) stops those checks, so it is the Safety checks' red danger confirm
  (`conn_static_confirm_text`) with the same tick box (`HOST_GUARDS_UNDERSTOOD`), which the service checks. Undo: save the old values again, or Config backups → Roll back.
- **General → Connection: Safety checks** (`host_guards`, `host_guards_mutation`) is the same config save (confirm
  page, staged-clash check, model check, backup, service log line). One row each for the upgrade search's cache,
  mover and parity checks: **Check it, reading:** a path sets only `connection.cache_pool`, `connection.mover_pid` or
  `connection.mdstat` (local connection only; a full path, no `..`, one this container can read: the cache pool a
  folder, the mover's folder there and not empty, mdstat a file; a path sent back unchanged isn't checked again) and
  takes that name out of `sweep.skip_guards`; **This server has none (the search won't wait for it)** adds `cache`, `mover` or
  `parity` to `sweep.skip_guards`. Nothing else: the form is refused whole for any other field
  (`HOST_GUARD_FORM_KEYS`), so the download queue, disk, indexer, arr health and every other guard can never be
  skipped from the page, and no other key of either block changes. A save that adds a skip is a red danger confirm
  naming what stops being checked, with a tick box (`understood`) the service checks; taking a skip out or setting a
  path is a plain confirm. Nothing is skipped by default. Undo: pick Check it, reading: again, or Config backups → Roll
  back.
- **General → Folders** (`storage_folders`, `storage_folders_mutation`) is the same config save (confirm page,
  staged-clash check, model check, backup): it sets only `storage.path_map` (parsed like a client's Folders, checked
  by arrtool's `storage_conf_errors` before the confirm); the block is edited in place, so its other keys, `_`
  comment keys and key order stay, and blank takes only `path_map` out (the whole block when nothing but `_` keys
  would be left, which then stay). A line with a second `=`, a `.` or `..` part, a control character (`\x7f` too)
  or a left-hand path already on another line is refused, and at most 50 lines are taken, counted as typed. It reads files only; nothing turns on. Undo: save the old lines
  again, or Config backups → Roll back.
- **Libraries → Styles** (`vk~`, `vkshown~` in the Libraries form) is the same config save: it sets
  `instances.<name>.features.variants` to the ticked Keep and Efficient (Lossless and any other style kept), only
  on a Managed library with a ladder that isn't 4K (`variants_settable`; refused otherwise). Nothing is written to an
  arr until the next plan and Apply. Undo: untick, or Config backups → Roll back.
- **Rules → Leaving Soon → Libraries** (`ls_libraries`) is the same config save: per Radarr/Sonarr library that isn't
  Read only, `leaving_soon.libraries.<name>`'s `section`, `server` (always written, so the library never follows a
  default that moves when a media server is added or removed) and the two day rules (`watched_more_than_days`,
  `never_played_added_more_than_days`, 1 to 3650; a value the config file set outside that, sent back unchanged, is
  kept as it is), plus the library's name
  added to that server's `sections` list when it isn't there (never taken out, never a `{name: [...]}` object
  flattened). A server must be set up and a library needs a rule; a blank library takes it out only when the config
  file gives it no other rule. It never sets `leaving_soon.enabled`, `delete.*` or `plex_promote.*`, and touches no
  media server; a library added to a server's `sections` also widens where that server's date fix (`plex-addedat` /
  `media-addedat`) may write dates once that job is on, and the confirm page says so. Undo: save the old values again, or Config backups → Roll back. The media server cards'
  **Libraries the date fix may change** (`sections`) is the same `integration` save with `part=sections`: its
  tick boxes (every library the server's last check listed) and the typed names in its fold become the whole list,
  and no other field of the block is read. A library Leaving Soon uses on that server can't be unticked there (the
  save refuses), and the per-library object form is refused (it is changed in the config file). The card's
  **How does it log in?** → Advanced **Save…** is the same save with `part=login`: only the variable's name
  (`token_env` / `api_key_env`), never a secret. Neither needs nor changes Leaving Soon, and neither turns the date
  fix on: that stays on Settings → Schedule, behind its danger confirm.
- **Libraries → Start the jobs** (`start_jobs`) is the same config save: it removes the first start's `_seeded_by`
  line and nothing else (refused when it is gone). Libraries stay in their modes and no writer switch changes. Undo:
  Config backups → Roll back.
- **Secrets pasted on a save's confirm page** (1.0.6, R3) are not a new write either. The confirm page of an
  Integrations card's Save… (not its `part` forms), **Add another X…**, **Add target…** and a library's **Add…** draws an
  empty field (`paste~FIELD`, never a value) for each secret that save names and that has no key saved for it yet
  and no container variable (`paste_slots`: only the block, server, target or library being saved). The handler takes
  every `paste~` field out of the form before anything else reads it (no hidden field, typed-fields copy, redirect,
  flash or log line holds it). Only the confirmed post uses them: each must be a field the page offered, and passes the
  Keys gate's own value rules (`key_value_check`) before anything is written; while another key test runs the save is
  refused. Then the config save runs as always (staged-clash check, model check, backup), and after it each secret
  goes through `save_key` (`secrets.json`, 0600, bound to the address it was saved for), then one `test-key` for an
  app (a notification secret is not tested: Send test sends one). A pasted optional login (a download client's user
  name or password, an ntfy token, Apprise URLs) names its variable in that same save. A blank field changes nothing.
  An optional one whose value is still saved for that address (its Advanced name blanked, a removed target added
  again) is named again and gets no field (`_reuse_saved_env`), so a saved login or token is never dropped, asked for
  again or replaced here; a re-added target says it sends to the one saved before (replace it on Keys). A secret the
  store can't take after the config is saved (a full disk) is said by name, and the rest still go through; a save
  that changes nothing says its pasted secrets were not saved.
  A configured download-client card's Save… with nothing else to change and no login yet shows an info confirm
  (**Save the login**) with only those login fields; it posts the same config save, which then names the login.
  Undo: as for Keys → Save and test.
- **Key fields in the integration cards and the wizard** are not a new write. A card's field is its own form posting
  to the Keys gate (`/settings/key`, `env` and `value`, plus `card`: the card's block name, checked against the fixed
  list of cards, which only says where the answer goes back to), which saves only a variable the config already uses.
  On the wizard's step 5 each app row holds its key fields inside the step's own form, and they are saved when that
  form is posted with Next, Back or Update (`POST /wizard`, `go=next|back|update`, `step=5`;
  `Service.wizard_step_keys`), after the step's picks are in the draft; a blank field changes nothing.
  `appkey~VAR` (an app picked there) goes through the step-5 key gate, `Service.wizard_app_key`, the same function
  and checks as before: it saves only a variable the config will name after Save (`secret_slots` of the wizard's
  preview, for an app not yet in the config), bound to the address picked, as every saved key is, and it is tested
  after Save. `cfgkey~VAR` (an app already in the config) goes through the Keys gate's own save and test
  (`save_and_test_key`, with its put-back below). A
  refused key is said on its row by variable and reason (kept in memory only, never in the draft) and the step stays,
  its picks and typed addresses kept. The value is never shown back, logged, put in a redirect, or kept in the draft
  or the typed-fields copy (`WIZ_TYPED_RX`). qBittorrent's user name and password (`QBIT_USER`, `QBIT_PASSWORD`) are
  such variables and optional: the wizard names them in the qbit block (`user_env`, `pass_env`) only once one was
  saved there, so a blank login never reaches the config.
  On step 2 (static connection) a refused key is put right in its row (`wiz_key_words`): the answer has no link to
  Keys, which would test the config's old address. A redirect to the app's own URL Base fails the test and isn't
  followed, so the key goes nowhere else (`_BaseRedirect`: same scheme, host and port, and the same path under it); the
  row's **Use …** button (`go=base~NAME`) only fills the draft's address in, from what the test read, never from the form.
  Each library's row holds a `key~NAME` field, saved by its **Save and test** or by Next (`Service.wizard_key_test`: the Keys gate's own `save_key`, bound to the address typed for it, then
  `test-key --url NAME=URL`; a typed key whose test fails is not kept). A library added by hand on that step (in the
  draft, not yet in the config) has the same row and the same path: its variable counts as the config's only for
  that save, bound to the address it was added with, and it is tested with `test-key --draft-lib
  NAME=APP=VARIABLE=URL` (a Read only library in that run's config only; arrtool checks every part again and refuses
  a name the config has, or a key variable another library or app uses; Add by hand, and Settings → Libraries → Add a library, refuse that variable first).
  Add by hand also refuses the variable of an app the draft sets up on step 5 (`wizard_apps_cfg`); step 5 never
  offers or saves a hand-added library's variable as an app's key; Review and Save refuse a draft where a hand-added
  library and an app share one (`wizard_manual_clash`, said on step 2); a draft saved before this is checked again
  when it is read (`wizard_clean` drops such a row), and `save_key` refuses a hand-added library's key whose variable
  the config already uses. Taken out before Save, its key is listed on Keys as unused, with Remove….
- **Setup wizard → Save…** (`POST /wizard`, `go=save`, `wizard_save`) is not a new write: it is the forms above
  (`instance_add`, `general`, `integration`, `integration_many`, `job_on` only for a job that only reads), each checked
  by `config_mutation`; and `instance_remove`, only for a library of a first-start config that still has the example
  address and that the owner marked **I don't use this one** on step 2 (`wiz_may_unuse`, checked again at Save; its
  refusals are Remove…'s own). A key saved for it stays, listed on Keys as unused. The confirm page's form carries a mark
  of the answers it lists (`answers`, `wizard_draft_mark`): other answers, or a browser's form without the mark, are
  refused; a script (no HTML asked for) may leave the mark out, and then saves the answers as they are. `general` also takes `conn_host` (the server's address for a local connection, step 2) and
  a library's mode `addon` (Language guards only); a 4K library (`arrtool.is_4k_conf`) is never made `tiered`, there,
  on Settings → Libraries or in staging, and the model check and the plan refuse it too. `integration_many` writes
  only a `WIZARD_MANY` block (Bazarr) not yet in the config: one to six addresses, each with its default
  variable (`BAZARR_API_KEY`, `BAZARR2_API_KEY`, ...) and the libraries ticked for it as `instances`. An app saved
  through `integration` without a variable gets its default (`DEFAULT_KEY_ENV`). An app already in the config as
  one server may get a new address on step 5 (`draft.appaddr`, 1.0.5): checked on the step (`wiz_app_url_check`:
  http(s) with a host, no user name or password, no `?` part, at most 200 characters; rTorrent's `scgi://` too) and
  again by `wizard_clean`, it is written through the same `integration` form with `url` only (each on/off as the
  config has it, never a variable or a key), so the card's own validator and the model check apply; Review and the
  confirm page say "address: old → new". A key saved for the old address stays bound to it (never carried to the new
  one); a key typed in that row goes through the step-5 key gate, bound to the new address. All are
  applied together in one `save_config` behind one confirm page, refused while a change is staged. No writer
  switch, plan apply or arr call; the draft (`state/wizard-draft.json`) holds no key. "No private trackers" is the
  Setup note (state only). After the config is written, a key saved on step 5 whose variable the new config doesn't
  use (its app set to Not now later) is removed from `secrets.json` (`wizard_drop_unused_keys`, the variable's name
  in the service log, never its value), so the file holds only keys the config names. Undo: Config backups → Roll
  back (a removed key is saved again on Keys).
- **Config backups → Roll back…** (`POST /settings/rollback`, `config_rollback`)
  puts one file from `state/config-backups/` back as `instances.json`. Only a name the list gives
  (`instances-YYYYmmdd-HHMMSS.json`, a regular file in that folder; never a path from the request). The backup must
  pass `service_config` and the arrtool model check (before the confirm page and again in `save_config`); refused
  while a change is staged (it leaves `/config/pending/` alone, and says so). It goes through `save_config`: the current
  file is backed up first and replaced in one step. Journaled in the actions journal (attempt → ok / error, the
  backup's name and the copy it kept), so the Activity log shows it. Undo: roll back to the copy it kept. Never `secrets.json`
  and never overlay.json. The **Diff** beside each backup only reads (a GET) and redacted the support bundle's way
  (`Scrubber.config`: keys, passwords, tokens, URL paths and host names hidden). Its confirm lists every change in
  the page's words (`rollback_words`, `config_change_words`) above the diff, and when a mode, ladder, score
  override, decision, custom format or library changes it says in red that until a plan and Apply on Changes the
  nightly config check fails and the upgrade search waits. A mode it sets takes effect at once, Read only → managed too.
- **Config backups → Rank moves copies → Roll back…** (`POST /settings/rollback-moves`, `moves_rollback`) puts one
  `rank-moves.json` copy that Apply kept (`_keep_config_copy`) back as
  `rank-moves.json`. Only a name the list gives (`rank-moves-YYYYmmdd-HHMMSS.json`, `MOVES_BACKUP_RX`, a regular
  file in `state/config-backups/`; never a path from the request). The copy must pass `check_rank_moves` and the live
  config must load in the arrtool model with it (`moves_model_check`), before the confirm page and again under the
  write lock; refused while a change is staged. Confirm page: each group whose rank changes, in words, and the red
  note that the arrs keep the applied scores until a plan and Apply. The current file is kept in
  `state/config-backups/` first (`rank-moves-…`), the copy's text is written in one atomic step under
  `pending_lock` and `config_write_lock`, and the actions journal records it (attempt → ok / error / nothing
  changed, the copy's name and the copy it kept). Never an arr, `instances.json`, overlay.json or `secrets.json`.
  Undo: roll back to the copy it kept.
- **Config backups → Copies of the Keep, Efficient and style lists → Roll back…** (1.3.0, the owner's approval of 2026-12-29;
  `POST /settings/rollback-lists`, `stage_lists_rollback`) only stages: each title whose list differs between the live
  `overlay.json` and one copy Apply kept becomes an ordinary staged list change in `config/pending` (`_overlay_edit`, then
  `_write_pending` with its model check, once for all). Only a name the list gives (`overlay-YYYYmmdd-HHMMSS.json`,
  `LISTS_BACKUP_RX`, a regular file; never a path from the request). A title on a list now and on none in the copy goes to
  Standard. A title's id must be one the last audit or the live lists confirm, and the library must take the list; the rest
  are left out and named. Refused while a change to these lists is staged. A confirm page each time (the first 40 titles and how many more, what is left out),
  the owner's login, same origin; never by page script. The live file and the apps change only at the next plan and Apply.
  Undo: Unstage or Discard; after an Apply, the copy it kept. **Diff** only reads.
- **Safe mode** (the config was refused at start, `Service.safe_mode`) is not a write: it holds every other
  one. The page takes only `SAFE_MODE_POSTS` (login, logout, the first password, Roll back… with its usual confirm
  pages, and Discard); every other POST gets 503, webhooks 503, Run now refuses, tick runs no job, the upgrade search
  and Cloudflare cache don't start, the Runner is `SafeModeRunner` (refuses every arrtool run) and page commands
  refuse, and service.json isn't written. Once the file loads, `restart_service` execs the service again on it.
- **Notifications → Mute… / Unmute…** (`POST /settings/notify-mute`) writes only
  `state/notify-mutes.json`: an alert key the delivery log lists, for 1, 7 or 30 days or until unmuted, after a confirm
  page. Never through a GET. A muted push is logged as `muted` and not sent. The keys in `ALWAYS_PUSH` (verify failed,
  queue clean safety stop, config unreadable, state not writable) can't be muted. The delivery log (`state/notify-log.jsonl`, the last
  200) holds the time, the target's kind and id (a hash of its type and its variables' names), the key, the level and an HTTP
  status or error kind: never a URL, topic or error text. A push that got no answer, 429 or 5xx waits in
  `state/service.json` with its text for up to 24 hours and goes again to that target only, by the settings of that moment
  (removed, muted, high only), sooner once that target takes a message: never a new kind of write, and nothing reaches an app.
- **Notifications → Send test** (`POST /settings/notify-test`, `index` only) sends one test push to the one target the
  config lists at that index, now; it writes nothing but the delivery log, and messages that wait for that target go at the next tick. A To fix row for a
  target that takes no messages has the same button. Undo: none needed.
- **Keys → Save and test** (`POST /settings/key`, `env` and `value`; from an Integrations card also `card`) is the
  Keys gate: `save_key` saves one variable the config uses, for the addresses that use it, in `secrets.json` (0600),
  then `Service.save_and_test_key` tests it once (`arrtool.py test-key`, one read). If that test fails and a key for
  the same address was in use before, the entry saved before is put back in the same file under the same lock (only
  if the entry is still the one this save wrote), and the answer says "Not saved … your old one is still in use";
  with no key in use before, the new one stays and its row says the test failed. While another key test holds the
  test lock, the save is refused before anything is written; a test that can't run after the save puts the entry
  back as it was before it (again only while it is the one this save wrote). Nothing else moves a key. A
  variable set in the container is refused (it wins over a saved key, so the row has no field, only Test and where to
  change it), and so is an empty field. A notification target's URL, token or user key is saved without a test
  (**Save**; Notifications → **Send test** sends one). The service log says the variable's name and what happened,
  never a value. Undo: save the old key again.
- **Keys → Test** (`POST /settings/test`) runs `arrtool.py test-key` for a variable the config uses: one read per
  service, no write (from a card, `card` says where the answer goes back). With `client` instead (Integrations →
  Transmission, Deluge, rTorrent or NZBGet → **Test the connection**; only those four kinds, only once the block has
  an address) it runs `arrtool.py test-client KIND`, and for one NZBGet server of several (its row's Test, `server`)
  `test-client nzbget --client=NAME`, the name checked against the config's own server names (`block_confs`) in the
  service and again in arrtool:
  one allowlisted version read through the client's class that only reads. Undo: none needed.
- **Broken now → Check again** (`POST /problem/check-again`, `key` and `back` only; 1.1.2) is on a failed job's row
  when that job has no Run again (a writer such as `qbit-signals` or `mover-pause`), its error says its download
  client couldn't be reached, and the client is one the Test above reads. The client's kind comes from the service's
  own record of the failure, never from the request; it runs the same `arrtool.py test-client KIND` (one read, the
  test lock, at most once every 15 seconds a row). It never runs the job and sends nothing else to the client; the
  row then says the client answers again and clears at the job's next run. Same-origin only (no bearer token).
  Undo: none needed.
- **Keys → Remove…** (`POST /settings/remove`, `env` only) deletes one saved key from `secrets.json`, behind its own
  amber confirm (`confirmed=1` and, 1.1.0, that page's own single-use token; the key can be saved again); only a
  name already saved there. Keys also lists the saved keys no setting names
  (`unused_key_rows`: a library or app taken out by hand, or one saved on the wizard's step 5 whose Save never ran),
  names and dates only, each with this same Remove…, so no saved key is out of the page's reach. Undo: save the key
  again on Keys.
- **Status → Hide** on the Setup line (`POST /status/hide-setup`, no fields) writes only the page's own
  `state/setup-banner.json` (the setup progress it was hidden at). It comes back when a step is done or undone.
- **Apps → Recommendations → This is mine, stop telling me** (`POST /apps/recommendation`, `key` and `hide` only:
  `key` one of the curated tools or generic cards in code, `REC_KEYS`; `hide` `1` or `0`; any other field refuses the
  form) writes only the page's own state: `rec:<key>` in the same ignored map as To fix's Hide for good
  (`service.json`), and one `STATE` row in that day's actions journal. **Show again** under *Hidden* takes it out.
  Nothing is sent to any app: Recommendations only reads and only suggests, from local data (each arr's
  connections in the `arr-settings` snapshot, Look for apps' last answer kept in `state/apps-seen.json`, the queue
  report's grab loops and Check for edits' last summary); it never changes another app's settings or logins.
  Undo: Show again.

### Searched first (Upgrade search, 1.1.2)

- **Search this library first… / Stop searching first…** (`POST /search/first`, `SEARCH_FIRST_POST`; the owner's
  decision of 2026-12-21) on Upgrade search (`/search#searched-first`), one button per library the upgrade search
  searches (`sweep_first_libraries`: Radarr and Sonarr libraries that aren't Read only, or are listed in
  `sweep.protected_libraries`). It writes `sweep.library_priority` and nothing else: **first** sets the library one
  above the highest number set (at most `SWEEP_PRIORITY_MAX`, 9; refused in words past it), **unfirst** takes it out
  (the key goes when nothing is left). A value the config file set in another shape is refused, never rewritten.
- **Not a writer switch:** it changes the order of each turn only; the daily and hourly caps, each lane's share and
  every guard stay as they are. So it has a plain blue confirm (no tick box), like a Settings save, and works while
  Report only is on.
- **Shape:** same origin only (never a bearer token), the owner's login, exactly `lib` (`INSTANCE_NAME_RX`), `do`
  (`first` / `unfirst`), `seen` and `confirmed`; anything else is refused (400) before anything is read. A page with
  no login refuses it too (1.1.6), and its button is grayed there. No `back`
  field: it always comes back to `/search#searched-first`. Not in `JS_POSTS`.
- **Re-check at save:** `seen` is a fingerprint of `sweep.library_priority` as the page showed it
  (`search_first_seen`, `SEARCH_FIRST_SEEN_RX`, ending in `\Z`); the confirm and the save refuse a value changed since
  (`SEARCH_FIRST_STALE`), the save again on the file under its lock.
- **Save and journal:** `Service.search_first_save` → `save_config` (the model check first, the old file in
  `state/config-backups/`, refused while a staged change sets the same key); `journals/page-config-YYYYMMDD.jsonl`
  gets attempt → ok / error with the key, the new and the old value only.
- Undo: the other button on the same row, or Roll back… under Settings → General → Config backups.

### Try 10 titles (Upgrade search, 1.3.0)

- **Try 10 titles…** and **Try 10 more…** (`POST /search/try`, `SWEEP_TRY_POST`; the owner's yes of 2026-12-29) on Upgrade search
  (`/search#try`), only while the upgrade search is off. The switch stays off: nothing here writes the config.
- **The first press only reads:** `arrtool.py sweep` without `--apply`, behind the Working… page. The confirm then names the first titles
  of that list in the upgrade search's own order, at most 10 (`SWEEP_TRY_MAX`), each with its library, kind and reason.
- **The confirmed press** runs `sweep --apply --try=library:id:season …` with exactly those titles: the upgrade search itself, so the
  requests are its own (Radarr's `MoviesSearch`, Sonarr's `SeasonSearch` or `EpisodeSearch`, or a release it picks for a kind with a
  minimum rank), each title once. The config check, the caps an hour and a day, each kind's daily number, every guard and the pause
  between batches stay. It uses none of the extra searches a day.
- **It never waits:** a check or a limit that says wait ends it, and the page says which. It sends searches only: no import repair, no
  quality repair, no refresh of a title whose file is gone, no cross-seed run.
- **Refused:** with no page login; while Report only is on (409, and arrtool's own gate); while the upgrade search is on; while a try, the
  config check, a plan's Apply or a restore runs or waits; a list over an hour old, or made again since; a title that isn't on the
  service's own list; the same title twice; more than 10; any other field. arrtool checks the count and the shape again
  (`sweep_try_refusal`) and takes only titles its own new plan may search.
- **Shape:** same origin only (never a bearer token), the owner's login, not in `JS_POSTS`: `at`, `key` (at most 10) and `confirmed`.
- **Journal:** the search's own: `journals/sweep-*.jsonl` (attempt, then ok / error / unknown), `sweep-history.jsonl` and the searches of
  the last 24 h in `sweep-state.json`. `state/sweep-try.json` holds the titles named, when it began and ended, and why it ended early.
- **Undo:** Undo this search run… takes its downloads out of the queue while they are on their way. A file already replaced stays replaced.
  **Stop the try** ends it after the search it is on.

### Report only (Settings → General)

- **Its name:** the page calls this switch **Pause all changes** since 1.3.0. The config key (`report_only`), the code and the
  logs keep the old name, and so does this file: "Report only is on" here means that all changes are paused. A job that is
  "report only" is another thing: it only lists what it would do.
- `report_only.until` ("2027-01-31", optional, 1.3.0) is a day for one notice that Report only is still on (`_report_only_tick`).
  No gate reads it: on and after that day every writer is held as before.
- `report_only: {"enabled": true}` holds every writer at once, each job's own setting untouched. While it is on,
  arrtool refuses every send at its one gate per sink (`report_only_gate`, "BLOCKED: …: Report only is on (Settings →
  General): nothing was sent"): `Client._req` for any non-GET to an arr or Prowlarr, `QbitWriter.write`, the
  Transmission/Deluge/rTorrent writers (`_DlWriterMixin.write`), Plex's `put`/`write`, `MediaServerClient.write`,
  `seerr_write`, `side_action` (Bazarr, SABnzbd, NZBGet), `CrossSeedClient._send`, and on disk quarantine moves, its
  Undo and Empty expired (before their journal rows, so nothing is journaled as tried). The flag is set when a Model
  loads the config (`REPORT_ONLY`), so a CLI run reads it too.
- The service: the page's write POSTs (`REPORT_ONLY_POSTS`, Apply to all and its Undo all included), Recommended
  setup's Apply the ticked… (its Check my setup again still runs: it only reads), Keep it fixed's date fix config
  save, To fix's bulk commands except Skip the ticked for 30 days…, and every `/act` that isn't a read or the Skip
  family are refused (409, "All changes are paused"); the scheduled jobs run with `--apply` taken off their argument list
  (a report); the upgrade search is stopped and stays paused; queue cleaning's, the tag jobs' and the category job's
  holds say "changes held: all changes are paused". A banner on every page says it is on.
- **Skip works while Report only is on** (owner decision, 1.0.9), single and bulk: Skip in upgrade search, Stop
  skipping, Skip the whole series, Stop skipping the series (`ACT_REPORT_ONLY_OK`: `snooze`, `unsnooze`,
  `snooze-series`, `unsnooze-series`) and **Skip the ticked for 30 days…**. They only hide rows here: they write
  `sweep-meta.json` and the journal (`sweep_snooze`, `sweep_snooze_series`), never an app, so arrtool's
  `report_only_gate` has nothing to stop. Their rate limits, journal, cap and the bulk tick box are unchanged.
- Turning it **on** is a plain config save (backup, model check). Turning it **off** is a red danger confirm with
  its own tick box (`REPORT_ONLY_UNDERSTOOD`), checked by the service; Roll back to a config that has it off when the
  live one has it on lists it among the writers it turns on. Undo: turn it on again.

### Ignored downloads (Settings → Rules)

- `ignored_downloads: {"hashes": [], "tags": [], "categories": [], "trackers": [], "clients": []}` (each at most
  `IGNORED_MAX` values, no commas) is a read-side filter only (`download_ignored`): queue cleaning holds a match (never
  removed, shown with why), queue-review skips it, `qbit_check` refuses a torrent button on one, and the tag,
  signal, category, mover-pause and space-pause jobs leave matches out. It can only make the tool do less, so it is
  a plain config save. Each feature's own exceptions still apply.

### Page width (Settings → General)

- **Full width** sets one cookie (`oa_wide`, SameSite=Strict, a year) through a same-origin POST to `/ui/width` and
  redirects back to Settings → General. It changes only this browser's page layout; nothing is written to the config.
  Since 1.0.8 it is a field of the General card: that card's Save… takes `width` out of the config save and sets the
  same cookie with its answer when the value changed (alone, with no confirm page; a refused save sets nothing).
- The header's **Full width** (every page but a phone's, beside the theme switch) is a form with the same POST and
  a `back` field: with script off it comes back to its page (the theme switch's way back), and with script on it is
  sent in place and gets JSON instead of the redirect. A viewer login may use it too (the owner's answer of 2026-12-18): it writes only that browser's own
  cookie. Every other check still runs (same origin, safe mode, the script's shape, never a confirm).

### Theme switch (the header)

- **The theme button** in the header sets one cookie (`oa_theme`: `dark`, `light` or `auto`, HttpOnly,
  SameSite=Strict, a year) through a same-origin POST to `/ui/theme` (`_theme_post`). `theme=settings` clears the
  cookie (Max-Age=0), so the browser follows Settings → General's theme again. Any other value is refused (400) and
  sets nothing. It changes only this browser's theme; nothing is written to the config, and Settings → General's
  theme stays the one for every browser without the cookie.
- With script off it is a plain form: the answer redirects to `back`, a same-origin path `login_next` takes (else
  Status). The page builds `back` from its own path and query (`theme_back`), without a result's `msg`, `error` or
  `note`; a query with a `..`, a slash or a control character in any value is dropped whole, and a page that isn't a
  200 (a refusal, not found) comes back to Status. So a query a page refused never reappears in it. With script on
  it is in `JS_POSTS`; its shape (`script_form_refusal`) is one `theme` of the four, and it answers JSON.
- A viewer login keeps the switch (viewer pages keep only it and Log out) and the route takes a viewer
  (`VIEWER_OWN_POSTS`, the owner's answer of 2026-12-18): it writes only that browser's own cookie. Every other check
  still runs.
- On a phone the button stays in the header (40 px, beside Help and Settings).
- Undo: press it again (it goes dark → light → follow the browser → Settings' theme → dark).

## Jobs, Run now and webhooks

- Scheduled writers: `keep-fixed`, which only reads until a Keep it fixed switch is on ([Keep it fixed](#keep-it-fixed)); the sweep (and its quality repair, only with `sweep.repair_quality`), `repair-imports`,
  `plex-addedat`, `media-addedat`, `leaving-soon`,
  `detect-deletions` and `mover-pause` (all off until the owner turns them on; `mover-pause` also needs a torrent
  client's switch and `qbit_writes.mover_pause.enabled`), `queue-clean`, which stays report-only until the
  owner sets `service.jobs.queue-clean.apply` (their standing approval of the rules in `queue_clean`), and
  `qbit-tag`, off and report-only until `service.jobs.qbit-tag.apply` and a torrent client's switch are both on;
  `qbit-signals` the same with `service.jobs.qbit-signals.apply`; `qbit-category` the same with
  `service.jobs.qbit-category.apply` and `qbit_writes.category_moves.enabled` too; `space-pause` (off until a
  torrent client's switch, `qbit_writes.space_pause.enabled` and `service.jobs.space-pause.enabled`). A torrent
  client's switch is any one of `qbit_writes.enabled` (qBittorrent), `transmission.writes`, `deluge.writes` and
  `rtorrent.writes` (`qbit_writes_conf(...)["any"]`); each job writes only to the clients whose switch is on.
  `indexer-retest` is off, and only reports until `service.jobs.indexer-retest.apply`
  ([below](#the-automatic-indexer-test-indexer-retest-122)).
  `apply` is taken by queue-clean, qbit-tag, qbit-signals, qbit-category and indexer-retest only (`APPLY_JOBS`); the
  service adds `--apply` itself (`queue_apply_hold`, `qbit_tag_apply_hold`, `qbit_job_apply_hold`,
  `indexer_retest_apply_hold`), never `JOB_ARGS`.
- **Run now** takes only the jobs in `RUN_NOW` in service (`service_parts/01_helpers.py`), a fixed list in code that a test checks. Adding a
  job that only reads is fine (`backup`, Undo an apply's **Take a backup now**, is one: GETs only, it writes a state
  folder). Never add `repair-imports`, `queue-clean`, `plex-addedat`, `media-addedat`, `leaving-soon`,
  `apply` or anything that passes `--apply`. `detect-deletions` is in it because it sends only the arr's own Refresh,
  and Run now refuses it while it is off. Run now of `backup` and `detect-deletions` needs a login (`RUN_NOW_LOGIN`,
  1.1.6), also with No login on this network: the first takes a place in the backups kept, the second reaches an arr.
  A job that is off is refused, except one in `PRESS_ONLY_JOBS` (`legacy-groups`, 1.3.0): it only reads, and looks when pressed.
- **Re-checks and Run all** (`RECHECK_*`, `run_all` in service) queue only jobs `recheck_ok_job` allows:
  `RUN_NOW` less detect-deletions, backup, posters and profile-templates; never a writer. After a page write or a
  Settings save worked, the service queues the checks that write names a minute later (once each, not when already
  queued or running); every page POST, button and Settings section has a row in those tables, or `()` with the reason
  (a test checks none is missing). A save's config check (verify) waits until nothing is staged and is the real check:
  nothing marks it passed. **Run all** buttons post `job=run-all-…` to `/jobs/run`, with no confirm page (the update
  bar's `run-all-update` queues the new and out of date checks, the same list; Tasks' Running and queued section
  only reads the queue).
- The page may also stop the upgrade search after its batch (it resumes after the next nightly verify passes, never from a
  page button; one that paused for an Apply isn't stopped by the owner, so it goes on by itself), hide a To fix row
  (Ignore, or **Hide selected for 30 days** / **Hide selected for good**, on a
  section of rows that sum up several things **Hide selected until something new**, on
  up to 200 ticked rows at `/fix/ignore-bulk`, `days` only `30` or `forever`, or `show` (1.3.0: **Show the ticked again**,
  and with `undo=` the message's Undo of the last ten presses, both only end a Hide), never a Broken now row, from each To fix
  section's own bar: only the service's own state; Hidden on the page lists them and Show again brings one back; a
  group row's Hide also stores its titles' ids, from the service's own To fix list, so they stay hidden if the group
  breaks up, and its Show again brings them back too), note that qBittorrent's upload cap or a Ladder's order note is on purpose (the same
  `/fix/ignore`, an id with the cap in it: Queue then stops mentioning it) and
  queue a `plan`.
- **Webhooks** (`/api/webhooks/<source>/<secret>`, for Radarr, Sonarr, Tautulli, Seerr, Jellyfin and
  Emby). The secret in the path
  is their only login, and the only reason they skip the page login and the same-origin check.
  - A webhook only queues jobs from `WEBHOOK_JOBS`, a fixed list in code: jobs that only read, and the scheduled writers
    (`repair-imports`, `plex-addedat`, `media-addedat`: `WEBHOOK_WRITERS`) only when the owner has already turned
    them on. Jellyfin and Emby events queue only `media-check`, `media-addedat` (when on) and `watch-audit`. `queue-clean` removes only
    with the owner's own `apply: true`. Never add `apply`, `plan`, the sweep or a new write to that list.
  - A burst queues each job at most once (settle delay plus a minimum gap per job); each source is rate-limited; a
    wrong or unknown secret goes through the same flood gate as a wrong login (`_source_check`: at most
    `SOURCE_INFLIGHT` checks at once per source, each wrong answer held a second by `Handler._slow_wrong`; 429 when
    the source is `FLOODED`) and gets 404.
  - Bodies are capped (64 KiB), parsed as JSON, never logged, stored or put into a command: only the event name
    from a fixed list and validated integer ids are kept.
  - Secrets are made, rotated and removed by the owner on Settings, shown once, and only their hash is saved in
    `secrets.json`. Rotate… and Remove… go through only with their confirm page's own single-use token (1.1.0,
    Page security). An agent never makes, reads or shares a webhook URL.
  - LAN only: never publish a webhook URL through a public tunnel (such as Cloudflare Tunnel) or a reverse
    proxy. The service refuses
    calls with proxy or browser headers.

### The automatic indexer test (`indexer-retest`, 1.2.2)

Approved by the owner on 2026-12-26. The one write that lets the upgrade search go on by itself after its indexers
failed (`arrtool_parts/indexer_retest.py`). The limits are fixed in code, not settings.

- **What is sent:** `POST /api/v3/indexer/testall`, no body, to one Radarr or Sonarr. It changes no file and no setting.
  It costs one request at each of that library's enabled indexers. An indexer that passes is used again at once. One
  that fails again counts as one more failure in the app, which may leave it alone for longer (seen in Radarr: 1 hour
  became 3).
- **When:** so many of the library's indexers are backing off that the upgrade search waits
  (`sweep.indexer_backoff_share`, the count `indexer_guard` itself uses), seen in two runs at least 10 minutes apart. Prowlarr
  must answer, have every enabled indexer of the library, and back off none of them. With the Cloudflare cache in use, it
  must answer too and back off none of their sites.
- **Held (nothing is sent):** no Prowlarr set up; an indexer Prowlarr doesn't have or has turned off; an answer that
  can't be read; the upgrade search off; `sweep.indexer_guard` false; Report only; safe mode; a config that can't be
  read; an app version this release wasn't tested with; the upgrade search's quiet hours, or its searches of the last
  24 hours or of the last hour used up (`sweep.quiet_hours`, `sweep.max_searches_per_day`,
  `sweep.max_searches_per_hour`); an indexer whose name isn't the one Prowlarr has under its number (renamed there and
  not synced since, or from another Prowlarr). With two Prowlarrs, only the one in the `prowlarr` block is asked, so
  indexers of the other are held. Also while the upgrade search is stopped by you, or waits for a config check that
  passes: a test only helps a search that goes on by itself. Status and Indexers say which library is held, and why.
- **Limits:** one test an hour a library. After 3 in a row that didn't help, 24 hours' rest. A test didn't help when, by
  its own answer or at the next look, enough indexers still fail to hold the search. A refused test, or one with no
  clear answer, didn't help either. Only a test that helped starts the count over. A state file that can't be read, or
  is gone while the journal or the last report knows a test of the last 24 hours, means 24 hours' rest for every
  library, saved before anything else.
- **Which libraries:** the ones the upgrade search searches: Managed, and a Read only one only when it is in
  `sweep.protected_libraries` (its **Upgrade search** tick). Never Lidarr, Readarr or Whisparr.
- **Gate:** `Client._indexer_retest_write` in `gates.py`: this path, no body, once for each library a run. While the job
  holds the client, every other write is refused. It is no row of `MANAGED_WRITES` and doesn't use `arr-retest`'s
  gate (Apps fix buttons), so neither is wider for it.
- **Confirm:** turning on the job, or its own tick, is a red danger confirm with a tick box. After that, none. Turned on
  while its tick is still on, the confirm (and Roll back…'s) says that it sends, and the limits.
- **Schedule:** every 15 minutes (`every_hours` 0.25). `service.jobs.indexer-retest.enabled` lets it look and report;
  `service.jobs.indexer-retest.apply` lets it send. Both are off. The command typed by hand is the same:
  `indexer-retest --apply` is refused unless both are on. Never in `RUN_NOW`, a webhook, `JS_POSTS`, or a
  To fix or Status row's **Turn on and run now**.
- **Journal:** `journals/actions-*.jsonl`, before each test (the library and the indexers backing off) and after (how
  many passed, which still fail, or no clear answer). No message from the app is kept: it can hold a key. An unclear
  answer is never sent again by itself.
- **Undo:** none is needed. To stop it, untick it and save.

### Fake episodes, before and after the import (`early-fakes`, 1.3.0)

Approved by the owner on 2026-12-29: "Both, part 2 off at first", and the button for one file (question 5). In
`arrtool_parts/early_fakes.py`. The limits are fixed in code, not settings. Never movies.

**The proof.** One Sonarr episode that airs more than 24 hours later and hasn't aired yet; a torrent; one download for one
episode, with its grab in Sonarr's history; and one of two signs:

- *A:* the file is under 85% of the size the indexer gave (but not about half of it: 48% to 52%).
- *B:* the file has exactly the size, to the byte, of an import of another episode from another download in the last 90 days
  (in the same show only when the file's name fits nothing of it either).

The date alone, a name alone, or anything that can't be read is no proof.

- **Before the import** (part 1): queue cleaning removes a proven download at its first look, without strikes. It is the
  normal queue removal with all of its guards, and only while queue cleaning's own removals and its `fake` category are on.
  The release is blocklisted and nothing is searched, since the episode hasn't aired. A Grab webhook from Sonarr makes
  `early-fakes` look 40 and 100 seconds after the grab (`queue-clean` limited to proven downloads: it gives no strikes and
  removes nothing else).
- **After the import, by hand:** **Remove this fake…** on a To fix row (`act --do=remove-fake`). One file a press, a red
  confirm with a tick box. Without a Recycle Bin in Sonarr it says that the file is gone for good. Never in bulk.
- **After the import, by itself** (part 2): off until `queue_clean.remove_imported_fakes` is turned on (red confirm).
  - Only with the proof above, seen in two looks at least 25 minutes apart.
  - At most one a library in a run, 2 in 24 hours over all libraries, 2 ever for one episode, and never the same episode and
    size twice. More than 2 proven at once: nothing is removed, and an alert says so.
  - **No Recycle Bin set in Sonarr: nothing is removed.** It is read right before the delete.
  - Each removal sends one alert: what, why, both sizes, and how long the Recycle Bin keeps it.
- **What is sent:** `DELETE /episodefile/<id>`, then `POST /history/failed/<the grab's history id>` (no body), each once, in
  that order (`Client._early_fake_write`). While it is bound, every other write is refused.
- **Sonarr may search at once:** with its Redownload Failed on, marking a grab as failed starts a search for that episode, and
  its API has no way to say no. The confirm pages and the alert say so.
- **The search once it airs:** one `EpisodeSearch` for that one episode, 3 hours to 7 days after it airs, only when it is
  monitored and still has no file, once. Only for an episode one of the two removals above took out.
- **Held (nothing is removed):** a Read only library; Report only; safe mode; a config that can't be read; queue cleaning's
  quiet hours; a file in a Usenet folder; another library that lists the same file or can't be read
  (`file_delete_check`); a file, episode, grab or history that can't be read or changed since; a release already marked
  failed; its own record (`state/early-fakes-state.json`) unreadable. A record that is gone is made again from the last report.
- **Journal:** `journals/actions-*.jsonl`, before and after each request (the episode, the file, both sizes, when it airs, the
  sign). An answer that isn't clear counts as done and is never sent again.
- **Undo:** none from here. The Recycle Bin keeps the file for the days set in Sonarr. The release can be taken off the
  blocklist in Sonarr.
- **Schedule:** every 30 minutes, on by default: it only reads and reports, except for the parts above. Never in `RUN_NOW`,
  `JS_POSTS` or a bulk form.

### Stuck torrents queue cleaning left behind (`queue_clean.remove_left_behind`, 1.3.0)

Approved by the owner on 2026-12-29 (the second of four choices), with its own switch, off at first. In
`arrtool_parts/queue_clean.py` (`left_behind`, `left_send`). qBittorrent only. A stalled torrent that may not leave its client
only leaves the app's queue, and no run looked at it again. With this on, each run of queue cleaning does.

**What goes.** An unfinished torrent for which all of this holds:

- queue cleaning's own journal says that a scheduled run took it off as **stalled** after it was added, and left it there. Not
  one a person removed (Remove…, or the page's list), nor one taken off as malware, a fake or anything else. The journals of
  versions before 1.3.0 don't say which of the two it was, so what they took off stays;
- every app's queue was read whole, and none has it;
- it is `stalledDL` now, below `never_above_percent`, and got all its strikes and hours again since it left the queue. They are
  kept under `~left:<client>:<hash>`; progress and frozen checks count as in the queue. Of the strike rules for a new title
  and for an upgrade the stricter one counts, since which it was isn't known any more;
- `torrent_keep_reason` and `queue_clean_shared_reason` let it go, by the "never got a byte" or the "unfinished file"
  exception above. So a private or cross-seeded torrent, one in a Usenet folder or one that can't be checked stays.

All of it is asked again right before the send, every app's queue too (`left_still_goes`).

- **What is sent**, each once, in this order:
  1. `POST torrents/delete` with that one hash and `deleteFiles=true`. `QbitWriter(..., left_ok=<hash>)` takes that one
     request and nothing else. This is the only delete in a torrent client that runs on a schedule. It doesn't need
     `qbit_writes.enabled`, the switch of the page's buttons.
  2. After a clear yes: `POST /history/failed/<the grab's history id>`, no body, to the app it came from
     (`Client._left_failed_write`). While it is bound, every other write is refused.
- **Radarr and Sonarr then blocklist the release and search again at once** (tested on 2026-12-29 on Radarr 7.1.2 and Sonarr
  4.0.20 with a download that was ignored). Their API can't say no to the search. So **no failed mark** goes out when the
  grab can't be told, it was blocklisted, failed or imported already, the title isn't monitored, its profile is being
  deleted, no episode of it has aired, or the grab loop limit is reached. Never on a Read only library. The page says why.
- **Limits:** `max_removals`, counted together with the queue's own removals of that library, and the same safety stop.
- **Held (nothing is sent):** queue cleaning's removals, `remove_from_client` or the stalled category off; `never_above_percent`
  0; quiet hours; Report only; a run for some libraries only; a download client the app calls unhealthy; anything that
  can't be read, the journals of the page's own Remove… too.
- **Journal:** the run's own `journals/queue-clean-*.jsonl`, before and after each request.
- **An answer that isn't clear** counts as done: the delete is never sent again (`left_sent`) and no failed mark follows. A
  failed mark isn't sent again either; the page says to look at the app's Blocklist. A clear no is tried again.
- **Confirm:** turning it on is a red confirm with a tick box (`PAGE_SWITCHES`). After that, none.
- **Undo:** none. The data is gone. The release can be taken off the blocklist in Radarr or Sonarr.
- **Schedule:** inside `queue-clean`. Never in `JS_POSTS` or a bulk form.

## Safe commands (one click) and confirmed commands

`POST /act`, `arrtool.py act`. The list is fixed in code: `SAFE_ACTIONS`, `SAFE_COMMAND_SHAPES`, `CONFIRM_ACTIONS`,
`Client._safe_write` (a Grab only of the one release `release_grab` holds), `Client._confirmed_write` (a monitor
change only on the one title `monitor_target` names, compared field by field, exactly one field changing, every
season's flag a true/false; the one file `delete_file` names; the one `POST /history/failed/<id>`, no body, that
`history_failed` names; only the one queue removal `queue_remove` holds, which
also checks the protocol; the one blocklist entry `unblock` names; the one `RenameFiles` body `rename_cmd` holds, set
only where `rename_ok`; the one add body `add_title` holds, through `Client._add_title_write`), `Client._grab_write` (the one `queue_grab` path), `Client._file_search_write` (the one `EpisodeSearch` of a deleted file's own episodes, `file_search`), `side_action`'s fixed calls,
`PlexClient.put`'s two exact shapes, `MediaServerClient.write_refusal`, `Client._fix_write`, and in service `PAGE_ACTS`,
`CONFIRM_ACTS` and `Service.act_args`. A client with `safe_actions` set refuses every other write, on any library.
`release_grab`, `monitor_target`, `queue_remove`, `delete_file`, `history_failed`, `unblock`, `rename_cmd`,
`add_title` and `queue_grab` are set
by `cmd_act` alone (`add_title` by its `act_add_title`), right after it checked that one item (and `monitor_target` by `ls-delete` for the series whose
seasons it unmonitors), so another page client (a fix button, Leaving Soon's delete, detect-deletions) can't send
them.
These may act on any library in the config, protect mode included, unless noted.

**One click**:
- search one title (or one season); refresh one title; Interactive Search (the arr's release list for one title or
  season) and Grab one release from it; Bazarr's "search missing subtitles" for one title; resume SABnzbd
  (`act --do=sab-resume`, `GET /api?mode=resume`; with several SABnzbd servers the button names one,
  `act --do=sab-resume --client=NAME`, the name one of the config's servers, checked in the service and again in
  arrtool's `resume_target`; without `--client` only while there is exactly one server, never a guess). Grab's
  release guid reaches arrtool on stdin (`act --do=grab --guid-stdin`), never in the argument list other processes
  can read; arrtool checks it as it checks `--guid` (one line, at most `SAFE_GUID_MAX`, no control characters).
  A Grab of a torrent the indexer reported with no seeders (the list's `seeds=0`) shows a confirm page first that
  says so; the write is the same Grab.
- **Search now in place** (1.1.0, the owner's decision 8 of 2026-12-18, widened the same day): with the page
  script on, Search now of one title, Search season N (one season of one series) and an episode's Search now (one
  episode) are sent to `POST /act/search-now` instead of `/act`. Gate: `search_now_refusal` and `_script_shape_gate`
  (only `do=search` with at most one `season` number, or `do=episode-search` with one `episode` id; one library, one
  title id, each field once, never `confirmed` or `understood`; only the page script's request), then `/act`'s own
  `_act_post` and `Service.act`. Journal: arrtool's `act --do=search` or `act --do=episode-search`, as from `/act`.
  Undo: none, like any search; a download it starts shows on Queue. With script off the button is the same `/act`
  form.
- **episode search** and **episode releases** (`POST /command {"name": "EpisodeSearch", "episodeIds": [one id]}`,
  `GET /release?episodeId=`; the episode is checked to be the series' own).
- **queue Grab now** (`POST /queue/grab/<id>` for one item the arr lists as `delay` or `pending`, checked to be the
  title's in the arr's `/queue/details?movieId=` / `?seriesId=` list, since Radarr and Sonarr have no
  `GET /queue/<id>`; `Client.queue_grab` allows only that exact path).
- **Resume NZBGet** (JSON-RPC `resumedownload` through `side_action`, the user and password from the variables
  `nzbget.user_env` / `pass_env` name; with several NZBGet servers `--client=NAME` names one, as for SABnzbd).
- **Refresh in Plex** for one item (`PUT /library/metadata/<ratingKey>/refresh`, only in a section `plex.sections`
  lists).
- **Leaving Soon Keep** (no arr or Plex call: holds the title out in Leaving Soon's own state and stages it as Keep in
  pending overlay.json; the hold ends once the title is in Keep).
- **Skip in upgrade search** (snooze: 7, 30, 90 days or for good) and **Stop skipping** (unsnooze) one upgrade-search target (only `sweep-meta.json`,
  `sweep_meta_change`). The sweep takes its lock before it reads `sweep-meta.json`. While a run holds it, the change
  goes to `sweep-inbox.jsonl` (one line, under the inbox's own lock), and the run takes it in before each search and
  while it waits, then empties the inbox: a snooze is never written over, and a title just skipped is not searched. Keep and Skip in upgrade search journal attempt, then ok or error once the state file is saved.
- **Skip the whole series** (7, 30, 90 days or for good) and **Stop skipping the series** on a Sonarr series' title
  page (`act --do=snooze-series` / `unsnooze-series`, `sweep_snooze_series`): exactly one
  key, `<library>:<seriesId>:*`, in `sweep-meta.json`, never an arr call; Sonarr only, no season. Its own gate in
  service (`_act_args`: a Sonarr library, no season, days one of `SNOOZE_DAYS`) and in arrtool;
  taken in by a running sweep and journaled like Skip in upgrade search. While it is set `plan_skip` skips every season of the series (series
  wins); each season's own skip is left as it is, so Stop skipping the series wakes only the series key. Undo: Stop
  skipping the series.
- **Hold again** (`act --do=sweep-hold`, 1.1.1): the undo of **Allow an upgrade…** (below): it
  removes that one target's allow from `sweep-meta.json`, so its guards hold it again. No arr call; taken in by a
  running sweep (before its next search) and journaled like Skip in upgrade search. It works while Report only is on (it only puts the
  guards back).
- An unreadable `sweep-meta.json` or `leaving-soon-state.json` stops every run that would use it (the sweep, a
  Skip in upgrade search, leaving-soon, ls-keep, plan's unmonitor step); it is never taken as empty and written back, which would lose
  the owner's snoozes and Keep holds. Restore it or move it aside to start fresh.

**After a confirm page** (`CONFIRM_ACTS`):
- monitor or unmonitor one title or season (compared field by field with the arr's record, exactly one field
  changing). The Monitor… confirm says that monitoring also turns on the arr's own search for the title (missing
  episodes or a missing film, new releases on RSS, the upgrade search) and that Leaving Soon can offer a
  title it unmonitored again later (a keep tag, or Stage: Keep this copy, holds it for good).
- remove one queued download: a torrent from its client, optionally blocklisted and searched again; a Usenet download
  only from the arr's queue, never from SABnzbd and never blocklisted. Cross-seeds: see AGENTS.md. A removal that
  deletes a torrent's files (anything but a download the last queue report saw as Usenet) is a danger confirm (1.1.2,
  the owner's decision 8 of 2026-12-21): a red banner and the tick box "I understand the torrent's downloaded files
  are deleted from the download client" (`QUEUE_REMOVE_FILES_UNDERSTOOD`). The service refuses `queue-remove` without
  `understood=1` unless the report says Usenet, and passes `--understood`; arrtool reads the live record and refuses a
  removal with `removeFromClient=true` without `--understood` (`QUEUE_REMOVE_FILES_UNTICKED`), before the journal and
  the send. A Usenet removal, and a torrent kept in the client (a cross-seed, an unread client), need no tick.
  The confirm says what this removal will do (1.1.3): `act --do=queue-remove --preview` only reads and runs the
  removal's own checks (`queue_remove_keep`, the client's Remove Failed). A torrent that stays gets an amber confirm
  with the reason, no tick box and `keep=1`: the service then passes `--keep-torrent` and never `--understood`, and
  arrtool leaves the torrent and its files in the client even when a fresh check would let them go. A torrent whose
  files would go keeps the red confirm, and is still kept when the fresh check right before the send says so. When the
  dry run can't be had, the red confirm says it couldn't be checked.
  1.2.11: that form says `blocklist=kept` only when the check said the release will be blocklisted. `keep=1` with
  `blocklist=1` (an older or changed form, which doesn't say) is refused in `act_args`, nothing sent. arrtool reads the
  client's Remove Failed again right before the send, and blocklists a kept torrent only when it is known to be off.
- **Remove from the queue, keep the torrent…** (`act --do=queue-keep`, 1.1.2, the owner's decision 7 of 2026-12-21),
  on the Queue page for a torrent row: the arr forgets that one queue record; the torrent, its files and its seeding
  stay in the client, nothing is blocklisted and no search starts. The one write is
  `DELETE /queue/<id>?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false`, no body.
  `skipRedownload` is fixed false: without a blocklist Radarr and Sonarr start no search either way (only their
  MarkAsFailed reads it), so there is no search choice to offer. Its own gate, `Client._queue_keep_ok`
  (`QUEUE_KEEP_RX`, that exact shape; the one path `act_queue_keep` binds in `Client.queue_keep`, set by `cmd_act`
  alone; the record read again inside the gate and sent only when its protocol is `torrent`; an unread record is
  refused). While `queue_keep` is bound no other queue DELETE gets through, and the Remove… regex is never widened for
  it. Torrents only: the service refuses a form the last queue report shows as Usenet or with any `blocklist`, and
  arrtool refuses a record that isn't a torrent (`QUEUE_KEEP_NOT_TORRENT`) before the journal. Protected libraries:
  as Remove…, allowed (it takes nothing from the client). An amber confirm (no tick box: nothing is deleted) shows
  the dry run `act --do=queue-keep --preview` (only reads: the live record, its client and the exact DELETE); a
  refused dry run shows no button. One row a press (no bulk form), never a schedule, Run now or webhook. Journaled
  first (`_ActJournal` "Remove from queue, keep the torrent: …", the downloadId; attempt → ok / error / unknown).
  Undo: none needed; Radarr/Sonarr may grab it again.
- **Replace file…** / **Delete this copy…**: one file through the arr (the one file `delete_file` names), then search
  again (Replace file…) or unmonitor the title (Delete this copy…). The search is the movie's (`MoviesSearch`) or,
  since 1.1.3, the file's own episodes' (`EpisodeSearch`), read from Sonarr before the delete and each checked to be
  that series' and that file's (`file_search_plan`); the ids never come from the request. One episode goes as
  **episode search** above.
  - **The file the button was made for** (1.2.8, `not_that_file`): the button sends the file's name (`--fname`), and arrtool
    compares it with the app's record on the confirm and again before the delete. Another name, or none: refused. The
    numbers alone fit another title's file once a library points to another app, or its app was set up again. The title is
    compared too (`not_that_title`), since two titles can have a file of one name: the app's whole title, with only what a
    row adds to it (year, season or episode, " in <library>"). Under its heading the confirm shows the title and file as the
    app has them now. By hand, without `--fname`, only the numbers count.
  - **A file of several episodes** (approved by the owner on 2026-12-22): one `EpisodeSearch` with exactly the ids that
    file held, 2 to `FILE_SEARCH_MAX` (10). Its own gate, `Client._file_search_write`: the one body `bind_file_search`
    bound, whole ids above 0 and none twice, once, and only after the arr answered that same file's
    `DELETE /episodefile/<id>`. Every other `EpisodeSearch` a page button sends stays one id. By id because Sonarr's
    `EpisodeSearch` looks for an episode monitored or not (also after "Unmonitor Deleted Episodes" turned it off),
    while its `SeasonSearch` skips unmonitored ones.
  - **When the ids can't be read, or there are more than 10**, the file's season is searched (`SeasonSearch`), only when
    that can't skip one of its episodes: the series and those episodes (all of the season's, when the file's aren't
    known) are monitored and Unmonitor Deleted Episodes is off, each read plainly. Otherwise nothing is deleted, and the
    page says so instead of showing the confirm.

  The confirm page names the episodes or the season that is searched. It says when the title or some of its episodes
  aren't monitored, or won't be once the file is gone:
  nothing looks for it after that one search, and it isn't on Wanted. arrtool reads the arr's Recycle Bin first and refuses without the confirm's tick box when there is none.
  - **The other libraries are read right before the delete** (1.1.4, `file_delete_check`, at the confirm page too): it
    is refused for a file in a Usenet folder (as Replace corrupt file…, by the app's path, the path here and with links
    followed), and when another library of that app lists this same file (compared through `storage.path_map` with links
    followed; a hardlink is a file of its own, one name reached through two mounts is not), has one of the same name that
    nothing proves to be another file (the same size on another file system: it may be this one, seen through a second
    mount), has no storage folder while this library has one, or the other way around, still lists another
    name in this file's folder that isn't there (it can be this file, renamed. Since 1.2.8 whatever size that app lists, also on two file
    systems, and when the title's folder has a new name too), or can't be read (an answer that is no list, or no file for a
    title that says it has one, counts as not read).
  - **The same title's files must all be there** (1.3.2), for a movie and a series: refused when another library of that app lists any
    file of the same title (one TMDB or TVDB id) that isn't at its place, wherever this file lies, whatever the names and sizes. It can be this
    file, renamed or moved. Also when something else lies at that place (empty, no plain file, or another size while this file has the
    listed one), when nobody can look (no storage folder covers it, or its disk doesn't answer), and when this title or that one has no id. The
    refusal names the library, the missing file and what to do. Another title's missing file stops nothing. `same_file` only says how sure it is. What gets
    it going again: the right folder in that library and then Refresh & Scan there, or for a movie `renamed_home` (below). A scan
    that doesn't find the file makes the app forget it, and then nothing refuses: each refusal that asks for a scan says so (`SCAN_LAST`).
    **The limit:** Radarr and Sonarr also scan by themselves (every 24 and 12 hours, unless Rescan after refresh was changed there), and after such a scan this gate no longer knows of the file. For a
    library on Windows, whose paths no storage folder can cover, it says to delete the file in Radarr or Sonarr.
    **Delete this copy…** is also refused when no other library has a copy now, or only one that is gone from the disk, unreadable, empty, not
    the size its app gives (`on_disk`), or failing in the last integrity scan and unchanged since (`integrity_failed`); the confirm's "Keeps:" names only copies read then, never the storage
    report's. When no
    storage folder covers either library's path, one with the same file name is refused whatever its size (1.2.6: an app
    can list an old size). Since 1.3.2 any other name is refused there too, until the storage folders are set (1.2.1 to 1.3.1 only said so).
  - **The other library's movie folder has a new name** (1.3.2, `renamed_home`, **Replace file…** of a movie only): the one way past a file
    of the same title that isn't at its place: it may go on when that library's own file is
    found beside the old folder. All of this must hold, read at the confirm and again right before the
    delete: that file isn't where its app lists it, and the folder around its title's is there; exactly one folder beside it holds a
    file of that file's own name and exact size, not through a link; that folder is called after the movie, with its year; it can't be another title's, in any
    library; and the file that goes has another name and another size. Anything else, or anything that can't be looked at, is refused as
    above. The confirm names the folder. **Delete this copy…** stays refused then and names it too; the other deletes don't look.
  - **One title's file at a time** (1.2.6, `delete_lock`): this delete, Replace corrupt file…, Remove this fake…, Leaving Soon's delete and
    Empty expired… take one lock (`delete-file.lock`), so two presses can't each count on the other's copy. A new delete of a title's file takes it too.
  - **Also blocklist the release** (`--blocklist`, Replace file… only): one more tick box on that confirm,
    shown only when `blocklist_release_check` (it only reads, run for the confirm page) finds in the arr's history the
    import of this file and the grab with the same download id, and that grab was a torrent. Refused in code, and
    never shown, for a Usenet grab (protocol 1, or a SABnzbd/NZBGet download id), a grab or import not in history, a
    file whose history names more than one download, a release already marked failed, or `--after unmonitor`. The
    one write is `POST /history/failed/<grab's history id>` with no body (`Client.history_failed`, set by `cmd_act`
    after re-checking it all right before the send), journaled first, after the file delete and before the search;
    at most one per confirm; never automatic, scheduled, from a webhook or Run now. Radarr's and Sonarr's
    `MarkAsFailed(id)` publish the failure with no tracked download, so the download client and its files are not
    touched. Undo: the only undo is removing the entry from the arr's Activity → Blocklist (the page's Unblock). Like
    Replace file… and Delete this copy…, it is allowed on a protected library.
- Manual Import one needs-you download (`import-as --apply`, copy mode, its dry run on the confirm page; a Usenet
  download only when its download client in the arr is known to have Remove Completed off, checked by the page and
  again by arrtool with `force_import_usenet_refusal`; `import` is never allowed on a protected library). Every file
  must be in the app's list for that download and outside the title's own folder. Sonarr 4 is never asked with a
  series id (it would list the show's library files, and importing those deletes them): only the show it matched.
  1.2.1: the confirm page names each file the library has now that the app deletes first, and says if its Recycle Bin keeps
  it. Refused when the current file can't be read, and when two files of the download are for the same film or episode
  (the second would delete the first). The look's fingerprint goes with the press (`--key`): if a file, its size, a file
  it replaces or the Recycle Bin changed, nothing is sent.
- **Force import…** (`act --do=force-import`), on the Queue page for a download the
  queue report marks `force_import`: one the arr blocked only as a sample (`Sample`, `SampleIndeterminate`) or as
  matched by id (`MatchedToMovieById`, `MatchedToSeriesById`). The confirm page is `--preview` (only reads): each
  file, its quality, size, episodes and what blocked it, the files left out, and in a warning each file the library has
  now that the app deletes first, with whether its Recycle Bin keeps it. The one write is `POST /command`
  `{"name": "ManualImport", "importMode": "copy", "files": [...]}` with the arr's own match only (the queue record's
  movie, or its series and the episodes the arr matched: never another title, that is `import`), each entry exactly
  `FORCE_IMPORT_ENTRY_KEYS`, one download id, at most `FORCE_IMPORT_MAX` (20) files (`force_import_body_ok`),
  held in `Client.force_import` by `act_force_import` alone and checked again in `Client._force_import_ok`. Copy
  mode: the arr hardlinks or copies; the download is never moved or deleted. Refused: a protected library (in the
  client too), a file with any other rejection, a "sample" under `FORCE_IMPORT_SAMPLE_MIN_MB` (300), a "sample" of any
  size where the library has a file already (1.2.1: the app deletes that file first, and it calls a broken download a
  sample too), any import when the current file can't be read, two
  files for the same film or episode (both left out), and a Usenet
  download unless its download client in the arr is known to have Remove Completed off (on, unknown or unreadable:
  the arr could delete the job's files after the import; AGENTS.md: Usenet downloads). A danger confirm with a tick
  box (`understood`, checked by the service and arrtool) and the preview's fingerprint (`--key`): if what the arr
  would import or replace changed, nothing is sent. Journaled first (`_ActJournal`, the download id). Undo: none here (Delete
  the file in the arr).
- <a id="import-this-edition"></a>**Import this edition…** (1.3.0, `act --do=lidarr-edition`), on the Queue page and To fix: the one
  write to an album in Lidarr. For a finished download Lidarr didn't import because its tracks aren't those of the edition it
  expects, and only when exactly one other edition of the album has exactly these tracks (each file's disc, number, name and
  length, from its tags; two editions that fit: none is suggested). A press by hand only, one album a press; never a job. The
  confirm page is `--preview` (only reads): both editions, and each file with its track. The writes, in this order:
  - `PUT /album/<id>` with the album as Lidarr has it, read again right before the send, where only two editions' `monitored`
    differ: the old one off, the new one on (`lidarr_edition_only`).
  - `POST /command` `{"name": "ManualImport", "importMode": "copy", "files": [...]}`: each entry exactly `LIDARR_IMPORT_KEYS`, one
    download id, one track a file, that album and that edition, at most `LIDARR_EDITION_FILES_MAX` (100) files
    (`lidarr_import_body_ok`). Not sent when Lidarr, asked again after the first write, refuses a file or matches it otherwise.
    When it isn't sent, fails or brings in too little, the button can't be pressed for it again: the result says to finish it in
    Lidarr, Activity → Queue → Manual Import (1.3.1).

  Both are bound in `Client.lidarr_edition` by `act_lidarr_edition` alone, each once, in that order; every other write to a
  Lidarr but the queue removal stays refused. Refused: an album Lidarr has files for (they would no longer count), a file with any
  other rejection, a download that isn't waiting for its import, and a Usenet download unless its download client in Lidarr is
  known to have Remove Completed off. A danger confirm with a tick box (`understood`) and the preview's fingerprint (`--key`).
  Journaled first, with the old edition's id and name. Lidarr calls the import successful also when it brought nothing in, so its
  count of the album's files is read afterward and said. Undo: none here. The old edition can be picked again in Lidarr, but it
  then no longer counts the imported files as this album's (tried on Lidarr 3.1.6).
- **Unblock** one blocklist entry (`DELETE /blocklist/<id>`, the entry found in the title's own blocklist first;
  Unblock or Unblock and search).
- **Rename one title** or one season: the arr's `GET /rename` preview shown old → new, then `RenameFiles` with
  exactly those file ids, re-checked against a fresh preview; refused on a protected library unless it has
  `"rename": true`. **Rename selected…** on Mis-scored files (`/mismatches/rename-bulk`, at most 10 titles) shows every
  ticked title's preview on one confirm page, then sends each title's single Rename through the same `act` checks,
  rate limits and journal; a title refused there is left out and named. Undo: none (rename back in the arr).
  Both confirms are amber and say what a media server may do with a renamed file, and when no title of the library was
  renamed and checked on the Naming fix (`naming_unchecked`; words only, it refuses nothing). **Tick box (1.3.0, the
  owner's yes of 2026-12-29):** more than 20 files of one title (`RENAME_TICK_FILES`), and every Rename selected…. The
  service refuses `confirmed=1` without `understood=1`; `arrtool act --do=rename` refuses more than 20 files without
  `--understood` (`RENAME_UNTICKED`), and Rename selected… passes `--bulk=N`, which needs it too (`BULK_ACT_MAX`: 10).
- **Refresh in Jellyfin/Emby** for one item (`ms-refresh`) is one press since 1.3.0: see Jellyfin and Emby below.
- **Add to Radarr/Sonarr…** for one untracked title folder of the last storage-audit (`act --do=add-title`; the
  page sends the folder's id, never a path). The confirm page is `--preview` (only reads): the arr's root folder that
  holds the folder, the arr's own `GET /movie/lookup?term=` / `/series/lookup?term=` of the folder's name (an id in
  the name, such as `{tmdb-603}`, is looked up as `tmdb:603`), and its quality profiles; the owner picks the match,
  the profile and monitored or not. The one write is `POST /movie` or `POST /series` with exactly the fields in
  `ADD_TITLE_FIELDS` (`add_title_body_ok`: `addOptions.searchForMovie`, or `searchForMissingEpisodes` and
  `searchForCutoffUnmetEpisodes`, false; Sonarr's `monitor` all or none; the path inside the root folder), built from
  a fresh lookup of the picked id and held in `Client.add_title`. Refused on a protected library (in the client too),
  for a folder under the Usenet folders (a `usenet` component or `sab`/`nzbget.path_map`), a folder no root folder of
  that library holds, a folder in a Recycle Bin (this app's, read then; the others' from the last storage check; 1.2.6),
  a folder or a title the library already has, a link, and Sonarr 3. Journaled (attempt → ok,
  without the seasons list). Undo: by hand: remove the title in the arr and don't tick Delete files.
- **Allow an upgrade…** (`act --do=sweep-allow`, 1.1.1): the owner's release of one
  upgrade-search target the guards hold (a movie, or one season: `<library>:<id>:` / `<library>:<seriesId>:<season>`,
  the snooze keys). The one write is an `allow` entry in that key of `sweep-meta.json`: `{"guards": [...], "fp":
  <16 hex>, "at": <time>}`, never an arr call. It lifts only the guards it names, and only `drift`, `handpicked` and
  `compact` (`SWEEP_ALLOW_GUARDS`): never the until score, a block-scored file or unread history (`unread`). The
  confirm page is `--preview` (only reads: why-not for exactly that title): every guard that holds it, with its
  reason, and the file names a download could replace (`files_fp` fingerprints their ids and `dateAdded`); refused
  when nothing holds it or a guard it can't lift does. The confirm is amber with a tick box (*I understand the upgrade
  search may download a copy that replaces the file(s) named above*), checked by the service and by arrtool
  (`SWEEP_ALLOW_UNTICKED`), and carries the preview's key (`--key=<fp>-<guard.guard>`, `SWEEP_ALLOW_KEY_RX`, ending
  in `\Z`); a key in the first press's form is dropped. The sweep reads the allow under its lock (`plan_skip`,
  `sweep_allow_apply`): a guard it names is skipped for that key while the target's files have the fingerprint it was
  made for; the first guard left still holds it. Once the files change (an upgrade, a new hand-pick, a re-import),
  the allow is void and the apply run drops it, so the new file is guarded again. A running sweep takes it in as it
  does a Skip (the target joins its next list); journaled attempt → ok / error (`sweep`, `STATE`, `sweep-meta.json <key>`); refused while Report only is on.
  Any library in the config, Read only included, as Skip in upgrade search. Where: Why not's target table, the title
  page's Diagnostics (Upgrade search) and To fix → **Held by the upgrade search's guards**. Never a schedule, Run now
  or webhook; not in `JS_POSTS`. Undo: **Hold again**, before a download starts; a file already replaced stays
  replaced.
- **Put the date back…** for one Plex item (plex-addedat's plan and rules for that item, journaled in a
  `plex-addedat-*.jsonl` journal so `plex-addedat --undo` covers it) or one Jellyfin/Emby item (`ms-fix-date`).

Never add a delete of a title or more than one file, a profile, format, tag, path or settings change (beyond the Apps
fix buttons), a bulk monitor-on (it exists only as To fix's capped **Monitor the ticked…** below, approved by the owner
on 2026-12-19), rename beyond Rename selected… or unblock, a Usenet blocklist or client delete, or another app to
these lists. Bulk exists only on the dedicated pages below (Leaving Soon delete, qBittorrent,
quarantine), in Mis-scored files' **Rename selected…** above (10 titles, each its own single Rename), and in To fix's
bulk forms of the one-title commands below, each with its own cap and confirm. They have no undo apart from the date
fixes, Stop skipping and the Apps fix buttons.

### To fix's bulk forms of the one-title commands (`/fix/bulk-act`, 1.0.9)

Each To fix section has one bulk bar (`bulk_bar`: the form its tick boxes belong to, sticky while a row is ticked, "N
ticked" counted by CSS, Select all N in this section and Select these N). Beside Hide selected and Stage
selected, the bar shows a button for each command in `FIX_BULK_ACTS` that at least one row of the section offers
(`FIX_BULK_BUTTONS`: one line a list). Which rows a button takes, and why not, has one answer (1.1.3,
`fix_row_refuses`; for the buttons with a gate of their own it comes from that gate's own table): the tick boxes carry
it (`data-no`), so with script a button none of the ticked rows takes is off with its reason and one some of them take
says "2 of the 5 ticked"; without script the bar prints the counts. It opens nothing: the press looks each row up
again and is refused with each row's reason when it takes none. Each button is the bulk form of a single command
above, and nothing else:

| Button | The single command | Cap a press (`arrtool.BULK_ACT_MAX`) | Undo |
|---|---|---|---|
| **Search the ticked…** | Search now / Search season N / Search episode (`search`, `episode-search`) | 10 | none: a search can't be taken back; a download it starts shows on Queue |
| **Search subtitles for the ticked…** | Bazarr's Search subtitles (`subs`) | 10 | none here: delete a subtitle in Bazarr |
| **Rescan the ticked…** | Rescan files (`refresh`) | 20 | none needed: it only reads the files again |
| **Refresh the ticked in Plex…** | Refresh in Plex (`plex-refresh`) | 20 | none needed |
| **Refresh the ticked in Jellyfin or Emby…** (1.3.0, the owner's approval of 2026-12-29) | Refresh in Jellyfin/Emby (`ms-refresh`) | 20 | none needed |
| **Unmonitor the ticked…** | Unmonitor… (`unmonitor`) | 10 | Monitor… on each title's page |
| **Monitor the ticked…** (1.1.1, the owner's approval of 2026-12-19) | Monitor… (`monitor`) | 25 | Unmonitor the ticked… (or Unmonitor… on each title's page); a download that already started stays until removed on Queue |
| **Skip the ticked for 30 days…** | Skip in upgrade search, 30 days (`snooze`, `snooze-series`) | 40 (the page sends at most 40 commands in 10 minutes, `ACT_BURST`) | Stop skipping the ticked…, Stop skipping on each title, or wait 30 days |
| **Stop skipping the ticked…** (1.3.0, the owner's approval of 2026-12-29) | Stop skipping (`unsnooze`, `unsnooze-series`) | 40 | Skip the ticked for 30 days… |
| **Allow upgrades for the ticked…** (1.1.1) | Allow an upgrade… (`sweep-allow`) | 25 | Hold again on each title's page or Why not; a download that already started stays until removed on Queue |

- **Wanted** (1.3.0, the owner's yes of 2026-12-29): Missing and Below cutoff have the same tick boxes and **Search the ticked…**, the
  first row of the table above: 10 a press, the confirm that lists each one, a journal line for each, no Undo. The ids (`wanted:…`)
  are looked up in the Wanted lists this service read itself; one that isn't on them, or isn't out yet, is left out. An episode whose
  whole season is ticked too is searched once, with its season. A press fits in what is left of **Searches a day**
  (`sweep.max_searches_per_day`): the upgrade search's own searches and the page's search commands of the last 24 hours are counted,
  one for each command, on the confirm and again before each one. At the limit, or when they can't be counted, nothing is sent. With no
  limit set, only the 10 a press holds. `kind` can only be `search`.
- **What the request carries:** `kind` (one of `FIX_BULK_ACTS`) and the ticked To fix row ids (`id`, at most 200,
  each at most 400 characters). The commands come from each row's own buttons in the service's own To fix list
  (`fix_row_bulk_fs`), never from the request; a group row stands for its titles; a hidden row and a Broken now row
  have none. A ticked row without that button is listed as left out, with why.
- **Confirm:** the first press shows a blue confirm page (`render_fix_bulk_confirm`) listing every command (title,
  library, what is sent), the rows left out, the cap and the commands past it, and the three lines (what happens,
  what stays, undo). It sends nothing. **Monitor the ticked…** is the one danger confirm among them (`"danger"` in
  its `FIX_BULK_ACTS` entry): red, with a red banner that says monitoring turns on Radarr/Sonarr's own searching and
  RSS and the upgrade search for each title or season listed, and how many may download a new copy, a "What can't be
  undone" line (the downloads), and the undo (Unmonitor the ticked…). Its tick box reads *I checked the list: monitor
  these 3 titles; each may download a new copy*. The confirm carries each listed command's fingerprint (`cmd=`,
  `fix_bulk_key`, `FIX_BULK_ACT_KEY_RX`, ending in `\Z`) and the row ids back.
- **Tick box (1.0.9, the owner's choice):** a second deliberate step, nothing to type and no password per press. The
  go button needs *I checked the list: unmonitor these 3 titles* (the kind's words and the count, `fix_bulk_check`),
  and names the count too (**Unmonitor 3 titles**). The service refuses `confirmed=1` without `understood=1` and shows
  the same confirm again with one line (`FIX_BULK_UNTICKED`); nothing is sent. Each command then passes
  `--understood` with `--bulk`, and `arrtool act` refuses `--bulk` without it (`BULK_ACT_UNTICKED`) before it reads
  anything.
- **No tick box for Search, Search subtitles, Rescan and Refresh in Plex (1.1.2, the owner's decision of
  2026-12-21):** they delete nothing and change no setting, so their confirm page has no tick box
  (`fix_bulk_ticks`), `confirmed=1` with the confirm's list sends, and `arrtool act` takes `--bulk` without
  `--understood` for exactly these commands (`BULK_ACT_NO_TICK`: `search`, `episode-search`, `subs`, `refresh`,
  `plex-refresh`). The confirm page, the list check, the cap, the rate limits and the journal stay as above. Every
  other kind (Unmonitor, Monitor, Skip, Stop skipping, Allow upgrades) keeps its tick box in the service and in arrtool.
- **Re-check at send:** the confirmed press plans again from the To fix list as it is now; a command the confirm
  didn't list, or a row fixed or hidden since, is left out; a forged or oversized `cmd` list refuses the whole press.
  Then each command is sent as the single command through `Service.act` (its `act_args` checks, `ACT_EVERY` and
  `ACT_BURST` rate limits, `act_slots`), one after another, behind the Working… page; one refusal doesn't stop the
  others, and the result names each one not sent.
- **Cap, in the service and in arrtool:** the service counts the press and sends at most the kind's cap (the rest
  are counted on the confirm).
  Each command passes `--bulk=N`: the count the service made.
  `arrtool act` can only check the count it is given: it refuses a command with no bulk form, or a count past
  `BULK_ACT_MAX` for it (`bulk_act_refusal`), before it reads or writes anything.
- **Libraries in the confirm's list:** each `cmd=` names its library with arrtool's own instance-name pattern
  (`INSTANCE_NAME_RX`). Only **Refresh the ticked in Plex…** leaves it empty: a Plex item is its ratingKey alone.
  **Refresh the ticked in Jellyfin or Emby…** has the server (`jellyfin` or `emby`) in that place, and that server's own
  item id. It keeps the tick box: the decision of 2026-12-21 names only the commands listed above.
- **Journal:** each command is journaled by `arrtool act` as the single one is (attempt, then ok / error), and the
  service log notes the press first.
- **Libraries:** the same as the single commands: these may act on any library in the config, protect mode included.
- Refused without a page password (the buttons show, off), for a viewer and cross-origin.
- **Report only:** while it is on, every kind that sends to an app (search, subs, refresh, plex-refresh, unmonitor,
  monitor) and any kind that isn't one is refused, its confirm page included (409, checked by kind in `_fix_bulk_act_post` and
  `fix_bulk_send`, `FIX_BULK_REPORT_ONLY_KINDS`). Only **Skip the ticked for 30 days…** (`snooze`) still works (owner
  decision, 1.0.9, like the row's own Skip): it only hides rows here, writing this tool's own state and never an app,
  with the same cap, tick box, journal and rate limits. `arrtool act` checks it too: an `--bulk` command other than
  `snooze` / `snooze-series` (`BULK_REPORT_ONLY_OK`; **Stop skipping the ticked…** isn't one) goes through `report_only_gate` before it reads anything.
- Never a schedule, Run now or webhook, and never sent by page script (`/fix/bulk-act` is not in `JS_POSTS`). Never a
  delete, move, removal, grab or import: those stay one at a time (or on their own bulk pages).
- **Allow upgrades for the ticked…** (1.1.1): only on To fix → **Held by the upgrade search's guards**,
  whose rows come from `state/sweep-preview.json` (the last plan, read by the service). Each row's command carries
  the preview's key (the files' fingerprint and the guards, `bulk_key`, never a form field), and the confirm's `cmd=`
  fingerprint ends in it, so a row whose files changed since the confirm is left out. Its confirm is amber
  (`"tone": "warn"`), and each line names the files and the guards lifted. A row a guard it can't lift holds (the
  until score is never listed; a block-scored file, unread history) has no command. A monitor turned on
  only as **Monitor the ticked…** (approved by the owner on 2026-12-19): at most 25 a press, its red confirm and tick
  box, each title's single Monitor… sent through `Service.act` as above.
- **Where the rows come from (1.1.1):** To fix → **Unmonitored but upgradable** offers Monitor… (and the bar's Monitor
  the ticked…), and **At your quality and still monitored** offers Unmonitor… (and Unmonitor the ticked…). Both lists
  come from the daily audit, which only reads (`arrtool_parts/monitor_review.py`, `monitor-review.json`): titles,
  quality profiles (`cutoffFormatScore`, the quality cutoff, Upgrades Allowed), scored files and, for the first list,
  the arr's grab history (`data.releaseSource`). Rows of a protected library are listed too, as the single Monitor… /
  Unmonitor… act on any library in the config.

## Apps fix buttons

On the Apps page, for Prowlarr and any Radarr/Sonarr in the config, protected libraries included, never Lidarr,
Readarr or Whisparr. All but the two tests (below) are `CONFIRM_ACTS` with a `--preview` read that the confirm page shows as the exact before →
after. A field change sends the record the app has now (read just before) with only the named field changed;
`Client._fix_write` reads it again and refuses any body where another field, or another entry of `fields`, differs,
or the value isn't the button's (`FIX_FIELD_ACTIONS`). Journaled in `journals/actions-*.jsonl` with the record's id
and name, the field, before and after, then read back. Undo (Apps → Changed from this page) is the same action with
the old value (`--value`), accepted only when it is the before of the newest journaled change to that record and field.
Since 1.2.10 the record must also still have the name it had then; of several records, only a renamed one is refused.

- `prowlarr-retest`: `POST /api/v1/indexer/test` with exactly the indexer's record as Prowlarr has it now, or
  `POST /api/v1/indexer/testall` (no body).
- `arr-retest`: `POST /api/v3/indexer/testall` (no body) in one arr.
  Both tests are one press since 1.3.0 (the owner's approval of 2026-12-29): they change no setting. Every other check stays: the
  owner's login, same origin, the page password, Report only, the rate limits and the journal. Never in `JS_POSTS`. Apps' button
  for the same test in several libraries keeps its confirm page.
- `prowlarr-sync`: `POST /api/v1/command` with exactly `{"name": "ApplicationIndexerSync"}`.
- `indexer-disable`: `PUT /api/v1/indexer/{id}`, `enable` false (Undo: true).
- `indexer-priority`: `PUT /api/v1/indexer/{id}`, `priority` 50 (Undo: the old 1..50). Also on the Indexers page
  (`/indexers`), as **Set priority to 50 (lowest)…** on a row whose suggested priority is lower than its current one (a higher
  number) and that isn't at 50 yet, only when there is no **Set the suggested priorities…** button (the scorecard has
  no report time or no Prowlarr ids): one number per indexer. The Prowlarr id comes from the same scorecard report's
  `indexer_health` rows.
- `indexer-suggested` (Indexers page, **Set the suggested priorities (N)…** under the Grab results by indexer table): `PUT
  /api/v1/indexer/{id}`, `priority` to the scorecard's suggestion (1..50), one indexer at a time, at most 20. The request
  carries only the scorecard report's time (`--target`, 14 digits); arrtool reads the ids and numbers from its own
  `scorecard.json` and refuses when that report has changed since the page was drawn. An indexer is written only when
  Prowlarr still has the name and the priority the report read (one changed in Prowlarr since stays, and the confirm
  page says so); each is read back after. An indexer Prowlarr no longer has is skipped and named. An indexer that is
  off in Prowlarr, or whose definition is gone (Prowlarr's IndexerNoDefinitionCheck; Prowlarr can't save it), is left
  out of the batch and of the page's count (`priority_move_skipped`); the gate itself is unchanged. When no indexer
  would change, it refuses before the confirm page. Each write is journaled as an `indexer-priority` change (`via:
  indexer-suggested`), so Apps → Changed from this page has an Undo per indexer through that gate. arrtool returns
  what it wrote as data (`done`: id, name, number); the page lays it over the scorecard by Prowlarr id, as it does
  each `indexer-priority` press (an Undo included), until the next scorecard.
- Also on the Indexers page: each flagged row of **Prowlarr indexer health** (`/indexers#health`; flagged failing, slow,
  nothing grabbed or backed off by Prowlarr) gets the buttons Apps gives the same finding: **Retest** (`prowlarr-retest`, that one
  indexer, one press), **Set priority to 50 (lowest)…** (`indexer-priority`) and **Disable…** (`indexer-disable`), through the same
  `fleet_acts` rules, `/act` confirm page, journal and Undo. The Prowlarr id comes from the Apps check's report, never
  from a request. A row whose indexer **Set the suggested priorities…** also sets has no **Set priority to 50
  (lowest)…** there: it names its suggested number and links to that button, so the page recommends one number per
  indexer. Neither gate's value changes (Apps keeps the button).
- Also on the Indexers page: **Prowlarr sync** (`/indexers#sync`) shows **Sync now…** (`prowlarr-sync`, the same form
  and confirm page as Apps) once, above its table, only when the Apps check found a library that differs from what
  Prowlarr syncs. No target: Prowlarr's sync covers every app.
- `indexer-reject-blocklisted`: `PUT /api/v3/indexer/{id}` in one arr, for each torrent indexer the
  indexer-blocklist finding lists (at most 20), the `rejectBlocklistedTorrentHashesWhileGrabbing` entry of `fields`
  on (Undo: off, one indexer). Prowlarr writes its own value of this setting into the indexers it syncs, so on those
  it holds only until the next sync: the row and the confirm say so and name Prowlarr's own switch (Settings → Apps →
  the app, Show Advanced). Where that switch is known, the library's Prowlarr indexers get `prowlarr-app-reject`
  instead, and this button only the ones that aren't from Prowlarr.
- `prowlarr-app-reject` (1.1.10, **Turn it on in Prowlarr…**, approved by the owner on 2026-12-25): `PUT
  /api/v1/applications/{id}` in Prowlarr, only the `fields` entry `syncRejectBlocklistedTorrentHashesWhileGrabbing`
  on, for the one app that is this library's. Its own gate kind (`appfield`): the path takes no query (so never
  `forceSave`) and never `/bulk`; the app is read again inside the gate, and the body must be that record with only this
  value changed. Refused, too, unless it is a Radarr or Sonarr app at Full Sync whose key Prowlarr hides (exactly
  `********`, which Prowlarr reads back as "keep the one you have") and which has the setting.
  - **Which app:** the one whose address is the library's: the same host, port and path, worked out again at the press.
    Two that fit, or none: no button, and a press is refused. So is the only app on the same port at another host, which
    the Apps check does read. The confirm page names the app's address.
  - **While Prowlarr syncs** (its Sync App Indexers queued or started): refused, "Try again in a minute".
  - **What Prowlarr does then** (seen on Prowlarr 3.2.1 with Radarr 6.0.4, 2026-12-25): it tests its connection to the
    library first (one that fails is a 400, and nothing is saved), saves, and passes the value on to that app's enabled
    torrent indexers a few seconds later. That is its usual sync, so it may send an indexer a test search, puts back its
    own priorities, seed limits and categories, adds back indexers deleted in the library, and removes ones whose
    categories no longer match; the confirm page says all of it. An indexer that is off or failing in Prowlarr gets the
    value at a later sync.
  - **Journal, read back, Undo:** as every field button, with the library's name, never the record. The result says that
    Prowlarr is passing it on, not that it is done in the library; the Apps check runs again after two minutes. Undo: off,
    through the same gate, only as the old value of the newest journaled change.
  - Only from Apps, one press at a time: never on a schedule, not in Keep it fixed and not on Recommended setup. Report
    only stops it like every write.
- `delay-protocol`: `PUT /api/v3/delayprofile/{id}`, `preferredProtocol` to the protocol that has a client.
- `mm-propers`: `PUT /api/v3/config/mediamanagement/{id}`, `downloadPropersAndRepacks` = `doNotPrefer`.
- `mm-episode-title` (Sonarr): `PUT /api/v3/config/mediamanagement/{id}`, `episodeTitleRequired` =
  `bulkSeasonReleases`.
- `cutoff-score` (1.0.7, **Set it to what the formats reach…**, Apps finding "Upgrade until score is out of reach"): `PUT
  /api/v3/qualityprofile/{id}` in one arr, `cutoffFormatScore` set to the most the profile's own formats can reach
  together (the sum of its positive format scores, worked out by arrtool from the profile it reads just before; never
  a value from the request), only when Upgrades Allowed is on and the cutoff is above that sum. Offered only where the
  plan doesn't set the cutoff itself: a Read only library (the Apps fix rule; the confirm page says so) or an add-on
  library with no `cutoffFormatScore` in its thresholds; a Managed library's row keeps its link to Changes, and arrtool
  refuses one whose plan owns the cutoff. The field gate refuses any other difference, as for every field button.
  Undo: the old number, through the same gate.
- `proxy-host` (1.0.7, **Point Prowlarr's proxy here…**, on Indexers → Prowlarr indexer health and the Apps
  Cloudflare card): `PUT /api/v1/indexerproxy/{id}` in Prowlarr, only the `fields` entry `host` changed, for a
  FlareSolverr indexer proxy whose host isn't this container's Cloudflare cache. Offered only when `cloudflare.proxy`
  is on and the cache answers (the Apps check read its stats). arrtool picks the host itself (`http://optimizearr:PORT/`,
  then the container's own hostname; never a value from the request) and first sends each to Prowlarr's own test,
  `POST /api/v1/indexerproxy/test` with the record Prowlarr has now and only that host changed (gate kind
  `proxytest`: exactly that body, nothing saved); the first that passes is written, none passing refuses with the
  reason. Each test is journaled too (`do: proxy-test`), the confirm page's own test included (marked
  `preview: true`). Credentials, tags and every other field are refused by the
  gate. The journal keeps the old host only when it is a plain address. Undo (**Put the old host back…**): the old
  host, through the same gate, without a test.

**When the app refuses the save.** Radarr, Sonarr and Prowlarr test an enabled indexer before they save it (Prowlarr on
every save, Radarr and Sonarr when something changed), and answer HTTP 400 when the test fails; nothing is saved. An
indexer that works but has nothing recent in its categories is refused the same way. So a field button, the suggested
priorities, Apply to all and Keep it fixed all skip that one, name it with the app's own reason (`save_refused`; the
indexer's address is hidden) and go on with the rest; when all are refused, the button says so and nothing changed.
The Undo of such a setting can be refused the same way, until the indexer passes its test. The save is never forced
(`forceSave` is not in any gate). Any other error, no answer, or a read back that differs still stops the batch.

### Apply to all: the same Apps fix in several libraries

`POST /apps/apply-all` (`APPS_BULK_POST`), Apps → **Same fix in several libraries** → **Apply to N libraries…**:
the same `indexer-reject-blocklisted`, `delay-protocol` (one protocol a kind), `mm-propers`, `mm-episode-title` or
`arr-retest` act each library's single button sends, called once per library (`apps_bulk_apply`). No new shape and no
widened gate: each call is `Service.act` with the single button's fields, so `_fix_act_args`, the rate limits,
arrtool's `act_fix` and `Client._fix_write` check it exactly as they check the single press. `prowlarr-app-reject` is
offered here too (one app in Prowlarr for each library, one call at a time); no other Prowlarr button is, and never
`indexer-delete`.

- **What the request carries:** one kind (`APPS_BULK_KIND_RX`) and library names. The ids and values (indexer ids,
  the delay profile and its protocol) come from the last Apps check's report through `fleet_acts`, never from the
  request; a library the report doesn't flag for that kind is refused (`apps_bulk_pick`).
- **Confirm:** each library's `act --preview` (only reads), shown now → after, a tick box per library; the same tone as
  the single button's confirm (blue). A library already set, or one that can't be read, has no tick box.
- **Re-check:** right before each library's send a fresh `--preview`; when every record already has the value the
  library is skipped and named, nothing sent. arrtool reads the record again inside the gate as always.
- **Journal:** each library is its own `act`, so `journals/actions-*.jsonl` has its own attempt → ok / error rows, with
  the record's id and name, the field, before and after. The press itself (kind, libraries, outcome) is kept in
  `state/apps-bulk-presses.json` (the last 20, no ids beyond library names) for Undo all.
- **Errors:** one library's refusal or error is noted and the next library goes ahead; the result page lists each
  library: done, skipped (already set) or not done, with why. An indexer the app refuses to save (below: *When the app
  refuses the save*) is named, and the library's other indexers go on.
- **Cap:** one kind a press; at most `APPS_BULK_MAX` (20) libraries; the single gate's own caps (20 indexers a library)
  still apply per library; the press is rate-limited like a button (`ACT_EVERY` per kind).
- **Undo:** each library's **Undo…** on Apps → Changed from this page, as now; and `POST /apps/undo-all`
  (`APPS_UNDO_ALL_POST`, **Undo all from this press…**, its own confirm page): for each library of the press, the Undo
  that Changed from this page offers (`fix_recent`: the same act with the old value, only where this press's change is
  still the newest), Reject Blocklisted's indexers of one library in one act (at most 20, then the next act). It reads
  every change of the press, not only the 60 the page lists, a library that failed part way included. A setting
  changed again since is left and said, and so is a library with nothing left to put back. Once a newer Apps check
  finds a setting at its old value again, its Undo goes (`mark_set_back`), and a press with none left has no Undo all.
- After a press with a change, the Apps check (only reads) is queued, so the box catches up.

### Recommended setup

`POST /setup/recommended` (`RECOMMEND_POST`), System → Setup → **Recommended setup** → **Apply the ticked…**. The
page gathers its rows by only reading the saved reports (`recommendations`: the fleet, scorecard, search and media
server check reports, and the config); the request carries only row ids (`DECISION_ID_RX`, at most `RECOMMEND_MAX`),
matched to what the page offers now (a row gone since is left out and said). Each ticked row goes through a gate that
exists:

- arr settings: `apps_bulk_apply` (above) for every library the row names;
- indexer priorities: the `indexer-suggested` act with the scorecard's time (**Set the suggested priorities…**'s own
  gate);
- fix searches: `save_config` setting `sweep.lanes.<lane>` to the number shown, only while it is still 0 (a value the
  owner set is never written over). Turning one on is a writer turned on, as on Settings → Schedule: the confirm is
  red, with a tick box the service checks (`RECOMMEND_UNDERSTOOD`);
- date fix libraries: `save_config` adding the library to `<server>.sections` (a list; a per-library mapping in the
  config file is left to the file);
- folder mappings and notifications: links only, never a write.

Every `save_config` keeps the old file in `state/config-backups` and passes the model check first. A config file that is a
link stays one: the file behind it is written, or the save is refused when that isn't a regular file of the app's own user; every act is
journaled as above. One row's error doesn't stop the others. Undo: Apps → Changed from this page for arr settings and
priorities; Settings → General → Config backups for a Settings save.

**The decisions ledger** (`state/decisions.json`, `decisions_record`): for each recommendation id its state
(accepted, declined, custom: the owner's own value, kept; auto: applied by a standing approval, for later), the time,
and a fingerprint of what it depended on; every change is a line in its log (the last 500), written in one step (temp
file, then rename) under a lock. An unreadable ledger is never written over (the press is refused until it is moved
aside). Only the page writes it: an Apply (accepted for what went through, declined for what was unticked), an Apps
**Apply to N libraries…** (accepted), and **Check my setup again** (custom, and what was seen). A declined or custom
row is not offered again until its fingerprint changes. The ledger is Optimizearr's own state: it never reaches an app.
A row counts as declined only when it started ticked and was unticked, or its **Don't suggest this again** is ticked.

**Offer it again** (the folded Declined list, `decisions_reoffer`): the same path with exactly `op=offer` and one `id`
(`DECISION_ID_RX`), each once. The id must be declined in the ledger at that moment. It takes that one item out of the
ledger and adds a line "offered again" to its log, under the same lock and in one step. It writes this one state file and
nothing else, so it also works under Report only. An unreadable ledger is refused. Undo: decline the row again.

## Keep it fixed

Standing approvals (1.0.7): one switch per kind of fix, on **Settings → Rules → Keep it fixed**. Each is a
`writer_switch` save (`PAGE_SWITCHES`, card `keep_fixed`, `writer_switch_mutation`: that one key only), off by
default; **Turn on…** is the red danger confirm with its tick box (`understood`) the service checks; **Turn it
off…** is one plain save. Roll back… counts them (`writers_turned_on`). arrtool acts on a switch only when the config
says exactly `true` (`keep_fixed_on`), and the job writes only with `--apply`, which the service adds only while a
switch that changes an arr is on (`keep_fixed_apply_hold`) and the config reads (`CONFIG_HELD_WRITERS`). The job
`keep-fixed` (daily at 04:20, `arrtool.py keep-fixed`) is never in `RUN_NOW`, `WEBHOOK_JOBS` or Turn on and run now.
Without `--apply`, or for a switch that is off, it only reads: its report (`keep-fixed-report.json`) is the dry run
shown under each switch.

Every switch reuses the single fix's own gate, never a wider one, and:

- **Read only libraries are never changed** (`kf_libraries`: Radarr/Sonarr libraries in the config, not protect).
- **A cap per run** (`KEEP_FIXED_CAPS`); the rest wait for the next run.
- **Re-checked right before each write**, journaled first (attempt → ok / error), read back. An indexer the app tests and
  refuses to save is named in the report and tried again on the next run; the others go on, and a run where every
  priority was refused does not use up the week.
- **Never a value set by hand.** `state/keep-fixed.json` records what each switch set. An item whose value differs
  now (the owner, a Prowlarr sync, another tool) is left alone for good and reported ("changed by someone else: left
  alone"); a field the owner put back from Apps → Changed from this page is left alone too
  (`kf_undone_from_page`; for a priority `kf_priority_yours`, 1.2.10: also one you set with the single button, kept in the
  switch's own record too, as the journals are cleared by age). A file
  switch goes a library at a time and records each before the next. `KEEP_FIXED_REVERTS` (2) such in a row in one library stand the switch down there and
  raise a low alert (`keep fixed stood down`); turning the switch off and on again starts it fresh (the date fix's
  baseline too), and what it set stays recorded. When that file can't be read, the run stops and leaves it as it is;
  a journal that can't be read stops the switches that look in it (1.2.10).
- **The two file switches fix what is there already too** (`fake_4k_labels`, `audio_language`): turned on, they work
  through the files the single fix's dry run lists now, oldest found first (`found` in `state/keep-fixed.json`, then
  the arr's file id), at most their cap a run, across runs until done, then new ones as they arrive. The switch's
  dry run and its red confirm say how many files that is ("6 files now, then new ones as they arrive; at most 25 a
  run"). A `baseline` left in `state/keep-fixed.json` by an earlier 1.0.7 build is ignored and dropped.
- **One notice a run** that lists its changes (`keep fixed`, low, sent every run: `EVERY_RUN_ALERTS`).

| Switch | What it does | Gate it reuses | Cap a run | Undo |
|---|---|---|---|---|
| `keep_fixed.reject_blocklisted` | Torrent indexers with Reject Blocklisted Torrent Hashes While Grabbing off get it on. Prowlarr's sync sets its own indexers back: each is then left alone, and the switch says to turn it on in Prowlarr; one whose switch in Prowlarr the last Apps check read as off is left alone from the start | `indexer-reject-blocklisted`'s field shape (`Client._fix_write`, `PUT /api/v3/indexer/{id}`, that one `fields` entry), journaled as that fix with `via: keep-fixed` | 50 | Apps → Changed from this page |
| `keep_fixed.prefer_torrent` | Delay profiles preferring Usenet → torrent, only in a library with no Usenet download client at all and a torrent one on (read again before each write) | `delay-protocol`'s field shape (`PUT /api/v3/delayprofile/{id}`, `preferredProtocol`) | 20 | Apps → Changed from this page |
| `keep_fixed.date_fix_libraries` | A Plex/Jellyfin/Emby library a Radarr/Sonarr library newly feeds (`media_known_libraries`) is added to that server's `sections` list. Only a list the owner already saved; the ones not ticked when the switch was turned on stay the owner's | the service's own config save (`save_config`: model check, the old file in `state/config-backups/`), journaled in `journals/keep-fixed-*.jsonl` | 10 | untick it on the server card's library list (it then stays off), or Config backups → Roll back |
| `keep_fixed.indexer_priorities` | Weekly, each Prowlarr indexer's priority moves toward the scorecard's suggestion, at most 5 a week (`KEEP_FIXED_STEP`); one changed in Prowlarr since the scorecard, or since this switch set it, stays | `indexer-priority`'s field shape (`PUT /api/v1/indexer/{id}`, `priority`), journaled as that fix with `via: keep-fixed` | 20 | Apps → Changed from this page |
| `keep_fixed.fake_4k_labels` | Files labeled 2160p whose video is smaller than 4K (3000×1700) get their real size: the ones there now, oldest found first, then new imports | `fix-resolution-label --file … --apply --understood --max=25` (each file read again before its write; its library rule) | 25 | Activity log → Undo this run… (`res-label-*` journal) |
| `keep_fixed.audio_language` | Files with no track in a wanted language get the low score (the ones there now, oldest found first, then new ones), only when the title's original language (as the arr reports it) is a wanted one; a title first made in another language never | `relabel-replace --file LIB:FILE:LABEL:no-language … --apply --understood --max=50` | 50 | Activity log → Undo this run… (`replace-label-*` journal) |

The page links each single fix to its switch: **Keep it fixed** beside Apps' Turn it on… and Prefer torrent…,
Indexers' Set the suggested priorities…, and To fix's 4K HDR and Audio language bulk buttons.

## Writer switches

Every setting that turns a writer on, or a guard of the upgrade search off. Only the owner sets one: an agent never
does (AGENTS.md rule 8). Each is off until then, but `queue_clean.remove_from_client` and
`queue_clean.slow_blocklist`, which are on unless set to false (and do nothing until queue cleaning removes; the second
only with the `slow` category on, which is off by default). A test compares this list with the code's lists, both ways.

- **On a card in Settings, or in the config** (`WRITER_SWITCH_KEYS`, service_parts/14_settings.py; Roll back…'s words
  for each are `ROLLBACK_SWITCH_WORDS`):
  - torrent clients: `qbit_writes.enabled`, `transmission.writes`, `deluge.writes`, `rtorrent.writes`; every further
    qBittorrent has its own `writes` (`QBIT_SERVER_SWITCH`);
  - torrent jobs: `qbit_writes.mover_pause.enabled`, `qbit_writes.space_pause.enabled`,
    `qbit_writes.category_moves.enabled`, `qbit_writes.remove_files_to_quarantine`;
  - queue cleaning: `queue_clean.change_category`, `queue_clean.remove_from_client`, `queue_clean.slow_blocklist`,
    `queue_clean.remove_imported_fakes`, `queue_clean.remove_left_behind`;
  - Leaving Soon: `leaving_soon.enabled`, `leaving_soon.delete.enabled`,
    `leaving_soon.delete.allow_protected`, `leaving_soon.delete.add_import_exclusion`,
    `leaving_soon.plex_promote.home`, `leaving_soon.plex_promote.shared_home`,
    `leaving_soon.plex_promote.recommended`;
  - files: `quarantine.enabled`, `quarantine.cleanup_enabled`, `integrity_scan.replace_corrupt`,
    `sub_audit.low_score_real_groups`;
  - after an upgrade: `cross_seed.trigger_after_upgrade`;
  - Keep it fixed: `keep_fixed.reject_blocklisted`, `keep_fixed.prefer_torrent`, `keep_fixed.date_fix_libraries`,
    `keep_fixed.indexer_priorities`, `keep_fixed.fake_4k_labels`, `keep_fixed.audio_language`;
  - three names the config check refuses today, kept in the list so none can come back as a plain setting: `apply` and
    `allow_protected` in `queue_clean`, and `allow_protected` in `leaving_soon` itself.
- **A job turned on** (`SCHEDULE_WRITERS`, service_parts/17_media_servers.py): `service.jobs.sweep.enabled`,
  `service.jobs.repair-imports.enabled`, `service.jobs.plex-addedat.enabled`, `service.jobs.leaving-soon.enabled`,
  `service.jobs.media-addedat.enabled`, `service.jobs.detect-deletions.enabled`, `service.jobs.mover-pause.enabled`,
  `service.jobs.space-pause.enabled`, `service.jobs.indexer-retest.enabled`.
- **A job allowed to write** (`APPLY_JOBS`, service_parts/01_helpers.py): `service.jobs.queue-clean.apply`,
  `service.jobs.qbit-tag.apply`, `service.jobs.qbit-signals.apply`, `service.jobs.qbit-category.apply`,
  `service.jobs.indexer-retest.apply`.
- **The upgrade search's fix lanes and own_score**, from 0 to above 0 (`SWEEP_SET_LANES`,
  service_parts/10_queue_storage.py): `sweep.lanes.language`, `sweep.lanes.hdr`, `sweep.lanes.badfile`,
  `sweep.lanes.own_score`; and a new or raised number in `sweep.own_score_under`.
- **The upgrade search's guards**, from on to false (`SWEEP_GUARD_KEYS`, arrtool_parts/sweep.py):
  `sweep.respect_blocked`, `sweep.respect_handpicked`, `sweep.respect_score_drift`,
  `sweep.respect_compact_collections`.
- **In no list, each with its own check**: `sweep.repair_quality`, `sweep.skip_file_only` (it only makes the search
  skip titles), `sweep.hold_hdr` and `sweep.hold_lossless` (they only hold files back), `report_only` from on to off, and the page's security settings `service.fetch_metadata_gate` and
  `service.confirm_dialog`, and `home_look` in the secrets file (Password for me, home can look; Page security).

## Danger confirms

A red banner, `button.danger`, and a required tick box that the service and arrtool both check (without
`understood=1` nothing runs). Every one that deletes files shows the bin sign, others the warning sign
(`act_deletes_files`: from the action and its dry run, never from the button's words):

- `indexer-delete`: `DELETE /api/v1/indexer/{id}` only for an indexer Prowlarr's IndexerNoDefinitionCheck lists,
  and whose definition is absent from `/indexer/schema` (both read again inside the gate), enabled or not: Prowlarr
  answers 404 to reading or saving such an indexer, so it can't be disabled first; journaled with name,
  implementation and id only; no undo.
- **Restore…** and the Naming fix's batch rename (below).
- qBittorrent **Remove with files**, **Quarantine** (amber since 1.3.0, the owner's yes of 2026-12-29: Undo moves the
  files back; the tick box and both checks are the same), **Empty expired…**, **Leaving Soon Delete ticked…** and **Clear in
  Seerr…** (below).
- Queue's **Remove…** and **Remove and blocklist…** of a torrent (its files leave the client; 1.1.2, above): the
  service and arrtool both check the tick box.
- Leaving Soon's **Turn delete on…** (`leaving_soon.delete.enabled` off to on; 1.1.2, the owner's decision 8 of
  2026-12-21; below).
- **Remove this fake…** (`remove-fake`, above).
- Settings → Integrations / Rules turning qBittorrent's buttons, removing torrents from the client, Empty expired…,
  Replace corrupt file…, removing imported fakes or a Keep it fixed switch on (`writer_switch`, above).
- Settings → Libraries adding a Read only library to a protect-mode exception (`ro_exceptions`, above).
- To fix's **Monitor the ticked…** (1.1.1, above): at most 25 titles or seasons a press; it turns searching on.
- Settings → Schedule turning on a job that writes on its own (`SCHEDULE_WRITERS`, or an `APPLY_JOBS` job whose
  `apply` is true), Queue's **Remove the N flagged
  downloads…**, **Undo this run…** (To fix's **Relabel…**, amber since 1.3.0 by the same yes, 4K HDR's **Set to
  1080p…** and **Let the upgrade search replace…** are amber with the same kind of tick box: the label can be put back;
  each described in its own section). Red, no tick box: a webhook's **Remove…** (making a new one puts it right, but its
  address must then be changed in the app too). Amber, no tick box (1.0.6: the change can be put right again):
  Changes to apply's **Discard staged changes…**, Keys' **Remove…**, a webhook's **Rotate…**, the viewer token's
  **Rotate…** and Login's **Log out everywhere…**.

## Restore and rename from the page

Each is an arrtool command with a fixed argument list, queued as the `page-write` job: one at a time, never while
the upgrade search runs or holds its lock file (rename-plan excepted: it only reads), never while a plan or Apply runs,
and the sweep pauses while it waits or runs. A page login is required. Never in `RUN_NOW`, a schedule, Turn on, or a
webhook. Each step is checked when the button is pressed and again when it runs; the result (exit code, summary, last
40 lines, redacted) is on the page and in `logs/page-write.log`. A failure raises a low alert.

- **Undo an apply → Restore…** (`POST /backups/restore`, one backup, one library): the backup name must match
  `BACKUP_DIR_RX` and be one the page lists; the library must be in that backup, in the config, not `mode: protect`,
  and the same app as the backup's snapshot. The confirm page shows `restore <dir> --only <library>` (the dry run,
  only reads) with a red banner and a required tick box; the service checks `understood=1` and arrtool checks
  `--understood`. The run is `restore <dir> --only <library> --apply --understood`: a pre-restore backup first,
  journal `<pre-restore>/journal.jsonl`, the sweep locked until a verify passes. The dry run lists every value that goes back, now → backup (formats,
  scores, profile settings, sizes, naming, media management, delay and release profiles), as does the confirm; it only
  reads. After its last write the restore reads the library again and compares (restore, below), with each format's
  switch for file names and its condition names (1.2.8). A backup from 1.2.8 on also holds each title's TMDB or TVDB id
  (`title_ids`). A title whose number now belongs to another one, as in a rebuilt app, keeps its profile; then, or when none of the backup's numbers is in the app (rebuilt, still empty), the
  Recycle Bin folder and the delay and release profiles with a tag stay too, each named as `not restored`. An older
  backup can't be checked for this, and the dry run and the confirm say so. From the command line one
  restore can hold several libraries: they go one at a time and, as an Apply, it ends at the first that isn't right (a
  refused write, a difference, titles that didn't return, or no answer to the read-back). Nothing is sent to those after
  it. `WHERE IT STOPPED:` names those done, that one and those not touched, then how to go on: the same restore again, or
  the backup it took first. The dry run still shows every library. The report also counts
  the titles that go back to their old profile (only reads: `/qualityprofile` and the title list), which the confirm
  and its tick sentence repeat; the gate, the tick and what the restore sends are unchanged. For a pre-apply backup
  its confirm (and the Status card after the restore) says the config still asks for that Apply's changes
  (rank-moves.json, instances.json) and points to Settings → General → Config backups, where both copies the Apply
  kept roll back; for any other backup it says the config doesn't change and to roll it back too if it asks for
  something the backup lacks. Undo: the page links **Restore…** for the pre-restore backup that run
  took. The confirm also counts and names the titles the restore monitors again, says that the app looks for them again
  and may download, and repeats the count in its tick sentence (next).
- **Restore monitors again what an Apply unmonitored** (1.2.6; approved by the owner on 2026-12-27): a write of its own,
  only inside a restore (the page's Restore… or `restore --apply --understood`), never on a schedule.
  - **The list.** Before an Apply unmonitors anything (Leaving Soon), it saves each title's library, id, tmdb or tvdb id,
    title and seasons as "planned" in `unmonitored.jsonl` in its pre-apply folder (it stops there if it can't), then
    "done" for each the app took. For a series with seasons on that list it first reads the episodes (one `GET
    /episode?seriesId=` each) and saves which were off already. The file isn't a `.json`: restore reads every `*.json` there as a library's backup.
  - **Which titles.** Those "done" in the list of the Apply that took this backup and of each later one, only while the
    app has the same tmdb or tvdb id under that number and still has the title (or season) off. One only "planned" (the
    Apply was cut off) is named and left alone, and so is one that is gone or replaced. An Apply made before 1.2.6 has no
    list: the restore says how many titles stay unmonitored, as before.
  - **A title without a file now stays off** (1.3.1; approved by the owner on 2026-12-30): its file was deleted since, and
    monitored the app would download it again. For a movie, a season and a whole series, each by the app's own answer at
    that moment (`restore_no_file`): only a plain "no file" or a count of 0 counts. An answer without the field, or one
    that contradicts itself, is monitored again as before; a library that can't be read turns nothing on. The confirm and
    the result name them. A whole series that still has some files is monitored again, also when one of its seasons has
    none. The cost: a file lost by accident isn't fetched again until **Monitor…** is pressed on the title.
  - **A season with an episode that was off before the Apply stays off.** Sonarr turns on every episode of a season with
    it, and that one could then be downloaded. The confirm and the result name the season and the episodes: turn the
    season on in Sonarr, then those off again. The same when the list doesn't say which were off.
  - **When.** The library's last write, and only after it read back as in the backup. A restore that stops never turns
    monitoring on. A request that fails ends it: nothing more is sent, and the library counts as not right.
  - **Exact shapes** (`Client._monitor_again_write`): `PUT /movie/editor {movieIds, monitored: true}` or `PUT
    /series/editor {seriesIds, monitored: true}`, at most 200 ids, and `PUT /series/<id>` with Sonarr's own record as it
    is now and only listed seasons going from off to on. `restore_monitor` alone binds the ids (`monitor_again`), each is
    sent once, and while they are bound every other write is refused. Never on a Read only library, never for a page
    command. Report only refuses the whole restore. `MANAGED_WRITES`
    is unchanged: its editor row never takes `monitored: true`.
  - **After it.** The titles are read back (one still off is named, exit 1), and each one that is on gets a "back" row in
    the list, so another restore of that backup leaves it alone. One that was on already when a restore looked gets that
    row too. What the list can't know: a title you turned on and off again by hand with no restore in between. The
    restore turns it on; the confirm names it first. Journal: the pre-restore backup's, as every restore write.
  - Undo: **Unmonitor…** on the title. Restoring the pre-restore backup leaves them monitored.
- **Undo this Apply… → pick the library** (1.1.2, live review core-19, the owner's approval of 2026-12-21): an Apply
  (or Restore) that changed two libraries or more has one **Undo this Apply…** (on Undo, the Apply's card on Changes
  and its result), a link to `GET /undo/apply?backup=<name>` (`UNDO_APPLY_PICK_PATH`, `render_undo_apply_pick`). That
  page only reads: the backup must match `BACKUP_DIR_RX` and be a pre-apply or pre-restore backup the page lists with
  its run detail (else a 404 that says so, no form); it lists the libraries that run changed, one radio button each,
  none pre-picked, a protected library named as Read only with no radio. Its one form is Restore…'s own: `POST
  /backups/restore` with exactly `backup` (hidden) and `instance` (the radio), never `confirmed` or `understood`. So
  the press opens that library's dry run on Restore's red confirm, with its tick box, its one library a run, its
  pre-restore backup, journal and refusals, all unchanged; a second library is a second pick and a second confirm. It
  adds no POST route, no gate and no new shape; not in `JS_POSTS`, never a schedule, Run now or webhook. An Apply of
  one library keeps its one Restore… button.
- **Mis-scored files → Naming fix** (`POST /naming/act`):
  - `rename-plan` (only reads; no confirm). It also runs by itself after each batch that ended well (1.3.0), so step 4 says
    how many titles are left.
  - **Add another library** (1.3.0; `do=join`, needs a login, no arr write): a tick per Radarr or Sonarr library that isn't
    marked `"primary"`. It saves `"rename": true` for a ticked one and takes it out again. A joined library still needs its own
    format, pilot and tick. A Read only library is never listed: its Renames box is on Settings → Libraries, behind a red
    confirm, and a library made Read only loses the tick given here.
  - **Set the format…**: a confirm page with each library's naming change (example names, the tokens folded; folder
    formats apart, "new titles only"), then `rename-apply --set-format --apply`. The PUT is journaled first with the
    old values of the fields it changes; arrtool then keeps the old formats and the naming hash in
    `state/rename-format.json` (a local file, no arr write) so the page keeps step 2 done. Undo: set the old format
    back in the arr; the confirm page and step 2 show it. No backup is taken for this step.
  - **Rename this one…**: a title from the rename plan's own list, picked by its index (never a name from the
    request); a confirm, then `rename-apply --pilot=<title> --only <library> --apply`, with `--pilot-id=<id>` (1.2.6) when two titles
    there have that name; it only picks which of them. No undo by button.
  - A file labeled `LEGACYREPLACE` keeps its name in every rename of rename-apply (pilot, batches, every title): the
    naming format carries `{Release Group}`, so a rename would write the label into the file name. `rename-plan`
    lists such files in `rename-plan.json` (`tool_labels`) with that reason; they are never in its mis-scored list.
  - **I checked the pilot**: a required tick box; it records the pilot's naming hash in
    `state/rename-pilot-checked.json`. No arr write.
  - **Rename the next batch…**: 10, 25 or 50 titles (the cap per confirm); a danger confirm with a tick box; only the
    libraries whose pilot was ticked under the current naming hash (`--only`), and arrtool checks its own pilot
    record again. `rename-apply --affected --limit N --only <libraries> --apply --understood`: arrtool refuses a
    batch (`--limit` with `--affected --apply`) without `--understood` or with a size other than 10, 25 or 50, before
    any read. No undo by button.

## Leaving Soon

- **Preview now** and **Preview again** (`POST /leaving-soon/preview`, 1.3.0) write to no app. While Leaving Soon is off, the button runs
  exactly `leaving-soon`, never with `--apply`, and shows who would enter and why. It takes no field, needs the login, comes from the
  page itself only, isn't in `JS_POSTS` or `RUN_NOW`, runs one at a time, and is refused once Leaving Soon is on.
- **Collection** (`leaving-soon --apply`): adds titles to, and takes titles it added out of, one regular collection
  (`leaving_soon.collection`, default "Leaving Soon"), and nothing else. Plex: `PlexClient.write` and
  `ls_plex_write` both allow only `_LS_WRITES` (create, add, take out), and `ls_plex_write_refusal` checks the
  parameters exactly: a new collection is `{uri (one item), type, title, smart=0, sectionId}`; an add is `{uri}` for one
  item and a removal has no parameters, both only on a collection `ls_find_collection` found by the configured name
  (never a smart one). Jellyfin/Emby: `POST /Collections?Name=&Ids=` (and `IsLocked=false`),
  `POST`/`DELETE /Collections/<id>/Items?Ids=<one>`. Each journaled, a redirected write refused. It never deletes a
  media-server item or the collection, never touches an item the owner put in (status "owner": never taken out,
  never unmonitored), holds out a title the owner took out, takes a title two of
  its libraries share out only when neither has it in (1.3.0, `ls_wanted_elsewhere`), and skips a provider id two items share ("ambiguous").
  Show the owner the dry run first; the job (`service.jobs.leaving-soon.enabled`) and `leaving_soon.enabled` are
  the owner's to turn on. Jellyfin/Emby collections apply to libraries whose server is `jellyfin` or `emby` (a
  library's `"server"`, which the page always writes; a hand-written library without one uses the default: Plex when
  the config has it, else the only Jellyfin or Emby). The rules that
  read labels, playlists, other collections and each user's plays read Jellyfin's/Emby's tags, every user's
  playlists, the server's BoxSets and each user's played state, with GETs only. Undo is
  `leaving-soon --undo JOURNAL --apply`.
- **Promote** (`leaving_soon.plex_promote`, off by default: every flag false): pins the Leaving Soon collection to
  Home, Friends' Home and/or Recommended. The one call is `POST /hubs/sections/<id>/manage` (in `_LS_WRITES` as
  `_LS_PROMOTE_PATH`); `ls_plex_write_refusal` allows exactly `{metadataItemId, promotedToRecommended,
  promotedToOwnHome, promotedToSharedHome}`, the id only of a collection `ls_find_collection` found by the configured
  name (never smart), the flags only 0 or 1. Sent by `leaving-soon --apply` only when the wanted flags differ from the
  last sent (`leaving-soon-promote.json`); journaled (`ls_op: "promote"`, before/after flags). After a pin with no clear
  answer the next run reads where Plex has it pinned (`GET` of the same path), and sends it again only when Plex says it
  isn't there; when Plex can't say, it is not sent again until `plex_promote` changes. Plex only: Jellyfin and
  Emby get no promote call (the run says so). Undo: `leaving-soon
  --undo JOURNAL --apply` sends the same call with every flag 0 and holds it until `plex_promote` changes. Plex only.
  The endpoint is unverified against a live server and may need Plex Pass; the docs say so.
- **Unmonitor** after the grace period goes only through plan → apply (**UNMONITOR** rows). Never unmonitor by any
  other path, never add an unmonitor to a plan file by hand (apply drops it), and never shorten `grace_days` or lift
  an exclusion (Keep, recent plays or requests, `keep_requested_by`, protected libraries) for the owner.
  Plan and apply read the collection again (1.3.1, `ls_rows_in_collection`): a title taken out by hand isn't offered, and none is when
  it can't be read. A `per_season` row keeps its seasons; apply refuses a row whose seasons the current offer no longer has, so an
  unmonitor never widens to the whole series.
- **Delete ticked…** (`POST /leaving-soon/delete`, `op=delete`; the same route also takes `op=seerr` for **Clear in
  Seerr…**): only from "Past the grace period", after a danger confirm with "I understand the
  files are deleted" (and "no recycle bin: this can't be undone" when an arr has no Recycle Bin), at most
  `leaving_soon.delete.max_per_batch` (10; the code caps it at 50). The confirm sends only the titles it lists for deletion, and for a `per_season` library
  only the seasons it lists (`seasons`, checked again by `ls-delete --shown`): without them such a title is refused. Of a
  whole title it sends the size, and of each season its size (1.3.0): another size at the press, or right before the delete, refuses the
  title (1.2.11). Off until the owner sets
  `leaving_soon.delete.enabled`. Never scheduled, never in Run now or a webhook; an agent runs `ls-delete` only with
  `--preview`.
  - **Turn delete on…** (`section=ls_delete`, `ls_delete_mutation`: only that one value, through the usual config
    save with its backup and model check) is a red danger confirm (1.1.2): a red banner and the required tick box
    `LS_DELETE_UNDERSTOOD`, which the service checks (without `understood=1` nothing is saved), and the confirm
    page's single-use token, as every danger save. arrtool reads the switch on each `ls-delete` and still needs its
    own `--understood` for every delete. **Turn delete off…** is one plain save. Undo: Turn delete off.
  - arrtool re-checks each title at the confirm page and again right before its delete: the state file and overlay
    read again; still a candidate, past grace, not played since it entered (its last play read again from the media
    server and Tautulli), not requested in Seerr since it entered (1.3.0, `ls_saved_since`: with a `seerr` block, whatever
    the rules look at; a request without a date counts, and a Seerr that can't be read stops the sync and the delete. Since 1.3.1
    Seerr is read again for each title, and one that can't be read then refuses the title), its grace period not passed whole between
    two runs (1.3.1, `ls_jumped`: the next sync gives it new days, once), still in the collection, not Keep or keep-tagged, not held,
    not owner-added, not monitored again after Leaving Soon unmonitored it (until the next sync, which gives it a new grace period;
    after that it can be deleted though it is monitored, 1.2.11. Press Keep to hold it for good), and never on a protected library
    (one can't be in Leaving Soon, so `allow_protected` has no effect). The plays that last read finds are judged
    too (1.1.4): one from before it entered can also end a match.
    An item or season the media server doesn't list any more is unknown, not unplayed: it is refused (1.1.6). That last
    read counts a play that is running now (the media server's sessions) and one stopped halfway, by any user, and never
    comes from the 6-hour cache (1.1.6). A session list or history that can't be read refuses the title.
  - The collection is read again too (1.2.7, `ls_not_in_collection`), for the confirm page and as the last read before each
    title's first write: one that is no longer in it was taken out by hand, and is kept. A collection that is gone, smart,
    double or not read in full refuses every title that depends on it; the list the last sync saved never stands in for it.
    Only a title Leaving Soon unmonitored and took out itself needs no collection.
  - Every other media server in the config is asked too (1.2.8, `ls_other_plays`, and `ls_last_played_now` right before the
    delete): a play there only ever keeps a title. One that can't be read refuses the whole delete. Only a server with
    `watch_history: false` is left out, and the page and the confirm say so (`ls_uncounted_plays`). That makes
    `plex.watch_history`, `jellyfin.watch_history` and `emby.watch_history` a guard: only the owner turns one off, the default is
    on, and nothing but false counts as off. A Plex that is left out is still asked for its sessions right before each delete
    (`ls_playing_on_plex`): a title playing there is refused, and no answer, or an error, refuses nothing. A server that lists no library,
    or one movie or TV library of it that lists no title (1.3.0), stops the delete too.
  - The other libraries of the same kind on the library's own server are asked in the same way (1.3.2,
    `ls_same_server_plays`), also right before the delete. One that can't be read refuses the whole delete. One that
    lists no title stops nothing and is named on the confirm page. `watch_history: false` leaves them out.
  - It refuses a whole-title delete whose folder is in a Usenet or `sab`/`nzbget` `path_map` folder, is or holds a root folder,
    or is outside the arr's root folders.
  - It refuses a title (whole or per season) when any other configured library has files in the same folder, inside it or
    around it, also when it is mounted here twice (through another file system: a folder of the same name with a
    file of the same name, or whose listed file isn't there. The size counts only where that folder isn't mapped here), when the same title's
    folder there is gone, or lacks a listed file, and this one can be it under a new name (1.2.8), or can't be read (1.1.4, `folder_delete_refusal`): the arr deletes the whole folder and checks only its
    own titles.
  - It refuses a title when another library lists any file of the same title that isn't at its place, that nobody can look for, or that is only a
    link into this folder (1.3.2, `_same_title_lost`), wherever the two folders lie. A title without an id there counts as the same. No way past it here.
  - Per season, the seasons are unmonitored before their files are deleted.
  - One title's error is reported and the batch goes on; never widen that to skip a refusal.
  - No clear answer to a delete (1.1.6): the record is read once (GET), between two reads of `/system/status`. Only a 404
    while the arr itself answers both counts as deleted (a proxy may say 404 for an arr that restarts); else the result
    says it may or may not have been deleted. It is never sent again by itself.
  - `Client._ls_delete_write` allows only `DELETE /movie/<id>?deleteFiles=true&addImportExclusion=<bool>`,
    `DELETE /series/<id>?deleteFiles=true&addImportListExclusion=<bool>` and `DELETE /episodefile/<id>`, each path
    once and only the ones that run named. Never reuse the gate for anything else.
  - Journal rows: title, ids, path, size, recycle bin. No undo: the result points at the arr's Recycle Bin.
- **Per-requester notice** (opt in: a notify target with `"requester"`, a Seerr user name). The leaving-soon job's
  `--apply` prints, for each requester named on a target, the titles they requested that entered the collection or
  reached a warning (`LEAVING SOON FOR <hash>`: counts and titles only, the name hashed; the logs, exports and
  the support bundle show "one requester" for the hash, `no_names`); the service pushes it only
  to that requester's target(s) (`target_takes`), never to another target or the digest. A message, not an arr or
  Seerr write; Seerr is only read.
- **Seerr request clear**: "also clear its request in Seerr" on the delete's confirm page (starts
  unticked) and **Clear in Seerr…** for a title Leaving Soon unmonitored (its own required tick box; refused for a
  title taken per season). `seerr_write` allows only `DELETE /api/v1/request/<id>` and `DELETE /api/v1/media/<id>`
  (never `/file`), the key from `seerr.api_key_env` in a header, inside arrtool, journaled. Seerr answers 404 to
  a delete that failed for any reason, so after a 404 the request (or the title's media entry) is read once more: still
  there, or not readable, is said and the rest isn't sent (1.1.8). Seerr is otherwise only read. While another library
  still has the title with a file, or can't be read, only this library's kind of request (4K or not) goes and the media entry stays.
- A title that is in by a disk tier stays in the collection until free space is 2 points over that tier's line, or while it
  can't be read (1.3.0, `ls_tier_stays`), but is unmonitored or deleted only while today's rules match it (`tier_wait`).
- The library rules (`disk_tiers`, `keep_tags`, `skip_favorites`, `skip_requested_days`, `skip_requesters`,
  `per_season`, `skip_watchlisted`, `keep_until_requester_watched`, `require_all_users_watched`, `sonarr_status`,
  `keep_franchise_watched_days`, `min_size_gb`, `order_by`, `free_target_gb`, `free_target_percent`,
  `keep_latest_episodes`, `favorites_users` and the fixed properties `rating_below`, `rating_above`, `genres_in`,
  `genres_not_in`, `labels_in`, `labels_not_in`, `resolution_in`, `video_codec_in`, `skip_in_playlists`,
  `skip_in_collections`) only narrow, order or time what Leaving Soon picks; `tag_schedules` only adds candidates, as
  the two play rules do, and every exclusion still wins; each reads (Seerr, Tautulli, the arr) and fails closed. `efficient_first`
  only lengthens the time to the deadline (`grace_days` + `second_grace_days`) and marks titles to stage as Efficient
  on the page; the owner stages them, and the job never writes the overlay or the config. `leaving-soon --title` only
  reads.

## Media servers

- **Plex and Tautulli** are only read, except in the sections `plex.sections` lists:
  - `plex-addedat --apply` sets a locked "date added" on items an arr upgraded, and nothing else (external-id match
    only, never later than Plex's date, the field locked and read back). Show the dry run first; the job stays off
    until the owner turns it on. Undo: **Undo this run…** on Media servers → Plex (below), or `plex-addedat --undo JOURNAL --apply`.
  - `PlexClient.put`: `/library/sections/<n>/all` with exactly `{type, id, addedAt.value, addedAt.locked}` for one
    item (the date; `plex_put_refusal`), and `/library/metadata/<n>/refresh` with no parameters.
  - The Leaving Soon collection (above).
- **Jellyfin and Emby** are only read (`MediaServerClient`: GETs, a redirect refused) with exactly three
  writes that `MediaServerClient.write_refusal` lets through, in the libraries `<server>.sections` lists:
  - **Refresh one item** (`ms-refresh`, To fix, a title's page and the media page, one press since
    1.3.0, the owner's approval of 2026-12-29; To fix's bar takes 20, after its confirm page and tick box): `POST /Items/<id>/Refresh`
    with no body and exactly `MS_REFRESH_PARAMS` (Jellyfin: `metadataRefreshMode=Default&imageRefreshMode=Default&
    replaceAllMetadata=false&replaceAllImages=false`; Emby: the same names capitalized plus `Recursive=true`), only
    for the one id `ms_refresh_one` bound (`MediaServerClient.refresh_id`) after reading its ancestors and finding a
    library `<server>.sections` lists. Journaled (attempt → ok / error / unknown), rate-limited like every page
    command. Undo: none, it only rescans. (Checked once on Jellyfin 12.4 and Emby 4.10.)
  - **One item's DateCreated** (`media-addedat --apply`, and `ms-fix-date`): `POST /Items/<id>` with the item's own
    full DTO read just before, only `DateCreated` changed, never later than now, matched by provider ids only (never
    a title; an id two items share is skipped), journaled and read back: every other field must read back
    unchanged, or the run stops. Show the dry run first; `media-snapshot` and `media-addedat` stay off until the
    owner turns them on (`service.jobs.<name>.enabled`). Undo: **Undo this run…** (below), or
    `media-addedat --undo JOURNAL --apply`.
  - The Leaving Soon collection (above).
  - Watch history comes from the server's own per-user played state: cached as hashed keys and counts only (no
    titles, no user names) and never sent anywhere. `watch_history: false` turns it off for `watch-audit`.

### Undo a media-server run (the page's "Undo this run…")

The undo of the three media-server writers above, from the page instead of a shell. It adds no new write shape: each
item goes back through the same gate its run used (`plex_put_refusal`, `MediaServerClient.write_refusal`, the
Leaving Soon collection calls, and since 1.0.5 the arr's quality editor shape for a Set to 1080p… run), journaled as
an undo (`…-undo-…` journal).

Every undo reads its journal with one reader (`undo_journal`). A line that a crash or a full disk cut short is left out and
named, whether it is the last one or has rows after it (1.3.0), and the rest is undone. A write that was started and has no
outcome in the journal is named: it may have been applied. A line damaged in any other way stops the undo before anything
is sent. A line counts as cut only when it starts as a journal row does and ends before that row does (`cut_row`).

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Undo this run… | Media servers → Plex (newest run), Activity log (each `plex-addedat-*` journal) | `/undo/run` `journal=` | `plex-addedat --undo <journal> --page` (dry run), then `… --page --apply --understood` |
| Undo this run… | Media servers → Jellyfin / Emby (newest run), Activity log | `/undo/run` `journal=` | `media-addedat --server=<kind> --undo <journal> --page`, then `… --apply --understood` |
| Undo this run… | Leaving Soon (newest run), Activity log | `/undo/run` `journal=` | `leaving-soon --undo <journal> --page`, then `… --apply --understood` |
| Undo this run… | Activity log → Undo (each `res-label-*` journal; 1.0.5) | `/undo/run` `journal=` | `fix-resolution-label --undo <journal> --page`, then `… --apply --understood` (at most 200 files a run) |
| Undo this run… | Activity log → Undo (each `replace-label-*` journal; 1.0.6) | `/undo/run` `journal=` | `relabel-replace --undo <journal> --page`, then `… --apply --understood` (at most 200 files a run) |
| Undo this run… | Activity log → Undo (each `quality-*` journal; 1.0.7) | `/undo/run` `journal=` | `repair-quality --undo <journal> --page`, then `… --apply --understood` (at most 200 files a run) |
| Undo this run… | Activity log → Undo (each `replace-real-*` journal; 1.0.8) | `/undo/run` `journal=` | `relabel-real --undo <journal> --page`, then `… --apply --understood` (at most 200 files a run) |
| Undo this run… | Activity log → Undo (each `labels-*` and `sweep-repairs-*` journal; 1.3.0) | `/undo/run` `journal=` | `undo-labels <journal> --page`, then `… --apply --understood` (at most 200 files a run) |
| Undo this run… | Activity log → Undo (each `sweep-quality-*` journal; 1.3.0) | `/undo/run` `journal=` | `repair-quality --undo <journal> --page`, then `… --apply --understood` (at most 200 files a run) |

- Owner-pressed only: never a schedule, Run now, webhook or job; refused until a page password is set, while that
  job is running, cross-origin, and for a viewer.
- `journal` is a file name, never a path: it must match a run-journal pattern of the table above (an undo's own
  journal never does) and be in the service's own journals folder, which the service lists itself.
- The first press runs the undo's dry run (only reads) and shows every item it would put back (title, what, now →
  after) on a **danger confirm** (red banner) with the tick box *I read the list: undo these changes*. The service
  refuses without it, and arrtool refuses `--undo --page --apply` without `--understood` before it reads anything.
  The plain CLI `--undo JOURNAL --apply` is unchanged.
- Right before each change the item is read again; one that changed since (by hand, or the server) is left alone.
  The items put back are held (the jobs leave them until the title changes again). Not a Leaving Soon title put back in
  its collection: the next sync takes it out again while it still isn't a match. A quality label put back is not
  held: the arr's label goes back through the quality editor's shape (Set the quality label from To fix, below).
- Relabel… and the upgrade search's two repair jobs (1.3.0, M7-2, the owner's yes of 2026-12-29: old values only).
  `undo-labels --page` (`labels_page_undo`) takes only applied `PUT /moviefile/<id>` or `/episodefile/<id>` rows whose old
  value is `releaseGroup` and nothing else. The request is `write_label`'s: the file record read right before, with only
  that one field put back, and only while the file still has the group the run gave it. No rename and no search. A file
  replaced, changed or under another title's number since is left alone and counted, and so is one in a library that is
  Read only now. Journal: `labels-undo-….jsonl`. An answer that is not known stops the run and says what was done.
  The two `sweep-…` journals are written all day, so their undo is refused while the upgrade search runs, the
  page's own or one from the command line: stop it on Upgrade search first.
- Undo of the undo: none by button. The undo's journal is on the Activity log; run the job again to redo a title's
  date once it is upgraded again, or let the Leaving Soon rules pick a title again after a rules change.
- Other journals on the Activity log (scene names, queue removals, imports, the page's commands) keep their command
  folded under **Show the command**; an apply is rolled back with **Restore…** on Undo an apply.
- From 1.1.2 every one of these buttons is also on **All undos** (`/undo`, below: every undo in one list), the same
  form with `back=/activity`. An upgrade search run's row has no Undo this run… (its searches can't be taken back);
  while a download it started is still in the queue it has **Undo this search run…**, its own gate ("Undo this
  search run…", under Queue removal).
  - The key comes from `api_key_env` (`JELLYFIN_API_KEY` / `EMBY_API_KEY`) or a Settings key slot; Jellyfin's goes
    in `Authorization: MediaBrowser ... Token="..."`, Emby's in `X-Emby-Token`, both redacted.
  - **Now playing**: `now-playing` reads `GET /Sessions` through `MediaServerClient` (GET only) for the
    Status strip and the playback warnings on the Delete, Rename, Fix date and Leaving Soon delete confirms. Only
    titles and a count of people are kept: never user names, devices or addresses.
- **Audits that only read**: sub-audit's Bazarr findings (low subtitle scores, language-profile drift) read
  only `/api/movies`, `/api/episodes`, their history and `/api/system/languages/profiles`; Bazarr's
  `/api/system/settings` (it holds provider passwords) is never read. `hygiene-audit` reads `/tag/detail`,
  `/importlist` (cut to id, name, enabled and tags at once, so list credentials never reach a report) and the
  library; it never deletes a tag or a list. `lidarr-report` reads Lidarr's `/qualityprofile`, `/qualitydefinition`,
  `/metadataprofile`, `/artist` and the `/wanted/missing` and `/wanted/cutoff` totals. `load-report` reads each arr's
  `/config/indexer`, `/indexer`, the library and its grab history (and Prowlarr's indexer stats); `blocklist-report`
  reads `/blocklist` and `/indexer`; `removal-regret` reads queue cleaning's own journals and the arrs' import
  history. None of the three changes or unblocks anything; unblocking stays **Unblock…** on Queue or the arr. `arr-settings` reads `/downloadclient`, `/indexer`, `/importlist`,
  `/notification`, `/rootfolder`, `/remotepathmapping` and `/config/host` and keeps no secret: private or
  secret-named fields become `(set)` / `(empty)`, URLs keep scheme, host and port only, the host block is a fixed
  key list (tests check every secret in a fake arr stays out of the snapshot). It also reads the tool's own
  `journals/actions-*.jsonl` (ids, names, field, after) to mark the changes an Apps fix or Keep it fixed made; it
  writes nothing.

### Relabel files from To fix (the page's "Relabel…")

To fix → **Release group stored wrong** (`area=group`, from group-audit): files whose name ends in a group the tier
data knows while the arr stored another (or none, or a codec-prefixed one like `10bit-GROUP`). Formats score the
stored group, so these score as the wrong group.

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Relabel… | To fix, each "Release group stored wrong" row of a library that isn't protected | `/relabel/run` `row=` | `relabel-files --library=L --stored=S --found=F --page --max=200` (dry run), then `… --apply --understood` |

- Owner-pressed only: never a schedule, Run now, webhook or job; refused until a page password is set, cross-origin,
  and for a viewer.
- `row` is the To fix row's id. The service maps it to (library, stored, found) from the group-audit report it read
  itself, only for a Radarr/Sonarr library in the config that isn't protected; library, stored and found never come
  from the request. Stored and found must match `RELABEL_STORED_RX` / `RELABEL_GROUP_RX` (ending in `\Z`); arrtool
  checks them again, and that found is a group in the tier data.
- The first press runs the dry run (only reads) and shows each file (title, file, stored → new group), counted, on an
  **amber confirm** (red before 1.3.0) with the tick box *I read the list: change the stored release group of these files*. The
  service refuses without it, and arrtool refuses `relabel-files --apply` without `--understood` before it reads
  anything.
- At most 200 files a confirm (`RELABEL_MAX`; arrtool caps `--max` at the same); the rest are counted, for another
  press.
- Since 1.2.8 the page lists every file the press changes and sends their ids (`files=`, `RELABEL_SHOWN_RX`; `--files=`,
  `RELABEL_FILES_RX`): a file that only matches later isn't touched. A press without the list is refused.
- The write is `write_label`'s: the file record read again right before, only `releaseGroup` changed, only while it
  is still the stored group the dry run saw (else left alone), journaled first (`journals/labels-….jsonl`: id,
  `releaseGroup` before and after). Protect mode is refused (rename-only libraries too: `relabel-groups` stays the
  one group write those take).
- Undo: **Undo this run…** on Activity log → Undo (1.3.0, "Undo a media-server run" above), or
  `undo-labels JOURNAL --apply`: each group still as this left it goes back.

### Give legacy files their real release group (`legacy-groups`, 1.3.0)

`legacy-groups` only reads: it finds the group of files with a legacy label (`LEGACY264`, `LEGACY264HQ`, `LEGACY264LO`,
`LEGACY265`) or no group stored, from Radarr and Sonarr's own records (docs/commands.md has the rule). `legacy-relabel` is the
write. The owner approved it on 2026-12-29, for exactly this:

- **What it sends**, per title, and nothing else: (1) `PUT /moviefile/<id>` or `/episodefile/<id>` for each file, the app's own
  record read right before with only `releaseGroup` changed, then (2) one `POST /command` `RenameFiles` with exactly those file
  ids. No search, no monitoring, no delete. A gate of its own in the client (`legacy_group`) refuses anything else while it is bound.
- **Who starts it:** the owner's press on To fix, or `legacy-relabel --apply --understood`. Never a schedule, Run now, a webhook
  or page script (`JS_POSTS`). Without `--apply` it is a dry run.
- **Which files:** only a sure group that a rank or list in the tier data knows. Never `LEGACYREPLACE`, never a Read only library.
- **Two lists.** Files whose score doesn't drop, and files whose new score is lower than now, also when it still reaches the
  profile's until score. The second list has its own press, a red confirm that says how many fall under the until score (those
  can be replaced afterwards) and their size, and nothing ticked.
  The new score is the app's own answer (`GET /parse` with the new name). No answer means unknown, and that file can't be ticked.
- **Caps:** at most 200 files and one library a press (`LEGACY_RELABEL_MAX`, in the service and in arrtool). The first press in a
  library takes one title. The next confirm asks the owner to have checked that title in the media server.
- **Checked before each title:** each file is read again (same id, size, name and label), nothing of the title is in the
  queue, the app runs no search and no rename, the upgrade search doesn't hold its lock, and no other rename waits for these files.
  The library must rename files, with a naming format that ends in the release group. If not, the title is skipped, with the reason.
- **Label and rename are one step.** Between the two, a file scores next to nothing. After the label, the app's own rename preview
  must show the old name with only the group changed. After the rename, the name, the label and the score are read again. If
  anything is off, that title gets its old label back (and its old name, when it was renamed), and the run stops. It says
  what it couldn't put back.
- **A run that was cut off** between the two is found in the journal by the next one, and finished or put back before anything
  new. The page shows it until then. In another library than the press's, it waits while that app is busy, doesn't answer or
  answers with an error, as long as nothing was sent for it on this press. A journal with a damaged line stops every run and
  undo of this kind: the refusal and To fix name its titles and say to move the file away.
- **A put-back that the naming format no longer allows** leaves the title with its new label and name, which belong together. The
  journal says `kept`, and the Undo of that run takes it once the format is back.
- **Subtitles:** the app renames the ones it knows. This tool can't see the others, and the confirm says so.
- **Journal:** `journals/legacy-group-….jsonl`, `kind: legacy-group`: the library, the file ids, the title, and the label and
  the name before and after. Never a record, never a history row (a grab's holds download links with keys).

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Give the real group… | To fix → **Legacy files with a known group**, and **Legacy files that score lower after a fix** | `/fix/legacy-group` `id=` | `legacy-relabel --page --library=LIB --list=safe\|lower --files=ID,…` (dry run), then `… --apply --understood`, with `--checked` after a library's first title |
| Give the ticked their real group… | each section's bar (its ticked rows, of one library) | `/fix/legacy-group` `id=` (several) | the same |
| Finish it… | the row a cut-off run leaves | `/fix/legacy-group` `id=` | `legacy-relabel --page --finish` (dry run), then `… --apply --understood` |

- **The page:** refused until a page password is set, cross-origin, and for a viewer. `id` is a To fix row id, mapped to the
  library, the list and the file from the report the service read itself (`Service.legacy_group_rows`). The confirm carries the
  files it lists (`file=`), and the press sends only those. Both tick boxes are checked by the service and by arrtool.
- **Time:** no new title starts after 15 minutes (`LEGACY_RELABEL_MINUTES`). What is left waits for the next press.
- **Undo:** **Undo this run…** on Activity log → Undo (`undo_spec`: only `legacy-group-YYYYmmdd-HHMMSS.jsonl`, never an undo's
  journal), or `legacy-relabel --undo JOURNAL`, then `--apply --understood`: the old group and the old name, title by title, under
  the same checks. A file that was replaced or changed since is left alone. At most 200 files a press, and no new title starts
  after 10 minutes. `undo-labels` refuses this journal: the label alone would leave the name behind.

### Fix a Remux label from To fix (the page's "Fix the label…")

To fix → **Encodes Radarr/Sonarr holds as Remux** (`area=mislabeled-remux`, from the audit's repair-quality rows): a
file the arr labels Remux-1080p / Remux-2160p that is an encode.

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Fix the label… | each row of a library the rule takes | `/fix/remux-label` `id=` | `repair-quality --page --max=200 --file=LIB:FILE:QUALITY …` (dry run), then `… --apply --understood` |
| Fix the ticked labels… | the section's bar (its ticked rows) | `/fix/remux-label` `id=` (several) | the same, one `--file` per ticked row it can fix |

- Owner-pressed only: never a schedule, Run now, webhook or job; refused until a page password is set, cross-origin,
  and for a viewer.
- `id` is a To fix row id; the service maps it to the library, the file id and the quality to set from the report it
  read itself (`Service.remuxlabel_rows`). `QUALITY` is one of `Bluray`, `WEBDL`, `WEBRip` at 1080p or 2160p
  (`REMUX_LABEL_FILE_RX`). A ticked row it can't fix is left out and counted.
- Since 1.2.8 the confirm also carries the files it lists (`file=`, checked by `files_shown`), and the press sends only those,
  and only while the report still offers them. A press without the list is refused.
- **Library rule:** repair-quality's own (`quality_repair_writable`, in the service and in arrtool): managed
  libraries, a rename-only one only when `quality_repair.rename_only_libraries` lists it, never a Read only one. A row
  it excludes says why and how to allow it instead of the button.
- **The write:** repair-quality's, its gate unchanged (`repair_quality_write`, `quality_editor_refusal`): the file
  editor PUT, one file a call, the arr's own quality object with the revision kept, then `RenameFiles` for those
  files only.
- **Confirm:** the dry run (only reads) lists each file (title, file, library, label now → after) and the files left
  as they are with why, on an amber confirm with the tick box *I read the list: set the quality label of these files
  and rename them*; the service refuses without it, and arrtool refuses `--page --apply` without `--understood`
  before it reads anything.
- **Cap:** at most 200 files a press (`REMUX_LABEL_MAX`) in the service and in arrtool.
- **Re-check:** each file is read again (`remux_mislabel` now) and left alone when it isn't held as that Remux any
  more or the quality to set differs; repair-quality's write reads it once more right before.
- **Journal:** `journals/quality-….jsonl`, as repair-quality's.
- **Undo:** **Undo this run…** on Activity log → Undo (`undo_spec`: only `quality-YYYYmmdd-HHMMSS.jsonl`, never an
  undo's journal): `repair-quality --undo JOURNAL --page` (dry run), then `--apply --understood` behind the danger
  confirm and its tick box; at most 200 files a run, each still at the quality the run set, then renamed. Journaled in
  `quality-undo-….jsonl`.

### Set the quality label from To fix (the page's "Set to 1080p…")

To fix → **4K HDR** (`area=hdr`, from hdr-audit): a file the arr labels 2160p whose measured video is smaller ("labeled
2160p but the video is 1920x800: not a 4K file"). The arr counts it as 4K, so the profile's cutoff and upgrades treat
it wrongly.

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Set to 1080p… (720p, 480p: the measured size) | To fix → 4K HDR, each such row of a library the rule takes; the title page's Diagnostics | `/fix/res-label` `id=` | `fix-resolution-label --page --max=200 --file=LIB:FILE:QUALITY:WxH …` (dry run), then `… --apply --understood` |
| Set the ticked to their real size… | the 4K HDR section's bar (its ticked rows) | `/fix/res-label` `id=` (several) | the same, one `--file` per file of the ticked rows it can set |
| Set all N to 1080p… (720p, 480p) | the 4K HDR section's bar, when two or more rows can be set to that size | `/fix/res-label` `all=1080` | the same, one `--file` per file of every row the report says can be set to that size (`Service.reslabel_all_ids`; the request carries only the size, one of `RESLABEL_ALL`); the confirm lists every file and carries their row ids |

- Owner-pressed only: never a schedule, Run now, webhook or job; refused until a page password is set, cross-origin,
  and for a viewer.
- `id` is a To fix row id. The service maps it to the library and each file's id, label (quality id) and measured
  frame from the hdr-audit report it read itself (`Service.reslabel_rows`); nothing else comes from the request. A
  ticked row it can't set is left out and counted. The press sends only the files the confirm listed (1.2.8, as
  Fix the label… above). A report from before 1.0.5 has no label per file: no button until
  the next check.
- **Library rule:** repair-quality's (`quality_repair_writable`, called by the service and by arrtool): managed
  libraries; a rename-only library only when `quality_repair.rename_only_libraries` lists it (its client's
  `allow_quality_repair`); never a Read only one or one not in the config. A row it excludes says why instead of the
  button.
- **The write:** repair-quality's file editor shape, its gate unchanged (`quality_editor_refusal` in `Client._req`):
  `PUT /moviefile/editor {movieFileIds: [one], quality}` or `PUT /episodefile/editor {episodeFileIds: [one],
  quality}`, one file a call, `quality` the arr's own quality object from `/qualitydefinition` (the same source and
  modifier at the measured resolution: 1800 wide or 1000 high and up 1080p, 1200 or 700 720p, else 480p) with the
  file's revision kept. Nothing else: no rename, no search, no delete. No exact match in the arr's list (or more than
  one), a 4K frame, no measured resolution or a label under 2160p: the file is left as it is, with the reason. Never
  upward. The version gate applies.
- **Confirm:** the first press runs the dry run (only reads) and shows each file (title, file, library, measured
  frame, label now → after) and the files left as they are with why, on an amber confirm (the change can be undone)
  with the tick box *I read the list: set the quality label of these files*. The service refuses without it, and
  arrtool refuses `fix-resolution-label --apply` without `--understood` before it reads anything.
- **Cap:** at most 200 files a press (`RESLABEL_MAX`): the service passes no more (the rest are counted, for another
  press) and arrtool refuses more `--file`s and stops at `--max`.
- **Re-check:** the dry run and the apply each read the file again and leave it alone when its id, label or frame
  differs from what the 4K HDR check saw; the apply reads it once more right before its write.
- **Journal:** `journals/res-label-….jsonl`, an attempt then ok / error / unknown row per file with the library, the
  file id, the title, the body (file id and new quality) and the old quality only, `kind: resolution-label`; never
  the record.
- **Undo:** **Undo this run…** on Activity log → Undo (Runs you can undo), the journal-undo gate of
  "Undo a media-server run" below with this journal kind added (`undo_spec`: only `res-label-YYYYmmdd-HHMMSS.jsonl`
  in the service's own journals folder, never an undo's journal or a path from the request). Its first press runs
  `fix-resolution-label --undo JOURNAL --page` (a dry run, only reads) and lists each file still at the label the run
  set, label now → after, on the danger confirm with *I read the list: undo these changes*; the service and arrtool
  (`--page --apply` refuses without `--understood`) both check the tick box. The apply reads each file again right
  before its write and leaves one whose label changed since; at most 200 files a run (`RESLABEL_MAX`, the rest are
  counted for another press), through the same shape, journaled in `res-label-undo-….jsonl`. On the command line:
  `fix-resolution-label --undo JOURNAL` (dry run), then `--apply`. The result page and the confirm name the button.
  `repair-quality --undo` and `undo-labels` leave these rows alone. After a success the row leaves the 4K HDR list at
  its next check (Check again).

## Download clients

- **Only read:** SABnzbd and NZBGet, and the reader classes of Transmission, Deluge and rTorrent
  (`TransmissionClient`, `DelugeClient`, `RTorrentClient`: an allowlist of read methods, checked before a byte is
  sent). "Resume SABnzbd" and "Resume NZBGet" go through `side_action`, not the client classes. Don't add write
  methods to a reader, don't call Deluge's `web.connect` for the owner, and never read a client's own config file
  for a password (NZBGet's `config` method included).
- **Transmission, Deluge and rTorrent writes**. Each client's buttons are off until its
  own switch: `transmission.writes`, `deluge.writes`, `rtorrent.writes` (Settings → Integrations → that client's card →
  **Turn Transmission buttons on…** etc., the `writer_switch` danger confirm below; a config without the key reads
  as off, so a config written before behaves exactly as before). All other `qbit_writes` keys (`max_per_confirm`,
  seed goals, `unregistered_*`, `signals`, `category_moves`, `mover_pause`, `space_pause`,
  `remove_files_to_quarantine`, ...) are the one policy for every torrent client; the jobs and buttons are the same
  ones, with the same confirm pages, caps, checks at send time, journal and Undo, and act on a torrent only when its
  own client's switch is on (`qbit_writes_conf(...)["kinds"]`). A torrent in two clients at once (`also_in`) is never
  written. Each client has its own writer class and its own exact shapes, checked in `write()` before the journal's
  attempt row (`TransmissionWriter` + `TR_WRITE_SHAPES` / `tr_write_refusal`, `DelugeWriter` + `DE_WRITE_SHAPES` /
  `de_write_refusal`, `RTorrentWriter` + `RT_WRITE_SHAPES` / `rt_write_refusal`). The operation is named in
  qBittorrent's words and turned into these calls only (`native()`); anything else raises before a byte is sent. The
  cap counts torrents per press, not calls (Deluge and rTorrent send one call a torrent), hard max 100.
  - **Transmission** (RPC, `ids` a list of 40-hex hashes): `torrent-remove` (`ids`, `delete-local-data` a bool),
    `torrent-stop` / `torrent-start` (`ids`; mover-pause and space-pause alone), `torrent-verify` (one id),
    `torrent-set` with one id and exactly one of: `labels` (Tag by tracker, Tag obsolete, signal tags and their Undo:
    the torrent's labels read again right before the send, only the one tag added or taken off, never its first
    label nor the one the arrs use as its category; a torrent with no label is refused, since a tag would become its
    category), `files-unwanted` / `files-wanted` (file indexes; Skip unwanted files changes only wanted files, which
    Undo makes wanted again), or `seedRatioMode` + `seedIdleMode` (0 global, 1 own, 2 unlimited) with
    `seedRatioLimit` / `seedIdleLimit` only for mode 1 (Seed without limit: 2 / 2; Undo the modes and limits before).
    No categories, so no category moves. Remove with files is `delete-local-data: true`.
  - **Deluge** (Web UI JSON-RPC): `core.remove_torrent` (one hash, `remove_data` a bool), `core.pause_torrent` /
    `core.resume_torrent` (a list with one hash, a call a torrent since 1.2.10; the pause jobs alone), `core.force_recheck` (one hash),
    `core.set_torrent_options` (one hash, exactly `{stop_at_ratio: false}`, `{stop_at_ratio: true, stop_ratio: n}`,
    or `{file_priorities: [...]}`, the whole list read again right before the send with only the chosen files
    changed, each 0-7; a skipped file of a finished torrent is never wanted again: Deluge 2.2 then marks it
    unfinished without queueing it, and any later removal fails half-way and breaks every read until the daemon
    restarts, so that Undo is refused and says so), `label.set_torrent` (one hash, a label that exists, read again
    right before; never created). Seed without limit is `stop_at_ratio: false` (Deluge has no per-torrent time limit; `remove_at_ratio`
    is never sent); Undo sets the old ratio back. A category move to a label refuses one whose label options move
    completed files or stop / remove at a ratio (`label_move_block`), and a move off a label with queue settings of its
    own while Deluge's general stop at a ratio is on or can't be read (`deluge_rule_comes_back`, 1.2.10), or,
    for an unfinished torrent, off one with a Move completed of its own while the general one is on or can't be read. No tags.
  - **rTorrent** (XML-RPC, upper-case hashes): `d.erase` (the torrent only: rTorrent can't delete files; right before
    each one the reader reads that torrent's `d.custom5` (ruTorrent's "delete data") and `method.get ""
    event.download.erased`, those two read shapes exactly, and refuses unless the flag is empty or 0 and every
    handler is `cat=`, `ui.unfocus_download=`, `d.delete_tied=` or ruTorrent's history plugin (`rt_erase_refusal`): an
    `execute=rm,...` recipe, ruTorrent's erasedata plugin or an unknown handler refuses, so a Remove can't delete a
    cross-seeded payload, and on the quarantine route the erase, checked the same way, can't delete the files before
    they are moved; the confirm page runs the same check, so a row it would refuse says why before the press), `d.stop`
    then `d.close` (ruTorrent's Stop) and `d.start` (the pause jobs alone), `d.check_hash`, `d.custom1.set` (an existing
    label only: a form some torrent stores now is written as is, else the label as most torrents with it store it,
    ruTorrent's URL-encoded or the arrs' plain; so Undo writes the old stored value back exactly; a label no torrent
    has any more: the write below), `f.priority.set` (`HASH:fN`, 0-2) followed by
    `d.update_priorities`. Remove with files: with quarantine on, the torrent is erased and its files moved into the
    quarantine (the same checks and Move back… as above); with quarantine off the button removes the torrent only and
    says so. No tags, no per-torrent seed limits, so no Tag by tracker, Tag obsolete, signal tags or Seed without
    limit.
  - **rTorrent, the Undo of a category move whose old label is gone** (1.2.6; approved by the owner on 2026-12-27): a
    write of its own, `RTorrentLabelUndo` with `rt_label_undo_refusal`; `RTorrentWriter`'s gate still takes an existing
    label only. rTorrent has a label only while some torrent has it, so a move can take the last one away. Exact shape:
    `d.custom1.set` with the hash and the old label (as it was stored) of one `qbit-category-move` row of this tool's
    own journal (`rt_label_undo_want`); the caller names only the torrent, never a label. One torrent a write, only from
    Undo on To fix (its usual confirm), never a schedule. Read again right before: the torrent must still have the label
    the move gave it. Everything else `label_move_block` checks still refuses, and so do rTorrent's switch being off and
    Report only. Journaled as `torrents/undoCategory` with the undone batch (`undo_of`). Undo: none of its own; category
    moves, while on, move it again.
  - A write that takes several calls (rTorrent's and Deluge's stop or start of many torrents, rTorrent's file priorities, Deluge's remove
    of several) and fails part way is journaled `ok` for what landed (the unanswered call counted in), with
    `partial` and the files and hashes cut to those, so Undo sees it; mover-pause and space-pause keep exactly the
    torrents that changed (`TorrentPartialError`).
  - Journaled like qBittorrent's (attempt → ok / error / unknown; no answer is unknown, and so is a remove Deluge
    answers with anything but true), `app` the client's kind, the
    operation and the calls sent (hashes, labels, file indexes, limits), the same `qbit_summary` plus `client`; never
    a password, cookie or session id. Mover-pause's and space-pause's state files record each held torrent's client
    and a fingerprint of its address (never the address), and their start goes back to that client only,
    while its switch is on (else the torrent stays held and the run
    says so). Remove Completed is read from the arrs' download clients of the torrent's own kind
    (`arrs_remove_completed(..., kinds=)`), and the seed goal by the rule the arrs use for that client
    (`arr_seed_limit_reached`, each from Radarr's source: qBittorrent's HasReachedSeedLimit; Transmission's
    HasReachedSeedLimit, where a session idle limit that is on counts once stopped and a torrent's own idle limit
    compares total seeding time; Deluge's stop_at_ratio and stop_ratio; rTorrent's is the arr's own cached indexer
    settings, so a finished rTorrent torrent always counts as "can't tell"), read from that client's own limits
    (`seed_prefs`); "can't tell" keeps it seeding. A client that can't be read when mover-pause or space-pause runs
    keeps its held torrents held (the run says so and alerts) while the others are started, and nothing is stopped
    that run. A torrent in two clients keeps every client's paths in the snapshot (`snap["copies"]`), so the
    cross-seed and quarantine checks see each copy's files as in use.
  - Both pause jobs (1.2.10): a held torrent that a later run sees running was started by someone else. It is marked
    (`by_hand`), and the job neither stops nor starts it for the rest of that pause. One that isn't found while its
    client's address changed since the stop (`held_moved`) stays held with a high alert, until it is found or a Start the
    torrents paused… button takes it off the list.
- **qBittorrent writes** (off until `qbit_writes.enabled`). `QbitWriter` POSTs exactly these shapes and
  refuses everything else (`QB_WRITE_SHAPES`, `qbit_write_refusal`): `torrents/delete` (`hashes`, `deleteFiles`),
  `torrents/filePrio` (one `hash`, file `id`s, `priority`), `torrents/addTags` and `torrents/removeTags` (`hashes`,
  `tags`), `torrents/recheck` (`hashes`), `torrents/setShareLimits` (one `hashes`, `ratioLimit`, `seedingTimeLimit`,
  `inactiveSeedingTimeLimit`, plus `shareLimitAction` on qB 5.2+ and `shareLimitsMode` on 5.3+, each one of
  qBittorrent's enum names; limits -2, -1 or a plain number), for `mover-pause` and `space-pause` alone
  `torrents/stop` / `torrents/start` (qB 5, WebAPI 2.11+) or `torrents/pause` / `torrents/resume` (4.x) (`hashes`
  only; a `QbitWriter` not built with `pause_ok` refuses them), and for `qbit-category` and its Undo alone
  `torrents/setCategory` (`hashes`, one existing `category`, never none; a `QbitWriter` not built with `category_ok`
  refuses it).
  - **Several qBittorrents** (`qbit` a list): each server is its own client id (`qbit`, `qbit2`, ...; rows carry
    `client_id`, `tid()`), read together (any one unread: the whole snapshot is unread). The server named `qbit`
    writes while `qbit_writes.enabled`; every other only while its own `"writes": true` (`qbit_writes_conf(...)
    ["kinds"]` holds server ids). Every write goes to the server the torrent is in (`TorrentWriters` by id); a
    button may name its server (the form's `client` field, `CLIENT_ARG_RX` and one of `torrent_ids()` with its
    switch on, checked in the service; `act --client=`, checked again in arrtool's `qbit_check`: a torrent in
    another server is refused). The cap counts every server's torrents together (one press, one cap). Journal
    rows, mover-pause and space-pause holds and the job runs record the server (`client`; a row without one is
    `qbit`); Undo writes only to the recorded server and is refused when that server is no longer in the config or
    the torrent is now in another. A hash in two servers is a cross-seed (`also_in`) and is never written; payloads
    are compared across every server's `path_map` (same path, one inside the other, a hardlink). Queue cleaning,
    queue review and the Queue page's Remove… keep a torrent in its client (only the queue record goes,
    `removeFromClient=false`) unless it is in the server the arr's download client points at, matched by host and
    port (`wrong_client_reason`, `qbit_server_of`); an arr client matching none, or one that can't be told, keeps
    it. Space pause with several servers stops nothing unless `qbit_writes.space_pause.path` is set.
  - Done seeding means the torrent's ratio or seeding-time goal is met (both, for a tracker in
    `qbit_writes.seed_goal_and`; every limit that is set, the inactive one too, when qBittorrent 5.3's torrent,
    category or app says all share limits must be met, and "not done" when that can't be read). A torrent qBittorrent gives no goal at all takes its indexer's seed settings from the
    arr (the grab's history names the indexer); with no such settings it is never done. Re-checked at send time.
  - 1.3.0 (the owner's yes of 2026-12-29), in `qbit_seed_done`: a Transmission torrent's own idle limit is its seeding time
    goal (the arrs write it there), never below the indexer's, only when that was read and isn't a ratio alone, and never the
    session's. rTorrent's time counts from
    `d.timestamp.finished` while the torrent seeds now (`_seeded_seconds`). A goal or a time that isn't known: not done.
  - Page buttons only, each behind a confirm page: removing torrents done seeding (**Remove N torrents…**, **Remove
    with files: N torrents…**) and unregistered ones (**Remove…**, **Remove with files…**), Skip unwanted files, Tag
    by tracker, Tag obsolete, Recheck, Seed without limit, and Undo (restores file priorities and share limits,
    removes the tags it added; a removed torrent can't come back; a torrent whose client didn't take the undo is named,
    the others go on, up to 3 such torrents, and Undo stays offered for the rest). Skip unwanted files changes only files at priority 1, 6 or 7, the values its Undo can
    write back exactly.
  - Since 1.3.0 **Recheck…** is also on Queue, on a torrent its client stopped with an error or with files missing. The same
    `qbit-recheck` act, confirm page and gate: one hash a press, and only where that client's buttons are on.
  - At most `qbit_writes.max_per_confirm` torrents a confirm (default 20, hard max 100).
  - The same Remove… and Remove with files… (`qbit-remove-done`, `qbit-remove-done-files`) also show on To fix
    **stored twice** rows (storage-audit's `not_linked`), for the done-seeding torrents (from torrent-audit's report)
    whose name is a folder or file of that row's torrent-copy paths. No new shape: the same `/act` gate, its confirm
    and arrtool's checks at send time. With `qbit_writes` off, or no matching torrent, the row links to
    `/fix?area=torrents` instead.
  - Journaled: hash, name, category, tracker host, size; never the cookie or password.
  - `deleteFiles=true` only when the payload is not cross-seeded, none of its files has another hardlink, and it sits
    inside a known torrent download folder (qBittorrent's save paths, `torrent_roots`), not in or above an arr root
    folder, is no file an arr lists, has no symlink on or in it, and is in no Usenet or `sab`/`nzbget` `path_map` folder.
    With a Deluge, its own file lists must prove it too (1.1.6): every file of the torrent sits under the path that was
    checked, and no file of any other Deluge torrent does (a Deluge name is only a label). A list that can't be read, or
    another torrent's file that isn't here and has the size of one of these, keeps the files. The same check
    stands before Remove… on Queue, queue cleaning and a category move.
    Anything unread or unmapped keeps the files. The code re-checks at send time and falls back to removing the
    torrent only. A torrent whose files the confirm said stay keeps them, whatever the check at the press says (1.2.8:
    `keep=`, `--keep-files=`, the first 12 characters of each hash). The list always starts with what the confirm said of the other files:
    `d` (deleted) or `q` (to the quarantine). A press without it, from a page of an older version, is refused, and so is a `q` when
    the quarantine was turned off since: nothing is sent. Tag obsolete refuses a payload in the library the same way. Remove with files is a danger confirm.
  - **Remove with files into the quarantine** (`qbit_writes.remove_files_to_quarantine`: unset means on whenever
    `quarantine.enabled` is on with `roots`; `false` keeps qBittorrent's own delete). For a torrent that passed every
    `deleteFiles` check above, it sends `torrents/delete` with `deleteFiles=false` (the torrent only), then moves each
    file the client lists for that torrent (`torrents/files`; never anything else in the folder, and a list that can't
    be read or doesn't match the folder keeps the files) with the Quarantine's own move (`quarantine_move`: link + unlink, same file system, never a copy or
    a delete) into `<root>/.optimizearr-quarantine/<YYYYMMDD>/...`. Before the send every file must pass
    `quarantine_row` against every other torrent and every arr file (`quarantine_references`, which fails closed;
    the torrents being removed don't count as using their own files); a file that can't go (a symlink, outside
    `quarantine.roots`, another file system, Usenet, unread) keeps all of that torrent's files, never a delete
    instead. Each file is checked again right before its move. Journaled twice: the `torrents/delete` (attempt → ok)
    and each move as a `quarantine` row under one `qr…` batch id. The confirm says so in its red banner; the tick box
    is the same. Undo: To fix → Storage ideas → Move back… (`quarantine-undo --target qr…`) moves the files back; the
    torrent can't come back (add it again in qBittorrent). Empty expired… leaves them (no kept copy on record): the owner deletes them by hand.
  - Removing an unregistered torrent waits `unregistered_wait_hours` from first seen and holds a tracker whose share of
    unregistered torrents passes `unregistered_outage_share`; both re-checked at send time.
  - **Seed without limit** (`qbit-unlimit-seed`): sets a torrent's ratio and
    seeding-time limits to -1 (none), and the inactive-seeding limit too (left on -2 under a short global inactive
    limit, the arr's `HasReachedInactiveSeedingTimeLimit` still trips), one torrent a `torrents/setShareLimits`, so
    a private tracker's minimum seeding is met. It only raises: -1 is never below any limit, -2 is never sent on the
    way there, and the share-limit action and the share mode are sent back exactly as qBittorrent reports
    them (qB 5.2 requires the action and 5.3 the mode, and resets a missing or unknown one to Default; an unknown
    value is refused). Refused for a torrent already without both limits, or on qBittorrent before 4.6. Journaled
    with the limits before. To fix lists private torrents a limit will stop before their goal is met. Undo puts the
    old ratio, seeding-time and inactive limits back (the one place -2 is sent), only while the torrent still has
    the -1 / -1 this set, every Radarr, Sonarr, Readarr and Lidarr found is known to have Remove Completed off (`arrs_remove_completed`;
    unknown refuses), and the old limits would not put it at its seed goal now (`qb_seed_limit_reached`; unknown
    refuses): an arr removes a stopped torrent at its goal with its files. Otherwise Undo leaves it and says why.
  - **Scheduled tracker tags** (`qbit-tag`): the one scheduled `torrents/addTags`. It
    runs Tag by tracker's own check (`qbit_check("qbit-tag-tracker")`: the tracker's host only, never a URL or
    passkey, only a torrent missing its tag), newest first, at most `qbit_writes.max_per_confirm` a run, and
    journals each as `qbit-tag-tracker` under one batch, so To fix offers Undo for every run. It never removes a tag:
    Tag obsolete stays a page button. Off (`service.jobs.qbit-tag.enabled`), report-only until
    `service.jobs.qbit-tag.apply` and its client's switch are both true, held while the config can't be read; never
    in `RUN_NOW`, `CATCH_UP_JOBS`, `WEBHOOK_JOBS` or Turn on and run now.
  - **Signal tags** (`qbit-signals`): the same `torrents/addTags` shape as Tag by tracker,
    journaled as `qbit-tag-signal` under one batch (To fix offers Undo: `removeTags`). Three signals, each a tag in
    `qbit_writes.signals` (`""` leaves it out): dead (stalled with no seeders and no full copy, or the tracker says
    unregistered; not while most of a tracker's torrents say so at once; a run in which no torrent of the client has a
    peer or any speed, `client_quiet`, counts no stalled one), tracker error (no tracker works; never
    for qBittorrent 5's "unreachable", most often a short outage, nor while most of a tracker's torrents fail at once), each
    only after `checks` (3) runs in a row, and never tagged, only listed, when the client still names the failing
    tracker (qBittorrent 5.1 and newer always does); and noHL (finished at least `nohl_min_hours` ago, no file with a link
    outside the torrent folders, `_outside_link`; unreadable files are skipped; `nohl_exclude_tags`,
    `nohl_categories`). That wait counts from the time the torrent finished, as each client gives it; not known: not
    tagged, and noted. Newest first, at most `qbit_writes.max_per_confirm` a run. It never removes a tag, a torrent
    or a file. Off (`service.jobs.qbit-signals.enabled`), report-only until `service.jobs.qbit-signals.apply` and
    its client's switch are both true; never in `RUN_NOW`, `CATCH_UP_JOBS`, `WEBHOOK_JOBS` or Turn on and run now.
  - **Category moves** (`qbit-category`, `qbit_writes.category_moves`): a finished torrent
    whose category is a rule's `from` (and tracker, when the rule lists `trackers`) goes to the rule's `to` with
    `torrents/setCategory`, one torrent a write, at most `qbit_writes.max_per_confirm` a run, journaled as
    `qbit-category-move` (the old and new category) under one batch. Refused: a torrent an arr still has in its
    queue (or any queue unread), one not finished or finished under `min_hours` ago (a finish time that isn't known: it
    stays, unless `min_hours` is 0), a category qBittorrent doesn't
    have (never created), and anything `category_move_block` refuses (its payload shared or not known to be unshared,
    Automatic Torrent Management on while the new category saves elsewhere, anything unread): a cross-seed keeps its
    category. The torrent is read again right before its send. A new category can bring that category's share
    limits (qB 5.2+). Report-only until `qbit_writes.category_moves.enabled`, its client's switch and
    `service.jobs.qbit-category.apply`. Undo (To fix): the old category back, only while the torrent still has the
    one this set and `category_move_block` allows the old one.
  - **Space pause** (`space-pause`, `qbit_writes.space_pause`): a scheduled write like
    mover-pause, off until its client's switch, `qbit_writes.space_pause.enabled` and
    `service.jobs.space-pause.enabled`. Free space is `statvfs` of `path` (as this tool sees it) or qBittorrent's own
    `server_state.free_space_on_disk`; unreadable: nothing is stopped. Below `pause_below_gb` it stops torrents
    downloading now (`downloading`, `stalledDL`, `metaDL`, `queuedDL`; never forced, finished or seeding ones, never
    one saved under `usenet`), at most `max_per_run` (hard max 1000). Each hash is written to
    `state/space-pause.json` before the send and journaled. A stop with no clear answer (`sent` false: a timeout, a run cut
    off) is sent again by the next run, once a run, while the torrent still downloads (1.2.11, the owner's yes of
    2026-12-28); one a run saw standing still counts as stopped, so a start by hand after that is left alone.
    Above `resume_above_gb` (which must be higher), or once
    its switch `qbit_writes.space_pause.enabled` is off while the job still runs, it starts the recorded hashes
    qBittorrent still shows as stopped, and only those. After more than 7 days without a run (`last.at`) it starts none of
    those it held (`gap` on each row, 1.2.11): a high alert, and only the button below, a start by hand or a new stop ends
    that. With the switch off it starts them. A start that fails, or is held because its client's switch
    went off, is a high alert. SABnzbd and NZBGet are never touched. Turning the job itself off
    (`service.jobs.space-pause.enabled`) leaves the torrents it stopped stopped. Undo: To fix → Storage ideas → **Start the
    torrents paused for low space…** (`qbit-space-resume`, `act_space_resume`, a plain confirm page with its `--preview` list; only while
    its client's switch is on): under space-pause's own lock it starts only the hashes `state/space-pause.json` holds that
    qBittorrent shows as stopped (`pausedDL`, `stoppedDL`), through the same `torrents/start` / `torrents/resume`
    shape (`QbitWriter(..., pause_ok="space")`), journaled under one batch; one gone or started by hand is dropped.
    Or start them in qBittorrent.
  - Never on a schedule, in `RUN_NOW`, `JOB_ARGS` or `WEBHOOK_JOBS`, except `mover-pause`, `space-pause`, `qbit-tag`,
    `qbit-signals` and `qbit-category`. Don't add other qBittorrent endpoints.
  - **Mover pause** (`mover-pause`, the one scheduled qBittorrent write): off until
    its client's switch, `qbit_writes.mover_pause.enabled` and `service.jobs.mover-pause.enabled` are all on. A
    run asks the torrent clients only near a scheduled start or while it holds torrents (a dry run always asks). Each
    run reads the Unraid mover's schedule (`qbit_writes.mover_pause.schedule`, else `shareMoverSchedule` from
    share.cfg over SSH or the file `connection.share_cfg` (read, never written); unreadable: it stops nothing) and the mover
    guard. Within `lead_minutes` before a scheduled start, the mover idle, it stops only torrents seeding now
    (`uploading`, `stalledUP`, fully downloaded) whose payload maps through `cache_map` to a path that exists on the
    cache pool, at most `max_per_run` (hard max 1000), never one under `usenet`. A torrent past its seed goal (the
    arrs' own rule, `qb_seed_limit_reached`: ratio, seeding time, inactive seeding time, each its own or the global
    one) or whose goal can't be read stays seeding unless every Radarr, Sonarr, Readarr and Lidarr found is known
    to have Remove Completed off on its qBittorrent clients (`arrs_remove_completed`, only reads): an arr removes a stopped
    torrent past its goal, files and all. The goal is judged for the first look after the mover's start, since the
    inactive seeding time goes on counting while a torrent is stopped; a held one that would reach it before the next
    run is started early (by the limits read when it was stopped, `limits` in the state file, when qBittorrent doesn't
    give them then). The run says how many it left seeding. Each hash is written to
    `state/mover-pause.json` before the send and journaled (attempt → ok / error / unknown). Once the mover is idle
    after that start (or, for each torrent by itself, after `max_pause_hours`, whatever the mover says), every run starts the recorded hashes
    qBittorrent still shows as stopped, and only those; one started by hand or gone is dropped, and so is
    one a recheck left stopped with pieces missing (it is not started; the run says to look). One being checked,
    moved or in error stays held until it shows as stopped, and so does one a stop or start got no clear answer for (in
    every torrent client). A start that fails, one held because its client's switch went off, or one that
    can't be started after `max_pause_hours`, is a high alert. Without `--apply` it prints what it would do.
    Never in `RUN_NOW`, `WEBHOOK_JOBS` or Turn on and run now. Undo: To fix → Storage ideas → Torrent clients: torrents
    to tidy → **Start the torrents paused for the mover…** (`qbit-mover-resume`, a confirm page) starts every torrent it holds
    now.
- **Queue removal** (`queue-review --apply`, `queue-clean --apply`, the page's Remove…): after the owner has seen the
  list (run without `--apply` first: it re-checks the queue). One queue-clean runs at a time (`queue-clean.lock`); a
  run without `--apply` counts strikes too, so its list shows what would go. The rules `metadata_stuck` (a magnet with no
  metadata after `metadata_stuck_hours`) and `low_availability` (under one full copy for `low_availability_hours`) are
  off by default; `low_availability` is reported first and while off never takes the category
  from another rule. Their strikes freeze, like stalled ones, while the client is unreadable, firewalled or
  disconnected, and (1.2.3, slow ones too) while nothing shows that the client reaches anyone (`client_quiet`, `arr_quiet`):
  not clear is never a strike and never a removal. `deleted` is the existing `orphan` rule; it removes nothing: the queue can't tell a title deleted
  from the arr from a download it never matched (a renamed release, a manual download waiting for Import as), so
  a finished download matched to no title is listed as needs-you and never removed. `queue_clean.ignore` (trackers, categories, tags) holds
  matching torrents out of every rule. `queue_clean.strikes` may be a number or per category. The malware patterns
  come from the pinned `data/malware-patterns.json`: never fetch a list from the network; change it only by a
  reviewed commit. One file is left out of them (`rarbg_marker`, 1.3.0, the owner's yes of 2026-12-29):
  `RARBG_DO_NOT_MIRROR.exe`, which RARBG put into its own releases. Exactly that name, at most one folder deep, 1 to 1,023
  bytes, the only one of its name, next to a wanted video that is no sample and at least 90% of the whole torrent. The other
  files are judged as before, a size that isn't known is no size, and the arr's own dangerous-file warning still
  counts. The name is fixed in the code: never a setting, never a pattern. `sweep.quiet_hours` must be `HH:MM-HH:MM`. `queue_clean.strike_rules` only changes how many
  strikes (and hours) a download needs, by torrent privacy (unknown counts as private; Usenet matches only `any`)
  and new or upgrade; `queue_clean.ignore_clients` holds every download of the named arr download clients out of
  every rule; inside `queue_clean.quiet_hours` the scheduled run removes nothing (strikes still count; the page's own
  Remove buttons are the owner's and still work). "Far too small" with no length known in the app is only listed, and
  counts no strike.
  - The `slow` category (off by default) removes since 1.1.8 (before, any small progress started its strikes again): a
    strike only for a speed measured slow over at least `slow_window_minutes`, once for a whole download; one good
    measurement takes them all back. Unknown bytes left, size or progress, 95% done, a paused torrent, a client that
    can't be read or runs under a speed limit: kept. Every check below applies to it too.
  - A slow torrent it removes is blocklisted and searched again (`queue_clean.slow_blocklist`, on unless set false; the
    owner's yes of 2026-12-24), through the same `DELETE /queue/<id>` as every removal. No other gate, no search
    command of its own. `slow_loop_reason` sends `skipRedownload=true` once `grab_loop_max` slow removals of the same
    movie or episode were searched again with no import since, over at least 30 days (`slow_searched`: its own journals,
    and `state/queue-slow.json` for those since deleted). A removal with no clear answer counts too.
  - `client_error` (a torrent the client stopped with an error), `needs_you` and `early` are report only: no removal. An
    episode grabbed over 48 hours before it airs is `early`, and `fake` only with a second sign (`early_fake_proof`,
    `early_files_proof`; 1.2.11, the owner's yes of 2026-12-28). It never falls through to another rule. Not due, it isn't
    counted by the safety stop.
  - A finished torrent whose indexer's name the arr no longer has stays: its seed target is unknown (1.2.11).
  - A download of a title whose profile the library's `delete_profiles` names stays (`leaving_title`, 1.3.0), also when its
    profile can't be read. Malware still goes, with `skipRedownload=true`.
  - A library a run couldn't read keeps its strikes for 7 days (`strikes_kept`); the time unread counts as no strike and
    not toward `min_hours`. Nor does time the client was unreadable or this tool was off (`strikes_unseen`).
    A download gone from a queue that was read loses them.
  - A Usenet download (anything not known to be a torrent) is never blocklisted by queue-clean, even when the arr's
    Remove Failed is known to be off (`queue_delete_path`): a blocklisted download counts as failed, and Remove Failed
    can be turned back on. A kept torrent (cross-seed, private, below its seed target) is blocklisted only when its
    client's Remove Failed is known to be off.
  - A single-file torrent qBittorrent is still downloading may have only its unfinished file on disk, named with
    `.!qB` at the end. Remove… and queue cleaning then check that file (`removal_shared_reason`, 1.1.3, the owner's
    yes of 2026-12-22) with every check of a finished one: another torrent with either name, hard links, symlinks to
    either name, two clients, a torrent outside the path_map, an unread folder. It must also be a regular file inside a
    known torrent folder and outside every Usenet folder, symlinks resolved. A second hard link anywhere keeps it.
    Then the torrent and its partial file may go, through the same queue DELETE. Only for a qBittorrent torrent known
    to be unfinished; the category change and the torrent buttons (`qbit_files_ok`) still refuse it.
  - **Another torrent's files are missing here** (`_away_reason`, 1.2.7: more stays): their mount may be gone, and symlinks
    there are out of sight. Such a torrent keeps this one when its client lists a file of the same size, or gives no
    usable list. With another size it keeps nothing (files that were cleaned up while their torrents stayed). Not asked:
    one that waits at 0% and never had data, and a magnet link without metadata. Since 1.2.10 one that started over at 0% (its
    client checked it while the disk was away) is asked when its client says it once downloaded, uploaded, seeded or finished
    (`_had_data`). One that started over counts as missing whatever lies at its path (`_started_over`), until it is at 100%
    again: that may be new pieces in the bare folder. And a torrent that isn't finished is compared by the sizes its own client lists too (`_own_sizes`): its
    file here is smaller than the one the other torrent lists. Its limit: a client that says nothing of the past.
    The lists are read for at most `AWAY_SECONDS` (20) a
    snapshot. When that time is over, or a client doesn't give a list, the torrent stays for now: queue cleaning holds
    its row for the next run (`queue_hold_staying`), which goes on from the sizes kept in `state/torrent-file-sizes.json`
    (hashes and sizes only). Since 1.2.8 also a torrent that has only some of its files here (`_payload_short`: its folder holds
    fewer bytes than the client has of it, or it has no folder of its own): the files its client lists are looked for by name,
    and one that is missing and has a size of this torrent's files keeps it. For those the state file holds the names too, and
    a kept name is asked for again before it keeps anything. Its limit: it only compares bytes, so another file in that folder can
    hide one that is missing. Since 1.3.0 (the owner's yes of 2026-12-29) a file of a Transmission torrent that is here with
    `.part` at its end isn't missing (`_unfinished_exts`), and its links are checked like any other file's; another client's
    torrent still counts `.!qB` alone. Not for malware: that row leaves the queue at once, and its torrent stays in the client.
  - **A torrent that never got a byte** (`never_downloaded`, 1.2.6, the owner's yes of 2026-12-27) has no file another
    torrent could share, so queue cleaning may remove and blocklist it although nothing of it is on disk. qBittorrent
    only, and only when all of this holds:
    - its state is a waiting one, or a finished one with a size of 0 (qBittorrent skipped its only file). Checking,
      waiting for a check, moving, stopped halfway or in error: it stays;
    - `progress`, `completed`, `downloaded` and `uploaded` are all there and 0;
    - `path_map` is proven right (`_map_proven`): another finished torrent with the same save path is found through it with
      all its bytes. A cross-seed not checked yet also says 0 bytes, and a wrong folder looks empty too. Another torrent's
      data that isn't in the folder for unfinished files disproves it (a mount that is gone leaves a bare folder);
    - without such a finished torrent (the apps clear them away after the import) an unfinished one may prove it
      (`_map_proven_by_data`, 1.3.0, the owner's yes of 2026-12-29), only when all of this holds. It is another torrent of the
      same client, with `completed` above 0, not checking, moving or in error. It lies in one of this torrent's folders,
      through the same `path_map` entry. Its files are here, with or without `.!qB`, with at least `completed` bytes, and they
      use blocks on the disk. Every folder of this torrent can be listed and is on the same file system as those files. Any
      torrent of the client with data in one of these folders, the save folder too, that isn't found here disproves it;
    - with no torrent at all in a folder, a mount of its own there that is gone looks like an empty folder, and only the
      first two points speak for the removal;
    - the client says where it is (`content_path`), and nothing has its name, with or without `.!qB` or `.part`, in its save
      folder and qBittorrent's folder for unfinished files. Both can be read here; a broken symlink counts as something.
  - **An unfinished file in qBittorrent's own folder for unfinished files** (`temp_path`, or the torrent's
    `download_path`; 1.2.6, the owner's yes of 2026-12-27) counts as in a torrent folder for queue cleaning only while
    `queue_clean.never_above_percent` is set and the torrent is known to be below it, in every category. Not when that
    folder is, holds or lies in a Usenet folder, isn't mapped or can't be read. With 0, the default, or at or over the
    limit, every unfinished torrent in that folder stays, a season's folder and a file without `.!qB` too (before 1.2.6
    those could go), and so does one of which that folder can't be told. One at or over the limit may go too once it is
    given up on (next point).
  - **Given up on** (`give_up_idle`, 1.3.0, the owner's yes of 2026-12-29): a stalled torrent at or over `never_above_percent`,
    not finished, goes like any other stalled one when it got no new byte for `queue_clean.give_up_days` (3; 0 is never) and
    its strikes and hours are reached. It is this removal's own limit only: every other check stays, and one that has to stay
    in its client stays in the queue too.
    - The days have an anchor of their own in the strikes: the fewest bytes left so far, and when. Any new byte moves it,
      however few. It starts at the first check that sees the torrent there, never in the past.
    - No time counts while the strikes are frozen, or between two checks over 6 hours apart (`GIVE_UP_GAP_HOURS`).
    - Right before the `DELETE` it must still be stalled with no new byte (`queue_still_goes`). Never for a slow one, and
      nothing at all while `never_above_percent` is 0.
  - Both live in `queue_clean_shared_reason`, which only queue cleaning calls. Every other check of the cross-seed
    guard still runs first and wins, the library check looks at the save folder too, `Remove…`, Undo this search
    run, the category move and the torrent buttons never use them, and right before the `DELETE` the client and the
    disk are read again (`queue_still_goes`). A run spends at most `QUEUE_RECHECK_SECONDS` (5 minutes) on that and
    leaves the rest for the next one (the page's own removal says to press Check now, then remove the rest). A torrent
    whose progress isn't known stays, for every caller. The request is
    the same `DELETE /queue/<id>`; `skipRedownload=true` while no episode of a never-started download has aired.
  - **A stuck, unfinished upgrade whose torrent must stay in its client stays in the queue too** (`queue_stays_too`,
    1.2.6: it removes less; only when every title it covers is known to have a file): no `DELETE` goes out for it,
    nor its category move, unless the removal would still blocklist it (Remove Failed known to be off) or the
    owner's own setting keeps it in the client. While queue cleaning removes, the upgrade search doesn't count one
    whose strikes ran out (`queue_stuck_ids`), as when it was taken off.
  - A torrent still fetching its metadata (`metaDL`/`forcedMetaDL` or no metadata, nothing downloaded, no size:
    `metadata_only_torrent`) is not kept for its unknown private flag or for the cross-seed file checks: it has no
    files. Owner-approved 2026-12-21. A private torrent or indexer, an unread Prowlarr, another library's queue or
    another client holding the same hash still keep it.
  - On a protected library (`queue_clean.protected_libraries`), `Client._rename_write` allows only the one queue
    `DELETE` shape, and the bound post-import category move (`Client._move_category_ok`, below) when
    `queue_clean.change_category` is on, and reads the record's protocol before any `removeFromClient=true` or `blocklist=true`: a torrent
    only, and a record that can't be read is refused.
  - **The scheduled job holds "not an upgrade" removals per library** (`--hold-not-upgrade`, with
    `--not-upgrade-libs lib=result,...`; `not_upgrade_lib_hold`).
    - A library the last Edits in Radarr or Sonarr check found edits in, couldn't reach, had its key refused or didn't
      check keeps its own hold. So does one with an update's changes still to apply (`update`),
      and one whose first Apply isn't done (`setup`, 1.3.0; it was `edits`)
      or where a move to Keep is held (`keep`, 1.3.0; it was `move`).
    - A library that check found clean isn't held, even when another library is.
    - A check that crashed, timed out, was stopped or couldn't start holds every library.
    - Every library is held too while the live formats aren't verified for the current config (run verify). A check of
      some libraries (`verify --only`, `--exclude`, `--app`) lets through only those it read (`verify_left_out`, 1.2.10).
    - The Queue page says why, one line per library. The page's bulk Remove counts and sends the same way.
  - **Move a kept torrent to the post-import category** (`queue_clean.change_category`, off by default: a new
    category can make qBittorrent's Automatic Torrent Management move the files, breaking a cross-seed, and put the
    torrent under that category's share limits; it changes nothing unless the arr's download client has a
    post-import category). When queue-clean or queue-review keeps a torrent in the client (private, below its seed
    target, in another queue), the removal is `DELETE /queue/<id>?removeFromClient=false&blocklist=<bool>&skipRedownload=<bool>&changeCategory=true`
    when the record's download client (`GET /downloadclient`) has `movieImportedCategory` / `tvImportedCategory` set
    and different from its category (`post_import_categories`; unreadable or unset: the old `changeCategory=false`
    call). Even then the plain `changeCategory=false` call goes instead when `category_move_block` finds the
    torrent's payload shared or not known to be unshared (`shared_payload_reason`), its `auto_tmm` on while the
    category's save path (`torrents/categories`, empty: the default save path plus the category) differs from its
    own, or anything there unreadable; the run prints why. The page's Remove… never moves a category (what it keeps
    is a cross-seed, or can't be told from one). Radarr and Sonarr then call the client's `MarkItemAsImported`
    (qBittorrent: the torrent moves to that category, seeding on). Its own gate: `Client.queue_move_category`, set right before the send to
    the one path, is the only way a `changeCategory=true` path goes out (`Client._move_category_ok`: that exact shape,
    `removeFromClient=false`, and the record read as a torrent; never Usenet). The `queue_remove` regex and the
    protected-library `DELETE` shape still take `changeCategory=false` only; on a protected library the category move
    goes out only through this bound path. Journaled like the removal it belongs to. Undo: none for the queue
    record; move the torrent back to its category in qBittorrent by hand.

- **cross-seed after an upgrade** (`cross_seed.trigger_after_upgrade`, off by default).
  The one outbound write to cross-seed: `POST /api/webhook` with the JSON body `{"infoHash": "<40 hex digits>"}` and
  the key from `cross_seed.api_key_env` in `X-Api-Key` (`CrossSeedClient`, gate `cross_seed_write_ok`: that method,
  that path, that one key; anything else raises before a byte is sent). Only from the sweep, once per batch, for a
  torrent import the upgrade search caused (`cross_seed_candidates`: the title or season was searched by the sweep
  and grabbed after that search within 7 days; the import's download id must be a v1 info hash, so a Usenet download
  never matches). Each hash is sent once (kept 30 days in `state/cross-seed-triggers.json`), at most
  `cross_seed.max_per_hour` an hour (10, hard max 60). Right before each send the config file on disk is read again
  and the send stops if the switch is off. Journaled in `journals/cross-seed-<date>.jsonl` (attempt → ok / error /
  unknown, the hash and the release name only). Dry run: `arrtool.py cross-seed-trigger` lists what would be sent
  and sends nothing. Turning it on is the owner's config edit (Roll back… lists it in its danger confirm, as every
  writer switch). Undo: none (cross-seed may inject a matching torrent; remove it in the client by hand).
- **Only read:** Unpackerr (`unpackerr.url`: `GET /metrics`, or `unpackerr.log_path`: its log file) and cross-seed's
  `GET /api/ping`, and with `cross_seed.config_path` its `config.js`, from which only `linkType` and `linkDirs` are
  taken (never `apiKey` or a tracker URL).

### Queue: Check now

- **Check now on Queue and Strikes** (`QUEUE_LOOK_POST` = `/queue/look`) only reads. It runs `queue-clean --look` with the
  job's own "not an upgrade" holds and no other argument: nothing from the form reaches the command, and arrtool refuses
  `--look` with `--apply`, `--only-ids` or `--preview`. No removal, no search, no strike, also while the job may remove.
  Same origin and the owner's login (never a viewer, a bearer token or a GET), once in `QUEUE_LOOK_EVERY` (120)
  seconds, never beside the job (the same lock). The queue cleaning job itself stays out of `RUN_NOW`.

### Queue removal: the page's bulk button

- **The Queue page's Remove the N flagged downloads…** (`QUEUE_BULK_POST` = `/queue/remove-flagged`): off unless
  the config has a `queue_clean` block and a page password is set, and not shown while the service removes
  downloads itself. Owner-pressed only: never a schedule, Run now or webhook. Same origin, the owner's login. The
  first press runs `queue-clean --preview` (the same run as without `--apply`, with the strikes copied and nothing
  saved: no strikes, no report, no journal) and shows a danger confirm listing every download it would remove now,
  what the removal does to each (taken off the queue, removed with its files, kept seeding, blocklisted or not, a
  new search), at most `QUEUE_BULK_MAX` (25), the undo (none here; a blocklist entry can be taken off in the arr)
  and a tick box. The confirm carries the listed ids (`library|downloadId|category` and, since 1.2.8, what the page
  said the removal does: `|files`, `|queue` or `|move` (to its post-import category), then `|none`, `|block` or `|search`; `QUEUE_BULK_ID_RX`, `queue_does`) and their
  count. A removal that would do anything else by then is skipped and named. The service refuses without the tick box, over 25, an id twice or not well formed, or a count that
  doesn't match, and then runs exactly `queue-clean --apply --only-ids=<ids> --max=<n> --understood` (plus
  the job's own "not an upgrade" hold when the last drift didn't end clean: `--hold-not-upgrade REASON`, and when that
  drift said each library's result, `--not-upgrade-libs LIB=RESULT,…`, so a library it checked clean isn't held; the
  confirm's `--preview` passes the same, so it lists only what the press may remove). arrtool refuses the same shape
  before it reads anything (`queue_bulk_ids`; `not_upgrade_libs` refuses `--not-upgrade-libs` unless it sits beside
  `--hold-not-upgrade` and is `LIB=clean|edits|update|down|key` items, each library once, at most 100: it can only narrow
  the hold to the libraries drift didn't check clean, and verify's own hold still covers every library), then runs the usual queue-clean with every download not in the list
  report only: each listed id is removed only if this run still flags it for the same category, through the usual
  `queue_delete_path` (Usenet never blocklisted, cross-seeds, private trackers and `keep_in_client_indexers` kept in
  the client, the protected-library, unhealthy-client and `max_removals` stops), journaled attempt → ok / error /
  unknown. Anything else is skipped with its reason and the page's banner says how many went, were skipped or
  failed. Both runs go behind the Working… page.

### Undo this search run… (1.1.2)

- **Undo → Undo this search run…** (`SEARCH_UNDO_PATH` = `/undo/search-run`; the owner's approval of 2026-12-21):
  takes out of Radarr/Sonarr's queue the downloads one upgrade-search run (`sweep-YYYYmmdd-HHMMSS.jsonl`) started.
  Owner-pressed only: never in `JS_POSTS`, `RUN_NOW`, a schedule or a webhook. Logged in, a page password set; the
  journal is a name `SWEEP_RUN_JOURNAL_RX` allows that the service's own journals folder lists, never a path. The
  /undo row shows the button only while the last queue check (`queue-clean.json`'s `queued`) holds a download of a
  title the run searched, added in its window, or can't tell (a library it doesn't cover, a check older than the
  run); otherwise "No undo: nothing it started is still downloading". A run more than 14 days old, or one that
  searched nothing, keeps "No undo" with its reason. Refused while that run is still going.
  - **Which downloads** (`search_undo_match`): the run's journal gives each search it sent (attempt then ok or
    unknown: `MoviesSearch`, `EpisodeSearch`, `SeasonSearch`, and its own `/release` grabs by the row's `target`,
    written from 1.1.2; an older journal's release grab names no title and is listed as not tied). The arr's grab
    history (`history/since`) gives each grab's title, `downloadId`, time and `releaseSource`. A download is tied
    only when the same library and title were grabbed after the run's search of it (60 s clock skew allowed) and
    within 60 minutes (a release grab of the run's own: 5 minutes), by an automatic search (`Search` /
    `UserInvokedSearch`; `InteractiveSearch` for the run's own release grab), with no other search of that title
    (another run, the page's buttons) in between. Then: imported (`downloadFolderImported`) → listed "already
    imported: not touched"; not in the live queue → listed "not in the queue any more"; finished (`search_undo_finished`,
    1.2.8: the app says completed or an import state, nothing is left of a size above 0, or its torrent client has all of
    it), or one of these can't be read → listed as left alone, and asked again right before each send; else a candidate. Anything
    else (RSS, a hand pick, another app's push, an unknown source, too late) is listed as not tied, with why, and
    left. A library whose history or queue can't be read, or whose queue is cut off, removes nothing.
  - **Dry run**: the GET runs `undo-search-run --journal=NAME` (reads only) behind Working… and shows a red confirm
    (danger banner, does / keeps / risk / undo) listing each candidate (title, release, library, client, what
    happens to its files), the ones left alone and why, and one tick box (`SEARCH_UNDO_UNDERSTOOD`); nothing else is
    ticked. At most `SEARCH_UNDO_MAX` (25) are listed; more are counted, for another press.
  - **The removal**: the confirm's POST (same origin) carries the listed ids (`library|downloadId|files|queue`,
    `SEARCH_UNDO_ID_RX`) and their count. The service refuses without the tick box, over 25, an id twice or not well
    formed, a count that doesn't match, or while Report only is on (`REPORT_ONLY_POSTS`), then runs exactly
    `undo-search-run --journal=NAME --apply --understood --only-ids=<ids> --max=<n>`. arrtool refuses the same before
    it reads anything, and Report only too. It ties every download to the run again, then for each listed id still
    tied, re-reads its queue record and decides its files again with Remove…'s own rule (`queue_remove_keep`, but an
    unfinished torrent with only its `.!qB` file on disk stays in the client, `partial=False`:
    Usenet → `removeFromClient=false`; a cross-seed, a torrent sharing files, an unreadable client or a torrent
    not found → `removeFromClient=false`); one whose decision changed since the confirm is skipped. A Read only
    library only where `queue_clean.protected_libraries` lists it (`connect(..., queue_clean=True)`).
  - **Its own gate** (`Client._search_undo_ok`): while bound (`Client.search_undo`) the client sends nothing but
    one `DELETE /queue/{id}?removeFromClient=true|false&blocklist=false&skipRedownload=false&changeCategory=false`
    (`SEARCH_UNDO_PATH_RX`), no body, for the one `downloadId` it was bound to right before the send; the gate
    reads the record again itself and refuses a different download, a gone one, and `removeFromClient=true` for
    anything not a torrent. Never blocklisted, never a new search, never a category change. The queue_clean,
    protect, version and Report only gates still apply.
  - **Journal**: `search-undo-YYYYmmdd-HHMMSS.jsonl`, attempt → ok / error / unknown before each send, with the
    queue id path, the download id, the run's name and a short what (title and release); never a record.
  - **Undo**: none. A removed download stays removed; Radarr/Sonarr searches for the title again only if asked.

## Files on disk

- **Quarantine** (off until `quarantine.enabled`). Moves one untracked or orphaned library file into
  `<root>/.optimizearr-quarantine/<YYYYMMDD>/<path under the root>` with a link + unlink on the same file system
  only (never over a file already there): never a copy, never a delete, refused across file systems.
  - Undo moves it back exactly, and refuses if something is already at the old path. **Move back…**
    (`act --do=quarantine-undo --target=qr…`, one journal batch id, while `quarantine.enabled` is on, for 30 days) is
    on To fix → Storage ideas and also shown on Storage → Quarantine, beside the dated folder its files went into: the
    same button (same form, same target, same gate and confirm), not a second write.
  - The mover itself refuses, case-insensitively and after resolving symlinks: anything under `usenet/complete` or
    `usenet/incomplete` (or SABnzbd's or NZBGet's mapped folders), anything outside the media roots, directories, symlinks, and
    any file a torrent or an arr still references. It fails closed when it can't read the arrs or the torrent client,
    or an arr's file is outside `storage.path_map`.
  - **Only a second copy leaves a library folder** (1.1.3). A file of the storage check's list may be your only copy unless
    one function, `second_copy_of`, proves otherwise from the names. Every doubt is a no. All of this must hold:
    - The name starts with the arr's title for that folder and gives its year or id. An episode may give the kept file's
      episode title instead (not one any show has, such as "Pilot", nor when the title itself has a year in it).
    - It is the same cut or edition as the kept file (the arr's own edition counts), in the same language words, and every
      word in both names is one the check knows. A sequel, a part, an extra or an unknown word fails here.
    - An episode file: the kept files hold exactly its episodes, every one of a range, and nothing else.
    - No folder between the title's folder and the file says something else.
  - arrtool's command holds that line itself, whatever the page sends (`quarantine_second`). It refuses a file the last
    check didn't call a second copy, or that only a check from before 1.1.3's final rules did. Then it judges the file
    again from what Radarr, Sonarr and the disk say now.
  - Right before the move it looks at each kept file once more (`kept_refusal`): it is there, a regular file, not a link,
    not the same file under another name, not empty, and at least 1/20 of the size. A refusal says which of these failed.
    The confirm names the kept file. A file only torrent-audit lists (an orphan in a torrent folder) has no such check:
    its row in the confirm says that no other copy is known (`no_kept`).
    It is refused while a torrent client that an app names isn't set up here, or none is (1.2.10, `_orphan_doubt`).
    Every file in Deluge's own lists counts as in use, whatever the torrent is named; unread lists stop the press. The
    torrent check goes by the same lists: with one unread it calls nothing left behind, and says why.
  - The quarantine folder is never listed as untracked or orphaned again. Only **Empty expired…** (below) deletes from
    it, and only when the owner presses it.
  - A video's subtitle sidecars beside it (`Movie.srt`, `Movie.en.forced.ass`; `QUARANTINE_SIDECAR_EXT`, at most 30)
    go with it in the same batch, each checked by the same mover rules (one an arr or a torrent uses stays); a video
    that doesn't move takes none. Two videos of one name (`Movie.mkv`, `Movie.mp4`) keep them. Undo moves them back with it.
    The press takes only the subtitles its confirm said go along (1.2.8: `keep=`, `--subs=`: `s`, then 10 characters for
    each, at most 500); one that came later, or that the confirm showed as left alone, stays. On the page a press without it
    is refused (a confirm page of an older version). The command line works without it as before: all of a video's subtitles
    go along.
  - Journaled (source, destination, size, mtime) before the move. At most `quarantine.max_per_confirm` (20, hard max
    100) a confirm; the sidecars come on top.
  - The media share is mounted read-only by default; the page names the exact Unraid template change (Media share,
    `/host/media`, Access Mode Read/Write). Don't change the template's default to read-write.
- **Empty expired…** (off until `quarantine.cleanup_enabled`, a switch of its own on Settings → Rules → Quarantine rules:
  `quarantine.enabled` doesn't turn it on). On Storage → Quarantine, which lists each `<root>/.optimizearr-quarantine/
  <YYYYMMDD>/` folder as a list only (date, age, file count, size, the files folded). It **permanently deletes** quarantined
  files whose dated folder is older than `quarantine.expire_days` (default 30; the code never takes less than 7):
  `act --do=quarantine-expire --target=<file ids>` (`act_quarantine_expire`).
  - A page button the owner presses, behind a danger confirm (red banner saying it can't be undone, the `--preview`
    rows: each file, its date and age, what happens to it) with the tick box "I understand these files are deleted
    for good: this can't be undone", which the service (`act`) and arrtool (`--understood`) both require. Never
    scheduled, never in `RUN_NOW`, `JOB_ARGS` or `WEBHOOK_JOBS`.
  - The target is file ids (sha1 of the path, 16 hex) the page offered, never a path: the oldest that may go. 1.2.11: also
    past the 5,000 files the page lists (`quarantine_for_page`). It is only an offer. arrtool walks the quarantine
    folders again and accepts only ids of files in an expired dated folder now.
  - At most `quarantine.max_per_confirm` files a confirm (20, hard max 100), in the service and in arrtool.
  - Each file is checked at the confirm page and again right before its unlink (`quarantine_expire_refusal`): a
    regular file, not a symlink and no symlink on its path (the real path must equal the path), inside
    `<a media root>/.optimizearr-quarantine/<YYYYMMDD>/` (realpath containment, a real date), that folder older than
    `expire_days`, not in a Usenet (any `usenet` path component, any case) or `sab`/`nzbget` `path_map` folder. The unlink
    goes through the parent folder opened with `O_NOFOLLOW` and only while the file is still the same inode
    (`_unlink_checked`).
  - 1.2.3: never the last copy (`quarantine_only_copy`, at the confirm page and again right before the unlink). The move's
    journal row names the kept files it was a second copy of (`kept_files`; a subtitle has its video's). Each must pass
    `kept_refusal` now: there, a file of its own, not empty, not far smaller; and none may have failed the last integrity
    scan (`integrity_failed`: the scan's cache, same size and time; a "couldn't check" is no failure). A row without them (an orphan, a removed
    torrent's files, a move by 1.2.2 or older), no row, or another size or date than the row's is a refusal. The page
    lists those files apart, and no press takes them.
  - Journaled before each unlink (`quarantine_delete`: batch, path, day, size, mtime; attempt, then ok / error).
  - Afterwards the file's now-empty folders are removed with `os.rmdir` up to and including the dated folder, never
    above it; a folder that isn't empty stays. Nothing outside the quarantine folders is ever deleted.
  - No undo: the confirm page says so plainly. Move back… can't bring a deleted file back.
- **integrity-scan** runs ffprobe on library files: it only reads, off by default (Run now allowed), at most
  `integrity_scan.files_per_run` (200) a run, cached by path, size and mtime, saved as it goes, stopping before the
  job's time limit. ffprobe runs as an argv list (`-protocol_whitelist file`), never through a shell. Without it the
  job says "ffprobe not installed" and exits 0. It is in `WEBHOOK_JOBS` (an arr Download queues it) only once
  the owner has turned it on. Only `zero_duration` and `decode_errors` show in To fix ("Files that
  won't play (integrity scan)") with **Replace file…**; a timeout or unreadable file is "couldn't check": no delete
  button, not cached, tried again. After two nights of "not a video" for a file that can be read, the row says to look at
  it yourself, still with no delete button. 1.3.0: with `integrity_scan.recheck_per_run` (0, off) it reads old files again and
  lists one that "changed on the disk" the same way: no delete button.
- **Replace file…** as one confirmed action (off until
  `integrity_scan.replace_corrupt`). On a To fix "Files that won't play · integrity scan" row, in place
  of the two-step Replace file… (`delete-file`, then search): `act --do=replace-corrupt`
  (`act_replace_corrupt`) deletes that one file through the arr, then searches for its movie or the episodes it
  held (`file_search_plan`, as **Replace file…** under the page's safe commands), as one confirmed action. A danger confirm (`--preview` only reads: the file, the scan's finding, the Recycle Bin, the space
  freed) with the tick box "I understand the file is deleted, then a new copy is searched for", which the service
  (`act`) and arrtool (`--understood`) both require; one file a confirm (`REPLACE_CORRUPT_MAX`); never scheduled,
  never in `RUN_NOW`, `JOB_ARGS` or `WEBHOOK_JOBS`.
  - Right before the delete it checks again: the last integrity-scan report lists this file (instance, item, file id)
    as `zero_duration` or `decode_errors` (never a "couldn't check"), the cache holds the same failure with the same
    size and mtime as the file on disk now, the arr's record is that title's and maps (`storage.path_map`) to that
    path, its size matches, and no other library of that app lists the same file or fails to answer
    (`file_delete_check`). Refused on a protected library and for a file in a Usenet folder (any `usenet`
    component, `sab`/`nzbget` `path_map`, the real path too).
  - `Client._replace_corrupt_write` allows only `DELETE /moviefile/<id>` or `/episodefile/<id>` (the one path,
    no body, once), then the one search body it built (`MoviesSearch` for the movie, `EpisodeSearch` for the
    file's one episode, or for exactly its 2 to 10 through `_file_search_write`; `SeasonSearch` only where it can't skip
    one of them), once, in that order.
  - Journaled as two steps ("step 1 of 2 (delete the file)", "step 2 of 2 (search)"), attempt then ok / error.
    Undo: move the file back from the arr's Recycle Bin and Refresh; with no Recycle Bin, none (the confirm says so in
    red). The search can't be taken back.
- **detect-deletions** (off until `service.jobs.detect-deletions.enabled`): compares each arr's file
  counts with its last run (and MissingFromDisk history) and sends only (`--refresh`, never `--apply`) `POST /command`
  RefreshMovie / RefreshSeries for monitored titles, at most `detect_deletions.max_per_run` (20), journaled. Never to a
  Read only library: its titles are listed only, also when `detect_deletions.instances` names it (1.2.11). A refused
  Refresh, or one that never reached the arr, is retried next run; one with no clear answer is not (1.1.8). A library
  that lists no titles after it had some counts as not read, and its counts stay, until the third such run in a row
  (1.2.10). It never deletes, unmonitors or searches.

### Give files a low score from To fix (the page's "Let the upgrade search replace…")

Only files with a legacy label (`LEGACY264`, `LEGACY265`, `LEGACY264HQ`, `LEGACY264LO`; never a file with a real
release group), whose score keeps the upgrade search from ever replacing them, for one of three reasons (`--reason`,
named per file in the confirm, the journal and the undo):

- `first-track`: To fix → **Audio language** (`area=language`, from import-check), the first (or default) audio track
  is a language you don't want while a wanted one is in the file ("the first audio track is Hindi (tracks: Hindi,
  English)"). The advice leads with the fix that downloads nothing (the media server's preferred audio language, per
  user).
- `no-language`: To fix → **Audio language**, no track in a wanted language ("audio is hin; wanted English"): only what
  import-check's language check reports, its exclusions unchanged.
- `small`: To fix → **Files far smaller than usual** (`area=size`, group-audit's `size_outliers`), a `LEGACY265` file under 0.4 ×
  the usual GB/h of `LEGACY265` files like it at that resolution and codec (at least 5; its own show's, or titles of the
  same kind: docs/commands.md, `group-audit`): group-audit's own rule, which since 1.0.6 gives `LEGACY265` a band of its own (the other legacy labels stay out; small x264 is
  `label-files small`'s). Its rows have a cap of their own (300 a library), after the real groups' rows, which keep their
  cap of 300 as before. A legacy-labeled row there gets only this button, never the red **Replace file…** the
  real groups' rows have.

The button gives such a file the label `LEGACYREPLACE`: its own format (plan → apply, `data/tiers.json`
`legacy_labels.legacyreplace`) scores 100, under every rank, so the upgrade search replaces the file at its normal
pace. A guard of the upgrade search can still hold it (a file you picked by hand, a block format): the confirm names each
such file with why first, and **Allow an upgrade…** lifts it where a press can (1.1.3; the same on the next gate's confirm).
Its heading and tick box then promise a replacement only for the files no guard holds.

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Let the upgrade search replace it… / these N… | To fix → Audio language (each such row with a legacy-labeled file) and Files far smaller than usual (each `LEGACY265` row), of a library that isn't Read only or add-on; the title page's Diagnostics | `/fix/replace-label` `id=` | `relabel-replace --page --max=200 --file=LIB:FILE:LABEL:REASON …` (dry run), then `… --apply --understood` |
| Let the upgrade search replace the ticked… | the Audio language and Files far smaller than usual sections' bars (their ticked rows) | `/fix/replace-label` `id=` (several) | the same, one `--file` per legacy-labeled file of the ticked rows |
| Let the upgrade search replace these N… (a group row) | To fix → Audio language's group row of a library's legacy-labeled "just not first" titles (one per language in the file), and a season's Files far smaller than usual group row when each of its episodes has the button | `/fix/replace-label` `id=` (the group row's id) | the same as ticking every title of the group: one `--file` per file, at most 200 |

- Owner-pressed only: never a schedule, Run now, webhook or job; refused until a page password is set, cross-origin,
  and for a viewer.
- `id` is a To fix row id (a Files far smaller than usual row's is `size:LIB:FILE_ID`, the file's id in the arr, so two files
  of one name are two rows; the row gets the button only when its own file id is the gate's file). The service maps
  it to the library and each file's id, stored label and reason from the import check's or group-audit's report it
  read itself (`Service.replabel_rows`, the language rows grouped by `language_fix_groups` exactly as To fix shows
  them); nothing else comes from the request. A group row's id (1.0.8) is first replaced by its titles' row ids from
  the service's own To fix list (`Service.fix_group_members`, at most 200), then each is checked as above:
  `replabel_rows` itself never takes a group id, and the confirm page lists every file as before. The confirm page carries the dry run's files back as hidden `file=`
  fields (`LIB:FILE:LABEL:REASON`, each checked with `REPLABEL_FILE_RX`; none, more than 200 or one that doesn't
  match refuses the press before anything runs): the apply writes only files that are both on that list and offered
  by the reports now, so a report that changed between the confirm and the press can add nothing the owner didn't
  see. Only files whose stored
  label is one of the four legacy labels (`LEGACY265` alone for `small`), only a Radarr/Sonarr library in
  the config that isn't Read only (protect mode) or add-on. A ticked row it can't act on is left out and counted. A
  report from before 1.0.6 has no label per file: no button until the next check. arrtool checks the same again
  (`REPLABEL_FILE_RX`, ending in `\Z`, the reason one of the three; a protected or add-on library, or one not in the config, is refused).
- **The format first:** `relabel-replace` reads the arr's custom formats and the title's profile; a file is left as it
  is unless the arr has the `Legacy import (replace)` format and the profile scores it lower than the file's
  current label. Before the plan is applied, the confirm says **Apply the plan first** (Changes → Apply), lists
  nothing and has no button.
- **Reasons:** one table in arrtool (`REPLABEL_REASON_TABLE`): per reason its words, its re-check, the labels it
  may act on, whether Keep it fixed may use it (only `no-language`), the To fix area it comes from, and its gate.
  This gate takes only the reasons whose gate is `relabel-replace` (`REPLABEL_FILE_RX` is built from them); a reason
  for a file with a real release group needs a gate of its own.
- **Left as they are, with the reason and one next step:** a remux (`Legacy remux` keeps it on purpose) or a profile
  with upgrades off (a Keep title): nothing to do. A title or season that isn't monitored: **Monitor this title…** /
  **Monitor season N…**, the existing monitor confirm (`/act` `do=monitor`, above: no gate of its own, the owner's
  press), then press Let the upgrade search replace… again. An episode that isn't monitored while its season is
  (every episode of the file; one `/episode?seriesId=` read per series): monitor it in Sonarr (the page has no
  one-episode monitor button) and a link to the title. The plan not applied yet: **Apply the plan first** (a link
  to Changes). A file whose label changed since the check or whose reason no longer holds: no step. A ticked row of
  a Read only or add-on library is counted with its library's reason; on To fix such a legacy row says why it has
  no button.
- **The write:** `write_label`'s shape: `PUT /moviefile/<id>` / `/episodefile/<id>`, the arr's own record read right
  before with only `releaseGroup` changed to `LEGACYREPLACE`. No search, no rename, no delete. The version gate applies.
  The replacement happens later through the upgrade search's own searches and the arr's own upgrade, by the profile's
  usual rules.
- **Confirm:** the first press runs the dry run (only reads) and shows each file (title, file, library, its audio,
  reason, label now → after) and the files left as they are with why, on an amber confirm (the label can be put back) with the
  tick box *I read the list: give these files the low score, so the upgrade search replaces them*. It says what
  happens later (new copies are downloaded at the upgrade search's pace and replace these files), what stays (nothing
  is deleted, moved, renamed or searched now) and what can't be undone (a file already replaced). The service
  refuses without the tick box, and arrtool refuses `relabel-replace --apply` without `--understood` before it reads
  anything.
- **Cap:** at most 200 files a press (`REPLABEL_MAX`): the service passes no more (the rest are counted, for another
  press) and arrtool refuses more `--file`s and stops at `--max`.
- **Re-check:** the dry run and the apply each read the file again and leave it alone when its id or label differs
  from what the check saw, or its reason no longer holds (its audio, or for `small` the library's `LEGACY265` band
  read again); the apply reads it once more right before its write.
- **Journal:** `journals/replace-label-….jsonl`, an attempt then ok / error / unknown row per file with the library, the
  file id, the title, the reason, `releaseGroup` after and before only, `kind: replace-label`; never the record.
- **Undo:** **Undo this run…** on Activity log → Undo (Runs you can undo), the journal-undo gate of "Undo a
  media-server run" above with this journal kind added (`undo_spec`: only `replace-label-YYYYmmdd-HHMMSS.jsonl` in the
  service's own journals folder). Its first press runs `relabel-replace --undo JOURNAL --page` (a dry run) and lists
  each file still labeled `LEGACYREPLACE`, now → after, on the danger confirm with *I read the list: undo these
  changes*; the service and arrtool (`--page --apply` refuses without `--understood`) both check the tick box. The
  apply reads each file again right before its write and leaves one whose label changed since (an upgrade replaced
  it: a new file id, counted as no longer there); only back to a legacy label; at most 200 files a run; journaled in
  `replace-label-undo-….jsonl`. On the command line: `relabel-replace --undo JOURNAL` (dry run), then `--apply`;
  `undo-labels JOURNAL --apply` reads the same rows. A file already replaced stays replaced (the arr deleted the old
  one on import, into its Recycle Bin if one is set).

`relabel-replace` and `relabel-real` (next section) share one loop for the writes and one for the undos (`low_label_write`,
`low_label_undo`, 1.3.1). Each command keeps its own checks, switch, caps, journal kind and the groups its undo may put back.

### Give a file with a real release group a low score (To fix → Dubbed, Foreign-language and Audio language, 1.0.8)

A gate of its own beside **Let the upgrade search replace…** above, which stays legacy labels only. It gives a file
whose stored group is a real release group the same low label, `LEGACYREPLACE` (its format, `Legacy import
(replace)`, is already built by the plan and scores 100), so the upgrade search replaces it, for three reasons only
(`REPLABEL_REASON_TABLE`, gate `relabel-real`; never taken by Keep it fixed):

- `dubbed`: To fix → **Dubbed** (`area=dubbed`, from sub-audit): the title's original language is one of the subtitle
  check's languages and no audio track of the file is (`dub_problem`; one rule for both checks: sub-audit's dub and
  import-check's "no track in a wanted language" on a title first made in it). Subtitles don't change it.
- `no-subtitle`: To fix → **Foreign-language titles with no subtitle in your language** (`area=subs`), stronger
  warning: the original language isn't wanted, no audio track is, no subtitle in the file is (`nosub_problem`), and
  the Bazarr that serves the library (if any) knows no external one for it. The row's first action stays Bazarr's
  **Search subtitles**; this button comes after it.
- `not-first` (1.1.2, backlog 74; the owner's call 2026-12-20): To fix → **Audio language**'s *English is in the file,
  just not first* rows (`area=language`, from import-check, the rows the first-tip group holds): a language you want
  (`import_check.languages`) is in the file, but the track players start with isn't one
  (`audio_order_problem`, the same check as relabel-replace's `first-track`, with integrity-scan's default-flagged
  track when it read the file). Only files with a real release group in a Managed library; a legacy-labeled file
  keeps relabel-replace's own button, and a Read only (rename-only too) or add-on library's rows have none. The
  file already holds the language: the fix that downloads nothing (the media server's preferred audio language, the
  player, MKVToolNix) stays first in the row's advice, and this button downloads a whole new copy only to get that
  language first. Nothing in the scoring looks at track order, so the confirm warns that the new copy may have it
  second too. Same switch, confirm, cap, re-check, journal kind and undo as the two reasons above.

| Button | Where | POST | What runs (fixed argv) |
|---|---|---|---|
| Let the upgrade search replace the dub… / these N dubs… | To fix → Dubbed (each row with a file whose stored group is a real release group), of a library that isn't Read only or add-on | `/fix/replace-real` `id=` | `relabel-real --page --max=50 --file=LIB:FILE:REASON:GROUP …` (dry run), then `… --apply --understood` |
| Let the upgrade search try another copy… / other copies of these N… | To fix → Foreign-language titles with no subtitle (the same), after Search subtitles | `/fix/replace-real` `id=` | the same |
| Let the upgrade search replace the ticked… / try other copies of the ticked… (1.0.9) | the Dubbed and Foreign-language sections' bulk bar, shown when a row of the section has the row button | `/fix/replace-real` `id=` once per ticked row (up to 200 row ids, `REALLOW_FORM_MAX`) | the same, with every ticked row's files: at most 50 files a press |
| Let the upgrade search find a copy with English first… / copies with English first for these N… (1.1.2) | To fix → Audio language, a *just not first* title with a real-group file in a Managed library, and the first-tip group row when any of its titles has it (the group row's id; the service takes its members from its own To fix list, `fix_group_members`) | `/fix/replace-real` `id=` | the same, reason `not-first` |
| Let the upgrade search find copies with the language first for the ticked… (1.1.2) | the Audio language section's bulk bar, beside the legacy labels' Let the upgrade search replace the ticked…, shown when a row of the section has the row button | `/fix/replace-real` `id=` once per ticked row | the same, at most 50 files a press |

- **Off by default:** `sub_audit.low_score_real_groups` (a writer switch, `PAGE_SWITCHES`, `WRITER_SWITCH_KEYS`: Settings
  → Rules → Subtitle check → **Turn the low score for these files on…**, a red confirm with its tick box; **Turn
  off…** is one plain save; Roll back… counts it in `writers_turned_on`; an import never proposes it, `IMPORT_NEVER`).
  While it is off the rows still show the button: its confirm is the dry run, says the switch is off with a link to
  turn it on, and has no button. The service refuses the confirmed press and arrtool refuses `relabel-real --apply`
  (before it reads anything) while it is off. An agent never turns it on (AGENTS.md rule 8).
- Owner-pressed only: never a schedule, Run now, webhook, job or Keep it fixed (`relabel-real` takes `--file` only, no
  library scan); refused until a page password is set, cross-origin, for a viewer and while Report only is on
  (`REPORT_ONLY_POSTS`).
- `id` is a To fix row id (`dubbed:LIB:ID` / `subs:LIB:ID`, and from 1.1.2 `language:LIB:t:KEY:first` or the
  first-tip group's `language:-:first-tip:WHO`); the service maps it to the library and each file's id, reason and
  stored group from the report it read itself (`Service.realow_rows`: the subtitle check's, the row's `file_rows`, a
  report from before 1.0.8 has none, and the row says so; for `not-first` the import check's rows, grouped as To fix
  groups them, `language_fix_groups`). Only a stored group `realow_group_ok`
  takes (one name, `REALLOW_GROUP_RX`; never a legacy label, never `LEGACYREPLACE`, never empty). The confirm page
  carries the dry run's files back as hidden `file=` fields (each checked with `REALLOW_FILE_RX`, ending in `\Z`);
  the apply writes only files both on that list and offered by the report now. arrtool checks the same again, and
  refuses a protected (Read only), add-on or unknown library with the reason; on To fix such a row says why it has no
  button (N16).
- **Left as they are, with the reason:** relabel-replace's codes where they mean the same (a remux, a title, season or
  episode not monitored with the Monitor… next step, a Keep profile, the plan not applied: Apply the plan first,
  changed since, problem gone), plus `already-low` (the file scores at or under the low score already: the upgrade
  search replaces it as it is), `not-real` and `bazarr-unread` (the Bazarr that serves the library couldn't be read,
  so a subtitle it found since can't be ruled out). Pressed on the legacy labels' Let the upgrade search replace the
  ticked…, a *just not first* row with real-group files in a Managed library is left out with the name of its own
  button (`FIRST_TIP_OWN_BUTTON`).
- **The write:** `write_label`'s shape: `PUT /moviefile/<id>` / `/episodefile/<id>`, the arr's own record read right
  before with only `releaseGroup` changed to `LEGACYREPLACE`. No search, no rename, no delete, no blocklist. The
  version gate applies.
- **Confirm:** a danger (red) confirm. The first press runs the dry run (only reads: each file, and the arr's history
  for the release it came from, `own_grab_release`) and lists each file (title, file, library, reason and what the
  check saw, the check that listed it, release group now → after), the files left as they are with why, the cap,
  the undo, what happens later (new copies downloaded at the upgrade search's pace replace these files), and that
  nothing is deleted, moved, renamed or searched now. When the history shows the file's own grab and it isn't
  blocklisted, it says the upgrade search can grab that same release again and that To fix → Replaced with worse, or back and forth shows it if so
  (N5: nothing here blocklists it). For `no-subtitle` it says plainly that nothing in the scoring looks for
  subtitles, so the new copy may arrive without them too (N4). For `not-first` it says plainly that this downloads a
  whole new copy to get the language first, that a media server or player setting or MKVToolNix fixes it with no
  download, and that the new copy may have it second too. The tick box is *I checked the list and the warnings:
  give these N files the low score, so the upgrade search replaces them* (with the count, `realow_check`; the row and
  the bar's bulk press alike); the service refuses without it, and arrtool refuses `relabel-real --apply` without
  `--understood` before it reads anything.
- **Cap:** at most 50 files a press (`REALLOW_MAX`): the service passes no more (the rest are counted) and arrtool
  refuses more `--file`s and stops at `--max`. The bar's bulk press is the same gate with more row ids: the same cap,
  confirm, switch, re-check, journal and Undo this run…; the files past 50 are counted on the confirm ("press again
  for them after this"), and a ticked row it can't act on is listed under Left as they are with why.
- **Re-check:** the dry run and the apply each read the file again and leave it alone when its id or group differs
  from what the check saw, or its reason no longer holds (its audio, an embedded subtitle, or for `no-subtitle` an
  external one Bazarr knows now), or any condition above; the apply reads it once more right before its write.
- **Journal:** `journals/replace-real-….jsonl`, an attempt then ok / error / unknown row per file with the library, the
  file id, the title, the reason, `releaseGroup` after and before only, `kind: replace-real`; never the record.
- **Undo:** **Undo this run…** on Activity log → Undo (`undo_spec`: only `replace-real-YYYYmmdd-HHMMSS.jsonl` in the
  service's own journals folder): `relabel-real --undo JOURNAL --page` (a dry run), then `… --apply --understood` on
  the danger confirm. It puts the journal's old release group back exactly, on each file still labeled
  `LEGACYREPLACE` (a file whose label changed since, or that was replaced, is left), at most 200 files a run
  (`REALLOW_UNDO_MAX`), journaled in `replace-real-undo-….jsonl`. A file already replaced stays replaced.
- **The label is never undone or flagged** (building block 8, `tool_set_label`): group-audit never lists a
  `LEGACYREPLACE` file as "Release group stored wrong" (so no Relabel… undoes it), Relabel… (`relabel-files` and the
  page's `relabel_rows`) refuses it, repair-names skips it, relabel-groups never maps from or to it, and audit never
  counts it as mis-scored. Every rename keeps its name: rename-apply, the per-title Rename… (`act rename`: its
  preview lists it under "keeps its name" with the reason and leaves it out of `RenameFiles`), repair-quality and its
  undo, and repair-imports (`rename_keep_held`). fix-resolution-label sends no rename.

## CLI writers

Commands the owner runs (or turns on as a job) outside plan → apply. Each is a dry run without `--apply`; protect
mode refuses every one of them except where noted. Each write is journaled through `journaled_write` (or the
client's own journal): an "attempt" row before it is sent, then "ok", "error" or "unknown", each row with only the
fields written and the values before (never the full record). Which answer is "error" and which "unknown": the one
rule at the top of this file.

- **Labels** (`labels-YYYYmmdd-HHMMSS.jsonl`): `PUT /moviefile/<id>` / `/episodefile/<id>`, the arr's own record
  read just before with only `releaseGroup` changed (`write_label`), and only while the stored group is still what
  the run expected.
  - `label-files small` (older name `relabel-lo`): `LEGACY264` → `LEGACY264LO` (small x264 files), and a named group's x264 1080p non-Remux file
    the arr itself scores `Large x264 (other group)` (sized between `large264` min and max) but under `lo_gbh`
    GB/h for its runtime → `LEGACY264LO` (not a low-quality group, not a legacy label).
    `label-files high-bitrate` (older name `relabel-hq`): an x264 1080p
    non-Remux file at or above `hq_gbh` GB/h, at any size, not a low-quality group → `LEGACY264HQ`.
  - The range of both was widened in 1.1.0, with the owner's approval (backlog 22B): before, `high-bitrate` took only
    files under the Large x264 size and `small` only `LEGACY264` files. Nothing else changed: each still needs
    `features.hq_label` / `features.lo_label`, skips protected libraries and non-Standard profiles, prints a dry run
    without `--apply`, journals every write and is undone by `undo-labels`. `audit` counts both sets first.
  - Cap (the owner's call, 1.1.0): `label-files small` labels at most **50** of the Large-sized starved files a run in each
    library (`lo_label_cap` in the library's config, 1 to 500; the default is `lo_label_cap` in data/tiers.json).
    It is enforced in arrtool: the files past the cap are counted, never labeled, and the dry run and the run say
    "up to N more wait" past the cap. `LEGACY264` files and `label-files high-bitrate` have no cap, as before.
  - `relabel-replace` (`replace-label-…jsonl`): a legacy-labeled file whose first audio track isn't a wanted language
    (one is in the file), with no wanted language, or a starved `LEGACY265` file → `LEGACYREPLACE`; the page's **Let the upgrade search replace…** (see "Give files a low score
    from To fix" above for the gate, cap, journal and undo).
  - `relabel-real` (`replace-real-…jsonl`): a file with a real release group that is dubbed, or foreign-language with
    no subtitle in your language → `LEGACYREPLACE`; only the page's **Let the upgrade search replace…** on Dubbed and
    Foreign-language rows, with `sub_audit.low_score_real_groups` on (see "Give a file with a real release group a
    low score" above for the gate, cap, journal and undo).
  - `relabel-groups`: the instance's `group_relabel` map (e.g. `E` → `Wrath`), refused where any format would score
    the file differently. The one write a rename-only protected library takes (`Client._rename_write`: the body
    compared field by field, the new group one of its `group_relabel` names).
  - `label-files no-group` (older name `label-imports`): a group-less file → `LEGACY264` / `LEGACY265`;
    `label-files title-piece` (older name `label-fragments`, Sonarr): a "group" that is a
    piece of the episode title → `LEGACY26x`, or cleared on a ladder library.
  - Undo: `undo-labels JOURNAL --apply`.
- **overlay-pin** (`--apply`): writes `config/overlay.json` (`write_json_atomic`), adding only the TVDB / TMDB id
  to each overlay entry whose title (and year, at most one off) matches exactly one series or movie in the arr, found
  as `plan` finds it (`overlay_finder`); an ambiguous or unmatched entry is left as it is and listed. Only reads from the arrs (no arr write). Undo: take the ids out of
  overlay.json by hand (each entry keeps its title).
- **repair-names** (`scenenames-…jsonl`): `PUT` of one file record with only `sceneName` changed, to a name the arr's
  own `/parse` scores as the intended tier; read back. Undo: `undo-labels JOURNAL --apply`.
- **undo-labels**: puts back the `old` values of a labels, scenenames or rename journal's `PUT` rows that were
  applied ("ok", or "unknown": no answer, or a gateway's 502/503/504), never an "attempt" or "error" row; an older journal without phases row by
  row. Only a record still as the run left it changes back. Its own writes go in `undo-labels-…/journal.jsonl`.
- **rename-apply** (`rename-…jsonl`; protected libraries only with `"rename": true`):
  - `--set-format`: `PUT /config/naming/<id>`, the arr's record with only the naming keys `naming_target` sets
    changed, on the primary libraries (or `--only` / `--all-instances`). Undo: `undo-labels JOURNAL --apply`.
  - `--pilot` / `--affected` / `--every-title`: per title `POST /command` `RescanMovie` / `RescanSeries`, then
    `RenameFiles` with the file ids of the arr's own fresh `/rename` preview (also listed as `RENAME` rows, old → new
    path), less any file whose stored group is `LEGACYREPLACE` (read again from the title's files: it keeps its name). No undo: rename back with the arr. `--pilot --apply` records the title and a hash of that library's naming
    target in `state/rename-pilot.json`; `--affected --apply` and `--every-title --apply` refuse, before any write,
    in a library with no pilot under the current naming format.
  - A preset or `*_folder` key adds `movieFolderFormat` / `seriesFolderFormat` to the same `PUT`: new titles' folders.
    The season folder format is never set, and no command moves an existing folder.
- **repair-imports** (also the sweep's import repair, `sweep-repairs.jsonl`): a recent import from a tier group
  whose file lost its group gets the group (`write_label`) and a `RenameFiles` for those files. Undo of the labels:
  `undo-labels`.
- **repair-quality** (`quality-…jsonl`): a file the arr holds as Remux-1080p / Remux-2160p
  that is an encode (Radarr's import trusted the MKV's embedded title) gets the quality it should be (Bluray-<res>,
  or WEBDL / WEBRip-<res> when the release name says WEB). Detection (`remux_mislabel`) reads the files from
  `/moviefile` and `/episodefile` only, and prefers missing a file to flagging a real Remux: an x264 / x265 codec
  (an encoder library), a release group in an x265 tier or an x264 encode list, or a known release name without
  "Remux" on a file whose codec doesn't read untouched; a file with no `sceneName` and no `originalFilePath` is never
  flagged on that alone.
  - The write: `PUT /moviefile/editor {movieFileIds, quality}` (Radarr) or `PUT /episodefile/editor
    {episodeFileIds, quality}` (Sonarr), one file a call, `quality` the arr's own quality object from
    `/qualitydefinition` with the file's revision kept. The gate is in the client (`quality_editor_refusal`, checked
    in `Client._req` for every editor PUT): exactly those two keys, 1–200 ids, the quality's own keys and the
    revision's only; never a group, language, scene name or full record. Then `POST /command RenameFiles` with only
    those file ids.
  - Dry run without `--apply`: lists title, library, quality now → should, and why. Each file is read again right
    before its write and left alone when it changed since. Journal: an attempt / ok / error / unknown row per file with
    the ids, the title, the new quality and the old one, never the record.
  - Protect mode: report only. A rename-only library (`"rename": true`) is report only too, unless the owner lists
    it in `quality_repair.rename_only_libraries` (the config check refuses a managed or Read only library there):
    then its client (`Client._rename_write`) takes this one editor shape as well. The version gate applies.
  - The sweep looks for recent imports held as Remux after each batch, next to the import repair, and logs them; it
    sets them right only with `sweep.repair_quality: true` (off by default; the owner turns it on), journaled in
    `sweep-quality-YYYYmmdd.jsonl`.
  - Undo: `repair-quality --undo JOURNAL` (dry run), then `--apply`: puts back the old quality of each file still at
    the quality the run set (one changed since stays), then renames them. Its writes go in `quality-undo-…jsonl`.
    `undo-labels` leaves these rows alone and says so.
- **fix-resolution-label** (`res-label-…jsonl`): files labeled 2160p whose video is smaller get the label of the
  same source at the measured size, through repair-quality's editor shape; the page's **Set to 1080p…** (see "Set the
  quality label from To fix" above for the gate, cap, journal and undo).
- **restore BACKUP --apply --understood** (`--understood` required: the dry run was read): refused while the sweep
  holds its lock; locks the sweep (the restored state was never
  verified); takes a pre-restore backup first. It puts back the backup's custom formats (`POST`/`PUT`/`DELETE
  /customformat`), quality profiles (`PUT`, or `POST` for one deleted since), delay and release profiles, quality
  definitions (not on Sonarr 5), naming, media management and title profiles (`PUT /movie|series/editor`, live ids
  only). A backup file with an id that is not a whole number is refused. After these it reads
  the library back (reads only, waiting up to 15 s for a slow app) and says `restored and checked`, or lists what is
  not as in the backup and exits 1. It doesn't count what a restore leaves alone: profiles made since, settings the
  app's other version lacks, and sizes where Sonarr 4 and 5 keep them apart. On Sonarr 5 a release profile for any indexer
  is skipped and said (Sonarr issue 9418); `plan` refuses to save one there. Last, it monitors again what the Applies since
  that backup unmonitored ("Restore monitors again", above). Journal: `<pre-restore backup>/journal.jsonl`, bodies as summaries.
  Undo: restore the pre-restore backup.
- **The sweep** (`sweep --apply`, or the container's job): per target `POST /command` `MoviesSearch {movieIds: [one]}`,
  `SeasonSearch` or `EpisodeSearch`; a `RefreshMovie` / `RefreshSeries` for a title whose file is gone; with
  `decisions.sweep_min_tier`, `POST /release {guid, indexerId}` for the one release its own search picked (1.3.0: never the
  release that the grab history names for exactly the file it has now, or for every file of the season; when that is the best
  one, nothing is sent, also no single episodes). Journal:
  `journals/sweep-YYYYmmdd-HHMMSS.jsonl` (one per run), never the release guid. Searches have no undo.
  - **The guards** (1.1.1; they only take targets away, no new write): an x264, cf_score or cutoff target is held
    (listed, never searched) when its file is at its profile's until score (1.2.9, `until_gives_way`: but for one under the
    quality its profile wants, which goes to the cutoff lane while that lane is on, with that lane's own guards, limit and
    rests; a season only when every file under that quality is one the until score held), carries a block format, came from a
    hand-picked grab or a manual import, scores more than one tier step lower than at its grab, or is in a title that
    is mostly one compact group on a Standard profile (`hold_reasons`, read by `plan_skip`). 1.2.9: in a library with
    `sweep.hold_hdr` or `sweep.hold_lossless` true (off by default) a target, own_score's too, is held when one of its files has HDR or
    lossless sound, or the app hasn't read that yet (`held_kind`). Each but the until score
    and these two is on unless the owner sets its key false (`sweep.respect_blocked`, `respect_handpicked`, `respect_score_drift`,
    `respect_compact_collections`; an assistant never does, AGENTS.md rule 8). What they read is `GET /history/since`
    (grabbed, downloadFolderImported) and the files; the cache `state/sweep-provenance.json` and the preview's
    `state/sweep-preview.json` are local files. A held season's missing episodes are searched by id, one or two in one
    `EpisodeSearch`, never with a season search (1.1.8, `search_by_episode`). A library whose history was never read has its targets held.
    A file with the tool's own low score (`LEGACYREPLACE`) is judged without the drop the low score itself makes
    (`label_cost_reader`, 1.1.3): any other drop of that file, and every other guard, still holds it. That drop is
    worked out from the group the file had before the press (the press's journal, else the file's own name), never from
    its release's, so a file that wasn't what its release said stays held. With no group known, nothing is left out.
  - **The fix lanes** (`language`, `hdr`, `badfile`): the same search commands through `search_target`, nothing
    else (no delete, no `deleteFiles`, no blocklist, no queue change); off (`sweep.lanes.<lane>: 0`) until the owner
    sets a share, Managed and add-on libraries only (`fix_lane_targets` leaves a protected one out), and
    `sweep --preview` / `search-report` list what each would search first. A file a search can't fix is only listed,
    for the owner's own **Replace file…**. The bad-file lane's 90-day rest is `sweep-meta.json` only.
  - **Your own scores** (`own_score`, 1.2.0; arrtool_parts/own_score.py): files that score under the owner's number, in
    add-on libraries and Read only ones listed in `sweep.protected_libraries`, never a Managed one.
    - Risk: safe command, but the arr may download a release and replace the file. Confirm: red, on Schedule
      (`own_score_turning_on`, `sweep_lanes_turning_on`) and on Roll back…; never set by an import, Setup or Use recommended.
    - Endpoint: the same `POST /command` bodies through `search_target`; on a Read only library
      `Client._sweep_search_write`, unchanged. Its reads: `/config/naming`, `/customformat`, `/parse`, files and history.
    - Cap: its own searches a day (`sweep.lanes.own_score`, 0 by default) inside every other cap, rest, tag rule, quiet
      hour and guard. Without both the number and the searches a day nothing is read or sent.
    - It never searches for the same release again (`own_score_holds`): file names must keep the release group; a file
      whose release scored higher at its grab is held unless `/parse` says that release scores no more today; a file with
      no known history gets one search; a round that gained nothing rests 90 days, the second stays off until Stop
      skipping; the number must be at or under the profile's until score. A season with a held file is searched two
      episodes at a time, never whole. **Allow an upgrade…** lifts only the guards it always could.
    - Journal: the sweep's. Undo: **Undo this search run…** while a download is queued; after that only the arr's own
      Recycle Bin. Schedule: with the upgrade search, off until set.
  - **Pack first** (1.0.10, only with `sweep.skip_file_only` on; Sonarr, the `x264` and `cf_score` lanes): a season
    whose files the last audit flagged (`file-only-penalty.json`, matched by file id) are some but not all of the
    files that make it a target. The sweep reads the season's releases (`GET /release?seriesId=&seasonNumber=`, the
    arr's interactive search, one search against the caps) and grabs the best approved full-season pack (`fullSeason`
    true, its own season; by score, then the arr's order; at `decisions.sweep_min_tier` or better when that is set):
    `POST /release {guid, indexerId}` through `sweep_pack_grab`. Gate in the client: `Client._pack_grab_write`,
    exactly that method, path and two keys, the one body bound right before the send (a guid of 1 to 2,000 characters,
    an integer indexer id), a Sonarr library that isn't protected, never a page command; while it is bound nothing
    else may be sent. With no such pack, one `EpisodeSearch` with only the unflagged episodes' ids (a second search
    against the caps; also with `sweep_min_tier`, though Sonarr may then grab below it), and never a `SeasonSearch`
    (Sonarr would search each episode inside it and take the flagged one again). Every file flagged: skipped as before;
    flagged rows it can't map to the season's files or episodes: the whole season skipped, and the words say why. The
    caps (batch, `max_searches_per_hour`, `max_searches_per_day`) need room for both searches before it starts, and
    every sweep guard runs first. Right before each send it reads again that `sweep.skip_file_only` is still on in the
    config file, the audit's list still flags the same files and the season's files are the ones planned; if not,
    nothing is sent (held before the interactive search, nothing counted). Journal: the sweep's journal, a
    `pack-first` attempt row before the grab, then ok / error / unknown, with the series id and name, season, release
    title, indexer id and score, and a short hash of the guid (never the guid). `sweep --preview` and `why-not` say
    which seasons go pack first and which episodes would be searched, and never call `/release`. Undo: none, like any
    grab; the arr's own History and Blocklist. It never deletes or blocklists anything.
  - **On a protected library** (only one the owner lists in `sweep.protected_libraries`; the config check refuses a
    managed one): the missing and cutoff lanes, and own_score where the owner set a number; never x264, cf_score or a
    fix lane. `Client._sweep_search_write` lets that library's client send exactly `MoviesSearch {movieIds: [one]}`, `EpisodeSearch {episodeIds: [one or two]}` or
    `SeasonSearch {seriesId, seasonNumber}`, nothing else: no Refresh (a title whose file is gone is skipped), no
    grab, no format, profile or queue change. Its gate is the listing, a reachable arr and the version gate; `verify`
    can't vouch for formats there, so it isn't required for those libraries (a managed library in the same run still
    needs it). With every library protected and the list set, `verify` passes with nothing to check.

## Page security

- Commands are built from fixed argument lists and `shlex`-quoted. Never put user text into a shell string any other
  way, and never let a page request choose a file path.
- The optional page token (`OPTIMIZEARR_TOKEN`) is the owner's: never set, print or store it, and never turn
  `token_for` down for them (`"all"`, every page behind the login, is the default). A token shorter than
  `TOKEN_MIN` (16 characters) gets a warning on the status page.
- **Changes to apply → Discard staged changes…** (`POST /changes/discard`) throws away every staged change only with `confirmed=1`, after
  an amber confirm page that lists them; a same-origin POST without the confirm gets 400 (a bearer token alone gets 403).
  The confirm carries a digest of the list it shows (`list`): a list that changed since is shown again, nothing discarded.
  While Apply runs, until it has copied the staged files into place, Discard and an Unstage of a change it applies are
  refused (`APPLY_HOLDS_STAGED`): that change goes live anyway. During the config check after the copy both work: what
  was applied stays live. While Apply only waits, Discard works and Apply then refuses.
- **"A person pressed this" (Fetch Metadata, 1.1.0).** A confirmed POST is one whose form carries `confirmed=1` or
  `understood=1` (a danger tick box). Where the browser sends Fetch Metadata
  (`Sec-Fetch-*`: HTTPS and localhost; plain HTTP on a LAN address gets none), `_press_gate` in `_post` judges it
  before its handler runs: it must be `Sec-Fetch-Mode: navigate` with `Sec-Fetch-User: ?1` (a form a person submitted
  with a click or a key press), and `Sec-Fetch-Site`, when sent, `same-origin` (as `_same_origin()` already asks).
  Page script can't set these headers, so a `fetch()` or a script's `form.submit()` can't confirm by itself.
  `service.fetch_metadata_gate` decides what a POST that fails gets: `"report"` (the default: Safari sends
  no `Sec-Fetch-User`, so `"enforce"` refuses every confirm opened in it) writes one line in the service log (the path and the header values, nothing from the
  form) and lets it go on; `"enforce"` answers 403 and sends nothing. A request with no Fetch Metadata at all (plain
  HTTP, curl, an older browser) and a press that passes are never read ahead and behave exactly as before. Import's
  **Read the file** (multipart, no confirm) is left out. It is a security setting, not a writer switch: never turn
  it from `"enforce"` back to `"report"` to get a request through, and never widen what passes.
- **Page script and `JS_POSTS` (1.1.0).** Pages may load first-party script from `ui/js` (CONTRIBUTING.md, "Page
  script"). Two fixed CSPs in service (`service_parts/01_helpers.py`): `CSP_SCRIPT` (`script-src 'self'`, `connect-src 'self'`, `object-src
  'none'`, Trusted Types `'none'`; no `unsafe-inline`, `unsafe-eval`, nonce or host) only on a page whose head has
  the page script's tag, and `CSP` (no script source) on everything else. A confirm page, the login, the setup code,
  a secret shown once, any page with a `confirmed`, `understood`, setup-code or password field, and (1.1.0, decision
  6) the page with the support bundle's form (About) load no script (`page_script`, `NO_SCRIPT_RX`).
  - `JS_POSTS` (a frozenset in `service_parts/19_ui_extras.py`, repeated in `ui/js/lib/net.mjs`) is the only list of POST routes script
    may call. Each route in it, what script may send there and the owner's approval: [What page script may send](#what-page-script-may-send),
    below. A test checks it never meets Apply, `/act`, a delete, quarantine, queue removal, a Settings
    or config save, an import, a writer switch, a danger confirm, `/login` or `/logout`.
  - **The one app write: Search now** (`/act/search-now`, `SEARCH_NOW_POST`), approved by the owner on 2026-12-18
    (decision 8). It takes only Search now of one title, one season or one episode in one library: `do=search`,
    `instance`, `item` (one id), `title`, `back` and at most one `season` (a number); or `do=episode-search` with
    the same and one `episode` id instead of a season; each field once (`search_now_refusal`); no release or anything
    else. It answers
    only the page script (a request without `X-Optimizearr-Fetch: 1` gets a 404: a person's form and an API client
    use `/act`). After that it is `/act`'s own code (`Handler._act_post`): same origin, the login, a page password,
    Report only, `Service.act_args`, `ACT_EVERY`, `ACT_BURST`, `ACT_AT_ONCE`, `act --do=search` (or
    `--do=episode-search`) as a subprocess and
    its journal. `JS_APP_WRITES` names it, and a test fails if any other `JS_POSTS` route reaches an app (and one
    if script may start a job that writes, `detect-deletions` included).
  - `_script_gate` in `_post`, right after the route check: a request `script_sent` says script sent (the
    `X-Optimizearr-Fetch` header, or `Sec-Fetch-Mode` other than `navigate`) gets a 403 on any route outside
    `JS_POSTS`, and on a `JS_POSTS` route unless it carries `X-Optimizearr-Fetch: 1`. This holds in every
    `fetch_metadata_gate` mode: no form a person submits is ever anything but a navigation.
  - `_press_gate` refuses a script-sent request whose form carries `confirmed=1` or `understood=1` (403, every mode,
    `JS_POSTS` routes included): script never confirms. "Script-sent" means the request carries the page script's
    `X-Optimizearr-Fetch` header, or the browser's Fetch Metadata says it is not a navigation. On plain HTTP the
    browser sends no Fetch Metadata, so a script that leaves the header off looks like a person's form to this gate.
    There the guard is `CSP_SCRIPT` (only the page's own first-party script can run, and no page that carries a
    confirm loads script), not Fetch Metadata.
  - `_script_shape_gate`, after the login: a script's request to a `JS_POSTS` route must also fit that route's
    in-place shape (`script_form_refusal`): one To fix row's Hide or Show again, a review card's Hide or Setup's
    "No thanks" (not "No private trackers"), Hide selected for 30 days or for good, Run now of a `RUN_NOW` job or
    Run all and Check again (checks that only read), Up, Down and Place (not add, change, remove or the preset), one
    staged move, one format's choice, Keep all or Use the recommendations, a Decision without Setup's "then
    Run plan", Stage selected as Keep or Efficient, and Search now of one title, one season or one episode. A
    field sent twice is refused, but on the two bulk bars (their ticked rows). The form may be at most 8 KiB, or the bulk handler's own limit. Anything
    else gets a 403 and nothing is done. The same function marks the forms the page script takes over (`data-inplace`, `inplace_forms`), so every
    other form on those routes stays a page load. A script's request gets JSON (`{"ok", "message" or "error"}`, and
    for Hide the same Undo the page offers), never a redirect; every gate, cap, re-check and journal is unchanged.
  - **The confirm dialog** (`service.confirm_dialog`, off by default; a page setting, not a writer switch). The
    config check refuses it unless `service.fetch_metadata_gate` is `"enforce"`, and the page shows it only then:
    script on the parent page can reach a same-origin frame, and only enforce refuses a confirm no person pressed.
    With it on, a page opened over a secure origin (the browser sent Fetch Metadata; the script also checks
    `window.isSecureContext`) carries `<meta name=confirm-dialog content=on>`, `CSP_SCRIPT` plus `frame-src 'self'`,
    and `data-dialog` on each `/act` form that opens a confirm (`CONFIRM_ACTS`). The person's own press posts that
    form into a same-origin `<iframe>` in a `<dialog>`; script only names the frame as the form's target for that
    press. The confirm page the server answers is built and checked as always and loads no script. Only that answer
    (a confirm page, `Sec-Fetch-Dest: iframe`, `Sec-Fetch-Site: same-origin`) is framed: `frame-ancestors 'self'` and
    `X-Frame-Options: SAMEORIGIN`, with `target=_top` on its forms and links, so its button is a top-level
    navigation a person presses and `_press_gate` judges it as any other. A press the frame posts whose answer is
    not a confirm (the login has ended, Report only, safe mode, too many presses, a refusal) gets, instead of that
    answer, a small fixed page (`framed_away_html`: no script, no form, framed the same way) that says what happened
    and "Nothing was done", with one link that opens in the whole tab; `/login` itself is never framed. Every other
    reply keeps `frame-ancestors 'none'` and `DENY`. Script never reads, parses or writes the confirm's HTML. Plain
    HTTP and script off: the full confirm page, as before.
  - Never add a route with a confirm page, or any other write to an app, a client, a media server, a file or the config,
    to `JS_POSTS`. Only a command that is already one click may join, one at a time, in a reviewed change (AGENTS.md,
    "Page script"), and it gets its row in [What page script may send](#what-page-script-may-send). Never relax `CSP_SCRIPT`; never give a confirm, login or secret page a script.
- **Big confirms need their confirm page (1.1.0, the owner's decision 2).** Apply (`POST /changes/apply`), a
  Settings save with a danger tick box (`POST /settings/config` with `understood=1`: it turns a writer or quarantine
  on, turns Report only off, stops waiting for a check, switches to Static, or adds a Read only library to a
  protect-mode exception), Remove a saved key (`POST /settings/remove`), the viewer token and password (`POST
  /settings/viewer`) and a webhook's Rotate… and Remove… (`POST /settings/webhook`, `action=rotate` or `remove`) go
  through only with the single-use token their confirm page carries (`ctok`, `ConfirmTokens`, `Handler._ctok`):
  - made when the confirm page is drawn, bound to the login it was drawn for (a digest of the session cookie, header
    token or ForwardAuth user; the address on a page with no login), the route, and the exact fields the page
    confirms (`confirm_fields_digest`: every field but `confirmed`, the danger tick, the token and the Viewer
    password's two boxes typed on the page; an empty field and none read the same);
  - good once (a token shown is used up whatever the answer), for `CONFIRM_TOKEN_TTL` (10 minutes); at most
    `CONFIRM_TOKEN_KEEP` kept, the oldest dropped first;
  - in memory only: never in a file, a log, the journal, a flash or a redirect (each handler takes it out of the form
    first); a restart forgets them, and the page's button makes a new one;
  - without a good one, a browser (`Accept: text/html`) gets the confirm page again, with a new token, and nothing is
    changed; any other client gets a 403 (`CONFIRM_TOKEN_REFUSAL`). A client that sends no `confirmed` is told to open
    the confirm page first (`CONFIRM_PAGE_FIRST`, 400), never "add confirmed=1".
  - the same form again from the same browser login (a double click: `Handler._pressed_again`, `FirstPress`, 1.1.3)
    goes to the page its first press went to. It never reaches the handler, so nothing runs twice; the token stays
    good for one press. Only where the first press sent the browser is kept, in memory, under a keyed digest; an
    answer that was a page of its own (a secret shown once) is never kept, and a refusal counts for `PRESS_AGAIN`
    (5 seconds) only.
  Every other check is unchanged and runs as before, the danger tick box first. A person pressing the buttons sees no
  difference. Never accept `confirmed=1` alone on these again, never write a token anywhere, and never widen what a
  token is good for.
- **One-step confirms (kept).** These POSTs still answer a client that doesn't ask for HTML ("add confirmed=1 to …")
  instead of showing the confirm page, so a logged-in script (session cookie and the page's own `Origin`; never a
  bearer token) can send `confirmed=1` in one step: the owner kept them in 1.1.0 (decision 2). Each keeps its own
  checks either way: the model check, the stamp, the tick box for its danger cases, the journal. Listed so a change
  to any of them is a reviewed one:
  - `POST /settings/config`, Settings saves (`_settings_post`) without a danger tick box: `confirmed=1`.
  - `POST /settings/config`, `section=stop_checking` and `stop_checking_undo` (`_stop_checking_post`, Apps → Stop
    checking…): `confirmed=1`; it takes an archived library out of the config, with a backup to put it back.
  - `POST /wizard`, `go=save` (the setup wizard's last step): `confirmed=1`; the wizard's config save.
  - `POST /settings/rollback`, `/settings/rollback-moves`, `/settings/notify-mute` (`_ops_post`'s confirm):
    `confirmed=1`; Roll back… a config backup or rank moves, Mute… an alert.
  - `POST /settings/rollback` when the backup turns a writer back on: `confirmed=1` and `understood=1`.
  - `POST /changes/custom-tier` (the Ladder → Your own ranks: add, change, remove): `confirmed=1`; it only stages.
  - `POST /changes/discard` (Discard staged changes…): `confirmed=1`; a client without HTML gets 400 until it sends it.
  A browser sends Fetch Metadata on all of them over HTTPS and localhost, so the gate above covers a browser there;
  a non-browser client sends none and is judged only by the login, the Origin check and the endpoint's own checks.
- **What if's limit (1.1.0, decision 10).** `GET /api/what-if` (the Ladder's Groups tab's live preview) runs at most one at a
  time and `WHATIF_PER_MINUTE` (30) in any minute for each login session (`SessionLimit`, in memory, keyed as the
  confirm tokens are); past it a 429 with a small JSON body (`{"ok": false, "busy": true, "error": …}`) and
  `Retry-After`. The preview sends one at a time, at most one every 2.5 s, and says "Busy, try again in a moment."
  if it meets the limit anyway (two tabs). The What if page itself (`/what-if`, no script) has no limit of its own.
  Both run at most `WHATIF_AT_ONCE` (1) for the whole page (1.1.3): each answer comes from one `arrtool what-if --out`
  process (offline, only reads, a fixed argument list, stopped after `WHATIF_LIMIT_S`; never the lookup worker), a
  request waits `WHATIF_WAIT_S` for its turn, and past that it says it is busy (a 503 page, or the 429).
- **Connection limits** (service; never raise them to get a slow client through): `MAX_CONNECTIONS = 64`
  requests at once (past it a quick 503), `PER_ADDRESS = 16` of them from one address, `HEALTH_RESERVE = 4` extra
  slots that answer only `/healthz`, and a client gets `HEADER_DEADLINE = 20` seconds for its request line and headers
  and `BODY_DEADLINE = 20` seconds for a POST body, in all (the 30 s socket timeout is per read).
- **The login choice (1.1.5)**: a choice is a password, `OPTIMIZEARR_TOKEN` or No login on this network
  (`Service.login_choice`: `"password"`, `"token"`, `"open"` or None). With none, the page is locked: `Handler._lock`
  runs once at the top of `_get` and once at the top of `_post`, before any route. A GET of a page goes to the choice
  page (`/settings/login-choice`: bare, no script), every other GET and every POST but the two below gets a 401. Open:
  `/healthz`, the stylesheet, the font, the icons and the logo (`LOCKED_FILES`, `LOCKED_ICON_RX`); webhooks keep their
  own secret, and scheduled jobs run as configured. Never add a route above the lock, and never one to that list that
  shows anything of the install. An unreadable `secrets.json` reads as `"password"`: locked.
  The one exception is `GET /version` (1.3.0, the owner's request): it is answered above the lock and without a login,
  with only `{"version": …}` (`arrtool.VERSION`), and only for a request `Handler._direct` accepts. Every other request
  for it gets exactly what an unknown address gets. Never put anything else in it, and never give it a health slot.
- **Error answers without a login are plain (1.3.0)**: words only, never the page frame, and a button that doesn't exist
  answers as one that does (`Handler._let_in`; any doubt is a no). The login page and the
  choice page say nothing of the settings. Never answer with `page()` before the login is checked, but for those two.
- **No login on this network (1.1.5)**: `POST /settings/login-choice`, exactly `code`, `choice=open` and `understood=1`,
  each once. Same-origin form only, never script (not in `JS_POSTS`), never a bearer token.
  - Changes one entry in `secrets.json` (`login: {"choice": "open", "at": …}`). No app, no config.
  - Risk: a page security setting. Only the owner presses it; an agent never does, and never writes the entry.
  - Confirm: the tick on the same page and the one-time setup code. A wrong code costs what a wrong password costs
    (`_source_check`). Refused while a password or the token is set, and from any connection `Handler._direct` refuses.
  - Journal: one line in the service log, "no login on this network was chosen" (never the code).
  - Undo: set a password on Settings → Login (a new setup code). That removes the entry.
  - On a schedule: never.
  - It opens what a page without a password always allowed (read, stage and discard, hide a row or a recommendation, Check my setup again,
    Check again on a problem, Stop upgrade search,
    Run now of the jobs that only read, less `RUN_NOW_LOGIN`) and no more: every gate here that needs a password or
    token still refuses. It counts only for a request `Handler._direct`
    accepts: a TCP peer in `OPEN_NETS` that is no listed `trusted_proxy`, no proxy header (`OPEN_PROXY_RX`, by name, an
    empty value counts), no header line Python can't read, and no public IP address in `Host`. Never widen these.
  - Its limit: `Host` is the caller's own word. A caller Docker shows as its gateway (Docker Desktop, OrbStack,
    rootless Docker) counts as home once it writes a home address there. Refusing the gateway would lock out every
    caller where Docker shows them all that way, so the pages say it instead (`NOT_SEEN_WORDS`).
- **Password for me, home can look (1.2.4, the owner's choice; off until they turn it on)**: `POST /settings/home-look`,
  exactly `on=1` or `on=0`. The owner's login, same-origin form only, never script, never a bearer token.
  - Changes one entry in `secrets.json` (`home_look: {"on": true, "at": …}`). No app, no config.
  - Risk: a page security setting. Only the owner presses it; an agent never does, and never writes the entry.
  - Confirm: turning it on takes the red confirm page, its tick (`understood=1`) and that page's own single-use token.
    Turning it off takes none. Refused with no password or token set, with `token_for` `"post"`, and where
    `home_never` says it can't work.
  - Journal: one line in the service log each time. Undo: **Turn it off**. On a schedule: never.
  - What it opens: a GET or HEAD with no login, from home, is answered as a viewer's (`Handler._role`), never more.
    Settings, and every POST but `/ui/width` and `/ui/theme`, ask for the login. Never let it reach anything a viewer
    can't.
  - Who counts as home (`Handler._home_no`): what `_direct` accepts, less every address that can stand for somebody
    else: any gateway in the route table, the first address of an attached network, any address ending in .1 or .254
    (the router's: a bridge container can't ask for it), loopback, the server's own address, `192.168.65.0/24`,
    `192.168.127.0/24`, and IPv6. Also refused: `HOME_PROXY_RX`'s headers, HTTP/1.0, `Connection: close`, and a page
    opened by a name that isn't a home name, also one in `allowed_hosts`. Nobody is home on Docker Desktop, OrbStack, WSL, rootless Docker or
    Podman, Kubernetes, or where the route can't be read (`home_never`). Every doubt it sees is the login page: never loosen it.
  - Off by itself: safe mode, no login set, `secrets.json` unreadable. A new first password and No login on this network
    remove the entry.
- **Names of people who requested something (1.2.4)** show only to the owner's login (`Handler._owner`): never to a
  viewer, a home reader, an open page or No login on this network, and never in a log or an alert (`no_names`). A new
  page or export that could carry one leaves it out unless `_owner` is true.
- **First password**: `POST /settings/password` while the page has no login needs the one-time setup code
  (`setup-code.txt` in the state folder, 0600, printed to the container log at every start until a login choice exists,
  never to service.log, the status API or the support bundle; compared with `compare_digest`, deleted once used). An
  agent never reads it or types it: setting the password is the owner's.
- **Viewer login** : a viewer token (a header, for Homepage, Uptime Kuma,
  Prometheus) and an optional viewer password (a `/login` for people), made, rotated and removed on Settings → Login
  (`POST /settings/viewer`: the owner's login, same origin, never a bearer token, a confirm page each time, and from
  1.1.0 only with that page's own single-use token).
  `secrets.json` keeps the token's SHA-256 and the password's PBKDF2 hash (as the page password); the token is shown
  once, registered as a secret so no log shows it, compared in constant time, and never in the support bundle. Its
  last-used day (1.3.0) is in `service.json`, written once a day: never an address or a page. A
  viewer reads every page and API except Settings; every POST it sends gets 403 (its own Log out only clears its
  cookie), except `/ui/width` and `/ui/theme`, which change only that browser's own cookie, and its pages leave out every POST form and form-bound tick box (`viewer_html`). Never let a viewer
  write, never give it Settings, and never make the viewer password the owner's. The owner's login is unchanged.
- **ForwardAuth (`service.trusted_proxy`)** is the owner's to set. It trusts the user header only from a TCP peer
  inside its CIDRs: never widen them past the proxy's own address (`/32`, IPv6 `/128`; not its Docker network, whose
  gateway and other containers would be inside it), never trust `X-Forwarded-For` or any other forwarded header for
  it, never add a header the browser can set, and never let it skip Apply's confirm page. It is a login, not a
  replacement for the page password. `"header": null` lists a proxy that logs nobody in (Cloudflare Tunnel, plain
  nginx): it is then trusted only for `X-Forwarded-For` and `X-Forwarded-Proto`, never as a login.
- **Storage page** (`/storage`) only reads: storage-audit's file list (`storage-files.json.gz`, written by
  the same job that only reads from the reads it already makes), integrity-scan's report and a listing of the quarantine
  folders. Its buttons are existing ones: Stage: Efficient (pending overlay.json only), **Delete this copy…** (the
  confirmed single-file `delete-file`, `after=unmonitor`, its usual confirm page) and Empty expired… (above).
  storage-audit also keeps dated copies of that list in `state/storage-copies`. `keep_storage_copy` is the only code that
  removes one. The download and the comparison with the current list (`/storage/copy`) are for the admin role only: never open
  them to the viewer, and never give the comparison a search button.
  **Free up space** (`?view=space`, `space_steps`) adds up saved reports and lists the quarantine. Its one button is **Delete this
  copy…** (1.3.0; approved by the owner on 2026-12-29) on a movie of its list of 4K copies nobody played: Copies' own form
  (`delete_copy_form`), one file a press, with every check and the red confirm. It is there only when the file list has that very
  file and the HD copy could be checked on the disk. Never give the page another button, a tick box, a bulk form or one for a
  series. A 4K copy gets on its list only when nothing speaks against it (`_uhd_doubt`): never let a doubt pass.
- **Undo an apply** (`/backups`, Changes to apply's third tab) only reads, apart from **Restore…** (its own gate, above): it lists and diffs arrtool's backups
  and prints the restore dry run. Never add another restore button or endpoint.
- **All undos** (`/undo`, `UNDO_LIST_PATH`, 1.1.2, the owner's decision 13 of 2026-12-21) only reads: one list, newest
  first, of every undo the app offers, each row saying what it undoes and when, with that undo's existing button (its
  first press opens its own confirm page; nothing on the list confirms): an Apply's or a Restore's **Undo this
  Apply…** / **Undo this Restore…** (the Restore… form above, one library a button, for the backup it took first),
  **Undo this run…** of a run journal (`/undo/run`, the journal-undo gate below; a run whose undo runs only on the
  server shows its command, a run with no undo says "No undo" and why), the Apps fix buttons' **Undo…** (Apps →
  Changed from this page: the same `/act` or config form), To fix's **Undo…** of a torrent
  client change and **Move back…** of a quarantine move (`qbit-undo`, `quarantine-undo`),
  and each config backup's **Roll back…** (`/settings/rollback`, off while Changes holds staged edits). The page
  buttons' own day journals (`actions-*`) are listed by press, not as runs. It adds no write and no gate. From 1.3.0
  every button carries the list as its way back (`UNDO_BACKS`: `/undo`, or with its Type filter; nothing else is
  accepted), so Cancel and a refusal return to it. **Undo this Apply…** is also on the Apply's card on Changes (Applied and checked) and on the Apply result in
  step 3: the same Restore… form for the backup that Apply took first (`apply_undo_line`); an Apply of two libraries
  or more gets one button that opens the library picker (Restore and rename from the page, above). An upgrade search
  run (`sweep-YYYYmmdd-HHMMSS.jsonl`, `SWEEP_RUN_JOURNAL_RX`) has no undo, and the list says so with no button and no
  command (1.1.2, live review core-19): its journal holds only searches, refreshes and grabs, which can't be taken back
  and which `undo-labels` never reads (it puts back only PUT rows with an old value). The search's import repairs
  (`sweep-repairs-…`, `undo-labels`) and quality fixes (`sweep-quality-…`, `repair-quality --undo`) keep their
  undo. The old entry points link here: Undo an apply's **All undos**, Activity log → Undo, and the "Every
  undo in one list" line (`ALL_UNDOS`) on Leaving Soon and the media server cards.
- **Support bundle** (`POST /settings/bundle`): a logged-in, same-origin POST that never reads `secrets.json`, never holds a key, token or
  password hash, and leaves library titles out unless the owner ticks the box. Never send a bundle anywhere yourself.
- **Back URLs**: `act_back` accepts only allowed pages, `/title?lib=..&id=..`, `/fix/review?area=..&i=..` and a
  `#r-<id>` fragment matching `ROW_FRAG_RX` on an allowed path. The regexes end in `\Z` (never `$`, which lets a
  trailing newline through).
- **`GET /img/<lib>/<id>.jpg`** serves only `state/posters/<lib>/<id>.jpg` for a library in the config and a
  digits-only id, a regular file (not a link) under that folder, at most 2 MiB, starting with JPEG, PNG or WebP bytes (served with that type). No
  path from the request, no other types, CSP `img-src 'self'` unchanged.
- Pages that only read and need an arr run arrtool subprocesses: `arrtool.py explain`, `arrtool.py title-info` (the
  Title page `/title?lib=&id=`, with `write_block` set, under the Explain lock; the library a Radarr/Sonarr in the
  config and the id a plain positive integer; it also caches posters), `arrtool.py wanted`, `arrtool.py now-playing`,
  and the `posters` and `backup-check` jobs. From 1.1.2 (owner-approved 2026-12-21) explain, title-info, why-not and a
  library's wanted read go to one long-lived `arrtool.py lookup-worker` subprocess instead (`LookupWorker` in the
  service, `lookup_worker` in arrtool): a fixed argument list, the service's folder, no shell. It answers only
  `LOOKUP_WORKER_CMDS` (those four), each request a JSON object of fixed, checked fields (a library in the config, a
  plain id, a title with no control character, a season, a page, a sort); any other command, field or shape is
  refused and never run, and nothing in a request is parsed as a command line. Each request builds the Model, the
  saved keys and the connection afresh, from the environment the worker started with, and answers with that run's
  exit code, stdout and stderr, which the page reads exactly as the one-shot run's. It writes nothing a one-shot
  lookup doesn't (title-info's poster cache). The page starts a new one after a change to the config, the overlay,
  `secrets.json`, the rank moves, the tier data or arrtool's code, after 500 requests and after 10 minutes without one
  (it also ends by itself then, and when its stdin closes); one lookup uses it at a time (another read runs one-shot).
  A lookup it can't answer runs one-shot; one past the time limit ends it. Its stderr goes to the service log,
  redacted. `service.lookup_worker: false` (not a writer switch) runs every lookup one-shot. Never add a command to
  `LOOKUP_WORKER_CMDS`. **Ranks** (`/tiers`) and **Review one by one** (`/fix/review`) only
  read; their buttons are the existing commands and staging. Now playing keeps titles and a user count only; the backup check reads a temp copy of the backup's
  database (`PRAGMA integrity_check`), never config.xml.
- The optional Cloudflare cache (`cfcache.py`, port 8191) forwards Prowlarr's solver requests. Don't publish that
  port through a tunnel or reverse proxy, and don't point anything but Prowlarr at it.

### What page script may send

The one list of the routes in `JS_POSTS` and of the owner's approval of each. AGENTS.md ("Page script") has the rule for a
new one, and CONTRIBUTING.md how to write the script; both link here and keep no list of their own. A route joins only in a
reviewed change with its own row here, and a test compares the rows with the code.

None of these sends `confirmed` or `understood`, and script never sends any other form on them (`script_form_refusal`). "Staged"
means a change in the pending files: nothing is sent until plan → Apply. Two dates: the first approval, then the one that widened it. "Date not
recorded": script already sent this before the table was made, and no record names the day it was approved.

| Route | What script may send there | Reaches | Approved |
|---|---|---|---|
| `/ui/width` | The page width | A cookie | 2026-12-17 |
| `/ui/theme` | The header's theme | A cookie | 2026-12-18 |
| `/fix/ignore` | Hide and Show again of one row on To fix; a review card's Hide; Setup's "No thanks" | This tool's own state | 2026-12-17, 2026-12-18 |
| `/fix/ignore-bulk` | Hide selected; with `days=show` (1.3.0) Show the ticked again, or the Undo of a Hide selected (a well-formed `undo=`) | This tool's own state | 2026-12-18; Show the ticked again and the Undo of a Hide selected: 2026-12-30 |
| `/status/hide-setup` | Hide on Setup's banner | This tool's own state | 2026-12-18 |
| `/jobs/run` | Run now, Run all and Check again, only of checks that only read (`recheck_ok_job`): never `detect-deletions` or a writer | A read-only job | 2026-12-17, 2026-12-18 |
| `/api/stop-sweep` | Stop upgrade search | This tool's own state | 2026-12-17 |
| `/changes/custom-tier` | Up, Down and Place of one of your own ranks | Staged | 2026-12-17, 2026-12-18 |
| `/changes/legacy` | Up, Down and Place of a legacy label | Staged | 2026-12-17; Place: 2026-12-30 |
| `/changes/legacy-step` | One place up or down for a legacy label | Staged | 2026-12-18 |
| `/changes/rank-place` | Up, Down and Place of one x265 rank in one library (`RANK_PLACE_POST`) | Staged | 2026-12-21 |
| `/changes/move` | One group's move | Staged | 2026-12-17 |
| `/changes/format-choice` | One format's choice, Keep all formats, Use the recommendations | Staged | 2026-12-17, 2026-12-18 |
| `/changes/overlay` | The style of one title | Staged | 2026-12-17 |
| `/changes/overlay-bulk` | Stage selected as Keep, Efficient, Standard or one of your styles | Staged | 2026-12-18; Standard and your styles: 2026-12-30 |
| `/changes/score` | One score | Staged | 2026-12-18 |
| `/changes/decision` | One decision, without Setup's "then Run plan" | Staged | 2026-12-18 |
| `/changes/remove` | Unstage of one staged change (`UNSTAGE_POST`), always with its digest | Staged | 2026-12-21 |
| `/act/search-now` | Search now of one title, one season or one episode in one library (`SEARCH_NOW_POST`) | **Radarr or Sonarr** | 2026-12-18 |

- **Never in the list:** `/act` itself; the Ladder's group move (`/changes/rank-order`), which stays a form the owner submits
  after its preview; Grab; a command that has a confirm page; and any other write to an app, a client, a media server, a file or
  the config.
- **Search now** is the one app write (above, "The one app write"). `JS_APP_WRITES` names it.
- **Unstage** takes a change out of the pending files: nothing reaches an arr, a client or the config. Script's form must
  carry the digest of the change the page showed (`unstage_refusal`); the handler refuses it when the staged list changed since
  (`UNSTAGE_MOVED`), and the page shows that refusal on the row. Without script it is the same form post as before. The ranks one
  Ladder move shifts are one row and are unstaged together (`staged_rows`, `linked_edits`; the digest covers the whole move).
