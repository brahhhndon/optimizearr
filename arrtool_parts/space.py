# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= 1.2.0: Free up space (Storage → Free up space)
# uhd_unplayed is watch-audit's list of 4K copies nobody played while an HD copy stays. space_steps adds up, from
# the reports that are there, what each way to free space can give back, surest first, a file never counted twice.
# Both only read and only list: nothing here deletes, moves, searches or stages anything.
SPACE_STEPS = ("bins", "quarantine", "copies", "torrents", "twice", "leaving", "uhd", "x264")
SPACE_OLD_DAYS = 8                       # a weekly report and a day: an older one is said and adds nothing
# why a 4K copy with an HD copy isn't on the list
UHD_KEPT = ("played", "new", "one_file", "episodes", "unread", "poor", "unmatched")
# a release name that says its picture is no HD copy, whatever quality the app gave it
UHD_POOR_RX = re.compile(r"(?<![a-z0-9])(?:(?:hd|web|dvd|hq)?cam(?:[ ._-]?rip)?|(?:hd|hq)?ts(?:rip)?|telesync|(?:hd)?tc|telecine|"
                         r"(?:dvd|bd|web|hd)?scr|(?:dvd|bd|web)?[ ._-]?screener|workprint|r5)(?![a-z0-9])", re.I)


def _uhd_names(it):
    """the names a title may have in the play history: its own, the original one and every other title the app knows"""
    more = it.get("alternateTitles")
    return [x for x in dict.fromkeys([it.get("title"), it.get("originalTitle")] + [
        a.get("title") for a in (more if isinstance(more, list) else []) if isinstance(a, dict)])
        if isinstance(x, str) and x.strip()]


def _uhd_last_play(stats, app, its, rows=()):
    """the last play of any of these records of one title, under any of its names or by its items in the media servers
    (rows: server_plays'); 0: none known. The history knows titles, not files, so a play of the HD copy counts for the
    4K copy too"""
    return max([_num((_watch_seen(stats, app, x, it.get("year"), rows) or {}).get("last")) or 0
                for it in its for x in _uhd_names(it)] or [0])


def _uhd_unmatched(plays, rows, cut):
    """aren't a title's plays known for the whole window? rows: its items in the media servers; every server that was read
    (plays: server_plays') must have it, or its plays there may be under another name. An item a server has had for a
    shorter time only (a rebuilt library) may have its older plays under another id"""
    return _plays_unknown(rows) or not set(plays["servers"]) <= {r["srv"] for r in rows} or not any((r.get("added") or cut) < cut for r in rows)


