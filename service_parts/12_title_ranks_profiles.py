# ================================================================= /title, /tiers, /profiles, review
def signed(n):
    """+1,200 / −1,900 (a real minus sign) / 0"""
    if not isinstance(n, (int, float)) or isinstance(n, bool):
        return str(n)
    t = f"{abs(n):,}" if isinstance(n, int) else num_text(abs(n))
    return f"+{t}" if n > 0 else f"−{t}" if n < 0 else "0"


def gb_signed(x):
    """+7.1 GB / −6.4 GB (a real minus sign). Review 6 (F2 10): one decimal, as size_text and Status write the same
    file ("6.4 GB smaller"); two only for a change under 0.1 GB, so it never reads 0"""
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return "-"
    t = f"{abs(x):,.2f}" if 0 < abs(x) < 0.1 else num_text(round(abs(x), 1), 1)
    if "," not in t and abs(x) >= 1000:
        t = f"{round(abs(x), 1):,}".rstrip("0").rstrip(".")
    return ("+" if x > 0 else "−" if x < 0 else "") + f"{t} GB"


def bytes_signed(b):
    """arrtool.fmt_bytes_signed with a real minus sign"""
    return ("−" if _int(b) < 0 else "") + arrtool.fmt_bytes_signed(abs(_int(b)))


def num_text(x, digits=1):
    """a number without a trailing '.0': 7.9, 12, 0.4; anything else as text"""
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return str(x)
    t = f"{x:.{digits}f}" if isinstance(x, float) else str(x)
    return t.rstrip("0").rstrip(".") if "." in t else t


def small_size_text(b):
    """bytes of a few small files: "3.4 MB" under a GB, else size_text"""
    return f"{b / 1e6:.1f} MB" if 0 <= b < 1e9 else size_text(b)


def size_text(b):
    """bytes as GB (one decimal under 100 GB) or TB (from 1,000 GB), with no trailing '.0'"""
    if not isinstance(b, (int, float)) or isinstance(b, bool):
        return "-"
    if b >= 1e12:
        return f"{num_text(b / 1e12, 2)} TB"
    return f"{num_text(b / 1e9, 1)} GB" if b < 1e11 else f"{b / 1e9:.0f} GB"


def size_delta(b):
    """a size change in words with its unit: '6.4 GB smaller', '1.2 GB bigger', 'same size'"""
    if not isinstance(b, (int, float)) or isinstance(b, bool):
        return ""
    if abs(b) < 5e7:
        return "same size"
    return f"{size_text(abs(b))} {'bigger' if b > 0 else 'smaller'}"


def weeks_text(days):
    """'about 1 week', 'about 3 weeks', 'under a week'"""
    try:
        w = round(float(days) / 7)
    except (TypeError, ValueError):
        return ""
    if w < 1:
        return "under a week"
    return f"about {w} week{'' if w == 1 else 's'}"


def disk_time(days):
    """how long a disk lasts, as every page and the alert say it: in days under two weeks ("about 4 days"), else weeks"""
    if not isinstance(days, (int, float)) or round(days) >= 14:
        return weeks_text(days)
    return f"about {days:.0f} day{'' if f'{days:.0f}' == '1' else 's'}"


NAV_FOOT_DISK_S = 300      # the sidebar foot's free space is read again after this long
DISK_SOON_DAYS = 180       # Trends' forecast turns amber under about six months; Status' Disk tile says the same


def disk_left(libs):
    """Status' Disk tile from Trends' own numbers (trends()): the library whose disk fills first at the last 30 days'
    rate -> {"lib", "free", "days"}; with no forecast (nothing shrinking), the one with the least free space and days
    None; None when no library has a free-space reading. "low": the fullest one that is nearly full (disk_low_shown)"""
    rows = [(n, v) for n, v in (libs or {}).items() if isinstance(v.get("free_now"), (int, float))]
    if not rows:
        return None
    rows = [(n, forecast_shown(v)) for n, v in rows]
    soon = [(v["days_left"], n, v) for n, v in rows if v.get("days_left") is not None]
    full = [(v["free_now"], n, v) for n, v in rows if disk_low_shown(v)]
    low = {}
    if full and not (soon and min(soon, key=lambda x: x[:2])[0] < DISK_SOON):              # 1.1.8: nearly full by itself
        free, n, v = min(full, key=lambda x: x[:2])
        if v.get("days_left") is None:
            return {"lib": n, "free": free, "days": None, "low": True}
        soon, low = [(v["days_left"], n, v)], {"low": True}
    if soon:
        d, n, v = min(soon, key=lambda x: x[:2])
        more = {k: v.get(k) for k in ("pace", "jump", "kind", "nights", "steady")} if v.get("jump") or v.get("nights") else {}
        return {"lib": n, "free": v["free_now"], "days": d, **more, **low}
    n, v = min(rows, key=lambda x: (x[1]["free_now"], x[0]))
    # 1.1.3 (OPS-1): with a trends() row that has no pace at all there is no forecast yet, which isn't "not filling up"
    return dict({"lib": n, "free": v["free_now"], "days": None}, **({"unknown": True} if "pace" in v and
                                                                 v["pace"] is None else {}))


VARIANT_PILL_WORDS = {"Efficient": "Efficient: smaller files", "Keep": "Keep: big files kept",
                      "Lossless": "Lossless: audio kept"}


MS_TITLE_WORDS = {"missing": "not in {s}", "stale": "in {s} at a path no app has", "unmatched": "unmatched in {s}",
                  "duplicates": "several versions in {s}", "watched_lost": "watched before in {s}, unwatched now"}


def codec_detail(codec, video):
    """the video codec's own name under the codec pill, only when it says more than the pill ("HEVC Main 10" under
    x265), never the same word twice (x265 under x265, or HEVC, which the pill already names)"""
    v, c = str(video or "").strip(), str(codec or "").strip()
    if not v or v.lower() == c.lower() or (c and release_codec(v) == c and len(v) <= 5):
        return ""
    return f"<div class=mut>{_e(v)}</div>"


def codec_pill(c, mixed=False):
    """a file's video codec as an outline label (a category, not a status): x265 green-edged, x264 amber-edged, the
    rest gray. mixed: a season or title row whose files have more than one codec ("mixed", the codecs listed under
    it); "codec unknown" is kept for files whose codec really is unknown"""
    if mixed:
        return "<span class='pill p-mut' title='Its files have more than one codec: listed under this'>mixed</span>"
    c = str(c or "")
    cls = "lab c265" if c == "x265" else "lab c264" if c == "x264" else "p-mut"
    return f"<span class='pill {cls}'>{_e(c or 'codec unknown')}</span>"


def tb_act(a, back, icon):
    """a safe-command button in a page's toolbar (icon over a word), posting to /act like act_form; off without a
    page password"""
    lbl = a["label"]
    if not PAGE_AUTH_FN():
        return (f"<form class='inline tba'><button type=button disabled style='--ic:url(/ui/{_e(icon)}.svg)' "
                f"title='{_e(NOPASS_TIP)}'>{_e(lbl)}</button>"
                "</form>")
    hidden = "".join(f"<input type=hidden name='{k}' value='{_e(a[k])}'>" for k in ACT_FIELDS if a.get(k))
    hidden += f"<input type=hidden name=back value='{_e(back)}'>"
    # Interactive Search carries its wait here too, as every act_form button does
    wait = (f"<span class=wt> ({_e(ACT_WAIT_WORDS[a['do']][1])})</span>"
            if a.get("do") in ("releases", "episode-releases") else "")
    return (f"<form class='inline tba' method=post action='{ACT_POST}'>{hidden}<button "
            f"style='--ic:url(/ui/{_e(icon)}.svg)' title='{_e(ACT_HINT.get(a.get('do')) or lbl)}' "
            f"aria-label='{_e(lbl)}'>{_e(lbl)}{wait}</button></form>")


def tb_link(href, label, icon, hint="", ext=False, act=False):
    """a link in a page's toolbar (icon over a word); ext opens a new tab. act: a read-only action that is a GET (Wanted's
    Check again), boxed like the toolbar's action buttons (class tbact)"""
    tgt = " target=_blank rel='noopener noreferrer'" if ext else ""
    cls = " class=tbact" if act else ""
    return (f"<a{cls} href='{_e(href)}' style='--ic:url(/ui/{_e(icon)}.svg)' title='{_e(hint or label)}'{tgt}>"
            f"{_e(label)}</a>")


def rename_ok(libs, lib):
    lb = (libs or {}).get(lib) or {}
    return lb.get("app") in ("radarr", "sonarr") and (lb.get("mode") != "protect" or lb.get("rename"))


def title_files_table(res, files, back, libs):
    lib, item = res["instance"], res["id"]
    base = {"instance": lib, "item": str(item), "title": str(res.get("title") or "")[:200]}
    out = ["<table class=tfiles><tr><th>file</th><th>quality</th><th>codec</th><th class=tfa>audio</th><th class=tfa>subtitles</th><th>group</th>"
           "<th class=num title='The score Radarr/Sonarr gives this file now'>score now</th>"
           "<th class=act><span class=sr>Actions</span></th></tr>"]
    for f in files:
        bits = [x for x in (f.get("resolution"), f.get("hdr"), size_text(f.get("size"))) if x and x != "-"]
        langs = lang_words(_strs(f.get("audio_langs"))) if _strs(f.get("audio_langs")) else ""
        subs = _strs(f.get("subs"))
        acts = []
        name = f.get("scene") or f.get("name")
        if name:
            # M20: a plain link, as in the history table below (a read-only look, not a button)
            acts.append(f"<a class=xpl href='{_e(page_url('/explain', title=str(name)[:300], instance=lib))}' "
                        f"aria-label='Explain {_e(str(name)[:200])}' title='how this name scores'>Explain</a>")
        if _int(f.get("id")) > 0 and lib in (libs or {}):
            acts.append(act_form(dict(base, do="delete-file", file=str(_int(f["id"])), after="search",
                                      path=str(f.get("relative") or f.get("name") or "")[:400],
                                      fname=arrtool._base_name(f.get("name") or f.get("relative")),
                                      label="Replace file…",
                                      aria=f"Replace file {str(f.get('name') or '')[:200]}…"), back, "small"))
        fm = ", ".join(_strs(f.get("formats"))[:8])
        # live review (library-18): on a laptop the Audio and Subtitles columns fold into the file cell (tfas)
        aud = " ".join(x for x in (str(f.get("audio") or ""), langs) if x)
        tfas = (f"<div class='mut tfas'>Audio: {_e(aud or '-')} · Subtitles: "
                f"{_e(lang_words(subs) if subs else 'none')}</div>")
        out.append(f"<tr><td><span class=t>{wrap_name(f.get('name') or '?')}</span><div class=mut>{_e(' · '.join(bits))}"
                   f"</div>{'<div class=mut>' + _e(fm) + '</div>' if fm else ''}{tfas}</td>"
                   f"<td>{quality_pill(f.get('quality'))}</td><td>{codec_pill(f.get('codec'))}"
                   f"{codec_detail(f.get('codec'), f.get('video'))}"
                   # 1.3.0: said beside x264 only: there it is unusual, and most TVs can't play it directly
                   f"{'<div class=mut>10-bit</div>' if f.get('codec') == 'x264' and f.get('bits') == 10 else ''}</td><td class=tfa>{_e(f.get('audio'))}"
                   f"<div class=mut>{_e(langs)}</div></td>"
                   f"<td class=tfa title='{_e(', '.join(subs)[:600])}'>{_e(lang_words(subs) if subs else 'none')}</td>"
                   f"<td class=tgrp>{group_html(f.get('group'))}</td><td class=num>{score_pill(f.get('score'))}</td>"
                   f"<td class='act fx'><div class=acts>{''.join(acts)}</div></td></tr>")
    out.append("</table>")
    return "".join(out)


TITLE_FIX_SHOWN = 20


# the arr's history event names in words, and each one's color on the title page (the raw name stays for the rest)
EVENT_WORDS = {"grabbed": "Grabbed", "downloadFolderImported": "Imported", "movieFolderImported": "Imported",
               "downloadFailed": "Failed", "downloadIgnored": "Ignored", "movieFileDeleted": "Deleted",
               "episodeFileDeleted": "Deleted", "movieFileRenamed": "Renamed", "episodeFileRenamed": "Renamed",
               "seriesFolderImported": "Imported"}
EVENT_TONE = {"downloadFolderImported": "ok", "movieFolderImported": "ok", "seriesFolderImported": "ok",
              "downloadFailed": "bad", "movieFileDeleted": "warn", "episodeFileDeleted": "warn", "grabbed": "link"}


def _score_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def title_cut(res):
    """the profile's upgrade-until score, when it has one above 0"""
    c = _score_int(res.get("cutoff_score"))
    return c if c and c > 0 else None


def ep_at_target(e, cut=None):
    """an episode with a file counts at its target only when its quality is at the cutoff (Sonarr's
    qualityCutoffNotMet) and, where the profile has an upgrade-until score and the file's score is known, its score
    reaches it too"""
    if not e.get("has_file") or e.get("cutoff_unmet"):
        return False
    sc = _score_int(e.get("score"))
    return not (cut and sc is not None and sc < cut)


def _eps_with_files(res):
    return [e for e in res.get("episodes") or [] if isinstance(e, dict) and e.get("has_file")]


def _eps_scored(res):
    """the profile's target applies to the episodes' scores: a target and at least one file score known"""
    return bool(title_cut(res)) and any(_score_int(e.get("score")) is not None for e in _eps_with_files(res))


def title_queue_rows(qs, libs, marks, back):
    """a title page's queue rows. PIC-27: three or more of one season in one state are one row, as on Queue, and each
    download's own line, buttons and all, is in the fold under it"""
    def cells(r):
        grab = r.get("queue_id") and not r.get("category") and str(r.get("status") or "") in arrtool.QUEUE_GRAB_STATES
        state = queue_mark(r, marks) or ("held by a delay profile" if grab else
                                         "downloading" if queue_healthy(r) else
                                         "torrent in error" if r.get("category") == "client_error" else
                                         str(r.get("category") or r.get("status") or "").replace("_", " "))
        why = queue_normal_words(r) if queue_healthy(r) and not queue_mark(r, marks) else str(r.get("detail") or "")[:200]
        return (f"{_e(r.get('release') or r.get('title'))}<div>{proto_pill(r.get('protocol'))}"
                + (f" {tier_chip(r['tier'])}" if isinstance(r.get("tier"), str) and r["tier"] else "")
                + (f" {score_pill(r.get('score'))}" if r.get("score") is not None else "") + "</div>", state,
                f"<div class=mut>{_e(why)}</div>", "<div class=acts>"
                + "".join(act_form(a, back, "pri" if a.get("pri") else "") for a in queue_acts(r, libs, marks))
                + queue_explain_words(r) + "</div>")

    def key(x):
        sn = queue_season(x[0])
        return (sn, x[1][1]) if sn is not None and _int(x[0].get("seriesId")) > 0 else None
    out = []
    for g in season_groups([(r, cells(r)) for r in qs], key):
        if len(g) == 1:
            name, state, why, acts = g[0][1]
            out.append(f"<tr><td>{name}</td><td>{_e(state)}{why}</td><td class='act fx'>{acts}</td></tr>")
            continue
        what, span = queue_season_count([r for r, _ in g])
        whys = {c[2] for _, c in g}
        out.append(f"<tr class='grp tqgrp'><td>Season {key(g[0])[0]}<div class=mut>{plural(len(g), what)}{_e(span)}</div></td>"
                   f"<td>{_e(g[0][1][1])}{whys.pop() if len(whys) == 1 else '<div class=mut>Different reasons: each says its own</div>'}"
                   "</td><td class='act fx'></td></tr>"
                   + season_fold([f"<li class='wsub tqsub'><div>{c[0]}</div><div>{_e(c[1])}{c[2]}</div>"
                                  f"<div class='wgc act'>{c[3]}</div></li>" for _, c in g], 3, what))
    return "".join(out)


def title_scored(res):
    """1.1.5: a series' answer with each episode's score filled in from its file (Sonarr's own link, else the file's
    name) where the episode has none, so every count on its page goes by the scores the page shows"""
    if res.get("app") != "sonarr" or not any(_score_int(e.get("score")) is None for e in _eps_with_files(res)):
        return res
    _by, file_of, by_id = title_file_maps([f for f in res.get("files") or [] if isinstance(f, dict)])

    def one(e):
        if not isinstance(e, dict) or not e.get("has_file") or _score_int(e.get("score")) is not None:
            return e
        f = by_id.get(e.get("file")) or file_of.get((_int(e.get("season")), _int(e.get("episode")))) or {}
        return dict(e, score=_score_int(f.get("score")))
    return dict(res, episodes=[one(e) for e in res["episodes"]])


def title_ep_counts(res):
    """1.1.5: (at their target, all of them, missing, "aired " or "") for a series: the one count its heading, hero and
    ring give. All: every episode with a file, and every monitored one that aired and has none. "aired " when nothing
    that aired is left out (an episode with no file that isn't monitored) and some are missing"""
    eps, cut = _eps_with_files(res), title_cut(res) if _eps_scored(res) else None
    gone = [episode_state(e)[0] for e in res.get("episodes") or [] if isinstance(e, dict) and not e.get("has_file")]
    miss = gone.count("missing")
    return (sum(1 for e in eps if ep_at_target(e, cut)), len(eps) + miss, miss,
            "aired " if miss and set(gone) <= {"missing", "not aired yet"} else "")


# an arr's own deleted-file reasons, in words (data.reason on a deleted event)
DELETE_REASON_WORDS = {"upgrade": "Replaced by an upgrade", "missingfromdisk": "Missing from disk",
                       "manual": "Deleted by hand"}
NO_SCORE_EVENTS = ("movieFileRenamed", "episodeFileRenamed", "movieFileDeleted", "episodeFileDeleted")


_HIST_PACK_RX = re.compile(r"(?i)(?:^|[._ -])S(\d{1,3})(?:[._ -]|\Z)")


def _history_unit(h, series=True):
    """what one import row replaced: ("ep", 2, 7), ("pack", 1) for a season pack, ("movie",) for a movie's row, or
    None when it can't be told (a series row whose episode isn't known)"""
    if not series:
        return ("movie",)
    ep, rel = str(h.get("ep") or ""), str(h.get("release") or "")
    m = _ROW_SE_RX.search(ep) or _ROW_SE_RX.search(rel)
    if m:
        return ("ep", int(m.group(1)), int(m.group(2)))
    p = _HIST_PACK_RX.search(rel)
    if p:
        return ("pack", int(p.group(1)))
    return None


def title_history_prev(hist, series=None):
    """R14-F7: for each import row of a title's history (newest first), the release imported before it for the same
    episode (a movie: the one before), else None -> a list as long as hist. series: a Sonarr title (None: told from
    the rows, any with an episode)"""
    rows = [h for h in hist or [] if isinstance(h, dict)]
    if series is None:
        series = any(h.get("ep") for h in rows)
    out = []
    for i, h in enumerate(rows):
        prev = None
        if h.get("event") in IMPORT_EVENTS and h.get("release"):
            me = _history_unit(h, series)
            # R2 (S08-10): only the same episode (or the same season's pack, or a movie's copy before): an import
            # whose episode isn't known pairs with nothing
            prev = None if me is None else next(
                (str(o.get("release")) for o in rows[i + 1:] if o.get("event") in IMPORT_EVENTS
                 and o.get("release") and _history_unit(o, series) == me and o.get("release") != h.get("release")), None)
        out.append(prev)
    return out


# how a release was found: the arr's own releaseSource, in words (1.1.10). Another value is left unsaid
GRAB_SOURCES = {"rss": "from the RSS feed", "search": "by an automatic search", "userinvokedsearch": "by a search someone started",
                "interactivesearch": "picked by hand", "releasepush": "pushed by another app"}


def grab_source_words(h):
    """"Picked by hand, Indexer A" for a grab's row in a title's history, "" when the arr didn't write it down"""
    how = GRAB_SOURCES.get(str(h.get("source") or "").lower(), "")
    where = str(h.get("indexer") or "")
    said = f"{how}, {where}" if how and where else how or where
    return said[:1].upper() + said[1:] if how else said


def title_history_row(h, lib, prev=None):
    """one row of a title page's arr history. A rename or a delete scores nothing and has no Explain (its name is a
    file's, not a release's): the file name shows, its path on hover; the old file an upgrade replaced reads
    "Replaced by an upgrade" in a neutral tone"""
    ev = str(h.get("event") or "")
    rel = str(h.get("release") or "")
    tone = EVENT_TONE.get(ev, "mut")
    words = EVENT_WORDS.get(ev, ev)
    if ev in ("movieFileDeleted", "episodeFileDeleted"):
        r = re.sub(r"[^a-z]", "", str(h.get("reason") or "").lower())
        if r in DELETE_REASON_WORDS:
            words = DELETE_REASON_WORDS[r]
        if r == "upgrade":
            tone = "mut"
    if ev in NO_SCORE_EVENTS:
        base = re.split(r"[\\/]", rel)[-1] if rel else ""
        cell = (f"<code class=rel title='{_e(rel)}'>{_wb(base)}</code>" if base else "")
        score, explain = "", ""
    else:
        cell = release_name(rel)
        score = score_pill(h.get("score"))
        then, now_ = _score_int(h.get("then")), _score_int(h.get("score"))
        if then is not None and now_ is not None and then != now_:
            # 1.1.3 (LIB-8): what the arr wrote down at the time, the score the upgrade search's holds go by
            score = (score_pill(then) + f"<div class=mut title='The score Radarr/Sonarr gives this release with today&#39;s "
                     f"formats'>today {now_:,}</div>")
        explain = (f"<a href='{_e(explain_href(rel, lib))}' aria-label='Explain {_e(rel[:200])}'>Explain</a>"
                   if rel else "")
        if rel and prev:                       # the copy it replaced, scored side by side (Explain's own batch)
            explain += (f" · <a href='{_e(page_url('/explain', titles=rel[:300] + chr(10) + str(prev)[:300], instance=lib))}'"
                        f" title='Explain this release and the one imported before it, side by side'>"
                        "Compare with the copy before</a>")
    ep = f"<div class=mut>{_e(h['ep'])}</div>" if h.get("ep") else ""
    came = grab_source_words(h)
    ep += f"<div class=mut>{_e(came)}</div>" if came else ""
    dash = "<span class=mut>-</span>"          # an empty cell says so, never a blank
    return (f"<tr class='ev-{tone}'><td>{when_text(h.get('date'))}</td><td>{_e(words)}{ep}</td><td>{cell or dash}</td>"
            f"<td>{quality_pill(h.get('quality')) or dash}</td><td class=num>{score or dash}</td>"
            f"<td class=act>{explain}</td></tr>")


def title_ladder_gauge(res):
    """a title page's Arc gauge: how far up its profile's ladder the title is. A series: the share of its episode
    files at their target (quality at the cutoff and, where the scores are known, the score too), or, when no file's
    score is known, at the quality cutoff alone; labeled "at target" either way, as the verdict says; a movie has none.
    '' when the page can't tell (no files, upgrades off)"""
    if res.get("upgrades") is False or title_not_out(res):
        return ""
    if res.get("app") == "sonarr":
        eps = _eps_with_files(res)
        if not eps or season_map_shown(res):         # the map's heading has the count (1.1.5)
            return ""
        at, n, _miss, _aired = title_ep_counts(res)
        # the gauge says what it counts
        # one word with the verdict beside it ("N of M episodes are at their target"): with no score known the
        # target is the quality cutoff alone
        return arc_gauge(at / n * 100, f"{at} of {n}", size=120, cls="sm", under="at target")
    # a movie has no ring: one look for one measure (episodes at their target). Its score is words in the verdict
    return ""


def title_goal_words(res):
    """the hero's goal in full, the quality target and the score target named apart (R2, S10-06/S10-12, as the
    ladders say them): "upgrade until <quality> · until score N (this file: M)", or for a series
    "… · until score N · a of b episodes there"; just the quality when the score isn't known"""
    q = f"upgrade until {res['cutoff']}"
    # live review (library-17): a title with no file has nothing to upgrade: it wants the quality
    if res.get("app") != "sonarr" and not any(isinstance(f, dict) for f in res.get("files") or []):
        q = f"wants {res['cutoff']}"
    elif res.get("app") == "sonarr" and not _eps_with_files(res):
        q = f"wants {res['cutoff']}"
    cut = title_cut(res)
    if not cut:
        return q
    if res.get("app") == "sonarr":
        eps = _eps_with_files(res)
        if eps and not _eps_scored(res):
            return q                       # no score to hold against it: the map says so (PIC-2)
        at, n, _miss, aired = title_ep_counts(res)
        return f"{q} · until score {cut:,}" + (f" · {at} of {n} {aired}episodes there" if eps else "")
    scores = [_score_int(f.get("score")) for f in res.get("files") or [] if isinstance(f, dict)
              and _score_int(f.get("score")) is not None]
    return f"{q} · until score {cut:,}" + (f" (this file: {max(scores):,})" if scores else "")


IMPORT_EVENTS = ("downloadFolderImported", "movieFolderImported", "seriesFolderImported")


def release_codec(name):
    """x265 / x264 / '' from a release or file name"""
    n = str(name or "")
    if re.search(r"(?i)\b(x265|hevc|h\.?265)\b", n):
        return "x265"
    if re.search(r"(?i)\b(x264|avc|h\.?264)\b", n):
        return "x264"
    return ""


def title_expected(res):
    """an announced movie's expected day (YYYY-MM-DD): its first digital or physical release still to come, else its
    cinema date; '' when the arr gives none"""
    rel = res.get("release") if isinstance(res.get("release"), dict) else {}
    today = datetime.date.today().isoformat()
    home = sorted(str(rel[k])[:10] for k in ("digital", "physical") if rel.get(k))
    later = [d for d in home if d > today]
    if later:
        return later[0]
    if not home and str(rel.get("cinemas") or "")[:10] > today:
        return str(rel["cinemas"])[:10]
    return ""


def title_not_out(res):
    """a movie with no file that hasn't come out: Radarr calls it announced or not available yet, or its release
    dates are all still to come"""
    if res.get("app") != "radarr" or any(isinstance(f, dict) for f in res.get("files") or []):
        return False
    if res.get("available") is True:
        return False
    return str(res.get("status") or "").lower() in ("announced", "tba") or res.get("available") is False or \
        bool(title_expected(res))


# the one verdict a title page gives, in the hero, the Why card and Diagnostics
TITLE_STATES = {"not_out": "Not out yet", "missing": "Missing", "at_target": "At its target",
                "below": "Below its target", "unreachable": "Target can't be reached",
                "held": "Held by the upgrade search",
                "needs_you": "Needs you", "no_target": "No upgrade until score", "unknown": "Not known"}


RO_NO_SEARCH = "Its library is Read only, so this tool does not search here."
LADDER_NO_SEARCH = "Its library has a ladder of its own, so this tool does not search here."


def search_off_words(res, lanes):
    """1.2.7: "The upgrade search isn't looking: its “Missing” search is off …" when every kind of search that could
    look for this title is off (res: title_info's lanes_off), else "" """
    off = set(_strs(res.get("lanes_off")))
    if not lanes or not set(lanes) <= off:
        return ""
    names = [f"“{sweep_lane_words(x)}”" for x in lanes]
    return (f"The upgrade search isn't looking: its {' and '.join(names)} {'search is' if len(names) == 1 else 'searches are'} "
            "off (Settings → Schedule).")


# a row's skip that only says when its next turn comes: the search still looks for the title
SEARCH_TURN_RX = re.compile(r"searched in the last |grabbed in the last |released lately|resting until ")
_WHY_SEASON_RX = re.compile(r"^season (\d+)(?: \(specials\))?: ")


def _seasons_short(res, files=True):
    """a series' seasons with a monitored episode that is missing or (files) not at its target"""
    cut = title_cut(res)
    return {_int(e.get("season")) for e in res.get("episodes") or [] if isinstance(e, dict) and (
        episode_state(e)[0] == "missing" or files and e.get("has_file") and e.get("monitored") is not False
        and not ep_at_target(e, cut))}


def search_look(res):
    """1.2.7: what the upgrade search does with this title by its own rules (title_info's "search": the one answer Why not
    gives too) -> {"live": [its rows that are searched, now or at their next turn], "out": [the other rows], "why": why
    nothing or not all of it is searched, "" when that isn't one plain reason}, or None when it isn't known"""
    s = res.get("search")
    if not isinstance(s, dict):
        return None
    if s.get("error"):
        return {"live": [], "out": [], "why": "", "error": True}
    rows = [r for r in s.get("rows") or [] if isinstance(r, dict)]
    live = [r for r in rows if not r.get("skip") or SEARCH_TURN_RX.match(str(r["skip"]))]
    out = [r for r in rows if r not in live]
    if s.get("short") and not live:                     # held as far as it was asked: the rest isn't known
        return {"live": [], "out": [], "why": "", "error": True, "short": True}
    said = [(r.get("season"), re.sub(r"^held: ", "", str(r["skip"]))) for r in out]
    said += [(int(m.group(1)) if (m := _WHY_SEASON_RX.match(x)) else None, _WHY_SEASON_RX.sub("", x))
             for x in _strs(s.get("left"))] if not said or res.get("app") == "sonarr" else []
    why = list(dict.fromkeys(re.sub(r"^sweep\.skip_specials is on\Z", "the upgrade search skips specials", re.sub(
        r"^not monitored in Sonarr\Z", "their season isn't monitored in Sonarr", x)) for _sn, x in said))
    # a series: the one reason of every season that lacks something, or none is named
    one = bool(why) if res.get("app") != "sonarr" else len(why) == 1 and (
        None in {sn for sn, _x in said} or _seasons_short(res) <= {_int(sn) for sn, _x in said})
    return {"live": live, "out": out, "why": why_words(why[0])[0] if one else ""}


def search_out_words(look, them=False):
    """"The upgrade search leaves it out: …" for a title search_look has no live row for"""
    it = "them" if them else "it"
    if look.get("short"):
        return f"Whether the upgrade search looks for {it} isn't known yet: open this page again."
    if look.get("error"):
        return f"Whether the upgrade search looks for {it} couldn't be read just now."
    return (f"The upgrade search leaves {it} out: {look['why']}." if look["why"] else
            f"The upgrade search leaves {it} out (Why not? says why).")


