# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= detect deletions (Decluttarr's detect_deletions)
# A scheduled job, off until the owner turns it on: titles whose file count dropped since
# the last run (or that the arr's history lists as MissingFromDisk since then) get the arr's own RefreshMovie /
# RefreshSeries, the safe command, so the arr notices and applies its own "unmonitor deleted" setting. A Read only
# library's are only listed. At most
# max_per_run (20) per run; the rest wait for the next. It never deletes anything.
DETECT_DELETIONS_DEFAULTS = {"max_per_run": 20, "instances": None}
DETECT_EMPTY_RUNS = 3          # empty answers in a row before a library that had titles counts as empty
DETECT_DELETIONS_STATE = "detect-deletions-state.json"
DETECT_DELETIONS_REPORT = "detect-deletions.json"
KNOWN_CONFIG_KEYS.add("detect_deletions")


def detect_deletions_conf(model):
    d = model.c.get("detect_deletions") if isinstance(model.c.get("detect_deletions"), dict) else {}
    out = dict(DETECT_DELETIONS_DEFAULTS, **{k: v for k, v in d.items() if k in DETECT_DELETIONS_DEFAULTS and
                                             v is not None})
    out["max_per_run"] = max(1, min(int(out["max_per_run"]), 200))
    return out


def _file_count(app, it):
    if app == "radarr":
        return 1 if (it.get("hasFile") or it.get("movieFile")) else 0
    st = it.get("statistics") if isinstance(it.get("statistics"), dict) else {}
    c = st.get("episodeFileCount")
    return c if _plain_int(c) else 0


DETECT_LEFT_SHOWN = 20           # titles of one Read only library the check names; the rest are counted


def cmd_detect_deletions(model, args):
    """compare each arr's file counts with the last run and refresh (--refresh) the titles that lost files, so the
    arr notices; without --refresh it only reports (and keeps no snapshot). Nothing is sent to a Read only library"""
    banner(model, "detect-deletions")
    conf = detect_deletions_conf(model)
    send = bool(getattr(args, "refresh", False))
    names = [n for n, c in (model.c.get("instances") or {}).items() if (c or {}).get("app") in ("radarr", "sonarr")
             and (conf["instances"] is None or n in conf["instances"]) and (not args.only or n in args.only)]
    now_ts = time.time()
    st = read_json_quiet(state_path(model, DETECT_DELETIONS_STATE)) or {}
    prev_all = st.get("instances") if isinstance(st.get("instances"), dict) else {}
    clients = connect(model) if names else {}
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    budget = conf["max_per_run"]
    rep = {"at": datetime.datetime.fromtimestamp(now_ts).isoformat(timespec="seconds"),
           "mode": "refresh" if send else "dry run", "max_per_run": budget, "instances": {}}
    new_state, sent_total, failed_total = dict(prev_all), 0, 0
    for n in names:
        if n not in clients:
            rep["instances"][n] = {"error": "not reachable"}
            continue
        cli, app = clients[n][0], clients[n][1]
        r = rep["instances"][n] = {"refreshed": [], "pending": 0, "first": False, "error": None}
        try:
            items = [it for it in cli.get("/movie" if app == "radarr" else "/series") or []
                     if isinstance(it, dict) and _plain_int(it.get("id"))]
        except RuntimeError as e:
            r["error"] = redact(e)[:200]
            continue
        cur = {str(it["id"]): _file_count(app, it) for it in items}
        by_id = {str(it["id"]): it for it in items}
        prev = prev_all.get(n) if isinstance(prev_all.get(n), dict) else None
        if not prev or not isinstance(prev.get("files"), dict):
            r["first"] = True
            if send:
                new_state[n] = {"at": int(now_ts), "files": cur}
            continue
        if not cur and prev["files"]:
            # 1.2.10 (S10-6): "no titles" after some is a list that didn't come, not a library that went: the counts and
            # the history's start are kept, until it says so DETECT_EMPTY_RUNS times in a row
            empty = (prev["empty"] if _plain_int(prev.get("empty")) else 0) + 1
            if empty < DETECT_EMPTY_RUNS:
                r["error"] = f"not read: it lists no titles, and had {len(prev['files'])}. The last counts are kept"
                if send:
                    new_state[n] = dict(prev, empty=empty)
                continue
        cands = {i: f"{c} → {cur[i]} file(s)" for i, c in prev["files"].items()
                 if _plain_int(c) and c > 0 and i in cur and cur[i] < c}
        # a MissingFromDisk title not refreshed last run (over the cap, or its Refresh failed): its count didn't
        # drop, and the history window has moved on, so only this list finds it again
        drops = set(cands)
        for i in prev.get("retry") if isinstance(prev.get("retry"), list) else []:
            if str(i) in cur:
                cands.setdefault(str(i), "MissingFromDisk in its history (not refreshed last run)")
        hist_from = _ts(prev.get("hist_at")) or _ts(prev.get("at")) or now_ts - 86400
        hist_ok = False
        try:
            since = utc_from_ts(hist_from).strftime("%Y-%m-%dT%H:%M:%SZ")
            inc = "&includeMovie=false" if app == "radarr" else "&includeSeries=false"
            for h in history_since(cli, since, ["movieFileDeleted" if app == "radarr" else "episodeFileDeleted"], inc):
                if str((h.get("data") or {}).get("reason") or "") == "MissingFromDisk":
                    i = str(h.get("movieId" if app == "radarr" else "seriesId") or "")
                    if i in cur:
                        cands.setdefault(i, "MissingFromDisk in its history")
            hist_ok = True
        except (RuntimeError, urllib.error.URLError, OSError) as e:
            r["error"] = f"history not read: {redact(e)[:120]}"   # read from the same point next run
        todo = sorted((i for i in cands if by_id[i].get("monitored")), key=lambda i: str(by_id[i].get("title")))
        if model.protected(n):
            # 1.2.11 (J1-3): nothing is sent to a Read only library, only said. The new counts are kept and nothing waits
            # for later, so a library that becomes Managed doesn't start with a pile of old ones
            r["left"] = [{"id": int(i), "title": str(by_id[i].get("title") or i)[:120], "why": cands[i]}
                         for i in todo[:DETECT_LEFT_SHOWN]]
            r["left_more"] = len(todo) - len(r["left"])
            todo = []
        go, wait = todo[:max(budget, 0)], todo[max(budget, 0):]
        cli.safe_actions, cli.retry_waits, cli.timeout = True, [], 60
        retry = []                              # a Refresh that failed: its old count stays, so it is found again
        for i in go:
            row = {"id": int(i), "title": str(by_id[i].get("title") or i)[:120], "why": cands[i]}
            if send:
                cli.journal = _ActJournal(jpath, f"Detect deletions: refresh {row['title']} ({cands[i]})")
                _ActJournal.current_item = int(i)
                try:
                    cli.post("/command", safe_command_body(app, "refresh", int(i)))
                except (RuntimeError, OSError) as e:
                    row["error"] = redact(e)[:120]
                    failed_total += 1
                    if write_outcome(e) == "error" or never_arrived(e):
                        retry.append(i)
                    else:                       # it may have been taken: never sent again by itself
                        row["error"] = f"no clear answer, it may have refreshed ({row['error']})"[:200]
            r["refreshed"].append(row)
        budget -= len(go)
        r["pending"] = len(wait)
        sent_total += len(go)
        if send:
            files = dict(cur)
            for i in wait + retry:              # found again at the next run
                files[i] = prev["files"].get(i, files.get(i))
            new_state[n] = {"at": int(now_ts), "files": files, "hist_at": int(now_ts if hist_ok else hist_from),
                            "retry": sorted(i for i in wait + retry if i not in drops)}
    if send:
        write_json_atomic(state_path(model, DETECT_DELETIONS_STATE), {"instances": new_state})
    try:
        write_json_atomic(state_path(model, DETECT_DELETIONS_REPORT), rep)
    except OSError as e:
        print(f"  WARNING: could not write {DETECT_DELETIONS_REPORT}: {e}")
    for n, r in rep["instances"].items():
        for x in r.get("refreshed") or []:
            print(f"  {n}: {'REFRESH' if send else 'would refresh'} {x['title']} ({x['why']})"
                  + (f" FAILED: {x['error']}" if x.get("error") else ""))
        for x in r.get("left") or []:
            print(f"  {n}: {x['title']} ({x['why']}): Read only library, nothing sent")
        if r.get("left_more"):
            print(f"  {n}: and {r['left_more']} more in this Read only library, nothing sent")
        if r.get("first"):
            print(f"  {n}: first run" + (": file counts recorded" if send else " (dry run: nothing recorded)"))
        if r.get("pending"):
            print(f"  {n}: {r['pending']} more wait for the next run (max_per_run)")
        if r.get("error"):
            print(f"  {n}: {r['error']}")
    left = sum(len(r.get("left") or []) + (r.get("left_more") or 0) for r in rep["instances"].values())
    print(f"DETECT DELETIONS: {sent_total} title(s) {'refreshed' if send else 'to refresh'}"
          + (f", {failed_total} FAILED" if failed_total else "") + (f", {left} in Read only libraries only listed" if left else "")
          + ("" if send else " (dry run: add --refresh)")
          + ". Nothing is deleted.")
    return 1 if failed_total else 0


# ================================================================= TRaSH Guides list watch (read-only)
TRASH_RAW = "https://raw.githubusercontent.com/TRaSH-Guides/Guides/master/docs/json/{app}/cf/{name}.json"
TRASH_FILES = {"lq": ["lq", "bad-dual-groups"],
               "tier": ["hd-bluray-tier-01", "hd-bluray-tier-02", "hd-bluray-tier-03",
                        "web-tier-01", "web-tier-02", "web-tier-03"],
               # watched by value only (a regex that changes under the same name is a row)
               "watch": ["lq-release-title", "generated-dynamic-hdr", "upscaled", "retags", "obfuscated", "extras", "3d"]}
TRASH_UPDATES = "https://github.com/TRaSH-Guides/Guides/blob/master/docs/updates.txt"


FETCH_MAX_BYTES = 64 * 1024 * 1024


def fetch_url(url, limit=FETCH_MAX_BYTES):
    """GET a public URL (TRaSH, Dictionarry). Refuses a body over `limit` bytes rather than reading it all."""
    req = urllib.request.Request(url, headers={"User-Agent": "optimizearr"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read(limit + 1)
    if len(body) > limit:
        raise ValueError(f"{url} is larger than {limit // (1024 * 1024)} MiB")
    return body


def trash_groups(doc):
    """group names in a TRaSH custom format: its non-negated ReleaseGroup conditions, by their names"""
    out = []
    for s in doc.get("specifications") or []:
        if s.get("implementation") == "ReleaseGroupSpecification" and not s.get("negate"):
            nm = (s.get("name") or "").strip()
            if re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", nm):
                out.append(nm)
    return out


def _trash_value(sp):
    f = sp.get("fields")
    v = f.get("value") if isinstance(f, dict) else fval(sp, "value") if isinstance(f, list) else None
    return f"{sp.get('implementation')}{' NOT' if sp.get('negate') else ''}: {v}"


def _our_x264_tier(d, app, g):
    """t1/t2/t3 where this app's x264 tier build puts the group, or None"""
    gl = g.lower()
    for t, keys in (d.get("x264_tier_build") or {}).get(app, {}).items():
        if any(x.lower() == gl for k in keys for x in d["x264_groups"].get(k, [])):
            return t
    return None


def lq_title_blocks(d, group, app=None):
    """does an "LQ titles (block)" pattern of the tier data match every release of this group already? app: "radarr"
    or "sonarr" (the patterns that format has there), None: in both"""
    if app is None:
        return all(lq_title_blocks(d, group, a) for a in ("radarr", "sonarr"))
    for nm, rx in d.get("lq_title") or []:
        try:
            if (app == "radarr" or nm not in (d.get("lq_title_radarr_only") or [])) and \
                    re.search(rx, f"Movie.2020.1080p.BluRay.x264-{group}", re.I):
                return True
        except re.error:
            pass
    return False


def group_files_owned(model, rows):
    """how many files the last audit found from each row's group, put on the row as "files" (left out when there is no
    audit yet). The reports name groups by hand, so the match ignores case"""
    snap = read_snapshot(model.state_dir, "snapshot-files.json.gz")
    insts = snap.get("instances") if isinstance(snap, dict) else None
    if not isinstance(insts, dict) or not rows:
        return
    n = collections.Counter(str(f.get("group") or "").lower() for v in insts.values() if isinstance(v, dict)
                            for f in v.get("files") or [] if isinstance(f, dict))
    for r in rows:
        r["files"] = n.get(str(r.get("group") or "").lower(), 0)


def trash_last_doc(specs):
    """a TRaSH format rebuilt from the values the last report kept of it ({spec name: _trash_value}), for a list that
    can't be read now: its groups and title patterns are compared as they were"""
    out = []
    for nm, v in (specs if isinstance(specs, dict) else {}).items():
        m = re.match(r"(\w+)( NOT)?: (.*)\Z", str(v), re.S)
        if m and (m[3] != "None" or m[1] == "ReleaseGroupSpecification"):
            out.append({"name": str(nm), "implementation": m[1], "negate": bool(m[2]), "fields": {"value": m[3]}})
    return {"specifications": out}


def trash_watch(model, fetch=None, info=None, last=None):
    """-> (rows, notes). info (optional dict) receives "specs" {app/file: {spec name: value}} and "gone" [app/file
    that answered 404], for the run-to-run value diff in cmd_trash_watch. last: the specs of the last report: a list that
    can't be read is compared as it was then, and its note says so (it isn't in info: nothing was read)"""
    fetch = fetch or fetch_url
    info = info if info is not None else {}
    d = model.d
    # known to us: our LQ lists, and the names that only say nobody knows the group (1.2.10: no gap to report)
    ours_lq = {g.lower() for g in d["lq_groups"] + d["lq_soft"] + (d.get("no_group_names") or [])}
    found = {"lq": {}, "tier": {}}
    specs, gone, notes, docs = {}, [], [], {}

    def take(kind, key, doc):
        docs[key] = doc
        if kind in found:
            for g in trash_groups(doc):
                found[kind].setdefault(g, set()).add(key)

    def not_read(kind, key, why):
        old = trash_last_doc((last or {}).get(key))
        if old["specifications"]:
            take(kind, key, old)
        notes.append(f"{key}: {why}" + (" (compared as last read)" if old["specifications"] else ""))
    for app in ("radarr", "sonarr"):
        for kind, names in TRASH_FILES.items():
            for nm in names:
                key = f"{app}/{nm}"
                try:
                    doc = json.loads(fetch(TRASH_RAW.format(app=app, name=nm)))
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        gone.append(key)
                    else:
                        not_read(kind, key, f"HTTP {e.code}")
                    continue
                except (OSError, ValueError) as e:
                    not_read(kind, key, e)
                    continue
                specs[key] = {str(sp.get("name") or "?"): _trash_value(sp) for sp in doc.get("specifications") or []}
                take(kind, key, doc)
    info.update(specs=specs, gone=gone)
    rows = []
    for g, src in sorted(found["lq"].items(), key=lambda x: x[0].lower()):
        pos = group_position(d, g)
        if g.lower() in ours_lq:
            continue
        # 1.1.3: blocked already by the LQ titles (block) format, in each app whose list names it: no gap
        if not pos and all(lq_title_blocks(d, g, a) for a in {x.split("/")[0] for x in src}):
            continue
        rows.append({"group": g, "trash": sorted(src), "ours": pos,
                     "kind": "conflict" if pos else "new_lq",
                     "note": "TRaSH lists it as LQ; your tiers rank it" if pos else "TRaSH LQ; in no list of yours"})
    for g, src in sorted(found["tier"].items(), key=lambda x: x[0].lower()):
        pos = group_position(d, g)
        if not pos:
            rows.append({"group": g, "trash": sorted(src), "ours": [], "kind": "unknown_tier",
                         "note": "TRaSH tiers it (x264); in no list of yours"})
        elif any("lq" in p.lower() for p in pos):
            rows.append({"group": g, "trash": sorted(src), "ours": pos, "kind": "conflict",
                         "note": "TRaSH tiers it; you list it as LQ"})
        else:
            # tier_mismatch: TRaSH's best tier for the group vs the tier this app's build gives it
            for app in ("radarr", "sonarr"):
                nums = sorted(re.findall(r"tier-0(\d)", " ".join(x for x in src if x.startswith(app + "/"))))
                ours = _our_x264_tier(d, app, g)
                if nums and ours and f"t{nums[0]}" != ours:
                    rows.append({"group": g, "trash": sorted(src), "ours": pos, "kind": "tier_mismatch",
                                 "app": app, "note": f"{app}: TRaSH tier {nums[0]}, yours {ours.upper()}"})
    # lq_vs_ranked: a TRaSH LQ title regex that catches a group your tiers rank
    ranked = sorted({n for t in d["x265_tiers"].values() for n in t["names"]} |
                    {x for k, v in d["x264_groups"].items() if k not in ("demoted", "no_trusted265_extra") for x in v})
    ours_title = []
    for _, orx in d.get("lq_title") or []:
        try:
            ours_title.append(re.compile(orx, re.I))
        except re.error:
            pass
    for key in ("radarr/lq-release-title", "sonarr/lq-release-title"):
        for sp in (docs.get(key) or {}).get("specifications") or []:
            if sp.get("implementation") != "ReleaseTitleSpecification" or sp.get("negate"):
                continue
            rx = ((sp.get("fields") or {}) if isinstance(sp.get("fields"), dict) else {}).get("value")
            try:
                hits = [g for g in ranked if rx and re.search(rx, f"Movie.2020.1080p.BluRay.x264-{g}", re.I)
                        and not any(o.search(f"Movie.2020.1080p.BluRay.x264-{g}") for o in ours_title)]
            except re.error:
                continue
            for g in hits:
                rows.append({"group": g, "trash": [key], "ours": group_position(d, g), "kind": "lq_vs_ranked",
                             "note": f"TRaSH LQ title regex '{sp.get('name')}' matches it; your tiers rank it"})
    # generated dynamic HDR: the list hdr-audit uses
    gen = {}
    for key in ("radarr/generated-dynamic-hdr", "sonarr/generated-dynamic-hdr"):
        for g in trash_groups(docs.get(key) or {}):
            gen.setdefault(g, set()).add(key)
    if gen:
        ours_gen = {g.lower() for g in d.get("generated_hdr_groups") or []}
        for g, src in sorted(gen.items(), key=lambda x: x[0].lower()):
            if g.lower() not in ours_gen:
                rows.append({"group": g, "trash": sorted(src), "ours": [], "kind": "hdr_list",
                             "note": "TRaSH lists it for generated dynamic HDR; add it to generated_hdr_groups"})
    return rows, notes


def trash_value_rows(prev, specs, gone):
    """what changed since the last run, by value: regex_changed, spec_added (non-group), spec_removed, file_gone"""
    rows = []
    for f, old in (prev or {}).items():
        if f in gone:
            rows.append({"group": f, "trash": [f], "ours": [], "kind": "file_gone",
                         "note": f"TRaSH's {f}.json is gone (renamed or deleted?): see {TRASH_UPDATES}"})
            continue
        new = specs.get(f)
        if new is None:
            continue
        for nm, v in new.items():
            if nm in old and old[nm] != v:
                rows.append({"group": f"{f}: {nm}", "trash": [f], "ours": [], "kind": "regex_changed",
                             "note": f"{old[nm]} -> {v}"})
            elif nm not in old and not v.startswith("ReleaseGroupSpecification"):
                rows.append({"group": f"{f}: {nm}", "trash": [f], "ours": [], "kind": "spec_added", "note": v})
        for nm, v in old.items():
            if nm not in new:
                rows.append({"group": f"{f}: {nm}", "trash": [f], "ours": [], "kind": "spec_removed", "note": v})
    return rows


TRASH_VALUE_KINDS = ("regex_changed", "spec_added", "spec_removed", "file_gone")


def trash_value_kept(rows, prev_rows):
    """the value changes of earlier runs that this version doesn't have yet, each with the day it was seen (at) and the
    version that saw it (ver): kept on the page until the update that brings them, and never "new" again"""
    today = now().isoformat(timespec="seconds")
    for r in rows:
        r.update(at=today, ver=VERSION)
    have = {(r["kind"], r["group"]) for r in rows}
    return rows + [dict(r, kept=True) for r in prev_rows or [] if isinstance(r, dict) and r.get("kind") in TRASH_VALUE_KINDS
                   and r.get("ver") == VERSION and (r["kind"], r.get("group")) not in have]


def trash_acknowledged(model, row):
    """deliberate disagreements: trash_watch.acknowledged (group names or "kind:group" keys), and every x265 group
    TRaSH lists as LQ (the x265 tiers are this tool's own choice)"""
    ack = {str(x).lower() for x in (model.c.get("trash_watch") or {}).get("acknowledged") or []}
    g = row["group"].lower()
    if g in ack or f"{row['kind']}:{g}" in ack:
        return True
    return row["kind"] in ("conflict", "lq_vs_ranked") and \
        any(p in model.d["x265_tiers"] for p in row.get("ours") or [])


def cmd_trash_watch(model, args):
    banner(model, "trash-watch")
    info = {}
    sp = state_path(model, "trash-watch.json")
    try:
        with open(sp) as fh:
            prev_rep = json.load(fh)
        seen = set(prev_rep.get("seen") or [])
        prev_specs = prev_rep.get("specs") if isinstance(prev_rep.get("specs"), dict) else None
    except (OSError, ValueError):
        seen, prev_specs, prev_rep = None, None, {}
    rows, notes = trash_watch(model, info=info, last=prev_specs)
    # nothing read: the last report stays as it is, and the job says it failed (the rows kept from it are no answer)
    if notes and not info["specs"] and not info["gone"]:
        die("trash-watch: could not read the TRaSH lists: " + "; ".join(notes[:3]))
    rows += trash_value_kept(trash_value_rows(prev_specs, info["specs"], info["gone"]),
                             prev_rep.get("rows") if isinstance(prev_rep.get("rows"), list) else None)
    group_files_owned(model, rows)
    for r in rows:
        r["ack"] = trash_acknowledged(model, r)
    live = [r for r in rows if not r["ack"]]
    keys = {f"{r['kind']}:{r['group'].lower()}" for r in rows}
    for r in rows:
        r["new"] = not r["ack"] and not r.get("kept") and (r["kind"] in TRASH_VALUE_KINDS or
                                     (seen is not None and f"{r['kind']}:{r['group'].lower()}" not in seen))
    if not rows and notes and len(notes) >= len(TRASH_FILES["lq"]) * 2:
        die("trash-watch: could not read the TRaSH lists: " + "; ".join(notes[:3]))
    specs = dict(prev_specs or {})
    specs.update(info["specs"])                 # a file that failed to load this run keeps its last values
    for f in info["gone"]:
        specs.pop(f, None)
    write_json_atomic(sp, {"at": now().isoformat(timespec="seconds"), "rows": rows, "notes": notes,
                           "seen": sorted(keys | (seen or set())), "specs": specs, "updates": TRASH_UPDATES})
    for kind, label in (("conflict", "CONFLICTS"), ("new_lq", "TRaSH LQ, not in your lists"),
                        ("unknown_tier", "TRaSH x264 tiers, not in your lists"),
                        ("tier_mismatch", "TRaSH tier differs from yours"),
                        ("lq_vs_ranked", "TRaSH LQ title regexes that catch a ranked group"),
                        ("hdr_list", "TRaSH generated-HDR groups not in yours"),
                        ("regex_changed", "TRaSH changed a condition"), ("spec_added", "TRaSH added a condition"),
                        ("spec_removed", "TRaSH removed a condition"), ("file_gone", "TRaSH files gone")):
        sel = [r for r in live if r["kind"] == kind]
        if sel:
            print(f"\n## {label}: {len(sel)}")
            for r in sel[:60]:
                print(f"  {'NEW ' if r['new'] else '    '}{r['group']:20} {r['note']}  ({', '.join(r['trash'][:2])})")
    acked = len(rows) - len(live)
    if acked:
        print(f"\n  {acked} acknowledged difference(s) not shown (trash_watch.acknowledged, and x265 groups TRaSH "
              "lists as LQ)")
    for x in notes:
        print(f"  note: {x}")
    new = [r for r in rows if r["new"]]
    print(f"\nTRASH WATCH: {len(new)} new since the last run, {len(live)} difference(s) in all" if new
          else f"\nTRASH WATCH: nothing new ({len(live)} known difference(s))")
    return 1 if new else 0


# ================================================================= Dictionarry database watch (read-only)
DICT_DB = "https://codeload.github.com/Dictionarry-Hub/database/tar.gz/refs/heads/v2"
DICT_SCHEMA = "https://codeload.github.com/Dictionarry-Hub/schema/tar.gz/refs/tags/{v}"
DICT_SCHEMA_PINNED = "1.1.0"
DICT_GROUP_RX = re.compile(r"^\(\?<=\^\|\[\\s\.-\]\)\(?(.*?)\)?\\b\Z")


DICT_VER_RX = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,40}\Z")
TAR_MAX_MEMBERS = 20000
TAR_MAX_FILE = 16 * 1024 * 1024
TAR_MAX_TOTAL = 256 * 1024 * 1024


def _tar_members(blob, sub):
    """{file name: text} for the files under */<sub>/ in a GitHub tarball. Refuses a tarball with too many members
    or too many bytes once unpacked (a gzip bomb), instead of reading it all."""
    out = {}
    count = total = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for m in tf:
            count += 1
            total += max(m.size, 0)
            if count > TAR_MAX_MEMBERS or total > TAR_MAX_TOTAL or (m.isfile() and m.size > TAR_MAX_FILE):
                raise RuntimeError("the tarball is larger than this tool reads (too many files or bytes)")
            parts = m.name.split("/")
            if m.isfile() and len(parts) >= 3 and "/".join(parts[1:-1]) == sub:
                out[parts[-1]] = tf.extractfile(m).read().decode("utf-8", "replace")
            elif m.isfile() and sub == "" and len(parts) == 2:
                out[parts[-1]] = tf.extractfile(m).read().decode("utf-8", "replace")
    return out


def _sql_authorizer(action, arg1, arg2, dbname, source):
    """the replayed SQL comes from the internet: it may only touch the in-memory database. ATTACH (which VACUUM INTO
    also uses) could create or overwrite any file this user can write, so it, DETACH and PRAGMA are refused."""
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA):
        return sqlite3.SQLITE_DENY
    if dbname not in (None, "main", "temp"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _replay(db, ops):
    """run ops/*.sql in numeric order, statement by statement (an op often creates a regex and fixes it in the next
    one, so single ops are never read alone). -> statements that failed"""
    db.set_authorizer(_sql_authorizer)
    bad = 0
    for name in sorted(ops, key=lambda f: (int(f.split(".")[0]) if f.split(".")[0].isdigit() else 10 ** 9, f)):
        buf = ""
        for line in ops[name].splitlines(True):
            buf += line
            if sqlite3.complete_statement(buf):
                try:
                    db.execute(buf)
                except sqlite3.Error:
                    bad += 1
                buf = ""
    return bad


def dict_groups(pattern):
    """'(?<=^|[\\s.-])(QxR|Tigole)\\b' -> ['QxR', 'Tigole']; anything else -> []"""
    m = DICT_GROUP_RX.match(pattern or "")
    if not m:
        return []
    return [g for g in m.group(1).split("|") if re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g)]


