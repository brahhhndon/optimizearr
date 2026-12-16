### Fixed (review fixes for 1.0.7)
- **Report only** now also stops Keep it fixed's date fix save, the Remux label fix, Apps' Apply to all and Undo all,
  and Recommended setup's Apply (its Check again still works). The upgrade search says "Paused: Report only is on"
  first on every page, not "waiting on a safety check".
- **Keep it fixed**: turning its job on on Settings → Schedule while a switch is on asks on the red confirm, as other
  writers do; each switch's confirm says when its job really runs (or that the job is off); every change it makes is
  in the decisions log, marked "(Keep it fixed)", and its rows on To fix show "Fixed just now" until the next check.
  A stored time from before a time zone change no longer counts as fresh, and an odd report file never breaks
  Settings → Rules.
- **Fixed just now** shows on the rows of the slow and bulk buttons too (the label fixes, Set all, Fix the label…).
  Apply to all re-checks Apps once a few minutes later instead of at once, and leaves out libraries fixed just now.
- **Setup**: the phone alerts step is optional and never counts toward "steps left"; saying No thanks there or
  declining it on Recommended setup is one answer.
- **Recommended setup** offers the Folders the checks worked out (pre-ticked, saved only where Folders are blank),
  never offers the 4K HDR fix search without a Managed 4K library, and its confirm counts the same way on its title
  and button ("2 recommendations (5 changes)").
- The proxy host's Prowlarr test made for the confirm page is in the Activity log too.
- A Settings confirm page marks the tab the form came from in the sidebar.
- **Tasks**: one out-of-date count (the same as Run all out of date and Status), and a short amber "out of date" pill.
- **Mover pause's confirm** shows its dry run as a list of torrents in plain words; the mover script warning is no
  longer under "What can't be undone".
- **Settings → Rules → Torrent jobs** is one card with a header; the three switches sit under their own heading, apart
  from mover pause's Save.
- **Queue → Strikes** uses the page's own time words ("today 05:00 · 12 min ago"), starts each row with the download
  (each card on a phone is headed by its title), and the last column is "Removed when".
- **To fix → Filed as fine** is a compact table: title, library and why (once), with a series' seasons on one line.
- To fix says "Read only" instead of "read-only (protect mode)", and "Keep this fixed" is a link beside the bulk
  button, not a second button.
- On a phone, a field's "?" sits under its field as a 40 px circle; Ignored downloads shows the line format; Page width
  has its own card on Settings → General; Report only's "?" stays on its line.
