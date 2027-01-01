# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= sweep (gated, guarded, worst first)
def ssh_run(model, cmd):
    con = model.c.get("connection", {})
    if con.get("method") != "ssh-discovery":
        return None
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", con["ssh"], cmd],
                           capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    # ssh itself failing (255: no route, key refused) gave "" and every guard read that as "ok"
    return None if r.returncode == 255 else r.stdout


def health_all_indexers(h, idx):
    """whether one of the arr's indexer health checks says every indexer is down. Its message is in the app's own UI
    language, so the check's type says it: IndexerStatusCheck and IndexerLongTermStatusCheck are an "error" when all
    are unavailable and a "warning" when they name some. IndexerSearchCheck names none: it is about every indexer
    unless no indexer is set to search automatically, or none interactively (its two other messages)"""
    if re.match(r"\s*all\b", str(h.get("message") or ""), re.I):
        return True
    if h.get("source") == "IndexerSearchCheck":
        return any(i.get("enableAutomaticSearch") for i in idx) and any(i.get("enableInteractiveSearch") for i in idx)
    return str(h.get("type") or "").lower() == "error"


def indexers_off(n, cli, when=None):
    """library n's indexers that take searches, and which of them the arr is backing off, for indexer_guard and
    indexer-retest -> {"all": [indexer], "off": [indexer], "until": the last one's end or None, "error": "" or why it
    can't be told}"""
    when, out = when or utcnow(), {"all": [], "off": [], "until": None, "error": ""}
    try:
        idx = out["all"] = [i for i in get_list(cli, "/indexer")
                            if i.get("enableAutomaticSearch") or i.get("enableInteractiveSearch")]
    except Exception as e:                  # noqa: BLE001 - can't tell: hold, like the other guards
        return dict(out, error=f"cannot read {n} indexers ({e})")
    if not idx:
        return out
    try:
        st = get_list(cli, "/indexerstatus")
    except Exception as e:                  # noqa: BLE001
        if "404" not in str(e):
            return dict(out, error=f"cannot read {n} indexer status ({e})")
        # Radarr 6 / Sonarr 4.0.20 have no /indexerstatus (404, checked live): the health checks name the
        # indexers that are backing off instead
        try:
            health = get_list(cli, "/health")
        except Exception as e2:             # noqa: BLE001
            return dict(out, error=f"cannot read {n} health ({e2})")
        names = set()
        for h in health:
            if str(h.get("source") or "") in ("IndexerStatusCheck", "IndexerLongTermStatusCheck",
                                               "IndexerSearchCheck"):
                if health_all_indexers(h, idx):
                    names |= {i.get("name") for i in idx}
                else:                       # "Indexers unavailable due to failures: A, B" (a full-width colon in Chinese)
                    names |= {x.strip() for x in
                              "".join(re.split(r"[:\uff1a]", str(h.get("message") or ""), maxsplit=1)[1:]).split(",")}
        return dict(out, off=[i for i in idx if i.get("name") in names])
    ids = {i["id"]: i for i in idx}
    off = [x for x in st if x.get("indexerId") in ids and (_utc(x.get("disabledTill")) or when) > when]
    return dict(out, off=[ids[x["indexerId"]] for x in off],
                until=max((_utc(x.get("disabledTill")) for x in off), default=None))


def indexers_hold(o, share=0.5):
    """whether enough of a library's indexers (indexers_off) are backing off to hold the search"""
    return bool(o["all"]) and len(o["off"]) >= max(1, share * len(o["all"]))


def indexer_guard(clients, share=0.5, when=None):
    """-> reason to wait when at least `share` of the indexers a library searches are backing off (the arr disabled
    them after failures or a rate limit), or None. Searching anyway only burns the ones that are left."""
    when = when or utcnow()
    for n, (cli, app, ver) in clients.items():
        o = indexers_off(n, cli, when)
        if o["error"]:
            return o["error"]
        if indexers_hold(o, share):
            return (f"{n}: {len(o['off'])} of {len(o['all'])} indexers "
                    + (f"backing off until {o['until']:%m-%d %H:%M} UTC" if o["until"] else
                       "unavailable after failures")
                    + f" ({', '.join(str(i.get('name')) for i in o['off'][:3])})")
    return None


def note_searches(state, key, t, n=1, when=None):
    """n searches just sent for one target. state[key] stays the time it was last searched; the searches past the first
    of the last 24 h get entries of their own ("key@time"), so searches_last_hour and searches_today (and an older
    version reading the file) count searches, not titles. Those entries go after 8 days (1.3.1, S7: a clock that runs ahead
    must not delete them, they count again once it is right). when: SweepDay.now(), when the clock can't be trusted"""
    prev, day = state.get(key), (when or t) - 86400
    if isinstance(prev, (int, float)) and prev >= day:
        state[f"{key}@{prev:.3f}"] = prev
    for i in range(1, n):
        state[f"{key}@{t:.3f}#{i}"] = t
    state[key] = t
    for k in [k for k, v in state.items() if "@" in k and isinstance(v, (int, float)) and v < day - 7 * 86400]:
        del state[k]


def note_turn(m, lane, t, hot=None, when=None):
    """a target's sweep-meta.json entry after a search in `lane`: when, and the earlier searches of the last 24 h
    ("earlier": [time, lane, a retry after release]), so a lane's daily share and the retries count each one"""
    last, day = m.get("last"), (when or t) - 86400
    was = [e for e in m.get("earlier") or [] if isinstance(e, list) and len(e) == 3 and e[0] >= day]
    if isinstance(last, (int, float)) and last >= day:
        was.append([last, m.get("lane"), m.get("hot_last") == last])
    m.pop("earlier", None)
    if was:
        m["earlier"] = was[-50:]
    m.update(lane=lane, last=t)
    if hot:                                 # sweep.recent_release_retry: counted, never snoozed meanwhile
        m.update(hot_last=t, hot_until=hot)


def earlier_searches(v, since, lane=None, hot=False):
    """how many of a sweep-meta.json entry's earlier searches (note_turn) are since then, in a lane or as retries"""
    return sum(1 for e in v.get("earlier") or [] if isinstance(e, list) and len(e) == 3 and (e[0] or 0) >= since
               and (lane is None or e[1] == lane) and (e[2] is True or not hot))


def searches_last_hour(state, when=None):
    """searches sent in the last hour (sweep.max_searches_per_hour counts these)"""
    t = (when or time.time()) - 3600
    return sum(1 for k, v in state.items() if not k.startswith("_") and isinstance(v, (int, float)) and v >= t)


def searches_today(state, when=None):
    t = (when or time.time()) - 86400
    return sum(1 for k, v in state.items() if not k.startswith("_") and isinstance(v, (int, float)) and v >= t)


def stamps_to_now(state, meta, when=None):
    """1.3.0 (S9-6): a search stamped ahead of now (the clock ran ahead, and is right again) was sent by now at the latest,
    so it counts from now on: a limit is free again a day later at most, not days later, and never before the searches that
    were really sent have aged out. In place; the caller saves it at once, or each start would count from its own now
    -> whether a stamp was changed"""
    when, n = when or time.time(), 0

    def ahead(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v > when
    for k in [k for k, v in state.items() if (not k.startswith("_") or k.startswith(EXTRA_KEY)) and ahead(v)]:
        state[k], n = when, n + 1
    for m in meta.values():
        if isinstance(m, dict):
            for k in [k for k in ("last", "hot_last") if ahead(m.get(k))]:
                m[k], n = when, n + 1
            for e in m.get("earlier") or []:
                if isinstance(e, list) and e and ahead(e[0]):
                    e[0], n = when, n + 1
    return bool(n)


SEARCH_COMMANDS = ("MoviesSearch", "SeriesSearch", "SeasonSearch", "EpisodeSearch")


PAGE_AHEAD_FILE = "page-searches-ahead.json"     # {journal file:time it says: when a search stamped ahead of the clock was first seen}


def page_searches(state_dir, since, cache=None, now=None, note=False):
    """1.3.1 (S5): the searches the page's buttons sent since then, from their attempt rows in journals/actions-*.jsonl: [time],
    or a str: which file can't be read, so that nobody knows how many. One whose row has no time, or is damaged, counts as sent
    now. cache: a dict, for a caller that asks again and again: a file that didn't change isn't read again.
    One stamped ahead of now (the clock ran ahead, and is right again) was sent by now at the latest, so it counts from when it
    was first seen, for a day, and not all the time until its date comes (then for a day
    again). note: write that time down (PAGE_AHEAD_FILE); without it, it is now"""
    d, out, cache = os.path.join(state_dir, "journals"), [], {} if cache is None else cache
    now = now or time.time()
    seen = read_json_quiet(os.path.join(state_dir, PAGE_AHEAD_FILE))
    seen = {k: v for k, v in seen.items() if isinstance(v, (int, float)) and v <= now + CLOCK_JUMP} if isinstance(seen, dict) else {}
    was, today = dict(seen), f"actions-{datetime.datetime.fromtimestamp(now):%Y%m%d}.jsonl"
    try:
        names = sorted(f for f in os.listdir(d) if re.match(r"actions-\d{8}\.jsonl\Z", f))
    except FileNotFoundError:
        return []
    except OSError:
        return "the journals folder can't be read"
    first = f"actions-{datetime.datetime.fromtimestamp(since):%Y%m%d}.jsonl"
    for f in (f for f in names if f >= first):
        try:
            st = os.stat(os.path.join(d, f))
            if cache.get(f, (0, 0))[:2] != (st.st_size, st.st_mtime_ns):
                with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                    cache[f] = (st.st_size, st.st_mtime_ns, [t for x in fh for t in _page_search(x)])
        except OSError:
            return f"journals/{f} can't be read"
        for t in cache[f][2]:
            k = f"{f}:{'' if t is None else t}"
            if f > today if t is None else t > now + CLOCK_JUMP:    # only while it is ahead: a clock that was behind is no reason to
                t = seen.setdefault(k, now)                         # leave out a right one later
            t = now if t is None else t
            if t >= since:
                out.append(t)
    seen = {k: v for k, v in seen.items() if k >= first}            # its journal is out of the day: no longer asked for
    if note and seen != was:
        try:
            write_json_atomic(os.path.join(state_dir, PAGE_AHEAD_FILE), seen)
        except OSError:
            pass                                                    # it counts as sent now until this can be written
    return out


def _page_search(line):
    """a journal line that is a search command sent from the page: [when, None when it doesn't say], any other: []"""
    if '"/command"' not in line or not any(f'"{c}"' in line for c in SEARCH_COMMANDS):
        return []
    try:
        x = json.loads(line)
    except ValueError:
        return [None]
    if not isinstance(x, dict) or x.get("path") != "/command" or x.get("phase") != "attempt" or \
            not isinstance(x.get("body"), dict) or x["body"].get("name") not in SEARCH_COMMANDS:
        return []
    try:
        return [datetime.datetime.fromisoformat(x["at"]).timestamp()]
    except (KeyError, TypeError, ValueError, OverflowError):
        return [None]


PAGE_KEY = "@page"              # + a number, for a search sent from the page: only in memory


def page_searches_said(state, since):
    """", 3 from the page": how many of the searches since then the page's buttons sent, or \"\""""
    n = sum(1 for k, v in state.items() if k.startswith(PAGE_KEY) and v >= since)
    return f", {n} from the page" if n else ""


def with_page_searches(model, state, when=None, cache=None, note=False):
    """1.3.1 (S5): the search's state with the page's own searches of the last day in it, for its limits and for what is shown of
    them (never saved), or a str: why they can't be counted"""
    got = page_searches(model.state_dir, (when or time.time()) - 86400, cache, note=note)
    if isinstance(got, str):
        return f"the searches sent from the page can't be counted, so the limit can't be kept ({got})"
    return {**state, **{f"{PAGE_KEY}{i}": t for i, t in enumerate(got)}}


CLOCK_JUMP = 600                # the clock gained this many seconds on the running timer: a jump, not a small correction
CLOCK_KEY = "_clock_"           # + wall, timer, boot, jump:N in sweep-state.json


def running_timer():
    """seconds that no change of the clock moves, a sleeping server's too where the system counts them (Linux)"""
    return time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time, "CLOCK_BOOTTIME") else time.monotonic()


def boot_number():
    """a number for this start of the machine: the timer above says nothing about another one. None: not known"""
    try:
        with open("/proc/sys/kernel/random/boot_id") as fh:
            return int(fh.read().replace("-", "")[:12], 16)
    except (OSError, ValueError):
        return None


class SweepDay:
    """1.3.1: what counts against the search's limits: its own searches and the page's (S5), and since when (S7). When the
    server's clock jumps ahead, the searches really sent today look over a day old. For a day of the running timer each jump
    is taken off again, unless the clock goes back before. So more searches count than by the clock alone, never fewer.
    Kept in the state for the next run, as long as the machine isn't started again"""

    def __init__(self, model, state):
        self.model, self.state, self.cache, self.boot = model, state, {}, boot_number()
        self.wall, self.timer, self.jumps = time.time(), running_timer(), []        # jumps: [timer when seen, seconds]
        if self.boot is not None and state.get(CLOCK_KEY + "boot") == self.boot and CLOCK_KEY + "timer" in state:
            self.wall, self.timer = state.get(CLOCK_KEY + "wall", self.wall), state[CLOCK_KEY + "timer"]
            self.jumps = [[float(k.rsplit(":", 1)[1]), v] for k, v in sorted(state.items()) if k.startswith(CLOCK_KEY + "jump:")]
        self.now()

    def now(self):
        """the time to count the last day and hour from"""
        wall, timer = time.time(), running_timer()
        gain = (wall - self.wall) - (timer - self.timer)
        self.wall, self.timer = wall, timer
        if gain > CLOCK_JUMP:
            self.jumps.append([timer, gain])
            print(f"  the server's clock jumped ahead by {gain / 3600:.1f} hours: the searches of the last day still count "
                  "until they are a day old", flush=True)
        while gain < -CLOCK_JUMP and self.jumps:                    # it was set back: the last jump is undone first
            last = self.jumps.pop()
            gain += last[1]
            if gain > CLOCK_JUMP:
                self.jumps.append([last[0], gain])
        self.jumps = [j for j in self.jumps if timer - j[0] < 86400]
        if self.boot is not None:
            for k in [k for k in self.state if k.startswith(CLOCK_KEY)]:
                del self.state[k]
            self.state.update({CLOCK_KEY + "boot": self.boot, CLOCK_KEY + "wall": wall, CLOCK_KEY + "timer": timer,
                               **{f"{CLOCK_KEY}jump:{at:.3f}": n for at, n in self.jumps}})
        return wall - sum(n for _at, n in self.jumps)

    def sent(self):
        """with_page_searches, for cap_room, may_go and sweep_guards"""
        return with_page_searches(self.model, self.state, self.now(), self.cache, note=True)


def cap_room(state, sw, cost, when=None):
    """whether the hourly and daily caps leave room for a target that costs `cost` searches -> ("ok", ""), ("full",
    words) when not even one search fits, ("aside", words) when only this one doesn't, or ("over", words) when it costs
    more than a whole cap: that one goes only when nothing else counts against the cap (it would never fit).
    state: also a str, why the searches can't be counted (with_page_searches): then no cap has room"""
    if isinstance(state, str):
        return ("full", state) if sw.get("max_searches_per_day") or sw.get("max_searches_per_hour") else ("ok", "")
    out = ("ok", "")
    for cap, used, span in ((sw.get("max_searches_per_day") or 0, searches_today(state, when), "24 h"),
                            (sw.get("max_searches_per_hour") or 0, searches_last_hour(state, when), "hour")):
        if not cap or used + cost <= cap or (cost > cap and not used):
            continue
        words = f"{used} searches in the last {span} (limit {cap})"
        if used >= cap:
            return "full", words
        if cost > cap:
            out = ("over", f"more than your limit of {cap} {'a day' if span == '24 h' else 'an hour'}")
        elif out[0] != "over":
            out = ("aside", words)
    return out


SWEEP_HOLD_SECS = 3600          # so long others may take room that frees up before the costly one that waits for it


def may_go(state, sw, cost, held=0, since=0, when=None):
    """whether a target that costs `cost` searches may go now -> cap_room's answer, or ("wait", "") when the costly one
    that waits for room comes first (held: what that one costs, 0 when none waits; since: when its wait began).
    Two ways to go before it, and the caps hold as always:
    - it leaves room for the held one at the moment that one would fit if nothing more were sent;
    - in the first hour of the wait: what was sent since it began, this one too, and the held one fit a cap together. So
      the held one goes once the searches from before its wait have aged out. A cap that has room for it now keeps it"""
    when = when or time.time()
    room = cap_room(state, sw, cost, when)
    if room[0] != "ok" or not held:
        return room
    caps = [(cap, span) for cap, span in ((sw.get("max_searches_per_day") or 0, 86400),
                                          (sw.get("max_searches_per_hour") or 0, 3600)) if cap]
    sent = sorted(v for k, v in state.items() if not k.startswith("_") and isinstance(v, (int, float)) and v >= when - 86400)
    fits = when                                 # when the held one fits, as things stand
    for cap, span in caps:
        inside = [v for v in sent if v >= when - span]
        over = min(len(inside), len(inside) + held - cap)
        if over > 0:
            fits = max(fits, inside[over - 1] + span)
    if all(sum(v + span > fits for v in sent) + (cost if when + span > fits else 0) + held <= cap for cap, span in caps):
        return room
    if when - since < SWEEP_HOLD_SECS:
        used = [(cap, sum(v >= when - span for v in sent), sum(v >= max(since, when - span) for v in sent)) for cap, span in caps]
        if all((n if n + held <= cap else new) + cost + held <= cap for cap, n, new in used):
            return room
    return "wait", ""


SWEEP_WAIT_KEY = "_wait:"       # + a target's key, in sweep-state.json: when it began to wait for room (no search: "_")
SWEEP_WAIT_KEPT = 3 * 86400     # a daily limit has let it through by then: an older one is from a wait before


def wait_began(state, key, when=None):
    """when the costly target `key` began to wait for room: kept in the state, so a new run goes on with that wait. One
    in the future (the clock was ahead) or over SWEEP_WAIT_KEPT old begins now"""
    when = when or time.time()
    for k in [k for k, v in state.items() if k.startswith(SWEEP_WAIT_KEY) and not 0 <= when - v <= SWEEP_WAIT_KEPT]:
        del state[k]
    return state.setdefault(SWEEP_WAIT_KEY + key, when)


SWEEP_LOOK_PAST = 100           # targets that wait for room a batch looks past, for ones that may go meanwhile
SWEEP_HOLD_GUARD = "room for one big search"         # what the search history says held it then


def over_cap_words(cost, words):
    """why a target that costs more searches than a whole cap isn't searched (cap_room's "over")"""
    return (f"costs {cost} searches at once, {words}: it is only searched when no other search counts against that limit. "
            "Raise the limit, or search it yourself")


# the static connection's caveat, one sentence for the command line and the page (sweep_guards: only the cache, mover
# and parity guards need the local or ssh-discovery connection)
# (1.0.10: under 220 characters, so it is one short block wherever the page shows it)
# (review 6, F2 7: "Radarr/Sonarr health", never "arr health"; "download queues" covers SABnzbd's)
STATIC_GUARDS_WORDS = ("Static connection: Unraid's cache, mover and parity checks don't run. The download queues, "
                       "quiet hours, search caps, indexer failures, Radarr/Sonarr health, running commands and "
                       "free space still pause searches.")


STUCK_REPORT_HOURS = 24           # an older queue-clean report says nothing about what is stuck now


def queue_stuck_ids(model, now_ts=None):
    """1.2.6: {(library, download id, lower case)}: the stuck torrents queue cleaning would have taken off the queue, had
    they been allowed to leave their client (queue_stays_too), from its last report. While they wait there they don't
    count as downloading for the upgrade search: neither against sweep.max_queue nor against a better release of the same
    title, as when they were taken off. Only while queue cleaning's own runs remove ("removes"), and from a fresh report"""
    rep = read_json_quiet(state_path(model, "queue-clean.json")) if getattr(model, "state_dir", None) else None
    try:
        at = datetime.datetime.fromisoformat(str(rep["at"])).timestamp()
    except (TypeError, ValueError, KeyError):
        return set()
    if rep.get("removes") is not True or \
            abs((now_ts or time.time()) - at) > STUCK_REPORT_HOURS * 3600 or not isinstance(rep.get("rows"), list):
        return set()
    return {(r.get("instance"), str(r.get("downloadId") or "").lower()) for r in rep["rows"]
            if isinstance(r, dict) and r.get("stays_over") is True and r.get("downloadId") and not r.get("report_only")}


WEEK_GB_MAX = 100_000            # sweep.max_gb_per_week: the most it can be set to (100 TB)
SEARCH_SOURCES = ("Search", "UserInvokedSearch", "InteractiveSearch")


