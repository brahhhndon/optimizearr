# ================================================================= Ladder (1.1.2 preview): one library's ladder on one page
# The owner's ask: organize ranks, scores and profiles from a single pane. One Managed library's whole ladder on one
# screen: every rank best first with its score now, its staged score and where the score comes from; the cutoff lines;
# each scored profile's until score, minimum and upgrade step; the formats that add to a rank's score; and every staged
# change (all libraries) with its own Unstage. Every control here is an existing staging route (RANK_PLACE_POST,
# LEGACY_STEP_POST, LEGACY_POST, CTIER_POST, /changes/score, FMTKEEP_POST, /changes/remove): staging writes only
# Optimizearr's own pending file, never an app, and Changes → plan → Apply stays the only way anything gets there.
# Speed: the page never scores files. Its file counts are Organize's (organizer_view): worked out in the file-count
# worker once per audit snapshot and config, shown once "Count files" asks or Organize has them already.
LADDER_PATH = "/ladder"
LADDER_TITLE = "Ladder"
# the token a Ladder form sends so its press lands back on the Ladder (back=ladder; from=ladder on RANK_PLACE_POST,
# whose own field is "from"). Only this word: the library and the row come from the form's own checked fields
LADDER_BACK = "ladder"
# where a row's score comes from, in a word or two (the "from" column)
LADDER_SRC_WORDS = {"shipped": "default", "own": "your score", "top": "placed at the top",
                    "rank": "your rank", "label": "legacy label", "size": "size rule", "none": "no rank"}


def ladder_row_id(key):
    """the id of a Ladder row: lr- and its key (a rank's key, a label's key or your rank's name), lowercased, any other
    mark a dash"""
    return "lr-" + re.sub(r"[^a-z0-9_-]+", "-", str(key or "").lower())[:60]


def ladder_dest(f, key=None):
    """where a staging press from the Ladder lands: the Ladder for the form's library (a checked name), at the row it
    moved. None when the form isn't from the Ladder (back=ladder, or from=ladder on RANK_PLACE_POST)"""
    f = f if isinstance(f, dict) else {}
    if f.get("back") != LADDER_BACK and f.get("from") != LADDER_BACK:
        return None
    inst = str(f.get("instance") or f.get("lib") or "")
    k = str(f.get("key") or "") if key is None else str(key)
    # round 2 (S03-15): row= names the row, so the press's result (a refusal too) shows at that row
    url = page_url(LADDER_PATH, lib=inst if arrtool.INSTANCE_NAME_RX.match(inst) else None,
                   row=ladder_row_id(k)[3:] if k else None)
    return url + ("#" + ladder_row_id(k) if k else "")


LADDER_ROW_RX = re.compile(r"^[a-z0-9_-]{1,60}\Z")


def _ladder_source(r, cfg, d):
    """(word key, words) for where a row's score comes from in a library config: a place, a score of the owner's own,
    their own rank, a legacy label, the size rule, or this version's"""
    k, kind = r.get("key"), r.get("kind")
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    if kind == "own":
        return "rank", LADDER_SRC_WORDS["rank"]
    if kind == "none":
        return "none", LADDER_SRC_WORDS["none"]
    if isinstance(k, str) and k in ov:
        return "own", LADDER_SRC_WORDS["own"]
    places = arrtool.rank_places_of(cfg)
    if kind == "rank" and isinstance(k, str) and k in places:
        p = str(places[k])
        if p == arrtool.RANK_PLACE_TOP:
            return "top", LADDER_SRC_WORDS["top"]
        if p.startswith("with:"):
            return "with", "level with " + rank_level_name(d, p[5:]).split(" (")[0]
        return "place", p
    if kind == "legacy":
        return "label", LADDER_SRC_WORDS["label"]
    if kind == "large":
        return "size", LADDER_SRC_WORDS["size"]
    return "shipped", LADDER_SRC_WORDS["shipped"]


def _ladder_merge(rows, rows_s):
    """the staged score beside the live one, row by row (Organize's rule): a row only the staged side has is new, one
    only the live side has is going. Sorted by the score once the staged changes are applied"""
    if rows_s is not None:
        by = {r["cf"]: r for r in rows_s}
        for r in rows:
            x = by.pop(r["cf"], None)
            r["after"] = x["score"] if x else None
            r["gone"] = x is None
        for x in by.values():
            rows.append(dict(x, score=None, after=x["score"], new=True))
    rows.sort(key=lambda r: -(r["after"] if r.get("after") is not None else
                              r["score"] if r["score"] is not None else -10 ** 9))
    return rows