def dict_database(fetch=None):
    """-> (in-memory sqlite holding Dictionarry's database, notes, statements that failed to replay). The SQL comes from
    the internet: _replay's authorizer keeps it inside the in-memory database."""
    fetch = fetch or fetch_url
    notes = []
    blob = fetch(DICT_DB)
    top = _tar_members(blob, "")
    pcd = json.loads(top.get("pcd.json") or "{}")
    ver = next((v for k, v in (pcd.get("dependencies") or {}).items() if k.rstrip("/").endswith("/schema")),
               DICT_SCHEMA_PINNED)
    if not isinstance(ver, str) or not DICT_VER_RX.match(ver) or ".." in ver:
        raise RuntimeError(f"Dictionarry names a schema version this tool won't fetch ({str(ver)[:40]!r})")
    if ver != DICT_SCHEMA_PINNED:
        notes.append(f"Dictionarry now needs schema {ver} (this tool was checked with {DICT_SCHEMA_PINNED})")
    db = sqlite3.connect(":memory:")
    bad = _replay(db, _tar_members(fetch(DICT_SCHEMA.format(v=ver)), "ops"))
    bad += _replay(db, _tar_members(blob, "ops"))
    return db, notes, bad


def dict_snapshot(fetch=None):
    """-> ({custom format: [groups]}, notes). Replays Dictionarry's schema and database into an in-memory sqlite."""
    db, notes, bad = dict_database(fetch)
    try:
        rows = db.execute(
            "select c.custom_format_name, rx.pattern from custom_format_conditions c "
            "join condition_patterns p on p.custom_format_name = c.custom_format_name and p.condition_name = c.name "
            "join regular_expressions rx on rx.name = p.regular_expression_name "
            "where c.type = 'release_group' and c.negate = 0").fetchall()
    except sqlite3.Error as e:
        raise RuntimeError(f"dict-watch can't read the database ({e})")
    if not rows:
        raise RuntimeError("dict-watch can't read the database (no release-group conditions after the replay)")
    if bad > 50:
        notes.append(f"{bad} database statements failed to replay")
    out = collections.defaultdict(set)
    for cf, pat in rows:
        out[cf].update(dict_groups(pat))
    return {k: sorted(v, key=str.lower) for k, v in out.items() if v}, notes


def dict_rows(d, snap):
    """what Dictionarry says that disagrees with the tier data, one row per group: a group it bans that you rank, a
    group you list as LQ that it tiers ("Trash Tier" formats are its own low-quality lists, not tiers)"""
    acc = {}
    for cf, groups in sorted(snap.items()):
        banned = bool(re.search(r"banned", cf, re.I))
        tier = bool(re.search(r"\btier\b", cf, re.I)) and not re.search(r"trash", cf, re.I)
        for g in groups:
            pos = group_position(d, g)
            lq = any("lq" in p for p in pos)
            kind = "dict_banned_ranked" if banned and pos and not lq else "dict_tier_lq" if tier and lq else None
            if kind:
                r = acc.setdefault((kind, g.lower()), {"group": g, "kind": kind, "cfs": [], "ours": pos})
                r["cfs"].append(cf)
    rows = []
    for (kind, _), r in sorted(acc.items()):
        what = "bans" if kind == "dict_banned_ranked" else "tiers"
        r["note"] = (f"Dictionarry {what} it ({', '.join(r['cfs'][:3])}{' …' if len(r['cfs']) > 3 else ''}); "
                     + ("your tiers rank it" if kind == "dict_banned_ranked" else "you list it as LQ"))
        rows.append(r)
    return rows


def cmd_dict_watch(model, args):
    """Dictionarry's database, daily. Changes count only once seen on two runs in a row (Dictionarry adds, drops
    and re-adds groups within a day). Hints only: nothing is applied."""
    banner(model, "dict-watch")
    sp = state_path(model, "dict-watch.json")
    try:
        with open(sp) as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        prev = {}
    try:
        snap, notes = dict_snapshot()
    except (OSError, ValueError, RuntimeError, tarfile.TarError) as e:
        die(f"dict-watch can't read the database: {e}")
    confirmed = prev.get("cfs") if isinstance(prev.get("cfs"), dict) else None
    pending = prev.get("pending") if isinstance(prev.get("pending"), dict) else {}
    cur = {f"{cf}\t{g}" for cf, gs in snap.items() for g in gs}
    old = {f"{cf}\t{g}" for cf, gs in (confirmed or {}).items() for g in gs}
    changes, new_pending = [], {}
    if confirmed is not None:
        for k in sorted(cur ^ old):
            if k in pending:                      # seen differing on the last run too: real
                cf, g = k.split("\t")
                changes.append({"group": g, "cf": cf, "kind": "added" if k in cur else "removed"})
            else:
                new_pending[k] = now().isoformat(timespec="seconds")
        base = (old - {f"{c['cf']}\t{c['group']}" for c in changes if c["kind"] == "removed"}) | \
            {f"{c['cf']}\t{c['group']}" for c in changes if c["kind"] == "added"}
        keep = collections.defaultdict(list)
        for k in base:
            cf, g = k.split("\t")
            keep[cf].append(g)
        confirmed = {k: sorted(v, key=str.lower) for k, v in keep.items()}
    else:
        confirmed = snap                          # first run: the baseline
    rows = dict_rows(model.d, snap)
    group_files_owned(model, rows)
    seen = set(prev.get("seen") or [])
    for r in rows:
        r["new"] = bool(prev) and f"{r['kind']}:{r['group'].lower()}" not in seen
    write_json_atomic(sp, {"at": now().isoformat(timespec="seconds"), "cfs": confirmed, "pending": new_pending,
                           "changes": changes, "rows": rows, "notes": notes,
                           "seen": sorted(seen | {f"{r['kind']}:{r['group'].lower()}" for r in rows})})
    known = collections.defaultdict(list)            # who is this group (groups-report reads it)
    for cf, gs in snap.items():
        for g in gs:
            known[g.lower()].append({"source": "Dictionarry", "list": cf})
    write_json_atomic(state_path(model, "known-groups.json"), {"at": now().isoformat(timespec="seconds"),
                                                               "groups": known})
    print(f"  {len(snap)} Dictionarry formats with release groups, {len(known)} groups")
    for c in changes:
        print(f"  {c['kind'].upper():8} {c['group']:20} {c['cf']}")
    for kind, label in (("dict_banned_ranked", "Dictionarry bans, you rank"),
                        ("dict_tier_lq", "Dictionarry tiers, you list as LQ")):
        sel = [r for r in rows if r["kind"] == kind]
        if sel:
            print(f"\n## {label}: {len(sel)}")
            for r in sel[:60]:
                print(f"  {'NEW ' if r['new'] else '    '}{r['group']:20} {r['note']}")
    for x in notes:
        print(f"  note: {x}")
    new = [r for r in rows if r["new"]]
    if changes or new:
        print(f"\nDICT WATCH: {len(changes)} change(s) in Dictionarry's group lists, {len(new)} new disagreement(s)")
        return 1
    print(f"\nDICT WATCH: nothing new ({len(rows)} known disagreement(s), {len(new_pending)} change(s) waiting for a "
          "second run)")
    return 0


# ================================================================= TRaSH / Dictionarry profile templates (read-only)
# The guides' ready-made quality profiles, turned into this tool's own quality_profiles entries (docs/profiles.md):
# the allowed qualities (highest first), the cutoff, upgrades on or off and (Radarr) the language. The page stages one
# for one library's base profile into the pending instances.json; plan → Apply on Changes writes it like any other
# entry. Scores stay with this tool's formats and thresholds: a template's format scores are listed, never staged.
# Only public GETs; nothing here calls an arr.
TEMPLATES_REPORT = "profile-templates.json"
TRASH_QP_LIST = "https://api.github.com/repos/TRaSH-Guides/Guides/contents/docs/json/{app}/quality-profiles"
TRASH_QP_RAW = "https://raw.githubusercontent.com/TRaSH-Guides/Guides/master/docs/json/{app}/quality-profiles/{name}"
TRASH_QP_FILE_RX = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}\.json\Z")
TRASH_QP_TEST = "base-profile.json"      # TRaSH's own test profile, not one to use
DICT_SITE = "https://dictionarry.dev/"
TEMPLATE_MAX_PER_APP = 80           # files per app per source: TRaSH has about 40
TEMPLATE_MAX_ITEMS = 60             # entries in one template's quality list
TEMPLATE_NAME_RX = re.compile(r"^[^\x00-\x1f<>]{1,80}\Z")


def _tpl_name(v):
    v = str(v or "").strip()
    return v if TEMPLATE_NAME_RX.match(v) else None