def title_looked_html(res):
    """1.3.0 (opt-BEST): Diagnostics' line of what the upgrade search found since the last better copy (looked_words); a
    series has one a season, folded. Where the search never looks for a better copy and never did, nothing"""
    x, app = res.get("looked") if isinstance(res.get("looked"), dict) else {}, res.get("app")
    searched = res.get("mode") == "tiered" and res.get("protected") is not True
    said = [(sn, looked_words(v, app, app == "sonarr")) for sn, v in x.items() if isinstance(v, dict) and (
        searched and sn != "0" or v.get("n") or v.get("lost") or v.get("open"))]
    said = sorted(((_int(sn) if str(sn).isdecimal() else -1, w) for sn, w in said if w), key=lambda y: y[0])
    if said and len({w for _sn, w in said}) == 1 and any(isinstance(v, dict) and v.get("unread") for v in x.values()):
        return f"<p>{_e(said[0][1])}</p>"                 # the same for every season: said once
    if len(said) == 1:
        sn, w = said[0]
        return f"<p>{f'Season {sn}: ' if sn >= 0 else ''}{_e(w)}</p>"
    return ("<details><summary>What the upgrade search found, by season</summary><ul class=alist>" + "".join(
        f"<li>Season {sn}: {_e(w)}</li>" for sn, w in said) + "</ul></details>") if said else ""


def search_rest_words(look, them=False):
    """"Its last 6 searches found nothing, so it rests until Jan 16." for the rows that are left, "" with none"""
    live = look["live"] if look else []
    ks = [_int(r.get("streak")) for r in live]
    if not live or not all(ks):
        return ""
    ends = [_int(r.get("next")) for r in live]
    k, what = max(ks), "them" if them else "it"
    tried = f"Its last {'search' if k == 1 else f'{k:,} searches'} for {what} found nothing"
    return tried + (f", so it rests until {_date(min(ends))}." if all(ends) else ".")


def missing_held_words(res, rows):
    """1.2.7: a title with no file that the upgrade search leaves alone now (skipped, or resting after a loop) ->
    (a sentence, only some of its seasons); ("", False) when it may search it. rows: title_context's search rows"""
    movie = res.get("app") != "sonarr"
    by = {}
    for r in rows or []:
        # the report's give_up list is advice: those titles are still searched after their rest (search_rest_words)
        if isinstance(r, dict) and r.get("list") == "snoozed":
            k = str(r.get("key"))
            by[k.split(":")[2] if k.count(":") >= 2 else ""] = r
    if not by:
        return "", False
    whole = by.get(arrtool.SERIES_SKIP_SEASON) or by.get("")
    if not movie and not whole:
        need = {str(_int(e.get("season"))) for e in res.get("episodes") or [] if isinstance(e, dict)
                and episode_state(e)[0] == "missing"}
        if not need & set(by):
            return "", False
        if need - set(by):
            return ("The upgrade search looks for them too, except for "
                    f"season{'' if len(need & set(by)) == 1 else 's'} {', '.join(sorted(need & set(by), key=_int))}, which it "
                    "skips for now (see Diagnostics)."), True
        if len({(bool(r.get("loop_rest")), _int(r.get("next"))) for s, r in by.items() if s in need}) > 1:
            return "The upgrade search skips all its missing seasons for now (see Diagnostics).", False
        whole = by[sorted(need, key=_int)[0]]
    it = "it" if movie else "them"
    nxt = _int(whole.get("next"))
    if whole.get("loop_rest"):
        return (f"The upgrade search rests {it}" + (f" until {_date(nxt)}" if nxt else "") + ", because "
                f"{'it' if movie else 'they'} went back and forth. " + REST_NEXT), False
    if not nxt or nxt >= arrtool.SNOOZE_FOREVER:
        return f"The upgrade search skips {it} until you press Stop skipping.", False
    return f"The upgrade search skips {it} until {_date(nxt)}. To end that, press Stop skipping.", False


def _missing_left_words(res, look):
    """the seasons of a series with no file that the upgrade search leaves out while it looks for the others ->
    missing_held_words' form"""
    if res.get("app") != "sonarr":
        return "", False
    left = sorted(_seasons_short(res, files=False) - {_int(r.get("season")) for r in look["live"]})
    return (f"The upgrade search looks for them too, except for season{'' if len(left) == 1 else 's'} {season_ranges(left)} "
            "(Why not? says why).", True) if left else ("", False)


REST_LABEL = "Resting: it went back and forth"
REST_NEXT = "Pick a release yourself, or press Stop skipping."


# the upgrade search's states a title's own answer must say: it searches nothing until something changes. Its ordinary
# waits (between runs, quiet hours, a safety check that will clear) are the search working
SEARCH_IDLE_WORDS = {"off": "off", "stopped by you": "stopped", "held": "held", "error": "stopped on an error",
                     "paused": "paused"}


# the two of them the owner didn't choose: a title that waits on one never says "Nothing to do." (1.1.10)
SEARCH_STUCK_RX = re.compile(r"The upgrade search is (?:held|stopped on an error), so")


def search_idle_words(sw):
    """IMP-TITLE-4: "The upgrade search is off, so it isn't looking for one." for a title's answer, "" while it runs.
    sw: Service.sweep ({"enabled", "state", "reason"})"""
    sw = sw if isinstance(sw, dict) else {}
    word = "off" if not sw.get("enabled") else sweep_reason_words(sw.get("state"), sw.get("reason"))[0]
    if word == "waiting on a safety check" and sweep_wait_unset(sw.get("reason")):
        word = "held"                               # not set up, or it can't be read: that never clears by itself
    return f"The upgrade search is {SEARCH_IDLE_WORDS[word]}, so it isn't looking." if word in SEARCH_IDLE_WORDS else ""


def title_state(res, ctx=None):
    """a title's one verdict: {"key": a TITLE_STATES key, "label", "words": [plain sentences], "needs": bool}. One
    answer for the hero, the Why card and Diagnostics (they used to work out their own). Order: not out yet,
    missing (a series too: no episode file is nothing to hold), held (upgrades off, skipped, given up), target
    unreachable (it is above the most the profile can give), at target, below target; "needs you" when To fix or a
    wrong score names it (an unreachable target needs you too: only a profile change ends it)"""
    ctx = ctx or {}
    idle = str(ctx.get("search_idle") or "")        # search_idle_words: never "still looks" while it is off
    words, key, label, hint = [], "", "", False
    cut = title_cut(res)
    top = _score_int(res.get("profile_top"))
    best = _score_int(res.get("profile_best"))
    # the best rank scores below the target, but bonus formats could still lift a release over it: said, not alarmed
    soft = (f"Its best-ranked group scores {best:,} here, below the target of {cut:,}: a release reaches it only "
            "with bonus formats." if cut and best is not None and best < cut and
            (top is None or cut <= top) else "")
    lists = {str(r.get("list")) for r in ctx.get("search") or [] if isinstance(r, dict)}
    # 1.1.3 (LIB-3): a loop rest that has not ended: {season or "": until}
    rests = {str(r.get("key")).split(":")[2] if str(r.get("key")).count(":") >= 2 else "": _int(r.get("next"))
             for r in ctx.get("search") or [] if isinstance(r, dict) and r.get("list") == "snoozed"
             and r.get("loop_rest")}
    if rests and not any(r.get("list") == "snoozed" and not r.get("loop_rest") for r in ctx.get("search") or []
                         if isinstance(r, dict)):
        lists.discard("snoozed")
    # 1.1.3 (LIB-5): the upgrade search never looks in a Read only library (unless the owner let it)
    ro = RO_NO_SEARCH if res.get("protected") is True and not ctx.get("sweep_protected") else ""
    if not ro and res.get("protected") is not True and res.get("mode") == "ladder":
        ro = LADDER_NO_SEARCH                       # 1.2.7: nor in a library with a ladder of its own
    # 1.2.7: where it looks only at the app's own Missing and Cutoff unmet lists (and under the owner's number)
    own = _score_int(res.get("own_under"))
    few = ("" if ro or not (res.get("mode") == "addon" or res.get("protected") is True) else
           "The upgrade search looks here only for missing titles and ones under the quality cutoff"
           + (f", and for files that score under your number ({own:,})." if own is not None else "."))
    look = None if ro else search_look(res)
    out = bool(look and not look["live"])            # 1.2.7: none of its searches is coming: never "still looks"
    stopped = ("is skipped in the upgrade search, so it stays as it is until you stop skipping it" if "snoozed" in lists
               else "")
    # 1.1.1: a guard of the upgrade search holds it (the last plan), and the owner hasn't let it through
    guard = next((r for r in ctx.get("held") or [] if isinstance(r, dict) and r.get("guard")
                  and not r.get("allowed")), None)
    if guard and not stopped and not (look and look["live"]):
        stopped = f"holds it: {arrtool.SWEEP_GUARD_WORDS.get(guard['guard'], guard['guard'])} (see Diagnostics)"
    unmon = res.get("monitored") is False
    movie = res.get("app") != "sonarr"

    def rest_words(at, n):
        said = f"{at} of {n} {aired}episodes are at their target"
        if out and not idle:
            return f"{said}. Sonarr still grabs better releases of the rest. {search_out_words(look, True)}"
        kinds = ([x for x, on in (("missing", miss), ("cutoff", any(e.get("cutoff_unmet") for e in eps))) if on] +
                 (["x264", "cf_score"] if not few and any(not e.get("cutoff_unmet") and not ep_at_target(e, sc_cut)
                                                          for e in eps) else []))
        no = idle or (search_off_words(res, kinds) if not few else "")
        if no:
            return f"{said}. Sonarr still grabs better releases of the rest. {no}"
        if few and not look:
            return f"{said}. Sonarr upgrades the rest on its own. {few}"
        # the seasons that lack something and have no search coming
        left = sorted(_seasons_short(res) - {_int(r.get("season")) for r in look["live"]}) if look else []
        if left:
            return (f"{said}; the upgrade search works on some of the rest, not on season{'' if len(left) == 1 else 's'} "
                    f"{season_ranges(left)} (Why not? says why).")
        part = [x for x in kinds if x in _strs(res.get("lanes_off"))]
        return f"{said}; the upgrade search works on the rest." + (" " + tried if tried else "") + (
            f" Its {' and '.join(f'“{sweep_lane_words(x)}”' for x in part)} "
            f"{'search is' if len(part) == 1 else 'searches are'} off (Settings → Schedule)." if part else "")
    if movie:
        scores = [_score_int(f.get("score")) for f in res.get("files") or [] if isinstance(f, dict)
                  and _score_int(f.get("score")) is not None]
        has = any(isinstance(f, dict) for f in res.get("files") or [])
        score = max(scores) if scores else None
        # 1.2.7: under the quality cutoff a better quality still replaces it, whatever it scores
        low_q = any(f.get("cutoff_unmet") is True for f in res.get("files") or [] if isinstance(f, dict))
        old = any(f.get("codec") == "x264" for f in res.get("files") or [] if isinstance(f, dict))
        at_best = score is not None and best is not None and score >= best and not old
        lead = "" if not cut or score is None else (
            f"Score {score:,} reaches its target ({cut:,}), but its quality is under "
            f"{res.get('cutoff') or 'the cutoff'}" if score >= cut and low_q else f"Score {score:,} (target {cut:,})")
        if has and not idle and not (look and look["live"]):
            idle = search_off_words(res, (["own_score"] if few and own is not None and score is not None and score < own
                                          else []) + (["cutoff"] if low_q else []) +
                                    ([] if few or not cut or score is None or score >= cut or at_best else
                                     ["x264" if old else "cf_score"]))
    else:
        eps = _eps_with_files(res)
        has = bool(eps)
        scored = [_score_int(e.get("score")) for e in eps if _score_int(e.get("score")) is not None]
        score = min(scored) if scored else None
    s_eps = [e for e in res.get("episodes") or [] if isinstance(e, dict)] if not movie else []
    gone, some = missing_held_words(res, ctx.get("search"))
    off = search_off_words(res, ["missing"])
    tried = search_rest_words(look, not movie)
    if look and not gone and not off and not idle:
        gone, some = (search_out_words(look, not movie), False) if out else _missing_left_words(res, look)
    waits = bool(gone or (off and not idle))         # its own next step is said, or nothing here is the owner's to do
    gone = (idle or off or gone) if some else (gone or idle or off)
    if title_not_out(res):
        exp = title_expected(res)
        key = "not_out"
        status = str(res.get("status") or "").lower()
        cin = str((res.get("release") if isinstance(res.get("release"), dict) else {}).get("cinemas") or "")[:10]
        if exp:
            words.append(f"Not out yet: expected {day_label(exp)}.")
        elif status in ("announced", "tba"):
            words.append("Not out yet: Radarr lists it as announced, with no release date.")
        elif cin:
            words.append(f"Not out yet: in cinemas since {day_label(cin)}, no home release date yet (Radarr waits "
                         "for your minimum availability).")
        else:
            words.append("Not out yet: Radarr doesn't count it as available, and it has no release date still to "
                         "come (Radarr waits for your minimum availability).")
        words.append("Radarr grabs it once it comes out. Nothing to upgrade before then.")
    elif movie and not has:
        key = "missing"
        words.append("No file on disk, and it isn't monitored: nothing looks for it until you monitor it." if unmon
                     else f"No file on disk: Radarr looks for it on its own. {ro or gone}" if ro or gone
                     else "No file on disk: Radarr and the upgrade search look for it.")
        if tried and not unmon and not ro and not gone:
            words.append(tried)
    elif not movie and s_eps and not has and not any(isinstance(f, dict) for f in res.get("files") or []):
        key = "missing"
        if all(episode_state(dict(e, has_file=False))[0] == "not aired yet" for e in s_eps):
            label = "Not aired yet"
            words.append("No episode has aired yet.")
        elif unmon:
            words.append("No episode file yet, and it isn't monitored: nothing looks for them until you monitor it.")
        elif ro or gone:
            words.append(f"No episode file yet: Sonarr looks for them on its own. {ro or gone}")
        else:
            words.append("No episode file yet: Sonarr and the upgrade search look for them.")
            if tried:
                words.append(tried)
    elif (movie and unmon) or (not movie and (unmon or (_eps_with_files(res) and all(
            e.get("monitored") is False for e in _eps_with_files(res))))):
        # R06-1: a title (or every episode with a file) that isn't monitored: nothing looks for a better copy, so
        # never "the upgrade search still looks" beside "not monitored"
        key = "held"
        label = "Not monitored: not searched"      # live review (library-17): plain words, never a bare "Held"
        who = "Radarr" if movie else "Sonarr"
        if movie and cut and score is not None:
            words.append(f"Score {score:,} (target {cut:,}).")
        words.append(f"It isn't monitored, so neither {who} nor the upgrade search looks for a better copy "
                     "(Monitor… changes that)." if movie or unmon else
                     "Its episodes with files aren't monitored, so neither Sonarr nor the upgrade search looks for "
                     "better copies (Monitor… on a season changes that).")
    elif res.get("upgrades") is False:
        key = "held"
        label = "Upgrades off: kept as it is"
        words.append("Upgrades are off for its profile, so it stays as it is.")
    elif movie:
        if cut and score is not None and score >= cut and not low_q:
            key = "at_target"
            words.append(f"Score {score:,} reaches its target ({cut:,})" + ("." if ro else ": the upgrade search leaves it."))
        elif cut and top is not None and cut > top:
            key = "unreachable"
            words.append(f"Score {score:,} (target {cut:,})." if score is not None else f"Target {cut:,}.")
            words.append(f"The most its profile can give a release is {top:,}, so no release reaches the target"
                         + ("." if ro or idle or few or out else " and the upgrade search keeps looking."))
        elif cut and ro and score is not None:
            key = "below"
            words.append(f"{lead}: Radarr upgrades it on its own. {ro}")
        elif cut and rests:
            key, label = "held", REST_LABEL
            words.append((f"{lead}: the" if score is not None else "The")
                         + f" upgrade search rests it until {_date(max(rests.values()))}, because it went back and "
                         "forth. " + REST_NEXT)
        elif cut and stopped:
            key = "held"
            words.append(f"{lead}: it {stopped}." if "snoozed" in lists and lead else
                         f"{lead}: the upgrade search {stopped}." if lead else
                         f"It {stopped}." if "snoozed" in lists else f"The upgrade search {stopped}.")
        elif cut and few and score is not None and not low_q and (out or not look) and not (
                own is not None and score < own):
            key = "below"                  # 1.2.7: Radarr's own upgrades only: no search of this tool looks for one
            words.append(f"{lead}: Radarr upgrades it on its own. {few}")
        elif cut and at_best and not low_q and not (look and look["live"]):
            # IMP-TITLE-4b: the search's own rule: at its profile's best rank there is nothing to search for
            key, hint = "below", True
            words.append(f"Score {score:,} (target {cut:,}): that is at or above its profile's best rank ({best:,}), so "
                         "the upgrade search leaves it. Only a better quality or a release with more bonus formats can "
                         "replace it.")
        elif cut and score is not None and idle:
            key = "below"
            words.append(f"{lead}: Radarr still grabs better releases. {idle}")
            if soft:
                words.append(soft)
                hint = True
        elif cut and score is not None and out:
            key = "below"                  # 1.2.7: held by a rule, or not one of the search's targets
            words.append(f"{lead}: Radarr still grabs better releases. {search_out_words(look)}")
            if soft:
                words.append(soft)
                hint = True
        elif cut and score is not None:
            key = "below"
            words.append(f"{lead}: the upgrade search still looks for a better release.")
            if tried:
                words.append(tried)
            if soft:
                words.append(soft)
                hint = True
        elif cut:
            key = "unknown"                # a target, but the file's score isn't known
            words.append(f"Its file's score isn't known yet (target {cut:,}).")
        else:
            key = "no_target"              # no upgrade-until score: the arr upgrades it by quality alone
            words.append("Its profile has no upgrade-until score: Radarr upgrades it by quality alone.")
    else:
        eps = _eps_with_files(res)
        if eps:
            sc_cut = cut if _eps_scored(res) else None
            at, n, miss, aired = title_ep_counts(res)
            if at == n - miss:
                key = "at_target"
                label = "Missing episodes" if miss else ""
                words.append(f"{at} of {n} {aired}episodes are at their target.")
            elif cut and top is not None and cut > top:
                key = "unreachable"
                words.append(f"{at} of {n} {aired}episodes are at their target. The most its profile can give a "
                             f"release is {top:,}, below its target of {cut:,}, so the rest never get there.")
            elif ro:
                key = "below"
                words.append(f"{at} of {n} {aired}episodes are at their target. Sonarr upgrades the rest on its own. "
                             + ro)
            elif rests and not stopped:
                # the seasons still to upgrade that rest, and whether others are left for the search
                low_ = {str(_int(e.get("season"))) for e in eps if not ep_at_target(e, sc_cut)}
                mine = sorted((s for s in rests if s in low_), key=_int)
                if arrtool.SERIES_SKIP_SEASON in rests or "" in rests:
                    mine, low_ = list(rests), set(rests)
                if mine:
                    who = ("the upgrade search rests it" if arrtool.SERIES_SKIP_SEASON in rests or "" in rests else
                           f"the upgrade search rests season{'' if len(mine) == 1 else 's'} {', '.join(mine)}")
                    rest_ = bool(low_ - set(mine))
                    key = "below" if rest_ else "held"
                    label = "" if rest_ else REST_LABEL
                    words.append(f"{at} of {n} {aired}episodes are at their target; {who} until "
                                 f"{_date(max(rests[s] for s in mine))}, because "
                                 f"{'it' if len(mine) == 1 else 'they'} went back and forth. " + REST_NEXT
                                 + (f" {idle}" if idle else " It works on the other seasons." if rest_ and not few else ""))
                else:
                    key = "below"
                    words.append(rest_words(at, n))
            elif stopped:
                key = "held"
                words.append(f"{at} of {n} {aired}episodes are at their target; the upgrade search skips or holds "
                             "some of the rest (see Diagnostics).")
            else:
                key = "below"
                words.append(rest_words(at, n))
                if soft and sc_cut:
                    words.append(soft)
                    hint = True
        else:
            key = "unknown"                # Sonarr gave no episode list: the page can't tell
            words.append("Sonarr didn't list its episodes, so the page can't tell where it stands.")
    # 1.1.3: a report row that no longer holds asks for nothing
    # LIB-7: counted by To fix's own rule (fix_row_live): a row filed as fine, resolved or staged asks for nothing.
    # A row counted in its season's group row there counts by itself here (the page lists no group rows)
    asks = [i for i, _note in title_fix_split(res, ctx)[0]
            if fix_row_live(dict(i, info=False) if i.get("grouped") else i)]
    # SUGG-7: nor does a row of To fix's Suggestions tab ("none of them urgent" there): the tail names it instead
    firm = [i for i in asks if FIX_TAB_OF.get(i.get("area")) != "suggestions" or i.get("needs_you")]
    needs = bool(firm or title_mis_live(res, ctx)) or key == "unreachable"
    base = key
    label = label or TITLE_STATES[key]
    if needs and key != "unreachable":
        key = "needs_you"
        label = f"Needs you ({label[:1].lower() + label[1:]})"
    return {"key": key, "base": base, "label": label, "words": words, "needs": needs, "hint": hint,
            "held": base == "missing" and waits and not ro and not unmon,
            # 1.2.10: at a target this tool sets: the way to the score where upgrades stop
            "stop_lib": str(res.get("instance") or "") if base == "at_target" and cut and res.get("stop_ours") is True else "",
            "suggests": len(asks) - len(firm), "eps_missing": sum(episode_state(e)[0] == "missing" for e in s_eps)
            if not unmon else 0}


def title_queue_words(queue):
    """R22-08: the title's downloads in the queue, as the hero's next step ("2 downloads stuck: see In the queue"), '' when
    there are none. A row queue-clean flagged (stalled, failed, slow…) counts as stuck"""
    rows = [r for r in queue or [] if isinstance(r, dict)]
    if not rows:
        return ""
    stuck = [r for r in rows if r.get("category")]
    if stuck:
        return (f"<b class=warn>{plural(len(stuck), 'download')} stuck</b>: see "
                "<a href='#queue'>In the queue</a> below.")
    if all(queue_healthy(r) for r in rows):
        return f"{plural(len(rows), 'download')} on {'its' if len(rows) == 1 else 'their'} way: see <a href='#queue'>In the queue</a> below."
    return f"{plural(len(rows), 'download')} in the queue: see <a href='#queue'>In the queue</a> below."


def title_state_tail(st, lib="", queue=None):
    """what the owner does next, after the verdict's sentences (hero and Why card). queue: the title's queue rows
    (title_context's): "N downloads stuck" instead of "Nothing to do." """
    if st["key"] == "unreachable":
        return ("<b class=warn>Needs you:</b> lower its upgrade until score on <a href='"
                + _e(page_url("/profiles", lib=lib or None) + (f"#lib-{lib}" if lib else ""))
                + "'>Profiles</a>, or give a rank a higher score.")
    if st["needs"]:
        return "<b class=warn>Needs you:</b> see <a href='#diag'>Diagnostics</a> below."
    if st.get("hint"):
        return ("Check the target on <a href='"
                + _e(page_url("/profiles", lib=lib or None) + (f"#lib-{lib}" if lib else "")) + "'>Profiles</a>.")
    if st.get("held") or any(REST_NEXT in w for w in st["words"]):
        return title_queue_words(queue) or ""      # the rest's own next step is said; never "Nothing to do." after it
    if st.get("suggests"):
        return title_queue_words(queue) or (f"Nothing urgent: {plural(st['suggests'], 'suggestion')} in "
                                            "<a href='#diag'>Diagnostics</a> below.")
    n = _int(st.get("eps_missing"))
    return title_queue_words(queue) or (f"{plural(n, 'aired episode')} {'is' if n == 1 else 'are'} missing: see "
                                        "<a href='#seasons'>Seasons</a> below." if n else
                                        "See why on <a href='/search'>Upgrade search</a>."
                                        if any(SEARCH_STUCK_RX.search(w) for w in st["words"]) else
                                        "Nothing to do." + (" " + stop_score_link(st["stop_lib"]) if st.get("stop_lib") else ""))


def title_event_words(res):
    """the hero's first sentence about the newest import in 30 days: "Upgraded 2 days ago from x264 to x265." only
    for the same movie or the same episode scoring higher than the import before it; "New episode S03E02 added …",
    "Replaced by a lower-scoring copy …", "Replaced by another copy …" (same score), "Imported a new copy …" (a score
    not known) or "Added …" otherwise. '' when nothing was
    imported lately"""
    hist = [h for h in res.get("history") or [] if isinstance(h, dict) and h.get("event") in IMPORT_EVENTS
            and local_dt(h.get("date"))] if isinstance(res.get("history"), list) else []
    hist.sort(key=lambda h: str(h.get("date")), reverse=True)
    if not hist or (datetime.datetime.now() - local_dt(hist[0]["date"])).days > 30:
        return ""
    h = hist[0]
    movie = res.get("app") != "sonarr"
    ep = "" if movie else _hist_ep(h)
    prev, gone = title_replaced(res, hist, 0)
    when = _when(h["date"])
    if prev is None and gone is None:
        return f"New episode {_e(ep)} added {when}." if ep else ("Added " + when + "." if movie else
                                                                 f"New episodes added {when}.")
    b = _score_int(h.get("score"))
    a = replaced_score(prev, gone, b)
    if a is not None and b is not None and b < a:
        # 1.1.3 (PROB-3): the app scored the file low only while it was imported (before its rename): the file's own score
        # now, read with this page, says whether it was a step down
        live = title_file_score(res, h)
        b = live if live is not None and live >= a else b
    ca, cb = release_codec((prev or gone or {}).get("release")), release_codec(h.get("release"))
    what = f"{_e(ep)} " if ep else ""
    if a is not None and b is not None and b > a:
        move = f" from {ca} to {cb}" if ca and cb and ca != cb else ""
        return f"{what}Upgraded {when}{move} (score {a:,} → {b:,})."
    if a is not None and b is not None and b < a:
        return f"{what}Replaced by a lower-scoring copy {when} (score {a:,} → {b:,})."
    if a is None or b is None:
        if gone is not None:                            # the arr itself logged it as an upgrade
            return f"{what}Replaced by a new copy {when} (an upgrade in {APP_NAMES.get(res.get('app'), 'the app')}'s eyes)."
        return f"{what}Imported a new copy {when}."     # an older arr's history has no scores: no claim either way
    return f"{what}Replaced by another copy {when}."


def title_file_score(res, h):
    """the score of the file there now that came with the title's newest import h (the movie's one file, or that
    episode's), as Radarr/Sonarr gives it with this page; None when it can't be told"""
    if res.get("app") != "sonarr":
        got = [_score_int(f.get("score")) for f in res.get("files") or [] if isinstance(f, dict)]
    else:
        got = [_score_int(e.get("score")) for e in _eps_with_files(res) if h.get("ep_id") is not None
               and e.get("id") == h.get("ep_id")]
    return got[0] if len(got) == 1 else None


def _hist_ep(x):
    """a history row's episode ("S01E04"), from the row or its release name; "" when neither says"""
    if x.get("ep"):
        return str(x["ep"])
    m = re.search(r"(?i)\bS(\d{1,3})E(\d{1,4})\b", str(x.get("release") or ""))
    return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}" if m else ""


def title_replaced(res, hist, i):
    """what the import hist[i] (a title's imports, newest first) replaced -> (the import before it of the same movie or
    episode, the arr's own delete event for it), each None when the history has none"""
    h = hist[i]
    ep = "" if res.get("app") != "sonarr" else _hist_ep(h)
    if res.get("app") != "sonarr":
        prev = hist[i + 1] if len(hist) > i + 1 else None
    else:
        prev = next((x for x in hist[i + 1:] if ep and (x.get("ep_id") == h.get("ep_id") and h.get("ep_id") is not None
                                                         or _hist_ep(x) == ep)), None)
    return prev, replaced_event(res, h, ep)


def title_best_lost(res):
    """1.1.3 (LIB-6): the best copy the title's newest import's movie or episode had in the last 30 days, when it scored
    clearly more (a rank step, arrtool.DRIFT_STEP) than the file there now -> {"score", "release", "date" (when it was
    replaced), "now", "now_release", "ep"}, else None. Not when the newest import itself replaced it: the page's first
    sentence says that one"""
    hist = [h for h in res.get("history") or [] if isinstance(h, dict) and h.get("event") in IMPORT_EVENTS
            and local_dt(h.get("date"))] if isinstance(res.get("history"), list) else []
    hist.sort(key=lambda h: str(h.get("date")), reverse=True)
    if not hist:
        return None
    movie, h0 = res.get("app") != "sonarr", hist[0]
    ep = "" if movie else _hist_ep(h0)
    if not movie and not ep:
        return None
    now_ = [_score_int(f.get("score")) for f in res.get("files") or [] if isinstance(f, dict)] if movie else \
        [_score_int(e.get("score")) for e in _eps_with_files(res) if h0.get("ep_id") is not None
         and e.get("id") == h0.get("ep_id")]
    now_ = now_[0] if len(now_) == 1 and now_[0] is not None else _score_int(h0.get("score"))
    if now_ is None:
        return None
    best = None
    for i, h in enumerate(hist):
        if (datetime.datetime.now() - local_dt(h["date"])).days > 30:
            break
        if not movie and _hist_ep(h) != ep:
            continue
        prev, gone = title_replaced(res, hist, i)
        a = replaced_score(prev, gone, now_)
        if a is not None and (best is None or a > best["score"]):
            src = (gone or {}).get("from") if isinstance((gone or {}).get("from"), dict) else None
            best = {"score": a, "release": str((src or prev or gone or {}).get("release") or ""), "date": h["date"],
                    "now": now_, "now_release": str(h0.get("release") or ""), "ep": ep, "newest": i == 0}
    if not best or best["newest"] or best["score"] - now_ < arrtool.DRIFT_STEP:
        return None
    return best