def _ladder_profiles(R, b, d, cfg):
    """each profile the library scores, with the until score, minimum and upgrade step the next Apply sets there:
    [{name, until, min, step, keep}]. The library's own (score_profiles) and a copy per Keep, Efficient, Lossless or
    style the library lists"""
    sp = [x for x in cfg.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    feats = cfg.get("features") if isinstance(cfg.get("features"), dict) else {}
    copies = [v for v in feats.get("variants") or [] if v in ("Keep", "Efficient", "Lossless")] \
        if isinstance(feats.get("variants"), list) else []
    styles = list(arrtool.styles_of(cfg))
    out = []
    for base in sp or ["every profile it scores"]:
        for v in [None] + copies + styles:
            name = base if v is None else f"{base}{arrtool.SEP}{v}"
            th = profile_apply_thresholds(R.get("thresholds"), d.get("variants"), name)
            if v in styles:
                try:
                    th.update(b.variant_scores(R, v)[1] or {})
                except (arrtool.Abort, KeyError, TypeError, ValueError):
                    pass
            out.append({"name": name, "keep": v == "Keep", "until": th.get("cutoffFormatScore"),
                        "min": th.get("minFormatScore"), "step": th.get("minUpgradeFormatScore")})
    return out[:12]


def _ladder_copy_cols(R, b, cfg, rows):
    """the profile copies whose score differs from the library's own on at least one row: [(copy, {cf: score})], every
    row's score in that copy (round 2, S10-10: a number in each cell, the same ones muted). A copy that scores every
    row the same needs no column"""
    feats = cfg.get("features") if isinstance(cfg.get("features"), dict) else {}
    copies = [v for v in feats.get("variants") or [] if v in ("Keep", "Efficient", "Lossless")] \
        if isinstance(feats.get("variants"), list) else []
    out = []
    for v in copies + list(arrtool.styles_of(cfg)):
        try:
            sc = b.variant_scores(R, v)[0] or {}
        except (arrtool.Abort, KeyError, TypeError, ValueError):
            continue
        col = {r["cf"]: sc[r["cf"]] for r in rows if r["cf"] in sc and isinstance(sc[r["cf"]], int)}
        if any(x != R["scores"].get(cf) for cf, x in col.items()):
            out.append((v, col))
    return out[:3]


def _ladder_compute(svc, model, lib):
    """the Ladder's data for one Managed library, offline and without scoring a file: rows (live and staged), where
    each score comes from, the places each row may take, the cutoff lines, the profiles' thresholds, the copies that
    score differently and the formats that add to a rank"""
    try:
        staged, _ = svc._organizer_staged()
        stage_err = None
    except (arrtool.Abort, ValueError, OSError, KeyError, TypeError) as e:
        staged, stage_err = None, arrtool.redact(e)
    if staged is not None and (staged.inst(lib) or {}).get("mode") != "tiered":
        staged = None                      # a staged change makes it Read only: nothing of it to compare
    b = arrtool.Builder(model, lib)
    R = b.build()
    L = legacy_ladder(model, lib)
    d = model.d_for(lib)
    rows = organizer_rows(d, R, b.cfg, L)
    if staged is not None:
        bs = arrtool.Builder(staged, lib)
        Rs, Ls = bs.build(), legacy_ladder(staged, lib)
        rows = _ladder_merge(rows, organizer_rows(staged.d_for(lib), Rs, bs.cfg, Ls))
    else:
        bs, Rs, Ls = b, R, L
        rows = _ladder_merge(rows, None)
    m_ = staged if staged is not None else model
    for r in rows:
        r["src"] = _ladder_source(r, bs.cfg, d)
        r["src_was"] = _ladder_source(r, b.cfg, d)
    rank_opts = {r["key"]: rank_place_options(m_, lib, r["key"]) for r in rows
                 if r.get("kind") == "rank" and not r.get("gone") and isinstance(r.get("key"), str)}
    fl_ = svc.report("fleet")
    cuts = organizer_cutoffs(fl_, lib, b.cfg, R, b.d, before_apply=bool(svc.read_before_apply((fl_ or {}).get("at"))))
    ov_s = bs.cfg.get("score_overrides") if isinstance(bs.cfg.get("score_overrides"), dict) else {}
    return {"rows": rows, "cutoffs": cuts, "places": organizer_places(Ls), "gap": L["gap"],
            "rank_opts": {k: o for k, o in rank_opts.items() if o},
            "rank_why": {k: rank_place_why(m_, lib, k) for k, o in rank_opts.items() if not o},
            "score_keys": sorted(arrtool.score_override_keys(model.d, b.cfg) or ()),
            "own_scores": sorted(k for k in ov_s if isinstance(k, str)),
            "profiles": _ladder_profiles(Rs, bs, d, bs.cfg), "copies": _ladder_copy_cols(Rs, bs, bs.cfg, rows),
            "own_add": svc._organizer_own_add(model, lib), "staged": staged is not None, "stage_error": stage_err,
            "fleet_at": (fl_ or {}).get("at"), "planned": bool((svc.plan_result or {}).get("file"))}


def ladder_files(svc, lib, count=False):
    """the files on each row, now and with the staged changes, from Organize's own counts (round 2, S03-16 and
    S03-02: the same file-count worker, cache and counting state, never a file scored in the request): {labels: {row
    cf: files}, after: {row cf: files once the staged changes apply, None while counted}, cuts: {(score, profiles):
    (below now, below after)}, total, at, counting, now_counting, now_stale, count_error}. None until "Count files"
    (count=True) asks, unless Organize has the counts already"""
    if not count and not svc.organizer_counts_ready(lib):
        return None
    ov = svc.organizer_view(lib)
    rows = [r for r in ov.get("rows") or () if isinstance(r, dict) and r.get("cf")]
    return {"labels": {r["cf"]: r.get("files") or 0 for r in rows},
            "after": {r["cf"]: r.get("files_after") for r in rows} if ov.get("staged") else {},
            "cuts": {(c.get("arr"), tuple(c.get("profiles") or ())): (c.get("below"), c.get("below_after"))
                     for c in ov.get("cutoffs") or () if isinstance(c, dict)},
            "total": ov.get("files_total") or 0, "at": ov.get("files_at"), "staged": bool(ov.get("staged")),
            "counting": bool(ov.get("counting")), "now_counting": bool(ov.get("now_counting")),
            "now_stale": bool(ov.get("now_stale")), "count_error": ov.get("count_error")}


def ladder_view(svc, lib=None, count=False):
    """the Ladder page's data: the Managed libraries, every staged change with its index (for Unstage), and for one
    library its ladder (_ladder_compute, cached by the files it reads, pending.json included) and its cached file
    counts (ladder_files)"""
    model = svc.load_model()
    libs = [n for n, c in model.c["instances"].items() if c.get("mode") == "tiered"]
    if lib not in libs:
        lib = libs[0] if libs else None
    edits = svc.pending_edits()
    out = {"library": lib, "libraries": libs,
           # (index, library, words, digest): the digest rides with Unstage (overnight review 11)
           "edits": [(i, e.get("instance") if isinstance(e.get("instance"), str) else "", describe_edit(e),
                      edit_digest(e)) for i, e in enumerate(edits)],
           # 1.1.2 (R21-03): the groups a staged move sends to a rank here (a move for every library or for this one)
           "moves": [(str(e.get("group")), str(e.get("tier"))) for e in edits if isinstance(e, dict)
                     and e.get("kind") == "move" and e.get("instance") in (None, "", lib) and e.get("group")
                     and e.get("tier") and e.get("tier") != arrtool.RANK_SHIPPED]}
    if lib is None:
        return out
    pf = str((svc.plan_result or {}).get("file") or "")        # the formats that add come from the last plan
    stamp = tuple(os.path.getmtime(x) if x and os.path.exists(x) else 0 for x in
                  (model.data_path, svc.config_path, svc.overlay_path, svc.moves_path,
                   os.path.join(svc.pending_dir, "pending.json"), os.path.join(svc.state_dir, REPORTS["fleet"]), pf))
    # round 2 (S03-01): the ladder pages' one cache (per-kind LRU, single flight), never a clear-everything dict
    got = svc._view_cached("ladder", lib, (stamp, pf), lambda: _ladder_compute(svc, model, lib))
    return dict(out, **got, files=ladder_files(svc, lib, count))


# ---- the page
def _ladder_chips(v):
    """the library switcher: one link a library, with its staged count"""
    by = collections.Counter(x[1] for x in v.get("edits") or ())
    out = []
    for n in v.get("libraries") or ():
        cur = n == v.get("library")
        badge = f" <span class=lbadge title='staged changes'>{by[n]}</span>" if by.get(n) else ""
        out.append(f"<a class='lchip{' on' if cur else ''}' href='{_e(page_url(LADDER_PATH, lib=n))}'"
                   f"{' aria-current=page' if cur else ''}>{_e(n)}{badge}</a>")
    return (f"<div class=lchips role=navigation aria-label='Library'>{''.join(out)}</div>" if len(out) > 1
            else "")


def _ladder_band(v):
    """the profiles' thresholds, one line a profile: where upgrades stop, the minimum and the upgrade step"""
    items = []
    for p in v.get("profiles") or ():
        if p.get("keep"):
            items.append(f"<li><b>{_e(p['name'])}</b> <span class=mut>keeps the file: never upgrades</span></li>")
            continue
        # round 2 (S04-R2-09): the number the arr has today beside the one the next Apply sets, when they differ
        today = next((c["arr"] for c in v.get("cutoffs") or () if p["name"] in (c.get("profiles") or ())
                      and c.get("read") and c.get("differs") and not c.get("stale")
                      and isinstance(c.get("arr"), int) and c.get("arr") != p.get("until")), None)
        stop = (f"upgrades stop at <b>{_e(fmt_n(today))}</b> today → <b>{_e(fmt_n(p['until']))}</b> after Apply"
                if today is not None and isinstance(p.get("until"), int) else
                f"upgrades stop at <b>{_e(fmt_n(p['until']))}</b>" if isinstance(p.get("until"), int) else "")
        nums = [stop,
                f"min <b>{_e(fmt_n(p['min']))}</b>" if isinstance(p.get("min"), int) else "",
                f"step <b>{_e(fmt_n(p['step']))}</b>" if isinstance(p.get("step"), int) else ""]
        items.append(f"<li><b>{_e(p['name'])}</b> " + " · ".join(x for x in nums if x) + "</li>")
    if not items:
        return ""
    return ("<div class=lband><span class=mut>Profiles (where upgrades stop, the minimum and the step: set in the "
            "config file for now):</span>"
            f"<ul>{''.join(items)}</ul></div>")


# round 2 (S03-05): a whole number from -20000 to 20000 (stage()'s range), or blank
LADDER_SCORE_PATTERN = "-?(?:[0-9]{1,4}|1[0-9]{4}|20000)?"


def _ladder_score_form(r, v, sc):
    """a row's own score, typed in place (/changes/score with back=ladder: the server takes the rank's place off in
    the same step). Blank clears a score of yours. Only for a key the library's score overrides take"""
    lib, k = v["library"], r.get("key")
    if r.get("gone") or not isinstance(k, str) or k not in (v.get("score_keys") or ()):
        return ""
    mine = k in (v.get("own_scores") or ())
    hint = "Blank: back to its place" if mine else "Type a score of your own"
    return (f"<form class='inline lscore' method=post action='/changes/score'><input type=hidden name='instance' "
            f"value='{_e(lib)}'><input type=hidden name='key' value='{_e(k)}'><input type=hidden name='back' "
            f"value='{LADDER_BACK}'><input name=value inputmode=numeric pattern='{LADDER_SCORE_PATTERN}' maxlength=6 size=6 "
            f"value='{_int(sc) if isinstance(sc, int) else ''}' aria-label='Score of {_e(r['name'])}' title='{hint}'>"
            f"<button class=small aria-label='Stage this score for {_e(r['name'])}'>Set</button></form>")


def _ladder_place_form(action, fields, opts, r, name="place"):
    """a row's Place list and button (the shape Organize sends); data-score on each choice for the page script's drag"""
    hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(x)}'>" for k, x in fields.items())
    o = "".join(f"<option value='{_e(t)}' data-score={_int(s)}>{_e(w)} · {_e(fmt_n(s))}</option>" for t, w, s in opts)
    return (f"<form class='inline lplace' method=post action='{action}'>{hidden}<select name={name} required "
            f"aria-label='New place for {_e(r['name'])}'><option value='' selected disabled>move to…</option>{o}"
            f"</select><button class=small aria-label='Stage the place of {_e(r['name'])}'>Move</button></form>")


