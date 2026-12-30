# Part of service.py: service.py runs this file into its own namespace, in name order, so every part's names are
# service's (service.X, mock.patch("service.X")). Not a module of its own: don't import it.
# ================================================================= Storage: one bar per library, and Free up space (1.2.0)
# Both only read: the bars count the rows Space hogs lists, Free up space shows arrtool.space_steps' answer. No form
# here posts anything: each way to free space links to the page that has its button.
SPACE_PARTS = collections.OrderedDict([("x265", "x265"), ("x264", "x264"), ("other", "other or unknown")])
SPACE_BARS_OPEN = 4                # libraries shown before the fold
SPACE_UHD_PAGE = 25                # 4K copies a page


def codec_part(r):
    """which part of a library's bar a file row belongs to: a key of SPACE_PARTS, and of Space hogs' Show"""
    c = r.get("codec")
    return c if c in ("x265", "x264") else "other"


def space_bars(files):
    """a bar's numbers per library, the biggest library first: [{"lib", "bytes", "files", "parts": {part: [bytes, files]}}],
    from the rows and with the sizes Space hogs lists (storage_hog_rows), so a part is exactly what its link shows"""
    return kept_with(files, "bars", lambda: _space_bars(files))


def _space_bars(files):
    by = {}
    for r in files or ():
        n = r.get("lib")
        if not isinstance(n, str) or not n:
            continue
        b = by.setdefault(n, {"lib": n, "bytes": 0, "files": 0, "parts": {p: [0, 0] for p in SPACE_PARTS}})
        size, part = _int(r.get("size")), b["parts"][codec_part(r)]
        b["bytes"], b["files"], part[0], part[1] = b["bytes"] + size, b["files"] + 1, part[0] + size, part[1] + 1
    return sorted(by.values(), key=lambda b: (-b["bytes"], b["lib"]))


def space_bars_html(sf, libs=None, opened=True, ro=()):
    """Space hogs' fold with the bars. sf: storage-audit's file list. libs: the config's libraries; ro: the Read only ones"""
    bars = space_bars(sf.get("files"))
    if not bars:
        return ""
    top = max(b["bytes"] for b in bars)
    cut = "at least " if len(sf["files"]) >= arrtool.STORAGE_FILES_MAX else ""

    def one(b):
        words, spans = [], []
        for p, label in SPACE_PARTS.items():
            size, n = b["parts"][p]
            if not n:
                continue
            href = page_url("/storage", view="hogs", lib=b["lib"], show=p)
            words.append(f"<a class=nw href='{_e(href)}'><i class='sq s-{p}' aria-hidden=true></i>{label} "
                         f"{_e(size_text(size))}</a> <span class='mut nw'>{plural(n, 'file')}</span>")
            if size > 0 and top > 0:
                spans.append(f"<span class=s-{p} style='--w:{size / top * 100:.2f}'></span>")
        return (f"<li><b>{_e(b['lib'])}</b>" + (" <span class=mut>(Read only)</span>" if b["lib"] in ro else "")
                + f" <span class=nw>{cut}{_e(size_text(b['bytes']))}</span><span class=lbar aria-hidden=true>{''.join(spans)}</span>"
                f"<span class=lparts>{' '.join(f'<span>{w}</span>' for w in words)}</span></li>")
    more = bars[SPACE_BARS_OPEN:]
    read = sf.get("libs")
    unread = sorted(n for n, v in (libs or {}).items() if isinstance(v, dict) and v.get("app") in ("radarr", "sonarr")
                    and not v.get("archived") and n not in read) if isinstance(read, dict) else []
    return (f"<details class='hfold lbars' id=bars{' open' if opened else ''}><summary>Space per library</summary>"
            f"<ul>{''.join(one(b) for b in bars[:SPACE_BARS_OPEN])}</ul>"
            + (f"<details class='hmore flat'><summary>{plural(len(more), 'smaller library', 'smaller libraries')}</summary>"
               f"<ul>{''.join(one(b) for b in more)}</ul></details>" if more else "")
            + (f"<p class=mut>Not read in the last check, so without a bar: {_e(', '.join(unread))}.</p>" if unread else "")
            + "<p class=mut>All bars are on one scale. Press a number to see those files.</p></details>")


