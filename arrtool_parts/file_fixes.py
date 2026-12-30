# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= file scoring: audit / rename / repair
CODEC_X264 = re.compile(r"^(x264|h\.?264|avc1?)\Z", re.I)
CODEC_X265 = re.compile(r"^(x265|h\.?265|hevc)\Z", re.I)


def _tier_rank_maps(model):
    """({name: (tier, rank)} for Kira, matched case-sensitively; {lowercased name: (tier, rank)} for the rest), the
    best rank per name. Built once per tier data (an audit asks hundreds of thousands of times); apply_moves and
    tier_def make new lists rather than change these in place, so the dict's identity is the key."""
    tiers = model.d["x265_tiers"]
    c = getattr(model, "_tier_rank_cache", None)
    if c is None or c[0] is not tiers:
        exact, folded = {}, {}
        for k, t in tiers.items():
            for n in t["names"]:
                m, key = (exact, n) if n == "Kira" else (folded, n.lower())
                if key not in m or t["rank"] > m[key][1]:
                    m[key] = (k, t["rank"])
        c = (tiers, exact, folded)
        model._tier_rank_cache = c
    return c[1], c[2]


def tier_rank_name(model, key):
    """a rank key as people read it: its format's name without the group list ("taoe" -> "x265 Tier 5"), never the
    internal key (round 26, D9); the key itself for a rank the data doesn't name"""
    t = (model.d.get("x265_tiers") or {}).get(key) if isinstance(getattr(model, "d", None), dict) else None
    cf = str(t.get("cf") or "") if isinstance(t, dict) else ""
    return re.sub(r"\s*\(.*\)\Z", "", cf) or str(key)


def tier_rank_of_group(model, g):
    """best x265 tier rank whose name list holds this stored group (exact, case-insensitive; Kira case-sensitive)"""
    g = (g or "").strip()
    exact, folded = _tier_rank_maps(model)
    a, b = exact.get(g), folded.get(g.lower())
    if a and b:                                  # equal ranks: the tier listed first, as the old scan did
        order = list(model.d["x265_tiers"])
        return a if a[1] > b[1] or (a[1] == b[1] and order.index(a[0]) < order.index(b[0])) else b
    return a or b


def file_codec(f):
    v = ((f.get("mediaInfo") or {}).get("videoCodec") or "").strip()
    return "x265" if CODEC_X265.match(v) else "x264" if CODEC_X264.match(v) else (v or "?")


def library_facts(app, items):
    """{"titles", "files", "size"} of one library from its own list (/movie or /series), so no request of its own; and
    for Radarr "x265": the share of its files in percent, left out when the list names the codec of under 9 in 10 of
    them. Sonarr's list has no codec"""
    items = [it for it in items or [] if isinstance(it, dict)]
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0  # noqa: E731
    if app != "radarr":
        st = [it["statistics"] for it in items if isinstance(it.get("statistics"), dict)]
        return {"titles": len(items), "files": int(sum(num(s.get("episodeFileCount")) for s in st)),
                "size": int(sum(num(s.get("sizeOnDisk")) for s in st))}
    files = [(it, it["movieFile"] if isinstance(it.get("movieFile"), dict) else {}) for it in items
             if it.get("hasFile") or it.get("movieFile")]
    out = {"titles": len(items), "files": len(files),
           "size": int(sum(num(f.get("size")) or num(it.get("sizeOnDisk")) for it, f in files))}
    codecs = [c for c in (file_codec(f) for _it, f in files) if c != "?"]
    if files and len(codecs) * 10 >= len(files) * 9:
        out["x265"] = round(100 * codecs.count("x265") / len(codecs))
    return out


class RankFormats(set):
    """the names of a library's x265 rank formats; .groups: the groups those ranks name, lower case"""
    groups = None                     # a plain set of names: not known, so every ranked group counts


def rank_formats(b, R):
    """RankFormats of the library that Builder b built R for. Its own ladder can name fewer groups than the full list"""
    out = RankFormats(R["tier_cf"].values())
    out.groups = {g.lower() for t in b.ladder() for g in b.tier_names_of(t)} if out else set()
    return out


def file_misscored(model, tier_names, f):
    """(bad, tier, x264_formats): an x265 file from a ranked encoder (by stored group) that matches no x265 tier
    format, or matches x264 formats. Matching none is right, so only the x264 formats count, when the library has no x265
    ranks (tier_names empty: Language guards only, anime, 4K, Read only) or none of its ranks names the group
    (rank_formats)"""
    if file_codec(f) != "x265":
        return False, None, set()
    tr = tier_rank_of_group(model, f.get("releaseGroup"))
    if not tr or tr[0] in ("fallback",):
        return False, tr, set()
    got = {c["name"] for c in (f.get("customFormats") or [])}
    x264hit = {g for g in got if g.startswith(("x264 Tier", "Large x264", "x264 Bluray", "x264 kept"))}
    if not x264hit and not group_ranked_for_source(model, f.get("releaseGroup"), file_source(f)):
        # 1.0.5: the group is ranked only for other sources (Sartre: Blu-ray and WEB, not a DVD upscale): no rank is
        # meant to match, so the file scores as it should and isn't mis-scored
        return False, tr, set()
    groups = getattr(tier_names, "groups", None)
    named = bool(tier_names) and (groups is None or (f.get("releaseGroup") or "").strip().lower() in groups)
    return bool(x264hit or (named and not got & tier_names)), tr, x264hit


# a file's quality source (Radarr and Sonarr words) -> the tiers' "source" values it meets
FILE_SOURCE_TIER = {"bluray": "bluray", "blurayraw": "bluray", "webdl": "web", "webrip": "web", "web": "web"}


def file_source(f):
    """the file's quality source, lower case ("bluray", "webdl", "dvd", ...), or "" when the record doesn't say"""
    q = ((f or {}).get("quality") or {}).get("quality") or {}
    return str(q.get("source") or "").lower()


def group_ranked_for_source(model, g, src):
    """True when some x265 rank naming group g takes a file of this source (a rank with no source takes any). An
    unknown source, or a group no rank names, counts as True (the old check decides)"""
    g = (g or "").strip().lower()
    if not g or not src:
        return True
    srcs = [t.get("source") for t in (model.d.get("x265_tiers") or {}).values()
            if isinstance(t, dict) and g in {str(x).lower() for x in t.get("names") or []}]
    if not srcs:
        return True
    return any(s is None or FILE_SOURCE_TIER.get(src) == s for s in srcs)


def scored_movie_files(cli, movie_ids, chunk=200):
    """{file id: scored file} for these movies: /moviefile with repeated movieId, 200 movies a call (Radarr scores a
    file only there and in /moviefile/<id>, never in the /movie list)"""
    out, ids = {}, list(dict.fromkeys(movie_ids))
    for i in range(0, len(ids), chunk):
        for f in cli.get("/moviefile?" + "&".join(f"movieId={x}" for x in ids[i:i + chunk])) or []:
            if f.get("id") is not None:
                out[f["id"]] = f
    return out


def misscored_files(model, name, cli, app, items=None, collect=None, profiles=None, episode_files=None, remux=None,
                    file_lists=None):
    """x265 files from a ranked encoder (by stored group) that match no x265 tier format, or match x264 formats.
    collect: a list that gets a slim record of EVERY file seen (the what-if snapshot; no extra API calls).
    episode_files: a dict that gets {seriesId: [files]} as they are read (Sonarr), so queue_review can reuse them.
    remux: a list that gets the files held as Remux that are encodes (remux_row), judged from the same reads: each
    /episodefile as it is read, and each Radarr movie the list says is a Remux from its /moviefile record (the
    scored re-read below when it is one of those, else one more batch for the rest), so the audit reads each once.
    file_lists: a dict that gets {seriesId: its /episodefile list} (Sonarr) or {movieId: its scored /moviefile record}
    (Radarr, the ones read here) as read, so the file-only check reuses them."""
    model = library_model(model, name)          # the library's own rank moves (rank-moves.json schema 2)
    b = Builder(model, name)
    R = b.build()
    tier_names = rank_formats(b, R)
    out, pending = [], []
    rgroups = x264_encode_groups(model) if remux is not None else None
    remux_ids = []                                   # Radarr: movies the list holds as a Remux (judged from /moviefile)

    def judge(it, f):
        if tool_set_label(model, f.get("releaseGroup")):
            return                    # the low score set on purpose: it scores low by design, never "mis-scored"
        bad, tr, x264hit = file_misscored(model, tier_names, f)
        if bad:
            out.append({"instance": name, "item_id": it["id"], "title": it["title"], "file_id": f["id"],
                        "season": f.get("seasonNumber", ""), "group": f.get("releaseGroup"), "tier": tr[0],
                        "score": f.get("customFormatScore"), "x264_formats": sorted(x264hit),
                        "monitored": it.get("monitored"), "path": f.get("relativePath", ""),
                        "sceneName": f.get("sceneName") or "", "dateAdded": f.get("dateAdded")})
    items = items if items is not None else cli.get("/movie" if app == "radarr" else "/series")
    for it in items:
        if app == "sonarr":
            files = cli.get(f"/episodefile?seriesId={it['id']}") or []
            if file_lists is not None:
                file_lists[it["id"]] = files
            if episode_files is not None:            # only what queue_review reads, so a big library stays small
                episode_files[it["id"]] = [{"id": f.get("id"), "size": f.get("size"),
                                            "releaseGroup": f.get("releaseGroup"),
                                            "mediaInfo": {"videoCodec": (f.get("mediaInfo") or {}).get("videoCodec")}}
                                           for f in files]
        else:
            files = [it["movieFile"]] if app == "radarr" and it.get("movieFile") else []
        for f in files:
            if remux is not None:
                if app == "sonarr":
                    r = remux_row(model, name, app, it.get("title"), it["id"], f, rgroups)
                    if r:
                        remux.append(r)
                elif _remux_candidate(it):
                    remux_ids.append(it["id"])
            if collect is not None:
                collect.append(snapshot_file(it, f, profiles or {}))
            if app == "radarr" and file_codec(f) == "x265" and tier_rank_of_group(model, f.get("releaseGroup")):
                pending.append((it, f))              # judged below, from the scored record
            else:
                judge(it, f)
    # Radarr's /movie list carries each movieFile WITHOUT customFormats (only /moviefile scores it), so judging from
    # the list flagged every ranked x265 movie (several times the real number). Re-read those scored, 200 movies a
    # call (one call per file took minutes on a large library), and judge each batch as it comes.
    seen = {}                                        # movie id -> its /moviefile record, for the Remux check
    for i in range(0, len(pending), 200):
        part = pending[i:i + 200]
        scored = scored_movie_files(cli, [it["id"] for it, f in part])
        for it, f in part:
            judge(it, scored.get(f["id"], f))
        if file_lists is not None:
            file_lists.update({rec.get("movieId"): rec for rec in scored.values()})
        if remux is not None:
            seen.update({rec.get("movieId"): rec for rec in scored.values()})
    if remux is not None and remux_ids:
        rest = [i for i in remux_ids if i not in seen]
        for i in range(0, len(rest), 200):
            got = scored_movie_files(cli, rest[i:i + 200])
            seen.update({rec.get("movieId"): rec for rec in got.values()})
            if file_lists is not None:
                file_lists.update({rec.get("movieId"): rec for rec in got.values()})
        titles = {it["id"]: (str(it.get("title") or "?") + (f" ({it['year']})" if it.get("year") else ""))
                  for it in items if it.get("id") is not None}
        for mid in remux_ids:
            if mid in seen:
                r = remux_row(model, name, app, titles.get(mid), mid, seen[mid], rgroups)
                if r:
                    remux.append(r)
    return out


def _remux_candidate(it):
    """a Radarr movie whose file may be held as a Remux: the list's own copy says so, or doesn't say what it is. Only
    a filter: the file itself is judged from /moviefile"""
    mf = it.get("movieFile") or {}
    return bool(it.get("hasFile") or mf) and (not (mf.get("quality") or {}).get("quality")
                                               or _is_remux_quality(mf.get("quality")))


RENAME_HELD_LIST = 200       # rename-plan.json's tool_labels rows a library keeps
RENAME_HELD_WHY = ("given the low score on purpose so the upgrade search replaces them; a rename would write that "
                   "label into the file name")


def tool_set_label(model, group):
    """this stored release group was set by the tool on purpose (1.0.8 building block 8): LEGACYREPLACE, the low
    score that relabel-replace (a legacy label) and relabel-real (a real release group: Dubbed, no subtitle) give a
    file so the upgrade search replaces it. The one test every reader uses so the label is never undone or flagged:
    group-audit ("Release group stored wrong"), Relabel…, repair-names, relabel-groups, audit (mis-scored files) and
    every rename (rename_held_label)"""
    g = str(group or "").strip().upper()
    if not g:
        return False
    try:
        lab = replace_label(model)[1]
    except (AttributeError, KeyError, TypeError, ValueError):
        lab = "LEGACYREPLACE"         # a model without the tier data (a test fake): the label data/tiers.json names
    return g == str(lab).upper()


TOOL_LABEL_WHY = ("its release group was set to the low-score label on purpose (Let the upgrade search replace…), so "
                  "the upgrade search replaces it; Undo this run… on Activity log → Undo puts the old group back")


def rename_held_label(model, group):
    """the file's stored group is a label the tool sets on purpose for a short time (LEGACYREPLACE), whose name
    must not reach the file name at a rename (N15): the next copy replaces the file, and Undo puts the old label back
    on a file whose name would still say LEGACYREPLACE"""
    return tool_set_label(model, group)


def rename_held_rows(model, seen):
    """rename-plan's tool_labels for one library, from misscored_files' collect list (no extra reads)"""
    return [{"title": r.get("title"), "item": r.get("item"), "season": r.get("season"),
             "group": r.get("group"), "why": RENAME_HELD_WHY}
            for r in seen if isinstance(r, dict) and rename_held_label(model, r.get("group"))]


NAME_CODEC_RX = re.compile(r"(?<![A-Za-z0-9])(?:x\.?265|h\.?265|hevc)(?![A-Za-z0-9])", re.I)


@functools.lru_cache(maxsize=1)
def end_only_groups():
    """(the shipped tier data, {name in small letters: name}) of the groups whose name counts only at the end of a title"""
    with open(os.path.join(TOOL_DIR, "data", "tiers.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {n.lower(): n for n in d["risky_names"]}


def name_says_codec_group(name, group):
    """whether a file's or a release's name already carries the x265 codec and its release group where the ranks look for
    it: then a rename changes nothing the arr scores. 1.2.6: a group whose name is also a word (SEV, Ghost) counts at the
    end only, so "(x265 10bit SEV AAC)" doesn't carry it"""
    name, g = str(name or ""), str(group or "").strip()
    if not (g and name and NAME_CODEC_RX.search(name)):
        return False
    d, end_only = end_only_groups()
    rx = tier_name_regex(d, end_only[g.lower()]) if g.lower() in end_only else \
        r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])"
    return re.search(rx, name, re.I) is not None


def rename_helps(m):
    """whether a rename can help this mis-scored file (a misscored_files row): neither its release name nor its own
    file name, the two the arr scores it by, carries the codec and the group yet"""
    return not any(name_says_codec_group(x, m.get("group"))
                   for x in (m.get("sceneName"), os.path.basename(str(m.get("path") or ""))))


def cmd_rename_plan(model, args):
    banner(model, "rename-plan")
    clients = connect(model, args.only)
    report = {"made": now().isoformat(), "naming": {}, "folders": {}, "affected": [], "hash": {}, "skipped": {},
              "tool_labels": {}, "named": {}}
    for n, (cli, app, ver) in clients.items():
        if not model.rename_ok(n):
            report["skipped"][n] = "read_only"           # the Naming fix page says why each library is left out
            continue
        if not (model.rename_default(n) or args.all_instances or args.only):
            report["skipped"][n] = "not_primary"
            continue
        cur = cli.get("/config/naming")
        want = naming_target(model, app, cur, n)
        diff = {k: (cur.get(k), v) for k, v in want.items() if cur.get(k) != v}
        report["naming"][n] = diff
        report["hash"][n] = naming_hash(want)            # set-format records the same hash (RENAME_FORMAT)
        fold = {k: diff[k] for k in NAMING_FOLDER_FIELDS if k in diff}
        if fold:
            report["folders"][n] = fold
        print(f"\n===== {n}")
        for k, (a, b2) in diff.items():
            if k not in fold:
                print(f"  {k}:\n     now  {a}\n     new  {b2}")
        for k, (a, b2) in fold.items():
            print(f"  FOLDER {k}:\n     now  {a}\n     new  {b2}\n     (new titles only: renaming files never moves an "
                  "existing title's folder, and this tool doesn't move folders; Radarr/Sonarr's own editor does that)")
        if not diff:
            print("  naming already carries codec + group")
        if model.protected(n) or model.inst(n)["mode"] == "addon":
            print("  no tiers here (only the naming changes): every title is renamed with "
                  f"rename-apply --every-title --only {n}")
        elif model.inst(n)["mode"] == "tiered":
            seen = []
            every = misscored_files(model, n, cli, app, collect=seen)
            mis = [m for m in every if rename_helps(m)]
            report["affected"] += mis
            # N15: files the tool gave the low score on purpose (LEGACYREPLACE): the naming format carries
            # {Release Group}, so a rename would write the label into the file name. rename-apply keeps their names
            held = rename_held_rows(model, seen)
            if held:
                report["tool_labels"][n] = held[:RENAME_HELD_LIST]
                print(f"  {len(held)} file(s) labeled {replace_label(model)[1]} keep their names: "
                      f"{RENAME_HELD_WHY}")
            by = collections.Counter((m["title"], bool(m["monitored"])) for m in mis)
            print(f"  {len(mis)} mis-scored x265 files a rename can help, in {len(by)} titles "
                  f"({sum(1 for (t, mo) in by if mo)} monitored)")
            for (t, mo), k in sorted(by.items(), key=lambda x: (-x[0][1], -x[1]))[:15]:
                print(f"     {'M' if mo else ' '} {k:4}  {t}")
            if len(every) > len(mis):
                report["named"][n] = len(every) - len(mis)
                print(f"  {len(every) - len(mis)} more already have the codec and the group in their names: a rename "
                      "won't change their score, so they are left out (audit lists them)")
    order = sorted({(m["instance"], m["item_id"], m["title"], bool(m["monitored"])) for m in report["affected"]},
                   key=lambda x: (not x[3], (model.inst(x[0]) or {}).get("app") != "sonarr", x[2]))
    n_files = collections.Counter((m["instance"], m["item_id"]) for m in report["affected"])     # the smallest is the best pilot
    report["order"] = [{"instance": a, "id": b2, "title": c, "monitored": d, "files": n_files[(a, b2)]} for a, b2, c, d in order]
    # what the preview covered, so "every library already has the format" is never said of nothing: the libraries it
    # looked at, and each configured one it couldn't read (with why)
    report["libraries"] = sorted(report["naming"])
    errs = getattr(model, "connect_errors", None) or {}
    report["unread"] = {n: connect_error_words(errs.get(n) or "not reachable", lib_app_name(model, n))
                        for n in list(getattr(model, "unreachable", None) or []) +
                        list(getattr(model, "unreachable_ro", None) or [])}
    path = state_path(model, "rename-plan.json")
    write_json_atomic(path, report, indent=1, default=str)
    print(f"\nrename plan: {path}  ({len(report['order'])} titles, monitored first)\n"
          f"next: rename-apply --set-format, then rename-apply --pilot \"<series>\" and --pilot \"<movie>\"")
    out_of_scope = [n for n in clients if model.rename_ok(n) and n not in report["naming"]]
    if out_of_scope:
        print(f"not in the default rename scope (add --only NAME or --all-instances): {', '.join(out_of_scope)}")
    return 0


# decisions.naming.preset: the folder formats of TRaSH's naming guide for one media server (its id in the folder name,
# so the server matches a title by id). Only the arr's folder format for NEW titles changes: the arr doesn't rename an
# existing title's folder when it renames files, and this tool never moves folders (rename-plan says so).
NAMING_PRESETS = ("none", "plex", "jellyfin", "emby")
NAMING_FOLDERS = {
    "plex": {"radarr": "{Movie CleanTitle} ({Release Year}) {tmdb-{TmdbId}}",
             "sonarr": "{Series CleanTitleWithoutYear} {(Series Year)} {tvdb-{TvdbId}}"},
    "jellyfin": {"radarr": "{Movie CleanTitle} ({Release Year}) [tmdbid-{TmdbId}]",
                 "sonarr": "{Series CleanTitleWithoutYear} {(Series Year)} [tvdbid-{TvdbId}]"},
    "emby": {"radarr": "{Movie CleanTitle} ({Release Year}) [tmdb-{TmdbId}]",
             "sonarr": "{Series CleanTitleWithoutYear} {(Series Year)} [tvdb-{TvdbId}]"}}
NAMING_FILE_KEYS = ("sonarr_episode", "sonarr_daily", "sonarr_anime", "radarr_movie")
NAMING_FOLDER_KEYS = ("radarr_folder", "sonarr_series_folder")
NAMING_KEYS = NAMING_FILE_KEYS + NAMING_FOLDER_KEYS + ("preset",)
NAMING_FOLDER_FIELDS = ("movieFolderFormat", "seriesFolderFormat")


def naming_conf_errors(nm, own=False):
    """decisions.naming (or an instance's own "naming" block, own=True) -> [error]"""
    if nm is None:
        return []
    where = "naming" if own else "decisions.naming"
    if not isinstance(nm, dict):
        return [f"{where} must be an object of naming formats"]
    errs = []
    bad = sorted(k for k in nm if not k.startswith("_") and k not in NAMING_KEYS)
    if bad:
        errs.append(f"unknown {where} key(s) {bad}")
    p = nm.get("preset")
    if p is not None and p not in NAMING_PRESETS:
        errs.append(f"{where}.preset is one of {', '.join(NAMING_PRESETS)}")
    for k in NAMING_FILE_KEYS + NAMING_FOLDER_KEYS:
        v = nm.get(k)
        if v is None:
            continue
        if not isinstance(v, str) or not v.strip() or len(v) > 500:
            errs.append(f"{where}.{k} is a naming format (text)")
        elif "{Custom Format" in v:
            errs.append(f"{where}.{k} must not use the {{Custom Formats}} token (a format's own name would score the "
                        "file)")
        elif k in NAMING_FOLDER_KEYS and ("/" in v or "\\" in v):
            errs.append(f"{where}.{k} is one folder name: no / or \\")
    return errs


def naming_target(model, app, cur, name=None):
    """the naming settings for this app; an instance's own "naming" block overrides the shared formats (e.g. 4K names
    that also carry the HDR type). The folder format is set only with a preset or an explicit *_folder key."""
    nm = dict(model.dec.get("naming") or {})
    if not nm:
        die("decisions.naming is missing in the config")
    nm.update({k: v for k, v in ((model.inst(name) or {}).get("naming") or {}).items() if not k.startswith("_")})
    preset = NAMING_FOLDERS.get(nm.get("preset") or "none") or {}
    if app == "sonarr":
        want = {"standardEpisodeFormat": nm["sonarr_episode"], "dailyEpisodeFormat": nm["sonarr_daily"],
                "animeEpisodeFormat": nm["sonarr_anime"], "renameEpisodes": True}
        folder = nm.get("sonarr_series_folder") or preset.get("sonarr")
        if folder:
            want["seriesFolderFormat"] = folder
    else:
        want = {"standardMovieFormat": nm["radarr_movie"], "renameMovies": True}
        folder = nm.get("radarr_folder") or preset.get("radarr")
        if folder:
            want["movieFolderFormat"] = folder
    for k, v in want.items():
        if isinstance(v, str) and ("{Custom Format" in v or "{Custom Formats" in v):
            die("naming must not use the {Custom Formats} token (a format's own name would score the file)")
        if k not in NAMING_FOLDER_FIELDS and isinstance(v, str) and ("VideoCodec" not in v or "Release Group" not in v):
            die(f"naming {k} must carry {{MediaInfo VideoCodec}} and {{Release Group}}")
    return want


