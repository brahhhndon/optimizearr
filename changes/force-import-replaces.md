**Queue**

- **Force import… no longer puts a broken download over a good file.** Radarr and Sonarr call a broken file a "sample" and delete
  your current file before they import. A "sample" is now refused when the library has a file already.
- **Import… and Force import… name the file they replace,** and say if it goes to the Recycle Bin or is gone for good. If
  anything changed since you looked, nothing is imported.
- **Two files for the same film or episode in one download are no longer imported together.** The second would delete the
  first.
