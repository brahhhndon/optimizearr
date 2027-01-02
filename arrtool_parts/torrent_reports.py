# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= removals: blocklist review and regret (read-only)
def journal_at_utc(s):
    """a journal line's "at" as a naive UTC datetime, or None. Journals write the machine's local time without an
    offset (Journal.write: now()); an arr's dates are UTC ("...Z"), so compare the two only after this"""
    if not s:
        return None
    try:
        d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.astimezone()                   # a naive stamp is this machine's local time
    return d.astimezone(datetime.timezone.utc).replace(tzinfo=None)


def queue_clean_removals(model, unclear=False):
    """every queue-clean removal in the journals: [{at, instance, title, release, category, detail, indexer, score,
    tier, movieId, seriesId, added, protocol}]. at is the journal's local time; journal_at_utc reads it as UTC.
    unclear: those that got no clear answer too (an "unknown" row, or an attempt with no outcome after it)"""
    d = state_path(model, "journals")
    out = []
    try:
        names = sorted(f for f in os.listdir(d) if f.startswith("queue-clean-") and f.endswith(".jsonl"))
    except OSError:
        return out
    for f in names:
        with open(os.path.join(d, f), errors="replace") as fh:
            es = []
            for line in fh:
                try:
                    es.append(json.loads(line))
                except ValueError:
                    continue
            if unclear:
                es = [e if e.get("phase") not in ("attempt", "unknown") else dict(e, phase="ok") for i, e in enumerate(es)
                      if isinstance(e, dict) and not (e.get("phase") == "attempt" and i + 1 < len(es) and isinstance(
                          es[i + 1], dict) and es[i + 1].get("path") == e.get("path") and es[i + 1].get("phase") != "attempt")]
            for e in es:
                o = e.get("old") if isinstance(e.get("old"), dict) else None
                # a removal is an "ok" line (older journals wrote one line, no phase); an attempt with no
                # outcome, or an error, is not one
                if e.get("method") != "DELETE" or not o or e.get("phase") not in (None, "ok"):
                    continue
                out.append({"at": e.get("at"), "instance": e.get("instance"),
                            **{k: o.get(k) for k in ("title", "release", "category", "detail", "indexer", "score",
                                                     "tier", "movieId", "seriesId", "added", "protocol",
                                                     "downloadId", "loop_ids", "client", "by_hand")},
                            # 1.1.3 (OPS-4): did the removal leave the torrent in the client, and why
                            "left_in_client": "removeFromClient=false" in str(e.get("path") or ""),
                            "kept_why": o.get("keep_in_client"),
                            "blocklisted": "blocklist=true" in str(e.get("path") or ""),
                            # Radarr/Sonarr search again only for a download the removal blocklisted
                            "searched": "blocklist=true" in str(e.get("path") or "")
                                        and "skipRedownload=false" in str(e.get("path") or "")})
                # a journal from before 1.2.6 can quote a tracker's address there
                out[-1].update({k: app_words(out[-1][k]) for k in ("detail", "kept_why") if isinstance(out[-1][k], str)})
    return out


def read_blocklist(cli, page_size=1000, max_pages=20):
    out = []
    for page_no in range(1, max_pages + 1):
        b = cli.get(f"/blocklist?page={page_no}&pageSize={page_size}&sortKey=date&sortDirection=descending") or {}
        recs = b.get("records") or []
        out += recs
        if len(recs) < page_size or len(out) >= (b.get("totalRecords") or 0):
            break
    return out


_RELEASE_EXT_RX = re.compile(r"\.(?:mkv|mp4|avi|ts|m2ts|torrent|nzb)\Z", re.I)


def release_key(name):
    """a release name to compare: the client's name for a torrent and the indexer's title differ in case, dots or an
    extension"""
    return re.sub(r"[^a-z0-9]+", "", _RELEASE_EXT_RX.sub("", str(name or "").strip()).lower())


def blocklist_removal(b, rows, key):
    """the queue-clean removal (of rows, one library's) that put blocklist entry b there, or None: the same name, else
    the only one that asked for it, for that title, in the two minutes before the entry"""
    want = release_key(b.get("sourceTitle"))
    same = [r for r in rows if want and release_key(r.get("release")) == want]
    if same:
        return same[-1]
    t = _utc(b.get("date"))
    near = [r for r in rows if r.get("blocklisted") and t and b.get(key) and r.get(key) == b.get(key)
            and journal_at_utc(r.get("at"))
            and -5 <= (t - journal_at_utc(r.get("at"))).total_seconds() <= 120]
    return near[0] if len(near) == 1 else None


def cmd_blocklist_report(model, args):
    """the arrs' blocklists joined with queue-clean's own reasons: by reason, by indexer (flagging ones no longer
    configured), and good-tier releases blocked only for being stalled or slow. Unblocking is the owner's call, in the arr."""
    banner(model, "blocklist-report")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    failed = []
    mine = collections.defaultdict(list)
    for r in queue_clean_removals(model):
        mine[r["instance"]].append(r)
    ranks = sorted(t["rank"] for t in (model.d.get("x265_tiers") or {}).values()) or [0]
    mid = ranks[len(ranks) // 2]                   # the upper half of the ladder counts as "good"
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}}
    total = 0
    for n, (cli, app, ver) in clients.items():
        try:
            bl = read_blocklist(cli)
        except Exception as e:
            print(f"\n===== {n}: blocklist not read ({str(e)[:100]})")
            failed.append(n)
            continue
        names = {ix.get("name") for ix in _safe_get(cli, "/indexer", []) or []}
        by_reason, by_ix, gone, stalled_good = collections.Counter(), collections.Counter(), collections.Counter(), []
        for b in bl:
            src = b.get("sourceTitle") or ""
            j = blocklist_removal(b, mine[n], "movieId" if app == "radarr" else "seriesId")
            reason = f"queue-clean: {j['category']}" if j else app_words(b.get("message") or "?")[:60]
            by_reason[reason] += 1
            ix = b.get("indexer") or "?"
            by_ix[ix] += 1
            if ix != "?" and names and ix not in names:
                gone[ix] += 1
            g = _parse_ctx(src).get("group")
            tr = tier_rank_of_group(model, g) if g else None
            if j and j.get("category") in ("stalled", "slow") and tr and tr[1] >= mid:
                stalled_good.append({"release": src, "why": j["category"], "tier": tr[0], "date": b.get("date"), "id": b.get("id"),
                                     "item": b.get("movieId") if app == "radarr" else b.get("seriesId"),
                                     "title": ((b.get("movie") or b.get("series") or {}).get("title")),
                                     "protocol": b.get("protocol"), "message": app_words(b.get("message") or "")[:200]})
        total += len(bl)
        out["instances"][n] = {"count": len(bl), "by_reason": by_reason.most_common(), "by_indexer": by_ix.most_common(),
                               "indexer_gone": dict(gone), "stalled_good_tier": stalled_good[:100]}
        print(f"\n===== {n}: {len(bl)} blocklisted")
        for r, k in by_reason.most_common(6):
            print(f"  {k:5} {r}")
        for ix, k in gone.items():
            print(f"  {k:5} from {ix}, which is no longer an indexer here")
        for x in stalled_good[:10]:
            print(f"  {x['why'].upper()}, GOOD TIER ({x['tier']}): {x['release'][:90]}")
    down = libs_not_read(model, failed)
    kept = keep_last(model, last_report(model, "blocklist-report.json"), out["instances"], down)
    total += sum(v.get("count") or 0 for v in kept.values())
    write_json_atomic(state_path(model, "blocklist-report.json"), out)
    print(f"\nBLOCKLIST REPORT: {total} entries on {len(out['instances'])} libraries; "
          f"{sum(len(v.get('stalled_good_tier') or []) for v in out['instances'].values())} good-tier stalled or slow"
          + not_read_words(down, kept))
    return 0


_SEASON_IN_NAME_RX = re.compile(r"(?<![A-Za-z0-9])(?:S|Season[ ._-]?)(\d{1,3})(?![A-Za-z0-9])", re.I)


def same_episode(release, imp):
    """is an import (an arr history record) of an episode the removed release held: one its name has (S01E02, S01E02E03),
    or any of its season when the name is a season pack's. A name with neither (a daily show's, an absolute number)
    matches nothing: it can't be told"""
    eps = _episodes_named(str(release or "").replace("/", " "))
    seasons = set() if eps else {int(x) for x in _SEASON_IN_NAME_RX.findall(str(release or ""))}
    ep = imp.get("episode") if isinstance(imp.get("episode"), dict) else {}
    s, e = ep.get("seasonNumber"), ep.get("episodeNumber")
    got = {(s, e)} if isinstance(s, int) and isinstance(e, int) else \
        _episodes_named(str(imp.get("sourceTitle") or "").replace("/", " "))
    return bool(eps & got) or any(x[0] in seasons for x in got)


def same_copy_later(model, n, r, fin, fs, kept):
    """1.3.0: is the later import (fin, scored fs) the removed release r itself, or one that scores less only for what a name
    says? The same download or release name; or the same group, source and resolution, where the scores differ by exactly
    the season pack bonus or the formats read from sound words. kept: {library: its scores}, built when first needed"""
    dl = str(r.get("downloadId") or "").upper()
    if dl and str(fin.get("downloadId") or "").upper() == dl:
        return True
    names = [str(x or "").replace("/", " ") for x in (r.get("release"), fin.get("sourceTitle"))]
    if release_key(names[0]) and release_key(names[0]) == release_key(names[1]):
        return True
    a, b = (_parse_ctx(_RELEASE_EXT_RX.sub("", x)) for x in names)
    if not a["group"] or a["group"].lower() != b["group"].lower() or any(a[k] != b[k] for k in ("source", "modifier", "resolution")):
        return False
    if n not in kept:
        try:
            kept[n] = Builder(model, n).build()["scores"]
        except Exception:                           # noqa: BLE001  no scores of its own: told by the names above alone
            kept[n] = {}
    sound = sum((bool(re.search(rx, names[0], re.I)) - bool(re.search(rx, names[1], re.I))) * (kept[n].get(name) or 0)
                for name, rx, *_ in model.d.get("audio") or [])
    pack = kept[n].get("Season pack (prefer)") or 0 if 3 in (a["release_type"], b["release_type"]) else 0
    return r["score"] - fs in (sound, sound + pack)