# ---- Free up space: (name, how sure its number is, the job whose report it comes from)
SPACE_WORDS = collections.OrderedDict([
    ("bins", ("Already in the Recycle Bins", "measured", "storage-audit")),
    ("quarantine", ("Already in the quarantine", "measured", None)),     # listed when the page opens, no job
    ("copies", ("Old files no app uses", "measured", "storage-audit")),
    ("torrents", ("Torrents done seeding", "measured", "torrent-audit")),
    ("twice", ("The same title in two libraries, same resolution", "up to: links not checked", "storage-audit")),
    ("leaving", ("Leaving Soon titles past their date", "up to: links not checked", "leaving-soon")),
    ("uhd", ("4K copies nobody played, the HD copy stays", "up to: links not checked", "watch-audit")),
    ("x264", ("x264 files the upgrade search could replace", "a guess from your own replacements", "storage-audit"))])
SPACE_STALE = {"missing": "has not run yet", "damaged": "left a report that can't be read",
               "earlier": "has not run since the update to 1.2.0",
               "old": f"last ran more than {arrtool.SPACE_OLD_DAYS} days ago"}


def _space_job(job):
    """where a job runs: its name with a link to its switch"""
    return f"<a href='{schedule_href(job)}'>{_e(job_label(job)[0])}</a>"


