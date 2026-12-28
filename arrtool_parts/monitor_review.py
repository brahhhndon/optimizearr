# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= monitor review (1.1.1, plan item A9; only reads)
# Two To fix lists, worked out by the audit from what it reads anyway (titles, profiles, scored files) plus the arr's
# grab history for the titles of the first list:
#   low:  unmonitored titles (a Radarr movie; a Sonarr season of an unmonitored series or an unmonitored season) whose
#         files score MONITOR_REVIEW_GAP or more under the profile's until score (cutoffFormatScore), on a profile with
#         Upgrades Allowed on. Left out as settled on purpose: Keep profiles (or Upgrades Allowed off), titles in
#         overlay.json's Keep or Efficient list, and titles whose files are mostly (COMPACT_SHARE) one compact group
#         (COMPACT_TIERS) that were picked by hand (the arr's history: data.releaseSource InteractiveSearch, as the
#         upgrade search's hand-picked guard reads it, HANDPICKED_SOURCES).
#   done: monitored titles whose every file scores at least the until score AND meets the profile's quality cutoff,
#         so neither the arr nor the upgrade search would replace them. Radarr: the movie. Sonarr: a complete season
#         (every episode has a file), never a continuing series' last season or a season with an episode still to
#         air; the whole series only when it has ended and every season is done.
# Specials (season 0) are left out of both. Protected libraries are read too: their rows offer the single
# Monitor… / Unmonitor…, which acts on any library in the config (docs/write-gates.md). Nothing here writes to an app;
# monitor-review.json is the only file written (by cmd_audit).
MONITOR_REVIEW_FILE = "monitor-review.json"
MONITOR_REVIEW_GAP = 500          # "well under": at least this many points under the until score
MONITOR_REVIEW_ROWS_MAX = 300     # rows a library keeps in each list (the counts say how many there are)
MONITOR_REVIEW_HISTORY_MAX = 600  # grab-history reads a library a run (one a title or season of the low list)
# the upgrade search's own words for these (sweep.py): its compact ranks, "mostly" share and hand-picked sources
MONITOR_REVIEW_COMPACT = COMPACT_TIERS
MONITOR_REVIEW_MOSTLY = COMPACT_SHARE


def _mr_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def profile_quality_ranks(profile):
    """-> ({quality id: rank}, the cutoff's rank or None) for one quality profile: its items run lowest first, a group
    sharing one rank. An allowed quality only; the cutoff may name a quality or a group"""
    ranks, cut = {}, None
    cutoff = (profile or {}).get("cutoff")
    for i, it in enumerate((profile or {}).get("items") or []):
        if not isinstance(it, dict):
            continue
        if isinstance(it.get("items"), list) and it["items"]:
            if it.get("id") is not None and it.get("id") == cutoff:
                cut = i
            for sub in it["items"]:
                q = (sub.get("quality") or {}) if isinstance(sub, dict) else {}
                if _mr_int(q.get("id")) is not None and it.get("allowed") is not False:
                    ranks[q["id"]] = i
            continue
        q = it.get("quality") or {}
        qid = _mr_int(q.get("id"))
        if qid is None:
            continue
        if it.get("allowed") is not False:
            ranks[qid] = i
        if qid == cutoff:
            cut = i
    return ranks, cut


def _mr_quality(f):
    q = ((f or {}).get("quality") or {}).get("quality") or {}
    return _mr_int(q.get("id")), str(q.get("name") or "")


def _mr_group_tiers(model):
    """{group name lower case: x265 rank key}"""
    out = {}
    for k, t in (model.d.get("x265_tiers") or {}).items():
        for g in (t.get("names") or []) if isinstance(t, dict) else []:
            out.setdefault(str(g).lower(), k)
    return out


def _mr_main_group(files, tiers):
    """-> (the most common stored release group, its x265 rank key or "", how many of the files it holds)"""
    c = collections.Counter(str(f.get("releaseGroup") or "").strip() for f in files)
    if not c:
        return "", "", 0
    g, n = c.most_common(1)[0]
    return g, tiers.get(g.lower(), "") if g else "", n