def naming_hash(want):
    """a short fingerprint of one library's naming target: a pilot counts only for the format it was renamed under"""
    return hashlib.sha256(json.dumps(want, sort_keys=True).encode()).hexdigest()[:16]


RENAME_PILOT = "rename-pilot.json"     # {instance: {"hash", "title", "id", "at"}}: the last pilot under each format
# {instance: {"hash", "at", "old": {field: the value before}}}: the naming format set-format last set in each library
# (the Naming fix keeps step 2 done across later steps, and shows the old format as the undo). A local file; the
# arr write itself is journaled before it is sent, as every write is
RENAME_FORMAT = "rename-format.json"


def rename_format_record(model, n, want, old):
    """after set-format changed library n's naming: its hash and every field it replaced (text capped, the Rename
    switch as true/false), the Naming fix's Undo. A library set again keeps the first old value it had while the hash
    is the same"""
    p = state_path(model, RENAME_FORMAT)
    cur = read_json_quiet(p)
    cur = cur if isinstance(cur, dict) else {}
    prev = cur.get(n) if isinstance(cur.get(n), dict) else {}
    keep = prev.get("old") if prev.get("hash") == naming_hash(want) and isinstance(prev.get("old"), dict) else {}
    olds = {k: (v if isinstance(v, bool) else str(v)[:500]) for k, v in (old or {}).items()
            if isinstance(v, (str, bool, int, float))}
    cur[n] = {"hash": naming_hash(want), "at": now().isoformat(timespec="seconds"), "old": dict(olds, **keep)}
    write_json_atomic(p, cur)


def rename_pilot_record(model, n, want, t):
    p = state_path(model, RENAME_PILOT)
    cur = read_json_quiet(p)
    cur = cur if isinstance(cur, dict) else {}
    cur[n] = {"hash": naming_hash(want), "title": str(t.get("title") or "")[:200], "id": t.get("id"),
              "at": now().isoformat(timespec="seconds")}
    write_json_atomic(p, cur)


def rename_pilot_missing(model, n, want):
    """-> why --affected may not rename in library n yet, or None: a pilot must have been renamed there under this
    exact naming format first (AGENTS.md: check a pilot in the media server before --affected)"""
    rec = read_json_quiet(state_path(model, RENAME_PILOT))
    rec = rec.get(n) if isinstance(rec, dict) else None
    if not isinstance(rec, dict):
        return (f"{n}: no pilot renamed under this naming yet: rename-apply --pilot \"<title>\" --only {n} --apply, "
                "then check it in your media server")
    if rec.get("hash") != naming_hash(want):
        return (f"{n}: the naming format changed since the pilot ({rec.get('title')}): rename a pilot again and check "
                "it in your media server")
    return None


def wait_command(cli, cmd, timeout=900):
    cid = (cmd or {}).get("id")
    if not cid:
        return
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = cli.get(f"/command/{cid}") or {}
        if st.get("status") in ("completed", "failed", "aborted", "cancelled"):
            if st.get("status") != "completed":
                die(f"command {cmd.get('name')} ended {st.get('status')}")
            return
        time.sleep(5)
    die(f"command {cmd.get('name')} did not finish in {timeout}s")


PILOT_EMPTY = "Nothing was renamed for"
RENAME_BATCHES = (10, 25, 50)               # the Naming fix's batch sizes: the cap per confirm (service NAMING_BATCHES)


def rename_batch_refusal(args):
    """"" or why a batch rename (--affected --limit N --apply, the Naming fix's danger confirm) is refused: it needs
    the confirm page's tick box (--understood) and one of RENAME_BATCHES. The plain --affected --apply is unchanged."""
    if not (getattr(args, "affected", False) and getattr(args, "apply", False)) or not getattr(args, "limit", 0):
        return ""
    if not getattr(args, "understood", False):
        return ("--limit with --affected --apply is a batch: tick the confirm page's box first (--understood); "
                "nothing was renamed")
    if args.limit not in RENAME_BATCHES:
        return f"--limit: a batch is {', '.join(map(str, RENAME_BATCHES))} titles; nothing was renamed"
    return ""


def cmd_rename_apply(model, args):
    why = rename_batch_refusal(args)              # before any read
    if why:
        die(why)
    banner(model, "rename-apply")
    clients = connect(model, args.only)
    jdir = state_path(model, "journals")
    journal = Journal(os.path.join(jdir, f"rename-{now():%Y%m%d-%H%M%S}.jsonl"))
    if args.set_format:
        # scope: the instances marked "primary" (your main Movies/TV pair) unless --only names others or
        # --all-instances asks for every non-protected library; it never switches renaming on everywhere.
        wide = bool(args.only) or getattr(args, "all_instances", False)
        scope = [n for n in clients if model.rename_ok(n) and (wide or model.rename_default(n))]
        rest = [n for n in clients if model.rename_ok(n) and n not in scope]
        if not scope:
            die("no instance in scope for --set-format: mark libraries \"primary\": true or \"rename\": true in the config, "
                "or pass --only NAME ... / --all-instances")
        if rest:
            print(f"  not touched (not primary/rename; use --only NAME or --all-instances): {', '.join(rest)}")
        for n, (cli, app, ver) in clients.items():
            if n not in scope:
                continue
            cur = cli.get("/config/naming")
            want = naming_target(model, app, cur, n)
            diff = {k: v for k, v in want.items() if cur.get(k) != v}
            if not diff:
                print(f"  {n}: naming already set")
                if args.apply:
                    rename_format_record(model, n, want, {})   # step 2 is done here too (nothing was sent)
                continue
            print(f"  {n}: {'SET' if args.apply else 'would set'} {list(diff)}")
            if args.apply:
                npath = f"/config/naming/{cur.get('id', 1)}"   # the journal named "/config/naming", which undo can't PUT
                journaled_write(cli, journal, n, "PUT", npath, dict(cur, **diff), diff, {k: cur.get(k) for k in diff})
                rename_format_record(model, n, want, {k: cur.get(k) for k in diff})
        print("Future imports and upgrades are now named with codec + group; nothing was renamed yet." if args.apply
              else "dry run (add --apply)")
        return 0
    every = getattr(args, "every_title", False)
    rp = {"order": []} if every else load_json(state_path(model, "rename-plan.json"), "rename plan (run rename-plan first)")
    if args.pilot:
        # only the libraries connected (--only): "pick one with --only NAME" below could not pick one before
        # (1.2.6: and only the id the page's confirm named; two titles may share a name)
        pid = getattr(args, "pilot_id", None)

        def picked(title, i):
            return str(title or "").lower() == args.pilot.lower() and pid in (None, i)
        targets = [t for t in rp["order"] if picked(t["title"], t["id"]) and t["instance"] in clients]
        if not targets:
            # pilot may be any title, not only an affected one
            for n, (cli, app, ver) in clients.items():
                if not model.rename_ok(n):
                    continue
                for it in cli.get("/movie" if app == "radarr" else "/series"):
                    if picked(it["title"], it["id"]):
                        targets.append({"instance": n, "id": it["id"], "title": it["title"], "monitored": it.get("monitored")})
        if not targets:
            die(f"no title named '{args.pilot}'" + (f" with the id {pid}" if pid is not None else ""))
        hits = sorted({t["instance"] for t in targets})
        if len(hits) > 1:      # a pilot is one title in one library; the same name in Movies and Movies-4K renamed both
            die(f"'{args.pilot}' is in {', '.join(hits)}; pick one with --only NAME")
        if len(targets) > 1:
            die(f"{hits[0]} has {len(targets)} titles named '{args.pilot}' (ids {', '.join(str(t['id']) for t in targets)}); "
                f"nothing was renamed: pick one with --only {hits[0]} --pilot-id ID")
    elif every:
        # every title of the named libraries (rename-only 4K libraries have no "mis-scored" list), monitored first
        if not args.only:
            die("--every-title needs --only NAME ... (the libraries whose files to rename)")
        targets = []
        for n, (cli, app, ver) in clients.items():
            if not model.rename_ok(n):
                die(f"{n} is protected and not marked \"rename\": true")
            items = cli.get("/movie" if app == "radarr" else "/series")
            targets += [{"instance": n, "id": it["id"], "title": it["title"], "monitored": it.get("monitored")}
                        for it in sorted(items, key=lambda i: (not i.get("monitored"), i["title"].lower()))]
    else:
        # --limit counts titles that still have files to rename, so repeated runs move on to the next batch
        # (rename-plan.json is not rewritten after each run; done titles now preview empty and are skipped)
        targets = rp["order"]
    if args.apply and not args.pilot:
        # AGENTS.md: a bulk rename only after a pilot was renamed (and checked) under this same naming format
        missing = []
        for n in sorted({t["instance"] for t in targets if t["instance"] in clients}):
            cli, app, ver = clients[n]
            if not model.rename_ok(n):
                continue
            cur = cli.get("/config/naming")
            want = naming_target(model, app, cur, n)
            if any(cur.get(k) != v for k, v in want.items()):
                continue                                  # the loop below stops on this with its own message
            why = rename_pilot_missing(model, n, want)
            if why:
                missing.append(why)
        if missing:
            die("rename a pilot first; nothing was renamed: " + "; ".join(missing))
    done_titles = renamed = 0
    for t in targets:
        if not args.pilot and args.limit and done_titles >= args.limit:
            break
        n = t["instance"]
        if n not in clients:
            continue
        cli, app, ver = clients[n]
        if not model.rename_ok(n):
            die(f"{n} is protected")
        cur = cli.get("/config/naming")
        if any(cur.get(k) != v for k, v in naming_target(model, app, cur, n).items()):
            die(f"{n}: set the naming format first (rename-apply --set-format --apply; for a non-primary library "
                f"add --only {n})")
        q = f"seriesId={t['id']}" if app == "sonarr" else f"movieId={t['id']}"
        try:
            preview = cli.get(f"/rename?{q}") or []
        except RuntimeError:
            if not rename_title_gone(cli, app, t["id"]):
                raise
            print(f"\n  {t['title']} ({n}): not in {n} any more; skipped")     # 1.3.0: one deleted title doesn't stop the batch
            continue
        held = rename_held_ids(model, cli, app, t["id"], [p.get("episodeFileId") or p.get("movieFileId")
                                                          for p in preview]) if preview else set()
        preview = [p for p in preview if (p.get("episodeFileId") or p.get("movieFileId")) not in held]
        print(f"\n  {t['title']} ({n}): {len(preview)} file(s) to rename"
              + (f"; {len(held)} keep their names ({RENAME_HELD_WHY})" if held else ""))
        for p in preview[:3]:
            print(f"     {os.path.basename(p.get('existingPath', ''))}\n  -> {os.path.basename(p.get('newPath', ''))}")
        if preview:
            done_titles += 1
        if not args.apply or not preview:
            continue
        tiers = set(Builder(model, n).build()["tier_cf"].values()) if model.inst(n)["mode"] != "protect" else set()
        before = score_snapshot(cli, app, t["id"], tiers) if tiers else {}
        rbody = {"name": "RescanSeries", "seriesId": t["id"]} if app == "sonarr" else \
            {"name": "RescanMovie", "movieId": t["id"]}
        rescan = journaled_write(cli, journal, n, "POST", "/command", rbody, rbody, title=t["title"])
        wait_command(cli, rescan)
        preview = cli.get(f"/rename?{q}") or []
        ids = [p.get("episodeFileId") or p.get("movieFileId") for p in preview]
        if not ids or not all(ids):
            print("     nothing left to rename after the rescan (or a file without an id); skipped")
            continue
        held = rename_held_ids(model, cli, app, t["id"], ids)
        if held:
            # N15: a file labeled LEGACYREPLACE keeps its name (rename-plan's tool_labels say why)
            print(f"     {len(held)} file(s) keep their names: {RENAME_HELD_WHY}")
            preview = [p for p in preview if (p.get("episodeFileId") or p.get("movieFileId")) not in held]
            ids = [i for i in ids if i not in held]
            if not ids:
                print("     nothing else to rename here; skipped")
                continue
        for p in preview:
            journal.write(n, "RENAME", p.get("existingPath"), p.get("newPath"))
        body = {"name": "RenameFiles", "files": ids}
        body["seriesId" if app == "sonarr" else "movieId"] = t["id"]
        wait_command(cli, journaled_write(cli, journal, n, "POST", "/command", body, journal_summary(body),
                                          title=t["title"]))
        renamed += len(ids)
        if not tiers:                  # rename-only library: its own formats, nothing of ours to score against
            print(f"     renamed {len(ids)}")
        else:
            after = score_snapshot(cli, app, t["id"], tiers)
            fixed = sum(1 for k, v in after.items() if v[1] and not before.get(k, (0, False))[1])
            print(f"     renamed {len(ids)}; files now in an x265 tier format: "
                  f"{sum(1 for v in after.values() if v[1])}/{len(after)} (newly fixed {fixed})")
        if args.pause and t is not targets[-1] and not (args.limit and done_titles >= args.limit):
            time.sleep(args.pause)
    if args.apply and args.pilot and targets and not renamed:
        # 1.2.6: a pilot is the one check of a change with no undo; one that renamed nothing checked nothing
        print(f"\n{PILOT_EMPTY} {targets[0]['title']} in {targets[0]['instance']}, so it is no pilot: pick another title")
    elif args.apply and args.pilot and targets:
        n = targets[0]["instance"]
        cli, app, ver = clients[n]
        rename_pilot_record(model, n, naming_target(model, app, cli.get("/config/naming"), n), targets[0])
        print(f"\npilot recorded for {n}: check {targets[0]['title']} in your media server (watch state, subtitles, it "
              f"plays) before rename-apply --affected")
    if not args.apply:
        print("\ndry run (add --apply). Pilot first: check your media server's watch state and subtitles before --affected.")
    return 0


def rename_title_gone(cli, app, item_id):
    """does the app itself say that it has no such title? Any other answer, or none, is a no"""
    try:
        cli.get(f"/{'series' if app == 'sonarr' else 'movie'}/{item_id}")
    except RuntimeError as e:
        return bool(re.match(r"^GET \S+: HTTP 404(?!\s*<)", str(e)))
    return False


def rename_held_ids(model, cli, app, item_id, ids):
    """the file ids of one title's rename that keep their names (rename_held_label: LEGACYREPLACE), from the title's
    files read now"""
    files = cli.get(f"/episodefile?seriesId={item_id}") if app == "sonarr" else \
        cli.get(f"/moviefile?movieId={item_id}")
    want = set(ids)
    return {f.get("id") for f in files or [] if isinstance(f, dict) and f.get("id") in want
            and rename_held_label(model, f.get("releaseGroup"))}


def rename_keep_held(model, cli, app, item_id, files, log=print):
    """a RenameFiles' file ids less those that keep their names (rename_held_ids: the low score set on purpose, whose
    label the naming format would write into the file name), each said with the reason. -> the ids left to rename"""
    files = set(files or ())
    if not files:
        return files
    held = rename_held_ids(model, cli, app, item_id, files)
    if held:
        log(f"     {len(held)} file(s) keep their names: {RENAME_HELD_WHY}")
    return files - held


def score_snapshot(cli, app, item_id, tiers=None):
    """{file id: (score, matches an x265 tier format)}; tiers = the tier format names ("x265 Bluray source" is
    not a tier, so a plain "x265 " prefix test over-counted fixed files)"""
    files = cli.get(f"/episodefile?seriesId={item_id}") if app == "sonarr" else \
        [cli.get(f"/moviefile/{f['id']}") or f for f in cli.get(f"/moviefile?movieId={item_id}") or []]
    hit = (lambda n: n in tiers) if tiers else (lambda n: n.startswith("x265 ") and not n.startswith("x265 Bluray source"))
    return {f["id"]: (f.get("customFormatScore"), any(hit(c["name"]) for c in (f.get("customFormats") or [])))
            for f in files or []}


SRC_TOKEN = {"bluray": "BluRay", "webdl": "WEB-DL", "webrip": "WEBRip", "web": "WEB-DL", "television": "HDTV", "tv": "HDTV"}


def scene_title_for(app, item, f, episodes=None):
    """episodes: the series' /episode list. An episode file carries no episode numbers (EpisodeFileResource), so they
    come from the episodes pointing at it. None when they can't be found: never a guessed E01."""
    q = ((f.get("quality") or {}).get("quality") or {})
    src = SRC_TOKEN.get((q.get("source") or "").lower(), "WEB-DL")
    res = q.get("resolution") or 1080
    t = re.sub(r"[^A-Za-z0-9]+", ".", item["title"]).strip(".")
    if app == "sonarr":
        eps = sorted({e["episodeNumber"] for e in episodes or [] if e.get("episodeFileId") == f.get("id")
                      and isinstance(e.get("episodeNumber"), int)})
        if not eps:
            return None
        se = f"S{int(f.get('seasonNumber') or 0):02d}" + "".join(f"E{int(e):02d}" for e in eps)
        return f"{t}.{se}.{res}p.{src}.x265-{f['releaseGroup']}"
    return f"{t}.{item.get('year')}.{res}p.{src}.x265-{f['releaseGroup']}"


def cmd_repair_names(model, args):
    """fallback for files the rename can't fix: write a scene name the parser scores as the intended tier"""
    banner(model, "repair-names")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"scenenames-{now():%Y%m%d-%H%M%S}.jsonl"))
    done = skipped = 0
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or model.inst(n)["mode"] != "tiered":
            continue
        R = Builder(model, n).build()
        items = {i["id"]: i for i in cli.get("/movie" if app == "radarr" else "/series")}
        for m in misscored_files(model, n, cli, app, list(items.values())):
            if tool_set_label(model, m.get("group")):
                skipped += 1                   # the low score set on purpose: its scene name stays as it is
                continue
            if m["group"] in ("QxR", "TAoE") or (m["sceneName"] and not args.overwrite):
                skipped += 1
                continue
            ep = "/episodefile" if app == "sonarr" else "/moviefile"
            f = cli.get(f"{ep}/{m['file_id']}")
            eps = cli.get(f"/episode?seriesId={m['item_id']}") if app == "sonarr" else None
            title = scene_title_for(app, items[m["item_id"]], f, eps)
            if not title:
                print(f"  SKIP {m['title'][:30]:30} {m['path'][-40:]:40} -> no episode points at this file")
                skipped += 1
                continue
            res = cli.get("/parse?title=" + urllib.parse.quote(title)) or {}
            got = {c["name"] for c in (res.get("customFormats") or [])}
            want = R["tier_cf"].get(m["tier"])
            ok = want in got and not any(g.startswith(("x264", "Large x264")) for g in got) and \
                len(got & set(R["tier_cf"].values())) == 1
            print(f"  {'ok ' if ok else 'SKIP'} {m['title'][:30]:30} {m['path'][-40:]:40} -> {title}")
            if not ok:
                skipped += 1
                continue
            if args.apply:
                old = {"sceneName": f.get("sceneName")}
                f["sceneName"] = title
                journaled_write(cli, journal, n, "PUT", f"{ep}/{f['id']}", f, {"sceneName": title}, old)
                got_back = cli.get(f"{ep}/{f['id']}")
                if (got_back.get("sceneName") or "") != title:
                    print(f"     the app ignored the scene name for file {f['id']} (it rejects some titles); left as is")
                    continue
            done += 1
    print(f"\n{done} file(s) {'repaired' if args.apply else 'repairable'}; {skipped} skipped")
    return 0


# ================================================================= labels (journaled)
def runtime_hours(mi, fallback_min):
    rt = (mi or {}).get("runTime") or ""
    parts = [float(x) for x in re.findall(r"[\d.]+", rt)]
    h = parts[0] + parts[1] / 60 + parts[2] / 3600 if len(parts) == 3 else parts[0] / 60 + parts[1] / 3600 \
        if len(parts) == 2 else 0
    return h if h > 0.05 else (fallback_min or 0) / 60


def scores_renamed_name(app, ver):
    """Radarr 7 and Sonarr 5 score an import's custom formats on the file name after renaming, so a token the
    naming format drops (a codec, a group, a streaming service) is lost from the import's score"""
    try:
        major = int(str(ver).split(".")[0])
    except ValueError:
        return False
    return major >= (7 if app == "radarr" else 5)


def rename_score_rows(cli, app, n=15):
    """-> (rows, checked): of the n most recently added files that kept their release name (sceneName), those whose
    renamed file name scores lower than the release name under the arr's own /parse. Read-only."""
    if app == "radarr":
        files = [(it, it["movieFile"]) for it in cli.get("/movie") or [] if (it.get("movieFile") or {}).get("sceneName")]
    else:
        files = []
        for it in sorted(cli.get("/series") or [], key=lambda x: x.get("added") or "", reverse=True)[:40]:
            files += [(it, f) for f in cli.get(f"/episodefile?seriesId={it['id']}") or [] if f.get("sceneName")]
    files.sort(key=lambda x: x[1].get("dateAdded") or "", reverse=True)
    rows, checked = [], 0
    for it, f in files[:n]:
        scene = str(f["sceneName"])
        renamed = os.path.splitext(os.path.basename(f.get("relativePath") or f.get("path") or ""))[0]
        if not renamed or renamed == scene:
            continue
        a = cli.get("/parse?title=" + urllib.parse.quote(scene)) or {}
        b = cli.get("/parse?title=" + urllib.parse.quote(renamed)) or {}
        if not (a.get("movie") or a.get("series")) or not (b.get("movie") or b.get("series")):
            continue                                   # /parse scores only when it can match the title
        checked += 1
        sa, sb = a.get("customFormatScore") or 0, b.get("customFormatScore") or 0
        if sb < sa:
            fa = {c.get("name") for c in a.get("customFormats") or []}
            fb = {c.get("name") for c in b.get("customFormats") or []}
            rows.append({"title": it.get("title"), "scene": scene, "renamed": renamed, "scene_score": sa,
                         "renamed_score": sb, "lost": sorted(x for x in fa - fb if x)})
    return rows, checked


def iter_files(cli, app, items):
    for it in items:
        if app == "radarr":
            if it.get("movieFile"):
                yield it, it["movieFile"]
        else:
            for f in cli.get(f"/episodefile?seriesId={it['id']}") or []:
                yield it, f


# ---------------------------------------------------------------- an app that was rebuilt (1.3.0, C14-3)
# Radarr and Sonarr number their titles. Rebuilt from nothing they number them anew, so an old Undo, a skip or a hidden row
# would be about another title. The audit keeps {number: tmdb or tvdb id} of each library in library-ids.json. When many
# numbers have another id than before, "rebuilt" says since when and which skips are held. Nothing is cleared by itself
LIBRARY_IDS, REBUILT_MIN, REBUILT_SHARE = "library-ids.json", 3, 0.2


def library_ids(model):
    """{library: {"app", "at", "ids", "rebuilt"?}} of the last audits"""
    d = read_json_quiet(state_path(model, LIBRARY_IDS))
    d = d.get("instances") if isinstance(d, dict) else None
    return {n: v for n, v in d.items() if isinstance(v, dict) and isinstance(v.get("ids"), dict)} if isinstance(d, dict) else {}


