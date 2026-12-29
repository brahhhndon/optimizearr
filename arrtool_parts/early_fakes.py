# arrtool_parts/early_fakes.py: early-fakes (1.3.0), episodes that were grabbed or imported before they air and are proven
# fakes. The rule, the proof and every limit: docs/write-gates.md, "Fake episodes". Never movies.
#
# Part of arrtool: arrtool.py runs this file into its own namespace, after the parts before it in PARTS, so every name
# here is arrtool.<name>. See "the rest of arrtool" in arrtool.py. The proof itself is in queue_clean.py, which uses it too.
EARLY_FAKES_STATE = "early-fakes-state.json"           # what was seen and removed: the limits are counted from it
EARLY_FAKES_REPORT = "early-fakes.json"                # the last look, for the page
EARLY_FAKES_DAYS = 7                                   # imports of this many days are looked at
EARLY_FAKES_GRAB_DAYS = 14                             # their grabs may be older
EARLY_FAKES_APART_S = 25 * 60                          # proven in two looks at least this far apart (it runs every 30 minutes)
EARLY_FAKES_FORGET_S = 26 * 3600                       # a look older than this no longer counts as the first one
EARLY_FAKES_DAY_MAX = 2                                # by itself: in 24 hours, all libraries together...
EARLY_FAKES_EPISODE_MAX = 2                            # ...and for one episode, ever
EARLY_FAKES_SEARCH_AFTER_S = 3 * 3600                  # the one search: this long after the episode airs...
EARLY_FAKES_SEARCH_UNTIL_S = 7 * 86400                 # ...and no later than this
REMOVE_FAKE_ACTIONS = ("remove-fake",)                 # To fix's Remove this fake…: one file a press, a danger confirm
REMOVE_FAKE_UNDERSTOOD = "I understand this file is deleted from the library"
EARLY_FAKES_BUSY = "early-fakes is running now: nothing was deleted. Try again in a minute"


def early_fakes_state(model):
    """-> (state, why it can't be trusted or ""). {"seen": {key: when first proven}, "removed": [row]}. Never taken as
    empty when it can't be read; one that is gone is made again from the last report"""
    path = state_path(model, EARLY_FAKES_STATE)
    try:
        with open(path) as fh:
            d = json.load(fh)
    except FileNotFoundError:
        try:
            with open(state_path(model, EARLY_FAKES_REPORT)) as fh:
                d = {"seen": {}, "removed": json.load(fh)["removed"]}
        except FileNotFoundError:
            return {"seen": {}, "removed": []}, ""
        except (OSError, ValueError, KeyError, TypeError):
            return {"seen": {}, "removed": []}, f"{EARLY_FAKES_STATE} is gone, and the last report can't be read"
    except (OSError, ValueError) as e:
        return {"seen": {}, "removed": []}, f"{EARLY_FAKES_STATE} can't be read ({type(e).__name__})"
    seen, gone = (d.get("seen"), d.get("removed")) if isinstance(d, dict) else (None, None)
    if not isinstance(seen, dict) or not isinstance(gone, list) or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in seen.values()) or not all(
            isinstance(x, dict) and isinstance(x.get("at"), (int, float)) and _plain_int(x.get("episode")) and
            _fake_bytes(x.get("size")) and isinstance(x.get("library"), str) for x in gone):
        return {"seen": {}, "removed": []}, f"{EARLY_FAKES_STATE} doesn't hold what it should"
    return {"seen": seen, "removed": gone}, ""


def early_fakes_save(model, state):
    write_json_atomic(state_path(model, EARLY_FAKES_STATE), state)


def _fake_media_words(f):
    """what the file is, as Sonarr measured it: "1280x720 x265, 36:05 long", or "" """
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    a = " ".join(str(mi.get(k) or "").strip()[:20] for k in ("resolution", "videoCodec")).strip()
    b = str(mi.get("runTime") or "").strip()[:12]
    return ", ".join(x for x in (a, b and f"{b} long") if x)


