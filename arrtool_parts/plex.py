# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= Plex, read-only
PLEX_KEYS = {"url", "token_env", "path_map", "min_age_hours", "timeout", "sections", "watch_history"}
PLEX_TOKEN_ENV = "PLEX_TOKEN"
PLEX_PAGE = 2000


class PlexUnsure(UnclearAnswer):
    """a write with no clear answer: Plex (Jellyfin, Emby) may or may not have applied it"""


class PlexStatusPage(PlexUnsure):
    """the answer was a bare status page: Plex's own, or a proxy's"""


class PlexNoAnswer(RuntimeError):
    """a read Plex didn't answer: it is off, or restarting (which it also says with a 502, 503 or 504)"""


PLEX_FIRST_WAITS = (10, 20)     # seconds between tries of a job's first read of Plex: a restart is over by then


def plex_answers(pc, sleep=None):
    """a job's first read of Plex, tried again after PLEX_FIRST_WAITS while nothing answers (a restart or an update);
    any other error is the next read's to say"""
    for wait in (*PLEX_FIRST_WAITS, None):
        try:
            return pc.get("/library/sections")
        except PlexNoAnswer as e:
            if wait is None:
                return None
            print(f"  Plex didn't answer ({redact(e)}): trying again in {wait} s", flush=True)
            (sleep or time.sleep)(wait)
        except RuntimeError:
            return None


