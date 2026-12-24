**Login**

- **Searched first, Take a backup now and the deleted file check's Run now need a login**, as every other save does.
- **Many saves in a row no longer push out older config copies** or the last Apply's backup.
- **The page and the docs say when "No login on this network" isn't safe**: with Docker Desktop, OrbStack or rootless
  Docker, and behind a proxy or tunnel that hides the caller. Set a password there.
- **Correction to 1.1.5:** dashboards and `/metrics` are refused until you choose a login, and then need a token
  (yours or a viewer's), except with "No login on this network". A webhook through any proxy is refused.
- **Correction to the docs:** the page can read your keys. It never shows, logs or uses one itself.

**Alerts**

- **Discord takes our alerts again**: they now name Optimizearr as the sender. A message Cloudflare blocked is said as that,
  not as a wrong webhook, and a service it can't reach isn't called blocked.
- **A daily digest whose time falls in quiet hours is sent when they end.**
- **Low alerts make no sound on Discord, Telegram and Gotify too.**
