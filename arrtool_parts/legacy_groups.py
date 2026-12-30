# arrtool_parts/legacy_groups.py: legacy-groups (1.3.0), the real release group of files that carry a legacy label or none.
# It only reads: Radarr and Sonarr's own records say which group a file came from. What each answer is worth, and why a
# file is left out: docs/commands.md, `legacy-groups`.
#
# Part of arrtool: arrtool.py runs this file into its own namespace, after the parts before it in PARTS, so every name
# here is arrtool.<name>. See "the rest of arrtool" in arrtool.py.
LEGACY_GROUPS_REPORT = "legacy-groups.json"
LEGACY_GROUPS_RULE = 1                    # raised when the rule changes: what an older rule found is then read again
LEGACY_GROUPS_MINUTES = 30                # a run stops after this long; the next one goes on where it stopped
LEGACY_GROUPS_SAVE_S = 20                 # what was found is saved at least this often
LEGACY_GROUPS_FAILS = 5                   # titles in a row without an answer: that library's run stops
LEGACY_CLUES = ("scene", "original", "import", "grab", "rename")          # the kinds of record, in this order
# words a name can end in that are no group: re-post sites, and pieces of a quality ("WEB-DL", "Blu-Ray", "DTS-HD")
LEGACY_NOT_A_GROUP = frozenset(
    "ethd nogrp nogroup privatehd btn ptp hdc eztv ettv rartv tgx end none unknown na sample proper repack rerip internal "
    "dl rip ray disc disk dvd dvdrip bd bdrip brrip web webdl webrip hdtv bluray remux uhd fhd hd sd hdr hdr10 dv sdr 4k 8k "
    "ma es x hra dts ac3 eac3 aac flac opus truehd atmos dd ddp mp3 pcm lpcm x264 x265 h264 h265 avc hevc av1 vc1 xvid divx "
    "10bit 8bit 12bit mkv mp4 avi multi dual subs dubbed uncut extended theatrical remastered imax".split())
_LEGACY_TECH_RX = re.compile(r"(?i)(?<![a-z0-9])(?:\d{3,4}[pi]|[xh][ .]?26[45]|hevc|avc|(?:web|bd|br|dvd)-?rip|blu-?ray|(?:10|8)bit)"
                             r"(?![a-z0-9])")
_LEGACY_CLOSED_RX = re.compile(r"[\s._(\[-]([A-Za-z0-9_]{2,30})\)\s*(?:\[([^\[\]]{1,30})\])?\Z")    # "(1080p x265 Name) [Tag]"


def legacy_label_file(model, f):
    """may this file's real group be looked for? It has one of the legacy labels, or no group stored. Never the low
    score set on purpose (tool_set_label)"""
    g = str(f.get("releaseGroup") or "").strip()
    return not tool_set_label(model, g) and (not g or g.upper() in LABEL_GROUPS)


def _legacy_names(model):
    """the tier data's group names, made once per tier data: {"exact", "folded" {lower: name}, "x265" (lower), "alias"
    [(rx, name)], "hyphen" (names with a hyphen), "crew" {name: crew}}"""
    d = model.d
    c = getattr(model, "_legacy_names_cache", None)
    if c is not None and c[0] is d["x265_tiers"]:
        return c[1]
    x265 = [n for t in d["x265_tiers"].values() for n in t["names"]]
    names = list(dict.fromkeys(x265 + [n for v in d["x264_groups"].values() for n in v] + list(d["lq_groups"]) + list(d["lq_soft"])))
    names = [n for n in names if n.lower() not in LEGACY_NOT_A_GROUP]
    folded = {}
    for n in names:
        folded.setdefault(n.lower(), n)
    folded.pop("kira", None)                  # "Kira" and "KIRA" are two groups: spelled a third way it is neither
    # one crew: the names of a rank whose format is called after one group ("x265 QxR"). A rank that lists several in
    # brackets ("x265 Tier 5 (TAoE, NAN0, ...)") holds groups that have nothing to do with each other
    crew = {n: k for k, t in d["x265_tiers"].items() if "(" not in str(t.get("cf") or "(") for n in t["names"]}
    alias = [(re.compile(f"(?:{rx})\\Z", re.I), n) for n, rx in d["group_aliases"].items() if n in names]
    out = {"exact": set(names), "folded": folded, "x265": {n.lower() for n in x265}, "alias": alias,
           "hyphen": sorted((n for n in names if "-" in n), key=len, reverse=True), "crew": crew}
    model._legacy_names_cache = (d["x265_tiers"], out)
    return out


