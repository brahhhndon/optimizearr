**Buttons and confirms**

- **"Refused" and "may have been done" now mean the same everywhere.** When an app, or a proxy in front of it, gives no
  clear answer to a change, the page and the Activity log say it may or may not have been done and where to look. It is
  never sent again by itself.
- **A login page is never counted as done.** When a proxy's login page answers instead of the app, the change is shown
  as failed, with what to check. This covers Plex, Jellyfin, Emby, Seerr, Bazarr, SABnzbd, cross-seed and qBittorrent.
- **Clear in Seerr looks twice.** Seerr answers "not found" for some deletes that failed. The request is now read again,
  and the page says whether it is still there.

**Notifications**

- **A login page is a failed delivery.** Send test and the Delivery log say so, instead of "sent".

**For contributors**

- **A Managed library takes only listed writes.** A new write to Radarr or Sonarr needs a row in `MANAGED_WRITES`, and a
  new writer needs one in `tests/test_write_answers.py`; both fail closed.