def _plain(text, most=600):
    """a template's description as plain text: no HTML tags, no markdown links or emphasis"""
    t = re.sub(r"<br\s*/?>", "\n", str(text or ""), flags=re.I)
    t = re.sub(r"<[^>]*>", "", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`]{1,3}", "", t)
    t = "\n".join(x.strip() for x in t.splitlines() if x.strip())
    return t[:most]


def template_value(entries, cutoff, upgrades, language, app):
    """-> (quality_profiles value, [why it can't be staged]). entries: [(name, [members] or None)], highest first,
    allowed only. The value passes profile_conf_errors on its own (a name the arr lacks stops the plan, not this)."""
    why, qs, tops, seen = [], [], [], set()
    if not entries:
        why.append("it allows no quality")
    if len(entries) > TEMPLATE_MAX_ITEMS:
        why.append(f"more than {TEMPLATE_MAX_ITEMS} entries")
        entries = []
    for name, members in entries:
        n = _tpl_name(name)
        ms = [_tpl_name(m) for m in members or []]
        if not n or any(m is None for m in ms):
            why.append(f"a quality name this tool won't stage ({str(name)[:40]!r})")
            continue
        for x in [n] + ms:
            if x in seen:
                why.append(f"'{x}' appears twice")
            seen.add(x)
        qs.append(collections.OrderedDict([("name", n), ("qualities", ms)]) if members else n)
        tops.append(n)
    val = collections.OrderedDict([("qualities", qs)])
    cut = _tpl_name(cutoff)
    if cut and cut in tops:
        val["cutoff"] = cut
    else:
        why.append(f"its upgrade-until ({str(cutoff)[:40]!r}) is not one of its allowed entries")
    val["upgrade_allowed"] = bool(upgrades)
    if app == "radarr" and isinstance(language, str) and language.lower() in QP_LANGUAGES:
        val["language"] = QP_LANGUAGES[language.lower()]["name"]
    return val, why


def trash_templates(fetch=None):
    """-> (templates, notes): TRaSH's quality-profile JSON for Radarr and Sonarr. The file list comes from GitHub's
    contents API; each file is then fetched from a URL built here (a listed download_url is never followed)."""
    fetch = fetch or fetch_url
    out, notes = [], []
    for app in ("radarr", "sonarr"):
        try:
            listing = json.loads(fetch(TRASH_QP_LIST.format(app=app)))
        except (OSError, ValueError) as e:
            notes.append(f"TRaSH {app}: can't list the templates ({e})")
            continue
        names = sorted(str(x.get("name")) for x in listing if isinstance(x, dict) and x.get("type") == "file"
                       and x.get("name") != TRASH_QP_TEST and TRASH_QP_FILE_RX.match(str(x.get("name") or ""))) if isinstance(listing, list) else []
        if len(names) > TEMPLATE_MAX_PER_APP:
            notes.append(f"TRaSH {app}: {len(names)} templates, only the first {TEMPLATE_MAX_PER_APP} read")
            names = names[:TEMPLATE_MAX_PER_APP]
        for fn in names:
            try:
                doc = json.loads(fetch(TRASH_QP_RAW.format(app=app, name=fn), 4 * 1024 * 1024))
            except (OSError, ValueError) as e:
                notes.append(f"TRaSH {app}/{fn}: {e}")
                continue
            if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
                notes.append(f"TRaSH {app}/{fn}: not a quality profile")
                continue
            entries = []
            for it in doc["items"]:
                if isinstance(it, dict) and it.get("allowed") is True:
                    mem = it.get("items")
                    entries.append((it.get("name"), [str(m) for m in mem] if isinstance(mem, list) and mem else None))
            val, why = template_value(entries, doc.get("cutoff"), doc.get("upgradeAllowed"), doc.get("language"), app)
            left = []
            if app == "radarr" and doc.get("language") and "language" not in val:
                left.append(f"language {str(doc.get('language'))[:30]} (only Any or Original can be staged: set it "
                            "in Radarr, or use a language format)")
            fi = doc.get("formatItems") if isinstance(doc.get("formatItems"), dict) else {}
            url = str(doc.get("trash_url") or "")
            out.append({"source": "TRaSH", "app": app, "id": f"trash:{app}:{fn[:-5]}",
                        "name": _tpl_name(doc.get("name")) or fn[:-5], "about": _plain(doc.get("trash_description")),
                        "url": url if url.startswith("https://trash-guides.info/") else "https://trash-guides.info/",
                        "value": val, "unusable": why, "left_out": left,
                        "scores": {"min": doc.get("minFormatScore"), "until": doc.get("cutoffFormatScore"),
                                   "min_upgrade": doc.get("minUpgradeFormatScore"), "formats": len(fi)}})
    return out, notes


def dict_templates(db):
    """-> (templates, notes): Dictionarry's quality profiles from its replayed database, once per app (its quality
    names go through quality_api_mappings, so Sonarr gets 'Bluray-1080p Remux' for 'Remux-1080p')"""
    out, notes = [], []
    try:
        profs = db.execute("select name, description, upgrades_allowed, minimum_custom_format_score, "
                           "upgrade_until_score, upgrade_score_increment from quality_profiles order by name").fetchall()
        maps = {(q, a): n for q, a, n in db.execute(
            "select quality_name, arr_type, api_name from quality_api_mappings").fetchall()}
    except sqlite3.Error as e:
        return [], [f"Dictionarry: can't read its quality profiles ({e})"]
    for name, desc, upg, mn, until, inc in profs[:TEMPLATE_MAX_PER_APP]:
        try:
            rows = db.execute("select quality_name, quality_group_name, enabled, upgrade_until from "
                              "quality_profile_qualities where quality_profile_name = ? order by position",
                              (name,)).fetchall()
            members = collections.defaultdict(list)
            for g, q in db.execute("select quality_group_name, quality_name from quality_group_members where "
                                   "quality_profile_name = ? order by position", (name,)).fetchall():
                members[g].append(q)
            langs = db.execute("select language_name, type from quality_profile_languages where "
                               "quality_profile_name = ?", (name,)).fetchall()
            nfmt = db.execute("select count(*) from quality_profile_custom_formats where quality_profile_name = ?",
                              (name,)).fetchone()[0]
        except sqlite3.Error as e:
            notes.append(f"Dictionarry {name}: {e}")
            continue
        for app in ("radarr", "sonarr"):
            m = lambda q: maps.get((q, app), q)        # noqa: E731
            entries, cut = [], None
            for q, g, en, uu in rows:
                if not en:
                    continue
                top = m(q) if q else g
                entries.append((top, [m(x) for x in members.get(g, [])] if g else None))
                if uu:
                    cut = top
            lang = langs[0][0] if len(langs) == 1 and langs[0][1] == "simple" else None
            val, why = template_value(entries, cut, upg, lang, app)
            left = []
            if app == "radarr" and langs and "language" not in val:
                left.append("language rule " + ", ".join(f"{a} ({b})" for a, b in langs)[:60] +
                            " (only Any or Original can be staged)")
            slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60]
            out.append({"source": "Dictionarry", "app": app, "id": f"dict:{app}:{slug}",
                        "name": _tpl_name(name) or slug, "about": _plain(desc), "url": DICT_SITE, "value": val,
                        "unusable": why, "left_out": left, "scores": {"min": mn, "until": until, "min_upgrade": inc, "formats": nfmt}})
    return out, notes


def cmd_profile_templates(model, args):
    """read-only: fetch TRaSH's and Dictionarry's quality-profile templates and save them, converted, for the
    Templates page. A template that changed since the last run is marked. Nothing is staged or written to an arr."""
    banner(model, "profile-templates")
    sp = state_path(model, TEMPLATES_REPORT)
    try:
        with open(sp) as fh:
            prev = {t["id"]: t.get("value") for t in json.load(fh).get("templates") or [] if isinstance(t, dict)}
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        prev = None
    tpls, notes = trash_templates()
    try:
        db, dn, _ = dict_database()
        dt, dn2 = dict_templates(db)
        tpls += dt
        notes += dn + dn2
    except (OSError, ValueError, RuntimeError, tarfile.TarError, sqlite3.Error) as e:
        notes.append(f"Dictionarry: can't read the database ({e})")
    if not tpls:
        die("profile-templates: could not read any template: " + "; ".join(notes[:3]))
    seen = set()
    uniq = []
    for t in tpls:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        t["changed"] = prev is not None and t["id"] in prev and prev[t["id"]] != json.loads(json.dumps(t["value"]))
        t["new"] = prev is not None and t["id"] not in prev
        uniq.append(t)
    write_json_atomic(sp, {"at": now().isoformat(timespec="seconds"), "templates": uniq, "notes": notes})
    for src in ("TRaSH", "Dictionarry"):
        for app in ("radarr", "sonarr"):
            sel = [t for t in uniq if t["source"] == src and t["app"] == app]
            if sel:
                print(f"\n## {src} {app}: {len(sel)}")
                for t in sel:
                    flag = "CHANGED " if t["changed"] else "NEW     " if t["new"] else "        "
                    v = t["value"]
                    print(f"  {flag}{t['name'][:40]:40} until {v.get('cutoff', '?')}"
                          + (f"  (can't stage: {'; '.join(t['unusable'])[:80]})" if t["unusable"] else ""))
    for x in notes:
        print(f"  note: {x}")
    ch = [t for t in uniq if t["changed"]]
    print(f"\nPROFILE TEMPLATES: {len(uniq)} template(s)" + (f", {len(ch)} changed since the last run" if ch else "")
          + ". Stage one on the Templates page; nothing is written here.")
    return 0


# ================================================================= TRaSH non-tier formats and size presets (vendored)
# data/trash-formats.json: TRaSH Guides' HDR, audio, streaming-service and language custom formats, their cf-groups,
# conflicts.json and quality-size presets, copied from a reviewed commit by tools/vendor_trash.py (never fetched at
# run time). The Templates page stages a format into one library's custom_formats, or a preset into its
# quality_sizes; plan → Apply writes them like any other entry. Scores: the owner picks one (0 = mark only); TRaSH's
# is shown beside it, never staged on its own, because positive scores count in the bonus stack the ladder's tier
# gap must stay above (tiered_score_invariants).
TRASH_FORMATS_FILE = "trash-formats.json"
TRASH_ID_RX = re.compile(r"^[0-9a-f]{32}\Z")
TRASH_CATEGORIES = ("HDR", "Audio", "Streaming", "Language")
# this tool's own formats that already score the same thing: staging both scores a release twice
TRASH_OVERLAPS = {"HDR": ("HDR/DV (block)",),
                  "Audio": ("Audio lossless", "Audio surround", "Audio stereo only"),
                  "Streaming": ("Streaming service (top)", "Streaming service (good)", "Streaming service",
                                "Streaming service: Hulu (penalty)", "Streaming service: MA (below 2160p)"),
                  "Language": ("Not original language", "Language code tag (not original)",
                               "Dual audio (extra language)", "Dual audio (English title)")}
_TRASH_CACHE = {}


def _trash_num(v):
    return v is None or (isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 2000)


def trash_catalog(data_dir=None):
    """-> the vendored catalog, checked, or None when the file is missing or unreadable. Each app holds:
    formats {trash id: {name, category, score (TRaSH's default or None), about, entry (the custom_formats entry it
    stages, score 0), unusable [why it can't be staged]}}, groups [{id, name, category, about, default, formats
    [{id, required, default}]}], conflicts [[{id, name}]] and sizes [{id, name, type, qualities {name: {min,
    preferred, max}}}]. Anything malformed in the file is left out, never trusted."""
    p = os.path.join(data_dir or os.path.join(TOOL_DIR, "data"), TRASH_FORMATS_FILE)
    try:
        st = os.stat(p)
        key = (p, st.st_mtime_ns, st.st_size)
        if key in _TRASH_CACHE:
            return _TRASH_CACHE[key]
        with open(p, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    src = raw.get("source") if isinstance(raw.get("source"), dict) else {}
    commit = str(src.get("commit") or "")
    out = {"source": {"repo": "https://github.com/TRaSH-Guides/Guides",
                      "commit": commit if re.match(r"^[0-9a-f]{7,40}\Z", commit) else "",
                      "date": str(src.get("date") or "")[:10]}}
    tag = f"commit {out['source']['commit'][:12]}" if out["source"]["commit"] else "vendored copy"
    for app in ("radarr", "sonarr"):
        a = raw.get(app) if isinstance(raw.get(app), dict) else {}
        fmts = {}
        for tid, f in (a.get("formats") or {}).items() if isinstance(a.get("formats"), dict) else []:
            if not TRASH_ID_RX.match(str(tid)) or not isinstance(f, dict) or f.get("category") not in TRASH_CATEGORIES:
                continue
            name = f.get("name")
            entry = collections.OrderedDict([("name", name), ("score", 0),
                                             ("includeCustomFormatWhenRenaming",
                                              f.get("includeCustomFormatWhenRenaming") is True),
                                             ("specifications", f.get("specifications")),
                                             ("_trash_id", tid),
                                             ("_template", f"TRaSH: {str(name)[:80]} ({tag})")])
            why = custom_format_errors([entry])
            if not isinstance(name, str) or not name.strip():
                continue
            sc = f.get("score")
            fmts[tid] = {"id": tid, "name": name[:100], "category": f["category"],
                         "score": sc if isinstance(sc, int) and not isinstance(sc, bool) else None,
                         "about": _plain(f.get("trash_description"), 300),
                         "entry": entry, "unusable": [w[len(name) + 3:] if w.startswith(f"'{name}' ") else w
                                                       for w in why][:3],
                         "conditions": len(f.get("specifications") or []) if isinstance(f.get("specifications"),
                                                                                         list) else 0}
        groups = []
        for g in a.get("groups") or [] if isinstance(a.get("groups"), list) else []:
            if not isinstance(g, dict) or g.get("category") not in TRASH_CATEGORIES or \
                    not TRASH_ID_RX.match(str(g.get("id") or "")):
                continue
            ms = [{"id": m["id"], "required": m.get("required") is True, "default": m.get("default") is True}
                  for m in g.get("formats") or [] if isinstance(m, dict) and m.get("id") in fmts]
            if ms:
                groups.append({"id": g["id"], "name": str(g.get("name") or "")[:100], "category": g["category"],
                               "about": _plain(g.get("about"), 400), "default": g.get("default") is True,
                               "formats": ms})
        conflicts = []
        for s in a.get("conflicts") or [] if isinstance(a.get("conflicts"), list) else []:
            cs = [{"id": str(x.get("id")), "name": str(x.get("name") or "")[:100]} for x in s if isinstance(s, list)
                  and isinstance(x, dict) and TRASH_ID_RX.match(str(x.get("id") or ""))] if isinstance(s, list) else []
            if len(cs) >= 2:
                conflicts.append(cs)
        sizes = []
        for z in a.get("sizes") or [] if isinstance(a.get("sizes"), list) else []:
            if not isinstance(z, dict) or not re.match(r"^[a-z0-9-]{1,40}\Z", str(z.get("name") or "")):
                continue
            qs = collections.OrderedDict()
            for q in z.get("qualities") or [] if isinstance(z.get("qualities"), list) else []:
                qn = q.get("quality") if isinstance(q, dict) else None
                vals = {k: q.get(k) for k in ("min", "preferred", "max")} if isinstance(q, dict) else {}
                if isinstance(qn, str) and TEMPLATE_NAME_RX.match(qn) and all(_trash_num(v) for v in vals.values()) \
                        and vals["min"] is not None:
                    qs[qn] = vals
            if qs:
                sizes.append({"id": str(z.get("id") or "")[:32], "name": z["name"], "type": str(z.get("type") or ""),
                              "qualities": qs})
        out[app] = {"formats": fmts, "groups": groups, "conflicts": conflicts, "sizes": sizes}
    _TRASH_CACHE.clear()
    _TRASH_CACHE[key] = out
    return out


def trash_conflicts(cat_app, entries, keep=()):
    """-> ["SDR and SDR (no WEBDL)", ...]: each TRaSH conflicts.json set with two or more members present, a member
    being a custom_formats entry with its _trash_id or, written by hand or kept in the arr (keep_formats), its exact
    name. cat_app: one app's part of trash_catalog()."""
    ids = {str(e.get("_trash_id")) for e in entries or [] if isinstance(e, dict) and e.get("_trash_id")}
    names = {str(e.get("name")) for e in entries or [] if isinstance(e, dict)} | {str(k) for k in keep or ()}
    out = []
    for s in (cat_app or {}).get("conflicts") or []:
        hit = [x["name"] or x["id"] for x in s if x["id"] in ids or (x["name"] and x["name"] in names)]
        if len(hit) >= 2:
            out.append(" and ".join(hit))
    return out


# ================================================================= batch explain / fixture bench
def bench_titles(model, titles, only=None):
    """offline: what this tool's formats make of each title, per tiered/addon library (no arr is called)"""
    out = []
    libs = [n for n, c in model.c["instances"].items() if c["mode"] in ("tiered", "addon") and (not only or n in only)
            and not lib_skipped(model, n)]          # --app and --exclude narrow it, as they do a live explain
    builds = {n: Builder(model, n).build() for n in libs}
    for t in titles:
        res = []
        for n in libs:
            app = model.inst(n)["app"]
            R = builds[n]
            exp = evaluate(list(R["cfs"].values()), t, app)
            res.append({"instance": n, "app": app, "expected": {
                "formats": sorted(exp), "score": sum(R["scores"].get(c, 0) for c in exp), "tier": _label(exp, R)}})
        out.append({"title": t, "instances": res})
    return out


def fixture_entries(model, results):
    """{app: [{"t", "must"}]} in tests/fixtures.json's shape, from bench or explain results (expected side)"""
    out = {}
    tier_like = re.compile(r"^(x265 |x264 Tier|Large x264|LQ|.*\(block\)$)")
    for r in results:
        for x in r["instances"]:
            if "expected" not in x:
                continue
            must = [f for f in x["expected"]["formats"] if tier_like.match(f)]
            lst = out.setdefault(x["app"], [])
            if not any(e["t"] == r["title"] for e in lst):
                lst.append({"t": r["title"], "must": must})
    return out


# ================================================================= fleet doctor (read-only on every instance)
# What the arrs and Prowlarr already know, on all of them (protected ones included: GETs only): health checks,
# dangerous settings, settings that drifted between siblings, Prowlarr sync problems, file loss, release/delay
# profiles that reject a tier, library hygiene and stuck tasks. Nothing here writes to any app.
HEALTH_GUARD_SOURCES = ("DownloadClient", "RootFolderCheck", "MountCheck", "ImportMechanismCheck",
                        "IndexerSearchCheck")
KNOWN_FLEET_KEYS = {"baseline", "file_loss_alarm", "failing_hours", "max_queued_searches", "skip", "pairs",
                    "slow_indexer_ms", "indexer_window_days", "failing_indexer_share"}
FLEET_DEFAULTS = {"file_loss_alarm": 20, "failing_hours": 6, "max_queued_searches": 10}
SEV_ORDER = {"danger": 0, "warn": 1, "info": 2}


def fleet_settings(model):
    out = dict(FLEET_DEFAULTS)
    out.update({k: v for k, v in (model.c.get("fleet") or {}).items() if not k.startswith("_")})
    return out


# ---------------------------------------------------------------- consistency matrix and 4K <-> 1080p coverage
def _item_has_file(app, it):
    if app == "radarr":
        return bool(it.get("hasFile"))
    return ((it.get("statistics") or {}).get("episodeFileCount") or 0) > 0


def matrix_row(app, cli, items, settings):
    """the settings that matter, one cell each, for the /fleet matrix. The most used quality profile among monitored
    titles stands for the instance."""
    profs = {p.get("id"): p for p in _safe_get(cli, "/qualityprofile", []) or []}
    use = collections.Counter(i.get("qualityProfileId") for i in items if i.get("monitored"))
    row = {}
    if use:
        pid, k = use.most_common(1)[0]
        p = profs.get(pid) or {}

        def qname(q):
            return (q.get("quality") or {}).get("name") or q.get("name")
        cut = next((qname(q) for q in p.get("items") or [] if (q.get("quality") or {}).get("id") == p.get("cutoff")
                    or q.get("id") == p.get("cutoff")), p.get("cutoff"))
        row.update(profile=p.get("name"), profile_share=round(100 * k / sum(use.values())), cutoff=cut,
                   upgrades=p.get("upgradeAllowed"), min_score=p.get("minFormatScore"),
                   until_score=p.get("cutoffFormatScore"), min_upgrade=p.get("minUpgradeFormatScore"))
    fmt = str(settings.get("standardMovieFormat" if app == "radarr" else "standardEpisodeFormat") or "")
    if fmt:
        row["naming_codec"] = bool(re.search(r"VideoCodec|Quality Full|MediaInfo Simple|MediaInfo Full", fmt, re.I))
        row["naming_group"] = "release group" in fmt.lower()
    for k in ("downloadPropersAndRepacks", "rssSyncInterval", "minimumFreeSpaceWhenImporting", "copyUsingHardlinks",
              "recycleBin set", "recycleBinCleanupDays"):
        if k in settings:
            row[k] = settings[k]
    roots = sorted(r.get("path") for r in _safe_get(cli, "/rootfolder", []) or [] if r.get("path"))
    row["roots"] = ", ".join(roots)
    row["tags"] = len(_safe_get(cli, "/tag", []) or [])
    row["titles"] = len(items)
    return row


PROFILES_VIEW_MAX = 60          # quality, delay and release profiles each: more is not a real library


def profiles_view(app, cli):
    """the status page's Profiles view (read-only, from the fleet job): every quality profile (cutoff, upgrades,
    allowed qualities and groups highest first, the score thresholds), every delay profile and, on Sonarr, every
    release profile, as plain values"""
    tags = {t.get("id"): str(t.get("label") or "") for t in _safe_get(cli, "/tag", []) or [] if isinstance(t, dict)}
    out = {"quality": [], "delay": [], "release": []}
    for p in (_safe_get(cli, "/qualityprofile", []) or [])[:PROFILES_VIEW_MAX]:
        if not isinstance(p, dict):
            continue
        items = [x for x in p.get("items") or [] if isinstance(x, dict)]
        out["quality"].append({
            "id": p.get("id"), "name": str(p.get("name") or "")[:120], "cutoff": str(cutoff_name(p) or "")[:80],
            "upgrades": p.get("upgradeAllowed") if isinstance(p.get("upgradeAllowed"), bool) else None,
            "allowed": [[str(n or "")[:60], [str(x)[:60] for x in m] if m else None]
                        for n, a, m in quality_layout(items) if a][:40],
            "min_score": p.get("minFormatScore"), "until_score": p.get("cutoffFormatScore"),
            "min_upgrade": p.get("minUpgradeFormatScore"),
            # how many formats carry a score here (Settings' score_profiles picker flags a profile already scored)
            "scored": sum(1 for fi in p.get("formatItems") or [] if isinstance(fi, dict) and fi.get("score")),
            "language": str((p.get("language") or {}).get("name") or "")[:40] if app == "radarr" else ""})
    inv = {v: k for k, v in DELAY_FIELDS.items()}
    for d in (_safe_get(cli, "/delayprofile", []) or [])[:PROFILES_VIEW_MAX]:
        if isinstance(d, dict):
            row = {inv[k]: d.get(k) for k in inv if k in d}
            row.update(id=d.get("id"), order=d.get("order"),
                       tags=sorted(tags.get(t, str(t)) for t in d.get("tags") or []))
            out["delay"].append(row)
    if app == "sonarr":
        for r in (_safe_get(cli, "/releaseprofile", []) or [])[:PROFILES_VIEW_MAX]:
            if isinstance(r, dict):
                out["release"].append({
                    "id": r.get("id"), "name": str(r.get("name") or "")[:120], "enabled": r.get("enabled"),
                    "required": [str(x)[:200] for x in (r.get("required") or [])[:30]],
                    "ignored": [str(x)[:200] for x in (r.get("ignored") or [])[:30]],
                    "indexer": r.get("indexerId") or 0,
                    "tags": sorted(tags.get(t, str(t)) for t in r.get("tags") or [])})
    out.update(quality_sizes_view(app, cli))
    return out


def _qs_cell(v):
    return round(float(v), 2) if _qs_num(v) else None


def quality_sizes_view(app, cli):
    """the Profiles page's quality sizes (MB per minute, as the arr's UI shows them): Radarr and Sonarr 4 from
    /qualitydefinition ("sizes"); Sonarr 5 per profile ("profile_sizes", {profile: rows}), where they live there"""
    v5 = sizes_in_profiles(app, getattr(cli, "version", None))
    out = {"sizes": [], "profile_sizes": {}, "sizes_in_profiles": v5}
    if v5:
        for p in (_safe_get(cli, "/qualityprofile", []) or [])[:PROFILES_VIEW_MAX]:
            if isinstance(p, dict):
                out["profile_sizes"][str(p.get("name") or "")[:120]] = [
                    {"quality": str((it.get("quality") or {}).get("name") or "")[:60], "min": _qs_cell(it.get("minSize")),
                     "preferred": _qs_cell(it.get("preferredSize")), "max": _qs_cell(it.get("maxSize"))}
                    for it in leaf_items(p)][:60]
        return out
    for q in (_safe_get(cli, "/qualitydefinition", []) or [])[:80]:
        if isinstance(q, dict):
            out["sizes"].append({"quality": str((q.get("quality") or {}).get("name") or "")[:60],
                                 "title": str(q.get("title") or "")[:60], "min": _qs_cell(q.get("minSize")),
                                 "preferred": _qs_cell(q.get("preferredSize")), "max": _qs_cell(q.get("maxSize"))})
    return out


def fleet_pairs(model, names):
    """{4K instance: its 1080p partner}: fleet.pairs, else by name (radarr-4k -> radarr)"""
    cfg = {k: v for k, v in (fleet_settings(model).get("pairs") or {}).items() if not k.startswith("_")}
    if cfg:
        return {a: b for a, b in cfg.items() if a in names and b in names}
    out = {}
    for n in names:
        if is_4k(n, model):
            base = re.sub(r"[-_ ]?(?:4k|uhd|2160p?)", "", n, flags=re.I)
            if base in names and base != n:
                out[n] = base
    return out


def _cov_folder(i):
    """a title's own folder name, case folded and NFC-normalized (two arrs may report one name in different Unicode
    forms): the arr's path without the root folder ("X-Men (2000)")"""
    p = str(i.get("path") or "").replace("\\", "/").rstrip("/")
    return unicodedata.normalize("NFC", p.rsplit("/", 1)[-1]).casefold() if p else ""


def _cov_title(i):
    """(title, year) with only letters and digits kept, for the last lookup step"""
    t = re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", str(i.get("title") or "")).casefold())
    return (t, i.get("year")) if t and i.get("year") else None


class _CovIndex:
    """one library's titles, looked up the way coverage() does: its own id first, then the IMDb id, the title's
    folder name, and the title and year. A title the arr matched to the wrong movie or series (X-Men (2000)
    imported as "X-Men: The Mutant Watch", another TMDb id, in the folder "X-Men (2000)") is found by the folder"""

    STEPS = (("imdb", "IMDb"), ("folder", "folder"), ("title", "title and year"))

    def __init__(self, app, items, has=None):
        self.app, self.key = app, ("tmdbId" if app == "radarr" else "tvdbId")
        self.has = has or _item_has_file
        self.by = {"id": {}, "imdb": {}, "folder": {}, "title": {}}
        for i in items:
            for step, v in self.keys(i).items():
                if v:
                    have = self.by[step].get(v)
                    # two entries on one key: the one with a file stands for it
                    if have is None or (not self.has(app, have) and self.has(app, i)):
                        self.by[step][v] = i

    def keys(self, i):
        return {"id": i.get(self.key), "imdb": str(i.get("imdbId") or "").strip().lower() or None,
                "folder": _cov_folder(i) or None, "title": _cov_title(i)}

    def find(self, i):
        """-> (the entry with a file found another way or None, the lookup in words). Called for a title the other
        side has no file for by id; an entry found by id (with no file) is said, and the other steps skip it"""
        k = self.keys(i)
        idw = "TMDb" if self.app == "radarr" else "TVDb"
        own = self.by["id"].get(k["id"]) if k["id"] else None
        said = [(f"{idw} {k['id']}: {_cov_name(own)}, no file" if own is not None else f"{idw} {k['id']}: none")
                if k["id"] else f"no {idw} id"]
        for step, word in self.STEPS:
            if not k[step]:
                continue
            hit = self.by[step].get(k[step])
            if hit is None or hit is own:
                said.append(f"{word}: none")
            elif self.has(self.app, hit):
                said.append(f"{word}: {_cov_name(hit)}, {idw} {hit.get(self.key)}")
                return hit, "; ".join(said)
            else:
                said.append(f"{word}: {_cov_name(hit)}, no file")
        return None, "; ".join(said)


def _cov_name(i):
    return f"{i.get('title')} ({i.get('year')})" if i.get("year") else str(i.get("title"))


def coverage(app, items_4k, items_hd, n_ex=30):
    """titles with a 4K file and no 1080p one, and the reverse. Matched by TMDb/TVDb id; a title the other side lacks
    by id is looked up again by IMDb id, folder name, then title and year (_CovIndex). One found that way, with a
    file, is not "no 1080p": it goes in "elsewhere" (the two entries, how they were matched), since one of the two
    arr entries is probably the wrong movie or series. Each example says how the other side was looked up"""
    key = "tmdbId" if app == "radarr" else "tvdbId"
    a = {i.get(key): i for i in items_4k if i.get(key)}
    b = {i.get(key): i for i in items_hd if i.get(key)}
    ia, ib = _CovIndex(app, items_4k), _CovIndex(app, items_hd)
    only4, onlyhd, elsewhere, look = [], [], [], {}
    paired = set()
    for side, mine, other, idx in (("4k", a, b, ib), ("hd", b, a, ia)):
        for k, it in mine.items():
            if not _item_has_file(app, it) or (k in other and _item_has_file(app, other[k])):
                continue
            hit, how = idx.find(it)
            look[(side, id(it))] = how
            if hit is None:
                (only4 if side == "4k" else onlyhd).append(it)
                continue
            u, h = (it, hit) if side == "4k" else (hit, it)
            if (id(u), id(h)) not in paired:
                paired.add((id(u), id(h)))
                elsewhere.append({"uhd_title": _cov_name(u), "uhd_id": _cov_int(u.get("id")),
                                  "uhd_key": _cov_int(u.get(key)), "hd_title": _cov_name(h),
                                  "hd_id": _cov_int(h.get("id")), "hd_key": _cov_int(h.get(key)),
                                  "how": how[:300]})

    def ex(items, side):
        # the examples by name, each one's id in its own library (the Apps page links its title page), and how the
        # other side was looked up
        rows = sorted(((_cov_name(i), i.get("id"), look.get((side, id(i)), "")) for i in items),
                      key=lambda x: x[0])[:n_ex]
        return [x[0] for x in rows], [_cov_int(x[1]) for x in rows], [x[2][:300] for x in rows]
    t4, i4, l4 = ex(only4, "4k")
    th, ih, lh = ex(onlyhd, "hd")
    elsewhere.sort(key=lambda x: x["uhd_title"])
    return {"only_4k": len(only4), "only_4k_titles": t4, "only_4k_ids": i4, "only_4k_lookup": l4,
            "only_hd": len(onlyhd), "only_hd_titles": th, "only_hd_ids": ih, "only_hd_lookup": lh,
            "elsewhere": len(elsewhere), "elsewhere_titles": elsewhere[:n_ex],
            "matched_by": "TMDb" if app == "radarr" else "TVDb"}


def _cov_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def mb_words(mb):
    """an arr's size setting in MB (MiB) as a finding writes it, in the GB the rest of the sentence uses: "10 GB"
    for 10000; under 1 GB it stays in MB"""
    try:
        mb = float(mb or 0)
    except (TypeError, ValueError):
        return f"{mb} MB"
    if mb * 1048576 >= 1e9:
        return f"{mb * 1048576 / 1e9:,.0f} GB"
    return f"{mb:,.0f} MB"


def finding(sev, check, msg, fix="", ref=None, names=None):
    """ref: ids the Apps page's fix buttons need (an indexer's or delay profile's id, a current value). Plain ints,
    bools and short enum strings only: never a record or a field of one. names: the things a message lists, exactly
    as it lists them (joined by ", "), so the page shows them as a list without splitting a name that has a comma"""
    f = {"sev": sev, "check": check, "msg": msg, "fix": fix}
    if ref:
        f["ref"] = ref
    if names:
        f["names"] = [str(x)[:200] for x in names][:50]
    return f


def health_blockers(health, prefixes=HEALTH_GUARD_SOURCES):
    """the health errors that make a search or an import pointless right now"""
    return [h for h in health or [] if h.get("type") == "error" and str(h.get("source") or "").startswith(prefixes)]


def health_guard(clients):
    """-> reason to wait, or None. Fails closed: an arr whose /health can't be read waits too."""
    for n, (cli, app, ver) in clients.items():
        try:
            h = get_list(cli, "/health")
        except Exception as e:
            return f"cannot read {n} health ({e})"
        b = health_blockers(h)
        if b:
            return f"{n} health error {b[0].get('source')}: {app_words(b[0].get('message') or '')[:120]}"
    return None


ROOT_FREE_MARGIN_GB = 10
BACKUP_MAX_DAYS = 14             # fleet: warn when an arr's newest backup is older


def root_free_problems(cli, margin_gb=ROOT_FREE_MARGIN_GB):
    """[(path, free bytes, floor bytes)] for root folders the arr can't import into soon: free space under its own
    "minimum free space when importing" plus margin_gb. The arr refuses imports below that minimum, so grabs pile up
    in the queue. Raises when either answer can't be read."""
    mm = get_settings(cli, "/config/mediamanagement")
    floor = int(mm.get("minimumFreeSpaceWhenImporting") or 0) * 1048576 + margin_gb * 1e9
    out = []
    for r in get_list(cli, "/rootfolder"):
        free = r.get("freeSpace")
        if r.get("accessible") is not False and isinstance(free, (int, float)) and free < floor:
            out.append((r.get("path"), free, floor))
    return out


def root_free_guard(clients, margin_gb=ROOT_FREE_MARGIN_GB):
    """backlog (02 #12): -> reason to wait while a library's root folder is about to refuse imports. Fails closed."""
    for n, (cli, app, ver) in clients.items():
        try:
            bad = root_free_problems(cli, margin_gb)
        except Exception as e:
            return f"cannot read {n} root folders ({str(e)[:80]})"
        if bad:
            p, free, floor = bad[0]
            return (f"{n} root folder {p} has {free / 1e9:.0f} GB free, under the {floor / 1e9:.0f} GB it needs to "
                    f"keep importing (minimum free space when importing + {margin_gb} GB)")
    return None


def command_guard(clients, max_searches=10):
    """-> reason to wait while an arr is busy: more than max_searches searches queued, or a backup, housekeeping or
    update running (a search then times out or competes for the database)"""
    for n, (cli, app, ver) in clients.items():
        try:
            cmds = get_list(cli, "/command")
        except Exception as e:
            return f"cannot read {n} commands ({e})"
        act = [c for c in cmds if isinstance(c, dict) and c.get("status") in ("queued", "started")]
        busy = [c for c in act if c.get("name") in ("Backup", "Housekeeping", "ApplicationUpdate")]
        if busy:
            return f"{n} is running {busy[0]['name']}"
        k = sum(1 for c in act if str(c.get("name") or "").endswith("Search"))
        if k > max_searches:
            return f"{n} has {k} searches queued (limit {max_searches})"
    return None


def queued_targets(clients, failed=None, stuck=()):
    """{(instance, id, season)} already downloading: the sweep skips them instead of searching again. failed: a set
    that gets each instance whose queue could not be read. stuck: queue_stuck_ids, which don't count"""
    out = set()
    for n, (cli, app, ver) in clients.items():
        try:
            q = queue_read(cli, app)
            if queue_truncated(q):
                raise RuntimeError("the queue is longer than this tool reads")
            recs = q.get("records") or []
        except Exception:
            if failed is not None:
                failed.add(n)
            continue
        for r in recs:
            if (n, str(r.get("downloadId") or "").lower()) in stuck:
                continue
            if app == "radarr" and r.get("movieId"):
                out.add((n, r["movieId"], ""))
            elif app == "sonarr" and r.get("seriesId") is not None:
                out.add((n, r["seriesId"], r.get("seasonNumber")))
    return out


def _safe_get(cli, path, default=None):
    try:
        return cli.get(path)
    except Exception:
        return default


# 1.2.10 (S10-3): what the settings check reads -> (its words on "not checked: ...", the checks that need it). A check
# as "name:sev" needs it for its findings of that severity only
LINT_READS = {
    "/config/mediamanagement": ("Media Management settings", (
        "recycle-bin", "propers", "hardlinks", "mediainfo", "episode-title", "root-free")),
    "/rootfolder": ("root folders", ("recycle-bin:danger", "root-folder", "root-free", "unmapped-folders")),
    "/remotepathmapping": ("remote path mappings", ("recycle-bin:danger",)),
    "/customformat": ("custom formats", ("propers", "cf-duplicate", "cf-size-zero")),
    "/config/downloadclient": ("failed download settings", ("completed-handling", "redownload")),
    "/config/importlist": ("import list settings", ("import-list-sync",)),
    "/importlist": ("import lists", ("import-list-sync",)),
    "/indexer": ("indexers", ("indexer-blocklist",)),
    "/qualityprofile": ("quality profiles", ("cutoff-score", "propers")),
    "/config/naming": ("naming", ("naming-space",)),
    "/downloadclient": ("download clients", ("delay-profile",)),
    "/delayprofile": ("delay profiles", ("delay-profile",)),
    "/movie": ("titles", ("availability",)),
    "/releaseprofile": ("release profiles", ("release-profile",)),
    "/tag/detail": ("tags", ("unused-tag",)),
    "/system/task": ("scheduled tasks", ("stuck-task",)),
    "/system/backup": ("backups", ("backup-age",)),
    "/config/indexer": ("indexer settings", ()),
}


def read_noted(cli, path, default, missed, kind=None):
    """_safe_get for the settings check: a read that failed, or an answer that isn't kind (default's own), is noted in
    missed ({words: checks}, LINT_READS) and never read as "none". The app's own 404 is an address this version lacks:
    not a failed read (one with a web page in it is a proxy's). An empty /config block is no answer: it has an id"""
    try:
        got = cli.get(path)
    except Exception as e:                           # noqa: BLE001  a report: never stops the fleet check
        if re.search(r"\bHTTP 404\b(?!\s*<)", str(e)):
            return default
        got = None
    if isinstance(got, kind or type(default)) and (got or not path.startswith("/config/")):
        return got
    words, needs = LINT_READS[path]
    missed[words] = needs
    return default


def keep_unread(insts, prev, missed):
    """1.2.10 (S10-3): a check that couldn't be read keeps what the last report found (and the settings it read), and one
    line says what wasn't checked: a finding is gone only when the read behind it worked. insts: this run's,
    prev: the last report's, missed: {library: {words: checks}}"""
    was = prev.get("instances") if isinstance(prev.get("instances"), dict) else {}
    for n, miss in missed.items():
        r, old = insts.get(n), was.get(n) if isinstance(was.get(n), dict) else {}
        if not miss or r is None:
            continue
        needs = {c for v in miss.values() for c in v}
        have = {(f["check"], f["msg"]) for f in r["findings"]}
        kept = [f for f in old.get("findings") or [] if isinstance(f, dict) and
                {f.get("check"), f"{f.get('check')}:{f.get('sev')}"} & needs and (f["check"], f.get("msg")) not in have]
        r["findings"] += kept
        if isinstance(old.get("settings"), dict):
            r["settings"] = dict(old["settings"], **(r.get("settings") or {}))
        if "file-loss:danger" in needs and isinstance(old.get("file_loss"), dict):
            r.setdefault("file_loss", old["file_loss"])
        r["findings"].append(finding("info", "not-checked", f"not checked: {', '.join(sorted(miss))}"
                                     + (". What the last check found there is kept" if kept else ""),
                                     "Press Check again on Apps; if it stays, look in the app's log"))
        r["findings"].sort(key=lambda x: SEV_ORDER.get(x.get("sev"), 3))


def _paths_under(path, roots):
    p = (path or "").rstrip("/") + "/"
    return [r for r in roots if r and p.startswith(r.rstrip("/") + "/")]


MEDIAINFO_OFF_WHY = ("Analyse video files is off: new files get no media info, so the naming fix's codec token "
                     "comes out empty and import-check, hdr-audit and the language and subtitle checks skip them "
                     "without saying so")
MEDIAINFO_FIX = "Turn on Analyse video files: Settings → Media Management (Show Advanced)"


def mediainfo_off(cli):
    """the warning when the arr's "Analyse video files" (enableMediaInfo) is off, else None. Not read, or a version
    without the field: None (nothing is claimed)."""
    mm = _safe_get(cli, "/config/mediamanagement", {})
    if isinstance(mm, dict) and mm.get("enableMediaInfo") is False:
        return f"{MEDIAINFO_OFF_WHY}. {MEDIAINFO_FIX}"
    return None


def cutoff_titles(findings, items):
    """1.1.3 (APPS-7): how many monitored titles use the profile of each cutoff-score warning (ref "titles"). None:
    nothing upgrades on it, so it is a note, not a warning. items: the library's titles, None when not read"""
    if not isinstance(items, list):
        return
    use = collections.Counter(x.get("qualityProfileId") for x in items if isinstance(x, dict) and x.get("monitored"))
    for f in findings:
        ref = f.get("ref") or {}
        if f.get("check") != "cutoff-score" or not _plain_int(ref.get("profile")):
            continue
        ref["titles"] = use[ref["profile"]]
        if not ref["titles"]:
            f.update(sev="info", msg=f["msg"].replace(", so it never stops upgrading", "") +
                     ". No monitored title uses this profile, so it does nothing now")


def repack_scorers(cfs, profiles):
    """the ids of the quality profiles that score a Repack or Proper format above 0. Where none does, Do not Prefer would
    leave nothing that takes a repack"""
    ids = {c.get("id") for c in cfs if isinstance(c, dict) and re.search(r"repack|proper", c.get("name") or "", re.I)}
    return [p.get("id") for p in profiles if isinstance(p, dict) and any(
        isinstance(fi, dict) and fi.get("format") in ids and (fi.get("score") or 0) > 0 for fi in p.get("formatItems") or [])]


def propers_titles(findings, items):
    """the Propers warning only where a title uses a profile that scores a Repack or Proper format. items: the library's
    titles; None when not read, then it stays"""
    if not isinstance(items, list):
        return
    used = {x.get("qualityProfileId") for x in items if isinstance(x, dict)}
    findings[:] = [f for f in findings if f.get("check") != "propers" or
                   used & set((f.get("ref") or {}).get("profiles") or used)]


def lint_instance(model, n, app, cli, now_ts=None, missed=None):
    """-> (findings, settings snapshot). Every read is defensive: a field this version lacks is "not checked", and
    missed (a dict) gets what couldn't be read (read_noted)."""
    F, S = [], {}
    now_ts = now_ts or time.time()
    missed = {} if missed is None else missed

    def read(path, default):
        return read_noted(cli, path, default, missed)
    mm = read("/config/mediamanagement", {})
    roots = [r.get("path") for r in read("/rootfolder", [])]
    rpm = [m.get("localPath") for m in read("/remotepathmapping", [])]
    rb = (mm.get("recycleBin") or "").strip()
    if "recycleBin" in mm:
        dl_hit = _paths_under(rb, rpm) or re.search(r"/(usenet|torrents|downloads?)(/|$)", rb, re.I)
        if rb and dl_hit:
            F.append(finding("danger", "recycle-bin", f"recycle bin {rb} is inside a download folder: Radarr/Sonarr's "
                             f"daily cleanup deletes files there older than {mm.get('recycleBinCleanupDays')} days",
                             "Give it a folder of its own, e.g. "
                             f"/data/recycle/{n}/: Settings → Media Management → Recycling Bin"))
        elif rb and _paths_under(rb, roots):
            F.append(finding("danger", "recycle-bin", f"recycle bin {rb} is inside a root folder (the library)",
                             "Move it to a folder outside the library: Settings → Media Management → Recycling Bin"))
        elif not rb:
            F.append(finding("warn", "recycle-bin", "no recycle bin: upgrades and deletes are permanent",
                             f"Set a folder of its own, e.g. /data/recycle/{n}/: Settings → Media Management → Recycling Bin"))
    cfs = read("/customformat", [])
    scoring = repack_scorers(cfs, read("/qualityprofile", []))
    if mm.get("downloadPropersAndRepacks") not in (None, "doNotPrefer") and scoring:
        F.append(finding("warn", "propers", f"Propers and Repacks is '{arr_value_words(mm['downloadPropersAndRepacks'])}' while a "
                         "Repack/Proper format scores them: both act, and a repack can outrank a better release",
                         "Set Do not Prefer: Settings → Media Management → Propers and Repacks",
                         ref={"value": str(mm["downloadPropersAndRepacks"])[:40], "profiles": scoring}))
    # from Recyclarr / Profilarr: two formats with one name, and a size spec that can never match
    dup = [k for k, v in collections.Counter((c.get("name") or "").strip().lower() for c in cfs).items() if v > 1 and k]
    if dup:
        F.append(finding("warn", "cf-duplicate", f"{len(dup)} custom format name(s) used twice: "
                         f"{', '.join(dup[:5])}; a sync tool updates one and the other keeps scoring",
                         "Delete the copy that no profile scores: Settings → Custom Formats"))
    for c in cfs:
        for sp in c.get("specifications") or []:
            if sp.get("implementation") == "SizeSpecification" and not sp.get("negate"):
                mx = fval(sp, "max")
                if mx is not None and mx <= 0:
                    F.append(finding("warn", "cf-size-zero", f"format '{c.get('name')}': size condition "
                                     f"'{sp.get('name')}' has max {mx}, so it never matches",
                                     "Set a real maximum (GB), or delete the condition"))
    if mm.get("copyUsingHardlinks") is False:
        F.append(finding("warn", "hardlinks", "Use Hardlinks instead of Copy is off: every import copies the file",
                         "Turn on Use Hardlinks instead of Copy: Settings → Media Management"))
    if mm.get("enableMediaInfo") is False:
        F.append(finding("warn", "mediainfo", MEDIAINFO_OFF_WHY, MEDIAINFO_FIX))
    dlc = read("/config/downloadclient", {})
    if dlc.get("enableCompletedDownloadHandling") is False:
        F.append(finding("danger", "completed-handling", "Completed Download Handling is off: nothing imports",
                         "Turn on Completed Download Handling: Settings → Download Clients"))
    for k, what in (("autoRedownloadFailed", "Redownload Failed"),
                    ("autoRedownloadFailedFromInteractiveSearch", "Redownload Failed from Interactive Search")):
        if dlc.get(k) is False:
            F.append(finding("warn", "redownload", f"{what} is off: a removed or failed download is not replaced "
                             "(queue-clean's \"search again\" then does nothing)",
                             f"Turn on {what}: Settings → Download Clients → Failed Download Handling"))
    il = read("/config/importlist", {})
    lists = read("/importlist", [])
    lvl = il.get("listSyncLevel")
    if lvl and "delete" in str(lvl).lower() and lists:
        F.append(finding("danger", "import-list-sync", f"import list sync level '{lvl}': a title dropped from a list "
                         "is removed with its files", "Set Clean Library Level to Log only: Settings → Import Lists"))
    off, off_ids, own_ids, synced = [], [], [], []
    for ix in read("/indexer", []):
        fl = {f.get("name"): f.get("value") for f in ix.get("fields") or []
              if f.get("name") == REJECT_BLOCKLISTED_FIELD}
        if fl.get(REJECT_BLOCKLISTED_FIELD) is False and ix.get("protocol") == "torrent" \
                and ix.get("enableRss"):
            off.append(str(ix.get("name") or "?").replace(" (Prowlarr)", ""))
            synced.append(prowlarr_synced(ix.get("name")))
            if _plain_int(ix.get("id")):
                off_ids.append(ix["id"])
                own_ids += [] if synced[-1] else [ix["id"]]
    if off:
        F.append(finding("warn", "indexer-blocklist", f"Reject Blocklisted Torrent Hashes is off on {len(off)} "
                         f"indexer{'' if len(off) == 1 else 's'}: {', '.join(off)} (a removed release can come "
                         "straight back under another name)",
                         reject_blocklisted_fix(any(synced), not all(synced)),
                         ref=dict({"indexers": off_ids[:FIX_TARGETS_MAX]} if off_ids else {},
                                  **(dict({"prowlarr": "all" if all(synced) else "some"},
                                          **({"own": own_ids[:FIX_TARGETS_MAX]} if own_ids else {})) if any(synced) else {})),
                         names=off))
    for p in read("/qualityprofile", []):
        pos = sum(max(0, fi.get("score") or 0) for fi in p.get("formatItems") or [])
        cut = p.get("cutoffFormatScore")
        if p.get("upgradeAllowed") and cut is not None and pos and cut > pos:
            F.append(finding("warn", "cutoff-score", f"profile '{p['name']}': upgrade until score {cut} is above the {pos} "
                             "its formats can reach together, so it never stops upgrading",
                             "Lower Upgrade Until Custom Format Score: Settings → Profiles",
                             ref={"profile": p.get("id"), "cutoff": cut, "max": pos} if _plain_int(p.get("id")) and
                             _plain_int(pos) else None))
    nm = read("/config/naming", {})
    for k, v in nm.items():
        if isinstance(v, str) and k.endswith("Format") and v != v.strip():
            F.append(finding("warn", "naming-space", f"naming {k} has leading/trailing space: {v!r} (folders ending "
                             "in a space break on SMB/Windows)", "Remove the space: Settings → Media Management"))
    if app == "sonarr" and mm.get("episodeTitleRequired") == "always" and (model.inst(n) or {}).get("mode") == "tiered":
        F.append(finding("info", "episode-title", "Episode Title Required is 'always': a fresh episode with a TBA "
                         "title waits up to 12 h for the next refresh", "Set Only for Bulk Season Releases: Settings → "
                         "Media Management → Episode Title Required", ref={"value": "always"}))
    clients_dl = read("/downloadclient", [])
    protos = {c.get("protocol") for c in clients_dl if c.get("enable")}
    delays = read("/delayprofile", [])
    for d in delays if "download clients" not in missed else []:     # not read: not "no client is enabled"
        pp = d.get("preferredProtocol")
        if pp and pp not in protos and d.get(f"enable{str(pp).capitalize()}", True):
            to = {"usenet": "torrent", "torrent": "usenet"}.get(pp)
            ok = to in protos and d.get(f"enable{str(to).capitalize()}", True) is not False and _plain_int(d.get("id"))
            # what waits is a release of the other kind, for its own delay: at 0 nothing does (not read: not said)
            wait = d.get(f"{to}Delay") if to in protos and _plain_int(d.get(f"{to}Delay")) else None
            F.append(finding("info", "delay-profile", f"delay profile {d.get('id')} prefers {pp}, but no {pp} download "
                             "client is enabled" + ("" if wait is None else
                                                    f": a {to} release waits {wait} min first" if wait > 0 else
                                                    ". No effect now: no delay is set"),
                             "Change its preferred protocol: Settings → Profiles → Delay Profiles",
                             ref=dict({"delay": d["id"], "protocol": pp, "to": to},
                                      **({} if wait is None else {"wait": wait})) if ok else None))
    if app == "radarr":
        items = read("/movie", [])
        hist = collections.Counter(m.get("minimumAvailability") for m in items if m.get("monitored"))
        if "titles" not in missed:
            S["minimumAvailability"] = dict(hist)
        if hist.get("announced"):
            F.append(finding("info", "availability", f"{hist['announced']} monitored movie(s) with Minimum Availability "
                             "'Announced': they can grab cam/telesync releases before release",
                             "Set Minimum Availability to Released: Movie → Edit"))
    # release profiles: a required/ignored term that rejects a tier's own release names
    tiers = model.d.get("x265_tiers") or {}
    samples = [(k, f"Show.S01E01.1080p.WEB-DL.x265-{nm_}" if app == "sonarr" else
                f"Movie.2020.1080p.BluRay.x265-{nm_}") for k, t in tiers.items() for nm_ in t.get("names", [])[:3]]

    def term_hit(term, title):
        t = str(term or "")
        if len(t) > 2 and t.startswith("/") and t.endswith("/"):
            try:
                return re.search(t[1:-1], title, re.I) is not None
            except re.error:
                return False
        return t.lower() in title.lower()
    for rp in read("/releaseprofile", []):
        if rp.get("enabled") is False:
            continue
        ign = rp.get("ignored") or []
        req = rp.get("required") or []
        ign = ign if isinstance(ign, list) else [x for x in str(ign).split(",") if x]
        req = req if isinstance(req, list) else [x for x in str(req).split(",") if x]
        bad = sorted({k for k, t in samples if any(term_hit(x, t) for x in ign) or
                      (req and not any(term_hit(x, t) for x in req))})
        if bad:
            F.append(finding("warn", "release-profile", f"release profile '{rp.get('name') or rp.get('id')}' rejects "
                             f"tier release names: {', '.join(bad)}", "Remove those terms: Settings → Profiles → Release Profiles"))
    # hygiene
    rf = read("/rootfolder", [])
    unm = []
    for r in rf:
        if r.get("accessible") is False:
            F.append(finding("danger", "root-folder", f"root folder {r.get('path')} is not accessible (disk or mount "
                             "missing?)", "Check the array and the container's path mapping"))
        unm += [u.get("name") for u in r.get("unmappedFolders") or []]
    if "root folders" not in missed:
        S["unmapped"] = len(unm)
    floor = int(mm.get("minimumFreeSpaceWhenImporting") or 0) * 1048576 + ROOT_FREE_MARGIN_GB * 1e9
    for r in rf:
        free = r.get("freeSpace")
        if r.get("accessible") is not False and isinstance(free, (int, float)) and free < floor:
            F.append(finding("warn", "root-free", f"root folder {r.get('path')} has {free / 1e9:,.0f} GB free: below "
                             f"{floor / 1e9:,.0f} GB Radarr/Sonarr soon refuses imports (minimum free space when importing "
                             f"is {mb_words(mm.get('minimumFreeSpaceWhenImporting'))})",
                             "Free space on the array, or lower Minimum Free Space: Settings → Media Management"))
    if unm:
        F.append(finding("info", "unmapped-folders", f"{len(unm)} folder{'' if len(unm) == 1 else 's'} in the root "
                         "folders that no title owns: " + ", ".join(unm[:8]) + (" …" if len(unm) > 8 else ""),
                         "Import them with Library Import, or move them out (never deleted by this tool)", names=unm[:8]))
    for t in read("/tag/detail", []):
        if not any(v for k, v in t.items() if k.endswith("Ids")):
            F.append(finding("info", "unused-tag", f"tag '{t.get('label')}' is used by nothing",
                             "Delete it: Settings → Tags"))
    for t in read("/system/task", []):
        iv, last = t.get("interval") or 0, parse_utc(t.get("lastExecution"))
        if iv > 0 and last and now_ts - last > 3 * iv * 60 and iv < 7 * 1440:
            F.append(finding("warn", "stuck-task", f"task '{t.get('name')}' last ran {int((now_ts - last) / 3600)} h "
                             f"ago (every {iv} min): the scheduler may be stuck", "Restart the container"))
    # the arr's own backups: Sonarr v5 (and any major upgrade) migrates the database, with no way back but a backup
    bk = read_noted(cli, "/system/backup", None, missed, list)
    if isinstance(bk, list):
        times = [t for t in (parse_utc(b.get("time")) for b in bk) if t]
        if not times:
            F.append(finding("warn", "backup-age", "Radarr/Sonarr has no backups: a bad upgrade or database fault has no "
                             "way back", "Take one: System → Backup → Backup Now; then set Settings → General → Backups to "
                             "every 7 days"))
        elif now_ts - max(times) > BACKUP_MAX_DAYS * 86400:
            F.append(finding("warn", "backup-age", f"newest backup is {int((now_ts - max(times)) / 86400)} days old "
                             f"(over {BACKUP_MAX_DAYS}): take one before a major upgrade",
                             "Take one: System → Backup → Backup Now; check Settings → General → Backups"))
    # settings snapshot for sibling drift
    for src, keys in ((mm, ("recycleBinCleanupDays", "downloadPropersAndRepacks", "deleteEmptyFolders",
                            "copyUsingHardlinks", "rescanAfterRefresh", "episodeTitleRequired", "importExtraFiles",
                            "autoUnmonitorPreviouslyDownloadedMovies", "autoUnmonitorPreviouslyDownloadedEpisodes",
                            "skipFreeSpaceCheckWhenImporting", "minimumFreeSpaceWhenImporting", "enableMediaInfo")),
                      (dlc, ("enableCompletedDownloadHandling", "autoRedownloadFailed",
                             "autoRedownloadFailedFromInteractiveSearch")),
                      (read("/config/indexer", {}), ("rssSyncInterval", "minimumAge", "retention",
                                                                     "maximumSize", "availabilityDelay")),
                      (nm, ("renameEpisodes", "renameMovies", "replaceIllegalCharacters", "colonReplacementFormat",
                            "standardEpisodeFormat", "standardMovieFormat", "seriesFolderFormat", "seasonFolderFormat",
                            "movieFolderFormat")),
                      (il, ("listSyncLevel",))):
        for k in keys:
            if k in src:
                S[k] = src[k]
    if "recycleBin" in mm:                 # not read, or a version without it: no value, so no difference either
        S["recycleBin set"] = bool(rb)
    return F, S


def parse_utc(s):
    try:
        return datetime.datetime.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=datetime.timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def file_loss(cli, app, days=7, now_ts=None):
    """file deletes by reason over the last `days` and the last 24 h, and the titles of MissingFromDisk ones"""
    now_ts = now_ts or time.time()
    since = utc_from_ts(now_ts - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true"
    recs = history_since(cli, since, ["movieFileDeleted" if app == "radarr" else "episodeFileDeleted",
                                      "downloadIgnored"], inc)
    week, day, titles = collections.Counter(), collections.Counter(), collections.Counter()
    newest = ""
    for r in recs:
        et = r.get("eventType")
        reason = "Ignored" if et in ("downloadIgnored", HISTORY_TYPES[app]["downloadIgnored"]) else \
            str((r.get("data") or {}).get("reason") or "?")
        week[reason] += 1
        t = parse_utc(r.get("date"))
        if t and now_ts - t <= 86400:
            day[reason] += 1
        if reason == "MissingFromDisk":
            titles[((r.get("movie") or r.get("series") or {}).get("title")) or "?"] += 1
            newest = max(newest, str(r.get("date") or ""))
    # newest_missing: the time of the last one, so To fix can tell a new loss from the one a Hide was for
    return {"week": dict(week), "day": dict(day), "missing_titles": titles.most_common(10), "newest_missing": newest}


def prowlarr_client(model, disc):
    """(client, name) for Prowlarr, or (None, why). Static: config prowlarr {url, api_key_env}; otherwise the
    discovered config.xml. The key stays in memory."""
    pc = model.c.get("prowlarr") or {}
    if pc.get("url"):
        key = os.environ.get(pc.get("api_key_env") or "")
        if not key:
            return None, f"prowlarr.api_key_env ({pc.get('api_key_env')}) is not set"
        return Client(pc["url"].rstrip("/") + "/api/v1", key, "prowlarr", "prowlarr", True,
                      retry_waits=PROBE_WAITS, timeout=30), "prowlarr"
    # a live Prowlarr before an archived copy of one (_archived_folder), which is used only when it is all there is
    for n, (base, key) in sorted(disc.items(), key=lambda kv: (_archived_folder(kv[0]), kv[0])):
        if "prowlarr" in n.lower():
            return Client(re.sub(r"/api/v3$", "/api/v1", base), key, "prowlarr", n, True,
                          retry_waits=PROBE_WAITS, timeout=30), n
    return None, "no Prowlarr found (set prowlarr.url and prowlarr.api_key_env for a static setup)"


def _port_of(url):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.port, (u.path or "").replace("/api/v3", "").strip("/"))
    except ValueError:
        return (None, "")


def _host_of(url):
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _prowlarr_app_for(app, base, app_rows):
    """the Prowlarr app pointing at this arr: same host, port and path; else the same port and path; else the same
    port. Only apps of the arr's kind count. Two candidates at the first level that finds any -> "ambiguous"."""
    port, host = _port_of(base), _host_of(base)
    rows = [r for r in app_rows if str(r.get("impl") or "").lower() in ("", app)]
    for same in (lambda r: r["port"] == port and r.get("host") == host, lambda r: r["port"] == port,
                 lambda r: bool(port[0]) and r["port"][0] == port[0]):
        c = [r for r in rows if same(r)]
        if len(c) == 1:
            return c[0]
        if c:
            return "ambiguous"
    return None


def prowlarr_app_is(app_row, base):
    """is this Prowlarr app, by its own address, the arr at base: the same host, port and path? What a write needs;
    _prowlarr_app_for also takes the only app on the same port, which can be another machine's"""
    return isinstance(app_row, dict) and bool(_host_of(base)) and app_row.get("host") == _host_of(base) and \
        app_row.get("port") == _port_of(base)


def prowlarr_app_at(app_row):
    """where Prowlarr says that app is: host, port and path, as words"""
    port, path = app_row.get("port") or (None, "")
    return (app_row.get("host") or "no address") + (f":{port}" if port else "") + (f"/{path}" if path else "")


def prowlarr_app_rows(apps, tags):
    """Prowlarr's apps as this tool may keep them: never an application's other fields (they carry the arr's API key).
    reject: its own Sync Reject Blocklisted Torrent Hashes, None on a Prowlarr without it"""
    out = []
    for a in apps or []:
        if not isinstance(a, dict):
            continue
        fl = {f.get("name"): f.get("value") for f in a.get("fields") or [] if isinstance(f, dict) and
              f.get("name") in ("baseUrl", "syncCategories", "animeSyncCategories", PROWLARR_APP_REJECT_FIELD)}
        on = fl.get(PROWLARR_APP_REJECT_FIELD)
        out.append({"id": a.get("id"), "name": a.get("name"), "impl": a.get("implementation"),
                    "syncLevel": a.get("syncLevel"), "tags": [tags.get(t, t) for t in a.get("tags") or []],
                    "tag_ids": list(a.get("tags") or []), "port": _port_of(fl.get("baseUrl") or ""),
                    "host": _host_of(fl.get("baseUrl") or ""), "reject": on if isinstance(on, bool) else None,
                    "cats": set(fl.get("syncCategories") or []) | set(fl.get("animeSyncCategories") or [])})
    return out


PROWLARR_REJECT_ON = "Nothing to do: it is on in Prowlarr, which turns it on here at its next sync."


def prowlarr_reject_refs(insts, sync):
    """the "Reject Blocklisted Torrent Hashes is off" finding of each library Prowlarr keeps in step gets what Prowlarr's
    own switch says: ref app (its id there) while that is off, so the page offers the one that lasts; or ref app_on:
    Prowlarr has it on, and its next sync turns it on here"""
    by = {r["arr"]: r for r in sync or [] if isinstance(r, dict)}
    for n, r in insts.items():
        a, far = (by.get(n) or {}).get("reject"), (by.get(n) or {}).get("elsewhere")
        for f in r.get("findings") or [] if far else ():
            if f.get("check") == "indexer-blocklist" and (f.get("ref") or {}).get("prowlarr"):
                f["fix"] += (f". There is no button for that here: Prowlarr has this library at {far[0]}, Optimizearr at "
                             f"{far[1]}, so it may be another one")
        for f in r.get("findings") or [] if isinstance(a, dict) else ():
            if f.get("check") != "indexer-blocklist" or not (f.get("ref") or {}).get("prowlarr"):
                continue
            if a["on"]:
                f["ref"]["app_on"] = True
                f["fix"] = PROWLARR_REJECT_ON + (" For an indexer that isn't from Prowlarr: Settings → Indexers → edit "
                                                 "(Show Advanced)" if f["ref"]["prowlarr"] == "some" else "")
            else:
                f["ref"]["app"] = a["id"]


def prowlarr_nodef(health):
    """the indexer names Prowlarr's IndexerNoDefinitionCheck lists (its definition is gone)"""
    nodef = set()
    for h in health or []:
        if isinstance(h, dict) and h.get("source") == "IndexerNoDefinitionCheck":
            m = re.search(r":\s*(.+?)\.\s", str(h.get("message") or "") + " ")
            nodef |= {x.strip() for x in (m.group(1) if m else "").split(",") if x.strip()}
    return nodef


def prowlarr_health_fault(h, indexers):
    """a Prowlarr health error that counts as a fault: not an IndexerNoDefinitionCheck whose indexers are all turned
    off (nothing searches them, so the page shows it as a note), the same rule the page's Status and Apps use"""
    if not isinstance(h, dict) or h.get("type") != "error":
        return False
    if h.get("source") == "IndexerNoDefinitionCheck":
        names = prowlarr_nodef([h])
        on = {str(x.get("name")): x.get("enable") for x in indexers or [] if isinstance(x, dict)}
        if names and all(on.get(n) is False for n in names):
            return False
    return True


def prowlarr_report(pcli, arrs, failing_hours=6, now_ts=None):
    """-> (findings, summary). arrs: {name: (client, app, base_url)}. Never keeps an application's fields (they
    carry the arr's API key): only names, tags, sync level and the host:port each app points at."""
    now_ts = now_ts or time.time()
    F = []
    health = pcli.get("/health") or []
    ixs = pcli.get("/indexer") or []
    apps = pcli.get("/applications") or []
    tags = {t["id"]: t["label"] for t in pcli.get("/tag") or []}
    status = pcli.get("/indexerstatus") or []
    nodef = prowlarr_nodef(health)
    for ix in ixs:
        if ix.get("name") in nodef:
            F.append(finding("warn" if ix.get("enable") else "info", "prowlarr-definition",
                             f"{ix['name']} has no definition{' and is enabled' if ix.get('enable') else ' (disabled)'}",
                             "Delete it: Prowlarr → Indexers (without its definition Prowlarr can't open, edit or "
                             "disable it)",
                             ref={"indexer": ix["id"], "enable": bool(ix.get("enable"))}
                             if _plain_int(ix.get("id")) else None))
    app_rows = prowlarr_app_rows(apps, tags)
    for a in app_rows:
        if a.get("syncLevel") not in ("fullSync",):
            F.append(finding("info", "prowlarr-sync", f"app {a.get('name')} sync level is {a.get('syncLevel')}: "
                             "indexer changes in Prowlarr don't reach it", "Set its Sync Level to Full Sync: Prowlarr → Settings → Apps"))
    app_tags = {t for a in app_rows for t in a["tag_ids"]}

    def ix_cats(ix):
        out_ = set()
        for c in (ix.get("capabilities") or {}).get("categories") or []:
            out_.add(c.get("id"))
            out_ |= {x.get("id") for x in c.get("subCategories") or []}
        return out_

    def handled(a, ix):
        """Prowlarr's sync rule: tags match (or the app has none), and the indexer serves one of the app's
        sync categories (a TV-only indexer never reaches Radarr)"""
        if not (not a["tag_ids"] or bool(set(a["tag_ids"]) & set(ix.get("tags") or []))):
            return False
        ic = ix_cats(ix)
        return not (a["cats"] and ic) or bool(a["cats"] & ic)
    for ix in ixs:
        routing = set(ix.get("tags") or []) & app_tags
        loose = [a["name"] for a in app_rows if not a["tag_ids"]]
        if routing and loose and ix.get("enable"):
            F.append(finding("warn", "prowlarr-tags", f"{ix['name']} is tagged {', '.join(tags.get(t, str(t)) for t in routing)}"
                             f" for some apps, but also syncs to every untagged app: {', '.join(loose)}",
                             "Tag the apps (tag the indexers they should keep first): Prowlarr → Settings → Apps",
                             names=loose))
    for s in status:
        first = parse_utc(s.get("initialFailure")) or parse_utc(s.get("mostRecentFailure"))
        till = parse_utc(s.get("disabledTill"))
        if first and till and till > now_ts and now_ts - first > failing_hours * 3600:
            hit = next((ix for ix in ixs if ix.get("id") == s.get("indexerId")), None)
            if hit and not hit.get("enable"):
                continue                     # turned off already: nothing searches it, nothing to do
            nm_ = hit["name"] if hit else s.get("indexerId")
            F.append(finding("warn", "prowlarr-failing", f"{nm_} has been failing for "
                             f"{int((now_ts - first) / 3600)} h", "Test it, or disable it: Prowlarr → Indexers",
                             ref={"indexer": s["indexerId"], "enable": bool(hit.get("enable"))}
                             if hit and _plain_int(s.get("indexerId")) else None))
    # what each arr should have from Prowlarr against what it has (sync: the same, as rows for the Indexers page)
    sync = []
    p_prio = {ix.get("name"): ix.get("priority") for ix in ixs if _plain_int(ix.get("priority"))}
    for n, (cli, app, base) in arrs.items():
        a = _prowlarr_app_for(app, base, app_rows)
        row = {"arr": n, "app": app, "prowlarr_app": None, "state": "ok", "missing": [], "extra": [], "local": [],
               "priority": []}
        sync.append(row)
        if prowlarr_app_is(a, base) and a["reject"] is not None and _plain_int(a["id"]) and a["syncLevel"] == "fullSync" and \
                a["impl"] in ("Radarr", "Sonarr"):
            row["reject"] = {"id": a["id"], "on": a["reject"]}
        elif isinstance(a, dict) and a["reject"] is False and a["syncLevel"] == "fullSync" and a["impl"] in ("Radarr", "Sonarr"):
            row["elsewhere"] = [prowlarr_app_at(a), prowlarr_app_at({"host": _host_of(base), "port": _port_of(base)})]
        try:
            have = cli.get("/indexer") or []
        except Exception as e:
            row.update(state="not read", note=redact(str(e))[:100])
            continue
        if not isinstance(have, list):
            row.update(state="not read", note="its /indexer answer is not a list")
            continue
        row["local"] = sorted(str(x.get("name")) for x in have
                              if isinstance(x, dict) and not str(x.get("name", "")).endswith(" (Prowlarr)"))[:50]
        row["priority"] = [
            {"name": nm, "prowlarr": p_prio[nm], "arr": x.get("priority")}
            for x in have if isinstance(x, dict) and str(x.get("name", "")).endswith(" (Prowlarr)")
            for nm in [str(x["name"])[:-len(" (Prowlarr)")]]
            if _plain_int(x.get("priority")) and nm in p_prio and p_prio[nm] != x.get("priority")][:50]
        if a == "ambiguous":        # radarr:7878 and radarr-4k:7878: the first one found must not be taken for both
            row["state"] = "ambiguous"
            F.append(finding("info", "prowlarr-app", f"{n}: more than one Prowlarr app could be this one (same port); "
                             "its indexers are not compared", "Point the config's url at the same host name Prowlarr "
                             "uses"))
            continue
        from_p = {x["name"][:-len(" (Prowlarr)")] for x in have if str(x.get("name", "")).endswith(" (Prowlarr)")}
        other = [x["name"] for x in have if not str(x.get("name", "")).endswith(" (Prowlarr)")]
        if other:
            F.append(finding("info", "prowlarr-local", f"{n}: indexer{'' if len(other) == 1 else 's'} not from "
                             f"Prowlarr: {', '.join(other)}", "Leave them if that is intended; Prowlarr can't manage them",
                             names=other))
        if not a:
            row["state"] = "no app"
            if from_p:
                F.append(finding("info", "prowlarr-app", f"{n} has Prowlarr indexers but no Prowlarr app points at it",
                                 "Add an app for it: Prowlarr → Settings → Apps"))
            continue
        want = {ix["name"] for ix in ixs if ix.get("enable") and handled(a, ix)}
        may = {ix["name"] for ix in ixs if handled(a, ix)}           # a disabled one can linger: not "extra"
        missing, extra = sorted(want - from_p), sorted(from_p - may)
        row.update(prowlarr_app=a.get("name"), missing=missing[:50], extra=extra[:50], synced=len(from_p & may),
                   state="drift" if missing or extra else "ok")
        if missing:
            F.append(finding("warn", "prowlarr-missing", f"{n} lacks {', '.join(missing)} that Prowlarr should sync",
                             "Run Sync App Indexers: Prowlarr → Settings → Apps", names=missing))
        if extra:
            F.append(finding("warn", "prowlarr-extra", f"{n} has {', '.join(extra)} that Prowlarr no longer syncs "
                             "to it", "Run Sync App Indexers: Prowlarr → Settings → Apps", names=extra))
    summary = {"health": [health_row(h) for h in health],
               "indexers": [{"name": ix.get("name"), "enable": ix.get("enable"),
                             "tags": [tags.get(t, t) for t in ix.get("tags") or []]} for ix in ixs],
               "apps": [{k: r[k] for k in ("name", "impl", "syncLevel", "tags")} for r in app_rows],
               "sync": sync,
               "ui": link_base(re.sub(r"/api/v\d+$", "", getattr(pcli, "base", "") or ""))}   # the page's Open links
    return F, summary


def sibling_drift(insts, baseline=None, model=None):
    """settings that differ between instances of the same kind: [{app, role, key, majority, split, outliers{inst:
    value}}]. A kind is the app, 4K or not (the Apps page's settings matrix compares the same way: a 4K library only
    with other 4K ones). The majority (or the config's fleet.baseline[app][key]) is the reference; split: no value
    has a majority, so every library's value is listed and none is the odd one out. model: the config's own 4K rule
    (is_4k: "uhd", the uhd pack, the 4K-only profiles), not the name alone"""
    rows = []
    by_app = collections.defaultdict(dict)
    for n, r in insts.items():
        if r.get("settings"):
            by_app[(r["app"], f"{r['app']} 4K" if is_4k(n, model) else str(r["app"]))][n] = r["settings"]
    for (app, role), ss in sorted(by_app.items()):
        if len(ss) < 2:
            continue
        for k in sorted({k for s in ss.values() for k in s}):
            if k in ("minimumAvailability", "unmapped"):
                continue
            vals = {n: s.get(k) for n, s in ss.items() if k in s}
            if len(vals) < 2:
                continue
            ref_set = ((baseline or {}).get(app) or {})
            tie = False
            if k in ref_set:
                ref = ref_set[k]
            else:
                c = collections.Counter(json.dumps(v, sort_keys=True) for v in vals.values())
                top = c.most_common()
                tie = len(top) > 1 and top[0][1] == top[1][1]   # no majority to compare with (a null one still is)
                ref = None if tie else json.loads(top[0][0])
            out = dict(vals) if tie else {n: v for n, v in vals.items() if v != ref}
            if out:
                rows.append({"app": app, "role": role, "key": k, "majority": ref, "split": tie, "outliers": out})
    return rows


FLEET_AT_ONCE = 4                     # reads the Apps check sends ahead at once, over all apps (1.2.9)
FLEET_AT_ONCE_EACH = 2                # and to one app (1.3.0): it has its own work to do
# what it asks every library, whatever the answers: sent ahead, each once
FLEET_READS = ("/health", "/config/mediamanagement", "/rootfolder", "/remotepathmapping", "/customformat",
               "/config/downloadclient", "/config/importlist", "/importlist", "/indexer", "/qualityprofile", "/config/naming",
               "/downloadclient", "/delayprofile", "/releaseprofile", "/tag/detail", "/system/task", "/system/backup",
               "/config/indexer", "/tag", "/qualitydefinition")


def cmd_fleet(model, args):
    """doctor --fleet: read every Radarr/Sonarr (protected and unlisted ones too), Lidarr and Prowlarr. Report to
    fleet.json; exit 1 when a danger finding, a health error or a file-loss alarm is new since the last run."""
    banner(model, "fleet")
    fs = fleet_settings(model)
    skip = set(fs.get("skip") or [])
    clients = {n: (_ReadOnce(v[0]), *v[1:]) for n, v in connect(model, args.only).items() if n not in skip}
    pool = ReadAhead(FLEET_AT_ONCE, FLEET_AT_ONCE_EACH)
    for _n, (cli, app, _ver) in sorted(clients.items()):
        cli.ahead(pool, *FLEET_READS, "/movie" if app == "radarr" else "/series")
    disc = discover(model)
    now_ts = time.time()
    out = {"at": now().isoformat(timespec="seconds"), "instances": {}, "drift": [], "prowlarr": None,
           # fleet reads Read-only libraries too: one that didn't answer is listed with the rest, with its cause
           "unreachable": list(getattr(model, "unreachable", [])) + [
               n for n in getattr(model, "unreachable_ro", None) or [] if n not in skip],
           # why each one wasn't reached: a refused key (401) is not a library that is down (redacted, short)
           "connect_errors": {str(n): redact(str(e))[:300]
                              for n, e in (getattr(model, "connect_errors", None) or {}).items()},
           # the address each of those was tried at (as "ui" for the ones that answered): Apps' "Open <name>'s
           # logs" for one that answered with an error, where the config has no url (an Unraid connection)
           "unreachable_ui": {str(n): link_base(u) for n, u in (getattr(model, "connect_urls", None) or {}).items()
                              if n in (getattr(model, "connect_errors", None) or {})
                              and str(u).startswith(("http://", "https://"))}}
    arr_bases = {}
    titles = {}
    prev_rep, missed = last_report(model, "fleet.json"), collections.defaultdict(dict)
    for n, (cli, app, ver) in sorted(clients.items()):
        r = {"app": app, "version": ver, "protected": model.protected(n), "health": [], "findings": []}
        if is_holyarrs(getattr(cli, "status_ident", None)):
            r["findings"].append(finding("warn", "holyarrs", HOLYARRS_MSG))
        try:
            r["health"] = [health_row(h) for h in cli.get("/health") or []]
        except Exception as e:
            r["findings"].append(finding("danger", "health", f"cannot read /health: {str(e)[:120]}"))
        try:
            f, s = lint_instance(model, n, app, cli, now_ts, missed[n])
            r["findings"] += f
            r["settings"] = s
        except Exception as e:
            r["findings"].append(finding("warn", "lint", f"settings not checked: {str(e)[:120]}"))
            missed[n].update(LINT_READS.values())
        r["ui"] = link_base(re.sub(r"/api/v\d+$", "", getattr(cli, "base", "") or ""))
        # which download clients the arr itself uses (kinds only: no address, no login), for the setup wizard
        r["dl_kinds"] = sorted({k for dc in _safe_get(cli, "/downloadclient", []) or [] if isinstance(dc, dict)
                                and dc.get("enable") is not False
                                for k, impl in ARR_DL_IMPL.items() if dc.get("implementation") == impl})
        try:
            read = _safe_get(cli, "/movie" if app == "radarr" else "/series")
            cutoff_titles(r["findings"], read)
            propers_titles(r["findings"], read)
            items = read or []
            r["matrix"] = matrix_row(app, cli, items, r.get("settings") or {})
            titles[n] = (app, items)
        except Exception as e:
            r["findings"].append(finding("info", "matrix", f"settings matrix not read: {str(e)[:100]}"))
        try:
            r["profiles"] = profiles_view(app, cli)        # the page's Profiles view
        except Exception as e:
            r["findings"].append(finding("info", "profiles", f"profiles not read: {str(e)[:100]}"))
        try:
            r["file_loss"] = fl = file_loss(cli, app, 7, now_ts)
            k = fl["day"].get("MissingFromDisk", 0)
            if k >= fs["file_loss_alarm"]:
                r["findings"].append(finding("danger", "file-loss", f"{k} file(s) deleted as MissingFromDisk in 24 h "
                                             f"(a disk or mount gone?): {', '.join(t for t, _ in fl['missing_titles'][:5])}",
                                             "Check the array and the root folders before anything rescans"))
            elif fl["week"].get("MissingFromDisk"):
                r["findings"].append(finding("info", "file-loss", f"{fl['week']['MissingFromDisk']} MissingFromDisk "
                                             f"delete(s) in 7 days: {', '.join(t for t, _ in fl['missing_titles'][:5])}",
                                             "Check those titles' files are where Radarr/Sonarr expects them: Activity → "
                                             "History"))
        except Exception:                    # noqa: BLE001  a report: never stops the fleet check
            missed[n]["file deletes in its history"] = ("file-loss:danger",)
        r["findings"].sort(key=lambda x: SEV_ORDER.get(x["sev"], 3))
        out["instances"][n] = r
        arr_bases[n] = (cli, app, getattr(cli, "base", ""))
    # recycle bins shared between instances
    rb = collections.defaultdict(list)
    for n, (cli, app, ver) in clients.items():
        mm = read_noted(cli, "/config/mediamanagement", {}, missed[n])
        p = (mm.get("recycleBin") or "").rstrip("/")
        if p:
            rb[p].append(n)
        if not mm:                          # a bin not read may be the one another library shares
            for x, v in (prev_rep.get("instances") or {}).items():
                if any(f.get("check") == "recycle-shared" for f in v.get("findings") or []):
                    missed[x]["shared recycle bins"] = ("recycle-shared",)
    for p, ns in rb.items():
        if len(ns) > 1:
            for n in ns:
                out["instances"][n]["findings"].append(finding("warn", "recycle-shared", f"recycle bin {p} is shared "
                                                               f"with {', '.join(x for x in ns if x != n)}",
                                                               "Give each app its own folder: Settings → Media "
                                                               "Management → Recycling Bin"))
    # Lidarr, Readarr, Whisparr: read-only (health, version, naming and media-management settings)
    out["instances"].update(other_arrs(model, disc, args.only, skip, missed=missed))
    out["instances"].update(other_arrs_not_found(prev_rep, out["instances"], args.only, skip, out["at"], missed))
    keep_unread(out["instances"], prev_rep, missed)
    out["drift"] = sibling_drift(out["instances"], fs.get("baseline"), model)
    out["coverage"] = []
    for a, b in sorted(fleet_pairs(model, set(titles)).items()):
        if titles[a][0] == titles[b][0]:
            out["coverage"].append(dict(coverage(titles[a][0], titles[a][1], titles[b][1]), uhd=a, hd=b,
                                        app=titles[a][0]))
    if block_confs(model, "qbit"):
        snap = qbit_snapshot(model, clients)
        qr = {"version": snap.get("version"), "connection_status": snap.get("connection_status"), "findings": []}
        if snap["ok"]:
            qids = [i for i in qbit_ids(model) if i in snap["clients"]]
            for cid in qids:          # each qBittorrent against the arr download clients that point at it
                cl = snap["clients"][cid]
                dcs = {k: v for k, v in snap["arr_clients"].items() if v.get("kind", "qbit") == "qbit" and
                       (not snap.get("many_qbit") or v.get("server") == cid)}
                try:
                    # the speeds and connection state are the snapshot's (the first server's): said once
                    qf = qbit_lint(cl.preferences(), cl.get("torrents/categories") or {},
                                   snap if cid == qids[0] else {}, dcs)
                except QbitError as e:
                    qr["error"] = str(e)[:150]
                    break
                if snap.get("many_qbit"):     # qf, not fs: fs is the fleet settings Prowlarr's check reads below
                    qf = [dict(f, msg=f"{snap_label(snap, cid)}: {f['msg']}") for f in qf]
                qr["findings"] += qf
        else:
            qr["error"] = snap["why"]
        out["qbit"] = qr
    if any(model.c.get(k) is not None for k in TORRENT_CLIENT_KINDS + ("sab", "nzbget")):
        try:
            out["download_clients"] = download_clients_status(model, clients)
        except Exception as e:                       # noqa: BLE001  a report: never stops the fleet check
            out["download_clients"] = [{"client": "download clients", "ok": False, "why": redact(str(e))[:150]}]
    pcli, pname = prowlarr_client(model, disc)
    if pcli is None:
        out["prowlarr"] = {"error": pname}
    else:
        try:
            pf, summ = prowlarr_report(pcli, arr_bases, fs["failing_hours"], now_ts)
            prowlarr_reject_refs(out["instances"], summ.get("sync"))
            out["prowlarr"] = dict(summ, name=pname, findings=sorted(pf, key=lambda x: SEV_ORDER.get(x["sev"], 3)))
        except Exception as e:
            out["prowlarr"] = {"name": pname, "error": f"not read: {str(e)[:150]}"}
    prowlarr_missing_since(out["prowlarr"], read_json_quiet(state_path(model, "fleet.json")), out["at"])
    bc = cloudflare_conf(model)
    if bc:
        try:
            s = cloudflare_summary(cloudflare_stats(bc["url"], bc["timeout"]))
            out["cloudflare"] = dict(s, url=without_url_logins(bc["url"]), findings=sorted(cloudflare_findings(s),
                                                                    key=lambda x: SEV_ORDER.get(x["sev"], 3)))
        except Exception as e:
            out["cloudflare"] = {"url": without_url_logins(bc["url"]), "error": f"not read: {str(e)[:150]}", "findings": []}
    # Point Prowlarr's proxy here…: only while this container runs the cache (cloudflare.proxy) and it answered just now
    if bc and (model.c.get("cloudflare") or {}).get("proxy") and isinstance(out.get("cloudflare"), dict) and \
            not out["cloudflare"].get("error") and pcli is not None and isinstance(out["prowlarr"], dict) and \
            not out["prowlarr"].get("error"):
        try:
            out["prowlarr"]["findings"] = out["prowlarr"]["findings"] + prowlarr_proxy_findings(pcli, model)
        except Exception as e:                       # noqa: BLE001  a report: never stops the fleet check
            out["prowlarr"]["findings"].append(finding("info", "prowlarr-proxy", "Prowlarr's indexer proxies: not "
                                                       f"read ({redact(str(e))[:100]})"))
    if pcli is not None and isinstance(out["prowlarr"], dict) and not out["prowlarr"].get("error"):
        ist = indexer_settings(model)
        cf = out.get("cloudflare") if isinstance(out.get("cloudflare"), dict) and \
            not out["cloudflare"].get("error") else None
        ih = indexer_health(pcli, ist["indexer_window_days"], ist["slow_indexer_ms"], ist["failing_indexer_share"],
                            cf, now_ts)
        out["prowlarr"]["indexer_health"] = ih
        if ih.get("error"):
            out["prowlarr"]["findings"].append(finding("info", "indexer-health", f"indexer health: {ih['error']}"))
        else:
            out["prowlarr"]["findings"] = sorted(out["prowlarr"]["findings"] + indexer_health_findings(ih),
                                                 key=lambda x: SEV_ORDER.get(x["sev"], 3))
    # print
    cnt = collections.Counter()
    for n, r in out["instances"].items():
        errs = [h for h in r["health"] if h.get("type") == "error"]
        warns = [h for h in r["health"] if h.get("type") == "warning" and h.get("source") != "UpdateCheck"]
        print(f"\n===== {n} ({r['app']} {r.get('version') or '?'}){' protected' if r.get('protected') else ''}: "
              f"health {len(errs)} error(s), {len(warns)} warning(s)")
        for h in errs + warns:
            print(f"  health {h.get('type'):7} {h.get('source')}: {str(h.get('message') or '')[:140]}")
        for f in r["findings"]:
            cnt[f["sev"]] += 1
            print(f"  {f['sev'].upper():6} [{f['check']}] {f['msg'][:200]}")
        cnt["health_error"] += len(errs)
    if out["drift"]:
        print("\n===== settings that differ between siblings")
        for d in out["drift"]:
            print(f"  {d.get('role') or d['app']} {d['key']}: "
                  + ("no majority" if d.get("split") else f"most have {json.dumps(d['majority'])[:60]}")
                  + "; "
                  + "; ".join(f"{n}={json.dumps(v)[:50]}" for n, v in d["outliers"].items()))
    pr = out["prowlarr"] or {}
    print(f"\n===== Prowlarr ({pr.get('name') or '-'})" + (f": {pr['error']}" if pr.get("error") else ""))
    for h in pr.get("health") or []:
        if h.get("type") == "error":
            fault = prowlarr_health_fault(h, pr.get("indexers"))
            cnt["health_error"] += fault
            print(f"  health {'error' if fault else 'note '}   {h.get('source')}: {str(h.get('message') or '')[:140]}"
                  + ("" if fault else " (every indexer it names is turned off)"))
    for f in pr.get("findings") or []:
        cnt[f["sev"]] += 1
        print(f"  {f['sev'].upper():6} [{f['check']}] {f['msg'][:200]}")
    br = out.get("cloudflare")
    if br:
        hr = "" if br.get("error") else (f": cookie hit rate {br['hit_rate'] * 100:.1f}%" if br.get("hit_rate")
                                          is not None else ": no solves yet")
        print(f"\n===== Cloudflare cache {br.get('version') or ''}" + (f": {br['error']}" if br.get("error") else hr))
        for f in br["findings"]:
            cnt[f["sev"]] += 1
            print(f"  {f['sev'].upper():6} [{f['check']}] {f['msg'][:200]}")
    qr = out.get("qbit")
    if qr:
        print(f"\n===== qBittorrent {qr.get('version') or ''}" + (f": {qr['error']}" if qr.get("error") else
                                                                  f" ({qr.get('connection_status')})"))
        for f in qr["findings"]:
            cnt[f["sev"]] += 1
            print(f"  {f['sev'].upper():6} [{f['check']}] {f['msg'][:200]}")
    # what is new since the last run: the alert fires once per problem
    seen_p = state_path(model, "fleet-seen.json")
    try:
        with open(seen_p) as fh:
            seen = set(json.load(fh))
    except (OSError, ValueError, TypeError):
        seen = set()
    keys = set()
    for n, r in out["instances"].items():
        keys |= {f"{n}|{f['check']}|{f['msg'][:80]}" for f in r["findings"] if f["sev"] == "danger"}
        keys |= {f"{n}|health|{h.get('source')}" for h in r["health"] if h.get("type") == "error"}
    keys |= {f"prowlarr|{f['check']}|{f['msg'][:80]}" for f in pr.get("findings") or [] if f["sev"] == "danger"}
    keys |= {f"prowlarr|health|{h.get('source')}" for h in pr.get("health") or []
             if prowlarr_health_fault(h, pr.get("indexers"))}
    keys |= {f"qbit|{f['check']}|{f['msg'][:80]}" for f in (out.get("qbit") or {}).get("findings") or []
             if f["sev"] == "danger"}
    # 1.1.3 (U7-02): a library still not read on a second look is a problem of its own; one that failed for the first
    # time may only be restarting, so the service looks again a few minutes later (LOOK AGAIN)
    down, first = fleet_down(model, out, read_json_quiet(state_path(model, "fleet.json")))
    keys |= {f"{n}|unreachable|" for n in down}
    # what a library that wasn't read had alerted on isn't gone: it is not new when the library answers again
    keys |= {k for k in seen if isinstance(k, str) and "|unreachable|" not in k
             and k.split("|", 1)[0] in out["unreachable"]}
    # 1.2.10 (S10-3): nor is what a read that failed this time had alerted on, here or in Prowlarr or qBittorrent
    held = {k for k in seen - keys if isinstance(k, str) and seen_unread(k, out, missed, pcli is not None)}
    keys |= held
    new = sorted(keys - seen, key=lambda k: ("|unreachable|" not in k, k))
    out["new"] = new
    if getattr(args, "only", None):   # keep what the libraries this run didn't read had already alerted on
        covered = set(clients) | set(out["instances"]) | {"prowlarr", "qbit"}
        keys |= {k for k in seen if isinstance(k, str) and k.split("|", 1)[0] not in covered}
    write_json_atomic(seen_p, sorted(keys))
    write_json_atomic(state_path(model, "fleet.json"), out)
    for n in down:
        print(f"NOT ANSWERING: {n} | {lib_app_name(model, n) or ''} | {out['unreachable_since'][n]} | "
              + connect_error_words(out["connect_errors"].get(n), lib_app_name(model, n)))
    if first:
        print("LOOK AGAIN: " + ", ".join(first))
    if held:                               # the service keeps the open problem open (fleet_after)
        print("NOT CHECKED: " + ", ".join(sorted({k.split("|", 1)[0] for k in held})))
    print(f"\nFLEET: {cnt['danger']} danger, {cnt['warn']} warning(s), {cnt['health_error']} health error(s) on "
          f"{len(out['instances'])} instance(s), {len(new)} new" + (f": {new[0].split('|', 1)[0]} "
                                                                   f"{new[0].split('|')[1]}" if new else "")
          + (f"; {len(out['unreachable_since'])} not reachable" if out["unreachable_since"] else ""))
    return 1 if new else 0


def seen_unread(key, out, missed, has_prowlarr):
    """whether what an alert was for (fleet-seen.json's "where|check|words") sits behind a read that failed this run"""
    n, check = (key.split("|", 2) + [""])[:2]
    if n in ("prowlarr", "qbit"):
        rep = out.get(n)
        return isinstance(rep, dict) and bool(rep.get("error")) and (n == "qbit" or has_prowlarr)
    if check == "health":
        return any(f["check"] in ("health", "unreachable") for f in (out["instances"].get(n) or {}).get("findings") or [])
    return bool({check, f"{check}:danger"} & {c for v in (missed.get(n) or {}).values() for c in v})


DOWN_AGAIN_AFTER = 120                 # seconds a library must stay unread before the Apps check alerts on it


PROWLARR_MISSING_DAY = 86400           # an indexer missing this long has outlasted Prowlarr's own syncs (every 6 h)


def prowlarr_missing_since(pr, prev, at):
    """1.1.3 (APPS-3): since when each library has lacked each indexer Prowlarr should sync: "missing_since"
    ({library: {indexer: time}}) in pr, carried over from the last report (one from an older version: its own time).
    After a day the finding says so and where to look, as one more sync won't add it."""
    if not isinstance(pr, dict):
        return
    old = prev.get("prowlarr") if isinstance(prev, dict) and isinstance(prev.get("prowlarr"), dict) else {}
    was = old.get("missing_since")
    if not isinstance(was, dict):
        was = {str(r.get("arr")): {str(x): prev.get("at") for x in r["missing"]} for r in old.get("sync") or []
               if isinstance(r, dict) and isinstance(r.get("missing"), list)}
    since = {str(n): v for n, v in was.items() if isinstance(v, dict)}    # one not compared this time keeps its times
    off = {a.get("name") for a in pr.get("apps") or [] if str(a.get("syncLevel") or "").lower() == "disabled"}
    for r in pr.get("sync") or []:
        if r["state"] not in ("ok", "drift"):
            continue
        had = since.pop(r["arr"], {})
        if r["missing"]:
            since[r["arr"]] = {x: str(had.get(x) or at)[:40] for x in r["missing"]}
        old_ = [x for x in r["missing"] if (_local_iso_ts(at) or 0) - (_local_iso_ts(since[r["arr"]][x]) or 1e12)
                >= PROWLARR_MISSING_DAY]
        f = next((f for f in pr.get("findings") or [] if f["check"] == "prowlarr-missing" and
                  f["msg"].startswith(f"{r['arr']} lacks ")), None)
        if f is None or not old_ or r.get("prowlarr_app") in off:
            continue
        first = min(since[r["arr"]][x] for x in old_)
        f["msg"] += (f". {', '.join(old_) + ' missing' if len(old_) < len(r['missing']) else 'Missing'} since "
                     f"{first[:10]}: Prowlarr's own syncs haven't added {'it' if len(old_) == 1 else 'them'}")
        f["fix"] = (f"Look in Prowlarr's log (System → Log Files) for {', '.join(old_)} and {r['prowlarr_app']}: it "
                    "should say why it wasn't added. Then compare that app's Sync Categories with your other "
                    f"{str(r['app']).capitalize()} apps': Prowlarr → Settings → Apps (Show Advanced)")
        f["ref"] = dict(f.get("ref") or {}, stays=True)
    if since:
        pr["missing_since"] = since


def fleet_down(model, out, prev):
    """1.1.3 (U7-02): the libraries this run tried and couldn't read, split by whether an earlier run already
    couldn't, at least DOWN_AGAIN_AFTER ago: (down, first), each [name]. out gets "unreachable_since" ({name: when it
    was first not read}), carried over from the last report while a library stays down. One with no key saved, or
    whose appdata folder is gone, is a setting to finish or an old copy to remove: never "not answering"."""
    prev = prev if isinstance(prev, dict) else {}
    since = prev.get("unreachable_since") if isinstance(prev.get("unreachable_since"), dict) else {}
    was = {str(n) for n in prev.get("unreachable") or [] if isinstance(n, str)}
    errs, at = out.get("connect_errors") or {}, out["at"]
    out["unreachable_since"], down, first = {}, [], []
    for n in out["unreachable"]:
        e = str(errs.get(n) or "")
        if not e or e == APPDATA_GONE_WORDS or _CONN_UNSET_RX.search(e):
            continue
        t = str(since.get(n) or (prev.get("at") if n in was else "") or at)[:40]
        out["unreachable_since"][n] = t
        a, b = _local_iso_ts(t), _local_iso_ts(at)
        (down if a and b and b - a >= DOWN_AGAIN_AFTER else first).append(n)
    return down, first


# ================================================================= indexer and release-group scorecard (read-only)
SCORE_MIN_GRABS = 5          # fewer resolved grabs than this: shown, but not ranked or suggested


# 1.1.3 (APPS-4): a suggested priority asks for more than a place in the table. Under PRIORITY_MIN_GRABS finished
# grabs, or when Prowlarr counts over PRIORITY_COUNTS_RATIO times the grabs the arrs recorded, the share is no guide
PRIORITY_MIN_GRABS = 50
PRIORITY_COUNTS_RATIO = 5


def _pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def queue_removals(model, days):
    """{(library, downloadId): category} queue-clean removed in the window, from its journals (ok rows only)"""
    d = state_path(model, "journals")
    cut = (now() - datetime.timedelta(days=days)).isoformat()
    out = {}
    try:
        names = sorted(f for f in os.listdir(d) if re.match(r"^queue(-clean)?-\d{8}-\d{6}\.jsonl\Z", f))
    except OSError:
        return out
    for f in names:
        try:
            with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(r, dict):
                        continue
                    old = r.get("old") if isinstance(r.get("old"), dict) else {}
                    if r.get("method") == "DELETE" and str(r.get("at") or "") >= cut and old.get("downloadId") and \
                            r.get("phase") in (None, "ok"):
                        out[str(r.get("instance") or ""), str(old["downloadId"]).lower()] = old.get("category") or "?"
        except OSError:
            continue
    return out


def score_grabs(model, app, inst, recs, removed):
    """one library's grab events joined to their import / failure / queue-clean removal by downloadId -> one row per grab.
    removed: queue_removals; the same torrent can be in two libraries, and one of them may keep it"""
    grabs, imported, failed = {}, {}, set()
    for r in recs:
        did = str(r.get("downloadId") or "").lower()
        if not did:
            continue
        et = r.get("eventType")
        if et in ("grabbed", 1):
            d = r.get("data") or {}
            grabs[did] = {"instance": inst, "app": app, "at": r.get("date"), "title": r.get("sourceTitle") or "",
                          "indexer": re.sub(r"\s*\(Prowlarr\)$", "", str(d.get("indexer") or "?")),
                          "group": d.get("releaseGroup") or _parse_ctx(r.get("sourceTitle") or "").get("group") or "?",
                          "post_days": usenet_post_days(d)}
        elif et in ("downloadFolderImported", 3):
            imported.setdefault(did, r.get("date"))
        elif et in ("downloadFailed", 4):
            failed.add(did)
    out = []
    for did, g in grabs.items():
        g = dict(g, codec=_codec_of(g["title"], model), did=did)
        if did in imported:
            g["result"] = "imported"
            try:
                a = datetime.datetime.fromisoformat(str(g["at"])[:19])
                b = datetime.datetime.fromisoformat(str(imported[did])[:19])
                g["hours"] = round(max(0.0, (b - a).total_seconds() / 3600), 2)
            except ValueError:
                pass
        elif (inst, did) in removed:
            g["result"], g["removed"] = "removed", removed[inst, did]
        elif did in failed:
            g["result"] = "failed"
        else:
            g["result"] = "pending"
        out.append(g)
    return out


# 1.3.0 (M3-3): Usenet grabs by the age of the post: an old post fails because the provider dropped it, not the indexer
POST_AGE_FROM = (0, 365, 5 * 365, 10 * 365)      # days: under a year, 1 to 5, 5 to 10, older
POST_AGE_MIN = 50                                # finished grabs before the page shows the table


def usenet_post_days(data):
    """a grab event's data -> the age in days of its Usenet post when it was grabbed; None for a torrent, or when the
    event doesn't say (the apps write the age and the protocol, 1 for Usenet, as text)"""
    if str(data.get("protocol") or "").lower() not in ("1", "usenet"):
        return None
    try:
        days = float(data["age"]) if data.get("age") not in (None, "") else float(data["ageHours"]) / 24
    except (KeyError, TypeError, ValueError):
        return None
    return days if 0 <= days < 36500 else None


def post_age_table(rows):
    """score_grabs rows -> {"finished", "rows": [{"from" (days), "grabs", "failed"}], "worse_from"}: the finished
    Usenet grabs by post age. Failed: the download failed, or queue cleaning took it out as failed (any other removal
    says nothing about the post and is left out). worse_from: the age from which posts fail more often than younger ones
    by more than chance (their ranges don't overlap: success_range), else None"""
    out = [{"from": d, "grabs": 0, "failed": 0} for d in POST_AGE_FROM]
    for r in rows:
        bad = r["result"] == "failed" or r.get("removed") == "failed_import"
        if r.get("post_days") is None or not (bad or r["result"] == "imported"):
            continue
        b = [x for x in out if x["from"] <= r["post_days"]][-1]
        b["grabs"] += 1
        b["failed"] += bad
    rng = [success_range({"resolved": b["grabs"], "success": 100 * b["failed"] / b["grabs"]}) if b["grabs"] else None
           for b in out]
    worse = next((out[i]["from"] for i in range(1, len(out)) if rng[i] and any(
        y and y[1] < rng[i][0] for y in rng[:i])), None)
    return {"finished": sum(b["grabs"] for b in out), "rows": out, "worse_from": worse}


# 1.3.0: removals that say nothing about the indexer or the group: the owner's own rules, or files the download client
# lost. They stay in the removed column and out of the share
REMOVED_NOT_THEIRS = frozenset(("unmonitored", "policy", "orphan", "missing_files"))


def scorecard_table(rows, key):
    """per indexer or group: grabs, imported, failed, removed by category, success %, hours to import, x265 share.
    resolved: the grabs the share counts (REMOVED_NOT_THEIRS left out)"""
    by = collections.defaultdict(list)
    for r in rows:
        by[r[key]].append(r)
    out = []
    for k, rs in by.items():
        c = collections.Counter(r["result"] for r in rs)
        done = c["imported"] + c["failed"] + sum(r["result"] == "removed" and r.get("removed") not in REMOVED_NOT_THEIRS
                                                 for r in rs)
        hrs = [r["hours"] for r in rs if r.get("hours") is not None]
        out.append({key: k, "grabs": len(rs), "imported": c["imported"], "failed": c["failed"],
                    "removed": c["removed"], "pending": c["pending"],
                    "removed_by": dict(collections.Counter(r["removed"] for r in rs if r.get("removed"))),
                    "success": round(100 * c["imported"] / done) if done else None, "resolved": done,
                    "median_h": _pct(hrs, 0.5), "p90_h": _pct(hrs, 0.9),
                    "x265": round(100 * sum(r["codec"] == "x265" for r in rs) / len(rs)),
                    "instances": sorted({r["instance"] for r in rs})})
    out.sort(key=lambda x: (-x["grabs"], str(x[key])))
    return out


def success_range(row):
    """the shares (0..1) an indexer's finished grabs fit, 19 times in 20 (the Wilson interval)"""
    n, p, z = row["resolved"], row["success"] / 100, 1.96
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def priority_no_guide(row):
    """why a scorecard row's share is no guide for a priority: "few" finished grabs, "counts" (Prowlarr's own grab
    count is far from what the arrs recorded), or "" """
    done, grabs = row.get("resolved"), row.get("grabs")
    if _plain_int(done) and done < PRIORITY_MIN_GRABS:
        return "few"
    pg = (row.get("prowlarr") or {}).get("grabs") if isinstance(row.get("prowlarr"), dict) else None
    if _plain_int(pg) and _plain_int(grabs) and grabs > 0 and pg > PRIORITY_COUNTS_RATIO * grabs:
        return "counts"
    return ""


def suggest_priorities(ix_rows, low=10, high=40):
    """Prowlarr priorities from success % (best -> low number), for the indexers whose share is a guide. Ones that
    can't be told apart (their ranges overlap) share a number. One that differs from no other keeps its own, and
    so do all of them while the priorities they have already put the clearly better ones first."""
    ranked = sorted((r for r in ix_rows if r["success"] is not None and not priority_no_guide(r)),
                    key=lambda r: (-r["success"], r["median_h"] if r["median_h"] is not None else 1e9))
    rng = {id(r): success_range(r) for r in ranked}
    clear = [(a, b) for i, a in enumerate(ranked) for b in ranked[i + 1:] if rng[id(a)][0] > rng[id(b)][1]]
    if not any(not (_plain_int(a.get("priority")) and _plain_int(b.get("priority")) and a["priority"] < b["priority"])
               for a, b in clear):
        return {}
    told = {id(x) for pair in clear for x in pair}
    steps, top, step = {}, 0, []
    for r in (x for x in ranked if id(x) in told):
        if any(rng[id(x)][0] > rng[id(r)][1] for x in step):     # clearly below one of this step, not only its first
            top, step = top + 1, []
        step.append(r)
        steps[r["indexer"]] = top
    last = max(steps.values()) or 1
    return {k: round(low + (high - low) * v / last) for k, v in steps.items()}


BAD_RELEASE = ("fake", "malware", "failed_import")


def lq_candidates(model, grp_rows):
    """groups queue-clean removed as fake, malware or unimportable for at least half their finished grabs, that no
    list ranks. Never a word that names no group (NOGRP, x265): many posters share it. A plain downloadFailed doesn't count: in a live test all of them in 30 days were Cleanuparr's
    "Manually marked as failed" (stalls mostly), which says nothing about the release."""
    lq = {x.lower() for x in model.d["lq_groups"] + model.d["lq_soft"]}
    out = []
    for r in grp_rows:
        g = str(r["group"])
        bad = sum(v for k, v in r["removed_by"].items() if k in BAD_RELEASE)
        # of every finished grab, also the removals the share leaves out: no group is a candidate for having fewer
        done = r["resolved"] + sum(v for k, v in r["removed_by"].items() if k in REMOVED_NOT_THEIRS)
        if g == "?" or not_a_group(g) or g.lower() in lq or tier_rank_of_group(model, g) or bad < 3:
            continue
        if bad / max(1, done) >= 0.5:
            out.append(dict(r, bad=bad, why=f"{bad} of {done} finished grabs removed as fake, malware or "
                                            "unimportable"))
    return out


# ---------------------------------------------------------------- indexer health from Prowlarr's own stats (read-only)
# Prowlarr counts every query, RSS poll, login and grab per indexer, with the average response time. Flags:
# SLOW (average response over fleet.slow_indexer_ms), ZERO-YIELD (queried but no grab in the window), FAILING (at
# least fleet.failing_indexer_share of its queries failed) and DISABLED (Prowlarr backs it off until disabledTill).
# With a cloudflare block, the Cloudflare cache's hosts in bypass or backoff sit next to the indexer they serve.
# 1.3.0: with fewer queries than this in the window, an indexer isn't called failing or slow (INDEXER_MIN_QUERIES) or
# without a grab (INDEXER_MIN_NO_GRAB): the row then says "too new to judge" ("few" True), and nothing is advised
INDEXER_MIN_QUERIES, INDEXER_MIN_NO_GRAB = 20, 100
INDEXER_HEALTH_DEFAULTS = {"slow_indexer_ms": 3000, "indexer_window_days": 30, "failing_indexer_share": 0.2}


def _bare_host(h):
    h = str(h or "").lower().strip().rstrip(".")
    return h[4:] if h.startswith("www.") else h


def indexer_hosts(ix):
    """the hosts an indexer answers on: its baseUrl field (the one in use) and its definition's indexerUrls"""
    urls = [f.get("value") for f in ix.get("fields") or [] if isinstance(f, dict) and f.get("name") == "baseUrl"
            and f.get("value")]
    urls += [u for u in ix.get("indexerUrls") or [] if isinstance(u, str)]
    out = []
    for u in urls:
        try:
            h = _bare_host(urllib.parse.urlsplit(str(u)).hostname)
        except ValueError:
            continue
        if h and h not in out:
            out.append(h)
    return out


def _host_match(a, b):
    a, b = _bare_host(a), _bare_host(b)
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def indexer_settings(model):
    """the indexer health thresholds from the fleet block, with defaults"""
    fb = model.c.get("fleet") or {}
    return {k: fb.get(k) if isinstance(fb.get(k), (int, float)) and not isinstance(fb.get(k), bool) and fb.get(k) > 0
            else v for k, v in INDEXER_HEALTH_DEFAULTS.items()}


def indexer_health(pcli, days=30, slow_ms=3000, fail_share=0.2, cf=None, now_ts=None):
    """-> {"days", "rows": [...], "cloudflare_unmatched": [...], "error"?, "status_error"?}. GETs only; an error is
    reported in the result, never raised. cf: a cloudflare_summary(), or None."""
    now_ts = now_ts or time.time()
    out = {"days": days, "slow_ms": slow_ms, "fail_share": fail_share, "rows": [], "cloudflare_unmatched": []}
    try:
        ixs = [i for i in pcli.get("/indexer") or [] if isinstance(i, dict)]
        since = utc_from_ts(now_ts - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
        st = {s.get("indexerId"): s for s in (pcli.get("/indexerstats?startDate=" + since) or {}).get("indexers") or []
              if isinstance(s, dict)}
    except Exception as e:
        out["error"] = f"Prowlarr not read: {str(e)[:120]}"
        return out
    try:
        status = {s.get("indexerId"): s for s in pcli.get("/indexerstatus") or [] if isinstance(s, dict)}
    except Exception as e:                       # an older Prowlarr answers 404 here: carry on without backoff
        status = {}
        out["status_error"] = f"/indexerstatus not read ({str(e)[:80]})"
    try:                                         # the indexers whose definition is gone (Prowlarr can't save them)
        nodef = prowlarr_nodef(pcli.get("/health") or [])
    except Exception:                            # noqa: BLE001  not known: no row is marked
        nodef = set()
    cf_hosts = []
    for state, key, unit, word in (("backoff", "backoff", "minutes_left", "min"),
                                   ("bypass", "bypassed", "hours_left", "h")):
        for h in (cf or {}).get(key) or []:
            if isinstance(h, dict) and h.get("host"):
                left = h.get(unit)
                cf_hosts.append({"host": str(h["host"]), "state": state,
                                 "left": f"{left:g} {word}" if isinstance(left, (int, float)) else ""})
    used = set()
    for ix in ixs:
        s = st.get(ix.get("id")) or {}

        def n(k):
            v = s.get(k)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
        queries, rss = n("numberOfQueries"), n("numberOfRssQueries")
        failed = n("numberOfFailedQueries") + n("numberOfFailedRssQueries")
        tot = queries + rss
        avg = s.get("averageResponseTime")
        avg = avg if isinstance(avg, (int, float)) and not isinstance(avg, bool) and tot else None
        row = {"name": ix.get("name"), "id": ix.get("id"), "enable": bool(ix.get("enable")),
               "no_definition": ix.get("name") in nodef,
               "privacy": ix.get("privacy") if ix.get("privacy") in ("public", "private", "semiPrivate") else None,
               "protocol": ix.get("protocol") if ix.get("protocol") in ("torrent", "usenet") else None,
               "priority": ix.get("priority"), "avg_ms": avg, "queries": queries, "rss_queries": rss,
               "auth_queries": n("numberOfAuthQueries"), "grabs": n("numberOfGrabs"), "failed_queries": failed,
               "failed_grabs": n("numberOfFailedGrabs"),
               "fail_share": round(min(1.0, failed / tot), 3) if tot else None, "flags": [], "cloudflare": []}
        stx = status.get(ix.get("id")) or {}
        till = parse_utc(stx.get("disabledTill"))
        if till and till > now_ts:
            row["disabled_till"] = stx.get("disabledTill")
        if stx.get("initialFailure") or stx.get("mostRecentFailure"):    # Apps: failing since, last failure
            row["failing_since"] = str(stx.get("initialFailure") or "")[:25] or None
            row["last_failure"] = str(stx.get("mostRecentFailure") or "")[:25] or None
        row["hosts"] = indexer_hosts(ix)
        for c in cf_hosts:
            if any(_host_match(c["host"], h) for h in row["hosts"]):
                row["cloudflare"].append(c)
                used.add((c["host"], c["state"]))
        if row["enable"]:
            if row.get("disabled_till"):
                row["flags"].append("DISABLED")
            for flag, on, least in (
                    ("FAILING", row["fail_share"] is not None and row["fail_share"] >= fail_share, INDEXER_MIN_QUERIES),
                    ("SLOW", avg is not None and avg > slow_ms, INDEXER_MIN_QUERIES),
                    ("ZERO-YIELD", tot > 0 and not row["grabs"], INDEXER_MIN_NO_GRAB)):
                if on and tot >= least:
                    row["flags"].append(flag)
                elif on:
                    row["few"] = True
        out["rows"].append(row)
    out["rows"].sort(key=lambda r: (not r["enable"], -len(r["flags"]), str(r["name"]).lower()))
    out["cloudflare_unmatched"] = [c for c in cf_hosts if (c["host"], c["state"]) not in used]
    return out


def indexer_health_findings(ih):
    """fleet findings for SLOW, ZERO-YIELD and FAILING indexers (backoff is prowlarr-failing's job). Never danger."""
    F = []
    d = ih.get("days") or 0
    for r in ih.get("rows") or []:
        fl, tot = r.get("flags") or [], (r.get("queries") or 0) + (r.get("rss_queries") or 0)
        ref = {"indexer": r["id"], "enable": bool(r.get("enable"))} if _plain_int(r.get("id")) else None
        if ref and _plain_int(r.get("priority")):
            ref["priority"] = r["priority"]
        if "FAILING" in fl:
            # the share from the counts, as Indexers' table rounds it (fail_share is kept to 3 places: 27.49% was 28%
            # here and 27% there)
            fq = r.get("failed_queries")
            pct = round(100 * fq / tot) if _plain_int(fq) and tot else round(100 * r["fail_share"])
            F.append(finding("warn", "indexer-failing", f"{r['name']}: {pct}% of {tot:,} "
                             f"queries failed in {d:g} days", "Test it, and check its login or Cloudflare solver: Prowlarr → "
                             "Indexers", ref=ref))
        if "SLOW" in fl:
            F.append(finding("info", "indexer-slow", f"{r['name']} answers in {r['avg_ms']:,.0f} ms on average (over "
                             f"{ih.get('slow_ms'):,} ms)", "Disable it if searches take too long: every search waits "
                             "for it. A priority only decides ties and makes no search faster", ref=ref))
        if "ZERO-YIELD" in fl:
            F.append(finding("info", "indexer-zero-yield", f"{r['name']}: {tot:,} queries and no grab in {d:g} days",
                             "Consider disabling it: it costs queries and finds nothing that gets taken", ref=ref))
    return F


def indexer_health_lines(ih):
    """the CLI table for indexer health"""
    if ih.get("error"):
        return [f"  Prowlarr indexer health: {ih['error']}"]
    L = [f"  Prowlarr indexers, last {ih['days']:g} days (SLOW over {ih['slow_ms']:,} ms, FAILING at "
         f"{round(100 * ih['fail_share'])}% failed queries or more):",
         f"  {'indexer':24} {'avg ms':>7} {'queries':>8} {'rss':>6} {'grabs':>6} {'fail%':>6}  flags"]
    for r in ih["rows"]:
        fs, avg = r["fail_share"], r["avg_ms"]
        fl = " ".join(r["flags"] + (["too new to judge"] if r.get("few") and not r["flags"] else [])) if r["enable"] else "off"
        if r.get("disabled_till"):
            fl += f" until {r['disabled_till']}"
        for c in r["cloudflare"]:
            fl += f", cloudflare {c['state']} {c['host']} {c['left']}".rstrip()
        L.append(f"  {str(r['name'])[:24]:24} {('-' if avg is None else format(avg, '.0f')):>7} {r['queries']:>8} "
                 f"{r['rss_queries']:>6} {r['grabs']:>6} {('-' if fs is None else str(round(100 * fs))):>6}  "
                 f"{fl.strip(' ,') or '-'}")
    for c in ih.get("cloudflare_unmatched") or []:
        L.append(f"  cloudflare {c['state']} {c['host']} {c['left']}: no Prowlarr indexer on this host")
    if ih.get("status_error"):
        L.append(f"  {ih['status_error']}: backoff (DISABLED) not checked")
    return L


NEVER_START = ("stalled", "metadata_stuck")      # queue cleaning's kinds for a stalled torrent; low_availability still loads


def _stalled_out(r, at):
    """whether a queue report's row has had all the strikes and hours its rule asks. Also one that is held or stays in the
    queue for another reason: it is stalled all the same. A row that waits for its strikes, or whose strikes are frozen (a
    client that can't be reached), is not"""
    try:
        first = _iso_ts(r.get("first_seen"))
        need, hours = r.get("strikes_need"), float(r.get("hours_need") or 0)
        return _plain_int(need) and need > 0 and _plain_int(r.get("strikes")) and r["strikes"] >= need and \
            bool(first) and at is not None and (at - first) / 3600 >= hours
    except (TypeError, ValueError):
        return False


def stalls_from(model, unread):
    """1.2.9 (132): what indexer_stalls could see (unread: the libraries whose indexers it couldn't read): {"at": the last queue report's time (None: there is none), "removes":
    whether queue cleaning removes, "client": "" or why its torrents weren't judged ("unread", "firewalled",
    "disconnected"), "unread": the libraries that didn't answer}"""
    rep = read_json_quiet(state_path(model, "queue-clean.json"))
    rep = rep if isinstance(rep, dict) else {}
    qb = rep.get("qbit") if isinstance(rep.get("qbit"), dict) else {}
    link = str(qb.get("connection_status") or "")
    return {"at": str(rep.get("at") or "")[:25] or None, "removes": rep.get("removes") is True,
            "client": "" if not qb.get("configured") else "unread" if not qb.get("ok") else
            link if link in ("firewalled", "disconnected") else "",
            "unread": libs_not_read(model, unread)}


def indexer_stalls(model, clients, rows, unread=None):
    """1.2.9 (132): {indexer name: {"seeders": {library: its Minimum Seeders}, "grabs", "removed", "now"}} for the torrent
    indexers: how many of its grabs queue cleaning removed as stalled, and how many its last report lists as stalled with
    all their strikes (None: there is no report). Reads /indexer of each library and keeps the name and that one number,
    nothing else of the record. unread: a list that gets the libraries where that read failed"""
    out = {}
    rep = read_json_quiet(state_path(model, "queue-clean.json"))
    try:                                                 # the report's time is the service's own, not UTC
        at = datetime.datetime.fromisoformat(str(rep["at"])).timestamp() if isinstance(rep, dict) else None
    except (KeyError, ValueError, OverflowError):
        at = None
    for n, (cli, _, _) in clients.items():
        got = _safe_get(cli, "/indexer", None)
        if got is None and unread is not None:
            unread.append(n)
        for x in got or []:
            if not isinstance(x, dict) or x.get("protocol") != "torrent":
                continue
            v = next((f.get("value") for f in x.get("fields") or [] if isinstance(f, dict) and
                      f.get("name") == "minimumSeeders"), None)
            name = re.sub(r"\s*\(Prowlarr\)$", "", str(x.get("name") or "?"))
            d = out.setdefault(name, {"seeders": {}, "grabs": 0, "removed": 0, "now": 0 if at else None})
            if _plain_int(v):
                d["seeders"][n] = v
    waits = {(str(r.get("instance")), str(r.get("downloadId") or "").lower())
             for r in (rep.get("rows") if isinstance(rep, dict) else None) or [] if isinstance(r, dict)
             and r.get("category") in NEVER_START and _stalled_out(r, at)}
    for r in rows:
        d = out.get(r["indexer"])
        if d:
            d["grabs"] += 1
            d["removed"] += r.get("removed") in NEVER_START
            if at:
                d["now"] += r["result"] == "pending" and (r["instance"], r["did"]) in waits
    return out


def cmd_scorecard(model, args):
    banner(model, "scorecard")
    clients = connect(model, args.only)
    since = (utcnow() - datetime.timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    removed = queue_removals(model, args.days)
    rows = []
    for n, (cli, app, ver) in clients.items():
        recs = history_since(cli, since, ["grabbed", "downloadFolderImported", "downloadFailed"])
        rows += score_grabs(model, app, n, recs, removed)
    ix = scorecard_table(rows, "indexer")
    grp = scorecard_table(rows, "group")
    prow, ih = {}, None
    if not getattr(args, "no_prowlarr", False):
        try:
            pcli, pname = prowlarr_client(model, discover(model))
        except Exception as e:                   # never let Prowlarr stop the scorecard
            pcli, pname = None, f"not read: {str(e)[:100]}"
        if pcli:
            cf = None
            bc = cloudflare_conf(model)
            cf_err = None
            if bc:
                try:
                    cf = cloudflare_summary(cloudflare_stats(bc["url"], bc["timeout"]))
                except Exception as e:
                    cf_err = f"Cloudflare cache not read: {str(e)[:100]}"
            ist = indexer_settings(model)
            ih = indexer_health(pcli, args.days, ist["slow_indexer_ms"], ist["failing_indexer_share"], cf)
            if cf_err:
                ih["cloudflare_error"] = cf_err
            if ih.get("error"):
                print(f"  Prowlarr stats not read: {ih['error']}")
            for x in ih["rows"]:
                prow[x["name"]] = {"queries": x["queries"], "grabs": x["grabs"], "failed_queries": x["failed_queries"],
                                   "avg_ms": x["avg_ms"], "priority": x["priority"]}
        else:
            ih = {"days": args.days, "rows": [], "cloudflare_unmatched": [], "error": pname}
    for r in ix:
        p = prow.get(r["indexer"]) or {}
        r["priority"] = p.get("priority")
        r["prowlarr"] = {k: v for k, v in p.items() if k != "priority"} or None
    pri = suggest_priorities(ix)
    for r in ix:
        r["suggest"] = pri.get(r["indexer"])
    unread = []
    stalls = indexer_stalls(model, clients, rows, unread)
    src = stalls_from(model, unread)
    for r in ix:
        if r["indexer"] in stalls:
            r["stalls"] = stalls[r["indexer"]]
    cands = lq_candidates(model, grp)
    out = {"at": now().isoformat(timespec="seconds"), "days": args.days, "grabs": len(rows), "indexers": ix, "stalls_from": src,
           "post_age": post_age_table(rows), "groups": grp[:300], "lq_candidates": cands}
    if ih is not None:
        out["indexer_health"] = ih
    write_json_atomic(state_path(model, "scorecard.json"), out)
    print(f"\n{len(rows)} grab(s) in {args.days:g} days across {len(clients)} instance(s)")
    print(f"  {'indexer':24} grabs  ok%  med h  p90 h  x265%  removed            priority")
    for r in ix:
        rem = ", ".join(f"{k} {v}" for k, v in sorted(r["removed_by"].items())) or "-"
        pr = f"{r['priority'] if r['priority'] is not None else '?'}" + \
            (f" -> {r['suggest']}" if r["suggest"] is not None and r["suggest"] != r["priority"] else "")
        print(f"  {str(r['indexer'])[:24]:24} {r['grabs']:5} {('-' if r['success'] is None else r['success']):>4} "
              f"{('-' if r['median_h'] is None else r['median_h']):>6} {('-' if r['p90_h'] is None else r['p90_h']):>6} "
              f"{r['x265']:6} {rem[:18]:18} {pr}")
    moves = [r for r in ix if r["suggest"] is not None and r["suggest"] != r["priority"]]
    if moves:
        print("  Suggested priorities (Prowlarr → Indexers → edit → Priority; lower wins a tie). Nothing was "
              "changed: " + ", ".join(f"{r['indexer']} {r['suggest']}" for r in moves))
    never = sorted((r for r in ix if r.get("stalls") and r["stalls"]["removed"] + (r["stalls"]["now"] or 0)),
                   key=lambda r: -(r["stalls"]["removed"] + (r["stalls"]["now"] or 0)))
    if never:
        print("  Stalled torrents (removed by queue cleaning, or listed by it now), and the Minimum Seeders:")
        for r in never:
            s = r["stalls"]
            print(f"  {str(r['indexer'])[:24]:24} {s['removed'] + (s['now'] or 0)} of {s['grabs']} ({s['now'] or 0} now), minimum "
                  + (", ".join(f"{k} {v}" for k, v in sorted(s["seeders"].items())) or "not set"))
    for c in cands[:20]:
        print(f"  LQ candidate: {c['group']}: {c['why']} ({', '.join(c['instances'])})")
    flagged = 0
    if ih is not None:
        print()
        for line in indexer_health_lines(ih):
            print(line)
        if ih.get("cloudflare_error"):
            print(f"  {ih['cloudflare_error']}")
        flagged = sum(1 for r in ih["rows"] if r["flags"])
    print(f"\nSCORECARD: {len(ix)} indexer(s), {len(grp)} group(s), {len(cands)} LQ candidate(s)"
          + (f", {flagged} flagged Prowlarr indexer(s)" if flagged else ""))
    return 0


# ================================================================= daily history rollup (data for trend pages)
HISTORY_KEEP_MONTHS = 14


ROOT_TOTAL_SLACK = 200 * 10 ** 6     # the folder's free space and its disk's are read moments apart: no further apart than this


def root_total_bytes(cli, root):
    """1.1.8: the whole size of the disk a /rootfolder row is on, as the arr's /diskspace says it (GET only), so a later
    reading can tell a disk that was added or removed from space that was freed or used. None when unknown: no row
    holds the folder, or that row's free space isn't the folder's. The row of "/" counts for "/" alone: some lists leave
    the library's mount out, and then "/" is the container's own disk, even with about the same space free"""
    got = _safe_get(cli, "/diskspace", []) if root else None
    d = disk_of_folder(root.get("path"), [x for x in got if isinstance(x, dict)]) if isinstance(got, list) else None
    tot, free = (d or {}).get("totalSpace"), (d or {}).get("freeSpace")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (tot, free)) or tot <= 0:
        return None
    top = str(d.get("path") or "").rstrip("/") == ""
    if top and str(root.get("path") or "").rstrip("/"):
        return None
    return tot if abs(free - root["freeSpace"]) <= ROOT_TOTAL_SLACK else None


def history_rollup(model, n, app, cli, files, mis, items):
    """one line per instance per audit in state/history/YYYY-MM.jsonl"""
    model = library_model(model, n)          # the library's own rank moves (rank-moves.json schema 2)
    by_codec = collections.Counter(f.get("codec") or "?" for f in files)
    by_tier = collections.Counter()
    for f in files:
        t = tier_rank_of_group(model, f.get("group"))
        by_tier[t[0] if t else ("x264" if f.get("codec") == "x264" else "other")] += 1

    def total(path):
        r = _safe_get(cli, path, {}) or {}
        return r.get("totalRecords") if isinstance(r, dict) else None
    rf = _safe_get(cli, "/rootfolder", []) or []
    # 0 is a full disk; no reading at all (or a folder that isn't there) is None
    root = max((r for r in rf if isinstance(r.get("freeSpace"), (int, float)) and r.get("accessible") is not False),
               key=lambda r: r["freeSpace"], default=None)
    line = {"at": now().isoformat(timespec="seconds"), "instance": n, "app": app, "files": len(files),
            "bytes": sum(f.get("size") or 0 for f in files), "codec": dict(by_codec), "tier": dict(by_tier),
            "misscored": len(mis), "monitored": sum(1 for i in items if i.get("monitored")),
            "cutoff_unmet": total("/wanted/cutoff?page=1&pageSize=1"),
            "missing": total("/wanted/missing?page=1&pageSize=1"),
            "free_bytes": root["freeSpace"] if root else None, "total_bytes": root_total_bytes(cli, root),
            "data_sha": model.tool_info().get("data_sha")}
    d = state_path(model, "history")
    os.makedirs(d, exist_ok=True)
    hpath, text = os.path.join(d, f"{now():%Y-%m}.jsonl"), json.dumps(line) + "\n"
    off = append_line(hpath, text)
    statedb.record_line(hpath, off, text)              # 1.1.0 dual write (quiet on a database error)
    months = sorted(f for f in os.listdir(d) if re.match(r"^\d{4}-\d{2}\.jsonl\Z", f))
    for f in months[:-HISTORY_KEEP_MONTHS]:
        os.remove(os.path.join(d, f))
        statedb.forget_file(os.path.dirname(d), f"history/{f}", datetime.datetime.min)   # not a journal: no Undo reads it
    return line


# ================================================================= side services: Bazarr, Seerr, SABnzbd (read-only)
BAZARR_KEYS = {"name", "url", "api_key_env", "instances", "timeout", "min_score"}
BAZARR_MIN_SCORE = 80          # percent, as Bazarr's History shows a subtitle's score: below it is a finding
SEERR_KEYS = {"url", "api_key_env", "timeout", "days"}
SAB_KEYS = {"name", "url", "api_key_env", "timeout", "path_map", "days", "stuck_hours"}
SUB_AUDIT_KEYS = {"languages", "instances", "skip_instances", "low_score_real_groups"}
SAB_MISC_KEEP = ("download_free", "complete_dir", "download_dir", "direct_unpack", "pause_on_post_processing",
                 "fail_hopeless_jobs")      # "Abort jobs that cannot be completed" (Config > Switches)
USENET_DEAD_MISSING = 0.1      # a queued job missing more than this share of its articles is likely a dead post
USENET_STALL_MIN = 45          # the job at the head of the queue, downloading, moved less than USENET_STALL_MB in
USENET_STALL_MB = 5            # this many minutes: likely stuck on a dead post
USENET_PROGRESS = "usenet-progress.json"


class _SideRedirect(_NoWriteRedirect):
    """the key travels in a header (or SABnzbd's query string) and urllib copies both onto a redirect: one to another
    host is refused"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() not in ("http", "https"):
            raise urllib.error.HTTPError(req.full_url, code, "redirected to a non-http address; refused", headers, fp)
        if urllib.parse.urlsplit(newurl).netloc.lower() != urllib.parse.urlsplit(req.full_url).netloc.lower():
            raise urllib.error.HTTPError(req.full_url, code, "redirected to another host; refused (set the url to the "
                                         "final address)", headers, fp)
        if urllib.parse.urlsplit(req.full_url).scheme == "https" and urllib.parse.urlsplit(newurl).scheme != "https":
            raise urllib.error.HTTPError(req.full_url, code, "redirected from https to http; refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SIDE_OPENER = named_opener(_SideRedirect)


class SideClient:
    """GET-only JSON client for Bazarr, Seerr and SABnzbd. The key is read from the environment variable the config
    names (never from the service's own config files), is added to the redaction list, and goes in a header; SABnzbd
    takes it only as a query parameter. There is no method that writes."""

    def __init__(self, what, conf, header=None, query=None):
        env = conf.get("api_key_env") or ""
        key = os.environ.get(env) or ""
        if not key:
            raise RuntimeError(f"environment variable {env or '(api_key_env not set)'} (the {what} API key) is not set")
        add_secret(key)
        self.what, self.base, self.key = what, str(conf["url"]).rstrip("/"), key
        self.header, self.query, self.timeout = header, query, conf.get("timeout") or 30

    def get(self, path, **params):
        if self.query:
            params[self.query] = self.key
        url = self.base + path + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
        hdr = {"Accept": "application/json"}
        if self.header:
            hdr[self.header] = self.key
        try:
            with _SIDE_OPENER.open(urllib.request.Request(url, method="GET", headers=hdr), timeout=self.timeout) as r:
                raw = r.read(SIDE_READ_MAX + 1)
                if len(raw) > SIDE_READ_MAX:
                    raise RuntimeError(f"{self.what}: the answer on {path} is over {SIDE_READ_MAX // 2 ** 20} MiB")
                if raw.lstrip()[:1] == b"<":         # a login page or a proxy, not the API: said so, not as a JSON error
                    raise RuntimeError(f"{self.what}: " + not_json_hint("GET", path, raw))
                return json.loads(raw or b"null")
        except urllib.error.HTTPError as e:
            why = f" ({e.msg})" if 300 <= e.code < 400 and "refused" in str(e.msg or "") else ""
            try:
                why = why or host_refused_hint(e.code, e.read(4096).decode(errors="replace"), self.base)
            except (OSError, http.client.HTTPException, ValueError):
                pass                                 # no body to read: the code alone
            raise RuntimeError(f"{self.what}: HTTP {e.code} on {path}{why}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise RuntimeError(f"{self.what}: " + redact(str(e)).replace(self.key, "[redacted]")[:200]) from None

    def get_obj(self, path, **params):
        """get() for an answer used as an object: anything else (a list, a string, a login page's JSON) raises
        RuntimeError, so a caller's .get() can't fail with AttributeError. An empty answer is {}."""
        d = self.get(path, **params)
        if d is None:
            return {}
        if not isinstance(d, dict):
            raise RuntimeError(f"{self.what}: {path} did not answer with a JSON object")
        return d


SIDE_READ_MAX = 64 * 2 ** 20     # Bazarr, Seerr and SABnzbd pages are far smaller; a runaway answer is refused