def legacy_known_group(model, g):
    """(the group as the tier data spells it, the name that stands for it) or None when no list names it. A second
    spelling the data knows (group_aliases) keeps its own spelling and stands for the listed one"""
    nm = _legacy_names(model)
    n = g if g in nm["exact"] else nm["folded"].get(g.lower())
    if n:
        return n, n
    if g.lower() == "kira":
        return None
    n = next((n for rx, n in nm["alias"] if rx.match(g)), None)
    return (g, n) if n else None


def legacy_crew(model, g):
    """what a group counts as when two records are compared: its crew, else the group itself"""
    k = legacy_known_group(model, g)
    return _legacy_names(model)["crew"].get(k[1], k[1]) if k else g.lower()


def legacy_name_group(model, name, words=()):
    """the release group a record's name says, or "". Re-post tags are taken off first; a word that is no group, a
    legacy label, or a piece of the title (words: the title's and its episodes') is none"""
    rx = model.d["regex"]
    s = str(name or "").strip()
    s = re.sub(r"\.(?:mkv|mp4|m4v|avi|ts|webm|wmv)\Z", "", s, flags=re.I)
    m = re.search("(?i)" + rx["tracker_suffix"] + r"\Z", s)
    s = (s[:m.start()] if m else s).rstrip()
    nm, got = _legacy_names(model), ""
    m = _LEGACY_CLOSED_RX.search(s)
    if m:                                     # QxR's form: the encoder closes the brackets, its crew's tag may follow
        got = next((g for g in m.groups() if g and (g.lower() in nm["x265"])), "")
    else:
        got = next((n for n in nm["hyphen"] if s.lower().endswith("-" + n.lower())), "")
        m = GROUP_TAIL.search(s)
        got = got or (m.group(1) if m else "")
    if not got or got.isdigit() or got.lower() in LEGACY_NOT_A_GROUP or got.upper().startswith("LEGACY") or \
            _LEGACY_TECH_RX.search(got) or fragment_of_title(got, words):
        return ""
    known = legacy_known_group(model, got)
    if known is None and "." in got:
        return ""
    return known[0] if known else got


def legacy_name_fits(model, name, f):
    """does what a record's name says of the video fit the file as Radarr/Sonarr measured it? True, False (another
    codec or resolution), or None when the name says neither or the file wasn't measured: then it proves nothing"""
    rx, s = model.d["regex"], str(name or "")
    said = "x265" if re.search(rx["x265"], s, re.I) else "x264" if re.search(rx["x264"], s, re.I) else ""
    res = re.findall(r"(?<![A-Za-z0-9])(2160|1080|720|576|480)[pi](?![A-Za-z0-9])", s, re.I)
    if not said and not res:
        return None
    codec, have = file_codec(f), measured_res(f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {})
    if (said and codec == "?") or (res and not have):
        return None
    want = int(res[-1]) if res else 0
    return not (said and codec != said) and not (res and have != (want if want >= 720 else 480))


def _legacy_base(p):
    return os.path.basename(str(p or "").replace("\\", "/"))


