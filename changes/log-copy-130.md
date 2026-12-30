**The state folder**

- **The app no longer keeps a second copy of its logs and Trends in the database.** The first start empties that copy and makes
  `optimizearr.db` smaller. The log files stay as they are, and every page and Undo reads them. An earlier version copies them
  in again, so you can still go back.
- **The old nightly copies of the database go too.** Earlier versions kept the newest three in `state/db-backups`. No new ones are
  made, and the nightly cleanup removes each old one 30 days after its date. They are the app's own copies: no log, setting or
  backup of your apps is in question.
- **A damaged database is noticed and put right.** Each start checks `optimizearr.db`. A damaged one is kept beside the new one as
  `optimizearr.db.damaged`, and Find builds its title list again. Find also notices a changed title list by itself.
