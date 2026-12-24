**Ladder**

- **The Ladder is one plain list.** Each rank is one line: its place, its name, its files and its score. **Move** on a
  line opens everything you can do with that rank.
- **Ranks that share a level are one line**, and the ranks sit in zones: Kept, Replaced when better shows up, Only when
  nothing else is on offer, Never grabbed.
- **Move line** sets where upgrades stop by picking a rank. A rank's fold says before you press when a move puts it under
  that line.
- **Moving a release group and your own ranks have tabs of their own** at the top of the Ladder. Older links still go to
  the right place.
- **Staged changes stay at the bottom of the window.** A move in every library is one entry there, and its Unstage takes
  all of it back.
- **▲ and ▼ on a legacy label or your own rank now always pass one line**, and pressing the other arrow undoes it. Back at
  the score it has today, nothing is left staged.
- **A staged "upgrade until" score now moves the line on the Ladder**, with today's line kept as a thin mark.

**For contributors**

- The Ladder's styles are in `ui/css/95-ladder.css` alone. What a row says is in its data attributes; the list is at the
  top of `service_parts/24_ladder_editor.py`.