def _mr_grabs(cli, app, item, season=None):
    """-> (picked by hand, automatic, unknown) grab counts from the arr's history for one title (a Sonarr season)"""
    if app == "radarr":
        h = cli.get(f"/history/movie?movieId={item}&eventType=1")
    else:
        h = cli.get(f"/history/series?seriesId={item}&seasonNumber={season}&eventType=1")
    h = h.get("records") if isinstance(h, dict) else h
    hand = auto = unknown = 0
    for r in h if isinstance(h, list) else []:
        if not isinstance(r, dict) or r.get("eventType") not in ("grabbed", 1):
            continue
        src = str((r.get("data") or {}).get("releaseSource") or "")
        if src in HANDPICKED_SOURCES:
            hand += 1
        elif src:
            auto += 1
        else:
            unknown += 1
    return hand, auto, unknown


def _mr_scored(files):
    """the files' scores, or None when one of them has none (Sonarr 3, or a record the arr didn't score)"""
    sc = [_mr_int(f.get("customFormatScore")) for f in files]
    return None if not sc or any(s is None for s in sc) else sc


def _mr_meets(files, ranks, cut):
    """every file's quality at or past the profile's cutoff (a quality the profile doesn't allow: no)"""
    if cut is None:
        return False
    for f in files:
        qid, _ = _mr_quality(f)
        if qid is None or ranks.get(qid) is None or ranks[qid] < cut:
            return False
    return True


def _mr_lowest_quality(files, ranks):
    worst = min(files, key=lambda f: ranks.get(_mr_quality(f)[0], -1))
    return _mr_quality(worst)[1]


