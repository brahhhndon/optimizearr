# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= invariants
def score_profiles_hint(name, profiles):
    """what to type when no profile carries scores (a fresh Radarr/Sonarr): name the profiles its titles use"""
    names = [p.get("name") for p in profiles or [] if p.get("name") and variant_of(p["name"]) is None]
    eg = next((n for n in names if "1080" in n), names[0] if names else "HD-1080p")
    return (f"Name the profile(s) your titles use in instances.{name}.score_profiles in the config, e.g. "
            f"\"score_profiles\": [{json.dumps(eg)}]. Its profiles: "
            + (", ".join(repr(n) for n in names[:12]) + (" …" if len(names) > 12 else "") if names else "none"))


def invariants(model, name, R, cfs, profiles, qdefs_before=None, qdefs_after=None, ops=None, profiles_before=None):
    """-> list of failure strings. cfs/profiles = the state to check (desired-after-plan or live). profiles_before:
    the profiles before the plan/apply, for the never-lower-a-size-floor check on Sonarr 5's per-profile sizes."""
    model = library_model(model, name)          # the library's own rank moves (rank-moves.json schema 2)
    fails = []
    if model.protected(name):
        if ops and count_ops(ops):
            fails.append(f"{name}: protected instance has {count_ops(ops)} planned writes")
        return fails
    cfg = model.inst(name)
    app = cfg["app"]
    fails += profile_settings_invariants(model, name, R, profiles)
    # 1.1.3: a 4K profile nobody picked is left alone (left_out_4k), so none of the promises below are about it; nor
    # (1.2.8) about one of delete_profiles that stays because a title uses it
    profiles = [p for p in profiles or [] if not left_out_4k(cfg, p) and p.get("name") not in R["delete_profiles"]]
    set_here, built = ours_here(model, name, R, profiles)
    # every "in every scored profile" check below passes vacuously when no profile carries a score: then the
    # -10000 blocks score 0 and nothing ranks, so verify must not pass (it unlocks sweep --apply)
    if not any(any(fi.get("score") for fi in p.get("formatItems") or []) for p in profiles or []):
        named = [n for n in cfg.get("score_profiles") or [] if any(p.get("name") == n for p in profiles or [])]
        fails.append(f"{name}: no quality profile carries format scores. " + (
            f"score_profiles names {', '.join(repr(n) for n in named)}: run plan, then apply, to score "
            f"{'it' if len(named) == 1 else 'them'}" if named else score_profiles_hint(name, profiles)))
    # a one-rank tier move must be an upgrade: the minimum upgrade step stays at or below the gap between adjacent
    # levels (the best score of the lower level -> the worst score of the next). The arr upgrades when new - current
    # >= minUpgradeFormatScore, so a gap exactly the step still upgrades (1.1.2: was refused, off by one).
    # 1.1.1: on the library's effective scores (its overrides and rank places), MeGusta and the compact ranks included
    mu = (R.get("thresholds") or {}).get("minUpgradeFormatScore")
    gaps = [g for g in x265_level_gaps(x265_levels(model, name, R)) if g["gap"] > 0]
    if isinstance(mu, int) and gaps:
        g = min(gaps, key=lambda x: x["gap"])
        if mu > g["gap"]:
            fails.append(f"{name}: minUpgradeFormatScore {mu} is over the tier gap {g['gap']} ({g['lower_name']} "
                         f"-> {g['upper_name']}): that one-tier move would not upgrade")
    for c in R["cfs"].values():                # Profilarr #1070: a size condition with max 0 never matches
        for sp in c["specifications"]:
            if sp.get("implementation") == "SizeSpecification" and not sp.get("negate") and \
                    fval(sp, "max") is not None and fval(sp, "max") <= 0:
                fails.append(f"{name}: format '{c['name']}' has a size condition with max {fval(sp, 'max')}")
    by = {c["name"]: c for c in cfs}
    pscore = lambda p, n: next((fi["score"] for fi in p["formatItems"] if fi["name"] == n), None)
    for p in profiles:
        v = variant_of(p["name"]) if p.get("id") in set_here else None         # 1.2.8: else unmanaged_notes says it
        if v == "Lossless":
            for t in model.d["variants"]["Lossless"]["zero_tiers"]:
                cf = R["tier_cf"].get(t)
                if cf and pscore(p, cf) not in (0, None):
                    fails.append(f"{name}: '{p['name']}' {cf} = {pscore(p, cf)} (must be 0)")
        if v == "Efficient":
            for cf, want in Builder(model, name).variant_scores(R, "Efficient")[0].items():
                if cf in by and pscore(p, cf) != want:
                    fails.append(f"{name}: '{p['name']}' {cf} = {pscore(p, cf)} (must be {want})")
            # 1.1.1: the library's own Efficient until (Tier 7's score there), not a fixed 2200
            want_cut = Builder(model, name).variant_scores(R, "Efficient")[1].get("cutoffFormatScore")
            if want_cut is not None and p.get("cutoffFormatScore") != want_cut:
                fails.append(f"{name}: '{p['name']}' cutoff {p.get('cutoffFormatScore')} (must be {want_cut})")
        if v in (R.get("styles") or ()):
            # one of the owner's styles (1.1.1): its copy carries the style's scores and until score
            ssc, sth, _ = Builder(model, name).variant_scores(R, v)
            for cf, want in ssc.items():
                if cf in by and pscore(p, cf) != want:
                    fails.append(f"{name}: '{p['name']}' {cf} = {pscore(p, cf)} (style {v}: must be {want})")
            want_cut = dict(R.get("thresholds") or {}, **sth).get("cutoffFormatScore")
            if want_cut is not None and p.get("cutoffFormatScore") != want_cut:
                fails.append(f"{name}: '{p['name']}' cutoff {p.get('cutoffFormatScore')} (style {v}: must be "
                             f"{want_cut})")
        if v == "Keep" and p.get("upgradeAllowed") is not False:
            fails.append(f"{name}: '{p['name']}' upgrades are on (Keep must have upgrades off)")
        if plan_turns_upgrades_on(R, p.get("name")) and p.get("upgradeAllowed") is False:
            fails.append(f"{name}: '{p['name']}' has Upgrades Allowed off, so the upgrade search can't replace its "
                         "files (plan turns it on: run plan, then apply)")
    if R["mode"] == "tiered" and cfg.get("large264", True):
        for n in ("Large x264 (legacy import)", "Large x264 (other group)"):
            c = by.get(n)
            if not c:
                fails.append(f"{name}: '{n}' missing")
                continue
            sz = next((s for s in c["specifications"] if s["implementation"] == "SizeSpecification"), None)
            if not sz or fval(sz, "min") != model.d["large264"][app]["min"]:
                fails.append(f"{name}: '{n}' size min {fval(sz, 'min') if sz else None} "
                             f"(must be {model.d['large264'][app]['min']})")
            if app == "sonarr" and not any(s["name"] == "Not a season pack" for s in c["specifications"]):
                fails.append(f"{name}: '{n}' lacks the season-pack exclusion")
        t2 = by.get("x264 Tier 2")
        if t2 is not None:
            have = {s["name"].lower() for s in t2["specifications"]}
            miss = [g for g in model.d["x264_groups"]["extra_t2"] if g.lower() not in have]
            if miss:
                fails.append(f"{name}: x264 Tier 2 lacks {miss[:5]}{'...' if len(miss) > 5 else ''}")
        # no x264-family format may match an x265 title
        for t, hit in x264_name_hits([c for c in cfs if c["name"] in built], app):
            fails.append(f"{name}: x264 formats {sorted(hit)} match the x265 title '{t}'")
    if R["mode"] == "addon":
        if R.get("pack"):
            fails += pack_invariants(model, name, R, profiles)
        for n, want in R["scores"].items():
            sc = [pscore(p, n) for p in profiles if any(fi["score"] for fi in p["formatItems"])]
            if (n not in by and n in R["cfs"]) or (n in by and any(x != want for x in sc)):
                fails.append(f"{name}: '{n}' missing or not {want} in every scored profile")
        return fails
    f = cfg.get("features", {})
    if f.get("hq_label") and R["mode"] == "tiered":
        hq = model.d["legacy_labels"]["legacy264hq"][0]
        want = Builder(model, name).scores()["legacy264hq"]
        sc = [pscore(p, hq) for p in profiles if any(fi["score"] for fi in p["formatItems"])]
        if hq not in by or any(x != want for x in sc):
            fails.append(f"{name}: '{hq}' missing or not {want} in every scored profile")
    eff = Builder(model, name).scores()          # the library's own scores: its score_overrides are the desired state
    if f.get("season_pack_bonus") and app == "sonarr":
        sc = [pscore(p, "Season pack (prefer)") for p in profiles if any(fi["score"] for fi in p["formatItems"])]
        if any(x != eff["season_pack"] for x in sc):
            fails.append(f"{name}: Season pack (prefer) scores {sorted(set(map(str, sc)))} (must be "
                         f"{eff['season_pack']})")
    if f.get("language_blocks"):
        for n, k in (("Polish voice-over (block)", "polish_block"), ("Language code tag (not original)",
                                                                      "lang_code_block"),
                     ("AI dub (block)", "ai_dub_block")):
            sc = [pscore(p, n) for p in profiles if any(fi["score"] for fi in p["formatItems"])]
            if n not in by or any(x != eff[k] for x in sc):
                fails.append(f"{name}: '{n}' missing or not {eff[k]} in every scored profile")
    if qdefs_before is not None and qdefs_after is not None:
        before = {q["quality"]["name"]: q.get("minSize") or 0 for q in qdefs_before}
        for q in qdefs_after:
            lowered_ok = (model.decision("size_floor_exact") and R.get("size_floor") and
                          q["quality"]["name"] in R["size_floor"]["names"] and
                          (q.get("minSize") or 0) == R["size_floor"]["min"]) or \
                (_qs_declared_min(R, q["quality"]["name"]) and
                 _qs_eq(q.get("minSize"), R["quality_sizes"][q["quality"]["name"]]["min"]))
            if (q.get("minSize") or 0) < before.get(q["quality"]["name"], 0) and not lowered_ok:
                fails.append(f"{name}: size floor for {q['quality']['name']} would be lowered")
    fails += profile_size_invariants(model, name, R, profiles, profiles_before)
    if R["mode"] == "tiered":
        fails += tiered_score_invariants(model, name, R)
    return fails


def bonus_stack(R, season_pack=True):
    """the most the small bonuses can add to one release: edition, the highest repack, the source bonus (Bluray, or a
    streaming service), lossless and surround audio, the Criterion Collection and the season-pack bonus"""
    S = R["scores"]
    g = lambda *ns: max([S.get(n, 0) for n in ns] + [0])
    bluray = g(*X265_BLURAY_CFS) + g("Audio lossless")
    web = g("Streaming service (top)", "Streaming service (good)", "Streaming service") + \
        g("Streaming service: MA (below 2160p)")
    # the owner's custom_formats count as bonuses too: together they must stay under the tier gap like the others
    own = sum(max(S.get(n, 0), 0) for n in R.get("user_cfs") or [])
    return g("Preferred edition") + g("Repack or proper", "Repack v2", "Repack v3") + max(bluray, web) + \
        g("Audio surround") + g("Criterion Collection") + (g("Season pack (prefer)") if season_pack else 0) + own


def cf_score_headroom(model, name, R=None, fmt=None):
    """the highest score one of the owner's own custom formats (fmt, by name: its current score is left out) can
    have in tiered library `name` and still keep tiered_score_invariants' promises: every bonus together stays
    under the x265 tier gap, an unknown group's fully stacked x264 release stays under every listed one (I4, the
    smaller room wins), and a block stays a block under the best tier plus every bonus. None where no such
    limit applies (not a tiered library). A library whose rank scores are overridden on purpose keeps only the block
    limit. Can be 0 or less: then no positive score fits."""
    model = library_model(model, name)          # the library's own rank moves (rank-moves.json schema 2)
    cfg = model.inst(name) or {}
    if cfg.get("mode") != "tiered":
        return None
    R = R or Builder(model, name).build()
    S, th, d = R["scores"], R.get("thresholds") or {}, model.d
    eff = Builder(model, name).scores()
    own = max(S.get(fmt, 0), 0) if fmt and fmt in (R.get("user_cfs") or ()) else 0
    stack = bonus_stack(R) - own
    floor = th.get("minFormatScore", 0)
    x264 = [d["x264_tier_cf"][g] for g in ("t1", "t2", "t3")] + ["Large x264 (other group)"]
    top = max([S[c] for c in R["tier_cf"].values() if c in S] + [S[n] for n in x264 if n in S] +
              [S[c] for c in R.get("custom_cf") or () if c in S] + [0])
    # a gap next to a level the owner scored on purpose (score_overrides: a compressed ladder) skips the gap rule, as
    # tiered_score_invariants does; the block rule still holds there, so its limit still applies
    gaps = [g["gap"] for g in x265_level_gaps(x265_levels(model, name, R)) if not g["own"]]
    lims = [min(gaps) - 1 - stack] if gaps else []
    lims += [floor - 1 - eff[k] - top - stack for k, v in d["scores"].items() if v <= -10000 and k in eff]
    # 1.0.9 (I4): every own format together stays under the room between an unknown group's fully stacked x264
    # release and the lowest listed one (Tier 3 Hulu stereo); skipped where I4 is (t1/t2/t3 set by the library)
    room = x264_unknown_room(model, name, R, eff)
    if room:
        others = sum(max(S.get(n, 0), 0) for n in R.get("user_cfs") or []) - own
        lims.append(room[1] - 1 - room[0] - others)
    return min(lims) if lims else None


