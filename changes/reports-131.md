**Pages**

- **Changes says when a staged change was left out.** One that was only half saved, because the disk was full or
  Optimizearr stopped, was named only in the log.
- **Hide selected: Undo always takes back your own press**, also when two tabs press at the same moment.

**Reports**

- **A past weekly report says when it was really made**, and an earlier week without a report says so.
- **Upgrades: "scored lower or went back and forth".** The count always had both, but its name said only the first.
- **`/api/summary` names the libraries a total leaves out**, in the new field `not_counted`.
- **Upgrades and space saved leave out a library the last check couldn't read**, and say so. Its older numbers counted as
  this week's.
- **Searches that can't be counted are "not known", not 0**, on the pages and in the weekly report. `searches_today` in
  `/api/summary` is null then.