def _space_step_words(s, d):
    """one step's sentences: what it is, what it leaves out, why it adds nothing, and the page with its button"""
    i, st, out = s["id"], s["state"], []
    job = SPACE_WORDS[i][2]
    if st in SPACE_STALE:
        out.append(f"{_space_job(job)} {SPACE_STALE[st]}, so this adds nothing. Run it on <a href='/system/tasks'>Tasks</a>.")
    folders = "No folder has been checked yet. <a href='/settings?tab=general#folders'>Set up Folders →</a>"
    if i == "bins":
        if st == "ok":
            out.append("They empty by themselves. Radarr and Sonarr's own setting says after how many days (Settings → Media "
                       "Management → Recycling Bin Cleanup). With 0 days there, they never do.")
        elif st == "off":
            out.append(folders)
        elif st == "empty":
            out.append("The Recycle Bins are empty.")
        elif st == "unknown":
            out.append("No Recycle Bin could be measured: Radarr and Sonarr have none set, or its folder isn't in Folders.")
        if st in ("ok", "empty") and s["missing"]:
            out.append(f"Not measured for {_e(', '.join(str(x) for x in s['missing'][:6]))}.")
    elif i == "quarantine":
        exp = plural(s["expire_days"], "day")
        if st == "ok":
            out.append(f"{plural(s['n'], 'file')} there longer than {exp}. " + (
                "Empty expired… deletes them for good." if s["cleanup"] else "Empty expired… is off, so nothing deletes them."))
        elif st == "empty":
            out.append(f"No file there that would free space has waited {exp}." if s["wait"] or s["linked"] or s["stays"] else
                       "The quarantine is empty.")
        if s["wait"]:
            out.append(f"{plural(s['wait'], 'more file' if st == 'ok' else 'file')}, {_e(size_text(s['wait_bytes']))}, still "
                       f"{'waits' if s['wait'] == 1 else 'wait'}: the first is due in "
                       f"{plural(max(1, s['next']), 'day')}.")
        if s["linked"]:
            out.append(f"{plural(s['linked'], 'file')} there {'is' if s['linked'] == 1 else 'are'} also linked somewhere else, so "
                       "deleting frees nothing.")
        if s["stays"]:
            out.append(f"{plural(s['stays'], 'file')} past that time may be your only copy, so {'it adds' if s['stays'] == 1 else 'they add'} "
                       "nothing here.")
        if s["unread"]:
            out.append(f"Not read: {_e(', '.join(short_path(x) for x in s['unread'][:6]))}.")
        out.append("<a href='/storage?view=quarantine'>Quarantine →</a>")
    elif i == "copies":
        if st == "ok":
            out.append("Radarr and Sonarr keep another copy of each. Quarantine… moves them away first. The space comes back "
                       "when Empty expired… removes them. <a href='/fix?tab=storage'>Storage ideas →</a>")
        elif st == "off":
            out.append(folders)
        elif st == "empty":
            out.append("No old file in your library folders is sure to free space.")
        if s["linked"] and st in ("ok", "empty"):
            out.append(f"{plural(s['linked'], 'more old file' if st == 'ok' else 'old file')} {'is' if s['linked'] == 1 else 'are'} also "
                       "linked somewhere else, such as by a torrent, so deleting frees nothing.")
        if s["unsure"] and st in ("ok", "empty"):
            out.append(f"{plural(s['unsure'], 'more file')} may be your only copy, so {'it adds' if s['unsure'] == 1 else 'they add'} "
                       "nothing here.")
    elif i == "torrents":
        if st == "ok":
            out.append("They met their seed goal, and nothing else uses their files. <a href='/fix?tab=storage'>Storage ideas →</a>")
        elif st == "empty":
            out.append("No torrent that is done seeding would free space.")
        elif st == "unknown":
            out.append("Can't say: " + (_e(s["note"]) if s["note"] else "the last check has no list of them") + ".")
        if s["linked"] and st in ("ok", "empty"):
            out.append(f"{plural(s['linked'], 'more torrent')} {'adds' if s['linked'] == 1 else 'add'} nothing: the files are also "
                       "in your library, another torrent uses them, or they couldn't be checked.")
    elif i == "twice":
        if st == "ok":
            out.append(f"{plural(s['titles'], 'title')}, when only the copy to keep stays. "
                       "<a href='/storage?view=copies'>Copies side by side →</a>")
            if s["doubt"]:
                out.append(f"For {s['doubt']:,} of them Optimizearr can't tell which copy is better, so the smaller number counts.")
        elif st == "empty":
            out.append("No title is kept twice at the same resolution.")
    elif i == "leaving":
        if st == "ok":
            out.append(f"{plural(s['titles'], 'title')} whose grace period ended. <a href='/leaving-soon'>Leaving Soon →</a>")
        elif st == "off":
            out.append("Leaving Soon is off. <a href='/leaving-soon'>What it would list →</a>")
        elif st == "empty":
            out.append("No other title is past its date that may be deleted." if s["above"] else
                       "No title is past its date that may be deleted.")
        if s["above"] and st in ("ok", "empty"):
            out.append(f"{plural(s['above'], 'title')} past the date {'is' if s['above'] == 1 else 'are'} counted above already.")
        if s["held"] and st in ("ok", "empty"):
            out.append(f"{plural(s['held'], 'title')} past the date {'is' if s['held'] == 1 else 'are'} kept back (played again, kept "
                       "or no longer a match).")
    elif i == "uhd":
        if st == "missing" and d.get("watch_none"):
            out = ["Needs a watch history: Tautulli, Jellyfin or Emby. <a href='/settings?tab=integrations'>Integrations →</a>"]
        elif st == "ok":
            out.append(f"{plural(len(s['titles']), 'title')} with no play of either copy since {_e(s['since'])}. "
                       "<a href='#uhd'>The list</a> is below.")
        elif st == "empty":
            out.append("No 4K copy is sure to have gone unplayed that long. The pairs left out, and why, are below."
                       if _int(s["kept"].get("unmatched")) or _int(s["kept"].get("poor")) else
                       "The 4K copies nobody played are counted above already." if s["above"] else
                       "No 4K copy with an HD copy went unplayed that long.")
        elif st == "unknown":
            out.append(f"Can't say yet: {_e(s['why'])}. " + (
                "A shorter time: <a href='/settings?tab=rules'>Settings → Rules</a>, Unwatched after (days)." if s["young"] else
                "<a href='/settings?tab=integrations'>Integrations →</a>"))
    elif i == "x264":
        lis, few = [], []
        for v in s["libs"]:
            if v["known"]:
                lis.append(f"<li><b>{_e(v['lib'])}</b>: {plural(v['files'], 'file')}, {_e(size_text(v['size']))}. The last "
                           f"{v['swaps']:,} replacements by x265 were "
                           + (f"{v['share'] * 100:.0f}% smaller" if v["bytes"] else "not smaller") + ".</li>")
            else:
                few.append(f"<b>{_e(v['lib'])}</b> ({plural(v['files'], 'file')}, {_e(size_text(v['size']))})")
        if few:
            lis.append(f"<li>Can't say yet for {', '.join(few)}: it takes {arrtool.SWAP_PAIRS_MIN} replacements by x265 in 30 "
                       "days.</li>")
        if lis:
            out.append(f"<ul>{''.join(lis)}</ul>")
        if s["libs"]:
            out.append("The search replaces a few titles a day, and not every file has a better copy. "
                       "<a href='/search'>Upgrade search →</a>")
        elif st == "empty":
            out.append("No other x264 file that the upgrade search takes in a library it covers (Managed ones).")
        aside = s.get("aside") or {}
        left = [w for w in (f"{aside.get('off'):,} not monitored" if aside.get("off") else "",
                            f"{aside.get('stays'):,} whose profile upgrades no further by score" if aside.get("stays") else "") if w]
        if left:
            out.append(f"Not counted, because the search for x264 files leaves them alone: {' and '.join(left)}.")
    return " ".join(out)


