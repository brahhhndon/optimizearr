# ================================================================= "Not in your language" (1.2.0)
# One language per library, chosen on Settings → Libraries: the daily file check (import-check) counts which files have
# it (arrtool_parts/language_list.py) and this page lists the titles that lack it. It only shows them: no search, no
# alert, no To fix row. Hide is To fix's own (/fix/ignore), with ids To fix never uses.
LANGUAGE_PATH = "/language"
LANGUAGE_SETTINGS_URL = "/settings?tab=libraries#library-language"
LANGUAGE_ID_PREFIX = "mylang:"
LANGUAGE_PAGE = 50
LANGUAGE_LIMIT_WORDS = (
    "A search won't fetch your language by itself. Radarr and Sonarr ask for a language only when the title's quality "
    "profile or its custom formats prefer it, and the ones Optimizearr makes don't. To get a copy by hand, open the "
    "title and use Interactive Search.")


def language_names(codes):
    """["eng/jpn", ...] as a report row has them -> "English, Japanese"; a code nobody knows stays as it is"""
    names = {code: nm for nm in reversed(arrtool.ISO639_2) for code in (*arrtool.ISO639_2[nm], arrtool.ISO639_1.get(nm))}
    parts = [c for x in _strs(codes) for c in x.split("/") if c]
    return ", ".join(dict.fromkeys(names.get(c) or names.get(re.split(r"[-_]", c)[0]) or c for c in parts))


def language_row_id(lib, language, r):
    """a row's id for Hide: the library, its language and the title (a series: its season), never the title's name"""
    s = r.get("season")
    return f"{LANGUAGE_ID_PREFIX}{lib}:{language}:{_int(r.get('item_id'))}" + ("" if s is None else f":{_int(s)}")


def language_view(cfg, rep):
    """-> ({library: its counts, with "at" (when they were read)}, [rows, newest first]) for the libraries that have a
    language now. A library counted for another language than the one it has now isn't counted yet"""
    rep = rep if isinstance(rep, dict) else {}
    insts = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
    libs, rows = {}, []
    for n, language in arrtool.library_languages(cfg or {}).items():
        e = insts.get(n)
        if not isinstance(e, dict) or e.get("language") != language:
            libs[n] = {"language": language, "counted": False}
            continue
        libs[n] = dict({k: _int(e.get(k)) for k in ("has", "lacks", "unknown", "files", "titles")}, language=language,
                       counted=True, at=e.get("kept_at") or rep.get("at"), not_read=bool(e.get("not_read")))
        for r in e.get("rows") if isinstance(e.get("rows"), list) else []:
            if isinstance(r, dict):
                rows.append(dict(r, lib=n, language=language, id=language_row_id(n, language, r)))
    rows.sort(key=lambda r: str(r.get("title") or "").lower())
    rows.sort(key=lambda r: str(r.get("added") or ""), reverse=True)
    return libs, rows


def language_row_html(r, libs, back, hidden):
    """one title (a series: one season) of the list"""
    name = title_words(r.get("title"), r.get("year"))
    some = ""
    if r.get("season") is not None:
        lacks, files, unk = _int(r.get("lacks")), _int(r.get("files")), _int(r.get("unknown"))
        some = (f"<div class=mut>Season {_int(r['season'])}: {lacks} of {plural(files, 'file')} "
                f"{'lacks' if lacks == 1 else 'lack'} it" + (f", {unk} unknown" if unk else "") + "</div>")
        name_said = f"{name} season {_int(r['season'])}"
    else:
        name_said = name
    said = name_said[:120]
    if hidden:
        act = post_form("/fix/ignore", {"id": r["id"], "days": "0", "back": back}, "Show again", "small",
                        aria=f"Show {said} again")
    else:
        act = (post_form("/fix/ignore", {"id": r["id"], "days": "30", "back": back}, "Hide 30 days", "small",
                         aria=f"Hide {said} for 30 days")
               + post_form("/fix/ignore", {"id": r["id"], "days": "forever", "back": back}, "Hide for good", "small",
                           aria=f"Hide {said} for good"))
    return (f"<tr><td>{title_link(name, r['lib'], r.get('item_id'), libs, 'language')}{some}</td><td>{_e(r['lib'])}</td>"
            f"<td>{_e(language_names(r.get('audio')) or '-')}</td><td>{when_text(r.get('added')) or '-'}</td>"
            f"<td class=act>{act}</td></tr>")