def own_format_room(model, name, foreign=None):
    """1.1.0 (backlog 29), read-only: the room a Managed library leaves for the owner's own formats, and which of them
    use it. room: what every own format together may add (cf_score_headroom with none of them counted; the smallest
    of the x265 tier gap, the unknown-group x264 room (I4) and the block limit, less the ladder's own bonuses);
    formats: each own format with a positive score, from the config (custom_formats: plan and verify hold them to
    the room) or only in the arr (foreign: plan's foreign_scored rows, its highest score in a scored profile; nothing
    holds those, so the page says when they pass it). A format only for a few titles (few_titles) is listed but left
    out of used: no other title's release gets its points. left: room less used. None where no limit applies (not a
    Managed library) or the config doesn't build. own_room_verdict says what it means"""
    try:
        if (model.inst(name) or {}).get("mode") != "tiered":
            return None
        R = Builder(library_model(model, name), name).build()
        left = cf_score_headroom(model, name, R)
    except (Abort, KeyError, TypeError, ValueError):
        return None
    if left is None:
        return None
    S = R["scores"]
    rows = [{"name": n, "score": S[n], "from": "config"} for n in R.get("user_cfs") or ()
            if isinstance(S.get(n), int) and S[n] > 0]
    room = left + sum(r["score"] for r in rows)
    for f in foreign or ():
        if not isinstance(f, dict) or not f.get("name") or f.get("zeroed"):
            continue
        sc = [p[1] for p in f.get("profiles") or () if isinstance(p, (list, tuple)) and len(p) == 2
              and isinstance(p[1], int)]
        if sc and max(sc) > 0:
            rec = own_format_recommend(f)
            rows.append({"name": str(f["name"]), "score": max(sc), "from": "arr", "kept": f.get("kept") is True,
                         "few_titles": f.get("few_titles") is True, "rec": rec[0], "why": rec[1],
                         "holds": f["holds"] if isinstance(f.get("holds"), int) else None})
    rows.sort(key=lambda r: (-r["score"], r["name"].lower()))
    used = sum(r["score"] for r in rows if not r.get("few_titles"))
    return {"room": room, "used": used, "left": room - used, "formats": rows}


X265_UNLISTED = "Zzqx"           # a group no list holds: a format that matches it goes by the codec, not the group


def _x265_samples(app, source, group, codec="x265"):
    """made-up release names for one source and group, in the two shapes the x265 groups use"""
    when = "2020" if app == "radarr" else "S01E01"
    out = [f"Sample.Film.{when}.1080p.{source}.{codec}-{group}",
           f"Sample Film {when} (1080p {source} {codec} {'HEVC 10bit ' if codec == 'x265' else ''}AAC 5.1 {group})"]
    return out + ([f"Sample.Film.{when}.1080p.WEB-DL.DDP5.1.{'H.265' if codec == 'x265' else 'H.264'}-{group}"]
                  if source == "WEB-DL" else [])


def x265_blocked(model, name, app, R, cf, score):
    """1.1.3 (U4-02), read-only: does a format this tool didn't build, at this negative score, cancel the x265 ranks of a
    Managed library (TRaSH's "x265 (HD)" at -10000)? Worked out from what it matches: made-up x265 releases, one per
    rank, scored as the arr would. -> {"refused": ranks whose releases fall under the minimum, "ranks": ranks whose
    points it takes away, "of": all of them}, or None: it doesn't go by x265, or most ranks still count and none is
    refused"""
    if R.get("mode") != "tiered" or not isinstance(cf, dict) or not isinstance(score, int) or score >= 0:
        return None
    own = [cf]
    hit = lambda t: bool(evaluate(own, t, app, size_gib=2))      # noqa: E731
    if not any(hit(a) and not hit(b) for src in ("BluRay", "WEB-DL", "WEBRip")
               for a, b in zip(_x265_samples(app, src, X265_UNLISTED), _x265_samples(app, src, X265_UNLISTED, "x264"))):
        return None
    tiers = library_model(model, name).d.get("x265_tiers") or {}
    ladder, S = list(R["cfs"].values()), R["scores"]
    floor = R["thresholds"].get("minFormatScore")
    floor = floor if isinstance(floor, int) else 0
    refused = gone = of = 0
    for t, rank in R["tier_cf"].items():
        pts = S.get(rank)
        if not isinstance(pts, int) or pts <= 0:
            continue
        of += 1
        td = tiers.get(t) if isinstance(tiers.get(t), dict) else {}
        src = {"web": "WEB-DL", "bluray": "BluRay"}.get(td.get("source"), "BluRay")
        names = [g for g in td.get("names") or [] if isinstance(g, str)][:2] or [X265_UNLISTED]
        rows = [x for g in names for x in _x265_samples(app, src, g) if hit(x)]
        if not rows:
            continue
        gone += score <= -pts
        totals = [sum(S.get(c, 0) for c in evaluate(ladder, x, app, size_gib=2)) for x in rows]
        refused += max(totals + [pts]) + score < floor
    return {"refused": refused, "ranks": gone, "of": of} if of and (refused or gone * 2 >= of) else None


def x265_blocked_words(row, app):
    """the one sentence plan and verify print for a format with x265_blocked, or None. row: a foreign_scored row"""
    x = row.get("x265") if isinstance(row, dict) else None
    if not isinstance(x, dict) or row.get("zeroed"):
        return None
    arr = "Radarr" if app == "radarr" else "Sonarr"
    neg = [(p, s) for p, s in row.get("profiles") or [] if isinstance(s, int) and s < 0]
    low = min([s for _p, s in neg] or [0])
    where = ", ".join(f"'{p}'" for p, _s in neg[:3]) + (f" and {len(neg) - 3} more" if len(neg) > 3 else "")
    what = (f"{arr} grabs no x265 release there" if x.get("refused") == x.get("of") else
            f"{arr} refuses the x265 releases of {x['refused']} of the {x['of']} x265 ranks there" if x.get("refused") else
            f"it takes away the points of {x['ranks']} of the {x['of']} x265 ranks there")
    return (f"your format '{row['name']}' scores {low} in {where}, so {what}. Set it to 0: Stop scoring it on Changes "
            "to apply, or do it in the profile")


# names of TRaSH formats that rank release groups or codecs: what a plan from before 1.0.4 (no conditions in it) is
# judged by
FMT_LADDER_RX = re.compile(r"\btier\b|x26[45]|h\.?26[45]|hevc|\bhq\b", re.I)
FMT_PATTERN_RX = re.compile(r"[\\(\[{|^$*+?]")      # a title match written as a regex, not a plain name


def fmt_conds(f):
    return [str(c) for c in f.get("conds") or [] if isinstance(c, str)][:4] if isinstance(f.get("conds"), list) else []


def fmt_blocks_x265(f):
    """1.1.3 (U4-02): does this format stop x265 releases (TRaSH's "x265 (HD)" at -10000)? The plan works it out
    (x265_blocked). A plan from before 1.1.3 has no word on it: then an unscoped x265 format at -5000 or lower"""
    if isinstance(f.get("x265"), dict):
        return True
    return f.get("kind") == "codec" and any(c.startswith("codec x265") for c in fmt_conds(f)) and any(
        isinstance(p, list) and len(p) == 2 and isinstance(p[1], int) and p[1] <= -5000 for p in f.get("profiles") or [])


def own_format_recommend(f):
    """one format this tool didn't build -> (the recommended choice, keep | zero; why, in a few words). Read from
    what it matches (the plan's kind and conds); a plan without them is judged from the name, and says so"""
    scores = [p[1] for p in f.get("profiles") or [] if isinstance(p, list) and len(p) == 2
              and isinstance(p[1], int) and not isinstance(p[1], bool)]
    if scores and fmt_blocks_x265(f):
        x = f.get("x265") if isinstance(f.get("x265"), dict) else {}
        refused, of = [x[k] if isinstance(x.get(k), int) else 0 for k in ("refused", "of")]
        some = refused if refused < of else 0
        return "zero", (("it takes away the points of most x265 ranks, so they no longer count"
                         if x and not refused else
                         f"it refuses the x265 releases of {some} of {of} x265 ranks" if some else
                         "it refuses x265, so no x265 release is ever grabbed")
                        + "; this tool ranks x265 first, so the two work against each other")
    if scores and all(s < 0 for s in scores):
        return "keep", "it pushes these releases down, and this tool's rankings don't block them"
    kind = f.get("kind")
    conds = fmt_conds(f)
    plain = [re.sub(r" \(required\)\Z", "", c) for c in conds if not c.startswith("not ")]
    if kind == "scoped":
        titles = [c[len("title matches "):] for c in plain if c.startswith("title matches ")][:2]
        # 1.1.2 (F4-04): a pattern (a regex) stays under the row's Details, never in its sentence
        titles = [t for t in titles if not FMT_PATTERN_RX.search(t)]
        return "keep", (f"it only applies to titles matching {' and '.join(titles)}: your own pick for those" if titles
                        else "it only applies to some titles (its pattern is under Details): your own pick for those")
    if kind in ("groups", "codec"):
        what = "release groups" if kind == "groups" else "codecs"
        return "zero", f"it ranks {what}, which this tool's rank formats already do, so a match is counted twice"
    if kind == "other":
        return "keep", ("it adds points for something this tool doesn't rank"
                        + (f" ({', '.join(plain[:2])})" if plain else ""))
    if FMT_LADDER_RX.search(str(f.get("name") or "")):
        return "zero", ("judged from its name only: names like this usually rank codecs or groups, which this "
                        "tool's rank formats already do")
    return "keep", "judged from its name only: it doesn't look like a codec or group ranking"


OWN_CHOICE_WORDS = {"keep": "keep it scored as it is", "zero": "stop scoring it"}


def own_room_verdict(r):
    """1.1.3 (CHG-1), read-only: what own_format_room's numbers mean, the one answer Changes, Profiles, doctor and
    verify give: {"warn", "over", "open", "kept", "few"}. few: formats only for a few titles (not in the sum); kept:
    the ones only in the arr the owner decided to keep (his choice: a quiet note, never a warning); open: the ones
    with no choice yet. warn: past the room with an open one among them. Formats of the config alone past the room
    fail plan and verify by themselves (tiered_score_invariants), so they never need a warning here"""
    r = r if isinstance(r, dict) else {}
    left = r.get("left") if isinstance(r.get("left"), int) else 0
    fs = [f for f in r.get("formats") or () if isinstance(f, dict) and f.get("name")]
    arr = [f for f in fs if f.get("from") == "arr"]
    few = [f for f in arr if f.get("few_titles") is True]
    kept = [f for f in arr if f.get("kept") is True and f not in few]
    open_ = [f for f in arr if f not in few and f not in kept]
    return {"warn": left < 0 and bool(open_), "over": max(0, -left), "open": open_, "kept": kept, "few": few}


def own_stop_words(f, who="it"):
    """what Stop scoring one format would do to the files on disk, in words (holds: own_holds_count)"""
    k, head = f.get("holds"), f"if you stop scoring {who}, "
    if not isinstance(k, int) or isinstance(k, bool):
        return head + ("some files may fall under the score where upgrades stop: how many isn't known (it needs the "
                       "Library audit, then a new plan)")
    if not k:
        return head + "no file falls under the score where upgrades stop"
    return head + (f"{k:,} file{'' if k == 1 else 's'} fall{'s' if k == 1 else ''} under the score where upgrades stop, "
                   f"so upgrades start on {'it' if k == 1 else 'them'}")


OWN_ROOM_LIST_MAX = 10      # formats named one a line in doctor's and verify's warning; the rest are counted


def own_room_warnings(name, r):
    """1.1.0 (decision 4b), read-only: doctor's and verify's warning lines, one fact a line, when a Managed library's
    own formats (own_format_room) go past its room and at least one of them is only in the arr (the config's own
    formats alone past the room already fail plan and verify). [] otherwise. Never a failure: nothing holds formats
    only in the arr, so this says what can happen and what to do"""
    v = own_room_verdict(r)
    if not v["warn"]:
        return []
    fs = [f for f in r.get("formats") or () if isinstance(f, dict) and f.get("name") and f not in v["few"]]
    out = [f"{name}: your own formats can add more points than this library leaves room for",
           f"{name}: room for your own formats: {r.get('room')} points together",
           f"{name}: your own formats add up to {r.get('used')} points ({-r['left']} over)"]
    for f in fs[:OWN_ROOM_LIST_MAX]:
        where = ("in the config" if f.get("from") != "arr" else "only in Radarr/Sonarr"
                 + (", kept by your choice" if f in v["kept"] else ""))
        out.append(f"{name}: '{f['name']}' adds {f.get('score')} ({where})")
    if len(fs) > OWN_ROOM_LIST_MAX:
        out.append(f"{name}: {len(fs) - OWN_ROOM_LIST_MAX} more format(s) add points too")
    out.append(f"{name}: a release could rank above one from a better rank")
    for f in v["open"][:3]:
        who = f"'{f['name']}'"
        out.append(f"{name}: decide {who}: keep it or stop scoring it on Changes, or lower its score in Radarr/Sonarr"
                   + (f" (recommended: {OWN_CHOICE_WORDS[f['rec']]})" if f.get("rec") in OWN_CHOICE_WORDS else ""))
        out.append(f"{name}: {own_stop_words(f, who)}")
    return out


def own_room_notes(name, r):
    """1.1.3 (CHG-1): doctor's and verify's plain notes (never a warning): formats the owner keeps past the room"""
    v = own_room_verdict(r)
    if v["warn"] or not v["over"] or not v["kept"]:
        return []
    return [f"{name}: you keep " + ", ".join(f"'{f['name']}' (+{f.get('score')})" for f in v["kept"][:OWN_ROOM_LIST_MAX])
            + f", past the {r.get('room')} points of room for your own formats: your choice, nothing to do"]


