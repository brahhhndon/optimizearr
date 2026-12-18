# Contributing

Thanks for helping. Bug reports, wrong-tier reports and pull requests are all welcome.

## Rules for code

The rules every change follows, whether a person or an AI assistant writes it, live in one place:
[AGENTS.md](AGENTS.md), under "Page writes" and "Working on the code", and
[docs/write-gates.md](docs/write-gates.md) for every write the tool makes. Read both before you write code. The
short version: Python 3.9 standard library only, no JavaScript on the page, every write behind its own exact-shape
gate, fail closed, and tests with every change.

## Running the tests

```bash
python3 -m unittest discover -s tests
```

The suite is offline: fake arrs, no network. It takes about two minutes. Every test module imports
`tests/_testenv.py`, which starts each test clean (known secrets, environment, page hooks) and stops the run with a
traceback if one test hangs; build clients that must never send with its `offline_client()`, and start test servers
with its `serve()`. Run one class or test while you work:

```bash
python3 -m unittest tests.test_display -v
```

A change to a download-client reader or writer also needs the opt-in live tests against real clients in Docker
(`OPTIMIZEARR_LIVE=1`; see [docs/download-clients.md](docs/download-clients.md#live-tests)).

CI runs the suite on Python 3.9 and 3.12, lints and renders the Helm chart, and builds the image for amd64 and arm64.

### Regression corpus

Regression corpus: `python3 tools/import_corpus.py trash` refreshes `tests/corpus/trash.json` (TRaSH's own test names, MIT). `python3 tools/import_corpus.py dictionarry` fetches Dictionarry's into `tests/corpus/local/`, which is gitignored and never shipped (that repo has no license file); `tests/test_corpus.py` uses it when present. Intended differences are in `tests/corpus/allow.json`.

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
in `data/tiers.json`.

## Refreshing TRaSH's formats for Templates

The Templates page's Custom formats and Quality sizes views (TRaSH's non-tier formats, cf-groups, conflicts and size
presets) come from `data/trash-formats.json`. It is never fetched at run time. To refresh it, from a clean TRaSH
Guides checkout (no edits under `docs/json`, so the commit written into the file names exactly what was copied):

```bash
python3 tools/vendor_trash.py ../Guides           # writes data/trash-formats.json
python3 tools/vendor_trash.py ../Guides --check   # exit 1 when the copy differs
```

Read the diff, run the tests, and commit the file.

## Screenshots

The README's screenshots are the real status page served on 127.0.0.1 with made-up sample data; nothing talks to an
arr or a media server. Regenerate them after a page change:

```bash
python3 docs/screenshots/make.py                          # browse it on http://127.0.0.1:8799 until Ctrl-C
python3 docs/screenshots/make.py --shoot docs/screenshots # write the PNGs with headless Chrome, then exit
```

It uses `$CHROME`, else Chrome or Chromium on the PATH, else the macOS app. Never put real titles from your own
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

The page's stylesheet is `ui/css/*.css`, joined in name order (`load_css()` in service.py); the light theme's rules are in
`ui/css/light/`. A `/** ... */` note in those files is for the reader and is not served.

Text tests read HTML strings, not boxes: 1.0.4 shipped the Setup steps squeezed into a 44 px column with every test
green. `tools/layout_check.py` starts the demos itself (normal and `--unraid --big`), drives headless Chrome (the same
one the screenshots use) on 127.0.0.1 only, crawls every page from `/` and measures each at 1400, 1280 (a window with the side menu open: about 1000 px of content) and 390 px wide: squeezed
text columns, sideways overflow, overlapping buttons and links, text running into the next table column, clipped
text, controls a box cuts off, sticky bulk bars that a scrolling card holds, walls of text (one block in a table row
or card over about 220 characters, or over three lines at desktop widths: usually a list joined into a sentence), and
5xx answers. Each page is looked at
twice: as it loads, then with every fold open, every row ticked and the light theme on. Run it before
every release, and after any page or CSS change; it must pass:

```bash
python3 tools/layout_check.py                    # about four minutes; exit 1 on any finding
python3 tools/layout_check.py --only /setup /fix # just these pages
python3 tools/layout_check.py --demo broken --width 390 --json report.json
```

It starts three demos: normal, `--unraid --big`, and `realistic` (`--unraid --big --out-of-step`). The realistic one
only changes Status, Tasks and To fix, so by default it is checked on its own short page list (`DEMO_PAGES`, about a
minute); `--crawl` crawls it from `/` like the others.

Fix what it finds. A layout that is right as it is goes into its `ALLOWLIST` with the reason, never a looser rule. A
`wall` is fixed by breaking the list into rows or a fold, not by allowlisting it; only help prose a reader opens on
purpose (a job's More fold) is allowlisted.

## Pull requests

- Work on a branch, keep each PR to one change, and add a line to `CHANGELOG.md`.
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

Bump the version in the PR that should ship it, and head its `CHANGELOG.md` entry `## Version X.Y.Z: ...`.
A push to `main` with a version that isn't published yet tags the image `:vX.Y.Z` and makes the GitHub release.
A fork kept private builds only `:latest` and the short-sha tag; it publishes versions once public.
Changes merged without a bump ship in the next version.

## Security problems

Report them privately. See [SECURITY.md](SECURITY.md).
