**Leaving Soon**

- **Watching or requesting a title always takes it out again.** Until now a tag schedule ignored plays, and a request counted
  only with a rule about requests. With Seerr set up, every sync and every delete reads it, and stops when it can't.
- **One empty library on another media server stops the sync and the delete.** Its disk may be away, so its plays aren't known.
  The message names the library. If it is meant to be empty, add a title to it or remove the library there.
- **Two libraries on one Plex library each have their own titles and days.** With an HD and a 4K Radarr there, the second one's
  title was shown as put in by you. A title leaves the collection when neither has it in any more.
- **Disk tiers no longer empty the collection over a small change in free space.** A title stays, with its date, until free space
  is 2 points over the line, or while it can't be read. It is unmonitored or deleted only when today's rules match it.
- **A title Leaving Soon unmonitored stays under Past the grace period while its file exists.** It dropped off after 60 days.
- **Delete ticked… skips a season whose size changed while the confirm page was open**, as it does for a whole title. Reload a
  confirm page that was open during the update.
- **A title you took out stays out when the server's clock runs ahead for a while**, also after two syncs.
- **A delete refused because Radarr or Sonarr runs on Windows says so.** Jobs that work on files need Unix paths.
