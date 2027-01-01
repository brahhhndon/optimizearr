**Buttons and confirms**

- **Replace file… works when the other library's movie folder was renamed.** It looks for that library's own file under the new
  name and goes on only when it is certain. The confirm says which folder to set there. Otherwise it refuses, as before.
- **Delete this copy… names the renamed folder** instead of saying this may be your only copy. It still refuses until the other library
  has the new folder.
- **Deletes wait for a missing file.** When another library lists a file of the same title that isn't there, it may be this very
  file, renamed or moved. So Replace file…, Delete this copy…, Replace corrupt file…, Remove this fake… and Leaving Soon now refuse,
  and name that library and the file.
- **A title in two libraries needs storage folders for both** before one of its files can be deleted here. Without them nobody can
  look whether it is one file or two.
- **Look for a missing file before you scan.** Set its right folder in that library first, then press Refresh & Scan there. A scan
  that doesn't find the file makes the library forget it, and then the delete goes ahead.
- **Radarr or Sonarr on Windows:** no storage folder can cover paths such as `D:\Movies`, so these deletes refuse a title it shares
  with another library. Delete that file in Radarr or Sonarr.
- After the update: if you keep titles in two libraries, set the storage folder of each (Settings → General → Folders).
