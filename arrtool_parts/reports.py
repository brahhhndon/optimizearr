# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= queue review
LOSSLESS_X264_MIN_RANK = 5   # only Prof / Sev / SARTRE / QxR may replace lossless x264
# "a larger x264 replacing x264 is an upgrade; same size or smaller is not worth it": flag only up to +5 %
# (size-reporting noise), not up to +20 % as before
SAME_SIZE_X264 = 1.05


def release_rank(model, title):
    if not re.search(model.rx("x265"), title, re.I) or re.search(r"\bUTR\b", title):
        return 0
    # Tier 6 first: Tigole titles carry the [QxR] tag
    order = ["tigole", "prof", "sev", "sartre", "qxr", "taoe"]
    for k in order:
        for n in model.d["x265_tiers"][k]["names"]:
            # the same end-anchored match the tier formats use for risky names: a bare \bName\b ranked
            # "The.Silence.of.the.Lambs...-YTS" and "Ghost.Rider...-MeGusta" as QxR
            if re.search(tier_name_regex(model.d, n), title, re.I):
                return model.d["x265_tiers"][k]["rank"]
    return 1


def own_order_over(model, n, app, title, size, f, held, pname, kept):
    """1.2.5: by library n's own scores or places, the release replaces the x265 file f it is for (held: the file's rank): its
    whole score, penalties too, is over the file's by the minimum upgrade step (a "Smallest files" library: Tier 8 compact over
    QxR). Then the ranks' shipped order doesn't speak for it. False where neither rank is one the owner scored or placed, so
    every other library is judged as before. A file counts at least its rank's score: its name may not say what the app
    knows. size: the release's, 0 when not known. kept: a dict that holds the library's formats between calls"""
    cfg = model.inst(n) or {}
    own = {k for b in ("score_overrides", "rank_places") for k in (cfg.get(b) if isinstance(cfg.get(b), dict) else ())}
    tr = tier_rank_of_group(model, _parse_ctx(title).get("group"))
    if not tr or not own & {tr[0], held}:
        return False
    if not kept:
        b = Builder(model, n)
        kept.update(b=b, R=b.build())
        kept["cfs"] = prepare_cfs(kept["R"]["cfs"].values())
    b, R = kept["b"], kept["R"]
    new = _whatif_score(b, R, evaluate(kept["cfs"], title, app, size_gib=size / 1024 ** 3 if size else None), pname)
    rank = R["tier_cf"].get(held)
    old = max(_whatif_score(b, R, _predicted_file_formats(kept["cfs"], f, app), pname), _whatif_score(b, R, {rank} if rank else (), pname))
    v = variant_of(pname or "")
    th = dict(R.get("thresholds") or {}, **(b.variant_scores(R, v)[1] or {} if v else {}))
    return new - old >= th.get("minUpgradeFormatScore", 1)


def size_first(model, n):
    """1.2.5: this Managed library's own scores put the compact x265 encodes over QxR (a "Smallest files" library)"""
    cfg = model.inst(n) or {}
    if cfg.get("mode") != "tiered" or not isinstance(cfg.get("score_overrides"), dict):
        return False
    sc = Builder(model, n).scores()
    return _cf_int(sc.get("compact")) and _cf_int(sc.get("qxr")) and sc["compact"] > sc["qxr"]


def queue_review(model, n, cli, app, episode_files=None):
    """episode_files: {seriesId: [files]} already read (the audit's misscored_files pass); others are read here"""
    model = library_model(model, n)          # the library's own rank moves (rank-moves.json schema 2)
    profs = {p["id"]: p["name"] for p in cli.get("/qualityprofile")}
    q = queue_read(cli, app, "&includeEpisode=true&includeSeries=true&includeMovie=true")
    if queue_truncated(q):
        # a season pack split across the cut would be judged on part of its records: judge nothing
        print(f"  {n}: the queue has {q.get('totalRecords')} records, more than this tool reads; nothing judged")
        return []
    # a download the arr matched to no title has no profile, runtime or original language to judge it by
    recs = [r for r in q.get("records") or [] if r.get("movie") or r.get("series") or r.get("movieId")
            or r.get("seriesId")]
    by_dl = collections.defaultdict(list)
    for r in recs:
        by_dl[r.get("downloadId") or r["id"]].append(r)
    hist = {}
    for page in range(1, 6):
        h = cli.get(f"/history?page={page}&pageSize=1000&eventType=1&sortKey=date&sortDirection=descending") or {}
        for x in h.get("records") or []:
            if x.get("downloadId") in by_dl and (x.get("data") or {}).get("size") and x["downloadId"] not in hist:
                hist[x["downloadId"]] = int(x["data"]["size"])
        if len(h.get("records") or []) < 1000 or len(hist) >= len(by_dl):
            break
    files, movie_files = {}, {}
    if app == "sonarr":
        for sid in {r.get("seriesId") for r in recs} - {None}:     # a download matched to no series has no id
            got = (episode_files or {}).get(sid)
            for f in (got if got is not None else cli.get(f"/episodefile?seriesId={sid}") or []):
                files[f["id"]] = f
    else:
        # one /moviefile call per 200 movies, not one per download
        for f in scored_movie_files(cli, [r["movieId"] for rs in by_dl.values() for r in rs[:1]
                                          if r.get("movieId") is not None]).values():
            movie_files.setdefault(f.get("movieId"), f)
    out, own_order = [], {}
    # only the guards this library has: language_blocks (code tags, Polish voice-over, AI dubs), language_guards (RU/UA dubs)
    lang_parts = ([model.lang_code_re(), model.rx("polish_voiceover"), model.ai_dub_re()]
                  if model.feat(n, "language_blocks") else []) + \
        ([model.rx(k) for k in ("foreign", "foreign_multi", "rus_ukr")] if language_guards_on(model.inst(n) or {}) else [])
    langre = re.compile("|".join(lang_parts), re.I) if lang_parts else None
    for dl, rs in by_dl.items():
        r = rs[0]
        title = r.get("title") or ""
        item = r.get("series") or r.get("movie") or {}
        pname = profs.get(item.get("qualityProfileId"), "")
        pol = variant_of(pname) or "Standard"
        size = hist.get(dl) or r.get("size") or 0
        nr = release_rank(model, title)
        ncodec = "x265" if re.search(model.rx("x265"), title, re.I) else "x264" if re.search(model.rx("x264"), title, re.I) else "?"
        if app == "sonarr":
            fl = [files.get(e.get("episodeFileId")) for e in queue_episodes(rs) if e.get("hasFile")]
            fl = [f for f in fl if f]
            n_eps = queue_episode_count(rs)       # a grouped (Sonarr 5) record covers several episodes
            runtime = item.get("runtime") or 45
        else:
            fl = [movie_files[r["movieId"]]] if r.get("movieId") in movie_files else []
            n_eps = 1
            runtime = item.get("runtime") or 100
        per = size / max(1, n_eps) / 1048576
        why = []
        if size and per / runtime < model.d["size_floor"]["min"] and model.feat(n, "size_floor"):
            why.append(f"under {model.d['size_floor']['min']} MB/min")
        # a language tag is only "wrong" on an English-original title: Korean/foreign originals (and English dubs
        # of foreign films) are wanted. No original language on record -> don't flag (removal is the costly side).
        orig = ((item.get("originalLanguage") or {}).get("name") or "").lower()
        if langre and langre.search(title) and orig == "english":
            why.append("wrong-language tag")
        if fl:
            missing = n_eps - len(fl)
            for f in fl:
                if file_codec(f) == "x265":
                    tr = tier_rank_of_group(model, f.get("releaseGroup"))
                    g = (f.get("releaseGroup") or "").strip()
                    own_repack = bool(g) and bool(re.search(r"\b(repack|proper|rerip)\d?\b", title, re.I)) and \
                        bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])", title,
                                       0 if g == "Kira" else re.I))
                    if tr and tr[1] >= 3 and nr <= tr[1] and not (own_repack and nr == tr[1]) and \
                            not own_order_over(model, n, app, title, size, f, tr[0], pname, own_order):
                        why.append(f"would replace top-tier x265 ({f.get('releaseGroup')})")
                        break
            if pol == "Keep" and not missing:
                why.append("Keep title")
            # compare totals over the distinct files: a double-episode file (S01E01E02) is referenced by two queue
            # records, and averaging it per record made a +10 % double-episode release look half the size
            uniq = list({f["id"]: f for f in fl}.values())
            old_total = sum(f.get("size") or 0 for f in uniq)
            oc = {file_codec(f) for f in uniq}
            # size 0 = not known yet (a magnet still fetching metadata): no evidence, so no "smaller" flag
            if not missing and oc == {"x264"} and ncodec == "x264" and old_total and size and \
                    size / old_total < SAME_SIZE_X264:
                why.append("same-size or smaller x264")
            if not missing and pol == "Efficient" and ncodec == "x264":
                why.append("x264 on an Efficient show")
            if app == "radarr" and pol == "Lossless" and nr < LOSSLESS_X264_MIN_RANK:
                why.append("lossless x264 replaced by a non-top tier")
        out.append({"instance": n, "queue_id": r["id"], "downloadId": dl, "title": item.get("title"),
                    "release": title, "episodes": n_eps, "policy": pol, "why": why,
                    "protocol": (r.get("protocol") or "").lower(), "indexer": r.get("indexer") or "",
                    "client": r.get("downloadClient") or "",
                    **({"grouped": True} if app == "sonarr" and any(queue_grouped(x) for x in rs) else {})})
    return out


def cmd_queue_review(model, args):
    banner(model, "queue-review")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"queue-{now():%Y%m%d-%H%M%S}.jsonl"))
    flagged = failed = 0
    privacy = None
    for n, (cli, app, ver) in clients.items():
        if model.protected(n):
            continue
        seed = seed_targets_once(cli)
        cats = None                    # read once per library, only when a kept torrent may move category
        rows = queue_review(model, n, cli, app)
        bad = [r for r in rows if r["why"]]
        print(f"\n===== {n}: {len(rows)} downloads, {len(bad)} not worth keeping")
        ig = ignored_conf(model.c)
        for r in bad:
            ign = download_ignored(ig, r.get("downloadId"), None, r.get("client"))
            if not ign and r.get("protocol") == "torrent" and any(ig.values()):
                if privacy is None:
                    privacy = {"snap": qbit_snapshot(model, clients), **prowlarr_privacy(model),
                               **queue_owners_ctx(model, clients)}
                ign = ((privacy["snap"].get("torrents") or {}).get(str(r.get("downloadId") or "").lower()) or
                       {}).get("ignored") or ""
            if ign:
                print(f"  SKIP {r['title']}: {ign}")
                continue
            print(f"  REMOVE {r['title']} x{r['episodes']}: {'; '.join(r['why'])}\n         {r['release'][:100]}")
            if args.apply and r.get("grouped"):
                print("         not removed: a grouped (Sonarr 5 /api/v5) queue record; this tool removes through "
                      "/api/v3 ids only")
                continue
            if args.apply:
                # Usenet downloads stay in the client (the owner's rule: complete/incomplete are never cleaned).
                # A torrent leaves the client only when it is known public and seeded (the queue-clean guards).
                fc = "false"
                if r.get("protocol") == "torrent":
                    if privacy is None:
                        privacy = {"snap": qbit_snapshot(model, clients), **prowlarr_privacy(model),
                                   **queue_owners_ctx(model, clients)}
                    snap = privacy["snap"]
                    t = (snap.get("torrents") or {}).get(str(r.get("downloadId") or "").lower()) \
                        if snap.get("ok") else None
                    keep = torrent_keep_reason(r.get("indexer") or "", t, snap, privacy, seed, n,
                                               dc_name=r.get("client"))
                    if keep:
                        r["keep_in_client"] = keep
                        print(f"         kept in the download client: {keep}")
                    else:
                        fc = "true"
                cli.journal = journal          # attempt, then ok / error / unknown, before each send
                path = f"/queue/{r['queue_id']}?removeFromClient={fc}&blocklist=false&skipRedownload=true" \
                       f"&changeCategory=false"
                if r.get("keep_in_client") and change_category_on(model):
                    if cats is None:
                        try:
                            cats = post_import_categories(cli.get("/downloadclient") or [], app) or {}
                        except (RuntimeError, urllib.error.URLError, OSError, AttributeError):
                            cats = {}
                    path = with_change_category(path, r, cats, (privacy or {}).get("snap"))
                    if "changeCategory=true" in path:
                        print("         moved to its post-import category in the client")
                    elif r.get("category_kept"):
                        print(f"         {r['category_kept'][:200]}")
                cli.queue_move_category = path if "changeCategory=true" in path else None
                try:
                    cli.delete(path)
                except (RuntimeError, OSError) as e:
                    failed += 1
                    print(f"         no clear answer, it may or may not have been removed: {redact(e)}"
                          if write_outcome(e) == "unknown" else f"         NOT removed: {redact(e)}")
                    continue
        flagged += len(bad)
    print(f"\n{flagged} download(s) {'removed (not blocklisted)' if args.apply else 'would be removed (add --apply)'}"
          + (f"; {failed} could not be removed" if failed else ""))
    return 1 if failed else 0


# ================================================================= import-as
# a download whose only problem is which title it belongs to: the arr's own words for that, and nothing else
IMPORT_AS_REASONS = {"UnknownMovie", "UnknownSeries", "UnableToParse", "MatchedToMovieById", "MatchedToSeriesById",
                     "NotInGrabHistory", "UnverifiedSceneMapping"}
_RX_IMPORT_AS = re.compile(r"matched to (series|movie) by id|unknown (series|movie)|unable to parse|"
                           r"was not found in the grab history|found matching (series|movie) via grab history|"
                           r"manual import required", re.I)


def import_as_problems(it):
    """-> reasons this /manualimport item is NOT only a title mismatch ([] = may be imported as the chosen title)"""
    out = []
    for rj in it.get("rejections") or []:
        reason, msg = str(rj.get("reason") or ""), str(rj.get("message") or rj.get("reason") or "")
        name = import_reason_name(rj)
        # the v3 API sends the arr's text in reason ("Unknown Series"); a known name that is not a title problem
        # (an upgrade, a sample, a dangerous file) refuses even when its text happens to mention a title
        if name in IMPORT_AS_REASONS or (name not in IMPORT_REASON_CAT and _RX_IMPORT_AS.search(msg)):
            continue
        out.append(msg or reason or "rejected")
    return out


def in_folder(path, folder):
    """path is folder or inside it, whatever the slashes and the case (Windows paths too); False with no folder"""
    p, top = (str(x or "").replace("\\", "/").rstrip("/").lower() + "/" for x in (path, folder))
    return top != "/" and p.startswith(top)


def force_import_held(cli, app, tid):
    """-> held(entry): the files the library has now that importing this entry makes the arr delete first, each {"id",
    "file", "size", "quality", "episodes"}. Radarr: every file of the movie; Sonarr: the files of the entry's episodes (one
    can hold more episodes than the entry). Stops when the arr's answer doesn't say: no file must be known, not assumed"""
    def unread(why):
        die(f"Radarr/Sonarr's current file can't be read, so this import could replace it unseen: nothing was imported ({why})")
    try:
        if app == "radarr":
            item, files, eps = cli.get(f"/movie/{int(tid)}"), cli.get(f"/moviefile?movieId={int(tid)}"), []
        else:
            item, files = cli.get(f"/series/{int(tid)}"), cli.get(f"/episodefile?seriesId={int(tid)}")
            eps = cli.get(f"/episode?seriesId={int(tid)}")
    except Exception as e:                        # noqa: BLE001  unreadable: refused
        unread(redact(f"{type(e).__name__}: {e}")[:160])
    if not isinstance(item, dict) or item.get("id") != tid or not isinstance(files, list) or not isinstance(eps, list) or \
            not all(isinstance(x, dict) and _plain_int(x.get("id")) for x in files + eps):
        unread("an answer of another shape")
    by_id = {x["id"]: x for x in files}
    if app == "radarr" and _int0(item.get("movieFileId")) > 0:
        by_id.setdefault(item["movieFileId"], {"id": item["movieFileId"]})
    known = {e["id"]: e for e in eps}

    def held(entry):
        if app == "radarr":
            ids = sorted(by_id)
        else:
            if any(i not in known for i in entry["episodeIds"]):
                unread("an episode of it isn't in the show's list")
            ids = sorted({_int0(known[i].get("episodeFileId")) for i in entry["episodeIds"]} - {0})
        out = []
        for i in ids:
            x = by_id.get(i) or {}
            out.append({"id": i, "file": str(x.get("relativePath") or x.get("path") or "its current file")[:300],
                        "size": x.get("size") if _qb_num(x.get("size")) else 0,
                        "quality": str(((x.get("quality") or {}).get("quality") or {}).get("name") or "")[:40],
                        "episodes": ", ".join(f"S{_int0(e.get('seasonNumber')):02d}E{_int0(e.get('episodeNumber')):02d}"
                                              for e in eps if e.get("episodeFileId") == i)[:200]})
        return out
    return held


def import_twins(entries):
    """the places in entries of files that share a movie or an episode with another one: the arr imports a command's files
    one at a time and reads the title again for each, so the second would delete the first from the library"""
    seen = {}
    for i, f in enumerate(entries):
        for x in [("movie", f.get("movieId"))] if f.get("movieId") else [("ep", e) for e in f.get("episodeIds") or []]:
            seen.setdefault(x, []).append(i)
    return {i for at in seen.values() if len(at) > 1 for i in at}


IMPORT_TWIN_WHY = ("another file of this download is for the same film or episode: the second would replace the first. "
                   "Import the right one in Radarr/Sonarr by hand")


def import_key(entries, rows, recycle):
    """a preview's fingerprint of what an import brings in and deletes: the entries it sends, each file's size, the files
    it replaces and the Recycle Bin. Another of any of them since the preview stops the import"""
    gone = sorted({(x["id"], x["file"], x["size"]) for r in rows for x in r.get("replaces") or []})
    return hashlib.sha1(json.dumps([entries, [r.get("size") for r in rows], gone, recycle],
                                   sort_keys=True).encode()).hexdigest()[:16]


def force_import_recycle(cli):
    """the arr's Recycle Bin folder, "" when it has none, None when that can't be read"""
    try:
        mm = cli.get("/config/mediamanagement")
    except Exception:                             # noqa: BLE001  the confirm page says it isn't known
        return None
    return str(mm.get("recycleBin") or "").strip()[:300] if isinstance(mm, dict) and "recycleBin" in mm else None


def import_as_plan(cli, app, download_id, target_id=None):
    """-> (rows, refusals, target title). A row is one file, the ManualImport entry it would send and the files the arr
    deletes from the library for it (1.2.1: "replaces", force_import_held)"""
    dl = urllib.parse.quote(str(download_id))
    # a download matched to no title (the usual reason for import-as) is listed only with the includeUnknown flags
    q = queue_read(cli, app, "&includeMovie=true&includeSeries=true&includeEpisode=true")
    recs = [r for r in q.get("records") or [] if str(r.get("downloadId") or "").lower() == str(download_id).lower()]
    if not recs:
        return [], [f"download {download_id} is not in the queue"], None
    key = "movieId" if app == "radarr" else "seriesId"
    target_id = target_id or recs[0].get(key)
    if not target_id:
        return [], [f"Radarr/Sonarr has no {'movie' if app == 'radarr' else 'series'} for it: pass "
                    f"--{'movie' if app == 'radarr' else 'series'}-id"], None
    item = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{int(target_id)}") or {}
    label = f"{item.get('title')} ({item.get('year')})"
    # a Usenet download: only when the arr can't then delete the job's files (Remove Completed known off)
    why = force_import_usenet_refusal(cli, recs[0])
    if why:
        return [], [why], label
    first = cli.get(f"/manualimport?downloadId={dl}&filterExistingFiles=false") or []
    refusals = []
    for it in first:                     # the arr's own verdict, before our hint: only a title problem may be overridden
        bad = import_as_problems(it)
        if bad:
            refusals.append(f"{it.get('relativePath') or it.get('path')}: {'; '.join(bad)}")
    # Sonarr 4 answers a read with seriesId with that series' LIBRARY files (the download id is ignored, no
    # rejections), and importing those deletes them; Sonarr 5 and Radarr keep to the download. So Sonarr 4 (and a
    # Sonarr whose version isn't known) is asked by download only: its first answer, when it names this series
    by_download = app == "sonarr" and not sonarr_5(getattr(cli, "version", None))
    again = first if by_download else \
        cli.get(f"/manualimport?downloadId={dl}&{key}={int(target_id)}&filterExistingFiles=false") or []
    listed = {it.get("path") for it in first}
    home = str(item.get("path") or "")
    rows = []
    for it in again:
        bad = import_as_problems(it)
        name = it.get("relativePath") or it.get("path")
        if by_download and (it.get("series") or {}).get("id") != int(target_id):
            refusals.append(f"{name}: Sonarr doesn't match it to {label}, and Sonarr 4 can't be asked to from here: "
                            "import it in Sonarr (Activity → Queue → Manual Import)")
            continue
        if not it.get("path") or it["path"] not in listed or in_folder(it["path"], home):
            refusals.append(f"{name}: not a file of this download (it may be {label}'s own library file)")
            continue
        if bad:
            refusals.append(f"{name} as {label}: {'; '.join(bad)}")
            continue
        if not it.get("quality"):
            refusals.append(f"{name}: Radarr/Sonarr gave no quality for it")
            continue
        f = {"path": it.get("path"), "folderName": it.get("folderName"), "downloadId": download_id,
             "quality": it.get("quality"), "languages": it.get("languages") or [],
             "releaseGroup": it.get("releaseGroup") or "", "indexerFlags": it.get("indexerFlags") or 0}
        if app == "radarr":
            f["movieId"] = int(target_id)
        else:
            eps = [e.get("id") for e in it.get("episodes") or [] if e.get("id")]
            if not eps:
                refusals.append(f"{name}: no episode of {label} matches it")
                continue
            f.update(seriesId=int(target_id), episodeIds=eps, releaseType=it.get("releaseType") or "singleEpisode")
        eps_txt = ", ".join(f"S{e.get('seasonNumber', 0):02d}E{e.get('episodeNumber', 0):02d}"
                            for e in it.get("episodes") or [])
        rows.append({"file": name, "size": it.get("size") or 0, "quality": ((it.get("quality") or {}).get("quality")
                                                                             or {}).get("name"),
                     "episodes": eps_txt, "entry": f})
    refusals += [f"{rows[i]['file']}: {IMPORT_TWIN_WHY}" for i in sorted(import_twins([r["entry"] for r in rows]))]
    if rows and not refusals:
        held = force_import_held(cli, app, int(target_id))
        for r in rows:
            r["replaces"] = held(r["entry"])
    if not again and not refusals:
        refusals.append("Radarr/Sonarr lists no importable file in it")
    return rows, refusals, label


def cmd_import_as(model, args):
    """staged: prints what it would import; --apply sends one ManualImport command for the listed files"""
    banner(model, "import-as")
    n = args.instance
    if model.inst(n) is None:
        die(f"{n} is not in the config")
    if model.protected(n):
        die(f"{n} is protected: import it in Radarr/Sonarr (Activity → Queue → Manual Import); this tool never writes there")
    clients = connect(model, [n])
    if n not in clients:
        die(f"{n} is not reachable")
    cli, app, ver = clients[n]
    target = args.movie_id if app == "radarr" else args.series_id
    rows, refusals, label = import_as_plan(cli, app, args.download, target)
    one_line = lambda x: re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", "?", str(x))  # noqa: E731  the page reads these lines
    for r in rows:
        print(f"  IMPORT {one_line(r['file'])} ({r['size'] / 1e9:.1f} GB, {r['quality']})"
              + (f" {r['episodes']}" if r["episodes"] else "") + f" -> {one_line(label)}")
    for x in refusals:
        print(f"  REFUSED {x}")
    gone = {x["id"]: x for r in rows for x in r.get("replaces") or []}
    recycle = force_import_recycle(cli) if gone and not refusals else None
    for x in gone.values():
        print(f"  REPLACES {one_line(x['file'])} ({x['size'] / 1e9:.1f} GB, {x['quality'] or '?'})"
              + (f" {x['episodes']}" if x["episodes"] else ""))
    if gone:
        print("  The library has " + ("this file" if len(gone) == 1 else "these files") + " now, and Radarr/Sonarr deletes "
              + ("it" if len(gone) == 1 else "them") + " first.\n  " +
              ("RECYCLE BIN NOT READ" if recycle is None else f"RECYCLE BIN {one_line(recycle)}" if recycle else
               "NO RECYCLE BIN: gone for good"))
    if refusals or not rows:
        print("\nnothing imported: " + (IMPORT_TWIN_WHY if refusals and all(x.endswith(IMPORT_TWIN_WHY) for x in refusals) else
                                        "every file must have only a title problem (fix the rest in Radarr/Sonarr)"))
        return 1
    key = import_key([r["entry"] for r in rows], rows, recycle)
    if not args.apply:
        print(f"\n{len(rows)} file(s) would be imported as {one_line(label)}. Check the title, then add --apply.")
        print(f"KEY {key} ({len(rows)} in, {len(gone)} replaced)")
        return 0
    if getattr(args, "key", None) is not None and args.key != key:
        die("what Radarr/Sonarr would import or replace changed since you looked; look again")
    journal = Journal(state_path(model, "journals", f"import-as-{now():%Y%m%d-%H%M%S}.jsonl"))
    # copy (hardlink or copy): never "auto", which the arr turns into a move for a Usenet job
    body = {"name": "ManualImport", "importMode": "copy", "files": [r["entry"] for r in rows]}
    journal.write(n, "POST", "/command", body, phase="attempt")
    try:
        res = cli.post("/command", body) or {}
    except (RuntimeError, urllib.error.URLError, http.client.HTTPException, OSError) as e:
        phase, why = write_outcome(e), redact(f"{type(e).__name__}: {e}" if not isinstance(e, RuntimeError) else e)
        journal.write(n, "POST", "/command", None, phase=phase, error=why[:300])
        if phase == "error":
            die(f"the import was not accepted: {why} (journal: {journal.path})")
        die(f"no clear answer from {n} ({why[:200]}): the import may or may not have started; look at Radarr/Sonarr's "
            f"Activity before trying again (journal: {journal.path})")
    journal.write(n, "POST", "/command", {"id": res.get("id"), "status": res.get("status")}, phase="ok")
    print(f"\nimport of {len(rows)} file(s) as {label} sent (command {res.get('id')}); journal: {journal.path}")
    return 0