def monitor_review(model, name, cli, app, items=None, profiles=None, file_lists=None):
    """the two monitor lists of one library (see the top of this file) -> {"app", "low", "done", "counts", ...}.
    items / profiles / file_lists: what the audit already read ({seriesId: /episodefile list} for Sonarr,
    {movieId: scored /moviefile record} for Radarr); anything missing is read here. Only reads"""
    if app not in ("radarr", "sonarr"):
        return None
    items = items if isinstance(items, list) else cli.get("/movie" if app == "radarr" else "/series") or []
    profiles = profiles if isinstance(profiles, list) else cli.get("/qualityprofile") or []
    profs = {p.get("id"): p for p in profiles if isinstance(p, dict)}
    tiers = _mr_group_tiers(model)
    # the caller's dict is filled in place: the audit's Efficient check (efficient_refusals) reads the same records
    file_lists = file_lists if isinstance(file_lists, dict) else {}
    if app == "radarr":
        want = [it["id"] for it in items if isinstance(it, dict) and it.get("hasFile") and
                _mr_int(it.get("id")) is not None and it["id"] not in file_lists]
        for i in range(0, len(want), 200):
            for f in cli.get("/moviefile?" + "&".join(f"movieId={x}" for x in want[i:i + 200])) or []:
                if isinstance(f, dict) and f.get("movieId") is not None:
                    file_lists[f["movieId"]] = f
    counts = collections.Counter()
    low, done = [], []
    for it in items:
        if not isinstance(it, dict) or _mr_int(it.get("id")) is None:
            continue
        p = profs.get(it.get("qualityProfileId"))
        if not isinstance(p, dict):
            continue
        until = _mr_int(p.get("cutoffFormatScore"))
        pname = str(p.get("name") or "")
        if until is None:
            continue
        settled = (variant_of(pname) == "Keep" or p.get("upgradeAllowed") is False)
        ov = _overlay_variant(model, name, app, it, any_keep=True) if getattr(model, "o", None) is not None else None
        ranks, cut = profile_quality_ranks(p)
        base = {"item": it["id"], "title": str(it.get("title") or "")[:200], "year": _mr_int(it.get("year")),
                "profile": pname[:100], "until": until}
        if app == "radarr":
            f = file_lists.get(it["id"]) if it.get("hasFile") else None
            units = [(None, [f] if isinstance(f, dict) else [], bool(it.get("monitored")), True, None)]
        else:
            if app == "sonarr" and it.get("id") not in file_lists:
                file_lists[it["id"]] = cli.get(f"/episodefile?seriesId={it['id']}") or []
            by = collections.defaultdict(list)
            for f in file_lists.get(it["id"]) or []:
                if isinstance(f, dict) and _mr_int(f.get("seasonNumber")):
                    by[f["seasonNumber"]].append(f)
            units = []
            for s in it.get("seasons") or []:
                sn = _mr_int((s or {}).get("seasonNumber"))
                if not sn:
                    continue                   # specials stay out of both lists
                units.append((sn, by.get(sn) or [], bool(it.get("monitored")) and s.get("monitored") is not False,
                              s.get("monitored") is not False, s.get("statistics") or {}))
        # ---- low: unmonitored, files well under until
        for sn, files, on, season_on, _st in units:
            if on or not files:
                continue
            sc = _mr_scored(files)
            if sc is None or min(sc) > until - MONITOR_REVIEW_GAP:
                continue
            if settled:
                counts["low_keep"] += 1
                continue
            if ov not in (None, "Standard", "Lossless"):        # Keep, Efficient or one of the owner's styles
                counts["low_overlay"] += 1
                continue
            g, tier, gn = _mr_main_group(files, tiers)
            row = dict(base, season=sn, score=min(sc), files=len(files), group=g[:60], tier=tier,
                       share=round(gn / len(files), 2))
            if app == "sonarr":
                row["series_on"] = bool(it.get("monitored"))
                row["season_on"] = season_on
                if not it.get("monitored"):
                    # monitoring the series also turns on its seasons whose own flag is on
                    row["also_on"] = sorted(x[0] for x in units if x[0] != sn and x[3])[:40]
            low.append(row)
        # ---- done: monitored, every file at until and past the quality cutoff, nothing left to download
        if settled or app == "radarr" and not it.get("hasFile"):
            continue
        ok_units = []
        for sn, files, on, _season_on, st in units:
            sc = _mr_scored(files) if files else None
            good = bool(sc is not None and min(sc) >= until and _mr_meets(files, ranks, cut))
            if app == "sonarr":
                total = _mr_int(st.get("totalEpisodeCount")) or 0
                have = _mr_int(st.get("episodeFileCount")) or 0
                good = good and total > 0 and have >= total and not st.get("nextAiring")
            ok_units.append((sn, files, on, good, sc))
        if app == "radarr":
            sn, files, on, good, sc = ok_units[0]
            if on and good:
                done.append(dict(base, season=None, score=min(sc), files=len(files),
                                 quality=_mr_lowest_quality(files, ranks), cutoff_quality=_mr_cutoff_name(p)))
            continue
        ended = str(it.get("status") or "").lower() == "ended"
        if ended and it.get("monitored") and ok_units and all(u[3] for u in ok_units):
            fs = [f for u in ok_units for f in u[1]]
            done.append(dict(base, season=None, whole=True, seasons=len(ok_units),
                             score=min(min(u[4]) for u in ok_units), files=len(fs), quality=_mr_lowest_quality(fs, ranks), cutoff_quality=_mr_cutoff_name(p)))
            continue
        last = max((u[0] for u in ok_units), default=None)
        for sn, files, on, good, sc in ok_units:
            if not on or not good:
                continue
            if not ended and sn == last:
                counts["done_last_season"] += 1     # a continuing series' last season may still get episodes
                continue
            done.append(dict(base, season=sn, score=min(sc), files=len(files),
                             status="ended" if ended else "continuing", quality=_mr_lowest_quality(files, ranks), cutoff_quality=_mr_cutoff_name(p)))
    # how each low title was grabbed: the arr's history, compact groups first (they decide what is left out)
    low.sort(key=lambda r: (r.get("tier") not in MONITOR_REVIEW_COMPACT, r["score"] - r["until"]))
    reads, kept = 0, []
    # Radarr: the upgrade search's grab history cache (sweep-provenance.json) answers without a read when it holds the
    # movie: one import per movie file, with its grab's releaseSource ("manual" for a manual import)
    try:
        cache = load_provenance(model).get(name) if app == "radarr" else None
    except Exception:                          # noqa: BLE001  no cache: the reads below answer
        cache = None
    pidx = provenance_index(cache) if isinstance(cache, dict) and cache.get("app") == app else {}
    for r in low:
        hit = pidx.get(str(r["item"])) if pidx else None
        if hit:
            srcs = [e[2] for e in hit]
            r["hand"] = sum(1 for x in srcs if x in HANDPICKED_SOURCES or x == "manual")
            r["auto"] = sum(1 for x in srcs if x and x not in HANDPICKED_SOURCES and x != "manual")
            r["unknown"] = sum(1 for x in srcs if not x)
        elif reads < MONITOR_REVIEW_HISTORY_MAX:
            reads += 1
            try:
                r["hand"], r["auto"], r["unknown"] = _mr_grabs(cli, app, r["item"], r.get("season"))
            except Exception:                  # a side read: the row says it wasn't read
                r["history"] = False
        else:
            r["history"] = False
        if r.get("tier") in MONITOR_REVIEW_COMPACT and r.get("share", 0) >= MONITOR_REVIEW_MOSTLY and \
                r.get("hand", 0) > 0 and r.get("hand", 0) >= r.get("auto", 0):
            counts["low_handpicked_compact"] += 1
            continue
        kept.append(r)
    kept.sort(key=lambda r: (r["score"] - r["until"], r["title"].lower(), r.get("season") or 0))
    done.sort(key=lambda r: (r["title"].lower(), r.get("season") or 0))
    return {"app": app, "protected": bool(model.protected(name)), "gap": MONITOR_REVIEW_GAP,
            "low_count": len(kept), "done_count": len(done),
            "low": kept[:MONITOR_REVIEW_ROWS_MAX], "done": done[:MONITOR_REVIEW_ROWS_MAX],
            "left_out": {k: v for k, v in sorted(counts.items())}, "history_capped": reads >= MONITOR_REVIEW_HISTORY_MAX
            and len(low) > MONITOR_REVIEW_HISTORY_MAX}