def searched_gb(clients, days=7, now_ts=None):
    """1.3.0 (M6-5): (GB that searches grabbed in the last days, by the apps' own histories, a season pack once; the first
    library whose history wasn't read, or ""). A search of the owner's own counts too: the history can't tell them apart. A grab
    with no size counts as POOL_GRAB_GB, and one that doesn't say where it came from counts: never as nothing"""
    since, total = utc_from_ts((now_ts or time.time()) - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ"), 0
    for n, (cli, app, _ver) in clients.items():
        try:
            recs = cli.get(f"/history/since?date={urllib.parse.quote(since)}&eventType=grabbed")
            recs = recs.get("records") if isinstance(recs, dict) else recs
            if not isinstance(recs, list) or not all(isinstance(r, dict) for r in recs):
                raise RuntimeError("its answer isn't a list of records")
        except Exception:                               # noqa: BLE001
            return total / 1e9, n
        sizes = {}
        for r in recs:
            src = (r.get("data") or {}).get("releaseSource")
            if not src or src in SEARCH_SOURCES:
                k = str(r.get("downloadId") or r.get("id"))
                sizes[k] = max(sizes.get(k, 0), _size(r) or 0)
        total += sum(v or POOL_GRAB_GB * 1e9 for v in sizes.values())
    return total / 1e9, ""


class _NoAnswer:
    """a library no address or key was found for: what it grabbed isn't known"""
    @staticmethod
    def get(path):
        raise RuntimeError("not reachable")


def week_readers(model, sw):
    """1.3.0: {name: (client, app, None)} of the libraries this run's connect() got no answer from, so that the weekly limit counts
    them, or holds and names the one it can't read. Asked again before every batch, so the hold ends with the outage. These
    clients only read"""
    down = [n for n in unread_libraries(model) if not _archived_folder(n)] if sw.get("max_gb_per_week") else []
    kept = getattr(model, "week_clients", None) or {}
    if any(n not in kept for n in down):
        try:
            disc = discover(model)
        except (Abort, Exception):                       # noqa: BLE001  no address now: they stay unread
            disc = {}
        kept = {**kept, **{n: Client(*disc[n], model.inst(n)["app"], n, True, retry_waits=[], timeout=30) for n in down if n in disc}}
        model.week_clients = kept
    return {n: (kept.get(n) or _NoAnswer, model.inst(n)["app"], None) for n in down}


def week_gb_guard(clients, sw):
    """None, or why the batch waits for sweep.max_gb_per_week (not set or 0: no such limit, and nothing is read)"""
    cap = sw.get("max_gb_per_week") or 0
    if not cap:
        return None
    gb, unread = searched_gb(clients)
    if gb >= cap:
        return f"{gb:,.0f} GB grabbed by searches in the last 7 days (limit {cap:,} GB, sweep.max_gb_per_week)"
    return f"cannot read {unread} history for the weekly limit (sweep.max_gb_per_week)" if unread else None


WATCHING_WAIT = 4 * 3600         # sweep.wait_while_watching: a wait for people watching never lasts longer
WATCHING_GAP = 3600              # not looked at for this long: what is playing now is a new wait
WATCHING_TIMEOUT = 5             # seconds a media server gets to say what is playing
WATCHING_FILE = "watching.json"


def streams_playing(model):
    """1.3.0 (I5-7): how many movies and episodes Plex, Jellyfin and Emby play right now. A paused one and music don't count, and a
    server that doesn't answer, or answers oddly, counts as none: this check never holds anything for a server that is down"""
    srcs = [("plex", model.c.get("plex"))] + [(k, model.c.get(k)) for k in ms_configured(model)]
    n = 0
    for kind, conf in srcs:
        if not (isinstance(conf, dict) and conf.get("url")):
            continue
        try:
            conf = dict(conf, timeout=WATCHING_TIMEOUT)
            if kind == "plex":
                rows = PlexClient(conf).get("/status/sessions").get("Metadata") or []
                n += sum(1 for m in rows if m.get("type") != "track" and (m.get("Player") or {}).get("state") in ("playing", "buffering"))
            else:
                rows = MediaServerClient(kind, conf).get("/Sessions", activeWithinSeconds=960)
                n += sum(1 for s in rows if (s.get("NowPlayingItem") or {}).get("Type") not in (None, "Audio")
                         and not (s.get("PlayState") or {}).get("IsPaused"))
        except (RuntimeError, Abort, OSError, AttributeError, TypeError, KeyError, ValueError):
            continue
    return n


def watching_guard(model, sw, now_ts=None):
    """None, or why the search and the file check wait (sweep.wait_while_watching, off unless true). Someone who watches for
    WATCHING_WAIT ends the wait until a look finds nothing playing"""
    if (sw or {}).get("wait_while_watching") is not True:
        return None
    now_ts, n = int(now_ts or time.time()), streams_playing(model)
    p = state_path(model, WATCHING_FILE)
    was = read_json_quiet(p)
    was = was if isinstance(was, dict) and _plain_int(was.get("since")) and _plain_int(was.get("seen")) else {}
    if not n:
        if was:
            write_json_atomic(p, {})
        return None
    gap = max(WATCHING_GAP, (sw["pause"] if _plain_int(sw.get("pause")) else 0) + 900)      # the search looks once a batch: a long pause is no new wait
    since = was["since"] if was and 0 <= now_ts - was["seen"] < gap and was["since"] <= now_ts else now_ts
    write_json_atomic(p, {"since": since, "seen": now_ts})
    if now_ts - since >= WATCHING_WAIT:
        return None
    return f"{plural_n(n, 'stream')} playing (sweep.wait_while_watching)"


def sweep_guards(model, clients, sw, state=None, when=None):
    """-> reason to skip this batch, or None. state, when: SweepDay.sent() and .now()"""
    if sw.get("quiet_hours") and in_quiet_hours(sw["quiet_hours"]):
        return f"quiet hours ({sw['quiet_hours']})"
    cap = sw.get("max_searches_per_day") or 0
    if isinstance(state, str):
        state, why = None, cap_room(state, sw, 1)[1]
        if why:
            return why
    if cap and state is not None and searches_today(state, when) >= cap:
        return f"{searches_today(state, when)} searches in the last 24 h (limit {cap}{page_searches_said(state, (when or time.time()) - 86400)})"
    hcap = sw.get("max_searches_per_hour") or 0
    if hcap and state is not None and searches_last_hour(state, when) >= hcap:
        return f"{searches_last_hour(state, when)} searches in the last hour (limit {hcap}, sweep.max_searches_per_hour{page_searches_said(state, (when or time.time()) - 3600)})"
    why = watching_guard(model, sw) or week_gb_guard({**week_readers(model, sw), **clients}, sw)
    if why:
        return why
    why = indexer_guard(clients, sw.get("indexer_backoff_share", 0.5)) if sw.get("indexer_guard", True) else None
    if why:
        return why
    why = sab_guard(model, sw)
    if why:
        return why
    if sw.get("health_guard", True):
        why = health_guard(clients)            # download client down, root folder gone, no indexer can search
        if why:
            return why
    if sw.get("command_guard", True):
        why = command_guard(clients, sw.get("max_queued_searches", 10))
        if why:
            return why
    if sw.get("root_free_guard", True):
        why = root_free_guard(clients, sw.get("root_free_margin_gb", ROOT_FREE_MARGIN_GB))
        if why:
            return why
    # /queue/status is one small call; the full queue is read only near the limit, to count a pack once
    total, exact = 0, False
    for n, (cli, app, ver) in clients.items():
        try:
            st = cli.get("/queue/status")
            if not isinstance(st, dict) or not _plain_int(st.get("totalCount")):
                raise RuntimeError("its answer to /queue/status has no total")
        except Exception as e:
            return f"cannot read {n} queue ({e})"
        total += int(st.get("totalCount") or 0)
        if sw.get("wait_on_queue_errors") and st.get("errors"):
            return f"{n} queue has errors"
    if total > sw["max_queue"]:
        total, exact, stuck = 0, True, queue_stuck_ids(model)
        for n, (cli, app, ver) in clients.items():
            try:
                q = queue_read(cli, app)
                total += len({r.get("downloadId") or r.get("id") for r in q.get("records") or []
                              if (n, str(r.get("downloadId") or "").lower()) not in stuck})
            except Exception as e:
                return f"cannot read {n} queue ({e})"
            if queue_truncated(q):
                return f"{n} queue has {q.get('totalRecords')} records, more than this tool reads: over the limit"
    if exact and total > sw["max_queue"]:
        return f"{total} downloads queued (limit {sw['max_queue']})"
    hg = host_guards(model, sw)
    for g in hg:
        if g["state"] == "wait":
            return g["detail"]
    # 0 bytes free is a full pool, not an unknown one: the pool guard must run (and hold), not be skipped
    free = next((g["free_bytes"] for g in hg if g["guard"] == "cache" and g.get("free_bytes") is not None), None)
    if free is not None and sw.get("pool_guard", True):
        why = pool_guard(clients, sw, free)
        if why:
            return why
    return budget_guard(model, sw, clients) or cloudflare_guard(model, sw)


POOL_GRAB_GB = 10        # assumed size of a grab when the queue gives nothing to average


def queue_truncated(q):
    """the arr has more queue records than the page holds: a count or sum from it is too low"""
    tr, recs = (q or {}).get("totalRecords"), (q or {}).get("records") or []
    return isinstance(tr, int) and tr > len(recs)


def queue_grab_id(cli, app, rec, item=None):
    """the id POST /queue/grab/{id} takes for this delayed record, or None. Sonarr 5's grab looks pending releases up
    by their /queue/details id, which differs from the paged /queue id (queue_record): the details record of the same
    release (same series, same title, still delayed) is the one, and only when there is exactly one."""
    details = cli.get("/queue/details" + (f"?{'movieId' if app == 'radarr' else 'seriesId'}={int(item)}"
                                          if item is not None and app in ("radarr", "sonarr") else "")) or []
    if not isinstance(details, list):
        return None
    if any(isinstance(r, dict) and r.get("id") == rec.get("id") for r in details):
        return rec.get("id")                         # one id scheme (Radarr, Sonarr 4, a tracked download)
    key = "movieId" if app == "radarr" else "seriesId"
    same = [r for r in details if isinstance(r, dict) and r.get(key) == rec.get(key) and r.get("title")
            and r.get("title") == rec.get("title") and str(r.get("status") or "").lower() in QUEUE_GRAB_STATES]
    return same[0].get("id") if len(same) == 1 and _plain_int(same[0].get("id")) else None




def pool_guard(clients, sw, free):
    """hold the sweep when what is still downloading plus the next batch would not fit in the download pool
    with sweep.pool_margin_gb (50) to spare. The pool's percent-full guard alone let a batch of large grabs start
    that the queue already had no room for."""
    left, sizes = 0, []
    for n, (cli, app, ver) in clients.items():
        try:
            q = queue_read(cli, app)
            recs = q.get("records") or []
        except Exception as e:
            return f"cannot read {n} queue for the download pool guard ({e})"
        if queue_truncated(q):
            return f"cannot size {n} queue for the download pool guard ({q.get('totalRecords')} records, more " \
                   f"than this tool reads)"
        seen = set()
        for r in recs:
            k = r.get("downloadId") or r.get("id")
            if k in seen:                       # a season pack is one download but one record per episode
                continue
            seen.add(k)
            left += int(r.get("sizeleft") or 0)
            if r.get("size"):
                sizes.append(int(r["size"]))
    est = sw.get("batch", 5) * (sum(sizes) / len(sizes) if sizes else POOL_GRAB_GB * 1e9)
    margin = float(sw.get("pool_margin_gb", 50)) * 1e9
    if left + est > free - margin:
        return (f"download pool: {left / 1e9:.0f} GB still downloading + about {est / 1e9:.0f} GB for the next batch "
                f"would leave less than {margin / 1e9:.0f} GB of {free / 1e9:,.0f} GB free")
    return None


HOST_GUARDS = ("cache", "mover", "parity")


def host_guards(model, sw):
    """[{guard, state, detail}] for the cache, mover and parity guards. state: "ok" (go), "wait" (hold the batch:
    busy, OR could not be evaluated - never skipped), "n/a" (static connection, or a guard the owner turned off in
    sweep.skip_guards because the server has no such thing: no cache pool, no mover, no Unraid parity)."""
    method = model.c.get("connection", {}).get("method")
    if method == "local":
        out = local_guards(model.c["connection"], sw)
    elif method == "ssh-discovery":
        out = ssh_guards(model, sw)
    else:
        why = "static connection: it needs the local or ssh-discovery connection"
        out = [{"guard": g, "state": "n/a", "detail": why} for g in HOST_GUARDS]
    skip = set(sw.get("skip_guards") or ())
    out = [{"guard": g["guard"], "state": "n/a", "detail": "turned off in sweep.skip_guards"}
           if g["guard"] in skip else g for g in out]
    return out + disk_guards(sw)


def disk_guards(sw):
    """sweep.disk_guards: [{path, max_pct}] checked with statvfs where this tool runs, whatever the connection method
    (a static setup had no disk guard at all). A path that reports zero size is a missing mount: it waits."""
    out = []
    for g in sw.get("disk_guards") or []:
        path, mx = g.get("path"), g.get("max_pct") or sw.get("max_cache_pct") or 75
        try:
            st = os.statvfs(path)
            if not st.f_blocks:
                raise OSError("reports zero size (not mounted?)")
            pct = round(100 * (st.f_blocks - st.f_bfree) / st.f_blocks)
            out.append({"guard": "disk", "state": "wait" if pct > mx else "ok",
                        "detail": f"disk {path} is {pct}% full" + (f" (limit {mx:g}%)" if pct > mx else "")})
        except OSError as e:
            out.append({"guard": "disk", "state": "wait", "detail": f"cannot read disk {path}: {e}"})
    return out


def ssh_guards(model, sw):
    # "[m]over": a plain pgrep -f '/usr/local/sbin/mover' also matches the remote `bash -c "<this command>"`
    # process itself, so the guard always reported "mover is running" and the sweep never ran
    # every check must answer, or its guard waits: an empty or cut-off reply never reads as ok for all three
    pool = sw.get("cache_pool")
    dfc = f"df -P {shlex.quote(pool)} | tail -1; " if pool else ""
    out = ssh_run(model, f"{dfc}if pgrep -f '/usr/local/sbin/[m]over' >/dev/null; "
                         f"then echo MOVER=1; else echo MOVER=0; fi; "
                         f"/usr/local/sbin/mdcmd status 2>/dev/null | grep -E '^(mdResync(Pos|Dt|Action)?|rdevStatus[.][0-9]+)='; echo GUARDS-END")
    if out is None or "GUARDS-END" not in out:
        why = "cannot reach the server over SSH for the cache/mover/parity guard"
        return [{"guard": g, "state": "wait", "detail": why} for g in ("cache", "mover", "parity")]
    m = re.search(r"\s(\d+)\s+(\d+)%\s+(\S+)", out)   # df -P: ... Available Capacity Mounted-on
    pct = int(m.group(2)) if m and pool else None
    on_root = bool(m and pool and m.group(3) == "/")         # 1.0.7: a folder of the root file system, not a pool
    free = int(m.group(1)) * 1024 if m and pool else None
    mx = sw.get("max_cache_pct") or 75
    if not pool:
        # the old default /mnt/cache doesn't exist on many servers (pools have their own names), so the guard
        # waited forever; doctor lists the pools to choose from
        cache = {"state": "wait", "detail": "cannot read the cache pool: sweep.cache_pool is not set (doctor lists "
                                            "your pools)"}
    elif pct is None:
        cache = {"state": "wait", "detail": f"cannot read how full {pool} is"}
    elif on_root:
        cache = {"state": "wait", "detail": f"cannot read cache pool {pool}: this path isn't a pool: it is a folder "
                                            "of the server's root file system (no pool is mounted there)"}
    elif pct > mx:
        cache = {"state": "wait", "detail": f"{pool} is {pct}% full"}
    else:
        cache = {"state": "ok", "detail": f"{pool} {pct}% full, {free / 1e9:,.0f} GB free", "free_bytes": free}
    mv = re.search(r"^MOVER=([01])\s*$", out, re.M)
    mover = ({"state": "wait", "detail": "cannot check the mover"} if not mv else
             {"state": "wait", "detail": "mover is running"} if mv.group(1) == "1" else {"state": "ok", "detail": "idle"})
    if not re.search(r"^mdResyncPos=\d+\s*$", out, re.M):
        parity = {"state": "wait", "detail": "cannot read parity state (no mdResyncPos from mdcmd status)"}
    else:
        parity = array_reading(out)
    return [dict(guard="cache", **cache), dict(guard="mover", **mover), dict(guard="parity", **parity)]


# file systems a cache pool can be (Unraid's btrfs, xfs and zfs pools; ext4 and the rest on other servers). Never a
# pool: Unraid's user shares (fuse.shfs, which spread over the array), the RAM root file system and the container's
# own layers
POOL_FSTYPES = ("btrfs", "xfs", "zfs", "ext4", "ext3", "ext2", "f2fs", "bcachefs", "reiserfs")
_POOL_SKIP_RX = re.compile(r"^/(proc|sys|dev|etc|run|tmp|usr|bin|sbin|lib|lib64|var|app|opt|root|boot|config|state)"
                           r"(/|\Z)")


def pool_problem(path, root="/"):
    """why a cache path isn't a pool of its own, else None: on the same file system as the container's root (a folder
    of the image, or of the host's RAM root file system, where /mnt/cache is an empty folder on a server whose pools
    have other names), or an empty folder (a pool always holds its shares' folders). Never raises: a path that can't
    be read says so"""
    try:
        st = os.stat(path)
        if st.st_dev == os.stat(root).st_dev:
            return "it is on this container's own file system, not a pool mounted there"
        if not os.listdir(path):
            return "the folder is empty (a pool holds its shares' folders: this looks like an empty folder, not a pool)"
    except OSError as e:
        return f"it can't be read: {e.strerror or e}"
    return None


def pool_candidates(mountinfo="/proc/self/mountinfo", limit=12):
    """the pools this container can see, from its mount table: [{"path", "whole": the pool's own top folder (else a
    folder inside one), "fs", "dev"}] for each directory mount of a disk file system (POOL_FSTYPES) outside the
    container's own folders. Read only; [] when the table can't be read (not Linux)"""
    out, seen = [], set()
    try:
        with open(mountinfo, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    for ln in lines:
        pre, sep, post = ln.partition(" - ")
        a, b = pre.split(), post.split()
        if not sep or len(a) < 5 or not b:
            continue
        mnt = a[4].replace("\\040", " ")
        if b[0] not in POOL_FSTYPES or mnt == "/" or _POOL_SKIP_RX.match(mnt) or mnt in seen:
            continue
        try:
            if not os.path.isdir(mnt):
                continue
        except OSError:
            continue
        seen.add(mnt)
        out.append({"path": mnt, "whole": a[3] == "/", "fs": b[0], "dev": a[2]})
        if len(out) >= limit:
            break
    return out


def local_guards(con, sw):
    """the same three checks from paths mounted into the container (checked on Unraid: a container sees
    the host's /proc/mdstat with the mdResync keys `mdcmd status` prints, and Unraid's mover writes
    /var/run/mover.pid while it runs, visible through a read-only /var/run mount)"""
    out = []
    pool = con.get("cache_pool")
    try:
        if not pool:
            raise OSError("connection.cache_pool is not set")
        why = pool_problem(pool)
        if why:
            # 1.0.7: an empty /mnt/cache read as "OK, 5% full", so the search never waited for a filling pool
            raise OSError(f"this path isn't a pool: {why}")
        st = os.statvfs(pool)
        if not st.f_blocks:
            raise OSError("reports zero size")
        pct = round(100 * (st.f_blocks - st.f_bfree) / st.f_blocks)
        mx = sw.get("max_cache_pct") or 75
        free = st.f_bavail * st.f_frsize
        out.append({"guard": "cache", "state": "wait" if pct > mx else "ok", "free_bytes": free,
                    "detail": f"cache is {pct}% full, {free / 1e9:,.0f} GB free" + (f" (limit {mx}%)" if pct > mx
                                                                                    else "")})
    except OSError as e:
        out.append({"guard": "cache", "state": "wait",
                    "detail": f"cannot read cache pool {pool or '(no path set)'}: {e}"})
    pid = con.get("mover_pid")
    run = os.path.dirname(pid or "")
    try:
        if not pid:
            raise OSError("connection.mover_pid is not set")
        if not os.listdir(run):              # the host's /var/run is never empty: an empty folder is a missing mount
            raise OSError(f"{run} is empty (mount the host's /var/run there)")
        running = os.path.exists(pid)
        out.append({"guard": "mover", "state": "wait" if running else "ok",
                    "detail": "mover is running" if running else "idle"})
    except OSError as e:
        out.append({"guard": "mover", "state": "wait",
                    "detail": f"cannot check the mover ({pid or 'no path set'}): {e}"})
    md = con.get("mdstat")
    try:
        if not md:
            raise OSError("connection.mdstat is not set")
        with open(md) as fh:
            text = fh.read()
        if not re.search(r"^mdResyncPos=\d+\s*$", text, re.M):
            raise OSError("no mdResyncPos line (not Unraid's md driver?)")
        out.append(dict(guard="parity", **array_reading(text)))
    except OSError as e:
        out.append({"guard": "parity", "state": "wait",
                    "detail": f"cannot read parity state ({md or 'no path set'}): {e}"})
    return out


# what Unraid's md driver says it is doing (mdResyncAction's first word), as the parity guard names it: a new disk
# being cleared is not a parity check (live review 2026-12-21, system-23). Words only: the guard waits the same way
RESYNC_ACTION_WORDS = {"check": "parity check is running", "recon": "parity sync or disk rebuild is running",
                       "clear": "disk clear is running (a new disk is being cleared)"}


def resync_running_words(mdcmd_out):
    """the parity guard's detail while the md driver works: what mdResyncAction says it is doing ("check P" a parity
    check, "recon P" a parity sync, "recon D5" a disk rebuild, "clear" a new disk being cleared); "parity check is
    running" when the line is missing or new"""
    m = re.search(r"^mdResyncAction=(\S+)(?:[ \t]+(\S+))?[ \t]*$", mdcmd_out or "", re.M)
    act, tgt = (m.group(1).lower(), (m.group(2) or "")) if m else ("", "")
    if act == "recon":
        return ("disk rebuild is running" if re.match(r"D\d", tgt) else "parity sync is running" if tgt[:1] in ("P", "Q")
                else RESYNC_ACTION_WORDS["recon"])
    return RESYNC_ACTION_WORDS.get(act, RESYNC_ACTION_WORDS["check"])


def disabled_disks(mdcmd_out):
    """the array disks Unraid has disabled, by name ("disk 5", "parity disk", "parity disk 2"), from the md driver's
    rdevStatus.N lines. A disabled data disk, there or taken out (DISK_DSBL, DISK_DSBL_NEW, DISK_NP_DSBL), is worked
    out from the others. The parity slots (0 and 29) count only with a disk in them: an empty one always reads
    DISK_NP_DSBL, and mdNumDisabled counts it too, so that number is never used"""
    out = []
    for n, st in re.findall(r"^rdevStatus\.(\d+)=(\S+)[ \t]*$", mdcmd_out or "", re.M):
        n = int(n)
        if "DSBL" not in st or (n in (0, 29) and st.startswith("DISK_NP")):
            continue
        out.append("parity disk" if n == 0 else "parity disk 2" if n == 29 else f"disk {n}")
    return out


def array_reading(mdcmd_out):
    """the parity guard's {"state", "detail"} from the md driver's lines: it waits while a check, sync, rebuild or
    clear runs, and while an array disk is disabled ("disabled": True: only the upgrade search waits for that)"""
    ps, off = parity_state(mdcmd_out), disabled_disks(mdcmd_out)
    if ps == "running":
        return {"state": "wait", "detail": resync_running_words(mdcmd_out)}
    if off:
        return {"state": "wait", "disabled": True, "detail":
                f"array {' and '.join(off)} {'is' if len(off) == 1 else 'are'} disabled: another failed disk could lose files"}
    return {"state": "ok", "detail": ps}


def parity_state(mdcmd_out):
    """'running' | 'paused' | 'idle' from `mdcmd status`. A paused check keeps its position (mdResyncPos > 0) but
    mdResync and mdResyncDt drop to 0; the old guard looked at the position only and waited all day for a check that
    was paused."""
    v = {k: int(x) for k, x in re.findall(r"^(mdResync|mdResyncPos|mdResyncDt)=(\d+)\s*$", mdcmd_out or "", re.M)}
    if v.get("mdResyncPos", 0) <= 0:
        return "idle"
    return "running" if v.get("mdResync", 0) > 0 or v.get("mdResyncDt", 0) > 0 else "paused"


# the upgrade lanes look for a better copy of a file that is fine; the fix lanes (language, hdr, badfile) look for a
# copy without a problem a report found. The fix lanes come last (a title is in the first lane that has it) and are
# off (0) until the owner gives each searches a day in sweep.lanes. Every lane only searches: never a delete.
OWN_SCORE = "own_score"
LANE_TARGETS = {}                        # {lane: the function that lists its rows}, for a lane a later part brings
# own_score (own_score.py) is for libraries with their own formats: after today's four, off (0) as the fix lanes are
SWEEP_LANES_DEFAULT = {"x264": None, "cf_score": 5, "cutoff": 2, "missing": 2, "own_score": 0, "language": 0, "hdr": 0,
                       "badfile": 0}
UPGRADE_LANES = ("x264", "cf_score", "cutoff", "missing")
FIX_LANES = ("language", "hdr", "badfile")
LANE_ORDER = UPGRADE_LANES + ("own_score",) + FIX_LANES
LANE_WHY = {"x264": "x264 file: an x265 tier would replace it",
            "cf_score": "x265 file scoring below the best tier its profile can reach",
            "cutoff": "quality below the profile's cutoff (e.g. 720p in a 1080p profile)",
            "missing": "monitored, released, no file",
            "own_score": "scores under the number you set for its library (sweep.own_score_under)",
            "language": "the file's name marks a wrong audio language (a language guard lowers its score): a "
                        "right-language release scores higher",
            "hdr": "4K file with Dolby Vision and no HDR10 fallback, SDR, or generated HDR: its profile scores a "
                   "better HDR release higher",
            "badfile": "the import check found the file broken (cut short, no sound, smaller video than its label, "
                       "far too small)"}
LANE_OFF_WORDS = "off until you set a daily limit (sweep.lanes.{lane} is 0)"


def sweep_lanes(sw):
    """{lane: searches per day (None = no lane cap, 0 = off)}. own_score always has a limit of its own: none is off"""
    out = dict(SWEEP_LANES_DEFAULT)
    out.update({k: v for k, v in (sw.get("lanes") or {}).items() if not k.startswith("_")})
    out[OWN_SCORE] = out[OWN_SCORE] or 0
    return out


def movie_files(cli, ids, chunk=200):
    """{movieId: its file, scored}. Radarr's /movie list carries no score nor formats (checked live); /moviefile with
    repeated movieId does, 200 movies a call"""
    out, ids = {}, list(ids)
    for i in range(0, len(ids), chunk):
        part = ids[i:i + chunk]
        for f in cli.get("/moviefile?" + "&".join(f"movieId={x}" for x in part)) or []:
            if isinstance(f, dict) and f.get("movieId") is not None:
                out[f["movieId"]] = f
    return out


def _tier_best(profile, tier_names):
    """the best score a tier format can give in this profile (a custom tier's included), or None"""
    s = [fi.get("score") or 0 for fi in profile.get("formatItems") or [] if fi.get("name") in tier_names]
    return max(s) if s else None


def best_tier_names(R):
    """the formats _tier_best reads: the x265 tiers and the owner's own ranks (custom_tiers)"""
    return set(R["tier_cf"].values()) | set(R.get("custom_cf") or ())


def _tag_labels(v):
    return {str(x).strip().lower() for x in (v or []) if str(x).strip() and not str(x).startswith("_")}


def sweep_tag_sets(cli, sw):
    """sweep.include_tags / exclude_tags (the arr's tag labels, any case) -> (include ids or None, exclude ids).
    (None, set()) when neither is set. Raises when they are set and the arr's tags can't be read: a title that should
    be left alone must not be searched because a label wasn't looked up (the caller skips the library)."""
    inc, exc = _tag_labels(sw.get("include_tags")), _tag_labels(sw.get("exclude_tags"))
    lx = {L: _tag_labels(v) for L, v in (sw.get("lane_exclude_tags") or {}).items()
          if L in LANE_ORDER and isinstance(v, list)}
    lx = {L: v for L, v in lx.items() if v}
    if not inc and not exc and not lx:
        return None, set(), {}
    tags = cli.get("/tag")
    if not isinstance(tags, list):
        raise RuntimeError("Radarr/Sonarr's tags were not read")
    by = {str(t.get("label") or "").lower(): t.get("id") for t in tags if isinstance(t, dict)}
    return (({by[x] for x in inc if x in by} if inc else None), {by[x] for x in exc if x in by},
            {L: {by[x] for x in v if x in by} for L, v in lx.items()})


def tag_skip(tag_ids, tsets, lane=None):
    """why a title is left out by sweep.include_tags / exclude_tags (and, for one lane, sweep.lane_exclude_tags),
    or "" """
    incl, excl = tsets[0], tsets[1]
    t = set(tag_ids or [])
    if excl and t & excl:
        return "it has a tag in sweep.exclude_tags"
    lx = (tsets[2] if len(tsets) > 2 else None) or {}
    if lane and t & (lx.get(lane) or set()):
        return f"it has a tag in sweep.lane_exclude_tags.{lane}"
    if incl is not None and not (t & incl):
        return "it has none of the tags in sweep.include_tags"
    return ""


def release_ts(rec, app):
    """when a missing title became available: Radarr, the first of its digital and physical release (else its
    cinema date); Sonarr, the episode's air date. None when the arr gives no date."""
    if app == "radarr":
        ts = [t for t in (_iso_ts(rec.get("digitalRelease")), _iso_ts(rec.get("physicalRelease"))) if t]
        return min(ts) if ts else _iso_ts(rec.get("inCinemas"))
    return _iso_ts(rec.get("airDateUtc"))


def sweep_context(model, n, cli, app, sw, items=None, score_ids=None, prov=None):
    """what item_targets needs about one library: its profiles, the best tier score each reaches, the tier formats,
    and (Radarr) the files and their scores. score_ids: the movies whose files to read (default: every monitored one
    with a file). prov: read_provenance's {instance: index} (the hand-picked and score-drift guards)"""
    lanes = sweep_lanes(sw)
    plist = cli.get("/qualityprofile") or []
    pfull = {p["id"]: p for p in plist}
    b = Builder(model, n)
    R = b.build()
    tier_names = rank_formats(b, R)
    best_names = best_tier_names(R)
    ctx = {"R": R, "lib": model.inst(n) or {}, "lanes": lanes, "min_gain": sw.get("cf_score_min_gain", 500), "sw": sw,
           "profs": {p["id"]: p["name"] for p in plist}, "pfull": pfull, "tier_names": tier_names,
           "best": {pid: _tier_best(p, best_names) for pid, p in pfull.items()}, "mscore": {}, "mfile": {},
           # the compact-collection guard: a Managed library's compact tiers (an add-on library has no ladder)
           "compact_names": ({R["tier_cf"][t] for t in COMPACT_TIERS if R["tier_cf"].get(t)}
                             if (model.inst(n) or {}).get("mode") == "tiered" else set()),
           # where the files came from (read_provenance): this library's index, None when its history wasn't read
           "prov": (prov or {}).get(n), "label_cost": label_cost_reader(model, n, app, R),
           "rescored": rescored_reader(model, n, plist), **sweep_holds_on(model, sw, n)}
    try:
        ctx["tags"] = sweep_tag_sets(cli, sw)
    except Exception:
        ctx["tags"] = None                       # set but not read: item_targets leaves every title out
    if app == "radarr" and (lanes.get("cf_score") != 0 or lanes.get("x264") != 0):
        if score_ids is None:
            score_ids = [it["id"] for it in items or [] if it.get("monitored") and it.get("hasFile")]
        ctx["mfile"] = movie_files(cli, score_ids)
        ctx["mscore"] = {k: f["customFormatScore"] for k, f in ctx["mfile"].items()
                         if _cf_int(f.get("customFormatScore"))}
    return ctx


# ---------------------------------------------------------------- 1.1.1: the guards (never make a library worse)
# A would-be x264 / cf_score / cutoff target is held, never searched, when one of these says the owner chose the file
# or the tool's own scores moved under it. Each guard (but the until score, which is plain arithmetic) has an off
# switch, on unless set to false; turning one off is the owner's writer switch (AGENTS.md rule 8).
SWEEP_GUARD_KEYS = {"blocked": "respect_blocked", "handpicked": "respect_handpicked", "drift": "respect_score_drift",
                    "compact": "respect_compact_collections"}
# the order a held row names its guard in (the first that holds), and the preview's words for each class
SWEEP_GUARD_ORDER = ("until", "blocked", "handpicked", "drift", "compact", "unread", "grabbed", "once", "gained",
                     "hdr", "lossless")
SWEEP_GUARD_WORDS = {
    "until": "at its profile's until score",
    "blocked": "scored as blocked",
    "handpicked": "hand-picked",
    "drift": "scored lower than when it was grabbed",
    "compact": "a compact collection",
    "unread": "grab history not read",
    # 1.2.0: only the search by the owner's own scores has these three (own_score_holds)
    "grabbed": "its release scored higher than the file does",
    "once": "searched once, and where it came from isn't known",
    "gained": "the last round gained nothing",
    # 1.2.9: the owner's choice per library (SWEEP_HOLDS)
    "hdr": "your hold on HDR",
    "lossless": "your hold on lossless sound",
}
# 1.2.9 (the owner's choice of 2026-12-28): Radarr and Sonarr look at the quality before the score, so a better quality
# can cost a file its HDR or its lossless sound, and so can a better score. {guard: the sweep key, {library: true}}: only an
# explicit true holds a library's files with it back from every lane that looks for a better file (cutoff, x264, cf_score,
# own_score), and off is the default. The fix lanes and the missing one replace no good file
SWEEP_HOLDS = {"hdr": "hold_hdr", "lossless": "hold_lossless"}
DRIFT_STEP = 500                 # one tier step (the ladder's ranks are 500 apart): a drop past it holds the file
DRIFT_FROM_MIN = 1000            # only a file that was grabbed as something (unknown WEB-DL and up): an unknown x264 that
                                 # went from 25 to -525 is no choice to keep, and the search may replace it
BLOCK_SCORE = -10000             # a format scored this low (or lower) is a block format
COMPACT_TIERS = ("compact", "compact2", "megusta")
COMPACT_SHARE = 0.6              # "mostly one compact group": at least this share of the title's (season's) files
COMPACT_SMALL = 2                # a set this small (a movie, a 1-2 file season) is "100% one group" by arithmetic:
                                 # held only when its compact files weren't all grabbed automatically
COMPACT_AUTO_SOURCES = ("Rss", "Search", "UserInvokedSearch", "ReleasePush")   # the grabs no one picked by hand
PROV_FILE = "sweep-provenance.json"
PROV_READ_FILE = "sweep-provenance-read.json"    # 1.2.9: how far a start that found nothing new has read, so the big file stays as it is
PROV_MATCH_SECONDS = 600         # a file's dateAdded and its import's history date are seconds apart
PROV_GRAB_KEEP_DAYS = 120        # a grab whose import hasn't come in this long is let go
PROV_READ = 3                    # what a cached import holds: 2 also keeps its file's id, release and own score (1.1.3),
                                 # 3 the name its release was grabbed by (1.2.0)
PROV_OVERLAP = 86400             # each read starts a day before the last one ended (a record dated late is not lost)
HANDPICKED_SOURCES = ("InteractiveSearch", "manual")
# 1.1.1: the owner's per-title release (Allow an upgrade…, act --do=sweep-allow): an allow in
# sweep-meta.json lifts only these guards for one target, and only while its files are the ones the owner saw
# (files_fp). Never the until score (arithmetic: nothing to search for), never a block-scored file, never unread
SWEEP_ALLOW_GUARDS = ("drift", "handpicked", "compact")
SWEEP_ALLOW_KEY_RX = re.compile(r"^[0-9a-f]{16}-(?:drift|handpicked|compact)(?:\.(?:drift|handpicked|compact)){0,2}\Z")
SWEEP_ALLOW_NAMES = 5            # file names a held row keeps for the confirm (the count covers them all)


def sweep_guards_on(sw):
    """{guard: on}: every guard is on unless its sweep key is false"""
    return {g: (sw or {}).get(k) is not False for g, k in SWEEP_GUARD_KEYS.items()}


def sweep_hold_strays(sw, libs):
    """1.2.10: the names a hold of SWEEP_HOLDS is on for that are no library of libs: one renamed by hand in the config file
    (its files are searched again, so it is said), or one that was removed by 1.2.9"""
    maps = [(sw or {}).get(k) for k in SWEEP_HOLDS.values()]
    return sorted({n for v in maps if isinstance(v, dict) for n, x in v.items()
                   if x is True and not str(n).startswith("_") and n not in (libs or {})})


def say_hold_strays(model, sw):
    """a line of the search's log for each name of sweep_hold_strays"""
    for n in sweep_hold_strays(sw, model.c.get("instances")):
        print(f"  the hold on files with HDR or lossless sound is set for {n}, which is no library in the config: it holds nothing "
              "(renamed? Tick the hold for its new name on Settings → Schedule). To end this message, take the old name out of "
              "sweep.hold_hdr and sweep.hold_lossless in the config file.", flush=True)


def sweep_holds_on(model, sw, n):
    """for hold_reasons' ctx: "keeps", the guards of SWEEP_HOLDS the owner turned on for library n, and what lossless is"""
    maps = {g: (sw or {}).get(k) for g, k in SWEEP_HOLDS.items()}
    return {"keeps": [g for g, v in maps.items() if isinstance(v, dict) and v.get(n) is True],
            "lossless_re": model.d["lossless_audio_re"]}


def held_kind(g, files, lossless_re):
    """why a hold of SWEEP_HOLDS keeps these files (the movie's, or the whole season's: a search can replace each), or "".
    A file whose sound or picture the app hasn't read is kept too, and so is a title none of whose files was seen"""
    unread, what = not files, "lossless sound" if g == "lossless" else "HDR"
    for f in files or ():
        mi = f.get("mediaInfo") or {}
        if g == "lossless":
            codecs = audio_codecs(mi)
            hit = next((c for c in codecs if re.search(lossless_re, c, re.I)), "")
            unread = unread or not codecs
        else:
            kinds = [mi.get(k) for k in ("videoDynamicRangeType", "videoDynamicRange")]
            hit = next((str(k).strip() for k in kinds if str(k or "").strip().upper() not in ("", "SDR")), "")
            unread = unread or kinds == [None, None]
        if hit:
            return f"it has {what}{f' ({hit[:30]})' if hit != what else ''}, which you hold for this library (sweep.{SWEEP_HOLDS[g]})"
    return f"whether it has {what} isn't known yet, and you hold that for this library (sweep.{SWEEP_HOLDS[g]})" if unread else ""


def _hist_int(v):
    """a history data value (the arrs store them as text) -> int, else None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _hist_kind(r):
    t = r.get("eventType")
    if t in ("grabbed", 1):
        return "grab"
    if t in ("downloadFolderImported", 3):
        return "import"
    return None


def provenance_update(cache, recs, app, now_ts):
    """fold history records (grabbed, downloadFolderImported) into one library's provenance cache, in place.
    grabs: {downloadId: [ts, score at grab, releaseSource, release]}; imports: {history id: [item id, ts, score, source,
    file id, release, import score, grabbed release]} where score is the higher of the import's and its grab's customFormatScore, source is
    the grab's releaseSource, or "manual" for an import with no download id (a manual import), file id is the id the
    arr gave the imported file (data.fileId) and import score the import's own. release is what the download client called
    it, which can lack the group the grabbed release's name has. Each None when the arr gave none"""
    grabs, imps = cache.setdefault("grabs", {}), cache.setdefault("imports", {})
    item_key = "movieId" if app == "radarr" else "seriesId"
    recs = sorted((r for r in recs if isinstance(r, dict)), key=lambda r: (_hist_kind(r) != "grab", r.get("date") or ""))
    for r in recs:
        kind, d = _hist_kind(r), r.get("data") if isinstance(r.get("data"), dict) else {}
        ts, dl = _iso_ts(r.get("date")), str(r.get("downloadId") or "").strip().lower()
        if kind == "grab" and dl and ts:
            grabs[dl] = [ts, _hist_int(d.get("customFormatScore")), str(d.get("releaseSource") or "")[:40] or None,
                         str(r.get("sourceTitle") or "")[:300] or None]
        elif kind == "import" and ts and _plain_int(r.get(item_key)) and r.get("id") is not None:
            g = grabs.get(dl) if dl else None
            sc = [x for x in (_hist_int(d.get("customFormatScore")), g[1] if g else None) if x is not None]
            src = (g[2] if g else None) if dl else "manual"
            imps[str(r["id"])] = [r[item_key], ts, max(sc) if sc else None, src, _hist_int(d.get("fileId")) or None,
                                  str(r.get("sourceTitle") or "")[:200] or None, _hist_int(d.get("customFormatScore")),
                                  g[3] if g and len(g) > 3 else None]
    cut = now_ts - PROV_GRAB_KEEP_DAYS * 86400
    for k in [k for k, v in grabs.items() if not isinstance(v, list) or (v[0] or 0) < cut]:
        del grabs[k]
    return cache


def provenance_index(cache):
    """{item id (text): [[ts, score, source, file id, release, import score, grabbed release], ...]} from one library's
    cache (None for what an older one doesn't hold)"""
    out = collections.defaultdict(list)
    for v in ((cache or {}).get("imports") or {}).values():
        if isinstance(v, list) and len(v) in (4, 7, 8):
            out[str(v[0])].append((v + [None] * 4)[1:8])
    return dict(out)


def load_provenance(model):
    """the cached provenance file as it is (no read of an arr): {instance: cache}; {} when there is none. Each cache's
    read_to is the later one of PROV_READ_FILE, when that was written for this very file"""
    try:
        with open(state_path(model, PROV_FILE)) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    caches = d.get("instances") if isinstance(d, dict) and isinstance(d.get("instances"), dict) else {}
    try:
        with open(state_path(model, PROV_READ_FILE)) as fh:
            d = json.load(fh)
        to = d["read_to"] if d["of"] == _prov_stamp(model) else {}
        for n, c in caches.items():
            if isinstance(c, dict) and (_iso_ts(to.get(n)) or 0) > (_iso_ts(c.get("read_to")) or 0):
                c["read_to"] = to[n]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass                             # none, or damaged: the file's own times, so a little is read again
    return caches


def _prov_stamp(model):
    """which provenance file PROV_READ_FILE belongs to: another one (put back from a copy) hasn't read that far"""
    st = os.stat(state_path(model, PROV_FILE))
    return [st.st_size, st.st_mtime_ns]


@contextlib.contextmanager
def prov_lock(model, alone=False):
    """1.3.0: held from the read of PROV_FILE to its write -> whether it is held. Each read of the history shares it (as before,
    they don't wait for each other); the audit's cleaning (alone) gets it only while nobody reads, and holds it for a moment.
    A folder that can't have the lock file: a read goes on without it, the cleaning doesn't run"""
    import fcntl
    try:
        fh = open(_flock_path(state_path(model, PROV_FILE)), "a")
    except OSError:
        yield False
        return
    try:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB if alone else fcntl.LOCK_SH)
        except OSError:
            yield False
        else:
            yield True
    finally:
        fh.close()


# what provenance_update never reads of a history record
PROV_DROP = frozenset(("quality", "languages", "customFormats", "qualityCutoffNotMet", "droppedPath", "importedPath", "nzbInfoUrl",
                       "downloadUrl", "guid", "indexer", "publishedDate", "size", "releaseHash", "torrentInfoHash"))


def read_provenance(model, clients, sw, now_ts=None, always=False):
    """_read_provenance, with the file kept from the audit's cleaning meanwhile"""
    with prov_lock(model):
        return _read_provenance(model, clients, sw, now_ts, always)


def _read_provenance(model, clients, sw, now_ts, always):
    """where each library's files came from: {instance: index (provenance_index) or None when its history couldn't
    be read and nothing was cached}. Read-only on the arrs: the grab and import history since the last read
    (/history/since, the first read takes it all), kept in state/sweep-provenance.json. {} when the hand-picked and
    score-drift guards are both off (nothing is read), unless always (own_score has rules of its own that need it)"""
    on = sweep_guards_on(sw)
    if not (always or on["handpicked"] or on["drift"]):
        return {}
    now_ts = now_ts or time.time()
    caches, out, changed, read = load_provenance(model), {}, False, False
    prot = sweep_protected(model, sw)
    for n, (cli, app, *_) in clients.items():
        if app not in ("radarr", "sonarr"):
            continue
        if not (n in prot or (not model.protected(n) and model.inst(n).get("mode") in ("tiered", "addon"))):
            continue
        c = caches.get(n) if isinstance(caches.get(n), dict) and caches[n].get("app") == app else None
        # a cache from before 1.1.3 has no file ids: the history is read from the start once, over it
        was = _iso_ts(c.get("read_to")) or 0 if c else 0
        since_ts = was - PROV_OVERLAP if c and c.get("read") == PROV_READ else 0
        since = utc_from_ts(max(0, since_ts)).strftime("%Y-%m-%dT%H:%M:%SZ")
        stamp = utc_from_ts(now_ts).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            recs = history_since(cli, since, ["grabbed", "downloadFolderImported"], drop=PROV_DROP)
        except Exception as e:                       # noqa: BLE001  the cache (if any) still answers, stale
            print(f"  {n}: grab history not read ({redact(str(e))[:80]})"
                  + ("; the guards use what was read before" if c else
                     "; its upgrade targets are held until it can be read"))
            out[n] = provenance_index(c) if c else None
            continue
        c = c or {"app": app}
        had = (dict(c.get("grabs") or {}), dict(c.get("imports") or {}), c.get("read"))
        provenance_update(c, recs, app, now_ts)
        # was > now_ts: the clock ran ahead at the last read. That date must go from the big file too, or it wins over the
        # right one at each load, and what is imported until then is never learned
        changed = changed or n not in caches or had != (c["grabs"], c["imports"], PROV_READ) or was > now_ts
        c["read_to"], c["read"], read = stamp, PROV_READ, True
        caches[n] = c
        out[n] = provenance_index(c)
    if read:
        try:
            # megabytes on a large library, at each start of the search: written only when a grab or an import is new
            if changed:
                write_json_atomic(state_path(model, PROV_FILE), {"schema": 1, "instances": caches})
            else:
                write_json_atomic(state_path(model, PROV_READ_FILE), {
                    "of": _prov_stamp(model), "read_to": {n: c.get("read_to") for n, c in caches.items() if isinstance(c, dict)}})
        except OSError as e:
            print(f"  grab history cache not written: {e}")
    return out


def file_provenance(index, item_id, f):
    """the import a file came from -> provenance_index's row, or None: the import of this title whose date is closest to
    the file's dateAdded, within PROV_MATCH_SECONDS. 1.1.3: never one that names another file's id: the episodes of a
    series imported together are seconds apart, and one's score was read as another's"""
    fts = _iso_ts((f or {}).get("dateAdded"))
    if not fts or not index:
        return None
    best = None
    fid = (f or {}).get("id")
    for e in index.get(str(item_id)) or []:
        if len(e) > 3 and _plain_int(e[3]) and _plain_int(fid) and e[3] != fid:
            continue
        d = abs((e[0] or 0) - fts)
        if d <= PROV_MATCH_SECONDS and (best is None or d < best[0]):
            best = (d, e)
    return best[1] if best else None


def _profile_scores(prof):
    return {fi.get("name"): fi.get("score") for fi in (prof or {}).get("formatItems") or []
            if isinstance(fi, dict) and _cf_int(fi.get("score"))}


# block formats that match only a group or a word in the name (a low-quality group, a dub or audio-description tag):
# the owner's call (2026-12-20) is that the upgrade search may replace a file whose every block is one of these. Not
# here, so still held: 3D, Extras, HDR/DV, Hi10P, Suspicious release, the language guards that read the arr's own
# language (Not original language, Language code tag, Dual audio) and the edition and Efficient refusals, which can
# be a choice
NAME_MATCH_BLOCKS = frozenset(("LQ groups (block)", "LQ titles (block)", "LQ", "LQ (Release Title)",
                               "Foreign dub (RU/UA)", "Polish voice-over (block)",
                               "AI dub (block)", "Audio description"))


def _file_blocks(f, pscore):
    """[(name, score), ...]: the formats on this file that its profile scores at or below BLOCK_SCORE"""
    return [(c["name"], pscore[c["name"]]) for c in f.get("customFormats") or []
            if isinstance(c, dict) and c.get("name") and isinstance(pscore.get(c["name"]), int)
            and pscore[c["name"]] <= BLOCK_SCORE]


def _file_blocked(f, prof, pscore):
    """why a file counts as block-scored ("" when it doesn't): it carries a format its profile scores at or below
    BLOCK_SCORE (the -10000 range, far under any minFormatScore), or it scores that low in all"""
    b = _file_blocks(f, pscore)
    if b:
        return f"its file carries '{b[0][0]}' ({b[0][1]:,})"
    sc = f.get("customFormatScore")
    if _cf_int(sc) and sc <= BLOCK_SCORE:
        return f"its file scores {sc:,}"
    return ""


def name_match_block(f, pscore):
    """True when every block format on the file is a name match (NAME_MATCH_BLOCKS): a low-quality group or a dub
    tag, which the upgrade search may replace. False with no block format at all (a file that only scores that low
    in sum stays held: its reason isn't known)"""
    b = _file_blocks(f, pscore)
    return bool(b) and all(nm in NAME_MATCH_BLOCKS for nm, _ in b)


LQ_SOURCES = ("tv", "television", "dvd")       # the arrs' quality sources that are SDTV or DVD at 576 lines or fewer
LQ_NAME_RX = re.compile(r"\b(?:xvid|divx)\b", re.I)


def certain_lq(f):
    """True when the arr's own record says the file is low quality, whatever format matched: its stored quality is
    SDTV or DVD (source tv/television/dvd at 576 lines or fewer), or its scene or file name says XviD or DivX. A
    block-scored file like that is no false match to check first: the upgrade search may replace it"""
    q = ((f or {}).get("quality") or {}).get("quality") or {}
    src, res = str(q.get("source") or "").lower(), q.get("resolution")
    if src in LQ_SOURCES and isinstance(res, int) and not isinstance(res, bool) and 0 < res <= 576:
        return True
    name = " ".join(str((f or {}).get(k) or "") for k in ("sceneName", "relativePath"))
    return bool(LQ_NAME_RX.search(name.replace("_", " ")))


def compact_collection(files, compact_names):
    """(group, share) when at least COMPACT_SHARE of these files are one compact group (a file scored by a compact
    tier format), else None"""
    if not files or not compact_names:
        return None
    by = collections.Counter()
    for f in files:
        names = {c.get("name") for c in f.get("customFormats") or [] if isinstance(c, dict)}
        # a legacy label (LEGACYREPLACE above all: the owner's "replace me") is never a compact group
        if names & compact_names and not str(f.get("releaseGroup") or "").strip().upper().startswith("LEGACY"):
            by[str(f.get("releaseGroup") or "?").strip().lower()] += 1
    if not by:
        return None
    g, k = by.most_common(1)[0]
    share = k / len(files)
    return (g, share) if share >= COMPACT_SHARE else None


def compact_auto_grabbed(files, compact_names, prov, item_id):
    """True when every compact file in `files` came from an automatic grab (COMPACT_AUTO_SOURCES, the history says
    so): for a movie or a 1-2 file season that is the arr's or the upgrade search's own pick, not a choice to keep.
    False when the history isn't read, a compact file has no matched grab, or one was picked or imported by hand"""
    if prov is None:
        return False
    hits = [f for f in files or () if {c.get("name") for c in f.get("customFormats") or [] if isinstance(c, dict)}
            & (compact_names or set())]
    for f in hits:
        p = file_provenance(prov, item_id, f)
        if not p or p[2] not in COMPACT_AUTO_SOURCES:
            return False
    return bool(hits)


def _res_codec(name):
    """(resolution, codec) a release name says, each 0 or "" when it says none"""
    m = re.search(r"(?i)(?<![0-9a-z])(2160|1080|720|576|480)[pi](?![0-9a-z])", str(name or ""))
    x5 = re.search(r"(?i)(?<![0-9a-z])(?:x265|hevc|h[ .]?265)(?![0-9a-z])", str(name or ""))
    x4 = re.search(r"(?i)(?<![0-9a-z])(?:x264|avc|h[ .]?264)(?![0-9a-z])", str(name or ""))
    return int(m.group(1)) if m else 0, "x265" if x5 and not x4 else "x264" if x4 and not x5 else ""


def file_not_as_named(f, release):
    """1.1.3 (LIB-8): what MediaInfo measured of a file against its release name -> ("720p x265", "1080p x264") when the
    resolution or the codec differs, else None (one side not known: no claim)"""
    rres, rcod = _res_codec(release)
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    fres, fcod = measured_res(mi), file_codec(f)
    rres = 480 if rres in (480, 576) else rres
    bad_res = bool(rres and fres and rres != fres)
    bad_cod = bool(rcod and fcod in ("x264", "x265") and rcod != fcod)
    if not (bad_res or bad_cod):
        return None

    def words(res, cod):
        return " ".join(x for x in (f"{res}p" if bad_res else "", cod if bad_cod else "") if x)
    return words(fres, fcod), words(rres, rcod)


def labels_before(model, n):
    """{file id: the release group it had before the low score} for one library, from the journals of relabel-replace and
    relabel-real (the newest press of a file wins). Reads only"""
    out, d = {}, state_path(model, "journals")
    try:
        names = [x for x in os.listdir(d) if re.fullmatch(r"replace-(?:label|real)-\d{8}-\d{6}\.jsonl", x)]
    except OSError:
        return out
    for x in sorted(names, key=lambda x: x[-21:]):
        try:
            with open(os.path.join(d, x), encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("instance") == n and r.get("phase") in ("ok", "unknown") and \
                    r.get("kind") in (REPLABEL_KIND, REALLOW_KIND) and isinstance(r.get("old"), dict) and \
                    r["old"].get("releaseGroup"):
                out[r.get("file")] = str(r["old"]["releaseGroup"]).strip()
    return out


def label_cost_reader(model, n, app, R=None):
    """1.1.3 (PROB-1): what the tool's own replace label (tool_set_label: Let the upgrade search replace…) costs a file, so
    the score-drift guard can leave out exactly that: a function (file, its release name, its profile's name) -> points.
    Both sides are scored offline the same way (this library's formats, the same name, size and resolution), once with
    the label as the group and once with the group the file had before it, so only the label differs: a drop the file
    had already (another group in its name than its release says) is no part of it (SAFE-1). That group is the one the
    press's journal says (labels_before), else the one in the file's own name. 0 for every other file, in a library that
    isn't Managed, and when neither says a group (then the guard stays as it is)"""
    if (model.inst(n) or {}).get("mode") != "tiered" or model.protected(n):
        return lambda f, release, pname: 0
    kept, before = {}, {}

    def cost(f, release, pname):
        label = str(f.get("releaseGroup") or "").strip()
        if not tool_set_label(model, label):
            return 0
        name = _base_name(f.get("relativePath") or f.get("path"))
        title = str(f.get("sceneName") or release or ARR_MEDIA_EXT_RX.sub("", name) or "")
        if not before:
            before["by"] = labels_before(model, n)
        group = before["by"].get(f.get("id")) or _parse_ctx(release_title(name)).get("group") or ""
        if tool_set_label(model, group):
            group = ""
        size = f.get("size")
        if not title or not group or not isinstance(size, (int, float)) or isinstance(size, bool) or size <= 0:
            return 0
        if not kept:
            kept["b"] = Builder(model, n)
            kept["R"] = R or kept["b"].build()
            kept["cfs"] = prepare_cfs(kept["R"]["cfs"].values())
        q = ((f.get("quality") or {}).get("quality") or {}).get("resolution")
        over = {"size_gib": size / 1024 ** 3, "release_type": 1}
        if _cf_int(q) and q > 0:
            over["resolution"] = q

        def score(g):
            return _whatif_score(kept["b"], kept["R"], evaluate(kept["cfs"], title, app, filename=name or "", group=g,
                                                                **over), pname)
        return max(0, score(group) - score(label))
    return cost


def drift_words(hits, app):
    """the score-drift hold in words: the episode and the file it is about (the biggest drop), and what is known of why.
    hits: [(file, provenance row)]; a file with the tool's replace label comes with the score it has without it"""
    f, p = max(hits, key=lambda h: h[1][1] - h[0]["customFormatScore"])
    fs, p = f["customFormatScore"], list(p) + [None] * 3
    name = os.path.basename(str(f.get("relativePath") or f.get("path") or "").replace("\\", "/")).replace(";", ",")
    ep = re.search(r"(?i)(?<![a-z0-9])S\d{1,4}E\d{1,4}(?:-?E\d{1,4})*", name) if app == "sonarr" else None
    who = (f"{ep.group(0).upper()}'s file" if ep else "its file") + (
        f" ({name[:87] + '…' if len(name) > 88 else name})" if app == "sonarr" and name else "")
    more = f" ({len(hits) - 1} more of its files dropped too)" if len(hits) > 1 else ""
    odd = file_not_as_named(f, p[4])
    if odd:
        why = f"{who} is {odd[0]}, but its release was named {odd[1]}: it scored {p[1]:,} at the grab and scores {fs:,} now"
    elif _cf_int(p[5]) and p[1] - p[5] > DRIFT_STEP:
        why = (f"{who} scored {p[5]:,} at its import, its release {p[1]:,} at the grab, and it scores {fs:,} now: the "
               "file is not what the release scored as")
    else:
        why = f"{who} scored {p[1]:,} when it was grabbed and scores {fs:,} now: the scores moved, not the file"
    if f.get("_label_cost"):
        why += " (its low score from Let the upgrade search replace… left out)"
    return f"{why}{more}. Check it before the upgrade search replaces it (sweep.{SWEEP_GUARD_KEYS['drift']})"


def drift_score(p, f, label_cost=None, pname="", rescored=None):
    """the score-drift guard's rule for one file (hold_reasons; the plan's FILES DEMOTED asks it with the score the file
    will have): its score when the guard holds it, None when it doesn't. p: its import (file_provenance). A file with
    the tool's own low score counts without that label's drop (label_cost: label_cost_reader's): that is no drift, any
    other drop of the same file still is. rescored (rescored_reader's): the points an Apply took away since the grab by
    setting a format that still matches the file to 0 leave its grab score, or every file of a library that starts or
    leaves Managed would be held for a score this tool changed"""
    fs = f.get("customFormatScore")
    if not (_cf_int(p[1]) and _cf_int(fs) and p[1] >= DRIFT_FROM_MIN and p[1] - fs > DRIFT_STEP):
        return None
    fs += label_cost(f, p[4] if len(p) > 4 else None, pname) if label_cost else 0
    return fs if p[1] - (rescored(f, p, pname) if rescored else 0) - fs > DRIFT_STEP else None


def hold_reasons(r, target, season_files, title_files, prof, pname, ctx, app, item_id):
    """[(guard, words), ...]: every guard that holds a would-be target, in SWEEP_GUARD_ORDER ([] when none does).
    target: the files that make it a target; season_files: every file a search for it could replace (a season search
    replaces the whole season); title_files: every file of the title (the compact-collection guard looks at the whole
    title first). The until score is alone when it holds (plain arithmetic: nothing to lift). Every guard is listed,
    not only the first, so the owner's Allow an upgrade… (SWEEP_ALLOW_GUARDS) can lift one and the
    next still holds"""
    on = sweep_guards_on(ctx.get("sw"))
    cut = (prof or {}).get("cutoffFormatScore")
    sc = [f.get("customFormatScore") for f in target if _cf_int(f.get("customFormatScore"))]
    if _cf_int(cut) and target and len(sc) == len(target) and min(sc) >= cut:
        return [("until", (f"its file{' scores' if len(sc) == 1 else 's score at least'} {min(sc):,}, at or above "
                           f"its profile's until score ({cut:,}): Radarr/Sonarr won't upgrade it"))]
    out = []
    pscore = _profile_scores(prof)
    if on["blocked"]:
        for f in season_files:
            why = _file_blocked(f, prof, pscore)
            # an SDTV, DVD or XviD file is a true block, and a group or dub-tag match is the owner's to replace
            if why and not certain_lq(f) and not name_match_block(f, pscore):
                out.append(("blocked", (f"{why}: a block format, maybe a false match; check it before the upgrade "
                                        f"search replaces it (sweep.{SWEEP_GUARD_KEYS['blocked']})")))
                break
    if on["handpicked"] or on["drift"]:
        prov = ctx.get("prov")
        if prov is None:
            out.append(("unread", ("the grab history wasn't read, so the hand-picked and score-drift guards can't "
                                   "tell; held until it can be read")))
        else:
            hand, drift = None, []
            for f in season_files:
                p = file_provenance(prov, item_id, f)
                if not p:
                    continue
                if hand is None and on["handpicked"] and p[2] in HANDPICKED_SOURCES:
                    how = "imported by hand" if p[2] == "manual" else "picked by hand (Interactive Search)"
                    hand = ("handpicked", (f"its file was {how}; the upgrade search never replaces a hand-picked "
                                           f"file (sweep.{SWEEP_GUARD_KEYS['handpicked']})"))
                fs = drift_score(p, f, ctx.get("label_cost"), pname, ctx.get("rescored")) if on["drift"] else None
                if fs is not None:
                    cost = fs - f["customFormatScore"]
                    drift.append((dict(f, customFormatScore=fs, _label_cost=cost) if cost else f, p))
            out += [h for h in (hand, ("drift", drift_words(drift, app)) if drift else None) if h]
    if on["compact"] and not variant_of(pname):
        names = ctx.get("compact_names") or set()

        def collection(files):
            cc = compact_collection(files, names)
            # one movie file (or a season of one or two) is always "100% one group": hold it only when it may be
            # a choice (picked or imported by hand, or the history can't tell), not when an automatic grab got it
            if cc and len(files) <= COMPACT_SMALL and compact_auto_grabbed(files, names, ctx.get("prov"), item_id):
                return None
            return cc
        cc = collection(title_files) or (collection(season_files) if season_files is not title_files else None)
        if cc:
            out.append(("compact", (f"{cc[1]:.0%} of its files are one compact group ({cc[0]}) on '{pname}': that "
                                    f"looks intentional (sweep.{SWEEP_GUARD_KEYS['compact']})")))
    return out + [(g, why) for g in ctx.get("keeps") or () if (why := held_kind(g, season_files, ctx["lossless_re"]))]


def files_fp(files):
    """a short fingerprint of the files a search for a target could replace: each file's id and dateAdded. Another
    file (an upgrade, a new hand-pick, a re-import) gives another fingerprint, so an allow (sweep_allow) made for the
    files the owner saw ends by itself"""
    keys = sorted(f"{f.get('id')}@{f.get('dateAdded') or ''}" for f in files or () if isinstance(f, dict))
    return hashlib.sha256("|".join(keys).encode()).hexdigest()[:16]


def false_language_block(files, prof, item):
    """1.1.3 (MEDIA-7): the blocked files of a held row carry only "Not original language", yet the audio Radarr/Sonarr
    measured has the title's original language: -> {"orig", "audio", "stored" (the languages the arr has on the file),
    "file"} of the first, else None (another block format, or audio that isn't known: no claim). The guard stays"""
    orig = str(((item or {}).get("originalLanguage") or {}).get("name") or "").strip()
    if orig not in ISO639_2:
        return None
    pscore, out = _profile_scores(prof), None
    for f in files or []:
        if not _file_blocked(f, prof, pscore):
            continue
        langs = audio_info(f.get("mediaInfo"))["languages"]
        if {nm for nm, _s in _file_blocks(f, pscore)} != {"Not original language"} or not _lang_hit(langs, _lang_set([orig])):
            return None
        out = out or {"orig": orig, "audio": "/".join(langs)[:60],
                      "stored": [str(x.get("name"))[:40] for x in f.get("languages") or [] if isinstance(x, dict) and x.get("name")][:6],
                      "file": os.path.basename(str(f.get("relativePath") or f.get("path") or "").replace("\\", "/"))[:200]}
    return out


def hold_rows(rows, note, *args):
    """mark each row hold_reasons holds: r["guard"] and r["guard_why"] (the first; plan_skip reads them), r["holds"]
    (every one), and the files it would replace (files_fp, their names without a folder, their count: the allow's
    confirm names them); say the first in notes"""
    for r, target, season_files, title_files, prof, pname, ctx, app, item_id in args:
        hs = hold_reasons(r, target, season_files, title_files, prof, pname, ctx, app, item_id)
        if hs:
            r["guard"], r["guard_why"] = hs[0]
            r["holds"] = [list(h) for h in hs]
            r["files_fp"] = files_fp(season_files)
            r["files_n"] = len(season_files)
            r["files_names"] = [os.path.basename(str(f.get("relativePath") or f.get("path") or "").replace("\\", "/"))
                                [:200] for f in season_files[:SWEEP_ALLOW_NAMES] if isinstance(f, dict)]
            lang = false_language_block(season_files, prof, (ctx.get("orig") or {}).get(item_id)) \
                if any(g == "blocked" for g, _w in hs) else None
            if lang:
                r["lang"] = lang
            note((f"season {r['season']}: " if r.get("season") not in ("", None) else "") + f"held: {hs[0][1]}")
    return rows

def item_targets(model, n, cli, app, it, ctx, notes=None):
    """_item_targets, less the lanes sweep.lane_exclude_tags leaves this title out of"""
    rows, unsafe = _item_targets(model, n, cli, app, it, ctx, notes)
    if rows and ctx.get("tags"):
        keep = []
        for r in rows:
            why = tag_skip(it.get("tags"), ctx["tags"], r["lane"])
            if why:
                if notes is not None and why not in notes:
                    notes.append(why)
                continue
            keep.append(r)
        rows = keep
    return rows, unsafe


def file_id_list(files):
    """a target's file ids when the plan was made: files_changed compares them right before its search"""
    return sorted(f["id"] for f in files or () if isinstance(f, dict) and _cf_int(f.get("id")))


def keep_left_alone(prof, sw):
    """why no search looks at a title in this quality profile, a "· Keep" one, or "": sweep.skip_keep leaves them all alone, and
    1.3.0 (opt-1000) one that allows upgrades is never searched, also with skip_keep off. The copies this tool makes don't
    allow them; one made by hand can, and a search would then replace the file the title is there to keep"""
    name = (prof or {}).get("name") or ""
    if variant_of(name) != "Keep":
        return ""
    if sw.get("skip_keep"):
        return f"its profile '{name}' is a Keep variant, and sweep.skip_keep leaves Keep titles alone"
    return "" if prof.get("upgradeAllowed") is False else \
        f"its profile '{name}' is a Keep variant with Upgrades Allowed on, so no search looks at its titles"


def left_alone_now(model, cli, app, r, built=None):
    """1.2.8: (why this target isn't searched any more or "", its movie or series as it is now). Read right before its search:
    the owner may have unmonitored it, tagged it or given it a Keep profile or one that delete_profiles names since the run's list was made, and the app
    searches an unmonitored title when it is told to. The same rules as the list's own, each lane with its own: missing and
    cutoff go by the episode, the other lanes by the season too. A search by episode loses the ones that aren't monitored any
    more. Its profile is looked at each time (1.3.0, opt-168): one that allows no upgrades by now is searched for a missing file
    only. built: built_once's. Raises when something can't be read"""
    it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{int(r['id'])}")
    if not isinstance(it, dict) or it.get("id") != r["id"]:
        raise RuntimeError("the answer isn't that title")
    sw = model.c.get("sweep") or {}
    if it.get("monitored") is not True:
        return "it is no longer monitored", it
    if app == "sonarr":
        if r["lane"] not in ("missing", "cutoff") and not any(
                isinstance(s, dict) and s.get("seasonNumber") == r["season"] and s.get("monitored") is True for s in it.get("seasons") or []):
            return "its season is no longer monitored", it
        by = r.get("pack_first") or r                   # the episodes an EpisodeSearch would name, or the season was listed for
        if by.get("episodes"):
            on = {e.get("id") for e in get_list(cli, f"/episode?seriesId={int(r['id'])}") if isinstance(e, dict) and
                  e.get("monitored") is True}
            left = [i for i in by["episodes"] if i in on]
            if not left:
                return "its episodes are no longer monitored", it
            if by is not r or not season_search(r):     # a season search stays one: its cost was counted as one
                by["episodes"] = left
    why = tag_skip(it.get("tags"), sweep_tag_sets(cli, sw), r["lane"])
    if why:
        return why, it
    lib = model.inst(r["instance"])
    prof = next((p for p in get_list(cli, "/qualityprofile") if isinstance(p, dict) and p.get("id") == it.get("qualityProfileId")), None)
    if prof is None:
        raise RuntimeError("its quality profile isn't there")
    if keep_left_alone(prof, sw):
        return f"its profile is '{prof['name']}' now", it
    if leaving_profile(lib, prof.get("name")):
        return leaving_profile(lib, prof.get("name")), it
    if r["lane"] != "missing" and prof.get("upgradeAllowed") is False:
        return f"its profile '{prof.get('name')}' allows no upgrades now", it
    return keep_held_ids(model, r["instance"], cli, app, [it], built).get(it["id"], ""), it


def pack_first_now(model, cli, r, built=None):
    """pack_first_recheck, and first whether the season is to be left alone by now (left_alone_now)"""
    try:
        why = left_alone_now(model, cli, "sonarr", r, built)[0]
    except Abort:
        raise
    except Exception as e:                              # noqa: BLE001
        return f"it can't be read again ({redact(str(e))[:80]})"
    return why or pack_first_recheck(model, cli, r)


def files_changed(model, cli, app, r, built=None):
    """"" while a target is still one to search (left_alone_now) and its files are the ones its plan saw, else why it isn't
    searched now: read right before the send. A run's plan can be hours old, and the guards looked at the files it had then"""
    try:
        why, m = left_alone_now(model, cli, app, r, built)
        if why:
            return why
        if r.get("file_ids") is None:
            return ""
        if app == "radarr":
            fid = (m.get("movieFile") or {}).get("id") or m.get("movieFileId")
            have = [fid] if fid else []
        else:
            have = file_id_list(f for f in cli.get(f"/episodefile?seriesId={int(r['id'])}") or []
                                if isinstance(f, dict) and f.get("seasonNumber") == r["season"])
    except Abort:
        raise
    except Exception as e:                              # noqa: BLE001
        return f"it or its files can't be read again ({redact(str(e))[:80]})"
    return "" if have == r["file_ids"] else "its files changed since this run's list was made"


def season_file_ids(need, season):
    """a Sonarr upgrade row's file ids: "files", the files that make the season a target, and "season_files", every
    file of the season (sweep.skip_file_only's pack-first maps the audit's flagged files with them)"""
    return {"files": sorted(f["id"] for f in need if _cf_int(f.get("id"))),
            "season_files": sorted({f["id"] for f in season if _cf_int(f.get("id"))})}


def _item_targets(model, n, cli, app, it, ctx, notes=None):
    """x264 and cf_score lane rows for one movie or series -> (rows, unsafe seasons). notes: a list that gets, in
    words, each reason a part of this title is not a target (why-not). A row the guards hold (hold_reasons: at the
    until score, block-scored, hand-picked, scored lower than at its grab, a compact collection) carries "guard" and
    "guard_why": it is listed, never searched (plan_skip)"""
    model = library_model(model, n)          # the library's own rank moves (rank-moves.json schema 2)
    ctx = dict(ctx, orig={it.get("id"): it})      # hold_rows: the title's original language
    note = notes.append if notes is not None else (lambda *_: None)
    lanes, min_gain, sw, tier_names = ctx["lanes"], ctx["min_gain"], ctx["sw"], ctx["tier_names"]
    rows, unsafe = [], 0
    prof = ctx["pfull"].get(it.get("qualityProfileId")) or {}
    pname = ctx["profs"].get(it.get("qualityProfileId"), "")
    if leaving_profile(model.inst(n), pname):
        note(leaving_profile(model.inst(n), pname))
        return rows, unsafe
    if keep_left_alone(prof, sw):
        note(keep_left_alone(prof, sw))
        return rows, unsafe
    if "tags" in ctx:
        if ctx["tags"] is None:
            note("sweep.include_tags / exclude_tags are set and Radarr/Sonarr's tags couldn't be read")
            return rows, unsafe
        why = tag_skip(it.get("tags"), ctx["tags"])
        if why:
            note(why)
            return rows, unsafe
    if prof.get("upgradeAllowed") is False:
        note(f"its profile '{pname}' has upgrades turned off, so a search can't replace the file")
        return rows, unsafe                      # the profile never upgrades: a search can't change anything
    b = ctx["best"].get(it.get("qualityProfileId"))
    if app == "radarr":
        mf = dict(it.get("movieFile") or {})
        sf = (ctx.get("mfile") or {}).get(it["id"]) or {}
        if "customFormats" in sf:                   # the guards read the scored file's formats and its import time
            mf["customFormats"] = sf["customFormats"]
        for k in ("dateAdded", "id", "mediaInfo"):
            if k not in mf and k in sf:
                mf[k] = sf[k]
        if it["id"] in ctx["mscore"]:
            mf["customFormatScore"] = ctx["mscore"][it["id"]]
        if not it.get("monitored"):
            note("not monitored in Radarr")
            return rows, unsafe
        if not it.get("hasFile"):
            return rows, unsafe
        h = runtime_hours(mf.get("mediaInfo"), it.get("runtime")) or 2
        base = {"instance": n, "app": app, "id": it["id"], "title": it["title"], "year": it.get("year"),
                "season": "", "gbh": (mf.get("size") or 0) / 1e9 / h, "score": mf.get("customFormatScore"),
                "last_search": it.get("lastSearchTime"), "path": mf.get("path"),
                "file_ids": [mf["id"]] if mf.get("id") else None}
        sc = mf.get("customFormatScore")
        if file_codec(mf) == "x264":
            rows.append(dict(base, lane="x264", gain=(b or 0) - (sc or 0), reason=LANE_WHY["x264"]))
        elif lanes.get("cf_score") == 0:
            note("its file isn't x264, and the cf_score lane is off (sweep.lanes.cf_score is 0)")
        elif b is None:
            note(f"its file isn't x264, and its profile '{pname}' scores no x265 tier")
        elif not isinstance(sc, int):
            note("its file isn't x264, and Radarr gave no score for it")
        elif b - sc >= min_gain:
            rows.append(dict(base, lane="cf_score", gain=b - sc, reason=f"scores {sc}, its profile reaches {b}"))
        elif sc >= b:
            note(f"its file scores {sc:,}, at or above the best tier its profile reaches ({b:,}): nothing to upgrade "
                 "to")
        else:
            note(f"its file scores {sc:,}; the best tier its profile reaches is {b:,}. The gain of {b - sc:,} is under "
                 f"sweep.cf_score_min_gain ({min_gain})")
        hold_rows(rows, note, *[(r, [mf], [mf], [mf], prof, pname, ctx, app, it["id"]) for r in rows])
        return rows, unsafe
    seasons, other = collections.defaultdict(list), collections.defaultdict(list)
    bad_seasons, all_files, by_season = set(), [], collections.defaultdict(list)
    for f in cli.get(f"/episodefile?seriesId={it['id']}") or []:
        if not isinstance(f, dict):
            continue
        all_files.append(f)
        by_season[f.get("seasonNumber")].append(f)
        if file_codec(f) == "x264":
            seasons[f["seasonNumber"]].append(f)
        elif file_misscored(model, tier_names, f)[0]:
            bad_seasons.add(f["seasonNumber"])
        else:
            other[f["seasonNumber"]].append(f)
    smon = {x["seasonNumber"]: x.get("monitored") for x in it.get("seasons", [])}

    def ok_season(sn):
        return not ((sw.get("skip_specials") and sn == 0) or not (it.get("monitored") and smon.get(sn)))

    def season_note(sn):
        if sw.get("skip_specials") and sn == 0:
            note("season 0 (specials): sweep.skip_specials is on")
        elif not it.get("monitored"):
            note(f"season {sn}: the series isn't monitored in Sonarr")
        elif not smon.get(sn):
            note(f"season {sn}: not monitored in Sonarr")
    if bad_seasons and (seasons or other):
        # a season search here could pull an x264 pack over top-tier x265 episodes that still score as unknown (the
        # Silo/VisionQuest case); rename those first (rename-plan / rename-apply). Whole series: a multi-season pack
        # found by a search for S1 also replaces files in S3
        unsafe += sum(1 for sn in set(seasons) | set(other) if ok_season(sn))
        note(f"season(s) {', '.join(str(x) for x in sorted(bad_seasons))} hold top-tier x265 files that still score "
             f"as unknown, so the sweep skips the whole series until they're renamed (rename-plan, rename-apply)")
        return rows, unsafe
    for sn, fs in sorted(seasons.items()):
        if not ok_season(sn):
            season_note(sn)
            continue
        hrs = sum(runtime_hours(f.get("mediaInfo"), it.get("runtime")) for f in fs) or 1
        sc = [f.get("customFormatScore") for f in fs if isinstance(f.get("customFormatScore"), int)]
        rows.append({"instance": n, "app": app, "id": it["id"], "title": it["title"], "season": sn,
                     "gbh": sum(f.get("size") or 0 for f in fs) / 1e9 / hrs, "lane": "x264",
                     "gain": (b or 0) - (min(sc) if sc else 0), "score": min(sc) if sc else None,
                     "last_search": None, "path": fs[0].get("path"), "reason": LANE_WHY["x264"],
                     **season_file_ids(fs, fs + other.get(sn, []))})
        rows[-1].update(anime=it.get("seriesType") == "anime", file_ids=file_id_list(by_season.get(sn)))
    rest = sorted(sn for sn in other if sn not in seasons)

    def held(rs):
        # a season search replaces every file of the season: each of them is looked at, and the whole title for the
        # compact-collection guard. The until score: the files that make the season a target
        by_id = {f.get("id"): f for f in all_files}
        return hold_rows(rs, note, *[(r, [by_id[i] for i in r.get("files") or [] if i in by_id],
                                      by_season.get(r["season"]) or [], all_files, prof, pname, ctx, app, it["id"])
                                     for r in rs])
    if rest and lanes.get("cf_score") == 0:
        note("seasons without x264 episodes: the cf_score lane is off (sweep.lanes.cf_score is 0)")
        return held(rows), unsafe
    if rest and b is None:
        note(f"seasons without x264 episodes: its profile '{pname}' scores no x265 tier")
        return held(rows), unsafe
    for sn in rest:
        fs = other[sn]
        if not ok_season(sn):
            season_note(sn)
            continue
        sc = [f.get("customFormatScore") for f in fs if isinstance(f.get("customFormatScore"), int)]
        groups = {(f.get("releaseGroup") or "?").lower() for f in fs}
        low = min(sc) if sc else None
        why = ""
        if low is not None and b - low >= min_gain:
            why = f"lowest episode scores {low}, its profile reaches {b}"
        elif len(groups) >= 3 and len(fs) >= 3:
            why = f"fragmented: {len(groups)} groups in one season"       # fragmented season
        if why:
            hrs = sum(runtime_hours(f.get("mediaInfo"), it.get("runtime")) for f in fs) or 1
            # a fragmented season already above its best tier gains nothing by score: never a negative gain
            rows.append({"instance": n, "app": app, "id": it["id"], "title": it["title"], "season": sn,
                         "gbh": sum(f.get("size") or 0 for f in fs) / 1e9 / hrs, "lane": "cf_score",
                         "gain": max(0, b - (low or 0)), "score": low, "last_search": None,
                         "path": fs[0].get("path"), "reason": why, **season_file_ids(fs, fs)})
            rows[-1].update(anime=it.get("seriesType") == "anime", file_ids=file_id_list(by_season.get(sn)))
        elif low is None:
            note(f"season {sn}: no x264 episodes, and Sonarr gave no scores for its files")
        elif low >= b:
            note(f"season {sn}: no x264 episodes; its lowest episode scores {low:,}, at or above the best tier its "
                 f"profile reaches ({b:,})")
        else:
            note(f"season {sn}: no x264 episodes; its lowest episode scores {low:,}, the best tier its profile "
                 f"reaches is {b:,}. The gain of {b - low:,} is under sweep.cf_score_min_gain ({min_gain})")
    return held(rows), unsafe


def sweep_protected(model, sw=None):
    """sweep.protected_libraries: protect-mode (or unlisted) libraries whose missing and cutoff lanes (and own_score,
    where the owner set a number) the sweep searches with the arr's own search commands. Never a managed library (the
    config check refuses one)."""
    sw = sw if sw is not None else (model.c.get("sweep") or {})
    names = sw.get("protected_libraries") if isinstance(sw, dict) else None
    return {n for n in (names or []) if isinstance(n, str) and model.protected(n)}


def own_score_numbers(sw):
    """{library: number} from sweep.own_score_under ({} when not set)"""
    v = sw.get("own_score_under") if isinstance(sw, dict) else None
    return {k: x for k, x in v.items() if isinstance(k, str) and not k.startswith("_") and _cf_int(x)} \
        if isinstance(v, dict) else {}


def own_score_ok(model, n, sw=None):
    """whether this kind may look at library n: an add-on library (Language guards only, 4K, anime), or a Read only one
    the owner listed in sweep.protected_libraries. Never a Managed one"""
    if model.protected(n):
        return n in sweep_protected(model, sw)
    return (model.inst(n) or {}).get("mode") == "addon"


def own_score_note(m, r, t):
    """a search of target r went out: its files and their scores (own_score_judge), and those whose past isn't known,
    which are never searched for again (rule 3)"""
    own = m["own"] = dict(m["own"]) if isinstance(m.get("own"), dict) else {}
    own.update(files=r["own_files"], next=0, once=sorted({*(own.get("once") or []), *r["own_once"]})[-5000:])


def own_score_rounds(meta):
    """what sweep-meta.json holds of own_score's rounds, as text: to see that the plan judged one"""
    return json.dumps({k: v["own"] for k, v in meta.items() if isinstance(v, dict) and v.get("own")}, sort_keys=True)


def own_score_gained(cli, app, h):
    """whether the files a search's title (season) has now score above the lowest it had (h["was"]): the score at import
    is the release's, and the file's may be lower. False when it can't be read"""
    try:
        fs = cli.get(f"/moviefile?movieId={h['id']}" if app == "radarr" else f"/episodefile?seriesId={h['id']}")
        got = [f["customFormatScore"] for f in fs if app == "radarr" or f.get("seasonNumber") == h.get("season")]
        return bool(got) and _cf_int(h.get("was")) and min(got) > h["was"]
    except Exception:                                   # noqa: BLE001
        return False


def say_leaving(n, titles, lane=""):
    """1.2.8: how many titles no search looks at, because their library's delete_profiles names their profile"""
    if titles:
        print(f"  {n}: {lane + ': ' if lane else ''}{plural_n(len(titles), 'title')} not searched: the library's delete_profiles "
              "names their profile")


def sweep_targets(model, clients, sw, prov=None):
    """x264 and cf_score lane targets from the library itself (no indexer call). Each row: instance, app, id, title,
    season, gbh, lane, gain, score, last_search, path, reason (and guard, guard_why when a guard holds it). prov:
    read_provenance's result (read here when not given)"""
    rows = []
    if prov is None:
        prov = read_provenance(model, clients, sw)
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or model.inst(n)["mode"] != "tiered":
            continue
        items = title_list(cli, app)
        ctx = sweep_context(model, n, cli, app, sw, items, prov=prov)
        unsafe = 0
        say_leaving(n, [it for it in items if it.get("monitored") and leaving_profile(ctx["lib"], ctx["profs"].get(it.get("qualityProfileId")))])
        for it in items:
            r, u = item_targets(model, n, cli, app, it, ctx)
            rows += r
            unsafe += u
        if unsafe:
            print(f"  {n}: {unsafe} season(s) skipped: their series holds top-tier x265 files that still score as "
                  f"unknown (rename those titles first)")
    return rows


WANTED_SWEEP_PAGE_SIZE = 1000
WANTED_SWEEP_PAGES = 50          # 50,000 records: past that the rest is said, never dropped silently


def read_wanted_all(cli, lane, inc, page_size=None, max_pages=None):
    """every monitored record of /wanted/<lane>, page by page, in the arr's default order.
    -> (records, totalRecords or None, cut: True when max_pages stopped it short). A record seen on two pages (the
    list moved while it was read) is kept once."""
    page_size, max_pages = page_size or WANTED_SWEEP_PAGE_SIZE, max_pages or WANTED_SWEEP_PAGES
    out, seen, total = [], set(), None
    for page in range(1, max_pages + 1):
        d = cli.get(f"/wanted/{lane}?page={page}&pageSize={page_size}&monitored=true{inc}") or {}
        recs = (d.get("records") if isinstance(d, dict) else d) or []
        if isinstance(d, dict) and _plain_int(d.get("totalRecords")):
            total = d["totalRecords"]
        for r in recs:
            if not isinstance(r, dict):
                continue
            k = r.get("id")
            if k is not None and k in seen:
                continue
            seen.add(k)
            out.append(r)
        if len(recs) < page_size or (total is not None and page * page_size >= total):
            return out, total, False
    return out, total, total is None or len(out) < total


def wanted_targets(model, clients, sw, lane, prov=None):
    """missing or cutoff lane targets from /wanted/<lane> (monitored only; released only for missing). The cutoff
    lane's rows go through the guards too (cutoff_guards; not the until score, which is about format scores). prov:
    read_provenance's result (read here for the cutoff lane when not given)"""
    lanes = sweep_lanes(sw)
    if lanes.get(lane) == 0:
        return []
    if lane == "cutoff" and prov is None:
        prov = read_provenance(model, clients, sw)
    rows = []
    grace = float(sw.get("release_grace_days") or 0)
    now_ts = time.time()
    for n, (cli, app, ver) in clients.items():
        # add-on libraries (4K, anime) get the missing and cutoff lanes too: those search with the library's own
        # profile and need no tier formats. verify covers add-on libraries' formats like tiered ones.
        # sweep.protected_libraries: a protect-mode library the owner listed gets these two lanes as well
        prot = n in sweep_protected(model, sw)
        if not prot and (model.protected(n) or model.inst(n)["mode"] not in ("tiered", "addon")):
            continue
        try:
            tsets = sweep_tag_sets(cli, sw)
        except Exception as e:
            print(f"  {n}: {lane} list skipped: sweep.include_tags / exclude_tags are set and Radarr/Sonarr's tags were "
                  f"not read ({str(e)[:80]})")
            continue
        inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true"
        try:
            recs, total, cut = read_wanted_all(cli, lane, inc)
        except Exception as e:
            print(f"  {n}: {lane} list not read ({str(e)[:80]})")
            continue
        if cut:
            print(f"  {n}: {lane} list has {total} records; only the first {len(recs)} were read "
                  f"({WANTED_SWEEP_PAGES} pages of {WANTED_SWEEP_PAGE_SIZE})")
        plist = _safe_get(cli, "/qualityprofile", None)
        if not isinstance(plist, list):
            print(f"  {n}: {lane} list skipped (quality profiles not read)")
            continue
        noup = {p["id"] for p in plist if p.get("upgradeAllowed") is False}
        young, tagged, leaving = 0, 0, set()
        going = {p["id"] for p in plist if leaving_profile(model.inst(n), p.get("name"))}
        first = len(rows)                               # this library's rows start here (the cutoff guards)
        season_files = {}                               # Sonarr: (series, season) -> its files
        # Keep titles are left alone in every lane, as item_targets does for x264/cf_score
        keep = {p["id"] for p in plist if keep_left_alone(p, sw)}
        if app == "radarr":
            for m in recs:
                if lane == "missing" and m.get("isAvailable") is False:
                    continue                             # not released yet
                if lane == "cutoff" and m.get("qualityProfileId") in noup:
                    continue
                if m.get("qualityProfileId") in going:
                    leaving.add(m["id"])
                    continue
                if m.get("qualityProfileId") in keep:
                    continue
                if tag_skip(m.get("tags"), tsets, lane):
                    tagged += 1
                    continue
                if lane == "missing" and grace:
                    rt = release_ts(m, app)
                    if rt and now_ts - rt < grace * 86400:
                        young += 1
                        continue
                rows.append({"instance": n, "app": app, "id": m["id"], "title": m.get("title") or "?",
                             "tmdb": m.get("tmdbId"), "released": release_ts(m, app) if lane == "missing" else None,
                             "year": m.get("year"), "season": "", "gbh": 0, "lane": lane, "gain": 0, "score": (m.get("movieFile") or {}).get("customFormatScore"),
                             "last_search": m.get("lastSearchTime"), "path": (m.get("movieFile") or {}).get("path"),
                             "file_ids": [m["movieFile"]["id"]] if (m.get("movieFile") or {}).get("id") else
                             [] if lane == "missing" else None,
                             "reason": LANE_WHY[lane]})
        else:
            by = collections.defaultdict(list)
            for e in recs:
                if sw.get("skip_specials") and e.get("seasonNumber") == 0:
                    continue
                if lane == "cutoff" and (e.get("series") or {}).get("qualityProfileId") in noup:
                    continue
                if (e.get("series") or {}).get("qualityProfileId") in going:
                    leaving.add(e.get("seriesId"))
                    continue
                if (e.get("series") or {}).get("qualityProfileId") in keep:
                    continue
                if tag_skip((e.get("series") or {}).get("tags"), tsets, lane):
                    tagged += 1
                    continue
                if lane == "missing" and grace:
                    rt = release_ts(e, app)
                    if rt and now_ts - rt < grace * 86400:
                        young += 1
                        continue
                by[(e.get("seriesId"), e.get("seasonNumber"))].append(e)
            # a season search can pull a pack over top-tier x265 episodes that still score as unknown (the Silo
            # case item_targets guards): such a series is skipped here too, and so is one whose files can't be read
            # (a protected library has none of this tool's formats: nothing of ours can score as unknown there)
            b_ = Builder(model, n) if by and not prot else None
            tier_names = rank_formats(b_, b_.build()) if b_ else set()
            unsafe = {}
            for sid in {k[0] for k in by}:
                fl = _safe_get(cli, f"/episodefile?seriesId={sid}", None)
                unsafe[sid] = not isinstance(fl, list) or (not prot and
                                                           any(file_misscored(model, tier_names, f)[0] for f in fl))
                for f in fl if isinstance(fl, list) else []:
                    if isinstance(f, dict):
                        season_files.setdefault((sid, f.get("seasonNumber")), []).append(f)
            if any(unsafe.values()):
                print(f"  {n}: {lane}: {sum(unsafe.values())} series skipped: top-tier x265 files that still score "
                      "as unknown, or files not read (rename those titles first)")
            for (sid, sn), es in by.items():
                if unsafe.get(sid):
                    continue
                last = min((e.get("lastSearchTime") or "") for e in es) or None
                rel = [t for t in (release_ts(e, app) for e in es) if t] if lane == "missing" else []
                whole = lane == "cutoff" and sw.get("cutoff_season_search") is True
                rows.append({"instance": n, "app": app, "id": sid, "title": (es[0].get("series") or {}).get("title") or "?",
                             "released": max(rel) if rel else None, "season_search": whole,
                             "tvdb": (es[0].get("series") or {}).get("tvdbId"),
                             "tmdb": (es[0].get("series") or {}).get("tmdbId"),
                             "season": sn, "gbh": 0, "lane": lane, "gain": 0, "score": None, "last_search": last,
                             "episodes": sorted(e["id"] for e in es), "path": None,
                             "anime": (es[0].get("series") or {}).get("seriesType") == "anime",
                             "file_ids": file_id_list(season_files.get((sid, sn))),
                             "under": [e.get("episodeFileId") for e in es] if lane == "cutoff" else None,
                             "missing": [{"id": e["id"], "last": e.get("lastSearchTime") or "", "rel": release_ts(e, app)}
                                         for e in es] if lane == "missing" else None,
                             "reason": f"{LANE_WHY[lane]} ({len(es)} episode(s)"
                                       + ("; one season search" if whole and len(es) <= 2 else "") + ")"})
        if lane == "cutoff" and len(rows) > first:
            if app == "radarr":
                movies = {m["id"]: m for m in recs if isinstance(m, dict) and "id" in m}
            else:                                   # the series each record names (includeSeries)
                movies = {e.get("seriesId"): {k: (e.get("series") or {}).get(k) for k in ("qualityProfileId",
                                                                                                "originalLanguage")}
                          for e in recs if isinstance(e, dict)}
            cutoff_guards(model, n, cli, app, sw, rows[first:], plist, prot, (prov or {}).get(n), season_files, movies)
        elif lane == "missing" and app == "sonarr":
            # a season search isn't "missing only": Sonarr also takes a pack that scores above the season's files. A
            # season with files a guard holds is searched by episode (search_by_episode)
            some = [r for r in rows[first:] if r["file_ids"]]
            seen_ = [dict(r) for r in some]
            series = {e.get("seriesId"): e.get("series") or {} for e in recs if isinstance(e, dict)}
            if seen_ and prov is None:
                prov = read_provenance(model, clients, sw)
            cutoff_guards(model, n, cli, app, sw, seen_, plist, prot, (prov or {}).get(n), season_files, series)
            for r, held in zip(some, seen_):
                if held.get("guard"):
                    search_by_episode(r)
        say_leaving(n, leaving, lane)
        if tagged:
            print(f"  {n}: {lane}: {tagged} record(s) left out by sweep.include_tags / exclude_tags")
        if young:
            print(f"  {n}: {lane}: {young} record(s) released in the last {grace:g} day(s) left to RSS "
                  "(sweep.release_grace_days)")
    return rows


def cutoff_guards(model, n, cli, app, sw, rows, plist, prot, index, season_files, movies):
    """the guards on one library's cutoff-lane rows, in place (hold_rows). movies: {item id: its wanted record (Radarr),
    or {"qualityProfileId"} (Sonarr)}. Radarr: the movies' scored files, read 200 a call; Sonarr: the season's files
    wanted_targets read already. A file that can't be read leaves its row as it
    was (the hand-picked and drift guards still see a series' files; a movie whose file wasn't read is not held, but for
    the owner's holds of HDR and lossless sound)"""
    holds = sweep_holds_on(model, sw, n)
    keeps = holds["keeps"]
    if not any(sweep_guards_on(sw).values()) and not keeps:
        return rows
    pfull = {p["id"]: p for p in plist if isinstance(p, dict) and "id" in p}
    names, R = set(), None
    if not prot and model.inst(n).get("mode") == "tiered":
        R = Builder(model, n).build()
        names = {R["tier_cf"][t] for t in COMPACT_TIERS if R["tier_cf"].get(t)}
    ctx = {"sw": sw, "prov": index, "compact_names": names, "label_cost": label_cost_reader(model, n, app, R),
           "rescored": rescored_reader(model, n, plist), "orig": movies, **holds}
    if app == "radarr":
        try:
            mfile = movie_files(cli, [r["id"] for r in rows])
        except Exception:                            # noqa: BLE001  not read: the rows stay as they were
            mfile = {}
        for r in rows:
            m = movies.get(r["id"]) or {}
            f = dict(m.get("movieFile") or {}, **(mfile.get(r["id"]) or {}))
            if not f and not keeps:
                continue
            prof = pfull.get(m.get("qualityProfileId")) or {}
            hold_rows([r], lambda *_: None, (r, [], [f] if f else [], [f] if f else [], prof, prof.get("name") or "",
                                             ctx, app, r["id"]))
    else:
        series_files = collections.defaultdict(list)
        for (sid, _sn), fs in season_files.items():
            series_files[sid] += fs
        for r in rows:
            fs = season_files.get((r["id"], r["season"])) or []
            if not fs and not keeps:
                continue
            prof = pfull.get((movies.get(r["id"]) or {}).get("qualityProfileId")) or {}
            hold_rows([r], lambda *_: None, (r, [], fs, series_files[r["id"]], prof, prof.get("name") or "", ctx, app,
                                             r["id"]))
    return rows


def label_holds_reader(model, n, cli, app, profs, label):
    """1.1.3 (PROB-1): for the dry runs of relabel-real and relabel-replace, which guards would still hold a file once it
    has the low score: a function (file, its title's record) -> [[guard, words], ...] ([] when none does), or None when
    this library's grab history was never read (then nobody knows yet, and no history is read for it here). Reads only.
    The guards look at the file as it is now, so the drop the label will make is not in it (another file of the season
    that has the low score already is judged without its drop, as the search does); the owner's Allow an upgrade… for
    the same files counts"""
    sw = model.c.get("sweep") or {}
    if not isinstance(load_provenance(model).get(n), dict) and \
            any(sweep_guards_on(sw)[g] for g in ("handpicked", "drift")):
        return lambda f, it: None
    index = read_provenance(model, {n: (cli, app, None)}, sw).get(n)
    R = Builder(model, n).build()
    ctx = {"sw": sw, "prov": index, "compact_names": {R["tier_cf"][t] for t in COMPACT_TIERS if R["tier_cf"].get(t)},
           "rescored": rescored_reader(model, n, list(profs.values())), **sweep_holds_on(model, sw, n)}
    cost = label_cost_reader(model, n, app, R)
    meta = read_json_quiet(state_path(model, "sweep-meta.json"))
    series = {}

    def holds(f, it):
        iid, sn = it.get("id"), f.get("seasonNumber") if app == "sonarr" else ""
        title_files = [f]
        if app == "sonarr":
            if iid not in series:
                got = cli.get(f"/episodefile?seriesId={iid}")
                series[iid] = [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []
            title_files = [x for x in series[iid] if x.get("id") != f.get("id")] + [f]
        elif not f.get("customFormats"):
            f = dict(f, **(movie_files(cli, [iid]).get(iid) or {}))
            title_files = [f]
        mine = dict(f, releaseGroup=label)            # no longer a file of its compact group
        ctx["label_cost"] = lambda g, release, pname: 0 if g.get("id") == f.get("id") else cost(g, release, pname)
        title_files = [mine if x is f or x.get("id") == f.get("id") else x for x in title_files]
        season_files = [x for x in title_files if app == "radarr" or x.get("seasonNumber") == sn]
        prof = profs.get(it.get("qualityProfileId")) or {}
        r = {"instance": n, "id": iid, "season": sn}
        hold_rows([r], lambda *_: None, (r, [], season_files, title_files, prof, prof.get("name") or "", ctx, app, iid))
        if not r.get("guard"):
            return []
        m = (meta or {}).get(target_key(r)) if isinstance(meta, dict) else None
        a = sweep_allow_of(copy.deepcopy(m)) if isinstance(m, dict) else None
        lifted = a["guards"] if a and a["fp"] == r.get("files_fp") else ()
        return [list(h) for h in r["holds"] if h[0] not in lifted]
    return holds


# ---------------------------------------------------------------- the fix lanes (language, hdr, badfile)
# Search only, like every lane: search_target's MoviesSearch / EpisodeSearch / SeasonSearch. Never a delete, a
# blocklist or a queue change (a file a search can't replace is listed for the owner's own Replace file…). Managed
# and add-on libraries only: a protected library never gets them (Client._sweep_search_write allows only the
# missing, cutoff and own_score lanes' searches there, and fix_lane_targets leaves it out before that).
LANGUAGE_GUARD_FORMATS = frozenset(ADDON_LANGUAGE + ADDON_LANGUAGE_BLOCKS)
HDR_LANE_GOOD = ("DV Boost", "HDR", "HDR10+ Boost")            # the 4K pack's HDR formats a clean release can have
HDR_LANE_FORMATS = frozenset(HDR_LANE_GOOD + ("DV (w/o HDR fallback)", "HLG", "SDR (no WEBDL)", "Generated Dynamic HDR"))
LANG_PROBLEM_RX = re.compile(r"^(audio is |first audio track is |default audio track is )")   # language_problem()
LANG_MISSING_RX = re.compile(r"^audio is (?!tagged )")          # no track in the original or a wanted language
FIX_REST_DAYS = 90               # a bad file the search didn't fix rests this long
BADFILE_EMPTY_MAX = 2            # ... after this many empty searches, or at once when the same release comes back
FIX_CANT = {
    "language": "a search can't replace it: its name doesn't say the language, so a right-language copy scores the "
                "same. Use Replace file…",
    "language_marked": "it has the low score set by Let the upgrade search replace…, so any better copy scores higher: "
                       "the upgrade search replaces it in its ordinary turn, unless one of its guards holds it",
    "language_guard_off": "a search can't replace it: its profile scores the language guards 0, so a right-language "
                          "copy scores the same. Use Replace file…",
    "badfile": "a search can't replace it: Radarr/Sonarr counts this file as good as its profile wants (cutoff met, top "
               "score), so it won't grab another copy. Use Replace file…",
    "hdr_profile": "its profile doesn't reach 2160p, so a search won't bring a 4K HDR copy",
    "hdr_score": "its profile scores no HDR release higher than this file, so a search can't replace it",
    "upgrades_off": "its profile has upgrades turned off, so a search can't replace the file. Use Replace file…",
    "cf_cutoff": "the file has reached its profile's upgrade-until score, so a search can't replace it. Use Replace "
                 "file…",
}
FIX_REST_WORDS = "the search didn't fix it ({why}): use Replace file…"
LOOP_REST_DAYS = 90              # a title that looped (LOOP_REST_AFTER downgrades or swaps) rests this long
LOOP_REST_AFTER = 2


def profile_max_res(prof):
    """the highest resolution a quality profile allows (2160 for a 4K profile), 0 when it can't be told"""
    best = 0
    for it in (prof or {}).get("items") or []:
        if not isinstance(it, dict) or not it.get("allowed"):
            continue
        qs = [x.get("quality") or {} for x in it.get("items") or [] if isinstance(x, dict)] or [it.get("quality") or {}]
        best = max([best] + [q.get("resolution") or 0 for q in qs if isinstance(q.get("resolution") or 0, int)])
    return best


def release_mark(f):
    """what tells one release from another for the bad-file lane's memory: the stored release name (sceneName), the
    group and the size. No path, no title words beyond the release name the arr stored."""
    return {"file": f.get("id"), "scene": str(f.get("sceneName") or "").strip()[:200],
            "group": str(f.get("releaseGroup") or "").strip().lower()[:60], "size": f.get("size") or 0}


def same_release(f, mark):
    """is file f the release `mark` remembers? The same stored release name, or the same group and byte size"""
    if not isinstance(mark, dict):
        return False
    scene = str(f.get("sceneName") or "").strip()
    if scene and mark.get("scene") and scene.lower() == str(mark["scene"]).lower():
        return True
    size = f.get("size") or 0
    return bool(size) and size == mark.get("size") and \
        str(f.get("releaseGroup") or "").strip().lower() == str(mark.get("group") or "")


def _fix_findings(rep, n):
    """one library's rows of import-check.json or hdr-audit.json that name a title and a file"""
    v = ((rep or {}).get("instances") or {}).get(n) if isinstance(rep, dict) and \
        isinstance(rep.get("instances"), dict) else None
    rows = (v or {}).get("rows") if isinstance(v, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and _plain_int(r.get("item_id"))
            and _plain_int(r.get("file_id"))]


def fix_lane_targets(model, clients, sw, meta=None, lanes_on=FIX_LANES, now_ts=None, only=None, notes=None):
    """the fix lanes' targets -> (rows, listed). Read-only: reads the latest import-check.json and hdr-audit.json and
    each Managed / add-on library's titles, profiles and files (no indexer call, no write).
    - language: files whose custom formats include a language guard the profile scores below 0 (their name marks a
      wrong language), plus the import check's "no audio in a wanted language" files. Only the first are searched: a
      right-language release scores higher. A finding whose file the guards don't lower is listed (FIX_CANT), never
      searched: a right-language copy would score the same and the arr would grab nothing.
    - hdr: hdr-audit's 4K findings (DV without HDR10 fallback, SDR at 2160p, generated HDR) on a profile that reaches
      2160p and scores a clean HDR release above this file.
    - badfile: import-check's broken files (cut short, no audio, smaller video than its label, far too small), only
      where the arr would take another copy (quality cutoff unmet, or a higher score reachable). The release searched
      over is remembered (meta "bad"): when the same release comes back, or after BADFILE_EMPTY_MAX empty searches,
      the title rests FIX_REST_DAYS and is listed for Replace file… (meta is changed in memory; only the sweep saves).
    rows: plan rows like sweep_targets'; listed: {lane, instance, app, id, season, title, year, file, reason}.
    only: (library, item id) for why-not. notes: a list that gets why a part is left out."""
    now_ts = now_ts or time.time()
    want = [L for L in FIX_LANES if L in (lanes_on or ())]
    rows, listed = [], []
    if not want:
        return rows, listed
    meta = meta if isinstance(meta, dict) else {}
    ic = read_json_quiet(state_path(model, "import-check.json")) if {"language", "badfile"} & set(want) else None
    ha = read_json_quiet(state_path(model, "hdr-audit.json")) if "hdr" in want else None
    prot = sweep_protected(model, sw)
    for n, (cli, app, ver) in clients.items():
        if only and n != only[0]:
            continue
        cfg = model.inst(n)
        # never a protected library (read only, or listed in sweep.protected_libraries): its searches are the
        # missing and cutoff lanes', and own_score's where the owner set a number
        if model.protected(n) or n in prot or not cfg or cfg.get("mode") not in ("tiered", "addon") or \
                app not in ("radarr", "sonarr"):
            continue
        try:
            r, l_ = _fix_library(model, n, cli, app, sw, meta, want, ic, ha, now_ts, only, notes)
        except Abort:
            raise
        except Exception as e:                 # noqa: BLE001  one library's read error leaves only it out
            print(f"  {n}: fix lanes skipped ({redact(str(e))[:80]})")
            continue
        rows += r
        listed += l_
    return rows, listed


def _fix_library(model, n, cli, app, sw, meta, want, ic, ha, now_ts, only, notes):
    note = notes.append if notes is not None else (lambda *_: None)
    rows, listed = [], []
    lang_f, bad_f, hdr_f = {}, {}, {}           # file id -> (item id, [problems])
    for r in _fix_findings(ic, n):
        ps = [str(p) for p in r.get("problems") or [] if isinstance(p, str)]
        lp = [p for p in ps if LANG_MISSING_RX.match(p)]
        bp = [p for p in ps if not LANG_PROBLEM_RX.match(p)]
        if lp and "language" in want:
            lang_f[r["file_id"]] = (r["item_id"], lp)
        if bp and "badfile" in want:
            bad_f[r["file_id"]] = (r["item_id"], bp)
    for r in _fix_findings(ha, n) if "hdr" in want else []:
        # "labelled" is how reports from 1.0.8 and before say it
        ps = [str(p) for p in r.get("problems") or []
              if isinstance(p, str) and not str(p).startswith(("labeled ", "labelled "))]
        if ps:
            hdr_f[r["file_id"]] = (r["item_id"], ps)
    # the bad-file lane's memories in this library: their titles are read too, so a release that came back is seen
    mem = {}
    if "badfile" in want:
        for k, v in meta.items():
            if isinstance(v, dict) and v.get("lane") == "badfile" and isinstance(v.get("bad"), list) and \
                    k.startswith(n + ":"):
                parts = k.split(":")
                if len(parts) == 3 and parts[1].isdigit():
                    mem[k] = int(parts[1])
    ids = {x[0] for d in (lang_f, bad_f, hdr_f) for x in d.values()} | set(mem.values())
    scan_all = "language" in want             # a language guard is looked for in every file, report or not
    if only:
        ids &= {only[1]}
    if not ids and not scan_all:
        return rows, listed
    base = "/movie" if app == "radarr" else "/series"
    # 1.1.10: "Why no upgrade?" asks for its one title, not for the whole library
    got = [cli.get(f"{base}/{only[1]}")] if only else cli.get(base)
    items = {it["id"]: it for it in got or [] if isinstance(it, dict) and _plain_int(it.get("id")) and
             (not only or it["id"] == only[1])}
    plist = cli.get("/qualityprofile")
    if not isinstance(plist, list):
        raise RuntimeError("quality profiles not read")
    pfull = {p["id"]: p for p in plist if isinstance(p, dict) and "id" in p}
    try:
        tsets = sweep_tag_sets(cli, sw)
    except Exception:                          # noqa: BLE001  set but not read: every title stays out
        print(f"  {n}: fix lanes skipped: sweep.include_tags / exclude_tags are set and Radarr/Sonarr's tags were not read")
        return rows, listed
    b_ = Builder(model, n)
    R_ = b_.build()
    tier_names = rank_formats(b_, R_)
    best = {pid: _tier_best(p, best_tier_names(R_)) for pid, p in pfull.items()}
    if scan_all:
        read = sorted({i for i, it in items.items() if it.get("monitored") and
                       (app == "sonarr" or it.get("hasFile"))} | (ids & set(items)))
    else:
        read = sorted(ids & set(items))
    files_of = collections.defaultdict(list)
    if app == "radarr":
        for f in scored_movie_files(cli, read).values():
            files_of[f.get("movieId")].append(f)
    else:
        for sid in read:
            fl = cli.get(f"/episodefile?seriesId={sid}")
            if not isinstance(fl, list):
                note("its files weren't read")
                continue
            files_of[sid] = [f for f in fl if isinstance(f, dict)]
    say_leaving(n, [i for i in read if i in items and leaving_profile(
        model.inst(n), (pfull.get(items[i].get("qualityProfileId")) or {}).get("name"))], "fix lanes")
    for iid in read:
        it = items.get(iid)
        if not it:
            continue
        r_, l_ = _fix_item(model, n, cli, app, it, files_of.get(iid) or [], pfull, best, tier_names, sw, tsets,
                           meta, mem, want, lang_f, bad_f, hdr_f, now_ts, note)
        rows += r_
        listed += l_
    return rows, listed


def _fix_item(model, n, cli, app, it, files, pfull, best, tier_names, sw, tsets, meta, mem, want, lang_f, bad_f, hdr_f,
              now_ts, note):
    """one title's fix-lane rows and listed files"""
    model = library_model(model, n)          # the library's own rank moves (rank-moves.json schema 2)
    rows, listed = [], []
    prof = pfull.get(it.get("qualityProfileId")) or {}
    pname = prof.get("name") or ""
    pscore = {fi.get("name"): fi.get("score") or 0 for fi in prof.get("formatItems") or [] if isinstance(fi, dict)}
    b = best.get(it.get("qualityProfileId"))
    cf_cut = prof.get("cutoffFormatScore")
    mu = prof.get("minUpgradeFormatScore")
    min_up = max(1, mu if isinstance(mu, int) and not isinstance(mu, bool) else 1)   # the arr's own upgrade step
    title = it.get("title") or "?"
    base_l = {"instance": n, "app": app, "id": it["id"], "title": title, "year": it.get("year")}
    if not it.get("monitored"):
        note(f"not monitored in {app.capitalize()}")
        return rows, listed
    if leaving_profile(model.inst(n), pname):
        note(leaving_profile(model.inst(n), pname))
        return rows, listed
    if keep_left_alone(prof, sw):
        note(keep_left_alone(prof, sw))
        return rows, listed
    why = tag_skip(it.get("tags"), tsets)
    if why:
        note(why)
        return rows, listed
    smon = {x.get("seasonNumber"): x.get("monitored") for x in it.get("seasons") or [] if isinstance(x, dict)}
    if app == "sonarr" and any(file_misscored(model, tier_names, f)[0] for f in files):
        # a season search could pull a pack over top-tier x265 episodes that still score as unknown (the Silo case)
        note("it holds top-tier x265 files that still score as unknown, so the fix lanes skip it until they're "
             "renamed (rename-plan, rename-apply)")
        return rows, listed
    noup = prof.get("upgradeAllowed") is False
    wanted = (model.c.get("import_check") or {}).get("languages") or ["English"]
    # lane -> season ("" for a movie) -> [(file, reason, gain)]
    cand = {L: collections.defaultdict(list) for L in FIX_LANES}

    def cant(lane, f, why_):
        listed.append(dict(base_l, lane=lane, season=f.get("seasonNumber") if app == "sonarr" else "",
                           file=os.path.basename(f.get("relativePath") or f.get("path") or "")[:200],
                           file_id=f.get("id"), reason=why_))

    for f in files:
        fid = f.get("id")
        sn = f.get("seasonNumber") if app == "sonarr" else ""
        if app == "sonarr":
            if sw.get("skip_specials") and sn == 0:
                continue
            if not smon.get(sn):
                note(f"season {sn}: not monitored in Sonarr")
                continue
        names = {c.get("name") for c in f.get("customFormats") or [] if isinstance(c, dict)}
        sc = f.get("customFormatScore")
        cf_room = not isinstance(cf_cut, int) or isinstance(cf_cut, bool) or not isinstance(sc, int) or sc < cf_cut
        if "language" in want:
            guards = sorted(x for x in names if x in LANGUAGE_GUARD_FORMATS and (pscore.get(x) or 0) < 0)
            known = [x for x in audio_info(f.get("mediaInfo"))["languages"] if x not in UNKNOWN_LANG]
            if guards and known and not language_problem(f, it, wanted):
                # the audio the arr read is fine by the import check's own rule (a foreign film in its own spoken
                # language, wanted-language subtitles, ...): never searched, whatever its name scores
                note("its name carries a language guard, but its audio passes the import check's language rule")
                guards = []
            elif guards:
                neg = sum(pscore[x] for x in guards)
                if noup:
                    cant("language", f, FIX_CANT["upgrades_off"])
                elif not cf_room:
                    cant("language", f, FIX_CANT["cf_cutoff"])
                else:
                    cand["language"][sn].append((f, f"its name carries {', '.join(guards)} ({neg:+}): a "
                                                    f"right-language release scores {-neg} more", -neg))
            elif fid in lang_f and (not known or language_problem(f, it, wanted)):   # a stale finding: re-checked
                off = [x for x in names if x in LANGUAGE_GUARD_FORMATS]
                cant("language", f, FIX_CANT["language_marked"] if tool_set_label(model, f.get("releaseGroup")) else
                     (FIX_CANT["language_guard_off"] if off else FIX_CANT["language"]) + f" ({lang_f[fid][1][0]})")
        if "hdr" in want and fid in hdr_f:
            probs = hdr_f[fid][1]
            now_h = sum(pscore.get(x) or 0 for x in names if x in HDR_LANE_FORMATS)
            best_h = sum(max(0, pscore.get(x) or 0) for x in HDR_LANE_GOOD)
            if profile_max_res(prof) < 2160:
                cant("hdr", f, FIX_CANT["hdr_profile"])
            elif noup:
                cant("hdr", f, FIX_CANT["upgrades_off"])
            elif best_h - now_h < min_up:
                cant("hdr", f, FIX_CANT["hdr_score"])
            elif not cf_room:
                cant("hdr", f, FIX_CANT["cf_cutoff"])
            else:
                cand["hdr"][sn].append((f, f"{probs[0]}; its profile scores a clean HDR release {best_h:+}, this "
                                           f"file's HDR formats {now_h:+}", best_h - now_h))
        if "badfile" in want and fid in bad_f:
            probs = bad_f[fid][1]
            room = f.get("qualityCutoffNotMet") is True or (isinstance(sc, int) and b is not None and
                                                            b - sc >= min_up and cf_room)
            if noup:
                cant("badfile", f, FIX_CANT["upgrades_off"])
            elif not room:
                cant("badfile", f, FIX_CANT["badfile"] + f" ({probs[0]})")
            else:
                cand["badfile"][sn].append((f, probs[0], (b - sc) if isinstance(sc, int) and b is not None else 0))
    # Sonarr: the episodes behind each file, monitored ones only (a search for an unmonitored one is the owner's)
    eps_of = {}
    if app == "sonarr" and any(cand[L] for L in FIX_LANES):
        for e in cli.get(f"/episode?seriesId={it['id']}") or []:
            if isinstance(e, dict) and e.get("episodeFileId") and e.get("monitored") is not False and \
                    _plain_int(e.get("id")):
                eps_of.setdefault(e["episodeFileId"], []).append(e)
    for lane in FIX_LANES:
        for sn, got in sorted(cand[lane].items(), key=lambda kv: str(kv[0])):
            row = {"instance": n, "app": app, "id": it["id"], "title": title, "year": it.get("year"), "season": sn,
                   "gbh": 0, "lane": lane, "gain": max(g for _, _, g in got), "score": min(
                       (f.get("customFormatScore") for f, _, _ in got if isinstance(f.get("customFormatScore"), int)),
                       default=None),
                   "path": got[0][0].get("path"), "files": sorted(f.get("id") for f, _, _ in got),
                   "reason": got[0][1] + (f" (+{len(got) - 1} more file(s))" if len(got) > 1 else "")}
            if app == "radarr":
                row.update(tmdb=it.get("tmdbId"), last_search=it.get("lastSearchTime"))
            else:
                es = [e for f, _, _ in got for e in eps_of.get(f.get("id")) or []]
                if not es:
                    note(f"season {sn}: its {lane} files' episodes aren't monitored")
                    continue
                row.update(tvdb=it.get("tvdbId"), tmdb=it.get("tmdbId"), episodes=sorted({e["id"] for e in es}),
                           last_search=min((e.get("lastSearchTime") or "") for e in es) or None)
                row["reason"] += f" ({len(row['episodes'])} episode(s))"
                row["anime"] = it.get("seriesType") == "anime"
            if tag_skip(it.get("tags"), tsets, lane):
                note(tag_skip(it.get("tags"), tsets, lane))
                continue
            row["file_ids"] = file_id_list(f for f in files if app == "radarr" or f.get("seasonNumber") == sn)
            if lane == "badfile":
                row["release"] = [release_mark(f) for f, _, _ in got][:20]
            rows.append(row)
    # the bad-file lane's memory: a grab brought the same release back -> rest, listed for Replace file…
    for k, iid in mem.items():
        if iid != it["id"]:
            continue
        m = meta.get(k)
        sn_ = k.split(":", 2)[2]
        here = [f for f in files if app == "radarr" or str(f.get("seasonNumber")) == sn_]
        old = {x.get("file") for x in m.get("bad") or [] if isinstance(x, dict)}
        back = [f for f in here if f.get("id") not in old and any(same_release(f, x) for x in m["bad"])]
        if back and not m.get("manual"):
            m["next"] = max(m.get("next") or 0, now_ts + FIX_REST_DAYS * 86400)
            m["fix_rest"] = "the same release came back"
            m["bad"] = [release_mark(f) for f in back][:20]   # the files now there: the same check next time
    for k, m in meta.items():
        if not (isinstance(m, dict) and m.get("lane") == "badfile" and m.get("fix_rest") and
                (m.get("next") or 0) > now_ts and k.startswith(f"{n}:{it['id']}:")):
            continue
        sn_ = k.split(":", 2)[2]
        listed.append(dict(base_l, lane="badfile", season=int(sn_) if sn_.isdigit() else "", file="",
                           file_id=None, rested=True, until=m["next"],
                           reason=FIX_REST_WORDS.format(why=m["fix_rest"])))
    return rows, listed


def rank_lane(rows, lane):
    """x264: lowest bitrate first (as before). cf_score: biggest tier gain, then most GB/h. missing/cutoff: the one
    searched longest ago first; of the missing ones never searched, the newest release first (1.3.0, oldest_place)."""
    if lane == "x264":
        return sorted(rows, key=lambda r: r["gbh"])
    if lane == "cf_score":
        return sorted(rows, key=lambda r: (-(r.get("gain") or 0), -(r.get("gbh") or 0), r.get("last_search") or ""))
    if lane == OWN_SCORE:              # the lowest score first, then the one searched longest ago
        return sorted(rows, key=lambda r: (r["score"], r.get("last_search") or "", r["title"]))
    if lane in FIX_LANES:              # the biggest score gain first, then the one searched longest ago
        return sorted(rows, key=lambda r: (-(r.get("gain") or 0), r.get("last_search") or "", r["title"]))
    return sorted(rows, key=lambda r: (r.get("last_search") or "", -(r.get("released") or 0) if lane == "missing" else 0,
                                       r["title"]))


OLDEST_KEY = "_missing_oldest"      # in sweep-state.json: when the oldest missing title last had its place


def oldest_place(rows, state, share, now_ts):
    """1.3.0 (F6-7): new releases go first in the missing lane, so once a day (every second day with a share of 1 a day)
    the oldest title that was never searched goes before them all: a steady stream of new ones never shuts it out. One
    with no release date counts as the oldest. In place: the order only; count_search stamps the turn (r["oldest"])"""
    since = now_ts - (state.get(OLDEST_KEY) or 0)
    if 0 <= since < (44 if share == 1 else 20) * 3600:
        return rows
    new = [r for r in rows if not r["skip"] and not last_searched(r, state)]
    if new:
        r = min(new, key=lambda x: x.get("released") or 0)
        r["oldest"] = True
        rows.remove(r)
        rows.insert(0, r)
    return rows


def recent_retry_due(r, last, sw, now_ts):
    """a missing title released in the last recent_release_retry.hours, last searched at least every_hours ago:
    -> when its window ends (the sweep may search it again now), else None"""
    rc = recent_retry_conf(sw)
    rel = r.get("released")
    if not rc.get("hours") or r.get("lane") != "missing" or not isinstance(rel, (int, float)) or rel > now_ts:
        return None
    until = rel + rc["hours"] * 3600
    if now_ts >= until or now_ts - (last or 0) < rc["every_hours"] * 3600:
        return None
    return until


def missing_first(rows, sw, state, share, now_ts):
    """the missing lane's last word on its order, in place: a title in its window after release (recent_release_retry) goes
    first, a retry or one never searched yet (1.3.0, F6-2), since that window is short; then oldest_place"""
    rows.sort(key=lambda r: bool(r["skip"]) or not (r.get("hot") or recent_retry_due(r, 0, sw, now_ts)))
    oldest_place(rows, state, share, now_ts)


MISSING_AGAIN = 3600                # a run with recent_release_retry reads the missing list again this often


def missing_again(model, clients, sw, meta, state, plan, libs, now_ts=None):
    """1.3.0 (F6-2): the missing lane's list read again during a long run, in plan: a release that came out since is seen,
    and a retry is due when its hours are over. libs: the run's own libraries, whose checks at its start passed. The same
    rules as sweep_plan's, and a title another lane lists stays there. A library with nothing read keeps its old rows (each is
    looked at again right before its search) -> whether the list was read; False when a grab history wasn't"""
    now_ts, mine, failed = now_ts or time.time(), {n: clients[n] for n in clients if n in libs}, set()
    recent = recent_grabs(mine, sw.get("skip_recent_grab_days", 3), failed)
    if failed:
        return False
    old, rows = plan["missing"], wanted_targets(model, mine, sw, "missing")
    got = {r["instance"] for r in rows}
    rows += [{k: v for k, v in r.items() if k not in ("hot", "oldest", "requested")} for r in old if r["instance"] not in got]
    hold_lossless(model, mine, rows)
    others = {season_key(r): r for lane, rs in plan.items() if lane != "missing" for r in rs}
    by_episode = {season_key(r) for r in old if r.get("by_episode")} | {k for k, r in others.items() if r.get("guard")}
    left = []
    for r in rows:
        k = season_key(r)
        if k in by_episode and r.get("missing") and not r.get("by_episode"):
            search_by_episode(r)
        if k not in others or k in by_episode and r.get("by_episode"):
            left.append(r)
    share = sweep_lanes(sw).get("missing")
    out = requested_first(fair_order(watch_order(rank_lane(left, "missing"), watch_data(model, now_ts), float(
        (model.c.get("tautulli") or {}).get("recent_days", 90)), now_ts), state),
        seerr_approved(model, now_ts) if sw.get("seerr_first") and left else None)
    for r in out:
        r["skip"] = plan_skip(r, meta, state, recent, (), sw, now_ts)
    missing_first(out, sw, state, share, now_ts)
    plan["missing"] = out
    return True


def fair_order(rows, state):
    """stable: titles this search never searched first, then the one it searched longest ago, so every title of a lane
    gets a turn before any gets a second one. Within each, the order rows came in stays"""
    return sorted(rows, key=lambda r: last_searched(r, state))


SWEEP_MISSING_KEY = ":missing"   # after a season's key: its missing episodes, searched on their own (search_by_episode)
EPISODES_A_TURN = 2              # ... this many a search: never enough for a season search


def season_key(r):
    """the title's (the season's) key: the owner's Skip and Allow, and the guards' holds, are kept under it"""
    return f"{r['instance']}:{r['id']}:{r['season']}"


def target_key(r):
    """a target's key in sweep-state.json and sweep-meta.json. A season's missing episodes searched on their own have one
    of their own: their searches and rests say nothing about the season's files, held or let through"""
    return season_key(r) + (SWEEP_MISSING_KEY if r.get("by_episode") else "")


def last_searched(r, state):
    """when the search last sent this target (0: never). A season's missing episodes: also when the season was, and a
    season on the missing list: also when its episodes were"""
    k = season_key(r)
    own = (state.get(k + SWEEP_MISSING_KEY) or 0) if r.get("lane") == "missing" else 0
    return max(state.get(k) or 0, own)


def search_by_episode(r):
    """a missing-lane season (r["missing"]: its episodes) with files a guard holds, in place: only missing episodes are
    searched, EPISODES_A_TURN at a time and by id, never the season (Sonarr's season search also takes a pack over the
    files it has). Here the ones Sonarr searched longest ago; episode_turn picks by what this search did"""
    r["by_episode"], r["season_search"] = True, False
    es = sorted(r["missing"], key=lambda e: (e["last"], e["id"]))[:EPISODES_A_TURN]
    r["episodes"] = sorted(e["id"] for e in es)
    r["reason"] += (f", {len(es)} at a time" if len(r["missing"]) > len(es) else ", by episode") + \
        ": the season has files the search never replaces"


def episode_turn(r, m, meta, state, sw, now_ts):
    """whose turn it is among a by_episode target's missing episodes: r["episodes"] is set and "" returned, or why none
    is searched now. Each episode rests recheck_days after its own search (m["eps"], note_episodes), so the season comes
    back the next day while one of them is due; a search of the whole season counts for the episodes out by then"""
    whole, days = state.get(season_key(r)) or 0, sw.get("recheck_days", 30)
    done = m.get("eps") if isinstance(m.get("eps"), dict) else {}

    def at(e):
        t = done.get(str(e["id"]))
        t = t if isinstance(t, (int, float)) else 0
        return max(t, whole) if (e["rel"] or 0) <= whole else t
    due = [e for e in r["missing"] if at(e) < now_ts - days * 86400]
    pick = due if (state.get(target_key(r)) or 0) < now_ts - min(days, 1) * 86400 else []
    if not pick:
        hot = {e["id"]: recent_retry_due(dict(r, released=e["rel"]), at(e), sw, now_ts) for e in r["missing"]}
        pick = [e for e in r["missing"] if hot[e["id"]]]
        if not pick:
            return ("searched in the last day: its next missing episodes wait a day" if due else
                    f"searched in the last {days} days")
        if hot_retries_today(meta, now_ts) >= recent_retry_conf(sw)["max_per_day"]:
            return retries_spent_words(sw)
        r["hot"] = max(hot[e["id"]] for e in pick)
    pick.sort(key=lambda e: (at(e), e["last"], e["id"]))
    r["episodes"] = sorted(e["id"] for e in pick[:EPISODES_A_TURN])
    return ""


def note_episodes(m, r, t):
    """a by_episode target's episodes just searched, in its sweep-meta.json entry: when each was (those no longer missing
    are dropped), and whether this was the first search of all of them ("first": coming back empty is then no reason to
    rest the season's other episodes, settle_snoozes)"""
    was, ids = m.get("eps") if isinstance(m.get("eps"), dict) else {}, {str(e["id"]) for e in r["missing"]}
    m["first"] = not any(str(i) in was for i in r["episodes"])
    m["eps"] = dict({k: v for k, v in was.items() if k in ids}, **{str(i): t for i in r["episodes"]})


# ---------------------------------------------------------------- Tautulli watch order (priority only)
TAUTULLI_KEYS = {"url", "api_key_env", "days", "recent_days", "timeout"}
WATCH_TTL = 6 * 3600


# bumped when the cached plays change (3: a Plex item's own key too; 4: archived users' plays, and where a Jellyfin or
# Emby history starts; 5: accents and "&" folded): older caches are read again
WATCH_KEY_VERSION = 5
_WATCH_LETTERS = str.maketrans({"&": " and ", "ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ł": "l"})
_SHOW_YEAR = re.compile(r"\s*\(\d{4}\)\s*$")     # the year Sonarr adds to a series title that Plex may not have


def _watch_key(kind, title, year=None):
    """hashed, so the cache file holds no titles: watch history is the household's and never leaves this machine"""
    # letters and digits of any script: a Korean or Japanese title is its own key, not one shared empty key. "Amélie" and
    # "Amelie", "&" and "and" are one title: only a Latin letter loses its mark, elsewhere a mark makes another letter
    t = unicodedata.normalize("NFC", str(title or "").lower()).translate(_WATCH_LETTERS)
    t = "".join(d if d[0] < "\u0250" else ch for ch in t for d in [unicodedata.normalize("NFKD", ch)])
    t = "".join(ch for ch in re.sub(r"^the\s+", "", t.strip()) if ch.isalnum())
    if not t:
        return None
    return hashlib.sha1(f"{kind}|{t}|{year or ''}".encode()).hexdigest()[:16]


def _tautulli_rows(conf, days, now_ts, extra=None):
    """yields get_history pages (lists of rows) from the last `days` (None: all of it). Plays by archived users and in
    archived libraries count too: Tautulli 2.19 leaves them out unless asked, and an older one ignores the question.
    An answer without its list, or one that stops short of its own total, raises: it is never "no plays". The key comes
    only from the environment, is added to the redaction list and is never in an error message."""
    key = os.environ.get(conf["api_key_env"]) or ""
    if not key:
        raise RuntimeError(f"environment variable {conf['api_key_env']} (the Tautulli API key) is not set")
    add_secret(key)
    after = {} if days is None else {"after": utc_from_ts(now_ts - float(days) * 86400).strftime("%Y-%m-%d")}
    start = 0
    while True:
        # Tautulli takes its key only as a query parameter; this request goes to your own server and is never logged
        q = urllib.parse.urlencode(dict({"apikey": key, "cmd": "get_history", "length": 1000, "start": start,
                                         "include_archived": 1, "order_column": "date", "order_dir": "desc"}, **after, **(extra or {})))
        try:
            # the key is in the query: a redirect to another host, or https -> http, is refused
            with _SIDE_OPENER.open(conf["url"].rstrip("/") + "/api/v2?" + q, timeout=conf.get("timeout") or 60) as r:
                body = json.loads(r.read() or b"{}")
            resp = (body.get("response") if isinstance(body, dict) else None) or {}
            resp = resp if isinstance(resp, dict) else {}
            if resp.get("result") != "success":         # a wrong key answers 200 with result "error": not "no history"
                raise RuntimeError("Tautulli: " + redact(str(resp.get("message") or "no answer"))
                                   .replace(key, "[redacted]")[:200])
            data = resp.get("data") if isinstance(resp.get("data"), dict) else {}
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Tautulli: HTTP {e.code}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise RuntimeError("Tautulli: " + redact(str(e)).replace(key, "[redacted]")) from None
        rows, total = data.get("data"), data.get("recordsFiltered")
        if not isinstance(rows, list):
            raise RuntimeError("Tautulli: the answer has no list of plays")
        yield rows
        start += len(rows)
        if start >= total if _plain_int(total) else len(rows) < 1000:
            return
        if not rows:
            raise RuntimeError(f"Tautulli: its history stopped at {start} of {total} plays")


def _history_key(h):
    """the hashed watch key of one get_history row (None for music and other media)"""
    if h.get("media_type") == "movie":
        return _watch_key("movie", h.get("title"), h.get("year"))
    if h.get("media_type") == "episode":
        return _watch_key("show", h.get("grandparent_title"))
    return None


def _plex_key(rk):
    """the hashed watch key of a Plex item by its own id (rating key): Sonarr's title and Plex's can differ"""
    return hashlib.sha1(f"plex|{rk}".encode()).hexdigest()[:16] if rk not in (None, "") else None


def tautulli_history(conf, now_ts=None):
    """{watch key: last watched (epoch)} for movies (title+year) and shows (series title) over the last `days`"""
    now_ts = now_ts or time.time()
    out = {}
    for rows in _tautulli_rows(conf, conf.get("days", 365), now_ts):
        for h in rows:
            ts = h.get("date") or h.get("stopped") or 0
            k = _history_key(h)
            if k is None:
                continue
            out[k] = max(out.get(k, 0), int(ts or 0))
    return out


def watch_data(model, now_ts=None):
    """the sweep's watch map {watch key: last played}: Tautulli's, or with none set up Plex's own (cached 6 h), merged with each
    Jellyfin/Emby's own play data (ms_watch_stats_cached, same hashed keys), the latest play winning. None when no source is configured
    or none could be read. Only the order of a lane changes, so a source that can't be read is left out with a note."""
    now_ts = now_ts or time.time()
    parts = []
    conf = model.c.get("tautulli")
    if conf:
        t = _tautulli_watch_last(model, conf, now_ts)
        if t is not None:
            parts.append(t)
    else:
        px = model.c.get("plex")
        if isinstance(px, dict) and px.get("url") and px.get("watch_history") is not False:
            t = _plex_watch_last(model, px, now_ts)
            if t:
                parts.append(t)
    for kind in ms_watch_sources(model):
        try:
            st = ms_watch_stats_cached(model, kind, WATCH_MS_DAYS, now_ts)
        except (RuntimeError, Abort, OSError, ValueError) as e:
            print(f"  watch order: {MS_LABEL.get(kind, kind)} not read ({redact(str(e))[:100]}); left out")
            continue
        parts.append({k: int(v.get("last") or 0) for k, v in st.items() if isinstance(v, dict) and v.get("last")})
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    out = {}
    for p in parts:
        for k, v in p.items():
            out[k] = max(out.get(k, 0), int(v or 0))
    return out


WATCH_MS_DAYS = 365          # how far back the sweep's watch order reads Jellyfin/Emby plays (Tautulli: its "days")


def _tautulli_watch_last(model, conf, now_ts):
    return _watch_last_cached(model, "tautulli-watch.json", "Tautulli", lambda: tautulli_history(conf, now_ts), now_ts)


def _plex_watch_last(model, conf, now_ts):
    """1.3.0 (M7-5): Plex's own last plays, for the search order only: never for Leaving Soon, storage ideas or a delete (Plex
    says only what the token's account played)"""
    return _watch_last_cached(model, "plex-watch.json", "Plex", lambda: plex_last_plays(conf, now_ts), now_ts)


def plex_last_plays(conf, now_ts):
    """{watch key: last played} of the movies and shows in plex.sections (none listed: every such library). Plex sends the last
    played first, so the read of a library ends at its first title not played in WATCH_MS_DAYS days"""
    out = {}
    try:
        pc = PlexClient(conf)                      # no token: said like any other read that fails, and the search goes on
        secs = plex_resolve_sections(pc, conf)[0] if plex_sections_conf(conf) else [
            d for d in pc.get("/library/sections").get("Directory") or [] if d.get("type") in ("movie", "show")]
        for d in secs:
            movie = d["type"] == "movie"
            for m in pc.paged(f"/library/sections/{int(d['key'])}/all", type=1 if movie else 2, sort="lastViewedAt:desc"):
                at = m.get("lastViewedAt")
                at = int(at) if str(at or "").isdigit() else 0
                if at < now_ts - WATCH_MS_DAYS * 86400:
                    break
                k = _watch_key("movie" if movie else "show", m.get("title"), m.get("year") if movie else None)
                if k:
                    out[k] = max(out.get(k, 0), at)
    except (Abort, AttributeError, TypeError, KeyError, ValueError) as e:
        raise RuntimeError(redact(str(e))[:100] or "an odd answer") from None
    return out


def _watch_last_cached(model, name, label, read, now_ts):
    p = state_path(model, name)
    try:
        with open(p) as fh:
            cache = json.load(fh)
        if isinstance(cache, dict) and cache.get("kv") == WATCH_KEY_VERSION and \
                isinstance(cache.get("at"), (int, float)) and \
                0 <= now_ts - cache["at"] < WATCH_TTL and isinstance(cache.get("last"), dict):
            return cache["last"]
    except (OSError, ValueError):
        pass
    try:
        last = read()
    except RuntimeError as e:
        print(f"  watch order: {label} not read ({e}); lanes keep their own order")
        return None
    write_json_atomic(p, {"at": now_ts, "kv": WATCH_KEY_VERSION, "last": last})
    return last


def watch_order(rows, watch, recent_days=90, now_ts=None):
    """stable: recently watched titles first, then ones watched longer ago, then never watched (in Tautulli's
    window). Within each group the lane's own ranking stays."""
    if not watch:
        return rows
    now_ts = now_ts or time.time()

    def bucket(r):
        kind = "movie" if r.get("app") == "radarr" else "show"
        last = watch.get(_watch_key(kind, r.get("title"), r.get("year") if kind == "movie" else None))
        if last is None and kind == "show" and _SHOW_YEAR.search(r.get("title") or ""):
            last = watch.get(_watch_key(kind, _SHOW_YEAR.sub("", r["title"])))
        if last is None and kind == "movie" and r.get("year"):
            last = max([watch.get(_watch_key(kind, r.get("title"), int(r["year"]) + d)) or 0 for d in (-1, 1)]) or None
        if last is None:
            r["watch"] = "not watched"
            return 2
        days = (now_ts - last) / 86400
        r["watch"] = f"watched {days:.0f} d ago"
        return 0 if days <= recent_days else 1
    return sorted(rows, key=bucket)


# ---------------------------------------------------------------- snooze, recent grabs
def read_owner_state(path, what, lenient=False):
    """a state file that holds the owner's own choices (Leaving Soon's Keep holds, the page's snoozes) -> its JSON
    object, or None when the file isn't there yet. A file that is there but can't be read, or isn't a JSON object,
    is never taken as empty: an empty state written back over it would lose those choices for good. So a run that
    would use it stops here (lenient: a read-only report gets None and says nothing)."""
    try:
        with open(path) as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            return d
        err = f"not a JSON object ({type(d).__name__})"
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        err = str(e)[:160]
    if lenient:
        return None
    die(f"{path} ({what}) is there but can't be read: {err}. Nothing that uses it runs until it is fixed: restore it "
        "from a backup, or move it aside to start fresh (what it held is then lost).")


def load_meta(model, lenient=False):
    """sweep-meta.json: {key: {lane, last, streak, next, pending}}, plus _data_sha. A tier-data change wakes every
    snoozed title (a group may now count). An unreadable file stops the sweep and a Snooze (read_owner_state): taken
    as empty, the sweep would search every title the owner snoozed and then write over the snoozes."""
    m = read_owner_state(state_path(model, "sweep-meta.json"), "the upgrade search's snoozes", lenient) or {}
    now_ts = time.time()
    for v in m.values():          # the owner's snooze has passed: the title is the sweep's again, backoff included
        if isinstance(v, dict) and v.get("manual") and (v.get("next") or 0) <= now_ts:
            v["was_skipped"] = [v.pop("manual"), v.get("next") or 0]
            v["streak"], v["next"] = v.pop("own_rest", None) or (0, 0)       # own_rest: this skip had ended once already
        elif isinstance(v, dict) and v.get("was_skipped"):
            # 1.2.10: a clock that ran ahead ended this skip early. It holds again until its own date
            was = v["was_skipped"]
            if not v.get("manual") and isinstance(was, list) and len(was) == 2 and isinstance(was[1], (int, float)) and was[1] > now_ts:
                v.update(own_rest=[v.get("streak") or 0, v.get("next") or 0], manual=was[0], next=was[1])
                del v["was_skipped"]
    sha = model.tool_info().get("data_sha")
    if m.get("_data_sha") != sha:
        for k, v in m.items():
            # the owner's own snooze stays (the page's Snooze), and so does a bad file's rest (fix_rest): new rank
            # data doesn't mend a broken file
            if isinstance(v, dict) and not v.get("manual") and not v.get("fix_rest") and not v.get("loop_rest"):
                v.update(streak=0, next=0)
        m["_data_sha"] = sha
    return m


REPAIR_LOOK_BACK_DAYS = 30       # after a long pause the two repairs of recent imports look back this far, no further


def repair_look_back(since, now_ts, log=print):
    """1.2.10: from when the search's two repairs read imports: their last run (since), three days back when that isn't
    known or lies in the future (a clock that ran ahead), and never more than REPAIR_LOOK_BACK_DAYS: a rename can't be undone"""
    if not isinstance(since, (int, float)) or not 0 < since <= now_ts:
        return now_ts - 3 * 86400
    if now_ts - since > REPAIR_LOOK_BACK_DAYS * 86400:
        log(f"  recent imports were last looked at {(now_ts - since) / 86400:.0f} days ago: only the last {REPAIR_LOOK_BACK_DAYS} "
            "days are looked at now. For older ones run repair-imports --days N (it only lists them without --apply)")
        return now_ts - REPAIR_LOOK_BACK_DAYS * 86400
    return since


def formats_gone(model, clients, names, ver):
    """1.2.10: the last config check passed, but an app put back from its own backup since holds none of it. Read once at the
    start of a run -> ({library: [this tool's formats it doesn't hold]}, {libraries that couldn't be read})"""
    lost, unread = {}, set()
    for n in sorted(names):
        R = Builder(model, n).build()
        later = marker_formats(R) if n in (ver.get("rollout_pending") or []) else ()      # round 2 adds these
        try:
            have = {c.get("name") for c in clients[n][0].get("/customformat") or [] if isinstance(c, dict)}
        except Exception:                      # noqa: BLE001  not read is not known to be there
            unread.add(n)
            continue
        gone = sorted(set(R["cfs"]) - have - set(later))
        if gone:
            lost[n] = gone
    return lost, unread


def save_meta(model, meta):
    write_json_atomic(state_path(model, "sweep-meta.json"), meta)


# 1.3.0 (M6-4): a few more searches a day for the two kinds with a small share, when nothing else is left to search. On
# unless sweep.extra_searches_per_day is 0; every limit, pause and hold of the search is asked for them as for any other
EXTRA_SEARCHES = 20                 # a day, for both kinds together: the default, and the most it can be set to
EXTRA_LANES = ("cutoff", "missing")
EXTRA_KEY = "_extra:"               # + lane@time in sweep-state.json: a time each, as every version of that file has it


def extra_per_day(sw):
    """the extra searches a day (sweep.extra_searches_per_day; not set: EXTRA_SEARCHES, 0: none)"""
    v = (sw or {}).get("extra_searches_per_day")
    return EXTRA_SEARCHES if v is None else max(0, min(EXTRA_SEARCHES, v)) if _plain_int(v) else 0


def extra_lanes(sw):
    """the kinds that may get extra searches: those whose daily number is the shipped one, or not set. A number of the owner's own
    is their limit, 0 is off, and null has no share to use up"""
    lanes = (sw or {}).get("lanes")
    lanes = lanes if isinstance(lanes, dict) else {}
    return [L for L in EXTRA_LANES if L not in lanes or (_plain_int(lanes[L]) and lanes[L] == SWEEP_LANES_DEFAULT[L])] \
        if extra_per_day(sw) else []


def note_extra(state, lane, t, n):
    """n extra searches just sent for one title: its turn, and an entry for each search past the first ("#"). note_searches
    takes them out after 8 days"""
    key, i = f"{EXTRA_KEY}{lane}@{t:.3f}", 0
    while key in state:
        i += 1
        key = f"{EXTRA_KEY}{lane}@{t:.3f}+{i}"
    state[key] = t
    for i in range(1, n):
        state[f"{key}#{i}"] = t


def extra_used(state, when=None):
    """(extra searches of the last 24 h, {kind: titles they went to})"""
    t, n, turns = (when or time.time()) - 86400, 0, collections.Counter()
    for k, v in (state or {}).items():
        if isinstance(k, str) and k.startswith(EXTRA_KEY) and isinstance(v, (int, float)) and v >= t:
            n += 1
            if "#" not in k:
                turns[k[len(EXTRA_KEY):].split("@")[0]] += 1
    return n, dict(turns)


def lane_share_today(state, meta, lane, when=None):
    """how much of a kind's own daily share is used: its titles of the last 24 h without the extra ones, which never use up
    the next day's share"""
    return max(0, lane_count_today(meta, lane, when) - extra_used(state, when)[1].get(lane, 0))


def lane_count_today(meta, lane, when=None):
    t = (when or time.time()) - 86400
    return sum((v.get("lane") == lane and (v.get("last") or 0) >= t) + earlier_searches(v, t, lane)
               for v in meta.values() if isinstance(v, dict))


def recent_grabs(clients, days, failed=None):
    """{(instance, id, season)} grabbed in the last `days` (season "" for movies). failed: a set that gets each
    instance whose history could not be read"""
    out = set()
    if not days:
        return out
    since = utc_from_ts(time.time() - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    for n, (cli, app, ver) in clients.items():
        try:
            recs = history_since(cli, since, ["grabbed"], "&includeEpisode=true" if app == "sonarr" else "")
        except Exception:
            if failed is not None:
                failed.add(n)
            continue
        for r in recs:
            if app == "radarr" and r.get("movieId"):
                out.add((n, r["movieId"], ""))
            elif app == "sonarr" and r.get("seriesId") is not None:
                out.add((n, r["seriesId"], (r.get("episode") or {}).get("seasonNumber")))
    return out


def settle_snoozes(model, meta, sw, now_ts=None):
    """the rest counter ("streak") follows the result row of each target's newest search (settle_results), never a guess
    of its own: "nothing" and "lost" add one, once a search, and after `snooze_after` of them the title sleeps
    snooze_days, doubling, up to snooze_max_days; "better" clears it and wakes the title, also when it comes after a
    "nothing" or a "lost"; "coming" is waited for; "other" and "unknown" change nothing. A search stays "pending" while
    its row can still change (SETTLE_DAYS), and after a longer pause until its row was read once, however old; with no
    known result by then it is dropped. "counted": the pending search already added one. Reads no app.
    -> how many entries changed"""
    now_ts = now_ts or time.time()
    pend = {k: v for k, v in meta.items() if isinstance(v, dict) and v.get("pending")}
    if not pend:
        return 0
    rows, n = collections.defaultdict(list), 0
    back = max(SETTLE_DAYS, (now_ts - min(v["pending"] for v in pend.values())) / 86400) + 1      # the search may have paused
    for (inst, i, s, at), r in load_results(model, min(back, RESULTS_KEEP_DAYS), utc_from_ts(now_ts))[0].items():
        rows[inst, str(i), str(s)].append((_iso_ts(at), r))
    for k, v in pend.items():
        t = v["pending"]
        # its own row: the search is noted in the history right after "pending" is set
        near = [(abs(at - t), r) for at, r in rows.get(tuple(k.split(":")[:3]), ()) if -2 <= at - t <= 60
                and v.get("lane") in (None, r.get("lane"))]
        res = min(near, key=lambda x: x[0])[1] if near else {}
        got = res.get("result")
        was = dict(v)
        if v.get("manual"):          # snoozed on the page: the owner's date stands until they Unsnooze it
            v["pending"] = None
        elif got == "better":
            v["streak"], v["pending"] = 0, None
            if not (v.get("loop_rest") and (v.get("next") or 0) > now_ts):       # a looping title rests until its date
                v["next"] = 0
            v.pop("fix_rest", None)
        elif got == "other":
            if not res.get("left"):                     # 1.2.9 (C4-2): a download still on its way can be the better one
                v["pending"] = None
        elif got in ("nothing", "lost") and v.get("counted") != t:
            v["counted"] = t
            # searched just after its release (not on the indexers yet), or a held season's missing episodes, each
            # searched once so far (note_episodes): no reason to rest it
            if not (v.get("hot_until") or 0) > t and not v.get("first"):
                # an old result (the search was off): its rest began back then, not now
                bump_streak(v, sw, now_ts if now_ts - t <= SETTLE_DAYS * 86400 else t)
        if v["pending"] and now_ts - t > SETTLE_DAYS * 86400:
            v["pending"] = None
        if not v["pending"]:
            v.pop("counted", None)
        n += v != was
    return n


def bump_streak(m, sw, t):
    """one more empty search of a target (nothing better came in between: "better" clears it): after snooze_after of them it sleeps snooze_days, doubling, up to
    snooze_max_days. The bad-file lane is stricter: after BADFILE_EMPTY_MAX it rests FIX_REST_DAYS and the search
    report lists it for Replace file… (fix_rest)"""
    m["streak"] = (m.get("streak") or 0) + 1
    if m.get("lane") == "badfile" and m["streak"] >= BADFILE_EMPTY_MAX:
        m["next"] = t + FIX_REST_DAYS * 86400
        m["fix_rest"] = f"{m['streak']} empty searches"
        return
    after = sw.get("snooze_after", 3)
    if m["streak"] >= after:
        m["next"] = t + min(sw.get("snooze_max_days", 90), sw.get("snooze_days", 7) * 2 ** (m["streak"] - after)) * 86400


QUIET_HOURS_RX = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*-\s*([01]?\d|2[0-3]):([0-5]\d)\s*\Z")


def in_quiet_hours(spec, when=None):
    """"23:00-07:00" -> True inside the window, in this process's local time (the container's TZ: with none set
    that is UTC, and the window is read as UTC hours; the status page says so next to the field)"""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*\Z", str(spec or ""))
    if not m:
        return False
    a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
    t = when or datetime.datetime.now()
    x = t.hour * 60 + t.minute
    return (a <= x < b) if a <= b else (x >= a or x < b)


# ---------------------------------------------------------------- indexer budget from Prowlarr
def _url_port(url):
    try:
        u = urllib.parse.urlparse(url or "")
        return u, (u.port or (443 if u.scheme == "https" else 80 if u.scheme == "http" else None))
    except ValueError:
        return None, None


def prowlarr_ids_used(pcli, clients):
    """the Prowlarr indexer ids the arrs being swept can search: each arr's indexers with automatic search on that
    Prowlarr synced (named "<name> (Prowlarr)", or on Prowlarr's port), mapped by the id at the end of their base
    URL. -> (set of ids, "") or (None, why) when it can't be told, and then every Prowlarr indexer counts (fail
    closed): an arr's indexer list not read, a Prowlarr indexer whose id isn't in its URL, or none found at all."""
    if not clients:
        return None, "no app to match against"
    port, used = _url_port(getattr(pcli, "base", ""))[1], set()
    for n, (cli, app, ver) in clients.items():
        try:
            ixs = cli.get("/indexer")
        except Exception as e:
            return None, f"{n}'s indexers not read ({str(e)[:60]})"
        if not isinstance(ixs, list):
            return None, f"{n}'s indexers not read"
        for ix in ixs:
            if not isinstance(ix, dict) or not ix.get("enableAutomaticSearch"):
                continue
            f = {x.get("name"): x.get("value") for x in ix.get("fields") or [] if isinstance(x, dict)}
            u, uport = _url_port(str(f.get("baseUrl") or ""))
            if not (str(ix.get("name") or "").endswith("(Prowlarr)") or (port and uport == port)):
                continue                        # not a Prowlarr indexer: it doesn't spend Prowlarr's limits
            m = re.search(r"/(\d+)/?\Z", (u.path if u else "") or "")
            if not m:
                return None, f"{n}: Prowlarr indexer {str(ix.get('name'))[:60]} has no id in its URL"
            used.add(int(m.group(1)))
    if not used:
        return None, "no app indexer found that Prowlarr synced"
    return used, ""


def prowlarr_budget(pcli, stop_share=0.8, now_ts=None, used_ids=None):
    """-> {"indexers": [{name, limit, unit, used, share, failed_share, counts}], "wait": reason or None}. Fails
    closed. used_ids: the Prowlarr indexer ids the swept arrs search (prowlarr_ids_used); only those can hold the
    sweep. None: every enabled indexer counts. Both the query limit and the grab limit are checked."""
    now_ts = now_ts or time.time()
    out = {"indexers": [], "wait": None, "stop_share": stop_share}
    try:
        ixs = [i for i in pcli.get("/indexer") or [] if i.get("enable")]
        day = pcli.get("/indexerstats?startDate=" + utc_from_ts(now_ts - 86400).strftime(
            "%Y-%m-%dT%H:%M:%SZ")) or {}
        hour = None
    except Exception as e:
        out["wait"] = f"Prowlarr indexer stats not read ({str(e)[:80]})"
        return out
    st = {s.get("indexerId"): s for s in day.get("indexers") or []}
    for ix in ixs:
        f = {x.get("name"): x.get("value") for x in ix.get("fields") or []
             if str(x.get("name", "")).startswith("baseSettings.")}
        lim, unit = f.get("baseSettings.queryLimit"), f.get("baseSettings.limitsUnit") or 0
        s = st.get(ix["id"]) or {}
        if unit == 1 and lim:
            if hour is None:
                try:
                    hour = {x.get("indexerId"): x for x in (pcli.get("/indexerstats?startDate=" + utc_from_ts(
                            now_ts - 3600).strftime("%Y-%m-%dT%H:%M:%SZ")) or {}).get("indexers") or []}
                except Exception as e:
                    out["wait"] = f"Prowlarr hourly stats not read ({str(e)[:80]})"
                    return out
            s = hour.get(ix["id"]) or {}
        used = (s.get("numberOfQueries") or 0) + (s.get("numberOfRssQueries") or 0)
        q = (s.get("numberOfQueries") or 0) or 1
        row = {"name": ix.get("name"), "limit": lim, "unit": "hour" if unit == 1 else "day", "used": used,
               "share": round(used / lim, 2) if lim else None,
               "failed_share": round((s.get("numberOfFailedQueries") or 0) / q, 2),
               "counts": used_ids is None or ix.get("id") in used_ids,
               # for the page: searches sent (a failure share of nothing is "-") and grabs, limit or not
               "queries": s.get("numberOfQueries") or 0, "grabs": s.get("numberOfGrabs") or 0}
        glim = f.get("baseSettings.grabLimit")
        if isinstance(glim, int) and not isinstance(glim, bool) and glim > 0:
            grabs = s.get("numberOfGrabs") or 0
            row.update(grab_limit=glim, grabs=grabs, grab_share=round(grabs / glim, 2))
        out["indexers"].append(row)
    full = []
    for r in out["indexers"]:
        if not r["counts"]:
            continue
        if r["limit"] and r["share"] >= stop_share:
            full.append((r["share"], f"{r['name']} has used {r['used']} of its {r['limit']} queries per {r['unit']}"))
        if r.get("grab_limit") and r["grab_share"] >= stop_share:
            full.append((r["grab_share"], f"{r['name']} has used {r['grabs']} of its {r['grab_limit']} grabs per "
                                          f"{r['unit']}"))
    if full:
        out["wait"] = max(full, key=lambda x: x[0])[1]
    return out


def budget_guard(model, sw, clients=None):
    """None, or why the batch waits on Prowlarr's limits. Off with sweep.prowlarr_budget false or no Prowlarr."""
    if sw.get("prowlarr_budget") is False:
        return None
    if not hasattr(model, "_pcli"):
        # only "no Prowlarr at all" turns the guard off. A failed discovery, or a configured Prowlarr whose key is
        # missing, waits, and is tried again next batch (it was cached as "no Prowlarr" for the whole sweep)
        static = (model.c.get("connection") or {}).get("method") == "static"
        try:   # static: Prowlarr comes only from the prowlarr block, so nothing needs discovering
            pcli, why = prowlarr_client(model, {} if static else discover(model))
        except (Abort, Exception) as e:
            return f"Prowlarr not found to read its limits ({str(e)[:80]}); tried again next batch"
        if pcli is None and (model.c.get("prowlarr") or {}).get("url"):
            return f"Prowlarr's limits not read: {why}"
        model._pcli = pcli
    if not isinstance(model._pcli, Client):
        return None
    used = prowlarr_ids_used(model._pcli, clients)[0] if clients else None
    return prowlarr_budget(model._pcli, sw.get("budget_stop_share", 0.8), used_ids=used)["wait"]


# ---------------------------------------------------------------- Cloudflare cookie cache (cfcache.py; reads /stats)
# Optional. With "cloudflare": {"proxy": true} the container runs cfcache.py, a cookie cache in front of a
# FlareSolverr-compatible solver (Byparr or FlareSolverr) that Prowlarr's FlareSolverr indexer proxy points at. It
# backs a site off for 10 min (doubling, up to its max) after repeated solve failures. A sweep that keeps searching
# then only collects cooldown rejections from those indexers, and more solves hurt the IP's standing with Cloudflare,
# so the sweep waits while any site is backing off. This tool only reads its /stats: never /v1 or /cache/clear.
def cloudflare_conf(model):
    """the cloudflare block with defaults, or None when there is nothing to read: url (a cache elsewhere, e.g. a
    separate cache container) or proxy true (this container's own, on 127.0.0.1:port)"""
    bc = model.c.get("cloudflare") or {}
    url = bc.get("url") or (f"http://127.0.0.1:{int(bc.get('port') or 8191)}" if bc.get("proxy") else None)
    if not url:
        return None
    return {"url": str(url).rstrip("/"), "timeout": bc.get("timeout") or 10,
            "fail_closed": bc.get("fail_closed", True) is not False}


def cloudflare_stats(url, timeout=10):
    """GET <url>/stats -> the parsed snapshot. Raises on anything that is not the Cloudflare cache's stats shape."""
    req = urllib.request.Request(url.rstrip("/") + "/stats", headers={"Accept": "application/json"})
    _NoUrlLogin().http_request(req)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(2_000_000)
    st = json.loads(raw)
    if not isinstance(st, dict) or not isinstance(st.get("counters"), dict) or not isinstance(st.get("hosts"), dict):
        raise ValueError("not Cloudflare cache /stats (no counters/hosts)")
    return st


def cloudflare_summary(st):
    """the Cloudflare cache's /stats -> hit rate, the sites backing off or bypassing the cache, and its error counters"""
    c = {k: v for k, v in st["counters"].items() if isinstance(v, (int, float))}
    backoff, bypass, failing = [], [], []
    for host, h in sorted(st["hosts"].items()):
        if not isinstance(h, dict):
            continue
        if isinstance(h.get("cooldown_minutes_left"), (int, float)) and h["cooldown_minutes_left"] > 0:
            backoff.append({"host": host, "minutes_left": h["cooldown_minutes_left"]})
        if isinstance(h.get("cache_bypassed_hours_left"), (int, float)) and h["cache_bypassed_hours_left"] > 0:
            bypass.append({"host": host, "hours_left": h["cache_bypassed_hours_left"]})
        if isinstance(h.get("consecutive_failures"), int) and h["consecutive_failures"] > 0:
            failing.append({"host": host, "failures": h["consecutive_failures"]})
    hr = st.get("cache_hit_rate")
    return {"version": st.get("version"), "uptime_minutes": st.get("uptime_minutes"),
            "hit_rate": hr if isinstance(hr, (int, float)) else None, "hosts": len(st["hosts"]),
            "counters": {k: c.get(k, 0) for k in ("requests", "cache_hits", "solves", "solve_failures", "coalesced",
                                                  "cooldown_rejections", "solver_unreachable", "fresh_rejects")},
            "backoff": backoff, "bypassed": bypass, "failing": failing}


def cloudflare_findings(s):
    """fleet findings from cloudflare_summary: never danger (solver trouble costs searches, not files)"""
    F = []
    for b in s["backoff"]:
        F.append(finding("warn", "cloudflare-backoff", f"{b['host']} is backing off for {b['minutes_left']:g} more min "
                         "after repeated Cloudflare solve failures; the sweep waits", "Wait; if it keeps coming back, "
                         "test the indexer in Prowlarr"))
    for b in s["bypassed"]:
        F.append(finding("info", "cloudflare-bypass", f"{b['host']}: Cloudflare rejects replayed cookies, so every request "
                         f"is solved fresh for {b['hours_left']:g} h more"))
    c = s["counters"]
    if c["solver_unreachable"]:
        F.append(finding("warn", "cloudflare-unreachable", f"the Cloudflare cache could not reach the solver {c['solver_unreachable']} "
                         "time(s) since it started", "Check the solver container (Byparr or FlareSolverr) and "
                         "cloudflare.solver_url"))
    if c["solve_failures"]:
        F.append(finding("info", "cloudflare-solve-failures", f"{c['solve_failures']} of {c['solves']} solve(s) failed "
                         "since the cache started"))
    return F


def cloudflare_check(model, sw):
    """{guard: "cloudflare", state, detail, summary} or None with no cloudflare block. state "wait" while a site backs
    off, and (fail_closed, the default) when /stats can't be read; sweep.cloudflare_guard false makes it "n/a"."""
    bc = cloudflare_conf(model)
    if bc is None:
        return None
    if sw.get("cloudflare_guard") is False:
        return {"guard": "cloudflare", "state": "n/a", "detail": "sweep.cloudflare_guard is false", "summary": None}
    try:
        s = cloudflare_summary(cloudflare_stats(bc["url"], bc["timeout"]))
    except Exception as e:
        why = f"cannot read the Cloudflare cache's stats at {without_url_logins(bc['url'])} ({str(e)[:80]})"
        return {"guard": "cloudflare", "state": "wait" if bc["fail_closed"] else "ok",
                "detail": why if bc["fail_closed"] else why + "; cloudflare.fail_closed is false, so the sweep goes on",
                "summary": None}
    if s["backoff"]:
        b = max(s["backoff"], key=lambda x: x["minutes_left"])
        more = f" and {len(s['backoff']) - 1} more site(s)" if len(s["backoff"]) > 1 else ""
        return {"guard": "cloudflare", "state": "wait", "summary": s,
                "detail": f"the Cloudflare cache is backing off {b['host']}{more} ({b['minutes_left']:g} min left)"}
    # 1.1.3: no rate yet (nothing asked since the cache started): the words end there, never "cookie hit rate" alone
    hr = "" if s["hit_rate"] is None else f"; cookie hit rate {s['hit_rate'] * 100:.0f}%"
    return {"guard": "cloudflare", "state": "ok", "summary": s, "detail": f"no site backing off{hr}"}


def cloudflare_guard(model, sw):
    """None, or why the batch waits on Cloudflare backoffs. Off with no cloudflare block or sweep.cloudflare_guard
    false."""
    g = cloudflare_check(model, sw)
    return g["detail"] if g and g["state"] == "wait" else None


# ---------------------------------------------------------------- near misses
_REASON_NUMBER_RX = re.compile(r"(?<![\w.-])[-+]?\d(?:[\d.,:/]*\d)?(?=\W|\Z|[KMGT]i?B\b)")


def rejection_kind(reason):
    """1.3.0 (F5-5): an app's rejection without its numbers, so "Custom Format score: 3000" and "...: 3001" count as one reason.
    A number that is part of a word stays (1080p, x265)"""
    return _REASON_NUMBER_RX.sub("…", str(reason))


def note_near_misses(store, key, rels, model, rank_min):
    """keep the best releases at or above the minimum rank that the arr rejected, and why. None this time: an older search's
    are taken out"""
    near = []
    for x in rels:
        if x.get("approved") is True or release_rank(model, x.get("title") or "") < rank_min:
            continue
        near.append({"title": x.get("title"), "score": x.get("customFormatScore"),
                     "rejections": [str(r)[:120] for r in x.get("rejections") or []][:4]})
    near.sort(key=lambda x: -(x["score"] or 0))
    if near:
        c = collections.Counter(k for x in near for k in dict.fromkeys(rejection_kind(r) for r in x["rejections"]))
        store[key] = {"at": now().isoformat(timespec="seconds"), "top": near[:5], "reasons": c.most_common(8)}
    else:
        store.pop(key, None)
    return near


SAME_RELEASE_WORDS = "the best release is the one its file came from"


def file_came_from(model, r):
    """1.3.0 (opt-1002): the release that this target's file (every file of its season) was grabbed as, by the grab history's row
    for exactly that file's id. "" when a file has no such row, or they came from several: then nothing is known; nor for a
    missing episode, which that release may still hold"""
    ids = {i for i in r.get("season_files") or r.get("file_ids") or () if _plain_int(i)} if r.get("lane") != "missing" else ()
    rows = provenance_index(load_provenance(model).get(r.get("instance"))).get(str(r["id"])) or [] if ids else []
    names = {e[3]: str(e[6]).strip().casefold() for e in sorted(rows, key=lambda e: e[0] or 0) if e[3] in ids and e[6]}
    return names[min(ids)] if set(names) == ids and len(set(names.values())) == 1 else ""


def search_min_tier(model, cli, app, r, min_tier, near=None):
    """interactive search (read-only) and grab the best approved release only if it reaches min_tier"""
    rank_min = model.d["x265_tiers"][min_tier]["rank"]
    q = f"/release?movieId={r['id']}" if app == "radarr" else f"/release?seriesId={r['id']}&seasonNumber={r['season']}"
    allr = release_search(cli, q, r)
    if near is not None:
        note_near_misses(near, target_key(r), allr, model, rank_min)
    # "approved", not "not rejected": a release with only temporary rejections (delay profile, pending, queue full)
    # has rejected=false and approved=false, and grabbing it by hand overrides what the arr is waiting for
    rels = [x for x in allr if x.get("approved") is True]
    # ties: the arr's own order (releaseWeight is the position in its prioritized list; lower is preferred)
    rels.sort(key=lambda x: (-(x.get("customFormatScore") or 0), x.get("releaseWeight", 10 ** 9)))
    has = file_came_from(model, r) if rels else ""
    for x in rels:
        if release_rank(model, x.get("title") or "") >= rank_min:
            if has and str(x.get("title")).strip().casefold() == has:
                r["same"] = True                        # the best one is what it has: a lower one would be a step down
                return None
            cli.post("/release", {"guid": x["guid"], "indexerId": x["indexerId"]})
            return x.get("title")
    return None


def probe_target(model, cli, app, r, near):
    """GET /release (an interactive search: indexer load, no grab): the best approved release and whether it beats
    the current file"""
    model = library_model(model, r.get("instance"))          # the library's own rank moves (rank-moves.json schema 2)
    q = f"/release?movieId={r['id']}" if app == "radarr" else f"/release?seriesId={r['id']}&seasonNumber={r['season']}"
    allr = release_search(cli, q, r)
    note_near_misses(near, target_key(r), allr, model, 0)
    ok = sorted((x for x in allr if x.get("approved") is True),
                key=lambda x: (-(x.get("customFormatScore") or 0), x.get("releaseWeight", 10 ** 9)))
    if not ok:
        return {"found": len(allr), "approved": 0, "best": None, "beats": False}
    b = ok[0]
    rk = release_rank(model, b.get("title") or "")
    tier = next((k for k, t in model.d["x265_tiers"].items() if t["rank"] == rk), None) if rk > 0 else None
    cur = r.get("score")
    beats = r["lane"] == "missing" or cur is None or (b.get("customFormatScore") or 0) > cur
    return {"found": len(allr), "approved": len(ok), "best": b.get("title"), "score": b.get("customFormatScore"),
            "tier": tier, "beats": beats}


def load_sweep_state(path, dry_run=False):
    """{"instance:id:season": unix time searched}. An older state format was a list: a list of keys is converted
    (dated by the file's time), any other list is moved aside and the sweep starts fresh (a dry run only reads: it
    moves nothing). A file that can't be read, or a shape no version wrote, stops the sweep: it holds the day's
    search count and what was searched recently, and starting from nothing would search everything again past
    max_searches_per_day."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as fh:
            raw = json.load(fh)
    except (OSError, ValueError) as e:
        die(f"{path} can't be read ({e}): the sweep can't tell what it searched today, so it searches nothing. "
            "Fix its permissions, or move it aside to start the upgrade search afresh.")
    if isinstance(raw, dict) and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                     for v in raw.values()):
        return raw
    if isinstance(raw, list) and raw and all(isinstance(x, str) and x.count(":") == 2 for x in raw):
        t = os.path.getmtime(path)
        print(f"  note: converted {len(raw)} entries of the old sweep state ({path})")
        return {x: t for x in raw}
    if not isinstance(raw, list):
        die(f"{path} is not in a shape this version wrote ({type(raw).__name__}): the sweep searches nothing. "
            "Move it aside to start the upgrade search afresh.")
    if dry_run:
        print(f"  note: {path} is in an older format (a list); a sweep with --apply moves it aside")
        return {}
    aside = path[:-5] + f".old-{now():%Y%m%d-%H%M%S}.json"
    os.replace(path, aside)
    print(f"  note: {path} was in an older format ({type(raw).__name__}); moved to {aside}, starting fresh")
    return {}


def proc_start(pid):
    """the process's start time in clock ticks (Linux), so a lock left by a stopped container is not mistaken for a
    live sweep when a new process gets the same pid; None where /proc is missing"""
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def lock_alive(held):
    """held: [pid] or [pid, start] from sweep.lock. Fails toward "alive": a process of another user (EPERM) is
    alive, and a start time missing on either side (no /proc now, or none recorded) can't prove a reused pid."""
    try:
        os.kill(int(held[0]), 0)
    except PermissionError:
        pass                                    # it exists; we may not signal it
    except (OSError, ValueError, OverflowError):
        return False
    if len(held) < 2 or not str(held[1] or "").strip() or str(held[1]).strip() == "None":
        return True
    now_start = proc_start(held[0])
    return now_start is None or now_start == str(held[1]).strip()


def sweep_lock_holder(model):
    """the pid in sweep.lock when a sweep (or a snooze, probe) holds it, else None; "?" when it is held but the pid
    can't be read"""
    return lock_holder(state_path(model, "sweep.lock"))


def _flock_path(lock):
    return lock + ".flock"


def lock_holder(lock):
    """who holds the sweep lock at path `lock` -> pid string, "?" or None. The exclusion is an flock on lock.flock
    (the kernel drops it when the holder dies, so a crash leaves nothing stale); sweep.lock is only the pid file
    readers show. A pid file with nobody on the flock still counts while its pid is alive (a run of an older
    version), and an empty or unreadable one counts for a minute (its writer may be between create and write)."""
    fl = _flock_path(lock)
    if os.path.exists(fl):
        try:
            import fcntl
            with open(fl, "a") as fh:
                try:
                    fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except OSError:                         # an exclusive holder: someone holds the lock
                    try:
                        with open(lock) as pf:
                            held = pf.read().split()
                    except OSError:
                        held = []
                    return held[0] if held else "?"
        except (ImportError, OSError):
            pass
    if not os.path.exists(lock):
        return None
    try:
        with open(lock) as fh:
            held = fh.read().split()
    except OSError:
        held = []
    if not held:
        try:
            return "?" if time.time() - os.path.getmtime(lock) < 60 else None
        except OSError:
            return None
    return held[0] if lock_alive(held) else None


class SweepLockHandle:
    def __init__(self, lock, fh):
        self.lock, self.fh, self.pid = lock, fh, str(os.getpid())

    def release(self):
        """remove the pid file only when it still names this process, then drop the flock"""
        if self.fh is None:
            return
        try:
            with open(self.lock) as pf:
                if pf.read().split()[:1] == [self.pid]:
                    os.remove(self.lock)
        except (OSError, IndexError):
            pass
        try:
            self.fh.close()
        finally:
            self.fh = None


def take_sweep_lock(lock, busy, wait=1.0):
    """-> a SweepLockHandle (call .release() in a finally). The exclusion is an exclusive flock on lock.flock, taken
    without blocking (retried for `wait` seconds, as a reader holds a shared lock for a moment); the pid file
    sweep.lock is then written whole (temp + rename), so a reader never sees it half written. A pid file left by a
    process that is still alive (an older version, which used the file alone) also stops here with busy(held)."""
    import fcntl
    os.makedirs(os.path.dirname(lock) or ".", exist_ok=True)
    fh = open(_flock_path(lock), "a")
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= deadline:
                fh.close()
                try:
                    with open(lock) as pf:
                        held = pf.read().split()
                except OSError:
                    held = []
                die(busy(held or ["?"]))
            time.sleep(0.05)
    try:
        try:
            with open(lock) as pf:
                held = pf.read().split()
        except OSError:
            held = []
        if held and lock_alive(held):                   # a live run that holds the pid file but not the flock
            die(busy(held))
        tmp = f"{lock}.tmp{os.getpid()}"
        with open(tmp, "w") as pf:
            pf.write(f"{os.getpid()} {proc_start(os.getpid()) or ''}".strip())
        os.replace(tmp, lock)
    except BaseException:
        fh.close()
        raise
    return SweepLockHandle(lock, fh)


# ---------------------------------------------------------------- Skip, Stop skipping, Allow while the search runs
# The running search keeps sweep-meta.json in memory and writes it after each search, so a change pressed on the page
# meanwhile goes into this file, one line each; the search takes them in before each search and every few seconds while
# it waits. This tool's own state: no arr call.
SWEEP_INBOX_FILE = "sweep-inbox.jsonl"


class SweepBusy(Exception):
    """a search (or a probe) holds the sweep lock"""


GONE_KEEP_DAYS = 30


def gone_row_kept(m, now_ts):
    """whether a title's row in sweep-meta.json stays when its library no longer lists it: the owner's Skip or Allow, a rest, a
    round of own_score, a search still waited for, or one the limits may count"""
    return not isinstance(m, dict) or any(m.get(k) for k in ("manual", "was_skipped", "own_rest", "allow", "own", "loop_rest",
                                                             "fix_rest", "pending")) or any(
        isinstance(m.get(k), (int, float)) and m[k] >= now_ts - GONE_KEEP_DAYS * 86400 for k in ("last", "hot_last"))


def drop_unlisted(model, n, items, rep, now_ts=None):
    """1.3.0 (S11-6), from the audit: what this tool still keeps of titles that library n, which just answered, no longer lists:
    their imports in the grab history's cache, their rows in sweep-meta.json (not gone_row_kept) and their posters (not
    touched for GONE_KEEP_DAYS). An empty list drops nothing, nor does an id above the highest listed one: that title came
    after the list was read. A side job: it never stops the audit"""
    now_ts, ids = now_ts or time.time(), {i.get("id") for i in items or () if isinstance(i, dict) and _plain_int(i.get("id"))}

    def gone(i):
        return _plain_int(i) and i not in ids and i < max(ids)
    if not ids:
        return
    done = []
    try:
        with prov_lock(model, alone=True) as mine:      # a read of the history now: its rows go first, these wait for the next audit
            caches = load_provenance(model) if mine else {}
            imps = (caches.get(n) or {}).get("imports") if isinstance(caches.get(n), dict) else None
            old = [k for k, v in imps.items() if isinstance(v, list) and v and gone(v[0])] if isinstance(imps, dict) else []
            if old:
                for k in old:
                    del imps[k]
                write_json_atomic(state_path(model, PROV_FILE), {"schema": 1, "instances": caches})
                done.append(plural_n(len(old), "import"))
        k = _drop_unlisted_rows(model, n, gone, now_ts)
        if k:
            done.append(plural_n(k, "row") + " of the upgrade search")
        k, folder = 0, os.path.join(model.state_dir, "posters", str(n))             # POSTER_DIR
        for f in os.listdir(folder) if os.path.isdir(folder) and not os.path.islink(folder) else []:
            m = re.fullmatch(r"(\d{1,10})\.(?:jpg|miss)", f)
            if m and gone(int(m.group(1))) and os.path.getmtime(os.path.join(folder, f)) < now_ts - GONE_KEEP_DAYS * 86400:
                os.remove(os.path.join(folder, f))
                k += 1
        if k:
            done.append(plural_n(k, "poster"))
    except (Abort, Exception) as e:                     # noqa: BLE001
        rep.append(f"- what is kept of removed titles was not cleared: {redact(str(e))[:100]}")
    if done:
        rep.append(f"- cleared from this tool's own state, for titles no longer in the library: {', '.join(done)}")


def _drop_unlisted_rows(model, n, gone, now_ts):
    """drop_unlisted's part in sweep-meta.json, under the search's lock, or through its inbox while it runs -> how many rows"""
    def busy(_held):
        raise SweepBusy()

    def old(meta):
        return [k for k, v in meta.items() if k.startswith(n + ":") and k.split(":")[1].isdigit() and gone(int(k.split(":")[1]))
                and not gone_row_kept(v, now_ts)]
    if not old(read_json_quiet(state_path(model, "sweep-meta.json")) or {}):
        return 0
    try:
        handle = take_sweep_lock(state_path(model, "sweep.lock"), busy)
    except SweepBusy:
        keys, fh = old(load_meta(model)), _sweep_inbox(model)
        try:
            if keys and not any(ch.get("gone") for ch in _inbox_changes(fh)):
                _inbox_add(fh, {"key": "", "gone": keys})
        finally:
            fh.close()
        return len(keys)
    try:
        meta = load_meta(model)
        take_sweep_inbox(model, meta)
        keys = old(meta)
        for k in keys:
            del meta[k]
        save_meta(model, meta)
        return len(keys)
    finally:
        handle.release()


def sweep_change_apply(meta, ch):
    """one change of sweep-meta.json: {"key", "set": {...}, "drop": [...]} or {"key", "remove": true}. "wake": true
    also ends the rest of the season's missing episodes (Stop skipping), "wake_own" one of own_score's rounds"""
    if ch.get("gone"):                                  # drop_unlisted: looked at again, a press may have come since
        for k in [k for k in ch["gone"] if k in meta and not gone_row_kept(meta[k], time.time())]:
            del meta[k]
        return
    own = meta.get(ch["key"] + SWEEP_MISSING_KEY)
    if ch.get("wake") and isinstance(own, dict):
        own.update(next=0, streak=0, pending=None)
    if ch.get("remove"):
        meta.pop(ch["key"], None)
        return
    m = meta.get(ch["key"]) if isinstance(meta.get(ch["key"]), dict) else {}
    m.update(ch.get("set") or {})
    for k in ch.get("drop") or []:
        m.pop(k, None)
    if ch.get("wake_own") and isinstance(m.get("own"), dict):
        m["own"].update(next=0, rounds=0)
    meta[ch["key"]] = m


def _sweep_inbox(model):
    """the inbox, opened and locked (close it to let go); its lines are read and emptied under this lock only"""
    import fcntl
    fh = open(state_path(model, SWEEP_INBOX_FILE), "a+", encoding="utf-8")
    fcntl.flock(fh, fcntl.LOCK_EX)
    fh.seek(0)
    return fh


def _inbox_changes(fh):
    out = []
    for line in fh:
        try:
            ch = json.loads(line)
        except ValueError:                              # cut short by a crash: it was never answered "ok"
            continue
        if isinstance(ch, dict) and isinstance(ch.get("key"), str):
            out.append(ch)
    return out


def _inbox_add(fh, ch):
    """one change as a line of its own, on the disk, or (a full disk) the inbox as it was and the error: a press that is
    told it failed is never taken in, and half a line never swallows the next press"""
    fd = fh.fileno()
    size = os.fstat(fd).st_size
    row = json.dumps(ch).encode("utf-8") + b"\n"
    if size and os.pread(fd, 1, size - 1) != b"\n":
        row = b"\n" + row
    try:
        while row:
            row = row[os.write(fd, row):]
        os.fsync(fd)
    except OSError:
        os.ftruncate(fd, size)
        raise


def take_sweep_inbox(model, meta):
    """the changes pressed while a search ran -> into meta, saved before the inbox is emptied (a crash between the two
    applies them again: the same result). Only for the holder of the sweep lock. -> how many"""
    path = state_path(model, SWEEP_INBOX_FILE)
    try:
        if not os.path.getsize(path):
            return 0
    except OSError:
        return 0
    fh = _sweep_inbox(model)
    try:
        got = _inbox_changes(fh)
        for ch in got:
            sweep_change_apply(meta, ch)
        save_meta(model, meta)
        fh.truncate(0)
        return len(got)
    finally:
        fh.close()


def sweep_meta_change(model, key, jpath, decide):
    """one change of sweep-meta.json by the owner (Skip, Stop skipping, Allow, Hold again), journaled attempt, then ok
    or error. decide(meta) -> (change, what, message), or it refuses. While a search holds the lock the change goes to
    its inbox. -> the message"""
    def busy(_held):
        raise SweepBusy()
    j = Journal(jpath)

    def journaled(what, write):
        j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="attempt", what=what)
        try:
            write()
        except OSError as e:
            j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="error", what=what, error=str(e)[:200])
            die(f"could not save the sweep's state: {e}")
        j.write("sweep", "STATE", f"sweep-meta.json {key}", None, phase="ok", what=what)
    lock = state_path(model, "sweep.lock")
    try:
        handle = take_sweep_lock(lock, busy)
    except SweepBusy:
        fh = _sweep_inbox(model)
        try:
            meta = load_meta(model)
            for ch in _inbox_changes(fh):
                sweep_change_apply(meta, ch)
            ch, what, msg = decide(meta)

            journaled(what, lambda: _inbox_add(fh, ch))
        finally:
            fh.close()
        try:                                            # the search ended meanwhile: nobody else would take it in
            handle = take_sweep_lock(lock, busy, wait=0)
        except SweepBusy:
            return msg + ". The upgrade search is running: it takes this in before its next search"
        try:
            take_sweep_inbox(model, load_meta(model))
        finally:
            handle.release()
        return msg
    try:                                                # no sweep starts meanwhile
        meta = load_meta(model)
        take_sweep_inbox(model, meta)
        ch, what, msg = decide(meta)
        sweep_change_apply(meta, ch)
        journaled(what, lambda: save_meta(model, meta))
    finally:
        handle.release()
    return msg


def owner_skips(meta, r, now_ts=None):
    """why a target already on this run's list isn't searched after all: the owner skipped it, or ended its allow,
    since the list was made; else "" """
    now_ts = now_ts or time.time()
    m = meta.get(season_key(r)) if isinstance(meta.get(season_key(r)), dict) else {}
    if series_skip(meta, r, now_ts) or rebuilt_skip(meta, r, now_ts) or (m.get("manual") and (m.get("next") or 0) > now_ts):
        return "you skipped it"
    if r.get("allowed") and sweep_allow_of(m) is None:
        return "you ended its allow"
    return ""


def nap(seconds, stop):
    """sleep, but wake within 5 s of a stop file (docker stop gives the sweep 60 s, a pause is 15 minutes)"""
    left = seconds
    while left > 0 and not os.path.exists(stop):
        time.sleep(min(5, left))
        left -= 5


def naming_blocked(model, clients, sw):
    """Sonarr libraries whose upgrade lanes wait for the naming fix (sweep.tv_requires_naming_fix)"""
    tv_ok = {}
    for n, (cli, app, ver) in clients.items():
        if app == "sonarr" and not model.protected(n):
            cur = _safe_get(cli, "/config/naming", {}) or {}
            tv_ok[n] = "VideoCodec" in (cur.get("standardEpisodeFormat") or "") and \
                "Release Group" in (cur.get("standardEpisodeFormat") or "")
    return {n for n, ok in tv_ok.items() if not ok} if sw.get("tv_requires_naming_fix") else set()


def loop_events(chain):
    """how often a title's import chain (upgrade-report's) went wrong: each import that scored lower than the file
    it replaced, and each that brought back a copy it had before (A, B, then A again: a swap)"""
    ev, seen = 0, []
    for c in chain or []:
        if not isinstance(c, dict):
            continue
        rel = str(c.get("release") or "")
        key = (_parse_ctx(rel).get("group") or rel).lower() if rel else ""
        if c.get("change") == "down":
            ev += 1
        elif key and key in seen[:-1]:
            ev += 1
        if key:
            seen.append(key)
    return ev


def rest_looping(model, meta, now_ts):
    """the upgrade search's rest for a looping title (1.0.7): a title the last upgrade report flagged with
    LOOP_REST_AFTER or more downgrades or swaps sleeps LOOP_REST_DAYS from its last import, through the same
    sweep-meta.json skip as an empty search (Stop skipping wakes it; the same loop never puts it back to sleep, a new
    import that goes wrong does). The owner's own Skip stands. Reads upgrades.json; writes nothing itself (the
    sweep saves meta). -> the keys put to rest"""
    try:
        with open(state_path(model, "upgrades.json")) as fh:
            up = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    for n, v in ((up or {}).get("instances") or {}).items() if isinstance(up, dict) else []:
        for it in (v or {}).get("flagged") or [] if isinstance(v, dict) else []:
            if not isinstance(it, dict) or not isinstance(it.get("item"), int) or isinstance(it.get("item"), bool):
                continue
            chain = it.get("chain") if isinstance(it.get("chain"), list) else []
            ev = loop_events(chain)
            if ev < LOOP_REST_AFTER:
                continue
            last = max((str(c.get("date") or "") for c in chain if isinstance(c, dict)), default="")
            t0 = _iso_ts(last)
            if not t0 or t0 + LOOP_REST_DAYS * 86400 <= now_ts:
                continue
            sn = it.get("season")
            key = f"{n}:{it['item']}:{'' if sn is None else sn}"
            m = meta.get(key) if isinstance(meta.get(key), dict) else {}
            if m.get("manual") or m.get("loop_at") == last:
                continue
            m["next"] = max(m.get("next") or 0, int(t0 + LOOP_REST_DAYS * 86400))
            m["loop_rest"] = f"{ev} downgrades or swaps"
            m["loop_at"] = last
            meta[key] = m
            out.append(key)
    return out


def sweep_allow_of(m):
    """the owner's allow in one sweep-meta.json entry: {"guards": [...], "fp": ..., "at": ...}, or None when it has
    none or it isn't one this code wrote (a guard outside SWEEP_ALLOW_GUARDS, a malformed fingerprint: never lifts)"""
    a = (m or {}).get("allow") if isinstance(m, dict) else None
    if not isinstance(a, dict) or not isinstance(a.get("fp"), str) or not isinstance(a.get("guards"), list):
        return None
    gs = [g for g in a["guards"] if g in SWEEP_ALLOW_GUARDS]
    if not gs or len(gs) != len(a["guards"]) or not SWEEP_ALLOW_KEY_RX.match(f"{a['fp']}-{'.'.join(gs)}"):
        return None
    return a


def sweep_allow_apply(r, m):
    """a held row (r["guard"]) after the owner's allow in its sweep-meta.json entry m: the guards the allow names are
    lifted while the row's files are the ones it was made for (files_fp); the first guard left holds it. An allow
    whose files changed is dropped from m (the apply run saves it; the new files are guarded again). -> True when a
    guard still holds the row (r["guard"], r["guard_why"] name it), False when the allow released it (r["allowed"])"""
    a = sweep_allow_of(m)
    if a is None:
        if isinstance(m, dict) and "allow" in m:
            m.pop("allow", None)                     # malformed: never lifts, and never kept
        return True
    if a["fp"] != r.get("files_fp"):
        m.pop("allow", None)                         # its files changed: a new hand-pick is protected again
        r["allow_dropped"] = True
        return True
    holds = [h for h in r.get("holds") or [[r["guard"], r.get("guard_why")]] if isinstance(h, (list, tuple))]
    left = [h for h in holds if h[0] not in a["guards"]]
    if left:
        r["guard"], r["guard_why"] = left[0][0], left[0][1]
        return True
    r["allowed"] = list(a["guards"])
    r.pop("guard", None)
    r.pop("guard_why", None)
    return False


def retries_spent_words(sw):
    return (f"released lately; today's {recent_retry_conf(sw)['max_per_day']} retries "
            "(sweep.recent_release_retry.max_per_day) are spent")


def hold_lossless(model, clients, rows, items=None):
    """1.2.7 (C8-1): each row of a movie that waits to move to its Lossless copy is held (plan_skip says so), in every lane:
    until Apply has moved it, its profile still lets a smaller x265 release take its lossless sound. A library that can't
    be read for it holds every row. 1.3.1: so is one that waits to leave its copy.
    items: only these movies of a library ({library: [movie]}), else all of them.
    1.2.8: so is a title on the Keep list whose move there is held (keep_held_ids)"""
    mark_rebuilt(model, rows)
    for n in {r["instance"] for r in rows}:
        cli, app = clients[n][:2]
        try:
            built = {}
            ids, why = {**lossless_waiting_ids(model, n, cli, app, (items or {}).get(n), built),
                        **keep_held_ids(model, n, cli, app, (items or {}).get(n), built)}, ""
        except Abort:
            raise
        except Exception as e:                          # noqa: BLE001  not known: nothing of it is searched
            ids, why = None, f"whether it waits to move to a Lossless or Keep copy couldn't be read ({redact(str(e))[:80]})"
        for r in rows:
            if r["instance"] == n and (ids is None or r["id"] in ids):
                r["to_lossless"] = why or ids[r["id"]]
    return rows


def lossless_now(model, n, cli, app, r, built=None):
    """"" unless this movie waits to move to its Lossless copy, or to leave it, now: asked right before its search, since a
    file can be read by Radarr, or a movie put in another profile, after the run's list was made"""
    if app != "radarr" or model.protected(n) or model.inst(n).get("mode") != "tiered":
        return ""
    try:
        it = cli.get(f"/movie/{int(r['id'])}")
        if not isinstance(it, dict) or it.get("id") != r["id"] or not it.get("qualityProfileId"):
            raise RuntimeError("the answer isn't that movie")
        return lossless_waiting_ids(model, n, cli, app, [it], built).get(it["id"], "")
    except Abort:
        raise
    except Exception as e:                              # noqa: BLE001
        return f"it can't be read again ({redact(str(e))[:80]})"


def turn_after(rest, last, sw, now_ts):
    """1.3.0 (F6-3): when a target that rests until `rest` (0: it doesn't) can be searched again: recheck_days after its last
    search at the earliest, also once its rest is over or Stop skipping was pressed. 0: now"""
    turn = max(rest or 0, last + sw.get("recheck_days", 30) * 86400 if last else 0)
    return turn if turn > now_ts else 0


def plan_skip(r, meta, state, recent, blocked, sw, now_ts):
    """why the sweep doesn't search this target now, or "" """
    if r.get("to_lossless"):                    # before the guards: Allow an upgrade… doesn't let it go
        return r["to_lossless"]
    k = target_key(r)
    m = meta.get(k) if isinstance(meta.get(k), dict) else {}
    if r.get("guard") and sweep_allow_apply(r, m):   # 1.1.1: a guard holds it (hold_reasons): never searched
        return "held: " + (r.get("guard_why") or SWEEP_GUARD_WORDS.get(r["guard"], r["guard"]))
    if r["instance"] in blocked and r["lane"] != "missing":
        return "naming fix not applied"         # cutoff unmet and the fix lanes go by the same unknown scores
    why = series_skip(meta, r, now_ts) or rebuilt_skip(meta, r, now_ts)    # a whole series skipped on its page wins over its seasons
    if why:
        return why
    rest = m
    if r.get("by_episode"):                     # what rests or skips the season rests its missing episodes too
        s = meta.get(season_key(r))
        if isinstance(s, dict) and (s.get("next") or 0) > now_ts and (
                s.get("manual") or s["next"] > (m.get("next") or 0)):
            rest = s
    m, own = rest, m
    if (m.get("next") or 0) > now_ts and m.get("manual"):
        nd = datetime.datetime.fromtimestamp(min(m["next"], 4102444800))
        again = 0 if r.get("by_episode") else turn_after(0, last_searched(r, state), sw, now_ts)
        ad = datetime.datetime.fromtimestamp(again)
        return ("skipped by you, until you press Stop skipping" if m["next"] >= SNOOZE_FOREVER else
                f"skipped by you until {nd:%b} {nd.day}") + (
                    f"; searched in the last {sw.get('recheck_days', 30)} days, so not before {ad:%b} {ad.day} either"
                    if again > (0 if m["next"] >= SNOOZE_FOREVER else m["next"]) else "")
    turn = turn_after(m.get("next"), 0 if r.get("by_episode") else last_searched(r, state), sw, now_ts)     # the later of the two
    if (m.get("next") or 0) > now_ts and m.get("loop_rest"):
        nd = datetime.datetime.fromtimestamp(turn)
        return f"rested until {nd:%b} {nd.day}: it looped ({m['loop_rest']}); pick a release yourself if you care"
    if (m.get("next") or 0) > now_ts:
        nd = datetime.datetime.fromtimestamp(turn)
        return f"resting until {nd:%b} {nd.day} ({m.get('streak')} empty searches)"
    last = last_searched(r, state)
    if r.get("by_episode"):
        why = episode_turn(r, own, meta, state, sw, now_ts)
        if why:
            return why
    elif last >= now_ts - sw.get("recheck_days", 30) * 86400:
        hot = recent_retry_due(r, last, sw, now_ts)
        if not hot:
            return f"searched in the last {sw.get('recheck_days', 30)} days"
        if hot_retries_today(meta, now_ts) >= recent_retry_conf(sw)["max_per_day"]:
            return retries_spent_words(sw)
        r["hot"] = hot
    if recent and (r["instance"], r["id"], r["season"]) in recent:
        return f"grabbed in the last {sw.get('skip_recent_grab_days', 3)} days"
    return ""


def seerr_approved(model, now_ts=None):
    """approved, still-open Seerr requests -> {("movie", tmdb), ("tv", tvdb), ("tvtmdb", tmdb)}; None when Seerr isn't
    configured or can't be read (the order then stays as it is: this only changes order, never what is searched)"""
    conf = model.c.get("seerr")
    if not conf:
        return None
    try:
        sc = SideClient("Seerr", conf, header="X-Api-Key")
        reqs = seerr_requests(sc, conf.get("days") or 60, now_ts)
    except Exception as e:
        print(f"  note: Seerr not read ({redact(str(e))[:80]}); requested titles are not moved up")
        return None
    out = set()
    for r in reqs:
        if r.get("status") != 2:                       # approved only: pending ones wait for the owner
            continue
        media = r.get("media") or {}
        if (r.get("type") or media.get("mediaType")) == "movie":
            if media.get("tmdbId"):
                out.add(("movie", media["tmdbId"]))
        else:
            if media.get("tvdbId"):
                out.add(("tv", media["tvdbId"]))
            if media.get("tmdbId"):
                out.add(("tvtmdb", media["tmdbId"]))
    return out


def requested_first(rows, req):
    """stable: rows of approved Seerr requests first, each marked "requested" """
    if not req:
        return rows

    def hit(r):
        if r.get("app") == "radarr":
            ok = ("movie", r.get("tmdb")) in req
        else:
            ok = ("tv", r.get("tvdb")) in req or ("tvtmdb", r.get("tmdb")) in req
        if ok:
            r["requested"] = True
        return 0 if ok else 1
    return sorted(rows, key=hit)


def until_gives_way(rows, lanes):
    """1.2.9 (backlog 136): a file at its profile's until score but under the quality its profile wants is still upgraded
    by Radarr/Sonarr, so the until score's hold gives its place to the cutoff lane's row of the same title (season): that
    row has its own guards, its own daily limit and the same rests. Only while the cutoff lane is on, for a row whose
    file was seen (its guards could look), and in a season when every file under the wanted quality ("under") is one of
    the held row's own: another one was no target of it, and the search would look for its episode too. That row's guards
    keep HDR and lossless sound where the owner holds them (SWEEP_HOLDS). -> (the rows left, the season keys that gave
    way: their missing episodes are still searched one by one)"""
    under = {season_key(r): set(r["file_ids"] if r.get("app") == "radarr" else r.get("under") or ()) for r in rows
             if r["lane"] == "cutoff" and r.get("file_ids")} if lanes.get("cutoff") != 0 else {}
    gone = {season_key(r) for r in rows if r.get("guard") == "until" and r["lane"] in ("x264", "cf_score")
            and lanes.get(r["lane"]) != 0 and under.get(season_key(r))
            and under[season_key(r)] <= set(r.get("files") or r.get("file_ids") or ())}
    return [r for r in rows if not (r.get("guard") == "until" and r["lane"] != "cutoff" and season_key(r) in gone)], gone


def sweep_plan(model, clients, sw, meta, state, recent=None, now_ts=None, include_off=False, listed=None,
               file_only=None):
    """-> {lane: [rows]} in rank order, each row with "skip" (why it isn't searched now) or "". A title is in one
    lane only (the first of LANE_ORDER: x264, cf_score, cutoff, missing, own_score, then the fix lanes language, hdr,
    badfile; but until_gives_way); one that own_score's own rules hold doesn't keep its place from the fix lanes, nor does one the owner's
    holds keep (SWEEP_HOLDS: listed once, and the fix lanes still see its file). But a season a guard holds keeps its row in the missing lane, for its missing episodes alone (search_by_episode).
    include_off (the preview): a fix lane (or own_score with a number set) that is off (0) is still listed, every row
    skipped with LANE_OFF_WORDS, so
    the owner sees what it would search; never searched. listed: a list that gets the fix lanes' files a search
    can't fix (fix_lane_targets). file_only: file_only_skip_list (sweep.skip_file_only), its titles skipped in the
    x264 and cf_score lanes (each such row gets file_only_skip: True), or on Sonarr, a season with only some of its
    files flagged, searched pack first (r["pack_first"], file_only_apply: one GET /episode per such series, never
    /release)"""
    now_ts = now_ts or time.time()
    lanes = sweep_lanes(sw)
    prov = read_provenance(model, clients, sw, now_ts)     # the hand-picked and score-drift guards
    rows = sweep_targets(model, clients, sw, prov)
    for lane in ("cutoff", "missing"):
        rows += wanted_targets(model, clients, sw, lane, prov)
    own_on = bool(own_score_numbers(sw)) and (include_off or lanes.get(OWN_SCORE) != 0)
    if own_on:                         # no number or 0 a day: nothing is read for it
        rows += LANE_TARGETS[OWN_SCORE](model, clients, sw, meta, prov, now_ts)
    fix_on = [L for L in FIX_LANES if include_off or lanes.get(L) != 0]
    if fix_on:                         # off by default: nothing is read for a lane that is off
        fr, fl = fix_lane_targets(model, clients, sw, meta, fix_on, now_ts)
        rows += fr
        if listed is not None:
            listed += fl
    hold_lossless(model, clients, rows)
    blocked = naming_blocked(model, clients, sw)
    if blocked:
        print(f"  TV upgrade lanes skipped until the naming fix is applied on: {', '.join(sorted(blocked))}")
    rows, held = until_gives_way(rows, lanes)
    seen, kept, plan, ep_cache = set(), set(), collections.OrderedDict(), {}
    watch = watch_data(model, now_ts)
    recent_days = float((model.c.get("tautulli") or {}).get("recent_days", 90))
    req = seerr_approved(model, now_ts) if sw.get("seerr_first") and any(r["lane"] == "missing" for r in rows) \
        else None
    for lane in LANE_ORDER:
        off = lanes.get(lane) == 0
        if off and not (include_off and lane in FIX_LANES + (OWN_SCORE,)) or lane == OWN_SCORE and not own_on:
            continue
        out = []
        if lane == "missing":
            for r in rows:
                if r["lane"] == lane and r.get("missing") and not r.get("by_episode") and season_key(r) in held:
                    search_by_episode(r)
        ordered = fair_order(watch_order(rank_lane([r for r in rows if r["lane"] == lane], lane), watch, recent_days,
                                         now_ts), state)
        if lane == "missing":
            ordered = requested_first(ordered, req)
        for r in ordered:
            k = season_key(r)
            if (k in seen or k in kept and (lane in UPGRADE_LANES or r.get("guard") in SWEEP_HOLDS)) and \
                    not (k in held and r.get("by_episode")):
                continue
            r["skip"] = LANE_OFF_WORDS.format(lane=lane) if off else \
                plan_skip(r, meta, state, recent, blocked, sw, now_ts)
            if not off and not (lane == OWN_SCORE and r.get("guard")):
                (kept if r.get("guard") in SWEEP_HOLDS else seen).add(k)    # an off lane's rows (the preview's) never hide a later lane's
            if r.get("guard") and not off:
                held.add(k)
            if not r["skip"] and file_only:
                r["skip"] = file_only_apply(file_only, r, (clients.get(r["instance"]) or (None,))[0], ep_cache)
                r["file_only_skip"] = bool(r["skip"])
            out.append(r)
        if lane == "missing":
            missing_first(out, sw, state, lanes.get(lane), now_ts)
        plan[lane] = out
    return plan


def lane_place(lane):
    """a kind's place in LANE_ORDER"""
    return LANE_ORDER.index(lane) if lane in LANE_ORDER else len(LANE_ORDER)


def lane_turns(plan, meta, when=None):
    """1.3.0 (F6-4): the plan with the kind that was searched longest ago first (LANE_ORDER where that is the same). Each
    run starts its turns there: a day's limit below the number of kinds then reaches every kind, a few of them a day"""
    when, last = when or time.time(), collections.defaultdict(float)
    for m in meta.values():
        if isinstance(m, dict):
            for t, lane, *_ in [(m.get("last"), m.get("lane"))] + [e for e in m.get("earlier") or []
                                                                   if isinstance(e, list) and len(e) == 3]:
                if isinstance(t, (int, float)) and isinstance(lane, str):
                    last[lane] = max(last[lane], min(t, when))
    return collections.OrderedDict((k, plan[k]) for k in sorted(sorted(plan, key=lane_place), key=lambda k: last[k]))


def interleave(plan, priority=None):
    """round-robin over the lanes, eligible targets only. priority (sweep_priority: {library: N}): within each lane a
    library with a higher N comes first, its own order kept (a stable sort); the order only, never more searches"""
    queues = [[r for r in rs if not r["skip"]] for rs in plan.values()]
    if priority:
        queues = [sorted(q, key=lambda r: -priority.get(r.get("instance"), 0)) for q in queues]
    out = []
    while any(queues):
        for q in queues:
            if q:
                out.append(q.pop(0))
    return out


def write_sweep_targets(model, plan):
    path = state_path(model, "sweep-targets.csv")
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=["instance", "app", "id", "title", "season", "gbh", "lane", "gain", "reason",
                                        "skip", "cls"], extrasaction="ignore")
    w.writeheader()
    for rs in plan.values():
        w.writerows(dict(r, cls=skip_class(r) if r.get("skip") else "") for r in rs)      # cls: finish_group reads it
    try:
        with open(path, newline="") as fh:
            same = fh.read() == buf.getvalue()
        if same:
            os.utime(path)               # 1.2.9: the same list again: only its time, which the pages show
            return path
    except (OSError, ValueError):
        pass
    write_text_atomic(path, buf.getvalue())
    return path


def season_search(r):
    """whether a Sonarr row's plain search is one SeasonSearch (more than two episodes, or a whole season); never for a
    season's missing episodes searched on their own"""
    if r.get("by_episode"):
        return False
    return not (r.get("episodes") and len(r["episodes"]) <= 2) or bool(r.get("season_search"))


def search_cost(model, cli, app, r):
    """the searches one target costs against the caps: 1, pack_first_searches for a pack-first season, one for each
    episode of a search by episode (Sonarr runs them one by one), and for an Anime series on Sonarr 4 one more for each aired monitored episode
    of a season search (Sonarr 4 searches the season, then each episode)"""
    n = pack_first_searches(model, r)
    by_rank = r["lane"] in ("x264", "cf_score") and library_model(model, r.get("instance")).dec.get("sweep_min_tier")
    if app == "sonarr" and not (r.get("pack_first") or by_rank or season_search(r)):
        return max(n, len(r.get("episodes") or []))
    if app != "sonarr" or not r.get("anime") or sonarr_5(getattr(cli, "version", None)):
        return n
    if r.get("aired") is None:
        try:
            r["aired"] = sum(1 for e in cli.get(f"/episode?seriesId={int(r['id'])}") or []
                             if isinstance(e, dict) and e.get("seasonNumber") == r["season"] and e.get("monitored")
                             and _utc(e.get("airDateUtc")) and _utc(e.get("airDateUtc")) <= utcnow())
        except Exception:                               # noqa: BLE001  not read: at least the files it has
            r["aired"] = len(r.get("file_ids") or r.get("season_files") or [])
    return n + r["aired"]


def search_went_out(e):
    """whether a search that ended in e may have run, so the sweep counts it: no answer, a cut or unreadable one, or a
    5xx (a gateway's, or the arr's own part way). Not when nothing arrived (refused, no such host, its host is off, a bad
    certificate), the app said no (3xx, 4xx) or a gate here did"""
    if isinstance(e, StopRequested):
        return isinstance(e, Terminated)                # else a stop during a retry wait: nothing had arrived
    if isinstance(e, Abort):
        return False
    if isinstance(e, NO_ANSWER_ERRORS):
        return not never_arrived(e)
    if isinstance(e, RuntimeError):
        m = re.match(r"(?:GET|POST) \S{1,400}: HTTP (\d{3})\b", str(e))
        return not m or m.group(1)[0] == "5"
    return isinstance(e, KeyboardInterrupt)


def send_search(send, r):
    """send() is one search of target r. r["asked"]: it went out, so the sweep counts it whatever comes after"""
    try:
        out = send()
    except BaseException as e:
        if r is not None and search_went_out(e):
            r["asked"] = True
        raise
    if r is not None:
        r["asked"] = True
    return out


def note_command(answer, r):
    """r["cmd"]: the number of the command a search was sent as (settle_results asks how it ended), None when unsaid"""
    n = answer.get("id") if isinstance(answer, dict) else None
    r["cmd"] = n if _plain_int(n) and n else None


def release_search(cli, path, r=None):
    """GET /release, the arr's interactive search: every indexer is asked, so it is sent once, with a longer wait, and
    never again after a timeout (the arr may still be searching)"""
    waits, timeout = getattr(cli, "retry_waits", None), getattr(cli, "timeout", None)
    cli.retry_waits, cli.timeout = [], 180
    try:
        out = send_search(lambda: cli.get(path), r)
        if r is not None:                               # an answer that is no list of releases is no "nothing found"
            r["answered"] = isinstance(out, list)
        return out or []
    finally:
        cli.retry_waits, cli.timeout = waits, timeout


def search_target(model, cli, app, r, near, recheck=None):
    """-> (note, grabbed or None, pending). Upgrade lanes with sweep_min_tier grab only a release at that tier. A
    pack-first season (sweep.skip_file_only, r["pack_first"]) goes to search_pack_first, never a SeasonSearch;
    recheck: its re-check right before each send (pack_first_now when not given)"""
    if r.get("pack_first") and app == "sonarr" and r["lane"] in FILE_ONLY_SKIP_LANES:
        r["came_from"], r["same"] = file_came_from(model, r), False
        return search_pack_first(model, cli, r, near, recheck or (lambda: pack_first_now(model, cli, r)))
    model = library_model(model, r.get("instance"))          # the library's own rank moves (rank-moves.json schema 2)
    if r["lane"] in ("x264", "cf_score") and model.dec.get("sweep_min_tier"):
        r["same"] = False
        g = search_min_tier(model, cli, app, r, model.dec["sweep_min_tier"], near)
        return (f"grabbed {g}" if g else f"nothing grabbed: {SAME_RELEASE_WORDS}" if r["same"] else
                "nothing at the minimum rank"), g, False
    if app == "radarr":
        body = {"name": "MoviesSearch", "movieIds": [r["id"]]}
    elif not season_search(r):
        body = {"name": "EpisodeSearch", "episodeIds": r["episodes"]}
    else:
        body = {"name": "SeasonSearch", "seriesId": r["id"], "seasonNumber": r["season"]}
    note_command(send_search(lambda: cli.post("/command", body), r), r)
    return "searched", None, True


# the preview's classes for a row skipped for another reason than a guard: (start of its skip words, class)
SKIP_CLASSES = (("naming fix", "naming"), ("skipped by you", "skipped by you"), ("whole series skipped", "skipped by you"),
                ("rested", "looped"), ("resting", "resting"), ("searched in the last", "searched recently"),
                ("released lately", "retries spent"), ("grabbed in the last", "grabbed recently"),
                ("off until", "lane off"), ("costs ", "over your limit"))
SWEEP_PREVIEW_FILE = "sweep-preview.json"
SWEEP_PREVIEW_ROWS = 2000            # held rows kept in the JSON (the counts cover them all)
SWEEP_PREVIEW_FIRST = 50


def skip_class(r):
    """a skipped row's class: its guard, else what its skip words say ("file-only" for sweep.skip_file_only)"""
    if r.get("guard"):
        return r["guard"]
    if r.get("file_only_skip"):
        return "file-only"
    w = str(r.get("skip") or "")
    for start, cls in SKIP_CLASSES:
        if w.startswith(start):
            return cls
    return "other"


def _preview_row(r):
    out = {k: r.get(k) for k in ("instance", "app", "id", "title", "year", "season", "lane", "gain", "score",
                                 "reason")}
    if r.get("skip"):
        out.update(skip=r["skip"], cls=skip_class(r))
    if r.get("guard"):
        out.update(guard=r["guard"], why=r.get("guard_why"))
    if r.get("holds"):                  # every guard on it, and the files an allow would let a download replace
        out.update(holds=[[str(h[0]), str(h[1])[:300]] for h in r["holds"][:len(SWEEP_GUARD_ORDER)]],
                   files_fp=r.get("files_fp"), files_n=r.get("files_n"), files_names=r.get("files_names"))
    if r.get("allowed"):
        out["allowed"] = list(r["allowed"])
    if isinstance(r.get("lang"), dict):     # a block the file's own audio contradicts (false_language_block)
        out["lang"] = r["lang"]
    return out


def sweep_preview(plan, priority=None):
    """what the upgrade search would search first and, for every row it skips, the class that holds it, with counts.
    -> {"first": [rows, search order], "eligible": n, "held": {guard: n}, "skipped": {class: n}, "rows": [held rows]}.
    priority: sweep.library_priority (sweep_priority), the order the search itself uses"""
    first = interleave(plan, priority)
    held, skipped, rows = collections.Counter(), collections.Counter(), []
    for rs in plan.values():
        for r in rs:
            if not r.get("skip"):
                continue
            c = skip_class(r)
            skipped[c] += 1
            if r.get("guard"):
                held[c] += 1
                rows.append(r)
    order = {g: i for i, g in enumerate(SWEEP_GUARD_ORDER)}
    rows.sort(key=lambda r: (order.get(r["guard"], 99), -(r.get("gain") or 0)))
    return {"first": first, "eligible": len(first), "held": dict(held), "skipped": dict(skipped), "rows": rows}


def write_sweep_preview(model, plan, preview=False, now_ts=None):
    """state/sweep-preview.json: the plan's search order and what the guards hold (the page reads it). Read-only on
    the arrs; titles and ids, and a held row's file names without their folder (the allow's confirm names them), no
    file path"""
    pv = sweep_preview(plan, sweep_priority(model.c.get("sweep")))
    out = {"schema": 1, "at": utc_from_ts(now_ts or time.time()).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "preview": bool(preview), "eligible": pv["eligible"],
           # 1.1.3 (C-03): what waits per kind of search, of the kind's whole list
           "lanes": {lane: {"waiting": sum(not r.get("skip") for r in rs), "total": len(rs)}
                     for lane, rs in sorted(plan.items(), key=lambda x: lane_place(x[0]))},
           "held": pv["held"], "skipped": pv["skipped"],
           "guards": {g: SWEEP_GUARD_WORDS[g] for g in SWEEP_GUARD_ORDER},
           "first": [_preview_row(r) for r in pv["first"][:SWEEP_PREVIEW_FIRST]],
           "over": [_preview_row(r) for rs in plan.values() for r in rs if r.get("over")][:SWEEP_PREVIEW_FIRST],
           "rows": [_preview_row(r) for r in pv["rows"][:SWEEP_PREVIEW_ROWS]],
           "rows_cut": max(0, len(pv["rows"]) - SWEEP_PREVIEW_ROWS)}
    path = state_path(model, SWEEP_PREVIEW_FILE)
    try:
        write_json_atomic(path, out)
    except OSError as e:
        print(f"  {SWEEP_PREVIEW_FILE} not written: {e}")
        return None
    return path


def print_guard_summary(plan, show, priority=None):
    """the preview's first-to-search list and what the guards hold, by class"""
    pv = sweep_preview(plan, priority)
    print(f"\n  == searched first: {pv['eligible']} eligible in all")
    for r in pv["first"][:show]:
        sn = f" S{r['season']:02d}" if isinstance(r.get("season"), int) else ""
        g = f" gain {r['gain']}" if r.get("gain") else ""
        print(f"    [{r.get('lane') or '?'}] {r.get('instance')} {r.get('title')}{sn}:{g} {r.get('reason') or ''}")
    if pv["skipped"]:
        print("  skipped, by class: " + ", ".join(f"{c} {k}" for c, k in sorted(pv["skipped"].items(),
                                                                               key=lambda x: -x[1])))
    if not pv["held"]:
        print("\n  == held by the guards: none")
        return pv
    print(f"\n  == held by the guards: {sum(pv['held'].values())} ("
          + ", ".join(f"{SWEEP_GUARD_WORDS[g]} {pv['held'][g]}" for g in SWEEP_GUARD_ORDER if pv["held"].get(g))
          + "); never searched until you look at them")
    for g in SWEEP_GUARD_ORDER:
        rs = [r for r in pv["rows"] if r["guard"] == g]
        if not rs:
            continue
        print(f"    -- {SWEEP_GUARD_WORDS[g]}: {len(rs)}")
        for r in rs[:show]:
            sn = f" S{r['season']:02d}" if isinstance(r.get("season"), int) else ""
            print(f"       [{r.get('lane') or '?'}] {r.get('instance')} {r.get('title')}{sn}: {r.get('guard_why')}")
        if len(rs) > show:
            print(f"       … and {len(rs) - show} more ({SWEEP_PREVIEW_FILE} and sweep-targets.csv list them)")
    return pv


def print_preview(plan, lanes, show, why, listed=None, flagged=None, fo_skipped=None, priority=None):
    print(f"\n  guards now: {why or 'all clear'}")
    for lane, rs in plan.items():
        ok = [r for r in rs if not r["skip"]]
        cap = lanes.get(lane)
        kind = "a fix lane: " if lane in FIX_LANES else ""
        capw = "no lane cap" if cap is None else LANE_OFF_WORDS.format(lane=lane) if cap == 0 else f"{cap}/day"
        print(f"\n  == {lane}: {len(ok)} eligible of {len(rs)} ({capw}); {kind}{LANE_WHY[lane]}")
        for r in rs[:show]:
            s = f" [{r['skip']}]" if r["skip"] else ""
            extra = f" {r['gbh']:.1f} GB/h" if lane == "x264" else f" gain {r['gain']}" if r.get("gain") else ""
            w = f" ({r['watch']})" if r.get("watch") else ""
            pf = f" [{pack_first_words(r)}]" if r.get("pack_first") else ""
            print(f"    {r['instance']} {r['title']} {r['season']}:{extra} {r['reason']}{w}{s}{pf}"
                  + ("" if r.get("file_only_skip") or r.get("pack_first") else file_only_preview_tag(flagged, r)))
    packs = [r for rs in plan.values() for r in rs if r.get("pack_first") and not r["skip"]]
    if packs:
        print(f"\n  == pack first (sweep.skip_file_only): {len(packs)} season(s) with only some episodes flagged; "
              "the preview searches nothing and asks no indexer")
        for r in packs[:show * 3]:
            print(f"    [{r['lane']}] {r['instance']} {r['title']} S{r['season']:02d}: {pack_first_words(r)}")
        if len(packs) > show * 3:
            print(f"    … and {len(packs) - show * 3} more")
    if fo_skipped:
        print(f"\n  == skipped by sweep.skip_file_only: {len(fo_skipped)} title(s) a search can't fix (the last "
              "audit's file-only list)")
        for r in fo_skipped[:show * 3]:
            sn = f" S{r['season']:02d}" if isinstance(r.get("season"), int) else ""
            print(f"    [{r['lane']}] {r['instance']} {r['title']}{sn}: {r['skip']}")
        if len(fo_skipped) > show * 3:
            print(f"    … and {len(fo_skipped) - show * 3} more (sweep-targets.csv lists them all)")
    if listed:
        print(f"\n  == not searched: {len(listed)} file(s) a search can't fix (the fix lanes list them for Replace "
              "file…, which asks first)")
        for x in listed[:show * 3]:
            sn = f" S{x['season']:02d}" if isinstance(x.get("season"), int) else ""
            print(f"    [{x['lane']}] {x['instance']} {x['title']}{sn}: {x['reason']}")
    print_guard_summary(plan, show, priority)


# ---------------------------------------------------------------- sweep history
SWEEP_HISTORY_DAYS = 90


def log_search(model, r, app, result, release=None):
    """a search that went out, in the history. "cmd": its command's number, "was": the score its file had; both for
    settle_results"""
    row = {"instance": r["instance"], "app": app, "id": r["id"], "season": r["season"], "title": r["title"],
           "lane": r["lane"], "result": result, "release": release, "cmd": r.get("cmd"),
           "was": r["score"] if _cf_int(r.get("score")) else None}
    if r.get("answered") is False:
        row["answered"] = False
    if r.get("same") and result == "nothing":
        row["same"] = True
    log_sweep(model, row)


def log_sweep(model, row):
    """one line per search, and per change of guard while waiting, in state/sweep-history.jsonl"""
    row = dict(row, at=utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))   # UTC, like the arrs' history
    try:
        append_line(state_path(model, "sweep-history.jsonl"), json.dumps(row) + "\n")
    except OSError as e:
        print(f"  sweep history not written: {e}", flush=True)