def best_lost_words(b):
    """"A better copy was here until 7 days ago: x265 QxR, score 3,870. Now x264, score 50." (title_best_lost,
    loop_best_lost), escaped"""
    def copy(rel, sc):
        rel = os.path.basename(str(rel or "").replace("\\", "/"))
        g = str(arrtool._parse_ctx(rel).get("group") or "") if rel else ""
        what = " ".join(x for x in (release_codec(rel), g) if x)
        return f"{_e(what)}, score {sc:,}" if what else f"score {sc:,}"
    return (f"A better copy{' of ' + _e(b['ep']) if b.get('ep') else ''} was here until {_when(b['date'])}: "
            f"{copy(b['release'], b['score'])}. Now {copy(b['now_release'], b['now'])}.")


def title_loop_cleared(res, i, ctx=None):
    """1.1.3 (LIB-1): why a "score went down" row no longer holds, or "": the replaced file scored high only by its file
    name, and the release it came from (the title's own history) scored no more than the copy that replaced it. The
    next report leaves the row out by the same rule (arrtool.old_origin)"""
    pick = i.get("chain") if isinstance(i.get("chain"), dict) else {}
    if i.get("area") != "loops" or pick.get("change") != "down" or "imported " in str(i.get("detail") or ""):
        return ""
    downs = [c for r in (ctx or {}).get("upgrades") or [] if isinstance(r, dict) and r.get("title") == i.get("what")
             for c in r.get("chain") or [] if isinstance(c, dict) and c.get("change") == "down"]
    if len(downs) > 1:
        return ""
    hist = [h for h in res.get("history") or [] if isinstance(h, dict) and h.get("event") in IMPORT_EVENTS
            and local_dt(h.get("date"))]
    hist.sort(key=lambda h: str(h.get("date")), reverse=True)
    t = local_dt(pick.get("date"))
    for n, h in enumerate(hist):
        if t and h.get("release") == pick.get("release") and abs((local_dt(h["date"]) - t).total_seconds()) <= 2:
            prev, gone = title_replaced(res, hist, n)
            b = _score_int(h.get("score"))
            a = replaced_score(prev, gone, b)
            if b is not None and a is not None and gone and a <= b and a != _score_int(gone.get("score")):
                return (f"the copy it replaced came from a release that scored {a:,}, and the new one scored {b:,}: "
                        "no step down")
    return ""


def replaced_event(res, h, ep=""):
    """R06-6: the arr's own "deleted because of an upgrade" event for the copy the import h replaced (the same movie,
    or the same episode), logged around the import; None when its history has none"""
    if not local_dt(h.get("date")):
        return None
    t = local_dt(h["date"])
    for x in res.get("history") or []:
        if not (isinstance(x, dict) and str(x.get("event") or "").endswith("FileDeleted")
                and str(x.get("reason") or "").lower() == "upgrade" and local_dt(x.get("date"))):
            continue
        if ep and not (x.get("ep_id") is not None and x.get("ep_id") == h.get("ep_id") or x.get("ep") == ep):
            continue
        if abs((local_dt(x["date"]) - t).total_seconds()) <= 6 * 3600:
            return x
    return None


def replaced_score(prev, gone=None, new=None):
    """the replaced copy's score, one way for the hero: the arr's deleted event's score, then the import before
    it, else None (never a guess). 1.1.3 (LIB-1): when that says the new copy (new: its score) is a step down, the
    release the file came from is asked first (gone["from"], arrtool.replaced_origins): a renamed file can score as
    another group. Taken only when it scored lower: it can clear a false drop, never make one up"""
    for x in (gone, prev):
        sc = _score_int((x or {}).get("score")) if isinstance(x, dict) else None
        if sc is not None:
            src = x.get("from") if x is gone and isinstance(x.get("from"), dict) else {}
            org = _score_int(src.get("score"))
            return org if new is not None and new < sc and org is not None and org < sc else sc
    return None


def title_verdict_html(res, ctx=None, st=None):
    """a title page's one-line answer under its name: what last happened to it (an upgrade only for the same movie
    or episode scoring higher), where it stands (title_state, the one verdict the Why card and Diagnostics share),
    and whether it needs the owner"""
    st = st or title_state(res, ctx)
    bits = [x for x in [title_event_words(res)] if x]
    if st.get("base", st["key"]) == "not_out":
        bits = []                          # an announced film: no upgrade facts
    tail = title_state_tail(st, res.get("instance") or "", (ctx or {}).get("queue"))
    if st.get("base", st["key"]) == "missing":
        imp = latest_import(res) if bits else None
        if imp and st.get("label") != "Not aired yet":
            # G9: the arr logged an import, yet no file is on disk: one sentence that says both, and the next step
            # (the toolbar's Rescan files), never "Imported a new copy … Nothing to do." beside "Missing"
            who = "Sonarr" if res.get("app") == "sonarr" else "Radarr"
            bits = [f"{who} logged an import {_when(imp['date'])}, but no file is on disk: Rescan files reads the "
                    "folder again."]
        else:
            # no file on disk leads: a recent import (since deleted, or failed) comes after it, never first
            bits = [diag_link(_e(w)) for w in st["words"]] + bits
        if tail == "Nothing to do.":
            tail = ""                      # G9: a missing title is never "Nothing to do."
    else:
        lost = title_best_lost(res) if bits else None
        if lost:
            bits.append(best_lost_words(lost))
            if tail == "Nothing to do.":
                tail = "Interactive Search can look for it again."
        bits += [diag_link(_e(w)) for w in st["words"]]
    gl = grab_loop_html((ctx or {}).get("grab_loop"))
    if gl:                                 # PROB-8: grabs that never arrive come first, and "Nothing to do." is not true
        tail = "" if tail == "Nothing to do." or "Interactive Search" in tail else tail
    said = " ".join(bits + ([tail] if tail else []))
    # 1.1.3: the grab loop is its own two short paragraphs: with the state after it, it was one long block
    why, sep, see = gl.partition("Another search would")
    return "".join(f"<p class='pans tverdict'>{x.strip()}</p>" for x in [x for x in (why, sep + see, said) if x] or [""])


def diag_link(h):
    """escaped verdict words with "(see Diagnostics)" as a link to the title page's Diagnostics card (1.0.6 L7)"""
    return h.replace("(see Diagnostics)", "(see <a href='#diag'>Diagnostics</a>)")


def latest_import(res):
    """the title's newest import in the last 30 days (title_event_words' event), or None"""
    hist = [h for h in res.get("history") or [] if isinstance(h, dict) and h.get("event") in IMPORT_EVENTS
            and local_dt(h.get("date"))] if isinstance(res.get("history"), list) else []
    hist.sort(key=lambda h: str(h.get("date")), reverse=True)
    if not hist or (datetime.datetime.now() - local_dt(hist[0]["date"])).days > 30:
        return None
    return hist[0]


def title_skip_pill(ctx, lib, item, libs=None, app=None, title="", back=None):
    """"Skipped in upgrade search …" for the title (a movie) or each skipped season, from the live sweep state
    (title_context reads it), so a Skip shows at once; '' when nothing is skipped. With libs and back: a small Stop
    skipping after each pill (the same safe command as the Skip menu's)"""
    out = []
    for r in ctx.get("search") or []:
        if r.get("list") != "snoozed" or key_item(r.get("key")) != (lib, item):
            continue
        sn = str(r.get("key")).split(":")[2] if str(r.get("key")).count(":") >= 2 else ""
        nxt = _int(r.get("next"))
        until = "for good" if nxt >= arrtool.SNOOZE_FOREVER else f"until {_date(nxt)}" if nxt else ""
        lead = ("Whole series: " if sn == arrtool.SERIES_SKIP_SEASON else "Season " + _e(sn) + ": " if sn else "")
        stop = ""
        t = snooze_target(lib, app, item, sn, title, libs, True) if back is not None and libs else None
        if t:
            whole = bool(t.get("series"))
            lab = "Stop skipping the series" if whole else "Stop skipping"
            what = str(t["title"] or "")[:200] + (f" season {t['season']}" if t.get("season") and not whole else "")
            stop = " " + act_form({"instance": t["instance"], "item": t["item"], "season": t["season"],
                                   "title": t["title"], "do": "unsnooze-series" if whole else "unsnooze",
                                   "label": lab, "aria": f"{lab}: {what}"}, back, "small")
        # pill and button side by side (the hero's pills row wraps them on a phone)
        out.append(f"<span class='pill p-off' title='The upgrade search leaves it alone {_e(until)}'>{lead}"
                   + (f"resting {_e(until)}: went back and forth" if r.get("loop_rest") else
                      f"skipped in upgrade search {_e(until)}") + f"</span>{stop}")
    return " ".join(out[:6])


def age_words(at, now=None):
    """how old a report is, short: "40 min", "3 h", "2 days"; '' when the time can't be read"""
    t = local_dt(at) if at else None
    if not t:
        return ""
    sec = max(0, ((now or datetime.datetime.now()) - t).total_seconds())
    if sec < 3600:
        return f"{max(1, int(sec // 60))} min"
    if sec < 2 * 86400:
        return f"{int(sec // 3600)} h"
    return f"{int(sec // 86400)} days"


def report_age_words(ats, what="reports", now=None):
    """R06-11: one way to say how old the report rows on a title page are: "from a report 2 h old", "from reports
    1–3 h old" (the youngest and oldest). ats: the reports' times; '' when none can be read"""
    ts = sorted((local_dt(a) for a in ats or () if a and local_dt(a)), reverse=True)
    if not ts:
        return ""
    lo, hi = age_words(ts[0].isoformat(), now), age_words(ts[-1].isoformat(), now)
    if lo == hi:
        return f"from {'a report' if what == 'reports' else 'the ' + what} {lo} old"
    a, b = lo.split(" ", 1), hi.split(" ", 1)
    span = f"{a[0]}–{hi}" if a[1:] == b[1:] else f"{lo} to {hi}"
    return f"from {what} {span} old"


_ROW_SE_RX = re.compile(r"(?i)\bS(\d{1,3})E(\d{1,4})\b")
_ROW_SEASON_RX = re.compile(r"(?i)\bseason (\d{1,4})\b")


def title_row_stale(res, texts=(), name=None, season=None, at=None):
    """R06-2: why a report row about this title no longer matches what the page just read from the arr, or '': the
    file it names isn't on disk, the episodes it names have no file or aren't monitored now, its season isn't
    monitored now, or a new copy was imported since the report (at)"""
    files = [f for f in res.get("files") or [] if isinstance(f, dict)]
    whole = _int(res.get("files_total")) <= len(files)
    if name and whole:
        base = os.path.basename(str(name).replace("\\", "/"))
        known = set()
        for f in files:
            known |= {str(f.get(k) or "") for k in ("name", "scene", "path", "relative")}
            known.add(os.path.basename(str(f.get("path") or "").replace("\\", "/")))
        if base and str(name) not in known and base not in known and \
                os.path.splitext(base)[0] not in {os.path.splitext(k)[0] for k in known if k}:
            return "the file it names isn't on disk now"
    text = " ".join(str(t or "") for t in texts)
    eps = [e for e in res.get("episodes") or [] if isinstance(e, dict)]
    named = {(int(a), int(b)) for a, b in _ROW_SE_RX.findall(text)}
    mine = [e for e in eps if (_int(e.get("season")), _int(e.get("episode"))) in named]
    if named and mine and len(mine) == len(named):
        if not any(e.get("has_file") for e in mine):
            return "those episodes have no file now"
        if all(e.get("monitored") is False for e in mine):
            return "those episodes aren't monitored now"
    seasons = {_int(x.get("season")): x for x in res.get("seasons") or [] if isinstance(x, dict)}
    sns = ({_int(season)} if isinstance(season, int) and not isinstance(season, bool) else set()) | \
        {int(x) for x in _ROW_SEASON_RX.findall(text)} | {a for a, _b in named}
    if sns and all(n in seasons for n in sns):
        if all(seasons[n].get("monitored") is False for n in sns):
            return ("Season " + ", ".join(str(n) for n in sorted(sns)) + (" isn't" if len(sns) == 1 else " aren't")
                    + " monitored now")
        if not named and all(not _int(seasons[n].get("files")) for n in sns):
            return "that season has no files now"
    t = local_dt(at) if at else None
    if t:
        movie = res.get("app") != "sonarr"
        for h in res.get("history") or []:
            if isinstance(h, dict) and h.get("event") in IMPORT_EVENTS and local_dt(h.get("date")) and \
                    local_dt(h["date"]) > t:
                ep = str(h.get("ep") or "")
                m = _ROW_SE_RX.search(ep or str(h.get("release") or ""))
                if movie or (m and (int(m.group(1)), int(m.group(2))) in named):
                    return "a new copy was imported since"
        # 1.1.3 (LIB-2): a long series' history is cut short, so each file's own date is looked at too
        want = {e.get("file") for e in mine} if named and len(mine) == len(named) else None
        mine_f = [f for f in files if movie or want and f.get("id") in want]
        if mine_f and (movie or len(mine_f) == len(want)) and all(
                local_dt(f.get("added")) and local_dt(f["added"]) > t for f in mine_f):
            return "a new copy was imported since"
    return ""


def title_verdict_stale(res, i):
    """R2 (S08-06): a whole-title or whole-season To fix verdict (At your quality and still monitored: its area,
    never its words) checked against the live read -> why it no longer holds ("the live read shows 39 of 65 episodes
    at target now"), or ''"""
    if not isinstance(i, dict) or i.get("area") != "at-quality":
        return ""
    sn = _int(str(i.get("ident") or "").rpartition(":")[2])
    cut = title_cut(res)
    if res.get("app") == "sonarr":
        eps = [e for e in _eps_with_files(res) if not sn or _int(e.get("season")) == sn]
        at = sum(1 for e in eps if ep_at_target(e, cut if _eps_scored(res) else None))
        if eps and at < len(eps):
            n, aired = (len(eps), "") if sn else title_ep_counts(res)[1::2]      # the whole show: counted as its hero is
            return f"the live read shows {at} of {n} {aired}episodes at target now"
        status = str(res.get("status") or "")
        if not sn and status and status != "ended":
            return f"the series is {status} now"
        return ""
    scores = [_score_int(f.get("score")) for f in res.get("files") or [] if isinstance(f, dict)
              and _score_int(f.get("score")) is not None]
    if cut and scores and max(scores) < cut:
        return f"its file scores {max(scores):,} now, below the target {cut:,}"
    return ""


# rows a title, season or episode that isn't monitored any more puts out of date; every other row is about a file, which
# is still there and still wrong when nobody watches it
STALE_WHEN_UNMONITORED = ("at-quality", "search")


# the areas whose rows are about the file itself: a copy imported after their check puts them out of date
FILE_ROW_AREAS = ("loops", "worse", "search", "misscored", "import", "language", "hdr", "decode", "dubbed", "subscore", "subs",
                  "size", "group", "legacy-group", "legacy-risk", "mislabeled-remux", "effrefuse", "fileonly", "at-quality")


def title_fix_split(res, ctx):
    """1.1.3: a title's To fix rows against the read of the title -> ([(row, note)] that still need a look, [(row, why)]
    out of date). An out of date one asks nothing of the owner: it isn't counted, and Needs you doesn't go by it"""
    ctx = ctx or {}
    rat = ctx.get("report_at") if isinstance(ctx.get("report_at"), dict) else {}
    live, old = [], []
    for i in ctx.get("fix") or []:
        if not isinstance(i, dict):
            continue
        area = i.get("area")
        if i.get("filed"):
            continue                         # LIB-7: shown under Filed as fine, with its reason
        why = title_row_stale(res, (i.get("what"), i.get("detail")), None, None,
                              title_fix_at(rat).get(area) if area in FILE_ROW_AREAS else None) or \
            title_loop_cleared(res, i, ctx) or \
            ("it was marked resolved: the title got a new import since" if i.get("resolved") else "")
        if why and why.endswith("monitored now") and area not in STALE_WHEN_UNMONITORED:
            live.append((i, "" if area == "unmonitored" else why))
        elif why or title_verdict_stale(res, i):
            old.append((i, why or title_verdict_stale(res, i)))
        else:
            live.append((i, ""))
    return live, old


def title_fix_at(rat):
    """{To fix area: when the report its rows come from was made} for a title's report times ("areas": the areas with a
    check of their own, title_context)"""
    return dict(rat.get("areas") if isinstance(rat.get("areas"), dict) else {},
                loops=rat.get("upgrades"), search=rat.get("search"), misscored=rat.get("audit"))


def title_mis_live(res, ctx):
    """a title's Scores wrong rows (the audit's) whose file is still the one on disk"""
    ctx = ctx or {}
    rat = ctx.get("report_at") if isinstance(ctx.get("report_at"), dict) else {}
    # R2 (S08-06): with the audit's time, so a copy imported since grays its row too
    return [x for x in ctx.get("mismatch") or [] if isinstance(x, dict) and
            not title_row_stale(res, (x.get("title"),), x.get("name"), x.get("season"), rat.get("audit"))]


def stale_note_html(why, at=None):
    """the line under a report row the page found out of date (title_row_stale)"""
    age = age_words(at) if at else ""
    return (f"<span class=stnote>From the report {age + ' ago' if age else 'before this read'}: {_e(why)}, so it may no "
            "longer apply.</span>")


_SCORE_NUM_RX = re.compile(r"(?i)\b(scores?|score now|score then|reaches|target)( of)? (-?\d{4,9})\b")


def report_text(t):
    """R06-14: a report's sentence as the page prints scores: "scores -9930" as "scores -9,930", and a list cut short
    ("x265 Tier 8 compact (NeoNoir, HODL, EmHD") closed with "…)" """
    t = _SCORE_NUM_RX.sub(lambda m: f"{m.group(1)}{m.group(2) or ''} {int(m.group(3)):,}", str(t or ""))
    if t.count("(") > t.count(")"):
        t = t.rstrip(" ,") + "…)"
    return t