def _mr_cutoff_name(p):
    cutoff = (p or {}).get("cutoff")
    for it in (p or {}).get("items") or []:
        if not isinstance(it, dict):
            continue
        if isinstance(it.get("items"), list) and it["items"] and it.get("id") == cutoff:
            return str(it.get("name") or "")[:60]
        q = it.get("quality") or {}
        if q.get("id") == cutoff and not it.get("items"):
            return str(q.get("name") or "")[:60]
    return ""


def monitor_review_lines(name, res):
    """audit's report lines for one library's monitor review"""
    if not res:
        return []
    lo = res.get("left_out") or {}
    out = [f"- monitor review: {res['low_count']} unmonitored title(s) or season(s) {res['gap']}+ under the until "
           f"score; {res['done_count']} monitored at the until score and the quality cutoff"]
    left = [f"{v} {w}" for k, w in (("low_keep", "on a Keep profile"), ("low_overlay", "in Keep/Efficient"),
                                     ("low_handpicked_compact", "hand-picked compact"))
            if (v := lo.get(k))]
    if left:
        out.append("  left out as settled: " + ", ".join(left))
    if res.get("history_capped"):
        out.append(f"  grab history read for the first {MONITOR_REVIEW_HISTORY_MAX} only")
    return out


def audit_monitor_review(model, n, cli, app, keep, items=None, profiles=None, file_lists=None):
    """audit's monitor review of one library: its report lines; its lists go into keep (monitor-review.json). A
    failed read is said and never stops the audit"""
    try:
        res = monitor_review(model, n, cli, app, items, profiles, file_lists)
    except Exception as e:                           # a side check: never let it stop the audit
        keep[n] = {"app": app, "error": redact(str(e))[:200]}
        return [f"- monitor review: not checked ({redact(str(e))[:100]})"]
    if res is None:
        return []
    keep[n] = res
    return monitor_review_lines(n, res)


