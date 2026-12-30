# ================================================================= Queue → Strikes (1.0.7)
# each download queue cleaning has counted strikes on, newest first, with when it would be removed. Read-only: the
# times come from the last queue check's report (arrtool keeps the last STRIKE_LOG_SHOWN strikes per download)
STRIKE_PILL = {"failed_import": "p-bad", "fake": "p-bad", "malware": "p-bad", "missing_files": "p-bad",
               "stalled": "p-warn", "slow": "p-warn", "low_availability": "p-warn", "metadata_stuck": "p-mut"}
STRIKE_WORDS = {"failed_import": "Failed import", "fake": "Fake", "malware": "Malware", "missing_files": "Files missing",
                "stalled": "Stalled", "slow": "Slow", "low_availability": "Low availability",
                "metadata_stuck": "Metadata"}
STRIKES_RECENT = 5


def strike_pill(cat):
    cat = str(cat or "")
    return (f"<span class='pill {STRIKE_PILL.get(cat, 'p-mut')}'>"
            f"{_e(STRIKE_WORDS.get(cat, cat.replace('_', ' ') or '?'))}</span>")


def strike_entries(rep):
    """the queue report's rows with strikes, newest strike first: [(latest epoch or 0, row, [(epoch, cat, n)])]"""
    rows = (rep or {}).get("rows") if isinstance(rep, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("strikes"), int) or isinstance(r.get("strikes"), bool) \
                or r["strikes"] < 1 or not r.get("strikes_need"):
            continue
        log = []
        for x in r.get("strike_log") if isinstance(r.get("strike_log"), list) else []:
            if isinstance(x, (list, tuple)) and len(x) == 3 and isinstance(x[0], (int, float)) \
                    and not isinstance(x[0], bool):
                log.append((float(x[0]), str(x[1])[:30], _int(x[2])))
        log.sort(key=lambda e: e[0], reverse=True)
        out.append((log[0][0] if log else 0, r, log))
    out.sort(key=lambda e: e[0], reverse=True)
    return out


REMOVALS_PAUSED = "Not removed while removals are paused"


def paused_sentence(hold):
    """queue_apply_hold's "removals paused: …" as a sentence of its own"""
    t = str(hold or "")
    return t[:1].upper() + t[1:] + ("" if t[-1:] in ".!?)" else ".")


REPORT_ONLY_WORDS = "a Read only library: queue cleaning only reports here"


def queue_stays_words(r, sets=None):
    """why a removal leaves this download in its client ("" when a torrent goes with its files, or for no torrent).
    sets: the queue report's settings"""
    sets, torrent = sets if isinstance(sets, dict) else {}, r.get("protocol") == "torrent"
    if torrent and sets.get("remove_from_client") is False:
        return "removing torrents from the client is off"
    if r.get("keep_in_client"):
        return keep_in_client_words(r["keep_in_client"])
    return "its indexer is on your list of trackers to keep seeding" \
        if torrent and r.get("indexer") and r["indexer"] in _lst(sets.get("keep_in_client_indexers")) else ""


def strike_stays(r, sets=None):
    """the Strikes page: what stays in the download client when this download is (or was) removed, in a sentence, or ""
    (nothing stays, or it isn't removed)"""
    if r.get("removed") is not True and (r.get("report_only") or not (r.get("act") or r.get("waiting") or r.get("held"))):
        return ""
    if r.get("protocol") == "usenet":
        return "Only leaves the queue: its files stay in the download client."
    why = queue_stays_words(r, sets)
    if r.get("stays") and r.get("removed") is not True:
        limit = " Queue cleaning takes such a torrent out only when you set a limit for how far along it may be (Settings → " \
                "Rules → Queue cleaning rules → Leave alone past), and only below it." \
            if any(w in why for w in (arrtool.NOT_TORRENT_FOLDER_WORDS, arrtool.UNFINISHED_WORDS)) and not (sets or {}).get("never_above_percent") else ""
        return f"Stays in the queue too until it finishes: its torrent has to stay in the client ({why}).{limit}"
    return f"Only leaves the queue: the torrent stays in the client ({why})." if why else ""


def strike_when(r, hold, at=None):
    """when queue cleaning would remove this download, in words (when it did, once that check took it off: APPS-5)"""
    if r.get("removed") is True:
        return "removed" + queue_at_words(at)
    if r.get("report_only"):
        return "never: it is in a Read only library"
    if r.get("held"):
        return f"not removed: {str(r['held'])[:200]}"
    if str(hold or "").startswith("removals paused") and (r.get("act") or r.get("waiting")):
        return REMOVALS_PAUSED[:1].lower() + REMOVALS_PAUSED[1:]
    if r.get("act"):
        return "on the next run" if hold is None else "on the next run once removals are on (Settings → Schedule)"
    if not r.get("waiting"):
        return "never: removing this kind is off (Settings → Rules → Queue cleaning)"
    more = max(0, _int(r.get("strikes_need")) - _int(r.get("strikes")))
    parts = [plural(more, "more strike")] if more else []
    first, now = local_dt(r.get("first_seen")), local_dt(at)
    if first and now and isinstance(r.get("hours_need"), (int, float)):
        left = float(r["hours_need"]) - (now - first).total_seconds() / 3600
        if left > 0:
            parts.append(f"{int(-(-left // 1))} more h" if left >= 1 else "under an hour more")
    if r.get("idle_need"):
        # stall_min_days: no hour is given, any activity starts that wait again
        parts.append(f"{plural(_int(r['idle_need']), 'day')} without activity (now {_num_txt(r.get('idle_days'))})")
    return "after " + " and ".join(parts) if parts else "on the next run that counts it"


# ---- 1.3.0: the Queue page is one list. Each download says what it does now, and what comes next with a time
QUEUE_GROUPS = (("needs", "Needs you"), ("stuck", "Stuck"), ("left", "Left behind"), ("downloading", "Downloading"),
                ("new", "Just added"))
QUEUE_GOING_ON = ("will_resolve", "unpacking", "early")      # nothing is stuck there: they stand under Downloading


def queue_group(cat):
    """the group of the Queue page's list that a category of the report stands in"""
    return "needs" if cat == "needs_you" else "downloading" if cat in QUEUE_GOING_ON else "stuck"


def queue_just_added(r, at, every=None):
    """a download that came in after the queue check before the report's own (at): nothing is known of it yet"""
    a, d = local_dt(r.get("added")), local_dt(at)
    return bool(a and d and (d - a).total_seconds() < 3600 * (every or 0.5))