def note_library_ids(model, n, app, items):
    """the audit's record of one library that just answered; -> a line for its report when it looks rebuilt, or \"\""""
    k, libs = "tmdbId" if app == "radarr" else "tvdbId", library_ids(model)
    its = [it for it in items or [] if isinstance(it, dict) and _plain_int(it.get("id")) and _plain_int(it.get(k)) and it[k] > 0]
    ids, was = {str(it["id"]): it[k] for it in its}, libs.get(n) or {}
    if not ids:
        return ""                                            # an empty answer says nothing about the numbers
    old = was["ids"] if was.get("app") == app else {}
    both = [i for i in ids if i in old]
    moved = {i for i in both if old[i] != ids[i]}
    reb = was.get("rebuilt") if old and isinstance(was.get("rebuilt"), dict) else None
    if len(moved) >= max(REBUILT_MIN, REBUILT_SHARE * len(both)):
        reb = {"at": now().isoformat(timespec="seconds"), "moved": len(moved), "of": len(both), "skips": (reb or {}).get("skips") or {}}
    if reb:                                                  # also numbers given out later, while the library fills up again
        meta, by_ext, here = read_json_quiet(state_path(model, "sweep-meta.json")) or {}, {it[k]: it for it in its}, {}
        here = {str(it["id"]): _replabel_title(app, it, {}) for it in its}
        held = {key: x.get("ext") for key, x in reb["skips"].items() if isinstance(x, dict)}
        for key, m in meta.items():
            i = key.rsplit(":", 2)[1] if key.startswith(n + ":") and key.count(":") >= 2 else ""
            if i in moved and isinstance(m, dict) and m.get("manual") and m.get("ext") != ids[i]:
                held.setdefault(key, old[i])
        reb["skips"] = {}
        for key, ext in held.items():
            if isinstance(meta.get(key), dict) and meta[key].get("manual"):
                it = by_ext.get(ext)
                reb["skips"][key] = {"ext": ext, "id": it["id"] if it else None, "title": _replabel_title(app, it, {}) if it else "",
                                     "now": here.get(key.rsplit(":", 2)[1], "")}
    # a number no title has now is kept: after a rebuild the library fills up over days
    libs[n] = {"app": app, "at": now().isoformat(timespec="seconds"), "ids": {**old, **ids}, **({"rebuilt": reb} if reb else {})}
    write_json_atomic(state_path(model, LIBRARY_IDS), {"instances": libs})
    return "" if not reb else (f"- {n} looks rebuilt since {reb['at'][:10]}: {reb['moved']} of {reb['of']} numbers belong to another "
                               f"title. Undo of runs from before, {len(reb['skips'])} skip(s) and hidden rows are held")


def undo_connect(model, rows):
    """1.3.0 (M7-2): connect() for a page undo -> (clients, the last line's words for the files of a library that can't be reached, or
    that the config no longer has: they are counted and named, and the other libraries' files are still put back). Not one of
    them answers: connect()'s own stop"""
    names, clients = sorted({r["instance"] for r in rows}), {}
    try:
        clients = connect(model, names, undo=True)
    except Abort:
        for n in names if len(names) > 1 else ():
            try:
                clients.update(connect(model, [n], undo=True))
            except Abort:
                continue
        if not clients:
            raise
    files = collections.defaultdict(set)
    for r in rows:
        if r["instance"] not in clients:
            ids = [v for k, v in r["body"].items() if k in ("movieFileIds", "episodeFileIds")]
            files[r["instance"]].add(f"{r['path']} {ids}")
    known = model.c["instances"]
    return clients, "".join(f"; {len(v)} skipped in {n} ({'it can\'t be reached' if n in known else 'no longer in the config'})"
                            for n, v in sorted(files.items()))


def before_rebuild(model, rows):
    """a journal's rows less the ones made before their library was rebuilt: their numbers are other titles' now"""
    at = {n: str(v["rebuilt"].get("at") or "") for n, v in library_ids(model).items() if isinstance(v.get("rebuilt"), dict)}
    late = collections.Counter(r.get("instance") for r in rows if str(r.get("at") or "") < at.get(r.get("instance"), ""))
    for n, c in sorted(late.items()):
        print(f"  {n}: {c} line(s) of this journal are left alone: they are from before {n} was rebuilt (noticed {at[n][:10]}), "
              "so their numbers can be other titles' now")
    return [r for r in rows if str(r.get("at") or "") >= at.get(r.get("instance"), "")]


def mark_rebuilt(model, rows):
    """each upgrade-search row whose title the owner skipped under the number it had before the rebuild gets "rebuilt_skips":
    [(that skip's key, the id the number has now)], for rebuilt_skip"""
    libs = library_ids(model)
    for r in rows:
        v = libs.get(r["instance"]) or {}
        skips, ext = (v.get("rebuilt") or {}).get("skips") or {}, v.get("ids", {}).get(str(r["id"]))
        hit = [(key, v["ids"].get(key.rsplit(":", 2)[1])) for key, x in skips.items() if ext and x.get("ext") == ext
               and key.rsplit(":", 2)[2] in (str(r["season"]), "*")]
        if hit:
            r["rebuilt_skips"] = hit


def rebuilt_skip(meta, r, now_ts):
    """why a title rests because of a skip under its old number, or "". A skip pressed since on that number is its new title's"""
    for key, ext in r.get("rebuilt_skips") or ():
        m = meta.get(key)
        if isinstance(m, dict) and m.get("manual") and (m.get("next") or 0) > now_ts and m.get("ext") != ext:
            return f"you skipped it before {r['instance']} was rebuilt (To fix, Library setup)"
    return ""


def _same_row_title(live, label, lib):
    """the title a row wrote is this one: whole, less the library, the season or episode and the year a row adds ("It" isn't
    in "Italian"). The year stays first, for a title can end in one itself. A label is cut at 120 characters"""
    whole = label.strip().removesuffix(f" in {lib}")
    less = re.sub(r" (?:(?:· )?S\d{1,4}(?:E\d{1,4})?|Specials)\Z", "", whole)
    return live in (label.strip(), whole, less, re.sub(r" \(\d{4}\)\Z", "", less)) or \
        len(label) >= 120 and live[:100] == label[:100]


def journal_who(app, it, f):
    """1.3.0 (C14-2): what a label's journal row says of its title, for the Undo: the tmdb or tvdb id, the title and the file's name"""
    k = "tmdb" if app == "radarr" else "tvdb"
    ext, name = (it or {}).get(k + "Id"), os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200]
    return {**({k: ext} if _plain_int(ext) and ext > 0 else {}), **({"file_name": name} if name else {}),
            **({"title": _replabel_title(app, it, f)} if (it or {}).get("title") else {})}


def undo_other_title(cli, app, r, f, cache):
    """1.3.0 (C14-2, 171a): why the file under this number now isn't the one the journal's row r changed, or "". After an app was
    rebuilt its numbers are other titles'. A file added after the change is another file; else the title's tmdb or tvdb id
    decides, or its name in a journal from before 1.3.0, and a season has to be the same one"""
    was, k = str(r.get("title") or "").strip(), "tmdb" if app == "radarr" else "tvdb"
    try:
        at = datetime.datetime.fromisoformat(str(r.get("at") or "")).timestamp()
    except ValueError:
        at = None
    added = _iso_ts(f.get("dateAdded"))
    if at and added and added > at + 600:
        return "that number is a file added after this change"
    if not _plain_int(r.get(k)) and not was.strip("?"):
        return ""                                            # an old row that names no title: only the date can tell
    it = _replabel_item(cli, app, f, cache)
    if not it.get("title"):
        return "its title couldn't be read, so whether it is the same one isn't known"
    now_is, sn = _replabel_title(app, it, f), re.search(r" S(\d{2,4})\Z", was)
    words = lambda t: re.findall(r"[^\W_]+", t.lower())  # noqa: E731
    # the upgrade search's own fixes named the file, not the title: "Title (2007) [...", "Title - S01E02 ..."
    head = words(str(it["title"]))
    same = it.get(k + "Id") == r[k] if _plain_int(r.get(k)) else _same_row_title(str(it["title"]).strip(), was, "") or (
        words(was)[:len(head)] == head and re.match(rf"({it.get('year')}|s\d+e\d+)\Z", "".join(words(was)[len(head):][:1])) is not None)
    if not same or app == "sonarr" and sn and int(sn.group(1)) != f.get("seasonNumber"):
        return f"that number is {now_is} now"
    return ""


OTHER_TITLE_WORDS = "left alone (their number is another title's or file's now, or that couldn't be read)"


def write_label(cli, app, journal, n, f, new, expect_old, it=None):
    ep = "/episodefile" if app == "sonarr" else "/moviefile"
    full = cli.get(f"{ep}/{f['id']}")
    if (full.get("releaseGroup") or "") != expect_old:
        return False
    full["releaseGroup"] = new
    journaled_write(cli, journal, n, "PUT", f"{ep}/{f['id']}", full, {"releaseGroup": new},
                    {"releaseGroup": expect_old}, **journal_who(app, it, full))
    return True


LARGE_OTHER_CF = "Large x264 (other group)"
LABEL_GROUPS = ("LEGACY264", "LEGACY264HQ", "LEGACY264LO", "LEGACY265", "LEGACYREPLACE")


def is_1080p_encode(f):
    """a 1080p file that is not a Remux (what the x264 labels are for: a 720p or 2160p file, or a Remux, would be
    scored as a 1080p x264 encode by the label and never upgraded)"""
    q = f.get("quality") or {}
    return (q.get("quality") or {}).get("resolution") == 1080 and "remux" not in json.dumps(q).lower()


def lo_large_candidate(model, app, f, h):
    """1.1.0 (owner's call 22B, the relabel-lo twin): a named group's x264 1080p file sized like Large x264 (between
    large264 min and max GiB, so it may score Large x264 by size alone) but under lo_gbh GB/h for its runtime: a
    starved encode that Large x264 keeps from being replaced. The relabel also asks the arr that the file really
    scores 'Large x264 (other group)' before it writes (relabel_lo_large)"""
    g = (f.get("releaseGroup") or "").strip()
    lq = {x.lower() for x in model.d["lq_groups"] + model.d["lq_soft"]}
    if not g or g.upper() in LABEL_GROUPS or g.lower() in lq or file_codec(f) != "x264" or not is_1080p_encode(f):
        return False
    lim, size = model.d["large264"][app], f.get("size") or 0
    if not h or not (lim["min"] * 1024 ** 3 < size <= lim["max"] * 1024 ** 3):
        return False
    if in_bluray_lift(model, app, f):
        return False
    return size / 1e9 / h < model.d["lo_gbh"]


def in_bluray_lift(model, app, f):
    """a Bluray file whose size is inside the unknown-group Bluray lift (x264_size lift, the arr's min < size <= max):
    labeled LEGACY264LO it would score under its own release (the lift beats the label by more than the upgrade step),
    so the arr would grab the same release again and the next run would label it again. relabel-lo leaves it alone.
    The WEB-DL lift needs no such skip: the file keeps its service tag"""
    lift = ((model.d.get("x264_size") or {}).get(app) or {}).get("lift")
    if file_source(f) != "bluray" or not lift:
        return False
    gib = (f.get("size") or 0) / 1024 ** 3
    return lift[0] < gib <= lift[1]


def cmd_relabel_lo(model, args):
    banner(model, "label-files small")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    total = 0
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or not model.feat(n, "lo_label"):
            continue
        profs = {p["id"]: p["name"] for p in cli.get("/qualityprofile")}
        items = cli.get("/movie" if app == "radarr" else "/series")
        hits, big = collections.Counter(), collections.Counter()
        ep = "/episodefile" if app == "sonarr" else "/moviefile"
        # 1.1.0 (owner's call): the Large-sized starved files take a cap a run (lo_label_cap); the rest wait for the
        # next run and are counted, never labeled past the cap
        cap, waiting = model.lo_label_cap(n), 0
        for it, f in iter_files(cli, app, [i for i in items if variant_of(profs.get(i["qualityProfileId"], "")) is None]):
            h = runtime_hours(f.get("mediaInfo"), it.get("runtime"))
            g = (f.get("releaseGroup") or "").strip()
            if g == "LEGACY264" and file_codec(f) == "x264":
                if not h or (f.get("size") or 0) / 1e9 / h >= model.d["lo_gbh"]:
                    continue
                hits[it["title"]] += 1
                if args.apply:
                    write_label(cli, app, journal, n, f, "LEGACY264LO", "LEGACY264", it)
            elif lo_large_candidate(model, app, f, h):
                # past the cap a candidate is counted without asking the arr how it scores (no read per file): the
                # count is an upper bound, and the next run checks each one
                if sum(big.values()) >= cap:
                    waiting += 1
                    continue
                # 1.1.0 (22B twin): only a file the arr itself scores Large x264 (other group)
                scored = cli.get(f"{ep}/{f['id']}") or {}
                if LARGE_OTHER_CF not in {c.get("name") for c in scored.get("customFormats") or []}:
                    continue
                big[it["title"]] += 1
                if args.apply:
                    write_label(cli, app, journal, n, f, "LEGACY264LO", g, it)
        total += sum(hits.values()) + sum(big.values())
        print(f"  {n}: {sum(hits.values())} legacy x264 files under {model.d['lo_gbh']} GB/h in {len(hits)} titles "
              f"{'relabeled' if args.apply else '(dry run)'}")
        print(f"  {n}: {sum(big.values())} x264 files scoring Large x264 by size but under {model.d['lo_gbh']} GB/h "
              f"in {len(big)} titles {'relabeled' if args.apply else '(dry run)'} (at most {cap} a run)")
        if waiting:
            print(f"  {n}: up to {waiting} more wait past the cap of {cap}: run relabel-lo again for them")
    print(f"{total} file(s); journal: {journal.path if args.apply else '-'}  (undo: undo-labels JOURNAL --apply)")
    return 0


def hq_candidates(model, n, cli, app):
    """x264 files at or above hq_gbh GB/h, in Standard-profile titles, at any size (1.1.0, owner's call 22B: before,
    only files under the Large x264 size)"""
    profs = {p["id"]: p["name"] for p in cli.get("/qualityprofile")}
    items = cli.get("/movie" if app == "radarr" else "/series")
    # a low-quality group's file stays replaceable however big it is: the label would lift it from -10000 to 2450
    lq = {x.lower() for x in model.d["lq_groups"] + model.d["lq_soft"]}
    out = []
    for it, f in iter_files(cli, app, [i for i in items if variant_of(profs.get(i["qualityProfileId"], "")) is None]):
        g = (f.get("releaseGroup") or "").strip()
        if file_codec(f) != "x264" or g.upper() in ("LEGACY264HQ", "LEGACY264LO", "LEGACY265", "LEGACYREPLACE") or g.lower() in lq:
            continue
        # the label's format matches on the group alone: only a 1080p non-Remux file is what "HQ x264" means (a
        # 720p or 2160p file, or a Remux, would be lifted to the label's score and never upgraded)
        if not is_1080p_encode(f):
            continue
        size = f.get("size") or 0
        h = runtime_hours(f.get("mediaInfo"), it.get("runtime"))
        if not h or not size:
            continue
        gbh = size / 1e9 / h
        if gbh < model.d["hq_gbh"]:
            continue
        # also skip a file the app itself scores as low quality (LQ title formats, e.g. PiRaTeS non-WEB)
        ep = "/episodefile" if app == "sonarr" else "/moviefile"
        scored = cli.get(f"{ep}/{f['id']}") or {}
        if any(c["name"].startswith("LQ") for c in scored.get("customFormats") or []):
            continue
        out.append((it, f, g, gbh))
    return out


def cmd_relabel_hq(model, args):
    banner(model, "label-files high-bitrate")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    total = 0
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or not model.feat(n, "hq_label"):
            continue
        rows = hq_candidates(model, n, cli, app)
        done = 0
        for it, f, g, gbh in rows:
            if args.apply and write_label(cli, app, journal, n, f, "LEGACY264HQ", g, it):
                done += 1
        groups = collections.Counter(g or "(none)" for _, _, g, _ in rows)
        print(f"  {n}: {len(rows)} x264 files at or above {model.d['hq_gbh']} GB/h "
              f"{'-> relabeled ' + str(done) if args.apply else '(dry run)'}")
        print(f"     current groups: {', '.join(f'{k} {v}' for k, v in groups.most_common(10))}")
        for it, f, g, gbh in sorted(rows, key=lambda r: -r[3])[:8]:
            print(f"     {gbh:4.1f} GB/h  {(f.get('size') or 0) / 1024 ** 3:4.1f} GiB  {g or '(none)':12} {it['title']}")
        total += len(rows)
    print(f"{total} file(s); journal: {journal.path if args.apply else '-'}  (undo: undo-labels JOURNAL --apply)")
    return 0


def relabel_size_counts(model, n, app, files, items):
    """1.1.0 (owner's call 22B), read-only, for audit: (starved, hq) from the files the audit saw (snapshot_file
    rows; runtime from the title), with the commands' own filters (code review 1.1.0): Standard-profile titles only, a
    1080p x264 encode (no Remux), no low-quality group, and a count is None while its switch is off
    (features.lo_label, features.hq_label). starved: what relabel-lo's twin would label: an unknown named group's file
    sized like Large x264 but under lo_gbh GB/h, not a label already, not a Bluray file inside the lift. hq: what
    relabel-hq would label: any group's file at or above hq_gbh GB/h, at any size, not a label already. Both are an
    upper bound: the commands also ask the arr how each file scores. None when the library can't be built"""
    try:
        b = Builder(model, n)
        known = re.compile(b.group_alt(b.x264_known_groups()), re.I)
    except Exception:
        return None
    lo_on, hq_on = bool(model.feat(n, "lo_label")), bool(model.feat(n, "hq_label"))
    rt = {i.get("id"): i.get("runtime") for i in items or []}
    lim = model.d["large264"][app]
    lq = {x.lower() for x in model.d["lq_groups"] + model.d["lq_soft"]}
    hq_skip = ("LEGACY264HQ", "LEGACY264LO", "LEGACY265", "LEGACYREPLACE")
    starved = hq = 0
    for x in files or []:
        g, size = (x.get("group") or "").strip(), x.get("size") or 0
        h = (rt.get(x.get("item")) or 0) / 60
        if x.get("codec") != "x264" or x.get("res") != 1080 or x.get("remux") or not h or not size \
                or g.lower() in lq or variant_of(x.get("profile") or "") is not None:
            continue
        gbh, gib = size / 1e9 / h, size / 1024 ** 3
        lift = ((model.d.get("x264_size") or {}).get(app) or {}).get("lift")
        in_lift = x.get("src") == "bluray" and bool(lift) and lift[0] < gib <= lift[1]
        if lo_on and g and g.upper() not in LABEL_GROUPS and lim["min"] < gib <= lim["max"] \
                and gbh < model.d["lo_gbh"] and not known.search(g) and not in_lift:
            starved += 1
        if hq_on and g.upper() not in hq_skip and gbh >= model.d["hq_gbh"]:
            hq += 1
    return (starved if lo_on else None), (hq if hq_on else None)


RELABEL_TITLE_SHAPES = ("Title 2020 [Bluray-2160p][DV HDR10][h265]-{g}.mkv",
                        "Title 2020 [Bluray-2160p][DV HDR10][h265]-{g}",
                        "Title.2020.1080p.BluRay.x264-{g}", "Title.2020.1080p.BluRay.x264-{g}.mkv",
                        "Title (2020) {{1080p BluRay x264}}-{g}", "Title 2020 1080p BluRay x264 {g}")


def relabel_score_risk(cfs, old, new, app):
    """formats whose match would change if a file's group went from `old` to `new` (group conditions, and title
    conditions on a renamed file name ending in -GROUP). Empty = the relabel cannot change any score."""
    hit = []
    for c in cfs:
        for sp in c.get("specifications") or []:
            v = sval(sp)
            if not isinstance(v, str):
                continue
            try:
                if sp["implementation"] == "ReleaseGroupSpecification":
                    a, b = (bool(re.search(v, g, re.I)) for g in (old, new))
                elif sp["implementation"] == "ReleaseTitleSpecification":
                    # several file-name shapes: one shape missed a condition anchored at the end (-GROUP$)
                    a, b = ([bool(re.search(v, t.format(g=g), re.I)) for t in RELABEL_TITLE_SHAPES]
                            for g in (old, new))
                else:
                    continue
            except re.error:       # Python can't read this (.NET) regex: assume it may change the score
                hit.append(f"{c['name']} / {sp.get('name')} (regex not checkable here)")
                continue
            if a != b:
                hit.append(f"{c['name']} / {sp.get('name')}")
    return hit


def cmd_relabel_groups(model, args):
    """group_relabel: {"E": "Wrath"} - a group that tags its releases with something else. Refuses an instance where
    any format would score the file differently after the change (so a protected library's scores can't move)."""
    banner(model, "relabel-groups")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    for n, (cli, app, ver) in clients.items():
        mp = model.relabel_map(n)
        if not mp or not model.rename_ok(n):
            continue
        cfs = cli.get("/customformat")
        for old, new in mp.items():
            if tool_set_label(model, old) or tool_set_label(model, new):
                print(f"  {n}: '{old}' -> '{new}' SKIPPED: {replace_label(model)[1]} is the low score this tool sets "
                      "on purpose; group_relabel never changes it, nor gives it")
                continue
            risk = relabel_score_risk(cfs, old, new, app)
            if risk:
                print(f"  {n}: '{old}' -> '{new}' SKIPPED: these formats would score the files differently: "
                      f"{'; '.join(risk[:6])}")
                continue
            files = [(it, f) for it, f in iter_files(cli, app, cli.get("/movie" if app == "radarr" else "/series"))
                     if (f.get("releaseGroup") or "") == old]
            done = sum(1 for it, f in files if args.apply and write_label(cli, app, journal, n, f, new, old, it))
            print(f"  {n}: {len(files)} file(s) with group '{old}' -> '{new}' "
                  f"{'relabeled ' + str(done) if args.apply else '(dry run)'}; no format's match changes")
    print(f"journal: {journal.path if args.apply else '-'}  (undo: undo-labels JOURNAL --apply)")
    return 0


# ------------------------------------------------------------ Relabel… (To fix, "Release group stored wrong")
RELABEL_MAX = 200                     # files one confirm may relabel (the page asks for no more)
RELABEL_UNDERSTOOD = "I read the list: change the stored release group of these files"
RELABEL_GROUP_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,39}\Z")          # the group it becomes (a known group)
RELABEL_STORED_RX = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9._+ -]{0,59})?\Z")   # what is stored now ("" = nothing)
RELABEL_FILES_RX = re.compile(r"[1-9]\d{0,9}(?:,[1-9]\d{0,9})*\Z")               # --files: the ids the confirm page listed


def relabel_found(f):
    """the group a file's own name (or its stored "10bit-GROUP" label) says it is: group-audit's rule, or ''"""
    stored = (f.get("releaseGroup") or "").strip()
    pm = GROUP_PREFIXED.match(stored)
    if pm:
        return pm.group(1)
    m = GROUP_TAIL.search(os.path.basename(f.get("relativePath") or f.get("path") or ""))
    return m.group(1) if m else ""


