**Settings**

- **Space pause and Category moves have cards.** Settings → Rules → Torrent jobs has their fields, which were only in the config
  file. Before you turn one on, its confirm shows a dry run, with a reason for each torrent it leaves alone. Both stay off.
- **Category moves need a rule first.** Without one there is no button to turn them on, for they would move nothing. Do you use
  category moves? Tell us in an issue: with nobody using them, they may go in a later version.
- **Your numbers beside the defaults.** A changed number on Rules, and a changed time on Schedule, names its default. A card says
  Custom only when a value differs, with how many.
- **See what you changed.** Settings → General → Config backups starts with the number of settings that differ from their
  defaults. Show lists each one, now and by default. Addresses, keys and libraries are left out.
- **What acts on its own, in one place.** The Report only card lists the jobs that change things without a press, each a link to
  its row on Schedule.
- **Jobs that belong together are one entry on Schedule.** The date snapshot sits with the date fix it is for, and the two
  tagging jobs are together. Each keeps its own tick and time.
- **Both other limits for slow downloads are fields.** Queue cleaning has Slow: under (KB/s) and Slow: still downloading after
  (hours). Slow can't be turned on without a limit, because it would never find one.
- **More of the notification times are yours.** The weekly report's day and time are fields, and the daily digest can be turned
  off.
- **The quarantine switch is with its limits.** Its card on Rules turns quarantine on and off. A job that needs two switches
  says on one line which of them is on.
- **Saves that would lock you out or do nothing are caught.** A confirm names an address the page would stop answering, and a
  cron line or quiet hours that could never act are refused.
- **Mover pause warns about a short lead.** With a lead time shorter than the time between two looks, a mover start can pass
  unseen. The form says so, and the log names a start that passed.

**Setup and logs**

- **The setup wizard explains its choices.** Step 3 has one plain sentence per preset and says when to pick Suggested or Read
  only. The dubs choice names every block that stays. It also says that an API key is saved as soon as you test it.
- **Step 2 is quicker and says more.** Keys are tested side by side. When no library could be read at the server's address, it
  says so once. Up to 40 libraries can be added by hand.
- **Logs search everything.** A search and Errors only read the whole log and its older copies, and one box searches every log.
  Real failures are red, healthy lines and titles are not.

**Last night and confirm pages**

- **Last night starts with the answer.** Its four lines come before the filters. A failed job names the library that didn't
  answer, and a night the upgrade report hasn't seen yet says so instead of "No file came in".
- **Shorter words.** Four long sentences on confirm and help pages are short now, and Restore's confirm says what happens and what
  stays, as every other confirm does.
