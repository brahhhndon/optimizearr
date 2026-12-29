**Fake episodes**

- **A proven fake leaves the queue at once.** An episode that airs over a day from now, and whose file is far smaller than the indexer said or has exactly the size of another episode, needs no strikes any more. It is blocklisted and not searched again. Only while queue cleaning removes downloads.
- **It looks right after a grab.** The new job `early-fakes` (Fake episode check) looks every half hour. With Sonarr's webhook set to On Grab it also looks 40 and 100 seconds after each grab.
- **Imported fakes have a button.** To fix shows both sizes and what is really in the file. **Remove this fake…** deletes that one file after a red confirm and blocklists its release.
- **Imported fakes can go by themselves. This is off.** Settings → Rules → Queue cleaning rules turns it on. At most two a day, each with a notification, into Sonarr's Recycle Bin. Without a Recycle Bin nothing goes, and never a movie.