def cmd_relabel_files(model, args):
    """the page's Relabel… for one To fix "Release group stored wrong" row: every file of one library whose stored
    group is --stored and whose name says --found (a group the tier data knows) gets --found as its stored group.
    Without --apply: a dry run (reads only). --apply needs --understood (the confirm's tick box) and stops at --max.
    Each file is read again right before its write (write_label: left alone if its group changed since) and
    journaled first (journals/labels-*.jsonl; undo: undo-labels JOURNAL --apply). Never on a protected library.
    --files: only these (1.2.8: the ones the confirm page listed), however many match now.
    With --page the last line is {"ok", "rows", "more", "summary", "journal"} for the page."""
    n, stored, found = args.library, args.stored, args.found
    if args.apply and not args.understood:
        die(f"relabel-files --apply needs --understood (the confirm page's tick box: \"{RELABEL_UNDERSTOOD}\"); "
            "nothing changed")
    if not RELABEL_GROUP_RX.match(found) or not RELABEL_STORED_RX.match(stored):
        die("relabel-files: --found is a group name, --stored a group name or empty")
    if found.lower() not in known_groups(model):
        die(f"relabel-files: {found} is not a group in the tier data")
    if stored.lower() == found.lower():
        die("relabel-files: --stored and --found are the same group")
    if tool_set_label(model, stored) or tool_set_label(model, found):
        die(f"relabel-files: {replace_label(model)[1]} is the low score this tool set on purpose ({TOOL_LABEL_WHY}); "
            "Relabel… never changes it")
    cap = max(1, min(int(args.max or RELABEL_MAX), RELABEL_MAX))
    only = getattr(args, "files", None)
    if only is not None:
        only = {int(x) for x in only.split(",")} if RELABEL_FILES_RX.match(only) else set()
        if not 0 < len(only) <= cap:
            die(f"relabel-files: --files is 1 to {cap} file ids, comma-separated; nothing changed")
    cfg = model.inst(n)
    if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
        die(f"relabel-files: {n} is not a Radarr or Sonarr library in the config")
    if model.protected(n):
        die(f"relabel-files: {n} is protected (Read only): its files' groups are never changed here")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf if args.page else sys.stdout):
        banner(model, "relabel-files")
    cli, app, ver = connect(model, [n])[n]
    files = [(it, f) for it, f in iter_files(cli, app, cli.get("/movie" if app == "radarr" else "/series"))
             if (f.get("releaseGroup") or "").strip() == stored and relabel_found(f).lower() == found.lower()
             and not tool_set_label(model, f.get("releaseGroup")) and (only is None or f.get("id") in only)]
    risk = relabel_score_risk(cli.get("/customformat") or [], stored, found, app)
    rows, done, gone, missing, stopped = [], 0, 0, 0, None
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    for it, f in files[:cap]:
        title = str(it.get("title") or "?") + (f" ({it['year']})" if it.get("year") else "")
        name = os.path.basename(f.get("relativePath") or f.get("path") or "")
        if args.apply:
            try:
                wrote = write_label(cli, app, journal, n, f, found, f.get("releaseGroup") or "", it)
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                if "HTTP 404" in str(e):        # deleted or replaced (an upgrade gives a new id) since the dry run
                    missing += 1
                    continue
                stopped = change_stopped(e)     # stop here; what was done stays journaled
                break
            if wrote:
                done += 1
            else:
                gone += 1
                continue
        rows.append({"id": f.get("id"), "title": title[:200], "file": name[:200], "from": stored, "to": found})
    more = max(0, len(files) - cap)
    summary = [f"{n}: {len(files)} file(s) stored as '{stored or '(nothing)'}', named …-{found}"]
    if risk:
        summary.append("these formats score them differently afterwards (the point of the fix): " + "; ".join(risk[:6]))
    if more:
        summary.append(f"{more} more than this confirm's cap of {cap}: run it again for the rest")
    if args.apply:
        summary.append(f"{done} relabeled" + (f"; {gone} left alone (their group changed since the dry run)"
                                              if gone else "")
                       + (f"; {missing} no longer exist" if missing else "")
                       + (f"; {len(only) - len(files)} left out (changed or gone since the list)" if len(files) < len(only or ())
                          else ""))
        if stopped:
            summary.append(f"stopped: {stopped}; the files before it stay relabeled")
    jname = os.path.basename(journal.path) if journal else None
    if args.page:
        print(json.dumps({"ok": stopped is None, "rows": rows, "more": more,
                          "summary": summary, "journal": jname}))
    else:
        for r in rows:
            print(f"  {r['title'][:40]:40} {r['file'][-50:]:50} {r['from'] or '(nothing)'} -> {r['to']}")
        for s in summary:
            print("  " + s)
        print(f"journal: {journal.path if journal else '-'}  (undo: undo-labels JOURNAL --apply)")
    return 1 if stopped else 0


RECOVER_ORDER = ("tigole", "prof", "sev", "sartre", "qxr", "taoe", "mid", "midweb", "trusted265", "compact", "compact2",
                 "megusta", "fallback")


def group_from_release(model, title):
    """the encoder/group a release name carries when the app couldn't parse one (e.g. "(1080p NF Webrip x265 10bit EAC3
    5.1 - Ainz)[TAoE]"): the first tier name found after the resolution token, encoders before release tags"""
    for part in (os.path.basename(title or ""), os.path.basename(os.path.dirname(title or ""))):
        mm = re.search(r"\b(?:480|576|720|1080|2160)p\b", part, re.I)
        if not mm:
            continue
        tail = part[mm.start():]
        for k in RECOVER_ORDER:
            for nm in (model.d["x265_tiers"].get(k) or {}).get("names", []):
                rx = r"(?<![A-Za-z0-9])" + re.escape(nm) + r"(?![A-Za-z0-9])"
                if re.search(rx, tail, 0 if nm == "Kira" else re.I):
                    return nm
    return None


HISTORY_TYPES = {"radarr": {"grabbed": 1, "downloadFolderImported": 3, "downloadFailed": 4, "movieFileDeleted": 6,
                            "movieFileRenamed": 8, "downloadIgnored": 9},
                 "sonarr": {"grabbed": 1, "seriesFolderImported": 2, "downloadFolderImported": 3, "downloadFailed": 4,
                            "episodeFileDeleted": 5, "episodeFileRenamed": 6, "downloadIgnored": 7}}


def history_since(cli, since, types, include="", drop=()):
    """/history/since, one call per event type: unfiltered, Sonarr's daily ~5,000 rename rows came back too (tens of
    thousands a week) and a 30-day read could time out into hours of retries. Both apps accept the
    type's name (checked live)."""
    out, seen = [], set()
    for t in types:
        path = f"/history/since?date={urllib.parse.quote(since)}&eventType={t}{include}"
        recs = (cli.get_slim(path, drop) if drop and hasattr(cli, "get_slim") else cli.get(path)) or []
        if isinstance(recs, dict):
            recs = recs.get("records") or []
        for r in recs:
            k = r.get("id")
            if k is not None and k in seen:
                continue
            seen.add(k)
            out.append(r)
    return out


def repair_recent_imports(model, clients, since, apply, journal, log=print):
    """Recent imports that score as nothing although they came from a tier group (e.g. a TAoE
    pack, +3250 at grab and +50 once imported, so an Efficient profile would have replaced it with a 2200 compact
    encode). Two shapes: (a) no group stored - the group is taken from the release name in the import history and set;
    (b) the group is stored (e.g. 'TAoE') but the file was named without it. Both are then renamed so the name carries
    the group and the tier format matches. -> number of files found (fixed when apply)"""
    found = 0
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or (model.inst(n) or {}).get("mode") not in ("tiered", "ladder", "addon"):
            continue
        b = Builder(model, n)
        tier_names = rank_formats(b, b.build())
        recs = history_since(cli, since, ["downloadFolderImported"])
        todo = collections.defaultdict(set)           # item id -> file ids to rename
        seen, its = set(), {}
        ep_path = "/episodefile" if app == "sonarr" else "/moviefile"
        for r in sorted(recs, key=lambda x: x.get("date") or "", reverse=True):
            if r.get("eventType") not in ("downloadFolderImported", 3):
                continue
            try:
                if app == "sonarr":
                    ep = cli.get(f"/episode/{r['episodeId']}") if r.get("episodeId") else None
                    fid, item = (ep or {}).get("episodeFileId"), r.get("seriesId") or (ep or {}).get("seriesId")
                else:
                    item = r.get("movieId")
                    fid = (next(iter(cli.get(f"/moviefile?movieId={item}") or []), None) or {}).get("id") \
                        if item else None
                if not fid or fid in seen:
                    continue
                seen.add(fid)
                f = cli.get(f"{ep_path}/{fid}") or {}        # scored: carries customFormats
            except RuntimeError as e:
                if "HTTP 404" not in str(e):
                    raise
                log(f"  {n}: skipped an import whose episode/movie/file is gone since ({str(e)[:80]})")
                continue
            d = r.get("data") or {}
            if d.get("importedPath") and f.get("path") and d["importedPath"] != f["path"]:
                continue        # the title's file was replaced since this import: the release name isn't its name
            g = (f.get("releaseGroup") or "").strip()
            base = os.path.basename(f.get("relativePath") or "")
            if not g:
                if file_codec(f) != "x265":
                    continue    # the recovered names are x265 tier groups: never put one on an x264 or unknown file
                for t in (r.get("sourceTitle"), d.get("droppedPath"), d.get("importedPath")):
                    g = g or group_from_release(model, t)
                if not g:
                    continue
                found += 1
                log(f"  {n}: '{base[:70]}' -> group {g} + rename")
                if apply and write_label(cli, app, journal, n, f, g, "", _replabel_item(cli, app, f, its)):
                    todo[item].add(fid)
            elif tier_names and file_misscored(model, tier_names, f)[0] and \
                    not re.search(r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])", base, re.I):
                found += 1
                log(f"  {n}: '{base[:70]}' (group {g}, not in the name) -> rename")
                if apply:
                    todo[item].add(fid)
        for item, files in todo.items():
            files = rename_keep_held(model, cli, app, item, files, log)
            if not files:
                continue
            body = {"name": "RenameFiles", "files": sorted(files)}
            body["seriesId" if app == "sonarr" else "movieId"] = item
            journaled_write(cli, journal, n, "POST", "/command", body, journal_summary(body))
    return found


def cmd_repair_imports(model, args):
    banner(model, "repair-imports")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    since = (utcnow() - datetime.timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    k = repair_recent_imports(model, clients, since, args.apply, journal)
    print(f"{k} file(s) {'fixed (relabel/rename sent)' if args.apply else 'to fix (dry run; add --apply)'}; imports since {since}"
          f"{'; journal: ' + journal.path if args.apply else ''}")
    return 0


# ================================================================= mislabeled Remux (repair-quality)
# Radarr's import reads the MKV's embedded title tag (AugmentQualityFromMediaInfo) and trusts it: an encode made from a
# Remux often keeps the source's title ("…1080p.BluRay.TrueHD.h264.Remux-…"), so a BluRay x265 encode is imported as
# Remux-1080p although its grab, release title and file name all say BluRay. Detection reads the files themselves
# (/moviefile, /episodefile); repair-quality sets the quality alone through the arr's file editor, then renames those
# files. Every rule below prefers missing a mislabeled file to flagging a real Remux.
REMUX_WORD_RX = re.compile(r"(?<![A-Za-z0-9])remux(?![A-Za-z0-9])", re.I)
# the arr names the video codec after the encoder library MediaInfo read ("Writing library"): only an encode has one.
# An untouched Blu-ray stream reads h264 / AVC / h265 / HEVC / VC-1 / MPEG-2, so h265 alone is never taken as an encode
# (a UHD Remux is untouched HEVC and reads h265)
REMUX_ENCODE_CODECS = ("x264", "x265")
REMUX_UNTOUCHED_RX = re.compile(r"^(h\.?264|avc1?|h\.?265|hevc|vc-?1|mpeg-?2(video)?)\Z", re.I)
# WEB as a source only where a release name puts it: WEB-DL / WEBDL, or a bare WEB next to the resolution or after a
# streaming service's tag. Never a bare "Web" anywhere (a title: "Charlottes.Web.2006.1080p.BluRay…"), and a name that
# says BluRay is Bluray whatever else it holds (REMUX_BLURAY_RX is checked first)
REMUX_WEBDL_RX = re.compile(r"(?<![A-Za-z0-9])web[ ._-]?dl(?![A-Za-z0-9])"
                            r"|(?<![A-Za-z0-9])\d{3,4}p[ ._-]web(?![A-Za-z0-9])"
                            r"|(?<![A-Za-z0-9])web[ ._-]\d{3,4}p(?![A-Za-z0-9])"
                            r"|(?<![A-Za-z0-9])(?:amzn|nf|dsnp|hmax|max|atvp|hulu|pcok|pmtp|stan|it)[ ._-]web"
                            r"(?![A-Za-z0-9])", re.I)
REMUX_BLURAY_RX = re.compile(r"(?<![A-Za-z0-9])(?:blu[ ._-]?ray|bdrip|brrip|bdremux)(?![A-Za-z0-9])", re.I)
REMUX_WEBRIP_RX = re.compile(r"(?<![A-Za-z0-9])web[ ._-]?rip(?![A-Za-z0-9])", re.I)


def quality_repair_libraries(model):
    """quality_repair.rename_only_libraries: protect-mode libraries with "rename": true the owner opted in"""
    qr = model.c.get("quality_repair")
    return list((qr or {}).get("rename_only_libraries") or []) if isinstance(qr, dict) else []


def quality_repair_writable(model, n):
    """(True, "") when repair-quality may set a file's quality in this library; else (False, why it reports only).
    Managed libraries: yes. Protect mode: no, unless it takes renames ("rename": true) and the owner listed it in
    quality_repair.rename_only_libraries. A library not in the config: never."""
    if model.inst(n) is None:
        return False, "not in the config (Read only): report only"
    if not model.protected(n):
        return True, ""
    if model.rename_ok(n) and n in quality_repair_libraries(model):
        return True, ""
    if model.rename_ok(n):
        return False, "rename-only (protected): report only, unless quality_repair.rename_only_libraries lists it"
    return False, "protected (Read only): report only"


def _remux_source_names(f):
    """the names that say where a file came from: the release (sceneName) and the file as downloaded
    (originalFilePath). Never relativePath: the arr builds that name itself, from the quality it decided on."""
    return [str(x) for x in (f.get("sceneName"), f.get("originalFilePath")) if isinstance(x, str) and x.strip()]


def _is_remux_quality(q):
    qq = (q or {}).get("quality") or {}
    return (str(qq.get("modifier") or "").lower() == "remux" or str(qq.get("source") or "") == "blurayRaw"
            or bool(REMUX_WORD_RX.search(str(qq.get("name") or ""))))


def _remux_resolution(f):
    qq = (f.get("quality") or {}).get("quality") or {}
    r = qq.get("resolution")
    if r in (1080, 2160):
        return r
    m = re.search(r"(1080|2160)p", str(qq.get("name") or ""))
    return int(m.group(1)) if m else None


def x264_encode_groups(model):
    """every group name in the x264 encode lists (Blu-ray, web, scene and extra), lower case"""
    out = set()
    for v in (model.d.get("x264_groups") or {}).values():
        if isinstance(v, list):
            out |= {str(x).lower() for x in v}
    return out


def remux_mislabel(model, f, x264_groups=None):
    """None, or {"to": the quality name it should be, "why": [reasons]} for a file the arr holds as a Remux (1080p or
    2160p) that is an encode. Flagged when any of these holds:
      - its video codec is x264 / x265 (an encoder library: a Remux is never re-encoded), unless the source names say
        Remux and the codec is x264 (a few Blu-rays were mastered with x264);
      - a source name is known and none says Remux, unless the codec reads untouched (an untouched stream named
        "BluRay" is most likely a Remux with a short name); when the codec wasn't read, only with the group below.
        With no sceneName and no originalFilePath nothing is known: missing data alone never flags a file.
    The release group (an x265 tier or an x264 encode list) is added as a reason, never a reason on its own: those
    groups make Remuxes too. The quality it should be: Bluray-<res>, or WEBDL / WEBRip-<res> when a source name says
    WEB (and not BluRay)."""
    if not _is_remux_quality(f.get("quality")):
        return None
    res = _remux_resolution(f)
    if res is None:
        return None
    codec = str((f.get("mediaInfo") or {}).get("videoCodec") or "").strip()
    names = _remux_source_names(f)
    named_remux = any(REMUX_WORD_RX.search(x) for x in names)
    untouched = bool(REMUX_UNTOUCHED_RX.match(codec))
    group = str(f.get("releaseGroup") or "").strip()
    gwhy = ""
    if group:
        tr = tier_rank_of_group(model, group)
        if tr:
            gwhy = f"{group} is an x265 encoder ({tier_rank_name(model, tr[0])})"
        elif group.lower() in (x264_groups if x264_groups is not None else x264_encode_groups(model)):
            gwhy = f"{group} is an x264 encode group"
    why = []
    # what can flag a file on its own: the codec reads as an encoder library, or a known source name that doesn't say
    # Remux on a stream that doesn't read untouched. When the codec wasn't read (no media info), a name without
    # "Remux" needs the group to back it. The group alone never flags a file: groups that make encodes also make
    # Remuxes, and a file imported from disk has no names to tell them apart
    if codec.lower() in REMUX_ENCODE_CODECS and not (codec.lower() == "x264" and named_remux):
        why.append(f"the video was encoded with {codec.lower()} (a Remux is never re-encoded)")
    if names and not named_remux and not untouched and (codec or gwhy):
        why.append(f"the release name doesn't say Remux: {os.path.basename(names[0])[:120]}")
    if not why:
        return None
    if gwhy:
        why.append(gwhy)
    src = "Bluray"
    if any(REMUX_BLURAY_RX.search(x) for x in names):
        src = "Bluray"
    elif any(REMUX_WEBRIP_RX.search(x) for x in names):
        src = "WEBRip"
    elif any(REMUX_WEBDL_RX.search(x) for x in names):
        src = "WEBDL"
    return {"to": f"{src}-{res}p", "why": why}


def remux_row(model, n, app, title, item_id, f, x264_groups=None):
    """a mismatches / repair-quality row for one file, or None"""
    hit = remux_mislabel(model, f, x264_groups)
    if not hit:
        return None
    return {"instance": n, "title": str(title or "?")[:200], "item": item_id, "file": f.get("id"),
            "season": f.get("seasonNumber") if app == "sonarr" else None,
            "name": os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200],
            "quality": str(((f.get("quality") or {}).get("quality") or {}).get("name") or "?"),
            "to": hit["to"], "why": hit["why"]}


def mislabeled_remux_files(model, n, cli, app, items=None):
    """every file of one library held as a Remux that is an encode. The files are read from /moviefile (200 movies a
    call) and /episodefile, never from the movie list's own copy; items (titles and ids) may be passed in."""
    items = items if items is not None else cli.get("/movie" if app == "radarr" else "/series") or []
    groups = x264_encode_groups(model)
    rows = []
    if app == "radarr":
        names = {it["id"]: (str(it.get("title") or "?") + (f" ({it['year']})" if it.get("year") else ""))
                 for it in items if it.get("id") is not None}
        ids = [it["id"] for it in items if it.get("id") is not None and _remux_candidate(it)]
        for f in scored_movie_files(cli, ids).values():
            r = remux_row(model, n, app, names.get(f.get("movieId")), f.get("movieId"), f, groups)
            if r:
                rows.append(r)
    else:
        for it in items:
            if it.get("id") is None:
                continue
            for f in cli.get(f"/episodefile?seriesId={it['id']}") or []:
                r = remux_row(model, n, app, it.get("title"), it["id"], f, groups)
                if r:
                    rows.append(r)
    return rows


def recent_mislabeled_remux(model, n, cli, app, since, log=print):
    """the files imported since `since` (the import history, read as repair_recent_imports reads it) that the arr
    holds as a Remux and are encodes: what the sweep checks after each batch"""
    rows, seen, groups = [], set(), x264_encode_groups(model)
    ep_path = "/episodefile" if app == "sonarr" else "/moviefile"
    for r in history_since(cli, since, ["downloadFolderImported"]):
        if r.get("eventType") not in ("downloadFolderImported", 3):
            continue
        try:
            if app == "sonarr":
                ep = cli.get(f"/episode/{r['episodeId']}") if r.get("episodeId") else None
                fid, item = (ep or {}).get("episodeFileId"), r.get("seriesId") or (ep or {}).get("seriesId")
            else:
                item = r.get("movieId")
                fid = (next(iter(cli.get(f"/moviefile?movieId={item}") or []), None) or {}).get("id") if item else None
            if not fid or fid in seen:
                continue
            seen.add(fid)
            f = cli.get(f"{ep_path}/{fid}") or {}
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            log(f"  {n}: skipped an import whose episode/movie/file is gone since ({str(e)[:80]})")
            continue
        d = r.get("data") or {}
        if d.get("importedPath") and f.get("path") and d["importedPath"] != f["path"]:
            continue            # the title's file was replaced since this import
        row = remux_row(model, n, app, os.path.basename(str(f.get("relativePath") or ""))[:120] or r.get("sourceTitle"),
                        item, f, groups)
        if row:
            rows.append(row)
    return rows


def quality_by_name(cli):
    """{quality name: the arr's own quality object} from /qualitydefinition"""
    out = {}
    for qd in cli.get("/qualitydefinition") or []:
        q = (qd or {}).get("quality") or {}
        if isinstance(q.get("name"), str):
            out[q["name"]] = {k: v for k, v in q.items() if k in QUALITY_KEYS}
    return out


def repair_quality_write(model, n, cli, app, rows, journal, log=print):
    """set each row's file to the quality it should be (quality only, its revision kept), each file read again right
    before and left alone when it changed since the dry run; then rename only those files. -> files changed"""
    ok, why = quality_repair_writable(model, n)
    if not ok:
        log(f"  {n}: {why}")
        return 0
    quals = quality_by_name(cli)
    groups = x264_encode_groups(model)
    todo = collections.defaultdict(set)
    done = 0
    try:
        done = _repair_quality_edits(model, n, cli, app, rows, journal, quals, groups, todo, log)
    finally:
        # the files already set get their new names even when a later edit failed: a re-run no longer lists them
        # (they aren't held as Remux any more), so this is their only rename
        for item, files in todo.items():
            if item is None:
                continue
            files = rename_keep_held(model, cli, app, item, files, log)
            if not files:
                continue
            body = {"name": "RenameFiles", "files": sorted(files)}
            body["seriesId" if app == "sonarr" else "movieId"] = item
            journaled_write(cli, journal, n, "POST", "/command", body, journal_summary(body))
    return done


REPAIR_CHANGE = "the quality change"         # repair_quality_page finds the line that stopped a run by these words
REPAIR_READ = "this file's quality"          # or by these, when the read before the change failed


def _repair_quality_edits(model, n, cli, app, rows, journal, quals, groups, todo, log):
    """repair_quality_write's edits, one file at a time; each file set is added to todo (item -> file ids) as soon as
    its edit is accepted. An edit the arr refuses stops the run (the caller still renames what was set). -> files set"""
    path, key = QUALITY_EDITOR[app]
    ep = "/episodefile" if app == "sonarr" else "/moviefile"
    done, its = 0, {}
    for r in rows:
        q = quals.get(r["to"])
        if not q:
            log(f"  {n}: {r['name'][:70]}: Radarr/Sonarr has no quality named {r['to']}; left alone")
            continue
        try:
            f = cli.get(f"{ep}/{r['file']}") or {}
            it = _replabel_item(cli, app, f, its)            # for the journal: who it was (its Undo asks)
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            if "HTTP 404" not in str(e):
                log(f"  {n}: {r['name'][:70]}: {read_stopped(e, REPAIR_READ)}; stopped here")
                break
            log(f"  {n}: {r['name'][:70]}: the file is gone since; left alone")
            continue
        hit = remux_mislabel(model, f, groups)
        if not hit or hit["to"] != r["to"]:
            log(f"  {n}: {r['name'][:70]}: changed since the dry run; left alone")
            continue
        old = f.get("quality") or {}
        new = {"quality": q, "revision": {k: v for k, v in (old.get("revision") or {}).items()
                                          if k in QUALITY_REVISION_KEYS}}
        body = {key: [f["id"]], "quality": new}
        try:
            journaled_write(cli, journal, n, "PUT", path, body, body, {"quality": old}, file=f["id"], item=r["item"],
                            **{"title": str(r.get("title") or "").strip("?")[:200],
                               **journal_who(app, it, f)})
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            log(f"  {n}: {r['name'][:70]}: {change_stopped(e, REPAIR_CHANGE)}; stopped here")
            break
        item = f.get("movieId") if app == "radarr" else f.get("seriesId")
        todo[item if item is not None else r["item"]].add(f["id"])
        done += 1
    return done