def _ladder_copy_cell(r, col):
    """a row's score in one copy: muted where it is the row's own score (round 2, S10-10)"""
    x = col.get(r["cf"])
    own = r["after"] if r.get("after") is not None else r["score"]
    if not isinstance(x, int):
        return ""
    return _e(fmt_n(x)) if x != own else f"<span class='mut lsame' title='Same as its score'>{_e(fmt_n(x))}</span>"


def _ladder_copy_note(v):
    """one line under the table for the copy columns' zeros: that copy gives those ranks no points"""
    zeros = [c for c, col in v.get("copies") or () if any(x == 0 for x in col.values())]
    if not zeros:
        return ""
    names = " and ".join(f"the {c} copy" for c in zeros)
    return (f"<p class='mut lcopyn'>A 0 in {_e(names)}: that copy gives the rank no points, so a file it keeps (lossless "
            "audio, for one) isn't replaced by that rank's releases.</p>")

# where a row has no step up (or down): an empty slot the size of the button, so the Move lists line up
LADDER_NO_STEP = "<span class=lnostep aria-hidden=true></span>"


def _ladder_step(action, fields, up, r):
    return post_form(action, dict(fields, do="up" if up else "down"), "▲" if up else "▼", "small lstep",
                     aria=f"Move {r['name']} {'up' if up else 'down'} one place")