def x265_levels(model, name, R):
    """1.1.1: library `name`'s x265 ladder as levels on its effective scores (R: its build, score_overrides and
    rank_places in): ranks with the same score are one level, and so are ranks of one shipped rank at their shipped
    scores (MeGusta 650 and Tier 8 600: tie-breakers within a rank, data/tiers.json). A rank the library scores apart
    from the shipped data stands on its own score. The fallback (UTR) is not a level. Best first:
    [{keys, lo, hi, own, name}], own: every rank of the level carries an owner's score_overrides score"""
    model = library_model(model, name)
    d, cfg = model.d, model.inst(name) or {}
    S, shipped, tiers = R.get("scores") or {}, d.get("scores") or {}, d.get("x265_tiers") or {}
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    rows = []
    for t, c in (R.get("tier_cf") or {}).items():
        k = "tigole" if t == "hone_bluray" else t
        v = S.get(c)
        if k == "fallback" or k not in tiers or not isinstance(v, int) or isinstance(v, bool):
            continue
        rows.append({"t": t, "s": v, "rank": tiers[k].get("rank"), "shipped": v == shipped.get(k), "own": k in ov,
                     "cf": c})
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(rows):
        for j in range(i):
            b = rows[j]
            if a["s"] == b["s"] or (a["shipped"] and b["shipped"] and a["rank"] == b["rank"]):
                parent[find(i)] = find(j)
    groups = collections.OrderedDict()
    for i, r in enumerate(rows):
        groups.setdefault(find(i), []).append(r)
    out = []
    for g in groups.values():
        names = list(dict.fromkeys(r["cf"] for r in sorted(g, key=lambda r: -r["s"])))
        out.append({"keys": [r["t"] for r in g], "lo": min(r["s"] for r in g), "hi": max(r["s"] for r in g),
                    "own": all(r["own"] for r in g), "name": names[0] + (f" (+{len(names) - 1})" if len(names) > 1
                                                                          else "")})
    return sorted(out, key=lambda lv: (-lv["hi"], -lv["lo"]))


def x265_level_gaps(levels):
    """[{gap, upper_name, lower_name, own}] between each two neighboring levels (best first): the next level's lowest
    score less this one's highest. own: a level beside it is only the owner's score_overrides (their call)"""
    return [{"gap": up["lo"] - lo["hi"], "upper_name": up["name"], "lower_name": lo["name"],
             "own": up["own"] or lo["own"]} for up, lo in zip(levels, levels[1:])]


def tiered_score_invariants(model, name, R):
    """the ladder's promises on the scores a tiered library carries, its score_overrides included (packs have their
    own, pack_invariants): a block stays a block under the best tier plus every bonus, a tie-breaker stays under the
    upgrade step, and no x264 format reaches Tier 6"""
    model = library_model(model, name)          # the library's own rank moves (rank-moves.json schema 2)
    S, th, d = R["scores"], R.get("thresholds") or {}, model.d
    eff = Builder(model, name).scores()
    mu, floor = th.get("minUpgradeFormatScore", 1), th.get("minFormatScore", 0)
    stack = bonus_stack(R)
    x264 = [d["x264_tier_cf"][g] for g in ("t1", "t2", "t3")] + ["Large x264 (other group)"]
    top = max([S[c] for c in R["tier_cf"].values() if c in S] + [S[n] for n in x264 if n in S] +
              [S[c] for c in R.get("custom_cf") or () if c in S] + [0])
    fails = []
    # 1.1.1: every x265 level on the library's effective scores (its rank places count; MeGusta and the compact ranks
    # too). A gap next to a level only the owner's score_overrides make (e.g. deliberate 10-pt steps) is theirs: skipped
    gaps = [g for g in x265_level_gaps(x265_levels(model, name, R)) if not g["own"]]
    if gaps:
        g = min(gaps, key=lambda x: x["gap"])
        if g["gap"] < X265_TIER_GAP:
            fails.append(f"{name}: x265 tier gap {g['gap']} ({g['lower_name']} -> {g['upper_name']}) is under "
                         f"{X265_TIER_GAP} (tie-breakers could cross a tier)")
        if g["gap"] <= stack:
            fails.append(f"{name}: the bonus stack {stack} reaches the x265 tier gap {g['gap']} ({g['lower_name']} -> "
                         f"{g['upper_name']}): tie-breakers could lift a release over the tier above")
    for k, v in d["scores"].items():
        if v <= -10000 and k in eff and eff[k] + top + stack >= floor:
            fails.append(f"{name}: '{k}' {eff[k]} no longer blocks: the best tier ({top}) with every bonus ({stack}) "
                         f"lifts it to the minimum score {floor}")
        elif 0 < v < mu and k in eff and eff[k] >= mu:
            fails.append(f"{name}: '{k}' {eff[k]} would re-download on its own (minUpgradeFormatScore {mu}); a "
                         "tie-breaker stays under it")
    tig = R["tier_cf"].get("tigole")
    if tig in S:
        for n in x264:
            if n in S and S[n] >= S[tig]:
                fails.append(f"{name}: '{n}' {S[n]} is not below '{tig}' {S[tig]}: an x264 release would rank with "
                             "Tier 6 or above it")
    fails += x264_size_invariants(model, name, R, eff, mu)
    # 1.1.1: each of the library's own styles keeps the same promises on its own scores (its places, scores and until
    # laid on the library's); a style's copy built from Efficient is checked as Efficient is (invariants)
    b = Builder(model, name)
    for st in b.styles():
        try:
            sb, Rs = b.style_build(st)
            sm = sb.m
        except Abort as e:
            fails.append(f"{name}: style {st} doesn't build: {e}")
            continue
        fails += [f"{name}: style {st}: {f[len(name) + 2:] if f.startswith(name + ': ') else f}"
                  for f in tiered_score_invariants(sm, name, Rs)]
    return fails


RANK_NOTES_MAX = 6              # notes a library's check prints; more are counted
RANK_NOTE_TOKENS = ("DV.HDR", "3D", "GERMAN")        # words a block stops, put into the best release to see that it does

# a ranked group the shipped data blocks on purpose: (app, rank, group). verify_cases holds it to both formats
RANK_BLOCKED_ON_PURPOSE = {("radarr", "x264 Tier 3", "hhweb")}


def rank_samples(b, R):
    """[{cf, name, plain: [title], piles: {bonus: [title]}, sizes}] for each rank library b's ladder builds: made-up release
    names of its own groups that its format matches when nothing else is known (measured below, never added up by hand)"""
    app, d = b.app, b.d
    base = "Made.Up.Movie.2020" if app == "radarr" else "Made.Up.Show.S01E01"
    rows = [(R["tier_cf"].get(t), b.trusted265_groups() if t == "trusted265" else b.tier_names_of(t),
             {"bluray": ("BluRay",), "web": ("WEB-DL",)}.get(b.tier_def(t).get("source"), ("BluRay", "WEB-DL")), "x265")
            for t in b.ladder()]
    lists = b.group_lists()
    rows += [(d["x264_tier_cf"][t], lists[t], ("BluRay", "WEB-DL"), "x264") for t in ("t1", "t2", "t3")]
    rows += [(custom_tier_cf(ct["name"]), ct["groups"], ("BluRay", "WEB-DL"), "x264" if ct.get("codec") == "x264" else "x265")
             for ct in b.custom_tiers()]
    bands = d["x264_size"][app]
    sizes = (None,) + tuple(round(sum(bands[k]) / 2, 1) for k in ("small", "sweet", "big") if k in bands)
    out = []
    for cf, names, sources, codec in rows:
        if cf not in R["cfs"] or not isinstance(R["scores"].get(cf), int):
            continue
        piles = collections.OrderedDict()
        for src in sources:
            web = src != "BluRay"
            svc, audio = ("AMZN.", "DDP5.1.") if web else ("", "DTS-HD.MA.5.1.")
            for pile, cut, rep, sv, au in (("plain", "", "", "", ""), ("edition", "Remastered.", "", "", ""),
                                           ("service", "", "", svc, ""), ("audio", "", "", "", audio),
                                           ("all", "Remastered.", "REPACK3.", svc, audio)):
                if pile == "service" and not web:
                    continue
                piles.setdefault(pile, []).extend(
                    (src, f"{base}.{cut}{rep}1080p.{sv}{src}.{au}{codec}-{n}") for n in names)
        out.append({"cf": cf, "piles": piles, "sizes": sizes if codec == "x264" else (None,)})
    return out


def rank_notes(model, name, R, hits=None):
    """1.2.5, read-only: what makes no sense in a Managed library's ranking, one plain sentence each. Never a failure: verify
    prints them and nothing else reads them (tiered_score_invariants holds what must hold). Measured on made-up releases
    of every rank, scored with evaluate as the plan scores files:
    - a better rank stays above the next one whatever small bonuses that one has, and a release of it really replaces
      a file of the next one with the same bonuses (at least the minimum upgrade step);
    - two releases of one rank don't replace each other, and one small bonus doesn't make them;
    - a release gets one rank, no group of a rank is blocked, and a block stops the best release too;
    - upgrades stop at a score a release reaches, and a rank is not half under it (reached with bonuses only);
    - a last-resort group or a re-post (UTR) isn't lifted over a rank, and an old file with a legacy label isn't replaced
      by the lowest rank (1.3.0, S14-6). Looked at on the Efficient and Lossless copies too.
    The owner's own formats (user_cfs) are never matched here: a slow pattern of theirs, run on thousands of made-up names,
    could keep verify from ending. rank_note_lines says so, and the until score's note counts their points (rank_ceiling).
    hits: what earlier libraries of the same check already matched, by their formats. The library's styles come after its
    own"""
    model = library_model(model, name)
    if (model.inst(name) or {}).get("mode") != "tiered":
        return []
    b = Builder(model, name)
    ranks = rank_samples(b, R)
    own = set(R.get("user_cfs") or ())
    cfs = [c for n, c in R["cfs"].items() if n not in own]
    # formats that read the size are matched for each size, all others once a title
    sized = [c for c in cfs if any(x["implementation"] == "SizeSpecification" for x in c["specifications"])]
    names = {c["name"] for c in sized}
    preps = prepare_cfs(c for c in cfs if c["name"] not in names), prepare_cfs(sized)
    key = b.app, json.dumps([[c["name"], c["specifications"]] for c in cfs], sort_keys=True)
    hits = ({} if hits is None else hits).setdefault(key, {})
    group_seen = {}

    def match(title, size=None, file=False):
        k = (title, size, file)
        if k not in hits:
            fn = title + ".mkv" if file else None
            if (title, file) not in hits:
                hits[(title, file)] = evaluate(preps[0], title, b.app, filename=fn, group_seen=group_seen, title_seen={})
            hits[k] = hits[(title, file)] | evaluate(preps[1], title, b.app, filename=fn, size_gib=size)
        return hits[k]
    # a rank's first group that no other rank takes stands for it with every bonus; plain, each of its groups counts
    all_ranks = {r["cf"] for r in ranks}
    for r in ranks:
        good = {}
        r["odd"] = []
        for src, t in r["piles"]["plain"]:
            if src in good and src != r["piles"]["plain"][0][0]:
                continue                            # a group is looked at in one source, and one group in the other too
            got = match(t)
            if got & all_ranks != {r["cf"]}:
                if r["cf"] in got:
                    r["odd"].append((t, got))
                continue
            good.setdefault(src, t.rsplit("-", 1)[1])
            r.setdefault("all_plain", []).append((src, t))
        r["piles"] = {p: [(src, t) for src, t in ts if good.get(src) == t.rsplit("-", 1)[1]]
                      for p, ts in r["piles"].items()}
    extra, said = _rank_extras(b), set()                    # said: a copy doesn't repeat what the library's note says
    out = _rank_notes(name, R["scores"], R.get("thresholds") or {}, ranks, match, x265_levels(model, name, R), b, own) + \
        _rank_extra_notes(name, R["scores"], R.get("thresholds") or {}, ranks, extra, match, b, said)
    copies = [v for v in b.cfg.get("features", {}).get("variants") or [] if v in ("Efficient", "Lossless")]
    for st in [*copies, *(x for x in b.styles() if x not in copies)]:       # 1.3.0 (S14-6): the tool's own two copies too
        try:
            sc, th, _ = b.variant_scores(R, st)
            sb, Rs = (b, R) if st in copies else b.style_build(st)
        except Abort:                               # tiered_score_invariants says so
            continue
        Sv, thv = dict(R["scores"], **sc), dict(R.get("thresholds") or {}, **th)
        mine = _rank_notes(name, Sv, thv, ranks, match, x265_levels(sb.m, name, dict(Rs, scores=Sv)), sb, own) + \
            _rank_extra_notes(name, Sv, thv, ranks, extra, match, sb, said)
        out += [f"{name}: {'copy' if st in copies else 'style'} {st}: {x[len(name) + 2:]}" for x in mine if x not in out]
    return out


def _rank_extras(b):
    """1.3.0 (S14-6): what is no rank but has a score of its own, as made-up releases -> {"soft": [last-resort titles],
    "post": [re-posts], "legacy": [(its format, the old file's title)]}. A group "Smallest files" ranks on purpose is no last resort there"""
    base, d = "Made.Up.Movie.2020" if b.app == "radarr" else "Made.Up.Show.S01E01", b.d
    small = {str(g).lower() for g in b.small265_groups()} if b.scores().get("small265") else set()
    soft = [f"{base}.1080p.{src}.{codec}-{g}" for codec in ("x265", "x264")
            for g in [g for g in d["lq_soft"] if codec == "x264" or g.lower() not in small][:3] for src in ("BluRay", "WEB-DL")]
    labels = d.get("legacy_labels") or {}
    # Sonarr's re-post format may ask for a season pack
    post = [f"{x}.1080p.{src}.x265-{n}" for x in (base, base.replace("S01E01", "S01")) for n in b.tier_names_of("fallback")[:1]
            for src in ("BluRay", "WEB-DL")] if "fallback" in b.ladder() else []
    return {"soft": soft, "post": post, "legacy": [(labels[k][0], f"{base}.1080p.BluRay.{codec}-{labels[k][1]}")
                                     for k, codec in (("legacy265", "x265"), ("legacy264", "x264")) if k in labels]}