# ================================================================= audit
def cmd_audit(model, args):
    banner(model, "audit")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    rep = [f"# arrtool audit {now():%Y-%m-%d %H:%M}\n"]
    snap, mism, fonly, monrev, effref = {}, {}, {}, {}, {}
    n_mis, mis_titles = 0, set()
    for n, (cli, app, ver) in clients.items():
        rep.append(f"\n## {n} ({app} {ver}){' PROTECTED' if model.protected(n) else ''}")
        if model.protected(n):
            path, items, profs, got = "/movie" if app == "radarr" else "/series", None, None, {}
            try:
                items, profs = cli.get(path) or [], cli.get("/qualityprofile") or []
            except (RuntimeError, *NO_ANSWER_ERRORS):
                items = None                                          # each check below reads, and says, for itself
            # the single Monitor… / Unmonitor… act on a protected library too, so its rows are listed as well. It goes
            # first: the files it reads are kept in got, and the file-only check takes them from there (1.3.0)
            review = audit_monitor_review(model, n, cli, app, monrev, items, profs, got)
            rep += _audit_file_only(model, n, cli, app, fonly, items, profs, got)        # reading only: a report
            rep += review
            try:
                rep += [x for x in (note_library_ids(model, n, app, cli.get(path) if items is None else items),) if x]
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                rep.append(f"- its titles' numbers weren't read ({redact(str(e))[:100]})")
            continue
        read_at = now().isoformat(timespec="seconds")     # before the first read: what is imported later is newer
        live = read_live(cli, app)
        ops, R = plan_instance(model, n, app, live)
        f = invariants(model, n, R, live["cfs"], live["profiles"])
        rep.append(f"- drift: not known: {unproven_words(n, ops, False)}" if ops.get("unproven") else
                   f"- drift: {count_ops(ops)} difference(s) from desired{rollout_words(ops)}; {len(f)} invariant "
                   "failure(s)")
        rep += [f"  - {x}" for x in f[:20]]
        files, ep_files, remux, all_eps = [], {}, [], {}   # remux: files held as Remux that are encodes (repair-quality)
        mis = misscored_files(model, n, cli, app, live["items"], collect=files,
                              profiles={p["id"]: p["name"] for p in live["profiles"]}, episode_files=ep_files,
                              remux=remux, file_lists=all_eps)
        # the profiles with Upgrades Allowed off, so the estimate leaves out files no upgrade can replace
        snap[n] = {"app": app, "files": files, "read_at": read_at, "unsure": files_unsure(app, live["items"], files),
                   "noup_profiles": sorted(str(p.get("name")) for p in live["profiles"]
                                           if p.get("upgradeAllowed") is False and p.get("name")),
                   # whether the app said of any file if it is below the quality cutoff (low_q): False is not "none are"
                   "low_q_read": any(isinstance(f, dict) and isinstance(f.get("qualityCutoffNotMet"), bool) for f in (
                       (it.get("movieFile") for it in live["items"]) if app == "radarr" else (f for fs in all_eps.values() for f in fs))),
                   # 1.1.3 (PROB-6): the library's own scored formats, so a file is scored offline as the arr scores it
                   "own": own_scored_formats(live, ops.get("foreign_scored"))}
        mism[n] = mismatch_report(n, app, mis, files, remux)
        # the whole count (rows are capped): a later audit --merge adds a library it leaves out from these
        by_t = {m["title"] for m in mis}
        mism[n]["misscored"], mism[n]["misscored_titles"] = len(mis), len(by_t)
        rep += _audit_file_only(model, n, cli, app, fonly, live["items"], live["profiles"], all_eps)
        rep += audit_monitor_review(model, n, cli, app, monrev, live["items"], live["profiles"], all_eps)
        rep += audit_efficient_refusals(model, n, cli, app, R, effref, live["items"], live["profiles"], all_eps)
        if remux:
            rep.append(f"- held as Remux but encoded: {len(remux)} file(s) (repair-quality shows them, --apply fixes)")
        sizes = relabel_size_counts(model, n, app, files, live["items"])
        if sizes:
            lo = (f"up to {sizes[0]} files score Large but are under {model.d['lo_gbh']} GB/h (relabel-lo)"
                  if sizes[0] is not None else "relabel-lo is off here (features.lo_label)")
            hq = (f"up to {sizes[1]} x264 files are at or over the HQ rate ({model.d['hq_gbh']} GB/h) (relabel-hq)"
                  if sizes[1] is not None else "relabel-hq is off here (features.hq_label)")
            rep.append(f"- x264 sizes by runtime: {lo}")
            rep.append(f"- x264 sizes by runtime: {hq}")
            if sizes[0] is not None or sizes[1] is not None:
                rep.append("  (the commands' dry runs list them: they also ask Radarr/Sonarr how each file scores)")
        try:
            history_rollup(model, n, app, cli, files, mis, live["items"])
        except Exception as e:                       # trend data is a side product: never stop the audit
            rep.append(f"- history rollup skipped: {str(e)[:100]}")
        by = collections.Counter(m["title"] for m in mis)
        n_mis += len(mis)
        mis_titles.update((n, t) for t in by)
        rep.append(f"- mis-scored x265 files: {len(mis)} in {len(by)} titles "
                   f"({sum(1 for m in mis if m['monitored'])} in monitored titles)")
        rep += [f"  - {t}: {k}" for t, k in by.most_common(15)]
        qr = queue_review(model, n, cli, app, episode_files=ep_files)
        ep_files = None
        rep.append(f"- queue: {len(qr)} downloads, {sum(1 for r in qr if r['why'])} flagged by queue-review")
        rep += [x for x in (note_library_ids(model, n, app, live["items"]),) if x]
        drop_unlisted(model, n, live["items"], rep)
        if app == "sonarr" and mis:
            rep.append("- import-path check (why pack imports lost their release name):")
            # one line per title and season (a pack's episodes all came the same way), newest first
            recent, done, eps_of = [], set(), {}
            for m in sorted([m for m in mis if (m.get("dateAdded") or "") >= "2025"],
                            key=lambda m: m["dateAdded"] or "", reverse=True):
                if (m["item_id"], m["season"]) not in done and len(recent) < 8:
                    done.add((m["item_id"], m["season"]))
                    recent.append(m)
            for m in recent:
                if m["item_id"] not in eps_of:
                    eps_of[m["item_id"]] = cli.get(f"/episode?seriesId={m['item_id']}") or []
                eps = eps_of[m["item_id"]]
                ep = next((e for e in eps if e.get("episodeFileId") == m["file_id"]), None)
                if not ep:
                    continue
                # Sonarr's v3 API has no /history/episode (that is v5); the paged /history takes episodeId
                try:
                    h = cli.get(f"/history?page=1&pageSize=50&episodeId={ep['id']}&eventType=3") or []
                except RuntimeError as e:            # a side check: never let it stop the audit
                    rep.append(f"  - {m['title']} S{m['season']}: history unavailable ({str(e)[:80]})")
                    continue
                h = h if isinstance(h, list) else h.get("records", [])
                imp = [x for x in h if x.get("eventType") in ("downloadFolderImported", 3)]
                if imp:
                    d = imp[0].get("data") or {}
                    rep.append(f"  - {m['title']} S{m['season']}: imported via download client "
                               f"(downloadId {'yes' if imp[0].get('downloadId') else 'NO'}); dropped "
                               f"'{os.path.basename(d.get('droppedPath', '') or '')}' -> imported "
                               f"'{os.path.basename(d.get('importedPath', '') or '')}'")
                else:
                    rep.append(f"  - {m['title']} S{m['season']}: NO download-client import event "
                               f"(manual import, disk scan or script) — this is how the name was lost")
    n_mis, n_kept_titles, unread = audit_merge_kept(model, args, snap, mism, fonly, monrev, effref, rep, n_mis)
    write_snapshot(model, "snapshot-files.json.gz", snap)
    try:
        rejudge_upgrades(model, {"at": now().isoformat(timespec="seconds"), "instances": snap})
    except Exception as e:                       # the upgrade report's side of it: never stops the audit
        rep.append(f"- replaced with worse not judged again: {redact(str(e))[:100]}")
    write_json_atomic(state_path(model, "mismatches.json"),
                      {"at": now().isoformat(timespec="seconds"), "instances": mism}, indent=1)
    write_json_atomic(state_path(model, FILE_ONLY_FILE),
                      {"at": now().isoformat(timespec="seconds"), "instances": fonly}, indent=1)
    write_json_atomic(state_path(model, MONITOR_REVIEW_FILE),
                      {"at": now().isoformat(timespec="seconds"), "instances": monrev}, indent=1)
    write_json_atomic(state_path(model, EFFICIENT_REFUSE_FILE),
                      {"at": now().isoformat(timespec="seconds"), "instances": effref}, indent=1)
    path = state_path(model, f"audit-{now():%Y%m%d-%H%M%S}.md")
    write_text_atomic(path, "\n".join(rep) + "\n")
    print("\n".join(rep))
    print(f"\nreport: {path}")
    # the page's one-line summary (Tasks marks a non-zero count as Findings)
    print(f"AUDIT: {n_mis} mis-scored file(s) in {len(mis_titles) + n_kept_titles} title(s){unread}")
    return 0


def files_unsure(app, items, files):
    """the ids of the titles the app says have a file while this read listed none (a race with an import, an odd
    answer): their files are "not known", never gone"""
    have = {f.get("item") for f in files}
    return sorted(it["id"] for it in items or [] if isinstance(it, dict) and _plain_int(it.get("id"))
                  and it["id"] not in have and (it.get("hasFile") if app == "radarr" else
                                                (it.get("statistics") or {}).get("episodeFileCount")))


def audit_in_scope(model, args, n):
    """this audit run reads library n (--only, --exclude, --app): a library it leaves out keeps its last results"""
    only = getattr(args, "only", None)
    return not (only and n not in only) and not lib_skipped(model, n)


def audit_merge_kept(model, args, snap, mism, fonly, monrev, effref, rep, n_mis):
    """each library that didn't answer, and with --merge (1.1.2, 61) each one this run leaves out, keeps its entry from
    the last audit's snapshot and reports (keep_last: only libraries still in the config). A file that can't be read
    keeps nothing of it: those libraries then show no result until the next full audit, never a made-up one.
    -> (mis-scored files with the kept ones, kept titles, the last line's words for the libraries not read)"""
    down = libs_not_read(model)
    scoped = {n for n in model.c.get("instances") or {} if not audit_in_scope(model, args, n)} \
        if getattr(args, "merge", False) else set()
    names = scoped | set(down)
    try:
        kept = set(keep_last(model, read_snapshot(model.state_dir, "snapshot-files.json.gz"), snap, names, scoped))
    except SNAPSHOT_READ_ERRORS:
        kept = set()
    for fname, into in (("mismatches.json", mism), (FILE_ONLY_FILE, fonly), (MONITOR_REVIEW_FILE, monrev),
                        (EFFICIENT_REFUSE_FILE, effref)):
        kept |= set(keep_last(model, last_report(model, fname), into, names, scoped))
    titles = 0
    for n in sorted(kept):
        m = mism.get(n) if isinstance(mism.get(n), dict) else {}
        if isinstance(m.get("misscored"), int):
            n_mis += m["misscored"]
            titles += m.get("misscored_titles") if isinstance(m.get("misscored_titles"), int) else 0
        else:                                    # an audit from before 1.1.2: its counts by cause, its rows' titles
            n_mis += sum(v for v in (m.get("counts") or {}).values() if isinstance(v, int))
            titles += len({r.get("title") for r in m.get("rows") or [] if isinstance(r, dict)})
    if kept:
        rep.append(f"\n(not read this run, kept from the last audit: {', '.join(sorted(kept))})")
    return n_mis, titles, not_read_words(down, kept & set(down))


# ================================================================= what-if (read-only, offline)
WHATIF_X264 = {"t1": "br1", "t2": "br2", "t3": "br3"}


# the condition kinds this tool can judge offline (_spec_ok); a format with any other is never judged by guess
OWN_SPEC_KINDS = frozenset(("ReleaseTitleSpecification", "ReleaseGroupSpecification", "SourceSpecification",
                            "ResolutionSpecification", "QualityModifierSpecification", "SizeSpecification",
                            "ReleaseTypeSpecification"))


def own_scored_formats(live, foreign):
    """1.1.3 (PROB-6): the formats this tool didn't build that a scored profile gives points (the plan's foreign_scored),
    for the audit's snapshot: {"formats": [{"name", "specifications"}], "scores": {profile: {name: score}},
    "unread": [names whose conditions can't be judged offline]}. The arr counts them on every file, so a file's score
    without them is not the arr's score (an own "MP4" format at -500 is why the same release keeps coming back)"""
    by = {c.get("name"): c for c in live.get("cfs") or [] if isinstance(c, dict)}
    out = {"formats": [], "scores": {}, "unread": []}
    for row in foreign or []:
        nm = row.get("name") if isinstance(row, dict) else None
        specs = [s for s in (by.get(nm) or {}).get("specifications") or [] if isinstance(s, dict)]
        if not specs or any(s.get("implementation") not in OWN_SPEC_KINDS for s in specs) or \
                regex_unreadable(specs):
            if nm:
                out["unread"].append(nm)
            continue
        out["formats"].append({"name": nm, "specifications": specs})
        for prof, sc in row.get("profiles") or []:
            if _cf_int(sc) and sc:
                out["scores"].setdefault(str(prof), {})[nm] = sc
    return out


def snapshot_hours(it, f):
    """a file's running time in hours, or None when it isn't known: MediaInfo's, else a movie's own runtime (a Sonarr file
    can hold several episodes, so a series' runtime says nothing about it)"""
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    rt = it.get("runtime") if f.get("seasonNumber") is None else None
    h = runtime_hours({"runTime": str(mi.get("runTime") or "")}, rt if _plain_int(rt) and rt > 0 else 0)
    return round(h, 3) if h > 0.05 else None


def snapshot_file(it, f, profiles):
    q = (f.get("quality") or {}).get("quality") or {}
    # 1.2.10 (M2-2): a file of a season that isn't monitored isn't searched for, though its show is monitored
    off = any(isinstance(s, dict) and s.get("monitored") is False and s.get("seasonNumber") == f.get("seasonNumber")
              for s in it.get("seasons") or [])
    # tvdbId/tmdbId: the page stages overlay Keep/Efficient entries from these (ids only, nothing secret)
    row = {"item": it.get("id"), "title": it.get("title"), "year": it.get("year"), "season": f.get("seasonNumber"),
            "tvdbId": it.get("tvdbId"), "tmdbId": it.get("tmdbId"),
            "name": f.get("sceneName") or f.get("relativePath") or f.get("path") or "",
            # the file name with its extension: offline scoring scores a file as the arr does (File on disk)
            "file": _base_name(f.get("relativePath") or f.get("path") or ""),
            "scene": bool(f.get("sceneName")), "group": f.get("releaseGroup") or "", "size": f.get("size") or 0,
            "res": q.get("resolution") or 1080, "codec": file_codec(f), "monitored": False if off else it.get("monitored"),
            "profile": profiles.get(it.get("qualityProfileId"), ""), "src": file_source(f)}
    hours = snapshot_hours(it, f)
    if hours:
        row["hours"] = hours           # 1.3.0 (M5-4): the Estimate compares GB per hour; without a time it can't
    if f.get("qualityCutoffNotMet") is True:
        row["low_q"] = True            # 1.2.11 (M2-2): the arr wants it in a better quality, whatever it scores
    if f.get("dateAdded"):
        # which import it is (file_provenance): was it picked by hand? (the plan's FILES DEMOTED, what-if)
        row.update(fid=f.get("id"), added=f["dateAdded"])
    if "remux" in json.dumps(f.get("quality") or {}).lower():
        row["remux"] = True            # audit's x264 size counts leave a Remux out, as relabel-lo / relabel-hq do
    if reencode_suspect(row) and _cf_int(f.get("customFormatScore")):
        row["arr_score"] = f["customFormatScore"]      # 1.1.3 (PROB-13): what the arr scores it, for its row
    return row


def write_snapshot(model, fname, data):
    """what the last audit / groups-report saw, for what-if. Titles, file names, groups, sizes: no keys, no URLs."""
    path = state_path(model, fname)
    tmp = path + ".tmp"
    # one encode and one write: json.dump into a text gzip made millions of tiny writes (3x slower)
    blob = json.dumps({"at": now().isoformat(timespec="seconds"), "instances": data}).encode("utf-8")
    with gzip.open(tmp, "wb") as fh:
        fh.write(blob)
    os.replace(tmp, path)
    statedb.put_snapshot(os.path.dirname(path), fname)       # 1.1.0 dual write (quiet on a database error)


# what reading a snapshot can raise: a missing or bad file (OSError, BadGzipFile among them), bad JSON (ValueError), a
# cut-off file (EOFError) and a corrupt deflate stream (zlib.error, which is none of those)
SNAPSHOT_READ_ERRORS = (OSError, ValueError, EOFError, zlib.error)


def read_snapshot(state_dir, fname):
    path = os.path.join(state_dir, fname)
    if not os.path.exists(path):
        return None
    got = statedb.read_snapshot(state_dir, fname)       # the database's copy when it is the file's current one
    if got is not None:
        return got
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def x264_text_losses(model, snap=None):
    """{library: x264 files the last audit saw whose name (scene name, else file name) has no x264, h264 or AVC}: the
    files that lose their x264 rank once decisions.require_x264_text is on. Managed (tiered) libraries only; {} with
    no audit yet"""
    try:
        snap = read_snapshot(model.state_dir, "snapshot-files.json.gz") if snap is None else snap
    except SNAPSHOT_READ_ERRORS:
        snap = None
    rx = re.compile(model.rx("x264"), re.I)
    out = {}
    insts = snap.get("instances") if isinstance(snap, dict) else None
    for n, v in insts.items() if isinstance(insts, dict) else ():
        if (model.inst(n) or {}).get("mode") != "tiered" or not isinstance(v, dict):
            continue
        k = sum(1 for f in v.get("files") or [] if isinstance(f, dict) and f.get("codec") == "x264"
                and not rx.search(str(f.get("name") or "")))
        if k:
            out[n] = k
    return out


def whatif_targets(d):
    """tiers a group can be moved to: x265 tiers that hold names, the three x264 tiers, LQ, or none"""
    return [k for k, t in d["x265_tiers"].items() if t.get("names")] + list(WHATIF_X264) + ["lq", "none"]


def group_position(d, g):
    gl, pos = g.lower(), []
    pos += [k for k, t in d["x265_tiers"].items() if any(n.lower() == gl for n in t["names"])]
    for k, lst in d["x264_groups"].items():
        if any(x.lower() == gl for x in lst):
            pos.append(f"x264 list {k}")
    pos += [k for k in ("lq_groups", "lq_soft") if any(x.lower() == gl for x in d[k])]
    return pos


def move_refusal(d, g, t):
    """why moving group g to target t can't be done on tier data d, in plain words, or None. A move that would take
    the last group out of an x265 rank is refused: a rank with no group left has no group condition, so it would
    match every x265 release and stack on top of the real rank (a file scoring two ranks at once)."""
    if not isinstance(g, str) or not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
        return "a release group name is letters, digits and . _ + - only (up to 40)"
    if t not in whatif_targets(d):
        return "pick one of the ranks in the list"
    k = next((k for k in sole_group_ranks(d, g) if k != t), None)
    if k:
        cf = d["x265_tiers"][k].get("cf") or k
        return (f"{g} is the only group in {cf}. Moving it out would leave that rank with no group, and a rank with "
                "no group would match every x265 release, so files would score two ranks at once. Leave this group "
                f"where it is and change the rank's score instead: on the Ladder, type a score in {cf}'s score box "
                "for that library (-10000 blocks it: its releases are never grabbed)")
    return None


def sole_group_ranks(d, g):
    """the x265 rank keys whose only group is g (ranks no move may empty: move_refusal). A trusted-groups rank
    follows other lists and is never one."""
    gl = str(g or "").lower()
    out = []
    for k, tt in d["x265_tiers"].items():
        if tt.get("trusted_groups"):
            continue
        names = [n for n in tt.get("names") or [] if isinstance(n, str)]
        if names and all(n.lower() == gl for n in names):
            out.append(k)
    return out


def apply_moves(d, moves):
    """a copy of the tier data with each (group, target) move applied: the group leaves every tier, x264 list and LQ
    list it was on (trust flags such as no_trusted265_extra stay), then joins the target. A target x265 rank that
    excludes the group by name (QxR excludes Tigole and UTR, so their releases score as their own rank) stops
    excluding it, or the moved group's releases would match no rank at all. Pure."""
    return _apply_moves_in_place(copy.deepcopy(d), moves)


def _apply_moves_in_place(d, moves):
    targets = whatif_targets(d)
    for g, t in moves:
        if not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g or ""):
            die(f"what-if: '{g}' is not a release group name")
        if t not in targets:
            die(f"what-if: unknown tier '{t}' (one of: {', '.join(targets)})")
        gl = g.lower()
        for tt in d["x265_tiers"].values():
            tt["names"] = [n for n in tt["names"] if n.lower() != gl]
        for k in d["x264_groups"]:
            if k != "no_trusted265_extra":
                d["x264_groups"][k] = [x for x in d["x264_groups"][k] if x.lower() != gl]
        for k in ("lq_groups", "lq_soft"):
            d[k] = [x for x in d[k] if x.lower() != gl]
        if t in d["x265_tiers"]:
            d["x265_tiers"][t]["names"].append(g)
            if d["x265_tiers"][t].get("exclude"):
                d["x265_tiers"][t]["exclude"] = [x for x in d["x265_tiers"][t]["exclude"] if str(x).lower() != gl]
        elif t in WHATIF_X264:
            d["x264_groups"][WHATIF_X264[t]].append(g)
        elif t == "lq":
            d["lq_groups"].append(g)
    return d


# ---- the owner's rank moves (config/rank-moves.json): only the moves are saved, never a copy of the tier data, so a
# later release's tier, regex and score fixes keep arriving for every group the owner didn't move. Shape:
#   {"schema": 1, "written_by": VERSION, "moves": {"GROUP": {"to": TARGET, "shipped": [where the shipped data had it
#    when it was moved]}}}
# TARGET is a what-if target (an x265 tier key, t1-t3, lq, or none: out of every list). The owner's move wins over a
# later shipped rank; "shipped" lets the page say when the shipped rank changed since.
# Schema 2 (1.0.8) adds moves for one library only, laid on that library's tier data after the moves above:
#   "libraries": {"LIBRARY": {"GROUP": {"to": TARGET, "shipped": [...]}}}
# A file is written as schema 1 while it has no library moves, so an older version still reads it; "written_by" lets
# a version that can't read a newer schema name the version that wrote it.
RANK_MOVES_FILE = "rank-moves.json"
_RANK_GROUP_RX = re.compile(r"^[A-Za-z0-9._+-]{1,40}\Z")
_RANK_VERSION_RX = re.compile(r"^[0-9][0-9A-Za-z.+-]{0,30}\Z")
RANK_MOVES_SCHEMAS = (1, 2)
RANK_MOVES_MAX = 2000
RANK_SHIPPED = "shipped"          # a staged move that only takes the owner's move out: the shipped rank applies again


def new_rank_moves():
    return collections.OrderedDict([("schema", 1), ("moves", collections.OrderedDict())])


_LIB_WHERE_RX = re.compile(r"^[0-9a-f]{12}\Z")


def library_where(ic):
    """a short fingerprint of the server a library points to (its app and the host:port of its url or discovery_url),
    kept with each move made for one library: a library added later under the same name but on another server never
    picks up the old library's moves (library_move_inactive). Only the hash is kept, never the address"""
    if not isinstance(ic, dict):
        return ""
    u = str(ic.get("url") or ic.get("discovery_url") or "")
    try:
        sp = urllib.parse.urlsplit(u)
        host, port = (sp.hostname or "").lower(), sp.port
    except ValueError:
        host, port = "", None
    if port is None:
        port = 443 if u.lower().startswith("https:") else 80 if host else 0
    return hashlib.sha1(f"{ic.get('app') or ''}|{host}:{port}".encode("utf-8", "replace")).hexdigest()[:12]


def library_move_inactive(lib, m, ic):
    """why a move made for library `lib` alone is not active, or None: ("gone", words) when the config has no library
    of that name, ("unmanaged", words) when it isn't Managed (Read only, add-on: its ranks are never planned),
    ("moved", words) when the library of that name now points to another server than the one the move was made for
    (library_where). A move from before the fingerprint (no "where") follows the name, as it always did"""
    if not isinstance(ic, dict):
        return "gone", f"there is no library named {lib} in the config"
    if ic.get("mode") != "tiered":
        return "unmanaged", (f"{lib} is Read only, so its ranks are never planned" if ic.get("mode") == "protect" else
                             f"{lib} is not a Managed library, so its ranks are never planned")
    w = m.get("where") if isinstance(m, dict) else None
    if isinstance(w, str) and w and w != library_where(ic):
        return "moved", (f"the library named {lib} now points to another server than the one this move was made for, "
                         "so it is not used there")
    return None


def _check_move_map(moves, where, lib=None):
    """one map of group -> {"to": target, "shipped": [positions]} (the global moves, or one library's), or STOP"""
    seen, out = set(), collections.OrderedDict()
    what = f" for {lib}" if lib else ""
    for g, m in moves.items():
        if str(g).startswith("_"):
            continue
        if not _RANK_GROUP_RX.match(str(g)) or not isinstance(m, dict) or not isinstance(m.get("to"), str) or \
                not isinstance(m.get("shipped", []), list) or not all(isinstance(x, str) for x in m.get("shipped", [])):
            die(f"STOP: {where}: the move{what} for {g!r} must be {{\"to\": \"<rank>\", \"shipped\": [...]}} and the "
                "group letters, digits and . _ + - (up to 40)")
        if "where" in m and (lib is None or not isinstance(m["where"], str) or not _LIB_WHERE_RX.match(m["where"])):
            die(f"STOP: {where}: the move{what} for {g!r} has an odd \"where\" (a library move's server fingerprint, "
                "12 hex digits)")
        if g.lower() in seen:
            die(f"STOP: {where}: {g!r} is listed twice{what}")
        seen.add(g.lower())
        out[g] = m
    return out


def check_rank_moves(doc, where="rank moves"):
    """the rank-moves document, or STOP: an object with schema 1 or 2, "moves" an object of group -> {"to": target,
    "shipped": [positions]}, and (schema 2) "libraries" an object of library -> such an object. Targets are checked
    against the tier data when the moves are laid on it. A schema this version doesn't know stops in one sentence
    that names the version that wrote the file (never a traceback): the file is left as it is."""
    sch = doc.get("schema") if isinstance(doc, dict) else None
    if isinstance(sch, int) and not isinstance(sch, bool) and sch > max(RANK_MOVES_SCHEMAS):
        by = doc.get("written_by")
        who = f"Optimizearr {by}" if isinstance(by, str) and _RANK_VERSION_RX.match(by) else "a newer Optimizearr"
        die(f"STOP: {where} was written by {who} (rank-moves schema {sch}); this version ({VERSION}) reads schemas "
            f"{' and '.join(str(x) for x in RANK_MOVES_SCHEMAS)} only. Update Optimizearr to that version or later, or "
            "put an older copy back with Roll back… on Settings → General → Config backups. The file was not changed.")
    if not isinstance(doc, dict) or sch not in RANK_MOVES_SCHEMAS or isinstance(sch, bool) or \
            not isinstance(doc.get("moves", {}), dict):
        die(f"STOP: {where}: not a rank-moves file (expected {{\"schema\": 1, \"moves\": {{...}}}}); fix it or "
            "remove the file")
    libs = doc.get("libraries", {})
    if sch == 1 and libs:
        die(f"STOP: {where}: a schema 1 file has no library moves (\"libraries\" needs schema 2)")
    if not isinstance(libs, dict) or not all(isinstance(v, dict) for k, v in libs.items() if not str(k).startswith("_")):
        die(f"STOP: {where}: \"libraries\" must be an object of library name -> {{group: move}}")
    moves = _check_move_map(doc.get("moves") or {}, where)
    lib_out = collections.OrderedDict()
    for lib, mm in libs.items():
        if str(lib).startswith("_"):
            continue
        if not INSTANCE_NAME_RX.match(str(lib)) or ".." in str(lib):
            die(f"STOP: {where}: {lib!r} is not a library name (letters, digits, '-', '_' or '.')")
        mm = _check_move_map(mm, where, lib)
        if mm:
            lib_out[lib] = mm
    if len(moves) + sum(len(v) for v in lib_out.values()) > RANK_MOVES_MAX:
        die(f"STOP: {where}: more than {RANK_MOVES_MAX} moves")
    out = new_rank_moves()
    out["moves"].update(moves)
    if lib_out:
        out["schema"] = 2
        out["libraries"] = lib_out
    for k, v in doc.items():
        if k not in out and k not in ("schema", "libraries"):
            out[k] = v
    return out