def render_language(rep, cfg, ignored, libs, q=None):
    """GET /language. rep: state/language-list.json; ignored: Service.ignored; q: lib, q, hidden and page"""
    q = q or {}
    have, rows = language_view(cfg, rep)
    intro = "<p class=mut>Titles with no audio in the language you chose for their library. A list only.</p>"
    limit = f"<section class=note id=language-limit><p>{_e(LANGUAGE_LIMIT_WORDS)}</p></section>"
    if not have:
        return page("Not in your language", intro + (
            f"<section class=empty><span class=eic style='--ic:url(/ui/{_e(empty_icon(LANGUAGE_PATH))}.svg)' "
            "aria-hidden=true></span><h2>No library has a language yet</h2><p>Choose one language for a library, and "
            "the daily file check counts which of its files have it. Until then nothing is counted.</p><p>"
            f"<a class=btn href='{_e(LANGUAGE_SETTINGS_URL)}'>Choose a language</a></p></section>") + limit,
            current=LANGUAGE_PATH)
    lib = filter_lib(q.get("lib"), have)
    fq = filter_q(q.get("q"))
    if not any(v["counted"] for v in have.values()):
        said = ", ".join(f"{n}: {v['language']}" for n, v in have.items())
        return page("Not in your language", intro + empty_state(
            "Not counted yet", f"The next file check counts them ({said}).", "import-check", LANGUAGE_PATH) + limit,
            current=LANGUAGE_PATH)
    lines = []
    for n, v in have.items():
        name = f"<b><a href='{_e(page_url(LANGUAGE_PATH, lib=n))}'>{_e(n)}</a></b>: "
        lines.append("<li>" + name + (
            f"{v['lacks']:,} of {plural(v['files'], 'file')} {'lacks' if v['lacks'] == 1 else 'lack'} {_e(v['language'])}, "
            f"{v['has']:,} {'has' if v['has'] == 1 else 'have'} it, {v['unknown']:,} unknown "
            f"<span class=mut>(counted {when_text(v['at'])})</span>"
            + ("<div class=mut>Not read since: these are its last numbers.</div>" if v["not_read"] else "")
            if v["counted"] else f"{_e(v['language'])}, not counted yet: the next file check does it.") + "</li>")
    counts = ("<section id=language-counts><ul class=alist>" + "".join(lines) + "</ul><details class=hfold><summary>What the "
              "numbers mean</summary>" + help_list([
                  "Unknown: no media info yet, or a track that names no language. It is never counted as lacking.",
                  "A commentary track doesn't count, where the check could tell that it is one.",
                  "A series' specials aren't counted.",
                  Html("The language of each library is on <a href='" + _e(LANGUAGE_SETTINGS_URL) + "'>Settings → Libraries</a>.")])
              + "</details></section>")
    mine = [r for r in rows if not lib or r["lib"] == lib]
    gone = [r for r in mine if r["id"] in (ignored or {})]
    shown = [r for r in mine if r["id"] not in (ignored or {})]
    hidden = q.get("hidden") == "1"
    pick = row_filter(gone if hidden else shown, fq, ("title", "lib", lambda r: language_names(r.get("audio"))))
    pages = max(1, -(-len(pick) // LANGUAGE_PAGE))
    p = min(max(1, _int(q.get("page"))), pages)

    def href(pg=None):
        return page_url(LANGUAGE_PATH, lib=lib, q=fq, hidden="1" if hidden else None, page=pg if pg != 1 else None)
    out = [intro, limit, counts]
    # the report keeps the newest rows of a library: said when it holds fewer than it counted
    cut = [n for n, v in have.items() if v["counted"] and (not lib or n == lib) and
           v["titles"] > sum(1 for r in rows if r["lib"] == n)]
    unit = "title or season" if any(r.get("season") is not None for r in mine) else "title"
    units = "titles and seasons" if unit != "title" else "titles"
    head = (f"{plural(len(gone), 'hidden ' + unit, 'hidden ' + units)}" if hidden else
            f"{plural(len(shown), unit, units)} without your language") + (f" in {lib}" if lib else "")
    other = (f"<a href='{_e(page_url(LANGUAGE_PATH, lib=lib))}'>Back to the list</a>" if hidden else
             f"<a href='{_e(page_url(LANGUAGE_PATH, lib=lib, hidden='1'))}'>Hidden ({len(gone):,})</a>" if gone else "")
    out.append(f"<section id=language-titles><h2>{_e(head)}</h2>" + (f"<p>{other}</p>" if other else ""))
    if cut:
        out.append(f"<p class=mut>Only the newest {arrtool.LANGUAGE_LIST_ROWS:,} are listed for {_e(', '.join(cut))}.</p>")
    if gone if hidden else shown:
        out.append(filter_bar(LANGUAGE_PATH, dict(q=fq, lib=lib), have, keep={"hidden": "1"} if hidden else None,
                              placeholder="filter by title or audio"))
    if pick:
        back = href(p)
        out.append("<table><tr><th>title</th><th>library</th><th>its audio</th><th>added</th><th><span class=sr>Hide"
                   "</span></th></tr>" + "".join(language_row_html(r, libs, back, hidden) for r in
                                                 pick[(p - 1) * LANGUAGE_PAGE:p * LANGUAGE_PAGE]) + "</table>"
                   + pager(href, p, pages))
    elif fq and (gone if hidden else shown):
        out.append(nothing_matches(fq, page_url(LANGUAGE_PATH, hidden="1" if hidden else None)))
    elif hidden:
        out.append(empty_line("Nothing is hidden here."))
    elif gone:
        out.append(empty_line("Every title without your language is hidden."))
    elif lib and not have[lib]["counted"]:
        out.append(empty_line("This library isn't counted yet: the next file check does it."))
    else:
        unk = sum(v.get("unknown", 0) for n, v in have.items() if not lib or n == lib)
        out.append(empty_line("No file that could be read lacks it." + (
            f" {_e(plural(unk, 'file'))} {'is' if unk == 1 else 'are'} unknown." if unk else ""), ok=not unk))
    return page("Not in your language", "".join(out) + "</section>", current=LANGUAGE_PATH)


# ---- the setting: Settings → Libraries → Your language
def language_libraries(cfg):
    """the libraries that can have a language: every Radarr and Sonarr one, in config order"""
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    return [n for n, i in insts.items() if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr")]


def render_library_language(v, login=""):
    """Settings → Libraries: one language per library, or none (as it comes). login: the form's password field"""
    now_ = v.get("library_language") if isinstance(v.get("library_language"), dict) else {}
    if not now_:
        return ""
    rows = "".join(
        f"<tr><td><b>{_e(n)}</b></td><td><select name='mylang~{_e(n)}' aria-label='Your language: {_e(n)}'>"
        "<option value=''>none</option>" + "".join(
            f"<option value='{_e(x)}'{' selected' if x == cur else ''}>{_e(x)}</option>" for x in sorted(arrtool.ISO639_2))
        + "</select></td></tr>" for n, cur in now_.items())
    return ("<section id=library-language><h2>Your language</h2><p class=mut>For the list <a href='/language'>Not in "
            "your language</a>: which titles have no audio in it. It only counts and lists: scores, searches and alerts "
            "stay as they are. None: nothing is counted.</p><form method=post action='/settings/config'>"
            "<input type=hidden name=section value=library_language><table class=libs><tr><th>Library</th>"
            f"<th>Language</th></tr>{rows}</table>{login}"
            "<div class=saverow><button>Save languages…</button></div></form></section>")


def library_language_now(cfg):
    """{library: its language or ""} for the form"""
    got = arrtool.library_languages(cfg or {})
    return {n: got.get(n, "") for n in language_libraries(cfg)}


def library_language_mutation(f, cfg):
    """Settings → Libraries → Your language -> (mutate, what). Only the libraries the form showed change: a line for
    another name in the config file stays"""
    now_, want = library_language_now(cfg), {}
    for k, v in f.items():
        if not str(k).startswith("mylang~"):
            continue
        n = str(k)[len("mylang~"):]
        if n not in now_:
            raise ValueError(f"{n} isn't in the config any more: reload the page; nothing was changed")
        if v and v not in arrtool.ISO639_2:
            raise ValueError(f"{n}: pick a language from the list; nothing was changed")
        want[n] = v or ""
    if not want:
        raise ValueError(STALE_FORM)
    changes = {n: v for n, v in want.items() if v != now_[n]}
    if not changes:
        raise NothingToSave()

    def mutate(c):
        ic = c.get("import_check")
        if ic is not None and not isinstance(ic, dict):
            raise ValueError("import_check is not a block in the config: edit it in instances.json")
        new = collections.OrderedDict(ic or {})
        langs = collections.OrderedDict(new["library_language"] if isinstance(new.get("library_language"), dict) else {})
        for n, v in changes.items():
            if v:
                langs[n] = v
            else:
                langs.pop(n, None)
        if langs:
            new["library_language"] = langs
        else:
            new.pop("library_language", None)
        if new or ic is not None:
            c["import_check"] = new
    return mutate, "Your language: " + "; ".join(f"{n}: {v or 'none'}" for n, v in changes.items())
