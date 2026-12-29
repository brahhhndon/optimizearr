**Activity and Undo**

- **Activity, Trends and every Undo read the log files themselves.** Until now a damaged database could show wrong rows there,
  while the files were right. Nothing to do.
- **"At least" stands before a count when a log is too long to read whole**, in Activity's runs, Last night and All undos.
- **The docs no longer say to restore a nightly copy of the database.** If it is damaged, stop the app and delete it: it is
  built again from the files. [How](docs/safety.md#the-state-database)
