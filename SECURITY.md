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
  They are saved as they are, not encrypted.
- The page process never uses a key to call an arr, a media server or a download client: anything that talks to one
  runs `arrtool.py` as a subprocess. It never shows a saved key or writes one to a log.
- It can read the keys, though: they are in its environment and in `secrets.json`, and a key you save passes through
  it. Whoever controls that process has them. The only secrets it sends itself are a notification target's own, to
  that target.
- The page's lookups (a title page, Explain, Why not, Wanted) go to one long-lived `arrtool.py lookup-worker`
  subprocess (1.1.2). It holds the keys while it runs, answers only those four reads with checked fields, and ends
  after 10 minutes without a lookup. `service.lookup_worker: false` makes each lookup a run of its own instead.
- Keys are redacted from logs, plans, journals, error messages and the support bundle.
- An app's address never holds a login (`http://name:password@host`): such an address is refused, and pages, logs and the
  support bundle show it without the login. Up to 1.2.0, a key variable ending in a line break, or such an address, could
  put the key or the password in an error's text. If you shared logs or a support bundle, search them for `Invalid header
  value` and `nonnumeric port`, and change what you find there in that app.
- Of a torrent's tracker address only the host is kept or shown: on a private tracker the rest often holds your passkey. Up to
  1.2.5, `queue-clean.json`, `/api/queue`, queue cleaning's journals and the state database held it whole for each torrent
  queue cleaning listed (qBittorrent, Transmission and rTorrent). If others could read your pages or your `/config` folder,
  get a new passkey after the update, and give it to the torrents you already have. Your tracker says how.
- An app's own words can quote an address with a key in it, so each address in them is cut to its host. Up to 1.2.5 three
  reports kept them whole. In the Apps check (`fleet.json`, `/api/fleet`, `/fix`), Radarr or Sonarr can quote its request to
  SABnzbd, with SABnzbd's API key. In the Usenet check (`usenet-audit.json`, `/fix`), SABnzbd names a download added by address
  after that address, often with your indexer's API key. The queue report (`queue-clean.json`, `/api/queue`) and queue
  cleaning's journals can hold such a name too. If others could read your pages or your `/config` folder, make new keys in
  SABnzbd and at the indexer after the update. Then put SABnzbd's new key in Radarr, Sonarr, Optimizearr and every other app
  that uses it, and the indexer's in Prowlarr or your apps: until then they can't connect.
- If only you can read your pages and `/config`, you need no new keys. Journals from before the update
  keep these addresses until they expire (180 days unless you changed it; the state database's copy of them ends with 1.3.0), and an old report file does until its job runs
  again. So don't share a copy of `/config`.

**The page:**
- It is locked until you choose how it is protected: a password, `OPTIMIZEARR_TOKEN` on the container, or **No login on
  this network**. Until then every page is the one that asks, every API and button answers 401, and only `/healthz`,
  the stylesheet, the font and the icons are served. Scheduled jobs run as configured, and webhooks keep their own
  secret: the lock is on the page, not on the service.
- `/version` gives only the version number, with no login, to a direct request from your own network, by the same rule as
  **No login on this network** below, so with the same limits. Anyone else gets the answer of an unknown address.
- **No login on this network** lets anyone on your network read every page, stage changes and run the jobs that only
  read, hide rows and stop the upgrade search. Every press that changes an app, a key or a setting still needs a
  password; jobs you turned on keep running. It is meant only for a direct connection from a private, loopback or
  link-local address. A public address, a `trusted_proxy` address, a request with
  any proxy header (`X-Forwarded-For`, `Forwarded`, `Via`, `CF-…` and the like, an empty one too) or with a header line
  that can't be read, and a page opened at a public IP address all get "this address needs a password".
- What it can't tell apart, so what counts as home:
  - a proxy or tunnel on your network that adds no header at all;
  - a caller Docker or the router shows with its own private address, when the request names a home address or a listed
    host in its `Host` header. Docker Desktop, OrbStack and rootless Docker can show every caller that way, a port
    forwarded from the internet included. The caller writes `Host`, so it proves nothing;
  - a VPN or a Tailscale subnet route that shows its own home address, a guest network with private addresses, and one
    person at home from another.

  Set a password if any of these is possible.
- **Password for me, home can look** (off until you turn it on, Settings → Login) lets anyone at home read what a viewer
  login reads, with no password. Settings and every change still need yours. It is stricter than the rule above: a
  request from Docker's own address, from an address that ends in .1 or .254 (where a router usually is), from the server
  itself, over IPv6, or to a name that isn't a home name gets the login page. It does nothing on Docker Desktop, OrbStack,
  WSL, rootless Docker or Podman, and Kubernetes, which hide who calls.
- **Don't turn it on when the port is forwarded to the internet, or a proxy or tunnel stands in front.** A router can show its own
  address for forwarded traffic. If that ends in neither .1 nor .254, a stranger counts as home: a container on Docker's
  bridge network can't ask for the router's address. nginx (from 1.29.7), HAProxy and a tunnel that only passes the
  connection on (frp, `ssh -R`) can hand a request over with nothing that shows them.
- It can't tell these from home either: a VPN with a home address, other containers on the server, Docker Swarm's shared
  ports, and guests, also on a network of their own that can reach the server. Leave it off if one can bring strangers.
- While it is on, another web site can make a browser at home load a slow page here or start a look-up. It can't read the answer.
- The names of people who requested something show only to the owner's login.
- Webhooks don't use that rule. They refuse a public address and any proxy header, but they can't see a forwarded port
  that Docker shows as its own address: there only the secret in the URL protects them. They can be made only on a page
  with a login.
- If `secrets.json` can't be read, the page stays locked and says so. It never falls back to no login.
- Setting the first password, or choosing No login on this network, takes a one-time setup code that the service prints in its log at start (and keeps,
  mode `0600`, as `setup-code.txt` in the state folder). Someone else on the network can't claim the page first.
  `OPTIMIZEARR_TOKEN` on the container is the other way to give the page a login; no password can be set while it
  is.
- Once there is a login, every page and API needs it (`service.token_for` `"all"`, the default). `/healthz` stays
  open. `"token_for": "post"` protects only the actions and leaves the pages readable by anyone who can reach them.
- Login cookies are `HttpOnly`, `SameSite=Strict`, different at every login, and expire on the server after 30
  days. The owner's Log out, or a new password, ends every session; a viewer's Log out ends only that browser's. The `Secure` flag comes from `service.secure_cookies`, or
  from a listed `trusted_proxy` that says the browser used HTTPS; a client's own `X-Forwarded-Proto` is ignored.
- Wrong passwords, tokens and webhook secrets cost one second each and are limited per client address, so a flood
  from one address never locks anyone else out. Passwords are hashed with PBKDF2-SHA256 at 600,000 rounds (older
  hashes are moved to that at the next login).
- At most 64 requests are handled at once, and a client gets 20 seconds to send its request headers.
- Settings, every write, every confirm and the login work fully without JavaScript. A few views that only show or draw
  (the Trends chart across libraries) need it, and say so. From 1.1.0 most pages also load the page's own script,
  which makes them quicker to use. It is first-party: a few modules under `ui/js`, served from the page's own address, with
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
- A viewer login (password or token) can see every page except Settings and press nothing, apart from the theme and
  page-width switches, which change only that browser's own cookie.

**Security headers:**
- Every answer carries the Content-Security-Policy (above), `X-Frame-Options: DENY`, `X-Content-Type-Options:
  nosniff`, `Referrer-Policy: same-origin` and `Cross-Origin-Resource-Policy: same-origin`.
- One answer is different: the confirm page that the in-page confirm dialog frames (the dialog is off by default). It
  gets `X-Frame-Options: SAMEORIGIN` and `frame-ancestors 'self'`, so only Optimizearr's own page can frame it.
- Browsers send Fetch Metadata headers (`Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-User`) to HTTPS and
  localhost pages. Page script can't set them. Plain HTTP on a LAN address gets none. Safari sends the first two and not
  `Sec-Fetch-User`.
- Where they are sent, the final POST of a confirm page (`confirmed=1`, or a danger tick box's `understood=1`) must
  be a navigation a person started: `Sec-Fetch-Mode: navigate`, `Sec-Fetch-User: ?1`, and a same-origin
  `Sec-Fetch-Site`. A script's `fetch()` or `form.submit()` doesn't pass.
- `service.fetch_metadata_gate` sets what happens to one that doesn't pass. `"report"`, the default for now, writes
  a line in the service log and lets it go on. `"enforce"` refuses it with a 403, and with it every confirm opened in
  Safari over HTTPS. That is on purpose: "can't tell" doesn't count as a press.
- A request with no Fetch Metadata (plain HTTP, curl, an older browser) is treated exactly as before: the login and
  the same-origin check decide.
- Page script may POST only to a short fixed list of 19 routes, `JS_POSTS` (in `service_parts/19_ui_extras.py`, and
  the same list in `ui/js/lib/net.mjs`; a test compares them):
  - the page-width and theme cookies (`/ui/width`, `/ui/theme`);
  - Hide and Show again on To fix, one row or the ticked rows (`/fix/ignore`, `/fix/ignore-bulk`), and Setup's Hide
    (`/status/hide-setup`);
  - Run now, Run all and Check again of jobs that only read (`/jobs/run`), and Stop upgrade search
    (`/api/stop-sweep`);
  - Up, Down and Place on the Ladder (`/changes/custom-tier`, `/changes/legacy`,
    `/changes/legacy-step`, `/changes/rank-place`);
  - the Changes staging buttons (`/changes/move`, `/changes/format-choice`, `/changes/overlay`,
    `/changes/overlay-bulk`, `/changes/score`, `/changes/decision`), and Unstage of one staged change
    (`/changes/remove`, always with the digest of the change the page showed: a list that changed since is refused);
  - Search now (`/act/search-now`).
- Only the last one writes to an app, and the owner approved that one exception on 2026-12-18. It sends one search
  for one title, one season or one episode in one library to Radarr or Sonarr, through the same checks, limits and
  journal as the page's own button. None of the others writes to an app, a download client, a file or the config.
  A staged change still waits for plan and Apply.
- Each of those routes takes from script only its one in-place shape (one row, one read-only job, one place). Any
  other form on them stays a form you press.
- `service.confirm_dialog` (off by default) opens an `/act` button's confirm in a box on the page, over HTTPS or
  localhost only. It needs `service.fetch_metadata_gate: "enforce"`. The config check refuses it without. The confirm is the same server page, loaded in a frame, with no script. Its button opens in the
  whole tab, so the "a person pressed this" check still applies. Only that confirm, asked for by that frame, may be
  framed, and only by the page itself. When the answer isn't a confirm (the login has ended, a refusal), the frame
  gets a small fixed page instead: no script, no form, "Nothing was done" and a link that opens in the whole tab.
  The login page itself is never framed.
- Script marks its requests with an `X-Optimizearr-Fetch` header. A request with that header, or one the browser
  says isn't a navigation (`Sec-Fetch-Mode` other than `navigate`), gets a 403 on any other route.
- Script never confirms: such a request that carries `confirmed=1` or `understood=1` gets a 403 on every route.
  Every write that needs a confirm stays a form you press.
- On plain HTTP the browser sends no Fetch Metadata, so the check above sees a script only by its
  `X-Optimizearr-Fetch` header. There the guard is the Content-Security-Policy: only the page's own script can run,
  and no page that carries a confirm loads script.

**Writes:**
- Every write is a fixed shape with its own gate in code. They are listed in
  [docs/write-gates.md](docs/write-gates.md).
- Format, score, profile and naming changes go plan → apply → verify. `apply` refuses a stale plan.
- Page buttons that change something show a confirm page first and are journaled before they are sent; the
  Activity log lists them. The big confirms (Apply, a Settings save with a danger tick box, removing a saved key, the
  viewer token and password, a webhook's Rotate and Remove) also need that confirm page's own single-use token, kept in
  memory for 10 minutes, so a bare `confirmed=1` POST writes nothing. What each one can undo: [docs/safety.md](docs/safety.md).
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