def rank_moves_to_save(doc):
    """the document as it is written to disk: schema 2 only when it holds a library move (schema 1 otherwise, so an
    older version still reads it), stamped with the version that wrote it"""
    doc = doc or new_rank_moves()
    libs = collections.OrderedDict((k, v) for k, v in (doc.get("libraries") or {}).items() if v)
    out = collections.OrderedDict([("schema", 2 if libs else 1), ("written_by", VERSION),
                                   ("moves", doc.get("moves") or collections.OrderedDict())])
    if libs:
        out["libraries"] = libs
    for k, v in doc.items():
        if k not in out and k not in ("libraries",):
            out[k] = v
    return out


def rank_moves_flat(doc):
    """{(group, library or None): target}: every move in the document, the global ones with no library. A
    hand-edited file whose "moves" or "libraries" is not an object reads as no moves (never a crash: the Roll back
    page must still open; check_rank_moves refuses such a file for every write)"""
    out = {}
    doc = doc if isinstance(doc, dict) else {}
    mv, libs = doc.get("moves"), doc.get("libraries")
    for g, m in (mv if isinstance(mv, dict) else {}).items():
        if isinstance(m, dict):
            out[(str(g), None)] = str(m.get("to"))
    for lib, mm in (libs if isinstance(libs, dict) else {}).items():
        for g, m in (mm if isinstance(mm, dict) else {}).items():
            if isinstance(m, dict):
                out[(str(g), str(lib))] = str(m.get("to"))
    return out


def load_rank_moves(path):
    """config/rank-moves.json, checked, or None when there is none"""
    if not path or not os.path.exists(path):
        return None
    return check_rank_moves(load_json(path, "rank moves"), path)


def lay_rank_moves(d, moves):
    """tier data d with one map of moves (group -> {"to": ...}) laid on it -> (data, [(group, target, why) not used]).
    A move to a rank this data no longer has is left out (and said), never a stop: an update must not lock the tool."""
    skipped = []
    targets = whatif_targets(d)
    src = d
    for g, m in (moves or {}).items():
        if m["to"] not in targets:
            skipped.append((g, m["to"], f"this version has no rank '{m['to']}'"))
            continue
        # one at a time: a move that would leave an x265 rank with no group (it would match every x265 release) is
        # left out and said, never laid on
        why = move_refusal(d, g, m["to"])
        if why:
            skipped.append((g, m["to"], why))
            continue
        if d is src:                      # one copy for all the moves (up to RANK_MOVES_MAX of them)
            d = copy.deepcopy(src)
        _apply_moves_in_place(d, [(g, m["to"])])
    return d, skipped


def apply_rank_moves(d, doc):
    """the shipped tier data with the owner's moves for every library laid on it -> (data, [(group, target, why) not
    used]). The library moves are not in it: library_tier_data lays them on this"""
    return lay_rank_moves(d, (doc or {}).get("moves") or {})


def library_tier_data(d, doc, lib):
    """the tier data library `lib` uses: d (the shipped data with the moves for every library) with the library's own
    moves laid on -> (data, [(group, target, why) not used])"""
    return lay_rank_moves(d, ((doc or {}).get("libraries") or {}).get(lib) or {})


def library_model(model, name):
    """the model as library `name` sees it (Model.for_library): its tier data has that library's own rank moves. The
    model itself when the library has none, or for a stand-in model without the method"""
    f = getattr(model, "for_library", None)
    return f(name) if f and name else model


def load_tier_data(data_path, moves_path=None):
    """the tier data every command uses: data_path (the shipped data/tiers.json, or an old full copy) with the rank
    moves in moves_path laid on top. -> (data, moves document or None, [(group, target, why) left out])"""
    d = load_json(data_path, "tier data")
    doc = load_rank_moves(moves_path)
    if not doc or not doc["moves"] or not isinstance(d, dict) or "x265_tiers" not in d:
        return d, doc, []
    d, skipped = apply_rank_moves(d, doc)
    return d, doc, skipped


def rank_positions(d, g):
    """group_position without the trust flag list (a move keeps it): where the data ranks g"""
    return [p for p in group_position(d, g) if p != "x264 list no_trusted265_extra"]


def rank_target(d, g):
    """the what-if target that puts g exactly where d has it, or None when no single move can (a group in a WEB or
    scene list, say)"""
    pos = rank_positions(d, g)
    if not pos:
        return "none"
    if len(pos) != 1:
        return None
    p = pos[0]
    if p in d["x265_tiers"]:
        return p if p in whatif_targets(d) else None
    back = {f"x264 list {v}": k for k, v in WHATIF_X264.items()}
    if p in back:
        return back[p]
    return "lq" if p == "lq_groups" else None


def set_rank_move(doc, shipped, g, t, library=None, where=None):
    """record one move in the rank-moves document (in place): a move back to the group's shipped rank, or to
    RANK_SHIPPED, takes the entry out, so the shipped rank (and its later fixes) applies again. With a library, the
    move is that library's own: it is laid on after the moves for every library (it wins there), and a move to the
    rank the other libraries give the group, or RANK_SHIPPED, takes that library's entry out. A move for every
    library never takes a library's own move out, nor the other way round."""
    if not _RANK_GROUP_RX.match(g or ""):
        die(f"rank move: '{g}' is not a release group name")
    if t != RANK_SHIPPED and t not in whatif_targets(shipped):
        die(f"rank move: unknown rank '{t}' (one of: {', '.join(whatif_targets(shipped))})")
    if library is None:
        for k in [k for k in doc["moves"] if k.lower() == g.lower()]:
            del doc["moves"][k]
        if t != RANK_SHIPPED and rank_target(shipped, g) != t:
            doc["moves"][g] = collections.OrderedDict([("to", t), ("shipped", rank_positions(shipped, g))])
        return doc
    if not INSTANCE_NAME_RX.match(library or "") or ".." in library:
        die(f"rank move: '{library}' is not a library name")
    base = apply_rank_moves(shipped, doc)[0]
    libs = doc.setdefault("libraries", collections.OrderedDict())
    mm = libs.setdefault(library, collections.OrderedDict())
    for k in [k for k in mm if k.lower() == g.lower()]:
        del mm[k]
    if t != RANK_SHIPPED and rank_target(base, g) != t:
        mm[g] = collections.OrderedDict([("to", t), ("shipped", rank_positions(shipped, g))])
        if isinstance(where, str) and _LIB_WHERE_RX.match(where):
            mm[g]["where"] = where           # the server the library pointed to: library_move_inactive
    if not mm:
        del libs[library]
    if not libs:
        del doc["libraries"]
    doc["schema"] = 2 if doc.get("libraries") else 1       # a file with no library move stays readable by 1.0.7
    return doc


def rank_moves_rows(shipped, doc, insts=None):
    """the Ranks panel: each move with the shipped rank then and now -> [{group, library, to, shipped_then,
    shipped_now, changed, unused, why, inactive}]. library: None for a move in every library, else the library it is
    for (its rows follow the global ones). unused: the move is left out when the moves are laid on this data
    (lay_rank_moves: a rank this version lacks, or a move that would empty an x265 rank), why: the reason in words.
    insts: the config's instances; with them a library move whose library is gone, not Managed, or now on another
    server gets inactive = (kind, words) (library_move_inactive) and counts as unused"""
    out = []
    base, sk = apply_rank_moves(shipped, doc)
    skipped = {(g, None): why for g, _, why in sk}
    for lib in ((doc or {}).get("libraries") or {}):
        skipped.update({(g, lib): why for g, _, why in library_tier_data(base, doc, lib)[1]})
    items = [(g, None, m) for g, m in ((doc or {}).get("moves") or {}).items()] + \
        [(g, lib, m) for lib, mm in ((doc or {}).get("libraries") or {}).items() for g, m in mm.items()]
    for g, lib, m in items:
        now = rank_positions(shipped, g)
        then = list(m.get("shipped") or [])
        ina = library_move_inactive(lib, m, insts.get(lib)) if lib is not None and isinstance(insts, dict) else None
        out.append({"group": g, "library": lib, "to": m["to"], "shipped_then": then, "shipped_now": now,
                    "changed": "shipped" in m and sorted(then) != sorted(now),
                    "unused": (g, lib) in skipped or bool(ina), "why": ina[1] if ina else skipped.get((g, lib)),
                    "inactive": list(ina) if ina else None})
    return sorted(out, key=lambda r: (r["library"] is not None, str(r["library"] or "").lower(), r["group"].lower()))


def tier_groups(d):
    """every group name the tier lists hold, one spelling per name (case-insensitive)"""
    seen = collections.OrderedDict()
    lists = [t["names"] for t in d["x265_tiers"].values()] + \
        [v for k, v in d["x264_groups"].items() if k != "no_trusted265_extra"] + [d["lq_groups"], d["lq_soft"]]
    for lst in lists:
        for g in lst:
            seen.setdefault(str(g).lower(), str(g))
    return seen


def rank_moves_from_copy(copy_d, shipped):
    """an old full copy of the tier data (the page's /config/tiers.json) as rank moves on the shipped data:
    -> (moves [(group, target)], other [(group, copy position, shipped position)] that no single move makes, which
    the shipped data's rank then gives). Every group whose rank differs is one or the other: nothing is dropped
    without being listed."""
    names = tier_groups(shipped)
    for k, g in tier_groups(copy_d).items():
        names[k] = g                      # the copy's spelling: the owner's
    moves, other = [], []
    for g in sorted(names.values(), key=str.lower):
        pc, ps = rank_positions(copy_d, g), rank_positions(shipped, g)
        if sorted(pc) == sorted(ps):
            continue
        t = rank_target(copy_d, g)
        if t is not None and t in whatif_targets(shipped):
            moves.append((g, t))
        else:
            other.append((g, pc, ps))
    return moves, other


def _ranks(names, R):
    """the rank formats a file matches, best first: x265 ranks (ladder order), then x264 Tier 1-3 and LQ"""
    tiers = [c for c in dict.fromkeys(R["tier_cf"].values()) if c in names]
    own = [c for c in R.get("custom_cf") or () if c in names]
    return tiers + own + sorted(c for c in names if c.startswith(("x264 Tier", "LQ")))


def _label(names, R):
    """every rank format a file matches, joined with " + " (two ranks stacking show as such, never only the first);
    with none, a Large x264 label, else (no rank)"""
    ranks = _ranks(names, R)
    if ranks:
        return " + ".join(ranks)
    other = sorted(c for c in names if c.startswith("Large x264"))
    return (other or ["(no rank)"])[0]


def _stacks(names, R):
    """True when a file matches two rank formats that both add points (two x265 ranks, or an x265 and an x264 one):
    its score is both ranks' added together"""
    return len([c for c in _ranks(names, R) if not c.startswith("LQ")]) > 1


def _whatif_score(builder, R, names, profile):
    sc = dict(R["scores"])
    v = variant_of(profile or "")
    if v:                    # by its name, as the plan scores it (profile_target), also with that copy off (1.1.8)
        sc.update(builder.variant_scores(R, v)[0])
    # the owner's formats only in the arr (own_scored): their score in this very profile
    own = R.get("own_scores") or {}
    return sum(own[c].get(profile, 0) if c in own else sc.get(c, 0) for c in names)


# 1.1.3 (CHG-2): the conditions a file's snapshot row can answer offline (a language, an indexer flag or an edition
# it can't)
OWN_OFFLINE_SPECS = ("ReleaseTitleSpecification", "ReleaseGroupSpecification", "ResolutionSpecification",
                     "SizeSpecification")


def own_scored(model, name, R, foreign):
    """1.1.3 (CHG-2): R with the owner's formats that are only in Radarr/Sonarr (the plan's foreign_scored rows: what
    each matches, its score per profile), so a file on disk is scored offline as the arr scores it. Only for scoring
    files: nothing plans or shows this R. One the config or the plan stops scoring (zero_formats) counts 0.
    -> (that R, R itself when there are none; [(format, why)] the ones that can't be counted here: "plan": the plan
    kept no conditions (an older plan), "conditions": a condition the file list can't answer, or a
    regex only Radarr and Sonarr can read)"""
    cfg = model.inst(name) or {}
    zero = cfg.get("zero_formats") if isinstance(cfg.get("zero_formats"), list) else []
    src = SRC_NAME.get(cfg.get("app"), {})
    cfs, own, missing = collections.OrderedDict(R["cfs"]), {}, []
    for f in foreign or ():
        if not isinstance(f, dict) or not f.get("name") or f.get("zeroed") or f["name"] in zero or f["name"] in cfs:
            continue
        nm = str(f["name"])
        ps = {str(p[0]): p[1] for p in f.get("profiles") or () if isinstance(p, (list, tuple)) and len(p) == 2
              and isinstance(p[1], int) and not isinstance(p[1], bool) and p[1]}
        if not ps:
            continue
        specs = f.get("specifications")
        if not isinstance(specs, list) or not all(isinstance(s, dict) for s in specs):
            missing.append((nm, "plan"))
        elif not all(s.get("implementation") in OWN_OFFLINE_SPECS
                     or s.get("implementation") == "SourceSpecification" and sval(s) in src
                     or s.get("implementation") == "QualityModifierSpecification" and sval(s) == 5 for s in specs) or \
                regex_unreadable(specs):
            missing.append((nm, "conditions"))
        else:
            cfs[nm] = {"name": nm, "specifications": specs}
            own[nm] = ps
    return (dict(R, cfs=cfs, own_scores=own) if own else R), missing


def plan_foreign(plan, name):
    """a plan file's foreign_scored rows of one library ([] when it has none)"""
    try:
        rows = plan["instances"][name]["ops"].get("foreign_scored")
    except (KeyError, TypeError, AttributeError):
        return []
    return [f for f in rows if isinstance(f, dict)] if isinstance(rows, list) else []


def snapshot_foreign(own):
    """the audit snapshot's own formats of one library (own_scored_formats) as plan_foreign's rows: what own_scored reads
    when no plan made from this config names them"""
    own = own if isinstance(own, dict) else {}
    pts = own.get("scores") if isinstance(own.get("scores"), dict) else {}
    rows = [{"name": c["name"], "specifications": c.get("specifications"),
             "profiles": [[p, sc[c["name"]]] for p, sc in pts.items() if isinstance(sc, dict) and c["name"] in sc]}
            for c in own.get("formats") or () if isinstance(c, dict) and c.get("name")]
    return rows + [{"name": str(x), "profiles": [["", 1]]} for x in own.get("unread") or ()]


def upgrades_stop_at(b, R, prof):
    """the score where upgrades stop in one scored profile (a copy's or a style's own), None when it never upgrades
    (a Keep copy)"""
    v = variant_of(prof or "")
    if v == "Keep":
        return None
    u = (R.get("thresholds") or {}).get("cutoffFormatScore")
    if v:
        u = (b.variant_scores(R, v)[1] or {}).get("cutoffFormatScore", u)
    return u if isinstance(u, int) else None


def best_rank_score(b, R, prof):
    """the best score a rank gives in one scored profile (a copy's or a style's own scores): what the upgrade search
    measures a file against (sweep._tier_best). None when no rank scores there"""
    sc = dict(R["scores"])
    v = variant_of(prof or "")
    if v:
        sc.update(b.variant_scores(R, v)[0])
    got = [sc[c] for c in best_tier_names(R) if _cf_int(sc.get(c))]
    return max(got) if got else None


def search_lane(f, score, stop, best, min_gain):
    """1.1.8: the lane of the upgrade search one file of the audit's list is for ("x264", "cf_score") or None, by the
    search's own rules (sweep._item_targets): under its profile's own line where upgrades stop (stop), an x264 file, or
    any other whose profile's best rank (best) scores at least min_gain more. Its guards aren't asked here"""
    if stop is not None and score >= stop:
        return None
    if re.search(r"264|avc", str(f.get("codec") or ""), re.I):
        return "x264"
    return "cf_score" if best is not None and best - score >= min_gain else None


def listed_kw(f):
    """what evaluate takes for one file of the audit's list, scored as the arr scores a file on disk (_demotion_ctx, so
    every page counts the files FILES DEMOTED does): its stored quality's source, not the one its name says"""
    num = (lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))
    res = f.get("res") if isinstance(f.get("res"), int) and not isinstance(f.get("res"), bool) else 1080
    kw = {"group": str(f.get("group") or ""), "size_gib": f["size"] / 1024 ** 3 if num(f.get("size")) else 0,
          "release_type": 1, "resolution": res or 1080, "filename": stored_file_name(f)}
    kind = str(f.get("src") or "").lower()
    src = _QUALITY_SOURCE.get(kind)
    if src:
        kw["source"] = src
        if kind == "blurayraw" or f.get("remux"):
            kw["modifier"] = 5
    return kw


def profile_line(b, R, prof, noup=()):
    """(it upgrades, the score where its upgrades stop) of one profile under this config, as change_row takes them. noup:
    the profiles the audit read with Upgrades Allowed off: one stays off unless the plan turns it on"""
    stop = upgrades_stop_at(b, R, prof)
    return stop is not None and not (prof in noup and not plan_turns_upgrades_on(R, prof)), stop


def own_holds_count(b, R, scored, noup=()):
    """1.1.3 (CHG-1): {format: files} for each positive format of own_scored's R: the files that would fall under
    the score where upgrades stop without its points. scored: [(the formats a file matches, profile, score)]; noup:
    profiles that never upgrade"""
    own, stop = R.get("own_scores") or {}, {}
    out = {n: 0 for n, ps in own.items() if max(ps.values()) > 0}
    for names, prof, score in scored:
        mine = [n for n in names if n in out and own[n].get(prof, 0) > 0]
        if not mine or prof in noup:
            continue
        if prof not in stop:
            stop[prof] = upgrades_stop_at(b, R, prof)
        if stop[prof] is None or score < stop[prof]:
            continue
        for n in mine:
            out[n] += score - own[n][prof] < stop[prof]
    return out


def own_room_count(model, n, R, ops):
    """doctor and verify: when own_room_verdict warns, how many files each undecided format holds at the score where
    upgrades stop (own_holds_count), put on ops["own_room"]'s rows. Offline: the last audit's file list. Left unsaid
    when that list is missing or a format can't be scored from it"""
    v = own_room_verdict((ops or {}).get("own_room"))
    if not v["warn"]:
        return
    try:
        snap = read_snapshot(model.state_dir, "snapshot-files.json.gz")
        lib = snap["instances"][n]
        files = [f for f in lib["files"] if isinstance(f, dict)]
        b = Builder(model, n)
        Rm, missing = own_scored(model, n, R, ops.get("foreign_scored"))
        if missing or len(files) > LADDER_FILES_MAX:
            return
        # only the files one of the formats matches can change: the rest are never scored
        ready = {f["name"]: prepare_cfs([Rm["cfs"][f["name"]]]) for f in v["open"] if f["name"] in Rm["cfs"]}
        few = [f for f in files if isinstance(f.get("size"), (int, float)) and any(evaluate(
            c, str(f.get("name") or ""), lib.get("app"), **listed_kw(f)) for c in ready.values())]
        m = ladder_file_matches(model, n, few, built=(b, Rm))
        got = own_holds_count(b, Rm, [(m["sets"][i], p, _whatif_score(b, Rm, m["sets"][i], p)) for i, p in m["files"]],
                              set(lib.get("noup_profiles") or ()))
    except SNAPSHOT_READ_ERRORS + (KeyError, TypeError, AttributeError, Abort):
        return
    for f in v["open"]:
        if f["name"] in got:
            f["holds"] = got[f["name"]]


def ladder_row_label(names, R):
    """the ladder row a file sits on, for the Organize page: its rank (as _label: an x265 rank, one of the owner's own,
    an x264 tier or LQ), else its legacy label's format, else a Large x264 format, else (no rank)"""
    if _ranks(names, R):
        return _label(names, R)
    leg = sorted(c for c in names if c.startswith("Legacy import"))
    return leg[0] if leg else _label(names, R)


LADDER_FILES_MAX = 50000         # files one library's Organize counts read from the audit snapshot


def ladder_counted_words(n, of):
    """how many files a count holds, in words: "the first 50,000 of 103,011 files" when it was cut"""
    return f"the first {n:,} of {of:,} files" if of > n else f"{n:,} file{'' if n == 1 else 's'}"


def ladder_file_scores(model, name, files):
    """[(row label, score, profile)] for each file of Managed library `name` (the audit snapshot's file dicts), scored
    offline with the library's formats as `model` builds them (no arr call). A file the snapshot can't describe (no
    size) is left out"""
    b = Builder(model, name)
    R = b.build()
    return ladder_file_sums(b, R, ladder_file_matches(model, name, files, built=(b, R)))


def ladder_cf_specs(R):
    """{format name: its definition as text}: what decides whether a file matches it (never its score)"""
    return {c.get("name"): json.dumps(c.get("specifications"), sort_keys=True, default=str) for c in R["cfs"].values()}


def ladder_countable(files):
    """the snapshot's files a count can score: the ones with a size"""
    return [f for f in files or [] if isinstance(f, dict) and isinstance(f.get("size"), (int, float))
            and not isinstance(f["size"], bool)]


def file_sig(f, kw):
    """what of one listed file its formats are matched from, as one text: the key of the Estimate's saved answers"""
    return "\x1f".join((str(f.get("name") or ""), kw["group"], repr(f["size"]), str(kw["resolution"]),
                        kw["filename"] or "", str(kw.get("source") or ""), str(kw.get("modifier") or "")))


def spec_digests(R):
    """{format: a short digest of its definition}, as the Estimate saves them"""
    return {k: hashlib.sha256(str(v).encode("utf-8")).hexdigest()[:16] for k, v in ladder_cf_specs(R).items()}


def saved_answers(state_dir, lib, R):
    """the last Estimate's answers for one library -> (get(file, its listed_kw) -> format names or None, the formats those
    answers still hold for). None when there are none"""
    had = _read_estimate_cache(state_dir).get(lib)
    if not isinstance(had, dict) or not all(isinstance(had.get(k), t) for k, t in
                                            (("specs", dict), ("files", dict), ("names", list))):
        return None
    same = {k for k, d in spec_digests(R).items() if had["specs"].get(k) == d}
    table = [frozenset(n for n in x if isinstance(n, str)) & same if isinstance(x, list) else None for x in had["names"]]

    def get(f, kw):
        i = had["files"].get(file_sig(f, kw))
        return table[i] if isinstance(i, int) and 0 <= i < len(table) else None
    return get, same


def ladder_file_matches(model, name, files, built=None, prior=None, saved=None):
    """1.1.2: the slow half of ladder_file_scores, kept apart so a score or a place change is only a sum: which formats
    each file matches (it depends on the formats' definitions, never their scores). -> {"fp": _formats_fingerprint,
    "specs": ladder_cf_specs, "sets": [frozenset of format names] (each distinct set once), "files": [(index into
    sets, profile)], "of": the files there are: more than "files" when LADDER_FILES_MAX cut the count} in
    ladder_file_scores's file order. prior: an earlier result for the same files (the live
    formats): only the formats whose definitions differ, or are new, are evaluated again; a format in both with the
    same definition keeps its answer, which is the same answer (each format matches a file on its own). saved:
    saved_answers, used the same way when there is no prior"""
    b, R = built or (Builder(model, name), None)
    R = R if R is not None else b.build()
    app = (model.inst(name) or {}).get("app")
    specs = ladder_cf_specs(R)
    if prior and prior.get("app", app) == app and isinstance(prior.get("specs"), dict):
        same = {n for n, s in specs.items() if prior["specs"].get(n) == s}
        todo = [c for c in R["cfs"].values() if c.get("name") not in same]
        old_sets = prior["sets"]
        old_files = iter(prior["files"])
    else:
        same, todo, old_sets, old_files = set(), list(R["cfs"].values()), None, None
    cfs = prepare_cfs(todo)                          # one file list, many evaluations (1.1.2)
    known, rest = saved if saved and old_sets is None else (None, ())
    rest = prepare_cfs([c for c in todo if c.get("name") not in rest]) if known else None
    sets, index, out = [], {}, []
    files = ladder_countable(files)
    for f in files[:LADDER_FILES_MAX]:
        prof = str(f.get("profile") or "")
        kw = listed_kw(f)
        got = known(f, kw) if known else None
        ask = cfs if got is None else rest
        names = evaluate(ask, str(f.get("name") or ""), app, **kw) if todo and ask else set()     # nothing to ask: no parse
        names |= got or set()
        if old_sets is not None:
            names |= old_sets[next(old_files)[0]] & same
        k = frozenset(names)
        i = index.get(k)
        if i is None:
            i = index[k] = len(sets)
            sets.append(k)
        out.append((i, prof))
    return {"fp": _formats_fingerprint(R, app), "specs": specs, "sets": sets, "files": out, "app": app, "of": len(files)}


def _ladder_sum(b, R, names, prof):
    """(the row label, the whole score) of a file that matches `names`, in one profile"""
    own = R.get("own_scores")                     # they add points, never a rank
    return ladder_row_label(names - set(own) if own else names, R), _whatif_score(b, R, names, prof)


def ladder_change(was, now_):
    """1.1.9: {(row label, score, row label after, score after, profile): files} for the same files on two sides (the config
    and the staged changes): the Ladder's half of change_effect, before any line. was, now_: (Builder, its built formats,
    ladder_file_matches's answer). None when the two answers are of different file lists"""
    (b0, R0, m0), (b1, R1, m1) = was, now_
    if [p for _, p in m0["files"]] != [p for _, p in m1["files"]]:
        return None
    out = collections.Counter()
    for (i, j, prof), k in collections.Counter((x[0], y[0], x[1]) for x, y in zip(m0["files"], m1["files"])).items():
        out[_ladder_sum(b0, R0, m0["sets"][i], prof) + _ladder_sum(b1, R1, m1["sets"][j], prof) + (prof,)] += k
    return out


def ladder_file_sums(b, R, matched):
    """ladder_file_scores from ladder_file_matches: [(row label, score, profile)], the label and the score worked out
    once for each distinct (format set, profile). b, R: the library's Builder and its built formats, whose
    definitions must be the ones `matched` was made with (matched["fp"]); only the scores may differ"""
    memo, out = {}, []
    sets = matched["sets"]
    for i, prof in matched["files"]:
        got = memo.get((i, prof))
        if got is None:
            got = memo[(i, prof)] = _ladder_sum(b, R, sets[i], prof) + (prof,)
        out.append(got)
    return out


def ladder_matches_to_json(m):
    """ladder_file_matches's answer as JSON can hold it: each format set a sorted list, each file a [set, profile]"""
    return {"fp": m.get("fp"), "specs": m.get("specs") or {}, "app": m.get("app"), "of": m.get("of"),
            "sets": [sorted(str(n) for n in s) for s in m.get("sets") or []],
            "files": [[int(i), str(p)] for i, p in m.get("files") or []]}