class _PlexRedirect(_NoWriteRedirect):
    """Plex requests carry the token in a header, and urllib copies headers onto a redirect: one to another host is
    refused (as is any redirected write)"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() not in ("http", "https"):
            raise urllib.error.HTTPError(req.full_url, code, "Plex redirected to a non-http address; refused", headers,
                                         fp)
        if urllib.parse.urlsplit(newurl).netloc.lower() != urllib.parse.urlsplit(req.full_url).netloc.lower():
            raise urllib.error.HTTPError(req.full_url, code, "Plex redirected to another host; refused (set plex.url "
                                         "to the final address)", headers, fp)
        if urllib.parse.urlsplit(req.full_url).scheme == "https" and urllib.parse.urlsplit(newurl).scheme != "https":
            raise urllib.error.HTTPError(req.full_url, code, "redirected from https to http; refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_PLEX_OPENER = named_opener(_PlexRedirect)


class PlexClient:
    """GETs, plus the edit plex-addedat makes (put) and leaving-soon's collection membership writes (write). The token goes in a header, never the URL, and is read from
    the variable token_env names (default PLEX_TOKEN); errors name the path only."""

    def __init__(self, conf):
        self.url = conf["url"].rstrip("/")
        env = conf.get("token_env") or PLEX_TOKEN_ENV
        self.token = os.environ.get(env) or ""
        if not self.token:
            die(f"environment variable {env} (the Plex token) is not set")
        add_secret(self.token)
        self.timeout = conf.get("timeout") or 60
        self.whole = False          # paged: a list cut short raises (Leaving Soon: nothing unread counts as "none")
        self._ls_cols = set()       # ids of the Leaving Soon collections ls_find_collection found: writes go only there

    def _open(self, path, method, params):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        req = urllib.request.Request(self.url + path + q, method=method,
                                     headers={"X-Plex-Token": self.token, "Accept": "application/json"})
        return _PLEX_OPENER.open(req, timeout=self.timeout)

    def get(self, path, **params):
        try:
            with self._open(path, "GET", params) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise (PlexNoAnswer if e.code in (502, 503, 504) else RuntimeError)(f"Plex {path}: HTTP {e.code}") from None
        except UrlLoginError as e:                    # asking again changes nothing
            raise RuntimeError(f"Plex {path}: {e}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise PlexNoAnswer(f"Plex {path}: {redact(e)}") from None
        except ValueError as e:
            raise RuntimeError(f"Plex {path}: {redact(e)}") from None
        if raw.lstrip()[:1] == b"<":                  # a login page or a proxy (Plex itself answers JSON when asked)
            raise RuntimeError("Plex " + not_json_hint("GET", path, raw))
        try:
            d = json.loads(raw or b"{}")
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise RuntimeError(f"Plex {path}: {redact(e)}") from None
        mc = d.get("MediaContainer") if isinstance(d, dict) else None
        if not isinstance(d, dict) or (mc is not None and not isinstance(mc, dict)):
            raise RuntimeError(f"Plex {path}: the answer is not a MediaContainer")
        return mc or {}

    def put(self, path, **params):
        """plex-addedat's edit, and the page's Refresh of one item (PUT /library/metadata/<id>/refresh), only. The
        answer means what write_outcome says: an HTTP error status or a login page is a refusal (RuntimeError); no
        answer, a gateway's or a cut one raises PlexUnsure: Plex may have applied it."""
        report_only_gate(f"Plex PUT {path}")
        if not re.match(r"^/library/(sections/\d+/all|metadata/\d+/refresh)\Z", path):
            raise RuntimeError(f"Plex {path}: not a write this tool makes")
        refusal = plex_put_refusal(path, params)
        if refusal:
            raise RuntimeError(f"Plex {path}: {refusal}")
        self._sent("PUT", path, params)

    def _sent(self, method, path, params):
        """send one write put() or write() let through -> its JSON, or None. A bare status page ("200 OK") raises
        PlexStatusPage: Plex's clients take any 2xx, so it may be Plex's own answer and not a proxy's"""
        try:
            with self._open(path, method, params) as r:
                raw = r.read()
                if plex_status_page(raw):
                    raise PlexStatusPage(f"Plex {path}: a bare status page answered")
                return write_answer(method, path, raw, answer_type(r))
        except PlexStatusPage:
            raise
        except urllib.error.HTTPError as e:
            raise (PlexUnsure if write_outcome(e) == "unknown" else RuntimeError)(f"Plex {path}: HTTP {e.code}"
                                                                                  ) from None
        except BadAnswer as e:
            raise (PlexUnsure if write_outcome(e) == "unknown" else RuntimeError)(f"Plex {redact(e)}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise PlexUnsure(f"Plex {path}: {redact(e)}") from None

    def write(self, method, path, **params):
        """leaving-soon's collection writes only (ls_plex_write checks the method and path). Same answers as put;
        a redirected write is refused by _PlexRedirect. -> the MediaContainer of the answer, or {}"""
        report_only_gate(f"Plex {method} {path}")
        if method not in ("POST", "PUT", "DELETE"):
            raise RuntimeError(f"Plex {path}: {method} is not a write this tool makes")
        # the gate lives here too, not only in the caller: any new caller gets the same three collection shapes
        if not any(method == m and rx.match(path) for m, rx in _LS_WRITES):
            raise RuntimeError(f"Plex {path}: {method} is not a write this tool makes")
        refusal = ls_plex_write_refusal(method, path, params, self._ls_cols)
        if refusal:
            raise RuntimeError(f"Plex {path}: {refusal}")
        d = self._sent(method, path, params)
        return (d.get("MediaContainer") if isinstance(d, dict) else None) or {}

    def metadata(self, rk):
        """-> {addedAt, locked} of one movie or episode"""
        md = (self.get(f"/library/metadata/{rk}").get("Metadata") or [{}])[0]
        locked = any((f or {}).get("name") == "addedAt" and str((f or {}).get("locked")).lower() in ("1", "true")
                     for f in md.get("Field") or [])
        return {"addedAt": _ts(md.get("addedAt")), "locked": bool(locked), "title": md.get("title")}

    def paged(self, path, **params):
        """every row of a paged list. whole (Leaving Soon's client, ls_client): an answer without its list, or one that
        stops short of its own total, raises instead of reading as "that is all\""""
        start, first = 0, None
        while True:
            mc = self.get(path, **dict(params, **{"X-Plex-Container-Start": start, "X-Plex-Container-Size": PLEX_PAGE}))
            rows = plex_rows(mc, path) if self.whole else mc.get("Metadata") or []
            if rows and rows[0] == first:             # 1.3.0: a proxy that drops the page numbers would never end
                raise RuntimeError(f"Plex {path}: it sent the same page twice. A proxy or cache in between may drop the page numbers")
            first = rows[0] if rows else None
            yield from rows
            start += len(rows)
            total = mc.get("totalSize")
            if self.whole and not rows and isinstance(total, int) and start < total:
                raise RuntimeError(f"Plex {path}: the list stopped at {start} of {total} items")
            # Plex may return fewer rows than asked for (a capped page size): with totalSize known, that's the
            # total that ends it; only without one does a short page
            if not rows or (start >= total if isinstance(total, int) else len(rows) < PLEX_PAGE):
                return


def plex_status_page(raw):
    """whether an answer is a small web page that says only OK, with nothing to sign in to"""
    t = (raw or b"")[:1025].decode(errors="replace")
    return len(raw or b"") <= 1024 and t.lstrip()[:1] == "<" and "<html" in t.lower() and \
        re.sub(r"<[^>]*>", " ", t).split() in (["OK"], ["200", "OK"], ["OK", "200", "OK"], ["200", "OK"] * 2) and \
        not re.search(r"<(?:form|input|script|a|meta|iframe)\b", t, re.I)


def plex_rows(mc, path, *keys):
    """the rows of one Plex answer. An empty list has size 0 (and often no Metadata at all); an answer without its list
    that doesn't say so raises: it is never "none"."""
    rows = next((mc[k] for k in ("Metadata",) + keys if isinstance(mc.get(k), list)), None)
    if rows is None and mc.get("size") != 0:
        raise RuntimeError(f"Plex {path}: the answer has no list")
    return [x for x in rows or [] if isinstance(x, dict)]


def plex_map(path, pmap):
    """a Plex path in the arrs' terms (longest prefix first)"""
    for k in sorted(pmap or {}, key=len, reverse=True):
        if k.startswith("_"):
            continue
        if path == k or path.startswith(k.rstrip("/") + "/"):
            return pmap[k].rstrip("/") + path[len(k.rstrip("/")):]
    return path


def _under(path, roots):
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def plex_item_id(m):
    """an id that survives Plex re-creating the item: the first external guid, else Plex's own key"""
    ids = sorted(g.get("id") for g in m.get("Guid") or [] if isinstance(g, dict) and g.get("id"))
    ext = [x for x in ids if re.match(r"^(tmdb|tvdb|imdb)://", x)]
    return (ext or ids or [f"rk:{m.get('ratingKey')}"])[0]


def _ms_secs(v, per):
    """a media server's duration (Plex: milliseconds, Jellyfin/Emby: 100 ns ticks) -> seconds, or None"""
    return round(v / per, 1) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def plex_library(pc, pmap):
    """-> (sections [{key, title, type, roots, agent}], files {arr path: item}, items [movie/episode dicts])"""
    if isinstance(pc, MediaServerClient):
        return ms_library(pc, pmap)
    secs, files, items = [], {}, []
    got = pc.get("/library/sections")
    whole = getattr(pc, "whole", False)
    for d in plex_rows(got, "/library/sections", "Directory") if whole else got.get("Directory") or []:
        if d.get("type") not in ("movie", "show"):
            continue
        roots = [plex_map(x.get("path") or "", pmap) for x in d.get("Location") or [] if x.get("path")]
        secs.append({"key": d.get("key"), "title": d.get("title"), "type": d.get("type"), "roots": roots,
                     "agent": str(d.get("agent") or "")[:80]})
        for m in pc.paged(f"/library/sections/{d.get('key')}/all", type=1 if d["type"] == "movie" else 4,
                          includeGuids=1):
            # 1.3.0: Plex's own optimized copies (proxyType 42) are no second version and no file of an app
            media = [x for x in m.get("Media") or [] if str(x.get("proxyType") or "") != "42"]
            parts = [plex_map(p.get("file") or "", pmap) for x in media for p in x.get("Part") or [] if p.get("file")]
            # 1.0.8: Plex's duration (ms) of each file: the part's, else its version's, else the item's
            durs = {plex_map(p.get("file") or "", pmap): _ms_secs(p.get("duration") or x.get("duration")
                                                                  or m.get("duration"), 1000)
                    for x in media for p in x.get("Part") or [] if p.get("file")}
            it = {"id": plex_item_id(m), "kind": d["type"], "section": d.get("title"),
                  "rk": str(m.get("ratingKey") or ""), "section_key": str(d.get("key") or ""),
                  "title": m.get("grandparentTitle") or m.get("title"), "year": m.get("year"),
                  "episode": (f"S{m.get('parentIndex', 0):02d}E{m.get('index', 0):02d}" if d["type"] == "show"
                              else None),
                  "guid": m.get("guid") or "", "external": bool(m.get("Guid") or _legacy_guid(m.get("guid"))),
                  "viewed": bool(m.get("viewCount")), "versions": len(media), "files": parts,
                  "secs": {k: v for k, v in durs.items() if v}}
            items.append(it)
            for f in parts:
                files[f] = it
    return secs, files, items


def disk_looker(model):
    """-> look(path, roots): is this file (a path in the arrs' terms) on the disk? True or False from a listing of its
    folder, None when that can't be told (1.1.3, J-02): no storage.path_map, a path outside it, a Usenet folder, or a
    library root (roots: the arrs') that can't be read or is empty (a share that isn't mounted). Lists folders only"""
    sc = _storage_conf(model) if model is not None else None
    pm, last, tops = (sc or {}).get("path_map") or {}, {}, {}
    forbid = usenet_client_dirs(model.c) if pm else []

    def look(path, roots):
        lp = _map_path(path, pm) if pm else None
        root = next((r for r in sorted(roots, key=len, reverse=True) if _under(path, [r])), None)
        top = _map_path(root.rstrip("/"), pm) if root and lp else None
        if not top or usenet_forbidden(lp, forbid):
            return None
        if top not in tops:
            try:
                tops[top] = bool(os.listdir(top))
            except OSError:
                tops[top] = False
        if not tops[top]:
            return None
        d, base = os.path.split(os.path.normpath(lp))
        if d not in last:
            last.clear()                       # the paths come folder by folder: one listing is kept
            try:
                last[d] = frozenset(os.listdir(d))
            except (FileNotFoundError, NotADirectoryError):
                last[d] = frozenset()          # the folder went with the file
            except OSError:
                last[d] = None
        return None if last[d] is None else base in last[d]
    return look


def _episodes_named(path):
    """{(season, episode)} a file or release name holds (S02E03, S02E03E04, and every one of S02E03-E05 or S02E03-05)"""
    return set(episodes_in_name(os.path.basename(str(path or ""))))


def unmanaged_rows(found, titles):
    """the files a media server plays that are on the disk and that no Radarr/Sonarr has, one row per title: found:
    [(path, media server item)]; titles: {the title's folder: {"instance", "id", "title", "files": [its paths]}}.
    "why": "no-title" (no Radarr/Sonarr title has that folder), "second" (the title's file for that episode, or movie,
    is another one) or "not-matched" (the title is there, this file isn't matched to it)"""
    rows = collections.OrderedDict()
    for path, it in found:
        d = os.path.dirname(path)
        while d and d not in titles and d != os.path.dirname(d):
            d = os.path.dirname(d)
        t = titles.get(d)
        # 1.1.3 (MEDIA-3): "second" by the Storage check's own rule, so the two never disagree about one file
        why = "no-title" if t is None else "second" if second_copy_of(
            path, t["files"], it["kind"] == "movie", t.get("title") or it.get("title"), t.get("year"), t.get("ids"), d,
            t.get("cuts")) else "not-matched"
        r = rows.setdefault((it["section"], it["title"], why), {
            "section": it["section"], "section_key": it["section_key"], "title": it["title"], "why": why,
            "year": it["year"] if it["kind"] == "movie" else it.get("show_year"),
            "instance": t["instance"] if t else None, "id": t["id"] if t else None, "count": 0, "files": []})
        r["count"] += 1
        if len(r["files"]) < 50:
            r["files"].append(path)
    return list(rows.values())


def version_titles(files, own):
    """1.1.3 (MEDIA-1): the Radarr titles the files of one media server item belong to (own: {path: title}), one per
    movie (its TMDB id: the same movie in two libraries is one title) -> ([titles], how many files no title has)"""
    out, loose = collections.OrderedDict(), 0
    for f in files:
        t = own.get(f)
        if t is None:
            loose += 1
        else:
            out.setdefault(t["tmdb"] or (t["instance"], t["id"]), t)
    return [{k: t[k] for k in ("instance", "id", "title", "year")} for t in out.values()], loose


MS_EMPTY_RUNS = 3              # empty answers in a row before a library that had files counts as empty


def arr_library_read(cli, app):
    """1.2.10 (S10-4): one library's (root folders, titles, [(title, file)]) for a media server check, or None when they
    didn't all come, as no root folder for a library with titles. No title at all: plex_check decides"""
    try:
        roots, lib = cli.get("/rootfolder"), cli.get("/movie" if app == "radarr" else "/series")
        if not isinstance(roots, list) or not isinstance(lib, list):
            return None
        roots = [r["path"] for r in roots if isinstance(r, dict) and r.get("path")]
        if lib and not roots:
            return None
        return roots, lib, list(iter_files(cli, app, lib))
    except (RuntimeError, OSError, ValueError):
        return None


def keep_unread_rows(rep, old, unread, total):
    """the rows of the last report `old` for the libraries this run couldn't read: they stay, and are counted, as nothing
    was looked at. -> the folders those libraries had then"""
    was = old.get("instances") if isinstance(old.get("instances"), dict) else {}
    roots = [r for n in unread if isinstance(was.get(n), dict) for r in was[n].get("roots") or []]

    def rows(k):
        return [r for r in old.get(k) or [] if isinstance(r, dict)]
    rep["missing"] += [r for r in rows("missing") if r.get("instance") in unread]
    kept = [r for r in rows("stale") if _under(str(r.get("path") or ""), roots)]
    rep["stale"] += kept
    total["stale"] += len(kept)
    rep["unmanaged"] += [r for r in rows("unmanaged") if any(_under(str(f), roots) for f in r.get("files") or [])]
    if isinstance(old.get("durations"), dict):
        rep["durations"].update({p: v for p, v in old["durations"].items() if _under(p, roots)})
    return roots


def plex_check(model, clients, pc, conf, prev_watched, now_ts=None, old=None, down=()):
    """read-only cross-check of the arrs' files against Plex -> (report, watched snapshot). old: the last report, and
    down: the libraries connect() got no answer from: those, and any whose own read fails here, keep its entry"""
    now_ts = now_ts or time.time()
    pmap = conf.get("path_map") or {}
    min_age = float(conf.get("min_age_hours", 24)) * 3600
    secs, pfiles, items = plex_library(pc, pmap)
    plex_roots = [r for s_ in secs for r in s_["roots"]]
    rep = {"at": now().isoformat(timespec="seconds"), "sections": secs, "instances": {}, "missing": [], "stale": [], "unmanaged": [],
           "duplicates": [], "unmatched": [], "watched_lost": [], "durations": {}, "empty_runs": {}}
    was = old["instances"] if isinstance((old or {}).get("instances"), dict) else {}
    try:                                     # the server's own id: the page's Open in Plex needs it (no secret)
        rep["machine"] = str(pc.get("/identity").get("machineIdentifier") or "")[:80] \
            if isinstance(pc, PlexClient) else ""
    except RuntimeError:
        rep["machine"] = ""
    arr_files, arr_roots, titles, own, unread, movie_roots = set(), [], {}, {}, set(down), []
    for n, (cli, app, ver) in clients.items():
        if app not in ("radarr", "sonarr"):
            continue
        got = arr_library_read(cli, app)
        if got and not got[1] and _int0((was.get(n) or {}).get("files")):
            # it had files at the last check: "no titles" may be a start-up, until it says so MS_EMPTY_RUNS times
            empty = _int0(((old or {}).get("empty_runs") or {}).get(n)) + 1
            if empty < MS_EMPTY_RUNS:
                rep["empty_runs"][n], got = empty, None
        if got is None:
            unread.add(n)
            continue
        roots, lib, lib_files = got
        arr_roots += roots
        movie_roots += roots if app == "radarr" else []
        covered = [r for r in roots if _under(r, plex_roots) or any(_under(p, [r]) for p in plex_roots)]
        count = miss = 0
        for item in lib:
            if isinstance(item, dict) and item.get("path"):
                titles.setdefault(str(item["path"]).rstrip("/"), {"instance": n, "id": item.get("id"), "files": [],
                                                                  "title": item.get("title"), "year": item.get("year"),
                                                                  "ids": _copy_ids(item), "cuts": {}})
        for item, f in lib_files:
            path = f.get("path") or ""
            if not path:
                continue
            arr_files.add(path)
            own[path] = {"instance": n, "id": item.get("id"), "title": item.get("title"), "year": item.get("year"),
                         "tmdb": item.get("tmdbId")}
            t_ = titles.get(str(item.get("path") or "").rstrip("/"))
            if t_ is not None:
                t_["files"].append(path)
                if f.get("edition"):
                    t_["cuts"][path] = f["edition"]
            count += 1
            if not covered or not _under(path, plex_roots):
                continue
            added = parse_utc(f.get("dateAdded"))
            pit = pfiles.get(path)
            if pit is not None and runtime_suspect(f, item.get("runtime") or 0) and \
                    len(rep["durations"]) < MS_DURATIONS_MAX and (pit.get("secs") or {}).get(path):
                # 1.0.8: the server's duration of a file the arr says runs short: import-check files it as fine
                # when the server reads it full length
                rep["durations"][path] = pit["secs"][path]
            if path not in pfiles and (added is None or now_ts - added > min_age):
                miss += 1
                if len(rep["missing"]) < 500:
                    rep["missing"].append({"instance": n, "title": item.get("title"), "year": item.get("year"),
                                           "path": path, "id": item.get("id"), "size": f.get("size")})
        # roots: the library's root folders, so the media server cards can say which library feeds each server library
        rep["instances"][n] = {"app": app, "files": count, "missing": miss, "in_plex_roots": bool(covered),
                               "roots": [str(r) for r in roots][:20]}
    # live re-check system-11: every list keeps its first 500 rows, but its count is all of them ("stale 500" was the
    # cap, read as the number found)
    total = collections.Counter()
    rep["not_read"] = sorted(unread)
    unread_roots = keep_unread_rows(rep, old or {}, unread, total)
    movie_roots += [r for n in unread for r in (((old or {}).get("instances") or {}).get(n) or {}).get("roots") or []
                    if old["instances"][n].get("app") == "radarr"]
    keep_last(model, old, rep["instances"], sorted(unread))
    look, there = disk_looker(model), []
    for path, it in sorted(pfiles.items()):
        if not _under(path, arr_roots) or path in arr_files or _under(path, unread_roots):
            continue
        # 1.1.3 (J-02): a file that is on the disk isn't an old name: it plays, and no Radarr/Sonarr manages it
        on_disk = look(path, arr_roots)
        if on_disk:
            there.append((path, it))
            continue
        total["stale"] += 1
        if len(rep["stale"]) < 500:
            rep["stale"].append({"on_disk": on_disk, "section": it["section"], "title": it["title"], "episode": it["episode"],
                                 "year": it["year"] if it["kind"] == "movie" else it.get("show_year"),
                                 "path": path, "rk": it["rk"], "section_key": it["section_key"]})
    kept_there = sum(r.get("count") or 0 for r in rep["unmanaged"])
    rep["unmanaged"] = (rep["unmanaged"] + unmanaged_rows(there, titles))[:500]
    # 1.2.10 (F12-4): home videos match nothing by design: only a movie library that shares a folder with Radarr, and
    # that matches at all (its agent isn't "none"), has unmatched titles to fix
    matched = {str(s_.get("key") or "") for s_ in secs if not re.search(r"\bnone\b", s_.get("agent") or "")
               and (any(_under(r, movie_roots) for r in s_["roots"])
                    or any(_under(r, s_["roots"]) for r in movie_roots))}
    had_titles = {str(r.get("rk")): r for r in (old or {}).get("duplicates") or [] if isinstance(r, dict)}
    for it in items:
        total["duplicates"] += it["kind"] == "movie" and it["versions"] > 1
        loose_one = it["kind"] == "movie" and it["section_key"] in matched and (
            it["guid"].startswith("local://") or "agents.none" in it["guid"] or not it["external"])
        total["unmatched"] += loose_one
        if it["kind"] == "movie" and it["versions"] > 1 and len(rep["duplicates"]) < 500:
            has, loose = version_titles(it["files"], own)
            if any(_under(f, unread_roots) for f in it["files"]) and it["rk"] in had_titles:
                # whose files they are, as the last check read it
                has, loose = had_titles[it["rk"]].get("titles") or has, had_titles[it["rk"]].get("loose") or 0
            rep["duplicates"].append({"titles": has[:4], "loose": loose, "section": it["section"], "title": it["title"], "year": it["year"],
                                      "versions": it["versions"], "files": it["files"][:4], "rk": it["rk"],
                                      "section_key": it["section_key"]})
        if loose_one and len(rep["unmatched"]) < 500:
            rep["unmatched"].append({"section": it["section"], "title": it["title"], "year": it["year"],
                                     "files": it["files"][:2], "rk": it["rk"], "section_key": it["section_key"]})
    watched = sorted({i for it in items if it["viewed"] for i in it.get("ids") or [it["id"]]})
    # 1.1.3 (MEDIA-4): one id can be several items (a 1080p and a 4K library): it is lost only when none of the items
    # that share it is watched, and one item is one row however many ids it has
    seen_ids, now_ids, lost, unsure = set(watched), {}, set(), set()
    for it in items:
        for i in it.get("ids") or [it["id"]]:
            now_ids.setdefault(i, it)
            if it["viewed"] is None:             # its played state wasn't read: neither watched nor lost
                unsure.add(i)
    # a played state that was wanted and didn't come: the marks it had lost stay listed, and nothing is "clean"
    wanted = conf.get("watch_history") is not False
    rep["watch_unread"] = bool(unsure) and wanted
    had_lost = {str(r.get("rk")) for r in (old or {}).get("watched_lost") or [] if isinstance(r, dict)} if wanted else set()
    # 1.2.10 (F12-1): a lost mark stays in the snapshot, and on the list, until the title is watched again or gone
    marks = set(watched)
    for i in prev_watched or []:
        it = now_ids.get(i)
        if it is None or seen_ids & set(it.get("ids") or [it["id"]]):
            continue
        marks.add(i)
        if it["rk"] in lost or i in unsure and str(it["rk"]) not in had_lost:
            continue
        lost.add(it["rk"])
        total["watched_lost"] += 1
        if len(rep["watched_lost"]) < 500:
            rep["watched_lost"].append({"section": it["section"], "title": it["title"], "episode": it["episode"],
                                        "year": it["year"] if it["kind"] == "movie" else it.get("show_year"),
                                        "rk": it["rk"], "section_key": it["section_key"]})
    rep["counts"] = {k: max(len(rep[k]), total[k]) for k in ("missing", "stale", "duplicates", "unmatched",
                                                             "watched_lost")}
    rep["counts"]["unmanaged"] = len(there) + kept_there
    rep["counts"]["missing"] = sum(v.get("missing") or 0 for v in rep["instances"].values())
    return rep, sorted(marks)


def unmanaged_words(r):
    """an unmanaged row in the check's log"""
    return plural_n(r["count"], "file") + ": " + {
        "no-title": "no Radarr/Sonarr title has this folder", "second": "maybe a second copy of one you have",
        "not-matched": "not matched to its title"}[r["why"]]


# a media server check's headline when no server library covers any library's folders (service.py reads it)
NOTHING_COMPARED = "nothing compared: no {s} library covers your libraries' folders"


def nothing_found_words(reps, label):
    """a media server check's headline when it found nothing: "clean" only when every library was read and compared, and
    the played state when it was wanted"""
    ins = [v for r in reps for v in r["instances"].values()]
    if ins and not any(v.get("in_plex_roots") for v in ins):
        return NOTHING_COMPARED.format(s=label)
    if not any(r.get("not_read") for r in reps):
        return "nothing found in what it read (the watched state wasn't)" if any(r.get("watch_unread") for r in reps) else \
            "clean"
    return "nothing found in what it read" if any(not v.get("not_read") for v in ins) else "nothing checked"


def cmd_plex_check(model, args):
    """read-only: arr files missing in Plex, stale Plex paths after renames, duplicates, unmatched items and items
    whose watched state was lost (run before and after rename-apply --pilot)"""
    banner(model, "plex-check")
    conf = model.c.get("plex")
    if not conf:
        print('no "plex" block in the config: nothing to check (see config/instances.example.json)')
        return 0
    pc = PlexClient(conf)
    pc.whole = True                    # an answer without its list is an error, never "no titles"
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    snap_path = state_path(model, "plex-watched.json")
    try:
        with open(snap_path) as fh:
            prev = json.load(fh).get("watched") or []
    except (OSError, ValueError):
        prev = []
    rep, watched = plex_check(model, clients, pc, conf, prev, old=last_report(model, "plex-check.json"),
                              down=libs_not_read(model))
    write_json_atomic(state_path(model, "plex-check.json"), rep)
    write_json_atomic(snap_path, {"at": rep["at"], "watched": watched})    # ids only: no titles, no history
    for n, v in rep["instances"].items():
        print(f"  {n:30} " + ("not read: as the last check found it: " if v.get("not_read") else "")
              + f"{v['files']} file(s), {v['missing']} not in Plex"
              + ("" if v["in_plex_roots"] else " (no Plex library covers its root folders: check plex.path_map)"))
    for k, what in (("missing", "in an app, not in Plex"), ("stale", "in Plex, no longer in any app (old path?)"),
                    ("unmanaged", "plays in Plex, on the disk, but no app manages it"),
                    ("duplicates", "Plex movie with several versions"), ("unmatched", "unmatched in Plex"),
                    ("watched_lost", "watched before, unwatched now")):
        rows = rep.get(k)
        if rows:
            print(f"\n{what}: {rep['counts'][k]}")
            for r in rows[:15]:
                print(f"  {r.get('title')}{' ' + r['episode'] if r.get('episode') else ''}"
                      f"{' (' + str(r['year']) + ')' if r.get('year') else ''}  {r.get('path') or (unmanaged_words(r) if k == 'unmanaged' else '')}")
    found = {k: v for k, v in rep["counts"].items() if v}
    print("\nPLEX CHECK: " + (", ".join(f"{k.replace('_', ' ')} {v}" for k, v in found.items()) if found else
                              nothing_found_words([rep], "Plex")) + not_read_words(
        rep.get("not_read"), [n for n in rep.get("not_read") or [] if n in rep["instances"]]))
    return 1 if found else 0


# ================================================================= Plex "date added" after upgrades
# An upgrade replaces the file and Plex resets the item's addedAt, so old titles jump to the front of Recently Added
# (the sweep upgrades hundreds). plex-snapshot records every movie's and episode's addedAt by external id, nightly;
# plex-addedat puts the original date back, locked, on items an arr upgraded. A newly added title is never touched.
ADDEDAT_SNAPSHOT = "plex-addedat.json"
ADDEDAT_STATE = "plex-addedat-state.json"   # the last good --apply run, and the items an undo put back
ADDEDAT_REPORT = "plex-addedat-report.json"  # the last run (dry or apply) for the status page's /plex: no token
ADDEDAT_PAIR_SECS = 600      # an upgrade's FileDeleted (reason Upgrade) and its import carry the same minute (live)
ADDEDAT_SLACK = 60           # a date this close to the upgrade is the upgrade's own, not an earlier one
ADDEDAT_FLOOR = 946684800    # 2000-01-01: an arr date before this is a placeholder (Radarr's 0001-01-01), not a date
ADDEDAT_FORGET_DAYS = 14     # a snapshot key Plex hasn't listed for this long is forgotten (deleted; maybe re-added)
ADDEDAT_MAX_DAYS = 30        # an --apply run looks back to the last good one (after an outage), at most this far
PLEX_SEARCH_TYPE = {"movie": 1, "show": 4}     # what an edit of a movie / an episode passes as type


class _ArrReadError(Exception):
    """an arr GET plex-addedat needs failed: the item is skipped this run (fail closed), not given a fallback date"""


def plex_sections_conf(conf):
    """plex.sections -> {name or id: [instances] or None}. A list (or None for a name) means: the instances of the
    section's kind whose root folders it covers (via plex.path_map)."""
    s = (conf or {}).get("sections") or []
    if isinstance(s, dict):
        return {str(k): (list(v) if v else None) for k, v in s.items() if not str(k).startswith("_")}
    return {str(x): None for x in s}


def plex_resolve_sections(pc, conf):
    """the listed sections as Plex has them -> ([{key, title, type, roots, instances}], [refs Plex doesn't have]).
    A section listed twice (by name and by id) is one section; a name two libraries share must be given by id."""
    if isinstance(pc, MediaServerClient):
        return ms_resolve_sections(pc, conf)
    pmap = conf.get("path_map") or {}
    have = [d for d in pc.get("/library/sections").get("Directory") or [] if d.get("type") in ("movie", "show")]
    out, missing = {}, []
    for ref, insts in plex_sections_conf(conf).items():
        d = next((x for x in have if str(x.get("key")) == ref), None)
        if d is None:
            named = [x for x in have if str(x.get("title") or "").strip().lower() == ref.strip().lower()]
            if len(named) > 1:
                raise Abort(f"plex.sections: more than one Plex library is named {ref!r} (ids "
                            f"{', '.join(str(x.get('key')) for x in named)}): list it by its id")
            d = named[0] if named else None
        if d is None:
            missing.append(ref)
            continue
        key = str(d.get("key"))
        if key in out:
            prev = out[key]["instances"]
            if prev is not None or insts is not None:
                out[key]["instances"] = sorted(set(prev or []) | set(insts or [])) or None
            continue
        roots = [plex_map(x.get("path") or "", pmap) for x in d.get("Location") or [] if x.get("path")]
        out[key] = {"key": key, "title": d.get("title"), "type": d.get("type"), "roots": roots, "instances": insts}
    return list(out.values()), missing


def plex_missing_msg(pc, missing):
    if isinstance(pc, MediaServerClient):
        return ms_missing_msg(pc, missing)
    try:
        have = [str(d.get("title")) for d in pc.get("/library/sections").get("Directory") or []
                if d.get("type") in ("movie", "show")]
    except RuntimeError:
        have = []
    return (f"plex.sections: Plex has no section {', '.join(repr(m) for m in missing)}; its movie and TV libraries "
            f"are: {', '.join(repr(h) for h in have) or 'none'}")


_LEGACY_AGENT = {"imdb": "imdb", "themoviedb": "tmdb", "thetvdb": "tvdb"}


def _legacy_guid(g):
    """a legacy-agent guid (com.plexapp.agents.imdb://tt123?lang=en) -> ("imdb", "tt123"), else None"""
    mm = re.match(r"^com\.plexapp\.agents\.(imdb|themoviedb|thetvdb)://([^?/\s]+)", str(g or ""))
    return (_LEGACY_AGENT[mm.group(1)], mm.group(2)) if mm else None


def plex_movie_keys(m):
    """a Plex movie's external ids as snapshot keys: tmdb:N, imdb:ttN (the new agent's Guid list, or a legacy agent's
    guid)"""
    out = []
    for g in m.get("Guid") or []:
        mm = re.match(r"^(tmdb|imdb)://(\S+)\Z", str((g or {}).get("id") or ""))
        if mm:
            out.append(f"{mm.group(1)}:{mm.group(2)}")
    lg = _legacy_guid(m.get("guid"))
    if lg and lg[0] in ("tmdb", "imdb") and f"{lg[0]}:{lg[1]}" not in out:
        out.append(f"{lg[0]}:{lg[1]}")
    return out


def plex_show_tvdb(s):
    for g in s.get("Guid") or []:
        mm = re.match(r"^tvdb://(\d+)\Z", str((g or {}).get("id") or ""))
        if mm:
            return mm.group(1)
    lg = _legacy_guid(s.get("guid"))
    return lg[1] if lg and lg[0] == "tvdb" and lg[1].isdigit() else None


def episode_key(tvdb, season, episode):
    return f"tvdb:{tvdb}:{int(season)}:{int(episode)}"


def episode_id_key(tvdb_episode_id):
    """an episode's own TVDB id: the same episode whatever season/episode ordering Sonarr (5: series.seasonType) or
    Plex numbers it by"""
    return f"tvdbep:{int(tvdb_episode_id)}"


def plex_episode_tvdb(e):
    """a Plex episode's own TVDB id (the new agent's Guid list, or a legacy agent's guid), or None"""
    for g in e.get("Guid") or []:
        mm = re.match(r"^tvdb://(\d+)\Z", str((g or {}).get("id") or ""))
        if mm:
            return mm.group(1)
    return None


def addedat_hits(idx, keys, season_type=None):
    """the Plex items an arr item matches -> (hits [(ratingKey, addedAt)], the keys used, warning or None).
    Movies: every key. Episodes: the episode's own TVDB id first; season/episode only when Plex has no such id for
    it, and never on a series Sonarr numbers by an alternate ordering (Sonarr 5 seasonType other than "official"),
    where the same numbers can be another episode in Plex. When both match and disagree, the TVDB id wins and the
    run says so."""
    def rks(k):
        out, seen = [], set()
        for rk, cur in idx.get(k, []):
            if rk not in seen:
                seen.add(rk)
                out.append((rk, _ts(cur)))
        return out
    if not keys or not str(keys[0]).startswith("tvdbep:"):
        hits, seen = [], set()
        for k in keys or []:
            for h in rks(k):
                if h[0] not in seen:
                    seen.add(h[0])
                    hits.append(h)
        return hits, list(keys or []), None
    ek, ck = keys[0], (keys[1] if len(keys) > 1 else None)
    by_id, by_se = rks(ek), (rks(ck) if ck else [])
    if by_id:
        warn = None
        if by_se and {h[0] for h in by_se} != {h[0] for h in by_id}:
            warn = (f"{ck} is another Plex item than the episode's TVDB id {ek.split(':')[1]} (alternate ordering?); "
                    "matched by the TVDB id")
        return by_id, [ek], warn
    if by_se and season_type not in (None, "", "official"):
        return [], [], (f"{ck}: the series uses Sonarr's '{season_type}' ordering and Plex lists no TVDB id for the "
                        "episode, so season/episode can't be trusted; skipped")
    return by_se, [ck] if ck else [], None


def plex_section_items(pc, sec):
    """-> {id key: [(ratingKey, addedAt)]}: movies by tmdb/imdb, episodes by the show's tvdb id + season/episode
    and by the episode's own tvdb id (its guid; Sonarr's episode tvdbId) when Plex has one"""
    if isinstance(pc, MediaServerClient):
        return ms_section_items(pc, sec)
    items = collections.defaultdict(list)
    base = f"/library/sections/{sec['key']}/all"
    if sec["type"] == "movie":
        for m in pc.paged(base, type=1, includeGuids=1):
            for k in plex_movie_keys(m):
                items[k].append((str(m.get("ratingKey")), m.get("addedAt")))
        return items
    shows = {}
    for s in pc.paged(base, type=2, includeGuids=1):
        tv = plex_show_tvdb(s)
        if tv:
            shows[str(s.get("ratingKey"))] = tv
    for e in pc.paged(base, type=4, includeGuids=1):
        tv = shows.get(str(e.get("grandparentRatingKey")))
        if tv and isinstance(e.get("parentIndex"), int) and isinstance(e.get("index"), int):
            items[episode_key(tv, e["parentIndex"], e["index"])].append((str(e.get("ratingKey")), e.get("addedAt")))
        etv = plex_episode_tvdb(e)
        if tv and etv:           # also by the episode's own TVDB id: it survives a different episode ordering
            items[episode_id_key(etv)].append((str(e.get("ratingKey")), e.get("addedAt")))
    return items


_ISO_TS_RX = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d{1,7})?(Z|[+-]\d\d:?\d\d)?\Z")


