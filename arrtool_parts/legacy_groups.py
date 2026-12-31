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
_LEGACY_CLOSED_RX = re.compile(r"(?:[\s._(\[-]([A-Za-z0-9_]{2,30}))?\)\s*(?:\[([^\[\]]{1,30})\])?\Z")    # "(1080p x265 Name) [Tag]"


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
    todo, until = [], legacy_until(cli)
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
            by = {f["id"]: f for f in files}
            for row in sure:
                if row["known"]:
                    row.update(legacy_scores(cli, it, by[row["file"]], row["to"], until.get(it.get("qualityProfileId"))))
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
    for cli, *_ in clients.values():
        cli.write_block = "legacy-groups only reads"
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


# ================================================================= legacy-relabel: the label and the name as one step a title
# docs/write-gates.md, "Give legacy files their real release group". The one write of this file: PUT the file's record with
# only releaseGroup changed, then RenameFiles for the same files (Client.legacy_group refuses anything else meanwhile).
LEGACY_RELABEL_MAX = 200                  # files a press, one library
LEGACY_RELABEL_MINUTES = 15               # no new title is started after this long
LEGACY_UNDO_MINUTES = 10                  # the same for an undo: the page gives an undo 15 minutes in all
LEGACY_RELABEL_WAIT_S = 60                # how long a title waits for the app's own searches and renames, and the upgrade search
LEGACY_RELABEL_UNDERSTOOD = "I read the list: give these files the real release group and rename them"
LEGACY_RELABEL_CHECKED = "I looked at the title that was done first in my media server, and it is fine"
LEGACY_RELABEL_PILOT = "legacy-groups-first.json"     # {library: {"title", "at"}}: the title each library's first press did
LEGACY_RELABEL_IDS_RX = re.compile(r"[1-9]\d{0,9}(?:,[1-9]\d{0,9})*\Z")
LEGACY_PLAN_KEYS = ("file", "size", "name", "rel", "new_rel", "from_raw", "to", "score", "after", "until", "list")
_LEGACY_NAMING_RX = re.compile(r"(?:-\{Release[ ._-]?Group\}|\{-Release[ ._-]?Group\})\Z", re.I)
_LEGACY_BUSY_COMMANDS = ("RenameFiles", "RenameMovie", "RenameSeries", "RssSync", "ProcessMonitoredDownloads", "ManualImport")


class LegacyJournal(Journal):
    """this write's journal: each row also names the kind, the title and the file, so a run that was cut off is found"""
    about = {}

    def write(self, inst, method, path, body, old=None, **extra):
        super().write(inst, method, path, body, old, **{**self.about, **extra})


def legacy_new_name(rel, old, new):
    """a file's name (or its path in the title's folder) with only the group changed, or None when it doesn't end in
    its old group. A file with no group stored gets it added, as "{-Release Group}" does"""
    stem, ext = os.path.splitext(str(rel or ""))
    if not stem or not re.match(r"\.[A-Za-z0-9]{2,4}\Z", ext):
        return None
    if not old:
        return None if GROUP_TAIL.search(stem) and legacy_tail_is_group(stem) else f"{stem}-{new}{ext}"
    return f"{stem[:-len(old)]}{new}{ext}" if stem.endswith("-" + old) else None


def legacy_tail_is_group(stem):
    """does a name with no group stored end in "-Something" that reads like one? Then its next name can't be told"""
    m = GROUP_TAIL.search(stem)
    return bool(m) and m.group(1).lower() not in LEGACY_NOT_A_GROUP


def legacy_score_after(cli, it, f, group):
    """(the score with the real group, "") as the app itself works it out (GET /parse with the new name), or (None, why)"""
    new = legacy_new_name(_legacy_base(f.get("relativePath") or f.get("path")), str(f.get("releaseGroup") or "").strip(), group)
    if new is None:
        return None, "its name doesn't end in its release group"
    res = cli.get("/parse?title=" + urllib.parse.quote(os.path.splitext(new)[0], safe=""))
    res = res if isinstance(res, dict) else {}
    hit = res.get("movie") or res.get("series")
    v = res.get("customFormatScore")
    if not isinstance(hit, dict) or hit.get("id") != it.get("id") or not isinstance(v, int) or isinstance(v, bool):
        return None, "Radarr/Sonarr gave no score for the new name"
    return v, ""


def legacy_scores(cli, it, f, group, until):
    """{"score", "after", "until", "list"} of one file: "safe" (the new score isn't lower), "lower" (it is, also when it
    still reaches the profile's until score; under that, the file can be replaced afterwards) or "unknown" (a score is
    missing: never offered)"""
    have = f.get("customFormatScore")
    have = have if isinstance(have, int) and not isinstance(have, bool) else None
    after, why = legacy_score_after(cli, it, f, group)
    if have is None or after is None or until is None:
        return {"score": have, "after": after, "until": until, "list": "unknown",
                "why": why or ("Radarr/Sonarr gave no score for the file" if have is None else "its profile wasn't read")}
    return {"score": have, "after": after, "until": until, "list": "safe" if after >= have else "lower"}


def legacy_replaceable(row):
    """can this file be replaced once it has its real group? Its new score is lower, and under the profile's until score"""
    s, a, u = (row.get(k) for k in ("score", "after", "until"))
    return all(isinstance(v, int) and not isinstance(v, bool) for v in (s, a, u)) and a < min(s, u)