def legacy_clean_history(rows, app, item_id, episodes=None):
    """a title's history as the few named fields the rule needs. The rows themselves are dropped here: a grab's data holds
    download links with keys in them, so nothing else of a row is kept, shown or saved.
    -> {episode id (None for a movie): [{"kind", "at", "title", "download", "file", "dropped", "imported", "old", "new"}]}"""
    types, out = HISTORY_TYPES[app], collections.defaultdict(list)
    kinds = {"grab": ("grabbed",), "import": ("downloadFolderImported", "seriesFolderImported"),
             "rename": ("movieFileRenamed", "episodeFileRenamed")}
    of = {v: k for k, names in kinds.items() for t in names if t in types for v in (t, types[t], str(types[t]))}
    for r in rows:
        kind = of.get(r.get("eventType")) if isinstance(r, dict) else None
        if not kind or (r.get("movieId") != item_id if app == "radarr" else r.get("episodeId") not in (episodes or ())):
            continue
        d = r.get("data") if isinstance(r.get("data"), dict) else {}
        s = lambda v: v[:600] if isinstance(v, str) else ""       # noqa: E731
        x = {"kind": kind, "at": parse_utc(r.get("date")), "title": s(r.get("sourceTitle"))}
        if kind in ("grab", "import"):
            x["download"] = s(r.get("downloadId")).lower()
        if kind == "import":
            x.update(file=str(d.get("fileId") or ""), dropped=s(d.get("droppedPath")), imported=_legacy_base(s(d.get("importedPath"))))
        if kind == "rename":
            x.update(old=_legacy_base(s(d.get("sourceRelativePath") or d.get("sourcePath")) or x["title"]),
                     new=_legacy_base(s(d.get("relativePath") or d.get("path"))))
        out[r.get("episodeId") if app == "sonarr" else None].append(x)
    return out


def legacy_file_records(f, hist):
    """[(kind of clue, name)]: the names Radarr/Sonarr's records give for this very file. An import counts when it names
    this file's id (else its name), a grab when it is that import's download, a renaming when it came after the file
    was added and its new name leads to the name the file has now"""
    out = [("scene", str(f.get("sceneName") or ""))]
    orig = str(f.get("originalFilePath") or "").replace("\\", "/")
    out += [("original", x) for x in orig.split("/")[-2:]]
    names = {_legacy_base(f.get("relativePath") or f.get("path"))} - {""}
    added = parse_utc(f.get("dateAdded"))
    renames = [r for r in hist if r["kind"] == "rename" and added is not None and r["at"] is not None and r["at"] >= added]
    left, old = [r for r in renames if r["new"] and r["old"]], []
    while True:
        hit = [r for r in left if r["new"] in names]
        if not hit:
            break
        left = [r for r in left if r not in hit]
        old += [r["old"] for r in hit]
        names |= {r["old"] for r in hit}
    imports = [r for r in hist if r["kind"] == "import" and
               (r["file"] == str(f.get("id")) if r["file"] else bool(r["imported"]) and r["imported"] in names)]
    for r in imports:
        parts = r["dropped"].replace("\\", "/").split("/")
        out += [("import", x) for x in [r["title"], *parts[-2:]]]
    downloads = {r["download"] for r in imports} - {""}
    out += [("grab", r["title"]) for r in hist if r["kind"] == "grab" and r["download"] in downloads]
    out += [("rename", x) for x in old]
    return [(k, x) for k, x in dict.fromkeys(out) if x.strip()]


def legacy_group_verdict(model, f, hist, words=()):
    """{"group", "clue", "known"} when Radarr/Sonarr's own records make this file's group sure, else {"why"}: "none" (no
    record names a group), "misfit" (only names of another video: its codec or resolution differs, or can't be
    compared) or "differ" (the records name different groups). A name from inside the video file is never used"""
    good, bad = [], 0
    for kind, name in legacy_file_records(f, hist):
        g = legacy_name_group(model, name, words)
        if not g:
            continue
        if legacy_name_fits(model, name, f) is True:
            good.append((kind, g))
        else:
            bad += 1
    if not good:
        return {"why": "misfit" if bad else "none"}
    if len({legacy_crew(model, g) for _k, g in good}) > 1:
        return {"why": "differ"}
    kind, g = max(good, key=lambda x: LEGACY_CLUES.index(x[0]))
    return {"group": g, "clue": kind, "known": legacy_known_group(model, g) is not None and bool(RELABEL_GROUP_RX.match(g))}


def _legacy_mark(model, f):
    """what a file's answer rests on, so it is read again when any of it changed"""
    return stable_hash([LEGACY_GROUPS_RULE, model.d.get("version"), f.get("size"), str(f.get("releaseGroup") or ""),
                        _legacy_base(f.get("relativePath") or f.get("path")), str(f.get("dateAdded") or "")])


