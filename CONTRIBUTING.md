# Contributing

Thanks for helping. Bug reports, wrong-tier reports and pull requests are all welcome.

## Rules for code

The rules every change follows, whether a person or an AI assistant writes it, live in one place:
[AGENTS.md](AGENTS.md), under "Page writes" and "Working on the code", and [docs/write-gates.md](docs/write-gates.md)
for every write the tool makes. Read AGENTS.md before you write code, and of write-gates.md the top part and the
sections your change touches: all of it when a gate, a journal or page security changes. The short version: no outside
Python package without the maintainer's yes, Python 3.14 as the floor, Settings, every write, every confirm and the
login work with JavaScript off, every write behind its own exact-shape gate, fail closed, and tests with every change.

### arrtool's files

arrtool is one module kept in several files (1.1.0):
- `arrtool.py` holds the imports, `VERSION`, the loader and `run_script`. Owners still run `python3 arrtool.py`.
- `arrtool_parts/*.py` hold the code, one file an area. `gates.py` holds the arr client's write gate, the version
  gate, protect mode's refusals, Report only (the page's Pause all changes) and the journal.
- Each part runs in arrtool's own namespace, in the order of `PARTS`. So `arrtool.X` and
  `mock.patch("arrtool.X")` reach every call, as before.
- A new part goes in `PARTS`. Code that runs at load time must come after the names it uses.
- `PARTS_SHA256` (in arrtool.py) is the checksum of the parts. **Never set it by hand or in an ordinary change.** A git
  checkout works it out at start and uses that number in a plan's fingerprint and the results' revision, so a plan
  made before you edited a part is still refused. An installed copy has no `.git` (the image, a downloaded release)
  and refuses to start when the number doesn't match its parts. `tools/release.py` sets it at a release (Versions,
  below), and CI sets it in its own checkout right before it builds an image. For a copy you made without `.git`
  (`git archive`, a Docker build of your own between releases), run `python3 tools/release.py --parts` in it.
- A test that reads arrtool's source reads `_testenv.arrtool_source()`, every file joined, never the top file alone.

### Where the service's code lives

service.py is still the one module (`import service`, `service.X`, `mock.patch("service.X")`), but its code is in
`service_parts/`, one file per area of the page, which service.py runs in order into its own namespace (the
`_load_part` lines). So:

- New code goes in the part for its area, never in service.py itself (a test checks).
- A part may use any name service.py or another part defines. ruff checks each file alone, so it skips undefined
  names and unused imports on these files; `tests/test_service_parts.py` checks both across the whole module.
- A test that reads the service's source reads `_testenv.service_source()` (or `service_files()`, `source_text()`,
  `getsource()`), never service.py alone.
- A new part is a new `_load_part` line; the image copies and compiles `service_parts/` as it is.

## Running the tests

```bash
python3 tools/run_tests.py --jobs 3     # 3 processes side by side; one can take 1 GB, so not beside other heavy work
python3 -m unittest discover -s tests   # the same tests in one process
```

The suite is offline: fake arrs, no network. In one process it takes about 25 minutes. Every test module imports
`tests/_testenv.py`, which starts each test clean (known secrets, environment, page hooks) and stops the run with a
traceback if one test hangs; build clients that must never send with its `offline_client()`, and start test servers
with its `serve()`. Run one class or test while you work:

```bash
python3 -m unittest tests.test_display -v
```

`tests/test_random_apply_restore.py` makes random setups in memory, applies them, changes them by hand and restores them.
The suite runs 48 of them, always the same. A change to plan, apply, restore or the owners file deserves more, with seeds
the suite doesn't use (a second of work each):

```bash
python3 tests/test_random_apply_restore.py 9000 300
```