def space_need_words(res, need):
    """the sentence under the target: which steps reach it, or how much is missing"""
    if not need:
        return ""
    for k, s in enumerate(res["steps"], 1):
        if s["total"] >= need:
            first = "The first way reaches" if k == 1 else "All of them together reach" if k == len(res["steps"]) else f"The first {k} ways together reach"
            return (f"{first} {_e(size_text(need))}."
                    + (" The last of them is a guess." if s["id"] == "x264" else ""))
    return f"Everything here adds up to less: {_e(size_text(need - res['bytes']))} short of {_e(size_text(need))}."


def _storage_space(d, q):
    """Storage → Free up space. d["space"]: arrtool.space_steps' answer; q: need and unit (the target), page"""
    res = d.get("space") or {"steps": [], "bytes": 0}
    unit = q.get("unit") if q.get("unit") in ("TB", "GB") else "TB"
    need, bad = arrtool.space_target(q.get("need"), unit)
    typed = str(q.get("need") or "").strip()[:20]
    out = [f"<p class=pans><b>Up to {_e(size_text(res['bytes']))} could come back.</b><br>Surest first. A file counts once, in the "
           "first way that has it. This page adds up. The only button is on the 4K copies below, one file at a time.</p>",
           "<form method=get action='/storage' class=filters><input type=hidden name=view value=space>"
           f"<label>I need <input name=need size=6 maxlength=20 inputmode=decimal value='{_e(typed)}'"
           + (" aria-invalid=true aria-describedby=needbad" if bad else "") + "></label> "
           + _storage_select("unit", [("TB", "TB"), ("GB", "GB")], unit, "Unit") + "<button>Show</button></form>"
           + (f"<p class=warn id=needbad>{_e(bad)}</p>" if bad else ""),
           f"<p id=need><b>{space_need_words(res, need)}</b></p>" if need else ""]
    trs, met = [], False
    for s in res["steps"]:
        name, sure, _job = SPACE_WORDS[s["id"]]
        ok = s["state"] == "ok"
        amount = (("at least " if s.get("least") else "") + size_text(s["bytes"])) if ok else "0 GB"
        here = bool(need) and not met and s["total"] >= need
        met = met or here
        age = f"<div class=mut>From {when_text(s['at'])}.</div>" if s["state"] not in ("missing", "damaged", "earlier") and s["at"] else ""
        trs.append(f"<tr><td><b>{_e(name)}</b><div>{_space_step_words(s, d)}</div>{age}</td>"
                   f"<td class=num>{_e(amount)}</td><td class=num>{_e(size_text(s['total']))}"
                   + (f"<div class=mut>reaches {_e(size_text(need))}</div>" if here else "")
                   + f"</td><td>{_e(sure) if ok else 'adds nothing'}</td></tr>")
    out.append("<section><table><tr><th>Way</th><th class=num>Space</th><th class=num>So far</th><th>How sure</th></tr>"
               + "".join(trs) + "</table></section>")
    out.append(_space_uhd_list(next((s for s in res["steps"] if s["id"] == "uhd"), None), d, q, need and typed, unit))
    out.append(asked_never_played_html(d.get("quiet")))
    out.append("<details class=hfold><summary>About these numbers</summary>" + help_list([
        "Up to: a file that a torrent still seeds, or that is linked somewhere else, frees nothing when it is deleted.",
        "The space comes back on the disk the file is on.",
        "A play counts for both copies of a title: the watch history knows the title, not which file was played. A title is "
        "listed only when each media server connected here has it under its TMDB or TVDB id, so its plays there could be checked.",
        "An HD copy counts only when Radarr or Sonarr measured 720p or more and its quality isn't a cinema recording, a "
        "screener, SD or unknown.",
        f"A report older than {arrtool.SPACE_OLD_DAYS} days adds nothing.",
        "x264 files: the size your own x264 files lost when x265 replaced them, over the last 30 days, in the same library."])
        + "</details>")
    return "".join(out)