def cmd_removal_regret(model, args):
    """each queue-clean removal paired with what that title (a series: that episode) imported afterwards: a regret is
    a removed release that scored higher than the one that finally came in. Also time from grab to removal per
    indexer."""
    banner(model, "removal-regret")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    failed = []
    rem = queue_clean_removals(model)
    out = {"at": now().isoformat(timespec="seconds"), "removals": len(rem), "instances": {}}
    regrets, scores = 0, {}
    for n, (cli, app, ver) in clients.items():
        mine = [r for r in rem if r["instance"] == n]
        if not mine:
            continue
        ats = {id(r): journal_at_utc(r.get("at")) for r in mine}       # local journal time -> UTC, as the arr's
        known = [t for t in ats.values() if t]
        first = min(known).strftime("%Y-%m-%dT%H:%M:%S") if known else ""
        inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true"
        try:
            imps = history_since(cli, first + "Z", ["downloadFolderImported"], inc)
        except Exception as e:
            print(f"\n===== {n}: history not read ({str(e)[:100]})")
            failed.append(n)
            continue
        key = "movieId" if app == "radarr" else "seriesId"
        by_item = collections.defaultdict(list)
        for h in imps:
            by_item[h.get(key)].append(h)
        rows, ttr = [], collections.defaultdict(list)
        for r in mine:
            at = ats[id(r)]
            later = sorted((h for h in by_item.get(r.get(key)) or []
                            if at and _utc(h.get("date")) and _utc(h.get("date")) > at
                            and (app == "radarr" or same_episode(r.get("release"), h))),
                           key=lambda h: h.get("date") or "")
            fin = later[-1] if later else None
            fs = None
            if fin:
                try:
                    fs = int((fin.get("data") or {}).get("customFormatScore"))
                except (TypeError, ValueError):
                    fs = None
            regret = isinstance(r.get("score"), (int, float)) and fs is not None and r["score"] > fs
            same = regret and same_copy_later(model, n, r, fin, fs, scores)
            regret = regret and not same
            regrets += bool(regret)
            rows.append(dict(r, final=fin.get("sourceTitle") if fin else None, final_score=fs, regret=regret,
                             **({"same": True} if same else {})))
            a, b = _utc(r.get("added")), at
            if a and b:
                ttr[r.get("indexer") or "?"].append((b - a).total_seconds() / 3600)
        med = {ix: round(sorted(v)[len(v) // 2], 1) for ix, v in ttr.items()}
        out["instances"][n] = {"rows": rows[-300:], "total": len(rows), "regrets": sum(1 for x in rows if x["regret"]),
                               "hours_to_removal_median": med}
        print(f"\n===== {n}: {len(rows)} removal(s), {out['instances'][n]['regrets']} regret(s)")
        for x in [x for x in rows if x["regret"]][:15]:
            print(f"  REGRET {x['title']}: removed {x.get('score')} [{x['category']}] {str(x['release'])[:60]} -> "
                  f"got {x['final_score']} {str(x['final'])[:60]}")
        for ix, h in sorted(med.items()):
            print(f"  {ix}: median {h} h from grab to removal")
    down = [n for n in libs_not_read(model, failed) if any(r["instance"] == n for r in rem)]
    kept = keep_last(model, last_report(model, "removal-regret.json"), out["instances"], down)
    regrets += sum(v.get("regrets") or 0 for v in kept.values())
    write_json_atomic(state_path(model, "removal-regret.json"), out)
    print(f"\nREMOVAL REGRET: {regrets} of {len(rem)} removal(s) scored above what came in later"
          + not_read_words(down, kept))
    return 0


# ================================================================= torrent folders: orphans, bait, hardlinks (read-only)
def _map_path(p, path_map):
    """a qBittorrent path -> this machine's path through qbit.path_map (longest prefix first), or None"""
    p = str(p or "")
    for src in sorted(path_map, key=len, reverse=True):
        s = src.rstrip("/")
        if p == s or p.startswith(s + "/"):
            return path_map[src].rstrip("/") + p[len(s):]
    return None


def _largest_file(path, limit=2000):
    if os.path.isfile(path):
        return path
    best, size, k = None, -1, 0
    for d, _, files in os.walk(path):
        for f in files:
            k += 1
            if k > limit:
                return best
            fp = os.path.join(d, f)
            try:
                s = os.path.getsize(fp)
            except OSError:
                continue
            if s > size:
                best, size = fp, s
    return best


def _stat_or_none(path):
    try:
        return os.stat(path)
    except OSError:
        return None


def _size_or_0(path):
    st = _stat_or_none(path)
    return st.st_size if st else 0


def _deluge_paths(snap, path_map):
    """1.2.8 (H6-3): ([(torrent, a file's path here, or None)], why, torrent): every file in Deluge's own lists. A name set by
    hand in Deluge is only a label, so the path built from it may not be where the files are. why: a list couldn't be read;
    torrent: the one that has none ("": Deluge didn't answer)"""
    rows, out = [(h, t) for h, t in torrent_rows_all(snap) if t.get("client_kind") == "deluge"], []
    if not rows:
        return out, "", ""
    try:
        lists = _snap_client(snap, rows[0][1]).all_files()
    except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
        return out, "Deluge's file lists couldn't be read, so a file it uses can't be ruled out", ""
    for h, t in rows:
        save, files = lists.get(str(h).lower(), ("", []))
        name = str(t.get("name") or h)[:60]
        if not files and t.get("has_metadata") is False:
            continue                                             # a magnet link with no file list yet: no files
        if not files:
            return out, f"Deluge has no file list for {name}, so it gives no path here, and a file it uses can't be ruled out", name
        out += [(name, _map_path(f"{save.rstrip('/')}/{x[0]}", path_map or {}) if save and x[0] and isinstance(x[0], str) else None)
                for x in files]
    return out, "", ""


def _transmission_places(snap, path_map):
    """1.3.2: where Transmission keeps unfinished torrents, when that is a folder of its own: its torrents say only where they
    go when they are done -> {"folder": it as Transmission names it ("": none), "here": the same folder here, or None,
    "names": every name its torrents can have there, "unfinished": one that isn't done, or ""}, why ("" when it is known)"""
    cl = (snap.get("clients") or {}).get("transmission")
    rows = [t for _h, t in torrent_rows_all(snap) if t.get("client_kind") == "transmission"]
    out = {"folder": "", "here": None, "names": set(), "unfinished": ""}
    if not rows and cl is None:
        return out, ""
    try:
        at = cl.unfinished_folder()
    except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
        return out, "Transmission didn't say where it keeps unfinished torrents, so a file it uses can't be ruled out"
    if not at:
        return out, ""
    for t in rows:
        nm = os.path.basename(str(t.get("content_path") or "")) or str(t.get("name") or "")
        if nm and "/" not in nm:
            out["names"].update((nm, *(nm + x for x in UNFINISHED_EXTS)))
        if t.get("progress") != 1:
            out["unfinished"] = out["unfinished"] or str(t.get("name") or t.get("hash") or "?")[:60]
    here = _map_path(at, path_map or {})
    return dict(out, folder=at, here=os.path.normpath(here) if here else None), ""


def _orphan_doubt(snap):
    """1.2.10 (J1-2): why a file that "no torrent has" may still be a torrent's: a client Radarr or Sonarr names isn't read
    here, or none is set up at all. "" when every client was asked"""
    if not snap.get("configured"):
        return "no torrent client is set up here, so a torrent that uses it can't be ruled out"
    return _untold_client_reason(snap, {}).replace("a cross-seed can't", "a torrent that uses it can't")


def torrent_audit(snap, path_map, roots=None, min_age_days=7, max_orphan_share=0.5, check_links=True, now_ts=None):
    """-> report dict. Reads the file system only; never deletes, moves or renames. "unread": the folders that couldn't be
    read, or not whole (1.2.6), a torrent folder that isn't here too: what is in them is in no list. "roots": the torrent
    folders that were looked in. "orphans_untold" (1.2.10): why nothing can be called left behind this time"""
    now_ts = now_ts or time.time()
    rep = {"orphans": [], "bait": [], "not_linked": [], "roots": [], "stopped": None, "unread": [], "unread_count": 0}
    unread = {}

    def failed(e, folder=None):
        if not not_there(e):
            unread[os.path.normpath(str(folder or e.filename))] = True
    dcs = snap.get("arr_clients") or {}
    cats = {d["category"] for d in dcs.values() if d.get("category")}
    # holders: every folder a torrent's files are inside of (qBittorrent's "Create subfolder" puts a one-file torrent in
    # a folder it names nowhere, and a category's folder holds many): never left behind
    owned, save_dirs, holders = set(), set(), set()

    def owns(lp):
        owned.add(lp)
        up = os.path.dirname(lp)
        while up not in holders and up != os.path.dirname(up):
            holders.add(up)
            up = os.path.dirname(up)
    for _h, t in torrent_rows_all(snap):     # every client's copy of a torrent in several clients owns its files
        for p in (t.get("content_path"), (t.get("save_path") or "").rstrip("/") + "/" + str(t.get("name") or "")):
            lp = _map_path(p, path_map)
            if lp:
                owns(os.path.normpath(lp))
                owned.update(os.path.normpath(lp) + x for x in UNFINISHED_EXTS)
        if t.get("category") in cats:
            lp = _map_path(t.get("save_path"), path_map)
            if lp:
                save_dirs.add(os.path.normpath(lp))
    listed, untold, which = _deluge_paths(snap, path_map)
    for _name, lp in listed:
        if lp:
            owns(os.path.normpath(lp))
    tr, tr_why = _transmission_places(snap, path_map)
    untold = untold or tr_why
    if tr["here"]:
        owns(tr["here"])
        owned.update(f"{tr['here']}/{x}" for x in tr["names"])
    # not in path_map: it may still be in a folder looked in here, so its name and its torrents' names are never left behind
    tr_loose = {os.path.basename(tr["folder"]), *tr["names"]} if tr["folder"] and not tr["here"] else set()
    roots = [os.path.normpath(r) for r in (roots or sorted(save_dirs))]
    # never the Usenet folders, however they are capitalized ("/Usenet/")
    roots = [r for r in roots if "/usenet/" not in (r + "/").lower()]
    unread.update((r, True) for r in roots if not os.path.isdir(r))
    roots = [r for r in roots if r not in unread]
    hashes = set(snap["torrents"])
    entries = 0
    for root in roots:
        try:
            names = sorted(os.listdir(root))
        except OSError:
            unread[root] = True
            continue
        for nm in names:
            p = os.path.join(root, nm)
            if p in roots or nm.startswith("_orphans") or nm in QUARANTINE_DIRS:
                continue                    # the quarantine's own folder is never an orphan to quarantine again
            entries += 1
            if p in owned or p in holders or nm in tr_loose or (nm.startswith(".") and nm.endswith(".parts") and nm[1:-6].lower() in hashes):
                continue
            try:
                st = os.stat(p)
            except OSError as e:
                failed(e, root)
                continue
            age = (now_ts - st.st_mtime) / 86400
            if age < min_age_days:
                continue
            # files come and go while qBittorrent works (a .!qB renamed on completion): a file gone mid-walk is
            # skipped, not a crash
            lf = _largest_file(p)
            links, was = _stat_or_none(lf).st_nlink if lf and _stat_or_none(lf) else 1, len(unread)
            size = _size_or_0(p) if os.path.isfile(p) else sum(
                _size_or_0(os.path.join(d, f)) for d, _, fs in os.walk(p, onerror=failed) for f in fs)
            rep["orphans"].append({"path": p, "gb": round(size / 1e9, 2), "age_days": round(age), "hardlinked": links > 1,
                                   "file": os.path.isfile(p) and not os.path.islink(p),
                                   **({"part": True} if len(unread) > was else {})})
    if untold:
        rep.update(orphans=[], orphans_untold=untold, orphans_untold_torrent=which)
    if entries and len(rep["orphans"]) / entries > max_orphan_share:
        rep["stopped"] = (f"{len(rep['orphans'])} of {entries} entries look orphaned: qbit.path_map is probably wrong. "
                          "Nothing reported.")
        rep["orphans"] = []
    for root in roots:
        if root in unread:
            continue
        for d, dirs, files in os.walk(root, onerror=failed):
            if "/usenet/" in (d + "/").lower():
                dirs[:] = []
                continue
            dirs[:] = [x for x in dirs if x not in QUARANTINE_DIRS]
            for f in files:
                if _dangerous_name(f):
                    fp = os.path.join(d, f)
                    rep["bait"].append({"path": fp, "mb": round(_size_or_0(fp) / 1e6, 1)})
    rep["roots"] = [r for r in roots if r not in unread]
    rep["unread"], rep["unread_count"] = list(unread)[:UNREAD_MAX], len(unread)
    if check_links:
        for t in snap["torrents"].values():
            if t.get("category") not in cats or (t.get("progress") or 0) < 1:
                continue
            lp = _map_path(t.get("content_path"), path_map)
            lf = _largest_file(lp) if lp and os.path.exists(lp) else None
            st = _stat_or_none(lf) if lf else None
            if not st:
                continue
            if st.st_nlink == 1:
                rep["not_linked"].append({"name": t.get("name"), "category": t.get("category"),
                                          "gb": round(st.st_size / 1e9, 2), "ratio": t.get("ratio")})
    return rep


# 1.0.7: folder mappings worked out from what can be read, proposed on the page (never saved for the owner). A torrent
# client's save paths are matched to the folders this container sees (FOLDER_ROOTS: the template's media share), a
# media server's library folders to the arrs' root folders, both by their common end ("/data/movies" and
# "/host/media/torrents/movies" -> "/data = /host/media/torrents")
FOLDER_DETECT_REPORT = "folder-detect.json"
FOLDER_ROOTS = ("/host/media",)
FOLDER_SAMPLES = 60


def _pparts(p):
    return [x for x in str(p or "").split("/") if x and x != "."]


def _pjoin(parts):
    return "/" + "/".join(parts)


def _common_tail(a, b):
    k = 0
    while k < len(a) and k < len(b) and a[-1 - k] == b[-1 - k]:
        k += 1
    return k


def _folder_candidates(roots, isdir, listdir, cap=200):
    """the folders a client's folder may be: each root, its folders and theirs (two levels, at most cap)"""
    out, todo = [], [(r.rstrip("/") or "/", 0) for r in roots]
    while todo and len(out) < cap:
        d, depth = todo.pop(0)
        try:
            if not isdir(d):
                continue
        except OSError:
            continue
        out.append(d)
        if depth >= 2:
            continue
        try:
            names = sorted(listdir(d))[:120]
        except OSError:
            continue
        todo += [(d.rstrip("/") + "/" + n, depth + 1) for n in names if not n.startswith(".")]
    return out


def propose_path_map(samples, targets=None, roots=FOLDER_ROOTS, isdir=os.path.isdir, listdir=os.listdir,
                     strong=(), exists=None):
    """the folder lines that make a client's paths (samples) the other side's: -> OrderedDict(left -> right), the
    lines most samples agree on. With targets (the other side's folders, e.g. the arrs' root folders) a sample matches
    a target of the same last folder; else (a torrent client's save paths) a folder under roots where the sample's
    tail exists (exists: the check, default isdir; a torrent's own file or folder name makes the match sure). The
    longest common tail wins, always keeping the sample's first folder on the left. strong: (sample,
    other side) pairs already known (an arr's Remote Path Mapping), counted three times. A left side two rights tie
    for is left out: nothing is guessed"""
    votes = collections.defaultdict(collections.Counter)

    def vote(sp, op, w=1):
        a, b = _pparts(sp), _pparts(op)
        k = min(_common_tail(a, b), len(a) - 1, len(b) - 1) if len(a) > 1 else 0
        if len(a) > 1 and k < 1:
            return
        if len(a) == 1 and (not b or b[-1] != a[0]):
            return
        left, right = _pjoin(a[:len(a) - k]), _pjoin(b[:len(b) - k])
        if right != "/":
            votes[left][right] += w
    for sp, op in strong:
        vote(sp, op, 3)
    cands = None if targets is not None else _folder_candidates(roots, isdir, listdir)
    for sp in list(dict.fromkeys(str(x) for x in samples or [] if x))[:FOLDER_SAMPLES]:
        a = _pparts(sp)
        if not a:
            continue
        if targets is None and sum(sum(c.values()) for c in votes.values()) >= 12:
            break                        # enough agree: no more stat calls on a share that may spin disks
        if targets is not None:
            hits = [t for t in targets if _pparts(t) and _pparts(t)[-1] == a[-1]]
            best = max((_common_tail(a, _pparts(t)) for t in hits), default=0)
            hits = [t for t in hits if _common_tail(a, _pparts(t)) == best]
            if len(hits) == 1:
                vote(sp, hits[0])
            continue
        for k in range(max(1, len(a) - 1), 0, -1):
            tail = "/".join(a[-k:])
            found = []
            for d in cands:
                try:
                    if (exists or isdir)(d.rstrip("/") + "/" + tail):
                        found.append(d)
                except OSError:
                    pass
            if len(found) == 1:
                vote(sp, found[0].rstrip("/") + "/" + tail)
                break
            if found:
                break                    # two folders hold it: not guessed
    out = collections.OrderedDict()
    for left in sorted(votes, key=len):
        top = votes[left].most_common(2)
        if len(top) > 1 and top[0][1] == top[1][1]:
            continue
        if any(left == x or left.startswith(x.rstrip("/") + "/") for x in out):
            continue                     # a shorter line already covers it
        out[left] = top[0][0]
    return out


def rpm_pairs(clients, samples, storage_map, isdir=os.path.isdir):
    """(sample, this container's path) for the samples an arr's Remote Path Mapping and the Folders (storage.path_map)
    turn into a folder this container sees: the arrs' own word for where the client's files are"""
    rpms = []
    for _n, (cli, app, _v) in (clients or {}).items():
        if app not in ("radarr", "sonarr"):
            continue
        for m in _safe_get(cli, "/remotepathmapping", []) or []:
            if isinstance(m, dict) and m.get("remotePath") and m.get("localPath"):
                rpms.append({str(m["remotePath"]): str(m["localPath"])})
    out = []
    for sp in list(dict.fromkeys(samples or []))[:FOLDER_SAMPLES]:
        arr = next((x for x in (_map_path(sp, r) for r in rpms) if x), sp)
        here = _map_path(arr, storage_map or {}) if storage_map else arr
        try:
            if here and isdir(here):
                out.append((sp, here))
        except OSError:
            pass
    return out


def folder_detect(model, clients, snap):
    """what folder-detect.json holds for the torrent clients: {id: {"save_paths", "proposal" {left: right},
    "set": the client's own path_map}}. Reads only: the snapshot already read, the arrs' Remote Path Mappings, and
    stat/listdir here"""
    st = model.c.get("storage") if isinstance(model.c.get("storage"), dict) else {}
    smap = {k: v for k, v in (st.get("path_map") or {}).items() if not str(k).startswith("_")}
    by, content = collections.defaultdict(list), collections.defaultdict(list)
    for t in (snap.get("torrents") or {}).values():
        if isinstance(t, dict) and t.get("save_path") and "/usenet" not in (str(t["save_path"]).lower() + "/"):
            sp = str(t["save_path"]).rstrip("/") or "/"
            by[tid(t)].append(sp)
            if t.get("name") and "/" not in str(t["name"]) and (t.get("progress") or 0) >= 1:
                content[tid(t)].append(sp.rstrip("/") + "/" + str(t["name"]))
    out = {}
    for cid, conf in torrent_block_confs(model):
        cnt = collections.Counter(by.get(cid) or [])
        paths = sorted(cnt, key=lambda x: -cnt[x])[:FOLDER_SAMPLES]
        # a finished torrent's own name is in one folder only, where a category folder ("movies") is in several
        samples = (content.get(cid) or [])[:FOLDER_SAMPLES] + paths
        prop = propose_path_map(samples, roots=FOLDER_ROOTS, strong=rpm_pairs(clients, paths, smap),
                                exists=os.path.exists) \
            if paths else {}
        out[cid] = {"save_paths": paths[:12], "proposal": dict(prop),
                    "set": {k: v for k, v in (conf.get("path_map") or {}).items() if not str(k).startswith("_")}}
    return out


def write_folder_detect(model, clients, snap):
    try:
        rep = {"at": now().isoformat(timespec="seconds"), "clients": folder_detect(model, clients, snap)}
        write_json_atomic(state_path(model, FOLDER_DETECT_REPORT), rep)
        return rep
    except Exception as e:                      # noqa: BLE001  a suggestion only: never stops the run
        print(f"  note: folder suggestions not worked out ({redact(str(e))[:120]})")
        return None


def cmd_torrent_audit(model, args):
    banner(model, "torrent-audit")
    pm, roots, clash = {}, [], []
    for _cid, qc in torrent_block_confs(model):   # every torrent server's path_map: one view of the folders
        for a, b in (qc.get("path_map") or {}).items():
            if not a.startswith("_"):
                if a in pm and pm[a] != b:
                    clash.append(a)
                pm[a] = b
        roots += list(qc.get("torrent_roots") or [])
    if not pm:
        print("torrent-audit needs qbit.path_map: {\"<path qBittorrent uses>\": \"<the same folder here>\"}, e.g. "
              "{\"/data\": \"/mnt/user/data/torrents\"} (or transmission/deluge/rtorrent.path_map). In the "
              "container, mount that folder read-only.")
        # 1.0.7: read the clients' save paths anyway (reads only) and work out the folders the page then suggests
        if torrent_block_confs(model):
            try:
                clients = connect(model, args.only)
            except (Exception, SystemExit):         # noqa: BLE001  the arrs' mappings only sharpen the suggestion
                clients = {}
            try:
                snap = qbit_snapshot(model, clients)
            except Exception as e:                  # noqa: BLE001
                snap = {"ok": False, "why": str(e)}
            if snap.get("torrents"):
                rep = write_folder_detect(model, clients, snap)
                for cid, x in ((rep or {}).get("clients") or {}).items():
                    for a, b in (x.get("proposal") or {}).items():
                        print(f"  suggested: {cid}.path_map {a} = {b} (from its torrents' save paths; the page's "
                              "card offers it)")
        return 2
    if clash:
        print(f"STOP: two torrent clients map {sorted(set(clash))} to different folders: give each its own path")
        return 2
    clients = connect(model, args.only)
    snap = qbit_snapshot(model, clients)
    if not snap["ok"]:
        print(f"STOP: {snap.get('label') or 'qBittorrent'} not read: {snap['why']}")
        return 2
    links = True
    try:
        par = [g for g in host_guards(model, dict({"max_cache_pct": 101}, **(model.c.get("sweep") or {})))
               if g["guard"] == "parity"]
        if par and par[0]["state"] == "wait" and not par[0].get("disabled"):
            links = False
            print((f"parity state unknown ({par[0]['detail']})" if str(par[0]["detail"]).startswith("cannot") else
                   "parity check running") +
                  ": hardlinks not checked this time (it would spin up every disk)")
    except Exception:
        pass
    write_folder_detect(model, clients, snap)
    rep = torrent_audit(snap, pm, roots or None, check_links=links)
    if rep["orphans"]:
        rep["orphans_doubt"] = _orphan_doubt(snap)          # 1.2.10: each row says which client wasn't asked
    rep.update(torrent_audit_clients(snap, clients, links))
    if links and "qbit" in (snap.get("clients") or {}):
        # what the qBittorrent buttons would act on; listed here, sent only from the page
        rep["qbit_candidates"] = qbit_candidates(snap, clients, qbit_writes_conf(model),
                                                 lib=qbit_library_guard(model, clients, snap, full=False), model=model)
    # 1.3.0 (F19-7): the categories in use, offered on Settings → Rules → Torrent jobs → Category moves
    rep["categories"] = sorted({str(t["category"])[:64] for _h, t in torrent_rows_all(snap) if t.get("category")})[:200]
    rep["seed_value"] = seed_value(snap)
    rep["at"] = now().isoformat(timespec="seconds")
    write_json_atomic(state_path(model, "torrent-audit.json"), rep)
    if rep["unread"]:
        print(f"  !! {shut_folders_words(rep['unread'], rep['unread_count'])}. What is in them is in no list below")
    if rep["stopped"]:
        print(f"SAFETY STOP: {rep['stopped']}")
    if rep.get("orphans_untold"):
        print(f"  !! files left behind are not listed: {rep['orphans_untold']}")
    if rep.get("orphans_doubt"):
        print(f"  !! {rep['orphans_doubt']}")
    for o in rep["orphans"][:60]:
        print(f"  ORPHAN {o['gb']:7.2f} GB {o['age_days']:4} d{' (hardlinked)' if o['hardlinked'] else ''}"
              f"{' (not all of it could be read)' if o.get('part') else ''}  {o['path']}")
    for b in rep["bait"][:30]:
        print(f"  BAIT   {b['mb']:7.1f} MB  {b['path']}")
    for x in rep["not_linked"][:60]:
        print(f"  NO HARDLINK {x['gb']:6.2f} GB [{x['category']}] {x['name']}")
    for g in rep["cross_seed"]["groups"][:60]:
        print(f"  CROSS-SEED ({', '.join(g['how'])}) {' | '.join(g['names'][:4])}")
    for x in rep["unregistered"][:60]:
        print(f"  UNREGISTERED [{x['category']}] {x['name']}: {x['message'][:90]}")
    for x in rep["orphan_torrents"][:60]:
        print(f"  ORPHAN TORRENT [{x['category']}] {x['name']} ({x['client']}): {x['why']}")
    for x in rep["untracked"][:60]:
        print(f"  UNTRACKED [{x['category']}] {x['name']} ({x['client']}): in an app category, no app queue or "
              "history entry")
    for x in rep["share_limits"]:
        print(f"  SHARE LIMIT {x['text']}")
    for note in rep["client_notes"]:
        print(f"  note: {note}")
    sv = rep["seed_value"]
    if sv["finished"]:
        print(f"  SEED VALUE {sv['finished']} finished torrent(s), {sv['gb']:.0f} GB held, {sv['uploaded_gb']:.0f} GB "
              f"uploaded; {sv['idle']} idle {SEED_IDLE_DAYS}+ days, {len(sv['low'])} of them uploading under "
              f"{SEED_LOW_PER_GB_MONTH:g} GB per GB a month")
        for x in sv["low"][:20]:
            print(f"    {x['size'] / 1e9:6.1f} GB  {x['per_gb_month']:.3f}/GB/month  idle {x['idle_days']:.0f} d  "
                  f"{x['tracker'] or '-'}  {x['name']}" + (f"  ({seeds_words(x)})" if seeds_words(x) else ""))
    qc = rep.get("qbit_candidates") or {}
    if qc:
        print("  qBittorrent buttons (the page, after a confirm" + ("" if qc.get("enabled") else
                                                                   "; off: qbit_writes.enabled") + "): " +
              ", ".join(f"{len(qc.get(k) or [])} {w}" for k, w in (
                  ("done_seeding", "done seeding"), ("unregistered", "unregistered"), ("skip_files", "with files to skip"),
                  ("tag_tracker", "to tag by tracker"), ("obsolete", "obsolete"))))
    print(f"\nTORRENT AUDIT: {len(rep['orphans'])} orphan(s) "
          f"({sum(o['gb'] for o in rep['orphans']):.1f} GB), {len(rep['bait'])} bait file(s), "
          f"{len(rep['not_linked'])} seeding without a hardlink, {len(rep['cross_seed']['groups'])} cross-seed "
          f"group(s), {len(rep['unregistered'])} unregistered, {len(rep['orphan_torrents'])} orphaned and "
          f"{len(rep['untracked'])} untracked torrent(s)"
          + (f", {plural_n(rep['unread_count'], 'folder')} not read" if rep["unread_count"] else "") + ". Nothing was changed.")
    return 1 if rep["stopped"] or rep["bait"] else 0


SEED_IDLE_DAYS = 30            # a finished torrent nobody downloaded from for this long earns its disk space poorly
SEED_LOW_PER_GB_MONTH = 0.05   # ... and one uploading under this many GB per GB stored per month


def last_seed(r):
    """a seed_value row nobody else seems to seed: the swarm's count can hold this client itself, so 1 is no other seed"""
    return _plain_int(r.get("seeds")) and 0 <= r["seeds"] <= 1


def seeds_words(r):
    """", no other seed seen" / ", 250 seeds in the swarm"; "" when the tracker's count isn't known"""
    if not _plain_int(r.get("seeds")) or r["seeds"] < 0:
        return ""
    return "no other seed seen" if last_seed(r) else f"{r['seeds']:,} seeds in the swarm"


def seed_value(snap, now_ts=None, limit=100):
    """report only: what each finished qBittorrent torrent earns for the space it holds. -> {"finished", "gb",
    "uploaded_gb", "idle": count idle SEED_IDLE_DAYS+, "low": [rows, least earning first]}. Each row: hash, name,
    category, tracker host, size, uploaded, per_gb (uploaded per GB stored), per_gb_month, idle_days, private, seeds (in the
    whole swarm; None: not known). A torrent nobody else seems to seed comes last: removing it may end it (1.3.0)"""
    now_ts = now_ts or time.time()
    out = {"finished": 0, "gb": 0.0, "uploaded_gb": 0.0, "idle": 0, "low": []}
    rows = []
    for h, t in (snap.get("torrents") or {}).items():
        if t.get("client_kind") or (t.get("progress") or 0) < 1:
            continue
        size, up = t.get("size") or 0, t.get("uploaded")
        if not _qb_num(size) or size <= 0 or not _qb_num(up):
            continue
        out["finished"] += 1
        out["gb"] += size / 1e9
        out["uploaded_gb"] += up / 1e9
        la = t.get("last_activity") if _qb_num(t.get("last_activity")) and t.get("last_activity") > 0 else None
        idle = (now_ts - la) / 86400 if la else None
        done = t.get("completion_on") if _qb_num(t.get("completion_on")) and t.get("completion_on") > 0 else None
        months = max(1 / 30, (now_ts - done) / 86400 / 30) if done else None
        per_gb = up / size
        row = {"hash": h, "name": t.get("name"), "category": t.get("category"),
               "tracker": _tracker_host(t.get("tracker")) or "", "size": size, "uploaded": up,
               "per_gb": round(per_gb, 3), "per_gb_month": round(per_gb / months, 3) if months else None,
               "idle_days": round(idle, 1) if idle is not None else None, "private": t.get("private"),
               "seeds": t["num_complete"] if _plain_int(t.get("num_complete")) and t["num_complete"] >= 0 else None}
        if idle is not None and idle >= SEED_IDLE_DAYS:
            out["idle"] += 1
            if row["per_gb_month"] is not None and row["per_gb_month"] < SEED_LOW_PER_GB_MONTH:
                rows.append(row)
    out["low"] = sorted(rows, key=lambda r: (last_seed(r), r["per_gb_month"], -r["size"]))[:limit]
    out["low_marks"] = cut_marks("seed", rows, limit)
    out["gb"], out["uploaded_gb"] = round(out["gb"], 1), round(out["uploaded_gb"], 1)
    return out


def torrent_audit_clients(snap, clients, links=True, history_has=None):
    """torrent-audit's client-side sections, all report only: cross-seeded groups, unregistered (dead) torrents,
    untracked and orphaned torrents, and share limits below an indexer's seed target. links False (a parity check
    is running): nothing that walks the torrent folders runs."""
    out = {"cross_seed": {"groups": [], "unknown": 0}, "unregistered": [], "untracked": [], "orphan_torrents": [],
           "share_limits": [], "client_notes": []}
    out["unregistered"] = [x for x in tracker_errors(snap, None, limit=TORRENT_HYGIENE_LOOKUPS)
                           if x["kind"] == "unregistered"]
    targets = {}
    for n, (cli, app, ver) in sorted(clients.items()):
        got = _seed_targets(cli)
        if got is None:
            out["client_notes"].append(f"{n}: seed targets not read")
        for ix, v in (got or {}).items():
            targets[(n, ix)] = v[:2]
    out["share_limits"] = share_limit_findings(snap, targets)
    if not links:
        out["client_notes"].append("parity check running: cross-seeds and orphaned torrents not checked")
        return out
    out["cross_seed"] = cross_seed_groups(snap)
    tracked = set()
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            q = queue_read(cli, app)
            tracked |= {str(r.get("downloadId") or "").lower() for r in q.get("records") or []}
            if queue_truncated(q):
                raise RuntimeError("the queue is longer than this tool reads")
        except Exception as e:
            out["client_notes"].append(f"{n}: queue not read ({str(e)[:80]})")
            tracked = None
            break
    hy = torrent_hygiene(snap, tracked, history_has or arr_history_lookup(clients))
    out.update(untracked=hy["untracked"], orphan_torrents=hy["orphans"])
    if hy["note"]:
        out["client_notes"].append(hy["note"])
    if hy["not_checked"]:
        out["client_notes"].append(f"{hy['not_checked']} torrent(s) not looked up in Radarr and Sonarr's history "
                                   f"(limit {TORRENT_HYGIENE_LOOKUPS} a run)")
    if out["cross_seed"]["unknown"]:
        out["client_notes"].append(f"{out['cross_seed']['unknown']} torrent(s) not checked for cross-seeds (path "
                                   "outside the path_map, or files not readable here)")
    return out


# ================================================================= upgrade ledger and loop detector (read-only)
def _codec_of(title, model):
    return "x265" if re.search(model.rx("x265"), title or "", re.I) else \
        "x264" if re.search(model.rx("x264"), title or "", re.I) else "?"


# a rank by its own word in the name: the arr's other rank formats (TRaSH's "WEB Tier 01", an older "x265 Tier 6 (…)")
_RANK_WORD_RX = re.compile(r"\bTier\b|\bLQ\b")


def rank_format_names(d):
    """the names of the real rank formats in the tier data d, best first: x265 (each one's older names too), then
    x264. A bonus ("x265 Bluray source") is never one of them (1.1.3, A4)"""
    d = d if isinstance(d, dict) else {}
    out = []
    for blk in ("x265_tiers", "cartoon_tiers"):
        for v in (d.get(blk) or {}).values():
            if isinstance(v, dict) and v.get("cf"):
                out += [v["cf"]] + list(v.get("adopt") or [])
    return list(dict.fromkeys(out + ["HEVC WEB-DL (untouched)"] + list((d.get("x264_tier_cf") or {}).values())))


def rank_of_formats(names, ranks):
    """the one rank among a release's format names, or None: a format of ranks (rank_format_names, best first), a rank
    of the owner's own, else a name that says Tier or LQ (never a Large x264 size rule)"""
    names = [str(x) for x in names or []]
    hit = [c for c in ranks if c in names] or [c for c in names if c.startswith(CUSTOM_TIER_PREFIX)] or \
        [c for c in names if _RANK_WORD_RX.search(c) and not c.startswith("Large")]
    return hit[0] if hit else None


def _arr_score(ev, ranks):
    """(score, rank) the arr recorded on a history event, or None when it recorded none. ranks: rank_format_names"""
    if not ev or ev.get("customFormatScore") is None:
        return None
    return ev["customFormatScore"], rank_of_formats(
        [c.get("name") for c in ev.get("customFormats") or [] if isinstance(c, dict) and c.get("name")], ranks)


def _arr_formats(ev):
    """the names of the custom formats the arr recorded on a history event, sorted; None when it recorded no score"""
    if not ev or ev.get("customFormatScore") is None:
        return None
    return sorted({str(c.get("name"))[:60] for c in ev.get("customFormats") or [] if isinstance(c, dict) and
                   c.get("name")})


def _size(ev):
    try:
        v = int(((ev or {}).get("data") or {}).get("size") or 0)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def fmt_bytes_signed(b):
    """12.3 GB, or -1.2 GB when the library grew"""
    return f"{b / 1e12:.2f} TB" if abs(b) >= 1e12 else f"{b / 1e9:.1f} GB" if abs(b) >= 1e8 else f"{b / 1e6:.0f} MB"


def _swaps(rs):
    """the replacements in ledger rows -> [(old bytes, new bytes)], each file counted once however many episodes it
    holds (mark_shared_files): rows that share a new or an old file are one replacement"""
    of, swaps = {}, []
    for r in rs:
        ids = [(k, r.get("instance"), r[k]) for k in ("one_file", "one_old") if r.get(k)]
        hit = list({id(of[i]): of[i] for i in ids if i in of}.values())
        s = hit[0] if hit else {"old": 0, "new": 0, "ids": set()}
        if not hit:
            swaps.append(s)
        for o in hit[1:]:                # this row joins two: they are one replacement
            s["old"], s["new"] = s["old"] + o["old"], s["new"] + o["new"]
            s["ids"] |= o["ids"]
            swaps = [x for x in swaps if x is not o]
        for k, field in (("old_size", "one_old"), ("size", "one_file")):
            i = (field, r.get("instance"), r.get(field))
            if not r.get(field) or i not in s["ids"]:
                s["old" if k == "old_size" else "new"] += r[k]
        s["ids"].update(ids)
        for i in s["ids"]:
            of[i] = s
    return [(s["old"], s["new"]) for s in swaps]


def _space_of(rs):
    sw = _swaps(rs)
    g = [(o, n) for o, n in sw if n > o]
    return {"saved": sum(o - n for o, n in sw), "grew": len(g), "grew_bytes": sum(n - o for o, n in g),
            "sized": len(sw)}


def space_saved(rows, days, at=None):
    """{days: {saved, grew, grew_bytes, sized, up, other}} over the replacements with both sizes (every import that
    replaced a file: upgrades, downgrades and same-score swaps): saved is old minus new summed (negative when the
    replacements grew the library); grew counts the replacements that made a file larger. up: the same four numbers
    for the real upgrades only (a higher score), other: for the rest (downgrades, same score, score unknown)"""
    at = at or utcnow()
    out = {}
    for d in days:
        cut = (at - datetime.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%S")
        rs = [r for r in rows if r.get("old_size") and r.get("size") and str(r.get("date") or "") >= cut]
        out[str(d)] = dict(_space_of(rs), up=_space_of([r for r in rs if r.get("change") == "up"]),
                           other=_space_of([r for r in rs if r.get("change") != "up"]))
    return out


SWAP_DAYS, SWAP_PAIRS_MIN = 30, 20       # x264 to x265 swaps: the days counted, and how many before sizes are shown


def x265_swaps(rows, days, at=None):
    """the x264 files an x265 file really replaced in the last days (SWAP_DAYS at most), whoever grabbed it, both sizes
    known: {"days", "files", "old_bytes", "new_bytes"}, a file counted once however many episodes it holds. "unsized": the
    replacements left out because a size isn't known. Kept beside the estimate to check it;
    only Free up space turns it into an amount, called a guess, from SWAP_PAIRS_MIN on (space_steps)"""
    days = max(1, int(min(days, SWAP_DAYS)))
    got = [r for r in newer_than(rows, days * 24, at) if r.get("codec") == "x265" and r.get("old_codec") == "x264"]
    sw = _swaps([r for r in got if r.get("old_size") and r.get("size")])
    every = _swaps([dict(r, old_size=r.get("old_size") or 0, size=r.get("size") or 0) for r in got])
    return {"days": days, "files": len(sw), "unsized": max(0, len(every) - len(sw)), "old_bytes": sum(o for o, _n in sw), "new_bytes": sum(n for _o, n in sw)}


# 1.1.8: what stands beside "space saved", on the pages (service.py uses these) and in upgrade-report's output
SAME_DISK_BYTES = 10 * 10 ** 9      # free-space readings this close (or SAME_DISK_SHARE of them) are one disk
SAME_DISK_SHARE = 0.002


def same_disk_groups(lib_free):
    """[(free bytes, [library, ...])] from {library: free bytes}: readings within max(10 GB, 0.2%) of the group's
    first (largest) one are one disk (R19-01: each audit reads a shared array minutes apart, so the bytes never
    match exactly). The group's free space is its largest reading; names sorted. Readings that are
    not positive numbers are left out"""
    vals = sorted(((f, str(n)) for n, f in (lib_free or {}).items()
                   if isinstance(f, (int, float)) and not isinstance(f, bool) and f > 0), key=lambda x: (-x[0], x[1]))
    groups = []
    for f, n in vals:
        g = groups[-1] if groups else None
        if g and g[0] - f <= max(SAME_DISK_BYTES, SAME_DISK_SHARE * g[0]):
            g[1].append(n)
        else:
            groups.append((f, [n]))
    # in name order, as the rows always were (a group sits where its first name does)
    return sorted(((f, sorted(ns)) for f, ns in groups), key=lambda g: g[1][0])


JUMP_TIMES = 5                      # a rise in free space this many times the usual daily change is a jump...
JUMP_SHARE = 0.02                   # ...when it is also at least this share of the free space there was...
JUMP_BYTES = 20 * 10 ** 9           # ...and this many bytes


def free_jumps(points):
    """the indexes in [(unix time, free bytes)] where free space jumped up far more than the disk's usual daily change:
    a disk was added, or a big clean-up. A rise over a gap in the history is measured per day of it"""
    day = {}
    for i, (t, _y) in enumerate(points):
        day[int(t // 86400)] = i                                     # each day's last reading
    ends = [points[i] for _d, i in sorted(day.items())]
    usual = [(a[0], b[0], abs(b[1] - a[1]) / max(1.0, (b[0] - a[0]) / 86400)) for a, b in zip(ends, ends[1:])]
    out = []
    for i in range(1, len(points)):
        (t0, y0), (t1, y1) = points[i - 1], points[i]
        up = (y1 - y0) / max(1.0, (t1 - t0) / 86400)
        if up < max(JUMP_BYTES, JUMP_SHARE * y0):
            continue
        rest = sorted(d for a, b, d in usual if not (a < t1 and b > t0))    # the other days' changes
        if rest and up > JUMP_TIMES * rest[len(rest) // 2]:
            out.append(i)
    return out


DROP_SHARE = 0.10                   # with no total to compare, a drop this big a share of the free space is a jump too
RESIZE_SHARE = 0.01                 # the disk's total size changed: by this share and RESIZE_BYTES (a ZFS or btrfs
RESIZE_BYTES = 20 * 10 ** 9         # share's total moves a little every day)


RESIZE_STILL_NIGHTS = 3             # a real disk's total stays the same to the byte: so many nights must show it...
RESIZE_STEPS = 2                    # ...with at most so many steps in the readings


def size_steps(totals):
    """1.1.8 (RCB-1): where a disk was really added, removed or replaced -> ([index], drifts). totals: each night's total
    bytes, None when not known. A clear step only: one big change of a total that otherwise stands still. A total that
    moves along with use, by however little (a ZFS dataset's is its own files plus the pool's free space), drifts: no step in it.
    1.1.9 (RCC-1): so does one that went down in two steps: on a quiet pool those are two big writes, and two disks removed
    within the readings are rare. A false alert after two real removals is the price; it ends as free space holds"""
    known = [(i, t) for i, t in enumerate(totals) if isinstance(t, (int, float)) and t > 0]
    steps, still, small = [], 0, 0
    for (_i, a), (k, b) in zip(known, known[1:]):
        if a == b:
            still += 1
        elif abs(b - a) >= max(RESIZE_BYTES, RESIZE_SHARE * a):
            steps.append(k)
        else:
            small += 1
    val, before = dict(known), {k: a for (_i, a), (k, _b) in zip(known, known[1:])}
    drifts = small > 0 or len(steps) > RESIZE_STEPS or sum(val[k] < before[k] for k in steps) > 1
    return ([] if drifts or still < RESIZE_STILL_NIGHTS else steps), drifts


SAME_NIGHT = 6 * 3600               # two libraries' readings this close are one night's
BORROW_NIGHTS = 3                   # as many nights must show the same free space before a total is borrowed...
BORROW_SHARE = 0.01                 # ...to this share of it...
BORROW_ALIKE = 5                    # ...and changes that differ by at most a fifth of their size


def borrow_totals(by):
    """1.1.9 (RCC-3): a library whose app never lists its disk gets the total of a library on the same disk, so a removed
    disk is no trend for one of them and none for the other. by: {library: [(unix time, free bytes, total or None)]}, a
    copy with the totals filled in back. The same disk: on every night both were read, the last one and BORROW_NIGHTS in all,
    the free space was the same (same_disk_groups' tolerance, and BORROW_SHARE of it at most), and it moved alike from
    night to night: two disks can have as much free, and even keep it, but don't change together. Any doubt: no total"""
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)                        # noqa: E731
    out = dict(by)
    lenders = {n: [p for p in pts if num(p[1])] for n, pts in by.items() if any(p[2] for p in pts)}
    for n, pts in by.items():
        mine = [p for p in pts if num(p[1])]
        if n in lenders or len(mine) < BORROW_NIGHTS:
            continue
        for other in sorted(lenders):
            pair = [(p, min(lenders[other], key=lambda q, t=p[0]: abs(q[0] - t))) for p in mine]
            pair = [(p, q) for p, q in pair if abs(p[0] - q[0]) <= SAME_NIGHT]
            if len(pair) < BORROW_NIGHTS or pair[-1][0] is not mine[-1] or any(
                    abs(p[1] - q[1]) > min(BORROW_SHARE * min(p[1], q[1]),
                                           max(SAME_DISK_BYTES, SAME_DISK_SHARE * max(p[1], q[1]))) for p, q in pair):
                continue
            moved = [(b[0][1] - a[0][1], b[1][1] - a[1][1]) for a, b in zip(pair, pair[1:])]
            size = sum(abs(x) for x, _y in moved)
            if any(p[1] != q[1] for p, q in pair) and not (size and size >= BORROW_ALIKE * sum(abs(x - y) for x, y in moved)):
                continue
            got = {p[0]: q[2] for p, q in pair}
            out[n] = [(p[0], p[1], got.get(p[0])) for p in pts]
            break
    return out


def disk_breaks(points):
    """1.1.8: where a disk's readings [(unix time, free bytes, total bytes or None)] stop being one line -> [(index,
    kind)]. "size": a disk was added, removed or replaced (size_steps). "up": free space jumped up (free_jumps: a
    wiped pool or a big clean-up; a disk added, when the total isn't known). "down": free space dropped at once and the
    total can't say why (perhaps a disk removed); with one total on both sides, or one that drifts, a drop is real use"""
    pts = [(p[0], p[1]) for p in points]
    tot = [p[2] if len(p) > 2 and isinstance(p[2], (int, float)) and p[2] > 0 else None for p in points]
    ups, (steps, drifts) = set(free_jumps(pts)), size_steps(tot)
    per_day = [(b[1] - a[1]) / max(1.0, (b[0] - a[0]) / 86400) for a, b in zip(pts, pts[1:])]
    # a night without a total: the one before it counts, when the next known one is the same (R3-4)
    after, ahead = [None] * len(tot), None
    for i in range(len(tot) - 1, -1, -1):
        after[i] = ahead = tot[i] if tot[i] is not None else ahead
    out, was = [], tot[0] if tot else None
    for i in range(1, len(pts)):
        same = was is not None and after[i] is not None and abs(after[i] - was) < max(RESIZE_BYTES, RESIZE_SHARE * was)
        was = tot[i] if tot[i] is not None else was
        if i in steps:
            out.append((i, "size"))
        elif i in ups:
            out.append((i, "up"))
        elif not (same or drifts) and -per_day[i - 1] >= max(JUMP_BYTES, DROP_SHARE * pts[i - 1][1]):
            rest = sorted(abs(d) for k, d in enumerate(per_day) if k != i - 1)
            if rest and -per_day[i - 1] > JUMP_TIMES * rest[len(rest) // 2]:
                out.append((i, "down"))
    return out


def _day_words(s):
    """'2026-11-20…' -> 'Nov 20' (another year: 'Nov 20 2025'), as the pages say a day"""
    try:
        d = datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return str(s)[:10]
    return f"{d:%b} {d.day}" + (f" {d.year}" if d.year != now().year else "")


SPACE_WHY = ("Free space can go down even though replacements saved space: a replaced file takes up room until it leaves "
             "the Recycle Bin and stops seeding, and new downloads fill the disk too.")


def free_readings(state_dir, since):
    """{library: [(local time, free bytes, total bytes or None)]} from the audit history (state/history) since a local
    time, oldest first. A line or a number that can't be read is left out"""
    d, by = os.path.join(state_dir, "history"), collections.defaultdict(list)
    num = lambda x: x if isinstance(x, (int, float)) and not isinstance(x, bool) else None        # noqa: E731
    try:
        names = sorted(f for f in os.listdir(d) if re.match(r"^\d{4}-\d{2}\.jsonl\Z", f))
    except OSError:
        return by
    for f in names:
        if f[:7] < f"{since - datetime.timedelta(days=1):%Y-%m}":
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                got = fh.readlines()
            for line in got:
                try:
                    r = json.loads(line)
                    t = datetime.datetime.fromisoformat(str(r["at"]))
                    t = zone_local(t) if t.tzinfo is None else t.astimezone().replace(tzinfo=None)
                except (ValueError, KeyError, TypeError, OverflowError):
                    continue
                if t >= since and isinstance(r.get("instance"), str) and num(r.get("free_bytes")) is not None:
                    by[r["instance"]].append((t, r["free_bytes"], num(r.get("total_bytes"))))
        except OSError:
            continue
    for rows in by.values():
        rows.sort(key=lambda r: r[0])
    return by


FREE_BACK_DAYS = 40                 # a library last read within this many days still has a disk to count


def free_change(state_dir, days, end, only=None):
    """1.1.8: how much the free space changed in the `days` before `end` (local time), from the audit history:
    {"bytes", "since", "jump", "kind"}. A disk added, removed, replaced or wiped in that time (disk_breaks) is no space
    won or used: every disk is then counted from after it, jump is its day and kind what happened (bytes None: no
    reading since). Each disk counts once (same_disk_groups). bytes None: not known, because a disk has no reading near
    the start or the end; since: then the day of the first reading, when the history starts too late, or None; unread:
    the libraries whose own disk has no reading near the end, with the day of the last. only: the libraries to read"""
    day = lambda t: f"{t:%Y-%m-%d}"                                                                # noqa: E731
    start, slack = end - datetime.timedelta(days=days), max(1.5, days / 10)
    reach = start - datetime.timedelta(days=10)
    every = {n: rows for n, rows in free_readings(state_dir, min(reach, end - datetime.timedelta(days=FREE_BACK_DAYS))).items()
             if only is None or n in only}
    by = {n: got for n, rows in every.items() if (got := [r for r in rows if r[0] >= reach])}

    def near(rows, when, slack_days):
        i = min(range(len(rows)), key=lambda k: abs(rows[k][0] - when))
        return i if abs(rows[i][0] - when) <= datetime.timedelta(days=slack_days) else None
    ends = {n: i for n, rows in by.items() if (i := near(rows, end, 1.5)) is not None}
    unread = {}
    for n, rows in every.items():                # not read lately: its disk is counted only if a library that was shares it
        t, f, _tot = min(rows, key=lambda r: (r[0] > end, abs(r[0] - end)))
        if n not in ends and t <= end and not any(
                (i := near(every[x], t, 1)) is not None and
                abs(every[x][i][1] - f) <= max(SAME_DISK_BYTES, SAME_DISK_SHARE * max(f, every[x][i][1])) for x in ends):
            unread[n] = day(t)
    if unread and ends:
        return {"bytes": None, "since": None, "unread": unread}
    free = {n: by[n][i][1] for n, i in ends.items()}
    full = sorted(n for n, f in free.items() if f <= 0)              # same_disk_groups leaves a full disk out
    disks = [ns for _f, ns in same_disk_groups(free)] + ([full] if full else [])
    parts, last = [], None
    for ns in disks:
        n, i0 = next(((n, i) for n in ns if (i := near(by[n], start, slack)) is not None), (None, None))
        if n is None:
            first = min(by[x][0][0] for x in ns)
            return {"bytes": None, "since": day(first) if first > start else None}
        rows = by[n][:ends[n] + 1]
        br = [(i, k) for i, k in disk_breaks([(t.timestamp(), f, tot) for t, f, tot in rows]) if i > i0]
        if br:
            i0 = br[-1][0]
            if last is None or rows[i0][0] > last[0]:
                last = (rows[i0][0], br[-1][1], i0 == ends[n])
        parts.append((rows, i0, free[n]))
    total = 0
    for rows, i0, now_free in parts:             # R3-3: one period for every disk, from the last jump on any of them
        if last:
            i = near(rows, last[0], 1.5)
            if i is None:
                return {"bytes": None, "since": None, "jump": day(last[0]), "kind": last[1]}
            i0 = max(i0, i)
        total += now_free - rows[i0][1]
    return {"bytes": total if disks and not (last and last[2]) else None, "since": None,
            "jump": day(last[0]) if last else None, "kind": last[1] if last else None}


def recycle_bins_total(rep, lib=None):
    """1.1.8: what the Recycle Bins hold, from the storage report: {"bytes", "at", "missing", "part"}. bytes None:
    not known (no folder check yet, or no bin it could measure). at: when they were measured. missing: the libraries
    whose bin could not be measured. part: the folder check stopped early or couldn't read all of a bin, so it is at least
    this much. Two libraries
    on one folder, or a bin inside another's, count once. lib: that one's only. 1.3.0 (F8-4): a file counts once under any
    path (again_gb), and "linked" is there when some have a hardlink outside the bins: those bytes are not in "bytes"."""
    fs = rep.get("fs") if isinstance(rep, dict) and isinstance(rep.get("fs"), dict) else {}
    kept = fs.get("kept_at")
    out = {"bytes": None, "at": None, "missing": [], "part": bool(fs.get("stopped"))}
    if fs.get("ran") is False and not kept:
        return out
    got, once, linked, once_seen = {}, 0, 0, False
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0      # noqa: E731
    for n, b in sorted((fs.get("recycle_bins") if isinstance(fs.get("recycle_bins"), dict) else {}).items()):
        if not isinstance(b, dict) or (lib and n != lib):
            continue
        if isinstance(b.get("gb"), (int, float)) and not isinstance(b["gb"], bool):
            if "again_gb" in b:
                once += b["gb"] - (0 if lib else num(b["again_gb"]))
                linked += num(b.get("linked_gb")) - (0 if lib else num(b.get("again_linked_gb")))
                once_seen = True
            else:                                       # a report from before 1.3.0: by the apps' paths
                got[str(b.get("path") or n).rstrip("/") + "/"] = b["gb"]
            out["part"] = out["part"] or b.get("part") is True
        else:
            out["missing"].append(str(n))
    if got or once_seen:
        out["bytes"] = round((once + sum(g for p, g in got.items() if not any(p != q and p.startswith(q) for q in got))) * 1e9)
        out["at"] = kept or rep.get("at")
    if linked > 0:
        out["linked"] = round(linked * 1e9)
    return out


FREE_JUMP_WORDS = {"size": "the disk's total size changed (a disk added, removed or replaced)",
              "up": "free space jumped up (a disk added, or a lot cleaned up)",
              "down": "free space dropped at once (a disk removed, or a lot copied in)"}


def free_change_words(c, short=False):
    """free_change's answer in words: "300.0 GB less", "1.20 TB more", "about the same", "not known (…)", and after a
    jump "300.0 GB less since Dec 22, when the disk's total size changed (…)". short: without the reasons"""
    b = c.get("bytes") if isinstance(c, dict) else None
    j = c.get("jump") if isinstance(c, dict) else None
    if j:
        why = FREE_JUMP_WORDS.get(c.get("kind"), FREE_JUMP_WORDS["up"])
        if b is None:
            return "not known yet" if short else f"not known yet, because on {_day_words(j)} {why}"
        return free_change_words({"bytes": b}) + f" since {_day_words(j)}" + ("" if short else f", when {why}")
    if b is None and short:
        return "not known"
    if b is None and c and c.get("unread"):
        return "not known (no reading of " + ", ".join(
            f"{n} since {_day_words(d)}" for n, d in sorted(c["unread"].items())[:6]) + ")"
    if b is None:
        since = c.get("since") if isinstance(c, dict) else None
        return f"not known (first reading {_day_words(since)})" if since else "not known (no reading)"
    if abs(b) < 5e7:
        return "about the same"
    return f"{fmt_bytes_signed(abs(b))} {'more' if b > 0 else 'less'}"


def recycle_bins_words(b):
    """recycle_bins_total's answer in words: "546.2 GB (Dec 22)", or "not known (…)" """
    if not isinstance(b, dict) or b.get("bytes") is None:
        return "not known (the Storage check hasn't measured one)"
    more = f", not measured for {', '.join(b['missing'][:6])}" if b.get("missing") else ""
    day = _day_words(b["at"]) if b.get("at") else "day not known"
    also = f", and {fmt_bytes_signed(b['linked'])} that emptying them won't free: it is also linked elsewhere" if b.get("linked") else ""
    return f"{'at least ' if b.get('part') else ''}{fmt_bytes_signed(b['bytes'])} ({day}{more}){also}"


def space_beside_short(sb, days):
    """(the change in free space, the Recycle Bins) as a few words each, "not known" where either is, for one line"""
    free = (sb.get("free") if isinstance(sb, dict) else None) or {}
    bins = ((sb.get("bins") if isinstance(sb, dict) else None) or {}).get("bytes")
    return free_change_words(free.get(str(days)), short=True), \
        "not known" if bins is None else fmt_bytes_signed(bins)


def space_beside_words(sb, days=None):
    """1.1.8: the sentences that stand beside every "space saved" number: the change in free space over the same days
    and what the Recycle Bins hold, as plain text. sb: Service.space_beside's; days: the windows to say"""
    if not isinstance(sb, dict):
        return []
    free = sb.get("free") if isinstance(sb.get("free"), dict) else {}
    ds = [str(d) for d in (days or sorted(free, key=int)) if str(d) in free]
    out = []
    if ds:
        head = "Free space" + (" on its disk" if sb.get("lib") else "") + " over the same "
        said = {free_change_words(free[d]) for d in ds}
        # R4-5: one jump (or one reason it isn't known) for every window is said once
        once = len(ds) > 1 and len(said) == 1 and all(free[d].get("jump") or free[d].get("bytes") is None for d in ds)
        out.append(head + (f"time: {said.pop()}" if once else f"{ds[0]} days: {free_change_words(free[ds[0]])}" if len(ds) == 1 else
                           "time: " + " · ".join(f"{d} days, {free_change_words(free[d])}" for d in ds)) + ".")
    out.append(("Its Recycle Bin holds: " if sb.get("lib") else "The Recycle Bins hold: ") + recycle_bins_words(sb.get("bins")) + ".")
    return out


def sweep_yield(rows, hist, window_days=3):
    """which imports the sweep earned: an import of an item the sweep searched (or grabbed) in the window_days
    before it. -> {searches, grabbed, upgrades, new, earned: [row keys], saved, lanes}. A lane's "earned" counts imports
    (a season search's are one an episode), its "worked" the searches that led to at least one: the rate and the
    suggestion go by those. A row that says what asked for the release (its "source", 1.3.0) counts only when that was
    such a search: a release the RSS feed brought in those days is none of the search's work"""
    by = collections.defaultdict(list)
    searches = grabbed = 0
    lanes = collections.defaultdict(lambda: {"searches": 0, "grabbed": 0, "earned": 0, "worked": 0})
    worked, sized = set(), []
    for h in hist:
        if not h.get("instance"):
            continue
        searches += 1
        grabbed += h.get("result") == "grabbed"
        ln = lanes[str(h.get("lane") or "?")]
        ln["searches"] += 1
        ln["grabbed"] += h.get("result") == "grabbed"
        by[(h["instance"], str(h.get("id")), str(h.get("season") if h.get("season") is not None else ""))].append(
            (str(h.get("at") or "")[:19], str(h.get("lane") or "?"), searches,
             RESULT_SOURCES["grabbed"] if h.get("result") == "grabbed" else RESULT_SOURCES["searched"]))
    out = {"searches": searches, "grabbed": grabbed, "upgrades": 0, "new": 0, "saved": 0, "earned": []}
    for r in rows:
        if r.get("change") not in ("up", "new"):
            continue
        d = str(r.get("date") or "")[:19]
        try:
            lo = (datetime.datetime.fromisoformat(d) - datetime.timedelta(days=window_days)).isoformat()
        except ValueError:
            continue
        k = (r.get("instance"), str(r.get("item")), str(r.get("season") if r.get("season") is not None else ""))
        hits = [(ln, i) for t, ln, i, src in by.get(k, []) if lo <= t <= d and r.get("source") in (None, *src)]
        if hits:
            lanes[hits[-1][0]]["earned"] += 1
            if hits[-1][1] not in worked:
                worked.add(hits[-1][1])
                lanes[hits[-1][0]]["worked"] += 1
            out["upgrades" if r["change"] == "up" else "new"] += 1
            out["earned"].append(f"{r.get('instance')}:{r.get('key')}:{d}")
            if r.get("old_size") and r.get("size"):
                sized.append(r)
    out["saved"] = sum(o - n for o, n in _swaps(sized))
    out["lanes"] = {k: dict(v, rate=round(v["worked"] / v["searches"], 4) if v["searches"] else None,
                            suggest=lane_suggestion(v)) for k, v in sorted(lanes.items())}
    return out


def upgrades_by(rows, earned):
    """1.3.0 (M3-1): what brought the upgrades in: {"rss", "search", "hand", "other": how many}. earned: sweep_yield's, as
    a release the upgrade search picks and grabs itself has a hand pick's source in the app's history"""
    out, mine = {"rss": 0, "search": 0, "hand": 0, "other": 0}, set(earned)
    for r in rows:
        if r.get("change") != "up":
            continue
        s = r.get("source")
        out["rss" if s == "Rss" else
            "search" if s in RESULT_SOURCES["searched"] or f"{r.get('instance')}:{r.get('key')}:{str(r.get('date') or '')[:19]}" in mine
            else "hand" if s in RESULT_SOURCES["grabbed"] else "other"] += 1
    return out


LANE_SUGGEST_MIN = 50          # searches in a lane before a cap is suggested: fewer says nothing either way


def lane_suggestion(v):
    """a hint for sweep.lanes from how many of one lane's searches led to an import, or "" (too few searches to say)"""
    s, e = v.get("searches") or 0, v.get("worked") or 0
    if s < LANE_SUGGEST_MIN:
        return ""
    rate = e / s
    if rate < 0.02:
        return "under 1 search in 50 led to an import: lower this lane's cap and give the searches to a lane that imports"
    if rate >= 0.2:
        return "1 search in 5 or more led to an import: this lane earns its searches; raise its cap if indexers allow"
    return ""


REPACK_RE = re.compile(r"\b(Repack|Proper|Rerip)\d?\b|\bREAL[ ._-](PROPER|REAL)\b", re.I)


UPGRADE_GAP_DEFAULT = 100     # the upgrade step a drop must reach to count as "Replaced with worse" (1.1.2, 68)


def _imported_name(ev, release):
    """the file name an import became (its importedPath's last part), else the release title as an .mkv: a stored file
    is scored by its file name, as audit scores it (files-only formats need it)"""
    p = str(((ev or {}).get("data") or {}).get("importedPath") or "").replace("\\", "/")
    b = os.path.basename(p)
    if b and ARR_MEDIA_EXT_RX.search(b):
        return b
    return release if ARR_MEDIA_EXT_RX.search(release or "") else (release or "") + ".mkv"


def _profile_gaps(cli):
    """{quality profile id: its minUpgradeFormatScore} from the arr (one read), {} when it can't be read"""
    try:
        ps = cli.get("/qualityprofile") or []
    except Exception:                    # noqa: BLE001  only the gap's default is used then
        return {}
    out = {}
    for p in ps if isinstance(ps, list) else []:
        if isinstance(p, dict) and isinstance(p.get("id"), int) and isinstance(p.get("minUpgradeFormatScore"), int) \
                and not isinstance(p.get("minUpgradeFormatScore"), bool):
            out[p["id"]] = max(1, p["minUpgradeFormatScore"])
    return out


ORIGIN_READS_MAX = 150        # movies or episodes whose own history one library's upgrade report may read, for old_origin
REPLACED_WITHIN = 6 * 3600    # seconds between a file's "deleted: upgrade" record and the import that replaced it


def old_origin(evs, imp, old, app, key):
    """1.1.3: the import event the file `old` (its "deleted: upgrade" record) came from, out of one title's history
    `evs`: the newest import before `imp` (the import that replaced it), as long as nothing says that file was another
    one: no delete in between but `old` itself, and the same size when both are known. None when it can't be told"""
    imp_t = ("downloadFolderImported", 3)
    del_t = ("movieFileDeleted", 6) if app == "radarr" else ("episodeFileDeleted", 5)
    idk = "movieId" if app == "radarr" else "episodeId"
    when = lambda e: str(e.get("date") or "")                                   # noqa: E731
    mine = [e for e in evs or [] if isinstance(e, dict) and e.get(idk) == key and when(e)]
    before = [e for e in mine if e.get("eventType") in imp_t and when(e) < when(imp)
              and (not imp.get("downloadId") or e.get("downloadId") != imp.get("downloadId"))]
    if not old or not before:
        return None
    src = max(before, key=when)
    if any(e.get("eventType") in del_t and when(src) < when(e) < when(imp) and
           (when(e), e.get("sourceTitle")) != (when(old), old.get("sourceTitle")) for e in mine):
        return None
    a, b = _size(src), _size(old)
    if a and b and abs(a - b) > max(a, b) * 0.01:
        return None                      # changed on disk since, or another file
    return src if str(src.get("sourceTitle") or "").strip() else None


def _tool_labeled(name):
    """is this file name's group a label the tool set itself (LEGACY264 …)? The name is what the arr goes by then"""
    return any(re.search(rf"-{lab}(?:\.\w+)?\Z", str(name or "")) for lab in LABEL_GROUPS)


def replaced_origins(evs, app):
    """1.1.3 (LIB-1): a title's own history `evs` -> {index of a "deleted: upgrade" record in evs: the import event that
    file came from}, by old_origin's rules, for the title page (_old_from_release's rule for the report): what replaced
    the file is the import logged with the delete (REPLACED_WITHIN seconds). Only what the history can tell"""
    imp_t = ("downloadFolderImported", 3)
    del_t = ("movieFileDeleted", 6) if app == "radarr" else ("episodeFileDeleted", 5)
    idk = "movieId" if app == "radarr" else "episodeId"
    out = {}
    evs = [e if isinstance(e, dict) else {} for e in evs or []]
    for i, old in enumerate(evs):
        t = _when_aware(old.get("date"))
        if old.get("eventType") not in del_t or t is None or _tool_labeled(old.get("sourceTitle")) or \
                str((old.get("data") or {}).get("reason") or "").lower() != "upgrade":
            continue
        near = [(abs((_when_aware(e.get("date")) - t).total_seconds()), n, e) for n, e in enumerate(evs)
                if e.get("eventType") in imp_t and e.get(idk) == old.get(idk) and _when_aware(e.get("date"))]
        near = [x for x in near if x[0] <= REPLACED_WITHIN]
        src = old_origin(evs, min(near)[2], old, app, old.get(idk)) if near else None
        if src is not None:
            out[i] = src
    return out


def _old_from_release(row, evs, imp, old, app, key, history, ranks, scorer):
    """1.1.3: a replaced file whose name lost its encoder scores as another group: "(... Tigole) [QxR]" renamed to
    "...-QxR.mkv" read as x265 QxR, and a real upgrade was called worse. The arr itself judged the file by the release
    it came from. So before a drop is believed, that release is looked up (this window's events, else the title's own
    history: history()) and scored by the scorer of the pair. Taken only when it scores lower than the name did: it can
    clear a false drop, never make one up. Sets old_release, or old_by_name when the history doesn't know the file"""
    ot = row.get("old") or ""
    if _tool_labeled(ot):
        return                           # a label the tool set: the name is what the arr goes by
    src = old_origin(evs, imp, old, app, key) or old_origin(history(), imp, old, app, key)
    if src is None:
        row["old_by_name"] = True
        return
    rel = str(src["sourceTitle"])
    got = _arr_score(src, ranks) if row.get("by") == "arr" else scorer(rel, filename=ot, size=row.get("old_size"))
    if not got or got[0] >= row["old_score"]:
        return
    row["old_release"] = rel
    row["old_score"], row["old_tier"] = got[0], got[1] or "(no rank)"
    old_f = _arr_formats(src) if row.get("by") == "arr" else None
    if old_f is not None:
        row["gained"] = sorted(set(row.get("formats") or []) - set(old_f))[:8]
        row["lost"] = sorted(set(old_f) - set(row.get("formats") or []))[:8]


def chain_fixed(chain):
    """True when a later import put right what a downgrade (or an x265 file replaced by x264) did: the newest import
    is no downgrade itself and scores at least what the file before the first such step scored (1.1.2, 69)"""
    ch = [c for c in chain or [] if isinstance(c, dict)]
    bad = next((c for c in ch if c.get("change") == "down" or
                (c.get("old_codec") == "x265" and c.get("codec") == "x264" and c.get("change") != "up")), None)
    if bad is None or bad is ch[-1]:
        return False
    last, orig = ch[-1], bad.get("old_score")
    ok = lambda v: isinstance(v, int) and not isinstance(v, bool)    # noqa: E731
    return last.get("change") != "down" and ok(last.get("score")) and ok(orig) and last["score"] >= orig


def upgrade_ledger(model, n, cli, app, days, loop_min=3):
    """imports in the window, each paired with the file it replaced (the arr's "deleted: upgrade" record), scored
    with this tool's current formats so old and new are compared the same way: both as the files they are (file name
    and size, as audit scores them), never the new one as a bare release name (1.1.2, 70). The grab's own score from
    the arr's history (its "grabbed" record, by download id) is kept beside it as grab_score, and what asked for the
    release (Rss, Search, InteractiveSearch …) as source"""
    since = (utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true"
    recs = history_since(cli, since, ["grabbed", "downloadFolderImported",
                                      "movieFileDeleted" if app == "radarr" else "episodeFileDeleted"], inc)
    grabs, sources = {}, {}
    for r in recs:
        if r.get("eventType") in ("grabbed", 1) and r.get("downloadId"):
            if r.get("customFormatScore") is not None:
                grabs[str(r["downloadId"])] = r["customFormatScore"]
            src = (r.get("data") or {}).get("releaseSource") if isinstance(r.get("data"), dict) else None
            if isinstance(src, str) and src and src != "Unknown":
                sources[str(r["downloadId"])] = src[:40]
    recs = [r for r in recs if r.get("eventType") not in ("grabbed", 1)]
    scorer = None
    R = None
    if (model.inst(n) or {}).get("mode") == "tiered":
        R = Builder(model, n).build()
        cfs = prepare_cfs(R["cfs"].values())

        def scorer(t, filename=None, size=None):
            kw = {"size_gib": size / 1024 ** 3, "release_type": 1} if size else {}
            names = evaluate(cfs, t, app, filename=filename, **kw)
            return sum(R["scores"].get(c, 0) for c in names), _label(names, R)
    ranks = rank_format_names(model.d)
    gaps = _profile_gaps(cli)
    th_gap = ((R or {}).get("thresholds") or {}).get("minUpgradeFormatScore")
    key = (lambda r: r.get("movieId")) if app == "radarr" else (lambda r: r.get("episodeId"))
    imp_types = ("downloadFolderImported", 3)
    del_types = ("movieFileDeleted", 6) if app == "radarr" else ("episodeFileDeleted", 5)
    by = collections.defaultdict(list)
    for r in sorted(recs, key=lambda r: r.get("date") or ""):
        if key(r) is not None:
            by[key(r)].append(r)
    rows, items, files = [], [], []
    title_hist = {}                      # movie or episode id -> its own history rows (old_origin), each read once

    def own_history(item):
        if item not in title_hist:
            if not _plain_int(item) or len(title_hist) >= ORIGIN_READS_MAX:
                return []
            try:
                h = _title_history_rows(cli, app, item) if app == "radarr" else _episode_history_rows(cli, item)
            except Exception:            # noqa: BLE001  the row then says its score is from the file name
                h = []
            title_hist[item] = h if isinstance(h, list) else []
        return title_hist[item]
    for k, evs in by.items():
        imps = [e for e in evs if e.get("eventType") in imp_types]
        if not imps:
            continue
        it = evs[-1].get("movie") or evs[-1].get("series") or {}
        ep = evs[-1].get("episode") or {}
        pid = it.get("qualityProfileId")
        gap = gaps.get(pid) if isinstance(pid, int) and pid in gaps else \
            th_gap if isinstance(th_gap, int) and not isinstance(th_gap, bool) and th_gap > 0 else UPGRADE_GAP_DEFAULT
        name = it.get("title") or f"#{k}"
        if ep:
            name += f" S{ep.get('seasonNumber', 0):02d}E{ep.get('episodeNumber', 0):02d}"
        chain = []
        for e in imps:
            t = e.get("sourceTitle") or ""
            old = next((d for d in reversed(evs) if d.get("eventType") in del_types and
                        ((d.get("data") or {}).get("reason") or "").lower() == "upgrade" and
                        (d.get("date") or "") <= (e.get("date") or "") and
                        (d.get("date") or "") >= (chain[-1]["date"] if chain else "")), None)
            ot = (old or {}).get("sourceTitle") or (chain[-1]["release"] if chain else "")
            ot = os.path.basename(ot)
            row = {"instance": n, "key": k, "title": name, "date": e.get("date"), "release": t,
                   "old": ot, "codec": _codec_of(t, model), "old_codec": _codec_of(ot, model) if ot else "",
                   "item": e.get("movieId") if app == "radarr" else e.get("seriesId"),
                   "season": "" if app == "radarr" else ep.get("seasonNumber", (e.get("episode") or {}).get(
                       "seasonNumber"))}
            # both events carry the file size (Radarr 6/7, Sonarr 4: data.size); the old one only when the arr
            # recorded the replaced file
            sz, osz = _size(e), _size(old) if old else None
            if sz:
                row["size"] = sz
            if sz and osz:
                row["old_size"] = osz
                files.append((row, str((e.get("data") or {}).get("importedPath") or t), str(old.get("sourceTitle") or "")))
            # the arr records its own score on each event, size-based formats included, and for the deleted file
            # that is its score at the moment it was replaced; a renamed file path rescored here would not be
            arr_new, arr_old = _arr_score(e, ranks), _arr_score(old, ranks) if old else (
                (chain[-1].get("score"), chain[-1].get("tier")) if chain and chain[-1].get("by") == "arr" else None)
            if arr_new and (arr_old or not ot):
                row["score"], row["tier"], row["by"] = arr_new[0], arr_new[1] or "(no rank)", "arr"
                row["formats"] = (_arr_formats(e) or [])[:30]
                if arr_old:
                    row["old_score"], row["old_tier"] = arr_old[0], arr_old[1] or "(no rank)"
                    # the formats that came and went explain a score change the tier label doesn't show
                    old_f = _arr_formats(old) if old else (chain[-1].get("formats") if chain else None)
                    if old_f is not None:
                        row["gained"] = sorted(set(row["formats"]) - set(old_f))[:8]
                        row["lost"] = sorted(set(old_f) - set(row["formats"]))[:8]
            elif scorer:
                # the new copy as the file it became (its file name and size, as audit scores it): the files-only
                # formats (Large x264 …) need both, so a bare release name scored it too low (1.1.2, 70)
                row["score"], row["tier"] = scorer(t, filename=_imported_name(e, t), size=sz)
                row["by"] = "tool"
                if ot:
                    # the replaced one was a file on disk: scored with its file name, as every stored file is (the
                    # previous import's release title stands in as an .mkv when the arr kept no delete record)
                    row["old_score"], row["old_tier"] = scorer(
                        ot, filename=ot if ARR_MEDIA_EXT_RX.search(ot) else ot + ".mkv",
                        size=osz if old else (chain[-1].get("size") if chain else None))
            g_sc = grabs.get(str(e.get("downloadId") or "")) if e.get("downloadId") else None
            if isinstance(g_sc, int) and not isinstance(g_sc, bool):
                row["grab_score"] = g_sc        # what the arr scored the release when it grabbed it (1.1.2, 70)
            if e.get("downloadId") and str(e["downloadId"]) in sources:
                row["source"] = sources[str(e["downloadId"])]
            if ot and old and "old_score" in row and row["score"] < row["old_score"]:
                _old_from_release(row, evs, e, old, app, k, lambda: own_history(k), ranks, scorer)
            if "old_score" in row:
                row["change"] = "up" if row["score"] > row["old_score"] else "down" \
                    if row["score"] < row["old_score"] else "same"
                if row["change"] == "down":
                    row["gap"] = gap
                if row["change"] == "down" and row["old_score"] - row["score"] < gap:
                    row["small_drop"] = True       # under the upgrade gap: the arr never acts on it (1.1.2, 68)
                g_new, g_old = _parse_ctx(t).get("group"), _parse_ctx(ot).get("group") if ot else None
                if row["change"] == "up" and row.get("tier") == row.get("old_tier") and g_new and \
                        (g_new or "").lower() == (g_old or "").lower():
                    row["bonus_only"] = True       # same group, same tier: the gain came from bonus formats
                if row["change"] == "up" and g_new and g_old and g_new.lower() != g_old.lower() and \
                        REPACK_RE.search(t) and row.get("tier") == row.get("old_tier"):
                    row["repack_other_group"] = True   # another group's repack, same tier, won on the repack bonus
            elif ot:
                row["change"] = "?"
            else:
                row["change"] = "new"
            chain.append(row)
        flags = []
        # a steady climb is the arr doing its job; churn is a repeat import that did not raise the score
        if len(chain) >= loop_min and any(c.get("change") in ("same", "down", "?") for c in chain[1:]) and \
                not chain_rising(chain):
            flags.append(f"imported {len(chain)} times in {days:g} days")
        # a later import that put it right clears the downgrade (69); a drop under the upgrade gap is no "worse" (68)
        fixed = chain_fixed(chain)
        if not fixed and any(c.get("change") == "down" and not c.get("small_drop") for c in chain):
            flags.append("score went down")
        if not fixed and any(c["old_codec"] == "x265" and c["codec"] == "x264" and c.get("change") != "up"
                             for c in chain):
            flags.append("x265 replaced by x264")
        rows += chain
        if flags:
            items.append({"instance": n, "key": k, "title": name, "flags": flags, "imports": len(chain), "gap": gap,
                          "item": it.get("id"), "year": it.get("year"),
                          "season": None if app == "radarr" else ep.get("seasonNumber"),
                          "chain": [{x: c.get(x) for x in ("date", "release", "score", "tier", "change", "old",
                                                            "old_score", "old_tier", "by", "grab_score", "small_drop",
                                                            "size", "old_size", "old_release", "old_by_name")
                                     if x not in ("grab_score", "small_drop", "size", "old_size", "old_release",
                                                  "old_by_name") or x in c}
                                    for c in chain]})
    mark_shared_files(files)
    return rows, items


SHARED_FILE_WITHIN = 600      # seconds between the history rows of one file that holds several episodes


def mark_shared_files(files):
    """a file that holds several episodes has a history row for each, every one with the whole file's size. The rows of
    one new file get the same "one_file" number and the rows of one replaced file the same "one_old", so its size is
    counted once (_space_of). files: [(row, the new file's path or release, the old file's path)]. The same path again
    for an episode it already has is a later copy, never the same file"""
    k = 0
    for field, size, name in (("one_file", "size", 1), ("one_old", "old_size", 2)):
        open_ = {}                       # (path, size) -> [the first row's time, its episodes, its rows]
        for x in sorted(files, key=lambda x: str(x[0].get("date") or "")):
            r, at = x[0], _utc(x[0].get("date"))
            g = open_.get((x[name], r[size]))
            if not x[name] or at is None:
                continue
            if g is None or r["key"] in g[1] or (at - g[0]).total_seconds() > SHARED_FILE_WITHIN:
                open_[(x[name], r[size])] = [at, {r["key"]}, [r]]
                continue
            g[1].add(r["key"])
            g[2].append(r)
            if len(g[2]) == 2:
                k += 1
                g[2][0][field] = k
            r[field] = g[2][0][field]


LOOP_WAIT_DAYS = 3            # a low import score waits this long for the audit's own look at the file, then it counts
LOOP_QUIET_DAYS = 3           # a title imported again and again is settled only after this many days with no import
_MEDIA_STEM_END_RX = re.compile(r"\.(?:mkv|mp4|m4v|avi|ts|webm|wmv|mov|mpg|mpeg|m2ts)\Z", re.I)


def copy_stem(v):
    """a release or file name without its folder and media extension, lowercased: the same copy or another one"""
    return _MEDIA_STEM_END_RX.sub("", _base_name(v).strip()).lower()


def _known(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _legacy_label_side(c):
    """the replaced file's score came from a legacy import label (LEGACY264 ...): bookkeeping, not a real release"""
    return bool(re.search(r"\bLEGACY(?:264|265|HQ|LO|REPLACE)", f"{c.get('old') or ''} {c.get('old_tier') or ''}", re.I)) or \
        "legacy import" in str(c.get("old_tier") or "").lower()


def same_copy(a, a_size, b, b_size):
    """the same release: one name (copy_stem), and one size within 1% when both sizes are known"""
    x, y = copy_stem(a), copy_stem(b)
    if not x or x != y:
        return False
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0     # noqa: E731
    return not (num(a_size) and num(b_size)) or abs(a_size - b_size) <= max(a_size, b_size) * 0.01


def old_as_file(it, c):
    """a chain entry's old_score as its file scores: the app's record of a replaced file goes by its release or its name
    alone (old_release, old_by_name), without the points your own formats give a kind of file. When that file was the
    same kind (.mp4 ...) as the title's file now, the same points count on both sides. None when no score is known"""
    s = c.get("old_score")
    if not _known(s) or not (c.get("old_release") or c.get("old_by_name")):
        return s if _known(s) else None
    ext = lambda v: os.path.splitext(str(v or ""))[1].lower()                              # noqa: E731
    if not ext(it.get("now_file")) or ext(c.get("old")) != ext(it.get("now_file")):
        return s
    return s + sum(x[1] for x in it.get("now_own") or [] if isinstance(x, list) and len(x) == 2 and _known(x[1]))


def chain_best(it):
    """the best score a copy of this title had in its chain (the report's days): (score, its name), a legacy label's
    score left out; None when no score is known"""
    best = None
    for c in it.get("chain") or []:
        if not isinstance(c, dict):
            continue
        got = [(c.get("score"), c.get("release"))]
        if not _legacy_label_side(c):
            got += [(old_as_file(it, c), c.get("old_release") or c.get("old")),
                    (c.get("old_now_score"), c.get("old_release") or c.get("old"))]
        for s, nm in got:
            if _known(s) and (best is None or s > best[0]):
                best = (s, _base_name(nm)[:300])
    return best


def loop_again(it):
    """1.1.3 (PROB-6): the release that keeps coming back because its file scores less than its name: {"grab", "now",
    "own": [[format, points], ...], "ext"} when the title's newest release was imported more than once and its file
    scores under what the arr gave the release when it grabbed it (so the arr grabs it again), else None"""
    ch = [c for c in it.get("chain") or [] if isinstance(c, dict)]
    now, g = it.get("now_score"), ch[-1].get("grab_score") if ch else None
    if not ch or not _known(now) or not _known(g) or now >= g:
        return None
    last = ch[-1]
    if sum(1 for c in ch if same_copy(c.get("release"), c.get("size"), last.get("release"), last.get("size"))) < 2:
        return None
    ext = os.path.splitext(str(it.get("now_file") or ""))[1].lower()
    return {"grab": g, "now": now, "own": [x for x in it.get("now_own") or [] if isinstance(x, list) and len(x) == 2],
            "ext": ext if ARR_MEDIA_EXT_RX.search(ext) else ""}


def loop_standing(it, now_ts=None):
    """1.1.3 (PROB-3, 5, 7, 11): why a title the upgrade report flagged is no problem to act on, or None when it is one:
    - "waiting": the newest import scored low only in the app's record of it, while the release scored at least the
      replaced copy at the grab; a Managed library's next audit scores the file itself (LOOP_WAIT_DAYS at most)
    - "settled": imported again and again, but the newest copy is a new release, scores at least every copy before it,
      and nothing came for LOOP_QUIET_DAYS
    - "same": the lower import was the same release again (one name, one size)
    - "small": the file scores less than the replaced copy by under the profile's own upgrade step
    - "marked": the file has the low score the owner gave it, so the upgrade search replaces it
    A release that keeps coming back (loop_again), a real drop and a better copy lost earlier in the chain stay
    problems. The page and the report both ask here, so they count the same titles"""
    now_ts = now_ts or time.time()
    ch = [c for c in it.get("chain") or [] if isinstance(c, dict)]
    if not ch:
        return None
    flags = [str(x) for x in it.get("flags") or []]
    last, now = ch[-1], it.get("now_score")
    last_t = _when_aware(last.get("date"))
    age = (now_ts - last_t.timestamp()) / 86400 if last_t else None
    if any(x.startswith("imported ") for x in flags) and not chain_rising(ch):
        cur, best = now if _known(now) else last.get("score"), chain_best(it)
        fresh = not any(copy_stem(c.get("release")) == copy_stem(last.get("release")) for c in ch[:-1])
        if fresh and age is not None and age >= LOOP_QUIET_DAYS and _known(cur) and best and cur >= best[0] and \
                not it.get("now_marked") and (_known(now) or last.get("change") in ("up", "same")):
            return "settled"
        return None
    if it.get("now_marked") is True:
        return "marked"
    if "x265 replaced by x264" in flags or loop_again(it):
        return None
    down = [c for c in ch if c.get("change") == "down"]
    if not down:
        return None
    c, best = down[-1], chain_best(it)
    old, sc, g = c.get("old_score"), c.get("score"), c.get("grab_score")
    if not _known(now):
        if it.get("managed") is True and c is last and c.get("by") == "arr" and _known(old) and _known(sc) and \
                _known(g) and sc < old <= g and age is not None and age < LOOP_WAIT_DAYS and \
                best[0] - g < DRIFT_STEP:
            return "waiting"
        return None
    if c is last and same_copy(c.get("release"), c.get("size"), c.get("old_release") or c.get("old"),
                                        c.get("old_size")) or (
            c is last and len(ch) > 1 and same_copy(c.get("release"), c.get("size"), ch[-2].get("release"),
                                                    ch[-2].get("size"))):
        others = [x for x in ch if copy_stem(x.get("release")) != copy_stem(c.get("release"))]
        lost = max([x for y in others for x in (y.get("score"), None if _legacy_label_side(y) else old_as_file(it, y))
                    if _known(x)], default=None)
        if lost is None or lost - now < DRIFT_STEP:
            return "same"
    was = c.get("old_now_score")
    gap = it.get("gap") if _known(it.get("gap")) and it["gap"] > 0 else UPGRADE_GAP_DEFAULT
    if c is last and _known(was) and 0 <= was - now < gap and best[0] - now < DRIFT_STEP:
        return "small"
    return None


def chain_rising(chain):
    """True when every import of a title's chain scored higher than the one before it (each score known): a steady
    climb, never a loop, even where an import's own record of the file it replaced is missing ("?")"""
    sc = [c.get("score") for c in chain or [] if isinstance(c, dict)]
    return len(sc) >= 2 and len(sc) == len(chain) and \
        all(isinstance(x, int) and not isinstance(x, bool) for x in sc) and all(b > a for a, b in zip(sc, sc[1:]))



def _file_holds_episode(name, season, episode):
    """does a file name hold this season's episode, in any of Sonarr's name styles (episodes_in_name)?"""
    return (season, episode) in episodes_in_name(name)


def flagged_now_scores(model, n, app, items, snap):
    """R04-3 / F3-05: each flagged title's file as it is on disk now, scored as the audit's file snapshot describes
    it (file name, group, size, resolution: no arr call), with this tool's formats for its profile, the way every
    stored file is scored. Sets now_score, now_file and now_at on the items whose file the snapshot holds and whose
    snapshot is newer than the title's newest import (an older snapshot holds the copy before it). A library that
    isn't Managed, or no snapshot, sets nothing.
    1.1.3: a title with no file any more gets gone_at (when that library was read) instead: only from a snapshot that
    knows its library's own read time and read it after the import (file_gone)"""
    inst = ((snap or {}).get("instances") or {}).get(n) if isinstance(snap, dict) else None
    files = inst.get("files") if isinstance(inst, dict) else None
    for it in items or ():               # an audit scores this library's files (loop_standing's "waiting" needs one)
        it.pop("managed", None)
        if (model.inst(n) or {}).get("mode") == "tiered" and not model.protected(n):
            it["managed"] = True
    if not items or not isinstance(files, list) or (model.inst(n) or {}).get("mode") != "tiered":
        return
    for it in items:                     # judged before on an older snapshot: start clean
        for k in ("now_score", "now_file", "now_at", "gone_at", "now_marked", "now_own"):
            it.pop(k, None)
        for c in it.get("chain") or []:
            if isinstance(c, dict):
                c.pop("old_now_score", None)
    at = str(inst.get("read_at") or inst.get("kept_at") or (snap or {}).get("at") or "")
    snap_t = _when_aware(at)
    if snap_t is None:
        return
    b = Builder(model, n)
    R = b.build()
    cfs = prepare_cfs(R["cfs"].values())
    own = _own_points_reader(inst.get("own"), app)
    by_item = collections.defaultdict(list)
    for f in files:
        if isinstance(f, dict) and f.get("item") is not None:
            by_item[f.get("item")].append(f)
    for it in items:
        chain = [c for c in it.get("chain") or [] if isinstance(c, dict)]
        last_t = _when_aware(chain[-1].get("date")) if chain else None
        if last_t is None or snap_t <= last_t:
            continue                     # the snapshot is from before the newest import: not the file now
        fs = by_item.get(it.get("item")) or []
        if file_gone(inst, app, it, fs):
            it["gone_at"] = at[:40]
            continue
        if app != "radarr":
            m = re.search(r" S(\d+)E(\d+)$", str(it.get("title") or ""))
            if not m:
                continue
            fs = [f for f in fs if _int_or(f.get("season")) == int(m.group(1)) and
                  _file_holds_episode(stored_file_name(f) or f.get("name"), int(m.group(1)), int(m.group(2)))]
        if len(fs) != 1 or not isinstance(fs[0].get("size"), (int, float)) or isinstance(fs[0].get("size"), bool):
            continue                     # none, or not one file: no guess
        f = fs[0]
        res = f.get("res") if isinstance(f.get("res"), int) and not isinstance(f.get("res"), bool) else 1080
        fname, prof, grp = stored_file_name(f), str(f.get("profile") or ""), str(f.get("group") or "")
        if tool_set_label(model, grp):
            # the low score the owner gave it (Let the upgrade search replace…): scored as the copy it is, by the group
            # its name says; the label's own score says nothing about the copy
            it["now_marked"] = True
            grp = next((g for g in (_parse_ctx(release_title(x)).get("group") for x in (f.get("name"), fname) if x)
                        if g and not tool_set_label(model, g)), "")
        over = {"group": grp, "size_gib": f["size"] / 1024 ** 3, "release_type": 1, "resolution": res or 1080}
        names = evaluate(cfs, str(f.get("name") or ""), app, filename=fname, **over)
        mine = own(str(f.get("name") or ""), fname, prof, over)
        it["now_score"] = _whatif_score(b, R, names, prof) + sum(s for _n, s in mine)
        if mine:
            it["now_own"] = [[x, s] for x, s in mine][:8]
        it["now_file"] = os.path.basename(str(fname or f.get("name") or ""))[:300]
        it["now_at"] = at[:40]
        flagged_old_now_score(b, R, cfs, app, chain, res or 1080, prof, own, it["now_file"])


def _own_points_reader(own, app):
    """a function (title, file name, profile, evaluate's own values) -> [(format, points), ...]: what the library's own
    scored formats (the snapshot's "own", from the audit) give a file. [] with an older snapshot, which has none"""
    own = own if isinstance(own, dict) else {}
    fmts = [c for c in own.get("formats") or [] if isinstance(c, dict) and c.get("name") and c.get("specifications")]
    scores = own.get("scores") if isinstance(own.get("scores"), dict) else {}
    if not fmts or not scores:
        return lambda title, fname, prof, over: []
    ready = prepare_cfs(fmts)

    def points(title, fname, prof, over):
        sc = scores.get(prof) or {}
        if not sc:
            return []
        return sorted((x, sc[x]) for x in evaluate(ready, title, app, filename=fname, **over) if _known(sc.get(x)) and sc[x])
    return points


def file_gone(inst, app, it, fs):
    """1.1.3 (A-01): the audit's read of this library holds no file for a flagged title (fs: the title's files in it).
    True only on a full read that says so: the library's own read time is known, the read listed files, and the app
    didn't say the title has one (unsure). An episode is gone when its season has no file, or when every file of the
    season names its episodes and none is this one; a name that can't be read leaves it unknown (False)"""
    item = it.get("item")
    if not inst.get("read_at") or not inst.get("files") or not _plain_int(item) or \
            not isinstance(inst.get("unsure"), list) or item in inst["unsure"]:
        return False
    if app == "radarr":
        return not fs
    m = re.search(r" S(\d+)E(\d+)$", str(it.get("title") or ""))
    if not m:
        return False
    sn, ep = int(m.group(1)), int(m.group(2))
    for f in fs:
        if not _plain_int(f.get("season")):
            return False                 # a file of no known season could be this episode
        if f["season"] != sn:
            continue
        name = stored_file_name(f) or f.get("name")
        held = episodes_in_name(name, may=True)      # "S01E01 und 02" may hold episode 2: not gone
        if not any(s == sn for s, _e in held) or (sn, ep) in held or _EP_RANGE_RX.search(str(name)):
            return False
    return True


def rejudge_upgrades(model, snap):
    """after an audit (1.1.3, A-01, A-03): the last upgrade report's flagged titles judged again with the file list the
    audit just read, so a file that was removed, or scored 0 only while it was imported, stops being a problem now and
    not at the next upgrade report. Rewrites upgrades.json's flagged rows alone; no arr call"""
    path = state_path(model, "upgrades.json")
    rep = read_json_quiet(path)
    insts = rep.get("instances") if isinstance(rep, dict) else None
    changed = False
    for n, v in (insts or {}).items() if isinstance(insts, dict) else ():
        old = v.get("flagged") if isinstance(v, dict) else None
        if n not in ((snap or {}).get("instances") or {}) or not isinstance(old, list) or not old or \
                not all(isinstance(x, dict) for x in old):
            continue
        items = copy.deepcopy(old)
        flagged_now_scores(model, n, v.get("app"), items, snap)
        if items != old:
            v["flagged"], changed = items, True
    if changed:
        write_json_atomic(path, rep)


# "S01E01-E05" and "S01E01-05": a range names only its ends
_EP_RANGE_RX = re.compile(r"E\d{1,4}(?:-E?|\s+-\s+E)\d{1,4}(?!\d*p\b)", re.I)
_RES_TAG_RX = re.compile(r"\b(?:2160|1080|720|576|480)p\b", re.I)


def flagged_old_now_score(b, R, cfs, app, chain, res, profile, own=None, now_file=""):
    """R2-E (S07-02): the copy the flagged import replaced, scored by the same rules, formats and profile as the file
    now (its name as a file, .mkv when it has no extension, and its size when the arr kept it), so the page compares
    one scorer with itself. Sets old_now_score on the chain entry the page picks (the newest import that scored
    lower, else the newest); a chain entry with no replaced name gets none"""
    down = [c for c in chain if c.get("change") == "down"]
    c = (down or chain or [None])[-1]
    old = os.path.basename(str((c or {}).get("old") or ""))
    if not old:
        return
    over = {"release_type": 1}
    osz = c.get("old_size")
    if isinstance(osz, (int, float)) and not isinstance(osz, bool) and osz > 0:
        over["size_gib"] = osz / 1024 ** 3
    if not _RES_TAG_RX.search(old):
        over["resolution"] = res          # a name with no resolution tag: the title's file now stands in
    # 1.1.3: the release it came from, when its name alone would score it as another group (_old_from_release)
    fname = old if ARR_MEDIA_EXT_RX.search(old) else old + ".mkv"
    if fname != old and copy_stem(old) == copy_stem(c.get("release")) and ARR_MEDIA_EXT_RX.search(now_file or ""):
        fname = old + os.path.splitext(now_file)[1]      # the same release again: the same kind of file, not a guess
    title = str(c.get("old_release") or old)
    names = evaluate(cfs, title, app, filename=fname, **over)
    c["old_now_score"] = _whatif_score(b, R, names, profile) + (
        sum(s for _n, s in own(title, fname, profile, over)) if own else 0)


def _when_aware(v):
    """an ISO time as an aware datetime (a naive one is local, as now() writes it), None when it isn't one"""
    try:
        t = datetime.datetime.fromisoformat(str(v or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


def _int_or(v, d=-1):
    """v as an int when it is one (never a bool), else d"""
    return v if isinstance(v, int) and not isinstance(v, bool) else d


UPGRADE_RECENT_KEEP = 50      # the newest imports the upgrade report keeps per library (the page's Latest imports)
# ... and the ones after those that are this new, up to UPGRADE_NIGHT_KEEP: the Activity log's Last night lists them
UPGRADE_NIGHT_HOURS, UPGRADE_NIGHT_KEEP = 36, 400


def newer_than(rows, hours, at=None):
    """the ledger rows of the last `hours` (each row's date is UTC, as the arr's history says it)"""
    cut = ((at or utcnow()) - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    return [r for r in rows if str(r.get("date") or "") >= cut]


BEST_COPIES = "best-copies.json"        # 1.3.0 (M2-5): {library: {"upto", "titles": {movie or episode id: its better copy before}}}
BEST_SHOW = 200


def best_copies(kept, rows):
    """1.3.0 (M2-5): one library's titles that had a better copy before than they have now, out of the ledger's rows. kept: what
    was known before; only imports after its "upto" are taken in, so a title stays known after its import leaves the report's
    days. A title is in it only from the import that made it worse, with the best copy it had, until one at least as good
    comes in. -> {"upto", "titles"}"""
    kept = kept if isinstance(kept, dict) else {}
    upto = str(kept.get("upto") or "")
    titles = {k: v for k, v in kept["titles"].items() if isinstance(v, dict)} if isinstance(kept.get("titles"), dict) else {}
    new = sorted((r for r in rows if str(r.get("date") or "") > upto), key=lambda r: str(r["date"]))
    for r in new:
        k, was, sc = str(r.get("key")), titles.get(str(r.get("key"))), r.get("score")
        if not _cf_int(sc) or not was and r.get("change") != "down":
            continue
        old = r["old_score"] if _cf_int(r.get("old_score")) else None
        if not was or old is not None and old > was["best_score"]:
            was = {"best": r["old"], "best_size": r.get("old_size"), "best_score": old, "best_release": r.get("old_release"),
                   "until": r["date"]}
        if sc >= was["best_score"]:
            titles.pop(k, None)
            continue
        titles[k] = dict(was, title=r.get("title"), item=r.get("item"), season=r.get("season"), now=r.get("release"), date=r["date"],
                         gap=r.get("gap") or was.get("gap") or UPGRADE_GAP_DEFAULT, by_hand=r.get("source") in HANDPICKED_SOURCES)
    return {"upto": max([upto, *(str(r["date"]) for r in new)]), "titles": titles}


def best_before(model, n, app, kept, snap, flagged, prov=None):
    """the titles of best_copies whose file now scores lower than their best one, by a whole upgrade step, both scored by today's
    formats and profile (flagged_now_scores) -> (the rows, biggest drop first; how many can't be told; the ids whose file is
    gone). Left out: a copy picked by hand, a title in Efficient, and those the report flags already. prov: the library's
    provenance_index"""
    skip, by_item, rows, unknown, gone = {str(it.get("key")) for it in flagged}, collections.defaultdict(list), [], 0, []
    inst = ((snap or {}).get("instances") or {}).get(n) if isinstance(snap, dict) else None
    for f in (inst or {}).get("files") or []:
        if isinstance(f, dict):
            by_item[f.get("item")].append(f)
    its = [{"key": k, "title": v.get("title"), "item": v.get("item"), "chain": [
        {"date": v.get("date"), "release": v.get("now"), "old": v.get("best"), "old_size": v.get("best_size"), "change": "down",
         **({"old_release": v["best_release"]} if v.get("best_release") else {})}]}
        for k, v in kept.items() if k not in skip and not v.get("by_hand")]
    flagged_now_scores(model, n, app, its, snap)
    for it in its:
        v, c = kept[it["key"]], it["chain"][0]
        if it.get("gone_at"):
            gone.append(it["key"])
            continue
        if not _cf_int(it.get("now_score")) or not _cf_int(c.get("old_now_score")):
            unknown += 1
            continue
        f = next((f for f in by_item[it["item"]] if it["now_file"] in (f.get("file"), _base_name(f.get("name")))), {})
        src = file_provenance(prov, it["item"], {"dateAdded": f.get("added"), "id": f.get("fid")})
        if variant_of(f.get("profile")) == "Efficient" or src and src[2] in HANDPICKED_SOURCES or \
                c["old_now_score"] - it["now_score"] < (v.get("gap") or UPGRADE_GAP_DEFAULT):
            continue
        rows.append({"key": it["key"], "title": it["title"], "item": it["item"], "season": v.get("season"), "until": str(v.get("until"))[:10],
                     "best": str(v.get("best"))[:300], "best_score": c["old_now_score"], "now": it["now_file"], "now_score": it["now_score"]})
    rows.sort(key=lambda r: (r["now_score"] - r["best_score"], str(r["title"])))
    return rows, unknown, gone


def note_best_copies(model, n, app, rows, flagged, snap):
    """best_copies of library n brought up to date and kept, and best_before's answer for the report ({} for a library that
    isn't Managed: nothing here scores its files)"""
    if (model.inst(n) or {}).get("mode") != "tiered":
        return {}
    path = state_path(model, BEST_COPIES)
    doc = read_json_quiet(path)
    doc = doc if isinstance(doc, dict) else {}
    doc[n] = best_copies(doc.get(n), rows)
    if doc[n]["titles"] and snap is False:
        try:
            snap = read_snapshot(model.state_dir, "snapshot-files.json.gz")
        except SNAPSHOT_READ_ERRORS:
            snap = None
    got, unknown, gone = best_before(model, n, app, doc[n]["titles"], snap or None, flagged, provenance_index(load_provenance(model).get(n)))
    for k in gone:
        del doc[n]["titles"][k]
    write_json_atomic(path, doc)
    return {"worse": got[:BEST_SHOW], "worse_total": len(got), "worse_unknown": unknown}


def cmd_upgrade_report(model, args):
    banner(model, "upgrade-report")
    clients = connect(model, args.only)
    # before the reports: the arrs forget a command after a day, and the search may be off or stopped
    settle_results_quietly(model, clients, daily=True, absent=not getattr(args, "only", None))
    need_an_answer(model, clients)
    out = {"at": now().isoformat(timespec="seconds"), "days": args.days, "instances": {}}
    problems = 0
    found = search_results_by_library(model)     # read once, for every library
    snap = False                          # the audit's file snapshot, read once when a library has flagged titles
    for n, (cli, app, ver) in clients.items():
        if model.inst(n) is None:
            continue
        rows, items = upgrade_ledger(model, n, cli, app, args.days, args.loop_min)
        if items:
            if snap is False:
                try:
                    snap = read_snapshot(model.state_dir, "snapshot-files.json.gz")
                except SNAPSHOT_READ_ERRORS:
                    snap = None
            try:
                flagged_now_scores(model, n, app, items, snap)
            except Exception as e:           # noqa: BLE001  the file-now score is a side note: never stops the report
                print(f"  (the files now could not be scored: {redact(str(e))[:80]})")
        cnt = collections.Counter(r["change"] for r in rows)
        moves = collections.Counter(f"{r['old_tier']} -> {r['tier']}" for r in rows if r.get("old_tier"))
        gain = sum(r["score"] - r["old_score"] for r in rows if "old_score" in r)
        bonus = [r for r in rows if r.get("bonus_only")]
        rog = [r for r in rows if r.get("repack_other_group")]
        space = space_saved(rows, sorted({7, 30, int(args.days)}))
        hist = [h for h in load_sweep_history(state_path(model, "sweep-history.jsonl"), args.days + 3)
                if h.get("instance") == n]
        ydays = (model.c.get("sweep") or {}).get("yield_days", 3)
        yld = sweep_yield(rows, hist, ydays)
        newest = sorted(rows, key=lambda r: r["date"] or "", reverse=True)
        out["instances"][n] = {"app": app, "imports": len(rows), "counts": dict(cnt), "score_gain": gain,
                               "space": space, "sweep": dict({k: v for k, v in yld.items() if k != "earned"},
                                                             yield_days=ydays),
                               "up_by": upgrades_by(rows, yld["earned"]),
                               "results": found.get(n) or {"days": RESULTS_SHOW_DAYS, "since": None, "kinds": {}},
                               "x265_swaps": x265_swaps(rows, args.days),
                               "bonus_only": len(bonus), "bonus_examples": [r["release"] for r in bonus[:10]],
                               "repack_other_group": len(rog), "repack_examples": [r["release"] for r in rog[:10]],
                               "moves": moves.most_common(15), "flagged": items[:200],
                               "recent": newest[:UPGRADE_RECENT_KEEP],
                               "recent_more": newer_than(newest[UPGRADE_RECENT_KEEP:],
                                                         UPGRADE_NIGHT_HOURS)[:UPGRADE_NIGHT_KEEP]}
        if args.days >= 7:               # 1.1.3 (U7-04): the whole week's counts, never counted from "recent" (50 rows)
            out["instances"][n]["counts_7d"] = dict(collections.Counter(r["change"] for r in newer_than(rows, 7 * 24)))
        try:
            was_better = note_best_copies(model, n, app, rows, items, snap)
        except Exception as e:           # noqa: BLE001  a side note: never stops the report
            was_better = {}
            print(f"  (which titles had a better copy before could not be worked out: {redact(str(e))[:80]})")
        out["instances"][n].update(was_better)
        # a title whose file is gone, or that loop_standing says needs nothing now, is no problem to act on: kept in the
        # report (To fix files it, with why), never counted or alerted
        items = [it for it in items if not it.get("gone_at") and not loop_standing(it)]
        problems += len(items)
        print(f"\n===== {n}: {len(rows)} import(s) in {args.days:g} days: {cnt.get('up', 0)} up, "
              f"{cnt.get('down', 0)} down, {cnt.get('same', 0)} same, {cnt.get('new', 0)} new"
              + (f"; net score {gain:+d}" if gain else ""))
        sp = space[str(int(args.days))]
        if sp["sized"]:
            print(f"  space: {fmt_bytes_signed(sp['saved'])} saved by {sp['sized']} replacement(s)"
                  + (f"; {sp['grew']} grew a file (+{sp['grew_bytes'] / 1e9:.1f} GB, lossless audio or a larger "
                     "encode)" if sp["grew"] else "")
                  + (f"; upgrades alone: {fmt_bytes_signed(sp['up']['saved'])} by {sp['up']['sized']}"
                     if sp["up"]["sized"] != sp["sized"] else ""))
        if yld["searches"]:
            print(f"  sweep: {yld['searches']} search(es), then {yld['upgrades']} upgrade(s) and {yld['new']} new "
                  f"import(s) within {(model.c.get('sweep') or {}).get('yield_days', 3)} days of one"
                  + (f" ({fmt_bytes_signed(yld['saved'])} saved)" if yld["saved"] else ""))
            for ln, v in yld["lanes"].items():
                print(f"    lane {ln}: {v['searches']} search(es), {v['earned']} import(s)"
                      + (f" from {v['worked']} of them ({v['rate'] * 100:.1f}%)" if v["rate"] is not None else "")
                      + (f": {v['suggest']}" if v["suggest"] else ""))
        fc = found_counts(found.get(n))
        if fc and sum(fc[w] for w in RESULT_WORDS):
            print(f"  what the searches of the last {RESULTS_SHOW_DAYS} days brought: {fc['better']} better, {fc['other']} no "
                  f"better, {fc['lost']} grabbed but never came in, {fc['nothing']} nothing grabbed; {fc['coming']} still "
                  f"downloading, {fc['unknown']} not known"
                  + (f"; {fc['better'] * 100 / fc['judged']:.0f}% of {fc['judged']} with a known result"
                     if fc["judged"] >= FIND_RATE_MIN else f"; no rate under {FIND_RATE_MIN} known results"))
        for m, k in moves.most_common(8):
            print(f"  {k:4} x {m}")
        if was_better.get("worse_total"):
            print(f"  {was_better['worse_total']} title(s) had a better copy before than now, by today's scores (To fix -> Suggestions)")
        if bonus:
            print(f"  {len(bonus)} upgrade(s) of {cnt.get('up', 0)} were bonus-only (same group and tier; a streaming, "
                  "repack or edition format added the score). Many? Raise thresholds.minUpgradeFormatScore for that "
                  "library (it must stay below the smallest tier gap; verify checks).")
        if rog:
            print(f"  {len(rog)} upgrade(s) replaced a file with another group's REPACK/PROPER in the same tier; the "
                  "repack bonus decided it. Often? Lower scores.repack for that library.")
        for it in items[:25]:
            print(f"  LOOP? {it['title']}: {'; '.join(it['flags'])}")
            print("         remedies (pick one, none is automatic): blocklist the looping release while it is "
                  "queued; move the title to the · Keep variant (overlay); or pin its group (overlay-pin)")
            for c in it["chain"]:
                print(f"         {(c['date'] or '')[:16]} {c.get('tier') or ''} {c.get('score', '')} {c['release'][:80]}")
                if c.get("change") == "down":
                    print(f"           replaced {c.get('old_tier') or ''} {c.get('old_score', '')} {(c.get('old') or '')[:80]}")
    down = libs_not_read(model)
    kept_libs = keep_last(model, last_report(model, "upgrades.json"), out["instances"], down)
    problems += sum(1 for v in kept_libs.values() for it in v.get("flagged") or []
                    if not it.get("gone_at") and not loop_standing(it))
    # alert once per title and problem, not every day for the length of the window
    seen_p = state_path(model, "upgrades-seen.json")
    try:
        with open(seen_p) as fh:
            seen = json.load(fh)
    except (OSError, ValueError):
        seen = {}
    keys = {f"{n}:{it['key']}:{fl.split(' ')[0]}" for n, v in out["instances"].items() for it in v.get("flagged") or []
            if not it.get("gone_at") and not loop_standing(it) for fl in it["flags"]}
    new = sorted(keys - set(seen))
    stamp = now().isoformat(timespec="seconds")
    # forget what left the window; a library this run didn't read (--only, or no answer) keeps its entries, so its
    # old titles aren't new when it is back
    conf = model.c.get("instances") or {}
    kept = {k: v for k, v in seen.items() if not any(k.startswith(f"{n}:") for n in clients)
            and (getattr(args, "only", None) or k.split(":")[0] in conf)}
    seen = dict(kept, **{k: seen.get(k, stamp) for k in keys})
    out["new_flags"] = len(new)
    write_json_atomic(seen_p, seen)
    write_json_atomic(state_path(model, "upgrades.json"), out)
    if any(v.get("space", {}).get(str(int(args.days)), {}).get("sized") for n, v in out["instances"].items() if n in clients):
        # 1.1.8: never the space saved alone: the free space over the same days and the Recycle Bins, as the pages say
        d, lib = int(args.days), next(iter(clients)) if len(clients) == 1 else None
        libs = {n for n in conf if not model.protected(n) and lib in (None, n)}
        sb = {"free": {str(d): free_change(model.state_dir, d, now().replace(tzinfo=None), libs)},
              "bins": recycle_bins_total(last_report(model, "storage-audit.json"), lib), "lib": lib}
        print("\n" + "\n".join(space_beside_words(sb)) + "\n" + SPACE_WHY)
    print((f"\nUPGRADE REPORT: {problems} title(s) looping or downgraded, {len(new)} new" if problems
           else "\nUPGRADE REPORT: no loops or downgrades") + not_read_words(down, kept_libs))
    return 1 if new else 0


# ================================================================= broken-import check (read-only)
# an episode that is short on purpose: a reunion, special, recap or after-show runs well under the series' runtime
SHORT_ON_PURPOSE = re.compile(r"\b(reunion|special|recap|after[ .-]?show|aftermath|behind[ .-]the[ .-]scenes|making[ .-]of|"
                              r"clip[ .-]show|sneak[ .-]peek|preview|retrospective|highlights|best[ .-]of|unseen|"
                              r"bloopers|deleted[ .-]scenes|webisode|minisode|short)\b", re.I)


def file_runtime_min(f):
    """a file's runtime in minutes from the arr's mediaInfo ("1:02:03" or "42:10"), or None"""
    rt = str(((f or {}).get("mediaInfo") or {}).get("runTime") or "").strip()
    parts = [float(x) for x in re.findall(r"[\d.]+", rt)]
    return (parts[0] * 60 + parts[1] + parts[2] / 60) if len(parts) == 3 else \
        (parts[0] + parts[1] / 60) if len(parts) == 2 else None


SEASON_RUNTIME_MIN_FILES = 3        # a season's typical runtime is trusted from this many files with a runtime
SEASON_OTHER_MIN = SEASON_RUNTIME_MIN_FILES - 1     # ... that is, from 2 or more of its other episodes
LOW_MBPS_HD = 0.8                   # Mbit/s overall under which a 1080p file may be too small
LOW_MBPS_HD_HEVC_MOVIE = 0.5        # the same for a movie whose video is HEVC (x265 packs more into each bit)
LOW_MBPS_ANY = 0.25                 # under this, any file may be too small


def file_mbps(f):
    """a file's overall bitrate in Mbit/s from its size and the arr's runtime, or None"""
    mins, size = file_runtime_min(f), (f or {}).get("size") or 0
    return size * 8 / (mins * 60) / 1e6 if mins and mins > 1 and size else None


def season_files(pairs):
    """{(series id, season): [(file id, runtime in minutes, Mbit/s), ...]} from [(item, file)], for the files with a
    runtime: season_typical reads it"""
    by = {}
    for it, f in pairs:
        m = file_runtime_min(f)
        if m and m >= 1:
            by.setdefault((it.get("id"), f.get("seasonNumber")), []).append((f.get("id"), m, file_mbps(f)))
    return by


def season_typical(season, f):
    """(runtime, Mbit/s): the median of the *other* episodes in this file's season (season_files' list), each None
    when fewer than SEASON_OTHER_MIN of them have one. The file itself is left out, so two short episodes in a season
    of three can't make short look typical."""
    others = [x for x in (season or []) if x[0] is None or x[0] != f.get("id")]
    rts = [x[1] for x in others]
    mbs = [x[2] for x in others if x[2]]
    return (_median(rts) if len(rts) >= SEASON_OTHER_MIN else None,
            _median(mbs) if len(mbs) >= SEASON_OTHER_MIN else None)


def season_runtimes(pairs):
    """{(series id, season): the median runtime of all its files}, for seasons with at least SEASON_RUNTIME_MIN_FILES
    files that have one (import-check judges a file against season_typical, which leaves the file out)"""
    return {k: _median([x[1] for x in v]) for k, v in season_files(pairs).items()
            if len(v) >= SEASON_RUNTIME_MIN_FILES}


def measured_res(mi, label=0):
    """the resolution class (2160, 1080, 720, 480) from mediaInfo's measured WxH, else the arr's label (0 unknown).
    Wide and cropped frames count by their width."""
    m = re.match(r"^(\d+)x(\d+)\Z", str((mi or {}).get("resolution") or "").strip())
    if not m:
        return label or 0
    w, h = int(m.group(1)), int(m.group(2))
    return 2160 if w >= 3000 or h >= 1700 else 1080 if w >= 1800 or h >= 1000 else 720 if w >= 1200 or h >= 700 \
        else 480


EMPTY_MBPS = 0.05                   # Mbit/s over the title's runtime under which a file with no media info is no video
_CLIP_NAME_RX = re.compile(r"\b(sample|trailer|featurette|teaser|clip|promo|extra|interview|scene)s?\b", re.I)


def empty_file(f, expected_min, title=""):
    """1.1.3 (MEDIA-2): what is wrong with a file that can't be video -> str or None. A file of 0 bytes, whatever its
    name; or one the arr read no media info from that is far too small for its title's runtime (15 minutes or more). A
    clip by its name (a sample, an extra, a special) is never judged by its size, but the title's own words say nothing of
    that ("The Interview"); nor is a .strm, a small text file that points to a video elsewhere"""
    size = f.get("size")
    if not _plain_int(size) or size < 0:
        return None
    if size == 0:
        return "the file is empty (0 bytes): nothing can play it"
    name = os.path.basename(str(f.get("relativePath") or f.get("path") or ""))
    rest = _after_title(_copy_text(name), title)
    name = name if rest is None else rest
    if f.get("mediaInfo") or name.lower().endswith(".strm") or not expected_min or expected_min < 15 or \
            f.get("seasonNumber") == 0 or \
            _CLIP_NAME_RX.search(name) or SHORT_ON_PURPOSE.search(name):
        return None
    if size * 8 / (expected_min * 60) / 1e6 >= EMPTY_MBPS:
        return None
    return (f"the file is only {size / 1e6:.1f} MB for {expected_min} min, and no video could be read in it: it can't be "
            "the whole thing")


def file_problems(f, expected_min, app, season_min=None, season_mbps=None):
    """what looks broken about one file from the arr's own mediaInfo -> [str]. season_min / season_mbps: the typical
    runtime and bitrate of the other episodes in its season (season_typical): an episode is cut short only when it is
    under half of both the series' runtime and its season's, and small for its resolution only when it is under the
    floor and under half its season's bitrate, so a show whose episodes all run shorter than the series says, or a
    compact x265 anime season, isn't flagged episode by episode"""
    mi = f.get("mediaInfo")
    if not mi:
        return []
    out = []
    rt = (mi.get("runTime") or "").strip()
    mins = file_runtime_min(f)
    if rt and mins is not None and mins < 0.1:
        out.append("no runtime: the file may be unreadable")
    elif mins and expected_min and expected_min >= 15 and mins < expected_min * 0.5 and \
            not (season_min and mins >= season_min * 0.5) and not (
            app == "sonarr" and SHORT_ON_PURPOSE.search(os.path.basename(f.get("relativePath") or f.get("path") or ""))):
        out.append(f"runs {mins:.0f} min, expected about {expected_min} (cut short, or a sample)")
    au = audio_info(mi)
    if not au["codec"] or au["channels"] == 0:
        out.append("no audio track")
    mbps = file_mbps(f)
    if mbps:
        # the measured frame, not the arr's label (a mislabeled file is its own problem below)
        res = measured_res(mi, ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0)
        floor = LOW_MBPS_HD_HEVC_MOVIE if app == "radarr" and file_codec(f) == "x265" else LOW_MBPS_HD
        if (res >= 1080 and mbps < floor or mbps < LOW_MBPS_ANY) and not (season_mbps and mbps >= season_mbps * 0.5):
            out.append(f"{mbps:.2f} Mbit/s overall: small for {res or '?'}p, maybe too small: play a minute of it")
    m = re.match(r"^(\d+)x(\d+)\Z", (mi.get("resolution") or "").strip())
    res = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
    if m and res >= 1080 and int(m.group(1)) < 1200 and int(m.group(2)) < 700:
        out.append(f"labeled {res}p but the video is {m.group(1)}x{m.group(2)}")
    return out


ISO639_2 = {"English": {"eng"}, "Japanese": {"jpn"}, "French": {"fre", "fra"}, "Korean": {"kor"},
            "Chinese": {"chi", "zho", "cmn", "yue"}, "Cantonese": {"yue", "chi", "zho"}, "Mandarin": {"cmn", "chi", "zho"},
            "Spanish": {"spa"}, "Italian": {"ita"}, "German": {"ger", "deu"}, "Russian": {"rus"}, "Hindi": {"hin"},
            "Portuguese": {"por"}, "Swedish": {"swe"}, "Danish": {"dan"}, "Norwegian": {"nor", "nob", "nno"},
            "Dutch": {"dut", "nld"}, "Flemish": {"dut", "nld"}, "Polish": {"pol"}, "Turkish": {"tur"}, "Thai": {"tha"},
            "Tamil": {"tam"}, "Telugu": {"tel"}, "Malayalam": {"mal"}, "Bengali": {"ben"}, "Arabic": {"ara"},
            "Hebrew": {"heb"}, "Finnish": {"fin"}, "Icelandic": {"ice", "isl"}, "Greek": {"gre", "ell"},
            "Czech": {"cze", "ces"}, "Hungarian": {"hun"}, "Persian": {"per", "fas"}, "Indonesian": {"ind"},
            "Vietnamese": {"vie"}, "Ukrainian": {"ukr"}, "Romanian": {"rum", "ron"}, "Tagalog": {"tgl", "fil"},
            "Filipino": {"fil", "tgl"}, "Catalan": {"cat"}, "Serbian": {"srp", "scc"}, "Croatian": {"hrv", "scr"},
            "Bulgarian": {"bul"}, "Estonian": {"est"}, "Latvian": {"lav"}, "Lithuanian": {"lit"}, "Malay": {"may", "msa"},
            "Urdu": {"urd"}, "Kannada": {"kan"}, "Marathi": {"mar"}, "Punjabi": {"pan"}, "Slovak": {"slo", "slk"},
            "Slovenian": {"slv"}, "Georgian": {"geo", "kat"}, "Albanian": {"alb", "sqi"}, "Bosnian": {"bos"},
            "Macedonian": {"mac", "mkd"},
            # Radarr's and Sonarr's own names for two variants: the files carry the plain code
            "Portuguese (Brazil)": {"por", "pob"}, "Spanish (Latino)": {"spa"}}
class _FoldedCodes(frozenset):
    """a set of language codes that matches a code in any case, spaces trimmed ("ANY", " Und")"""

    def __contains__(self, x):
        return frozenset.__contains__(self, str(x if x is not None else "").strip().lower())


# codes that name no language: a track tagged "any" is no language either (R04-7: "audio is any" was flagged)
UNKNOWN_LANG = _FoldedCodes({"", "und", "unk", "mis", "zxx", "mul", "qaa", "any"})
# two-letter codes (ISO 639-1) for the same languages: some files tag their audio "en" or "en-GB"
ISO639_1 = {"English": "en", "Japanese": "ja", "French": "fr", "Korean": "ko", "Chinese": "zh", "Cantonese": "zh",
            "Mandarin": "zh", "Spanish": "es", "Italian": "it", "German": "de", "Russian": "ru", "Hindi": "hi",
            "Portuguese": "pt", "Swedish": "sv", "Danish": "da", "Norwegian": "no", "Dutch": "nl", "Flemish": "nl",
            "Polish": "pl", "Turkish": "tr", "Thai": "th", "Tamil": "ta", "Telugu": "te", "Malayalam": "ml",
            "Bengali": "bn", "Arabic": "ar", "Hebrew": "he", "Finnish": "fi", "Icelandic": "is", "Greek": "el",
            "Czech": "cs", "Hungarian": "hu", "Persian": "fa", "Indonesian": "id", "Vietnamese": "vi", "Ukrainian": "uk",
            "Romanian": "ro", "Tagalog": "tl", "Filipino": "tl", "Catalan": "ca", "Serbian": "sr", "Croatian": "hr",
            "Bulgarian": "bg", "Estonian": "et", "Latvian": "lv", "Lithuanian": "lt", "Malay": "ms", "Urdu": "ur",
            "Kannada": "kn", "Marathi": "mr", "Punjabi": "pa", "Slovak": "sk", "Slovenian": "sl", "Georgian": "ka",
            "Albanian": "sq", "Bosnian": "bs", "Macedonian": "mk",
            "Portuguese (Brazil)": "pt", "Spanish (Latino)": "es"}


# a creole's code on a track is a mistyped language ("cpe", the first code after "eng" in some tools' lists), never a dub
CREOLE_OF = {"cpe": "English", "cpf": "French", "cpp": "Portuguese"}


def language_problem(f, item, wanted=("English",), default_lang=None):
    """-> str when no audio track is in the title's original language or a wanted one, or when the track a player
    starts with is in neither: the track flagged default (default_lang, from integrity-scan's ffprobe data) when known,
    else the first. Unknown codes ("und") and unknown language names are never flagged.
    f may be audio_facts' copy: "_tracks_known" (ffprobe read the tracks, so no default flag means the first plays) and
    "_side_subs" (the languages of the subtitle files beside it, asked only when it matters)"""
    langs = audio_info(f.get("mediaInfo"))["languages"]
    if not langs:
        return None
    orig = ((item.get("originalLanguage") or {}).get("name") or "").strip()
    if orig and orig not in ISO639_2 and orig not in ("Unknown", "Original"):
        return None                     # e.g. Aramaic: no code to compare with, so no verdict
    names = [nm for nm in [orig] + list(wanted) if nm in ISO639_2]
    if not names:
        return None
    ok = _lang_set(names)               # 639-2 and 639-1 codes: a track tagged "en" or "en-GB" is English
    known = [x for x in langs if x not in UNKNOWN_LANG]
    if not known:
        return None
    want = " or ".join(dict.fromkeys(x for x in [orig] + list(wanted) if x))
    creole = {c for c, nm in CREOLE_OF.items() if nm in names}
    if all(x in creole for x in known):
        return (f"audio is tagged {known[0]} ({CREOLE_OF[known[0]]}-based creole): probably a wrong tag for "
                f"{CREOLE_OF[known[0]]}, not another language")
    ok |= creole
    # a language word in the title explains a tag only when that tag is unwanted: "Johnny English" tagged eng is
    # simply right (1.0.5 flagged it before checking)
    tagged = None if _lang_hit(known, ok) else title_language_tag(f, known)
    if tagged:
        return (f"audio is tagged {tagged[0]}, and \"{tagged[1]}\" is a word in the title: probably a wrong tag, "
                "not a dub")
    if not _lang_hit(known, ok):
        w_ok = _lang_set(list(wanted))
        subbed = _lang_hit(subtitle_langs(f.get("mediaInfo")), w_ok) or \
            bool(callable(f.get("_side_subs")) and _lang_hit(f["_side_subs"]() or (), w_ok))
        if not release_says_language(f, known, name_is_dub=not (subbed and len(langs) == 1)) and (
                orig and orig != "English" or subbed):
            # 1.0.5: the arr's "original language" is TMDB's one field: often the country that made the film, not the
            # language spoken in it (Emilia Pérez: French, spoken in Spanish; Letters from Iwo Jima: English, spoken in
            # Japanese). A file whose release name names no language and no dub is the film as it was made when the arr
            # says a foreign original anyway, or when it carries subtitles in a wanted language (a copy made for you to
            # read along). A real dub is named (Latino, iTA, MULTi, DUBBED...) and has no subtitles in your language.
            return None
        return f"audio is {'/'.join(langs)}; wanted {want}"
    if default_lang and default_lang not in UNKNOWN_LANG:
        if not _lang_hit([default_lang], ok):
            return f"default audio track is {default_lang} ({'/'.join(langs)}); players start with it"
        return None
    if not _lang_hit([langs[0]], ok) and langs[0] not in UNKNOWN_LANG:
        # 1.1.3 (R-02): without the tracks' flags this is the first track, not surely the one that plays
        return f"first audio track is {langs[0]} ({'/'.join(langs)}); " + (
            "players start with it" if f.get("_tracks_known") else "which one plays first was not checked")
    return None


def without_commentary(f, tracks):
    """the arr's file record with the audio languages ffprobe read, its commentary tracks left out; f itself when no
    track is a commentary (or all are)"""
    au = [a for a in (tracks or {}).get("audio") or [] if isinstance(a, dict)]
    own = [a for a in au if not a.get("comment")]
    if not own or len(own) == len(au):
        return f
    # 1.3.0 (F7-7): the count goes with the list, or the commentary counts as a track whose language isn't known
    mi = dict(f.get("mediaInfo") or {}, audioStreams=None, audioStreamCount=len(own),
              audioLanguages="/".join(str(a.get("lang") or "und") for a in own))
    return dict(f, mediaInfo=mi)


def audio_facts(model):
    """-> facts(item, file, tracks=None): (a copy of the file for language_problem, its default audio language): what is
    known of a file beyond the arr's flat language list, the same for the import check and the low-score buttons:
    ffprobe's tracks (commentaries out) and the subtitle files beside the video. The copy is judged, never sent"""
    tracks_of, side_of = probed_tracks(model), side_sub_reader(model)

    def facts(it, f, tracks=None):
        tr = tracks or tracks_of(it, f)
        return dict(without_commentary(f, tr), _tracks_known=bool((tr or {}).get("audio")),
                    _side_subs=lambda: side_of(it, f)), default_audio_lang(tr)
    return facts


IMPORT_PROBE_CACHE = "import-probe.json"      # {local path: {"key": "size:mtime", "tracks", "at"}}: import-check's own
IMPORT_PROBE_MAX = 300                        # files read a run
IMPORT_PROBE_SECS = 600                       # and seconds a run


def flagged_prober(model, exe=None, run=subprocess.run, clock=time.monotonic):
    """-> (probe(item, file), save()): the tracks of a file the import check is about to list, read once with ffprobe
    (R-02: its default flag and commentaries), or None. Read-only, only inside storage.path_map's folders, never a
    Usenet folder, never while a parity check runs; no ffprobe or no path_map: probe always gives None"""
    import shutil
    exe = exe or shutil.which("ffprobe")
    sc = _storage_conf(model)
    path = state_path(model, IMPORT_PROBE_CACHE)
    cache = read_json_quiet(path) if sc and exe else None
    cache = cache if isinstance(cache, dict) else {}
    forbid = usenet_client_dirs(model.c) if sc else []
    st_ = {"n": 0, "until": None, "off": not (sc and exe), "asked": False, "dirty": False}

    def probe(it, f):
        ap = _arr_file_path(it, f)
        lp = _map_path(ap, sc["path_map"]) if ap and not st_["off"] else None
        if not lp:
            return None
        lp = os.path.normpath(lp)
        if usenet_forbidden(lp, forbid):
            return None
        try:
            s = os.stat(lp)
        except OSError:
            return None
        key = f"{s.st_size}:{int(s.st_mtime)}"
        c = cache.get(lp)
        if isinstance(c, dict) and c.get("key") == key:
            return c.get("tracks") if isinstance(c.get("tracks"), dict) else None
        if not st_["asked"]:
            st_["asked"], st_["until"] = True, clock() + IMPORT_PROBE_SECS
            if storage_parity_running(model):
                st_["off"] = True
                return None
        if st_["n"] >= IMPORT_PROBE_MAX or clock() >= st_["until"]:
            return None
        st_["n"] += 1
        res = ffprobe_file(exe, lp, 60, run=run)
        if res["kind"] in ("timeout", "probe_failed"):
            return None                          # says nothing about the file: asked again next run
        cache[lp] = {"key": key, "tracks": res.get("tracks"), "at": int(time.time())}
        st_["dirty"] = True
        return res.get("tracks")

    def save():
        if st_["dirty"]:
            for p in [p for p in cache if not os.path.exists(p) and os.path.isdir(os.path.dirname(p))]:
                del cache[p]                     # replaced or removed since
            write_json_atomic(path, cache)
    return probe, save


# words a release name uses for a dubbed or extra-language copy (beside the language's own name and 3-letter code)
DUB_WORDS = re.compile(r"(?<![A-Za-z0-9])(?:dub(?:bed)?|dual|multi(?:-?audio)?|latino|castellano|truefrench|vff|vfq|vf2|"
                       r"vfi|ita|ger|esp|spa|fre|rus|hin|jap|kor|chi|por|pol|dutch|vostfr)(?![A-Za-z0-9])", re.I)


def release_says_language(f, known, name_is_dub=True):
    """True when the file's release name (or file name) names one of these audio languages or a dub: its English
    name ("Spanish") or a code of it ("spa"), or a dub word (DUB_WORDS). name_is_dub False (1.1.3, R-02: a file with one
    audio track and subtitles in a wanted language is the film as made; some groups name the language on every
    release): the language's own name says nothing, a dub word still does"""
    name = " ".join(str(f.get(k) or "") for k in ("sceneName", "relativePath", "path"))
    if DUB_WORDS.search(name):
        return True
    if not name_is_dub:
        return False
    for lang, cs in ISO639_2.items():
        if set(known) & (cs | {ISO639_1.get(lang, "")}) and re.search(
                rf"(?<![A-Za-z0-9]){re.escape(lang)}(?![A-Za-z0-9])", name, re.I):
            return True
    return False


def title_language_tag(f, known):
    """-> (code, language word) when every known audio tag is one language whose name is a word in the file's title
    ("Sitcom - S06E04 - The Chinese Restaurant" tagged chi): a remux that took the tag from the name, not a dub"""
    codes = set(known)
    name = os.path.basename(f.get("relativePath") or f.get("path") or "")
    name = re.sub(r"\[[^\]]*\]|\.[A-Za-z0-9]{2,4}\Z", " ", name)          # the title part, not [tags] or .mkv
    for lang, cs in ISO639_2.items():
        if codes <= (cs | {ISO639_1.get(lang, "")}) and re.search(rf"\b{re.escape(lang)}\b", name, re.I):
            return sorted(codes)[0], lang
    return None


def _probed_entry(model, name=None):
    """-> lookup(item, file) giving integrity-scan's cache entry for an arr file, or None. Only a cached result of
    the same size is used (a replaced file is not the one that was probed)."""
    sc = _storage_conf(model)
    cache = read_json_quiet(state_path(model, name or INTEGRITY_CACHE)) if sc else None
    if not isinstance(cache, dict) or not cache:
        return lambda it, f: None

    def look(it, f):
        ap = _arr_file_path(it, f)
        lp = _map_path(ap, sc["path_map"]) if ap else None
        c = cache.get(os.path.normpath(lp)) if lp else None
        if not isinstance(c, dict) or str(c.get("key") or "").split(":")[0] != str(f.get("size")):
            return None
        return c
    return look


def probed_tracks(model):
    """-> lookup(item, file) giving integrity-scan's per-track data for an arr file, or None (_probed_entry)"""
    entry, mine = _probed_entry(model), _probed_entry(model, IMPORT_PROBE_CACHE)

    def look(it, f):
        c = mine(it, f)                          # import-check's own read (newer: it knows commentaries) goes first
        c = c if c is not None and isinstance(c.get("tracks"), dict) else entry(it, f)
        return c["tracks"] if c is not None and isinstance(c.get("tracks"), dict) else None
    return look


def probed_seconds(model):
    """-> lookup(item, file) giving the duration in seconds ffprobe measured for an arr file that integrity-scan read
    cleanly, or None (_probed_entry: the same size only)"""
    entry = _probed_entry(model)

    def look(it, f):
        c = entry(it, f)
        d = c.get("duration") if c is not None and c.get("ok") else None
        return float(d) if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else None
    return look


SHORT_PROBLEM_RX = re.compile(r"^runs \d+ min, expected about \d+ \(cut short")
IMPORT_FILED_MAX = 500          # import-check's filed-as-fine rows a library keeps
MS_DURATIONS_MAX = 2000         # a media server check's durations of files the arr says run short


def clock_words(secs):
    """seconds -> "21:30" or "1:02:03" """
    s = int(round(secs))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def episode_runtime(eps, f):
    """the arr's own runtime in minutes for the episode(s) one episode file holds (Sonarr 4 keeps a "runtime" per
    episode record), summed for a multi-episode file; None when any of them has none"""
    fid = f.get("id")
    mine = [e for e in eps or [] if isinstance(e, dict) and fid is not None and e.get("episodeFileId") == fid]
    rts = [e.get("runtime") for e in mine]
    if not rts or not all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in rts):
        return None
    return sum(rts)


def runtime_suspect(f, expected):
    """does the arr's stored runtime of this file look cut short against expected minutes (file_problems' rule
    without the season)? A media server check keeps its own duration of these files only"""
    mins = file_runtime_min(f)
    return bool(mins and mins >= 0.1 and expected and expected >= 15 and mins < expected * 0.5)


def media_durations(model):
    """{arr path: (seconds, server name, report time as a timestamp)} from the latest plex-check and media-check
    reports: the media server's own duration of the files the arr said run short (plex_check keeps them). Two
    reports with the same path: the newest wins (a file replaced between them was read again by the later one)"""
    out = {}
    reps = [read_json_quiet(state_path(model, "plex-check.json"))]
    mc = read_json_quiet(state_path(model, MS_CHECK_REPORT))
    if isinstance(mc, dict) and isinstance(mc.get("servers"), dict):
        reps += list(mc["servers"].values())
    for rep in reps:
        if not isinstance(rep, dict) or not isinstance(rep.get("durations"), dict):
            continue
        try:
            at = datetime.datetime.fromisoformat(str(rep.get("at") or "")).timestamp()
        except ValueError:
            continue
        who = str(rep.get("label") or "Plex")[:20]
        for p, v in rep["durations"].items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 and (p not in out or at > out[p][2]):
                out[p] = (float(v), who, at)
    return out


def measured_full_length(f, expected, probed, ms):
    """-> the note To fix files a "runs N min" row under Filed as fine with, or None: integrity-scan's ffprobe
    duration (the same file: its size matched) or the media server's (read after the file was added) says the file
    runs at least half the expected runtime, so the arr's stored runtime is what's wrong, not the file"""
    if not expected:
        return None
    mins = file_runtime_min(f)
    stored = f"{mins:.0f} min" if mins else "?"
    if probed:
        # the same file measured: it decides, and a media server can't overrule it
        return (f"The integrity scan measured {clock_words(probed)}; Radarr/Sonarr's stored runtime ({stored}) looks "
                "wrong. Rescan files on its title page updates it.") if probed / 60 >= expected * 0.5 else None
    if ms:
        secs, who, at = ms
        added = parse_utc(f.get("dateAdded"))
        if added is not None and at > added and secs / 60 >= expected * 0.5:
            return (f"{who} reads {clock_words(secs)}; Radarr/Sonarr's stored runtime ({stored}) looks wrong. Rescan files "
                    "on its title page updates it.")
    return None


OLD_SD_YEAR = 2008                  # a title from before this year is often SD: a low bitrate is common for it
LOW_SD_RX = re.compile(r"Mbit/s overall: small for (\d+)p")


def old_sd_file(problems, year):
    """True for a file whose only problem is a low bitrate, whose video is SD (480p or 576p), of a title from before
    OLD_SD_YEAR: common for its age (To fix files it as fine)"""
    m = LOW_SD_RX.search(str(problems[0])) if len(problems) == 1 else None
    return bool(m) and int(m.group(1)) <= 576 and _plain_int(year) and 1900 < year < OLD_SD_YEAR


def old_sd_looks(model):
    """f(library, app, title id, file) -> what the upgrade search found for an old SD file (searches_since_better), with
    "held": why its last list leaves the title alone, "" when it doesn't. Reads the state folder, at the first call only"""
    got, let = {}, sweep_protected(model, dict(model.c.get("sweep") or {}))

    def look(n, app, item, f):
        if not got:
            got["searches"], got["plan"] = title_searches(model), collections.defaultdict(list)
            got["unread"] = {"unread": True} if results_unread(model.state_dir) else {}
            for r in _last_plan(model)[0]:
                if r.get("lane") != "missing":
                    got["plan"][r.get("instance"), str(r.get("id")), str(r.get("season") or "")].append(r)
        sn = "" if app == "radarr" else f.get("seasonNumber")
        out = searches_since_better(got["searches"].get((n, item, sn)) or [], f.get("dateAdded"))
        rows = got["plan"].get((n, str(item), str(sn))) or []
        held = "" if any((r.get("cls") or "") in FINISH_OPEN for r in rows) else next(
            (str(r["skip"])[:300] for r in rows if r.get("skip")), "")
        if model.protected(n) and n not in let:
            held = "its library is Read only"
        return dict(out, held=held, **got["unread"])
    return look


def cmd_import_check(model, args):
    banner(model, "import-check")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    since = (utcnow() - datetime.timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ") \
        if args.days else ""
    out = {"at": now().isoformat(timespec="seconds"), "days": args.days, "instances": {}}
    total = 0
    probe_secs, ms_durs = probed_seconds(model), media_durations(model)
    facts, (probe, probe_save) = audio_facts(model), flagged_prober(model)
    wanted = (model.c.get("import_check") or {}).get("languages") or ["English"]
    own_langs, own_counts = library_languages(model.c), {}       # 1.2.0: "Not in your language" (language_list.py)
    looks = old_sd_looks(model)
    for n, (cli, app, ver) in clients.items():
        if model.inst(n) is None:
            continue
        own = None
        if n in own_langs and not args.days:
            own = own_counts[n] = LanguageCount(app, own_langs[n], _lang_set([own_langs[n]]) | {
                code for code, nm in CREOLE_OF.items() if nm == own_langs[n]})
        items = cli.get("/movie" if app == "radarr" else "/series") or []
        rows, checked, no_info, filed, eps_of = [], 0, 0, [], {}
        pairs = list(iter_files(cli, app, items))
        seasons = season_files(pairs) if app == "sonarr" else {}
        for it, f in pairs:
            if since and (f.get("dateAdded") or "") < since:
                continue
            broken = empty_file(f, it.get("runtime") or 0, it.get("title"))
            if broken and f.get("size") and app == "sonarr":
                # a small file: its episode's own runtime decides when Sonarr has one (a short in a long series)
                if it.get("id") not in eps_of:
                    eps_of[it.get("id")] = _safe_get(cli, f"/episode?seriesId={it.get('id')}", []) or []
                broken = empty_file(f, episode_runtime(eps_of[it.get("id")], f) or it.get("runtime") or 0,
                                    it.get("title"))
            if app == "sonarr" and f.get("seasonNumber") == 0 and not broken:
                continue
            checked += 1
            if broken:
                if own and (app != "sonarr" or f.get("seasonNumber") != 0):
                    own.add(it, f, {})           # an empty or cut-off file: its audio says nothing
                rows.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                             "file": os.path.basename(f.get("relativePath") or f.get("path") or ""),
                             "item_id": it.get("id"), "file_id": f.get("id"), "problems": [broken],
                             "orig": str((it.get("originalLanguage") or {}).get("name") or "")[:40],
                             "group": str(f.get("releaseGroup") or "").strip()[:100]})
                continue
            if not f.get("mediaInfo"):
                no_info += 1
                if own:
                    own.add(it, f, f)
                continue
            typ = season_typical(seasons.get((it.get("id"), f.get("seasonNumber"))), f)
            expected = it.get("runtime") or 0
            probs = file_problems(f, expected, app, *typ)
            short = next((p for p in probs if SHORT_PROBLEM_RX.match(p)), None)
            if short and app == "sonarr":
                # 1.0.8: the episode's own runtime, when the arr has one, is a better "expected" than the series'
                sid = it.get("id")
                if sid not in eps_of:
                    eps_of[sid] = _safe_get(cli, f"/episode?seriesId={sid}", []) or []
                er = episode_runtime(eps_of[sid], f)
                if er and er != expected:
                    expected = er
                    probs = file_problems(f, expected, app, *typ)
                    short = next((p for p in probs if SHORT_PROBLEM_RX.match(p)), None)
            if short:
                # 1.0.8: a second measurement of the file (integrity-scan's ffprobe, or the media server's) that
                # says it is full length: the arr's stored runtime is what's wrong. Filed as fine, with why
                note = measured_full_length(f, expected, probe_secs(it, f), ms_durs.get(f.get("path") or ""))
                if note:
                    probs.remove(short)
                    if len(filed) < IMPORT_FILED_MAX:
                        filed.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                                      "file": os.path.basename(f.get("relativePath") or f.get("path") or ""),
                                      "item_id": it.get("id"), "file_id": f.get("id"), "problem": short,
                                      "note": note})
            jf, dl = facts(it, f)
            lp = language_problem(jf, it, wanted, dl)
            if lp and not lp.startswith("audio is tagged "):
                tr = probe(it, f)                # about to be listed: read its tracks first
                if tr:
                    jf, dl = facts(it, f, tr)
                    lp = language_problem(jf, it, wanted, dl)
            if own:
                own.add(it, f, jf)
            if lp:
                probs.append(lp)
            if probs:
                rows.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                             "file": os.path.basename(f.get("relativePath") or f.get("path") or ""),
                             "item_id": it.get("id"), "file_id": f.get("id"), "problems": probs,
                             # the arr's original language (1.0.7): To fix files an audio row whose every track is
                             # in it as fine
                             "orig": str((it.get("originalLanguage") or {}).get("name") or "")[:40],
                             # the stored release group (1.0.6): To fix → Audio language offers "Let the upgrade
                             # search replace these…" (relabel-replace) only for a legacy label
                             "group": str(f.get("releaseGroup") or "").strip()[:100]})
                if any(old_sd_file([p], it.get("year")) for p in probs):
                    rows[-1]["looked"] = looks(n, app, it.get("id"), f)      # 1.3.0 (opt-BEST): for Filed as fine
        # filed: runtimes a second measurement says are right (1.0.8): To fix shows them under Filed as fine
        out["instances"][n] = {"app": app, "checked": checked, "no_mediainfo": no_info, "rows": rows, "filed": filed}
        total += len(rows)
        print(f"\n===== {n}: {checked} file(s) checked, {len(rows)} suspect, {no_info} without media info yet")
        for r in rows[:40]:
            print(f"  {r['title']}{' S%02d' % r['season'] if r['season'] is not None else ''}: "
                  f"{'; '.join(r['problems'])}\n         {r['file'][:100]}")
        if filed:
            print(f"  filed as fine: {len(filed)} file(s) whose stored runtime looks wrong (measured full length)")
            for r in filed[:10]:
                print(f"  {r['title']}{' S%02d' % r['season'] if r['season'] is not None else ''}: {r['note']}")
    probe_save()
    down = libs_not_read(model)
    kept = keep_last(model, last_report(model, "import-check.json"), out["instances"], down)
    total += sum(len(v.get("rows") or []) for v in kept.values())
    write_json_atomic(state_path(model, "import-check.json"), out)
    write_language_list(model, own_counts, args.days)
    print(f"\nIMPORT CHECK: {total} suspect file(s)" + not_read_words(down, kept))
    return 0


# ================================================================= 4K / HDR and group-parse audits (read-only)
def known_groups(model):
    """{lower-case group: where the tier data lists it}"""
    d, out = model.d, {}
    for k, t in d["x265_tiers"].items():
        for n in t["names"]:
            out.setdefault(n.lower(), f"x265 {k}")
    for k, names in d["x264_groups"].items():
        for n in names:
            out.setdefault(n.lower(), f"x264 {k}")
    for n in d["lq_groups"]:
        out.setdefault(n.lower(), "LQ")
    for n in d["lq_soft"]:
        out.setdefault(n.lower(), "LQ (last resort)")
    return out


GROUP_TAIL = re.compile(r"-([A-Za-z0-9][A-Za-z0-9._]{1,30}?)(?:\[[^\]]*\])?(?:\.(?:mkv|mp4|m4v|avi|ts|webm|wmv))?$")
GROUP_PREFIXED = re.compile(r"^(?:10bit|8bit|HEVC|x265|x264|H264|H265)-(.+)\Z", re.I)


def group_audit_rows(model, app, items, files):
    """files whose name ends in a known group the arr did not store (empty or different releaseGroup), and
    stored groups like "10bit-HDS" whose tail is a known group"""
    known = known_groups(model)
    rows, empty = [], 0
    for it, f in files:
        stored = (f.get("releaseGroup") or "").strip()
        if tool_set_label(model, stored):
            continue                  # the low score set on purpose: never "stored wrong", never a Relabel… to undo it
        if not stored:
            empty += 1
        name = os.path.basename(f.get("relativePath") or f.get("path") or "")
        m = GROUP_TAIL.search(name)
        tail = m.group(1) if m else ""
        pm = GROUP_PREFIXED.match(stored)
        if pm and pm.group(1).lower() in known:
            rows.append({"title": it.get("title"), "file": name, "stored": stored, "found": pm.group(1),
                         "list": known[pm.group(1).lower()], "fix": "relabel-groups (group_relabel)",
                         "why": f"stored as {stored}: Radarr/Sonarr kept the codec prefix"})
        elif tail and tail.lower() in known and tail.lower() != stored.lower():
            rows.append({"title": it.get("title"), "file": name, "stored": stored, "found": tail,
                         "list": known[tail.lower()],
                         "fix": "repair-names" if not stored else "relabel-groups (group_relabel)",
                         "why": "no group stored" if not stored else f"stored as {stored}"})
    return rows, empty


SIZE_MIN_HOURS = 0.25      # a shorter video is a clip or a short, never measured against full episodes


def size_hours(it, f):
    """the hours a file's size is divided by, or None when it is no fair measure: season 0 (extras and clips), or a
    video measured shorter than SIZE_MIN_HOURS. The title's own runtime stands in only for a file Radarr/Sonarr never
    measured, never for one it measured as short"""
    if f.get("seasonNumber") == 0 and not isinstance(f.get("seasonNumber"), bool):
        return None
    parts = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str((f.get("mediaInfo") or {}).get("runTime") or ""))]
    h = 0.0
    for x in parts[-3:]:                       # "1:02:33" or "42:10"
        h = h * 60 + x
    h = h / 3600 or (it.get("runtime") or 0) / 60
    return h if h >= SIZE_MIN_HOURS else None


def size_bands(files, skip=()):
    """{(group, resolution, codec): {"n", "median", "q1", "q3", "rows"}} in GB per hour, from the library itself.
    skip: labels that are not a real group (the legacy-import labels)"""
    vals = collections.defaultdict(list)
    skip = {x.lower() for x in skip}
    for it, f in files:
        g = (f.get("releaseGroup") or "").strip().lower()
        if not g or g in skip or not f.get("size"):
            continue
        h = size_hours(it, f)
        if not h:
            continue
        res = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
        vals[(g, res, file_codec(f))].append((f["size"] / 1e9 / h, it, f))
    out = {}
    for k, v in vals.items():
        xs = sorted(x[0] for x in v)
        n = len(xs)
        out[k] = {"n": n, "median": xs[n // 2], "q1": xs[n // 4], "q3": xs[(3 * n) // 4], "rows": v}
    return out


SIZE_OUTLIERS_MAX = 300    # group-audit's size_outliers rows a library keeps: the real groups', and LEGACY265's apart
SIZE_WHOLE_SHOW = 0.3      # a show whose own usual size is under this share of its group's is small as a whole
SIZE_MIN_TITLES = 3        # titles a group's usual size comes from, at least: one show is no norm for another
ANIMATION_GENRES = frozenset(("animation", "anime"))
WEB_DL_SOURCES = frozenset(("web", "webdl"))       # Sonarr's and Radarr's names for a WEB-DL (not a WEBRip)


def size_kind(it):
    """"animation" or "live action" as the arr's genres (or Sonarr's series type) say, "" when they say nothing:
    a drawing needs far fewer bits than a filmed picture, so the two are never one norm"""
    genres = {str(g).strip().lower() for g in it.get("genres") or [] if str(g).strip()}
    if genres & ANIMATION_GENRES or str(it.get("seriesType") or "").lower() == "anime":
        return "animation"
    return "live action" if genres else ""


def encoder_groups(d):
    """the groups (lower case) that make their own encodes, so a file of theirs is one whatever its source label
    says: the x265 ranks', the LQ lists' and the legacy-import labels"""
    return {str(n).lower() for t in d["x265_tiers"].values() for n in t.get("names") or []} | \
        {str(n).lower() for n in d["lq_groups"] + d["lq_soft"]} | \
        {str(v[1]).lower() for v in (d.get("legacy_labels") or {}).values()}


def small_file_profiles(model, name, profiles):
    """the ids of the library's profiles chosen for small files: Efficient, and the owner's styles built from it"""
    small = {"Efficient"} | {k for k, v in styles_of(model.inst(name) or {}).items() if style_from(v) == "Efficient"}
    return {p.get("id") for p in profiles or [] if isinstance(p, dict) and variant_of(p.get("name")) in small}


def size_outliers(bands, share=0.4, min_n=5, encoders=None, small_profiles=()):
    """files far below what is usual for files like them (a fake, a retag, a broken encode): under share x a norm.
    Like is compared with like (1.1.3), each norm from at least min_n files of the same group, resolution and codec:
    - the same show's own files, when there are enough;
    - the group's files of at least SIZE_MIN_TITLES titles of the same kind (size_kind), leaving out the two sorts of
      file below. With both norms the smaller one counts, so a file has to be small for its show and for its group;
      only a live-action show that is small as a whole (its own usual size under SIZE_WHOLE_SHOW of its group's) is
      measured by its group's;
    - an untouched WEB-DL (its size is the streaming service's choice) and a title on a profile chosen for small files
      (small_profiles) are measured by their own show only.
    With no fair norm a file isn't listed. encoders: encoder_groups, None: no WEB-DL is told apart"""
    out = []

    def usual(xs):
        return sorted(xs)[len(xs) // 2]
    for (g, res, codec), b in bands.items():
        shows, kinds = collections.defaultdict(list), collections.defaultdict(list)

        def own_only(it, f, g=g):
            src = str(((f.get("quality") or {}).get("quality") or {}).get("source") or "").lower()
            return it.get("qualityProfileId") in small_profiles or \
                (encoders is not None and src in WEB_DL_SOURCES and g not in encoders)
        for gbh, it, f in b["rows"]:
            if f.get("seasonNumber") is not None:
                shows[it.get("id")].append(gbh)
            if not own_only(it, f):
                kinds[size_kind(it)].append((gbh, it.get("id") or it.get("title")))
        like = {k: (usual([x[0] for x in v]), len(v)) for k, v in kinds.items()
                if len(v) >= min_n and len({x[1] for x in v}) >= SIZE_MIN_TITLES}
        own = {k: (usual(v), len(v)) for k, v in shows.items() if len(v) >= min_n}
        for gbh, it, f in b["rows"]:
            kind = size_kind(it)
            norm, by = own.get(it.get("id")) if f.get("seasonNumber") is not None else None, "show"
            group = None if own_only(it, f) else like.get(kind)
            if group and (not norm or group[0] < norm[0] or
                          (kind != "animation" and norm[0] < SIZE_WHOLE_SHOW * group[0])):
                norm, by = group, "group"
            if not norm or gbh >= share * norm[0]:
                continue
            out.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                        "group": g, "group_name": str(f.get("releaseGroup") or "").strip()[:100] or None,
                        "res": res, "codec": codec, "gbh": round(gbh, 2), "median": round(norm[0], 2),
                        "n": norm[1], "norm": by, "of": kind,
                        "file": os.path.basename(f.get("relativePath") or f.get("path") or ""),
                        "item_id": it.get("id"), "file_id": f.get("id")})
    return sorted(out, key=lambda r: r["gbh"] / (r["median"] or 1))


def size_norm_words(r):
    """what a size_outliers row was measured against: "this show's other NTb files", "your live-action NTb files",
    "your NTb files". A row from before 1.1.3 names the group alone, as that version measured it"""
    g = str(r.get("group_name") or r.get("group") or "").strip()
    if r.get("norm") == "show":
        return f"this show's other {g} files"
    of = str(r.get("of") or "").replace("live action", "live-action")
    return f"your {of + ' ' if of else ''}{g} files" if r.get("norm") else f"{g} files"


def size_row_left(model, app, it, prof, f):
    """(code, why) when relabel-replace leaves a LEGACY265 row's file as it is whatever the plan says: its title or
    season isn't monitored, it is a remux, or its profile's upgrades are off (Keep); ("", "") else"""
    code, why = replabel_why_not_code(model, app, f, it, prof, {}, None, {})
    return ("", "") if code in ("", "needs-plan", "no-profile") else (code, why)


def cmd_group_audit(model, args):
    banner(model, "group-audit")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}}
    total = 0
    for n, (cli, app, ver) in clients.items():
        items = cli.get("/movie" if app == "radarr" else "/series") or []
        files = list(iter_files(cli, app, items))
        rows, empty = group_audit_rows(model, app, items, files)
        # 1.0.6: LEGACY265 files get a band of their own (the library's other LEGACY265 files): a starved one is
        # listed, and To fix offers Let the upgrade search replace it… (relabel-replace --reason small); the other
        # legacy labels stay out
        bands = size_bands(files, [v[1] for v in (model.d.get("legacy_labels") or {}).values()
                                   if v[1] not in REPLABEL_SMALL_FROM])
        profiles = [p for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)]
        small = size_outliers(bands, encoders=encoder_groups(model.d),
                              small_profiles=small_file_profiles(model, n, profiles))
        # the real groups' rows keep their 1.0.5 cap of 300 (the same rows and counts as before); the LEGACY265
        # band's rows have a cap of their own, after them
        real = [r for r in small if r.get("group_name") not in REPLABEL_SMALL_FROM]
        leg = [r for r in small if r.get("group_name") in REPLABEL_SMALL_FROM]
        small = real[:SIZE_OUTLIERS_MAX] + leg[:SIZE_OUTLIERS_MAX]
        # 1.1.3: why Let the upgrade search replace it… would leave a LEGACY265 file as it is, so To fix offers no
        # button that can change nothing
        by_file = {f.get("id"): (it, f) for it, f in files} if leg else {}
        by_prof = {p.get("id"): p for p in profiles}
        for r in small:
            if r.get("group_name") in REPLABEL_SMALL_FROM and r["file_id"] in by_file:
                it, f = by_file[r["file_id"]]
                r["left"], r["left_why"] = size_row_left(model, app, it, by_prof.get(it.get("qualityProfileId")), f)
        # rank_norms (1.0.8): the usual size an hour of each rank you hold, the new groups' suggested rank's yardstick
        cut = collections.defaultdict(list)      # 1.1.9 (R2-5): by To fix row, when the list is cut
        for r in rows if len(rows) > 500 else ():
            cut[(r.get("stored") or "", r.get("found") or "", r.get("fix") or "")].append(HIDE_THING["group"](r))
        out["instances"][n] = {"app": app, "files": len(files), "empty_group": empty, "rows": rows[:500],
                               "marks": [[*k, hide_marks(v)] for k, v in cut.items()],
                               "size_outliers": small, "rank_norms": rank_norms(model.d, app, bands)}
        total += len(rows)
        by = collections.Counter((r["stored"] or "(none)", r["found"]) for r in rows)
        print(f"\n===== {n}: {len(files)} file(s), {empty} with no release group stored, {len(rows)} where the name "
              f"shows a known group Radarr/Sonarr didn't store")
        for (st, fd), c in by.most_common(15):
            print(f"  {c:5} x stored {st!r}, the name ends in {fd} ({known_groups(model).get(fd.lower())})")
        if real:
            print(f"  {len(real)} file(s) under 40% of what is usual for files like them (GB/h, same group, resolution "
                  "and codec; the same show's, or the same kind of title's):")
            for r in real[:15]:
                print(f"    {r['title']}{' S%02d' % r['season'] if r['season'] is not None else ''}: {r['gbh']} GB/h, "
                      f"{size_norm_words(r)} are usually {r['median']} (n={r['n']}, {r['res']}p {r['codec']})")
        if leg:
            print(f"  {len(leg)} LEGACY265 file(s) under 40% of the usual size of LEGACY265 files like them")
    down = libs_not_read(model)
    kept = keep_last(model, last_report(model, "group-audit.json"), out["instances"], down)
    total += sum(len(v.get("rows") or []) for v in kept.values())
    write_json_atomic(state_path(model, "group-audit.json"), out)
    print(f"\nGROUP AUDIT: {total} file(s) with a known group Radarr/Sonarr didn't store" + not_read_words(down, kept))
    return 0


# a video is 4K when it is at least this wide or this high (hdr_rows): 4:3 and 1.37:1 UHD films are 2880-2960 wide
UHD_MIN_WIDTH, UHD_MIN_HEIGHT = 3000, 1700
HDR_FLAGS = {"DV": "Dolby Vision with no HDR10 fallback: wrong colors on players without DV"}


SDR_NAME_RX = re.compile(r"(?<![A-Za-z0-9])SDR(?![A-Za-z0-9])")
UPSCALED_RX = re.compile(r"(?<![A-Za-z0-9])(?:AI[ ._-]?)?Upscaled?(?![A-Za-z0-9])", re.I)


def sdr_on_purpose(f):
    """"upscaled" or "named" when an SDR 4K file's own names (now, or as it was grabbed) say it is an upscale of an
    SDR picture or an SDR release: it is what it was picked as, so To fix lists nothing. "" else"""
    names = [str(f.get(k) or "") for k in ("relativePath", "path", "sceneName", "originalFilePath")]
    names = [os.path.basename(x) for x in names if x]
    return "upscaled" if any(UPSCALED_RX.search(x) for x in names) else \
        "named" if any(SDR_NAME_RX.search(x) for x in names) else ""


def hdr_rows(model, items, files):
    """2160p files: DV without a fallback layer, generated DV/HDR10+ from TRaSH's list, SDR at 2160p"""
    gen = {g.lower() for g in model.d.get("generated_hdr_groups") or []}
    rows, kinds = [], collections.Counter()
    for it, f in files:
        mi = f.get("mediaInfo") or {}
        res = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
        m = re.match(r"^(\d+)x(\d+)\Z", (mi.get("resolution") or "").strip())
        # a 4K video by its measured size: either side 4K-sized (3840x1600 scope, 2880x2160 4:3 and 2960x2160 1.37:1
        # are all 4K); not 4K only when both sides are small
        small = bool(m) and int(m.group(1)) < UHD_MIN_WIDTH and int(m.group(2)) < UHD_MIN_HEIGHT
        if res < 2160 and not (m and not small):
            continue
        if small:
            # held as 2160p, but the video itself is smaller (a 1080p file with a 2160p label): not a 4K file, so
            # never "SDR at 2160p"; said as what it is
            rows.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                         "file": os.path.basename(f.get("relativePath") or f.get("path") or ""), "range": "",
                         "group": (f.get("releaseGroup") or "").strip(),
                         "problems": [f"labeled {res}p but the video is {m.group(1)}x{m.group(2)}: not a 4K file "
                                      f"(under {UHD_MIN_WIDTH} wide and under {UHD_MIN_HEIGHT} high)"],
                         "item_id": it.get("id"), "file_id": f.get("id"),
                         # what fix-resolution-label checks the file against before it sets the label (the page's
                         # Set to 1080p…): the label and the frame as this check saw them
                         "quality": str(((f.get("quality") or {}).get("quality") or {}).get("name") or "")[:60],
                         "quality_id": ((f.get("quality") or {}).get("quality") or {}).get("id"),
                         "video": f"{m.group(1)}x{m.group(2)}"})
            continue
        rt = (mi.get("videoDynamicRangeType") or "").strip()
        kinds[rt or "SDR"] += 1
        grp = (f.get("releaseGroup") or "").strip()
        probs = []
        if rt in HDR_FLAGS:
            probs.append(HDR_FLAGS[rt])
        if grp.lower() in gen and re.search(r"DV|HDR10Plus|HDR10\+", rt):
            probs.append(f"{grp}: TRaSH lists it for generated (not studio) dynamic HDR")
        if not rt and mi:
            probs.append("SDR at 2160p: the file has no HDR")
        if probs:
            rows.append({"title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
                         "file": os.path.basename(f.get("relativePath") or f.get("path") or ""), "range": rt or "SDR",
                         "group": grp, "problems": probs, "item_id": it.get("id"), "file_id": f.get("id")})
            said = sdr_on_purpose(f) if not rt else ""
            if said:
                rows[-1]["sdr"] = said
    return rows, kinds


