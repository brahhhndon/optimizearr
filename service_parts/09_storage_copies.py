# ================================================================= Dated copies of the file list (1.2.0)
# The weekly storage check keeps its list of every library file as a dated copy too (arrtool.keep_storage_copy), for the
# day a disk dies: which files were there. This part lists them, hands one out and compares one with the current list
# (1.2.7, I4-2). It only reads: no form, no button, no search, and nothing here removes one.
STORAGE_COPY_PATH = "/storage/copy"


def storage_copy_size(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def storage_copies_html(copies):
    """the fold that lists them. copies: arrtool.storage_copies(state_dir), newest first; "" when there are none"""
    if not copies:
        return ""
    kept = sum(c["kept"] for c in copies)
    rows = "".join(
        f"<tr><td>{_e(c['at'][:16].replace('T', ' '))}</td><td>{storage_copy_size(c['size'])}</td>"
        f"<td>{'kept for good: files were gone after it' if c['kept'] else ''}</td>"
        f"<td><a href='{_e(page_url(STORAGE_COPY_PATH, name=c['name']))}' download "
        f"aria-label='Download the file list of {_e(c['at'][:16].replace('T', ' '))}'>Download</a></td>"
        f"<td><a href='{_e(page_url(STORAGE_COPY_PATH, name=c['name'], view='gone'))}' "
        f"aria-label='Compare the file list of {_e(c['at'][:16].replace('T', ' '))} with now'>Compare with now</a></td></tr>"
        for c in copies)
    return ("<details class=hfold id=file-list-copies><summary>Older file lists: "
            + _e(plural(len(copies), "copy", "copies")) + (f", {kept} kept for good" if kept else "")
            + "</summary><p class=mut>Each weekly storage check also keeps its list of every library file here, so "
            f"after a disk dies you can see what was on it. One copy a week stays for {arrtool.STORAGE_COPIES_KEEP} weeks, "
            "and the newest one. When a library has lost "
            f"{arrtool.STORAGE_COPIES_LOSS} files or more, the copy from before is kept for good, up to "
            f"{arrtool.STORAGE_COPIES_KEPT_MAX} of them. To remove one of those, delete the file in "
            f"<code>state/{arrtool.STORAGE_COPIES_DIR}</code>. <b>Compare with now</b> lists the titles and seasons that have "
            "fewer files today. Both links need the owner's login.</p>"
            "<table><tr><th>made</th><th>size</th><th>note</th><th><span class=sr>Download</span></th>"
            "<th><span class=sr>Compare</span></th></tr>"
            + rows + "</table></details>")


def storage_copy_get(handler, q, role):
    """GET /storage/copy?name=: one copy as a download, for the owner's login only. name: one of the list, never a path.
    view=gone: what is gone since then, as a page, or as a file with fmt="""
    if role == "viewer":
        return handler._send(403, "viewer login: only the owner's login can download a file list\n")
    if role != "admin":
        return handler._need_login()
    name = q.get("name")
    if q.get("view") == "backup":                    # 1.3.0 (I5-1): Storage → Hard to get again, as a list of paths
        body = "".join(r["path"] + "\n" for r in hard_to_get_view(handler.service)["rows"] if "\n" not in r["path"])
        return handler._send(200, body, "text/plain; charset=utf-8", extra={
            "Content-Disposition": 'attachment; filename="optimizearr-hard-to-get-again.txt"'})
    if q.get("view") == "gone":
        return storage_gone_get(handler, q, name)
    data = arrtool.read_storage_copy(handler.service.state_dir, name) if isinstance(name, str) else None
    if data is None:
        return handler._send(404, "no such copy\n")
    return handler._send(200, data, "application/gzip",
                         extra={"Content-Disposition": f'attachment; filename="optimizearr-{name}"'})


STORAGE_GONE_PAGE = 50
STORAGE_GONE_COLS = (("library", "lib"), ("title", "title"), ("year", "year"), ("season", "season"), ("files_then", "then"),
                     ("files_now", "now"), ("bytes_then", "size_then"), ("bytes_now", "size_now"))
STORAGE_GONE_LOCK = threading.Lock()          # both lists are read whole: one comparison at a time
STORAGE_GONE_WAIT = 5                         # seconds a second one waits for it, then it is asked to come back
STORAGE_GONE_LAST = {}                        # the last one, for its other pages and its download


def storage_gone_read(state_dir, name, held=None):
    """arrtool.storage_gone of one copy, with "at" (the copy's) and "now_at"; or {"why": words} when it can't be told. One at
    a time, and the last answer is kept until the current list changes. held: Service.storage_files_held, the current list
    when the Storage page has it in memory (else it is read here, and only the fields the comparison needs)"""
    try:
        st = os.stat(os.path.join(state_dir, arrtool.STORAGE_FILES))
        key = (state_dir, name, st.st_mtime_ns, st.st_size)
    except OSError:
        return {"why": "There is no current file list. The storage check makes one."}
    if not STORAGE_GONE_LOCK.acquire(timeout=STORAGE_GONE_WAIT):
        return {"why": "A comparison is running. Try again in a minute."}
    try:
        if STORAGE_GONE_LAST.get("key") == key:
            return STORAGE_GONE_LAST["got"]
        then = arrtool.storage_copy_files(state_dir, name)
        if then is None:
            return {"why": "This copy can't be read: the file is damaged."}
        now_ = held and held() or arrtool.read_storage_files(state_dir, slim=True)
        if now_ is None:
            return {"why": "The current file list can't be read. The next storage check makes a new one."}
        a, b = local_dt(then["at"]), local_dt(now_["at"])
        if not a or not b:
            return {"why": "One of the two lists doesn't say when it was made, so they can't be compared."}
        if a > b:
            return {"why": "The current file list is older than this copy, so it can't show what is gone since."}
        got = {"why": "This copy is the current list itself: nothing newer to compare it with yet."} if a == b else \
            dict(arrtool.storage_gone(then, now_), at=then["at"], now_at=now_["at"])
        STORAGE_GONE_LAST.update(key=key, got=got)
        return got
    finally:
        STORAGE_GONE_LOCK.release()


def storage_gone_get(handler, q, name):
    """the comparison's page or file. The owner's login was asked for before this"""
    sd = handler.service.state_dir
    c = next((c for c in arrtool.storage_copies(sd) if c["name"] == name), None) if isinstance(name, str) else None
    if c is None:
        return handler._send(404, "no such copy\n")
    got = storage_gone_read(sd, name, handler.service.storage_files_held)
    if q.get("fmt") in EXPORT_FORMATS:
        if got.get("why"):
            return handler._send(409, got["why"] + "\n")
        body, ctype = export_body(got["rows"], STORAGE_GONE_COLS, q["fmt"])
        return handler._send(200, body, ctype, extra={
            "Content-Disposition": f'attachment; filename="optimizearr-gone-since-{c["at"][:10]}.{q["fmt"]}"'})
    return handler._send(200, render_storage_gone(c, got, q), "text/html; charset=utf-8")


def render_storage_gone(c, got, q):
    """what is gone since a dated copy. c: arrtool.storage_copies' entry; got: storage_gone_read's"""
    day = _e(c["at"][:16].replace("T", " "))
    out = ["<p class=backl><a href='/storage?view=hogs#file-list-copies'>← Back to Storage</a></p>", f"<section><h2>Gone since {day}</h2>"]
    done = lambda: page("Storage", "".join(out) + "</section>", current="/storage", doc_title="Gone since · Storage")  # noqa: E731
    if got.get("why"):
        out.append(f"<p class=mut>{_e(got['why'])}</p>")
        return done()
    rows, libs = got["rows"], got["libs"]
    for n, (files, titles) in sorted(libs.items(), key=lambda x: (-x[1][0], x[0])):
        if files:
            out.append(f"<p class=warn><b>{_e(n)}</b>: {plural(titles, 'title has', 'titles have')} fewer files, {files:,} in all. "
                       "Files added elsewhere aren't counted.</p>")
    same = [_e(n) for n, v in sorted(libs.items()) if not v[0]]
    if same:
        out.append(f"<p class=ok>No title has fewer files in {', '.join(same)}.</p>")
    for ns, words in ((got["not_now"], "not read for the current list, or no longer in the config"), (got["not_then"], f"not read on {day}"),
                      (got["part"], "too large for the list, which holds only a part of it")):
        if ns:
            out.append(f"<p class=mut><b>Not compared:</b> {', '.join(_e(n) for n in ns)} ({words}).</p>")
    missing = got.get("missing") or {}
    if missing:
        out.append("<p class=mut><b>Counted as not there:</b> " + ", ".join(f"{plural(v, 'file')} of {_e(n)}" for n, v in sorted(missing.items()))
                   + " that Radarr or Sonarr still lists, but the storage check didn't find on the disk.</p>")
    out.append(f"<p class=mut>Compared with the last storage check ({when_text(got['now_at'])}). This counts the files Radarr and Sonarr "
               "knew, not the disk: the check looks there only for titles that two libraries have. A title you deleted, moved to another "
               "library, or renamed when the list has no TMDB or TVDB id for it, or episodes moved to another season, look the same as lost ones. An upgraded file is no loss. "
               "A new episode, or a double episode that was split in two, can hide a lost one of the same season.</p>")
    if rows:
        pages = -(-len(rows) // STORAGE_GONE_PAGE)
        p = min(max(1, _int(q.get("page")) or 1), pages)
        href = lambda n: page_url(STORAGE_COPY_PATH, name=c["name"], view="gone", page=n if n > 1 else None)  # noqa: E731
        trs = "".join(
            f"<tr><td>{_e(r['title'])}{f' ({r['year']})' if isinstance(r['year'], int) else ''}"
            + (f"<div class='mut small'>{'Specials' if r['season'] == 0 else f'Season {r['season']}'}</div>" if r["season"] is not None else "")
            + f"</td><td>{_e(r['lib'])}</td><td class=num>{r['then']:,}</td><td class=num>{r['now']:,}</td>"
            f"<td class=num>{size_text(r['size_then'])}</td><td class=num>{size_text(r['size_now']) if r['now'] else '0 GB'}</td></tr>"
            for r in rows[(p - 1) * STORAGE_GONE_PAGE:p * STORAGE_GONE_PAGE])
        out.append(export_links(STORAGE_COPY_PATH, name=c["name"], view="gone")
                   + "<table><tr><th>title</th><th>library</th><th class=num>files then</th><th class=num>files now</th>"
                   "<th class=num>size then</th><th class=num>size now</th></tr>" + trs + "</table>" + pager(href, p, pages))
    return done()