def load_sweep_history(path, days=SWEEP_HISTORY_DAYS, at=None):
    """rows of sweep-history.jsonl from the last `days`, oldest first; unreadable lines skipped"""
    cut = ((at or utcnow()) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    out = []
    try:
        # a half-written multibyte title (a crash mid-append) is read as a replacement character, never a 500
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and str(r.get("at") or "")[:19] >= cut:
                    out.append(r)
    except OSError:
        pass
    return out


def prune_sweep_history(model, days=SWEEP_HISTORY_DAYS):
    """drop what is older than `days`, and lines that can't be read. 1.2.9: once a day's worth is too old, not a row or
    two at each start (every reader leaves the older ones out itself)"""
    p = state_path(model, "sweep-history.jsonl")
    try:
        with open(p, "rb") as fh:
            lines = sum(1 for _ in fh)
    except OSError:
        return
    if len(load_sweep_history(p, days + 1)) == lines:
        return
    keep = load_sweep_history(p, days)
    write_text_atomic(p, "".join(json.dumps(r) + "\n" for r in keep))


# ---------------------------------------------------------------- what each search ended with
# One row a search in state/search-results.jsonl (its own file: the readers of sweep-history.jsonl take every row there as
# a search). A search is tied to its downloads by its own command's start and end, as Radarr/Sonarr say them. Reads only
# on the arrs. The upgrade report stores its counts for the pages (search_results_by_library); a page reads the file only for
# the searches it shows (search_ends) or for one list (library_ends). docs/commands.md names the fields and the words.
RESULTS_FILE = "search-results.jsonl"
RESULTS_KEEP_DAYS = 400
RESULTS_MAX = 100_000            # rows kept at most (150 searches a day for 400 days are 60,000)
RESULTS_EVERY = 3 * 3600         # the running search looks this often: the arrs keep an ended command one day
RESULT_MIN_AGE = 3600            # a search is looked at once this old: its command has ended by then
RESULT_LOST_DAYS = 4             # grabbed and nothing came in this long: "lost". Also how long a held-back grab counts
RESULT_LATE_DAYS = 14            # a "lost" download that still comes in by now changes the row
SETTLE_DAYS = RESULT_LATE_DAYS + 1      # settle_snoozes follows a search this long: its row is final by then
RESULT_GUESS_SECS = 7200         # with no command to go by: a grab this long after the search was sent is its own
RESULT_WORDS = ("nothing", "coming", "better", "other", "lost", "unknown")
RESULT_SOURCES = {"searched": ("Search", "UserInvokedSearch"), "grabbed": ("InteractiveSearch",)}


class ResultUnread(Exception):
    """an answer that is missing or makes no sense: the search's result is not known, never "nothing". down: the app
    itself didn't answer, so it isn't asked for the other searches now"""
    down = False


def result_key(h):
    """what names one search in both files, or None for a row that names none"""
    sn = h.get("season")
    if not (isinstance(h.get("instance"), str) and _plain_int(h.get("id")) and _iso_ts(h.get("at")) and
            (sn in (None, "") or _plain_int(sn))):
        return None
    return h["instance"], h["id"], "" if sn is None else sn, h["at"]


def load_results(model, days=RESULTS_KEEP_DAYS, at=None):
    """({search: its newest row}, how many lines the file has). A line cut short, or not one of ours, is left out"""
    p, out, n = state_path(model, RESULTS_FILE), {}, 0
    for r in load_sweep_history(p, days, at):
        k = result_key(r)
        if k and r.get("result") in RESULT_WORDS:
            out.pop(k, None)
            out[k] = r
    try:
        with open(p, "rb") as fh:
            n = sum(1 for _ in fh)
    except OSError:
        pass
    return out, n


RESULT_AT_RX = re.compile(r'"at": ?"([^"]{1,40})"')
COMING_DAYS = 2 * RESULT_LOST_DAYS + 1      # "coming" is no news after this: a grab held back that long, as long to be "lost", a day's look
RESULTS_TAIL = 262_144           # a page that shows the newest searches reads this much of the file's end (about 700 rows)


def _end_rows(path, keep, tail=None, has=None):
    """the file's rows whose time keep(at) wants, in its order (a search's newest row comes last); a line that is cut short or
    not one of ours is left out. tail: only the file's last bytes. has: only the lines this pattern is in. A line's time is
    found before the line is read"""
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - tail) if tail else 0)
            if tail and size > tail:
                fh.readline()                           # it begins somewhere inside this one
            for raw in fh:
                line = raw.decode("utf-8", "replace")
                m = RESULT_AT_RX.search(line)
                if not m or has and not has.search(line) or not keep(m.group(1)):
                    continue
                try:
                    r = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(r, dict) and r.get("result") in RESULT_WORDS and result_key(r):
                    yield r
    except OSError:
        return


