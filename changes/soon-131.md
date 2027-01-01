**Leaving Soon**

- **A wrong server clock no longer costs a title its days.** One that entered while the clock ran ahead is saved by a play or a request
  again. One whose whole grace period passed between two runs gets new days and a new notice, once.
- **A job that was off for a whole grace period** gives the titles that ran out meanwhile new days too, once. So one that always runs
  less often than the grace period gives each title one extra period. Delete refuses such a title until Leaving Soon has run.
- **Delete reads Seerr again before each title.** A request made while other titles are being deleted keeps its title.
- **A title whose Seerr request has no date doesn't enter any more.** It used to enter, leave the next day, and enter again a month later.
- **An empty library stops the run, for all libraries.** With its disk away, every title counted as taken out by hand and stayed out for
  30 days. If a library is empty on purpose, take it out of Leaving Soon.
- **After a disk was away, titles keep their date.** So they can be deleted sooner than in 1.3.0, which held them back for 30 days by
  accident.
- **Plan no longer offers a title you took out of the collection.** Plan and Apply look at the collection first. If it can't be read, no
  title is unmonitored, and the plan says so.