def legacy_title_rows(model, cli, app, it, files):
    """(sure rows, {file id: why it is left open}) of one title's legacy files, from one read of its history (and, for a
    series, of its episodes). A read that fails raises: a title that wasn't read has no answer"""
    episodes, words = {}, [it.get("title")]
    if app == "sonarr":
        got = cli.get(f"/episode?seriesId={it['id']}")
        if not isinstance(got, list):
            raise RuntimeError("the episode list wasn't one")
        for e in got:
            if isinstance(e, dict) and e.get("episodeFileId"):
                episodes.setdefault(e["episodeFileId"], []).append(e)
    rows = cli.get(f"/history/movie?movieId={it['id']}" if app == "radarr" else f"/history/series?seriesId={it['id']}")
    rows = rows.get("records") if isinstance(rows, dict) else rows
    if not isinstance(rows, list):
        raise RuntimeError("the history wasn't a list")
    hist = legacy_clean_history(rows, app, it["id"], {e.get("id") for v in episodes.values() for e in v})
    del rows
    sure, left = [], {}
    for f in files:
        eps = episodes.get(f["id"], [])
        own = hist.get(None, []) if app == "radarr" else [x for e in eps for x in hist.get(e.get("id"), [])]
        v = legacy_group_verdict(model, f, own, words + [e.get("title") for e in eps])
        if "why" in v:
            left[f["id"]] = v["why"]
            continue
        row = {"file": f["id"], "item": it["id"], "title": str(it.get("title") or "?")[:200], "size": f.get("size"),
               "name": _legacy_base(f.get("relativePath") or f.get("path"))[:300],
               "from": str(f.get("releaseGroup") or "").strip(), "to": v["group"], "clue": v["clue"], "known": v["known"]}
        if it.get("year"):
            row["year"] = it["year"]
        if app == "sonarr":
            row["season"] = f.get("seasonNumber")
        sure.append(row)
    return sure, left


def legacy_groups_scan(model, n, cli, app, old, deadline, save, log=print):
    """one library: every legacy file not read yet gets its answer. old: this library's part of the last report, whose
    answers stay while the file is the same. save(part) is called as it goes. -> the library's part of the report"""
    items = [i for i in cli.get("/movie" if app == "radarr" else "/series") or [] if isinstance(i, dict) and _plain_int(i.get("id"))]
    old = old if isinstance(old, dict) else {}
    seen = old.get("seen") if isinstance(old.get("seen"), dict) else {}
    had = {r["file"]: r for r in old.get("rows") or [] if isinstance(r, dict) and _plain_int(r.get("file"))}
    out = {"app": app, "at": now().isoformat(timespec="seconds"), "files": 0, "todo": 0, "not_read": 0, "done": False,
           "stopped": "", "rows": [], "seen": {}}
    todo = []
    for it in sorted(items, key=lambda i: i["id"]):
        mine = [f for _i, f in iter_files(cli, app, [it]) if isinstance(f, dict) and _plain_int(f.get("id"))
                and legacy_label_file(model, f)]
        out["files"] += len(mine)
        new = []
        for f in mine:
            was = seen.get(str(f["id"]))
            if isinstance(was, list) and len(was) == 2 and was[0] == _legacy_mark(model, f) and (was[1] != "sure" or f["id"] in had):
                out["seen"][str(f["id"])] = was
                if was[1] == "sure":
                    out["rows"].append(had[f["id"]])
            else:
                new.append(f)
        if new:
            todo.append((it, new))
    out["todo"] = sum(len(fs) for _it, fs in todo)
    saved, fails = time.monotonic(), 0
    for it, files in todo:
        if time.monotonic() >= deadline:
            out["stopped"] = "time"
            break
        try:
            if app == "radarr":              # the library's list leaves out some fields of a file: its own record has them
                files = [f for f in (cli.get(f"/moviefile/{f['id']}") for f in files) if isinstance(f, dict)
                         and _plain_int(f.get("id")) and legacy_label_file(model, f)]
            sure, left = legacy_title_rows(model, cli, app, it, files)
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            out["not_read"] += len(files)
            fails += 1
            log(f"  {n}: a title wasn't read ({redact(str(e))[:80]}); the next run tries it again")
            if fails >= LEGACY_GROUPS_FAILS:
                out["stopped"] = "no answer"
                break
            continue
        fails = 0
        out["rows"] += sure
        for f in files:
            out["seen"][str(f["id"])] = [_legacy_mark(model, f), left.get(f["id"], "sure")]
        out["todo"] -= len(files)
        if time.monotonic() - saved >= LEGACY_GROUPS_SAVE_S:
            save(out)
            saved = time.monotonic()
    out["done"] = not out["stopped"] and not out["not_read"]
    if out["done"]:
        out["todo"] = 0
    return out