def ladder_matches_from_json(d):
    """ladder_matches_to_json's shape back to ladder_file_matches's (format sets as frozensets, files as tuples).
    ValueError on any other shape"""
    if not isinstance(d, dict) or not isinstance(d.get("sets"), list) or not isinstance(d.get("files"), list) \
            or not isinstance(d.get("specs"), dict):
        raise ValueError("the file counts' answer has another shape")
    sets = [frozenset(str(n) for n in s) for s in d["sets"] if isinstance(s, list)]
    if len(sets) != len(d["sets"]):
        raise ValueError("the file counts' answer has another shape")
    files = []
    for x in d["files"]:
        if not (isinstance(x, list) and len(x) == 2 and isinstance(x[0], int) and not isinstance(x[0], bool)
                and 0 <= x[0] < len(sets) and isinstance(x[1], str)):
            raise ValueError("the file counts' answer has another shape")
        files.append((x[0], x[1]))
    return {"fp": d.get("fp"), "specs": d["specs"], "sets": sets, "files": files, "app": d.get("app"),
            "of": d["of"] if _cf_int(d.get("of")) else len(files)}


def cmd_ladder_matches(model, args):
    """1.1.2 (round 3): which formats each of one Managed library's snapshot files matches (ladder_file_matches), as
    JSON in --out FILE: the status page's Organize file counts, worked out in this process so the page's own stays
    free to answer. Offline and read only: it reads the config, the rank data and the last audit's snapshot, calls no
    app and changes nothing but --out. --prior FILE: an earlier answer for the same snapshot (only the formats whose
    definitions changed are matched again)"""
    lib = args.library
    if (model.inst(lib) or {}).get("mode") != "tiered":
        die(f"ladder-matches: {lib} is not a Managed library")
    snap = read_snapshot(args.state_dir or model.state_dir, "snapshot-files.json.gz") or {}
    inst = (snap.get("instances") or {}) if isinstance(snap, dict) else {}
    files = (inst.get(lib) or {}).get("files") if isinstance(inst.get(lib), dict) else None
    files = [f for f in files if isinstance(f, dict)] if isinstance(files, list) else []
    prior = None
    if args.prior:
        try:
            with open(args.prior, encoding="utf-8") as fh:
                prior = ladder_matches_from_json(json.load(fh))
        except (OSError, ValueError):
            prior = None                 # matched in full instead
        if prior is not None and len(prior["files"]) != len(ladder_countable(files)[:LADDER_FILES_MAX]):
            prior = None                 # another snapshot: matched in full
    b = Builder(model, lib)
    R = b.build()
    if getattr(args, "plan", None):
        try:
            with open(args.plan, encoding="utf-8") as fh:
                R = own_scored(model, lib, R, plan_foreign(json.load(fh), lib))[0]
        except (OSError, ValueError):
            pass                         # the page's own fingerprint then differs, and it says the count failed
    t0 = time.monotonic()
    m = ladder_file_matches(model, lib, files, built=(b, R), prior=prior,
                            saved=None if prior else saved_answers(args.state_dir or model.state_dir, lib, R))
    out = ladder_matches_to_json(m)
    out["at"] = snap.get("at") if isinstance(snap, dict) else None
    write_json_atomic(args.out, out)
    print(f"  file counts written: {ladder_counted_words(len(m['files']), m['of'])} of {lib}, {len(m['sets'])} format sets, "
          f"{time.monotonic() - t0:.1f} s")
    return 0


def what_if_places(model, library, places):
    """1.1.1: model as it would be with rank places for one Managed library (rank_places: {rank: place}, "default"
    takes the library's place out), checked as the config check does. -> (the new model, the places in effect)"""
    cfg = model.inst(library) or {}
    if cfg.get("mode") != "tiered":
        die(f"what-if: {library} is not a Managed library (only a Managed library's ranks are planned)")
    new = copy.copy(model)
    new.c = copy.deepcopy(model.c)
    new._lib_d = {}
    ic = new.c["instances"][library]
    rp = collections.OrderedDict(rank_places_of(ic))
    for k, v in places:
        rp.pop(k, None)
        if v != "default":
            rp[k] = v
        ov = ic.get("score_overrides")
        if isinstance(ov, dict) and k in ov:
            ov.pop(k)                    # a place replaces the library's own score of that rank
    if rp:
        ic["rank_places"] = rp
    else:
        ic.pop("rank_places", None)
    lad = (new.c.get("ladders") or {}).get(ic.get("ladder")) or []
    errs = rank_place_errors(model.d_for(library), library, ic, lad)
    if errs:
        die("what-if: " + errs[0].replace(f"instance {library} ", "", 1))
    return new, rp


def what_if(model, moves, state_dir=None, limit=200, library=None, places=None):
    """how files on disk (last audit) and recent grabs (last groups-report) would score with the moves applied.
    Offline: reads the snapshots, never the arrs. Only rows that could involve a moved group are scored (its name,
    or its alias regex, in the file name / title, or as the stored group); only changed rows are returned.
    library: the moves are that library's own (as a library move in rank-moves.json): only it is scored. Without
    one the moves are for every library, and a library's own move of the group still wins there."""
    state_dir = state_dir or model.state_dir
    files, grabs = read_snapshot(state_dir, "snapshot-files.json.gz"), read_snapshot(state_dir, "snapshot-grabs.json.gz")
    if library is not None and (model.inst(library) or {}).get("mode") != "tiered":
        die(f"what-if: {library} is not a Managed library (only a Managed library's ranks are planned)")
    if places:
        # 1.1.1 (backlog 40): a shipped rank placed in one library: only that library is scored, every file and
        # grab its placed ranks match (no group moves)
        if library is None:
            die("what-if: --place is for one library: add --library NAME")
        new, _ = what_if_places(model, library, places)
        b0 = Builder(model, library)
        names = [n for k, _ in places for n in b0.tier_names_of(k)] if places else []
        cut0 = (b0.build().get("thresholds") or {}).get("cutoffFormatScore")
        return _what_if_rows(model, new, files, grabs, limit, library, names,
                             {"places": [{"rank": k, "to": v, "words": rank_place_words(model.d, v)} for k, v in places],
                              "moves": [], "until": cut0}, state_dir)
    # one move at a time on the data the moves before it made (as lay_rank_moves lays them on): several moves
    # that each leave a group in a rank could empty it together
    so_far = copy.deepcopy(model.d if library is None else model.d_for(library))
    for g, t in moves:
        why = move_refusal(so_far, g, t)
        if why:
            die(f"what-if: {why}")
        _apply_moves_in_place(so_far, [(g, t)])
    new = copy.copy(model)
    new._lib_d = {}
    if library is None:
        new.d = so_far
    else:
        # the library's moves with these recorded: Builder lays them on that library's data (d_for)
        doc = copy.deepcopy(model.rank_moves or new_rank_moves())
        mm = doc.setdefault("libraries", collections.OrderedDict()).setdefault(library, collections.OrderedDict())
        for g, t in moves:
            for k in [k for k in mm if k.lower() == g.lower()]:
                del mm[k]
            mm[g] = {"to": t}
        new.rank_moves = doc
    now_d = model.d if library is None else model.d_for(library)
    out = {"moves": [{"group": g, "to": t, "now": group_position(now_d, g)} for g, t in moves]}
    return _what_if_rows(model, new, files, grabs, limit, library, [g for g, _ in moves], out, state_dir)


def _what_if_matcher(Ro, Rn):
    """1.1.3 (N-01): match(title, app, **what evaluate takes) -> (the formats that match before the move, after it).
    A format the move leaves as it is (most of them) is matched once for both, and the name is read once"""
    was, now = Ro["cfs"], Rn["cfs"]
    same = {k for k, c in was.items() if now.get(k) == c}
    ready = PreparedCFs(
        [(("=", n), g) for n, g in prepare_cfs(c for k, c in was.items() if k in same)] +
        [(("<", n), g) for n, g in prepare_cfs(c for k, c in was.items() if k not in same)] +
        [((">", n), g) for n, g in prepare_cfs(c for k, c in now.items() if k not in same)])

    def match(title, app, **over):
        got = evaluate(ready, title, app, **over)
        return {n for side, n in got if side != ">"}, {n for side, n in got if side != "<"}
    return match


def _what_if_unsure(builder, R, own, names, profile):
    """1.1.5: the most points the formats no offline score can judge may add to a file that matches `names`, so the
    score-drift guard is only said to hold a file far enough down even with them (as the plan's FILES DEMOTED does).
    own: the owner's scored formats as the audit kept them. None when one's points aren't known"""
    if not isinstance(own, dict) or own.get("unread"):
        return None
    hard = [k for k, c in R["cfs"].items() if k not in names and (
        any(s.get("implementation") not in OWN_SPEC_KINDS for s in c.get("specifications") or ())
        or regex_unreadable(c.get("specifications") or []))]
    pts = [_whatif_score(builder, R, {k}, profile) for k in hard]
    mine = (own.get("scores") or {}).get(profile) or {}              # own_scored's are in the file's score already
    return sum(max(0, x) for x in pts + [v for k, v in mine.items() if k not in (R.get("own_scores") or {})])


def _what_if_foreign(state_dir, n, snap):
    """the owner's formats only in the arr, as the last plan read them (the Ladder's own rule), else as the audit did"""
    path, plan = latest_plan_file(state_dir), None
    if path:
        try:
            with open(path, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, ValueError):
            plan = None
    if isinstance(plan, dict) and isinstance(plan.get("instances"), dict) and n in plan["instances"]:
        return plan_foreign(plan, n)
    return snapshot_foreign(snap.get("own"))


def _what_if_rows(model, new, files, grabs, limit, library, groups, out, state_dir=None):
    """what_if's rows: the files and grabs that name one of `groups` (or their alias regex), scored as `model` and
    as `new` build them; only changed rows are kept. out: the head of the answer, filled in. 1.1.9: each file by its own
    profile's line and with the owner's own formats: files_start and files_stop (change_row: better releases can replace
    it from then on, or no longer), and files_down_kept, the ones that score lower and still can't be replaced"""
    pats = [model.d["group_aliases"].get(g, re.escape(g)) for g in groups] or ["(?!)"]
    hit = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(pats) + r")(?![A-Za-z0-9])", re.I)
    out.update({"files_at": (files or {}).get("at"), "grabs_at": (grabs or {}).get("at"), "instances": {},
                "notes": [], "library": library})
    if not files and not grabs:
        out["notes"].append("no snapshot yet: it is written by audit (files) and groups-report (grabs); run one first")
    names = sorted(set((files or {}).get("instances", {})) | set((grabs or {}).get("instances", {})))
    holds, drift = demotion_holds(model), demotion_drift(model)
    for n in names:
        cfg = model.inst(n)
        if not cfg or cfg["mode"] != "tiered" or (library is not None and n != library):
            continue
        bo, bn = Builder(model, n), Builder(new, n)
        Ro, Rn = bo.build(), bn.build()
        snap = (files or {}).get("instances", {}).get(n) or {}
        rows = _what_if_foreign(state_dir or model.state_dir, n, snap)
        (Ro, _), (Rn, left) = own_scored(model, n, Ro, rows), own_scored(new, n, Rn, rows)
        noup = {str(x) for x in snap.get("noup_profiles") or ()} if isinstance(snap.get("noup_profiles"), list) else set()
        lines, best, asks = {}, {}, collections.defaultdict(set)         # {profile: its line before, after}; its best rank's score
        own = set(Rn.get("own_scores") or ()) | set(Ro.get("own_scores") or ())
        match = _what_if_matcher(Ro, Rn)
        app = cfg["app"]
        # *_changed: every row that changed (the lists keep the first `limit`, so the page can say how many more);
        # *_stacked: rows that would match two ranks at once after the move
        res = {"files": [], "grabs": [], "counts": {"files_up": 0, "files_down": 0, "grabs_up": 0, "grabs_down": 0,
                                                    "files_checked": 0, "grabs_checked": 0, "files_changed": 0,
                                                    "grabs_changed": 0, "files_stacked": 0, "grabs_stacked": 0,
                                                    "files_start": 0, "files_stop": 0, "files_down_kept": 0},
               "own_missing": [list(x) for x in left]}
        until = out.get("until")
        if isinstance(until, int):
            # a rank place (1.1.1): how many files reach the until score (never replaced again) or fall under it
            res["counts"].update({"files_settled": 0, "files_unsettled": 0})
        for f in snap.get("files", []):
            if not (hit.search(f["name"]) or hit.fullmatch(f["group"] or "")):
                continue
            res["counts"]["files_checked"] += 1
            mo, mn = match(f["name"], app, **listed_kw(f))
            prof = f["profile"]
            so, sn = _whatif_score(bo, Ro, mo, prof), _whatif_score(bn, Rn, mn, prof)
            mo, mn = mo - own, mn - own                      # they add points, never a rank
            if so == sn and _label(mo, Ro) == _label(mn, Rn):
                continue
            if prof not in lines:
                lines[prof] = profile_line(bo, Ro, prof, noup), profile_line(bn, Rn, prof, noup)
            (up0, stop0), (up1, stop1) = lines[prof]
            row = change_row((up0, so, stop0), (up1, sn, stop1))
            if row in ("start", "stop"):
                res["counts"]["files_" + row] += 1
                size = f.get("size")
                res["counts"]["bytes_" + row] = res["counts"].get("bytes_" + row, 0) + (size if _cf_int(size) else 0)
            if row == "start" and f.get("monitored") is not False:      # 1.3.0 (M5-5): the searches those files take
                if prof not in best:
                    best[prof] = best_rank_score(bn, Rn, prof)
                lane = search_lane(f, sn, stop1, best[prof], (model.c.get("sweep") or {}).get("cf_score_min_gain", 500))
                if lane:
                    asks[lane].add((f.get("item"), f.get("season")))
            kept = sn < so and not file_open(up1, sn, stop1)
            res["counts"]["files_down_kept"] += int(kept)
            if sn != so:                  # a tier label that changes at the same score is listed, not counted down
                res["counts"]["files_up" if sn > so else "files_down"] += 1
                more = _what_if_unsure(bn, Rn, snap.get("own"), mn, prof) if sn < so and not kept else None
                if kept:
                    pass                  # nothing may replace it: no guard is asked
                elif sn < so and (demotion_hold(holds, n, f) or          # 1.1.3 (CHG-3): the upgrade search leaves it
                                more is not None and drift(n, app, Rn, f, sn + more, prof, mn)):
                    res["counts"]["files_down_held"] = res["counts"].get("files_down_held", 0) + 1
                elif sn < so and demotion_unread(holds, n, f):
                    res["counts"]["files_down_unread"] = res["counts"].get("files_down_unread", 0) + 1
            if isinstance(until, int) and row in ("start", "stop"):
                res["counts"]["files_settled" if row == "stop" else "files_unsettled"] += 1
            stack = _stacks(mn, Rn) and not _stacks(mo, Ro)
            res["counts"]["files_stacked"] += int(stack)
            res["counts"]["files_changed"] += 1
            res["files"].append({"title": f["title"], "year": f.get("year"), "season": f.get("season"),
                                 "group": f["group"], "name": f["name"], "profile": prof,
                                 "from": _label(mo, Ro), "to": _label(mn, Rn), "score_from": so, "score_to": sn,
                                 "stacked": stack})
        for r in ((grabs or {}).get("instances", {}).get(n) or {}).get("grabs", []):
            if not (hit.search(r["title"]) or hit.fullmatch(r["group"] or "")):
                continue
            res["counts"]["grabs_checked"] += 1
            mo, mn = match(r["title"], app)
            so, sn = _whatif_score(bo, Ro, mo, ""), _whatif_score(bn, Rn, mn, "")
            if so == sn and _label(mo, Ro) == _label(mn, Rn):
                continue
            if sn != so:
                res["counts"]["grabs_up" if sn > so else "grabs_down"] += 1
            stack = _stacks(mn, Rn) and not _stacks(mo, Ro)
            res["counts"]["grabs_stacked"] += int(stack)
            res["counts"]["grabs_changed"] += 1
            res["grabs"].append({"title": r["title"], "group": r["group"], "date": r.get("date"),
                                 "from": _label(mo, Ro), "to": _label(mn, Rn), "score_from": so, "score_to": sn,
                                 "stacked": stack})
        res["searches"] = {lane: len(x) for lane, x in asks.items()}
        for k in ("files", "grabs"):
            res[k].sort(key=lambda x: -abs(x["score_to"] - x["score_from"]))
            res[k] = res[k][:limit]
        out["instances"][n] = res
    return out


def parse_moves(items):
    moves = []
    for m in items or []:
        g, sep, t = m.partition("=")
        if not sep:
            die(f"what-if: --move takes GROUP=TIER, got '{m}'")
        moves.append((g.strip(), t.strip().lower()))
    if not moves:
        die("what-if: give at least one --move GROUP=TIER")
    return moves


def parse_places(items):
    """--place RANK=PLACE (1.1.1): [(rank key, place)], each place top, with:<rank>, slot:<rank> or default"""
    out = []
    for m in items or []:
        k, sep, v = m.partition("=")
        k, v = k.strip().lower(), v.strip().lower()
        if not sep or not (RANK_PLACE_RX.match(v) or v == "default"):
            die(f"what-if: --place takes RANK=top, RANK=with:OTHER, RANK=slot:OTHER or RANK=default, got '{m}'")
        out.append((k, v))
    return out


def cmd_what_if(model, args):
    banner(model, "what-if")
    places = parse_places(getattr(args, "place", None))
    moves = [] if places and not args.move else parse_moves(args.move)
    if places and moves:
        die("what-if: --move and --place go one at a time")
    lib = getattr(args, "library", None)
    if lib is not None and not model.inst(lib):
        die(f"what-if: there is no library named {lib} in the config")
    out = getattr(args, "out", None)
    if out:
        # 1.1.3 (N-01): the page's own run, so the page's process stays free to answer: the whole answer as JSON
        write_json_atomic(out, what_if(model, moves, getattr(args, "state_dir", None), limit=args.limit, library=lib,
                                       places=places))
        print("  what-if written")
        return 0
    r = what_if(model, moves, library=lib, places=places)
    if lib:
        print(f"  for {lib} only (its own rank {'place' if places else 'move'}: every other library keeps its ranks)")
    for m in r["moves"]:
        print(f"  move {m['group']} -> {m['to']}  (now: {', '.join(m['now']) or 'in no tier or list'})")
    for m in r.get("places") or []:
        print(f"  place {m['rank']} {m['words'] if m['to'] != 'default' else 'back at its shipped score'}"
              + (f"  (until score {r['until']})" if isinstance(r.get("until"), int) else ""))
    print(f"  files as of {r['files_at'] or 'never'}; grabs as of {r['grabs_at'] or 'never'}")
    for note in r["notes"]:
        print(f"  note: {note}")
    for n, res in r["instances"].items():
        c = res["counts"]
        print(f"\n## {n}: files {c['files_up']} up / {c['files_down']} down (of {c['files_checked']} involving the "
              f"group); grabs {c['grabs_up']} up / {c['grabs_down']} down (of {c['grabs_checked']})")
        if c["files_start"] or c["files_stop"] or "files_settled" in c:
            print(f"  {c['files_stop']} file(s) reach their profile's until score (no better score replaces them); "
                  f"{c['files_start']} fall under it (upgrade targets again)")
        if c["files_down_kept"]:
            print(f"  {c['files_down_kept']} of the files that go down still can't be replaced: over their profile's until "
                  "score, or in a profile that never upgrades")
        if res.get("own_missing"):
            print(f"  note: scored without your format(s) {', '.join(x[0] for x in res['own_missing'])}")
        for x in res["files"][:args.show]:
            print(f"  file  {x['score_from']:>6} -> {x['score_to']:<6} {x['from']} -> {x['to']}  {x['title']}"
                  f"{' S' + str(x['season']) if x.get('season') not in (None, '') else ''}")
        for x in res["grabs"][:args.show]:
            print(f"  grab  {x['score_from']:>6} -> {x['score_to']:<6} {x['from']} -> {x['to']}  {x['title']}")
        if c.get("files_stacked") or c.get("grabs_stacked"):
            print(f"  WARNING: {c.get('files_stacked', 0)} file(s) and {c.get('grabs_stacked', 0)} grab(s) would match "
                  "two ranks at once (their score is both ranks added together)")
    print("\nwhat-if only: nothing was changed. To make it real, stage the move on the page's What if (it goes live "
          "through plan and Apply on Changes; a rank's place on the Ladder), or change scores per library "
          "with rank_places or score_overrides in config/instances.json. Don't edit data/tiers.json: an update replaces it.")
    return 0


# ================================================================= simulate (read-only, offline)
SIMULATE_MIN_SAMPLE = 5          # files a tier needs before its median size is used for an estimate
SIMULATE_LABEL = "ESTIMATE"


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = len(xs) // 2
    return xs[k] if len(xs) % 2 else (xs[k - 1] + xs[k]) / 2


def latest_plan_file(state_dir):
    try:
        names = sorted(f for f in os.listdir(state_dir) if re.match(r"^plan-\d{8}-\d{6}\.json\Z", f))
    except OSError:
        return None
    return os.path.join(state_dir, names[-1]) if names else None


def ladder_key(label, files, scores):
    """an estimate's tier-mix row in ladder order: by the rank's score, best first; "(no rank)" and a label with no
    score last; then by files"""
    sc = scores.get(label) if isinstance(scores, dict) else None
    return (0, -sc, -files) if isinstance(sc, int) and label != "(no rank)" else (1, 0, -files)


# the formats each file matched in the last Estimate, per library, kept while that library's format definitions are
# unchanged: a score, a place or a new audit then evaluates only the files it hasn't seen (1.1.2: 104 s to seconds)
ESTIMATE_CACHE = "estimate-cache.json.gz"
ESTIMATE_CACHE_VERSION = 3        # 3 (1.1.9): a file is matched by its stored source, which its key holds too