def early_fakes_look(cli, now_ts):
    """one Sonarr's episodes that were imported early and may be fakes, read now. verdict "certain" has the whole proof;
    "suspected" only a name that fits nothing (early_import). Raises when Sonarr's history can't be read; an episode or a
    file that can't be read is left out"""
    since = lambda d: utc_from_ts(now_ts - d * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    recs = [x for x in history_since(cli, since(EARLY_FAKES_GRAB_DAYS), ["grabbed", "downloadFolderImported"],
                                     "&includeSeries=true&includeEpisode=true") if isinstance(x, dict)]
    came = [x for x in recs if x.get("eventType") in ("downloadFolderImported", 3) and _plain_int(x.get("episodeId"))]
    newest = {}
    for x in came:
        if str(x.get("date") or "") > str((newest.get(x["episodeId"]) or {}).get("date") or ""):
            newest[x["episodeId"]] = x
    cache, out = {}, []
    for x in newest.values():
        try:
            row = _early_fake_row(cli, x, recs, came, now_ts, since(EARLY_FAKES_DAYS), cache)
        except Exception as e:                   # noqa: BLE001  one that can't be read is never called a fake
            print(f"  {cli.name}: one early import couldn't be judged ({type(e).__name__})")
            continue
        if row:
            out.append(row)
    return sorted(out, key=lambda r: (r["verdict"] != "certain", r["title"], r["code"]))


def _early_fake_row(cli, x, recs, came, now_ts, since, cache):
    """one import's row, or None: not early, aired by now, no longer the file there, or no sign"""
    ep = x.get("episode") if isinstance(x.get("episode"), dict) else {}
    data = x.get("data") if isinstance(x.get("data"), dict) else {}
    at, air, dl = parse_utc(x.get("date")), parse_utc(ep.get("airDateUtc")), str(x.get("downloadId") or "").upper()
    if not at or not air or str(x.get("date")) < since or air <= now_ts or air - at <= EARLY_FAKE_HOURS * 3600:
        return None
    live = cli.get(f"/episode/{x['episodeId']}")
    air = parse_utc(live.get("airDateUtc")) if live.get("id") == x["episodeId"] and live.get("seriesId") == x.get("seriesId") else None
    fid = live.get("episodeFileId")
    if not air or air <= now_ts or air - at <= EARLY_FAKE_HOURS * 3600 or not _plain_int(fid) or fid <= 0:
        return None
    f = cli.get(f"/episodefile/{fid}")
    size, sent = _fake_bytes(f.get("size")), _fake_bytes(data.get("size"))
    if f.get("id") != fid or f.get("seriesId") != x.get("seriesId") or not size:
        return None
    # the file there now is the one this import brought: by the id history gives it, else by its size
    told = str(data.get("fileId") or "")
    if (told and told != str(fid)) or (sent and sent != size) or not (told or sent):
        return None
    series = x.get("series") if isinstance(x.get("series"), dict) else {}
    name = re.split(r"[\\/]", str(data.get("droppedPath") or ""))[-1]
    own = [r for r in recs if dl and str(r.get("downloadId") or "").upper() == dl]
    grab = early_grab(own, dl, x["episodeId"]) if dl else None
    loose = next((str(r.get("sourceTitle") or "") for r in own if r.get("eventType") in ("grabbed", 1)), "")
    whole = grab is not None and sum(1 for r in came if str(r.get("downloadId") or "").upper() == dl) == 1 and \
        [e.get("id") for e in get_list(cli, f"/episode?episodeFileId={fid}")] == [x["episodeId"]]
    sign = why = ""
    if whole:
        why = early_fake_short(size, grab["size"])
        sign = "A" if why else ""
        if not why:
            why = early_fake_twin(early_fake_refs(cli, now_ts, cache), size, x["seriesId"], x["episodeId"], dl, str(x["date"]),
                                  bool(name) and name_fits(name, grab["release"], series, [live]) == "unrelated")
            sign = "B" if why else ""
    odd = early_import(dict(x, episode=live), loose)
    if not sign and not odd:
        return None
    base = os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200]
    return {"instance": cli.name, "item": x["seriesId"], "episodeId": x["episodeId"], "file": fid, "fname": base,
            "came_as": name[:200], "title": str(series.get("title") or "?")[:200],
            "code": f"S{_int0(live.get('seasonNumber')):02d}E{_int0(live.get('episodeNumber')):02d}",
            "size": size, "said": grab["size"] if grab else None, "at": str(x["date"])[:19], "airs": str(live["airDateUtc"])[:19],
            "days": round((air - at) / 86400, 1), "release": (grab["release"] if grab else loose)[:300],
            "verdict": "certain" if sign else "suspected", "sign": sign, "why": why, "odd_name": bool(odd),
            "media": _fake_media_words(f), "grab": grab["id"] if grab else None}