def _iso_ts(v):
    """an arr's "2025-02-12T10:00:00Z" -> epoch seconds, else None. No zone (or Z) is UTC; an explicit offset
    ("+05:00") is applied; anything else after the seconds is not a date."""
    m = _ISO_TS_RX.match(str(v).strip()) if isinstance(v, str) else None
    if not m:
        return None
    try:
        t = datetime.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    if t.year == 1:
        return None                     # 1.3.0 (C9-2): .NET's empty date is no date
    z = m.group(3)
    if z and z != "Z":
        hh, mm = int(z[1:3]), int(z[-2:])
        if hh > 23 or mm > 59:
            return None
        off = datetime.timedelta(hours=hh, minutes=mm)
        t = t - off if z[0] == "+" else t + off
    return t.timestamp()


def _ts(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def _sane(ts, now_ts=None):
    """a date plex-addedat may use: after 2000 and not in the future, else None"""
    ts = _ts(ts)
    return ts if ts and ADDEDAT_FLOOR <= ts <= (now_ts or time.time()) + 86400 else None


def _day(ts):
    """local date (the container's TZ), as Plex shows it"""
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "-"


def _utc_str(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextlib.contextmanager
def _run_lock(path, wait=0):
    """an exclusive lock on path for the length of a run -> True, or False when another run holds it (after trying
    for `wait` seconds)"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fh = open(path, "a")
    try:
        try:
            import fcntl
            deadline = time.monotonic() + wait
            while True:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.5)
        except ImportError:                             # no fcntl (Windows): no lock
            pass
        except OSError:
            yield False
            return
        yield True
    finally:
        fh.close()


@contextlib.contextmanager
def delete_lock(model):
    """1.2.6: one at a time for every button that deletes a title's file (Delete this copy…, Replace file…, Replace
    corrupt file…, Leaving Soon's delete, Empty expired…): two at once would each still see the other's copy and delete both"""
    with _run_lock(state_path(model, "delete-file.lock"), wait=30) as mine:
        if not mine:
            die("another file is being deleted right now: nothing was deleted. Try again in a minute")
        yield


def plex_snapshot(pc, conf, prev=None, now_ts=None):
    """-> (snapshot, sections). Each key keeps the earliest addedAt seen while Plex keeps listing it, so a snapshot
    taken after an upgrade never overwrites the original date. A key Plex hasn't listed for ADDEDAT_FORGET_DAYS is
    dropped while the nightly snapshot runs: a title deleted and added again months later is then a new title, not an upgrade.
    After a gap in the snapshots, a key that is listed again keeps its old date."""
    now_ts = now_ts or time.time()
    secs, missing = plex_resolve_sections(pc, conf)
    if missing:
        raise Abort(plex_missing_msg(pc, missing))
    prevs = (prev or {}).get("sections") or {}
    prev_at = parse_utc((prev or {}).get("at")) or now_ts
    snap = {"at": _utc_str(now_ts), "sections": {}}
    for s in secs:
        p = prevs.get(s["key"]) or {}
        old_items, old_seen = dict(p.get("items") or {}), dict(p.get("last_seen") or {})
        items, last_seen = {}, {}
        listed = plex_section_items(pc, s)
        for k, rows in listed.items():
            vals = [v for v in (_ts(a) for _, a in rows) if v]
            if not vals:
                continue
            old = _ts(old_items.get(k))
            items[k] = min([old] + vals) if old else min(vals)
            last_seen[k] = int(now_ts)
        for k, v in old_items.items():                  # not listed tonight: kept for a while, then forgotten
            if k in items:
                continue
            seen = _ts(old_seen.get(k)) or int(prev_at)
            if now_ts - seen < ADDEDAT_FORGET_DAYS * 86400 and _ts(v):
                items[k], last_seen[k] = _ts(v), seen
        snap["sections"][s["key"]] = {"title": s["title"], "type": s["type"],
                                      "seen": sum(1 for k in last_seen if last_seen[k] == int(now_ts)),
                                      "items": items, "last_seen": last_seen}
    for key, p in prevs.items():                        # a section taken out of plex.sections: kept for a while
        if key in snap["sections"] or not isinstance(p, dict):
            continue
        seen_at = dict(p.get("last_seen") or {})
        items = {k: _ts(v) for k, v in (p.get("items") or {}).items() if _ts(v) and
                 now_ts - (_ts(seen_at.get(k)) or int(prev_at)) < ADDEDAT_FORGET_DAYS * 86400}
        if items:
            snap["sections"][key] = dict(p, seen=0, items=items,
                                         last_seen={k: _ts(seen_at.get(k)) or int(prev_at) for k in items})
    return snap, secs


def read_addedat_snapshot(model, move_corrupt=False, log=print, name=ADDEDAT_SNAPSHOT):
    """the snapshot, or {} when there is none. A file that isn't a readable snapshot is reported, never silently
    replaced: plex-snapshot moves it aside (move_corrupt) so its dates can still be recovered by hand. name: the
    file (Jellyfin/Emby keep their own)."""
    p = state_path(model, name)
    try:
        with open(p) as fh:
            d = json.load(fh)
        if isinstance(d, dict) and isinstance(d.get("sections", {}), dict):
            return d
        why = "it is not a snapshot"
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        why = str(e)[:120]
    if move_corrupt:
        dest = f"{p}.unreadable-{now():%Y%m%d-%H%M%S}"
        os.replace(p, dest)
        log(f"  WARNING: {p} could not be read ({why}); moved to {dest} and starting a new snapshot")
    else:
        log(f"  WARNING: {p} could not be read ({why}); its remembered dates are not used this run")
    return {}


def read_addedat_state(model, name=ADDEDAT_STATE):
    try:
        with open(state_path(model, name)) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("undone"), dict):
        d["undone"] = {}
    return d


def write_addedat_state(model, st, now_ts=None, name=ADDEDAT_STATE):
    cut = (now_ts or time.time()) - (ADDEDAT_MAX_DAYS + 2) * 86400
    st["undone"] = {k: v for k, v in (st.get("undone") or {}).items() if _ts(v) and v >= cut}
    write_json_atomic(state_path(model, name), st)


def plex_conf_or_none(model):
    conf = model.c.get("plex")
    if not conf:
        print('no "plex" block in the config: nothing to do (see config/instances.example.json)')
        return None
    if not plex_sections_conf(conf):
        # a fixed line the page reads as "needs setup" (service._NEEDS_SECTIONS_RX): nothing was read or saved
        print("plex.sections lists no library: tick the Plex libraries it may change on Plex's card (Settings → "
              "Integrations), or list them under plex.sections in the config file; nothing was read or saved")
        return None
    return conf


def cmd_plex_snapshot(model, args):
    """read-only: every listed Plex section's movies and episodes with their addedAt, by external id"""
    banner(model, "plex-snapshot")
    conf = plex_conf_or_none(model)
    if not conf:
        return 0
    pc = PlexClient(conf)
    plex_answers(pc)
    try:
        snap, secs = plex_snapshot(pc, conf, read_addedat_snapshot(model))
    except RuntimeError as e:
        print(f"PLEX SNAPSHOT: stopped, Plex could not be read ({redact(e)}); the last snapshot is kept")
        return 1
    read_addedat_snapshot(model, move_corrupt=True, log=lambda *a: None)   # an unreadable one: aside, not over
    write_json_atomic(state_path(model, ADDEDAT_SNAPSHOT), snap)
    for k, s in snap["sections"].items():
        print(f"  {str(s.get('title')):30} {str(s.get('type')):5} {s['seen']} item(s) now, {len(s['items'])} "
              "remembered" + ("" if any(x["key"] == k for x in secs) else " (no longer listed in plex.sections)"))
    print(f"PLEX SNAPSHOT: {sum(s['seen'] for s in snap['sections'].values())} item(s) in "
          f"{len(snap['sections'])} section(s)")
    return 0


def _is_event(r, app, *names):
    et = r.get("eventType")
    nums = {HISTORY_TYPES[app].get(n) for n in names} - {None}
    return et in names or et in nums or str(et) in {str(x) for x in nums}


def _is_import(r, app):
    et = r.get("eventType")
    return str(et).endswith("Imported") or _is_event(r, app, "downloadFolderImported", "seriesFolderImported")


def arr_upgrades(cli, app, since_ts):
    """upgrades since since_ts from the arr's history: a FileDeleted whose reason is Upgrade, paired with the import
    of the same movie/episode that replaced it -> ({movie or episode id: {at, last, imp, del}}, unpaired count):
    at is the earliest upgrade in the window (what the original date must predate), last the latest"""
    # read a little before the window, so a delete and its import on either side of the boundary still pair
    since = _utc_str(since_ts - ADDEDAT_PAIR_SECS)
    dtype = "movieFileDeleted" if app == "radarr" else "episodeFileDeleted"
    itypes = ["downloadFolderImported"] + (["seriesFolderImported"] if app == "sonarr" else [])
    inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true"
    recs = history_since(cli, since, [dtype] + itypes, inc)
    idk = "movieId" if app == "radarr" else "episodeId"
    imps = collections.defaultdict(list)
    for r in recs:
        if r.get(idk) and _is_import(r, app) and parse_utc(r.get("date")):
            imps[r[idk]].append(r)
    ups, unpaired = {}, 0
    for r in recs:
        if not _is_event(r, app, dtype) or str((r.get("data") or {}).get("reason") or "") != "Upgrade":
            continue
        t, iid = parse_utc(r.get("date")), r.get(idk)
        if not (t and iid):
            continue
        near = sorted(((abs(parse_utc(i["date"]) - t), i) for i in imps.get(iid, [])), key=lambda x: x[0])
        if not near or near[0][0] > ADDEDAT_PAIR_SECS:
            unpaired += t >= since_ts
            continue
        imp = near[0][1]
        if max(t, parse_utc(imp["date"])) < since_ts:
            continue                                    # wholly before the window
        at = min(t, parse_utc(imp["date"]))
        if iid not in ups:
            ups[iid] = {"at": at, "last": at, "imp": imp, "del": r}
        elif at < ups[iid]["at"]:
            ups[iid].update(at=at, imp=imp, **{"del": r})
        ups[iid]["last"] = max(ups[iid]["last"], at)
    return ups, unpaired


def arr_renames(cli, app, since_ts):
    """--include-renames: files the arr renamed since since_ts (Radarr movieFileRenamed, Sonarr episodeFileRenamed,
    read by type like arr_upgrades) -> {movie or episode id: {at, last, imp, del}} in arr_upgrades' shape (imp and
    del are both the earliest rename record, so _ArrItems.describe reads it the same way): at is the earliest rename
    in the window (what the original date must predate), last the latest. A rename has no pair to wait for. A failed
    read raises _ArrReadError (counted as "could not be read": the run fails closed)."""
    rtype = "movieFileRenamed" if app == "radarr" else "episodeFileRenamed"
    inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true"
    try:
        recs = history_since(cli, _utc_str(since_ts), [rtype], inc)
    except (RuntimeError, KeyError) as e:
        raise _ArrReadError(f"rename history: {redact(e)}") from None
    idk = "movieId" if app == "radarr" else "episodeId"
    out = {}
    for r in recs:
        t, iid = parse_utc(r.get("date")), r.get(idk)
        if not (t and iid and _is_event(r, app, rtype)) or t < since_ts:
            continue
        if iid not in out:
            out[iid] = {"at": t, "last": t, "imp": r, "del": r}
        elif t < out[iid]["at"]:
            out[iid].update(at=t, imp=r, **{"del": r})
        out[iid]["last"] = max(out[iid]["last"], t)
    return out


def addedat_changes(ups, renames):
    """arr_upgrades' items plus --include-renames' -> {id: change}, change["kind"] "upgraded" or "renamed". An item
    both upgraded and renamed in the window is one change, "upgraded", whose at is the earlier of the two (the
    original date must predate both) and last the later."""
    out = {iid: dict(u, kind="upgraded") for iid, u in ups.items()}
    for iid, r in (renames or {}).items():
        if iid in out:
            out[iid]["at"] = min(out[iid]["at"], r["at"])
            out[iid]["last"] = max(out[iid]["last"], r["last"])
        else:
            out[iid] = dict(r, kind="renamed")
    return out


class _ArrItems:
    """what plex-addedat needs to know about an upgraded movie/episode; GETs only, cached per run. A failed GET raises
    _ArrReadError: the item is skipped, never given a weaker date because its history couldn't be read."""

    def __init__(self, cli, app):
        self.cli, self.app, self.series, self.shist = cli, app, {}, {}

    def _get(self, path):
        try:
            return self.cli.get(path)
        except (RuntimeError, KeyError) as e:
            raise _ArrReadError(f"{path}: {redact(e)}") from None

    def describe(self, iid, u):
        """-> (keys, title, item) or (None, why, None)"""
        if self.app == "radarr":
            mv = u["imp"].get("movie") or u["del"].get("movie") or self._get(f"/movie/{iid}") or {}
            keys = ([f"tmdb:{mv['tmdbId']}"] if mv.get("tmdbId") else []) + \
                   ([f"imdb:{mv['imdbId']}"] if mv.get("imdbId") else [])
            title = f"{mv.get('title') or '?'} ({mv.get('year') or '?'})"
            return (keys, title, mv) if keys else (None, f"movie {iid} has no tmdb/imdb id", None)
        ep = u["imp"].get("episode") or u["del"].get("episode") or self._get(f"/episode/{iid}") or {}
        sid = ep.get("seriesId") or u["imp"].get("seriesId")
        se = u["imp"].get("series") or u["del"].get("series") or self.series.get(sid) or \
            (self._get(f"/series/{sid}") if sid else None) or {}
        if sid:
            self.series[sid] = dict(self.series.get(sid) or {}, **se)
        if not (se.get("tvdbId") and isinstance(ep.get("seasonNumber"), int) and
                isinstance(ep.get("episodeNumber"), int)):
            return None, f"episode {iid} has no tvdb id or season/episode number", None
        title = f"{se.get('title') or '?'} S{ep['seasonNumber']:02d}E{ep['episodeNumber']:02d}"
        keys = [episode_key(se["tvdbId"], ep["seasonNumber"], ep["episodeNumber"])]
        if isinstance(ep.get("tvdbId"), int) and ep["tvdbId"] > 0:
            keys.insert(0, episode_id_key(ep["tvdbId"]))
        return keys, title, dict(ep, seriesId=sid, seasonType=se.get("seasonType"))

    def series_added(self, sid):
        """the series' `added`, read from /series/{id} when history's copy lacks it; a failed read raises
        _ArrReadError (the item is skipped), never an air-date-only fallback"""
        se = self.series.get(sid) or {}
        if sid and "added" not in se:
            se = dict(self._get(f"/series/{sid}") or {}, **se)
            se.setdefault("added", None)
            self.series[sid] = se
        return se.get("added")

    def imports(self, iid, item):
        """every import of this movie/episode in the arr's history, oldest first (unix times)"""
        if self.app == "radarr":
            recs = self._get(f"/history/movie?movieId={iid}") or []
        else:
            sid = item.get("seriesId")
            if sid not in self.shist:
                h = self._get(f"/history/series?seriesId={sid}") or []
                self.shist[sid] = h.get("records") or [] if isinstance(h, dict) else h
            recs = [r for r in self.shist[sid] if isinstance(r, dict) and r.get("episodeId") == iid]
        if isinstance(recs, dict):
            recs = recs.get("records") or []
        return sorted(t for t in (_sane(parse_utc(r.get("date"))) for r in recs if _is_import(r, self.app)) if t)

    def fallback(self, item, upgraded_at):
        """the last resort -> (date, label) or (None, None). Radarr: the movie's `added`. Sonarr: the later of the
        series' `added` and the episode's air date (it can't have been in the library before either). Only a sane
        date earlier than the upgrade counts: anything else is the upgrade's own date and fixes nothing."""
        cands = [(parse_utc(item.get("added")), "added")] if self.app == "radarr" else \
            [(parse_utc(self.series_added(item.get("seriesId"))), "series added"),
             (parse_utc(item.get("airDateUtc")), "air date")]
        cands = [(int(t), lbl) for t, lbl in cands if _sane(t)]
        if not cands:
            return None, None
        t, lbl = max(cands)
        return (t, lbl) if t < upgraded_at - ADDEDAT_SLACK else (None, None)


def addedat_original(snap_items, keys, upgraded_at, imports, fallback, fb_label="added", renamed=False):
    """the date to put back, and where it came from: the snapshot (if it predates the upgrade), else the earliest
    import before the upgrade, else the fallback. renamed: a rename whose file has imports but none before the
    rename was renamed right after its first import (a new title): no fallback, or it would be backdated. An
    upgrade keeps the fallback: a library added in bulk has no import before its first upgrade."""
    vals = [v for v in (_sane(snap_items.get(k)) for k in keys) if v and v < upgraded_at - ADDEDAT_SLACK]
    before = [t for t in imports if t < upgraded_at - ADDEDAT_SLACK]
    if vals:
        return min(vals), "snapshot"
    if before:
        return int(before[0]), "history"
    if fallback and not (renamed and imports):
        return int(fallback), fb_label
    return None, None


ADDEDAT_OLDER_NO_SNAPSHOT = "Plex's date is older than the upgrade, and no snapshot from before it says it changed"
ADDEDAT_READ_SKIP = "Radarr/Sonarr could not be read (tried again next run)"
ADDEDAT_UNREACHABLE = "instance(s) not reachable (their upgrades wait for the next run)"
ADDEDAT_NO_ROOTS = "instance(s) whose root folders could not be read"
ADDEDAT_READ_ERRORS = (ADDEDAT_READ_SKIP, ADDEDAT_UNREACHABLE, ADDEDAT_NO_ROOTS)


def plex_addedat_plan(model, clients, pc, conf, snap, days, now_ts=None, log=print, undone=None, only=None,
                      renames=False):
    """-> (rows to change, skipped counter, sections). Reads only: the arrs' history (protected instances too) and
    Plex. A row: {instance, section, type, rk, title, upgraded, change, old, new, source}; change is "upgraded" or,
    with renames (--include-renames), "renamed", and upgraded is that change's time. undone: {ratingKey: upgrade
    time} an --undo put back; those stay as the owner left them until a later upgrade (or rename)."""
    now_ts = now_ts or time.time()
    undone = undone or {}
    secs, missing = plex_resolve_sections(pc, conf)
    if missing:
        raise Abort(plex_missing_msg(pc, missing))
    kind = {"radarr": "movie", "sonarr": "show"}
    roots = {}
    rows, skipped, index = [], collections.Counter(), {}
    by_path = any(s["instances"] is None for s in secs)
    for n, (cli, app, ver) in clients.items():
        if app in kind:
            rf = _safe_get(cli, "/rootfolder", None) if by_path else []
            if rf is None:
                log(f"  {n}: its root folders could not be read; sections it feeds by path are not matched to it")
                skipped[ADDEDAT_NO_ROOTS] += 1
            roots[n] = [r.get("path") for r in rf or [] if r.get("path")]
    # an instance that couldn't be reached may feed a listed section: its upgrades are read on a later run, and the
    # run says so (exit 1) instead of looking complete
    down = set(getattr(model, "unreachable", None) or []) | set(getattr(model, "connect_errors", None) or {})
    named = {n for s in secs for n in s["instances"] or []}
    # only a Radarr/Sonarr (by the config) that could feed a listed section counts: a library the sections name, or
    # one whose kind a section matched by path takes. A Readarr, Lidarr or an unknown discovered app never does.
    path_kinds = {s["type"] for s in secs if s["instances"] is None}

    def could_feed(n):
        app = ((model.inst(n) if hasattr(model, "inst") else None) or {}).get("app")
        return app in kind and (n in named or kind[app] in path_kinds)
    gone = sorted(n for n in (down | {x for x in named - set(clients) if not only or x in only})
                  if could_feed(n) and (not only or n in only))
    for n in gone:
        log(f"  {n}: not reachable; its upgrades are read on a later run")
    skipped[ADDEDAT_UNREACHABLE] += len(gone)
    for s in secs:
        if s["instances"] is None:
            s["instances"] = [n for n, (cli, app, ver) in clients.items() if kind.get(app) == s["type"] and any(
                _under(r, s["roots"]) or any(_under(x, [r]) for x in s["roots"]) for r in roots.get(n, []))]
        if not s["instances"]:
            log(f"  section {s['title']}: no {'Radarr' if s['type'] == 'movie' else 'Sonarr'} root folder under it "
                "(fix plex.path_map, or list it as {\"" + str(s['title']) + "\": [\"instance\", ...]})")
    snaps = (snap or {}).get("sections") or {}
    for n, (cli, app, ver) in sorted(clients.items()):
        mine = [s for s in secs if n in (s["instances"] or []) and kind.get(app) == s["type"]]
        if not mine:
            continue
        ups, unpaired = arr_upgrades(cli, app, now_ts - days * 86400)
        skipped["upgrade without a paired import"] += unpaired
        rens = {}
        if renames:
            try:
                rens = arr_renames(cli, app, now_ts - days * 86400)
            except _ArrReadError as e:                  # renames unread: the run fails closed, upgrades still go
                skipped[ADDEDAT_READ_SKIP] += 1
                log(f"  {n}: {e}")
        ups = addedat_changes(ups, rens)
        if not ups:
            continue
        info = _ArrItems(cli, app)
        for iid, u in sorted(ups.items(), key=lambda kv: kv[1]["at"]):
            try:
                keys, title, item = info.describe(iid, u)
            except _ArrReadError as e:
                skipped[ADDEDAT_READ_SKIP] += 1
                log(f"  {n}: {e}")
                continue
            if not keys:
                skipped["no external id in Radarr/Sonarr"] += 1
                continue
            for s in mine:
                if s["key"] not in index:
                    index[s["key"]] = plex_section_items(pc, s)
                hits, ukeys, warn = addedat_hits(index[s["key"]], keys, (item or {}).get("seasonType"))
                if warn:
                    log(f"  {n}: {title}: {warn}")
                if not hits:
                    skipped["episode ordering differs, no TVDB id in Plex" if warn else "not in Plex (yet)"] += 1
                    continue
                if len(hits) > 1:
                    # one id, several Plex items (two series or films sharing a provider id): never guess which
                    why = f"ambiguous: {len(hits)} items share this id"
                    log(f"  {n}: {title}: {why} ({', '.join(ukeys)}); skipped")
                    skipped[f"{why} ({str(title)[:80]})"] += 1
                    continue
                if u["kind"] == "renamed":
                    # most renames leave Plex's date alone: drop those before any per-item history read (Sonarr can
                    # rename thousands of episodes a day). The same test as the one below, applied early.
                    kept = [(rk, cur) for rk, cur in hits if cur and cur < u["at"] - ADDEDAT_PAIR_SECS]
                    skipped["Plex kept its date through the rename"] += len(kept)
                    hits = [h for h in hits if h not in kept]
                    if not hits:
                        continue
                sitems =(snaps.get(s["key"]) or {}).get("items") or {}
                imports, fb, fb_label = [], None, None
                try:
                    if not any((_sane(sitems.get(k)) or 1e18) < u["at"] - ADDEDAT_SLACK for k in ukeys):
                        imports = info.imports(iid, item)       # no usable snapshot date: the arr's own record
                        fb, fb_label = info.fallback(item, u["at"])
                except _ArrReadError as e:
                    skipped[ADDEDAT_READ_SKIP] += 1
                    log(f"  {n}: {e}")
                    continue
                orig, src = addedat_original(sitems, ukeys, u["at"], imports, fb, fb_label,
                                             renamed=u["kind"] == "renamed")
                if orig is None:
                    skipped["no earlier date known"] += 1
                    continue
                for rk, cur in hits:
                    held = (_ts(undone[rk]) or 0) + ADDEDAT_PAIR_SECS if rk in undone else None
                    if held is not None and u["last"] <= held:
                        skipped["put back by plex-addedat --undo"] += 1
                        continue
                    if not cur:
                        skipped["Plex has no date for it"] += 1
                        continue
                    if held is not None and cur <= held:     # upgraded again, but Plex kept the date undo put back
                        skipped["put back by plex-addedat --undo"] += 1
                        continue
                    if cur < u["at"] - ADDEDAT_PAIR_SECS:
                        # Plex's date predates the upgrade: Plex didn't reset it. Jellyfin and Emby take the new file's
                        # own time, often days older (1.1.8, G7-1): only a snapshot's earlier date says it changed
                        if not isinstance(pc, MediaServerClient):
                            skipped["Plex kept its date through the upgrade"] += 1
                            continue
                        if src != "snapshot":
                            skipped[ADDEDAT_OLDER_NO_SNAPSHOT] += 1
                            continue
                    if orig >= cur:                           # never later than Plex's own date
                        skipped["already at or before the original date"] += 1
                        continue
                    rows.append({"instance": n, "section": s["key"], "section_title": s["title"],
                                 "type": PLEX_SEARCH_TYPE[s["type"]], "rk": rk, "title": title, "key": ukeys[0],
                                 "upgraded": int(u["last"]), "old": cur, "new": orig, "source": src,
                                 # only with --include-renames: a run without it writes what it always did
                                 **({"change": u["kind"]} if renames else {})})
    # two instances feeding one section can both name an item: one edit, with the earliest date
    best = {}
    for r in rows:
        k = (r["section"], r["rk"])
        if k not in best or r["new"] < best[k]["new"]:
            best[k] = r
    return [r for r in rows if best[(r["section"], r["rk"])] is r], skipped, secs


def plex_set_addedat(pc, journal, row, value, locked, phase_note="", before=None):
    """one edit, as python-plexapi's editAddedAt sends it (PUT /library/sections/<id>/all?type=&id=&addedAt.value=
    &addedAt.locked=), journaled before and after, then read back -> (ok, what was there before); ok None: no
    clear answer, or a read-back that failed after the PUT went out, journaled as "unknown": undo still covers it."""
    before = before or pc.metadata(row["rk"])
    path = f"/library/sections/{row['section']}/all"
    body = {"type": row["type"], "id": row["rk"], "addedAt.value": int(value), "addedAt.locked": 1 if locked else 0}
    old = {"addedAt": before["addedAt"], "locked": before["locked"]}
    extra = {"title": row.get("title"), "key": row.get("key"), "upgraded": row.get("upgraded"), "note": phase_note}
    if row.get("change"):
        extra["change"] = row["change"]
    journal.write("plex", "PUT", path, body, old, phase="attempt", **extra)
    try:
        try:
            pc.put(path, **body)
        except PlexStatusPage:
            pass                                # may be Plex's own: the read back below says what happened
    except PlexUnsure as e:                     # no answer: it may have been applied, so undo must cover it
        journal.write("plex", "PUT", path, body, old, phase="unknown", error=f"no answer: {redact(e)}", **extra)
        return None, before
    except RuntimeError as e:
        journal.write("plex", "PUT", path, body, old, phase="error", error=redact(e), **extra)
        return False, before
    try:
        after = pc.metadata(row["rk"])
    except RuntimeError as e:
        journal.write("plex", "PUT", path, body, old, phase="unknown", error=f"read back failed: {redact(e)}", **extra)
        return None, before
    ok = after["addedAt"] == int(value) and after["locked"] == bool(locked)
    journal.write("plex", "PUT", path, body, old, phase="ok" if ok else "error",
                  error=None if ok else f"read back addedAt={after['addedAt']} locked={after['locked']}", **extra)
    return ok, before


def cmd_plex_addedat(model, args):
    """put upgraded titles back where they were in Plex's Recently Added (dry run without --apply)"""
    banner(model, "plex-addedat")
    if args.undo:
        return undo_page(args, lambda: plex_addedat_undo(model, args))
    conf = plex_conf_or_none(model)
    if not conf:
        return 0
    pc = PlexClient(conf)
    st = read_addedat_state(model)
    now_ts = time.time()
    days = float(args.days)
    last_ok = _ts(st.get("last_ok"))
    if args.apply and last_ok and now_ts - last_ok > days * 86400:
        days = min(ADDEDAT_MAX_DAYS, (now_ts - last_ok) / 86400 + 0.25)
        print(f"  the last good run was {_day(last_ok)}: looking back {days:.1f} day(s)")
    if not args.apply:
        return _plex_addedat_run(model, args, conf, pc, st, now_ts, days)
    plex_answers(pc)
    with _run_lock(state_path(model, "plex-addedat.lock")) as mine:
        if not mine:
            print("PLEX ADDEDAT: another plex-addedat --apply or --undo is running; nothing changed")
            return 1
        return _plex_addedat_run(model, args, conf, pc, read_addedat_state(model), now_ts, days)


def write_addedat_report(model, args, now_ts, days, secs, rows, skipped, results=None, journal=None, error=None,
                         name=ADDEDAT_REPORT):
    """the last run for the status page (/plex): titles, dates and counts only, never the token or a URL"""
    results = results or {}
    rep = {"at": datetime.datetime.fromtimestamp(now_ts).isoformat(timespec="seconds"),
           "mode": "apply" if args.apply else "dry run", "days": round(float(days), 2),
           "only": list(args.only) if args.only else None, "error": redact(error) if error else None,
           "include_renames": bool(getattr(args, "include_renames", False)),
           "sections": [{"key": s.get("key"), "title": s.get("title"), "type": s.get("type"),
                         "instances": list(s.get("instances") or [])} for s in secs or []],
           "rows": [{"section": r.get("section_title"), "instance": r.get("instance"), "title": r.get("title"),
                     "rk": r.get("rk"), "section_key": r.get("section"),
                     "upgraded": r.get("upgraded"), "old": r.get("old"), "new": r.get("new"),
                     "source": r.get("source"), **({"change": r["change"]} if r.get("change") else {}),
                     "result": results.get((r.get("section"), r.get("rk")),
                                           "put back" if args.apply else "would put back")} for r in rows or []],
           "skipped": {k: v for k, v in sorted((skipped or {}).items()) if v},
           "journal": journal}
    try:
        write_json_atomic(state_path(model, name), rep)
    except OSError as e:                     # the page's copy only: never fails the run
        print(f"  WARNING: could not write {name}: {e}")
    return rep


def _plex_addedat_run(model, args, conf, pc, st, now_ts, days):
    renames = bool(getattr(args, "include_renames", False))
    clients = connect(model, args.only)
    try:
        rows, skipped, secs = plex_addedat_plan(model, clients, pc, conf, read_addedat_snapshot(model), days,
                                                now_ts=now_ts, undone=st["undone"], only=args.only,
                                                renames=renames)
    except RuntimeError as e:
        print(f"PLEX ADDEDAT: stopped, nothing changed: {redact(e)}")
        write_addedat_report(model, args, now_ts, days, [], [], {}, error=f"stopped, nothing changed: {e}")
        return 1
    unread = sum(skipped[k] for k in ADDEDAT_READ_ERRORS)
    print("  sections: " + ", ".join(f"{s['title']} <- {', '.join(s['instances']) or 'none'}" for s in secs))
    print(f"\n{len(rows)} item(s) {'upgraded or renamed' if renames else 'upgraded'} in the last {days:g} day(s) "
          "to put back" + ("" if args.apply else " (dry run: add --apply)"))
    for r in rows[:args.show or len(rows)]:
        print(f"  {r['section_title'][:14]:14} {r['title'][:52]:52} {r.get('change') or 'upgraded'} "
              f"{_day(r['upgraded'])}  {_day(r['old'])} -> {_day(r['new'])}  ({r['source']})")
    if args.show and len(rows) > args.show:
        print(f"  ... and {len(rows) - args.show} more")
    for why, k in sorted(skipped.items()):
        if k:
            print(f"  skipped {k}: {why}")
    if not args.apply:
        print(f"PLEX ADDEDAT: {len(rows)} to put back (dry run)"
              + (f"; {unread} could not be read" if unread else ""))
        write_addedat_report(model, args, now_ts, days, secs, rows, skipped)
        return 1 if unread else 0
    journal = Journal(state_path(model, "journals", f"plex-addedat-{now():%Y%m%d-%H%M%S}.jsonl"))
    done = failed = 0
    results = {}
    for r in rows:
        k = (r["section"], r["rk"])
        try:
            cur = pc.metadata(r["rk"])
        except RuntimeError as e:
            failed += 1
            results[k] = "FAILED (Plex could not be read)"
            print(f"  FAILED: {r['title']}: {redact(e)}")
            continue
        if not cur["addedAt"] or r["new"] >= cur["addedAt"]:
            results[k] = "left alone (changed since the plan)"
            continue                                    # changed since the plan was made: leave it
        ok, _ = plex_set_addedat(pc, journal, r, r["new"], True, before=cur)
        done += bool(ok)
        failed += not ok
        results[k] = "put back" if ok else f"{fail_words(ok)} (see the journal)"
        if not ok:
            print(f"  {fail_words(ok)}: {r['title']} (see the journal)")
    jpath = journal.path if os.path.exists(journal.path) else None
    if jpath:
        print(f"journal: {journal.path}  (undo: plex-addedat --undo {journal.path} --apply)")
    write_addedat_report(model, args, now_ts, days, secs, rows, skipped, results, jpath)
    # the next run looks back to here; after a failure, a read that failed, or a run limited by --only, to the
    # last complete run, so nothing upgraded meanwhile is missed. An --include-renames run is a full run like any
    # other and moves last_ok on the same terms (unread rename history counts as unread). A run without it may move
    # last_ok past renames it didn't look at: safe, because last_ok only ever widens the window (never below
    # --days), so --include-renames --days N still finds every rename of the last N days.
    if not failed and not unread and not args.only:
        st["last_ok"] = int(now_ts)
        write_addedat_state(model, st, now_ts)
    print(f"PLEX ADDEDAT: {done} put back" + (f", {failed} FAILED" if failed else "")
          + (f"; {unread} could not be read (looked at again next run)" if unread else ""))
    return 1 if failed or unread else 0


# ---- the page's "Undo this run…" (docs/write-gates.md, "Undo a media-server run"): --page prints one JSON line last.
# Without --apply it is the dry run (reads only) whose rows the confirm page lists; with --apply it needs --understood,
# the confirm page's tick box, as the service does. The plain CLI (no --page) is unchanged.
UNDO_ROWS = None                # a list while a --page run collects what it changes (or would)
UNDO_PAGE_MAX = 300             # rows a --page run returns (the confirm page lists them; the rest are counted)
UNDO_UNDERSTOOD = "I read the list: undo these changes"


def undo_page_args(sp):
    sp.add_argument("--page", action="store_true", help="with --undo: the page's Undo this run… (a JSON line last; "
                                                         "--apply then needs --understood)")
    sp.add_argument("--understood", action="store_true", help="with --undo --page --apply: the confirm page's tick box")


def undo_row(title, change, frm, to):
    """one item an undo changes (or would), for the page's confirm list"""
    if UNDO_ROWS is not None:
        UNDO_ROWS.append({"title": str(title or "?")[:200], "change": str(change)[:80], "from": str(frm or "")[:60],
                          "to": str(to or "")[:60]})


def undo_page(args, run):
    """run an --undo (dry or --apply) for the page: its printed lines kept, then {"ok", "rows", "more", "busy",
    "summary"} as the last line. --apply without --understood is refused before anything is read."""
    global UNDO_ROWS
    if not getattr(args, "page", False):
        return run()
    if args.apply and not getattr(args, "understood", False):
        die(f"--page --apply needs --understood (the confirm page's tick box: \"{UNDO_UNDERSTOOD}\"); nothing changed")
    UNDO_ROWS, buf, rc, err = [], io.StringIO(), 1, ""
    try:
        with contextlib.redirect_stdout(buf):
            rc = run()
    except Abort as e:
        err = redact(e)
    finally:
        rows, UNDO_ROWS = UNDO_ROWS, None
    text = buf.getvalue()
    sys.stdout.write(text)
    lines = [x.strip() for x in text.splitlines() if x.strip() and not x.startswith("=")]
    unsure = [x for x in lines if x.startswith(("the journal's line ", "may have been applied: "))][:4]     # S9-5: never cut away
    summary = unsure + [x for x in lines if x not in unsure and
                        not x.startswith(("would ", "take out", "put back", "unpinned"))][-4:]
    busy = any("another" in x and "is running" in x for x in lines)
    print(json.dumps({"ok": rc == 0 and not err and not busy, "apply": bool(args.apply), "rows": rows[:UNDO_PAGE_MAX],
                      "more": max(0, len(rows) - UNDO_PAGE_MAX), "busy": busy,
                      "summary": [redact(x)[:300] for x in ([err] if err else summary)]}))
    return 0 if rc == 0 and not err and not busy else 1


def plex_addedat_undo(model, args):
    """restore what a plex-addedat journal changed, where Plex still holds the value it set. Only rows naming a
    section plex.sections lists, with numeric ids, are used; restored items are remembered so the hourly job leaves
    them as they are until they are upgraded again."""
    conf = model.c.get("plex")
    if not conf:
        die('no "plex" block in the config')
    rows = undo_journal(args.undo)
    # every edit the run started, whatever its outcome: an "attempt" with nothing after it (the run was killed), an
    # "unknown" (no answer), an "error" from the read-back (the edit may be in). Only an edit Plex refused is left
    # out. Undo then touches only items still holding the value the run set.
    latest = {}
    for r in rows:
        if isinstance(r, dict) and r.get("instance") == "plex" and isinstance(r.get("old"), dict) and \
                isinstance(r.get("body"), dict) and not r.get("note"):
            latest[(r.get("path"), str(r["body"].get("id")))] = r   # an item's last row is its outcome
    rows = [r for r in latest.values() if r.get("phase") != "error" or
            str(r.get("error") or "").startswith("read back")]
    pc = PlexClient(conf)
    try:
        secs, _ = plex_resolve_sections(pc, conf)
    except RuntimeError as e:
        die(f"Plex could not be read: {redact(e)}")
    allowed = {s["key"]: PLEX_SEARCH_TYPE[s["type"]] for s in secs}
    if not args.apply:
        return _plex_addedat_undo_run(model, args, pc, rows, allowed, read_addedat_state(model))
    with _run_lock(state_path(model, "plex-addedat.lock")) as mine:
        if not mine:
            print("PLEX ADDEDAT: another plex-addedat --apply or --undo is running; nothing changed")
            return 1
        return _plex_addedat_undo_run(model, args, pc, rows, allowed, read_addedat_state(model))


def _plex_addedat_undo_run(model, args, pc, rows, allowed, st):
    journal = Journal(state_path(model, "journals", f"plex-addedat-undo-{now():%Y%m%d-%H%M%S}.jsonl"))
    k = changed = gone = failed = invalid = 0
    done = set()
    try:
        for r in reversed(rows):
            ok = _undo_one(pc, journal, r, allowed, done, args.apply)
            if ok == "invalid":
                invalid += 1
            elif ok == "gone":
                gone += 1
            elif ok == "changed":
                changed += 1
            elif ok is True:
                k += 1
                undo_row(r.get("title"), "Plex date added", _day(r["body"].get("addedAt.value")),
                         _day(r["old"].get("addedAt")))
                if args.apply:
                    st["undone"][str(r["body"]["id"])] = _ts(r.get("upgraded")) or int(time.time())
            elif ok is False:
                failed += 1
    finally:
        if args.apply and k:            # what was restored is held even if a later item stopped the run
            write_addedat_state(model, st)
    print(f"{k} item(s) {'restored' if args.apply else 'would be restored (add --apply)'}"
          + (f"; {changed} left alone (changed since)" if changed else "")
          + (f"; {gone} no longer in Plex" if gone else "") + (f"; {failed} FAILED" if failed else "")
          + (f"; {invalid} journal row(s) ignored (not a listed section, or not a plex-addedat edit)" if invalid else ""))
    if args.apply and os.path.exists(journal.path):
        print(f"journal: {journal.path}")
    return 1 if failed else 0


def _undo_one(pc, journal, r, allowed, done, apply):
    """-> True (restored, or would be), False (failed), "invalid", "gone", "changed" or None (a repeat)"""
    b = r["body"]
    sec = re.match(r"^/library/sections/(\d+)/all\Z", r.get("path") or "")
    rk = str(b.get("id") or "")
    if not sec or not rk.isdigit() or allowed.get(sec.group(1)) != b.get("type") or \
            not isinstance(b.get("addedAt.value"), int) or not _sane(r["old"].get("addedAt")):
        return "invalid"
    if rk in done:
        return None
    done.add(rk)
    row = {"section": sec.group(1), "type": b["type"], "rk": rk, "title": r.get("title"), "key": r.get("key"),
           "upgraded": r.get("upgraded")}
    try:
        cur = pc.metadata(rk)
    except RuntimeError as e:
        if "HTTP 404" in str(e):
            return "gone"
        print(f"  FAILED: {r.get('title') or rk}: {redact(e)}")
        return False
    if cur["addedAt"] != b["addedAt.value"]:
        return "changed"                                # changed since (by hand, or Plex re-created the item): leave
    if not apply:
        return True
    ok, _ = plex_set_addedat(pc, journal, row, r["old"]["addedAt"], bool(r["old"].get("locked")), "undo",
                             before=cur)
    if not ok:
        print(f"  {fail_words(ok)}: {r.get('title') or rk} (see the journal)")
    return bool(ok)