def _formats_fingerprint(R, app):
    """what decides which formats a file matches in a library: its formats' definitions (not their scores)"""
    blob = json.dumps({"app": app, "v": ESTIMATE_CACHE_VERSION,
                       "cfs": [[c.get("name"), c.get("specifications")] for c in R["cfs"].values()]},
                      sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def _read_estimate_cache(state_dir):
    path = os.path.join(state_dir, ESTIMATE_CACHE)
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
    except SNAPSHOT_READ_ERRORS:
        return {}
    libs = doc.get("libraries") if isinstance(doc, dict) and doc.get("v") == ESTIMATE_CACHE_VERSION else None
    return libs if isinstance(libs, dict) else {}


def _write_estimate_cache(state_dir, libs):
    """one write, then a rename: a cut-off file is never read as the cache (a bad one is only a slower next run)"""
    path = os.path.join(state_dir, ESTIMATE_CACHE)
    tmp = path + ".tmp"
    try:
        with gzip.open(tmp, "wb") as fh:
            fh.write(json.dumps({"v": ESTIMATE_CACHE_VERSION, "libraries": libs}).encode("utf-8"))
        os.replace(tmp, path)
    except OSError:
        pass


# 1.2.11 (M2-2): what each file of the Estimate is to the upgrade search, for Trends' "What is left": the first that fits
FINISH_GROUPS = ("done", "profile", "close", "you", "waits", "asked", "can")
FINISH_ASKED = 3                 # searches since the last better copy that brought none ("asked")
FINISH_OPEN = ("", "resting", "searched recently", "retries spent", "grabbed recently", "looped")      # skip_class: asked, or soon again


def finish_targets(state_dir):
    """{"library:title id:season": [skip classes]} of the upgrade search's last list, None when there is none or it is from
    before 1.2.11 (no classes in it). A season's missing episodes say nothing about its files: left out"""
    out = collections.defaultdict(list)
    try:
        with open(os.path.join(state_dir, "sweep-targets.csv"), newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            if "cls" not in (rd.fieldnames or ()):
                return None
            for r in rd:
                if r.get("lane") != "missing":
                    out[f"{r.get('instance')}:{r.get('id')}:{r.get('season') or ''}"].append(r.get("cls") or "")
    except (OSError, ValueError, csv.Error):
        return None
    return dict(out)


def finish_group(line, score, lane, low_q, left, classes, streak):
    """one file's group of FINISH_GROUPS. line: profile_line's answer. lane: search_lane's, None when the search has no use
    for it. low_q: the arr wants a better quality. left: not monitored, or a special the search skips. classes: its title's
    or season's in finish_targets ([]: not in the list). streak: its searches that brought no better copy (searches_since_better)"""
    up, stop = line
    if stop is not None and score >= stop and not (low_q and up):
        return "done"
    if not up:
        return "profile"
    if not lane and not low_q:
        return "close"
    if left:
        return "you"
    if not any(c in FINISH_OPEN for c in classes):
        return "you" if classes and all(c in ("skipped by you", "handpicked") for c in classes) else "waits"
    return "asked" if streak >= FINISH_ASKED else "can"


def estimate_change(cands, target):
    """what replacing cands by files like target would save, by GB per hour at the same resolution (1.3.0, M5-4: the plain
    sizes took short files for small ones) -> (GB or None, files it covers, their GB, files it measured from). A
    resolution counts with SIMULATE_MIN_SAMPLE files of a known running time on each side; the others are left out"""
    def by_res(rows):
        out = collections.defaultdict(list)
        for r in rows:
            h = r.get("hours")
            if isinstance(h, (int, float)) and not isinstance(h, bool) and 0 < h < float("inf") and r["size"] > 0:
                out[r["res"]].append(r)
        return out

    def rate(rows):
        return _median([r["size"] / r["hours"] for r in rows])
    src, tgt = by_res(cands), by_res(target)
    saved = size = files = 0
    for res, rows in src.items():
        if len(rows) >= SIMULATE_MIN_SAMPLE and len(tgt.get(res) or ()) >= SIMULATE_MIN_SAMPLE:
            files, had = files + len(rows), sum(r["size"] for r in rows)
            size += had
            saved += had * (1 - rate(tgt[res]) / rate(rows))
    most = max((len(tgt.get(res) or ()) for res in src), default=0)
    return round(saved / 1e9, 1) if files else None, files, round(size / 1e9, 1), most


def lane_price(cands, target):
    """one kind of search's part of a price (S14-4, M5-5): its files and the searches they take (one a movie, one a season),
    what they weigh now, and what replacing them by files like target would save (estimate_change). rows: the audit's files
    with "size", "hours", "res" and "of" (their title and season)"""
    gb, covers, covers_gb, measured = estimate_change(cands, target)
    return {"files": len(cands), "searches": len({r["of"] for r in cands}), "size_gb": round(sum(r["size"] for r in cands) / 1e9, 1),
            "est_saved_gb": gb, "target_files": measured,
            # the files the change is worked out for, and what they weigh now
            "est_files": covers, "est_size_gb": covers_gb}


def switch_price(snap, lib):
    """lane_price of a library that isn't Managed yet, for the confirm that makes it one: its monitored x264 files, measured by
    its own x265 files. By their codecs only: the ranks aren't worked out before a plan. None when the last audit didn't
    list its files (a Read only library's are never listed)"""
    got = (snap.get("instances") or {}).get(lib) if isinstance(snap, dict) else None
    if not isinstance(got, dict) or not isinstance(got.get("files"), list):
        return None
    rows = [dict(f, of=(f.get("item"), f.get("season"))) for f in got["files"] if isinstance(f, dict) and _cf_int(f.get("size")) and f["size"] >= 0]
    return {"x264": lane_price([f for f in rows if f.get("monitored") is not False and re.search("264|avc", str(f.get("codec") or ""), re.I)],
                               [f for f in rows if re.search("265|hevc", str(f.get("codec") or ""), re.I)])}


def day_one_estimate(model, state_dir=None, plan_path=None, use_cache=True):
    """what the library would look like under the config's scores, before anything is applied: the tier mix of the
    files the last audit saw, the files each upgrade lane would search for, and the space that could save, judged
    from the owner's own files (GB per hour at the same resolution, per library: estimate_change). An estimate: no arr is
    called, nothing changes, and a lane's GB is "unknown" when either side has fewer than SIMULATE_MIN_SAMPLE files."""
    state_dir = state_dir or model.state_dir
    plan, notes, bad_snap = None, [], False
    try:
        files = read_snapshot(state_dir, "snapshot-files.json.gz")
    except SNAPSHOT_READ_ERRORS as e:
        files, bad_snap = None, True
        notes.append(f"the audit snapshot is unreadable ({str(e)[:80]}): run audit again")
    if files is not None and not (isinstance(files, dict) and isinstance(files.get("instances"), dict)):
        files = None
    plan_path = plan_path or latest_plan_file(state_dir)
    if plan_path:
        try:
            with open(plan_path, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, ValueError) as e:
            notes.append(f"plan file unreadable ({str(e)[:80]}): simulating the config without its moves")
    if plan is not None and not isinstance(plan, dict):
        notes.append("plan file is not a plan: simulating the config without its moves")
        plan = None
    if plan is not None and plan.get("desired_hash") != desired_hash(model):
        notes.append("the plan was made from another config: its profile moves are left out; run plan again")
        plan = None
    if not files and not bad_snap:
        notes.append("no snapshot yet: run audit first (it saves the file list this reads)")
    out = {"label": SIMULATE_LABEL, "files_at": files and files.get("at"),
           "plan": os.path.basename(plan_path) if plan is not None and plan_path else None,
           "notes": notes, "instances": {}}
    cache = _read_estimate_cache(state_dir) if use_cache and files else {}
    sw = model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {}
    min_gain, skip_sp = sw.get("cf_score_min_gain", 500), sw.get("skip_specials")
    listed = finish_targets(state_dir) if files else None
    asked = title_searches(model) if listed is not None else {}
    new_cache = {}
    for n in sorted(((files or {}).get("instances") or {})):
        cfg = model.inst(n)
        if not cfg or cfg["mode"] != "tiered":
            continue
        app = cfg["app"]
        b = Builder(model, n)
        R = b.build()
        # 1.1.3 (CHG-2): the owner's formats only in the arr score a file too (as the last plan read them, 1.1.8: or as
        # the audit that listed these files did, when no plan of this config has the library)
        lib = files["instances"].get(n)
        lib = lib if isinstance(lib, dict) else {}
        planned = n in ((plan or {}).get("instances") or {})
        if not planned and not isinstance(lib.get("own"), dict):
            notes.append(f"{n}: your own formats that are only in Radarr or Sonarr are left out; run plan again to count them")
        R, own_missing = own_scored(model, n, R, plan_foreign(plan, n) if planned else snapshot_foreign(lib.get("own")))
        own, own_rows = set(R.get("own_scores") or ()), []
        cfs = None                       # prepared only when a file isn't in the cache
        fp = _formats_fingerprint(R, app)
        # round 2 (S12-O2): a digest of each format's definition. Formats changed since the cache (a group move
        # changes one or two): a cached file keeps its answer for every unchanged format, and only the changed or
        # new ones are evaluated (as ladder_file_matches(prior=) does); a format gone is dropped
        specs = spec_digests(R)
        prev = cache.get(n) if isinstance(cache.get(n), dict) else {}
        pspecs = prev.get("specs") if isinstance(prev.get("specs"), dict) else None
        same, todo = None, None          # None: every cached answer stands (the same definitions)
        if prev.get("fp") == fp:
            had = prev
        elif pspecs is not None:
            had = prev
            same = {k for k, d in specs.items() if pspecs.get(k) == d}
        else:
            had = {}
        table = list(had.get("names") or []) if isinstance(had.get("names"), list) else []
        seen = had.get("files") if isinstance(had.get("files"), dict) else {}
        index = {tuple(x): i for i, x in enumerate(table) if isinstance(x, list)}
        kept = {}
        cutoff = (R.get("thresholds") or {}).get("cutoffFormatScore")
        moves = {m.get("id"): m.get("to") for m in
                 (((plan or {}).get("instances") or {}).get(n) or {}).get("ops", {}).get("moves") or []}
        mix, rows = collections.Counter(), []
        lib_files = lib.get("files") if isinstance(lib.get("files"), list) else []
        noup = {str(x) for x in lib.get("noup_profiles") or []} if isinstance(lib.get("noup_profiles"), list) else set()
        noup_files = unmon_files = 0
        finish = collections.Counter()
        ends = {}                        # {profile: (where its upgrades stop, its best rank's score)}
        for f in lib_files:
            if not isinstance(f, dict) or not isinstance(f.get("size"), (int, float)) or isinstance(f["size"], bool):
                continue
            prof = moves.get(f.get("item")) or f.get("profile") or ""
            kw = listed_kw(f)
            sig = file_sig(f, kw)
            got = seen.get(sig)
            if isinstance(got, int) and 0 <= got < len(table) and isinstance(table[got], list):
                names = set(table[got])
                if same is not None:
                    if todo is None:
                        todo = prepare_cfs([c for c in R["cfs"].values() if c.get("name") not in same])
                    names = (names & same) | (evaluate(todo, str(f.get("name") or ""), app, **kw) if todo else set())
                    key = tuple(sorted(names))
                    if key not in index:
                        index[key] = len(table)
                        table.append(list(key))
                    got = index[key]
            else:
                if cfs is None:
                    cfs = prepare_cfs(R["cfs"].values())
                names = evaluate(cfs, str(f.get("name") or ""), app, **kw)
                key = tuple(sorted(names))
                if key not in index:
                    index[key] = len(table)
                    table.append(list(key))
                got = index[key]
            kept[sig] = got
            label = _label(names - own if own else names, R)
            score = _whatif_score(b, R, names, prof)
            if own & names:
                own_rows.append((names, prof, score))
            mix[label] += 1
            # a profile with upgrades off that this plan doesn't turn on: nothing on it can upgrade
            stuck = prof in noup and not plan_turns_upgrades_on(R, prof)
            if stuck:
                noup_files += 1
            if prof not in ends:
                ends[prof] = profile_line(b, R, prof, noup) + (best_rank_score(b, R, prof),)
            up, stop, best = ends[prof]
            # 1.1.8: the files the upgrade search takes, by its own rules: each against its own profile's line, a LQ or
            # unranked x265 file too, and none it never looks for (not monitored, a special it skips)
            lane = search_lane(f, score, stop, best, min_gain) if file_open(up, score, stop) else None
            left = f.get("monitored") is False or bool(skip_sp) and f.get("season") == 0
            if listed is not None:
                sn = "" if f.get("season") is None else f["season"]
                finish[finish_group((up, stop), score, lane, f.get("low_q") is True, left,
                                    listed.get(f"{n}:{f.get('item')}:{sn}") or [],
                                    searches_since_better(asked.get((n, f.get("item"), sn)) or [], f.get("added"))["n"])] += 1
            if lane and left:
                unmon_files += 1
                lane = None
            rows.append({"label": label, "of": (f.get("item"), f.get("season")), "size": f["size"], "hours": f.get("hours"), "res": f.get("res"), "lane": lane,
                         "x265": label in R["tier_cf"].values(),
                         "done": score >= (stop if stop is not None else cutoff) if isinstance(cutoff, int) else False})
        by_tier = collections.defaultdict(list)
        for r in rows:
            by_tier[r["label"]].append(r["size"])
        x265 = [r for r in rows if r["x265"]]
        lanes = {}
        x264, low = ([r for r in rows if r["lane"] == ln] for ln in ("x264", "cf_score"))
        good = [r for r in x265 if r["done"]]
        for lane, cands, target in (("x264", x264, x265), ("cf_score", low, good)):
            lanes[lane] = lane_price(cands, target)
        lanes["cutoff"] = lanes["missing"] = {"files": None, "size_gb": None, "est_saved_gb": None}
        out["instances"][n] = {
            "files": len(rows), "cutoff": cutoff, "moves": len(moves),
            # what the GB estimate measures from (x265 files at a ranked tier) and what it leaves out
            # (unmon_files: they would be taken, but the search never looks for them)
            "ranked_x265": len(x265), "noup_files": noup_files, "unmon_files": unmon_files,
            # files each of the owner's formats holds at the score where upgrades stop (None: can't be told), and
            # the formats no score here counts
            "own_holds": None if own_missing or plan is None else own_holds_count(
                b, R, own_rows, {p for p in noup if not plan_turns_upgrades_on(R, p)}),
            "own_missing": [list(x) for x in own_missing],
            # 1.2.11 (M2-2): the files in FINISH_GROUPS, which add up to "files" (None: no list of the search to ask), and
            # whether the audit asked which ones the arr wants in a better quality
            "finish": None if listed is None else {g: finish[g] for g in FINISH_GROUPS},
            "finish_quality": lib.get("low_q_read") is True,
            # in ladder order (the rank's own score, best first), "(no rank)" last; its score is kept for the page
            "mix": [{"tier": t, "files": c, "median_gb": round(_median(by_tier[t]) / 1e9, 2),
                     "score": R["scores"].get(t) if isinstance(R["scores"].get(t), int) else None}
                    for t, c in sorted(mix.items(), key=lambda kv: ladder_key(kv[0], kv[1], R["scores"]))],
            "lanes": lanes}
        # only the name lists this run used, renumbered: the cache never grows past the library's own files
        used = sorted(set(kept.values()))
        renum = {old: i for i, old in enumerate(used)}
        new_cache[n] = {"fp": fp, "specs": specs, "names": [table[i] for i in used],
                        "files": {k: renum[v] for k, v in kept.items()}}
    if use_cache and files:
        _write_estimate_cache(state_dir, new_cache)
    return out


def cmd_simulate(model, args):
    banner(model, "simulate")
    t0 = time.monotonic()
    r = day_one_estimate(model, plan_path=getattr(args, "plan", None))
    if getattr(args, "out", None):
        # the page's own run (1.1.2): the estimate in a file it reads, never computed in the page's process
        write_json_atomic(args.out, r)
        print(f"  estimate written: {sum(x.get('files') or 0 for x in r['instances'].values())} files in "
              f"{len(r['instances'])} libraries, {time.monotonic() - t0:.1f} s")
        return 0
    if getattr(args, "json", False):
        print(json.dumps(r, indent=1))
        return 0
    print(f"  {SIMULATE_LABEL}: from the files the last audit saw ({r['files_at'] or 'never'}), under this config's "
          f"scores{' and the moves in ' + r['plan'] if r['plan'] else ''}. Nothing was called or changed.")
    for note in r["notes"]:
        print(f"  note: {note}")
    for n, res in r["instances"].items():
        print(f"\n## {n}: {res['files']} files, cutoff score {res['cutoff']}, {res['moves']} profile move(s)")
        print("  tier mix (files, median size):")
        for m in res["mix"][:15]:
            print(f"    {m['files']:>6}  {m['median_gb']:>6.2f} GB  {m['tier']}")
        print("  upgrade candidates per lane (est. GB saved from your own GB per hour at the same resolution; unknown under "
              f"{SIMULATE_MIN_SAMPLE} files a side):")
        if res.get("noup_files"):
            print(f"  {res['noup_files']} file(s) on profiles with upgrades off (not turned on by this config) are "
                  "not counted as upgrade candidates")
        if res.get("unmon_files"):
            print(f"  {res['unmon_files']} file(s) that could upgrade are not monitored, or are specials the upgrade "
                  "search skips: not counted")
        for lane in UPGRADE_LANES:          # the fix lanes look at problems, not at the tier mix
            ln = res["lanes"].get(lane) or {}
            if ln.get("files") is None:
                print(f"    {lane:<9} unknown (the audit snapshot holds files, not {lane} titles; see search-report)")
                continue
            est = "unknown" if ln["est_saved_gb"] is None else f"~{ln['est_saved_gb']} GB"
            print(f"    {lane:<9} {ln['files']:>6} files, {ln['size_gb']} GB now, est. saved {est}"
                  + (f" for {ln['est_files']} of them" if ln["est_saved_gb"] is not None and ln["est_files"] < ln["files"]
                     else ""))
    print(f"\n{SIMULATE_LABEL} only: real releases differ in size, and the sweep searches a few titles a day.")
    return 0


# ================================================================= explain + mismatches (read-only)
MISMATCH_CAUSES = {
    "scores_as_x264": "an x265 file from a ranked encoder matches x264 formats (its name lacks x265/HEVC)",
    "no_release_name": "no stored release name (typical of season-pack imports): scored from the file name only",
    "name_lacks_group": "the file name doesn't carry the release group, so the group's rank can't match",
    "no_tier_match": "an x265 file from a ranked encoder matches no x265 rank",
}
REENCODE_X264 = re.compile(r"\b(?:x264|h\.?264|avc)\b", re.I)
REENCODE_X265 = re.compile(r"\b(?:x265|h\.?265|hevc)\b", re.I)


def mismatch_cause(app, m):
    name = m.get("sceneName") or m.get("path") or ""
    if m.get("x264_formats"):
        return "scores_as_x264"
    if app == "sonarr" and not m.get("sceneName"):
        return "no_release_name"
    g = m.get("group") or ""
    if g and not re.search(r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])", name, re.I):
        return "name_lacks_group"
    return "no_tier_match"


def reencode_suspect(f):
    """a snapshot row that is HEVC on disk while the name it is scored by says x264 only"""
    return f.get("codec") == "x265" and bool(REENCODE_X264.search(f["name"] or "")) and \
        not REENCODE_X265.search(f["name"] or "")


REMUX_LISTED_MAX = 2000          # rows a library lists on To fix, where each one counts: a cut list would count short


def mismatch_report(n, app, mis, files, remux=None):
    """audit's mis-scored files grouped by cause, plus re-encode suspects (HEVC on disk, but the name the arr scores
    says x264: an in-place re-encode keeps the old name, so the file keeps scoring as x264 and the sweep keeps
    'upgrading' it), plus files held as a Remux that are encodes (remux: mislabeled_remux_files' rows)"""
    rows = []
    for m in mis:
        rows.append({"cause": mismatch_cause(app, m), "title": m["title"], "season": m.get("season"),
                     "item": m.get("item_id"),
                     "group": m.get("group"), "tier": m.get("tier"), "name": m.get("sceneName") or m.get("path"),
                     "x264_formats": m.get("x264_formats") or [], "score": m.get("score"),
                     "monitored": m.get("monitored")})
    reenc = [{"title": f["title"], "item": f.get("item"), "season": f.get("season"), "group": f["group"],
              "name": f["name"], "score": f.get("arr_score"), "size": f.get("size")}
             for f in files if reencode_suspect(f)]
    counts = collections.Counter(r["cause"] for r in rows)
    remux = [{k: r.get(k) for k in ("title", "item", "file", "season", "name", "quality", "to", "why")}
             for r in remux or []]
    # 1.1.9 (R2-5): a cut list keeps a mark for each file it leaves out too, so a Hide on To fix is for all of them
    marks = {} if len(rows) <= 500 else {"marks": {
        c: hide_marks(HIDE_THING["misscored"](r) for r in rows if r["cause"] == c) for c in counts}}
    return {"app": app, "counts": dict(counts), "reencode_suspects": len(reenc), "rows": rows[:500], **marks,
            "reencode": reenc[:200], "remux_mislabeled": len(remux), "remux": remux[:REMUX_LISTED_MAX]}


# ================================================================= scored down by a file-only format (1.0.9, read-only)
# A format whose condition matches only a stored file (one whose name ends in .mp4: a release title never carries an
# extension) can score a file down where no release ever is. The arr then shows a release of the same file as an
# upgrade, the sweep searches for it, and the copy it imports scores the same again. These readers find such files and
# say so. They only read: GET /qualityprofile, the file lists, /parse. They never write; a search is skipped only
# when the owner turns sweep.skip_file_only on (file_only_skip_list, below).
FILE_ONLY_FILE = "file-only-penalty.json"
FILE_ONLY_PARSE_MAX = 250        # /parse calls one library's audit makes at most (cached by name)
FILE_ONLY_ITEM_PARSE_MAX = 40    # /parse calls why-not makes for one title at most
FILE_ONLY_ROWS_MAX = 200         # rows a library keeps in file-only-penalty.json
FILE_ONLY_TOP = 5                # titles the audit report names per library
FILE_ONLY_MODES = ("tiered", "protect")
FILE_ONLY_SECTION = "Scored down by a file-only format"
_FILE_ONLY_EXT_RX = re.compile(r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|wmv|mov|webm|mpe?g|divx|xvid|ogm|ogv|flv|vob|iso|img|"
                               r"wtv|mk3d|3gp|rmvb|rm|asf|m2v|strm|nuv|qt)\Z", re.I)


def file_release_name(f):
    """the name a release of this stored file carries: its scene name, else its file name without the extension"""
    s = str(f.get("sceneName") or "").strip()
    if s:
        return s
    return _FILE_ONLY_EXT_RX.sub("", _base_name(f.get("relativePath") or f.get("path") or "")).strip()


def profile_format_scores(prof):
    """{format name: score} of one quality profile"""
    return {fi.get("name"): fi["score"] for fi in (prof or {}).get("formatItems") or []
            if isinstance(fi, dict) and fi.get("name") and _cf_int(fi.get("score"))}


def profile_upgrade_step(prof):
    """the arr's own upgrade step: a release must score at least this much more (minUpgradeFormatScore, at least 1)"""
    mu = (prof or {}).get("minUpgradeFormatScore")
    return max(1, mu if _cf_int(mu) else 1)


def file_only_penalty(cli, f, prof, cache=None, budget=None):
    """a stored file that lists formats its profile scores below zero which the same name as a release does not list
    (the formats only a stored file carries), when they lower it by at least the upgrade step and a release scores at
    least that step more: a search can never fix it. -> {formats: [[name, score]], penalty, file_score,
    release_score, gap, step, name} or None. One GET /parse (cached by name), and only for a file that lists a format
    its profile scores below zero. budget: [calls left]; at 0 a file is not checked (None, budget[1] counts it)."""
    sc = f.get("customFormatScore")
    if not _cf_int(sc):
        return None
    ps = profile_format_scores(prof)
    names = {c.get("name") for c in f.get("customFormats") or [] if isinstance(c, dict) and c.get("name")}
    # the tool's own file-only formats ("File on disk", the kept and Large x264 bonuses) never score below zero by
    # design; a negative override on one is the owner's choice, not this
    neg = {x for x in names if (ps.get(x) or 0) < 0 and x not in FILE_MARKER_FILE_ONLY}
    if not neg:
        return None
    rel = file_release_name(f)
    if not rel:
        return None
    cache = {} if cache is None else cache
    if rel not in cache:
        if budget is not None:
            if budget[0] <= 0:
                budget[1] += 1
                return None
            budget[0] -= 1
        res = cli.get("/parse?title=" + urllib.parse.quote(rel))
        cache[rel] = res if isinstance(res, dict) else {}
    res = cache[rel]
    if not (res.get("movie") or res.get("series")):
        return None                                    # /parse scores a name only when it matches a title
    rs = res.get("customFormatScore")
    if not _cf_int(rs):
        return None
    got = {c.get("name") for c in res.get("customFormats") or [] if isinstance(c, dict)}
    only = sorted(x for x in neg if x not in got)
    pen = sum(ps[x] for x in only)
    step = profile_upgrade_step(prof)
    if not only or rs - sc < step or -pen < step:
        return None
    return {"formats": [[x, ps[x]] for x in only], "penalty": pen, "file_score": sc, "release_score": rs,
            "gap": rs - sc, "step": step, "name": rel[:300]}


def _file_only_row(it, f, hit):
    return dict(hit, item=it.get("id"), title=it.get("title"), year=it.get("year"),
                season=f.get("seasonNumber") if "seasonNumber" in f else "", file_id=f.get("id"),
                file=_base_name(f.get("relativePath") or f.get("path") or "")[:200])


def file_only_scan(model, n, cli, app, items=None, profiles=None, limit=FILE_ONLY_PARSE_MAX, file_lists=None):
    """every flagged file of one library (Managed or protected; reading only). -> {app, rows, unchecked} or None
    for a library in another mode. items/profiles/file_lists: what the caller already read (else read here)"""
    if (model.inst(n) or {}).get("mode") not in FILE_ONLY_MODES or app not in ("radarr", "sonarr"):
        return None
    profiles = (cli.get("/qualityprofile") or []) if profiles is None else profiles
    prof = {p.get("id"): p for p in profiles if isinstance(p, dict)}
    out = {"app": app, "rows": [], "unchecked": 0}
    if not any(s < 0 and k not in FILE_MARKER_FILE_ONLY for p in prof.values()
               for k, s in profile_format_scores(p).items()):
        return out                                     # no profile scores anything below zero: nothing to read
    items = (cli.get("/movie" if app == "radarr" else "/series") or []) if items is None else items
    cache, budget = {}, [limit, 0]

    def look(it, f):
        hit = file_only_penalty(cli, f, prof.get(it.get("qualityProfileId")), cache, budget)
        if hit:
            out["rows"].append(_file_only_row(it, f, hit))
    if app == "radarr":
        have = {it.get("id"): it for it in items if isinstance(it, dict) and (it.get("hasFile") or it.get("movieFile"))}
        got = {mid: (file_lists or {}).get(mid) for mid in have}
        for mid, f in got.items():
            if f is not None:
                look(have[mid], f)
        rest = [mid for mid, f in got.items() if f is None]
        for i in range(0, len(rest), 200):
            for f in scored_movie_files(cli, rest[i:i + 200]).values():
                if f.get("movieId") in have:
                    look(have[f["movieId"]], f)
    else:
        for it in items:
            if isinstance(it, dict) and (it.get("statistics") or {}).get("episodeFileCount", 1):
                got = (file_lists or {}).get(it["id"])
                for f in (got if got is not None else cli.get(f"/episodefile?seriesId={it['id']}") or []):
                    if isinstance(f, dict):
                        look(it, f)
    out["unchecked"] = budget[1]
    out["rows"].sort(key=lambda r: (r["gap"], -abs(r["penalty"])), reverse=True)
    return out


def file_only_for_item(model, n, cli, app, it, files):
    """why-not's check of one title's files: [rows], [] when none is flagged or the library isn't Managed/protected"""
    if (model.inst(n) or {}).get("mode") not in FILE_ONLY_MODES or not files:
        return []
    pid = it.get("qualityProfileId")
    prof = cli.get(f"/qualityprofile/{int(pid)}") if _cf_int(pid) else None
    if not isinstance(prof, dict):
        return []
    if app == "radarr":                                # the scored record (the /movie list scores nothing)
        files = [f if isinstance(f.get("customFormats"), list) else (cli.get(f"/moviefile/{int(f['id'])}") or f)
                 for f in files if isinstance(f, dict) and _cf_int(f.get("id"))]
    cache, budget, rows = {}, [FILE_ONLY_ITEM_PARSE_MAX, 0], []
    for f in files:
        hit = file_only_penalty(cli, f, prof, cache, budget) if isinstance(f, dict) else None
        if hit:
            rows.append(_file_only_row(it, f, hit))
    return rows


def file_only_formats_words(row):
    return " and ".join(f"{a} ({b:+})" if _cf_int(b) else str(a) for a, b in
                        (x for x in (row["formats"] if isinstance(row.get("formats"), list) else []) if isinstance(x, (list, tuple))
                         and len(x) == 2))


FILE_ONLY_LANG_RX = re.compile(r"language|dub|original|audio track", re.I)
FILE_ONLY_BOX_RX = re.compile(r"(?<![A-Za-z0-9])(?:mp4|m4v|avi|wmv|container)(?![A-Za-z0-9])", re.I)
FILE_ONLY_LQ_RX = re.compile(r"(?<![A-Za-z0-9])LQ(?![A-Za-z0-9])|low.quality", re.I)


def file_only_words(app, row):
    """the plain lines why-not and the page say about one flagged file, one point per line"""
    arr = {"radarr": "Radarr", "sonarr": "Sonarr"}.get(app, "Radarr/Sonarr")
    fmts = row.get("formats") if isinstance(row.get("formats"), list) else []
    names = " ".join(str(x[0]) for x in fmts if isinstance(x, (list, tuple)) and x)
    out = [f"This file is scored down by {file_only_formats_words(row)}, which its release name doesn't show.",
           f"Its own release scores {row.get('gap')} higher, so it looks like an upgrade, but grabbing the same release "
           "again would carry the same penalty."]
    if FILE_ONLY_LANG_RX.search(names):
        # never "change the score": that format is what keeps dubs out of the whole library
        return out + [f"Check the file's audio in {arr} or a player first: the penalty is about its language.",
                      "If the audio is right, the file can stay as it is. Leave the format's score alone: it keeps "
                      "wrong-language releases out of the whole library."]
    if FILE_ONLY_BOX_RX.search(names):
        out.append("An MKV from another group would not carry it: Interactive Search shows what there is.")
    elif FILE_ONLY_LQ_RX.search(names):
        out.append("A release from a group that isn't on that list would not carry it: Interactive Search shows what "
                   "there is.")
    else:
        out.append("A different release may not carry it: Interactive Search shows what there is.")
    return out + [f"Or change that format's score, or remove it, in {arr} if you don't mind what it marks.",
                  "That is your call: the file can stay as it is."]


def file_only_audit_lines(n, res):
    """audit's section for one library: the count and the top titles"""
    if not res or not res["rows"]:
        out = [f"- {FILE_ONLY_SECTION.lower()}: 0 files"] if res is not None else []
    else:
        by = collections.OrderedDict()
        for r in res["rows"]:
            by.setdefault(r["title"], r)
        out = [f"- {FILE_ONLY_SECTION.lower()}: {len(res['rows'])} file(s) in {len(by)} title(s). A release scores "
               "higher, but the same release again would carry the same penalty (a different one may not) "
               "(why-not --title explains one)"]
        out += [f"  - {t}: {file_only_formats_words(r)}, a release scores {r['gap']} higher"
                for t, r in list(by.items())[:FILE_ONLY_TOP]]
    if res and res.get("unchecked"):
        out.append(f"  - {res['unchecked']} more file(s) not checked this time (at most {FILE_ONLY_PARSE_MAX} names "
                   "a run)")
    return out


def _audit_file_only(model, n, cli, app, keep, items=None, profiles=None, file_lists=None):
    """audit's file-only check of one library: its report lines; its rows go into keep (file-only-penalty.json). A
    failed read is said and never stops the audit"""
    try:
        res = file_only_scan(model, n, cli, app, items, profiles, file_lists=file_lists)
    except Exception as e:                           # a side check: never let it stop the audit
        return [f"- {FILE_ONLY_SECTION.lower()}: not checked ({str(e)[:100]})"]
    if res is None:
        return []
    keep[n] = dict(res, count=len(res["rows"]), rows=res["rows"][:FILE_ONLY_ROWS_MAX])
    return file_only_audit_lines(n, res)


def file_only_flagged(model):
    """{(library, item id): [rows]} from the last audit's file-only-penalty.json; {} when there is none"""
    try:
        with open(state_path(model, FILE_ONLY_FILE)) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for n, v in ((d.get("instances") or {}).items() if isinstance(d, dict) and
                 isinstance(d.get("instances"), dict) else ()):
        for r in (v.get("rows") or []) if isinstance(v, dict) and isinstance(v.get("rows"), list) else []:
            if isinstance(r, dict) and _cf_int(r.get("item")):
                out.setdefault((n, r["item"]), []).append(r)
    return out


def file_only_preview_tag(flagged, r):
    """sweep --preview's words for a target the last audit flagged (it changes nothing: the target stays)"""
    rows = flagged.get((r.get("instance"), r.get("id"))) if flagged else None
    if not rows:
        return ""
    return (f" [scored down by {file_only_formats_words(rows[0])}, which only a stored file carries: a search can't "
            "fix it (audit)]")


# 1.0.10: sweep.skip_file_only (off unless the owner sets it). On, the x264 and cf_score lanes skip a title the last
# audit flagged: a new copy would carry the same file-only penalty and the search would loop. It reads
# file-only-penalty.json only (no /parse). A missing or unreadable list skips nothing (the sweep searches as before:
# this setting only ever searches less), and says so. Off, nothing is skipped for it from the next run.
FILE_ONLY_SKIP_LANES = ("x264", "cf_score")
FILE_ONLY_STALE_DAYS = 7


def file_only_skip_list(model, sw, now_ts=None):
    """the titles sweep.skip_file_only skips, from the last audit's file-only-penalty.json. -> None when the setting
    is off; else {"keys": {(library, item id, season): [rows]}, "at": local datetime or None, "age_days": float or
    None, "capped": [(library, rows kept, files found)], "unchecked": {library: files}, "error": words or ""}"""
    if not (isinstance(sw, dict) and sw.get("skip_file_only") is True):
        return None
    out = {"keys": {}, "at": None, "age_days": None, "capped": [], "unchecked": {}, "error": ""}
    try:
        with open(state_path(model, FILE_ONLY_FILE)) as fh:
            d = json.load(fh)
    except FileNotFoundError:
        out["error"] = f"there is no file-only list yet ({FILE_ONLY_FILE}: audit writes it)"
        return out
    except (OSError, ValueError) as e:
        out["error"] = f"the file-only list ({FILE_ONLY_FILE}) can't be read ({type(e).__name__})"
        return out
    if not (isinstance(d, dict) and isinstance(d.get("instances"), dict)):
        out["error"] = f"the file-only list ({FILE_ONLY_FILE}) isn't in the shape audit writes"
        return out
    try:
        at = datetime.datetime.fromisoformat(str(d.get("at") or "").replace("Z", "+00:00"))
        if at.tzinfo is not None:
            at = at.astimezone().replace(tzinfo=None)
    except ValueError:
        at = None
    if at is not None:
        out["at"] = at
        ref = datetime.datetime.fromtimestamp(now_ts) if now_ts else now()
        out["age_days"] = max(0.0, (ref - at).total_seconds() / 86400)
    for n, v in d["instances"].items():
        if not isinstance(v, dict):
            continue
        rows = [r for r in v.get("rows") or [] if isinstance(r, dict) and _cf_int(r.get("item"))] \
            if isinstance(v.get("rows"), list) else []
        for r in rows:
            sn = r.get("season")
            out["keys"].setdefault((n, r["item"], sn if _cf_int(sn) else ""), []).append(r)
        found = v.get("count")
        if _cf_int(found) and found > len(rows):
            out["capped"].append((n, len(rows), found))
        if _cf_int(v.get("unchecked")) and v["unchecked"] > 0:
            out["unchecked"][n] = v["unchecked"]
    return out


def file_only_skip_words(fo, r):
    """why sweep.skip_file_only skips this target, or "" (another lane, a title the list doesn't name, the setting
    off or its list missing)"""
    if not fo or fo.get("error") or r.get("lane") not in FILE_ONLY_SKIP_LANES:
        return ""
    sn = r.get("season")
    rows = fo["keys"].get((r.get("instance"), r.get("id"), sn if _cf_int(sn) else ""))
    if not rows:
        return ""
    return (f"a search can't fix it: scored down by {file_only_formats_words(rows[0])}, which only a stored file "
            "carries, and a new copy would carry it too (sweep.skip_file_only)")


def file_only_skip_lines(fo, skipped=None):
    """the sweep's lines about sweep.skip_file_only: the list's age (plainly when it is over FILE_ONLY_STALE_DAYS),
    how many titles it skips, a library whose list hit FILE_ONLY_ROWS_MAX, and a missing list. [] when it is off"""
    if fo is None:
        return []
    if fo.get("error"):
        return [f"  sweep.skip_file_only is on, but {fo['error']}: nothing is skipped for it, titles are searched as "
                "before"]
    age = fo.get("age_days")
    when = (f"from {fo['at']:%Y-%m-%d %H:%M}, " + ("under a day old" if age < 1 else
                                                   f"{int(age)} day{'s' if int(age) != 1 else ''} old")
            if fo.get("at") is not None else "of unknown age")
    n = len(skipped) if skipped is not None else len(fo["keys"])
    out = [f"  sweep.skip_file_only: the last audit's file-only list is {when}; {n} title(s) it flags are skipped in "
           "the x264 and cf_score lanes"]
    if age is None or age > FILE_ONLY_STALE_DAYS:
        old = f"more than {FILE_ONLY_STALE_DAYS} days old" if age is not None else "undated"
        out.append(f"  that list is {old}: run audit for a fresh one (a title fixed since is still skipped, one "
                   "flagged since is not)")
    for lib, kept, found in fo.get("capped") or []:
        out.append(f"  {lib}: the audit found {found} flagged files but the list keeps {kept}, so some flagged titles "
                   "may not be skipped")
    for lib, k in sorted((fo.get("unchecked") or {}).items()):
        out.append(f"  {lib}: {k} file(s) were not checked in that audit, so they can't be skipped")
    return out


# 1.0.10: pack first. On Sonarr a season whose flagged files are some, not all, of the files that make it an x264 or
# cf_score target isn't skipped whole: the sweep looks for a season pack first (GET /release for that season, read
# only, one interactive search) and grabs the best approved one (POST /release, sweep_pack_grab, its own gate in the
# client); with none, it sends one EpisodeSearch with only the unflagged episodes. Never a SeasonSearch for such a
# season: Sonarr falls back to searching each episode inside a season search and would take the flagged one again.
# A season it can't map to episodes is skipped whole (the safe side: it only ever searches less).
PACK_FIRST_WORDS = "pack-first: checks for a season pack when it runs"


class PackFirstHeld(Exception):
    """a pack-first season held before anything was sent (the re-check said no): nothing counted, tried next run"""


def file_only_season_split(fo, r):
    """how sweep.skip_file_only treats a Sonarr season the list names. -> None (not a case for it: the setting off or
    its list missing, another lane, Radarr, a season the list doesn't name); {"kind": "all"} (every file that makes it
    a target is flagged: skipped as before); {"kind": "unmapped", "why": words} (skipped whole); or {"kind": "partial",
    "files": [unflagged file ids that make it a target], "flagged": [flagged file ids]}"""
    if not fo or fo.get("error") or r.get("lane") not in FILE_ONLY_SKIP_LANES or r.get("app") != "sonarr" or \
            not _cf_int(r.get("season")):
        return None
    rows = fo["keys"].get((r.get("instance"), r.get("id"), r["season"]))
    if not rows:
        return None
    need, have = r.get("files"), r.get("season_files")
    if not (isinstance(need, list) and need and isinstance(have, list)):
        return {"kind": "unmapped", "why": "the sweep can't tell which of its files need the upgrade"}
    flagged = {x.get("file_id") for x in rows}
    if not all(_cf_int(x) for x in flagged):
        return {"kind": "unmapped", "why": "the audit's list doesn't name the flagged file"}
    if flagged - set(have):
        return {"kind": "unmapped", "why": "a flagged file is no longer in the season (run audit for a fresh list)"}
    rest = sorted(set(need) - flagged)
    if not rest:
        return {"kind": "all"}
    return {"kind": "partial", "files": rest, "flagged": sorted(flagged)}


def pack_first_episodes(cli, n, series_id, season, file_ids, cache=None):
    """the monitored episodes of these files of library n (GET /episode?seriesId=, read only, one read per series
    when cache is given). -> {"episodes": [ids], "numbers": [episode numbers]}, or words why they can't be told"""
    if cli is None:
        return "the library isn't connected"
    key = (n, series_id)
    if cache is None or key not in cache:
        try:
            eps = cli.get(f"/episode?seriesId={int(series_id)}")
        except Abort:
            raise
        except Exception as e:                          # noqa: BLE001  a failed read: the safe side, skip it
            eps = f"its episodes can't be read ({type(e).__name__})"
        if cache is not None:
            cache[key] = eps
    else:
        eps = cache[key]
    if isinstance(eps, str):
        return eps
    if not isinstance(eps, list):
        return "its episodes can't be read"
    want = set(file_ids)
    got = sorted(((e.get("episodeNumber") if _cf_int(e.get("episodeNumber")) else 0, e["id"]) for e in eps
                  if isinstance(e, dict) and _cf_int(e.get("id")) and e.get("seasonNumber") == season and
                  e.get("episodeFileId") in want and e.get("monitored") is not False))
    if not got:
        return "none of its unflagged files has a monitored episode"
    return {"episodes": [i for _, i in got], "numbers": [nb for nb, _ in got]}


def file_only_apply(fo, r, cli, cache=None):
    """sweep.skip_file_only for one row (sweep_plan and why-not): -> the skip words ("" when it is searched). A Sonarr
    season with some flagged files gets r["pack_first"] = {"files", "flagged", "episodes", "numbers"} instead of a
    skip; one it can't map to episodes is skipped whole, and the words say why"""
    sp = file_only_season_split(fo, r)
    if sp is None or sp["kind"] == "all":
        return file_only_skip_words(fo, r)
    if sp["kind"] == "unmapped":
        return file_only_skip_words(fo, r) + f"; the whole season is skipped: {sp['why']}"
    eps = pack_first_episodes(cli, r.get("instance"), r["id"], r["season"], sp["files"], cache)
    if isinstance(eps, str):
        return file_only_skip_words(fo, r) + f"; the whole season is skipped: {eps}"
    r["pack_first"] = {"files": sp["files"], "flagged": sp["flagged"], **eps}
    return ""


def pack_first_words(r):
    """the preview's and why-not's line for a pack-first season"""
    pf = r.get("pack_first") or {}
    eps = ", ".join(f"E{x:02d}" for x in pf.get("numbers") or [])
    k = len(pf.get("flagged") or [])
    return (f"{PACK_FIRST_WORDS}; with none, searches only episode(s) {eps} ({k} flagged file(s) left out, never a "
            "season search)")


def pack_first_recheck(model, cli, r):
    """"" or why a pack-first send waits, read again right before it: sweep.skip_file_only still on in the config
    file, the audit's list still flags the same files, and the season's files still the ones planned"""
    try:
        with open(model.config_path, encoding="utf-8") as fh:
            c = json.load(fh)
    except (AttributeError, OSError, ValueError):
        return "the config can't be read again"
    sw = c.get("sweep") if isinstance(c, dict) else None
    if not (isinstance(sw, dict) and sw.get("skip_file_only") is True):
        return "sweep.skip_file_only is no longer on"
    sp = file_only_season_split(file_only_skip_list(model, sw), r)
    pf = r.get("pack_first") or {}
    if not sp or sp.get("kind") != "partial" or sp["files"] != pf.get("files") or sp["flagged"] != pf.get("flagged"):
        return "the audit's file-only list changed since the plan"
    try:
        files = cli.get(f"/episodefile?seriesId={int(r['id'])}") or []
    except Abort:
        raise
    except Exception as e:                              # noqa: BLE001
        return f"the season's files can't be read again ({type(e).__name__})"
    now_ids = sorted(f["id"] for f in files if isinstance(f, dict) and f.get("seasonNumber") == r["season"] and
                     _cf_int(f.get("id")))
    if now_ids != sorted(r.get("season_files") or []):
        return "the season's files changed since the plan"
    return ""


def sweep_pack_grab(cli, r, x):
    """grab one season pack the sweep's pack-first search picked: POST /release {guid, indexerId}, journaled first
    (attempt, then ok / error / unknown) with ids and names only (never the guid: it can carry an indexer key; a short
    hash of it instead), through the client's own gate (Client._pack_grab_write) bound to this one body"""
    body = {"guid": x["guid"], "indexerId": x["indexerId"]}
    journal = getattr(cli, "journal", None)
    if journal is None:
        raise Abort("the sweep's pack grab is journaled before it is sent, and this client has no journal")
    sc = x.get("customFormatScore")
    slim = {"seriesId": r["id"], "season": r["season"], "series": str(r.get("title") or "")[:60],
            "release": str(x.get("title") or "")[:120], "indexerId": x["indexerId"],
            "score": sc if _cf_int(sc) else None,
            "guid_sha": hashlib.sha256(x["guid"].encode("utf-8", "replace")).hexdigest()[:16]}
    cli.pack_grab = dict(body)
    try:
        return journaled_write(cli, journal, r["instance"], "POST", "/release", body, slim=slim, kind="pack-first")
    finally:
        cli.pack_grab = None


def search_pack_first(model, cli, r, near, recheck):
    """a pack-first season (r["pack_first"]): the arr's interactive search for the season (read only), the best
    approved full-season pack (at decisions.sweep_min_tier or better, when set) grabbed; else one EpisodeSearch with
    only the unflagged episodes, also with sweep_min_tier set (the owner's call, 1.0.10: the episodes aren't held for
    a pack; Sonarr may then grab an episode below the minimum tier). Never a SeasonSearch. -> (note, grabbed title or None, pending). Raises PackFirstHeld when the re-check says no before
    anything was sent."""
    pf = r["pack_first"]
    lm = library_model(model, r.get("instance"))
    min_tier = lm.dec.get("sweep_min_tier")
    rank_min = lm.d["x265_tiers"][min_tier]["rank"] if min_tier else None
    why = recheck()
    if why:
        raise PackFirstHeld(why)
    allr = release_search(cli, f"/release?seriesId={r['id']}&seasonNumber={r['season']}", r)
    if near is not None and rank_min is not None:
        note_near_misses(near, target_key(r), allr, lm, rank_min)
    # "approved", as search_min_tier: a release with only temporary rejections is not grabbed over the arr's wait
    packs = [x for x in allr if isinstance(x, dict) and x.get("approved") is True and x.get("fullSeason") is True
             and x.get("seasonNumber", r["season"]) == r["season"] and isinstance(x.get("guid"), str)
             and 0 < len(x["guid"]) <= SAFE_GUID_MAX and _plain_int(x.get("indexerId"))]
    packs.sort(key=lambda x: (-(x.get("customFormatScore") or 0), x.get("releaseWeight", 10 ** 9)))
    pick = next((x for x in packs if rank_min is None or release_rank(lm, x.get("title") or "") >= rank_min), None)
    if pick is not None and r.get("came_from") and str(pick.get("title")).strip().casefold() == r["came_from"]:
        r["same"] = True                                # 1.3.0: the best pack is what it has: no lower one, no single episodes
        return "pack-first: nothing grabbed, the best season pack is the one its files came from", None, False
    if pick is not None:
        why = recheck()
        if why:
            return f"pack-first: a season pack was found but not grabbed ({why})", None, False
        sweep_pack_grab(cli, r, pick)
        return f"grabbed season pack {pick.get('title')}", pick.get("title"), False
    why = recheck()
    if why:
        return f"pack-first: no season pack; the episode search wasn't sent ({why})", None, False
    first, r["asked"] = r.get("asked"), None
    try:
        note_command(send_search(
            lambda: cli.post("/command", {"name": "EpisodeSearch", "episodeIds": list(pf["episodes"])}), r), r)
    finally:                                            # counted on its own; the interactive search counts either way
        r["pack_first_episodes_sent"], r["asked"] = bool(r.get("asked")), first or r.get("asked")
    at = " at the minimum rank" if rank_min is not None else ""
    return f"pack-first: no season pack{at}; searched {len(pf['episodes'])} unflagged episode(s)", None, True


def pack_first_searches(model, r):
    """the searches a target can cost against the sweep's caps: a pack-first season one for the interactive
    search and one for each episode of the episode search when no pack is found (Sonarr runs them one by one),
    sweep_min_tier or not; 1 for any other target"""
    return 1 + max(1, len(r["pack_first"].get("episodes") or [])) if r.get("pack_first") else 1


def release_over_file(prof, new, old, propers):
    """1.2.5: does a release count as an upgrade over a file, by quality and score only? The app's own order
    (UpgradableSpecification and the specifications that use it, the same in Radarr and Sonarr): what the profile refuses,
    Upgrades Allowed, the goal, quality, proper or repack, score. new, old: _explain_side's; old None: no file. propers: a function that gives the app's propers setting ("" when it can't be read),
    asked only when it decides. -> (True, False or None for can't tell, why)"""
    allowed, cut = profile_quality_ranks(prof)
    place = profile_quality_ranks(dict(prof, items=[dict(i, allowed=True) if isinstance(i, dict) else i
                                                    for i in prof.get("items") or []]))[0]
    least, until = (prof.get(k) if _cf_int(prof.get(k)) else None for k in ("minFormatScore", "cutoffFormatScore"))
    if not _cf_int(new["score"]) or new["quality"] not in place:
        return None, "release"
    if new["quality"] not in allowed:
        return False, "not allowed"
    if new["score"] < (least or 0):
        return False, "minimum"
    if old is None:
        return True, "no file"
    if not _cf_int(old["score"]) or old["quality"] not in place:
        return None, "file"
    if cut is None or until is None:
        return None, "profile"
    better = place[new["quality"]] - place[old["quality"]]
    newer = (new["revision"] > old["revision"]) - (new["revision"] < old["revision"])
    fixed = newer > 0 and new["quality"] == old["quality"]
    how = propers() if fixed else ""
    if fixed and not how:
        return None, "propers"
    if how and how != "doNotPrefer":           # a newer proper or repack of the very same quality
        # every search lets a plain proper through; what the app does by itself (its setting, the file's age) is explain_stops'
        if new["repack"]:
            if how == "doNotUpgrade":
                return False, "repack off"
            if not new["group"] or new["group"].lower() != old["group"].lower():
                return False, "repack"
        if new.get("anime") and (not new["group"] or new["group"] != old["group"]):
            return False, "anime"                        # AnimeVersionUpgradeSpecification (Sonarr, a series of the type Anime)
        return True, "propers off" if how == "doNotUpgrade" else "proper"
    if prof.get("upgradeAllowed") is False:
        return False, "off"
    under = place[old["quality"]] < cut
    if not under and not fixed and old["score"] >= until:
        return False, "goal"
    if better > 0 and under:
        return True, "quality"
    if better < 0:
        return False, "quality"
    if newer:
        how = propers()
        if not how:
            return None, "propers"
        if how != "doNotPrefer":
            return newer > 0, "proper"
    if better > 0:
        return False, "quality goal"
    if new["score"] <= old["score"]:
        return False, "score"
    if old["score"] >= until:
        return False, "score goal"
    return (True, "score") if new["score"] >= old["score"] + profile_upgrade_step(prof) else (False, "step")


def _explain_side(quality, score, group):
    """a release's or a file's quality, revision (real, version), score and group, as release_over_file compares them"""
    q = quality if isinstance(quality, dict) else {}
    one, rev = (q.get(k) if isinstance(q.get(k), dict) else {} for k in ("quality", "revision"))
    real, version = rev.get("real"), rev.get("version")
    return {"quality": one.get("id"), "name": str(one.get("name") or ""), "score": score,
            "revision": (real if _cf_int(real) else 0, version if _cf_int(version) else 1), "repack": bool(rev.get("isRepack")),
            "group": str(group or "")}


def _explain_part(s, app, title, info, size):
    """does one condition of a format hold for a release, by what the app's /parse answer says of it (info): True, False,
    or None when that can't be told here (an indexer flag, a pattern Python can't read). 1.2.10 (120): a language by the
    app's own list for the matched title (info "match_languages", its original "match_original"), by id"""
    impl, v = s.get("implementation"), sval(s)
    q = info.get("quality") if isinstance(info.get("quality"), dict) else {}
    q = q.get("quality") if isinstance(q.get("quality"), dict) else {}
    ctx = {"title": title, "group": info.get("releaseGroup") or "", "size_gib": size, "resolution": q.get("resolution")}
    if impl in ("ReleaseTitleSpecification", "ReleaseGroupSpecification"):
        known = isinstance(v, str) and not regex_unreadable([s])
    elif impl == "SourceSpecification":
        src = str(q.get("source") or "").lower()
        ctx["source"] = {"web": "webdl", "blurayraw": "bluray"}.get(src, src)
        ctx["modifier"] = 5 if src == "blurayraw" else 0
        # one of the sources the evaluator names on either side is enough: two others could be the same one
        known = bool(src) and (ctx["source"] in SRC_NAME[app].values() or v in SRC_NAME[app])
    elif impl == "ResolutionSpecification":
        known = _cf_int(ctx["resolution"])
    elif impl == "QualityModifierSpecification":
        ctx["modifier"] = {"none": 0, "regional": 1, "screener": 2, "rawhd": 3, "brdisk": 4, "remux": 5}.get(
            str(q.get("modifier") or "").lower())
        known = ctx["modifier"] is not None
    elif impl == "ReleaseTypeSpecification":
        ctx["release_type"] = {"singleepisode": 1, "multiepisode": 2, "seasonpack": 3}.get(str(info.get("releaseType") or "").lower())
        known = ctx["release_type"] is not None
    elif impl == "LanguageSpecification":
        langs, own = info.get("match_languages"), info.get("match_original")
        ids = [x.get("id") if isinstance(x, dict) else None for x in (langs if isinstance(langs, list) else [])]
        own = own.get("id") if isinstance(own, dict) else None
        ctx["languages"], ctx["original"] = [LANG_IDS.get(x, str(x)) for x in ids], LANG_IDS.get(own, str(own))
        # 0 is the app's "Unknown": an original like that says nothing
        known = _cf_int(v) and bool(ids) and all(_cf_int(x) for x in ids) and (v != -2 or _cf_int(own) and own != 0)
    else:
        known = impl == "SizeSpecification"
    return spec_matches(s, ctx, app) if known else None


def _explain_holds(specs, app, title, info, size=0):
    """cf_matches's rule over _explain_part: True, False or None for can't tell"""
    kinds = collections.defaultdict(list)
    for s in specs:
        kinds[s.get("implementation")].append((bool(s.get("required")), _explain_part(s, app, title, info, size)))
    out = True
    for got in kinds.values():
        if any(need and ok is False for need, ok in got) or all(ok is False for _n, ok in got):
            return False
        if any(need and ok is None for need, ok in got) or not any(ok for _n, ok in got):
            out = None
    return out


def explain_size_span(cli, app, prof, live, info, title):
    """1.2.5: /parse scores a name as if the release had no size. -> (lowest, highest) score it can have once its size is
    known, by the app's own formats that ask for a size and have points in this profile; None when the formats can't be
    read. A format whose other conditions can't be told here counts both ways"""
    base = live["customFormatScore"]
    points = {f.get("name"): f["score"] for f in prof.get("formatItems") or []
              if isinstance(f, dict) and _cf_int(f.get("score")) and f["score"]}
    if not points:
        return base, base
    try:
        cfs = cli.get("/customformat")
    except Exception:                                    # noqa: BLE001  only an Explain line
        cfs = None
    if not isinstance(cfs, list):
        return None
    if app == "radarr":
        title = str(info.get("simpleReleaseTitle") or radarr_release_title(str(live.get("title") or title)))
    else:
        title = str(info.get("releaseTitle") or live.get("title") or title)
    had = {c.get("name") for c in live.get("customFormats") or [] if isinstance(c, dict)}
    # the top-level list is the one it scored with; the one in the parsed info is from before the app's own corrections
    who = live.get("movie" if app == "radarr" else "series")
    info = dict(info, match_languages=live.get("languages"), match_original=who.get("originalLanguage") if isinstance(who, dict) else None)
    sized, edges = [], {0}
    for c in cfs:
        pts = points.get(c.get("name")) if isinstance(c, dict) else None
        specs = [s for s in (c.get("specifications") or [] if pts else []) if isinstance(s, dict)]
        size = [s for s in specs if s.get("implementation") == "SizeSpecification"]
        if not size:
            continue
        if c["name"] in had:
            base, rest = base - pts, True                # it holds without a size (a "not" condition): so does the rest
        elif _explain_holds(size, app, title, info):
            rest = False                                 # the size of nothing fits it, so the app left it out for the rest
        else:
            rest = _explain_holds([s for s in specs if s not in size], app, title, info)
        if rest is not False:
            sized.append((pts, size, rest))
            edges.update(x for s in size for x in (fval(s, "min"), fval(s, "max"))
                         if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0)
    edges = sorted(edges)
    low, high = [], []
    for size in [(a + b) / 2 for a, b in zip(edges, edges[1:])] + [edges[-1] + 1]:       # one size of every stretch
        fit = [(pts, rest) for pts, spec, rest in sized if _explain_holds(spec, app, title, info, size)]
        low.append(base + sum(p for p, sure in fit if sure or p < 0))
        high.append(base + sum(p for p, sure in fit if sure or p > 0))
    return min(low), max(high)


def _explain_size_words(prof, new, old):
    """why the answer hangs on the release's size: new has "span" (explain_size_span)"""
    lo, hi = new["span"]
    can = (f"its size can bring that up to {hi:,}" if lo == new["score"] else
           f"its size can take that down to {lo:,}" if hi == new["score"] else f"with its size that can be {lo:,} to {hi:,}")
    least = prof.get("minFormatScore") or 0
    than = [f"your file scores {old['score']:,}"] if new["by_file"] else []
    than += [f"this profile's minimum is {least:,}"] if lo < least <= hi else []
    than = " and ".join(than)
    return f"Can't tell without the release's size: by its name it scores {new['score']:,}, and {can}. {than[:1].upper()}{than[1:]}."


def _explain_file_words(who, prof, new, old, up, why):
    """release_over_file's answer in one or two sentences"""
    if why == "size":
        return _explain_size_words(prof, new, old)
    if why == "formats":
        return (f"Can't tell: {who}'s custom formats couldn't be read, and points for the release's size could change the "
                "answer.")
    nq, oq = new["name"] or "another quality", (old or {}).get("name") or "another quality"
    if up is None:
        return "Can't tell: " + {
            "release": f"{who} didn't give this release's quality and score.",
            "file": f"{who} didn't give the file's quality and score.",
            "profile": f"{who} didn't give the profile's goal.",
            "propers": f"{who}'s setting for propers and repacks couldn't be read."}[why]
    if why == "not allowed":
        return f"This is {nq}, which the profile doesn't allow, so {who} refuses it."
    if why == "minimum":
        return f"It scores {new['score']:,}, under this profile's minimum ({prof.get('minFormatScore') or 0:,}), so {who} refuses it."
    if why == "no file":
        return "You have no file for this yet."
    if why == "off":
        return "Upgrades Allowed is off in this profile, so your file stays."
    if why == "goal":
        return "Your file is already at the profile's goal, so nothing replaces it by itself."
    if why == "score goal":
        return (f"Your file scores {old['score']:,}, and this profile's goal is {prof['cutoffFormatScore']:,}: only a better "
                "quality replaces it by itself.")
    if why == "quality goal":
        return f"Your file ({oq}) already has the quality this profile stops at: {nq} isn't an upgrade."
    if why == "quality":
        so = "counts as" if up else "isn't"
        return f"Your file is {oq}, this is {nq}: it {so} an upgrade. The better quality counts first, whatever the scores."
    if why in ("proper", "propers off"):
        if not up:
            return "Your file is the newer proper or repack: this isn't an upgrade."
        return "This is a newer proper or repack of what you have, so it counts as an upgrade, whatever the scores."
    if why == "repack off":
        return f"This is a newer repack of what you have, but {who} is set not to upgrade to those, in a search neither."
    if why == "anime":
        return (f"This is a newer version from {new['group'] or 'an unknown group'}, your file is from {old['group'] or 'an unknown group'}: "
                "for an anime series Sonarr takes one only from the same group.")
    if why == "repack":
        return (f"This is a repack from {new['group'] or 'an unknown group'}, your file is from {old['group'] or 'an unknown group'}: "
                f"{who} takes a repack only from the same group.")
    if why == "step":
        return (f"Your file scores {old['score']:,}, this one {new['score']:,}: less than the profile's smallest step "
                f"({profile_upgrade_step(prof):,}) apart, so it isn't an upgrade.")
    if up:
        return f"Your file scores {old['score']:,}. This release scores {new['score']:,}, so it counts as an upgrade."
    if old["score"] == new["score"]:
        return f"Your file and this release both score {old['score']:,}: it isn't an upgrade."
    return f"Your file scores {old['score']:,}, this one {new['score']:,}: it isn't an upgrade."


def explain_stops(cli, app, live, propers=(), prof=None, title=""):
    """1.3.0 (C5): what keeps the app from taking a release that its quality and score would let in, by what was read
    already -> [(kind, why, a sentence)]. kind: "no" (the app refuses it, whatever the scores), "self" (not by itself) or
    "maybe" (that hangs on something not read here). propers: for each file that a newer proper of the same quality would
    replace (why, when the file was added)"""
    info = live.get("parsedMovieInfo") or live.get("parsedEpisodeInfo") or {}
    who, it = app.capitalize(), live.get("movie") or live.get("series") or {}
    eps = [e for e in live.get("episodes") or [] if isinstance(e, dict)] if app == "sonarr" else []
    out, off = [], sum(1 for e in eps if e.get("monitored") is False)
    # MultiSeasonSpecification, SplitEpisodeSpecification, FullSeasonSpecification
    if info.get("isMultiSeason") is True:
        out.append(("no", "several seasons", "This pack holds several seasons, and Sonarr refuses those."))
    if info.get("isSplitEpisode") is True:
        out.append(("no", "part of an episode", "This is only a part of an episode, and Sonarr refuses those."))
    # Radarr's LanguageSpecification. Said only when every language was read (0: Radarr's "Unknown"); for a MULTi name an indexer's
    # own setting can add languages that /parse doesn't know
    def lang(x):
        return (x["id"], str(x.get("name") or "another language")) if isinstance(x, dict) and _cf_int(x.get("id")) else (0, "")
    want, got = lang((prof or {}).get("language")), [lang(x) for x in live.get("languages") or []] if app == "radarr" else []
    own = want[0] == -2
    want = lang(it.get("originalLanguage")) if own else want
    if want[0] > 0 and got and all(i > 0 for i, _n in got) and want[0] not in [i for i, _n in got] and not re.search(
            r"\bmulti\b", title, re.I):
        out.append(("no", "language", f"By its name this release is in {' and '.join(n for _i, n in got)}, and this profile wants {want[1]}"
                    f"{', the original language of the movie' if own else ''}, so Radarr refuses it."))
    late = sum(1 for e in eps if _explain_not_aired(e.get("airDateUtc"))) if info.get("fullSeason") else 0
    if late:
        what = f"{late} of the {len(eps)} episodes in this season pack {'has' if late == 1 else 'have'} not aired yet or {'has' if late == 1 else 'have'} no date"
        out.append(("no", "not aired", f"{what}, so Sonarr refuses the pack.") if _sonarr_4(cli) else
                   ("maybe", "not aired", f"{what}: Sonarr refuses such a pack, unless (from version 5) a release profile of yours allows it."))
    # MonitoredMovieSpecification, MonitoredEpisodeSpecification: one episode that isn't is enough for the whole release
    if it.get("monitored") is False or off:
        what = (f"This {'movie' if app == 'radarr' else 'series'} isn't" if it.get("monitored") is False else
                "This episode isn't" if len(eps) == 1 else f"{off} of its {len(eps)} episodes {'is not' if off == 1 else 'are not'}")
        out.append(("self", "monitored", f"{what} monitored, so {who} won't take it by itself."))
    # ProperSpecification: a search takes a plain proper; from the indexers' new releases it needs the setting and a file no older than 7 days
    if any(why == "propers off" for why, _at in propers):
        out.append(("self", "propers off", f"{who} is set not to upgrade to propers by itself, but a search can still take it."))
    elif propers:
        try:
            days = int((time.time() - min(datetime.datetime.fromisoformat(at).timestamp() for _why, at in propers)) // 86400)
        except (TypeError, ValueError):
            days = None
        if days is None:
            out.append(("maybe", "old file?", f"{who} takes a proper by itself only for a file added in the last 7 days, and it didn't say "
                        "when yours was. A search can still take it."))
        elif days >= 7:                                  # the app counts from its own midnight: on the eighth day it can go either way
            out.append(("self" if days > 7 else "maybe", "old file", f"{who} takes a proper by itself only for a file added in the last 7 "
                        f"days (yours: {days} days ago). A search can still take it."))
    return out


def _sonarr_4(cli):
    """is this Sonarr known to be older than 5? Not when its version isn't known"""
    ver = str(getattr(cli, "version", None) or "")
    return ver[:1].isdigit() and not sonarr_5(ver)


def _explain_not_aired(at):
    """does Sonarr count an episode with this airDateUtc as not aired yet: over 24 hours ahead, or none (it leaves an empty one
    out of its answer)? A date that can't be read says nothing"""
    try:
        return not at or datetime.datetime.fromisoformat(at).timestamp() > time.time() + 86400
    except (TypeError, ValueError):
        return False


def explain_other_episodes(cli, live):
    """1.3.0 (C5-1): the episodes that the files this release would replace hold and the release doesn't, as ["S01E02", ...];
    None when that can't be told. Sonarr refuses such a release (SameEpisodesSpecification). One GET"""
    eps = [e for e in live.get("episodes") or [] if isinstance(e, dict)]
    ids = {e["episodeFileId"] for e in eps if _cf_int(e.get("episodeFileId")) and e["episodeFileId"] > 0}
    show, seasons = (live.get("series") or {}).get("id"), {e.get("seasonNumber") for e in eps}
    if not ids:
        return []
    if len(ids) > 1 and (len(seasons) > 1 or not all(_cf_int(s) for s in seasons)):
        return None                                      # a file holds episodes of one season, and one read covers one season
    try:
        rows = cli.get(f"/episode?episodeFileId={min(ids)}" if len(ids) == 1 else
                       f"/episode?seriesId={show}&seasonNumber={min(seasons)}")
        held = {e["id"]: e for e in rows if e["seriesId"] == show and e.get("episodeFileId") in ids}
    except Exception:                                    # noqa: BLE001  only an Explain line
        return None
    mine = {e.get("id"): e for e in eps}
    if any(e.get("episodeFileId") in ids and i not in held for i, e in mine.items()):
        return None                                      # it doesn't even name the release's own: not an answer to go by
    return [f"S{_int0(e.get('seasonNumber')):02}E{_int0(e.get('episodeNumber')):02}" for e in sorted(
        held.values(), key=lambda e: (_int0(e.get("seasonNumber")), _int0(e.get("episodeNumber")))) if e["id"] not in mine]


def explain_file(cli, app, live, title=""):
    """1.2.5 (F9-7): would this release replace the file you have, by itself? live: the /parse answer that names the title. Reads its
    file(s) and the profiles, and the propers setting and the formats (for points by size) only when they decide. -> {"upgrade": True, False or None, "why",
    "words", "read_at"}, for several episodes {"episodes", "upgrades", "missing"}, and "stops" (explain_stops: why each)"""
    who, it = app.capitalize(), live.get("movie") or live.get("series") or {}
    info = live.get("parsedMovieInfo") or live.get("parsedEpisodeInfo") or {}
    out = {"read_at": int(time.time())}
    held, spans = [], []

    def cant(words):
        return dict(out, upgrade=None, why="unread", words=f"Can't tell: {words}")

    def propers():
        if not held:
            try:
                mm = cli.get("/config/mediamanagement")
                held.append(str(mm.get("downloadPropersAndRepacks") or "") if isinstance(mm, dict) else "")
            except Exception:                            # noqa: BLE001  only an Explain line
                held.append("")
        return held[0]

    prof = next((p for p in _explain_profiles(cli) if p.get("id") == it.get("qualityProfileId")), None)
    if prof is None:
        return cant(f"{who} didn't give the title's quality profile.")
    new = _explain_side(info.get("quality"), live.get("customFormatScore"), info.get("releaseGroup"))
    new["anime"] = app == "sonarr" and str(it.get("seriesType") or "").lower() == "anime"
    if app == "radarr":
        eps, path = [None], f"/moviefile?movieId={it.get('id')}"
    else:
        eps = [e.get("episodeFileId") or 0 for e in live.get("episodes") or [] if isinstance(e, dict)]
        ids = sorted({i for i in eps if _cf_int(i) and i > 0})
        if not eps:
            return cant("Sonarr didn't say which episodes this is.")
        path = "/episodefile?" + "&".join(f"episodeFileIds={i}" for i in ids) if ids else ""
    try:
        files = cli.get(path) if path else []
    except Exception:                                    # noqa: BLE001  the rest of the answer stays
        files = None
    if not isinstance(files, list):
        return cant(f"{who} didn't give the file.")
    files = {f.get("id"): f for f in files if isinstance(f, dict)}
    if app == "radarr":
        if not files and it.get("hasFile"):
            return cant("Radarr didn't give the file.")
        eps = [next(iter(files), 0)]

    def answer(old):
        """(new, up, why) for one file: the app's answer for every score the release's size can give it"""
        def at(score, **own):
            return release_over_file(dict(prof, **own), dict(new, score=score), old, propers)
        up, why = at(new["score"])
        if why in ("release", "file", "profile"):
            return new, up, why
        worst, best = at(-10 ** 9), at(10 ** 9)
        if worst[0] is best[0]:                          # no score changes it: never the minimum's doing
            return new, up, best[1] if why == "minimum" else why
        if not spans:
            spans.append(explain_size_span(cli, app, prof, live, info, title))
        if spans[0] is None:
            return new, None, "formats"
        lo, hi = min(spans[0][0], new["score"]), max(spans[0][1], new["score"])
        if at(lo)[0] is at(hi)[0]:
            return new, up, why
        by_file = old is not None and at(lo, minFormatScore=lo)[0] is not at(hi, minFormatScore=lo)[0]
        return dict(new, span=(lo, hi), by_file=by_file), None, "size"
    def done(up, why, words):
        """the answer by quality and score, and what stops the app all the same (explain_stops): said only for a yes or
        an open answer"""
        stops = explain_stops(cli, app, live, fixes, prof, title) if up is not False else []
        if up and app == "sonarr" and not info.get("fullSeason") and not any(k == "no" for k, _y, _w in stops):
            more = explain_other_episodes(cli, live)     # the one read more, only when the answer would be yes
            if more:
                stops.append(("no", "more episodes", f"Your file also holds {', '.join(more[:3])}{' and more' if len(more) > 3 else ''}, "
                              "so Sonarr refuses a release without it."))
            elif more is None:
                stops.append(("maybe", "more episodes?", "Can't tell if your file holds other episodes too: then Sonarr refuses this."))
        no = next((s for s in stops if s[0] == "no"), None)
        if no:                                           # said first, and alone: no score changes it
            also = " By quality and score alone it would count as an upgrade." if up and why != "no file" else ""
            return dict(out, upgrade=False, why=no[1], words=no[2] + also, stops=[no[1]])
        if not stops:
            return dict(out, upgrade=up, why=why, words=words)
        if up and any(k == "self" for k, _y, _w in stops):
            up = False
        return dict(out, upgrade=up and None, why=why, words=" ".join([words, *(w for _k, _y, w in stops)]),
                    stops=[y for _k, y, _w in stops])
    rows, fixes = [], []
    for i in eps:
        f = files.get(i)
        old = _explain_side(f.get("quality"), f.get("customFormatScore"), f.get("releaseGroup")) if f else None
        # a file Sonarr names but didn't give: nothing is known of it, and that isn't "no file"
        rows.append((old, *(answer(old) if f or not i else (new, None, "file"))))
        if rows[-1][2] and rows[-1][3] in ("proper", "propers off") and old["quality"] == new["quality"]:
            fixes.append((rows[-1][3], f.get("dateAdded")))
    # what the app refuses for the whole release, whatever its other episodes: said once
    whole = ("release", "not allowed", "minimum", "repack off", "repack", "anime", "formats")
    old, new, up, why = next((r for r in rows if r[3] in whole), rows[0])
    if len(rows) == 1 or why in whole:
        return done(up, why, _explain_file_words(who, prof, new, old, up, why))
    ups, unsure, none = (sum(1 for r in rows if t(r)) for t in (
        lambda r: r[2] is True, lambda r: r[2] is None, lambda r: r[3] == "no file"))
    out.update(episodes=len(rows), upgrades=ups, missing=none)
    sized = sum(1 for r in rows if r[3] == "size")
    if sized == len(rows):
        return done(None, "size",
                    f"Can't tell without the release's size: for each of its {sized} episodes the points for size can change the answer.")
    tell = f" Can't tell for {unsure} of them{", as its size is not known" if sized == unsure else ""}." if unsure else ""
    gone = f" You have no file for {none} of those." if none else ""
    if none == len(rows):
        return done(True, "no file", f"You have no file for any of its {none} episodes yet.")
    if ups == len(rows):
        return done(True, "episodes", f"Counts as an upgrade for all {ups} episodes.{gone}")
    if not ups and not unsure:
        return done(False, "episodes", f"It isn't an upgrade for any of its {len(rows)} episodes.")
    four = _sonarr_4(cli)                                # it refuses the pack for one such episode; 5 has a setting for it
    if info.get("fullSeason") and not four:
        return done(None, "episodes", (
            f"Counts as an upgrade for {ups} of {len(rows)} episodes.{gone}{tell} Because of the others Sonarr may refuse the "
            "whole pack: that depends on its version and settings."))
    if ups + unsure == len(rows):
        return done(None, "episodes", f"Counts as an upgrade for {ups} of {len(rows)} episodes.{gone}{tell}")
    return done(False, "episodes", f"Counts as an upgrade for only {ups} of its {len(rows)} episodes, so Sonarr refuses "
                f"{'the whole pack' if info.get('fullSeason') else 'it'}.{tell}")


# explain_stops' plain refusals: no Apply of this tool changes them
EXPLAIN_REFUSED = ("several seasons", "part of an episode", "not aired", "more episodes")
# explain_file's answers that hang on no score: quality, a proper or repack, or no file to compare with
EXPLAIN_NOT_BY_SCORE = ("no file", "not allowed", "off", "quality", "quality goal", "proper", "propers off", "repack off", "repack", "anime")


def explain_waits(b, R, prof, why):
    """1.2.6 (C7-1): can an Apply that waits change explain_file's answer (why)? The saved config's points and goals for this
    title's profile against the ones the app has now. Not a promise that it does: the file's points after it aren't known"""
    if not (left_out_4k(b.cfg, prof) or prof.get("name") in R["delete_profiles"]) and (
            any(fi.get("score") for fi in prof.get("formatItems") or [])
            or scored_by_name(prof.get("name"), b.cfg.get("score_profiles"))):
        then = copy.deepcopy(prof)
        scores, th, fields = profile_target(R, then, b)
        apply_profile(then, scores, th, fields, R)
        if why == "language":
            return (then.get("language") or {}).get("id") != (prof.get("language") or {}).get("id")
        if any(then.get(k) != prof.get(k) for k in ("upgradeAllowed", "cutoff", "items", "minFormatScore")):
            return True
        have = {fi.get("name") for fi in prof.get("formatItems") or []}
        return why not in EXPLAIN_NOT_BY_SCORE and (
            any(then.get(k) != prof.get(k) for k in ("formatItems", *th)) or any(scores.get(c) for c in R["cfs"] if c not in have))
    return False


def _parse_path(title):
    return "/parse?title=" + urllib.parse.quote(title)


def explain_title(model, n, cli, app, title, file=True):
    """what the arr itself says about a release title (GET /parse, its own parser and scores) next to what arrtool's
    formats expect. A difference means the live formats are not what the data/config describe (run plan). file: also
    whether it would replace the file of the title the arr tied it to (explain_file)"""
    live = cli.get(_parse_path(title)) or {}
    info = live.get("parsedMovieInfo") or live.get("parsedEpisodeInfo") or {}
    got = sorted(cf["name"] for cf in (live.get("customFormats") or []))
    # matched_title: the arr tied the name to a title in its library (it scores a name only for such a title)
    out = {"instance": n, "app": app, "parsed_group": info.get("releaseGroup") or "",
           "live": {"formats": got, "score": live.get("customFormatScore"),
                    "matched_title": bool(live.get("movie") or live.get("series"))}}
    if file and out["live"]["matched_title"]:
        out["file"] = explain_file(cli, app, live, title)
    cfg = model.inst(n)
    if cfg and cfg["mode"] in ("tiered", "addon"):
        b = Builder(model, n)
        R = b.build()
        exp = evaluate(list(R["cfs"].values()), title, app)
        sc = R["scores"]
        lab = _label(exp, R)
        # no rank format matched: an empty rank (the page then says "no rank matched" and offers What if)
        out["expected"] = {"formats": sorted(exp), "score": sum(sc.get(c, 0) for c in exp),
                           "tier": "" if lab == "(no rank)" else lab, "scores": {c: sc.get(c, 0) for c in sorted(exp)}}
        managed = set(R["cfs"])
        out["mismatch"] = sorted(set(got) & managed ^ exp)
        at = (live.get("movie") or live.get("series") or {}).get("qualityProfileId")
        prof = next((p for p in _explain_profiles(cli) if p.get("id") == at), None) if out.get("file") else None
        if prof and prof.get("name") and prof.get("items") and out["file"]["why"] not in ("unread", *EXPLAIN_REFUSED) and explain_waits(b, R, prof, out["file"]["why"]):
            out["file"].update(waits=True, words="It depends on the Apply: this library has changes that wait for one, and they "
                               "can change the answer. Before it: " + out["file"]["words"])
        elif prof and cfg["mode"] == "tiered" and out["file"]["why"] in ("goal", "score goal") and not left_out_4k(cfg, prof) and (
                any(fi.get("score") for fi in prof.get("formatItems") or []) or scored_by_name(prof.get("name"), cfg.get("score_profiles"))):
            out["file"]["stop"] = True                   # 1.2.10: kept by a score this tool sets: the page links to it
        # 1.1.2 (R06-3): the owner's own formats the arr matched (kept, not this tool's), with their score in the
        # library's scored profile, so the page can say what they add beside "expects" (read only: one GET, kept)
        own = [f for f in got if f not in managed]
        if own:
            kept = explain_kept_scores(cli, cfg, own)
            if kept:
                out["expected"]["kept"] = kept
    return out


def _explain_profiles(cli):
    """the app's quality profiles, [] when they can't be read; read once per client (an Explain of many titles reads
    them once)"""
    profs = getattr(cli, "_explain_profiles", None)
    if profs is None:
        try:
            profs = cli.get("/qualityprofile") or []
        except Exception:                                # noqa: BLE001  only an Explain line
            profs = []
        profs = [p for p in profs if isinstance(p, dict)] if isinstance(profs, list) else []
        try:
            cli._explain_profiles = profs
        except AttributeError:
            pass
    return profs


def explain_kept_scores(cli, cfg, names):
    """{format: score} of the formats named in the library's first scored profile (score_profiles, else the profile
    scoring the most formats), non-zero only; {} when the profiles can't be read"""
    profs = _explain_profiles(cli)
    if not profs:
        return {}
    want = [x for x in (cfg or {}).get("score_profiles") or [] if isinstance(x, str)]
    prof = next((p for w in want for p in profs if p.get("name") == w), None) or max(
        profs, key=lambda p: sum(1 for fi in p.get("formatItems") or [] if isinstance(fi, dict) and fi.get("score")))
    sc = {fi.get("name"): fi.get("score") for fi in prof.get("formatItems") or [] if isinstance(fi, dict)}
    return {n: sc[n] for n in names if isinstance(sc.get(n), int) and not isinstance(sc.get(n), bool) and sc[n]}


def explain_unscored(r):
    """True when the arr's formats for a name match but it scores it 0 where this tool expects points: Radarr/Sonarr
    scores a name only for a title in its library (matched_title False, or not said by an older answer)"""
    live = r.get("live") if isinstance(r.get("live"), dict) else {}
    e = r.get("expected") if isinstance(r.get("expected"), dict) else {}
    sc, want = live.get("score"), e.get("score")
    return (sc == 0 and not isinstance(sc, bool) and bool(live.get("formats")) and live.get("matched_title") is not True
            and isinstance(want, int) and not isinstance(want, bool) and want != 0)


def cmd_explain(model, args):
    raw = args.title or []
    titles = [t.strip() for t in ([raw] if isinstance(raw, str) else raw) if t.strip()]
    if getattr(args, "titles_file", None):
        with open(args.titles_file, encoding="utf-8") as fh:
            titles += [x.strip() for x in fh if x.strip() and not x.startswith("#")]
    if not titles or any(len(t) > 300 for t in titles) or len(titles) > 200:
        die("explain: give --title (a release name, up to 300 characters; up to 200 titles)")
    if getattr(args, "offline", False):
        results = bench_titles(model, titles, args.only)
    else:
        clients = {n: (_ReadOnce(c[0]), *c[1:]) for n, c in connect(model, args.only).items()}
        pool = ReadAhead(8, 1)              # the libraries side by side (1.3.0), each still asked one name at a time
        for t in titles:
            for n, c in clients.items():
                if model.inst(n) is not None:
                    c[0].ahead(pool, _parse_path(t))
        one = {} if len(titles) == 1 else {"file": False}       # many names at once: no read of each title's file
        # the library that holds the title (the arr tied the name to one of its titles) first
        results = [{"title": t, "instances": sorted(
            [explain_title(model, n, cli, app, t, **one) for n, (cli, app, ver) in clients.items()
             if model.inst(n) is not None], key=lambda r: not r["live"]["matched_title"])} for t in titles]
    if getattr(args, "fixtures", False):
        print(json.dumps(fixture_entries(model, results), indent=1))
        return 0
    if args.json:
        print(json.dumps(results[0] if len(results) == 1 else
                         {"results": results, "fixtures": fixture_entries(model, results)}))
        return 0
    banner(model, "explain")
    for one in results:
        if len(results) > 1:
            print(f"\n# {one['title']}")
        _print_explain(one["instances"])
    return 0


def _print_explain(res):
    for r in res:
        if "live" not in r:
            e = r["expected"]
            print(f"  {r['instance']:24} expected {e['score']:>6}  [{e['tier']}]  {', '.join(e['formats'])}")
            continue
        print(f"\n## {r['instance']}  group: {r['parsed_group'] or '(none parsed)'}")
        if r.get("file"):
            print(f"  your file {r['file']['words']} (Not checked: size limits, delays, release profiles, the queue and the blocklist.)")
        print(f"  live      {r['live']['score']!s:>6}  {', '.join(r['live']['formats']) or '(no formats)'}")
        if "expected" in r:
            e = r["expected"]
            print(f"  expected  {e['score']:>6}  {', '.join(e['formats']) or '(no formats)'}   "
                  f"[{e['tier'] or '(no rank)'}]")
            if r["mismatch"]:
                print(f"  DIFFERS: {', '.join(r['mismatch'])} (live formats differ from data/config: run plan)")
            if explain_unscored(r):
                print("  NOTE: Radarr/Sonarr scores a name only for a title in its library; this one isn't, so it says 0")


# ================================================================= groups-report (read-only)
GROUP_CF_EXTRA = ("x264 Tier 1", "x264 Tier 2", "x264 Tier 3", "Large x264 (Tier 1)", "Large x264 (Tier 2)",
                  "Large x264 (Tier 3)", "LQ groups (block)", "LQ", "LQ groups (last resort)")


def grab_history(cli, since_iso, max_pages=50):
    out = []
    for page in range(1, max_pages + 1):
        h = cli.get(f"/history?page={page}&pageSize=1000&eventType=1&sortKey=date&sortDirection=descending") or {}
        recs = h.get("records") or []
        out += [r for r in recs if r.get("eventType") in (1, "grabbed") and (r.get("date") or "") >= since_iso]
        if len(recs) < 1000 or min((r.get("date") or "") for r in recs) < since_iso:
            break
    return out


# words the arrs (or a release title's last dash) hand over as a "release group" that are codec, audio, source,
# resolution or language tags, the site that posted it (eztv, TGx), or a word for "no group known" (NoGroup, NOGRP),
# never a group: the groups report leaves them out, and the page doesn't list them
NOT_GROUP_TOKENS = frozenset("""
aac ac3 eac3 dd ddp dd5 ddp5 dd2 ddp2 dts dtshd dts-hd dtsx truehd atmos flac mp3 lpcm pcm
x264 x265 h264 h265 h.264 h.265 hevc avc av1 vp9 xvid divx 10bit 8bit 12bit hdr hdr10 hdr10plus dovi sdr hlg
br bd bluray blu-ray bdrip brrip bdremux web webrip web-dl webdl hdtv hdrip dvdrip dvd dvd5 dvd9 remux uhd
480p 576p 720p 1080p 1080i 2160p 4k 8k
eng english ger german deu fre french fra ita italian spa spanish esp rus russian ukr jpn japanese jap kor korean
chi chinese chs cht hin hindi tam tel multi multisub dual dubbed dub subbed subs nordic pol polish por
portuguese ptbr dut dutch swe swedish norwegian danish finnish tur turkish ara arabic heb hebrew
cze czech hun hungarian gre greek vie thai tha
proper repack rerip extended uncut unrated imax nf amzn dsnp hmax atvp hulu pcok pmtp
eztv eztvx eztvx.to eztv.re tgx
nogroup nogrp
""".split())
# left out on purpose: names real release groups use (OPUS is on the shipped x264 lists) and short words a group
# could be called (pl, nl, pt, dv, fin, dan, nor, lat, sub, complete, hybrid, internal). A test keeps every name in
# data/tiers.json off this list.


def not_a_group(g):
    """True when a "release group" is really a codec, audio, source, resolution or language tag (AC3, BR, ENG),
    the site that posted it (eztv, TGx), or a word for "no group known" (NoGroup, NOGRP)"""
    gl = str(g or "").strip().lower()
    return gl in NOT_GROUP_TOKENS or bool(re.match(r"^(?:e?ac3|ddp?|dts|aac|truehd|flac)[\d.]+\Z", gl))


# the words a release name uses for an AI-made dub (1.0.7): "MULTi.Ai", "AI dub", "AI-Dubbed", or "AI" alone between
# dots in capitals (".AI."); never "ai" inside a word or a title word like "Ai.no"
AI_DUB_RX = re.compile(r"(?i:(?<![A-Za-z0-9])multi[ ._-]ai(?![A-Za-z0-9])|(?<![A-Za-z0-9])ai[ ._-]?dub(?:bed|s)?"
                       r"(?![A-Za-z0-9]))|(?<=\.)AI(?=\.)")


def ai_dub_marker(title):
    """the AI-dub marker in a release name ("MULTi.Ai", "AI dub", ".AI."), or "" """
    m = AI_DUB_RX.search(str(title or ""))
    return m.group(0) if m else ""


def unknown_groups(model, clients, days, collect=None):
    """{group: {"grabs", "example", "instances"}} for grabbed release groups no tier, alias or LQ list knows. Known
    means: a release of that group matches a group-identifying format built by Builder, judged by evaluate() - the
    same path the formats use, so aliases (CasSt, play, DiMEPiE) count as known."""
    since = (utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    builds, known, res = {}, {}, {}
    tiered = {n for n, c in model.c["instances"].items() if c["mode"] == "tiered"}
    for n, (cli, app, ver) in sorted(clients.items()):
        if model.inst(n) is None:
            continue
        src = n if n in tiered else next((t for t in sorted(tiered) if model.inst(t)["app"] == app), None)
        if src is None:
            print(f"  note: {n}: no tiered {app} library to judge groups against; skipped")
            continue
        if src not in builds:
            R = Builder(model, src).build()
            names = set(R["tier_cf"].values()) | set(GROUP_CF_EXTRA)
            builds[src] = ([cf for nm, cf in R["cfs"].items() if nm in names], app)
        cfs, _ = builds[src]
        runtimes = None                         # {item id: minutes}, read once, only when an unknown group was grabbed
        for r in grab_history(cli, since):
            title = r.get("sourceTitle") or ""
            g = ((r.get("data") or {}).get("releaseGroup") or _parse_ctx(title)["group"] or "").strip()
            if collect is not None and title:
                collect.setdefault(n, {"app": app, "grabs": []})["grabs"].append(
                    {"title": title, "group": g, "date": r.get("date")})
            if not g or not_a_group(g):         # AC3, BR, ENG: a tag, not a group to place
                continue
            key = (src, g.lower())
            if key not in known:
                probes = [title] + [f"Probe.Title.2020.1080p.{s}.{c}-{g}" for s in ("WEB-DL", "BluRay")
                                    for c in ("H.264", "x264", "x265")]
                known[key] = any(evaluate(cfs, t, app, group=g) for t in probes)
            if known[key]:
                continue
            e = res.setdefault(g, {"grabs": 0, "example": title, "instances": []})
            e["grabs"] += 1
            if ai_dub_marker(title) and not e.get("ai_dub"):
                # a grab named as an AI dub (1.0.7): To fix pre-selects LQ, blocked for the group, with this name
                # as the reason (still the owner's Stage press)
                e["ai_dub"] = title[:300]
            if n not in e["instances"]:
                e["instances"].append(n)
            # 1.0.8 (item 8): what this grab was (codec, source, size an hour), for a suggested rank from local data
            if len(e.setdefault("ev", [])) < ESTIMATE_EVIDENCE_MAX:
                if runtimes is None:
                    runtimes = _item_runtimes(cli, app)
                e["ev"].append(grab_evidence(n, app, title, (r.get("data") or {}).get("size"),
                                             runtimes.get(r.get("movieId" if app == "radarr" else "seriesId"))))
    return res


ESTIMATE_EVIDENCE_MAX = 30


def _item_runtimes(cli, app):
    """{item id: runtime minutes} (a movie's, or a series' per episode), {} when the arr can't say"""
    try:
        items = cli.get("/movie" if app == "radarr" else "/series") or []
    except Exception:                           # noqa: BLE001  no size an hour then, the rest still counts
        return {}
    return {it.get("id"): it.get("runtime") for it in items if isinstance(it, dict) and it.get("id") is not None
            and isinstance(it.get("runtime"), (int, float)) and not isinstance(it.get("runtime"), bool)}


_EST_X265 = re.compile(r"\b(?:x265|h\.?265|hevc)\b", re.I)
_EST_X264 = re.compile(r"\b(?:x264|h\.?264|avc)\b", re.I)


def grab_evidence(inst, app, title, size, runtime_min):
    """one grab as an estimate reads it: {"inst", "app", "title", "codec", "source", "res", "pack", "gib", "gbh"}.
    The size an hour only for a single movie or episode with a runtime (a season pack's size covers many)"""
    t = str(title or "")[:300]
    ctx = _parse_ctx(t)
    x265, x264 = bool(_EST_X265.search(t)), bool(_EST_X264.search(t))
    codec = "x265" if x265 and not x264 else "x264" if x264 and not x265 else None
    source = "remux" if ctx["modifier"] == 5 else ctx["source"]
    pack = ctx["release_type"] == 3
    try:
        b = float(size)
    except (TypeError, ValueError):
        b = 0.0
    gib = round(b / 2 ** 30, 2) if b > 0 else None
    h = (runtime_min or 0) / 60 if isinstance(runtime_min, (int, float)) and not isinstance(runtime_min, bool) else 0
    gbh = round(b / 1e9 / h, 2) if b > 0 and h >= 0.25 and not pack else None
    if not gbh or gbh <= 0:                 # a few MB rounds to 0.0 GB/h: no size to compare, never a log(0)
        gbh = None
    return {"inst": inst, "app": app, "title": t, "codec": codec, "source": source, "res": ctx["resolution"],
            "pack": pack, "gib": gib, "gbh": gbh}


def who_is(model):
    """{lower group: ["Dictionarry: 1080p Quality Tier 5", "TRaSH: LQ (radarr/lq)", ...]} from the last
    dict-watch and trash-watch runs (empty when they haven't run)"""
    out = collections.defaultdict(list)
    try:
        with open(state_path(model, "known-groups.json")) as fh:
            for g, refs in (json.load(fh).get("groups") or {}).items():
                for r in refs[:3]:
                    out[g.lower()].append(f"Dictionarry: {r.get('list')}")
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(state_path(model, "trash-watch.json")) as fh:
            for r in json.load(fh).get("rows") or []:
                if r.get("kind") in ("new_lq", "unknown_tier", "conflict", "tier_mismatch"):
                    what = "LQ" if "lq" in " ".join(r.get("trash") or []) or "bad-dual" in " ".join(
                        r.get("trash") or []) else "tiered"
                    out[str(r.get("group")).lower()].append(f"TRaSH: {what} ({', '.join((r.get('trash') or [])[:2])})")
    except (OSError, ValueError, AttributeError):
        pass
    return out


def suggest_tier(refs):
    """a Stage suggestion from what the watchers know: TRaSH LQ or Dictionarry Banned -> lq; TRaSH/Dictionarry
    tier 1-3 -> that x264 tier"""
    s = suggest_rank(refs)
    return s["tier"] if s else None


# the map from the guides' verdicts to this tool's ranks (docs/tiers.md, "Suggested ranks"). Only the x264 tiers and
# LQ: TRaSH's and Dictionarry's x265 lists are not this ladder's order, so no x265 rank is ever suggested.
SUGGEST_LABELS = {"t1": "x264 Tier 1", "t2": "x264 Tier 2", "t3": "x264 Tier 3", "lq": "LQ, blocked (never grabbed)"}


def _one_verdict(txt, source):
    """the rank one source's references suggest, or None: TRaSH LQ / bad dual, Dictionarry Banned -> lq; TRaSH's
    HD Bluray / WEB tier 0N or Dictionarry's 'Quality Tier N' (N 1-3) -> x264 Tier N (the best one listed)"""
    if source == "TRaSH":
        if re.search(r"TRaSH: LQ\b|/lq\b|bad-dual", txt):
            return "lq"
        nums = sorted(re.findall(r"tier-0([123])\b", txt))
    else:
        if re.search(r"Banned", txt):
            return "lq"
        nums = sorted(re.findall(r"Quality Tier ([123])\b", txt))
    return f"t{nums[0]}" if nums else None


def suggest_rank(refs):
    """-> {"tier", "source", "label", "second"} or None, from who_is() strings ("TRaSH: ...", "Dictionarry: ...").
    TRaSH is asked first and Dictionarry is the second opinion ("second": "agrees", or what it says instead, or
    None); with no TRaSH verdict, Dictionarry's stands alone. A suggestion only: the owner stages it."""
    refs = [str(r) for r in refs or []]
    tr = _one_verdict(" ".join(r for r in refs if r.startswith("TRaSH")), "TRaSH")
    dc = _one_verdict(" ".join(r for r in refs if r.startswith("Dictionarry")), "Dictionarry")
    if not tr and not dc:
        return None
    tier, src = (tr, "TRaSH") if tr else (dc, "Dictionarry")
    second = None
    if tr and dc:
        second = "Dictionarry agrees" if dc == tr else f"Dictionarry says {SUGGEST_LABELS[dc]}"
    return {"tier": tier, "source": src, "label": f"{SUGGEST_LABELS[tier]} ({src})", "second": second}


def unplaced_suggestions(d, groups_rep=None, trash_rep=None, known_groups=None, most=150):
    """-> rows {group, tier, source, label, second, grabs, from} for release groups the tier data doesn't place
    (no x265 rank, x264 list or LQ list) that TRaSH or Dictionarry rank: the groups-report's grabbed groups first,
    then TRaSH's tier and LQ lists (trash-watch), then Dictionarry's (dict-watch's known-groups.json). Pure: reads
    the reports it is given, never the network. Acknowledged trash-watch rows are left out."""
    refs = collections.OrderedDict()
    grabs, where = {}, {}

    def add(g, ref, frm):
        if not isinstance(g, str) or not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
            return
        k = g.lower()
        e = refs.setdefault(k, [g, []])
        if ref and ref not in e[1]:
            e[1].append(ref)
        where.setdefault(k, frm)
    for r in (groups_rep or {}).get("groups") or [] if isinstance((groups_rep or {}).get("groups"), list) else []:
        if isinstance(r, dict):
            add(r.get("group"), None, "grabbed")
            for x in r.get("known") or [] if isinstance(r.get("known"), list) else []:
                add(r.get("group"), str(x), "grabbed")
            grabs[str(r.get("group") or "").lower()] = r.get("grabs") if isinstance(r.get("grabs"), int) else 0
    for r in (trash_rep or {}).get("rows") or [] if isinstance((trash_rep or {}).get("rows"), list) else []:
        if isinstance(r, dict) and r.get("kind") in ("new_lq", "unknown_tier") and not r.get("ack"):
            files = [str(x) for x in r.get("trash") or [] if isinstance(x, str)]
            what = "LQ" if r["kind"] == "new_lq" else "tiered"
            add(r.get("group"), f"TRaSH: {what} ({', '.join(files[:3])})", "TRaSH")
    kg = (known_groups or {}).get("groups") if isinstance(known_groups, dict) else None
    for g, lst in sorted(kg.items()) if isinstance(kg, dict) else []:
        for x in lst if isinstance(lst, list) else []:
            if isinstance(x, dict) and isinstance(x.get("list"), str) and \
                    re.search(r"Quality Tier [123]\b|Banned", x["list"]):
                k = str(g).lower()
                # known-groups keys are lower case: the grabbed or TRaSH spelling wins when there is one
                add(refs[k][0] if k in refs else str(g), f"Dictionarry: {x['list']}", "Dictionarry")
    out = []
    for k, (g, rs) in refs.items():
        if group_position(d, g):
            continue
        s = suggest_rank(rs)
        if not s:
            continue
        out.append(dict(s, group=g, grabs=grabs.get(k, 0), **{"from": where.get(k)}))
    order = {"grabbed": 0, "TRaSH": 1, "Dictionarry": 2}
    out.sort(key=lambda r: (order.get(r["from"], 3), -r["grabs"], r["group"].lower()))
    return out[:most]


# ---- a suggested rank for a new group from local data only (1.0.8, item 8): what its grabs were (codec, source,
# size an hour) against the sizes of the groups you rank (group-audit's rank_norms), and the LQ title patterns in
# data/tiers.json. Never fetched, never staged: the page shows it beside the rank list, and picks it in the list only
# when the evidence is strong. It never suggests a top rank: x265 Tier 7 and x264 Tier 2 at most.
ESTIMATE_TIERS = ("mid", "compact", "t2", "t3", "lq", "none")
ESTIMATE_WORDS = {"mid": "x265 Tier 7", "compact": "x265 Tier 8 (compact)", "t2": "x264 Tier 2", "t3": "x264 Tier 3",
                  "lq": "LQ, blocked", "none": "leave it unranked (scores 0)"}
ESTIMATE_MIN_GRABS = 3          # strong: this many grabs that agree on codec, source, size and rank
ESTIMATE_SIZE_SPREAD = 2.0      # ... and their sizes an hour within this factor of each other
ESTIMATE_RES_FACTOR = {720: 0.5, 1080: 1.0, 2160: 4.0}
ESTIMATE_X265_COMPACT_GBH = 1.0     # with no size norms yet: an x265 1080p encode under this is a compact one
_SOURCE_WORDS = {"webdl": "WEB-DL", "webrip": "WEBRip", "bluray": "BluRay", "hdtv": "HDTV", "remux": "Remux"}
_X265_NOT_MID_REF = ("compact", "compact2", "megusta", "fallback")


def rank_norms(d, app, bands, min_n=5):
    """[{"tier", "res", "codec", "n", "median"}]: the usual size an hour (GB) of the files of the groups you rank, per
    rank, resolution and codec, from group-audit's size_bands (x265 files by their x265 rank, x264 files by this app's
    x264 tier). The new groups' suggested rank compares against these"""
    x265 = {}
    for k, t in (d.get("x265_tiers") or {}).items():
        for nm in t.get("names") or []:
            x265.setdefault(str(nm).lower(), k)
    vals = collections.defaultdict(list)
    for (g, res, codec), b in bands.items():
        tier = x265.get(g) if codec == "x265" else _our_x264_tier(d, app, g) if codec == "x264" else None
        if tier:
            vals[(tier, res, codec)] += [x[0] for x in b.get("rows") or []]
    out = []
    for (tier, res, codec), xs in sorted(vals.items(), key=lambda kv: (kv[0][2], kv[0][1], kv[0][0])):
        if len(xs) >= min_n:
            xs = sorted(xs)
            out.append({"tier": tier, "res": res, "codec": codec, "n": len(xs), "median": round(xs[len(xs) // 2], 2)})
    return out


def _est_median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def _nearest(gbh, refs):
    """the key whose reference size is nearest gbh (by ratio), refs [(size, key)]; None when gbh or every
    reference is not a positive size (a ratio of 0 has no log)"""
    refs = [r for r in refs if isinstance(r[0], (int, float)) and r[0] > 0]
    if not isinstance(gbh, (int, float)) or gbh <= 0 or not refs:
        return None
    return min(refs, key=lambda r: abs(math.log(gbh / r[0])))[1]


def _grab_estimate(d, ev, norms, lq_rx):
    """one grab -> (rank key or None, why)"""
    for nm, rx in lq_rx:
        if rx.search(ev.get("title") or ""):
            return "lq", f"its name matches the LQ title pattern {nm} in the rank data"
    codec, src, gbh, res = ev.get("codec"), ev.get("source"), ev.get("gbh"), ev.get("res") or 1080
    if not isinstance(gbh, (int, float)) or isinstance(gbh, bool) or gbh <= 0:
        gbh = None                          # zero, negative or odd: no size to compare
    if src == "remux" or codec not in ("x264", "x265"):
        return None, ""
    here = [x for x in norms if x.get("res") == res and x.get("codec") == codec]
    f = ESTIMATE_RES_FACTOR.get(res, 1.0)
    if codec == "x265":
        mid = _est_median([x["median"] for x in here if x["tier"] not in _X265_NOT_MID_REF])
        small = _est_median([x["median"] for x in here if x["tier"] in ("compact", "compact2")])
        if gbh is None:
            return "mid", "an x265 encode (no size to compare)"
        if mid and small:
            k = _nearest(gbh, [(mid, "mid"), (small, "compact")]) or "mid"
        elif mid:
            k = "compact" if gbh < 0.5 * mid else "mid"
        else:
            k = "compact" if gbh < ESTIMATE_X265_COMPACT_GBH * f else "mid"
            return k, (f"an x265 encode at {ESTIMATE_X265_COMPACT_GBH * f:g} GB/h or more" if k == "mid" else
                       f"a compact x265 encode, under {ESTIMATE_X265_COMPACT_GBH * f:g} GB/h") + \
                " (no group-audit sizes yet to compare with)"
        return k, ("an x265 encode sized like the x265 groups you rank" if k == "mid" else
                   "an x265 encode much smaller than the x265 groups you rank")
    lg = (d.get("large264") or {}).get(ev.get("app")) or {}
    gib = ev.get("gib")
    if res == 1080 and gib and not ev.get("pack") and isinstance(lg.get("min"), (int, float)) and \
            lg["min"] < gib <= (lg.get("max") or 1e9):
        sc = d.get("scores") or {}
        lift, large = sc.get("unknown_x264_lift", 1200), sc.get("large264", 2450)
        # 1.0.9: Large x264 is file-only; a big unknown x264 Bluray release gets the lift (1.1.0: a big WEB-DL one
        # too, unknown_x264_web_lift)
        return "none", (f"a big x264 encode: with no rank the files you already have keep Large x264 ({large}) and "
                        f"its new Bluray releases get the other-group lift ({lift}, under every ranked x264 group); "
                        "an x264 rank would score its releases higher but its files lower (Large x264 is only for "
                        "groups no rank lists)")
    if src in ("webrip", "hdtv"):
        return "t3", f"an x264 {_SOURCE_WORDS[src]}"
    if gbh is None:
        return "t3", "an x264 encode (no size to compare)"
    refs = [(x["median"], "t2" if x["tier"] in ("t1", "t2") else "t3") for x in here
            if x["tier"] in ("t1", "t2", "t3") and x.get("median")]
    if not refs:
        lo = float(d.get("lo_gbh") or 2.0) * f
        k = "t2" if gbh >= lo else "t3"
        return k, (f"an x264 encode at {lo:g} GB/h or more" if k == "t2" else f"a small x264 encode, under {lo:g} "
                   "GB/h") + " (no group-audit sizes yet to compare with)"
    k = _nearest(gbh, refs) or "t3"
    return k, ("an x264 encode sized like your x264 Tier 1-2 groups" if k == "t2" else
               "a small x264 encode, sized like your x264 Tier 3 groups")


def estimate_rank(d, group, evidence, norms=None):
    """-> {"tier", "strong", "grabs", "basis", "why", "label"} for a release group no rank knows, from its grabs
    (grab_evidence rows) and the sizes of the groups you rank ({library: rank_norms}); None for a group a rank already
    holds. tier None: not enough to suggest. strong: ESTIMATE_MIN_GRABS or more grabs that agree on codec, source,
    size an hour and rank: the page may pick it in the rank list (the owner still presses Stage). A suggestion is
    never above x265 Tier 7 or x264 Tier 2 (ESTIMATE_TIERS)."""
    if not isinstance(group, str) or group_position(d, group):
        return None
    lq_rx = []
    for nm, rx in d.get("lq_title") or []:
        try:
            lq_rx.append((nm, re.compile(rx, re.I)))
        except re.error:
            pass
    norms = norms if isinstance(norms, dict) else {}
    per = []
    for ev in evidence or []:
        if not isinstance(ev, dict):
            continue
        nr = norms.get(ev.get("inst"))
        k, why = _grab_estimate(d, ev, nr if isinstance(nr, list) else [], lq_rx)
        if k:
            per.append((k, why, ev))
    n = len(per)
    codecs = sorted({ev.get("codec") for _, _, ev in per if ev.get("codec")})
    sources = [s for s in dict.fromkeys(_SOURCE_WORDS.get(ev.get("source"), "") for _, _, ev in per) if s]
    sizes = [ev["gbh"] for _, _, ev in per if isinstance(ev.get("gbh"), (int, float))
             and not isinstance(ev["gbh"], bool) and ev["gbh"] > 0]
    gbh = _est_median(sizes)
    basis = plural_n(n, "grab") + (": " + " ".join(x for x in ("/".join(codecs), " and ".join(sources[:3])) if x)
                                 if codecs or sources else "") + \
        (f", about {gbh:.1f}".rstrip("0").rstrip(".") + " GB/h" if gbh else "")
    out = {"tier": None, "strong": False, "grabs": n, "basis": basis, "why": "", "label": ""}
    if not n:
        out["why"] = "no grab says its codec (x264 or x265)"
        return out
    if len(codecs) > 1:
        out["why"] = "its grabs mix x264 and x265"
        return out
    ks = collections.Counter(k for k, _, _ in per)
    # grabs that point to different ranks lean to the lower one (an estimate never rounds up)
    order = {"lq": 0, "none": 1, "compact": 2, "t3": 3, "t2": 4, "mid": 5}
    k = "lq" if "lq" in ks else min(ks, key=lambda x: order[x])
    if k not in ESTIMATE_TIERS:                 # the cap, checked once more
        return out
    spread = len(sizes) >= ESTIMATE_MIN_GRABS and min(sizes) > 0 and max(sizes) / min(sizes) <= ESTIMATE_SIZE_SPREAD
    out.update(tier=k, label=ESTIMATE_WORDS[k], why=next(w for x, w, _ in per if x == k),
               strong=bool(n >= ESTIMATE_MIN_GRABS and len(ks) == 1 and len(sources) <= 1 and
                           (k == "lq" or spread)))
    if len(ks) > 1:
        out["why"] = "its grabs point to different ranks; the lower one"
    return out


def estimate_words(est):
    """'Suggested: x265 Tier 7 (based on 3 grabs: x265 WEB-DL, about 3 GB/h). An estimate: why' when strong, else
    'Suggested rank: not enough to suggest (...)', with the rank it leans to when there is one"""
    if not isinstance(est, dict):
        return ""
    basis = str(est.get("basis") or "")[:200]
    t = est.get("tier") if est.get("tier") in ESTIMATE_TIERS else None
    why = str(est.get("why") or "")[:200]
    if t and est.get("strong") is True:
        return f"Suggested: {ESTIMATE_WORDS[t]} (based on {basis}). An estimate: {why}"
    if t:
        return (f"Suggested rank: not enough to suggest (based on {basis}). It leans to {ESTIMATE_WORDS[t]}, but "
                f"{ESTIMATE_MIN_GRABS} grabs that agree on codec, source and size are needed.")
    return f"Suggested rank: not enough to suggest (based on {basis}" + (f": {why})" if why else ")")


def read_rank_norms(model):
    """{library: rank_norms} from the last group-audit, {} without one"""
    rep = read_json_quiet(state_path(model, "group-audit.json"))
    out = {}
    for n, v in ((rep or {}).get("instances") or {}).items() if isinstance((rep or {}).get("instances"), dict) \
            else ():
        if isinstance(v, dict) and isinstance(v.get("rank_norms"), list):
            out[n] = [x for x in v["rank_norms"] if isinstance(x, dict) and isinstance(x.get("median"), (int, float))
                      and x["median"] > 0]
    return out


def cmd_groups_report(model, args):
    banner(model, "groups-report")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    grabs = {}
    found = unknown_groups(model, clients, args.days, collect=grabs)
    down = libs_not_read(model)
    try:
        kept = set(keep_last(model, read_snapshot(model.state_dir, "snapshot-grabs.json.gz"), grabs, down))
    except SNAPSHOT_READ_ERRORS:
        kept = set()
    write_snapshot(model, "snapshot-grabs.json.gz", grabs)
    seen_path = state_path(model, "groups-seen.json")
    seen = read_json_aside(seen_path)       # only the "new since last time" baseline: a torn file starts it over
    # most grabbed first: the groups that reach you most are the ones worth placing
    new = sorted((g for g in found if g.lower() not in seen), key=lambda g: (-found[g]["grabs"], g.lower()))
    for g in found:
        seen.setdefault(g.lower(), now().isoformat(timespec="seconds"))
    known = who_is(model)
    norms = read_rank_norms(model)
    small_first = [n for n in model.c["instances"] if size_first(model, n)]
    rows = []
    for g, v in sorted(found.items(), key=lambda kv: (-kv[1]["grabs"], kv[0])):
        s = suggest_rank(known.get(g.lower(), [])) or {}
        v = dict(v)
        ev = v.pop("ev", None)
        # a guide's verdict (the watchers) comes first; with none, an estimate from the grabs themselves (1.0.8)
        est = None if s else estimate_rank(model.d, g, ev, norms)
        if est and est["tier"] == "compact" and small_first:
            # 1.2.5: an estimate never suggests a top rank, and compact is the top one in a "Smallest files" library
            est.update(tier=None, strong=False, label="", why=f"small x265 encodes, the top rank in {small_first[0]}: pick it yourself")
        rows.append(dict(group=g, new=g in new, known=known.get(g.lower(), [])[:4], suggest=s.get("tier"),
                         suggest_from=s.get("source"), suggest_second=s.get("second"), **v,
                         **({"estimate": est} if est else {})))
    # a group only a library that didn't answer grabbed keeps its row from the last report
    for r in last_report(model, "groups-report.json").get("groups") or [] if down else ():
        if isinstance(r, dict) and r.get("group") not in found and set(r.get("instances") or ()) & set(down):
            rows.append(dict(r, new=False))
            kept.add("rows")
    write_json_atomic(state_path(model, "groups-report.json"),
                      {"at": now().isoformat(timespec="seconds"), "days": args.days, "groups": rows, "new": new},
                      indent=1)
    write_json_atomic(seen_path, seen, indent=1, sort_keys=True)
    tags = collections.Counter(str(x.get("group")) for v in grabs.values() for x in v.get("grabs") or []
                               if x.get("group") and not_a_group(x.get("group")))
    print(f"\n{len(rows)} grabbed group(s) in the last {args.days:g} days match no tier, alias or LQ list:")
    if tags:
        print(f"  ({sum(tags.values())} grab(s) named a codec, audio, source, language or site tag as their group, "
              f"left out: {', '.join(sorted(tags, key=str.lower)[:10])}{' ...' if len(tags) > 10 else ''})")
    for r in rows:
        print(f"  {'NEW ' if r['new'] else '    '}{r['group']:20} {r['grabs']:4} grab(s)  {', '.join(r['instances'])}"
              f"\n        e.g. {r['example']}" + (f"\n        known as: {'; '.join(r['known'])}" if r["known"] else "")
              + (f" -> suggested: {SUGGEST_LABELS[r['suggest']]} ({r['suggest_from']})"
                 + (f"; {r['suggest_second']}" if r["suggest_second"] else "") if r["suggest"] else "")
              + (f"\n        {estimate_words(r['estimate'])}" if r.get("estimate") else ""))
    if new:
        if down:                                 # apart from the last line, which ends in the groups' names
            print("GROUPS" + not_read_words(down, kept)[1:])
        print(f"GROUPS REPORT: {len(new)} new group(s): {', '.join(new)}")
        return 1
    print("GROUPS REPORT: no new groups" + not_read_words(down, kept))
    return 0