def render_title(res, ctx=None, links=(), libs=None, ov=None, why=None, why_err="", note="", err="", came=None,
                 read_age=None, season=None):
    """/title: one movie or series as the arr apps show it: a toolbar of safe commands, the title (monitored,
    library, profile and its variant, path, size), its files with MediaInfo, its seasons, what the reports know
    (To fix, queue, upgrade search, Leaving Soon, Plex, commands sent, the arr's history) and Why not on request"""
    ctx, res = ctx or {}, title_scored(res)
    lib, item, app = res["instance"], res["id"], res.get("app")
    movie = app == "radarr"
    # every button comes back with the crumb and Why not it was pressed under
    back = title_href(lib, item) + (came[2] if came and len(came) > 2 else "&why=1" if why is not None else "")
    name = str(res.get("title") or f"#{item}")
    yr = f" ({res['year']})" if res.get("year") and not re.search(r"\(\d{4}\)\s*$", name) else ""
    base = {"instance": lib, "item": str(item), "title": name[:200]}
    mon = res.get("monitored")
    snoozed = {str(r.get("key")) for r in ctx.get("search") or [] if r.get("list") == "snoozed"}
    st = title_state(res, ctx)            # the one verdict: hero, Why card and Diagnostics
    not_out = st["base"] == "not_out"
    # the toolbar: the commands for the whole title, then Why not and the arr's own page. An announced film has no
    # file to rescan
    tb = ([] if not_out else [tb_act(dict(base, do="refresh", label="Rescan files"), back, "refresh")])
    finds = [tb_act(dict(base, do="search", label="Search now"), back, "search")]
    if movie:
        finds.append(tb_act(dict(base, do="releases", label="Interactive Search"), back, "releases"))
    if mon is False:
        # live review (library-17): an unmonitored title's verdict says nothing looks for it: Monitor… comes first
        # and the searches after it, quiet (a search still works, once)
        tb.append(tb_act(dict(base, do="monitor", label="Monitor…"), back, "unmonitored"))
        tb += [x.replace("<form class='inline tba'", "<form class='inline tba tbquiet'", 1) for x in finds]
    else:
        tb += finds
        if isinstance(mon, bool):
            tb.append(tb_act(dict(base, do="unmonitor", label="Unmonitor…"), back, "unmonitor"))
    tb.append("<i></i>")
    if not movie:     # a series searches one season at a time: Interactive Search is on each row of its Seasons table
        tb.append(tb_link("#seasons", "Seasons ↓", "releases", "Interactive Search, one season at a time"))
    tb.append(tb_link(back.replace("&why=1", "") + "&why=1#whynot",
                      "Why isn't it downloaded?" if st["base"] in ("not_out", "missing") else "Why no upgrade?",
                      "why-not", "why the upgrade search hasn't upgraded or fetched it (only reads)"))
    for lbl, url in links:
        tb.append(tb_link(url, lbl + " ↗", "open", lbl, ext=True))
    # the hero
    variant = str(res.get("variant") or "Standard")
    pills = [f"<span class='pill p-mut'>{_e(lib)}</span>"]
    if res.get("protected"):
        pills.append("<a class='pill p-mut' href='/help#read-only-and-managed' title='Read only: the tool never "
                     "changes its settings. The page still sends safe commands.'>Read only</a>")
    if res.get("profile"):
        pills.append(f"<span class='pill p-run'>{_e(arrtool.base_of(res['profile']))}</span>" +
                     (f" <span class='pill {'p-ok' if variant == 'Efficient' else 'p-find'}'>{_e(VARIANT_PILL_WORDS.get(variant, variant))}</span>"
                      if variant != "Standard" else ""))
    if res.get("status"):
        pills.append(f"<span class=mut>status: {_e(res['status'])}</span>")
    facts = [f"{size_text(res.get('size'))} on disk", plural(_int(res.get("files_total")), "file")]
    if not_out:
        facts = ["no file yet"]           # nothing to upgrade before it comes out
    elif movie and not _int(res.get("files_total")) and not any(isinstance(f, dict) for f in res.get("files") or []):
        # the verdict says "No file on disk": never "0 GB on disk · 0 files" beside it, only the goal
        facts = [title_goal_words(res)] if res.get("cutoff") else []
    elif res.get("cutoff") and res.get("upgrades") is not False:
        # 1.1.1: a profile with upgrades off (a Keep copy) has no goal: "upgrades off" below says it, never
        # "upgrade until … · 96 of 744 episodes there"
        goal = title_goal_words(res)
        if any("(target " in str(w) for w in st.get("words") or []):
            goal = goal.split(" · until score")[0]        # library-17: the verdict already said score and target
        facts.append(goal)
    if res.get("upgrades") is False and not not_out:
        facts.append("upgrades off")
    # the size and the file count are one pair ("12.3 GB on disk · 1 file"); every other fact its own line
    tfacts = ([" · ".join(facts[:2])] + facts[2:] if len(facts) > 1 and facts[0].endswith(" on disk") else facts)
    tfacts = [sentence(x) for x in tfacts]
    ids = [f"{w} {res[k]}" for k, w in (("tmdbId", "TMDB"), ("tvdbId", "TVDB"), ("imdbId", "IMDb")) if res.get(k)]
    hero_acts = []
    if movie and not not_out:             # an announced film: nothing for the upgrade search to skip yet
        hero_acts.append(snooze_menu(snooze_target(lib, app, item, "", name, libs, f"{lib}:{item}:" in snoozed),
                                     back))
    elif res.get("seasons"):
        # the whole series at once ("library:id:*" in the sweep's state; it wins over a season's own skip), or one
        # season at a time in the Seasons table
        whole_key = f"{lib}:{item}:{arrtool.SERIES_SKIP_SEASON}"
        hero_acts.append(snooze_menu(snooze_target(lib, app, item, arrtool.SERIES_SKIP_SEASON, name, libs,
                                                   whole_key in snoozed), back))
    ovs = ctx.get("overlay") if isinstance(ctx.get("overlay"), dict) else {}
    hero_acts.append(overlay_buttons(ov, lib, item, name, res.get("year"), back=back,
                                     current={variant} | set(_strs(ovs.get("live")))
                                     # no file: no copy to keep
                                     | ({"Keep"} if movie and not any(isinstance(f, dict) for f in res.get("files") or [])
                                        else set()),
                                     staged=_strs(ovs.get("staged")), skip=small_files_skip(lib, libs)))
    hero_acts.append(effrefuse_title_html(ctx.get("effrefuse"), ov, lib, item, name, res.get("year"), back,
                                          staged=_strs(ovs.get("staged")),
                                          current={variant} | set(_strs(ovs.get("live")))))
    for r in ctx.get("plex") or []:
        if r.get("instance") is None and re.match(r"^\d{1,10}\Z", str(r.get("rk") or "")):
            hero_acts.append("".join(act_form(a, back, "small") for a in plex_refresh_acts(r["rk"], name)))
            break
    gauge = title_ladder_gauge(res)
    verdict = title_verdict_html(res, ctx, st)
    out = [flash_html(note, err),
           f"<section class='hero{' hasg' if gauge else ''}'>{poster_box(lib, item, name, True)}{gauge}"
           f"<div class=pills>{title_mon_pill(mon)}{' '.join(pills)} "
           f"{title_skip_pill(ctx, lib, item, libs, app, name, back)}</div>"
           + verdict + (f"<div class=path>{_e(res['path'])}</div>" if res.get("path") else "")
           # 1.0.9: the size and file count, the goal, upgrades off: each a line
           + (f"<p class=tfacts>{'<br>'.join(_e(x) for x in tfacts)}</p>" if tfacts else "")
           + (f"<p class=mut>{_e(' · '.join(ids))}</p>" if ids else "")
           + (f"<div class=acts>{''.join(hero_acts)}</div>" if any(hero_acts) else "") + "</section>"]
    files = [f for f in res.get("files") or [] if isinstance(f, dict)]
    if movie:
        head = f"<section><h2>Files <span class=mut>({_int(res.get('files_total'))})</span></h2>"
        if files and rename_ok(libs, lib):
            head += f"<div class=acts>{act_form(dict(base, do='rename', label='Rename…'), back, 'small')}</div>"
        out.append(head + (title_files_table(res, files, back, libs) if files else "<p class=mut>No files on disk.</p>"))
        if _int(res.get("files_total")) > len(files):
            out.append(f"<p class=mut>The first {len(files)} of {_int(res['files_total'])} files.</p>")
        out.append("</section>")
    else:
        out.append(render_season_map(res, back))
        out.append(render_seasons(res, back, libs, snoozed, season))
    # diagnostics: what the reports already know, each part with how old its report is, and every row checked
    # against what was just read from the arr (R06-2, R06-5, R06-11): one whose file or season changed since is
    # grayed with the reason
    rat = ctx.get("report_at") if isinstance(ctx.get("report_at"), dict) else {}
    d = []
    mis_all = [x for x in ctx.get("mismatch") or [] if isinstance(x, dict)]
    mis = title_mis_live(res, ctx)
    if mis_all and not mis:
        why_ = title_row_stale(res, (mis_all[0].get("title"),), mis_all[0].get("name"), mis_all[0].get("season"),
                               rat.get("audit"))
        d.append(f"<div class=mut><p><b>Scores wrong</b> ({plural(len(mis_all), 'file')}, "
                 f"{_e(report_age_words([rat.get('audit')], 'audit') or 'from the audit')}): "
                 f"{_e(why_)} for each, so it no longer applies. The next audit drops it.</p></div>")
    if mis:
        x = mis[0]
        fix = (" <a href='#seasons'>Rename… is on each season</a>" if not movie else
               " Rename… is under Files." if rename_ok(libs, lib) else "")
        age_ = report_age_words([rat.get("audit")], "audit")
        gone_ = len(mis_all) - len(mis)
        d.append(f"<div class=warn><p><b>Scores wrong:</b> {_e(arrtool.MISMATCH_CAUSES.get(x.get('cause'), x.get('cause')))}"
                 f" ({plural(len(mis), 'file')}{', ' + _e(age_) if age_ else ''}). {mismatch_now_should(x)}"
                 + (f" <span class=mut>{plural(gone_, 'more file')} it named {'is' if gone_ == 1 else 'are'} gone "
                    "since.</span>" if gone_ else "") + f"</p><p>{fix} "
                 f"<a href='{_e(page_url('/mismatches', lib=lib, q=name))}'>On Mis-scored files →</a> · "
                 "<a href='/naming'>Naming fix →</a></p></div>")
    fx = ctx.get("fix") or []
    fx_live, fx_old = title_fix_split(res, ctx)
    fx_at = title_fix_at(rat)
    if fx_live:
        # 1.1.3 (LIB-2): the rows' own reports only; each row says its area's age when they differ
        ages_ = {a: age_words(fx_at.get(a)) for a in {i.get("area") for i, _w in fx_live}}
        age_ = report_age_words([fx_at[a] for a in ages_ if fx_at.get(a)])
        d.append(f"<h3>To fix <span class=mut>({len(fx_live)}){' · ' + _e(age_) if age_ else ''}</span></h3>"
                 "<table><tr><th>what</th><th>area</th>"
                 "<th class=act><span class=sr>Actions</span></th></tr>" + "".join(
                     f"<tr{' class=stale' if st_ else ''}><td>{_e(i['what'])}"
                     + (stale_note_html(st_, fx_at.get(i.get("area"))) if st_ else "") +
                     f"<div class=mut>{_e(report_text(str(i.get('detail') or '')[:300]))}</div>"
                     # 1.0.10 (36): a long one a sentence a line (steps), never one block in the row
                     f"<div class='mut fxadv'><b>What to do:</b> {advice_lines_html(i.get('fix'))}</div>"
                     f"{fix_steps_html(i.get('steps'))}</td>"
                     f"<td>{_e(FIX_AREAS.get(i['area'], i['area']))}"
                     + (f"<div class=mut>checked {_e(ages_[i.get('area')])} ago</div>"
                        if len(set(ages_.values())) > 1 and ages_.get(i.get("area")) else "") + "</td><td class=act>"
                     # the 4K HDR row's own fix (its confirm lists the files and asks first), then the row on To fix
                     + (gate_form(i["gate"]["action"], i["gate"]["fields"], i["gate"].get("label") or "Go on…",
                                  "" if i["gate"].get("cls") == "" else "pri")
                        + " " if isinstance(i.get("gate"), dict) and i["gate"].get("action") in (RESLABEL_POST,
                                                                                                 REPLABEL_POST,
                                                                                                 REMUX_POST,
                                                                                                 LEGACYGROUP_POST,
                                                                                                 REALLOW_POST)
                        and isinstance(i["gate"].get("fields"), dict) else "")
                     + f"<a href='{_e(fix_row_href(i))}'>Open on To fix →</a></td></tr>"
                     for i, st_ in fx_live[:TITLE_FIX_SHOWN])
                 + "</table>")
    filed_ = [i for i in fx if isinstance(i, dict) and i.get("filed")]
    if filed_:
        # 1.1.3 (LIB-7): what To fix files as fine is filed here too, with its reason; it asks for nothing
        more_ = len(filed_) - TITLE_FIX_SHOWN
        d.append(f"<details class=hfold><summary>Filed as fine ({len(filed_)}): nothing to do</summary>"
                 "<table><tr><th>what</th><th>why it's fine</th><th class=act><span class=sr>Actions</span></th></tr>"
                 + "".join(f"<tr><td>{_e(i.get('what'))}<div class=mut>{_e(FIX_AREAS.get(i.get('area'), i.get('area')))}"
                           f"</div></td><td class=mut>{_e(str(i['filed'])[:400])}</td><td class=act>"
                           f"<a href='{_e(fix_row_href(i))}'>Open on To fix →</a></td></tr>"
                           for i in filed_[:TITLE_FIX_SHOWN]) + "</table>"
                 + (f"<p class=mut>And {more_} more.</p>" if more_ > 0 else "") + "</details>")
    if fx_old:
        # 1.1.3: what the reports listed that no longer holds: why, and no advice; the next report drops it
        more_ = len(fx_old) - TITLE_FIX_SHOWN
        d.append(f"<details class=hfold><summary>Out of date ({len(fx_old)}): nothing to do</summary>"
                 "<p class=mut>The last reports listed these, and what was just read from "
                 f"{_e(APP_NAMES.get(app, 'Radarr/Sonarr'))} says they no longer hold. The next report drops them.</p>"
                 "<table><tr><th>what</th><th>area</th></tr>" + "".join(
                     f"<tr class=stale><td>{_e(i.get('what'))}{stale_note_html(why_, fx_at.get(i.get('area')))}</td>"
                     f"<td>{_e(FIX_AREAS.get(i.get('area'), i.get('area')))}</td></tr>"
                     for i, why_ in fx_old[:TITLE_FIX_SHOWN]) + "</table>"
                 + (f"<p class=mut>And {more_} more.</p>" if more_ > 0 else "") + "</details>")
    qs = ctx.get("queue") or []
    if qs:
        marks = ctx.get("queue_marks") or {}
        # the download's tier, score and Explain (why it was grabbed starts here), and a delay profile's hold
        d.append("<h3 id=queue>In the queue</h3><table><tr><th>download</th><th>state</th><th class=act><span class=sr>Actions</span></th></tr>"
                 + title_queue_rows(qs[:20], libs, marks, back) + "</table>"
                 + (f"<p class=mut>{_e(age_[0].upper() + age_[1:])}. Check now on <a href='/queue'>Queue</a> reads it again.</p>"
                    if (age_ := report_age_words([rat.get("queue")], "queue check")) else ""))
    sr, up = ctx.get("search") or [], ctx.get("upgrades") or []
    hd = [r for r in ctx.get("held") or [] if isinstance(r, dict)]
    if sr or up or hd:
        rows = []
        fixed = any(i.get("area") == "loops" for i in fx)
        for r in hd:
            # held by a guard (the last plan), or let through by the owner's allow until its files change
            sn = r.get("season")
            tgt = f"Season {sn}" if isinstance(sn, int) and not isinstance(sn, bool) else "the movie" if movie else \
                "the series"
            state_ = (f"you let the upgrade search replace it ({_e(sweep_allow_words(_strs(r.get('allowed'))))} "
                      "lifted) until its files change" if r.get("allowed") else
                      f"held: {_e(report_text(held_words(r.get('why'))))}")
            btns = "".join(" " + act_form(a, back, "small") for a in sweep_allow_target(
                lib, app, item, "" if sn in (None, "") else sn, name, r.get("holds") or [], bool(r.get("allowed")),
                libs, held=bool(r.get("guard")) and not r.get("allowed")))
            st_ = title_row_stale(res, (), None, sn if isinstance(sn, int) else None)
            rows.append(f"<tr{' class=stale' if st_ else ''}><td>{_e(tgt)}"
                        + (stale_note_html(st_, rat.get("plan")) if st_ else "") +
                        f"</td><td>{_e(sweep_lane_words(r.get('lane')))}</td>"
                        f"<td>{state_}<div class=acts>{btns}</div></td></tr>")
        for r in sr:
            until = ("you press Stop skipping" if _int(r.get("next")) >= arrtool.SNOOZE_FOREVER else
                     _date(_int(r.get("next")))) if r.get("list") == "snoozed" else ""
            # the target in words (the movie, or Season N), the lane by its name, a next step for a give-up
            sn = str(r.get("key") or "").split(":")[2] if str(r.get("key") or "").count(":") >= 2 else ""
            tgt = f"Season {sn}" if re.match(r"^\d{1,4}\Z", sn) else "the movie" if movie else "the series"
            nxt = ("Search season to try again, or Skip" if sn else "Search now to try again, or Skip")
            rows.append(f"<tr><td>{_e(tgt)}</td><td>{_e(sweep_lane_words(r.get('lane')))}"
                        "</td><td>" + (f"resting until {_e(until)}: it went back and forth. {REST_NEXT}"
                                       if until and r.get("loop_rest") else f"skipped until {_e(until)}" if until else
                                       f"given up after {_int(r.get('streak'))} empty searches: {nxt}") + "</td></tr>")
        for r in up:
            if fixed:                                       # To fix above already shows this one
                continue
            st_ = title_row_stale(res, (r.get("title"),), None, None, rat.get("upgrades"))
            rows.append(f"<tr{' class=stale' if st_ else ''}><td>{_e(r.get('title'))}"
                        + (stale_note_html(st_, rat.get("upgrades")) if st_ else "") + "</td><td>imports</td>"
                        f"<td class=bad>{_e(report_text('; '.join(_strs(r.get('flags')))))}</td></tr>")
        # the table only with rows: a looping title's grabs are already under To fix above
        age_ = report_age_words([rat.get(k) for k in (("plan",) if hd else ()) + (("search",) if sr else ()) +
                                 (("upgrades",) if up else ()) if rat.get(k)])
        d.append(f"<h3>Upgrade search{' <span class=mut>· ' + _e(age_) + '</span>' if age_ else ''}</h3>" + (
            "<table><tr><th>target</th><th>lane</th><th>state</th></tr>" + "".join(rows) + "</table>" if rows else
            "<p class=mut>The looping grabs are under "
            f"{'To fix' if any(i.get('area') == 'loops' for i, _w in fx_live) else 'Filed as fine' if any(i.get('area') == 'loops' for i in filed_) else 'Out of date'} above.</p>"))
    ls = ctx.get("leaving") or []
    if ls:
        d.append("<h3>Leaving Soon</h3><ul>" + "".join(
            f"<li>{'in the collection' if x.get('list') == 'in' else 'about to go in'}: {_e(x.get('reason'))}; grace "
            f"deadline {_date(x.get('deadline'))}{' (offered by plan)' if x.get('due') else ''}</li>" for x in ls)
            + "</ul><p class=mut><a href='/leaving-soon'>Open Leaving Soon →</a></p>")
    if ctx.get("ls_why"):
        # the page answers it (the same read-only check); the command stays folded for the terminal
        d.append(("" if ls else "<h3>Leaving Soon</h3>") +
                 f"<p><a href='{_e(page_url('/leaving-soon', why=name[:120], lib=lib))}#why'>Why is it in Leaving "
                 "Soon, or not? →</a> <span class=mut>a check of each rule (it only reads)</span></p>"
                 "<details class=hfold><summary>Command line</summary>" + cmd_block(ctx["ls_why"]) + "</details>")
    px = ctx.get("plex") or []
    if px:
        d.append("<h3>Plex</h3><ul>" + "".join(f"<li>{_e(str(r.get('kind')).replace('_', ' '))}"
                                               f"{': ' + _e(r.get('path')) if r.get('path') else ''}</li>" for r in px)
                 + "</ul>")
    for kind, rows in sorted((ctx.get("ms") or {}).items()):         # 1.3.0 (M7-1): Jellyfin and Emby, each with its Refresh
        sv, said = arrtool.MS_LABEL[kind], []
        for r in rows[:20]:
            # as on To fix: a Refresh neither matches nor splits an item
            acts = [] if r["kind"] in ("unmatched", "duplicates") else ms_refresh_acts(kind, r.get("rk"), name)
            said.append(f"<li>{_e(str(r.get('episode') or '') + ' ' if r.get('episode') else '')}{_e(MS_TITLE_WORDS[r['kind']].format(s=sv))}"
                        f"{': ' + _e(r['path']) if r.get('path') else ''}"
                        f"{' ' + ''.join(act_form(a, back, 'small') for a in acts) if acts else ''}</li>")
        if said:
            more = f"<li class=mut>and {len(rows) - 20} more</li>" if len(rows) > 20 else ""
            d.append(f"<h3>{_e(sv)}</h3><ul>{''.join(said)}{more}</ul>")
    cm = ctx.get("commands") or []
    if cm:
        d.append("<h3>Sent from this page</h3><table><tr><th>when</th><th>command</th><th>result</th></tr>" + "".join(
            f"<tr><td>{_when(r.get('at'))}</td><td>{_e(r.get('what'))}</td>"
            f"<td class='{'bad' if r.get('phase') in ('error', 'unknown') else ''}'>{_e(r.get('phase') or 'ok')}"
            f"{' ' + _e(r.get('error')) if r.get('error') else ''}</td></tr>" for r in cm) + "</table>")
    hist = res.get("history")
    if isinstance(hist, list) and hist:
        # a long-running series has a long history: it folds after the first rows
        d.append(f"<h3>{_e(APP_NAMES.get(app, 'Radarr/Sonarr'))} history</h3>" + fold_rows(
            ("hist", lib, res.get("id")), "<tr><th>when</th><th>event</th>"
                 "<th>release</th><th>quality</th><th class=num title='The score Radarr/Sonarr gave it then (at the grab or "
                 "import). The score now is under Files'>score then</th><th class=act></th></tr>",
            [title_history_row(h, lib, p) for h, p in zip([h for h in hist if isinstance(h, dict)],
                                                          title_history_prev(hist, app == "sonarr"))]))
    elif hist is None:
        d.append("<p class=mut>Radarr/Sonarr's history for this title was not read (an older version?).</p>")
    # the same verdict as the hero, named once here so Diagnostics never reads as a second answer
    where = f"<p>Where it stands: <b>{_e(st['label'])}</b></p>" + title_looked_html(res)
    out.append("<section id=diag><h2>Diagnostics</h2>" + where + ("".join(d) if d else
                                                   "<p class='mut emptyl'>Nothing open for this title in the reports.</p>")
               + "<p class=mut>From the jobs' last reports and Radarr/Sonarr's history. Nothing here changes anything "
               "until you press a button. Each button that changes Radarr/Sonarr asks first."
               "</p></section>")
    # why not: on request only (it reads the queue, the grabs and the upgrade search's state)
    # asked for, the card goes right under the title, not under the history
    wy = []
    if isinstance(why, dict):
        ts = [t for t in why.get("titles") or [] if isinstance(t, dict)] if isinstance(why.get("titles"), list) \
            else []
        wy += [why_not_card(t, libs, ov, back, buttons=False, link=False, state=st, lib=lib,
                            idle=ctx.get("search_idle") or "") for t in ts[:1]]
        age_ = report_age_words([rat.get("search"), rat.get("plan")])
        if ts and age_:
            # the card reads the arr now; its upgrade search facts come from the search's own report and the plan
            wy.append(f"<p class='mut tread'>The upgrade search's part of this answer is {_e(age_)}.</p>")
        if not ts:
            wy.append("<section id=whynot class=warn><p>Why not found nothing to say about this title.</p></section>")
    elif why_err:
        wy.append("<section id=whynot class=warn><h2>Why not</h2>" + f"<p>{_e(why_err)}</p>" +
                  f"<p><a class=btn href='{_e(back.replace('&why=1', ''))}&amp;why=1#whynot'>Run Why not again"
                  "</a></p></section>")
    out[2:2] = wy
    # the way back to the page the title was opened from, and where the title sits
    # the library by name, and its disk use on Storage said as such (there is no page listing a library's titles)
    crumb = (f"<a href='{_e(came[0])}'>‹ {_e(came[1])}</a> · " if came else "") + \
        f"<span class=mut>{_e(lib)} (<a href='{_e(page_url('/storage', lib=lib))}' title='{_e(lib)} on Storage'>" \
        f"disk use →</a>) › {_e(name + yr)}</span>"
    if read_age is not None:
        # R15-4: the page reuses a read for TITLE_TTL seconds; how old this one is, and Read again (reads it now)
        ago = ("just now" if read_age < 5 else f"{int(read_age)} s ago" if read_age < 90 else
               f"{int(read_age // 60)} min ago" if read_age < 5400 else f"{round(read_age / 3600)} h ago")
        # 1.1.3: a very long series shows its last read at once while it is read again in the background
        more = (", reading it again now. Reload in a few seconds for the new read" if res.get("reading") is True else
                f", not read again: {res['failed']}" if isinstance(res.get("failed"), str) else "")
        crumb += (f" <span class=mut>· read from {_e(APP_NAMES.get(app, 'Radarr/Sonarr'))} {ago}{_e(more)}</span> <a href='"
                  f"{_e(back + (f'&season={_int(season)}' if season is not None else '') + '&fresh=1')}'>Read again</a>")
    return page(name + yr, f"<p class=crumb>{crumb}</p>" + "".join(out), h1=name + yr, tools="".join(tb), intro="Title")


# the Rank ladder's Explain samples: data/tier-samples.json, written from tests/fixtures.json by tools/gen_samples.py
# (the image ships data/, never tests/)
SAMPLES_PATH = os.path.join(HERE, "data", "tier-samples.json")
_SAMPLES = {}


def tier_samples(app):
    """{format name: a sample release name that must match it}, for one app; {} when the file is missing or bad"""
    if app not in _SAMPLES:
        try:
            with open(SAMPLES_PATH, encoding="utf-8") as fh:
                got = json.load(fh).get(app) or {}
        except (OSError, ValueError, AttributeError):
            got = {}
        _SAMPLES[app] = {str(k): v for k, v in got.items() if isinstance(v, str) and v} \
            if isinstance(got, dict) else {}
    return _SAMPLES[app]


SUGGEST_SHOWN = 25


# a "group" name that is more likely a word than a release group: two characters or fewer, or all lower-case
# letters ("ben", "lt", "positive"; real groups such as NTb or EVO keep a capital). Such rows are listed folded, with no Stage button: What if is still one click away
def noise_group(g):
    g = str(g or "")
    return len(g) <= 2 or bool(re.match(r"^[a-z]+\Z", g))


def suggested_ranks_html(rows, show_all=False, q="", lib=None):
    """the "Suggested ranks" section: release groups your ranks don't place that TRaSH or Dictionarry rank, each with
    the rank this tool suggests (arrtool.unplaced_suggestions). It is on the Ladder (lib: the library it shows): each
    has a Stage button (the usual /changes/move, for every library, back=ladder). Groups grabbed lately come first; the rest (never grabbed, or a name that looks like a word) fold below, with no Stage button: their
    What if link is still there. A group already staged says so instead. q: the ladder's own search, applied here too
    (a group name). '' when there is nothing to suggest."""
    if not rows:
        return ""
    low = str(q or "").strip()[:60].lower()
    total = len(rows)
    if low:
        rows = [r for r in rows if low in str(r.get("group") or "").lower()]
        if not rows:
            return (f"<section id=suggested-ranks><h2>Suggested ranks <span class=mut>({total})</span></h2><p class=mut>"
                    f"No suggested group matches “{_e(q.strip()[:60])}”.</p></section>")
    main = [r for r in rows if _int(r.get("grabs")) > 0 and not noise_group(r.get("group"))]
    rest = [r for r in rows if r not in main]
    shown = main if show_all else main[:SUGGEST_SHOWN]
    out = ["<section id=suggested-ranks><h2>Suggested ranks <span class=mut>"
           f"({f'{len(rows)} of {total}' if low else len(rows)})</span></h2>", help_list(
               ["Release groups none of your ranks or lists place, that TRaSH's or Dictionarry's lists rank. Groups "
                "you grabbed lately are listed first, with a Stage button. TRaSH is asked first, Dictionarry is the "
                "second opinion.",
                Html("Stage puts the move in the Staged list (every library). Plan, read and Apply it on "
                     "<a href='/changes'>Changes</a>. Or leave a group unranked: that is fine, a group nothing ranks "
                     "scores 0.")],
               more=["Only x264 Tier 1 to 3 and LQ, blocked (never grabbed) are suggested: the guides' x265 lists "
                     "don't follow this ladder's order, so an x265 rank is always your call (What if shows what a "
                     "move would do).",
                     "Groups you never grabbed, and names that look like ordinary words (all small letters, or two "
                     "characters or fewer), are folded at the end with no Stage button: open one on What if to place "
                     "it."])]

    def table(rs, stage):
        t = ["<table><tr><th>group</th><th>suggested</th><th>why</th>" +
             ("<th class=act><span class=sr>Actions</span></th>" if stage else "") + "</tr>"]
        for r in rs:
            why = []
            if r.get("grabs"):
                why.append(plural(_int(r["grabs"]), "grab") + " lately")
            else:
                why.append("never grabbed")
            if r.get("second"):
                why.append(str(r["second"]))
            if not stage:
                act = ""
                if r.get("staged"):
                    why.append(f"staged: {staged_rank_words(r['staged'])}")
            elif r.get("staged"):
                # a pill that says itself what it is (a phone card has no column label for it); one staged look
                # everywhere, To fix's green one with its dot (review 3, B9)
                act = f"<td class=act><span class='pill p-ok'>Staged: {_e(staged_rank_words(r['staged']))}</span></td>"
            else:
                # review 4 (B10): the button names what it stages, as the green "Staged: x264 Tier 2" pill does
                lbl = LQ_STAGE if r["tier"] == "lq" else f"Stage: {tier_word(r['tier'])}"
                act = "<td class=act>" + post_form(
                    "/changes/move", {"group": r["group"], "tier": r["tier"], "back": LADDER_BACK, "lib": lib},
                    lbl, "small", aria=f"Stage {r['group']} as {arrtool.SUGGEST_LABELS.get(r['tier'], r['tier'])}") + "</td>"
            t.append(f"<tr><td><a href='{_e(page_url('/what-if', group=r['group']))}'>{_e(r['group'])}</a></td>"
                     # the column says Suggested: the cell is the rank and its source alone
                     f"<td>{_e(suggested_rank_words(r['tier'], r['source']))}</td>"
                     f"<td class=mut>{_e(' · '.join(why)) or '-'}</td>{act}</tr>")
        return "".join(t) + "</table>"
    if shown:
        out.append(table(shown, True))
    else:
        out.append("<p class='mut emptyl'>None of these groups was grabbed lately: nothing here needs you.</p>")
    if len(main) > len(shown):
        out.append(f"<p class=mut><a href='{_e(page_url(LADDER_PATH, lib=lib or None, tab='groups', sug='all', q=low or None))}#suggested-ranks'>"
                   f"Show all {len(main)}</a></p>")
    if rest:
        out.append(f"<details class=hfold><summary>{plural(len(rest), 'more group')}: never grabbed, or a name that "
                   "looks like a word (no Stage button)</summary>" + table(rest[:300], False) +
                   (f"<p class=mut>The first 300 of {len(rest)}.</p>" if len(rest) > 300 else "") + "</details>")
    return "".join(out) + "</section>"


X264_LIST_KIND = (("web", " (WEB)"), ("scene", " (scene)"), ("asian", " (Asian)"))


def x264_list_words(k):
    """an x264 group list's id in words, never the id: 'br1' -> 'x264 Tier 1', 'sonarr_web2' -> 'x264 Tier 2 (WEB)',
    'extra_t3' -> 'x264 Tier 3', 'demoted' -> 'x264, no rank (demoted)'"""
    k = str(k)
    if k == "demoted":
        return "x264, no rank (demoted)"
    if k == "no_trusted265_extra":
        return "not trusted for x265"
    build = tiers_data().get("x264_tier_build") or {}
    n = next((t[-1:] for app in ("radarr", "sonarr") for t, lsts in sorted((build.get(app) or {}).items())
              if isinstance(lsts, list) and k in lsts), None)
    if n is None:
        m = re.search(r"([123])\Z", k)
        n = m.group(1) if m else None
    kind = next((w for key, w in X264_LIST_KIND if key in k), "")
    return f"x264 Tier {n}{kind}" if n else "an x264 list"


def rank_pos_words(pos):
    """where the tier data lists a group (arrtool.group_position), in words: 'x265 QxR', 'x264 Tier 1', 'low
    quality', 'no rank'"""
    words = []
    for p_ in pos or []:
        p_ = str(p_)
        if p_.startswith("x264 list "):
            words.append(x264_list_words(p_[len("x264 list "):]))
        elif p_ in ("lq_groups", "lq_soft"):
            words.append(LQ_POS_WORDS[p_])
        else:
            words.append(tier_word(p_))
    return ", ".join(words) or "no rank"


def rank_named_note(r, dflt=""):
    """a TRaSH or Dictionarry row's note with the rank named (A13): "…; your tiers rank it" says which rank ("…; your
    tiers rank it x264 Tier 2")"""
    note = str(r.get("note") or dflt) if isinstance(r, dict) else str(dflt)
    ours = _strs(r.get("ours")) if isinstance(r, dict) else []
    if ours and note.endswith("you list it as LQ"):       # 1.1.3: the one of the two LQ lists it is in
        note = note[:-len("you list it as LQ")] + "yours: " + rank_pos_words(rank_in_effect(ours))
    if ours and note.endswith("your tiers rank it"):
        note += " " + ", ".join(dict.fromkeys(rank_pos_words([x]) for x in ours))
    return note


def conversion_note_html(cv):
    """what the conversion of the old full copy keeps: the copy's version against this one, and the differences no
    single move makes (this version's rank applies to those)"""
    if cv.get("error"):
        return f"<p class=warn>The old copy can't be read for the conversion: {_e(cv['error'])}</p>"
    out = []
    if cv.get("copy_version") == cv.get("shipped_version"):
        out.append(f"<p class=mut>Your copy is from this version's rank data ({_e(cv.get('copy_version'))}): every "
                   "difference is one of your moves.</p>")
    else:
        out.append(f"<p class=mut>Your copy is rank data {_e(cv.get('copy_version'))}. This version ships "
                   f"{_e(cv.get('shipped_version'))}. A difference can also be a rank an older version shipped, not a "
                   "move of yours: remove those lines before you Apply, and this version's rank applies.</p>")
    other = cv.get("other") or []
    if other:
        n = cv.get("other_count") or len(other)
        out.append(f"<p>{plural(n, 'difference')} no single move makes (a group in a WEB or scene list): this "
                   "version's rank applies to these after the conversion. Stage a move for any you want to keep "
                   "otherwise.</p><table><tr><th>group</th><th>your copy</th><th>this version</th></tr>" + "".join(
                       f"<tr><td>{_e(o[0])}</td><td>{_e(rank_pos_words(o[1]))}</td><td>{_e(rank_pos_words(o[2]))}"
                       "</td></tr>" for o in other[:CONVERT_OTHER_MAX] if isinstance(o, list) and len(o) == 3) +
                   "</table>")
    return "".join(out)


def conversion_html(cv):
    """Changes: the old full copy of the tier data in /config, with a link to the Ladder, where its conversion is
    staged (1.1.2, the owner's decision of 2026-12-21: the Ladder is the only place a rank change is staged), or what
    the staged one does"""
    if not cv:
        return ""
    if cv.get("staged"):
        return ("<section id=convert><h2>Converting your old tiers copy <span class='pill p-run'>Staged</span></h2>"
                "<p>The conversion is staged: "
                f"{plural(cv.get('from_copy') or 0, 'rank move')} from <code>/config/tiers.json</code> are in step 1, "
                "each marked <i>from your old tiers copy</i>, and the ranks they change show <b>Staged</b> on the "
                "<a href='/ladder#convert'>Ladder</a> until you Apply. Remove a line to give that group this version's "
                "rank. On Apply only your moves are saved, in <code>/config/rank-moves.json</code>, and the old copy is kept in "
                "state/config-backups and no longer read. Until then it is still the rank data in use.</p>"
                + conversion_note_html(cv) + "</section>")
    return ("<section id=convert class=warn><h2>Your rank moves are in an old full copy</h2><p><code>/config/tiers.json"
            "</code> replaces this version's rank data whole, so tier, regex and score fixes in newer versions don't "
            f"reach you. Converting keeps only your moves ({plural(cv.get('moves') or 0, 'group')}) in "
            "<code>/config/rank-moves.json</code>, on top of this tool's ranks. It is staged like any change: you "
            "read each move in step 1, Run plan, then Apply. Nothing is dropped: the copy stays in use until you Apply, "
            "then it is kept in state/config-backups.</p>" + conversion_note_html(cv)
            + "<div class=pline><a class=btn href='/ladder#convert'>Stage the conversion on the Ladder →</a>"
            "</div></section>")


def ranks_in_use_html(source, diff, upstream=None, moves=None, conversion=None, lib=None, staged=0, back=()):
    """on the Ladder's Groups tab: which release-group ranks are in use (this version's, with the owner's rank moves
    on top, or an old full copy in /config), each move with this version's rank (and a note when that rank changed
    since the move), and where an old copy differs, with the commands to make it the repo's. lib: the
    Ladder's library: each move's Stage (back to this version's rank, /changes/move back=ladder) returns to it.
    staged: the group moves waiting for Apply (PIC-20). back: the (group, library or "") already staged to go back:
    said on the row, with no button that would stage it again (1.1.8)"""
    # the heading says "in use" once
    src = {"image": "the ones that came with this version (no rank moves saved" + (f", {staged} staged)" if staged else ")"),
           "moves": "the ones that came with this version, with your rank moves on top (/config/rank-moves.json"
                    + (f", {staged} more staged)" if staged else ")"),
           "copy in /config": "your old full copy in /config (tiers.json)"}.get(source, source)
    out = [f"<section id=ranks-in-use><h2>Ranks in use</h2><p><b>{_e(sentence(src))}</b>.</p>"]
    mv = moves or {}
    if mv.get("error"):
        out.append(f"<p class=warn>/config/rank-moves.json can't be read: {_e(mv['error'])}. Every job refuses it "
                   "until it is fixed or removed.</p>")
    rows = mv.get("rows") or []
    per_lib = any(r.get("library") for r in rows)
    if rows and source != "copy in /config":
        # 1.0.8 (item 15): a move for one library only says which; it wins there over a move for every library
        out.append("<table><tr><th>group</th>" + ("<th>where</th>" if per_lib else "") +
                   "<th>your rank</th><th>this version's rank</th><th>note</th>"
                   "<th class=act><span class=sr>Actions</span></th></tr>")
        for r in rows:
            at = r.get("library")
            ina = r.get("inactive") if isinstance(r.get("inactive"), (list, tuple)) and len(r["inactive"]) == 2 \
                else None
            if ina and ina[0] in ("gone", "unmanaged"):
                # its library is gone or Read only: no Stage button (Changes would refuse a library that isn't
                # Managed); how to take it out, with the gates that exist
                note = (f"not active: {ina[1]}. Nothing uses it. To take it out, make {at} Managed again and press "
                        "Stage: every library's rank here, or put back a rank-moves copy from before the move with "
                        "Roll back… on Settings → General → Config backups")
                out.append(f"<tr><td>{_e(r['group'])}</td>" +
                           (f"<td>{_e(at + ' only')}</td>" if per_lib else "") +
                           f"<td>{_e(tier_word(r['to']))} (not active)</td>"
                           f"<td>{_e(rank_pos_words(r.get('shipped_now')))}</td><td class=mut>{_e(note)}</td>"
                           "<td class=act></td></tr>")
                continue
            if ina:
                note = (f"not active: {ina[1]}. Stage: every library's rank takes it out. Then move the group again "
                        "for this library if you want it there")
            elif r.get("unused"):
                # the move is left out when the moves are laid on (the group is on this version's rank): say why
                note = "not used: " + (str(r.get("why") or "") or "this version has no such rank") + \
                    (". The group stays on the rank every library uses" if at else ". The group stays on this "
                     "version's rank")
            elif r.get("changed"):
                note = (f"this version's rank changed since your move (it was {rank_pos_words(r.get('shipped_then'))}). "
                        "Your move still wins")
            else:
                note = ""
            gone = (str(r["group"]).lower(), at or "") in back
            if gone:
                note = "going back: it waits for plan and Apply on Changes" + (f" ({note})" if note else "")
            lbl_ = "Stage: every library's rank" if at else "Stage: this version's rank"
            aria_ = (f"Stage {r['group']} in {at} back to the rank every library uses" if at else
                     f"Stage {r['group']} back to this version's rank")
            act = "" if gone else post_form("/changes/move", dict({"group": r["group"], "tier": arrtool.RANK_SHIPPED},
                                                  **({"library": at} if at else {}), back=LADDER_BACK, lib=lib),
                            lbl_, "small", aria=aria_)
            out.append(f"<tr><td>{_e(r['group'])}</td>" +
                       (f"<td>{_e(at + ' only' if at else 'every library')}</td>" if per_lib else "") +
                       f"<td>{_e(tier_word(r['to']))}"
                       f"{' (not used)' if r.get('unused') else ''}</td>"
                       f"<td>{_e(rank_pos_words(r.get('shipped_now')))}</td><td class=mut>{_e(note)}</td>"
                       f"<td class=act>{act}</td></tr>")
        out.append("</table><p class=mut>Only your moves are saved. Every other group follows this tool's ranks, "
                   "so rank fixes in a new version still reach you. A move is staged on the Ladder and goes through "
                   "Changes like any change." +
                   (" A move for one library only is laid on after the moves for every library, so it wins in that "
                    "library. Every other library keeps its ranks." if per_lib else "") + "</p>")
    if source == "copy in /config":
        cv = conversion or {}
        out.append("<p class=warn>This copy replaces this version's rank data whole: tier, regex and score fixes in "
                   "newer versions don't reach you. " + (
                       "Its conversion is staged on <a href='/changes#convert'>Changes</a>." if cv.get("staged") else
                       "Convert it on the <a href='/ladder#convert'>Ladder</a> to keep only your moves.") + "</p>")
    if diff:
        out.append("<table><tr><th>group</th><th>image</th><th>your copy</th></tr>")
        for d in diff:
            out.append(f"<tr><td>{_e(d['group'])}</td><td>{_e(', '.join(d['image']) or '-')}</td>"
                       f"<td>{_e(', '.join(d['copy']) or '-')}</td></tr>")
        out.append("</table><p>To make your copy the repo's tiers, in your clone of the repo:</p>")
        out.append(cmd_block("\n".join(upstream or [])))
    elif diff == []:
        out.append("<p class=mut>Your copy matches the image's tiers.</p>")
    out.append("</section>")
    return "".join(out)