def _ladder_controls(r, v):
    """a row's controls: Up and Down, a Place list (the drag's choices), and its own score; each an existing staging
    route with back=ladder. A row with none says why in a few words"""
    lib, sc = v["library"], (r["after"] if r.get("after") is not None else r["score"])
    out, why = [], ""
    k = r.get("key")
    if r["kind"] == "rank" and (v.get("rank_opts") or {}).get(k):
        opts = v["rank_opts"][k]
        f = {"instance": lib, "key": k, "from": LADDER_BACK}
        for up in (True, False):
            out.append(_ladder_step(RANK_PLACE_POST, f, up, r) if rank_place_step(opts, sc, up) else LADDER_NO_STEP)
        out.append(_ladder_place_form(RANK_PLACE_POST, dict(f, do="place"), opts, r))
    elif r["kind"] == "legacy" and not r.get("fixed") and not r.get("gone"):
        f = {"instance": lib, "key": k, "back": LADDER_BACK}
        for up in (True, False):
            out.append(_ladder_step(LEGACY_STEP_POST, f, up, r) if organizer_step(v["places"], sc, up)
                       else LADDER_NO_STEP)
        out.append(_ladder_place_form(LEGACY_POST, f, v["places"], r))
    elif r["kind"] == "own" and not r.get("gone"):
        f = {"instance": lib, "key": k, "back": LADDER_BACK}
        for up in (True, False):
            out.append(_ladder_step(CTIER_POST, f, up, r) if organizer_step(v["places"], sc, up) else LADDER_NO_STEP)
        out.append(_ladder_place_form(CTIER_POST, dict(f, do="place"), v["places"], r))
        out.append(f"<a class=small href='{_e(organizer_own_href(lib, k))}'>Edit</a>")
    elif r["kind"] == "rank":
        why = (v.get("rank_why") or {}).get(k) or ""
    elif r["kind"] in ("x264", "none"):
        # round 2 (S03-03): Organize's words and its link: a group moves between ranks on What if, this library
        why = organizer_no_buttons_words(r, v)
        return (f"<span class='mut lwhy'>{_e(why)} <a class=nw href='{_e(organizer_why_href(r, v))}'>What if "
                f"({_e(lib)}) →</a></span>")
    if r["kind"] == "rank" and k in (v.get("own_scores") or ()):
        why = "your score: blank it to move"   # its own score is the control: blank puts it back in its place
    elif why and r["kind"] == "rank":
        why = "held by a rank placed with it" if "placed with it" in why else "no place to move to"
    note = f"<span class='mut lwhy'>{_e(why)}</span>" if why and not out else ""
    return "".join(out) + note