def _early_fake_keep(model, cli, n, series):
    """is this title one the owner keeps (its Keep list, or its profile's name)?"""
    names = {p.get("id"): p.get("name") for p in get_list(cli, "/qualityprofile")}
    pname = names.get(series.get("qualityProfileId"))
    if not pname:
        raise RuntimeError("its quality profile isn't known")
    return variant_of(pname) == "Keep" or resolve_overlay(model, n, [series])[0].get(series.get("id")) == "Keep"


def early_fake_plan(model, cli, n, row, auto):
    """everything asked again right before the delete -> {"refused": why not, "" when it may go, "recycle", "recycle_days",
    "grab" (its history id, None: nothing is blocklisted), "not_blocked" (why), "redownload" (Sonarr searches at once: True,
    False or None when unknown), "path"}. auto: by itself, so with no Recycle Bin, no grab or a title you keep it is refused"""
    out = {"refused": "", "recycle": "", "recycle_days": None, "grab": None, "not_blocked": "", "redownload": None, "path": None}

    def no(why):
        return dict(out, refused=why)
    if model.protected(n):
        return no(f"{n} is a Read only library: its files are not removed from here.")
    if auto and row["verdict"] != "certain":
        return no("It is only suspected.")
    try:
        f = cli.get(f"/episodefile/{row['file']}")
        eps = get_list(cli, f"/episode?episodeFileId={row['file']}")
        it = cli.get(f"/series/{row['item']}")
        if f.get("id") != row["file"] or f.get("seriesId") != row["item"] or _fake_bytes(f.get("size")) != row["size"] or \
                it.get("id") != row["item"]:
            return no("The file isn't the one that was looked at any more.")
        air = parse_utc(eps[0].get("airDateUtc")) if [e.get("id") for e in eps] == [row["episodeId"]] else None
        if not air or air <= time.time():
            return no("The episode has aired by now, or the file isn't this one episode's any more.")
        mm = cli.get("/config/mediamanagement")
        if not isinstance(mm, dict) or "recycleBin" not in mm:
            return no("Sonarr didn't say whether it has a Recycle Bin.")
        out.update(recycle=str(mm.get("recycleBin") or "").strip()[:300], path=_arr_file_path(it, f),
                   recycle_days=mm["recycleBinCleanupDays"] if _plain_int(mm.get("recycleBinCleanupDays")) else None)
        if not out["path"]:
            return no("Sonarr gives no path for the file.")
        if auto and not out["recycle"]:
            return no("Sonarr has no Recycle Bin set, so nothing is removed by itself.")
        if auto and _early_fake_keep(model, cli, n, it):
            return no("The title is on your Keep list.")
        bl = blocklist_release_check(cli, "sonarr", row["item"], f)
        if bl["ok"] and (row["grab"] is None or bl["history_id"] == row["grab"]):
            out["grab"] = bl["history_id"]
            dc = _safe_get(cli, "/config/downloadclient", None)
            out["redownload"] = dc.get("autoRedownloadFailed") if isinstance(dc, dict) and isinstance(
                dc.get("autoRedownloadFailed"), bool) else None
        else:
            out["not_blocked"] = bl["why"] or "its grab isn't clear in Sonarr's history"
            if auto:
                return no(f"Its release can't be blocklisted: {out['not_blocked']}.")
        why = file_delete_check(model, cli, n, "sonarr", dict(it, id=row["item"]), f)["refused"]
    except Exception as e:                       # noqa: BLE001  anything not read: nothing goes
        return no(f"Something couldn't be read just now ({redact(str(e))[:120] or type(e).__name__}).")
    return dict(out, refused=why)


