**Queue**

- **A stuck upgrade whose torrent has to stay in its client now stays in the queue too,** so Radarr/Sonarr still imports it when
  it finishes. A title with no file yet leaves the queue as before, so another release can come.
- **Without a `path_map`, no stuck upgrade leaves the queue by itself any more,** because its files can't be checked. Set it under
  Settings → Integrations, at your torrent client ([how](docs/download-clients.md#cross-seeds)).