def asked_never_played_html(q):
    """1.3.0 (I5-5): one line: how many requested titles nobody has played, and their size (arrtool quiet_titles). No name of
    who asked. "" without Seerr or a watch history"""
    a = q.get("asked") if isinstance(q, dict) and not q.get("why") and isinstance(q.get("asked"), dict) else None
    if not a or a.get("why") == "off":
        return ""
    rules = "<a href='/leaving-soon#rules'>Leaving Soon's rules</a> can pick titles like these."
    if a.get("why"):
        return f"<p class=mut id=asked>Requested titles nobody has played: not known, Seerr wasn't read ({_e(a['why'])}).</p>"
    n, unsure = _int(a.get("titles")), _int(a.get("unsure"))
    more = f" {plural(unsure, 'more')[:-1] if unsure != 1 else '1 more'} can't be told: the watch history doesn't cover it all." if unsure else ""
    return (f"<p id=asked><b>{plural(n, 'requested title')}, {_e(size_text(_int(a.get('bytes'))))}, {'has' if n == 1 else 'have'} never been played.</b> "
            f"In the library for {arrtool.IDLE_WAIT_DAYS} days or more.{more} {rules}</p>" if n else
            f"<p class=mut id=asked>No requested title is known to be unplayed.{more}</p>" if unsure else "")


BACKUP_WHY = collections.OrderedDict([("manual", "imported by hand"), ("picked", "picked by hand in a search"), ("keep", "in Keep")])
BACKUP_PAGE = 50


def hard_to_get(snap, files, prov):
    """1.3.0 (I5-1): the files worth a real backup: imported or picked by hand, or in Keep. snap: the last library audit's file
    list; files: the storage check's (it has the paths); prov: {library: arrtool.provenance_index}. -> {"rows": [{"lib", "item",
    "title", "season", "size", "path", "why": keys of BACKUP_WHY}], "unknown": files whose origin isn't known (not listed for
    that), "no_path": files that qualify and that the storage check has no path for}. A search that found nothing is never a
    reason: it only means no better copy"""
    paths = {(r.get("lib"), r.get("file")): r for r in (files or {}).get("files") or () if r.get("path") and r.get("file")}
    out = {"rows": [], "unknown": 0, "no_path": 0, "at": (files or {}).get("at"), "ready": bool(snap and files)}
    for n, v in ((snap or {}).get("instances") or {}).items():
        for f in v.get("files") or []:
            src = arrtool.file_provenance(prov.get(n), f.get("item"), {"dateAdded": f.get("added"), "id": f.get("fid")})
            why = [k for k, on in (("manual", src and src[2] == "manual"), ("picked", src and src[2] == "InteractiveSearch"),
                                   ("keep", arrtool.variant_of(f.get("profile")) == "Keep")) if on]
            out["unknown"] += int(src is None)
            r = paths.get((n, f.get("fid"))) if why else None
            if r:
                out["rows"].append({"lib": n, "item": f.get("item"), "title": str(f.get("title") or "?"), "season": f.get("season"),
                                    "size": _int(r.get("size")), "path": str(r["path"]), "why": why})
            elif why:
                out["no_path"] += 1
    out["rows"].sort(key=lambda r: (r["title"].lower(), r["lib"], r["path"]))
    return out


def hard_to_get_view(svc):
    """hard_to_get of the saved reports, worked out again only when one of them changed. No app is called"""
    sd = svc.state_dir
    stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in
                  (os.path.join(sd, x) for x in ("snapshot-files.json.gz", arrtool.STORAGE_FILES, arrtool.PROV_FILE)))

    def build():
        prov = arrtool.load_provenance(type("M", (), {"state_dir": sd})())
        return hard_to_get(svc._files_snapshot(), svc.storage_files(), {n: arrtool.provenance_index(c) for n, c in prov.items() if isinstance(c, dict)})
    return svc._view_cached("backup", "", stamp, build)


