# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= search reports (read-only)
SERIES_SKIP_SEASON = "*"         # sweep-meta.json's key for a whole series: "library:seriesId:*"
SEARCH_LISTED_MAX = 2000         # rows the search report keeps in each list: To fix and Upgrade search count them


def searched_titles(clients, keys):
    """{search key: {"on": its title (and season) is still there and monitored, "profile": its quality profile's id}} for
    the keys whose library answered. A key left out is not known: never taken for unmonitored or gone"""
    libs, out = {}, {}
    for k in keys:
        n, i, s = (k.split(":") + ["", ""])[:3]
        if n not in clients or not i.isdigit():
            continue
        cli, app = clients[n][:2]
        if n not in libs:
            try:
                got = cli.get("/movie" if app == "radarr" else "/series")
            except (Abort, Exception):
                got = None
            # an empty list from a library that was searched is an odd answer, not proof that every title is gone
            libs[n] = {str(x.get("id")): x for x in got if isinstance(x, dict)} if isinstance(got, list) else {}
        if not libs[n]:
            continue
        it = libs[n].get(i) or {}
        on = it.get("monitored") is not False if it else False
        if on and app == "sonarr" and s.isdigit() and isinstance(it.get("seasons"), list) and it["seasons"]:
            on = any(isinstance(x, dict) and x.get("seasonNumber") == int(s) and x.get("monitored") is not False
                     for x in it["seasons"])
        out[k] = {"on": on, "profile": it.get("qualityProfileId")}
    return out


def streaks_under_profile(meta, titles, last):
    """each searched title's empty searches under the profile it has now: a title that changed profile since the
    last report counts from there. last: that report's "profiles", {key: {"id", "from": the count at the change}}.
    -> ({key: count}, the "profiles" for this report). A title that can't be read keeps what was known"""
    out, profs = {}, {}
    for k, v in meta.items():
        n = v.get("streak") if isinstance(v, dict) else None
        if not _plain_int(n) or n < 1:
            continue
        was = last.get(k) if isinstance(last, dict) and isinstance(last.get(k), dict) else {}
        base = was["from"] if _plain_int(was.get("from")) and was["from"] <= n else 0      # fewer now: it began again
        pid = (titles.get(k) or {}).get("profile")
        if pid is None:
            pid = was.get("id")
        elif was.get("id") is not None and pid != was["id"]:
            base = n
        profs[k] = {"id": pid, "from": base}
        out[k] = n - base
    return out, profs


def cmd_search_report(model, args):
    """what the sweep planner knows, with no indexer call: lane sizes and today's use, snoozed titles, the give-up
    list (searched again and again, nothing better came in), near misses, and Prowlarr's budget"""
    banner(model, "search-report")
    sw = dict(model.c.get("sweep") or {})
    meta = load_meta(model, lenient=True)
    try:
        with open(state_path(model, "near-misses.json")) as fh:
            near = json.load(fh)
    except (OSError, ValueError):
        near = {}
    t = time.time()
    lanes = sweep_lanes(sw)
    give_after = sw.get("snooze_after", 3) + 2
    snoozed, give, searched = [], [], _read_sweep_state(model)
    # 1.1.9 (P2-2): who is still monitored, there, and in the profile it was searched for. One list a library, and only
    # for the libraries with an empty search on record
    keys = [k for k, v in meta.items() if isinstance(v, dict) and _plain_int(v.get("streak")) and v["streak"] > 0]
    clients, libs = {}, {k.split(":")[0] for k in keys}
    known = {*model.c["instances"], *(sw.get("protected_libraries") or ())}
    for n in sorted(libs & known):                            # one at a time: one that is down ends only its own read
        try:
            clients.update(connect(model, only=[n]))
        except (Abort, Exception):
            pass                                              # not known: its titles stay listed
    titles = searched_titles(clients, keys)
    # a library no longer in the config is never searched again: its titles are left out
    titles.update({k: {"on": False, "profile": None} for k in keys if k.split(":")[0] not in known})
    last = read_json_quiet(state_path(model, "search-report.json"))
    streaks, profiles = streaks_under_profile(meta, titles, last.get("profiles") if isinstance(last, dict) else None)
    yours = {k.removesuffix(SWEEP_MISSING_KEY) for k, v in meta.items()          # skipped by the owner: decided
             if isinstance(v, dict) and v.get("manual") and (v.get("next") or 0) > t}
    for k, v in meta.items():
        if not isinstance(v, dict):
            continue
        # a held season's missing episodes are listed under the season: Skip and Stop skipping there cover both
        row = {"key": k.removesuffix(SWEEP_MISSING_KEY), "lane": v.get("lane"), "streak": v.get("streak") or 0,
               "next": v.get("next"),
               "near": (near.get(k) or {}).get("reasons", [])[:3], "manual": bool(v.get("manual"))}
        if v.get("loop_rest"):
            row["loop_rest"] = str(v["loop_rest"])[:60]       # rested after looping (rest_looping)
        rounds = v["own"] if isinstance(v.get("own"), dict) else {}
        if (rounds.get("next") or 0) > max(t, v.get("next") or 0):          # a round of own_score that gained nothing
            snoozed.append(dict(row, lane=OWN_SCORE, next=rounds["next"], manual=False, own_rounds=rounds.get("rounds")))
        elif (v.get("next") or 0) > t:
            snoozed.append(row)
        if streaks.get(k, 0) >= give_after and (titles.get(k) or {}).get("on") is not False and row["key"] not in yours \
                and ":".join(k.split(":")[:2] + [SERIES_SKIP_SEASON]) not in yours:
            give.append(dict(row, streak=streaks[k]))
    for rows in (snoozed, give):                          # a season once: the owner's skip, else the longer rest
        best = {}
        for row in sorted(rows, key=lambda r: (r["manual"], r["next"] or 0, r["streak"])):
            best[row["key"]] = row
        rows[:] = [row for row in rows if best[row["key"]] is row]
    for row in snoozed:                                   # 1.3.0 (F6-3): the later of the rest's end and recheck_days after its search
        last = searched.get(row["key"]) if isinstance(searched, dict) else 0
        turn = turn_after(row["next"], last if isinstance(last, (int, float)) else 0, sw, t)
        if turn > (row["next"] or 0):
            row["turn"] = turn
    try:
        pcli = prowlarr_client(model, discover(model))[0]
        used = None
        if isinstance(pcli, Client):
            # the indexers the libraries searched use, as the sweep's own budget check counts them: the others
            # never hold the search. Read only (each arr's indexer list); unknown → every indexer counts
            try:
                used = prowlarr_ids_used(pcli, connect(model))[0]
            except (Abort, Exception):
                used = None
        budget = (prowlarr_budget(pcli, sw.get("budget_stop_share", 0.8), used_ids=used)
                  if isinstance(pcli, Client) else None)
    except (Abort, Exception) as e:
        budget = {"wait": f"Prowlarr not read ({str(e)[:80]})", "indexers": []}
    reasons = collections.Counter()
    for v in near.values():
        for r, c in v.get("reasons") or []:
            reasons[rejection_kind(r)] += c             # one kept before 1.3.0 still has its numbers
    shares = _read_sweep_state(model)
    out = {"at": now().isoformat(timespec="seconds"),
           "lanes": {L: {"per_day": lanes.get(L), "today": lane_share_today(shares, meta, L)} for L in LANE_ORDER},
           "snoozed": sorted(snoozed, key=lambda r: -r["streak"])[:SEARCH_LISTED_MAX],
           "give_up": sorted(give, key=lambda r: -r["streak"])[:SEARCH_LISTED_MAX],
           "give_up_count": len(give), "snoozed_count": len(snoozed), "profiles": profiles,
           "near_miss_reasons": reasons.most_common(15), "budget": budget,
           "caps": sweep_caps(model, _read_sweep_state(model), meta, t)}
    out["fix_lanes"] = fix_lane_report(model, sw, meta, t)
    try:
        out["own_score"] = own_score_report(model, connect(model), sw, meta, t)
    except (Abort, Exception) as e:            # noqa: BLE001  a report: say it, never stop the rest
        out["own_score"], out["own_score_error"] = {}, redact(str(e))[:160]
    write_json_atomic(state_path(model, "search-report.json"), out)
    print("lanes today: " + ", ".join(f"{L} {v['today']}/{'-' if v['per_day'] is None else v['per_day']}"
                                     for L, v in out["lanes"].items()))
    print(f"snoozed: {len(snoozed)}; give-up list: {len(give)} (searched {give_after}+ times, nothing better came in)")
    for r in out["give_up"][:20]:
        print(f"  GIVE UP? {r['key']} [{r['lane']}] {r['streak']} empty searches"
              + (f"; rejected for: {r['near'][0][0][:70]}" if r["near"] else ""))
    if out["give_up"]:
        print("  for each: move it to a · Keep variant, add a sweep skip, or unmonitor it in Radarr/Sonarr")
    for r, c in out["near_miss_reasons"][:8]:
        print(f"  near misses x{c}: {r[:100]}")
    if budget:
        lim = [i for i in budget["indexers"] if i["limit"]]
        print(f"Prowlarr budget: {len(lim)} indexer(s) with a query limit" + (f"; WAIT: {budget['wait']}"
                                                                           if budget.get("wait") else ""))
        for i in budget["indexers"]:
            if i["failed_share"] and i["failed_share"] >= 0.2:
                print(f"  {i['name']}: {int(i['failed_share'] * 100)}% of queries failed in 24 h")
    fx = out["fix_lanes"]
    if fx.get("error"):
        print(f"fix lanes not read: {fx['error']}")
    for L in FIX_LANES:
        v = fx.get(L) or {}
        if not v:
            continue
        cap = v.get("per_day")
        print(f"fix lane {L}: {v.get('targets', 0)} to search, {v.get('cant_n', 0)} a search can't fix"
              + (f" ({LANE_OFF_WORDS.format(lane=L)})" if cap == 0 else ""))
        for x in (v.get("cant") or [])[:5]:
            print(f"  [{L}] {x.get('instance')} {x.get('title')}: {x.get('reason')}")
    if out.get("own_score_error"):
        print(f"own scores not read: {out['own_score_error']}")
    print_own_score(out["own_score"], lanes.get(OWN_SCORE, 0))
    print(f"\nSEARCH REPORT: {len(snoozed)} snoozed, {len(give)} to give up on")
    return 0


FIX_REPORT_ROWS, FIX_REPORT_CANT = 50, 200


def fix_lane_report(model, sw, meta, now_ts=None):
    """the search report's fix lanes, whether on or off: per lane its daily share, how many titles it would search
    (each with its reason and why it waits) and the files a search can't fix, each with its reason (the page links
    them to their title's Replace file…). Read-only: no search, no write; meta is not saved."""
    now_ts = now_ts or time.time()
    lanes = sweep_lanes(sw)
    try:
        clients = connect(model)
        rows, listed = fix_lane_targets(model, clients, sw, meta, FIX_LANES, now_ts)
        hold_lossless(model, clients, rows)
        blocked = naming_blocked(model, clients, sw)
    except (Abort, Exception) as e:            # noqa: BLE001  a report: say it, never stop the rest
        return {"error": redact(str(e))[:160]}
    state = _read_sweep_state(model)
    out = {}
    for L in FIX_LANES:
        mine = rank_lane([r for r in rows if r["lane"] == L], L)
        cant = [x for x in listed if x["lane"] == L]
        out[L] = {"per_day": lanes.get(L), "targets": len(mine), "cant_n": len(cant),
                  "rows": [{"instance": r["instance"], "id": r["id"], "season": r["season"], "title": r["title"],
                            "year": r.get("year"), "reason": str(r["reason"])[:300],
                            "episodes": len(r.get("episodes") or []),
                            "skip": LANE_OFF_WORDS.format(lane=L) if lanes.get(L) == 0 else
                            plan_skip(r, meta, state, None, blocked, sw, now_ts)}
                           for r in mine[:FIX_REPORT_ROWS]],
                  "cant": [{k: x.get(k) for k in ("instance", "id", "season", "title", "year", "file", "file_id",
                                                  "reason", "rested", "until")} for x in cant[:FIX_REPORT_CANT]]}
    return out


# ================================================================= why-not (read-only)
WHY_NOT_MAX = 10


def _title_key(s):
    """a title to compare: no accents, case, punctuation or spaces, in any alphabet ("Amélie" is "amelie")"""
    t = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", t).casefold())


def match_titles(items, query):
    """the movies or series a --title names: "Title", "Title (2011)" or "Title 2011". Exact title first (any
    punctuation, accents or case), then every title that contains it"""
    m = re.match(r"^(.*?)\s*\((\d{4})\)\s*\Z", query.strip())
    if m:
        return _match_titles(items, m.group(1), int(m.group(2)))
    got = _match_titles(items, query.strip())
    m = None if got else re.match(r"^(.+?)[\s,]+(\d{4})\Z", query.strip())     # a number in the title itself goes first
    return _match_titles(items, m.group(1), int(m.group(2))) if m else got


def _match_titles(items, name, year=None):
    q = _title_key(name)
    if not q:
        return []
    fit = [it for it in items if year is None or it.get("year") == year]
    # Sonarr's "Show (2018)" is an exact match for "Show" and for "Show (2018)"
    exact = [it for it in fit if q in (_title_key(it.get("title")), _title_key(it.get("sortTitle")),
                                       _title_key(_SHOW_YEAR.sub("", str(it.get("title") or ""))))]
    return exact or [it for it in fit if q in _title_key(it.get("title"))]


def item_wanted(n, cli, app, it, ctx, notes, now_ts):
    """missing and cutoff lane rows for one title, read from the title itself (the sweep reads /wanted, which lists
    the same monitored, released items)"""
    rows = []
    for r in _item_wanted(n, cli, app, it, ctx, notes, now_ts):
        why = tag_skip(it.get("tags"), ctx["tags"], r["lane"]) if ctx.get("tags") else ""      # lane_exclude_tags
        if not why:
            rows.append(r)
        elif why not in notes:
            notes.append(why)
    return rows


UNSAFE_SERIES = ("top-tier x265 files that still score as unknown, so the sweep skips the whole series until they're renamed "
                 "(rename-plan, rename-apply)")


def _item_wanted(n, cli, app, it, ctx, notes, now_ts):
    rows, sw = [], ctx["sw"]
    prof = ctx["pfull"].get(it.get("qualityProfileId")) or {}
    noup = prof.get("upgradeAllowed") is False
    if not it.get("monitored"):
        return rows
    pname = prof.get("name") or ""
    if leaving_profile(ctx.get("lib"), pname):
        if leaving_profile(ctx["lib"], pname) not in notes:
            notes.append(leaving_profile(ctx["lib"], pname))
        return rows
    if keep_left_alone(prof, sw):                                  # 1.2.7: as wanted_targets, in these lanes too
        if keep_left_alone(prof, sw) not in notes:
            notes.append(keep_left_alone(prof, sw))
        return rows
    if "tags" in ctx:
        why = ("sweep.include_tags / exclude_tags are set and Radarr/Sonarr's tags couldn't be read" if ctx["tags"] is None
               else tag_skip(it.get("tags"), ctx["tags"]))
        if why:
            if why not in notes:                     # item_targets may have said it already
                notes.append(why)
            return rows
    grace = float(sw.get("release_grace_days") or 0)

    def too_new(rec):
        rt = release_ts(rec, app) if grace else None
        return bool(rt and now_ts - rt < grace * 86400)
    if app == "radarr":
        mf = it.get("movieFile") or {}
        base = {"instance": n, "app": app, "id": it["id"], "title": it["title"], "year": it.get("year"), "season": "",
                "gbh": 0, "gain": 0, "score": mf.get("customFormatScore"), "last_search": it.get("lastSearchTime"),
                "path": mf.get("path")}
        if not it.get("hasFile"):
            if it.get("isAvailable") is False:
                notes.append(f"not released yet as Radarr counts it (minimum availability: "
                             f"{it.get('minimumAvailability') or '?'})")
            elif too_new(it):
                notes.append(f"released in the last {grace:g} day(s): left to RSS (sweep.release_grace_days)")
            else:
                rows.append(dict(base, lane="missing", reason=LANE_WHY["missing"]))
        elif mf.get("qualityCutoffNotMet") and not noup:
            rows.append(dict(base, lane="cutoff", reason=LANE_WHY["cutoff"], file_ids=[mf["id"]] if mf.get("id") else None))
            f = dict(mf, **((ctx.get("mfile") or {}).get(it["id"]) or {}))
            _cutoff_hold(rows, notes, [f], [f], it, ctx, app)
        return rows
    files = {f.get("id"): f for f in cli.get(f"/episodefile?seriesId={it['id']}") or []}
    bad = sorted({f.get("seasonNumber") or 0 for f in files.values() if file_misscored(ctx["model"], ctx["tier_names"], f)[0]}) \
        if ctx.get("model") else []                                # a library with no ranks too, as in the plan
    if bad:                                                        # 1.2.7: as wanted_targets
        if not any(UNSAFE_SERIES in x for x in notes):
            notes.append(f"season(s) {', '.join(str(x) for x in bad)} hold {UNSAFE_SERIES}")
        return rows
    now_iso = utc_from_ts(now_ts).strftime("%Y-%m-%dT%H:%M:%SZ")
    by = collections.defaultdict(lambda: {"missing": [], "cutoff": [], "last": [], "eps": [], "under": []})
    unaired = young = special = 0
    for e in cli.get(f"/episode?seriesId={it['id']}") or []:
        sn = e.get("seasonNumber")
        if not e.get("monitored"):
            continue
        if sw.get("skip_specials") and sn == 0:
            special += not e.get("hasFile") and bool(e.get("airDateUtc")) and e["airDateUtc"] <= now_iso
            continue
        if e.get("hasFile"):
            f = files.get(e.get("episodeFileId")) or {}
            if f.get("qualityCutoffNotMet") and not noup:
                by[sn]["cutoff"].append(e["id"])
                by[sn]["under"].append(f.get("id"))
                by[sn]["last"].append(e.get("lastSearchTime") or "")
        elif e.get("airDateUtc") and e["airDateUtc"] <= now_iso:
            if too_new(e):
                young += 1
                continue
            by[sn]["missing"].append(e["id"])
            by[sn]["eps"].append({"id": e["id"], "last": e.get("lastSearchTime") or "", "rel": release_ts(e, app)})
            by[sn]["last"].append(e.get("lastSearchTime") or "")
        else:
            unaired += 1
    if unaired:
        notes.append(f"{unaired} monitored episode(s) not aired yet (or with no air date), so not searched")
    if special:
        notes.append(f"{special} missing special(s) left out: sweep.skip_specials is on")
    if young:
        notes.append(f"{young} episode(s) aired in the last {grace:g} day(s): left to RSS (sweep.release_grace_days)")
    for sn, d in sorted(by.items()):
        for lane in ("cutoff", "missing"):
            if d[lane]:
                rows.append({"instance": n, "app": app, "id": it["id"], "title": it["title"], "season": sn, "gbh": 0,
                             "lane": lane, "gain": 0, "score": None, "last_search": min(d["last"]) or None,
                             "episodes": sorted(d[lane]), "path": None,
                             "file_ids": file_id_list(f for f in files.values() if f.get("seasonNumber") == sn),
                             "under": d["under"] if lane == "cutoff" else None,
                             "reason": f"{LANE_WHY[lane]} ({len(d[lane])} episode(s))"})
                here = [f for f in files.values() if f.get("seasonNumber") == sn]
                if lane == "cutoff":
                    _cutoff_hold(rows[-1:], notes, here, list(files.values()), it, ctx, app)
                else:
                    rows[-1]["missing"] = d["eps"]
                    if here:                         # as wanted_targets: held files, so its missing episodes by id
                        seen = [dict(rows[-1])]
                        _cutoff_hold(seen, [], here, list(files.values()), it, ctx, app)
                        if seen[0].get("guard"):
                            search_by_episode(rows[-1])
    return rows


def _cutoff_hold(rows, notes, season_files, title_files, it, ctx, app):
    """the sweep's cutoff guards (cutoff_guards) on why-not's cutoff rows: the until score aside"""
    prof = ctx["pfull"].get(it.get("qualityProfileId")) or {}
    for r in rows:
        hold_rows([r], notes.append, (r, [], season_files, title_files, prof, ctx["profs"].get(
            it.get("qualityProfileId"), ""), ctx, app, it["id"]))


def _file_line(app, it, files, R):
    """the current file(s) in a few words"""
    if app == "radarr":
        f = files[0] if files else None
        if not f:
            return "no file"
        names = {c["name"] for c in f.get("customFormats") or []}
        h = runtime_hours(f.get("mediaInfo"), it.get("runtime")) or 2
        return (f"{file_codec(f)}, group {f.get('releaseGroup') or '?'}, score {f.get('customFormatScore') if isinstance(f.get('customFormatScore'), int) else '?'} "
                f"[{_label(names, R)}], {(f.get('size') or 0) / 1e9 / h:.1f} GB/h")
    if not files:
        return "no episode files"
    out = []
    by = collections.defaultdict(list)
    for f in files:
        by[f.get("seasonNumber")].append(f)
    for sn, fs in sorted(by.items(), key=lambda kv: (kv[0] is None, kv[0])):
        codecs = collections.Counter(file_codec(f) for f in fs)
        groups = collections.Counter(f.get("releaseGroup") or "?" for f in fs)
        sc = [f.get("customFormatScore") for f in fs if isinstance(f.get("customFormatScore"), int)]
        out.append(f"S{sn}: {len(fs)} file(s), " + ", ".join(f"{c} {k}" for k, c in codecs.most_common()) +
                   "; groups " + ", ".join(g for g, _ in groups.most_common(3)) + ("..." if len(groups) > 3 else "") +
                   (f"; lowest score {min(sc)}" if sc else ""))
    return out


def _read_sweep_state(model):
    """sweep-state.json as it is (load_sweep_state may convert or move it; this command changes nothing)"""
    try:
        with open(state_path(model, "sweep-state.json")) as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    if isinstance(raw, dict):
        return {k: v for k, v in raw.items() if isinstance(v, (int, float))}
    return {}


def _last_plan(model):
    """(rows of the last sweep-targets.csv, its time) or ([], None)"""
    p = state_path(model, "sweep-targets.csv")
    try:
        with open(p, newline="") as fh:
            return list(csv.DictReader(fh)), os.path.getmtime(p)
    except (OSError, csv.Error):
        return [], None


def _plan_rows(rows, lanes):
    """these rows as sweep_plan takes them, one lane after the other -> (lane, row, whether its lane is off). A title
    (a season) is in its first lane only, whether or not a guard holds it there (but SWEEP_HOLDS, as sweep_plan). The caller sets each row's skip
    (plan_skip: an allow can lift its guard) before it asks for the next"""
    rows, held = until_gives_way(rows, lanes)
    seen, kept = set(), set()
    for lane in LANE_ORDER:
        for r in (x for x in rows if x["lane"] == lane):
            if lane == "missing" and r.get("missing") and not r.get("by_episode") and season_key(r) in held:
                search_by_episode(r)             # as sweep_plan: a held season keeps its missing episodes' row
            k = season_key(r)
            if (k in seen or k in kept and (lane not in (OWN_SCORE, *FIX_LANES) or r.get("guard") in SWEEP_HOLDS)) and \
                    not (k in held and r.get("by_episode")):
                continue
            off = lanes.get(lane) == 0
            yield lane, r, off
            if not off and not (lane == OWN_SCORE and r.get("guard")):       # as sweep_plan: a held one hides no fix lane
                (kept if r.get("guard") in SWEEP_HOLDS else seen).add(k)
            if r.get("guard") and not off:
                held.add(k)


def _protected_context(model, n, cli, app, sw, prov):
    """item_wanted's context for a Read only library the sweep may search: none of this tool's formats are in it"""
    plist = cli.get("/qualityprofile") or []
    ctx = {"sw": sw, "pfull": {p["id"]: p for p in plist}, "profs": {p["id"]: p["name"] for p in plist}, "mfile": {},
           "prov": prov, "compact_names": set(), "tier_names": set(), "label_cost": label_cost_reader(model, n, app, None),
           "rescored": rescored_reader(model, n, plist), **sweep_holds_on(model, sw, n)}
    try:
        ctx["tags"] = sweep_tag_sets(cli, sw)
    except Exception:                                    # noqa: BLE001  set but not read: every title is left out
        ctx["tags"] = None
    return ctx


