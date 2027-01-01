REPO_URL = "https://github.com/brahhhndon/optimizearr"
# Help's "where is what": each part of the sidebar, what it is for (the page names as the sidebar says them)
HELP_PAGE_WORDS = {
    "/": "How things are right now, and the one list of what needs you. Start here each day.",
    "/fix": "Everything that needs a person: problems first, then suggestions and storage ideas.",
    "/queue": "Downloads Radarr and Sonarr are waiting on or stuck with, and what to do about each.",
    # review 6 (F2 10): one way of naming the two apps in a line
    "/changes": "What this tool will change in Radarr and Sonarr: stage, plan, check, Apply. Nothing reaches Radarr and "
                "Sonarr before Apply. Undo an apply is its second tab.",
    "/wanted": "Radarr and Sonarr's missing and cutoff-unmet lists and the coming 14 days, every library together or one at a "
               "time.",
    "/upgrades": "What the upgrade search replaced, what grew or shrank, and the search itself (its second tab).",
    "/mismatches": "Files whose score differs from what their name should score, the Naming fix, and the titles "
                   "without the language you chose.",
    "/storage": "Where disk space goes: files stored twice, the cache, quarantine, and ideas to get space back.",
    # review 8 (11): what Trends shows, by its own names
    "/trends": "How your libraries change over time: x265 share, mis-scored files, below your quality and free space.",
    "/ladder": "One library's ranks, best first: move a rank, type its score, set where upgrades stop. Its tabs: each "
               "rank's release groups, your own ranks and formats, What if, Explain a release, other guides.",
    "/styles/about": "The styles a title can have (Standard, Keep, Efficient, Lossless and your own), what each "
                     "does, its titles, and the upgrade search's guards.",
    "/profiles": "Each library's quality profiles: scores, sizes, delay and release profiles.",
    "/media": "Plex, Jellyfin and Emby: the libraries they hold and whether they match Radarr and Sonarr.",
    "/leaving-soon": "Titles your rules say nobody watches, with a grace period before anything is offered.",
    "/setup": "First time? The steps in order, and the setup wizard.",
    "/apps": "Every Radarr, Sonarr, Lidarr and Prowlarr this tool reads: health, version and risky settings. "
             "Recommendations: other tools that cause outside warnings, and how to turn that part off.",
    "/indexers": "Prowlarr's indexers: which need a look, and how each app's list compares.",
    "/system/tasks": "Every job: what is running and queued now, when it last ran, what it found, Run now, and its "
                     "log.",
    "/activity": "Every change this tool made, with what was there before.",
    "/settings": "This tool's own setup: keys, libraries, schedule, notifications, apps."}


def help_where():
    """Help's "Where is what", one row per sidebar link, read from NAV_MAIN / NAV_MORE / NAV_END so no page is missing:
    [(name, href, plain sentence)]. A page under a sidebar group says which ("Setup (under System)")"""
    rows = [(n, u, HELP_PAGE_WORDS.get(u, "")) for u, n in NAV_MAIN]
    for grp, items in NAV_MORE:
        for u, n in items:
            rows.append((f"{n} (under {grp})" if grp == "System" else n, u, HELP_PAGE_WORDS.get(u, "")))
    for u, n in NAV_END:
        rows.append((n, SETTINGS_LANDING_HREF if u == "/settings" else u, HELP_PAGE_WORDS.get(u, "")))
    return rows


HELP_WHERE = tuple(help_where())


def render_help():
    where = ("<section id=where><h2>Where is what</h2><dl class=where>" + "".join(
        f"<dt><a href='{_e(u)}'>{_e(n)}</a></dt><dd>{_e(d)}</dd>" for n, u, d in HELP_WHERE) + "</dl>"
        f"<p class=mut>The full guide is the {ext_link(REPO_URL + '#readme', 'README')}, with "
        f"more in the {ext_link(REPO_URL + '/tree/main/docs', 'docs folder')}.</p></section>")
    # the intro is a card of its own, so the cards below keep the page's usual gap
    return page("Help", "<section id=start><p class=pans><b>New here?</b> <a href='/setup'>Setup</a> walks you "
                "through it. The words every page uses are explained below.</p>"
                "<p><b>Buttons:</b> a button whose name ends in … shows what it will do on the next page and asks "
                "first. One without … acts at once (Search now, Rescan files, Grab now, Skip 30 days). It deletes "
                "nothing itself, but a search may bring a better copy that replaces your file. A gray button is off: the line at the top of its page says why. "
                "<a href='#buttons'>More under Buttons</a>.</p>"
                # B11 (1.1.0 review): the keys, which only the page script adds
                "<p><b>Keys:</b> press <kbd>?</kbd> on any page for the list of keys (they need JavaScript).<br>"
                "<kbd>/</kbd> goes to the box at the top, which jumps to a page or a title. On To fix, <kbd>j</kbd> and "
                "<kbd>k</kbd> move from row to row.</p></section>" + where +
                "<section id=words><h2>Words, A–Z</h2>" + help_index() + glossary_html() + "</section>"
                "<p class=mut>Stuck, or found a bug? <a href='/system/about#help'>About and support → Get help</a>.</p>")


def known_groups():
    """every release group the ladder names (x265 ranks and x264 lists), for the What if box's suggestions"""
    d = tiers_data()
    out = set()
    for t in (d.get("x265_tiers") or {}).values():
        if isinstance(t, dict):
            out.update(str(n) for n in t.get("names") or [] if isinstance(n, str))
    for lst in (d.get("x264_groups") or {}).values():
        if isinstance(lst, list):
            out.update(str(n) for n in lst if isinstance(n, str))
    return sorted(out, key=str.lower)


# a name What if (and a rank move) takes: the one check apply_moves makes, as a page regex
WHATIF_GROUP_RX = re.compile(r"^[A-Za-z0-9._+-]{1,40}\Z")
WHATIF_INTRO = ("<p class=mut>Pick a release group and a rank to see which files would score up or down, before "
                "staging anything.</p>"
                "<p class=mut>To see a library's whole ladder with your legacy labels, your own ranks and the upgrade "
                "until score, and to move ranks: <a href='/ladder'>Ladder →</a></p>")


def whatif_options(tiers, cur="", now="", by_lib=None):
    """the What if rank <option>s: with by_lib ([(libraries label, [ranks its ladder uses])]) the ranks every
    Managed library's ladder shares in one <optgroup> (x265 best first, then the x264 ranks, LQ and no rank), then
    one per ladder with only its extra ranks ("Only sonarr, sonarr-kids"), so each rank is listed once; the group's
    current rank says "(now)". Without by_lib, one list best first. LQ and no rank come last, after every ladder's
    own ranks (the order Changes' rank picker has). Nothing picked yet: a blank "pick a rank…" first, which the
    browser won't send (never the top rank by default)"""
    picked = []
    blank = ("" if cur in tiers else "<option value='' selected disabled>pick a rank…</option>")

    def opt(t, text_):
        sel = " selected" if t == cur and not picked else ""
        if sel:
            picked.append(t)
        return (f"<option value='{_e(t)}'{sel}>{_e(text_)}{' (now)' if now and t == now else ''}</option>")
    groups = []
    every = [t for t in tiers if t in ("t1", "t2", "t3", "lq", "none")]
    for label, ranks in by_lib or []:
        rs = [t for t in ranks if t in tiers and t not in every]
        if rs:
            groups.append((label, rs))
    if not groups:
        return blank + "".join(opt(t, x) for t, x in tier_option_rows(tiers))
    # each rank once: the ranks every Managed library's ladder shares first (best first, then x264), then only the
    # extra ranks of each ladder under the libraries that use them, then LQ and no rank
    shared = set.intersection(*(set(rs) for _, rs in groups))
    last = [t for t in every if t in ("lq", "none")]
    first = [t for t in tiers if t in shared] + [t for t in every if t not in last]
    extra = [(f"Only {label}", [t for t in tiers if t in rs and t not in shared]) for label, rs in groups]
    used = {t for _, rs in groups for t in rs}
    other = [t for t in tiers if t not in used and t not in every]
    out = [blank]
    for label, rs in [("Every Managed library", first)] + [(lb, rs) for lb, rs in extra if rs] + \
            ([("No library's ladder uses these", other)] if other else []) + \
            ([("Blocked or no rank", last)] if last else []):
        out.append(f"<optgroup label='{_e(label)}'>" + "".join(opt(t, x) for t, x in tier_option_rows(rs)) +
                   "</optgroup>")
    return "".join(out)


ONE_LIBRARY_RANK_NOTE = ("To change one library only, override the rank's score on <a href='/changes'>Changes</a>. It moves "
                         "every group in that rank.")
# 1.0.8 (item 15): with two or more Managed libraries a group can be moved in one of them only
ONE_LIBRARY_MOVE_NOTE = ("To move the group in one library only, pick it in the last list: every other library keeps "
                         "its ranks, and that library's move wins over a move for every library. To move every group "
                         "of a rank in one library, override the rank's score on <a href='/changes'>Changes</a>.")


# 1.0.9 (item 4): a "library" for a rank move is a whole Radarr or Sonarr; a studio's titles inside a shared one are not
OWN_ARR_NOTE = ("A library here is one whole Radarr or Sonarr. A studio such as Disney can have its own ranks only "
                "when it is its own Radarr (its own entry in your config). Disney titles inside a Radarr you share "
                "with other titles use that Radarr's formats, so they can't rank a group differently. Give them "
                "their own Radarr, or use a style (Keep, Efficient) instead.")


def whatif_lib_select(libs, lib="", name="lib", here=""):
    """the "in which library" list for a rank move: every library (the default, sent blank), or one Managed library
    only. Nothing with fewer than two Managed libraries (every library is the one). here (1.1.3, RANKS-6): the library
    whose page this is, listed first, before every library; lib still says which one is picked"""
    if not libs or len(libs) < 2:
        return ""

    def one(n):
        return f"<option value='{_e(n)}'{' selected' if n == lib else ''}>in {_e(n)} only</option>"
    every = f"<option value=''{' selected' if here and not lib else ''}>in every library</option>"
    return (f"<select name={name} aria-label='In which library'>" + (one(here) if here in libs else "") + every +
            "".join(one(n) for n in libs if n != here) + "</select> ")


def whatif_form(tiers, group="", tier="", now="", by_lib=None, lib="", libs=None, example=True):
    """What if's form, its read-only line, an example answer (example: before anything is asked) and its notes folded
    under More about this"""
    opts = whatif_options(tiers, tier or now, now, by_lib)
    groups = "".join(f"<option value='{_e(g)}'>" for g in known_groups()[:400])
    # a phone: the words above, the field and the rank list full width, "to" left out (as Add a change's form)
    return ("<section><h2>What if</h2><form method=get action='/what-if' class=whatif>"
            "<span class=wlab>move release group</span> "
            f"<input name=group aria-label='Release group' value='{_e(group)}' required maxlength=40 list=wgroups "
            f"placeholder='e.g. Tigole' pattern='[A-Za-z0-9._+\\-]+' size=14><datalist id=wgroups>{groups}</datalist> "
            f"<span class=wto>to</span> <select name=tier required aria-label='Rank (best first)'>{opts}</select> "
            f"{whatif_lib_select(libs, lib)}<button>Show</button></form>"
            + WHATIF_READ_ONLY + (WHATIF_EXAMPLE if example else "") +
            # B12 (1.1.0 review): the longer notes folded, one fact a line, the studio note only here
            "<details class=hmore><summary>More about this</summary><ul class='help mut'>"
            "<li>It scores the files from the last library audit and the grabs from the last release-group report "
            "with the group moved.</li>"
            "<li>New groups the jobs found are on <a href='/fix?area=newgroups'>To fix → New release groups</a>. "
            "Every rank's groups are on the <a href='/ladder?tab=groups'>Ladder</a>.</li>"
            f"<li>{ONE_LIBRARY_RANK_NOTE if not libs or len(libs) < 2 else ONE_LIBRARY_MOVE_NOTE}</li>"
            f"<li>{OWN_ARR_NOTE}</li>" + (
                "<li>x265 Tier 7 (HEVC by trusted WEB/x264 groups) can't be picked here: it takes its groups "
                "from the x264 ranks. Neither can scores that aren't rows on the ladder (Large x264 files, a size rule, the streaming-service, source and HONE bonuses): they don't follow group lists.</li>"
                if by_lib else "") + "</ul></details></section>")


# review 2 (19): What if's read-only line
WHATIF_READ_ONLY = "<p class=mut>It only reads: nothing is changed.</p>"
# B12 (1.1.0 review): what an answer looks like, under the form before anything is asked
WHATIF_EXAMPLE = ("<p class='mut wiex'>You'll see, for each library, how many files and recent grabs would score up "
                  "or down.<br>Example answer (not a real result): movies: 0 files would score up and 4 down (of 12).</p>")


CODEC_RX = {"x265": re.compile(r"\b(?:x265|h\.?265|hevc)\b", re.I), "x264": re.compile(r"\b(?:x264|h\.?264|avc)\b", re.I)}


def whatif_codec_note(r, tier):
    """a gentle warning when most of the group's recent grabs are the other codec than the rank it would move to"""
    want = "x264" if tier in ("t1", "t2", "t3") else None if tier in ("lq", "none") else "x265"
    if not want:
        return ""
    other = "x264" if want == "x265" else "x265"
    names = [str(x.get("name") or "") for res in (r.get("instances") or {}).values()
             for x in (res.get("grabs") or []) + (res.get("files") or [])]
    hit = {c: sum(1 for n in names if CODEC_RX[c].search(n)) for c in ("x265", "x264")}
    if hit[other] >= 3 and hit[other] > 2 * hit[want]:
        return (f"<p class=warn>Most of this group's files and recent grabs are {other} ({hit[other]} of "
                f"{len(names)}), but you picked an {want} rank. An {want} rank only scores {want} releases: its "
                f"{other} files keep scoring by an {other} rank (the tables below show where each lands). Check the "
                "rank before staging.</p>")
    return ""


def whatif_rows(rows):
    """a result table's rows, episodes of one season that move the same way as one row ("Sitcom S2 · 13 episodes"),
    their file names folded under it"""
    groups = {}
    for x in rows:
        k = (x.get("title"), x.get("season"), x.get("score_from"), x.get("score_to"), x.get("from"), x.get("to"))
        groups.setdefault(k, []).append(x)
    out = []
    for (title, season, sf, st, fr, to), xs in groups.items():
        what = str(title) + season_suffix(season)
        cls = "ok" if _int(st) > _int(sf) else "bad"
        # a grab has no file name: its date, in words (when_text is already HTML)
        names = [_e(x["name"]) if x.get("name") else when_text(x["date"]) if x.get("date") else "" for x in xs]
        if len(xs) > 1:
            sub = (f"<details class=names><summary>{plural(len(xs), 'episode')}</summary>"
                   + "".join(f"<div>{nm}</div>" for nm in names) + "</details>")
        else:
            sub = f"<div class=mut>{names[0]}</div>"
        out.append(f"<tr><td>{_e(what)}{sub}</td><td class={cls}>{_e(sf)} → {_e(st)}</td>"
                   f"<td>{_e(fr)} → {_e(to)}</td></tr>")
    return "".join(out)


# the word "ladder" for a first-time owner, at its first use on a page that keeps the word (What if, Settings →
# Libraries, Setup): one line, linked to the Ladder
LADDER_NOTE = ("<p class='mut laddernote'><b>The ladder:</b> this tool's ranking of release groups, best first. Each "
               "rank is a custom format worth more points the better the group (see the <a href='/ladder'>Ladder</a>).</p>")
# over the Ladder's Release groups by rank: what a rank's groups are
LADDER_NOTE_HERE = ("<p class='mut laddernote'><b>Each rank's release groups:</b> this tool's ranking of release "
                    "groups, best first. Each rank is a custom format worth more points the better the group.</p>")


def search_days_words(by_lane, sw):
    """1.3.0 (M5-5): how long the upgrade search takes to ask once for so many titles and seasons: by_lane {its kind: how
    many}, by the limits in sw (the sweep config). "At least", since everything else on its list shares those limits; it says
    how long searching takes, never when something is done. "" with nothing to search for or no config"""
    if not isinstance(sw, dict):
        return ""
    p, by = sweep_pace(sw), {k: n for k, n in (by_lane or {}).items() if _int(n) > 0}
    off, on = ({k: n for k, n in by.items() if (p["caps"].get(k) == 0) is x} for x in (True, False))
    out, most = [], min([p["turns"], *([p["searches"]] if p["searches"] is not None else [])])
    n = sum(on.values())
    if n and most > 0:
        days = max([-(-n // most), *(-(-k // p["caps"][x]) for x, k in on.items() if p["caps"].get(x))])
        out.append(f"Asking for {'it' if n == 1 else 'each'} once is {plural(n, 'search', 'searches')} (one a movie or a season): by "
                   f"searching, at least {plural(days, 'day')} at the limits you set.")
    out += [f"The search for {sweep_lane_words(k)} is off, so {plural(m, 'title or season', 'titles and seasons')} of these "
            f"{'waits' if m == 1 else 'wait'} for Radarr's or Sonarr's own feed." for k, m in off.items()]
    return " ".join(out)


def players_html(p, short=False):
    """1.3.0 (I5-2): how often each player had the picture converted, x265 beside x264 on the same player (arrtool
    player_codecs). "" with no player that played enough of both. short: the Estimate's one line"""
    p = p if isinstance(p, dict) else {}
    two = lambda r, c: isinstance(r.get(c), list) and len(r[c]) == 2 and _int(r[c][0]) > 0             # noqa: E731
    rows = [r for r in (p.get("players") if isinstance(p.get("players"), list) else []) if isinstance(r, dict) and two(r, "x265") and two(r, "x264")]
    if not rows:
        return ""
    if short:
        said = "".join(f"<li>{_e(r.get('player'))}: {_int(r['x265'][1]):,} of {_int(r['x265'][0]):,} x265 plays, "
                       f"{_int(r['x264'][1]):,} of {_int(r['x264'][0]):,} x264 plays</li>" for r in rows[:5])
        return f"<p class=mut>Plays here whose picture was converted (<a href='/trends#players'>all players →</a>):</p><ul class=mut>{said}</ul>"
    cell = lambda r, c: f"<td class=num>{_int(r[c][1]):,} of {_int(r[c][0]):,}</td>"                      # noqa: E731
    wait = _int(p.get("waiting"))
    return ("<section id=players><h2>x265 and x264 on your players</h2><table><tr><th>player</th><th class=num>x265 plays converted</th>"
            "<th class=num>x264 plays converted</th></tr>"
            + "".join(f"<tr><td>{_e(r.get('player'))}</td>{cell(r, 'x265')}{cell(r, 'x264')}</tr>" for r in rows[:50]) + "</table>"
            f"<p class=mut>From your own plays of the last {_int(p.get('days'))} days in Tautulli. Only a converted picture counts, not converted sound. "
            f"A player shows here from {arrtool.PLAYER_LEAST} plays of each. A play counts only when the file it played is still there."
            + (f" {plural(wait, 'player')} not shown yet: some of the plays are still to be looked up at the next watch history check." if wait else "")
            + "</p></section>")


def price_words(lanes, got=None, sw=None):
    """1.3.0 (S14-4, M5-5): what a library's upgrades would cost, as sentences, for the Estimate and for the confirm that makes
    a library Managed: its files that can be replaced, what that downloads and frees when every one finds a copy, the same by
    how often a search here found one so far, and the days of searching. A number that isn't known says so, with the counts.
    lanes: {kind of search: arrtool.lane_price}. got: the library's part of estimate_beside. sw: the sweep config"""
    ls = {k: v for k, v in (lanes or {}).items() if isinstance(v, dict) and _int(v.get("files")) > 0}
    n, gb = sum(_int(v["files"]) for v in ls.values()), sum(_num(v.get("size_gb")) for v in ls.values())
    if not n:
        return []
    good = [v for v in ls.values() if isinstance(v.get("est_saved_gb"), (int, float)) and not isinstance(v["est_saved_gb"], bool)]
    size = lambda v: size_text(abs(v) * 1e9)                      # noqa: E731
    files = f"{plural(n, 'file')} ({size(gb)} now) can be replaced."
    if not good:
        have = max((_int(v.get("target_files")) for v in ls.values()), default=0)
        out = [files + f" How much that downloads and frees isn't known: {plural(have, 'file')} to measure by, and it takes "
               f"{arrtool.SIMULATE_MIN_SAMPLE} with a known running time on each side."]
    else:
        had = sum(_num(v.get("est_size_gb") if "est_size_gb" in v else v.get("size_gb")) for v in good)
        k = sum(_int(v.get("est_files") if "est_files" in v else v.get("files")) for v in good)
        saved = sum(v["est_saved_gb"] for v in good)
        down, near = max(0.0, had - saved), abs(saved) < max(1.0, 0.02 * had)
        out = [files + f" If {'it finds' if n == 1 else 'every one finds'} a copy, that is about {size(down)} to download"
               + (", for files of about the same size." if near else f", to free about {size(saved)}." if saved > 0 else
                  f", and the files are about {size(saved)} larger in all.")
               + (f" That counts {k:,} of the {n:,}: the others can't be measured." if k < n else "")]
        c = arrtool.found_counts(got.get("results"), tuple(ls)) if isinstance(got, dict) else None
        if c and c["judged"] >= arrtool.FIND_RATE_MIN:
            part = c["better"] / c["judged"]
            out.append(f"So far {c['better']:,} of {c['judged']:,} searches here found one. At that rate, asking once downloads "
                       + (f"about {size(down * part)}." if c["better"] else "nothing.")
                       + (" The two are far apart, so go by neither." if part < 0.25 else ""))
        elif c:
            out.append(f"How many would find one can't be said yet: {c['judged']:,} of {arrtool.FIND_RATE_MIN} searches here have a "
                       "known result.")
    days = search_days_words({k: v.get("searches") for k, v in ls.items()}, sw)
    return out + [days] * bool(days)


def whatif_line_html(res, sw=None):
    """1.1.9: how many of a library's files cross the line where their own profile's upgrades stop with the move ("" when
    none does), and the formats of the owner's the scores leave out. 1.3.0 (M5-5): what they weigh now, and the searches and
    days those that can be replaced take (sw: the sweep config)"""
    c, out = res.get("counts") or {}, []
    a, b = _int(c.get("files_start")), _int(c.get("files_stop"))
    gb = lambda k: f" ({size_text(c['bytes_' + k])} now)" if _int(c.get("bytes_" + k)) > 0 else ""      # noqa: E731
    if a:
        out.append(f"better releases can replace {plural(a, 'more file')}" + gb("start"))
    if b:
        out.append(f"{plural(b, 'file')}{gb('stop')} can no longer be replaced by a better score")
    left = [str(x[0]) for x in res.get("own_missing") or () if isinstance(x, (list, tuple)) and x]
    days = search_days_words(res.get("searches"), sw) if a else ""
    return (f"<p{data_counts(start=a, stop=b)}>With the move, {_e(' and '.join(out))}.</p>" if out else "") + (
        f"<p class=mut>{_e(days)}</p>" if days else "") + (
        f"<p class=mut>Scored without {_e(own_missing_words(left))}.</p>" if left else "")


def whatif_choices_html(group, now, tiers, lib=""):
    """ranks-12 (1.1.2): a group chip's What if shows the likely moves at once, each a GET link that answers it (it
    only reads): the rank just above and just below the group's rank now (best first, LQ and no rank left out) and LQ,
    blocked; then the Ladder's Move a release group, filled in, where a move is staged. '' when no single rank holds
    the group (or nothing ranks it)"""
    order = [t for t in tiers if t not in ("lq", "none")]
    if not group or now not in order:
        return ""
    i = order.index(now)
    picks = []
    if i > 0:
        picks.append(("one rank up", order[i - 1]))
    if i + 1 < len(order):
        picks.append(("one rank down", order[i + 1]))
    if "lq" in tiers:
        picks.append(("block it", "lq"))
    links = " · ".join(f"<a href='{_e(page_url('/what-if', group=group, tier=t, lib=lib or None))}'>{_e(w)}: "
                       f"{_e(tier_short(t) if t != 'lq' else whatif_now_words(t))} →</a>" for w, t in picks)
    return ("<p class=wichoice>" + (f"Show a move: {links}. " if links else "") +
            f"<span class=mut>Or pick any rank below.</span> <a href='{_e(ladder_move_href(group, lib=lib or None))}'>"
            "Stage a move on the Ladder →</a></p>")


def whatif_now_words(now):
    """the rank What if says a group is in now: 'x265 QxR', 'no rank'"""
    return "no rank" if now == "none" else tier_word(now)


# ranks-17: what the Score column adds up, said once above the tables
WHATIF_SCORE_NOTE = ("<p class='mut wiscore'>Score is a file's whole score: its rank's score plus your other formats "
                     "(audio, HDR and the like), so it is often a little above the rank's own score on the Ladder.</p>")


def tier_short(t):
    """an x265 rank's name without its list of groups, for a heading: 'x265 Tier 5 (TAoE, NAN0)' -> 'x265 Tier 5';
    every other rank's name (x264 tiers, LQ) as tier_word says it"""
    w = tier_word(t)
    if not isinstance((tiers_data().get("x265_tiers") or {}).get(t), dict):
        return w
    return re.sub(r"\s*\([^()]*\)\Z", "", w) or w


def whatif_lib_involved(res):
    """a library What if has something to show for: files or grabs involving the group"""
    c = res.get("counts") or {} if isinstance(res, dict) else {}
    return bool(_int(c.get("files_checked")) or _int(c.get("grabs_checked")) or
                (isinstance(res, dict) and (res.get("files") or res.get("grabs"))))


def whatif_involved(r):
    """any library has something to show for the move (the Stage button at the bottom shows then)"""
    return any(whatif_lib_involved(res) for res in (r.get("instances") or {}).values())


def whatif_stacked(r):
    """how many files and grabs the move would leave matching two ranks at once"""
    return sum(_int((res.get("counts") or {}).get(k)) for res in (r.get("instances") or {}).values()
               if isinstance(res, dict) for k in ("files_stacked", "grabs_stacked"))


def render_whatif(r, tiers, group, tier, now="", by_lib=None, lib="", libs=None, sw=None):
    data = bool(r.get("files_at") or r.get("grabs_at"))
    same = bool(now) and now == tier
    where_ = f" in {lib}" if lib else ""
    # 1.1.2 (ranks-12): the Stage link is repeated in the verdict line at the top, next to the answer
    stage_href = ladder_move_href(group, tier, lib or None, lib or None)
    top_stage = bool(data) and not same and whatif_involved(r)
    lead = (f"<p class=pans><b>Nothing would change</b>: {_e(group)} is already in {_e(whatif_now_words(now))}"
            f"{_e(where_)}. Pick another rank to see what a move would do.</p>" if same else whatif_lead(r, group, tier))
    if top_stage and lead.endswith("</p>"):
        lead = (lead[:-4] + f" <span class=wistop>· <a href='{_e(stage_href)}'>Stage this move on the Ladder →</a>"
                "</span></p>")
    out = [lead, LADDER_NOTE, whatif_form(tiers, group, tier, now=now, by_lib=by_lib, lib=lib, libs=libs,
                                            example=False),
           whatif_codec_note(r, tier)]
    if lib:
        out.append(f"<p class=mut>A move for {_e(lib)} only: only {_e(lib)} is scored below, every other library keeps "
                   "its ranks.</p>")
    # 1.1.2 (the owner's decision of 2026-12-21): What if only reads; the move is staged on the Ladder, filled in there
    stacked = whatif_stacked(r)
    if r.get("staged"):
        # 1.1.9: What if starts from what the next Apply would leave
        out.append(f"<p class=mut>This is on top of your <a href='/changes?at=staged#staged'>"
                   f"{_e(plural(_int(r['staged']), 'staged change'))}</a>: files as they score with "
                   f"{'it' if _int(r['staged']) == 1 else 'them'} applied.</p>")
    if stacked and not same:
        out.append(f"<section class=warn><p><b>{plural(stacked, 'file or grab', 'files and grabs')} would match two "
                   "ranks at once</b>: their score would be both ranks added together, not the one rank you picked "
                   "(the Rank column shows both, joined by +). Check the move before you stage it.</p></section>")
    for m in r["moves"]:
        now = ", ".join(dict.fromkeys(whatif_pos_word(t) for t in m["now"] or []))
        out.append(f"<p>{_e(m['group'])} is now in: {_e(now or 'no rank or list')}</p>")
    # where the numbers come from, each with its way to fill it in
    grabs_btn = ("" if r.get("grabs_at") or not r.get("files_at") else " " +
                 post_form("/jobs/run", {"job": "groups-report", "back": "/what-if"}, "Read recent grabs", "small"))
    out.append(f"<p class=mut>Files as of {when_text(r['files_at']) if r['files_at'] else 'never'} (library audit) · "
               + (f"grabs as of {when_text(r['grabs_at'])} (release-group report)" if r['grabs_at'] else
                  "no release-group report yet, so recent grabs aren't counted") +
               f"{grabs_btn}</p>")
    # ranks-17: a file's score is its whole score, not the rank's alone, so it rarely equals the Ladder's number
    if data and not same:
        out.append(WHATIF_SCORE_NOTE)
    for note in r["notes"]:
        out.append(f"<p class=warn>{_e(note)}</p>")
    if not r["instances"] and not r["notes"]:
        out.append("<p>No Managed library in the last library audit.</p>")
    unused = []
    involved = 0
    for n, res in r["instances"].items():
        c = res["counts"]
        if not whatif_lib_involved(res):
            unused.append(n)
            continue
        involved += 1
        # one fold per library: a long page with several, each opened or closed on its own
        # 1.0.9: files and grabs, each its own line
        out.append(f"<section class=fold><details open><summary><h2>{_e(n)}</h2></summary><p>Files: "
                   f"{tone_n(c['files_up'], 'up', 'ok')}, "
                   f"{tone_n(c['files_down'], 'down', 'bad')} of {c['files_checked']} involving the group"
                   f"<span class=fixline>Grabs: {tone_n(c['grabs_up'], 'up', 'ok')}, "
                   f"{tone_n(c['grabs_down'], 'down', 'bad')} of {c['grabs_checked']}</span></p>" + whatif_line_html(res, sw))
        for kind, rows, key in (("Files on disk", res["files"], "files"), ("Recent grabs", res["grabs"], "grabs")):
            if not rows:
                continue
            more = _int(c.get(key + "_changed")) - len(rows)
            # ranks-12: each table folded, its counts in the fold's line, so the page is short until one is opened
            out.append(f"<details class=wifold><summary>{kind} <span class=mut>({tone_n(c.get(key + '_up'), 'up', 'ok')}, "
                       f"{tone_n(c.get(key + '_down'), 'down', 'bad')}, {len(rows):,} listed)</span></summary>"
                       f"<table><tr><th>{kind}</th><th>Score</th><th>Rank</th></tr>{whatif_rows(rows)}</table>" +
                       (f"<p class=mut>The {len(rows):,} {key} with the biggest change are listed, and {more:,} more "
                        "not listed.</p>" if more > 0 else "") + "</details>")
        out.append("</details></section>")
    if unused:
        out.append(f"<p class=mut>Not used in {_e(', '.join(unused))}.</p>")
    # Stage after the evidence; with nothing in the library it only affects future grabs, and says so
    if same:
        pass                              # the rank it has: nothing to stage
    elif not data:
        out.append("<section class=warn><p>No library audit or release-group report yet, so there is nothing to "
                   "compare. Run the audit first (it only reads):</p>" +
                   post_form("/jobs/run", {"job": "audit", "back": "/what-if"}, "Run the library audit") + "</section>")
    elif involved:
        # a move that only makes files score lower isn't pushed: Stage is a plain button then
        tot = whatif_totals(r)
        loud = "btn" if (tot["down"] and not tot["up"]) or stacked else "btn pri"
        out.append(f"<section><a class='{loud}' href='{_e(stage_href)}'>Stage this move on the Ladder →</a>"
                   " <span class=mut>fills the move in there: nothing is staged until you press Stage move</span>"
                   + (f"<p class=mut>This move is for {_e(lib)} only, so {_e(lib)} must be its own Radarr or Sonarr "
                      "in your config. A studio's titles inside a Radarr shared with other titles can't have their "
                      "own ranks.</p>" if lib else "") + "</section>")
    else:
        out.append("<section><p>Nothing in your libraries uses this group yet: staging only changes how its future "
                   "releases score.</p>" + f"<a class=btn href='{_e(stage_href)}'>Stage this move on the Ladder →</a>"
                   + "</section>")
    # filed under What if (its tabs, About and sidebar place), the question as the heading
    q = f"What if {group} moved to {tier_word(tier)}" + (f" in {lib} only" if lib else "")
    # ranks-17: the heading names the rank without its list of groups (the form and the verdict line name it whole),
    # so a long rank name doesn't push the header's links onto a line of their own
    h1 = f"What if {group} moved to {tier_short(tier)}" + (f" in {lib} only" if lib else "")
    return page("What if", "".join(out), h1=h1, doc_title=q)


# 1.0.5: a report job's Schedule row links to where its results are read (its findings page, or the whole comparison)
SCHEDULE_RESULTS_PAGE = {"dict-watch": "/dict", "audit": "/mismatches", "import-check": "/fix?area=import",
                         "search-report": "/fix?area=search", "hdr-audit": "/fix?area=hdr",
                         "group-audit": "/fix?area=group", "legacy-groups": "/fix?area=legacy-group", "scorecard": "/indexers", "backup": "/backups",
                         "backup-check": "/backups", "arr-settings": "/fix?area=settings",
                         "lidarr-report": "/profiles/lidarr", "queue-clean": "/queue",
                         "leaving-soon": "/leaving-soon", "plex-addedat": "/media?server=plex",
                         "load-report": "/indexers#rss-load", "blocklist-report": "/queue#q-blrep",
                         "removal-regret": "/queue#q-regret"}


def schedule_results_link(n, words_html=""):
    """the row's "See its results →" link; left out when its words already link to that very page"""
    href = SCHEDULE_RESULTS_PAGE.get(n) or FINDINGS_LINK.get(n)
    if not href or f"href='{_e(href)}'" in words_html:
        return ""
    return f" <a href='{_e(href)}'>See its results →</a>"


# a report job's rc 1 with fails 0 is "found something" (run_job decides), shown as Findings with its page
FINDINGS_LINK = {"drift": "/fix?area=drift", "fleet": "/apps", "groups-report": "/fix?area=newgroups",
                 "upgrade-report": "/fix?area=loops", "trash-watch": "/trash", "dict-watch": "/fix?area=dict",
                 "profile-templates": "/templates",
                 "plex-check": "/fix?area=plex", "sub-audit": "/fix?area=subs", "requests-audit": "/fix?area=requests",
                 "usenet-audit": "/fix?area=usenet", "storage-audit": "/fix?area=storage",
                 "watch-audit": "/fix?area=watch", "media-check": "/media", "torrent-audit": "/fix?area=torrents",
                 "integrity-scan": "/fix?area=decode", "hygiene-audit": "/fix?area=tags"}
# rc 1 with this headline is "found something", not a failure (their rows reach To fix through fix_scan)
AUDIT_HEADLINES = {"sub-audit": "SUB AUDIT:", "requests-audit": "REQUESTS AUDIT:", "usenet-audit": "USENET AUDIT:",
                   "storage-audit": "STORAGE AUDIT:", "watch-audit": "WATCH AUDIT:", "torrent-audit": "TORRENT AUDIT:",
                   "integrity-scan": "INTEGRITY SCAN:", "hygiene-audit": "HYGIENE AUDIT:"}
# every report job's own headline: rc 1 with it is "found something" (run_job never counts it as a failure), whatever
# an older version stored in "fails" (1.0.1 counted some of them as failures)
REPORT_HEADS = dict(AUDIT_HEADLINES, **{"drift": "DRIFT:", "fleet": "FLEET:", "groups-report": "GROUPS REPORT:",
                                        "upgrade-report": "UPGRADE REPORT:", "trash-watch": "TRASH WATCH:",
                                        "dict-watch": "DICT WATCH:", "plex-check": "PLEX CHECK:",
                                        "media-check": "MEDIA CHECK:", "arr-settings": "ARR SETTINGS:"})


def job_found_something(name, j):
    """the job's last run exited 1 with its own report headline (or a count REPORT_COUNT_RX reads): it worked and
    found something. rc 1 without the headline is a real failure and stays one"""
    if not isinstance(j, dict) or j.get("rc") != 1:
        return False
    summ = str(j.get("summary") or "")
    head = REPORT_HEADS.get(name)
    return bool(head and summ.startswith(head)) or bool(report_findings(name, summ))


# the version whose checks last changed their rules (what a check finds, or how it words a row): results an older
# version made are "from before the update" after an update. Bump it only in a release that changes a check's rules,
# not on every release, so a plain update leaves Status' numbers alone
RESULTS_CHANGED_IN = "1.3.2"
# the last release that said whether its checks' rules changed (tools/release.py --rules asks, and sets both lines)
RESULTS_ASKED_IN = "1.3.2"


def results_revision():
    """the revision of the code that makes the reports: this version's number and a sha of arrtool's parts and the
    shipped rank data. It moves by itself when either changes, so two builds with one version number are told apart"""
    h = hashlib.sha256(arrtool.PARTS_SHA.encode())
    try:
        with open(IMAGE_TIERS, "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    except OSError:
        pass                                     # no rank data: every check says so itself
    return f"{arrtool.VERSION}+{h.hexdigest()[:12]}"


# 1.1.3 (TRUTH-1): stamped on every job result ("rev") and kept in the service state (results_rev)
RESULTS_REV = results_revision()


def result_is_old(j, changed_at=None):
    """a job result other code with other rules made, after an update: a change was recorded (changed_at, kept in the
    service state) and the result is one of these. From an older version, below RESULTS_CHANGED_IN (or with no "ver").
    From another build of this version (its "rev" isn't RESULTS_REV; the first 1.1.3 builds stamped none). From a newer
    version, after a downgrade. Pages show it as "from before the update" until the job runs again.
    A job view (Service._job_view) carries the answer as "old"."""
    if not isinstance(j, dict) or j.get("rc") is None:
        return False
    if changed_at is None:
        return bool(j.get("old"))
    ver, here = version_tuple(j.get("ver")) or (0, 0, 0), version_tuple(arrtool.VERSION) or (0, 0, 0)
    if ver == here:
        return j.get("rev") != RESULTS_REV
    if ver > here or (ver >= (1, 1, 3) and not j.get("rev")):
        return True
    return ver < (version_tuple(RESULTS_CHANGED_IN) or (0, 0, 0))


def fmt_secs(sec):
    """a job's run time: 45s, 2m 14s, 1h 3m"""
    if sec is None:
        return ""
    try:
        sec = max(0, int(round(float(sec))))
    except (TypeError, ValueError):
        return ""
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m {sec % 60:02d}s"
    return f"{sec // 3600}h {sec % 3600 // 60}m"


# the indexer-priority journal lines one day's file gives "set just now" (matching lines only, the newest)
IX_JOURNAL_LINES = 2000


def report_has_prowlarr_rows(kind, rep):
    """a scorecard or Apps check report with Prowlarr indexer rows a priority can be laid over"""
    if not isinstance(rep, dict):
        return False
    if kind == "scorecard":
        ih = rep.get("indexer_health")
        return isinstance(rep.get("indexers"), list) and bool(rep["indexers"]) and isinstance(ih, dict) and \
            isinstance(ih.get("rows"), list) and bool(ih["rows"])
    pr = rep.get("prowlarr")
    ih = pr.get("indexer_health") if isinstance(pr, dict) else None
    return isinstance(ih, dict) and isinstance(ih.get("rows"), list) and bool(ih["rows"])


def local_dt(s):
    """an ISO time from a report (local naive, or UTC with Z/offset) -> local naive datetime, or None"""
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        try:
            return datetime.datetime.fromtimestamp(s)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(s, str) or not s:
        return None
    s = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        d = datetime.datetime.fromisoformat(s)
        if d.year == 1:
            return None                 # 1.3.0 (C9-2): .NET's empty date is no date; west of UTC it raised, and the page with it
        if d.tzinfo:
            return d.astimezone().replace(tzinfo=None)
        # a zone-less stored time: in the zone it was written in (the TZ may have changed since); a date stays a date
        return arrtool.zone_local(d) if ":" in s else d
    except (OverflowError, OSError, ValueError):
        return None


# a past time (a run, a check) up to this far ahead of the clock is "just now" (another process's clock, a slow page)
PAST_SKEW_S = 300


def rel_time(when, now, future=False):
    """'3 h ago', 'in 42 min', 'just now'; '' when either is unknown. future: the time may be ahead (a next run, a
    snooze); without it a time ahead of the clock is never "in …" (a run or a check is never in the future): "just
    now" up to PAST_SKEW_S ahead, else the time itself ("today 22:04")"""
    w, n = local_dt(when) if not isinstance(when, datetime.datetime) else when, \
        local_dt(now) if not isinstance(now, datetime.datetime) else now
    if not w or not n:
        return ""
    d = (w - n).total_seconds()
    a = abs(d)
    if a < 60 or (not future and 0 < d <= PAST_SKEW_S):
        return "just now"
    if d > 0 and not future:
        return short_when(w, n)
    if a < 3600:
        t = f"{int(a // 60)} min"
    elif a < 48 * 3600:
        # A15: hours up to two days ("27 h ago"), never "yesterday" beside a date two calendar days back
        t = f"{int(round(a / 3600))} h"
    else:
        days = abs((w.date() - n.date()).days) or 2                   # calendar days, as the dates beside it count
        t = f"{days} days"
    return f"in {t}" if d > 0 else f"{t} ago"


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(d, now=None):
    """a date as people read it: 'today', 'yesterday', 'Dec 9', 'Dec 9 2025' (another year); never '12-09'"""
    now = now or datetime.datetime.now()
    if d.date() == now.date():
        return "today"
    if d.date() == (now - datetime.timedelta(days=1)).date():
        return "yesterday"
    if d.date() == (now + datetime.timedelta(days=1)).date():
        return "tomorrow"
    return f"{MONTHS[d.month - 1]} {d.day}" + (f" {d.year}" if d.year != now.year else "")


def day_label(s, now=None):
    """'2026-11-20' -> 'Nov 20' (another year: 'Nov 20 2025'); anything else stays as it is"""
    try:
        d = datetime.datetime.strptime(str(s)[:10], "%Y-%m-%d")
    except ValueError:
        return str(s)
    now = now or datetime.datetime.now()
    return f"{MONTHS[d.month - 1]} {d.day}" + (f" {d.year}" if d.year != now.year else "")


def short_when(d, now=None):
    """'today 11:59', 'yesterday 04:07', 'Dec 9 11:59'"""
    return f"{day_text(d, now)} {d:%H:%M}"


def _rel_beside(d, nd, future):
    """the relative words shown beside a time already shown in full: none for a past time ahead of the clock"""
    r = rel_time(d, nd, future)
    return "" if nd and r == short_when(d, nd) else r


def when_rel_html(when, now, future=False):
    """A15: a time in the jobs table's style on one line: "yesterday 21:21 · 4 h ago" (the full date on hover)"""
    d = local_dt(when)
    if not d:
        return _e(str(when or "")[:16].replace("T", " "))
    nd = local_dt(now) if not isinstance(now, datetime.datetime) else now
    r = _rel_beside(d, nd, future)
    return (f"<time title='{d:%Y-%m-%d %H:%M}'>{_e(short_when(d, nd))}</time>"
            + (f" · {_e(r)}" if r else ""))


def sort_at(when):
    """a time cell's data-sort attribute (' data-sort=<epoch seconds>'), so a sort in the page (quick-table.mjs) orders
    "12 min ago" and "5 days ago" by the time itself, not the leading number; '' when the time is unknown"""
    d = local_dt(when) if not isinstance(when, datetime.datetime) else when
    try:
        return f" data-sort={int(d.timestamp())}" if d else ""
    except (OverflowError, OSError, ValueError):
        return ""


def when_cell(when, now, future=False):
    """a short local time with its relative time under it. future: a next run (may be ahead of the clock)"""
    if not when:
        return "<span class=mut>-</span>"
    d = local_dt(when)
    if not d:
        r = rel_time(when, now, future)
        return f"<span class=when>{_when(when, future)}</span>" + (f"<div class=mut>{_e(r)}</div>" if r else "")
    # short in the table (the full date on hover), never broken across two lines
    nd = local_dt(now) if not isinstance(now, datetime.datetime) else now
    r = _rel_beside(d, nd, future)
    return (f"<span class=when title='{d:%Y-%m-%d %H:%M}'>{_e(short_when(d, nd))}</span>" +
            (f"<div class=mut>{_e(r)}</div>" if r else ""))


# a report job that exits 0 but whose summary counts things to look at is Findings too, as
# the jobs that exit 1 for it are. job: (the count in its summary line, where they are)
REPORT_COUNT_RX = {
    "audit": (re.compile(r"^AUDIT: ([1-9]\d*) mis-scored"), "/mismatches"),
    "import-check": (re.compile(r"^IMPORT CHECK: ([1-9]\d*) "), "/fix?area=import"),
    "queue-clean": (re.compile(r"^QUEUE CLEAN: .*?\b([1-9]\d*) (?:flagged|need you\b|download\(s\) would be removed)"),
                    "/queue"),
    "hdr-audit": (re.compile(r"^HDR AUDIT: ([1-9]\d*) "), "/fix?area=hdr"),
    "group-audit": (re.compile(r"^GROUP AUDIT: ([1-9]\d*) "), "/fix?area=group"),
    "search-report": (re.compile(r"^SEARCH REPORT: .*?\b([1-9]\d*) to give up on"), "/fix?area=search"),
    "scorecard": (re.compile(r"^SCORECARD: .*?\b([1-9]\d*) (?:LQ candidate|flagged Prowlarr)"), "/indexers"),
    # the Apps check's counts ("0 danger, 22 warning(s), 1 health error(s) on ..."): any of them is something to look at
    "fleet": (re.compile(r"^FLEET: .*?\b([1-9]\d*) (?:danger\b|warning(?:\(s\)|s)?\b|health error)"), "/apps"),
    "upgrade-report": (re.compile(r"^UPGRADE REPORT: ([1-9]\d*) titles?(?:\(s\))? looping"), "/fix?area=loops"),
    "load-report": (re.compile(r"^LOAD REPORT: .*?\b([1-9]\d*) idle librar"), "/indexers#rss-load"),
    "blocklist-report": (re.compile(r"^BLOCKLIST REPORT: .*?\b([1-9]\d*) good-tier stall"), "/queue#q-blrep"),
    "removal-regret": (re.compile(r"^REMOVAL REGRET: ([1-9]\d*) of "), "/queue#q-regret"),
}


def report_findings(name, summary):
    """the page a report job's findings are on when its summary counts something to look at, else None"""
    rx = REPORT_COUNT_RX.get(name)
    return rx[1] if rx and rx[0].search(str(summary or "")) else None


def findings_areas(name):
    """the To fix areas a report job's findings are rows of (none: they are only on a page of their own)"""
    if name in FIX_SOURCES:
        return tuple(FIX_SOURCES[name])
    if name == "trash-watch":
        return ("trash",)
    m = re.match(r"/fix\?area=([a-z0-9-]+)\Z", FINDINGS_LINK.get(name) or "")
    return (m.group(1),) if m else ()


def queue_found_n(summary):
    """how many downloads queue-clean's summary line reports as something to look at: the ones it flagged, or the ones it
    would remove and the ones that need you"""
    s = str(summary or "")
    m = re.search(r"\b(\d+) flagged", s)
    return int(m.group(1)) if m else sum(int(x) for x in re.findall(
        r"\b(\d+) (?:download\(s\) would be removed|need you\b)", s))


def findings_counted(name, j, tally, apps=0, indexers=0):
    """1.1.3 (OPS-6): where a report job's findings are already counted, so Status and Tasks don't count them a second
    time: "fix" (rows on To fix, in its Problems or its lists to decide), "settled" (To fix has its rows, every one
    hidden, staged or filed), "apps" (Apps' number) or "indexers" (Indexers' number); None when no other number holds
    them. tally: fix_area_tally of every area ({} when To fix couldn't be read: then nothing is "counted")"""
    summ = str((j or {}).get("summary") or "")
    if name == "fleet":
        return "apps" if _int(apps) or _int(indexers) else None
    if name == "queue-clean" and queue_found_n(summ) > sum(_int(((tally or {}).get(a) or {}).get("rows"))
                                                            for a in findings_areas(name)):
        return None                                  # some of what it reports is on Queue alone
    if name == "scorecard" and re.search(r"\b[1-9]\d* flagged Prowlarr", summ):
        if not _int(indexers):
            return None
        if not re.search(r"\b[1-9]\d* LQ candidate", summ):
            return "indexers"
    rows = [(tally or {}).get(a) or {} for a in findings_areas(name)]
    if any(_int(r.get("todo")) for r in rows):
        return "fix"
    return "settled" if any(_int(r.get("rows")) for r in rows) else None


def needs_setup(j):
    """a job that stopped (exit 2) because a setting it needs isn't there yet: not a failure, a step to do. A media
    server's job that found no library picked on its card (it exits 0 having saved nothing) is one too"""
    j = j or {}
    summ = str(j.get("summary") or "")
    return (j.get("rc") == 2 and bool(_NEEDS_PATH_MAP_RX.match(summ))) or \
        (j.get("rc") in (0, 2) and bool(_NEEDS_SECTIONS_RX.match(summ)))


def findings_href(name, summary=None, counts=None):
    """where a report job's findings are: the first of its To fix areas that has rows (counts: To fix's {area: n},
    when known), else its own page"""
    areas = FIX_SOURCES.get(name) or ()
    # To fix's counts first: a report's own count names a fixed area that may be empty (its rows in another one),
    # and the pill goes where Tasks' "N rows on To fix" link goes
    if counts is not None and areas:
        have = [a for a in areas if _int(counts.get(a))]
        if have:
            return f"/fix?area={have[0]}"
    link = report_findings(name, summary)
    if link:
        return link
    return FINDINGS_LINK.get(name) or (f"/fix?area={areas[0]}" if areas else "/fix")


# drift_stale() is true after an Apply's passing config check and after any config change (a Settings save too):
# the words name both
OOD_WORDS = {"update": "from before the update", "apply": "from before the last Apply",
             "settings": "a setting changed after it ran (a key, a folder or the config)"}
OLD_RESULT_WORDS = {"update": "from before the update", "apply": "from before the last Apply or settings change"}
OLD_RESULT_WHY = {"update": "Another version or build of Optimizearr made it, with other rules: its findings may not hold any "
                            "more.",
                  "apply": "It ran before the last Apply, a passing config check or a settings change. Changes says "
                           "what Radarr and Sonarr hold now."}


def old_result_kind(name, j):
    """'apply' for Edits in Radarr or Sonarr' result from before the last Apply (or a config check that passed since; the
    job view's "stale"), 'update' for a result an older version made, else None"""
    if name == "drift" and j.get("stale"):
        return "apply"
    return "update" if j.get("old") else None


def job_pill(name, j, counts=None):
    """-> (kind, pill html). kind: running, queued, failed, findings, old (findings from before the update or the last
    Apply: gray, not current), ok, held, setup, fixed (a needs-setup run whose setting was saved since), never.
    counts: To fix's {area: n}, so a Findings pill opens an area that has rows"""
    if j.get("running"):
        return "running", "<span class='pill p-run'>running</span>"
    if j.get("queued"):
        return "queued", "<span class='pill p-run'>queued</span>"
    if j.get("waits_setup"):
        return "presetup", ("<span class='pill p-mut' title='It starts once the setup wizard is saved'>waits for setup"
                            "</span>")
    rc = j.get("rc")
    if rc is None:
        return "never", "<span class='pill p-mut'>not run yet</span>"
    if str(j.get("summary") or "").startswith("HELD"):
        return "held", "<span class='pill p-find'>held</span>"
    kind, pill = _job_pill(name, j, rc, counts)
    old = old_result_kind(name, j)
    if kind == "findings" and old:
        # short and amber (V15): the full words are on hover and in the line under it (old_result_html)
        return "old", (f"<span class='pill p-warn nw' title='Not current: {_e(OLD_RESULT_WORDS[old])}. It runs again "
                       "on its own, or Check again now'>out of date</span>")
    if kind == "findings" and j.get("counted"):
        # 1.1.3 (OPS-6): it worked, and another number already counts what it found (Service.mark_counted)
        href = {"apps": "/apps", "indexers": "/indexers"}.get(j["counted"]) or findings_href(name, j.get("summary"), counts)
        return "counted", (f"<a class='pill p-mut' href='{_e(href)}' title='{_e(COUNTED_WHY[j['counted']])}'>done</a>")
    return kind, pill


COUNTED_WHY = {"fix": "What it found is on To fix, and counted there",
               "settled": "Nothing left to do: every row it added to To fix is hidden, staged or filed",
               "apps": "What it found is on Apps, and counted there",
               "indexers": "What it found is on Indexers, and counted there"}


# a report job that found its app's block missing exits 0 with a JSON example: "usenet-audit needs a sab block: {…}"
_NEEDS_BLOCK_RX = re.compile(r"^[\w-]{1,40} needs an? (sab|nzbget|seerr|tautulli|bazarr|plex|jellyfin|emby|qbit) block\b")
BLOCK_APP_WORDS = {"sab": "SABnzbd or NZBGet", "nzbget": "SABnzbd or NZBGet", "seerr": "Seerr", "tautulli": "Tautulli",
                   "bazarr": "Bazarr", "plex": "Plex", "jellyfin": "Jellyfin or Emby", "emby": "Jellyfin or Emby",
                   "qbit": "a torrent client"}


# a media server check that ran and found no server library covering any library's folders (arrtool's
# NOTHING_COMPARED): it checked nothing, so never a green OK (1.F8)
_NOTHING_COMPARED_RX = re.compile(r"^(?:PLEX|MEDIA) CHECK: nothing compared\b")
NOTHING_COMPARED_PILL = ("<span class='pill p-mut' title='It ran, but no media server library covers your libraries&#x27; "
                         "folders, so it checked nothing'>nothing compared</span>")


# a job's Findings pill: amber like Status' Tasks tile for the same state (review 3, C17; it was the blue note pill)
FINDINGS_PILL = "pill p-warn"


def _job_pill(name, j, rc, counts=None):
    if rc == 0 and _NOTHING_COMPARED_RX.match(str(j.get("summary") or "")):
        return "unchecked", NOTHING_COMPARED_PILL
    mb = _NEEDS_BLOCK_RX.match(str(j.get("summary") or "")) if rc == 0 else None
    if mb:
        # it ran before its app was set up: gray, never a green OK over a config example (1.F57)
        return "waiting", waiting_pill("waiting for " + BLOCK_APP_WORDS[mb.group(1)])
    if needs_setup(j):
        if j.get("setup_fixed"):
            return "fixed", ("<span class='pill p-mut' title='The setting it asked for was saved since: it runs again "
                             "on its next turn'>probably fixed</span>")
        return "setup", "<span class='pill p-find' title='A setting is missing: the row says which'>needs setup</span>"
    if rc == 0:
        link = report_findings(name, j.get("summary"))
        if link:
            # review 3 (C17): amber, as Status' Tasks tile and Apps' "N to look at" say it (FINDINGS_PILL)
            return "findings", f"<a class='{FINDINGS_PILL}' href='{_e(findings_href(name, j.get('summary'), counts))}'>Findings</a>"
        if name == "verify" and verify_lossless_said(j.get("summary")):
            said = " ".join(x for x in (verify_lossless_said(j["summary"]), verify_keep_said(j["summary"]), verify_empty_said(j["summary"])) if x)
            return "ok", (f"<a class='pill p-warn' href='/changes#plan' title='{_e(said)}'>{lossless_waits(j['summary'])}</a>")
        if name == "verify" and verify_keep_said(j.get("summary")):
            said = " ".join(x for x in (verify_keep_said(j["summary"]), verify_empty_said(j["summary"])) if x)
            return "ok", f"<a class='pill p-warn' href='/changes#plan' title='{_e(said)}'>Keep: a move is held</a>"
        if name == "verify" and verify_empty(j.get("summary")):
            # 1.1.6: it passed, but a library with nothing in it couldn't be checked: amber, never a plain green OK
            return "ok", (f"<span class='pill p-warn' title='{_e(verify_empty_said(j['summary']))}'>"
                          f"{plural(len(verify_empty(j['summary'])), 'empty library', 'empty libraries')}</span>")
        return "ok", "<span class='pill p-ok'>OK</span>"
    if rc == 1 and setup_waiting(j.get("summary")):
        # 1.1.3: nothing failed: the first Apply isn't finished (its part 2, or all of it)
        sw = setup_waiting(j.get("summary"))
        if sw == "update":                # 1.1.6: this version's own changes: amber, and nothing failed
            return "findings", (f"<a class='pill p-find' href='/changes' title='{_e(setup_waiting_said(j.get('summary')))}'>"
                                "changes to apply</a>")
        w = {"part2": "part 1 of 2 done", "none": "not needed"}.get(sw, "waits for Apply")
        return "waiting", (f"<span class='pill p-mut' title='{_e(setup_waiting_said(j.get('summary')))}'>{w}</span>")
    fails = _int(j.get("fails"))
    # rc 1 with the job's own headline is "found something" whatever "fails" holds (1.0.1 stored some as failures);
    # never "exit code 1" under Findings. Without it, rc 1 is a failure: a tool that can't start, or a crash before
    # the report, isn't findings
    if rc == 1 and job_found_something(name, j):
        return "findings", (f"<a class='{FINDINGS_PILL}' href='{_e(findings_href(name, j.get('summary'), counts))}'>"
                            "Findings</a>")
    what = "timed out" if rc == 124 else ("stopped" if rc == 1 and name == "queue-clean" and not fails
                                          else "failed")
    times = f" {fails} times in a row" if fails > 1 else ""
    # the exit code is for a bug report, not for reading: it is the hover text, after a plain sentence
    tip = ("It ran out of time and was stopped" if rc == 124 else "The job stopped with an error") + \
        f" (exit code {_int(rc)}); its log has the details"
    return "failed", f"<span class='pill p-bad' title='{_e(tip)}'>{_e(what)}{times}</span>"


JOB_RANK = {"failed": 0, "running": 1, "queued": 1, "held": 2, "setup": 2, "findings": 3, "old": 3, "fixed": 3,
            "waiting": 4, "ok": 4, "counted": 4, "unchecked": 4, "never": 5, "presetup": 5}


def run_now_cell(n, j, back=None, label="Run now", cls=""):
    if not j.get("run_now") or j.get("running") or j.get("queued"):
        return ""
    if n in RUN_NOW_LOGIN and not PAGE_AUTH_FN():
        return f"<button class=q disabled title='{_e(NOPASS_RUN[n])}'>{_e(label)}</button>"
    wait = _int(j.get("run_now_wait"))
    if wait > 0:
        return run_now_wait_html(wait, label)
    # 1.0.8 (F1): Run now and Check again are quiet buttons (text, no fill): never the loudest thing in their row
    cls = " ".join(dict.fromkeys((cls or "").split() + ["q"]))
    return post_form("/jobs/run", dict({"job": n}, **({"back": back} if back else {})), label, cls,
                     aria=f"{label}: {job_label(n)[0]}")     # named after its job


def run_now_wait_html(wait, label="Run now"):
    """a Run now pressed in the last RUN_NOW_EVERY seconds: a disabled button that says when it is ready, and why in
    words beside it (not only in its hover text)"""
    mins = max(1, -(-_int(wait) // 60))
    why = f"Once every {plural(RUN_NOW_EVERY // 60, 'minute')} per job."
    return (f"<button disabled title='{_e(why)}'>{_e(label)}</button>"
            f"<span class='mut rnwait'>Ready in {mins} min.</span><span class='mut rnwait'>{_e(why)}</span>")


JOB_RUNS_KEPT = 7                   # runs a job keeps for Tasks' history dots (in the jobs state: bounded)
NIGHTS_KEPT = 2                     # the night Last night shows, and the one that starts at 20:00 while it still does
NIGHT_FAILED_KEPT = 24              # failed runs kept one by one a night (newest); the rest are only counted
RUN_DOT_WORDS = {"ok": "worked", "findings": "found something", "failed": "failed", "setup": "needs setup"}


def night_of(at):
    """the night a run belongs to, as the date its evening is on (overnight_window's hours: 20:00 to 08:00), or None for
    a run by day"""
    t = local_dt(at)
    if t is None:
        return None
    if t.hour >= OVERNIGHT_FROM:
        return t.date().isoformat()
    return (t.date() - datetime.timedelta(days=1)).isoformat() \
        if t.time() <= datetime.time(OVERNIGHT_TO) else None


def _night_count(rec, run):
    kind = run.get("kind") if run.get("kind") in RUN_DOT_WORDS else "ok"
    n = rec["n"].get(kind) or [0, None]
    rec["n"][kind] = [_int(n[0]) + 1, str(run["at"])]
    if kind == "failed":
        why = {"why": run["why"][:RUN_WHY_MAX]} if isinstance(run.get("why"), str) and run["why"] else {}
        rec["failed"] = (rec["failed"] + [dict({"at": str(run["at"]), "rc": run.get("rc")}, **why)])[-NIGHT_FAILED_KEPT:]


def run_why_words(n, r, libs=()):
    """why a failed run failed, in the words Tasks uses; "" for one that kept no reason (from before 1.2.7). libs: the
    config's library names: one its reason names is said instead of "It" (169e, 1.3.0)"""
    why = str(r.get("why") or "") if isinstance(r, dict) else ""
    ew = last_run_words(n, {"summary": why, "rc": r.get("rc")}) if why else None
    if ew and ew.kind == "unknown":                     # no words for it: the reason itself, which was redacted when it was kept
        return re.sub(r"^\s*(?:STOP:\s*)+", "", why)[:RUN_WHY_MAX] or ew.said
    if ew and ew.kind in ERROR_WORDS and ew.head.startswith("It "):
        text = re.sub(r"https?://\S+", "", why)                # a host's name in an address isn't a library
        named = [str(x) for x in libs or () if _lib_named(x, text)]
        if named:
            more = "" if len(named) == 1 else f" (and {named[1] if len(named) == 2 else f'{len(named) - 1} more'})"
            return f"{named[0]}{more} {ew.said[3:]}"[:RUN_WHY_MAX]
    return ew.said[:RUN_WHY_MAX] if ew else ""


def night_ok(rec):
    """rec is a night's record as night_add writes it (the state file may hold anything)"""
    return isinstance(rec, dict) and isinstance(rec.get("n"), dict) and isinstance(rec.get("failed"), list) and all(
        isinstance(v, list) and len(v) == 2 for v in rec["n"].values()) and all(
        isinstance(r, dict) for r in rec["failed"])


def night_add(nights, run, before=()):
    """1.1.3 (STATUS-2): a job's nights with this run added. The dots keep JOB_RUNS_KEPT runs, which a job that runs every
    15 minutes fills in under two hours, so Last night has its own small record: {night: {"n": {kind: [how many, the
    last one's time]}, "failed": [{"at", "rc"}]}}, the last NIGHTS_KEPT nights, every failure by itself up to
    NIGHT_FAILED_KEPT. before: the runs kept so far, counted in when the night has no record yet"""
    out = {k: json.loads(json.dumps(v)) for k, v in nights.items() if night_ok(v)} if isinstance(nights, dict) else {}
    key = night_of(run.get("at"))
    if key:
        if key not in out:
            out[key] = {"n": {}, "failed": []}
            for r in before or ():
                if night_of(r.get("at")) == key:
                    _night_count(out[key], r)
        _night_count(out[key], run)
    return {k: out[k] for k in sorted(out)[-NIGHTS_KEPT:]}


def run_anchor(at):
    """a log's anchor for the run that started at `at` (its ===== line): run-YYYYMMDD-HHMM"""
    t = local_dt(at)
    return f"run-{t:%Y%m%d-%H%M}" if t else ""


def shown_run_anchor(at, shown=None):
    """run_anchor, only when the job's log page has that run now (shown: its log_shown_anchors; None: not checked), else
    "". The run's ===== line is written a moment after its start time: it may carry the next minute"""
    a, t = run_anchor(at), local_dt(at)
    if not a or shown is None or a in shown:
        return a
    nxt = run_anchor((t + datetime.timedelta(minutes=1)).isoformat(timespec="seconds"))
    return nxt if nxt in shown else ""


def run_dots(name, j, shown=None):
    """the last runs of a job as dots, oldest first, each a link to that run in the job's log. shown: the run anchors
    the job's log page shows now (log_shown_anchors); a run no longer in them is a plain dot that says so, not a link
    to a place that isn't there. None: every dot links"""
    runs = [r for r in (j.get("runs") or []) if isinstance(r, dict) and local_dt(r.get("at"))][-JOB_RUNS_KEPT:]
    if not runs:
        return ""
    out = []
    for r in runs:
        kind = r.get("kind") if r.get("kind") in RUN_DOT_WORDS else "ok"
        t = local_dt(r["at"])
        tip = f"{RUN_DOT_WORDS[kind]} {t.day} {t:%b %H:%M}" + (f" (exit code {r.get('rc')})" if kind == "failed" else "")
        anchor = shown_run_anchor(r["at"], shown)
        if not anchor:
            tip += " · not in the lines the log page shows"
            out.append(f"<span class='rdot gone rd-{kind}' title='{_e(tip)}' role=img aria-label='{_e(tip)}'></span>")
            continue
        out.append(f"<a class='rdot rd-{kind}' title='{_e(tip)}' aria-label='{_e(tip)}' "
                   f"href='{_e(page_url('/system/logs', job=name))}#{anchor}'></a>")
    # live review 2026-12-21 (system-11): the row of dots says what it is as a whole too
    what = ", ".join(RUN_DOT_WORDS[r.get("kind") if r.get("kind") in RUN_DOT_WORDS else "ok"] for r in runs)
    lab = f"Last {plural(len(runs), 'run')}, oldest first: {what}"
    return f"<span class=rdots role=group title='{_e(lab)}' aria-label='{_e(lab)}'>" + "".join(out) + "</span>"


# a job that reads one app: it does nothing until one of these config blocks is set up (Settings → Integrations)
JOB_NEEDS = {
    "plex-check": ("plex",), "plex-snapshot": ("plex",), "plex-addedat": ("plex",),
    "sub-audit": ("bazarr",), "requests-audit": ("seerr",), "usenet-audit": ("sab", "nzbget"),
    "media-check": ("jellyfin", "emby"), "media-snapshot": ("jellyfin", "emby"), "media-addedat": ("jellyfin", "emby"),
    "torrent-audit": ("qbit", "transmission", "deluge", "rtorrent"),
    # the torrent jobs: any client whose writes can do that job (arrtool.TORRENT_CAN)
    "mover-pause": ("qbit", "transmission", "deluge", "rtorrent"), "qbit-tag": ("qbit", "transmission"),
    "qbit-signals": ("qbit", "transmission"),
    "qbit-category": ("qbit", "deluge", "rtorrent"), "space-pause": ("qbit", "transmission", "deluge", "rtorrent"),
}
JOB_NEEDS_APPS = frozenset(a for v in JOB_NEEDS.values() for a in v)
# K3: jobs that read an app's key when it is set up but don't need it (so not in JOB_NEEDS, which the Schedule's
# "waiting for …" reads): a run of one that finished cleanly shows the key works on Settings → Keys
KEY_READ_JOBS = {"watch-audit": ("tautulli",)}
# the download clients the Apps check reads with their own key or login (its download_clients rows)
KEY_DL_KINDS = ("qbit", "transmission", "deluge", "rtorrent", "sab", "nzbget")


def library_checked(jobs):
    """has anything read the library yet? The audit, the Apps check or the config check finished at least once,
    whether it is on or off now. A job that is only queued or running (a first Run now) doesn't count"""
    return any(isinstance(jobs.get(n), dict) and jobs[n].get("rc") is not None for n in ("audit", "fleet", "verify"))


def job_missing_app(n, configured):
    """the app a job needs and the config lacks (its Integrations card name), else None. configured=None: unknown,
    say nothing"""
    need = JOB_NEEDS.get(n)
    if not need or configured is None or any(a in configured for a in need):
        return None
    return need[0]


def torrent_act_client(rows, many):
    """a torrent button's server (several qBittorrents): {"client": id} when every row is in the same one, so the
    press names it and arrtool refuses a torrent found in another; {} otherwise (arrtool finds each by its hash)"""
    ids = {str(r.get("client") or "qbit") for r in rows if isinstance(r, dict)}
    return {"client": ids.pop()} if many and len(ids) == 1 else {}


def usenet_resume_acts(cfg, blk, client):
    """a paused finding's Resume button, naming its server (the finding's "client") when the config has several; None
    when that server isn't in the config any more (or, with several, the finding names none)"""
    confs = [x for x in arrtool.block_confs(cfg, blk) if x.get("url")]
    title = arrtool.MANY_LABEL[blk]
    do = "sab-resume" if blk == "sab" else "nzbget-resume"
    if len(confs) == 1 and client in (None, "", confs[0]["name"]):
        return [{"do": do, "label": f"Resume {title}", "pri": True}]
    hit = next((x for x in confs if x["name"] == client), None) if isinstance(client, str) else None
    if hit is None:
        return None
    return [{"do": do, "client": hit["name"], "label": f"Resume {title} ({hit['name']})", "pri": True}]


def need_app_title(app, torrent_any=False):
    """the app a job needs, as words: Bazarr, SABnzbd or NZBGet, Jellyfin or Emby, a torrent client"""
    title = INTEGRATION_EDITORS.get(app, (app,))[0]
    if app in ("sab", "nzbget"):
        title = "SABnzbd or NZBGet"
    elif app == "qbit" and isinstance(torrent_any, tuple) and 1 < len(torrent_any) < 4:
        title = " or ".join(arrtool.DL_CLIENT_LABELS[k] for k in torrent_any)
    elif app == "qbit" and torrent_any:
        title = "a torrent client"
    elif app in ("jellyfin", "emby"):
        title = "Jellyfin or Emby"
    return title


def needs_app_html(app, torrent_any=False):
    """'needs Bazarr: set it up →', a link to that app's Integrations card"""
    title = need_app_title(app, torrent_any)
    return (f"<span class=mut>needs {_e(title)}:</span> "
            f"<a class=nw href='/settings?tab=integrations&amp;open={_e(app)}#int-{_e(app)}'>set it up →</a>")


JOB_RESULT_SHORT = 90         # a Result cell longer than this folds its parts under one short line


_APPS_ROWS_RX = re.compile(r"\b(?:its row|their rows) on Apps\b")


def job_result_html(summary):
    """a job's Result cell: its one-line report, or when that is a long run-on list ("binhex-radarr: 48 differences
    from desired state; binhex-radarr-disney: 49 …"), one short line (the first part and how many more) with every
    part on its own line in a fold"""
    # review 5: the list is split on arrtool's "; " before it reads as sentences (a long list folds as "· N more")
    t = summary_text(summary, semis=False)
    if setup_waiting(summary) == "update":
        return f"<div class=mut>{_e(t)}</div>"            # R4-6: two short sentences, the second is what to do: never cut
    # code review 2 (4): the one top-level split (split_top_semis): a "; " in brackets is one result's own words
    if len(t) <= JOB_RESULT_SHORT or len(split_top_semis(t)) < 2:
        t = _semi_sentences(t)
    if len(t) <= JOB_RESULT_SHORT:
        # the Apps check's "their rows on Apps say why": a link to those rows
        h = _APPS_ROWS_RX.sub(lambda m: f"<a href='/apps#unreachable'>{m.group(0)}</a>", _e(t), count=1)
        return f"<div class=mut>{h}</div>" if t else ""
    head, sep, rest = t.partition(": ") if re.match(r"[^;:]{1,40}: [^;]*;", t) and \
        not re.match(r"[\w.-]+: \d", t) else ("", "", t)
    parts = split_top_semis(rest)
    if len(parts) < 2:
        # 1.0.10 (36): "2 duplicates, 866 titles also kept in 4K (expected), 1 untracked file, …. Read-only: …": one
        # count a line, then each sentence after it on its own line, never one paragraph
        lines = []
        for i, s_ in enumerate(x for x in re.split(r"(?<=\.)\s+(?=[A-Za-z0-9])", t) if x.strip()):
            items = split_top_commas(s_.rstrip(".")) if i == 0 else []
            lines += items if len(items) >= 3 and all(0 < len(x) <= 60 for x in items) else [s_]
        return (f"<details class=jres><summary class=mut>{_e(t[:JOB_RESULT_SHORT - 10].rstrip())}…</summary>"
                + (f"<div class=mut>{_e(t)}</div>" if len(lines) < 2 else
                   "<ul class='mut jlines'>" + "".join(f"<li>{_e(x)}</li>" for x in lines) + "</ul>") + "</details>")
    first = parts[0] if len(parts[0]) <= JOB_RESULT_SHORT - 20 else parts[0][:JOB_RESULT_SHORT - 21].rstrip() + "…"
    return (f"<details class=jres><summary class=mut>{_e(head + sep)}{_e(first)} <span class=nw>· {len(parts) - 1} more"
            "</span></summary><ul class='mut jlines'>" + "".join(f"<li>{_e(x)}</li>" for x in parts) + "</ul></details>")


def fixed_since_words(j):
    """what changed since a failed or needs-setup run that probably fixes it (the setting it asked for was saved, a
    key tested OK), as the lead of its row, else "" """
    j = j if isinstance(j, dict) else {}
    if j.get("setup_fixed"):
        return ("Libraries picked since that run" if _NEEDS_SECTIONS_RX.match(str(j.get("summary") or ""))
                else "Folders saved since that run")
    if j.get("key_fixed"):
        return "A key was saved and tested since that run"
    return ""


def job_failed_html(name, j):
    """a failed job's Result cell on Tasks: its error in plain words with the fix links (error_words, as Status says
    it), then the exact error with the exit code, which a phone can't read from the pill's hover text. When the
    config fixed it since (fixed_since_words), that comes first in plain words and the old error is folded"""
    body = _job_failed_html(name, j)
    fixed = fixed_since_words(j)
    if not fixed:
        return body
    nxt = j.get("next")
    when = f"it runs again {when_text(nxt, future=True)}" if nxt else "it runs again on its next turn"
    return (f"<div class=mut><b>{_e(fixed)}:</b> {when}.</div>"
            f"<details class=hfold><summary class=mut>What that run said</summary>{body}</details>")


def _job_failed_html(name, j):
    # the config check's "VERIFY FAILED - the sweep is locked." in words, as Status says it (verify_reason)
    ew = problem_words("verify failed", j.get("summary")) if name == "verify" and (j or {}).get("summary") else \
        last_run_words(name, j)
    if name == "verify" and (j or {}).get("summary") and not ew.detail:
        ew = ew._replace(detail=str(j["summary"])[:ERR_DETAIL_MAX])
    fold = job_timeout_fold(name, j)
    if fold.startswith("<p"):
        # S9: the fold under it says where the time limit is set, with the link and a larger one to try: said once
        ew = ew._replace(head=ew.head.replace(TIMED_OUT_LIMIT_WORDS, ""), tail=ew.tail.replace(
            TIMED_OUT_LIMIT_WORDS, ""))
    if ew.head.startswith(("it ", "something ")):
        ew = ew._replace(head=ew.head[0].upper() + ew.head[1:])
    rc = (j or {}).get("rc")
    if ew.kind != "exit" and rc is not None:
        ew = ew._replace(detail=f"{ew.detail} · exit code {_int(rc)}" if ew.detail else f"exit code {_int(rc)}")
    if ew.fix:
        if "/system/logs" not in ew.fix and _JOB_ID_RX.match(str(name)):
            # "Its log has the error": the job's own log, linked
            ew = ew._replace(fix=_JOB_LOG_WORDS_RX.sub(
                lambda m: f"<a href='{_e(page_url('/system/logs', job=name))}'>{m.group(1)}</a>", ew.fix, count=1))
        return f"<div class=jerr>{error_html(ew)}</div>" + fold
    # a sentence with no fix links of its own: the pages and buttons it names become links (job_words_html)
    return (f"<div class=jerr><span class=errp>{job_words_html(ew.said, name)}</span>{error_detail_html(ew.detail)}"
            f"</div>" + fold)


# a job's own sentence on Tasks: each place it names, a link (fixed addresses only; the job's log from its checked id)
_JOB_WORD_LINKS = (
    (re.compile(r"\b(?:[Ff]ix it on|on) (Status)\b"), "/"),
    (re.compile(r"\b(Look at Queue)\b"), "/queue"),
    (re.compile(r"\b(Check for edits)\b"), "/system/tasks#job-drift"),
    (re.compile(r"\b(support bundle)\b"), SUPPORT_HREF),
)
_JOB_LOG_WORDS_RX = re.compile(r"\b([Ii]ts log)\b")
_JOB_ID_RX = re.compile(r"^[a-z0-9-]{1,40}\Z")


def job_words_html(text, job=None):
    """a job's plain sentence (text) as html: escaped, each Settings place it names a link (settings_links_html),
    Status, Queue, Check for edits and the support bundle linked, and "its log" a link to the job's own log"""
    h = str(settings_links_html(text))
    for rx, href in _JOB_WORD_LINKS:
        h = rx.sub(lambda m: m.group(0).replace(m.group(1), f"<a href='{_e(href)}'>{m.group(1)}</a>", 1), h, count=1)
    if job and _JOB_ID_RX.match(str(job)):
        h = _JOB_LOG_WORDS_RX.sub(lambda m: f"<a href='{_e(page_url('/system/logs', job=job))}'>{m.group(1)}</a>", h,
                                  count=1)
    return Html(h)


_JOB_TIMED_OUT_RX = re.compile(r"TIMED OUT:|took longer than \d+ minutes and was stopped")
# the limit a timed-out job hit, as its summary says it (arrtool's line or the page's words)
_JOB_LIMIT_RX = re.compile(r"ran past its (\d+(?:\.\d+)?)-minute limit|took longer than (\d+(?:\.\d+)?) minutes")


def job_timeout_limit(name, j):
    """the time limit, in minutes, a job that ran out of time hit: from its summary, else the built-in one"""
    m = _JOB_LIMIT_RX.search(str((j or {}).get("summary") or ""))
    try:
        n = float(m.group(1) or m.group(2)) if m else 0.0
    except ValueError:
        n = 0.0
    return n if n > 0 else float(JOB_TIMEOUT_MIN.get(name, JOB_TIMEOUT_DEFAULT))


def job_timeout_fold(name, j):
    """under a job that ran out of time: where its limit is set (1.0.5: the job's Time limit field on Settings →
    Schedule, in its Change fold), with the limit it hit and a larger one to try"""
    j = j if isinstance(j, dict) else {}
    if not (j.get("rc") == 124 or _JOB_TIMED_OUT_RX.search(str(j.get("summary") or ""))) or \
            not _JOB_ID_RX.match(str(name)):
        return ""
    now_ = job_timeout_limit(name, j)
    more = int(-(-(now_ * 2) // 1))
    mins = f"{now_:g} minute" + ("" if now_ == 1 else "s")
    if not (schedule_job_known(name) and name != "sweep"):
        # a run the Schedule doesn't list (Apply, a page write): its limit is a config file key only
        return ("<details class=hmore><summary>Config file</summary><p class=mut>The time limit, in minutes, for "
                f"this job is set in the config file. It is {_e(mins)} now; for example, to double it:</p>"
                f"<pre>{_e(json.dumps({'service': {'jobs': {name: {'timeout_min': more}}}}))}</pre>"
                "<p class=mut>Put a larger number there: this job has no row on Settings → Schedule.</p></details>")
    more = min(JOB_LIMIT_MAX, more)
    return (f"<p class=mut>The time limit for this job is {_e(mins)} now. A large library may need more, for example "
            f"{more}: <a href='{_e(job_limit_url(name))}'>set its time limit on Settings → Schedule</a>.</p>")


def job_limit_url(name):
    """the job's Time limit field: its Schedule row with the Change fold open"""
    return schedule_url(name).split("#")[0] + (f"#limit-{name}" if schedule_job_known(name) else "")


VERIFY_CHANGED_PILL = ("<span class='pill p-find' title='It passed for the settings as they were then: the upgrade "
                       "search waits for the next check'>settings changed</span>")


def verify_changed_pill(j):
    """the pill on a passing check that is out of date, naming what changed (1.1.2, R03-01): "updated" for an update
    or rebuild of Optimizearr, "rank data changed", else "settings changed" (Service.verify_stale)"""
    parts = j.get("config_changed") if isinstance(j, dict) else None
    parts = tuple(parts) if isinstance(parts, (list, tuple)) else ()
    if parts and set(parts) <= {"unknown"}:
        # R2 S05-05: a stamp from before 1.1.2 can't say what changed: never "settings changed"
        return (f"<span class='pill p-find' title='{_e(sentence_start(VERIFY_UNKNOWN_WORDS))}: the upgrade search "
                "waits for the next check'>changed since</span>")
    if not parts or not set(parts) <= {"tool", "data", "moves"}:
        return VERIFY_CHANGED_PILL
    word = "Optimizearr updated" if "tool" in parts else "rank data changed"
    return (f"<span class='pill p-find' title='{_e(verify_changed_words(parts))}: the upgrade search waits for the "
            f"next check'>{_e(word)}</span>")


def verify_changed(n, j):
    """the config check's last run passed, but for settings that changed since (Service.verify_stale)"""
    return n == "verify" and isinstance(j, dict) and j.get("rc") == 0 and bool(j.get("config_changed")) and \
        not (j.get("running") or j.get("queued"))


# R2 S05-05: what changed since the config check passed when its stamp can't say (from before 1.1.2: "unknown")
VERIFY_UNKNOWN_WORDS = "changed since it passed (an update, the rank data or your settings)"


def verify_changed_html(n, j, back="/system/tasks"):
    """under such a check: what it means, with Check config again (a read-only Run now)"""
    if not verify_changed(n, j):
        return ""
    btn = run_now_cell(n, j, back, "Check config again", "small")
    # the pill above is the warning (amber); the words under it are a plain line
    cc = j.get("config_changed")
    cc = tuple(cc) if isinstance(cc, (list, tuple)) else ()
    what = ("something " + VERIFY_UNKNOWN_WORDS.replace(" it passed", "") if not cc or set(cc) <= {"unknown"} else
            "Optimizearr was updated or rebuilt since" if "tool" in cc and set(cc) <= {"tool", "data", "moves"} else
            "the rank data changed since" if set(cc) <= {"data", "moves"} else "the settings changed since")
    return (f"<div class='mut oldres'>Passed, but {_e(what)}, so the upgrade search waits for the next "
            f"check.</div><div class=oldres>{btn}</div>")


def sentence_start(t):
    """t with its first letter a capital (the rest kept: "from before the last Apply" -> "From before the last Apply")"""
    t = str(t or "")
    return t[:1].upper() + t[1:]


def ood_row_html(n, j, kind):
    """a row's Out of date badge and why (before the update, the last Apply, a settings change), for a job whose result
    isn't current but whose pill says something else (a green OK, a failure from a missing key); "" when it is current.
    A findings row shows it in its own pill (old_result_html)"""
    r = j.get("ood") if isinstance(j, dict) else ""
    if not r:
        return ""
    return (f"<div class='oodrow'><span class='pill p-warn nw' title='Its result is not current'>out of date</span>"
            f"<div class=mut>{_e(sentence_start(OOD_WORDS.get(r, r)))}.</div></div>")


def old_result_html(n, j, back="/system/tasks"):
    """the line under a result that isn't current: from before the update (an older version made it) or, for Edits
    in the arrs, from before the last Apply; with Check again (a read-only Run now) or when it runs again"""
    old = old_result_kind(n, j)
    if not old:
        return ""
    label = "Check for edits again" if n == "drift" else "Check again"
    btn = run_now_cell(n, j, back, label, "small")
    if not btn and j.get("next") and j.get("enabled"):
        btn = f"<span class=mut>runs again {when_text(j.get('next'), future=True)}</span>"
    why = OLD_RESULT_WHY[old]
    return f"<div class='mut oldres'>{_e(why)} {btn}</div>"      # the pill above says "from before …" already


# review5-crowding: a pill never wraps, and Tasks' Result column is about 170 px at 1280: the pill says the short
# words, the app is named on hover and in the row (its Result line or "needs X: set it up →")
WAITING_PILL_WORDS = "waiting for its app"


def waiting_pill(words):
    """the gray "waiting for its app" pill; words ("waiting for Jellyfin or Emby") on hover"""
    return (f"<span class='pill p-mut' title='{_e(str(words)[:1].upper() + str(words)[1:])}: set it up on Settings → "
            f"Integrations'>{_e(WAITING_PILL_WORDS)}</span>")


def waiting_app_words(n):
    """"waiting for SABnzbd or NZBGet": a job whose app isn't set up yet (JOB_NEEDS), in the words its card uses"""
    need = JOB_NEEDS.get(n) or ()
    if not need:
        return "waiting for its app"
    if need[0] in ("sab", "nzbget"):
        return "waiting for SABnzbd or NZBGet"
    if need[0] in ("jellyfin", "emby"):
        return "waiting for Jellyfin or Emby"
    if need[0] == "qbit" and len(need) > 1:
        return "waiting for a torrent client"
    return "waiting for " + INTEGRATION_EDITORS.get(need[0], (need[0],))[0]


TASKS_SORT_RX = re.compile(r"(?:job|result|last|took|next)\Z")
TASKS_SHOW_RX = re.compile(r"(?:findings|failed|ood|overdue|missed|writers|off|all)\Z")
TASKS_DIR_RX = re.compile(r"(?:asc|desc)\Z")
# 1.1.2 (F1-08): with no show=, Tasks opens on what needs a look (failed, needs a setting, findings, out of date,
# running or queued); the jobs on with nothing to look at fold to one line under it, the off ones to another. All is
# a chip (show=all: every job flat, as before)
TASKS_SHOW_WORDS = (("", "Needs a look"), ("all", "All"), ("findings", "Findings"),
                    ("failed", "Failed or needs a setting"), ("ood", "Out of date"),
                    ("overdue", "Overdue: missed a run"),
                    ("missed", "Missed for over 48 hours"),             # what Status counts, shown from its link only
                    ("writers", "Writers: they change things"), ("off", "Off"))
TASKS_NEEDS_KINDS = ("failed", "setup", "findings", "running", "queued", "fixed", "old")


def tasks_needs_look(x):
    """a job row (rank, index, name, job, kind, pill) Tasks' default view lists: it failed, needs a setting, found
    something, is out of date, or runs now"""
    return x[4] in TASKS_NEEDS_KINDS or bool(x[3].get("ood"))
# the writers filter says what the section and Schedule say (SCHEDULE_WRITERS_GROUP; review 3, C17: one form)


def tasks_view(q):
    """Tasks' query -> (sort, dir, show), each checked against its fixed list; anything else is left out (the default
    order and every job). dir is only kept with a sort"""
    q = q if isinstance(q, dict) else {}

    def one(k, rx):
        v = q.get(k)
        return v if isinstance(v, str) and rx.match(v) else ""
    sort = one("sort", TASKS_SORT_RX)
    return sort, (one("dir", TASKS_DIR_RX) or "asc") if sort else "", one("show", TASKS_SHOW_RX)


def tasks_sort_rows(rows, sort, d):
    """rows (rank, index, name, job, kind, pill) in the order a heading asks for. No sort: failing first, then the
    config's order. A job with nothing for a time column goes last whichever way it is sorted"""
    rows = sorted(rows, key=lambda x: (x[0], x[1]))
    if not sort or sort == "result":
        return rows[::-1] if d == "desc" and sort else rows
    if sort == "job":
        return sorted(rows, key=lambda x: job_label(x[2])[0].lower(), reverse=d == "desc")

    def val(x):
        j = x[3]
        if sort == "took":
            v = j.get("duration")
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        dt = local_dt(j.get(sort))
        try:
            return dt.timestamp() if dt else None
        except (OverflowError, OSError, ValueError):
            return None
    vals = [(val(x), x) for x in rows]
    have = sorted([t for t in vals if t[0] is not None], key=lambda t: t[0], reverse=d == "desc")
    return [x for _, x in have] + [x for v, x in vals if v is None]


def job_every_hours(spec):
    """how often a job's schedule runs it, in hours, or None (arrtool's: queue cleaning goes by it too)"""
    return arrtool.job_every_hours(spec)


def job_overdue(n, j, now=None):
    """R2 S05-16: a job that is on and whose last finished run is older than twice its schedule (every_h, set by
    Service.status; a cron line's: than the due time before its last one, due_before): its result is old and a run or more was missed (the container was stopped, say). Not while it
    runs or waits in the queue, nor one that never ran (that is "not run yet")"""
    if not isinstance(j, dict) or not j.get("enabled") or j.get("running") or j.get("queued"):
        return False
    every = j.get("every_h")
    last, now_ = local_dt(j.get("last")), local_dt(now) if now else None
    before = local_dt(j.get("due_before"))
    if before and last:
        return last < before
    if not isinstance(every, (int, float)) or every <= 0 or not last:
        return False
    now_ = now_ or datetime.datetime.now(last.tzinfo)
    try:
        return (now_ - last).total_seconds() > 2 * every * 3600
    except (TypeError, OverflowError):
        return False


MISSED_RUN_H = 48              # an hourly check after a night's restart has missed nothing to speak of


def job_missed(n, j, configured=None, now=None):
    """1.2.10 (X1-1): job_overdue, and its last run is over MISSED_RUN_H old. Counted from its new schedule when that was
    changed since (sched_at: a job just turned back on missed nothing). Not one due again in a moment, nor one whose app
    isn't set up"""
    if not job_overdue(n, j, now) or j.get("due_again") or job_missing_app(n, configured):
        return False
    last, sched = local_dt(j.get("last")), local_dt(j.get("sched_at"))
    if sched and sched > last:
        if not job_overdue(n, dict(j, last=j["sched_at"]), now):
            return False
        last = sched
    return ((local_dt(now) if now else datetime.datetime.now(last.tzinfo)) - last).total_seconds() > MISSED_RUN_H * 3600


def missed_runs(st):
    """the jobs that missed their runs, by name: one count for Status' verdict, its Tasks tile and the Tasks list they open"""
    st = st or {}
    return [n for n, j in (st.get("jobs") or {}).items() if job_missed(n, j, st.get("configured"), st.get("now"))]


def missed_words(n):
    """"5 jobs missed their runs" """
    return f"{plural(n, 'job')} missed {'its' if n == 1 else 'their'} runs"


def tasks_filter_ok(show, x, is_on, configured=None, now=None):
    """does a job row (rank, index, name, job, kind, pill) belong to the Tasks filter show? configured: the apps set
    up (job_missing_app), so Writers counts the jobs its headings list (review 6, F1-5: a writer waiting for its app
    sits under Needs an app first, as on Settings → Schedule). now: the page's time, for Overdue and Missed (job_overdue, job_missed)"""
    if not show or show == "all":
        return True
    if show == "needs":
        return is_on and tasks_needs_look(x)
    if show == "rest":
        return is_on and not tasks_needs_look(x)
    if show == "findings":
        return is_on and x[4] == "findings"          # the tally's own count: an off job's old result is under Off
    if show == "failed":
        return x[4] in ("failed", "setup")
    if show == "ood":
        return bool(x[3].get("ood"))
    if show == "overdue":
        return job_overdue(x[2], x[3], now)
    if show == "missed":
        return job_missed(x[2], x[3], configured, now)
    if show == "writers":
        return schedule_group(x[2], job_missing_app(x[2], configured)) == SCHEDULE_WRITERS_GROUP
    return not is_on


# the Tasks tally's states, in its order: (kind, words for one, words for more, the Tasks filter showing them, names?).
# A comma in the words: what follows it is said smaller, before the names
TASKS_TALLY = (("failed", "failing", "failing", "failed", True), ("running", "running", "running", "", True),
               ("queued", "queued", "queued", "", True), ("setup", "needs setup", "need setup", "failed", True),
               ("fixed", "probably fixed", "probably fixed", "", True),
               ("findings", "with findings", "with findings", "findings", True), ("ok", "OK", "OK", "", False),
               ("counted", "done, its results counted on another page", "done, their results counted on another page",
                "", True),
               ("unchecked", "with nothing compared", "with nothing compared", "", True),
               ("waiting", "waiting for an app", "waiting for an app", "", True), ("held", "held", "held", "", True),
               ("presetup", "waits for setup", "wait for setup", "", False),
               ("never", "not run yet", "not run yet", "", False))


# the color of a state's number in the tally, as its pill's; the others stay plain. The words beside it say the state
TASKS_TALLY_TONE = {"failed": "bad", "running": "run", "queued": "run", "setup": "warn", "findings": "warn",
                    "held": "warn", "ok": "ok", "old": "warn"}


def tally_line_html(kind, n, word, rest="", plain=False):
    """one count under Tasks (1.2.12): the number large, in its state's color, then the state's word in bold, then
    the rest smaller. word and rest are escaped HTML; it reads as one sentence without the styles. plain: no color"""
    tone = "" if plain else TASKS_TALLY_TONE.get(kind, "")
    return f"<b class='tcn{' t-' + tone if tone else ''}'>{_e(n)}</b> <span><b>{word}</b>{rest}</span>"


def tasks_tally_lines(on, counts):
    """the Tasks tally under "N jobs on": one line a state ("2 failing: Library audit, Config check. Show them"),
    naming its jobs (NAMED_COUNT_MAX, then "and N more") and linking the Tasks filter that shows them where there is
    one; OK and not run yet are counts only. Escaped HTML lines. Links only: no write"""
    out = []
    for k, one, many, show, named in TASKS_TALLY:
        n = counts.get(k, 0)
        if not n:
            continue
        names = [job_label(x[2])[0] for x in on if x[4] == k] if named else []
        word, comma, more = (one if n == 1 else many).partition(", ")
        line = _e(comma + more + named_count_words(n, one, many, names)[len(plural(n, one, many)):])
        if k == "ok":
            # R4-5: an empty library is amber on Status and on its row: said here too, not lost among the OK
            for x in on:
                empty = verify_empty(x[3].get("summary")) if x[2] == "verify" and x[4] == k else ()
                if empty:
                    line += _e(f" ({job_label('verify')[0]}: {plural(len(empty), 'empty library', 'empty libraries')} "
                               "not checked)")
                waits = lossless_waits(x[3].get("summary")) if x[2] == "verify" and x[4] == k else ""
                if waits:
                    line += _e(f" ({job_label('verify')[0]}: {waits} for Apply)")
        if show:
            line += (f". <a href='{_e(page_url('/system/tasks', show=show))}'>Show {'it' if n == 1 else 'them'}</a>")
        # a config check that passed with an amber pill (an empty library, a move that waits or is held, or something
        # changed since: verify_changed_pill, as right after an update) is among the OK: then the number isn't green
        amber = k == "ok" and any(x[4] == k and "p-ok" not in x[5] for x in on)
        out.append(tally_line_html(k, n, _e(word), line, plain=amber))
    return out


def tasks_first_line(line):
    """a job's sentence as one short line on Tasks: the lead-in "Reads only." dropped (its badge says it), the first
    sentence, held to about 90 characters -> (the line, whether words were left out of it)"""
    t = re.sub(r"^Only reads\.\s+", "", str(line or "").strip())
    first = job_line_split(t)[0] or t
    if len(first) > 90:
        return first[:90].rsplit(" ", 1)[0].rstrip(",;:- ") + "…", True
    return first, first != t


def job_write_state(n, cfg):
    """(G1 S1) what a job does now: (None, "") for a job that only ever reads; (True, "") for a writer that changes
    things when it runs; (False, why) for a writer that only reports now (its writing switch is off, or Report only is
    on). Read from the config only"""
    cfg = cfg if isinstance(cfg, dict) else {}
    if not (n in APPLY_JOBS or n in ("keep-fixed", "early-fakes") or n in SCHEDULE_WRITERS):
        return None, ""
    try:
        if arrtool.report_only_conf_on(cfg):
            return False, "all changes are paused"
    except (TypeError, ValueError, AttributeError):
        pass
    jobs = ((cfg.get("service") or {}).get("jobs") or {}) if isinstance(cfg.get("service"), dict) else {}
    spec = jobs.get(n) if isinstance(jobs.get(n), dict) else {}
    if n in APPLY_JOBS:
        if spec.get("apply") is not True:
            return False, "its switch for changes is off"
        if n in writer_setup_state(cfg) and not writer_setup_state(cfg)[n]:
            return False, "not set up yet"
        return True, ""
    if n == "keep-fixed":
        return (True, "") if keep_fixed_any_on(cfg) else (False, "its switches are off")
    if n == "early-fakes":
        on = queue_removals_on(cfg) or (cfg.get("queue_clean") or {}).get("remove_imported_fakes") is True \
            if isinstance(cfg.get("queue_clean") or {}, dict) else False
        return (True, "") if on else (False, "its switches are off")
    if n in ("mover-pause", "space-pause") and not writer_setup_state(cfg).get(n):
        return False, "not set up yet"
    return True, ""


def job_badge_html(n, j=None):
    """the Only reads / Changes things badge on Tasks, from what the job does now (j["writes"], _job_view): amber only
    for a writer that changes things when it runs, outlined "Reports only for now" with the reason for one that only
    reports now, gray "Only reads" for a job that never writes"""
    j = j if isinstance(j, dict) else {}
    w = j.get("writes", True if schedule_group(n) == SCHEDULE_WRITERS_GROUP else None)
    if w is True:
        return " <span class='pill p-warn jbadge'>Changes things</span>"
    if w is False:
        # review 5 (A2): a writer in report mode never wears "Only reads" (that pill is the promise of a job that can
        # never write): it says what it does now, in the outlined p-off look, apart from both gray "Only reads" and
        # amber "Changes things". Why is its hover text and a line in the row's More (job_off_why)
        # (a phone, where More is hidden, shows the reason in the pill again: data-why, 30-review4-desktop.css)
        why = j.get("writes_off") or "its switch for changes is off"
        return (f" <span class='pill p-off jbadge' title='{_e(job_off_why(j))}' data-why='{_e(why)}'>"
                f"{WRITER_REPORTS_PILL}</span>")
    return " <span class='pill p-mut jbadge'>Only reads</span>"


# the pill of a writer whose writing is off now (job_badge_html): what it does now, not "Only reads"
WRITER_REPORTS_PILL = "Reports only for now"


def job_off_why(j):
    """why a writer only reports now, as one line: "Reports only for now: its writing switch is off." """
    j = j if isinstance(j, dict) else {}
    return f"{WRITER_REPORTS_PILL}: {j.get('writes_off') or 'its switch for changes is off'}."


def task_name_html(n, jlog="", j=None):
    """a job's cell on Tasks: its name and a small Reads only / Changes things badge (what it does now, job_badge_html),
    one short line under it (the whole sentence behind "More" when words were left out), then its log, dots and
    Schedule link on a line of their own. The line is hidden on a phone, where the card keeps the name, result and
    times"""
    name, line = job_label(n)
    badge = job_badge_html(n, j)
    # the badge says it: the sentence's own "Reads only." or "Changes things:" lead-in goes
    line = re.sub(r"^Changes things:\s+(.)", lambda m: m.group(1).upper(), str(line or "").strip())
    short, cut = tasks_first_line(line)
    full = re.sub(r"^Only reads\.\s+", "", str(line or "").strip())
    desc = ""
    # a writer that only reports now says why first in its More (its pill is "Reports only for now", job_badge_html)
    why = f"<div class=mut>{_e(job_off_why(j))}</div>" if isinstance(j, dict) and j.get("writes") is False else ""
    more = (f"<details class=jmore><summary>More</summary>{why}<div class=mut>{settings_links_html(full)}</div>"
            "</details>" if short and cut and full else "")
    if why and not more:
        desc = why
    if more and str(jlog).startswith("<div class=jlog>"):
        # review 2 (19): three lines a job, not five: the name, one line of what it does, then More, its log and
        # Schedule on one line (the whole sentence opens under it)
        return (f"<b title='job id: {_e(n)}'>{_e(name)}</b>{badge}<div class='mut jdesc cut'>"
                f"{settings_links_html(short)}</div><div class=jfoot>{more}{jlog}</div>")
    if short:
        desc = f"<div class='mut jdesc'>{settings_links_html(short)}{more}</div>" + desc
    return f"<b title='job id: {_e(n)}'>{_e(name)}</b>{badge}{desc}{jlog}"


def report_todo_note(n, kind, j, counts=None):
    """1.1.2 (overnight review 14): the upgrade report counts every title it flagged ("163 titles looping or
    downgraded"); To fix lists only the ones still to do. When To fix holds fewer, one quiet line says which number is
    which, so Tasks and To fix don't seem to disagree. "" otherwise"""
    if n != "upgrade-report" or kind not in ("findings", "counted") or counts is None:
        return ""
    m = REPORT_COUNT_RX[n][0].search(str((j or {}).get("summary") or ""))
    # its rows are To fix's Replaced with worse, or back and forth (FINDINGS_LINK: /fix?area=loops)
    todo = _int(counts.get("loops"))
    found = _int(m.group(1)) if m else 0
    if not m or todo >= found:
        return ""
    return (f"<div class=mut>{found:,} flagged in all. "
            + (f"{todo:,} still to do on To fix." if todo else "None still to do on To fix.") + "</div>")


def render_jobs(jobs, now, log_links=False, configured=None, fix_counts=None, anchors=None, old_n=None, view=None,
                notes=None):
    """the Status page's Jobs panel: a pill per job, failing and running first, its log in its row, off jobs folded.
    A job whose app isn't set up (configured: the config blocks present) is folded with the off ones and offers its
    Integrations card instead of Run now (a gray "waiting for <app>" pill, never a green OK). fix_counts: To fix's
    {area: n}, so a Findings link opens an area with rows and says how many"""
    on, off = [], []
    for i, (n, j) in enumerate(jobs.items()):
        kind, pill = job_pill(n, j, fix_counts)
        miss = job_missing_app(n, configured)
        if miss and kind in ("ok", "findings", "counted", "old", "setup", "fixed", "failed", "never", "waiting",
                             "unchecked", "presetup"):
            kind, pill = "waiting", waiting_pill(waiting_app_words(n))
        elif kind == "ok" and verify_changed(n, j):
            pill = verify_changed_pill(j)
        live = j.get("enabled") and not miss
        (on if live else off).append((JOB_RANK.get(kind, 9), i, n, j, kind, pill))
    on.sort(key=lambda x: (x[0], x[1]))
    counts = collections.Counter(x[4] for x in on)
    head = ("<tr><th>job</th><th>result</th><th>last run</th><th class=num>took</th><th>next</th><th><span class=sr>Actions</span></th></tr>")
    v_sort, v_dir, v_show = view or ("", "", "")
    if view is not None:
        def _href(k, dr):
            return page_url("/system/tasks", show=v_show, sort=k, dir=dr)
        head = ("<tr>" + sort_th("job", "job", v_sort, v_dir, _href) + sort_th("result", "result", v_sort, v_dir, _href)
                + sort_th("last run", "last", v_sort, v_dir, _href) + sort_th("took", "took", v_sort, v_dir, _href, "num")
                + sort_th("next", "next", v_sort, v_dir, _href) + "<th><span class=sr>Actions</span></th></tr>")

    def row(x, is_on=True, short=False):
        _, _, n, j, kind, pill = x
        tail = ""
        if log_links and view is not None:
            log = ""
            tail = (f"<div class=jlog><a href='/system/logs?job={_e(n)}' aria-label='{_e(job_label(n)[0])} log'>log</a> "
                    f"{run_dots(n, j, (anchors or {}).get(n) if anchors is not None else None)}"
                    + (f" <span class=nw>· <a href='{schedule_href(n)}' aria-label='{_e(job_label(n)[0])}: "
                       "Settings → Schedule'>schedule</a></span>" if is_on or job_missing_app(n, configured) else "")
                    + "</div>")
        elif log_links:
            # the log link inline after the job's sentence, a link color like every other link
            # A12: "· log ●●●" one unit, never "·" ending a line and "log" starting the next
            log, tail = "", (f"&nbsp;<span class=nw>· <a href='/system/logs?job={_e(n)}' aria-label='{_e(job_label(n)[0])} "
                             f"log'>log</a> {run_dots(n, j, (anchors or {}).get(n) if anchors is not None else None)}"
                             "</span>")
        else:
            log = (f"<details><summary>log</summary><pre>{_e(chr(10).join(j['log']))}</pre></details>"
                   if j.get("log") else "")
        miss = job_missing_app(n, configured)
        # an off job's "off" opens its own row on Settings → Schedule
        nxt = ("<span class=mut>once the setup wizard is saved</span>" if is_on and kind == "presetup" else
               next_due_cell(j.get("next"), now, kind) if is_on else
               "<span class=mut>on, waiting for its app</span>" if miss and j.get("enabled") else
               f"<span class=mut>{REPAIRS_BY_SWEEP[j['by_sweep']]}</span>" if j.get("by_sweep") in REPAIRS_BY_SWEEP else
               f"<span class=mut>off</span> <span class=nw>· <a href='{schedule_href(n)}' "
               f"aria-label='Turn {_e(job_label(n)[0])} on: Settings → Schedule'>turn on →</a></span>")
        act = needs_app_html(miss, JOB_NEEDS.get(n) if len(JOB_NEEDS.get(n) or ()) > 1 else False) if miss else (run_now_cell(n, j) if is_on or n in PRESS_ONLY_JOBS else "")
        if is_on and not miss and not act and n not in RUN_NOW:
            # a job that can write has no Run now (never: RUN_NOW is for jobs that only read): said, not a blank cell
            # I5: two words in the narrow last column; why on hover
            act = ("<span class=mut title='It can change things, so it runs on its schedule only: only a job that only reads "
                   "can be started from this page'>schedule only</span>")
        result = ("" if kind == "waiting" and miss else job_failed_html(n, j) if kind in ('failed', 'setup', 'fixed')
                  else "" if verify_changed(n, j) else job_result_html(j.get('summary')))
        nt = (notes or {}).get(n, '') if result else ''
        if nt and "{raw}" in nt and kind not in ('failed', 'setup', 'fixed'):
            # live re-check system-2: one count on the row, Apps' own; the check's own count line on hover only
            raw_ = summary_text(j.get("summary") or "")
            result, nt = nt.replace("{raw}", _e(f"The check's own line: {raw_} (every app it read, every warning "
                                                 "in them). ") if raw_ else "", 1), ""
        elif nt:
            nt = nt.replace("{raw}", "", 1)
        return (f"<tr id='job-{_e(n)}'{' class=failing' if kind == 'failed' else ''}><td>{task_name_html(n, tail, j) if view is not None else job_name_html(n, tail=tail, short=log_links)}{log}</td>"
                f"<td>{pill}{result}{nt}"
                f"{job_findings_link(n, kind, fix_counts, j.get('summary') or '', j.get('left_out'))}{report_todo_note(n, kind, j, fix_counts)}"
                f"{old_result_html(n, j) if kind == 'old' else ood_row_html(n, j, kind)}"
                + verify_changed_html(n, j)
                + "</td>" + ("" if short else f"<td{sort_at(j.get('last'))}>{when_cell(j.get('last'), now)}</td>"
                               f"<td class='num m-hide took'>{_e(fmt_secs(j.get('duration')))}</td>")
                + f"<td{sort_at(j.get('next')) if is_on else ''}>{nxt}</td><td>{act}</td></tr>")
    # every job that is on is counted, as the Status page's Tasks tile counts them ("N jobs on"); then one line a
    # state, naming its jobs (to NAMED_COUNT_MAX, then "and N more"), linked to the Tasks filter that shows them
    tally_lines = tasks_tally_lines(on, counts)
    tally = count_words_html(f"{plural(len(on), 'job')} on")
    # out of date: the same count as Run all out of date and Status (Service.out_of_date_jobs), when it is known
    n_old = counts["old"] if old_n is None else _int(old_n)
    ood_line = ""
    if n_old:
        names = [job_label(n)[0] for n, j in jobs.items() if j.get("ood")]
        # 1.1.3 (STATUS-6): a long list is named once on the page, in Run checks now's fold: here a link to its rows
        # its own count, not one more state: a job in a line above can be in it too
        ood_line = ("<p class='mut tood'>" + tally_line_html("old", n_old, "out of date", _e(
            f", of the {plural(len(on), 'job')} on" if len(on) >= max(2, n_old) else "") + (
            f": <a href='{_e(page_url('/system/tasks', show='ood'))}#jobs'>show them</a>"
            if len(names) > UPDATE_LINES_OPEN else f": {_e(', '.join(names))}" if names else "") + ".") + "</p>")
    # the dots' legend only when a row has dots (log_links: the Tasks page; runs: a job that ran since they were kept)
    dots = log_links and any(x[3].get("runs") for x in on + off)
    # E34: what the counts are (jobs on, All, Writers, Off, the Run all button's number), one fact a line
    legend = ["Jobs on: the jobs that run on their schedule. All counts every job, on or off.",
              # review 6 (F1-5): why Settings → Schedule counts one job more
              "The upgrade search isn't counted in these: it has its own card. Settings → Schedule lists it with "
              "the writers.",
              "Writers: the jobs that can change something. Off: the jobs not turned on.",
              "Run all checks runs only the jobs that are on and only read, so its number is smaller.",
              "Findings: the report found something to look at that no other number counts, or not all of it. The job itself worked.",
              "Done: the report worked, and what it found is counted where you handle it (To fix, Apps or Indexers)."]
    if n_old:
        legend.append("Out of date: from before the update, the last Apply or a settings change. The Out of date "
                      "filter shows only those. Such a job can be in another line too, so the lines can add up to more than "
                      "the jobs on.")
    if dots:
        legend += ["The dots after a job are its last runs, oldest first.",
                   "Green worked, blue found something, amber needs a setting, red failed.",
                   "Each dot links to that run in the log. A faded dot's run is no longer in the lines the log page "
                   "shows."]
    tally_ul = "".join(f"<li>{x}</li>" for x in tally_lines)
    out = [f"<section id=jobs><h2>Tasks</h2><div class='sc jtally'><p class=mut{data_counts(on=len(on))}>"
           f"{tally}</p>"
           # 1.3.0 (F16-7): on a phone the lines fold, so the rows that need a look come sooner (92-tasks-phone.css)
           + (f"<details class=tcounts><summary>How they went</summary><ul class='sc-facts mut'>{tally_ul}</ul>{ood_line}"
              "</details>" if tally_ul else ood_line) + "</div>"
           "<details class=hmore><summary>What the numbers, pills and dots mean</summary><ul class=mut>"
           + "".join(f"<li>{_e(x)}</li>" for x in legend) + "</ul></details>"]
    if view is not None:
        return _tasks_grouped(out, on, off, row, head, view, configured, counts, log_links, now)
    out.append("<table class=tasks>" + head + "".join(row(x) for x in on) + "</table>")
    if off:
        short = not any(x[3].get("last") or x[3].get("duration") for x in off)
        waiting = sum(1 for x in off if x[3].get("enabled") and job_missing_app(x[2], configured))
        out.append(f"<details class=toffs><summary>{jobs_off_html(len(off) - waiting, waiting)}</summary><p class=mut>"
                   "Turned on under <a href='/settings?tab=schedule'>Settings → Schedule</a>. Jobs that change things stay off "
                   "until you turn them on. A job that reads an app you haven't set up waits here until you add it on "
                   "<a href='/settings?tab=integrations'>Settings → Integrations</a>.</p>"
                   # I5: no off job has run: no Last run and Took columns that hold only "-"
                   + ("<table class='tasks toff'><tr><th>job</th><th>result</th><th>next</th><th><span class=sr>"
                      "Actions</span></th></tr>" if short else "<table class=tasks>" + head)
                   + "".join(row(x, False, short) for x in off) + "</table></details>")
    out.append("</section>")
    return "".join(out)


def next_due_cell(when, now, kind):
    """Tasks' next-run cell. 1.1.2 (R03-15): a next time that has come while the job hasn't started says "due now"
    (it starts within a minute), never "just now", which reads as if it had run"""
    d, nd = local_dt(when), (now if isinstance(now, datetime.datetime) else local_dt(now))
    if d and nd and d <= nd and kind not in ("running", "queued"):
        return (f"<span class=when title='{d:%Y-%m-%d %H:%M}'>{_e(short_when(d, nd))}</span>"
                "<div class=mut>due now</div>")
    return when_cell(when, now, future=True)


def count_words_html(words):
    """words that start with a number ("13 jobs off"), the number as in the counts at the top of Tasks (1.2.12)"""
    n, _sp, rest = words.partition(" ")
    return f"<b class=tcn>{_e(n)}</b> {_e(rest)}"


def jobs_off_html(n, waiting):
    """the summary of the fold with the jobs that are off: "13 jobs off, 3 waiting for an app" """
    return count_words_html(f"{plural(n, 'job')} off") + (
        ", " + count_words_html(f"{waiting} waiting for an app") if waiting else "")


def _tasks_grouped(out, on, off, row, head, view, configured, counts, log_links, now):
    """Tasks' body (view = (sort, dir, show) from tasks_view): filter chips with counts, then the jobs under the
    Schedule tab's groups (Core checks, Writers, ...), each group with its count, the sort applied inside a group;
    jobs that are off in their own fold. Links only: no write"""
    sort, d, show = view
    both = [(x, True) for x in on] + [(x, False) for x in off]
    n_ = {k: sum(1 for x, o in both if tasks_filter_ok(k or 'needs', x, o, configured, now))
          for k, _l in TASKS_SHOW_WORDS}
    # R2 S05-16: Overdue is a chip only while a job missed its runs (or it is the filter shown)
    out.append(quick_filters([(f"{lbl} {n_[k]}", page_url("/system/tasks", show=k, sort=sort, dir=d), k)
                              for k, lbl in TASKS_SHOW_WORDS if show == k or k != "missed" and (k != "overdue" or n_[k])], show))
    needs_view = not show
    if needs_view:
        show = "needs"

    def _group(x):
        return schedule_group(x[2], job_missing_app(x[2], configured))

    def body(rows, is_on, cols, short=False):
        keep = tasks_sort_rows([x for x in rows if tasks_filter_ok(show, x, is_on, configured, now)], sort, d)
        html_ = ""
        for g in SCHEDULE_GROUPS:
            items = [x for x in keep if _group(x) == g]
            if items:
                # review 6 (F1-5): the upgrade search is a writer too, with its own card above: the jobs on say so
                # where they count the writers (Settings → Schedule lists it in this group)
                sw_ = ("<span class=nw> · the upgrade search has its own card above</span>"
                       if is_on and g == SCHEDULE_WRITERS_GROUP else "")
                # review 7 (1): the chips count a group's jobs on and off; a heading of the jobs on says "on" and
                # how many more of its group wait in the off fold, so the two numbers add up where you read them
                n_off = sum(1 for x in off if _group(x) == g and tasks_filter_ok(show, x, False, configured)) \
                    if is_on and show != "off" else 0
                cnt = plural(len(items), "job") + (f" on · {n_off} more off below" if n_off else "")
                html_ += (f"<tbody><tr class=grp><td colspan={cols}><b>{_e(g)}</b> <span class=mut>· "
                          f"{_e(cnt)}{sw_}</span></td></tr>"
                          + "".join(row(x, is_on, short) for x in items) + "</tbody>")
        return html_, len(keep)
    if show != "off":
        html_, n = body(on, True, 6)
        needs_n = n
        if needs_view and n:                # a phone puts this card before the upgrade search's (F16-7)
            out[0] = out[0].replace("<section id=jobs>", "<section id=jobs class=tfirst>", 1)
        if needs_view and not n:
            out.append("<p class='mut tneeds'>Nothing to look at yet: the jobs start once the setup wizard is saved.</p>"
                       if any(x[4] == "presetup" for x in on) else
                       "<p class='ok tneeds'>Nothing needs a look: every job that is on worked.</p>")
        else:
            out.append("<table class=tasks>" + head + html_ + "</table>" if n else
                       "<p class=mut>No job here matches that filter. <a href='" + _e(page_url("/system/tasks",
                                                                                               show="all")) +
                       "'>Show all jobs</a></p>")
    if needs_view:
        # the jobs on with nothing to look at: one line, its rows inside (a link to one of them opens the fold:
        # live-tasks.mjs, and the browser's own find)
        show = "rest"
        html_, n = body(on, True, 6)
        if n:
            out.append(f"<details class=trest id=tasks-rest{'' if needs_n else ' open'}><summary>"
                       f"{count_words_html(plural(n, 'more job'))} on, nothing to look at here</summary>"
                       f"<table class=tasks>{head}{html_}</table></details>")
        show = "off"
    if off:
        short = not any(x[3].get("last") or x[3].get("duration") for x in off)

        def _href(k, dr):
            return page_url("/system/tasks", show=show, sort=k, dir=dr)
        hd = ("<tr>" + sort_th("job", "job", sort, d, _href) + sort_th("result", "result", sort, d, _href)
              + sort_th("next", "next", sort, d, _href) + "<th><span class=sr>Actions</span></th></tr>") if short else head
        html_, n = body(off, False, 4 if short else 6, short)
        if n:
            shown = [x for x in off if tasks_filter_ok(show, x, False, configured)]
            waiting = sum(1 for x in shown if x[3].get("enabled") and job_missing_app(x[2], configured))
            label = jobs_off_html(len(shown) - waiting, waiting)
            out.append(f"<details class=toffs{' open' if show in ('off', 'writers') and not needs_view else ''}><summary>{label}"
                       "</summary><p class=mut>"
                       "Turned on under <a href='/settings?tab=schedule'>Settings → Schedule</a>. Jobs that change things stay "
                       "off until you turn them on. A job that reads an app you haven't set up waits here until you add "
                       "it on <a href='/settings?tab=integrations'>Settings → Integrations</a>.</p>"
                       # G1 (nice to have 7): the fold and its label whatever the columns (the condition took them
                       # with it when an off job had run, leaving a bare second header row)
                       + ("<table class='tasks toff'>" if short else "<table class=tasks>"))
            out.append(hd + html_ + "</table></details>")
    out.append("</section>")
    return "".join(out)


SETUP_HIDE_FILE = "setup-banner.json"
SETUP_HIDE_POST = "/status/hide-setup"


def _lib_named(lib, text):
    """does an error message name library lib (a whole word: "sonarr" isn't in "sonarr-anime")?"""
    return bool(re.search(r"(?<![\w-])" + re.escape(str(lib)) + r"(?![\w-])", str(text or "")))


def _why_down(err, app=None, lib=None):
    """an arr or app that failed its check, in a few words (error_words' head without the name: "refused its key",
    "isn't answering", "answered with a web page, not its API"), and the error in plain words"""
    t = plain_error(err)
    ew = error_words(err, app, lib)
    if ew.kind == "gone":
        return "has no appdata folder any more", t
    if ew.kind in ERROR_WORDS:
        return ERROR_WORDS[ew.kind][0], t
    return "isn't answering", t


def ln_html(parts):
    """items already escaped, one a line (span.ln is a block): a list from data never runs on as one paragraph"""
    return "".join(f"<span class=ln>{x}</span>" for x in parts if x)


def name_chips(names):
    """names inside a row's line as chips (the summary card's names), never "a, b and c" run on in a sentence"""
    return "".join(f"<span class=chip>{_e(n)}</span>" for n in names)


# 1.1.2 (R20-01): problems with the whole config or the service itself. Never tied to one library's row (a config
# that names a library that is down would vanish under it): Broken now says them first, on their own rows
CONFIG_LEVEL_ALERTS = ("config refused", "config unreadable", "state not writable", "service error")
CONFIG_LEVEL_LEADS = {"config refused": "Your settings file has a mistake, so every job is waiting.",
                      "config unreadable": "Your settings file can't be read, so the jobs that change things wait.",
                      "state not writable": "Optimizearr can't save its own state, so what it does now is lost on "
                                            "a restart.",
                      "service error": "Optimizearr's scheduler hit an error of its own."}


def _tied_name(key):
    """a problem said under another row, by name: a job by its label, the config check, any other alert by its noun
    (never silent: every key folded under a row is named there)"""
    if key == "verify failed":
        return "Config check"
    if key.startswith("job failed: "):
        return job_label(key[len("job failed: "):])[0]
    return ALERT_NOUN.get(key) or alert_fix(key)[0]


def _also_failing(tied, jobs=None, many=False):
    """the checks that failed because an app is down, said under its row (their own rows are left out). Every key
    folded under the row is named (1.1.2, R20-01), except the app problem that is the row itself. many: the row is for
    several apps (apps_down_row)"""
    it, once = ("them", "Once they answer") if many else ("it", "Once it answers")
    names = sorted({_tied_name(p["key"]) for p in tied if p["key"] not in ("fleet problems", APP_DOWN_ALERT)})
    if not names:
        return ""
    # 1.0.9 item 17: what else failed, then what Check again does: a line each (1.0.10: the names as chips)
    # 1.2.3 (U8-2): the button runs only the config check and Check for edits again (Service.recheck_apps)
    later = [p for p in tied if p["key"] not in ("fleet problems", APP_DOWN_ALERT, "verify failed", "drift found",
                                                 "job failed: verify", "job failed: drift")]
    n = len(names) - len({_tied_name(p["key"]) for p in later})
    # 1.2.7: the ones that run by themselves once the library answers (Service._libs_back), then the rest
    back = {p["key"] for p in later if ((jobs or {}).get(str(p["key"])[len("job failed: "):]) or {}).get("when_back")}
    late = [p["key"] for p in later if p["key"] not in back]
    if back:
        own = (("Check apps again runs the config check and Check for edits again. " if n else "") +
               f"{once}, {'these run' if len(back) > 1 else 'this runs'} again by "
               f"{'themselves' if len(back) > 1 else 'itself'}: {', '.join(sorted(_tied_name(k) for k in back))}. ")
        return (f"<span class='fixline mut vnames'>Failed because of {it} too: {name_chips(names)}</span>"
                f"<span class='fixline mut'>{_e((own + (again_words(late, jobs or {}, True) if late else '')).strip())}</span>")
    return (f"<span class='fixline mut vnames'>Failed because of {it} too: {name_chips(names)}</span>"
            "<span class='fixline mut'>" + ("Check apps again runs them again." if not later else
                                            ("Check apps again runs the config check and Check for edits again. " if n else "")
                                            + _e(again_words([p["key"] for p in later], jobs or {}, n > 0))) + "</span>")


APPS_DOWN_OPEN = 2          # apps that can't be read whose words show open in their one row; more are one press away
BROKEN_WHOLE = 3            # Broken now rows Status shows whole; the others are named in a fold (X1-3, the owner's yes)


def apps_down_row(down, jobs):
    """1.3.0 (X1-3): the apps that can't be read as one Broken now row's text. down: [(name, its error as html, the
    problems tied to it)]. One app: its own words, as before. Several: their names, what each said with its fix and its
    exact error in one fold, and what failed because of them, once"""
    if len(down) == 1:
        return down[0][1] + _also_failing(down[0][2], jobs)
    return (f"<b>{len(down)} apps can't be read</b>: {_e(', '.join(n for n, _h, _t in down))}"
            "<span class=fixline>If they went away together, look first at what they share: the server, the network or a "
            f"proxy.</span><details class=appsaid{' open' if len(down) <= APPS_DOWN_OPEN else ''}><summary>What each one said, and "
            "where to fix it</summary>" + "".join(f"<div>{h}</div>" for _n, h, _t in down) + "</details>"
            + _also_failing([p for _n, _h, t in down for p in t], jobs, True))


def broken_rows_html(red):
    """1.3.0 (X1-3): Status' Broken now rows: the first BROKEN_WHOLE whole, the others by name in one fold, whole inside it
    with their buttons and exact errors. The number beside Broken now still counts every one"""
    rest = red[BROKEN_WHOLE:]
    if not rest:
        return "".join(red)
    names = []
    for r in rest:
        # the apps' one row by its apps too, never only how many
        m = re.search(r"<b>(\d+ apps can't be read</b>: [^<]*|.*?</b>)", r, re.S)
        names.append(re.sub(r"<[^>]*>", "", m.group(1)).strip().rstrip(":") if m else "one more")
    return "".join(red[:BROKEN_WHOLE]) + (f"<li class='bad brest'><details id=broken-rest><summary><b>{len(rest)} more broken now</b>: "
                                          f"{' · '.join(names)}</summary><ol class=todo>{''.join(rest)}</ol></details></li>")


def was_down_row(lib, keys, jobs):
    """1.2.3 (U8-2): the checks and jobs that failed while a library was down, once it answers again (failed_while_down)"""
    names, many = sorted({_tied_name(k) for k in keys}), " and " in lib          # many: two that went away together
    return (f"<b>{plural(len(names), 'check or job', 'checks and jobs')} failed while {_e(lib)} {'were' if many else 'was'} down</b>"
            f"<span class=fixline>{_e(lib)} answer{'' if many else 's'} again.</span><span class='fixline mut vnames'>Failed: {name_chips(names)}</span>"
            f"<span class='fixline mut'>Nothing to fix. {_e(again_words(keys, jobs))} Or press Run now on Tasks.</span>")


# a guard that can't be evaluated (its path unset or unreadable: arrtool's "cannot …"): what is wrong is the reading's
# own detail; these are the two ways out, both on Settings → General → Safety checks (GUARD_SETUP_HREF)
# where the Unraid template's advanced paths are edited
TEMPLATE_EDIT_WORDS = "Unraid → Docker → Optimizearr → Edit → Show more settings"
GUARD_SETUP_WORDS = {
    "cache": "Either fill in the template's Download cache pool path (" + TEMPLATE_EDIT_WORDS + ") and restart, "
             "then pick Check it, reading: /host/cache under Settings → General → Safety checks. Or pick This "
             "server has none there. Until one is done the upgrade search waits.",
    "mover": "Either fill in the template's Host /var/run path (" + TEMPLATE_EDIT_WORDS + ") and restart, then "
             "pick Check it, reading: /host/run/mover.pid under Settings → General → Safety checks. Or pick "
             "This server has none there. Until one is done the upgrade search waits.",
    "parity": "Pick Check it, reading: /proc/mdstat under Settings → General → Safety checks, or, if this "
              "server has no Unraid parity, This server has none. Until one is done the upgrade search waits.",
    "disk": "Check the paths in sweep.disk_guards in /config/instances.json: each must be a folder this tool can see."}
GUARD_SETUP_HREF = "/settings?tab=general#safety-checks"
# Setup's step 9 for one open check: what is wrong, then its two ways out, in plain words
GUARD_CHOICES = {
    "cache": ("Mount the download cache pool in the container's template, then pick Check it, reading: /host/cache",
              "Pick This server has none (the search then doesn't pause while the cache fills)"),
    "mover": ("Mount /var/run in the container's template, then pick Check it, reading: /host/run/mover.pid",
              "Pick This server has none (the search then doesn't pause while the mover runs)"),
    "parity": ("Pick Check it, reading: /proc/mdstat",
               "Pick This server has none (the search then doesn't pause during a parity check)")}


def guard_fix_href(g):
    """one safety check's fieldset on Settings → General"""
    return f"/settings?tab=general#guard-{g}" if g in GUARD_NAMES else GUARD_SETUP_HREF


def guard_gaps(guards):
    """the cache, mover and parity checks that can't be read (no path set, or unreadable), in order"""
    return [str(g.get("guard")) for g in guards or [] if isinstance(g, dict) and str(g.get("guard")) in GUARD_NAMES
            and g.get("state") not in ("ok", "n/a") and guard_not_set_up(g)]


def guard_choices_words(g):
    """one open check for Setup: "The mover check can't be read. Either: …; or: …." """
    a, b = GUARD_CHOICES[g]
    return f"The {GUARD_NAMES[g]} check can't be read. Either: {a}; or: {b}."


def guard_gap_words(g):
    """a check that can't be read, in words: what is wrong, then the two ways out. The cache, mover and parity
    checks are named plainly (arrtool's detail names config keys; the Upgrade search's table keeps it)"""
    name = str(g.get("guard") or "")
    head = (f"The {GUARD_NAMES[name]} check can't be read" if name in GUARD_NAMES else
            str(friendly_error(guard_plain(g.get("detail"))) or name).rstrip("."))
    head = head[:1].upper() + head[1:]
    return f"{head}. {GUARD_SETUP_WORDS.get(name, '')}".strip()


GUARD_NAMES = {"cache": "cache pool", "mover": "mover", "parity": "parity"}


# arrtool's cloudflare_check line when the cache's stats can't be read: its address, then the exact error
_CF_UNREAD_RX = re.compile(r"cannot read the Cloudflare cache's stats at \S+ ?(.*)\Z", re.S)
CF_DOWN = "the Cloudflare cache doesn't answer"
CF_ODD = "the Cloudflare cache answers, but its numbers can't be read"


def guard_plain(detail):
    """a safety check's line in plain words (B10): a Cloudflare cache that is down is said so, never its address and a
    urlopen error; every other line as it is"""
    m = _CF_UNREAD_RX.match(str(detail or "").strip())
    if not m:
        return str(detail or "")
    # it answered, but not with its stats: an HTTP error, or no JSON
    return CF_ODD if re.search(r"HTTP Error|no counters|Expecting|decode", m.group(1)) else CF_DOWN


def guard_not_set_up(g):
    """a safety check that can't be read at all, not one that is waiting on a real condition"""
    return isinstance(g, dict) and str(g.get("detail") or "").lower().startswith("cannot")


def _same_cause(fails):
    """{job: its error} -> [(the error in plain words, [jobs])] for every cause two or more jobs share, the
    biggest first. A bug (a Python exception) is never grouped: each one is its own"""
    by = {}
    for n, msg in fails.items():
        t = plain_error(msg).strip().rstrip(".")
        if t and not looks_like_bug(msg):
            # the card reads the error itself (a STOP line as a button reads it), only the job's own lead taken off
            by.setdefault(t.lower(), (_LEAD_RX.sub("", _EXITED_RX.sub("", str(msg).strip())).rstrip("."), []))[1] \
                .append(n)
    return sorted(((t, sorted(ns)) for t, ns in by.values() if len(ns) > 1), key=lambda x: (-len(x[1]), x[0]))


_CAUSE_LIB_RX = re.compile(r"^([A-Za-z0-9][\w.-]{0,40}):\s")


def _same_app_fails(problems, used=()):
    """review 6 (F1-13): the open "job failed" problems not said yet that one app's refused key or one app down
    explains (problem_words' kind, one of ERROR_WORDS, and head the same: "Plex refused its key"), two or more of them ->
    [(the key whose row leads: a check that Run now re-runs first, [the other keys])]. Status → Broken now and To
    fix's Broken now group the same ones, so their counts agree"""
    by = {}
    for p in problems:
        k = str(p.get("key") or "")
        # a problem with an area of its own is never grouped (To fix says it in that area when it has rows)
        if not k.startswith("job failed: ") or k in used or PROBLEM_AREA.get(k):
            continue
        msg = p.get("msg") or ""
        if looks_like_bug(msg):
            continue
        ew = problem_words(k, msg)
        if ew.kind in ERROR_WORDS:            # one app's own failure: its key, its address, its login, its time
            by.setdefault((ew.kind, ew.head), []).append(k)
    out = []
    for _kh, ks in sorted(by.items()):
        if len(ks) > 1:
            ks = sorted(ks, key=lambda k: (problem_job(k) is None, k))
            out.append((ks[0], ks[1:]))
    return out


def _same_cause_html(cause, names):
    """one card for jobs that failed the same way: "radarr isn't answering · 10 jobs failed", the error's plain words
    and fix line (its address and key, built from names, never from the error), the exact error, the jobs by name"""
    m = _CAUSE_LIB_RX.match(cause)
    who = m.group(1) if m and m.group(1).lower() not in _ERR_NOT_WHO else None
    lib = who if who and _LIB_ANCHOR_RX.match(who) and who.lower() not in ERROR_APP_CARD else None
    app = who.lower() if who and who.lower() in ERROR_APP_CARD else None
    ew = error_words(cause, app, lib)
    if ew.kind not in ERROR_WORDS:
        # no "radarr …" head to lead with: the jobs' count first, then the words
        ew = ew._replace(head=f"{len(names)} jobs failed the same way", tail=": " + said_mid(ew.said))
        card = error_html(ew, strong=True)
    else:
        card = error_html(ew, strong=True, after_head=f" · {len(names)} jobs failed")
    labels = [job_label(n)[0] for n in names]
    # 1.0.9 item 17: which jobs, what to do first, where each one's Run again is: a line each
    return (card + f"<span class='fixline mut vnames'>Failed: {name_chips(labels)}</span>" +
            ("<span class='fixline mut'>Fix the cause first: each one fails the same way until then.</span>"
             if ew.kind == "setup" else "")
            + "<span class='fixline mut'>Each one's Run again is on <a href='/system/tasks'>Tasks</a>.</span>")


def _same_cause_btn(cause):
    """the page where a shared cause is fixed: Apps for an app that is down or refused its key, General → Connection
    for a missing server address, else Tasks"""
    kind = error_words(cause).kind
    if kind == "setup":
        return f"<a class='btn small' href='{CONN_FIX_HREF}'>Open Connection →</a>"
    if kind in ERROR_WORDS:
        return "<a class='btn small' href='/apps'>Open Apps →</a>"
    return "<a class='btn small' href='/system/tasks'>Open Tasks →</a>"


def recheck_form(back="/"):
    """Check again on an app that is down: the Apps check, and the config check and Check for edits that failed
    because of it (each a read-only Run now). Review 6 (F2 5): "Check apps again", To fix's name for the same button"""
    return post_form("/jobs/run", {"job": RECHECK_APPS, "back": back}, RUN_AGAIN_WORDS["fleet"], "small")


# Problems areas said under Broken now (open alerts, arr health): never "from before the update", they are current
OLD_NEVER = ("problem", "health")


def old_problem_areas(counts, job_of):
    """the Problems areas of counts ({area: n}) whose check's last result an older version made (the job view's
    "old"): Status, the sidebar badge and To fix's Problems tab leave them out of the total, one number everywhere.
    job_of(name) -> the job's view (or None). The areas Broken now says (OLD_NEVER) are never left out"""
    return old_fix_areas(counts, job_of, ("problems",))


def old_fix_areas(counts, job_of, tabs=tuple(FIX_TABS)):
    """old_problem_areas for the To fix tabs named (every tab by default): a Suggestions or Storage list an older
    version made is left out of its tab's number and Status' To decide the same way, said apart with Check again (A7)"""
    out = set()
    for a in counts or {}:
        job = fix_check_job(a, job_of)
        if FIX_TAB_OF.get(a, "suggestions") not in tabs or a in OLD_NEVER or not job or not _int(counts.get(a)):
            continue
        try:
            j = job_of(job)
        except Exception:                    # an odd job view only loses the gray marking
            j = None
        if isinstance(j, dict) and j.get("old"):
            out.add(a)
    return out


# 1.1.2 (owner, 2026-12-21, decision 6): "to decide" counts each Suggestions or Storage list once, never its rows: one
# title can sit in several lists (4K HDR, Unmonitored but upgradable, Media server out of step), and a list of 400
# rows is one decision, not 400. Status' verdict, To fix's Suggestions and Storage tabs and Weekly say this number
DECIDE_TABS = ("suggestions", "storage")


def decide_areas(counts, old=()):
    """the lists that wait on a decision: each Suggestions or Storage area with a row that counts ({area: n} counts),
    the ones from before the update (old, old_fix_areas) left out, in name order"""
    old = set(old or ())
    return sorted(str(a) for a, n in (counts or {}).items()
                  if FIX_TAB_OF.get(a, "suggestions") in DECIDE_TABS and _int(n) > 0 and a not in old)


def decide_count(counts, old=()):
    """how many lists wait on a decision (decide_areas), the one "to decide" number"""
    return len(decide_areas(counts, old))


def decide_noun(n):
    """the words after the "to decide" number: it counts lists, never rows (live review core-18, the owner's call
    2026-12-21: "17 to decide" beside "72 problems" read as 17 things)"""
    return f"{'list' if _int(n) == 1 else 'lists'} to decide"


def decide_words(n):
    """"1 list to decide", "17 lists to decide": every place that says the to decide number"""
    return f"{_int(n):,} {decide_noun(n)}"


def decide_by_tab(counts, old=()):
    """decide_areas counted by tab: {"suggestions": n, "storage": n}"""
    out = {t: 0 for t in DECIDE_TABS}
    for a in decide_areas(counts, old):
        out[FIX_TAB_OF.get(a, "suggestions")] += 1
    return out


def decide_href(counts, old=()):
    """where "N to decide" leads on To fix: Suggestions, or Storage ideas when only Storage has a list"""
    by = decide_by_tab(counts, old)
    return "/fix?tab=storage#to-decide" if by["storage"] and not by["suggestions"] else "/fix?tab=suggestions#to-decide"


def status_lists(st):
    """Status' one ordered list: Broken now (failing jobs and checks, unreachable apps, a
    failed Apply, a full disk: what stops the tool working), then To decide (To fix's rows, new release groups,
    suggestions, storage ideas), then one Plan and apply step when changes are staged. -> (broken, decide, n_decide,
    staged):
    broken and decide are lists of <li> html; every number is the one the linked page shows (To fix's counts, the Apps
    report, Changes' staged edits)."""
    tf = st.get("to_fix") or {}
    tc = tab_counts(tf)
    fl = st.get("fleet") or {}
    jobs = st.get("jobs") or {}
    # a "job failed" problem an older version raised for a report that only found something isn't broken (the
    # first start after the update closes it; until then it is left out here)
    problems = [p for p in st.get("problems") or [] if isinstance(p, dict) and p.get("key") and not (
        str(p["key"]).startswith("job failed: ") and job_found_something(str(p["key"])[len("job failed: "):],
                                                                         jobs.get(str(p["key"])[len("job failed: "):])))]
    used = set()                                  # problem keys said by a grouped row above them
    broken = []

    def row(cls, text, btns=""):
        # a row with a list (one library a line): its buttons beside it on a wide screen, under the list on a phone
        # (1.0.10, the owner's call), never squeezed beside it there
        cls += " tdl" if "class=vlist" in text or "class=sc-chips" in text else ""
        return f"<li class='{cls}'><span class=tdw>{text}</span><span class=tda>{btns}</span></li>"
    # 1.1.2 (R20-01): the whole config or the service first, on its own row, never folded under a library
    for p in problems:
        k = p["key"]
        if k not in CONFIG_LEVEL_ALERTS:
            continue
        used.add(k)
        body, btns = problem_html(k, p.get("msg") or "")
        broken.append(row("bad", f"<b>{_e(CONFIG_LEVEL_LEADS[k])}</b> <span class=mut>since "
                          f"{when_text(p.get('since'))}</span>{_lead_sep(body)}{body}", btns))
    # one app down is one row: the Apps check, the config check and Check for edits that failed because of it go
    # under it, with one Check again for all three
    errs = fl.get("connect_errors") or {}
    down = []           # 1.3.0 (X1-3): every app that can't be read, libraries first, is one row (apps_down_row)
    for lib in list(fl.get("unreachable") or [])[:20]:
        lib = str(lib)
        err = errs.get(lib) or ""
        tied = [p for p in problems if p["key"] not in used and down_tied(lib, p["key"], p.get("msg"), p.get("libs"))]
        tied += [{"key": f"job failed: {n}", "msg": j.get("summary")} for n, j in jobs.items()
                 if job_pill(n, j)[0] == "failed" and down_tied(lib, f"job failed: {n}", j.get("summary"))
                 and f"job failed: {n}" not in [p["key"] for p in tied]]
        used.update(p["key"] for p in tied)
        used.update(f"job:{p['key'][len('job failed: '):]}" for p in tied if p["key"].startswith("job failed: "))
        if any(p["key"] == "verify failed" for p in tied):
            used.add("job:verify")
        # the plain words lead in bold ("radarr isn't answering"), the fix and the exact error after them
        detail = error_html(error_words(err, lib=lib), strong=True) if err else (
            f"<b>{_e(lib)} isn't answering</b><span class=fixline>{unreachable_links([lib])}</span>")
        down.append((lib, detail, tied))
    if any(p["key"] == APP_DOWN_ALERT for p in problems):
        used.update(f"job:{n}" for n, j in jobs.items() if down_mark(j, back=False))
    for c in list(fl.get("clients_down") or [])[:10]:
        name = str(c.get("client") or "A download client")
        err = c.get("error") or ""
        app = client_card(name)
        tied = [p for p in problems if p["key"] not in used and (
            (p["key"] == "fleet problems" and "download client" in str(p.get("msg") or "")) or
            (p["key"].startswith("job failed: ") and name.lower() in str(p.get("msg") or "").lower()))]
        tied += [{"key": f"job failed: {n}", "msg": j.get("summary")} for n, j in jobs.items()
                 if job_pill(n, j)[0] == "failed" and name.lower() in str(j.get("summary") or "").lower()
                 and f"job failed: {n}" not in [p["key"] for p in tied]]
        used.update(p["key"] for p in tied)
        used.update(f"job:{p['key'][len('job failed: '):]}" for p in tied if p["key"].startswith("job failed: "))
        ew = error_words(err or "not answering", app)
        ew = ew if err else ew._replace(detail="")
        if ew.kind not in ERROR_WORDS:
            ew = ew._replace(head=f"{name} isn't answering", tail=": " + said_mid(ew.said) if err else "")
        down.append((name, error_html(ew._replace(head=ew.head.replace("It ", f"{name} ", 1) if ew.head.startswith("It ")
                                                  else ew.head), strong=True), tied))
    if down:
        broken.append(row("bad", apps_down_row(down, jobs), recheck_form()))
    ap = st.get("apply_failed")
    if not ap and st.get("apply_checked"):
        used.add("apply from the page failed")      # an older version's row for a check that failed (H-03)
    if ap:
        used.add("apply from the page failed")
        # the plain words first ("radarr answered with an error of its own"), arrtool's line as the exact error
        ew = error_words(re.sub(r"^(?:apply failed|APPLY FAILED):\s*", "", str(ap).strip(), flags=re.I))
        # its button is Run plan again, so the words end there too, not on "check again"
        ew = ew._replace(tail=ew.tail.replace("then check again.", "then run plan again."))
        nothing = apply_wrote_nothing(ap)          # 1.1.9: refused before a write
        found = apply_check_items(ap)
        # 1.0.9: what a check after Apply found, one thing a line, the exact line under them
        said_ = ((f"<span class=errp>Applied, but a check after it found {plural(len(found), 'thing')}:</span>"
                  + "".join(f"<span class=fixline>{_e(x if x[-1:] in '.!?:' else x + '.')}</span>" for x in found)
                  + error_detail_html(str(ap).strip())) if found else
                 error_html(ew._replace(head=said_mid(ew.head))))
        broken.append(row("bad", "<b>Apply failed</b>: " + said_ +
                          ("" if nothing else "<span class=fixline>Some changes may have gone through and others not.</span>") +
                          "<span class=fixline>Run plan again: it lists what is still different.</span>",
                          # review 6 (F2 5): the same pair as To fix's row, a button that acts, then a link that goes
                          post_form("/changes/plan", {}, "Run plan again", "small")
                          + " <a class='btn small' href='/changes#plan'>Changes →</a>"))
    ra = st.get("restored_after_apply")
    if ra:
        broken.append(row("warn", f"<b>{_e(ra.get('instance') or 'A library')} was restored</b> <span class=mut>"
                          f"{when_text(ra.get('at'))}</span>" + restore_config_note(ra.get("kept"),
                                                                                   ra.get("after_apply", True), True),
                          "<a class='btn small' href='/settings?tab=general#config-backups'>Config backups →</a>"
                          " <a class='btn small' href='/changes#plan'>Run plan →</a>"))
    now_failed = [p for p in problems if p["key"] not in used]
    now_failed += [{"key": "verify failed" if n == "verify" else f"job failed: {n}", "msg": j.get("summary")}
                   for n, j in sorted(jobs.items()) if f"job:{n}" not in used and job_pill(n, j)[0] == "failed" and
                   (j.get("enabled") or n == "verify") and not {f"job failed: {n}", "verify failed" if n == "verify" else ""}
                   & {p["key"] for p in problems}]
    for lib, ks in sorted(failed_while_down(now_failed, jobs, fl).items()):
        used.update(ks)
        used.update("job:verify" if k == "verify failed" else f"job:{k[len('job failed: '):]}" for k in ks)
        broken.append(row("bad", was_down_row(lib, ks, jobs), "<a class='btn small' href='/system/tasks'>Tasks →</a>"))
    # job failures with the same cause (one arr down) are one card, not ten; each job's own
    # Run again stays on Tasks
    fails = {}
    for p in problems:
        k = p["key"]
        if k.startswith("job failed: ") and k not in used and not (PROBLEM_AREA.get(k) and _int(tf.get(PROBLEM_AREA[k]))):
            fails.setdefault(k[len("job failed: "):], p.get("msg") or "")
    for n in sorted(jobs):
        j = jobs[n]
        if n not in fails and f"job:{n}" not in used and n != "verify" and j.get("enabled") \
                and job_pill(n, j)[0] == "failed" and not j.get("key_fixed"):
            fails[n] = j.get("summary") or ""
    # 1.1.2 (R20-12): while Setup still has its keys to save, a job that failed only because no key is saved yet is
    # not broken: one gray line says so, the jobs named
    if "every library reachable" in setup_left(st) or "config edited" in setup_left(st):
        nokey = sorted(n for n, m in fails.items() if _ERR_UNSET_RX.search(str(m or "")))
        if nokey:
            for n in nokey:
                fails.pop(n, None)
                used.update((f"job failed: {n}", f"job:{n}"))
            broken.append(row("dec", "<b>Setup isn't done</b>: jobs start once the keys are saved."
                              f"<span class='fixline mut vnames'>Waiting for a key: "
                              f"{name_chips(job_label(n)[0] for n in nokey)}</span>",
                              "<a class='btn small' href='/setup'>Setup →</a>"))
    for cause, names in _same_cause(fails):
        used.update(f"job failed: {n}" for n in names)
        used.update(f"job:{n}" for n in names)
        broken.append(row("bad", _same_cause_html(cause, names), _same_cause_btn(cause)))
    # review 6 (F1-13): jobs that failed on one app's refused key or one app down (Plex's key: its check and Leaving
    # Soon's sync) are one row, as an arr that is down is: its check's row leads, the others under it, never two reds
    for lead_k, others in _same_app_fails(problems, used):
        p = next(x for x in problems if x["key"] == lead_k)
        for k in [lead_k] + others:
            used.add(k)
            used.add(f"job:{k[len('job failed: '):]}")
        body, btns = problem_html(lead_k, p.get("msg") or "")
        labels = [job_label(k[len("job failed: "):])[0] for k in others]
        again = again_words(others, jobs)
        broken.append(row("bad", f"<b>{_e(alert_fix(lead_k)[0])}</b> <span class=mut>since "
                          f"{when_text(p.get('since'))}</span>{_lead_sep(body)}{body}"
                          f"<span class='fixline mut vnames'>Failed because of it too: {name_chips(labels)}</span>"
                          "<span class='fixline mut'>" + (_e(again) if "No schedule" in again else
                                                          ("It runs again at its" if len(labels) == 1 else
                                                           "They run again at their") + " next time once this is fixed.")
                          + "</span>", btns))
    for p in problems:
        k = p["key"]
        if k in used or (PROBLEM_AREA.get(k) and _int(tf.get(PROBLEM_AREA[k]))):
            continue                                # said by its own area's row below
        used.add(f"job:{k[len('job failed: '):]}" if k.startswith("job failed: ") else k)
        if k == "verify failed":
            used.add("job:verify")
        if PROBLEM_OF_JOB.get(k):                   # its job's own failed row would say the same again
            used.add(f"job:{PROBLEM_OF_JOB[k]}")
        body, btns = problem_html(k, p.get("msg") or "")
        # owner, 2026-12-19: queue cleaning's safety stop is amber, not red: the limit did its job and nothing was
        # removed (a red row teaches raising the limit to clear it). 1.1.3 (H-03): amber too for a config check that
        # couldn't reach a library right after an Apply that worked
        title = applied_alert_title(k, p.get("msg"))
        soft = k in AMBER_ALERTS or str(p.get("msg") or "").startswith(APPLIED_DOWN_LEAD)
        broken.append(row("warn" if soft else "bad", f"<b>{_e(title or alert_fix(k)[0])}</b> <span class=mut>"
                          f"since {when_text(p.get('since'))}</span>{_lead_sep(body)}{body}", btns))
    # a job that failed once (an open problem only from its second failure) is broken now all the same
    for n in sorted(jobs):
        j = jobs[n]
        if f"job:{n}" in used or not (j.get("enabled") or n == "verify") or job_pill(n, j)[0] != "failed" \
                or j.get("key_fixed"):              # a key saved and tested since: probably fixed
            continue
        body, btns = problem_html("verify failed" if n == "verify" else f"job failed: {n}", j.get("summary") or "")
        broken.append(row("bad", f"<b>{_e(job_label(n)[0])} failed</b>{_lead_sep(body)}{body}", btns))
    if _int(tf.get("health")):
        broken.append(row("bad", f"<b>{_e(FIX_AREAS['health'])}</b> <b class=tn>{_int(tf['health'])}</b>",
                          "<a class='btn small' href='/fix?area=health'>Open →</a>"))
    pe = (fl.get("prowlarr") or {}).get("health_errors") or []
    if pe:
        broken.append(row("bad", f"<b>Prowlarr health</b>: {', '.join(health_html(h) for h in pe)}",
                          "<a class='btn small' href='/indexers#ix-health'>Indexers →</a>"))
    sweep_on = bool((st.get("sweep") or {}).get("enabled") or (st.get("sweep") or {}).get("state") in ("running",
                                                                                                       "waiting"))
    for g in st.get("guards") or []:
        if isinstance(g, dict) and g.get("state") == "wait" and str(g.get("guard") or "").startswith(("cache", "disk")):
            if guard_not_set_up(g):
                # a path that was never set (or can't be read) is a setup gap, not a full disk; it matters only to
                # the upgrade search
                if sweep_on:
                    broken.append(row("dec", f"<b>{_e(str(g.get('guard')).capitalize())} check not set up</b>: "
                                      f"{_e(guard_gap_words(g))}",
                                      f"<a class='btn small' href='{GUARD_SETUP_HREF}'>Set it up →</a>"
                                      if str(g.get("guard")) in HOST_GUARD_ROWS else
                                      "<a class='btn small' href='/search#safety'>Safety checks →</a>"))
                continue
            broken.append(row("bad", f"<b>Disk nearly full</b>: {_e(g.get('detail') or g.get('guard'))}. The upgrade "
                              "search waits until there is room again (the mover frees the cache).",
                              "<a class='btn small' href='/search#safety'>Safety checks →</a>"))
    bb = fl.get("cloudflare") or {}
    if bb.get("error"):
        broken.append(row("bad", f"<b>Cloudflare cache</b>: {_e(friendly_error(bb['error']))}",
                          "<a class='btn small' href='/apps#other-apps'>Open Apps →</a>"))
    # the To fix tabs with To fix's own counts. Problems is the sidebar badge's number (both leave out the checks from
    # before the update: old_problem_areas); open alerts and
    # arr health errors are said under Broken now, so their areas get no second row here
    # a tile's title and its count on one line: the count right-aligned, so a long title wraps beside it
    def head(href, name, n):
        return f"<span class=dhd><a href='{href}'>{_e(name)}</a> <b class=tn>{n}</b></span>"
    mc = st.get("misscored") if isinstance(st.get("misscored"), dict) else {}
    # the mis-scored row counts To fix's rows; the files they stand for go under it, as every page words them
    # a check whose last result an older version made is left out of the total (its rows are said apart, gray,
    # with Check again): the update may judge them differently (1.2)
    old = old_problem_areas(tf, jobs.get)
    # a Suggestions or Storage list from before the update is left out of To decide the same way (To fix's tabs: A7)
    old_dec = old_fix_areas(tf, jobs.get, ("suggestions", "storage"))
    shown = sorted(((a, _int(n)) for a, n in tf.items()
                    if FIX_TAB_OF.get(a) == "problems" and a not in OLD_NEVER and _int(n) and a not in old),
                   key=lambda x: problem_rank(x[0]))
    probs = [row("dec prob", head(f"/fix?area={_e(a)}", FIX_AREAS.get(a, a), n)
                 + (f" <span class='mut dsub'{data_counts(files=mc.get('files'), groups=mc.get('groups'))}>"
                    f"{_e(mismatch_count_words(mc))}</span>"
                    if a == "misscored" and _int(mc.get("files")) else ""))
             for a, n in shown]
    probs = todo_row_widths(probs)
    olds, soon = [], 0
    for a, n in sorted(((a, _int(n)) for a, n in tf.items() if (a in old or a in old_dec) and _int(n)),
                       key=lambda x: (x[0] in old_dec, problem_rank(x[0]))):
        job = fix_check_job(a, jobs.get)
        j = jobs.get(job) or {}
        soon += bool(j.get("due_again") or j.get("queued") or j.get("running"))
        btn = run_now_cell(job, j, "/", "Check again", "small") or (
            f"<span class=mut>runs again {when_text(j.get('next'), future=True)}</span>" if j.get("next") else
            # its check is off: where it is turned on, never a row with no way to make it current (A7)
            f"<a class='btn small' href='/system/tasks#job-{_e(job)}'>Turn its check on →</a>"
            if j and j.get("enabled") is False else "")
        olds.append(row("old", f"<span class=dhd><a href='/fix?area={_e(a)}'>{_e(FIX_AREAS.get(a, a))}</a> "
                               f"<b class='tn mut'>{n}</b></span> <span class='mut dsub'>from before the update, made "
                               "with that version's rules: not counted until it runs again</span>", btn))
    decide = []
    tc_dec = {t: tc[t] - sum(_int(tf.get(a)) for a in old_dec if FIX_TAB_OF.get(a, "suggestions") == t)
              for t in ("suggestions", "storage")}
    for t in ("suggestions", "storage"):
        if tc_dec[t]:
            areas = [(a, _int(n)) for a, n in tf.items() if FIX_TAB_OF.get(a, "suggestions") == t and _int(n)
                     and a not in old_dec]
            # review 7 (2): To fix's own order for this tab (decisions first on Suggestions), not by count alone
            areas.sort(key=lambda x: fix_area_rank(t, x[0], dict(areas), old_dec))
            # each area and its count on its own line under the tile's title, not one run-on sentence
            # (a hidden comma between them, so a screen reader doesn't run them together)
            # each area a row of its own, its count right-aligned, so a wrapped name reads as one row
            # each one a link to its own rows, and "N more" to the whole tab (3.F39)
            parts = [f"<span class=dl><a href='/fix?area={_e(a)}'>{_e(FIX_AREAS.get(a, a))}</a></span> "
                     f"<span class=dn>{n}</span>" for a, n in areas[:4]] + (
                # R2 S05-12: "7 more lists" and their items beside it, never a count of lists among item counts
                [f"<span class=dl><a href='/fix?tab={t}'>{plural(len(areas) - 4, 'more list')}</a></span> "
                 f"<span class=dn>{sum(n for _a, n in areas[4:]):,}</span>"] if len(areas) > 4 else [])
            inside = "<span class=sr>, </span>".join(f"<span class=nw>{x}</span>" for x in parts)
            decide.append(row("dec tdc", head(f"/fix?tab={t}", FIX_TABS[t][0], tc_dec[t])
                                         + (f" <span class='mut dsub'>{inside}</span>" if inside else "")))
    if len(decide) == 1:
        decide[0] = decide[0].replace("<li class='dec tdc'>", "<li class='dec tdc tdc1'>", 1)
    counts = {"problems": tc["problems"] - sum(_int(tf.get(a)) for a in old), "decide": decide_count(tf, old_dec), "decide_items": tc_dec["suggestions"] + tc_dec["storage"],
              "decide_href": decide_href(tf, old_dec),
              "said_above": _int(tf.get("problem")) + _int(tf.get("health")), "old": olds,
              "old_soon": soon,
              # one check that holds more than half of the problems is said in the heading (it can swamp the rest)
              "one_check": next(((a, n) for a, n in shown if len(shown) > 1 and n * 2 > sum(x for _, x in shown)
                                 and n >= PROBLEM_ONE_CHECK_MIN), None)}
    return broken, probs, decide, counts, _int(st.get("pending_changes"))


def _lead_sep(body):
    """what goes between a Broken now row's bold title and its body: ": " before a sentence, a space before lines
    that start on a line of their own (the config check's "These libraries don't match the plan yet:"), so the
    title never ends in a colon with nothing after it (review 7, 16)"""
    return " " if str(body).startswith(("<span class=vhead>", "<span class=vlist>", "<span class=vrow>")) else ": "


def todo_row_widths(rows):
    """Status' Problems tiles on one grid (review 3, C16): three a row on a wide screen (6 columns, each tile 2), two a
    row below that. Every tile is one cell wide (review 6: a last tile stretched over two cells read as bigger than the
    rest; a short last row leaves its cells empty). Only a tile with no other beside it takes the row: one alone (w6,
    and w2 below 1280 px, as To decide's lone tile does), two in all sharing it (w3).
    rows: the "<li class='dec prob'>" strings, in order"""
    cls = {1: "w6 w2", 2: "w3"}.get(len(rows))
    return [r.replace("<li class='dec prob'>", f"<li class='dec prob {cls}'>", 1) for r in rows] if cls else list(rows)


# Status' Problems and To fix's Problems tab, most important first: downloads stuck, files that won't play, loops,
# then the rest
PROBLEM_ORDER = ("problem", "health", "notify", "queue", "decode", "loops", "misscored", "drift", "usenet", "safety", "import",
                 "language", "mislabeled-remux")
PROBLEM_ONE_CHECK_MIN = 10


def problem_rank(a):
    """the place of a Problems area in PROBLEM_ORDER. Review 6 (F1-10): Status' tiles and To fix's Problems tab (its
    sections, chips and headline) both follow it, so the two pages list one problem list one way"""
    return PROBLEM_ORDER.index(a) if a in PROBLEM_ORDER else len(PROBLEM_ORDER)


def restore_config_note(kept=None, after_apply=True, lines=False):
    """what a Restore… leaves alone, on its confirm page and on Status after it: Optimizearr's own config (HTML).
    after_apply: the backup was taken before an Apply ("this Apply's changes"); else said for any backup. lines: each
    sentence on a line of its own (a span.fixline each, for a Status row: 1.0.9 item 17)"""
    names = [str(x) for x in kept or [] if x][:4]
    link = ("<a href='/settings?tab=general#config-backups'>Settings → General → Config backups</a>"
            + (f" ({_e(', '.join(names))})" if names else ""))
    if after_apply:
        said = ["Restore puts Radarr/Sonarr back, but your config still asks for this Apply's changes (rank-moves.json, "
                "instances.json).", f"Roll the config back too on {link}, or stage the moves back on Changes.",
                "Until one of those is done, the nightly config check fails and the upgrade search waits."]
    else:
        said = ["Restore puts Radarr/Sonarr back as the backup has it. Your config (rank-moves.json, instances.json) "
                "doesn't change.", f"If it asks for something the backup lacks, roll the config back too on {link}, "
                "or stage the moves back on Changes.",
                "Until the two match, the nightly config check fails and the upgrade search waits."]
    return "".join(f"<span class=fixline>{x}</span>" for x in said) if lines else " ".join(said)


# setup steps Setup lists but never counts: an optional step never keeps setup open, nor the banner, the sidebar's
# count, Status' verdict or its tiles (1.0.7: a finished install stays "All good" when a new optional step appears)
SETUP_OPTIONAL = ("phone alerts",)


def setup_counted(cl, na=None):
    """the checklist rows Setup counts: not the ones not needed here, not the optional ones"""
    na = na or {}
    return [x for x in cl or [] if isinstance(x, (list, tuple)) and len(x) >= 2 and x[0] not in na
            and x[0] not in SETUP_OPTIONAL]


def setup_left(st):
    """the setup steps still open that apply here (Setup's count), in Setup's order; [] once setup is done or when no
    checklist was built. An optional step (SETUP_OPTIONAL) is never among them"""
    return [x[0] for x in setup_counted(st.get("checklist"), st.get("setup_na")) if not x[1]]


def _nw_join(parts):
    """the verdict's side counts, each kept whole on one line with the dot before it ("26 to decide" never breaks
    after "26", and a line never ends on a lone dot)"""
    return " ".join(f"<span class=nw><span class=vdot>· </span>{_e(x)}</span>" for x in parts)


# 1.1.2 (owner, 2026-12-21, decision 6): Status' verdict is its one line of counts, each a link to its place on To fix
STATUS_HREF_BROKEN = "/fix?tab=problems#problem"
STATUS_HREF_PROBLEMS = "/fix?tab=problems"
STATUS_HREF_STAGED = "/changes#plan"


def _vlink(href, inner):
    """one count in Status' verdict as a link to its place (inner: HTML the caller built and escaped)"""
    return f"<a class=vlk href='{_e(href)}'>{inner}</a>"


def _nw_join_links(parts):
    """_nw_join for (words, href) pairs: each count a link, kept whole on one line with the dot before it"""
    return " ".join(f"<span class=nw><span class=vdot>· </span>{_vlink(h, _e(x))}</span>" for x, h in parts)


def part2_words(st):
    """1.1.3 (U3-02): between the first Apply's two parts, what to do now ("" when it isn't there)"""
    pw = st.get("apply_waiting") if isinstance(st.get("apply_waiting"), dict) else None
    if not pw:
        return ""
    return (f"{PART1_DONE}. {PART1_NEXT} " +
            ("The plan for part 2 is running now (it only reads)." if pw.get("planning") else
             "That plan is ready: read it on Changes, then press Apply." if pw.get("ready") else
             "Run plan on Changes, read it, then press Apply."))


def setup_next_line(st):
    """5.1: the hero's first line while setup has steps left: "Next step: <step> →", said as the way to turning the
    upgrade search on (HTML; '' when setup is done, was not built, or its steps are all not needed here)"""
    left = setup_left(st)
    if not left:
        return ""
    cl = setup_counted(st.get("checklist"), st.get("setup_na"))
    done = sum(1 for x in cl if x[1])
    # between the first Apply's two parts, finishing it comes first
    nxt = "VERIFY PASSED" if st.get("apply_waiting") and "VERIFY PASSED" in left else left[0]
    stopped = sweep_stopped_word(st.get("sweep"))
    why = (f"the upgrade search is on but {'stopped on an error' if stopped == 'error' else stopped}: Upgrade search says why" if nxt == "sweep enabled" and stopped else
           # 1.1.1: never a push to turn it on right away; its preview and the held list come first
           "this one turns the upgrade search on, when you're ready: Upgrade search's preview lists what it would "
           "search first" if nxt == "sweep enabled" else
           part2_words(st) if nxt == "VERIFY PASSED" and st.get("apply_waiting") else
           f"{plural(len(left), 'step')} left before the upgrade search turns on" if "sweep enabled" in left else
           f"{plural(len(left), 'step')} left")
    why = f"<span class=nw>{_e(why)}</span>" if len(why) < 16 else _e(why)    # "3 steps left" never splits (R7)
    return (f"<p class=nextstep><b>Next step:</b> <a href='{_e('/search' if nxt == 'sweep enabled' and stopped else SETUP_STEP_PAGE.get(nxt, '/setup'))}'>"
            f"{_e(SETUP_STEPS.get(nxt, (nxt,))[0])} →</a> <span class=mut>{why} "
            f"<span class=nw{data_counts(done=done, steps=len(cl), left=len(left))}>(Setup: {done} of {len(cl)} "
            "done)</span> <span class=nw>· <a href='/setup'>all steps</a></span></span></p>")


def setup_next_inline(st):
    """the next setup step as a short link inside a verdict, only while the hero's own Next step line is hidden (Hide
    on the Setup banner): then nothing else on Status names it ('' otherwise, or when no step is left)"""
    left = setup_left(st) if st.get("setup_hidden") else []
    if not left:
        return ""
    return (f" Next: <a href='{_e(SETUP_STEP_PAGE.get(left[0], '/setup'))}'>"
            f"{_e(SETUP_STEPS.get(left[0], (left[0],))[0])} →</a>")


def broken_red_amber(broken):
    """status_lists' broken rows as (red, amber): owner, 2026-12-19, a red number counts red items only. The amber
    rows (AMBER_ALERTS, a library restored after Apply: a stop that worked, nothing is broken) are said with the
    Problems on Status and counted with them, never in a red count"""
    amber = [r for r in broken if str(r).startswith("<li class='warn")]
    return [r for r in broken if not str(r).startswith("<li class='warn")], amber


def problem_split(broken, counts):
    """(broken now, more problems): the one count Status' verdict, the sidebar's To fix badge and To fix's headline
    say (1.0.5). Each item counted once: the open alerts and arr health errors among To fix's Problems are rows of
    Broken now, so "more problems" counts only the rest, the cards under it. Broken now counts its red rows only; its
    amber ones (broken_red_amber) count with the more problems, amber. broken, counts: status_lists'"""
    n_prob = _int(counts.get("problems"))
    above = min(_int(counts.get("said_above")), n_prob) if broken else 0
    red, amber = broken_red_amber(broken)
    return len(red), max(0, n_prob - above) + len(amber)


def status_split(st):
    """problem_split of Status' own lists for st (Service.status())"""
    broken, _p, _d, counts, _s = status_lists(st)
    return problem_split(broken, counts)


def split_words(split):
    """"9 broken now, 11 more problems" / "11 problems" / "" for a (broken now, more problems) pair"""
    b, m = (_int(x) for x in split)
    return ", ".join(([f"{b} broken now"] if b else []) +
                     ([plural(m, "more problem") if b else plural(m, "problem")] if m else []))


def problems_age_words(st, probs=True):
    """R2 S05-16, S10-08: Status' Problems header's words beside its number (HTML): what it counts and how old the
    checks behind it are ("things to fix · from checks up to 10 hours old"), and the checks that missed their runs
    (missed_runs) with the way to see them. Never "wrong now": a report can be days old. probs: False while nothing is
    counted: only the missed runs are said"""
    jobs = (st or {}).get("jobs") or {}
    now = local_dt((st or {}).get("now"))
    names = {fix_check_job(a, lambda n_: jobs.get(n_)) for a in FIX_TABS["problems"][1]} - {None}
    lasts = [local_dt(jobs[n].get("last")) for n in names if isinstance(jobs.get(n), dict) and jobs[n].get("last")]
    lasts = [d for d in lasts if d]
    said = "things to fix"
    if lasts and now:
        try:
            h = max(0.0, (now - min(lasts)).total_seconds() / 3600)
        except (TypeError, OverflowError):
            h = None
        if h is not None:
            said += f" · from checks up to {search_age_words(h) if h >= 1 else 'an hour'} old"
    late = missed_runs(st)
    if not late:
        return _e(said) if probs else ""
    return _e(f"{said} · " if probs else "") + _e(missed_words(len(late))) + ": " + missed_link(len(late))


def missed_link(n):
    return f"<a href='{_e(page_url('/system/tasks', show='missed'))}'>see {'it' if n == 1 else 'them'} on Tasks</a>"


def step_update_words(st):
    """1.1.3 (B1): the Plan and apply step names an update's new formats too (one plan and one Apply cover both), so
    the update note leaves its own plan line out (after_update_html planned=True)"""
    au = st.get("after_update")
    return f" and {_e(au.get('version'))}'s changes" if isinstance(au, dict) and au.get("plan") else ""


OLD_ROWS_SHOWN = 2


def old_lists_html(rows, soon=None):
    """Status' lists from before the update, as list items: their rows, or with more than OLD_ROWS_SHOWN one line that
    opens to them (each keeps its Check again). soon: how many of their checks are running, queued or due by themselves"""
    rows = list(rows or [])
    if not rows:
        return []
    head = "<li class=th>From before the update <span class=mut>not counted above</span></li>"
    if len(rows) <= OLD_ROWS_SHOWN:
        return [head + "".join(rows)]
    # 1.1.3 (STATUS-1): "by themselves" only while the service has them queued
    how = ("checked again by themselves, then counted" if _int(soon) >= len(rows) else
           f"{_int(soon)} checked again by themselves, the others when their check next runs" if _int(soon) else
           "counted once their checks run again")
    return [head + f"<li class='old oldfold'><details><summary>{plural(len(rows), 'list')} from the older version "
            f"<span class=mut>{how}</span></summary>"
            f"<ol class=todo>{''.join(rows)}</ol></details></li>"]


def press_cut_html(rows):
    """1.2.9 (C10-1): the presses the last stop cut off, as list items: "Replace file of X was cut off when Optimizearr stopped (pressed
    14:02)."""
    out = []
    for e in rows or []:
        n, i = e.get("instance"), _int(e.get("item"))
        t = _e(e.get("title") or "")
        t = f"<a href='{_e(page_url('/title', lib=n, id=i))}'>{t or 'its title'}</a>" if n and i else t
        out.append(f"<li><b>{_e(e.get('name') or 'A button')}</b>{' of ' + t if t else ''} was cut off when Optimizearr stopped "
                   f"(pressed {_e(short_when(local_dt(e.get('at'))))}). It may be half done: look before you press it again. "
                   + post_form("/fix/ignore", {"id": press_cut_id(e), "days": "forever"}, "Hide", "small",
                               aria=f"Hide this line: {str(e.get('name') or 'a button')[:80]}") + "</li>")
    return "".join(out)


def sweep_held_long(st):
    """1.2.10 (X1-1): "there was no upgrade search for 30 hours", when it is on and something held it all that time
    (held_since, Service._note_hold) for over SWEEP_STALL_H; "" else. Never for the owner's own stop, Report only, quiet
    hours, a day limit or nothing to search. The age is the last search's: never "held for" """
    sw = st.get("sweep") or {}
    now, since = local_dt(st.get("now")), local_dt(sw.get("held_since"))
    if sw.get("enabled") is not True or sweep_report_only_now(sw) or not now or not since or \
            (now - since).total_seconds() <= SWEEP_STALL_H * 3600 or \
            setup_waiting(((st.get("jobs") or {}).get("verify") or {}).get("summary")) == "none":
        return ""
    sn = sweep_now(st)
    if not (sn["check_config"] or sn["word"] in ("held", "error", "waiting on a safety check")) or \
            sn["age_h"] is not None and not sn["stalled"]:
        return ""
    # with no search in the history's tail: "yet" only when nothing else knows of one either
    return "there was no upgrade search " + (f"for {sn['age']}" if sn["age"] else "for over a day" if sw.get("searches") or
                                             _int(sw.get("done")) else "yet")


def needs_you_html(st, hide=False):
    """Status' one answer to "is everything OK?": a verdict that counts exactly the list under it (Broken now,
    Problems, To decide, the Plan and apply step), and the list. Problems is the sidebar badge's number and To decide
    is To fix's Suggestions and Storage ideas. Green "All good" only when nothing is broken, nothing is wrong,
    nothing waits for a decision, nothing is staged and no Problems list is from before the update (then "Nothing
    new", neutral: those lists aren't counted, and aren't known to be fine either).
    hide: the Setup banner below is left out (R6), so the hero's Next step line carries its Hide button"""
    broken, probs, decide, counts, staged = status_lists(st)
    n_dec = counts["decide"]
    # owner, 2026-12-19: Broken now holds and counts the red rows; an amber one (queue cleaning's safety stop) leads
    # the Problems and counts there, so it never makes the verdict, the header or a badge red
    red, amber = broken_red_amber(broken)
    n_more = problem_split(broken, counts)[1]
    waiting = _int(st.get("plan_waiting"))
    strip = st.get("strip") or {}
    gauge = ""                 # 1.0.8 (F4): the x265 share is a tile like the others now (status_tiles)
    jobs = st.get("jobs") or {}
    ran = library_checked(jobs)
    late, quiet, said_late = missed_runs(st), sweep_held_long(st), False
    # 1.1.2 (owner, 2026-12-21, decision 6): the verdict is Status' one line of counts ("2 broken now · 124 more
    # problems · 20 to decide"), each a link to its place on To fix; the Problems and To decide lists are To fix's
    # own (this reverses Round 6's "Status keeps Problems"). To decide counts lists, each once (decide_count)
    dec_href = counts.get("decide_href") or "/fix?tab=suggestions#to-decide"
    parts = ([(f"{len(red)} broken now", STATUS_HREF_BROKEN)] if red else []) + (
        [(plural(n_more, "more problem") if red else plural(n_more, "problem"), STATUS_HREF_PROBLEMS)]
        if n_more else []) + ([(decide_words(n_dec), dec_href)] if n_dec else []) + (
        [(f"{plural(staged, 'change')} staged", STATUS_HREF_STAGED)] if staged else [])
    if red:
        cls = "bad"
        verdict = (f"<b>{_vlink(STATUS_HREF_BROKEN, f'<span class=nw><em>{len(red)}</em> broken now</span>')}</b>" +
                   (f" <span class=vsub>{_nw_join_links(parts[1:])}</span>" if parts[1:] else ""))
    elif n_more:
        # (with no Broken now row n_more is n_prob: problem_split leaves nothing out)
        cls = "warn"
        word = "problem" if n_more == 1 else "problems"
        verdict = (f"<b>{_vlink(STATUS_HREF_PROBLEMS, f'<span class=nw><em>{n_more}</em> {word}</span>')}</b>" +
                   (f" <span class=vsub>{_nw_join_links(parts[1:])}</span>" if parts[1:] else ""))
    elif n_dec:
        cls = "warn"
        verdict = (f"<b>{_vlink(dec_href, f'<span class=nw><em>{n_dec:,}</em> {decide_noun(n_dec)}</span>')}</b> <span class=vsub>"
                   "Nothing is broken."
                   + (f" · <span class=nw>{_vlink(STATUS_HREF_STAGED, _e(plural(staged, 'change')) + ' staged')}</span>"
                      if staged else "") + "</span>")
    elif staged:
        cls = "info"
        verdict = (f"<b><span class=nw><em>{plural(staged, 'change')}</em> staged</span></b> <span class=vsub>Nothing is broken; "
                   "they wait for Plan and apply.</span>")
    elif waiting and ran:
        cls = "info"
        verdict = (f"<b>A plan is ready</b> <span class=vsub>Nothing is broken; {plural(waiting, 'change')} wait for "
                   "you to read them and Apply.</span>")
    elif jobs and not ran:
        cls = "warn"
        busy = sum(1 for j in jobs.values() if isinstance(j, dict) and (j.get("running") or j.get("queued")))
        verdict = ("<b>Not checked yet.</b> <span class=vsub>The library audit, the Apps check and the config check "
                   "haven't finished yet, so there is nothing to report"
                   + (f" ({busy} running or queued now)" if busy else "") + "." + setup_next_inline(st) + "</span>")
    elif setup_left(st):
        # nothing broken, but setup steps that apply here are still open: not "All good" yet
        left = setup_left(st)
        cls = "info"
        verdict = (f"<b>Setting up: <span class=nw><em>{len(left)}</em> {'step' if len(left) == 1 else 'steps'} "
                   "left.</span></b> <span class=vsub>Nothing is broken."
                   + (setup_next_inline(st) or " The next step is the line above.") + "</span>")
    elif counts.get("old"):
        # the only Problems rows left are from before the update: not counted, but not "All good" either
        n_old = len(counts["old"])
        cls = "info"
        verdict = ("<b>Nothing new.</b> <span class=vsub>" + (
            "1 list on To fix is from before the update and not counted: Check again below, or it runs again on its "
            "own." if n_old == 1 else
            f"{n_old} lists on To fix are from before the update and not counted: Check again on each below, or they "
            "run again on their own.") + "</span>")
    elif late or quiet:
        # 1.2.10 (X1-1): nothing is broken, but nothing looked either: not "All good". (Why the search is held is said in
        # its own card under the tiles, sweep_status_line)
        cls, said_late = "warn", True
        find = "<a class=nw href='/search'>Upgrade search</a>" if quiet else ""
        verdict = "<b>Nothing is broken, but " + (missed_words(len(late)) if late else _e(quiet)) + (
            ".</b> <span class=vsub>" + (missed_link(len(late)).replace(">see ", ">See ") + "." if late else find)
            + (f" And {_e(quiet)}: {find}" if late and quiet else "") + "</span>")
    elif st.get("press_cut"):
        cls = "warn"
        verdict = "<b>Look at this.</b> <span class=vsub>Nothing else is waiting for you.</span>"
    else:
        cls = "ok"
        day = st.get("sweep_day") or {}
        ok = sum(1 for n, j in jobs.items() if j.get("enabled") and job_pill(n, j)[0] in ("ok", "findings", "counted"))
        bits = ([f"{plural(ok, 'job')} OK"] if ok else []) + (
            [plural(_int(day.get("grabs")), "grab") + " in 24 h"] if _int(day.get("grabs")) else []) + (
            ["{} saved in 30 days{} (change in free space: {}, Recycle Bins: {})".format(
                saved_words(strip["saved_gb_30d"]), f" without {plural(len(gone), 'library', 'libraries')} not read by the last check"
                if (gone := _strs(strip.get("saved_without"))) else "", *arrtool.space_beside_short(st.get("space_beside"), 30))]
            if strip.get("saved_gb_30d") else [])
        # 1.2.9 (X1-2): last night in one sentence, with Last night's words; the space saved has its own tile
        verdict = "<b>All good.</b> <span class=vsub>" + (str(st.get("last_night") or "") or _e(
            " · ".join(bits) if bits else "Nothing is waiting for you.")) + "</span>"
    # 5.1: while setup has steps left, its next one leads the hero (Hide on the banner hides it too)
    lead = "" if cls == "ok" or st.get("setup_hidden") else setup_next_line(st)
    # 1.1.3 (B1): Status has one green button, on its first next step: setup's (the line above, styled there), else
    # the Plan and apply step here, else the update note's own (after_update_html, main=)
    pri = "btn small" if lead else "btn pri"
    items = []
    if st.get("press_cut"):
        items.append(press_cut_html(st["press_cut"]))
    if red:
        items.append(f"<li class='th bad'>Broken now <b>{len(red)}</b></li>" + broken_rows_html(red))
    if amber:
        # the amber rows (a stop that worked) keep their own buttons here; counted with the problems in the verdict
        items.append(f"<li class='th prob'>{_e(fix_stops_label(amber))} <b>{len(amber)}</b></li>" + "".join(amber))
    if len(counts.get("old") or []) <= OLD_ROWS_SHOWN:
        items += old_lists_html(counts.get("old"), counts.get("old_soon"))
    # 1.2.3 (FIRST-5): before the first full Apply the line above is that very step: said once
    if waiting and not staged and not (lead and st.get("first_day") and "/changes'>" in lead):
        # the wizard's first plan (or any plan made and not applied) is the step the About text names
        items.append(f"<li class=th>{'After that' if items or lead else 'Next step'}</li><li class=step><span class=tdw>"
                     "<b>Plan and apply</b>: the plan "
                     f"({plural(waiting, 'change')}) is ready to read.<span class=ln>Nothing is changed until Apply is "
                     f"pressed and confirmed.</span></span><span class=tda><a class='{pri}' href='/changes#plan'>Read the plan →</a>"
                     "</span></li>")
    ready = st.get("plan_ready") if isinstance(st.get("plan_ready"), dict) else {}
    if staged and _int(ready.get("changes")):
        # 1.1.3 (OPS-9): the plan holds them already: say how much Apply changes, not the staged count alone
        items.append(f"<li class=th>{'After that' if items or lead else 'Next step'}</li><li class=step><span class=tdw>"
                     f"<b>The plan is ready</b>: {plural(staged, 'staged change')}{step_update_words(st)}, "
                     f"{plural(_int(ready['changes']), 'change')} in {plural(_int(ready.get('libraries')), 'library', 'libraries')}."
                     "<span class=ln>Read it, then Apply. Nothing is changed until Apply is pressed and confirmed.</span>"
                     f"</span><span class=tda><a class='{pri}' href='/changes#plan'>Read the plan →</a></span></li>")
    elif staged:
        items.append(f"<li class=th>{'After that' if items or lead else 'Next step'}</li><li class=step><span class=tdw>"
                     "<b>Plan and apply</b> the "
                     f"{plural(staged, 'staged change')}{step_update_words(st)}.<span class=ln>The plan shows what each change would do in Radarr/Sonarr."
                     "</span><span class=ln>Nothing is changed until Apply is pressed and confirmed.</span></span><span class=tda><a "
                     f"class='{pri}' href='/changes#plan'>Plan and apply →</a></span></li>")
    if len(counts.get("old") or []) > OLD_ROWS_SHOWN:
        # after the next step: right after an update nearly every list is one of these, and a wall of the same row
        # hid the page's one green button
        items += old_lists_html(counts["old"], counts.get("old_soon"))
    if broken and st.get("problems"):
        items.append("<li class='foot mut'>" + (
            "Each open problem was pushed once (reminders after 24 h and 72 h). A resolved message follows when its "
            "check passes again." if st.get("notify_on") else
            "No notifications are set up: <a href='/settings?tab=notifications'>Settings → Notifications</a> sends these "
            "to your phone.") + "</li>")
    more = f"<ol class=todo>{''.join(items)}</ol>" if items else ""
    # R2 S05-16: checks that missed their runs are said under the verdict (the counts may be old), with where to look
    if late and not said_late:
        more = f"<p class='mut vage'>{problems_age_words(st, probs=bool(n_more or n_dec))}</p>" + more
    if lead and hide:
        lead = f"<div class=nsrow>{lead}{setup_hide_form(short=True)}</div>"
    if cls == "ok":            # S3: nothing needs you, said with the all-clear card
        return (f"<section class='needs hero ok allclear' role=status>{_ALLCLEAR_TICK}<div class=hmain>"
                f"{lead}<p class=verdict>{verdict}</p>{more}</div>{gauge}</section>")
    vc = data_counts(broken=len(red), problems=n_more, decide=n_dec)
    return (f"<section class='needs hero {cls}{' haslist' if more else ''}'><div class=hmain>{lead}<p class=verdict{vc}>{verdict}</p>{more}</div>"
            f"{gauge}</section>")


def summary_look(fl):
    """apps_look from the fleet summary alone (a status built without the report): unreachable, then each library
    with problems or warnings, as Apps lists them"""
    probs = ([("unreachable", "couldn't be read: " + ", ".join(str(n) for n in fl.get("unreachable") or []))]
             if fl.get("unreachable") else [])
    for r in fl.get("rows") or []:
        bits = ([plural(len(r["health_errors"]) + r["danger"], "problem")] if r["health_errors"] or r["danger"]
                else []) + ([plural(_int(r.get("health_warnings")) + _int(r.get("warn")), "warning")]
                            if _int(r.get("health_warnings")) + _int(r.get("warn")) else [])
        if bits:
            probs.append((f"i-{r['instance']}", f"{r['instance']}: {', '.join(bits)}"))
    pe = (fl.get("prowlarr") or {}).get("health_errors") or []
    if pe:
        probs.append(("prowlarr", "Prowlarr: " + plural(len(pe), "problem")))
    probs += [("clients", f"{c.get('client') or 'A download client'}: not read") for c in fl.get("clients_down") or []
              if isinstance(c, dict)]
    probs += [("clients", f"{c}: {sev_count_words(b, w)}") for c, b, w in fl.get("clients_look") or []]
    if (fl.get("cloudflare") or {}).get("error"):
        probs.append(("other-apps", "Cloudflare cache: not read"))
    ix = _int((fl.get("prowlarr") or {}).get("indexers"))      # said apart, as Indexers' own badge (M28)
    bad = bool(fl.get("unreachable") or fl.get("clients_down") or (fl.get("prowlarr") or {}).get("health_errors")
               or any(b for _c, b, _w in fl.get("clients_look") or [])
               or (fl.get("cloudflare") or {}).get("error")) or any(
        r["health_errors"] or r["danger"] for r in fl.get("rows") or [])
    return probs, bad, ix


APPS_READ_ONLY = ("lidarr", "readarr", "whisparr")      # read-only apps: a problem there ranks after the others


def apps_worst(probs, fl, bad):
    """2.3: the row the Apps tile names and links to: the one that made it red. Errors first (a library not
    read, then the first problem or not-read row), a read-only app's (Lidarr's) after the rest; the app's own health
    errors the Apps list doesn't carry (Prowlarr, a download client, the Cloudflare cache) are named from the summary.
    With only warnings left it is the first warning. -> (anchor, text)"""
    if not bad:
        return probs[0]
    ro = {f"i-{r['instance']}" for r in fl.get("rows") or [] if r.get("app") in APPS_READ_ONLY}
    sev = re.compile(r"not reachable|couldn't be read|not read|\bproblems?\b")
    errs = sorted(((str(p[0]) in ro, n, p) for n, p in enumerate(probs) if sev.search(str(p[1]))),
                  key=lambda x: x[:2])
    if errs and not errs[0][0]:
        return errs[0][2]
    # an error the list left out (read from the summary): Prowlarr, a client, the Cloudflare cache
    pe = (fl.get("prowlarr") or {}).get("health_errors") or []
    if pe:
        return ("prowlarr", "Prowlarr: " + plural(len(pe), "problem"))
    for c in fl.get("clients_down") or []:
        return ("clients", f"{c.get('client') or 'A download client'}: not read")
    if (fl.get("cloudflare") or {}).get("error"):
        return ("other-apps", "Cloudflare cache: not read")
    return errs[0][2] if errs else probs[0]


def apps_tile_words(worst, one, fl):
    """the Apps tile's line under its count: the libraries not reachable counted (a long name cut mid-word read as
    a broken line), else the worst row's words, cut at a word"""
    if str(worst[0]) == "unreachable":
        return plural(len(fl.get("unreachable") or []), "library", "libraries") + " couldn't be read"
    if one:
        # a library and its one check: said whole, never cut (review 3, A2); the check's gloss in brackets is on
        # hover and on Apps ("propers and repacks (re-releases that fix a flaw)" -> "propers and repacks")
        return _TILE_GLOSS_RX.sub("", one)
    t = str(worst[1])
    return t if len(t) <= 40 else t[:40].rsplit(" ", 1)[0].rstrip(":,·") + "…"


# a trailing "(…)" gloss on a check's name: left off a Status tile's line (its hover says it whole)
_TILE_GLOSS_RX = re.compile(r"\s*\([^()]*\)\Z")


def _nb(name):
    """a short name kept on one line (a tile's line never breaks inside "Apps check", review 3, A2): its spaces are
    no-break spaces. A long one may still wrap, so a narrow tile never overflows"""
    return name.replace(" ", "\u00a0") if len(name) <= TILE_NB_MAX else name


TILE_SUB_MAX = 56         # characters under a Status tile's value (two lines at the narrowest tile)
TILE_NB_MAX = 24          # a name up to this long is kept on one line of a tile (_nb)


def fit_names(lead, names, cap=None, sep=", "):
    """lead + as many whole names as fit `cap` characters, then "+N more" for the rest: a Status tile's line is never
    cut inside a name (review 2, item 5). The first name is always said whole, even past cap (the tile then takes a
    third line: status_tiles passes whole=True, so tile() doesn't cut it). A short name and "+N more" never break
    across a line (_nb, review 3, A2). sep: between names (the Apps tile passes ", ")"""
    cap = TILE_SUB_MAX if cap is None else cap
    names = [str(n) for n in names]
    if not names:
        return lead.rstrip(": ·")
    for k in range(len(names), 0, -1):
        t = lead + sep.join(_nb(n) for n in names[:k]) + (f" +{len(names) - k}\u00a0more" if k < len(names) else "")
        if len(t) <= cap or k == 1:
            return t
    return lead.rstrip(": ·")


def status_tiles(st):
    """the Status page's dashboard: one tile per thing worth a glance, each a link to its page"""
    s = st.get("strip") or {}
    jobs = st.get("jobs") or {}
    tiles = []

    # the problems, the changes waiting and the downloads waiting are counted once, in needs_you_html's chips
    def tile(href, label, value, sub="", cls="", hint="", whole=False, counts=None):
        # B11: a long line under the value is cut at a word, with "…", and said whole on hover (never "nightly confi").
        # whole: a line fit_names made, already whole names (review 2, item 5)
        sub = str(sub or "")
        if len(sub) > TILE_SUB_MAX and not whole:
            hint = hint or sub
            sub = sub[:TILE_SUB_MAX].rsplit(" ", 1)[0].rstrip(":,;·") + "…"
        tt = f" title='{_e(hint)}'" if hint else ""
        # counts: the numbers the tile says, as data-count-* (data_counts) for tools/numbers_table.py
        tiles.append(f"<a class='tile {cls}' href='{href}'{tt}{data_counts(**(counts or {}))}><span>{_e(label)}</span>"
                     f"<b>{_e(value)}</b>"
                     f"<span>{_e(sub)}</span></a>")
    vj = jobs.get("verify") or {}
    va = s.get("verify_age_h")
    vlast, afail = local_dt(vj.get("last")), local_dt(st.get("apply_failed_at")) if st.get("apply_failed") else None
    if vj.get("rc") == 0 and vlast and afail and afail > vlast:
        # 1.1.2 (R20-16): a pass from before an Apply that failed part way vouches for the settings as they were
        tile("/system/tasks#job-verify", "Config check", "check again", "passed before the failed Apply", "warn",
             "It passed before the last Apply, which failed part way: run it again to see where things stand.")
    elif setup_waiting(vj.get("summary")) == "none":
        tile("/settings?tab=libraries", "Config check", "not needed", "no library is Managed", "", NOTHING_TO_CHECK)
    elif update_waiting_words(vj.get("summary")):
        said = update_waiting_words(vj["summary"])
        tile("/changes", "Config check", "waits for Apply", said.replace("Optimizearr ", "", 1).split(" in ")[0], "warn",
             f"{said}. {UPDATE_LOCKED}")
    elif setup_waiting(vj.get("summary")):
        part2 = setup_waiting(vj.get("summary")) == "part2"
        tile("/changes", "Config check", "part 1 of 2 done" if part2 else "waits for Apply",
             "one more plan and Apply" if part2 else "nothing is applied yet", "warn", setup_waiting_said(vj["summary"]))
    elif vj.get("rc") not in (None, 0) and vj.get("down"):
        # 1.1.3 (H-03): amber, as its row: the Apply worked, a library didn't answer the check after it
        tile("/system/logs?job=verify&amp;level=error", "Config check", "not finished",
             "couldn't reach " + ", ".join(str(x) for x in vj["down"]), "warn")
    elif vj.get("rc") not in (None, 0):
        # the reason in a few words (the row in Broken now says what to do)
        why = verify_reason([], plain_error(vj.get("summary") or ""))
        tile("/system/logs?job=verify&amp;level=error", "Config check", "failed", why, "bad", why)
    elif va is None:
        tile("/system/tasks#job-verify", "Config check", "not run yet", "runs nightly and after Apply", "warn")
    elif st.get("verify_stale"):
        # it passed, for the settings as they were: the search refuses until the next one passes. 1.1.2 (R03-01): the
        # line names what changed (an update or rebuild is never "settings changed")
        vw = verify_changed_words(verify_changed_now(st), st.get("verify_stale_at"))
        vparts = verify_changed_now(st)
        # R2 S05-05: a stamp from before 1.1.2 can't say what changed ("unknown"): never "settings changed"
        vsub = ("something changed since it passed" if not vparts or set(vparts) <= {"unknown"} else
                "Optimizearr updated since it passed" if "tool" in vparts
                and set(vparts) <= {"tool", "data", "moves"} else
                "rank data changed since it passed" if set(vparts) <= {"data", "moves"} else
                "settings changed since it passed")
        tile("/system/tasks#job-verify", "Config check", "check again", vsub, "warn", vw + ".")
    elif verify_lossless_said(vj.get("summary")):
        # 1.2.7: it passed, and queue cleaning's removals wait for an Apply: said here, or nobody would know
        said = " ".join(x for x in (verify_lossless_said(vj["summary"]), verify_keep_said(vj["summary"]), verify_empty_said(vj["summary"])) if x)
        tile("/changes#plan", "Config check", "passed", f"{lossless_waits(vj['summary'])} for Apply, removals paused", "warn", said)
    elif verify_keep_said(vj.get("summary")):
        said = " ".join(x for x in (verify_keep_said(vj["summary"]), verify_empty_said(vj["summary"])) if x)
        tile("/changes#plan", "Config check", "passed", "a title can't move to Keep, removals paused", "warn", said)
    elif verify_empty(vj.get("summary")):
        said = verify_empty_said(vj["summary"])
        # every job listed: the default view folds this one away as OK
        tile("/system/tasks?show=all#job-verify", "Config check", "passed", f"not checked (empty): {', '.join(verify_empty(vj['summary']))}",
             "warn", said)
    else:
        tile("/system/tasks#job-verify", "Config check", "passed",
             hours_ago_words(va),
             "ok" if va < 48 else "warn")
    sw = st.get("sweep") or {}
    state = str(sw.get("state") or "?")
    # the number Tasks' Upgrade search row shows (sweep-history, the last 24 h)
    n24 = _int((st.get("sweep_day") or {}).get("searches"))
    if sw.get("stop_requested") and sw.get("enabled"):
        tile("/search#sweep", "Upgrade search", "stopping", "after this batch", "warn")
    elif not sw.get("enabled"):
        # 1.1.1: turned off, so "off" whatever its last run's raw state says ("running" while a run winds down:
        # "stopping"), never "running" next to a sidebar that says off
        tile("/search#sweep", "Upgrade search", "stopping" if state == "running" else "off",
             "its last run ends after the search it is on" if state == "running" else
             "Setup's last step turns it on" if setup_left(st) else "turn it on under Settings → Schedule", "warn")
    elif sweep_report_only_now(sw):
        # Report only first: a check that isn't set up or a failed config check comes after writers are back on
        word, plain, _d = sweep_reason_words(state, sw.get("reason"))
        tile("/search#sweep", "Upgrade search", word, "All changes are paused", "warn", plain)
    elif sw.get("blocked"):
        # one state (sweep_now): the tile, its line under the tiles, Tasks and Upgrade search say the same
        sn = sweep_now(st)
        tile("/search#sweep", "Upgrade search", sn["word"],
             f"no search for {sn['age']}" if sn["stalled"] else "until the config check passes",
             "warn" if sn["word"] == "held" else "bad", " ".join(sn["reasons"]))
    elif state in ("error", "stopped"):
        sn = sweep_now(st)
        word, plain = sn["word"], sn["plain"]
        tile("/search#sweep", "Upgrade search", word,
             f"no search for {sn['age']}" if sn["stalled"] else plain,
             "bad" if state == "error" and word != "held" else "warn", " ".join(sn["reasons"]))
    elif state in ("waiting", "paused") or sweep_now(st)["wait_list"]:
        # 1.1.2 live review (core-1): one state (sweep_now) with the banner, the sidebar and Upgrade search: every
        # check that says wait, the search's own first, the line under the value its short name and "+N more"
        sn = sweep_now(st)
        word, plain = sn["word"], sn["plain"]
        why = " ".join(sn["reasons"])
        unset = state == "waiting" and sweep_wait_unset(sw.get("reason"))
        if unset:                       # not "on mover": the check isn't set up or can't be read, it won't clear
            why = (f"on the {GUARD_NAMES[unset]} check: " + ("not set up" if "is not set" in str(sw.get("reason"))
                                                             else "can't be read"))
        sub = why if unset else plain
        if word == "waiting on a safety check":
            # the big value one word, so the tile stays one line like its row; what it waits on goes under it
            word = "waiting"
            if not unset:
                sub = sn["wait_sub"] or "on a safety check"
        if sn["stalled"]:
            sub = f"no search for {sn['age']}"
        if sn["check_config"]:
            # R2 S05-04: a config check that passed for other settings holds it whatever it waits on: said first
            word, unset, why = "held", "", " ".join(sn["reasons"])
            sub = f"no search for {sn['age']}" if sn["stalled"] else "until the config check passes"
        tile("/search#sweep", "Upgrade search", word, sub,
             "warn" if sn["stalled"] or word not in SWEEP_NORMAL_WAITS else "", plain if unset else why)
    else:
        tile("/search#sweep", "Upgrade search", sweep_reason_words(state, "")[0],
             f"{plural(n24, 'search', 'searches')} in 24 h" if n24 else
             "searches in 24 h: not known" if (st.get("sweep_day") or {}).get("searches", 0) is None else "", "ok")
    fl = st.get("fleet")
    if fl:
        # what Apps lists in its "N things to look at" (apps_look, flagged indexers included): the same numbers
        probs, bad, ix = st.get("apps_look") or summary_look(fl)
        ixs = plural(ix, "indexer") + " to look at" if ix and not any(
            str(a).startswith("/indexers") for a, _ in probs) else ""
        if probs:
            # when one of them is an error (an app down, a client not read), the tile names that one
            worst = apps_worst(probs, fl, bad)
            a0 = str(worst[0])
            # a library with one setting to check names that check, not "1 warning"
            r0 = next((r for r in fl.get("rows") or [] if f"i-{r['instance']}" == a0), None)
            one = (f"{r0['instance']}: {str(r0['warn_checks'][0]).lower()}" if r0 and _int(r0.get("warn")) == 1
                   and not (r0["health_errors"] or r0["danger"] or _int(r0.get("health_warnings")))
                   and r0.get("warn_checks") else "")
            # review 3 (A2): whole phrases, then "+N more", as the Tasks tile does: never two "…" in one line
            # review 6 (F1-7): the number counts what the line under it lists: the apps' things and, when they
            # aren't among them, the flagged indexers (the sidebar's System badge adds the same two)
            # 1.1.2 (R04-10, R19-16): the big number is Apps' own (its heading and the sidebar's Apps badge count
            # the same), the flagged indexers stay on the line under it
            n_look = look_count(probs, fl.get("unreachable"))
            # 1.1.3 (STATUS-7): several things: Apps' list of them, where this number is (unless the one named isn't in
            # it); one library: its row, opened
            href_ = (a0 if a0.startswith("/") else
                     "/apps#look" if n_look > 1 and any(str(a) == a0 for a, _ in probs) else
                     fleet_lib_href(a0[2:]) if a0.startswith("i-") else
                     "/apps#" + urllib.parse.quote(a0, safe="-_."))
            tile(_e(href_), "Apps",
                 f"{n_look} to look at",
                 # review 8 (7): a comma between the phrases: " · " left its dot alone at a line's end (or start)
                 fit_names("", [apps_tile_words(worst, one, fl)] + ([ixs] if ixs else []), sep=", "),
                 "bad" if bad else "warn",
                 " · ".join([str(t) for _, t in probs] + [wm for wm in [next(
                     (f"{r['instance']}: {r['warn_msgs'][0]}" for r in fl.get("rows") or [] if r.get("warn_msgs")),
                     "")] if wm] + ([ixs] if ixs else [])), whole=True, counts={"look": n_look})
        elif ix:
            tile("/indexers#health", "Apps", "healthy", ixs, "warn", counts={"look": 0})
        else:
            tile("/apps", "Apps", "all healthy", plural(len(fl["rows"]), "library", "libraries"), "ok")
    elif (jobs.get("fleet") or {}).get("rc") not in (None, 0) and not (jobs.get("fleet") or {}).get("key_fixed"):
        # the Apps check ran and failed: said as the open problem says it, not "not checked yet"
        miss = _ERR_UNSET_RX.search(str((jobs.get("fleet") or {}).get("summary") or ""))
        tile("/settings?tab=keys" if miss else "/system/logs?job=fleet&amp;level=error", "Apps", "check failed",
             "keys missing: save them on Keys" if miss else "see its log", "bad")
    else:
        tile("/apps", "Apps", "not checked yet", "the Apps check runs at start", "warn")
    # the same list, in the same order, as the "N jobs failing" counter: both open the same view; a
    # failure a key saved since probably fixed (key_fixed) isn't counted
    failing = sorted(n for n, j in jobs.items() if (j.get("enabled") or n == "verify")
                     and job_pill(n, j)[0] == "failed" and not j.get("key_fixed"))
    ran = library_checked(jobs)
    on = [n for n, j in jobs.items() if j.get("enabled") and not job_missing_app(n, st.get("configured"))]
    n_on = len(on)
    # "reports" while every job on only reads; "jobs" once a writer is among them
    word = "report" if not any(n in SCHEDULE_WRITERS or n == "sweep" for n in on) else "job"
    # a job the owner turned on that stops for a missing setting has never done its work: not "all OK"
    setup = sorted(n for n in on if job_pill(n, jobs[n])[0] == "setup")
    # jobs whose last run found something, as Tasks counts them ("N with findings"): never "all OK" beside them
    # (review A3). Findings are To fix's rows, not a fault, so the tile is plain, not amber
    found = [n for n in on if job_pill(n, jobs[n])[0] == "findings"]
    # 1.0.9 (16): every count here names its jobs, all of them on hover. Review 2 (5): the line names as many whole
    # names as fit TILE_SUB_MAX and counts the rest ("+6 more"), never a name cut mid-word
    late = [] if failing or setup else missed_runs(st)          # 1.2.10 (X1-1): never "all OK" beside them
    named = [job_label(n)[0] for n in (failing or setup or late or found)]
    # review 7 (15): "on", Tasks' word for the same jobs ("22 jobs on"), never "scheduled"
    sched = plural(n_on, word) + " on" + (": " + ", ".join(job_label(n)[0] for n in on) if on else "")
    # 1.0.10 (16): a count of failing jobs opens Tasks showing just those (show=failed also holds those needing setup)
    # (one job: its own row)
    one_ = (failing or setup)[0] if len(failing or setup) == 1 else ""
    if found and not (failing or setup or late):
        # findings only: the jobs on come first (the number Tasks shows as "N jobs on"), then which found something
        # review 8 (12): "with findings" is the value above it: the line names the jobs without saying it twice
        line = fit_names(f"{plural(n_on, word)} on · found by: ", named)
    elif named:
        line = fit_names("", named)
    elif n_on:
        line = fit_names(plural(n_on, word) + " on: ", [job_label(n)[0] for n in on])
    else:
        line = sched if not jobs else "all jobs off"
    whole = ("Failing: " if failing else "Need setup: " if setup else "Late or missed: " if late else "With findings: ") + ", ".join(named)
    plain_ = line.replace("\u00a0", " ")        # the line as words, its no-break spaces (fit_names) as spaces
    tile(f"/system/tasks#job-{_e(one_)}" if one_ else "/system/tasks?show=failed#jobs" if failing or setup
         else "/system/tasks?show=missed#jobs" if late
         else "/system/tasks?show=findings#jobs" if found else "/system/tasks", "Tasks",
         f"{len(failing)} failing" if failing else
         f"{len(setup)} need{'s' if len(setup) == 1 else ''} setup" if setup else
         plural(len(late), "job") + " late" if late else
         f"{len(found)} with findings" if found else "all OK" if ran else "not run yet",
         line,
         # review 2 (5): findings are something to look at, amber like Apps' "N to look at" (failing stays red)
         "bad" if failing else "warn" if setup or late or found else "ok" if ran else "warn",
         (whole + " · " + sched if found and not (failing or setup or late) else whole) if named and plain_ != whole
         else sched if on and plain_ != sched else "", whole=True, counts={"on": n_on})
    # 1.0.8 (F4): the x265 share is a tile like the others (it was the hero's gauge; one copy of each number)
    p = _pct(s.get("x265_pct"))
    if p is not None:
        gone = _strs(s.get("x265_without"))         # 1.2.7: a library that isn't read any more isn't in the share
        sub = whole = "of your files" + (f", without {and_words(gone)}" if gone else "")
        if len(whole) > TILE_SUB_MAX:
            sub = f"of your files, without {plural(len(gone), 'library', 'libraries')} not read lately"
        tile("/trends", "x265 share", f"{p:.0f}%" if p == int(p) or p >= 10 else f"{p:.1f}%", sub, hint=whole if gone else "")
    # B3: free space, with the forecast Trends shows (the library whose disk fills first)
    dl = st.get("disk_left")
    if isinstance(dl, dict):
        days = dl.get("days")
        tile("/trends", "Disk", f"{size_text(dl['free'])} free",
             ("nearly full, " if disk_low_shown(dl) else "") + f"{disk_time(days)} left {pace_words(dl)}" if days is not None else
             "nearly full" if dl.get("low") else "no forecast yet" if dl.get("unknown") else "not filling up",
             "warn" if dl.get("low") or days is not None and days < DISK_SOON_DAYS else "",
             (f"{dl.get('lib')}: the library whose disk fills first. {pace_long(dl)}" if dl.get("jump") else
              f"{dl.get('lib')}: the library whose disk fills first, at the last 30 days' rate") if days is not None
             else "", whole=True)
    if s.get("saved_gb_30d"):
        # 1.1.8: the free space over the same days and the Recycle Bins beside it, and why on hover
        sb = st.get("space_beside")
        free_, bins_ = arrtool.space_beside_short(sb, 30)
        # 1.3.0 (U8-8): "Free space: not known" stood beside Disk's "4.1 TB free": it is the change that isn't known
        sub_ = "in the last 30 days. " + (f"Free space: {free_}" if free_[:3] != "not" else
                                          "Change in free space: not known yet") + f". Recycle Bins: {bins_}"
        if gone := _strs(s.get("saved_without")):        # 1.3.1: the last check didn't read these
            sub_ = f"without {plural(len(gone), 'library', 'libraries')} not read by the last check, " + sub_
        hint_ = " ".join([*space_beside_words(sb), SPACE_WHY])
        tile("/upgrades", "Space saved", saved_words(s["saved_gb_30d"]), sub_, "", hint_, whole=True)
    return "<div class=tiles>" + "".join(tiles) + "</div>"


RECENT_SEARCHES_MAX = 10


def recent_searches(state_dir, n=RECENT_SEARCHES_MAX, tail=65536, ended=False, since=None, bad=None):
    """the newest searches from sweep-history.jsonl (only its last `tail` bytes are read): newest first, plain values
    with the arr's id, so each title can link to its page. ended (1.2.4): also how each ended ("ended"), where that is
    known, from the end of that file; for a few rows only. since: stop at the first row before that time (it is left out). bad (1.3.1, P6): a list that gets a word for
    a file or a row that can't be read (no file yet is no fault, nor a last line that is still being written)"""
    bad = [] if bad is None else bad
    try:
        with open(os.path.join(state_dir, "sweep-history.jsonl"), "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - tail))
            text = fh.read().decode("utf-8", "replace")
            lines = text.splitlines()[1 if size > tail else 0:]
    except FileNotFoundError:
        return []
    except OSError:
        bad.append("file")
        return []
    out, half = [], bool(text) and not text.endswith("\n")
    for line in reversed(lines):
        cut, half = half, False
        try:
            r = json.loads(line)
        except ValueError:
            bad += ["row"] if line.strip() and not cut else []
            continue
        if not isinstance(r, dict) or r.get("result") not in ("searched", "grabbed", "nothing"):
            continue
        if since is not None:
            at = local_dt(str(r.get("at") or "")[:25])
            if not at:
                bad.append("row")
                continue
            if at < since:
                break
        item = r.get("id")
        out.append({"at": str(r.get("at") or "")[:25], "instance": str(r.get("instance") or "")[:60],
                    "title": str(r.get("title") or "?")[:200], "season": str("" if r.get("season") is None else r["season"])[:6],
                    "item": item if isinstance(item, int) and not isinstance(item, bool) and item > 0 else None,
                    "result": r["result"], "lane": str(r.get("lane") or "")[:20],
                    "release": str(r.get("release") or "")[:300] or None})
        if len(out) >= n:
            break
    if ended:
        ends = arrtool.search_ends(state_dir, [dict(r, id=r["item"], season=int(r["season"]) if r["season"].isdecimal() else "")
                                               for r in out], arrtool.RESULTS_TAIL)
        out = [dict(r, ended=e) if e else r for r, e in zip(out, ends)]
    return out


def sweep_day_counts(state_dir, now):
    """searches and grabs in the 24 h before now, from the tail of sweep-history.jsonl (bounded read). 1.1.3 (C-03): the
    one place a page takes that count from; "grabs": None when a grab can't be known (known_grabs); "hour": those of the last hour, "lanes": {kind: searches}. 1.3.1 (P6):
    all None when the file, or a row of that day, can't be read: then nobody knows, and 0 would be a guess"""
    t = now if isinstance(now, datetime.datetime) else local_dt(now)
    out, results, bad = {"searches": 0, "grabs": 0, "hour": 0, "lanes": {}}, [], []
    if not t:
        return out
    cut = t - datetime.timedelta(days=1)
    for r in recent_searches(state_dir, 5000, 524288, since=cut, bad=bad):
        at = local_dt(r["at"])
        if not at or at < cut:
            break                                     # newest first: the rest are older
        out["searches"] += 1
        results.append(r["result"])
        out["hour"] += at >= t - datetime.timedelta(hours=1)
        out["lanes"][r["lane"]] = out["lanes"].get(r["lane"], 0) + 1
    out["grabs"] = known_grabs(results)
    return dict.fromkeys(out) if bad else out


def sweep_next_words(st, sn, back, run=True):
    """when the upgrade search goes on next, in words (HTML: Tasks' "next" cell and Upgrade search's Now card, R2
    S05-04): after the config check passes (with its read-only Run now when that is the way out), when a wait ends,
    or continuously. back: where Run now comes back to; run: False where the card shows its Run now already"""
    sw = st.get("sweep") or {}
    now = st.get("now")
    state, word, plain = sn["state"], sn["word"], " ".join(sn["reasons"])
    ro = sweep_report_only_now(sw)
    vj = (st.get("jobs") or {}).get("verify") or {}
    if not sw.get("enabled"):
        nxt = f"<span class=mut>off</span> (<a class=nw href='{schedule_href('sweep')}'>Settings → Schedule</a>)"
    elif ro:
        nxt = "when writers are back on"
    elif word in ("held", "error", "stopped by you", "stopping") or sn["check_config"]:
        # held, stopped or stopping: it starts only after a config check passes, never "continuously". 1.1.2
        # (R03-08): when that check runs next, and the button that runs it now
        vn = vj.get("next")
        nxt = "after the config check passes" + (
            f": next one {_e(rel_time(vn, now, future=True) or when_plain(vn))}" if vn and not vj.get("queued")
            else ": it is queued" if vj.get("queued") or vj.get("running") else "")
        if sn["unset"] and word not in ("held", "error"):
            # R2 S05-04: both holds, in the order they clear. 1.3.0 (U6-6): each named, "that check" was neither
            nxt = ("after two things: the config check passes" + nxt[len("after the config check passes"):]
                   + f", and the {GUARD_WAIT_NAMES.get(sn['unset'], sn['unset'])} check is set up")
        if sn["check_config"] and run:
            nxt += " " + run_now_cell("verify", vj, back, "Check config now", "small")
    elif state == "paused":
        nxt = ("when that finishes" if str(sw.get("reason") or "") in _SWEEP_PAUSE_REASONS
               else "when the settings file reads again")
    elif state == "waiting" or word == "between runs":
        m = re.search(r"(?:at|until) (\d{1,2}:\d{2})", plain)
        nxt = (f"at {_e(m.group(1))}" if m and word in ("between runs", "quiet hours") else
               "as older searches age out" if word in ("limit reached", "making room") else
               "as older downloads age out" if word == "weekly limit" else
               "when nobody is watching, or after 4 hours" if word == "people watching" else
               "once that check is set up" if sweep_wait_unset(sw.get("reason")) else
               "when the check clears" if word == "waiting on a safety check" else "by itself")
    elif st.get("sweep_quiet"):
        nxt = f"continuously, except quiet hours {_e(st['sweep_quiet'])}"
    else:
        nxt = "continuously while on"
    return nxt


def render_sweep_task(st):
    """Tasks' top row: the upgrade search, which runs on its own and not as a scheduled job"""
    sw = st.get("sweep") or {}
    day = st.get("sweep_day") or {}
    rs = st.get("recent_searches") or []
    now = st.get("now")
    sn = sweep_now(st)
    state = sn["state"]
    word, plain = sn["word"], " ".join(sn["reasons"])
    ro = sweep_report_only_now(sw)
    nxt = sweep_next_words(st, sn, "/system/tasks#job-sweep")
    # A11: no grabs column when the log can't know of one
    known = day.get("grabs") is not None
    said_ = (sw.get("reason") or sw.get("blocked") or ro or sn["wait_list"]) and not sn["stalled"]
    return ("<section id=job-sweep><h2>Upgrade search</h2>"
            + (f"<p class='warn swstall'>{sweep_lead_html(sn)}</p>" if sn["stalled"] else "") +
            "<table><tr><th>state</th><th>last search</th>"
            "<th class=num>searches <span class=nw>(24 h)</span></th>"
            + ("<th class=num>grabs <span class=nw>(24 h)</span></th>" if known else "")
            + "<th>next</th><th><span class=sr>Actions</span></th></tr>"
            f"<tr><td><b class='{sweep_cls(state, sn['shown'])}'>{_e(sn['shown'])}</b></td>"
            f"<td>{when_cell(rs[0]['at'], now) if rs else '<span class=mut>none yet</span>'}</td>"
            f"<td class=num>{'not known' if day.get('searches', 0) is None else _int(day.get('searches'))}</td>"
            + (f"<td class=num>{_int(day['grabs'])}</td>" if known else "") +
            f"<td>{nxt}</td><td class=nw><a href='/search#sweep'>Upgrade search</a> · <a href='/system/logs?job=sweep'>log</a></td></tr>"
            # live review 2026-12-21 (system-9): why, on its own line across the table (in the state cell it wrapped
            # into a tall narrow column), from its cause: never the state's own words again. The stall line above
            # the table says the reasons when it shows; the row doesn't say them twice (1.1.2 layout check)
            + sweep_why_row(sn, plain if said_ else '',
                            word == "held" or sn["check_config"], 6 if known else 5)
            + "</table></section>")


def sweep_why_row(sn, plain, config_link=False, cols=6):
    """Tasks' upgrade search: the reason it waits as one full-width row under its row, starting with the cause (the
    state's own words, "Waiting on a safety check:", taken off the front); "" when there is nothing to say. Its link
    goes to the page with every job: a filtered one may not list Config check"""
    why = str(plain or "").strip()
    shown = str((sn or {}).get("shown") or "").strip()
    # a one-word state ("held") leads the sentence every place says the same way: only a longer label is cut
    if " " in shown and why.lower().startswith(shown.lower()):
        why = why[len(shown):].lstrip(" :.·-—")       # its first word may be a library's name: kept as it is
    link = " <a class=nw href='/system/tasks#job-verify'>See Config check →</a>" if config_link else ""
    if not why and not link:
        return ""
    return f"<tr class=swwhy><td colspan={cols} class=mut>{_e(why)}{link}</td></tr>"


SEARCH_RESULT_WORDS = {"searched": "asked Radarr/Sonarr to search", "grabbed": "grabbed a better copy",
                       "nothing": "nothing good enough found"}
# 1.2.4: why a search has no known result (arrtool's "why"), in plain words
SEARCH_WHY_WORDS = {
    "its command wasn't read": "Radarr/Sonarr didn't say how the search went",
    "its command hasn't ended": "Radarr/Sonarr never said that the search ended",
    "its command's answer made no sense": "Radarr/Sonarr's answer made no sense",
    "its command's times made no sense": "Radarr/Sonarr's answer made no sense",
    "the search's answer made no sense": "Radarr/Sonarr's answer made no sense",
    "the history's answer made no sense": "Radarr/Sonarr's history made no sense",
    "the history wasn't read": "Radarr/Sonarr's history couldn't be read",
    "its grab isn't in the history": "the grab isn't in Radarr/Sonarr's history",
    "no command to go by": "Radarr/Sonarr no longer knew this search when it was asked",
    "the library wasn't reached": "the library didn't answer",
    "its download counts for another search": "what was grabbed counts for another search that ran at the same time",
    "a grab in its time that can't be told apart": "something was grabbed then, but not clearly by this search"}


COMING_WORDS = ("grabbed, still on its way", "grabbed, not known if it came in")       # the second: nobody looked for days


def search_sizes(end):
    """"6.1 GB became 2.4 GB", "2.4 GB" when nothing is known of an old copy, "" with no size. More files than one are never
    one step: "10 files, 20 GB; they replaced 3 GB" """
    new, was = (size_text(end[k] * 1e9) if end.get(k) else "" for k in ("gb", "gb_was"))
    if (end.get("files") or 1) > 1:
        return ", ".join(x for x in (f"{end['files']:,} files", new) if x) + (f"; they replaced {was}" if was else "")
    return f"{was} became {new}" if was and new else new


def search_end_words(end):
    """1.2.4 (I4-1): how a search ended, in words (end: arrtool.search_end), the same on a title's page, Why not and Last
    searches. "" when that isn't known at all: the caller then says what it said before"""
    end = end if isinstance(end, dict) else {}
    word, size = end.get("result"), search_sizes(end)
    if word == "better" and (end.get("files") or 1) > 1:
        return f"better {'' if end.get('gb_was') else 'or first '}copies came in: {size}"
    if word == "better":
        return f"better copy, {size}" if end.get("gb_was") and size else \
            "a better or first copy came in" + (f", {size}" if size else "")
    if word == "other" and end.get("up"):
        return "a better copy came in, still x264" + (f": {size}" if size else "")
    if word == "lost":
        return "grabbed, but the download failed" if end.get("failed") else "grabbed, but nothing came in for 4 days"
    if word == "unknown":
        why = str(end.get("why") or "")
        return "no known result" + (f": {SEARCH_WHY_WORDS.get(why, why)}" if why else "")
    if word == "nothing" and end.get("why"):
        return f"nothing grabbed: {end['why']}"
    return {"other": "a copy came in, but no better", "coming": COMING_WORDS[bool(end.get("old"))],
            "nothing": "nothing grabbed"}.get(word, "")


def search_result_html(r):
    """one search of the history as every list says it: how it ended, else what was sent; then the release, in gray"""
    end = r.get("ended") if isinstance(r.get("ended"), dict) else {}
    rel = end.get("release") or r.get("release")
    grabbed = "grabbed, " if r.get("result") == "grabbed" and end.get("result") == "unknown" else ""     # that much is known
    return (_e(grabbed + search_end_words(end) or SEARCH_RESULT_WORDS.get(str(r.get("result")), r.get("result")))
            + (f" <span class=mut>{_e(rel)}</span>" if rel else ""))


def render_recent_searches(rows, now=None, libs=None):
    """Status: the last searches as a table, each title a link to its page"""
    if not rows:
        return ""
    out = [f"<details><summary id=searches>Last {plural(len(rows), 'search', 'searches')}</summary><table><tr><th>title</th>"
           "<th>result</th><th>when</th></tr>"]
    for r in rows:
        name = r["title"] + (f" S{_int(r['season']):02d}" if str(r.get("season") or "").isdecimal() else "")
        out.append(f"<tr><td>{title_link(name, r['instance'], r.get('item'), libs)}<div class=mut>"
                   f"{_e(r['instance'])}</div></td><td>{search_result_html(r)}</td>"
                   f"<td{sort_at(r['at'])}>{_e(rel_time(r['at'], now) or when_plain(r['at']))}</td></tr>")
    out.append("</table></details>")
    return "".join(out)


_SWEEP_PAUSE_REASONS = {
    "nightly verify": "Paused while the nightly config check runs.",
    "a plan is being applied from the page": "Paused while a plan is applied from the page.",
    "a restore or rename runs from the page": "Paused while a restore or rename runs from the page.",
    "Report only is on (Settings → General)": "All changes are paused (Settings → General). It starts again when "
                                              "writers are turned back on there."}
SWEEP_REPORT_ONLY = "Report only is on (Settings → General)"


def sweep_report_only_now(sw):
    """Report only holds this upgrade search (on, not stopping): every place that says why it isn't searching names
    Report only first (Status tile, Tasks, Upgrade search, the waiting notice), whatever else it waited on before"""
    sw = sw if isinstance(sw, dict) else {}
    return bool(REPORT_ONLY_FN()) and bool(sw.get("enabled")) and not sw.get("stop_requested") \
        and str(sw.get("state") or "") not in ("off", "stopping")


# arrtool's sweep refusing because the config (or the tool, the tiers) changed since the last passing config check
SWEEP_CONFIG_CHANGED_RX = re.compile(r"(?:STOP:\s*)?verify passed for a different tool/data/config\b")
SWEEP_CONFIG_CHANGED_WORDS = "Waiting for a config check: your settings changed since the last one."


def sweep_reason_words(state, reason):
    """the upgrade search's state and the reason the service stored for it, in words: (pill word, plain sentence,
    detail). The stored state values ("off", "stopped", "paused", "error", "waiting", "running", "stopping") and the
    reasons stay as they are (/api/status and the saved state use them); Status, Tasks and Upgrade search all read
    them through here, so one state is one sentence on every page. detail: the stored text when it says more than the
    sentence does ("" when the sentence is all of it)"""
    st, raw = str(state or ""), str(reason or "").strip()
    if st not in ("off", "stopping") and REPORT_ONLY_FN():
        # Report only comes first: whatever else it would wait on, nothing searches until writers are back on
        return "paused", _SWEEP_PAUSE_REASONS[SWEEP_REPORT_ONLY], ""
    if st == "running":
        return "searching", "Searching for better copies now.", ""
    if st == "off":
        return "off", "Off: it doesn't search until you turn it on.", ""
    if st == "stopping":
        return ("stopping", "Finishing its batch before the nightly config check." if "verify" in raw
                else "Pausing for an Apply: it starts again by itself afterward." if raw == SWEEP_STOPS_FOR_APPLY
                else "Finishing its current batch, then stopping.", "")
    if st == "error":
        if SWEEP_CONFIG_CHANGED_RX.match(raw):
            # arrtool's sweep refused: the last passing check was for other settings. A wait, not a failure
            return "held", SWEEP_CONFIG_CHANGED_WORDS, raw
        mw = re.match(r"(?i:verify failed)(?: after Apply)?\s*\((.*)\)\s*\Z", raw, re.S)
        inner = mw.group(1).strip() if mw else raw
        if setup_waiting(inner) == "none":
            return "held", "Held: it searches in Managed libraries, and none is Managed.", inner
        if update_waiting_words(inner):
            return ("held", "Held until you apply this version's changes and the config check passes. "
                    + setup_waiting_said(inner), inner)
        if setup_waiting(inner):
            return ("held", "Held until setup is applied and the config check passes. " + setup_waiting_said(inner),
                    inner)
        if inner.startswith("VERIFY FAILED"):
            why = verify_reason([], inner)
            return ("held", "Held: the config check failed, so the upgrade search waits until it passes."
                    + (f" Why: {why}." if why else ""), inner)
        if mw:
            why = "it stopped on an error (%s)" % inner if re.fullmatch(r"exit \d+", inner) else summary_text(inner)
            return ("held", "Held: the config check failed, so the upgrade search waits until it passes. "
                    f"Why: {why.rstrip('.')}.", raw)
        if not raw:
            return "error", "Stopped on an error. It starts again after the next config check passes.", ""
        src = re.sub(r"^STOP:\s*", "", raw)
        what = _source_case(summary_text(src).rstrip("."), src)
        return ("error", f"Stopped on an error: {what}. It starts again after the next config check passes.",
                "" if raw.lower() in f"stopped on an error: {what}".lower() else raw)
    if st == "paused":
        if raw in _SWEEP_PAUSE_REASONS:
            return "paused", _SWEEP_PAUSE_REASONS[raw], ""
        return ("paused", "Paused: the settings file has an error, so the upgrade search waits until it reads "
                "again." if raw else "Paused.", raw)
    if st == "waiting" and guard_plain(raw) != raw:
        return sweep_reason_words(st, guard_plain(raw))[:2] + (raw,)       # the exact line is the detail (B10)
    if st == "waiting":
        if raw == SWEEP_PLAN_FIRST:
            return ("plan first", "The plan after the update runs first. It only reads. The search starts by itself after "
                    "it, or an hour after the update.", "")
        m = re.fullmatch(r"restarts at (\d{1,2}:\d{2})", raw)
        if m:
            return "between runs", f"Between runs: it starts again by itself at {m.group(1)}.", ""
        m = re.fullmatch(r"quiet hours \((\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\)", raw)
        if m:
            return "quiet hours", f"Quiet hours until {m.group(2)}: it goes on by itself then.", ""
        m = re.fullmatch(r"(\d+) searches in the last (24 h|hour) \(limit (\d+)(?:, [a-z_.]+)?(?:, (\d+) from the page)?\)", raw)
        if m:
            per = "a day" if m.group(2) == "24 h" else "an hour"
            own = f", with the {_int(m.group(4)):,} sent from the page" if m.group(4) else ""
            return ("limit reached", f"Limit reached: {_int(m.group(3)):,} searches {per}{own}. It goes on by itself as "
                    "older searches age out.", "")
        m = re.fullmatch(r"([\d,]+) GB grabbed by searches in the last 7 days \(limit ([\d,]+) GB, sweep\.max_gb_per_week\)", raw)
        if m:
            return ("weekly limit", f"Weekly download limit reached: searches grabbed {m.group(1)} GB in the last 7 days, of {m.group(2)} "
                    "GB. It goes on by itself as older downloads age out.", "")
        m = re.fullmatch(r"(\d+) streams? playing \(sweep\.wait_while_watching\)", raw)
        if m:
            return ("people watching", f"Waiting while people are watching ({plural(_int(m.group(1)), 'stream', 'streams')} playing). It goes "
                    "on by itself when nothing plays, or after 4 hours.", "")
        m = re.fullmatch(r"room for (\d+) searches at once, (\d+) searches in the last (24 h|hour) \(limit (\d+)\)"
                         r"(?:, for (.+))?", raw)
        if m:
            per = "a day" if m.group(3) == "24 h" else "an hour"
            who = f"{m.group(5)}, which" if m.group(5) else "one title that"        # an older line names none
            return ("making room", f"Making room for {who} costs {_int(m.group(1))} searches: {_int(m.group(2)):,} of "
                    f"{_int(m.group(4)):,} searches {per} are used. It goes on by itself as older searches age out. "
                    "Smaller searches go on meanwhile when there is room beside it.", "")
        if not raw:
            return "waiting on a safety check", "Waiting on a safety check.", ""
        g = guard_of(raw)
        name = GUARD_WAIT_NAMES.get(g)
        raw_ = _GUARD_LEAD_RX.sub("", raw)
        unset = sweep_wait_unset(raw)
        if unset:
            # a check that can't be read (no path set, or a missing mount): not "the mover is running"
            name = GUARD_NAMES[unset]
            if "is not set" in raw:
                return ("waiting on a safety check", f"Waiting on the {name} check: it isn't set up. Pick one on "
                        "Settings → General → Safety checks. The search won't start until it is set or turned off.",
                        raw)
            return ("waiting on a safety check", f"Waiting on the {name} check: it can't be read. Check its path or "
                    "mount on Settings → General → Safety checks; the search won't start until it can be read or is "
                    "turned off.", raw)
        if g in GUARD_NAMES and raw_.lower().startswith("cannot"):
            name = None             # "cannot read radarr indexers (cache …)": a word in it, not the cache check
        # the reading's own first letter: "mover is running" stays lower case, "Prowlarr" or "SABnzbd" keep theirs
        plain = _source_case(summary_text(raw_), raw_)
        said = (f"Waiting on the {name} check: {plain}" if name else f"Waiting on a safety check: {plain}").rstrip(".")
        return "waiting on a safety check", said + ".", ("" if raw.lower() in said.lower() else raw)
    if st == "stopped":
        if raw == "ended cleanly":
            return "between runs", "Finished its round. It starts again by itself.", ""
        if raw.endswith(SWEEP_NO_RESUME):
            return ("held", f"Held: Optimizearr's saved state was damaged. {SWEEP_NO_RESUME}.", "") \
                if raw.startswith("Optimizearr") else ("stopped by you", f"Stopped by you. {SWEEP_NO_RESUME}.", "")
        if raw == SWEEP_STATE_LOST:
            return ("held", "Held: Optimizearr's saved state was damaged, so it can't tell whether you had stopped the "
                    "search. It starts again after the next nightly config check passes.", "")
        if raw.startswith("stopped from the status page"):
            return ("stopped by you", "Stopped by you: it starts again after the next nightly config check "
                    "passes.", "")
    plain = summary_text(raw)
    return st or "?", plain, ("" if plain == raw else raw)


# 1.1.2 (R03-01): the parts verified.json stamps beside desired_hash, in the order their words are said
VERIFY_PART_ORDER = ("tool", "data", "moves", "config", "overlay")


def verify_changed_parts(old, cur):
    """the parts of the desired state that differ from the passing check's stamp (Service.verify_stale calls this
    only when desired_hash itself differs): a tuple in VERIFY_PART_ORDER, ("unknown",) for a stamp from before 1.1.2
    (no parts) or when no single part differs"""
    if not isinstance(old, dict) or not isinstance(cur, dict):
        return ("unknown",)
    return tuple(k for k in VERIFY_PART_ORDER if old.get(k) != cur.get(k)) or ("unknown",)


def verify_changed_words(parts, at=None):
    """what changed since the config check passed, in words: an update or a rebuild is never "your settings
    changed". at: when the settings file changed (an ISO time), for "your settings changed at 21:40" """
    parts = tuple(parts or ()) if not isinstance(parts, str) else (parts,)
    said = []
    if "tool" in parts:
        said.append("Optimizearr was updated or rebuilt")
    if "moves" in parts:
        said.append("your rank moves changed")
    elif "data" in parts:
        said.append("the rank data changed")
    if any(p in parts for p in ("config", "overlay")):
        d = local_dt(at) if at else None
        said.append(f"your settings changed at {d:%H:%M}" if d else "your settings changed")
    if not said:
        said.append("your settings, the rank data or Optimizearr changed")
    text = " and ".join(said) + " since the config check passed"
    return text[:1].upper() + text[1:]


def verify_changed_now(st):
    """the stale stamp's parts as Status' data carries them (st["verify_stale"]: a list since 1.1.2, True before)"""
    v = st.get("verify_stale") if isinstance(st, dict) else None
    if isinstance(v, (list, tuple)):
        return tuple(v)
    return ("unknown",) if v else ()


def sweep_guard_waits(st):
    """the safety checks that say wait now, by name ("parity check is running"), as Status' banner listed them: not
    the cache or a full disk (a full disk is a row of Broken now), not one that isn't set up"""
    out = []
    for g in st.get("guards") or []:
        if not isinstance(g, dict) or g.get("state") != "wait" or guard_not_set_up(g) \
                or str(g.get("guard") or "").startswith(("cache", "disk")):
            continue
        out.append(str(g.get("detail") or g.get("guard")))
    return out


# the "waits when" words of a check the search waits on that has no row of its own in the Safety checks table
SWEEP_WAITS_WHEN = {"indexers": "most of a library's indexers are failing",
                    "cloudflare": "the cache is down, or a site is backing off"}
# "binhex-radarr-disney: 3 of 5 indexers unavailable after failures (…)": arrtool's indexer guard, for its short name
_INDEXER_WAIT_RX = re.compile(r"(\S+): \d+ of \d+ indexers (?:unavailable|backing off)")


def sweep_wait_short(key, text):
    """the short name of a safety check that says wait, for a tile's line or a sidebar title: "parity",
    "binhex-radarr-disney's indexers", never a reason cut mid-word"""
    if key == "indexers":
        m = _INDEXER_WAIT_RX.match(str(text or ""))
        return f"{m.group(1)}'s indexers" if m else "indexers"
    return GUARD_WAIT_NAMES.get(key) or "a safety check"


def sweep_wait_list(st):
    """1.1.2 live review (core-1, mobile-1, system-1, library-3): every safety check that says wait now, as
    [(check, whole reason, short name)]: the one the search's own last line named first, then each check Status read
    that says wait too (sweep_guard_waits), never the same check twice. The upgrade search names only the first check
    it meets, and Status reads the checks on its own a minute apart, so one list of both is what the tile, its line,
    the sidebar, Setup, Tasks and Upgrade search all say. The reason is whole: never cut mid-word"""
    st = st if isinstance(st, dict) else {}
    sw = st.get("sweep") or {}
    out = []
    raw = str(sw.get("reason") or "").strip()
    if str(sw.get("state") or "") == "waiting" and raw and not sweep_wait_unset(raw) \
            and sweep_reason_words("waiting", raw)[0] == "waiting on a safety check":
        raw_ = guard_plain(_GUARD_LEAD_RX.sub("", raw))
        out.append((guard_of(raw), _source_case(summary_text(raw_), raw_).rstrip("."), ""))
    elif str(sw.get("state") or "") == "waiting" and not raw and sw.get("waiting_on") in GUARD_WAIT_NAMES:
        # a wait known only by its check (no line kept): the check's name
        out.append((sw["waiting_on"], f"the {GUARD_WAIT_NAMES[sw['waiting_on']]} check", ""))
    for g in st.get("guards") or []:
        if not isinstance(g, dict) or g.get("state") != "wait" or guard_not_set_up(g) \
                or str(g.get("guard") or "").startswith(("cache", "disk")):
            continue
        key = (str(g.get("guard") or "").split() or [""])[0].lower()
        text = guard_plain(g.get("detail") or g.get("guard")).rstrip(".")
        if any(k == key or t == text for k, t, _ in out):
            continue
        out.append((key, text, ""))
    return [(k, t, sweep_wait_short(k, t)) for k, t, _ in out]


def setup_wait_words(st, guards):
    """Setup's "Safety checks working" step while a check says wait: the reasons the upgrade search's tile and line
    name (sweep_wait_list, whole), then any other check that isn't OK by its own reading, never a bare "parity" """
    wl = sweep_wait_list(st)
    keys = {k for k, _t, _s in wl}
    said = [t for _k, t, _s in wl]
    for g in guards or []:
        k = (str(g.get("guard") or "").split() or [""])[0].lower() if isinstance(g, dict) else ""
        t = guard_plain(g.get("detail") or g.get("guard")).rstrip(".") if isinstance(g, dict) else ""
        if k and k not in keys and g.get("state") not in ("ok", "n/a") and t not in said:
            said.append(t)                  # one reason once, whichever check's list it came from
            keys.add(k)
    return said or ["a safety check"]


def sweep_waits_sub(waits):
    """a tile's line for the checks that say wait: "on parity", "on parity +1 more" """
    if not waits:
        return ""
    return f"on {waits[0][2]}" + (f" +{len(waits) - 1} more" if len(waits) > 1 else "")


def sweep_unset_waits(st, skip=""):
    """R2 S05-04: the cache, mover and parity checks that can't be read, in words ("the mover check isn't set up",
    "the parity check can't be read"), for a held search's reasons; skip: the one its own sentence names already"""
    out = []
    for g in st.get("guards") or []:
        name = str((g or {}).get("guard") or "") if isinstance(g, dict) else ""
        if name in GUARD_NAMES and name != skip and g.get("state") == "wait" and guard_not_set_up(g):
            out.append(f"the {GUARD_NAMES[name]} check " + ("isn't set up" if guard_unset(g) else "can't be read"))
    return out


def search_age_words(h, days=None):
    """'4 days' (calendar days, as the dates beside it count, when days is given), '30 hours' for the age of the last
    search"""
    h = max(0.0, float(h or 0))
    return plural(days if days else int(h // 24), "day") if h >= 48 else plural(max(1, int(round(h))), "hour")


SWEEP_STALL_H = 24          # past this long without a search, while it is on, the tile turns amber and says so


def sweep_now(st):
    """the upgrade search's one state for every place that shows it (Status' tile and its line, the sidebar foot's
    word, Tasks' card, the Upgrade search page): {"word", "cls" (ok, warn, bad or mut), "plain" (the state's
    sentence), "reasons" (every reason now, the block first, then the safety checks it also waits on), "held" (it
    won't go on by itself), "by_itself" (it will), "waits" (the safety checks saying wait), "age_h" (hours since the
    last search, None when none is known), "stalled" (on, not searching, no search for SWEEP_STALL_H), "lead" (one
    line for a stall: "No upgrade searches for 4 days. Held by: …"), "check_config" (the way out is a config check:
    the read-only Run now goes beside it), "shown" (the state word a pill shows: "held" while a stale config check
    holds a wait, R2 S05-04), "detail", "unset" (a safety check that isn't set up)}"""
    sw = st.get("sweep") or {}
    # on: turned on, or a run (or its wait) still going as it winds down, as Status' line has read it since 1.0.8
    on = bool(sw.get("enabled") or sw.get("state") in ("running", "waiting"))
    state = "stopping" if sw.get("stop_requested") and sw.get("enabled") else str(sw.get("state") or "?")
    ro = sweep_report_only_now(sw)
    blocked = str(sw.get("blocked") or "") if on and not ro and state not in ("off", "stopping") else ""
    raw = blocked or str(sw.get("reason") or "")
    word, plain, detail = sweep_reason_words("error" if blocked else state, raw)
    changed = bool(SWEEP_CONFIG_CHANGED_RX.match(raw.strip())) and word == "held"
    if changed:
        parts = verify_changed_now(st)
        if parts:
            plain = f"Held until the config check passes: {verify_changed_words(parts, st.get('verify_stale_at'))}."
        else:
            plain = "Held until the config check passes: the settings, the rank data or Optimizearr changed since " \
                    "the last one."
    unset = "" if blocked else (sweep_wait_unset(sw.get("reason")) if state == "waiting" else "")
    # R2 S05-04: a passing config check for other settings holds the search too, though its stored state is a wait
    # (arrtool's sweep refuses at its next start): said first, as the block it is, and its Run now goes beside it
    stale_hold = ""
    if on and not ro and not changed and word in ("waiting on a safety check",) + SWEEP_NORMAL_WAITS:
        parts_ = verify_changed_now(st)
        if parts_:
            w_ = verify_changed_words(parts_, st.get("verify_stale_at"))
            stale_hold = ("Held until the config check passes: "
                          f"{w_ if w_.startswith('Optimizearr') else w_[:1].lower() + w_[1:]}.")
            changed = True
    held = (word in ("held", "error", "stopped by you", "stopping", "paused", "off") or bool(unset) or ro
            or not on or bool(stale_hold))
    # 1.1.2 live review (core-1): one list of the checks that say wait, the search's own first (sweep_wait_list)
    wl = sweep_wait_list(st) if on and not ro else []
    waits = [t for _k, t, _s in wl]
    own = bool(wl) and state == "waiting" and word == "waiting on a safety check" and not unset
    if not held and word == "searching" and wl:
        # a check Status read says wait: the search waits at its next batch, so never "searching" beside it
        k0, t0, _s0 = wl[0]
        n0 = GUARD_WAIT_NAMES.get(k0)
        word, state = "waiting on a safety check", "waiting"
        plain = (f"Waiting on the {n0} check: {t0}." if n0 else f"Waiting on a safety check: {t0}.")
        own = True
    if on and not ro and held and word not in ("off", "stopping"):
        # R2 S05-04: a held search names every check it will wait on next, one that isn't set up too ("the mover
        # check isn't set up"), so fixing the first hold never meets a second one unsaid
        waits = waits + [w for w in sweep_unset_waits(st, unset) if w not in waits]
    reasons = [stale_hold, plain] if stale_hold else [plain]
    if stale_hold and word in SWEEP_NORMAL_WAITS:
        reasons = [stale_hold]              # between runs, quiet hours: nothing to say past the hold
    if held and waits[1 if own else 0:] and word not in ("off", "stopping"):
        # the check the plain sentence names already is not said again (core-1)
        reasons.append(SWEEP_ALSO_WAITS + ": " + ", ".join(waits[1 if own else 0:]) + ".")
    elif not held and waits[1 if own else 0:]:
        reasons.append("It also waits on: " + ", ".join(w for w in waits[1 if own else 0:]) + ".")
    rs = st.get("recent_searches") or []
    age_h, age = None, ""
    if rs:
        a, n = local_dt(rs[0].get("at")), local_dt(st.get("now"))
        if a and n:
            age_h = max(0.0, (n - a).total_seconds() / 3600)
            age = search_age_words(age_h, (n.date() - a.date()).days)
    stalled = bool(on and word != "searching" and age_h is not None and age_h > SWEEP_STALL_H)
    lead, lead_lines = "", []
    if stalled:
        said = " ".join(r.rstrip(".") + "." for r in reasons)
        pre = "" if said.startswith("Held") else "Held by: " if held else "Now: "
        lead = f"No upgrade searches for {age}. " + pre + said
        # 1.1.2 layout check: one reason a line under the age, never one wall of sentences
        lead_lines = [f"No upgrade searches for {age}."] + [(pre if i == 0 else "") + r.rstrip(".") + "."
                                                            for i, r in enumerate(x for x in reasons if x)]
    cls = ("mut" if word in SWEEP_NORMAL_WAITS else "ok" if word == "searching" else
           "bad" if word == "error" and not changed else "warn")
    if (stalled or stale_hold) and cls in ("mut", "ok"):
        cls = "warn"
    return {"word": word, "cls": cls, "plain": plain, "reasons": reasons, "held": held, "by_itself": not held,
            "waits": waits, "wait_list": wl, "wait_sub": sweep_waits_sub(wl), "age_h": age_h, "age": age, "stalled": stalled, "lead": lead, "lead_lines": lead_lines,
            "changed": changed,
            "check_config": changed, "shown": "held" if stale_hold else word,
            "detail": detail, "unset": unset, "state": state, "blocked": bool(blocked)}


def sweep_lead_html(sn, tail=""):
    """a stall's lead (sweep_now's lead_lines) as escaped HTML, one line each (span.swl, a block), tail (HTML) after
    the last line: the age, then every reason on its own line"""
    lines = sn.get("lead_lines") or [sn.get("lead") or ""]
    return "".join(f"<span class=swl>{_e(x)}{tail if i == len(lines) - 1 else ''}</span>"
                   + (" " if i < len(lines) - 1 else "") for i, x in enumerate(lines))


_GUARD_LEAD_RX = re.compile(r"^(?:cache|mover|parity|queue|disk): ")
# the exact readings arrtool's local and ssh guards write when the cache, mover or parity check can't be read (no
# path set, a missing mount, an unreadable file), each to its check; never a loose word match ("cannot read radarr
# indexers (cache miss)" is not the cache check)
_GUARD_UNREAD_RX = (("cache", re.compile(r"cannot read (?:the )?cache pool[ :]|cannot read how full ")),
                    ("mover", re.compile(r"cannot check the mover \(")),
                    ("parity", re.compile(r"cannot read parity state \(")))


def _source_case(text, src):
    """text (summary_text of src) with src's own first letter: summary_text capitalizes the sentence, so a reading
    that starts lower case ("mover is running") stays so, and a name ("Prowlarr", "SABnzbd") keeps its capital"""
    t, s_ = str(text or ""), str(src or "").strip()
    return s_[:1] + t[1:] if t[:1] and s_[:1] and t[:1].lower() == s_[:1].lower() else t


def sweep_wait_unset(reason):
    """the search waits on a cache, mover or parity check that can't be read (no path set, or a missing mount): ->
    that check's name, else "". Only arrtool's exact readings for those three checks count"""
    raw = _GUARD_LEAD_RX.sub("", str(reason or "").strip())
    return next((g for g, rx in _GUARD_UNREAD_RX if rx.match(raw)), "")


# the upgrade search's state words, one per state on every page (pill, headline, Tasks, Status' tile). The normal
# waits are gray: nothing for the owner to do
SWEEP_STATE_WORDS = ("searching", "between runs", "quiet hours", "limit reached", "weekly limit", "making room", "people watching",
                     "plan first",
                     "waiting on a safety check", "paused", "stopping", "held", "error", "stopped by you", "off")
# a safety check by its guard_of name, for "Waiting on the … check"
GUARD_WAIT_NAMES = {"queue": "download queue", "cache": "cache pool", "mover": "mover", "parity": "parity",
                    "disk": "free disk space", "pool": "download pool", "root folder": "root folder free space",
                    "cloudflare": "Cloudflare", "ssh": "SSH connection", "indexers": "indexer"}


def sweep_cls(state, word=None):
    """the text color class for the search's state word (Tasks): a normal wait is gray, not amber"""
    # A14: held waits on purpose (for the config check): amber, not the red of a failure
    return "mut" if word in SWEEP_NORMAL_WAITS else "warn" if word == "held" else _cls(state)


def sweep_pill(state, word=None):
    """the upgrade search's state as a pill (running green, a safety check or stopping amber, error red; off and the
    normal waits, between runs, quiet hours and a limit reached, gray). word: what the pill says
    (sweep_reason_words' first part); the color follows the stored state, except a normal wait"""
    pc = {"running": "p-ok", "waiting": "p-find", "stopping": "p-find", "paused": "p-find", "error": "p-bad"}
    cls = "p-mut" if word in SWEEP_NORMAL_WAITS else "p-find" if word == "held" else pc.get(state, "p-mut")
    return f"<span class='pill {cls}'>{_e(word or state or '?')}</span>"


def lane_rates(kinds, cap, cost, turns, searches):
    """1.2.10 (M5-2): titles a day per kind: equal turns (arrtool's interleave), never over a kind's own limit, within the
    day's titles (turns) and searches -> (rates, whether the day is used up)"""
    r, live = dict.fromkeys(kinds, 0.0), {k for k in kinds if cap[k] > 0}
    while live:
        step = min([cap[k] - r[k] for k in live] + [turns / len(live), searches / sum(cost[k] for k in live)])
        for k in live:
            r[k] += step
        turns -= step * len(live)
        searches -= step * sum(cost[k] for k in live)
        if turns < 1e-9 or searches < 1e-9:
            return r, True
        live = {k for k in live if cap[k] - r[k] > 1e-9}
    return r, False


def first_ask_days(never, total, cap, cost, turns, searches, recheck):
    """({kind: days until its last title is searched a first time; None: it gets no turn}, the kinds whose own limit sets
    that, whether the day was used up at the end). A kind that is through still searches its titles again"""
    left = {k: float(v) for k, v in never.items() if v}
    done, own, full, t = {k: 0.0 for k in never if not never[k]}, set(), False, 0.0
    while left:
        c = {k: min(cap[k], total[k] / recheck) if k in done else cap[k] for k in never}
        r, full = lane_rates(never, c, cost, turns, searches)
        go = [left[k] / r[k] for k in left if r[k] > 0]
        if not go:
            return dict(done, **dict.fromkeys(left)), own, full
        dt = min(go)
        t += dt
        for k in list(left):
            left[k] -= r[k] * dt
            if left[k] < 1e-6:
                done[k] = t
                if cap[k] - r[k] < 1e-9:
                    own.add(k)
                del left[k]
    return done, own, full


def about_days(d):
    """a time to go: "under a day", "about 40 days", past 60 days "about 5 months" """
    return "under a day" if d < 1 else f"about {plural(round(d), 'day')}" if d <= 60 else \
        f"about {round(d / 30.4)} months"


def sweep_extra_now(sw, state):
    """1.3.0 (M6-4): the extra searches: how many a day, how many of the last 24 h, the kinds that may get them and the
    titles each got. state: sweep-state.json"""
    used, turns = arrtool.extra_used(state)
    sw = sw if isinstance(sw, dict) else {}
    return {"per_day": arrtool.extra_per_day(sw), "used": used, "kinds": arrtool.extra_lanes(sw), "turns": turns}


def sweep_extra_words(x):
    """whether the extra searches may be used and were, in a sentence or two (escaped), "" when not known"""
    if not isinstance(x, dict):
        return ""
    n, kinds, used = _int(x.get("per_day")), x.get("kinds") or [], _int(x.get("used"))
    was = f"{plural(used, 'extra search', 'extra searches')} {'was' if used == 1 else 'were'} used in the last 24 hours" if used else \
        "No extra search was used in the last 24 hours"
    if not n:
        return "Extra searches are off." + (f" {was}." if used else "")
    if not kinds:
        return "No kind may get extra searches: each has a daily number of your own, or is off." + (f" {was}." if used else "")
    return (f"{was}, of up to {n}. They go to {_e(and_words([sweep_lane_words(k) for k in kinds]))}, only when no other kind has a "
            "title left and their own daily number is used up.")


def sweep_finish_words(sw):
    """1.2.10 (M5-2): when each title will have been searched for once, a line a fact (escaped), from sweep_progress'
    "kinds" and sweep_pace; each kind by its own daily limit. Not when the library is finished: a search isn't a find"""
    left, kinds, p = _int(sw.get("remaining")), sw.get("kinds"), sw.get("pace")
    if not isinstance(kinds, dict) or not kinds or not isinstance(p, dict):
        return [f"{plural(left, 'title')} left"]
    never = {k: _int(v.get("never")) for k, v in kinds.items()}
    n = sum(never.values())
    if not n:
        return ["Every title it can search now has been searched for at least once" + (
            f". {plural(left, 'title')} {'is' if left == 1 else 'are'} due again, {plural(p['recheck'], 'day')} or more after the "
            "last search" if left else "")]
    free = float("inf")
    cap = {k: free if (c := p["caps"].get(k, 0)) is None else _num(c) for k in never}
    days, own, full = first_ask_days(never, {k: _int(v.get("all")) for k, v in kinds.items()}, cap,
                                     {k: max(1, _num(v.get("cost"))) for k, v in kinds.items()}, p["turns"],
                                     free if p["searches"] is None else p["searches"], p["recheck"])
    out = [f"{plural(n, 'title')} not searched for yet"]
    shown = {k: days[k] for k in sorted(never, key=lambda k: arrtool.LANE_ORDER.index(k) if k in arrtool.LANE_ORDER else 99)
             if never[k]}
    if full and None not in shown.values():
        # a total limit fills the day: turns aren't shared evenly then, so only the last kind's time is sure enough to say
        return [f"{out[0]}: {about_days(max(shown.values()))} until each was searched for once, an estimate",
                f"Your limit of {p['limit']} sets the pace" if p["limit"] and p["searches"] <= p["turns"] else
                "The batch size and the pause between batches set the pace"]
    groups = collections.OrderedDict()
    for k, d in shown.items():
        groups.setdefault((None if d is None else about_days(d), cap[k] if k in own else None), []).append(sweep_lane_words(k))
    for (w, c), names in groups.items():
        out.append(_e(and_words(names)) + ": " + ("no turn within your limits" if w is None else w)
                   + (f", at {c:g} a day{' each' if len(names) > 1 else ''}" if w and c else ""))
    if any(w for w, _c in groups):
        out[0] += ". How long until each was searched for once, an estimate that can change from day to day"
    return out


def sweep_progress_html(sw):
    """N of M titles searched as a bar (the disk bars' look, not the browser's own meter). How long the rest takes is the
    page's lead's (sweep_finish_words)"""
    # 1.1.3 (OPS-7): the bar is what this round searches; the titles it skips for now are a line of their own
    done, left = _int(sw.get("done")), _int(sw.get("remaining"))
    total = done + left
    pct = max(0, min(100, round(100 * done / total))) if total else 0
    return (f"<span class=dbar role=img aria-label='{pct}% searched'><span class=d-ok style='--w:{pct}'></span>"
            # live review mobile-11: titles in this round through the library, not the searches the lead counts
            f"</span>{_int(done):,} of {_int(total):,} titles searched this round · {left:,} remaining"
            + "".join(f"<br><span class=ln>{x}.</span>" for x in sweep_skipped_words(sw)))


def sweep_skipped_words(sw):
    """1.1.3 (OPS-7): the titles the upgrade search found but doesn't search now, a sentence per reason, HTML"""
    met, held, rest = _int(sw.get("met")), _int(sw.get("held")), _int(sw.get("resting"))
    n, again = met + held + rest, _int(sw.get("held_done"))
    if not n:
        return []
    why = ([f"{met:,} already score what their profile asks for"] if met else []) + (
        [f"{held:,} held by its guards (<a href='/fix?tab=suggestions#held'>see why</a>"
         # PAGE-5: that list is longer than this number: it has the held titles searched before too
         + (f"; that list also has {again:,} it searched before" if again else "") + ")"] if held else []) + (
        [f"{rest:,} skipped for now"] if rest else [])
    return [f"Not searched now: {n:,} more. " + ", ".join(why)]


def stopped_now(word):
    """the search isn't going on by itself (held, an error, paused, off, stopping, stopped by you): no hit rate and
    no time estimate then, they would read as if it were"""
    return word in ("held", "error", "paused", "off", "stopping", "stopped by you")


_HELD_LOG = "<a href='/system/logs?job=verify&amp;level=error'>Config check log</a>"
_HELD_CHANGES = "<a href='/changes#plan'>Changes → Run plan</a>"


def held_cause(reason):
    """what a failed config check (the search's stored "verify failed (…)" reason) failed on: "key" (a key not
    saved), "down" (a library didn't answer), "crash" (the check stopped on an error: "exit N"), "scores" (a format
    or score differs, or the last plan wasn't applied) or "other" (a line it can't place)"""
    raw = str(reason or "").strip()
    mw = re.match(r"(?i:verify failed)(?: after Apply)?\s*\((.*)\)\s*\Z", raw, re.S)
    inner = (mw.group(1) if mw else raw).strip()
    if _ERR_UNSET_RX.search(inner) or re.search(r"\bnot set\b|\bno key for\b", inner, re.I):
        return "key"
    if re.search(r"not reachable|didn't answer|not answering", inner, re.I):
        return "down"
    if re.fullmatch(r"exit -?\d+", inner):
        return "crash"
    if setup_waiting(inner):
        return {"none": "unmanaged", "update": "update"}.get(setup_waiting(inner), "setup")
    if SWEEP_CONFIG_CHANGED_RX.match(inner):
        return "changed"
    if (inner.startswith("VERIFY FAILED") or re.search(r"didn't score|test release|not applied|wasn't applied", inner)
            or not inner):
        return "scores"
    return "other"


def held_todo(reason):
    """the held state's way out by cause: (the primary button (href, label), the "What to do" paragraph). Changes
    stays a second link where the cause isn't a score"""
    if reason == SWEEP_STATE_LOST:
        return (("/system/logs?job=service", "Service log"),
                "<p><b>What to do:</b> nothing. The log names the damaged file, which was kept.</p>")
    cause = held_cause(reason)
    if cause == "changed":
        return (("/system/tasks#job-verify", "Check config again"),
                "<p><b>What to do:</b> press Check config again. It only reads, and it also runs on its own tonight. "
                f"If it finds a format or score that differs, {_HELD_CHANGES} shows it.</p>")
    if cause == "unmanaged":
        return (("/settings?tab=libraries", "Open Settings → Libraries"),
                "<p><b>What to do:</b> nothing, if you only want to watch. For better files, make a library Managed, "
                "then read its plan on Changes and press Apply.</p>")
    if cause == "update":
        return (("/changes#plan", "Open Changes"),
                f"<p><b>What to do:</b> {_e(update_first_step())} The config check runs right after Apply, and the "
                "search goes on once it passes.</p>")
    if cause == "setup":
        return (("/changes", "Open Changes"),
                "<p><b>What to do:</b> finish the first Apply: read the plan on Changes, then press Apply. The config "
                "check runs right after it.</p>")
    if cause == "scores":
        return (("/changes#plan", "Open Changes"),
                # live review: two short sentences, not a wall (layout check)
                f"<p><b>What to do:</b> Radarr/Sonarr's formats or scores differ from your config. {_HELD_CHANGES} "
                f"shows how, and Apply puts yours back. {_HELD_LOG}</p>")
    if cause == "down":
        return (("/apps", "Open Apps"),
                "<p><b>What to do:</b> a library didn't answer, so the config check couldn't finish. Check that it is "
                "running and its address on <a href='/apps'>Apps</a>; the search goes on after the next config check "
                f"passes. {_HELD_LOG} · if the log names a format or score, {_HELD_CHANGES} shows it.</p>")
    if cause == "key":
        return (("/settings?tab=keys", "Save the key on Settings → Keys"),
                "<p><b>What to do:</b> a key the config check needs isn't saved, so it couldn't read the library. "
                "Save it on <a href='/settings?tab=keys'>Settings → Keys</a>; the search goes on after the next "
                f"config check passes. {_HELD_LOG} · {_HELD_CHANGES}</p>")
    return (("/system/logs?job=verify&level=error", "Config check log"),
            "<p><b>What to do:</b> the config check stopped on an error before it could compare your config with "
            "Radarr/Sonarr. Its log says what went wrong; the search goes on after the next config check passes. If the log "
            f"names a format or score, {_HELD_CHANGES} shows the difference.</p>")


def render_sweep_block(st, libs=None, lead_said=False, cap=None, anchor=True):
    """Upgrade search: the search's state with its way out, progress, the last searches and Stop. lead_said: the
    page's answer line above already says the state's sentence (search_summary_html), so only the pill stays here.
    cap: the searches a day it may make (the search report's caps.per_day), for "N of M searches in the last 24 h"
    (R2 S05-04). anchor: this card holds #sweep, where every "Upgrade search" link lands; False when the page's
    lead sentence above holds it (R2 S02-R2-11: the link lands on the sentence that says whether it ran)"""
    sw = st.get("sweep") or {}
    out = [f"<section id={'sweep' if anchor else 'sweep-now'}><h2>Now</h2>"]
    # the way out, by state: off → Schedule, paused (config) → Config backups, error (verify) → Changes, other
    # errors → the search's own log
    sfix = {"off": (schedule_url("sweep"), "Settings → Schedule"),
            "paused": ("/settings?tab=general#config-backups", "Config backups"),
            "error": ("/system/logs?job=sweep&level=error", "Upgrade search log")}.get(sw.get("state"))
    # 1.1.2 (R03-02): one state, as Status' tile and Tasks say it (sweep_now): the block first, then every safety
    # check it also waits on, and how long since the last search when that is over a day
    sn = sweep_now(st)
    shown = sn["state"]
    word, plain, detail = sn["word"], " ".join(sn["reasons"]), sn["detail"]
    if sn["stalled"] and not lead_said:
        out.append(f"<p class='warn swstall'>{sweep_lead_html(sn)}</p>")
        plain = ""
    if sfix and shown == "paused" and sw.get("reason") in _SWEEP_PAUSE_REASONS:
        sfix = None                                  # a pause for the check or an apply needs nothing from the owner
    todo = ""
    if sweep_report_only_now(sw):
        sfix = ("/settings?tab=general#report-only", "Settings → General")      # Report only first, whatever else
    elif word == "held":
        # what to do follows what the check failed on: a score or a plan not applied → Changes; a library that
        # didn't answer → Apps; a key not saved → Keys; a check that stopped on an error → its log. The line folded
        sfix, todo = held_todo(sw.get("blocked") or sw.get("reason"))
    elif word == "waiting on a safety check" and sweep_wait_unset(sw.get("reason")):
        g = sweep_wait_unset(sw.get("reason"))
        sfix = (guard_fix_href(g), f"Set up the {GUARD_NAMES[g]} check")
    # "Settings → Schedule" in a sentence and on a button is said once: the button (a link: secondary, with its →;
    # green is for the action, H10)
    # a config check to run: its read-only Run now right here, not a link to Tasks (F3-04)
    cc = run_now_cell("verify", (st.get("jobs") or {}).get("verify") or {}, "/search#sweep", "Check config again",
                      "small") if sn["check_config"] else ""
    out.append(f"<p>{sweep_pill('error' if sn['blocked'] else shown, sn['shown'])} {_e(plain if not lead_said else '')}"
               + (f" {cc}" if cc else f" <a class='btn small' href='{_e(sfix[0])}'>{_e(nav_words(sfix[1]))}</a>"
                  if sfix else "") + "</p>"
               + todo
               + (f"<details class=hfold><summary>The exact line</summary><p class=mut><code>{_e(detail)}</code>"
                  "</p></details>" if detail else ""))
    # R2 S05-04: when it goes on next, and the searches of the last 24 h against its daily cap, one line
    n24 = _int((st.get("sweep_day") or {}).get("searches"))
    cap_ = _int(cap)
    next_ = (f"<span class=ln>Next: {sweep_next_words(st, sn, '/search#sweep', run=not cc)}.</span> "
             if sw.get("enabled") else "")                  # off: its button above says where to turn it on
    lost = (st.get("sweep_day") or {}).get("searches", 0) is None
    out.append(f"<p class=mut>{next_}<span class=ln>The searches of the last 24 h can't be counted: their list can't be read.</span></p>" if lost
               else f"<p class=mut>{next_}<span class=ln>{n24:,}" + (f" of {cap_:,}" if cap_ else "")
               + f" {'search' if n24 == 1 and not cap_ else 'searches'} in the last 24 h"
               + ("" if cap_ else " (no daily cap)" if cap is not None else "")
               + (f", and {_int(st['sweep_page']):,} sent from the page" if _int(st.get("sweep_page")) else "") + ".</span></p>")
    # a check that can't be read holds it until the owner acts: no pace or estimate then either
    held_by_unset = shown == "waiting" and sweep_wait_unset(sw.get("reason")) and not sweep_report_only_now(sw)
    if sw.get("targets") is not None and not stopped_now(word) and not held_by_unset:
        out.append(f"<p class=swprog>{sweep_progress_html(sw)}</p>")
    elif sw.get("targets") is not None:
        out.append(f"<p class=mut>{_int(sw.get('done')):,} of {_int(sw.get('done')) + _int(sw.get('remaining')):,} titles searched so far."
                   + "".join(f" <span class=ln>{x}.</span>" for x in sweep_skipped_words(sw)) + "</p>")
    if st.get("recent_searches"):
        out.append(render_recent_searches(st["recent_searches"], st.get("now"), libs))
    elif sw.get("searches"):
        out.append(f"<details><summary>Last {plural(len(sw['searches']), 'search', 'searches')}</summary><pre>"
                   + _e("\n".join(sw["searches"])) + "</pre></details>")
    if sw.get("state") in ("running", "waiting") and sw.get("enabled") and not sw.get("stop_requested") \
            and not sweep_report_only_now(sw):     # Report only stops it already
        # A10: the words, then the button on its own row; a neutral button (green means go)
        # E33: the surprise first (a Stop that starts again by itself), then how to keep it off, then the how
        off_ = ((st.get("jobs") or {}).get("verify") or {}).get("enabled") is False      # C1-5: nothing would resume it
        words_ = ("<ul class=wwords>" + (f"<li><b>Stop upgrade search lasts:</b> {_e(SWEEP_NO_RESUME)}.</li>" if off_ else
                  "<li><b>Stop upgrade search is a pause:</b> it starts again by itself after the "
                  "next nightly config check passes.</li>") +
                  "<li>To keep it off, turn it off on <a href='/settings?tab=schedule'>Settings → Schedule</a>.</li>"
                  "<li>It stops after the batch it is on. Nothing it already grabbed is undone.</li></ul>")
        # R2 S10-19: while it is held, the way out above is the one action: Stop (a pause) is a small button, its
        # words folded
        out.append((f"<details class=hfold><summary>What Stop does</summary>{words_}</details>" if sn["held"]
                    else words_)
                   + "<div class=btnrow><form class=inline method=post action='/api/stop-sweep'><button"
                   + (" class=small" if sn["held"] else "") + " title='" + (
                       "It finishes the batch it is on, then stays stopped: the nightly config check is off" if off_ else
                       "A pause: it finishes the batch it is on, then starts again after the next nightly config check passes")
                   + "'>Stop upgrade search</button></form></div>")
    elif sw.get("stop_requested"):
        off_ = ((st.get("jobs") or {}).get("verify") or {}).get("enabled") is False
        out.append("<p class=warn>Stop requested. " + (f"{_e(SWEEP_NO_RESUME)}" if off_ else
                   "The upgrade search starts again after the next nightly config check passes") + ". It stops after its current batch. To keep it off: "
                   f"<a href='{schedule_href('sweep')}'>Schedule</a></p>")
    out.append("<p class=mut><a href='/system/logs?job=sweep'>Upgrade search log</a></p></section>")
    return "".join(out)


def upgrade_search_imports(up):
    """{library: {"upgrades", "searches", "yield_days", "days"}} from the upgrade report: the upgrades imported within
    a few days of an upgrade search, as Upgrades' per-library tile counts them (one source for both pages)"""
    out = {}
    insts = (up or {}).get("instances") if isinstance(up, dict) else None
    for n, r in (insts.items() if isinstance(insts, dict) else ()):
        y = r.get("sweep") if isinstance(r, dict) and isinstance(r.get("sweep"), dict) else None
        if y and _int(y.get("searches")):
            out[str(n)] = {"upgrades": _int(y.get("upgrades")), "searches": _int(y.get("searches")),
                           "yield_days": _int(y.get("yield_days")), "days": (_int(up.get("days")) or 30) + 3}
    return out


def held_check_words(texts):
    """one check's stored lines, alike but for their numbers, as one: "25–31 downloads queued (limit 20)" """
    nums = [re.findall(r"\d[\d.,]*", t) for t in texts]

    def span(vals):
        if len(set(vals)) == 1:
            return vals[0]
        try:
            ns = sorted(set(vals), key=lambda v: float(v.rstrip(".,").replace(",", "")))
        except ValueError:
            return "…"
        return f"{ns[0].rstrip('.,')}–{ns[-1]}"
    spans = iter([span([n[i] for n in nums]) for i in range(len(nums[0]))])
    return re.sub(r"\d[\d.,]*", lambda m: next(spans), texts[0])


def render_sweep_activity(sw):
    """Upgrade search: each library's searches and grabs over the last days (sweep_activity), and the days a safety
    check paused it"""
    sw = sw or {}
    if not (sw.get("libraries") or sw.get("held")):
        return ""
    imp = sw.get("imported") if isinstance(sw.get("imported"), dict) else {}
    # A11: the grabs columns only when some library's log can know of a grab
    known = any(v.get("grabbed") is not None and _int(v.get("searches")) for v in (sw.get("libraries") or {}).values())
    out = [f"<section id=searches-30d><h2>Last {_e(sw.get('days'))} days</h2><table><tr>"
           "<th>library</th><th class=num>searches</th>"
           + ("<th class=num>better copies grabbed (search log)</th><th class=num>grabbed per search</th>"
              if known else "")
           + ("<th class=num>upgrades imported after a search (Upgrades)</th>" if imp else "")
           + "<th class=num>titles left</th></tr>"]
    for n, v in sorted((sw.get("libraries") or {}).items()):
        s_, g_ = _int(v.get("searches")), _int(v.get("grabbed"))
        seen = v.get("grabbed") is not None
        rate = f"{g_ * 100 / s_:.0f}%" if s_ and seen else "-"
        ul_ = sw.get("upgrade_libs")
        # a library's fold on Upgrades exists only when the upgrade report lists it: no link to a missing place
        name_ = (f"<a href='{_e(upgrade_lib_href(n))}'>{_e(n)}</a>" if not isinstance(ul_, (list, set, tuple))
                 or n in ul_ else _e(n))
        out.append(f"<tr><td>{name_}</td>"
                   f"<td class=num>{_e(v.get('searches'))}</td>"
                   + (f"<td class=num>{g_ if seen else '-'}</td><td class=num>{rate}</td>" if known else "")
                   + (f"<td class=num>{_int((imp.get(n) or {}).get('upgrades')):,}</td>" if imp and n in imp else
                      "<td class=num>-</td>" if imp else "")
                   + f"<td class=num>{_e(v['remaining'] if v.get('remaining') is not None else '-')}</td></tr>")
    out.append("</table>")
    if sw.get("held"):
        # one line per check, its days after it; past a few days the count, with the dates folded under it
        by = collections.OrderedDict()
        for d, g in sw["held"].items():
            for x in (g if isinstance(g, (list, tuple)) else [g]):
                # 1.1.3 (LIB-9): the same check with another count ("25 downloads queued", "31 …") is one line
                by.setdefault(re.sub(r"\d[\d.,]*", "#", str(x)), []).append((str(x), day_label(d)))
        for got in by.values():
            guard, days = held_check_words([x for x, _d in got]), list(dict.fromkeys(d for _x, d in got))
            head = (f"Paused: {_e(guard)}, on" if ": " in guard or guard.startswith("a check on ") else
                    f"Paused by the {_e(guard)} check on") + f" {_e(plural(len(days), 'day'))}"
            out.append(f"<p>{head} ({_e(', '.join(days))})</p>" if len(days) <= 5 else
                       f"<details class=hfold><summary>{head}</summary><p class=mut>{_e(', '.join(days))}</p></details>")
    out.append(("<p class=mut>The search log sees only grabs made at once (a minimum-rank search). Radarr/Sonarr "
                "grabs the rest later. <a href='/upgrades#per-library'>Upgrades</a> counts the imports within a few "
                "days of a search, so its number differs.</p>" if known else
                "<p class=mut>Each search asks Radarr/Sonarr to look, and it grabs later on its own, so the search log "
                "can't count grabs. <a href='/upgrades#per-library'>Upgrades</a> counts the imports within a few days "
                "of a search.</p>") + "</section>")
    return "".join(out)


def give_up_skip(t, back, until=""):
    """Give up?'s second choice: Skip it for 90 days, one button; an already-skipped title says so, and until when
    (R2 S12-O5, R05-14: "resting until 2026-12-28", never a bare "skipped" under words that promise a button; Stop
    skipping is on Skipped in upgrade search, not here)"""
    if not t:
        return ""
    if t.get("snoozed"):
        return (f"<span class='pill p-off' title='Skipped in upgrade search: Stop skipping is under Skipped below'>"
                f"{_e(f'resting until {until}' if until else 'skipped')}</span> "
                "<a class=nw href='#skipped'>Skipped ↓</a>")
    return act_form(dict(t, do="snooze-series" if t.get("series") else "snooze", days="90", label="Skip 90 days",
                         aria=f"Skip in upgrade search for 90 days: {str(t.get('title') or '')[:200]}"), back, "small")


def search_totals(activity):
    """(searches, grabs, upgrades) over the libraries of the upgrade search's last days: grabs None when no library's
    log can know of one, upgrades (imported after a search) None with no upgrade report to count them (A11)"""
    act = activity if isinstance(activity, dict) else {}
    libs = [v for v in (act.get("libraries") or {}).values() if isinstance(v, dict) and _int(v.get("searches"))]
    grabs = [_int(v.get("grabbed")) for v in libs if v.get("grabbed") is not None]
    if not sum(grabs) and len(grabs) < len(libs):
        grabs = []                        # some library's grabs can't be known: no "0"
    imp = act.get("imported") if isinstance(act.get("imported"), dict) else {}
    ups = [_int(v.get("upgrades")) for v in imp.values() if isinstance(v, dict)]
    return sum(_int(v.get("searches")) for v in libs), sum(grabs) if grabs else None, sum(ups) if ups else None


def search_totals_words(activity):
    """the Last days fold's own summary: "467 searches, 152 upgrades imported after them" (A11)"""
    s_, g_, u_ = search_totals(activity)
    out = plural(s_, "search", "searches")
    if s_ and u_ is not None:
        out += (f", {plural(u_, 'upgrade')} imported after {'it' if s_ == 1 else 'them'}" if u_ else
                ", no upgrade imported after them yet")
    return out + (f", {g_:,} grabbed" if s_ and g_ is not None else "")


def search_summary_html(st, activity):
    """Upgrade search's plain answer: the state's own sentence (sweep_reason_words: the pill's word, said once), then,
    only while it goes on by itself, how often a search finds a better copy (with "that's normal"), the titles not
    searched for yet and about how long until each was, by kind (sweep_finish_words). Held, an error, paused, off, stopping or stopped by you: no rate and no estimate"""
    sw = (st or {}).get("sweep") or {}
    state = "stopping" if sw.get("stop_requested") and sw.get("enabled") else str(sw.get("state") or "")
    word, plain = "", ""
    if state:
        sn = sweep_now(st)                  # one state with Status and Tasks (1.1.2): the block, then the waits
        word, plain = sn["word"], (sn["lead"] if sn["stalled"] else " ".join(sn["reasons"]))
    head = plain.rstrip(".")
    if word == "searching":
        head = "Searching now"
    s_, g_, u_ = search_totals(activity)
    bits = []
    # a check that isn't set up holds it until the owner acts: no pace or estimate either
    if not stopped_now(word) and not sweep_wait_unset(sw.get("reason") if state == "waiting" else ""):
        found = (activity or {}).get("found")            # what the searches brought (the upgrade report's counts)
        if found and found["judged"] >= arrtool.FIND_RATE_MIN:
            bits.append(found_rate_words(found))
        elif s_ >= arrtool.FIND_RATE_MIN and g_:
            n = max(1, round(s_ / g_))
            bits.append(f"about 1 in {n} searches grabs a better copy"
                        + (" (that's normal)" if 3 <= n <= 30 else ""))
        elif s_ and g_:
            bits.append(f"{g_:,} of {s_:,} searches grabbed a better copy so far")
        elif s_ and u_:
            # live review (library-2): the search log recorded no grab, but Upgrades traces imports to the searches:
            # say Upgrades' number, never "no better copy found"
            bits.append(f"{u_:,} upgrade{'' if u_ == 1 else 's'} imported within a few days of its searches "
                        "(Upgrades' count)")
        elif s_:
            bits.append(f"{s_:,} searches in {_int((activity or {}).get('days')) or 30} days"
                        + (", no better copy found yet" if g_ is not None else
                           ", no upgrade imported after them yet" if u_ is not None else ""))
        if s_ and found and found["judged"] < arrtool.FIND_RATE_MIN:
            bits.append(_e(found_rate_words(found)))
        if sw.get("targets") is not None:
            bits += sweep_finish_words(sw)
    if not head and not bits:
        return ""
    if not bits:
        return f"<p class=pans><b>{_e(head)}</b>.</p>"
    # review 5 (C5, C6): one fact a line, never a "; " join
    lead = f"<span class=ln><b>{_e(head)}</b>.</span>" if head else ""
    return "<p class=pans>" + lead + "".join(f"<span class=ln>{b[0].upper() + b[1:]}.</span>" for b in bits) + "</p>"


GUARD_UNSET_WORDS = ("Not set up: pick one on Settings → General → Safety checks. The search won't start until it is "
                     "set or turned off.")
GUARD_UNREAD_WORDS = ("Set, but it can't be read: check its path or mount on Settings → General → Safety checks. The "
                      "search won't start until it can be read or is turned off. The exact reading is on hover.")


def guard_unset(g):
    """a cache, mover or parity check with no path set at all (not one set up whose reading failed)"""
    return (guard_not_set_up(g) and str(g.get("guard")) in GUARD_NAMES
            and "is not set" in str(g.get("detail") or ""))


def guard_unreadable(g):
    """a cache, mover or parity check that is set up but can't be read (a missing mount, an unreadable path, the
    server not answering over SSH): it waits, but not because the mover runs or a parity check is going"""
    return (guard_not_set_up(g) and str(g.get("guard")) in GUARD_NAMES and not guard_unset(g)
            and g.get("state") == "wait")


def guard_brief(g):
    """one check's reading in a few words for the folded summary: "9 of 25" for the queue"""
    d = str(friendly_error(g.get("detail")) or "")
    m = re.match(r"(\d+) downloads? .*\(limit (\d+)\)", d)
    return f"{m.group(1)} of {m.group(2)}" if m else d[:36]


def retest_lines_html(sw):
    """what the automatic indexer test (indexer-retest, 1.2.2) last did, a line a library (indexer_retest_lines: the
    last 24 hours): on Status and under Upgrade search's Safety checks"""
    lines = (sw or {}).get("retest")
    return "".join(f"<p class='mut retest'>Indexers of {_e(x)}. <a class=nw href='/indexers#indexer-retest'>Indexers →</a>"
                   "</p>" for x in (lines if isinstance(lines, list) else [])[:20])


def mover_job_hidden(static, on, ran, block):
    """1.3.0 (U2-6): the job that pauses torrents for Unraid's mover isn't listed on a static connection (no Unraid)
    while nobody set it up: off, never run, and nothing saved in Mover pause (Settings → Rules → Torrent jobs)"""
    return bool(static) and not on and not ran and not any(v for k, v in (block or {}).items() if not str(k).startswith("_"))


def render_safety(guards, sw):
    """Status' safety checks: when every one in use says OK, one line ("Queue OK (9 of 25) · 3 not running (cache, mover, parity): a static connection can't
    run them") with the
    table folded under it; otherwise the table, open. Each row says when that check makes the upgrade search wait;
    a check with no path set says "not set up", never "says wait" or a config key"""
    guards = guards or []
    static = any(str(g.get("detail") or "").startswith("static connection") for g in guards)
    waits = {"cache": "the cache is filling up", "mover": "the mover is running", "parity": "a parity check, sync or disk clear runs, or an array disk is disabled",
             "queue": "the download queue is busy", "disk": "a watched disk is too full",
             "cloudflare": SWEEP_WAITS_WHEN["cloudflare"]}

    def detail(g):
        # a static connection's "can't run here" is said once, under the table, not on every row; a check with no
        # path set says what to do, the raw line on hover
        d = str(g.get("detail") or "")
        if d.startswith("static connection"):
            return "needs Unraid: can't run here"
        if d.startswith("turned off in sweep.skip_guards"):
            return "turned off: this server has none"
        if guard_unset(g):
            return GUARD_UNSET_WORDS
        if guard_unreadable(g):
            return GUARD_UNREAD_WORDS
        return re.sub(r" \(None\)", "", str(friendly_error(guard_plain(d)) or ""))

    def fix(g):
        # a check it can't read (no path set, or unreadable): straight to that check's choices
        n = str(g.get("guard"))
        return (f"<a class='btn small' href='{guard_fix_href(n)}' aria-label='Fix the {_e(GUARD_NAMES[n])} check'>"
                "Fix it →</a>" if n in GUARD_NAMES and g.get("state") not in ("ok", "n/a") and guard_not_set_up(g)
                else "")

    def pill(g):
        if guard_unset(g) and g.get("state") == "wait":
            return "<span class='pill p-find'>not set up</span>"
        if guard_unreadable(g):
            return "<span class='pill p-find'>can't be read</span>"
        return guard_pill(g["state"])

    def when(g):
        if guard_unset(g):
            return "always, until it is set up or turned off"
        if guard_unreadable(g):
            return "always, until it can be read or is turned off"
        return waits.get(str(g['guard']).split()[0].lower(), 'it says no')
    # live review mobile-20: a check that doesn't hold the search (ok, or not used here) is marked, so a phone shows
    # it as one short line and gives the room to the one that says wait
    rows = "".join(f"<tr{' class=gok' if g.get('state') in ('ok', 'n/a') and not fix(g) else ''}><td>{_e(g['guard'])}</td>"
                   f"<td>{pill(g)}</td>"
                   f"<td class=mut>{_e(when(g))}</td>"
                   f"<td title='{_e(g.get('detail') or '')}'>{_e(detail(g))}</td><td>{fix(g)}</td></tr>" for g in guards
                   if not (static and str(g.get("detail") or "").startswith("static connection")))
    if static:
        # 1.3.0 (U2-6): one line for the checks only Unraid has, not a row each
        rows += ("<tr class=gok><td>" + _e(", ".join(str(g["guard"]) for g in guards if str(
            g.get("detail") or "").startswith("static connection"))) + f"</td><td>{guard_pill('n/a')}</td>"
            "<td class=mut>never here</td><td>needs Unraid: can't run here</td><td></td></tr>")
    if sweep_report_only_now(sw):
        rows += ("<tr><td colspan=5 class=warn>upgrade search paused: all changes are paused (Settings → General)</td></tr>")
    elif sw.get("waiting_on"):
        # 1.1.2 live review (library-3, mobile-2): a check the search waits on that has no row above (the indexer
        # check, Radarr/Sonarr health, …) is a row of its own, its reason whole; one with a row says so in it
        own = sweep_wait_list({"sweep": sw})
        named = {str(g.get("guard") or "").split(" ")[0].lower() for g in guards if isinstance(g, dict)}
        for k, text, short in own:
            if k not in named:
                rows += (f"<tr><td>{_e(k if k == 'indexers' else short)}</td><td>{guard_pill('wait')}</td>"
                         f"<td class=mut>{_e(SWEEP_WAITS_WHEN.get(k, 'it says no'))}</td>"
                         f"<td>{_e(text)}</td><td></td></tr>")
        unset = sweep_wait_unset(sw.get("reason"))      # not set up or not readable: its row above says so
        on_ = own[0][2] if own else f"the {GUARD_WAIT_NAMES[unset]} check" if unset else "a safety check"
        # quiet hours, a search limit or room for a costly title is no safety check: Now, above, says that wait
        if own or unset or sweep_reason_words("waiting", str(sw.get("reason") or ""))[0] == "waiting on a safety check":
            rows += (f"<tr><td colspan=5 class=warn>upgrade search waiting on {_e(on_)} since "
                     f"{when_text(sw['waiting_since'])}</td></tr>")
    retest = retest_lines_html(sw)
    at = next((str(g.get("checked")) for g in guards if isinstance(g, dict) and g.get("checked")), "")
    cache_used = any(str(g.get("guard")) == "cache" and g.get("state") != "n/a" for g in guards)
    table = ("<table><tr><th>check</th><th>state</th><th>waits when</th><th>detail</th><th></th></tr>" + rows + "</table>" +
             (f"<p class=mut>Checked at {_e(at[:5])}. Read again at most once a minute."
              + (" A full cache empties when Unraid's mover runs (Unraid: Main → Move)." if cache_used else "")
              + "</p>" if at else ""))
    note = (f"<p class=mut>{_e(arrtool.STATIC_GUARDS_WORDS)} A free-space limit works with any connection: set it in "
            "the <span title='Config file: sweep.disk_guards'>config file</span>.</p>" if static else "")
    if any(guard_not_set_up(g) and str(g.get("guard")) in HOST_GUARD_ROWS for g in guards):
        note += (f"<p>A check it can't read keeps the search waiting: <a href='{GUARD_SETUP_HREF}'>set the cache, mover and "
                 "parity checks on Settings → General → Safety checks →</a></p>")
    used = [g for g in guards if g.get("state") != "n/a"]
    # 1.3.0 (S2-3): quiet hours, a limit, making room or the plan first is no check that says no: one line then too
    calm = not sw.get("waiting_on") or not sweep_wait_list({"sweep": sw}) and sweep_reason_words(
        "waiting", str(sw.get("reason") or ""))[0] in SWEEP_NORMAL_WAITS
    if used and all(g.get("state") == "ok" for g in used) and calm:
        brief = " · ".join(f"{str(g['guard'])[:1].upper() + str(g['guard'])[1:]} OK"
                           + (f" ({guard_brief(g)})" if g.get("detail") else "") for g in used)
        na = len(guards) - len(used)
        # the checks that can't run here are gray: they say nothing is fine, only that they don't run
        # review 6 (F1-15): on a static connection they don't run, said as Settings → General says it, never "need"
        off_ = [str(g.get("guard") or "") for g in guards if g.get("state") == "n/a"]
        rest = (f" <span class=mut>· {na} not running ({_e(', '.join(x for x in off_ if x))}): a static "
                "connection can't run them</span>" if static else f" <span class=mut>· {na} not used here"
                "</span>") if na else ""
        return (f"<section id=safety><details><summary><b>Safety checks:</b> <span class=ok>{_e(brief)}</span>{rest}"
                f"</summary>{table}{note}</details>{retest}</section>")
    return f"<section id=safety><h2>Safety checks</h2><p class=mut>The upgrade search waits while one says no.</p>" \
        f"{retest}{table}{note}</section>"


def audit_when(a):
    """the audit report's time from its file name (audit-YYYYMMDD-HHMMSS.md) as an ISO string, or None"""
    m = re.match(r"^audit-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)\.md\Z", str((a or {}).get("file") or ""))
    return "{}-{}-{}T{}:{}:{}".format(*m.groups()) if m else None


def render_status_audit(a, job=None, at=None, unchecked=None):
    """Status' audit line: how old it is and each library's mis-scored files (a link to Mis-scored files); the codec
    mix is on Trends. With no audit yet, its Run now. at: the audit's time as Mis-scored files has it (Trends passes
    the mis-scored report's, so the two pages never give one audit two ages); else the report file's name.
    unchecked: mismatch_counts' "unchecked" (library -> read_only / not_audited): a library the mis-scored report
    doesn't cover is "not in the last audit" here too, never "none mis-scored", and left out of the count"""
    unchecked = unchecked if isinstance(unchecked, dict) else {}
    if not a:
        if job and (job.get("running") or job.get("queued")):        # not "runs nightly" while it is queued
            return f"<section id=audit><h2>Library audit</h2>{job_busy_line('audit', job)}</section>"
        rn = run_now_cell("audit", job or {}, "/", "Run the audit now") if job else ""
        nx = parse_iso((job or {}).get("next"))
        when = f"next at {nx:%H:%M}" if nx else "nightly"
        return (f"<section id=audit><h2>Library audit</h2><p class=mut>No audit yet: the {_e(job_label('audit')[0])} runs "
                f"{when}.</p>{rn}</section>")
    libs, total, n, with_ = [], 0, 0, 0
    clean_names, skip_names = [], []
    for lib, v in sorted(a["libraries"].items(), key=lambda kv: (kv[1]["protected"], -(kv[1]["misscored"] or 0))):
        if v["protected"]:
            libs.append(f"<li>{_e(lib)} <span class=mut>(Read only: not checked)</span></li>")
            skip_names.append(str(lib))
            continue
        if unchecked.get(lib) == "not_audited":
            # Mis-scored files says "Not checked (not in the last audit)": the same words here, not "none mis-scored"
            libs.append(f"<li>{_e(lib)} <span class=mut>({_e(UNCHECKED_WORDS['not_audited'])})</span></li>")
            skip_names.append(str(lib))
            continue
        m = _int(v.get("misscored"))
        if not m:
            clean_names.append(str(lib))
        total, n, with_ = total + m, n + 1, with_ + (1 if m else 0)
        cnt = (f"<a href='{_e(page_url('/mismatches', lib=lib))}'>{plural(m, 'mis-scored file')}</a>" if m else
               "<span class=ok>none mis-scored</span>")
        libs.append(f"<li>{_e(lib)}: {cnt}</li>")
    when = at if at and local_dt(at) else audit_when(a)
    # with every library Read only nothing was scored: say so, never "0 mis-scored files in 0 libraries"
    found = (f"<a href='/mismatches'>{plural(total, 'mis-scored file')}</a> in "
             # review 4 (A6): the libraries that have them; the rest are the fold's "N more libraries" below, so no
             # second total ("2 of the 3 it read", then "the other 3") sits beside the first
             f"{plural(with_ if with_ else n, 'library', 'libraries')}" if n else
             f"mis-scored files not checked. {RO_NOT_SCORED_HTML}")
    lst = "<ul class=alist>" + "".join(libs) + "</ul>"
    if n and not total:
        # B29: nothing mis-scored anywhere is one line, not a bullet per library saying "none"; the list in a fold
        skipped = len(libs) - n
        found = ("<span class=ok>0 mis-scored</span> in "
                 + (f"all {n:,} libraries" if n > 1 else "the library") + " it checked"
                 + (f"; {skipped:,} not checked (Read only or not in the last audit)" if skipped else ""))
        lst = f"<details class=hfold><summary>The libraries</summary>{lst}</details>"
    elif n and with_ < len(libs):
        # F25 (1.0.8): the libraries with mis-scored files are listed; the ones with none, and the ones not checked,
        # are one line with their list in a fold, not a bullet each saying "none"
        hit = [x for x in libs if "<a href=" in x]
        rest = [x for x in libs if "<a href=" not in x]
        clean, skip = n - with_, len(libs) - n
        # review 5 (A6): a few libraries are named, so the fold title says which ones the tile's and the table's
        # counts leave out ("sonarr-anime with none mis-scored, sonarr-4k and radarr-4k not checked")
        words = ", ".join(w for w in ((f"{audit_names(clean_names, clean)} with none mis-scored" if clean else ""),
                                      (f"{audit_names(skip_names, skip)} not checked" if skip else "")) if w)
        lst = ("<ul class=alist>" + "".join(hit) + "</ul>"
               + f"<details class=hfold><summary>{len(rest):,} more {'library' if len(rest) == 1 else 'libraries'}: "
               f"{_e(words)}</summary>"
               + "<ul class=alist>" + "".join(rest) + "</ul></details>")
    # the counts it says, for tools/numbers_table.py: every library, the ones checked, the ones with mis-scored files
    counts = data_counts(misscored=total, libraries=len(libs), checked=n, with_misscored=with_,
                         unchecked=len(libs) - n)
    return (f"<section id=audit{counts}><h2>Library audit</h2><p><span title='{_e(a.get('file') or '')}'>"
            f"{when_text(when) if when else _e(a.get('file') or '')}</span>: {found}"
            "</p>" + lst + "</section>")


def audit_names(names, n):
    """the Library audit fold's libraries of one kind: their names when there are 3 or fewer ("a", "a and b",
    "a, b and c"), else the count"""
    names = [str(x) for x in names or []]
    if not names or len(names) != n or n > 3:
        return f"{n:,}"
    return names[0] if n == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def status_guard_gaps(st):
    """the safety checks the upgrade search waits on that can't be read (not set up), only while the search is on
    (or says itself what it waits on): an idle search waits on nothing. [] when there are none"""
    sw = st.get("sweep") or {}
    if not (sw.get("enabled") or sw.get("state") in ("running", "waiting")):
        return []
    return [g for g in st.get("guards") or [] if isinstance(g, dict) and g.get("state") == "wait"
            and not str(g.get("guard") or "").startswith(("cache", "disk")) and guard_not_set_up(g)]


# Status' card for a safety check that isn't set up: its two ways out, each a short step (the Unraid template's path
# for the first; the second needs nothing on the server). Fixed HTML: the page's own words, the choices in bold
GUARD_CARD_STEPS = {
    "cache": ("Add the Download cache pool path in " + _e(TEMPLATE_EDIT_WORDS) + ", restart the container, then pick "
              "<b>Check it, reading:</b> /host/cache on Settings → General → Safety checks.",
              "Or, if this server has no download cache pool, pick <b>This server has none</b> there."),
    "mover": ("Add the Host /var/run path in " + _e(TEMPLATE_EDIT_WORDS) + ", restart the container, then pick "
              "<b>Check it, reading:</b> /host/run/mover.pid on Settings → General → Safety checks.",
              "Or, if this server has no Unraid mover, pick <b>This server has none</b> there."),
    "parity": ("Pick <b>Check it, reading:</b> /proc/mdstat on Settings → General → Safety checks.",
               "Or, if this server has no Unraid parity, pick <b>This server has none</b> there.")}


SWEEP_ALSO_WAITS = "It is also waiting on"      # sweep_now's second sentence, after the reason that comes first


def guard_gaps_card(gaps, report_only=False, first=""):
    """Status: the upgrade search waits on checks that can't be read. A title naming them, each one's two ways out as
    a short numbered list, and one button to Settings → General → Safety checks (HTML). report_only: Report only
    pauses the search first, so the card names it first and the checks as what waits after it. first: Status' line
    about the search (sweep_status_line's inside, server-made HTML), said first in the card instead of a card of
    its own (R2 S10-14): every reason it is held, then the steps"""
    named = [GUARD_NAMES[str(g.get("guard"))] for g in gaps if str(g.get("guard")) in GUARD_NAMES]
    title = ("The upgrade search is waiting for the " + " and ".join(named)
             + (" checks" if len(named) > 1 else " check") if named and SWEEP_ALSO_WAITS not in first
             else "The upgrade search is waiting")       # R4-7: the line under it names another reason first
    # B10: a check with no setting to make (the Cloudflare cache is down, a queue can't be read) says what is wrong
    others = [g for g in gaps if str(g.get("guard")) not in GUARD_NAMES]
    cf = next((guard_plain(g.get("detail")) for g in others if guard_plain(g.get("detail")) in (CF_DOWN, CF_ODD)), "")
    if others:
        what = cf or "a safety check can't be read"
        title += f", and {what}" if named else f": {what}"
    body = []
    if report_only:
        title = ("Not set up: the " + " and ".join(named) + (" checks" if len(named) > 1 else " check") if named
                 else (cf[:1].upper() + cf[1:]) if cf else "A safety check can't be read")
        body.append("<p>The upgrade search is paused first by Pause all changes (Settings → General). Once writers are "
                    "back on, it waits for this too:</p>")
    for g in gaps:
        name = str(g.get("guard") or "")
        lead = f"<p><b>{_e(GUARD_NAMES[name].capitalize())} check</b></p>" if len(gaps) > 1 and name in GUARD_NAMES \
            else ""
        steps = GUARD_CARD_STEPS.get(name)
        if steps is None and guard_plain(g.get("detail")) in (CF_DOWN, CF_ODD):
            down = guard_plain(g["detail"]) == CF_DOWN
            body.append(("<p>Is it running? " if down else "<p>Is its address right? ")
                        + ("" if first else "The upgrade search goes on by itself once it can read the cache. ")
                        + "<a class=nw href='/apps#other-apps'>Apps → Other apps</a></p><details class=hfold><summary>"
                        f"The exact error</summary><p class=mut>{_e(arrtool.redact(str(g['detail'])))}</p></details>")
            continue
        body.append(lead + ("<ol class=gsteps>" + "".join(f"<li>{x}</li>" for x in steps) + "</ol>" if steps else
                            f"<p>{_e(guard_gap_words(g))}</p>"))
    if first:
        body.insert(0, first)
    if not named:                    # nothing to set there: the checks' own table
        return (f"<section class='warn gaps'{' id=swnow' if first else ''}><h2>{_e(title)}</h2>{''.join(body)}"
                "<p><a class='btn small' href='/search#safety'>Open Safety checks →</a></p></section>")
    return (f"<section class='warn gaps'{' id=swnow' if first else ''}><h2>{_e(title)}</h2>{''.join(body)}"
            "<p><a class='btn small' "
            f"href='{GUARD_SETUP_HREF}' title='Settings → General → Safety checks'>Open Safety checks →</a></p></section>")


def setup_hide_form(short=False):
    """Hide for the next setup step (the service's own state: it comes back when a step changes). short: the
    button alone (the hero's Next step line), its hover text saying when it comes back"""
    return (f"<form class=inline method=post action='{_e(SETUP_HIDE_POST)}'><button class=small title='Hidden, "
            "it comes back when a step is done or undone. Setup stays in the sidebar.'>Hide</button>"
            + ("" if short else " <span class=mut>until a step changes</span>") + "</form>")


def setup_banner_needed(st, cl, na, counted):
    """R6: the Setup banner under the tiles only when it says more than the hero's Next step line: the upgrade
    search's warning, or a next step that is about a library that is gone or down. Otherwise the hero's line (and its
    Hide) is the one place setup is said"""
    if not setup_next_line(st):
        return True
    if setup_sweep_warning(cl, na=na):
        return True
    nxt = next((x for x in counted if not x[1]), None)
    if nxt and nxt[0] == "every library reachable":
        gone_ = set(st.get("gone_libs") or [])
        down = [x for x in (st.get("fleet") or {}).get("unreachable") or [] if x not in gone_]
        return bool(gone_ or down)
    return False


def render(st, libs=None):
    busy = any(j.get("running") or j.get("queued") for j in (st.get("jobs") or {}).values())
    cl = st.get("checklist") or []
    na = st.get("setup_na") or {}
    # a step that isn't needed here (Setup lists it as such) neither keeps the banner up nor is its "next"; nor is an
    # optional one
    counted = setup_counted(cl, na)
    gaps = status_guard_gaps(st)
    open_ = counted and not all(x[1] for x in counted) and not st.get("setup_hidden")
    banner = open_ and setup_banner_needed(st, cl, na, counted)
    # V6: the hero's Next step line carries Hide whenever it is shown; the banner then adds only what the line doesn't
    # say (a library whose folder is gone, the upgrade search's warning), never the step a second time
    hero = needs_you_html(st, hide=bool(open_))
    hero_next = "class=nextstep" in hero
    # after an update: plan and Apply, and the reports from before it (Run all out of date), until an Apply passes
    # 1.1.3 (B1): with a change staged the hero's step says the update's plan too, and holds the page's green button
    in_step = "<li class=step>" in hero
    # 1.1.6: the amber "has changes to apply" row says the update's plan and Apply: once
    said_ = any(p.get("key") == UPDATE_ALERT for p in st.get("problems") or [] if isinstance(p, dict))
    out = [hero, after_update_html(st.get("after_update"), planned=in_step or said_, main=not (hero_next or in_step),
                                   jobs=st.get("jobs") or {}, now=st.get("now"), quiet=st.get("never_applied") is True,
                                   reader=st.get("reader") is True),
           status_tiles(st)]
    # the safety-check card below names the next step itself: the Setup banner (with no warning of its own) would
    # only say it a third time
    if banner and not (gaps and not setup_sweep_warning(cl, na=na)):
        # one line: where setup is and its next step; Hide's hover text says when it comes back
        done = sum(1 for x in counted if x[1])
        nxt = next(x for x in counted if not x[1])
        gone_ = set(st.get("gone_libs") or [])
        down = [x for x in (st.get("fleet") or {}).get("unreachable") or [] if x not in gone_]
        # the next step's own page (one hop, not two), and Setup's warning when it applies; a step undone
        # because an app is down says that (Broken now has its row), not "Connect to every library"
        sw_ = setup_sweep_warning(cl, na=na)
        step = (f"{_e(', '.join(sorted(gone_)[:3]))}: its appdata folder is gone, so remove it on <a href="
                "'/settings?tab=libraries#find'>Settings → Libraries</a>. " if nxt[0] == "every library reachable"
                and gone_ else
                # no cause here: Broken now says each one's (a refused key is not an app that is down)
                f"{_e(', '.join(str(x) for x in down[:3]))} can't be read: "
                f"{'its row is' if len(down) == 1 else 'their row is'} under Broken now. "
                if nxt[0] == "every library reachable" and down else
                f"next, <a href='{_e(SETUP_STEP_PAGE.get(nxt[0], '/setup'))}'>"
                f"{_e(SETUP_STEPS.get(nxt[0], (nxt[0],))[0])} →</a> ")
        warn_ = f"<div class=warn>{setup_sweep_warning_html(cl, na=na)}</div>" if sw_ else ""
        if hero_next:
            gone_line = (f"<p>{step}</p>" if nxt[0] == "every library reachable" and (gone_ or down) else "")
            if gone_line or warn_:
                out.append(f"<section class='warn setup1 s1extra'>{gone_line}{warn_}</section>")
        # the line and Hide on one row (Hide at its right end), Setup's warning on a line of its own
        else:
            out.append(f"<section class='warn setup1'{data_counts(done=done, steps=len(counted))}><div class=s1top><span>"
                       f"<b>Setup {done} of {len(counted)} done:</b> {step}"
                       "<a class='mut nw' href='/setup'>all steps</a></span>" + setup_hide_form() +
                       "</div>" + warn_ + "</section>")
    out.append(status_recommend_html(st.get("recommended_open")))
    sec = st.get("security") or {}
    if sec.get("proxy_seen") and not sec.get("token") and not sec.get("password"):
        # 1.1.5: No login on this network never counts through a proxy (Handler._lock), so nothing is shown there
        out.append(f"<section class=warn>Someone opened this page through a reverse proxy (first seen "
                   f"{_e(sec['proxy_seen'][:16].replace('T', ' '))}). No login on this network doesn't count there, so "
                   "they only see the page that asks for a password. To use it through the proxy, "
                   "<a class='btn small' href='/settings?tab=login'>Set a "
                   "page password →</a> or else keep the page off the proxy. <details><summary>Config file and command line"
                   f"</summary><p class=mut>Or set {TOKEN_ENV} on the container.</p></details></section>")
    if sec.get("token_short"):
        out.append(f"<section class=warn>{TOKEN_ENV} is shorter than {TOKEN_MIN} characters: easier to guess, and a "
                   "value under 8 characters isn't hidden from logs. Set a longer one on the container and restart "
                   "it, or remove it and use a <a href='/settings?tab=login'>page password</a> instead."
                   "<details><summary>Config file and command line</summary><p class=mut>A good value: "
                   "<code>openssl rand -hex 24</code></p></details></section>")
    if sec.get("forward_auth") and sec.get("forward_auth_wide"):
        out.append("<section class=warn>service.trusted_proxy.cidrs lists " +
                   ", ".join(f"<code>{_e(c)}</code>" for c in sec["forward_auth_wide"]) +
                   ", more than the proxy's own address. Docker hands some connections to the page from its "
                   "network's gateway (IPv6 ones, ones from the host itself), and every other container on that "
                   "network is inside the range too: any of them can send the header and act as you. List only "
                   "the proxy's own address, as a <code>/32</code>.</section>")
    if sec.get("proxy_untrusted") and (sec.get("token") or sec.get("password")):
        pa = str(sec["proxy_untrusted"])
        tp_ex = json.dumps({"service": {"trusted_proxy": {"cidrs": [pa + ("/128" if ":" in pa else "/32")],
                                                          "header": None}}})
        out.append(f"<section class=warn>This page is reached through a reverse proxy at <code>{_e(pa)}</code> "
                   "that isn't listed as trusted, so every login seems to come from that one address: a few wrong "
                   "passwords from anyone who reaches the proxy make everyone's login wait. List the proxy's address "
                   "in the config (service.trusted_proxy)."
                   "<details><summary>Config file and command line</summary><p class=mut>Add to instances.json: "
                   f"<code>{_e(tp_ex)}</code> (with your ForwardAuth header instead of null if the proxy logs you "
                   "in).</p></details></section>")
    if sec.get("forward_auth") and not sec.get("token") and not sec.get("password"):
        out.append("<section class=warn>service.trusted_proxy (ForwardAuth) is set, but the page has no password or "
                   "token, so it is open to anyone who reaches it directly. ForwardAuth only adds a way to log in. "
                   "<a class='btn small' href='/settings?tab=login'>Set a page password →</a>"
                   f"<details><summary>Config file and command line</summary><p class=mut>Or set {TOKEN_ENV} on the "
                   "container.</p></details></section>")
    # the app problems are rows of Broken now (the one list in the hero); a Cloudflare cache backing off is only said
    fl = st.get("fleet") or {}
    bb = fl.get("cloudflare") or {}
    if bb.get("backoff") and not bb.get("error"):
        out.append(f"<section class=warn><p>Cloudflare cache backing off: {_e(', '.join(bb['backoff']))} <a "
                   "href='/apps#other-apps'>Apps → Other apps</a></p></section>")
    # the upgrade search, its safety checks, disk space and the audit have their own pages now (Upgrade search,
    # Storage, Trends): Status keeps their tiles, and a line naming every check the search waits on (a full disk is a
    # row of Broken now)
    sw = st["sweep"]
    line_ = sweep_status_line(st)
    if gaps:
        # R2 S10-14, S05-04: the hold is said once: the card with the steps, the line's words at its top
        m_ = re.match(r"<section class='warn swnow' id=swnow>(.*)</section>\Z", line_, re.S)
        out.append(guard_gaps_card(gaps, report_only=sweep_report_only_now(sw), first=m_.group(1) if m_ else ""))
    else:
        out.append(line_)
    retest = retest_lines_html(sw)
    if retest:
        out.append(f"<section id=retest>{retest}</section>")
    out.append(zone_card())               # a setup problem: every time on the site can be hours off
    out.append(render_recent_upgrades(st.get("recent_upgrades"), st.get("now"), libs, limit=RECENT_UPGRADES_SHOWN,
                                      total=st.get("recent_upgrades_total")))
    out.append(now_playing_html(st.get("now_playing")))
    # the after-update bar is amber only when nothing else on Status is: beside other warnings it is a plain note
    if out[1] and any(re.search(r"class=(?:'warn\b|warn\b|\"warn\b)", x) for i, x in enumerate(out) if i != 1):
        out[1] = out[1].replace("<section class='warn afterup'", "<section class='note afterup'", 1)
    return page("Status", all_libraries_links("".join(out)), refresh=30 if busy else False, current="/")


_LIB_PAGE_HREF_RX = re.compile(r"href='(/(?:fix|upgrades|mismatches|queue|storage))(\?[^'#]*)?(#[^']*)?'")


def all_libraries_links(html):
    """1.1.2 (R04-5): Status' links to a page that remembers its library filter carry an empty lib=, so the page
    opens on every library and shows the number Status said (a link that names its library keeps it)"""
    def fix(m):
        path, query, frag = m.group(1), m.group(2) or "", m.group(3) or ""
        if re.search(r"(?:\?|&(?:amp;)?)lib=", query):
            return m.group(0)
        query = (query + "&amp;lib=") if query else "?lib="
        return f"href='{path}{query}{frag}'"
    return _LIB_PAGE_HREF_RX.sub(fix, html)


def sweep_status_line(st, back="/"):
    """Status' one line about the upgrade search under the tiles, from sweep_now (1.1.2, R03-02): a held search
    says every reason in one card, the block first ("Held until the config check passes … It is also waiting on:
    parity check is running."), never "It goes on by itself" while a block or a check that isn't set up remains;
    a search that goes on by itself names what it waits on; a stall leads with its age and the Check config button"""
    sw = st.get("sweep") or {}
    if sweep_report_only_now(sw):
        return ""
    sn = sweep_now(st)
    btn = run_now_cell("verify", (st.get("jobs") or {}).get("verify") or {}, back, "Check config again", "small") \
        if sn["check_config"] else ""
    link = " <a class=nw href='/search#sweep'>Upgrade search →</a>"
    if sn["held"]:
        if not (sn["stalled"] or (sn["waits"] and sn["blocked"])):
            return ""                        # the tile says it whole: nothing else waits
        said = sweep_lead_html(sn, link) if sn["lead"] else _e(" ".join(sn["reasons"])) + link
        return (f"<section class='warn swnow' id=swnow><p>{said}</p>"
                + (f"<div class=btnrow>{btn}</div>" if btn else "") + "</section>")
    # 1.1.2 live review (core-1): the checks the tile names (sweep_now's wait_list, the search's own first), whole
    said = sn["waits"]
    if not said:
        return (f"<section class='warn swnow' id=swnow><p>{sweep_lead_html(sn, link)}</p></section>"
                if sn["stalled"] else "")
    own = sn["state"] == "waiting" and sw.get("waiting_on") and sn["wait_list"][0][0] == sw.get("waiting_on")
    since = f" since {when_text(sw.get('waiting_since'))}" if own and sw.get("waiting_since") else ""
    # 1.0.10 (17): one check a line when it waits on several, never joined into one sentence
    named = (f": {_e(said[0])}." if len(said) == 1 else ":</p><ul class=alist>" + "".join(
        f"<li>{_e(x)}</li>" for x in said) + "</ul><p>")
    lead = f"{_e(sn['lead'].split('. ')[0])}. " if sn["stalled"] else ""
    done = "once it can read the cache" if said[0] in (CF_DOWN, CF_ODD) and len(said) == 1 else "when that is done"
    return (f"<section class='warn swnow' id=swnow><p>{lead}The upgrade search is waiting{since}{named} It goes on "
            f"by itself {done}. <a class=nw href='/search#safety'>Safety checks →</a></p></section>")


# the first-run steps (Service.checklist keys) as a person reads them, why each matters, and what does it
# the private trackers question in one sentence: Setup's step and the wizard's step 5 say the same (J17)
PRIVATE_TRACKERS_ASK = ("If you use private trackers, list them: queue cleaning never removes their torrents, so your "
                        "ratio is safe. (Ones qBittorrent or Prowlarr already mark private are kept anyway.)")
# 1.3.0 (M6-5): the number itself is on Schedule with the other pace numbers, off until it is set
WEEK_GB_ASK = "Is your ratio tight? How many GB may the upgrade search download in a week? No limit unless you set one."
SETUP_STEPS = {
    "page password": ("Set a page password", "It takes the one-time setup code from the container's log "
                      "(docker logs optimizearr). You then log in once, as in Radarr and Sonarr. The risky buttons "
                      "ask you to confirm on a page that says what they do."),
    "config edited": ("Tell it about your libraries", "Which Radarr/Sonarr to manage and which to only read, and where "
                      "they are."),
    "every library reachable": ("Connect to every library", "The Apps check reads each one. A library it can't reach "
                                "needs its address fixed on Settings → Libraries, or its key on Settings → Keys."),
    "first audit done": ("Run the first audit", "Reads every file's name and score. Most pages fill in from it."),
    "VERIFY PASSED": ("Review the plan and apply it", "The plan lists each format and score it would set. Nothing is "
                      "changed until you press Apply. Then the config check confirms it."),
    "naming fixed": ("Fix the file names", "Files without codec or release group in their names score as unknown, "
                     "so the upgrade search would replace good files. Radarr/Sonarr renames them on disk to its naming "
                     "format. Check one title in your media server first."),
    "x264 text required": ("Require x264 in the name", "Once file names carry the codec, an x264 rank needs \"x264\" "
                           "in the name, so a mislabeled file can't pass as one."),
    "guards working": ("Safety checks working", "The upgrade search waits on these: the download queue everywhere, "
                       "and the cache, mover and parity on Unraid."),
    "private trackers": ("Private trackers?", PRIVATE_TRACKERS_ASK),
    "phone alerts": ("Get alerts on your phone", "A phone alert when something breaks, a library goes "
                     "missing or the safety stop trips. Works with ntfy, Discord, Apprise or a webhook. Without it, "
                     "problems wait on Status."),
    "sweep enabled": ("Turn on the upgrade search", "A slow, steady search for better copies, paced for your "
                      "indexers."),
    "fleet job ran": ("First Apps check", "Health and risky settings for every app."),
}


# each setup step's page, linked from its title whether the step is done or not (a done step can be looked at again)
SETUP_STEP_PAGE = {"page password": "/settings?tab=login", "config edited": "/settings?tab=libraries",
                   "every library reachable": "/apps", "first audit done": "/mismatches", "VERIFY PASSED": "/changes",
                   "naming fixed": "/naming", "x264 text required": "/changes?decision=require_x264_text#decision",
                   "guards working": "/search#safety", "sweep enabled": "/settings?tab=schedule", "fleet job ran": "/apps",
                   "private trackers": "/settings?tab=rules&open=queue_clean#int-queue_clean",
                   "phone alerts": "/settings?tab=notifications#notify-targets"}
PRIVATE_TRACKERS_ID = "setup:private-trackers"      # "No private trackers" on Setup: kept with the hidden To fix rows
PRIVATE_TRACKERS_HREF = "/settings?tab=rules&amp;open=queue_clean#int-queue_clean"
PHONE_ALERTS_ID = "setup:phone-alerts"              # 1.0.7: "No thanks" on Setup's optional alerts step
PHONE_ALERTS_NOTED = "Noted: no phone alerts. Add one any time on Settings → Notifications."


def setup_sweep_warning(cl, turning_on=False, na=None):
    """the upgrade search on before the naming and x264 steps (it may grab files the tiers can't tell apart yet), in
    words; '' when it isn't. Setup and the Status banner say the same; turning_on: Settings → Schedule's confirm for
    turning it on says it before the save (a warning only: the save still goes ahead once confirmed)"""
    # a step that isn't needed here (na: Service.setup_not_needed) is left out: it is never "open"
    okd = {x[0]: x[1] for x in cl or [] if isinstance(x, (list, tuple)) and len(x) >= 2 and x[0] not in (na or {})}
    open_ = [w for k, w in (("naming fixed", "naming"), ("x264 text required", "x264")) if not okd.get(k, True)]
    if not ((okd.get("sweep enabled") or turning_on) and open_):
        return ""
    return (f"{'Turning the upgrade search on' if turning_on else 'The upgrade search is on'} before the "
            f"{' and '.join(open_)} "
            f"step{'s are' if len(open_) > 1 else ' is'} done: until then, it may "
            + " or ".join([x for k, x in (("naming", "replace good files whose names lack the codec"),
                                          ("x264", "grab x264 without x264 in the name")) if k in open_]) + ".")


def setup_sweep_warning_html(cl, na=None):
    """setup_sweep_warning with its two ways out (3.11): the words, then Pause it on Schedule and the naming step's
    page when naming is what is open ('' when there is no warning)"""
    w = setup_sweep_warning(cl, na=na)
    if not w:
        return ""
    open_naming = any(x[0] == "naming fixed" and not x[1] and x[0] not in (na or {})
                      for x in cl or [] if isinstance(x, (list, tuple)) and len(x) >= 2)
    # A10: the sentence, then its buttons on a row of their own (never a button mid-sentence)
    # J6: the button says what it does; the sentence says where it goes
    return (f"<p>{_e(w)} Settings → Schedule pauses it"
            + (", and the Naming fix renames the files" if open_naming else "") + ".</p>"
            f"<p class='btnrow wlinks'><a class='btn small' href='{_e(schedule_url('sweep'))}'>Pause the upgrade "
            "search →</a>" + (" <a class='btn small' href='/naming'>Start the naming fix →</a>" if open_naming else "")
            + "</p>")


# the reason Setup gives a step that waits for a Managed library (Service.setup_not_needed); render_setup says that
# more steps appear once one is
SETUP_NOT_MANAGED = "no library is Managed"


# setup steps whose button shows while an earlier step is still open: the answer depends on no other step
SETUP_ANY_TIME = ("private trackers", "naming fixed", "phone alerts")


def config_check_cell(jobs, back):
    """nothing left to apply, no config check passed yet: the check's Run now (Tasks while it can't run now)"""
    run = run_now_cell("verify", (jobs or {}).get("verify") or {}, back, "Run the config check", "pri")
    return ("<span>Nothing left to apply: run the config check to finish this step.</span> "
            + (run if run and "disabled" not in run else "<a href='/system/tasks'>Tasks →</a>"))


# Setup's Apps steps: the key's way out as one sentence beside the buttons (not bare "Keys · Apps" links)
SETUP_WRONG_KEY = " <span class='mut nw'>Wrong key? <a href='/settings?tab=keys'>Settings → Keys</a></span>"


def setup_action(key, st):
    """the button or link that does one setup step"""
    jobs = st.get("jobs") or {}
    if key == "page password":
        return "<a href='/settings?tab=login'>Settings → Login →</a>"
    if key == "config edited":
        # a static connection can't look around for libraries: no Find button there
        if (st.get("connection") or "static") == "static":
            return ("<a class=btn href='/wizard?step=3'>Setup wizard →</a> "
                    "<a href='/settings?tab=libraries'>Settings → Libraries →</a>")
        return ("<a class=btn href='/settings?tab=libraries&amp;find=1#find'>Find libraries →</a> "
                "<a href='/settings?tab=libraries'>Settings → Libraries →</a>")
    gone = [n for n in st.get("gone_libs") or [] if isinstance(n, str) and _LIB_ANCHOR_RX.match(n)]
    if key == "every library reachable" and gone:
        # the real fix: the owner's Remove… on Settings → Libraries (nothing is removed for them)
        return " ".join(f"<a class='btn small' href='/settings?tab=libraries&amp;remove={_e(n)}#rmlib-{_e(n)}'>"
                        f"Remove {_e(n)} on Settings → Libraries</a>" for n in gone[:3]) + " <a href='/apps'>Apps</a>"
    if key == "every library reachable":
        # the usual cause is a wrong address: fix it first; Check again only re-reads (3.12). J6: the label says
        # what it does (its page is in the step's words), Check again plain, the key a sentence of its own
        return ("<a class=btn href='/settings?tab=libraries'>Fix addresses →</a> "
                + (run_now_cell("fleet", jobs.get("fleet") or {}, "/setup", "Check again") or
                   "<span class=mut>running…</span>") + SETUP_WRONG_KEY)
    if key == "fleet job ran":
        return (run_now_cell("fleet", jobs.get("fleet") or {}, "/setup") or "<span class=mut>running…</span>") + \
            SETUP_WRONG_KEY
    if key == "first audit done":
        return run_now_cell("audit", jobs.get("audit") or {}, "/setup") or "<span class=mut>queued or running…</span>"
    if key == "VERIFY PASSED":
        if st.get("plan_nothing_left"):
            return config_check_cell(jobs, "/setup")
        return "<a href='/changes'>Review the plan on Changes →</a>"
    if key == "naming fixed":
        return "<a class=btn href='/naming'>Naming fix →</a>"      # V11: a button, as its siblings
    if key == "x264 text required":
        link = "<a href='/changes?decision=require_x264_text#decision'>Stage it on Changes →</a>"
        hint = next((h for k, _ok, h in st.get("checklist") or [] if k == key), "")
        if str(hint).startswith(X264_NO_SNAPSHOT[:1].upper() + X264_NO_SNAPSHOT[1:]):
            return (run_now_cell("audit", jobs.get("audit") or {}, "/setup", "Run the audit") or
                    "<span class=mut>the audit is queued or running…</span>") + " " + link
        return link
    if key == "guards working":
        gaps = guard_gaps(st.get("guards"))
        if len(gaps) == 1:
            return (f"<span class=stacts><a class=btn href='{guard_fix_href(gaps[0])}'>Fix the "
                    f"{_e(GUARD_NAMES[gaps[0]])} check →</a> <a href='/search#safety'>See them on Upgrade search</a>"
                    "</span>")
        if not gaps:                 # nothing to set: the Cloudflare cache is down, a queue can't be read (B10)
            return "<a class=btn href='/search#safety'>See the safety checks →</a>"
        return (f"<span class=stacts><a class=btn href='{GUARD_SETUP_HREF}'>Set them up →</a> "
                "<a href='/search#safety'>See them on Upgrade search</a></span>")
    if key == "private trackers":
        # 2.11: two answers of the same weight (neither is the main button)
        return ("<a class=btn href='" + PRIVATE_TRACKERS_HREF + "'>Yes: list private trackers →</a> " +
                post_form("/fix/ignore", {"id": PRIVATE_TRACKERS_ID, "days": "forever"}, "No private trackers")
                + f"<div class='mut fhelp'>{WEEK_GB_ASK} <a href='/settings?tab=schedule&amp;open=sweep#job-sweep-pace'>Set the limit "
                "on Settings → Schedule</a>.</div>")
    if key == "phone alerts":
        return ("<a class=btn href='/settings?tab=notifications#notify-targets'>Set up alerts →</a> "
                + post_form("/fix/ignore", {"id": PHONE_ALERTS_ID, "days": "forever"}, "No thanks"))
    if key == "sweep enabled":
        if sweep_stopped_word(st.get("sweep")):
            # on, but stopped: where it is watched (and why), never Turn on… again
            return "<a class=btn href='/search'>Upgrade search →</a>"
        if not st.get("verify_passed"):
            return "<span class=mut>after the plan is applied and checked</span>"
        na = st.get("setup_na") or {}
        if any(k in ("naming fixed", "x264 text required") and not ok and k not in na
               for k, ok, _ in st.get("checklist") or []):
            return "<span class=mut>after the naming fix and x264 steps</span>"
        return ("<form class=inline method=post action='/settings/config'><input type=hidden name=section "
                "value=sweep_on><button>Turn on…</button></form>")
    return ""


# the upgrade search's states that keep Setup's "Turn on the upgrade search" step from reading as done: stopped from
# the page, or stopped on an error. Its normal waits (between runs, quiet hours, a safety check, the nightly config
# check, held for a config check) are the search working as set up
SWEEP_STOPPED_WORDS = ("stopped by you", "error")


def sweep_stopped_word(sw):
    """Status' word for the upgrade search (sweep_reason_words) when it is on in the config but stopped by the owner
    or on an error, else "" """
    sw = sw if isinstance(sw, dict) else {}
    if not sw.get("enabled"):
        return ""
    try:
        word = sweep_reason_words(sw.get("state"), sw.get("reason"))[0]
    except Exception:                        # an odd state only keeps the step as the config says
        return ""
    return word if word in SWEEP_STOPPED_WORDS else ""


def sweep_stopped_hint(sw):
    """Setup's line for a search that is on but stopped: Status' own sentence for that state"""
    if not sweep_stopped_word(sw):
        return ""
    return sweep_reason_words(sw.get("state"), sw.get("reason"))[1]


def setup_title(key, title):
    """a setup step's title, a link to the page where it is done"""
    u = SETUP_STEP_PAGE.get(key)
    return f"<a href='{_e(u)}'>{_e(title)}</a>" if u else _e(title)


def setup_hint_html(hint):
    """the next step's hint under its title; "… Either: A; or: B." (a safety check's two ways out) as a two-item list,
    so each way reads on its own lines instead of one run-on sentence"""
    t = str(hint)
    t = t[:1].upper() + t[1:]
    head, sep, rest = t.partition(" Either: ")
    a, sep2, b = rest.partition("; or: ")
    if not (sep and sep2 and a and b):
        return f"<div class=mut>{settings_links_html(t)}</div>"
    b = b.rstrip(".")
    b = "or " + b[:1].lower() + b[1:]
    return (f"<div class=mut>{settings_links_html(head)} Two ways to fix it:</div><ul class='help stways'>"
            f"<li>{settings_links_html(a)}</li><li>{settings_links_html(b)}</li></ul>")


SETUP_MAP_WORDS = "Your formats and the ladder"


def setup_map_line(st):
    """decision 5: one line under Setup's checklist linking the formats-and-ladder map (/wizard?map=1), only while
    the map can say something (a saved library that isn't Read only). Not a step: never numbered or counted"""
    if not (st or {}).get("ladder_map"):
        return ""
    # review 6: a few words on what the link is, so it doesn't float between two cards
    return (f"<p class=st-map><span class=mut>What the plan does with the formats you already have:</span> "
            f"<a href='{WIZARD_MAP_PATH}'>{SETUP_MAP_WORDS} →</a></p>")


def setup_staged_line(n):
    """Steps' quiet line about staged changes (review 4, A4): the wizard waits for them, said once in gray, with the
    link to Changes and the small Discard staged changes… that comes back here (J7). The amber note with its buttons
    stays on the Setup wizard tab, where it stops a save. Owner, 2026-12-19: Apply is the main button, a link to
    Changes' What Apply changes (its own Apply… and confirm page, never a write from here), so blue forward (`btn
    nav`), not green (R1: a link is never green); Discard is the smaller one beside it"""
    k = n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else None
    what = plural(k, "staged change") if k else "staged changes"
    return (f"<div class='mut st-staged'{data_counts(staged=k)}><span>The Setup wizard can't save until your {_e(what)} "
            f"{'is' if k == 1 else 'are'} applied or discarded on <a href='/changes'>Changes</a>.</span>"
            "<span class=st-btns><a class='btn nav' href='/changes#summary'>Apply on Changes →</a>"
            + post_form("/changes/discard", {"back": "/setup"}, "Discard staged changes…", "small") + "</span></div>")


# Setup's two names for a step it lists but never counts (the owner, 2026-12-18): a step any server may skip is
# "optional" (SETUP_OPTIONAL), a step this server doesn't need (setup_na) is "not needed here". Never the other's
SETUP_OPT_PILL = "optional"
SETUP_NA_PILL = "not needed here"
SETUP_NA_FOLD = "Not needed here"


UNNAMED_VOLUME_RX = re.compile(r"/volumes/[0-9a-f]{64}/_data\Z")


def config_volume_unnamed(d, mountinfo="/proc/self/mountinfo"):
    """1.3.0 (S16-6): is the folder d on a volume Docker made by itself, with 64 hex digits for a name, because no folder
    was mounted there? A new container gets a new, empty one. False when the mount table can't be read (not Linux)"""
    d, best = os.path.abspath(d), ("", "")
    try:
        with open(mountinfo, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                a = ln.partition(" - ")[0].split()
                if len(a) < 5:
                    continue
                root, mnt = (x.replace("\\040", " ") for x in a[3:5])
                if (d == mnt or d.startswith(mnt.rstrip("/") + "/")) and len(mnt) >= len(best[0]):
                    best = (mnt, root)                  # the mount d is really on: the longest, the last one made
    except OSError:
        return False
    return bool(UNNAMED_VOLUME_RX.search(best[1]))


CONFIG_UNNAMED = ("No folder of yours is mounted at /config. The settings, the history and the Undo backups are in a volume "
                  "without a name, and an update that makes a new container can start empty.")
CONFIG_UNNAMED_DO = ("Before you update: copy /config out of the container (docker cp), then make the container again with a "
                     "folder mounted at /config (-v /your/folder:/config).")


def render_setup(st):
    cl = st.get("checklist") or []
    na = st.get("setup_na") or {}
    counted = setup_counted(cl, na)
    done = sum(1 for x in counted if x[1])
    # the owner's two names (2026-12-18): "optional" for a step any server may skip (phone alerts), "not needed here"
    # for one this server doesn't need (no torrent client, a static connection, no Managed library). Each has its
    # own pill and its own fold, and the count ("N of M steps done") counts neither
    open_rows, done_rows, opt_rows, na_rows = [], [], [], []
    cur_n = None
    cur_title = ""
    n = 0
    for key, ok, hint in cl:
        title, why = SETUP_STEPS.get(key, (key, ""))
        if key in SETUP_OPTIONAL and key not in na:
            # an optional step has no number and is never counted: it is listed in its own fold, Optional
            name = f"<span class=stn aria-hidden=true>–</span> <b>{setup_title(key, title)}</b>"
            # answered "No thanks" is skipped (gray), never "done": only a step that was set up reads as done (B30)
            got = ok and (key != "phone alerts" or bool(st.get("notify_on")))
            pill = ("<span class='pill p-ok'>done</span>" if got else "<span class='pill p-mut'>skipped</span>" if ok
                    else f"<span class='pill p-mut'>{SETUP_OPT_PILL}</span>")
            opt_rows.append(f"<tr{' class=st-done' if got else ''}><td>{pill}</td><td class=stc>{name}<div class=mut>"
                            f"{_e(why)}</div></td><td class=act>{'' if ok else setup_action(key, st)}</td></tr>")
            continue
        if key in na:
            # a step not needed here has no number: the numbers run 1 … the count Setup says
            name = (f"<span class=stn aria-hidden=true>–</span> <b>{setup_title(key, title)}</b>")
            na_rows.append(f"<tr><td><span class='pill p-mut'>{SETUP_NA_PILL}</span></td><td class=stc>{name}"
                           f"<div class=mut>{_e(na[key])}</div></td><td class=act></td></tr>")
            continue
        n += 1
        # every step keeps its number, done or not: a step done out of turn (7 before 6) still reads as 7
        name = (f"<span class=stn aria-hidden=true>{n}</span> <b><span class=sr>{n}. </span>"
                f"{setup_title(key, title)}</b>")
        if ok:
            # 3.F41: the description stays, and the title is the one link (no second "Open →" to the same page)
            done_rows.append(f"<tr class=st-done><td><span class='pill p-ok'>done</span></td><td class=stc>{name}"
                             f"<div class=mut>{_e(why)}</div></td><td class=act></td></tr>")
            continue
        cur = cur_n is None
        stopped = key == "sweep enabled" and sweep_stopped_word(st.get("sweep"))
        if stopped:
            # on in the config, stopped now: amber, with Status' own sentence for it, never "done" (B2)
            open_rows.append(f"<tr><td><span class='pill p-warn'>{_e(stopped)}</span></td><td class=stc>{name}"
                             f"<div class=mut>{_e(why)}</div>{setup_hint_html(hint) if hint else ''}</td>"
                             f"<td class=act>{setup_action(key, st)}</td></tr>")
            continue
        if cur:
            cur_n = n
            cur_title = setup_title(key, title)
            # review 4 (A4): the step to do next wears the "next" dot, not its number: a later step done out of turn
            # made it "9" beside "9 of 10 steps done", which read as the count, not its place in the list
            name = f"<span class='stn stnext' aria-hidden=true>•</span> <b>{cur_title}</b>"
            act = setup_action(key, st)
            more = f"<div class=mut>{_e(why)}</div>" + (setup_hint_html(hint) if hint else "")
        elif key in SETUP_ANY_TIME:
            act = setup_action(key, st)             # its answer waits on no other step
            more = f"<div class=mut>{_e(why)}</div>"
        else:
            act = "<span class=mut>after the next step</span>"
            more = f"<div class=mut>{_e(why)}</div>"
        open_rows.append(f"<tr{' class=cur' if cur else ''}><td><span class='pill {'p-warn' if cur else 'p-mut'}'>"
                         f"{'next' if cur else 'to do'}</span></td><td class=stc>{name}{more}</td><td class=act>{act}</td></tr>")
    th = "<tr><th>State</th><th>Step</th><th class=act><span class=sr>Action</span></th></tr>"
    all_done = bool(cl) and not open_rows
    n_na = len(na_rows)
    n_opt = len(opt_rows)
    # the Optional fold is open while one of its steps is unanswered, so its button shows as it did in the list
    opt_open = any(x[0] in SETUP_OPTIONAL and x[0] not in na and not x[1] for x in cl)
    # the steps that wait for a Managed library: the count grows when one is, so say so before it does
    later = [SETUP_STEPS.get(k, (k,))[0] for k in na if str(na[k]).startswith(SETUP_NOT_MANAGED)]
    head = (all_clear(f"Set up: all {len(counted)} steps done", "Everything runs on its own now. "
                      "<a href='/'>Status</a> shows how it is going.") if all_done else
            f"<div class=setg{data_counts(done=done, steps=len(counted))}>{arc_gauge(done / len(counted) * 100 if counted else None, 'steps done', f'{done}/{len(counted)}', 110, 'sm')}"
            # 1.0.6 L5: the steps not needed here are a sentence of their own, never read as part of the sum
            # one way of counting (round 2): "9 of 10 steps done", the next step by its own number, not-needed steps
            # in a sentence of their own, and no "to go" (it is the sum the reader already has)
            f"<p class=mut><span class=ln>{done} of {len(counted)} steps done.</span>"
            + (f" <span class=ln>Next: {cur_title}</span>" if cur_n else "")
            # review 4 (A4): the steps not needed here are outside the count ("1 more"), so "9 of 10" plus "1 not
            # needed" never adds up to a finished 10 while a step is next
            # review 6: Optional first, the order of the folds below
            + (f" <span class=ln>{n_opt} more {'step is' if n_opt == 1 else 'steps are'} optional "
               f"(not in the {len(counted)}).</span>" if n_opt else "")
            + (f" <span class=ln>{n_na} more {'step is' if n_na == 1 else 'steps are'} not needed here "
               f"(not in the {len(counted)}).</span>" if n_na else "")
            + (f" <span class=ln>More steps appear once a library is Managed ({_e(' and '.join(later))}).</span>" if later else "")
            + "</p></div>")
    # the upgrade search on before the naming and x264 steps: it may grab files the tiers can't tell apart yet
    sw_ = setup_sweep_warning(cl, na=na)
    warn = f"<section class=warn>{setup_sweep_warning_html(cl, na=na)}</section>" if sw_ else ""
    # early on the wizard is the page's lead; later a quiet line
    # J18: later, a line that names the Setup wizard tab above (no second button to the same place)
    offer = (WIZARD_OFFER_LEAD if done <= 2 and not all_done else SETUP_WIZARD_LINE)
    if st.get("config_unnamed"):
        warn = f"<section class=warn id=setup-volume><p><b>{CONFIG_UNNAMED}</b></p><p>{CONFIG_UNNAMED_DO}</p></section>" + warn
    vs_ = ((st.get("jobs") or {}).get("verify") or {}).get("summary")
    if update_waiting_words(vs_):
        # 1.1.6 (S3-4): setup stays done: only this version's own changes are left to apply
        warn += (f"<section class=warn id=setup-update><p>{_e(setup_waiting_said(vs_))} {_e(UPDATE_LOCKED)}</p><p>"
                 "<a class='btn small' href='/changes'>Changes to apply →</a></p></section>")
    if st.get("pending_changes"):
        # review 4 (A4): on Steps one quiet line; the amber note with its buttons stays on the Setup wizard tab,
        # where it stops a save
        offer += setup_staged_line(st.get("pending_changes"))
    body = (head + warn + zone_note("Job times and dates") + offer +
            (f"<section><table class=setupt>{th}" + "".join(open_rows) + "</table></section>" if open_rows else "") +
            setup_map_line(st) +
            # a finished checklist folds away under the all-clear above it (B30)
            # review 4 (A4): no ✓ on the fold while a step is still open: it read as "all done"
            (f"<section class=fold><details><summary><h2>Done ({done})" + (" ✓" if all_done else "")
             + f"</h2></summary><table class=setupt>{th}" + "".join(done_rows) + "</table></details></section>"
             if done_rows else "") +
            (f"<section class=fold><details{' open' if opt_open else ''}><summary><h2>Optional ({n_opt})</h2>"
             f"</summary><table class=setupt>{th}" + "".join(opt_rows) + "</table></details></section>"
             if opt_rows else "") +
            (f"<section class=fold><details><summary><h2>{SETUP_NA_FOLD} ({n_na})</h2></summary>"
             f"<table class=setupt>{th}" + "".join(na_rows) + "</table></details></section>" if na_rows else ""))
    return page("Setup", body,
                refresh=30 if any((j or {}).get("running") or (j or {}).get("queued")
                                  for j in (st.get("jobs") or {}).values()) else False)


