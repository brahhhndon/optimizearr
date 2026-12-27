**Queue**

- **Force import… no longer puts a broken download over a good file.** Radarr and Sonarr call a broken file a "sample" and delete
  your current file before they import. A "sample" is now refused when the library has a file already.
- **Force import… names the file it replaces,** and says if it goes to the Recycle Bin or is gone for good. If that changed
  since you looked, nothing is imported.
