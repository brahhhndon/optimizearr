# Dashboards: Home Assistant, Homepage and Homarr

Optimizearr has no dashboard plugin to install. Every dashboard below reads the same small JSON file,
`/api/summary`, and `/healthz` for "is it alive". Both are reads: polling them never calls Radarr or Sonarr, because
the service answers from files its jobs already wrote. Uptime Kuma, Prometheus and Grafana are in
[integrations.md](integrations.md).

The examples use `http://192.168.1.10:8484`; put your server's address there.

## Before you start

- **Keep it on your LAN.** Each dashboard here fetches the numbers from its own server, not from your browser, so the
  dashboard needs to reach Optimizearr on the LAN and nothing more. Never publish Optimizearr's page, or a port
  forward to it, so a dashboard elsewhere can reach it. If your dashboard is published through a tunnel, the
  dashboard is what is public; Optimizearr stays behind it.
- **Use the IP address, or name the host.** The page answers only to its IP address and the host names in
  `service.allowed_hosts`; any other name gets a 421. A dashboard that calls it by a Docker name, such as
  `http://optimizearr:8484`, needs that name in the list:

  ```json
  "service": {"allowed_hosts": ["optimizearr"]}
  ```

- **Give the dashboard a viewer token, not your password.** Until you [choose a login](status-page.md#login),
  `/api/summary` answers 401. Once the page has a password (or `OPTIMIZEARR_TOKEN`), `/api/summary` needs a token too, unless you set `"token_for": "post"`. Make one on
  **Settings → Login → Viewer login → Make a token…** (it needs a page password or `OPTIMIZEARR_TOKEN` first). It
  is shown once, when it is made; only its hash is kept. Send it as `Authorization: Bearer <viewer token>` (or in an
  `X-Optimizearr-Token` header). A viewer token reads pages, `/api/*` and `/metrics`; it never opens Settings, and
  every POST it sends gets 403 (except `/ui/width` and `/ui/theme`, which change only that browser's own cookie), so a dashboard that leaks it can't change anything. **Rotate…** on the same tab makes
  a new one and the old one stops at once. `/healthz` never needs a token.
- **Polling is cheap.** Every answer carries an `ETag`, so a client that sends `If-None-Match` gets a 304 with no body
  while nothing changed. The numbers move after a job runs, not every second: once every 1 to 5 minutes is plenty.

## What `/api/summary` returns

One flat JSON object. A number is `null` until the job that feeds it has run once. Before 1.3.0 `misscored`,
`cutoff_unmet`, `queue_needs_you`, `upgrades_7d` and `to_fix` said 0 then, which read as good news.

| Field | Type | What it is |
|---|---|---|
| `ok` | true / false | the config check (`verify`) passed in the last 48 hours and no job is failing. It says nothing about `open_problems`: read both |
| `verify_age_h` | number or null | hours since the config check (`verify`) last passed |
| `sweep_state` | text | the upgrade search (`sweep`): `off`, `running`, `waiting`, `paused`, `stopping`, `stopped` or `error` |
| `searches_today` | number or null | searches the upgrade search sent in the last 24 hours (the name is kept for old dashboards); null when its history can't be read |
| `misscored` | number or null | files that score differently from their release (the libraries the audit scores; Read only ones aren't counted) |
| `queue_needs_you` | number or null | downloads waiting for you to import them |
| `upgrades_7d` | number or null | upgrades imported in the last 7 days |
| `saved_gb_30d` | number or null | GB smaller the replacements of 30 days are than the files they replaced (negative when they grew the library) |
| `free_change_gb_30d` | number or null | change in free space over the same 30 days; null when not known, or when a disk was added, removed or wiped in that time |
| `recycle_bins_gb` | number or null | GB in the Recycle Bins at the last Storage check; null when not measured |
| `x265_pct` | number or null | share of files that are x265, in percent |
| `cutoff_unmet` | number or null | titles below their profile's cutoff |
| `open_alerts` | number | alerts sent in the last 24 hours |
| `open_problems` | list of text | high alerts not resolved yet, by their alert key (`verify failed`, `fleet problems`): a stable id for automations |
| `open_problems_text` | list of text | the same problems in the page's words (`Config check failed`, `App problems`): for a message a person reads |
| `to_fix` | number or null | rows on **To fix** (ignored ones left out); null until one of its checks has run, then the rows of the checks that have |
| `to_fix_old` | number | rows of lists made before the last update, left out of `to_fix` until their check runs again |
| `to_fix_by_area` | object | the same, per area (`problem`, `queue`, `misscored`, `import` …); an area with nothing in it may be missing |
| `failing_jobs` | list of text | jobs whose last run failed, by job id (`fleet`, `plex-check`): a stable id |
| `failing_jobs_text` | list of text | the same jobs by the names the page uses (`Apps check`, `Plex check`) |
| `libraries` | list | per library: `name`, `x265_pct`, `misscored`, `cutoff_unmet`, `files`, `free_gb`, `free_bytes`, `days_left` (days until the disk is full at the last 30 days' rate; null while it isn't filling, or before a week of nightly audits), `days_left_pace` (`recent`, or after a jump in free space or a change of the disk's size `before` / `after`: the pace from before or since it), `days_left_early` (the early estimate from fewer nights, only while it is under `notify.disk_days` and shorter than `days_left`) |
| `queue_at` | text or null | when the queue was last read (the server's local time, `2026-12-20T05:10:00`): an old time means an old number |
| `upgrades_at` | text or null | when the upgrades were last read |
| `audit_at` | text or null | when the audit last read the libraries (`misscored`, `cutoff_unmet`) |
| `say` | text | the above in a sentence or a few, for a voice or a tile: `All fine. 12 upgrades in 7 days.` or `1 problem: Config check failed. 2 downloads need you.` Counts and names of checks only. Never `All fine.` over a list from before the update, or one made over 2 days ago |
| `not_checked` | list | the Read only libraries the audit doesn't score, by name (the same list as `/api/weekly`'s); empty when every library is scored |
| `not_counted` | object | which libraries a total leaves out, by the total's name: `{"misscored": ["radarr"]}`. For `misscored`, `cutoff_unmet`, `x265_pct`, `upgrades_7d` and `saved_gb_30d`; empty when each has them all |

Read only libraries aren't audited, so they add nothing to `misscored`, `cutoff_unmet`, `x265_pct` or `libraries`;
`not_checked` lists them (as `/api/weekly`'s does). A library whose last audit is over two days older than the newest one
keeps its last numbers in `libraries`, and the totals leave it out (since 1.2.7); `not_counted` names it (since 1.3.1).
A library that didn't answer the last upgrade check is left out of `upgrades_7d` and `saved_gb_30d` the same way: its
last results count other days.

Titles and release groups are never in it. Library names are.

## Home Assistant

Home Assistant's [RESTful integration](https://www.home-assistant.io/integrations/rest/) reads the whole file once
per poll and makes as many sensors from it as you like. Put the token in `secrets.yaml`, with the word `Bearer` in
front:

```yaml
# secrets.yaml
optimizearr_auth: "Bearer <viewer token>"
```

```yaml
# configuration.yaml
rest:
  - resource: http://192.168.1.10:8484/api/summary
    scan_interval: 300
    timeout: 15
    headers:
      Authorization: !secret optimizearr_auth
    binary_sensor:
      - name: Optimizearr problem
        unique_id: optimizearr_problem
        device_class: problem                      # on = something needs you
        value_template: "{{ not value_json.ok or value_json.open_problems | length > 0 }}"
    sensor:
      - name: Optimizearr to fix
        unique_id: optimizearr_to_fix
        value_template: "{{ value_json.to_fix }}"
        availability: "{{ value_json.to_fix is not none }}"
        state_class: measurement
        json_attributes:
          - to_fix_by_area
          - open_problems_text
          - failing_jobs_text
      - name: Optimizearr needs you
        unique_id: optimizearr_queue_needs_you
        value_template: "{{ value_json.queue_needs_you }}"
        availability: "{{ value_json.queue_needs_you is not none }}"
        state_class: measurement
      - name: Optimizearr upgrades this week
        unique_id: optimizearr_upgrades_7d
        value_template: "{{ value_json.upgrades_7d }}"
        availability: "{{ value_json.upgrades_7d is not none }}"
        state_class: measurement
      - name: Optimizearr x265 share
        unique_id: optimizearr_x265_pct
        value_template: "{{ value_json.x265_pct }}"
        availability: "{{ value_json.x265_pct is not none }}"
        unit_of_measurement: "%"
        state_class: measurement
      - name: Optimizearr upgrade search
        unique_id: optimizearr_sweep_state
        value_template: "{{ value_json.sweep_state }}"
```

The `availability` lines keep a sensor unavailable while its number isn't known yet, instead of showing `None`.

Restart Home Assistant (or reload the RESTful entities from Developer tools → YAML). If the sensors stay
unavailable, open the URL in a browser on the same LAN first: a 401 means the token is missing or wrong (check the
`Bearer ` prefix in `secrets.yaml`), a 421 means the host name isn't in `service.allowed_hosts`.

**One library's disk.** Pick a library by the name it has in your config (`movies` here is a made-up name) and read
its row:

```yaml
      - name: Optimizearr movies days left
        unique_id: optimizearr_movies_days_left
        value_template: >-
          {{ (value_json.libraries | selectattr('name', 'eq', 'movies') | map(attribute='days_left') | first) }}
        availability: >-
          {{ (value_json.libraries | selectattr('name', 'eq', 'movies') | map(attribute='days_left') | first) is not none }}
        unit_of_measurement: d
```

**An alert when it stays unhappy.** The binary sensor is on while the config check is stale, a job keeps
failing or a high alert is open (an app that is down, a disk nearly full). The page and its own alerts already tell
you why, so this only nudges, with the problems in words:

```yaml
automation:
  - alias: Optimizearr needs a look
    triggers:
      - trigger: state
        entity_id: binary_sensor.optimizearr_problem
        to: "on"
        for: "02:00:00"
    actions:
      - action: notify.notify
        data:
          message: >-
            Optimizearr needs a look:
            {{ (state_attr('sensor.optimizearr_to_fix', 'open_problems_text') or []) | join(', ') }}
            {{ (state_attr('sensor.optimizearr_to_fix', 'failing_jobs_text') or []) | join(', ') }}
```

**Is it alive at all?** When the page doesn't answer, every sensor above turns unavailable, which an automation can
watch too. For a separate up or down check, use Uptime Kuma on `/healthz` ([integrations.md](integrations.md#uptime-kuma)).

## Homepage

Homepage's [Custom API widget](https://gethomepage.dev/widgets/services/customapi/) fetches the summary through
Homepage's own server, so the token never reaches a browser. The icon is the app's own: the container serves it at
`/icon.png`, with no login.

```yaml
# services.yaml
- Media:
    - Optimizearr:
        href: http://192.168.1.10:8484
        icon: http://192.168.1.10:8484/icon.png
        description: Formats, upgrades, queue
        siteMonitor: http://192.168.1.10:8484/healthz
        widget:
          type: customapi
          url: http://192.168.1.10:8484/api/summary
          refreshInterval: 120000
          headers:
            Authorization: Bearer <viewer token>
          mappings:
            - field: to_fix
              label: To fix
              format: number
            - field: queue_needs_you
              label: Needs you
              format: number
            - field: upgrades_7d
              label: Upgrades (7d)
              format: number
            - field: x265_pct
              label: x265
              format: percent
```

A block widget shows at most four fields. Other useful ones: `misscored`, `cutoff_unmet`, `searches_today`,
`saved_gb_30d` (with `suffix: GB`) and `sweep_state` (`format: text`). For the names of what is wrong, use
`open_problems_text` and `failing_jobs_text` (lists in words); `open_problems` and `failing_jobs` are ids.

**One row per library** (a second service entry, or replace the mappings above):

```yaml
        widget:
          type: customapi
          url: http://192.168.1.10:8484/api/summary
          refreshInterval: 300000
          headers:
            Authorization: Bearer <viewer token>
          display: dynamic-list
          mappings:
            items: libraries
            name: name
            label: x265_pct
            format: percent
```

Use `label: free_gb` (with `format: number`) for free space instead, or `label: days_left` for the disk forecast.

**Homepage reads Docker labels too.** On a Compose host the commented `homepage.*` labels in
`docker-compose.example.yml` add the tile without editing `services.yaml`; the widget still needs the block above.

## Homarr

Homarr has built-in integrations for Radarr, Sonarr and their friends, but not for Optimizearr, and its integration
list is code in Homarr itself. Two things work without it:

- **An app tile with a status dot.** Add an app with the URL `http://192.168.1.10:8484` and the icon
  `http://192.168.1.10:8484/icon.png`, and turn on its ping (status) check. If your Homarr asks for a separate ping
  URL, use `http://192.168.1.10:8484/healthz`: it needs no token, and it answers 200 only while the scheduler is
  alive and the config reads. Homarr calls it from its own server, so the same host-name rule applies.
- **The numbers, in a Homarr version with Custom Widgets.** Homarr's Custom Widgets read any JSON API from Homarr's
  server and keep credentials on the server. Point an API source at `http://192.168.1.10:8484/api/summary`, store the
  header `Authorization: Bearer <viewer token>` as that source's credential, and show the fields from the table
  above (`to_fix`, `queue_needs_you`, `upgrades_7d`, `x265_pct`). The editor's details change between Homarr
  versions; follow [Homarr's Custom Widgets guide](https://homarr.dev/docs/management/custom-widgets) for yours.

**Iframes won't show the page.** Optimizearr tells browsers never to show it inside another site's frame
(`frame-ancestors 'none'` and `X-Frame-Options: DENY`), so a page that frames it can't trick you into pressing one of
its buttons. That also stops Homarr's, Organizr's or Heimdall's iframe widgets. Link to the page instead.

## iPhone: ask Siri, or a Home Screen button

Not tried on a phone yet: it is written from Apple's description of these actions, so the names may differ a little.
In the Shortcuts app make a new shortcut with three actions:

1. **Get Contents of URL:** `http://192.168.1.10:8484/api/summary`. Under Show More, leave the method on GET and add the
   header `Authorization` with the text `Bearer <viewer token>`.
2. **Get Dictionary Value:** the value for the key `say`.
3. **Speak Text,** or **Show Notification,** with that value.

Name it, for example, "Optimizearr" and say "Hey Siri, Optimizearr", put it on the Home Screen, or let an automation run it at
a set time. It works only at home, or away over your own VPN: never publish the page for it. The token is stored in the
shortcut, so don't share the shortcut. The same field fits a Homepage tile (`field: say`, `format: text`) and a voice
message in Home Assistant.

## Something else

Any dashboard that can read JSON over HTTP with a header works the same way: `GET /api/summary` with
`Authorization: Bearer <viewer token>`, from the dashboard's server, on the LAN. For a plain up or down check use
`/healthz` (no token); for history and graphs use `/metrics` with Prometheus ([integrations.md](integrations.md)).