def legacy_until(cli):
    """{profile id: its Upgrade Until score}"""
    return {p.get("id"): p.get("cutoffFormatScore") for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)
            and isinstance(p.get("cutoffFormatScore"), int) and not isinstance(p.get("cutoffFormatScore"), bool)}


def legacy_naming_refusal(cli, app):
    """why this library's files can't be renamed into their real group, or "" """
    nm = cli.get("/config/naming")
    if not isinstance(nm, dict):
        return "its naming settings couldn't be read"
    if nm.get("renameMovies" if app == "radarr" else "renameEpisodes") is not True:
        return "it doesn't rename files (Settings → Media Management), so a new group would never reach the name"
    keys = ("standardMovieFormat",) if app == "radarr" else ("standardEpisodeFormat", "dailyEpisodeFormat", "animeEpisodeFormat")
    if not all(_LEGACY_NAMING_RX.search(str(nm.get(k) or "").strip()) for k in keys):
        return "its naming format doesn't end in the release group (-{Release Group}), which this needs"
    return ""


def legacy_library_refusal(model, n):
    cfg = model.inst(n)
    if cfg is None or cfg.get("app") not in ("radarr", "sonarr"):
        return f"{n} is not a Radarr or Sonarr library in the config"
    return f"{n} is protected (Read only): its files are never changed here" if model.protected(n) else ""


def _legacy_title(cli, app, item):
    """the title's record read now, or None when the app doesn't have it any more"""
    try:
        it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{item}")
    except RuntimeError as e:
        if "HTTP 404" not in str(e):
            raise
        return None
    return it if isinstance(it, dict) and it.get("id") == item else None


def _legacy_files(cli, app, ids):
    """{file id: its record read now}; one that is gone is left out"""
    out = {}
    for i in ids:
        try:
            f = cli.get(f"/{'moviefile' if app == 'radarr' else 'episodefile'}/{i}")
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            continue
        if isinstance(f, dict) and f.get("id") == i:
            out[i] = f
    return out


def _legacy_waiting(cli, app, item):
    """the app's own rename preview of one title -> {file id: (name now, new name)}, both as the app writes them"""
    got = cli.get(f"/rename?movieId={item}" if app == "radarr" else f"/rename?seriesId={item}")
    if not isinstance(got, list):
        raise RuntimeError("the rename preview couldn't be read")
    k = "movieFileId" if app == "radarr" else "episodeFileId"
    return {r[k]: (str(r.get("existingPath") or ""), str(r.get("newPath") or "")) for r in got
            if isinstance(r, dict) and _plain_int(r.get(k))}


def _legacy_busy(cli):
    """what the app does now that a relabel must wait for, or "" """
    for c in get_list(cli, "/command"):
        name = str(c.get("name") or "") if isinstance(c, dict) else ""
        if c.get("status") in ("queued", "started") and (name.endswith("Search") or name in _LEGACY_BUSY_COMMANDS):
            return name
    return ""


def _legacy_lock(model, cli):
    """-> the upgrade search's lock, held, with the app idle; or a str: why not. Waits LEGACY_RELABEL_WAIT_S at most"""
    until = time.monotonic() + LEGACY_RELABEL_WAIT_S
    while True:
        why = _legacy_busy(cli)
        if why:
            why = f"the app is busy ({why})"
        else:
            try:
                lock = take_sweep_lock(state_path(model, "sweep.lock"), lambda _held: "the upgrade search is searching now")
            except Abort as e:
                why = str(e)
            else:
                again = _legacy_busy(cli)
                if not again:
                    return lock
                lock.release()
                why = f"the app is busy ({again})"
        if time.monotonic() >= until:
            return why
        time.sleep(5)


LEGACY_OTHER_NAME = "the app would give it another name than the old one with only the group changed"


def _legacy_rename(cli, app, journal, n, item, want):
    """the rename of files that carry their new label already. want: {file id: (name now, new name)}. First the app's own
    preview must show exactly that; else nothing is sent. -> "" or why it isn't done"""
    shown = _legacy_waiting(cli, app, item)
    if any(shown.get(i) != w for i, w in want.items()):
        return LEGACY_OTHER_NAME
    body = {"name": "RenameFiles", "movieId" if app == "radarr" else "seriesId": item, "files": sorted(want)}
    try:
        wait_command(cli, journaled_write(cli, journal, n, "POST", "/command", body, journal_summary(body)))
    except Abort as e:
        return redact(str(e))[:160]
    return ""