def picture_notes(model, n, files):
    """1.3.0 (M3-5): what the video of a Managed library's files under 4K is, where the name doesn't say it, so no format can
    see it: {"bits10": x264 files that are 10-bit, "hdr": files with HDR}, each {"count", "titles", "ids"}, or {}. Facts,
    never a score. Anime is left out: 10-bit x264 is usual there"""
    conf = model.inst(n) or {}
    if conf.get("mode") != "tiered" or is_4k_conf(n, conf):
        return {}
    rx, out = re.compile(model.rx("hdr"), re.I), {}
    for it, f in files:
        mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
        res = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
        if res >= 2160 or str(it.get("seriesType") or "").lower() == "anime":
            continue
        names = " ".join((os.path.basename(str(f.get("relativePath") or f.get("path") or "")), str(f.get("sceneName") or "")))
        for k, hit in (("bits10", file_codec(f) == "x264" and mi.get("videoBitDepth") == 10 and not re.search(r"10[ ._-]?bit|hi10", names, re.I)),
                       ("hdr", bool(str(mi.get("videoDynamicRangeType") or "").strip()) and not rx.search(names))):
            if hit:
                v = out.setdefault(k, {"count": 0, "titles": [], "ids": []})
                v["count"] += 1
                v["ids"] = (v["ids"] + [f.get("id")])[:500]
                t = str(it.get("title") or "?")[:200]
                if t not in v["titles"] and len(v["titles"]) < 20:
                    v["titles"].append(t)
    return out