def _ladder_files_cell(r, v):
    """a row's files now, and with the staged changes ("208 → 190"; "208 → …" while they are counted; "…" while
    the live ones are, round 2 S03-02)"""
    fl = v.get("files")
    if not fl:
        return ""
    if fl.get("now_counting") and not fl.get("now_stale"):
        return "<span class=mut title='Counting the files'>…</span>"
    n = (fl.get("labels") or {}).get(r["cf"], 0)
    now = _e(fmt_n(n)) if n else "<span class=mut>0</span>"
    if not fl.get("staged") or r["cf"] not in (fl.get("after") or {}):
        return now
    a = fl["after"][r["cf"]]
    if a is None:
        return now + (" → <span class=mut title='Counting the files after the staged changes'>…</span>"
                      if fl.get("counting") else "")
    return now if a == n else f"{now} → <b>{_e(fmt_n(a))}</b>"


def _ladder_cut_row(c, v, cols):
    """one cutoff line across the ladder: where upgrades stop, for which profiles, and (with counted files) how many
    files sit under it today and with the staged changes"""
    score = c["at"]
    fl = v.get("files")
    below = ""
    if fl and not c.get("ghost"):
        n, a = (fl.get("cuts") or {}).get((c.get("arr"), tuple(c.get("profiles") or ())), (None, None))
        if fl.get("now_counting") and not fl.get("now_stale"):
            below = " · counting the files below it…"
        elif isinstance(n, int):
            below = f" · {_e(plural(n, 'file'))} below it today"
            if fl.get("staged") and a is None and fl.get("counting"):
                below += " · with the staged changes: counting…"
            elif fl.get("staged") and isinstance(a, int) and a != n:
                below += f" · with the staged changes: {_e(fmt_n(a))}"
    tag = (" <span class='pill p-warn'>after Apply</span>" if c.get("ghost") else
           " <span class='pill p-mut'>today</span>" if c.get("read") and c.get("differs") else "")
    return (f"<tr class='lcut{' ghost' if c.get('ghost') else ''}' data-cut={_int(score)}><td colspan={cols}>"
            f"<span class=lcutl>Upgrades stop at <b>{_e(fmt_n(score))}</b>{tag} · {_org_who_html(c)}{below}</span>"
            "</td></tr>")


