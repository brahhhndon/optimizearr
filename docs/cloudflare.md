# Cloudflare cookie cache (Byparr, FlareSolverr)

Prowlarr's FlareSolverr proxy forgets the cookies after every solve, so each search on a Cloudflare-protected indexer
starts a fresh browser in your solver: slow searches, a busy CPU, and a lot of challenges from one IP. Turn on the
cache and Optimizearr sits between Prowlarr and the solver: it solves each site **once** and reuses the cookies while
Cloudflare still accepts them, runs one solve per site at a time, caps how many browsers run at once, and backs a
failing site off so your IP keeps its standing. If a site won't accept replayed cookies, the cache stops caching that
site, so cached cookies **never make a site worse than the solver alone**. While a site backs off, the
[upgrade search](upgrade-search.md) waits instead of collecting rejections. It is one more hop, though: while this
container restarts, updates or is in safe mode, Prowlarr's Cloudflare indexers fail. If it will be down for long, point
Prowlarr's FlareSolverr proxy back at the solver.

It needs a solver behind it, [Byparr](https://github.com/ThePhaseless/Byparr) or FlareSolverr; it doesn't solve
anything itself. No solver, or no Cloudflare indexers? Leave the `cloudflare` block out: nothing listens on port
8191, and the rest of Optimizearr works the same.

## Why a cache

Prowlarr's FlareSolverr proxy keeps only the user agent between requests, never the cookies, so every search on such an indexer launches a fresh browser in the solver. With `"proxy": true` the container runs a small cookie cache (`cfcache.py`, standard library only) between Prowlarr and the solver. It speaks the same `/v1` API and:

- reuses solved cookies per site until they expire, first checking with one plain request that Cloudflare still accepts them;
- runs one solve per site at a time, so requests arriving together share it;
- caps how many browsers the solver runs at once (`max_concurrent_solves`, 1 by default);
- backs a site off after repeated failures (10 minutes, doubling up to 2 hours), which protects your IP's standing with Cloudflare;
- drops third-party cookies from the solver's answer;
- stops caching a site for 6 hours if Cloudflare rejects freshly solved cookies on replay, so it never does worse than the solver alone.

While any site is backing off, the upgrade search waits. More searches would only collect rejections. `fleet`, `doctor` and the Apps page show the cookie hit rate, the sites backing off and failed solves.

## Turn it on

**From the page (1.0.7):** when **Look for apps** (Settings → Integrations) finds Byparr or FlareSolverr, a
**Cloudflare cache** card there offers **Turn on the Cloudflare cache with Byparr…**, with the solver's address filled
in. Its confirm page saves `proxy` and `solver_url` (every other key stays); restart the container, then do step 3.
Once it is on, the card shows the hit rate the last Apps check read and **Turn the Cloudflare cache off…**.

**By hand:**

1. In `instances.json`:

   ```json
   "cloudflare": {"proxy": true, "solver_url": "http://byparr:8191"}
   ```

   `solver_url` is the solver as this container reaches it. On Unraid's custom network that is its container name, for example `http://byparr:8191` or `http://flaresolverr:8191`.
2. Restart the container. The log says `Cloudflare cache on port 8191 -> …`.
3. In Prowlarr → Settings → Indexers, edit the FlareSolverr proxy and set Host to `http://optimizearr:8191`. Keep its tag, so the same indexers use it.

   Prowlarr reaches the cache on the custom Docker network it shares with Optimizearr, by container name
   (`http://optimizearr:8191`): no port mapping is needed. Container names only resolve on a custom network that
   Optimizearr, the arrs and the solver all share; on the default `bridge` network (the Unraid template's starting
   point) they don't. On Unraid, Docker → Optimizearr → Edit → Network Type: pick the arrs' custom network, then
   Apply. The template has no port entry for 8191 on purpose: a port entry with a blank host port makes Docker publish
   8191 on a random host port, open to your LAN. To reach the cache from the LAN instead (Prowlarr on another host or
   network), add a port mapping for 8191 yourself (Add another Path, Port, Variable…, container port 8191, a host port
   you choose) and set Host to `http://<server IP>:<that port>`. Keep it on your LAN.
4. Check it end to end against an indexer's site:

   ```bash
   docker exec optimizearr python3 /app/cfcache.py selftest https://<indexer site>/
   ```

   PASS means the second request was served from the cache without launching a browser.

`config/instances.example.json` shows the common settings. The rest (`validate_cached`, `bypass_hours`, `fresh_reject_threshold`, timeouts) have defaults that suit most setups. The block is read once at start, so a change needs a container restart. `/stats` (JSON) and `/health` are on the same port. It listens on the same address as the status page (`service.bind`). Don't expose port 8191 outside your LAN: there is no login on it.

**See how it is doing:** Apps, `fleet` and `doctor` show the cookie hit rate, the sites backing off and failed solves;
`http://<host>:8191/stats` shows, per site, how old its cookies were when Cloudflare stopped accepting them. Indexers
shows a backing-off site next to the indexer whose URL it matches ([trends.md](trends.md#indexers)). Installing
the container: [install.md](install.md).

## Private addresses

The cache takes at most 256 connections at once, 128 of them from one address, and a request has 20 seconds to arrive
whole (since 1.3.0). How long a solve takes doesn't count. Past a limit the answer is 503.

The cache only fetches, and only asks the solver for, public `http`/`https` sites. A request for a URL whose host resolves to a loopback, private (10.x, 172.16–31.x, 192.168.x), link-local (169.254.x, cloud metadata), CGNAT or other non-public address gets HTTP 400 without reaching the solver, and its own cookie checks don't follow redirects to such addresses or to non-http schemes. Those checks also look at the address they actually connect to, so a site whose name answers with a public address first and a private one later (DNS rebinding) is still refused. A cookie Cloudflare marked `Secure` is never sent over plain `http`. This keeps anyone on your LAN from using port 8191 to read your other containers or your router. Indexer sites are public, so nothing changes for Prowlarr. The limit is on the sites requested, not on the solver: `solver_url` can be a container name or LAN address as before.

If you really do run an indexer on your own network behind a solver, turn the check off with `"allow_private_targets": true` in the `cloudflare` block (or the environment variable `ALLOW_PRIVATE_TARGETS=1` on the container) and restart.

Only the FlareSolverr commands are accepted: `request.get` and `request.post` (their URL is checked as above) and `sessions.create`, `sessions.list` and `sessions.destroy` (passed on without a URL). Any other `cmd` gets HTTP 400, because Byparr ignores `cmd` and would open the URL whatever it says. A request's own `proxy.url` must be `http`, `https` or `socks`, on a host that resolves only to public addresses, for every command (the `sessions.*` ones included): the solver sends the request, or a CONNECT, to that host and port, so a LAN address there would reach a LAN service the URL check refuses. **A proxy on your LAN (a VPN container such as Gluetun, by container name or LAN IP) needs `"allow_private_targets": true`** (or `ALLOW_PRIVATE_TARGETS=1`); without it the request gets HTTP 400 with "the proxy host … is a private or local address … needs allow_private_targets on". A proxy host that doesn't resolve is refused too.

What the check can't cover:

- **Redirects inside the solver.** Only the URL in the request is checked. If a public site redirects the solver's browser to a LAN address, the solver follows it. The cache's own cookie checks never follow such a redirect.
- **DNS that changes between the check and the solve.** The cache resolves the host, then the solver resolves it again. A host whose DNS switches to a private address in that gap gets through. Keep port 8191 on your LAN and off any tunnel.

The cache also refuses another web page reading it through DNS rebinding. A request whose `Host` is not an IP address, a container name without a dot (`optimizearr`), `localhost` or a local name (`.local`, `.lan`, `.internal`, `.home.arpa`, `.svc`, `.cluster.local`) gets HTTP 421. To reach it by another name, list it in `"allowed_hosts": ["cache.example.com"]` in the `cloudflare` block (or `ALLOWED_HOSTS=cache.example.com` on the container). `POST /v1` and `POST /cache/clear` need `Content-Type: application/json`, which Prowlarr sends; a form on another site can't, so it can't clear your cache.

Other limits: a `/v1` request body over 1 MiB gets 413; solver answers and fetched pages over 16 MiB (after decompression) count as failures; `maxTimeout` is capped at 600 seconds; a client that sends nothing for 60 seconds is disconnected. Requests that carry their own `proxy`, `session` or `cookies` go to the solver every time and are never cached.