def _not_unread(r):
    """a light look has only the grab history the sweep read last. Never read: the sweep reads it before it plans, so that
    alone holds nothing here"""
    hs = [h for h in r.get("holds") or [] if h[0] != "unread"]
    if r.get("guard") and len(hs) < len(r.get("holds") or []):
        for k in ("guard", "guard_why", "holds"):
            r.pop(k, None)
        if hs:
            r.update(guard=hs[0][0], guard_why=hs[0][1], holds=hs)


def _row_rest(r, meta, now_ts):
    """(empty searches in a row, until when it rests or None) of a row, its season's rest included, as plan_skip"""
    ms = [m for m in (meta.get(target_key(r)), meta.get(season_key(r))) if isinstance(m, dict)]
    nxt = max((m.get("next") or 0 for m in ms), default=0)
    return (ms[0].get("streak") or 0) if ms else 0, nxt if nxt > now_ts else None


def title_looks(res):
    """1.2.7: what the sweep does with one title, for its page, from why_not's own answer -> {"rows": [{"lane", "season",
    "skip" ("" when it may be searched), "guard", "streak", "next"}], "left": [why the rest is left out], "short": it had
    more release names than a page asks for, so a held file may be free}, or None where it never looks (the page says that by
    the library's kind)"""
    if "targets_page" in res:
        rows, left = res["targets_page"]
    elif res.get("profile") is None:
        return None
    else:
        rows, left = res["targets"], res["notes"]
    return {**({"short": True} if res.get("own_short") else {}),
            "rows": [{k: t.get(k) for k in ("lane", "season", "skip", "guard", "streak", "next")} for t in rows],
            "left": [str(x)[:400] for x in left if not re.search(
                r"would be in the \w+ lane, which is off|lane is off \(sweep\.|lane won't search it: |: held: |^held: |"
                r"not aired yet|file-only format check", str(x))][:60]}


LISTS_AT_ONCE = 4                     # whole title lists of them: each is in memory in full while it is looked through (1.3.0)
WHY_AT_ONCE = 8                       # reads one Why not sends ahead at once, over all apps (1.2.9)


def _why_ahead(model, found, sw, clients, pool):
    """send what every found title's answer needs. -> {library: (its recent grabs, its queue)}, to wait for"""
    later, stuck = {}, None
    for n, cli, app, cfg, it in found:
        if model.protected(n) or (cfg or {}).get("mode") not in ("tiered", "addon"):
            continue
        cli.ahead(pool, "/qualityprofile", *([f"/moviefile?movieId={it['id']}"] if app == "radarr" else
                                             [f"/episodefile?seriesId={it['id']}", f"/episode?seriesId={it['id']}"]))
        if n not in later:
            stuck = queue_stuck_ids(model) if stuck is None else stuck
            later[n] = (pool.submit(recent_grabs, {n: clients[n]}, sw.get("skip_recent_grab_days", 3)),
                        pool.submit(queued_targets, {n: clients[n]}, None, stuck))
    if later:
        for n, (cli, app, _ver) in clients.items():
            if app == "sonarr" and not model.protected(n):
                cli.ahead(pool, "/config/naming")
    return later


def _titles_here(cli, app, query, once=False):
    """the titles of one library that the query names. With once (cli is a _ReadOnce) a list where nothing matches is let go here,
    as soon as it was looked through: it is the largest thing a lookup holds, and nothing asks for it again"""
    path = "/movie" if app == "radarr" else "/series"
    got = match_titles(cli.get(path) or [], query)
    if once and not got:
        cli.forget(path)
    return got


def why_not(model, clients, query, season=None, now_ts=None, picks=None, light=False):
    """_why_not. For a title that was typed in, every library is read: each read once, and side by side"""
    if picks is not None:
        return _why_not(model, clients, query, season, now_ts, picks, light)
    pool = ReadAhead(WHY_AT_ONCE)
    try:
        return _why_not(model, {n: (_ReadOnce(c[0]), *c[1:]) for n, c in clients.items()}, query, season, now_ts, pool=pool)
    finally:
        pool.close()


def _stop_ours(cfg, prof):
    """1.2.10: does this tool set where this quality profile's upgrades stop? (Apply does, for the ones a Managed library scores)"""
    return cfg.get("mode") == "tiered" and not left_out_4k(cfg, prof) and (scored_by_name(str(prof.get("name") or ""), cfg.get(
        "score_profiles")) or any(x.get("score") for x in prof.get("formatItems") or []))


def _why_not(model, clients, query, season=None, now_ts=None, picks=None, light=False, pool=None):
    """for each title the query names: what the sweep would do with it and why it hasn't (read-only: no search, no
    write; the same rules as sweep_plan). picks: [(instance, item)] to explain instead of matching a title
    (requests-audit). light: only what title_looks needs, for a title's page: without the queue, the last grabs, the past
    searches and the file-only check, and with the grab history the sweep read last (never read: nothing is held for it)"""
    now_ts = now_ts or time.time()
    sw = dict(model.c.get("sweep") or {})
    meta = load_meta(model, lenient=True)
    state = _read_sweep_state(model)
    try:
        near = {}
        if not light:                                    # a title's page doesn't show them
            with open(state_path(model, "near-misses.json")) as fh:
                near = json.load(fh)
        near = {k: v for k, v in near.items() if isinstance(v, dict)} if isinstance(near, dict) else {}
    except (OSError, ValueError):
        near = {}
    hist = [] if light else load_sweep_history(state_path(model, "sweep-history.jsonl"))
    plan_rows, plan_at = ([], None) if light else _last_plan(model)
    lanes = sweep_lanes(sw)
    fo = file_only_skip_list(model, sw, now_ts)          # sweep.skip_file_only: the same skip as sweep_plan
    ep_cache = {}                                        # its pack-first seasons' episodes, one read per series
    min_tier = model.dec.get("sweep_min_tier")
    found, errors = [], []
    lists = ReadAhead(LISTS_AT_ONCE) if pool else None
    here = {n: lists.submit(_titles_here, c[0], c[1], query, True) for n, c in clients.items()} if pool else {}
    for n, it in picks or []:
        cli, app, ver = clients[n]
        found.append((n, cli, app, model.inst(n), it))
    for n, (cli, app, ver) in ([] if picks is not None else sorted(clients.items())):
        cfg = model.inst(n)
        try:
            mine = here[n].result() if n in here else _titles_here(cli, app, query)
        except Exception as e:
            errors.append(f"{n}: not read ({str(e)[:80]})")
            continue
        found += [(n, cli, app, cfg, it) for it in mine]
    if len(found) > WHY_NOT_MAX and picks is None:
        names = sorted({f"{it.get('title')} ({it.get('year')})" for _, _, _, _, it in found})
        die(f"why-not: {len(found)} titles match '{query}'; name one (add the year: 'Title (2011)'): "
            + "; ".join(names[:15]) + ("; ..." if len(names) > 15 else ""))
    later = _why_ahead(model, found, sw, clients, pool) if pool else {}
    # what these titles' searches ended with (state/search-results.jsonl), beside the history's own rows
    theirs = [h for h in hist if any(h.get("instance") == f[0] and h.get("id") == f[4]["id"] for f in found)]
    for h, end in zip(theirs, search_ends(model.state_dir, theirs)):
        h["ended"] = end
    own_off = lanes.get(OWN_SCORE) == 0
    look = {} if light else None                         # own_score_targets asks for few release names then

    def own_targets(n, it, prov, notes):
        """the own_score rows. A title's page asks for nothing while that kind of search is off: its rows aren't shown"""
        return [] if light and own_off else own_score_targets(
            model, {n: clients[n]}, sw, meta, prov, now_ts, only=(n, it["id"]), notes=None if own_off else notes, look=look)
    blocked, recent, queued = None, {}, {}
    prov_cache = None
    out = []
    for n, cli, app, cfg, it in found:
        res = {"instance": n, "app": app, "id": it["id"], "title": it.get("title"), "year": it.get("year"),
               "monitored": it.get("monitored"), "notes": [], "targets": [], "mode": (cfg or {}).get("mode")}
        out.append(res)
        if prov_cache is None:                       # the guards' grab history: as the last sweep read it
            prov_cache = {k: provenance_index(v) for k, v in load_provenance(model).items() if isinstance(v, dict)}
        unread = prov_cache.get(n) is None
        if light:
            prov_cache.setdefault(n, None)
        if model.protected(n) and n in sweep_protected(model, sw):
            under = own_score_numbers(sw).get(n)
            res["verdict"] = ("a protected library in sweep.protected_libraries: the sweep searches only its Missing "
                              "and Cutoff Unmet lists"
                              + (f" and files that score under your number ({under:,})" if under is not None else "")
                              + ", with Radarr/Sonarr's own search and Radarr/Sonarr's own scores (this tool's "
                              "tier lanes don't apply here)")
            own_left = []
            own_rows = own_targets(n, it, prov_cache if light or not unread else None, own_left)
            res["own_short"] = bool(look and look.pop("short", False))
            if picks is not None:                       # a title's page: its missing and cutoff rows too
                left, mine = [], []
                ctx = _protected_context(model, n, cli, app, sw, prov_cache.get(n))
                for _lane, r, off in _plan_rows(item_wanted(n, cli, app, it, ctx, left, now_ts) + [dict(r) for r in own_rows],
                                                lanes):
                    if not off:
                        if unread:
                            _not_unread(r)
                        said = plan_skip(r, meta, state, None, set(), sw, now_ts)
                        streak, nxt = _row_rest(r, meta, now_ts)
                        mine.append({"lane": r["lane"], "season": r["season"], "skip": said, "guard": r.get("guard"),
                                     "streak": streak, "next": nxt})
                res["targets_page"] = (mine, left + own_left)
            res["notes"] += own_left
            for r in own_rows:
                if season is None or r["season"] == season:
                    res["notes"].append((f"season {r['season']}: " if r["season"] != "" else "") + f"{r['reason']}: " + (
                        "that kind of search is off" if lanes.get(OWN_SCORE) == 0 else
                        plan_skip(r, meta, state, None, set(), sw, now_ts) or "it waits for its turn"))
            continue
        if model.protected(n):
            res["verdict"] = "a protected library: the sweep never searches it (Read only here)"
            continue
        if cfg["mode"] not in ("tiered", "addon"):
            res["verdict"] = f"the sweep only searches tiered and add-on libraries; this one is in {cfg['mode']} mode"
            continue
        if n not in prov_cache and any(sweep_guards_on(sw).values()):
            prov_cache.update(read_provenance(model, {n: clients[n]}, sw, now_ts))   # never read yet: read now
        ctx = dict(sweep_context(model, n, cli, app, sw, score_ids=[], prov=prov_cache), model=model)
        res["profile"] = ctx["profs"].get(it.get("qualityProfileId"), "?")
        res["policy"] = variant_of(res["profile"]) or "Standard"
        prof = ctx["pfull"].get(it.get("qualityProfileId")) or {}
        res["stop_ours"] = bool(prof.get("upgradeAllowed") and prof.get("cutoffFormatScore") and _stop_ours(cfg, prof))
        if app == "radarr":
            files = cli.get(f"/moviefile?movieId={it['id']}") or []
            if files and isinstance(files[0], dict):
                ctx["mfile"][it["id"]] = files[0]
            if files and isinstance(files[0].get("customFormatScore"), int):
                ctx["mscore"][it["id"]] = files[0]["customFormatScore"]
        else:
            files = cli.get(f"/episodefile?seriesId={it['id']}") or []
            if season is not None:
                files = [f for f in files if f.get("seasonNumber") == season]
        res["file"] = _file_line(app, it, files, ctx["R"])
        try:
            res["file_only"] = [] if light else file_only_for_item(model, n, cli, app, it, files)
        except Exception as e:                       # a side check (reading only): never stops why-not
            res["notes"].append(f"the file-only format check could not read ({str(e)[:80]})")
        best = ctx["best"].get(it.get("qualityProfileId"))
        res["profile_best"] = best
        # an add-on library has only the missing, cutoff and own_score lanes (no tier formats to upgrade towards)
        rows = item_targets(model, n, cli, app, it, ctx, res["notes"])[0] if cfg["mode"] == "tiered" else []
        rows += item_wanted(n, cli, app, it, ctx, res["notes"], now_ts)
        rows += own_targets(n, it, prov_cache, res["notes"])
        res["own_short"] = bool(look and look.pop("short", False))
        # the fix lanes (language, hdr, badfile), on or off: off ones are said below as off
        fr, fl = fix_lane_targets(model, {n: clients[n]}, sw, meta,
                                  [x for x in FIX_LANES if not light or lanes.get(x) != 0], now_ts, only=(n, it["id"]))
        rows += fr
        hold_lossless(model, {n: clients[n]}, rows, {n: [dict(it, movieFile=files[0])]} if app == "radarr" and files else
                      {n: [it]} if app == "sonarr" else None)
        for x in fl:
            res["notes"].append(f"{'season ' + str(x['season']) + ': ' if x.get('season') not in ('', None) else ''}"
                                f"the {x['lane']} lane won't search it: {x['reason']}")
        for k in until_gives_way(rows, lanes)[1]:     # 1.2.9: not held after all: its place is the cutoff lane's
            r = next(r for r in rows if r.get("guard") == "until" and season_key(r) == k)
            res["notes"] = [x for x in res["notes"] if x != (
                f"season {r['season']}: " if r["season"] not in ("", None) else "") + f"held: {r['guard_why']}"]
        if season is not None:
            rows = [r for r in rows if r["season"] == season]
            res["notes"] = [x for x in res["notes"] if not re.match(r"season \d+", x) or x.startswith(f"season {season}:")]
        if blocked is None:
            blocked = naming_blocked(model, clients, sw) if not light or sw.get("tv_requires_naming_fix") else set()
        looked = None
        if light:
            recent[n], queued[n] = {}, set()
        elif n in later:
            recent[n], queued[n] = (f.result() for f in later[n])
        elif n not in recent:
            recent[n] = recent_grabs({n: clients[n]}, sw.get("skip_recent_grab_days", 3))
            queued[n] = queued_targets({n: clients[n]}, stuck=queue_stuck_ids(model))
        for lane, r, off in _plan_rows(rows, lanes):
            k = target_key(r)
            if off:
                res["notes"].append(f"{'season ' + str(r['season']) + ': ' if r['season'] != '' else ''}"
                                    f"it would be in the {lane} lane, which is off (sweep.lanes.{lane} is 0)")
                continue
            if light and unread:
                _not_unread(r)
            t = {"lane": lane, "season": r["season"], "reason": r["reason"],
                 "skip": plan_skip(r, meta, state, recent[n], blocked, sw, now_ts)}
            if r.get("holds"):           # 1.1.1: every guard on it, for Allow an upgrade…
                t.update(guard=r.get("guard"), holds=r["holds"], files_fp=r.get("files_fp"),
                         files_n=r.get("files_n"), files_names=r.get("files_names"))
            if r.get("allowed"):         # released by the owner's allow (Hold again ends it)
                t["allowed"] = list(r["allowed"])
            if not t["skip"] and fo:
                t["skip"] = file_only_apply(fo, r, cli, ep_cache)
                if r.get("pack_first") and not t["skip"]:
                    t["pack_first"] = pack_first_words(r)
            if not t["skip"]:                    # it costs more than a whole limit: the search leaves it out
                cost = search_cost(model, cli, app, r)
                room, words = cap_room(with_page_searches(model, state, now_ts), sw, cost)
                t["skip"] = over_cap_words(cost, words) if room == "over" else ""
            if (n, r["id"], r["season"] if app == "sonarr" else "") in queued[n] or \
                    (app == "sonarr" and any(q[0] == n and q[1] == r["id"] and q[2] is None for q in queued[n])):
                t["queued"] = True
            m = meta.get(k) if isinstance(meta.get(k), dict) else {}
            t["streak"], t["next"] = m.get("streak") or 0, _row_rest(r, meta, now_ts)[1]
            whole = meta.get(season_key(r))
            if r.get("by_episode") and isinstance(whole, dict) and (whole.get("next") or 0) > max(
                    now_ts, 0 if whole.get("manual") else m.get("next") or 0):
                m = whole                        # its season's skip or rest covers it (plan_skip)
            if (m.get("next") or 0) > now_ts:
                t["snoozed"] = "you" if m.get("manual") else "sweep"     # the page's Unsnooze
            elif lane == OWN_SCORE and isinstance(m.get("own"), dict) and (m["own"].get("next") or 0) > now_ts:
                t["snoozed"] = "sweep"
            if last_searched(r, state):
                t["last_search"] = datetime.datetime.fromtimestamp(last_searched(r, state)).isoformat(
                    timespec="seconds")
            t["history"] = [{"at": h.get("at"), "result": h.get("result"), "release": h.get("release"),
                             **({"ended": h["ended"]} if h.get("ended") else {})}
                            for h in hist if h.get("instance") == n and h.get("id") == r["id"]
                            and str(h.get("season") if h.get("season") is not None else "") == str(r["season"])][-5:]
            if looked is None and not light:
                looked = title_looked(model.state_dir, n, r["id"], app, files)
            if lane != "missing" and str(r["season"]) in (looked or {}):
                t["looked"] = looked[str(r["season"])]
            nm = near.get(k) or {}
            if nm:
                t["near_miss"] = {"at": nm.get("at"), "top": (nm.get("top") or [])[:3],
                                  "reasons": (nm.get("reasons") or [])[:3]}
            if lane in ("x264", "cf_score") and min_tier:
                t["min_tier"] = min_tier
            if plan_at:
                same = [p for p in plan_rows if p.get("lane") == lane and not p.get("skip")]
                pos = next((i for i, p in enumerate(same, 1) if p.get("instance") == n and
                            p.get("id") == str(r["id"]) and p.get("season") == str(r["season"])), None)
                t["plan"] = {"at": datetime.datetime.fromtimestamp(plan_at).strftime("%Y-%m-%d %H:%M"),
                             "position": pos, "eligible": len(same)}
            t["lane_today"] = lane_share_today(state, meta, lane, now_ts)
            t["lane_per_day"] = lanes.get(lane)
            t["all_per_day"] = sw.get("max_searches_per_day") or None       # 1.3.0 (F9-6): over all kinds together
            res["targets"].append(t)
        # what is still to come says nothing about the files there are: last, so it is the reason only when it is the one reason
        res["notes"].sort(key=lambda x: (" not aired yet" in x, int(m.group(1)) if (m := re.match(r"season (\d+)", x)) else -1))
        res["verdict"] = _why_verdict(res)
    waits = [h for h in hist if h.get("wait")]
    last = hist[-1] if hist else None
    return {"query": query, "season": season, "titles": out, "errors": errors,
            "unreachable": list(getattr(model, "unreachable", []) or []),
            "sweep_waiting": (last or {}).get("wait") if last and last.get("wait") else None,
            "sweep_waiting_at": last.get("at") if last and last.get("wait") else None,
            "last_wait": waits[-1].get("wait") if waits else None}


def _why_verdict(res):
    """the first thing that stops this title from being searched now, in one line"""
    ts = res["targets"]
    if not ts:
        if res["notes"]:
            return "not a sweep target: " + res["notes"][0]
        return "not a sweep target: nothing to upgrade or fetch under the current rules"
    if any(t.get("queued") for t in ts):
        return "downloading now (in Radarr/Sonarr's queue)"
    free = [t for t in ts if not t["skip"]]
    if not free:
        return "waiting: " + ts[0]["skip"]
    t = free[0]
    where = f"S{t['season']} " if t["season"] != "" else ""
    p = t.get("plan") or {}
    if p.get("position"):
        return (f"{where}due in the {t['lane']} lane: number {p['position']} of {p['eligible']} in the last plan "
                f"({p['at']})")
    return f"{where}due in the {t['lane']} lane (not in the last saved plan; it is newer than that plan or ranks lower)"


def cmd_why_not(model, args):
    q = (args.title or "").strip()
    if not q or len(q) > 200:
        die("why-not: give --title (a movie or series name, optionally with its year: 'Title (2011)')")
    clients = connect(model, args.only)
    r = why_not(model, clients, q, args.season)
    if args.json:
        print(json.dumps(r, indent=1))
        return 0 if r["titles"] else 1
    banner(model, "why-not")
    for e in r["errors"]:
        print(f"  note: {e}")
    if r["unreachable"]:
        print(f"  note: not reachable, so not looked in: {', '.join(r['unreachable'])}")
    if not r["titles"]:
        print(f"\nWHY NOT: no movie or series matches '{q}'" + (" (with that year)" if "(" in q else ""))
        return 1
    for t in r["titles"]:
        print(f"\n## {t['instance']}  {t['title']}" + ("" if _SHOW_YEAR.search(str(t['title'] or "")) or not t['year']
                                                        else f" ({t['year']})") +
              (f"  profile '{t['profile']}' ({t['policy']})" if t.get("profile") else "") +
              ("" if t["monitored"] else "  [not monitored]"))
        f = t.get("file")
        if isinstance(f, list):
            for x in f[:12]:
                print(f"  files     {x}")
            if len(f) > 12:
                print(f"  files     ... {len(f) - 12} more season(s)")
        elif f:
            print(f"  file      {f}" + (f"; best tier in its profile scores {t['profile_best']}"
                                       if t.get("profile_best") is not None else ""))
        for row in (t.get("file_only") or [])[:5]:
            sn = f"S{row['season']:02d} " if _cf_int(row.get("season")) else ""
            print(f"  file-only {sn}{row.get('file') or ''}")
            for w in file_only_words(t["app"], row):
                print(f"            {w}")
        for x in t["notes"]:
            print(f"  note      {x}")
        for x in t["targets"]:
            where = f"S{x['season']} " if x["season"] != "" else ""
            cap = "no daily cap" if x["lane_per_day"] is None else f"{x['lane_today']}/{x['lane_per_day']} today"
            print(f"  target    {where}{x['lane']} lane ({cap}): {x['reason']}")
            if x.get("queued"):
                print("            in the queue now")
            if x["skip"]:
                print(f"            skipped now: {x['skip']}")
            if x.get("last_search"):
                print(f"            last searched by the sweep {str(x['last_search'])[:16].replace('T', ' ')}"
                      + (f"; {x['streak']} empty search(es)" if x["streak"] else ""))
            if (x.get("looked") or {}).get("n"):
                print(f"            {x['looked']['n']} search(es) since {str(x['looked']['since'])[:10]} took no better copy")
            for h in x["history"]:
                e = h.get("ended") or {}
                rel = e.get("release") or h.get("release")
                print(f"            {str(h['at'])[:10]} {h['result']}" + (f", ended: {e['result']}" if e else "")
                      + (f": {rel}" if rel else ""))
            nm = x.get("near_miss")
            if nm:
                print(f"            near misses ({str(nm['at'])[:10]}): releases Radarr/Sonarr rejected")
                for rel in nm["top"]:
                    print(f"              {rel.get('score')!s:>6} {str(rel.get('title'))[:80]}")
                    for rj in rel.get("rejections") or []:
                        print(f"                     {rj[:100]}")
            if x.get("min_tier"):
                print(f"            grabs only a release at tier {x['min_tier']} or better (decisions: sweep_min_tier)")
            if x.get("pack_first"):
                print(f"            {x['pack_first']}")
            elif t.get("file_only") and x["lane"] in ("x264", "cf_score"):
                print("            flagged: scored down by a file-only format (above), so this search can't fix it")
        print(f"  WHY NOT   {t['verdict']}")
    if r["sweep_waiting"]:
        print(f"\nThe sweep's last entry ({str(r['sweep_waiting_at'])[:16]}) says it is waiting: {r['sweep_waiting']}")
    print("\nwhy-not only reads: nothing was searched or changed. sweep --preview shows the whole plan.")
    return 0


# ================================================================= title-info (read-only: the page's /title)
TITLE_FILES_MAX = 3000          # as TITLE_EPISODES_MAX: past it the newest seasons' files are the ones sent
TITLE_HISTORY_MAX = 15
TITLE_CHUNK_OVER = 200          # a series with more files is read in TITLE_CHUNKS parts at once, by file id
TITLE_CHUNKS = 4
TITLE_CHUNK_IDS = 250           # file ids one read may name (about 5 KB of address; the arr's limit is 8 KB)


def _mi_list(v):
    """MediaInfo's "English/Japanese" (or a list) -> ["English", "Japanese"]"""
    parts = v if isinstance(v, list) else str(v or "").split("/")
    return [str(x).strip()[:40] for x in parts if str(x).strip()][:12]