def legacy_groups_counts(part):
    """{"sure", "known" (one the tier data ranks: the only ones offered), "none", "misfit", "differ"} of a library's part"""
    c = collections.Counter(v[1] for v in (part.get("seen") or {}).values() if isinstance(v, list) and len(v) == 2)
    return {"sure": c["sure"], "known": sum(1 for r in part.get("rows") or [] if r.get("known")),
            **{k: c[k] for k in ("none", "misfit", "differ")}}


def cmd_legacy_groups(model, args):
    """only reads: which release group do the files with a legacy label, or no group stored, really come from? The answer
    comes from Radarr and Sonarr's own records of each file (legacy_group_verdict). It stops after --minutes and the
    next run goes on; what is known stays known while the file is the same. Read only libraries are left out"""
    banner(model, "legacy-groups")
    clients = connect(model, args.only)
    need_an_answer(model, clients)
    path = state_path(model, LEGACY_GROUPS_REPORT)
    old = last_report(model, LEGACY_GROUPS_REPORT)
    was = old.get("instances") if isinstance(old.get("instances"), dict) else {}
    conf = model.c.get("instances") or {}
    insts = {k: v for k, v in was.items() if k in conf and isinstance(v, dict) and not model.protected(k)}
    mins = getattr(args, "minutes", None)
    deadline = time.monotonic() + 60 * max(1, min(mins if _plain_int(mins) else LEGACY_GROUPS_MINUTES, 24 * 60))
    at = now().isoformat(timespec="seconds")

    def save(n, part):
        insts[n] = part
        write_json_atomic(path, {"at": at, "instances": insts})
    for n, (cli, app, ver) in sorted(clients.items()):
        if app not in HISTORY_TYPES or model.protected(n):
            continue
        try:
            save(n, legacy_groups_scan(model, n, cli, app, None if getattr(args, "again", False) else was.get(n), deadline,
                                       lambda part, n=n: save(n, part)))
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            insts[n] = dict(insts.get(n) or {"app": app, "rows": [], "seen": {}, "files": 0, "todo": 0, "not_read": 0},
                            done=False, stopped="no answer")
            save(n, insts[n])
            print(f"  {n}: its files couldn't be read ({redact(str(e))[:80]}); what was known stays")
            continue
        p, c = insts[n], legacy_groups_counts(insts[n])
        print(f"\n===== {n}: {p['files']} file(s) with a legacy label or no group; {c['sure']} with a sure group "
              f"({c['known']} a rank knows)")
        print(f"  no record names a group: {c['none']}; only names of another video: {c['misfit']}; records that differ: {c['differ']}")
        for (a, b), k in collections.Counter((r["from"] or "(none)", r["to"]) for r in p["rows"]).most_common(15):
            print(f"  {k:5} x {a} -> {b}")
        if not p["done"]:
            print(f"  {p['todo']} file(s) still to read: run it again to go on")
    down = sorted(set(libs_not_read(model)))
    tot = [legacy_groups_counts(p) for p in insts.values()]
    print(f"\nLEGACY GROUPS: {sum(c['sure'] for c in tot)} of {sum(p.get('files') or 0 for p in insts.values())} file(s) have a "
          f"sure group; {sum(p.get('todo') or 0 for p in insts.values())} still to read. It only reads: nothing was changed"
          + (f"; not read: {', '.join(down)}" if down else ""))
    return 0
