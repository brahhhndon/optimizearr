---
name: Scoring or tier report
about: A release or file got the wrong tier or score
labels: scoring
---

**The exact release title**
(from Radarr/Sonarr History or the queue)

```
```

**What the arr parsed**
The output of `/api/v3/parse?title=<the title>` from Radarr or Sonarr (the matched custom formats are enough):

```
```

**What tier or score you expected, and why**


**Release or file?**
- [ ] The release scored wrong when it was grabbed
- [ ] The file on disk scores differently from its release (often the file name lacks the codec or group: see
  docs/diagnostics.md)

<!-- Please leave out API keys, host names and IP addresses. -->
