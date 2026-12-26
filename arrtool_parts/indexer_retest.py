# arrtool_parts/indexer_retest.py: indexer-retest (1.2.2), the automatic indexer test.
#
# Part of arrtool: arrtool.py runs this file into its own namespace, after the parts before it in PARTS, so every name
# here is arrtool.<name>. See "the rest of arrtool" in arrtool.py.

# Radarr and Sonarr back an indexer off after failures. While half of a library's indexers do, the upgrade search waits.
# A passing test clears a backoff at once, so this asks the library to test its indexers again when Prowlarr and the
# Cloudflare cache say the way there is clear. The one write is POST /indexer/testall with no body, for one library a
# client (Client._indexer_retest_write). It never lets the search go on by itself: the search's own guard decides.
INDEXER_RETEST_STATE = "indexer-retest-state.json"       # what the limits are counted from: kept over a restart
INDEXER_RETEST_REPORT = "indexer-retest.json"            # the last look, for the page
INDEXER_RETEST_SEEN_S = 600                              # backed off in two looks at least this far apart
INDEXER_RETEST_FORGET_S = 26 * 3600                      # a look older than this no longer counts as the first one
INDEXER_RETEST_EVERY_S = 3600                            # at most one test an hour, each library
INDEXER_RETEST_TRIES = 3                                 # after this many in a row that didn't help...
INDEXER_RETEST_REST_S = 24 * 3600                        # ...the library is left alone this long
INDEXER_RETEST_JUDGE_S = 60                              # an app's own warning is this slow at most to clear after a test


class _RetestJournal(_ActJournal):
    """the attempt row, written by the client right before the send. The outcome row is indexer_retest_send's own: an
    app's answer to a test quotes each indexer's address with its key, so its words are never kept"""
    def write(self, inst, method, path, body, old=None, **extra):
        if extra.get("phase") == "attempt" or extra.pop("own", False):
            super().write(inst, method, path, body, old, **extra)


def indexer_retest_off(model):
    """why no library is looked at in this run ("" when they are): the upgrade search isn't held up by indexers"""
    sw = model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {}
    if not sw.get("indexer_guard", True):
        return "the upgrade search doesn't wait for indexers (sweep.indexer_guard is off), so there is nothing to clear"
    svc = model.c.get("service")
    if isinstance(svc, dict):
        jobs = svc.get("jobs") if isinstance(svc.get("jobs"), dict) else {}
        spec = jobs.get("sweep") if isinstance(jobs.get("sweep"), dict) else {}
        if spec.get("enabled") is not True:
            return "the upgrade search is off, so no library is waiting for its indexers"
    return ""