def _storage_backup(d, q):
    """Storage → Hard to get again: d["backup"] (hard_to_get), a page at a time, and the whole list as a download"""
    b = d.get("backup") or {"rows": [], "unknown": 0, "no_path": 0, "ready": False}
    rows, libs = b["rows"], d.get("libs") or {}
    if not b["ready"]:
        return ("<p class=mut>This needs two reports: the library audit and the storage check. Run <b>audit</b> and <b>storage-audit</b> on "
                "<a href='/system/tasks'>Tasks</a>, then come back.</p>")
    notes = [x for x in (
        f"{plural(b['unknown'], 'file')} with an unknown origin: imported before the history that was read. Only Keep puts one of those here." if b["unknown"] else "",
        f"{plural(b['no_path'], 'file')} left out: the storage check hasn't seen {'it' if b['no_path'] == 1 else 'them'} yet." if b["no_path"] else "",
        "Not checked: whether a file's indexer is gone.",
        "A search that found nothing doesn't put a file here. It only means that no better copy was found.") if x]
    foot = "<details class=hfold open><summary>About this list</summary>" + help_list(notes) + "</details>"
    if not rows:
        return ("<p class=mut>No file is known to have been imported or picked by hand, and no title with a file is in "
                "Keep.</p>") + foot
    pages = max(1, -(-len(rows) // BACKUP_PAGE))
    p = min(max(1, _int(q.get("page", 1)) or 1), pages)
    trs = "".join(f"<tr><td>{title_link(title_words(r['title'], None, r['season']), r['lib'], r['item'], libs)}<div class=mut>{_e(r['path'])}</div></td>"
                  f"<td>{_e(r['lib'])}</td><td class=num>{_e(size_text(r['size']))}</td><td>{', '.join(f'<span class=nw>{_e(BACKUP_WHY[k])}</span>' for k in r['why'])}</td></tr>"
                  for r in rows[(p - 1) * BACKUP_PAGE:p * BACKUP_PAGE])
    pg = pager(lambda n: page_url("/storage", view="backup", page=n), p, pages)
    return (f"<section><h2>Hard to get again</h2><p><b>{plural(len(rows), 'file')}, {_e(size_text(sum(r['size'] for r in rows)))}.</b> "
            "Files you chose yourself, so worth a real backup.</p>"
            f"<p><a href='{_e(page_url(STORAGE_COPY_PATH, view='backup'))}' download>Download the list</a> <span class=mut>One path a line, as Radarr and "
            "Sonarr see it, for <code>rsync --files-from</code> or <code>restic --files-from-verbatim</code>. Needs the owner's login.</span></p>"
            f"{pg}<table><tr><th>Title</th><th>Library</th><th class=num>Size</th><th>Why</th></tr>{trs}</table>{pg}</section>{foot}")


def delete_copy_form(r, back, libs):
    """**Delete this copy…** of one movie's file (a row of the storage report's file list): the same delete-file with
    after=unmonitor on Copies and on Free up space, so one gate, one red confirm and one file a press"""
    n = str(r.get("lib"))
    if n not in libs or _int(r.get("item")) <= 0 or _int(r.get("file")) <= 0:
        return "<span class=mut>not in this tool's config</span>" if n not in libs else ""
    if isinstance(r.get("shared"), list) and r["shared"]:
        return f"<span class=mut>the same file as in {_e(', '.join(str(x) for x in r['shared']))}</span>"
    return act_form({"do": "delete-file", "instance": n, "item": str(_int(r["item"])),
                     "file": str(_int(r["file"])), "after": "unmonitor",
                     "title": f"{_row_title(r)} in {n}"[:200],
                     "path": short_path(r.get("path"))[:400], "fname": arrtool._base_name(r.get("path")),
                     "label": "Delete this copy…"}, back, "small")


def _space_uhd_acts(t, rows, libs):
    """a 4K copy's way to act (1.3.0): a movie's comparison on Copies and its Delete this copy…. The button only when the
    file list has that very file, one for the title, and the HD copy's file could be checked on the disk"""
    if (libs.get(t.get("lib")) or {}).get("app") != "radarr":
        return "<span class=mut>delete it in Sonarr</span>"
    mine = [r for r in rows if r.get("lib") == t.get("lib") and r.get("item") == t.get("item") and r.get("app") == "radarr"]
    if len(mine) != 1 or [mine[0].get("file")] != [f[0] for f in t["files"]]:
        return "<span class=mut>changed since the list was made</span>"
    r, out = mine[0], []
    if _int(r.get("tmdb")) > 0:
        fid = f"cp-radarr-{_int(r['tmdb'])}"
        href = page_url("/storage", view="copies", q=filter_q(r.get("title")), show4k="1", open=fid) + "#" + fid
        out.append(f"<a class=nw href='{_e(href)}'>Compare →</a>")
    if t.get("unchecked"):
        out.append("<span class=mut>open the HD copy first</span>")
    else:
        out.append(delete_copy_form(r, "/storage?view=space", libs))
    return " ".join(out)


def _space_uhd_list(s, d, q, need, unit):
    """the 4K copies themselves, the biggest first, and how many were left out and why"""
    if not s or s["state"] in ("missing", "damaged", "old", "earlier", "off", "unknown"):
        return ""
    k = s["kept"]
    left = [f"{n:,} {w}" for n, w in ((_int(k.get("played")), "played"), (_int(k.get("new")), "with a newer 4K file"),
                                       (_int(k.get("episodes")), "where the HD copy may lack an episode"),
                                       (_int(k.get("one_file")), "that is one file in both libraries"),
                                       (_int(k.get("poor")), "where the other copy isn't sure to be a good HD copy"),
                                       (_int(k.get("unmatched")), "whose plays couldn't be checked"),
                                       (_int(k.get("unread")), "that couldn't be read")) if n]
    notes = ((f"<p class=mut>Pairs of a 4K and an HD copy left out: {_e(', '.join(left))}.</p>" if left else "")
             + (f"<p class=mut>Not read: {_e(', '.join(s['not_read']))}.</p>" if s["not_read"] else ""))
    ts = s["titles"]
    if not ts:
        return notes
    blind = sorted({str(t.get("hd")) for t in ts if t.get("unchecked")})
    if blind:
        notes = (f"<p class=warn>Optimizearr can't check that the HD copies in {_e(' and '.join(blind))} are on the disk, because no storage "
                 "folder is set for them. Open the title there first, or <a href='/settings?tab=general#folders'>set the storage folders</a>."
                 "</p>") + notes
    pages = max(1, -(-len(ts) // SPACE_UHD_PAGE))
    p = min(max(1, _int(q.get("page", 1)) or 1), pages)
    libs = d.get("libs") or {}
    trs = "".join(f"<tr><td>{title_link(title_words(t.get('title'), t.get('year')), t.get('lib'), t.get('item'), libs)}</td>"
                  f"<td>{_e(t.get('lib'))}</td><td class=num>{_e(size_text(t['bytes']))}</td><td>{_e(t.get('hd'))}{f", {t['hd_res']}p" if t.get('hd_res') else ''}</td>"
                  f"<td>{_e('last play ' + t['last'] if t.get('last') else 'no play since ' + str(s['since']))}</td>"
                  f"<td>{_space_uhd_acts(t, d.get('uhd_files') or (), libs)}</td></tr>"
                  for t in ts[(p - 1) * SPACE_UHD_PAGE:p * SPACE_UHD_PAGE])
    pg = pager(lambda n: page_url("/storage", view="space", need=need, unit=unit if need else None, page=n) + "#uhd", p, pages)
    return (f"<section id=uhd><h2>4K copies nobody played</h2><p>{plural(len(ts), 'title')}, {_e(size_text(s['bytes']))}.</p><p>"
            "<b>Delete this copy…</b> asks first: Radarr deletes that one 4K file (into its Recycle Bin if it has one) and "
            "unmonitors the movie there, so it isn't downloaded again. The HD copy stays. A series is deleted in Sonarr.</p>"
            f"{pg}<table><tr><th>Title</th><th>4K copy in</th><th class=num>Size</th><th>HD copy in</th>"
            f"<th>Plays</th><th></th></tr>{trs}</table>{pg}{notes}</section>")