def _legacy_put_back(cli, app, journal, n, it, rows):
    """the old label, then the old name, of a title's files, each only while it is as this run left it. -> the files that
    couldn't be put back: [(file id, name, why, for good)]. for good: another try can't change it"""
    bad, todo, item = [], {}, it["id"]
    now_is = _legacy_files(cli, app, [r["file"] for r in rows])
    cli.legacy_group = {"item": item, "files": {r["file"]: (r["to"], r["from_raw"]) for r in rows}}
    for r in rows:
        f = now_is.get(r["file"])
        have = str((f or {}).get("releaseGroup") or "")
        if f is None or f.get("size") != r["size"] or have not in (r["to"], r["from_raw"]) or \
                f.get("relativePath") not in (r["rel"], r["new_rel"]):
            bad.append((r["file"], r["name"], "it is gone or was changed since", True))
            continue
        if have == r["to"] and not write_label(cli, app, journal, n, f, r["from_raw"], r["to"], it):
            bad.append((r["file"], r["name"], "its label was changed since", True))
            continue
        if f["relativePath"] != r["rel"]:
            todo[r["file"]] = (f["relativePath"], r["rel"])
    if todo:
        cli.legacy_group = {"item": item, "files": {i: () for i in todo}}
        why = _legacy_rename(cli, app, journal, n, item, todo)
        after = _legacy_files(cli, app, todo)
        for r in rows:
            if r["file"] in todo and (after.get(r["file"]) or {}).get("relativePath") != r["rel"]:
                bad.append((r["file"], r["name"], "it has its old label again, but not its old name" + (f": {why}" if why else ""), False))
    return bad


def _legacy_keep_new(cli, app, journal, n, it, rows, bad, undo):
    """files whose old name the app doesn't give any more (its naming settings changed): their new label goes back beside
    their new name, so that none is left half undone and holds up later runs. Nothing was sent for their names.
    -> bad, with those said for good and the setting named. undo: the title of an undo, not of a press"""
    ids = {b[0] for b in bad if not b[3] and b[2].endswith(LEGACY_OTHER_NAME)}
    mine = [r for r in rows if r["file"] in ids]
    if not mine:
        return bad
    now_is, kept = _legacy_files(cli, app, sorted(ids)), set()
    cli.legacy_group = {"item": it["id"], "files": {r["file"]: (r["from_raw"], r["to"]) for r in mine}}
    for r in mine:
        f = now_is.get(r["file"]) or {}
        if f.get("relativePath") == r["new_rel"] and write_label(cli, app, journal, n, f, r["to"], r["from_raw"], it):
            kept.add(r["file"])
    why = legacy_naming_refusal(cli, app) or "its naming format gives another name than the old one"
    then = "undo this run again" if undo else "undo this run (Activity log → Undo)"
    return [(b[0], b[1], f"{LEGACY_KEPT}: {n}: {why}. Set {LEGACY_NAMING_SETTING} back as it was, then {then}", True)
            if b[0] in kept else b for b in bad]


LEGACY_KEPT = "it keeps its new label and name"
LEGACY_NAMING_SETTING = "Rename files and the naming format (Settings → Media Management)"


def _legacy_close(journal, n, rows, result):
    """the last row of each file of a title: what became of it. A file of a plan without one is open (legacy_open_titles)"""
    for r in rows:
        journal.write(n, "RENAME", r["rel"][:300], r["new_rel"][:300], file=r["file"], result=result)


def _legacy_finish(cli, app, journal, n, it, rows, renamed=False):
    """the labels are set: rename (unless renamed: the names are new already), then read everything again. -> "" when all
    is as it should be, else what is off"""
    why = "" if renamed else _legacy_rename(cli, app, journal, n, it["id"], {r["file"]: (r["rel"], r["new_rel"]) for r in rows})
    if why:
        return why
    now_is = _legacy_files(cli, app, [r["file"] for r in rows])
    for r in rows:
        f = now_is.get(r["file"])
        if f is None:
            return "a file is gone since"
        if f.get("relativePath") != r["new_rel"] or str(f.get("releaseGroup") or "") != r["to"]:
            return "the file doesn't have its new name and label"
        v = f.get("customFormatScore")
        if not isinstance(v, int) or isinstance(v, bool) or v < r["after"] and not (
                r["list"] == "safe" and v >= r["score"]):
            return f"its score is {v} now, lower than the {r['after']} the app said before"
    return ""


def _legacy_undo_step(cli, app, journal, n, it, rows, off, undo=False):
    """put a title back and say how it went: ("stuck" | "back", off, [(name, why)])"""
    bad = _legacy_put_back_said(cli, app, journal, n, it, rows, undo)
    return ("stuck" if bad else "back"), off, [(b[1], b[2]) for b in bad]


def _legacy_put_back_said(cli, app, journal, n, it, rows, undo):
    """put a title back, its journal rows closed -> [(file id, name, why, for good)] not put back. A file another try may still put
    back stays open in the journal. One of a press that keeps its new label and name is closed as "kept": that run's Undo takes it"""
    try:
        busy = _legacy_busy(cli)
        if busy.startswith("Rename"):          # its answer was late: a file it renames after the put-back would keep the wrong name
            raise RuntimeError("the app is still renaming files. Finish it… on To fix does the rest once it is done")
        bad = _legacy_keep_new(cli, app, journal, n, it, rows, _legacy_put_back(cli, app, journal, n, it, rows), undo)
    except (RuntimeError, Abort, *NO_ANSWER_ERRORS) as e:
        return [(r["file"], r["name"], change_stopped(e), False) for r in rows]
    left, tries = {b[0] for b in bad}, {b[0] for b in bad if not b[3]}
    _legacy_close(journal, n, [r for r in rows if r["file"] not in left], "back")
    kept = {b[0] for b in bad if b[3] and b[2].startswith(LEGACY_KEPT)} if not undo else set()
    _legacy_close(journal, n, [r for r in rows if r["file"] in kept], "kept")
    _legacy_close(journal, n, [r for r in rows if r["file"] in left - tries - kept], "left")
    return bad