def repair_quality_recent(model, clients, since, apply, journal, log=print):
    """the sweep's check after each batch: recent imports held as a Remux that are encodes, fixed only with apply
    (sweep.repair_quality, off by default). -> (found, set): set counts only the files whose quality the arr took"""
    found = fixed = 0
    for n, (cli, app, ver) in clients.items():
        rows = recent_mislabeled_remux(model, n, cli, app, since, log)
        found += len(rows)
        for r in rows:
            log(f"  {n}: '{r['name'][:70]}' held as {r['quality']}, should be {r['to']}: {'; '.join(r['why'])}")
        if apply and rows and quality_repair_writable(model, n)[0]:
            fixed += repair_quality_write(model, n, cli, app, rows, journal, log) or 0
    return found, fixed


# The page's Fix the label… (To fix → Encodes the arr holds as Remux, 1.0.7): repair-quality's own write
# (repair_quality_write: the file editor's quality-only shape, each file read again right before, then RenameFiles for
# the files set) for the files of the To fix rows, --file=LIB:FILE:QUALITY (as the audit saw them), behind a confirm
# with a tick box (--understood), at most REMUX_LABEL_MAX files a press. Library rule unchanged
# (quality_repair_writable). Journal quality-….jsonl; undo: repair-quality --undo JOURNAL (the page's Undo this run…).
REMUX_LABEL_MAX = 200
REMUX_LABEL_UNDERSTOOD = "I read the list: set the quality label of these files and rename them"
REMUX_LABEL_FILE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):([1-9]\d{0,9}):((?:Bluray|WEBDL|WEBRip)-"
                                 r"(?:1080|2160)p)\Z")


def repair_quality_page(model, args):
    """repair-quality for the page: only the --file files, each still held as a Remux that is an encode with the same
    quality to set (remux_mislabel, read now); a file that changed since the audit is left alone and said why. Without
    --apply a dry run; --apply needs --understood. The last line is JSON: rows, refused, more, summary, journal"""
    if args.apply and not getattr(args, "understood", False):
        die(f"repair-quality --page --apply needs --understood (the confirm page's tick box: "
            f"\"{REMUX_LABEL_UNDERSTOOD}\"); nothing changed")
    picks = []
    for x in getattr(args, "file", None) or []:
        m = REMUX_LABEL_FILE_RX.match(str(x))
        if not m or ".." in m.group(1):
            die("repair-quality: --file is LIBRARY:FILE_ID:QUALITY (Bluray-1080p, WEBDL-2160p, …)")
        p = (m.group(1), int(m.group(2)), m.group(3))
        if p[:2] not in {q[:2] for q in picks}:
            picks.append(p)
    if not picks:
        die("repair-quality --page needs --file")
    if len(picks) > REMUX_LABEL_MAX:
        die(f"repair-quality: at most {REMUX_LABEL_MAX} files at once ({len(picks)} asked); nothing changed")
    cap = max(1, min(int(getattr(args, "max", None) or REMUX_LABEL_MAX), REMUX_LABEL_MAX))
    libs = sorted({p[0] for p in picks})
    for n in libs:
        cfg = model.inst(n)
        if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
            die(f"repair-quality: {n} is not a Radarr or Sonarr library in the config")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        banner(model, "repair-quality")
        clients = connect(model, libs)
    journal = Journal(state_path(model, "journals", f"quality-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    rows, refused, more, done, stopped, log = [], [], 0, 0, None, []
    groups = x264_encode_groups(model)
    for n, (cli, app, ver) in sorted(clients.items()):
        ok, why = quality_repair_writable(model, n)
        titles = {}
        todo = []
        for ln, fid, to in picks:
            if ln != n:
                continue
            try:
                f = _reslabel_read(cli, app, fid)
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                if not (args.apply and (done or stopped)):
                    raise                            # nothing sent yet: the error as it is
                stopped = stopped or read_stopped(e)     # an earlier library's files stay in the report
                break
            if f is None:
                refused.append({"library": n, "file": fid, "title": "?", "name": "",
                                "why": "no longer in Radarr/Sonarr (deleted or replaced since the audit)"})
                continue
            title, item = _reslabel_title(cli, app, f, titles)
            row = remux_row(model, n, app, title, item, f, groups)
            if row is None or row["to"] != to:
                refused.append({"library": n, "file": fid, "title": title,
                                "name": os.path.basename(str(f.get("relativePath") or ""))[:200],
                                "why": "changed since the audit (its label, or what its names say): left as it is"})
                continue
            if not ok:
                refused.append(dict(row, library=n, why=why))
                continue
            if len(rows) >= cap:
                more += 1
                continue
            row = dict(row, library=n, why="; ".join(row["why"]))
            rows.append(row)
            todo.append(row)
        if args.apply and todo and not stopped:
            # repair-quality's own write: each file read again right before (left alone when it changed), then the
            # files set are renamed; an edit the arr refuses stops the run
            got = repair_quality_write(model, n, cli, app, todo, journal, log=log.append)
            done += got or 0
            stopped = next((redact(str(x))[:300] for x in log if REPAIR_CHANGE in str(x) or
                            f"{REPAIR_READ} {READ_STOPPED}" in str(x)), None)
    summary = [f"{len(rows) + more} file(s) held as Remux that are encodes can be fixed"
               + (f"; {len(refused)} left as they are (said why)" if refused else "")]
    if more:
        summary.append(f"{more} more than this press's cap of {cap}: press again for the rest")
    if args.apply:
        summary.append(f"{done} set to their quality and renamed"
                       + (f"; {len(rows) - done} " + ("not set" if stopped else "left alone (changed since the list)")
                          if len(rows) > done else ""))
        if stopped:
            summary.append(f"stopped: {stopped}")
    jname = os.path.basename(journal.path) if journal and os.path.exists(journal.path) else None
    keep = ("library", "file", "item", "title", "name", "quality", "to", "why")
    print(json.dumps({"ok": stopped is None, "rows": [{k: r.get(k) for k in keep} for r in rows],
                      "refused": [{k: r.get(k) for k in keep if k in r} for r in refused[:REMUX_LABEL_MAX]],
                      "more": more, "summary": summary, "journal": jname}))
    return 1 if stopped else 0


def cmd_repair_quality(model, args):
    if getattr(args, "undo", None):
        # the page's Undo this run… (--page: a JSON line last, --apply needs --understood); the plain CLI unchanged
        if not getattr(args, "page", False):
            banner(model, "repair-quality")
        return undo_page(args, lambda: repair_quality_undo(model, args))
    if getattr(args, "page", False) or getattr(args, "file", None):
        return repair_quality_page(model, args)
    banner(model, "repair-quality")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"quality-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    total, fixed, report_only = 0, 0, 0
    for n, (cli, app, ver) in clients.items():
        rows = mislabeled_remux_files(model, n, cli, app)
        ok, why = quality_repair_writable(model, n)
        if not ok:
            report_only += len(rows)
        print(f"\n===== {n}: {len(rows)} file(s) held as Remux that are encodes" + (f"  [{why}]" if not ok else ""))
        for r in rows:
            print(f"  {r['title'][:40]:40} {r['name'][-60:]:60} {r['quality']} -> {r['to']}")
            for w in r["why"]:
                print(f"      because {w}")
        total += len(rows) if ok else 0
        if args.apply and rows and ok:
            fixed += repair_quality_write(model, n, cli, app, rows, journal)
    if args.apply:
        print(f"\n{fixed} of {total} file(s) set to their quality and renamed"
              + (f"; {report_only} more in report-only libraries" if report_only else "")
              + f"; journal: {journal.path}\nundo: repair-quality --undo {journal.path} (dry run), then add --apply")
    else:
        print(f"\n{total} file(s) to fix (dry run: nothing was sent; add --apply)"
              + (f"; {report_only} more in report-only libraries, left as they are" if report_only else ""))
    return 0


def repair_quality_undo(model, args):
    """put back the quality a repair-quality run replaced, for each file still as the run left it, then rename them"""
    rows = before_rebuild(model, undo_journal(args.undo))
    rows = [r for r in rows if r.get("method") == "PUT" and r.get("path") in QUALITY_EDITOR_PATHS
            and not str(r.get("kind") or "").startswith(RESLABEL_KIND)       # fix-resolution-label has its own undo
            and r.get("phase") in ("ok", "unknown") and isinstance(r.get("old"), dict)
            and isinstance(r.get("body"), dict) and (not args.only or r.get("instance") in args.only)]
    if not rows:
        print("nothing to undo in this journal (no applied quality change)")
        return 0
    clients, lost = undo_connect(model, rows)
    journal = Journal(state_path(model, "journals", f"quality-undo-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply \
        else None
    k, changed, gone, ronly, over, other, its = 0, 0, 0, 0, 0, 0, collections.defaultdict(dict)
    todo = collections.defaultdict(lambda: collections.defaultdict(set))
    seen = set()                # a file the journal holds twice (a daily sweep journal) is looked at once: its last row
    for r in reversed(rows):
        n = r["instance"]
        if n not in clients:
            continue
        cli, app, ver = clients[n]
        path, key = QUALITY_EDITOR[app]
        ids = r["body"].get(key) or []
        old = r["old"].get("quality")
        new = r["body"].get("quality") or {}
        if r["path"] != path or len(ids) != 1 or not isinstance(old, dict):
            continue
        fid = ids[0]
        if (n, fid) in seen:
            continue
        seen.add((n, fid))
        ep = "/episodefile" if app == "sonarr" else "/moviefile"
        try:
            f = cli.get(f"{ep}/{fid}") or {}
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            gone += 1
            continue
        if ((f.get("quality") or {}).get("quality") or {}).get("id") != (new.get("quality") or {}).get("id"):
            changed += 1                     # changed since (an upgrade, or by hand): it stays
            continue
        why = undo_other_title(cli, app, r, f, its[n])
        if why:
            other += 1
            print(f"  {n}: {r.get('title') or f'file {fid}'}: left alone: {why}")
            continue
        ok, why = quality_repair_writable(model, n)
        if ok and getattr(args, "page", False) and k >= REMUX_LABEL_MAX:
            over += 1                        # the page's undo: at most REMUX_LABEL_MAX a run, the rest counted
            continue
        if ok:
            k += 1
            undo_row(os.path.basename(str(f.get("relativePath") or ""))[-120:] or f"file {fid}", f"quality ({n})",
                     (new.get("quality") or {}).get("name"), (old.get("quality") or {}).get("name"))
        else:
            ronly += 1
        print(f"  {n}: {os.path.basename(str(f.get('relativePath') or ''))[-70:]}  "
              f"{(new.get('quality') or {}).get('name')} -> {(old.get('quality') or {}).get('name')}"
              + ("" if ok else f"  [{why}]"))
        if args.apply and ok:
            body = {key: [fid], "quality": {
                "quality": {kk: vv for kk, vv in (old.get("quality") or {}).items() if kk in QUALITY_KEYS},
                "revision": {kk: vv for kk, vv in (old.get("revision") or {}).items() if kk in QUALITY_REVISION_KEYS}}}
            journaled_write(cli, journal, n, "PUT", path, body, body, {"quality": f.get("quality")}, file=fid,
                            undo_of=os.path.basename(args.undo))
            item = f.get("movieId") if app == "radarr" else f.get("seriesId")
            if item is not None:
                todo[n][item].add(fid)
    for n, items in todo.items():
        cli, app, ver = clients[n]
        for item, files in items.items():
            files = rename_keep_held(model, cli, app, item, files)
            if not files:
                continue
            body = {"name": "RenameFiles", "files": sorted(files)}
            body["seriesId" if app == "sonarr" else "movieId"] = item
            journaled_write(cli, journal, n, "POST", "/command", body, journal_summary(body))
    print(f"{k} file(s) {'put back and renamed' if args.apply else 'would be put back (dry run; add --apply)'}"
          + lost
          + (f"; {ronly} report only (the library takes no quality change now)" if ronly else "")
          + (f"; {over} more than this run's cap of {REMUX_LABEL_MAX}: undo again for the rest" if over else "")
          + (f"; {changed} left alone (changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist" if gone else "")
          + (f"; journal: {journal.path}" if journal else ""))
    return 0


# ================================================================= fix-resolution-label (To fix → 4K HDR: Set to 1080p…)
# A file the arr holds as 2160p whose measured video is smaller (a 1920x800 encode imported as Bluray-2160p): the arr
# counts it as 4K, so the profile's cutoff and upgrades misbehave. fix-resolution-label sets the label alone to the same
# source at the measured resolution (measured_res's rules), through the file editor's one exact shape
# (quality_editor_refusal, unchanged): nothing else, no rename, no search. Its own journal kind (res-label-…jsonl,
# kind RESLABEL_KIND) and its own undo (--undo JOURNAL); repair-quality's undo leaves these rows alone. The library
# rule is repair-quality's (quality_repair_writable). The page's Set to 1080p… runs it with --page and the files of
# the To fix rows (--file=LIB:FILE:QUALITY:WxH, what the 4K HDR check saw), a confirm with a tick box (--understood)
RESLABEL_MAX = 200                    # files one press may set (the page passes no more; arrtool refuses more)
RESLABEL_UNDERSTOOD = "I read the list: set the quality label of these files"
RESLABEL_KIND = "resolution-label"
RESLABEL_FILE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):([1-9]\d{0,9}):([1-9]\d{0,5}):"
                              r"([1-9]\d{1,4}x[1-9]\d{1,4})\Z")
RESLABEL_LIST = 200                   # rows the page's JSON lists (the cap: every row it would set)


def reslabel_video(f):
    """a file's measured frame as "WxH" from the arr's media info, or "" when it has none"""
    v = str((f.get("mediaInfo") or {}).get("resolution") or "").strip()
    return v if re.match(r"^\d{1,5}x\d{1,5}\Z", v) else ""


def reslabel_target(f, quals):
    """(the arr's own quality object to set, "") for a file labeled 2160p whose measured video is smaller: the same
    source (and modifier) at the measured resolution (measured_res: w>=1800 or h>=1000 -> 1080p; w>=1200 or h>=700 ->
    720p; else 480p), looked up in the arr's quality list (quals); else (None, why it is left as it is). Never upward,
    never a 4K-sized frame, never a file without a measured resolution, never a guess between two qualities."""
    q = (f.get("quality") or {}).get("quality") or {}
    lab = q.get("resolution")
    if not isinstance(lab, int) or isinstance(lab, bool) or lab < 2160:
        return None, f"not labeled 2160p (it is {q.get('name') or '?'})"
    v = reslabel_video(f)
    if not v:
        return None, "Radarr/Sonarr has no measured resolution for it (no media info yet): left as it is"
    res = measured_res(f.get("mediaInfo"))
    if res >= 2160:
        return None, f"the video is {v}, a 4K frame: its 2160p label is right"
    if res >= lab:
        return None, "never relabeled upward"
    src, mod = q.get("source"), str(q.get("modifier") or "none")
    hits = [x for x in quals if isinstance(x, dict) and x.get("source") == src and x.get("resolution") == res
            and str(x.get("modifier") or "none") == mod and isinstance(x.get("id"), int)]
    if not hits:
        return None, f"Radarr/Sonarr has no {q.get('name') or '?'} quality at {res}p (same source): left as it is"
    if len(hits) > 1:
        return None, (f"Radarr/Sonarr has more than one quality for that source at {res}p "
                      f"({', '.join(str(x.get('name')) for x in hits[:3])}): left as it is")
    return {k: v_ for k, v_ in hits[0].items() if k in QUALITY_KEYS}, ""


def _reslabel_quality(q):
    """a quality object as the journal keeps it: {quality: the quality's own keys, revision: its keys}, nothing else"""
    q = q if isinstance(q, dict) else {}
    return {"quality": {k: v for k, v in (q.get("quality") or {}).items() if k in QUALITY_KEYS},
            "revision": {k: v for k, v in (q.get("revision") or {}).items() if k in QUALITY_REVISION_KEYS}}


def _reslabel_title(cli, app, f, cache):
    """the title a file belongs to, for the list and the journal ("Movie (2010)", "Series S01")"""
    item = f.get("movieId") if app == "radarr" else f.get("seriesId")
    if not isinstance(item, int) or isinstance(item, bool) or item <= 0:
        return "?", None
    return _replabel_title(app, _replabel_item(cli, app, f, cache), f), item


def _reslabel_read(cli, app, fid):
    """the file record now, or None when the arr answers 404 (deleted, or replaced: an upgrade gives a new id)"""
    try:
        return cli.get(f"{'/episodefile' if app == 'sonarr' else '/moviefile'}/{fid}") or {}
    except RuntimeError as e:
        if "HTTP 404" not in str(e):
            raise
        return None


def _reslabel_same(f, fid, qid, video):
    """the file is still as the list saw it: the same id, the same label and the same measured frame"""
    return (isinstance(f, dict) and f.get("id") == fid and
            ((f.get("quality") or {}).get("quality") or {}).get("id") == qid and reslabel_video(f) == video)


READ_STOPPED = "couldn't be read, so nothing was sent for it"


def read_stopped(e, what="a file"):
    """what stopped a run at the read before a write, for its summary (1.2.10, H2-3 and H5-2). Nothing was sent for that
    file, so neither "refused a change" nor "may be done" (change_stopped); the files set before it stay in the report"""
    return f"{what} {READ_STOPPED} ({redact(str(e) or type(e).__name__)[:160]})"


def cmd_fix_resolution_label(model, args):
    """files labeled 2160p whose measured video is smaller get the label of the same source at the measured
    resolution. --file=LIB:FILE:QUALITY:WxH (the page: the To fix rows' files, as the 4K HDR check saw them; a file
    whose label or frame differs now is left alone), else every such file of the libraries (--only). Without --apply:
    a dry run (reads only). --apply needs --understood (the confirm's tick box), stops at RESLABEL_MAX files, reads
    each file again right before its write and journals first (journals/res-label-….jsonl; undo: --undo JOURNAL).
    Libraries: repair-quality's rule (quality_repair_writable). With --page the last line is JSON for the page."""
    if getattr(args, "undo", None):
        # the page's Undo this run… (--page: a JSON line last, --apply needs --understood); the plain CLI unchanged
        return undo_page(args, lambda: reslabel_undo(model, args))
    if args.apply and not args.understood:
        die(f"fix-resolution-label --apply needs --understood (the confirm page's tick box: \"{RESLABEL_UNDERSTOOD}\"); "
            "nothing changed")
    picks = []
    for x in getattr(args, "file", None) or []:
        m = RESLABEL_FILE_RX.match(str(x))
        if not m or ".." in m.group(1):
            die("fix-resolution-label: --file is LIBRARY:FILE_ID:QUALITY_ID:WIDTHxHEIGHT")
        p = (m.group(1), int(m.group(2)), int(m.group(3)), m.group(4))
        if p[:2] not in {q[:2] for q in picks}:
            picks.append(p)
    if len(picks) > RESLABEL_MAX:
        die(f"fix-resolution-label: at most {RESLABEL_MAX} files at once ({len(picks)} asked); nothing changed")
    cap = max(1, min(int(getattr(args, "max", None) or RESLABEL_MAX), RESLABEL_MAX))
    libs = sorted({p[0] for p in picks}) if picks else list(args.only or [])
    for n in libs:
        cfg = model.inst(n)
        if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
            die(f"fix-resolution-label: {n} is not a Radarr or Sonarr library in the config")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf if args.page else sys.stdout):
        banner(model, "fix-resolution-label")
    clients = connect(model, libs or None)
    journal = Journal(state_path(model, "journals", f"res-label-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    rows, refused, more, done, changed, gone, stopped = [], [], 0, 0, 0, 0, None
    for n, (cli, app, ver) in sorted(clients.items()):
        ok, why = quality_repair_writable(model, n)
        quals = list(quality_by_name(cli).values())
        titles = {}
        if picks:
            cands = []
            for ln, fid, qid, video in picks:
                if ln != n:
                    continue
                try:
                    f = _reslabel_read(cli, app, fid)
                except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                    if not (args.apply and (done or stopped)):
                        raise                            # nothing sent yet: the error as it is
                    stopped = stopped or read_stopped(e)     # an earlier library's files stay in the report
                    break
                if f is None:
                    gone += 1
                    continue
                if not _reslabel_same(f, fid, qid, video):
                    changed += 1
                    refused.append({"library": n, "file": fid, "title": _reslabel_title(cli, app, f, titles)[0],
                                    "name": os.path.basename(str(f.get("relativePath") or ""))[:200],
                                    "why": "changed since the 4K HDR check (label, frame or file): left as it is"})
                    continue
                cands.append(f)
        else:
            items = cli.get("/movie" if app == "radarr" else "/series") or []
            cands = []
            for it, f in iter_files(cli, app, items):
                lab = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
                if isinstance(lab, int) and lab >= 2160 and reslabel_video(f) and measured_res(f.get("mediaInfo")) < 2160:
                    cands.append(f)
        for f in cands:
            title, item = _reslabel_title(cli, app, f, titles)
            q = (f.get("quality") or {}).get("quality") or {}
            row = {"library": n, "file": f.get("id"), "item": item, "title": title,
                   "name": os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200],
                   "from": str(q.get("name") or "?"), "from_id": q.get("id"), "video": reslabel_video(f)}
            tgt, twhy = reslabel_target(f, quals)
            if not ok or not tgt:
                refused.append(dict(row, why=why if not ok else twhy))
                continue
            if len(rows) >= cap:
                more += 1
                continue
            rows.append(dict(row, to=str(tgt.get("name")), to_id=tgt.get("id")))
        if not args.apply or stopped:
            continue
        path, key = QUALITY_EDITOR[app]
        for r in [x for x in rows if x["library"] == n]:
            try:
                f = _reslabel_read(cli, app, r["file"])      # right before the write: still as listed?
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = read_stopped(e)
                break
            if f is None:
                gone += 1
                r["result"] = "gone"
                continue
            tgt, _ = reslabel_target(f, quals)
            if not _reslabel_same(f, r["file"], r["from_id"], r["video"]) or not tgt or tgt.get("id") != r["to_id"]:
                changed += 1
                r["result"] = "changed"
                continue
            body = {key: [f["id"]], "quality": {"quality": tgt, "revision": _reslabel_quality(f.get("quality"))[
                "revision"]}}
            try:
                journaled_write(cli, journal, n, "PUT", path, body, body, _reslabel_quality(f.get("quality")),
                                file=f["id"], **{"title": r["title"], **journal_who(app, titles.get(r["item"]), f)}, kind=RESLABEL_KIND)
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = change_stopped(e)
                r["result"] = "error"
                break
            r["result"] = "set"
            done += 1
    summary = [f"{len(rows) + more} file(s) labeled 2160p whose video is smaller can be set"
               + (f"; {len(refused)} left as they are (said why)" if refused else "")]
    if more:
        summary.append(f"{more} more than this press's cap of {cap}: press again for the rest")
    if args.apply:
        summary.append(f"{done} set" + (f"; {changed} left alone (changed since the list)" if changed else "")
                       + (f"; {gone} no longer exist" if gone else ""))
        if stopped:
            summary.append(f"stopped: {stopped}; the files before it stay set")
    elif gone:
        summary.append(f"{gone} no longer exist (deleted or replaced since the 4K HDR check)")
    jname = os.path.basename(journal.path) if journal and os.path.exists(journal.path) else None
    if args.page:
        keep = ("library", "file", "item", "title", "name", "from", "to", "video", "result", "why", "from_id", "to_id")
        print(json.dumps({"ok": stopped is None, "rows": [{k: r.get(k) for k in keep if k in r}
                                                          for r in rows[:RESLABEL_LIST]],
                          "refused": [{k: r.get(k) for k in keep if k in r} for r in refused[:RESLABEL_LIST]],
                          "more": more, "summary": summary, "journal": jname}))
    else:
        for r in rows:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} {r['video']:>10}  "
                  f"{r['from']} -> {r['to']}" + (f"  [{r['result']}]" if r.get("result") else ""))
        for r in refused:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} left as it is: {r['why']}")
        for s in summary:
            print("  " + s)
        if journal:
            print(f"journal: {journal.path}\nundo: fix-resolution-label --undo {journal.path} (dry run), then add --apply")
        else:
            print("dry run: nothing was sent (add --apply --understood)")
    return 1 if stopped else 0