def uhd_unplayed(model, clients, stats, days, now_ts=None, since=None, who="Tautulli's watch history starts", plays=None):
    """the 4K copies with no play of either copy in watch_audit.unwatched_days, where the HD copy holds everything the
    4K copy does -> {"window_days", "since": the day the known history starts, "why": why there is no list ("" when
    there is one), "young": is it only that the history is too short, "titles": [...], "kept": {UHD_KEPT: how many},
    "not_read": [libraries]}. days: how far back stats go. since, who, plays: as watch_audit's. Reads titles and files
    only (GET); any doubt leaves a title out."""
    now_ts = now_ts or time.time()
    window, insts = float(watch_audit_conf(model)["unwatched_days"]), model.c.get("instances") or {}
    out = {"window_days": window, "since": None, "why": "", "young": False, "titles": [], "kept": {}, "not_read": []}
    plays = plays or {"titles": {}, "servers": [], "why": "", "names": "no media server was asked for its titles"}
    out["why"] = "no watch history" if since is None else plays["why"] or plays["names"]
    if not out["why"]:
        out["why"] = history_too_young(since, window, now_ts, who)
        out["young"] = bool(out["why"])
    if out["why"]:
        return out
    out["not_read"] = sorted(n for n, i in insts.items() if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr")
                             and not i.get("archived") and n not in clients)
    out["since"] = utc_from_ts(max(since, now_ts - days * 86400)).strftime("%Y-%m-%d")
    cut, kept = now_ts - window * 86400, collections.Counter()
    for app in ("radarr", "sonarr"):
        idk, by, per = WATCH_ID[app], collections.defaultdict(dict), {}
        for n, (cli, a, _v) in sorted(clients.items()):
            if a != app:
                continue
            try:
                items = cli.get("/movie" if app == "radarr" else "/series") or []
            except Exception:                    # noqa: BLE001  one library's failed read is said, never a stop
                out["not_read"].append(n)
                continue
            per[n] = {"app": app, "files": [], "error": None}
            for it in items:
                if isinstance(it, dict) and _plain_int(it.get(idk)) and it[idk] > 0 and _has_copy(app, it):
                    by[it[idk]][n] = it
        files = {}
        for k, its in by.items():
            if len(its) != 2:                    # exactly two libraries, as storage_4k_pairs
                continue
            seen = plays["titles"].get((app, k)) or []
            no = "played" if _uhd_last_play(stats, app, its.values(), seen) >= cut else \
                "unmatched" if _uhd_unmatched(plays, seen, cut) else ""
            if app == "sonarr" and no:
                # both libraries' files aren't read for a series that stays off; only a name match says it is a 4K pair
                if any(is_4k(n, model) for n in its):
                    kept[no] += 1
                continue
            try:
                got = {n: [it["movieFile"]] if app == "radarr" else clients[n][0].get(f"/episodefile?seriesId={it['id']}")
                       for n, it in its.items() if app == "sonarr" or isinstance(it.get("movieFile"), dict)}
            except Exception:                    # noqa: BLE001
                kept["unread"] += 1
                continue
            for n, fs in got.items():
                files[(n, k)] = [f for f in fs or [] if isinstance(f, dict)]
                per[n]["files"] += [(its[n], f) for f in files[(n, k)]]
        rows = [dict(storage_file_row(n, app, it, f), lib_4k=is_4k(n, model)) for n, d in per.items() for it, f in d["files"]]
        shared, disk = storage_shared(per, _storage_conf(model)), storage_disk(per, _storage_conf(model))
        storage_episodes(per, clients)
        storage_damaged(per, model)
        for p in storage_4k_pairs(rows):
            uhd, hd = p["uhd"], next(n for n in p["copies"] if n != p["uhd"])
            its, mine, other = by[p["id"]], files[(uhd, p["id"])], files[(hd, p["id"])]
            seen = plays["titles"].get((app, p["id"])) or []
            last = _uhd_last_play(stats, app, its.values(), seen)
            why = "played" if last >= cut else "unmatched" if _uhd_unmatched(plays, seen, cut) else \
                _uhd_doubt(app, uhd, hd, mine, other, shared, cut, [disk.get((n, f.get("id"))) for n, fs in ((uhd, mine), (hd, other)) for f in fs])
            if why:
                kept[why] += 1
                continue
            out["titles"].append({"app": app, "lib": uhd, "item": its[uhd].get("id"), "hd": hd, "hd_item": its[hd].get("id"),
                                  "title": str(p["title"] or "?")[:200], "year": p["year"],
                                  "hd_res": min(_uhd_hd_res(f) for f in other),
                                  "last": utc_from_ts(last).strftime("%Y-%m-%d") if last else None,
                                  "files": [[f["id"], f["size"]] for f in mine],
                                  **({"unchecked": True} if any((hd, f.get("id")) in disk for f in other) else {})})
    out["titles"].sort(key=lambda t: (-sum(b for _i, b in t["files"]), t["title"]))
    out["kept"] = dict(kept)
    return out


def _uhd_hd_res(f):
    """the resolution of a file that is a proven HD copy (720 or more), else 0: measured by the app, under a quality name
    of 720p or better (a CAM, a telesync, a screener, SD and Unknown have none), and no release name that says otherwise"""
    q = f.get("quality") if isinstance(f.get("quality"), dict) else {}
    q = q.get("quality") if isinstance(q.get("quality"), dict) else {}
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    named = " ".join([str(f.get("sceneName") or "")] + [os.path.splitext(os.path.basename(str(f.get(k) or "")))[0]
                                                         for k in ("originalFilePath", "relativePath", "path")])
    res = measured_res(mi)
    return res if res >= 720 and quality_res(q.get("name")) >= 720 and not UHD_POOR_RX.search(named) and \
        (_num(f.get("size")) or 0) > 0 else 0


