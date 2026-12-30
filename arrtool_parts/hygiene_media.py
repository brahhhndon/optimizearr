# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= hygiene-audit
# Read-only: per arr, the tags nothing uses (GET /tag/detail: no title, delay or release profile, indexer, download
# client, import list, notification or auto-tag names them), and per import list what it added and what became of
# it: watched (the play data watch-audit already collects: Tautulli, Jellyfin, Emby), in Leaving Soon, or gone since.
# A list's titles are the ones carrying a tag only that list applies (lists tag what they add); a list without its
# own tag can't be measured and says so. Import lists are cut to id, name, tags and enabled at once: their settings
# hold tokens and passwords. Nothing is changed: deleting a tag or a list stays the owner's job in the arr.
HYGIENE_REPORT = "hygiene-audit.json"
HYGIENE_STATE = "hygiene-lists.json"   # {instance: {list id: {title key: first seen}}}: titles a list added, by id
HYGIENE_LIST_MIN = 5                   # titles a list must have added before its watch share is a finding
HYGIENE_LOW_WATCHED = 0.25             # below this share watched, a list is a Storage finding
HYGIENE_SAMPLE = 10                    # never-watched titles named per list in the report


def tag_usage(detail):
    """{tag id: (label, {what uses it: count})} from /tag/detail; every *Ids list is a use"""
    out = {}
    for t in detail or []:
        if not isinstance(t, dict) or t.get("id") is None:
            continue
        uses = {k[:-3]: len(v) for k, v in t.items() if isinstance(k, str) and k.endswith("Ids") and isinstance(v, list)
                and v}
        out[t["id"]] = (str(t.get("label") or f"#{t['id']}")[:80], uses)
    return out


def _item_size(app, it):
    if app == "radarr":
        return (it.get("movieFile") or {}).get("size") or it.get("sizeOnDisk") or 0
    return (it.get("statistics") or {}).get("sizeOnDisk") or 0


def season_monitor_rows(series, stats=None):
    """Sonarr: continuing series whose next season won't be grabbed. Either new seasons aren't monitored
    (monitorNewItems "none"), or the latest season is unmonitored and still lacks episodes while an earlier one is
    monitored (a new season added unmonitored). 1.1.3 (MEDIA-6): a latest season whose every episode is on disk is done,
    not missed; "lacks" says how many a row's season lacks (None: Sonarr gave no numbers). Ended series and unmonitored series are left out. Ranked by plays when there is play data.
    Read-only."""
    rows = []
    for it in series or []:
        if not isinstance(it, dict) or not it.get("monitored") or str(it.get("status") or "").lower() != "continuing":
            continue
        seasons = [x for x in it.get("seasons") or [] if isinstance(x, dict) and _plain_int(x.get("seasonNumber"))
                   and x["seasonNumber"] > 0]
        if not seasons:
            continue
        why = lacks = None
        latest = max(seasons, key=lambda x: x["seasonNumber"])
        if str(it.get("monitorNewItems") or "").lower() == "none":
            why = "new seasons aren't monitored (Monitor New Seasons: None)"
        elif not latest.get("monitored") and any(x.get("monitored") for x in seasons if x is not latest):
            st = latest.get("statistics") if isinstance(latest.get("statistics"), dict) else {}
            tot, have = st.get("totalEpisodeCount"), st.get("episodeFileCount")
            known = _plain_int(tot) and _plain_int(have)
            if known and tot > 0 and have >= tot:
                continue
            lacks = tot - have if known and tot > 0 else None
            why = f"season {latest['seasonNumber']}, the latest, isn't monitored while earlier seasons are" + (
                f", and lacks {lacks} of its {tot} episodes" if lacks else "")
        if not why:
            continue
        w = _watch_lookup(stats, "sonarr", it.get("title"), it.get("year")) if stats is not None else None
        rows.append({"id": it.get("id"), "title": str(it.get("title") or "?")[:200], "year": it.get("year"),
                     "why": why, "season": latest["seasonNumber"], "lacks": lacks,
                     "new_off": str(it.get("monitorNewItems") or "").lower() == "none", "slug": str(it.get("titleSlug") or "")[:200],
                     "plays": int((w or {}).get("plays") or 0) if stats is not None else None,
                     "last": int((w or {}).get("last") or 0) or None if stats is not None else None})
    rows.sort(key=lambda r: (-(r["plays"] or 0), -(r["last"] or 0), r["title"].lower()))
    return rows


IDLE_DAYS, IDLE_WAIT_DAYS = 90, 30       # 1.3.0 (I5-3): the days whose downloads are added up, and how long an episode waits first
LOOK_MIN_DAYS = 365                       # 1.3.0 (M2-6): a kept title nobody played is worth a look after this long


def _files_of(cli, app, it):
    """[(when it came in, its size)] of a title's files, None when a date or the answer is missing"""
    fs = [it.get("movieFile")] if app == "radarr" else get_list(cli, f"/episodefile?seriesId={int(it['id'])}")
    out = [(_iso_ts((f or {}).get("dateAdded")), (f or {}).get("size")) for f in fs]
    return out if out and all(t and _cf_int(s) and s >= 0 for t, s in out) else None


def idle_show(it, files, last, now_ts):
    """1.3.0 (I5-3): a series that still downloads and that nobody has played since the oldest of its files of the last
    IDLE_DAYS days came in, IDLE_WAIT_DAYS or more ago -> (those files' bytes, how many), or None"""
    new = [(t, s) for t, s in files if t >= now_ts - IDLE_DAYS * 86400]
    if not new or min(new)[0] > now_ts - IDLE_WAIT_DAYS * 86400 or (last or 0) >= min(new)[0]:
        return None
    return sum(s for _t, s in new), len(new)


def quiet_titles(model, clients, stats, days, now_ts=None, since=None, who="Tautulli's watch history starts", plays=None):
    """1.3.0: what the plays say of the owner's choices, each from titles whose plays are known for certain (server_plays; a
    title with unknown plays is counted in "unsure", never called unplayed) -> {"why": why nothing can be said, "days",
    "since", "idle": [shows that still download and nobody watches], "looks": {library: {title id: {"plays", "last",
    "quiet": a kept title with no play}}}, "asked": requested titles nobody has played ({"titles", "bytes", "unsure"}, "why"),
    never with a name of who asked}. Reads only (GET)"""
    now_ts = now_ts or time.time()
    plays = plays or {"titles": {}, "why": "", "names": "no media server was asked for its titles"}
    out = {"why": "no watch history" if since is None else plays["why"] or plays["names"], "days": days, "since": None,
           "idle": [], "looks": {}, "asked": {"titles": 0, "bytes": 0, "unsure": 0, "why": ""}, "unsure": 0, "not_read": []}
    if out["why"]:
        return out
    start = max(since, now_ts - days * 86400)            # a play before this isn't in the numbers
    out["since"], often = utc_from_ts(start).strftime("%Y-%m-%d"), watch_audit_conf(model)["rewatch_plays"]
    asked, seerr = out["asked"], None
    if isinstance(model.c.get("seerr"), dict):
        try:
            seerr = ls_seerr_index(SideClient("Seerr", model.c["seerr"], header="X-Api-Key"))
        except (RuntimeError, Abort, OSError, ValueError) as e:
            asked["why"] = redact(str(e))[:120]
    else:
        asked["why"] = "off"
    for n, (cli, app, _v) in sorted(clients.items()):
        if app not in WATCH_ID:
            continue
        try:
            items = get_list(cli, "/movie" if app == "radarr" else "/series")
            names = {p["id"]: p.get("name") for p in get_list(cli, "/qualityprofile")}
        except Exception:                                # noqa: BLE001  one library's failed read is said, never a stop
            out["not_read"].append(n)
            continue
        for it in items:
            if not isinstance(it, dict) or not _has_copy(app, it) or not _plain_int(it.get("id")):
                continue
            seen = plays["titles"].get((app, it.get(WATCH_ID[app]))) or []
            w = _watch_seen(stats, app, it.get("title"), it.get("year"), seen) or {}
            last, known, added = int(w.get("last") or 0), not _plays_unknown(seen), _iso_ts(it.get("added"))
            choice = _overlay_variant(model, n, app, it, any_keep=True) or variant_of(names.get(it.get("qualityProfileId")))
            wants = seerr is not None and not last and _ls_seerr(seerr, app, it) is not None
            airs = app == "sonarr" and it.get("monitored") and str(it.get("status") or "").lower() == "continuing"
            look = choice == "Keep" and not last or choice == "Efficient" and int(w.get("plays") or 0) >= often
            if not known:
                asked["unsure"] += int(wants)
                out["unsure"] += int(bool(airs and not last))
                if choice != "Efficient" or not look:
                    continue
            files = None
            if wants or airs and last < now_ts - IDLE_WAIT_DAYS * 86400 or look and choice == "Keep":
                try:
                    files = _files_of(cli, app, it)
                except Exception:                        # noqa: BLE001
                    files = None
                if files is None:
                    asked["unsure"] += int(wants)
                    continue
            first = min(files)[0] if files else None
            # never played: the known plays reach back to before the title could be played at all
            never = not last and added is not None and added >= start
            if look and (choice == "Efficient" or min(first, added or first) < now_ts - LOOK_MIN_DAYS * 86400 and
                         start <= now_ts - LOOK_MIN_DAYS * 86400):
                out["looks"].setdefault(n, {})[str(it["id"])] = {
                    "plays": int(w.get("plays") or 0), "last": last or None, **({"quiet": "never" if never else "since"} if choice == "Keep" else {})}
            if wants and first <= now_ts - IDLE_WAIT_DAYS * 86400:
                if never:
                    asked["titles"], asked["bytes"] = asked["titles"] + 1, asked["bytes"] + sum(s for _t, s in files)
                else:
                    asked["unsure"] += 1
            got = idle_show(it, files, last, now_ts) if airs and files and start <= now_ts - IDLE_DAYS * 86400 else None
            if got:
                out["idle"].append({"instance": n, "id": it["id"], "title": str(it.get("title") or "?")[:200], "year": it.get("year"),
                                    "bytes": got[0], "files": got[1], "last": last or None, "never": never,
                                    "next": str(it.get("nextAiring") or "")[:10] or None, "slug": str(it.get("titleSlug") or "")[:200]})
    out["idle"].sort(key=lambda r: (-r["bytes"], r["title"]))
    out["idle"] = out["idle"][:500]
    return out


def quiet_lines(q, show=25):
    """watch-audit's log lines for quiet_titles' answer"""
    if q["why"]:
        return [f"\n## SHOWS NOBODY WATCHES: can't say yet: {q['why']}"]
    out = [f"\n## SHOWS NOBODY WATCHES: {len(q['idle'])} still downloading, no play since their new files came in"]
    out += [f"  {r['bytes'] / 1e9:7.1f} GB in {IDLE_DAYS} days  {r['instance']:14} {r['title']}: "
            + (f"last played {utc_from_ts(r['last']):%Y-%m-%d}" if r["last"] else "never played" if r["never"] else f"no play since {q['since']}")
            for r in q["idle"][:show]]
    a = q["asked"]
    if a["titles"]:
        out.append(f"  requested in Seerr and never played: {a['titles']} title(s), {a['bytes'] / 1e9:.1f} GB")
    return out


WATCH_LISTS["quiet"] = (quiet_titles, quiet_lines)
PLAYER_DAYS, PLAYER_LEAST = 180, 10            # 1.3.0 (I5-2): the plays counted, and how many of each codec a player needs
PLAYER_CACHE = "tautulli-player.json"          # {a play's number in Tautulli: was the picture converted}, as PICTURE_CACHE


def played_codecs(snap):
    """{(watch key, season or None): (codec, when the newest file came in)} out of the last library audit, only where every file
    of that movie or season, in every library, is the same x265 or x264"""
    got = {}
    for n, v in ((snap or {}).get("instances") or {}).items() if isinstance(snap, dict) else []:
        for f in (v.get("files") or []) if isinstance(v, dict) else []:
            if not isinstance(f, dict):
                continue
            movie, t = f.get("season") is None, str(f.get("title") or "")
            keys = [_watch_key("movie", t, f.get("year"))] if movie else \
                [_watch_key("show", t), _watch_key("show", _SHOW_YEAR.sub("", t))]
            for k in {k for k in keys if k}:
                c = got.setdefault((k, None if movie else f["season"]), [set(), 0])
                c[0].add(f.get("codec"))
                c[1] = max(c[1], _iso_ts(f.get("added")) or float("inf"))
    return {k: (next(iter(cs)), ts) for k, (cs, ts) in got.items() if len(cs) == 1 and cs <= {"x264", "x265"}}


def player_codecs(model, clients, stats, days, now_ts=None, since=None, who="", plays=None):
    """1.3.0 (I5-2): how often each player had the PICTURE converted, for x265 and, on the same player, for x264, from the
    home's own plays (Plex with Tautulli). -> {"why", "days", "players": [{"player", "x265": [plays, converted], "x264"}],
    "waiting": players some of whose converted plays Tautulli wasn't asked about yet}. A player needs PLAYER_LEAST plays of
    each. "transcode" can mean only the sound, so each such play is asked about (watch_pictures' way: cached, capped);
    a player with one that isn't known is left out. A player is its app and system, never its own name"""
    now_ts, conf = now_ts or time.time(), model.c.get("tautulli")
    out = {"why": "", "days": PLAYER_DAYS, "players": [], "waiting": 0}
    if not conf:
        return dict(out, why="only Plex with Tautulli says how a file was played")
    try:
        codecs = played_codecs(read_snapshot(model.state_dir, "snapshot-files.json.gz"))
    except SNAPSHOT_READ_ERRORS:
        codecs = {}
    if not codecs:
        return dict(out, why="the last library audit has no file list")
    per = {}
    try:
        for rows in _tautulli_rows(conf, PLAYER_DAYS, now_ts, {"grouping": 1}):
            for h in rows:
                got = codecs.get((_history_key(h), _season_number(h)))
                app, system = str(h.get("product") or "").strip(), str(h.get("platform") or "").strip()
                said = str(h.get("transcode_decision") or "").strip().lower()
                # a file that came in after the play isn't the one that was played
                if not got or not (app or system) or said not in ("transcode", "copy", "direct play") or \
                        got[1] > int(h.get("date") or h.get("stopped") or 0):
                    continue
                name = app if not system or system.lower() in app.lower() else f"{app} on {system}" if app else system
                p = per.setdefault(redact(name)[:60], {"x265": [0, []], "x264": [0, []]})[got[0]]
                p[0] += 1
                if said == "transcode":
                    p[1].append(h.get("row_id"))
    except RuntimeError as e:
        return dict(out, why=redact(str(e))[:120])
    cache, known, used, left = state_path(model, PLAYER_CACHE), {}, {}, PICTURE_ASK_MAX
    for p in (state_path(model, PICTURE_CACHE), cache):
        kept = read_json_quiet(p)
        known.update(kept if isinstance(kept, dict) else {})
    for name, by in sorted(per.items(), key=lambda x: -x[1]["x265"][0]):
        if min(by[c][0] for c in by) < PLAYER_LEAST:
            continue
        row, sure = {"player": name}, True
        for c, (n, ids) in by.items():
            said = []
            for i in ids:
                got = known.get(str(i))
                if not isinstance(got, bool) and left and _plain_int(i):
                    left -= 1
                    try:
                        got = tautulli_picture(conf, i)
                    except RuntimeError:
                        left = 0
                if isinstance(got, bool):
                    used[str(i)] = got
                said.append(got)
            sure = sure and all(isinstance(x, bool) for x in said)
            row[c] = [n, sum(x is True for x in said)]
        if sure:
            out["players"].append(row)
        else:
            out["waiting"] += 1
    write_json_atomic(cache, used)
    return out


def _season_number(h):
    """the season of a get_history row as a number: Tautulli may give it as text"""
    s = str(h.get("parent_media_index") or "")
    return int(s) if h.get("media_type") == "episode" and s.isdigit() and len(s) < 6 else None


def player_lines(p, show=25):
    """watch-audit's log lines for player_codecs' answer: nothing without a player that played enough of both"""
    return [f"\n## PLAYERS: picture converted, plays in the last {p['days']} days"] + [
        f"  {r['player']}: x265 {r['x265'][1]} of {r['x265'][0]}, x264 {r['x264'][1]} of {r['x264'][0]}" for r in p["players"][:show]] \
        if p["players"] else []


WATCH_LISTS["players"] = (player_codecs, player_lines)