def _rank_extra_notes(name, S, th, ranks, extra, match, b, said):
    """rank_notes' lines for _rank_extras and the re-post rank, for one set of scores"""
    step, floor = th.get("minUpgradeFormatScore", 1), th.get("minFormatScore", 0)
    total = lambda t, file=False: sum(S.get(c) or 0 for c in match(t, None, file))
    plain = sorted(((min(total(t) for _s, t in r["piles"]["plain"]), r["piles"]["plain"][0][1], r["cf"])
                    for r in ranks if r["piles"]["plain"] and S[r["cf"]] > 0), reverse=True)     # 0: a copy leaves it out on purpose
    post, out = (b.tier_def("fallback") or {}).get("cf") if "fallback" in b.ladder() else None, []

    def lifted(t, by, what):
        """the highest rank that t is over only because of these points of its own"""
        n = total(t)
        over = next((x for x in plain if n - by <= x[0] < n and x[2] != post), None) if by > 0 and n >= floor else None
        return over and (n, f"{name}: '{t}' ({what}, {n:,} points) ranks above '{over[1]}' ({over[2]}, {over[0]:,})")
    soft = S.get("LQ groups (last resort)") or 0
    got = [x for x in (lifted(t, soft, "a last-resort group") for t in extra["soft"] if "LQ groups (last resort)" in match(t)) if x]
    out += [("soft", max(got)[1])] if got else []
    up = (S.get(post) or 0) - (b.d["scores"].get("fallback") or 0)
    got = [x for x in (lifted(t, up, "a re-post") for t in extra["post"] if post in match(t)) if x]
    out += [("post", max(got)[1])] if got else []
    low = min((x for x in plain if x[0] >= floor), default=None)
    for cf, t in extra["legacy"]:
        if low and cf in match(t, None, True) and low[0] - total(t, True) >= step:
            out.append((cf, f"{name}: an old file that has the label {t.rsplit('-', 1)[1]} ({total(t, True):,} points) is replaced "
                            f"by any rank, the lowest one too: '{low[1]}' ({low[2]}, {low[0]:,})"))
    new = [x for k, x in out if k not in said]
    said.update(k for k, _x in out)
    return new


def rank_note_lines(model, name, R, hits=None):
    """rank_notes as verify prints them: the first RANK_NOTES_MAX, then how many more. An error is a line too: a note can't
    stop the check it stands in"""
    try:
        notes = rank_notes(model, name, R, hits)
    except Exception as e:                          # noqa: BLE001
        return [f"{name}: the order of the ranks could not be looked at ({type(e).__name__})"]
    more = len(notes) - RANK_NOTES_MAX
    out = notes[:RANK_NOTES_MAX] + ([f"{name}: {more} more note{'s' if more != 1 else ''} about the order of the ranks"] if more > 0 else [])
    if notes and any(R["scores"].get(n) for n in R.get("user_cfs") or ()):
        out.append(f"{name}: the points in these notes leave out your own formats: a release one of them matches scores differently")
    return out


def rank_ceiling(ranks, S, own):
    """the most points a release of one of these ranks can have: the rank and every bonus together (bonus_stack, the owner's own
    formats with them), and an x264 one's Bluray source, size and "x264 kept" too. Rather too high than too low"""
    g = lambda ns: max([S.get(n) or 0 for n in ns] + [0])
    stack = bonus_stack({"scores": S, "user_cfs": own}) + g(["Audio lossless"])
    x264 = g(["x264 Bluray source"]) + g(n for n in S if n.startswith("x264 kept")) + \
        g([*X264_SIZE_CF.values(), X264_PACK_CF, X264_PACK_BIG_CF])
    return max((S[r["cf"]] + stack + (0 if r["sizes"] == (None,) else x264) for r in ranks), default=0)


def _rank_notes(name, S, th, ranks, match, x265, b, own=()):
    """rank_notes for one set of scores. own: the owner's own formats, which match leaves out"""
    step, floor, until = th.get("minUpgradeFormatScore", 1), th.get("minFormatScore", 0), th.get("cutoffFormatScore")
    total = lambda t, size=None, file=False: sum(S.get(c) or 0 for c in match(t, size, file))
    pts = lambda n: f"{n:,}"
    pt = lambda x: x[0]
    rel = lambda x: f"'{x[1]}'" + (f" at {x[4]} GiB" if x[4] else "")
    out, seen = [], set()

    def add(key, words):
        if key not in seen:
            seen.add(key)
            out.append(f"{name}: {words}")
    for r in ranks:
        for t, got in r["odd"]:
            two = sorted(c for c in got & {x["cf"] for x in ranks} if S.get(c))
            if len(two) > 1:
                add(("two", *two), f"'{t}' ({pts(total(t))} points) counts as {' and as '.join(two)}: a release should have one rank")
        for _src, t in r.get("all_plain") or ():
            n = total(t)
            if n < floor <= S[r["cf"]] and (b.app, r["cf"], t.rsplit("-", 1)[1].lower()) not in RANK_BLOCKED_ON_PURPOSE:
                why = min(match(t), key=lambda c: S.get(c) or 0)
                add(("blocked", r["cf"], why), f"'{t}' has the rank {r['cf']} ({pts(S[r['cf']])}) but '{why}' ({pts(S[why])}) "
                    f"blocks it: {pts(n)} points, under the minimum of {pts(floor)}")
    # the levels, best first: ranks meant as equals (x265_levels; x264 ranks within one upgrade step of the best of them,
    # I1's rule) are one. The fallback is no level at its shipped score (x265_levels)
    group = {}
    tier_cf = {t: (b.tier_def(t) or {}).get("cf") for t in b.ladder()}
    for i, lv in enumerate(x265):
        for k in lv["keys"]:
            group[tier_cf.get(k)] = i
    x264 = sorted((c for c in b.d["x264_tier_cf"].values() if isinstance(S.get(c), int)), key=lambda c: -S[c])
    for i, c in enumerate(x264):
        first = x264[i - 1] if i and S[group[x264[i - 1]]] - S[c] <= step else None
        group[c] = group[first] if first else c
    levels = collections.OrderedDict()
    for r in sorted(ranks, key=lambda r: -S[r["cf"]]):
        g = group.get(r["cf"])
        if g is None:
            g = next((group[x["cf"]] for x in ranks if x["cf"] in group and S[x["cf"]] == S[r["cf"]]), r["cf"])
        levels.setdefault(g, []).append(r)
    if S.get(tier_cf.get("fallback")) == b.d["scores"].get("fallback"):
        levels = {g: [r for r in lv if r["cf"] != tier_cf["fallback"]] for g, lv in levels.items()}
    levels = [lv for lv in levels.values() if any(r["piles"]["plain"] for r in lv)]

    def rows(lv, pile, file=False):
        """[(points, title, rank, source, size)]; a group that is blocked is said above and no example of its rank"""
        got = [(r, src, t, z) for r in lv for src, t in r["piles"].get(pile) or () for z in r["sizes"]]
        if pile == "plain" and not file:
            got += [(r, src, t, None) for r in lv for src, t in r.get("all_plain") or ()]
        got = [(total(t, z, file), t, r["cf"], src, z) for r, src, t, z in got]
        return [x for x in got if x[0] >= floor] or got
    for up, lo in zip(levels, levels[1:]):
        a, c = min(rows(up, "plain"), key=pt), max((x for p in ("plain", "edition", "service", "audio", "all") for x in rows(lo, p)), key=pt)
        if a[0] <= c[0]:
            add(("cross", a[2], c[2]), f"{rel(c)} ({c[2]}, {pts(c[0])} points) ranks {'above' if c[0] > a[0] else 'level with'} {rel(a)} ({a[2]}, "
                f"{pts(a[0])}): small bonuses lift the lower rank over the higher one")
            continue
        for pile in ("plain", "all"):
            a, c = min(rows(up, pile), key=pt), max(rows(lo, pile, True), key=pt)
            if a[0] - c[0] < step:
                add(("step", a[2], c[2]), f"{rel(a)} ({a[2]}, {pts(a[0])} points) doesn't replace the file {rel(c)} ({c[2]}, {pts(c[0])}): it "
                    f"has to score {pts(step)} points more, the minimum upgrade step")
                break
    for r in ranks:
        plain = rows([r], "plain") if r["piles"]["plain"] else []
        for src in {x[3]: 0 for x in plain}:
            one = [x for x in plain if x[3] == src and x[4] is None]
            hi, lo = max(one, key=pt), min(one, key=pt)
            n = total(lo[1], None, True)
            if hi[0] - n >= step:
                add(("same", r["cf"]), f"'{hi[1]}' ({pts(hi[0])} points) replaces the file '{lo[1]}' ({pts(n)}), and both have "
                    f"one rank: {r['cf']}. The minimum upgrade step is {pts(step)}")
        files = {(src, z): (n, t) for n, t, _cf, src, z in rows([r], "plain", True)}
        for pile, words in (("edition", "for the edition alone"),
                            ("service", "for the streaming service alone"), ("audio", "for the sound alone")):
            for n, t, _cf, src, z in rows([r], pile):
                f = files.get((src, z))
                if f and n - f[0] >= step:
                    add(("same", r["cf"], pile), f"'{t}' ({pts(n)} points) replaces the file '{f[1]}' ({pts(f[0])}) {words}: "
                        f"{r['cf']}, and the minimum upgrade step is {pts(step)}")
    best = max((x for lv in levels for p in ("plain", "all") for x in rows(lv, p)), key=pt, default=None)
    if best is None:
        return out
    for tok in RANK_NOTE_TOKENS:
        t = best[1].replace(".1080p.", f".1080p.{tok}.", 1)
        why = min(match(t, best[4]), key=lambda c: S.get(c) or 0, default=None)
        if why and (S.get(why) or 0) <= -10000 and total(t, best[4]) >= floor:
            add(("block", why), f"'{why}' ({pts(S[why])}) doesn't stop '{t}': {pts(total(t, best[4]))} points, over the minimum of {pts(floor)}")
    if isinstance(until, int):
        if best[0] < until:
            most = max(rank_ceiling(ranks, S, own), best[0])
            add("until", f"upgrades stop at {pts(until)} points. The best made-up release, {rel(best)}, has {pts(best[0])}" + (
                ": only bonuses it doesn't have can take a release that far" if until <= most else
                f", and with every bonus a rank gets at most {pts(most)}: upgrades never stop at a rank"))
        for lv in levels:
            a, c = min(rows(lv, "plain"), key=pt), max(rows(lv, "all"), key=pt, default=None)
            if c and a[0] < until <= c[0]:
                add(("half", a[2]), f"upgrades stop at {pts(until)} points, and {rel(a)} ({a[2]}) has {pts(a[0])} while {rel(c)} has {pts(c[0])}: "
                    "whether upgrades stop at this rank depends on small bonuses")
    return out


def x264_unknown_room(model, name, R, eff=None):
    """(ceiling, low) for I4, or None where I4 does not apply (no lift built, or a library that sets t1/t2/t3 itself):
    ceiling = an unknown group's x264 Bluray release with every bonus but the owner's own formats (the larger of a
    repack and the best size band: a repack is never in a band), or from 1.1.0 its big WEB-DL release with every
    bonus (the WEB-DL lift, the best service, a repack), whichever is higher; low = the lowest listed one (Tier 3,
    Hulu, stereo).
    The owner's own formats (user_cfs) can match an unknown release too: I4 and cf_score_headroom add them"""
    S, cfg = R["scores"], model.inst(name) or {}
    if not (X264_LIFT_CF in R["cfs"] and X264_LIFT_CF in S) or set(cfg.get("score_overrides") or {}) & {"t1", "t2", "t3"}:
        return None
    eff = eff or Builder(model, name).scores()
    g = lambda *ns: max([S.get(n, 0) for n in ns] + [0])
    bands = [S[n] for n in X264_SIZE_CF.values() if n in S and n in R["cfs"]]
    rest = g("Audio lossless") + g("Audio surround") + g("Preferred edition") + g("Criterion Collection")
    ceil = S[X264_LIFT_CF] + S.get("x264 Bluray source", 0) + max([g("Repack or proper", "Repack v2", "Repack v3")] + bands) \
        + rest
    for cf in (X264_WEB_LIFT_CF, X264_WEBRIP_LIFT_CF):          # 1.1.1: the WEBRip lift too
        if cf in R["cfs"] and cf in S:
            web = S[cf] + g("Streaming service (top)", "Streaming service (good)", "Streaming service") + \
                g("Streaming service: MA (below 2160p)") + g("Repack or proper", "Repack v2", "Repack v3") + rest
            ceil = max(ceil, web)
    low = eff["t3"] + min([S.get("Streaming service: Hulu (penalty)", 0), 0]) + min([S.get("Audio stereo only", 0), 0])
    return ceil, low


