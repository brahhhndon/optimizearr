# Installing on TrueNAS

Optimizearr isn't in the TrueNAS apps catalog. It runs fine as a **Custom App**, which takes any container image. This
page is for TrueNAS 24.10 and later, where apps run on Docker. The wording of the screens below is from the TrueNAS
documentation for the Custom App screens; your version may move a field.

There are two ways in. **Install via YAML** is shorter and keeps the stop timeout the upgrade search needs; the
**Custom App** form does the same by hand.

## Before you start

- **A dataset for its config.** Make one, for example `tank/apps/optimizearr` (mounted at
  `/mnt/tank/apps/optimizearr`). It holds `instances.json`, `overlay.json`, keys saved on the page (`secrets.json`,
  mode 0600) and the state and history. Nothing else on the pool is needed.
- **Keep the dataset local.** Use a dataset on the NAS itself, not an NFS or SMB mount of another machine. The state
  database needs a local disk for WAL ([the state database](safety.md#the-state-database)).
- **The addresses of your Radarr and Sonarr.** Each TrueNAS app runs in its own Docker network, so Optimizearr can't
  reach `http://radarr:7878` by name. Use the TrueNAS server's LAN IP and the port the arr app publishes (shown on its
  card under Apps; catalog apps often use a port other than 7878 and 8989). Open that address from a browser to check.
- **What changes off Unraid.** The connection is `static`. During an upgrade search the cache-pool, mover and parity
  guards read Unraid and are skipped; every other check still runs: the queue, free space at the root folders, the
  arrs' health, indexer limits, quiet hours and your caps (and `sweep.disk_guards`, if you set them). A ZFS
  scrub isn't seen: keep the upgrade search out of its window with `sweep.quiet_hours`.

## Install via YAML

Apps → **Discover Apps** → the ⋮ menu next to **Custom App** → **Install via YAML**. Name it `optimizearr` and paste,
with your dataset path and time zone:

```yaml
services:
  optimizearr:
    image: ghcr.io/brahhhndon/optimizearr:latest     # or pin a version, e.g. :v1.2.10
    restart: unless-stopped
    stop_grace_period: 70s          # lets the upgrade search end its batch on a stop or update
    environment:
      TZ: UTC                       # your time zone, e.g. America/New_York: job times are local to it
      PUID: "568"                   # TrueNAS's apps user and group own what it writes
      PGID: "568"
    volumes:
      - /mnt/tank/apps/optimizearr:/config
      # optional, for storage-audit, torrent-audit and integrity-scan; read-only is enough:
      # - /mnt/tank/media:/host/media:ro
    ports:
      - "8484:8484"
```

**Save** pulls the image and starts it. The keys go in later, on the page (below), not in this YAML.

## Or with the Custom App form

Apps → **Discover Apps** → **Custom App**:

| Section | Field | Value |
|---|---|---|
| Application Name | Application Name | `optimizearr` |
| Image Configuration | Repository | `ghcr.io/brahhhndon/optimizearr` |
| | Tag | `latest`, or a version such as `v1.2.10` to update on purpose |
| Container Configuration | Timezone | yours: job times are local to it |
| | Environment Variables | `PUID` = `568`, `PGID` = `568` |
| | Restart Policy | Unless Stopped |
| | Disable Builtin Healthcheck | leave off: the image checks itself on `/healthz?live=1` |
| Security Context Configuration | Custom User | leave off: the container starts as root only to give `/config` to `PUID:PGID`, then runs as that user |
| Network Configuration | Ports | Host Port `8484`, Container Port `8484`, TCP. Leave Host Network off |
| Portal Configuration | | Protocol HTTP, Port `8484`: adds a **Web UI** button |
| Storage Configuration | | Type **Host Path**, the dataset above, Mount Path `/config` |
| | (optional) | Type **Host Path**, your media dataset, Mount Path `/host/media`, **Read Only** on |

The form has no stop timeout, so on a stop or update TrueNAS waits only its default time before it kills the
container, which can cut an upgrade search's batch or a pressed button's work short. **Install via YAML** with
`stop_grace_period: 70s` gives them the minute they need to end.

Don't open port 8191 unless you turn on the Cloudflare cookie cache ([cloudflare.md](cloudflare.md)).

## First start

1. The first start writes `instances.json` and `overlay.json` into the dataset, from the shipped examples, with two
   libraries (one Radarr, one Sonarr), both **Read only** (`mode: protect`). Nothing is written to your arrs.
2. Open `http://<TrueNAS IP>:8484` (or the **Web UI** button). The first page asks how the page is protected: set a
   password (recommended), or choose **No login on this network**. Both ask for a one-time setup code: it is in the
   app's container logs (the app's page under Apps → Installed) and in `state/setup-code.txt` in the dataset. It is
   deleted once used. The setup wizard opens next.
3. **Libraries (step 2):** with a static connection the wizard can't look for arrs, so each library gets a row: its
   address from *Before you start* and a key field. Paste the key from the arr's Settings → General and press **Save
   and test** (or type the keys and press Next, which saves and tests them too): each key is tested at once, saved in
   `secrets.json` (0600) under the variable the config names (`RADARR_API_KEY` and `SONARR_API_KEY` in the example)
   and never shown again.
4. **Profiles (step 4):** with the keys saved, **Read the profiles** and tick the quality profile(s) your titles use.
   A key can be changed later on Settings → Keys. You could instead add `RADARR_API_KEY` and `SONARR_API_KEY` as
   environment variables on the app, but TrueNAS then keeps them in the app's settings, where anyone with TrueNAS
   admin can read them on its Edit screen.
5. Then the same order as everywhere ([install.md](install.md)): review and apply the plan on **Changes to apply**, wait
   for the config check to pass, do the **Naming fix**, then **Require x264 in the name**, and only then turn on the
   upgrade search on Settings → Schedule.

The naming fix's commands run in the container's shell, as `568:568`. From the TrueNAS shell:

```bash
sudo docker ps --format '{{.Names}}' | grep optimizearr       # the container's name, e.g. ix-optimizearr-optimizearr-1
sudo docker exec -u 568:568 <that name> python3 /app/arrtool.py --config /config/instances.json rename-plan
```

The page's **Naming fix** (Mis-scored files → Naming fix) does the same steps with a confirm page each; use that
first.

## Updating and removing

- **Update:** with `latest`, the app's **Update** (or Edit → Save) pulls the newest image. With a pinned version,
  change the tag. The config and state stay in the dataset.
- **Remove:** delete the app, then the dataset if you want it gone. To put Radarr and Sonarr back as they were before
  Optimizearr wrote to them, restore the earliest `pre-apply` backup first
  ([install.md](install.md#undoing-and-uninstalling)).

## Keep it on your LAN

Don't publish port 8484 through a tunnel or a reverse proxy open to the internet. To reach it from elsewhere, use a
VPN to your LAN, or put it behind your own login (see [integrations.md](integrations.md#under-a-path-on-a-reverse-proxy)
and [status-page.md](status-page.md#single-sign-on-behind-authentik-or-authelia-forwardauth)). Dashboards read it on
the LAN: [dashboards.md](dashboards.md).