def reslabel_undo(model, args):
    """put back the label a fix-resolution-label run replaced, for each file still at the label the run set (one
    changed since stays): the same editor shape, journaled first (res-label-undo-….jsonl). Only that run's own rows
    (kind RESLABEL_KIND): a repair-quality journal is undone with repair-quality --undo. At most RESLABEL_MAX files a
    run (the page's cap per confirm, as the run it undoes); the rest are counted, for another run"""
    rows = before_rebuild(model, undo_journal(args.undo))
    rows = [r for r in rows if r.get("kind") == RESLABEL_KIND and r.get("method") == "PUT"
            and r.get("path") in QUALITY_EDITOR_PATHS and r.get("phase") in ("ok", "unknown")
            and isinstance(r.get("old"), dict) and isinstance(r.get("body"), dict)
            and (not args.only or r.get("instance") in args.only)]
    if not rows:
        print("nothing to undo in this journal (no quality label this command set)")
        return 0
    clients, lost = undo_connect(model, rows)
    journal = Journal(state_path(model, "journals", f"res-label-undo-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply \
        else None
    k, changed, gone, ronly, over, other, seen, its = 0, 0, 0, 0, 0, 0, set(), collections.defaultdict(dict)
    for r in reversed(rows):                 # a file the journal holds twice is looked at once: its last row
        n = r["instance"]
        if n not in clients:
            continue
        cli, app, ver = clients[n]
        path, key = QUALITY_EDITOR[app]
        ids = r["body"].get(key) or []
        old = _reslabel_quality(r["old"])
        new = (r["body"].get("quality") or {}).get("quality") or {}
        if r["path"] != path or len(ids) != 1 or not old["quality"].get("id") or not isinstance(old["quality"].get(
                "name"), str):
            continue
        fid = ids[0]
        if (n, fid) in seen:
            continue
        seen.add((n, fid))
        f = _reslabel_read(cli, app, fid)
        if f is None:
            gone += 1
            continue
        if ((f.get("quality") or {}).get("quality") or {}).get("id") != new.get("id"):
            changed += 1                     # upgraded or changed by hand since: it stays
            continue
        why = undo_other_title(cli, app, r, f, its[n])
        if why:
            other += 1
            print(f"  {n}: {r.get('title') or f'file {fid}'}: left alone: {why}")
            continue
        ok, why = quality_repair_writable(model, n)
        if ok and k >= RESLABEL_MAX:
            over += 1                        # past this run's cap: left for the next run
            continue
        k += ok
        ronly += not ok
        if not getattr(args, "page", False):
            print(f"  {n}: {str(r.get('title') or '')[:40]:40} "
                  f"{os.path.basename(str(f.get('relativePath') or ''))[-50:]}"
                  f"  {new.get('name')} -> {old['quality'].get('name')}" + ("" if ok else f"  [{why}]"))
        if ok:
            undo_row(r.get("title"), f"quality label ({n})", new.get("name"), old["quality"].get("name"))
        if args.apply and ok:
            body = {key: [fid], "quality": old}
            journaled_write(cli, journal, n, "PUT", path, body, body, _reslabel_quality(f.get("quality")), file=fid,
                            title=str(r.get("title") or "")[:200], kind=RESLABEL_KIND + "-undo",
                            undo_of=os.path.basename(args.undo))
    print(f"{k} file(s) {'put back' if args.apply else 'would be put back (dry run; add --apply)'}"
          + lost
          + (f"; {ronly} report only (the library takes no quality change now)" if ronly else "")
          + (f"; {over} more than this run's cap of {RESLABEL_MAX}: undo again for the rest" if over else "")
          + (f"; {changed} left alone (their label changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist" if gone else "")
          + (f"; journal: {journal.path}" if journal else ""))
    return 0


# ================================================================= relabel-replace (To fix: "Let the upgrade search
# replace it…")
# A legacy-labeled file (LEGACY264 / LEGACY265 / LEGACY264HQ / LEGACY264LO, never a real release group) that has a
# problem a new copy would fix, for one of three reasons (REPLABEL_REASONS):
#   first-track  its first (or default) audio track is a language you don't want while a wanted one is in the file
#                behind it ("the first audio track is Hindi (tracks: Hindi, English)"), language_problem's own sentence;
#   no-language  no audio track in a wanted language or the original one ("audio is hin; wanted English"), only what
#                language_problem reports (its 1.0.5 exclusions stay: subtitles, a foreign original, a wrong tag);
#   small        a LEGACY265 file far smaller than the LEGACY265 files like it at that resolution (its own show's, or
#                the same kind of title's): group-audit's own size_outliers rule (under 0.4 x their usual GB/h, at
#                least 5 files), the x265 counterpart of relabel-lo.
# Its legacy label scores it high (LEGACY265 5600, over the cutoff), so the upgrade search never replaces it. relabel-replace
# gives it LEGACYREPLACE (data/tiers.json legacy_labels.legacyreplace, scored 100: under every ranked tier), so the
# upgrade search replaces it at its own pace. The write is write_label's (releaseGroup alone, the record read again
# right before, the reason checked again), journaled first in its own kind (replace-label-….jsonl, each row with its
# reason) with its own undo (--undo JOURNAL, also the page's Undo this run…). Never a protected or add-on library, never
# a remux (Legacy remux keeps those), never a title whose profile doesn't upgrade, and never before the plan has put the
# LEGACYREPLACE format in the arr with a lower score than the label it replaces.
REPLABEL_KEY = "legacyreplace"
REPLABEL_FROM = ("LEGACY264", "LEGACY265", "LEGACY264HQ", "LEGACY264LO")
REPLABEL_FROM_KEYS = {"LEGACY264": "legacy264", "LEGACY265": "legacy265", "LEGACY264HQ": "legacy264hq",
                      "LEGACY264LO": "legacy264lo"}
REPLABEL_MAX = 200                    # files one press may relabel (the page passes no more; arrtool refuses more)
REPLABEL_UNDERSTOOD = "I read the list: give these files the low score, so the upgrade search replaces them"
REPLABEL_KIND = "replace-label"
REPLABEL_GATE = "relabel-replace"     # the gate a reason belongs to (REPLABEL_REASON_TABLE "gate"): today's, legacy only
REPLABEL_LIST = 200                   # rows the page's JSON lists (the cap: every row it would relabel)
AUDIO_ORDER_RX = re.compile(r"^(first|default) audio track is ")


def replace_label(model):
    """(the format's name, the label) relabel-replace gives: data/tiers.json legacy_labels.legacyreplace"""
    name, tag = model.d["legacy_labels"][REPLABEL_KEY]
    return name, tag


def audio_order_problem(f, item, wanted=("English",), default_lang=None):
    """language_problem's "first / default audio track is X" sentence when a wanted language is in the file too (only
    behind the track players start with), else None"""
    lp = language_problem(f, item, wanted, default_lang)
    if not lp or not AUDIO_ORDER_RX.match(lp):
        return None
    langs = [x for x in audio_info(f.get("mediaInfo"))["languages"] if x not in UNKNOWN_LANG]
    return lp if _lang_hit(langs, _lang_set(list(wanted))) else None


def audio_missing_problem(f, item, wanted=("English",), default_lang=None):
    """language_problem's "audio is X; wanted Y" sentence (no track in a wanted or the original language), else None:
    exactly what the import check reports, its exclusions included"""
    lp = language_problem(f, item, wanted, default_lang)
    return lp if lp and LANG_MISSING_RX.match(lp) else None


def small_legacy265(pairs, small_profiles=()):
    """{file id: size_outliers row} for the LEGACY265 files of one library that group-audit's size rule flags (one
    rule: a file To fix lists is one this takes). pairs: [(item, file)] of the whole library; small_profiles:
    small_file_profiles' ids"""
    own = [(it, f) for it, f in pairs if (f.get("releaseGroup") or "").strip() in REPLABEL_SMALL_FROM]
    return {r["file_id"]: r for r in size_outliers(size_bands(own), small_profiles=small_profiles)
            if r.get("file_id") is not None}


def _small_problem(f, item, wanted, default_lang, small):
    """the "small" reason's re-check: small_legacy265's row for this file, while its label is still one it acts on"""
    r = (small or {}).get(f.get("id"))
    if r and (f.get("releaseGroup") or "").strip() in REPLABEL_REASON_TABLE["small"]["labels"]:
        return f"{r['gbh']} GB/h; {size_norm_words(r)} at {r['res']}p are usually {r['median']} GB/h ({r['n']} files)"
    return None


# The low-score path's reasons, one entry each (the one place a reason is described; 1.0.8 building block 1):
#   words       the confirm table's "why" in a few words
#   lead        the confirm's lead sentence for it ("… a problem a new copy would fix: <lead>")
#   check       the re-check: (file, item, wanted languages, default audio language, small_legacy265's answer) ->
#               the problem in words while it still holds, else None (the dry run and the apply both run it)
#   gone        why a file is left as it is when its check no longer holds
#   labels      the stored labels it may act on (the gate's own label check, REPLABEL_FILE_RX, comes on top)
#   keep_fixed  whether Keep it fixed may use it under the owner's standing switch (default no: only no-language,
#               keep_fixed.audio_language)
#   area        the To fix area its rows come from (the confirm's way back)
#   gate        which gate takes it: "relabel-replace" (legacy labels only, today's) is the only one; a reason for a
#               file with a real release group needs a gate of its own (own POST, journal kind, cap and undo), never
#               this one, and REPLABEL_FILE_RX takes only this gate's reasons
REPLABEL_REASON_TABLE = collections.OrderedDict([
    ("first-track", {"words": "a wanted language is in it, but not first",
                     "lead": "the audio players start with isn't a language you want",
                     "check": lambda f, it, w, dl, sm: audio_order_problem(f, it, w, dl),
                     "gone": "its audio no longer has this problem",
                     "labels": REPLABEL_FROM, "keep_fixed": False, "area": "language", "gate": REPLABEL_GATE}),
    ("no-language", {"words": "no audio track in a wanted language",
                     "lead": "there is no audio in a language you want",
                     "check": lambda f, it, w, dl, sm: audio_missing_problem(f, it, w, dl),
                     "gone": "its audio no longer has this problem",
                     "labels": REPLABEL_FROM, "keep_fixed": True, "area": "language", "gate": REPLABEL_GATE}),
    ("small", {"words": "far smaller than the library's other LEGACY265 files",
               "lead": "the file is far smaller than your other legacy x265 files",
               "check": _small_problem,
               "gone": "it is no longer far smaller than the library's other LEGACY265 files",
               # x265 legacy files only (relabel-lo covers small x264)
               "labels": ("LEGACY265",), "keep_fixed": False, "area": "size", "gate": REPLABEL_GATE}),
    # 1.0.8 (backlog 3, 4): files with a REAL release group, relabel-real's gate (its own POST, journal kind, cap,
    # undo and writer switch); "labels" () means any real group (realow_group_ok), never a legacy label. The wanted
    # languages are the subtitle check's (sub_languages), as on the To fix rows they come from
    ("dubbed", {"words": "dubbed: the audio isn't the original language",
                "lead": "the title was first made in a language you want, but this copy's audio is a dub",
                "check": lambda f, it, w, dl, sm: dub_problem(f, it, w),
                "gone": "its audio is no longer a dub of a language you want",
                "labels": (), "keep_fixed": False, "area": "dubbed", "gate": "relabel-real"}),
    ("no-subtitle", {"words": "foreign-language, no subtitle in your language",
                     "lead": "the title is in another language and this copy has no subtitle in a language you want",
                     "check": lambda f, it, w, dl, sm: nosub_problem(f, it, w),
                     "gone": "it has audio or a subtitle in a language you want now",
                     "labels": (), "keep_fixed": False, "area": "subs", "gate": "relabel-real"}),
    # 1.1.2 (backlog 74, the owner's call 2026-12-20): Audio language's "English is in the file, just not first" rows
    # of files with a real release group, on relabel-real's gate (its switch, cap, journal kind and undo). The wanted
    # languages are the import check's (import_check.languages), as on the To fix rows they come from, and the track a
    # player starts with is integrity-scan's default-flagged one when it read the file (as for first-track)
    ("not-first", {"words": "a language you want is in it, but not first",
                   "lead": "a language you want is in the file, but players start with another audio track",
                   "check": lambda f, it, w, dl, sm: audio_order_problem(f, it, w, dl),
                   "gone": "its first audio track is a language you want now",
                   "labels": (), "keep_fixed": False, "area": "language", "gate": "relabel-real"}),
])
REPLABEL_REASONS = tuple(k for k, v in REPLABEL_REASON_TABLE.items() if v["gate"] == REPLABEL_GATE)
REPLABEL_REASON_WORDS = {k: v["words"] for k, v in REPLABEL_REASON_TABLE.items()}
REPLABEL_SMALL_FROM = REPLABEL_REASON_TABLE["small"]["labels"]
REPLABEL_KEEP_FIXED = tuple(k for k in REPLABEL_REASONS if REPLABEL_REASON_TABLE[k]["keep_fixed"])
REPLABEL_FILE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):([1-9]\d{0,9}):(LEGACY26[45](?:HQ|LO)?):"
                              r"(" + "|".join(REPLABEL_REASONS) + r")\Z")
assert all(re.match(r"^[a-z][a-z-]{0,30}\Z", r) for r in REPLABEL_REASON_TABLE)   # a reason is a plain word


def replace_reason_problem(reason, f, item, wanted, default_lang, small):
    """the reason's problem in words when it still holds for this file, else None (its REPLABEL_REASON_TABLE
    check). small: small_legacy265's answer for the file's library"""
    spec = REPLABEL_REASON_TABLE.get(reason)
    return spec["check"](f, item, wanted, default_lang, small) if spec else None


def replace_reason_gone(reason):
    """why a file is left as it is when its reason's check no longer holds"""
    return (REPLABEL_REASON_TABLE.get(reason) or {}).get("gone") or "its problem is gone"


def _replabel_item(cli, app, f, cache):
    """the movie or series a file belongs to (cached), or {}"""
    item = f.get("movieId") if app == "radarr" else f.get("seriesId")
    if not isinstance(item, int) or isinstance(item, bool) or item <= 0:
        return {}
    if item not in cache:
        try:
            cache[item] = cli.get(f"/movie/{item}" if app == "radarr" else f"/series/{item}") or {}
        except RuntimeError:
            cache[item] = {}
    return cache[item]


def _replabel_title(app, it, f):
    t = str(it.get("title") or "?") + (f" ({it['year']})" if it.get("year") else "")
    sn = f.get("seasonNumber")
    if app == "sonarr" and isinstance(sn, int) and not isinstance(sn, bool):
        t += f" S{sn:02d}"
    return t[:200]


def _replabel_eps(cli, app, f, cache):
    """the episodes of the series an episode file belongs to (one /episode?seriesId= read per series, cached), or []
    (Radarr, or not read: then the episode check has nothing to go on and says nothing)"""
    sid = f.get("seriesId")
    if app != "sonarr" or not isinstance(sid, int) or isinstance(sid, bool) or sid <= 0:
        return []
    if sid not in cache:
        try:
            got = cli.get(f"/episode?seriesId={sid}")
            cache[sid] = [e for e in got if isinstance(e, dict)] if isinstance(got, list) else []
        except RuntimeError:
            cache[sid] = []
    return cache[sid]


# why relabel-replace leaves a file as it is, as a code the page maps to one next step (service REPLABEL_NEXT) and
# the words it shows. Codes the command adds itself: "changed" (its label changed since the check), "problem-gone"
REPLABEL_LEFT_CODES = ("not-legacy", "remux", "title-unmonitored", "season-unmonitored", "episode-unmonitored",
                       "no-profile", "keep", "needs-plan", "changed", "problem-gone")


def replabel_why_not_code(model, app, f, it, prof, pscore, fmt_id, label_fmts, eps=None):
    """("", "") when relabel-replace may relabel this file, else (code, why it is left as it is in plain words).
    eps: the series' /episode list (Sonarr): a file whose episodes are all unmonitored is never searched by the
    upgrade search (it asks the arr for monitored episodes only), even in a monitored season"""
    g = (f.get("releaseGroup") or "").strip()
    if g not in REPLABEL_FROM:
        return "not-legacy", (f"its release group is {g or '(none)'}, not a legacy import label: the upgrade search "
                              "already treats it by its group")
    q = f.get("quality") or {}
    if "remux" in json.dumps(q).lower():
        return "remux", "a remux: Legacy remux keeps it on purpose, and a new copy would be an encode"
    if not it.get("monitored"):
        return "title-unmonitored", "the title isn't monitored, so the upgrade search never looks for it"
    if app == "sonarr":
        sm = {x.get("seasonNumber"): x.get("monitored") for x in it.get("seasons") or [] if isinstance(x, dict)}
        if sm.get(f.get("seasonNumber")) is False:
            return "season-unmonitored", "its season isn't monitored, so the upgrade search never looks for it"
        mine = [e for e in eps or [] if isinstance(e, dict) and e.get("episodeFileId") == f.get("id")
                and f.get("id") is not None]
        if mine and not any(e.get("monitored") for e in mine):
            return "episode-unmonitored", (("its episode isn't" if len(mine) == 1 else "none of its episodes is")
                                           + " monitored (its season is), so the upgrade search never looks for it")
    if not prof:
        return "no-profile", "its quality profile wasn't found in Radarr/Sonarr"
    if prof.get("upgradeAllowed") is False:
        return "keep", (f"its profile '{prof.get('name')}' has upgrades turned off (a Keep title), so no search "
                        "replaces it")
    new = pscore.get(fmt_id)
    old = pscore.get(label_fmts.get(g))
    if not isinstance(new, int) or not isinstance(old, int) or new >= old:
        return "needs-plan", (f"its profile '{prof.get('name')}' doesn't score the new label lower than {g} yet: "
                              "apply the plan first (Changes → Apply)")
    return "", ""


def replabel_why_not(model, app, f, it, prof, pscore, fmt_id, label_fmts, eps=None):
    """"" when relabel-replace may relabel this file, else why it is left as it is (plain words)"""
    return replabel_why_not_code(model, app, f, it, prof, pscore, fmt_id, label_fmts, eps)[1]