def x264_size_invariants(model, name, R, eff, step):
    """1.0.9 (I1-I11): the x264 tiers, the Bluray size bands, the unknown-group lift and "x264 kept" keep their
    promises on the resolved scores (score_overrides included): tier steps under the upgrade step, size alone never
    forces an upgrade, an unknown group's release stays under every listed one (Hulu and stereo included) and over
    Tier 8 compact, plain Tier 7 still replaces every listed x264 file and LEGACY264, and a big legacy file keeps its
    total. 1.1.0 (the owner's calls 23, 24, 26): the band past the big one stays under it and above minus the step,
    the WEB-DL lift follows I4-I6 like the Bluray lift, and the season-pack band is I1's one stated exception (a pack
    one tier higher may replace a listed episode file; a pack of the same tier never does). The I12/I13 replacement
    checks need the simulator: they are tests (tests/)"""
    S, d, cfg = R["scores"], model.d, model.inst(name) or {}
    app = cfg.get("app")
    fails = []
    t1, t2, t3, lo = eff["t1"], eff["t2"], eff["t3"], eff["legacy264lo"]
    # a library whose rank scores are overridden on purpose (e.g. every x265 over every x264) skips the rules that
    # compare those ranks, as tiered_score_invariants' gap rule does; every rule on its other scores still holds
    own = set(cfg.get("score_overrides") or {})
    # I1: tier alone never swaps one listed x264 file for another
    if own & {"t1", "t2", "t3", "legacy264lo"}:
        pass
    elif not t1 > t2 > t3 > lo:
        fails.append(f"{name}: x264 tiers {t1} / {t2} / {t3} / LEGACY264LO {lo} are not descending")
    elif t1 - t2 >= step or t2 - t3 >= step or t1 - t3 > step:
        fails.append(f"{name}: x264 tier steps {t1 - t2} / {t2 - t3} (Tier 1 over Tier 3 {t1 - t3}) must stay under "
                     f"the upgrade step {step} (Tier 1 over Tier 3 at most {step})")
    g = lambda *ns: max([S.get(n, 0) for n in ns] + [0])
    repack = g("Repack or proper", "Repack v2", "Repack v3")
    lossless, surround = g("Audio lossless"), g("Audio surround")
    x264br = S.get("x264 Bluray source", 0)
    mid = S.get(R["tier_cf"].get("mid") or "", None)
    bands = {k: S[n] for k, n in X264_SIZE_CF.items() if n in S and n in R["cfs"]}
    kept = S.get(X264_KEPT_CF, 0) if X264_KEPT_CF in R["cfs"] else 0
    pack = S.get(X264_PACK_CF) if X264_PACK_CF in R["cfs"] else None
    too_big = S.get(X264_TOO_BIG_CF) if X264_TOO_BIG_CF in R["cfs"] else None
    far = S.get(X264_FAR_TOO_BIG_CF) if X264_FAR_TOO_BIG_CF in R["cfs"] else None
    if bands:
        # I2 counts the season-pack band too (1.1.0): one band, alone, never forces an upgrade
        bmax = max(list(bands.values()) + ([pack] if pack is not None else []))
        # I2: size alone never forces an upgrade; I3: an owned listed file is never out-ranked by size alone
        if bmax >= step:
            fails.append(f"{name}: an x264 Bluray size band scores {bmax}: size alone would force an upgrade (the "
                         f"upgrade step is {step})")
        if X264_KEPT_CF in R["cfs"] and kept < bmax:
            fails.append(f"{name}: '{X264_KEPT_CF}' {kept} is under the best size band {bmax}: a release could "
                         "replace a listed file you own by size alone")
        # I11: a sweet spot: edges ascending, bands not overlapping, the middle band the highest
        lims = d["x264_size"][app]
        edges = [x for k in ("small", "sweet", "big") for x in lims[k]]
        if any(not (a <= b) for a, b in zip(edges, edges[1:])) or \
                any(lims[k][0] >= lims[k][1] for k in ("small", "sweet", "big", "lift")):
            fails.append(f"{name}: x264_size bands {[lims[k] for k in ('small', 'sweet', 'big')]} must ascend "
                         "without overlapping")
        # 1.1.0: the WEB-DL lift and the season-pack band are ranges too: one that ends where it starts never matches
        for k in ("web_lift", "webrip_lift", "pack", "pack_big", "pack_too_big"):
            if k in lims and not lims[k][0] < lims[k][1]:
                fails.append(f"{name}: x264_size {k} {lims[k]} must end above where it starts")
        # 1.1.1 (23): the pack bands follow each other like the episode bands, never overlapping
        packs = [lims[k] for k in ("pack", "pack_big", "pack_too_big") if k in lims]
        if any(a[1] > b[0] for a, b in zip(packs, packs[1:])):
            fails.append(f"{name}: x264_size pack bands {packs} must ascend without overlapping")
        if len(bands) == 3 and not (bands["small"] < bands["sweet"] > bands["big"]):
            fails.append(f"{name}: x264 Bluray size bands {bands['small']} / {bands['sweet']} / {bands['big']}: the "
                         "sweet spot must score more than the bands beside it")
        # I11 (1.1.0, owner's call 26): past the big band a release scores lower still, never by an upgrade step. It
        # is the one negative band: release-only, so it only breaks ties between offers; no file scores lower
        if too_big is not None:
            tb = lims["too_big"]
            if tb[0] < lims["big"][1] or tb[0] >= tb[1]:
                fails.append(f"{name}: x264_size too_big {tb} must start at or past the big band's end "
                             f"{lims['big'][1]}")
            if "big" in bands and not (-step < too_big < bands["big"]):
                fails.append(f"{name}: '{X264_TOO_BIG_CF}' {too_big} must score under the big band {bands['big']} "
                             f"and above minus the upgrade step ({-step})")
            # 1.1.1 (26): the second step follows it and scores lower still, never by an upgrade step
            if far is not None:
                fb = lims.get("far_too_big") or [0, 0]
                if fb[0] < tb[1] or fb[0] >= fb[1]:
                    fails.append(f"{name}: x264_size far_too_big {fb} must start at or past too_big's end {tb[1]}")
                if not (-step < far < too_big):
                    fails.append(f"{name}: '{X264_FAR_TOO_BIG_CF}' {far} must score under '{X264_TOO_BIG_CF}' "
                                 f"{too_big} and above minus the upgrade step ({-step})")
    if pack is not None:
        # I1, the stated exception (1.1.0, owner's call 23): a season pack carries one band for the whole pack, so a
        # pack one tier step higher replaces a listed x264 Bluray episode file by tier alone (tier step + season pack
        # + pack band - x264 kept reaches the step). Packs only: a pack of the same tier never replaces a listed
        # episode file on its bonuses alone, and the single-release rule above (I1) is unchanged
        sp = S.get("Season pack (prefer)", 0)
        if pack + sp - kept >= step:
            fails.append(f"{name}: '{X264_PACK_CF}' {pack} + season pack {sp} over 'x264 kept' {kept} reaches the "
                         f"upgrade step {step}: a pack would replace a listed episode file of its own tier")
        if d["x264_size"][app]["pack"][0] <= d["x264_size"][app]["big"][1]:
            fails.append(f"{name}: x264_size pack floor {d['x264_size'][app]['pack'][0]} GiB must be over one "
                         f"episode's big band ({d['x264_size'][app]['big'][1]} GiB)")
    if X264_LIFT_CF in R["cfs"] and X264_LIFT_CF in S:
        lift = S[X264_LIFT_CF]
        # I4: the fully stacked unknown release stays under the lowest listed one (Tier 3, Hulu, stereo). A repack is
        # never in a size band, so the stack holds the larger of the two. The owner's own formats count too: one
        # could match an unknown release (an audio or HDR format)
        room = x264_unknown_room(model, name, R, eff)
        if room:
            ceil, low = room[0] + sum(max(S.get(n, 0), 0) for n in R.get("user_cfs") or []), room[1]
            if ceil >= low:
                fails.append(f"{name}: an unknown group's x264 Bluray release with every bonus ({ceil}, your own "
                             f"formats included) reaches the lowest listed x264 release (Tier 3 Hulu stereo, {low})")
        # I5: and over Tier 8 compact x265 Bluray. 1.1.10: a compact rank this library placed higher itself (rank_places)
        # is where the owner wants it; the other one, and both where they aren't placed, are still held to it
        placed = rank_places_of(cfg)
        compact = [S[R["tier_cf"][t]] for t in ("compact", "compact2") if R["tier_cf"].get(t) in S
                   and not (t in placed and S[R["tier_cf"][t]] > d["scores"][t])]
        if compact and not own & {"compact", "compact2"}:
            c = max(compact) + g(*X265_BLURAY_CFS)
            if lift + x264br <= c:
                fails.append(f"{name}: an unknown group's big x264 Bluray release ({lift + x264br}) is not over Tier 8 "
                             f"compact x265 Bluray ({c})")
        # I6: the lift starts above Large's minimum and never ends past its maximum (both lifts: the file each release
        # becomes then scores Large x264, so a release never scores over its own file)
        big = d["large264"][app]
        gap = 1 if app == "radarr" else 0.5
        for key, cf in (("lift", X264_LIFT_CF), ("web_lift", X264_WEB_LIFT_CF), ("webrip_lift", X264_WEBRIP_LIFT_CF)):
            lims = d["x264_size"][app].get(key)
            if cf not in R["cfs"] or not lims:
                continue
            if lims[0] < big["min"] + gap or lims[1] > big["max"]:
                fails.append(f"{name}: x264_size {key} {lims} must start at least {gap} GiB above large264 min "
                             f"{big['min']} and end at or under its max {big['max']}")
        # I5 for the WEB-DL lift (1.1.0, owner's call 24): over Tier 8 compact x265, Bluray bonus included, like the
        # Bluray lift
        if X264_WEB_LIFT_CF in R["cfs"] and X264_WEB_LIFT_CF in S and compact and not own & {"compact", "compact2"}:
            c = max(compact) + g(*X265_BLURAY_CFS)
            if S[X264_WEB_LIFT_CF] <= c:
                fails.append(f"{name}: an unknown group's big x264 WEB-DL release ({S[X264_WEB_LIFT_CF]}) is not over "
                             f"Tier 8 compact x265 ({c})")
        # 1.1.1 (24): the WEBRip lift the same, and never over the WEB-DL lift (a WEBRip is a re-encode)
        if X264_WEBRIP_LIFT_CF in R["cfs"] and X264_WEBRIP_LIFT_CF in S:
            wr = S[X264_WEBRIP_LIFT_CF]
            if compact and not own & {"compact", "compact2"}:
                c = max(compact) + g(*X265_BLURAY_CFS)
                if wr <= c:
                    fails.append(f"{name}: an unknown group's big x264 WEBRip release ({wr}) is not over Tier 8 "
                                 f"compact x265 ({c})")
            if X264_WEB_LIFT_CF in S and wr > S[X264_WEB_LIFT_CF]:
                fails.append(f"{name}: an unknown group's big x264 WEBRip release ({wr}) scores over its WEB-DL "
                             f"({S[X264_WEB_LIFT_CF]})")
    if mid is not None and R["tier_cf"].get("mid") in R["cfs"]:
        # I7: plain Tier 7 replaces every listed x264 file, like for like (edition and Criterion on both sides); a
        # library that sets Tier 1 or Tier 7 itself (score_overrides t1 / mid) placed them on purpose: skipped
        best = t1 + max(x264br + lossless, eff["streaming_top"] + g("Streaming service: MA (below 2160p)")) + \
            surround + repack + kept
        if mid < best + step and not own & {"t1", "mid"}:
            fails.append(f"{name}: plain Tier 7 ({mid}) no longer replaces the best listed x264 file ({best}) by the "
                         f"upgrade step {step}")
        # I8: and a LEGACY264 file that is not big (unless the owner placed the label on purpose: Ranks → Legacy
        # labels stages a score override, "Prefer legacy files over low ranks" puts it over Tier 7)
        leg = eff["legacy264"] + x264br + lossless + surround
        if mid - leg < step and not own & {"legacy264", "mid"}:
            fails.append(f"{name}: plain Tier 7 ({mid}) no longer replaces a LEGACY264 file ({leg}) by the upgrade "
                         f"step {step}")
    # the file marker never carries points: it only tells a file from a release
    if S.get(FILE_MARKER_CF, 0) != 0:
        fails.append(f"{name}: '{FILE_MARKER_CF}' scores {S[FILE_MARKER_CF]} (must be 0)")
    # I10: a big legacy file's total is unchanged (LEGACY264 + Large x264 (legacy import) = large264)
    if "Large x264 (legacy import)" in R["cfs"] and \
            S.get("Large x264 (legacy import)", 0) + eff["legacy264"] != eff["large264"]:
        fails.append(f"{name}: LEGACY264 {eff['legacy264']} + 'Large x264 (legacy import)' "
                     f"{S.get('Large x264 (legacy import)', 0)} is not large264 {eff['large264']}")
    return fails


def profile_size_invariants(model, name, R, profiles, profiles_before=None):
    """Sonarr 5 (profiles whose quality items carry minSize): every floor quality in every profile is at the floor,
    and no profile's size floor is lower than before (size_floor_exact may set a stricter one to the floor)"""
    fails = []
    fl = R.get("size_floor") or {}
    exact = bool(model.decision("size_floor_exact"))
    for p in profiles or []:
        if p.get("name") in (R.get("delete_profiles") or ()):
            continue
        for it in leaf_items(p):
            qn = (it.get("quality") or {}).get("name")
            if fl and "minSize" in it and qn in fl["names"] and (it.get("minSize") or 0) < fl["min"] and \
                    not _qs_declared_min(R, qn):
                fails.append(f"{name}: '{p.get('name')}' {qn} size floor {it.get('minSize')} is under {fl['min']} "
                             "MB/min")
    before = {p.get("id"): {q[0]: q[1] for q in profile_sizes(p)} for p in profiles_before or []}
    for p in profiles or []:
        old = before.get(p.get("id"))
        if not old:
            continue
        for q, mn, _, _ in profile_sizes(p):
            lowered_ok = (exact and fl and q[1] in fl["names"] and (mn or 0) == fl["min"]) or \
                (_qs_declared_min(R, q[1]) and _qs_eq(mn, R["quality_sizes"][q[1]]["min"]))
            if (mn or 0) < (old.get(q) or 0) and not lowered_ok:
                fails.append(f"{name}: '{p.get('name')}' size floor for {q[1]} would be lowered "
                             f"({old.get(q)} -> {mn})")
    return fails