def hygiene_instance(n, app, cli, stats, ls_entries, seen, now_ts):
    """one arr's hygiene: (result, new seen map for its lists)"""
    res = {"app": app, "unused_tags": [], "lists": [], "notes": [], "seasons": []}
    if app == "sonarr":
        try:
            res["seasons"] = season_monitor_rows(cli.get("/series") or [], stats)[:500]
        except Exception as e:               # noqa: BLE001  the rest of the audit still runs
            res["notes"].append(f"series not read for the season check ({redact(str(e))[:80]})")
    try:
        detail = cli.get("/tag/detail")
    except Exception as e:                   # noqa: BLE001  an arr too old for /tag/detail
        detail = None
        res["notes"].append(f"tags not read ({redact(str(e))[:80]})")
    usage = tag_usage(detail)
    for tid, (label, uses) in sorted(usage.items(), key=lambda x: x[1][0].lower()):
        if not uses:
            res["unused_tags"].append({"id": tid, "label": label})
    lists = [{"id": x.get("id"), "name": str(x.get("name") or f"#{x.get('id')}")[:100],
              "enabled": x.get("enabled", x.get("enableAuto")), "tags": sorted(t for t in x.get("tags") or []
                                                                                 if isinstance(t, int))}
             for x in cli.get("/importlist") or [] if isinstance(x, dict) and x.get("id") is not None]
    if not lists:
        return res, {}
    items = cli.get("/movie" if app == "radarr" else "/series") or []
    labels = {tid: lab for tid, (lab, _) in usage.items()}
    owners = collections.Counter(t for x in lists for t in set(x["tags"]))
    present = {ls_key(app, it): it for it in items if ls_key(app, it)}
    new_seen = {}
    for x in lists:
        own = [t for t in x["tags"] if owners[t] == 1]
        row = {"id": x["id"], "name": x["name"], "enabled": x["enabled"], "tag": None, "added": 0, "present": 0,
               "watched": 0, "never_watched": 0, "never_watched_gb": 0.0, "leaving_soon": 0, "deleted": 0, "gone": 0,
               "unwatched_sample": [], "note": None}
        res["lists"].append(row)
        if not own:
            row["note"] = ("no tag of its own, so the titles it added can't be told apart: give it a tag only it "
                           "applies (Settings > Import Lists > the list > Tags)")
            continue
        row["tag"] = ", ".join(labels.get(t, f"#{t}") for t in own)
        mine = {ls_key(app, it): it for it in items if ls_key(app, it) and set(it.get("tags") or []) & set(own)}
        old = {k: v for k, v in ((seen or {}).get(str(x["id"])) or {}).items() if isinstance(v, (int, float))}
        keys = dict(old)
        for k in mine:
            keys.setdefault(k, int(now_ts))
        new_seen[str(x["id"])] = keys
        row["added"], row["present"] = len(keys), len(mine)
        for k in keys:
            e = ls_entries.get(k) if isinstance(ls_entries.get(k), dict) else None
            if e:
                row["leaving_soon"] += 1
                if e.get("deleted"):
                    row["deleted"] += 1
            if k not in present:
                row["gone"] += 1
        unw = []
        for k, it in mine.items():
            w = _watch_lookup(stats, app, it.get("title"), it.get("year")) if stats is not None else None
            if w and (w.get("plays") or 0) > 0:
                row["watched"] += 1
            elif stats is not None:
                unw.append(it)
        if stats is None:
            row["watched"] = None
        row["never_watched"] = len(unw) if stats is not None else None
        row["never_watched_gb"] = round(sum(_item_size(app, it) for it in unw) / 1e9, 1)
        unw.sort(key=lambda it: -_item_size(app, it))
        row["unwatched_sample"] = [{"id": it.get("id"), "title": str(it.get("title") or "?")[:200],
                                    "year": it.get("year"), "gb": round(_item_size(app, it) / 1e9, 1)}
                                   for it in unw[:HYGIENE_SAMPLE]]
    return res, new_seen


ANIME_TAG_RX = re.compile(r"(?:^|[^a-z])anime(?:$|[^a-z])", re.I)


def anime_type_check(cli, limit=None):
    """Sonarr series that look like anime (genre Anime, or a tag with "anime" in its label) but are set to Standard
    or Daily: Sonarr then numbers their episodes by season, so absolute-numbered anime releases don't import.
    -> [{"id", "title", "year", "type", "why"}]"""
    labels = {}
    for t in cli.get("/tag") or []:
        if isinstance(t, dict) and isinstance(t.get("id"), int):
            labels[t["id"]] = str(t.get("label") or "")
    out = []
    for s in cli.get("/series") or []:
        if not isinstance(s, dict) or str(s.get("seriesType") or "standard").lower() == "anime":
            continue
        why = "genre Anime" if any(str(g).strip().lower() == "anime" for g in s.get("genres") or []) else ""
        if not why:
            hit = next((labels.get(i) for i in s.get("tags") or [] if ANIME_TAG_RX.search(labels.get(i) or "")), None)
            why = f"tag {hit}" if hit else ""
        if why:
            out.append({"id": s.get("id"), "title": str(s.get("title") or "?")[:200], "year": s.get("year"),
                        "type": str(s.get("seriesType") or "standard"), "why": why,
                        "slug": str(s.get("titleSlug") or "")[:200] or None})
    return sorted(out, key=lambda x: x["title"].lower())[:limit]


def _profile_top_res(p):
    """the highest resolution a quality profile allows (0 when none can be read)"""
    best = 0

    def walk(items):
        nonlocal best
        for it in items or []:
            if not isinstance(it, dict):
                continue
            if it.get("items"):
                if it.get("allowed"):
                    walk([dict(x, allowed=True) for x in it["items"] if isinstance(x, dict)])
                continue
            r = ((it.get("quality") or {}).get("resolution")) if isinstance(it.get("quality"), dict) else None
            if it.get("allowed") and isinstance(r, int) and not isinstance(r, bool):
                best = max(best, r)
    walk(p.get("items") if isinstance(p, dict) else None)
    return best


def uhd_pairs(model):
    """[(4K instance, its 1080p sibling)]: each 4K instance (is_4k_conf) and the same app's instance that is not 4K
    (the one marked "primary" when there are several). -> (pairs, notes)"""
    inst = {n: c for n, c in (model.c.get("instances") or {}).items() if isinstance(c, dict) and not n.startswith("_")}
    pairs, notes = [], []
    for n, c in sorted(inst.items()):
        if not is_4k_conf(n, c) or c.get("archived"):
            continue
        sib = [m for m, d in inst.items() if m != n and d.get("app") == c.get("app") and not is_4k_conf(m, d)
               and not d.get("archived")]
        if len(sib) > 1:
            sib = [m for m in sib if inst[m].get("primary")] or sib
        if len(sib) == 1:
            pairs.append((n, sib[0]))
        elif sib:
            notes.append(f"{n}: more than one {c.get('app')} 1080p library and none marked primary: not "
                         "paired. Mark one with \"primary\": true in the config")
        else:
            notes.append(f"{n}: no 1080p {c.get('app')} library to compare it with")
    return pairs, notes


def pair_report(uhd_cli, hd_cli, app, limit=500):
    """titles in the 4K library only, in the 1080p library only, and titles whose profiles disagree: a 4K-library
    profile that allows nothing above 1080p, or a 1080p-library profile that allows 2160p"""
    key, path = ("tmdbId", "/movie") if app == "radarr" else ("tvdbId", "/series")

    def read(cli):
        top = {p.get("id"): _profile_top_res(p) for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)}
        rows = {}
        for x in cli.get(path) or []:
            if isinstance(x, dict) and x.get(key):
                rows[x[key]] = {"title": str(x.get("title") or "?")[:200], "year": x.get("year"),
                                "top": top.get(x.get("qualityProfileId"), 0)}
        return rows

    def row(k, r):
        return {"id": k, "title": r["title"], "year": r["year"]}
    u, h = read(uhd_cli), read(hd_cli)
    uhd_only = sorted((row(k, r) for k, r in u.items() if k not in h), key=lambda x: x["title"].lower())
    hd_only = sorted((row(k, r) for k, r in h.items() if k not in u), key=lambda x: x["title"].lower())
    both = set(u) & set(h)
    bad = []
    for k in sorted(both, key=lambda k: u[k]["title"].lower()):
        why = []
        if 0 < u[k]["top"] < 2160:
            why.append(f"the 4K library's profile stops at {u[k]['top']}p")
        if h[k]["top"] >= 2160:
            why.append("the 1080p library's profile allows 2160p")
        if why:
            bad.append(dict(row(k, u[k]), why="; ".join(why)))
    return {"uhd_only": uhd_only[:limit], "hd_only": hd_only[:limit], "profile": bad[:limit],
            "profile_marks": cut_marks("pair", bad, limit),
            "counts": {"uhd_only": len(uhd_only), "hd_only": len(hd_only), "profile": len(bad), "both": len(both)}}


LIDARR_REPORT = "lidarr-report.json"


LIDARR_LOSSLESS_RE = re.compile(r"\b(FLAC|ALAC|APE|WavPack|WAV|PCM|DSD|Lossless)\b", re.I)
LIDARR_LOSSY_RE = re.compile(r"\b(MP3|AAC|OGG|Vorbis|Opus|WMA|MP2|AC3|Lossy)\b", re.I)


def lidarr_report_one(cli):
    """one Lidarr, GETs only: quality profiles (allowed qualities, cutoff, upgrades), quality size limits, the
    Wanted missing and cutoff-unmet totals, and artists per quality and metadata profile, plus flags: a lossless
    quality with no size cap (a single-file CUE image of a whole disc gets grabbed), a profile allowing a lossy
    quality next to a lossless one, a profile allowing Unknown. Naming and media management are on Apps already
    (fleet's other_arr_read), so they aren't read again."""
    r = {"profiles": [], "sizes": [], "wanted": {}, "metadata_profiles": [], "notes": [], "flags": []}
    arts = cli.get("/artist") or []
    arts = arts if isinstance(arts, list) else []
    by_q = collections.Counter(a.get("qualityProfileId") for a in arts if isinstance(a, dict))
    by_m = collections.Counter(a.get("metadataProfileId") for a in arts if isinstance(a, dict))
    r["artists"] = len(arts)

    def allowed(items):
        out = []
        for it in items or []:
            if not isinstance(it, dict) or not it.get("allowed"):
                continue
            if it.get("items"):
                out.append(str(it.get("name") or "group"))
            else:
                out.append(str((it.get("quality") or {}).get("name") or "?"))
        return out

    def leaves(items, on=False):
        """the quality names a profile allows, groups opened (a group allowed allows its members)"""
        out = []
        for it in items or []:
            if not isinstance(it, dict):
                continue
            ok = on or bool(it.get("allowed"))
            if it.get("items"):
                out += leaves(it.get("items"), ok)
            elif ok:
                out.append(str((it.get("quality") or {}).get("name") or "?"))
        return out

    def name_of(items, qid):
        for it in items or []:
            if not isinstance(it, dict):
                continue
            if it.get("id") == qid and it.get("items"):
                return str(it.get("name") or qid)
            if (it.get("quality") or {}).get("id") == qid:
                return str(it["quality"].get("name") or qid)
            got = name_of(it.get("items"), qid)
            if got:
                return got
        return None

    for p in cli.get("/qualityprofile") or []:
        if not isinstance(p, dict):
            continue
        r["profiles"].append({"id": p.get("id"), "name": str(p.get("name") or "")[:100],
                              "upgrade_allowed": bool(p.get("upgradeAllowed")),
                              "cutoff": name_of(p.get("items"), p.get("cutoff")),
                              "allowed": allowed(p.get("items"))[:30], "artists": by_q.get(p.get("id"), 0)})
        qs = leaves(p.get("items"))
        lossy = [q for q in qs if LIDARR_LOSSY_RE.search(q)]
        nm = str(p.get("name") or "")[:100]
        if lossy and any(LIDARR_LOSSLESS_RE.search(q) for q in qs):
            r["flags"].append(f"quality profile {nm!r} allows lossy {', '.join(lossy[:4])} next to lossless: a lossy "
                              "release is grabbed when no lossless one is found" +
                              ("" if p.get("upgradeAllowed") else ", and with upgrades off it stays"))
        if any(q.lower() == "unknown" for q in qs):
            r["flags"].append(f"quality profile {nm!r} allows Unknown: a release whose format Lidarr can't tell "
                              "can be grabbed")
    for d in cli.get("/qualitydefinition") or []:
        if isinstance(d, dict):
            q = str(d.get("title") or (d.get("quality") or {}).get("name") or "")[:60]
            r["sizes"].append({"quality": q,
                               **{k: d.get(k) for k in ("minSize", "maxSize", "preferredSize") if k in d}})
            if "maxSize" in d and d.get("maxSize") is None and LIDARR_LOSSLESS_RE.search(q):
                r["flags"].append(f"{q} has no size cap: a single-file CUE image of a whole disc can be grabbed "
                                  "(Settings → Quality, set a maximum)")
    for kind in ("missing", "cutoff"):
        try:
            w = cli.get(f"/wanted/{kind}?page=1&pageSize=1&monitored=true") or {}
            r["wanted"][kind] = w.get("totalRecords") if isinstance(w, dict) else None
        except Exception as e:                 # noqa: BLE001  one count that can't be read
            r["wanted"][kind] = None
            r["notes"].append(f"wanted/{kind} not read ({redact(str(e))[:80]})")
    try:
        for m in cli.get("/metadataprofile") or []:
            if isinstance(m, dict):
                r["metadata_profiles"].append({"id": m.get("id"), "name": str(m.get("name") or "")[:100],
                                               "artists": by_m.get(m.get("id"), 0)})
    except Exception as e:                     # noqa: BLE001
        r["notes"].append(f"metadata profiles not read ({redact(str(e))[:80]})")
    for p in r["profiles"]:
        if not p["artists"]:
            r["notes"].append(f"quality profile {p['name']!r} has no artists")
    return r


def cmd_lidarr_report(model, args):
    """read-only: each Lidarr's quality profiles, size limits, Wanted totals and artists per profile. Writes
    lidarr-report.json for the Apps page; Lidarr is never written (version_gate)."""
    banner(model, "lidarr-report")
    missed = []
    clients = connect_lidarr(model, only=getattr(args, "only", None), missed=missed)
    rep = {"at": now().isoformat(timespec="seconds"), "instances": {}, "not_read": sorted(missed)}
    for n, (cli, _app, ver) in sorted(clients.items()):
        cli.write_block = "lidarr-report only reads"
        try:
            res = lidarr_report_one(cli)
        except Exception as e:                 # noqa: BLE001  one Lidarr that can't be read mustn't stop the rest
            res = {"profiles": [], "sizes": [], "wanted": {}, "metadata_profiles": [],
                   "notes": [f"not read ({redact(str(e))[:100]})"]}
        res["version"] = ver
        rep["instances"][n] = res
    write_json_atomic(state_path(model, LIDARR_REPORT), rep)
    if not clients:
        print("LIDARR REPORT: no Lidarr found" + (" (a static connection lists Radarr/Sonarr only: Lidarr is found "
                                                  "by local or ssh discovery)"
                                                  if (model.c.get("connection") or {}).get("method") == "static"
                                                  else ""))
        return 0
    for n, r in rep["instances"].items():
        w = r.get("wanted") or {}
        print(f"\n## {n} (Lidarr {r.get('version')}): {plural_n(r.get('artists') or 0, 'artist')}; wanted: "
              f"{w.get('missing', '?')} missing, {w.get('cutoff', '?')} below cutoff")
        for p in r["profiles"]:
            print(f"  profile {p['name']}: {plural_n(p['artists'], 'artist')}, cutoff {p['cutoff']}, upgrades "
                  f"{'on' if p['upgrade_allowed'] else 'off'}; allows {', '.join(p['allowed'][:8])}")
        for x in r["notes"]:
            print(f"  note: {x}")
    print(f"LIDARR REPORT: {plural_n(len(rep['instances']), 'Lidarr')} read"
          + (f"; not reachable: {', '.join(missed)}" if missed else ""))
    return 0