def title_file_row(f):
    """one movie or episode file as the /title page shows it: known fields only, plain values"""
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    q = ((f.get("quality") or {}).get("quality") or {}) if isinstance(f.get("quality"), dict) else {}
    rel = str(f.get("relativePath") or "")
    path = str(f.get("path") or rel)
    size = f.get("size") if isinstance(f.get("size"), (int, float)) and not isinstance(f.get("size"), bool) else None
    res = str(mi.get("resolution") or "") or (f"{q['resolution']}p" if _plain_int(q.get("resolution")) else "")
    ac, ch = str(mi.get("audioCodec") or ""), mi.get("audioChannels")
    return {"id": f.get("id") if _plain_int(f.get("id")) else None,
            "cutoff_unmet": f.get("qualityCutoffNotMet") is True,
            "name": os.path.basename(path.replace("\\", "/"))[:300], "relative": rel[:400], "path": path[:600],
            "scene": str(f.get("sceneName") or "")[:300],
            "season": f.get("seasonNumber") if _plain_int(f.get("seasonNumber")) else None,
            "size": size, "added": str(f.get("dateAdded") or "")[:25],
            "quality": str(q.get("name") or "")[:60], "resolution": res[:20],
            "codec": file_codec(f), "video": str(mi.get("videoCodec") or "")[:30],
            "bits": mi["videoBitDepth"] if _plain_int(mi.get("videoBitDepth")) else None,
            "hdr": str(mi.get("videoDynamicRangeType") or "")[:30],
            "audio": (ac + (f" {ch}" if isinstance(ch, (int, float)) and not isinstance(ch, bool) else "")).strip()[:40],
            "audio_langs": _mi_list(mi.get("audioLanguages")), "subs": _mi_list(mi.get("subtitles")),
            "group": str(f.get("releaseGroup") or "")[:80],
            "score": f.get("customFormatScore") if isinstance(f.get("customFormatScore"), int) and
            not isinstance(f.get("customFormatScore"), bool) else None,
            "formats": [str(c.get("name"))[:80] for c in f.get("customFormats") or [] if isinstance(c, dict)][:20]}


def title_profile_best(model, n, prof):
    """(best, top) for a title page: the best score a rank format gives in this profile, and the most any release
    could score there (that rank plus every other format with a positive score, as if one release had them all).
    None when the profile has no rank format or the library's ranks can't be built here. A target above top can't be
    reached by any release"""
    try:
        if (model.inst(n) or {}).get("mode") != "tiered" or not isinstance(prof, dict):
            return None
        tier_names = set(Builder(model, n).build()["tier_cf"].values())
    except Exception:                        # noqa: BLE001  the page shows the title without the warning
        return None
    best = _tier_best(prof, tier_names)
    if best is None:
        return None
    extra = sum(fi.get("score") for fi in prof.get("formatItems") or [] if isinstance(fi, dict)
                and fi.get("name") not in tier_names and isinstance(fi.get("score"), int)
                and not isinstance(fi.get("score"), bool) and fi.get("score") > 0)
    return best, best + extra


def _title_history_rows(cli, app, item_id):
    """the arr's history rows for one title. A series: only its newest TITLE_HISTORY_MAX rows, one page of /history
    with its id. Sonarr works out the custom formats of every row it sends, and a long series has thousands. A
    Sonarr that doesn't know seriesIds answers other series' rows: then its whole history is read, as before"""
    if app == "radarr":
        h = cli.get(f"/history/movie?movieId={item_id}")
    else:
        try:
            h = cli.get(f"/history?page=1&pageSize={TITLE_HISTORY_MAX}&sortKey=date&sortDirection=descending"
                        f"&seriesIds={item_id}")
        except RuntimeError:                 # an error answer (not known here): the old way. No answer: raised
            h = None
        rows = h.get("records") if isinstance(h, dict) else None
        if isinstance(rows, list) and rows and all(isinstance(x, dict) and x.get("seriesId") == item_id for x in rows):
            return rows
        h = cli.get(f"/history/series?seriesId={item_id}")
    return h.get("records") if isinstance(h, dict) else h


def _episode_history_rows(cli, ep_id):
    """Sonarr's newest history rows of one episode (a series' newest TITLE_HISTORY_MAX rows are soon other episodes')"""
    h = cli.get(f"/history?page=1&pageSize=50&sortKey=date&sortDirection=descending&episodeId={ep_id}")
    return h.get("records") if isinstance(h, dict) else h


def _title_files_raw(cli, app, item_id, count, episodes):
    """one title's file records. A series with more than TITLE_CHUNK_OVER files is read in TITLE_CHUNKS parts at once,
    by the file ids its episodes name: Sonarr works out every file's custom formats on each read, so one read of a
    very long series takes many seconds. Any part that fails or doesn't answer exactly the files asked for: the one
    whole read, as for every other title"""
    whole = f"/moviefile?movieId={item_id}" if app == "radarr" else f"/episodefile?seriesId={item_id}"
    if app == "sonarr" and count > TITLE_CHUNK_OVER:
        try:
            ids = sorted({e["episodeFileId"] for e in episodes() or [] if isinstance(e, dict)
                          and _plain_int(e.get("episodeFileId")) and e["episodeFileId"] > 0})
            size = min(TITLE_CHUNK_IDS, -(-len(ids) // TITLE_CHUNKS))
            parts = [ids[i:i + size] for i in range(0, len(ids), size)] if len(ids) > TITLE_CHUNK_OVER else []
            if parts:
                with concurrent.futures.ThreadPoolExecutor(max_workers=TITLE_CHUNKS) as ex:
                    got = [f for part in ex.map(lambda p: cli.get(
                        "/episodefile?" + "&".join(f"episodeFileIds={i}" for i in p)) or [], parts) for f in part]
                if all(isinstance(f, dict) and f.get("seriesId") == item_id for f in got) and \
                        sorted(f.get("id") for f in got) == ids:
                    return got
        except RuntimeError:                 # an error answer: the whole read below. No answer at all: raised
            pass
    return cli.get(whole) or []


def _title_reads(cli, app, item_id, secs):
    """everything a title's page needs from the arr, read together -> {"title", "profiles", "files", "history"
    (, "episodes"): a function that gives the answer or raises what its read raised}. secs: gets how long each took
    ({name: seconds}; for the slow-page log)"""
    kind = "movie" if app == "radarr" else "series"
    futs = {}

    def timed(name, fn):
        def run():
            t = time.monotonic()
            try:
                return fn()
            finally:
                secs[name] = round(time.monotonic() - t, 2)
        return run

    def files():
        if app == "radarr":                  # one read whatever the title says, so it doesn't wait for it (1.3.0)
            return timed("files", lambda: _title_files_raw(cli, app, item_id, 0, None))()
        it = futs["title"].result()          # an id the arr doesn't have: nothing more to read
        st = it.get("statistics") if isinstance(it, dict) and isinstance(it.get("statistics"), dict) else {}
        return timed("files", lambda: _title_files_raw(cli, app, item_id, _int0(st.get("episodeFileCount")),
                                                       lambda: futs["episodes"].result()))()
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futs["title"] = ex.submit(timed("title", lambda: cli.get(f"/{kind}/{item_id}")))
        futs["profiles"] = ex.submit(timed("profiles", lambda: cli.get("/qualityprofile")))
        if app == "sonarr":
            futs["episodes"] = ex.submit(timed("episodes", lambda: cli.get(f"/episode?seriesId={int(item_id)}")))
        futs["history"] = ex.submit(timed("history", lambda: _title_history_rows(cli, app, item_id)))
        futs["files"] = ex.submit(files)
    return {k: f.result for k, f in futs.items()}


def title_info(model, n, cli, app, item_id, why=False, ver=None):
    """one movie or series for the page's /title: the title, its profile, files with MediaInfo, seasons and the arr's
    recent history. Read-only (GETs only). why: also the why-not result for exactly this title"""
    kind = "movie" if app == "radarr" else "series"
    secs, cli = {}, _ReadOnce(cli)
    reads = _title_reads(cli, app, item_id, secs)
    try:
        it = reads["title"]()
    except Exception as e:                   # the arr answers 404 for an id it doesn't have
        die(f"{n}: no {kind} with id {item_id} ({str(e)[:120]})")
    if not isinstance(it, dict) or it.get("id") != item_id:
        die(f"{n}: no {kind} with id {item_id}")
    profs = {p.get("id"): p for p in reads["profiles"]() or [] if isinstance(p, dict)}
    prof = profs.get(it.get("qualityProfileId")) or {}
    raw = [f for f in reads["files"]() if isinstance(f, dict)]
    if app == "sonarr":
        cli.keep(f"/episodefile?seriesId={item_id}", list(raw))      # read in parts: Why not doesn't read it again
    raw.sort(key=lambda f: (_int0(f.get("seasonNumber")), str(f.get("relativePath") or f.get("path") or "")))
    files = [title_file_row(f) for f in raw[-TITLE_FILES_MAX:]]
    st = it.get("statistics") if isinstance(it.get("statistics"), dict) else {}
    size = it.get("sizeOnDisk") if app == "radarr" else st.get("sizeOnDisk")
    if not isinstance(size, (int, float)) or isinstance(size, bool):
        size = sum(f["size"] or 0 for f in files)
    seasons = []
    for s in it.get("seasons") or [] if app == "sonarr" else []:
        if isinstance(s, dict) and _plain_int(s.get("seasonNumber")):
            ss = s.get("statistics") if isinstance(s.get("statistics"), dict) else {}
            seasons.append({"season": s["seasonNumber"], "monitored": bool(s.get("monitored")),
                            "files": _int0(ss.get("episodeFileCount")),
                            "episodes": _int0(ss.get("episodeCount") or ss.get("totalEpisodeCount")),
                            "size": ss.get("sizeOnDisk") if isinstance(ss.get("sizeOnDisk"), (int, float)) else None})
    hist = []
    try:
        h = reads["history"]()
        evs = sorted([x for x in h or [] if isinstance(x, dict)], key=lambda x: str(x.get("date") or ""), reverse=True)
        origins = replaced_origins(evs, app)
        for i, r in enumerate(evs[:TITLE_HISTORY_MAX]):
            q = ((r.get("quality") or {}).get("quality") or {}) if isinstance(r.get("quality"), dict) else {}
            data = r.get("data") if isinstance(r.get("data"), dict) else {}
            row = {"date": str(r.get("date") or "")[:25], "event": str(r.get("eventType") or "")[:40],
                   "release": str(r.get("sourceTitle") or "")[:300], "quality": str(q.get("name") or "")[:60],
                   "score": r.get("customFormatScore") if isinstance(r.get("customFormatScore"), int) else None}
            # a deleted file's reason (an upgrade replaced it, or it went missing) and, for a series, which episode:
            # the page says "upgraded" only for the same episode with a higher score
            if str(data.get("reason") or ""):
                row["reason"] = str(data["reason"])[:40]
            if app == "sonarr" and _plain_int(r.get("episodeId")):
                row["ep_id"] = r["episodeId"]
            # 1.1.10: how a grab was found and at which indexer. These two names only: the same record holds the download
            # address, which can carry a passkey, so nothing else of it is ever copied
            if row["event"] == "grabbed":
                for key, name in (("source", "releaseSource"), ("indexer", "indexer")):
                    if isinstance(data.get(name), str) and data[name].strip() and "://" not in data[name]:
                        row[key] = data[name].strip()[:60]
            # 1.1.3 (LIB-8): the score the arr wrote down at the time ("score" is what it gives the row now)
            if _hist_int(data.get("customFormatScore")) is not None:
                row["then"] = _hist_int(data["customFormatScore"])
            # 1.1.3 (LIB-1): the release a replaced file came from, and its score: a renamed file can score as another
            # group (old_origin)
            if i in origins and _cf_int(origins[i].get("customFormatScore")):
                row["from"] = {"release": str(origins[i].get("sourceTitle") or "")[:300],
                               "score": origins[i]["customFormatScore"]}
            hist.append(row)
    except Exception as e:                   # an older arr without the per-title history: the page says so
        hist = None
        print(f"  note: history not read: {str(e)[:120]}", file=sys.stderr)
    name = str(prof.get("name") or "")
    cfg = model.inst(n) or {}
    out = {"instance": n, "app": app, "id": item_id, "title": str(it.get("title") or "")[:300],
           "year": it.get("year") if _plain_int(it.get("year")) else None,
           "monitored": it.get("monitored") if isinstance(it.get("monitored"), bool) else None,
           "status": str(it.get("status") or "")[:40], "path": str(it.get("path") or "")[:600],
           "size": size, "slug": str(it.get("titleSlug") or "")[:200],
           "tmdbId": it.get("tmdbId") if _plain_int(it.get("tmdbId")) else None,
           "tvdbId": it.get("tvdbId") if _plain_int(it.get("tvdbId")) else None,
           "imdbId": str(it.get("imdbId") or "")[:20],
           "profile": name[:120], "variant": variant_of(name) or "Standard",
           "cutoff": str(cutoff_name(prof) or "")[:80] if prof else "",
           "cutoff_score": prof.get("cutoffFormatScore") if _plain_int(prof.get("cutoffFormatScore")) else None,
           "upgrades": prof.get("upgradeAllowed") if isinstance(prof.get("upgradeAllowed"), bool) else None,
           "mode": cfg.get("mode"), "protected": model.protected(n), "seasons": seasons, "files": files,
           "stop_ours": _stop_ours(cfg, prof),
           "files_total": len(raw), "history": hist}
    if app == "radarr":
        # when it comes out (digital, physical, in cinemas) and whether Radarr counts it as out: an announced film is
        # "not out yet" on its page, not a title the upgrade search works on
        out["release"] = {k: str(it[f])[:25] for k, f in (("digital", "digitalRelease"), ("physical", "physicalRelease"),
                                                           ("cinemas", "inCinemas")) if it.get(f)}
        if isinstance(it.get("isAvailable"), bool):
            out["available"] = it["isAvailable"]
    # 1.2.7: which kinds of search are off, and the owner's own number where its search is on (that says nothing of this
    # title: "search" below does)
    sw = dict(model.c.get("sweep") or {})
    lanes = sweep_lanes(sw)
    out["lanes_off"] = [x for x in LANE_ORDER if lanes.get(x) == 0]
    if lanes.get(OWN_SCORE) != 0 and own_score_ok(model, n, sw) and n in own_score_numbers(sw):
        out["own_under"] = own_score_numbers(sw)[n]
    best = title_profile_best(model, n, prof)
    if best:
        out["profile_best"], out["profile_top"] = best
    if app == "sonarr":
        out["episodes"] = title_episodes(cli, item_id, raw)
        eps = {e["id"]: f"S{e['season']:02d}E{e['episode']:02d}" for e in out["episodes"]
               if e.get("episode") is not None}
        for h in hist or []:
            if h.get("ep_id") in eps:
                h["ep"] = eps[h["ep_id"]]
    if app == "radarr" and not it.get("movieFile") and raw:
        it = dict(it, movieFile=raw[0], hasFile=True)
    out["looked"] = title_looked(model.state_dir, n, item_id, app, raw)       # 1.3.0 (opt-BEST), for Why not's card too
    # 1.2.7: the page promises no search that Why not says won't happen: both from the one answer, by the sweep's own rules
    t = time.monotonic()
    try:
        said = why_not(model, {n: (cli, app, ver)}, "", picks=[(n, it)], light=not why)
        out["search"] = title_looks(said["titles"][0])
        if why:
            out["why_not"] = said
    except Exception as e:                   # noqa: BLE001  the page then promises nothing
        if why:
            raise
        out["search"] = {"error": True}
        print(f"  note: the upgrade search's part not read: {redact(str(e))[:120]}", file=sys.stderr)
    secs["why"] = round(time.monotonic() - t, 2)
    out["reads"] = secs                      # seconds each read took, for the page's slow-page log
    return out


def cmd_title_info(model, args):
    """read-only: one title for the page's /title page, printed as one JSON line (with --why-not, why-not for it)"""
    n = args.instance
    if not model.inst(n):
        die(f"{n}: not a library in the config")
    if not _plain_int(args.item) or args.item <= 0:
        die("--item: Radarr/Sonarr's id for the title")
    t = time.monotonic()
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n}: not reachable")
    con = round(time.monotonic() - t, 2)
    cli, app, ver = found[n][0], found[n][1], found[n][2] if len(found[n]) > 2 else None
    if app not in ("radarr", "sonarr"):
        die(f"{n}: not a Radarr or Sonarr")
    cli.write_block = "title-info only reads"         # nothing here may write, whatever the library's mode

    def poster():
        t = time.monotonic()
        return cache_poster(model, n, cli, args.item), round(time.monotonic() - t, 2)
    pool = ReadAhead(1)                                # beside the rest, not after it (1.3.0)
    pic = pool.submit(poster)
    res = title_info(model, n, cli, app, args.item, getattr(args, "why_not", False), ver)
    res["poster"], took = pic.result()
    res["reads"] = dict(res.get("reads") or {}, connect=con, poster=took)
    print(json.dumps(res), flush=True)
    return 0


# ================================================================= UI and extras: read-only helpers for the page
# Episodes on a series' /title page, poster caching, Wanted / Calendar / collection gaps, Plex now playing and the arr
# backup integrity check. Every one only reads (GETs; write_block set on the arr clients) and runs as a subprocess of
# the page: the service process itself never calls an app with a key.
TITLE_EPISODES_MAX = 3000
POSTER_MAX = 2 * 1024 * 1024          # bytes: a poster bigger than this is not cached
POSTER_MAX_AGE = 30 * 86400           # seconds a cached poster is used before it is fetched again (1.0.5: was 7 days)
POSTER_DIR = "posters"
POSTER_LIB_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")
POSTER_FILES = ("poster-250.jpg", "poster.jpg")
POSTER_RUN_MAX = 5000                 # missing posters one run fetches at most (1.0.5: was 300 in all)
POSTER_REFRESH_MAX = 300              # posters past POSTER_MAX_AGE one run fetches again, at most
POSTER_RUN_CAP = 5000                 # the most --max may ask for
WANTED_PAGE = 50
WANTED_PAGES_MAX = 1000
CALENDAR_DAYS = 14
# the Wanted lists' orders, as the arrs' own sortKey/sortDirection (checked in Sonarr's and Radarr's
# Wanted/MissingController.cs and CutoffController.cs: the keys each accepts), so paging follows the order.
# Radarr has no single release date: "newest" goes by the cinema date, the one most movies have.
WANTED_SORTS = ("newest", "oldest", "title")
WANTED_SORT_KEYS = {
    "sonarr": {"newest": ("episodes.airDateUtc", "descending"), "oldest": ("episodes.airDateUtc", "ascending"),
               "title": ("series.sortTitle", "ascending")},
    "radarr": {"newest": ("movieMetadata.inCinemas", "descending"), "oldest": ("movieMetadata.inCinemas", "ascending"),
               "title": ("movieMetadata.sortTitle", "ascending")}}
COLLECTIONS_MAX = 100
COLLECTION_GAPS_MAX = 20
NOW_PLAYING_MAX = 50
BACKUP_CHECK_REPORT = "backup-check.json"
BACKUP_DB_MAX = 2 * 1024 ** 3         # bytes: a database inside a backup bigger than this is not copied out
BACKUP_DB_RX = re.compile(r"^[A-Za-z0-9_-]{1,60}\.db\Z")


def title_episodes(cli, item_id, raw_files):
    """a series' episodes for its /title page: number, title, air date, monitored, has a file, below the cutoff (from
    the episode file's qualityCutoffNotMet) and the file's score. Plain values only; [] when Sonarr can't list
    them."""
    cut = {f.get("id"): bool(f.get("qualityCutoffNotMet")) for f in raw_files or [] if isinstance(f, dict)}
    # the file's score as the arr gives it now: the page counts an episode at its target only when its quality and
    # its score both are
    score = {f.get("id"): f.get("customFormatScore") for f in raw_files or [] if isinstance(f, dict)
             and isinstance(f.get("customFormatScore"), int) and not isinstance(f.get("customFormatScore"), bool)}
    try:
        eps = cli.get(f"/episode?seriesId={int(item_id)}") or []
    except Exception as e:                   # noqa: BLE001  the page shows the files without the grid
        print(f"  note: episodes not read: {redact(str(e))[:120]}", file=sys.stderr)
        return []
    out = []
    for e in eps if isinstance(eps, list) else []:
        if not isinstance(e, dict) or not _plain_int(e.get("id")) or not _plain_int(e.get("seasonNumber")):
            continue
        fid = e.get("episodeFileId") if _plain_int(e.get("episodeFileId")) and e.get("episodeFileId") > 0 else None
        has = bool(e.get("hasFile")) or fid is not None
        out.append({"id": e["id"], "season": e["seasonNumber"],
                    "episode": e.get("episodeNumber") if _plain_int(e.get("episodeNumber")) else None,
                    "title": str(e.get("title") or "")[:200],
                    "air": str(e.get("airDateUtc") or e.get("airDate") or "")[:25],
                    "monitored": bool(e.get("monitored")), "has_file": has,
                    "cutoff_unmet": bool(has and fid is not None and cut.get(fid)),
                    "score": score.get(fid) if has and fid is not None else None, "file": fid})
    out.sort(key=lambda x: (x["season"], x["episode"] if x["episode"] is not None else 10 ** 6, x["id"]))
    return out[:TITLE_EPISODES_MAX]


def poster_kind(data):
    """'image/jpeg', 'image/png' or 'image/webp' from the first bytes, else None: nothing else is ever cached or
    served"""
    if not isinstance(data, (bytes, bytearray)):
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def poster_path(state_dir, lib, item):
    """state/posters/<lib>/<id>.jpg for a plain library name and a positive id, else None"""
    if not POSTER_LIB_RX.match(str(lib or "")) or not _plain_int(item) or item <= 0 or item > 10 ** 9:
        return None
    return os.path.join(state_dir, POSTER_DIR, str(lib), f"{int(item)}.jpg")


def _poster_get(cli, item):
    """the arr's own poster for one title (its /mediacover, with the key in a header): GET only, the redirect-checking
    opener, a size cap. A test double may answer through poster_bytes(item)."""
    fake = getattr(cli, "poster_bytes", None)
    if callable(fake):
        return fake(item)
    base, key = getattr(cli, "base", None), getattr(cli, "key", None)
    if not base or not key:
        return None
    for fn in POSTER_FILES:
        req = urllib.request.Request(f"{base}/mediacover/{int(item)}/{fn}", method="GET", headers={"X-Api-Key": key})
        try:
            with _OPENER.open(req, timeout=20) as r:
                data = r.read(POSTER_MAX + 1)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
            continue
        if data and len(data) <= POSTER_MAX and poster_kind(data):
            return data
    return None


def cache_poster(model, n, cli, item, max_age=POSTER_MAX_AGE):
    """keep the arr's poster of one title in state/posters/<lib>/<id>.jpg (only JPEG, PNG or WebP bytes, at most
    POSTER_MAX). -> True when a poster is there to show"""
    path = poster_path(model.state_dir, n, item)
    if not path:
        return False
    try:
        if time.time() - os.path.getmtime(path) < max_age:
            return True
    except OSError:
        pass
    try:
        data = _poster_get(cli, item)
    except Exception:                        # noqa: BLE001  a poster is decoration: never stop the page over it
        data = None
    if not data or len(data) > POSTER_MAX or not poster_kind(data):
        return os.path.exists(path)
    tmp = f"{path}.tmp{os.getpid()}"
    try:                                     # a full or read-only disk must not stop title-info either
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as fh:
            fh.write(bytes(data))
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return os.path.exists(path)
    return True


def _posters_wanted(model, only=None):
    """{library: [ids]} whose posters the page shows: the Leaving Soon titles first, then every title of the last
    audit's file list (the lists, Find and title pages draw from it). Libraries in the config only, plain ids only."""
    want = collections.OrderedDict()

    def add(n, i):
        if model.inst(n) and (not only or n in only) and _plain_int(i) and 0 < i <= 10 ** 9:
            want.setdefault(n, collections.OrderedDict())[i] = None
    try:
        with open(state_path(model, LEAVING_SOON_REPORT)) as fh:
            rep = json.load(fh)
    except (OSError, ValueError):
        rep = {}
    for lb in rep.get("libraries") or [] if isinstance(rep, dict) and isinstance(rep.get("libraries"), list) else []:
        if not isinstance(lb, dict):
            continue
        for k in ("in", "added"):
            for x in lb.get(k) or [] if isinstance(lb.get(k), list) else []:
                if isinstance(x, dict):
                    add(str(lb.get("instance") or ""), x.get("id"))
    try:
        snap = read_snapshot(model.state_dir, "snapshot-files.json.gz") or {}
    except SNAPSHOT_READ_ERRORS:
        snap = {}
    insts = snap.get("instances") if isinstance(snap, dict) else None
    for n, d in sorted((insts or {}).items()) if isinstance(insts, dict) else []:
        if isinstance(d, dict) and d.get("app") in ("radarr", "sonarr"):
            for f in d.get("files") or [] if isinstance(d.get("files"), list) else []:
                if isinstance(f, dict):
                    add(str(n), f.get("item"))
    return collections.OrderedDict((n, list(ids)) for n, ids in want.items())


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def _touch_quietly(path):
    """mark a poster tried now (its file, or a <id>.jpg.miss beside it); a full or read-only disk is no error"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "ab"):
            pass
        os.utime(path, None)
    except OSError:
        pass


def cmd_posters(model, args):
    """read-only: cache the arr posters of the titles the page lists (Leaving Soon first, then every title of the
    last audit): at most --max missing posters a run, then at most POSTER_REFRESH_MAX (and never past --max in all)
    of the oldest past POSTER_MAX_AGE. A big library fills in a night or two; a refresh stays small"""
    want = _posters_wanted(model, getattr(args, "only", None))
    try:
        cap = int(getattr(args, "max", None) or POSTER_RUN_MAX)
    except (TypeError, ValueError):
        cap = POSTER_RUN_MAX
    cap = max(1, min(cap, POSTER_RUN_CAP))
    due, fresh, missing, now_t = [], 0, 0, time.time()
    for n, ids in want.items():
        for i in ids:
            path = poster_path(model.state_dir, n, i)
            if not path:
                continue
            try:
                mt = os.path.getmtime(path)
            except OSError:
                try:                                   # the arr had none lately: don't spend the run on it again
                    if now_t - os.path.getmtime(path + ".miss") < POSTER_MAX_AGE:
                        missing += 1
                        continue
                except OSError:
                    pass
                due.append(((0, 0.0), n, i))           # missing: first, in the order above
                continue
            if now_t - mt < POSTER_MAX_AGE:
                fresh += 1
            else:
                due.append(((1, mt), n, i))            # stale: the oldest first
    due.sort(key=lambda x: x[0])                       # stable: Leaving Soon stays ahead among the missing
    new = [x for x in due if x[0][0] == 0][:cap]
    todo = new + [x for x in due if x[0][0] == 1][:max(0, min(POSTER_REFRESH_MAX, cap - len(new)))]
    got = failed = 0
    if todo:
        found = {}
        for n in sorted({n for _, n, _ in todo}):       # one library down or its key rotated: the rest still go
            try:
                found.update(connect(model, [n]))
            except Abort as e:
                print(f"  {n}: {e}; its posters wait for the next run", flush=True)
        for _, n, i in todo:
            if n not in found:
                failed += 1
                continue
            cli = found[n][0]
            cli.write_block = "posters only reads"
            path = poster_path(model.state_dir, n, i)
            before = _mtime(path)
            ok = cache_poster(model, n, cli, i)
            if ok and _mtime(path) != before:
                got += 1
                continue
            failed += 1
            _touch_quietly(path if ok else path + ".miss")   # kept the old one, or none: try again after max age
    total = sum(len(v) for v in want.values())
    print(f"POSTERS: {got} fetched, {failed + missing} not available, {fresh} already fresh, "
          f"{len(due) - len(todo)} left for the next run, of {total} title(s)")
    return 0


def _wanted_row(app, r, window=None):
    """one /wanted or /calendar record as the page shows it. window: (first, last) day, ISO dates, of a calendar read:
    a Radarr row then takes the earliest of its release dates inside it (the calendar lists a movie when any of its
    dates falls in the window, and the digital date may be months before)"""
    if app == "radarr":
        date, kind = "", ""
        dates = [(str(r[k])[:25], lbl) for k, lbl in (("digitalRelease", "digital"), ("physicalRelease", "physical"),
                                                      ("inCinemas", "in cinemas")) if r.get(k)]
        if window:
            inside = sorted((d, lbl) for d, lbl in dates if window[0] <= d[:10] <= window[1])
            dates = inside[:1] or dates
        if dates:
            date, kind = dates[0]
        return {"item": r.get("id") if _plain_int(r.get("id")) else None, "title": str(r.get("title") or "")[:200],
                "year": r.get("year") if _plain_int(r.get("year")) else None, "monitored": bool(r.get("monitored")),
                "has_file": bool(r.get("hasFile")), "date": date, "kind": kind,
                **({"available": r["isAvailable"]} if isinstance(r.get("isAvailable"), bool) else {})}
    s = r.get("series") if isinstance(r.get("series"), dict) else {}
    return {"item": r.get("seriesId") if _plain_int(r.get("seriesId")) else None,
            "title": str(s.get("title") or "")[:200], "year": s.get("year") if _plain_int(s.get("year")) else None,
            "season": r.get("seasonNumber") if _plain_int(r.get("seasonNumber")) else None,
            "episode": r.get("episodeNumber") if _plain_int(r.get("episodeNumber")) else None,
            "ep_id": r.get("id") if _plain_int(r.get("id")) else None, "ep_title": str(r.get("title") or "")[:200],
            "monitored": bool(r.get("monitored")), "has_file": bool(r.get("hasFile")),
            "date": str(r.get("airDateUtc") or r.get("airDate") or "")[:25]}


def wanted_quality(cli, app, recs, rows):
    """1.2.6: what each Below cutoff row has and wants, as names ("have", "want"), on rows (one for each of recs). At most
    one call for the files and one for the profiles, however many rows. Sonarr's cutoff list carries the file
    (includeEpisodeFile); Radarr's doesn't (its paged query doesn't load it), so its files are read by movie id.
    Anything not known is left out: never a guess"""
    name = lambda f: ((((f or {}).get("quality") or {}).get("quality") or {}).get("name") or "") if isinstance(f, dict) else ""   # noqa: E731
    key, part = ("movieFile", "movieId") if app == "radarr" else ("episodeFile", "id")
    fid = lambda r: r.get("id") if app == "radarr" else r.get("episodeFileId")                    # noqa: E731
    files = {fid(r): r[key] for r in recs if isinstance(r.get(key), dict)}
    def ask(path):
        try:
            got = cli.get(path)
        except Exception:                        # noqa: BLE001  no words then
            return []
        return [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []
    left = list(dict.fromkeys(fid(r) for r in recs if not name(files.get(fid(r))) and _plain_int(fid(r)) and fid(r) > 0))
    if left:
        path, q = ("/moviefile", "movieId") if app == "radarr" else ("/episodefile", "episodeFileIds")
        files.update({f.get(part): f for f in ask(f"{path}?" + "&".join(f"{q}={x}" for x in left))})
    goal = {p.get("id"): str(cutoff_name(p) or "") for p in (ask("/qualityprofile") if recs else [])}
    for r, row in zip(recs, rows):
        pid = (r if app == "radarr" else r.get("series") if isinstance(r.get("series"), dict) else {}).get("qualityProfileId")
        have, want = name(files.get(fid(r))), goal.get(pid) or ""
        if have and have != "Unknown":
            row["have"] = str(have)[:60]
        if want and not want.startswith("#"):    # an id with no name
            row["want"] = want[:60]


def _wanted_list(cli, app, which, page, sort="newest"):
    extra = ("&includeSeries=true" + ("&includeEpisodeFile=true" if which == "cutoff" else "")) if app == "sonarr" else ""
    key, direction = WANTED_SORT_KEYS[app][sort if sort in WANTED_SORTS else "newest"]
    d = cli.get(f"/wanted/{which}?page={page}&pageSize={WANTED_PAGE}&monitored=true&sortKey={key}"
                f"&sortDirection={direction}{extra}") or {}
    recs = d.get("records") if isinstance(d, dict) else d
    if not isinstance(recs, list):               # an answer without a list isn't an empty one
        raise ValueError("the answer holds no list")
    total = d.get("totalRecords") if isinstance(d, dict) and _plain_int(d.get("totalRecords")) else None
    recs = [r for r in recs if isinstance(r, dict)]
    rows = [_wanted_row(app, r) for r in recs]
    if which == "cutoff":
        try:
            wanted_quality(cli, app, recs[:WANTED_PAGE], rows)
        except Exception as e:                   # noqa: BLE001  the list still shows, without the words
            print(f"  wanted: the qualities weren't read: {redact(str(e))[:160]}", file=sys.stderr)
    return {"total": total if total is not None else len(rows), "rows": rows[:WANTED_PAGE]}


def collection_gaps(cli, every=False):
    """Radarr: movies in a collection you have part of, that you don't have. -> [{collection, have, missing,
    missing_total}]: the first COLLECTIONS_MAX collections (every: all of them), each list cut at
    COLLECTION_GAPS_MAX (missing_total counts the whole list)"""
    cols = cli.get("/collection") or []
    have = {m.get("tmdbId") for m in cli.get("/movie") or [] if isinstance(m, dict) and _plain_int(m.get("tmdbId"))}
    out = []
    for c in cols if isinstance(cols, list) else []:
        if not isinstance(c, dict):
            continue
        ms = [m for m in c.get("movies") or [] if isinstance(m, dict) and _plain_int(m.get("tmdbId"))]
        mine = [m for m in ms if m["tmdbId"] in have]
        gaps = [m for m in ms if m["tmdbId"] not in have]
        if not mine or not gaps:
            continue
        out.append({"collection": str(c.get("title") or "")[:200], "have": len(mine),
                    "monitored": bool(c.get("monitored")),
                    "missing": [{"title": str(m.get("title") or "")[:200], "tmdbId": m["tmdbId"],
                                 "year": m.get("year") if _plain_int(m.get("year")) else None}
                                for m in sorted(gaps, key=lambda m: (_int0(m.get("year")), str(m.get("title"))))
                                ][:COLLECTION_GAPS_MAX], "missing_total": len(gaps)})
    out.sort(key=lambda c: (-c["missing_total"], c["collection"].lower()))
    return out if every else out[:COLLECTIONS_MAX]


def wanted_read(model, n, page=1, sort="newest", collections=True):
    """one library's Wanted answer (the dict cmd_wanted prints): missing and cutoff unmet (one page of each), the next
    14 days of its calendar and, for Radarr with collections, the collection gaps. Read-only (GETs; write_block set). A
    list that couldn't be read has the total None (the calendar: None), never 0, and its error in "errors".
    Abort when the library can't be reached"""
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n}: not reachable")
    cli, app = found[n][0], found[n][1]
    if app not in ("radarr", "sonarr"):
        die(f"{n}: not a Radarr or Sonarr")
    cli.write_block = "wanted only reads"
    out = {"instance": n, "app": app, "page": page, "page_size": WANTED_PAGE, "at": now().isoformat(timespec="seconds"),
           "sort": sort, "errors": []}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        lists = {w: ex.submit(_wanted_list, cli, app, w, page, sort) for w in ("missing", "cutoff")}
    for which, got in lists.items():
        try:
            out[which] = got.result()
        except Exception as e:               # noqa: BLE001  one list failing still shows the other
            out[which] = {"total": None, "rows": []}
            out["errors"].append(f"{which}: {redact(str(e))[:160]}")
    start = datetime.date.today()
    end = start + datetime.timedelta(days=CALENDAR_DAYS)
    try:
        cal = cli.get(f"/calendar?start={start.isoformat()}&end={end.isoformat()}&unmonitored=false"
                      + ("&includeSeries=true" if app == "sonarr" else "")) or []
        win = (start.isoformat(), end.isoformat())
        out["calendar"] = sorted([_wanted_row(app, r, win) for r in cal if isinstance(r, dict)],
                                 key=lambda r: r.get("date") or "")[:200]
    except Exception as e:                   # noqa: BLE001
        out["calendar"] = None
        out["errors"].append(f"calendar: {redact(str(e))[:160]}")
    out["collections"] = None
    if app == "radarr" and collections:
        # the whole /movie and /collection lists: only for the Collection gaps tab (the page passes
        # --no-collections everywhere else)
        try:
            gaps = collection_gaps(cli, every=True)
            out["collections"], out["collections_total"] = gaps[:COLLECTIONS_MAX], len(gaps)
        except Exception as e:               # noqa: BLE001  an older Radarr without /collection
            out["errors"].append(f"collections: {redact(str(e))[:160]}")
    return out


