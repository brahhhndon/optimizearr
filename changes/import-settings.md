**Import settings**

- **Decluttarr's jobs and its Keep tag are read as Decluttarr reads them.** `no` and `off` are off, a job missing from the
  file is listed as off, and its default protected tag, Keep, comes along when the file doesn't name one.
- **Two Recyclarr or Configarr instances never land on one library.** The one with the library's name is taken; else none
  is, and the page says so. Instances and apps that are off in the file are skipped.
- **Recyclarr's own sizes are laid over the TRaSH sizes of the type**, and a size that isn't a number is listed, never
  read as "no limit".
- **A Cleanuparr or Huntarr database in write-ahead mode can be imported**, with a warning to stop the app first.
- **A search rate over 5,000 a day is cut to 5,000**, so the upgrade search part can be staged.
- **A file with a block in the wrong shape is refused by that block's name.**
