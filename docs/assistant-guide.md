# Assistant guide: helping an owner set up and use Optimizearr

For an AI assistant helping someone with their Radarr and Sonarr. [AGENTS.md](../AGENTS.md) holds the rules, and they
bind every step here: read it first. Its ground rules and refusals are not repeated below. Changing the code? You need
AGENTS.md and [CONTRIBUTING.md](../CONTRIBUTING.md), not this guide.

## First session with a new owner

The owner is probably someone a friend pointed here, with one Radarr and one Sonarr. Go in this order and don't skip
ahead. (If the owner's config already exists and `doctor` passes, start at step 4.)

1. **Start from a release** (`git checkout v<VERSION>`, the newest on the Releases page). Its tests already ran before it
   was published. Run the suite yourself (about 25 minutes) only if you changed the code or use a commit that is no release.
2. **Ask, in one short message:**
   - the Radarr and Sonarr URLs as reachable from this machine
   - whether they run any other Radarr/Sonarr (4K, kids, anime). Those stay untouched unless the owner adds them
     from `config/examples/extra-libraries.json`
   - what they want: the best encoders, still small (x265-first, this repo's default), the smallest
     files (picture quality goes down), or keep big x264/lossless audio (the
     `Lossless` / `Keep` variants), and whether non-English originals matter (anime, K-drama)
   - whether the server is Unraid. If not, keep `"connection": {"method": "static"}`: the cache, mover and parity
     guards then don't run, so say so before any sweep
3. **Write `config/instances.json`** from `config/instances.example.json` with their URLs. Delete the instance they
   don't have. Ask which quality profile(s) their titles use and name them in each instance's `score_profiles` (a
   fresh Radarr/Sonarr has no profile with format scores; `doctor` lists the live profiles when it is missing). Tell
   them the exact `export RADARR_API_KEY=… SONARR_API_KEY=…` line to type themselves, and to start you from that same
   terminal: a key exported in another window doesn't reach your commands. Never ask for a key in the chat.
4. **Read-only audit:** `doctor`, `audit`, `rename-plan`, `plan`. Summarize in plain words:
   - how many files would score wrong today and why (usually the naming)
   - that the first setup has two parts. The first plan lists only what comes first and how many changes are held, so its
     "none" lines are not the whole answer: don't tell the owner that nothing gets worse yet
   - from the second plan: which of their existing custom formats and profiles it would replace, rename or delete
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
git checkout v<VERSION>                                  # the newest release
cp config/instances.example.json config/instances.json   # edit: instances, urls, score_profiles, api_key_env names
cp config/overlay.example.json config/overlay.json       # optional per-title Keep / Efficient lists
export RADARR_API_KEY=... SONARR_API_KEY=...             # the owner types these, not you
python3 arrtool.py doctor
python3 arrtool.py audit
python3 arrtool.py plan                                   # part 1: review it with the owner
python3 arrtool.py apply <plan file printed by plan>
python3 arrtool.py plan                                   # part 2: the names, deletes and files that score lower
python3 arrtool.py apply <plan file> --confirm-demotions  # the flag only if it is asked for, after the owner read each !! line
python3 arrtool.py verify
```

`verify` between the two parts says `VERIFY WAITING` and exits 1: that is expected, go on with part 2.

**After an update:** read the version's part of [CHANGELOG.md](../CHANGELOG.md) with the owner, run `doctor`, `audit` and
`plan`, show them the plan, and apply only on their yes.

Then work through the naming fix (`rename-plan`, `rename-apply --set-format`, `--pilot`, then batches of
`--affected --limit N`, each the owner's own confirm), then
`require_x264_text`, and only then the sweep. See [README.md](../README.md) for the order and
[diagnostics.md](diagnostics.md) for reading the output. In the container you may read the status page, `GET /api/status` and `<state_dir>/logs/`.

## Diagnosing "why did it grab that?"

1. Take the exact release title from History or the queue.
2. Ask the owner, or the API read-only, for `/api/v3/parse?title=...` and compare the matched formats with
   [tiers.md](tiers.md).
3. If a format matched wrongly, fix it as CONTRIBUTING.md, "Fixing a tier or regex", says: a fixture case first,
   then the regex in `data/tiers.json`, then the generated files and the tests.
4. If a *file* scores differently from its release, the file name lacks codec or group. That's the naming fix, not a
   regex bug ([diagnostics.md](diagnostics.md)).

## What "done" looks like

- `verify` prints `VERIFY PASSED`.
- `drift` exits 0.
- `audit` shows near-zero mis-scored files.
- The owner can explain every decision toggle they set.