WANTED_WHOLE_PAGES = 20               # pages of 1,000 records a find reads at most: past that the page says so


def wanted_whole(model, n, which):
    """1.2.6: one library's whole missing or cutoff list, for the page's find box (read-only GETs) -> {"instance", "app",
    "list", "at", "total", "cut": more than WANTED_WHOLE_PAGES pages, "rows"}. Abort when the library can't be reached"""
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n}: not reachable")
    cli, app = found[n][0], found[n][1]
    if app not in ("radarr", "sonarr"):
        die(f"{n}: not a Radarr or Sonarr")
    cli.write_block = "wanted only reads"
    recs, total, cut = read_wanted_all(cli, which, "&includeSeries=true" if app == "sonarr" else "", max_pages=WANTED_WHOLE_PAGES)
    return {"instance": n, "app": app, "list": which, "at": now().isoformat(timespec="seconds"), "total": total, "cut": cut,
            "rows": [_wanted_row(app, r) for r in recs]}


WANTED_ALL_MAX = 60                   # libraries one `wanted --all` reads at most
WANTED_AT_ONCE = 8                    # libraries it reads side by side, each with two reads at most (1.2.9)
WANTED_AT_ONCE_SSH = 2                # over ssh-discovery: each library searches the server's folders in a session of its own


def cmd_wanted(model, args):
    """read-only: one library's Wanted lists (missing and cutoff unmet, one page of each), the next 14 days of its
    calendar and, for Radarr, the collection gaps. One JSON line for the page's Wanted. --all: page 1 of several
    libraries in this one process ({"libraries": {name: its answer, or {"instance", "error"}}}), side by side,
    so the page's every-library view starts one process instead of one per library. --whole: every row of one list of
    one library (wanted_whole)"""
    sort = getattr(args, "sort", None) or "newest"
    if sort not in WANTED_SORTS:
        die(f"--sort: one of {', '.join(WANTED_SORTS)}")
    cols = not getattr(args, "no_collections", False)
    if getattr(args, "all", False):
        names = [x for x in str(getattr(args, "libs", None) or "").split(",") if x] or \
            [k for k, c in sorted((model.c.get("instances") or {}).items())
             if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr")]
        bad = [x for x in names if not model.inst(x)]
        if bad:
            die(f"{bad[0]}: not a library in the config")
        names = list(dict.fromkeys(names))[:WANTED_ALL_MAX]

        def one(n):
            try:                             # its own copy: connect() keeps what it found on the model
                return wanted_read(copy.copy(model), n, 1, sort, cols)
            except Abort as e:               # one library down: the others still answer
                return {"instance": n, "error": redact(str(e))[:400]}
            except Exception as e:           # noqa: BLE001
                return {"instance": n, "error": redact(f"{type(e).__name__}: {e}")[:400]}
        most = WANTED_AT_ONCE_SSH if (model.c.get("connection") or {}).get("method") == "ssh-discovery" else WANTED_AT_ONCE
        with concurrent.futures.ThreadPoolExecutor(max_workers=most) as ex:
            libs = dict(zip(names, ex.map(one, names)))
        print(json.dumps({"libraries": libs, "at": now().isoformat(timespec="seconds")}), flush=True)
        return 0
    n = args.instance
    if not n:
        die("--instance: the library to read (or --all)")
    if not model.inst(n):
        die(f"{n}: not a library in the config")
    whole = getattr(args, "whole", None)
    if whole:
        print(json.dumps(wanted_whole(model, n, whole)), flush=True)
        return 0
    page = args.page if _plain_int(args.page) and 1 <= args.page <= WANTED_PAGES_MAX else 1
    print(json.dumps(wanted_read(model, n, page, sort, cols)), flush=True)
    return 0


def _np_plex(conf, users):
    """Plex's sessions (GET /status/sessions) -> rows; users gets one opaque entry per person"""
    mc = PlexClient(conf).get("/status/sessions")
    rows = []
    for m in (mc.get("Metadata") or [])[:NOW_PLAYING_MAX] if isinstance(mc.get("Metadata"), list) else []:
        if not isinstance(m, dict):
            continue
        u = m.get("User") if isinstance(m.get("User"), dict) else {}
        users.add("plex:" + str(u.get("id") or u.get("title") or f"#{len(users)}"))
        ep = m.get("type") == "episode"
        rows.append({"kind": "episode" if ep else str(m.get("type") or "")[:20],
                     "title": str((m.get("grandparentTitle") if ep else m.get("title")) or "")[:200],
                     "episode_title": str(m.get("title") or "")[:200] if ep else "",
                     "year": m.get("year") if _plain_int(m.get("year")) else None,
                     "season": m.get("parentIndex") if ep and _plain_int(m.get("parentIndex")) else None,
                     "episode": m.get("index") if ep and _plain_int(m.get("index")) else None, "server": "Plex"})
    return rows


def _np_media_server(kind, conf, users, make=None):
    """Jellyfin's or Emby's sessions (GET /Sessions, through MediaServerClient: GETs only, the key in its header and
    redacted) -> rows of the sessions that play something now; users gets one opaque entry per person"""
    mc = (make or MediaServerClient)(kind, conf)
    d = mc.get("/Sessions", activeWithinSeconds=960)
    rows = []
    for s in (d if isinstance(d, list) else [])[:NOW_PLAYING_MAX * 4]:
        m = s.get("NowPlayingItem") if isinstance(s, dict) else None
        if not isinstance(m, dict) or len(rows) >= NOW_PLAYING_MAX:
            continue
        users.add(f"{kind}:" + str(s.get("UserId") or s.get("Id") or f"#{len(users)}"))
        ep = str(m.get("Type") or "") == "Episode"
        rows.append({"kind": "episode" if ep else str(m.get("Type") or "").lower()[:20],
                     "title": str((m.get("SeriesName") if ep else m.get("Name")) or "")[:200],
                     "episode_title": str(m.get("Name") or "")[:200] if ep else "",
                     "year": m.get("ProductionYear") if not ep and _plain_int(m.get("ProductionYear")) else None,
                     "season": m.get("ParentIndexNumber") if ep and _plain_int(m.get("ParentIndexNumber")) else None,
                     "episode": m.get("IndexNumber") if ep and _plain_int(m.get("IndexNumber")) else None,
                     "server": MS_LABEL[kind]})
    return rows


def cmd_now_playing(model, args):
    """read-only: what Plex, Jellyfin and Emby are playing now (Plex GET /status/sessions, Jellyfin/Emby GET
    /Sessions): titles and how many people, never who or from where (no user names, no addresses). One JSON line for
    the page: "plex" (Plex is configured), "servers" (each server read, with its error), "sessions", "users"."""
    conf = model.c.get("plex")
    plex_on = bool(conf and conf.get("url"))
    kinds = [k for k in ms_configured(model) if (model.c.get(k) or {}).get("url")]
    out = {"plex": plex_on, "at": now().isoformat(timespec="seconds"), "sessions": [], "users": 0, "error": None,
           "servers": []}
    if not plex_on and not kinds:
        print(json.dumps({"plex": False, "sessions": [], "users": 0, "servers": []}))
        return 0
    users = set()
    srcs = ([("Plex", lambda: _np_plex(conf, users))] if plex_on else []) + \
        [(MS_LABEL[k], lambda k=k: _np_media_server(k, model.c[k], users)) for k in kinds]
    for label, fn in srcs:
        try:
            out["sessions"] += fn()
            out["servers"].append({"server": label, "error": None})
        except (RuntimeError, Abort, AttributeError, TypeError, KeyError, ValueError) as e:
            # AttributeError and the like: a server answering in a shape it shouldn't; that server's row says so
            why = str(e) if isinstance(e, (RuntimeError, Abort)) else f"unexpected answer ({type(e).__name__})"
            why = redact(why)[:200]
            out["servers"].append({"server": label, "error": why})
            if label == "Plex":
                out["error"] = why
    out["users"] = len(users)
    print(json.dumps(out))
    return 0


def backup_dirs_local(con):
    """{name: the arr's folder} for every arr config folder under a mounted appdata (the names local discovery gives
    them). Only whether config.xml is there is looked at: it holds the API key and is never opened here."""
    root = (con.get("appdata") or "").rstrip("/")
    res = {}
    if not root or not os.path.isdir(root):
        return res
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= 3:
            dirs[:] = []
        dirs.sort()
        if "config.xml" in files and rel != ".":
            res[rel.replace(os.sep, "_")] = d
    return res


def backup_integrity(zpath, work):
    """open one backup zip, copy its database (the one *.db member) to a temp file and run PRAGMA integrity_check
    on that copy, read-only. config.xml in the zip is never read. -> (ok, db name, result lines)"""
    import shutil
    import zipfile
    tmp = os.path.join(work, "check.db")
    try:
        with zipfile.ZipFile(zpath) as zf:
            dbs = [i for i in zf.infolist() if not i.is_dir() and BACKUP_DB_RX.match(i.filename)]
            if not dbs:
                return False, "", ["no database file in the backup"]
            info = max(dbs, key=lambda i: i.file_size)
            if info.file_size > BACKUP_DB_MAX:
                return False, info.filename, [f"database is {info.file_size // 1024 ** 2} MB: too big to check here"]
            left = BACKUP_DB_MAX
            with zf.open(info) as src, open(tmp, "wb") as dst:
                while True:
                    buf = src.read(1024 * 1024)
                    if not buf:
                        break
                    left -= len(buf)
                    if left < 0:
                        return False, info.filename, ["database larger than it says: not checked"]
                    dst.write(buf)
        try:
            con = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True, timeout=5)
            try:
                rows = [str(r[0])[:200] for r in con.execute("PRAGMA integrity_check(20)").fetchall()]
            finally:
                con.close()
        except sqlite3.Error as e:
            return False, info.filename, [f"not a readable database: {str(e)[:160]}"]
        return rows == ["ok"], info.filename, rows[:5]
    finally:
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work, exist_ok=True)


def cmd_backup_check(model, args):
    """read-only: each arr's newest backup zip (Backups/scheduled or Backups/manual in its appdata folder, through the
    container's appdata mount) opened and its database checked with sqlite's integrity_check on a temp copy. Exit 1
    when one fails the check."""
    import glob as _glob
    import shutil
    import tempfile
    con = model.c.get("connection") or {}
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}, "note": None}
    if con.get("method") != "local":
        out["note"] = ("needs the appdata folder mounted (connection method local): the backups are read from each "
                       "app's Backups folder there")
        write_json_atomic(state_path(model, BACKUP_CHECK_REPORT), out, indent=1)
        print("BACKUP CHECK: not run (" + out["note"] + ")")
        return 0
    dirs = backup_dirs_local(con)
    # 1.1.3 (CHG-7): a folder the owner archived (_archived_folder, as discovery skips it) runs no app that could make
    # a new backup: named, not checked. One the config names as a library is checked like any other
    out["archived"] = sorted(n for n in dirs if _archived_folder(n) and n not in (model.c.get("instances") or {})
                             and os.path.isdir(os.path.join(dirs[n], "Backups")))
    bad = 0
    os.makedirs(model.state_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="backup-check-", dir=model.state_dir)
    try:
        for name, d in sorted(dirs.items()):
            if name in out["archived"] or not os.path.isdir(os.path.join(d, "Backups")):
                continue
            zips = [p for sub in ("scheduled", "manual") for p in _glob.glob(os.path.join(d, "Backups", sub, "*.zip"))]
            rec = {"app": other_arr_app(name) or next((a for a in ("radarr", "sonarr", "prowlarr")
                                                       if a in name.lower()), ""), "backup": None}
            if not zips:
                rec.update(ok=False, result=["no backup zip in Backups/scheduled or Backups/manual"])
                bad += 1
                out["instances"][name] = rec
                continue
            z = max(zips, key=os.path.getmtime)
            st = os.stat(z)
            rec.update(backup=os.path.basename(z)[:200], size=st.st_size,
                       made=datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                       age_days=round((time.time() - st.st_mtime) / 86400, 1))
            try:
                ok, db, lines = backup_integrity(z, work)
            except Exception as e:           # noqa: BLE001  a broken zip is the finding
                ok, db, lines = False, "", [f"can't open the zip: {redact(str(e))[:160]}"]
            rec.update(ok=ok, db=db, result=lines)
            bad += 0 if ok else 1
            out["instances"][name] = rec
    finally:
        shutil.rmtree(work, ignore_errors=True)
    write_json_atomic(state_path(model, BACKUP_CHECK_REPORT), out, indent=1)
    for name, r in out["instances"].items():
        state = "ok" if r.get("ok") else "PROBLEM: " + "; ".join(r.get("result") or [])
        print(f"  {name}: {r.get('backup') or '-'} {state}")
    for name in out["archived"]:
        print(f"  {name}: an archived copy, not checked")
    print(f"BACKUP CHECK: {len(out['instances'])} arr backup(s) checked, {bad} with a problem")
    return 1 if bad else 0


