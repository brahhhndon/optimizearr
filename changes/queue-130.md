**Queue cleaning**

- **Nearly finished torrents that stopped now go after 3 days.** Only if you set Leave alone past: a stalled one over it without a new byte for 3 days is removed with its data, blocklisted and searched again. To keep them, set Give up on those after (days) to 0 on Settings → Rules.
- **It can clean up what it left in qBittorrent.** Turn removing leftovers on… (Settings → Rules, off) deletes a stalled torrent it takes off a queue from this version on but has to leave, once nothing keeps it there. Then its release is blocklisted and searched again.
- **More empty torrents can go.** A stalled torrent at 0 bytes used to stay when no finished torrent shared its folder. Now an unfinished one with data there shows that the folder is right.
- **RARBG_DO_NOT_MIRROR.exe is no malware.** That marker file, under 1 KB and beside a real video, no longer has a good release removed. Any other program file still does.

**Queue page**

- **Queue is one list.** Each download stands there once: Needs you, Stuck, Left behind, Downloading, Just added, each with its count. Now is what the client says. Next says what happens and about when: "Removed about 17:44 if nothing comes in. Strike 2 of 3".
- **It says why a torrent stays.** "Nothing is downloaded yet" instead of "its files aren't readable here", and for one left in the client what took it off, and whether it was blocklisted and searched again.
- **The same release again is no regret.** A removal is not listed as a mistake when the same release came in later, or one that only scored lower for sound or a season pack.
- **Names with an apostrophe read right**, without `&#039;`.
