# Security

## Reporting a vulnerability

Please report it privately: on GitHub, open this repository's **Security** tab and choose **Report a
vulnerability**. Don't open a public issue for it. Say what an attacker can do, what they need (a login, the LAN, a
webhook), and how to reproduce it. Leave out your API keys, host names, IP addresses and library lists.

Fixes land on `main` and in the next image. There are no back-ported releases.

## What the tool is built to guarantee

Optimizearr is meant for a home LAN. It is not meant to be reachable from the internet.

**Keys:**
- Arr, media-server and client keys come from environment variables, or from the page's Settings. Settings saves
  them in `secrets.json`, next to the config, mode `0600`.
- The page process never holds a key. Anything that talks to an arr, a media server or a client runs `arrtool.py`
  as a subprocess.
- Keys are redacted from logs, plans, journals, error messages and the support bundle.

**The page:**
- It has no login until you set a password on Settings, or `OPTIMIZEARR_TOKEN`. Until then every write button is
  off, and anyone who can reach the page can read it.
- Setting the first password takes a one-time setup code that the service prints in its log at start (and keeps,
  mode `0600`, as `setup-code.txt` in the state folder). Someone else on the network can't claim the page first.
  `OPTIMIZEARR_TOKEN` on the container is the other way to give the page a login; no password can be set while it
  is.
- Once there is a login, every page and API needs it (`service.token_for` `"all"`, the default). `/healthz` stays
  open. `"token_for": "post"` protects only the actions and leaves the pages readable.
- Login cookies are `HttpOnly`, `SameSite=Strict`, different at every login, and expire on the server after 30
  days. Log out, or a new password, ends every session. The `Secure` flag comes from `service.secure_cookies`, or
  from a listed `trusted_proxy` that says the browser used HTTPS; a client's own `X-Forwarded-Proto` is ignored.
- Wrong passwords, tokens and webhook secrets cost one second each and are limited per client address, so a flood
  from one address never locks anyone else out. Passwords are hashed with PBKDF2-SHA256 at 600,000 rounds (older
  hashes are moved to that at the next login).
- At most 64 requests are handled at once, and a client gets 20 seconds to send its request headers.
- Every page works fully without JavaScript. From 1.1.0 most pages also load the page's own script, which only
  makes them quicker to use. It is first-party: a few modules under `ui/js`, served from the page's own address, with
  Preact and htm vendored there and pinned by hash. Nothing comes from a CDN, and the image has no Node.
- Two Content-Security-Policies, both starting with `default-src 'none'`:
  - A page that loads the script gets `script-src 'self'` and `connect-src 'self'`, with no `unsafe-inline`, no
    `unsafe-eval`, no nonce and no host. No inline script, no `on…=` attribute and no `eval` can run. Trusted Types
    are required, with no policy, so where the browser enforces them script can't turn a string into HTML.
  - Every other page allows no script at all: every confirm page, the login, the setup code, a secret shown once
    (the viewer token, a webhook URL), and any page with a password or key box.
- Styles come from one stylesheet on the page's own origin (`style-src 'self'`, cached by its hash) and inline
  `style` attributes; pages are gzipped when the browser asks for it.
- After a login the page goes back to the page that asked for it only when that is a plain path of its own (no
  scheme, no host, no `//`, no backslash).
- POSTs must come from the same origin. Unknown `Host` names get a 421, to stop DNS rebinding.
- Every value on the page is escaped.
- A read-only viewer login (password or token) can see every page except Settings and press nothing.

**Security headers:**
- Every answer carries the Content-Security-Policy (above), `X-Frame-Options: DENY`, `X-Content-Type-Options:
  nosniff`, `Referrer-Policy: same-origin` and `Cross-Origin-Resource-Policy: same-origin`.
- Browsers send Fetch Metadata headers (`Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-User`) to HTTPS and
  localhost pages. Page script can't set them. Plain HTTP on a LAN address gets none.