def _uhd_doubt(app, uhd, hd, mine, other, shared, cut, there=()):
    """why this 4K copy stays off the list ("" when nothing speaks against it): a file without an id or a size, an HD copy
    that isn't proven to be one (_uhd_hd_res), a file newer than the window or without a date, one both libraries list,
    an episode the HD copy may lack, or a file that isn't proven to be a whole one on the disk (there: storage_disk's word on each)"""
    if not other or any(not _plain_int(f.get("id")) or not (_num(f.get("size")) or 0) > 0 for f in mine):
        return "unread"
    if any(there) or not all(_uhd_hd_res(f) and not f.get("bad") for f in other):
        return "poor"
    if any((_iso_ts(f.get("dateAdded")) or cut) >= cut for f in mine):
        return "new"
    if any(shared.get((uhd, f.get("id"))) for f in mine):
        return "one_file"
    if app == "sonarr" and not all(files_kept_twice(list(map(_named_file, mine)), list(map(_named_file, other)))):
        return "episodes"
    return ""


def uhd_unplayed_lines(u, show=25):
    """watch-audit's log lines for uhd_unplayed's answer"""
    if u["why"]:
        return [f"\n## 4K COPIES NOBODY PLAYED: can't say yet: {u['why']}"]
    size = sum(b for t in u["titles"] for _i, b in t["files"])
    out = [f"\n## 4K COPIES NOBODY PLAYED: {len(u['titles'])} title(s) with an HD copy and no play since {u['since']}, "
           f"{size / 1e9:.1f} GB"]
    out += [f"  {sum(b for _i, b in t['files']) / 1e9:7.1f} GB  {t['lib']:14} {t['title']} ({t['year'] or '?'}): the HD copy in "
            f"{t['hd']} ({t['hd_res']}p) stays" for t in u["titles"][:show]]
    if len(u["titles"]) > show:
        out.append(f"  ... {len(u['titles']) - show} more in watch-audit.json")
    return out


WATCH_LISTS["uhd_unplayed"] = (uhd_unplayed, uhd_unplayed_lines)


def _space_age(rep, at, now_ts):
    """can a report be used -> "" (yes), "missing", "damaged" (no date) or "old\""""
    if not isinstance(rep, dict):
        return "missing"
    try:
        d = datetime.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        return "old" if now_ts - d.timestamp() > SPACE_OLD_DAYS * 86400 else ""      # no zone: this machine's own time
    except (ValueError, OverflowError, OSError):
        return "damaged"


def files_once(rows):
    """the storage check's file rows with a file that several libraries list ("shared") in it once: the first row of it. Such
    a file has the same size and the same libraries in each of its rows"""
    first, out = {}, []
    for r in rows or ():
        both = r.get("shared") if isinstance(r.get("shared"), list) else None
        if both:
            k = (frozenset([r.get("lib"), *map(str, both)]), r.get("tmdb") or r.get("tvdb"), r.get("size"))
            if first.setdefault(k, r.get("lib")) != r.get("lib"):
                continue
        out.append(r)
    return out


def _uhd_clean(t):
    """one title of a saved uhd_unplayed list as the page needs it, or None when its libraries, ids or files aren't there"""
    if not (all(isinstance(t.get(k), str) and t[k] for k in ("lib", "hd")) and _plain_int(t.get("item")) and
            _plain_int(t.get("hd_item"))):
        return None
    fl = [[f[0], f[1]] for f in t.get("files") if isinstance(f, (list, tuple)) and len(f) == 2 and _plain_int(f[0])
          and (_num(f[1]) or 0) > 0] if isinstance(t.get("files"), list) else []
    return {"app": t.get("app"), "lib": t["lib"], "item": t["item"], "hd": t["hd"], "hd_item": t["hd_item"],
            "title": str(t.get("title") or "?")[:200], "year": t.get("year") if _plain_int(t.get("year")) else None,
            "hd_res": t.get("hd_res") if _plain_int(t.get("hd_res")) else None,
            "last": t["last"][:10] if isinstance(t.get("last"), str) else None, "files": fl,
            "unchecked": t.get("unchecked") is True} if fl else None