def cmd_hygiene_audit(model, args):
    """read-only: unused tags per arr, and per import list what it added, how much of that was watched, ended up in
    Leaving Soon or was deleted. Writes hygiene-audit.json; never changes a tag, a list or a title."""
    banner(model, "hygiene-audit")
    now_ts = time.time()
    unread, stats = [], None
    if model.c.get("tautulli") or ms_watch_sources(model):
        wa = watch_audit_conf(model)
        days = max(float((model.c.get("tautulli") or {}).get("days", 365)), float(wa["unwatched_days"]))
        try:
            stats = all_watch_stats(model, days, now_ts, errors=unread)
        except RuntimeError as e:
            print(f"  note: no play data ({redact(str(e))[:120]}): lists are counted without watch numbers")
    else:
        print("  note: no tautulli, jellyfin or emby block: lists are counted without watch numbers")
    for src, why in unread:
        print(f"  NOT READ: {src}: {redact(why)} (its plays are left out)")
    try:
        with open(state_path(model, HYGIENE_STATE)) as fh:
            seen_all = json.load(fh)
        seen_all = seen_all if isinstance(seen_all, dict) else {}
    except (OSError, ValueError):
        seen_all = {}
    ls = read_ls_state(model, lenient=True)["instances"]
    clients = connect(model, args.only)
    rep = {"at": now().isoformat(timespec="seconds"), "watch_data": stats is not None, "instances": {},
           "low_watched": HYGIENE_LOW_WATCHED, "min_titles": HYGIENE_LIST_MIN}
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            res, seen = hygiene_instance(n, app, cli, stats, (ls.get(n) or {}).get("entries") or {},
                                         seen_all.get(n) or {}, now_ts)
        except Exception as e:               # noqa: BLE001  one arr that can't be read mustn't stop the rest
            rep["instances"][n] = {"app": app, "unused_tags": [], "lists": [], "seasons": [],
                                   "notes": [f"not read ({redact(str(e))[:100]})"]}
            continue
        rep["instances"][n] = res
        seen_all[n] = seen
        if app == "sonarr":
            try:
                at = anime_type_check(cli)
                res["anime_type"], res["anime_marks"] = at[:500], cut_marks("anime", at, 500)
            except Exception as e:           # noqa: BLE001  read-only and optional
                res["notes"].append(f"anime series type not checked ({redact(str(e))[:80]})")
    pairs, pnotes = uhd_pairs(model)
    rep["pairs"], rep["pair_notes"] = [], pnotes
    for un, hn in pairs:
        if un not in clients or hn not in clients:
            rep["pair_notes"].append(f"{un} / {hn}: not both read this run")
            continue
        try:
            pr = pair_report(clients[un][0], clients[hn][0], clients[un][1])
        except Exception as e:               # noqa: BLE001
            rep["pair_notes"].append(f"{un} / {hn}: not read ({redact(str(e))[:80]})")
            continue
        rep["pairs"].append(dict(pr, uhd=un, hd=hn, app=clients[un][1]))
    write_json_atomic(state_path(model, HYGIENE_STATE), seen_all)
    write_json_atomic(state_path(model, HYGIENE_REPORT), rep)
    found = 0
    for n, r in rep["instances"].items():
        print(f"\n## {n}")
        for x in r["notes"]:
            print(f"  note: {x}")
        if r["unused_tags"]:
            found += len(r["unused_tags"])
            print(f"  UNUSED TAGS ({len(r['unused_tags'])}): " + ", ".join(t["label"] for t in r["unused_tags"]))
        for x in r.get("seasons") or []:
            found += 1
            print(f"  NEW SEASON WON'T BE GRABBED  {x['title']}: {x['why']}"
                  + (f" ({x['plays']} plays)" if x.get("plays") else ""))
        for x in r["lists"]:
            if x["note"]:
                print(f"  LIST {x['name']}: {x['note']}")
                continue
            low = x["watched"] is not None and x["present"] >= HYGIENE_LIST_MIN and \
                x["watched"] < HYGIENE_LOW_WATCHED * x["present"]
            found += 1 if low else 0
            print(f"  {'LOW  ' if low else 'LIST '}{x['name']} (tag {x['tag']}): added {x['added']}, "
                  f"{x['present']} still here" + (f", {x['watched']} watched, {x['never_watched']} never watched "
                                                  f"({x['never_watched_gb']:g} GB)" if x["watched"] is not None else "")
                  + f", {x['leaving_soon']} in Leaving Soon, {x['deleted']} deleted there, {x['gone']} gone")
        at = r.get("anime_type") or []
        if at:
            found += len(at)
            print(f"  ANIME AS STANDARD ({len(at)}): " + ", ".join(f"{x['title']} ({x['why']})" for x in at[:30]))
    for x in rep["pair_notes"]:
        print(f"  note: {x}")
    for p in rep["pairs"]:
        c = p["counts"]
        found += c["profile"]
        print(f"\n## {p['uhd']} (4K) / {p['hd']} (1080p): {c['both']} in both, {c['uhd_only']} in 4K only, "
              f"{c['hd_only']} in 1080p only, {c['profile']} profile disagreement(s)")
        for x in p["profile"][:20]:
            print(f"  PROFILE {x['title']}: {x['why']}")
    print(f"\nHYGIENE AUDIT: {found} finding(s). It only reads: no tag, list or title was changed.")
    return 1 if found else 0


# ================================================================= arr-settings (read-only: a nightly snapshot of each arr's settings)
# Download clients, indexers, import lists, notifications, root folders, remote path mappings and the host settings of
# each Radarr/Sonarr, kept under state/arr-settings/ and compared with the last run: what changed (an update, a click,
# another tool) is listed on To fix and pushed once. Never a secret: a field the arr marks private, or whose name says
# it is a password, key, token, user name, cookie or webhook, keeps only "(set)" or "(empty)"; text values are kept
# only for plain fields (host, category, folders), a URL only as scheme://host:port; the host block keeps a fixed list
# of keys. GETs only.
ARR_SETTINGS_DEFAULTS = {"keep_days": 30, "recent_days": 7}
KNOWN_CONFIG_KEYS.add("arr_settings")
ARR_SETTINGS_DIR = "arr-settings"
ARR_SETTINGS_REPORT = "arr-settings.json"
ARR_SETTINGS_SECTIONS = (("download_clients", "/downloadclient", "Download client"), ("indexers", "/indexer", "Indexer"),
                         ("import_lists", "/importlist", "Import list"), ("notifications", "/notification",
                                                                          "Connection"),
                         ("root_folders", "/rootfolder", "Root folder"),
                         ("remote_paths", "/remotepathmapping", "Remote path mapping"))
# the provider record's own keys worth comparing (every other top-level key is left out); "on…" booleans (a
# notification's triggers) are kept too
ARR_SETTINGS_KEEP = {"name", "enable", "enabled", "enableRss", "enableAutomaticSearch", "enableInteractiveSearch",
                     "enableAuto", "enableAutomaticAdd", "searchForMissingEpisodes", "shouldMonitor", "monitor",
                     "implementation", "protocol", "priority", "tags", "removeCompletedDownloads",
                     "removeFailedDownloads", "downloadClientId", "qualityProfileId", "rootFolderPath",
                     "minimumAvailability", "seasonFolder", "seriesType", "listType", "path", "accessible", "host",
                     "remotePath", "localPath", "includeHealthWarnings", "seedCriteria"}
ARR_SETTINGS_HOST_KEEP = ("bindAddress", "port", "sslPort", "enableSsl", "launchBrowser", "authenticationMethod",
                          "authenticationRequired", "analyticsEnabled", "logLevel", "consoleLogLevel", "branch",
                          "updateAutomatically", "updateMechanism", "urlBase", "instanceName", "applicationUrl",
                          "backupFolder", "backupInterval", "backupRetention", "proxyEnabled", "proxyType",
                          "certificateValidation", "trustCgnatIpAddresses")
# a field whose name says this is a secret: its value is never kept, only whether it is set
# One word list for every place that masks a field by its name (the settings diff here, the journal's change words on
# the page): a word added here masks it in both (N4)
SECRET_FIELD_WORDS = ("pass", "key", "token", "secret", "cookie", "auth", "credential", "user", "login", "session",
                      "cert", "sid", "hash", "webhook", "signature", "private", "chatid", "channel", "topic", "email",
                      "phone", "recipient", "guid")
_SETTINGS_SECRET_RX = re.compile("|".join(SECRET_FIELD_WORDS), re.I)
# 1.0.8 (item 57): a name that is a secret only because it says "hash" (Reject Blocklisted Torrent Hashes While
# Grabbing) is compared when its value is a yes/no switch: a bool holds no secret. Any other secret word in the name
# (pass, key, token, cookie...), a privacy flag or a password field still masks it, and a "hash" field holding text
# (a pass hash) stays "(set)"
_SETTINGS_SECRET_NO_HASH_RX = re.compile("|".join(w for w in SECRET_FIELD_WORDS if w != "hash"), re.I)


def secret_field_name(name, value=None):
    """does a field's name say it holds a secret (SECRET_FIELD_WORDS)? A yes/no value is a secret only by a word other
    than "hash" (a bool holds no secret: Reject Blocklisted Torrent Hashes)"""
    rx = _SETTINGS_SECRET_NO_HASH_RX if isinstance(value, bool) else _SETTINGS_SECRET_RX
    return bool(rx.search(str(name)))
# plain text fields kept as they are (after the secret check)
_SETTINGS_PLAIN = {"host", "urlbase", "category", "moviecategory", "tvcategory", "musiccategory", "directory",
                   "moviedirectory", "tvdirectory", "destination", "destinationdirectory", "watchfolder", "nzbfolder",
                   "torrentfolder", "strmfolder", "apipath", "path", "initialstate", "contentlayout", "seasonfolder"}
_SETTINGS_URLISH = {"url", "baseurl", "server", "serverurl", "address"}


def arr_settings_conf_errors(c):
    q = c.get("arr_settings")
    if q is None:
        return []
    if not isinstance(q, dict):
        return ['arr_settings must be {"keep_days": 30, "recent_days": 7}']
    errs = []
    bad = sorted(k for k in q if not k.startswith("_") and k not in ARR_SETTINGS_DEFAULTS)
    if bad:
        errs.append(f"unknown arr_settings key(s) {bad}")
    for k, hi in (("keep_days", 3650), ("recent_days", 365)):
        v = q.get(k)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= hi):
            errs.append(f"arr_settings.{k} is a whole number of days from 1 to {hi}")
    return errs


def arr_settings_conf(model):
    q = model.c.get("arr_settings") if isinstance(model.c.get("arr_settings"), dict) else {}
    return dict(ARR_SETTINGS_DEFAULTS, **{k: v for k, v in q.items() if k in ARR_SETTINGS_DEFAULTS and v is not None})


def _settings_url(v):
    """a URL as scheme://host:port only: a path or query may carry a token (a Discord webhook, an apikey= param)"""
    try:
        u = urllib.parse.urlsplit(str(v).strip())
    except ValueError:
        return "(set)"
    if not u.scheme or not u.hostname:
        return "(set)" if str(v).strip() else "(empty)"
    port = f":{u.port}" if _settings_port(u) else ""
    return f"{u.scheme}://{u.hostname}{port}"


def _settings_port(u):
    try:
        return u.port
    except ValueError:
        return None


def _settings_value(name, v, private=None, ftype=None):
    """one field's value as the snapshot keeps it: never a secret"""
    empty = v in (None, "", [], {})
    nm = str(name or "")
    if (private not in (None, "", "normal")) or str(ftype or "").lower() in ("password", "hidden") or \
            (_SETTINGS_SECRET_NO_HASH_RX.search(nm) if isinstance(v, bool) else _SETTINGS_SECRET_RX.search(nm)):
        return "(empty)" if empty else "(set)"
    if isinstance(v, bool) or v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)):
        return v
    if isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return sorted(v)[:100]
    if isinstance(v, str):
        low = nm.lower()
        if low in _SETTINGS_URLISH or "://" in v:
            return _settings_url(v) if v.strip() else "(empty)"
        if low in _SETTINGS_PLAIN and len(v) <= 300 and redact(v) == v and "?" not in v and "@" not in v:
            return v
    return "(empty)" if empty else "(set)"


def _settings_host_value(v):
    """a host setting from the fixed ARR_SETTINGS_HOST_KEEP list (none of them a secret)"""
    if isinstance(v, (bool, int, float)) or v is None:
        return v
    if isinstance(v, str):
        if "://" in v:
            return _settings_url(v)
        if len(v) <= 200 and redact(v) == v and "?" not in v and "@" not in v:
            return v
    return "(set)"


def scrub_provider(rec):
    """one download client, indexer, list, notification, root folder or path mapping -> what the snapshot keeps"""
    out = {}
    for k, v in rec.items():
        if k in ARR_SETTINGS_KEEP or (k.startswith("on") and k[2:3].isupper() and isinstance(v, bool)):
            if k in ("implementation", "protocol", "minimumAvailability", "seriesType", "listType", "monitor") and \
                    isinstance(v, str) and re.match(r"^[A-Za-z0-9 _.-]{0,100}\Z", v):
                out[k] = v                     # an enum's value, never a secret
            elif k in ("host", "path", "remotePath", "localPath", "rootFolderPath", "name") and isinstance(v, str):
                out[k] = _settings_value("path" if k != "host" else "host", v) if k != "name" else v[:200]
            elif isinstance(v, dict):
                out[k] = {kk: _settings_value(kk, vv) for kk, vv in sorted(v.items())}
            else:
                out[k] = _settings_value(k, v)
    fields = {}
    for f in rec.get("fields") or []:
        if isinstance(f, dict) and f.get("name"):
            fields[str(f["name"])[:80]] = _settings_value(f.get("name"), f.get("value"), f.get("privacy"),
                                                          f.get("type"))
    if fields:
        out["fields"] = fields
    return out


def arr_settings_snapshot(cli, ver=None):
    """-> {"version", "sections": {section: {id: scrubbed record}}, "host": {...}, "errors": {section: why}}"""
    snap = {"version": str(ver or "") or None, "sections": {}, "host": {}, "errors": {}}
    for sec, path, _ in ARR_SETTINGS_SECTIONS:
        try:
            recs = cli.get(path) or []
        except Exception as e:                 # noqa: BLE001  one section that can't be read is noted, not fatal
            snap["errors"][sec] = redact(str(e))[:120]
            continue
        snap["sections"][sec] = {str(r.get("id")): scrub_provider(r) for r in recs
                                 if isinstance(r, dict) and r.get("id") is not None}
    try:
        h = cli.get("/config/host") or {}
        snap["host"] = {k: _settings_host_value(h.get(k)) for k in ARR_SETTINGS_HOST_KEEP if k in h}
    except Exception as e:                     # noqa: BLE001
        snap["errors"]["host"] = redact(str(e))[:120]
    return snap


def _settings_diff_rec(a, b, prefix=""):
    """[(field, old, new)] between two scrubbed records"""
    out = []
    for k in sorted(set(a) | set(b)):
        va, vb = a.get(k), b.get(k)
        if isinstance(va, dict) and isinstance(vb, dict):
            out += _settings_diff_rec(va, vb, f"{prefix}{k}.")
        elif va == "(set)" and isinstance(vb, bool) and "hash" in k.lower():
            # a snapshot from before 1.0.8 kept a "hash" switch as "(set)": its first real value is no change
            continue
        elif va != vb:
            out.append((f"{prefix}{k}", va, vb))
    return out


def arr_settings_diff(old, new):
    """[{"section", "what", "name", "fields": [[field, old, new]]}] between two snapshots of one arr. A section that
    couldn't be read in either is not compared (no false "removed")."""
    out = []
    if old.get("version") and new.get("version") and old["version"] != new["version"]:
        out.append({"section": "version", "what": "updated", "name": f"{old['version']} → {new['version']}",
                    "fields": []})
    labels = {sec: lab for sec, _, lab in ARR_SETTINGS_SECTIONS}
    for sec, _, _ in ARR_SETTINGS_SECTIONS:
        a, b = (old.get("sections") or {}).get(sec), (new.get("sections") or {}).get(sec)
        if not isinstance(a, dict) or not isinstance(b, dict):
            continue
        for i in sorted(set(a) | set(b), key=lambda x: (len(x), x)):
            ra, rb = a.get(i), b.get(i)
            name = str((rb or ra or {}).get("name") or (rb or ra or {}).get("path") or f"#{i}")[:200]
            # 1.0.8: the record's id, protocol and kind ride along (the page's plain words and the own-writes match
            # use them); _settings_change_words, and so the To fix row's id, never reads them
            ref = {"id": str(i)[:20]}
            for k in ("protocol", "implementation"):
                v = (rb or ra or {}).get(k)
                if isinstance(v, str) and re.match(r"^[A-Za-z0-9 _.-]{1,100}\Z", v):
                    ref[k] = v
            if ra is None:
                out.append(dict({"section": labels[sec], "what": "added", "name": name, "fields": []}, **ref))
            elif rb is None:
                out.append(dict({"section": labels[sec], "what": "removed", "name": name, "fields": []}, **ref))
            else:
                d = _settings_diff_rec(ra, rb)
                if d:
                    out.append(dict({"section": labels[sec], "what": "changed", "name": name,
                                     "fields": [[f, x, y] for f, x, y in d][:40]}, **ref))
    if isinstance(old.get("host"), dict) and isinstance(new.get("host"), dict) and old["host"] and new["host"]:
        d = _settings_diff_rec(old["host"], new["host"])
        if d:
            out.append({"section": "General", "what": "changed", "name": "host settings",
                        "fields": [[f, x, y] for f, x, y in d][:40]})
    return out


def _settings_change_words(c):
    f = "; ".join(f"{x[0]}: {x[1]} → {x[2]}" for x in c.get("fields") or [])
    return f"{c['section']} {c['what']}: {c['name']}" + (f" ({f[:300]})" if f else "")


# 1.0.8: the tool's own writes that land in what arr-settings snapshots: an Apps fix button, Indexers' Set the
# suggested priorities…, or a Keep it fixed switch (all journaled as fix rows in journals/actions-*.jsonl). A change
# they explain is filed as fine ("made by Optimizearr at …"), never reported as changed by someone else.
#   indexer-reject-blocklisted: the arr's own indexer (instance, id or name), its fields entry
#   indexer-priority / indexer-disable: a Prowlarr indexer, which Prowlarr's sync writes to each arr's copy named
#     "<name> (Prowlarr)" (priority; enable or the three search switches, or the copy removed / added back)
#   prowlarr-app-reject: Prowlarr's switch for one library: Prowlarr writes it to that library's "… (Prowlarr)" indexers
SETTINGS_OWN_DOS = ("indexer-reject-blocklisted", "prowlarr-app-reject", "indexer-priority", "indexer-disable")
SETTINGS_OWN_SLACK = 86400          # a write up to a day before the last snapshot still counts (Prowlarr syncs later)
SETTINGS_SEARCH_FIELDS = ("enableRss", "enableAutomaticSearch", "enableInteractiveSearch")