DISCOVER_MAX = 60             # discovered folders probed in one run (an appdata share holds far fewer arrs)


def _name_app_hint(n):
    """the app a discovered folder's name suggests, for one that didn't answer"""
    low = str(n).lower()
    return other_arr_app(n) or next((a for a in ("prowlarr", "radarr", "sonarr") if a in low), None)


def discover_rows(model, disc=None, probe=None):
    """every arr discovery finds, read-only: [{name, app, version, address, answering, error, configured, archived,
    duplicate_of, same_address, holyarrs}]. No key is ever in a row. disc: discover()'s answer (tests); probe(base,
    key, name) -> (base, status) (tests; default: API v3, then v1, with a protected client)."""
    disc = discover(model) if disc is None else disc
    probe = probe or _status_v3_or_v1
    configured = {n for n, ic in (model.c.get("instances") or {}).items() if isinstance(ic, dict)}
    names = sorted(disc)[:DISCOVER_MAX]

    def one(n):
        v = disc[n]
        r = {"name": n, "app": _name_app_hint(n), "version": None, "address": re.sub(r"/api/v\d+/?$", "", str(v[0])),
             "answering": False, "error": None, "configured": n in configured, "archived": _archived_folder(n),
             "duplicate_of": None, "same_address": [], "holyarrs": False}
        try:
            _base, st = probe(v[0], v[1], n)
        except Exception as e:                  # noqa: BLE001  one that doesn't answer is listed as such
            r["error"] = redact(str(e))[:120]
            return r
        r["answering"] = True
        r["app"] = str(st.get("appName") or "").lower()[:20] or r["app"]
        r["version"] = str(st.get("version") or "")[:30] or None
        r["holyarrs"] = is_holyarrs(st)
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(one, names))
    groups = collections.defaultdict(list)
    for r in rows:
        groups[_url_key(r["address"])].append(r)
    for g in groups.values():
        if len(g) < 2:
            continue
        lead = sorted(g, key=lambda r: (not r["configured"], not r["answering"], r["archived"], r["name"]))[0]
        for r in g:
            r["same_address"] = sorted(x["name"] for x in g if x is not r)
            if r is not lead:
                r["duplicate_of"] = lead["name"]
    return rows


def cmd_discover(model, args):
    """read-only: every Radarr, Sonarr, Lidarr, Readarr and Prowlarr the local or SSH discovery can see, each asked
    for its /system/status with a protected client, as one JSON line for the page's Settings → Find libraries. Never
    a key."""
    method = (model.c.get("connection") or {}).get("method") or "static"
    out = {"available": method in ("local", "ssh-discovery"), "method": method,
           "at": now().isoformat(timespec="seconds"), "found": [], "error": None}
    if out["available"]:
        try:
            out["found"] = discover_rows(model)
        except (Abort, Exception) as e:         # noqa: BLE001  said on the page instead of a traceback
            out["error"] = redact(str(e))[:200]
    print(json.dumps(out), flush=True)
    return 0


# ---------------------------------------------------------------- detect-apps (Settings → Integrations)
# block: (title, appdata folder-name pattern, the ports it usually answers on). A folder name is only a hint: an
# address counts only when an unauthenticated GET there identifies the app. No file inside any folder is read (their
# config files hold keys and passwords), and no credential is ever sent.
DETECT_APPS = collections.OrderedDict([
    ("qbit", ("qBittorrent", r"qbit", (8080, 8081, 8090))),
    ("sab", ("SABnzbd", r"sabnzbd", (8080, 8085, 8090))),
    ("nzbget", ("NZBGet", r"nzbget", (6789,))),
    ("transmission", ("Transmission", r"transmission", (9091,))),
    ("deluge", ("Deluge", r"deluge", (8112,))),
    # rTorrent has no usual port: an address counts only where an arr's own download client names it
    ("rtorrent", ("rTorrent", r"rtorrent|rutorrent", ())),
    ("plex", ("Plex", r"plex", (32400,))),
    ("jellyfin", ("Jellyfin", r"jellyfin", (8096,))),
    ("emby", ("Emby", r"emby", (8096, 8097))),
    ("tautulli", ("Tautulli", r"tautulli", (8181,))),
    ("seerr", ("Seerr", r"overseerr|jellyseerr|seerr", (5055,))),
    ("bazarr", ("Bazarr", r"bazarr", (6767,))),
])
DETECT_TIMEOUT = 2            # seconds a Look for apps probe or library read waits: an unreachable host costs this once


def detect_host_unreachable(e):
    """does this probe error say the whole host is out of reach (a timeout, no route), not just a closed port? Look for
    apps then asks that host nothing more, so unreachable apps cost one timeout per host, not one per port and path"""
    for x in (e, getattr(e, "reason", None), getattr(e, "__cause__", None)):
        if isinstance(x, (TimeoutError, socket.timeout)):
            return True
        if isinstance(x, OSError) and x.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.ETIMEDOUT):
            return True
        if isinstance(x, str) and "timed out" in x.lower():
            return True
    return "timed out" in str(e).lower()
DETECT_EXTRA_PORTS = 5        # an app with more folders than answers: its usual ports +1..+5 are asked too
DETECT_READ_MAX = 65536


def _detect_title(body):
    m = re.search(r"<title[^>]*>(.*?)</title>", body or "", re.I | re.S)
    return (m.group(1).strip() if m else "")[:200]


def _detect_json(body):
    try:
        d = json.loads(body or "")
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _detect_ver(v):
    v = str(v or "").strip()
    return v[:30] if re.match(r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,29}\Z", v) else None


def _id_title(word):
    return lambda st, h, b: (word in _detect_title(b).lower(), None)


def _id_sab(st, h, b):
    d = _detect_json(b)
    return st == 200 and d is not None and "version" in d and len(d) <= 3, _detect_ver((d or {}).get("version"))


def _id_nzbget(st, h, b):
    realm = str(h.get("WWW-Authenticate") or h.get("www-authenticate") or "").lower()
    return "nzbget" in realm or "nzbget" in _detect_title(b).lower(), None


def _id_transmission(st, h, b):
    """Transmission's RPC answers a request without its session id with 409 and the id in a header (or 401 with its
    realm when a login is set): no RPC method is sent"""
    hl = {str(k).lower(): v for k, v in (h or {}).items()}
    realm = str(hl.get("www-authenticate") or "").lower()
    return (st == 409 and "x-transmission-session-id" in hl) or (st == 401 and "transmission" in realm), None


def _id_rtorrent(st, h, b):
    """an XML-RPC endpoint (rTorrent's /RPC2 or ruTorrent's web server): its login realm, ruTorrent's page, or an
    XML-RPC answer to a plain GET"""
    realm = str(h.get("WWW-Authenticate") or h.get("www-authenticate") or "").lower()
    return ("rtorrent" in realm or "rutorrent" in realm or "rutorrent" in _detect_title(b).lower()
            or "<methodresponse" in str(b or "")[:4096].lower()), None


def _id_plex(st, h, b):
    m = re.search(r"<MediaContainer\b[^>]*>", b or "")
    if st != 200 or not m or "machineIdentifier=" not in m.group(0):
        return False, None
    v = re.search(r'\bversion="([^"]+)"', m.group(0))
    return True, _detect_ver(v.group(1) if v else None)


def _id_jellyfin(st, h, b):
    d = _detect_json(b) or {}
    return st == 200 and "jellyfin" in str(d.get("ProductName") or "").lower(), _detect_ver(d.get("Version"))


def _id_emby(st, h, b):
    d = _detect_json(b) or {}
    ok = st == 200 and bool(d.get("Version")) and bool(d.get("Id")) and \
        "jellyfin" not in str(d.get("ProductName") or "").lower()
    return ok, _detect_ver(d.get("Version"))


def _id_seerr(st, h, b):
    d = _detect_json(b) or {}
    return st == 200 and "version" in d and "commitTag" in d, _detect_ver(d.get("version"))


# block: [(path, identify(status, headers, body) -> (matched, version))]. Each path answers without a key or a login
# in that app: a WebUI's login page, a version or identity endpoint.
DETECT_PROBES = {
    "qbit": [("/", _id_title("qbittorrent"))],
    "sab": [("/api?mode=version&output=json", _id_sab), ("/sabnzbd/api?mode=version&output=json", _id_sab)],
    "nzbget": [("/", _id_nzbget)],
    "transmission": [("/transmission/rpc", _id_transmission)],
    "deluge": [("/", _id_title("deluge"))],
    "rtorrent": [("", _id_rtorrent)],
    "plex": [("/identity", _id_plex)],
    "jellyfin": [("/System/Info/Public", _id_jellyfin)],
    "emby": [("/emby/System/Info/Public", _id_emby)],
    "tautulli": [("/auth/login", _id_title("tautulli"))],
    "seerr": [("/api/v1/status", _id_seerr)],
    "bazarr": [("/", _id_title("bazarr"))],
}


class _SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    """follow a redirect only to the same scheme, host and port (a login page moving to /login), never elsewhere"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        a = urllib.parse.urlsplit(req.full_url)
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        b = urllib.parse.urlsplit(newurl)
        if (a.scheme, a.netloc) != (b.scheme, b.netloc):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def detect_get(url, timeout=DETECT_TIMEOUT):
    """one unauthenticated GET for detect-apps: no proxy, no cookie, no credential, same-origin redirects only, at
    most DETECT_READ_MAX bytes read. -> (status, headers, body text); a refused or timed-out port raises"""
    op = urllib.request.build_opener(_NoUrlLogin, urllib.request.ProxyHandler({}), _SameOriginRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": f"Optimizearr/{VERSION} detect", "Accept": "*/*"})
    try:
        r = op.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:      # a 401 or 403 still names some apps (NZBGet's realm)
        r = e
    try:
        body = r.read(DETECT_READ_MAX).decode("utf-8", "replace")
    finally:
        r.close()
    return getattr(r, "status", None) or r.code, dict(r.headers or {}), body


def detect_folders(con):
    """the top-level folder names in the appdata share: names only, nothing inside them is opened. local: listed on
    the mount; ssh-discovery: `ls -1` over SSH with a fixed argument list. -> [names]"""
    root = str(con.get("appdata") or "").rstrip("/")
    if not root:
        return []
    if con.get("method") == "local":
        try:
            return sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)))[:500]
        except OSError:
            return []
    if not con.get("ssh"):
        return []
    try:
        out = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", str(con["ssh"]),
                              "ls -1 -- " + shlex.quote(root)], capture_output=True, text=True, timeout=30,
                             check=True).stdout
    except Exception:                         # noqa: BLE001  no folder hints then; the ports are still probed
        return []
    return sorted(x.strip() for x in out.splitlines() if x.strip() and "/" not in x)[:500]


# an arr connection's implementation -> the blocks it may be (MediaBrowser is Emby's and Jellyfin's: the probe decides)
DETECT_ARR_IMPL = {"plex": ("plex",), "plexserver": ("plex",), "mediabrowser": ("jellyfin", "emby"),
                   "jellyfin": ("jellyfin",), "emby": ("emby",), "qbittorrent": ("qbit",), "sabnzbd": ("sab",),
                   "nzbget": ("nzbget",), "transmission": ("transmission",), "deluge": ("deluge",),
                   "rtorrent": ("rtorrent",)}
DETECT_ARR_FIELDS = ("host", "port", "useSsl", "urlBase")      # the only fields read; every other one is ignored
_DETECT_HOST_RX = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]{2,45}\])\Z")
_DETECT_URLBASE_RX = re.compile(r"^(?:/[A-Za-z0-9._~-]{1,60}){0,4}\Z")
DETECT_MAX_CANDIDATES = 40


def _detect_local_host(h, con_host):
    """an arr's host for an app, as reachable from here: localhost, 127.x, ::1, host.docker.internal and a bare
    container name (one label, no dots) mean the connection's host; anything else stays as it is"""
    low = h.lower().strip("[]")
    if low in ("localhost", "::1", "host.docker.internal") or low.startswith("127.") or \
            (re.match(r"^[a-z0-9][a-z0-9_-]*\Z", low) and not low.isdigit()):
        return con_host
    return h


def detect_arr_candidates(model, read=None):
    """addresses the Radarr and Sonarr libraries' own connections name: [(block, base url, library name, {"src":
    "downloadclient" | "notification", "arr_says": the address as the arr names it})]. Reads /notification and
    /downloadclient with a protected (read-only) client and keeps only host, port, useSsl and urlBase of Plex,
    Emby/Jellyfin (MediaBrowser), qBittorrent, Transmission, Deluge, rTorrent, SABnzbd and NZBGet entries: never a key,
    a user name or a password.
    A host this container may not reach as the arr names it (localhost, 127.x, a bare container name) gives two
    addresses: through the connection's host (or, with a static connection, the arr's own address's host) first, then
    as the arr names it; the identifying GET tells which answers.
    read(name, path) -> list (tests; default: the libraries discovery reaches). A library that can't be read adds
    nothing."""
    con = model.c.get("connection") or {}
    con_host = url_host(con.get("host") or "") if con.get("host") else ""
    all_insts = model.c.get("instances") or {}
    insts = {n for n, i in all_insts.items()
             if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr") and not str(n).startswith("_")}
    if read is None:
        if con.get("method", "static") == "static":
            # each library with its key set: one whose key is missing adds nothing (discover would stop on it)
            arrs = {n: (api_base(all_insts[n]["url"]), os.environ.get(all_insts[n].get("api_key_env") or ""))
                    for n in insts if all_insts[n].get("url") and os.environ.get(all_insts[n].get("api_key_env") or "")}
        else:
            try:
                arrs = discover(model)
            except (Abort, Exception):          # noqa: BLE001  no hints then; the default ports are still probed
                return []

        def read(n, path):
            if n not in arrs:
                return []
            r = Client(arrs[n][0], arrs[n][1], "?", n, True, retry_waits=[], timeout=DETECT_TIMEOUT).get(path)
            return r if isinstance(r, list) else []

    def read_lib(n):
        """a library's two lists; one that doesn't answer the first is not asked the second (bounded wait)"""
        got = {}
        for path in ("/notification", "/downloadclient"):
            try:
                got[path] = read(n, path) or []
            except Exception:                   # noqa: BLE001  one that doesn't answer adds nothing
                break
        return got
    # the libraries read side by side: unreachable ones wait their timeout together, not one after another
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        lists = dict(zip(sorted(insts), ex.map(read_lib, sorted(insts))))
    out = []
    for n in sorted(insts):
        try:
            own = urllib.parse.urlsplit(str(all_insts[n].get("url") or all_insts[n].get("discovery_url") or "")).hostname
        except ValueError:
            own = None
        # where a container name or localhost is looked for: the connection's host, else the arr's own host
        xhost = con_host or (url_host(own) if own and _DETECT_HOST_RX.match(own) and
                             _detect_local_host(own, "") == own else "")
        for path in ("/notification", "/downloadclient"):
            if path not in lists.get(n, {}):
                continue
            rows = lists[n][path]
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict):
                    continue
                blocks = DETECT_ARR_IMPL.get(str(row.get("implementation") or "").lower())
                if not blocks:
                    continue
                f = {x.get("name"): x.get("value") for x in row.get("fields") or []
                     if isinstance(x, dict) and x.get("name") in DETECT_ARR_FIELDS}
                host, port = str(f.get("host") or "").strip(), f.get("port")
                ub = str(f.get("urlBase") or "").strip().rstrip("/")
                ub = ("/" + ub.lstrip("/")) if ub else ""
                if blocks == ("transmission",) and ub.lower().endswith("/transmission"):
                    ub = ub[:-len("/transmission")]   # the arr's "/transmission/" is the RPC's own folder
                if not _DETECT_HOST_RX.match(host) or not isinstance(port, int) or not 0 < port < 65536 or \
                        not _DETECT_URLBASE_RX.match(ub):
                    continue
                scheme = "https" if f.get("useSsl") is True else "http"
                named = f"{scheme}://{url_host(host)}:{port}{ub}"
                alt = _detect_local_host(host, xhost) if xhost else host
                meta = {"src": path.strip("/"), "arr_says": named}
                bases = ([f"{scheme}://{url_host(alt)}:{port}{ub}"] if alt and alt != host else []) + [named]
                out += [(b, base, n, meta) for base in bases for b in blocks]
    seen, uniq = set(), []
    for c in out:
        if (c[0], c[1]) not in seen:
            seen.add((c[0], c[1]))
            uniq.append(c)
    return uniq[:DETECT_MAX_CANDIDATES]


def detect_apps(model, folders=None, get=None, candidates=None):
    """Settings → Integrations' Look for apps: which download clients, media servers and helpers run on the
    connection's host or at an address a library's own connections name. -> [{block, title, address, version,
    found (every address that answered: [{address, version, via}]), folders, found_by, configured}], one per app with
    a folder named like it or an address that identified it. Read-only: no key, no login, nothing inside a folder.
    candidates: detect_arr_candidates()'s list (tests)."""
    con = model.c.get("connection") or {}
    host = url_host(con.get("host") or "") if con.get("host") else ""
    folders = detect_folders(con) if folders is None else folders
    get = get or detect_get
    cands = detect_arr_candidates(model) if candidates is None else candidates
    jobs, seen, metas = [], set(), {}
    for b, base, via, *meta in cands:                       # the arrs' own addresses first, then the usual ports
        if b in DETECT_PROBES and (b, base) not in seen:
            seen.add((b, base))
            jobs.append((b, base, via))
            if meta and isinstance(meta[0], dict):
                metas[(b, base)] = meta[0]
    for b, (_t, _rx, ports) in DETECT_APPS.items():
        for port in ports if host else ():
            base = f"http://{host}:{port}"
            if (b, base) not in seen:
                seen.add((b, base))
                jobs.append((b, base, None))

    logins = {}
    dead, dead_lock = set(), threading.Lock()     # hosts that timed out: asked nothing more (bounded wait)

    def probe(job):
        b, base, via = job
        try:
            hk = (urllib.parse.urlsplit(base).hostname or "").lower()
        except ValueError:
            hk = ""
        for path, ident in DETECT_PROBES[b]:
            with dead_lock:
                if hk in dead:
                    break
            try:
                st, hd, body = get(base + path)
            except Exception as e:            # noqa: BLE001  nothing there
                if hk and detect_host_unreachable(e):
                    with dead_lock:
                        dead.add(hk)
                    break
                continue
            try:
                ok, ver = ident(st, hd, body)
            except Exception:                 # noqa: BLE001  not this app
                continue
            if ok:
                if b in DETECT_LOGIN_PROBES:
                    logins[(b, base)] = detect_login(get, base + DETECT_LOGIN_PROBES[b])
                return b, base, ver, via
        return b, None, None, via
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        hits = list(ex.map(probe, jobs))
    # an app with more folders than addresses that answered (two Bazarrs: bazarr, bazarr-korean) is asked again on
    # its usual ports +1..+DETECT_EXTRA_PORTS on the connection's host: the same identifying GETs, nothing more
    more = []
    for b, (_t, rx, ports) in DETECT_APPS.items():
        nf = len([f for f in folders if re.search(rx, str(f), re.I)])
        got = len({a for bb, a, _v, _via in hits if bb == b and a})
        if host and nf > got and b in DETECT_PROBES:
            for port in ports:
                for k in range(1, DETECT_EXTRA_PORTS + 1):
                    base = f"http://{host}:{port + k}"
                    if (b, base) not in seen and port + k < 65536:
                        seen.add((b, base))
                        more.append((b, base, None))
    if more:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            hits += list(ex.map(probe, more[:DETECT_MAX_CANDIDATES]))
    out = []
    for b, (title, rx, _ports) in DETECT_APPS.items():
        fs = [f for f in folders if re.search(rx, str(f), re.I)][:5]
        found, addrs = [], set()
        for bb, addr, ver, via in hits:
            if bb == b and addr and addr not in addrs:
                addrs.add(addr)
                m = metas.get((b, addr)) or {}
                lg = logins.get((b, addr))
                found.append(dict({"address": addr, "version": ver, "via": via},
                                  **({"login": lg} if isinstance(lg, bool) else {}),
                                  **({"src": m["src"]} if via and m.get("src") else {}),
                                  **({"arr_says": m["arr_says"]} if via and m.get("arr_says") else {})))
        found = detect_fold(found)
        if not fs and not found:
            continue
        found_by = [f"a folder named {f}" for f in fs] + [
            f"answered as {title} at {x['address']}" + (f" (named in {x['via']}'s connections)" if x["via"] else "")
            for x in found]
        blk = model.c.get(b)
        out.append({"block": b, "title": title, "address": found[0]["address"] if found else None,
                    "version": found[0]["version"] if found else None, "found": found[:6], "folders": fs,
                    "found_by": found_by, "configured": isinstance(blk, (dict, list)) and bool(blk)})
    return out


# 1.0.7: other apps that touch the same libraries, downloads or indexers, looked for by Look for apps the same way
# (a folder named like it in the appdata share, and an unauthenticated identifying GET on its usual port): they get no
# card, only a line on what Optimizearr does next to them. key: (title, folder-name pattern, usual ports). Recyclarr,
# Configarr, Decluttarr and Unpackerr are found by their folder only (no port is asked).
def _id_solver(st, h, b):
    """FlareSolverr and Byparr answer a plain GET with {"msg": "FlareSolverr is ready!", "version": ...}; Byparr's
    FastAPI page names it. Optimizearr's own Cloudflare cache ("cf-cache is working") is not a solver"""
    d = _detect_json(b) or {}
    msg = str(d.get("msg") or "").lower()
    name = ("FlareSolverr" if "flaresolverr" in msg else "Byparr" if "byparr" in msg or
            "byparr" in _detect_title(b).lower() else None)
    return st == 200 and name is not None, _detect_ver(d.get("version")), name


def _id_cfcache(st, h, b):
    d = _detect_json(b) or {}
    return st == 200 and str(d.get("msg") or "") == "cf-cache is working", _detect_ver(d.get("version")), None


def _id_title3(word):
    return lambda st, h, b: (word in _detect_title(b).lower(), None, None)


def _id_crossseed(st, h, b):
    """cross-seed's /api/ping answers "OK" without its API key"""
    return st == 200 and str(b or "").strip().strip('"').lower() in ("ok", "{\"status\":\"ok\"}"), None, None


DETECT_HELPERS = collections.OrderedDict([
    ("solver", ("Byparr or FlareSolverr", r"byparr|flaresolverr", (8191,),
                [("/", _id_solver), ("/docs", _id_solver)])),
    ("cfcache", ("A Cloudflare cookie cache", r"cf-?cache|byparr-cache", (8191, 8192), [("/health", _id_cfcache)])),
    ("recyclarr", ("Recyclarr", r"recyclarr", (), [])),
    ("configarr", ("Configarr", r"configarr", (), [])),
    ("profilarr", ("Profilarr", r"profilarr", (6868,), [("/", _id_title3("profilarr"))])),
    ("notifiarr", ("Notifiarr", r"notifiarr", (5454,), [("/", _id_title3("notifiarr"))])),
    ("cleanuparr", ("Cleanuparr", r"cleanuparr", (11011,), [("/", _id_title3("cleanuparr"))])),
    ("huntarr", ("Huntarr", r"huntarr", (9705,), [("/", _id_title3("huntarr"))])),
    ("decluttarr", ("Decluttarr", r"decluttarr", (), [])),
    ("unpackerr", ("Unpackerr", r"unpackerr", (), [])),
    ("cross-seed", ("cross-seed", r"cross-?seed", (2468,), [("/api/ping", _id_crossseed)])),
    # 1.0.9 (Apps → Recommendations): more tools that search or clean the queue, found by their folder only (no port
    # is asked: nothing new goes over the network)
    ("newtarr", ("NewtArr or NeutArr", r"newtarr|neutarr", (), [])),
    ("houndarr", ("Houndarr", r"houndarr", (), [])),
    ("nudgarr", ("Nudgarr", r"nudgarr", (), [])),
    ("rangarr", ("Rangarr", r"rangarr", (), [])),
    ("upgradinatorr", ("Upgradinatorr", r"upgradinatorr", (), [])),
    ("swaparr", ("Swaparr", r"swaparr", (), [])),
    ("qbitrr", ("qBitrr", r"qbitrr", (), [])),
    ("qbit_manage", ("qbit_manage", r"qbit[_-]?manage", (), [])),
])