def _ladder_table(v):
    rows, cuts = v.get("rows") or [], _org_cut_lines(v.get("cutoffs") or [])
    copies = v.get("copies") or []
    has_files = bool(v.get("files"))
    cols = 4 + len(copies) + (1 if has_files else 0)
    head = ("<thead><tr><th>rank</th><th class=num title='Type a score of your own and press Set (or Enter)'>score"
            "</th><th class=lsrc>score from</th>"
            + "".join(f"<th class='num lcopy'>Score in the {_e(c)} copy</th>" for c, _ in copies)
            + ("<th class=num>files</th>" if has_files else "")
            + "<th>move</th></tr></thead>")
    out = [f"<div class=lscroll><table class=lgrid data-oa=ladder>{head}<tbody>"]
    prev = None
    for r in rows:
        sc = r["after"] if r.get("after") is not None else r["score"]
        while cuts and isinstance(sc, int) and sc < cuts[0]["at"]:
            out.append(_ladder_cut_row(cuts.pop(0), v, cols))
        changed = r.get("new") or r.get("gone") or (r.get("after") is not None and r["after"] != r["score"])
        src_key, src = r.get("src") or ("", "")
        src_cls = " lsrc-" + re.sub(r"[^a-z]", "", src_key) if src_key else ""
        moved_src = r.get("src_was") and r.get("src_was") != r.get("src")
        tie = isinstance(sc, int) and sc == prev and not r.get("gone")
        prev = sc if not r.get("gone") else prev
        name = f"<b>{_e(r['name'])}</b>"
        if r["kind"] in ("rank", "x264") and r.get("cf"):
            name = f"<a class=rkn href='{_e(page_url('/tiers', lib=v['library'], q=r['cf']))}' " \
                   f"title='Its groups on Ranks'>{name}</a>"
        if r["kind"] == "rank" and r.get("groups"):
            name = name.replace(" title='Its groups on Ranks'>",
                                f" title='Its {_e(plural(r['groups'], 'group'))} on Ranks'>", 1)
        # the score: a box to type your own (the staged score in it), else the number; "now N" when staged differs
        form = _ladder_score_form(r, v, sc)
        if r.get("gone"):
            score = f"<s>{_e(fmt_n(r['score']))}</s> <span class='pill p-run'>goes</span>"
        else:
            score = form or _e(fmt_n(sc))
            if changed:
                # round 2 (S03-12): under the box, so the box keeps its place on a staged row
                score += (" <span class=lnow>new</span>" if r.get("new") else
                          f" <span class=lnow title='Its score today'>now {_e(fmt_n(r['score']))}</span>")
        lvl = " <span class=llvl title='Same score as the row above: neither replaces the other'>= level</span>" \
            if tie and src_key != "with" else ""                # "level with X" says it already
        src_html = _e(src) + (" <span class='pill p-run'>staged</span>" if moved_src else "")
        gin = [g for g, t in v.get("moves") or () if t == r.get("key") and r["kind"] in ("rank", "x264")]
        if gin:
            # 1.1.2 (R21-03): a staged group move shows on the rank that receives it
            src_html += "".join(f" <span class='pill p-run'>+{_e(g)} (staged)</span>" for g in gin[:4]) + \
                (f" <span class=mut>+{len(gin) - 4} more</span>" if len(gin) > 4 else "")
        copy_cells = "".join(f"<td class='num lcopy' data-label='Score in the {_e(c)} copy'>"
                             f"{_ladder_copy_cell(r, col)}</td>" for c, col in copies)
        attrs = (f" id='{_e(ladder_row_id(r.get('key') or r['cf']))}' data-score={_int(sc)} "
                 f"data-name='{_e(r['name'])}'" + (" class=lstaged" if changed or moved_src else ""))
        # round 2 (S03-07): data-label: each cell's heading on a narrow screen, where the rows stack
        out.append(f"<tr{attrs}><td class=lname>{name}</td><td class='num lsc' data-label=score>{score}</td>"
                   f"<td class='lsrc{src_cls}' data-label='score from'>{src_html}{lvl}</td>{copy_cells}"
                   + (f"<td class='num lfl' data-label=files>{_ladder_files_cell(r, v)}</td>" if has_files else "")
                   + f"<td class=lact>{_ladder_controls(r, v)}</td></tr>")
        fr = v.get("flash_row")
        if fr and fr[0] == ladder_row_id(r.get("key") or r["cf"]):
            # round 2 (S03-15): the result of a press on this row, right under it
            out.append(f"<tr class=lflash><td colspan={cols}>{fr[1]}</td></tr>")
    for c in cuts:
        out.append(_ladder_cut_row(c, v, cols))
    out.append("</tbody></table></div>")
    if copies:
        # 1.1.2 layout check: shown only where the copy columns fold away (a column 721 to 1,100 px wide, CSS)
        out.append(f"<p class='mut lcopyhint'>Each copy's scores ({_e(' and '.join(c for c, _ in copies))}) show on a "
                   "wider window.</p>")
    out.append(_ladder_copy_note(v))
    return "".join(out)