def legacy_relabel_title(model, n, cli, app, it, rows, journal):
    """one title: checks, label, rename, read again. -> ("done" | "skipped" | "busy" | "back" | "stuck", words, [(file, why)])"""
    item = it["id"]
    lock = _legacy_lock(model, cli)
    if isinstance(lock, str):
        return "busy", lock, []
    try:
        f_now = _legacy_files(cli, app, [r["file"] for r in rows])     # under the lock: another press may just have done it
        if any(r["file"] not in f_now or _legacy_mark(model, f_now[r["file"]]) != r["mark"] for r in rows):
            return "skipped", "a file of it was changed since the list", []
        if get_list(cli, f"/queue/details?movieId={item}" if app == "radarr" else f"/queue/details?seriesId={item}"):
            return "skipped", "a download of it is in the queue", []
        if set(_legacy_waiting(cli, app, item)) & set(f_now):
            return "skipped", "another rename waits for its files", []
        journal.about = {"kind": LEGACY_RELABEL_KIND, "item": item}
        journal.write(n, "PLAN", f"title/{item}", {"files": [{k: r[k] for k in LEGACY_PLAN_KEYS} for r in rows]},
                      title=str(it.get("title") or "?")[:200])
        off = ""
        try:
            cli.legacy_group = {"item": item, "files": {r["file"]: (r["from_raw"], r["to"]) for r in rows}}
            for r in rows:
                if not write_label(cli, app, journal, n, f_now[r["file"]], r["to"], r["from_raw"], it):
                    off = "a file's label was changed since the list"
                    break
            off = off or _legacy_finish(cli, app, journal, n, it, rows)
        except (RuntimeError, Abort, *NO_ANSWER_ERRORS) as e:
            off = change_stopped(e)
        if not off:
            _legacy_close(journal, n, rows, "done")
            return "done", "", []
        return _legacy_undo_step(cli, app, journal, n, it, rows, off)
    finally:
        cli.legacy_group = None
        journal.about = {}
        lock.release()


def legacy_open_titles(state_dir):
    """the titles a relabel run began and didn't end (it was cut off, or couldn't put one back), from its journals:
    [{"library", "item", "title", "files": [row], "journal"}]. A journal that can't be read whole is one too ("unread"), with the
    titles its good lines name ("names")"""
    out, d = [], os.path.join(state_dir, "journals")
    try:
        names = sorted(f for f in os.listdir(d) if re.match(r"legacy-group-(?:undo-)?\d{8}-\d{6}\.jsonl\Z", f))
    except FileNotFoundError:
        return []
    for f in names:
        plans, ends, whole = {}, set(), True
        try:
            with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                for x in fh:
                    try:
                        r = json.loads(x)
                    except ValueError:
                        if x.endswith("\n") and x.strip() and not cut_row(x):
                            whole = False            # damaged any other way: it may have been a plan
                        continue                     # a line a stop cut short: a plan is whole before its first write
                    if not isinstance(r, dict) or r.get("kind") != LEGACY_RELABEL_KIND:
                        continue
                    if r.get("method") == "PLAN":
                        plans[(r.get("instance"), r.get("item"))] = r
                        ends -= {(r.get("instance"), x["file"]) for x in r["body"]["files"]}
                    elif r.get("method") == "RENAME" and r.get("result"):
                        ends.add((r.get("instance"), r.get("file")))
        except (OSError, ValueError):
            whole = False
        if not whole:
            out.append({"library": "", "item": 0, "title": "", "files": [], "journal": f, "unread": True,
                        "names": sorted({f"{r.get('title') or '?'} ({n})" for (n, _item), r in plans.items()})})
            continue
        for (n, item), r in plans.items():
            left = [x for x in r["body"]["files"] if (n, x["file"]) not in ends]
            if left:
                out.append({"library": n, "item": item, "title": str(r.get("title") or "?"), "files": left, "journal": f,
                            "undo": r["body"].get("undo") is True})
    return out


def legacy_unread_words(o):
    """what to do about a journal that can't be read whole (legacy_open_titles "unread"): it stops every run until it is moved"""
    names = o.get("names") or []
    return (f"the journal {o['journal']} can't be read whole, so a run that was cut off can't be ruled out. Look at its titles in "
            "Radarr/Sonarr" + (f" ({', '.join(names[:5])}{f' and {len(names) - 5} more' if len(names) > 5 else ''})" if names else "") +
            ": each file's name must end in the release group stored for it. Then move that journal out of the journals folder in "
            "Optimizearr's state folder and try again. The run in it can't be undone any more")