def detect_helpers(model, folders, get=None):
    """the other apps of DETECT_HELPERS on the connection's host: [{key, title, name, folders, found: [{address,
    version}]}], one per app with a folder named like it or a usual port that identified it. Read-only: the same
    unauthenticated GETs as detect_apps, no key, no login, nothing inside a folder"""
    con = model.c.get("connection") or {}
    host = url_host(con.get("host") or "") if con.get("host") else ""
    get = get or detect_get
    jobs = [(k, f"http://{host}:{port}") for k, (_t, _rx, ports, probes) in DETECT_HELPERS.items() if probes
            for port in (ports if host else ())]

    def probe(job):
        k, base = job
        for path, ident in DETECT_HELPERS[k][3]:
            try:
                st, hd, body = get(base + path)
                ok, ver, name = ident(st, hd, body)
            except Exception:                 # noqa: BLE001  nothing there, or not this app
                continue
            if ok:
                return k, base, ver, name
        return k, None, None, None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        hits = list(ex.map(probe, jobs))
    out = []
    for k, (title, rx, _ports, _probes) in DETECT_HELPERS.items():
        fs = [f for f in folders or [] if re.search(rx, str(f), re.I)][:5]
        found = [{"address": a, "version": v} for kk, a, v, _n in hits if kk == k and a]
        if not fs and not found:
            continue
        names = [n for kk, a, _v, n in hits if kk == k and a and n]
        name = names[0] if names else (
            "Byparr" if k == "solver" and any("byparr" in f.lower() for f in fs) else
            "FlareSolverr" if k == "solver" and any("flaresolverr" in f.lower() for f in fs) else title)
        out.append({"key": k, "title": title, "name": name, "folders": fs, "found": found[:3]})
    return out


# an app whose login, if any, is known from one more unauthenticated GET: qBittorrent answers its version without a
# login only when its web UI asks for none (LAN bypass), and 401/403 when it asks for one
DETECT_LOGIN_PROBES = {"qbit": "/api/v2/app/version"}


def detect_login(get, url):
    """True: the app asked for a login (HTTP 401/403); False: it answered without one; None: not known. The same
    detect GET as the identifying one: no credential, no cookie"""
    try:
        st = get(url)[0]
    except Exception:                         # noqa: BLE001  not known then
        return None
    return True if st in (401, 403) else False if st == 200 else None


def detect_fold(found):
    """one server found twice: at the address an arr names (its download client) and on the usual port of the
    connection's host (the bridge gateway, 127.0.0.1). The same port and version, one named by an arr and one not:
    one row, the arr's address, with the other as "also". Two servers an arr names stay two rows"""
    def port(a):
        try:
            return urllib.parse.urlsplit(a).port
        except ValueError:
            return None
    out = []
    for x in found:
        twin = next((y for y in out if port(y["address"]) == port(x["address"]) and port(x["address"])
                     and y.get("version") == x.get("version") and
                     (bool(y.get("via")) != bool(x.get("via")) or
                      # one arr's entry tried two ways (as it names it, and through the host): one server
                      (x.get("via") and y.get("via") == x.get("via") and y.get("arr_says") and
                       y.get("arr_says") == x.get("arr_says")))), None)
        if twin is None:
            out.append(dict(x))
        elif x.get("via") and not twin.get("via"):
            out[out.index(twin)] = dict(x, also=twin["address"])
        elif x.get("via") and x["address"] == x.get("arr_says") != twin["address"]:
            # the address as the arr names it answers from here too: that one is shown, the other is "also"
            out[out.index(twin)] = dict(x, also=twin["address"])
        else:
            twin.setdefault("also", x["address"])
    return out


def cmd_detect_apps(model, args):
    """read-only: the download clients, media servers and helper apps on the connection's host (appdata folder names
    and an unauthenticated identifying GET on their usual ports), one JSON line for Settings → Integrations. Never a
    key, a login or a file inside an app's folder."""
    con = model.c.get("connection") or {}
    method = con.get("method") or "static"
    out = {"available": method in ("local", "ssh-discovery") and bool(con.get("host")), "method": method,
           "at": now().isoformat(timespec="seconds"), "apps": [], "error": None}
    if out["available"]:
        try:
            folders = detect_folders(con)
            out["apps"] = detect_apps(model, folders=folders)
            out["helpers"] = detect_helpers(model, folders)
        except (Abort, Exception) as e:         # noqa: BLE001  said on the page instead of a traceback
            out["error"] = redact(str(e))[:200]
    elif method == "static" and any(isinstance(i, dict) and i.get("app") in ("radarr", "sonarr")
                                    for i in (model.c.get("instances") or {}).values()):
        # no server to look around on, but the arrs' own download clients and connections still name addresses:
        # those alone are asked (the same identifying GET), never a usual port or a folder
        out["suggest_only"] = True
        try:
            out["apps"] = [a for a in detect_apps(model, folders=[]) if a.get("found")]
        except (Abort, Exception) as e:         # noqa: BLE001
            out["error"] = redact(str(e))[:200]
    elif method == "local" and con.get("appdata"):
        # no server address yet: the folder half still runs (no port is asked), so the cards can say "a folder
        # named ... is here: enter its address" rather than "Nothing new found"
        try:
            folders = detect_folders(con)
            out["apps"] = detect_apps(model, folders=folders, candidates=[])
            out["helpers"] = detect_helpers(model, folders)       # no host: folders only, no port is asked
        except (Abort, Exception) as e:         # noqa: BLE001
            out["error"] = redact(str(e))[:200]
    print(json.dumps(out), flush=True)
    return 0


# ---------------------------------------------------------------- profile-usage (the setup wizard's profiles step)
PROFILE_USAGE_MAX = 20          # libraries one lookup reads
PROFILE_USAGE_FORMATS = 40      # format names kept per profile


def profile_usage_rows(profiles, items):
    """[{name, titles, scored, formats}] for one library: every quality profile, how many of its movies or series use
    it, how many formats it scores and their names (the first PROFILE_USAGE_FORMATS: the wizard says which formats
    a Managed library would replace), most used first"""
    used = collections.Counter(i.get("qualityProfileId") for i in items or [] if isinstance(i, dict))
    rows = []
    for p in profiles or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        fis = [fi for fi in p.get("formatItems") or [] if isinstance(fi, dict) and fi.get("score")]
        rows.append({"name": str(p.get("name") or "")[:100], "titles": used.get(p.get("id"), 0), "scored": len(fis),
                     "formats": [str(fi.get("name") or "")[:100] for fi in fis if fi.get("name")][:PROFILE_USAGE_FORMATS],
                     **({"uhd": True} if is_4k_profile(p) else {})})
    return sorted(rows, key=lambda r: (-r["titles"], r["name"].lower()))[:60]


def cmd_profile_usage(model, args):
    """read-only: for each named Radarr/Sonarr (configured, or found by the local or SSH discovery), its quality
    profiles and how many titles use each, as one JSON line for the setup wizard. Never a key; GETs only, with a
    client that can't write."""
    names = [n.strip() for n in (args.names or "").split(",") if n.strip()]
    if not names or len(names) > PROFILE_USAGE_MAX or len(set(names)) != len(names) or \
            not all(INSTANCE_NAME_RX.match(n) and ".." not in n for n in names):
        die(f"--names: 1 to {PROFILE_USAGE_MAX} library names (letters, digits and . _ -), comma separated")
    out = {"at": now().isoformat(timespec="seconds"), "libraries": {}}
    static = (model.c.get("connection") or {}).get("method") == "static"
    disc, why = {}, {}
    # 1.1.3 (E-02): a static config is read one library at a time, so one with no key never hides the others; the
    # look around the appdata (local, SSH) is one look for all of them
    for ask in ([[n] for n in names if n in (model.c.get("instances") or {})] if static else [None]):
        model.discover_only = ask
        try:
            disc.update(discover(model))
        except (Abort, Exception, SystemExit) as e:      # noqa: BLE001  that library then says why it couldn't be read
            why.update({n: redact(str(e)) for n in ask or names})
        finally:
            model.discover_only = None

    def look(n):
        row = {"app": None, "profiles": [], "error": None}
        try:
            if n not in disc:
                raise RuntimeError(why.get(n) or "not found: not in the config with an address and key, and not found by discovery")
            base, st = _status_v3_or_v1(disc[n][0], disc[n][1], n)
            app = str(st.get("appName") or "").lower()
            cli = Client(base, disc[n][1], app, n, True, retry_waits=[], timeout=30)
            if app not in ("radarr", "sonarr"):
                raise RuntimeError(f"{app or 'this app'} is not a Radarr or Sonarr")
            row["app"] = app
            profs, items = cli.get("/qualityprofile"), cli.get("/movie" if app == "radarr" else "/series")
            row["profiles"] = profile_usage_rows(profs, items)
            row["facts"] = library_facts(app, items)           # 1.2.0: the setup wizard's step 3
        except (Abort, Exception) as e:         # noqa: BLE001  said on the page instead of a traceback
            row["error"] = redact(str(e))[:160]
        return row
    pool = ReadAhead(LISTS_AT_ONCE)                      # side by side (1.3.0): each reads a whole library's list
    rows = {n: pool.submit(look, n) for n in names}
    out["libraries"] = {n: f.result() for n, f in rows.items()}
    print(json.dumps(out), flush=True)
    return 0


UI_EXTRA_CMDS = {"posters": cmd_posters, "wanted": cmd_wanted, "now-playing": cmd_now_playing,
                 "backup-check": cmd_backup_check, "discover": cmd_discover, "detect-apps": cmd_detect_apps,
                 "profile-usage": cmd_profile_usage}


def cmd_load_report(model, args):
    """per library: how much RSS load it puts on the indexers, and whether it is idle enough to turn RSS off"""
    banner(model, "load-report")
    clients = connect(model, args.only)
    since = utc_from_ts(time.time() - 30 * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}}
    for n, (cli, app, ver) in clients.items():
        ic = _safe_get(cli, "/config/indexer", {}) or {}
        iv = ic.get("rssSyncInterval")
        rss = [i for i in _safe_get(cli, "/indexer", []) or [] if i.get("enableRss")]
        items = _safe_get(cli, "/movie" if app == "radarr" else "/series", []) or []
        mon = sum(1 for i in items if i.get("monitored"))
        try:
            grabs = len(history_since(cli, since, ["grabbed"]))
        except Exception:
            grabs = None
        calls = round(1440 / iv * len(rss)) if iv else 0
        idle = grabs == 0 and iv
        out["instances"][n] = {"app": app, "monitored": mon, "rss_interval": iv, "rss_indexers": len(rss),
                               "rss_calls_per_day": calls, "grabs_30d": grabs, "idle": bool(idle)}
        print(f"  {n}: {mon} monitored, RSS every {iv} min on {len(rss)} indexer(s) = ~{calls:,} calls/day, "
              f"{grabs if grabs is not None else '?'} grab(s) in 30 days" +
              (" -> idle: set Settings → Indexers → RSS Sync Interval to 0 (searches still work)" if idle else ""))
    try:
        pcli = prowlarr_client(model, discover(model))[0]
        if isinstance(pcli, Client):
            b = prowlarr_budget(pcli)
            out["prowlarr"] = b["indexers"]
            tot = sum(i["used"] for i in b["indexers"])
            print(f"  Prowlarr: {tot} queries (search + RSS) in 24 h across {len(b['indexers'])} indexers")
    except (Abort, Exception):
        pass
    write_json_atomic(state_path(model, "load-report.json"), out)
    idle = [n for n, v in out["instances"].items() if v["idle"]]
    print(f"\nLOAD REPORT: {sum(v['rss_calls_per_day'] for v in out['instances'].values()):,} RSS calls/day; "
          f"{len(idle)} idle librar{'y' if len(idle) == 1 else 'ies'}")
    return 0


# ================================================================= overlay pin / restore
def cmd_overlay_pin(model, args):
    banner(model, "overlay-pin")
    clients = connect(model, args.only) if getattr(args, "only", None) else connect(model)
    changed = 0
    for n, block in (model.o.get("instances") or {}).items():
        if n not in clients:
            continue
        cli, app, ver = clients[n]
        idk = WATCH_ID.get(app)
        if not idk:
            continue
        items = cli.get("/series" if app == "sonarr" else "/movie") or []
        find = overlay_finder(items, idk)       # as resolve_overlay finds them: each entry pins its own title only
        twice = {}
        resolve_overlay(model, n, items, app, twice)
        k, unresolved = 0, []
        for v, lst in overlay_lists(model, n, idk):
            for e in lst:
                if e.get(idk):
                    continue
                s = find(e)
                if s is None:
                    unresolved.append(overlay_entry_words(e, idk))
                elif overlay_entry_words(s, idk) in twice:
                    continue                            # in two lists: with an id on both, the file's order would decide
                elif s.get(idk):                        # a title with no TVDB/TMDB id pins nothing
                    e[idk] = s[idk]
                    k += 1
        changed += k
        print(f"  {n}: {k} titles pinned; unresolved: {unresolved[:10]}")
        if twice:
            print(f"  {n}: in more than one list, not pinned: {', '.join(sorted(twice)[:10])}. Keep each in one list")
    if args.apply and changed:
        write_json_atomic(os.path.realpath(model.overlay_path), model.o, indent=2, ensure_ascii=False)
        print(f"wrote {model.overlay_path}")
    elif changed:
        print("dry run (add --apply to write the overlay file)")
    return 0


DIFF_CAP = 200
PROFILE_FIELDS = ("cutoff", "upgradeAllowed", "minFormatScore", "cutoffFormatScore", "minUpgradeFormatScore",
                  "language")



def _named(rows):
    return {str(r.get("name")): r for r in rows or [] if isinstance(r, dict) and r.get("name") is not None}


def _dict_diff(a, b, skip=("id",)):
    a, b = (a if isinstance(a, dict) else {}), (b if isinstance(b, dict) else {})
    return [{"key": k, "old": a.get(k), "new": b.get(k)} for k in sorted(set(a) | set(b))
            if k not in skip and json.dumps(a.get(k), sort_keys=True) != json.dumps(b.get(k), sort_keys=True)]


def _rows_diff(a, b, key):
    """the delay or release profiles (key) that differ between snapshots a and b, matched by id: [{"name", "how"
    (added | removed | changed), "fields"}], [] when either copy doesn't hold them. Tags are shown by label"""
    if not isinstance(a.get(key), list) or not isinstance(b.get(key), list):
        return []

    def rows(s):
        labels = {t.get("id"): str(t.get("label") or t.get("id")) for t in s.get("tag") or [] if isinstance(t, dict)}
        return {x.get("id"): dict(x, **({"tags": sorted(labels.get(t, str(t)) for t in x["tags"])}
                                        if isinstance(x.get("tags"), list) else {}))
                for x in s[key] if isinstance(x, dict)}
    ra, rb, out = rows(a), rows(b), []
    for i in sorted(set(ra) | set(rb), key=str):
        x, y = ra.get(i), rb.get(i)
        r = y or x
        name = str(r.get("name") or (f"#{i}" if key == "releaseprofile" else "the default" if not r.get("tags") else
                                     "for " + ", ".join(r["tags"])))
        fields = _dict_diff(x, y) if x and y else []
        if fields or not (x and y):
            out.append({"name": name, "how": "changed" if x and y else "added" if y else "removed", "fields": fields})
    return out


def case_renames(old_names, new_names):
    """names that differ only in capital letters, paired: [(old, new)] where old is only in old_names, new only in
    new_names and the two are equal ignoring case (each paired once)"""
    only_old = sorted(set(old_names) - set(new_names))
    only_new = {}
    for n in sorted(set(new_names) - set(old_names)):
        only_new.setdefault(n.lower(), []).append(n)
    out = []
    for o in only_old:
        cand = only_new.get(o.lower())
        if cand:
            out.append((o, cand.pop(0)))
    return out


def backup_diff(a, b):
    """what changed from snapshot a to snapshot b (one instance's arrtool backup each): custom formats, quality
    profiles (settings and format scores), size limits, naming, media management, delay and release profiles
    (when both copies hold them) and title -> profile assignments.
    A custom format renamed only in its capital letters is one "renamed" change, not a removed and an added one (in a
    profile's scores too: its score is compared across the rename). Pure; lists are capped at DIFF_CAP (each capped
    list's full length is kept in *_total)."""
    out = {}
    ca, cb = _named(a.get("customformat")), _named(b.get("customformat"))
    ren = case_renames(ca, cb)
    ren_old, ren_new = {o for o, _ in ren}, {n for _, n in ren}
    added = sorted(set(cb) - set(ca) - ren_new)
    removed = sorted(set(ca) - set(cb) - ren_old)
    changed = sorted(n for n in set(ca) & set(cb) if norm_all(ca[n]) != norm_all(cb[n]))
    out["formats"] = {"added": added[:DIFF_CAP], "removed": removed[:DIFF_CAP], "changed": changed[:DIFF_CAP],
                      "renamed": [list(x) for x in ren[:DIFF_CAP]]}
    out["formats_total"] = len(added) + len(removed) + len(changed) + len(ren)
    pa, pb = _named(a.get("qualityprofile")), _named(b.get("qualityprofile"))
    profs = []
    for n in sorted(set(pa) & set(pb)):
        x, y = pa[n], pb[n]
        fields = [d for d in _dict_diff({k: x.get(k) for k in PROFILE_FIELDS}, {k: y.get(k) for k in PROFILE_FIELDS})]
        sx = {str(f.get("name")): f.get("score") for f in x.get("formatItems") or [] if isinstance(f, dict)}
        sy = {str(f.get("name")): f.get("score") for f in y.get("formatItems") or [] if isinstance(f, dict)}
        pairs = dict(case_renames(sx, sy))                # old name -> new name, capital letters only
        paired_new = set(pairs.values())
        scores = []
        for k in sorted(set(sx) | set(sy)):
            if k in paired_new:
                continue
            if k in pairs:
                if (sx.get(k) or 0) != (sy.get(pairs[k]) or 0):
                    scores.append({"format": pairs[k], "renamed_from": k, "old": sx.get(k), "new": sy.get(pairs[k])})
            elif (sx.get(k) or 0) != (sy.get(k) or 0):
                scores.append({"format": k, "old": sx.get(k), "new": sy.get(k)})
        quals = json.dumps(x.get("items"), sort_keys=True) != json.dumps(y.get("items"), sort_keys=True)
        if fields or scores or quals:
            profs.append({"name": n, "fields": fields, "scores": scores[:DIFF_CAP], "scores_total": len(scores),
                          "qualities_changed": quals})
    out["profiles"] = {"added": sorted(set(pb) - set(pa)), "removed": sorted(set(pa) - set(pb)), "changed": profs}

    def qd(rows):
        return {str((r.get("quality") or {}).get("name") or r.get("title")): r for r in rows or [] if isinstance(r, dict)}
    qa, qb = qd(a.get("qualitydefinition")), qd(b.get("qualitydefinition"))
    out["sizes"] = [{"quality": k, "old": {f: (qa.get(k) or {}).get(f) for f in ("minSize", "preferredSize", "maxSize")},
                     "new": {f: (qb.get(k) or {}).get(f) for f in ("minSize", "preferredSize", "maxSize")}}
                    for k in sorted(set(qa) | set(qb))
                    if any((qa.get(k) or {}).get(f) != (qb.get(k) or {}).get(f)
                           for f in ("minSize", "preferredSize", "maxSize"))][:DIFF_CAP]
    out["naming"] = _dict_diff(a.get("config/naming"), b.get("config/naming"))[:DIFF_CAP]
    out["mediamanagement"] = _dict_diff(a.get("config/mediamanagement"), b.get("config/mediamanagement"))[:DIFF_CAP]
    out["delay"], out["release"] = (_rows_diff(a, b, k)[:DIFF_CAP] for k in ("delayprofile", "releaseprofile"))
    ma = a.get("profile_map") if isinstance(a.get("profile_map"), dict) else {}
    mb = b.get("profile_map") if isinstance(b.get("profile_map"), dict) else {}
    ia, ib = a.get("title_ids"), b.get("title_ids")
    if isinstance(ia, dict) and isinstance(ib, dict):         # 1.2.10: a library set up again gives its titles new ids
        ma, mb = ({(f"x{t[k][0]}" if isinstance(t.get(k), list) and t[k] and t[k][0] else k): v for k, v in m.items()}
                  for m, t in ((ma, ia), (mb, ib)))
    out["titles"] = {"moved": sum(1 for k in set(ma) & set(mb) if ma[k] != mb[k]), "added": len(set(mb) - set(ma)),
                     "removed": len(set(ma) - set(mb))}
    out["changes"] = (out["formats_total"] + len(out["profiles"]["added"]) +
                      len(out["profiles"]["removed"]) + len(profs) + len(out["sizes"]) + len(out["naming"]) +
                      len(out["mediamanagement"]) + len(out["delay"]) + len(out["release"]) + out["titles"]["moved"])
    return out


COMPARE_FIELD_WORDS = {"cutoff": "Upgrade until quality", "upgradeAllowed": "Upgrades allowed",
                       "minFormatScore": "Minimum custom format score", "cutoffFormatScore": "Upgrade until score",
                       "minUpgradeFormatScore": "Minimum score increment", "language": "Language"}


def camel_words(k):
    """an arr setting's key in words: "copyUsingHardlinks" -> "Copy using hardlinks" (the key stays on hover)"""
    w = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(k)).replace("_", " ").strip().lower()
    return w[:1].upper() + w[1:]


# ---- what a restore puts back: the backup laid beside the library, by the same comparison as Compare
RESTORE_LIST_HEAD = "goes back to the backup's (now -> backup):"       # the dry run's list (service.py reads it back)
RESTORE_SAME = "formats, profiles, sizes, naming and settings are as in the backup already"
RESTORE_LEFT_HEAD = "not as in the backup (now -> backup):"
RESTORE_AGAIN = "monitored again: "        # what a restore turns on again (1.2.6): the count, then the names under
RESTORE_AGAIN_HEAD = "the ones monitored again:"                       # this line (service.py reads both back)
RESTORE_STAY = "stays unmonitored, no file now: "    # what it leaves off, or the app would download it again (1.3.1, H4-1)
RESTORE_STAY_HEAD = "the ones that stay unmonitored:"


def _shared(a, b):
    """two values cut to what both can say: an object to the keys both have (an app of another version adds or drops
    some, and a restore can't set those), a list of plain values in one order, 2.0 as 2"""
    if isinstance(a, dict) and isinstance(b, dict):
        both = {k: _shared(a[k], b[k]) for k in a if k in b}
        return {k: v[0] for k, v in both.items()}, {k: v[1] for k, v in both.items()}
    if isinstance(a, list) and isinstance(b, list):
        if not any(isinstance(x, (dict, list)) for x in a + b):
            return sorted(a, key=str), sorted(b, key=str)
        if len(a) == len(b):
            both = [_shared(x, y) for x, y in zip(a, b)]
            return [x for x, _ in both], [y for _, y in both]
        return a, b
    return tuple(int(x) if isinstance(x, float) and x.is_integer() else x for x in (a, b))


def _restore_cf(c):
    """a format with an unset "except language" read as off: an app that knows the setting answers off for a backup
    from before it"""
    specs = []
    for s in c.get("specifications") or []:
        f = s.get("fields")
        if s.get("implementation") == "LanguageSpecification" and isinstance(f, list):
            f = [x for x in f if x.get("name") != "exceptLanguage" or x.get("value") is not None]
            if not any(x.get("name") == "exceptLanguage" for x in f):
                f = f + [{"name": "exceptLanguage", "value": False}]
            s = dict(s, fields=f)
        specs.append(s)
    return dict(c, specifications=specs)