def early_fake_send(model, cli, n, row, plan, state, by):
    """the delete, then the failed mark, each once -> (outcome of the delete: "ok", "error" or "unknown"; what happened to
    the release, in words). The state holds the removal before anything is sent"""
    report_only_gate(f"DELETE /episodefile/{row['file']} on {n}")
    mark = {"at": time.time(), "library": n, "series": row["item"], "episode": row["episodeId"], "size": row["size"],
            "title": row["title"], "code": row["code"], "file": row["fname"], "airs": parse_utc(row["airs"]), "why": row["why"],
            "by": by, "outcome": "unknown", "search": ""}
    state["removed"].append(mark)
    early_fakes_save(model, state)               # raises when it can't be saved: then nothing is sent
    facts = {"fake": {k: row[k] for k in ("episodeId", "file", "fname", "size", "said", "airs", "sign", "grab")}, "by": by}
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    label = f"{row['title']} {row['code']}"
    dpath, bpath = f"/episodefile/{row['file']}", f"/history/failed/{plan['grab']}" if plan["grab"] else None
    was, _ActJournal.current_item = _ActJournal.current_item, row["item"]
    held = (cli.safe_actions, cli.retry_waits, cli.journal)
    try:
        cli.safe_actions, cli.retry_waits = True, []
        cli.early_fake = {"delete": dpath, "failed": bpath, "step": 0}
        cli.journal = _ActJournal(jpath, f"Fake episode, step 1 of 2 (delete the file): {label}: {row['fname']}", facts)
        try:
            cli.delete(dpath)
            mark["outcome"] = "ok"
        except (RuntimeError, OSError, http.client.HTTPException) as e:
            mark["outcome"] = write_outcome(e)
            return mark["outcome"], redact(str(e))[:160]
        if not bpath:
            return "ok", f"its release wasn't blocklisted ({plan['not_blocked']})"
        cli.journal = _ActJournal(jpath, f"Fake episode, step 2 of 2 (blocklist its release): {label}", facts)
        try:
            cli.post(bpath, None)
        except (RuntimeError, OSError, http.client.HTTPException) as e:
            return "ok", ("Sonarr didn't answer clearly when its release was blocklisted: look at its Blocklist"
                          if write_outcome(e) == "unknown" else
                          f"its release could not be blocklisted ({redact(str(e))[:120]})")
        return "ok", "its release is blocklisted"
    finally:
        cli.early_fake = {}                      # used up: this client may send nothing more
        cli.safe_actions, cli.retry_waits, cli.journal = held
        _ActJournal.current_item = was
        early_fakes_save(model, state)


def early_fake_bin_words(plan):
    if not plan["recycle"]:
        return "Sonarr has no Recycle Bin, so the file is gone for good"
    d = plan["recycle_days"]
    return "The file is in Sonarr's Recycle Bin" + (f" for {d} day{'' if d == 1 else 's'}" if d else "")


def early_fake_search_words(plan):
    """whether Sonarr looks for the episode at once: it does so by itself, and its API can't say no"""
    if not plan["grab"]:
        return ""
    return {True: "Sonarr's Redownload Failed is on, so it searches for the episode again at once",
            False: "It is searched for once it has aired"}.get(
        plan["redownload"], "Sonarr may search for the episode again at once (its Redownload Failed)")