def search_end(r):
    """a result row as the pages show it: only what is there and makes sense"""
    out = {"result": r["result"]}
    for f, most in (("why", 100), ("release", 160)):
        if isinstance(r.get(f), str) and r[f].strip():
            out[f] = r[f][:most]
    for f in ("gb", "gb_was"):                          # 0: the arr gave no size
        if isinstance(r.get(f), (int, float)) and not isinstance(r[f], bool) and 0 < r[f] < 1e6:
            out[f] = r[f]
    for f in ("files", "failed"):
        if _plain_int(r.get(f)) and r[f] > 0:
            out[f] = r[f]
    came = (r["grabs"] if _plain_int(r.get("grabs")) else 1) - out.get("failed", 0)
    if out.get("files") == 1 and came > 1:              # one file in two steps: what they replaced holds the first of them
        out.pop("gb_was", None)
    sent = _iso_ts(r.get("at"))
    if r["result"] == "coming" and sent and utcnow().timestamp() - sent > COMING_DAYS * 86400:
        out["old"] = True
    if r["result"] == "other" and r.get("up") is True:
        out["up"] = True
    return out


def search_ends(state_dir, searches, tail=None):
    """how these searches of the history ended, in their order: search_end of each, or None for one with no row (from
    before 1.1.8, or not looked at yet). Reads the state folder only"""
    keys = [result_key(h) for h in searches]
    ats, out = {k[3] for k in keys if k}, {}
    if ats:
        for r in _end_rows(os.path.join(state_dir, RESULTS_FILE), ats.__contains__, tail):
            out[result_key(r)] = r
    return [search_end(out[k]) if k in out else None for k in keys]