def cmd_relabel_replace(model, args):
    """legacy-labeled files with a problem a new copy fixes (REPLABEL_REASONS: the first audio track isn't a wanted
    language while one is in the file; no wanted audio language at all; a LEGACY265 file far smaller than its band)
    get the LEGACYREPLACE label (scored low), so the upgrade search replaces them. --file=LIB:FILE:LABEL:REASON (the
    page: the To fix rows' files as the import check or group-audit saw them; one whose label changed, or whose reason
    no longer holds, is left alone), else every such file of the libraries (--only) for the --reason(s) asked (all
    three by default). Without --apply: a dry run (reads only). --apply needs --understood (the confirm's tick box),
    stops at REPLABEL_MAX files, reads each file again right before its write (label and reason) and journals first
    (journals/replace-label-….jsonl; undo: --undo JOURNAL). Never a protected or add-on library. With --page the last
    line is JSON for the page."""
    if getattr(args, "undo", None):
        return undo_page(args, lambda: replabel_undo(model, args))
    if args.apply and not args.understood:
        die(f"relabel-replace --apply needs --understood (the confirm page's tick box: \"{REPLABEL_UNDERSTOOD}\"); "
            "nothing changed")
    picks = []
    for x in getattr(args, "file", None) or []:
        m = REPLABEL_FILE_RX.match(str(x))
        if not m or ".." in m.group(1):
            die("relabel-replace: --file is LIBRARY:FILE_ID:LABEL:REASON (LABEL one of " + ", ".join(REPLABEL_FROM)
                + "; REASON one of " + ", ".join(REPLABEL_REASONS) + ")")
        p = (m.group(1), int(m.group(2)), m.group(3), m.group(4))
        if p[:2] not in {q[:2] for q in picks}:
            picks.append(p)
    if len(picks) > REPLABEL_MAX:
        die(f"relabel-replace: at most {REPLABEL_MAX} files at once ({len(picks)} asked); nothing changed")
    reasons = [r for r in (getattr(args, "reason", None) or REPLABEL_REASONS)]
    for r in reasons:
        if r not in REPLABEL_REASONS:
            die(f"relabel-replace: --reason is one of {', '.join(REPLABEL_REASONS)}")
    cap = max(1, min(int(getattr(args, "max", None) or REPLABEL_MAX), REPLABEL_MAX))
    libs = sorted({p[0] for p in picks}) if picks else list(args.only or [])
    for n in libs:
        cfg = model.inst(n)
        if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
            die(f"relabel-replace: {n} is not a Radarr or Sonarr library in the config")
        if picks and model.protected(n):
            die(f"relabel-replace: {n} is protected (Read only): its files' groups are never changed here")
        if picks and cfg.get("mode") == "addon":
            die(f"relabel-replace: {n} is an add-on library: the plan doesn't build the legacy labels' formats there")
    fmt_name, label = replace_label(model)
    wanted = (model.c.get("import_check") or {}).get("languages") or ["English"]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf if args.page else sys.stdout):
        banner(model, "relabel-replace")
    clients = connect(model, libs or None)
    facts = audio_facts(model)
    journal = Journal(state_path(model, "journals", f"replace-label-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply \
        else None
    rows, refused, more, done, changed, gone, stopped, missing_fmt = [], [], 0, 0, 0, 0, None, []
    for n, (cli, app, ver) in sorted(clients.items()):
        cfg = model.inst(n) or {}
        if model.protected(n) or cfg.get("mode") == "addon":
            continue                          # the whole-library scan leaves these out (a --file for one dies above)
        cfs = cli.get("/customformat") or []
        fmt_id = next((c.get("id") for c in cfs if isinstance(c, dict) and c.get("name") == fmt_name), None)
        label_fmts = {tag: next((c.get("id") for c in cfs if isinstance(c, dict) and
                                 c.get("name") == model.d["legacy_labels"][key][0]), None)
                      for tag, key in REPLABEL_FROM_KEYS.items()}
        if fmt_id is None:
            missing_fmt.append(n)
        profs = {p.get("id"): p for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)}
        pscores = {pid: {fi.get("format"): fi.get("score") for fi in p.get("formatItems") or [] if isinstance(fi, dict)}
                   for pid, p in profs.items()}
        items, lib_pairs, small = {}, None, None
        need_small = any(p[3] == "small" for p in picks if p[0] == n) if picks else "small" in reasons
        if not picks or need_small:
            lib_pairs = list(iter_files(cli, app, cli.get("/movie" if app == "radarr" else "/series") or []))
        if need_small:
            small = small_legacy265(lib_pairs, small_file_profiles(model, n, profs.values()))

        eps_of = {}
        holds = label_holds_reader(model, n, cli, app, profs, label) if picks and not args.apply else None

        def judge(f, it, reason, fresh_small=None):
            """(problem, why not, its code) for one file now"""
            jf, dl = facts(it, f)
            prob = replace_reason_problem(reason, jf, it, wanted, dl,
                                          small if fresh_small is None else fresh_small)
            if not prob:
                return None, replace_reason_gone(reason), "problem-gone"
            pid = it.get("qualityProfileId")
            code, why = replabel_why_not_code(model, app, f, it, profs.get(pid), pscores.get(pid) or {}, fmt_id,
                                              label_fmts, _replabel_eps(cli, app, f, eps_of))
            return prob, why, code
        cands = []
        if picks:
            for ln, fid, grp, reason in picks:
                if ln != n:
                    continue
                try:
                    f = _reslabel_read(cli, app, fid)
                except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                    if not (args.apply and (done or stopped)):
                        raise                            # nothing sent yet: the error as it is
                    stopped = stopped or read_stopped(e)     # an earlier library's files stay in the report
                    break
                if f is None:
                    gone += 1
                    continue
                it = _replabel_item(cli, app, f, items)
                if f.get("id") != fid or (f.get("releaseGroup") or "").strip() != grp:
                    changed += 1
                    refused.append({"library": n, "file": fid, "title": _replabel_title(app, it, f),
                                    "name": os.path.basename(str(f.get("relativePath") or ""))[:200], "reason": reason,
                                    "code": "changed",
                                    "why": "its label changed since the check that listed it (an upgrade, or by "
                                           "hand): left as it is"})
                    continue
                cands.append((f, it, reason))
        else:
            for it, f in lib_pairs:
                if (f.get("releaseGroup") or "").strip() not in REPLABEL_FROM:
                    continue
                jf, dl = facts(it, f)
                reason = next((r for r in reasons if replace_reason_problem(r, jf, it, wanted, dl, small)), None)
                if reason:
                    cands.append((f, it, reason))
        for f, it, reason in cands:
            row = {"library": n, "file": f.get("id"), "item": it.get("id"), "title": _replabel_title(app, it, f),
                   "name": os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200],
                   "from": (f.get("releaseGroup") or "").strip(), "to": label, "reason": reason,
                   "original": str((it.get("originalLanguage") or {}).get("name") or "")[:40]
                   if isinstance(it.get("originalLanguage"), dict) else ""}
            sn = f.get("seasonNumber")
            if app == "sonarr" and isinstance(sn, int) and not isinstance(sn, bool) and sn >= 0:
                row["season"] = sn            # the page's Monitor season N… next step names the season
            prob, why, code = judge(f, it, reason)
            if prob:
                row["problem"] = prob[:200]
            if why:
                refused.append(dict(row, why=why, code=code))
                continue
            if len(rows) >= cap:
                more += 1
                continue
            if holds:
                row["held"] = holds(f, it)
            rows.append(row)
        if not args.apply or stopped or fmt_id is None:
            continue
        if any(r["reason"] == "small" for r in rows if r["library"] == n):
            # the size band read again, so the reason is checked against the library as it is now
            small = small_legacy265(list(iter_files(cli, app, cli.get("/movie" if app == "radarr" else "/series")
                                                    or [])), small_file_profiles(model, n, profs.values()))
        ep = "/episodefile" if app == "sonarr" else "/moviefile"
        for r in [x for x in rows if x["library"] == n]:
            try:
                f = _reslabel_read(cli, app, r["file"])      # right before the write: still as listed?
                if f is None:
                    gone += 1
                    r["result"] = "gone"
                    continue
                it = _replabel_item(cli, app, f, items)
                prob, why, _ = judge(f, it, r["reason"]) if f.get("id") == r["file"] else (None, "changed", "changed")
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = read_stopped(e)
                break
            if (f.get("releaseGroup") or "").strip() != r["from"] or not prob or why:
                changed += 1
                r["result"] = "changed"
                continue
            f["releaseGroup"] = label
            try:
                journaled_write(cli, journal, n, "PUT", f"{ep}/{r['file']}", f, {"releaseGroup": label},
                                {"releaseGroup": r["from"]}, file=r["file"], **{"title": r["title"], **journal_who(app, it, f)}, kind=REPLABEL_KIND,
                                reason=r["reason"])
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = change_stopped(e)
                r["result"] = "error"
                break
            r["result"] = "set"
            done += 1
    summary = [f"{len(rows) + more} legacy-labeled file(s) can get {label}"
               + (f"; {len(refused)} left as they are (said why)" if refused else "")]
    if missing_fmt:
        summary.append(f"the format '{fmt_name}' isn't in {', '.join(missing_fmt)} yet: apply the plan first "
                       "(Changes → Apply), then press this again")
    if more:
        summary.append(f"{more} more than this press's cap of {cap}: press again for the rest")
    if args.apply:
        summary.append(f"{done} relabeled" + (f"; {changed} left alone (changed since the list)" if changed else "")
                       + (f"; {gone} no longer exist" if gone else ""))
        if stopped:
            summary.append(f"stopped: {stopped}; the files before it stay relabeled")
    elif gone:
        summary.append(f"{gone} no longer exist (deleted or replaced since the check)")
    jname = os.path.basename(journal.path) if journal and os.path.exists(journal.path) else None
    if args.page:
        keep = ("library", "file", "item", "title", "name", "from", "to", "reason", "problem", "result", "why",
                "original", "code", "season", "held")
        print(json.dumps({"ok": stopped is None, "rows": [{k: r.get(k) for k in keep if k in r}
                                                          for r in rows[:REPLABEL_LIST]],
                          "refused": [{k: r.get(k) for k in keep if k in r} for r in refused[:REPLABEL_LIST]],
                          "more": more, "needs_plan": sorted(missing_fmt), "format": fmt_name, "label": label,
                          "summary": summary, "journal": jname}))
    else:
        for r in rows:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} {r['from']} -> {r['to']} "
                  f"({r['reason']})" + (f"  [{r['result']}]" if r.get("result") else ""))
            for _g, w in r.get("held") or []:
                print(f"      the upgrade search would still hold it: {w}")
        for r in refused:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} left as it is: {r['why']}")
        for s in summary:
            print("  " + s)
        if journal:
            print(f"journal: {journal.path}\nundo: relabel-replace --undo {journal.path} (dry run), then add --apply")
        else:
            print("dry run: nothing was sent (add --apply --understood)")
    if args.apply and missing_fmt and picks and not done:
        return 1                              # nothing could be relabeled: the format isn't there yet
    return 1 if stopped else 0


def replabel_undo(model, args):
    """put back the label a relabel-replace run replaced, for each file still at LEGACYREPLACE (one upgraded or changed
    since stays): write_label's shape, journaled first (replace-label-undo-….jsonl). Only that run's own rows (kind
    REPLABEL_KIND), only back to a legacy label. At most REPLABEL_MAX files a run; the rest are counted"""
    rows = before_rebuild(model, undo_journal(args.undo))
    _, label = replace_label(model)
    rows = [r for r in rows if isinstance(r, dict) and r.get("kind") == REPLABEL_KIND and r.get("method") == "PUT"
            and r.get("phase") in ("ok", "unknown") and isinstance(r.get("old"), dict)
            and isinstance(r.get("body"), dict) and r["old"].get("releaseGroup") in REPLABEL_FROM
            and r["body"].get("releaseGroup") == label
            and re.match(r"^/(movie|episode)file/[1-9]\d{0,9}\Z", str(r.get("path") or ""))
            and (not args.only or r.get("instance") in args.only)]
    if not rows:
        print("nothing to undo in this journal (no label this command set)")
        return 0
    clients, lost = undo_connect(model, rows)
    journal = Journal(state_path(model, "journals", f"replace-label-undo-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply \
        else None
    k, changed, gone, ronly, over, other, seen, its = 0, 0, 0, 0, 0, 0, set(), collections.defaultdict(dict)
    for r in reversed(rows):                 # a file the journal holds twice is looked at once: its last row
        n, path = r["instance"], r["path"]
        if n not in clients or (n, path) in seen:
            continue
        seen.add((n, path))
        cli, app, ver = clients[n]
        if path.startswith("/episodefile/") != (app == "sonarr"):
            continue
        try:
            f = cli.get(path) or {}
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            gone += 1                        # replaced (an upgrade gives a new id) or deleted: nothing to put back
            continue
        if (f.get("releaseGroup") or "").strip() != label:
            changed += 1
            continue
        why = undo_other_title(cli, app, r, f, its[n])
        if why:
            other += 1
            print(f"  {n}: {r.get('title') or path}: left alone: {why}")
            continue
        old = r["old"]["releaseGroup"]
        if model.protected(n):
            ronly += 1
            continue
        if k >= REPLABEL_MAX:
            over += 1
            continue
        k += 1
        title = str(r.get("title") or "")[:200]
        if not getattr(args, "page", False):
            print(f"  {n}: {title[:40]:40} {os.path.basename(str(f.get('relativePath') or ''))[-50:]}  {label} -> {old}")
        undo_row(title, f"release group ({n}; {r.get('reason') or '?'})", label, old)
        if args.apply:
            f["releaseGroup"] = old
            journaled_write(cli, journal, n, "PUT", path, f, {"releaseGroup": old}, {"releaseGroup": label},
                            file=r.get("file"), title=title, kind=REPLABEL_KIND + "-undo",
                            undo_of=os.path.basename(args.undo))
    print(f"{k} file(s) {'put back' if args.apply else 'would be put back (dry run; add --apply)'}"
          + lost
          + (f"; {ronly} left as they are (the library is Read only now)" if ronly else "")
          + (f"; {over} more than this run's cap of {REPLABEL_MAX}: undo again for the rest" if over else "")
          + (f"; {changed} left alone (their label changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist (replaced or deleted)" if gone else "")
          + (f"; journal: {journal.path}" if journal else ""))
    return 0


# ================================================================= relabel-real (To fix → Dubbed / Foreign-language
# titles with no subtitle: "Let the upgrade search replace…" for a file with a REAL release group; backlog 3, 4)
# docs/write-gates.md, "Give a file with a real release group a low score". Its own gate beside relabel-replace (which
# stays legacy labels only): the same write shape (write_label's: the arr's record read right before, releaseGroup
# alone changed to LEGACYREPLACE, scored 100 by data/tiers.json legacy_labels.legacyreplace, so the plan builds no new
# format), for three reasons only (REPLABEL_REASON_TABLE gate "relabel-real": dubbed, no-subtitle and, from 1.1.2,
# not-first: a language you want is in the file, behind the track players start with). Off until the owner
# turns on sub_audit.low_score_real_groups on Settings (a writer switch, AGENTS.md rule 8); --apply needs it and
# --understood (the danger confirm's tick box), --file only (no library scan: never a schedule, Run now, webhook or
# Keep it fixed), at most REALLOW_MAX files, each read again right before its write (group, reason, an external
# subtitle Bazarr found since, monitoring, profile, score), journaled first in its own kind (replace-real-….jsonl,
# the old group in each row) with its own undo (--undo JOURNAL: the old group exactly). Never a protected (Read only)
# or add-on library: the label is a format the plan builds only in Managed libraries, and a protected library's files
# are never relabeled by this tool outside group_relabel.
REALLOW_GATE = "relabel-real"
REALLOW_REASONS = tuple(k for k, v in REPLABEL_REASON_TABLE.items() if v["gate"] == REALLOW_GATE)
REALLOW_MAX = 50                      # files one press may relabel (the page passes no more; arrtool refuses more)
REALLOW_UNDO_MAX = 200                # files one undo puts back (the rest counted)
REALLOW_KIND = "replace-real"
REALLOW_UNDERSTOOD = ("I checked the list and the warnings: give these files the low score, so the upgrade search "
                      "replaces them")
REALLOW_SWITCH = ("sub_audit", "low_score_real_groups")
REALLOW_GROUP_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,59}\Z")       # a stored release group this gate takes
REALLOW_FILE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):([1-9]\d{0,9}):("
                             + "|".join(REALLOW_REASONS) + r"):([A-Za-z0-9][A-Za-z0-9._+-]{0,59})\Z")
REALLOW_OFF = ("Let the upgrade search replace… for files with a real release group is off: turn it on with Settings "
               "→ Rules → Subtitle check → Turn on… (sub_audit.low_score_real_groups); nothing was changed")
_UNKNOWN_ORIG = ("", "Unknown", "Original", "Any")


def realow_on(model_or_cfg):
    """the owner's writer switch sub_audit.low_score_real_groups (off unless set true): a Model or a config dict"""
    c = model_or_cfg.c if hasattr(model_or_cfg, "c") else model_or_cfg
    sa = (c or {}).get(REALLOW_SWITCH[0]) if isinstance(c, dict) else None
    return isinstance(sa, dict) and sa.get(REALLOW_SWITCH[1]) is True


def realow_group_ok(model, g):
    """a real release group this gate may relabel: one name (REALLOW_GROUP_RX), not a legacy-import label, not the
    low score itself (tool_set_label) and not empty"""
    g = str(g or "").strip()
    legacy = {str(v[1]).upper() for v in (model.d.get("legacy_labels") or {}).values()}
    return bool(REALLOW_GROUP_RX.match(g)) and g.upper() not in legacy and not tool_set_label(model, g)


def _orig_lang(item):
    o = ((item or {}).get("originalLanguage") or {}) if isinstance((item or {}).get("originalLanguage"), dict) else {}
    o = str(o.get("name") or "").strip()
    return "" if o in _UNKNOWN_ORIG else o


def dub_problem(f, item, wanted):
    """the "dubbed" reason's check, one rule for both checks (N3): the title's original language is a wanted one
    and no audio track of the file is (sub-audit's dub; import-check's "no track in a wanted language" on a title
    first made in it). Subtitles don't change it: a dub with subtitles is still a dub. -> the problem in words, or
    None"""
    orig = _orig_lang(item)
    if not orig or not _lang_hit([orig.lower()], _lang_set(list(wanted))):
        return None
    aud = needs_subs(f, item, wanted)
    return f"original {orig}, but the audio is {aud}" if aud else None


def nosub_problem(f, item, wanted):
    """the "no-subtitle" reason's check: the title was first made in a language that isn't wanted, no audio track is
    a wanted one, and no subtitle in the file is (a forced one counts here, so such a file is left as it is; an
    external one, Bazarr's, is checked by relabel-real itself)"""
    orig = _orig_lang(item)
    ok = _lang_set(list(wanted))
    if not orig or _lang_hit([orig.lower()], ok):
        return None
    aud = needs_subs(f, item, wanted)
    if not aud or _lang_hit(subtitle_langs((f or {}).get("mediaInfo"), forced=True), ok):
        return None
    return f"original {orig}; audio {aud}; no subtitle in {'/'.join(wanted)} in the file"


REALLOW_BAZARR = None                 # tests set a factory; else SideClient("Bazarr", conf, header="X-API-KEY")


def realow_sidecar(model, n, app, item, f, ok, cache):
    """True when the Bazarr that serves library n knows an external subtitle in a wanted language for this file now,
    False when it doesn't or no Bazarr serves the library (sub-audit counts the same). Raises RuntimeError when that
    Bazarr can't be read: then a subtitle it found since can't be ruled out, and the file is left as it is"""
    here = side_sub_reader(model)(item, f)      # 1.1.3: a subtitle file beside the video counts with or without a Bazarr
    if here and _lang_hit(here, ok):
        return True
    conf = bazarr_for(model, n)
    if conf is None:
        return False
    iid = (item or {}).get("id")
    key = (n, iid)
    if key not in cache:
        mk = REALLOW_BAZARR or (lambda cf: SideClient("Bazarr", cf, header="X-API-KEY"))
        bc = mk(conf)
        if app == "radarr":
            cache[key] = ("radarr", _sidecars(_side_obj(bc, "/api/movies", **{"radarrid[]": iid}).get("data") or [],
                                              "radarrId").get(iid, set()))
        else:
            side = _sidecars(_side_obj(bc, "/api/episodes", **{"seriesid[]": iid}).get("data") or [],
                             "sonarrEpisodeId")
            cache[key] = ("sonarr", side)
    kind, side = cache[key]
    if kind == "radarr":
        return _lang_hit(side, ok)
    return False if not side else None


def own_grab_release(cli, app, item_id, f, eps=None):
    """N5: the release this file came from, as the arr's history says (the import of this file, by path or name,
    and the grab with the same download id) -> {"release", "blocked" (marked failed: in the arr's Blocklist),
    "usenet"} or None when history doesn't say. Reads only (the dry run's confirm)"""
    try:
        hist = cli.get(f"/history/movie?movieId={item_id}" if app == "radarr" else
                       f"/history/series?seriesId={item_id}") or []
    except RuntimeError:
        return None
    hist = hist.get("records") if isinstance(hist, dict) else hist
    hist = [r for r in hist or [] if isinstance(r, dict)]
    mine = {e.get("id") for e in eps or [] if isinstance(e, dict) and e.get("episodeFileId") == f.get("id")}

    def ours(r):
        return r.get("movieId") == item_id if app == "radarr" else r.get("episodeId") in mine
    fp = str(f.get("path") or "")
    base = os.path.basename(fp or str(f.get("relativePath") or ""))
    imps = [r for r in hist if _hist_event(r, "downloadFolderImported", 3) and ours(r)]
    match = [r for r in imps if fp and str((r.get("data") or {}).get("importedPath") or "") == fp] or \
        [r for r in imps if base and os.path.basename(str((r.get("data") or {}).get("importedPath") or "")) == base]
    ids = {str(r.get("downloadId") or "").lower() for r in match}
    if len(ids) != 1 or "" in ids:
        return None
    did = ids.pop()
    grabs = sorted([r for r in hist if _hist_event(r, "grabbed", 1) and str(r.get("downloadId") or "").lower() == did],
                   key=lambda r: str(r.get("date") or ""), reverse=True)
    if not grabs or not str(grabs[0].get("sourceTitle") or "").strip():
        return None
    proto = str((grabs[0].get("data") or {}).get("protocol") or "").strip().lower()
    return {"release": str(grabs[0]["sourceTitle"])[:300],
            "blocked": any(_hist_event(r, "downloadFailed", 4) and str(r.get("downloadId") or "").lower() == did
                           for r in hist),
            "usenet": proto in ("1", "usenet") or did.startswith(("sabnzbd_", "nzbget"))}


def realow_why_not(model, app, f, it, prof, pscore, fmt_id, eps=None):
    """("", "") when relabel-real may give this file the low score, else (code, why in plain words): the codes of
    relabel-replace (REPLABEL_LEFT_CODES, the page's next steps) where they mean the same, plus "not-real" and
    "already-low" (its score is at or under the low one already: the upgrade search replaces it as it is)"""
    g = (f.get("releaseGroup") or "").strip()
    if not realow_group_ok(model, g):
        return "not-real", (f"its stored release group is {g or '(none)'}, not a release group this button changes "
                            "(a legacy label has its own button on Audio language)")
    if "remux" in json.dumps(f.get("quality") or {}).lower():
        return "remux", "a remux: a new copy would be an encode; replace it by hand if you want another one"
    if not it.get("monitored"):
        return "title-unmonitored", "the title isn't monitored, so the upgrade search never looks for it"
    if app == "sonarr":
        sm = {x.get("seasonNumber"): x.get("monitored") for x in it.get("seasons") or [] if isinstance(x, dict)}
        if sm.get(f.get("seasonNumber")) is False:
            return "season-unmonitored", "its season isn't monitored, so the upgrade search never looks for it"
        mine = [e for e in eps or [] if isinstance(e, dict) and e.get("episodeFileId") == f.get("id")
                and f.get("id") is not None]
        if mine and not any(e.get("monitored") for e in mine):
            return "episode-unmonitored", (("its episode isn't" if len(mine) == 1 else "none of its episodes is")
                                           + " monitored (its season is), so the upgrade search never looks for it")
    if not prof:
        return "no-profile", "its quality profile wasn't found in Radarr/Sonarr"
    if prof.get("upgradeAllowed") is False:
        return "keep", (f"its profile '{prof.get('name')}' has upgrades turned off (a Keep title), so no search "
                        "replaces it")
    new = pscore.get(fmt_id)
    if not isinstance(new, int):
        return "needs-plan", (f"its profile '{prof.get('name')}' doesn't score the low label yet: apply the plan "
                              "first (Changes → Apply)")
    old = f.get("customFormatScore")
    if isinstance(old, int) and not isinstance(old, bool) and old <= new:
        return "already-low", (f"it scores {old} already, at or under the low score ({new}): the upgrade search "
                               "replaces it as it is")
    return "", ""