def restore_read(cli, app, s):
    """the library as it is now, in a backup's shape, for restore_compare. Reads only; an answer of the wrong shape
    is an error, never "no difference" """
    shapes = dict(RESTORE_SNAP_SHAPES)
    for k in ("delayprofile", "tag") + (("releaseprofile",) if app == "sonarr" else ()):
        if s.get(k) is not None:
            shapes[k] = list
    live = {k: cli.get("/" + k) for k in shapes}
    bad = sorted(k for k, t in shapes.items() if not isinstance(live[k], t))
    if bad:
        raise RuntimeError(f"the reply for {', '.join(bad)} is not the JSON it should be")
    return live


def restore_compare(s, live, app, ver, sizes=True, done=False):
    """(backup_diff from the library now to what a restore of s leaves, notes on what a restore leaves alone). Left out,
    because a restore doesn't touch or can't set them: profiles made since the backup, settings the app's other version
    lacks, quality sizes where Sonarr 4 and 5 keep them apart (or sizes False: the app's gate refuses them), and a
    release profile Sonarr 5 can't save. done: after the writes, when a delay or release profile deleted since the
    backup is back under a new id. Pure"""
    to5, from5 = sizes_in_profiles(app, ver), sizes_in_profiles(app, s.get("version"))
    notes, a, b = [], {}, {}
    b["customformat"] = [_restore_cf(c) for c in s["customformat"]]
    a["customformat"] = [_restore_cf(c) for c in live["customformat"]]
    names = {str(c.get("name")).lower() for c in b["customformat"]}
    want, have = _named(s["qualityprofile"]), _named(live["qualityprofile"])
    a["qualityprofile"], b["qualityprofile"] = [], []
    for n, p in want.items():
        if to5 and not from5:
            p = copy.deepcopy(p)
            backup_sizes_into_profile(p, s.get("qualitydefinition"))
        if n not in have:
            b["qualityprofile"].append(p)
            continue
        x, y = _shared({k: v for k, v in have[n].items() if k != "formatItems"},
                       {k: v for k, v in p.items() if k != "formatItems"})
        # a format the restore deletes takes its score with it: said once, as the deleted format
        a["qualityprofile"].append(dict(x, formatItems=[f for f in have[n].get("formatItems") or []
                                                        if str(f.get("name")).lower() in names]))
        b["qualityprofile"].append(dict(y, formatItems=p.get("formatItems")))
    since = sorted(set(have) - set(want))
    if since:
        notes.append("left in place, made since the backup: quality profile " + ", ".join(f"'{n}'" for n in since))
    if sizes and not to5 and not from5:
        qname = lambda r: str((r.get("quality") or {}).get("name") or r.get("title"))  # noqa: E731
        both = {qname(r) for r in live["qualitydefinition"]} & {qname(r) for r in s["qualitydefinition"]}
        for side, rows in ((a, live), (b, s)):
            side["qualitydefinition"] = [r for r in rows["qualitydefinition"] if qname(r) in both]
    for k in ("config/naming", "config/mediamanagement"):
        a[k], b[k] = _shared(live[k], s[k])
    a["tag"], b["tag"] = live.get("tag"), s.get("tag")
    for k, word in (("delayprofile", "delay profile"), ("releaseprofile", "release profile")):
        if s.get(k) is None or live.get(k) is None:
            continue
        now_, was = {x.get("id"): x for x in live[k]}, {x.get("id"): x for x in s[k]}
        if k == "releaseprofile" and to5:
            for i, x in list(was.items()):
                if not x.get("indexerId") and (i not in now_ or stable_hash(now_[i]) != stable_hash(x)):
                    notes.append(f"not restored: release profile '{x.get('name') or i}' ({ANY_INDEXER_V5}). Set it back "
                                 "by hand in Sonarr")
                    now_.pop(i, None)
                    was.pop(i)
        same = lambda x: stable_hash({f: v for f, v in x.items() if f not in ("id", "order")})  # noqa: E731
        for i, x in was.items():
            if done and i not in now_:
                j = next((j for j, y in now_.items() if j not in was and same(_shared(y, x)[0]) == same(
                    _shared(y, x)[1])), None)
                if j is not None:
                    now_[i] = dict(now_.pop(j), id=i, order=x.get("order"))
        extra = [i for i in now_ if i not in was]
        if extra:
            notes.append(f"left in place, made since the backup: {plural_n(len(extra), word)}")
        pairs = {i: _shared(now_[i], was[i]) for i in was if i in now_}
        a[k] = [x for x, _ in pairs.values()]
        b[k] = [pairs[i][1] if i in pairs else x for i, x in was.items()]
    return backup_diff(a, b), a, b, notes


def _restore_val(x):
    if isinstance(x, dict) and x.get("name") is not None:
        x = x["name"]
    return ("not set" if x is None else "on" if x is True else "off" if x is False else "(empty)" if x in ("", []) else
            ", ".join(map(str, x)) if isinstance(x, list) and not any(isinstance(y, (dict, list)) for y in x) else
            cf_cut(x if isinstance(x, str) else json.dumps(x), 600))


def cf_all_lines(old, new, aliases=None):
    """cf_change_lines, and what norm_all sees beside it: the switch, and conditions with another name"""
    L, on = cf_change_lines(old, new, aliases), [bool(x.get(RENAME_SWITCH)) for x in (old, new)]
    if on[0] != on[1]:
        L.append(f"Include Custom Format when Renaming: {_restore_val(on[0])} -> {_restore_val(on[1])}")
    x, y = ({str(s.get("name")) for s in c.get("specifications") or []} for c in (old, new))
    if x != y and norm(dict(old, name="")) == norm(dict(new, name="")):
        L.append("condition names: " + ", ".join(f"'{cf_cut(n)}'" for n in sorted(x - y)[:6]) + " -> "
                 + ", ".join(f"'{cf_cut(n)}'" for n in sorted(y - x)[:6]))
    return L or ["the names of its conditions"]


def restore_lines(d, a, b, aliases=None):
    """restore_compare's differences, a line each: what it is, then "now -> backup". aliases: as cf_change_lines"""
    L, f = [], d["formats"]
    ca, cb = _named(a.get("customformat")), _named(b.get("customformat"))
    L += [f"custom format '{n}': made again" for n in f["added"]]
    L += [f"custom format '{n}': deleted (it isn't in the backup)" for n in f["removed"]]
    L += [f"custom format '{n}': {'; '.join(cf_all_lines(ca[n], cb[n], aliases))}" for n in f["changed"]]
    L += [f"custom format '{o}': renamed to '{n}'" for o, n in f["renamed"]]
    left = d["formats_total"] - len(L)
    if left > 0:
        L.append(f"and {plural_n(left, 'more custom format')}")
    pa, pb = _named(a.get("qualityprofile")), _named(b.get("qualityprofile"))
    size = lambda v: "min {}, preferred {}, max {}".format(*(  # noqa: E731
        _restore_val((v or {}).get(k)) for k in ("minSize", "preferredSize", "maxSize")))
    L += [f"quality profile '{n}': made again" for n in d["profiles"]["added"]]
    for p in d["profiles"]["changed"]:
        n = p["name"]
        for x in p["fields"]:
            old, new = (cutoff_name(pa[n]), cutoff_name(pb[n])) if x["key"] == "cutoff" else (x["old"], x["new"])
            L.append(f"quality profile '{n}': {COMPARE_FIELD_WORDS.get(x['key'], x['key'])}: "
                     f"{_restore_val(old)} -> {_restore_val(new)}")
        if p["qualities_changed"]:
            la, lb = quality_layout(pa[n].get("items")), quality_layout(pb[n].get("items"))
            sa, sb = ({_qname(i): size(i) for i in leaf_items(x)} for x in (pa[n], pb[n]))
            moved = [q for q in sb if q in sa and sa[q] != sb[q]]
            if la != lb:
                wa, wb = allowed_layout(pa[n].get("items")), allowed_layout(pb[n].get("items"))
                L.append(f"quality profile '{n}': allowed qualities: {wa} -> {wb}" if wa != wb else
                         f"quality profile '{n}': the order or grouping of qualities it doesn't allow")
            L += [f"quality profile '{n}': size of {q}: {sa[q]} -> {sb[q]} MB/min" for q in moved]
            if la == lb and not moved:
                L.append(f"quality profile '{n}': details of its quality list")
        for x in p["scores"]:
            L.append(f"quality profile '{n}': score of '{x['format']}': {x['old'] or 0} -> {x['new'] or 0}")
        if p["scores_total"] > len(p["scores"]):
            L.append(f"quality profile '{n}': and {plural_n(p['scores_total'] - len(p['scores']), 'more score')}")
    L += [f"size limit {x['quality']}: {size(x['old'])} -> {size(x['new'])} MB/min" for x in d["sizes"]]
    for k, word in (("naming", "naming"), ("mediamanagement", "media management")):
        L += [f"{word}: {camel_words(x['key'])}: {_restore_val(x['old'])} -> {_restore_val(x['new'])}" for x in d[k]]
    for k, word in (("delay", "delay profile"), ("release", "release profile")):
        for r in d[k]:
            L += [f"{word} '{r['name']}': made again"] if r["how"] == "added" else [
                f"{word} '{r['name']}': {camel_words(x['key'])}: {_restore_val(x['old'])} -> {_restore_val(x['new'])}"
                for x in r["fields"]]
    return L


def restore_sizes_ok(cli):
    """whether a restore may write the global quality sizes here (Sonarr 5's gate refuses them)"""
    return "/qualitydefinition/update" not in (getattr(cli, "blocked_paths", None) or {})


def restore_left(cli, app, s, ver, titles=True, aliases=None):
    """after a restore's last write: the library read again and laid beside the backup -> a line for each thing that is
    still different, [] when none is. Read again a few seconds apart while something is (an app may still answer the
    quality sizes it had), never written again. titles False: not the titles' profiles (the caller lists those already)"""
    was = {p.get("id") for p in s["qualityprofile"]}
    known = dict(s, profile_map={i: p for i, p in (s.get("profile_map") or {}).items() if p in was})

    def look():
        d, a, b, _ = restore_compare(s, restore_read(cli, app, s), app, ver, restore_sizes_ok(cli), done=True)
        k = restore_title_moves(cli, app, known) if titles else 0
        return restore_lines(d, a, b, aliases) + (
            [f"{plural_n(k, 'title')} not in the profile {'it' if k == 1 else 'they'} had then"] if k else [])
    return read_until(look, lambda left: not left)[0]


def restore_stopped(names, n, how, back):
    """what a Restore that stopped at library n says: an Apply's line of how far it got, then how to go on"""
    rest = names[names.index(n) + 1:]
    return (f"{stopped_at(names, n, how)}\nto go on: run the same restore again"
            + (f", or only what is left with --only {' '.join(rest)}" if rest else "")
            + f". To undo it, go back to the backup it took first: {back}")


def restore_applies(folder):
    """the folders whose Applies a restore of this backup goes back over, oldest first: its own, and each later one"""
    folder = os.path.abspath(folder)
    stamp = lambda x: (re.findall(r"\d{8}-\d{6}", os.path.basename(x)) or [""])[-1]  # noqa: E731
    later = [x for x in glob.glob(os.path.join(glob.escape(os.path.dirname(folder)), "pre-apply-*"))
             if stamp(x) > (stamp(folder) or "~")]
    return sorted({folder, *later}, key=lambda x: (stamp(x), x))


def restore_saved(d, n):
    """an Apply's UnmonitorList for library n -> ({(id, key, season or None): [title, its phase, the numbers of that
    season's episodes that were off before (None: not known; [] for a whole title)]}, damaged lines), or None: it has
    none (an Apply before 1.2.6, or one that unmonitored nothing), or it can't be read. A last line that a crash cut off
    isn't damage: nothing was sent before a whole "planned" row was there"""
    try:
        with open(os.path.join(d, UNMONITORED_FILE), encoding="utf-8", errors="replace") as fh:
            lines = [x for x in fh if x.strip()]
    except OSError:
        return None
    out, bad = {}, 0
    for i, x in enumerate(lines):
        try:
            r = json.loads(x)
        except ValueError:
            r = None
        s = r.get("seasons") if isinstance(r, dict) else None
        if not isinstance(r, dict) or not _plain_int(r.get("id")) or not isinstance(r.get("key"), str) or \
                r.get("phase") not in ("planned", "done", "back") or \
                not (s is None or isinstance(s, list) and s and all(_plain_int(y) for y in s)):
            bad += not (i == len(lines) - 1 and not x.endswith("\n"))
            continue
        if r.get("library") != n:
            continue
        for part in [None] if s is None else s:
            k = (r["id"], r["key"], part)
            if r["phase"] == "planned":
                off = r["off"].get(str(part)) if isinstance(r.get("off"), dict) else None
                out[k] = [str(r.get("title") or r["key"]), "planned", [] if part is None else
                          off if isinstance(off, list) and all(_plain_int(y) for y in off) else None]
            elif k in out:
                out[k][1] = r["phase"]
    return out, bad


def apply_log_changed(d, n):
    """does that Apply's own log say it wrote to library n? None: the folder has no log. A log that can't be read is a yes"""
    try:
        with open(os.path.join(d, "apply.log"), encoding="utf-8", errors="replace") as fh:
            return any(int(k) > 0 for k in re.findall(rf"(?m)^--- applying {re.escape(n)} \((\d+) changes\)", fh.read()))
    except FileNotFoundError:
        return None
    except OSError:
        return True


