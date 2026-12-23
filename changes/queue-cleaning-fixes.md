**Queue cleaning**

- **A partly imported season pack is no longer removed.** If one episode was imported and another failed to import (a full
  disk, a permission), the download waits for you instead of counting as "not an upgrade".
- **A season pack grabbed during its season is no longer called a fake** because its last episodes hadn't aired.
- **Season packs keep seeding to the indexer's season-pack goal** when Sonarr has one that is longer than the normal goal.
- **A season pack shows its real size** on Queue, not its size times the number of episodes.
- **A malware verdict goes when the pattern that made it does.** The download's files are read again.
- **Extra malware patterns no longer break the run**, and a damaged strikes file no longer stops every later one.
- **Remove the flagged downloads… works in quiet hours**, as the other buttons do.
- **Grab loops count failed grabs only.** One still downloading isn't counted, and a title whose failed grabs were all
  picked by hand no longer blames another tool.
- **Import… is gone where it could only fail:** on a download Radarr/Sonarr matched to no title. The row says where to
  import it by hand.

**Buttons and confirms**

- **A button that gets no answer after its first step says what went through.** **Replace file…** used to look as if
  nothing had happened when the file was already deleted and only the search timed out.
- **Keep it fixed carries on when an app doesn't answer**, and remembers what it changed before that.