def cmd_relabel_real(model, args):
    """To fix → Dubbed / Foreign-language titles with no subtitle / Audio language's "just not first" (1.1.2) → Let the
    upgrade search replace…: files with a REAL
    release group get the LEGACYREPLACE label (scored low), so the upgrade search replaces them. --file=
    LIB:FILE:REASON:GROUP only (the page: the rows' files as the subtitle check saw them; one whose group changed, or
    whose reason no longer holds, is left alone). Without --apply: a dry run (reads only; it also reads the arr's
    history for the release each file came from, N5). --apply needs sub_audit.low_score_real_groups on and
    --understood, stops at REALLOW_MAX files, reads each file again right before its write and journals first
    (journals/replace-real-….jsonl; undo: --undo JOURNAL). Never a protected or add-on library. With --page the
    last line is JSON for the page."""
    if getattr(args, "undo", None):
        return undo_page(args, lambda: realow_undo(model, args))
    if args.apply and not args.understood:
        die(f"relabel-real --apply needs --understood (the confirm page's tick box: \"{REALLOW_UNDERSTOOD}\"); "
            "nothing changed")
    if args.apply and not realow_on(model):
        die("relabel-real: " + REALLOW_OFF)
    picks = []
    for x in getattr(args, "file", None) or []:
        m = REALLOW_FILE_RX.match(str(x))
        if not m or ".." in m.group(1) or not realow_group_ok(model, m.group(4)):
            die("relabel-real: --file is LIBRARY:FILE_ID:REASON:GROUP (REASON one of " + ", ".join(REALLOW_REASONS)
                + "; GROUP the file's real release group as stored, never a legacy label or "
                + replace_label(model)[1] + ")")
        p = (m.group(1), int(m.group(2)), m.group(3), m.group(4))
        if p[:2] not in {q[:2] for q in picks}:
            picks.append(p)
    if not picks:
        die("relabel-real: name the files with --file (it never looks through a whole library)")
    if len(picks) > REALLOW_MAX:
        die(f"relabel-real: at most {REALLOW_MAX} files at once ({len(picks)} asked); nothing changed")
    cap = max(1, min(int(getattr(args, "max", None) or REALLOW_MAX), REALLOW_MAX))
    libs = sorted({p[0] for p in picks})
    for n in libs:
        cfg = model.inst(n)
        if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
            die(f"relabel-real: {n} is not a Radarr or Sonarr library in the config")
        if model.protected(n):
            die(f"relabel-real: {n} is protected (Read only): its files' groups are never changed here")
        if cfg.get("mode") == "addon":
            die(f"relabel-real: {n} is an add-on library: the plan doesn't build the low score's format there")
    fmt_name, label = replace_label(model)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf if args.page else sys.stdout):
        banner(model, "relabel-real")
    clients = connect(model, libs)
    journal = Journal(state_path(model, "journals", f"{REALLOW_KIND}-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply \
        else None
    rows, refused, more, done, changed, gone, stopped, missing_fmt = [], [], 0, 0, 0, 0, None, []
    side_cache = {}
    # not-first (1.1.2): the import check's languages and integrity-scan's default track, as relabel-replace's
    # first-track reads them (read only when a not-first file is named)
    ic_wanted = (model.c.get("import_check") or {}).get("languages") or ["English"]
    facts = audio_facts(model)
    for n, (cli, app, ver) in sorted(clients.items()):
        wanted = sub_languages(model, n)
        ok = _lang_set(wanted)
        cfs = cli.get("/customformat") or []
        fmt_id = next((c.get("id") for c in cfs if isinstance(c, dict) and c.get("name") == fmt_name), None)
        if fmt_id is None:
            missing_fmt.append(n)
        profs = {p.get("id"): p for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)}
        pscores = {pid: {fi.get("format"): fi.get("score") for fi in p.get("formatItems") or [] if isinstance(fi, dict)}
                   for pid, p in profs.items()}
        items, eps_of = {}, {}
        holds = label_holds_reader(model, n, cli, app, profs, label) if not args.apply else None

        def judge(f, it, reason):
            """(problem, why not, its code) for one file now: the reason's check, an external subtitle Bazarr found
            since (no-subtitle), then relabel-real's own conditions"""
            if reason == "not-first":
                jf, dl = facts(it, f)
                prob = replace_reason_problem(reason, jf, it, ic_wanted, dl, None)
            else:
                prob = replace_reason_problem(reason, f, it, wanted, None, None)
            if not prob:
                return None, replace_reason_gone(reason), "problem-gone"
            if reason == "no-subtitle":
                try:
                    side = realow_sidecar(model, n, app, it, f, ok, side_cache)
                except (RuntimeError, AttributeError, TypeError, ValueError) as e:
                    return prob, ("the Bazarr that serves this library couldn't be read, so a subtitle it found "
                                  f"since can't be ruled out ({redact(str(e))[:80]})"), "bazarr-unread"
                if side is None and app == "sonarr":
                    eps = _replabel_eps(cli, app, f, eps_of)
                    kind, sc = side_cache.get((n, it.get("id")), ("sonarr", {}))
                    side = any(_lang_hit(sc.get(e.get("id"), set()), ok) for e in eps
                               if isinstance(e, dict) and e.get("episodeFileId") == f.get("id"))
                if side:
                    return None, "it has an external subtitle in a language you want now", "problem-gone"
            pid = it.get("qualityProfileId")
            code, why = realow_why_not(model, app, f, it, profs.get(pid), pscores.get(pid) or {}, fmt_id,
                                       _replabel_eps(cli, app, f, eps_of))
            return prob, why, code
        for ln, fid, reason, grp in picks:
            if ln != n:
                continue
            try:
                f = _reslabel_read(cli, app, fid)
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                if not (args.apply and (done or stopped)):
                    raise                            # nothing sent yet: the error as it is
                stopped = stopped or read_stopped(e)     # an earlier library's files stay in the report
                break
            if f is None:
                gone += 1
                continue
            it = _replabel_item(cli, app, f, items)
            row = {"library": n, "file": fid, "item": it.get("id"), "title": _replabel_title(app, it, f),
                   "name": os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200],
                   "from": (f.get("releaseGroup") or "").strip()[:60], "to": label, "reason": reason,
                   "original": _orig_lang(it)[:40]}
            sn = f.get("seasonNumber")
            if app == "sonarr" and isinstance(sn, int) and not isinstance(sn, bool) and sn >= 0:
                row["season"] = sn
            if f.get("id") == fid and row["from"].upper() == str(label).upper() and grp.upper() != str(label).upper():
                # pressed before: this file has the low score already (the page's list is from before that press)
                refused.append(dict(row, code="already", why=f"it already has the low score ({label}) from an "
                                                              "earlier press; the upgrade search replaces it at its "
                                                              "normal pace"))
                continue
            if f.get("id") != fid or row["from"] != grp:
                changed += 1
                refused.append(dict(row, code="changed", why="its release group changed since the check that "
                                                              "listed it (an upgrade, or by hand): left as it is"))
                continue
            prob, why, code = judge(f, it, reason)
            if prob:
                row["problem"] = prob[:200]
            if why:
                refused.append(dict(row, why=why, code=code))
                continue
            if len(rows) >= cap:
                more += 1
                continue
            if not args.apply:
                g = own_grab_release(cli, app, it.get("id"), f, _replabel_eps(cli, app, f, eps_of))
                if g:
                    row["grab"], row["grab_blocked"], row["grab_usenet"] = g["release"], g["blocked"], g["usenet"]
                row["held"] = holds(f, it)
            rows.append(row)
        if not args.apply or stopped or fmt_id is None:
            continue
        ep = "/episodefile" if app == "sonarr" else "/moviefile"
        side_cache.clear()                   # Bazarr read again for the apply's own re-check
        for r in [x for x in rows if x["library"] == n]:
            try:
                f = _reslabel_read(cli, app, r["file"])      # right before the write: still as listed?
                if f is None:
                    gone += 1
                    r["result"] = "gone"
                    continue
                it = _replabel_item(cli, app, f, items)
                prob, why, _ = judge(f, it, r["reason"]) if f.get("id") == r["file"] else (None, "changed", "changed")
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = read_stopped(e)
                break
            if (f.get("releaseGroup") or "").strip() != r["from"] or not prob or why:
                changed += 1
                r["result"] = "changed"
                continue
            f["releaseGroup"] = label
            try:
                journaled_write(cli, journal, n, "PUT", f"{ep}/{r['file']}", f, {"releaseGroup": label},
                                {"releaseGroup": r["from"]}, file=r["file"], **{"title": r["title"], **journal_who(app, it, f)}, kind=REALLOW_KIND,
                                reason=r["reason"])
            except (RuntimeError, *NO_ANSWER_ERRORS) as e:
                stopped = change_stopped(e)
                r["result"] = "error"
                break
            r["result"] = "set"
            done += 1
    summary = [f"{len(rows) + more} file(s) with a real release group can get {label}"
               + (f"; {len(refused)} left as they are (said why)" if refused else "")]
    if missing_fmt:
        summary.append(f"the format '{fmt_name}' isn't in {', '.join(missing_fmt)} yet: apply the plan first "
                       "(Changes → Apply), then press this again")
    if more:
        summary.append(f"{more} more than this press's cap of {cap}: press again for the rest")
    if args.apply:
        summary.append(f"{done} relabeled" + (f"; {changed} left alone (changed since the list)" if changed else "")
                       + (f"; {gone} no longer exist" if gone else ""))
        if stopped:
            summary.append(f"stopped: {stopped}; the files before it stay relabeled")
    elif gone:
        summary.append(f"{gone} no longer exist (deleted or replaced since the check)")
    jname = os.path.basename(journal.path) if journal and os.path.exists(journal.path) else None
    if args.page:
        keep = ("library", "file", "item", "title", "name", "from", "to", "reason", "problem", "result", "why",
                "original", "code", "season", "grab", "grab_blocked", "grab_usenet", "held")
        print(json.dumps({"ok": stopped is None, "rows": [{k: r.get(k) for k in keep if k in r} for r in rows],
                          "refused": [{k: r.get(k) for k in keep if k in r} for r in refused[:REPLABEL_LIST]],
                          "more": more, "needs_plan": sorted(missing_fmt), "format": fmt_name, "label": label,
                          "switch_on": realow_on(model), "cap": cap, "summary": summary, "journal": jname}))
    else:
        for r in rows:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} {r['from']} -> {r['to']} "
                  f"({r['reason']})" + (f"  [{r['result']}]" if r.get("result") else ""))
            for _g, w in r.get("held") or []:
                print(f"      the upgrade search would still hold it: {w}")
        for r in refused:
            print(f"  {r['library']}: {r['title'][:40]:40} {r['name'][-50:]:50} left as it is: {r['why']}")
        for s_ in summary:
            print("  " + s_)
        if journal:
            print(f"journal: {journal.path}\nundo: relabel-real --undo {journal.path} (dry run), then add --apply")
        else:
            print("dry run: nothing was sent (add --apply --understood; sub_audit.low_score_real_groups must be on)")
    if args.apply and missing_fmt and not done:
        return 1
    return 1 if stopped else 0


def realow_undo(model, args):
    """put back the release group a relabel-real run replaced, exactly as its journal holds it, for each file still at
    LEGACYREPLACE (one upgraded or changed since stays): write_label's shape, journaled first
    (replace-real-undo-….jsonl). Only that run's own rows (kind REALLOW_KIND). At most REALLOW_UNDO_MAX files a run;
    the rest are counted. A protected library is left as it is"""
    rows = before_rebuild(model, undo_journal(args.undo))
    _, label = replace_label(model)
    rows = [r for r in rows if isinstance(r, dict) and r.get("kind") == REALLOW_KIND and r.get("method") == "PUT"
            and r.get("phase") in ("ok", "unknown") and isinstance(r.get("old"), dict)
            and isinstance(r.get("body"), dict) and realow_group_ok(model, r["old"].get("releaseGroup"))
            and r["body"].get("releaseGroup") == label
            and re.match(r"^/(movie|episode)file/[1-9]\d{0,9}\Z", str(r.get("path") or ""))
            and (not args.only or r.get("instance") in args.only)]
    if not rows:
        print("nothing to undo in this journal (no label this command set)")
        return 0
    clients, lost = undo_connect(model, rows)
    journal = Journal(state_path(model, "journals", f"{REALLOW_KIND}-undo-{now():%Y%m%d-%H%M%S}.jsonl")) \
        if args.apply else None
    k, changed, gone, ronly, over, other, seen, its = 0, 0, 0, 0, 0, 0, set(), collections.defaultdict(dict)
    for r in reversed(rows):
        n, path = r["instance"], r["path"]
        if n not in clients or (n, path) in seen:
            continue
        seen.add((n, path))
        cli, app, ver = clients[n]
        if path.startswith("/episodefile/") != (app == "sonarr"):
            continue
        try:
            f = cli.get(path) or {}
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            gone += 1
            continue
        if (f.get("releaseGroup") or "").strip() != label:
            changed += 1
            continue
        why = undo_other_title(cli, app, r, f, its[n])
        if why:
            other += 1
            print(f"  {n}: {r.get('title') or path}: left alone: {why}")
            continue
        old = r["old"]["releaseGroup"]
        if model.protected(n):
            ronly += 1
            continue
        if k >= REALLOW_UNDO_MAX:
            over += 1
            continue
        k += 1
        title = str(r.get("title") or "")[:200]
        if not getattr(args, "page", False):
            print(f"  {n}: {title[:40]:40} {os.path.basename(str(f.get('relativePath') or ''))[-50:]}  {label} -> {old}")
        undo_row(title, f"release group ({n}; {r.get('reason') or '?'})", label, old)
        if args.apply:
            f["releaseGroup"] = old
            journaled_write(cli, journal, n, "PUT", path, f, {"releaseGroup": old}, {"releaseGroup": label},
                            file=r.get("file"), title=title, kind=REALLOW_KIND + "-undo",
                            undo_of=os.path.basename(args.undo))
    print(f"{k} file(s) {'put back' if args.apply else 'would be put back (dry run; add --apply)'}"
          + lost
          + (f"; {ronly} left as they are (the library is Read only now)" if ronly else "")
          + (f"; {over} more than this run's cap of {REALLOW_UNDO_MAX}: undo again for the rest" if over else "")
          + (f"; {changed} left alone (their label changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist (replaced or deleted)" if gone else "")
          + (f"; journal: {journal.path}" if journal else ""))
    return 0


def cmd_label_imports(model, args):
    banner(model, "label-files no-group")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or model.inst(n)["mode"] != "tiered":
            continue
        cnt = collections.Counter()
        for it, f in iter_files(cli, app, cli.get("/movie" if app == "radarr" else "/series")):
            if (f.get("releaseGroup") or "").strip():
                continue
            c = file_codec(f)
            tag = "LEGACY264" if c == "x264" else "LEGACY265" if c == "x265" else None
            if tag:
                cnt[tag] += 1
                if args.apply:
                    write_label(cli, app, journal, n, f, tag, f.get("releaseGroup") or "", it)
        print(f"  {n}: {dict(cnt)} {'labeled' if args.apply else '(dry run)'}")
    return 0


_SCENE_TOKENS = re.compile(r"\b\d{3,4}p\b|\bweb(?:[ ._-]?(?:dl|rip))?\b|\bblu-?ray\b|\bhdtv\b|\b[xh]\.?26[45]\b|\bhevc\b", re.I)


def fragment_of_title(g, titles):
    """the stored group is a piece of the episode's own title ("D-Stabilized" -> "Stabilized")"""
    rx = r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])"
    return any(re.search(rx, t or "", re.I) for t in titles)


def cmd_label_fragments(model, args):
    """episode files whose stored "release group" is really a piece of the episode title (a hyphen in the title, e.g.
    Danny Phantom "D-Stabilized" -> group "Stabilized"), which a rename then writes into the file name. Tiered
    libraries: x265 -> LEGACY265, x264 -> LEGACY264 (the score a group-less file gets). Ladder libraries (cartoons,
    no legacy formats): the group is cleared."""
    banner(model, "label-files title-piece")
    clients = connect(model, args.only)
    journal = Journal(state_path(model, "journals", f"labels-{now():%Y%m%d-%H%M%S}.jsonl"))
    for n, (cli, app, ver) in clients.items():
        if app != "sonarr" or model.protected(n) or model.inst(n)["mode"] not in ("tiered", "ladder"):
            continue
        tiered = model.inst(n)["mode"] == "tiered"
        b = Builder(model, n)
        known = {x.lower() for x in model.d["lq_groups"] + model.d["lq_soft"]} | \
            {nm.lower() for t in model.d["x265_tiers"].values() for nm in t["names"]} | \
            {nm.lower() for t in model.d["cartoon_tiers"].values() for nm in t["names"]}
        for gs in b.group_lists().values():
            known |= {x.lower() for x in gs}
        hits = []
        for sr in cli.get("/series"):
            files = cli.get(f"/episodefile?seriesId={sr['id']}") or []
            cand = []
            for f in files:
                g = (f.get("releaseGroup") or "").strip()
                c = file_codec(f)
                if not g or g.upper().startswith("LEGACY") or c not in ("x264", "x265") or g.lower() in known \
                        or g.lower() in {"amber", "hr"}:
                    continue
                scene = (f.get("sceneName") or "").strip()
                if scene and re.search(r"[-\s.\[(]" + re.escape(g) + r"[\])\s.]*$", scene, re.I):
                    continue              # the original release name ends in this group: it is real
                cand.append((f, g, c))
            if not cand:
                continue
            titles = collections.defaultdict(list)
            for ep in cli.get(f"/episode?seriesId={sr['id']}") or []:
                if ep.get("episodeFileId"):
                    titles[ep["episodeFileId"]].append(ep.get("title") or "")
            for f, g, c in cand:
                old_rule = c == "x265" and tiered and (f.get("customFormatScore") or 0) < model.d["scores"]["legacy264"] \
                    and not _SCENE_TOKENS.search(os.path.basename(f.get("relativePath") or "").rsplit(".", 1)[0])
                if fragment_of_title(g, titles.get(f["id"], [])) or old_rule:
                    new = ("LEGACY265" if c == "x265" else "LEGACY264") if tiered else ""
                    hits.append((sr, f, g, new))
        done = sum(1 for sr, f, g, new in hits if args.apply and write_label(cli, app, journal, n, f, new, g, sr))
        print(f"  {n}: {len(hits)} title-fragment group(s) {'fixed ' + str(done) if args.apply else '(dry run)'}")
        for sr, f, g, new in hits[:10]:
            print(f"     {sr['title'][:30]:30} S{int(f.get('seasonNumber') or 0):02d}  '{g}' -> '{new or '(none)'}'")
        if args.apply and done:
            print("     rename those titles again to clean the names: rename-apply --pilot \"<title>\" --apply")
    print(f"journal: {journal.path if args.apply else '-'}  (undo: undo-labels JOURNAL --apply)")
    return 0


# 1.3.0 (I6-8): one command, label-files KIND, for the four label jobs: kind -> (the older name, which still works and does
# exactly the same, what it does)
LABEL_KINDS = {
    "small": ("relabel-lo", "x264 files that are too small for their length get LEGACY264LO"),
    "high-bitrate": ("relabel-hq", "x264 files of a high bitrate get LEGACY264HQ"),
    "no-group": ("label-imports", "files that hold no release group get LEGACY264 or LEGACY265, by their codec"),
    "title-piece": ("label-fragments", "files whose stored group is only a piece of the episode's title are corrected"),
}


def cmd_label_files(model, args):
    """label-files KIND: one of the four label jobs, never more than the one named"""
    return {"small": cmd_relabel_lo, "high-bitrate": cmd_relabel_hq, "no-group": cmd_label_imports,
            "title-piece": cmd_label_fragments}[args.kind](model, args)


LEGACY_RELABEL_KIND = "legacy-group"        # the kind of legacy-relabel's journals: they have an undo of their own
LABELS_UNDO_KEYS = {"releaseGroup"}        # the one field the page's undo of a labels journal puts back


def labels_page_undo(model, args):
    """1.3.0 (M7-2): undo-labels --page, the page's Undo this run… for a labels-… or sweep-repairs-… journal: the release group
    each file had, exactly, for each file still as that run left it (write_label's shape, journaled first in
    labels-undo-….jsonl). No other field of any journal, no rename. At most RELABEL_MAX files a run; the rest are counted"""
    group = lambda v: str(v.get("releaseGroup") or "")  # noqa: E731
    rows = [r for r in before_rebuild(model, undo_journal(args.journal))
            if r.get("method") == "PUT" and r.get("phase") in ("ok", "unknown")
            and isinstance(r.get("old"), dict) and set(r["old"]) == LABELS_UNDO_KEYS
            and isinstance(r.get("body"), dict) and set(r["body"]) == LABELS_UNDO_KEYS
            and re.match(r"^/(movie|episode)file/[1-9]\d{0,9}\Z", str(r.get("path") or ""))
            and (not args.only or r.get("instance") in args.only)]
    if not rows:
        print("this journal holds no release group that was set")
        return 0
    clients, lost = undo_connect(model, rows)
    journal = Journal(state_path(model, "journals", f"labels-undo-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    k, changed, gone, ronly, over, other, seen, its = 0, 0, 0, 0, 0, 0, set(), collections.defaultdict(dict)
    stopped = None
    for r in reversed(rows):                 # a file the journal holds twice (a day's journal) is looked at once: its last row
        n, path = r["instance"], r["path"]
        if n not in clients or (n, path) in seen:
            continue
        seen.add((n, path))
        cli, app, ver = clients[n]
        if path.startswith("/episodefile/") != (app == "sonarr"):
            continue
        if k >= RELABEL_MAX:
            over += 1
            continue
        old, new = group(r["old"]), group(r["body"])
        try:
            f = cli.get(path) or {}
            if group(f) != new:
                changed += 1                 # an upgrade, a later run or a change by hand: it stays
                continue
            why = undo_other_title(cli, app, r, f, its[n])
            if why:
                other += 1
                print(f"  {n}: {r.get('title') or path}: left alone: {why}")
                continue
            if model.protected(n) and not (model.rename_ok(n) and old in relabel_names(model, n, undo=True)):
                ronly += 1
                continue
            name = os.path.basename(str(f.get("relativePath") or f.get("path") or ""))
            if args.apply:
                f["releaseGroup"] = r["old"]["releaseGroup"]
                journaled_write(cli, journal, n, "PUT", path, f, {"releaseGroup": old}, {"releaseGroup": new},
                                file_name=name[:200], title=str(r.get("title") or name)[:200],
                                undo_of=os.path.basename(args.journal))
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            if "HTTP 404" in str(e):         # replaced (an upgrade gives a new id) or deleted: nothing to put back
                gone += 1
                continue
            stopped = change_stopped(e)
            break
        k += 1
        undo_row(r.get("title") or name, f"release group ({n})", new or "(none)", old or "(none)")
    if stopped:
        print(f"stopped: {stopped}; the rest are as they were")
    print(f"{k} file(s) {'put back' if args.apply else 'would be put back (dry run; add --apply)'}"
          + lost
          + (f"; {ronly} left as they are (the library is Read only now)" if ronly else "")
          + (f"; {over} more past this run's cap of {RELABEL_MAX}: undo again for them" if over else "")
          + (f"; {changed} left alone (their group changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist (replaced or deleted)" if gone else "")
          + (f"; journal: {journal.path}" if journal else ""))
    return 1 if stopped else 0


def cmd_undo_labels(model, args):
    unticked = getattr(args, "page", False) and args.apply and not getattr(args, "understood", False)      # refused below, unread
    if not unticked and any(r.get("kind") == LEGACY_RELABEL_KIND for r in undo_journal(args.journal)):
        die("this run changed each file's group and name together, and the label alone would leave the name behind: undo it with "
            "legacy-relabel --undo JOURNAL. Nothing was undone")
    if getattr(args, "page", False):
        return undo_page(args, lambda: labels_page_undo(model, args))
    banner(model, "undo-labels")
    rows = before_rebuild(model, undo_journal(args.journal))
    unknown = [r for r in rows if r.get("phase") == "unknown" and (not args.only or r.get("instance") in args.only)]
    for r in unknown:
        print(f"  unknown outcome: {r.get('instance')} {r.get('method')} {r.get('path')} got no answer "
              f"({r.get('error')}); it may or may not have been applied: re-read it in Radarr/Sonarr")
    # a journal with phases (attempt, then ok / error / unknown) is undone from its "ok" and "unknown" rows only: an
    # "attempt" row is followed by its outcome, and an "error" was never applied. An older journal (one row per
    # write, no phase) is undone row by row as before. Either way only what is still as the run left it changes back.
    if any(r.get("path") in QUALITY_EDITOR_PATHS for r in rows):     # the file editor can't be read back here
        print("  this journal's quality changes are undone with repair-quality --undo JOURNAL (or, for a "
              "res-label journal, fix-resolution-label --undo JOURNAL), not here")
    rows = [r for r in rows if r["method"] == "PUT" and r.get("old") and r.get("phase") in (None, "ok", "unknown")
            and r.get("path") not in QUALITY_EDITOR_PATHS and (not args.only or r["instance"] in args.only)]
    clients = connect(model, sorted({r["instance"] for r in rows}), undo=True)
    journal = None
    if args.apply and rows:            # the undo's own writes are journaled too, before each is sent
        jdir = state_path(model, f"undo-labels-{now():%Y%m%d-%H%M%S}")
        os.makedirs(jdir, exist_ok=True)
        journal = Journal(os.path.join(jdir, "journal.jsonl"))
    k, changed, gone, other, its = 0, 0, 0, 0, collections.defaultdict(dict)
    for r in reversed(rows):
        cli, app, ver = clients[r["instance"]]
        path = r["path"]
        try:
            full = cli.get(path)
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            gone += 1               # the file was replaced or deleted since: nothing to put back (the restore goes on)
            continue
        if path == "/config/naming":           # older journals named the GET path, which can't be PUT
            path = f"/config/naming/{full.get('id', 1)}"
        # only undo what is still as this run left it: a value changed since (by hand, an upgrade, a later run) stays.
        # A cleared group comes back as null though the run wrote "" (label-fragments on ladder libraries): same value.
        def same(a, b):
            return json.dumps("" if a is None else a, sort_keys=True) == json.dumps("" if b is None else b,
                                                                                    sort_keys=True)
        if any(not same(full.get(key), (r.get("body") or {}).get(key)) for key in r["old"]):
            changed += 1
            continue
        why = undo_other_title(cli, app, r, full, its[r["instance"]]) if re.match(r"^/(movie|episode)file/", path) else ""
        if why:
            other += 1
            print(f"  {r['instance']}: {r.get('title') or path}: left alone: {why}")
            continue
        now_vals = {key: full.get(key) for key in r["old"]}
        for key, val in r["old"].items():
            full[key] = val
        k += 1
        if args.apply:                 # journaled as the field(s) put back and what was there: never the record
            journaled_write(cli, journal, r["instance"], "PUT", path, full, dict(r["old"]), now_vals)
    print(f"{k} record(s) {'restored' if args.apply else 'would be restored (add --apply)'}"
          + (f"; {changed} left alone (changed since)" if changed else "")
          + (f"; {other} {OTHER_TITLE_WORDS}" if other else "")
          + (f"; {gone} no longer exist" if gone else ""))
    return 0