def _ladder_adds(v):
    """the formats that add to a rank's score in this library, one line each, with Keep or Stop scoring for one this
    tool didn't build (FMTKEEP_POST, back=ladder)"""
    rows = [r for r in v.get("own_add") or [] if isinstance(r, dict) and r.get("name")]
    if not rows:
        # round 2 (S12-N1): the formats this tool didn't build come from the last plan's read
        return ("" if v.get("planned") else "<p class='mut ladd0'>Your other formats show here after the next plan "
                "reads them.</p>")
    lib = v["library"]
    lis = []
    for r in rows:
        ps = [p for p in r.get("profiles") or [] if isinstance(p, (list, tuple)) and len(p) == 2]
        pts = ", ".join(f"{signed_n(p[1])} in {p[0]}" for p in ps[:4])
        btn = ""
        if r.get("from") in ("kept", "later"):
            f = {"instance": lib, "name": r["name"], "back": LADDER_BACK}
            if r.get("from") == "later":
                btn += post_form(FMTKEEP_POST, dict(f, choice="keep"), "Keep scoring", "small",
                                 aria=f"Keep scoring {r['name']} in {lib}")
            btn += post_form(FMTKEEP_POST, dict(f, choice="zero"), "Stop scoring", "small",
                             aria=f"Stop scoring {r['name']} in {lib}")
        lis.append(f"<li><b>{_e(r['name'])}</b> <span class=mut>{_e(pts)} · "
                   f"{_e(ORGANIZE_OWN_ADD_FROM.get(r.get('from'), ''))}</span> {btn}</li>")
    # round 2 (S10-03): Organize's heading (one constant), and LQ spelled out once
    lq = any("LQ" in str(r.get("name")) for r in rows)
    return (f"<section class=ladds id=ladd><h2>{OWN_ADD_HEADING}</h2>"
            "<p class=mut>A release that matches one scores its rank plus or minus these points"
            + (" (LQ = low quality)" if lq else "") + f".</p><ul class=ladd>{''.join(lis)}</ul></section>")


def _ladder_staged(v):
    """the staged changes, every library, this one first: each with its own Unstage (/changes/remove, back here), and
    one link on to Changes to plan them"""
    lib = v.get("library")
    edits = v.get("edits") or []
    if not edits:
        return ("<aside class=lstagedp aria-label='Staged changes'><h2>Staged</h2><p class=mut>Nothing staged yet. Each "
                "move or score you set here waits in this list until you plan and Apply it on Changes.</p></aside>")
    groups = collections.OrderedDict()
    for x in sorted(edits, key=lambda x: (x[1] != lib, x[1] or "~", x[0])):
        # (index, library, words[, digest]): an older view without the digest still unstages by index
        groups.setdefault(x[1] or "", []).append((x[0], x[2], x[3] if len(x) > 3 else ""))
    out = [f"<aside class=lstagedp aria-label='Staged changes'><h2>Staged <span class=lbadge>{len(edits)}</span></h2>"]
    for inst, items in groups.items():
        out.append(f"<h3>{_e(inst or 'every library')}</h3><ul>")
        for i, words, dg in items:
            w = re.sub(r" \((?:[a-z_, ]*)?(?:instances|overlay|rank-moves)\.json\)\s*\Z", "", str(words))
            if inst and w.startswith(inst + ": "):
                w = w[len(inst) + 2:]
            out.append(f"<li><span>{_e(w[:200])}</span>"
                       + post_form("/changes/remove", dict({"index": i, "back": LADDER_BACK, "lib": lib or ""},
                                                           **({"digest": dg} if dg else {})), "Unstage",
                                   "small", aria=f"Unstage: {w[:80]}") + "</li>")
        out.append("</ul>")
    out.append(f"<div class=lrun>{staged_run_plan_html()}</div><p class=mut>Nothing reaches Radarr or Sonarr until you plan and "
               "Apply on Changes.</p></aside>")
    return "".join(out)