def ladder_other_variants(d, others, notes):
    """the variant copies a library doesn't use, folded under the ladder: what each would change, and the ranks it
    scores differently from Standard"""
    if not others:
        return ""
    rows = [r for r in d.get("rows") or [] if isinstance(r, dict)]
    # ranks-3: a copy one of the library's scored profiles is by name ("1080p · Lossless") has its own column above
    # (tier_ladder's own), so these are the copies neither Per-title copies nor any profile here uses
    out = [f"<details class=hfold><summary>Styles off in {_e(d.get('library') or 'this library')}: "
           f"{_e(', '.join(others))}</summary><p class=mut>These styles are off in this library, and no "
           "profile it scores is a copy for one of them. Turn one on under Styles on "
           "<a class=nw href='/settings?tab=libraries'>Settings → Libraries</a>.</p><ul class=mut>"]
    for v in others:
        diff = [r for r in rows if (r.get("scores") or {}).get(v) != (r.get("scores") or {}).get("Standard")]
        # format names hold commas ("x265 Tier 8 compact (Edge2020, Vyndros)"): "name: score", one a line
        lst = [f"{r.get('cf')}: {fmt_n((r.get('scores') or {}).get(v))}" for r in diff[:6]] + \
            ([f"and {len(diff) - 6} more"] if len(diff) > 6 else [])
        said = (f"{plural(len(diff), 'rank')} {'scores' if len(diff) == 1 else 'score'} differently:" if diff
                else "scores every rank as Standard.")
        bits = [x for x in (notes.get(v), said) if x]
        out.append(f"<li><b>{_e(v)}</b>: {_e('. '.join(bits))}"
                   + ("<ul class=alist>" + "".join(f"<li>{_e(x)}</li>" for x in lst) + "</ul>" if lst else "")
                   + "</li>")
    return "".join(out) + "</ul></details>"


def _yesno(v):
    return "yes" if v is True else "no" if v is False else "-"


def profile_tool_sets(lb, p):
    """what Apply itself sets on one live quality profile of a library, besides the settings the config names (the
    same rules as arrtool's plan: scored_profiles, profile_target and plan_turns_upgrades_on) -> {"scored": bool,
    "upgrades": bool, "language": bool}: scores in a profile the library scores (named in score_profiles, a Keep /
    Efficient / Lossless copy of a named one, or already carrying a format score); Upgrades Allowed on in the score_profiles ones, never in a Keep copy nor where
    quality_profiles sets upgrade_allowed; the language set to Any in a scored one when Managed's language setting is
    on"""
    name = str((p or {}).get("name") or "")
    sp = lb.get("score_profiles") or []
    base = arrtool.base_of(name)
    # scored as arrtool's plan says it (arrtool.scored_by_name): named in score_profiles, a copy of a named one, or
    # already carrying a format score ("scored": the number of formats with a score, from the Apps check's read)
    # (1.1.3: never a 4K profile the library doesn't name: arrtool.left_out_4k)
    scored = bool(name) and lb.get("mode") == "tiered" and (arrtool.scored_by_name(name, sp)
                                                            or _int(p.get("scored")) > 0) and \
        not arrtool.left_out_4k({"mode": "tiered", "score_profiles": sp}, p)
    qp = (lb.get("want") or {}).get("quality_profiles")
    own = (qp.get(base) or {}) if isinstance(qp, dict) and isinstance(qp.get(base), dict) else {}
    upgrades = scored and base in sp and arrtool.variant_of(name) != "Keep" and "upgrade_allowed" not in own
    # a profile with a language (Radarr's; Sonarr's reads as ""): the only kind the plan sets to Any
    language = scored and bool(lb.get("lang_any")) and bool(p.get("language"))
    return {"scored": scored, "upgrades": upgrades, "language": language}


def profile_tool_changes(lb):
    """the settings the next Apply changes on its own in this library's scored profiles (Upgrades Allowed off → on,
    a language → Any) -> [(profile name, field words, now, after)]"""
    out = []
    for p in (lb.get("live") or {}).get("quality") or []:
        if not isinstance(p, dict):
            continue
        t = profile_tool_sets(lb, p)
        if t["upgrades"] and p.get("upgrades") is False:
            out.append((str(p.get("name")), "Upgrades", "no", "yes"))
        if t["language"] and str(p.get("language")) != "Any":
            out.append((str(p.get("name")), "Language", str(p.get("language")), "Any"))
        # review 6 (F1-1): the score thresholds Apply sets in a scored profile (an Efficient copy's cutoff is its
        # own), the same numbers as Organize's "after Apply" cutoff line
        for v, live_k, words in profile_threshold_changes(lb, p):
            out.append((str(p.get("name")), words, fmt_n(p.get(live_k)), fmt_n(v)))
    return out


def profile_threshold_changes(lb, p):
    """review 6 (F1-1): the score thresholds the next Apply changes in one live quality profile of a library ->
    [(the value Apply sets, the Apps check's key, the page's words)]: only in a scored profile, only where the Apps
    check read a whole number that differs"""
    if not profile_tool_sets(lb, p)["scored"] or not isinstance(lb.get("thresholds"), dict):
        return []
    want = profile_apply_thresholds(lb.get("thresholds"), lb.get("variants"), str(p.get("name") or ""))
    out = []
    for arr_k, live_k, words in APPLY_THRESHOLDS:
        v, now = want.get(arr_k), p.get(live_k)
        if isinstance(v, int) and not isinstance(v, bool) and isinstance(now, int) and not isinstance(now, bool) \
                and v != now:
            out.append((v, live_k, words))
    return out


def profile_lang_words(lb, p):
    """a quality profile's language as Profiles shows it: what it is now, and what Apply does to it"""
    now = str(p.get("language"))
    if not profile_tool_sets(lb, p)["language"]:
        return now
    return now + (" (Apply keeps it Any)" if now == "Any" else " → Any on Apply")


def tool_sets_cell(lb, p):
    """Profiles' Set by Optimizearr column for one quality profile: what Apply sets there itself, and the config's
    own settings (linked to Settings Optimizearr sets, below); a dash when it leaves the profile as it is"""
    t = profile_tool_sets(lb, p)
    bits = ["scores"] if t["scored"] else []
    # H8: a setting the profile already has is said as such, not as something Apply is about to change (the
    # heading's count leaves it out too)
    already = []
    if t["upgrades"]:
        (already.append("upgrades already on") if p.get("upgrades") is True else bits.append("upgrades"))
    if t["language"]:
        (already.append("language already Any") if str(p.get("language")) == "Any" else bits.append("language"))
    words = (" and ".join(bits) if len(bits) < 3 else ", ".join(bits[:-1]) + " and " + bits[-1]) if bits else ""
    keep = t["scored"] and arrtool.variant_of(str(p.get("name") or "")) == "Keep"
    if keep:
        # review 6 (F1-9): the demo's Keep copies show it; joined with a comma, never "; " (one-fact rule)
        already.append("upgrades stay off")
    w = qp_want_text(lb.get("want") or {}, p.get("name") or "")
    # review 3 (B2): "on Apply" stays together, never a lone "Apply" on its own line
    out = (f"<span title='Optimizearr sets these in this profile on every Apply'>{_e(words)} <span class=nw>on Apply</span>"
           f"{' (' + _e(', '.join(already)) + ')' if already else ''}</span>" if words else "")
    if w:
        # review 4 (B7): "your settings ↓" follows "on Apply" on its line (two lines in the column, not three)
        # review 5 (C7): "scores and language on Apply (your settings ↓)", not a colon and a dot
        cell = managed_cell(lb["instance"], w)
        out += ((" <span class=mut aria-hidden=true>·</span> " + cell) if already else f" ({cell})") if out else cell
    return out or "<span class=mut title='Optimizearr leaves this profile as it is'>–</span>"


def qp_want_text(want, name):
    """what instances.json asks of one live quality profile (its base's entry), or '' """
    qp = (want or {}).get("quality_profiles") or {}
    sp = qp.get(arrtool.base_of(name)) if isinstance(qp, dict) and isinstance(name, str) else None
    if not isinstance(sp, dict):
        return ""
    bits = []
    for k, v in sp.items():
        if str(k).startswith("_"):
            continue
        if k == "qualities" and isinstance(v, list):
            v = ", ".join(x if isinstance(x, str) else f"{x.get('name')} ({'+'.join(_strs(x.get('qualities')))})"
                          for x in v if isinstance(x, (str, dict)))
        bits.append(f"{profile_field_words(k)}: {v if not isinstance(v, bool) else _yesno(v)}")
    return ("(follows its base) " if arrtool.variant_of(str(name or "")) else "") + "; ".join(bits)


def dp_want(want, tags):
    for e in (want or {}).get("delay_profiles") or []:
        if isinstance(e, dict) and sorted(str(t).lower() for t in e.get("tags") or []) == \
                sorted(str(t).lower() for t in tags or []):
            return e
    return None


def _sel(name, opts, label):
    return (f"<select name={name} aria-label='{_e(label)}'>" +
            "".join(f"<option value='{_e(v)}'>{_e(t)}</option>" for v, t in opts) + "</select>")


ONOFF = (("", "leave as it is"), ("on", "on"), ("off", "off"))


def profile_stage_note(stop=True, lead=True):
    """the help above Profiles' staging forms; stop: say what Stop managing does (only when some form offers it).
    lead: the line that names the forms (left out inside a library's own Stage a profile setting fold, review 2)"""
    return help_list(
        ["Each form changes one setting in your config. Blank fields are left as they are.",
         "Stop managing hands the setting back to Radarr/Sonarr, which keeps it as it is." if stop else "",
         Html("Nothing reaches Radarr/Sonarr until you Apply on <a href='/changes'>Changes</a>: plan, check, Apply.")],
        lead=Html("<b>Stage a profile setting</b> under each library:") if lead else None)


PROFILE_STAGE_NOTE = profile_stage_note()


def profile_manages(lb, key):
    """does this library's config (or the staged, pending one) manage some of this kind (quality_profiles,
    delay_profiles, release_profiles, quality_sizes)? Only then does its form offer stop managing it"""
    return bool((lb.get("want") or {}).get(key) or (lb.get("staged") or {}).get(key))


def _fl(label, ctl, ex="", wide=False, row=False):
    """one labeled field of a staging form: the words above the control, an example under it. wide: two of the
    form's columns (a text box); row: the form's whole width (a line of words, or a field the next ones follow)"""
    return (f"<label class='fl{' wide' if wide else ''}{' row' if row else ''}'>{_e(label)}{ctl}"
            + (f"<span class='mut ex'>{ex}</span>" if ex else "") + "</label>")


def _fsel(name, opts):
    return (f"<select name={name}>" + "".join(f"<option value='{_e(v)}'>{_e(t)}</option>" for v, t in opts) +
            "</select>")


LEAVE = (("", "leave as it is"), ("on", "on"), ("off", "off"))


def lang_form_words(lb):
    """the stage form's Language, for a Managed library whose language setting is on: what each scored profile has now
    and what Apply sets, one profile a line; every other profile is left as it is. HTML, every value escaped"""
    rows = [p for p in (lb.get("live") or {}).get("quality") or [] if isinstance(p, dict)
            and profile_tool_sets(lb, p)["language"]]
    if not rows:
        return _e("Set by Optimizearr to Any in the scored profiles on Apply (the language formats decide). This "
                  "library has no scored profile with a language, so every profile is left as it is.")
    # r6 checks: one profile a line (joined into one sentence they ran to five lines on a phone)
    now = "".join(f"<span class=lnl>{_e(p.get('name'))}: " + ("Any already" if str(p.get("language")) == "Any" else
                                                              f"{_e(p.get('language'))} now, Apply sets Any") + "</span>"
                  for p in rows)
    return Html(f"{now}<span class=lnl>Set by Optimizearr in the scored profiles (the language formats decide). Other "
                "profiles are left as they are.</span>")


SUGGEST_SIZE_QUALITY = "Bluray-1080p"


# E31: what the quality profile table's columns mean, in plain words with their unit (the arr's own names in Help)
PROFILE_COLUMNS_HELP = ("<details class=hmore><summary>What these columns mean</summary>" + help_list([
    "Quality cutoff: the quality at which Radarr/Sonarr stops upgrading a title for a better quality.",
    "Upgrades: whether Radarr/Sonarr upgrades files in this profile at all. With it off, the upgrade search skips them.",
    "Min score, in points: a release that scores less is never grabbed.",
    "Upgrade until score, in points: once a file scores this much, Radarr/Sonarr stops upgrading it.",
    "Min upgrade step, in points: a new release must score at least this many points more than the file.",
]) + "</details>")


def suggested_preferred():
    """1.1.0 (backlog 22A): the suggested Bluray-1080p preferred size in MB per minute (data/tiers.json
    suggested_quality_sizes), or None when the data has none"""
    v = ((tiers_data().get("suggested_quality_sizes") or {}).get(SUGGEST_SIZE_QUALITY) or {}).get("preferred")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def config_sets_preferred(*cfgs):
    """does any of these config blocks (an instance, its want or staged profile keys) set Bluray-1080p's preferred
    size? Then the suggestion is never offered over it"""
    for c in cfgs:
        qs = (c or {}).get("quality_sizes") if isinstance(c, dict) else None
        w = qs.get(SUGGEST_SIZE_QUALITY) if isinstance(qs, dict) else None
        if isinstance(w, dict) and "preferred" in w:
            return True
    return False


def suggest_size_html(lb):
    """the Profiles page's suggestion beside the quality sizes of a Managed Radarr or Sonarr library: Bluray-1080p
    preferred 95 MB per minute, staged by the owner from the filled-in form (a link, never a write). '' on a
    protected or non-Managed library, or when the config (or what is staged) already sets that preferred size; and on one
    with Smallest files on (1.3.0): there the size is no tie to break toward a bigger file"""
    v = suggested_preferred()
    if v is None or lb.get("small_files") or lb.get("protected") or lb.get("mode") != "tiered" or lb.get("app") not in ("radarr", "sonarr") \
            or config_sets_preferred(lb.get("want"), lb.get("staged")):
        return ""
    n = str(lb.get("instance"))
    href = page_url("/profiles", suggest_size=n) + "#qs-" + n
    # one size unit a line (E31): the rate in the arr's own unit, then what it comes to in GB, as Storage says sizes
    return ("<div><p><b>Suggested:</b> Bluray-1080p preferred size "
            f"{v:g} MB per minute.</p>"
            f"<p class=mut>That is about {v * 120 / 1000:.0f} GB for a 2-hour movie, {v * 45 / 1000:.1f} GB for a "
            "45-minute episode.</p>"
            "<p class=mut>It only breaks a tie between two releases that score the same, toward the middle of the "
            "usual size range for an x264 Bluray. No score and no upgrade changes.</p>"
            f"<p><a href='{_e(href)}'>Fill in the form below</a> <span class=mut>(you press Stage. Nothing is set "
            "for you.)</span></p></div>")


# 1.1.2 (owner decision 3): a score threshold's field takes a whole number, an optional minus first (the server checks
# the range again: THRESHOLD_RANGE)
THRESHOLD_PATTERN = "-?[0-9,]{1,8}"


def _threshold_inputs(prefix=""):
    """the three fields of a score thresholds form, each labeled, blank (a blank field is left as it is)"""
    return "".join(_fl(words, f"<input name={fld} maxlength=8 pattern='{THRESHOLD_PATTERN}'"
                       f" aria-label='{_e(prefix + words)}'>")
                   for _k, fld, words in THRESHOLD_FIELDS)


def threshold_live_html(lb, key):
    """what Radarr/Sonarr has now for one score threshold (the Apps check's key) in the profiles this library scores:
    '3,700' when they agree, else each value with its profiles, one a line ('3,700 in “1080p”', '2,200 in “1080p ·
    Efficient”'); '-' when none was read. HTML, every value escaped"""
    by = collections.OrderedDict()
    for p in (lb.get("live") or {}).get("quality") or []:
        if not isinstance(p, dict):
            continue
        scored = profile_tool_sets(lb, p)["scored"] if lb.get("mode") == "tiered" else _int(p.get("scored")) > 0
        v = p.get(key)
        if scored and isinstance(v, int) and not isinstance(v, bool):
            by.setdefault(v, []).append(str(p.get("name")))
    if not by:
        return "-"
    if len(by) == 1:
        return _e(fmt_n(next(iter(by))))
    return "".join(f"<div><span class=nw>{_e(fmt_n(v))}</span> <span class=mut>in "
                   f"{_e(quoted_names(ns, 3)).replace(' · ', '&nbsp;·&nbsp;')}</span></div>" for v, ns in by.items())


def threshold_stage_form(lb, flash=""):
    """1.1.2 (owner decision 3): one library's score thresholds on Profiles: for each of the minimum, the
    upgrade-until score and the upgrade step, what Radarr/Sonarr has now in the profiles it scores, what the config
    asks for (or the default), what is staged, and a field to stage a new value (a plain form: Stage writes only the
    pending instances.json; plan and Apply on Changes). '' for a protected library or one whose thresholds this tool
    never sets (th_default None)"""
    dflt = lb.get("th_default")
    if lb.get("protected") or not isinstance(dflt, dict):
        return ""
    n = str(lb.get("instance"))
    cfg = lb.get("th_config") or {}
    st = lb.get("th_staged")
    rows = []
    for k, fld, words in THRESHOLD_FIELDS:
        live_k = next((lk for ak, lk, _w in APPLY_THRESHOLDS if ak == k), fld)
        conf = (fmt_n(cfg[k]) if k in cfg else
                f"default {fmt_n(dflt[k])}" if k in dflt else "Radarr/Sonarr's own")
        stg = "<span class=mut>–</span>"
        if st is not None and ((k in st) != (k in cfg) or st.get(k, dflt.get(k)) != cfg.get(k, dflt.get(k))):
            v = st.get(k, dflt.get(k))
            w = fmt_n(v) if k in st else f"default {fmt_n(v)}" if v is not None else "Radarr/Sonarr's own"
            stg = f"<span class='pill p-run'>staged: {_e(w)}</span>"
        rows.append(f"<tr><td>{_e(words)}</td><td>{threshold_live_html(lb, live_k)}</td>"
                    f"<td class=num>{_e(conf)}</td><td>{stg}</td></tr>")
    # a div, never a section: the library's card is the section (its end is the card's end). ranks-15 (1.1.2): this
    # block only reads; the one form that stages them is the Ladder's, in its card When upgrades stop (the same
    # /changes/profile route, back to the Ladder)
    return (f"<div id='lib-{_e(n)}-th' class=pfth><h3>Score thresholds</h3>{flash}"
            "<p class=mut>One setting for every profile this library scores: Apply sets it in each of them. Each "
            "style keeps its own: Efficient and your own styles have an upgrade until score of their own, and Keep never upgrades.</p>"
            "<table class=pft><tr><th>Setting</th><th>Radarr/Sonarr now</th><th class=num>Your config</th>"
            "<th>Staged</th></tr>" + "".join(rows) + "</table>"
            f"<p class=pthl><a href='{_e(threshold_ladder_href(n))}'>Change them on the Ladder →</a> "
            "<span class=mut>(beside where upgrades stop: staged there, then plan and Apply on "
            "<a href='/changes'>Changes</a>)</span></p></div>")


def threshold_quick_form(lib, can_reset=False):
    """1.1.2 (owner decision 3): the one place score thresholds are staged (ranks-15: Profiles only reads them), under
    Change these scores in the Ladder's card When upgrades stop: three blank fields and Stage (back to the Ladder); can_reset (the config or a staged
    change sets them): a "back to the defaults" tick too. The current, config and staged values are on Profiles"""
    n = str(lib or "")
    if not n:
        return ""
    tick = ("<label class=tick><input type=checkbox name=remove value=1> back to the defaults</label>"
            if can_reset else "")
    return ("<form class='frow pstage lthq' method=post action='/changes/profile'>"
            f"<input type=hidden name=instance value='{_e(n)}'><input type=hidden name=section value=thresholds>"
            "<input type=hidden name=back value=ladder><span class=ctl>" + _threshold_inputs(n + ": ") + tick +
            "</span><button aria-label='Stage these score thresholds'>Stage</button></form>"
            "<p class=mut>One setting for every profile it scores. Whole numbers. Blank fields are left as they are. "
            "The minimum can't be over the until score, and the step is at least 1. "
            f"<a href='{_e(page_url('/profiles', lib=n))}#lib-{_e(n)}-th'>Now, config and staged on Profiles</a></p>")


def profile_merges(c):
    """the merges a library's plan makes in its quality profiles before it looks for a cutoff (arrtool's Builder reads
    the same two settings; only a Managed library has them)"""
    on = isinstance(c, dict) and c.get("mode") == "tiered"
    return {"merge": bool(on and c.get("merge_qualities", True)), "merge_remux": bool(on and c.get("remux") == "replace")}


def profile_tops(p, R=None):
    """1.1.3 (RANKS-3): (the qualities and groups one live quality profile allows, highest first, its cutoff's name) as
    they are when the plan checks a cutoff: the profile the Apps check read, with the plan's own merges (R:
    profile_merges) done by arrtool's own code. ([], None) when none were read"""
    items, n = [], 0
    for e in _live_allowed(p if isinstance(p, dict) else {}):
        n += 1
        if isinstance(e, dict):
            items.append({"id": 100000 + n, "name": str(e["name"]), "allowed": True,
                          "items": [{"quality": {"id": n * 100 + i, "name": str(q)}, "items": [], "allowed": True}
                                    for i, q in enumerate(e["qualities"] or [])]})
        else:
            items.append({"quality": {"id": n * 100, "name": str(e)}, "items": [], "allowed": True})
    cut = str((p or {}).get("cutoff") or "")
    prof = {"name": str((p or {}).get("name") or ""), "formatItems": [], "items": items[::-1], "cutoff": next(
        (it["id"] if it.get("items") else it["quality"]["id"] for it in items if arrtool._qname(it) == cut), None)}
    if R and any(R.values()) and items:
        try:
            arrtool.apply_profile(prof, {}, {}, {}, R)
        except (arrtool.Abort, KeyError, TypeError, ValueError, AttributeError):
            pass                                   # an odd profile: as it was read
    return ([str(arrtool._qname(it)) for it in reversed(prof["items"]) if it.get("allowed")],
            arrtool.cutoff_name(prof) if prof["cutoff"] is not None else cut or None)