def act_remove_fake(model, args, out):
    """To fix's Remove this fake…: one imported episode file that early-fakes still finds now, proven or suspected. --preview
    only reads (the confirm page)"""
    n, preview = args.instance, bool(getattr(args, "preview", False))
    cfg = model.inst(n) if n else None
    if not cfg or cfg.get("app") != "sonarr":
        die(f"{n}: not a Sonarr library in the config")
    if model.protected(n):
        die(f"{n} is a Read only library: its files are not removed from here. Nothing was deleted")
    if not _plain_int(args.item) or not _plain_int(args.file) or not getattr(args, "fname", None):
        die("--item, --file and --fname: Sonarr's ids for the show and the file, and the file's name")
    if not preview and not getattr(args, "understood", False):
        die(f"tick \"{REMOVE_FAKE_UNDERSTOOD}\" first: nothing was deleted")
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n} could not be read: nothing was deleted")
    cli = found[n][0]
    try:
        rows = early_fakes_look(cli, time.time())
    except (RuntimeError, OSError, http.client.HTTPException) as e:
        die(f"{n}'s history could not be read ({redact(str(e))[:120]}): nothing was deleted")
    row = next((r for r in rows if r["item"] == args.item and r["file"] == args.file and r["fname"] == args.fname), None)
    if not row:
        die("that file isn't one of the early episodes found now: it was replaced, it has aired, or something couldn't be read. "
            "Nothing was deleted")
    if preview:
        plan = early_fake_plan(model, cli, n, row, False)
        freed = space_freed(model, [plan["path"]]) if plan["path"] else {"unknown": "Sonarr gave no path for it"}
        return out(ok=True, preview=dict({k: row[k] for k in ("title", "code", "fname", "size", "said", "days", "airs", "verdict",
                                                             "why", "release", "media")},
                                         refused=plan["refused"] or None, recycle=plan["recycle"], recycle_days=plan["recycle_days"],
                                         blocks=bool(plan["grab"]), not_blocked=plan["not_blocked"], redownload=plan["redownload"],
                                         freed_words=space_freed_words(freed, plan["recycle"] or None)))
    with _run_lock(state_path(model, "early-fakes.lock"), wait=30) as mine:       # first this one, then the delete's: as the job
        if not mine:
            die(EARLY_FAKES_BUSY)
        with delete_lock(model):
            state, bad = early_fakes_state(model)
            if bad:
                die(f"{bad}: nothing was deleted")
            plan = early_fake_plan(model, cli, n, row, False)
            if plan["refused"]:
                die(f"{plan['refused']} Nothing was deleted")
            got, words = early_fake_send(model, cli, n, row, plan, state, "button")
        rep = read_json_quiet(state_path(model, EARLY_FAKES_REPORT))
        if got != "error" and isinstance(rep, dict) and isinstance(rep.get("rows"), list):       # its row goes now, not at the next look
            rep["rows"] = [r for r in rep["rows"] if not (isinstance(r, dict) and r.get("instance") == n and r.get("file") == row["file"])]
            write_json_atomic(state_path(model, EARLY_FAKES_REPORT), dict(rep, removed=state["removed"]))
    label = f"{row['title']} {row['code']}"
    if got == "error":
        return out(ok=False, message=f"{n}: {label} was not deleted: {words}")
    if got == "unknown":
        return out(ok=False, message=maybe_done_words("Sonarr", words, f"the delete of {label}"))
    return out(ok=True, message=". ".join(x for x in (f"{n}: deleted {row['fname']} of {label}; {words}", early_fake_bin_words(plan),
                                                      early_fake_search_words(plan)) if x) + ".")


def _early_fakes_queue(model, names, args):
    """part 1: is a new grab a proven fake? Only when one is there: queue cleaning's own run, limited to those -> how many
    were (or would be) removed"""
    now_ts, some = time.time(), []
    clients = connect(model, only=names)
    for n, (cli, _app, _v) in clients.items():
        by_dl, cache = collections.defaultdict(list), {}
        try:
            for r in queue_read(cli, "sonarr", "&includeEpisode=true")["records"]:
                by_dl[r.get("downloadId")].append(r)
            if any(early_queue_proof(cli, rs, None, now_ts, cache) for rs in by_dl.values()
                   if str(rs[0].get("protocol") or "").lower() == "torrent"):
                some.append(n)
        except (RuntimeError, OSError, http.client.HTTPException, AttributeError, TypeError) as e:
            print(f"  {n}: its queue wasn't read ({redact(str(e))[:120]})")
    if not some:
        return 0
    with _run_lock(state_path(model, "queue-clean.lock"), wait=20) as mine:
        if not mine:
            print("  queue cleaning is running now: it removes a proven fake itself")
            return 0
        rows = _cmd_queue_clean(model, argparse.Namespace(only=some, apply=bool(getattr(args, "apply_queue", False)), grabs=True))
    return sum(1 for r in rows if r.get("removed") or not getattr(args, "apply_queue", False))