def settings_own_writes(jdir, since_ts, until_ts):
    """the fix rows (phase ok) of SETTINGS_OWN_DOS journaled between since_ts and until_ts -> [{"ts", "at", "do",
    "via", "instance", "target", "name", "field", "after"}], oldest first. Only ids, names and values: what the
    journal keeps"""
    try:
        first = datetime.datetime.fromtimestamp(since_ts).strftime("%Y%m%d")
        names = sorted(f for f in os.listdir(jdir) if re.fullmatch(r"actions-\d{8}\.jsonl", f) and f[8:16] >= first)
    except (OSError, ValueError, OverflowError):
        return []
    out = []
    for f in names:
        try:
            with open(os.path.join(jdir, f), errors="replace") as fh:
                lines = [x for x in fh if '"fix"' in x and '"ok"' in x][-5000:]
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            fx = r.get("fix") if isinstance(r, dict) and r.get("phase") == "ok" else None
            if not isinstance(fx, dict) or fx.get("do") not in SETTINGS_OWN_DOS or fx.get("preview"):
                continue
            try:
                ts = datetime.datetime.fromisoformat(str(r.get("at") or "")).timestamp()
            except (ValueError, OverflowError, OSError):
                continue
            if not since_ts <= ts <= until_ts:
                continue
            out.append({"ts": ts, "at": str(r.get("at"))[:19], "do": fx["do"], "via": str(fx.get("via") or "")[:40],
                        "instance": str(fx.get("instance") or ""), "target": str(fx.get("target") or ""),
                        "name": str(fx.get("name") or "")[:200], "field": str(fx.get("field") or ""),
                        "after": fx.get("after")})
    out.sort(key=lambda w: w["ts"])
    return out


def settings_change_own(c, inst, writes):
    """the tool's own writes that explain change c of library inst -> {"all": every changed field explained,
    "fields": [the fields explained], "at", "do", "via"} of the newest such write, or None"""
    if not isinstance(c, dict) or c.get("section") != "Indexer" or not writes:
        return None
    name = str(c.get("name") or "")
    mine = []
    for w in writes:
        if w["do"] == "indexer-reject-blocklisted":
            if w["instance"] == inst and (w["target"] == str(c.get("id") or "") or w["name"] == name):
                mine.append(w)
        elif w["do"] == "prowlarr-app-reject":
            if w["instance"] == inst and prowlarr_synced(name):
                mine.append(w)
        elif not w["instance"] and w["name"] and name == f"{w['name']} (Prowlarr)":
            mine.append(w)
    if not mine:
        return None
    hits = []
    if c.get("what") in ("added", "removed"):
        # Prowlarr takes an indexer it turned off out of its apps, and puts it back when it is on again
        want = c["what"] == "added"
        hits = [("", w) for w in mine if w["do"] == "indexer-disable" and w["after"] is want]
        n_fields = 1
    elif c.get("what") == "changed":
        fields = [x for x in c.get("fields") or [] if isinstance(x, (list, tuple)) and len(x) == 3]
        n_fields = len(fields)
        for f, _old, new in fields:
            for w in reversed(mine):
                if (w["do"] in ("indexer-reject-blocklisted", "prowlarr-app-reject") and f == "fields." + REJECT_BLOCKLISTED_FIELD
                        and _same_typed(new, w["after"])) or \
                        (w["do"] == "indexer-priority" and f == "priority" and _same_typed(new, w["after"])) or \
                        (w["do"] == "indexer-disable" and f in ("enable",) + SETTINGS_SEARCH_FIELDS
                         and isinstance(w["after"], bool) and new is w["after"]):
                    hits.append((f, w))
                    break
    else:
        return None
    if not hits:
        return None
    w = max((h[1] for h in hits), key=lambda x: x["ts"])
    return {"all": len(hits) >= n_fields, "fields": [f for f, _ in hits if f], "at": w["at"], "do": w["do"],
            "via": w["via"]}


def cmd_arr_settings(model, args):
    """read-only: snapshot each arr's settings (no secret kept) and list what changed since the last run"""
    banner(model, "arr-settings")
    conf = arr_settings_conf(model)
    now_ts = time.time()
    d = state_path(model, ARR_SETTINGS_DIR)
    os.makedirs(d, exist_ok=True)
    clients = connect(model, args.only)
    rp = state_path(model, ARR_SETTINGS_REPORT)
    old_rep = read_json_quiet(rp)
    old_rep = old_rep if isinstance(old_rep, dict) else {}
    rep = {"at": now().isoformat(timespec="seconds"), "instances": {}, "recent_days": conf["recent_days"]}
    found = ours_n = 0
    own_writes = None
    stamp = f"{now():%Y%m%d}"
    for n, ic in sorted((model.c.get("instances") or {}).items()):
        if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr") or (args.only and n not in args.only):
            continue
        prev_inst = (old_rep.get("instances") or {}).get(n) if isinstance(old_rep.get("instances"), dict) else None
        recent = [c for c in (prev_inst or {}).get("recent") or [] if isinstance(c, dict)
                  and now_ts - float(c.get("at") or 0) < conf["recent_days"] * 86400]
        if n not in clients:
            rep["instances"][n] = {"app": ic["app"], "error": "not reachable", "changes": [], "recent": recent}
            continue
        cli, app, ver = clients[n]
        snap = arr_settings_snapshot(cli, ver)
        lp = os.path.join(d, f"{n}.json")
        old = read_json_quiet(lp)
        changes = arr_settings_diff(old, snap) if isinstance(old, dict) else []
        if changes:
            # the tool's own writes since the last snapshot (Apps fixes, Keep it fixed): marked, filed as fine
            since = float(old.get("at") or 0) if isinstance(old.get("at"), (int, float)) else 0
            since = (since or now_ts - conf["recent_days"] * 86400) - SETTINGS_OWN_SLACK
            if own_writes is None or own_writes[0] != since:
                own_writes = (since, settings_own_writes(state_path(model, "journals"), since, now_ts + 60))
        for c in changes:
            c["at"] = int(now_ts)
            ours = settings_change_own(c, n, own_writes[1]) if own_writes else None
            if ours:
                c["ours"] = ours
        write_json_atomic(lp, dict(snap, at=int(now_ts)))
        write_json_atomic(os.path.join(d, f"{n}-{stamp}.json"), dict(snap, at=int(now_ts)))
        rep["instances"][n] = {"app": app, "version": snap["version"], "first": not isinstance(old, dict),
                               "errors": snap["errors"], "changes": changes, "recent": (changes + recent)[:200],
                               "counts": {sec: len(v) for sec, v in snap["sections"].items()}}
        mine = [c for c in changes if (c.get("ours") or {}).get("all")]
        found += len(changes) - len(mine)
        ours_n += len(mine)
        print(f"\n## {n} ({app} {snap['version'] or '?'})" + (": first snapshot, nothing to compare yet"
                                                                  if not isinstance(old, dict) else ""))
        for sec, why in sorted(snap["errors"].items()):
            print(f"  note: {sec} not read ({why})")
        for c in changes:
            print(f"  {'OURS   ' if c in mine else 'CHANGED'}  {_settings_change_words(c)}"
                  + (f" (made by Optimizearr at {c['ours']['at'].replace('T', ' ')[:16]})" if c in mine else ""))
    cut = now_ts - conf["keep_days"] * 86400
    for f in os.listdir(d):
        m = re.match(r"^(.+)-(\d{8})\.json\Z", f)
        if m:
            try:
                ts = datetime.datetime.strptime(m.group(2), "%Y%m%d").timestamp()
            except ValueError:
                continue
            if ts < cut:
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass
    write_json_atomic(rp, rep)
    print(f"\nARR SETTINGS: {found} change(s) since the last run"
          + (f" ({ours_n} more made by Optimizearr itself, filed as fine)" if ours_n else "")
          + ". It only reads: nothing was changed; no secret was kept.")
    return 1 if found else 0


# ================================================================= Jellyfin and Emby
# The four Plex features, against Jellyfin's or Emby's own REST API: the library check (media-check), the date-added
# fix (media-snapshot, media-addedat: an item's DateCreated), Leaving Soon (one BoxSet collection) and watch history
# (each user's played state, from the server's own user data; no Jellystat). GETs only, except the two kinds of write
# MediaServerClient.write lets through, checked before a byte is sent:
#   - one item's DateCreated: the item's own full DTO (read just before) sent back with only DateCreated changed
#     (POST /Items/<id>: Jellyfin's and Emby's item update takes the whole item and clears what it leaves out), never
#     later than now;
#   - Leaving Soon's one named collection: create it (POST /Collections?Name=&Ids=<one id>), add one title (POST
#     /Collections/<id>/Items?Ids=<one id>), take one title out (DELETE /Collections/<id>/Items?Ids=<one id>:
#     membership only).
# Never an item delete, a collection delete, a refresh, a library scan or any settings call. The key comes from the
# variable api_key_env names (or a key saved on Settings), goes in a header, never in a URL, and is never stored.
# The servers' own config files are never read.
MS_KINDS = ("jellyfin", "emby")
MS_LABEL = {"jellyfin": "Jellyfin", "emby": "Emby"}
MS_KEY_ENV = {"jellyfin": "JELLYFIN_API_KEY", "emby": "EMBY_API_KEY"}
MS_KEYS = {"url", "api_key_env", "user", "path_map", "min_age_hours", "timeout", "sections", "watch_history"}
MS_PAGE = 500
MS_SORT_BY = "SortName,ProductionYear,DateCreated"     # ItemSortBy values Jellyfin and Emby both accept
# ItemFields (Jellyfin's and Emby's enum names) that make one item's DTO complete for every property POST /Items/{id}
# sets from the body: Settings brings ForcedSortName, LockedFields, LockData and the preferred metadata language and
# country; the rest are the item's own lists and texts. OfficialRating, PremiereDate, EndDate and the like are basic
# fields, always in the DTO.
MS_ITEM_FIELDS = ("Settings,SortName,CustomRating,OriginalTitle,Overview,Tags,Genres,Studios,People,Taglines,"
                  "ProviderIds,ProductionLocations,RemoteTrailers,DateCreated,Path")
# DTO fields that change on their own between two reads: never compared on the read back
MS_VOLATILE_FIELDS = {"DateCreated", "Etag", "DateLastSaved", "DateLastRefreshed", "DateLastMediaAdded", "UserData",
                      "RefreshState", "ImageBlurHashes", "ImageTags", "BackdropImageTags", "PlayAccess"}
MS_ID_RX = re.compile(r"^(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}|\d{1,12})\Z")
MS_SECTION_RX = re.compile(r"^(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}|\d{1,12})\Z")
MS_COLLECTION_TYPE = {"movies": "movie", "tvshows": "show"}
MS_CHECK_REPORT = "media-check.json"
_MS_LS_WRITES = (("POST", re.compile(r"^/Collections\Z")),
                 ("POST", re.compile(r"^/Collections/[^/?]+/Items\Z")),
                 ("DELETE", re.compile(r"^/Collections/[^/?]+/Items\Z")))


def ms_conf_errors(c):
    """config problems in the jellyfin and emby blocks ([] when fine)"""
    errs = []
    for kind in MS_KINDS:
        b = c.get(kind)
        if b is None:
            continue
        if not isinstance(b, dict) or not re.match(r"^https?://[^/\s]+", str(b.get("url") or "")):
            errs.append(f'{kind} must be {{"url": "http://{kind}:8096", "api_key_env": "{MS_KEY_ENV[kind]}"}}, '
                        'plus "sections": [...] (optional) (the key itself stays in the environment)')
            continue
        env = b.get("api_key_env", MS_KEY_ENV[kind])
        if not isinstance(env, str) or not re.match(r"^[A-Z][A-Z0-9_]{1,63}\Z", env):
            errs.append(f"{kind}.api_key_env is the name of the variable that holds the API key, e.g. "
                        f"{MS_KEY_ENV[kind]}")
        bad = sorted(k for k in b if not k.startswith("_") and k not in MS_KEYS)
        if bad:
            errs.append(f"unknown {kind} key(s) {bad} (the API key comes from the variable api_key_env names)")
        pm = b.get("path_map")
        if pm is not None and not (isinstance(pm, dict) and all(
                isinstance(k, str) and isinstance(v, str) for k, v in pm.items() if not k.startswith("_"))):
            errs.append(f"{kind}.path_map maps {MS_LABEL[kind]}'s paths to Radarr and Sonarr's paths, e.g. "
                        '{"/media": "/data/media"}')
        sc = b.get("sections")
        if sc is not None and not (
                (isinstance(sc, list) and all(isinstance(x, (str, int)) and not isinstance(x, bool) for x in sc))
                or (isinstance(sc, dict) and all(k.startswith("_") or v is None or (isinstance(v, list) and all(
                    isinstance(x, str) for x in v)) for k, v in sc.items()))):
            errs.append(f'{kind}.sections is a list of {MS_LABEL[kind]} library names or ids, e.g. ["Movies", '
                        '"Shows"], or {"Movies": ["radarr"], "Shows": ["sonarr"]}')
        elif isinstance(sc, dict):
            unknown = sorted({x for k, v in sc.items() if not k.startswith("_") for x in v or []}
                             - set(c.get("instances") or {}))
            if unknown:
                errs.append(f"{kind}.sections names instance(s) {unknown} that are not in the config's instances")
        if b.get("watch_history") is not None and not isinstance(b["watch_history"], bool):
            errs.append(f"{kind}.watch_history must be true or false")
        u = b.get("user")
        if u is not None and not (isinstance(u, str) and u.strip() and len(u) <= 100):
            errs.append(f"{kind}.user is the name of the {MS_LABEL[kind]} user items are read as (default: the "
                        "first administrator)")
        for k, zero, need in (("min_age_hours", True, "0 or more"), ("timeout", False, "above 0")):
            v = b.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or not (v or zero)):
                errs.append(f"{kind}.{k} must be a number {need}")   # 0 hours: a file is checked as soon as it is added
    return errs


def ms_iso(ts):
    """epoch seconds -> the ISO form Jellyfin and Emby write DateCreated in"""
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")


MS_DATE_RX = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,7})?Z\Z")


def _ms_ts(v):
    """a server date ("2024-01-02T03:04:05.1234567Z", exactly that shape) -> epoch seconds, else None"""
    t = _iso_ts(v) if isinstance(v, str) and MS_DATE_RX.match(v) and not v.startswith("0001") else None
    return int(t) if t and t > 0 else None


def _pids(x):
    """an item's provider ids, keys lowercased ({"tmdb": "603", "imdb": "tt0133093", "tvdb": "81189"}). Two keys that
    differ only in case (Emby: "Imdb" and "IMDB"): the first non-empty value is kept"""
    p = (x or {}).get("ProviderIds")
    out = {}
    for k, v in p.items() if isinstance(p, dict) else ():
        v = str(v).strip() if v is not None else ""
        if v and str(k).lower() not in out:
            out[str(k).lower()] = v
    return out


def ms_movie_keys(m):
    p = _pids(m)
    out = []
    if re.match(r"^\d+\Z", p.get("tmdb", "")):
        out.append(f"tmdb:{p['tmdb']}")
    if re.match(r"^tt\d+\Z", p.get("imdb", "")):
        out.append(f"imdb:{p['imdb']}")
    return out


def ms_shown_path(text):
    """a path or error text as logs and journals may show it: a user's id (/Users/<id>/...) left out"""
    return re.sub(r"(/Users/)[^/?\s\"']+", r"\1<user>", str(text))


class MSKeyMissing(Abort, RuntimeError):
    """a server's key is not set: a STOP for a single-server command, one server not read in a loop over several"""