def legacy_finish_open(model, clients, log=print, needs=None):
    """finish, or put back, each title an earlier run left between its label and its name. -> [why one is still open]. needs: the
    libraries the run writes to; a title left open in another one, whose app doesn't answer, is busy or answers with an error, is said
    and holds up nothing, as long as nothing was sent for it just now"""
    bad = []

    def hold(o, why, sent=False):
        words = f"{o['title']} ({o['library']})"
        if sent or needs is None or o["library"] in needs:
            bad.append(f"{words}: {why}")
        else:
            log(f"  {words}: an earlier run was cut off here, and it can't be finished now ({why}). It is finished later")
    for o in legacy_open_titles(state_path(model)):
        n = o["library"]
        words = f"{o['title']} ({n})"
        if o.get("unread"):
            bad.append(legacy_unread_words(o))
            continue
        if legacy_library_refusal(model, n):
            log(f"  {words}: an earlier run was cut off here, and its library can't be changed from here now. Look at it in the app")
            continue
        if n not in clients:
            hold(o, "its library doesn't answer now")
            continue
        cli, app, _ver = clients[n]
        journal = LegacyJournal(state_path(model, "journals", o["journal"]))
        try:
            lock = _legacy_lock(model, cli)
        except (RuntimeError, *NO_ANSWER_ERRORS) as e:
            lock = redact(str(e) or type(e).__name__)[:160]
        if isinstance(lock, str):
            hold(o, lock)
            continue
        was = os.path.getsize(journal.path)              # every write is journaled first: the same size, nothing was sent
        try:
            journal.about = {"kind": LEGACY_RELABEL_KIND, "item": o["item"]}
            rows = o["files"]
            try:
                it = _legacy_title(cli, app, o["item"]) or {"id": o["item"], "title": o["title"]}
                now_is = _legacy_files(cli, app, [r["file"] for r in rows])
                whole = not o["undo"] and len(now_is) == len(rows) and all(
                    str(now_is[r["file"]].get("releaseGroup") or "") == r["to"] and now_is[r["file"]].get("size") == r["size"] for r in rows)
                why = "it was cut off"
                if whole:
                    cli.legacy_group = {"item": o["item"], "files": {r["file"]: () for r in rows}}
                    named = {now_is[r["file"]].get("relativePath") == r["new_rel"] for r in rows}
                    why = _legacy_finish(cli, app, journal, n, it, rows, renamed=named == {True})
                    if not why:
                        _legacy_close(journal, n, rows, "done")
                        log(f"  {words}: an earlier run was cut off here; it is finished now")
                        continue
                res, _w, left = _legacy_undo_step(cli, app, journal, n, it, rows, why, o["undo"])
            except (RuntimeError, Abort, *NO_ANSWER_ERRORS) as e:
                hold(o, redact(str(e) or type(e).__name__)[:160], os.path.getsize(journal.path) != was)
                continue
            log(f"  {words}: an earlier run was cut off here; " + ("it is put back as it was" if res == "back" else
                "not put back: " + "; ".join(f"{a} ({b})" for a, b in left)))
            still = [x for x in legacy_open_titles(state_path(model)) if (x["library"], x["item"], x["journal"]) == (n, o["item"], o["journal"])]
            if still:
                hold(o, left[0][1] if left else "not put back", os.path.getsize(journal.path) != was)
        finally:
            cli.legacy_group = None
            lock.release()
    return bad


def _legacy_listed(model, n, ids, kind):
    """the report's rows a press may name -> ({file id: row}, [why a pick is left out])"""
    part = (last_report(model, LEGACY_GROUPS_REPORT).get("instances") or {}).get(n) or {}
    rows = {r["file"]: r for r in part.get("rows") or [] if isinstance(r, dict) and r.get("known") and r.get("list") == kind}
    ids = list(rows)[:LEGACY_RELABEL_MAX] if ids is None else ids
    return {i: rows[i] for i in ids if i in rows}, [i for i in ids if i not in rows]


def legacy_relabel_rows(model, n, cli, app, want, kind):
    """every picked file read now: (rows by title [(it, [row])], refused rows). A file that changed since the look, whose new
    score isn't known, or that belongs on the other list now, is refused with the reason"""
    until, titles, refused, news = legacy_until(cli), {}, [], {}
    for i, r in want.items():
        no = lambda why, r=r: refused.append({"file": r["file"], "title": r["title"], "name": r["name"], "why": why})   # noqa: E731
        f = _legacy_files(cli, app, [i]).get(i)
        if f is None:
            news[i] = None
            no("it is gone from Radarr/Sonarr")
            continue
        rel, raw = str(f.get("relativePath") or ""), str(f.get("releaseGroup") or "")
        if _legacy_base(rel) != r["name"] or f.get("size") != r["size"] or raw.strip() != r["from"] or not legacy_label_file(model, f):
            news[i] = None
            no("it was changed since the last look for groups")
            continue
        if r["item"] not in titles:
            titles[r["item"]] = (_legacy_title(cli, app, r["item"]) or {}, [])
        it, rows = titles[r["item"]]
        s = legacy_scores(cli, it, f, r["to"], until.get(it.get("qualityProfileId"))) if it.get("id") == r["item"] else {"list": ""}
        if s["list"]:
            news[i] = s
        if s["list"] != kind:
            no(s.get("why") or ("its score would drop: it is on the other list now" if s["list"] == "lower" else
                                "its score doesn't drop any more: it is on the other list now" if s["list"] else "its title couldn't be read"))
            continue
        rows.append({"file": i, "size": f["size"], "name": r["name"], "rel": rel, "new_rel": legacy_new_name(rel, raw.strip(), r["to"]),
                     "from_raw": raw, "to": r["to"], "clue": r["clue"], "title": r["title"], "mark": _legacy_mark(model, f), **s})
    _legacy_note_listed(model, n, news)
    return [(it, rows) for it, rows in titles.values() if rows], refused