def _early_fakes_searches(model, clients, state, send):
    """the one search for an episode a removal took out, once it has aired. Marked before it is sent, so never sent twice"""
    t, sent = time.time(), 0
    for x in state["removed"]:
        air = x.get("airs")
        if x.get("search") or x.get("outcome") == "error" or not isinstance(air, (int, float)) or \
                t < air + EARLY_FAKES_SEARCH_AFTER_S:
            continue
        if t > air + EARLY_FAKES_SEARCH_UNTIL_S:
            x["search"] = "too late"
            continue
        if x["library"] not in clients or model.protected(x["library"]):
            continue
        cli = clients[x["library"]][0]
        try:
            ep = cli.get(f"/episode/{x['episode']}")
            if ep.get("id") != x["episode"] or ep.get("seriesId") != x.get("series") or not isinstance(ep.get("hasFile"), bool) \
                    or not isinstance(ep.get("monitored"), bool):
                raise RuntimeError("its answer isn't that episode")
            air = parse_utc(ep.get("airDateUtc"))
            if air and t < air + EARLY_FAKES_SEARCH_AFTER_S:
                x["airs"] = air                  # it was moved: later
                continue
        except (RuntimeError, OSError, http.client.HTTPException, AttributeError) as e:
            print(f"  {x['library']}: {x.get('title')} {x.get('code')} wasn't read ({redact(str(e))[:100]}): asked again later")
            continue
        if ep["hasFile"] or not ep["monitored"]:
            x["search"] = "has a file" if ep["hasFile"] else "not monitored"
            continue
        if not send:
            print(f"  would search for {x.get('title')} {x.get('code')}: it has aired")
            continue
        x["search"] = "sent"
        early_fakes_save(model, state)
        held = (cli.safe_actions, cli.retry_waits, cli.journal)
        cli.safe_actions, cli.retry_waits, cli.early_fake = True, [], None
        cli.journal = _ActJournal(state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl"),
                                  f"Search: {x.get('title')} {x.get('code')} (a fake was removed, it has aired now)")
        try:
            cli.post("/command", {"name": "EpisodeSearch", "episodeIds": [x["episode"]]})
            sent += 1
            print(f"  searched for {x.get('title')} {x.get('code')}: it has aired")
        except (RuntimeError, OSError, http.client.HTTPException) as e:
            x["search"] = write_outcome(e)
            print(f"  the search for {x.get('title')} {x.get('code')} was not clearly started ({redact(str(e))[:100]})")
        finally:
            cli.safe_actions, cli.retry_waits, cli.journal = held
    return sent


def _early_fakes_remove(model, clients, sure, state, cfg):
    """part 2, with its switch on: the limits, then each file asked again -> how many went"""
    t, gone, libs = time.time(), 0, set()
    if len(sure) > EARLY_FAKES_DAY_MAX:
        print(f"FAKES HELD: {len(sure)} imported episodes look like fakes at once, more than {EARLY_FAKES_DAY_MAX}. Nothing was "
              "removed. Look at them on To fix.")
        return 0
    if cfg.get("quiet_hours") and in_quiet_hours(cfg["quiet_hours"]):
        print(f"  nothing is removed in your quiet hours ({cfg['quiet_hours']})")
        return 0
    for row in sure:
        n, label = row["instance"], f"{row['title']} {row['code']}"
        first = state["seen"].get(f"{n}|{row['file']}|{row['size']}", t)
        past = [x for x in state["removed"] if x["library"] == n and x["episode"] == row["episodeId"]]
        why = ("" if t - first >= EARLY_FAKES_APART_S else "it goes at a later look, if it is still proven then")
        same = [x for x in past if x["size"] == row["size"]]
        why = why or ("this episode's file of this size was removed before: someone put it back"
                      if any(x.get("outcome") == "ok" for x in same) else
                      "its delete was tried before and Sonarr didn't confirm it: it isn't tried again" if same else
                      f"{EARLY_FAKES_EPISODE_MAX} fakes of this episode were removed already"
                      if len(past) >= EARLY_FAKES_EPISODE_MAX else
                      "one a library in a run" if n in libs else
                      f"{EARLY_FAKES_DAY_MAX} were removed in the last 24 hours"
                      if sum(1 for x in state["removed"] if x.get("by") == "auto" and t - x["at"] < 86400) >= EARLY_FAKES_DAY_MAX
                      else "")
        if not why:
            with delete_lock(model):
                cli = clients[n][0]
                plan = early_fake_plan(model, cli, n, row, True)
                why = plan["refused"]
                if not why:
                    libs.add(n)
                    got, words = early_fake_send(model, cli, n, row, plan, state, "auto")
                    said = f"{label} in {n}: {row['why']}, {row['days']:g} days before it airs"
                    if got == "ok":
                        gone += 1
                        print("FAKE REMOVED: " + ". ".join(x for x in (said, f"File {row['fname']}; {words}", early_fake_bin_words(
                            plan), early_fake_search_words(plan)) if x) + ".")
                    elif got == "unknown":
                        print(f"FAKE REMOVED: {said}. Sonarr didn't answer clearly, so the file may or may not be deleted: look "
                              "there. It isn't tried again.")
                    else:
                        why = f"Sonarr refused the delete ({words})"
        if why:
            row["held"] = why
            print(f"  {label}: not removed: {why}")
    return gone