def library_ends(state_dir, lib, result, at=None):
    """one library's searches that ended with `result`, newest first, over the days the counts go back -> [search_end's
    fields with "at", "id", "season", "title", "lane", and "solved": the time of the first later search of the same title and
    season that ended "better"]"""
    cut = ((at or utcnow()) - datetime.timedelta(days=RESULTS_SHOW_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    rows, good = {}, collections.defaultdict(list)
    for r in _end_rows(os.path.join(state_dir, RESULTS_FILE), lambda t: t[:19] >= cut):
        if r["instance"] == lib:
            rows[result_key(r)] = r
    for k, r in rows.items():
        if r["result"] == "better":
            good[k[1:3]].append(k[3])
    out = []
    for k, r in rows.items():
        if r["result"] == result:
            x = dict(search_end(r), at=k[3], id=k[1], season=k[2], title=str(r.get("title") or "?")[:200],
                     lane=str(r.get("lane") or "?")[:20])
            later = [t for t in good[k[1:3]] if t > k[3]]
            if later:
                x["solved"] = min(later)
            out.append(x)
    return sorted(out, key=lambda x: x["at"], reverse=True)


def result_window(cli, h):
    """how a search's command ended: [status, start, end], or ["gone"] when the arr no longer has it; None while it waits
    or runs. ResultUnread when the arr didn't answer or the answer is not that command"""
    try:
        c = cli.get(f"/command/{h['cmd']}")
    except Exception as e:                              # noqa: BLE001
        if re.search(r"HTTP 404\b", str(e)):
            return ["gone"]
        err = ResultUnread("its command wasn't read")
        # an app that answers with an error (HTTP 500) failed this one command; a gateway's 502-504 is no answer
        err.down = isinstance(e, NO_ANSWER_ERRORS) or bool(re.search(r"HTTP 50[234]\b", str(e)))
        raise err from e
    if not isinstance(c, dict) or c.get("id", h["cmd"]) != h["cmd"] or not isinstance(c.get("status"), str) or \
            not str(c.get("name") or "Search").endswith("Search"):
        raise ResultUnread("its command's answer made no sense")
    if c["status"] in ("queued", "started"):
        return None
    a, b, sent = _iso_ts(c.get("started")), _iso_ts(c.get("ended")), _iso_ts(h["at"])
    if a and b and a <= b and abs(a - sent) <= 86400:
        # a "completed" command the arr itself calls unsuccessful found nothing out
        bad = c["status"] == "completed" and c.get("result") == "unsuccessful"
        return ["unsuccessful" if bad else c["status"], int(a), int(b)]
    if c["status"] == "completed":
        raise ResultUnread("its command's times made no sense")
    return [c["status"]]                                # stopped before it began, or the arr restarted


def result_records(cli, app, since, kinds):
    """the arr's history since a time -> [(kind, when, item id, season or None, download id, record)]; ResultUnread when
    an answer is missing or isn't a list of records: an empty answer must be the arr's own"""
    out, seen = [], set()
    for t in kinds:
        try:
            got = cli.get(f"/history/since?date={urllib.parse.quote(since)}&eventType={t}"
                          + ("&includeEpisode=true" if app == "sonarr" else ""))
        except Exception as e:                          # noqa: BLE001
            raise ResultUnread("the history wasn't read") from e
        got = got.get("records") if isinstance(got, dict) else got
        if not isinstance(got, list) or not all(isinstance(r, dict) for r in got):
            raise ResultUnread("the history's answer made no sense")
        for r in got:
            if not _is_event(r, app, t) or (r.get("id") is not None and r["id"] in seen):
                continue
            seen.add(r.get("id"))
            ep = r.get("episode") if isinstance(r.get("episode"), dict) else {}
            out.append((t, _iso_ts(r.get("date")), r.get("movieId" if app == "radarr" else "seriesId"),
                        ep.get("seasonNumber"), str(r.get("downloadId") or "").strip().lower(),
                        dict(r, data=r["data"] if isinstance(r.get("data"), dict) else {})))
    return out


def search_result(model, h, win, recs, now_ts, taken, until):
    """one search's result: its history row h, its command's window (result_window; None: no command to go by) and the
    records of its title. taken: {download: the search it counts for}, this search's own added. until: when the title
    was searched next, a grab from then on is that search's. -> the row's own fields"""
    sent, key, app = _iso_ts(h["at"]), result_key(h), h.get("app")
    if h["result"] == "nothing":                        # an interactive search: its answer was known at once
        return {"tie": "answer", "result": "nothing", "why": SAME_RELEASE_WORDS if h.get("same") is True else None} \
            if h.get("answered") is not False else \
            {"tie": "answer", "result": "unknown", "why": "the search's answer made no sense"}
    if h["result"] == "grabbed":                        # its own grab, by its release's name
        lo, hi, tie = sent - 3600, sent + 3600, "answer"
    elif win and len(win) == 3:
        lo, hi, tie = win[1] - 2, win[2] + 2, "command"
    else:
        lo, hi, tie = sent - 60, min(sent + RESULT_GUESS_SECS, until), "time"
    by = collections.defaultdict(lambda: {"grabbed": [], "downloadFolderImported": [], "downloadFailed": []})
    odd = False
    for kind, t, _item, _sn, dl, r in recs:
        if dl and kind in by[dl]:
            by[dl][kind].append((t, r))
    for kind, t, _item, sn, dl, r in recs:              # a grab in its window that can't be told apart
        if kind == "grabbed" and (t is None or lo <= t <= hi) and h["result"] != "grabbed" and \
                (not dl or t is None or not r["data"].get("releaseSource") or (app == "sonarr" and sn is None)):
            odd = True
    mine, late, shared = {}, False, False
    for dl, v in by.items():
        g = [(t, r) for t, r in v["grabbed"] if t and r["data"].get("releaseSource") in RESULT_SOURCES[h["result"]]]
        if app == "sonarr":
            g = [(t, r) for t, r in g if (r.get("episode") or {}).get("seasonNumber") == h.get("season")]
        if h["result"] == "grabbed":
            g = [(t, r) for t, r in g if str(r.get("sourceTitle") or "") == str(h.get("release") or "")]
        if not g:
            continue
        claim, near = taken.get(dl[-8:], key), any(lo <= t <= hi for t, _r in g)
        g = [x for x in g if x[0] >= lo]
        if claim != key:                                # one download counts for one search
            # 1.2.9 (C4-1): a torrent keeps its id, so a later search of the same title can grab it again: each of the two
            # has what came of the grabs of its own time
            g = [x for x in g if x[0] < until] if claim[:3] == key[:3] else []
            if not g:
                shared = shared or near                 # but it may be this one's: two searches at once, one pack
        if not g:
            continue
        t = min(t for t, _r in g)
        end = min((x for x, _r in v["grabbed"] if x and x >= until and x > t), default=float("inf"))
        v = {kd: [x for x in rs if x[0] is None or t - 2 <= x[0] < end] for kd, rs in v.items()}
        if lo <= t <= hi:
            mine[dl] = v
        elif tie == "command" and hi < t < min(until, hi + RESULT_LOST_DAYS * 86400):
            mine[dl], late = v, True                    # the arr held it back (a delay profile, a client that was down)
    row = {"tie": "later" if late else tie}
    if not mine:
        why = ("its download counts for another search" if shared else
               "a grab in its time that can't be told apart" if odd else "its grab isn't in the history"
               if h["result"] == "grabbed" else "no command to go by" if not win or win[0] == "gone" else
               "" if win[0] == "completed" else f"the search ended as {win[0]}"[:60])
        return dict(row, result="unknown", why=why) if why else dict(row, result="nothing")
    taken.update({dl[-8:]: key for dl in mine})
    grabs = [(t, r) for v in mine.values() for t, r in v["grabbed"] if t]
    score = {id(r): _hist_int(r["data"].get("customFormatScore")) for _t, r in grabs}
    # 1.2.9 (C4-3): once something came in, the release is one that did, not the better one that failed
    got = [r for v in mine.values() if v["downloadFolderImported"] for t, r in v["grabbed"] if t]
    best = max(got or [r for _t, r in grabs], key=lambda r: score[id(r)] if score[id(r)] is not None else -10 ** 9)
    # the LAST characters of a download id: SABnzbd's all start alike
    row.update(grabs=len(mine), dl=sorted(dl[-8:] for dl in mine)[:30],
               release=str(best.get("sourceTitle") or "")[:160], score=score[id(best)])
    failed = sum(1 for v in mine.values() if v["downloadFailed"] and not v["downloadFolderImported"])
    if failed:
        row["failed"] = failed
    came = {str(r["data"].get("importedPath") or r.get("id")): (t, r) for v in mine.values()
            for t, r in v["downloadFolderImported"]}
    if not came:
        old = now_ts - max(t for t, _r in grabs) > RESULT_LOST_DAYS * 86400
        return dict(row, result="lost" if failed == len(mine) or old else "coming")
    part = "movieId" if app == "radarr" else "episodeId"
    ids, when_ = {r.get(part) for v in mine.values() for _t, r in v["downloadFolderImported"]}, [
        t for t, _r in came.values() if t]
    # the files they replaced, each once however many episodes it held
    was = {str(r.get("sourceTitle") or r.get("id")): _size(r) or 0 for kind, t, _item, _sn, _dl, r in recs
           if kind.endswith("FileDeleted") and t and when_ and min(when_) - 600 <= t <= max(when_) + 600
           and r.get(part) in ids and str(r["data"].get("reason") or "").lower() == "upgrade"}
    x265 = sum(1 for _t, r in came.values() if _codec_of(str(r.get("sourceTitle") or row["release"]), model) == "x265")
    left = sum(1 for v in mine.values() if not v["downloadFolderImported"] and not v["downloadFailed"])
    if left:                                            # 1.2.9 (C4-2): a season's other downloads are on their way: not final
        row["left"] = left
    row.update(files=len(came), x265=x265, gb=round(sum(_size(r) or 0 for _t, r in came.values()) / 1e9, 2))
    if was:
        row["gb_was"] = round(sum(was.values()) / 1e9, 2)
    top = [s for s in (_hist_int(r["data"].get("customFormatScore")) for _t, r in came.values()) if s is not None]
    if h.get("lane") == "x264":
        ok = x265 > 0
        # 1.3.0 (C1-4): the count stays strict, this lane looks for x265. But a copy that scores higher is no "no better"
        if not ok and was and top and _cf_int(h.get("was")) and max(top) > h["was"] and all(
                _codec_of(str(r.get("sourceTitle") or row["release"]), model) == "x264" for _t, r in came.values()):
            row["up"] = True
    elif h.get("lane") == "missing":
        ok = True
    else:                                               # scores first; without them, whether the arr replaced a file
        ok = max(top) > h["was"] if top and _cf_int(h.get("was")) else bool(was)
        ok = ok or (h.get("lane") == "cutoff" and bool(was))
    return dict(row, result="better" if ok else "other")


def result_open(p, age, daily):
    """whether a search `age` seconds old is looked at (again), its newest row p. The running search takes only those
    with no answer yet; the daily look also those that can still change, and the newest: by its next look the arr has
    forgotten their commands"""
    if age < RESULT_MIN_AGE and not daily:
        return False
    if p is None or (p["result"] == "unknown" and p.get("again")):
        return age <= (2 if not daily else SWEEP_HISTORY_DAYS if p is None else RESULT_LATE_DAYS) * 86400
    if not daily or p.get("tie") == "answer" and p["result"] == "nothing":
        return False
    if p["result"] in ("better", "other") and _plain_int(p.get("left")) and p["left"] > 0:
        return age <= RESULT_LATE_DAYS * 86400
    return age <= 86400 * {"better": 2, "other": 2, "nothing": RESULT_LOST_DAYS, "unknown": RESULT_LOST_DAYS,
                           "lost": RESULT_LATE_DAYS}.get(p["result"], SWEEP_HISTORY_DAYS)


def _result_rows(model, inst, client, hs, have, until, now_ts):
    """the new or changed result rows of one library's open searches. client None: the library wasn't reached"""
    wins, unread = {}, {}
    out = []
    cli, app = client[:2] if client else (None, None)
    down = "" if client else "the library wasn't reached"
    for h in hs:
        k, p = result_key(h), have.get(result_key(h))
        wins[k] = p.get("win") if p and isinstance(p.get("win"), list) and p["win"] else None
        if down or wins[k] or h["result"] != "searched" or not _plain_int(h.get("cmd")):
            continue
        try:
            wins[k] = result_window(cli, h)
            if wins[k] is None:
                unread[k] = "its command hasn't ended"
        except ResultUnread as e:
            unread[k] = str(e)
            if e.down:                                  # no answer: the others are not asked for now
                down = str(e)
    recs = []
    todo = [h for h in hs if result_key(h) not in unread and h["result"] != "nothing"]
    if todo and not down:
        t0 = min([_iso_ts(h["at"]) for h in todo] + [w[1] for w in wins.values() if w and len(w) == 3])
        gone = "movieFileDeleted" if app == "radarr" else "episodeFileDeleted"
        since = utc_from_ts(t0 - 3700).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            recs = result_records(cli, app, since, ("grabbed", "downloadFolderImported", "downloadFailed"))
            if any(r[0] == "downloadFolderImported" for r in recs):
                recs += result_records(cli, app, since, (gone,))
        except ResultUnread as e:
            down = str(e)
    by = collections.defaultdict(list)
    for r in recs:
        by[r[2]].append(r)
    taken = {d: k for k, r in sorted(have.items(), key=lambda x: x[0][3]) if k[0] == inst
             for d in r.get("dl") or [] if isinstance(d, str)} \
        if todo and not down else {}
    for h in sorted(hs, key=lambda h: h["at"]):
        k, p = result_key(h), have.get(result_key(h))
        why = unread.get(k) or (down if h["result"] != "nothing" else "")
        if why and (p or why == "its command hasn't ended" and now_ts - _iso_ts(h["at"]) < 86400):
            if not (wins[k] and not p.get("win")):      # nothing new to say
                continue
        row = {"at": h["at"], "instance": inst, "app": h.get("app"), "id": h["id"], "season": k[2],
               "title": str(h.get("title") or "")[:200], "lane": h.get("lane"), "was": h.get("was"), "win": wins[k]}
        row.update({"result": "unknown", "why": why, "again": True} if why else
                   search_result(model, h, wins[k], by[h["id"]], now_ts, taken, until[k]))
        if h.get("lane") == OWN_SCORE and row["result"] == "better" and not own_score_gained(cli, app, h):
            row["result"] = "other"                     # the score at import isn't the file's
        row = {f: v for f, v in row.items() if v is not None}
        if p and p.get("dl") and not row.get("dl"):
            # 1.2.9 (C4-4): the title left the app: what was known stays. A download on its way that long won't be heard of
            if p["result"] != "coming" or now_ts - _iso_ts(h["at"]) <= COMING_DAYS * 86400:
                continue
            row = dict(p, result="unknown", why="its title left the app")
        if row != p:
            out.append(row)
    return out


def settle_results(model, clients, daily=False, absent=False, now_ts=None):
    """writes one row to search-results.jsonl for each search whose result is new or changed -> how many. Called by the
    running search (also while it waits; daily: once a day) and by the daily upgrade report (the search may be off). absent: a search
    of a library not in clients is "unknown" too. Only searches from 1.1.8 on: an older row has no command's number"""
    now_ts = now_ts or time.time()
    at = utc_from_ts(now_ts)
    hist = [h for h in load_sweep_history(state_path(model, "sweep-history.jsonl"),
                                          SWEEP_HISTORY_DAYS if daily else RESULT_LATE_DAYS, at)
            if "cmd" in h and h.get("result") in ("searched", "grabbed", "nothing") and result_key(h)]
    if not hist:
        return 0
    n = 0
    with _run_lock(state_path(model, "search-results.lock")) as mine:
        if not mine:                                    # the other of the two is at it
            return 0
        have, lines = load_results(model, at=at)
        opened, until, nxt = collections.defaultdict(list), {}, {}
        for h in reversed(hist):
            k = result_key(h)
            until[k] = nxt.get(k[:3], float("inf"))
            nxt[k[:3]] = _iso_ts(h["at"])
            if (absent or h["instance"] in clients) and result_open(have.get(k), now_ts - nxt[k[:3]], daily):
                opened[h["instance"]].append(h)
        for inst, hs in opened.items():
            rows = _result_rows(model, inst, clients.get(inst), hs, have, until, now_ts)
            if rows:                                    # one write a library: a hard stop loses no other's
                append_line(state_path(model, RESULTS_FILE),
                            "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
                have.update({result_key(r): r for r in rows})
                n += len(rows)
        keep = sorted(have.values(), key=lambda r: r["at"])[-RESULTS_MAX:]
        if lines + n > len(keep) * 1.25 + 100:          # older rows of a search, those too old, cut lines
            write_text_atomic(state_path(model, RESULTS_FILE),
                              "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in keep))
    return n


RESULTS_SHOW_DAYS = 90           # the counts the pages show go back this far
FIND_RATE_MIN = 50               # searches with a known result before any rate is shown: fewer says nothing
FOUND_JUDGED = ("better", "other", "lost", "nothing")          # a known result; "coming" and "unknown" are not judged


def search_results_by_library(model, at=None):
    """the result rows counted for the pages, read once: {library: {"days", "since": the oldest search counted, "kinds":
    {lane: {result: searches, "x265": the better ones that brought an x265 file}}}}. A search counts once, however many
    files it brought"""
    out = {}
    for (inst, _i, _s, t), r in load_results(model, RESULTS_SHOW_DAYS, at)[0].items():
        v = out.setdefault(inst, {"days": RESULTS_SHOW_DAYS, "since": t, "kinds": {}})
        v["since"] = min(v["since"], t)
        k = v["kinds"].setdefault(str(r.get("lane") or "?"), dict.fromkeys(RESULT_WORDS + ("x265",), 0))
        k[r["result"]] += 1
        k["x265"] += r["result"] == "better" and bool(_cf_int(r.get("x265")) and r["x265"] > 0)
    return out


def searches_since_better(rows, after=None):
    """1.3.0 (opt-BEST): how often the upgrade search looked for a better copy since the last one came in -> {"n": searches
    with a known result that brought none, "since": the first of them, "last": the newest, "lost": the newest that grabbed a
    copy which never came in, "open": the newest with no known result (yet), "new": the file is newer than every search
    before}, None for a time there is none of. rows: the result rows of one title and season, oldest first. after: when its
    file came in; one from elsewhere (by hand, the app's own feed) starts the count again. It says what Radarr and Sonarr
    took, never what exists"""
    came, new = _iso_ts(after), False
    before = [r for r in rows if came and _iso_ts(r["at"]) < came]
    # a file right after a search that ended "other" is that search's own, and no better one: the count goes on
    if before and not (before[-1]["result"] == "other" and came - _iso_ts(before[-1]["at"]) <= RESULT_LATE_DAYS * 86400):
        rows, new = rows[len(before):], True
    zero = {"n": 0, "since": None, "last": None, "lost": None, "open": None, "new": new}
    out = dict(zero)
    for r in rows:
        if r["result"] == "better":
            out = dict(zero, new=True)
        elif r.get("lane") == "missing":                # it looked for an episode there was none of, not for a better copy
            continue
        elif r["result"] in ("nothing", "other"):
            out.update(n=out["n"] + 1, since=out["since"] or r["at"], last=r["at"])
        else:                                           # "coming" and "unknown" are not counted: nothing is known of them
            out["lost" if r["result"] == "lost" else "open"] = r["at"]
    return out


def title_searches(model, at=None):
    """{(library, title id, season or ""): its result rows, oldest first}, for searches_since_better: the file read once for
    every title"""
    out = collections.defaultdict(list)
    for (inst, i, sn, _t), r in sorted(load_results(model, at=at)[0].items(), key=lambda x: x[0][3]):
        out[inst, i, sn].append(r)
    return dict(out)


def results_unread(state_dir):
    """True when the file of the searches' results is there and can't be opened: then nothing is known of the searches. False
    without one: no search has ended yet"""
    try:
        with open(os.path.join(state_dir, RESULTS_FILE), "rb") as fh:
            fh.read(1)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False


def title_looked(state_dir, inst, item, app, files, at=None):
    """searches_since_better for one title's page: {season as text ("" for a movie): the answer} for each season with a file,
    each with "unread" when the results can't be read. files: the arr's own records"""
    cut = ((at or utcnow()) - datetime.timedelta(days=RESULTS_KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    rows, came = {}, collections.defaultdict(list)
    for r in _end_rows(os.path.join(state_dir, RESULTS_FILE), lambda t: t[:19] >= cut,
                       has=re.compile(rf'"id": ?{int(item)}\b')):
        if r["instance"] == inst and r["id"] == item:
            rows[result_key(r)] = r
    for f in files:
        sn = "" if app == "radarr" else f.get("seasonNumber")
        if sn is not None:
            came[sn].append(f.get("dateAdded"))
    # a season's oldest file: a new episode of it is no better copy of the others
    unread = {"unread": True} if results_unread(state_dir) else {}
    return {str(sn): dict(searches_since_better(sorted((r for k, r in rows.items() if k[2] == sn), key=lambda r: r["at"]),
                                                min(ds) if all(_iso_ts(d) for d in ds) else None), **unread) for sn, ds in came.items()}


def found_counts(results, lanes=None):
    """one library's stored counts added up over its kinds of search (lanes: only these) -> {each result: n, "x265",
    "judged": those with a known result}, or None when the report holds no counts (made before 1.1.9)"""
    kinds = results.get("kinds") if isinstance(results, dict) else None
    if not isinstance(kinds, dict):
        return None
    ks = [v for ln, v in kinds.items() if isinstance(v, dict) and (lanes is None or ln in lanes)]
    out = {w: sum(v[w] for v in ks if _plain_int(v.get(w))) for w in RESULT_WORDS + ("x265",)}
    return dict(out, judged=sum(out[w] for w in FOUND_JUDGED))


def settle_results_quietly(model, clients, **kw):
    """settle_results, for a run whose own work matters more: a fault is said, never the run's end"""
    try:
        return settle_results(model, clients, **kw)
    except Abort:
        raise
    except Exception as e:                              # noqa: BLE001
        print(f"  search results not written: {redact(str(e))[:160]}", flush=True)
        return 0


# a run that ended with no target it may search now: the service then waits SWEEP_IDLE_SECS before the next one (each
# start reads every library). Not longer: that next list is also how a small library's new missing title is noticed
SWEEP_NOTHING_LEFT = "nothing left to search now"
SWEEP_UNCLEAR_STOP = 3               # searches in a row that went out and got no clear answer: the run ends
SWEEP_IDLE_SECS = 3600


# 1.3.0 (M6-2, the owner's yes of 2026-12-29): the page's Try 10 titles: these titles once, with every check, then the end
SWEEP_TRY_MAX = 10
SWEEP_TRY_ENDED = "the try ended: "              # + why it sent no more: the page reads it
SWEEP_TRY_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}:[1-9]\d{0,8}:\d{0,4}\Z")      # season_key's shape


def sweep_try_refusal(args):
    """None, or why `sweep --try` may not run as it was asked"""
    keys = getattr(args, "trial", None)
    if not keys:
        return None
    if not args.apply or getattr(args, "probe", None) or getattr(args, "preview", None) is not None:
        return "--try needs --apply, without --probe or --preview"
    if len(keys) > SWEEP_TRY_MAX:
        return f"--try: at most {SWEEP_TRY_MAX} titles"
    return None if all(SWEEP_TRY_RX.match(k) for k in keys) else "--try: library:id:season, as sweep-preview.json names them"


def sweep_try_plan(plan, keys, priority=None):
    """the plan with only the titles a try names, each once (the place the search would reach first)"""
    seen, mine = set(), set()
    for r in interleave(plan, priority):
        k = season_key(r)
        if k in keys and k not in seen:
            seen.add(k)
            mine.add(id(r))
    return {lane: [r for r in rs if id(r) in mine] for lane, rs in plan.items()}


def cmd_sweep(model, args):
    """the lock comes first, before the sweep's state and snoozes are read: a Snooze pressed while a run starts
    up either lands before it (and is read) or is refused (the run holds the lock); it is never written over"""
    why = sweep_try_refusal(args)
    if why:
        die(why + ". Nothing was searched.")
    if not (args.apply or getattr(args, "probe", None)):
        return _cmd_sweep(model, args)
    lock = state_path(model, "sweep.lock")
    if getattr(args, "probe", None):           # a probe writes sweep state too: never beside a live sweep
        busy = lambda held: f"the upgrade search is running (pid {held[0]}): probe when it has finished"
    else:
        busy = lambda held: f"another sweep is running (pid {held[0]}); stop it or delete {lock}"
    handle = take_sweep_lock(lock, busy)
    try:
        return _cmd_sweep(model, args)
    except Terminated:
        raise
    except StopRequested as e:         # during the reads before the first search: nothing was sent, a clean end too
        print(f"  stop file found ({e}); ending cleanly", flush=True)
        try:
            os.remove(state_path(model, "sweep.stop"))
        except FileNotFoundError:
            pass
        return 0
    finally:
        try:                               # pressed since the last look: a stopped run never got to it
            take_sweep_inbox(model, load_meta(model))
        except (OSError, Abort) as e:      # kept in the inbox: the next run or press takes it in
            print(f"  what you pressed while this ran is taken in later ({e})", flush=True)
        finally:
            handle.release()


def _cmd_sweep(model, args):
    banner(model, "sweep")
    sw = dict(model.c.get("sweep") or {})
    for k in ("batch", "pause"):
        if getattr(args, k, None):
            sw[k] = getattr(args, k)
    sw.setdefault("batch", 5)
    sw.setdefault("pause", 900)
    sw.setdefault("max_queue", 25)
    clients = connect(model, args.only)
    # every search, grab and refresh the sweep sends is journaled (attempt, then ok / error / unknown), the guid
    # of a grabbed release never (it can carry an indexer key or a passkey); the file appears with the first write
    sweep_journal = SummaryJournal(state_path(model, "journals", f"sweep-{now():%Y%m%d-%H%M%S}.jsonl"))
    prot_sweep = sweep_protected(model, sw)
    for n_, (cli, *_) in clients.items():
        if args.apply or getattr(args, "probe", None):
            cli.stop_path = state_path(model, "sweep.stop")     # a stop lands within seconds even mid-retry
        cli.journal = sweep_journal
        # sweep.protected_libraries: that library's client may send the sweep's search commands, nothing else
        cli.sweep_search = n_ in prot_sweep
    st_path = state_path(model, "sweep-state.json")
    state = load_sweep_state(st_path, dry_run=not (args.apply or getattr(args, "probe", None)))
    meta = load_meta(model)
    if args.apply or getattr(args, "probe", None):          # the lock is held: what was pressed since the last run
        take_sweep_inbox(model, meta)
        if stamps_to_now(state, meta):
            write_json_atomic(st_path, state)
            save_meta(model, meta)
    if args.apply and not getattr(args, "probe", None) and not prot_sweep:
        # no library is searched as a protected one, so every target needs the passing check: refuse before the
        # target list is built (minutes of reads for nothing). The same comparison runs again below, unchanged
        ver0 = load_json(state_path(model, "verified.json"), "verified state (run verify after the last apply)")
        if ver0.get("desired_hash") != desired_hash(model):
            die("verify passed for a different tool/data/config. Run plan/apply/verify first.")

    def settle():
        """what the searches ended with, now and then, also while the search waits (settle_results). Once a day also
        those that can still change (a download on its way or lost), as the upgrade report does: that job may be off"""
        t = time.time()
        daily = t - (state.get("_results_day") or 0) >= 86400
        if daily or t - (state.get("_results_at") or 0) >= RESULTS_EVERY:
            state["_results_at"] = t                    # saved with the rest: a kill only looks again sooner
            if daily:
                state["_results_day"] = t
            settle_results_quietly(model, clients, daily=daily)
        return daily
    if args.apply and not getattr(args, "probe", None):
        if settle():                                    # also when nothing is left to search, or every lane is spent
            write_json_atomic(st_path, state)           # such a run saves nothing else, and starts again every hour (RC2-1)
    if settle_snoozes(model, meta, sw) and args.apply:      # before the list is made: it goes by who rests
        save_meta(model, meta)
    rested = rest_looping(model, meta, time.time())
    if rested:
        print(f"  {len(rested)} looping title(s) rest {LOOP_REST_DAYS} days (each looped {LOOP_REST_AFTER}+ times): "
              + ", ".join(rested[:10]) + (" …" if len(rested) > 10 else ""))
    lanes = sweep_lanes(sw)
    hist_failed = set()
    recent = recent_grabs(clients, sw.get("skip_recent_grab_days", 3), hist_failed)
    if hist_failed and (args.apply or getattr(args, "probe", None)):     # fail closed, as the other guards do
        die(f"could not read the grab history of {', '.join(sorted(hist_failed))}: the sweep can't tell what was "
            "grabbed recently, so it searches nothing. Try again when Radarr/Sonarr answers.")
    fix_listed = []
    fo = file_only_skip_list(model, sw)
    rounds = own_score_rounds(meta)
    plan = sweep_plan(model, clients, sw, meta, state, recent, include_off=getattr(args, "preview", None) is not None,
                      listed=fix_listed, file_only=fo)
    if args.apply and own_score_rounds(meta) != rounds:     # a round judged now rests from today, also when nothing is searched
        save_meta(model, meta)
    path, plan_ts = write_sweep_targets(model, plan), time.time()
    plan = lane_turns(plan, meta)                       # the preview, a probe and the run all go by it
    if not getattr(args, "probe", None):
        write_sweep_preview(model, plan, preview=getattr(args, "preview", None) is not None, now_ts=plan_ts)
    print("  targets per lane: " + ", ".join(f"{k} {sum(1 for r in v if not r['skip'])}/{len(v)}"
                                             for k, v in plan.items()) + f"; list: {path}")
    fo_skipped = [r for rs in plan.values() for r in rs if r.get("file_only_skip")]
    for line in file_only_skip_lines(fo, fo_skipped):
        print(line)
    n_pack = sum(1 for rs in plan.values() for r in rs if r.get("pack_first") and not r["skip"])
    if n_pack:
        print(f"  sweep.skip_file_only: {n_pack} season(s) with only some episodes flagged are searched pack first (a "
              "season pack, else only the unflagged episodes; never a season search)")
    if fo_skipped and getattr(args, "preview", None) is None:
        print("  skipped by sweep.skip_file_only: " + ", ".join(
            f"{r['title']}" + (f" S{r['season']:02d}" if isinstance(r.get("season"), int) else "")
            for r in fo_skipped[:10]) + (" …" if len(fo_skipped) > 10 else ""))
    near_p = state_path(model, "near-misses.json")
    try:
        with open(near_p) as fh:
            near = json.load(fh)
    except (OSError, ValueError):
        near = {}
    if getattr(args, "preview", None) is not None:
        why = sweep_guards(model, clients, sw, SweepDay(model, state).sent())
        print_preview(plan, lanes, args.preview or 10, why, fix_listed, file_only_flagged(model), fo_skipped,
                      sweep_priority(sw))
        return 0
    if getattr(args, "probe", None):
        k = 0
        for r in interleave(plan, sweep_priority(sw))[:args.probe]:
            cli, app, _ = clients[r["instance"]]
            try:
                res = probe_target(model, cli, app, r, near)
            except BaseException:                       # what was sent counts: this one if it went out, and those before
                if r.pop("asked", None):
                    note_searches(state, target_key(r), time.time())
                    m = meta.setdefault(target_key(r), {})
                    note_turn(m, r["lane"], time.time())
                    if r.get("by_episode"):
                        note_episodes(m, r, time.time())
                write_json_atomic(st_path, state)
                save_meta(model, meta)
                raise
            k += 1
            key = target_key(r)
            t = time.time()
            note_searches(state, key, t, search_cost(model, cli, app, r))   # a probe costs indexer queries like a search
            m = meta.setdefault(key, {})
            note_turn(m, r["lane"], t)
            m["pending"] = None
            if r.get("by_episode"):                     # their turn, as after a search
                note_episodes(m, r, t)
            if res["beats"] and res["approved"]:
                m.update(streak=0, next=0)
            elif r.get("answered") is not False and not (r.get("by_episode") and m["first"]):       # as settle_snoozes: a first empty look is no reason
                bump_streak(m, sw, time.time())
            print(f"  PROBE [{r['lane']}] {r['instance']} {r['title']} {r['season']}: {res['found']} found, "
                  f"{res['approved']} approved; best {res.get('score')} {res.get('tier') or ''} "
                  f"{(res.get('best') or '-')[:70]} -> " + ("would upgrade" if res["beats"] and res["approved"]
                                                             else "nothing better"))
            for x in ((near.get(key) or {}).get("reasons") or [])[:3]:
                print(f"         rejected x{x[1]}: {x[0][:90]}")
        write_json_atomic(st_path, state)
        save_meta(model, meta)
        write_json_atomic(near_p, near)
        print(f"probed {k} target(s); nothing was grabbed")
        return 0
    if not args.apply:
        return 0
    if model.c.get("connection", {}).get("method") not in ("ssh-discovery", "local"):
        print("  WARNING: " + STATIC_GUARDS_WORDS + " Those three need the local or ssh-discovery connection.")
    # verify vouches for this tool's formats on managed libraries. A library in sweep.protected_libraries has none of
    # them: its gate is the explicit listing, a reachable arr and the version gate (connect), and its client may send
    # only the search commands (Client._sweep_search_write)
    managed_in_plan = {r["instance"] for rs in plan.values() for r in rs} - prot_sweep
    if managed_in_plan or not prot_sweep:
        ver = load_json(state_path(model, "verified.json"), "verified state (run verify after the last apply)")
        if ver.get("desired_hash") != desired_hash(model):
            die("verify passed for a different tool/data/config. Run plan/apply/verify first.")
        # a library that was empty at that check locks only its own searches: its targets wait for the next check
        was_empty = (managed_in_plan & set(ver.get("empty") or [])) - set(ver.get("instances") or [])
        if was_empty:
            print(f"  not searched yet: {', '.join(sorted(was_empty))} (empty at the last config check, so its release "
                  "names weren't tested; the next check that passes with a title in it unlocks it)")
            plan = {k: [r for r in rs if r["instance"] not in was_empty] for k, rs in plan.items()}
            managed_in_plan -= was_empty
        unverified = sorted(managed_in_plan - set(ver.get("instances") or []))
        if unverified:                 # a `verify --only X` must not unlock the sweep for every other library
            die(f"verify did not cover {', '.join(unverified)}; run verify (without --only, or including them) first")
        lost, unread = formats_gone(model, clients, managed_in_plan, ver)
        if lost:
            die("; ".join(f"{lib_app_name(model, n)} ({n}) doesn't hold this tool's formats any more ({_few(x)})" for n, x in sorted(lost.items()))
                + ". Was it put back from a backup? Run the config check, then plan and apply. Nothing was searched.")
        if unread:
            print(f"  not searched in this run: {', '.join(sorted(unread))} (its formats couldn't be read just now)")
            plan = {k: [r for r in rs if r["instance"] not in unread] for k, rs in plan.items()}
    if prot_sweep & {r["instance"] for rs in plan.values() for r in rs}:
        print("  protected libraries searched (missing and cutoff lanes, and own_score where you set a number, with "
              "Radarr/Sonarr's own search): "
              f"{', '.join(sorted(prot_sweep & {r['instance'] for rs in plan.values() for r in rs}))}")
    stop = state_path(model, "sweep.stop")
    prune_sweep_history(model)
    tries, whole, ended = getattr(args, "trial", None), plan, ""      # M6-2: searches of these titles only, and no other write
    if tries:
        plan = sweep_try_plan(plan, set(tries), sweep_priority(sw))
        n_try = sum(len(rs) for rs in plan.values())
        print(f"  a try of {n_try} title(s), once" + (f"; {len(set(tries)) - n_try} can't be searched now" if n_try < len(set(tries)) else ""),
              flush=True)
    last_wait, done = None, False
    todo = interleave(plan, sweep_priority(sw))
    if sweep_priority(sw):
        print("  searched first in each turn (sweep.library_priority): " + ", ".join(
            f"{k} {v}" for k, v in sorted(sweep_priority(sw).items(), key=lambda x: (-x[1], x[0]))), flush=True)
    say_hold_strays(model, sw)
    n_held = sum(1 for rs in plan.values() for r in rs if r.get("guard"))
    print(f"  {sum(1 for rs in plan.values() for r in rs if r['skip']) - n_held} target(s) skipped for now (recently "
          f"searched, snoozed, recently grabbed), {n_held} held by the guards (sweep --preview lists them); "
          f"{len(todo)} to go", flush=True)
    lpm = {k: v for k, v in (sw.get("library_path_map") or {}).items() if not k.startswith("_")}
    batches, unclear, day = 0, 0, SweepDay(model, state)
    libs, missing_at = {r["instance"] for rs in plan.values() for r in rs}, plan_ts
    built = {}                                      # built_once: a library's formats for the check before each search
    extra, too_dear = False, {}                     # M6-4: this batch is of extra searches; what cost more than were left
    told, last_held, out_now = set(), None, []      # costly ones named in the log; the last that held others; what this batch sent

    def count_search(r, key, cost):
        """a search that went out: counted against the caps and its title stamped (the caller saves) -> its time.
        cost is less for a pack-first season that never sent its episode search"""
        t = time.time()
        out_now.append(key)
        unsent = pack_first_searches(model, r) - 1 if r.get("pack_first") and not r.get("pack_first_episodes_sent") else 0
        note_searches(state, key, t, cost - unsent, day.now())
        if extra:
            note_extra(state, r["lane"], t, cost - unsent)
        state.pop(SWEEP_WAIT_KEY + key, None)
        if r.get("oldest"):
            state[OLDEST_KEY] = t
        note_turn(meta.setdefault(key, {}), r["lane"], t, r.get("hot"), day.now())
        if r.get("by_episode"):
            note_episodes(meta[key], r, t)
        if r["lane"] == OWN_SCORE:
            own_score_note(meta[key], r, t)
        return t

    def rest(seconds):
        """nap, taking in what the owner pressed meanwhile (the page shows it once it is in sweep-meta.json)"""
        while seconds > 0 and not os.path.exists(stop):
            nap(min(30, seconds), stop)
            seconds -= 30
            take_sweep_inbox(model, meta)
    try:
        while todo and (not args.max_batches or batches < args.max_batches):
            if os.path.exists(stop):
                print("  stop file found; ending cleanly")
                ended = "stopped"
                os.remove(stop)
                break
            if stamps_to_now(state, meta):              # the clock was set back during the run
                write_json_atomic(st_path, state)
                save_meta(model, meta)
            # a lane whose share for the last 24 h is spent: its targets wait aside (parked), not one batch (and one
            # pause) at a time, and come back when its window frees a search (a CLI run can outlast a day)
            spent = {L for L in {r["lane"] for r in todo}
                     if lanes.get(L) is not None and lane_share_today(state, meta, L, day.now()) >= lanes[L]}
            ready = [r for r in todo if r["lane"] not in spent]
            parked = [r for r in todo if r["lane"] in spent]
            extra, free = False, extra_per_day(sw) - extra_used(state, day.now())[0]
            more = extra_lanes(sw)                      # M6-4: only when no title of another kind is left, also none that waits
            if not ready and free > 0 and not tries and all(r["lane"] in more for r in todo):       # for its kind's next day
                ready = [r for r in todo if r["lane"] in more and too_dear.get(target_key(r), 1) <= free]
                extra = bool(ready)
                if extra:
                    ids = {id(r) for r in ready}
                    parked = [r for r in todo if id(r) not in ids]
            if not ready:
                print(f"  every lane left has spent its share for today ({', '.join(sorted(spent))}"
                      + (f"; {extra_used(state, day.now())[0]} of {extra_per_day(sw)} extra searches used" if extra_lanes(sw) else "") + "); ending")
                ended = "the daily number of its kind of search is used up"
                done = True
                break
            try:
                with open(state_path(model, "verified.json")) as fh:
                    v2 = json.load(fh)
            except (OSError, ValueError):
                v2 = {}                                  # gone (an apply ran) or unreadable: not verified
            need = {r["instance"] for r in todo} - prot_sweep
            if (need or not prot_sweep) and (not isinstance(v2, dict) or v2.get("desired_hash") != desired_hash(model)
                                             or need - set(v2.get("instances") or [])):
                print("  verified state is gone or changed (an apply ran?), or no longer covers every library "
                      "left; stopping")
                ended = "the config check has to pass again first"
                break
            settle()
            if settle_snoozes(model, meta, sw):         # also while it waits
                save_meta(model, meta)
            why = sweep_guards(model, clients, sw, day.sent(), day.now())
            if why:
                print(f"  {now():%m-%d %H:%M} waiting: {why}", flush=True)
                g = why.split(":")[0][:60]
                if g != last_wait:                      # one line per guard spell, not one per nap
                    log_sweep(model, {"wait": why[:200], "guard": g})
                    last_wait = g
                if tries:                               # a try never waits: it ends, and the page says why
                    ended = why
                    break
                rest(min(sw["pause"], 600))
                continue
            if not tries and recent_retry_conf(sw).get("hours") and "missing" in plan and "missing" not in spent and \
                    lanes.get("missing") != 0 and time.time() - missing_at >= MISSING_AGAIN:
                missing_at, again = time.time(), False
                try:
                    again = missing_again(model, clients, sw, meta, state, plan, libs)
                except Abort:
                    raise
                except Exception as e:                  # noqa: BLE001  the list the run has is still good
                    print(f"  missing list not read again: {redact(str(e))[:120]}", flush=True)
                if again:                               # the others keep their places, and one that waits for room its first
                    plan = lane_turns(plan, meta)
                    todo = interleave({lane: rs if lane == "missing" else [r for r in todo if r["lane"] == lane]
                                       for lane, rs in plan.items()}, sweep_priority(sw))
                    todo.sort(key=lambda r: SWEEP_WAIT_KEY + target_key(r) not in state)
                    write_sweep_targets(model, plan)
                    plan_ts = time.time()
                    write_sweep_preview(model, plan, now_ts=plan_ts)
                    continue
            if cross_seed_on(model) and not tries:     # cross_seed.trigger_after_upgrade: the owner turned it on
                try:
                    cross_seed_after_upgrade(model, clients, state, True, log=lambda s_: print(s_, flush=True))
                except Abort:
                    raise
                except Exception as e:
                    print(f"  cross-seed trigger skipped: {redact(str(e))[:120]}", flush=True)
            if sw.get("repair_imports", True) and not tries:     # keep new imports scored as what was grabbed
                stamp = time.time()
                since = repair_look_back(state.get("_repair_since"), stamp)
                try:
                    k = repair_recent_imports(model, clients, utc_from_ts(since).strftime(
                        "%Y-%m-%dT%H:%M:%SZ"), True, Journal(state_path(model, "journals", f"sweep-repairs-{now():%Y%m%d}.jsonl")),
                        lambda s_: print(s_, flush=True))
                    state["_repair_since"] = stamp - 3600
                    if k:
                        print(f"  {now():%m-%d %H:%M} repaired {k} import(s) that lost their release group", flush=True)
                except Abort:
                    raise
                except Exception as e:
                    print(f"  import repair skipped: {e}", flush=True)
            # imports the arr holds as a Remux that are encodes: always looked for, set right only with
            # sweep.repair_quality (off by default; the owner turns it on)
            fix_q = sw.get("repair_quality") is True and not tries
            stamp_q = time.time()
            since_q = repair_look_back(state.get("_quality_since"), stamp_q, lambda s_: None)     # said above
            try:
                k, k_set = repair_quality_recent(
                    model, clients, utc_from_ts(since_q).strftime("%Y-%m-%dT%H:%M:%SZ"), fix_q,
                    Journal(state_path(model, "journals", f"sweep-quality-{now():%Y%m%d}.jsonl")),
                    lambda s_: print(s_, flush=True))
                if not tries:
                    state["_quality_since"] = stamp_q - 3600
                if k:
                    if not fix_q:
                        tail = "; sweep.repair_quality is off: repair-quality shows them, --apply fixes them"
                    elif k_set == k:
                        tail = "; their quality was set and they were renamed"
                    else:
                        tail = (f"; {k_set} set to their quality and renamed, {k - k_set} left as they are "
                                "(a report-only library, refused or changed since: see the lines above)")
                    print(f"  {now():%m-%d %H:%M} {k} recent import(s) held as Remux but encoded{tail}", flush=True)
            except Abort:
                raise
            except Exception as e:
                print(f"  Remux check skipped: {e}", flush=True)
            q_failed = set()
            inq = queued_targets(clients, q_failed, queue_stuck_ids(model))
            left, taken = ready, 0                     # what this batch hasn't looked at; the targets it has dealt with
            front, held, held_cost, held_at = [], None, 0, 0    # those that wait for room; the first of them, and since when
            out_now.clear()
            while left and taken < sw["batch"] and len(front) < SWEEP_LOOK_PAST:
                r, left = left[0], left[1:]
                taken += 1
                if os.path.exists(stop):        # a batch of /release searches can outlast docker's 60 s
                    raise StopRequested("before the next search of the batch")
                cli, app, _ = clients[r["instance"]]
                key = target_key(r)
                take_sweep_inbox(model, meta)
                why = owner_skips(meta, r)
                if why:
                    print(f"  {now():%m-%d %H:%M} not searched, {why}: {r['instance']} {r['title']} {r['season']}",
                          flush=True)
                    continue
                if (r["instance"], r["id"], r["season"] if app == "sonarr" else "") in inq:     # before room is made for it
                    print(f"  {now():%m-%d %H:%M} already downloading: {r['instance']} {r['title']} {r['season']}",
                          flush=True)
                    continue
                room, words = cap_room(day.sent(), sw, 1, day.now())
                if room == "full":
                    print(f"  {now():%m-%d %H:%M} {words}; the rest of this batch waits", flush=True)
                    ended = words
                    left = [r] + left
                    break
                # whether it may be searched at all comes before its cost: one that may not never makes others wait
                if r.get("hot") and hot_retries_today(meta, day.now()) >= recent_retry_conf(sw)["max_per_day"]:
                    continue                            # the retry window's own cap for today is spent
                if r["instance"] in q_failed:           # its queue wasn't read: it may be downloading already
                    print(f"  {now():%m-%d %H:%M} queue not readable, skipped for now: {r['instance']} {r['title']} "
                          f"{r['season']}", flush=True)
                    continue
                if r["lane"] in FIX_LANES and r["instance"] in prot_sweep:
                    continue                            # never: a protected library gets no fix lane
                if r["lane"] == OWN_SCORE and not (r["instance"] in own_score_numbers(sw) and
                                                   own_score_ok(model, r["instance"], sw)):
                    continue                            # never without the owner's number, nor in a Managed library
                cap = lanes.get(r["lane"])
                spent_n = lane_share_today(state, meta, r["lane"], day.now()) if cap is not None else 0
                if cap is not None and spent_n >= cap and not extra:
                    parked.append(r)                    # this lane's share for today is spent: parked, not dropped
                    continue
                cost = search_cost(model, cli, app, r)
                free = extra_per_day(sw) - extra_used(state, day.now())[0]
                if extra and cost > free:               # it waits until enough of them are free again
                    too_dear[key] = cost
                    parked.append(r)
                    continue
                room, words = may_go(day.sent(), sw, cost, held_cost, held_at, day.now())
                if room == "over":                      # left out of this run, and the page says so: it holds up nobody
                    r["skip"], r["over"] = over_cap_words(cost, words), True
                    print(f"  {now():%m-%d %H:%M} not searched, {r['skip']}: {r['instance']} {r['title']} {r['season']}",
                          flush=True)
                    write_sweep_preview(model, whole if tries else plan, now_ts=plan_ts)
                    continue
                # the last search its kind (or the retry limit) has today is the held one's too
                last_one = held and ((cap is not None and held["lane"] == r["lane"] and spent_n + 1 >= cap
                                      and not extra) or (extra and cost + held_cost > free) or (
                    held.get("hot") and r.get("hot") and
                    hot_retries_today(meta, day.now()) + 1 >= recent_retry_conf(sw)["max_per_day"]))
                if room != "ok" or last_one:            # it keeps its place, and the batch looks further
                    taken -= 1
                    front.append(r)
                    if room == "aside" and not held and key not in told:
                        told.add(key)
                        print(f"  {now():%m-%d %H:%M} costs {cost} searches, {words}: goes first in the next batch: "
                              f"{r['instance']} {r['title']} {r['season']}", flush=True)
                    # one that costs more than a whole limit has its room kept by nobody (cap_room: "over")
                    if room == "aside" and not held and all(
                            not c or cost <= c for c in (sw.get("max_searches_per_day"), sw.get("max_searches_per_hour"))):
                        held, held_cost, held_at = r, cost, wait_began(state, key)
                    if held and may_go(day.sent(), sw, 1, held_cost, held_at, day.now())[0] != "ok":
                        break                           # not even one search fits beside it
                    continue
                if lpm and r.get("path"):               # the file is gone: let the arr notice, don't search
                    lp = _map_path(r["path"], lpm)
                    if lp and not os.path.exists(lp) and tries:
                        print(f"  {now():%m-%d %H:%M} file gone, skipped (a try sends searches only): "
                              f"{r['instance']} {r['title']}", flush=True)
                        continue
                    if lp and not os.path.exists(lp) and r["instance"] in prot_sweep:
                        # a protected library gets searches only, never a Refresh: leave the title for the arr
                        print(f"  {now():%m-%d %H:%M} file gone, skipped (protected library, no refresh sent): "
                              f"{r['instance']} {r['title']}", flush=True)
                        continue
                    if lp and not os.path.exists(lp):
                        cli.post("/command", {"name": "RefreshMovie", "movieIds": [r["id"]]} if app == "radarr" else
                                 {"name": "RefreshSeries", "seriesId": r["id"]})
                        print(f"  {now():%m-%d %H:%M} file gone, refreshed instead: {r['instance']} {r['title']}",
                              flush=True)
                        continue
                why = "" if r.get("pack_first") else files_changed(model, cli, app, r, built) or \
                    lossless_now(model, r["instance"], cli, app, r, built)          # pack-first re-checks its own
                if why:
                    print(f"  {now():%m-%d %H:%M} not searched, {why}: {r['instance']} {r['title']} {r['season']}",
                          flush=True)
                    continue
                sweep_journal.target = season_key(r)    # each row names its target (Undo this search run…)
                try:
                    if r.get("pack_first"):           # sweep.skip_file_only's pack first: re-checked before each send
                        note, grabbed, pending = search_target(
                            model, cli, app, r, near, recheck=lambda _r=r, _c=cli: pack_first_now(model, _c, _r, built))
                    else:
                        note, grabbed, pending = search_target(model, cli, app, r, near)
                except Abort:          # a refused write (protected instance) stops the sweep, not just this title
                    if r.pop("asked", None):            # its interactive search had gone out: saved by the handler below
                        count_search(r, key, cost)
                        log_search(model, r, app, "searched")
                    raise
                except PackFirstHeld as e:              # nothing was sent: not counted, tried again next run
                    print(f"  {now():%m-%d %H:%M} pack-first held, nothing sent: {r['instance']} {r['title']} "
                          f"{r['season']} ({e})", flush=True)
                    continue
                except Exception as e:
                    sent = r.pop("asked", None)
                    print(f"  search failed for {r['title']} {r['season']}: {e}"
                          + (" (it was sent, so it counts as a search)" if sent else ""))
                    if sent:                            # it went out, whatever the answer: the caps count it
                        count_search(r, key, cost)
                        log_search(model, r, app, "searched")
                        write_json_atomic(st_path, state)
                        save_meta(model, meta)
                        unclear += 1
                        if unclear >= SWEEP_UNCLEAR_STOP:
                            print(f"  {unclear} searches in a row got no clear answer; ending this run", flush=True)
                            break
                    continue
                except BaseException:                   # a stop or Ctrl-C while it was out (saved below)
                    if r.pop("asked", None):
                        count_search(r, key, cost)
                        log_search(model, r, app, "searched")
                    raise
                finally:
                    sweep_journal.target = None
                unclear = 0
                t = count_search(r, key, cost)
                m = meta[key]
                m["pending"] = t if pending or grabbed else None      # a grab's download can still fail
                if r["lane"] == "badfile":              # the release searched over: is it the one that comes back?
                    m["bad"] = r.get("release") or []
                else:
                    m.pop("bad", None)
                m.pop("fix_rest", None)
                # a min-tier search that found nothing knows it right away; an answer that made no sense is no "nothing"
                if not (pending or grabbed) and r.get("answered") is not False:
                    bump_streak(m, sw, t)
                print(f"  {now():%m-%d %H:%M} {note} [{r['lane']}{', extra' if extra else ''}]: {r['instance']} {r['title']} {r['season']} "
                      f"({r['reason']})", flush=True)
                log_search(model, r, app, "grabbed" if grabbed else "searched" if pending else "nothing",
                           grabbed if isinstance(grabbed, str) else None)
                # saved after every search: a kill mid-batch (SIGKILL, a power cut) must not lose what was sent,
                # or the next run searches it again and the day's count comes up short
                write_json_atomic(st_path, state)
                save_meta(model, meta)
                last_wait = None
            todo = front + left + parked
            room, words = cap_room(day.sent(), sw, held_cost, day.now()) if held else ("ok", "")
            if room == "aside" and not out_now:         # nothing went out for it: said, on the page too
                name = f"{held['instance']} {held['title']} {held['season']}".strip()
                why = f"room for {held_cost} searches at once, {words}, for {name}"
                print(f"  {now():%m-%d %H:%M} the others wait for {name}", flush=True)
                print(f"  {now():%m-%d %H:%M} waiting: {why}", flush=True)
                if last_held != target_key(held):       # one line for each such target, not one per batch
                    log_sweep(model, {"wait": why[:200], "guard": SWEEP_HOLD_GUARD})
                    last_held, last_wait = target_key(held), SWEEP_HOLD_GUARD
            write_json_atomic(st_path, state)
            save_meta(model, meta)
            write_json_atomic(near_p, near)
            batches += 1
            if unclear >= SWEEP_UNCLEAR_STOP or tries and not out_now:       # a try ends with the first batch that sent nothing
                ended = ended or "3 searches in a row got no clear answer" * (unclear >= SWEEP_UNCLEAR_STOP)
                break
            if todo and (not args.max_batches or batches < args.max_batches):
                rest(sw["pause"])
    except StopRequested as e:
        print(f"  {'SIGTERM' if isinstance(e, Terminated) else 'stop file found'} ({e}); ending cleanly", flush=True)
        ended = "stopped"
        write_json_atomic(st_path, state)
        save_meta(model, meta)
        write_json_atomic(near_p, near)
        if isinstance(e, Terminated):
            raise
        try:
            os.remove(stop)
        except FileNotFoundError:
            pass
    except BaseException:
        # a refused write, a crash or Ctrl-C mid-batch: the searches already sent are recorded, so the next run
        # doesn't send them again (and a snooze settled this batch isn't lost)
        try:
            write_json_atomic(st_path, state)
            save_meta(model, meta)
            write_json_atomic(near_p, near)
        except Exception as e:                          # noqa: BLE001  the first error is the one to show
            print(f"  sweep state not saved ({e})", flush=True)
        raise
    if tries and ended and todo:
        print(f"  {SWEEP_TRY_ENDED}{ended}", flush=True)
    if unclear < SWEEP_UNCLEAR_STOP and (done or not todo):
        print(f"  {SWEEP_NOTHING_LEFT}")
    print("sweep run finished (state saved; run again to continue)")
    return 0