A change to a download-client reader or writer also needs the opt-in live tests against real clients in Docker
(`OPTIMIZEARR_LIVE=1`; see [docs/download-clients.md](docs/download-clients.md#live-tests)).

CI runs the suite on Python 3.14 twice, the second time with `OPTIMIZEARR_STATE_DB=1` (the state database on,
as an owner's container runs it), each leg in 4 shards of 3 lanes side by side (`tools/run_tests.py`; `tools/test_shards.py` splits
them by `tests/shard_times.json`; a module the file doesn't list still runs, weighed at the median). A final job fails
unless every module in tests/ is in exactly one lane and every shard passed. Refresh the timings after a big change
in the suite: each module on its own, at most two at once. It also checks the page script (below), lints and renders
the Helm chart, and builds the image for amd64 and arm64 on every run, then starts it with no network (every module
imports, a page renders, both entry points answer `--help`). Main publishes the image only after all of that passes.

- **ruff and the page script's checks run first**: an error there stops the run before the test shards start.
- **Main skips the test shards when the pull request already ran them on the same files.** A pull request run that
  passes everything ends with a job named `tested tree <hash>`. After the merge, the `plan` job
  (`tools/ci_tree_proof.py`) skips the shards only when the merged commit's git tree has that very hash, the run was
  of the merged branch's last commit in this repository, and it is at most 7 days old. Anything else, or no answer
  from GitHub, runs every test. A squash merge always runs them. The other checks and the image build always run. To
  test main in full anyway, run the workflow by hand (Actions → image → Run workflow).
- **A flaky test on main** (it fails there and passes on the same files elsewhere): use **Re-run failed jobs** on that
  run. It repeats only the failed shard, then publishes, with no new commit. Then fix the flake: a test that fails
  now and then hides real failures.

### Regression corpus

Regression corpus: `python3 tools/import_corpus.py trash` refreshes `tests/corpus/trash.json` (TRaSH's own test names, MIT). `python3 tools/import_corpus.py dictionarry` fetches Dictionarry's into `tests/corpus/local/`, which is gitignored and never shipped (that repo has no license file); `tests/test_corpus.py` uses it when present. Intended differences are in `tests/corpus/allow.json`.

## Page script

From 1.1.0 most pages load a little JavaScript. Settings, every write, every confirm and the login must still work
without it: the server builds those pages, and every action is still a link or a form. A tool that only shows, sorts,
filters, compares or draws may need script. Confirm, login and secret pages load none.

**Where it lives**
- First-party modules are in `ui/js` (`app.mjs` is the entry; the rest under `lib/`). Plain ES modules with JSDoc
  types and `// @ts-check` on the first line. No build step today. The service joins them when it starts: a page loads
  one file, every module in a block of its own, without the comments that stand on lines of their own (`js_joined`). It
  reads `import "./x.mjs"`, `import { a, b as c }`, and `export` before a function, a class or one `const`. Any other
  form, or two modules that import each other, and the browser loads the files as they are (a test fails). A build step
  may be proposed only with a comparison on a real page (AGENTS.md, "Page script").
- service serves only the files named in `JS_FILES`, at `/ui/js/<hash>/<name>`, cached for a year. A new module
  goes in `JS_FILES` (a test checks the list matches the folder). Import other modules by relative path only
  (`./lib/net.mjs`), never a bare name.
- `page()` adds the one `<script type=module>` tag through `page_script()`. Never write a `<script>` anywhere else.
  A confirm, the login, a secret shown once (`page(..., script=False)`) and any page with `confirmed`,
  `understood`, the setup code or a password box get no script and the script-free CSP. `Handler._send` picks the
  CSP from the page's head.
- Page data for script comes from the page's own markup (`data-*` attributes the server escaped with `_e`) or a
  `GET` of `/api/...`. The address prefix (`service.url_base`) is in `<meta name=url-base>`; `lib/net.mjs` reads it.

**What the scan refuses** (`tests/test_page_script.py`, on every first-party module; the vendored files are pinned by
hash instead):
- `eval`, `new Function`, a string timer, a dynamic `import()`, `with`;
- `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `dangerouslySetInnerHTML`, `document.write`, `DOMParser`,
  `srcdoc`: write text with `textContent` (`lib/dom.mjs` `setText`) or let Preact render;
- `javascript:` URLs and inline handlers (`onclick=` and the like): use `addEventListener`;
- `localStorage`, `sessionStorage`, `document.cookie`;
- `.submit()`, `.requestSubmit()`, `.click()`: script never presses for the owner;
- the words `confirmed` and `understood`: script never confirms;
- any `http:`, `https:` or `//` address: script talks only to its own page;
- `postMessage`, `WebSocket`, `sendBeacon`, `XMLHttpRequest`, and `fetch` anywhere but `lib/net.mjs`.

**Sending something.** `lib/net.mjs` is the only module that fetches. `getJSON` reads `/api/...`,
`/ui/api/pulse` (the live updates' poll), and the search box's two files, `/ui/api/jump` (pages and places) and
`/ui/api/jump-fields` (the settings' names); `openStream` opens the one stream, `/ui/api/log-stream` (a log's new lines,
with its own caps: `SSE_MAX`, `SSE_PER_ADDRESS`, `SSE_LIFETIME`). `postForm` posts
only to a route in its `JS_POSTS`, which must equal `JS_POSTS` in `service_parts/19_ui_extras.py` (a test compares them), and sends the
`X-Optimizearr-Fetch` header. The server refuses any script request to another route, and any script request that
carries `confirmed` or `understood`. A route joins `JS_POSTS` only in a reviewed change. A command
that is already one click may join, one item at a time, except Grab. Never a command that has a confirm page, a writer
switch or a danger confirm, nor any other write to an app, a download client, a media server, a file or the config.
Which routes are in it today, and the owner's approval of each, is one list:
[What page script may send](docs/write-gates.md#what-page-script-may-send); a new route gets its row there. One of them writes to an app:
Search now's own route. `/act` itself
never joins, and `JS_APP_WRITES` names this route so the tests fail for any other app write. A
route that joins also gets its in-place shape in `script_form_refusal` (`service_parts/19_ui_extras.py`): the server refuses a script's
request that doesn't fit it, and marks only the forms that fit with `data-inplace`, which `lib/dialog-inplace.mjs`
sends.

**Checks.** The Python tests run everywhere. CI's `js` job also runs these; to run them yourself (Node 22 or later,
for development only):

```bash
cd dev/js
npm ci --ignore-scripts     # TypeScript and Biome, pinned by package-lock.json; nothing here ships
npm run check               # node --check on every module
npm test                    # node:test unit tests in dev/js/test
npm run types               # tsc with JSDoc types, on every // @ts-check file
npm run lint                # Biome lint and format check
```

**Updating Preact or htm.** They are copied, never fetched at run time:

1. Change the version and npm integrity in `tools/vendor_js.py` (`npm view preact@<version> dist.integrity`).
2. In an empty folder of its own, `npm pack preact@<version> htm@<version>`.
3. `python3 tools/vendor_js.py <the two .tgz files>`. It checks each tarball's integrity, copies the files, makes
   the two small changes it lists (a relative import, no source map line), copies the licenses to `LICENSES/` and
   writes `ui/js/vendor/MANIFEST.json`.
4. Update the versions in `NOTICE`, run `tests.test_page_script`, and read the diff of the vendored files.

## Fixing a tier or regex

1. Take the exact release title, and what Radarr or Sonarr's `/api/v3/parse?title=...` matched for it.
2. Add it to `tests/fixtures.json` as a `must` or `not` case for the format. It should fail before your fix.
3. Fix the regex in `data/tiers.json`.
4. Regenerate the built files with `python3 tools/generate.py`, the tables in `docs/tiers.md` with
   `python3 tools/gen_docs.py` (group lists come from `data/tiers.json`), and the config schemas with
   `python3 tools/gen_schemas.py` if you changed a config key. A new or changed fixture also needs
   `python3 tools/gen_samples.py`: it writes `data/tier-samples.json`, the sample releases the Rank ladder's Explain
   links use (the image ships `data/`, not `tests/`). Commit what they write.
5. Run the tests.

If a *file* scores differently from its release, its name probably lacks the codec or group. That is the naming fix,
not a regex bug. See [docs/diagnostics.md](docs/diagnostics.md).

Tiers are one person's taste in encoders. A different preference belongs in your own config (`score_overrides`), not
in the ranks `data/tiers.json` ships. x265 first stays the default and keeps its checks; a library may choose a ladder
that isn't x265 first (x264 first, remux first...), and a new opt-in pack may be proposed from a named, licensed source
at a pinned commit, with tests. Neither changes a score in an existing library.

## Refreshing TRaSH's formats for Templates

The Templates page's Custom formats and Quality sizes views (TRaSH's non-tier formats, cf-groups, conflicts and size
presets) come from `data/trash-formats.json`. It is never fetched at run time. To refresh it, from a clean TRaSH
Guides checkout (no edits under `docs/json`, so the commit written into the file names exactly what was copied):

```bash
python3 tools/vendor_trash.py ../Guides           # writes data/trash-formats.json
python3 tools/vendor_trash.py ../Guides --check   # exit 1 when the copy differs
```

Read the diff, run the tests, and commit the file.

Once before each round of score changes, look at what TRaSH changed since our copies:

```bash
python3 tools/trash_diff.py ../Guides             # writes nothing
python3 tools/trash_diff.py ../Guides --check     # exit 1 when something is neither taken in nor kept on purpose
```

It lists the 4K and anime pack formats whose conditions, `trash_id` or TRaSH score differ, the two copied files that would
change (`data/trash-formats.json`, and `data/trash-ids.json` from `tools/vendor_trash_ids.py`), and release groups none of our
1080p lists has. Take in what fits by hand in `data/tiers.json`, each new group with a line in `tests/fixtures.json`, then run
`tools/generate.py`, `tools/gen_docs.py` and `tools/gen_samples.py`. A difference we want goes in `tests/trash-kept.json` with its
reason; an entry that no longer differs is an error. All copies name one TRaSH commit: refresh them together.

## Screenshots

The README's screenshots are the real status page served on 127.0.0.1 with made-up sample data; nothing talks to an
arr or a media server. Regenerate them after a page change:

```bash
python3 docs/screenshots/make.py                          # browse it on http://127.0.0.1:8799 until Ctrl-C
python3 docs/screenshots/make.py --shoot docs/screenshots # write the PNGs with headless Chrome, then exit
```

It uses `$CHROME`, else Chrome or Chromium on the PATH, else the macOS app. A shot in `SHOTS` with steps (scroll
to a section, type, press a key, drag, rest the pointer) is taken with the page script on, over the layout
check's DevTools driver (`drive()` in `make.py`). A page that moved or went away needs its shot changed too: a test
fails when a shot's address redirects or a step's element is gone. Never put real titles from your own
library, host names or IP addresses in a screenshot.

For reviews, two flags make the demo look like a real-sized install (not for the README):

```bash
python3 docs/screenshots/make.py --unraid --big                  # just applied, nothing staged
python3 docs/screenshots/make.py --unraid --big --state staged   # the same, mid-review on Changes
python3 docs/screenshots/make.py --unraid --big --jellyfin       # with a connected Jellyfin beside Plex
python3 docs/screenshots/make.py --unraid --big --out-of-step    # every library out of step, long error lists
```

- `--unraid`: the local connection (the apps found in a made-up appdata folder), the cache, mover and parity checks
  answered from memory with the mover's pid file left unset, and the clock on UTC, as a container with no `TZ` runs.
- `--big`: twelve libraries (four read-only, two 4K pairs sharing hundreds of titles), a Lidarr, an archived copy,
  about 3,000 movie and 9,000 episode files with made-up titles, current Radarr and Sonarr versions with their
  Allowed Hosts warning, Leaving Soon and quarantine off, no notification target, Plex with no library picked, and a
  job result stored the way 1.0.1 stored it. `--state applied` (its default) is just after an Apply; `--state staged`
  is the README's mid-review Changes.

`--out-of-step` (only with `--big`) is a real server on a bad morning: the eight Managed libraries out of step with the
plan (verify and drift fail, two of them with another tool writing), the two read-only movie libraries down, and
import-check stopped twice by one library's long exact error. The three jobs run through the service's own `run_job`,
so Status' Broken now, Tasks' failed rows and To fix's Problems carry the lists the service itself words
(`big_demo(out_of_step=True)` in tests).

File scores are worked out the way arrtool scores a file offline (its `ladder_file_scores`: the library's own formats
matched against the name, group, size and height), so a demo score carries the bonuses (x264 kept, Bluray, size bands,
the LEGACY labels), not only the rank's score; the upgrades' before and after scores are the same (`demo_scores` in
`make.py`). Read-only libraries keep the arr's own made-up scores.

`--jellyfin` (only with `--big`) connects a Jellyfin too: last night's date snapshot, a dry run of the date fix and
the weekly check with two movies it lacks (`big_demo(jellyfin=True)` in tests). Both work with `--shoot` and
`--broken`. Tests use the same build through `tests/_bigdemo.py` (`big_demo()`, `get()`,
`text()`); each area of the page has its own `big_<area>()` function in `make.py` for the states it needs.
Their data is made up but written in the exact shapes arrtool writes, mostly by arrtool's own functions, and the
jobs' summaries are worked out from those reports, so Tasks and the report pages agree: an Apps check with 21
warnings and one app health error, a Prowlarr of 13 indexers (five off, two with no definition, one the page turned
off), hundreds of To fix rows of every kind, files labeled `LEGACY264`/`LEGACY265`/`LEGACY264HQ` (two of them
re-encode suspects), a plan with note lines and six undecided formats, long Wanted lists
and collection gaps, title pages with hard states, 30 days of upgrades, a 19-hour-old scorecard, five days of Trends
and a weekly report for this week only. `tests/test_big_demo.py` checks each of these states on its page.

## Layout check

The page's stylesheet is `ui/css/*.css`, joined in name order (`load_css()` in `service_parts/05_nav_style_script.py`); the light theme's rules are in
`ui/css/light/`. A `/** ... */` note in those files is for the reader and is not served.

Text tests read HTML strings, not boxes: 1.0.4 shipped the Setup steps squeezed into a 44 px column with every test
green. `tools/layout_check.py` starts the demos itself (normal and `--unraid --big`), drives headless Chrome (the same
one the screenshots use) on 127.0.0.1 only, crawls every page from `/` and measures each at 1400, 1280 (a window with the side menu open: about 1000 px of content) and 390 px wide: squeezed
text columns, sideways overflow, overlapping buttons and links, text running into the next table column, clipped
text, controls a box cuts off, sticky bulk bars that a scrolling card holds or whose buttons run past their edge, walls of text (one block in a table row
or card over about 220 characters, or over three lines at desktop widths: usually a list joined into a sentence), a
table wider than the card that scrolls it sideways at desktop widths (its last columns past the card's edge), and
5xx answers. Each page is looked at
twice: as it loads, then with every fold open, every row ticked and the light theme on. Run it before
every release, and after any page or CSS change; it must pass:

```bash
python3 tools/layout_check.py                    # exit 1 on any finding
python3 tools/layout_check.py --only /setup /fix # just these pages
python3 tools/layout_check.py --demo broken --width 390 --json report.json
python3 tools/layout_check.py --only /fix --no-script-off  # quick: script on only
```

A second, smaller check opens the main pages in WebKit, the engine Safari uses, at 390 and 1280 px, and makes one move on the
Ladder. GitHub runs it on every pull request (`.github/workflows/webkit.yml`). Playwright, which brings that WebKit, is pinned
in `dev/webkit` and never ships. It is not an iPhone: fonts, the moving address bar, real touch, text size and VoiceOver
still need one.

```bash
(cd dev/webkit && npm ci --ignore-scripts && npx --no-install playwright-core install webkit)
python3 tools/webkit_check.py
```

Since 1.1.0 every page is checked twice more ways:

- **Script on**, at every width. The tool waits until the page script has started (the `js` class on `<html>`, up to
  5 seconds), so what the script adds is measured too.
- **Script off**, at 390 px only, with Chrome's script execution off. This is the page as a reader with JavaScript
  off sees it. It adds about a third more page loads. `--no-script-off` skips it for a quick local run; the release
  check runs it.
- Three more rules fail the run: `console` (a console error or an uncaught exception), `csp` (a Content Security
  Policy or Trusted Types violation) and `module` (a file under `/ui/js/` that failed to load, or a page whose script
  never started). Each finding says which pass found it.
- For these three, an `ALLOWLIST` entry matches the message itself, with its reason, like any other entry.

A confirm page answers a POST, so the crawl never opens one. The `confirm` rule puts confirm cards (short and long, two
and three buttons, with and without a tick box) in a page at every width and in the script-off pass: every button must
be whole and clear of the phone's bottom bar.

It starts three demos: normal, `--unraid --big`, and `realistic` (`--unraid --big --out-of-step`). The realistic one
only changes Status, Tasks and To fix, so by default it is checked on its own short page list (`DEMO_PAGES`, about a
minute); `--crawl` crawls it from `/` like the others.

Fix what it finds. A layout that is right as it is goes into its `ALLOWLIST` with the reason, never a looser rule. A
`wall` is fixed by breaking the list into rows or a fold, not by allowlisting it; only help prose a reader opens on
purpose (a job's More fold) is allowlisted.

The `hidden` rule: at a phone width and at 768 px, a list row the page takes off (Hide in place sets `hidden`, the
instant filter adds `qk-off`) must leave the screen. A card rule that gives a row a `display` of its own can undo that.

The crowding rules: `midword` (a release or file name in a table cell broken in the middle of a word, where neither
side of the break is a space, a separator such as `.` `-` `_` `/`, a bracket, a comma, a colon or a quote), `pill` (a
pill or chip whose words wrap onto a second line) and `tall` (a table cell's text block on more than three lines at
1280 and 1400 px: a column squeezed too narrow). A `tall` block that a `wall` entry allows (fixed help prose) is
allowed too; a name or an app's message in a narrow column is fixed in the layout.

The row rules (1.1.3), at every width and at 768 px too: `level` (a table row's button whose middle is more than 3 px off
the middle of the first line of the row's name) and `button` (a button's words past its own top or bottom edge). Rows whose
cells are centered beside more lines of text, and cards on a phone, are left out.

## Review tools

Three more scripts in `tools/` help a screenshot review catch what reading the pictures misses. None of them is in the
image, and none sends anything anywhere: the demo, Chrome and the files all stay on this machine.

```bash
# the review shots: every review page, plus named states (folds open, script off, empty, broken, applied),
# into the folder --out names, with a shots.json manifest; ones already there are skipped
python3 tools/review_shots.py --out state/review-shots   # state/ is gitignored; --force shoots again
python3 tools/review_shots.py --only 'desk-status*'   # just these; --list prints the shot list

# what changed between two rounds of shots: most changed first, changed boxes in CSS px, content that only moved
python3 tools/shot_diff.py OLD_DIR NEW_DIR --list expected.txt --out diffs/ --jobs 3

# every count the pages show for the same thing, side by side (normal and big demos); exit 1 on a disagreement
python3 tools/numbers_table.py                        # --demo big, --json FILE
```

- **review_shots.py** names a shot by its page, width and state: `desk-mismatches--folds-open.png`,
  `phone-fix--script-off.png`, `desk-status--broken.png` (no state, no suffix). The list is `SHOTS` in the script;
  keep it under 130. One demo server and one Chrome at a time. Always give `--out` in a clone: without it the
  shots go to the maintainer's own `private/planning-1.1.0/review-shots/` (a gitignored folder only the maintainer
  has). `--empty` is a demo of `docs/screenshots/make.py` with nothing to fix.
- **shot_diff.py** decodes PNGs with the standard library. Per picture: same, changed (the share of pixels that
  differ past `--tol`, the boxes they sit in, and content that only moved up or down), size changed, added or
  removed. With `--list` (file names or globs, one a line), changes nobody expected come first and the exit code is
  1 when there are any. `--out` writes a diff picture of each: the new shot washed out, the changed pixels red.
- **numbers_table.py** renders the demo pages in the test process and reads each count by a stable marker, mostly
  the `data-count-*` attributes the server puts on a count's sentence (`data_counts()` in
  `service_parts/03_page_shell.py`, escaped like every value). Two places that differ on purpose are an exception in
  the script with its reason. `tests/test_numbers_table.py` fails on any disagreement not listed in its
  `KNOWN_OPEN`; when you fix one, delete its entry there.

## Pull requests

- Work on a branch and keep each PR to one change.
- Add a note for the changelog, `changes/<topic>.md`, when someone using the page or the commands would notice the
  change: one entry a thing, at most 300 characters, what is different and what they have to do.
  [changes/README.md](changes/README.md) has the format. Don't edit `CHANGELOG.md` itself.
- Say what changed for someone using the page or the commands.
- Never include API keys, host names, IP addresses, library lists or watch history, in code, tests, screenshots or
  the PR text. Tests use made-up data.

## Versions

One version covers the whole image: `VERSION` in `arrtool.py`, the same in `cfcache.py` and the Helm chart's
`appVersion` (a test checks they match). It follows [semantic versioning](https://semver.org), counted from 1.0.0,
the first public release:

- **Patch** (1.0.0 → 1.0.1): fixes only, nothing anyone has to change.
- **Minor** (1.0.0 → 1.1.0): new features, new config keys with defaults, new tiers or regex changes. An existing
  config keeps working without edits.
- **Major** (1.x → 2.0.0): kept for major updates: a change an existing install must act on (a config key removed or
  renamed without an alias, a different volume layout, a command that's gone), or a large rework. The maintainer
  decides when that is; a PR never bumps the major version on its own.

**Ranks and scores change at most once every two to four weeks.** A new score can make Radarr and Sonarr replace files, and
everyone has to read a plan and press Apply for it. So a change to `data/tiers.json` that moves a rank, a score or a format
waits for the next round and ships together with the others. The exception is shipped data that does harm now, such as a
blocked release that gets through: that fix goes out at once. Fixes in the code keep their own pace. Until the next round,
anyone can block a bad group on their own server: **Move a release group** on the Ladder.

Bump the version in the PR that should ship it. `tools/release.py` then heads its part of `CHANGELOG.md`.
When something acts differently for someone who changed nothing, add up to three lines for the version to
`ACTS_DIFFERENTLY` (`service_parts/08_setup_wizard.py`): Status shows them after the update, and About keeps them.
A push to `main` with a version that isn't published yet tags the image `:vX.Y.Z` and makes the GitHub release.
A fork kept private builds only `:latest` and the short-sha tag; it publishes versions once public.
Changes merged without a bump ship in the next version.

**Before the release's last commit**, once `VERSION` has the new number, finish the files:

```bash
# --rules changed or same, --apply needed or none; sets PARTS_SHA256, moves the notes in changes/ into CHANGELOG.md
python3 tools/release.py --rules changed --apply needed
python3 tools/release.py --checked layout --said "813 pages, 0 findings"   # and template, clients: one line each
python3 tools/release.py --check   # changes nothing; exit 1 and a list while a step is missing
```

`--checked` writes down the three checks that nobody runs by itself: the full layout check, the Unraid template's and the live
download-client tests. `--check` asks for all three. One that wasn't run says so, and why.

`--rules` answers one question a release must not forget: did a check's rules change (what a check finds, or how it words
a row)? `changed` makes every report from before the update run again after it. Without an answer the script stops, and
so does `--check`.

`--apply` answers the other one: must the owner read the plan and press Apply after the update? It writes that as one
fixed line under the opening paragraph. `none` is refused when `data/tiers.json` changed since the last version's tag.

Write `changes/_intro.md`, the release's opening paragraph, first. A later fix before the release is out brings its own
note as usual: run `python3 tools/release.py --again`, which adds the notes to the same section. CI's `release-check` job fails a pull request that changes
`VERSION` without it, and nothing is published for a new version until the same check passes on main.

**The Unraid template is published by hand.** Unraid installs the copy in the `unraid-templates` repository, not
`unraid/optimizearr.xml` here. At every release, run:

```bash
python3 tools/check_unraid_template.py   # only reads; exit 1 and a list when the two differ
```

When they differ, the maintainer copies `unraid/optimizearr.xml` over that repository's `templates/optimizearr.xml`.

## Security problems

Report them privately. See [SECURITY.md](SECURITY.md).
