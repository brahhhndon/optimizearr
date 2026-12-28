# Changelog notes

One file for each change, written with the change: `changes/<topic>.md` (`queue-paused-torrents.md`). Branches then
never meet in `CHANGELOG.md`. At a release `tools/release.py` moves every note there and deletes the files.

```markdown
**Buttons and confirms**

- **Remove… says which torrent stays.** A cross-seeded download keeps its files, and the confirm names the torrent
  that still uses them.
```

- **Groups** (`**Name**` on a line of its own) are optional. Use a name the last releases used when one fits. Notes
  with the same group are put together; entries with no group come first; `**For contributors**` comes last.
- **Keep it short.** One entry is one thing a person using the page or the commands would notice: what is different
  now, and what they have to do, if anything. At most 300 characters; the script refuses more.
- **Leave out** how the code does it, test counts, names of functions, review or finding numbers, and anything fixed
  before it was ever released. No note at all is right for a change nobody would notice.
- `**For contributors**` is only for what someone changing the code must do differently.
- `_intro.md` is the release's opening paragraph (at most 600 characters), written at the release. What to do with the plan and Apply
  is a line of its own, written by the script (`--apply`), so leave it out here.
- No real titles, host names, paths or library names.
