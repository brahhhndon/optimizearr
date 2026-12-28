**Leaving Soon**

- **A play on any of your media servers now keeps a title.** With Plex and Jellyfin (or Emby) both set up, a library asked only
  its own server, so a movie watched yesterday on the other one could still be deleted. Without Tautulli, Plex tells only its
  own account's plays, and the page says so.
- **A second server that is off or empty now stops the sync and the delete,** and the page says which one. To leave a Jellyfin or Emby
  out, turn its **Read watch history** off. The page then says that its plays aren't counted. Plex can't be left out.
- **On Jellyfin 12, a title in a collection should no longer vanish from Leaving Soon's list.** It asks for the titles themselves now, not
  the collections. Not tried on a real Jellyfin 12 yet.
- **What a server can't tell is named:** Plex titles without an id, home video libraries, and played episodes under no show. For
  Leaving Soon, a title that was started counts as played even when the server's play count says 0.