# ================================================================= Efficient would refuse its own file (1.1.1, read only)
# The Efficient copy scores some formats at -10000 (from data 2026.12.19: AI upscale, extra-language dual audio). A
# title whose file carries one and that sits in Efficient (its profile, or overlay.json's Efficient list, or staged for
# it on Changes) then scores about -7,800 on its own file: while it is monitored the arr's own RSS replaces it with
# almost anything (the upgrade search's guards don't cover RSS). Keep (upgrades off) is the right home. The audit lists
# every such title of a Managed library that has the Efficient copy (not Keep: settled), from the scored files it
# reads anyway; the page decides which rows to show (in Efficient, listed or staged; or suggested for it). Only reads.
EFFICIENT_REFUSE_FILE = "efficient-refuse.json"
EFFICIENT_REFUSE_AT = -10000          # a format Efficient scores at or below this (and the base doesn't) refuses a file
EFFICIENT_REFUSE_ROWS_MAX = 2000      # rows a library keeps (titles in Efficient first); the count says how many


def efficient_refused_formats(model, name, R):
    """{format name: (base score, Efficient score)}: the formats the library's Efficient copy scores at
    EFFICIENT_REFUSE_AT or lower while its base profile doesn't. Read from the planned scores (data/tiers.json's
    variants.Efficient over the library's own scores and overrides), never a fixed list of names"""
    if "Efficient" not in (R.get("variants") or ()):
        return {}
    sc = Builder(model, name).variant_scores(R, "Efficient")[0]
    base = R.get("scores") or {}
    out = {}
    for cf, v in sc.items():
        b = base.get(cf, 0)
        if _mr_int(v) is not None and v <= EFFICIENT_REFUSE_AT and _mr_int(b) is not None and b > EFFICIENT_REFUSE_AT:
            out[cf] = (b, v)
    return out


def _er_scores(f, refused, eff_sc, base, prof_sc):
    """(now, on Efficient, on Standard, [refused formats]) for one scored file, or None when it carries none of them.
    now is the arr's score under the title's own profile; the other two move each format Efficient changes from the
    profile's score to Efficient's (or the base's)"""
    names = [str((c or {}).get("name") or "") for c in f.get("customFormats") or [] if isinstance(c, dict)]
    hit = sorted(n for n in names if n in refused)
    now = _mr_int(f.get("customFormatScore"))
    if not hit or now is None:
        return None
    eff = now + sum(eff_sc[n] - prof_sc.get(n, 0) for n in names if n in eff_sc)
    std = now + sum(base.get(n, 0) - prof_sc.get(n, 0) for n in names if n in eff_sc and _mr_int(base.get(n, 0)) is not None)
    return now, eff, std, hit