def restore_unmonitored(folder, n):
    """1.2.3 (F4-1): (titles, series with seasons, Applies nobody can tell it of) that the Apply that took this backup, or a later one, unmonitored in
    library n (Leaving Soon): a backup holds no monitored state, so a restore leaves them. From the Applies' own
    journals, which keep a long list of ids as its length: a count, never whether they are monitored again since.
    Only Applies without a list of their own (restore_saved): the others' titles are restore_again's. 1.3.0 (C15-6): an
    Apply that wrote to n and whose journal is gone, can't be read or has a damaged line is counted as not known"""
    titles, seasons, unsure = 0, set(), 0
    for d in restore_applies(folder):
        if restore_saved(d, n) is not None:
            continue
        try:
            with open(os.path.join(d, "journal.jsonl"), encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except FileNotFoundError:                # made with its first write: none is right for an Apply that wrote nothing
            unsure += apply_log_changed(d, n) is True
            continue
        except OSError:
            unsure += apply_log_changed(d, n) is not False
            continue
        sent = bad = 0
        for i, x in enumerate(lines):
            try:
                r = json.loads(x)
            except ValueError:                   # the last one may be cut off by a crash: nothing was sent before it was whole
                bad += bool(x.strip()) and (i < len(lines) - 1 or x.endswith("\n"))
                continue
            if not isinstance(r, dict) or r.get("instance") != n or r.get("method") != "PUT":
                continue
            path, body = str(r.get("path")), r.get("body")
            if path in ("/movie/editor", "/series/editor"):
                if r.get("phase") == "attempt":
                    body = body if isinstance(body, dict) and body.get("monitored") is False else {}
                    key = "movieIds" if path == "/movie/editor" else "seriesIds"
                    sent = len(body.get(key) or []) or (body.get("_lists") or {}).get(key) or 0
                else:
                    titles, sent = titles + (sent if r.get("phase") != "error" else 0), 0
            elif re.match(r"/series/\d+\Z", path) and r.get("phase") in ("ok", "unknown"):
                seasons.add(path)                # an Apply saves a series' own record only for this
        unsure += bool(bad) and apply_log_changed(d, n) is not False
    return titles, len(seasons), unsure


def restore_unmonitored_words(folder, app, n):
    """what a restore says of them, or "" when there are none"""
    titles, series, unsure = restore_unmonitored(folder, n)
    what = [plural_n(titles, "title")] * bool(titles) + [f"seasons of {series} series"] * bool(series)
    ap = app.capitalize()
    return "; ".join(
        [f"{' and '.join(what)} an Apply unmonitored (Leaving Soon): turn monitoring on again in {ap} where you want it"] * bool(what)
        + [f"couldn't tell whether {'an Apply' if unsure == 1 else f'{unsure} Applies'} unmonitored titles (Leaving Soon): "
           f"{'its journal' if unsure == 1 else 'their journals'} can't be read. Look in {ap}"] * bool(unsure))


def restore_again(cli, app, folder, n):
    """1.2.6 (F4-1): what a restore of this backup monitors again in library n: what the Applies' own lists say they
    unmonitored, and only while the app still has that title under that number and still has it off -> {"titles":
    {id: title}, "seasons": {series id: (title, [numbers])}, "stay": {"titles", "seasons"}: the same of what stays off
    because the app says it has no file now (1.3.1, H4-1: it was deleted since, and the app would download it again),
    "rows": {folder: [UnmonitorList rows]}, "on": the same of what is on already, "notes": why others stay as they are}.
    A season that had an episode off before stays off: Sonarr would turn that episode on with it. Reads only; no list, no
    request"""
    out, bad, seen = {"titles": {}, "seasons": {}, "rows": {}, "on": {}, "notes": [],
                      "stay": {"titles": {}, "seasons": {}}}, 0, []
    for d in restore_applies(folder):
        got, k = restore_saved(d, n) or ({}, 0)
        bad += k
        seen += [(d, key, title, phase, was) for key, (title, phase, was) in got.items() if phase != "back"]
    live = {it.get("id"): it for it in get_list(cli, "/movie" if app == "radarr" else "/series")} if seen else {}
    db = "tmdb" if app == "radarr" else "tvdb"      # a key is Leaving Soon's: "tmdb:603"
    gone, other, unsure, sure = set(), set(), {}, {k for _d, k, _t, phase, _w in seen if phase == "done"}
    was_off, left = {}, {}
    for _d, k, _t, _phase, was in seen:
        was_off[k] = None if was is None or was_off.get(k, []) is None else sorted({*was, *was_off.get(k, [])})
    for d, (i, key, part), title, phase, _was in seen:
        it = live.get(i)
        if it is None or f"{db}:{it.get(db + 'Id')}" != key:
            (gone if it is None else other).add((i, key))
            continue
        name = " ".join(str(it.get("title") or title).split())[:200]
        if part is None:
            off = it.get("monitored") is False
        else:
            off = any(isinstance(s, dict) and s.get("seasonNumber") == part and s.get("monitored") is False
                      for s in it.get("seasons") or [])
        row = (i, key, name, None if part is None else [part])
        if not off:                                 # monitored again since: done with (restore_noted)
            out["on"].setdefault(d, []).append(row)
            continue
        if (i, key, part) not in sure:
            unsure[i] = name
            continue
        bare = restore_no_file(it, part)
        if not bare and was_off[(i, key, part)] != []:
            left[(name.lower(), i, part)] = (name, was_off[(i, key, part)])
            continue
        to = out["stay"] if bare else out
        if part is None:
            to["titles"][i] = name
        elif part not in to["seasons"].setdefault(i, (name, []))[1]:
            to["seasons"][i][1].append(part)
        if phase == "done" and not bare:
            out["rows"].setdefault(d, []).append(row)
    ap = app.capitalize()
    if gone:
        out["notes"].append(f"monitoring of {plural_n(len(gone), 'title')} no longer in {ap}")
    if other:
        out["notes"].append(f"monitoring of {plural_n(len(other), 'title')}: {ap} has another title under "
                            f"{'its' if len(other) == 1 else 'their'} number now")
    if unsure:
        out["notes"].append(f"monitoring of {plural_n(len(unsure), 'title')}: that Apply was cut off, so whether it "
                            f"turned {'it' if len(unsure) == 1 else 'them'} off is not known. Look in {ap}: "
                            + ", ".join(sorted(unsure.values())[:10]) + (" and more" if len(unsure) > 10 else ""))
    for (_low, _i, part), (name, was) in sorted(left.items()):
        eps = "" if not was else (f"episode{'' if len(was) == 1 else 's'} {', '.join(str(x) for x in was[:10])}"
                                  + (f" and {len(was) - 10} more" if len(was) > 10 else ""))
        out["notes"].append(f"monitoring of {name}, season {part}: " + (
            f"{eps} {'was' if len(was) == 1 else 'were'} off before that Apply, and {ap} turns on every episode with the "
            f"season. Turn the season on in {ap}, then {'that one' if len(was) == 1 else 'those'} off again" if was else
            f"which of its episodes were off before that Apply isn't known, and {ap} turns on every episode with the "
            f"season. Turn it on in {ap} if you want it"))
    if bad:
        out["notes"].append(f"monitoring in {plural_n(bad, 'line')} of the Apply's list that can't be read. Look in {ap}")
    return out


def restore_no_file(it, part=None):
    """does the app say that this movie, series or season (part) has no file? Only its own False or 0 counts: an answer without
    the field, or one that contradicts itself, is no "none\""""
    st = it.get("statistics") if isinstance(it.get("statistics"), dict) else {}
    if part is None and "hasFile" in it:
        return it["hasFile"] is False and not (it.get("movieFile") or it.get("movieFileId") or st.get("movieFileCount")
                                               or st.get("sizeOnDisk"))
    x = it if part is None else next((s for s in it.get("seasons") or [] if isinstance(s, dict) and s.get("seasonNumber") == part), {})
    n = (x.get("statistics") or {}).get("episodeFileCount")
    return _plain_int(n) and n == 0 and not x["statistics"].get("sizeOnDisk")


def restore_again_names(again, more=""):
    """each title, and each series with its seasons, of restore_again's (or of its "stay"), by name"""
    return sorted(again["titles"].values(), key=str.lower) + [
        f"{t}: season{'' if len(nums) == 1 else 's'} {', '.join(str(x) for x in sorted(nums))}{more}"
        for t, nums in sorted(again["seasons"].values(), key=lambda v: v[0].lower())]


def restore_again_words(again):
    """"3 titles and seasons of 1 series", or "" when nothing is monitored again"""
    t, s = len(again["titles"]), len(again["seasons"])
    return " and ".join([plural_n(t, "title")] * bool(t) + [f"seasons of {s} series"] * bool(s))


def restore_noted(again, n, app, key, on=None):
    """a "back" row in the lists for what is on now (again["on"], or again["rows"] once turned on: only those in `on`):
    done with, so a later restore never turns on what the owner turned off after that"""
    for d, rows in again[key].items():
        try:
            UnmonitorList(d, n, app).write("back", [r for r in rows if on is None or (r[0], r[3][0] if r[3] else None) in on])
        except OSError as e:
            print(f"  note: not noted in {os.path.basename(d)} ({e.strerror or e}): another restore from it would turn "
                  "these on again if you turn them off")


def restore_monitor(cli, app, again, n):
    """the restore's last write in library n, and only once the library read back right: monitoring on again for what
    restore_again found. Nothing more is sent after a send that failed. Read back, then noted in the lists it came from
    -> "" or what isn't right"""
    path, key = ("/movie/editor", "movieIds") if app == "radarr" else ("/series/editor", "seriesIds")
    ids, seasons, err = sorted(again["titles"]), again["seasons"], ""
    cli.monitor_again = {"titles": set(ids), "seasons": {i: set(s) for i, (_t, s) in seasons.items()}}
    try:
        for i, (_title, want) in sorted(seasons.items()):
            rec = cli.get(f"/series/{i}") or {}
            rec.pop("statistics", None)
            rec["seasons"] = [dict(s, monitored=True) if s.get("seasonNumber") in want else s for s in rec.get("seasons") or []]
            cli.put(f"/series/{i}", rec)
        for i in range(0, len(ids), 200):
            cli.put(path, {key: ids[i:i + 200], "monitored": True})
    except Exception as e:                          # noqa: BLE001  read back all the same: some may be on
        err = redact(str(e))[:200] or type(e).__name__
    finally:
        cli.monitor_again = None

    def look():
        live = {it.get("id"): it for it in get_list(cli, "/movie" if app == "radarr" else "/series")}
        return {(i, None) for i in ids if (live.get(i) or {}).get("monitored") is True} | {
            (i, s.get("seasonNumber")) for i, (_t, want) in seasons.items() for s in (live.get(i) or {}).get("seasons") or []
            if s.get("monitored") is True and s.get("seasonNumber") in want}
    todo = {(i, None) for i in ids} | {(i, s) for i, (_t, want) in seasons.items() for s in want}
    try:
        on = read_until(look, lambda got: got == todo)[0]
    except Exception as e:                          # noqa: BLE001
        print(f"  could not read {n}'s monitoring back: {redact(str(e))[:160] or type(e).__name__}")
        return "but its monitoring couldn't be read back to check"
    restore_noted(again, n, app, "rows", on)
    left = sorted({again["titles"].get(i) or seasons[i][0] for i, _s in todo - on})
    if err:
        print(f"  turning monitoring on again stopped: {err}")
    if left:
        print("  still not monitored: " + ", ".join(left[:20]) + (" and more" if len(left) > 20 else ""))
    return f"but {plural_n(len(left), 'title')} {'is' if len(left) == 1 else 'are'} not monitored again" if left else ""


RESTORE_NO_IDS = ("this backup doesn't say which title each number stands for (made before 1.2.8), so a title whose number "
                  "changed since, in a rebuilt app, can't be told apart: read the count below before you restore")


def restore_same_titles(cli, app, s, items):
    """1.2.8: a rebuilt app numbers its titles anew, so a backup's number can be another title now -> (the backup cut to
    the titles whose TMDB or TVDB id fits, what is left alone and why, a note or ""). With such a title found, or with none
    of the backup's numbers in the app (rebuilt and still empty), the Recycle Bin folder and the delay and release profiles with a tag stay too: folders and tag numbers are the old app's. Reads"""
    pm, ids = s.get("profile_map") or {}, s.get("title_ids")
    if not pm or not isinstance(ids, dict):
        return s, [], RESTORE_NO_IDS if pm else ""
    now_ = {str(it.get("id")): it for it in items if isinstance(it, dict)}

    def fits(i):
        was, it = ids.get(i), now_[i]
        if not isinstance(was, list) or len(was) != 2:
            return False
        have = it.get(OVERLAY_ID_KEY[app]) or 0
        return was[0] == have if was[0] and have else was[1] == str(it.get("title") or "")
    other = [i for i in pm if i in now_ and not fits(i)]
    if not other and any(i in now_ for i in pm):
        return s, [], ""
    s = dict(s, profile_map={i: p for i, p in pm.items() if i not in other})
    left = [f"the profile of {plural_n(len(other), 'title')} (the backup's number is another title's: was {app.capitalize()} "
            f"rebuilt?): {_few(sorted(str(now_[i].get('title')) for i in other), 20)}" if other else
            f"the profiles of its titles (none of the backup's {plural_n(len(pm), 'title')} is in {app.capitalize()} under its "
            f"number: was {app.capitalize()} rebuilt?)"]
    mm, bin_ = cli.get("/config/mediamanagement") or {}, "recycleBin"
    if mm.get(bin_) != s["config/mediamanagement"].get(bin_):
        s["config/mediamanagement"] = dict(s["config/mediamanagement"], **{bin_: mm.get(bin_)})
        left.append("the Recycle Bin folder, for the same reason")
    for k, word in (("delayprofile", "delay profiles"), ("releaseprofile", "release profiles")):
        if s.get(k) is None or (k == "releaseprofile" and app != "sonarr"):
            continue
        live = {x.get("id"): x for x in cli.get("/" + k) or []}
        tagged = {x.get("id") for x in list(s[k]) + list(live.values()) if x.get("tags")}
        if tagged & {x.get("id") for x in s[k]}:
            s[k] = [y for y in (live.get(x.get("id")) if x.get("id") in tagged else x for x in s[k]) if y]
            left.append(f"{word} with a tag, for the same reason")
    return s, left, ""


def cmd_restore(model, args):
    banner(model, "restore")
    if args.apply:
        report_only_gate("restore")    # before verified.json is dropped and a backup written for nothing
        PART_WAY["words"] = "before anything was written. Nothing was restored."
    files = sorted(glob.glob(os.path.join(args.dir, "*.json")))
    if not files:
        die(f"no backup files in {args.dir}")
    snaps = [load_json(f, "backup") for f in files]
    for f, s in zip(files, snaps):
        why = restore_snapshot_problem(s)
        if why:
            die(f"{f} is not a backup this can restore ({why}); nothing was restored")
    only = getattr(args, "only", None)
    if only:                # --only limits the restore to that library
        missing = sorted(set(only) - {s["instance"] for s in snaps})
        if missing:
            die(f"--only names instance(s) not in this backup: {', '.join(missing)}; nothing was restored")
        snaps = [s for s in snaps if s["instance"] in only]
    clients = connect(model, [s["instance"] for s in snaps])
    lost = sorted(s["instance"] for s in snaps if s["instance"] not in clients)
    if lost:
        die(f"not reachable: {', '.join(lost)}; nothing was restored")
    wrong = [f"{s['instance']} is a {clients[s['instance']][1]}, the backup is of a {s['app']}" for s in snaps
             if clients[s["instance"]][1] != s["app"]]
    if wrong:
        die("; ".join(wrong) + ". Nothing was restored.")
    gated = [f"{s['instance']}: {clients[s['instance']][0].write_block}" for s in snaps
             if not model.protected(s["instance"]) and getattr(clients[s["instance"]][0], "write_block", None)]
    if gated and args.apply:     # before any write, so a restore never stops after the instances listed before it
        die("BLOCKED before any write: " + "; ".join(gated) + ". Nothing was restored.")
    if args.apply and not getattr(args, "understood", False):
        die("restore --apply writes formats, profiles, size limits, naming and settings back to the backup's: read the "
            "dry run, then add --understood. Nothing was restored.")
    held = sweep_lock_holder(model) if args.apply else None
    if held:                     # as apply: never change formats and profiles under a running upgrade search
        die(f"the upgrade search is running (pid {held}): stop it after its batch, or let it finish, then restore. "
            "Nothing was restored.")
    if args.apply:          # a restore is itself a big write: snapshot the current state first, so it can be undone too
        lock_sweep(model)   # the restored state was never verified: the sweep waits for the next passing verify
        bdir = backup(model, {s["instance"]: clients[s["instance"]] for s in snaps
                              if not model.protected(s["instance"])}, "pre-restore")
        journal = SummaryJournal(os.path.join(bdir, "journal.jsonl"))    # every restore write, as apply journals its own
        for s in snaps:
            clients[s["instance"]][0].journal = journal
        back = shown_command(args, "restore", bdir, "--apply", "--understood")
        again_ = f"part-way through the restore: run the same restore again, or go back with: {back}"
        PART_WAY["words"] = again_
        mine = [s["instance"] for s in snaps if not model.protected(s["instance"])]
    for s in snaps:
        n = s["instance"]
        cli, app, ver = clients[n]
        if model.protected(n):
            print(f"  {n}: protected, skipped")
            continue
        try:
            live = {c["name"]: c for c in cli.get("/customformat")}
            s, alone, note = restore_same_titles(cli, app, s, cli.get("/movie" if app == "radarr" else "/series") or [])
        except Exception as e:
            if not args.apply:
                raise
            print(restore_stopped(mine, n, "part way", back))
            print(f"  {n}: RESTORE STOPPED: {str(e)[:200]}")
            return 1
        except BaseException as e:             # a stop signal between two libraries
            if args.apply:
                print(stopped_at(mine, n, "part way"))
                print(f"  {n}: RESTORE STOPPED ({type(e).__name__}) {again_}", flush=True)
            raise
        want = {c["name"]: c for c in s["customformat"]}
        acts = [("create", c) for nm, c in want.items() if nm not in live] + \
               [("update", dict(c, id=live[nm]["id"])) for nm, c in want.items() if nm in live and norm_all(c) != norm_all(live[nm])] + \
               [("delete", c) for nm, c in live.items() if nm not in want]
        print(f"\n===== {n}: {len(acts)} custom-format change(s) to restore; profiles, size floors, naming, settings"
              + (", delay/release profiles" if s.get("delayprofile") is not None else ""))
        why = restore_sizes_note(app, s, ver)
        if why:
            print(f"  WARNING: {why}")
        if note:
            print(f"  WARNING: {note}")
        for x in alone:
            print(f"  not restored: {x}")
        if not args.apply:
            d, was, will, notes = restore_compare(s, restore_read(cli, app, s), app, ver, restore_sizes_ok(cli))
            rows = restore_lines(d, was, will, model.d.get("group_aliases"))
            again = restore_again(cli, app, args.dir, n)
            if restore_again_words(again):           # first: the confirm shows it even when the rest is cut short
                print(f"  {RESTORE_AGAIN}{restore_again_words(again)} an Apply unmonitored (Leaving Soon). "
                      f"{app.capitalize()} looks for them again and may download")
            if restore_again_words(again["stay"]):
                print(f"  {RESTORE_STAY}{restore_again_words(again['stay'])}")
            print(f"  {RESTORE_LIST_HEAD}" if rows else f"  {RESTORE_SAME}")
            for x in rows:
                print(f"    - {x}")
            for x in notes:
                print(f"  {x}")
            un = restore_unmonitored_words(args.dir, app, n)
            for x in [un] * bool(un) + again["notes"]:
                print(f"  not restored: {x}")
            print("  " + restore_titles_line(cli, app, s))
            if restore_again_words(again):
                print(f"  {RESTORE_AGAIN_HEAD}")
                for x in restore_again_names(again, ", every episode"):
                    print(f"    + {x}")
            if restore_again_words(again["stay"]):
                print(f"  {RESTORE_STAY_HEAD}")
                for x in restore_again_names(again["stay"]):
                    print(f"    + {x}")
            continue
        try:
            # the record stays as it is until everything is back, so a restore cut off or refused loses no score of the
            # owner's: what it says of a format counts only while that format still has its number
            said = owners_set_aside(model)
            if said:
                print(said)
            stuck, unsure = restore_instance(cli, app, s, acts, ver) or ([], [])
            owners_restored(model, n, s, {"cfs": cli.get("/customformat"), "profiles": cli.get("/qualityprofile")}, bdir)
        except Exception as e:
            # the last line is what the page shows of this run: the error, not the way back
            print(restore_stopped(mine, n, "part way", back))
            print(f"  {n}: RESTORE STOPPED: {str(e)[:200]}")
            return 1
        except BaseException as e:             # a stop signal or Ctrl-C between two writes
            print(stopped_at(mine, n, "part way"))
            print(f"  {n}: RESTORE STOPPED ({type(e).__name__}) {again_}", flush=True)
            raise
        # the library read back and laid beside the backup: "restored" is said of what is there, not of what was sent
        try:
            off, unread = restore_left(cli, app, s, ver, titles=not (stuck or unsure),
                                       aliases=model.d.get("group_aliases")), ""
        except Exception as e:             # noqa: BLE001  any of them: written, and not known to be right
            off, unread = [], redact(str(e))[:160] or type(e).__name__
        except BaseException as e:             # a stop signal while it was read back
            print(stopped_at(mine, n, "sent, not checked"))
            print(f"  {n}: RESTORE STOPPED ({type(e).__name__}) {again_}", flush=True)
            raise
        if stuck:
            print("  not back in the profile they had then: " + ", ".join(stuck))
        if unsure:
            print("  may or may not be back in the profile they had then (no clear answer): " + ", ".join(unsure))
        why = [f"except the profile of {len(stuck)} title(s)"] if stuck else []
        why += [f"the profile of {len(unsure)} title(s) is not certain"] if unsure else []
        if off:
            print(f"  {RESTORE_LEFT_HEAD}")
            for x in off:
                print(f"    - {x}")
            why.append(f"but {plural_n(len(off), 'thing')} {'is' if len(off) == 1 else 'are'} not as in the backup")
        if unread:
            print(f"  could not read {n} back: {unread}")
            why.append("but it couldn't be read back to check")
        again, on = None, ""
        if not why:                            # the last write, and only when the library is as in the backup
            try:
                again = restore_again(cli, app, args.dir, n)
                on = restore_again_words(again)
                restore_noted(again, n, app, "on")
                wrong = restore_monitor(cli, app, again, n) if on else ""
            except Exception as e:             # noqa: BLE001  nothing was sent: the titles couldn't be read
                print(f"  could not look for titles to monitor again: {redact(str(e))[:160] or type(e).__name__}")
                wrong = "but its titles couldn't be read to turn monitoring on again"
            except BaseException as e:         # a stop signal
                print(stopped_at(mine, n, "part way"))
                print(f"  {n}: RESTORE STOPPED ({type(e).__name__}) {again_}", flush=True)
                raise
            why += [wrong] if wrong else []
            unread = unread or ("yes" if "couldn't be read" in wrong else "")
        if why:
            # as Apply: what went wrong here may go wrong in the next library too, so nothing more is written
            print(restore_stopped(mine, n, "sent, not checked" if unread else "failed its check", back))
        un = "" if why else restore_unmonitored_words(args.dir, app, n)
        for x in [un] * bool(un) + (again["notes"] if again and not why else []):
            print(f"  not restored: {x}")
        if again and not why and restore_again_words(again["stay"]):
            print(f"  {RESTORE_STAY}{restore_again_words(again['stay'])} ({_few(restore_again_names(again['stay']), 20)}). "
                  "To have a new copy looked for: Monitor… on the title")
        if on and not why:
            print(f"  {RESTORE_AGAIN}{on}. To undo that: Unmonitor… on the title (restoring back leaves them on)")
        print(f"  {n}: restored" + (f", {' and '.join(why)}: run the restore again" if why else " and checked"
                                    + ("; left alone: " + "; ".join(re.split(r" \(|, |: ", x)[0] for x in alone) if alone else "")))
        if why:
            return 1
    if not args.apply:
        print("\ndry run (add --apply). Variant profiles created after the backup are left in place, unused.")
    return 0


def restore_title_moves(cli, app, s):
    """the dry run's count of titles a restore puts back in another profile: each title the backup's profile_map
    names that is still in the arr and whose profile now has another name than the backup's profile had (a profile
    deleted since comes back under its old name, so its titles count). Reads only. -> int"""
    pm = s.get("profile_map") if isinstance(s.get("profile_map"), dict) else {}
    if not pm:
        return 0
    was = {p.get("id"): p.get("name") for p in s.get("qualityprofile") or [] if isinstance(p, dict)}
    now_ = {p.get("id"): p.get("name") for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)}
    n = 0
    for it in cli.get("/movie" if app == "radarr" else "/series") or []:
        if not isinstance(it, dict):
            continue
        want = pm.get(str(it.get("id")))
        if want is None:
            continue
        if was.get(want, ("id", want)) != now_.get(it.get("qualityProfileId"), ("id", it.get("qualityProfileId"))):
            n += 1
    return n


def restore_titles_line(cli, app, s):
    """the dry run's line about title profiles, in words the page reads back (RESTORE_TITLES_RX in service.py)"""
    try:
        n = restore_title_moves(cli, app, s)
    except (RuntimeError, OSError, ValueError, TypeError) as e:
        return f"titles: could not count the ones that go back to their old profile ({str(e)[:120]})"
    if n == 1:
        return "1 title goes back to the profile it had then"
    return f"{n} titles go back to the profile they had then"


def restore_sizes_note(app, s, ver):
    """what a restore does with quality sizes when the backup and the live app keep them in different places, or
    None. Sonarr 5 keeps them per profile; a Sonarr 4 backup has them global."""
    to5, from5 = sizes_in_profiles(app, ver), sizes_in_profiles(app, s.get("version"))
    if to5 and not from5:
        return (f"this backup is from {app.capitalize()} {s.get('version') or '?'}, where quality sizes were global; "
                f"{app.capitalize()} {ver} keeps them per profile, so each restored profile gets the backup's sizes "
                "on its qualities (as Sonarr's own v5 migration did). Profiles not in the backup keep theirs.")
    if from5 and not to5:
        return (f"this backup is from {app.capitalize()} {s.get('version')}, which keeps quality sizes per profile; "
                f"{app.capitalize()} {ver} keeps them global and the backup has none: quality sizes are not restored")
    return None


def backup_sizes_into_profile(q, qdefs):
    """a Sonarr 4 backup's global sizes onto one profile's quality items (in place), like Sonarr migration 207: each
    item gets its quality's min, max and preferred size"""
    by_id = {(d.get("quality") or {}).get("id"): d for d in qdefs or [] if (d.get("quality") or {}).get("id") is not None}
    by_name = {(d.get("quality") or {}).get("name"): d for d in qdefs or []}
    for it in leaf_items(q):
        qq = it.get("quality") or {}
        d = by_id.get(qq.get("id")) if qq.get("id") is not None else None
        d = d or by_name.get(qq.get("name"))
        if d:
            for k in ("minSize", "maxSize", "preferredSize"):
                it[k] = d.get(k)


def restore_extra_profiles(cli, app, s, ver=None):
    """a backup's delay profiles and (Sonarr) release profiles go back: each one still there by id is written back
    if it differs, one deleted since is created again. One made since the backup is left in place and listed (a
    restore never deletes a profile). Backups made before these were saved have none: nothing is done. On Sonarr 5 a
    release profile for any indexer is left as it is (ANY_INDEXER_V5): refusing it must not stop the restore before
    the titles get their profile back."""
    for key, path in (("delayprofile", "/delayprofile"), ("releaseprofile", "/releaseprofile")):
        want = s.get(key)
        if want is None or (key == "releaseprofile" and app != "sonarr"):
            continue
        live = {x.get("id"): x for x in cli.get(path) or []}
        k = 0
        for x in want:
            cur = live.get(x.get("id"))
            if key == "releaseprofile" and sizes_in_profiles(app, ver) and not x.get("indexerId") and \
                    (cur is None or stable_hash(cur) != stable_hash(x)):
                print(f"  release profile '{x.get('name') or x.get('id')}' not restored: {ANY_INDEXER_V5}. Set it back "
                      "by hand in Sonarr")
                continue
            if cur is None:
                cli.post(path, {a: b for a, b in x.items() if a != "id"})
                k += 1
            elif stable_hash(cur) != stable_hash(x):
                cli.put(f"{path}/{x['id']}", x)
                k += 1
        extra = sorted(str(i) for i in set(live) - {x.get("id") for x in want})
        print(f"  {key}: {k} restored" + (f"; {len(extra)} made since the backup left in place (ids {', '.join(extra)})"
                                           if extra else ""))


RESTORE_SNAP_SHAPES = {"customformat": list, "qualityprofile": list, "qualitydefinition": list,
                       "config/naming": dict, "config/mediamanagement": dict}


def restore_snapshot_problem(s):
    """why a backup file can't be restored (None: it can): the keys backup() writes, with their types"""
    if not isinstance(s, dict):
        return "not a JSON object"
    if not isinstance(s.get("instance"), str) or not INSTANCE_NAME_RX.match(s["instance"]) or ".." in s["instance"]:
        return "no valid instance name"
    if s.get("app") not in ("radarr", "sonarr"):
        return f"app {s.get('app')!r} is not radarr or sonarr"
    bad = sorted(k for k, t in RESTORE_SNAP_SHAPES.items() if not isinstance(s.get(k), t))
    if bad:
        return "missing or mistyped: " + ", ".join(bad)
    pm = s.get("profile_map")
    if pm is not None and not isinstance(pm, dict):
        return "profile_map is not an object"
    # an id goes into a request's path: a plain number or nothing
    for k in ("customformat", "qualityprofile", "qualitydefinition", "delayprofile", "releaseprofile"):
        rows = s.get(k)
        if rows is None:
            continue
        if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
            return f"{k} is not a list of objects"
        if any("id" in x and not _plain_int(x["id"]) for x in rows):
            return f"{k} has an id that is not a whole number"
        if k in ("customformat", "qualityprofile") and not all(isinstance(x.get("name"), str) for x in rows):
            return f"{k} has a row with no name"
    if any("id" in s[k] and not _plain_int(s[k]["id"]) for k in ("config/naming", "config/mediamanagement")):
        return "a settings id is not a whole number"
    if s.get("title_ids") is not None and not isinstance(s["title_ids"], dict):
        return "title_ids is not an object"
    if any(not re.match(r"[0-9]{1,9}\Z", str(i)) or not _plain_int(p) for i, p in (pm or {}).items()):
        return "profile_map holds an id that is not a whole number"
    return None


def restore_instance(cli, app, s, acts, ver=None):
    """write one instance's backup back: formats, profiles (re-created if deleted), floors, naming, settings, and
    which profile each title was in. Sonarr 5 (ver): sizes go back inside the profiles, never through
    /qualitydefinition/update (which would overwrite every profile's sizes there). -> (the names of the titles the
    arr refused to put back in their profile, those it gave no clear answer for)"""
    ver = ver if ver is not None else getattr(cli, "version", None)
    to5, from5 = sizes_in_profiles(app, ver), sizes_in_profiles(app, s.get("version"))
    for a, c in acts:
        if a == "create":
            c = {k: v for k, v in c.items() if k != "id"}
            cli.post("/customformat", c)
        elif a == "update":
            cli.put(f"/customformat/{c['id']}", c)
        else:
            cli.delete(f"/customformat/{c['id']}")
    live_p = {p["name"]: p for p in cli.get("/qualityprofile")}
    ids = {c["name"]: c["id"] for c in cli.get("/customformat")}
    new_pid = {}                                # backup profile id -> live id (a deleted profile comes back new)
    for p in s["qualityprofile"]:
        q = copy.deepcopy(p)
        q["formatItems"] = [dict(fi, format=ids[fi["name"]]) for fi in q["formatItems"] if fi["name"] in ids]
        if to5 and not from5:
            backup_sizes_into_profile(q, s.get("qualitydefinition"))
        if p["name"] in live_p:
            q["id"] = live_p[p["name"]]["id"]
            cli.put(f"/qualityprofile/{q['id']}", q)
        else:                                   # deleted since the backup: made again, so its titles aren't lost
            q.pop("id", None)
            q = cli.post("/qualityprofile", q) or q
        new_pid[p.get("id")] = q.get("id")
    if to5 or from5:
        why = restore_sizes_note(app, s, ver)
        print(f"  quality sizes: {why}" if why else "  quality sizes: restored inside the profiles")
    elif "/qualitydefinition/update" in (getattr(cli, "blocked_paths", None) or {}):
        # Sonarr 5: sizes live in the profiles (restored above); this call would write unlimited max sizes into every
        # profile; refusing it must not stop the restore before naming, settings and title assignments
        print(f"  size floors not restored: {cli.blocked_paths['/qualitydefinition/update']}")
    else:
        cli.put("/qualitydefinition/update", s["qualitydefinition"])
    cli.put(f"/config/naming/{s['config/naming'].get('id', 1)}", s["config/naming"])
    cli.put(f"/config/mediamanagement/{s['config/mediamanagement'].get('id', 1)}", s["config/mediamanagement"])
    restore_extra_profiles(cli, app, s, ver)
    pm = s.get("profile_map") or {}
    # a title deleted since the backup made the editor refuse its whole batch of 200: only live ids are sent
    live_ids = {it.get("id"): it.get("title") for it in cli.get("/movie" if app == "radarr" else "/series") or []}
    stuck, unsure = [], []
    gone = sorted(int(i) for i in pm if int(i) not in live_ids)
    if gone:
        print(f"  {len(gone)} title(s) in the backup no longer exist; their profile is not restored: {gone[:10]}")
    by_prof = collections.defaultdict(list)
    for iid, pid in pm.items():
        if int(iid) in live_ids:
            by_prof[new_pid.get(pid, pid)].append(int(iid))
    for pid, iids in by_prof.items():
        for i in range(0, len(iids), 200):
            key = "movieIds" if app == "radarr" else "seriesIds"
            try:
                cli.put("/movie/editor" if app == "radarr" else "/series/editor", {key: iids[i:i + 200],
                                                                                  "qualityProfileId": pid})
            except RuntimeError as e:
                unclear = write_outcome(e) == "unknown"
                print(f"  {'no clear answer to a' if unclear else 'could not restore'} profile assignment batch: "
                      f"{str(e)[:120]}")
                # 1.1.10: only the titles that are elsewhere: the refused batch also held those that never moved
                try:
                    at = {it.get("id"): it.get("qualityProfileId")
                          for it in cli.get("/movie" if app == "radarr" else "/series") or [] if isinstance(it, dict)}
                except Exception:              # noqa: BLE001  not read: every title of the batch is named, as before
                    at = {}
                (unsure if unclear else stuck).extend(str(live_ids[x] or f"#{x}") for x in iids[i:i + 200] if at.get(x) != pid)
    return stuck, unsure