def indexer_retest_libraries(model):
    """the Radarr and Sonarr libraries the upgrade search searches: Managed, and Read only where the owner ticked
    Upgrade search (sweep.protected_libraries)"""
    listed = sweep_protected(model)
    return [n for n, c in (model.c.get("instances") or {}).items()
            if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr") and (not model.protected(n) or n in listed)]


def bind_indexer_retest(model, cli):
    """let this client send one indexer test, and nothing else from now on. Refused for any library but those of
    indexer_retest_libraries"""
    if cli.name not in indexer_retest_libraries(model) or cli.app not in ("radarr", "sonarr"):
        die(f"BLOCKED: an indexer test on {cli.name}: the upgrade search doesn't search it")
    cli.indexer_retest = {"library": cli.name, "read_only_ticked": cli.name in sweep_protected(model)}


def _retest_num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def indexer_retest_state(path, now_ts):
    """the saved limits -> ({library: row}, a word when they couldn't be read). Unreadable: moved aside, and every
    library rests 24 hours (row "*"), since the hour and the tries can't be told any more"""
    try:
        with open(path) as fh:
            d = json.load(fh)
        libs = d["libraries"]
        if not isinstance(libs, dict) or not all(isinstance(r, dict) for r in libs.values()):
            raise ValueError("not its shape")
        for r in libs.values():
            if any(r.get(k) is not None and _retest_num(r[k]) is None for k in ("first", "seen", "sent", "rest")) or \
                    not isinstance(r.get("fails", 0), int) or isinstance(r.get("fails"), bool):
                raise ValueError("not its shape")
        return libs, ""
    except FileNotFoundError:
        return {}, ""
    except (OSError, ValueError, KeyError, TypeError):
        try:
            os.replace(path, f"{path}.unreadable-{now():%Y%m%d-%H%M%S}")
        except OSError:
            pass
        return {"*": {"rest": now_ts + INDEXER_RETEST_REST_S}}, \
            f"its own record ({INDEXER_RETEST_STATE}) couldn't be read, so no indexer is tested for 24 hours"


def indexer_retest_clock(r, now_ts):
    """a clock that was set back: a time ahead of now counts as now, so nothing is sent sooner and no rest is endless"""
    for k in ("first", "seen", "sent"):
        if r.get(k) and r[k] > now_ts:
            r[k] = now_ts
    if r.get("rest"):
        r["rest"] = min(r["rest"], now_ts + INDEXER_RETEST_REST_S)
        if r["rest"] <= now_ts:
            r["rest"] = None


def indexer_retest_look(r, held, now_ts):
    """one readable look at a library -> why it isn't tested now ("" when it may be). r, its saved row, is changed: the
    last test is judged by this look (still held up: it didn't help), and the look itself is noted"""
    if r.get("judge") and (not held or now_ts - (r.get("sent") or 0) >= INDEXER_RETEST_JUDGE_S):
        r["judge"] = False
        r["fails"] = r.get("fails", 0) + 1 if held else 0
        if r["fails"] >= INDEXER_RETEST_TRIES:
            r.update(fails=0, rest=(r.get("sent") or now_ts) + INDEXER_RETEST_REST_S)
            indexer_retest_clock(r, now_ts)
    if not held:
        r.update(first=None, seen=None)
        if not r.get("rest"):
            r["fails"] = 0
        return "not enough of its indexers are backing off to hold the search"
    if not r.get("first") or now_ts - (r.get("seen") or 0) > INDEXER_RETEST_FORGET_S:
        r["first"] = now_ts
    r["seen"] = now_ts
    if r.get("rest"):
        return f"{INDEXER_RETEST_TRIES} tests in a row didn't help: no test before {_retest_clock(r['rest'])}"
    if now_ts - r["first"] < INDEXER_RETEST_SEEN_S:
        return "seen backing off for the first time: tested if they still are 10 minutes from now"
    if r.get("sent") and now_ts - r["sent"] < INDEXER_RETEST_EVERY_S:
        return f"tested in the last hour: no test before {_retest_clock(r['sent'] + INDEXER_RETEST_EVERY_S)}"
    return ""


def _retest_clock(ts):
    t = datetime.datetime.fromtimestamp(ts)
    return f"{t:%H:%M}" if t.date() == now().date() else f"{t:%m-%d %H:%M}"


def indexer_retest_prowlarr(cli, pcli, now_ts):
    """whether Prowlarr is ready for a test of every indexer of this library -> why not, or "". Every indexer a test
    reaches must be one Prowlarr has, has on and isn't backing off: while it does, it refuses the app's test and that
    makes the app's own backoff longer. Anything that can't be read is a no"""
    if pcli is None:
        return "no Prowlarr is set, so it can't be asked"
    try:
        mine = cli.get("/indexer")
        have = {x["id"]: x for x in pcli.get("/indexer")}
        waits = pcli.get("/indexerstatus")
        if not isinstance(waits, list):
            return "Prowlarr couldn't be read (its answer isn't a list)"
        off = {x["indexerId"]: _utc(x.get("disabledTill")) for x in waits if x.get("disabledTill")}
        port = _url_port(pcli.base)[1]
        on = [x for x in mine if x.get("enableRss") or x.get("enableAutomaticSearch") or x.get("enableInteractiveSearch")]
        for x in on:
            name = _fix_name(x, "an indexer")
            url = next((str(f.get("value") or "") for f in x.get("fields") or [] if f.get("name") == "baseUrl"), "")
            u, uport = _url_port(url)
            m = re.search(r"/(\d+)/?\Z", (u.path if u else "") or "")
            if not (name.endswith("(Prowlarr)") or (port and uport == port)) or not m or int(m.group(1)) not in have:
                return f"Prowlarr doesn't have {name}"
            i = int(m.group(1))
            if have[i].get("enable") is not True:
                return f"{name} is turned off in Prowlarr"
            if i in off and (off[i] is None or off[i] > utc_from_ts(now_ts)):
                return f"Prowlarr is backing off {name} itself"
    except (Abort, Exception) as e:       # noqa: BLE001  can't tell: no test
        return f"Prowlarr couldn't be read ({short_error(e, 60)})"
    return ""


def indexer_retest_cloudflare(model):
    """why the Cloudflare cache says no, or "" (also with none set up). Its stats unread is always a no here"""
    g = cloudflare_check(model, {})
    if not g or (g["state"] == "ok" and g["summary"] is not None):
        return ""
    return "the Cloudflare cache is backing off a site" if g["summary"] is not None else \
        "the Cloudflare cache couldn't be read"


def indexer_retest_result(res, names):
    """the app's answer (each indexer's id and isValid) -> (how many passed, [names still failing]), or None when it
    isn't that list. The messages in it are never kept: they quote the indexer's address with its key"""
    if not isinstance(res, list) or not res or \
            not all(isinstance(x, dict) and isinstance(x.get("isValid"), bool) for x in res):
        return None
    return (sum(1 for x in res if x["isValid"]),
            [names.get(x.get("id")) or f"indexer {x.get('id')}" for x in res if not x["isValid"]])


def indexer_retest_words(passed, failing):
    return f"{passed} passed" + (f", {len(failing)} still failing" if failing else "")


def indexer_retest_send(model, cli, off_names, jpath, names):
    """send the one test -> {outcome: "ok", "error" or "unknown", passed, failing, words}. The client journals the attempt
    right before it sends; the outcome follows here. Never sent twice"""
    app = lib_app_name(model, cli.name)
    bind_indexer_retest(model, cli)
    cli.retry_waits, cli.timeout = [], 180
    cli.journal = _RetestJournal(jpath, "Indexer test: backing off: " + ", ".join(off_names)[:150],
                                 {"retest": {"off": off_names}})

    def done(outcome, words, passed=None, failing=(), why=""):
        cli.journal.what = "Indexers tested again: " + words
        cli.journal.extra = {"retest": {"off": off_names, "passed": passed, "failing": list(failing)}}
        cli.journal.write(cli.name, "POST", "/indexer/testall", None, phase=outcome, own=True,
                          **({"error": why} if why else {}))
        return {"outcome": outcome, "passed": passed, "failing": list(failing), "words": words}
    try:
        res = cli.post("/indexer/testall", None)
    except Abort as e:                    # a gate said no: nothing was sent
        return {"outcome": "error", "passed": None, "failing": [], "words": f"not sent: {redact(e)[:160]}"}
    except (RuntimeError, OSError) as e:
        # one that fails makes the whole answer an HTTP 400, with every indexer's result in it
        try:
            res = json.loads(e.answer) if re.search(r": HTTP 400\b", str(e)) else None
        except (AttributeError, TypeError, ValueError):
            res = None
        if indexer_retest_result(res, names) is None:
            why = short_error(e, 60) if isinstance(e, RuntimeError) else type(e).__name__
            if write_outcome(e) == "error":
                return done("error", f"{app} refused the test", why=why)
            return done("unknown", "no clear answer (it counts as a test and isn't sent again)", why=why)
    except BaseException as e:            # stopped while it waited: it may have been done
        done("unknown", "stopped before an answer", why=type(e).__name__)
        raise
    got = indexer_retest_result(res, names)
    if got is None:
        return done("unknown", "no clear answer (it counts as a test and isn't sent again)")
    return done("ok", indexer_retest_words(*got), *got)


def cmd_indexer_retest(model, args):
    """look at each library the upgrade search searches; with --apply, ask one whose indexers hold the search to test them
    again. Without --apply it only looks and reports"""
    banner(model, "indexer-retest")
    with _run_lock(state_path(model, "indexer-retest.lock")) as mine:
        if not mine:
            die("another indexer-retest is running now")
        return _indexer_retest(model, bool(getattr(args, "apply", False)), getattr(args, "only", None))


def _indexer_retest(model, send, only=None):
    now_ts = time.time()
    rep = {"at": now().isoformat(timespec="seconds"), "mode": "apply" if send else "report", "off": "", "libraries": {}}
    spath = state_path(model, INDEXER_RETEST_STATE)
    rows, damaged = indexer_retest_state(spath, now_ts)
    names = [n for n in indexer_retest_libraries(model) if (not only or n in only) and not lib_skipped(model, n)]
    known = set(model.c.get("instances") or {}) | {"*"}
    rows = {n: r for n, r in rows.items() if n in known}          # a library gone from the config: forgotten
    everyone = rows.get("*") or {}
    indexer_retest_clock(everyone, now_ts)
    if not everyone.get("rest"):
        rows.pop("*", None)
    rep["off"] = "" if names else "the upgrade search searches no Radarr or Sonarr library"
    rep["off"] = rep["off"] or indexer_retest_off(model)
    tested = failed = held = 0
    if rep["off"]:
        for r in rows.values():                                    # not looked at: a look before this one counts no more
            r.update(first=None, seen=None)
        names = []
    clients = connect(model) if names else {}
    sw = model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {}
    pcli = pwhy = None

    def save():
        write_json_atomic(spath, {"libraries": rows})

    for n in names:
        now_ts = time.time()
        r = rows.setdefault(n, {})
        indexer_retest_clock(r, now_ts)
        out = rep["libraries"][n] = {"state": "held", "words": "", "off": [], "all": 0}
        if n not in clients:
            r.update(first=None, seen=None)
            out["words"] = "it couldn't be reached"
            continue
        cli = clients[n][0]
        cli.retry_waits, cli.timeout = [], 60
        o = indexers_off(n, cli)
        try:
            hold = not o["error"] and indexers_hold(o, sw.get("indexer_backoff_share", 0.5))
            off_names = [_fix_name(x, x.get("id")) for x in o["off"]]
            byid = {x.get("id"): _fix_name(x, x.get("id")) for x in o["all"]}
        except (AttributeError, TypeError) as e:
            o["error"] = type(e).__name__
        if o["error"]:
            r.update(first=None, seen=None)
            out["words"] = f"its indexers couldn't be read ({short_error(o['error'], 60)})"
            continue
        out.update(off=off_names, all=len(o["all"]))
        why = indexer_retest_look(r, hold, now_ts)
        if not hold:
            out.update(state="calm", words=why)
            continue
        held += 1
        if not why and everyone.get("rest"):
            why = damaged or f"its own record was damaged: no test before {_retest_clock(everyone['rest'])}"
        if why:
            out.update(state="wait", words=why)
            continue
        if pcli is None and pwhy is None:
            try:                             # static: Prowlarr comes only from the prowlarr block
                pcli, pwhy = prowlarr_client(model, {} if con_method(model) == "static" else discover(model))
                if pcli is None and not (model.c.get("prowlarr") or {}).get("url"):
                    pwhy = "no Prowlarr is set, so it can't be asked"
                elif pcli is not None:
                    pcli.retry_waits = []
            except (Abort, Exception) as e:  # noqa: BLE001
                pwhy = f"Prowlarr couldn't be found ({short_error(e, 60)})"
        why = (REPORT_ONLY_WORDS if REPORT_ONLY["on"] else "") or cli.write_block or \
            cli.blocked_paths.get("/indexer/testall") or \
            (pwhy if pcli is None else indexer_retest_prowlarr(cli, pcli, now_ts)) or indexer_retest_cloudflare(model)
        if why:
            out["words"] = redact(why)[:240]
            continue
        if not send:
            out.update(state="would", words="ready: it would be asked to test its indexers again now")
            continue
        r.update(sent=time.time(), judge=True, result={"at": now().isoformat(timespec="seconds"), "outcome": "unknown",
                                                       "passed": None, "failing": [], "words": "no clear answer"})
        try:                                 # counted before it is sent: a stop or a crash never makes a second one
            save()
        except OSError as e:
            out["words"] = f"not sent: its own record can't be saved ({type(e).__name__})"
            r.update(judge=False)
            r.pop("result")
            continue
        try:
            byid.update({x.get("id"): _fix_name(x, x.get("id")) for x in cli.get("/indexer") or []})
        except Exception:                    # noqa: BLE001  only their names for the words
            pass
        res = indexer_retest_send(model, cli, off_names, state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl"), byid)
        r["result"].update(res)
        tested, failed = tested + 1, failed + (res["outcome"] == "error")
        out.update(state="tested", words=res["words"])
        save()
    save()
    for n, out in rep["libraries"].items():
        out["last"] = rows.get(n, {}).get("result")
        print(f"  {n}: " + (f"{len(out['off'])} of {out['all']} indexers backing off: " if out["off"] else "")
              + (f"TESTED: {out['words']}" if out["state"] == "tested" else out["words"]))
    if damaged:
        print(f"  WARNING: {damaged}")
    if rep["off"]:
        print(f"  {rep['off']}")
    try:
        write_json_atomic(state_path(model, INDEXER_RETEST_REPORT), rep)
    except OSError as e:
        print(f"  WARNING: could not write {INDEXER_RETEST_REPORT}: {e}")
    print("INDEXER TEST: " + (f"{tested} {'library' if tested == 1 else 'libraries'} tested again; " if tested else "")
          + (f"{held} {'library' if held == 1 else 'libraries'} with enough indexers backing off to hold the search"
             if held else "no library's search is held up by indexers")
          + ("" if send else ". Only a report: nothing was sent") + ".")
    return 1 if failed else 0
