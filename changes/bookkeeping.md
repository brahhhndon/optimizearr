**For contributors**

- **A change brings its own changelog note** in `changes/`, and nobody edits `PARTS_SHA256` any more: a git checkout
  works it out. `tools/release.py` finishes both at a release, and CI refuses a new version without it.
- **AGENTS.md is shorter.** The guide for helping an owner is docs/assistant-guide.md, and docs/write-gates.md has an
  index, so an ordinary change needs only the sections it touches.
