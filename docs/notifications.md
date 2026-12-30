# Notifications

A server you don't watch fails quietly: a config check that stopped the upgrade search a week ago, a queue that
filled up, a disk that will be full on Thursday. Optimizearr tells you when something needs you, and keeps quiet
about the rest. A real problem is pushed at once and reminded twice; when its check passes again you get one
"fixed" push. Smaller news waits for one daily digest, and the weekly report puts the week on one page. It
pushes only its own findings, to the targets you set up: ntfy, Discord, Slack, Telegram, Pushover, Gotify, Apprise
(and through it Matrix, email and the rest) and plain webhooks.

**On this page:** [Your first target](#your-first-target) · [Targets](#targets) · [Levels](#levels) ·
[When a message can't be delivered](#when-a-message-cant-be-delivered) ·
[Quiet hours, digest and the weekly report](#quiet-hours-digest-and-the-weekly-report) ·
[Leaving Soon for the household](#leaving-soon-for-the-household) · [Delivery log and mutes](#delivery-log-and-mutes)

Add targets on **Settings → Notifications** (each with **Send test**, and a **Preview** of what the daily digest and
the weekly report would send now, built the same way and sent nowhere), or in the config's `notify` block. The page's
**What gets sent** list names every kind of message (high and low alerts, the 24 h and 72 h reminders, the "fixed"
message, the digest, the weekly report) and when each goes; the digest's time and tick, and the weekly report's day and time, are fields of
**When and how**. A blank status page address means the
messages carry no links, and the page says so. The target table says "Everything" or "High alerts only" in its Sends
column. **Add target…** opens its confirm page, which asks for the URL (and the token, for the types that take one):
paste it there and the target is added with it saved, in one step. Left blank, the page says "Added. Next: paste your
Discord webhook URL on Keys →" and the link goes to its row. The confirm for adding or removing is one sentence (a
removed target's saved URL stays on Keys, and the same kind of target added again uses it).

## Your first target

1. **Settings → Notifications → Add a notification target**: pick the type (ntfy, Discord, …), then **Add target…**.
2. On the confirm page, paste the URL (the ntfy topic, the Discord or Slack webhook, the Gotify server; a token where
   the type takes one) and press **Add target**. You never pick a name for it: Optimizearr names it (`DISCORD_URL`,
   `NTFY_TOKEN`, …). A name of your own, for a variable you set on the container yourself, goes under the form's
   **Advanced** fold.
3. **Send test** on the target. If it doesn't arrive, the message under it and the **Delivery log** say why: HTTP 401
   or 403 means the token or webhook URL is wrong or was revoked, 404 that the webhook was deleted or the URL is cut
   short, `HTTP 403 Cloudflare 1010` (or another number) that Cloudflare blocked the message before the service saw it:
   the URL may be fine, so keep it. 400 means that the service didn't accept the message (Telegram: the chat id;
   Pushover: the user key), and an error such as `URLError` that the address couldn't be reached from the container.
4. Optional: set **Quiet hours** and the **digest** time; tick *Include titles and details* only for a private topic
   (titles are sent).

## Targets

Each target names a *variable* for its URL (`url_env`) rather than holding the URL, so it never sits in the config.
The page makes that name for you; the value is pasted on Add target…'s confirm page or later on **Settings → Keys**
(the row appears once the target is added), or set the variable on the
container (Unraid: *Add another Path, Port, Variable → Variable*); a container variable wins. `url_file` reads it from
a file instead. The URL is hidden in every log and page. Tokens (`token_env`, `user_env`) work the same way.
Each variable belongs to one target: Add a notification target refuses one another target, a library or an app
already uses, and a value saved on Keys is kept for the target it was saved for, so a second target naming the same
variable never receives the first one's token or URL.

A target gets only the kind of alert and its name ("A problem needs you: Config check failed. Details are on the status page.", "Fixed: Config check. Details are on the status page."), the weekly headline (numbers only) and the digest's counts, unless you set `"details": true`. With details on, movie titles and group names are sent to that service. `min_level` (`low` by default, or `high`) picks what it receives. The daily digest counts as `low`; a "fixed" message goes to every target its problem was sent to, whatever that target's `min_level` (a `high` target that got the problem gets its fixed message), and to no target that never got the problem (one added while it was open, or one that doesn't take that kind). With `base_url` set, an alert's link opens the page it is about ([Links](#links)); Telegram, Slack, Apprise, Discord and webhook messages end with it as an "Open:" line. While it is blank, Settings → Notifications fills its field in with the address you opened the page at; press **Save…** to keep it.

```json
"notify": {
  "base_url": "http://192.168.1.10:8484",
  "quiet_hours": "23:00-07:00",
  "digest_at": "08:00",
  "targets": [
    {"type": "ntfy", "url_env": "NTFY_URL", "token_env": "NTFY_TOKEN", "details": true},
    {"type": "discord", "url_env": "DISCORD_WEBHOOK", "min_level": "high"},
    {"type": "ntfy", "url_env": "NTFY_HOUSEHOLD_URL", "only": ["leaving soon"], "details": true}
  ]
}
```

Every type, with its fields:

- **ntfy:** sends the `Title`, `Priority` (4 for high, 2 for the rest: no sound), `Tags` and, with `base_url`, `Click`
  headers. `token_env` adds `Authorization: Bearer` for an access-controlled topic.
- **gotify:** `url_env` holds the Gotify server's address; `token_env` the application token, sent as the
  `X-Gotify-Key` header (never in the URL). Priority 8 for high, 3 for low, 2 for resolved and the digest (its app
  makes a sound from 4); with `base_url` a click opens the page.
- **pushover:** no URL (Pushover's own API). `token_env` holds the application token and `user_env` your user or
  group key. Priority 1 for high and -1 for the rest, without a sound (never 2, which retries until acknowledged). A
  message over 1024 characters is cut at the end of a line and says so; the link is a field of its own.
- **telegram:** no URL. `token_env` holds the bot token (from @BotFather) and `chat_id` is the chat, group (starting
  with `-`) or `@channel` to post in. Plain text, so nothing in a release name formats or links, and no link
  previews. Everything but a high alert arrives without a sound. The bot token sits in Telegram's URL, so that URL is treated as a secret too.
- **slack:** `url_env` holds an incoming-webhook URL. `&`, `<` and `>` are escaped, so nothing in a release name can
  mention a channel or a person or make a link; links don't unfurl.
  Slack has no silent message: how loud it is, is the channel's own setting.
- **apprise:** the way to reach Matrix, email and the other services [Apprise](https://github.com/caronc/apprise) supports: run the [Apprise API](https://github.com/caronc/apprise-api) container and add it as a target. It posts `{title, body, type, format}` to the Apprise API. Point `url_env` at `http://apprise:8000/notify/<key>` for a saved config. For the stateless `http://apprise:8000/notify`, set `urls_env` to the variable holding the Apprise URLs.
- **discord:** a webhook URL. Mentions are switched off. A message over 2000 characters is cut at the end of a line, ends with
  "… and more on the status page" and keeps its link (Slack and Telegram the same, at their own limits).
  Everything but a high alert arrives without a sound or a push. With
  `"embeds": true` (or the Discord tick box when adding it) each alert is one embed: its side bar red, green or blue by
  severity, its title linking to the page when `notify.base_url` is set. Text only: no thumbnail, image or icon, so
  Discord fetches nothing.
- **webhook:** posts `{title, body, level, key, link}` as JSON; `url_env` or `url_file` holds its address.

**Send test** goes out as a low alert, so where the service can it arrives without a sound: look for it in the app.

Each request names itself `Optimizearr/<version>` (`User-Agent`).

Older configs may have `notify.ntfy_url`; it still works, as a private topic that gets the full text.

## Links

With `notify.base_url` set, a push opens the page it is about: Queue for a queue alert, a job's own log when a job
failed, To fix for new problems. A "fixed" message opens the same page. The daily digest, a test and a kind with no
page of its own open Status.

A link never holds a title, a library's name or a file path: each kind has one fixed address. Leaving Soon messages
to a household or to one requester keep the link to the start page, because those people have no login here.

## Levels

| Level | What | Push |
|---|---|---|
| high | the config check failing (alert key `verify failed`), queue cleaning's safety stop, config unreadable, a config edit every job refuses, an Apply from the page that failed, the scheduler hitting an error, state folder not writable, Radarr or Sonarr not answering (`app not answering`), the upgrade search stopped on an error (or ended because the config check waited 15 minutes for it), the service's saved state found damaged at a start, Apps check problems, a job failing twice in a row, disk forecast under `disk_days` (14; [which pace](trends.md#disk-forecast)) or a disk nearly full (its push is called "Disk nearly full", alert key `disk running out: nearly full`), torrents mover-pause or space-pause stopped and couldn't start again | at once; reminders after 24 h and 72 h, then the digest only; one "fixed" push when the check passes again |
| low | an update's own changes waiting for your Apply (`update to apply`, once a version), new release groups, titles replaced with worse or going back and forth (`upgrade loops`), grab loops, a disk forecast under `disk_days` while your clean-ups keep that disk steady (`disk running out: steady`, once in 30 days), changes to TRaSH's or Dictionarry's group lists, a job's first failure (one that runs every hour or more often and only got no answer: from the second failure in a row), a safety check holding the upgrade search 12 h+, a restore or rename started from the page that failed, new rows on To fix from a scan | at most once a day per kind; what a check newly finds after that, and everything in quiet hours, waits for the digest |
| digest | edits made in the arr since the last apply (**Check for edits**, `drift`), a library that check couldn't reach, and Leaving Soon's lines (titles entering the collection, near their deadline, or shrinking it) | in the daily digest at `digest_at` |

Apps check problems stay open while the check still finds a serious finding, an app health error or a library it
can't read, and are "fixed" only when none is left; something new is pushed even while an older one is open. A library
that doesn't answer is looked at again 4 minutes later, and only then alerted on, so a restart sends nothing. The config
check does the same with a second look 10 minutes later; the upgrade search waits meanwhile. A job that failed in between
and doesn't run again by itself, such as Leaving Soon, has its own alert once that look passes.

**Radarr or Sonarr not answering is one problem** (1.2.7, alert key `app not answering`), whatever fails because of
it. One push names the library and the jobs that failed on it, and one says that it answers again, after the first
check that reads it. When waiting doesn't mend it, such as a refused key, and the first push couldn't say so, one more
names the reason: the Apps check finds it. When every check that reads it is turned off, the problem ends and says so.
A stopped container's name often can't be found in Docker: that counts here only while the library is already known
not to answer, as on its own it can be a wrong address. Then the failed checks that only read run once more by
themselves, if they are turned on. One that changes something waits for its own time, and so does the file integrity
scan, which takes long. A second library that stops answering is pushed too. The jobs keep their own alerts for every
other fault. A job you muted or moved to another level, or a muted or moved `app not answering`, goes the way it went
before: each job by its own rule.

Each service's priority for high and low is in its bullet under [Targets](#targets).

`notify.levels` moves a kind, for example `{"drift found": "low", "new release groups": "digest"}`. The config check
failing (`verify failed`), the queue-cleaning safety stop, the config alert and the state-not-writable alert stay
high.

**What a push says.** The title is the page's name for the kind ("Optimizearr: Config check failed", "Optimizearr:
New release groups to rank", "Optimizearr: fixed: Config check"); the body says what happened in plain words and
ends with what to do ("Place them on Changes."). The alert keys in this table, `notify.levels`, `only` and the mutes
don't change: they are the stable names. The daily digest's title is "Optimizearr daily digest: 4 updates, 2
alerts still open" (open alerts, as Status' Broken now lists them; To fix's problems are counted on the page), and
each line starts with the kind's name. (Before 1.0.4 it said "problems still open".) (Before 1.0.2 titles were the raw key, such as
"Optimizearr: new release groups" or "resolved: Config check failed": a filter on that text needs updating.)

## When a message can't be delivered

A target that gives no answer, is rate-limiting (429) or has an error of its own (5xx) gets the message again after 1,
5, 15 and 60 minutes, then every hour, for up to 24 hours. This holds for every kind: alerts, "fixed" messages, the
digest and the weekly report.

- Messages that wait for the same target are tried together, so one that still gives no answer costs one try. An
  urgent alert starts the times again, so it is tried after a minute even when older messages are at an hour.
- Once a target takes a message again, or your **Send test** arrives, what waits for it follows within about a minute (1.2.10).
  Quiet hours still hold the rest back.
- Only the target that failed gets it again, and its text starts with "Sent late: this is from …".
- A refusal (401, 403, 404, 400) or a login page in the way means that a setting is wrong. It isn't sent again: fix what
  the Delivery log says, then press **Send test**.
- An alert whose problem is fixed meanwhile is dropped. A target that never got the problem doesn't get the "fixed".
- A reminder, or newer words for the same problem, takes the place of the alert that waits: never both.
- In quiet hours only high alerts are tried again. The rest wait until they end.
- A restart loses nothing. What waits is in `state/service.json` with its text, never a target's address or key. At
  most 50 messages wait for one target.
- When a target was reached and gave no answer in time (20 seconds), nobody can tell whether it took the message. It is
  sent once more, never a third time, so you can get one twice.

**A target that keeps failing** is a row on To fix, *Notifications that don't arrive*: when its last three messages
failed (one that is tried again counts once), or when it has taken none for a day. The row says what the answer means
and has **Send test**; it goes away with the next message that arrives. On Settings → Notifications the target's own
row says when it last took a message, how many failed since and how many wait.

## Quiet hours, digest and the weekly report

- **Quiet hours** (`notify.quiet_hours`, e.g. `"23:00-07:00"`; Settings → Notifications): low alerts and "fixed"
  pushes raised inside the window wait for the digest. A target that gets high alerts only takes no digest: the
  "fixed" of a problem it was told about comes by itself when quiet hours end. High alerts still push at once: a
  problem that needs you doesn't wait for morning. (The upgrade search has quiet hours of its own, `sweep.quiet_hours`.)
- **Daily digest** (`notify.digest_at`, 08:00; `"off"`, or no tick on the page: no digest, and what waits for it isn't
  sent): one push with what waited (digest-level alerts, quiet-hours ones)
  and every problem still open past its last reminder. It is not sent inside quiet hours: when its time falls in
  them, it goes out as they end. Nothing is sent when there is nothing to say. A muted alert is left out, here and in
  the **Preview**.
- **Weekly report** (`notify.weekly_at`, `"Sun 09:00"`): one low push with the week's headline (the x265 share and its
  change over 4 weeks, upgrades in the upgrade report's window, "in 30 days" by default, problems, things to decide)
  and what needs you, linking to **Trends → Weekly report** when `notify.base_url` is set. See
  [trends.md](trends.md#weekly-report).

Quiet hours, the digest time and the weekly day and time are the container's local time (`TZ`). With no `TZ` set the
container runs on UTC, and Settings → Notifications says so next to the fields ([install.md](install.md#time-zone)
says how to set it).

## Leaving Soon for the household

A household target, `"only": ["leaving soon"]` ("Leaving Soon only" on Settings → Notifications), gets Leaving Soon's
lines only (titles entering the collection, nearing their deadline, or to stage as Efficient), sent when the job runs,
with their titles, one line each, under a title such as "Leaving soon: new this week": point it at a topic the
household reads. It gets no other alert and no digest. It always sends the titles: ticking it turns on titles and
details for that target, whatever the details box says, and the page's confirm says so.

**Per-requester notice (opt in).** A target with `"requester": "alice"` (Settings → Notifications, "For one requester
only"; a Seerr user name) gets only that person's Leaving Soon notice: when a title they requested in Seerr enters
the collection or reaches a warning, one push ("Leaving soon: titles you requested") lists which titles and when
they leave. No other target and not the
digest gets it, and that target gets nothing else. It needs the `seerr` block; the log file names the requester by a hash,
never by name, and the pages show neither.
It sends titles too (details on). With both "Leaving Soon only" and a requester set, the requester
choice applies and the confirm says that the target won't get the household notice. More in [leaving-soon.md](leaving-soon.md#notifications).

## Delivery log and mutes

Settings → Notifications keeps a **Delivery log** of the last 200 pushes (`state/notify-log.jsonl`): when, the kind of
target (ntfy, discord, apprise, webhook, gotify, pushover, telegram, slack; never its URL, topic or token), the alert (by name; its key on hover), its level and the HTTP status or the
kind of error (never the error's text, which can carry the URL). Under a failure, one line says what it means, built
from the status alone: 401 or 403, the token or webhook URL is wrong or was revoked (save it again on Settings →
Keys); 404, the webhook was deleted or the URL is cut short; 400, the message wasn't accepted (Telegram: the chat id;
Pushover: the user key); 429, rate-limited for a while; 5xx, an error on the service's side; `URLError` or
`TimeoutError`, the address couldn't be reached. Send test is logged too.

Each row has **Mute…** for its alert key: 1 day, 7 days, 30 days or until unmuted, after a confirm page. A muted key's
pushes (its reminders and its "fixed" push included) are written to the log as `muted` and not sent; other keys are
not affected, and the status page still shows the problem. Mutes are kept in `state/notify-mutes.json` (a damaged one is kept
beside it as `.bad-<time>` and said on Status, and the alerts muted in it are sent again); **Unmute…**
under Muted alerts ends one. The config check failing (`verify failed`), the queue-cleaning safety stop, config
unreadable and state not writable always push and can't be muted.

**Disk nearly full** has a mute of its own (`disk running out: nearly full`): a forecast that puts a disk within
`disk_days` of full is still sent, without the nearly full disks in it. A mute of **Disk running out** covers both.

**Disk kept steady by your clean-ups** (`disk running out: steady`) is the low notice that takes the place of the disk
alert while regular clean-ups hold the free space ([trends.md](trends.md#disk-forecast)). A level you set for
`disk running out` can make it quieter, never louder. It has a mute of its own; a mute of
**Disk running out** covers it too.

The same alerts feed dashboards: `/api/summary` and `/metrics` carry the open problems and the disk forecast
([dashboards.md](dashboards.md), [integrations.md](integrations.md#prometheus-and-grafana)).