- Where they are sent, the final POST of a confirm page (`confirmed=1`, or a danger tick box's `understood=1`) must
  be a navigation a person started: `Sec-Fetch-Mode: navigate`, `Sec-Fetch-User: ?1`, and a same-origin
  `Sec-Fetch-Site`. A script's `fetch()` or `form.submit()` doesn't pass.
- `service.fetch_metadata_gate` sets what happens to one that doesn't pass. `"report"`, the default for now, writes
  a line in the service log and lets it go on. `"enforce"` refuses it with a 403.
- A request with no Fetch Metadata (plain HTTP, curl, an older browser) is treated exactly as before: the login and
  the same-origin check decide.
- Page script may POST only to a short fixed list, `JS_POSTS` in service.py: the page-width cookie, Hide and Show
  again of one To fix row, Run now of a job that only reads, Stop upgrade search, Up and Down on Ranks → Organize,
  and the Changes staging buttons. None of them writes to an app, a download client, a file or the config. A staged
  change still waits for plan and Apply.
- Each of those routes takes from script only its one in-place shape (one row, one read-only job, one place). Any
  other form on them stays a form you press.
- `service.confirm_dialog` (off by default) opens an `/act` button's confirm in a box on the page, over HTTPS or
  localhost only. The confirm is the same server page, loaded in a frame, with no script. Its button opens in the
  whole tab, so the "a person pressed this" check still applies. Only that confirm, asked for by that frame, may be
  framed, and only by the page itself.
- Script marks its requests with an `X-Optimizearr-Fetch` header. A request with that header, or one the browser
  says isn't a navigation (`Sec-Fetch-Mode` other than `navigate`), gets a 403 on any other route.
- Script never confirms: such a request that carries `confirmed=1` or `understood=1` gets a 403 on every route,
  over plain HTTP too. Every write that needs a confirm stays a form you press.

**Writes:**
- Every write is a fixed shape with its own gate in code. They are listed in
  [docs/write-gates.md](docs/write-gates.md).
- Format, score, profile and naming changes go plan → apply → verify. `apply` refuses a stale plan.
- Page buttons that change something show a confirm page first and are journaled before they are sent; the
  Activity log lists them. What each one can undo: [docs/safety.md](docs/safety.md).
- Destructive buttons are off by default, capped per confirm, re-checked right before each send, and never run on a
  schedule.
- Some jobs write on a schedule once you turn them on, each off by default: the upgrade search (searches, with
  `sweep.repair_quality` a file's quality label, and with `cross_seed.trigger_after_upgrade` a search request to your
  cross-seed), `repair-imports` (a file's release group, and a rename), `plex-addedat` and `media-addedat` (a date added
  put back), `leaving-soon` (its collection in the media server), `detect-deletions` (a Refresh), `mover-pause` and
  `space-pause` (they stop and start torrents), and the torrent tag and category jobs (`qbit-tag`,
  `qbit-signals`, `qbit-category`), which stay report-only until their own `apply`. Queue cleaning runs by default
  but only reports until you set `service.jobs.queue-clean.apply`; then it removes stuck downloads on its schedule,
  never Usenet data or a cross-seed's shared files, and nothing at all in a run that would remove more than 25. No
  scheduled job deletes a library file.
- The tool never deletes Usenet downloads (`usenet/complete`, `usenet/incomplete`), never writes to an instance in
  `protect` mode outside the listed exceptions, and never changes a credential or login setting in another app.

**Reverse proxies and single sign-on:**
- Keep the page on your LAN, or behind your own authentication.
- For ForwardAuth (Authentik, Authelia), set `service.trusted_proxy` with the proxy's CIDRs and its user header. The
  page trusts that header only from those addresses.
- Add every host name you use to `service.allowed_hosts`.
- Never publish the Cloudflare cookie cache (port 8191) or a webhook URL through a tunnel or reverse proxy.
- To serve the page under a path, set `service.url_base` (see [docs/integrations.md](docs/integrations.md)).

**What leaves your server:** no telemetry. The service calls the apps in your config and your notification targets; with the
Cloudflare cache on, it also sends one plain request to an indexer site Prowlarr asked for, to check its cookies.
Two read-only jobs that are **on by default**, trash-watch and dict-watch (daily), download TRaSH Guides' and
Dictionarry's public files from GitHub to compare with your tiers; nothing is sent and nothing is applied. To make no
outbound calls at all, turn them off (`service.jobs.trash-watch.enabled` and `service.jobs.dict-watch.enabled`
set to false, or Settings → Schedule). profile-templates (off by default) downloads their
quality-profile templates the same way. The update check is **off by default**; when on, it asks GitHub once a day for
this project's latest release and sends nothing about your server. Notification targets get only the kind of alert
unless you set `"details": true` on one (the legacy `notify.ntfy_url`, a private topic, gets the full text; [docs/notifications.md](docs/notifications.md)).

## Out of scope

- An attacker who already has the page's owner login, a shell on the host, or write access to the config folder.
- Problems in Radarr, Sonarr, Prowlarr, Plex, Jellyfin, Emby or a download client themselves. Report those to their
  projects.