def efficient_refusals(model, name, cli, app, R, items, profiles, file_lists=None):
    """-> {"app", "refused": {format: [base, efficient]}, "rows": [...], "count", "in_efficient"} for one Managed
    library with the Efficient copy, or None. A row per title (not in Keep) with a file the Efficient copy refuses:
    item, title, year, its TMDB/TVDB id, profile, variant, listed (overlay.json), monitored, files (how many carry
    such a format), file (the lowest on Efficient), formats, now, efficient, standard, seasons (Sonarr). Only reads:
    the scored files the audit already read; Radarr movies it didn't are read here, 200 a call"""
    if app not in ("radarr", "sonarr"):
        return None
    refused = efficient_refused_formats(model, name, R)
    if not refused:
        return None
    eff_sc = Builder(model, name).variant_scores(R, "Efficient")[0]
    base = R.get("scores") or {}
    profs = {p.get("id"): p for p in profiles or [] if isinstance(p, dict)}
    idk = "tmdbId" if app == "radarr" else "tvdbId"
    file_lists = file_lists if isinstance(file_lists, dict) else {}
    if app == "radarr":
        want = [it["id"] for it in items if isinstance(it, dict) and it.get("hasFile") and
                _mr_int(it.get("id")) is not None and it["id"] not in file_lists]
        for i in range(0, len(want), 200):
            for f in cli.get("/moviefile?" + "&".join(f"movieId={x}" for x in want[i:i + 200])) or []:
                if isinstance(f, dict) and f.get("movieId") is not None:
                    file_lists[f["movieId"]] = f
    rows = []
    for it in items or []:
        if not isinstance(it, dict) or _mr_int(it.get("id")) is None:
            continue
        p = profs.get(it.get("qualityProfileId")) or {}
        pname = str(p.get("name") or "")
        variant = variant_of(pname) or "Standard"
        listed = _overlay_variant(model, name, app, it, any_keep=True) if getattr(model, "o", None) is not None else None
        if variant == "Keep" or listed == "Keep":
            continue                                       # settled: upgrades off, nothing replaces its file
        if app == "radarr":
            f = file_lists.get(it["id"]) if it.get("hasFile") else None
            files = [f] if isinstance(f, dict) else []
        else:
            if it["id"] not in file_lists:
                file_lists[it["id"]] = cli.get(f"/episodefile?seriesId={it['id']}") or []
            files = [f for f in file_lists.get(it["id"]) or [] if isinstance(f, dict)]
        prof_sc = {str(fi.get("name")): fi.get("score") for fi in p.get("formatItems") or []
                   if isinstance(fi, dict) and _mr_int(fi.get("score")) is not None}
        hits = [(f, x) for f in files for x in [_er_scores(f, refused, eff_sc, base, prof_sc)] if x]
        if not hits:
            continue
        f, (now, eff, std, fmts) = min(hits, key=lambda h: h[1][1])
        rows.append({"item": it["id"], "title": str(it.get("title") or "")[:200], "year": _mr_int(it.get("year")),
                     idk: _mr_int(it.get(idk)), "profile": pname[:100], "variant": variant, "listed": listed,
                     "monitored": bool(it.get("monitored")), "files": len(hits),
                     "file": _base_name(f.get("relativePath") or f.get("path") or "")[:200], "formats": fmts,
                     "now": now, "efficient": eff, "standard": std,
                     "seasons": sorted({s for s in (_mr_int(h[0].get("seasonNumber")) for h in hits) if s is not None})
                     if app == "sonarr" else None})
    rows.sort(key=lambda r: (not (r["variant"] == "Efficient" or r["listed"] == "Efficient"), r["title"].lower()))
    return {"app": app, "refused": {k: list(v) for k, v in sorted(refused.items())},
            "rows": rows[:EFFICIENT_REFUSE_ROWS_MAX], "count": len(rows),
            "in_efficient": sum(1 for r in rows if r["variant"] == "Efficient" or r["listed"] == "Efficient")}


def audit_efficient_refusals(model, n, cli, app, R, keep, items, profiles, file_lists=None):
    """audit's Efficient check of one library: its report lines; its rows go into keep (efficient-refuse.json). A
    failed read is said and never stops the audit"""
    try:
        res = efficient_refusals(model, n, cli, app, R, items, profiles, file_lists)
    except Exception as e:                           # a side check: never let it stop the audit
        keep[n] = {"app": app, "error": redact(str(e))[:200]}
        return [f"- Efficient check: not checked ({redact(str(e))[:100]})"]
    if res is None:
        return []
    keep[n] = res
    if not res["count"]:
        return []
    return [f"- Efficient would refuse its own file: {res['count']} title(s) whose file carries "
            f"{', '.join(res['refused'])} (Efficient scores it {EFFICIENT_REFUSE_AT:,} or lower), "
            f"{res['in_efficient']} of them in Efficient now: put those in Keep"]


def efficient_refuse_rows(model, name):
    """{item id: row} of the last audit's efficient-refuse.json for one library ({} when there is none)"""
    try:
        with open(state_path(model, EFFICIENT_REFUSE_FILE)) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    v = ((d.get("instances") or {}).get(name) or {}) if isinstance(d, dict) else {}
    return {r["item"]: r for r in v.get("rows") or [] if isinstance(r, dict) and _mr_int(r.get("item")) is not None}