# ================================================================= simulated arr (for planning checks + tests)
class MemArr:
    """In-memory Radarr/Sonarr with the endpoints arrtool uses. Used to simulate a plan and in tests.
    Sonarr 5 (version 5.x), as its source does (docs/sonarr-v5.md): GET /qualitydefinition answers null sizes; each
    profile's quality items (groups and the items inside them) carry minSize/maxSize/preferredSize, and a profile PUT
    or POST that leaves them out sets them to null; a profile's top-level items are validated (0 <= min, min <=
    preferred <= max <= 1000); PUT /qualitydefinition/update writes each definition's three sizes into every profile
    (QualityProfileService.UpdateAllSizeLimits) and keeps none globally."""

    def __init__(self, app, cfs=None, profiles=None, qdefs=None, mm=None, items=None, files=None, naming=None,
                 queue=None, history=None, version="4.0.0"):
        self.app = app
        self.cfs = copy.deepcopy(cfs or [])
        self.profiles = copy.deepcopy(profiles or [])
        self.qdefs = copy.deepcopy(qdefs or [])
        self.mm = copy.deepcopy(mm or {"id": 1, "downloadPropersAndRepacks": "preferAndUpgrade"})
        self.items = copy.deepcopy(items or [])
        self.files = copy.deepcopy(files or [])
        self.naming = copy.deepcopy(naming or {"id": 1})
        self.queue = copy.deepcopy(queue or [])
        self.history = copy.deepcopy(history or [])
        self.version = version
        self.writes = []
        self.commands = []
        self._id = 1000
        self.v5 = sizes_in_profiles(app, version)
        if self.v5:
            for q in self.qdefs:
                q.update(minSize=None, maxSize=None, preferredSize=None)
            self.profiles = [self._v5_profile(x) for x in self.profiles]

    SIZE_KEYS = ("minSize", "maxSize", "preferredSize")

    def _v5_profile(self, body):
        """a profile as Sonarr 5 stores it: every item (and sub-item) has the three size fields, null when absent;
        the top-level items are validated like QualityProfileResourceValidator"""
        b = copy.deepcopy(body)

        def norm(it):
            for k in self.SIZE_KEYS:
                it.setdefault(k, None)
            for sub in it.get("items") or []:
                norm(sub)
        for it in b.get("items") or []:
            norm(it)
            mn, mx, pr = (it.get(k) for k in self.SIZE_KEYS)
            bad = (mn is not None and mn < 0) or (pr is not None and pr < (mn or 0)) or \
                (pr is not None and pr > (mx if mx is not None else 1000)) or \
                (mx is not None and (mx < (pr if pr is not None else 0) or mx > 1000))
            if bad:
                raise RuntimeError(f"400 MemArr: invalid sizes on profile '{b.get('name')}' item {it.get('name') or it.get('quality')}")
        return b

    def _v5_update_all_size_limits(self, defs):
        for d in defs:
            if all(d.get(k) is None for k in self.SIZE_KEYS):
                continue
            qd = d.get("quality") or {}
            for p in self.profiles:
                for it in leaf_items(p):
                    q = it.get("quality") or {}
                    if (qd.get("id") is not None and q.get("id") == qd.get("id")) or \
                            (qd.get("id") is None and q.get("name") == qd.get("name")):
                        for k in self.SIZE_KEYS:
                            it[k] = d.get(k)

    def nid(self):
        """an id nothing here has. 1.1.10: over every live one too: past 1,000 a new format got a live format's id, and the
        plan's check of the files on disk read one format's score for the other"""
        have = [x.get("id") for k in ("cfs", "profiles", "delayprofile", "releaseprofile", "tag", "indexers")
                for x in getattr(self, k, None) or () if isinstance(x, dict)]
        self._id = max([self._id] + [i for i in have if _plain_int(i)]) + 1
        return self._id

    def _pending_v5(self, r):
        """Sonarr 5 keeps two ids for a delayed (pending) release: the paged /queue and DELETE /queue/{id} use one per
        episode (GetPendingQueueObsolete, "pending-{id}-ep{episode}"), /queue/details and POST /queue/grab/{id} use
        one per release (GetPendingQueue, "pending-{id}"). Here the stored id is the details one."""
        return self.v5 and self.app == "sonarr" and str(r.get("status") or "").lower() in ("delay", "pending")

    @staticmethod
    def _obsolete_id(r, ep):
        return 10_000_000 + int(r["id"]) * 1000 + int(ep or 0)

    def _paged_queue(self):
        out = []
        for r in self.queue:
            if not self._pending_v5(r):
                out.append(r)
                continue
            for ep in (r.get("episodeIds") or [r.get("episodeId")]):
                out.append(dict({k: v for k, v in r.items() if k != "episodeIds"}, id=self._obsolete_id(r, ep),
                                episodeId=ep))
        return out

    @staticmethod
    def _find(rows, rid, method, path, key="id"):
        """the index of the record with this id, or the HTTP 404 the real Client raises (not a StopIteration)"""
        for k, x in enumerate(rows):
            if x.get(key) == rid:
                return k
        raise RuntimeError(f"{method} {path}: HTTP 404 ")

    def _scored_file(self, f):
        """like the real apps: score the file on its scene name (or file name), its file name with the extension,
        group and size"""
        name = f.get("sceneName") or f.get("relativePath") or f.get("path") or ""
        q = ((f.get("quality") or {}).get("quality") or {})
        names = evaluate(self.cfs, name, self.app, filename=_base_name(f.get("relativePath") or f.get("path") or ""),
                         group=f.get("releaseGroup") or "",
                         size_gib=(f.get("size") or 0) / 1024 ** 3, release_type=1,
                         resolution=q.get("resolution") or 1080)
        f["customFormats"] = [{"name": n} for n in sorted(names)]
        return f

    def _check_profile(self, method, path, body):
        """like the arrs' QualityProfileValidator: every custom format exactly once in formatItems, no extra ones"""
        ids = [fi.get("format") for fi in (body or {}).get("formatItems") or []]
        if len(ids) != len(set(ids)) or set(ids) != {c["id"] for c in self.cfs}:
            raise RuntimeError(f"{method} {path}: HTTP 400 All Custom Formats and no extra ones need to be present")

    def _check_cf_name(self, method, path, body, cid=None):
        """like the arrs' CustomFormatController validator: a format's name is set and unique, it has at least one
        condition, every condition has a name, and a SizeSpecification's max is above its min"""
        name = (body or {}).get("name")
        if not name or any(c.get("name") == name and c.get("id") != cid for c in self.cfs):
            raise RuntimeError(f"{method} {path}: HTTP 400 Must be unique")
        specs = (body or {}).get("specifications")
        if not specs:
            raise RuntimeError(f"{method} {path}: HTTP 400 'Specifications' must not be empty")
        for sp in specs:
            if not str(sp.get("name") or "").strip():
                raise RuntimeError(f"{method} {path}: HTTP 400 a condition needs a name")
            if sp.get("implementation") == "SizeSpecification":
                f = {x.get("name"): x.get("value") for x in sp.get("fields") or []}
                if not (isinstance(f.get("min"), (int, float)) and isinstance(f.get("max"), (int, float))
                        and f["max"] > f["min"]):
                    raise RuntimeError(f"{method} {path}: HTTP 400 'Max' must be greater than 'Min'")

    def _extra_profile(self, path, pid, body):
        """POST (pid None) or PUT a delay profile, or a Sonarr release profile, as the arrs validate them: a delay
        profile needs usenet or torrent on and a unique tag set (only the default has none); a release profile
        needs a required or ignored term. Radarr has no release profiles here."""
        if path == "/releaseprofile" and self.app != "sonarr":
            raise KeyError(f"MemArr {path} (Sonarr only)")
        attr = path.strip("/")
        rows = getattr(self, attr, None)
        if rows is None:
            rows = []
            setattr(self, attr, rows)
        b = copy.deepcopy(body)
        if path == "/delayprofile":
            if not (b.get("enableUsenet") or b.get("enableTorrent")):
                raise RuntimeError("400 MemArr: either Usenet or Torrent should be enabled")
            # DelayProfileController: tags NotEmpty unless id 1 (the default), and id 1 must have none
            if pid == 1 and b.get("tags"):
                raise RuntimeError("400 MemArr: the default delay profile can't have tags")
            if pid != 1 and not b.get("tags"):
                raise RuntimeError("400 MemArr: a delay profile other than the default needs a tag")
            if any(sorted(x.get("tags") or []) == sorted(b.get("tags") or []) and x.get("id") != pid for x in rows):
                raise RuntimeError("400 MemArr: another delay profile has these tags")
        elif not (b.get("required") or b.get("ignored")):
            raise RuntimeError("400 MemArr: a release profile needs a required or ignored term")
        if pid is None:
            b["id"] = self.nid()
            if path == "/delayprofile":
                b["order"] = max([x.get("order") or 0 for x in rows if x.get("tags")] + [0]) + 1
            rows.append(b)
        else:
            i = self._find(rows, pid, "PUT", f"{path}/{pid}")
            b["id"] = pid
            rows[i] = b
        return copy.deepcopy(b)

    def _sync_formats(self):
        names = {c["id"]: c["name"] for c in self.cfs}
        for p in self.profiles:
            have = {fi["format"] for fi in p["formatItems"]}
            p["formatItems"] = [dict(fi, name=names[fi["format"]]) for fi in p["formatItems"] if fi["format"] in names]
            for cid, n in names.items():
                if cid not in have:
                    p["formatItems"].append({"format": cid, "name": n, "score": 0})

    def get(self, path):
        u = urllib.parse.urlparse(path)
        p, q = u.path, dict(urllib.parse.parse_qsl(u.query))
        if p == "/system/status":
            return {"appName": self.app.capitalize(), "version": self.version, "startTime": "2020-01-01T00:00:00Z"}
        if p == "/customformat":
            return copy.deepcopy(self.cfs)
        if p == "/qualityprofile":
            return copy.deepcopy(self.profiles)
        m = re.match(r"/qualityprofile/(\d+)$", p)
        if m:
            return copy.deepcopy(self.profiles[self._find(self.profiles, int(m.group(1)), "GET", path)])
        if p == "/qualitydefinition":
            return copy.deepcopy(self.qdefs)
        if p == "/config/mediamanagement":
            return copy.deepcopy(self.mm)
        if p == "/config/naming":
            return copy.deepcopy(self.naming)
        if p in ("/movie", "/series"):
            out = copy.deepcopy(self.items)
            if p == "/movie":
                for mv in out:
                    mv["movieFile"] = next((f for f in self.files if f.get("movieId") == mv["id"]), None)
                    if mv["movieFile"]:
                        # like real Radarr: the movie list does not score files (no customFormats / score)
                        mv["movieFile"] = {k: v for k, v in mv["movieFile"].items()
                                           if k not in ("customFormats", "customFormatScore")}
                    mv["hasFile"] = mv["movieFile"] is not None
            return out
        m = re.match(r"/(movie|series)/(\d+)$", p)
        if m and m.group(1) == ("movie" if self.app == "radarr" else "series"):
            rows = self.get("/" + m.group(1))
            return rows[self._find(rows, int(m.group(2)), "GET", p)]
        if p == "/episode":
            return [copy.deepcopy(e) for e in getattr(self, "episodes", []) if e.get("seriesId") == int(q["seriesId"])]
        if p == "/episodefile":
            return [copy.deepcopy(f) for f in self.files if f.get("seriesId") == int(q["seriesId"])]
        if p == "/moviefile":
            # like real Radarr (MovieFileController.GetMovieFiles): the list by movieId is scored too
            ids = {int(x) for x in urllib.parse.parse_qs(u.query).get("movieId", [])}
            return [self._scored_file(copy.deepcopy(f)) for f in self.files if f.get("movieId") in ids]
        m = re.match(r"/(episodefile|moviefile)/(\d+)$", p)
        if m:
            return self._scored_file(copy.deepcopy(self.files[self._find(self.files, int(m.group(2)), "GET", path)]))
        if p == "/parse":
            t = q["title"]
            names = evaluate(self.cfs, t, self.app)
            ctx = _parse_ctx(t)
            info = {"releaseGroup": ctx["group"], "languages": [{"name": lg} for lg in ctx["languages"]]}
            return {"title": t, "customFormats": [{"name": n} for n in sorted(names)],
                    "parsedMovieInfo" if self.app == "radarr" else "parsedEpisodeInfo": info}
        if p == "/queue":
            # like the real arrs: paged, and a download matched to no title only with the includeUnknown flag
            unk = q.get("includeUnknownMovieItems" if self.app == "radarr" else "includeUnknownSeriesItems")
            ids = {int(x) for x in str(q.get("seriesIds") or "").split(",") if x.strip().isdigit()}
            recs = [r for r in self._paged_queue() if (unk == "true" or r.get("movieId" if self.app == "radarr" else
                                                                             "seriesId") is not None)
                    and (not ids or r.get("seriesId") in ids)]
            size, page = int(q.get("pageSize") or 10), int(q.get("page") or 1)
            return {"totalRecords": len(recs), "records": copy.deepcopy(recs[(page - 1) * size:page * size])}
        if p == "/queue/details":
            key = "movieId" if self.app == "radarr" else "seriesId"
            want = q.get(key)
            return copy.deepcopy([r for r in self.queue if want is None or str(r.get(key)) == want])
        if p == "/queue/status":
            return {"totalCount": len(self.queue), "count": len(self.queue),
                    "errors": any(r.get("trackedDownloadStatus") == "error" for r in self.queue), "warnings": False}
        if p == "/health":
            return copy.deepcopy(getattr(self, "health", []))
        if p == "/command":
            return copy.deepcopy(getattr(self, "command_list", []))
        if p in ("/rootfolder", "/remotepathmapping", "/importlist", "/delayprofile", "/releaseprofile",
                 "/tag/detail", "/system/task", "/diskspace", "/tag"):
            return copy.deepcopy(getattr(self, p.strip("/").replace("/", "_"), []))
        if p in ("/config/downloadclient", "/config/indexer", "/config/importlist"):
            return copy.deepcopy(getattr(self, p.strip("/").replace("/", "_"), {"id": 1}))
        if p == "/system/backup" and not hasattr(self, "system_backup"):
            raise RuntimeError(f"GET {path}: HTTP 404 ")
        if p in ("/wanted/cutoff", "/wanted/missing"):
            recs = copy.deepcopy(getattr(self, p.strip("/").replace("/", "_") + "_records", []))
            size, page = int(q.get("pageSize") or 10), int(q.get("page") or 1)
            return {"totalRecords": getattr(self, p.strip("/").replace("/", "_"), 0) or len(recs),
                    "records": recs[(page - 1) * size:page * size]}
        if p == "/release":
            self.release_calls = getattr(self, "release_calls", 0) + 1
            return copy.deepcopy(getattr(self, "releases", []))
        if p == "/indexer":
            return copy.deepcopy(getattr(self, "indexers", []))
        if p == "/manualimport":
            self.manualimport_calls = getattr(self, "manualimport_calls", 0) + 1
            if self.app == "sonarr" and q.get("seriesId") and not sonarr_5(self.version):
                # Sonarr 4 ignores the download id then and lists the show's own files, with no rejections
                return [{"path": f.get("path"), "relativePath": f.get("relativePath"), "size": f.get("size"),
                         "quality": f.get("quality"), "rejections": []}
                        for f in getattr(self, "files", []) if f.get("seriesId") == int(q["seriesId"])]
            return copy.deepcopy((getattr(self, "manualimport", {}) or {}).get(q.get("downloadId"), []))
        if p == "/blocklist":
            bl = getattr(self, "blocklist", [])
            return {"totalRecords": len(bl), "records": copy.deepcopy(bl)}
        if p == "/downloadclient":
            return copy.deepcopy(getattr(self, "download_clients", []))
        if p == "/indexerstatus":
            return copy.deepcopy(getattr(self, "indexer_status", []))
        if p == "/history":
            # like the arrs: filtered by downloadId, eventType (number or name), episodeId / movieId, and paged
            t = q.get("eventType")
            ht = HISTORY_TYPES.get(self.app, {})
            num = ht.get(t, t) if t is not None else None
            recs = [r for r in self.history
                    if (q.get("downloadId") is None or r.get("downloadId") == q["downloadId"])
                    and (t is None or r.get("eventType") in (t, num, str(num))
                         or str(ht.get(r.get("eventType"), "")) == str(t))
                    and all(q.get(k) is None or str(r.get(k)) == q[k] for k in ("episodeId", "movieId", "seriesId"))]
            size, page = int(q.get("pageSize") or 10), int(q.get("page") or 1)
            return {"totalRecords": len(recs), "records": copy.deepcopy(recs[(page - 1) * size:page * size])}
        if p == "/history/since":
            self.history_calls = getattr(self, "history_calls", 0) + 1
            t = q.get("eventType")
            num = HISTORY_TYPES[self.app].get(t, t)
            return [copy.deepcopy(r) for r in self.history if (r.get("date") or "") >= q.get("date", "")
                    and (t is None or r.get("eventType") in (t, num, str(num)))]
        m = re.match(r"/episode/(\d+)$", p)
        if m:
            eps = getattr(self, "episodes", [])
            return copy.deepcopy(eps[self._find(eps, int(m.group(1)), "GET", path)])
        if p == "/history/movie":
            return [copy.deepcopy(r) for r in self.history if r.get("movieId") == int(q["movieId"])]
        if p == "/history/series":
            return [copy.deepcopy(r) for r in self.history if r.get("seriesId") == int(q["seriesId"])]
        m = re.match(r"/(movie|series)/(\d+)$", p)
        if m:
            it = copy.deepcopy(self.items[self._find(self.items, int(m.group(2)), "GET", path)])
            if m.group(1) == "movie" and "movieFile" not in it:         # like the arr: with its file
                f = next((copy.deepcopy(f) for f in self.files if f.get("movieId") == it["id"]), None)
                if f:
                    it["movieFile"] = f
            return it
        if p == "/customformat/schema":
            return [{"implementation": "SizeSpecification", "fields": [{"name": "min"}, {"name": "max"}]}]
        if p.startswith("/rename"):
            return []
        if p.startswith("/command"):
            return {"status": "completed"}
        raise KeyError(f"MemArr GET {path}")

    def post(self, path, body):
        self.writes.append(("POST", path))
        if path == "/customformat":
            self._check_cf_name("POST", path, body)
            b = copy.deepcopy(body)
            b["id"] = self.nid()
            self.cfs.append(b)
            self._sync_formats()
            return b
        if path == "/qualityprofile":
            self._check_profile("POST", path, body)
            b = self._v5_profile(body) if self.v5 else copy.deepcopy(body)
            b["id"] = self.nid()
            self.profiles.append(b)
            self._sync_formats()
            return b
        if path == "/command":
            self.commands.append(body)
            return {"id": self.nid(), "status": "queued", "name": body.get("name")}
        if path in ("/delayprofile", "/releaseprofile"):
            return self._extra_profile(path, None, body)
        m = re.match(r"/queue/grab/(\d+)$", path)
        if m:
            # FindPendingQueueItem: the details id; on Sonarr 5 the paged (obsolete) id of a pending item is a 404
            i = self._find([r for r in self.queue if str(r.get("status") or "").lower() in ("delay", "pending")],
                           int(m.group(1)), "POST", path)
            rec = [r for r in self.queue if str(r.get("status") or "").lower() in ("delay", "pending")][i]
            rec["status"] = "downloading"
            self.grabbed = getattr(self, "grabbed", []) + [rec["id"]]
            return None
        if path == "/release":                  # a grab of one release an interactive search returned
            self.release_grabs = getattr(self, "release_grabs", []) + [copy.deepcopy(body)]
            return copy.deepcopy(body)
        raise KeyError(f"MemArr POST {path}")

    def put(self, path, body):
        self.writes.append(("PUT", path))
        m = re.match(r"/customformat/(\d+)$", path)
        if m:
            i = self._find(self.cfs, int(m.group(1)), "PUT", path)
            self._check_cf_name("PUT", path, body, int(m.group(1)))
            self.cfs[i] = copy.deepcopy(body)
            self._sync_formats()
            return body
        m = re.match(r"/qualityprofile/(\d+)$", path)
        if m:
            i = self._find(self.profiles, int(m.group(1)), "PUT", path)
            self._check_profile("PUT", path, body)
            self.profiles[i] = self._v5_profile(body) if self.v5 else copy.deepcopy(body)
            return body
        if path == "/qualitydefinition/update":
            if self.v5:
                self._v5_update_all_size_limits(body)
                return copy.deepcopy(self.qdefs)
            self.qdefs = copy.deepcopy(body)
            return body
        if path.startswith("/config/mediamanagement"):
            self.mm = copy.deepcopy(body)
            return body
        if path.startswith("/config/naming"):
            self.naming = copy.deepcopy(body)
            return body
        m = re.match(r"(/delayprofile|/releaseprofile)/(\d+)$", path)
        if m:
            return self._extra_profile(m.group(1), int(m.group(2)), body)
        if path in ("/series/editor", "/movie/editor"):
            ids = set(body.get("seriesIds") or body.get("movieIds") or [])
            for it in self.items:
                if it["id"] in ids and "qualityProfileId" in body:
                    it["qualityProfileId"] = body["qualityProfileId"]
                if it["id"] in ids and "monitored" in body:
                    it["monitored"] = body["monitored"]
            return body
        if path in ("/moviefile/editor", "/episodefile/editor"):
            # like the arrs' file editor: only the fields sent change (here: quality)
            key = "movieFileIds" if path == "/moviefile/editor" else "episodeFileIds"
            for fid in body.get(key) or []:
                i = self._find(self.files, int(fid), "PUT", path)
                if "quality" in body:
                    self.files[i]["quality"] = copy.deepcopy(body["quality"])
            return [copy.deepcopy(f) for f in self.files if f["id"] in set(body.get(key) or [])]
        m = re.match(r"/(episodefile|moviefile)/(\d+)$", path)
        if m:
            i = self._find(self.files, int(m.group(2)), "PUT", path)
            self.files[i] = copy.deepcopy(body)
            return body
        raise KeyError(f"MemArr PUT {path}")

    def delete(self, path):
        self.writes.append(("DELETE", path))
        m = re.match(r"/customformat/(\d+)$", path)
        if m:
            self.cfs = [c for c in self.cfs if c["id"] != int(m.group(1))]
            self._sync_formats()
            return None
        m = re.match(r"/qualityprofile/(\d+)$", path)
        if m:
            pid = int(m.group(1))
            if any(it.get("qualityProfileId") == pid for it in self.items):
                raise RuntimeError("profile in use")
            self.profiles = [p for p in self.profiles if p["id"] != pid]
            return None
        m = re.match(r"/queue/(\d+)", path)
        if m:
            qid = int(m.group(1))
            # Sonarr 5: a pending release is found by its paged (obsolete) id only (FindPendingQueueItemObsolete)
            hit = [r for r in self.queue if (any(self._obsolete_id(r, ep) == qid for ep in
                                                 (r.get("episodeIds") or [r.get("episodeId")]))
                                             if self._pending_v5(r) else r["id"] == qid)]
            if not hit:
                raise RuntimeError(f"DELETE {path}: HTTP 404 ")
            self.queue = [r for r in self.queue if r not in hit]
            return None
        raise KeyError(f"MemArr DELETE {path}")