class MediaServerClient:
    """Jellyfin or Emby: GETs, plus the writes write_refusal() lets through (one item's DateCreated; Leaving Soon's
    one collection). Jellyfin's key goes in `Authorization: MediaBrowser Token="..."`, Emby's in X-Emby-Token; Emby's
    API lives under /emby (added unless the url already ends with it). A redirect to another host, https -> http, or
    of any write is refused (_NoWriteRedirect). Errors name the path only."""

    started = False                      # ms_played: a date or a position without a count is a play too (Leaving Soon's client)
    whole = False                        # items: a list cut short raises (Leaving Soon's client, ls_client)

    def __init__(self, kind, conf, opener=None):
        if kind not in MS_KINDS:
            raise ValueError(kind)
        self.kind, self.label, self.conf = kind, MS_LABEL[kind], conf
        self.url = str(conf["url"]).rstrip("/")
        self.prefix = "/emby" if kind == "emby" and not self.url.lower().endswith("/emby") else ""
        env = conf.get("api_key_env") or MS_KEY_ENV[kind]
        self.key = os.environ.get(env) or ""
        if not self.key:
            raise MSKeyMissing(f"environment variable {env} (the {self.label} API key) is not set")
        add_secret(self.key)
        self.timeout = conf.get("timeout") or 60
        self.opener = opener or _OPENER
        self.collection_name = None      # leaving_soon.collection: the one collection written
        self.refresh_id = None           # ms-refresh: the one item ms_refresh_one checked, nothing else
        self.collection_ids = set()      # its id, once listed
        self.dtos = {}                   # item id -> its full DTO, read just before a date write
        self.mixed_libs = []             # the names of the libraries that hold movies and series in one (ms_libraries skips them)
        self.other_libs = []             # the names of the "home videos" libraries (skipped too)
        self.loose_plays = {}            # library id -> how many played episodes there stand under no show (ms_ls_section)
        self.no_ids = {}                 # library id -> (title, what, how many items no provider id matches)
        self.played_ok = True
        self.oldest_play = {}            # library id -> the oldest play ms_played saw there
        self._uid = None
        self._users = None

    def headers(self, body=False):
        h = {"Accept": "application/json"}
        if self.kind == "jellyfin":
            h["Authorization"] = ('MediaBrowser Client="Optimizearr", Device="Optimizearr", '
                                  f'DeviceId="optimizearr", Version="1", Token="{self.key}"')
        else:
            h["X-Emby-Token"] = self.key
        if body:
            h["Content-Type"] = "application/json"
        return h

    def _open(self, method, path, params=None, body=None):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
        req = urllib.request.Request(self.url + self.prefix + path + q, data=data, method=method,
                                     headers=self.headers(body is not None))
        return self.opener.open(req, timeout=self.timeout)

    def get(self, path, **params):
        shown = ms_shown_path(path)
        try:
            with self._open("GET", path, params) as r:
                raw = r.read()
            if raw.lstrip()[:1] == b"<":             # a login page or a proxy, not the API
                raise RuntimeError(f"{self.label} " + not_json_hint("GET", shown, raw))
            return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{self.label} {shown}: HTTP {e.code}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise RuntimeError(f"{self.label} {shown}: {ms_shown_path(redact(e))}") from None

    def write_refusal(self, method, path, params=None, body=None):
        """None when this is one of the writes this tool makes, else why it is refused"""
        params = params or {}
        m = re.match(r"^/Items/([^/?]+)\Z", path)
        if method == "POST" and m:
            iid = m.group(1)
            dto = self.dtos.get(iid)
            if not MS_ID_RX.match(iid) or params or not isinstance(body, dict) or not isinstance(dto, dict):
                return "an item edit other than the date-added fix"
            if str(body.get("Id")) != iid or \
                    {k: v for k, v in body.items() if k != "DateCreated"} != \
                    {k: v for k, v in dto.items() if k != "DateCreated"}:
                return "an item edit that changes more than DateCreated"
            ts = _ms_ts(body.get("DateCreated"))
            if not ts or ts > time.time() + 60:
                return "a DateCreated that is not a date, or later than now"
            return None
        m = re.match(r"^/Items/([^/?]+)/Refresh\Z", path)
        if m:
            # ms-refresh: one item's metadata refresh with the fixed, non-destructive parameters (nothing replaced)
            if method != "POST" or body is not None or not MS_ID_RX.match(m.group(1)) or \
                    m.group(1) != self.refresh_id or params != MS_REFRESH_PARAMS[self.kind]:
                return "a refresh other than the one item's plain metadata refresh"
            return None
        if body is not None:
            return "not a write this tool makes"
        if not MS_ID_RX.match(str(params.get("Ids") or "")):
            return "a collection write of more or less than one item"
        if method == "POST" and path == "/Collections":
            if set(params) - {"Name", "Ids", "IsLocked"} or not self.collection_name or \
                    params.get("Name") != self.collection_name or str(params.get("IsLocked", "false")) != "false":
                return "a collection other than leaving_soon.collection"
            return None
        m = re.match(r"^/Collections/([^/?]+)/Items\Z", path)
        if method in ("POST", "DELETE") and m and set(params) == {"Ids"}:
            if m.group(1) not in self.collection_ids:
                return "a collection other than leaving_soon.collection"
            return None
        return "not a write this tool makes"

    def write(self, method, path, params=None, body=None):
        """one allowed write (write_refusal). An HTTP error or a login page means the server refused it; no answer, a
        gateway's or a cut one raises PlexUnsure (it may have been applied: write_outcome). -> the answer's JSON, or {}"""
        report_only_gate(f"{self.label} {method} {ms_shown_path(path)}")
        why = self.write_refusal(method, path, params, body)
        if why:
            raise Abort(f"{self.label}: refusing {method} {path}: {why}")
        try:
            with self._open(method, path, params, body) as r:
                ans = write_answer(method, path, r.read(), answer_type(r))
        except urllib.error.HTTPError as e:
            raise (PlexUnsure if write_outcome(e) == "unknown" else RuntimeError)(f"{self.label} {path}: HTTP {e.code}"
                                                                                  ) from None
        except BadAnswer as e:
            raise (PlexUnsure if write_outcome(e) == "unknown" else RuntimeError)(f"{self.label} {redact(e)}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise PlexUnsure(f"{self.label} {path}: {redact(e)}") from None
        return {} if ans is None else ans

    def items(self, path="/Items", **params):
        """every row of a paged item query (StartIndex/Limit, TotalRecordCount), in a stable order (SortBy: names
        both servers know), each item once. A page that brings back only items already seen (a stuck or repeated
        page) stops the read with an error instead of looping or double counting. So does an answer without its list
        and, in a read of what users played or marked and in every read of Leaving Soon's (whole), one that stops short
        of its own total: it isn't "no plays", nor "on no playlist". CollapseBoxSetItems=false: asked without a user, Jellyfin
        12 lists a collection in the place of every title in it."""
        start, seen = 0, set()
        params = dict({"SortBy": MS_SORT_BY, "SortOrder": "Ascending", "CollapseBoxSetItems": "false"}, **params)
        while True:
            d = self.get(path, **dict(params, StartIndex=start, Limit=MS_PAGE))
            rows = d.get("Items") if isinstance(d, dict) else d
            if not isinstance(rows, list):
                raise RuntimeError(f"{self.label} {ms_shown_path(path)}: the answer has no list of items")
            rows = [x for x in rows if isinstance(x, dict)]
            ids = [str(x.get("Id")) for x in rows if x.get("Id")]
            if ids and all(i in seen for i in ids):
                raise RuntimeError(f"{self.label} {path}: the page at {start} repeats items already read (paging "
                                   "is not stable); nothing was decided on it")
            yield from (x for x in rows if not x.get("Id") or str(x.get("Id")) not in seen)
            seen.update(ids)
            start += len(rows)
            total = d.get("TotalRecordCount") if isinstance(d, dict) else None
            if not rows and isinstance(total, int) and start < total and \
                    (self.whole or params.get("EnableUserData")):
                raise RuntimeError(f"{self.label} {ms_shown_path(path)}: the list stopped at {start} of {total} items")
            if not rows or (start >= total if isinstance(total, int) else len(rows) < MS_PAGE):
                return

    def users(self):
        """the server's enabled users: ids only are used (no user name is ever stored). None at all raises: every
        server has one, and with none to ask every title would look never played"""
        if self._users is None:
            d = self.get("/Users")
            rows = d.get("Items") if isinstance(d, dict) else d
            us = [u for u in rows if isinstance(u, dict) and u.get("Id") and
                  not (u.get("Policy") or {}).get("IsDisabled")] if isinstance(rows, list) else []
            if not us:
                raise RuntimeError(f"{self.label} /Users: no enabled user in the answer (is the key an administrator's?)")
            self._users = us
        return self._users

    def user_id(self):
        """the user a single item's full DTO is read as: <kind>.user, else the first administrator"""
        if self._uid:
            return self._uid
        want = str(self.conf.get("user") or "").strip().lower()
        us = self.users()
        pick = [u for u in us if str(u.get("Name") or "").strip().lower() == want] if want else \
            [u for u in us if (u.get("Policy") or {}).get("IsAdministrator")]
        if not pick:
            raise RuntimeError(f"{self.label}: no {'user named ' + repr(want) if want else 'administrator'} to read "
                               f"items as (set {self.kind}.user)")
        self._uid = str(pick[0]["Id"])
        return self._uid

    def user_items(self, uid, **params):
        """one user's view of the items (with UserData)"""
        if self.kind == "jellyfin":
            return self.items("/Items", userId=uid, **params)
        return self.items(f"/Users/{uid}/Items", **params)

    def item(self, iid):
        """one item's full DTO, as the server's own metadata editor reads it before saving"""
        iid = str(iid)
        if not MS_ID_RX.match(iid):
            raise RuntimeError(f"{self.label}: {iid!r} is not an item id")
        uid = self.user_id()
        # Fields: every editable property the server's POST /Items/{id} assigns from the body, so a DTO that is
        # written back never clears one the default answer left out (a single-item read returns all fields on
        # current servers; naming them keeps that true on servers that trim the default)
        if self.kind == "jellyfin":
            try:
                d = self.get(f"/Items/{iid}", userId=uid, Fields=MS_ITEM_FIELDS)         # Jellyfin 10.9+
            except RuntimeError as e:
                if not re.search(r"HTTP 40[45]\b", str(e)):
                    raise
                d = self.get(f"/Users/{uid}/Items/{iid}", Fields=MS_ITEM_FIELDS)         # older Jellyfin
        else:
            d = self.get(f"/Users/{uid}/Items/{iid}", Fields=MS_ITEM_FIELDS)
        if not isinstance(d, dict) or str(d.get("Id") or "").replace("-", "").lower() != iid.replace("-", "").lower():
            raise RuntimeError(f"{self.label}: item {iid} answered as another item")
        return d

    def date_created(self, iid):
        """-> (DateCreated as epoch seconds or None, the full DTO); the DTO is kept for the one write that may follow"""
        d = self.item(iid)
        self.dtos[str(iid)] = d
        return _ms_ts(d.get("DateCreated")), d


def ms_configured(model):
    return [k for k in MS_KINDS if isinstance(model.c.get(k), dict)]


def ms_pick(model, args):
    """the servers a run covers: --server, else every one configured"""
    want = getattr(args, "server", None)
    have = ms_configured(model)
    if want:
        if want not in have:
            die(f'no "{want}" block in the config')
        return [want]
    return have


def ms_libraries(mc):
    """the server's movie and TV libraries -> [{key, title, type (movie/show), locations}]"""
    d = mc.get("/Library/VirtualFolders")
    rows = d.get("Items") if isinstance(d, dict) else d
    if mc.whole and not isinstance(rows, list):          # Leaving Soon: no list isn't "no library"
        raise RuntimeError(f"{mc.label} /Library/VirtualFolders: the answer has no list of libraries")
    out = []
    mc.mixed_libs = [str(x.get("Name") or "?") for x in rows or [] if isinstance(x, dict) and
                     str(x.get("CollectionType") or "mixed").lower() == "mixed"]
    mc.other_libs = [str(x.get("Name") or "?") for x in rows or [] if isinstance(x, dict) and
                     str(x.get("CollectionType") or "").lower() == "homevideos"]
    for x in rows or []:
        if not isinstance(x, dict):
            continue
        t = MS_COLLECTION_TYPE.get(str(x.get("CollectionType") or "").lower())
        key = str(x.get("ItemId") or x.get("Id") or "")
        if t and not key and mc.whole:                   # Leaving Soon: a library it can't ask about isn't "no library"
            raise RuntimeError(f"{mc.label} gives no id for its library {x.get('Name')}, so it can't be read")
        if t and key:
            out.append({"key": key, "title": x.get("Name"), "type": t,
                        "locations": [str(p) for p in x.get("Locations") or [] if p]})
    return out


def ms_resolve_sections(mc, conf):
    """plex_resolve_sections for Jellyfin/Emby: <kind>.sections as the server has them -> (sections, missing)"""
    pmap = conf.get("path_map") or {}
    have = ms_libraries(mc)
    out, missing = {}, []
    for ref, insts in plex_sections_conf(conf).items():
        d = next((x for x in have if x["key"] == ref), None)
        if d is None:
            named = [x for x in have if str(x["title"] or "").strip().lower() == ref.strip().lower()]
            if len(named) > 1:
                raise Abort(f"{mc.kind}.sections: more than one {mc.label} library is named {ref!r} (ids "
                            f"{', '.join(x['key'] for x in named)}): list it by its id")
            d = named[0] if named else None
        if d is None:
            missing.append(ref)
            continue
        key = d["key"]
        if key in out:
            prev = out[key]["instances"]
            if prev is not None or insts is not None:
                out[key]["instances"] = sorted(set(prev or []) | set(insts or [])) or None
            continue
        out[key] = {"key": key, "title": d["title"], "type": d["type"],
                    "roots": [plex_map(p, pmap) for p in d["locations"]], "instances": insts}
    return list(out.values()), missing


def ms_missing_msg(mc, missing):
    try:
        have = [str(x["title"]) for x in ms_libraries(mc)]
    except RuntimeError:
        have = []
    return (f"{mc.kind}.sections: {mc.label} has no library {', '.join(repr(m) for m in missing)}; its movie and TV "
            f"libraries are: {', '.join(repr(h) for h in have) or 'none'}")


def ms_section_items(mc, sec):
    """plex_section_items for Jellyfin/Emby -> {id key: [(item id, DateCreated)]}: movies by tmdb/imdb, episodes by
    the series' tvdb id + season/episode and by the episode's own tvdb id. Provider ids only, never a title."""
    items = collections.defaultdict(list)
    q = dict(ParentId=sec["key"], Recursive="true")
    if sec["type"] == "movie":
        none = 0
        for m in mc.items("/Items", IncludeItemTypes="Movie", Fields="ProviderIds,DateCreated", **q):
            keys = ms_movie_keys(m)
            none += not keys
            for k in keys:
                items[k].append((str(m.get("Id")), _ms_ts(m.get("DateCreated"))))
        mc.no_ids[sec["key"]] = (sec.get("title"), "movie(s) with no tmdb/imdb id", none)
        return items
    shows, none = {}, 0
    for s in mc.items("/Items", IncludeItemTypes="Series", Fields="ProviderIds", **q):
        tv = _pids(s).get("tvdb", "")
        if tv.isdigit():
            shows[str(s.get("Id"))] = tv
        else:
            none += 1
    mc.no_ids[sec["key"]] = (sec.get("title"), "series with no tvdb id", none)
    for e in mc.items("/Items", IncludeItemTypes="Episode", Fields="ProviderIds,DateCreated", **q):
        tv = shows.get(str(e.get("SeriesId")))
        dc = _ms_ts(e.get("DateCreated"))
        if tv and isinstance(e.get("ParentIndexNumber"), int) and isinstance(e.get("IndexNumber"), int):
            items[episode_key(tv, e["ParentIndexNumber"], e["IndexNumber"])].append((str(e.get("Id")), dc))
        etv = _pids(e).get("tvdb", "")
        if tv and etv.isdigit():
            items[episode_id_key(etv)].append((str(e.get("Id")), dc))
    return items


def ms_played(mc, sec, listed=None):
    """{item id: {"last", "plays", "users", "series", "name", "series_name", "year"}} for every movie or episode of
    one library that some user has played: each enabled user's own played state (UserData: Played, PlayCount,
    LastPlayedDate), summed over users. Every item is read, not only Filters=IsPlayed: that means watched to the end,
    so it leaves out a film someone stopped halfway (and on Jellyfin 10.10 and 10.11 one they started again). Only counts and dates are kept, never who. Raises RuntimeError when a user's
    list can't be read: nothing is decided on half the plays. mc.oldest_play: the oldest play seen, by library.
    listed (a dict): filled with what the users' lists hold, played or not: {movie id: True}, or for a TV library
    {series id: {season: {episode ids}}}; an episode with no file (Virtual) isn't there."""
    typ = "Movie" if sec["type"] == "movie" else "Episode"
    out = {}
    for u in mc.users():
        for x in mc.user_items(str(u["Id"]), ParentId=sec["key"], Recursive="true", IncludeItemTypes=typ,
                               Fields="ProviderIds,ProductionYear", EnableUserData="true"):
            ud = x.get("UserData") if isinstance(x.get("UserData"), dict) else {}
            if listed is not None and x.get("LocationType") != "Virtual" and isinstance(x.get("UserData"), dict):
                if typ == "Movie":
                    listed[str(x.get("Id"))] = True
                else:
                    listed.setdefault(str(x.get("SeriesId") or ""), {}).setdefault(
                        x.get("ParentIndexNumber"), set()).add(str(x.get("Id")))
            if not (ms_was_played(ud) if getattr(mc, "started", False) else ud.get("Played") or ud.get("PlayCount")):
                continue
            r = out.setdefault(str(x.get("Id")), {"last": 0, "plays": 0, "users": 0,
                                                  "series": str(x.get("SeriesId") or ""), "name": x.get("Name"),
                                                  "series_name": x.get("SeriesName"), "year": x.get("ProductionYear"),
                                                  "season": x.get("ParentIndexNumber"),
                                                  "ids": ms_movie_keys(x) if typ == "Movie" else []})
            lp = _ms_ts(ud.get("LastPlayedDate"))
            if lp:
                old = getattr(mc, "oldest_play", None) or {}
                mc.oldest_play = dict(old, **{sec["key"]: min(lp, old.get(sec["key"]) or lp)})
            r["last"] = max(r["last"], lp or 0)
            r["finished"] = r.get("finished", False) or bool(ud.get("Played"))
            r["undated"] = r.get("undated", False) or not lp        # played, but the server has no date for it
            pc = ud.get("PlayCount")
            r["plays"] += pc if isinstance(pc, int) and pc > 0 else 1
            r["users"] += 1
    return out


def ms_library(mc, pmap):
    """plex_library for Jellyfin/Emby (every movie and TV library) -> (sections, files {arr path: item}, items). An
    item's versions are its MediaSources; movies that share a tmdb id in one library count as one item's versions.
    viewed: some user played it (None when the played state could not be read: mc.played_ok is then False)."""
    secs, files, items = [], {}, []
    watch = mc.conf.get("watch_history") is not False
    mc.shared_ids = []                   # series/movies that share a provider id in one library (never matched)
    for d in ms_libraries(mc):
        roots = [plex_map(p, pmap) for p in d["locations"]]
        secs.append({"key": d["key"], "title": d["title"], "type": d["type"], "roots": roots})
        movie = d["type"] == "movie"
        played = None
        if watch:
            try:
                played = ms_played(mc, d)
            except RuntimeError:
                mc.played_ok = False
        q = dict(ParentId=d["key"], Recursive="true")
        series = {} if movie else {str(s.get("Id")): s for s in mc.items(
            "/Items", IncludeItemTypes="Series", Fields="ProviderIds,ProductionYear", **q)}
        by_tmdb = collections.defaultdict(list)
        # movies need MediaSources (several versions of one film); an episode's Path is enough and much lighter
        for m in mc.items("/Items", IncludeItemTypes="Movie" if movie else "Episode",
                          Fields="Path,ProviderIds,MediaSources,ProductionYear" if movie else
                          "Path,ProviderIds,ProductionYear", **q):
            srcs = [s.get("Path") for s in m.get("MediaSources") or [] if isinstance(s, dict) and s.get("Path")]
            srcs = srcs or ([m["Path"]] if m.get("Path") else [])
            parts = [plex_map(str(p), pmap) for p in dict.fromkeys(srcs)]
            # 1.0.8: the duration of each file (RunTimeTicks: the version's, else the item's)
            ticks = {str(s.get("Path")): s.get("RunTimeTicks") for s in m.get("MediaSources") or []
                     if isinstance(s, dict) and s.get("Path")}
            durs = {plex_map(str(p), pmap): _ms_secs(ticks.get(str(p)) or m.get("RunTimeTicks"), 1e7)
                    for p in dict.fromkeys(srcs)}
            iid = str(m.get("Id") or "")
            idents = []
            show_year = None
            if movie:
                keys = ms_movie_keys(m)
                ext, ident = bool(keys), (keys or [f"id:{iid}"])[0]
            else:
                srow = series.get(str(m.get("SeriesId"))) or {}
                sp = _pids(srow)
                show_year = srow.get("ProductionYear")
                etv = _pids(m).get("tvdb", "")
                ext = bool(sp.get("tvdb") or sp.get("tmdb"))
                sn, en = m.get("ParentIndexNumber"), m.get("IndexNumber")
                if etv.isdigit():
                    ident = f"tvdbep:{etv}"
                elif sp.get("tvdb", "").isdigit() and _plain_int(sn) and _plain_int(en):
                    # no episode tvdb id (most Jellyfin episodes): the series' tvdb id + season/episode, one key per
                    # episode a multi-episode file covers (IndexNumberEnd)
                    last = m.get("IndexNumberEnd")
                    last = last if _plain_int(last) and en <= last <= en + 20 else en
                    idents = [episode_key(sp["tvdb"], sn, x) for x in range(en, last + 1)]
                    ident = idents[0]
                else:
                    ident = f"id:{iid}"
            it = {"id": ident, "kind": d["type"], "section": d["title"], "rk": iid, "section_key": d["key"],
                  "title": m.get("Name") if movie else (m.get("SeriesName") or m.get("Name")),
                  "year": m.get("ProductionYear"), "show_year": show_year, "ids": idents or [ident],
                  "episode": None if movie else f"S{_int0(m.get('ParentIndexNumber')):02d}"
                                                f"E{_int0(m.get('IndexNumber')):02d}",
                  "guid": "", "external": ext, "viewed": None if played is None else iid in played,
                  "versions": max(1, len(parts)), "files": parts, "secs": {k: v for k, v in durs.items() if v}}
            items.append(it)
            if movie and ext and ident.startswith("tmdb:"):
                by_tmdb[ident].append(it)
            for f in parts:
                files[f] = it
        for group in by_tmdb.values():           # two items, one film: shown as one item with several versions
            if len(group) > 1:
                group[0]["versions"] = sum(x["versions"] for x in group)
                group[0]["files"] = [f for x in group for f in x["files"]]
        shared = collections.defaultdict(dict)
        if movie:
            for k, group in by_tmdb.items():
                for x in group:
                    shared[k][x["rk"]] = f"{x['title']}" + (f" ({x['year']})" if x.get("year") else "")
        else:
            for sid, srow in series.items():
                p = _pids(srow)
                for pk in ("tvdb", "tmdb"):
                    if p.get(pk, "").isdigit():
                        nm = str(srow.get("Name") or sid)
                        yr = srow.get("ProductionYear")
                        shared[f"{pk}:{p[pk]}"][sid] = nm + (f" ({yr})" if yr and f"({yr})" not in nm else "")
        for k, names in sorted(shared.items()):
            if len(names) > 1 and len(mc.shared_ids) < 200:
                mc.shared_ids.append({"section": d["title"], "section_key": d["key"], "id": k,
                                      "titles": sorted(names.values())[:6], "count": len(names)})
    return secs, files, items


def ms_by_id(mc, ids):
    """the items with these ids, asked for once: shows somebody played that the library's own list doesn't hold. One the server
    doesn't know is left out; a read that fails raises. Recursive: without it a server may answer an empty list"""
    ids, out = sorted(ids), []
    for i in range(0, len(ids), 50):
        out += [x for x in mc.items("/Items", Ids=",".join(ids[i:i + 50]), Recursive="true", Fields="ProviderIds,DateCreated")
                if str(x.get("Id")) in ids]
    return out


def ms_ls_section(mc, sec):
    """ls_plex_section for Jellyfin/Emby -> {state key: {"rk", "title", "last", "added"}}: last is the latest play by
    any user (a series: of any of its episodes), added the server's DateCreated. Played state is always read here:
    without it every title would look never played. unread: no user's list held it, so its plays aren't known;
    undated: some user played it on a day the server doesn't know. seasons_listed: {season: how many episodes the lists
    hold}. A play the users' lists hold and the library's own list doesn't is never dropped (1.2.8): a movie counts by the id it
    has there, a show is asked for by its item id (ms_by_id), and an episode under no show is counted (mc.loose_plays)."""
    listed = {}
    played = ms_played(mc, sec, listed)
    q = dict(ParentId=sec["key"], Recursive="true")
    out = {}
    if sec["type"] == "movie":
        none, own = 0, list(mc.items("/Items", IncludeItemTypes="Movie", Fields="ProviderIds,DateCreated", **q))
        there = {str(m.get("Id")) for m in own}
        for m in own + [{"Id": i, "Name": r["name"], "keys": r["ids"]} for i, r in played.items() if i not in there]:
            keys = m["keys"] if "keys" in m else ms_movie_keys(m)
            none += not any(k.startswith("tmdb:") for k in keys)
            for k in keys:
                if k.startswith("tmdb:"):
                    pr = played.get(str(m.get("Id"))) or {}
                    _ls_put(out, k, {"rk": str(m.get("Id")), "title": m.get("Name"),
                                     "last": pr.get("last") or None, "played": bool(pr),
                                     "unfinished": bool(pr) and not pr.get("finished"), "undated": bool(pr.get("undated")),
                                     "unread": str(m.get("Id")) not in listed,
                                     "added": _ms_ts(m.get("DateCreated"))})
        mc.no_ids[sec["key"]] = (sec.get("title"), "movie(s) with no tmdb id", none)
        return out
    last, any_play, finished, by_season = {}, set(), set(), collections.defaultdict(dict)
    undated = {r["series"] for r in played.values() if r.get("undated")}
    for r in played.values():
        if r["series"]:
            last[r["series"]] = max(last.get(r["series"], 0), r["last"])
            any_play.add(r["series"])
            if r.get("finished"):
                finished.add(r["series"])
            ls_ms_season_play(by_season[r["series"]], r)
    none, shows = 0, list(mc.items("/Items", IncludeItemTypes="Series", Fields="ProviderIds,DateCreated", **q))
    more = ms_by_id(mc, any_play - {str(s.get("Id")) for s in shows})
    gone = any_play - {str(s.get("Id")) for s in shows + more}
    for s in shows + more:
        tv = _pids(s).get("tvdb", "")
        none += not tv.isdigit()
        if tv.isdigit():
            _ls_put(out, f"tvdb:{tv}", {"rk": str(s.get("Id")), "title": s.get("Name"),
                                        "last": last.get(str(s.get("Id"))) or None,
                                        "played": str(s.get("Id")) in any_play,
                                        "unfinished": str(s.get("Id")) in any_play - finished,
                                        "undated": str(s.get("Id")) in undated,
                                        "added": _ms_ts(s.get("DateCreated")),
                                        "unread": str(s.get("Id")) not in listed,
                                        "seasons_listed": {k: len(v) for k, v in
                                                           (listed.get(str(s.get("Id"))) or {}).items()},
                                        "seasons_play": dict(by_season.get(str(s.get("Id"))) or {})})
    mc.no_ids[sec["key"]] = (sec.get("title"), "series with no tvdb id", none)
    mc.loose_plays[sec["key"]] = sum(1 for r in played.values() if not r["series"] or r["series"] in gone)
    return out


def ms_find_collection(mc, title):
    """Leaving Soon's collection (a BoxSet; Jellyfin's and Emby's collections are server-wide) -> {"rk", "smart":
    False, "members": {item id}} or None. Only this collection is ever written (mc.collection_name/_ids)."""
    want = title.strip().lower()
    rows = [x for x in mc.items("/Items", IncludeItemTypes="BoxSet", Recursive="true")
            if str(x.get("Name") or "").strip().lower() == want]
    mc.collection_name = title
    if not rows:
        return None
    if len(rows) > 1:
        raise Abort(f"{mc.label} has {len(rows)} collections named {title!r}: rename the extra one(s) (this tool "
                    "won't pick one)")
    cid = str(rows[0].get("Id") or "")
    if not MS_ID_RX.match(cid):
        raise RuntimeError(f"{mc.label} collection {title!r} has no usable id")
    mc.collection_ids.add(cid)
    # a BoxSet's members are its linked children, which the server lists only in a user's view (Jellyfin's
    # Folder.GetItemsInternal without a user lists plain Children: always none for a collection). The plain
    # query is the fallback when no user can be picked.
    try:
        uid = mc.user_id()
    except RuntimeError:
        uid = None
    rows = mc.user_items(uid, ParentId=cid) if uid else mc.items("/Items", ParentId=cid)
    members = {str(x.get("Id")) for x in rows if x.get("Id")}
    return {"rk": cid, "smart": False, "members": members}


def ms_ls_write(mc, journal, method, path, params, **extra):
    """one collection write, journaled before and after (attempt, then ok / error / unknown) -> (ok, answer).
    ok None: no clear answer"""
    if not any(method == m and rx.match(path) for m, rx in _MS_LS_WRITES):
        raise Abort(f"leaving-soon: refusing {method} {path} (not a collection membership write)")
    why = mc.write_refusal(method, path, params, None)
    if why:
        raise Abort(f"leaving-soon: refusing {method} {path} on {mc.label}: {why}")
    journal.write(mc.kind, method, path, params, None, phase="attempt", **extra)
    try:
        ans = mc.write(method, path, params)
    except PlexUnsure as e:
        journal.write(mc.kind, method, path, params, None, phase="unknown", error=f"no answer: {redact(e)}", **extra)
        return None, None
    except RuntimeError as e:
        journal.write(mc.kind, method, path, params, None, phase="error", error=redact(e), **extra)
        return False, None
    journal.write(mc.kind, method, path, params, None, phase="ok", **extra)
    return True, ans


def _ls_undo_run_ms(model, args, conf, rows, kind):
    """leaving-soon --undo for a Jellyfin/Emby journal's rows: what was added is taken out (and held), what was taken
    out goes back in, where the collection still shows the run's result. A collection the run created stays."""
    mc = MediaServerClient(kind, model.c[kind])
    names = {r.get("instance_name") for r in rows if r.get("instance_name") in conf["libraries"] and
             ls_server(conf, r.get("instance_name")) == kind and not model.protected(r.get("instance_name"))}
    if names:
        ls_sections(mc, model, conf, sorted(names))          # each library is still one <kind>.sections lists
    st = read_ls_state(model)
    journal = Journal(state_path(model, "journals", f"leaving-soon-undo-{now():%Y%m%d-%H%M%S}.jsonl"))
    now_ts = time.time()
    done = gone = invalid = failed = changed = 0
    col = ms_find_collection(mc, conf["collection"]) if names else None
    touched = set()
    for r in reversed(rows):
        n = r.get("instance_name")
        rk = str((r.get("body") or {}).get("Ids") or "")
        m = re.match(r"^/Collections(?:/([^/?]+)/Items)?\Z", r.get("path") or "")
        if n not in names or (r.get("collection", conf["collection"]) != conf["collection"]):
            invalid += 1
            continue
        if not col:
            gone += 1
            continue
        if not m or not MS_ID_RX.match(rk) or (m.group(1) and m.group(1) != col["rk"]) or \
                (not m.group(1) and not r.get("ls_create")):
            invalid += 1
            continue
        inst = st["instances"].setdefault(n, {"entries": {}, "held": {}})
        e = inst["entries"].get(r["key"])
        if r["ls_op"] == "add":
            if rk not in col["members"]:
                changed += 1
                continue
            if args.apply:
                if not _ls_remove(mc, journal, col, rk, ls_op="remove", undo=True, instance_name=n, key=r["key"],
                                  title=r.get("title")):
                    failed += 1
                    continue
                col["members"].discard(rk)
                if e:
                    e.update(status="removed", left_at=int(now_ts), left_why="undo")
                inst["held"][r["key"]] = {"at": int(now_ts), "rules": leaving_soon_rules_hash(conf, n), "why": "undo"}
        else:
            if rk in col["members"]:
                changed += 1
                continue
            if args.apply:
                ok, col, _ = _ls_add(mc, journal, col, None, conf["collection"], rk,
                                     dict(ls_op="add", undo=True, instance_name=n, key=r["key"], title=r.get("title")))
                if not ok:
                    failed += 1
                    if ok is None and col is None:
                        break              # the collection may exist now: a second create would make another one
                    continue
                col["members"].add(rk)
                ent = _ts(r.get("entered")) or int(now_ts)
                inst["entries"][r["key"]] = dict(e or {}, title=r.get("title"), rk=rk, entered=ent,
                                                 deadline=int(ent + ls_grace_secs(conf)),
                                                 status="in", warned=False)
                ls_reentered(inst["entries"][r["key"]], conf, ent)
                inst["held"].pop(r["key"], None)
        touched.add(n)
        done += 1
        print(f"  {'' if args.apply else 'would '}{'take out' if r['ls_op'] == 'add' else 'put back'}: {r.get('title')}")
        undo_row(r.get("title"), "Leaving Soon collection", "in" if r["ls_op"] == "add" else "out",
                 "taken out (held out)" if r["ls_op"] == "add" else LS_PUT_BACK)
    if args.apply and touched:
        write_ls_state(model, {n: st["instances"][n] for n in touched}, now_ts)
    print(f"LEAVING SOON UNDO ({mc.label}): {done} {'undone' if args.apply else 'would be undone (add --apply)'}"
          + (f"; {changed} left alone (changed since)" if changed else "") + (f"; {gone} collection gone" if gone else "")
          + (f"; {invalid} journal row(s) ignored" if invalid else "") + (f"; {failed} FAILED" if failed else "")
          + ". A collection the run created stays; nothing is deleted.")
    if args.apply and os.path.exists(journal.path):
        print(f"journal: {journal.path}")
    return 1 if failed else 0


# ---------------------------------------------------------------- watch history (each user's played state)
def ms_watch_sources(model):
    """the Jellyfin/Emby servers watch-audit reads play data from (watch_history not false)"""
    return [k for k in ms_configured(model) if model.c[k].get("watch_history") is not False]


def ms_watch_stats(mc, days, now_ts=None):
    """{watch key: {"last", "plays", "transcodes"}} in watch-audit's hashed keys (tautulli_watch_stats' shape): items
    some user played whose last play is inside the window. A movie's plays are its play counts summed over users; a
    show's are its episodes' plays divided by the episodes played. transcodes stay 0 (the server's user data has no
    transcode record). Libraries: <kind>.sections, or every movie and TV library when none are listed."""
    now_ts = now_ts or time.time()
    if plex_sections_conf(mc.conf):
        secs, missing = ms_resolve_sections(mc, mc.conf)
        if missing:
            raise RuntimeError(ms_missing_msg(mc, missing))
    else:
        secs = ms_libraries(mc)
    cut = now_ts - float(days) * 86400
    out, eps = {}, collections.defaultdict(set)
    for sec in secs:
        for iid, r in ms_played(mc, sec).items():
            if not r["last"] or r["last"] < cut:
                continue
            k = _watch_key("movie", r["name"], r["year"]) if sec["type"] == "movie" else \
                _watch_key("show", r["series_name"])
            if k is None:
                continue
            s = out.setdefault(k, {"last": 0, "plays": 0, "transcodes": 0})
            s["last"] = max(s["last"], int(r["last"]))
            s["plays"] += r["plays"]
            if sec["type"] == "show":
                eps[k].add(iid)
    for k, e in eps.items():
        out[k]["plays"] = out[k]["plays"] // max(1, len(e))
    return out


def ms_watch_cache(model, kind, days, now_ts=None):
    """{"stats": ms_watch_stats, "since": the oldest play the server has (None: no play)}, cached 6 h like Tautulli's
    (hashed keys and numbers only: no titles, no users)"""
    now_ts = now_ts or time.time()
    p = state_path(model, f"{kind}-watch-stats.json")
    c = read_json_quiet(p)
    if isinstance(c, dict) and c.get("kv") == WATCH_KEY_VERSION and isinstance(c.get("at"), (int, float)) and \
            c.get("days") == days and 0 <= now_ts - c["at"] < WATCH_TTL and isinstance(c.get("stats"), dict):
        return c
    mc = MediaServerClient(kind, model.c[kind])
    stats = ms_watch_stats(mc, days, now_ts)
    c = {"at": now_ts, "kv": WATCH_KEY_VERSION, "days": days, "stats": stats,
         "since": min(mc.oldest_play.values(), default=None)}
    write_json_atomic(p, c)
    return c


def ms_watch_stats_cached(model, kind, days, now_ts=None):
    return ms_watch_cache(model, kind, days, now_ts)["stats"]


def all_history_since(model, days, now_ts, unread=()):
    """when watch-audit's play history starts, over every source it reads -> (epoch, history_too_young's first words),
    or (None, "") with no source. The youngest one counts: before it, that server's plays aren't known. A source that
    holds no play at all tells nothing (nobody uses it), unless none holds one; one that wasn't read: now"""
    if unread:
        return now_ts, f"the known watch history ({unread[0][0]} wasn't read) starts"
    got = []
    if model.c.get("tautulli"):
        got.append((watch_history_since(model, now_ts), "Tautulli's watch history starts"))
    for k in ms_watch_sources(model):
        got.append((ms_watch_cache(model, k, days, now_ts).get("since"), f"the oldest play {MS_LABEL[k]} has is from"))
    known = [x for x in got if x[0] and x[0] < now_ts]
    return max(known) if known else (now_ts, "the watch history (no play in it yet) starts") if got else (None, "")


def all_watch_stats(model, days, now_ts=None, errors=None):
    """watch-audit's stats from every source in the config: Tautulli (Plex) and each Jellyfin/Emby (their own play
    data). Merged per key: the latest play, plays and transcodes added up. errors (a list): a source that can't be
    read is added there as (name, why) and left out, the others still count; with none of them read, or without
    errors, a failure raises RuntimeError."""
    parts = []
    srcs = ([("Tautulli", lambda: watch_stats(model, days, now_ts))] if model.c.get("tautulli") else []) + \
        [(MS_LABEL[k], lambda k=k: ms_watch_stats_cached(model, k, days, now_ts)) for k in ms_watch_sources(model)]
    for name, fn in srcs:
        try:
            parts.append(fn())
        except (RuntimeError, Abort) as e:
            if errors is None:
                raise
            errors.append((name, str(e)))
    if srcs and not parts:
        raise RuntimeError("no play source could be read: " + "; ".join(f"{n}: {w}" for n, w in errors or []))
    if len(parts) == 1:
        return parts[0]
    out = {}
    for p in parts:
        for k, v in p.items():
            s = out.setdefault(k, {"last": 0, "plays": 0, "transcodes": 0})
            s["last"] = max(s["last"], int(v.get("last") or 0))
            s["plays"] += int(v.get("plays") or 0)
            s["transcodes"] += int(v.get("transcodes") or 0)
            if v.get("tr"):
                s["tr"] = v["tr"]                          # Tautulli's only: the others record no transcodes
    return out


# ---------------------------------------------------------------- media-check (read-only)
def cmd_media_check(model, args):
    """read-only, like plex-check: arr files Jellyfin/Emby don't have, stale paths after renames, duplicates,
    unmatched items and items whose watched state was lost"""
    banner(model, "media-check")
    kinds = ms_pick(model, args)
    if not kinds:
        print('no "jellyfin" or "emby" block in the config: nothing to check (see config/examples/media-servers.json)')
        return 0
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    was = last_report(model, MS_CHECK_REPORT).get("servers")
    out = {"at": now().isoformat(timespec="seconds"), "servers": {}}
    found, errors = {}, 0
    for kind in kinds:
        conf = model.c[kind]
        wpath = state_path(model, f"{kind}-watched.json")
        prev = (read_json_quiet(wpath) or {}).get("watched") or []
        old = was.get(kind) if isinstance(was, dict) and isinstance(was.get(kind), dict) else None
        if old and old.get("error"):        # it failed last time: what the last good check found
            old = old["last"] if isinstance(old.get("last"), dict) else None
        try:
            mc = MediaServerClient(kind, conf)
            rep, watched = plex_check(model, clients, mc, conf, prev, old=old,
                                      down=libs_not_read(model))
        except RuntimeError as e:
            errors += 1
            out["servers"][kind] = {"label": MS_LABEL[kind], "error": redact(str(e))[:300]}
            if old:
                out["servers"][kind]["last"] = old
            print(f"\n{MS_LABEL[kind]}: NOT READ ({redact(e)})")
            continue
        rep["label"] = mc.label
        rep["shared_ids"] = list(getattr(mc, "shared_ids", None) or [])
        rep["counts"]["shared_ids"] = len(rep["shared_ids"])
        rep["watch_read"] = bool(mc.played_ok and conf.get("watch_history") is not False)
        if rep["watch_read"]:
            write_json_atomic(wpath, {"at": rep["at"], "watched": watched})   # ids only: no titles, no history
        out["servers"][kind] = rep
        print(f"\n===== {mc.label}")
        for n, v in rep["instances"].items():
            print(f"  {n:30} " + ("not read: as the last check found it: " if v.get("not_read") else "")
                  + f"{v['files']} file(s), {v['missing']} not in {mc.label}"
                  + ("" if v["in_plex_roots"] else f" (no {mc.label} library covers its root folders: check "
                                                    f"{kind}.path_map)"))
        for k, what in (("missing", f"in an app, not in {mc.label}"),
                        ("stale", f"in {mc.label}, no longer in any app (old path?)"),
                        ("unmanaged", f"plays in {mc.label}, on the disk, but no app manages it"),
                        ("duplicates", "movie with several versions"), ("unmatched", f"unmatched in {mc.label}"),
                        ("watched_lost", "watched before, unwatched now")):
            if rep.get(k):
                print(f"\n{what}: {rep['counts'][k]}")
                for r in rep[k][:15]:
                    yr = f" ({r['year']})" if r.get("year") and f"({r['year']})" not in str(r.get("title")) else ""
                    print(f"  {r.get('title')}{' ' + r['episode'] if r.get('episode') else ''}"
                          f"{yr}  {r.get('path') or (unmanaged_words(r) if k == 'unmanaged' else '')}")
        if rep["shared_ids"]:
            print(f"\nsharing one provider id (dates and Leaving Soon skip them as ambiguous; fix the match in "
                  f"{mc.label}): {len(rep['shared_ids'])}")
            for r in rep["shared_ids"][:15]:
                print(f"  {r['section']}: {r['id']}: {'; '.join(r['titles'])}")
        for k, v in rep["counts"].items():
            if v:
                found[f"{kind} {k.replace('_', ' ')}"] = v
    write_json_atomic(state_path(model, MS_CHECK_REPORT), out)
    read = [r for r in out["servers"].values() if not r.get("error")]
    unread = sorted({n for r in read for n in r.get("not_read") or []})
    nothing = nothing_found_words(read, " or ".join(r.get("label") or "" for r in read)) if read else ""
    if errors and nothing == "clean" or not read:
        nothing = "nothing found in what it read" if read else "nothing checked"
    print("\nMEDIA CHECK: " + (", ".join(f"{k} {v}" for k, v in found.items()) if found else nothing)
          + not_read_words(unread, [n for r in read for n in unread if n in r["instances"]])
          + (f"; {errors} server(s) not read" if errors else ""))
    return 1 if found or errors else 0


# ---------------------------------------------------------------- media-snapshot / media-addedat (DateCreated)
def ms_files(kind):
    """the state files of one server's date-added fix"""
    return {"snapshot": f"{kind}-addedat.json", "state": f"{kind}-addedat-state.json",
            "report": f"{kind}-addedat-report.json", "lock": f"{kind}-addedat.lock"}


def ms_conf_or_none(model, kind):
    conf = model.c.get(kind)
    if not plex_sections_conf(conf):
        print(f"{kind}.sections lists no library: tick the {MS_LABEL[kind]} libraries it may change on "
              f"{MS_LABEL[kind]}'s card (Settings → Integrations), or list them under {kind}.sections in the config "
              "file; nothing was read or saved")
        return None
    return conf


def cmd_media_snapshot(model, args):
    """read-only: every listed Jellyfin/Emby library's movies and episodes with their DateCreated, by provider id"""
    banner(model, "media-snapshot")
    kinds = ms_pick(model, args)
    if not kinds:
        print('no "jellyfin" or "emby" block in the config: nothing to do')
        return 0
    rc = 0
    for kind in kinds:
        conf = ms_conf_or_none(model, kind)
        if not conf:
            continue
        f = ms_files(kind)
        try:
            mc = MediaServerClient(kind, conf)
            snap, secs = plex_snapshot(mc, conf, read_addedat_snapshot(model, name=f["snapshot"]))
        except (RuntimeError, Abort) as e:          # one server's failure never stops the other's snapshot
            print(f"{MS_LABEL[kind].upper()} SNAPSHOT: stopped, {MS_LABEL[kind]} could not be read ({redact(e)}); "
                  "the last snapshot is kept")
            rc = 1
            continue
        read_addedat_snapshot(model, move_corrupt=True, log=lambda *a: None, name=f["snapshot"])
        write_json_atomic(state_path(model, f["snapshot"]), snap)
        for k, s in snap["sections"].items():
            print(f"  {str(s.get('title')):30} {str(s.get('type')):5} {s['seen']} item(s) now, {len(s['items'])} "
                  "remembered" + ("" if any(x["key"] == k for x in secs) else f" (no longer in {kind}.sections)"))
        print(f"{mc.label.upper()} SNAPSHOT: {sum(s['seen'] for s in snap['sections'].values())} item(s) in "
              f"{len(snap['sections'])} library(ies)")
    print(f"MEDIA SNAPSHOT: {'done' if not rc else 'a server could not be read'}")
    return rc


class MSReadBackChanged(Abort):
    """a date fix's read back shows another field changed: the run stops, nothing more is written"""


def ms_set_date(mc, journal, row, value, phase_note="", before=None):
    """one DateCreated edit: the item's full DTO with only DateCreated changed, journaled before and after, then read
    back -> (ok, the date before). ok None: no clear answer, or a read-back that failed after the write went out
    ("unknown"): undo covers it.
    value: epoch seconds, or (undo) the exact DateCreated string journaled before the edit. The read back compares
    every field the body carried (bar the volatile ones): any other change is journaled and stops the run
    (MSReadBackChanged)."""
    iid = str(row["rk"])
    cur, dto = before or mc.date_created(iid)
    path = f"/Items/{iid}"
    if isinstance(value, str):
        if not MS_DATE_RX.match(value) or not _ms_ts(value):
            raise Abort(f"{mc.label}: {value!r} is not a server date")
        body = {"DateCreated": value}
    else:
        body = {"DateCreated": ms_iso(value)}
    want = _ms_ts(body["DateCreated"])
    newdto = dict(dto, DateCreated=body["DateCreated"])
    why = mc.write_refusal("POST", path, None, newdto)
    if why:
        raise Abort(f"{mc.label}: refusing the date fix for {row.get('title') or iid}: {why}")
    old = {"DateCreated": cur, "DateCreatedRaw": dto.get("DateCreated") if isinstance(dto.get("DateCreated"), str)
           else None}
    extra = {"title": row.get("title"), "key": row.get("key"), "upgraded": row.get("upgraded"), "note": phase_note,
             "section": row.get("section")}
    journal.write(mc.kind, "POST", path, body, old, phase="attempt", **extra)
    try:
        mc.write("POST", path, None, newdto)
    except PlexUnsure as e:
        journal.write(mc.kind, "POST", path, body, old, phase="unknown", error=f"no answer: {redact(e)}", **extra)
        return None, cur
    except RuntimeError as e:
        journal.write(mc.kind, "POST", path, body, old, phase="error", error=redact(e), **extra)
        return False, cur
    try:
        after, adto = mc.date_created(iid)
    except RuntimeError as e:
        journal.write(mc.kind, "POST", path, body, old, phase="unknown", error=f"read back failed: {redact(e)}",
                      **extra)
        return None, cur
    changed = sorted(k for k in newdto if k not in MS_VOLATILE_FIELDS and adto.get(k) != newdto.get(k))
    if changed:
        journal.write(mc.kind, "POST", path, body, old, phase="error",
                      error=f"read back: {', '.join(changed[:6])} changed", **extra)
        raise MSReadBackChanged(f"{mc.label}: {row.get('title') or iid}: read back: {', '.join(changed[:6])} changed "
                                "besides the date added; stopped, nothing more is written (see the journal; undo "
                                "puts the date back)")
    ok = after == want
    journal.write(mc.kind, "POST", path, body, old, phase="ok" if ok else "error",
                  error=None if ok else f"read back DateCreated={after}", **extra)
    return ok, cur


def cmd_media_addedat(model, args):
    """put upgraded titles back where they were in Jellyfin's/Emby's Recently Added (dry run without --apply)"""
    banner(model, "media-addedat")
    if args.undo:
        return undo_page(args, lambda: ms_addedat_undo(model, args))
    kinds = ms_pick(model, args)
    if not kinds:
        print('no "jellyfin" or "emby" block in the config: nothing to do')
        return 0
    rc = 0
    for kind in kinds:
        conf = ms_conf_or_none(model, kind)
        if not conf:
            continue
        try:
            rc = max(rc, _ms_addedat_one(model, args, kind, conf))
        except MSReadBackChanged:
            raise                                   # a read back showed another field changed: the whole run stops
        except Abort as e:                          # this server stops; the other one still runs
            print(f"{MS_LABEL[kind].upper()} ADDEDAT: stopped: {redact(e)}")
            rc = max(rc, 1)
    return rc


def _ms_addedat_one(model, args, kind, conf):
    f = ms_files(kind)
    mc = MediaServerClient(kind, conf)
    st = read_addedat_state(model, name=f["state"])
    now_ts = time.time()
    days = float(args.days)
    last_ok = _ts(st.get("last_ok"))
    if args.apply and last_ok and now_ts - last_ok > days * 86400:
        days = min(ADDEDAT_MAX_DAYS, (now_ts - last_ok) / 86400 + 0.25)
        print(f"  {mc.label}: the last good run was {_day(last_ok)}: looking back {days:.1f} day(s)")
    if not args.apply:
        return _ms_addedat_run(model, args, kind, conf, mc, st, now_ts, days)
    with _run_lock(state_path(model, f["lock"])) as mine:
        if not mine:
            print(f"{mc.label.upper()} ADDEDAT: another media-addedat --apply or --undo is running; nothing "
                  "changed")
            return 1
        return _ms_addedat_run(model, args, kind, conf, mc, read_addedat_state(model, name=f["state"]),
                               now_ts, days)


def _ms_when(old, new):
    """old -> new, with the time of day when both fall on the same day (a same-day move is still a change)"""
    if _day(old) == _day(new):
        fmt = lambda t: time.strftime("%H:%M", time.localtime(t))      # noqa: E731
        return f"{_day(old)} {fmt(old)} -> {fmt(new)}"
    return f"{_day(old)} -> {_day(new)}"


def _ms_addedat_run(model, args, kind, conf, mc, st, now_ts, days):
    f = ms_files(kind)
    tag = f"{mc.label.upper()} ADDEDAT"
    clients = connect(model, args.only)
    try:
        rows, skipped, secs = plex_addedat_plan(model, clients, mc, conf,
                                                read_addedat_snapshot(model, name=f["snapshot"]), days,
                                                now_ts=now_ts, undone=st["undone"], only=args.only)
    except RuntimeError as e:
        print(f"{tag}: stopped, nothing changed: {redact(e)}")
        write_addedat_report(model, args, now_ts, days, [], [], {}, error=f"stopped, nothing changed: {e}",
                             name=f["report"])
        return 1
    for title, what, k in mc.no_ids.values():               # never matched: provider ids only, never a title
        if k:
            skipped[f"{what} in {mc.label} library {title} (never matched; fix them in {mc.label})"] += k
    if mc.label != "Plex":                                  # the planner is shared with plex-addedat: its words say Plex
        relabeled = collections.Counter()
        for why, k in skipped.items():
            relabeled[why.replace("Plex", mc.label).replace("plex-addedat", "media-addedat")] += k
        skipped = relabeled
    late = [r for r in rows if r["new"] > now_ts]           # never later than now (and never later than the server)
    rows = [r for r in rows if r["new"] <= now_ts]
    skipped["the original date is later than now"] += len(late)
    unread = sum(skipped[k] for k in ADDEDAT_READ_ERRORS)
    print(f"  {mc.label} libraries: " + ", ".join(f"{s['title']} <- {', '.join(s['instances']) or 'none'}"
                                                 for s in secs))
    print(f"\n{len(rows)} item(s) upgraded in the last {days:g} day(s) to put back in {mc.label}"
          + ("" if args.apply else " (dry run: add --apply)"))
    for r in rows[:args.show or len(rows)]:
        print(f"  {str(r['section_title'])[:14]:14} {r['title'][:52]:52} upgraded {_day(r['upgraded'])}  "
              f"{_ms_when(r['old'], r['new'])}  ({r['source']})")
    if args.show and len(rows) > args.show:
        print(f"  ... and {len(rows) - args.show} more")
    for why, k in sorted(skipped.items()):
        if k:
            print(f"  skipped {k}: {why}")
    if not args.apply:
        print(f"{tag}: {len(rows)} to put back (dry run)" + (f"; {unread} could not be read" if unread else ""))
        write_addedat_report(model, args, now_ts, days, secs, rows, skipped, name=f["report"])
        return 1 if unread else 0
    journal = Journal(state_path(model, "journals", f"{kind}-addedat-{now():%Y%m%d-%H%M%S}.jsonl"))
    done = failed = 0
    results = {}
    for r in rows:
        k = (r["section"], r["rk"])
        try:
            cur, dto = mc.date_created(r["rk"])
        except RuntimeError as e:
            failed += 1
            results[k] = f"FAILED ({mc.label} could not be read)"
            print(f"  FAILED: {r['title']}: {redact(e)}")
            continue
        if not cur or r["new"] >= cur:
            results[k] = "left alone (changed since the plan)"
            continue
        try:
            ok, _ = ms_set_date(mc, journal, r, r["new"], before=(cur, dto))
        except MSReadBackChanged:
            results[k] = "FAILED (read back: another field changed; run stopped)"
            write_addedat_report(model, args, now_ts, days, secs, rows, skipped, results, journal.path,
                                 name=f["report"])
            print(f"journal: {journal.path}  (undo: media-addedat --undo {journal.path} --apply)")
            raise
        done += bool(ok)
        failed += not ok
        results[k] = "put back" if ok else f"{fail_words(ok)} (see the journal)"
        if not ok:
            print(f"  {fail_words(ok)}: {r['title']} (see the journal)")
    jpath = journal.path if os.path.exists(journal.path) else None
    if jpath:
        print(f"journal: {journal.path}  (undo: media-addedat --undo {journal.path} --apply)")
    write_addedat_report(model, args, now_ts, days, secs, rows, skipped, results, jpath, name=f["report"])
    if not failed and not unread and not args.only:
        st["last_ok"] = int(now_ts)
        write_addedat_state(model, st, now_ts, name=f["state"])
    print(f"{tag}: {done} put back" + (f", {failed} FAILED" if failed else "")
          + (f"; {unread} could not be read (looked at again next run)" if unread else ""))
    return 1 if failed or unread else 0


def ms_addedat_undo(model, args):
    """restore what a media-addedat journal changed, where the server still holds the value it set; only items in a
    library <kind>.sections lists. Restored items are held until they are upgraded again."""
    rows = undo_journal(args.undo)
    kinds = sorted({r.get("instance") for r in rows if isinstance(r, dict) and r.get("instance") in MS_KINDS})
    if not kinds:
        print("MEDIA ADDEDAT UNDO: no Jellyfin or Emby date edit in that journal")
        return 0
    rc = 0
    for kind in kinds:
        if not isinstance(model.c.get(kind), dict):
            print(f"MEDIA ADDEDAT UNDO: the journal has {MS_LABEL[kind]} rows but the config has no {kind} block")
            rc = max(rc, 1)
            continue
        latest = {}
        for r in rows:
            if isinstance(r, dict) and r.get("instance") == kind and isinstance(r.get("old"), dict) and \
                    isinstance(r.get("body"), dict) and not r.get("note"):
                latest[r.get("path")] = r
        krows = [r for r in latest.values() if r.get("phase") != "error" or
                 str(r.get("error") or "").startswith("read back")]
        try:
            mc = MediaServerClient(kind, model.c[kind])
            secs, _ = ms_resolve_sections(mc, model.c[kind])
            allowed = {rk for s in secs for hits in ms_section_items(mc, s).values() for rk, _ in hits}
        except (RuntimeError, Abort) as e:          # this server is left; the other one is still undone
            print(f"MEDIA ADDEDAT UNDO: {MS_LABEL[kind]} could not be read: {redact(e)}; its rows are left")
            rc = max(rc, 1)
            continue
        f = ms_files(kind)
        if not args.apply:
            rc = max(rc, _ms_undo_run(model, args, mc, krows, allowed, read_addedat_state(model, name=f["state"])))
            continue
        with _run_lock(state_path(model, f["lock"])) as mine:
            if not mine:
                print(f"{mc.label.upper()} ADDEDAT: another media-addedat --apply or --undo is running; nothing changed")
                rc = max(rc, 1)
                continue
            rc = max(rc, _ms_undo_run(model, args, mc, krows, allowed, read_addedat_state(model, name=f["state"])))
    return rc


def _ms_undo_run(model, args, mc, rows, allowed, st):
    f = ms_files(mc.kind)
    journal = Journal(state_path(model, "journals", f"{mc.kind}-addedat-undo-{now():%Y%m%d-%H%M%S}.jsonl"))
    k = changed = gone = failed = invalid = 0
    done = set()
    try:
        for r in reversed(rows):
            ok = _ms_undo_one(mc, journal, r, allowed, done, args.apply)
            if ok == "invalid":
                invalid += 1
            elif ok == "gone":
                gone += 1
            elif ok == "changed":
                changed += 1
            elif ok is True:
                k += 1
                undo_row(r.get("title"), f"{mc.label} date added", _day(_ms_ts((r.get("body") or {}).get("DateCreated"))),
                         _day(_sane((r.get("old") or {}).get("DateCreated"))))
                if args.apply:
                    st["undone"][str(r["path"]).rsplit("/", 1)[-1]] = _ts(r.get("upgraded")) or int(time.time())
            elif ok is False:
                failed += 1
    finally:
        if args.apply and k:
            write_addedat_state(model, st, name=f["state"])
    print(f"{mc.label}: {k} item(s) {'restored' if args.apply else 'would be restored (add --apply)'}"
          + (f"; {changed} left alone (changed since)" if changed else "")
          + (f"; {gone} no longer in {mc.label}" if gone else "") + (f"; {failed} FAILED" if failed else "")
          + (f"; {invalid} journal row(s) ignored (not a listed library, or not a media-addedat edit)"
             if invalid else ""))
    if args.apply and os.path.exists(journal.path):
        print(f"journal: {journal.path}")
    return 1 if failed else 0


def _ms_undo_one(mc, journal, r, allowed, done, apply):
    """-> True (restored, or would be), False (failed), "invalid", "gone", "changed" or None (a repeat)"""
    m = re.match(r"^/Items/([^/?]+)\Z", r.get("path") or "")
    iid = m.group(1) if m else ""
    val = _ms_ts((r.get("body") or {}).get("DateCreated"))
    old = _sane((r.get("old") or {}).get("DateCreated"))
    if not m or not MS_ID_RX.match(iid) or iid not in allowed or not val or not old:
        return "invalid"
    raw = (r.get("old") or {}).get("DateCreatedRaw")
    if isinstance(raw, str) and _ms_ts(raw) == old:
        old = raw                       # written back exactly as it was (fractional seconds included)
    if iid in done:
        return None
    done.add(iid)
    try:
        cur, dto = mc.date_created(iid)
    except RuntimeError as e:
        if "HTTP 404" in str(e):
            return "gone"
        print(f"  FAILED: {r.get('title') or iid}: {redact(e)}")
        return False
    if cur != val:
        return "changed"
    if not apply:
        return True
    row = {"rk": iid, "title": r.get("title"), "key": r.get("key"), "upgraded": r.get("upgraded"),
           "section": r.get("section")}
    ok, _ = ms_set_date(mc, journal, row, old, "undo", before=(cur, dto))
    if not ok:
        print(f"  {fail_words(ok)}: {r.get('title') or iid} (see the journal)")
    return bool(ok)


# ms-refresh's one shape: Jellyfin's POST /Items/{itemId}/Refresh (ItemRefreshController: metadataRefreshMode,
# imageRefreshMode, replaceAllMetadata, replaceAllImages; regenerateTrickplay left at its default, false) and Emby's
# POST /Items/{Id}/Refresh (Recursive, MetadataRefreshMode, ImageRefreshMode, ReplaceAllMetadata, ReplaceAllImages).
# "Default" re-reads what is missing or changed; nothing is replaced. Both checked on a real server
# (Jellyfin 12.4, Emby 4.10).
MS_REFRESH_PARAMS = {
    "jellyfin": {"metadataRefreshMode": "Default", "imageRefreshMode": "Default", "replaceAllMetadata": "false",
                 "replaceAllImages": "false"},
    "emby": {"Recursive": "true", "MetadataRefreshMode": "Default", "ImageRefreshMode": "Default",
             "ReplaceAllMetadata": "false", "ReplaceAllImages": "false"},
}


def ms_refresh_one(model, kind, iid, jpath):
    """Refresh one Jellyfin/Emby item (the page's "Refresh in Jellyfin/Emby"), only in a library <kind>.sections
    lists (the item's ancestors are read to tell). Journaled attempt -> ok / error / unknown. Undo: none, it only
    rescans."""
    if not isinstance(model.c.get(kind), dict):
        die(f'no "{kind}" block in the config')
    conf = ms_conf_or_none(model, kind)
    if not conf:
        die(f"{kind}.sections lists no library")
    mc = MediaServerClient(kind, conf)
    try:
        secs, _ = ms_resolve_sections(mc, conf)
        # both name the library among an item's parents only for a user (without one: its folder on disk), and an API
        # key has none of its own (Emby 4.10 and Jellyfin 12.4)
        anc = mc.get(f"/Items/{iid}/Ancestors", **{"userId" if kind == "jellyfin" else "UserId": mc.user_id()})
        d = mc.get("/Items", Ids=iid, Recursive="true", Fields="ParentId")
    except (RuntimeError, Abort) as e:
        die(redact(e)[:200])
    anc = anc.get("Items") if isinstance(anc, dict) else anc
    ids = {str(a.get("Id")) for a in anc or [] if isinstance(a, dict) and a.get("Id")}
    if not ids & {str(s["key"]) for s in secs}:
        die(f"that {mc.label} item is not in a library {kind}.sections lists")
    rows = d.get("Items") if isinstance(d, dict) else d
    it = next((x for x in rows or [] if isinstance(x, dict) and str(x.get("Id")) == iid), {})
    title = str(it.get("SeriesName") or it.get("Name") or f"#{iid}")
    if it.get("Type") == "Episode":
        title += f" S{_int0(it.get('ParentIndexNumber')):02d}E{_int0(it.get('IndexNumber')):02d}"
    j = _ActJournal(jpath, f"{mc.label} refresh: {title[:150]}")
    path, params = f"/Items/{iid}/Refresh", dict(MS_REFRESH_PARAMS[kind])
    mc.refresh_id = iid
    j.write(kind, "POST", path, None, phase="attempt")
    try:
        mc.write("POST", path, params)
    except PlexUnsure as e:
        j.write(kind, "POST", path, None, phase="unknown", error=redact(e)[:200])
        die(f"{mc.label} gave no answer ({redact(e)[:120]}); it may still refresh")
    except (RuntimeError, Abort) as e:
        j.write(kind, "POST", path, None, phase="error", error=redact(e)[:200])
        die(redact(e)[:200])
    j.write(kind, "POST", path, None, phase="ok")
    return f"{mc.label} is refreshing {title}"


def ms_fix_one(model, kind, iid, section, apply, jdir):
    """media-addedat for one item (the page's "Put the date back"): the same plan and rules, only this item's row.
    Without apply -> the row (the confirm page); with apply -> writes it and reads it back, journaled in a
    <kind>-addedat-*.jsonl journal (media-addedat --undo covers it)."""
    if not isinstance(model.c.get(kind), dict):
        die(f'no "{kind}" block in the config')
    conf = ms_conf_or_none(model, kind)
    if not conf:
        die(f"{kind}.sections lists no library")
    f = ms_files(kind)
    mc = MediaServerClient(kind, conf)
    rep = read_json_quiet(state_path(model, f["report"])) or {}
    hit = next((r for r in rep.get("rows") or [] if isinstance(r, dict) and str(r.get("rk")) == iid and
                str(r.get("section_key")) == section), None)
    now_ts = time.time()
    days = float(ADDEDAT_MAX_DAYS)
    if hit and _ts(hit.get("upgraded")):
        days = min(float(ADDEDAT_MAX_DAYS), max(1.0, (now_ts - hit["upgraded"]) / 86400 + 1))
    st = read_addedat_state(model, name=f["state"])
    clients = connect(model, None)
    rows, skipped, secs = plex_addedat_plan(model, clients, mc, conf,
                                            read_addedat_snapshot(model, log=lambda *a: None, name=f["snapshot"]),
                                            days, now_ts=now_ts, log=lambda *a: None, undone=st["undone"])
    row = next((r for r in rows if str(r["rk"]) == iid and str(r["section"]) == section and r["new"] <= now_ts), None)
    if row is None:
        why = "; ".join(f"{k} ({v})" for k, v in skipped.most_common(3) if v)
        die(f"media-addedat has nothing to put back for that {mc.label} item now" + (f" (skipped: {why})" if why else ""))
    if not apply:
        return {"title": row["title"], "section": row["section_title"], "instance": row["instance"],
                "upgraded": row["upgraded"], "old": row["old"], "new": row["new"], "source": row["source"],
                "server": mc.label}
    with _run_lock(state_path(model, f["lock"])) as mine:
        if not mine:
            die("media-addedat is running now; try again in a minute")
        cur, dto = mc.date_created(iid)
        if not cur or row["new"] >= cur:
            die(f"{mc.label}'s date changed since the check; nothing written (look again)")
        j = _ActJournal(os.path.join(jdir, f"{kind}-addedat-{now():%Y%m%d-%H%M%S}.jsonl"),
                        f"Put the date back ({mc.label}): {str(row['title'])[:150]}")
        ok, _ = ms_set_date(mc, j, row, row["new"], before=(cur, dto))
    if not ok:
        die(f"{row['title']}: not confirmed by {mc.label} (see the journal {os.path.basename(j.path)})")
    return (f"{row['title']}: date added put back to {_day(row['new'])} in {mc.label}; undo: media-addedat --undo "
            f"{j.path} --apply")


# ---------------------------------------------------------------- Apps: download clients at a glance (read-only)
def download_clients_status(model, clients):
    """each configured download client's connection, queue depth and free space, for the Apps page. Reads only,
    through the read-only client classes (and SABnzbd's API); an error is reported in the row, never raised."""
    rows, dcs = [], None
    qconfs = block_confs(model, "qbit")
    for cid in [x["name"] for x in qconfs] + [k for k in TORRENT_CLIENT_KINDS[1:] if model.c.get(k) is not None]:
        kind = id_kind(cid)
        row = {"kind": kind, "client": client_label(cid, len(qconfs) > 1), "ok": False}
        if kind == "qbit" and len(qconfs) > 1:
            row["server"] = cid                  # one row per qBittorrent: its card's row says which
        try:
            if kind == "qbit":
                if dcs is None:
                    dcs = {} if all(x.get("url") for x in qconfs) else arr_qb_clients(clients, ("qbit",))
                cl, why = qbit_client(model, dcs, cid)
            else:
                cl, why = dl_client(model, kind)
            if cl is None:
                row["why"] = str(why)[:150]
                rows.append(row)
                continue
            row["version"] = str(cl.get("app/version") or "")[:40]
            tr = qb_shape(cl.get("transfer/info"), dict, "transfer/info")
            ts = [t for t in qb_shape(cl.get("torrents/info"), list, "torrents/info") if isinstance(t, dict)]
            row["connection"] = str(tr.get("connection_status") or "")[:30] or None
            row["queue"] = len(ts)
            row["downloading"] = sum(1 for t in ts if (t.get("progress") or 0) < 1)
            row["stalled"] = sum(1 for t in ts if t.get("state") in QB_STALLED)
            if kind in ("transmission", "deluge") and hasattr(cl, "lint_settings"):
                try:
                    row["findings"] = torrent_client_lint(kind, cl.lint_settings())
                except (QbitError, PermissionError, RuntimeError, ValueError) as e:
                    row["lint_error"] = redact(str(e))[:150]
            if kind == "qbit":
                free = (qb_shape(cl.get("sync/maindata"), dict, "sync/maindata").get("server_state") or {}).get(
                    "free_space_on_disk")
                if isinstance(free, (int, float)) and not isinstance(free, bool):
                    row["free_gb"] = round(free / 1e9, 1)
            row["ok"] = True
        except (QbitError, PermissionError, RuntimeError, ValueError) as e:
            row["why"] = redact(str(e))[:150]
        rows.append(row)
    usenet = []
    for blk in USENET_BLOCKS:                    # one row per server (block_confs)
        confs = block_confs(model, blk)
        for conf in confs:
            if blk == "nzbget" and not conf.get("url"):
                continue
            label = server_label(blk, conf, len(confs) > 1)

            def read(blk=blk, conf=conf):
                if blk == "sab":
                    return sab_snapshot(SideClient("SABnzbd", conf, query="apikey"), 1)
                return nzbget_snapshot(_dl_reader("nzbget", conf), 1)
            usenet.append((blk, label, read, conf["name"]))
    for kind, label, read, sname in usenet:
        row = {"kind": kind, "client": label, "ok": False, "server": sname}
        try:
            s = read()
        except (RuntimeError, PermissionError, ValueError) as e:
            s = {"ok": False, "why": str(e)}
        if not s.get("ok"):
            row["why"] = redact(str(s.get("why") or "not read"))[:150]
            rows.append(row)
            continue
        q = s.get("queue") if isinstance(s.get("queue"), dict) else {}
        paused = q.get("paused") in (True, "True", "true", 1)
        slots = [x for x in q.get("slots") or [] if isinstance(x, dict)]
        row.update(ok=True, version=str(s.get("version") or "")[:40],
                   connection="paused" if paused else (str(q.get("status") or "").lower()[:30] or "ok"),
                   queue=len(slots), downloading=sum(1 for x in slots if x.get("status") not in ("Paused",)),
                   post_processing=sum(1 for h in s.get("history") or [] if isinstance(h, dict) and
                                       h.get("status") in SAB_BUSY))
        try:
            row["free_gb"] = round(float(q.get("diskspace1")), 1) if q.get("diskspace1") is not None else None
        except (TypeError, ValueError):
            row["free_gb"] = None
        rows.append(row)
    return rows