def _or_words(names):
    names = [str(x) for x in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def profile_cutoff_check(inst, name, entry, set_, lives, R=None, known=None):
    """1.1.3 (RANKS-3): would the plan stop on this quality profile entry's cutoff or qualities? -> (why, "") to refuse
    the stage in plain words, ("", note) when it can't be told yet, ("", "") when it holds. entry: the whole entry as
    it would be staged; set_: the fields this form set (nothing of them about the cutoff: nothing is checked); lives:
    the library's quality profiles as the last Apps check read them; known: every quality name it has, or None"""
    entry = entry if isinstance(entry, dict) else {}
    if not {"cutoff", "qualities"} & set(set_ or ()):
        return "", ""
    cut, qs = entry.get("cutoff"), entry.get("qualities")
    read = (" That is what the last Apps check read. If you changed it there since, press Check again on this page "
            "first. Nothing was staged.")
    mine = [p for p in lives or () if isinstance(p, dict) and isinstance(p.get("name"), str)
            and arrtool.base_of(p["name"]) == name]
    if qs:
        tops = [str(e.get("name")) if isinstance(e, dict) else str(e) for e in qs]
        bad = [q for e in qs for q in (e.get("qualities") or [] if isinstance(e, dict) else [e])
               if known is not None and q not in known]
        if bad:
            return f"{inst} has no quality called {_or_words(bad[:3])}.{read}", ""
        if cut:
            return ("" if cut in tops else f"{inst} would have no quality called {cut} in profile {name}: its allowed "
                    f"qualities in your config don't list it. Pick {_or_words(tops)}. Nothing was staged."), ""
        for p in mine:
            was = profile_tops(p)[1]
            if was and was not in tops:
                return (f"The cutoff of {p['name']} in {inst} is {was}, and your list of allowed qualities doesn't have "
                        f"it. Add {was} to the list, or set the cutoff to {_or_words(tops)}.{read}"), ""
        return "", ("" if mine else CUTOFF_NOT_CHECKED)
    if not cut:
        return "", ""
    seen = False
    for p in mine:
        tops = profile_tops(p, R)[0]
        seen = seen or bool(tops)
        if tops and cut not in tops:
            if cut in profile_tops(p)[0]:                 # there today, inside a group once the plan has run
                return (f"Apply puts {cut} into one group with others in profile {p['name']} of {inst}, so it can't be "
                        f"the cutoff by itself. Pick {_or_words(tops)}. Nothing was staged."), ""
            return f"{inst} has no quality called {cut} in profile {p['name']}. Pick {_or_words(tops)}.{read}", ""
    return "", ("" if seen else CUTOFF_NOT_CHECKED)


CUTOFF_NOT_CHECKED = ("The cutoff's name couldn't be checked: the Apps check hasn't read this profile's qualities. The "
                      "plan checks it.")
_PROFILE_CONF_RX = re.compile(r"^that change doesn't build: (?:config: )?instance (\S+) (?:quality|delay|release)_"
                              r"(?:profiles|sizes)(?: '([^']{1,120})'|\[\d+\])?: (.*)\Z", re.S)


def profile_refusal_words(text):
    """1.1.3 (RANKS-4): a profile stage's refusal without the config's own words in front: "sonarr, 1080p: …" """
    m = _PROFILE_CONF_RX.match(str(text))
    if not m:
        return str(text)
    return f"{m.group(1)}{', ' + m.group(2) if m.group(2) else ''}: {m.group(3).rstrip('.')}. Nothing was staged."


PROFILE_FORM_SECTIONS = ("quality", "sizes", "delay", "release")


def form_kept(h, vals):
    """a staging form's html with the values a refused press sent put back in its fields (RANKS-4): text boxes, lists
    and tick boxes, by name. The form is this file's own; every value is escaped"""
    for k, v in (vals or {}).items():
        if not re.match(r"^[a-z_]{1,30}\Z", str(k)) or k in ("instance", "section"):
            continue
        ev = _e(str(v))
        h = re.sub(rf"<input name={k}\b([^>]*?)(?: value='[^']*')?>", lambda m: f"<input name={k}{m.group(1)} value='{ev}'>", h)
        h = re.sub(rf"(<input type=checkbox name={k} value={re.escape(ev)})>", lambda m: m.group(1) + " checked>", h)
        h = re.sub(rf"(<textarea name={k}\b[^>]*>)[^<]*</textarea>", lambda m: m.group(1) + ev + "</textarea>", h)

        def pick(m):
            opt = f"<option value='{ev}'"
            return m.group(0).replace(" selected", "").replace(opt, opt + " selected", 1) if opt in m.group(0) \
                else m.group(0)
        h = re.sub(rf"<select name={k}\b.*?</select>", pick, h, flags=re.S)
    return h


def profile_forms(lb, prefill=False, kept=None, flash=""):
    """the three staging forms for one library (never a protected one): each stages one entry of quality_profiles,
    delay_profiles or release_profiles into the pending instances.json. Every field has its words above it.
    prefill: the quality size form starts filled in with the suggested Bluray-1080p preferred size (1.1.0, 22A).
    kept, flash (1.1.3, RANKS-4): a refused press: the fields it sent, back in the form they came from, and the
    refusal (html) right over that form, with the fold open"""
    n, app = lb["instance"], lb["app"]
    live = lb.get("live") or {}
    bases = sorted({arrtool.base_of(str(p["name"])) for p in live.get("quality") or []
                    if isinstance(p, dict) and p.get("name")})
    hid = f"<input type=hidden name=instance value='{_e(n)}'>"
    # the qualities and groups this library's profiles allow, offered as you type (a datalist: still free text)
    # 1.1.3 (RANKS-3): only names a cutoff can take now (a new group typed below can be one too, so it stays a text box)
    # (a profile whose qualities your config lists, staged or live, takes only the names in that list)
    mine = (lb.get("staged") or lb.get("want") or {}).get("quality_profiles")
    mine = mine if isinstance(mine, dict) else {}

    def tops_of(p):
        e = mine.get(arrtool.base_of(str(p.get("name") or "")))
        qs = e.get("qualities") if isinstance(e, dict) else None
        return [str(x.get("name")) if isinstance(x, dict) else str(x) for x in qs] if isinstance(qs, list) and qs else \
            profile_tops(p, lb.get("merges"))[0]
    tops = {q for p in live.get("quality") or [] if isinstance(p, dict) for q in tops_of(p)}
    qnames = sorted(tops or {str(r.get("quality")) for r in live.get("sizes") or []
                             if isinstance(r, dict) and r.get("quality")})
    dl_id = f"q-{re.sub(r'[^A-Za-z0-9_-]', '-', n)}"
    dl = (f"<datalist id='{_e(dl_id)}'>" + "".join(f"<option value='{_e(q)}'>" for q in qnames) + "</datalist>"
          if qnames else "")
    lst = f" list='{_e(dl_id)}'" if qnames else ""
    prof = (_fl("Base profile", _fsel("profile", [(b, b) for b in bases])) if bases else
            _fl("Base profile", "<input name=profile required maxlength=120>", "its name in Radarr/Sonarr, without "
                "· Keep / · Efficient"))

    def stop(key):
        # only where the config (or the staged one) manages something of that kind: with nothing there, nothing to stop
        return ("<label class=tick><input type=checkbox name=remove value=1> stop managing it</label>"
                if profile_manages(lb, key) else "")
    # review 2 (19): how staging works opens this fold (it was a second, nearly same-named fold at the page's top)
    kept = kept if isinstance(kept, dict) and kept.get("section") in PROFILE_FORM_SECTIONS else None
    out = [f"<details id='lib-{_e(n)}-form'{' open' if prefill or kept else ''}><summary>Stage a profile setting</summary>" + dl
           + profile_stage_note(any(profile_manages(lb, k) for k in ("quality_profiles", "delay_profiles",
                                                                     "release_profiles", "quality_sizes")), False)]
    out.append("<form class='frow pstage' method=post action='/changes/profile'><b>Quality profile</b>" + hid +
               "<input type=hidden name=section value=quality><span class=ctl>" + prof +
               _fl("Quality cutoff", f"<input name=cutoff maxlength=80{lst}>",
                   "one of: " + _e(", ".join(sorted(tops)[:8])) + (" …" if len(tops) > 8 else "") if tops else
                   "a quality or group name, e.g. Bluray-1080p")
               + _fl("Upgrades", _fsel("upgrade_allowed", (("", "leave as it is"), ("on", "upgrades on"),
                                                             ("off", "upgrades off"))),
                     "Left as it is, Apply turns them on in a Managed library's scored profiles. Off wins. "
                     "Keep copies stay off.")
               + ((_fl("Language", f"<span class='mut lnls'>{lang_form_words(lb)}</span>", row=True)
                   if lb.get("lang_any") else
                   _fl("Language", _fsel("language", (("", "leave as it is"), ("Any", "Any"),
                                                       ("Original", "Original"))))) if app == "radarr" else "") +
               _fl("Allowed qualities, highest first", "<textarea name=qualities rows=4 cols=40 maxlength=3000>"
                   "</textarea>", "one per line<br>a group as <code>Name: q1, q2</code>. Example:<br><code>"
                   "Bluray-1080p</code><br><code>WEB 1080p: WEBDL-1080p, WEBRip-1080p</code>", True)
               + stop("quality_profiles") + "</span><button aria-label='Stage this quality profile'>Stage</button>"
               "<span class=hint>Cutoff, upgrades, allowed qualities" + (" and language" if app == "radarr" and
                                                                          not lb.get("lang_any") else "")
               + " of a base profile. Its Efficient and Lossless copies follow it. A Keep copy's upgrades stay off. Blank "
               "fields are left as they are.</span></form>")
    out.append("<form class='frow pstage' method=post action='/changes/profile'><b>Delay profile</b>" + hid +
               "<input type=hidden name=section value=delay><span class=ctl>" +
               _fl("Tags", "<input name=tags maxlength=300>", "comma separated<br>blank: the default profile") +
               _fl("Preferred protocol", _fsel("preferred_protocol", (("", "leave as it is"), ("usenet", "Usenet"),
                                                                      ("torrent", "Torrent")))) +
               _fl("Usenet delay (minutes)", "<input name=usenet_delay inputmode=numeric maxlength=7>") +
               _fl("Torrent delay (minutes)", "<input name=torrent_delay inputmode=numeric maxlength=7>") +
               _fl("Use Usenet", _fsel("enable_usenet", LEAVE)) + _fl("Use torrents", _fsel("enable_torrent", LEAVE)) +
               _fl("Bypass if highest quality", _fsel("bypass_if_highest_quality", LEAVE)) +
               _fl("Bypass above a score", _fsel("bypass_if_above_score", LEAVE)) +
               _fl("Bypass score", "<input name=minimum_score maxlength=8>", "the score that "
                   "bypasses the delay") + stop("delay_profiles") + "</span><button aria-label='Stage this delay profile'>Stage</button>"
               "<span class=hint>Matched by its tags: if no delay profile has these tags, the plan creates one. "
               "Nothing is ever deleted.</span></form>")
    if app == "sonarr":
        out.append("<form class='frow pstage' method=post action='/changes/profile'><b>Release profile</b>" + hid +
                   "<input type=hidden name=section value=release><span class=ctl>" +
                   _fl("Name", "<input name=name required maxlength=120>") + _fl("Enabled", _fsel("enabled", ONOFF)) +
                   _fl("Must contain", "<textarea name=required rows=2 cols=30 maxlength=3000></textarea>",
                       "one term per line<br><code>/regex/</code> works") +
                   _fl("Must not contain", "<textarea name=ignored rows=2 cols=30 maxlength=3000></textarea>",
                       "one term per line") +
                   _fl("Indexer", "<input name=indexer maxlength=100>", "an indexer's name<br>any: every indexer") +
                   _fl("Tags", "<input name=tags maxlength=300>", "comma separated") + stop("release_profiles") +
                   "</span><button aria-label='Stage this release profile'>Stage</button><span class=hint>Matched by name. TRaSH: prefer custom formats. Use "
                   "a release profile only for a hard must or must-not term.</span></form>")
    out.append(quality_sizes_form(lb, hid, prefill))
    if kept:
        out = [flash + form_kept(x, kept) if f"name=section value={kept['section']}>" in x else x for x in out]
    out.append("</details>")
    return "".join(out)


def profile_differs(lb):
    """how many managed settings differ between the arr now and the config: the next Apply sets them"""
    return profile_compare(lb, count=True)


def _mbm(v):
    """MB per minute as the arr's UI shows it, with GB per hour beside it"""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "<span class=mut>no limit</span>" if v is None else "-"
    return f"{v:g} <span class=mut>({v * 60 / 1000:.1f} GB per hour)</span>"


def _qs_rows(rows, want):
    """one quality sizes table; the Your config column only when the config sets a size (said once above, never
    "not managed" on every row)"""
    cfg_col = isinstance(want, dict) and bool(want)
    out = ["<table><tr><th>quality</th><th class=num>Min (MB/min)</th><th class=num>Preferred (MB/min)</th><th class=num>Max (MB/min)</th>"
           + ("<th>Your config</th>" if cfg_col else "") + "</tr>"]
    for r in rows:
        if not isinstance(r, dict):
            continue
        w = want.get(r.get("quality")) if isinstance(want, dict) else None
        ws = "; ".join(f"{k} {'no limit' if v is None else v}" for k, v in w.items() if not str(k).startswith("_")) \
            if isinstance(w, dict) else ""
        out.append(f"<tr><td>{_e(r.get('quality'))}</td><td class=num>{_mbm(r.get('min'))}</td>"
                   f"<td class=num>{_mbm(r.get('preferred'))}</td><td class=num>{_mbm(r.get('max'))}</td>"
                   + (f"<td>{_e(ws) if ws else '<span class=mut>–</span>'}</td>" if cfg_col else "") + "</tr>")
    return "".join(out) + "</table>"


def quality_sizes_html(live, want):
    """the Profiles page's quality sizes (MB per minute, as the arr shows them): Radarr and Sonarr 4's quality
    definitions, or on Sonarr 5 each profile's (sizes live in the profiles there)"""
    qw = (want or {}).get("quality_sizes") or {}
    sizes = [r for r in live.get("sizes") or [] if isinstance(r, dict)]
    per = live.get("profile_sizes") if isinstance(live.get("profile_sizes"), dict) else {}
    if not sizes and not per:
        return ""
    # a long table: folded, its summary says how many and whether the config sets any (then it starts open)
    n_q = len(sizes) or max((len(v) for v in per.values() if isinstance(v, list)), default=0)
    out = [f"<details class='hmore flat qsizes'{' open' if qw else ''}><summary><h3>Quality sizes "
           f"<span class=mut>· {plural(n_q, 'quality', 'qualities')}, "
           f"{plural(len(qw), 'set by your config', 'set by your config') if qw else 'none managed'}</span></h3></summary>"
           "<p class=mut>Megabytes per minute of runtime, as Radarr/Sonarr's own size sliders show them (GB per hour "
           "beside). A release outside min and max is rejected. Preferred is the size Radarr/Sonarr aims for. "
           + ("A dash under Your config: your config doesn't set that quality's sizes." if qw else
              "Your config sets none of these sizes.") + "</p>"]
    if sizes:
        out.append(_qs_rows(sizes, qw))
    for pn, rows in sorted(per.items()):
        if isinstance(rows, list):
            out.append(f"<details><summary>Profile {_e(pn)} <span class=mut>(Sonarr 5 keeps sizes in each profile, so "
                       "a staged size goes into every profile)</span></summary>" + _qs_rows(rows, qw) + "</details>")
    return "".join(out) + "</details>"


def quality_sizes_form(lb, hid, prefill=False):
    """the staging form for one quality's sizes (quality_sizes in the pending instances.json). prefill (1.1.0, 22A):
    Bluray-1080p picked and the suggested preferred size typed in, for the owner to read and Stage; never on a library
    whose config already sets that preferred size"""
    live = lb.get("live") or {}
    names = [str(r.get("quality")) for r in live.get("sizes") or [] if isinstance(r, dict) and r.get("quality")]
    for rows in (live.get("profile_sizes") or {}).values() if isinstance(live.get("profile_sizes"), dict) else []:
        names += [str(r.get("quality")) for r in rows or [] if isinstance(r, dict) and r.get("quality")]
    names = list(dict.fromkeys(names))
    # what each quality has now, in its choice: no first quality picked for you (a blank the browser won't send)
    now = {str(r.get("quality")): r for r in live.get("sizes") or [] if isinstance(r, dict) and r.get("quality")}

    sug = suggested_preferred() if prefill and not config_sets_preferred(lb.get("want"), lb.get("staged")) else None
    if sug is not None and SUGGEST_SIZE_QUALITY not in names:
        sug = None

    def num(v):
        return "no limit" if v is None else f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else "?"
    opts = f"<option value=''{'' if sug else ' selected'} disabled>pick a quality…</option>" + "".join(
        f"<option value='{_e(x)}'{' selected' if sug and x == SUGGEST_SIZE_QUALITY else ''}>{_e(x)}"
        + (f" (now {num(now[x].get('min'))} / {num(now[x].get('preferred'))} / {num(now[x].get('max'))})"
           if x in now else "") + "</option>" for x in names)
    # H3: the quality on a line of its own, its Min, Preferred and Max on the next one
    q = (_fl("Quality", f"<select name=quality required>{opts}</select>", "now: min / preferred / max, MB per minute"
             if now else "", row=True) if names else
         _fl("Quality", "<input name=quality required maxlength=60>", "e.g. WEBDL-1080p", row=True))
    n = str(lb.get("instance"))
    return (f"<form id='qs-{_e(n)}' class='frow pstage' method=post action='/changes/profile'><b>Quality size</b>"
            + hid + "<input type=hidden name=section value=sizes><span class=ctl>" + q +
            "".join(_fl(f"{k.capitalize()} (MB/min)", f"<input name={k}{' inputmode=decimal' if k == 'min' else ''} maxlength=8"
                        + (f" value='{sug:g}'" if sug and k == "preferred" else "") + ">",
                        "none: no limit" if k != "min" else "")
                    for k in ("min", "preferred", "max")) +
            (f"<span class=hint>Filled in: the suggested Bluray-1080p preferred size, {sug:g} MB per minute. Min "
             "and max stay as they are. Press Stage to stage it.</span>" if sug else "") +
            ("<label class=tick><input type=checkbox name=remove value=1> stop managing it</label>"
             if profile_manages(lb, "quality_sizes") else "") + "</span>"
            "<button>Stage</button>"
            "<span class=hint>MB per minute.<br>Blank: leave it.<br>none: no limit for preferred or max.<br>Applied on "
            "Changes: plan, check, Apply.</span></form>")


def _pv(v):
    """a profile setting's value as words"""
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        return ", ".join(x if isinstance(x, str) else f"{x.get('name')} ({'+'.join(_strs(x.get('qualities')))})"
                         if isinstance(x, dict) else str(x) for x in v) or "none"
    return str(v)


# the config's quality-profile keys -> the live profile's (as the Apps check reads it)
# a profile setting's key in the page's words: the same labels as the stage form and the tables beside them
PROFILE_FIELD_WORDS = {"cutoff": "Quality cutoff", "upgrade_allowed": "Upgrades", "language": "Language",
                       "qualities": "Qualities", "tags": "Tags", "preferred_protocol": "Preferred protocol",
                       "usenet_delay": "Usenet delay", "torrent_delay": "Torrent delay", "enable_usenet": "Use Usenet",
                       "enable_torrent": "Use torrents", "bypass_if_highest_quality": "Bypass if highest quality",
                       "bypass_if_above_score": "Bypass above a score", "minimum_score": "Bypass score",
                       "name": "Name", "enabled": "Enabled", "indexer": "Indexer", "required": "Must contain",
                       "ignored": "Must not contain", "min": "Smallest", "max": "Largest", "preferred": "Preferred",
                       **THRESHOLD_LABEL}


def profile_field_words(k):
    return PROFILE_FIELD_WORDS.get(str(k)) or key_label(k).capitalize()


QP_LIVE_KEY = {"cutoff": "cutoff", "upgrade_allowed": "upgrades", "language": "language", "qualities": "allowed"}


def profile_after_pill(lb):
    """1.1.2 (R08-4): the pill on a value the config asks for that the arr didn't have when it was read. After an Apply
    that passed and before the Apps check reads again, the last Apply set it already: said in gray, never "after
    Apply" """
    if lb.get("before_apply"):
        return "<span class='pill p-mut'>set by the last Apply (not read again yet)</span>"
    return "<span class='pill p-warn'>after Apply</span>"


def profile_staged_pills(lb, name):
    """1.1.2 (R08-3): {field: a 'staged: no' pill} for a base quality profile's settings a staged edit changes from
    what the config asks for, shown under the value the arr has now"""
    st = ((lb.get("staged") or {}).get("quality_profiles") or {}) if isinstance(lb.get("staged"), dict) else {}
    if not isinstance(st, dict) or name not in st:
        return {}
    want = (lb.get("want") or {}).get("quality_profiles") or {}
    w = want.get(name) if isinstance(want, dict) and isinstance(want.get(name), dict) else {}
    sv = st.get(name)
    if sv is None:
        return {"cutoff": "<div><span class='pill p-run'>staged: stop managing</span></div>"}
    out = {}
    for k in ("cutoff", "upgrade_allowed", "qualities"):
        if isinstance(sv, dict) and k in sv and not _same_json(sv[k], w.get(k)):
            v = _pv(sv[k])
            out[k] = f"<div><span class='pill p-run'>staged: {_e(v if len(v) <= 40 else v[:39] + '…')}</span></div>"
    return out


def _live_allowed(p):
    return [a[0] if len(a) < 2 or not a[1] else {"name": a[0], "qualities": a[1]}
            for a in (p.get("allowed") or []) if isinstance(a, list) and a]


def profile_compare(lb, count=False):
    """the settings this tool manages (or is about to) for one library, field by field: what the arr has now, what
    the config asks for and what is staged. -> HTML table, or "" when nothing is managed or staged. A setting the arr
    has otherwise than the config asks is marked: the next Apply sets it. count: the number of those instead;
    count="list": those as [(what, label, setting words, now, after)]"""
    live = lb.get("live") or {}
    want = lb.get("want") or {}
    staged = lb.get("staged")
    st_on = staged is not None
    staged = staged or {}
    rows = []
    differ = [0]
    diffs = []
    head_at = [0]                        # the index in rows of the entry heading the rows below belong to
    head_of = {}                         # a setting's row -> its entry heading's row
    shown = set()                        # rows (and their headings) the short table shows: the ones that change

    def entries(sec, key):
        w, s_ = want.get(sec), staged.get(sec)
        if sec == "quality_profiles":
            w = w if isinstance(w, dict) else {}
            s_ = s_ if isinstance(s_, dict) else {}
            names = [k for k in list(w) + [k for k in s_ if k not in w] if not str(k).startswith("_")]
            return [(k, w.get(k), s_.get(k) if st_on else None) for k in names]
        w = [x for x in w or [] if isinstance(x, dict)] if isinstance(w, list) else []
        s_ = [x for x in s_ or [] if isinstance(x, dict)] if isinstance(s_, list) else []
        ks = list(dict.fromkeys([key(x) for x in w] + [key(x) for x in s_]))
        return [(k, next((x for x in w if key(x) == k), None), next((x for x in s_ if key(x) == k), None)
                 if st_on else None) for k in ks]
    tag_key = lambda x: tuple(sorted(str(t).lower() for t in x.get("tags") or []))      # noqa: E731
    for sec, what, key in (("quality_profiles", "Quality profile", None), ("delay_profiles", "Delay profile", tag_key),
                           ("release_profiles", "Release profile", lambda x: str(x.get("name")))):
        for k, w, sv in entries(sec, key):
            if sec == "quality_profiles":
                lp = next((p for p in live.get("quality") or [] if isinstance(p, dict) and p.get("name") == k), None)
                label = k
            elif sec == "delay_profiles":
                lp = next((x for x in live.get("delay") or [] if isinstance(x, dict) and tag_key(x) == k), None)
                label = "tags " + ", ".join(k) if k else "default (no tags)"
            else:
                lp = next((x for x in live.get("release") or [] if isinstance(x, dict) and str(x.get("name")) == k),
                          None)
                label = k
            gone = st_on and w is not None and sv is None
            head_at[0] = len(rows)
            if gone or (st_on and w is None):
                shown.add(len(rows))
            rows.append(f"<tr class=ent><td colspan={4 if st_on else 3}>{_e(what)} <b>{_e(label)}</b>"
                        + (" <span class='pill p-find'>staged: stop managing</span>" if gone else
                           " <span class='pill p-run'>staged: new</span>" if st_on and w is None else "")
                        + "</td></tr>")
            fields = [f for f in list((w or {})) + [f for f in (sv or {}) if f not in (w or {})]
                      if not str(f).startswith("_") and f not in ("name", "tags")]
            for f in fields:
                if lp is None:
                    lv = None
                elif sec == "quality_profiles":
                    lv = _live_allowed(lp) if f == "qualities" else lp.get(QP_LIVE_KEY.get(f, f))
                else:
                    lv = lp.get(f)
                wv = (w or {}).get(f)
                lt, wt = _pv(lv), _pv(wv) if w is not None else "not managed"
                # the config asks for something the arr hasn't got: that is what the next Apply sends
                will = w is not None and wv is not None and lt != wt
                differ[0] += will
                if will:
                    diffs.append((what, label, profile_field_words(f), lt if lp is not None else "not in Radarr/Sonarr", wt))
                # a delay keeps its unit, as the lead line says it
                unit = " min" if f in ("usenet_delay", "torrent_delay") else ""
                lt_, wt_ = (lt + unit if lt.isdigit() else lt), (wt + unit if wt.isdigit() else wt)
                cells = (f"<td class=f>{_e(profile_field_words(f))}</td><td class='{'same' if lt == wt else ''}'>"
                         f"{_e(lt_) if lp is not None else '<span class=mut>not in Radarr/Sonarr</span>'}</td>"
                         + (f"<td class=chg>{_e(wt_)} {profile_after_pill(lb)}</td>"
                            if will else f"<td>{_e(wt_)}</td>"))
                stt = None
                if st_on:
                    stt = "stop managing" if gone else _pv((sv or {}).get(f))
                    cells += (f"<td class='{'chg' if stt != wt else 'same'}'>"
                              f"{_e(stt + unit if stt.isdigit() else stt)}</td>")
                if will or (st_on and stt != wt):
                    shown.update((head_at[0], len(rows)))
                head_of[len(rows)] = head_at[0]
                rows.append(f"<tr>{cells}</tr>")
    # what Apply sets on its own in the scored profiles (Upgrades Allowed, the language): counted and shown like the
    # config's settings, so the lead, the chips and this table say one number
    last = None
    for pname, field, now, after in profile_tool_changes(lb):
        differ[0] += 1
        diffs.append(("Quality profile", pname, field, now, after))
        if pname != last:
            shown.add(len(rows))
            rows.append(f"<tr class=ent><td colspan={4 if st_on else 3}>Quality profile <b>{_e(pname)}</b> "
                        "<span class=mut>· scored: Optimizearr sets this</span></td></tr>")
            last = pname
        shown.add(len(rows))
        rows.append(f"<tr><td class=f>{_e(field)}</td><td>{_e(now)}</td><td class=chg>{_e(after)} "
                    f"{profile_after_pill(lb)}</td>" + ("<td></td>" if st_on else "")
                    + "</tr>")
    if count == "list":
        return diffs
    if count:
        return differ[0]
    if not rows:
        return ""
    n = differ[0]
    head = (f" <span class='pill p-mut'>{plural(n, 'setting')} differed before the last Apply</span>"
            if n and lb.get("before_apply") else
            f" <span class='pill p-warn'>{plural(n, 'setting')} differ{'s' if n == 1 else ''}: the next Apply sets "
            f"{'it' if n == 1 else 'them'}</span>" if n else " <span class='pill p-ok'>in sync ✓</span>")
    # the column says who asks for the value: the config, or (for the upgrades and language it sets on its own in the
    # scored profiles) Optimizearr
    th = (f"<tr><th>Setting</th><th>In {_e(APP_NAMES.get(str(lb.get('app')), 'Radarr/Sonarr'))} now</th><th>"
          + ("Your config or Optimizearr" if profile_tool_changes(lb) else "Your config") + "</th>"
          + ("<th>Staged</th>" if st_on else "")
          + "</tr>")
    # only the settings that change, in their own table; the ones that already match folded below it (H5: each row
    # once, under its own heading, and the fold says how many settings in all)
    settings = [i for i, r in enumerate(rows) if not r.startswith("<tr class=ent>")]
    match = [i for i in settings if i not in shown]
    same = len(match)
    keep = set(match) | {head_of[i] for i in match if i in head_of}
    said = ("The one setting it sets (it already matches)" if len(settings) == 1 and same == 1 else
            f"All {plural(len(settings), 'setting')} it sets ("
            + ("all already match)" if same == len(settings) else f"{same} already match{'es' if same == 1 else ''})"))
    fold = (f"<details class='hmore cmpm'><summary>{said}</summary>"
            f"<table class=cmp>{th}" + "".join(r for i, r in enumerate(rows) if i in keep) + "</table></details>")
    if shown and same:
        body = (f"<table class=cmp>{th}" + "".join(r for i, r in enumerate(rows) if i in shown) + "</table>" + fold)
    elif not shown:
        body = fold
    else:
        body = f"<table class=cmp>{th}" + "".join(rows) + "</table>"
    return f"<h3 id='lib-{_e(lb.get('instance'))}-cmp'>Settings Optimizearr sets{head}</h3>" + body


ALLOWED_SHOWN = 3     # a profile's Allowed list longer than this is one line ("Remux-1080p → Unknown (11 qualities)")


def allowed_cell(allowed):
    """Profiles' Allowed cell (B14): one allowed quality per line, never broken at its hyphen (a group's members under
    it wrap only between members); a list of more than ALLOWED_SHOWN entries is one line, highest → lowest and how
    many qualities, with the whole list in a fold"""
    ents = [a for a in (allowed if isinstance(allowed, list) else []) if isinstance(a, list) and a]
    lines = [f"<span class=nw>{_e(a[0])}</span>" + (
        " <span class=mut>(" + " + ".join(f"<span class=nw>{_e(x)}</span>" for x in _strs(a[1])) + ")</span>"
        if len(a) > 1 and a[1] else "") for a in ents]
    if len(ents) <= ALLOWED_SHOWN:
        return "<br>".join(lines)
    n = sum(len(_strs(a[1])) if len(a) > 1 and _strs(a[1]) else 1 for a in ents)
    return (f"<details class=pfal><summary><span class=nw>{_e(ents[0][0])}</span> → <span class=nw>"
            f"{_e(ents[-1][0])}</span> <span class=mut>({_e(count_words(n, 'quality', 'qualities'))})</span>"
            "</summary>" + "<br>".join(lines) + "</details>")


def profile_resolution_html(lb, qps):
    """1.0.8: a warning under the quality profiles table for each allowed group that holds several resolutions (720p
    and 1080p as one): the arr ranks them the same, so the format score alone decides. And one for a remux allowed
    above the other 1080p qualities of a scored profile (it wins over every score). Only the profiles Apply scores,
    when there are any; read-only, it never changes a profile"""
    # the profiles Apply scores (profile_tool_sets), else every one (a Read only library, or nothing scored yet)
    scored = [p for p in qps if profile_tool_sets(lb, p)["scored"]]
    ws = [arrtool.mixed_resolution_words(lb.get("app"), str(p.get("name") or ""), g, r,
                                         stage=not lb.get("protected"))
          for p in scored or qps
          for g, r in arrtool.mixed_resolution_groups(p.get("allowed") if isinstance(p.get("allowed"), list) else [])]
    ws = [("One rank for several resolutions:", w, "how-resolution-is-ranked", "How resolution is ranked") for w in ws]
    # a remux allowed above the rest: only where Apply scores, and not where the owner listed the qualities or keeps
    # the file (arrtool.remux_first_warnings says the same in the plan)
    qp = (lb.get("want") or {}).get("quality_profiles")
    qp = qp if isinstance(qp, dict) else {}
    for p in scored:
        name = str(p.get("name") or "")
        own = qp.get(arrtool.base_of(name))
        rq = arrtool.remux_first(p.get("allowed") if isinstance(p.get("allowed"), list) else [])
        if rq and arrtool.variant_of(name) != "Keep" and not (isinstance(own, dict) and own.get("qualities")):
            ws.append(("Remuxes win here:", arrtool.remux_first_words(lb.get("app"), name, rq),
                       "remuxes-in-a-managed-profile", "Remuxes in a Managed profile"))
    if not ws:
        return ""
    # 1.0.10 (36): what the group does, what it leads to, how to change it: a line each, never one paragraph
    def lines(w):
        out = []
        for s_ in re.split(r"(?<=\.) (?=[A-Z])", w[:1].upper() + w[1:] + "."):
            head, sep, tail = s_.partition(" decides: ")
            out += [head + " decides:", tail[:1].upper() + tail[1:]] if sep else [s_]
        return out

    def shown(w):
        # round 4 (D4): what it does and what it leads to, then the last line; the how-to steps between fold away
        out = lines(w)
        if len(out) < 4:
            return ln_html(_e(x) for x in out)
        return (ln_html(_e(x) for x in out[:2]) + "<details class='hmore flat'><summary>How to prefer one</summary>"
                + ln_html(_e(x) for x in out[2:-1]) + "</details>" + ln_html(_e(x) for x in out[-1:]))
    return "".join(f"<div class=pres><b class='warn ln'>{head}</b>{shown(w)}"
                   f"<a class=ln href='{_e(REPO_URL)}/blob/main/docs/tiers.md#{at}' target=_blank "
                   f"rel='noopener noreferrer'>{link} ↗</a></div>" for head, w, at, link in ws[:6])


OWN_ROOM_FROM = {"config": "your config", "arr": "only in Radarr/Sonarr"}


def pts(n):
    """a score total with its unit: "3,850 points", "1 point" (Profiles' Used, Left and over)"""
    return f"{fmt_n(n)} point{'' if n == 1 else 's'}"


def managed_here(cfg, R):
    """1.1.2 (57): what a Managed library's plan owns, from its config and its built formats (Builder.build): the
    profiles it scores, their per-title copies, the score settings it sets there, its quality rules and media
    management settings, the profile settings the owner set, and renames. Read only"""
    cfg = cfg if isinstance(cfg, dict) else {}
    R = R if isinstance(R, dict) else {}
    sp = [x for x in cfg.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    quals = []
    if R.get("merge"):
        quals.append("Bluray, WEB and HDTV of one resolution merged into one group")
    if R.get("merge_remux"):
        quals.append("Remux-1080p moved into the 1080p group")
    if R.get("no_brdisk"):
        quals.append("BR-DISK not allowed")
    if R.get("profile_language_any"):
        quals.append("the profile language set to Any (the language formats decide)")
    mm = R.get("mediamanagement") if isinstance(R.get("mediamanagement"), dict) else {}
    return {"profiles": sp, "copies": [str(x) for x in list(R.get("variants") or []) + list(R.get("styles") or [])],
            "qualities": quals, "propers": "downloadPropersAndRepacks" in mm, "recycle": "recycleBin" in mm,
            "size_floor": bool(R.get("size_floor")),
            "own_settings": [k for k in ("quality_profiles", "delay_profiles", "release_profiles", "quality_sizes")
                             if cfg.get(k)]}


MANAGED_OWN_SETTING_WORDS = {"quality_profiles": "quality profile settings", "delay_profiles": "delay profiles",
                             "release_profiles": "release profiles", "quality_sizes": "quality sizes"}


def managed_here_html(lb):
    """1.1.2 (57): "What Optimizearr manages here" on a Managed library's card: what the next Apply sets (and puts
    back after a hand edit) and what is the owner's to change in the arr. "" for a library that isn't Managed"""
    m = lb.get("manages") if isinstance(lb, dict) else None
    if lb.get("mode") != "tiered" or not isinstance(m, dict):
        return ""
    app = APP_NAMES.get(lb.get("app"), lb.get("app") or "Radarr/Sonarr")
    ps = m.get("profiles") or []
    where = (("profile “" + ps[0] + "”") if len(ps) == 1 else
             "profiles " + ", ".join(f"“{p}”" for p in ps[:-1]) + f" and “{ps[-1]}”") if ps else         "the quality profiles you name to score (none named yet)"
    items = [f"Its custom formats (the ranks, blocks and bonuses it builds) and their scores in {where}"
             + (f", and in the copies made for their styles ({', '.join(m['copies'])})" if m.get("copies") else "") + ".",
             "In those profiles: the upgrade until score, the minimum upgrade step, the minimum score, and Upgrades "
             "Allowed (turned on, unless you keep it off on this page. A Keep copy's stays off)."]
    if m.get("qualities"):
        items.append("Their qualities: " + ", ".join(m["qualities"]) + ".")
    mm = (["Propers and repacks set to Do not prefer (the repack formats decide)"] if m.get("propers") else []) +         (["the recycle bin"] if m.get("recycle") else [])
    if mm:
        items.append("Media management: " + ", ".join(mm) + ".")
    if m.get("size_floor"):
        items.append("Quality size minimums raised to the size floor (never lowered).")
    if m.get("own_settings"):
        items.append("The " + ", ".join(MANAGED_OWN_SETTING_WORDS[k] for k in m["own_settings"])
                     + " you set on this page.")
    items.append("File names, only when you rename on the Naming fix page.")
    yours = (f"Everything else is yours to change in {app}: other quality profiles, the allowed qualities and the "
             "quality cutoff (unless you set them on this page), delay and release profiles you haven't set here, "
             "indexers, download clients, root folders and lists.")
    back = ("A hand change to anything above is put back by the next Apply, and Check for edits lists it: make that "
            "change in Optimizearr instead.")
    return ("<details class='hfold manhere'><summary>What Optimizearr manages here</summary><ul class=alist>"
            + "".join(f"<li>{_e(x)}</li>" for x in items) + f"</ul><p class=mut>{_e(yours)}</p>"
            f"<p class=mut>{_e(back)}</p></details>")


OWN_ROOM_REC = {"zero": ": stop scoring it (recommended)", "keep": ": keep it (recommended)"}


def own_room_html(r):
    """1.1.0 (backlog 29), Profiles: a Managed library's room for the owner's own formats, one fact a line, and the
    formats that use it in a fold. Calm while they fit. Past the room, one plain line says what can happen: a file
    could rank above a better one (a config format past it is refused by plan; one only in the arr nothing holds).
    1.1.3 (CHG-1): arrtool.own_room_verdict decides, as for doctor and verify: a format he keeps is a quiet note, one
    for a few titles isn't in the sum, and Stop scoring says how many files it would drop first"""
    if not isinstance(r, dict) or not isinstance(r.get("room"), int):
        return ""
    room, left = r["room"], _int(r.get("left"))
    fs = [f for f in r.get("formats") or [] if isinstance(f, dict) and f.get("name")]
    # round 4 (D4): past the room the verdict is the first line, then the facts under it, one a line
    v = arrtool.own_room_verdict(r)
    cfg_over = left < 0 and fs and not v["kept"] and not v["open"]       # the config's own alone: plan refuses it
    loud = v["warn"] or cfg_over
    counted = [f for f in fs if f not in v["few"]]
    # LOOK-10: past the room, one line with the sums and one a format, the part to act on; the rest is in the fold
    sums = [f"<b>Room for your own formats:</b> {_e(plural(room, 'point'))} together." if room > 0 else
            "<b>Room for your own formats:</b> none. A positive score doesn't fit here."]
    if counted:
        sums.append(f"Used: {_e(pts(_int(r.get('used'))))}, by {_e(plural(len(counted), 'format'))}.")
        sums.append(f"Left: {_e(pts(left))}." if left >= 0 else "Left: none.")
    elif not fs:
        sums.append("None of your own formats adds points here.")
    lines = [] if loud else sums
    if loud:
        lines.append(f"<b><span class='pill p-warn'>{_e(pts(-left))} over</span> the room for your own formats.</b> They "
                     f"add {_e(pts(_int(r.get('used'))))} together, but {('only ' + _e(fmt_n(room))) if room > 0 else 'none'} fit"
                     f"{'s' if room == 1 else ''}.")
        unknown = [f for f in v["open"] if f.get("holds") is None]
        for f in v["open"][:6]:
            w = "" if f in unknown else arrtool.own_stop_words(f)
            lines.append(f"<b>{_e(f['name'])}</b>" + OWN_ROOM_REC.get(f.get("rec"), "") + "."
                         + (f" {_e(w[:1].upper() + w[1:])}." if w else ""))
        if unknown:
            w = arrtool.own_stop_words({}, "one of them" if len(unknown) > 1 else unknown[0]["name"])
            lines.append(f"{_e(w[:1].upper() + w[1:])}.")
        if v["open"]:
            lines.append(f"Keep {'it or stop scoring it' if len(v['open']) == 1 else 'each or stop scoring it'} on "
                         "<a href='/changes?at=formats#formats'>Changes</a>, or lower its score in Radarr/Sonarr.")
        if cfg_over:
            lines.append("Lower their scores in your config.")
    for f in v["kept"][:6]:
        lines.append(f"You keep {_e(f['name'])} (+{_e(fmt_n(_int(f.get('score'))))}): your choice, nothing to do.")
    for f in v["few"][:6]:
        lines.append(f"{_e(f['name'])} (+{_e(fmt_n(_int(f.get('score'))))}) isn't counted: it only adds points for the "
                     "titles it names.")
    if not r.get("plan"):
        lines.append("<span class=mut>Formats only in Radarr/Sonarr are counted once a plan has read them.</span>")
    # one fact a list item: as a <p> with <br>s it read as one block of text (the layout check's wall)
    out = "<div><ul class='alist oroom'>" + "".join(f"<li>{x}</li>" for x in lines) + "</ul>"
    # review 2 (19): one fold for the room (what it is, then the formats that use it), not two
    rows = "".join(f"<tr><td>{_e(f['name'])}</td><td class=num>{_e(fmt_n(_int(f.get('score'))))}</td>"
                   f"<td class=mut>{_e(OWN_ROOM_FROM.get(f.get('from'), ''))}</td></tr>" for f in fs[:100])
    out += (f"<details class=hfold><summary>What the room is{' and which formats use it' if fs else ''}</summary>"
            + ("<ul class='alist oroom'>" + "".join(f"<li>{t}</li>" for t in sums + [
                "A release your formats match could rank above one from a better rank."]) + "</ul>" if loud else "")
            + "<p class=mut>Points from formats you made "
            "add to the rank scores.<br>Together they must stay under the gap between two x265 ranks.<br>They must "
            "also keep an unknown group's x264 release below the listed x264 groups.<br>A blocked release must stay "
            "blocked.<br>The room is the smallest of these.</p>"
            + ("<table class=pft><tr><th>Format</th><th class=num>Score</th><th>Set in</th></tr>" + rows + "</table>"
               if fs else "") + "</details>")
    return out + "</div>"


def profiles_pick(d):
    """1.1.2 (F1-01, F6-8): the one library Profiles draws in full: ?lib= when it names one, the library the size
    suggestion is for, else the first with a real difference (a change on the next Apply or a staged edit; a read
    older than the last Apply is no real difference), else the first Managed one, else the first"""
    libs = [lb for lb in d.get("libraries") or [] if isinstance(lb, dict)]
    names = [lb["instance"] for lb in libs]
    for want in (d.get("lib"), d.get("suggest_size")):
        if want and want in names:
            return want
    if not libs:
        return None
    for lb in libs:
        if lb.get("staged") is not None or (lb.get("live") and not lb.get("before_apply") and profile_differs(lb)):
            return lb["instance"]
    return next((lb["instance"] for lb in libs if lb.get("mode") == "tiered"),
                next((lb["instance"] for lb in libs if not lb.get("protected")), names[0]))


PROFILES_NOT_REREAD = "not re-read since Apply"


def profiles_lib_state(lb):
    """a library's one-line state on Profiles' picker and its other-library rows: (words, pill class)"""
    if not lb.get("live"):
        return ("Read only, not read yet" if lb.get("protected") else "not read yet"), "p-mut"
    k = profile_differs(lb)
    if lb.get("staged") is not None:
        return "staged", "p-run"
    if k and lb.get("before_apply"):
        # 1.1.2 (S10-02): a state, not an action: nothing is checking it now
        return PROFILES_NOT_REREAD, "p-mut"
    if k:
        return plural(k, "setting"), "p-warn"
    return ("Read only" if lb.get("protected") else "matches"), "p-mut"


def profiles_lib_links(lb):
    """1.1.2 (R08-9): a library card's line of links to the same library elsewhere, each with ?lib="""
    n = lb["instance"]
    links = []
    if lb.get("mode") == "tiered":
        links += [(page_url(LADDER_PATH, lib=n), "Ladder"), (page_url(PREFS_PATH, lib=n), "Styles"),
                  (page_url(STYLES_PATH, lib=n), "Titles by style")]
    links.append(("/changes", "Changes"))
    return (f"<p class='mut pflinks'><b>{_e(n)}</b> · "
            + " · ".join(f"<a href='{_e(h)}'>{_e(w)}</a>" for h, w in links) + "</p>")


def render_profiles(d, note="", err=""):
    """/profiles: one library at a time (1.1.2, ?lib=): its live quality, delay and release profiles (as the fleet
    job last read them) next to what instances.json asks for, and the forms that stage an override into the pending
    instances.json. The other libraries are one line each"""
    # 1.1.2 (S02-R2-02): a Stage press lands on the library's comparison (?at=cmp#lib-<name>-cmp): its result is
    # said there, under that heading, not 1,900 px above it
    cmp_flash = flash_html(note, err) if d.get("flash_at") == "cmp" and (note or err) else ""
    # 1.1.2 (owner decision 3): a score thresholds Stage is said in that block (?at=th#lib-<name>-th)
    th_flash = flash_html(note, err) if d.get("flash_at") == "th" and (note or err) else ""
    # 1.1.3 (RANKS-4): a refused Stage: said over the form it came from, open, with what was typed (?at=form)
    form_flash = flash_html(note, err) if d.get("flash_at") == "form" and err and d.get("form") else ""
    out = ["" if cmp_flash or th_flash or form_flash else flash_html(note, err)]
    stale = bool(d.get("at") and d.get("before_apply"))
    if d.get("at") and not stale:
        out.append(f"<p class=mut>Read from Radarr/Sonarr {when_text(d['at'])} by the Apps check · Check again (above) "
                   "reads them again.</p>")
    out.insert(1, profiles_lead(d.get("libraries") or [], d.get("plan"), d.get("at"), d.get("plan_profiles"),
                                before_apply=d.get("before_apply") or False))
    if not d.get("libraries"):
        out.append("<section class=empty><h2>No Radarr or Sonarr library</h2><p>Add one on <a href='/settings?tab=libraries'>Settings → Libraries</a>, or run the <a href='/wizard'>setup wizard</a>.</p></section>")
    libs = d.get("libraries") or []
    cur = profiles_pick(d)
    picked = bool(d.get("lib")) and d.get("lib") == cur
    if len(libs) > 1:
        # the library picker: one chip per library, with its state (how many settings the next Apply changes there)
        chips = []
        for lb in libs:
            w_, pc_ = profiles_lib_state(lb)
            on = lb["instance"] == cur
            # 1.1.2: "not re-read since Apply" goes once, in the page's line, when that line says it (stale); a
            # pill for it on every chip was unreadable on the picked one
            said_ = stale and w_ == PROFILES_NOT_REREAD
            pill = "" if (pc_ == "p-mut" and w_ in ("matches", "Read only")) or said_ else \
                f" <span class='pill {pc_}'>{_e(w_)}</span>"
            href = page_url('/profiles', lib=lb['instance']) + f"#lib-{lb['instance']}"
            chips.append(f"<a class={'chip' if not on else chr(39) + 'chip on' + chr(39)} href='{_e(href)}'"
                         f"{' aria-current=page' if on else ''}>{_e(lb['instance'])}{pill}</a>")
        out.append("<div class=chips role=navigation aria-label='Libraries'>" + "".join(chips) + "</div>")
    for lb in libs:
        n = lb["instance"]
        if n != cur:
            continue
        live, want = lb.get("live"), lb.get("want") or {}
        # 1.1.0 (22A): ?suggest_size=<library> opens that library with the quality size form filled in
        pre = bool(d.get("suggest_size")) and d.get("suggest_size") == n and not lb.get("protected")
        # a library the config manages nothing in folds to one line (most read-only ones)
        quiet = not want and lb.get("staged") is None and (lb.get("protected") or not live)
        # a managed library that matches its config folds too, its state in the heading: only the ones the next
        # Apply changes (or with a staged edit) stay open
        in_sync = bool(want) and bool(live) and lb.get("staged") is None and not profile_differs(lb)
        cnt = []
        if live:
            for key, one in (("quality", "quality profile"), ("delay", "delay profile"), ("release", "release profile")):
                k = len([x for x in live.get(key) if isinstance(x, dict)]) if isinstance(live.get(key), list) else 0
                if k:
                    cnt.append(plural(k, one))
        head = f"{_e(n)} <span class=mut>{_e(APP_NAMES.get(lb['app'], lb['app']))} · {_e(mode_words(lb.get('mode')))}"
        if quiet:
            out.append(f"<section id='lib-{_e(n)}' class=fold><details{' open' if picked else ''}><summary><h2>{head} · "
                       f"{_e(', '.join(cnt) or 'not read yet')}, nothing managed</span></h2></summary>")
        elif in_sync:
            out.append(f"<section id='lib-{_e(n)}' class=fold><details{' open' if pre or picked else ''}><summary><h2>{head} · matches your config"
                       "</span></h2></summary>")
        else:
            k_ = profile_differs(lb) if live else 0
            # B13: only a library with something to see starts open: a change on the next Apply, a staged edit, a
            # profile that ranks two resolutions as one; the rest fold to their heading (the chips above open them).
            # 1.1.2 (F1-01): a difference read before the last Apply is no reason to open it
            see_ = pre or picked or (bool(k_) and not lb.get("before_apply")) or lb.get("staged") is not None \
                or len(libs) == 1 or (bool(live) and bool(profile_resolution_html(
                    lb, [p for p in live.get("quality") or [] if isinstance(p, dict)])))
            # review 6 (F1-1): the profiles (quality, delay, release) those settings are in: Changes counts these
            ents = len({(x[0], x[1]) for x in profile_compare(lb, count="list") or []}) if live else 0
            out.append(f"<section id='lib-{_e(n)}' class=fold{data_counts(settings=k_, entries=ents)}>"
                       f"<details{' open' if see_ else ''}>"
                       f"<summary><h2>{head}"
                       # review 6: "3 settings" stays on one line (a phone broke it "3 / settings")
                       # review 7 (16): the "·" before it stays with it, never alone at a line's end
                       # review 8 (7): on a phone the part is a line of its own, its "·" left off (lchg, ldot:
                       # 38-review8.css), so no line starts or ends with a lone "·"
                       + (f" <span class=lchg><span class=nw><span class=ldot>· </span>"
                          f"{_e(plural(k_, 'setting', 'settings'))}</span> "
                          + ("differed before the last Apply" if lb.get("before_apply") else
                             f"{'changes' if k_ == 1 else 'change'} on the next Apply") + "</span>"
                          if k_ else
                          "" if see_ else f" · {_e(', '.join(cnt) or 'not read yet')}, nothing to change")
                       + "</span></h2></summary>")
        out.append(profiles_lib_links(lb))
        if lb.get("protected"):
            # where the mode is changed, one link away
            out.append("<p><span class='pill p-mut'>Read only</span> <span class=mut>Its profiles are "
                       "never changed, so nothing can be staged here. Change that on <a class=nw href='/settings?tab=libraries"
                       f"#lib-{_e(urllib.parse.quote(str(n), safe='-_.'))}'>Settings → Libraries</a>.</span></p>")
        elif lb.get("mode") == "addon":
            out.append("<p class=mut>This library only gets the language guards. A profile setting you stage here "
                       "is added to it on the next Apply.</p>")
        out.append(managed_here_html(lb))
        out.append(own_room_html(lb.get("own_room")))
        if not live:
            out.append("<p class=mut>Not read yet: the Apps check reads them. Press Check again above."
                       "</p>")
        else:
            qps = [p for p in live.get("quality") or [] if isinstance(p, dict)]
            if qps:
                out.append("<h3>Quality profiles</h3><table class=pft><tr><th>Profile</th><th>Quality cutoff</th>"
                           "<th>Upgrades</th><th class=pfa>Allowed, highest first</th>"
                           f"<th class=num>{gloss_link('Min score', 'min-score', 'Minimum Custom Format Score')}</th>"
                           f"<th class=num>{gloss_link('Upgrade until score', 'min-score', 'Upgrade Until Custom Format Score')}</th>"
                           f"<th class=num>{gloss_link('Min upgrade step', 'min-score', 'Minimum Custom Format Score Increment')}</th>"
                           "<th>Set by Optimizearr</th></tr>")
                for p in qps:
                    allowed = allowed_cell(p.get("allowed"))
                    w = qp_want_text(want, p.get("name") or "")
                    # review 6 (F1-1): a threshold the next Apply changes says its new value under the old one, as
                    # the language does ("→ Any on Apply")
                    th_after = {k: (f"<div class=mut>{_e(fmt_n(v))} set by the last Apply</div><div class=mut>(not read again yet)</div>"
                                    if lb.get("before_apply") else f"<div class=mut>→ {_e(fmt_n(v))} on Apply</div>")
                                for v, k, _w in profile_threshold_changes(lb, p)}
                    cf_ = (lb.get("cutoffs") or {}).get(p.get("id")) if p.get("id") is not None else None
                    if cf_:
                        # 1.1.3 (CHG-11): the same finding Apps lists, short, with the way there
                        top_ = _int(cf_["ref"].get("max"))
                        th_after["until_score"] = th_after.get("until_score", "") + (
                            f"<div class={'warn' if cf_.get('sev') == 'warn' else 'mut'}>Its formats reach {fmt_n(top_)} "
                            f"at most.{'' if cf_.get('sev') == 'warn' else ' No monitored title uses it.'} "
                            f"<a class=nw href='{_e(fleet_lib_href(n))}'>Apps →</a></div>")
                    stp = profile_staged_pills(lb, p.get("name") or "")
                    th_count = {k: data_counts(after=v) for v, k, _w in profile_threshold_changes(lb, p)}
                    out.append(f"<tr><td><span class=t>{_e(p.get('name'))}</span>"
                               f"{'<div class=mut>language ' + _e(profile_lang_words(lb, p)) + '</div>' if p.get('language') else ''}"
                               f"</td><td class=q>{_e(p.get('cutoff') or '-')}{stp.get('cutoff', '')}</td>"
                               f"<td>{_yesno(p.get('upgrades'))}{stp.get('upgrade_allowed', '')}</td>"
                               f"<td>{allowed or '<span class=mut>none</span>'}{stp.get('qualities', '')}</td>"
                               + "".join(f"<td class=num{th_count.get(k, '')}>{_e(fmt_n(p.get(k)))}"
                                         f"{th_after.get(k, '')}</td>"
                                         for k in ("min_score", "until_score", "min_upgrade"))
                               + f"<td>{tool_sets_cell(lb, p)}</td></tr>")
                out.append("</table>")
                out.append(PROFILE_COLUMNS_HELP)
                out.append(profile_resolution_html(lb, qps))
            dps = [x for x in live.get("delay") or [] if isinstance(x, dict)]
            if dps:
                out.append("<h3>Delay profiles</h3><table class=pft><tr><th>tags</th><th>protocol</th><th class=num>Usenet delay"
                           "</th><th class=num>torrent delay</th><th>bypass</th><th>Set by Optimizearr</th></tr>")
                for x in sorted(dps, key=lambda x: _int(x.get("order"))):
                    w = dp_want(want, x.get("tags"))
                    on = [p for p, k in (("Usenet", "enable_usenet"), ("torrent", "enable_torrent")) if x.get(k)]
                    byp = [b for b, k in (("highest quality", "bypass_if_highest_quality"),
                                          (f"score ≥ {x.get('minimum_score')}", "bypass_if_above_score")) if x.get(k)]
                    ws = "; ".join(f"{profile_field_words(k)} {want_value(k, v)}" for k, v in (w or {}).items()
                                   if k != "tags" and not str(k).startswith("_"))
                    # review 7 (16): a delay the next Apply changes says its new value under it, as a quality
                    # profile's threshold does ("→ 2,200 on Apply"), the same test as the Settings table's
                    d_after = {f: f"<div class=mut>→ {_e(_pv(w[f]))} min on Apply</div>"
                               for f in ("usenet_delay", "torrent_delay")
                               if isinstance(w, dict) and w.get(f) is not None and _pv(w[f]) != _pv(x.get(f))}
                    out.append(f"<tr><td>{_e(', '.join(_strs(x.get('tags'))) or 'default (no tags)')}</td>"
                               f"<td>{_e(' + '.join(on) or 'none')}<div class=mut>prefers "
                               f"{_e(x.get('preferred_protocol'))}</div></td>"
                               f"<td class=num>{_e(x.get('usenet_delay'))} min{d_after.get('usenet_delay', '')}</td>"
                               f"<td class=num>{_e(x.get('torrent_delay'))} min{d_after.get('torrent_delay', '')}</td>"
                               f"<td>{_e(', '.join(byp) or 'no')}</td>"
                               f"<td>{managed_cell(n, ws if w is not None else '')}</td></tr>")
                out.append("</table>")
            rps = [x for x in live.get("release") if isinstance(x, dict)] if isinstance(live.get("release"), list) \
                else []
            if lb["app"] == "sonarr":
                if rps:
                    names = {str(e.get("name")) for e in want.get("release_profiles") or [] if isinstance(e, dict)}
                    out.append("<h3>Release profiles</h3><table class=pft><tr><th>name</th><th>on</th><th>must contain</th>"
                               "<th>must not contain</th><th>tags</th><th>Set by Optimizearr</th></tr>" + "".join(
                                   f"<tr><td>{_e(x.get('name'))}</td><td>{_yesno(x.get('enabled'))}</td>"
                                   f"<td>{_e(', '.join(_strs(x.get('required'))))}</td>"
                                   f"<td>{_e(', '.join(_strs(x.get('ignored'))))}</td>"
                                   f"<td>{_e(', '.join(_strs(x.get('tags'))))}</td>"
                                   f"<td>{managed_cell(n, 'managed' if str(x.get('name')) in names else '')}"
                                   "</td></tr>" for x in rps) + "</table>")
                else:
                    out.append("<p class=mut>No release profiles. None is needed: Optimizearr scores releases with "
                               "custom formats.</p>")
            else:
                # Radarr has release profiles too, but this page reads (and stages) them only for Sonarr
                # review 8 (13): under its own heading, as Sonarr's release profiles are (it ran into the size
                # suggestion below, which read as part of it)
                out.append("<h3>Release profiles</h3><p class=mut>Read here only for Sonarr libraries. Radarr's are "
                           "not read or changed by Optimizearr. They are in Radarr under Settings → Profiles.</p>")
            qs_ = quality_sizes_html(live, want)
            sug_ = suggest_size_html(lb)
            out.append(qs_)
            # review 8 (13): the size suggestion under a Quality sizes heading when no sizes fold above gives it one
            out.append(("<h3>Quality sizes</h3>" if sug_ and not qs_ else "") + sug_)
        cmp = profile_compare(lb)
        if cmp and cmp_flash:
            cmp, cmp_flash = cmp.replace("</h3>", "</h3>" + cmp_flash, 1), ""
        if cmp:
            out.append(cmp)
            if lb.get("staged") is not None:
                out.append("<p class=mut><b class=warn>Staged</b>: waiting on <a href='/changes'>Changes</a> "
                           "(plan, check, Apply).</p>")
        if not want:
            sp = [str(p.get("name")) for p in (live or {}).get("quality") or [] if isinstance(p, dict)
                  and profile_tool_sets(lb, p)["scored"]]
            if sp:
                # true to what Apply does: the scored profiles (named in score_profiles, a copy of a named one, or
                # already carrying scores)
                # get their scores, and where profile_tool_sets says so upgrades and the language, on every Apply
                # even when the config sets none of their other settings
                ts = [profile_tool_sets(lb, p) for p in (live or {}).get("quality") or [] if isinstance(p, dict)
                      and profile_tool_sets(lb, p)["scored"]]
                up = [x for x, t in zip(sp, ts) if t["upgrades"]]
                no_up = [x for x in sp if x not in up]
                extra = [w for w in (("" if not up else "upgrades on" if not no_up else "upgrades on (not in a Keep "
                                      "copy)" if all(arrtool.variant_of(x) == "Keep" for x in no_up) else
                                      f"upgrades on in {', '.join(up)}"),
                                     ("the language Any" if any(t["language"] for t in ts) else "")) if w]
                out.append(f"<p class=mut>Your config sets none of these settings for this library. Apply still sets "
                           f"the format scores in {_e(', '.join(sp))} (the scored "
                           f"{'profile' if len(sp) == 1 else 'profiles'})"
                           + (", with " + _e(" and ".join(extra)) if extra else "") + ". It leaves the cutoff, "
                           "allowed qualities, delay and release profiles as they are.</p>")
            else:
                out.append("<p class=mut>Your config manages none of these for this library: the tool leaves its "
                           "cutoff, upgrades, qualities, quality sizes, delay and release profiles as they are.</p>")
        # S7: the file names in title=, the fold's words plain
        raw = ([("Raw JSON: what your config file asks for", "instances.json", want)] if want else []) + \
            ([("Raw JSON: staged on Changes", "the pending instances.json", lb["staged"])]
             if lb.get("staged") is not None else [])
        for lbl, tip, v in raw:
            out.append(f"<details class=pfold><summary title='{_e(tip)}'>{_e(lbl)}</summary><pre>"
                       + _e(json.dumps(v, indent=1, ensure_ascii=False)) + "</pre></details>")
        if not lb.get("protected"):
            th_ = threshold_stage_form(lb, th_flash)
            th_flash = "" if th_ else th_flash          # said in the block, not again at the top
            out.append(th_)
            out.append(profile_forms(lb, prefill=pre, kept=d.get("form") if form_flash and
                                     d["form"].get("instance") == lb["instance"] else None, flash=form_flash))
        out.append("</details></section>")
    others = [lb for lb in libs if lb["instance"] != cur]
    if others:
        # 1.1.2 (F6-8): every other library one line, its state and a link that shows it here
        rows_ = []
        for lb in others:
            w_, pc_ = profiles_lib_state(lb)
            mw_ = mode_words(lb.get("mode"))
            # ranks-19: a pill that only repeats the mode ("Read only · Read only") is left off
            rows_.append(f"<li><a href='{_e(page_url('/profiles', lib=lb['instance']))}'>{_e(lb['instance'])}</a> "
                         f"<span class=mut>{_e(APP_NAMES.get(lb['app'], lb['app']))} · "
                         f"{_e(mw_)}</span>"
                         + ("" if (stale and w_ == PROFILES_NOT_REREAD) or w_ == mw_ else
                            f" <span class='pill {pc_}'>{_e(w_)}</span>")
                         + "</li>")
        out.append("<section class=pfothers><h2>Other libraries</h2><ul class=pfother>" + "".join(rows_)
                   + "</ul></section>")
    if form_flash and form_flash not in "".join(out):
        out[0] = form_flash             # the library shown has no such form (Read only, or gone): at the top
    if cmp_flash or th_flash:
        out[0] = cmp_flash or th_flash  # no comparison (or thresholds block) drawn to hold it: at the top, as before
    return page("Profiles", "".join(out), current="/profiles")


def fmt_n(v):
    """a whole number with thousands commas (5,200), anything else as it is"""
    return f"{v:,}" if isinstance(v, int) and not isinstance(v, bool) else ("-" if v is None else v)


def managed_cell(lib, what):
    """the Set by Optimizearr column: a short yes with the config's settings in the hover and a link to the
    comparison, or a dash (the line above the table says a dash is left as it is; the settings themselves are in
    Settings Optimizearr sets, below)"""
    if not what:
        return "<span class=mut title='Optimizearr leaves it as it is'>–</span>"
    # P2-4 (1.0.6): it jumps down the page: ↓, not a mark that reads as a fold or a tick
    return (f"<a href='#lib-{_e(lib)}-cmp' title='{_e(str(what)[:300])}'>your settings ↓</a>")


def _onoff(f, k):
    v = f.get(k, "")
    if v in ("", None):
        return None
    if v not in ("on", "off"):
        raise ValueError(f"{key_label(k)}: on, off or blank")
    return v == "on"


def _whole(f, k, lo=0, hi=10 ** 6):
    v = str(f.get(k, "") or "").strip()
    if not v:
        return None
    if not re.match(r"^-?\d{1,7}\Z", v) or not lo <= int(v) <= hi:
        raise ValueError(f"{key_label(k)}: a whole number from {lo} to {hi}")
    return int(v)


def _lines(f, k, most=50):
    out = [x.strip() for x in str(f.get(k, "") or "").splitlines() if x.strip()]
    if len(out) > most or any(len(x) > 200 or any(ord(c) < 32 for c in x) for x in out):
        raise ValueError(f"{key_label(k)}: up to {most} lines of up to 200 characters")
    return out


def _tag_list(f, k="tags"):
    tags = [t.strip() for t in str(f.get(k, "") or "").split(",") if t.strip()]
    if len(tags) > 20 or not all(re.match(r"^[A-Za-z0-9 ._-]{1,60}\Z", t) for t in tags):
        raise ValueError("tags: tag names (letters, digits and . _ -), comma separated")
    return tags


def _mb_min(f, k):
    """a size field of the quality sizes form: blank -> None (left out), "none"/"unlimited" -> "none" (no limit; not
    for min), else MB per minute, 0 to 2000 with at most two decimals"""
    v = str(f.get(k, "") or "").strip().lower()
    if not v:
        return None
    if v in ("none", "unlimited", "no limit"):
        if k == "min":
            raise ValueError("min: a number of MB per minute (0 for none)")
        return "none"
    if not re.match(r"^\d{1,4}(\.\d{1,2})?\Z", v) or float(v) > 2000:
        raise ValueError(f"{k}: MB per minute, 0 to 2000 (or none for no limit)")
    x = float(v)
    return int(x) if x == int(x) else x


def profile_form_edit(f):
    """the Profiles page's form -> a staged profile edit (Service._profile_edit checks it again, then the model)"""
    sec = {"quality": "quality_profiles", "delay": "delay_profiles", "release": "release_profiles",
           "sizes": "quality_sizes", "thresholds": THRESHOLD_SECTION}.get(f.get("section"))
    if not sec:
        raise ValueError("section: quality, sizes, delay or release")
    val = collections.OrderedDict()
    if sec == THRESHOLD_SECTION:
        # 1.1.2 (owner decision 3): the library's score thresholds; a blank field is left as it is
        match = ""
        for k, fld, words in THRESHOLD_FIELDS:
            v = str(f.get(fld, "") or "").strip().replace(",", "")
            if not v:
                continue
            lo, hi = THRESHOLD_RANGE[k]
            if not re.match(r"^-?\d{1,6}\Z", v) or not lo <= int(v) <= hi:
                raise ValueError(f"{words}: a whole number from {lo:,} to {hi:,}")
            val[k] = int(v)
        if not val and f.get("remove") != "1":
            raise ValueError("set at least one of Min score, Upgrade until score and Min upgrade step, or tick "
                             "Back to the defaults")
    elif sec == "quality_sizes":
        match = str(f.get("quality") or "").strip()
        if not match:
            raise ValueError("quality: pick a quality first")
        for k in ("min", "preferred", "max"):
            v = _mb_min(f, k)
            if v is not None:
                val[k] = None if v == "none" else v
        if not val and f.get("remove") != "1":
            raise ValueError("set at least one of min, preferred and max, or tick stop managing")
    elif sec == "quality_profiles":
        match = str(f.get("profile") or "").strip()
        cut = str(f.get("cutoff") or "").strip()
        if cut:
            if len(cut) > 80 or any(ord(c) < 32 for c in cut):
                raise ValueError("cutoff: a quality or group name, up to 80 characters")
            val["cutoff"] = cut
        ua = _onoff(f, "upgrade_allowed")
        if ua is not None:
            val["upgrade_allowed"] = ua
        qs = []
        for line in _lines(f, "qualities", 40):
            if ":" in line:
                g, members = line.split(":", 1)
                ms = [m.strip() for m in members.split(",") if m.strip()]
                if not g.strip() or not ms:
                    raise ValueError(f"qualities: '{line}' is not  Group name: quality, quality")
                qs.append(collections.OrderedDict([("name", g.strip()), ("qualities", ms)]))
            else:
                qs.append(line)
        if qs:
            val["qualities"] = qs
        lg = f.get("language", "")
        if lg:
            if lg not in ("Any", "Original"):
                raise ValueError("language: Any, Original or blank")
            val["language"] = lg
    elif sec == "delay_profiles":
        match = _tag_list(f)
        pp = f.get("preferred_protocol", "")
        if pp:
            if pp not in ("usenet", "torrent"):
                raise ValueError("preferred protocol: usenet or torrent")
            val["preferred_protocol"] = pp
        for k in ("enable_usenet", "enable_torrent", "bypass_if_highest_quality", "bypass_if_above_score"):
            v = _onoff(f, k)
            if v is not None:
                val[k] = v
        for k in ("usenet_delay", "torrent_delay"):
            v = _whole(f, k, 0, 10 ** 6)
            if v is not None:
                val[k] = v
        v = _whole(f, "minimum_score", -10 ** 6, 10 ** 6)
        if v is not None:
            val["minimum_score"] = v
    else:
        match = str(f.get("name") or "").strip()
        en = _onoff(f, "enabled")
        if en is not None:
            val["enabled"] = en
        for k in ("required", "ignored"):
            ls = _lines(f, k)
            if ls:
                val[k] = ls
        ix = str(f.get("indexer") or "").strip()
        if ix:
            if len(ix) > 100 or any(ord(c) < 32 for c in ix):
                raise ValueError("indexer: an indexer's name, up to 100 characters")
            val["indexer"] = None if ix.lower() == "any" else ix
        if str(f.get("tags") or "").strip():
            val["tags"] = _tag_list(f)
    return {"kind": "profile", "instance": f.get("instance"), "section": sec, "match": match,
            "value": None if f.get("remove") == "1" else dict(val)}



def profile_stage_merge(e, base):
    """1.1.2 (R08-1): a profile form's edit with its fields laid over the entry the staged config has (base: the
    library's entry, staged edits included, or None): a field left blank keeps its value. Stop managing (value None)
    stays as it is: the only way to take an entry out"""
    if e.get("value") is None or not isinstance(base, dict):
        return e
    return dict(e, value=_profile_merged(base, e["value"]))


def profile_stage_words(e, base, live_qp=None):
    """the flash after a profile Stage, naming the change: 'Staged: radarr · 1080p · Upgrades yes → no'. e: the
    form's own edit (only the fields it set); base: the entry before (staged config); live_qp: the profile as the Apps check read it (for a value the config didn't
    name). Each field the form set that differs, at most four"""
    sec, m, inst = e.get("section"), e.get("match"), e.get("instance")
    name = (("default (no tags)" if not m else "tags " + ", ".join(m)) if sec == "delay_profiles" else str(m))
    if sec == THRESHOLD_SECTION:
        # 1.1.2 (owner decision 3): live_qp is the library's defaults here (a value the config doesn't name)
        name = "score thresholds"
        if e.get("value") is None:
            return f"Staged: {inst} · {name} · back to the defaults"
    if e.get("value") is None:
        return f"Staged: {inst} · {name} · stop managing it (Radarr/Sonarr's own setting stays)"
    base = base if isinstance(base, dict) else {}
    live_qp = live_qp if isinstance(live_qp, dict) else {}
    bits = []
    for k, v in e["value"].items():
        if k in ("tags", "name"):
            continue
        was = base.get(k)
        if k not in base and sec == THRESHOLD_SECTION and k in live_qp:
            was = live_qp.get(k)
        if k not in base and sec == "quality_profiles" and QP_LIVE_KEY.get(k) in live_qp:
            was = live_qp.get(QP_LIVE_KEY[k])
            was = _live_allowed(live_qp) if k == "qualities" else was
        if _same_json(was, v) and (k in base or sec == THRESHOLD_SECTION):
            continue
        w = _pv(v)
        bits.append(f"{profile_field_words(k)} {_pv(was)} → {w[:60]}" if was is not None or k in base
                    else f"{profile_field_words(k)} → {w[:60]}")
    if not bits:
        # 1.1.2 (S02-R2-02): nothing changed, so it never reads as a stage
        return f"Nothing staged: those are its values already ({inst} · {name})"
    return f"Staged: {inst} · {name} · " + ", ".join(bits[:4])

FIX_REVIEW_ALL = "all"          # /fix/review?area=all: every open problem, area by area, in the Problems tab's order
# M12: every tab has its Review all; the area value of each (letters only, never an area's name) -> its tab
FIX_REVIEW_TABS = {FIX_REVIEW_ALL: "problems", "allsuggestions": "suggestions", "allstorage": "storage"}
FIX_REVIEW_TAB_AREA = {t: a for a, t in FIX_REVIEW_TABS.items()}
# the review card's heading for a whole tab
FIX_REVIEW_TAB_WORDS = {"problems": "Every problem", "suggestions": "Every suggestion", "storage": "Every storage idea"}
if set(FIX_REVIEW_TABS) & set(FIX_AREAS) or set(FIX_REVIEW_TABS.values()) != set(FIX_TABS):
    raise SystemExit("a Review all value must name a tab, and never an area")


def fix_advice_order(rows):
    """a section's rows in suggested order: rows that share their advice first, each group under its one band (in
    the order the advice first appears), then the rows with advice of their own (V5: a shared band never sits
    between a lone row and the next). Advice only notes and staged rows share comes last (1.1.3)"""
    if any(i.get("igroup") for i in rows):
        return list(rows)                 # import check: its kinds stay worst first (each kind has its own band)
    order = list(dict.fromkeys(i["fix"] for i in rows))
    n = collections.Counter(i["fix"] for i in rows)
    # a group with a row to act on comes first (MEDIA-7: also in a list that otherwise needs nothing from the owner)
    asks = {i["fix"] for i in rows if not i.get("info") and not i.get("staged") and not fix_row_fact(i)}
    return sorted(rows, key=lambda i: (i["fix"] not in asks, n[i["fix"]] < 2, order.index(i["fix"])))


FIX_GROUP_MIN = 2                 # a group of one stays a normal row
FIX_GROUP_SHOWN = 200             # member rows a group row's fold lists


def fix_seen_before(it, seen):
    """was this To fix row there on the last scan (seen: that scan's ids)? Under its own id, an id it had before
    (N8's "was"), or, for a group row, as one of its titles: a regrouped row never alerts as new again"""
    if it.get("id") in seen:
        return True
    return any(w in seen for w in list(it.get("was") or ()) + list(it.get("members") or ()))


def fix_first_seen(it, first):
    """when a scan first met this To fix row ("first": {id: time}, kept a week; None: before that, or in its list's
    baseline). Under an earlier id of its own too; a group row as its newest title"""
    first = first if isinstance(first, dict) else {}
    ts = [first[i] for i in [it.get("id"), *(it.get("was") or ()), *(it.get("members") or ())]
          if isinstance(first.get(i), str)]
    return max(ts) if ts else None


def new_to_fix_words(by, first):
    """the "new to fix" alert's line: how many rows in each list, and the first few by name"""
    return "; ".join(f"{k}: {v}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])) + ". First: " + \
        "; ".join(str(x) for x in list(first)[:3]) + "."


def text_id(text):
    """a short, steady id for a problem told apart by its words"""
    return hashlib.sha1(str(text).encode("utf-8", "replace")).hexdigest()[:10]


def fix_group_key(it):
    """a row's advice band, as a short key for "Select all N in this group" (?select_all=<area>:<key>): page-only,
    never stored, so it may follow the words (a band is the rows that share their advice)"""
    return "g" + hashlib.sha1(str(it.get("fix") or "").encode("utf-8", "replace")).hexdigest()[:8]


def fix_group_rows(items, cfg, state):
    """1.0.8 (building block 3): rows that stand for one thing in N places become one group row, counted once, their
    rows kept (ids unchanged: Hide, the gates and the journal still name them) and listed in the group row's fold.
    A row joins the group its "gspec" names unless it is hidden, resolved, staged, a note or filed as fine (those stay
    rows of their own); a group of one stays a normal row. state(row): fix_items' hidden and new for the group row.
    -> items with each group row before its first member; members get "grouped" (the group row's id) and "info" (a
    note: not counted, never alerting)"""
    by = collections.OrderedDict()
    for it in items:
        gs = it.get("gspec")
        if isinstance(gs, dict) and isinstance(gs.get("id"), str) and gs["id"] and \
                (not it.get("ignored") or it.get("ignored_with_group")) and \
                not it.get("resolved") and not it.get("staged") and not it.get("info") and not it.get("filed"):
            by.setdefault(gs["id"], []).append(it)
    first = {}
    for gid, ms in by.items():
        if any(m.get("ignored_with_group") for m in ms):
            # a group hidden with its members: only those members make it up; a title that joined since is a row of
            # its own, never hidden unseen
            ms[:] = [m for m in ms if m.get("ignored_with_group")]
        if len(ms) < FIX_GROUP_MIN:
            continue
        g = fix_group_row(gid, ms, cfg)
        if not g:
            continue
        state(g)
        for m in ms:
            m["grouped"], m["info"] = gid, True
        first[id(ms[0])] = g
    if not first:
        return items
    out = []
    for it in items:
        if id(it) in first:
            out.append(first[id(it)])
        out.append(it)
    return out


def group_detail(details):
    """a group row's one detail line from its members' (in order, repeats gone): one when they agree; "0.21 GB/h to 0.3
    GB/h; TAoE is usually 0.74 GB/h…" when only their first part differs (a size row's own number); else the first two
    and +N more"""
    if len(details) <= 1:
        return details[0] if details else ""
    heads, tails = zip(*[(d.split("; ", 1) + [""])[:2] for d in details])
    if len(set(tails)) == 1 and tails[0]:
        def num(h):
            m_ = re.match(r"[0-9.]+", h)
            try:
                return float(m_.group(0)) if m_ else 0.0
            except ValueError:
                return 0.0
        hs = sorted(heads, key=num)
        return f"{hs[0]} to {hs[-1]}; {tails[0]}"
    return "; ".join(details[:2]) + (f"; +{len(details) - 2} more" if len(details) > 2 else "")


# what the upgrade search does with a title marked for replacement (Service.mark_state): one, several
MARK_STATE_WORDS = (("waits", ("waits for the upgrade search", "wait for the upgrade search")),
                    ("held", ("is held (its row says why)", "are held (each row says why)")),
                    ("off", ("waits until the upgrade search is turned on", "wait until the upgrade search is turned on")))


def fix_group_row(gid, ms, cfg=None):
    """one group row from its member rows (fix_group_rows): its words by the group's kind, the members' ids, and, when
    every member has Let the upgrade search replace…, one button for them all: the same gate (REPLABEL_POST), named by
    the group row's id, which the service turns back into its members' ids from its own To fix list (fix_group_members)"""
    gs = ms[0]["gspec"]
    kind = gs.get("kind")
    n = len(ms)
    libs = list(dict.fromkeys(str(m.get("library")) for m in ms if m.get("library")))
    g = {"id": gid, "area": ms[0]["area"], "library": ", ".join(libs) or None, "what": "", "detail": "",
         "fix": ms[0].get("fix") or "", "cmd": None, "link": None, "overlay": None,
         "members": [m["id"] for m in ms], "gkind": kind}
    # the members' earlier ids (1.0.7 forms) too: a group of rows the last 1.0.7 scan saw under their old ids is not
    # "new to fix" after the upgrade (fix_seen_before reads "was")
    was = list(dict.fromkeys(w for m in ms for w in (m.get("was") or ()) if isinstance(w, str) and w))
    if was:
        g["was"] = was
    if any(str(m.get("hide_for") or "").startswith(HIDE_SET) for m in ms):
        g["hide_sets"] = True               # its titles' Hides are for the files they have now (fix_tied)
    details = list(dict.fromkeys(str(m.get("detail") or "") for m in ms if m.get("detail")))
    if kind == "first-tip":
        who = str(gs.get("who") or "")
        g["what"] = f"{plural(n, 'title')}: {who} is in the file, just not first"
        # 1.1.3 (G-05): how many of them wait for the upgrade search already
        # (TRUTH-2) and how many it holds, or none while it is off: mark_state is each row's own answer
        done = collections.Counter(m.get("mark_state") or "waits" for m in ms if isinstance(m.get("marked"), list)
                                   and m["marked"][0] >= m["marked"][1])
        if done:
            said = [f"{done[k]} {w[done[k] != 1]}" for k, w in MARK_STATE_WORDS if done[k]]
            g["detail"] = f"{sum(done.values())} of them already marked for replacement: {', '.join(said)}"
        g["fix"] = LANG_NOT_FIRST_FIX.format(who=who, how=lang_server_how(cfg or {}, who))
        g["members_noun"] = "title"
    elif kind == "first-legacy":
        who = str(gs.get("who") or "") or "the original language"
        g["what"] = f"{plural(n, 'title')}: {who} is in the file, just not first"
        g["detail"] = "legacy-labeled files"
        g["members_noun"] = "title"
    elif kind == "episodes":
        g["what"] = f"{gs.get('title') or ms[0].get('what')} · {plural(n, 'episode')}"
        g["detail"] = group_detail(details)
        g["link"], g["members_noun"] = ms[0].get("link"), "episode"
        if gs.get("igroup"):
            g["igroup"] = gs["igroup"]
        ref = fix_ref(ms[0])
        if ref:
            g["ref"] = ref
        if any(isinstance(x, dict) and x.get("do") == "delete-file" for m in ms for x in m.get("acts") or ()):
            # 1.1.3 (FIX-4): Replace file… acts on one file, so a season's row has none: where it is, said
            g["fix_each"] = g["fix"]
            g["fix"] += (" This row is a whole season: the buttons for one file are on each episode. Press See the episodes, or open "
                         "the title.")
    elif kind == "libraries":
        g["what"] = f"{ms[0].get('what')} · in {plural(n, 'library', 'libraries')}"
        g["detail"] = details[0] if details else ""
        g["members_noun"] = "library"
        if isinstance(gs.get("fix"), str) and gs["fix"]:
            g["fix"] = gs["fix"]            # 1.1.1: words for every library of the group, not the first one's
        for k in ("why", "exact", "ext", "means"):
            if ms[0].get(k):
                g[k] = ms[0][k]
    else:
        return None
    if any(m.get("legacy") for m in ms):
        g["legacy"] = True
    gates = [m.get("gate") for m in ms]
    if all(isinstance(x, dict) and x.get("action") == REPLABEL_POST for x in gates):
        k = sum(_int(m.get("replabel_n")) or 1 for m in ms)
        g["gate"] = {"action": REPLABEL_POST, "fields": {"id": gid}, "cls": "",
                     "label": (f"Let the upgrade search replace the first {REPLABEL_MAX}…" if k > REPLABEL_MAX else
                               f"Let the upgrade search replace these {k}…")}
        g["replabel_n"] = k
    elif kind == "first-tip" and any(isinstance(x, dict) and x.get("action") == REALLOW_POST for x in gates):
        # 1.1.2 (74): the members in Managed libraries with real-group files have Let the upgrade search find a copy
        # with English first… (relabel-real's not-first): one button for the group, named by the group row's id (the
        # service takes its members from its own list; a member of a Read only library is left out, and its confirm
        # says why)
        who = str(gs.get("who") or "") or "your language"
        k = sum(_int(m.get("realow_n")) or 1 for m in ms
                if isinstance(m.get("gate"), dict) and m["gate"].get("action") == REALLOW_POST)
        # 1.1.2 live review (core-4): the button's number is never set beside the row's own without saying which is
        # which: "for 5 of these 25" when only some can (a Read only library, a legacy label), short enough to show
        lbl = (f"Let the upgrade search find copies with {who} first for the first {REALLOW_MAX}…"
               if k > REALLOW_MAX else realow_lang_gate(gid, k, who)["label"])
        if k < len(ms):
            lbl = f"Find copies with {who} first for {min(k, REALLOW_MAX)} of these {len(ms)}…"
        g["gate"] = {"action": REALLOW_POST, "fields": {"id": gid}, "cls": "", "label": lbl}
        g["realow_n"] = k
        g["fix"] += LANG_REALOW_FIX.format(who=who).replace("this copy", "these copies").replace(
            "a whole new copy", "whole new copies").replace("the new copy may", "a new copy may")
    return g


def fix_row_fact(i):
    """1.1.3: a row that is true and needs nothing from the owner (FIX_FACT_AREAS): shown with its buttons, never
    counted; one that does need the owner ("needs_you") counts as any other row"""
    return i.get("area") in FIX_FACT_AREAS and not i.get("needs_you")


def fix_row_open(i):
    """a To fix row still there to look at: not hidden, not resolved since the scan, not staged, not a note"""
    return not i.get("ignored") and not i.get("resolved") and not i.get("staged") and not i.get("info")


def fix_row_live(i):
    """a To fix row that counts: open, and not a list that needs nothing from you (fix_row_fact). The tab counts and
    Review one by one's cards both use this, so "Review all N" opens N cards"""
    return fix_row_open(i) and not fix_row_fact(i)


def fix_review_rows(items, area):
    """one area's open rows in the order the To fix page shows them (grouped by advice); area "all" (or another
    FIX_REVIEW_TABS value): every area's of that tab, in the tab's order"""
    areas = (area,)
    if area in FIX_REVIEW_TABS:
        # 1.3.0 (F2-7): the sections in the order the tab shows them (fix_area_rank), not the one they are written in
        tab = FIX_REVIEW_TABS[area]
        counts, _t, old, _o, _s = fix_tab_numbers(items)
        old = set(old) | old_fix_areas({i["area"]: 1 for i in items if not i.get("ignored")}, JOB_INFO_FN)
        areas = sorted(FIX_TABS[tab][1], key=lambda a: fix_area_rank(tab, a, counts, old))
    out = []
    for a in areas:
        # 1.1.3: a list that isn't counted is reviewed on its own page only, never in a tab's "Review all N"
        out += fix_advice_order([i for i in items if i["area"] == a and (fix_row_open(i) if a == area else
                                                                          fix_row_live(i))])
    return out


# the review page's heading: the name of the link that opens it. The card under it names the area, so a long
# "Review: <area>" never pushes the About chip onto a line of its own on a phone (round 26, D12)
REVIEW_H1 = "Review one by one"


def review_row_id(it):
    """a review card's row in its Next and Previous links: a short digest, so no title is in an address"""
    return hashlib.sha256(str(it.get("id")).encode("utf-8", "replace")).hexdigest()[:12]


def review_at(rows, i, after="", before="", did="", row=""):
    """1.2.7: which card a review link opens. after / before: the row it was pressed on (review_row_id). While that row
    is there, the one after (or before) it; once it is gone (hidden, or fixed since), Next's place holds the next row.
    1.2.8: did: the row just answered, the same way. row: that very card (a refusal, Cancel). The rows keep the list's
    order and none is passed over: a label on a row says what was done to its title, not that this row was looked at"""
    for k, r in enumerate(rows):
        if row and review_row_id(r) == row:
            return k
        if review_row_id(r) in (after or "-", did or "-"):
            return k + 1
        if before and review_row_id(r) == before:
            return max(0, k - 1)
    return max(0, i - 1) if after else i


def review_waiting(rows, sent=None, seen=()):
    """1.2.8: the places of a review's rows that have no answer yet. seen: the rows a review card's own button answered
    (Service.review_seen), by review_row_id and never by title: one title can have a row for each file. A command that
    failed since, or a row still found after the fix, waits again"""
    out = []
    for k, r in enumerate(rows):
        label, done = fix_done_html(r, sent)
        if review_row_id(r) not in seen or (label and not done):
            out.append(k)
    return out


def render_fix_review(items, area, i=0, ov=None, arrs=None, libs=None, note="", err="", done=False, after="", before="",
                      did="", row="", sent=None, seen=()):
    """/fix/review: one To fix row at a time, as a full card with all its buttons, and Previous / Hide / Next with a
    progress bar. Writes nothing itself (Hide is the usual /fix/ignore: the service's own state). area "all": every
    open problem, one after another. 1.2.8 (X2-1): an answer goes on to the next card, with what was done above it (did);
    a row whose title got a command carries the list's label (sent: commands_sent). i None (the link that opens a review):
    the first row that has no answer yet (seen: review_waiting)"""
    rows = fix_review_rows(items, area)
    wait = review_waiting(rows, sent, seen)
    if i is None:
        i = wait[0] if wait else 0
    every = area in FIX_REVIEW_TABS
    lbl = FIX_REVIEW_TAB_WORDS[FIX_REVIEW_TABS[area]] if every else FIX_AREAS.get(area, area)
    back_list = f"/fix?tab={FIX_REVIEW_TABS[area]}" if every else f"/fix?area={area}"
    out = [flash_html(note, err)]
    i = review_at(rows, i, after, before, did, row)
    if not rows or (i >= len(rows) if after or did else done and i >= len(rows) - 1):
        said = (f"All {plural(len(rows), 'row')} reviewed." if (done or after or did) and rows else "Nothing left to review here.")
        n_ = len(rows) - len(wait)
        said += (f" {n_:,} of them {'was' if n_ == 1 else 'were'} answered a short time ago and {'leaves' if n_ == 1 else 'leave'} the "
                 "list once the next check finds nothing." if n_ else "")
        said += f" {len(wait):,} {'has' if len(wait) == 1 else 'have'} no answer yet." if n_ and wait else ""
        out.append(f"<section class=ok><h2>{_e(lbl)}</h2><p>{_e(said)}</p><p>"
                   + (f"<a class=btn href='/fix/review?area={_e(area)}&amp;i={wait[0] if wait else 0}'>"
                      f"{'Go to the first without an answer' if wait else 'Look at them again'}</a> " if n_ else "") +
                   f"<a class=btn href='{_e(back_list)}'>Back to the list</a></p></section>")
        return page("Review", "".join(out), h1=REVIEW_H1, current="/fix")
    i = min(max(0, i), len(rows) - 1)
    it = rows[i]
    ref = fix_ref(it)
    me = review_row_id(it)
    what = (title_link(it["what"], ref[0], ref[1], libs, frm="review", row=review_row_param(area, i, me)) if ref else
            _e(it["what"]))
    files = ""
    if isinstance(it.get("files"), list) and it["files"]:
        fl = it["files"]
        noun = it.get("files_noun") if it.get("files_noun") in FILES_NOUNS else "file"
        files = (f"<details open><summary>{plural(len(fl), noun, FILES_NOUNS[noun])}</summary><ul>" +
                 "".join(f"<li>{fix_file_li(f)}</li>" for f in fl[:FILES_SHOWN]) +
                 (f"<li class=mut>… and {len(fl) - FILES_SHOWN} more</li>" if len(fl) > FILES_SHOWN else "") +
                 "</ul></details>")
    last = i + 1 >= len(rows)
    label = fix_done_html(it, sent)[0]
    back = f"/fix/review?area={area}&i={i}&row={me}"
    if isinstance(it.get("gate"), dict):         # 1.3.0 (X2-4): Set to 1080p… and its kin come back to this card (gate_back)
        it = dict(it, gate=dict(it["gate"], fields=dict(it["gate"].get("fields") or {}, back=back)))
    nxt = f"/fix/review?area={area}&i={i + 1}&after={me}"
    # the bar: the row's main answer, Hide for now and Next, always in view on a phone; the rest is above it
    main, more = fix_actions(it, ov, arrs, back, flat="bar",
                             fine=looks_fine_form(it, {"review": area, "i": i}, "pri rowpri"))
    nav, hides = [], []
    if i > 0:
        nav.append(f"<a class='btn prev' href='/fix/review?area={_e(area)}&amp;i={i - 1}&amp;before={me}' "
                   "aria-label=Previous>‹<span> Previous</span></a>")
    nav.append(main)
    if it["area"] != "problem":
        for days, words in (("30", "Hide 30 days"), ("forever", {"set": "Hide until something new",
                                                               "file": "Hide until a new import"}.get(fix_tied(it), "Hide for good"))):
            if days == "forever" and it.get("judge"):
                continue                 # Looks fine is that very answer
            hides.append(post_form("/fix/ignore", {"id": it["id"], "days": days, "review": area, "i": i}, words,
                                   aria=f"{words}: {str(it['what'])[:120]}"))
        nav.append(hides.pop(0))
    # the row's own button (Import…, Search…) is the one primary on the card; moving on is a plain button
    nav.append(f"<a class='btn nav next' href='{_e(nxt)}'>{'Next ›' if not last else 'Done'}</a>")
    pills = (" <span class='pill p-find'>new</span>" if it.get("new") else "")
    means = f"<p class=means>What it means: {_e(it['means'])}</p>" if it.get("means") else ""
    # the same lines the list's row shows: its why (the file it is about), the "also" link and its steps
    means = "".join(f"<p class=mut>{_e(w)}</p>" for w in _strs(it.get("why"))) + means
    if isinstance(it.get("also"), str) and it["also"].startswith("/fix?"):
        means += f"<p class=mut><a href='{_e(it['also'])}'>See it under Audio language →</a></p>"
    if it.get("play"):
        means += (f"<p class=mut>{play_links_html(it)}. If the page doesn't open, open "
                  f"{_e(' or '.join(n for n, _ in it['play']))} yourself and search for the title.</p>")
    where = f"<p class=mut>{_e(FIX_AREAS.get(it['area'], it['area']))}</p>" if every else ""
    if it.get("arr_says"):
        means += f"<p class='mut arrsays'>{_e(it.get('arr_app') or arr_word(it.get('library')))} says: {_e(str(it['arr_says'])[:300])}</p>"
    out.append(f"<p class=arealinks2><a href='{_e(back_list)}'>← Back to the list</a></p>")
    out.append(f"<section class='card rvcard'><h2>{_e(lbl)} <span class=mut>{i + 1} of {len(rows)}</span></h2>"
               f"<progress class=rvp value={i + 1} max={len(rows)} aria-label='{i + 1} of {len(rows)}'></progress>"
               f"{where}<h3>{kind_tag(it)}{' ' if it.get('kind') else ''}{what}{legacy_tag() if it.get('legacy') else ''}{pills}</h3>"
               + (f"<div class=rvdone>{label}</div>" if label else "") +
               f"<p class=mut>{_e(it.get('library') or '')}{' · ' if it.get('library') and it.get('detail') else ''}"
               f"{_e(plural_fix(it.get('detail')))}{' · ' + fix_titles_html(it, libs) if it.get('titles') else ''}"
               f"</p>{means}"
               + (f"<div class=path>{_e(it['path'])}</div>" if it.get("path") else "")
               + f"<div class=howto><div><p><b>What to do:</b> {fix_advice_html(it.get('fix'))}</p>"
                 f"{fix_steps_html(it.get('steps'), flat=True)}{fix_area_cmd(it.get('area'), it.get('fix'))}</div></div>{files}"
               + fix_cmd_html(it.get("area"), it.get("cmd"))
               + stage_hint_html(it)
               + (f"<div class='acts rvacts'>{more}{''.join(hides)}</div>" if more or hides else "")
               + f"<div class='acts revnav'>{''.join(nav)}</div></section>")
    # M13: one way back (the link above the card); and where a hidden row is found again
    hid_url = page_url("/fix", tab=FIX_REVIEW_TABS[area], ignored="1") if every else page_url("/fix", area=area,
                                                                                            ignored="1")
    out.append("<p class='mut rvnote'>An answer goes on to the next card. Next leaves the row as it is. Hide takes it off To fix (for 30 days, or for "
               f"good). Hidden rows are listed under <a href='{_e(hid_url)}'>Hidden</a> on To fix, each with Show "
               "again.</p>")
    # each card its own tab title, so Next is heard as a new page
    return page("Review", "".join(out), h1=REVIEW_H1, current="/fix",
                doc_title=f"{lbl} {i + 1} of {len(rows)} · Review")


# the config review's severity words -> their pill (kind_tag)
CONFIG_REVIEW_PILLS = {"problem": "p-warn", "worth a look": "p-note", "new option": "p-rec"}


def kind_tag(it):
    """a To fix row's kind: Storage ideas' finding ("stored twice", "not in any arr") as the blue state pill, never
    boxed like code (round 26, D13); another kind (a rule's name) as its tag"""
    if not it.get("kind"):
        return ""
    if it["kind"] in (*STORAGE_KINDS.values(), *UNTRACKED_KIND.values()):
        return f"<span class='pill p-note'>{_e(it['kind'])}</span>"
    if it.get("area") == "config" and it["kind"] in CONFIG_REVIEW_PILLS:
        # 1.1.1: the config review's severity, as a pill (amber problem, blue worth a look, new option)
        return f"<span class='pill {CONFIG_REVIEW_PILLS[it['kind']]}'>{_e(it['kind'])}</span>"
    return f"<span class=kind>{_e(it['kind'])}</span>"