# ================================================================= execution (same code for MemArr and live)
def execute(model, cli, ops, R, log, readback=True, owners=None, saved=None):
    """owners: an OwnerBook (a live Apply only), told of each format and profile once it was read back. saved: its
    UnmonitorList (a live Apply only)"""
    name = ops["instance"]
    if model.protected(name):
        die(f"refusing to execute on protected instance {name}")
    R = dict(R, owned=ops.get("owned"))
    b = Builder(model, name)
    # which profiles carry scores BEFORE the format deletes: a profile whose only scores were on formats this plan
    # deletes has none left afterwards, and was skipped although the plan listed its update
    scored_before = {p["id"] for p in cli.get("/qualityprofile") or [] if any(fi["score"] for fi in p["formatItems"])}

    def prof_sig(p):
        # the cutoff and the quality layout by name (an arr may number a new group itself), language by id
        return ({fi["format"]: fi["score"] for fi in p.get("formatItems") or []},
                p.get("minFormatScore"), p.get("cutoffFormatScore"), p.get("upgradeAllowed"), profile_sizes(p),
                cutoff_name(p), quality_layout(p.get("items")), (p.get("language") or {}).get("id"))
    for body in ops["cf_create"]:
        made = cli.post("/customformat", body)
        log(f"  created custom format '{body['name']}'")
        if readback and made and made.get("id"):
            check_one = next((c for c in cli.get("/customformat") if c["id"] == made["id"]), None)
            if not check_one or norm(check_one) != norm(body):
                die(f"read-back mismatch for new custom format '{body['name']}' on {name}")
            if owners:
                owners.format(check_one)
    for u in ops["cf_update"]:
        cli.put(f"/customformat/{u['id']}", u["body"])
        log(f"  updated custom format '{u['body']['name']}'")
        if readback:
            got = next((c for c in cli.get("/customformat") if c["id"] == u["id"]), None)
            if not got or norm(got) != norm(u["body"]):
                die(f"read-back mismatch for custom format '{u['body']['name']}' on {name}")
            if owners:
                owners.format(got, u["old_name"])
    for c in ops["cf_delete"]:
        cli.delete(f"/customformat/{c['id']}")
        log(f"  deleted custom format '{c['name']}' ({c['why']})")
        if owners:
            owners.gone(c["name"])
    if ops.get("size_update"):
        # Sonarr 5 size floors, per profile, before variant profiles are copied from their base (they inherit them)
        want = {u["id"] for u in ops["size_update"]}
        for p in cli.get("/qualityprofile"):
            if p["id"] not in want:
                continue
            rows, _ = profile_size_floor(model, R, p)
            if not rows:
                continue
            cli.put(f"/qualityprofile/{p['id']}", p)
            if readback:
                got = next((x for x in cli.get("/qualityprofile") if x["id"] == p["id"]), None)
                if not got or prof_sig(got) != prof_sig(p):
                    die(f"read-back mismatch for the quality sizes of profile '{p['name']}' on {name}")
            log(f"  size floors set in profile '{p['name']}': {', '.join(r['quality'] for r in rows)}")
    if ops.get("qsize_profile_update"):
        # Sonarr 5 owner-declared sizes, per profile, before variant profiles are copied from their base
        execute_quality_sizes(cli, dict(ops, qsize_update=None), R, log, readback)
    profiles = cli.get("/qualityprofile")
    by = {p["name"]: p for p in profiles}
    for pc in ops["profile_create"]:
        base = by.get(pc["base"])
        if not base:
            die(f"base profile '{pc['base']}' vanished on {name}")
        new = copy.deepcopy(base)
        new.pop("id", None)
        new["name"] = pc["name"]
        sc, th, fl = profile_target(R, new, b)
        apply_profile(new, sc, th, fl, R)
        cli.post("/qualityprofile", new)
        log(f"  created profile '{pc['name']}'")
    profiles = cli.get("/qualityprofile")
    want_scored = set(b.cfg.get("score_profiles") or [])
    settings = R.get("profile_settings") or {}
    # rollout round 1 of 2 (hold_for_rollout): the profiles stay exactly as they are; the arr gives the new marker a
    # 0 in every profile itself
    held = bool((ops.get("rollout") or {}).get("held"))
    for p in [] if held else profiles:
        if p["name"] in R["delete_profiles"]:
            continue
        was = {fi["name"]: fi["score"] for fi in p["formatItems"]}
        if not left_out_4k(b.cfg, p) and (any(fi["score"] for fi in p["formatItems"]) or p["id"] in scored_before or
                                          scored_by_name(p["name"], want_scored)):
            sc, th, fl = profile_target(R, p, b)
            ch = apply_profile(p, sc, th, fl, R)
        elif base_of(p["name"]) in settings:          # declared, not scored: its settings only (as plan does)
            ch = profile_settings_apply(p, settings[base_of(p["name"])], variant_fields(model, R, p))
        else:
            continue
        if ch:
            cli.put(f"/qualityprofile/{p['id']}", p)
            if readback:
                got = next((x for x in cli.get("/qualityprofile") if x["id"] == p["id"]), None)
                if not got or prof_sig(got) != prof_sig(p):
                    die(f"read-back mismatch for profile '{p['name']}' on {name}")
                if owners:
                    owners.profile(was, got)
            log(f"  profile '{p['name']}': " + "; ".join(ch[:6]) + (f" (+{len(ch) - 6} more)" if len(ch) > 6 else ""))
    for pd in ops["profile_delete"]:
        try:
            cli.delete(f"/qualityprofile/{pd['id']}")
            log(f"  deleted profile '{pd['name']}'")
        except RuntimeError as e:
            log(f"  no clear answer to deleting profile '{pd['name']}', it may be gone: {str(e)[:120]}"
                if write_outcome(e) == "unknown" else
                f"  kept profile '{pd['name']}' (in use or refused): {str(e)[:120]}")
    if ops["qdef_update"]:
        qd = cli.get("/qualitydefinition")
        want = {q["id"]: q["new"] for q in ops["qdef_update"]}
        done = []
        for q in qd:
            if q["id"] in want and ((q.get("minSize") or 0) < want[q["id"]] or model.decision("size_floor_exact")):
                # read again now: the arr takes a min above the max without a word (no validator on this call)
                if isinstance(q.get("maxSize"), (int, float)) and q["maxSize"] < want[q["id"]]:
                    log(f"  size floor NOT set for {q['quality']['name']}: its max {q['maxSize']} is under "
                        f"{want[q['id']]} now")
                    continue
                q["minSize"] = want[q["id"]]
                if isinstance(q.get("preferredSize"), (int, float)) and q["preferredSize"] < want[q["id"]]:
                    q["preferredSize"] = want[q["id"]]
                done.append(q["quality"]["name"])
        if done:
            cli.put("/qualitydefinition/update", qd)
            log(f"  size floors set: {', '.join(done)}")
            if readback:
                mins = {q["id"]: q["minSize"] for q in qd if q["quality"]["name"] in done}
                _, waited, ok = read_until(lambda: cli.get("/qualitydefinition") or [], lambda g: all(
                    (next((x.get("minSize") or 0 for x in g if x.get("id") == i), -1)) >= m for i, m in mins.items()))
                log("  size floors read back" + (f" after {waited} s" if waited else "") if ok else
                    f"  size floors not visible yet after {waited} s (Radarr/Sonarr may still be serving its cached sizes)")
    if ops.get("qsize_update"):
        execute_quality_sizes(cli, dict(ops, qsize_profile_update=None), R, log, readback)
    if ops["mm_update"]:
        mm = cli.get("/config/mediamanagement")
        mm.update(ops["mm_update"])
        cli.put(f"/config/mediamanagement/{mm['id']}", mm)
        log(f"  media management: {ops['mm_update']}")
    if ops.get("delay_profiles") or ops.get("release_profiles"):
        execute_profiles_extra(cli, ops, log, readback)
    if ops["moves"]:
        profiles = {p["name"]: p["id"] for p in cli.get("/qualityprofile")}
        pname = {v: k for k, v in profiles.items()}
        # the plan fingerprint covers formats/profiles/settings, not title assignments: only move a title that is
        # still in the profile the plan saw (someone may have moved it by hand since)
        now_in = {it["id"]: pname.get(it.get("qualityProfileId"))
                  for it in cli.get("/movie" if ops["app"] == "radarr" else "/series")}
        by_to = collections.defaultdict(list)
        stale = 0
        for mv in ops["moves"]:
            if now_in.get(mv["id"]) != mv["from"]:
                stale += 1
                continue
            by_to[mv["to"]].append(mv["id"])
        if stale:
            log(f"  skipped {stale} planned move(s): the title is no longer in the profile the plan saw")
        for to, ids in by_to.items():
            if to not in profiles:
                die(f"target profile '{to}' missing on {name}")
            for i in range(0, len(ids), 200):
                key = "movieIds" if ops["app"] == "radarr" else "seriesIds"
                cli.put("/movie/editor" if ops["app"] == "radarr" else "/series/editor",
                        {key: ids[i:i + 200], "qualityProfileId": profiles[to]})
            log(f"  moved {len(ids)} titles -> '{to}'")
    if ops.get("unmonitor"):
        execute_unmonitor(cli, ops, log, readback, saved)
    if owners:
        owners.finish()