def cmd_hdr_audit(model, args):
    """read-only, protected libraries included: what the 2160p files are and which look wrong"""
    banner(model, "hdr-audit")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}}
    total, notes = 0, {}
    for n, (cli, app, ver) in clients.items():
        items = cli.get("/movie" if app == "radarr" else "/series") or []
        files = list(iter_files(cli, app, items))
        rows, kinds = hdr_rows(model, items, files)
        note = picture_notes(model, n, files)
        if note:
            notes[n] = note
            print(f"\n{n}: {(note.get('bits10') or {}).get('count', 0)} x264 file(s) in 10-bit and "
                  f"{(note.get('hdr') or {}).get('count', 0)} file(s) with HDR whose name doesn't say so")
        if not sum(kinds.values()) and not rows:          # a 1080p file held as 2160p is a row, not a 4K file
            continue
        out["instances"][n] = {"app": app, "ranges": dict(kinds), "rows": rows[:500]}
        total += len(rows)
        print(f"\n===== {n}: {sum(kinds.values())} 2160p file(s): "
              + ", ".join(f"{k} {v}" for k, v in kinds.most_common()))
        grouped = collections.Counter((r["title"], r["season"], r["range"], "; ".join(r["problems"])) for r in rows)
        for (t, sn, rg, pr), c in list(grouped.items())[:30]:
            print(f"  {t}{' S%02d' % sn if sn is not None else ''} [{rg}]{f' x{c}' if c > 1 else ''} {pr}")
    down = libs_not_read(model)
    last = last_report(model, "hdr-audit.json")
    kept = keep_last(model, last, out["instances"], down)
    old = last.get("notes") if isinstance(last, dict) and isinstance(last.get("notes"), dict) else {}
    out["notes"] = dict({n: old[n] for n in down if n in old}, **notes)
    total += sum(len(v.get("rows") or []) for v in kept.values())
    write_json_atomic(state_path(model, "hdr-audit.json"), out)
    print(f"\nHDR AUDIT: {total} 2160p file(s) to look at" + not_read_words(down, kept))
    return 0