def space_quarantine(c, jdir, today=None):
    """1.2.6: what already waits in the quarantine, listed now as the Quarantine page lists it (read-only) -> {"folders":
    quarantine_inventory's, an expired file that may be the only copy marked "stays"; "unread": the media roots whose
    quarantine couldn't be read; "expire_days", "cleanup"}, or None when there is no quarantine to speak of"""
    conf, forbid = quarantine_conf(c), quarantine_forbid(c)
    unread, shut, closed = [], False, []
    folders = quarantine_inventory(conf["roots"], forbid, today, conf["expire_days"], unread=closed)
    for root in conf["roots"]:
        ok = os.path.isdir(root) and not any(_path_under(x, os.path.realpath(root)) for x in closed)
        for qd in [os.path.join(os.path.realpath(root), d) for d in QUARANTINE_DIRS]:
            if not ok or os.path.islink(qd) or not os.path.isdir(qd) or usenet_forbidden(qd, forbid):
                continue
            try:
                days = [os.path.join(qd, x) for x in os.listdir(qd) if quarantine_day(x)]
            except OSError:
                ok = False
                continue
            ok = all(os.access(x, os.R_OK | os.X_OK) for x in days if not os.path.islink(x))
        shut = shut or (not ok and os.path.isdir(root))                  # a quarantine is there, but closed to us
        if not ok:
            unread.append(str(root))
    if not folders and not shut and not conf["enabled"]:
        return None                              # off and nothing in it
    # 1.2.7: where each file was, as the storage report writes it: a report from before the move still lists it there
    spelled = collections.defaultdict(set)
    for root in conf["roots"]:
        spelled[os.path.realpath(root)] |= {os.path.normpath(root), os.path.realpath(root)}
    was = {os.path.join(root, r["rel"]): [f["date"], r["size"]] for f in folders for r in f["rows"] for root in spelled[f["root"]]}
    return {"folders": quarantine_mark_kept(folders, jdir), "was": was, "unread": unread, "expire_days": conf["expire_days"],
            "cleanup": conf["cleanup_enabled"] is True}