def cmd_early_fakes(model, args):
    """look for fake episodes, before the import and after it. It only reads, but for --apply-queue (queue cleaning's own
    removal of a proven one), --apply (its switch must be on) and --search (once an episode it removed has aired)"""
    banner(model, "early-fakes")
    cfg = queue_clean_settings(model)
    auto = bool(getattr(args, "apply", False))
    if REPORT_ONLY["on"]:
        auto = args.apply = args.apply_queue = args.search = False
    if auto and cfg["remove_imported_fakes"] is not True:
        die("REFUSED: --apply: removing imported fakes is off (queue_clean.remove_imported_fakes, on Settings → Rules). Nothing "
            "was removed. Without --apply it only reports")
    names = [n for n, c in (model.c.get("instances") or {}).items() if isinstance(c, dict) and c.get("app") == "sonarr" and
             (not args.only or n in args.only) and not lib_skipped(model, n)]
    rep = {"at": now().isoformat(timespec="seconds"), "applied": auto, "rows": [], "unread": [], "held": "", "removed": []}
    with _run_lock(state_path(model, "early-fakes.lock")) as mine:
        if not mine:
            die("another early-fakes is running now")
        queued = _early_fakes_queue(model, names, args) if names else 0
        state, bad = early_fakes_state(model)
        clients = connect(model, only=names) if names else {}
        rep["unread"] = sorted(set(names) - set(clients))
        for n, (cli, _app, _v) in clients.items():
            try:
                rep["rows"] += early_fakes_look(cli, time.time())
            except (RuntimeError, OSError, http.client.HTTPException) as e:
                rep["unread"].append(n)
                print(f"  {n}: not read ({redact(str(e))[:120]})")
        for r in rep["rows"]:
            print(f"  {r['verdict'].upper()} {r['instance']}: {r['title']} {r['code']}, {r['days']:g} days early: "
                  f"{r['why'] or 'its name fits nothing'}")
        gone = sent = 0
        if bad:
            rep["held"] = bad
            print(f"  nothing is removed or searched: {bad}. Move that file away, and it is made again from the last report")
            last = read_json_quiet(state_path(model, EARLY_FAKES_REPORT))
            rep["removed"] = (last.get("removed") if isinstance(last, dict) else None) or []
        else:
            t, sure = time.time(), [r for r in rep["rows"] if r["verdict"] == "certain"]
            keys = {f"{r['instance']}|{r['file']}|{r['size']}" for r in sure}
            state["seen"] = dict({k: v for k, v in state["seen"].items() if k in keys and t - EARLY_FAKES_FORGET_S < v <= t},
                                 **{k: t for k in keys if not t - EARLY_FAKES_FORGET_S < state["seen"].get(k, 0) <= t})
            early_fakes_save(model, state)
            if auto:
                gone = _early_fakes_remove(model, clients, sure, state, cfg)
            sent = _early_fakes_searches(model, clients, state, bool(getattr(args, "search", False)))
            early_fakes_save(model, state)
            rep["removed"] = state["removed"]
        write_json_atomic(state_path(model, EARLY_FAKES_REPORT), rep)
    sure = sum(1 for r in rep["rows"] if r["verdict"] == "certain")
    print(f"EARLY FAKES: {queued} new grab(s) {'removed' if getattr(args, 'apply_queue', False) else 'would be removed'}, "
          f"{sure} imported for certain, {len(rep['rows']) - sure} suspected, {gone} removed, {sent} searched"
          + (f"; not read: {', '.join(sorted(set(rep['unread'])))}" if rep["unread"] else ""))
    return 0
