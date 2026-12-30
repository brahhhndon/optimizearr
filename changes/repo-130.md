**Guides**

- **The guides say how to try a change in one library first.** From a terminal, plan, Apply and check one library, look at the
  result, then do the rest. The upgrade search waits until all are done ([docs/tiers.md](docs/tiers.md)).
- **Still on Sonarr 4? There is a short list for the move to 5.** Back up first, because there is no way back without it. Basic
  login goes, and quality sizes move into the profiles ([docs/sonarr-v5.md](docs/sonarr-v5.md)).
- **The Unraid app page has a shorter description.** It starts with what the tool does and which tools it covers.

- **The README starts with five steps** and says who makes this and how. Is it for you, Quick start and Is it safe come first. All
  the safety answers are in [docs/safety.md](docs/safety.md#questions-people-ask-first).
- **There is a guide for moving, and for starting again**: another server, last week's folder, or a rebuilt Radarr or Sonarr
  ([docs/install.md](docs/install.md#moving-or-starting-again)).
- **The install guide says that Windows needs Docker Desktop**, and gives Docker its own last steps. The FAQ has a list of its
  questions and shorter paragraphs.

**The image**

- **The health check is lighter.** It asks with the image's small `wget` instead of starting Python every minute, and no longer
  asks through a proxy set for the container.

**For contributors**

- **The release has its own job on GitHub.** Only that job may write to the repository. It stops when the version's image was
  built from another commit, and the release page now shows the version's own words.
- **A release needs a line for three checks nobody runs by itself**: the layout check, the Unraid template's and the live
  client tests (`tools/release.py --checked`).
- **`tools/run_tests.py` can run the suite in several processes.** `--jobs` says how many; GitHub runs three on each machine.
- **Once a week GitHub looks for newer packages than the published image has.** It only reports.

- **Ranks and scores change at most once every two to four weeks**, unless the shipped ones do harm. Fixes in the code don't wait.
- **There is a "Question or idea" form** beside the ones for bugs and scores.