def space_steps(reps, conf, now_ts=None):
    """what each way to free space can give back, surest first (SPACE_STEPS) -> {"steps": [...], "bytes": all of them}.
    reps: the saved reports: storage, files (storage-audit's file list), torrents, leaving, watch, upgrades; None: missing.
    quarantine: space_quarantine's answer; None: no quarantine, so no step.
    conf: "leaving": is Leaving Soon on; "covers": the libraries whose x264 files the upgrade search looks for; "gone":
    {(library, title id)} deleted since the reports. A step: "id", "bytes", "n" (files or torrents), "state": "ok",
    "empty", "missing", "damaged", "old", "earlier" (made before 1.2.0), "off" or "unknown" (only "ok" adds bytes), "at", "total" (so far), and its own
    counts. A file belongs to the first step that has it. Reads nothing and writes nothing: all of it is in the reports."""
    now_ts = now_ts or time.time()
    reps, gone = reps or {}, conf.get("gone") or set()
    lst = lambda v: [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []          # noqa: E731
    dct = lambda v: v if isinstance(v, dict) else {}                                              # noqa: E731
    size = lambda v: max(0, _num(v) or 0)                                                         # noqa: E731
    sf = reps.get("files")
    fstate = _space_age(sf, dct(sf).get("at"), now_ts)
    rows = [r for r in lst(dct(sf).get("files")) if (r.get("lib"), r.get("item")) not in gone] if not fstate else []
    read = {r.get("lib") for r in rows} | set(dct(dct(sf).get("libs"))) if not fstate else set()
    of, now_ids = collections.defaultdict(list), set()
    for r in rows:
        of[(r.get("lib"), r.get("item"))].append(r)
        now_ids.add((r.get("lib"), r.get("file")))
    taken, whole, out = set(), set(), []         # files, and titles whose files aren't known, an earlier step has
    left, stay = set(), {}                       # files Leaving Soon has; a copy that goes -> the copy that stays for it

    def step(i, rep, at, **kw):
        s = dict({"id": i, "bytes": 0, "n": 0, "state": _space_age(rep, at, now_ts), "at": at}, **kw)
        out.append(s)
        return s

    def done(s, off=False):
        s["state"] = s["state"] or ("ok" if s["bytes"] > 0 else "off" if off else "empty")

    st = reps.get("storage")
    fs = dct(dct(st).get("fs"))
    walked = fs.get("kept_at") or dct(st).get("at")
    never = isinstance(st, dict) and not fs.get("kept_at") and fs.get("ran") is not True

    b = recycle_bins_total(st)
    s = step("bins", st, walked, missing=b["missing"], least=b["part"])
    if not s["state"]:
        s["bytes"] = size(b["bytes"])
        s["n"] = sum((_num(dct(x).get("files")) or 0) - (_num(dct(x).get("again_files")) or 0) for x in dct(fs.get("recycle_bins")).values())
        done(s, off=never)
        if s["state"] == "empty" and b.get("linked"):
            s["state"] = "ok"                    # its files are all linked elsewhere: it holds some, and frees nothing
        if s["state"] == "empty" and b["bytes"] is None:
            s["state"] = "unknown"               # no bin set, or none that could be measured

    qr = reps.get("quarantine")
    if isinstance(qr, dict):
        fo = lst(qr.get("folders"))
        unread = [x for x in qr.get("unread") if isinstance(x, str)] if isinstance(qr.get("unread"), list) else []
        due = [r for f in fo if f.get("expired") for r in lst(f.get("rows")) if (_num(r.get("links")) or 1) <= 1]
        free, wait = [r for r in due if not r.get("stays")], [f for f in fo if not f.get("expired")]
        num = lambda f, k: size(f.get(k)) - size(f.get("linked" if k == "files" else "linked_bytes"))      # noqa: E731
        s = {"id": "quarantine", "at": None, "bytes": round(sum(size(r.get("size")) for r in free)), "n": len(free), "state": "",
             "least": bool(unread) or any(f.get("expired") and f.get("listed_all") is False for f in fo),
             "stays": len(due) - len(free), "linked": sum(size(f.get("linked")) for f in fo),
             "wait": sum(num(f, "files") for f in wait), "wait_bytes": round(sum(num(f, "bytes") for f in wait)),
             "next": min([size(qr.get("expire_days")) + 1 - size(f.get("age_days")) for f in wait if num(f, "files")] or [0]),
             "unread": unread, "expire_days": size(qr.get("expire_days")), "cleanup": qr.get("cleanup") is True}
        out.append(s)
        done(s)
        if s["state"] == "empty" and unread:
            s["state"] = "unknown"

    s = step("copies", st, walked, unsure=0, linked=0, least=False)
    if not s["state"]:
        loose = [r for r in lst(fs.get("untracked")) if isinstance(r.get("path"), str)
                 and not set(QUARANTINE_DIRS) & set(r["path"].split("/"))]
        was = dct(dct(qr).get("was"))

        def moved(r):
            """is it in the quarantine by now? The same size there, moved on the report's day or later"""
            day, b = (was.get(os.path.normpath(r["path"])) or ["", None])[:2]
            return b is not None and day >= str(walked)[:10] and round(size(b) / 1e9, 2) == r.get("gb")
        loose = [r for r in loose if not moved(r)]
        two = {os.path.normpath(r["path"]): r for r in loose if untracked_why(r) == "second"}
        free = [r for r in two.values() if not r.get("linked")]            # a hardlink elsewhere (a torrent's): nothing comes back
        s.update(bytes=round(sum(size(r.get("gb")) for r in free) * 1e9), n=len(free), linked=len(two) - len(free), unsure=len(loose) - len(two),
                 least=(_num(fs.get("untracked_count")) or 0) > len(lst(fs.get("untracked"))) or bool(fs.get("stopped") or fs.get("unread")))
        done(s, off=never)

    ta = reps.get("torrents")
    qc = dct(dct(ta).get("qbit_candidates"))
    s = step("torrents", ta, dct(ta).get("at"), linked=0, note=str(qc.get("note") or "")[:300])
    if not s["state"]:
        seen = {str(t.get("hash")): t for t in lst(qc.get("done_seeding"))}
        free = [t for t in seen.values() if t.get("files_ok") is True]     # one link each, no library file, not shared
        s.update(bytes=round(sum(size(t.get("size")) for t in free)), n=len(free), linked=len(seen) - len(free))
        done(s)
        if s["state"] == "empty" and not seen and (s["note"] or not isinstance(qc.get("done_seeding"), list)):
            s["state"] = "unknown"

    s = step("twice", sf, dct(sf).get("at"), titles=0, doubt=0)
    if not s["state"]:
        for (app, _id), by in copies_by_title(rows).items():               # Storage → Copies' own number, by its own rule
            rule = copies_rule(app, by)
            marks = {n: storage_rows_uhd(rs) for n, rs in by.items()}
            going = {n: fs_ for n, (fs_, _own) in rule["twice"].items() if fs_}
            for n, fs_ in going.items():
                taken |= {(n, f.get("file")) for f in fs_}
                keep = next(k for k in rule["kept"] if marks[k] == marks[n])
                stay.update({(n, f.get("item")): (keep, by[keep][0].get("item")) for f in fs_})
            once = files_once([f for fs_ in going.values() for f in fs_])
            s["bytes"], s["n"] = s["bytes"] + sum(size(f.get("size")) for f in once), s["n"] + len(once)
            s["titles"], s["doubt"] = s["titles"] + bool(going), s["doubt"] + bool(going and rule["doubt"])
        done(s)

    ls = reps.get("leaving")
    s = step("leaving", ls, dct(ls).get("at"), titles=0, held=0, above=0)
    if not conf.get("leaving") or dct(ls).get("preview") is True:
        s["state"] = "off"
    if not s["state"]:
        for lb in lst(dct(ls).get("libraries")):
            for r in lst(lb.get("past_grace")):
                k = (lb.get("instance"), r.get("id"))
                if k in gone:
                    continue
                if r.get("ok") is not True:
                    s["held"] += 1
                    continue
                ss = r.get("seasons") if isinstance(r.get("seasons"), list) else None
                mine = [f for f in of.get(k, ()) if (ss is None or f.get("season") in ss) and (k[0], f.get("file")) not in taken
                        and (k[0], f.get("file")) not in left]
                if k[0] in read:
                    left |= {(k[0], f.get("file")) for f in mine}
                    got = sum(size(f.get("size")) for f in mine)
                else:                            # no file list to say which files: the report's size, the title as a whole
                    got = 0 if k in whole else size(r.get("size"))
                    whole.add(k)
                if got:
                    s["bytes"], s["n"], s["titles"] = s["bytes"] + got, s["n"] + max(1, len(mine)), s["titles"] + 1
                elif k in stay:
                    s["above"] += 1
        done(s)
        taken |= left

    wa = reps.get("watch")
    u = dct(wa).get("uhd_unplayed")
    s = step("uhd", wa, dct(wa).get("at"), titles=[], above=0, since=dct(u).get("since"), why=str(dct(u).get("why") or ""),
             kept=dct(dct(u).get("kept")), young=dct(u).get("young") is True,
             not_read=[x for x in dct(u).get("not_read") if isinstance(x, str)] if isinstance(dct(u).get("not_read"), list) else [], window=dct(u).get("window_days"))
    if not s["state"] and not isinstance(u, dict):
        s["state"] = "earlier"                   # a report from before 1.2.0
    if not s["state"]:
        going = {k for k in whole} | {(f.get("lib"), f.get("item")) for f in rows if (f.get("lib"), f.get("file")) in left}
        for t in filter(None, map(_uhd_clean, lst(u.get("titles")))):
            k, hd = (t["lib"], t["item"]), (t["hd"], t["hd_item"])
            if k in gone or k in whole or hd in gone or hd in going or stay.get(hd) in going:
                continue                         # no HD copy would stay
            fl = [(k[0], f[0], size(f[1])) for f in t["files"]]
            # the file list no longer has it: replaced or deleted since
            if k[0] in read and _space_newer(dct(sf).get("at"), dct(wa).get("at")):
                fl = [f for f in fl if f[:2] in now_ids] if hd in of or hd[0] not in read else []
            s["above"] += bool(fl and all(f[:2] in taken for f in fl))
            fl = [f for f in fl if f[:2] not in taken]
            if fl:
                taken |= {f[:2] for f in fl}
                s["titles"].append(dict(t, bytes=round(sum(f[2] for f in fl)), n=len(fl)))
        s.update(bytes=sum(t["bytes"] for t in s["titles"]), n=sum(t["n"] for t in s["titles"]))
        s["state"] = "unknown" if s["why"] and not s["titles"] else ""
        done(s)

    up = reps.get("upgrades")
    s = step("x264", sf, dct(sf).get("at"), libs=[], aside={"off": 0, "stays": 0}, swaps_at=dct(up).get("at"), swaps=_space_age(up, dct(up).get("at"), now_ts))
    if not s["state"]:
        x = collections.defaultdict(lambda: [0, 0])
        for r in rows:
            if r.get("codec") == "x264" and r.get("lib") in (conf.get("covers") or ()) and \
                    (r.get("lib"), r.get("file")) not in taken and (r.get("lib"), r.get("item")) not in whole:
                if r.get("no_search") in s["aside"]:         # 1.2.7 (M5-3): the search never takes it, as the Estimate says
                    s["aside"][r["no_search"]] += 1
                    continue
                x[r["lib"]][0] += 1
                x[r["lib"]][1] += size(r.get("size"))
        for n, (c, b) in sorted(x.items()):
            sw = dct(dct(dct(dct(up).get("instances")).get(n)).get("x265_swaps")) if not s["swaps"] else {}
            had, old, new = _num(sw.get("files")) or 0, size(sw.get("old_bytes")), size(sw.get("new_bytes"))
            known = had >= SWAP_PAIRS_MIN and old > 0
            back = round(b * max(0, old - new) / old) if known else 0
            s["libs"].append({"lib": n, "files": c, "size": round(b), "swaps": had, "days": _num(sw.get("days")) or 0,
                              "known": known, "bytes": back, "share": round((old - new) / old, 4) if known else None})
        s.update(bytes=sum(v["bytes"] for v in s["libs"]), n=sum(v["files"] for v in s["libs"] if v["bytes"]))
        if s["libs"] and not any(v["known"] for v in s["libs"]):
            s["state"] = "unknown"
        done(s)

    total = 0
    for s in out:
        total += s["bytes"]
        s["total"] = total
    return {"steps": out, "bytes": total}


def _space_newer(a, b):
    """was report a made after report b? Both dates are known here (_space_age read them)"""
    ts = lambda v: datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()     # noqa: E731
    return ts(a) > ts(b)


def space_target(text, unit="TB"):
    """what the owner typed as the space needed -> (bytes or None, "" or why not). "2", "1.5", "2 TB", "500GB", "1,000 GB"; unit
    counts when the text names none. A comma before exactly three digits separates thousands, else it is a decimal point"""
    t = str(text or "").strip()
    if not t:
        return None, ""
    m = re.match(r"^([1-9]\d{0,2}(?:,\d{3})+(?:\.\d{1,3})?|\d{1,6}(?:[.,]\d{1,3})?)\s*(tb|gb|t|g)?\Z", t, re.I)
    if not m:
        return None, "Type a number, such as 2 or 1.5."
    u = (m.group(2) or (unit if unit in ("TB", "GB") else "TB")).upper()[0]
    many = re.match(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.|\Z)", m.group(1))
    n = float(m.group(1).replace(",", "" if many else ".")) * (1e12 if u == "T" else 1e9)
    if not 1e9 <= n <= 1e15:
        return None, "Type something between 1 GB and 1,000 TB."
    return int(n), ""