def render_ladder(v, note="", err="", row=None):
    """/ladder (1.1.2 preview): one Managed library's whole ladder on one page, its staged changes beside it. row: the
    row a press came back to (ladder_dest's row=): its result shows under that row, else at the top"""
    lib = (v or {}).get("library")
    rid = "lr-" + row if isinstance(row, str) and LADDER_ROW_RX.match(row) else ""
    at_row = bool(rid and (note or err) and any(ladder_row_id(r.get("key") or r.get("cf")) == rid
                                                for r in (v or {}).get("rows") or () if isinstance(r, dict)))
    out = [] if at_row else [flash_html(note, err)]
    if at_row:
        v = dict(v, flash_row=(rid, flash_html(note, err)))
    if not lib:
        out.append("<section class=empty><h2>No Managed library yet</h2><p>The ladder shows one Managed library. Make "
                   "one Managed on <a href='/settings?tab=libraries'>Settings → Libraries</a>.</p></section>")
        return page(LADDER_TITLE, "".join(out), current=LADDER_PATH)
    out.append(f"<p class=llead><span class='pill p-mut'>preview</span> <b>{_e(lib)}</b>'s ranks, best first. Move a "
               "row (drag, ▲▼ or move to…) or type its score: each press joins the Staged list, and nothing reaches "
               f"{_e(arr_word(lib))} until you plan and Apply.</p>")
    out.append(_ladder_chips(v))
    if v.get("stage_error"):
        out.append(f"<section class=warn><p>The staged changes can't be shown: {_e(v['stage_error'])}</p></section>")
    main = [_ladder_band(v)]
    fl = v.get("files")
    if fl is None:
        main.append(f"<p class='mut lfiles'><a href='{_e(page_url(LADDER_PATH, lib=lib, files=1))}'>Count files</a> "
                    "on each rank: it reads the last library audit once, in the background, in a few seconds. The page "
                    "updates by itself.</p>")
    elif fl.get("count_error"):
        main.append(f"<section class=warn><p>File counts failed: {_e(fl['count_error'])}. They are tried again on a "
                    "later visit.</p></section>")
    elif fl.get("now_counting"):
        main.append(f"<p class='mut lfiles'>{_e(organize_now_counting_words(fl.get('now_stale')))}</p>")
    elif fl.get("counting"):
        main.append(f"<p class='mut lfiles'>{_e(ORGANIZE_COUNTING_WORDS)}</p>")
    elif not fl.get("total"):
        main.append("<p class='mut lfiles'>No file counts: the last library audit has no files for this library.</p>")
    else:
        main.append(f"<p class='mut lfiles'>{_e(plural(fl['total'], 'file'))} counted from the last library audit"
                    + (f" ({_e(fl['at'])})" if fl.get("at") else "") + ", scored as today.</p>")
    main.append(_ladder_table(v))
    main.append(_ladder_adds(v))
    main.append(help_list([], more=[
        f"A release replaces a file only when it scores at least {fmt_n(v.get('gap'))} more, and only below the line "
        "where upgrades stop.",
        "▲ and ▼ go one place. Move to… picks any place in the list. With page script on, drag a row's grip (⠿), or "
        "focus the grip and use Space and the arrow keys.",
        "Typing a score gives that rank a score of your own and takes its place off. Leave it blank to put the rank "
        "back in its place.",
        "Score from: default, placed at the top or level with another rank, your score, or your own "
        "rank. = level marks a row with the same score as the one above it.",
        "The until score, minimum and step come from your config's thresholds and are set in the config file for "
        "now.",
        "Your own ranks are added, changed and removed on Organize (Edit)."]))
    out.append(f"<div class=ledit><div class=lmain>{''.join(main)}</div>{_ladder_staged(v)}</div>")
    counting = bool(fl and fl.get("counting") and not fl.get("count_error"))
    return page(LADDER_TITLE, "".join(out), current=LADDER_PATH, refresh=ORGANIZE_REFRESH_S if counting else False)