UNMONITORED_FILE = "unmonitored.jsonl"     # not .json: restore reads every *.json in the folder as a library's backup


class UnmonitorList:
    """1.2.6 (F4-1): the titles (and seasons) one Apply unmonitors in one library, in its backup's folder, for a Restore
    that turns them on again. Each has a "planned" row on the disk before anything is sent (one that can't be written
    stops the Apply there) and a "done" row once the app took it. A Restore adds a "back" row (restore_monitor)"""

    def __init__(self, folder, name, app):
        self.path, self.name, self.app = os.path.join(folder, UNMONITORED_FILE), name, app

    def write(self, phase, rows, off=None):
        """rows: (id, the title's external id as the plan's row has it, title, its seasons or None for the whole title).
        off: {series id: what seasons_off says}, for the rows with seasons"""
        if not rows:
            return
        new = not os.path.exists(self.path)
        append_line(self.path, "".join(json.dumps({
            "at": now().isoformat(timespec="seconds"), "phase": phase, "library": self.name, "app": self.app, "id": i,
            "key": key, "title": title, "seasons": seasons, **({"off": off[i]} if seasons and i in (off or {}) else {})},
            default=str) + "\n" for i, key, title, seasons in rows))
        if new:
            fsync_dir(os.path.dirname(self.path))


def seasons_off(cli, series_id, seasons):
    """which episodes of these seasons are off already -> {"1": [5, 9], "2": []}: Sonarr turns every episode of a season
    on with it, so a Restore leaves a season that had one off. A season that couldn't be read whole is left out"""
    try:
        rows = cli.get(f"/episode?seriesId={int(series_id)}")
    except Exception:                               # noqa: BLE001  not known: a Restore then leaves these seasons
        return {}
    out = {}
    for s in seasons:
        eps = [e for e in rows if isinstance(e, dict) and e.get("seasonNumber") == s] if isinstance(rows, list) else []
        if eps and all(_plain_int(e.get("episodeNumber")) and isinstance(e.get("monitored"), bool) for e in eps):
            out[str(s)] = sorted(e["episodeNumber"] for e in eps if not e["monitored"])
    return out


def execute_unmonitor(cli, ops, log, readback=True, saved=None):
    """Leaving Soon: the titles whose grace deadline passed are unmonitored, nothing else. The editor body carries
    only the ids and monitored: false (never deleteFiles, never a DELETE): no file and no title is removed.
    saved: the UnmonitorList that is told of each title before and after"""
    app = ops["app"]
    path, key = ("/movie/editor", "movieIds") if app == "radarr" else ("/series/editor", "seriesIds")
    cur = {it["id"]: it for it in cli.get("/movie" if app == "radarr" else "/series")}
    seasonal = [u for u in ops["unmonitor"] if app == "sonarr" and u.get("seasons")]
    whole = [u for u in ops["unmonitor"] if u not in seasonal]
    keys = {u["id"]: u.get("key") for u in ops["unmonitor"]}
    ids = [u["id"] for u in whole if (cur.get(u["id"]) or {}).get("monitored")]

    def row(i, seasons=None):
        return i, keys[i], cur[i].get("title"), seasons
    if saved:
        on = {u["id"]: [s.get("seasonNumber") for s in (cur.get(u["id"]) or {}).get("seasons") or []
                        if s.get("monitored") and s.get("seasonNumber") in u["seasons"]] for u in seasonal}
        saved.write("planned", [row(i, s) for i, s in on.items() if s] + [row(i) for i in ids],
                    {i: seasons_off(cli, i, s) for i, s in on.items() if s})

    def one_by_one():                  # the loop below asks for the next series only once this one is written and read back
        for u in seasonal:
            yield u
            if saved and on[u["id"]]:
                saved.write("done", [row(u["id"], on[u["id"]])])
    if seasonal:                       # per_season: those seasons only, the series stays monitored
        execute_unmonitor_seasons(cli, cur, one_by_one(), log, readback)
    if len(ids) < len(whole):
        log(f"  skipped {len(whole) - len(ids)} planned unmonitor(s): no longer monitored or gone")
    for i in range(0, len(ids), 200):
        cli.put(path, {key: ids[i:i + 200], "monitored": False})
        if saved:
            saved.write("done", [row(x) for x in ids[i:i + 200]])
    if ids and readback:
        after = {it["id"]: it for it in cli.get("/movie" if app == "radarr" else "/series")}
        still = [i for i in ids if (after.get(i) or {}).get("monitored")]
        if still:
            die(f"read-back: {len(still)} title(s) still monitored on {ops['instance']} after unmonitor")
    if ids:
        log(f"  unmonitored {len(ids)} title(s) past their Leaving Soon deadline (files and titles kept)")


def simulate_state(model, name, app, live, ops, R):
    """apply ops to an in-memory copy -> the MemArr after the plan"""
    mem = MemArr(app, cfs=live["cfs"], profiles=live["profiles"], qdefs=live.get("qdefs"), mm=live.get("mm"),
                 items=live.get("items"), **({"version": "5.0.0"} if live.get("sizes_in_profiles") else {}))
    mem.delayprofile = copy.deepcopy(live.get("delayprofiles") or [])
    mem.releaseprofile = copy.deepcopy(live.get("releaseprofiles") or [])
    mem.tag = copy.deepcopy(live.get("tags") or [])
    mem.indexers = copy.deepcopy(live.get("indexers") or [])
    execute(model, mem, ops, R, lambda s: None, readback=False)
    return mem


def simulate(model, name, app, live, ops, R):
    """apply ops to an in-memory copy and return (cfs, profiles, qdefs) after the plan"""
    mem = simulate_state(model, name, app, live, ops, R)
    return mem.cfs, mem.profiles, mem.qdefs


def planned_write_paths(ops):
    """the write endpoints execute() will call for these ops (paths without ids, as version_gate names them)"""
    out = set()
    if ops.get("cf_create") or ops.get("cf_update") or ops.get("cf_delete"):
        out.add("/customformat")
    if ops.get("profile_create") or ops.get("profile_update") or ops.get("profile_delete") or ops.get("size_update") \
            or ops.get("qsize_profile_update"):
        out.add("/qualityprofile")
    if ops.get("qdef_update") or ops.get("qsize_update"):
        out.add("/qualitydefinition/update")
    if ops.get("mm_update"):
        out.add("/config/mediamanagement")
    if ops.get("delay_profiles"):
        out.add("/delayprofile")
    if ops.get("release_profiles"):
        out.add("/releaseprofile")
    if ops.get("moves") or ops.get("unmonitor"):
        out.add("/movie/editor" if ops.get("app") == "radarr" else "/series/editor")
    return out


def write_refusal(cli, paths):
    """why version_gate would stop one of these writes on this client, or None: checked for every instance before
    the first write, so an apply or restore can't stop half-way through the instances"""
    if getattr(cli, "write_block", None):
        return cli.write_block
    blocked = getattr(cli, "blocked_paths", None) or {}
    return "; ".join(blocked[x] for x in sorted(paths) if x in blocked) or None


# ================================================================= state files
def state_path(model, *parts):
    os.makedirs(model.state_dir, exist_ok=True)
    return os.path.join(model.state_dir, *parts)


def write_text_atomic(path, text):
    """write next to the target, flush it to disk, then rename: a kill or a power cut mid-write leaves the old file,
    never half of one (or an empty one). A failed write removes its temp file."""
    tmp = f"{path}.tmp{os.getpid()}"
    try:
        with open(tmp, "w") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json_atomic(path, obj, **kw):
    """write_text_atomic for JSON"""
    write_text_atomic(path, json.dumps(obj, **kw))


def lock_sweep(model):
    """drop verified.json: the sweep stays off until the next passing verify"""
    try:
        os.remove(state_path(model, "verified.json"))
    except FileNotFoundError:
        pass


def _desired_data(model):
    """the tier data the desired state is built from: model.d, plus the owner's moves for one library only when there
    are any (they change that library's formats, so they change the desired state)"""
    lib = (getattr(model, "rank_moves", None) or {}).get("libraries")
    return {"tiers": model.d, "library_moves": lib} if lib else model.d


def desired_parts(model):
    """desired_hash's parts, each hashed alone: apply then names which one differs"""
    return {"data": stable_hash(_desired_data(model)), "config": stable_hash(model.c), "overlay": stable_hash(model.o)}


def desired_hash(model):
    return stable_hash({"data": _desired_data(model), "config": model.c, "overlay": model.o,
                        "tool": tool_sha256()})


def desired_hash_parts(model):
    """desired_hash's inputs, each hashed alone, for verified.json: a page can then say which one changed since the
    check passed (an update or rebuild, the rank data, the owner's rank moves, the settings). Only an explanation:
    the sweep's gate compares desired_hash itself, as strictly as before"""
    return {"tool": tool_sha256(), "data": stable_hash(_desired_data(model)),
            "moves": stable_hash(getattr(model, "rank_moves", None) or None), "config": stable_hash(model.c),
            "overlay": stable_hash(model.o)}


def banner(model, cmd):
    ti = model.tool_info()
    print(f"Optimizearr {ti['version']}  {cmd}\n  tool    {ti['tool']}  sha {ti['sha']}\n  data    {ti['data']}  "
          f"v{ti['data_version']} sha {ti['data_sha']}\n"
          + (f"  ranks   {ti['rank_moves']}  {ti['rank_moves_count']} move(s) on top of the data\n"
             if ti.get("rank_moves") else "")
          + f"  config  {ti['config']}  sha {ti['config_sha']}\n"
          f"  overlay {ti['overlay'] or '(none)'}\n  state   {model.state_dir}")