def cmd_legacy_relabel(model, args):
    """give files the group legacy-groups found sure, and the name that goes with it: one library a run, title by title, the
    label and the name as one step. A dry run without --apply. --apply needs --understood, and --checked once the library's
    first title is done. The first run in a library does one title. With --page the last line is JSON"""
    if args.apply:
        report_only_gate("legacy-relabel --apply")          # before a journal or a list says anything of a run that can't write
    if getattr(args, "undo", None):
        return legacy_relabel_undo(model, args)
    n, kind, page = args.library, args.list, bool(getattr(args, "page", False))
    if getattr(args, "finish", False):
        return legacy_relabel_finish(model, args, page)
    if not n:
        die("legacy-relabel: name the library with --library")
    if args.apply and not args.understood:
        die(f"legacy-relabel --apply needs --understood (the confirm page's tick box: \"{LEGACY_RELABEL_UNDERSTOOD}\"); "
            "nothing was changed")
    why = legacy_library_refusal(model, n)
    if why:
        die(f"legacy-relabel: {why}")
    ids = getattr(args, "files", None)
    if ids is not None:
        ids = list(dict.fromkeys(int(x) for x in ids.split(","))) if LEGACY_RELABEL_IDS_RX.match(ids) else []
        if not 0 < len(ids) <= LEGACY_RELABEL_MAX:
            die(f"legacy-relabel: --files is 1 to {LEGACY_RELABEL_MAX} file ids, comma-separated; nothing was changed")
    elif args.apply and kind == "lower":
        die("legacy-relabel: name the files that score lower afterwards with --files; nothing was changed")
    pilots = last_report(model, LEGACY_RELABEL_PILOT)
    first = pilots.get(n) if isinstance(pilots.get(n), dict) else None
    if args.apply and first and not getattr(args, "checked", False):
        die(f"legacy-relabel --apply needs --checked (\"{LEGACY_RELABEL_CHECKED}\": {first.get('title')}); nothing was changed")
    buf, said = io.StringIO(), []
    opens = legacy_open_titles(state_path(model))
    with contextlib.redirect_stdout(buf if page else sys.stdout):
        banner(model, "legacy-relabel")
        clients = connect(model, sorted({n} | {o["library"] for o in opens if o["library"] and model.inst(o["library"])}))
    if n not in clients:
        die(f"legacy-relabel: {n} doesn't answer now; nothing was changed")
    cli, app, _ver = clients[n]
    if args.apply and opens:
        bad = legacy_finish_open(model, clients, said.append, needs={n})
        if bad:
            die("an earlier run was cut off and isn't finished yet, so nothing new was started: " + "; ".join(bad))
    why = legacy_naming_refusal(cli, app)
    if why:
        die(f"legacy-relabel: {n}: {why}; nothing was changed")
    want, gone = _legacy_listed(model, n, ids, kind)
    titles, refused = legacy_relabel_rows(model, n, cli, app, want, kind)
    refused += [{"file": i, "title": "", "name": "", "why": "it isn't on this list any more"} for i in gone]
    more = 0
    if not first and len(titles) > 1:
        more = sum(len(rows) for _it, rows in titles[1:])
        titles = titles[:1]
    done, left, stopped, rows_out = 0, 0, "", []
    journal = LegacyJournal(state_path(model, "journals", f"{LEGACY_RELABEL_KIND}-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    end = time.monotonic() + 60 * LEGACY_RELABEL_MINUTES
    for it, rows in titles:
        res = ""
        if args.apply and not stopped and time.monotonic() >= end:
            stopped = "the time for one press is over: press again for the rest"
        if args.apply and not stopped:
            try:
                res, words, bad = legacy_relabel_title(model, n, cli, app, it, rows, journal)
            except (RuntimeError, Abort, *NO_ANSWER_ERRORS) as e:
                res, words, bad = "busy", read_stopped(e), []            # before its first write: nothing of it changed
            if res == "done":
                done += len(rows)
                if not first:
                    first = {"title": str(it.get("title") or "?")[:200], "at": now().isoformat(timespec="seconds")}
                    write_json_atomic(state_path(model, LEGACY_RELABEL_PILOT), {**pilots, n: first})
                _legacy_note_listed(model, n, {r["file"]: None for r in rows})
            elif res == "skipped":
                left += len(rows)
                refused += [{"file": r["file"], "title": r["title"], "name": r["name"], "why": words} for r in rows]
            elif res == "busy":
                stopped = words
            else:
                _legacy_note_listed(model, n, {r["file"]: {"list": "unknown", "why": f"a press put it back: {words}"[:200]} for r in rows})
                stopped = f"{it.get('title')}: {words}. " + ("It has its old label and name again" if res == "back" else
                                                            "Not put back: " + "; ".join(f"{a} ({b})" for a, b in bad))
        rows_out += [{"file": r["file"], "title": r["title"], "name": r["name"], "new": _legacy_base(r["new_rel"]), "from": r["from_raw"],
                      "to": r["to"], "clue": r["clue"], "size": r["size"], "score": r["score"], "after": r["after"], "until": r["until"], "result": res}
                     for r in rows if res != "skipped"]
    count = sum(len(rows) for _it, rows in titles)
    summary = said + ([f"{done} of {count} file(s) have their real group and name now"] if args.apply else
                      [f"{count} file(s) can get their real group" + (f"; {len(refused)} left as they are" if refused else "")])
    if more:
        summary.append(f"the first press in {n} does one title only. Look at it in your media server, then press again for the other {more}")
    if args.apply and left:
        summary.append(f"{left} left alone (said why)")
    if stopped:
        summary.append(f"stopped: {stopped}")
    if not args.apply and opens:
        summary.append("an earlier run was cut off: this finishes or puts back its title first (" +
                       ", ".join(o["title"] or o["journal"] for o in opens[:5]) + ")")
    jname = os.path.basename(journal.path) if journal and os.path.exists(journal.path) else None
    if page:
        print(json.dumps({"ok": not stopped, "library": n, "list": kind, "rows": rows_out, "refused": refused, "more": more,
                          "first": first, "summary": summary, "journal": jname}))
    else:
        for r in rows_out:
            print(f"  {r['title'][:40]:40} {r['from'] or '(none)'} -> {r['to']}  score {r['score']} -> {r['after']}\n"
                  f"      {r['name']}\n      {r['new']}")
        for r in refused:
            print(f"  left as it is: {r['name'] or r['file']}: {r['why']}")
        for x in summary:
            print("  " + x)
        print(f"journal: {jname}" if jname else "nothing was sent" + ("" if args.apply else " (a dry run: add --apply --understood)"))
    return 1 if stopped else 0


def _legacy_note_listed(model, n, news):
    """what a press learned goes into the report's lists. news: {file id: None (it has its group now, or is another file:
    off the lists, and looked at again next time) or its scores and list}"""
    rep = last_report(model, LEGACY_GROUPS_REPORT)
    part = (rep.get("instances") or {}).get(n)
    if not isinstance(part, dict) or not news:
        return
    gone = {i for i, s in news.items() if s is None}
    part["rows"] = [{**{k: v for k, v in r.items() if k != "why"}, **(news.get(r.get("file")) or {})}
                    for r in part.get("rows") or [] if r.get("file") not in gone]
    part["seen"] = {k: v for k, v in (part.get("seen") or {}).items() if k not in {str(i) for i in gone}}
    write_json_atomic(state_path(model, LEGACY_GROUPS_REPORT), rep)


def legacy_relabel_finish(model, args, page):
    """only the titles an earlier run left between label and name: finished, or put back. A dry run lists them"""
    if args.apply and not args.understood:
        die("legacy-relabel --finish --apply needs --understood; nothing was changed")
    opens, said, bad = legacy_open_titles(state_path(model)), [], []
    if args.apply and opens:
        with contextlib.redirect_stdout(io.StringIO()):
            clients = connect(model, sorted({o["library"] for o in opens if model.inst(o["library"])}))
        bad = legacy_finish_open(model, clients, lambda x: said.append(x.strip()))
    rows = [{"title": o["title"] or o["journal"], "library": o["library"], "files": len(o["files"])} for o in opens]
    summary = said + [f"not finished: {x}" for x in bad] or [f"{len(rows)} title(s) were left halfway"]
    print(json.dumps({"ok": not bad, "rows": rows, "refused": [], "more": 0, "first": None, "summary": summary, "journal": None})
          if page else "\n".join(summary))
    return 1 if bad else 0


def legacy_undo_titles(model, clients, rows):
    """a run's titles as it left them: ([(library, title record, [row])], [(name, why it is left alone)], whether a whole library
    was left alone: Read only, no answer or another naming setting)"""
    plans, done, sent = {}, set(), {}
    for r in rows:
        if r.get("kind") != LEGACY_RELABEL_KIND:
            continue
        k = (r.get("instance"), r.get("item"))
        if r.get("method") == "PLAN":
            plans.setdefault(k, {}).update({x["file"]: x for x in r["body"]["files"]})
        elif r.get("method") == "RENAME" and r.get("result") in ("done", "kept"):
            done.add((k[0], r.get("file")))
        elif r.get("method") == "PUT":
            sent[(k[0], str(r.get("path") or "").rsplit("/", 1)[-1])] = r
    out, left, its, held = [], [], collections.defaultdict(dict), False
    naming = {}                                          # {library: why no old name can come back there now}
    for (n, item), files in plans.items():
        files = [x for i, x in files.items() if (n, i) in done]
        if not files:
            continue
        why = legacy_library_refusal(model, n) or ("" if n in clients else f"{n} doesn't answer now")
        if not why:
            if n not in naming:
                naming[n] = legacy_naming_refusal(*clients[n][:2])
            why = naming[n] and f"{n}: {naming[n]}. Set {LEGACY_NAMING_SETTING} back as it was, then undo this run again"
        if why:
            left += [(x["name"], why) for x in files]
            held = True
            continue
        cli, app, _ver = clients[n]
        it, now_is, back = _legacy_title(cli, app, item), _legacy_files(cli, app, [x["file"] for x in files]), []
        for x in files:
            f = now_is.get(x["file"])
            if it is None or f is None:
                left.append((x["name"], "it is gone from Radarr/Sonarr"))
                continue
            why = undo_other_title(cli, app, sent.get((n, str(x["file"]))) or {}, f, its[n])
            if why or f.get("size") != x["size"] or f.get("relativePath") != x["new_rel"] or str(f.get("releaseGroup") or "") != x["to"]:
                left.append((x["name"], why or "it was replaced or changed since"))
                continue
            back.append(x)
        if back:
            out.append((n, it, back))
    return out, left, held


LEGACY_UNDO_SAID = ("the journal's ", "may have been applied: ")


def legacy_relabel_undo(model, args):
    """put back the old group and the old name of what one legacy-relabel run changed, title by title. A file replaced or
    changed since is left alone and named. A dry run without --apply; --apply needs --understood"""
    if args.apply and not args.understood:
        die("legacy-relabel --undo --apply needs --understood; nothing was changed")
    page, said, buf = bool(getattr(args, "page", False)), [], io.StringIO()

    def is_run(rows):
        return any(r.get("kind") == LEGACY_RELABEL_KIND and r.get("method") == "PLAN" for r in rows)
    with contextlib.redirect_stdout(buf if page else sys.stdout):
        banner(model, "legacy-relabel --undo")
        rows = undo_journal(args.undo)
        if not is_run(rows):
            die("legacy-relabel --undo: this journal isn't a legacy-relabel run; nothing was changed")
        rows = before_rebuild(model, rows)
        if not is_run(rows):
            die("legacy-relabel --undo: this run is from before the rebuild of its library, so the numbers in it can be other "
                "titles' now; nothing was changed")
        # what the readers left out is said on the page too (the command line has printed it)
        said += [x.strip() for x in buf.getvalue().splitlines() if x.strip().startswith(LEGACY_UNDO_SAID) or "from before" in x]
        opens = legacy_open_titles(state_path(model)) if args.apply else []
        clients = connect(model, sorted({r["instance"] for r in rows if model.inst(r.get("instance"))} |
                                        {o["library"] for o in opens if model.inst(o["library"])}))
        if opens:
            bad = legacy_finish_open(model, clients, said.append, needs={r.get("instance") for r in rows})
            if bad:
                die("an earlier run was cut off and isn't finished yet, so nothing was undone: " + "; ".join(bad))
        titles, left, held = legacy_undo_titles(model, clients, rows)
    journal = LegacyJournal(state_path(model, "journals", f"{LEGACY_RELABEL_KIND}-undo-{now():%Y%m%d-%H%M%S}.jsonl")) if args.apply else None
    k, done, more, stopped, out = 0, 0, 0, "", []
    failed = bool(args.apply and held)
    end = time.monotonic() + 60 * LEGACY_UNDO_MINUTES
    for n, it, files in titles:
        if k and k + len(files) > LEGACY_RELABEL_MAX or stopped or args.apply and time.monotonic() >= end:
            more += len(files)
            continue
        k += len(files)
        if args.apply:
            why = _legacy_undo_title(model, n, *clients[n][:2], it, files, journal)
            if isinstance(why, str):
                stopped = f"{it.get('title')}: {why}"
                more += len(files)
                continue
            left += [b[1:3] for b in why]
            done += len(files) - len(why)
            failed = failed or bool(why)
            if any(not b[3] for b in why):               # a write without an answer: nothing more is sent, as in a press
                stopped = f"{it.get('title')}: {next(b[2] for b in why if not b[3])}"
            gone = {b[0] for b in why}
            files = [x for x in files if x["file"] not in gone]
        out += [{"title": str(it.get("title") or "?")[:200], "change": f"{n}: {x['name']}", "from": x["to"], "to": x["from_raw"] or "(none)"}
                for x in files]
    summary = said + ([f"{done} file(s) have their old group and name again"] if args.apply else
                      [f"{k} file(s) can get their old group and name back"])
    summary += [f"{len(left)} left alone: " + ", ".join(f"{a} ({b})" for a, b in left[:5])] if left else []
    summary += [f"{more} more: undo this run again for them"] if more else []
    summary += [f"stopped: {stopped}"] if stopped else []
    if page:
        print(json.dumps({"ok": not (stopped or failed), "rows": out, "more": 0, "summary": summary}))      # what waits is said in the summary
    else:
        for x in out:
            print(f"  {x['title'][:40]:40} {x['from']} -> {x['to']}")
        for x in summary:
            print("  " + x)
        print("" if args.apply else "nothing was sent (a dry run: add --apply --understood)")
    return 1 if stopped or failed else 0


def _legacy_undo_title(model, n, cli, app, it, files, journal):
    """one title of an undo -> [(file id, name, why, for good)] not put back, or a str: why nothing of it was sent or the undo
    stops"""
    item = it["id"]
    try:
        lock = _legacy_lock(model, cli)
    except (RuntimeError, *NO_ANSWER_ERRORS) as e:
        return read_stopped(e)
    if isinstance(lock, str):
        return lock
    try:
        if get_list(cli, f"/queue/details?movieId={item}" if app == "radarr" else f"/queue/details?seriesId={item}"):
            return "a download of it is in the queue"
        if set(_legacy_waiting(cli, app, item)) & {x["file"] for x in files}:
            return "another rename waits for its files"
        journal.about = {"kind": LEGACY_RELABEL_KIND, "item": item}
        journal.write(n, "PLAN", f"title/{item}", {"files": files, "undo": True}, title=str(it.get("title") or "?")[:200])
        return _legacy_put_back_said(cli, app, journal, n, it, files, True)
    except (RuntimeError, *NO_ANSWER_ERRORS) as e:
        return read_stopped(e)
    finally:
        cli.legacy_group = None
        journal.about = {}
        lock.release()