def queue_due(r, nxt, every=None, at=None):
    """when queue cleaning takes this download off, by its job's own schedule: the first run with all its strikes and its
    hours. None: it can't be told. nxt: the job's next run. every: the hours between two"""
    if not nxt:
        return None
    more = 0 if r.get("act") else max(0, _int(r.get("strikes_need")) - _int(r.get("strikes")) - 1)
    first = local_dt(r.get("first_seen"))
    left = 0.0 if r.get("act") or not first or not isinstance(r.get("hours_need"), (int, float)) else \
        (first - nxt).total_seconds() / 3600 + r["hours_need"]
    if not every:
        return nxt if not more and left <= 0 else None
    return nxt + datetime.timedelta(hours=every * max(more, int(-(-left // every)) if left > 0 else 0))


def queue_about(d, now):
    """"about 17:44" today, else "about Jan 1" ("" when it isn't known)"""
    return "" if not d else f"about {d:%H:%M}" if d.date() == now.date() else f"about {d:%b} {d.day}"


def queue_now_words(r):
    """what the download does now, in its client's own words: "Stalled: nothing is coming in, 35%, no seeders" """
    qb = r.get("qb") if isinstance(r.get("qb"), dict) else {}
    if not qb.get("state"):
        return sentence({"downloading": "downloading", "queued": "queued", "paused": "paused", "warning": "the client reports a warning",
                         "failed": "failed"}.get(str(r.get("status") or ""), ""))
    p = qb.get("progress")
    pct = f"{int(p * 100)}%" if isinstance(p, (int, float)) and not isinstance(p, bool) and 0 <= p <= 1 else ""
    seeds = qb_seeds_words(qb.get("num_seeds")) if qb.get("num_seeds") is not None else ""
    return sentence(", ".join(x for x in (qb_state_words(qb["state"]), pct, seeds) if x)) + (
        f" ({qb['client'][:60]})" if isinstance(qb.get("client"), str) else "")


# what saves a download that still waits, after its time
QUEUE_IF = {"stalled": " if nothing comes in", "metadata_stuck": " if nothing comes in", "slow": " if it is still slow"}


def queue_next_words(r, ctx):
    """what comes next for one download of the report, in one sentence with its time. ctx: {"hold": why queue cleaning removes
    nothing (None: it does), "nxt", "every", "at", "now", "sets", "app"}"""
    cat, sets, arr = str(r.get("category") or ""), ctx.get("sets") or {}, queue_app(r, ctx.get("libs"))
    ends = r["ends"] if isinstance(r.get("ends"), dict) else None
    qb = r.get("qb") if isinstance(r.get("qb"), dict) else {}
    client = str(qb.get("client") or r.get("client") or "the download client")[:60]
    if not cat:
        nxt = queue_about(ctx.get("nxt"), ctx["now"])
        return f"Looked at in the next check{f', {nxt}' if nxt else ''}" if ctx.get("new") else "Nothing to do"
    if r.get("removed") is True:
        return f"Removed{queue_at_words(ctx.get('at'))}" + _queue_after(ends, r, client)
    if cat == "needs_you":
        return "Waits for you"
    if cat == "client_error":
        return f"Stays until you fix it in {client}"
    if r.get("report_only") or cat == "will_resolve" or cat == "early":
        return "Stays in a Read only library: queue cleaning only reports here" if r.get("report_only") else \
            f"{arr} imports it once the title is known" if cat == "will_resolve" else "Stays: check the release yourself"
    if cat == "unpacking":
        return "Stays while it unpacks"
    hold = ctx.get("hold")
    paused = str(hold or "").startswith("removals paused")
    off = "" if hold is None else ". Removals are off"
    give = local_dt(r.get("give_up_at"))
    if r.get("stays") and (r.get("act") or r.get("waiting") or r.get("held")):
        return f"Stays in the queue until it finishes: its torrent has to stay in {client} ({queue_stays_words(r, sets)})"
    if paused and give and r.get("held"):
        return REMOVALS_PAUSED
    if give and r.get("held"):
        pct = str(r["held"]).split(",")[0]
        lim = f"{sets['never_above_percent']:g}%" if isinstance(sets.get("never_above_percent"), (int, float)) else "own"
        return (f"{'Removed' if hold is None else 'Would be removed'} {queue_about(give, ctx['now'])} if nothing comes in: "
                f"{pct}, over your {lim} limit{off}")
    if r.get("held"):
        return f"Stays for now: {re.sub(r'^ignored: ', 'ignored by ', str(r['held'])[:300])}"
    if not r.get("act") and not r.get("waiting"):
        return "Stays: removing this kind is off"
    if paused:
        return REMOVALS_PAUSED                       # 1.1.6 (S2-2): nothing is promised then, no time either
    if r.get("idle_need"):
        when = f"after {plural(_int(r['idle_need']), 'day')} without activity"
    else:
        when = queue_about(queue_due(r, ctx.get("nxt"), ctx.get("every"), ctx.get("at")), ctx["now"]) if hold is None else ""
        when = when or ("at the next check" if r.get("act") else strike_when(r, None, ctx.get("at")))
    gone = ends["client"] if ends else not (r.get("keep_in_client") or r.get("protocol") == "usenet" or queue_stays_words(r, sets))
    lead = ("Removed" if hold is None else "Would be removed") if gone else \
        ("Leaves" if hold is None else "Would leave") + f" {arr}'s queue"
    n, need = _int(r.get("strikes")), _int(r.get("strikes_need"))
    count = f". Strike {n} of {need}" if need and n < need and not r.get("act") else ""
    return (f"{lead} {when}" + (QUEUE_IF.get(cat, " if nothing changes") if r.get("waiting") else "")
            + _queue_after(ends, r, client, gone, sets) + count + off)


def _queue_after(ends, r, client, gone=None, sets=None):
    """what a removal does besides, as the end of its sentence"""
    if gone is None:
        gone = ends["client"] if ends else not r.get("keep_in_client")
    usenet = r.get("protocol") == "usenet"
    stay = "" if gone else f". Its files stay in {client}" if usenet else f" but stays in {client}" + (
        f": {queue_stays_words(r, sets)}" if queue_stays_words(r, sets) else "")
    if not ends:
        return stay
    after = "Blocklisted and searched again" if ends.get("search") else \
        "Blocklisted, not searched again" if ends.get("block") else "Not blocklisted, not searched again"
    return f"{stay}. {after}" + (f" ({r['no_research']})" if r.get("no_research") else "")


def queue_left_next(x, hold=None):
    """what comes next for a torrent only the client has: x["left"] is there while queue cleaning cleans those up itself"""
    where, left = str(x.get("client") or "the download client")[:60], x.get("left") if isinstance(x.get("left"), dict) else None
    arr = arr_word((x.get("took_off") or {}).get("instance")) if isinstance(x.get("took_off"), dict) else "Radarr/Sonarr"
    if left and left.get("removed"):
        return "Removed with its data. " + ("Blocklisted and searched again" if left.get("blocked") else
                                            f"Not blocklisted: {left.get('not_blocked') or 'not known why'}")
    if left and left.get("error"):
        return f"Could not be removed: {left['error']}"
    if left and left.get("act"):
        return "Removed at the next check, with its data" if hold is None else "Would be removed, with its data. Removals are off"
    if left and left.get("waiting"):
        n, need = _int(left.get("strikes")), _int(left.get("strikes_need"))
        return f"Queue cleaning removes it if it stays stalled ({queue_wait_words(left['waiting']) if n >= need else f'strike {n} of {need}'})"
    held = f". Queue cleaning leaves it there: {left['held']}" if left and left.get("held") else ""
    if x.get("left_kind") == "finished":
        return f"{arr} won't import it by itself: import it there, or remove it in {where}"
    return f"{arr} no longer waits for it. Remove it in {where} if you don't want it{held}"


def strikes_left_words(rows, on, at=None, leaves="", most=0):
    """1.1.5: when queue cleaning takes a season's waiting downloads off, one line for them all ("Removed in about 2 to
    5 h"), counted as strike_when counts each. on: removals are on. leaves: whose queue they leave while the download itself
    stays in the client ("Sonarr": "Would leave Sonarr's queue in about …"). most: the most removals in a run, a safety
    stop. "" when a row has no strikes to count"""
    if any(r.get("report_only") for r in rows):
        return "Stays: queue cleaning only reports in a Read only library"
    hours, short = [], []
    for r in rows:
        first, now = local_dt(r.get("first_seen")), local_dt(at)
        if not r.get("waiting") or not _int(r.get("strikes_need")):
            return ""
        short.append(max(0, _int(r.get("strikes_need")) - _int(r.get("strikes"))))
        need = r.get("hours_need") if isinstance(r.get("hours_need"), (int, float)) else 0
        if need and not (first and now):
            return ""
        hours.append(max(0.0, need - (now - first).total_seconds() / 3600) if need else 0.0)
    lo, hi = (int(-(-x // 1)) for x in (min(hours), max(hours)))
    lead, more = ("Leaves" if on else "Would leave") + f" {leaves}'s queue" if leaves else \
        "Removed" if on else "Would be removed", max(short)
    if most and len(rows) > most:
        return f"Stays: more than {most} at once is the safety stop (Most removals a run)"
    idle = max((_int(r.get("idle_need")) for r in rows), default=0)
    if idle:
        return (f"{lead} only after {plural(idle, 'day')} without activity"
                + (f" and {'up to ' if more > 1 else ''}{plural(more, 'more strike')}" if more else ""))
    if not hi and not more:
        return f"{lead} on the next run that counts them"
    when = f" in about {f'{lo} to ' if 0 < lo < hi else ''}{hi} h" if hi else ""
    if hi and not lo:
        # one's hours are done: gone on the next run when its strikes are too. The rest's are the last's
        now_ = any(not h and not s for h, s in zip(hours, short))
        when = f" from the next run on, the last in about {hi} h" if now_ else f" in up to about {hi} h"
    if not when:
        return f"{lead} after {plural(more, 'more strike')} at most"
    return lead + when + (
        f" ({'each needs' if all(short) else 'some need'} {'up to ' if more > 1 else ''}{plural(more, 'more strike')} "
        "too)" if more else "")


def strike_count_words(r):
    """a download's strikes against its limit: "7 (limit 3)" (1.1.2 live review, core-10)"""
    return f"{_int(r.get('strikes'))} <span class=mut>(limit {_int(r.get('strikes_need'))})</span>"


def strike_restarts(r):
    """1.1.3 (OPS-8): how many times this download's strikes started again, among the last checks the report holds: a
    check on the same reason that counts no higher than the one before it"""
    log = sorted((x for x in r.get("strike_log") or [] if isinstance(x, (list, tuple)) and len(x) == 3
                  and isinstance(x[0], (int, float)) and not isinstance(x[0], bool)), key=lambda x: x[0]) \
        if isinstance(r.get("strike_log"), list) else []
    return sum(1 for a, b in zip(log, log[1:]) if str(a[1]) == str(b[1]) and _int(b[2]) <= _int(a[2]))


STRIKE_RESTART_MIN = 3


def strike_restart_words(r):
    """why a download's strikes stay low check after check ("" when they don't): "" too once it has the strikes it
    needs"""
    n = strike_restarts(r)
    if r.get("category") != "stalled" or n < STRIKE_RESTART_MIN or r.get("act") or r.get("held") or \
            _int(r.get("strikes")) >= _int(r.get("strikes_need")):
        return ""
    return (f"its strikes started again {n} times in the last {len(r['strike_log'])} checks: it moves a little between "
            "them, and any progress starts them over")


def strike_restart_html(r):
    w = strike_restart_words(r)
    return (f"<div class='mut qnote'>{_e(w[:1].upper() + w[1:])}. To ignore small moves, set <a href='"
            f"{_e(SCHEDULE_LINKS['qrules'])}'>Progress to reset strikes</a> to 1%.</div>") if w else ""


def _strike_time(ts, now=None):
    """V12: the app's own time words (today 05:00, 12 min ago; the full date on hover), never a mono ISO stamp"""
    d = local_dt(ts) if ts else None
    if not d:
        return "<td class=mut>-</td>"
    nd = local_dt(now if now is not None else time.time())
    day, dot, ago = when_rel_html(d.isoformat(timespec='seconds'), nd).partition(" · ")
    return f"<td class=stt><span class=nw>{day}{dot.rstrip()}</span>{f' <span class=nw>{ago}</span>' if ago else ''}</td>"


def render_strike_recent(rep, hold, filtered=False):
    """Queue: a short Recent strikes card, with View all. A download that check already removed is not in it. filtered:
    the Queue's filters are on, so View all names no count (the Strikes page lists every one)"""
    ents = [e for e in strike_entries(clean_report("queue", rep) if isinstance(rep, dict) else None)
            if not queue_gone(e[1])]
    if not ents:
        return ""
    # the download first: on a phone each row is a card headed by its title, not by a time
    # 1.1.2 live review (core-10, mobile-8): the release under the title, so two strikes on one title can be told
    # apart, the count against its limit in words ("7 (limit 3)"), and at or past its limit why it is still there
    def strikes_td(r):
        n, need = _int(r.get("strikes")), _int(r.get("strikes_need"))
        why = (f"<br><span class='mut small'>{_e(strike_when(r, hold, (rep or {}).get('at')))}</span>"
               if need and n >= need and not r.get("act") else "")
        return f"<td class=num>{strike_count_words(r)}{why}</td>"

    def season_tr(es):
        """1.1.5: one season's downloads stuck for one reason, as Queue groups them: one line, its newest strike"""
        r, got = es[0][1], sorted(_int(e[1].get("strikes")) for e in es)
        n = str(got[0]) if got[0] == got[-1] else f"{got[0]} to {got[-1]}"
        return (f"<tr><td>{_e(r.get('title'))} S{queue_season(r):02d}<br><span class=mut>{_e(r.get('instance'))}</span>"
                f"<div class=mut>{plural(len(es), 'download')}</div></td><td>{strike_pill(r.get('category'))}</td>"
                f"<td class=num>{n} <span class=mut>(limit {_int(r.get('strikes_need'))})</span></td>{_strike_time(es[0][0])}</tr>")

    def season_key(e):
        r, sn = e[1], queue_season(e[1])
        return (r.get("instance"), _int(r.get("seriesId")), sn, r.get("category"), _int(r.get("strikes_need"))) \
            if sn is not None and _int(r.get("seriesId")) > 0 else None
    trs = "".join(season_tr(es) if len(es) > 1 else f"<tr><td>{_e(r.get('title'))}<br><span class=mut>{_e(r.get('instance'))}</span>"
                  + (f"<div class='mut rel'>{wrap_name(str(r.get('release'))[:200])}</div>" if r.get("release") else "")
                  + f"</td><td>{strike_pill(r.get('category'))}</td>{strikes_td(r)}{_strike_time(ts)}</tr>"
                  for es in season_groups(ents, season_key)[:STRIKES_RECENT] for ts, r, _ in es[:1])
    return (f"<section id=q-strikes class=strikecard><h2>Recent strikes</h2><p class=mut>A strike is one check that still finds a download stuck.</p><table class=strikes><tr>"
            "<th>download</th><th>reason</th><th class=num>strikes</th><th>last strike</th></tr>"
            f"{trs}</table><p><a href='/queue/strikes'>View all {'downloads' if filtered else plural(len(ents), 'download')} with strikes →"
            "</a></p></section>")


def render_queue_strikes(rep, hold, libs=None):
    """Queue → Strikes: every download with strikes, newest first, each strike's time, and when it would go. Each
    title opens its title page (libs: the config's libraries) and its row on Queue (R14-F16)"""
    rep = clean_report("queue", rep) if isinstance(rep, dict) else None
    ents = strike_entries(rep)
    intro = ("<p class=mut>Each failed check on a stuck download is a strike. Queue cleaning removes a download once "
             "it has the strikes and hours its rules ask for. In a Read only library it only reports. Nothing is "
             "changed from this page.</p>")
    if not rep:
        return page("Strikes", intro + empty_state("No queue check yet", "Strikes are counted by queue cleaning's "
                                                   "runs.", "queue-clean", "/queue/strikes"))
    if not ents:
        return page("Strikes", intro + all_clear("No strikes.", f"No download has a strike at the last check "
                                                                f"({when_text(rep.get('at'))}).")
                    + queue_look_html(rep, "/queue/strikes", when=False))
    # APPS-5: what is still in the queue first, then what that check already removed, under a heading of its own
    trs, done, kept = [], [], queue_kept(rep)
    nd = local_dt(time.time())
    for ts, r, log in ents:
        times = "".join(f"<li><span class=nw title='{d:%Y-%m-%d %H:%M}'>{_e(short_when(d, nd))}</span> "
                        f"{strike_pill(c)} <span class=mut>strike {n}</span></li>"
                        for t, c, n in log for d in [local_dt(t)] if d)
        qhref = page_url("/queue", q=str(r.get("title") or "")[:100] or None)
        (done if queue_gone(r) else trs).append(f"<tr><td>{title_link(r.get('title'), r.get('instance'), queue_item(r), libs)}"
                   f" <a class=small href='{_e(qhref)}'>On Queue →</a><br><span class=mut>{_e(r.get('instance'))} · "
                   f"{wrap_name(str(r.get('release') or '')[:200])}</span>"
                   + strike_restart_html(r)
                   + (f"<details class=slog><summary>{plural(len(log), 'check')} that found it stuck</summary><ul>{times}</ul></details>"
                      if times else "") +
                   f"</td><td>{strike_pill(r.get('category'))}</td>"
                   f"<td class=num>{strike_count_words(r)}</td>{_strike_time(ts)}"
                   f"<td>{_e(strike_when(r, hold, kept.get(str(r.get('instance'))) or rep.get('at')))}"
                   + (f"<div class=mut>{_e(stays)}</div>" if (stays := strike_stays(r, rep.get("settings"))) else "")
                   + "</td></tr>")
    head = ("<table class=strikes><tr><th>download</th><th>reason</th><th class=num>strikes</th>"
            "<th>last strike</th><th>removed when</th></tr>")
    if str(hold or "").startswith("removals paused"):
        intro += f"<section class=warn id=strikes-paused><p>{_e(paused_sentence(hold))}</p><p><a class='btn small' href='/queue'>Queue →</a></p></section>"
    return page("Strikes", intro + queue_look_html(rep, "/queue/strikes")
                + (f"<p class=mut>{queue_kept_html(rep)}</p>" if kept else "")
                + (head + "".join(trs) + "</table>" if trs else
                   all_clear("No strikes left.", "Every download with a strike was removed by that check."))
                + (fold_section("strikes-removed", f"Removed{_e(queue_at_words(rep.get('at')))}",
                                "<p class=mut>That check took these off the queue.</p>" + head + "".join(done)
                                + "</table>", count=len(done), open_=not trs) if done else ""))


QUEUE_BACK_RX = re.compile(r"^/queue\?(?=[a-z])(q=[A-Za-z0-9%._~-]{1,1200})?(&?lib=[A-Za-z0-9%._~-]{1,100})?"
                           r"(&?kind=[a-z0-9_]{1,30})?(&?proto=(?:torrent|usenet))?(&?sort=[a-z]{1,20})?"
                           r"(&?dir=(?:asc|desc))?(&?open=[a-z_]{1,30})?\Z")
QUEUE_OPEN_RX = re.compile(r"^[a-z_]{1,30}\Z")


def queue_back_base(q):
    """the Queue as filtered (q, lib, kind, proto), sorted (sort, dir) and with its open group (open: R2-E,
    S02-R2-18), for a row button's way back; /queue when that isn't plain"""
    q = q or {}
    srt = q.get("sort") if re.match(r"^[a-z]{1,20}\Z", str(q.get("sort") or "")) else None
    b = page_url("/queue", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"),
                 proto=q.get("proto") if q.get("proto") in ("torrent", "usenet") else None, sort=srt,
                 dir=q.get("dir") if srt and q.get("dir") in ("asc", "desc") else None,
                 open=q.get("open") if QUEUE_OPEN_RX.match(str(q.get("open") or "")) else None)
    return b if b == "/queue" or QUEUE_BACK_RX.match(b) else "/queue"


def queue_remove_landing(back, loc):
    """R2-E (S02-R2-18): where Remove… on a Queue row lands after it is done: the group it was pressed in (open=, kept
    by queue_back_base), open, at that group's heading (#q-<group>), not the top of the page. loc: the flash_to
    Location; anything but a Queue back with an open group keeps it"""
    base = str(back or "").partition("#")[0]
    m = re.search(r"[?&]open=([a-z_]{1,30})(?:&|\Z)", base)
    if not m or not QUEUE_BACK_RX.match(base) or not str(loc).endswith("#msg"):
        return loc
    return str(loc)[:-len("#msg")] + "#q-" + m.group(1)


# R14-F6: Upgrades as filtered (its text, library, kind, when, show and sort), a row button's way back; the order
# upgrades_back_base writes them in, percent-encoded values only
UPGRADES_BACK_RX = re.compile(r"^/upgrades\?(?=[a-z])(q=[A-Za-z0-9%._~-]{1,1200})?(&?lib=[A-Za-z0-9%._~-]{1,100})?"
                              r"(&?kind=(?:real|legacy))?(&?within=(?:24h|7d))?(&?show=(?:down|grew|sound))?"
                              r"(&?sort=[a-z]{1,20})?(&?dir=(?:asc|desc))?(&?all=1)?\Z")


def upgrades_back_base(q):
    """Upgrades as filtered, for a row button's way back; /upgrades when that isn't plain"""
    q = q or {}
    srt = q.get("sort") if q.get("sort") in UPGRADE_SORTS and q.get("sort") != "date" else None
    b = page_url("/upgrades", q=q.get("q"), lib=q.get("lib"),
                 kind=q.get("kind") if q.get("kind") in UPGRADE_FLAG_FILTERS else None,
                 within=q.get("within") if q.get("within") in UPGRADE_WITHIN else None,
                 show=q.get("show") if q.get("show") in UPGRADE_SHOWS else None, sort=srt,
                 dir=q.get("dir") if srt and q.get("dir") in ("asc", "desc") else
                 "asc" if q.get("dir") == "asc" else None,
                 all="1" if q.get("all") == "1" else None)       # R2-E (S07-05): Show all is kept
    return b if b == "/upgrades" or UPGRADES_BACK_RX.match(b) else "/upgrades"


def ignore_words(days, undo=True, tied=""):
    """the flash after a To fix row's Hide / Show again (undo: the flash carries the Undo button; tied: hide_tied)"""
    later = ("Undo below, or later: the Hidden link above the list → Show again." if undo else
             "Show it again from the Hidden link above the To fix list.")
    return {"0": "Shown again: the row is back on its list.",
            "forever": f"Hidden {HIDE_UNTIL.get(tied, 'for good')}. {later}"}.get(
                days, f"Hidden for {days} days{', or ' + HIDE_UNTIL[tied] if tied in HIDE_UNTIL else ''}. It comes back by "
                      f"itself. {later}")


def run_now_words(job, msg, back=None):
    """the flash after Run now / Refresh / Verify / Drift: what was queued, and where to watch it"""
    if job == RECHECK_APPS:
        return f"Checking again: {msg} queued. They run within a minute; this page updates when they are done."
    if RUN_ALL_RX.match(str(job or "")):
        return str(msg or "")
    try:
        name = job_label(job)[0]
    except Exception:
        name = str(job)
    m = str(msg or "").strip()
    if "already" in m.lower():
        return f"{name} is already queued or running. This page updates when it is done."
    if str(back or "").startswith("/system/tasks"):
        return f"{name} queued: its row below shows it as queued, then running. It starts within a minute."
    return (f"{name} queued. It runs within a minute; this page updates when it is done. Watch it on Tasks "
            "(System → Tasks).")


class FlashText(str):
    """a flash message (its plain sentence), plus the exact error it came from (said_with's second part), the one
    fix link (a FLASH_FIXES key) and the Undo button its code named"""
    fix = ""
    undo = None
    detail = ""
    form = None              # the fields of a refused form, to fill it in again (Profiles, 1.1.3)


# the places a flash may link to: fixed addresses, picked by key. A request never supplies an address.
FLASH_FIXES = {
    "keys": ("/settings?tab=keys", "Keys"),
    "login": ("/settings?tab=login", "Set a page password"),
    "schedule": ("/settings?tab=schedule", "Settings → Schedule"),
    "config_backups": ("/settings?tab=general#config-backups", "Config backups"),
    "changes": ("/changes", "Changes to apply"),
    "changes_review": ("/changes", "Review and apply on Changes →"),
    "queue_rules": ("/settings?tab=rules&open=queue_clean#int-queue_clean", "Queue cleaning rules"),
    "activity": ("/activity", "Activity log"),
    "service_log": ("/system/logs?job=service", "Service log"),
    "apps": ("/apps#unreachable", "Apps"),
    "libraries": ("/settings?tab=libraries", "Settings → Libraries"),
    "tasks": ("/system/tasks", "Tasks"),
    "notify_test": ("/settings?tab=notifications#notify-targets", "Notifications → Send test"),
    "ls_libraries": ("/settings?tab=rules&open=leaving_soon#ls-libraries", "Leaving Soon's libraries"),
    "organize": ("/ladder", "the Ladder"),
}
# a flash's one button instead of a link: an existing read-only POST, fixed path and no fields (Run plan only reads
# the arrs and writes a plan file)
FLASH_FIX_BUTTONS = {"replan": ("/changes/plan", "Run plan again")}
# words in a message that name one of those places (the code's own wording), for messages raised without a fix key
FLASH_FIX_WORDS = (("Leaving Soon's libraries (Settings → Rules)", "ls_libraries"), ("on the Ladder pick", "organize"), ("on the Ladder (Your own ranks", "organize"), ("Staged as Keep this copy on Changes", "changes_review"), ("waiting on Changes", "changes"), ("Queue cleaning rules", "queue_rules"),
                   ("Config backups", "config_backups"),
                   ("Settings → Schedule", "schedule"),
                   ("service.jobs.", "schedule"), ("password first", "login"), ("page password", "login"),
                   ("Activity log", "activity"), ("Settings → Login", "login"), ("Settings → Keys", "keys"),
                   ("Settings → Libraries", "libraries"), ("Check Apps.", "apps"))
_FLASH_JOB_RX = re.compile(r"^schedule:([a-z0-9-]{1,40})\Z")
# 3.15: "key:<VARIABLE>" links to that variable's row on Settings → Keys (the name shape the Keys page accepts)
_FLASH_KEY_RX = re.compile(r"^key:([A-Z][A-Z0-9_]{1,63})\Z")


FLASH_HERE = "here"         # a flash whose way out is on the page it is shown on: no link is guessed for it


def flash_text(msg, fix="", undo=None):
    """FlashText for msg: fix kept only when it is a known key, FLASH_HERE or schedule:<job> (else guessed from the words), undo
    only in its shapes: ("hide", row id, a To fix back that hide_back accepts), ("bulk", undo_fix_bulk's token, the same)"""
    plain, detail = split_said(msg)
    t = FlashText(plain)
    t.detail = detail[:ERR_DETAIL_MAX]
    m = _FLASH_JOB_RX.match(str(fix or ""))
    if fix in FLASH_FIXES or fix in FLASH_FIX_BUTTONS or fix == FLASH_HERE or (m and m.group(1) in JOB_ORDER) \
            or _FLASH_KEY_RX.match(str(fix or "")):
        t.fix = fix
    else:
        t.fix = next((k for w, k in FLASH_FIX_WORDS if w in t), "")
    if isinstance(undo, tuple) and len(undo) == 3 and undo[0] == "hide" and isinstance(undo[1], str) \
            and 0 < len(undo[1]) <= 400 and hide_back(undo[2]) == undo[2]:
        t.undo = undo
    if isinstance(undo, tuple) and len(undo) == 3 and undo[0] == "bulk" and BULK_UNDO_RX.match(str(undo[1])) \
            and hide_back(undo[2]) == undo[2]:
        t.undo = undo
    return t


def flash_fix_html(t):
    """the fix link (and Undo button) a flash carries: an address from FLASH_FIXES, never from the request"""
    out = []
    fix = getattr(t, "fix", "") or ""
    m = _FLASH_JOB_RX.match(fix)
    if m:
        out.append(f"<a class='btn small' href='{schedule_href(m.group(1))}'>Settings → Schedule</a>")
    elif _FLASH_KEY_RX.match(fix):
        out.append(f"<a class='btn small' href='/settings?tab=keys#key-{_e(fix[4:])}'>Keys →</a>")
    elif fix in FLASH_FIXES:
        href, label = FLASH_FIXES[fix]
        out.append(f"<a class='btn small' href='{_e(href)}'>{_e(nav_words(label))}</a>")
    elif fix in FLASH_FIX_BUTTONS:
        path, label = FLASH_FIX_BUTTONS[fix]
        out.append(post_form(path, {}, label, "small"))
    u = getattr(t, "undo", None)
    if u and u[0] == "bulk":
        out.append(post_form(BULK_HIDE_POST, {"days": "show", "undo": u[1], "back": u[2]}, "Undo: show them again", "small"))
    elif u:
        out.append(post_form("/fix/ignore", {"id": u[1], "days": "0", "back": u[2]}, "Undo: show it again", "small"))
    return f"<div class='pline flashfix'>{' '.join(out)}</div>" if out else ""


def flash_err_parts(err):
    """(plain sentence, its fix links as html, the exact error) of an error flash: a message said_with made keeps its
    two parts; raw tool or Python output is put in words here (said_parts); a refusal this code wrote is the plain
    sentence, with no exact error"""
    plain, detail = str(err or ""), str(getattr(err, "detail", "") or "")
    if not detail:
        plain, detail = said_parts(plain)
    ew = error_words(detail) if detail else None
    fix = ew.fix if ew and ew.kind in ERROR_WORDS and ew.kind != "notjson" and \
        getattr(err, "fix", "") != FLASH_HERE else ""
    return plain, fix, detail


def flash_err_html(err):
    """an error flash's body: the plain sentence and its fix link first, the exact error under it (one small gray
    line, or a fold "The exact error" when long). Every link is built from fixed names, never from the error"""
    plain, fix, detail = flash_err_parts(err)
    return f"<p><span class=errp>{_e(plain)}{' ' + fix if fix else ''}</span></p>{error_detail_html(detail)}"


def flash_html(note="", err=""):
    """a button's result, shown at the top of the page it came back to: role=status (read out after the page loads)
    and id=msg, the anchor a button's redirect lands on. page() adds it on pages that don't show their own. A note is
    ok (green), an error bad (red, role=alert): its plain words first, the exact error under them (flash_err_html);
    either may carry its fix link and an Undo (flash_fix_html)."""
    # G1 (nice to have 13): "pressed too soon, wait 30 seconds" is not an error: amber, not the red of a failure
    tone = "warn" if err and _TOO_SOON_RX.search(str(err)) else "bad"
    # 1.0.9 item 17: a note that says several things puts each on its own line ("\n" between them)
    lines = "".join(f"<p>{_e(x)}</p>" for x in str(note or "").split("\n") if x.strip()) or f"<p>{_e(note)}</p>"
    return (f"<section class=ok id=msg role=status tabindex=-1>{lines}{flash_fix_html(note)}</section>"
            if note else "") + \
        (f"<section class={tone}{'' if note else ' id=msg'} role=alert tabindex=-1>{flash_err_html(err)}"
         f"{flash_fix_html(err)}</section>" if err else "")


_TOO_SOON_RX = re.compile(r"wait \d+ seconds before pressing it again\.?\Z")


# the result of the button that led to this GET (?msg= / ?error= flash ids): set per request by the handler, shown by
# page() at the top of the page when the page's own code didn't show it. Only ids this process handed out resolve.
PAGE_FLASH = threading.local()
FLASH_ID_RX = re.compile(r"^[0-9a-f]{12}\Z")
ERROR_BACK_RX = re.compile(r"^/[A-Za-z0-9/_-]{0,80}\Z")      # an error page's Back: a plain same-origin page path


# OWNER-1 (1.0.6): a result banner (ok, error or note, the id=msg anchor a button's redirect lands on) can be closed
# without a script: a visually hidden tick box in a label at its top right; ticked, CSS hides the banner. The flash id
# in the address is untouched, so a reload shows it again, as before
FLASH_CLOSE = ("<label class=fx title='Close'><input type=checkbox class=fxc aria-label='Close this message'>"
               "<span aria-hidden=true>×</span></label>")
_FLASH_OPEN_RX = re.compile(r"<section class=(?:ok|bad|note)(?: id=msg)? role=(?:status|alert)(?: tabindex=-1)?>"
                            r"(?:<h2[^>]*>.*?</h2>)?", re.S)


def flash_closable(h):
    """every result banner in h gets FLASH_CLOSE as its first child, or after its heading (which keeps its title bar)"""
    return _FLASH_OPEN_RX.sub(lambda m: m.group(0) + FLASH_CLOSE, h)


def page_flash_html(body):
    """the request's flash banner, unless the body already holds one"""
    note, err = getattr(PAGE_FLASH, "v", None) or ("", "")
    info = getattr(PAGE_FLASH, "info", "") or ""
    if info and not (note or err) and "id=msg" not in body:
        return f"<section class=note id=msg role=status tabindex=-1><p>{_e(info)}</p></section>"
    if not (note or err) or "id=msg" in body:
        return ""
    if (err and (_e(err) in body or _e(flash_err_parts(err)[0]) in body)) or (note and not err and _e(note) in body):
        return ""                      # the page's own box already says it (Settings, Changes, Backups, To fix, Queue)
    return flash_html(note, err)


# ================================================================= the Storage page
# Read-only views of what storage-audit, integrity-scan and the quarantine folders already hold. Its buttons are the
# existing ones (Stage: Efficient, Delete this copy…) and Empty expired… (a danger confirm, can't be undone).
STORAGE_VIEWS = collections.OrderedDict([("hogs", "Space hogs"), ("space", "Free up space"),
                                         ("copies", "Copies side by side"),
                                         ("quarantine", "Quarantine"), ("integrity", "Integrity scan")])
STORAGE_SHOWS = collections.OrderedDict([("largest", "Largest files"), ("gbh", "Most GB per hour"),
                                         ("holdouts", "Not x265 yet"), ("x265", "x265 only"), ("x264", "x264 only"),
                                         ("other", "Other or unknown codec")])
STORAGE_SORTS = {"size": lambda r: r["size"], "gbh": lambda r: r["gbh"], "hours": lambda r: r["hours"],
                 "title": lambda r: (str(r.get("title") or "").lower(), _int(r.get("season"))),
                 # a row without a score (a season or title added up) sorts below every score
                 "score": lambda r: (isinstance(r.get("score"), int) and not isinstance(r.get("score"), bool),
                                     r.get("score") if isinstance(r.get("score"), int) else 0)}
# Space hogs' text filter looks in these fields of a file row
STORAGE_Q_FIELDS = ("title", "path", "lib", "codec", "quality")
# Copies side by side: the summary table's sortable columns (the most space back first, by default)
COPIES_SORTS = {"title": lambda g: str(g.get("title") or "").lower(), "size": lambda g: g["bytes"],
                "back": lambda g: (copies_back(g), g["bytes"])}
STORAGE_PAGE = 25                  # file rows a page
# 1.3.0 (X9-6): Space hogs' own address with its filters, order and page: where its bar's Stage selected comes back to
HOGS_BACK_RX = re.compile(r"^/storage\?view=hogs(?:&[A-Za-z0-9_.~=&%+-]{1,1500})?\Z")
COPIES_PAGE = 30                   # titles a page on Copies
STORAGE_BACKS = frozenset(f"/storage?view={v}" for v in STORAGE_VIEWS)   # an empty view's Run now comes back to it


def _gb2(b):
    """bytes as GB with one decimal (TB over 1000 GB)"""
    b = b if isinstance(b, (int, float)) and not isinstance(b, bool) else 0
    return f"{b / 1e12:.2f} TB" if b >= 1e12 else f"{b / 1e9:.1f} GB"


# an episode's SxxEyy in its file name (the storage report keeps the season, not the episode)
EPISODE_TAG_RX = re.compile(r"(?<![A-Za-z0-9])S(\d{1,3})E(\d{1,4})(?![0-9])", re.I)


def _row_title(r, episode=False):
    """a Storage row's title (title_words: the year never twice); a season only on a Sonarr row. episode: one file's
    row, where a Sonarr file named with SxxEyy says its episode ("The Last of Us · S02E03"), so two episodes of a
    season never read as the same row twice"""
    if episode and r.get("app") == "sonarr":
        m = EPISODE_TAG_RX.search(os.path.basename(str(r.get("path") or "").replace("\\", "/")))
        if m:
            return title_words(r.get("title"), episode=f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}")
    return title_words(r.get("title"), r.get("year"), r.get("season") if r.get("app") == "sonarr" else None)


def _storage_select(name, opts, cur, label):
    return (f"<label>{_e(label)} <select name={_e(name)}>" + "".join(
        f"<option value='{_e(k)}'{' selected' if k == cur else ''}>{_e(v)}</option>" for k, v in opts) + "</select></label> ")


# Space hogs: one row per file, or the files of a season or a whole title added up
STORAGE_BY = collections.OrderedDict([("file", "Each file"), ("season", "Each season"), ("title", "Each title")])
STORAGE_PER = collections.OrderedDict([("25", 25), ("50", 50), ("100", 100), ("all", 500)])
# 1.1.3 (C-02): "all" on a 44,000-file library was a 112 MB page and 1 to 2.6 GB of memory; the CSV and JSON, already
# above the table, hold every row
STORAGE_ALL_LABEL = "all, 500 at most"


def storage_read_only(libs):
    """the libraries Space hogs hides unless asked: read only (protect) ones, whose files no button here may touch"""
    return {n for n, v in (libs or {}).items() if isinstance(v, dict) and v.get("mode") == "protect"}


class KeptRows(list):
    """file rows with what was worked out from them (kept_with). It goes when the list goes: no second cache to empty"""
    __slots__ = ("kept",)


HOG_KEPT = 4                       # how many filtered and sorted views of the list are kept with it


def kept_with(rows, key, fn, most=None):
    """fn(), worked out once for a KeptRows list, each time for any other"""
    if not isinstance(rows, KeptRows):
        return fn()
    try:
        kept = rows.kept
    except AttributeError:
        kept = rows.kept = {}
    got = kept.get(key)                      # one look: another request may drop the oldest view at any time
    if got is None:
        got = (fn(),)
        if most:
            for k in [k for k in list(kept) if isinstance(k, tuple)][:-most + 1 or None]:
                kept.pop(k, None)
        kept[key] = got
    return got[0]


def storage_gbh(r):
    """a file row's GB per hour, put on the row once, when the list is read; a row whose size or hours isn't a plain
    number gets none (storage_hog_rows then makes its own copy, as for any row without one)"""
    s, h = r.get("size"), r.get("hours")
    r.pop("gbh", None)
    if type(s) is int and type(h) in (int, float) and _int(s) == s:
        r["gbh"] = round(s / 1e9 / h, 2) if h > 0 else 0.0


def storage_hog_rows(files, q, libs=None):
    """Space hogs' rows for the page's filters (q, show, lib, by, ro, sort, dir), every page of them. libs: the
    config's libraries: read-only ones are left out unless ro=1 (or that library is picked)
    -> (rows, lib, show, sort, dir, every library, by, how many read-only files were left out)"""
    libs_all = kept_with(files, "libs", lambda: sorted({r["lib"] for r in files if isinstance(r.get("lib"), str) and r["lib"]}))
    lib = q.get("lib") if q.get("lib") in libs_all else ""
    show = q.get("show") if q.get("show") in STORAGE_SHOWS else "largest"
    by = q.get("by") if q.get("by") in STORAGE_BY else "file"
    sort = q.get("sort") if q.get("sort") in STORAGE_SORTS else ("gbh" if show == "gbh" else "size")
    dd = "asc" if q.get("dir") == "asc" else "desc"
    ro = set() if q.get("ro") == "1" or lib else storage_read_only(libs)
    fq = filter_q(q.get("q"))
    rows, hidden = kept_with(files, (lib, show, by, sort, dd, frozenset(ro), fq), lambda: _storage_hog_rows(
        files, lib, show, by, sort, dd, ro, fq), HOG_KEPT)
    return rows, lib, show, sort, dd, libs_all, by, hidden


def _storage_hog_rows(files, lib, show, by, sort, dd, ro, fq):
    rows, hidden = KeptRows(), 0
    files = row_filter(files, fq, STORAGE_Q_FIELDS)
    for r in files:
        if lib and r.get("lib") != lib:
            continue
        if r.get("lib") in ro:
            hidden += 1
            continue
        size, hours = _int(r.get("size")), r.get("hours") if isinstance(r.get("hours"), (int, float)) else 0
        if show == "holdouts" and r.get("codec") == "x265" or show in SPACE_PARTS and codec_part(r) != show:
            continue
        if show == "gbh" and not hours > 0:
            continue
        rows.append(r if "gbh" in r else
                    dict(r, size=size, hours=hours, gbh=round(size / 1e9 / hours, 2) if hours > 0 else 0.0))
    if by != "file":
        rows = KeptRows(storage_rollup(rows, by))
    rows.sort(key=STORAGE_SORTS[sort], reverse=dd == "desc")
    return rows, hidden


def storage_rollup(rows, by):
    """file rows added up per season (a series' season) or per title: size, hours and file count; the codecs and
    qualities seen are listed. A movie is its own title either way."""
    groups = collections.OrderedDict()
    for r in rows:
        season = r.get("season") if by == "season" and r.get("app") == "sonarr" else None
        k = (r.get("lib"), r.get("item") if _int(r.get("item")) > 0 else r.get("title"), season)
        g = groups.get(k)
        if g is None:
            g = groups[k] = {k_: r.get(k_) for k_ in ("lib", "app", "item", "title", "year")}
            g.update(season=season, size=0, hours=0.0, files=0, codecs={}, qualities={}, score=None, path=None)
        g["size"] += r["size"]
        g["hours"] += r["hours"]
        g["files"] += 1
        for k_, v in (("codecs", r.get("codec") or "?"), ("qualities", r.get("quality") or "?")):
            g[k_][v] = g[k_].get(v, 0) + 1
    out = []
    for g in groups.values():
        g["gbh"] = round(g["size"] / 1e9 / g["hours"], 2) if g["hours"] > 0 else 0.0
        one = next(iter(g["codecs"])) if len(g["codecs"]) == 1 else None
        g["codec"] = None if one == "?" else one
        g["mixed"] = len(g["codecs"]) > 1
        # a series row of "Each season" whose files carry no season number (an older storage report): said on the row
        g["season_unknown"] = by == "season" and g.get("app") == "sonarr" and not isinstance(g.get("season"), int)
        g["video"] = _count_words(g.pop("codecs"))
        g["quality"] = _count_words(g.pop("qualities"))
        out.append(g)
    return out


HOG_EXPORT_COLS = (("library", "lib"), ("title", "title"), ("year", "year"), ("season", "season"),
                   ("path", "path"), ("codec", "codec"), ("video", "video"), ("quality", "quality"),
                   ("resolution", "res"), ("hdr", "hdr"), ("audio", "audio"), ("size_bytes", "size"),
                   ("hours", "hours"), ("gb_per_hour", "gbh"), ("score", "score"))


def _storage_hogs(d, q):
    sf = d.get("files")
    if not sf:
        return empty_state("No file list yet", "The Storage check (only reads, weekly) lists every library file with its "
                           "size, codec and run time. This page sorts them.", "storage-audit", "/storage?view=hogs",
                           d.get("setup") or "")
    libs, ov = d.get("libs") or {}, d.get("ov") or {}
    rows, lib, show, sort, dd, libs_all, by, hidden = storage_hog_rows(sf["files"], q, libs)
    ro = "1" if q.get("ro") == "1" else ""
    per_key = q.get("per") if q.get("per") in STORAGE_PER else str(STORAGE_PAGE)
    per = STORAGE_PER[per_key]
    pages = max(1, -(-len(rows) // per))
    p = min(max(1, _int(q.get("page", 1)) or 1), pages)
    fq = filter_q(q.get("q"))
    keep = dict(view="hogs", q=fq, lib=lib, show=show, by=by if by != "file" else None, ro=ro,
                per=per_key if per_key != str(STORAGE_PAGE) else None)

    def href(k, nd, pg=None):
        return page_url("/storage", **dict(keep, sort=k, dir=nd, page=pg)) + "#files"        # 1.2.10: back at the table
    unit = {"file": "file", "season": "season", "title": "title"}[by]
    if by == "season":
        # a movie has no seasons: "Each season" lists a film as one row, counted as a movie, not as a season
        n_eps = sum(1 for r in rows if r.get("app") == "sonarr")
        count_words_ = " and ".join(x for x in (plural(n_eps, "season") if n_eps else "",
                                                 plural(len(rows) - n_eps, "movie") if len(rows) > n_eps else "") if x)
    else:
        count_words_ = plural(len(rows), unit)
    ro_note = ""
    if hidden:
        ro_note = (f". {plural(hidden, 'file')} in Read only libraries hidden: "
                   f"<a href='{_e(page_url('/storage', **dict(keep, ro='1')))}'>show them</a>")
    elif ro and storage_read_only(libs):
        ro_note = f" · <a href='{_e(page_url('/storage', **dict(keep, ro=None)))}'>hide Read only libraries</a>"
    replaced = d.get("replaced") or {}
    # 1.3.0 (U3-3): the bars come after the files: above them the biggest file was under the first screen
    bars = space_bars_html(sf, libs, opened=not (fq or lib or show != "largest"), ro=storage_read_only(libs))
    out = [storage_hogs_summary(sf["files"], libs, bars=bool(bars)),
           "<form method=get action='/storage' class='filters hogf'><input type=hidden name=view value=hogs>"
           + ("<input type=hidden name=ro value=1>" if ro else "")
           + q_input(fq, "filter by title, path or codec") + " "
           + _storage_select("show", STORAGE_SHOWS.items(), show, "Show")
           + _storage_select("lib", [("", "All libraries")] + [(x, x) for x in libs_all], lib, "Library")
           + _storage_select("by", STORAGE_BY.items(), by, "Rows")
           # 1.1.3 (B9): Per page is beside the pager (storage_per_links), so Filter stays on its row's line
           + (f"<input type=hidden name=per value='{_e(per_key)}'>" if keep["per"] else "")
           + "<button>Filter</button>"
           + (f" <a href='{_e(clear_url('/storage', {'view': 'hogs'}))}'>Clear</a>" if fq or lib else "") + "</form>",
           f"<p class=mut>{storage_count_words(rows, sf['files'], by, count_words_ or plural(0, unit), show)}"
           + ro_note + f". From the storage report, {when_text(sf.get('at'))}.</p>"
           + "<details class=hfold><summary>About this list</summary>"
           + help_list(["GB/h is GB per hour of video: the size over the run time (MediaInfo's, else ffprobe's from "
                        "the File integrity scan, else the title's runtime). A high one is a big file for its length.",
                        # r7 review: what Efficient does is said here, in the note (it was a stray line of its own
                        # above the table)
                        "Stage: Efficient makes a title prefer smaller files (Changes → plan → Apply). " +
                        EFFICIENT_LIMIT_WORDS,
                        "A row marked replaced had a newer file imported after this list was made. The next "
                        "storage report drops it.",
                        # live review (library-8): why Trends' file count can be a little different
                        "These counts are the storage report's. Trends counts the nightly audit's files, so the two "
                        "can differ by the files added or replaced between the two reads."]) + "</details>",
           # A4: the Stage: Efficient fold sits with About this list, above the Download line (filled in below)
           "", export_links("/storage/export", **dict(keep, sort=sort, dir=dd, view="hogs"))]
    eff_at = len(out) - 2
    if per_key == "all" and len(rows) > per:
        out.append(f"<p class=mut>One page shows {per:,} rows at most, and the page numbers go through the rest. "
                   f"The CSV has every row ({len(rows):,}).</p>")
    if not rows:
        if fq:
            # Show all clears the library too (an empty lib= also clears the one this page remembers)
            out.append(nothing_matches(fq, clear_url("/storage", {"view": "hogs"}), f" in {lib}" if lib else ""))
        elif lib or show != "largest":
            out.append(f"<p class='mut emptyl'>Nothing matches these filters (Show: {_e(STORAGE_SHOWS[show])}, Library: "
                       f"{_e(lib or 'all')}). <a href='{_e(clear_url('/storage', {'view': 'hogs'}))}'>Show all</a></p>")
        else:
            out.append("<p class=mut>No files to list" + (" (the ones in Read only libraries are hidden: see above)"
                                                          if hidden else "") + ".</p>")
        return "".join(out) + bars
    page_rows = rows[(p - 1) * per:p * per]
    # each row's buttons, or why it has none; a reason every row of a library shares is said once, above the table
    acts_of, why_of = {}, {}
    for i, r in enumerate(page_rows):
        acts_of[i] = overlay_buttons(ov, r.get("lib"), r.get("item"), str(r.get("title") or ""), r.get("year"),
                                     short=True, skip=small_files_skip(r.get("lib"), libs))
        if not acts_of[i]:
            why_of[i] = hog_no_action(r, libs, ov, replaced.get(f"{r.get('lib')}|{_int(r.get('item'))}"))
    shared = {}
    for i, r in enumerate(page_rows):
        shared.setdefault(r.get("lib"), set()).add(why_of.get(i, ""))
    shared = {n: next(iter(w)) for n, w in shared.items() if len(w) == 1 and next(iter(w))}
    by_why = collections.OrderedDict()
    for n, w in sorted(shared.items(), key=lambda kv: str(kv[0])):
        by_why.setdefault(w, []).append(n)
    # a library whose rows can't get Stage: Efficient (a 4K or Language guards only library, or Efficient not turned
    # on): what to do, said once per library above the table, even when its rows have a Keep button
    adv_libs = []
    for r in page_rows:
        n = r.get("lib")
        if n not in adv_libs and n in libs and (libs.get(n) or {}).get("mode") != "protect" \
                and variant_unavailable(n, "Efficient", libs, ov):
            adv_libs.append(n)
    # review 5: when no row on this view has the button, the fold's title says so instead of implying others do
    none_here = not any("Stage: Efficient" in str(a) for a in acts_of.values())
    out[eff_at] = efficient_missing_html(sorted(adv_libs, key=str), libs, ov, none_here=none_here)
    for w, ns in by_why.items():
        if all(n in adv_libs and w == variant_unavailable(n, "Efficient", libs, ov)[3] for n in ns):
            continue                     # said above, with what to do
        one, many = hog_why_words(w)
        if len(ns) == 1:
            out.append(f"<p class=mut>Why some rows have no button: <b>{_e(ns[0])}</b> {_e(one)}.</p>")
            continue
        # libraries with the same reason: said once, their names folded (one line each read as a wall of text)
        out.append(f"<details class='hmore flat'><summary class=mut>Why some rows have no button: "
                   f"{plural(len(ns), 'library', 'libraries')} {_e(many)}</summary><ul class=alist>"
                   + "".join(f"<li>{_e(n)}</li>" for n in ns) + "</ul></details>")
    with_acts = any(acts_of.values()) or any(why_of.get(i) and r.get("lib") not in shared
                                              for i, r in enumerate(page_rows))
    head_tr = ("<tr>" + sort_th("title", "title", sort, dd, href) + "<th>library</th><th>codec</th>"
               "<th>quality</th>" + sort_th("size", "size", sort, dd, href, "num", "desc") +
               # 1.3.0 (X3-6): no Hours column. Size over GB per hour gives it; the CSV and a phone's File details have it
               sort_th("GB per hour", "gbh", sort, dd, href, "num", "desc") +
               sort_th("score (points)", "score", sort, dd, href, "num")
               + ("<th class=act><span class=sr>Actions</span></th>" if with_acts else "")
               + "</tr>")
    # 1.3.0 (X9-6, the owner's yes of 2026-12-29): tick boxes and Titles by style's bar, for the rows that have the row's
    # own Stage: Efficient button. Only with STORAGE_PAGE rows a page: a longer one may be windowed (power-virt.mjs), and
    # a tick must never sit on a row that is off the page
    ticks = {i for i, r in enumerate(page_rows) if acts_of[i] and not replaced.get(f"{r.get('lib')}|{_int(r.get('item'))}")} \
        if per_key == str(STORAGE_PAGE) else set()
    sel_all, picked, fid = q.get("select_all") == "1", set(), "bulk-hogs"
    here = page_url("/storage", **dict(keep, sort=q.get("sort"), dir=q.get("dir"), page=p if p > 1 else None))

    def tick(i, r):
        """the row's tick box. Two files of one title are one title: Select all ticks its first row"""
        if i not in ticks:
            return ""
        k = (r.get("lib"), _int(r.get("item")))
        on = sel_all and k not in picked
        picked.add(k)
        cb = bulk_cb(fid, ov, r.get("lib"), r.get("item"), on, _row_title(r, by == "file"))
        return cb + " " if cb else ""
    trs = []
    # value bars: size and GB/h against this page's biggest
    top_size = max([r["size"] for r in page_rows if isinstance(r.get("size"), (int, float))] or [0])
    top_gbh = max([r["gbh"] for r in page_rows if isinstance(r.get("gbh"), (int, float))] or [0])
    for i, r in enumerate(page_rows):
        # review5-crowding: each part whole ("TrueHD Atmos 7.1"), the line breaks only between parts
        bits = " · ".join(f"<span class=nw>{_e(x)}</span>" for x in (r.get("res"), r.get("hdr"), r.get("audio")) if x)
        hrs, gbh = (f"{r['hours']:.1f}", f"{r['gbh']:.1f}") if r["hours"] > 0 else ("-", "-")
        if r["hours"] > 0:
            gbh += value_bar(r["gbh"], top_gbh)
        rep_at = replaced.get(f"{r.get('lib')}|{_int(r.get('item'))}")
        rep = (f" <span class='pill p-ok' title='A newer file was imported {_e(when_plain(rep_at))}'>replaced since "
               f"the audit</span> <span class=mut>a newer file arrived {_e(when_plain(rep_at))}</span>") if rep_at else ""
        under = (f"<div class=mut>{_e(plural(r.get('files'), 'file'))}"
                 + (" · season not in the storage report (the next Storage check adds it)" if r.get("season_unknown")
                    else "") + "</div>" if by != "file" else
                 (f"<details class='mut hp'><summary title='{_e(short_path(r.get('path')))}'>{_e(short_path(r.get('path')))}"
                  f"</summary><div class=hpfull>{wbr_path(short_path(r.get('path')))}</div></details>" if r.get("path") else "")
                 # 1.0.6 H7: a phone card hides the path; the file's own name (its release group) stays, on its line
                 + (f"<div class='mut hpb'>{wrap_name(os.path.basename(str(r.get('path'))))}</div>" if r.get("path") else ""))
        w_ = why_of.get(i, "")
        acts = acts_of[i] or ("" if r.get("lib") in shared else f"<span class=mut>{_e(w_)}</span>")
        trs.append(f"<tr{' class=gone' if rep_at else ''}><td>{tick(i, r)}{title_link(_row_title(r, by == 'file'), r.get('lib'), r.get('item'), libs)}"
                   f"{hog_phone_lines(r, bits, hrs, by)}"
                   f"{rep}{under}</td><td class='lib sc' title='{_e(r.get('lib'))}'>{_e(r.get('lib'))}</td><td class=sc>{codec_pill(r.get('codec'), r.get('mixed'))}"
                   f"{codec_detail(r.get('codec'), r.get('video'))}</td><td class=q>{_e(r.get('quality'))}<div class=mut>{bits}"
                   f"</div></td><td class='num sc'>{_gb2(r['size'])}{value_bar(r['size'], top_size)}</td>"
                   f"<td class='num sc'>{gbh}</td><td class='num sc'>{score_pill(r.get('score')) if r.get('score') is not None else ''}"
                   + (f"</td><td class=act>{acts}</td></tr>" if with_acts else "</td></tr>"))
    # R2-E (S01-7, S07-07): the first STORAGE_OPEN rows open, the rest of the page behind Show N more (as Upgrades'
    # imports); a phone shows each row as two lines (hog_phone_lines), its other cells hidden
    # live review (library-12): the Per page count picked is the rows shown; only "all" folds past STORAGE_OPEN
    tbl = fold_rows(("storage", "hogs", p), head_tr, trs, n=STORAGE_OPEN if per_key == "all" else len(trs),
                    what="files" if by == "file" else unit + "s")
    tbl = tbl.replace("<table>", "<table class=hogs>" if "class=foldt" in tbl else "<table class=hogs data-oa=virt>", 1)
    bar = bulk_bar(fid, BULK_POST, here, [stage_button("Efficient")],
                   "<span class=mut><span class=tkoff>Tick rows first.</span> "
                   + ("" if by == "title" else "A tick stands for the whole title, not one file. ")
                   + "Nothing changes in Radarr and Sonarr until you plan and Apply on Changes.</span>"
                   + bulk_caps_line([("to stage", BULK_MAX)])
                   + f"<span class=bsall>{select_all_links(here, sel_all)}</span>") if ticks else ""
    out.append("<section id=files>" + storage_per_links(per_key, len(rows), lambda k: page_url(
        "/storage", **dict(keep, per=k if k != str(STORAGE_PAGE) else None, sort=q.get("sort"), dir=q.get("dir"))) + "#files",
        pager(lambda n: href(sort, dd, n), p, pages)) + tbl + bar
               + pager(lambda n: href(sort, dd, n), p, pages) + "</section>" + bars)
    return "".join(out)


def storage_per_links(cur, n, href, pages=""):
    """1.1.3 (B9): the line over Space hogs' table: its pages and how many rows one shows (a link each). Only the
    pages when every row fits the shortest one"""
    if n <= min(STORAGE_PER.values()):
        return pages
    links = " ".join(f"<b aria-current=true>{_e(w)}</b>" if k == cur else f"<a href='{_e(href(k))}'>{_e(w)}</a>"
                     for k, w in ((k, STORAGE_ALL_LABEL if k == "all" else k) for k in STORAGE_PER))
    return f"<div class=pgline>{pages}<p class='mut perpg'>Per page: {links}</p></div>"


STORAGE_OPEN = 10       # Space hogs: the rows open before Show N more (R2-E)


def hog_phone_lines(r, bits, hrs, by):
    """R2-E (S01-7, S07-07): a Space hogs row on a phone: the size beside the title, then library · codec · score on a
    quiet line, and the file's name and media info behind File details (a wide screen has its columns instead, and
    CSS hides these there)"""
    sc = r.get("score")
    meta = " · ".join(x for x in (_e(r.get("lib")), _e(r.get("codec") or ""),
                                 f"{_int(sc):,} points" if sc is not None else "") if x)
    det = [x for x in (wrap_name(os.path.basename(str(r.get("path")))) if r.get("path") and by == "file" else "",
                       _e(r.get("quality") or ""), bits, f"{_e(hrs)} h" if hrs != "-" else "") if x]
    return (f" <span class='hogsz nw'>{_gb2(r['size'])}</span><div class='mut hogm'>{meta}</div>"
            + (f"<details class='hogx mut'><summary aria-label='File details: {_e(r.get('title'))}'>File details</summary>"
               + "".join(f"<div>{x}</div>" for x in det) + "</details>" if det else ""))


def storage_count_words(rows, files, by, count_words_, show="largest"):
    """Space hogs' count line: "Showing 641 of 651 files (961 GB of 1.37 TB)" when rows are hidden or filtered out,
    else "651 files, 1.37 TB"; one size unit (size_text) as the summary above it says it"""
    size = size_text(kept_with(rows, "sum", lambda: sum(r["size"] for r in rows if isinstance(r.get("size"), (int, float)))))
    tail = {"holdouts": " not in x265", "x265": " in x265", "x264": " in x264", "other": " in another or an unknown codec"}.get(show, "")
    alln, allb = kept_with(files, "all", lambda: (len(a := [r for r in files or [] if isinstance(r, dict)]), sum(
        r["size"] for r in a if isinstance(r.get("size"), (int, float)) and not isinstance(r.get("size"), bool))))
    if by == "file" and len(rows) < alln:
        tot = size_text(allb)
        return f"Showing {len(rows):,} of {plural(alln, 'file')}{tail} ({size} of {tot})"
    return f"{count_words_}{tail}, {size}"


def week_space_split(rep):
    """1.1.8: what the upgrades and the other replacements each did to the space in 7 days, for the weekly report's
    line: " (upgrades used 22.1 GB more, other replacements used 53.9 GB more)". "" when the report doesn't split them"""
    insts = rep.get("instances") if isinstance(rep, dict) and isinstance(rep.get("instances"), dict) else {}
    tot, seen = {"up": 0, "other": 0}, set()
    for v in insts.values():
        w = ((v.get("space") or {}).get("7") if isinstance(v, dict) and isinstance(v.get("space"), dict) else None) or {}
        if not isinstance(w, dict) or not (_int(w.get("sized")) or _int(w.get("saved"))):
            continue
        for k in tot:
            if not isinstance(w.get(k), dict):
                return ""                        # a report from before the split: only the sum is known
            tot[k] += _int(w[k].get("saved"))
            if _int(w[k].get("sized")):
                seen.add(k)
    if not seen:
        return ""
    return " (" + ", ".join(f"{name} " + (f"saved {arrtool.fmt_bytes_signed(tot[k])}" if tot[k] >= 0 else
                                          f"used {arrtool.fmt_bytes_signed(-tot[k])} more")
                            for k, name in (("up", "upgrades"), ("other", "other replacements")) if k in seen) + ")"


def _storage_per_lib(files):
    """{library: [files, bytes, bytes that are x264]} over the rows with a size"""
    per = {}
    for r in files or ():
        s = r.get("size") if isinstance(r, dict) else None
        if not isinstance(s, (int, float)) or isinstance(s, bool):
            continue
        p = per.setdefault(r.get("lib"), [0, 0, 0])
        p[0], p[1] = p[0] + 1, p[1] + s
        if r.get("codec") == "x264":
            p[2] += s
    return per


def storage_hogs_summary(files, libs=None, bars=False):
    """Space hogs' plain answer: how much the library files take, how much of it is x264 in libraries the upgrade
    search covers (their size, never a promise of what comes back: A10), and where to free space now. 1.2.0: what the
    replacements saved stands on Upgrades only. bars: the page has the libraries' bars, under its files"""
    # 1.3.0 (F8-6): a file that two libraries list is on the disk once
    per = kept_with(files, "per", lambda: _storage_per_lib(arrtool.files_once(files)))
    if not per:
        return ""
    twice = kept_with(files, "twice", lambda: len(files or ()) - len(arrtool.files_once(files)))
    count = sum(v[0] for v in per.values())
    total, x264 = sum(v[1] for v in per.values()), sum(v[2] for v in per.values())
    shrink, mine = "", 0
    if x264 and libs is None:
        shrink = f"; {_e(size_text(x264))} of it is x264"
    elif x264:
        # the upgrade search's x264 lane covers Managed libraries only (sweep_targets): a read-only or Language
        # guards only library's x264 is never searched, so it isn't promised
        mine = sum(v[2] for n, v in per.items() if storage_search_covers(libs, n))
        rest = x264 - mine
        if mine and rest:
            shrink = (f"; {_e(size_text(x264))} of it is x264: {_e(size_text(mine))} in libraries the upgrade search "
                      f"covers, and {_e(size_text(rest))} in libraries it doesn't search (Read only or not Managed)")
        elif mine:
            shrink = f"; {_e(size_text(x264))} of it is x264, in libraries the upgrade search covers"
        else:
            shrink = (f"; {_e(size_text(x264))} of it is x264, in libraries the upgrade search doesn't search "
                      "(Read only or not Managed)")
    # Trends counts only the files the audit scored, so a Read only library's files are in this count and not there
    ro_n = sum(v[0] for n, v in per.items() if libs and (libs.get(n) or {}).get("mode") == "protect")
    ro = (f" ({plural(ro_n, 'file')} in Read only libraries, which Trends doesn't count)" if ro_n else "")
    # review 3 (B8): one fact a line: the total (and what Trends leaves out), the x264 share, then where to free space
    shrink = shrink[2:] + ".<br>" if shrink.startswith("; ") else ""
    ro += (f". {plural(twice, 'file')} that another library lists too {'counts' if twice == 1 else 'count'} once" if twice else "")
    return (f"<p class=pans><b>{_e(size_text(total))} in {plural(count, 'file')}</b>{ro}.<br>{shrink}To free space "
            "now, see <a href='/storage?view=space'>Free up space →</a><br>What upgrades saved so far is on "
            "<a href='/upgrades'>Upgrades →</a>" + ("<br><a href='#bars'>Space per library ↓</a>" if bars else "") + "</p>")


# what Efficient can't do, said wherever a page offers it for space: it stops at Tier 7's score (tiers.json variants)
EFFICIENT_LIMIT_WORDS = ("The upgrade search then looks for a smaller copy only while the file scores below Efficient's "
                         "stop, Tier 7's score. A better-ranked file stays, however big.")


def efficient_missing_html(ns, libs, ov, none_here=False):
    """Space hogs: the libraries whose rows can't get Stage: Efficient, in one muted line (not using Efficient is
    often a choice, not a problem). One library: its sentence and its link. Several: their names on one line, each
    one's reason and link folded under it. none_here: no row on this view has the button, so the title says that
    (review 5) instead of naming libraries as if other rows had one"""
    if not ns:
        return ""
    more = " " + EFFICIENT_LIMIT_WORDS
    if len(ns) == 1:
        n = ns[0]
        words, href_, link_words, _w = variant_unavailable(n, "Efficient", libs, ov)
        managed = (libs.get(n) or {}).get("mode") in ("tiered", "ladder")
        # review 7 (12): a statement, then its reason as a sentence of its own (a "Why …: " question ran into its
        # answer, with a second colon inside the answer)
        head = ("No row here has a Stage: Efficient button." if none_here else
                f"{_e(n)} rows have no Stage: Efficient button.")
        return (f"<p class=mut><b>{head}</b> {_e(words)}"
                f"{more if managed else ''}"
                + (f" <a href='{_e(href_)}'>{_e(link_words)} →</a>" if href_ else "") + "</p>")
    items = []
    for n in ns:
        words, href_, link_words, _w = variant_unavailable(n, "Efficient", libs, ov)
        items.append(f"<li><b>{_e(n)}</b>: {_e(words)}"
                     + (f" <a href='{_e(href_)}'>{_e(link_words)} →</a>" if href_ else "") + "</li>")
    # review 3 (B8): a library's name never breaks inside itself ("sonarr-4k" at its hyphen on a phone)
    names = Html(", ".join(f"<span class=nw>{_e(n)}</span>" for n in ns[:-1]) + f" and <span class=nw>{_e(ns[-1])}</span>")
    managed = any((libs.get(n) or {}).get("mode") in ("tiered", "ladder") for n in ns)
    # A4: the one "read more" fold style, as About this list beside it
    # 1.0.6 H6: "rows in radarr and sonarr-4k" when some other row has the button; review 5: "no row here" when none does
    head = ("Why no row here has a Stage: Efficient button" if none_here else
            f"Why rows in {names} have no Stage: Efficient button")
    return (f"<details class='hfold effmiss'><summary>{head}</summary><ul class=alist>{''.join(items)}</ul>"
            + (f"<p class=mut>{_e(more.strip())}</p>" if managed else "") + "</details>")


def hog_why_words(w):
    """a Space hogs row's few words for why it has no button (hog_no_action) as the end of a sentence about its
    library -> (for one library, for several): "radarr-4k is a read-only library", "2 libraries are read-only"."""
    w = str(w or "")
    fixed = {"Read only library": ("is a Read only library", "are Read only"),
             "not in this tool's config": ("is not in this tool's config", "are not in this tool's config"),
             "the audit has no app id for it": ("has files the storage report has no app id for",
                                                "have files the storage report has no app id for"),
             "already replaced": ("had its files replaced since the storage report",
                                  "had their files replaced since the storage report")}
    if w in fixed:
        return fixed[w]
    m = re.match(r"^(\w+) isn't turned on\Z", w)
    if m:
        return (f"doesn't have {m.group(1)} turned on", f"don't have {m.group(1)} turned on")
    if w.startswith("4K library: "):
        return (f"is a {w}", f"are 4K libraries: {w[len('4K library: '):]}")
    if w.endswith(": no Keep or Efficient copy"):
        return (f"is {w}", f"are {w}")
    return (f"has no button here: {w}", f"have no button here: {w}")


def storage_search_covers(libs, n):
    """does the upgrade search's x264 lane look at library n? Only a Managed library (mode tiered) that isn't read
    only, as arrtool's sweep_targets"""
    inst = (libs or {}).get(n)
    return isinstance(inst, dict) and inst.get("mode") == "tiered"


def hog_no_action(r, libs, ov, replaced=None):
    """why a Space hogs row has no Stage: Efficient button, in a few words (variant_unavailable says what to do)"""
    n = r.get("lib")
    if replaced:
        return "already replaced"
    if n not in (libs or {}):
        return "not in this tool's config"
    if (libs.get(n) or {}).get("mode") == "protect":
        return "Read only library"
    if _int(r.get("item")) <= 0:
        return "the audit has no app id for it"
    adv = variant_unavailable(n, "Efficient", libs, ov)
    if adv:
        return adv[3]
    return ""


# where a Managed library's Keep / Efficient is turned on: the config file, whose path About shows
VARIANT_SETUP_HREF = "/system/about"


def variant_unavailable(n, want, libs, ov):
    """why library n offers no Stage: <want> (Keep or Efficient) button, by what the library is -> (sentence, link,
    link words, a few words for a row), or None when it offers one. The variants are set in the config file only
    (features → variants): there is no tick box for them on the page, so no advice promises one."""
    n = _key(n)
    if want in small_files_skip(n, libs):
        return (f"Nothing to stage here: {n} is on Smallest files, which already goes further than Efficient.",
                "", "", "Smallest files already goes further")
    if want in ((ov or {}).get(n) or ()):
        return None
    inst = (libs or {}).get(n)
    if not isinstance(inst, dict):
        return None
    mode = inst.get("mode")
    if mode == "protect":
        return (f"Nothing to stage here: {n} is Read only. Keep and Efficient are for Managed libraries.",
                "", "", "Read only library")
    if library_is_4k(n, inst):
        return (f"Nothing to stage here: {n} is a 4K library, which gets no Efficient or Keep copy.",
                "", "", "4K library: no Keep or Efficient copy")
    if mode == "addon":
        # arrtool builds only the language guards (and a pack's formats) for an add-on library: no variant profile,
        # no title moves, whatever its features list
        kind = {"uhd": "Managed (4K)", "anime": "Managed (anime)"}.get(inst.get("pack"), MODE_WORDS["addon"])
        # 1.1.3 (FIX-3): no link: its row on Settings → Libraries has no Keep or Efficient switch to press
        return (f"Nothing to stage here: {n} is {kind}, and this tool builds no Keep or Efficient copy there. "
                "Keep and Efficient are for Managed libraries with a ladder.", "", "",
                f"{kind}: no Keep or Efficient copy")
    href = f"/settings?tab=libraries#lib-{urllib.parse.quote(str(n), safe='-_.')}"
    if variants_settable(n, inst):
        # a type Settings → Libraries can't tick it for (Managed, own ladder; a features block set in the file)
        return (f"Add \"{want}\" to {n}'s features → variants in the config file (its path is on About), then plan and "
                f"Apply on Changes. {want} isn't turned on for {n} yet: its rows get the button then.",
                VARIANT_SETUP_HREF, f"How to turn on {want}", f"{want} isn't turned on")
    return (f"Tick {want} for {n} on Settings → Libraries (Per-title copies), then plan and Apply on Changes. {want} isn't "
            "turned on there yet: its rows get the button then.", href, f"Tick {want} on Settings",
            f"{want} isn't turned on")


def storage_copies(files, lib=""):
    """titles with files in more than one library (the same TMDB or TVDB id), biggest first -> [{"app", "id", "title",
    "year", "bytes", "copies": {library: [rows]}}]"""
    out = []
    for (app, k), by in arrtool.copies_by_title(files).items():
        if lib and lib not in by:
            continue
        first = next(iter(by.values()))[0]
        out.append({"app": app, "id": k, "title": first.get("title"), "year": first.get("year"),
                    "bytes": sum(_int(r.get("size")) for rs in by.values() for r in rs),
                    "copies": collections.OrderedDict(sorted(by.items()))})
    out.sort(key=lambda g: -g["bytes"])
    return out


def copies_left_out_words(files):
    """one line on the files storage_copies leaves out: how many, and why (arrtool.storage_disk)"""
    n = collections.Counter(r["gone"] if r["gone"] in arrtool.LEFT_OUT_WORDS else "gone" for r in files or [] if r.get("gone"))
    if not n:
        return ""
    # 1.2.10 (102): whose files weren't found, of its files of the titles that two libraries list
    of, lost, libs = collections.Counter(), collections.Counter(), collections.defaultdict(set)
    keyed = [(r["lib"], (r.get("app"), r.get("tmdb") if r.get("app") == "radarr" else r.get("tvdb")), r.get("gone"))
             for r in files if isinstance(r.get("lib"), str) and r["lib"]]
    for lib, k, _gone in keyed:
        libs[k].add(lib)
    for lib, k, gone in keyed:
        if gone or k[1] and len(libs[k]) > 1:
            of[lib] += 1
            lost[lib] += bool(gone) and (gone == "gone" or gone not in arrtool.LEFT_OUT_WORDS)
    whose = [f"{x} {lost[x]:,} of {of[x]:,}" for x in sorted(of) if lost[x]]
    all_ = [x for x in sorted(of) if lost[x] == of[x]]
    why = ", ".join(f"{_int(n[k])} {w}" + (f" ({', '.join(whose[:10])})" if k == "gone" and whose else "")
                    for k, w in arrtool.LEFT_OUT_WORDS.items() if n[k])
    return f"{plural(sum(n.values()), 'file')} not counted as a copy here: {why}." + (
        f" Is the storage folder of {and_words(all_[:10])} mounted, or was the file deleted? Check, then run the Storage check again." if all_ else "")


def copies_bytes(g, n):
    """one library's bytes of a copies group (storage_copies)"""
    return sum(_int(r.get("size")) for r in g["copies"].get(n) or [])


def copies_reclaim(g):
    """what keeping only the biggest library's copy would free: the bytes of every other library's files"""
    each = [copies_bytes(g, n) for n in g["copies"]]
    return sum(each) - max(each) if each else 0


COPIES_PAIR_WORDS = "HD + 4K: kept on purpose in both"


def copies_uhd_marks(g):
    """each library of a copies group -> True when it holds a 2160p copy (its resolution or quality says so)"""
    return {n: arrtool.storage_rows_uhd(rs) for n, rs in g["copies"].items()}      # the storage log's rule too


def copies_is_4k_pair(g):
    """a copies group of exactly one library with a 2160p copy and one without: usually kept on purpose. A third
    library (two HD copies beside a 4K one) makes it a real same-resolution copy, not a pair"""
    marks = list(copies_uhd_marks(g).values())
    return marks.count(True) == 1 and marks.count(False) == 1


def copies_twice(g):
    """{library: (its files that can go, its files no other copy at its resolution holds)} for the libraries of a copies
    group whose copy isn't the one to keep (arrtool.copies_rule, the rule To fix has too)"""
    return arrtool.copies_rule(g.get("app"), g["copies"])["twice"]


def copies_same_kind(g):
    """the libraries of a copies group whose copy isn't the one to keep and holds something that can go: the copies kept
    twice at the same resolution, smallest first. [] for a 1080p + 4K pair, and for a series whose libraries hold
    different episodes"""
    return sorted((n for n, (both, _own) in copies_twice(g).items() if both), key=lambda n: copies_bytes(g, n))


def copies_twice_bytes(g, n):
    """the bytes of library n's files that can go, because the copy to keep holds them too"""
    return sum(_int(r.get("size")) for r in copies_twice(g).get(n, ((), ()))[0])


COPIES_SPLIT_WORDS = "different episodes in each, or file names without a clear episode: nothing counts as kept twice"


def copies_back(g):
    """the space the headline and the 'back' column count: a pair's HD copy (only when the pair is shown), else only
    the copies kept twice at the same resolution (a 1080p beside a 4K in a three-library title doesn't count)"""
    return copies_reclaim(g) if copies_is_4k_pair(g) else copies_goes_bytes(g)


def copies_goes_bytes(g):
    """the bytes of every file of a copies group that can go. 1.3.0 (F8-6): two of its libraries can list one file, which
    comes back once"""
    return sum(_int(r.get("size")) for r in arrtool.files_once([r for n, (both, _own) in copies_twice(g).items() for r in both]))


def copies_smaller_words(g):
    """'The radarr copy: 17.0 GB back' (the copies that go, by arrtool.copies_rule), why none is named, or '' when nothing
    comes back. A series has no one-press delete here (one confirm per file): '22.2 GB back if
    the sonarr copy goes (a whole series is deleted in Sonarr)'"""
    twice = copies_twice(g)
    each = copies_same_kind(g)
    back = copies_goes_bytes(g)
    doubt = arrtool.copies_rule(g.get("app"), g["copies"])["doubt"]
    if doubt and back:
        return f"At least {_gb2(back)} back, but {arrtool.copies_doubt_words(doubt)}"
    if twice and not each and g.get("app") == "sonarr":
        return COPIES_SPLIT_WORDS
    if twice and not each and any(r.get("shared") for n in twice for r in g["copies"][n]):
        return "Only the copy to keep is a file of its own: nothing to delete here"
    if not back or not each:
        return ""
    own = [f"{n} may be the only one with {arrtool.season_files_words(eps)}" for n, (_both, eps) in twice.items() if eps]
    # three libraries: an episode the biggest copy lacks can be in another copy that would go too
    own += [f"{n} may have episodes the biggest copy lacks" for n in each if g.get("app") == "sonarr"
            and sum(map(len, twice[n])) < sum(not r.get("shared") for r in g["copies"][n])]
    if any(r.get("shared") for n in each for r in g["copies"][n]):
        own.append("some are one file that two libraries list")
    if own:
        return f"{_gb2(back)} is kept twice; {', '.join(own)}: don't delete the whole copy"
    which = f"the {', '.join(each)} cop{'y' if len(each) == 1 else 'ies'}"
    if g.get("app") == "sonarr":
        return (f"{_gb2(back)} back if {which} {'goes' if len(each) == 1 else 'go'} (a whole series is deleted in "
                "Sonarr)")
    # a fact, not a button's words: the button is Delete this copy… in the copy's own column
    return f"{sentence_case(which)}: {_gb2(back)} back"


def copies_fold_href(keep, srt, dd, p, g):
    """a title's link in the Copies summary: this same page with its fold open (?open=), at the fold"""
    fid = f"cp-{g['app']}-{_int(g['id'])}"
    return page_url("/storage", **dict(keep, sort=srt, dir=dd if srt else None, page=p if p > 1 else None,
                                       open=fid)) + "#" + fid


def _series_name_key(x):
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"\s*\(\d{4}\)\s*\Z", "", str(x or "")).lower())


def series_title_folder(path):
    """a Sonarr file's series folder: title_folder, then one more step up for "{Series} Season N" when {Series} is
    the parent folder's own name ("/tv/Show/Show Season 5/x.mkv" -> "/tv/Show"; "/tv/Open Season 2006/x.mkv" stays)"""
    d = title_folder(path)
    m = _SERIES_SEASON_DIR_RX.match(os.path.basename(d))
    up = os.path.dirname(d)
    if m and up not in ("", "/") and _series_name_key(m.group(1)) and \
            _series_name_key(m.group(1)) == _series_name_key(os.path.basename(up)):
        return up
    return d


def series_folder(rs):
    """a series' folder on Storage → Copies: its files' series folder ("Show/Season 4" and "Show/Show Season 5" both
    give "Show"); when the files are under different folders, the one most of them use (never a common parent such as
    a library root or a mount point)"""
    fs = [series_title_folder(str(r.get("path") or "")) for r in rs if str(r.get("path") or "").startswith("/")]
    if not fs:
        return title_folder(str((rs[0] if rs else {}).get("path") or ""))
    counts = {}
    for f in fs:
        counts[f] = counts.get(f, 0) + 1
    return max(fs, key=lambda f: (counts[f], -fs.index(f)))


def series_arr_link(rs, arrs):
    """(href, words) of a series' copy in its Sonarr: the series page (/series/<slug>) when the storage report has
    its slug, else the library's own address (an older storage report has no slug); ("", "") when the Apps check
    has no address for it"""
    n = str((rs[0] if rs else {}).get("lib"))
    a = arrs.get(n) or {}
    ui = str(a.get("ui") or "")
    if not ui.startswith(("http://", "https://")):
        return "", ""
    name = APP_NAMES.get(a.get("app"), "Sonarr")
    slug = next((str(r.get("slug")) for r in rs if re.match(r"^[a-z0-9-]{1,200}\Z", str(r.get("slug") or ""))), "")
    if slug:
        return ui.rstrip("/") + "/series/" + slug, f"Open in {name} ↗"
    return ui.rstrip("/") + "/", f"Open {name} ↗"


def series_copy_links(rs, libs, arrs):
    """a series' copy on Storage → Copies: Open the title (each file there) and Open in Sonarr ↗ (the series page,
    where a whole series is deleted; the library's own address when the storage report has no slug); the address is
    the Apps check's and the slug the storage report's"""
    n = str(rs[0].get("lib"))
    if n not in libs or _int(rs[0].get("item")) <= 0:
        return ""
    out = f"<a href='{_e(title_href(n, rs[0].get('item')))}'>Open the title</a>"
    href, words = series_arr_link(rs, arrs)
    if href:
        tip = "" if "/series/" in href else " title='The storage report has no link to this series: search for it there'"
        out += f" · <a href='{_e(href)}' target=_blank rel='noopener noreferrer'{tip}>{_e(words)}</a>"
    return out


def _counted(vals):
    return _count_words(collections.Counter(v for v in vals if v))


def _count_words(c):
    """{word: how often} as "x265 ×12, x264", the four most common, the first seen first when they tie"""
    top = c.items() if len(c) < 2 else sorted(c.items(), key=lambda kv: -kv[1])[:4]
    return ", ".join(f"{k} ×{n}" if n > 1 else str(k) for k, n in top) or "-"


def _storage_copies(d, q):
    sf = d.get("files")
    if not sf:
        return empty_state("No file list yet", "The Storage check (only reads, weekly) lists every library file. This view "
                           "puts the copies of a title kept in more than one library side by side.", "storage-audit",
                           "/storage?view=copies")
    libs = d.get("libs") or {}
    lib_all = sorted({r["lib"] for r in sf["files"] if isinstance(r.get("lib"), str) and r["lib"]})
    lib = q.get("lib") if q.get("lib") in lib_all else ""
    fq = filter_q(q.get("q"))
    groups = storage_copies(sf["files"], lib)
    # one file that two libraries list is no second copy: said in one line, never counted, no button
    # (four libraries can share two files in pairs: then there is one)
    one = [g for g in groups if all(set(_strs(r.get("shared"))) >= set(g["copies"]) - {n} for n, rs in g["copies"].items() for r in rs)]
    groups = [g for g in groups if g not in one] if one else groups
    one_words = (f"{plural(len(one), 'title')} {'is' if len(one) == 1 else 'are'} one file listed by two libraries, not a "
                 f"second copy: {', '.join(_row_title(dict(g, season=None)) for g in one[:5])}"
                 f"{' and more' if len(one) > 5 else ''}. Deleting it in one library would delete the other's file too."
                 ) if one else ""
    one_words = " ".join(x for x in (one_words, copies_left_out_words(sf["files"])) if x)
    one_words = _e(one_words).replace("Settings → General → Folders", "<a href='/settings?tab=general#folders'>Settings → General → Folders</a>")
    # the space you'd get back by keeping only the biggest copy comes first (a 4K next to a 1080p frees the 1080p)
    groups.sort(key=lambda g: (-copies_back(g), -g["bytes"]))
    groups = row_filter(groups, fq, ("title", lambda g: " ".join(g["copies"])))
    srt = q.get("sort") if q.get("sort") in COPIES_SORTS else None
    dd = q.get("dir") if q.get("dir") in SORT_DIRS else ("asc" if srt == "title" else "desc")
    groups = sort_rows(groups, srt, dd, COPIES_SORTS)
    # HD + 4K pairs (one library each) are usually kept on purpose: hidden unless asked for (show4k=1), never in the
    # headline; a title in three libraries with two HD copies stays in the headline
    show4k = q.get("show4k") == "1"
    pairs = [g for g in groups if copies_is_4k_pair(g)]
    same = [g for g in groups if not copies_is_4k_pair(g)]
    n4k = len(pairs)
    if not show4k:
        groups = same
    # a series with other seasons in each library stays in the list, and is not counted as kept twice
    split = [g for g in same if not copies_same_kind(g) and g.get("app") == "sonarr"]
    same = [g for g in same if copies_same_kind(g)]
    pages = max(1, -(-len(groups) // COPIES_PAGE))
    p = min(max(1, _int(q.get("page", 1)) or 1), pages)
    back = page_url("/storage", view="copies", lib=lib, show4k="1" if show4k else None)
    keep = dict(view="copies", q=fq, lib=lib, show4k="1" if show4k else None)

    def chref(k, nd, pg=None):
        return page_url("/storage", **dict(keep, sort=k, dir=nd, page=pg))
    # the plain answer first: only copies at the same resolution count (two 1080p copies), with the space the smaller
    # ones take; the HD + 4K pairs are a link, not a headline
    back_all = sum(copies_back(g) for g in same)
    t4k = page_url("/storage", **dict(keep, show4k=None if show4k else "1", sort=srt, dir=dd if srt else None))
    pair_words = f"{plural(n4k, 'pair')} of an HD and a 4K copy"
    choice = (f" <a href='{_e(t4k)}'>Hide the {pair_words}</a> (kept on purpose in both)." if show4k and n4k else
              f" <a href='{_e(t4k)}'>Show the {pair_words}</a>: usually kept on purpose." if n4k else "")
    if split:
        choice = (f" {plural(len(split), 'series', 'series')} {'is' if len(split) == 1 else 'are'} split between "
                  "libraries, with different episodes in each or file names without a clear episode." + choice)
    lead = (f"<p class=pans><b>{plural(len(same), 'title')} kept twice at the same resolution</b>"
            + (f".<br>{'The second copies of their files take' if any(g.get('app') == 'sonarr' for g in same) else 'Keeping the better copy of each would free'}"
               f" about {_e(size_text(back_all))}" if back_all else "")
            + f".{choice}</p>" if same else
            f"<p class=pans>No title is kept twice at the same resolution.{choice}</p>" if n4k or split else "")
    if not groups and not fq and not lib:
        # A13: nothing to filter: no filter row, the one sentence in the calm dashed card (as Quarantine and
        # Integrity have), the HD + 4K pairs' link with it
        ic = _e(empty_icon("/storage"))
        h2 = ("No title is kept twice at the same resolution" if n4k else "No title has files in two libraries")
        return (f"<section class=empty><span class=eic style='--ic:url(/ui/{ic}.svg)' aria-hidden=true></span>"
                f"<h2>{h2}</h2>" + (f"<p>{choice.strip()}</p>" if choice else
                                    f"<p>From the storage report, {_e(when_plain(sf.get('at')))}.</p>")
                + (f"<p>{one_words}</p>" if one_words else "") + "</section>")
    out = [lead + (f"<p class=mut>{one_words}</p>" if one_words else ""),
           "<form method=get action='/storage' class=filters><input type=hidden name=view value=copies>"
           + ("<input type=hidden name=show4k value=1>" if show4k else "")
           + "".join(f"<input type=hidden name={k} value='{_e(v)}'>" for k, v in (("sort", srt), ("dir", dd)) if srt)
           + q_input(fq, "filter by title or library") + " "
           + _storage_select("lib", [("", "All libraries")] + [(x, x) for x in lib_all], lib, "Library")
           + "<button>Filter</button>"
           + (f" <a href='{_e(clear_url('/storage', {'view': 'copies'}))}'>Clear</a>" if fq or lib else "") + "</form>",
           "<details class=hfold><summary>About this list</summary>" + help_list(
               [f"Titles with files in more than one library (the same TMDB or TVDB id), the most space you'd get "
                f"back first. From the storage report, {when_plain(sf.get('at'))}.",
                "A 4K library next to an HD one (1080p or less) is usually on purpose: those pairs are hidden until "
                "you show them, and the headline counts only titles kept twice at the same resolution (a title in "
                "three libraries with two HD copies counts, for its HD copies).",
                "Of a movie's copies, the one with the lower score can go; with equal scores, the smaller one. When a "
                "score or a resolution isn't known, or the best score has the lower resolution, no copy is named. "
                "Of a series, the biggest copy is the one to keep; a damaged episode in it is named, to replace first. A "
                "movie's copy that failed the last integrity scan goes before all that. To fix → Storage ideas uses the same rule.",
                Html("<b>Delete this copy…</b> asks first: Radarr/Sonarr deletes the one file (into its Recycle Bin if "
                     "it has one) and unmonitors the title in that library, so it isn't downloaded again.")]) +
           "</details>"]
    if not groups:
        # Show all clears the library too (an empty lib= also clears the one this page remembers), as on Space hogs
        out.append(nothing_matches(fq, clear_url("/storage", {"view": "copies", "show4k": "1" if show4k else ""}),
                                   f" in {lib}" if lib else "")
                   if fq else "" if n4k else "<p>No title has files in two libraries.</p>")
        return "".join(out)
    shown = groups[(p - 1) * COPIES_PAGE:p * COPIES_PAGE]
    if any(g["app"] == "sonarr" for g in shown):
        # a series has no one-press delete here: the way to do it, said before its rows, not folded. The Sonarr link
        # is promised only when a row has one (the Apps check knows the library's address)
        arrs = d.get("arrs") or {}
        linked = any(series_arr_link(rs, arrs)[0] for g in shown if g["app"] == "sonarr"
                     for n, rs in g["copies"].items() if n in libs)
        out.append("<p class=mut>A series' copy goes in Sonarr: unmonitor the series in that library, then delete its "
                   "files there" + (" (the Sonarr link on its row)" if linked else "") + ". Open the title shows each "
                   "file.</p>")
        blind = sorted({n for g in shown if g["app"] == "sonarr" for n, rs in g["copies"].items() if any(r.get("unchecked") for r in rs)})
        if blind:
            out.append(f"<p class=warn>Optimizearr can't check that the files of {_e(' and '.join(blind))} are on the disk, because no "
                       "storage folder is set for them. Open the title there first, or <a href='/settings?tab=general#folders'>"
                       "set the storage folders</a>.</p>")
    # review 4 (B10): the summary is a card, as every other list is; with only HD + 4K pairs on the page the "smaller
    # copy" column would say the same words on every row (the headline says it once), so it is left out
    pairs_only = all(copies_is_4k_pair(g) for g in shown)
    out.append("<section class=cpsumc><table class=cpsum><tr>" + sort_th("title", "title", srt, dd, chref)
               + sort_th("copies", "size", srt, dd, chref, first="desc")
               + ("" if pairs_only else sort_th("what can go", "back", srt, dd, chref, first="desc"))
               + "</tr>" + "".join(
        f"<tr><td><a href='{_e(copies_fold_href(keep, srt, dd, p, g))}'>{_e(_row_title(dict(g, season=None)))}</a></td>"
        f"<td>{' · '.join(f'{_e(n)} {_gb2(copies_bytes(g, n))}' for n in g['copies'])}</td>"
        + ("" if pairs_only else
           f"<td>{_e(COPIES_PAIR_WORDS if copies_is_4k_pair(g) else copies_smaller_words(g))}</td>") + "</tr>"
        for g in shown) + "</table></section>")
    for gi, g in enumerate(shown):
        names = list(g["copies"])
        # the suggested ones to delete (arrtool.copies_rule); none when the rule can't tell
        rule = arrtool.copies_rule(g["app"], g["copies"])
        smaller, best = set(rule["goes"]), {n: [r.get("score") for r in g["copies"][n]] for n in rule["kept"]}

        def goes_words(n, g=g, best=best):
            if any(r.get("bad") for r in g["copies"][n]):
                return "damaged" if g["app"] == "radarr" else "has damaged files"
            low = g["app"] == "radarr" and not any(g["copies"][n][0].get("score") in v for v in best.values())
            return "lower score" if low else "smaller"
        head = "<tr><th><span class=sr>Select</span></th>" + "".join(
            f"<th>{title_link(n, n, g['copies'][n][0].get('item'), libs)}"
            # G7: a suggestion, so the blue finding pill p-note (amber means "needs you")
            + (f"<div><span class='pill p-note'>{goes_words(n)}: {_gb2(copies_twice_bytes(g, n))} back</span></div>"
               if n in smaller else "")
            + (f"<div><span class='pill p-warn'>damaged: {_e(rule['replace'][n][0])}. Replace it first</span></div>"
               if n in rule["replace"] else "")
            + ("<div><span class='pill p-warn'>not scanned yet: play it first</span></div>"       # 1.2.10: beside a damaged one
               if smaller and n not in smaller and any(r.get("unscanned") for r in g["copies"][n]) else "") + "</th>" for n in names) + "</tr>"
        if g["app"] == "radarr":
            cols = {n: max(rs, key=lambda r: _int(r.get("size"))) for n, rs in g["copies"].items()}

            def line(label, fn, cols=cols):
                # data-l: the row's label again on each cell, for the phone's one-library-under-the-other cards
                return f"<tr><th>{_e(label)}</th>" + "".join(f"<td data-l='{_e(sentence_case(label))}'>{fn(cols[n])}</td>"
                                                           for n in names) + "</tr>"

            def act(r):
                # every copy's button has the red outline: each deletes a file (H2). The blue "lower score: N GB back"
                # pill in the column head alone marks the suggested copy (the same gate and confirm page either way)
                return delete_copy_form(r, back, libs)
            body = (line("quality", lambda r: _e(r.get("quality") or "-")) +
                    line("codec", lambda r: codec_pill(r.get("codec")) + (f" <span class=mut>{_e(r.get('video'))}</span>"
                                                                     if codec_detail(r.get("codec"), r.get("video"))
                                                                     else "")) +
                    line("resolution", lambda r: _e(r.get("res") or "-")) + line("HDR", lambda r: _e(r.get("hdr") or "-")) +
                    line("audio", lambda r: _e(r.get("audio") or "-")) + line("size", lambda r: _gb2(r.get("size"))) +
                    line("score", lambda r: score_pill(r.get("score")) or "-") +
                    line("path", lambda r: f"<span class=mut>{wrap_path(short_path(r.get('path')))}</span>") +
                    line("", act))
        else:
            def sline(label, fn):
                return f"<tr><th>{_e(label)}</th>" + "".join(f"<td data-l='{_e(sentence_case(label))}'>"
                                                           f"{fn(g['copies'][n])}</td>" for n in names) + "</tr>"
            scores = lambda rs: [r.get("score") for r in rs if isinstance(r.get("score"), int)]   # noqa: E731
            body = (sline("files", lambda rs: str(len(rs))) +
                    sline("codec", lambda rs: _e(_counted(r.get("codec") for r in rs))) +
                    sline("resolution", lambda rs: _e(_counted(r.get("res") for r in rs))) +
                    sline("HDR", lambda rs: _e(_counted(r.get("hdr") for r in rs))) +
                    sline("audio", lambda rs: _e(_counted(r.get("audio") for r in rs))) +
                    sline("size", lambda rs: _gb2(sum(_int(r.get("size")) for r in rs))) +
                    sline("score", lambda rs: (f"{min(scores(rs)):+,d} … {max(scores(rs)):+,d}" if scores(rs) else "-")) +
                    sline("folder", lambda rs: f"<span class=mut>{wrap_path(short_path(series_folder(rs)))}</span>") +
                    sline("", lambda rs: series_copy_links(rs, libs, d.get("arrs") or {})))
        # one fold per title: its heading says each library's size and what keeping the biggest copy would free;
        # the first three open
        # G7: "radarr 12.8 GB" never breaks between the library and its size on a phone
        sizes = " vs ".join(f"<span class=nw>{_e(n)} {_gb2(copies_bytes(g, n))}</span>" for n in names)
        words = copies_smaller_words(g)
        pair = copies_is_4k_pair(g)
        # 1.0.6 L8: the dot after the title is hidden on a phone, where the sizes start their own line
        head_html = (f"{_e(_row_title(dict(g, season=None)))} <span class='mut cph'><span class=cpsep>· </span>{sizes}"
                     + (f" · {_e(COPIES_PAIR_WORDS)}" if pair else f" · {_e(words)}" if words else "")
                     + "</span>")
        # every comparison folded: the summary table above is the list; a title opens its own
        fid = f"cp-{g['app']}-{_int(g['id'])}"
        out.append(fold_section(fid, head_html, f"<table class=sbs>{head}{body}</table>",
                                open_=q.get("open") == fid, cls="copies"))
    out.append(pager(lambda n: chref(srt, dd if srt else None, n), p, pages))
    return "".join(out)


# what the quarantine catches and what it doesn't, said the same way on Storage → Quarantine and on its turn-on confirm
QUARANTINE_CATCHES = ("It catches only files this tool's own buttons take out of library or torrent folders: "
                      "Quarantine… on untracked or orphaned files, and a torrent client's Remove with files when its "
                      "files are under one of the media folders, on the same disk (its confirm says whether they go "
                      "to the quarantine or the client deletes them). It does "
                      "not catch deletes made through Radarr or Sonarr (Delete this copy…, Replace file…, Leaving "
                      "Soon, or a delete in Radarr/Sonarr itself: those go to Radarr/Sonarr's Recycle Bin, if it has one) or queue "
                      "cleaning's removals (the download client deletes those).")


# Move back… takes a quarantine move back for this many days after it (To fix → Storage ideas, Storage → Quarantine)
QUARANTINE_UNDO_DAYS = 30
QUARANTINE_UNDO_HREF = "/fix?tab=storage"
QUARANTINE_WHAT = ("a holding folder for files no Radarr or Sonarr title uses, so a removal can be undone: files this "
                   "tool's own buttons remove are moved there instead of deleted")


EXPIRE_WHERE = "Settings → Rules → Quarantine rules"
EXPIRE_WHERE_HTML = f"<a href='/settings?tab=rules&amp;open=quarantine#int-quarantine'>{EXPIRE_WHERE}</a>"


def quarantine_expire_words(exp, cleanup):
    """what happens to quarantined files later, truthfully: Empty expired… is the one delete, off until its own switch
    on Settings turns it on"""
    exp = _int(exp)
    if cleanup:
        return (f"Once a dated folder is older than {exp} days, Empty expired… on Storage → Quarantine deletes its "
                "files for good (it asks first), but only while the copy they were a second one of is still there.")
    return (f"Files in the quarantine aren't deleted: Empty expired… (the one delete, for folders older than {exp} "
            f"days) is off until you turn it on on {EXPIRE_WHERE}.")


def quarantine_undo_link(words=None):
    """the link the quarantine confirms and pages give for Move back…"""
    return (f"<a href='{QUARANTINE_UNDO_HREF}'>{_e(words or 'Move back… on To fix → Storage ideas')}</a> "
            f"({QUARANTINE_UNDO_DAYS} days)")


def quarantine_batches_in(f, undo):
    """the Move back… batches (journal ids) whose files went into dated folder f: by the files' new paths, which
    the journal keeps"""
    base = os.path.join(str(f.get("root") or ""), str(f.get("dir") or arrtool.QUARANTINE_DIR), str(f.get("day") or ""))
    out = []
    for b, v in (undo or {}).items():
        ds = [str(x) for x in (v.get("dsts") or []) if x] if isinstance(v, dict) else []
        if any(x.startswith(base + "/") or os.path.realpath(os.path.dirname(x)).startswith(base + "/")
               or os.path.realpath(os.path.dirname(x)) == base for x in ds):
            out.append(b)
    return out


def _storage_quarantine(d, q):
    qd = d.get("quarantine") or {}
    conf, folders = qd.get("conf") or {}, qd.get("folders") or []
    undo = qd.get("undo") if isinstance(qd.get("undo"), dict) else {}
    exp, cap = _int(conf.get("expire_days")), _int(conf.get("max_per_confirm"))
    on = conf.get("enabled") is True
    if not conf.get("roots"):
        # first what's wrong and how to set it, not help about folders that can't exist yet
        # why you'd want one, the one thing it needs, where it is turned on; the file's details folded (advanced)
        # optional, so the calm dashed card (never an amber needs-you box): one sentence, one link, the details folded
        keep_w = f" for {exp} days" if exp else ""
        ic = _e(empty_icon("/storage"))
        return (f"<section class=empty><span class=eic style='--ic:url(/ui/{ic}.svg)' "
                f"aria-hidden=true></span><h2>No quarantine yet</h2><p>Quarantine keeps files this tool removes"
                f"{keep_w} so a mistake can be undone.</p><p><a class=btn href='/settings?tab=general#folders'>"
                "Set up quarantine →</a></p>"
                "<details class=hfold><summary>What it catches, and what it doesn't</summary>"
                f"<p class=mut>{_e(QUARANTINE_CATCHES)}</p><p class=mut>Setting it up: fill in your media folders under "
                "Settings → General → Folders (or <code>quarantine.roots</code> in the config file), then turn it on "
                "under <a href='/settings?tab=rules&amp;open=quarantine#int-quarantine'>Settings → Rules → Quarantine rules</a>.</p></details>"
                "</section>")
    where = Html(f"<code>{_e(arrtool.QUARANTINE_DIR)}/&lt;date&gt;/</code>")
    expire = (f"After {exp} days a dated folder is <b>expired</b>. "
              + ("Empty expired… below deletes its files for good: it asks first, with a tick box, and can't be "
                 "undone. It leaves each file whose kept copy isn't in the library now, or isn't known." if conf.get("cleanup_enabled") else
                 f"Empty expired… (it deletes those files for good) is off: turn it on on {EXPIRE_WHERE_HTML}, behind a red confirm. "
                 "Until then expired files stay until you delete them by hand."))
    about = help_list(
        [Html(f"Move back… puts a move's files back where they were, for {QUARANTINE_UNDO_DAYS} days after the move: "
              f"beside each dated folder below, and on <a href='{QUARANTINE_UNDO_HREF}'>To fix → Storage ideas</a>."),
         Html(expire), QUARANTINE_CATCHES])
    cfg_fold = ("<p class=mut>How many days a folder waits ({exp} now) and Empty expired… are on "
                + EXPIRE_WHERE_HTML + ".</p>").replace("{exp}", str(exp))
    if on:
        out = [f"<p class=pans><b>Quarantine is on.</b> Files this tool's Quarantine… buttons take out of the library "
               f"wait here, in {where} at the top of each media folder, until you move them back or empty them.</p>",
               f"<details class=hfold><summary>About the quarantine</summary>{about}{cfg_fold}</details>"]
    else:
        out = ["<p class=pans><b>Quarantine is off:</b> turn it on on <a href='/settings?tab=rules&amp;open=quarantine#int-quarantine'>"
               "Settings → Rules → Quarantine rules</a>. It is " + _e(QUARANTINE_WHAT) + "."
               + (" Move back… is off too until then: the files below wait where they are." if folders else "")
               + "</p>",
               f"<details class=hfold><summary>About the quarantine</summary>{about}{cfg_fold}</details>"]
    out.append(unread_folders(qd.get("unread"), 0, "files that wait there aren't listed" if folders else
                              "whether files wait there isn't known"))
    if not folders and not qd.get("unread"):
        out.append("<p>The quarantine is empty.</p>")
    by_root = collections.OrderedDict()
    for f in folders:
        by_root.setdefault((f.get("root"), f.get("dir") or arrtool.QUARANTINE_DIR), []).append(f)
    expired_rows, exp_files, exp_bytes = [], 0, 0
    back = "/storage?view=quarantine"
    for (root, qname), fs in by_root.items():
        out.append(f"<section><h3>{_e(short_path(root))}/{_e(qname)}</h3><table><tr><th>date</th>"
                   "<th class=num>age</th><th class=num>files</th><th class=num>size</th><th>state</th><th>files"
                   "</th><th>move back</th></tr>")
        for f in fs:
            age = _int(f.get("age_days"))
            state = ("<span class='pill p-bad'>expired</span>" if f.get("expired") else
                     f"<span class='pill p-mut'>expires in {max(0, exp - age + 1)} days</span>")
            rows = [r for r in f.get("rows") or [] if isinstance(r, dict)]
            if f.get("expired"):
                expired_rows += [(str(f.get("date") or ""), r) for r in rows]
                exp_files, exp_bytes = exp_files + _int(f.get("files")), exp_bytes + _int(f.get("bytes"))
            more = "" if f.get("listed_all") else f"<li class=mut>… and more (only the first {arrtool.QUARANTINE_LIST_MAX} files are listed)</li>"
            lst = (f"<details><summary>{plural(_int(f.get('files')), 'file')}</summary><ul>" + "".join(
                f"<li>{_e(r.get('rel'))} <span class=mut>({_gb2(r.get('size'))})</span></li>" for r in rows) + more +
                "</ul></details>") if rows else "<span class=warn>couldn't be read</span>" if f.get("unread") else \
                f"<span class=mut>not listed (only the first {arrtool.QUARANTINE_LIST_MAX} are)</span>" if _int(f.get("files")) else \
                "<span class=mut>empty</span>"
            # Move back…: the same button (same form, same journal id, same gate) as To fix → Storage ideas' row
            bs = quarantine_batches_in(f, undo) if on else []
            if bs:
                mb = " ".join(act_form({"do": "quarantine-undo", "target": b, "label": "Move back…"}, back)
                              + (f" <span class=mut>{plural(_int((undo.get(b) or {}).get('files')), 'file')}</span>"
                                 if len(bs) > 1 else "") for b in bs)
            elif not on:
                mb = "<span class=mut>off while quarantine is off</span>"
            elif age > QUARANTINE_UNDO_DAYS:
                mb = f"<span class=mut>by hand (Move back… lasts {QUARANTINE_UNDO_DAYS} days)</span>"
            elif _int(f.get("files")) or rows:
                mb = (f"<span class=mut>no Move back… for these files (not moved by a button in the last "
                      f"{QUARANTINE_UNDO_DAYS} days): move them by hand</span>")
            else:
                mb = "<span class=mut>nothing to move back</span>"
            out.append(f"<tr><td>{_e(f.get('date'))}</td><td class=num>{age} d</td><td class=num>{_int(f.get('files'))}"
                       f"</td><td class=num>{_gb2(f.get('bytes'))}</td><td>{state}</td><td>{lst}</td><td>{mb}</td></tr>")
        out.append("</table></section>")
    if expired_rows:                   # oldest first across every media root, as the button says
        expired_rows = [r for _, r in sorted(expired_rows, key=lambda x: x[0])]
        n = max(len(expired_rows), exp_files)                  # the folders' own totals: listings stop early
        gb = max(sum(_int(r.get("size")) for r in expired_rows), exp_bytes)
        if conf.get("cleanup_enabled"):
            rest = qd.get("rest") or {}                                    # the expired files past those listed
            stay = [r for r in expired_rows if r.get("stays")]             # it may be the only copy: never in a press
            go = [r for r in expired_rows if not r.get("stays")] + (rest.get("go") or [])
            left, unknown = len(stay) + _int(rest.get("stay")), _int(rest.get("unknown"))
            least = "At least " if unknown else ""                         # some weren't looked at: they may go, or stay
            if unknown:
                n, gb = len(go), sum(_int(r.get("size")) for r in go)
            else:
                n, gb = n - left, gb - sum(_int(r.get("size")) for r in stay) - _int(rest.get("stay_bytes"))
            take = go[:cap]
            more = f" This press takes the oldest {len(take)}. Press again for the rest." if n > len(take) or unknown else ""
            if take:
                out.append(f"<section class=warn><p><b>{least}{plural(n, 'expired file')}</b> ({_gb2(gb)}) past "
                           f"{exp} days.{_e(more)} " +
                           act_form({"do": "quarantine-expire", "target": ",".join(r["id"] for r in take),
                                     "label": f"Empty expired… ({plural(len(take), 'file')})"}, "/storage?view=quarantine",
                                    "danger") + "</p></section>")
            if left:                                                       # also when all of them are past the listed ones
                out.append(f"<details class=hfold><summary>{least}{plural(left, 'expired file')} Empty expired… leaves: "
                           "each may be your only copy</summary><p class=mut>Delete them by hand when you're sure.</p><ul>"
                           + "".join(f"<li>{_e(r.get('rel'))} <span class=mut>({_gb2(r.get('size'))}): {_e(r['stays'])}"
                                     "</span></li>" for r in stay[:200])
                           + (f"<li class=mut>… and {left - len(stay[:200])} more</li>" if stay and left > len(stay[:200]) else
                              f"<li class=mut>Not listed here: only the oldest {arrtool.QUARANTINE_LIST_MAX} files are.</li>" if not stay else "")
                           + "</ul></details>")
        else:
            out.append(f"<p class=mut>{plural(n, 'expired file')} ({_gb2(gb)}). The Empty expired… button is off: "
                       f"turn it on on {EXPIRE_WHERE_HTML}, behind a red confirm. Or delete them by hand when you're sure.</p>")
    return "".join(out)


def _storage_integrity(d, q):
    rep = d.get("integrity")
    if not rep:
        return empty_state("No integrity scan yet", "Checks every video file once for damage. It only reads: it opens each "
                           "file with ffprobe, a video checker, and remembers it. This view shows how much it has checked.",
                           "integrity-scan", "/storage?view=integrity")
    out = [f"<p class=mut>Last run {when_text(rep.get('at'))}. Each run checks a set number of files it hasn't "
           "seen (or that changed) and remembers the rest by their path, size and date. "
           f"<a href='{schedule_href('integrity-scan')}'>When it runs</a></p>"]
    per = rep.get("per_library") if isinstance(rep.get("per_library"), dict) else {}
    lib_files = d.get("lib_files") or {}
    fails = len(rep.get("failures") or []) if isinstance(rep.get("failures"), list) else 0
    unchecked = len(rep.get("unchecked") or []) if isinstance(rep.get("unchecked"), list) else 0
    checked_any = bool(per) or bool(_int(rep.get("files"))) or fails or unchecked or _int(rep.get("cached")) \
        or _int(rep.get("scanned"))
    if rep.get("skipped"):
        sk = str(rep.get("skipped"))
        no_map = "path_map" in sk
        if "ffprobe" in sk.lower():
            why = "this image has no ffprobe, so the scan can't look inside files"
        elif no_map:
            why = "it didn't know where Radarr and Sonarr's folders are on this machine"
        else:
            why = ""
        # no folder map: the fix is the Folders field (where the arrs' folders are mounted here); once it is filled
        # in, the next run checks
        if no_map and d.get("folders_set"):
            nxt = (" Folders are set now: the next run will check. "
                   f"<a href='{schedule_href('integrity-scan')}'>When it runs</a>")
            cls = "mut"
        elif no_map:
            nxt = (" Set where Radarr and Sonarr's folders are mounted here: Folders on <a href='/settings?tab=general#folders'>"
                   "Settings → General</a>.")
            cls = "warn"
        else:
            nxt, cls = "", "warn"
        head = "<b>Nothing checked yet.</b> " if not checked_any else ""
        # a known reason in plain words only; an unknown one is shown as the scan wrote it
        body = f"The last run did nothing: {_e(why or sk)}.{nxt}"
        out.append(f"<section class={cls}><p>{head}{body}</p></section>")
        if not checked_any:
            return "".join(out)
    gone = [f"{_e(n)} ({_int(v.get('unreadable'))} of {plural(v.get('files'), 'file')} not there)"
            for n, v in sorted(per.items()) if isinstance(v, dict) and _int(v.get("unreadable"))]
    if gone:
        out.append(f"<section class=warn><p>The last run couldn't read the folder of {', '.join(gone)}. Is it mounted? "
                   "What earlier runs found is kept.</p></section>")

    def bar(done, total):
        pct = int(100 * done / total) if total else 0
        return (f"<span class=dbar role=img aria-label='{pct}% checked'><span class={'d-ok' if pct >= 100 else 'd-warn'} "
                f"style='--w:{pct}'></span></span>{pct}%")
    rows = [(str(n), _int(v.get("files")), _int(v.get("checked"))) for n, v in sorted(per.items()) if isinstance(v, dict)]
    if rows:
        out.append("<table><tr><th>library</th><th class=num>files checked</th><th class=num>library files</th>"
                   "<th>coverage</th></tr>")
        for n, files, done in rows:
            arr_n = lib_files.get(n)
            out.append(f"<tr><td>{_e(n)}</td><td class=num>{done}</td><td class=num>{files}"
                       + (f" <span class=mut>(Storage check: {_int(arr_n)})</span>" if arr_n is not None and
                          _int(arr_n) != files else "") + f"</td><td>{bar(done, files)}</td></tr>")
        tf, td = sum(r[1] for r in rows), sum(r[2] for r in rows)
        out.append(f"<tr><th>all</th><th class=num>{td}</th><th class=num>{tf}</th><th>{bar(td, tf)}</th></tr></table>")
    elif _int(rep.get("files")):
        tf = _int(rep.get("files"))
        td = min(tf, _int(rep.get("cached")) + _int(rep.get("scanned")))
        out.append(f"<p>{td} of {tf} library files checked {bar(td, tf)}. <span class=mut>Per library after the next "
                   "run.</span></p>")
    out.append(f"<p>{plural(fails, 'file')} fail to decode, {unchecked} couldn't be checked (tried again), "
               f"{_int(rep.get('left'))} left for later runs. " +
               (f"<a href='/fix?area=decode'>{_e(FIX_AREAS['decode'])}</a> (To fix) has Replace file… for each." if
                fails else "") + "</p>")
    return "".join(out)


def remembered_lib_html(path, lib):
    """R04-5 / R19-08 / F4-14: one line at the top of a page whose library filter came from the cookie (the owner's
    last pick on that page), not the address: which library, and the way to every library (lib= empty clears the
    memory, _remember_lib). "" when the filter wasn't remembered"""
    if not lib or path not in ("/upgrades", "/queue", "/storage", "/mismatches"):
        return ""
    return lib_filter_note(path, lib, last=True)


def lib_filter_note(path, lib, last=False):
    """live review (library-13): the one notice every library page shows for its library filter, the same words and
    box on each: "Showing radarr only (your last pick) · Show every library" (last: the filter came from the cookie).
    The link's empty lib= also clears the remembered pick"""
    return (f"<p class='remlib' role=status>Showing <b>{_e(lib)}</b> only"
            + (" <span class=mut>(your last pick)</span>" if last else "")
            + f" · <a href='{_e(path)}?lib='>Show every library</a></p>")


def render_storage(d, q, note="", err="", disk=None, remembered=""):
    """/storage: the disk space header, then Space hogs, Copies side by side, Quarantine, Integrity scan (read-only
    views; the buttons are the existing Stage: Efficient and Delete this copy…, and Empty expired…). remembered: the
    library the filter came from the cookie for (remembered_lib_html)"""
    view = d.get("view") if d.get("view") in STORAGE_VIEWS else "hogs"
    # review 3 (B8): the hubs' tab strip (regular gray tabs, the selected one marked), as every other page's
    bar = "<div class=hub role=navigation aria-label='Storage views'>" + "".join(
        f"<a href='/storage?view={v}'{' aria-current=page' if v == view else ''}>{_e(lbl)}</a>"
        for v, lbl in STORAGE_VIEWS.items()) + "</div>"
    body = {"hogs": _storage_hogs, "space": _storage_space, "copies": _storage_copies, "quarantine": _storage_quarantine,
            "integrity": _storage_integrity}[view](d, q)
    # the page starts with its tabs like every other hub, Disk space sits in Space hogs (the view
    # it is about), and the browser tab names the view
    return page("Storage", flash_html(note, err) + remembered_lib_html("/storage", remembered) + bar
                + (folders_note("/storage?view=" + view) if view in ("hogs", "space", "copies") else "")
                + (storage_disk_strip(disk, d.get("libs")) if disk and view in ("hogs", "space") else "") + body
                + (storage_copies_html(d.get("file_copies")) if view == "hogs" else ""),
                current="/storage", doc_title=f"{STORAGE_VIEWS[view]} · Storage")


def storage_disk_strip(disk, libs=None):
    """live review (library-19): Space hogs' disk space as one line, its table in a fold under it, so the first hog
    is on the first screen. The fold opens by itself when a bar is amber or red: the cache pool from 80% used, a libraries'
    disk when it is nearly full"""
    card = render_disk(disk, libs)
    if "<section id=disk>" not in card:
        return card                     # no total known: render_disk's own one line
    bits = []
    for r in disk[:6]:
        pct = r.get("pct")
        bits.append(f"{_gb(r.get('free'))} free <span class=mut>({_e(r.get('location'))}"
                    + (f", {pct}% used" if isinstance(pct, int) else "") + ")</span>")
    hot = any(r["low"] if "low" in r else isinstance(r.get("pct"), int) and r["pct"] >= 80 for r in disk)
    return (f"<details class='hfold diskstrip' id=disk{' open' if hot else ''}><summary><b>Disk space:</b> "
            + " · ".join(bits) + "</summary>" + card.replace("<section id=disk>", "<section>", 1) + "</details>")


LANE_WORDS = {"cutoff": "Cutoff unmet", "missing": "Missing", "upgrade": "Upgrades", "recent": "Recently added"}
# the upgrade search's lanes as the page names them, never the config key: four upgrade kinds, the one by the owner's
# own scores (1.2.0), then three fix kinds
SWEEP_LANE_WORDS = {"x264": "x264 files", "cf_score": "x265 below its best rank", "cutoff": "Cutoff unmet",
                    "missing": "Missing", "own_score": "Your own scores", "language": "Wrong audio language",
                    "hdr": "4K HDR fix", "badfile": "Broken files"}
# each kind in one plain line (the Upgrade search page's table)
SWEEP_LANE_WHAT = {
    "x264": "x264 files an x265 rank would replace",
    "cf_score": "x265 files scoring well below the best rank their profile reaches",
    "cutoff": "Radarr/Sonarr's own Cutoff unmet list",
    "missing": "Radarr/Sonarr's own Missing list (released, no file)",
    "own_score": "files that score under the number you set for their library, in libraries that keep their own "
                 "custom formats",
    "language": "files whose name marks the wrong audio language, so a right-language copy scores higher",
    "hdr": "4K files with Dolby Vision and no HDR10 fallback, SDR or generated HDR, where the profile scores a "
           "clean HDR copy higher",
    "badfile": "files the import check found broken. One that comes back the same, or after 2 empty searches, "
               "rests 90 days and is listed for Replace file…"}
SWEEP_FIX_LANES = ("language", "hdr", "badfile")
# the kinds that are off until the owner gives them searches a day on Schedule: each is a writer switch from 0 up
SWEEP_SET_LANES = ("own_score",) + SWEEP_FIX_LANES
SWEEP_LANE_OFF = "off until you set a daily limit"


def sweep_lane_words(lane):
    return SWEEP_LANE_WORDS.get(str(lane or ""), str(lane or "-"))


# Upgrades' section of titles the arr replaced with a lower-scoring copy or swapped back and forth: the same name as
# To fix's list of them
UPGRADE_LOOP_HEAD = LOOPS_NAME
UPGRADE_FLAG_FILTERS = ("real", "legacy")       # ?kind= on Upgrades' list (A22)
# Find's result line for that section: named as the page names it
UPGRADE_FIND_LABEL = f"Upgrades ({UPGRADE_LOOP_HEAD.lower()})"
# a flagged title's kind, as its count says it: (kind, words for one, words for many)
UPGRADE_FLAG_KINDS = (("loop", "going back and forth", "going back and forth"),
                      ("down", "replaced with a lower-scoring copy", "replaced with a lower-scoring copy"),
                      ("x264", "x265 copy replaced by x264", "x265 copies replaced by x264"),
                      ("other", "other title", "other titles"))
# the marks on a title's card, said once above the list (1.0.9 item 10: a tiny legend, one mark per line's idea)
UPGRADE_CHAIN_KEY = ("<ul class='mut ukey'><li><b>Key:</b></li>"
                     "<li><span class='tier lt-tunk'>rank</span> in its color on your ladder</li>"
                     "<li><span class=ok>+500</span> <span class=bad>−1,900</span> the score against the file it "
                     "replaced</li>"
                     "<li>new: the title's first copy</li>"
                     "<li><b>?</b> the old score isn't on record</li></ul>")


def upgrade_flag_kind(it):
    """a flagged title's kind: "loop" (imported again and again), "down" (a lower-scoring copy replaced its file),
    "x264" (an x265 copy replaced by x264 at the same or an unknown score) or "other" (none of these: an older report's
    steady climb, whose "imported N times" upgrade_flags drops)"""
    fl = upgrade_flags(it)
    if any(x.startswith("imported ") for x in fl):
        return "loop"
    ch = it.get("chain") if isinstance(it, dict) and isinstance(it.get("chain"), list) else []
    if "score went down" in fl or any(isinstance(c, dict) and c.get("change") == "down" for c in ch):
        return "down"
    return "x264" if "x265 replaced by x264" in fl else "other"


def upgrade_flagged(r):
    """a library's flagged titles as Upgrades and To fix's Replaced with worse list both list them: a steady climb an older
    report still flagged (flags, none of them a loop now) is left out by both, so one title is counted once on each
    page (A8: Upgrades listed it, To fix didn't)"""
    return [it for it in ((r.get("flagged") or []) if isinstance(r, dict) and isinstance(r.get("flagged"), list) else [])
            if isinstance(it, dict) and not (_strs(it.get("flags")) and not upgrade_flags(it))]


def upgrade_flag_counts(insts):
    """{kind: count} over every library's flagged titles: all of them, the set To fix's Replaced with worse list counts too (the
    list on Upgrades shows ROW_CAP a library and says how many more there are)"""
    out = collections.Counter()
    for r in (insts or {}).values():
        for it in upgrade_flagged(r):
            out[upgrade_flag_kind(it)] += 1
    return out


def upgrade_flag_words(cnt):
    """"3 going back and forth, 15 replaced with a lower-scoring copy" (only the kinds there are)"""
    return ", ".join(f"{cnt[k]:,} {one if cnt[k] == 1 else many}" for k, one, many in UPGRADE_FLAG_KINDS if cnt.get(k))


def upgrade_lib_anchor(n):
    """the id of a library's fold on Upgrades"""
    return "u-" + re.sub(r"[^A-Za-z0-9_-]+", "-", str(n))[:60]


def upgrade_lib_href(n):
    """a library's fold on Upgrades, open: the page for that library alone, at its fold"""
    return page_url("/upgrades", lib=n) + "#" + upgrade_lib_anchor(n)


def count_words(n, one, many=None):
    """'1 import', '1,229 imports': plural() with thousands separators"""
    n = _int(n)
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def rank_words(t):
    """a report's rank label as the page says it: "(no rank)" -> "no rank" """
    t = str(t or "")
    return "no rank" if t in ("(no rank)", "(no tier)") else t


# an upgrade report from before 1.1.3 named a bonus ("x265 Bluray source") as an import's rank. Which rank it was is
# not in the report when the import's own format list isn't
RANK_NOT_KEPT = "x265 rank not recorded"
_OLD_RANK_RX = re.compile(r"\bQxR\b|x265 ")


def real_ranks_only(rep):
    """an upgrade report with each import's real rank (A4): a label that is no rank format is worked out again from the
    import's own formats, or says the rank wasn't recorded. A report made since has nothing to change"""
    ranks = arrtool.rank_format_names(tiers_data())

    def wrong(t):
        t = str(t or "")
        return bool(_OLD_RANK_RX.search(t)) and t != RANK_NOT_KEPT and not arrtool.rank_of_formats([t], ranks)

    def names(v):
        return [str(x) for x in v] if isinstance(v, list) else None

    def fixed(r):
        if not (wrong(r.get("tier")) or wrong(r.get("old_tier"))):
            return r
        r, new = dict(r), names(r.get("formats"))
        if wrong(r.get("tier")):
            r["tier"] = RANK_NOT_KEPT if new is None else arrtool.rank_of_formats(new, ranks) or "(no rank)"
        if wrong(r.get("old_tier")):
            # what the replaced file matched: the new one's formats, less the gained, plus the lost
            was = None if new is None or names(r.get("lost")) is None else \
                [x for x in new if x not in (names(r.get("gained")) or [])] + names(r["lost"])
            r["old_tier"] = RANK_NOT_KEPT if was is None else arrtool.rank_of_formats(was, ranks) or "(no rank)"
        return r

    for v in rep["instances"].values():
        rows = {}
        for k in ("recent", "recent_more"):
            if isinstance(v.get(k), list):
                v[k] = [fixed(r) if isinstance(r, dict) else r for r in v[k]]
                rows.update({(str(r.get("key")), str(r.get("date"))): r for r in v[k] if isinstance(r, dict) and r.get("date")})

        def chained(c, key):
            """a flagged title's import keeps no formats: its row in the list above has them"""
            if not isinstance(c, dict) or not (wrong(c.get("tier")) or wrong(c.get("old_tier"))):
                return c
            r = rows.get((str(key), str(c.get("date")))) or {}
            return dict(c, **{k: (r.get(k) or RANK_NOT_KEPT) for k in ("tier", "old_tier") if wrong(c.get(k))})
        v["flagged"] = [dict(it, chain=[chained(c, it.get("key")) for c in it["chain"]])
                        if isinstance(it.get("chain"), list) else it for it in v["flagged"]]
        halves = [[x.strip() for x in re.split(r"->|→", str(m[0]), maxsplit=1)] for m in v["moves"]]
        if any(wrong(x) for h in halves for x in h):
            if len(rows) == _int(v.get("imports")):
                # every import is listed: count the moves again from them
                n = collections.Counter(f"{r['old_tier']} -> {r['tier']}" for r in rows.values() if r.get("old_tier"))
            else:
                n = collections.Counter()
                for h, m in zip(halves, v["moves"]):
                    n[" -> ".join(RANK_NOT_KEPT if wrong(x) else x for x in h)] += _int(m[1])
            v["moves"] = [list(x) for x in n.most_common(15)]
    return rep


def score_change_html(c):
    """an import's score against the file it replaced, as one colored signed number: "+500" (green), "−1,900"
    (red), "±0"; "new" for a title's first copy, "?" when the old score isn't on record (UPGRADE_CHAIN_KEY)"""
    if not isinstance(c, dict):
        return ""
    ch = str(c.get("change") or "")
    if ch == "new":
        return "<span class='mut sdel' title='the title had no file before'>new</span>"
    sc, o = _score_int(c.get("score")), _score_int(c.get("old_score"))
    if sc is not None and o is not None:
        d = sc - o
        if d > 0:
            return f"<span class='ok sdel' title='scored higher than the file it replaced'>+{d:,}</span>"
        if d < 0:
            return f"<span class='bad sdel' title='scored lower than the file it replaced'>−{-d:,}</span>"
        return "<span class='mut sdel' title='the same score as the file it replaced'>±0</span>"
    if ch == "down":
        return "<span class='bad sdel' title='scored lower than the file it replaced'>lower</span>"
    if ch == "up":
        return "<span class='ok sdel' title='scored higher than the file it replaced'>higher</span>"
    if ch in ("?", "same") or c.get("old") or c.get("old_tier"):
        return "<b class='mut sdel' title='the score of the file it replaced is not on record'>?</b>"
    return ""


def upgrade_chain_html(it, n=None):
    """a flagged title's imports, oldest first, as a small timeline (1.0.9 item 10): one short line each, the date,
    the rank, the score and its change (score_change_html). The release names are on the card's Was/Now pair and its
    one Explain, not on every line. A long chain shows its last three imports, the rest behind a fold"""
    items = []
    for c in (it.get("chain") if isinstance(it, dict) and isinstance(it.get("chain"), list) else []):
        if not isinstance(c, dict):
            continue
        ch = str(c.get("change") or "")
        sc = _score_int(c.get("score"))
        sc_w = f"{sc:,}" if sc is not None else str(c.get("score", ""))
        tier = rank_words(c.get("tier"))
        items.append(f"<li class='c-{_e(ch if ch in ('up', 'down', 'same', 'new') else 'same')}'>"
                     f"<span class='mut cwhen'>{_when(c.get('date'))}</span> "
                     f"{tier_chip(tier) if tier else ''} <b title='score at import'>{_e(sc_w)}</b> "
                     f"{score_change_html(c)}</li>")
    if not items:
        return ""
    if len(items) > 3:
        return (f"<details class=chainmore><summary>{count_words(len(items) - 3, 'earlier import')}</summary>"
                "<ol class=chain>" + "".join(items[:-3]) + "</ol></details><ol class=chain>" + "".join(items[-3:])
                + "</ol>")
    return "<ol class=chain>" + "".join(items) + "</ol>"


def loop_best_lost(ch, pick, r):
    """1.1.3 (LIB-6): the best copy this chain (the last 30 days) had and lost, when it scored clearly more (a rank step)
    than the copy there now and the pair shown (pick) doesn't say it -> {"score", "release", "date", "now",
    "now_release"} (best_lost_words), else None. A replaced file's score is the one the report settled on: its
    release's, when its name alone scored it too high (old_release). Both sides by one scorer"""
    last = ch[-1] if ch else {}
    now_, by = _score_int(last.get("score")), last.get("by")
    best = None
    for c in ch:
        a = _score_int(c.get("old_score"))
        if c.get("change") == "down" and a is not None and c.get("by") == by and \
                not chain_replaced_legacy(c) and (best is None or a > _score_int(best.get("old_score"))):
            best = c
    # 1.1.3 (PROB-3): no audit has scored the newest file yet: its release's own score stands in for a low import score
    if now_ is not None and not _is_int(r.get("now_score")) and r.get("managed") is True and \
            _is_int(last.get("grab_score")):
        now_ = max(now_, last["grab_score"])
    if best is None or best is pick or now_ is None or best["old_score"] - now_ < arrtool.DRIFT_STEP:
        return None
    if arrtool.same_copy(best.get("old_release") or best.get("old"), best.get("old_size"), last.get("release"),
                         last.get("size")):
        return None                      # the same release is there now: nothing lost
    was = arrtool.old_as_file(r, best)
    if _is_int(r.get("now_score")) and (best["old_score"] if was is None else was) - r["now_score"] < arrtool.DRIFT_STEP:
        return None                      # the audit scored the file there now nearly as high: nothing lost
    return {"score": best["old_score"], "release": str(best.get("old_release") or best.get("old") or "")[:300],
            "date": str(best.get("date") or "")[:40], "now": now_, "now_release": str(last.get("release") or "")[:300]}


def loop_chain_pick(r):
    """a flagged title's one import that says what went wrong (A1): its newest import that scored lower than the file
    it replaced, else its newest import, as a small dict (date, rank, score, change, its release, the replaced file's
    rank, score and name, whether that file's score came from a legacy import label: A22, and whether it is the
    title's newest import); None without a chain"""
    ch = [c for c in (r.get("chain") if isinstance(r, dict) and isinstance(r.get("chain"), list) else [])
          if isinstance(c, dict)]
    down = [c for c in ch if c.get("change") == "down"]
    c = (down or ch or [None])[-1]
    if not c:
        return None
    lost = loop_best_lost(ch, c, r)
    return {**({"lost": lost} if lost else {}),
            "date": str(c.get("date") or "")[:40], "tier": rank_words(c.get("tier")), "score": _score_int(c.get("score")),
            "change": str(c.get("change") or "")[:8], "old_tier": rank_words(c.get("old_tier")),
            "old_score": _score_int(c.get("old_score")), "old": str(c.get("old") or "")[:300],
            "release": str(c.get("release") or "")[:300], "latest": c is ch[-1], "legacy": chain_replaced_legacy(c),
            "grab_score": _score_int(c.get("grab_score")),
            # R04-3 / R06-4: who scored the pair ("arr": Radarr/Sonarr at import; "tool": today's rules, as files)
            "by": str(c.get("by") or "")[:8] if c.get("by") in ("arr", "tool") else "",
            # F3-05: the title's file now, scored from the audit's file snapshot (the report's now_score)
            "now_score": _score_int(r.get("now_score")), "now_file": str(r.get("now_file") or "")[:300],
            # R2-E (S07-02): the replaced copy scored by the same rules as now_score (flagged_old_now_score)
            "old_now_score": _score_int(c.get("old_now_score")),
            # 1.1.3: the release the replaced file came from, when its name alone scored it as another group; or that
            # the history doesn't know the file, so its score is from its name
            "old_release": str(c.get("old_release") or "")[:300], "old_by_name": c.get("old_by_name") is True,
            # 1.1.3 (A-01): when a newer audit found no file for this title any more
            "gone_at": str(r.get("gone_at") or "")[:40],
            # 1.1.3 (PAGE-7): when now_score is the upgrade search's newer plan's, not the audit's; or that the plan has
            # a lower score for a file of this season that may be this one (Service._plan_scores_over)
            "now_plan": str(r.get("now_plan") or "")[:40],
            **({"now_doubt": r["now_doubt"]} if isinstance(r.get("now_doubt"), dict) else {}),
            # 1.1.3: why it needs nothing (arrtool.loop_standing, the report's own count), the release that keeps coming
            # back (loop_again), its low score (now_marked) and the profile's upgrade step
            "standing": arrtool.loop_standing(dict(r, flags=upgrade_flags(r))) or "",
            "again": arrtool.loop_again(r), "now_marked": r.get("now_marked") is True,
            "last": str(ch[-1].get("date") or "")[:40]}


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


_MEDIA_STEM_RX = re.compile(r"\.(?:mkv|mp4|m4v|avi|ts|webm|wmv|mov|mpg|mpeg|m2ts)\Z", re.I)


def _file_stem(v):
    """a release or file name without its folder and media extension, lowercased, to tell one copy from another"""
    return _MEDIA_STEM_RX.sub("", os.path.basename(str(v or "").replace("\\", "/")).strip()).lower()


def loop_old_now(pick):
    """the replaced copy's score by this tool's rules today, to compare with now_score (one scorer on both sides):
    old_now_score when the report rescored it, else old_score when this tool scored the pair (by "tool"); None
    when the only score on record is Radarr/Sonarr's own from the time it was replaced"""
    pick = pick if isinstance(pick, dict) else {}
    if _is_int(pick.get("old_now_score")):
        return pick["old_now_score"]
    if pick.get("by") == "tool" and _is_int(pick.get("old_score")):
        return pick["old_score"]
    return None


_PLAN_NOW_RX = re.compile(r" scores (-?[\d,]{1,12}) now")


def plan_file_score(row, name):
    """1.1.3 (PAGE-7): what a held row of the upgrade search's plan says one file (its name) scores -> ("same", score)
    for that very file, ("maybe", score) when a file of the season that scores that low may be it, or None. A season's
    row has its lowest file's score; its score-drift words name the file that dropped most, and how many more dropped"""
    if not name:
        return None
    names = row.get("files_names")
    if not isinstance(names, list):
        return "same", row["score"]      # a movie the plan searches: its one file (_plan_scores_over takes no other)
    if row.get("files_n") == 1:
        return ("same", row["score"]) if names == [name[:200]] else None
    said = next((str(h[1]) for h in row.get("holds") or [] if isinstance(h, list) and len(h) == 2 and h[0] == "drift"), "") \
        if isinstance(row.get("holds"), list) else ""
    if not said:
        return None                      # its low file is no news: nothing says a file's score moved
    nm = name.replace(";", ",")
    m = _PLAN_NOW_RX.search(said)
    if f"({nm[:87] + '…' if len(nm) > 88 else nm})" in said:
        return ("same", int(m.group(1).replace(",", ""))) if m else None
    return ("maybe", row["score"]) if " more of its files dropped too" in said else None


def loop_doubt(pick):
    """the plan's score when it may be this file's and is under the replaced copy's (now_doubt), else None: the row is
    then never filed for scoring well"""
    d = (pick if isinstance(pick, dict) else {}).get("now_doubt")
    old = loop_old_now(pick)
    return d if isinstance(d, dict) and _is_int(d.get("score")) and old is not None and d["score"] < old else None


def loop_plan_words(pick):
    """where a newer score than the audit's comes from, in a sentence or two, or "" """
    d = loop_doubt(pick)
    if d:
        return (f"The last audit scored this file {pick['now_score']:,}. The upgrade search's plan is newer and has a file of "
                f"this season at {d['score']:,}, but doesn't say which one. Open the title to see what this file scores.")
    if (pick if isinstance(pick, dict) else {}).get("now_plan") and _is_int(pick.get("now_score")):
        return (f"Radarr/Sonarr scores this file {pick['now_score']:,} now, less than at the last audit (from the upgrade "
                f"search's plan of {when_plain(pick['now_plan'])}).")
    return ""


def loop_fine_now(pick):
    """F3-05 / R2-E (S07-02): the file on disk now scores at least what the replaced copy scores, both by this tool's
    rules today, and the file now is another copy than the lower import brought: the lower import was put right.
    Fails closed: when the replaced copy has only Radarr/Sonarr's score from the time (no rescore), or the file now
    is the lower import itself (only the scorer changed), it is never fine. -> (now, old) when so, else None"""
    pick = pick if isinstance(pick, dict) else {}
    now, old = pick.get("now_score"), loop_old_now(pick)
    if pick.get("change") != "down" or not _is_int(now) or old is None or loop_doubt(pick):
        return None
    rel, nf = _file_stem(pick.get("release")), _file_stem(pick.get("now_file"))
    if not rel or not nf or rel == nf:
        return None
    return (now, old) if now >= old else None


def loop_fine_words(pick):
    """"Probably fine: the file on disk scores 2,530, above the 1,875 the copy it replaced scores (both by this
    tool's rules today)", or "" """
    f = loop_fine_now(pick)
    if not f:
        return ""
    return (f"Probably fine: the file on disk scores {f[0]:,}, " + ("above" if f[0] > f[1] else "as much as")
            + f" the {f[1]:,} the copy it replaced scores (both by this tool's rules today)")


def loop_gone_words(pick):
    """1.1.3 (A-01): "Its file was removed since: the audit found none at Dec 21 23:29", or "" while it has one or
    that isn't known"""
    at = (pick if isinstance(pick, dict) else {}).get("gone_at")
    return f"Its file was removed since: the audit found none in the library ({when_plain(at)})" if at else ""


def loop_import_note(pick):
    """1.1.3 (A-03): the file scored low only in the app's record of its import, while the release scored at least the
    replaced copy at the grab, and no audit has read the file since: said, so "now 0" isn't read as the file's
    score. In a Managed library the row waits for that audit, filed (arrtool.loop_standing's "waiting"); no audit scores
    another library's files, so there the row counts and the note says how to look"""
    p = pick if isinstance(pick, dict) else {}
    g, sc, old = p.get("grab_score"), p.get("score"), p.get("old_score")
    if p.get("change") != "down" or p.get("by") != "arr" or _is_int(p.get("now_score")) or p.get("gone_at") or \
            not (_is_int(g) and _is_int(sc) and _is_int(old)) or not sc < old <= g:
        return ""
    return (f"The release scored {g:,} at the grab, at least the {old:,} it replaced. The {sc:,} was given while the "
            "file was imported, before its rename. " + (
                "The next audit scores the file itself." if p.get("standing") == "waiting" else
                "Open the title to see what the file scores now."))


def loop_filed_words(r):
    """why To fix files a Replaced with worse row as fine (a note, never counted in to do), else None: it only lost to
    a legacy import label (1.1.1), or its file now scores at least the replaced copy (F3-05)"""
    pick = loop_chain_pick(r)
    k = loop_kind(r.get("flags") if isinstance(r, dict) else None, pick)
    if k == "gone":
        return loop_gone_words(pick) + ". Nothing to fix here."
    if k == "legacy":
        return FILED_LOOP_LEGACY
    if k == "fine":
        return loop_fine_words(pick) + "."
    if k in LOOP_STANDING_WORDS:
        return loop_standing_words(k, pick) + "."
    return None


# 1.1.3 (PROB-3, 5, 7, 11): the rows arrtool.loop_standing files, each with its reason
LOOP_STANDING_WORDS = {
    "waiting": "Waiting for the next audit: its import scored low, its release didn't",
    "settled": "Settled: the newest copy scores at least every copy before it, and nothing was imported since {last}",
    "same": "The same release again: the copy it replaced was the same one, so nothing was lost",
    "small": "No real drop: it scores {drop} less than the copy it replaced (both by this tool's rules today), under "
             "this profile's upgrade step",
    "marked": "Its file has the low score from Let the upgrade search replace…, so the upgrade search looks for a new copy "
              "at its normal pace",
}
# the kinds that need nothing from the owner: To fix files them, Upgrades sorts them last
LOOP_FILED_KINDS = ("legacy", "fine", "gone") + tuple(LOOP_STANDING_WORDS)


def _iso_epoch(v):
    """an ISO time as a unix time, or None"""
    t = arrtool._when_aware(v)
    return t.timestamp() if t else None


def loop_standing_words(k, pick):
    """LOOP_STANDING_WORDS for one row, no full stop"""
    old, now = loop_old_now(pick), pick.get("now_score")
    drop = old - now if _is_int(old) and _is_int(now) else 0
    if k == "small" and drop <= 0:
        return "No real drop: it scores as much as the copy it replaced, both by this tool's rules today"
    return LOOP_STANDING_WORDS[k].format(last=_date(_iso_epoch(pick.get("last"))), drop=f"{drop:,} points" if drop != 1 else
                                         "1 point")


def loop_again_words(pick):
    """1.1.3 (PROB-6): why the same release keeps coming back and what stops it, or "" """
    a = (pick if isinstance(pick, dict) else {}).get("again")
    if not isinstance(a, dict):
        return ""
    own = [(nm, s) for nm, s in a.get("own") or [] if _is_int(s) and s < 0]
    names = [f"\u201c{nm}\u201d takes {-s:,}" for nm, s in own]        # LOOK-9: quoted, no brackets in brackets
    names = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 2 else names)
    ext = a.get("ext") or ""
    return (f"The same release came back because its {ext + ' ' if ext else ''}file scores {a['grab'] - a['now']:,} less "
            "than its name" + (f": your own format{'s' if len(own) > 1 else ''} {names} off" if own else "")
            + ". Radarr/Sonarr sees the name as an upgrade each time. Skip it in the upgrade search"
            + (", or pick an .mkv yourself." if ext and ext != ".mkv" else ", or pick another release yourself."))


def loop_rest_words(pick):
    """1.1.3 (PROB-4): a title the upgrade search rests after a loop, whose file is clearly worse than a copy it had: both
    scores, and what to press. "" for every other row"""
    w = (pick if isinstance(pick, dict) else {}).get("rest_worse")
    if not isinstance(w, dict):
        return ""
    return (f"Had a copy that scored {w['best']:,}, now {w['now']:,}. The upgrade search rests until {w['until']}, so "
            "nothing brings it back by itself: pick a release (Interactive Search), or press Stop skipping.")


def loop_rest_worse(r, until):
    """{"best", "now", "until"} when a resting title's file scores a rank step or more under the best copy of the
    report's days (arrtool.chain_best), else None: then the rest is all there is to say"""
    best = arrtool.chain_best(r)
    last = next((c for c in reversed(r.get("chain") or []) if isinstance(c, dict)), {})
    now_ = r.get("now_score") if _is_int(r.get("now_score")) else _score_int(last.get("score"))
    if not best or now_ is None or best[0] - now_ < arrtool.DRIFT_STEP or arrtool.loop_standing(r):
        return None
    return {"best": best[0], "now": now_, "until": _date(until)}


def grab_loop_of(rep, n, app, item, key=None):
    """1.1.3 (PROB-8): queue-clean's grab-loop entry for one title (a movie, or the episode key names; key None: any
    episode of the series), or None: grabbed again and again with no import, so a search only adds one more"""
    for x in (rep or {}).get("grab_loops") or [] if isinstance(rep, dict) else []:
        if not isinstance(x, dict) or x.get("instance") != n or _int(x.get("imported")) > 0:
            continue
        k = str(x.get("key") or "").split(":")
        eps = re.findall(r"\d+", k[1]) if len(k) > 1 else []
        if k[0] == str(_int(item)) and (app != "sonarr" or key is None or str(key) in eps):
            sets = rep.get("settings") if isinstance(rep.get("settings"), dict) else {}
            return {"grabs": _int(x.get("grabs")), "hint": str(x.get("hint") or "")[:300],
                    "days": _int(sets.get("grab_loop_days")) or arrtool.QUEUE_CLEAN_DEFAULTS["grab_loop_days"]}
    return None


def grab_loop_html(g):
    """a title's grab loop in one line, with its way to Queue's list"""
    if not isinstance(g, dict):
        return ""
    return (f"<b class=warn>{count_words(g['grabs'], 'grab')} in the last {plural(_int(g.get('days')) or arrtool.QUEUE_CLEAN_DEFAULTS['grab_loop_days'], 'day')}, none imported.</b> "
            + (f"{_e(g['hint'])} " if g.get("hint") else "") + "Another search would likely end the same way: see "
            "<a href='/queue#q-grab-loops'>Titles in a grab loop</a>.")


def chain_replaced_legacy(c):
    """did this import replace a file whose score came from a legacy import label (LEGACY264/265/HQ/LO, A22)? Such a
    "worse" copy beat a bookkeeping score, not a real release"""
    return isinstance(c, dict) and bool(LEGACY_RX.search(f"{c.get('old') or ''} {c.get('old_tier') or ''}"))


LEGACY_CHIP = ("<span class='pill p-off' title='The file it replaced scored only from its legacy import label: a "
               "bookkeeping score, not a real downgrade'>replaced a legacy label</span>")


# ---- 1.0.9 item 10: the finding card. One card per title: a plain one-line verdict first, then the facts (a Was / Now
# pair), quiet lines, an optional small timeline beside them, why it matters and the next step, and the buttons with
# the one recommended action filled. Upgrades' Replaced with worse list uses all of it; To fix's Replaced with worse list row
# uses the verdict and the pair (its advice is said once above the rows, A1). Another To fix section adopts it by
# building its own verdict and facts and calling finding_card.

def loop_kind(flags, pick):
    """a flagged title's kind for its card: "legacy" (a lower score that only lost to a legacy import label: no real
    downgrade, A22), "loop" (imported again and again), "down", "x264" or "other" (upgrade_flag_kind's, flags as
    upgrade_flags gives them)"""
    flags = [str(x) for x in flags or []]
    pick = pick if isinstance(pick, dict) else {}
    if pick.get("gone_at"):
        return "gone"
    st = pick.get("standing") if pick.get("standing") in LOOP_STANDING_WORDS else ""
    if st in ("settled", "small") and loop_doubt(pick):
        st = ""                          # PAGE-7: a newer plan may have this file lower
    if any(x.startswith("imported ") for x in flags):
        return "settled" if st == "settled" else "loop"
    if pick.get("legacy") and pick.get("change") == "down":
        return "legacy"
    if loop_fine_now(pick):
        return "fine"
    if st:
        return st
    if "score went down" in flags or pick.get("change") == "down":
        return "down"
    return "x264" if "x265 replaced by x264" in flags else "other"


def loop_verdict(flags, pick):
    """a flagged title's verdict: what happened, and when, in one plain line; then the better copy it had in the last 30
    days, when the pair beside it doesn't show it (loop_best_lost)"""
    out = _loop_verdict_line(flags, pick)
    lost = pick.get("lost") if isinstance(pick, dict) and isinstance(pick.get("lost"), dict) else None
    if lost and loop_kind([str(x) for x in flags or []], pick) in ("loop", "down", "x264", "other"):
        out += ".<br>" + best_lost_words(lost)
    return out


def _loop_verdict_line(flags, pick):
    flags = [str(x) for x in flags or []]
    pick = pick if isinstance(pick, dict) else {}
    k = loop_kind(flags, pick)
    when = f" {_when(pick['date'])}" if pick.get("date") else ""
    if k == "gone":
        return _e(loop_gone_words(pick))
    if k == "legacy":
        return "Probably fine: the file it replaced scored only from a legacy label"
    if k == "fine":
        return _e(loop_fine_words(pick))
    if k == "marked" and pick.get("marked_held"):
        return "Its file has the low score from Let the upgrade search replace…"     # why it stays: the line under it
    if k in LOOP_STANDING_WORDS:
        return _e(loop_standing_words(k, pick))
    if k == "loop":
        n_ = next(x for x in flags if x.startswith("imported "))
        return f"Going back and forth: {_e(n_)}"
    if k == "down":
        codec = ", x265 by x264" if "x265 replaced by x264" in flags else ""
        return f"Replaced{when} with a lower-scoring copy{codec}"
    if k == "x264":
        return f"x265 copy replaced{when} by x264"
    return _e("; ".join(flags)) or f"Replaced{when}"


# why it matters and the next step, per kind (1.0.9 item 10): the why is said once above Upgrades' cards, for each
# kind the list holds (not on every card: A1); each card says its own next step, beside its buttons
LOOP_NEXT = {
    "down": ("A lower-scoring copy", "the copy you have now scores lower than the one it replaced.",
             "pick a better release with Interactive Search, or keep this copy on To fix."),
    "loop": ("Going back and forth", "each new import replaces the file again and uses your indexers.",
             "pick one release with Interactive Search, or press Skip in upgrade search (More)."),
    "x264": ("x265 replaced by x264", "an x264 copy is usually bigger than x265 for the same picture.",
             "look for an x265 release with Interactive Search, or keep this one."),
    "legacy": ("Probably fine", "the file it replaced had no release group. Its score came only from the label "
               "Optimizearr gave it, so this is no real downgrade.", "nothing is needed. Hide it on To fix."),
    "fine": ("Probably fine", "the file on disk now (another copy than the lower import) scores at least what the "
             "copy it replaced scores, both by this tool's rules today.",
             "nothing is needed. To fix files it as fine."),
    "gone": ("File removed since", "the last audit found no file for it in the library, so there is no worse copy to "
             "replace.", "nothing is needed. To fix files it as fine."),
    "waiting": ("Waiting for the audit", "Radarr/Sonarr scored the file low while it was imported, though its release "
                "scored well.", "nothing yet. The next audit scores the file itself."),
    "settled": ("Settled", "it was imported again and again, and the newest copy is the best of them.",
                "nothing is needed. To fix files it as fine."),
    "same": ("The same release again", "the copy it replaced was the same release.", "nothing is needed. To fix files "
             "it as fine."),
    "small": ("No real drop", "the difference is under the profile's upgrade step.", "nothing is needed. To fix files "
              "it as fine."),
    "marked": ("Marked for replacement", "its file has the low score from Let the upgrade search replace….",
               "nothing is needed. To fix files it as fine."),
    "other": ("Other", "its imports didn't climb steadily.", "look at its imports. Interactive Search picks a release."),
}
LOOP_KIND_ORDER = ("down", "loop", "x264", "legacy", "fine", "gone", "waiting", "settled", "same", "small", "marked", "other")


def loop_why_html(kinds):
    """the why for each kind of card the list shows, once, above the cards: one line each"""
    ks = [k for k in LOOP_KIND_ORDER if k in kinds]
    if not ks:
        return ""
    return ("<ul class=fwhy>" + "".join(f"<li><b>{_e(LOOP_NEXT[k][0])}:</b> {_e(LOOP_NEXT[k][1])}</li>" for k in ks)
            + "</ul>")


def loop_explain_link(it, pick, n=None):
    """the one Explain for a title: its releases side by side (the replaced file first, then each import's release,
    newest last; at most 6), or the one release alone"""
    names = []
    if isinstance(pick, dict) and pick.get("old"):
        names.append(str(pick["old"])[:300])
    for c in (it.get("chain") if isinstance(it, dict) and isinstance(it.get("chain"), list) else []):
        if isinstance(c, dict) and c.get("release") and str(c["release"])[:300] not in names:
            names.append(str(c["release"])[:300])
    if isinstance(pick, dict) and pick.get("release") and pick["release"] not in names:
        names.append(pick["release"])
    names = names[-6:]
    if not names:
        return ""
    if len(names) == 1:
        return f"<a class=fexp href='{_e(explain_href(names[0], n))}'>Explain</a>"
    # live review (library-23): say what the count counts
    words = "Explain both" if len(names) == 2 else f"Explain the {len(names)} releases"
    href = page_url("/explain", titles="\n".join(names), instance=n or None)
    of = f" aria-label='{words}: {_e(it['title'])}'" if isinstance(it, dict) and it.get("title") else ""
    return f"<a class=fexp href='{_e(href)}'{of} title='How each release scores, side by side'>{words}</a>"


def loop_pair_html(pick):
    """the Before / Now pair of a flagged title's import (1.0.9 item 10; R04-3 / F3-05: one labeled pair, the same
    words everywhere): Before is the replaced file's score, Now the file's score now when the audit's snapshot
    holds it (else the import's, said so), each with its rank and its file or release name on a quiet line. The
    scores at the grab and at import, and who scored them, are in a fold under the pair (loop_scores_fold)"""
    if not isinstance(pick, dict):
        return ""
    out = []

    def side(lbl, tier, sc, delta, name, sub=""):
        tier = rank_words(tier)
        v = " ".join(x for x in ((tier_chip(tier) if tier else ""),
                                 f"<b class=wnsc>{signed_score(sc)}</b>" if isinstance(sc, int) else
                                 "<b class=wnsc>?</b>",
                                 delta) if x)
        return (f"<span class=wnl>{lbl}</span><span class=wnv>{v}{sub}</span>"
                + (f"<span class='wnf mut'>{wrap_name(os.path.basename(name))}</span>" if name else ""))
    src = loop_score_sources(pick)
    if pick.get("old_tier") or isinstance(pick.get("old_score"), int) or pick.get("old"):
        # 1.1.2 live review (core-5): with the replaced copy rescored, Before's big number is that score (the one
        # Now's change counts from), Radarr/Sonarr's score at the time a quiet word after it
        b_sc, b_words = pick.get("old_score"), src["before"]
        if _is_int(src["base"]) and len(b_words) == 2:
            # core-5 (second pass): one number per side, both by this tool today; Radarr/Sonarr's score at the time
            # is a line in the Scores at the grab and import fold (loop_scores_fold), not a second number here
            b_words, b_sc = ["by this tool today"], src["base"]
        out.append(side("Before", pick.get("old_tier"), b_sc, "", pick.get("old"),
                        "".join(f" <span class='mut wnat'>{_e(x)}</span>" for x in b_words)))
    now = pick.get("now_score")
    if isinstance(now, int) and not isinstance(now, bool):
        # core-5: no change chip from 0 (it would only say the Now number again)
        delta = score_change_html({"score": now, "old_score": src["base"], "change": "same"}) \
            if _is_int(src["base"]) and src["base"] != 0 else ""
        out.append(side("Now", "", now, delta, pick.get("now_file") or pick.get("release"),
                        f" <span class='mut wnat'>{_e(src['now'])}</span>"))
    else:
        old_ = pick.get("old_score")
        out.append(side("Now", pick.get("tier"), pick.get("score"),
                        "" if _is_int(old_) and old_ == 0 else score_change_html(pick), pick.get("release"),
                        " <span class='mut wnat'>at import</span>" if pick.get("latest", True) is not False
                        else " <span class='mut wnat'>at that import</span>"))
    return "<div class=wasnow>" + "".join(out) + "</div>" + loop_scores_fold(pick)


def loop_score_sources(pick):
    """R2-E (S07-02): who scored each side of the Before / Now pair, said beside the numbers when the two come from
    different scorers (Before: Radarr/Sonarr's record at the time; Now: this tool's rules today, the file on disk).
    -> {"before": [quiet words after Before], "now": the words after Now, "base": the Before score Now's change is
    counted from (None: no change shown, the two scorers aren't comparable)}"""
    pick = pick if isinstance(pick, dict) else {}
    old = pick.get("old_score")
    if not _is_int(pick.get("now_score")):
        return {"before": [], "now": "", "base": old, "shown": old}
    now_ = "Radarr/Sonarr now: the file on disk" if pick.get("now_plan") else "this tool, today: the file on disk"
    if pick.get("by") == "tool":
        return {"before": [], "now": now_ if pick.get("now_plan") else "the file on disk", "base": old, "shown": old}
    same = pick.get("old_now_score") if _is_int(pick.get("old_now_score")) else None
    who = "Radarr/Sonarr at the time" if pick.get("by") == "arr" else "as recorded"
    if same is not None:
        # live review (library-5): the bold Before is the score the change is counted from (this tool's, today),
        # and Radarr/Sonarr's score from the time is the quiet note beside it, so Before, Now and the change add up
        at = "" if not _is_int(old) else (f"Radarr/Sonarr scored it {old:,} at the time" if pick.get("by") == "arr" else
                                          f"{old:,} as recorded")
        before = ["by this tool today"] + ([at] if _is_int(old) else [])
        return {"before": before, "now": now_, "base": same, "shown": same}
    return {"before": [who], "now": now_, "base": None, "shown": old}


def signed_score(n):
    """a score as the page writes it: thousands commas, and a minus sign (U+2212) like its change beside it, never a
    hyphen ("−10,000 −10,000" read as two different signs, live review mobile-7)"""
    return f"−{-n:,}" if n < 0 else f"{n:,}"


def loop_scores_fold(pick):
    """the scores behind the pair, in a fold: what the release scored at the grab and the file at import, and who
    scored them (by "arr": Radarr/Sonarr's own record; by "tool": today's rules, as files). "" when nothing more is
    known than the pair says"""
    if not isinstance(pick, dict):
        return ""
    g, sc, by = pick.get("grab_score"), pick.get("score"), pick.get("by")
    g = g if isinstance(g, int) and not isinstance(g, bool) else None
    sc = sc if isinstance(sc, int) and not isinstance(sc, bool) else None
    arr = "Radarr/Sonarr"
    lines = []
    if pick.get("old_release"):
        lines.append(f"Before is scored by the release that file came from: {pick['old_release']}.")
    elif pick.get("old_by_name") is True:
        lines.append("Before is scored by its file name only: the history doesn't show which release it came from, so "
                     "it may be too high.")
    o, o_now = pick.get("old_score"), pick.get("old_now_score")
    if _is_int(o) and _is_int(o_now) and o != o_now and _is_int(pick.get("now_score")) and by != "tool":
        # core-5: Before shows this tool's score of the replaced copy today; the one recorded at the time is here
        lines.append(GRAB_SCORE_WORDS["before_arr" if by == "arr" else "before_rec"].format(arr=arr, o=f"{o:,}"))
    now_differs = isinstance(pick.get("now_score"), int) and sc is not None and pick["now_score"] != sc
    if by == "arr" and sc is not None and (g is not None or now_differs):
        lines.append(GRAB_SCORE_WORDS["arr"].format(arr=arr, g=f"{g:,}", score=f"{sc:,}") if g is not None else
                     GRAB_SCORE_WORDS["arr_nograb"].format(arr=arr, score=f"{sc:,}"))
    elif by == "tool" and sc is not None:
        lines.append(GRAB_SCORE_WORDS["tool"].format(score=f"{sc:,}"))
        if g is not None:
            lines.append(GRAB_SCORE_WORDS["grab"].format(arr=arr, g=f"{g:,}"))
    elif g is not None and g != sc:
        lines.append(GRAB_SCORE_WORDS["grab"].format(arr=arr, g=f"{g:,}"))
    if now_differs:
        lines.append(GRAB_SCORE_WORDS["now_plan" if pick.get("now_plan") else "now"])
    if not lines:
        return ""
    return ("<details class='hmore wnfold'><summary>Scores at the grab and import</summary>"
            + "".join(f"<p class=mut>{_e(x)}</p>" for x in lines) + "</details>")


# R04-3 / R06-4: the scores' source said as it is: the arr's own record, or this tool's rules today
GRAB_SCORE_WORDS = {
    "arr": "{arr} scored the release {g} at the grab and the file {score} at import (its own record).",
    "arr_nograb": "{arr} scored the file {score} at import (its own record).",
    "tool": "Scored {score} by today's rules, as the file it became (Radarr/Sonarr kept no score for it).",
    "grab": "{arr} scored the release {g} at the grab.",
    "before_arr": "{arr} scored the replaced copy {o} at the time (its own record); Before is this tool's score "
                  "of it today, so both sides count by the same rules.",
    "before_rec": "The replaced copy was recorded at {o} at the time; Before is this tool's score of it today, so "
                  "both sides count by the same rules.",
    "now": "Now is the file on disk as the last audit saw it, scored by this tool's rules today.",
    "now_plan": "Now is Radarr/Sonarr's own score of the file, as the upgrade search's last plan read it.",
}


def finding_card(head, verdict, facts="", side="", why="", nxt="", acts="", tone=""):
    """one finding as a card (the finding-row component, 1.0.9 item 10): head (the title and its chips), a plain
    one-line verdict, facts (the main block, as a Was / Now pair) with an optional side block beside it (a small
    timeline; under it on a phone), why it matters and the next step on their own lines, and the buttons (the
    recommended one filled). tone: "bad", "warn" or "" (quiet), the color of the card's left edge"""
    tone = tone if tone in ("bad", "warn") else "quiet"
    body = (f"<div class=fcbody><div class=fcmain>{facts}</div>"
            + (f"<div class=fcside>{side}</div>" if side else "") + "</div>") if facts or side else ""
    nx = ((f"<p><b>Why it matters:</b> {why}</p>" if why else "") + (f"<p><b>Next step:</b> {nxt}</p>" if nxt else ""))
    return (f"<div class='fcard f-{tone}'><div class=fchead>{head}</div><p class=fverdict>{verdict}</p>{body}"
            + (f"<div class=fnext>{nx}</div>" if nx else "")
            + (f"<div class='acts uacts'>{acts}</div>" if acts else "") + "</div>")


LOOP_TONE = {"down": "bad", "loop": "warn", "x264": "warn"}


def loop_row_item(i):
    """To fix's Replaced with worse list row as the finding card says it (1.0.9 item 10): (the row with its flags line emptied
    and its first button, Interactive Search, the filled recommended one unless the title only lost to a legacy
    label; the html of its verdict and Was / Now pair). The actions themselves are the row's own, unchanged"""
    pick = i.get("chain") if isinstance(i.get("chain"), dict) else None
    if not pick:
        return i, ""
    flags = [x for x in str(i.get("detail") or "").split("; ") if x]
    k = loop_kind(flags, pick)
    i = dict(i, detail="")
    acts = [a for a in i.get("acts") or [] if isinstance(a, dict)]
    gl = pick.get("grab_loop")
    # PROB-6, PROB-8: neither a release that keeps coming back nor a grab loop is helped by a search first
    if acts and not i.get("filed") and k not in LOOP_FILED_KINDS and not gl and not pick.get("again"):
        i["acts"] = [dict(acts[0], pri=True)] + acts[1:]
    lib = str(i.get("library") or "").split(", ")[0] or None
    exp = loop_explain_link({}, pick, lib)
    notes = [x for x in (loop_plan_words(pick), loop_rest_words(pick), loop_again_words(pick), str(pick.get("marked_held") or "")) if x]
    html = (f"<div class='lrow f-{LOOP_TONE.get(k, 'quiet')}'>" + (f"<p>{grab_loop_html(gl)}</p>" if gl else "")
            + f"<p class=fverdict>{loop_verdict(flags, pick)}</p>"
            + "".join(f"<p>{_e(x)}</p>" for x in notes)
            + loop_pair_html(pick) + (f"<p class=mut>{_e(loop_import_note(pick))}</p>" if loop_import_note(pick)
                                         else "") + (f"<p class=fexpl>{exp}</p>" if exp else "") + "</div>")
    return i, html


# a kind of upgrade search as Upgrades' table names it, and what its imports per search suggest
def per_search_words(imports, searches):
    """imports against searches in words: "87%" while there are fewer imports than searches, "5.5 per search" when a
    season search imported more episodes than there were searches (live review, library-7)"""
    imports, searches = _int(imports), _int(searches)
    if searches <= 0:
        return ""
    if imports <= searches:
        return f"{imports * 100 / searches:.0f}%"
    return f"{imports / searches:,.1f}".rstrip("0").rstrip(".") + " per search"


FOUND_WORDS = (("better", "brought a better copy or a first one"), ("other", "brought a copy that is no better, or still x264"),
               ("lost", "grabbed, but it never came in"), ("nothing", "nothing grabbed"), ("coming", "grabbed, not known yet if it came in"),
               ("unknown", "with no known result"))


FOUND_PAGE_ROWS = 50
FOUND_HEADS = {"better": "Searches that brought a better copy or a first one", "other": "Searches that brought a copy that is no better, or still x264",
               "lost": "Grabbed, but it never came in", "nothing": "Searches that grabbed nothing",
               "coming": "Grabbed, not known yet if it came in", "unknown": "Searches with no known result"}


def found_link(lib, word, n, lane=None):
    """a number of What the searches brought, as a link to the searches it counts; plain when it is 0"""
    if not (lib and n):
        return f"{n:,}"
    return f"<a href='{_e(page_url('/upgrades', lib=lib, found=word, lane=lane))}'>{n:,}</a>"


def found_list_wanted(q, libs):
    """the address asks for one library's list of searches (its number on Upgrades links here)"""
    return q.get("found") in FOUND_HEADS and bool(q.get("lib")) and q["lib"] in (libs or {})


def render_found_list(state_dir, q, libs, rep=None, now=None, bar=""):
    """1.2.4 (I4-4): the searches behind one number of What the searches brought, newest first. A list to read: no button,
    and no row of To fix"""
    lib, word = q["lib"], q["found"]
    lane = str(q["lane"])[:20] if q.get("lane") else None          # also a kind this version doesn't know: never every kind
    rows = [r for r in arrtool.library_ends(state_dir, lib, word) if lane in (None, r["lane"])]
    pages = max(1, -(-len(rows) // FOUND_PAGE_ROWS))
    p = min(max(1, _int(q.get("page", 1)) or 1), pages)

    def kind(ln):
        return SWEEP_LANE_WORDS.get(ln) or LANE_WORDS.get(ln) or ("not recorded" if ln == "?" else ln)
    counted = when_text(rep.get("at"), now) if isinstance(rep, dict) and rep.get("at") else ""
    out = [bar, f"<p><a href='{_e(page_url('/upgrades', lib=lib))}'>← Upgrades, {_e(lib)}</a></p>",
           f"<section id=found><h2>{FOUND_HEADS[word]} <span class=mut>({len(rows):,})</span></h2>"
           f"<p class=mut>{_e(lib)}, the upgrade searches of the last {arrtool.RESULTS_SHOW_DAYS} days"
           + (f", {_e(kind(lane))} only (<a href='{_e(page_url('/upgrades', lib=lib, found=word))}'>every kind</a>)" if lane else "")
           + "." + (f" The number on Upgrades was counted {counted}; this list is read now." if counted else "") + "</p>"]
    if word == "lost":
        out.append(f"<p class=mut>Also holds downloads that take longer than {arrtool.RESULT_LOST_DAYS} days. They leave this list "
                   f"when they come in within {arrtool.RESULT_LATE_DAYS} days.</p>")
    if not rows:
        return page("Upgrades", "".join(out) + "<p class='mut emptyl'>None now.</p></section>")
    what = {"better": "size", "other": "size", "lost": "what happened", "coming": "what happened", "unknown": "why"}.get(word)
    solved = word in ("lost", "nothing")

    def row(r):
        said = search_sizes(r) or "-" if what == "size" else \
            ("the download failed" if r.get("failed") else f"not in after {arrtool.RESULT_LOST_DAYS} days") if word == "lost" else \
            COMING_WORDS[bool(r.get("old"))].removeprefix("grabbed, ") if word == "coming" else \
            SEARCH_WHY_WORDS.get(str(r.get("why")), r.get("why") or "-")
        return (f"<tr><td>{title_link(r['title'] + season_suffix(r['season']), lib, r['id'], libs, frm='upgrades')}"
                + (f"<div class=mut>{_e(r['release'])}</div>" if r.get("release") else "") + "</td>"
                + (f"<td>{_e(said)}</td>" if what else "")
                + f"<td>{_e(kind(r['lane']))}</td><td>{when_cell(r['at'], now)}</td>"
                + (("<td><span class=ok>solved since</span><div class=mut>by the search of " + _e(day_text(local_dt(r["solved"]))) + "</div></td>"
                    if r.get("solved") else "<td class=mut>no later search did</td>") if solved else "") + "</tr>")
    out.append("<table><tr><th>title</th>" + (f"<th>{what}</th>" if what else "") + "<th>kind of search</th><th>searched</th>"
               + ("<th>since then</th>" if solved else "") + "</tr>"
               + "".join(map(row, rows[(p - 1) * FOUND_PAGE_ROWS:p * FOUND_PAGE_ROWS])) + "</table>"
               + pager(lambda n: page_url("/upgrades", lib=lib, found=word, lane=lane, page=n if n > 1 else None), p, pages) + "</section>")
    return page("Upgrades", "".join(out))


def found_html(r, lib=""):
    """Upgrades, a library: what its searches brought, from the counts the upgrade report stored. Under
    arrtool.FIND_RATE_MIN known results only counts; from there the rate and a row for each kind of search, a kind's own
    share again only from that many. "" for a report from before the counts. lib: each number links to its searches"""
    res = r.get("results") if isinstance(r, dict) else None
    c = arrtool.found_counts(res)
    if c is None:
        return ""
    since = f" since {_e(arrtool._day_words(res['since']))}" if res.get("since") else ""
    out = f"<h3>What the searches brought</h3><p>{_e(found_rate_words(c))}.</p>"
    every = sum(c[k] for k, _w in FOUND_WORDS)
    if not every:
        return out
    if c["judged"] < arrtool.FIND_RATE_MIN:
        return (out + f"<p class=mut>So far, of {count_words(every, 'search', 'searches')}{since}:</p><ul class='alist mut'>"
                + "".join(f"<li>{found_link(lib, k, c[k])} {w}</li>" for k, w in FOUND_WORDS if c[k]) + "</ul>")
    rows = []
    for ln, v in sorted(res["kinds"].items(), key=lambda x: str(x[0])):
        k = arrtool.found_counts({"kinds": {ln: v}})
        if not k["judged"]:
            continue
        enough = k["judged"] >= arrtool.FIND_RATE_MIN
        tip = lane_suggest_words({"suggest": True, "worked": k["better"], "rate": k["better"] / k["judged"]},
                                 "brought a better copy") if enough else ""
        rows.append((f"<tr><td>{_e(SWEEP_LANE_WORDS.get(ln) or LANE_WORDS.get(ln) or ('not recorded' if ln == '?' else ln))}</td>"
                 f"<td class=num>{k['judged']:,}</td><td class=num>{found_link(lib, 'better', k['better'], ln)}"
                 + (f" ({k['better'] * 100 / k['judged']:.0f}%)" if enough else "")
                 + "".join(f"</td><td class=num>{found_link(lib, x, k[x], ln)}" for x in ("other", "lost", "nothing"))
                 + "</td>", tip))
    tips = any(t for _h, t in rows)
    left = [f"{found_link(lib, k, c[k])} {w}" for k, w in FOUND_WORDS[-2:] if c[k]]
    return (out + "<table><tr><th>kind of search</th><th class=num>known results</th><th class=num>better or first copy</th>"
            "<th class=num>no better</th><th class=num>never came in</th><th class=num>nothing grabbed</th>"
            + ("<th>suggestion</th>" if tips else "") + "</tr>"
            + "".join(h + (f"<td>{_e(t)}</td>" if tips else "") + "</tr>" for h, t in rows)
            + f"</table><p class=mut>The searches{since or ' so far'}, {_int(res.get('days'))} days at most."
            + (f" Not counted: {', '.join(left)}." if left else "")
            + " A season search counts once, however many files it brings.</p>")


def lane_suggest_words(v, did="led to an import"):
    """a lane's suggestion in words (the report's own words name a config key): "" when there are too few searches
    to say, or the lane is neither poor nor good. It goes by the searches that led to an import ("worked"), never by
    the episodes they brought: a report from before those were counted says nothing"""
    if not (isinstance(v, dict) and v.get("suggest") and "worked" in v):
        return ""
    rate = v.get("rate")
    if not isinstance(rate, (int, float)) or isinstance(rate, bool):
        return ""
    if rate < 0.02:
        return (f"Under 1 search in 50 {did}: give this kind fewer searches a day, and the rest to one that "
                + ("imports." if did == "led to an import" else "does better."))
    if rate >= 0.2:
        return f"1 search in 5 or more {did}: this kind earns its searches. It can take more if your indexers allow."
    return ""


LANE_SHARES_FOLD = ("<p class=mut>How many searches a day each kind gets is set in the config file (the three fix "
                    "kinds on <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>Settings → Schedule</a>). "
                    "This page only suggests.</p><details class=hfold><summary>Config file</summary><p class=mut>"
                    "<code>sweep.lanes</code> holds each kind's searches a day, under its key:</p><ul class=alist>"
                    + "".join(f"<li><code>{_e(k)}</code>: {_e(v)}</li>" for k, v in SWEEP_LANE_WORDS.items())
                    + "</ul><p class=mut>See "
                    # ext_link's shape (it is defined further down, after this constant is built)
                    f"<a href='{REPO_URL}/blob/main/docs/upgrade-search.md' target=_blank rel='noopener noreferrer'>"
                    "the upgrade search guide ↗</a>."
                    "</p></details>")


def upgrade_space_html(r, n):
    """a library's space lines on Upgrades: what the replacements (upgrades, downgrades and same-score swaps) saved or
    grew in each window, then the real upgrades apart from the rest (a report from before 1.0.4 has only the total)"""
    out, saved_w, grew_w, splits = [], [], [], []
    sp = r.get("space") if isinstance(r.get("space"), dict) else {}
    for d in sorted(sp, key=lambda x: _int(x)):
        x = sp[d] if isinstance(sp[d], dict) else {}
        if not _int(x.get("sized")):
            continue
        saved = _int(x.get("saved"))
        up = x.get("up") if isinstance(x.get("up"), dict) else None
        ot = x.get("other") if isinstance(x.get("other"), dict) else None
        if up is not None and ot is not None:
            bits = []
            if _int(up.get("sized")):
                u_s = _int(up.get("saved"))
                bits.append(f"{count_words(up.get('sized'), 'upgrade')} "
                            + (f"saved {_e(bytes_signed(u_s))}" if u_s >= 0 else f"grew {_e(bytes_signed(-u_s))}")
                            + (f", {count_words(up.get('grew'), 'of them', 'of them')} grew a file"
                               if _int(up.get("grew")) else ""))
            if _int(ot.get("sized")):
                o_s = _int(ot.get("saved"))
                bits.append(f"{count_words(ot.get('sized'), 'other replacement')} (a lower, the same or an unknown "
                            "score) "
                            + (f"saved {_e(bytes_signed(o_s))}" if o_s >= 0 else f"grew {_e(bytes_signed(-o_s))}"))
            split = bits
        else:
            split = [f"{count_words(x.get('grew'), 'replacement')} grew a file, "
                     f"+{_e(bytes_signed(_int(x.get('grew_bytes'))))}"] if _int(x.get("grew")) else []
        if len(split) == 1:
            splits.append(f"{_e(d)} days: {split[0]}.")
        elif split:
            # 1.0.9: the upgrades and the other replacements each a line under the window's days, never joined by "; "
            splits.append(f"{_e(d)} days:" + "".join(f"<span class=fixline>{x}.</span>" for x in split))
        if saved < 0:
            grew_w.append(f"<b class=warn>{_e(arrtool.fmt_bytes_signed(-saved))}</b> ({_e(d)} days)")
        else:
            saved_w.append(f"<b class=ok>{_e(arrtool.fmt_bytes_signed(saved))}</b> ({_e(d)} days)")
    # one line for every window: "Space saved by replacements: 27.4 GB (7 days) · 118.6 GB (30 days)"
    if saved_w:
        out.append("Space saved by replacements: " + " · ".join(saved_w))
    if grew_w:
        href = page_url("/upgrades", show="grew", lib=n) + "#titles"
        # 1.0.10 (32): the windows, then the link to the files on its own line (never run on with "·")
        out.append("Replacements <b class=warn>grew</b> the library by " + " · ".join(grew_w) + ".")
        out.append(f"<a href='{_e(href)}'>See the files that grew →</a>")
    if not out:
        return ""
    # 1.0.9 item 17: saved, grew and each window's split on a line of their own, never run on with ". "
    return "".join(f"<p>{x}</p>" for x in out) + "".join(f"<p class=mut>{sp_}</p>" for sp_ in splits)


UPGRADE_NEEDS_ROWS = 8      # Upgrades' Replaced with worse rows: the rest are on To fix (F4-01)


def upgrade_needs_lead(lt, nflag, searching=False):
    """the section's first line, To fix's number first: "116 to do · 44 filed as fine · 160 in the report" (F4-05).
    lt: Service.fix_area_tally's loops counts (None: the report's count alone)"""
    if lt is None or searching:
        return f"<p class=ulead><b>{nflag:,}</b> in the report.</p>"
    parts = [f"<b>{_int(lt.get('todo')):,}</b> to do"]
    parts += [f"{_int(lt.get(k)):,} {w}" for k, w in (("filed", "filed as fine"), ("hidden", "hidden"),
                                                       ("resolved", "resolved since the scan"), ("staged", "staged"),
                                                       ("grouped", "counted in a group row"), ("notes", "notes"))
              if _int(lt.get(k))]
    parts.append(f"{nflag:,} in the report")
    return "<p class=ulead>" + " · ".join(parts) + "</p>"


def upgrade_funnel_html(lower, nflag, n_leg, lt, searching=False, split=None, leg_live=0):
    """live review (library-6): how the per-library "scored lower" becomes the titles in the report and the ones to
    do, on one line: "17 files in the report (12 scored lower, 5 replaced a legacy label): 3 to do, 14 filed as fine. The
    libraries count 41 in all.", then "Of the 12 scored lower: 3 still worse or looping, 5 with no file any more, 4 better now or
    no real drop". split
    (PROB-12): {"worse", "gone", "fine", "rest"}: how many of each. leg_live: how many that replaced a legacy label are
    to do too. "" while searching, or with nothing to explain"""
    if searching or not nflag:
        return ""
    if lt is not None and not n_leg and _int(lower) in (0, nflag) and _int(lt.get("todo")) == nflag and \
            not any(_int(lt.get(k)) for k in ("filed", "hidden", "resolved", "staged", "grouped", "notes")):
        return ""                        # every number is the same: "1 -> 1 -> 1" explains nothing
    n_low = nflag - n_leg
    parts = [f"{_int((split or {}).get(k)):,} {w}" for k, w in (
        ("worse", "still worse or looping"), ("gone", "with no file any more"), ("fine", "better now or no real drop"),
        ("rest", "resting, hidden or handled since"))
             if _int((split or {}).get(k))]
    # 1.3.0 (U6-6): one sum, said once: "18 imports scored lower: 17 to do, 1 resolved since the scan."
    head = f"{count_words(n_low, 'import')} scored lower" if not n_leg else (
        f"{count_words(nflag, 'file')} in the report ({n_low:,} scored lower, {n_leg:,} replaced a legacy label"
        + (f", {leg_live:,} of them to do" if leg_live else "") + ")")
    more = f" The libraries count {_int(lower):,} in all." if _int(lower) > n_low else ""
    said = []
    if lt is not None:
        rest = [f"{_int(lt.get(k)):,} {w}" for k, w in (("filed", "filed as fine"), ("hidden", "hidden"),
                                                         ("resolved", "resolved since the scan"), ("staged", "staged"),
                                                         ("grouped", "counted in a group row"), ("notes", "notes"))
                if _int(lt.get(k))]
        said = [f"{_int(lt.get('todo')):,} to do"] + rest
        left = nflag - _int(lt.get("todo")) - sum(_int(lt.get(k)) for k in ("filed", "hidden", "resolved", "staged"))
        if not n_leg and len(parts) == 2 and not left and not _int(lt.get("filed")) and _int((split or {}).get("worse")) == _int(lt.get("todo")):
            parts = []                   # the split would say the same two numbers again
    # the split on a line of its own: one line with it all was a wall of text
    return "<p class='mut ufunnel'>" + head + (": " + ", ".join(said) if said else "") + "." + more + (
        f"<span class=ln>Of the {n_low:,} scored lower: {', '.join(parts)}.</span>" if parts else "") + "</p>"


def upgrade_need_row(n, r, it, pick, flags, k, libs, back, fix=None, sub=False):
    """one compact Replaced with worse row on Upgrades (F4-01): the title and its library, the verdict, the rank and
    score before → now, and its one recommended button with Explain (the release names are there). fix: To fix's own row
    for the title (upgrades_loops_tally), so both pages give one advice: its first button, filled or not, and what it
    says first (SAME-1: a grab loop, a release that keeps coming back, a rest). None: the report alone. sub: as a line
    of its season's fold (upgrade_season_rows), the same id, words and buttons"""
    rid = row_id("u", n, it.get("item"), it.get("title"))
    b = row_back(back, rid)
    acts = [a for a in upgrade_acts(n, r.get("app"), it, libs)]
    lead, notes = k not in LOOP_FILED_KINDS, []
    if isinstance(fix, dict) and isinstance(fix.get("chain"), dict):
        fi, ch = loop_row_item(fix)[0], fix["chain"]
        acts = [a for a in fi.get("acts") or [] if isinstance(a, dict)] or acts
        lead = bool(acts and acts[0].get("pri"))
        notes = [grab_loop_html(ch.get("grab_loop"))] + [_e(x) for x in (
            loop_rest_words(ch), loop_again_words(ch), str(ch.get("marked_held") or "")) if x]
    btn = act_form(acts[0], b, "small pri rowpri" if lead else "small") if acts and k != "gone" else ""
    exp = loop_explain_link(it, pick, n)
    leg = bool(pick.get("legacy")) and pick.get("change") == "down"
    src = loop_score_sources(pick)
    before = (f"{tier_chip(rank_words(pick.get('old_tier')))} " if pick.get("old_tier") else "") + (
        f"<b>{src['shown']:,}</b>" if _is_int(src["shown"]) else "?") + "".join(
        f" <span class='mut usrc'>({_e(x)})</span>" for x in src["before"])
    now = pick.get("now_score") if isinstance(pick.get("now_score"), int) else pick.get("score")
    after = ("" if isinstance(pick.get("now_score"), int) else
             f"{tier_chip(rank_words(pick.get('tier')))} " if pick.get("tier") else "") + (
        f"<b>{now:,}</b>" if isinstance(now, int) else "?") + (
        f" <span class='mut usrc'>({_e(src['now'].split(':')[0])})</span>" if src["before"] else "")
    delta = "" if not isinstance(now, int) else score_change_html(
        {"score": now, "old_score": pick.get("old_score"), "change": pick.get("change")}) \
        if not isinstance(pick.get("now_score"), int) else score_change_html(
        {"score": now, "old_score": src["base"], "change": "same"}) if _is_int(src["base"]) else ""
    churn = next((str(x) for x in flags or [] if str(x).startswith("imported ")), "")
    if k == "gone":
        after, delta = "<b>no file</b>", ""
    if k == "loop" and churn:
        # live review (library-5): a title going back and forth shows its churn, not a +/- against one import
        delta = f"<span class='pill p-warn' title='each import replaced the file again'>{_e(churn)}</span>"
    elif k == "down" and delta.startswith("<span class='ok"):
        # Radarr/Sonarr scored the import lower at the time; this tool's rules today score the file on disk higher
        delta += " <span class='mut usrc'>(lower by Radarr/Sonarr's score at the time)</span>"
    row, c1, c2, c3, e_ = (("li", "<div>", "<div>", "<div class='wgc act'>", "</div>") if sub else
                           ("tr", "<td>", "<td>", "<td class=act>", "</td>"))
    return (f"<{row} id='{rid}' class='{'wsub ' if sub else ''}urow f-{LOOP_TONE.get(k, 'quiet')}'>{c1}"
            f"{title_link(it.get('title') or '?', n, it.get('item'), libs)} <span class='pill lab'>{_e(n)}</span>"
            + (f" {LEGACY_CHIP}" if leg else "")
            + "".join(f"<div class=uverd>{x}</div>" for x in notes if x)
            + f"<div class='mut uverd'>{loop_verdict(flags, pick)}"
            + (f".<br>{_e(loop_plan_words(pick))}" if loop_doubt(pick) else "") + f"</div>{e_}"
            f"{c2}<span class=ubn><span class=mut>Before</span> {before}</span> "
            f"<span class=ubn><span class=mut>Now</span> {after} {delta}</span>{e_}"
            f"{c3}<div class='acts uacts'>{btn}{(' ' + exp) if exp else ''}</div>{e_}</{row}>")


SEASON_GROUP_MIN = 3            # this many rows of one season are one row on Queue and Upgrades (1.1.5)
SEASON_SEARCH_HINT = "Sonarr searches for this season now. It may grab one season pack instead of single episodes"
SEASON_SEARCH_SHORT = "Starts now. May grab one season pack."
UPGRADE_SEASON_WORDS = {"down": "replaced with a lower-scoring copy", "loop": "going back and forth",
                      "x264": "x265 replaced by x264", "other": "to look at", "gone": "with no file now"}


def upgrade_season_key(x):
    """a flagged episode's (library, series, season), or None for a movie or an episode whose season isn't known"""
    n, r, it = x[:3]
    se = file_episodes(it.get("title"))
    sn = it["season"] if _is_int(it.get("season")) else se[0] if se else None
    ok = sn is not None and _int(it.get("item")) > 0 and (r.get("app") == "sonarr" or se)
    return (n, _int(it["item"]), sn) if ok else None


def season_groups(rows, key):
    """rows in order, those that share a key (None: never) from SEASON_GROUP_MIN up together at their first one's
    place: [[row, ...], ...]"""
    keys = [key(x) for x in rows]
    many = {k for k, c in collections.Counter(keys).items() if k is not None and c >= SEASON_GROUP_MIN}
    out, at = [], {}
    for k, x in zip(keys, rows):
        if k in many and k in at:
            at[k].append(x)
            continue
        out.append([x])
        if k in many:
            at[k] = out[-1]
    return out


def _span_words(vals, sep="–"):
    """"3,700" when they agree, else "3,700–3,900"; "?" when none is known"""
    v = sorted({x for x in vals if _is_int(x)})
    return "?" if not v else f"{v[0]:,}" if len(v) == 1 else f"{v[0]:,}{sep}{v[-1]:,}"


def _rank_chips(names):
    """the ranks a season's rows hold: one or two chips, or how many"""
    names = sorted({rank_words(x) for x in names if x})
    return " ".join(tier_chip(x) for x in names) if len(names) < 3 else f"{len(names)} ranks"


def upgrade_season_rows(rows, libs, back, fixrows):
    """1.1.5: one season's flagged episodes (rows as render_upgrades holds them) as one row: how many, before → now as
    one pair or a range, and one season search; each episode's own row and buttons are in the fold under it. The row
    has the worst mark among them. An episode To fix would not search plainly (it goes back and forth, it rests)
    makes the season's button Interactive Search, which grabs nothing by itself"""
    n, r, it = rows[0][:3]
    sn, item = upgrade_season_key(rows[0])[2], _int(it["item"])
    name = re.sub(r" S\d+E\d+\Z", "", str(it.get("title") or "?"))
    rid = row_id("u", n, item, f"s{sn}")
    kinds = collections.Counter(x[5] if x[5] in UPGRADE_SEASON_WORDS else "filed" for x in rows)
    tones = {LOOP_TONE.get(x[5], "quiet") for x in rows}
    tone = next(t for t in ("bad", "warn", "quiet") if t in tones)
    if len(kinds) == 1:
        k = next(iter(kinds))
        words = "All " + UPGRADE_SEASON_WORDS.get(k, "probably fine")
        if k == "down" and all("x265 replaced by x264" in x[4] for x in rows):
            words += ", x265 by x264"
    else:
        words = ", ".join(f"{c} {UPGRADE_SEASON_WORDS.get(k, 'probably fine')}" for k, c in kinds.most_common())
    eps = [dict(season=sn, episode=e) for x in rows for e in (file_episodes(x[2].get("title")) or (0, []))[1]]
    srcs = [loop_score_sources(x[3]) for x in rows]
    # S2-3: an episode with no file now has no score now: it is in the count and the words, never in the Now range
    have = [x for x in rows if x[5] != "gone"]
    now = [x[3]["now_score"] if _is_int(x[3].get("now_score")) else x[3].get("score") for x in rows]
    now = [None if x[5] == "gone" else v for x, v in zip(rows, now)]
    fresh = any(_is_int(x[3].get("now_score")) for x in have)        # as a row: today's score, not the import's rank
    drops = [b - a for s, b in zip(srcs, now) for a in [s["base"]] if _is_int(a) and _is_int(b)]
    delta = ""
    if drops and len(drops) == len(have) and max(drops) < 0:
        lo, hi = -max(drops), -min(drops)
        delta = f"<span class='bad sdel'>−{lo:,}{f' to −{hi:,}' if hi != lo else ''}</span>"
    # who scored each side, as each row says it, when they all say the same
    who_b, who_n = ({s["before"][0] if s["before"] else "" for s in srcs},
                    {s["now"].split(":")[0] if s["before"] else "" for x, s in zip(rows, srcs) if x[5] != "gone"})
    who_b, who_n = (f" <span class='mut usrc'>({_e(next(iter(w)))})</span>" if len(w) == 1 and any(w) else ""
                    for w in (who_b, who_n))
    before = f"{_rank_chips([x[3].get('old_tier') for x in rows])} <b>{_span_words([s['shown'] for s in srcs])}</b>" + who_b
    after = "<b>no file</b>" if not have else (
        "" if fresh else f"{_rank_chips([x[3].get('tier') for x in have])} ") + f"<b>{_span_words(now)}</b>" + who_n
    firsts, lis = [], []
    for x in rows:
        fix = fixrows.get(upgrade_loop_fix_id(x[0], x[2]))
        acts = upgrade_acts(x[0], x[1].get("app"), x[2], libs)
        if isinstance(fix, dict) and isinstance(fix.get("chain"), dict):
            acts = [a for a in loop_row_item(fix)[0].get("acts") or [] if isinstance(a, dict)] or acts
        if x[5] != "gone":
            firsts.append(acts[0].get("do") if acts else None)
        lis.append(upgrade_need_row(*x, libs, back, fix, sub=True))
    act = ""
    if firsts and n in (libs or {}):
        act = act_form(season_search_act(n, item, name, sn, SEASON_SEARCH_HINT, plain=set(firsts) == {"episode-search"}),
                       row_back(back, rid), "small pri rowpri" if tone != "quiet" else "small")
        if set(firsts) == {"episode-search"}:        # PIC-7: said, not only on hover: a phone has none
            act += f"<div class='mut usea'>{SEASON_SEARCH_SHORT}</div>"
    return (f"<tr id='{rid}' class='urow ugrp f-{tone}'><td>{title_link(f'{name} S{sn:02d}', n, item, libs)} "
            f"<span class='pill lab'>{_e(n)}</span><div class=uverd>{plural(len(rows), 'episode')}"
            f"{_e(_wanted_ep_span(eps))}</div><div class='mut uverd'>{_e(words)}</div></td>"
            f"<td><span class=ubn><span class=mut>Before</span> {before}</span> "
            f"<span class=ubn><span class=mut>Now</span> {after} {delta}</span></td>"
            f"<td class=act><div class='acts uacts'>{act}</div></td></tr>"
            + season_fold(lis, 3, "episode"))


def upgrades_loops_tally(svc, q):
    """Upgrades' Replaced with worse counts from To fix (Service.fix_area_tally's "loops", under the page's library
    filter as To fix filters) with the ids of its rows still to do (R2-E, S07-03), so the list shows the rows To fix
    counts, and the rows themselves ("rows": {id: row}), so each title gets To fix's advice. None when To fix can't be read"""
    lib = q.get("lib") if FIX_LIB_RX.match(str(q.get("lib") or "")) else None
    t = svc.fix_area_tally(("loops",), lib).get("loops")
    if not isinstance(t, dict):
        return t
    try:
        items = svc.fix_items()
    except Exception:                        # noqa: BLE001  the counts alone, as before
        return t
    return dict(t, rows={i["id"]: i for i in items if i.get("area") == "loops"}, ids=frozenset(i["id"] for i in items if i.get("area") == "loops" and fix_row_live(i)
                                 and (not lib or fix_lib_match(i, lib))))


def render_upgrades(rep, bar="", ov=None, libs=None, note="", err="", q=None, now=None, skipped=None, loops=None,
                    beside=None):
    """loops: To fix's Replaced with worse list counts (Service.fix_area_tally's "loops"), said beside this list's"""
    rep = clean_report("upgrades", rep) if rep else None
    if not rep:
        return page("Upgrades", empty_state("No upgrade report yet", "What Radarr and Sonarr upgraded in the last "
                                            "30 days, and how much better each new file scored.", "upgrade-report",
                                            "/upgrades"))
    out = [flash_html(note, err), stale_report_html("upgrade-report", rep.get("at")),
           "", not_read_note(rep, (q or {}).get("lib")), bar]
    insts = rep["instances"]
    qq = q or {}
    searching = bool(qq.get("q"))
    # Replaced with worse, or back and forth: every library's looping or downgraded titles in one section, first.
    # 1.1.2 (F4-01): a short list, each row with its one recommended button; the whole list, with Skip, Keep and
    # Hide, is To fix's
    frows, nflag = [], 0
    # A22: a "worse" copy that only beat a legacy import label's score is marked, and the list can show the real
    # downgrades or those apart (?kind=real|legacy); the real ones come first, the biggest drop first
    fkind = qq.get("kind") if qq.get("kind") in UPGRADE_FLAG_FILTERS else ""
    n_leg = 0
    # R14-F6 / R16-7: a row's buttons come back to this page as filtered (q, lib, kind, within, show, sort)
    ubase = upgrades_back_base(qq)
    lt = loops if isinstance(loops, dict) else None
    # R2-E (S07-03): To fix's own rows for these titles (their ids, from the page's handler): the list, the lead and
    # the button count the titles still to do, the one number To fix and Status say
    live_ids = lt.get("ids") if lt is not None and isinstance(lt.get("ids"), (set, frozenset)) else None
    live_kinds, split, live_names = collections.Counter(), collections.Counter(), set()
    leg_live = 0
    for n, r in insts.items():
        for it in upgrade_flagged(r):
            # every flagged title counts in the report's number (said apart from the to-do one)
            nflag += 1
            pick = loop_chain_pick(it) or {}
            leg = bool(pick.get("legacy")) and pick.get("change") == "down"
            n_leg += leg
            live = live_ids is None or upgrade_loop_fix_id(n, it) in live_ids
            if leg:
                leg_live += live_ids is not None and live
            else:
                # PAGE-4: "still worse or looping" is To fix's own to-do rows, so it adds up to the number after the
                # arrow; a row To fix leaves out for another reason (resting, hidden, staged) is said apart
                k = loop_kind(upgrade_flags(it), pick)
                split["worse" if live and live_ids is not None else "gone" if k == "gone" else
                      "fine" if k in LOOP_FILED_KINDS else "worse" if live else "rest"] += 1
            if live:
                live_kinds[upgrade_flag_kind(it)] += 1
                live_names.add((n, _int(it.get("item")) or str(it.get("title"))))
            if (fkind == "real" and leg) or (fkind == "legacy" and not leg):
                continue
            if not live and fkind != "legacy" and not searching:
                continue                 # resolved, hidden, staged or filed as fine on To fix: not to do here
            flags = upgrade_flags(it)
            k = loop_kind(flags, pick)
            drop = (pick["score"] - pick["old_score"]) if pick.get("change") == "down" and \
                isinstance(pick.get("score"), int) and isinstance(pick.get("old_score"), int) else 0
            # 1.1.3 (LIB-6): a title that lost a clearly better copy lately comes first, by what it lost
            lost = pick.get("lost") if k not in LOOP_FILED_KINDS else None
            if lost:
                drop = min(drop, lost["now"] - lost["score"])
            frows.append(((k in LOOP_FILED_KINDS, not lost, drop, len(frows)), (n, r, it, pick, flags, k)))
    frows = [x for _, x in sorted(frows, key=lambda x: x[0])]
    if frows or (nflag and fkind):
        pills = ""
        if n_leg:
            def pill(k, words):
                href = page_url("/upgrades", lib=qq.get("lib") or "", q=qq.get("q") or "", kind=k) + "#needs"
                return (f"<a href='{_e(href)}'{' aria-current=true' if k == fkind else ''}>{_e(words)}</a>")
            pills = ("<p class='mut ufk'>Show: " + " · ".join((
                pill("real", f"Scored lower ({nflag - n_leg:,})"), pill("legacy", f"Replaced a legacy label "
                                                                                    f"({n_leg:,})"), pill("", "All")))
                     + "</p>")
        # F4-01 / F1-04: the list is To fix's (where every row has all its buttons): here the newest few as compact
        # rows, each with its one button and Explain (the release names are there), then the way to the rest
        fixrows = lt.get("rows") if lt is not None and isinstance(lt.get("rows"), dict) else {}
        groups = season_groups(frows, upgrade_season_key)[:UPGRADE_NEEDS_ROWS]
        rows_h = [upgrade_season_rows(g, libs, ubase, fixrows) if len(g) > 1 else
                  upgrade_need_row(*g[0], libs, ubase, fixrows.get(upgrade_loop_fix_id(g[0][0], g[0][2])))
                  for g in groups]
        n_shown = sum(len(g) for g in groups)
        fix_href = page_url("/fix", lib=qq.get("lib") or None, q=qq.get("q") or None, area="loops") + "#loops"
        # R2-E (S07-03): the button counts To fix's to-do rows (the number To fix opens on), "more" what isn't shown
        n_all = _int(lt.get("todo")) if lt is not None and not searching and not fkind else len(frows)
        more = max(0, n_all - n_shown)
        body = ("<table class='uneeds'><tr><th>title</th><th>before → now</th><th>do</th></tr>" + "".join(rows_h)
                + "</table>"
                + f"<p><a class='btn small' href='{_e(fix_href)}'>"
                + (f"All {n_all:,} on To fix →" if more > 0 else "More ways to fix "
                   + ("it" if n_shown == 1 else "them") + " on To fix →") + "</a>"
                + (f" <span class=mut>{count_words(more, 'more file')} there, with Skip, Keep and Hide.</span>"
                   if more > 0 else "") + "</p>"
                + pills
                + "<details class=uwhy><summary>Why does this happen?</summary>" + loop_why_html(
                    {k for *_x, k in frows}) + "<p class=mut>A title imported again and again usually means two "
                "formats keep outscoring each other, or a release keeps arriving under a new name. A single "
                "lower-scoring copy is often a release Radarr/Sonarr grabbed on its own (an RSS grab) or one you "
                "picked. Each row's Explain puts its releases side by side.</p></details>")
        # F4-05 / A8: To fix's number for the same titles leads (one source: Service.fix_area_tally), then where
        # the others went, then the report's own count
        # 1.3.0 (F5-8): how the numbers fit together is folded: it stood between the count and the first row
        funnel = upgrade_funnel_html(
            sum(_int((r.get("counts") or {}).get("down")) for r in insts.values()
                if isinstance(r, dict) and isinstance(r.get("counts"), dict)), nflag, n_leg, lt, searching, split, leg_live)
        lead = upgrade_needs_lead(lt, nflag, searching) + (
            f"<details class=hmore><summary>How these numbers fit together</summary>{funnel}</details>" if funnel else "")
        # the rows carry their own red mark: the section around them stays plain (no amber frame)
        needs = (f"<section id=needs><h2>{_e(UPGRADE_LOOP_HEAD)}</h2>{lead}{body}</section>")
    else:
        needs = ""
    lib_secs, yields, lane_tip, has_moves = [], set(), False, False
    days = _int(rep.get("days")) or 30
    for n, r in insts.items():
        c = r.get("counts") or {}
        c = c if isinstance(c, dict) else {}
        sec = []

        # the library's numbers as small stat tiles: a count is colored only when it isn't zero
        def stat(v, word, tone="", tip=""):
            cls = f" class={tone}" if tone and _int(v) else ""
            t = f" title='{_e(tip)}'" if tip else ""
            return f"<span class=ust{t}><b{cls}>{_int(v):,}</b> {_e(word)}</span>"
        ups = _int(c.get("up"))
        gain = _int(r.get("score_gain"))
        sec.append("<div class='strip ustats'>"
                   + stat(r.get("imports"), "import" if _int(r.get("imports")) == 1 else "imports",
                          tip="every file Radarr/Sonarr imported in these days")
                   + stat(c.get("up"), "better", "ok", "replaced by a better-scoring copy")
                   + stat(c.get("down"), "worse", "bad", f"replaced by a lower-scoring copy: see {UPGRADE_LOOP_HEAD}")
                   + stat(c.get("same"), "same score", tip="re-imported at the same score: a repack or proper")
                   + (stat(c.get("?"), "score unknown", tip="the score of the file it replaced isn't on record")
                      if _int(c.get("?")) else "")
                   + stat(c.get("new"), "first copy" if _int(c.get("new")) == 1 else "first copies",
                          tip="a title that had no file before")
                   + (f"<span class=ust title='the score gained, averaged over the upgrades'><b>≈ "
                      f"{_e(signed(round(gain / ups)))}</b> points per upgrade</span>" if gain and ups else "") + "</div>")
        sec.append(upgrade_space_html(r, n))
        by_ = r.get("up_by") if isinstance(r.get("up_by"), dict) else {}
        said = [f"{_int(by_.get(k)):,} {w}" for k, w in (("rss", "by RSS"), ("search", "by searches"), ("hand", "by hand"),
                                                         ("other", "not known")) if k != "other" or _int(by_.get(k))]
        if any(_int(by_.get(k)) for k in ("rss", "search", "hand")):
            sec.append(f"<p class=mut>Upgrades in {count_words(days, 'day')}: {', '.join(said)}.</p>")
        y = r.get("sweep") if isinstance(r.get("sweep"), dict) else {}
        if _int(y.get("searches")):
            s_, u_ = _int(y.get("searches")), _int(y.get("upgrades"))
            known = arrtool.found_counts(r.get("results"))
            rated = bool(known) and known["judged"] >= arrtool.FIND_RATE_MIN
            yd = _int(y.get("yield_days"))
            yields.add(yd)
            within = f"within {count_words(yd, 'day')}" if yd > 0 else "within a few days"
            # the searches are read for the report's days and the few before them (an import early in the window
            # may come from a search just before it): the tile says its window, so it never reads as Upgrade
            # search's 30 days
            sec.append("<div class='strip ustats'>"
                       f"<span class=ust title='the upgrade searches of the last {days + 3} days'><b>{s_:,}</b> "
                       f"upgrade searches ({days + 3} days)</span>"
                       f"<span class=ust title='an upgrade imported {within} of a search'><b class=ok>→ "
                       f"{u_:,}</b> upgrades imported" + ("" if known else f" ({per_search_words(u_, s_)})") + "</span>"
                       + (f"<span class=ust><b>{_int(y.get('new')):,}</b> first copies imported</span>"
                          if _int(y.get("new")) else "")
                       + (f"<span class=ust><b class=ok>{_e(bytes_signed(_int(y.get('saved'))))}</b> saved by "
                          f"upgrade-search imports ({days} days)</span>" if _int(y.get("saved")) else "") + "</div>")
            lanes = y.get("lanes") if isinstance(y.get("lanes"), dict) else {}
            lrows = [(k, v) for k, v in lanes.items() if isinstance(v, dict) and _int(v.get("searches"))]
            if rated:
                lrows = []               # what each search itself brought says it better (found_html): one table, one rate
                lane_tip = lane_tip or "<th>suggestion</th>" in found_html(r)
            if lrows:
                lane_tip = lane_tip or any(lane_suggest_words(v) for _, v in lrows)
                # the searches that led to an import, and the imports beside them: a season search imports many
                # episodes, so the imports alone say nothing about how often a search works
                sec.append("<table><tr><th>kind of search</th><th class=num>searches</th>"
                           "<th class=num>led to an import</th><th class=num>imports</th><th>suggestion</th></tr>" + "".join(
                               f"<tr><td>{_e(SWEEP_LANE_WORDS.get(k) or LANE_WORDS.get(k) or ('not recorded' if k == '?' else k))}"
                               f"</td><td class=num>{_int(v.get('searches')):,}</td>"
                               "<td class=num>" + (f"{_int(v['worked']):,} "
                                                   + ("" if known and _int(v["searches"]) < arrtool.FIND_RATE_MIN else
                                                      f"({_int(v['worked']) * 100 / _int(v['searches']):.0f}%)")
                                                   if "worked" in v else "?")
                               + f"</td><td class=num>{_int(v.get('earned')):,}</td><td>{_e(lane_suggest_words(v))}</td></tr>" for k, v in lrows) + "</table>"
                           + ("<p class=mut>One season search can import a whole season, so a kind can import more "
                              "episodes than it made searches.</p>" if r.get("app") == "sonarr" or any(
                                  _int(v.get("earned")) > _int(v.get("searches")) for _, v in lrows) else ""))
        if _int(y.get("searches")) or (arrtool.found_counts(r.get("results")) or {}).get("judged"):
            sec.append(found_html(r, n))
        if r.get("moves"):
            mrows = []
            for m in r["moves"]:
                if not (isinstance(m, (list, tuple)) and len(m) == 2):
                    continue
                a_, sep, b_ = str(m[0]).partition(" -> ")
                if not sep:
                    a_, sep, b_ = str(m[0]).partition(" → ")
                mv = (f"{_e(rank_words(a_))} → {_e(rank_words(b_))}" if sep else _e(rank_words(m[0])))
                mrows.append(f"<tr><td>{mv}</td><td class=num>{_int(m[1]):,}</td></tr>")
            has_moves = True
            sec.append("<details><summary>Rank moves (old → new)</summary><table><tr><th>move</th>"
                       "<th class=num>imports</th></tr>" + "".join(mrows) + "</table>"
                       + (f"<p class=mut>“{RANK_NOT_KEPT}”: this report is from before 1.1.3 and kept a Bluray bonus in "
                          "the rank's place. The next Upgrade report names the rank.</p>"
                          if any(RANK_NOT_KEPT in str(m[0]) for m in r["moves"]) else "") + "</details>")
        # R2-E (S07-03): the library's files (a row each) still to do there, the number the section counts
        n_lib = sum(1 for it in upgrade_flagged(r) if live_ids is None or upgrade_loop_fix_id(n, it) in live_ids)
        if n_lib and needs:
            sec.append(f"<p><a href='#needs'>{count_words(n_lib, 'file')} to do under "
                       f"{_e(UPGRADE_LOOP_HEAD)} ↑</a></p>")
        # A25: a closed fold says its library's key figures in its heading (imports · upgrades · downgrades)
        figs = (f" <span class=mut>{count_words(r.get('imports'), 'import')} · {count_words(ups, 'upgrade')}"
                # review 6 (F1-16): imports that scored lower, counted as imports are (a title going back and
                # forth has one too), never named as a count of titles "replaced with worse"
                + (f" · <span class=bad>{_int(c.get('down')):,} scored lower</span>" if _int(c.get("down"))
                   else "") + "</span>")
        lib_secs.append((-_int(c.get("down")), -_int(r.get("imports")), len(lib_secs),
                         fold_section(upgrade_lib_anchor(n), _e(n) + figs, "".join(sec), open_=len(insts) == 1)))
    # A25: the libraries with downgrades first, then the busiest (the summary table above is in the same order)
    lib_secs = [x[-1] for x in sorted(lib_secs)]
    filt = {"q": qq.get("q") or "", "lib": qq.get("lib") if qq.get("lib") in insts else ""}
    if qq.get("lib") and qq["lib"] not in insts:
        # a library the report doesn't hold (Upgrade search lists every library it searches): said so, by name
        out[2] = (f"<p class=pans><b>No upgrade report for {_e(qq['lib'])} yet.</b> <span class=mut>The last one "
                  f"(as of {when_text(rep.get('at'))}) has nothing for it. <a href='/upgrades'>All libraries</a>"
                  "</span></p>")
    elif filt["q"] and not nflag and not upgrade_title_rows(rep, filt, now)[0]:
        # a search that finds no looping title and no import: said so, never "nothing for you to do"
        out[2] = nothing_matches(filt["q"], clear_url("/upgrades"), f" in {filt['lib']}" if filt["lib"] else "")
    else:
        # the When and Kind pills go to the count too, so the lead's number is the list's
        out[2] = upgrades_summary_html(rep, insts, nflag, dict(filt, within=qq.get("within") or "",
                                                               show=qq.get("show") or ""), now,
                                       todo=upgrade_todo_info(lt, nflag, live_kinds if live_ids is not None else None,
                                                              bool(needs), len(live_names)), beside=beside)
    out += [needs, render_upgrade_titles(rep, q or {}, libs, now)]
    if lib_secs and not searching:
        # each library's numbers, under one heading (a search shows only the imports it matches, never totals)
        # what the tiles and tables mean: said once above the libraries, not once in each
        out += [f"<h2 class=perlib id=per-library>Per library <span class=mut>({len(lib_secs)})</span></h2>",
                upgrades_legend_html(yields, lane_tip, has_moves)] + lib_secs
    return page("Upgrades", explain_links_from("".join(out), "upgrades"))


def upgrades_legend_html(yields=(), lane_tip=False, moves=False):
    """Upgrades' Per library legends, once above the folds: what better / worse / same score / first copy mean, how
    an import counts for the upgrade search (yields: the libraries' yield_days), and where the searches a day are
    set (lane_tip: a library's kinds-of-search table has a suggestion), and what a Rank moves row is (moves)"""
    yd = next(iter(yields)) if len(set(yields)) == 1 else 0
    within = f"within {count_words(yd, 'day')}" if yd > 0 else "within a few days"
    out = ["<p class='mut ukey'>Better / worse: the new file scores higher / lower than the one it replaced. Same "
           "score: a repack or proper. First copy: the title had no file before. Scores here are Radarr/Sonarr's at import. "
           "A title page's Files show the score now.</p>"]
    if yields:
        out.append(f"<p class='mut ukey'>Upgrades imported: an import counts for the upgrade search when it arrived "
                   f"{within} of one of its searches. <a href='/search#searches-30d'>Upgrade search</a> counts better "
                   "copies grabbed instead (sent to the download client), where a search grabs them itself, so its number differs: a grab can fail, or "
                   "be replaced before it imports.</p>")
    if moves:
        out.append("<p class='mut ukey'>Rank moves: the rank of the file that was replaced → the rank of the file "
                   "that replaced it, and how many imports moved that way. No rank: the release matched none of your "
                   "ranks.</p>")
    if lane_tip:
        out.append(LANE_SHARES_FOLD)
    return "<div class=ulegend>" + "".join(out) + "</div>"


# ---- round 16 (action pages): plain one-line answers at the top of a page ----

def upgrade_loop_fix_id(n, it):
    """the id To fix gives a flagged title's Replaced with worse row (Service._fix_items_build's "loops" row: the
    report's key, else the arr's id, else the title's words)"""
    lid = it.get("key") or (f"{n}:{_int(it.get('item'))}" if _int(it.get("item")) > 0 else _title(it))
    return f"loops:{n or '-'}:{lid}"


UPGRADE_NOT_TODO_WORDS = (("resolved", "resolved since the scan"), ("filed", "filed as fine"), ("hidden", "hidden"),
                          ("staged", "staged"), ("grouped", "counted in a group row"), ("notes", "notes"))


def upgrade_todo_info(lt, nflag, kinds=None, section=True, titles=0):
    """R2-E (S07-03): what Upgrades' lead says about Replaced with worse: To fix's to-do count (lt: fix_area_tally's
    loops counts; None: the report's count stands in), where the report's other titles went, the to-do rows' kinds
    (None when they aren't known apart) and whether the section is on the page (its link). titles: how many movies and
    shows those rows are of (0: not counted)"""
    if lt is None:
        return {"todo": nflag, "others": [], "kinds": kinds, "section": section, "titles": titles}
    return {"todo": _int(lt.get("todo")), "kinds": kinds, "section": section, "titles": titles,
            "others": [(_int(lt.get(k)), w) for k, w in UPGRADE_NOT_TODO_WORDS if _int(lt.get(k))]}


def upgrade_todo_words(info, kinds_all, see):
    """"17 titles to look at (1 more was resolved since the scan): 3 going back and forth, 14 replaced with a
    lower-scoring copy. See …", or "Nothing to do (1 title in the report: 1 resolved since the scan)." """
    todo, others = _int(info.get("todo")), info.get("others") or []
    n_other = sum(n for n, _ in others)
    if not todo:
        if not n_other:
            return "Nothing for you to do."
        return (f"Nothing to do ({count_words(n_other, 'file')} in the report: "
                + ", ".join(f"{n:,} {w}" for n, w in others) + ").")
    kinds = info.get("kinds")
    kw = upgrade_flag_words(kinds if kinds is not None else kinds_all) if kinds is not None or not n_other else ""
    rest = ""
    if len(others) == 1:
        rest = f" ({others[0][0]:,} more {'was' if others[0][0] == 1 else 'were'} {others[0][1]})"
    elif others:
        rest = f" ({n_other:,} more: " + ", ".join(f"{n:,} {w}" for n, w in others) + ")"
    # PIC-26: a show's episodes are one title: "16 files in 2 titles to look at"
    names = _int(info.get("titles"))
    what = f"{count_words(todo, 'file')} in {count_words(names, 'title')}" if 0 < names < todo else count_words(todo, "title")
    return (f"{what} to look at{rest}" + (f": {_e(kw)}." if kw else ".")
            + (see if info.get("section", True) else ""))


def upgrades_summary_html(rep, insts, nflag, filt=None, now=None, todo=None, beside=None):
    """Upgrades' plain answer: how many upgrades in the report's window, the space the replacements saved, whether
    anything needs the owner (titles replaced with worse or going back and forth), then a small Library · Imports ·
    Upgrades · Downgrades · Saved table whose names open that library's fold. filt: the page's q and lib (insts is
    then one library's: the answer names it). With a text search the totals are left out: the answer counts the
    imports and titles the search matches (beside: Service.space_beside's, said under the space saved); with a When or Kind pill on too (filt's within / show), the imports the
    search matches and how many of them the list below shows (the same upgrade_title_rows the list uses)"""
    filt = filt or {}
    days = _int(rep.get("days")) or 30
    kinds = upgrade_flag_words(upgrade_flag_counts(insts))
    see = f" See <a href='#needs'>{_e(UPGRADE_LOOP_HEAD)}</a> below."
    if filt.get("q"):
        where = f" in {_e(filt['lib'])}" if filt.get("lib") else ""
        n_imp = len(upgrade_title_rows(rep, {"q": filt["q"], "lib": filt.get("lib") or ""}, now)[0])
        pills = [w for w in ({"down": "replaced with worse", "grew": "files that grew", "sound": "lossless sound lost"}.get(filt.get("show"), ""),
                             {"24h": "in the last 24 h", "7d": "in the last 7 days"}.get(filt.get("within"), "")) if w]
        if pills:
            n_shown = len(upgrade_title_rows(rep, filt, now)[0])
            head = (f"Imports matching “{_e(filt['q'])}”{where}: {n_imp:,}; {n_shown:,} with the filters below "
                    f"({_e(', '.join(pills))})")
        else:
            head = f"Showing imports matching “{_e(filt['q'])}”{where}: {n_imp:,}"
        loops = (f" {count_words(nflag, 'matching title')} {'is' if nflag == 1 else 'are'} under <a href='#needs'>"
                 f"{_e(UPGRADE_LOOP_HEAD)}</a> below" + (f" ({_e(kinds)})." if kinds else ".") if nflag else
                 f" No title under {_e(UPGRADE_LOOP_HEAD)} matches.")
        return (f"<p class=pans><b>{head}.</b>{loops} "
                f"<span class=mut>Totals are left out while you search. <a href='{_e(clear_url('/upgrades'))}'>"
                f"Show all</a> · as of {when_text(rep.get('at'))}.</span></p>")
    rows, t_up, t_imp, t_saved, sized = [], 0, 0, 0, False
    for n, r in insts.items():
        c = r.get("counts") if isinstance(r.get("counts"), dict) else {}
        sp = r.get("space") if isinstance(r.get("space"), dict) else {}
        keys = sorted((k for k in sp if isinstance(sp[k], dict) and _int(sp[k].get("sized"))), key=_int)
        saved = _int(sp[keys[-1]].get("saved")) if keys else None
        imp, up, down = _int(r.get("imports")), _int(c.get("up")), _int(c.get("down"))
        t_up += up
        t_imp += imp
        if saved is not None:
            sized, t_saved = True, t_saved + saved
        cell = ("-" if saved is None else f"<b class=ok>{_e(bytes_signed(saved))}</b>" if saved >= 0
                else f"<b class=warn>grew {_e(bytes_signed(-saved))}</b>")
        # A25: a library with nothing in these days is a quiet row; the ones with downgrades come first
        quiet = not imp and not up and not down
        rows.append(((-down, -imp, len(rows)),
                     f"<tr{' class=mut' if quiet else ''}><td><a href='{_e(upgrade_lib_href(n))}'>{_e(n)}</a></td>"
                     f"<td class=num>{imp:,}</td><td class=num>{up:,}</td>"
                     f"<td class=num>{f'<b class=bad>{down:,}</b>' if down else '0'}</td><td class=num>{cell}</td>"
                     "</tr>"))
    rows = [h for _, h in sorted(rows)]
    saved_w = ""
    if sized:
        grown = "library" if len(insts) == 1 else "libraries"
        saved_w = (f"Replacements saved {_e(bytes_signed(t_saved))}." if t_saved >= 0
                   else f"Replacements grew the {grown} by {_e(bytes_signed(-t_saved))}.")
        # live review (library-6): the headline is net, the per-library detail says the upgrades' own: name both
        u_s, o_s, split_ok = 0, 0, True
        for r in insts.values():
            sp = r.get("space") if isinstance(r, dict) and isinstance(r.get("space"), dict) else {}
            keys = sorted((k for k in sp if isinstance(sp[k], dict) and _int(sp[k].get("sized"))), key=_int)
            if not keys:
                continue
            w = sp[keys[-1]]
            if not (isinstance(w.get("up"), dict) and isinstance(w.get("other"), dict)):
                split_ok = False
                break
            u_s += _int(w["up"].get("saved"))
            o_s += _int(w["other"].get("saved"))
        if split_ok and o_s and t_saved >= 0:
            saved_w = (f"Replacements saved {_e(bytes_signed(t_saved))} net: {_e(bytes_signed(u_s))} by upgrades, "
                       + (f"{_e(bytes_signed(o_s))} more" if o_s > 0 else f"minus {_e(bytes_signed(-o_s))} grown")
                       + " by other replacements.")
    # R2-E (S07-03): the lead counts what To fix counts (todo: upgrade_todo_info), the report's others said apart
    nxt = upgrade_todo_words(todo or upgrade_todo_info(None, nflag), upgrade_flag_counts(insts), see)
    where = f" in {_e(filt['lib'])}" if filt.get("lib") else ""
    # round 2: one fact a line (the saved space, the titles to look at and the date were one chained sentence)
    # 1.1.2 (overnight review 14): the imports first, the upgrades among them, so "1,217 upgrades" beside the
    # titles' "50 of 1,387 imports" reads as part of it, not a second count of the same thing
    head_ = (f"{count_words(t_imp, 'import')}, {t_up:,} of them upgrades" if t_imp > t_up else
             count_words(t_up, "upgrade"))
    lead = (f"<p class=pans><span class=ln><b>Last {days} days{where}: {head_}.</b></span> "
            + (f"<span class=ln>{saved_w}</span> " if saved_w else "")
            + f"<span class=ln>{nxt}</span> "
            f"<span class='ln mut'>As of {when_text(rep.get('at'))}.</span></p>")
    # 1.3.0 (F5-8): the free space and the Recycle Bin beside the space saved are folded: seven lines stood before the first row
    more = space_beside_html(beside) if saved_w else ""
    lead += f"<details class=hmore><summary>Free space and the Recycle Bin beside this</summary><p>{more}</p></details>" if more else ""
    table = ("<table class=usum><tr><th>library</th><th class=num>imports</th><th class=num>upgrades</th>"
             # review 6 (F1-16): imports that scored lower than the file they replaced (events, as imports and
             # upgrades are); the titles to look at are their own section, Replaced with worse, or back and forth
             "<th class=num>scored lower</th><th class=num>saved</th></tr>" + "".join(rows) + "</table>"
             "<p class='mut uphone'><a href='#per-library'>Per library ↓</a></p>"
             if len(rows) > 1 else "")
    return lead + table


TRASH_TIER = {"01": "t1", "02": "t2", "03": "t3"}


def trash_ack_form(key, on):
    """I disagree on purpose (on) / Un-acknowledge (off): stages a trash_watch.acknowledged edit on Changes"""
    return post_form(TRASH_ACK_POST, {"key": key, "on": "1" if on else "0"},
                     "I disagree on purpose" if on else "Un-acknowledge", "small")


TRASH_LIST_WORDS = {"hd-bluray": "HD Bluray", "web": "WEB"}


# names that keep their capital mid-sentence ("The file integrity scan job", but "The Plex check job")
PROPER_FIRST_WORDS = {"Plex", "Jellyfin", "Emby", "Leaving", "TRaSH", "Dictionarry", "Lidarr", "Radarr", "Sonarr",
                      "Seerr", "Prowlarr", "Arr", "Tautulli", "Decluttarr", "Unraid", "Cloudflare", "Byparr",
                      "Optimizearr", "Janitorr", "Maintainerr", "Recyclarr", "Profilarr", "Tdarr", "Unmanic"}


def mid_sentence(label):
    """a job's name inside a sentence: its first word in lower case unless it is a name or an acronym"""
    s = str(label or "")
    first = s.split(" ", 1)[0]
    if not first or first in PROPER_FIRST_WORDS or not first[:1].isupper() or not first[1:].islower():
        return s
    return s[:1].lower() + s[1:]


def known_ref_words(ref):
    """a watcher's reference as a person reads it: "TRaSH: tiered (radarr/web-tier-02)" -> "TRaSH: WEB tier 2",
    "TRaSH: LQ (radarr/lq)" -> "TRaSH: low quality". Dictionarry's list names are already words; anything else as is"""
    s = str(ref or "")
    if not s.startswith("TRaSH: "):
        return s
    if re.match(r"TRaSH: LQ\b", s) or re.search(r"/lq\b|bad-dual", s):
        return "TRaSH: low quality"
    tiers = []
    for src, n in re.findall(r"(hd-bluray|web)-tier-0(\d)\b", s):
        w = f"{TRASH_LIST_WORDS[src]} tier {n}"
        if w not in tiers:
            tiers.append(w)
    return "TRaSH: " + ", ".join(tiers) if tiers else s


def new_group_detail(d):
    """a new release group's To fix detail: how often it was grabbed, where, an example, who else lists it"""
    if not isinstance(d, dict) or not d:
        return ""
    bits = []
    if _int(d.get("grabs")):
        libs_ = [str(x) for x in _lst(d.get("instances")) if isinstance(x, str)]
        bits.append(plural(_int(d["grabs"]), "grab") + (f" in {', '.join(libs_)}" if libs_ else ""))
    if d.get("example"):
        bits.append(f"e.g. {str(d['example'])[:160]}")
    known = [known_ref_words(x) for x in _lst(d.get("known")) if isinstance(x, str)]
    if known:
        bits.append("listed by " + "; ".join(known[:3]))
    sug = suggestion_words(d.get("suggest"), d.get("suggest_from"), d.get("suggest_second"))
    if sug:
        bits.append(sug)
    return " · ".join(bits)


def suggestion_words(tier, source, second=None):
    """'suggested: x264 Tier 2 (TRaSH)' (and Dictionarry's second opinion), or '' without a known source"""
    if _key(tier) not in arrtool.SUGGEST_LABELS or source not in ("TRaSH", "Dictionarry"):
        return ""
    return (f"suggested: {arrtool.SUGGEST_LABELS[tier]} ({source})" +
            (f"; {second}" if isinstance(second, str) and second else ""))


def suggested_rank_words(tier, source):
    """the Suggested ranks table's cell: 'x264 Tier 2 (TRaSH)' (its column header says Suggested), or ''"""
    w = suggestion_words(tier, source)
    return w[len("suggested: "):] if w.startswith("suggested: ") else w


def new_group_ai_dub(d):
    """the AI-dub marker of a new group's grabbed name ("MULTi.Ai"), from groups-report's "ai_dub" (the grab named as
    one) or its example; "" for none"""
    if not isinstance(d, dict):
        return ""
    return arrtool.ai_dub_marker(d.get("ai_dub") if isinstance(d.get("ai_dub"), str) else "") or \
        arrtool.ai_dub_marker(d.get("example") if isinstance(d.get("example"), str) else "")


def new_group_stage(name, d):
    """the watchers' suggestion for a new group as a To fix stage (the same /changes/move), or None"""
    t = d.get("suggest") if isinstance(d, dict) else None
    g = str(name or "")
    if t not in ("lq", "t1", "t2", "t3") or not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
        return None
    return {"action": "/changes/move", "fields": {"group": g, "tier": t},
            "label": LQ_STAGE if t == "lq" else f"Stage as {arrtool.SUGGEST_LABELS[t]}"}


def new_group_pick(name, d=None):
    """a new group with no suggestion gets the Changes "Move a group" form in its row (the group filled in, a
    rank to pick): the same /changes/move staging, nothing reaches the arrs until Apply. None for an odd name"""
    g = str(name or "")
    if not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
        return None
    try:
        tiers = arrtool.whatif_targets(tiers_data())
    except (KeyError, TypeError, AttributeError):
        return None
    # the picker starts on the suggested rank (the watchers' own, else what TRaSH's or Dictionarry's lists say), never
    # on the top rank: one click on Stage must never put a group a guide calls low quality at the top of the ladder.
    # With no suggestion it starts on "pick a rank…", which the browser won't send
    d = d if isinstance(d, dict) else {}
    # only the ranks of the codec its releases are: an x264 group gets x264 Tier 1-3, an x265 one the x265 ranks
    # (LQ and no rank always), so the list isn't all 17
    ex = str(d.get("example") or "")
    x265, x264 = bool(CODEC_RX["x265"].search(ex)), bool(CODEC_RX["x264"].search(ex))
    if x265 != x264:
        tiers = [t for t in tiers if t in ("lq", "none") or ((t in ("t1", "t2", "t3")) == x264)]
    sug = d.get("suggest")
    if sug not in tiers:
        s = arrtool.suggest_rank([str(x) for x in d.get("known") or [] if isinstance(x, str)]) \
            if isinstance(d.get("known"), list) else None
        sug = s["tier"] if s and s.get("tier") in tiers else ""
    out = {"action": "/changes/move", "fields": {"group": g}, "pick": tiers, "default": sug,
           "blank": "pick a rank… (or leave the row: no rank, 0 points)"}
    est = new_group_estimate(g, d) if not sug else None
    if est:
        # 1.0.8 (item 8): a suggested rank from the grabs themselves, said beside the list. Picked in the list only
        # when the evidence is strong, never "no rank" (it is the group's state already); the owner presses Stage
        out["hint"] = arrtool.estimate_words(est)
        t = est.get("tier")
        if t in tiers and t != "none":
            if est.get("strong") is True:
                sug = out["default"] = t
            out["whatif"] = page_url("/what-if", group=g, tier=t)
    out["label"] = (LQ_STAGE if sug == "lq" else f"Stage as {tier_word(sug)}") if sug else "Stage"
    return out


def new_group_estimate(g, d):
    """groups-report's estimate for a new group (arrtool.estimate_rank), checked: None when it is missing or odd, or
    the group is in a rank now"""
    est = d.get("estimate") if isinstance(d, dict) else None
    if not isinstance(est, dict) or not isinstance(est.get("basis"), str):
        return None
    if est.get("tier") is not None and est.get("tier") not in arrtool.ESTIMATE_TIERS:
        return None
    try:
        if arrtool.group_position(tiers_data(), g):
            return None
    except (KeyError, TypeError, AttributeError):
        return None
    return est


# the Stage button for a group a guide calls low quality: it puts the group in LQ, blocked (never grabbed)
LQ_STAGE = "Stage: block this group"
DICT_STAGE = {"dict_banned_ranked": ("lq", LQ_STAGE),
              # exactly what it stages: out of every list, so the group scores 0 (its x264 ranks go too)
              "dict_tier_lq": ("none", "Stage: no rank (0 points)")}
DICT_LABELS = (("dict_banned_ranked", "Dictionarry bans, you rank"), ("dict_tier_lq", "Dictionarry tiers, you list as Low quality (LQ)"))


DICT_NONE_NOTE = ("<p class=mut><b>Stage: no rank (0 points)</b> takes the group out of every list, its x264 ranks "
                  "too, so its releases score 0 points. To give it one rank instead, open What if and pick the rank "
                  "there. To keep your Low quality (LQ) listing, leave the row: nothing changes until you stage "
                  "something.</p>")


# 1.1.3: what each guide says about a group, so a row of one guide says what the other thinks (guide_view)
GUIDE_NAMES = {"trash": "TRaSH", "dict": "Dictionarry"}
GUIDE_ASK = ("dict_banned_ranked", "dict_tier_lq", "conflict", "new_lq", "unknown_tier", "tier_mismatch",
             "lq_vs_ranked")


def guide_verdicts(trash, dct):
    """{"trash" / "dict": {group, lower case: (side, tier)}} from the last trash-watch and dict-watch reports. side:
    "low" (an LQ, bad-dual or banned list), "ranked" (a tier list) or "mixed" (one list of each); tier: the best of
    "t1" to "t3" a ranked group's lists give, None when they give none of the three"""
    out = {"trash": {}, "dict": {}}
    acc = {"trash": {}, "dict": {}}
    specs = trash.get("specs") if isinstance(trash, dict) and isinstance(trash.get("specs"), dict) else {}
    for f, conds in specs.items():
        side = "low" if str(f).split("/")[-1] in arrtool.TRASH_FILES["lq"] else \
            "ranked" if str(f).split("/")[-1] in arrtool.TRASH_FILES["tier"] else ""
        if side and isinstance(conds, dict):
            for g, v in conds.items():
                if str(v).startswith("ReleaseGroupSpecification: "):
                    acc["trash"].setdefault(str(g).lower(), []).append((side, f"TRaSH: {f}"))
    cfs = dct.get("cfs") if isinstance(dct, dict) and isinstance(dct.get("cfs"), dict) else {}
    for cf, groups in cfs.items():
        side = "low" if re.search(r"banned", str(cf), re.I) else \
            "ranked" if re.search(r"\btier\b", str(cf), re.I) and not re.search(r"trash", str(cf), re.I) else ""
        if side:
            for g in _strs(groups):
                acc["dict"].setdefault(g.lower(), []).append((side, f"Dictionarry: {cf}"))
    for src, by in acc.items():
        for g, vs in by.items():
            sides = {s for s, _ in vs}
            side = sides.pop() if len(sides) == 1 else "mixed"
            sug = arrtool.suggest_rank([w for _, w in vs]) if side == "ranked" else None
            out[src][g] = (side, sug["tier"] if sug else None)
    return out


def rank_in_effect(ours):
    """the one rank a group listed in several places gets, as a list for rank_pos_words: a low-quality list wins over
    every other"""
    ours = _strs(ours)
    return next(([k] for k in ("lq_groups", "lq_soft") if k in ours), ours)


def guide_side_words(v):
    side, tier = v
    return {"low": "lists it as low quality", "mixed": "has it in a low-quality list and in a tier list"}.get(
        side, f"has it in Tier {tier[1]}" if tier else "has it in a tier, below its first three")


def guide_view(src, r, verdicts, moves=None, dict_live=(), now=None, placed=()):
    """one TRaSH ("trash") or Dictionarry ("dict") row beside the other guide -> {"words": [sentences], "note": True
    when the row asks for nothing, "tier": the rank a Stage button may offer (None: no button), "both": True when both
    guides rate the group differently from the owner, "staged": the rank staged on Changes or None}.
    A guide that agrees with the owner, or two guides that disagree with each other, make the row a note: no button is
    pushed as the answer. moves: {group: rank} staged on Changes. dict_live: the groups whose Dictionarry row asks
    already (a group is counted once). now: the tier data in use; placed: the groups the owner's own moves and ranks
    place in it, to see a move applied since the check"""
    g = str(r.get("group") or "")
    gl, kind = g.lower(), str(r.get("kind") or "")
    out = {"words": [], "note": False, "tier": None, "both": False, "staged": (moves or {}).get(gl)}
    n = r.get("files")
    if isinstance(n, int) and not isinstance(n, bool) and n > 0:
        out["words"].append(f"You have {plural(n, 'file')} from it.")
    if kind not in GUIDE_ASK:
        return out
    ours = _strs(r.get("ours"))
    if now is not None:
        try:
            pos = arrtool.group_position(now, g)
        except (KeyError, TypeError, AttributeError):
            pos = ours
        if gl in placed and set(pos) != set(ours):
            out["note"] = True
            out["words"].insert(0, f"Its rank changed since this check: it is {rank_pos_words(rank_in_effect(pos))} "
                                "now. The next check compares it again.")
            return out
        if kind == "new_lq" and arrtool.lq_title_blocks(now, g):
            out["note"] = True
            out["words"].insert(0, "The LQ titles (block) format blocks its releases already.")
            return out
    mine = "low" if any(x in ("lq_groups", "lq_soft") for x in ours) else "ranked" if ours else ""
    other = "dict" if src == "trash" else "trash"
    name = GUIDE_NAMES[other]
    mv = verdicts[src].get(gl)
    said = "ranked" if kind in ("dict_tier_lq", "unknown_tier", "tier_mismatch") or \
        (kind == "conflict" and mine == "low") else "low"
    nums = sorted(re.findall(r"tier-(\d\d)", " ".join(_strs(r.get("trash")))))
    tier = "lq" if said == "low" else (next((TRASH_TIER[x] for x in nums if x in TRASH_TIER), None) if src == "trash"
                                       else mv[1] if mv and mv[0] == "ranked" else None)
    ov = verdicts[other].get(gl)
    if ov is None:
        if verdicts[other]:                       # an empty answer is no report yet: nothing is known about it
            out["words"].append(f"{name} doesn't list it.")
        out["tier"] = tier or ("none" if kind == "dict_tier_lq" else None)
    elif kind == "tier_mismatch":
        x = re.search(r"yours T([123])\Z", str(r.get("note") or ""))
        if ov[0] == "ranked" and x and ov[1] == f"t{x.group(1)}":
            out["note"] = True
            out["words"].append(f"{name} has it in Tier {x.group(1)}, as you do.")
        elif ov == ("ranked", tier):
            out["both"], out["tier"] = True, tier
            out["words"].append(f"{name} has it in that tier too: both guides differ from you.")
        else:
            out["note"] = True
            out["words"].append(f"The guides disagree: {name} {guide_side_words(ov)}. Keep yours unless you know better.")
    elif ov[0] == mine:
        out["note"] = True
        out["words"].append(f"{name} {'lists it as low quality' if mine == 'low' else 'ranks it'} too, as you do.")
    elif ov[0] == said:
        out["both"] = True
        out["tier"] = "lq" if said == "low" else tier or ov[1] or ("none" if mine == "low" else None)
        out["words"].append(f"{name} {guide_side_words(ov)} too: both guides differ from you.")
    else:
        out["note"] = True
        out["words"].append(f"The guides disagree: {name} {guide_side_words(ov)}. No clear answer, so nothing is "
                            "suggested.")
    if src == "trash" and gl in dict_live and not out["note"]:
        out["note"] = True
        out["words"].append("It is counted once, under Differences from Dictionarry.")
    if out["note"] or out["staged"]:
        out["tier"] = None
    return out


def guide_stage(r, view):
    """the Stage button a guide's row gets for the rank guide_view offers, or None"""
    g, t = str(r.get("group") or ""), view.get("tier")
    if not t or not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
        return None
    return {"action": "/changes/move", "fields": {"group": g, "tier": t},
            "label": LQ_STAGE if t == "lq" else DICT_STAGE["dict_tier_lq"][1] if t == "none" else
            f"Stage as {tier_word(t)}"}


def guide_order(rows, views):
    """a guide's rows in the order to read them: both guides differ, then one guide's, then staged ones and notes"""
    return sorted(rows, key=lambda r: (views[id(r)]["note"] or bool(views[id(r)]["staged"]), not views[id(r)]["both"]))


GUIDE_STAGED_FIX = "Staged: it waits on Changes until you Apply."
GUIDE_NOTE_FIX = "Nothing to do. This is a note, not counted. Hide it if you don't want it listed."


# 1.2.3 (FIRST-4): a rank the owner never moved is Optimizearr's own, never put down to them
GUIDE_OURS_WORDS = ((", but your tiers rank it", ", but Optimizearr ranks it"), (", but yours: ", ", but Optimizearr lists it as "),
                    ("both guides differ from you", "both guides differ from Optimizearr"),
                    ("as you do", "as Optimizearr does"), ("Keep yours unless", "Leave it unless"))
GUIDE_YOU_WORDS = ((", but your tiers rank it", ", but you rank it"), (", but yours: ", ", but you list it as "))


def guide_mark(it, view):
    """a TRaSH or Dictionarry To fix row: guide_view's sentences, and what isn't counted (staged, a note). LOOK-3: one
    fact a line ("; ": semi_lines): what the guide and you say, the other guide, then your files"""
    fact = ", but ".join(split_top_semis(str(it.get("detail") or "").rstrip(".")))
    words = sorted(view["words"], key=lambda w: w.startswith("You have "))
    for a, b in GUIDE_YOU_WORDS if view.get("own", True) else GUIDE_OURS_WORDS:
        fact, words = fact.replace(a, b), [w.replace(a, b) for w in words]
    it["detail"] = "; ".join([fact] + [w.rstrip(".") for w in words])
    if view["staged"]:
        it["staged"] = staged_rank_words(view["staged"])
    elif view["note"]:
        it["info"] = True


def guide_staged_html(view):
    return f"<a class='pill' href='/changes'>Staged: {_e(staged_rank_words(view['staged']))}, waits for Apply</a>"


def guide_dict_sections(rows, view):
    """the Other guides page's sections from Dictionarry's rows (dict-watch), each row with a link that opens the Ladder
    with the move filled in. view(row): guide_view's answer for it"""
    out = []
    for kind, label in DICT_LABELS:
        sel = [r for r in rows if r.get("kind") == kind]
        if not sel:
            continue
        views = {id(r): view(r) for r in sel}
        todo = sum(1 for r in sel if not views[id(r)]["note"] and not views[id(r)]["staged"])
        body = [(f"<p class=mut>{todo or 'None'} to decide. The rest are staged, moved since the check, or a guide "
                 "backs you.</p>" if todo < len(sel) else "") +
                "<table><tr><th>Group</th><th>Difference</th><th>What to do</th></tr>"]
        for r in guide_order(sel, views)[:300]:
            vw = views[id(r)]
            st = guide_stage(r, vw)
            # 1.1.2: staged on the Ladder only (the owner's decision of 2026-12-21), filled in there
            btn = ladder_stage_link(st["fields"]["group"], st["fields"]["tier"], st["label"]) if st else \
                guide_staged_html(vw) if vw["staged"] else ""
            # see it first: the same What if the TRaSH rows link, with the staged rank picked
            if re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", r["group"]):
                wi = page_url("/what-if", group=r["group"], tier=st["fields"]["tier"]) if st else \
                    page_url("/what-if", group=r["group"])
                btn += f" <a class='small nw' href='{_e(wi)}'>Open What if →</a>"
            ours = rank_in_effect(r.get("ours"))
            body.append(f"<tr><td>{'<b>new</b> ' if r.get('new') else ''}{_e(r['group'])} {guide_pill('dict')}</td>"
                        f"<td>{_e(r.get('note') or '')}" +
                        (f"<div class=mut>yours: {_e(', '.join(dict.fromkeys(rank_pos_words([x]) for x in ours)))}"
                         "</div>" if ours else "")
                        + (f"<div>{_e(' '.join(vw['words']))}</div>" if vw["words"] else "")
                        + f"</td><td>{btn}</td></tr>")
        body.append("</table>" + (DICT_NONE_NOTE if any(v["tier"] == "none" for v in views.values()) else ""))
        out.append(fold_section(f"d-{kind}", _e(label), "".join(body), len(sel)))
    return out or ["<section class=ok>Your lists agree with Dictionarry's.</section>"]


def guide_pill(src):
    """the label on a row of Other guides: which guide says it"""
    return f"<span class='pill p-mut'>{_e(GUIDE_NAMES[src])}</span>"


# what to do about a TRaSH difference that has no Stage button ({w}: its What if address)
TRASH_KIND_NEXT = {
    "conflict": "<a class=nw href='{w}'>Open What if →</a>",
    "lq_vs_ranked": "<a class=nw href='{w}'>Open What if →</a> <span class=mut>see what its files score</span>",
    "hdr_list": "<a href='/ladder?tab=groups'>Review on the Ladder →</a>",
    "regex_changed": "<span class=mut>reaches you with the next release of this tool. Nothing to do.</span>",
    "spec_added": "<span class=mut>reaches you with the next release of this tool. Nothing to do.</span>",
    "spec_removed": "<span class=mut>reaches you with the next release of this tool. Nothing to do.</span>",
    "file_gone": "<span class=mut>TRaSH moved or dropped the list. The next release of this tool follows it.</span>",
}


# the TRaSH page's sections, in its order: each kind of difference in words (To fix says the same)
TRASH_KIND_LABELS = collections.OrderedDict((
    ("conflict", "Disagreements"), ("new_lq", "Low quality in TRaSH, in none of your lists"),
    ("unknown_tier", "Tiered in TRaSH, in none of your lists"), ("tier_mismatch", "TRaSH tiers it differently"),
    ("lq_vs_ranked", "TRaSH low-quality title rules that catch a group you rank"),
    ("hdr_list", "Generated-HDR groups (the HDR check) not in your list"),
    ("regex_changed", "TRaSH changed a condition"), ("spec_added", "TRaSH added a condition"),
    ("spec_removed", "TRaSH removed a condition"), ("file_gone", "TRaSH files gone")))
# the kinds the TRaSH page answers "nothing to do" for (TRASH_KIND_NEXT): left out of To fix
TRASH_NOTHING_TO_DO = frozenset(("regex_changed", "spec_added", "spec_removed", "file_gone"))
TRASH_OPEN_RX = re.compile(r"^t-[a-z_]{1,30}\Z")


def render_guides(trash, dct, ack_list=None, note="", err="", open_kind=None, view=None, first="trash"):
    """/trash and /dict, one page since 1.3.0: where TRaSH's (trash-watch) and Dictionarry's (dict-watch) lists differ
    from yours, each row labeled with its guide. TRaSH's rows have "I disagree on purpose", and the config's acknowledged
    differences Un-acknowledge. view(guide, row): guide_view's answer. first: the guide on top (/dict: Dictionarry's)"""
    trash = clean_report("trash", trash) if trash else None
    rows = [r for r in dct.get("rows") or [] if isinstance(r, dict) and isinstance(r.get("group"), str)] \
        if isinstance(dct, dict) and isinstance(dct.get("rows"), list) else None
    if view is None:
        said = guide_verdicts(trash, dct)

        def view(src, r):
            return guide_view(src, r, said)
    parts = {"trash": guide_trash_sections(trash, ack_list, open_kind, lambda r: view("trash", r)) if trash else
             [empty_state("No TRaSH check yet", "Where TRaSH Guides' release-group lists disagree with yours, with a "
                          "button to stage each change.", "trash-watch", "/trash")],
             "dict": guide_dict_sections(rows, lambda r: view("dict", r)) if rows is not None else
             [empty_state("No Dictionarry check yet", "Where Dictionarry's release-group lists disagree with yours, "
                          "with a button to stage each change.", "dict-watch", "/dict")]}
    order = ("dict", "trash") if first == "dict" else ("trash", "dict")
    out = [flash_html(note, err)]
    if trash or rows is not None:
        when = [f"{GUIDE_NAMES[s]}'s {'low-quality and x264 tier lists' if s == 'trash' else 'release-group lists'}, checked "
                f"{when_text(rep.get('at')) if rep.get('at') else 'never'}."
                for s, rep in (("trash", trash), ("dict", dct if rows is not None else None)) if rep]
        out.append(f"<p class=mut>{' '.join(when)} Report only: stage a change here, then plan and apply it on the Changes "
                   "page. <b>Open What if</b> shows what a move does to your files first." +
                   (" <b>I disagree on purpose</b> stages the row so it stops being listed here and on To fix." if trash
                    else "") + "</p>")
    for s in order:
        rep = trash if s == "trash" else dct if rows is not None else None
        out += [f"<p class=warn>{GUIDE_NAMES[s]}: {_e(x)}</p>" for x in _strs((rep or {}).get("notes"))]
    return page("Other guides", "".join(out + [x for s in order for x in parts[s]]))


def guide_trash_sections(rep, ack_list, open_kind, view):
    """the Other guides page's sections from TRaSH's rows (trash-watch) and the acknowledged differences"""
    out = []
    labels = tuple(TRASH_KIND_LABELS.items())
    # ?open=t-<kind> (a To fix link): that section opens, as the first one with rows does
    open_kind = open_kind if isinstance(open_kind, str) and TRASH_OPEN_RX.match(open_kind) else None
    acked = sum(1 for r in rep["rows"] if r.get("ack"))
    if acked:
        out.append(f"<p class=mut>{plural(acked, 'acknowledged difference')} hidden (trash_watch.acknowledged in the config, "
                   "and x265 groups TRaSH lists as Low quality (LQ)).</p>")
    first = True
    for kind, label in labels:
        rows = [r for r in rep["rows"] if r.get("kind") == kind and isinstance(r.get("group"), str) and not r.get("ack")]
        if not rows:
            continue
        rows.sort(key=lambda r: not r.get("new"))           # what's new first
        views = {id(r): view(r) for r in rows}
        rows = guide_order(rows, views)                     # what asks for nothing last
        body = ["<table><tr><th>Group</th><th>Difference</th><th>What to do</th></tr>"]
        for r in rows[:300]:
            # a group in several TRaSH lists (bluray tier 3, web tier 1) is staged at its best tier
            vw = views[id(r)]
            st = guide_stage(r, vw) if kind in ("new_lq", "tier_mismatch", "unknown_tier") or vw["both"] else None
            btn = ladder_stage_link(r["group"], st["fields"]["tier"], st["label"], "") if st else \
                guide_staged_html(vw) if vw["staged"] else ""
            btn = btn or TRASH_KIND_NEXT.get(kind, "").replace("{w}", _e(page_url("/what-if", group=r["group"])))
            key = f"{kind}:{r['group'].lower()}"
            btn += " " + trash_ack_form(key, True) if TRASH_ACK_RX.match(key) else ""
            body.append(f"<tr><td>{'<b>new</b> ' if r.get('new') else ''}{_e(r['group'])} {guide_pill('trash')}</td>"
                        f"<td>{'TRaSH changed this ' + when_text(r['at']) + ': ' if kind in TRASH_NOTHING_TO_DO and r.get('at') else ''}"
                        f"{_e(r.get('note') or '')}<div class=mut>TRaSH: {_e(', '.join(_strs(r.get('trash'))))}" +
                        # R19-11: the ranks in words, as the Dictionarry rows say them ("x264 Tier 3", not a list key)
                        (f" · yours: {_e(', '.join(dict.fromkeys(rank_pos_words([x]) for x in rank_in_effect(r.get('ours')))))}"
                         if r.get("ours") else "") +
                        f"</div>{('<div>' + _e(' '.join(vw['words'])) + '</div>') if vw['words'] else ''}</td>"
                        f"<td>{btn}</td></tr>")
        body.append("</table>" + (f"<p class=mut>The first 300 of {len(rows)}.</p>" if len(rows) > 300 else ""))
        # the first kind with rows opens; the rest fold with their counts
        out.append(fold_section(f"t-{kind}", _e(label), "".join(body), len(rows),
                                open_=first or open_kind == f"t-{kind}"))
        first = False
    if not [r for r in rep["rows"] if not r.get("ack")]:
        out.append("<section class=ok>Your lists agree with TRaSH's.</section>")
    if ack_list:
        out.append(f"<section><h2>Acknowledged · {len(ack_list)}</h2><p class=mut>Differences you disagree with on "
                   "purpose (trash_watch.acknowledged in the config). Un-acknowledge stages taking one out. The next "
                   "TRaSH check lists it again.</p><table><tr><th>entry</th><th><span class=sr>Actions</span></th></tr>" +
                   "".join(f"<tr><td>{_e(k)}</td><td>{trash_ack_form(k, False)}</td></tr>" for k in ack_list[:300])
                   + "</table></section>")
    return out


# an app's own health checks that are optional hardening, not a fault: recent Radarr, Sonarr, Lidarr and Prowlarr
# versions raise AllowedHostsCheck on every default install. Apps says it once for every app (allowed_hosts_note),
# never as a warning, never in "to look at" and never amber on Status
NOTE_HEALTH = ("AllowedHostsCheck",)


def health_is_note(h):
    """one of an app's health messages that is a note (NOTE_HEALTH, raised as a warning) and never counted as a
    warning; the same check raised as an error stays an error"""
    return isinstance(h, dict) and str(h.get("source") or "") in NOTE_HEALTH and h.get("type") != "error"


def update_waits(h):
    """an UpdateCheck message that only says a new version is out (the apps raise that as a warning, in the app's own
    language): a note (1.1.3, STATUS-8). An update that can't be installed is raised as an error, and stays one"""
    return isinstance(h, dict) and h.get("source") == "UpdateCheck" and h.get("type") != "error"


def prowlarr_indexers_on(pr):
    """{indexer name: turned on?} as far as the fleet report knows: the definition findings' refs, then Prowlarr's
    indexer list, then the indexer health rows (which carry a page press made since the check, ix_acted_over)"""
    pr = pr if isinstance(pr, dict) else {}
    on = {}
    for f in pr.get("findings") or [] if isinstance(pr.get("findings"), list) else []:
        if isinstance(f, dict) and f.get("check") == "prowlarr-definition" and isinstance(f.get("ref"), dict) \
                and isinstance(f["ref"].get("enable"), bool):
            m = re.match(r"(.+?) has no definition\b", str(f.get("msg") or ""))
            if m:
                on[m.group(1)] = f["ref"]["enable"]
    for x in pr.get("indexers") or [] if isinstance(pr.get("indexers"), list) else []:
        if isinstance(x, dict) and isinstance(x.get("enable"), bool):
            on[str(x.get("name"))] = x["enable"]
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    for x in ih.get("rows") or [] if isinstance(ih.get("rows"), list) else []:
        if isinstance(x, dict) and isinstance(x.get("enable"), bool):
            on[str(x.get("name"))] = x["enable"]
    return on


def nodef_all_off(h, on):
    """a Prowlarr IndexerNoDefinitionCheck message whose indexers are all turned off: nothing searches them, so it is
    a note ("can be deleted"), not a fault"""
    names = arrtool.prowlarr_nodef([h]) if isinstance(h, dict) and h.get("source") == "IndexerNoDefinitionCheck" \
        else set()
    return bool(names) and all(on.get(n) is False for n in names)


def prowlarr_health_errors(pr):
    """Prowlarr's own health errors that are faults: a missing-definition error naming only turned-off indexers is
    left out (a note on Apps), so Status, the sidebar and Apps agree"""
    pr = pr if isinstance(pr, dict) else {}
    on = prowlarr_indexers_on(pr)
    return [str(h.get("source")) for h in pr.get("health") or [] if isinstance(h, dict) and h.get("type") == "error"
            and not health_is_note(h) and not nodef_all_off(h, on)]


def fleet_summary(rep):
    """per instance: health errors/warnings and danger/warn counts, for the status page. An optional health note
    (NOTE_HEALTH) is never a warning"""
    if not rep:
        return None
    rows = []
    for n, r in sorted((rep.get("instances") or {}).items()):
        hs = r.get("health") or []
        fs = r.get("findings") or []
        rows.append({"instance": n, "app": r.get("app"), "version": r.get("version"),
                     "health_errors": [str(h.get("source")) for h in hs if h.get("type") == "error"
                                       and not health_is_note(h)],
                     "health_warnings": sum(1 for h in hs if h.get("type") == "warning" and h.get("source") != "UpdateCheck"
                                            and not health_is_note(h)),
                     "danger": sum(1 for f in fs if f.get("sev") == "danger"),
                     "warn": sum(1 for f in fs if f.get("sev") == "warn"),
                     "warn_msgs": [str(f.get("msg") or f.get("check") or "")[:160] for f in fs
                                   if isinstance(f, dict) and f.get("sev") == "warn"][:3],
                     # the check's name in words, for Status' Apps tile
                     "warn_checks": [CHECK_WORDS.get(str(f.get("check") or ""), "") for f in fs
                                     if isinstance(f, dict) and f.get("sev") == "warn"][:3]})
    pr = rep.get("prowlarr") or {}
    ih = pr.get("indexer_health") if isinstance(pr, dict) and isinstance(pr.get("indexer_health"), dict) else {}
    return {"at": rep.get("at"), "rows": rows, "unreachable": rep.get("unreachable") or [],
            "prowlarr": {"health_errors": prowlarr_health_errors(pr),
                         "warn": sum(1 for f in pr.get("findings") or [] if f.get("sev") == "warn"),
                         # the indexers Indexers → health asks you to look at (Apps' own count)
                         "indexers": sum(1 for r in ih.get("rows") or [] if isinstance(r, dict) and
                                         _indexer_needs_look(r)) if isinstance(ih.get("rows"), list) else 0,
                         "error": pr.get("error")} if pr else None,
            "cloudflare": cloudflare_brief(rep.get("cloudflare")),
            # why each library wasn't reached (a refused key is not a library that is down), and the download clients
            # that didn't answer
            "connect_errors": {str(k): str(v)[:300] for k, v in (rep.get("connect_errors") or {}).items()}
            if isinstance(rep.get("connect_errors"), dict) else {},
            "clients_down": [{"client": str(c.get("client") or "?")[:40], "error": str(c.get("error") or "")[:300]}
                             for c in (rep.get("download_clients") if isinstance(rep.get("download_clients"), list)
                                       else []) if isinstance(c, dict) and c.get("ok") is False],
            # 1.1.3 (APPS-1): the ones that answered, with problems or warnings in their settings
            "clients_look": client_sevs(rep)}


def cloudflare_brief(br):
    """the fleet report's Cloudflare cache block, for the status page: hit rate, sites backing off, read error"""
    if not isinstance(br, dict):
        return None
    return {"hit_rate": br.get("hit_rate"), "error": br.get("error"),
            "backoff": [str(b.get("host")) for b in br.get("backoff") or [] if isinstance(b, dict)]}


SEV_CLS = {"danger": "bad", "error": "bad", "warn": "warn", "warning": "warn", "info": "mut"}


SEV_WORD = {"warn": "warning", "err": "error"}
SEV_ORDER = {"danger": 0, "error": 1, "warning": 2, "warn": 2, "info": 3}


